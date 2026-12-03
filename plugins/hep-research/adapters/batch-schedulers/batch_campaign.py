#!/usr/bin/env python3
"""Batch campaigns on Slurm or HTCondor: plan, submit, poll, collect, resubmit, merge, report.

Every command that changes scheduler state is a dry run unless its flag is given: submit and resubmit need --submit,
cancel needs --approve-cancel. Nothing here releases a held job, raises a resource request or resubmits on its own.

  check-config --config C [--example]
  plan     --config C (--manifest M | --job ID --items N --chunk-size K --seed S) --cmd "worker ... {start} {stop} {seed} {out}"
           [--container-image IMAGE]                     writes the manifest and the runner spec into campaign_dir
  freeze   --config C [--worker-root DIR] [--env-lock FILE] [--scope TEXT] [--exposure JSON | --exposure-record FILE]
           writes bundles/<digest>.json: manifest, spec, runner, worker tree, interpreter, environment lock and the
           container image (pinned by digest) with full SHA-256, and an approval request; it approves nothing
  verify-bundle --config C --bundle DIGEST               re-hashes the bundled files: identical or the differences
  submit   --config C [--submit] [--pilot] [--chunks ID ...] [--plan-digest D] [--bundle DIGEST]   --pilot: one chunk,
           to size time and memory; --plan-digest: the dry run's plan_digest, refuses if the job files changed since
           the review; --bundle: refuses if anything bundled changed since freezing (also for resubmit)
  status   --config C                                    exactly one poll, then collection; per-chunk state,
                                                         elapsed time and peak memory where the scheduler reports them
  watch    --config C                                    repeated status within monitor.poll_interval_s (>= 60) and
                                                         monitor.max_polls / monitor.deadline_s; refuses without them
  resubmit --config C [--submit]                         only chunks whose decision allows it (max_attempts, changed
                                                         resources after timeout or out-of-memory)
  reset    --config C --chunks ID ... --reason TEXT      after a person fixed the cause (refused beyond
                                                         limits.max_resets_per_chunk)
  reconcile --config C --submission S                   read-only: the jobs the scheduler lists under the
                                                         submission's tag (after an interrupted or ambiguous submit)
  confirm  --config C --submission S --jobs ATTEMPT=JOB ...   a person records the jobs; every job ID must be one
                                                         reconcile lists (fabricated IDs are refused)
  abandon  --config C --submission S --reason TEXT       a person found none of them; recorded as 'abandoned'
Submission runs outside the agent sandbox: only in a disposable test environment with synthetic data, each submission
approved by the user, until a trusted submitter is qualified. Scheduler clients get an allow-listed environment and a
timeout; a submit whose outcome is unknown stays unconfirmed, never 'not-submitted'.
  cancel   --config C [--chunks ID ...] [--approve-cancel]   also jobs found under the tag of unconfirmed or
                                                         abandoned submissions; records each exit; a request is not
                                                         termination (a later status poll observes that)
  clear-orphans --config C --submission S --reason TEXT   a person: the submission's unknown or abandoned jobs
                                                         stop counting as running, only if every job the scheduler
                                                         lists under its tag has ended
A configured 'limits' section stops a submission or reset that would exceed it (core/partition/limits.py).
  merge    --config C [--rule KEY=RULE ...]               requires every chunk exactly once; sums results key by key,
                                                         a key named like a non-additive quantity (seed, median, mean,
                                                         ...) needs a --rule (sum, min, max, first, concat)
  report   --config C --out ARTIFACT.json [--label synthetic ...] [--objective TEXT] [--rule KEY=RULE ...]
           writes a computational-run artifact (status 'failed' unless the merge is complete)
The config file (see batch_config.py) lives in your project; campaign_dir is relative to the config's folder. Every
command takes --partition-nodes FILE (a site file listing each partition's nodes): slurm.exclude_nodes is then refused
unless each name is a node of the campaign's partition (a partition the file does not list is checked by pattern only).
Exit codes: 0 done / complete, 1 incomplete, failed or blocked chunks, 2 refused (configuration or usage).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[2])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import datetime
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(PLUGIN))
import batch_config  # noqa: E402
from contracts import CONTRACTS_VERSION  # noqa: E402
from contracts import trace  # noqa: E402
from contracts.identity import plugin_release  # noqa: E402
from core.partition import bundle as bundles  # noqa: E402
from core.partition import campaign as cp  # noqa: E402
from core.partition import engine  # noqa: E402
from core.partition import limits  # noqa: E402
from core.partition.executors import PollError  # noqa: E402
from core.protected.guard import protected_main  # noqa: E402


def executor_for(cfg: dict, env=None):
    if cfg["backend"] == "slurm":
        from slurm_backend import SlurmExecutor
        return SlurmExecutor(cfg, env)
    from htcondor_backend import HTCondorExecutor
    return HTCondorExecutor(cfg, env)


def load_config(path: Path, example: bool = False, partition_nodes: Path | None = None) -> tuple[dict, Path]:
    text = sys.stdin.read() if str(path) in ("-", "/dev/stdin") else path.read_text(encoding="utf-8")
    cfg = json.loads(text)
    nodes = batch_config.load_partition_nodes(partition_nodes) if partition_nodes is not None else None
    errs = batch_config.validate(cfg, example=example, partition_nodes=nodes)
    if errs:
        raise RefusedConfig(errs)
    base = Path.cwd() if str(path) in ("-", "/dev/stdin") else path.resolve().parent
    return cfg, (base / cfg["campaign_dir"]).resolve() if not example else base


class RefusedConfig(Exception):
    def __init__(self, errors):
        super().__init__("configuration refused")
        self.errors = errors


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_artifact(cdir: Path, cfg: dict, executor, labels: list[str], objective: str, rules: dict | None = None) -> dict:
    """computational-run artifact for a campaign; incomplete campaigns carry 'failed' and a non-zero exit status."""
    manifest, state = cp.load(cdir)
    merged = cp.merge(cdir, rules=rules)
    complete = merged["status"] == "complete"
    chunk_hashes = {f"chunks/{p.name}": _sha(p) for p in sorted((cdir / "chunks").glob("*.json"))}
    merged_hash = hashlib.sha256(json.dumps(merged["merged"], sort_keys=True).encode()).hexdigest() if complete else None
    attempts = {cid: [{k: r.get(k) for k in ("attempt_id", "global_attempt_id", "job_id", "origin", "host", "final_state", "native_state",
                                             "exit_code", "signal", "hold_code", "hold_reason", "resource_change",
                                             "cancel_requests", "termination_observed")}
                      for r in row.get("attempt_records", [])] for cid, row in sorted(state["chunks"].items())}
    resources = {r["attempt_id"]: {"elapsed_s": r.get("elapsed_s"), "max_rss_mb": r.get("max_rss_mb")}
                 for row in state["chunks"].values() for r in row.get("attempt_records", [])
                 if r.get("elapsed_s") is not None or r.get("max_rss_mb") is not None}
    status = sorted(set(labels) | ({"unvalidated"} if complete else {"failed", "unvalidated"}))
    return {
        "contract_version": CONTRACTS_VERSION, "artifact_id": f"batch-campaign-{manifest['job_id']}-{manifest['manifest_hash'][:12]}",
        "artifact_type": "computational-run", "objective": objective,
        "versions": {"plugin": json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["version"], "contracts": CONTRACTS_VERSION,
                     "plugin_release": plugin_release()},
        "provenance": {"producer_skill": "hep-computing", **trace.provenance(), "created": datetime.date.today().isoformat()},
        "inputs": [], "outputs": [], "status": status, "unresolved_inputs": [],
        "extension": {
            "input_manifest": [{"path": "manifest.json", "sha256": _sha(cdir / "manifest.json")},
                               {"path": "spec.json", "sha256": _sha(cdir / "spec.json")}],
            "tools": [{"name": cfg["backend"], "version": executor.version()},
                      {"name": "hep-research core/partition runner", "version": _sha(cdir / "runner.py")}],
            "commands": [" ".join(map(str, s["command"])) for s in state["submissions"]],
            "environment": {"backend": cfg["backend"], "config_sha256": batch_config.config_hash(cfg), "config": cfg,
                            "manifest_hash": manifest["manifest_hash"],  # in full; artifact_id shows 12 digits only
                            "container_image": json.loads((cdir / "spec.json").read_text()).get("container_image"),
                            "execution": {"campaign_status": "complete" if complete else "incomplete", "attempts": attempts,
                                          "duplicates": state["duplicates"], "quarantine": state["quarantine"],
                                          "resets": state["resets"], "merge_problems": merged["problems"],
                                          "campaign_uid": state.get("campaign_uid"), "cancels": state.get("cancels", []),
                                          "resource_risk": state.get("resource_risk", []),
                                          "bundles": {s["id"]: s.get("bundle_digest") for s in state["submissions"]},
                                          "limits": {"configured": cfg.get("limits"), "usage": limits.usage(state, cfg.get("limits"))}}},
            "seeds": {"manifest_seed": manifest["seed"], "chunk_seeds": {c["id"]: c["seed"] for c in manifest["chunks"]}},
            "tolerances": {"merge": "exact: every chunk exactly once, item ranges tile [0, n); results summed key by key unless a merge rule is declared"},
            "resources": resources,
            "exit_status": 0 if complete else 1,
            "output_hashes": dict(chunk_hashes, **({"merged": merged_hash} if merged_hash else {})),
        }}


@protected_main("batch_campaign")
def main(argv=None, env=None, sleep=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check-config", "plan", "submit", "status", "watch", "resubmit", "reset", "reconcile", "confirm", "abandon",
                 "cancel", "merge", "report", "clear-orphans", "freeze", "verify-bundle"):
        s = sub.add_parser(name)
        s.add_argument("--config", type=Path, required=True)
        s.add_argument("--partition-nodes", dest="partition_nodes", type=Path,
                       help="site file {format: batch-partition-nodes/1, partitions: {name: [node, ...]}}: "
                            "slurm.exclude_nodes must name nodes of the campaign's partition when it is listed")
        if name == "check-config":
            s.add_argument("--example", action="store_true", help="accept placeholders (only for the shipped example)")
        if name == "plan":
            s.add_argument("--manifest", type=Path)
            s.add_argument("--job")
            s.add_argument("--items", type=int)
            s.add_argument("--chunk-size", type=int)
            s.add_argument("--seed", type=int)
            s.add_argument("--cmd", dest="template", required=True)
            s.add_argument("--container-image")
        if name in ("submit", "resubmit"):
            s.add_argument("--submit", action="store_true", help="really submit (default: dry run, no scheduler call)")
            s.add_argument("--bundle", help="full digest of a frozen bundle: refuse if anything bundled changed since")
        if name == "verify-bundle":
            s.add_argument("--bundle", required=True)
        if name in ("merge", "report"):
            s.add_argument("--rule", action="append", default=[], metavar="KEY=RULE",
                           help="merge rule of a result key: sum, min, max, first or concat (core/partition/engine.py)")
        if name == "freeze":
            s.add_argument("--worker-root", type=Path)
            s.add_argument("--env-lock", type=Path)
            s.add_argument("--scope")
            s.add_argument("--exposure", type=json.loads, help='structured data exposure, e.g. {"state": "unknown", "basis": "none"}')
            s.add_argument("--exposure-record", dest="exposure_record", type=Path,
                           help="the analysis's exposure record: data_exposure is derived from it (contracts/lineage.py); "
                                "a missing or invalid record is unknown")
        if name == "submit":
            s.add_argument("--pilot", action="store_true")
            s.add_argument("--plan-digest", help="the plan_digest of the reviewed dry run: refuse if the job files changed")
        if name in ("submit", "cancel", "reset"):
            s.add_argument("--chunks", nargs="+", required=name == "reset")
        if name in ("reset", "abandon", "clear-orphans"):
            s.add_argument("--reason", required=True)
        if name in ("reconcile", "confirm", "abandon", "clear-orphans"):
            s.add_argument("--submission", required=True, help="the unconfirmed submission, for example s003")
        if name == "confirm":
            s.add_argument("--jobs", nargs="+", required=True, metavar="ATTEMPT=JOB",
                           help="every attempt of the submission with the job ID the scheduler shows for it")
        if name == "cancel":
            s.add_argument("--approve-cancel", action="store_true")
        if name == "report":
            s.add_argument("--out", type=Path, required=True)
            s.add_argument("--label", action="append", default=[], help="status label to carry, e.g. synthetic")
            s.add_argument("--objective", default="Batch campaign of a manifest-partitioned job")
    args = ap.parse_args(argv)

    def emit(obj, code):
        print(json.dumps(obj, indent=1, default=str))
        return code

    try:
        cfg, cdir = load_config(args.config, example=getattr(args, "example", False), partition_nodes=args.partition_nodes)
        if args.cmd == "check-config":
            return emit({"ok": True, "config_sha256": batch_config.config_hash(cfg)}, 0)
        ex = executor_for(cfg, env)
        if args.cmd == "plan":
            if args.manifest:
                manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
            elif None in (args.job, args.items, args.chunk_size, args.seed):
                return emit({"error": "plan needs --manifest or all of --job --items --chunk-size --seed"}, 2)
            else:
                manifest = engine.make_manifest(args.job, args.items, args.chunk_size, args.seed)
            cp.init(cdir, manifest, args.template, args.container_image, cfg.get("worker_timeout_s"))
            return emit({"campaign_dir": str(cdir), "chunks": len(manifest["chunks"]), "manifest_hash": manifest["manifest_hash"]}, 0)
        if args.cmd == "submit":
            rep = cp.submit(cdir, ex, cfg, chunk_ids=args.chunks, approved=args.submit, pilot=args.pilot,
                            expected_plan_digest=args.plan_digest, bundle_digest=args.bundle)
            return emit(rep, 0)
        if args.cmd == "status":
            rep = cp.poll(cdir, ex)
            return emit(rep, 0 if rep["complete"] else 1)
        if args.cmd == "watch":
            rep = cp.watch(cdir, ex, cfg, **({"sleep": sleep} if sleep else {}))
            return emit(rep, 0 if rep["complete"] else 1)
        if args.cmd == "resubmit":
            rep = cp.resubmit(cdir, ex, cfg, approved=args.submit, bundle_digest=args.bundle)
            return emit(rep, 1 if rep["blocked"] else 0)
        if args.cmd == "reset":
            return emit(cp.reset(cdir, args.chunks, args.reason, cfg), 0)
        if args.cmd == "confirm":
            pairs = dict(item.split("=", 1) for item in args.jobs if "=" in item)
            if len(pairs) != len(args.jobs):
                return emit({"error": "--jobs takes ATTEMPT=JOB pairs"}, 2)
            return emit(cp.confirm_submission(cdir, args.submission, pairs, ex), 0)
        if args.cmd == "reconcile":
            return emit(cp.reconcile(cdir, ex, args.submission), 0)
        if args.cmd == "freeze":
            exposure = args.exposure
            if args.exposure_record is not None:
                if exposure is not None:
                    raise ValueError("give --exposure or --exposure-record, not both")
                from contracts.lineage import derive_exposure, load_exposure
                exposure = derive_exposure(load_exposure(args.exposure_record), str(args.exposure_record))
            doc = bundles.freeze(cdir, args.worker_root, args.env_lock, exposure, cfg, args.scope, batch_config.config_hash(cfg))
            return emit({"bundle_digest": doc["bundle_digest"], "path": doc["path"], "reused": doc["reused"],
                         "files": len(doc["files"]), "approval_request": doc["approval_request"]}, 0)
        if args.cmd == "verify-bundle":
            doc = bundles.load(cdir, args.bundle, config_hash=batch_config.config_hash(cfg))
            rep = bundles.verify(doc)
            other = bundles.check_campaign(doc, cdir)
            if other:
                rep = dict(rep, status="different", differences=rep["differences"] + [{"change": "campaign", "message": m} for m in other])
            return emit(rep, 0 if rep["status"] == "identical" else 1)
        if args.cmd == "clear-orphans":
            return emit(cp.clear_orphan_risk(cdir, ex, args.submission, args.reason), 0)
        if args.cmd == "abandon":
            return emit(cp.abandon_submission(cdir, args.submission, args.reason), 0)
        if args.cmd == "cancel":
            return emit(cp.cancel(cdir, ex, args.chunks, approved=args.approve_cancel), 0)
        if args.cmd == "merge":
            rep = cp.merge(cdir, rules=engine.parse_rules(args.rule))
            return emit(rep, 0 if rep["status"] == "complete" else 1)
        art = build_artifact(cdir, cfg, ex, args.label, args.objective, engine.parse_rules(args.rule))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(art, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        return emit({"artifact": str(args.out), "status": art["status"], "exit_status": art["extension"]["exit_status"]},
                    art["extension"]["exit_status"])
    except RefusedConfig as exc:
        return emit({"error": "configuration refused", "errors": exc.errors}, 2)
    except (cp.CampaignError, bundles.BundleError) as exc:
        return emit({"error": str(exc), "code": exc.code}, 2)
    except PollError as exc:
        return emit({"error": exc.text, "code": exc.signature}, 1)
    except (OSError, ValueError, KeyError) as exc:
        return emit({"error": str(exc)}, 2)


if __name__ == "__main__":
    sys.exit(main())

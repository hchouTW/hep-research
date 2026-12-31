#!/usr/bin/env python3
"""Run the statistics test modules with required backends: a missing backend is a failure, never a silent skip.

The fast-tier tests skip a backend-dependent test when the backend is not installed (unverified, not passing). A
gate that promises a backend must not pass through such skips. This tool (1) checks that each required backend
imports at its pinned version, (2) runs the statistics and backend test modules, and (3) fails if any test fails or
errors, or if any skip reason names a required backend. With --no-skips every skip fails, whatever its reason: for
evidence modules that must run in full, such as the slow-tier sci-fix evidence in the release gate.

With --from-ledger the tests are the oracle nodes of the sci-fix ledger (docs/evidence/sci-fixes.json, every
`independence[].test`), each run on its own; their modules are reported, with those missing from MODULES. A node that
does not pass is classified by the `requires` its records state: a missing core dependency is an environment error, a
missing backend leaves the evidence unverified, any other failure or error means the evidence does not hold (a
module missing that no record declares is an environment error too); another skip is a skip. Environment errors and
evidence that does not hold fail the run; with --no-skips so do unverified and skipped nodes, and so does an
unverified node whose backend --require names. --require is optional with --from-ledger and with
--folder.

--shard K/N runs one of N parts of the modules (or of the ledger's nodes), balanced by the seconds with the backends
installed in tools/module_timings.json, so that a long gate can run as several CI jobs. Each part writes its plan into its
report, and --reconcile DIR --shards N passes only when the N reports in DIR are the parts of one gate: every part
once, all of one commit (and of --sha), of the same requirements, options and full list, each ok and with all its
modules run, no module in two parts or in none.

Usage: python3 tools/run_required_backends.py --require pyhf==0.7.6,arviz==0.23.4 [--modules M1,M2] [--no-skips]
       [--allow-skip-reason TEXT ...] [--out REPORT.json]
       python3 tools/run_required_backends.py --from-ledger [LEDGER] [--require ...] [--no-skips] [--out REPORT.json]
       python3 tools/run_required_backends.py --reconcile DIR --shards N [--sha SHA] [--modules M1,M2 | --folder F |
           --from-ledger]
       (--folder tests/contracts instead of --modules: every test module of that folder; --shard K/N: one part)
       (--allow-skip-reason: a test meant for the backend's absence, skipped where it is installed, is not a skip for
       the backend; the gates without the backend run it)
       (a requirement exe:NAME is an executable that must be on PATH, for example exe:combine; a name without a
       version only has to import)
Exit codes: 0 every required backend present and no test failed or skipped for it (with --reconcile: the parts are
complete and passed); 1 otherwise; 2 bad usage.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[1])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import re
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "docs" / "evidence" / "sci-fixes.json"
CLASSES = ("pass", "environment-error", "unverified", "does-not-hold", "skipped")
MODULES = [
    "tests.core.test_stats_p0_regressions", "tests.core.test_stats_counting_asymptotic_oracles",
    "tests.core.test_stats_toy_ensemble", "tests.core.test_stats_unfolding_outer", "tests.core.test_stats_weighted_mc",
    "tests.core.test_stats_interpolation", "tests.core.test_stats_linalg", "tests.core.test_properties",
    "tests.contracts.test_statistical_semantics",
    "tests.adapters.test_backend_likelihood_equivalence", "tests.adapters.test_sr_cr_model_card",
    "tests.adapters.test_pyhf_counting", "tests.adapters.test_pyhf_shape", "tests.adapters.test_pyhf_publication",
    "tests.adapters.test_pyhf_published_reproduction", "tests.adapters.test_pyhf_nuisance_diagnostics",
    "tests.adapters.test_pyhf_adapter_statuses", "tests.adapters.test_pyhf_parameter_order",
    "tests.adapters.test_nuisance_interpolation", "tests.skills.hep_statistics.test_bayes_arviz_oracle",
    "tests.skills.hep_statistics.test_result_artifact", "tests.examples.test_stats_benchmarks",
    "tests.skills.hep_ml.test_audit_metric_layer", "tests.skills.hep_ml.test_domain_shift_report",  # pyhf oracles
    "tests.skills.hep_ml.test_score_systematics",
]


def parse_require(text: str) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for item in filter(None, (x.strip() for x in text.split(","))):
        name, _, version = item.partition("==")
        out[name] = version or None
    return out


def version_matches(installed, required: str) -> bool:
    """name==required as PEP 440 reads it for a local label: '2.14.1' matches '2.14.1+cpu' (a requirement without a
    label ignores the installed one's), while '2.14.1+cpu' must match exactly."""
    if not isinstance(installed, str):
        return False
    return installed == required or ("+" not in required and installed.split("+", 1)[0] == required)


def ledger_nodes(path: Path) -> dict[str, dict]:
    """The ledger's oracle nodes ('file.py::Class::method'), each with the entries that cite it and the union of the
    core and backend dependencies their records require, in ledger order."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    nodes: dict[str, dict] = {}
    for fix in doc["fixes"]:
        for rec in fix.get("independence", []):
            node = nodes.setdefault(rec["test"], {"entries": [], "core": [], "backend": []})
            if fix["id"] not in node["entries"]:
                node["entries"].append(fix["id"])
            req = rec.get("requires") or {}
            for part in ("core", "backend"):
                node[part] += [n for n in req.get(part, []) if n not in node[part]]
    return nodes


def node_module(node: str) -> str:
    return ".".join(Path(node.split("::")[0]).with_suffix("").parts)


def _missing(names) -> list[str]:
    out = []
    for name in names:
        try:
            if importlib.util.find_spec(name) is None:
                out.append(name)
        except (ImportError, ValueError):
            out.append(name)
    return out


def classify(outcome: str, text: str, core: list, backend: list) -> tuple[str, str]:
    """(class, reason) of one node's outcome ('pass', 'fail', 'error' or 'skip'; text: the traceback or skip reason)."""
    if outcome == "pass":
        return "pass", ""
    missing_core, missing_backend = _missing(core), _missing(backend)
    if missing_core:
        return "environment-error", "core dependency missing: " + ", ".join(missing_core)
    if missing_backend:
        return "unverified", "backend missing: " + ", ".join(missing_backend)
    absent = re.search(r"ModuleNotFoundError: No module named '([^'.]+)", text)
    if outcome == "error" and absent:
        return "environment-error", f"module {absent.group(1)} missing and not in the records' requires"
    last = text.strip().splitlines()[-1] if text.strip() else ""
    if outcome == "skip":
        return "skipped", text
    return "does-not-hold", f"{outcome}: {last}"


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _runner():
    """tools/run_all_checks.py: its shard planner, and the commit it writes into a record. Importing it sets one thread
    per process for the modules it starts; the tests here run in this process and keep the caller's environment."""
    spec = importlib.util.spec_from_file_location("run_all_checks", ROOT / "tools" / "run_all_checks.py")
    mod = importlib.util.module_from_spec(spec)
    before = dict(os.environ)
    try:
        spec.loader.exec_module(mod)
    finally:
        os.environ.clear()
        os.environ.update(before)
    return mod


def gate_seconds(units: list[str], timings: Path | None = None) -> dict[str, float]:
    """Expected seconds of each module or ledger node with the backends installed: its own record in the timings
    file (ledger_seconds for a node; for a module backend_seconds before seconds). Without one, a module counts as the
    median of the others in this list (60 s when none has a record) and a node as 5 s."""
    try:
        doc = json.loads((timings or ROOT / "tools" / "module_timings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    slow = doc.get("slow_seconds", {}) if os.environ.get("HEP_SLOW_TESTS") == "1" else {}
    modules = {**doc.get("seconds", {}), **doc.get("backend_seconds", {}), **slow}
    nodes = doc.get("ledger_seconds", {})
    known = sorted(modules[u] for u in units if u in modules)
    default = known[len(known) // 2] if known else 60.0
    return {u: float(nodes.get(u, 5.0) if "::" in u else modules.get(u, default)) for u in units}


def shard_plan(units: list[str], shard: str) -> dict:
    """The part K/N of the units (sorted by name, so that the order of the list does not matter), with the full list."""
    runner, every = _runner(), sorted(set(units))
    k, n = runner.parse_shard(shard)
    seconds = gate_seconds(every)
    return {"shard": f"{k}/{n}", "units": sorted(runner.shard_modules(every, k, n, seconds)), "all_units": every,
            "all_units_sha256": digest(every), "timings_sha256": digest(seconds)}


def reconcile(reports: list[dict], shards: int, sha: str | None = None) -> list[str]:
    """What keeps these reports from being the parts 1..shards of one passing gate."""
    problems = []
    plans = [r.get("plan") or {} for r in reports]
    want = [f"{k}/{shards}" for k in range(1, shards + 1)]
    got = [str(p.get("shard")) for p in plans]
    problems += [f"part {w}: {got.count(w)} reports, 1 expected" for w in want if got.count(w) != 1]
    problems += [f"report of an unexpected part: {g}" for g in got if g not in want]
    for key, name in (("commit", "commits"), ("required", "requirements"), ("options", "options")):
        if len({digest(r.get(key)) for r in reports}) > 1:
            problems.append(f"the parts have different {name}: {sorted(str(r.get(key)) for r in reports)}")
    if sha:
        problems += [f"part {g}: commit {r.get('commit')}, not {sha}" for r, g in zip(reports, got)
                     if r.get("commit") != sha]
    for key in ("all_units_sha256", "timings_sha256"):
        if len({p.get(key) for p in plans}) > 1:
            problems.append(f"the parts were not planned from the same list and timings ({key} differs)")
    seen: dict[str, str] = {}
    for report, plan, part in zip(reports, plans, got):
        units, every = plan.get("units") or [], plan.get("all_units") or []
        if plan.get("all_units_sha256") != digest(every):
            problems.append(f"part {part}: all_units_sha256 does not match its list")
        if report.get("ok") is not True:
            problems.append(f"part {part} did not pass: {report.get('problems')}")
        if not units:
            problems.append(f"part {part}: nothing to run")
        if sorted(report.get("unit_seconds") or {}) != sorted(units):
            problems.append(f"part {part}: what ran is not its plan: "
                            f"{sorted(set(units) ^ set(report.get('unit_seconds') or {}))}")
        for unit in units:
            if unit in seen:
                problems.append(f"{unit} in two parts ({seen[unit]}, {part})")
            seen[unit] = part
    every = set().union(*(p.get("all_units") or [] for p in plans)) if plans else set()
    problems += [f"{unit} in no part" for unit in sorted(every - set(seen))]
    problems += [f"{unit} is not in the full list" for unit in sorted(set(seen) - every)]
    return problems


def listed_modules(a) -> list[str] | None:
    """The test modules of --folder or --modules; None without either."""
    if a.folder:
        return sorted(".".join(p.relative_to(ROOT).with_suffix("").parts)
                      for p in (ROOT / a.folder).resolve().rglob("test_*.py"))
    return [m for m in a.modules.split(",") if m] if a.modules else None


def run_reconcile(folder: Path, shards: int, sha: str | None, listed: list[str] | None = None) -> int:
    reports, problems = [], []
    for path in sorted(folder.rglob("*.json")):
        try:
            reports.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            problems.append(f"{path.name}: unreadable ({exc})")
    problems += reconcile(reports, shards, sha)
    every = {u for r in reports for u in (r.get("plan") or {}).get("all_units") or []}
    if listed is not None and every != set(listed):
        problems.append(f"the parts split another list (missing {sorted(set(listed) - every)}, "
                        f"extra {sorted(every - set(listed))})")
    units = {u for r in reports for u in (r.get("plan") or {}).get("units") or []}
    print(json.dumps({"ok": not problems, "reports": len(reports), "shards": shards, "units": len(units),
                      "problems": problems}, indent=1))
    return 1 if problems else 0


def run_ledger(path: Path, required: dict, no_skips: bool, shard: str | None = None) -> dict:
    nodes = ledger_nodes(path)
    plan = shard_plan(list(nodes), shard) if shard else None
    if plan:
        nodes = {n: info for n, info in nodes.items() if n in set(plan["units"])}
    unit_seconds = {}
    modules = list(dict.fromkeys(node_module(n) for n in nodes))
    results = []
    for node, info in nodes.items():
        file, cls, meth = node.split("::")
        start = time.monotonic()
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromName(f"{node_module(node)}.{cls}.{meth}")
        res = unittest.TestResult()
        suite.run(res)
        unit_seconds[node] = round(time.monotonic() - start, 2)
        if res.errors or loader.errors:
            outcome, text = "error", res.errors[0][1] if res.errors else loader.errors[0]
        elif res.failures:
            outcome, text = "fail", res.failures[0][1]
        elif res.skipped:
            outcome, text = "skip", res.skipped[0][1]
        elif res.testsRun:
            outcome, text = "pass", ""
        else:
            outcome, text = "error", "no test ran for this node"
        kind, reason = classify(outcome, text, info["core"], info["backend"])
        results.append({"node": node, "entries": info["entries"], "requires": {"core": info["core"],
                        "backend": info["backend"]}, "outcome": outcome, "class": kind, "reason": reason})
    counts = {c: sum(r["class"] == c for r in results) for c in CLASSES}
    failing = {"environment-error", "does-not-hold"} | ({"unverified", "skipped"} if no_skips else set())
    problems = [f"{r['node']}: {r['class']} ({r['reason']})" for r in results if r["class"] in failing]
    names = {n[4:] if n.startswith("exe:") else n for n in required}
    problems += [f"{r['node']}: unverified for a required backend ({r['reason']})" for r in results
                 if r["class"] == "unverified" and r["class"] not in failing
                 and set(_missing(r["requires"]["backend"])) & names]
    return {"ledger": str(path), "nodes": len(results), "modules": modules,
            "modules_not_in_MODULES": [m for m in modules if m not in MODULES], "classes": counts,
            "node_results": results, "ledger_problems": problems, "unit_seconds": unit_seconds,
            **({"plan": plan} if plan else {})}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--require", help="comma-separated name==version (version optional); required without --from-ledger or --folder")
    source = ap.add_mutually_exclusive_group()
    source.add_argument("--modules", help="comma-separated test modules (default: the statistics and backend modules)")
    source.add_argument("--from-ledger", nargs="?", const=str(LEDGER), metavar="LEDGER",
                        help="run the sci-fix ledger's oracle nodes (default ledger: docs/evidence/sci-fixes.json)")
    source.add_argument("--folder", metavar="DIR", help="every test_*.py below this folder of the plugin")
    ap.add_argument("--reconcile", type=Path, metavar="DIR",
                    help="check that the reports in DIR are the --shards N parts of one gate and passed; with "
                         "--modules, --folder or --from-ledger also that their full list is that one")
    ap.add_argument("--shard", metavar="K/N", help="run part K of N of the modules or of the ledger's nodes")
    ap.add_argument("--shards", type=int, metavar="N", help="the number of parts, with --reconcile")
    ap.add_argument("--sha", help="the commit every part must have tested, with --reconcile")
    ap.add_argument("--no-skips", action="store_true", help="fail on any skipped test, whatever its reason")
    ap.add_argument("--allow-skip-reason", action="append", default=[], metavar="TEXT",
                    help="a skip whose reason contains TEXT does not count as skipped for a backend (a test meant "
                         "for the backend's absence, run by the gates without it); repeatable")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.reconcile:
        if not a.shards or a.shards < 1 or not a.reconcile.is_dir():
            print(json.dumps({"ok": False, "error": "--reconcile needs an existing folder and --shards N"}))
            return 2
        listed = list(ledger_nodes(Path(a.from_ledger))) if a.from_ledger else listed_modules(a)
        return run_reconcile(a.reconcile, a.shards, a.sha, listed)
    if a.shard:
        try:
            _runner().parse_shard(a.shard)
        except argparse.ArgumentTypeError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}))
            return 2
    required = parse_require(a.require or "")
    if not required and not a.from_ledger and not a.folder:
        print(json.dumps({"ok": False, "error": "--require names no backend"}))
        return 2
    report: dict = {"commit": _runner().git_commit(), "required": required, "backends": {}, "problems": [],
                    "options": {"no_skips": a.no_skips, "allow_skip_reason": a.allow_skip_reason,
                                "slow_tier": os.environ.get("HEP_SLOW_TESTS") == "1"}}
    import shutil
    for name, version in required.items():
        if name.startswith("exe:"):
            path = shutil.which(name[4:])
            report["backends"][name] = path
            if not path:
                report["problems"].append(f"executable {name[4:]} is required but not on PATH")
            continue
        try:
            mod = importlib.import_module(name)
            got = getattr(mod, "__version__", None)
            report["backends"][name] = got
            if version and not version_matches(got, version):
                report["problems"].append(f"{name} {got} installed, {version} required")
        except ImportError as exc:
            report["backends"][name] = None
            report["problems"].append(f"{name} is required but not importable: {exc}")
    sys.path.insert(0, str(ROOT))
    if a.from_ledger:
        report.update(run_ledger(Path(a.from_ledger), required, a.no_skips, a.shard))
        report["problems"] += report.pop("ledger_problems")
        report["ok"] = not report["problems"]
        text = json.dumps(report, indent=1)
        if a.out:
            Path(a.out).write_text(text + "\n")
        print(text)
        return 0 if report["ok"] else 1
    listed = listed_modules(a)
    if listed == []:
        print(json.dumps({"ok": False, "error": "no test module in --folder or --modules"}))
        return 2
    modules = MODULES if listed is None else listed
    if a.shard:
        report["plan"] = shard_plan(modules, a.shard)
        modules = [m for m in modules if m in set(report["plan"]["units"])]
    # every module is loaded before the first test runs, as one suite would be; one result per module gives its seconds
    suites = [(m, unittest.defaultTestLoader.loadTestsFromName(m)) for m in modules]
    result = unittest.TestResult()
    report["unit_seconds"] = {}
    for module, suite in suites:
        print(module, file=sys.stderr, flush=True)
        start = time.monotonic()
        part = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
        report["unit_seconds"][module] = round(time.monotonic() - start, 2)
        result.testsRun += part.testsRun
        result.failures += part.failures
        result.errors += part.errors
        result.skipped += part.skipped
        result.unexpectedSuccesses += part.unexpectedSuccesses
    names = [n[4:] if n.startswith("exe:") else n for n in required]
    allowed = [f"{t.id()}: {why}" for t, why in result.skipped if any(s in why for s in a.allow_skip_reason)]
    skipped_for_backend = [f"{t.id()}: {why}" for t, why in result.skipped
                           if any(n.lower() in why.lower() for n in names)
                           and not any(s in why for s in a.allow_skip_reason)]
    report.update({"run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
                   "skipped": len(result.skipped), "skipped_for_a_required_backend": skipped_for_backend,
                   "skips_allowed_by_reason": allowed})
    if result.failures or result.errors:
        report["problems"].append(f"{len(result.failures)} failures and {len(result.errors)} errors")
    if result.unexpectedSuccesses:
        report["problems"].append(f"{len(result.unexpectedSuccesses)} tests passed that are marked as expected failures")
    if skipped_for_backend:
        report["problems"].append("tests skipped for a required backend: " + "; ".join(skipped_for_backend))
    if a.no_skips and result.skipped:
        report["skipped_tests"] = [f"{t.id()}: {why}" for t, why in result.skipped]
        report["problems"].append(f"{len(result.skipped)} tests skipped where --no-skips allows none")
    report["ok"] = not report["problems"]
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

"""R3b study engine_closure: the closure test G8 of propagation_fit.py, a non-simcal client of the simulator-inference
engine, through the engine's closure_study (Part B section 4 R3, phase-4 acceptance). Development record (source
repository only). The design and the verdict rule are in engine_closure.prereg.json.

  run --prereg P --start A --stop B --out F   item 0 is the one G8 run; additive counts only (merge sums keys)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts
All inputs SYNTHETIC (the closed-form B/C provider of the cr-propagation adapter, its prediction at the truth with
5% uncorrelated errors).
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"

import argparse  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

POINTS = ("interior", "boundary")
LEVELS = ("cover68", "cover95")


def measurement(d: dict, work: Path, registry: Path) -> dict:
    """The dataset record: the provider's prediction at the truth, relative error d["relative_sigma"] per bin
    (the construction of tests/skills/hep_statistics/test_propagation_fit_dom4.py _record)."""
    import numpy as np
    from core.provider.runner import ProviderRunner
    from tests.skills.hep_statistics.test_propagation_fit_dom4 import _record
    edges = [float(f"{v:.12g}") for v in np.logspace(*d["edges_log10"], d["n_edges"])]
    point = dict(d["truth"], **d["fixed"])
    with ProviderRunner(str(registry), cache_dir=work / "probe") as runner:
        req = {"protocol": "cr-provider/1", "provider": d["provider"]["id"], "provider_version": d["provider"]["version"],
               "points": [point], "want": ["lis"], "seed": None,
               "observables": [{"id": d["observable"], "axis": "ekn", "unit": "GeV/n",
                                "bins": [[a, b] for a, b in zip(edges, edges[1:])]}]}
        return _record(runner.evaluate(req)["results"][0]["predictions"][0], d["relative_sigma"])


def config(prereg: dict, record: dict) -> dict:
    d = prereg["design"]
    return {"provider": dict(d["provider"]),
            "datasets": [{"name": "set-b", "measurement": record, "observable": d["observable"]}],
            "parameters": json.loads(json.dumps(d["parameters"])), "fixed": dict(d["fixed"]),
            "gate_plan": json.loads(json.dumps(d["gate_plan"])), "response_model": dict(d["response_model"]),
            "engine_closure": {"truth": dict(d["truth"]), "boundary": d["boundary"], "level": d["level"],
                               "seed": prereg["seed"]}}


def counts(ec: dict) -> dict:
    """Flat additive counts of one engine_closure record."""
    out = {"items": 1, "passed": int(ec["decision"]["status"] == "passed"),
           "failed": int(ec["decision"]["status"] == "failed"),
           "incomplete": int(ec["decision"]["status"] not in ("passed", "failed")),
           "ratio_test": int(ec["decision"].get("finding") == "g8.ratio_test"), "refused": 0}
    for f in ec["decision"].get("fails") or []:
        key = f"fails.{f['test']}"
        out[key] = out.get(key, 0) + 1
    for i, n in enumerate(ec["names"]):
        out[f"sigma_design.{n}"] = float(ec["sigma_design"][i])
    for pt in POINTS:
        e = ec["ensembles"][pt]
        for k in ("completed", "converged", "not_converged"):
            out[f"{pt}.{k}"] = int(e[k])
        out[f"{pt}.draws"] = int(e["seeds_used"])
        for why, c in (e.get("not_converged_reasons") or {}).items():   # added at step 9; absent in the 2026-12-17 run
            out[f"{pt}.not_converged_count.{why}"] = int(c)   # "count": additive whatever the reason says
        for n in ec["names"]:
            for k in LEVELS:
                out[f"{pt}.{k}.{n}"] = int(e[k][n])
            out[f"{pt}.error_sum.{n}"] = float(e["error_sum"][n])
            out[f"{pt}.error_sum_sq.{n}"] = float(e["error_sum_sq"][n])
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    if (start, stop) != (0, 1):
        raise SystemExit("this study has one item (the one G8 run): --start 0 --stop 1")
    import propagation_fit as pf
    with tempfile.TemporaryDirectory() as work_dir:
        work = Path(work_dir)
        registry = work / "registry.json"
        subprocess.run([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--write", str(registry)],
                       check=True, capture_output=True, timeout=300)
        record = measurement(prereg["design"], work, registry)
        try:
            res = pf.run(config(prereg, record), work, str(registry), cache_dir=work / "cache")
        except pf.FitRefused as exc:
            return {"items": 1, "passed": 0, "failed": 0, "incomplete": 0, "ratio_test": 0, "refused": 1,
                    f"refused.{exc.reason}": 1}
    return counts(res["engine_closure"])


def all_run_check(m: dict, names: list) -> dict:
    """The preregistered all-run check (denominator ruling 2026-12-14 (a)): the G8 family with each coverage test
    over every completed pseudo-data set, a non-converged one counted as not covering, against the nominal level c
    (not c'); the bias tests as in G8; Holm at alpha 0.05."""
    from scipy import stats
    from core.stats import multiplicity
    p, bbar = {}, {}
    n_i = m["interior.converged"]
    if n_i < 2:   # no variance from fewer than 2 converged sets: the check fails (not reached in the 2026-12-17 run)
        return {"p": {}, "fails": ["interior.converged<2"], "passed": False, "b_bar": {}}
    for n in names:
        s, ss = m[f"interior.error_sum.{n}"], m[f"interior.error_sum_sq.{n}"]
        bbar[n] = s / n_i
        var = max(ss - s * s / n_i, 0.0) / (n_i - 1)
        se = math.sqrt(var / n_i)
        t = bbar[n] / se if se > 0 else (math.inf if bbar[n] else 0.0)
        p[f"bias|{n}"] = float(2 * stats.t.sf(abs(t), n_i - 1))
    levels = {"cover68": 0.68, "cover95": 0.95}
    for pt in POINTS:
        n_all = m[f"{pt}.completed"]
        for k, c in levels.items():
            for n in names:
                p[f"{k}|{pt}|{n}"] = float(stats.binom.cdf(m[f"{pt}.{k}.{n}"], n_all, c))
    sig = multiplicity.holm(p, 0.05)
    fails = [k for k, v in sig.items() if v and (not k.startswith("bias|")
                                                 or abs(bbar[k.split("|")[1]]) > 0.2 * m[f"sigma_design.{k.split('|')[1]}"])]
    return {"p": p, "fails": fails, "passed": not fails, "b_bar": bbar}


def verdict(prereg: dict, m: dict) -> dict:
    names = prereg["design"]["names"]
    if m.get("items") != 1 or m.get("refused") or m.get("incomplete"):
        return {"verdict": "not judged", "reason": "the G8 run did not complete with a decision", "counts": m}
    arc = all_run_check(m, names)
    g8_passed = m["passed"] == 1
    v = "pass" if g8_passed and arc["passed"] else "fail"
    return {"verdict": v, "g8": "passed" if g8_passed else "failed", "all_run_check": arc,
            "rule": prereg["verdict_rule"], "counts": m}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    a = ap.parse_args(argv)
    prereg = json.loads(Path(a.prereg).read_text(encoding="utf-8"))
    if a.cmd == "run":
        Path(a.out).write_text(json.dumps(run(prereg, a.start, a.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    merged = json.loads(Path(a.merged).read_text(encoding="utf-8"))
    merged = merged.get("results") or merged.get("merged") or merged  # batch_campaign merge nests the sums
    print(json.dumps(verdict(prereg, merged), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

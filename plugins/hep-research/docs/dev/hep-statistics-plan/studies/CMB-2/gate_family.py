"""CMB-2 study gate_family: the unfolding coverage gate of skills/hep-statistics/scripts/unfolding_coverage_gate.py on
the examples/unfolding-coverage problem with a declared family of five truths (task spec Part B section 6.7 CMB-2).
Development record (source repository only).

Problem, family, procedures (arms), toy count, seeds and the reading are in gate_family.prereg.json. Every arm is
evaluated on the same toys: truth t, toy j draws from random.Random(toy_ensemble.toy_seed(seed + t, j)), exactly the
toys of `unfolding_coverage_gate.py gate --seed <seed>` (item i: truth i // toys_per_truth, toy i % toys_per_truth).

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (flat keys)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (the merge file of
                                              batch_campaign.py, or its counts alone; login node)
  config --prereg P                           the response and truths recomputed from the formulas, compared with the
                                              values in the prereg (no toys)
All inputs SYNTHETIC.
"""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

_spec = importlib.util.spec_from_file_location(
    "unfolding_coverage_gate_study", PLUGIN / "skills" / "hep-statistics" / "scripts" / "unfolding_coverage_gate.py")
ucg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ucg)

OUTCOMES = ucg.OUTCOMES


# ------------------------------------------------------------------------------------------------ configuration
def centres(n=10):
    return [j + 0.5 for j in range(n)]


def response_matrix(resolution=0.8, n=10):
    """The response of examples/unfolding-coverage/run.py: Gaussian smearing of the bin centre (resolution in bin
    widths) into unit bins on [0, n), efficiency 0.95 - 0.02 j; R[i][j] = P(reco i | truth j)."""
    cdf = lambda z: 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))  # noqa: E731
    out = []
    for i in range(n):
        out.append([(cdf((i + 1 - c) / resolution) - cdf((i - c) / resolution)) * (0.95 - 0.02 * j)
                    for j, c in enumerate(centres(n))])
    return out


def shape(name: str, x: float) -> float:
    if name == "model":
        return math.exp(-0.35 * x)
    if name == "test":
        return math.exp(-0.25 * x)
    if name == "steep":
        return math.exp(-0.50 * x)
    if name == "bump":
        return math.exp(-0.35 * x) + 0.05 * math.exp(-((x - 6.5) ** 2) / (2 * 0.7 ** 2))
    if name == "broken":
        return math.exp(-0.2 * x) if x < 5 else math.exp(-1.0 - 0.6 * (x - 5))
    raise ValueError(name)


def truth_values(name: str, total=12000.0, n=10):
    w = [shape(name, c) for c in centres(n)]
    s = sum(w)
    return [total * v / s for v in w]


def problem_doc(prereg: dict, truth_names=None) -> dict:
    names = truth_names or [t["name"] for t in prereg["truths"]]
    fam = [t for t in prereg["truths"] if t["name"] in names]
    return {"response": prereg["response"], "truth": prereg["weights_truth"], "truths": fam,
            "joint": prereg["joint"], "rcond": prereg["rcond"], "nominal": prereg["nominal"],
            "alpha": prereg["alpha"], "delta": prereg["delta"], "procedure": prereg["arms"][0]["procedure"]}


def procedures(prereg: dict, n_truth: int) -> list:
    return [ucg.Procedure(dict(a["procedure"], name=a["name"]), n_truth) for a in prereg["arms"]]


# ------------------------------------------------------------------------------------------------ run
def _flat(arm: str, truth: str, cell: dict, settings) -> dict:
    p = f"{arm}.{truth}."
    out = {p + "generated": cell["generated"], p + "joint_covered": cell["joint_covered"]}
    for j, v in enumerate(cell["covered"]):
        out[f"{p}covered_b{j:02d}"] = v
        out[f"{p}sum_estimate_b{j:02d}"] = cell["sum_estimate"][j]
        out[f"{p}sum_estimate_sq_b{j:02d}"] = cell["sum_estimate_sq"][j]
    for o in OUTCOMES:
        out[f"{p}failed_{o}"] = cell["failed"].get(o, 0)
    for k, s in enumerate(settings):
        out[f"{p}chosen_s{k}"] = cell["chosen"].get(repr(s), 0)
    return out


def run_items(prereg: dict, start: int, stop: int) -> dict:
    per = prereg["toys_per_truth"]
    out: dict = {}
    for t, tr in enumerate(prereg["truths"]):
        lo, hi = max(start, t * per), min(stop, (t + 1) * per)
        problem = ucg.Problem(problem_doc(prereg, [tr["name"]]))
        procs = procedures(prereg, problem.n_truth)
        if lo < hi:
            counts = ucg.run_family(problem, procs, prereg["seed"] + t, lo - t * per, hi - t * per)
        else:
            counts = {p.name: {tr["name"]: ucg._empty_cell(problem.n_truth)} for p in procs}
        for p in procs:
            out.update(_flat(p.name, tr["name"], counts[p.name][tr["name"]], p.settings))
    return out


# ------------------------------------------------------------------------------------------------ verdict
def _cell(merged: dict, arm: str, truth: str, n_bins: int, settings) -> dict:
    p = f"{arm}.{truth}."
    return {"generated": merged[p + "generated"], "joint_covered": merged[p + "joint_covered"],
            "covered": [merged[f"{p}covered_b{j:02d}"] for j in range(n_bins)],
            "sum_estimate": [merged[f"{p}sum_estimate_b{j:02d}"] for j in range(n_bins)],
            "sum_estimate_sq": [merged[f"{p}sum_estimate_sq_b{j:02d}"] for j in range(n_bins)],
            "failed": {o: merged[f"{p}failed_{o}"] for o in OUTCOMES},
            "chosen": {repr(s): merged[f"{p}chosen_s{k}"] for k, s in enumerate(settings)}}


def verdict(prereg: dict, merged: dict) -> dict:
    problem = ucg.Problem(problem_doc(prereg))
    req = ucg.toys_required(problem.n_truth, len(problem.truths), problem.nominal, problem.delta, problem.alpha)
    procs = procedures(prereg, problem.n_truth)
    roles = {a["name"]: a["role"] for a in prereg["arms"]}
    arms, incomplete = [], False
    for p in procs:
        counts = {n: _cell(merged, p.name, n, problem.n_truth, p.settings) for n in problem.names}
        if any(c["generated"] != prereg["toys_per_truth"] for c in counts.values()):
            incomplete = True
        res = ucg.verdict(problem, counts, req)
        arms.append({"arm": p.name, "role": roles[p.name], "procedure": p.record(), "gate_verdict": res["verdict"],
                     "failing_tests": res["failing_tests"], "min_margin": res["min_margin"],
                     "max_failed_fraction": res["max_failed_fraction"], "truths": res["truths"]})
    by = {a["arm"]: a for a in arms}
    tested = [a for a in arms if a["role"] == "tested"]
    controls = [a for a in arms if a["role"] == "negative-control"]
    if incomplete:
        study, reason = "inconclusive", "a truth of an arm does not have toys_per_truth toys"
    elif any(c["gate_verdict"] != "fail" for c in controls):
        study, reason = "inconclusive", "the negative control did not fail the gate (prereg reading)"
    elif all(a["gate_verdict"] == "pass" for a in tested):
        study, reason = "pass", "every tested arm passes the gate; the negative control fails it"
    else:
        study, reason = "fail", "a tested arm does not pass the gate"
    return {"study": prereg["study"], "tests_per_arm": req["tests"], "toys_required": req["required"],
            "threshold": problem.nominal - problem.delta, "arms": arms,
            "summary": {a: by[a]["gate_verdict"] for a in by}, "verdict": study, "reason": reason}


def check_config(prereg: dict) -> dict:
    r = response_matrix(prereg["resolution_in_bin_widths"], prereg["bins"])
    dr = max(abs(a - b) for ra, rb in zip(r, prereg["response"]) for a, b in zip(ra, rb))
    dt = max(abs(a - b) for t in prereg["truths"] for a, b in zip(truth_values(t["name"]), t["values"]))
    dw = max(abs(a - b) for a, b in zip(truth_values("model"), prereg["weights_truth"]))
    return {"max_abs_response_difference": dr, "max_abs_truth_difference": dt, "max_abs_weights_difference": dw,
            "match": dr <= 1e-12 and dt <= 1e-9 and dw <= 1e-9}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    c = sub.add_parser("config")
    c.add_argument("--prereg", required=True)
    args = ap.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.command == "config":
        res = check_config(prereg)
        print(json.dumps(res, indent=1))
        return 0 if res["match"] else 1
    if args.command == "run":
        if not 0 <= args.start < args.stop <= prereg["items"]:
            print(f"range [{args.start}, {args.stop}) outside the {prereg['items']} items", file=sys.stderr)
            return 2
        counts = run_items(prereg, args.start, args.stop)
        Path(args.out).write_text(json.dumps(counts, indent=1) + "\n", encoding="utf-8")
        return 0
    merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    merged = merged.get("results") or merged.get("merged") or merged  # batch_campaign merge nests the counts
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

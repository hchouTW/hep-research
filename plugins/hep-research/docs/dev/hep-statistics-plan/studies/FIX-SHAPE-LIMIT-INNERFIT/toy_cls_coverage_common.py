"""Shared code of the T2-F2 coverage studies profile_cls_coverage and shape_limit_coverage (task spec Part B section
7.1 item 2, the coverage part of the four-part set, for two Step 0 default tools of R4: likelihood_limits.py
profile-cls and shape-limit --cls-toys; T2 follow-up plan, section T2-F2). Development record (source repository
only); not a command-line tool (see the two study scripts).

Each pseudo-experiment (outer toy) j of configuration k draws its data from the truth with
random.Random(toy_ensemble.toy_seed(seed + k, j)), runs the tool end to end through its command line
(likelihood_limits.main, in process, stdout captured as the JSON a user reads) with a tool seed taken from the same
generator after the data, and counts the 95% CL upper limit as covering when the run is ok (exit 0) and its limit is
at least the true signal. Every other outcome (incomplete, failed, rejected, no limit) counts as not covering
(count-as-noncovering) and is counted by kind.

Truth and data:
- profile-cls: n ~ Poisson(s_true + b_true), and the auxiliary background estimate b0 = max(b_true + sigma_b z, 0),
  z ~ N(0, 1) (the tool's own auxiliary model, likelihood_limits._aux1); the tool gets --n n --b b0 --sigma-b sigma_b.
- shape-limit: n_i ~ Poisson(mu_true s_i + b_i) (all nuisances true at 0), and one auxiliary measurement a_k ~ N(0, 1)
  per nuisance. The input format fixes every auxiliary measurement at 0, so the card is recentered on a (recentered):
  with theta = theta' + a the likelihood with the auxiliary measurements at a equals the recentered card's likelihood
  with them at 0, exactly, for the nuisance kinds the study cards use (Gaussian or log-normal normalizations, and
  shapes whose up and down shifts are equal and opposite, so that code0 interpolation is linear). This is what a user
  does when the nominal templates are taken at the measured nuisance values. A test checks the identity
  (tests/core/test_four_part_t2f2.py).
"""
import contextlib
import io
import json
import math
import os
import random
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "INF-1"))

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats.model_spec import poisson_draw  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402
from neyman_coverage_common import delta, toy_count  # noqa: E402,F401  (INF-1 harness: the CMB-2 toy-count rule)

EXIT_OUTCOMES = {0: "ok", 1: "failed", 2: "rejected", 3: "incomplete"}
SHAPE_TOY_CLS_KEYS = ("unresolved", "not_reached", "not_method_switched", "inner_failed_fit_toys")


def run_tool(argv: list) -> tuple[int, dict]:
    """likelihood_limits.main(argv) in process: (exit code, the JSON it printed)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        code = ll.main([str(a) for a in argv])
    return code, json.loads(buf.getvalue())


# ------------------------------------------------------------------ recentering of a shape-limit card
def check_card(doc: dict) -> None:
    """The nuisance kinds for which recentered() is exact; anything else is refused."""
    for d in doc.get("nuisances", []):
        if d["kind"].endswith("_norm"):
            if d.get("constraint", d.get("prior", "gaussian")) not in ("gaussian", "lognormal") or "hi" in d:
                raise ValueError(f"{d['name']}: only sigma normalizations with a Gaussian or log-normal constraint")
        else:
            base = [x["b"] if d["kind"] == "background_shape" else x["s"] for x in doc["bins"]]
            if d.get("interpolation", "code0") != "code0" or any(
                    abs((u - v) - (v - w)) > 1e-12 * max(1.0, abs(v)) for u, v, w in zip(d["up"], base, d["down"])):
                raise ValueError(f"{d['name']}: only code0 shapes with equal and opposite up and down shifts")
    if "correlation" in doc:
        raise ValueError("correlated nuisances are not recentered")


def _norm_factor(d: dict, t: float) -> float:
    return math.exp(d["sigma"] * t) if d.get("constraint", d.get("prior")) == "lognormal" else 1.0 + d["sigma"] * t


def recentered(doc: dict, counts: list, aux: list) -> dict:
    """The card with observed counts `counts` and auxiliary measurements `aux` (one per nuisance, in order) expressed
    as an input whose auxiliary measurements are all at 0 (module docstring)."""
    check_card(doc)
    nuis = doc.get("nuisances", [])
    out_bins = [dict(x) for x in doc["bins"]]
    shifted = {"b": [x["b"] for x in doc["bins"]], "s": [x["s"] for x in doc["bins"]]}
    for d, a in zip(nuis, aux):
        if d["kind"].endswith("_shape"):
            key = "b" if d["kind"] == "background_shape" else "s"
            base = [x[key] for x in doc["bins"]]
            shifted[key] = [v + a * (u - c) for v, u, c in zip(shifted[key], d["up"], base)]
    scale = {"b": 1.0, "s": 1.0}
    new_nuis = []
    for d, a in zip(nuis, aux):
        e = dict(d)
        if d["kind"].endswith("_norm"):
            key = "b" if d["kind"] == "background_norm" else "s"
            f = _norm_factor(d, a)
            if not f > 0.0:
                raise ValueError(f"{d['name']}: normalization factor {f} <= 0 at the auxiliary value")
            scale[key] *= f
            if d.get("constraint", d.get("prior", "gaussian")) == "gaussian":
                e["sigma"] = d["sigma"] / f
        new_nuis.append(e)
    for i, x in enumerate(out_bins):
        x["n"] = int(counts[i])
        x["b"] = shifted["b"][i] * scale["b"]
        x["s"] = shifted["s"][i] * scale["s"]
    for d, e in zip(nuis, new_nuis):
        if d["kind"].endswith("_shape"):
            key = "b" if d["kind"] == "background_shape" else "s"
            base = [x[key] for x in doc["bins"]]
            step = [(u - c) * scale[key] for u, c in zip(d["up"], base)]
            e["up"] = [x[key] + st for x, st in zip(out_bins, step)]
            e["down"] = [x[key] - st for x, st in zip(out_bins, step)]
    out = {k: v for k, v in doc.items() if k not in ("bins", "nuisances")}
    out["bins"], out["nuisances"] = out_bins, new_nuis
    return out


# ------------------------------------------------------------------ counts, verdict
def keys_for(names, extra=()) -> list:
    base = ("toys", "covered", "covered_any_status", "mc_upper_covered", *EXIT_OUTCOMES.values(), "limit_missing",
            *extra)
    return [f"{c}_{w}" for c in names for w in base]


def verdict(prereg: dict, merged: dict) -> dict:
    """CMB-2 pattern (Part B section 7.1 item 2): every configuration's coverage >= cl - delta, delta =
    min(0.03, 0.3 (1 - cl)); inconclusive unless every configuration has its preregistered toy count."""
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    per, cl = prereg["toys_per_configuration"], prereg["cl"]
    rows, ok, complete = [], True, True
    for c in prereg["configurations"]:
        name = c["name"]
        n = counts.get(f"{name}_toys", 0)
        complete &= n == per
        k = counts.get(f"{name}_covered", 0)
        c_hat = k / n if n else float("nan")
        passed = n > 0 and c_hat >= cl - delta(cl)
        ok &= passed
        row = {"configuration": name, "toys": n, "covered": k, "coverage": c_hat,
               "binomial_error": math.sqrt(max(c_hat * (1.0 - c_hat), 0.0) / n) if n else float("nan"),
               "threshold": cl - delta(cl), "pass": passed,
               "outcomes": {w: counts.get(f"{name}_{w}", 0) for w in
                            (*EXIT_OUTCOMES.values(), "limit_missing", *prereg.get("extra_counts", ()))},
               "coverage_any_status": counts.get(f"{name}_covered_any_status", 0) / n if n else float("nan"),
               "coverage_of_mc_range_upper_end": counts.get(f"{name}_mc_upper_covered", 0) / n if n else float("nan")}
        rows.append({**{k2: c[k2] for k2 in c if k2 != "name"}, **row})
    return {"study": prereg["study"], "m": prereg["m"], "rows": rows,
            "verdict": "inconclusive" if not complete else ("pass" if ok else "fail")}


def tally(out: dict, name: str, code: int, result: dict, limit, mc_upper, truth: float) -> None:
    """Add one outer toy's outcome to the additive counts."""
    out[f"{name}_toys"] += 1
    out[f"{name}_{EXIT_OUTCOMES.get(code, 'rejected')}"] += 1
    if limit is None:
        out[f"{name}_limit_missing"] += 1
    else:
        out[f"{name}_covered_any_status"] += int(limit >= truth)
        out[f"{name}_covered"] += int(code == 0 and limit >= truth)
    out[f"{name}_mc_upper_covered"] += int(mc_upper is not None and mc_upper >= truth)


def main_for(run) -> "callable":
    def main(argv=None) -> int:
        import argparse
        ap = argparse.ArgumentParser(description="T2-F2 toy-CLs limit coverage study")
        sub = ap.add_subparsers(dest="cmd", required=True)
        r = sub.add_parser("run")
        r.add_argument("--prereg", required=True)
        r.add_argument("--start", type=int, required=True)
        r.add_argument("--stop", type=int, required=True)
        r.add_argument("--out", required=True)
        v = sub.add_parser("verdict")
        v.add_argument("--prereg", required=True)
        v.add_argument("--merged", required=True)
        args = ap.parse_args(argv)
        prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
        if args.cmd == "run":
            if not 0 <= args.start < args.stop <= prereg["items"]:
                print(f"range [{args.start}, {args.stop}) outside the {prereg['items']} items", file=sys.stderr)
                return 2
            Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n",
                                      encoding="utf-8")
            return 0
        res = verdict(prereg, json.loads(Path(args.merged).read_text(encoding="utf-8")))
        print(json.dumps(res, indent=1))
        return 0 if res["verdict"] == "pass" else 1
    return main


# ------------------------------------------------------------------ the two studies' toy loops
def run_profile_cls(prereg: dict, start: int, stop: int) -> dict:
    confs, per = prereg["configurations"], prereg["toys_per_configuration"]
    out = dict.fromkeys(keys_for([c["name"] for c in confs]), 0)
    for i in range(start, min(stop, per * len(confs))):
        k, j = divmod(i, per)
        c = confs[k]
        rng = random.Random(toy_seed(prereg["seed"] + k, j))
        n = poisson_draw(rng, c["s_true"] + c["b_true"])
        b0 = max(c["b_true"] + c["sigma_b"] * rng.gauss(0.0, 1.0), 0.0)
        tool_seed = rng.getrandbits(63)
        code, res = run_tool(["profile-cls", "--n", n, "--b", repr(b0), "--sigma-b", repr(c["sigma_b"]),
                              "--seed", tool_seed, *prereg["tool_arguments"]])
        mc = res.get("observed_limit_mc_range") or [None, None]
        tally(out, c["name"], code, res, res.get("observed_upper_limit"), mc[1], c["s_true"])
    return out


def run_shape_limit(prereg: dict, start: int, stop: int) -> dict:
    confs, per = prereg["configurations"], prereg["toys_per_configuration"]
    cards = {m["name"]: m["doc"] for m in prereg["models"]}
    out = dict.fromkeys(keys_for([c["name"] for c in confs], SHAPE_TOY_CLS_KEYS), 0)
    workdir = Path(tempfile.mkdtemp(prefix="t2f2-shape-", dir=os.environ.get("TMPDIR")))
    try:
        for i in range(start, min(stop, per * len(confs))):
            k, j = divmod(i, per)
            c = confs[k]
            doc = cards[c["model"]]
            rng = random.Random(toy_seed(prereg["seed"] + k, j))
            counts = [poisson_draw(rng, c["mu_true"] * x["s"] + x["b"]) for x in doc["bins"]]
            aux = [rng.gauss(0.0, 1.0) for _ in doc.get("nuisances", [])]
            tool_seed = rng.getrandbits(63)
            path = workdir / f"toy-{i}.json"
            try:
                path.write_text(json.dumps(recentered(doc, counts, aux)), encoding="utf-8")
            except ValueError:   # the truth draw left the card's domain: the run is counted as rejected
                tally(out, c["name"], 2, {}, None, None, c["mu_true"])
                continue
            code, res = run_tool(["shape-limit", "--input", path, "--seed", tool_seed, *prereg["tool_arguments"]])
            path.unlink()
            toy = res.get("toy_cls") or {}
            mc = toy.get("observed_limit_mc_range") or [None, None]
            tally(out, c["name"], code, res, toy.get("observed_upper_limit"), mc[1], c["mu_true"])
            name = c["name"]
            if toy:
                out[f"{name}_unresolved"] += int(not toy.get("observed_limit_resolved"))
                out[f"{name}_not_reached"] += int("not_reached" in toy)
                out[f"{name}_inner_failed_fit_toys"] += int(toy.get("toys_with_a_failed_fit", 0))
            item = next((x for x in res.get("assumption_ledger", []) if x.get("name") == "asymptotic-counts"), {})
            out[f"{name}_not_method_switched"] += int(item.get("method_switched_to") != "toy_cls")
    finally:
        for p in workdir.glob("*"):
            p.unlink()
        workdir.rmdir()
    return out

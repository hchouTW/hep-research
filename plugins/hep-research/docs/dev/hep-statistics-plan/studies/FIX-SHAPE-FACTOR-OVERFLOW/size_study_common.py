"""Shared code of the T2-F3 p-value size studies (task spec Part B section 7.1 item 2, the coverage part of the
four-part set read as the size of a test, for three Step 0 default tools of R4: likelihood_limits.py
profile-significance and shape-significance, sensitivity_and_gof.py gof; T2 follow-up plan, section T2-F3).
Development record (source repository only); not a command-line tool (see the study scripts).

Each pseudo-experiment j of configuration k draws its data under the null hypothesis from
random.Random(toy_ensemble.toy_seed(seed + k, j)) (numpy.random.default_rng(toy_seed(seed + k, j)) for gof), runs the
tool end to end through its command line (main, in process, stdout captured as the JSON a user reads) with a tool seed
taken from the same generator after the data, and counts a rejection at level alpha when the p-value the run reports
is at most alpha. A toy p-value that no toy reached (estimate None, only bounded) is below every level tested here and
counts as a rejection. Every run that is not ok (failed, rejected, incomplete) or gives no p-value also counts as a
rejection (count-as-rejection: the worst case for a size criterion) and is counted by kind.

Truth and data:
- profile-significance: n ~ Poisson(b_true); the auxiliary background estimate b0 = b_true + sigma_b z, z ~ N(0, 1),
  redrawn while b0 <= 0 (the tool refuses b <= 0; a truncated normal, as the T2-F1 cls-limit coverage, and each
  redraw is counted); the tool gets --n n --b b0 --sigma-b sigma_b.
- shape-significance: n_i ~ Poisson(b_i) (mu = 0, every nuisance true at 0), and one auxiliary measurement a_k ~ N(0, 1)
  per nuisance. The input format fixes every auxiliary measurement at 0, so the card is recentered on a (recentered,
  copied from the T2-F2 study code toy_cls_coverage_common.py of hepstats/t2-f2): with theta = theta' + a the
  likelihood with the auxiliary measurements at a equals the recentered card's likelihood with them at 0, exactly, for
  the nuisance kinds the study cards use. A test checks the identity (tests/core/test_four_part_t2f3.py).
- gof: n_i ~ Poisson(nu_i) with nu the true yields times the unit-normalized templates of the configuration.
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
from statistics import NormalDist

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(1, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats.model_spec import poisson_draw  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

EXIT_OUTCOMES = {0: "ok", 1: "failed", 2: "rejected", 3: "incomplete"}
LEVEL_KEYS = {0.1: "a10", 0.05: "a05", 0.01: "a01", 0.00135: "a3s"}


# ------------------------------------------------------------------ toy-count and tolerance rules
def size_delta(alpha: float) -> float:
    """CMB-2 delta at C = 1 - alpha: min(0.03, 0.3 (1 - C))."""
    return min(0.03, 0.3 * alpha)


def size_toy_count(alpha: float, m: int, family_alpha: float = 0.05) -> int:
    """N >= z^2_{1 - family_alpha / m} C (1 - C) / delta^2 at C = 1 - alpha, and the binomial error <= 0.01."""
    c = 1.0 - alpha
    z = NormalDist().inv_cdf(1.0 - family_alpha / m)
    return max(math.ceil(z * z * c * (1.0 - c) / size_delta(alpha) ** 2), math.ceil(c * (1.0 - c) / 1e-4))


def binomial_tolerance(alpha: float, m: int, toys: int, family_alpha: float = 0.05) -> float:
    """TST-1 rule of section 7.1: z_{1 - family_alpha / m} sigma_binom, sigma_binom = sqrt(alpha (1 - alpha) / N)."""
    return NormalDist().inv_cdf(1.0 - family_alpha / m) * math.sqrt(alpha * (1.0 - alpha) / toys)


# ------------------------------------------------------------------ running a tool in process
CRASH_KINDS = ("OverflowError", "other")  # the exception types counted separately (crashed_<kind>)


def run_main(main, argv: list) -> tuple[int, dict]:
    """main(argv) in process: (exit code, the JSON it printed). A SystemExit is read as the exit code. Any other
    exception the tool raises (a crash: a CLI user gets a traceback and exit 1, no JSON) is caught per run and
    returned as exit 1 with no output fields and "crashed" set to the exception's type name, so that the run is
    tallied as failed with no p-value (a rejection under the preregistered failure policy) instead of ending the
    chunk. (Harness fix of 2026-12-13, after job 8374406; T2-F3 record, Batch runs.)"""
    buf = io.StringIO()
    crashed = None
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = main([str(a) for a in argv])
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 2
        except Exception as exc:  # noqa: BLE001 - every tool crash is a counted run outcome
            code, crashed = 1, type(exc).__name__
    if crashed is not None:
        return 1, {"crashed": crashed}
    try:
        doc = json.loads(buf.getvalue())
    except json.JSONDecodeError:
        doc = {}
    return int(code or 0), doc


def toy_p(tail) -> float | None:
    """The p-value of a toy tail record: its estimate, or 0.0 when no toy reached the observed value (a bound below
    every level tested here); None without a record."""
    if not isinstance(tail, dict):
        return None
    return 0.0 if tail.get("estimate") is None else float(tail["estimate"])


# ------------------------------------------------------------------ recentering of a shape card (from T2-F2)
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


# ------------------------------------------------------------------ counts and verdict
def keys_for(prereg: dict) -> list:
    names = [c["name"] for c in prereg["configurations"]]
    levels = [LEVEL_KEYS[a] for a in prereg["alphas"]]
    recorded = [f"{r}_{LEVEL_KEYS[a]}" for r, alphas in prereg.get("recorded_rejections", {}).items() for a in alphas]
    base = ("toys", *EXIT_OUTCOMES.values(), "p_missing", "crashed", *(f"crashed_{x}" for x in CRASH_KINDS),
            *(f"reject_{x}" for x in levels),
            *(f"recorded_{x}" for x in recorded), *prereg.get("extra_counts", ()))
    return [f"{c}_{w}" for c in names for w in base]


def tally(out: dict, prereg: dict, name: str, code: int, p, recorded: dict | None = None,
          crashed: str | None = None) -> None:
    """Add one run's outcome: p is the graded p-value (None when the run gave none); recorded maps a recorded
    p-value's name to its value (no verdict); crashed is the exception type of a run that crashed (run_main)."""
    out[f"{name}_toys"] += 1
    if crashed is not None:
        out[f"{name}_crashed"] += 1
        out[f"{name}_crashed_{crashed if crashed in CRASH_KINDS else 'other'}"] += 1
    out[f"{name}_{EXIT_OUTCOMES.get(code, 'rejected')}"] += 1
    if p is None:
        out[f"{name}_p_missing"] += 1
    for a in prereg["alphas"]:
        out[f"{name}_reject_{LEVEL_KEYS[a]}"] += int(code != 0 or p is None or p <= a)
    for r, alphas in prereg.get("recorded_rejections", {}).items():
        v = (recorded or {}).get(r)
        for a in alphas:
            out[f"{name}_recorded_{r}_{LEVEL_KEYS[a]}"] += int(v is not None and v <= a)


def verdict(prereg: dict, merged: dict) -> dict:
    """Every (configuration, alpha): the rejection rate within the preregistered bound (rule "size": rate <= alpha +
    delta, delta = min(0.03, 0.3 alpha); rule "tst1-one-sided": rate <= alpha + z_{1-0.05/m} sigma_binom). Verdict
    inconclusive unless every configuration has its preregistered toy count; pass if every comparison passes."""
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    per, m, rule = prereg["toys_per_configuration"], prereg["m"], prereg["size_rule"]
    rows, ok, complete = [], True, True
    for c in prereg["configurations"]:
        name = c["name"]
        n = counts.get(f"{name}_toys", 0)
        complete &= n == per
        for a in prereg["alphas"]:
            k = counts.get(f"{name}_reject_{LEVEL_KEYS[a]}", 0)
            rate = k / n if n else float("nan")
            bound = a + (size_delta(a) if rule == "size" else binomial_tolerance(a, m, max(n, 1)))
            passed = n > 0 and rate <= bound
            ok &= passed
            rows.append({"configuration": name, "alpha": a, "toys": n, "rejections": k, "rate": rate,
                         "binomial_error": math.sqrt(max(rate * (1.0 - rate), 0.0) / n) if n else float("nan"),
                         "bound": bound, "pass": passed,
                         "outcomes": {w: counts.get(f"{name}_{w}", 0) for w in
                                      (*EXIT_OUTCOMES.values(), "p_missing", "crashed",
                                       *(f"crashed_{x}" for x in CRASH_KINDS), *prereg.get("extra_counts", ()))}})
        for r, alphas in prereg.get("recorded_rejections", {}).items():
            for a in alphas:
                k = counts.get(f"{name}_recorded_{r}_{LEVEL_KEYS[a]}", 0)
                rows.append({"configuration": name, "recorded": r, "alpha": a, "toys": n, "rejections": k,
                             "rate": k / n if n else float("nan"), "verdict": "none (recorded)"})
    return {"study": prereg["study"], "m": m, "rule": rule, "rows": rows,
            "verdict": "inconclusive" if not complete else ("pass" if ok else "fail")}


def main_for(run) -> "callable":
    def main(argv=None) -> int:
        import argparse
        ap = argparse.ArgumentParser(description="T2-F3 p-value size study")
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


def _items(prereg: dict, start: int, stop: int):
    confs, per = prereg["configurations"], prereg["toys_per_configuration"]
    for i in range(start, min(stop, per * len(confs))):
        k, j = divmod(i, per)
        yield k, j, confs[k]


# ------------------------------------------------------------------ the study loops
def run_profile_significance(prereg: dict, start: int, stop: int) -> dict:
    out = dict.fromkeys(keys_for(prereg), 0)
    for k, j, c in _items(prereg, start, stop):
        rng = random.Random(toy_seed(prereg["seed"] + k, j))
        n = poisson_draw(rng, c["b_true"])
        b0 = c["b_true"] + c["sigma_b"] * rng.gauss(0.0, 1.0)
        while b0 <= 0.0:
            out[f"{c['name']}_aux_redrawn"] += 1
            b0 = c["b_true"] + c["sigma_b"] * rng.gauss(0.0, 1.0)
        tool_seed = rng.getrandbits(63)
        code, res = run_main(ll.main, ["profile-significance", "--n", n, "--b", repr(b0), "--sigma-b",
                                       repr(c["sigma_b"]), "--seed", tool_seed, *prereg["tool_arguments"]])
        tally(out, prereg, c["name"], code, toy_p(res.get("toy_tail")),
              {"half_chi2": res.get("p_value_half_chi2_asymptotic")}, res.get("crashed"))
    return out


def _shape_run(prereg: dict, start: int, stop: int, graded: str) -> dict:
    cards = {x["name"]: x["doc"] for x in prereg["models"]}
    out = dict.fromkeys(keys_for(prereg), 0)
    workdir = Path(tempfile.mkdtemp(prefix="t2f3-shape-", dir=os.environ.get("TMPDIR")))
    try:
        for k, j, c in _items(prereg, start, stop):
            doc, name = cards[c["model"]], c["name"]
            rng = random.Random(toy_seed(prereg["seed"] + k, j))
            counts = [poisson_draw(rng, x["b"]) for x in doc["bins"]]
            aux = [rng.gauss(0.0, 1.0) for _ in doc.get("nuisances", [])]
            tool_seed = rng.getrandbits(63)
            path = workdir / f"toy-{k}-{j}.json"
            try:
                path.write_text(json.dumps(recentered(doc, counts, aux)), encoding="utf-8")
            except ValueError:   # the draw left the card's domain: counted as a refused run (a rejection)
                tally(out, prereg, name, 2, None)
                continue
            code, res = run_main(ll.main, ["shape-significance", "--input", path, "--seed", tool_seed,
                                           *prereg["tool_arguments"]])
            path.unlink()
            asym = res.get("asymptotic_p_value")
            p = asym if graded == "asymptotic" else toy_p(res.get("toy_tail"))
            tally(out, prereg, name, code, p, {"asymptotic": asym}, res.get("crashed"))
            item = next((x for x in res.get("assumption_ledger", []) if x.get("name") == "asymptotic-counts"), {})
            out[f"{name}_counts_condition_failed"] += int(item.get("result") == "fail")
            out[f"{name}_failed_inner_toys"] += int(res.get("toys_failed") or 0)
    finally:
        for p in workdir.glob("*"):
            p.unlink()
        workdir.rmdir()
    return out


def run_shape_asymptotic(prereg: dict, start: int, stop: int) -> dict:
    return _shape_run(prereg, start, stop, "asymptotic")


def run_shape_toys(prereg: dict, start: int, stop: int) -> dict:
    return _shape_run(prereg, start, stop, "toys")


def run_gof(prereg: dict, start: int, stop: int) -> dict:
    import numpy as np
    import sensitivity_and_gof as sg
    out = dict.fromkeys(keys_for(prereg), 0)
    workdir = Path(tempfile.mkdtemp(prefix="t2f3-gof-", dir=os.environ.get("TMPDIR")))
    shapes = {name: np.asarray(t, float) / float(np.sum(t)) for name, t in prereg["templates"].items()}
    try:
        for k, j, c in _items(prereg, start, stop):
            nu = sum(y * shapes[t] for t, y in c["true_yields"].items())
            rng = np.random.default_rng(toy_seed(prereg["seed"] + k, j))
            counts = rng.poisson(nu)
            tool_seed = int(rng.integers(2 ** 62))
            path = workdir / f"toy-{k}-{j}.json"
            path.write_text(json.dumps({"observed": [int(x) for x in counts],
                                        "templates": {t: prereg["templates"][t] for t in c["fit_templates"]}}),
                            encoding="utf-8")
            code, res = run_main(sg.main, ["gof", "--input", path, "--seed", tool_seed, *prereg["tool_arguments"]])
            path.unlink()
            p = None
            if code == 0 and res.get("status") == "ok":
                p = 0.0 if res.get("p_value") is None else float(res["p_value"])
            tally(out, prereg, c["name"], code, p,
                  {"chi2_reference": (res.get("asymptotic_reference") or {}).get("p_value")},
                  res.get("crashed"))
            out[f"{c['name']}_toy_fits_not_converged"] += int(res.get("toy_fits_not_converged") or 0)
    finally:
        for p in workdir.glob("*"):
            p.unlink()
        workdir.rmdir()
    return out

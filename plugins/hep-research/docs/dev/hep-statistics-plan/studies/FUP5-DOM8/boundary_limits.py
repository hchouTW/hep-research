"""FUP5-DOM8 studies of `resonance_search.py interference-interval` next to the expected-yield positivity bound, after
the fix that accepts a minimum on that bound (user 2026-12-23, FUP4-DOM8 open issue 2, option (b)). Development record
(source repository only); not a command-line tool of the plugin. Two preregistrations use this script ("part"):

coverage (boundary_coverage.prereg.json): the FUP4-DOM8 design at near-bound truths, one of them on the default grid
  of the tool, two with a nuisance that moves the bound, and a few truths far from it. Item i is configuration
  k = i % K, pseudo-experiment j = i // K. The outer draw (numpy default_rng(toy_seed(seed_outer + k, j))), the input of
  a data set with an auxiliary value, and the test at the single grid value g_true are those of
  studies/FUP4-DOM8/limit_coverage.py, whose functions are imported (its file is not edited):
    fc:  intervals.neyman_grid(prob, "feldman-cousins", cl, [g_true], inner_toys, toy_seed(seed_fc + k, j), ensemble)
    cls: intervals.cls_scan(prob, _TwoSided(), cl, [g_true], inner_toys, toy_seed(seed_cls + k, j), ensemble)
  The two methods are evaluated independently: a failure of one does not skip the other (FUP4-DOM8 skipped CLs).

completeness (run_completeness.prereg.json): whole runs of the tool's command line at its default 41 grid values. Item i
  is run type q = i % (2 K) (configuration q // 2, construction fc or cls), pseudo-experiment j = i // (2 K); fc and cls
  of one configuration see the same data set. A run is fit-incomplete when it gives no result for a reason of the
  fits: a failed fit on the data, any failed toy fit, a rejected input or an exception. An unresolved CLs value (no
  background-only toy reaches t_obs: too few toys, a documented property of the construction) is counted on its own.

Every preregistered item is in the denominator (ruling (a) of 2026-12-14). Classes of a coverage result (one
configuration, one method; lo = C - delta, hi = C + delta, all-run coverage C_all, complete-run coverage C_ok):
  pass         C_all >= lo (fc: and C_all <= hi)
  over         fc only: C_all > hi
  coverage     C_all < lo, at least min_complete_runs complete runs, C_ok < lo: the construction under-covers
  incomplete   C_all < lo, at least min_complete_runs complete runs, C_ok >= lo: runs without a result explain it
  no-estimate  C_all < lo and fewer than min_complete_runs complete runs (zero included): C_ok is undefined or too
               uncertain; nothing is said about the coverage of the construction
Run: boundary_limits.py derive|run|verdict --prereg P [--start A --stop B --out F | --merged M].
"""
import argparse
import contextlib
import importlib.util
import io
import json
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("fup4_dom8_limit_coverage_base",
                                               HERE.parent / "FUP4-DOM8" / "limit_coverage.py")
F4 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F4)            # shapes, tool_input, expected, delta, derive; puts the plugin on sys.path

METHODS = ("fc", "cls")
LOST = ("excluded", "observed_fit_failed", "toy_fits_failed", "error", "unresolved")   # reasons of no estimate
COVERAGE_FIELDS = ("toys", "observed_on_bound") + tuple(f"{m}_{x}" for m in METHODS
                                                        for x in ("covered", *LOST, "failed_toys"))
RUN_FIELDS = ("runs", "ok", "fit_incomplete", "data_fit_failed", "toy_fits_failed", "rejected", "error",
              "unresolved_only", "failed_toys", "toy_fits_on_bound")


def configurations(prereg: dict) -> list:
    return prereg["configurations"]


def streams(prereg: dict) -> int:
    """Items of one pseudo-experiment index."""
    return len(configurations(prereg)) * (len(METHODS) if prereg["part"] == "completeness" else 1)


def n_items(prereg: dict) -> int:
    return streams(prereg) * prereg["toys_per_configuration"]


def empty(prereg: dict) -> dict:
    if prereg["part"] == "coverage":
        return {f"{c['name']}_{x}": 0 for c in configurations(prereg) for x in COVERAGE_FIELDS}
    return {f"{c['name']}_{m}_{x}": 0 for c in configurations(prereg) for m in METHODS for x in RUN_FIELDS}


def draw(prereg: dict, k: int, j: int) -> dict:
    """The tool input of pseudo-experiment j of configuration k (as FUP4-DOM8's item)."""
    import numpy as np
    from core.stats.toy_ensemble import toy_seed
    c = configurations(prereg)[k]
    case = prereg["cases"][c["case"]]
    rng = np.random.default_rng(toy_seed(prereg["seed_outer"] + k, j))
    n = rng.poisson(F4.expected(case, c["g_true"], c["theta_true"]))
    aux = float(c["theta_true"] + rng.normal()) if case.get("nuisance_width") else 0.0
    return F4.tool_input(case, list(n), aux)


# ------------------------------------------------------------------------------------------------ items
def coverage_item(prereg: dict, i: int, out: dict, tool) -> None:
    from core.stats import intervals as iv
    from core.stats.toy_ensemble import toy_seed
    confs = configurations(prereg)
    k, j = i % len(confs), i // len(confs)
    nm, g = confs[k]["name"], confs[k]["g_true"]
    out[f"{nm}_toys"] += 1
    spec = tool.load_interference(draw(prereg, k, j), False)
    pt = spec["points"][0]
    if any(a < g < e for a, e in tool._excluded(spec["background"], pt["signal"], pt["interference"],
                                                *spec["g_range"])):
        for m in METHODS:
            out[f"{nm}_{m}_excluded"] += 1             # the tool's grid leaves g_true out
        return
    _model, _reg, prob = tool._bind(spec, pt, prereg["ensemble"])
    glob = prob.fit(None, None)
    if not glob.ok:
        for m in METHODS:
            out[f"{nm}_{m}_observed_fit_failed"] += 1
        return
    out[f"{nm}_observed_on_bound"] += int(tool._on_bound(glob))
    for m in METHODS:
        seed = toy_seed(prereg[f"seed_{m}"] + k, j)
        try:
            if m == "fc":
                res = iv.neyman_grid(prob, "feldman-cousins", prereg["cl"], [g], prereg["inner_toys"], seed,
                                     prereg["ensemble"], plug=None)
                accepted = bool(res["rows"][0]["accepted"])
            else:
                res = iv.cls_scan(prob, tool._TwoSided(), prereg["cl"], [g], prereg["inner_toys"], seed,
                                  prereg["ensemble"])
                v = res["rows"][0]["cls"]
                accepted = None if v is None else v >= 1.0 - prereg["cl"]
        except iv.FitFailed:
            out[f"{nm}_{m}_observed_fit_failed"] += 1
            continue
        except Exception:  # noqa: BLE001  (counted as a run without a result, never hidden)
            out[f"{nm}_{m}_error"] += 1
            continue
        out[f"{nm}_{m}_failed_toys"] += res["failed_toys"]
        if res["failed_toys"]:
            out[f"{nm}_{m}_toy_fits_failed"] += 1      # the tool's run is incomplete
        elif accepted is None:
            out[f"{nm}_{m}_unresolved"] += 1           # cls-unresolved: the tool's run is incomplete
        else:
            out[f"{nm}_{m}_covered"] += int(accepted)


def completeness_item(prereg: dict, i: int, out: dict, tool) -> None:
    from core.stats.toy_ensemble import toy_seed
    q, j = i % streams(prereg), i // streams(prereg)
    k, m = q // len(METHODS), METHODS[q % len(METHODS)]
    key = f"{configurations(prereg)[k]['name']}_{m}"
    out[f"{key}_runs"] += 1
    buf = io.StringIO()
    with tempfile.TemporaryDirectory() as work:
        p = Path(work) / "in.json"
        p.write_text(json.dumps(draw(prereg, k, j)), encoding="utf-8")
        argv = ["interference-interval", "--input", str(p), "--construction", m, "--toys", str(prereg["inner_toys"]),
                "--seed", str(toy_seed(prereg[f"seed_{m}"] + k, j)), "--ensemble", prereg["ensemble"]]
        try:
            with contextlib.redirect_stdout(buf):
                code = tool.main(argv)
            res = json.loads(buf.getvalue())
        except Exception:  # noqa: BLE001  (counted as a run without a result, never hidden)
            out[f"{key}_error"] += 1
            out[f"{key}_fit_incomplete"] += 1
            return
    failed = res.get("failed_toys")
    out[f"{key}_toy_fits_on_bound"] += res.get("toy_fits_on_positivity_bound", 0)
    if code == 2:
        out[f"{key}_rejected"] += 1
        out[f"{key}_fit_incomplete"] += 1
    elif failed is None:                               # no rows: the fit on the data failed
        out[f"{key}_data_fit_failed"] += 1
        out[f"{key}_fit_incomplete"] += 1
    elif failed:
        out[f"{key}_failed_toys"] += failed
        out[f"{key}_toy_fits_failed"] += 1
        out[f"{key}_fit_incomplete"] += 1
    elif res["status"] == "ok":
        out[f"{key}_ok"] += 1
    elif res.get("incomplete_reasons") == ["cls-unresolved"]:
        out[f"{key}_unresolved_only"] += 1
    else:
        out[f"{key}_error"] += 1
        out[f"{key}_fit_incomplete"] += 1


def run(prereg: dict, start: int, stop: int) -> dict:
    if n_items(prereg) != prereg["items"]:
        sys.exit("prereg items do not match configurations x toys_per_configuration")
    if not 0 <= start < stop <= prereg["items"]:
        sys.exit(f"items must satisfy 0 <= start < stop <= {prereg['items']}")
    tool = F4._tool()
    out = empty(prereg)
    one = coverage_item if prereg["part"] == "coverage" else completeness_item
    for i in range(start, stop):
        one(prereg, i, out, tool)
    return out


# ---------------------------------------------------------------------------------------------- derive
def binomial_cdf(k: int, n: int, p: float) -> float:
    return math.fsum(math.comb(n, j) * p ** j * (1.0 - p) ** (n - j) for j in range(k + 1))


def allowed_incomplete(n: int, share: float, alpha: float) -> int:
    """The largest number of fit-incomplete runs of n that still excludes a true share of `share` or more at level
    alpha (exact binomial); -1 when even 0 does not."""
    k = -1
    while binomial_cdf(k + 1, n, share) <= alpha:
        k += 1
    return k


def sizing(prereg: dict) -> dict:
    n = prereg["toys_per_configuration"]
    if prereg["part"] == "coverage":
        return F4.sizing(prereg)                       # the CMB-2 rule, FC two-sided and CLs one-sided
    m = streams(prereg)
    a = prereg["family_alpha"] / m
    k = allowed_incomplete(n, prereg["max_incomplete_share"], a)
    return {"m": m, "alpha_per_test": a, "allowed_fit_incomplete": k,
            "pass_probability": {str(p): binomial_cdf(k, n, p) for p in (0.001, 0.002, 0.005)},
            "items": n_items(prereg)}


def derive(prereg: dict) -> dict:
    """Sizing, regimes, truths from their rules, and per configuration the exact probability that the data set's
    nominal positivity interval contains g_true (the nuisance's auxiliary value moves it). No toys, no seed."""
    d = F4.derive({**prereg, "binomial_error_max": 0.01})
    truths = F4.truth_rule_values({**prereg, "binomial_error_max": 0.01})
    for c in configurations(prereg):
        w = prereg["cases"][c["case"]].get("nuisance_width")
        b = prereg["cases"][c["case"]]["background"]
        low = d["configurations"][c["name"]]["min_expected_count"]
        d["configurations"][c["name"]]["excluded_probability"] = F4.NORMAL.cdf(-low / (b * w)) if w else 0.0
    return {"sizing": sizing(prereg), "cases": d["cases"], "configurations": d["configurations"], "truths": truths}


# --------------------------------------------------------------------------------------------- verdict
def classify(prereg: dict, method: str, n: int, covered: int, lost: int) -> dict:
    dl = F4.delta(prereg["cl"])
    lo, hi = prereg["cl"] - dl, prereg["cl"] + dl
    done = n - lost
    c_all, c_ok = covered / n if n else None, covered / done if done > 0 else None
    if c_all is None:
        cls = "no-estimate"
    elif c_all >= lo:
        cls = "over" if method == "fc" and c_all > hi else "pass"
    elif done < prereg["min_complete_runs"]:
        cls = "no-estimate"
    else:
        cls = "coverage" if c_ok < lo else "incomplete"
    return {"class": cls, "coverage": c_all, "complete_runs": done, "complete_run_coverage": c_ok}


def verdict_coverage(prereg: dict, counts: dict) -> dict:
    rows, short = [], []
    for c in configurations(prereg):
        nm = c["name"]
        n = counts.get(f"{nm}_toys", 0)
        if n != prereg["toys_per_configuration"]:
            short.append(nm)
        for m in METHODS:
            lost = {x: counts.get(f"{nm}_{m}_{x}", 0) for x in LOST}
            k = counts.get(f"{nm}_{m}_covered", 0)
            rows.append({"result": f"{nm}/{m}", "toys": n, "covered": k, "no_estimate": lost,
                         "failed_toys": counts.get(f"{nm}_{m}_failed_toys", 0),
                         "observed_on_bound": counts.get(f"{nm}_observed_on_bound", 0),
                         **classify(prereg, m, n, k, sum(lost.values()))})
    by = {x: [r["result"] for r in rows if r["class"] == x] for x in ("coverage", "no-estimate", "incomplete", "over")}
    v = "inconclusive" if short else "FAIL-coverage" if by["coverage"] else "FAIL-no-estimate" if by["no-estimate"] \
        else "FAIL-incomplete" if by["incomplete"] else "PASS-FC-over-covers" if by["over"] else "PASS"
    return {"study": prereg["study"], "sizing": sizing(prereg), "rows": rows, "classes": by, "short": short,
            "verdict": v}


def verdict_completeness(prereg: dict, counts: dict) -> dict:
    sz = sizing(prereg)
    rows, short = [], []
    for c in configurations(prereg):
        for m in METHODS:
            r = {x: counts.get(f"{c['name']}_{m}_{x}", 0) for x in RUN_FIELDS}
            if r["runs"] != prereg["toys_per_configuration"]:
                short.append(f"{c['name']}/{m}")
            rows.append({"result": f"{c['name']}/{m}", **r,
                         "class": "pass" if r["fit_incomplete"] <= sz["allowed_fit_incomplete"] else "fit-incomplete"})
    bad = [r["result"] for r in rows if r["class"] != "pass"]
    return {"study": prereg["study"], "sizing": sz, "rows": rows, "fit_incomplete": bad, "short": short,
            "verdict": "inconclusive" if short else "FAIL-fit-incomplete" if bad else "PASS"}


def verdict(prereg: dict, merged: dict) -> dict:
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    return (verdict_coverage if prereg["part"] == "coverage" else verdict_completeness)(prereg, counts)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("derive", "run", "verdict"):
        p = sub.add_parser(name)
        p.add_argument("--prereg", required=True)
        if name == "run":
            p.add_argument("--start", type=int, required=True)
            p.add_argument("--stop", type=int, required=True)
            p.add_argument("--out", required=True)
        elif name == "verdict":
            p.add_argument("--merged", required=True)
    args = parser.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.cmd == "run":
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    res = derive(prereg) if args.cmd == "derive" else verdict(prereg, json.loads(Path(args.merged).read_text(
        encoding="utf-8")))
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

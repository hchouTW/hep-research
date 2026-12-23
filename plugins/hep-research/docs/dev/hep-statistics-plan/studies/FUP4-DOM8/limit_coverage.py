"""FUP4-DOM8 coverage study of the limits of `resonance_search.py interference-interval` (gate-4 open item "FC/CLs
coverage of the resonance limits", user 2026-12-19). Development record (source repository only); not a
command-line tool of the plugin.

The tool's two constructions on the coupling g (both signs; nu_k = b_k f_b + g^2 S_k + g I_k):
  fc   intervals.neyman_grid with the Feldman-Cousins ordering (two-sided profile ratio t_g over both signs), a grid
       value accepted when its toy p-value exceeds alpha;
  cls  intervals.cls_scan with resonance_search._TwoSided, s+b toys at g, b toys at g = 0, a grid value accepted when
       CLs = CLs+b / CLb >= alpha (CLs over-covers by construction: CLs >= CLs+b).
Coverage at a true point g_true is the probability that the construction accepts g_true. The toys of one grid value
do not depend on the other grid values (both functions seed every grid value with the same seed), so the tool's
interval contains g_true exactly when the test at the grid value g_true alone accepts; that is what an item runs.

Item i of the preregistration (limit_coverage.prereg.json) is configuration k = i % K, pseudo-experiment j = i // K
(K configurations; toy-major order, so every chunk holds the same mix of configurations). It draws main counts
n ~ Poisson(nu(g_true, theta_true)) and, with a nuisance, the auxiliary value a ~ N(theta_true, 1), from numpy
default_rng(toy_seed(seed_outer + k, j)); the pseudo-experiment is written as the tool's input (an auxiliary value
a is the equivalent input with background b (1 + w a) and width w / (1 + w a): the same likelihood); the tool binds
it (resonance_search.load_interference and _bind: model-spec card, signed global fits over both signs) and fits it;
then
  fc:  intervals.neyman_grid(prob, "feldman-cousins", cl, [g_true], inner_toys, toy_seed(seed_fc + k, j), ensemble)
  cls: intervals.cls_scan(prob, _TwoSided(), cl, [g_true], inner_toys, toy_seed(seed_cls + k, j), ensemble)
exactly as interference_interval calls them. Denominator ruling (a) of 2026-12-14: an observed fit failure, any
failed inner toy (the tool's run is incomplete), an IntervalsError, an unresolved CLs (no b toy reached t_obs: the
tool's run is incomplete) or g_true inside the toy's positivity-excluded interval count as not covering, each also
counted on its own. Report-only counts (no verdict): the chi2_1 (Wilks) acceptance t_obs < 3.841 and the CLs+b
acceptance.

Run: limit_coverage.py derive|run|verdict --prereg P [--start A --stop B --out F | --merged M].
"""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
if str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))

NORMAL = NormalDist()
WILKS_95 = 3.841458820694124            # chi2_1 quantile at 0.95 (report-only acceptance)
COUNT_FIELDS = ("toys", "fc_covered", "cls_covered", "clsb_covered", "wilks_covered", "excluded_by_positivity",
                "observed_fit_failed", "fc_incomplete", "cls_incomplete", "cls_unresolved", "fc_inner_failed",
                "cls_inner_failed")


def _tool():
    spec = importlib.util.spec_from_file_location(
        "resonance_search", PLUGIN / "skills" / "hep-statistics" / "scripts" / "resonance_search.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------------------------------------ cases
def shapes(case: dict) -> tuple:
    """b, S, I and the nuisance width of a declared case (prereg "cases")."""
    nb = case["bins"]
    centre = (nb - 1) / 2.0
    s = [case["signal_peak"] * math.exp(-0.5 * ((k - centre) / case["signal_width_bins"]) ** 2) for k in range(nb)]
    b = [float(case["background"])] * nb
    if case["interference"] == "constant":
        i = [case["r"] * x for x in s]
    elif case["interference"] == "tilted":   # I_k = r S_k (1 + slope (k - centre) / centre)
        i = [case["r"] * x * (1.0 + case["slope"] * (k - centre) / centre) for k, x in enumerate(s)]
    else:
        raise ValueError(f"unknown interference kind {case['interference']!r}")
    return b, s, i, case.get("nuisance_width")


def tool_input(case: dict, observed: list, aux: float = 0.0) -> dict:
    """The resonance_search input of one data set with auxiliary measurement aux (written as the equivalent input)."""
    b, s, i, w = shapes(case)
    doc = {"observed": [int(v) for v in observed], "signal": s, "interference": i, "g_range": list(case["g_range"])}
    if w:
        f = 1.0 + w * aux
        doc["background"] = [x * f for x in b]
        doc["nuisances"] = [{"name": "kb", "width": w / f, "applies_to": "background"}]
    else:
        doc["background"] = b
    return doc


def expected(case: dict, g: float, theta: float) -> list:
    """nu at (g, theta); every configuration has theta_true = 0 (nominal nuisances), where the tool's code-4
    normalization response is exactly 1, so the truth is the tool's model there."""
    if theta != 0.0:
        raise ValueError("configurations are declared at theta_true = 0 only")
    b, s, i, _w = shapes(case)
    return [bk + g * g * sk + g * ik for bk, sk, ik in zip(b, s, i)]


def configurations(prereg: dict) -> list:
    return prereg["configurations"]


def keys(prereg: dict) -> list:
    return [f"{c['name']}_{x}" for c in configurations(prereg) for x in COUNT_FIELDS]


def empty(prereg: dict) -> dict:
    return dict.fromkeys(keys(prereg), 0)


def n_items(prereg: dict) -> int:
    return len(configurations(prereg)) * prereg["toys_per_configuration"]


# ------------------------------------------------------------------------------------------------ one item
def item(prereg: dict, i: int, out: dict, tool) -> None:
    import numpy as np
    from core.stats import intervals as iv
    from core.stats.toy_ensemble import toy_seed
    confs = configurations(prereg)
    k, j = i % len(confs), i // len(confs)
    c = confs[k]
    case = prereg["cases"][c["case"]]
    nm = c["name"]
    alpha = 1.0 - prereg["cl"]
    rng = np.random.default_rng(toy_seed(prereg["seed_outer"] + k, j))
    n = rng.poisson(expected(case, c["g_true"], c["theta_true"]))
    aux = float(c["theta_true"] + rng.normal()) if case.get("nuisance_width") else 0.0
    out[f"{nm}_toys"] += 1
    spec = tool.load_interference(tool_input(case, list(n), aux), False)
    pt = spec["points"][0]
    if any(a < c["g_true"] < e for a, e in tool._excluded(spec["background"], pt["signal"], pt["interference"],
                                                          *spec["g_range"])):
        out[f"{nm}_excluded_by_positivity"] += 1        # the tool's grid drops g_true: not covering (both methods)
        return
    _model, _reg, prob = tool._bind(spec, pt, prereg["ensemble"])
    glob = prob.fit(None, None)
    if not glob.ok:
        out[f"{nm}_observed_fit_failed"] += 1
        return
    toys = prereg["inner_toys"]
    # Feldman-Cousins
    try:
        res = iv.neyman_grid(prob, "feldman-cousins", prereg["cl"], [c["g_true"]], toys,
                             toy_seed(prereg["seed_fc"] + k, j), prereg["ensemble"], plug=None)
    except iv.FitFailed:
        out[f"{nm}_observed_fit_failed"] += 1
        return
    except iv.IntervalsError:
        out[f"{nm}_fc_incomplete"] += 1
        res = None
    if res is not None:
        row = res["rows"][0]
        out[f"{nm}_fc_inner_failed"] += res["failed_toys"]
        if res["failed_toys"]:
            out[f"{nm}_fc_incomplete"] += 1
        else:
            out[f"{nm}_fc_covered"] += int(bool(row["accepted"]))
        t_obs = row["tests"]["two-sided"]["t_obs"]
        out[f"{nm}_wilks_covered"] += int(math.isfinite(t_obs) and t_obs < WILKS_95)
    # CLs
    try:
        cres = iv.cls_scan(prob, tool._TwoSided(), prereg["cl"], [c["g_true"]], toys,
                           toy_seed(prereg["seed_cls"] + k, j), prereg["ensemble"])
    except (iv.FitFailed, iv.IntervalsError):
        out[f"{nm}_cls_incomplete"] += 1
        return
    crow = cres["rows"][0]
    out[f"{nm}_cls_inner_failed"] += cres["failed_toys"]
    if cres["failed_toys"]:
        out[f"{nm}_cls_incomplete"] += 1
        return
    out[f"{nm}_clsb_covered"] += int(crow["clsb"] >= alpha)
    if crow["cls"] is None:
        out[f"{nm}_cls_unresolved"] += 1                 # the tool reports cls-unresolved, incomplete: not covering
        return
    out[f"{nm}_cls_covered"] += int(crow["cls"] >= alpha)


def run(prereg: dict, start: int, stop: int) -> dict:
    if n_items(prereg) != prereg["items"]:
        sys.exit("prereg items do not match configurations x toys_per_configuration")
    if not 0 <= start < stop <= prereg["items"]:
        sys.exit(f"items must satisfy 0 <= start < stop <= {prereg['items']}")
    tool = _tool()
    out = empty(prereg)
    for i in range(start, stop):
        item(prereg, i, out, tool)
    return out


# ---------------------------------------------------------------------------------------------- derive
def delta(cl: float) -> float:
    """CMB-2 tolerance (Part B section 7.1): min(0.03, 0.3 (1 - C))."""
    return min(0.03, 0.3 * (1.0 - cl))


def sizing(prereg: dict) -> dict:
    """Toy count from the point tests (Bonferroni over every test of the family): FC two-sided (each side at
    alpha / (2 m)), CLs one-sided (under-coverage only, alpha / m); N >= z^2 C (1 - C) / delta^2 at the nominal C,
    and the binomial error at the nominal C <= binomial_error_max."""
    k = len(configurations(prereg))
    m = 2 * k
    a, c = prereg["family_alpha"], prereg["cl"]
    z_fc = NORMAL.inv_cdf(1.0 - a / (2 * m))
    z_cls = NORMAL.inv_cdf(1.0 - a / m)
    dl = delta(c)
    n_fc = math.ceil(z_fc * z_fc * c * (1 - c) / dl ** 2)
    n_cls = math.ceil(z_cls * z_cls * c * (1 - c) / dl ** 2)
    n_bin = math.ceil(c * (1 - c) / prereg["binomial_error_max"] ** 2)
    n_min = max(n_fc, n_cls, n_bin)
    return {"configurations": k, "m": m, "z_fc_two_sided": z_fc, "z_cls_one_sided": z_cls, "delta": dl,
            "n_fc": n_fc, "n_cls": n_cls, "n_binomial": n_bin, "n_min": n_min,
            "binomial_error_at_nominal": math.sqrt(c * (1 - c) / prereg["toys_per_configuration"]),
            "items": n_items(prereg)}


def derive(prereg: dict) -> dict:
    """The sizing and, per case, the tool's regime at g = 0 (sigma_g, sigma_h, kappa, constant ratio) and the
    excluded g intervals; per configuration the smallest expected count at the truth and the distance of g_true from
    the nearest positivity bound in sigma_g. Uses no toys and no seed."""
    tool = _tool()
    cases = {}
    for name, case in prereg["cases"].items():
        b, s, i, w = shapes(case)
        spec = tool.load_interference(tool_input(case, [int(round(x)) for x in b]), False)
        _m, reg, _p = tool._bind(spec, spec["points"][0], None)
        cases[name] = {"sigma_g": reg["sigma_g"], "sigma_h": reg["sigma_h"], "constant_ratio": reg["constant_ratio"],
                       "kappa": reg["kappa"], "interference_dominated": reg["interference_dominated"],
                       "excluded_g": tool._excluded(b, s, i, *case["g_range"])}
    confs = {}
    for c in configurations(prereg):
        cs = cases[c["case"]]
        nu = expected(prereg["cases"][c["case"]], c["g_true"], c["theta_true"])
        ends = [e for iv_ in cs["excluded_g"] for e in iv_]
        dist = min((abs(c["g_true"] - e) for e in ends), default=None)
        confs[c["name"]] = {"min_expected_count": min(nu), "g_true_over_sigma_g": c["g_true"] / cs["sigma_g"],
                            "bound_distance_sigma_g": None if dist is None else dist / cs["sigma_g"]}
    return {"sizing": sizing(prereg), "cases": cases, "configurations": confs}


def truth_rule_values(prereg: dict) -> dict:
    """g_true implied by each configuration's rule (prereg "rule": zero, "sigma_g" multiple or "bound_minus_sigma_g"
    or "fixed"), from derive's regime; the committed g_true must equal it to 1e-9 (checked by the fast tier)."""
    d = derive(prereg)
    out = {}
    for c in configurations(prereg):
        cs = d["cases"][c["case"]]
        rule = c["rule"]
        if rule["kind"] == "zero":
            v = 0.0
        elif rule["kind"] == "sigma_g":
            v = rule["multiple"] * cs["sigma_g"]
        elif rule["kind"] == "bound_minus_sigma_g":
            first = min(a for a, _e in cs["excluded_g"] if a > 0)
            v = first - rule["multiple"] * cs["sigma_g"]
        else:
            v = rule["value"]
        out[c["name"]] = v
    return out


# --------------------------------------------------------------------------------------------- verdict
NONCOMPLETE = ("excluded_by_positivity", "observed_fit_failed")


def verdict(prereg: dict, merged: dict) -> dict:
    """Point tests per configuration and method on the all-run coverage (denominator ruling (a)): FC two-sided
    (under: C_hat < C - delta; over: C_hat > C + delta), CLs one-sided (under only). An under-coverage is classed
    "incompleteness" when some runs gave no estimate and the coverage of the complete runs (covered / complete) is
    >= C - delta, otherwise "coverage". Verdict: inconclusive (a configuration short of its toys), FAIL-coverage,
    FAIL-incomplete, PASS-FC-over-covers, PASS, in that order of precedence."""
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    sz = sizing(prereg)
    c_nom, dl = prereg["cl"], sz["delta"]
    lo_thr, hi_thr = c_nom - dl, c_nom + dl
    rows, complete, under_cov, under_inc, over = [], True, [], [], []
    for c in configurations(prereg):
        nm = c["name"]
        g = lambda x, nm=nm: counts.get(f"{nm}_{x}", 0)  # noqa: E731
        n = g("toys")
        complete &= n == prereg["toys_per_configuration"]
        r: dict = {"configuration": nm, "case": c["case"], "regime": c["regime"], "g_true": c["g_true"],
                   "theta_true": c["theta_true"], "toys": n, **{x: g(x) for x in NONCOMPLETE}}
        for meth in ("fc", "cls"):
            k = g(f"{meth}_covered")
            ch = k / n if n else float("nan")
            lost = sum(g(x) for x in NONCOMPLETE) + g(f"{meth}_incomplete") + (g("cls_unresolved") if meth == "cls"
                                                                                 else 0)
            n_ok = n - lost
            m: dict = {"covered": k, "coverage": ch,
                       "binomial_error": math.sqrt(max(ch * (1 - ch), 0.0) / n) if n else None,
                       "incomplete": g(f"{meth}_incomplete"), "inner_failed": g(f"{meth}_inner_failed"),
                       "no_estimate": lost, "no_estimate_share": lost / n if n else None,
                       "complete_runs": n_ok, "complete_run_coverage": k / n_ok if n_ok > 0 else None}
            if meth == "cls":
                m["unresolved"] = g("cls_unresolved")
            m["under"] = not (n > 0 and ch >= lo_thr)
            if m["under"]:
                cause = "incompleteness" if (lost > 0 and m["complete_run_coverage"] is not None
                                             and m["complete_run_coverage"] >= lo_thr) else "coverage"
                m["under_cause"] = cause
                (under_inc if cause == "incompleteness" else under_cov).append(f"{nm}/{meth}")
            if meth == "fc":
                m["over"] = n > 0 and ch > hi_thr
                if m["over"]:
                    over.append(f"{nm}/fc")
            r[meth] = m
        r["report_only"] = {"wilks_coverage": g("wilks_covered") / n if n else None,
                            "clsb_coverage": g("clsb_covered") / n if n else None}
        rows.append(r)
    if not complete:
        v = "inconclusive"
    elif under_cov:
        v = "FAIL-coverage"
    elif under_inc:
        v = "FAIL-incomplete"
    elif over:
        v = "PASS-FC-over-covers"
    else:
        v = "PASS"
    return {"study": prereg["study"], "sizing": sz, "thresholds": {"under": lo_thr, "fc_over": hi_thr},
            "rows": rows, "under_coverage": under_cov, "under_by_incompleteness": under_inc,
            "fc_over_coverage": over, "verdict": v}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("derive")
    d.add_argument("--prereg", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    args = parser.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.cmd == "derive":
        print(json.dumps({"derived": derive(prereg), "truth_rule_values": truth_rule_values(prereg)}, indent=1))
        return 0
    if args.cmd == "run":
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    print(json.dumps(verdict(prereg, json.loads(Path(args.merged).read_text(encoding="utf-8"))), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""DOM-8 study of `resonance_search.py interference-interval` (task spec Part B section 6.8 DOM-8 acceptance, "the
limits agree with toys"; user decision A4 #5 of 2026-12-18). Development record (source repository only); not a
command-line tool of the plugin.

Two parts, one preregistration (interval_studies.prereg.json), one item list:

fc_coverage   Coverage of the Feldman-Cousins construction at the true coupling (CMB-2 pattern, Part B section 7.1
              item 2). Item j of configuration k draws one pseudo-experiment at (g_true, theta_true): main counts
              Poisson(nu), nu_k = b_k (1 + w theta_true) + g_true^2 S_k + g_true I_k, and the auxiliary measurement
              a ~ N(theta_true, 1), from numpy default_rng(toy_seed(seed_fc + k, j)). The tool's input carries no
              auxiliary value (its card measures the nuisance at 0), so the pseudo-experiment is written as the
              equivalent input with background b (1 + w a) and width w / (1 + w a): then
              b (1 + w a)(1 + (w / (1 + w a)) theta') = b (1 + w (a + theta')) with theta' ~ N(0, 1), the same
              likelihood. The tool binds that input (resonance_search.load_interference, _bind: the signed fits,
              both signs of g), fits it (a failed global fit: fit-converged, not covering) and runs the Neyman test
              at g_true with intervals.neyman_grid (feldman-cousins, the call interference_interval makes, at the grid
              value g_true alone: the toys of one grid value do not depend on the others), --toys inner toys of the
              declared ensemble, inner seed toy_seed(seed_inner + k, j). The interval contains g_true exactly when that
              test accepts. A run with any failed inner toy fit is incomplete in the tool (toy-fits-failed) and counts
              as not covering (denominator ruling (a)), as does an observed fit failure.

cls_agreement The tool's toy CLs (intervals.cls_scan with the two-sided t_g of resonance_search._TwoSided, the call
              interference_interval makes, at one g) against an independent brute-force toy CLs written here (numpy
              Poisson and Gaussian draws, a vectorized profile in the nuisance by damped Newton steps on a dense g grid
              with a bounded scalar refinement; no code of intervals.py, model_spec.py or toy_ensemble.py), on fixed
              observed data, R1 agreement rule. Both implementations generate the s+b toys at (g, theta_hat_hat(g))
              and the b toys at (0, theta_hat_hat(0)), conditional on the data, with the auxiliary value fluctuated
              (conditional-fluctuated-aux). Each comparison is split into blocks of toys; a block of the tool is one
              cls_scan call with seed seed_cls_tool + stride c + 2 b (its b-only toys use that seed + 1), a block of the
              reference uses seed seed_cls_ref + stride c + 2 b (s+b) and + 1 (b). Counts add over blocks.

Run: interval_studies.py derive|run|verdict --prereg P [--start --stop --out | --merged M].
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
    else:   # "tilted": I_k = r S_k (1 + slope (k - centre) / centre), negative in every bin for |slope| < 1
        i = [case["r"] * x * (1.0 + case["slope"] * (k - centre) / centre) for k, x in enumerate(s)]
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
    b, s, i, w = shapes(case)
    f = 1.0 + (w or 0.0) * theta
    return [bk * f + g * g * sk + g * ik for bk, sk, ik in zip(b, s, i)]


def all_keys(prereg: dict) -> list:
    out = []
    for c in prereg["fc_coverage"]["configurations"]:
        out += [f"{c['name']}_{x}" for x in ("toys", "covered", "observed_fit_failed", "incomplete",
                                              "excluded_by_positivity", "inner_failed")]
    for c in prereg["cls_agreement"]["comparisons"]:
        for impl in ("tool", "ref"):
            out += [f"{c['id']}_{impl}_{x}" for x in ("blocks", "k_sb", "n_sb", "k_b", "n_b", "failed")]
        out.append(f"{c['id']}_tool_t_obs_sum")
        out.append(f"{c['id']}_ref_t_obs_sum")
    return out


# --------------------------------------------------------------------------------------------- fc coverage
def fc_item(prereg: dict, k: int, j: int, out: dict, tool) -> None:
    import numpy as np
    from core.stats import intervals as iv
    from core.stats.toy_ensemble import toy_seed
    fc = prereg["fc_coverage"]
    c = fc["configurations"][k]
    case = prereg["cases"][c["case"]]
    rng = np.random.default_rng(toy_seed(fc["seed"] + k, j))
    nu = expected(case, c["g_true"], c["theta_true"])
    n = rng.poisson(nu)
    aux = float(c["theta_true"] + rng.normal()) if case.get("nuisance_width") else 0.0
    out[f"{c['name']}_toys"] += 1
    spec = tool.load_interference(tool_input(case, list(n), aux), False)
    exc = tool._excluded(spec["background"], spec["points"][0]["signal"], spec["points"][0]["interference"],
                         *spec["g_range"])
    if any(a < c["g_true"] < e for a, e in exc):
        out[f"{c['name']}_excluded_by_positivity"] += 1   # the tool's grid drops g_true: not covering
        return
    _model, _reg, prob = tool._bind(spec, spec["points"][0], fc["ensemble"])
    glob = prob.fit(None, None)
    if not glob.ok:
        out[f"{c['name']}_observed_fit_failed"] += 1
        return
    try:
        res = iv.neyman_grid(prob, "feldman-cousins", fc["cl"], [c["g_true"]], fc["inner_toys"],
                             toy_seed(fc["seed_inner"] + k, j), fc["ensemble"], plug=None)
    except iv.FitFailed:
        out[f"{c['name']}_observed_fit_failed"] += 1
        return
    except iv.IntervalsError:
        out[f"{c['name']}_incomplete"] += 1
        return
    out[f"{c['name']}_inner_failed"] += res["failed_toys"]
    if res["failed_toys"]:
        out[f"{c['name']}_incomplete"] += 1
        return
    out[f"{c['name']}_covered"] += int(bool(res["rows"][0]["accepted"]))


# ------------------------------------------------------------------------------------------- cls (tool)
def cls_tool_block(prereg: dict, ci: int, blk: int, out: dict, tool) -> None:
    from core.stats import intervals as iv
    cl = prereg["cls_agreement"]
    c = cl["comparisons"][ci]
    case = prereg["cases"][c["case"]]
    spec = tool.load_interference(tool_input(case, cl["observed"][c["case"]]), False)
    _model, _reg, prob = tool._bind(spec, spec["points"][0], cl["ensemble"])
    seed = cl["seed_tool"] + cl["seed_stride"] * ci + 2 * blk
    key = f"{c['id']}_tool"
    out[f"{key}_blocks"] += 1
    try:
        res = iv.cls_scan(prob, tool._TwoSided(), 0.95, [c["g"]], cl["toys_per_block"], seed, cl["ensemble"])
    except (iv.FitFailed, iv.IntervalsError):
        out[f"{key}_failed"] += 2 * cl["toys_per_block"]
        return
    row = res["rows"][0]
    for x in ("k_sb", "n_sb", "k_b", "n_b"):
        out[f"{key}_{x}"] += row[x]
    out[f"{key}_failed"] += res["failed_toys"]
    out[f"{key}_t_obs_sum"] += row["q_obs"]


# -------------------------------------------------------------------------------------- cls (reference)
class Reference:
    """Independent brute-force profile likelihood of nu_k = b_k (1 + w theta) + g^2 S_k + g I_k with the unit
    Gaussian constraint (theta - a)^2 / 2: -ln L = sum (nu - n ln nu) (+ constant), +inf where some nu <= 0."""

    def __init__(self, case: dict, grid_points: int):
        import numpy as np
        b, s, i, w = shapes(case)
        self.np = np
        self.b, self.s, self.i = (np.asarray(v, float) for v in (b, s, i))
        self.w = float(w or 0.0)
        self.lo, self.hi = case["g_range"]
        self.grid = np.linspace(self.lo, self.hi, grid_points)

    def _c(self, g):
        g = self.np.atleast_1d(self.np.asarray(g, float))[:, None]
        return self.b[None, :] + g * g * self.s[None, :] + g * self.i[None, :]

    def profile(self, g, n, a):
        """(profiled -ln L, theta_hat_hat) at each g (arrays)."""
        np = self.np
        c = self._c(g)
        n = np.asarray(n, float)[None, :]
        if self.w == 0.0:
            ok = np.all(c > 0, axis=1)
            cc = np.where(c > 0, c, 1.0)
            val = np.sum(cc - n * np.log(cc), axis=1)
            return np.where(ok, val, np.inf), np.zeros(c.shape[0])
        d = self.b[None, :] * self.w
        # feasible theta: c + d theta > 0 in every bin
        th_min = np.max(-c / d, axis=1) + 1e-9
        th = np.maximum(np.full(c.shape[0], float(a)), th_min + 1e-6)
        for _ in range(60):
            nu = c + d * th[:, None]
            g1 = np.sum(d * (1.0 - n / nu), axis=1) + (th - a)
            g2 = np.sum(d * d * n / (nu * nu), axis=1) + 1.0
            step = g1 / g2
            updated = th - step
            bad = updated <= th_min
            updated = np.where(bad, 0.5 * (th + th_min), updated)
            if np.all(np.abs(updated - th) < 1e-12 * np.maximum(1.0, np.abs(th))):
                th = updated
                break
            th = updated
        nu = c + d * th[:, None]
        val = np.sum(nu - n * np.log(nu), axis=1) + 0.5 * (th - a) ** 2
        return val, th

    def minimum(self, n, a) -> float:
        from scipy.optimize import minimize_scalar
        np = self.np
        vals, _ = self.profile(self.grid, n, a)
        k = int(np.argmin(vals))
        best = float(vals[k])
        lo, hi = self.grid[max(0, k - 1)], self.grid[min(len(self.grid) - 1, k + 1)]
        if hi > lo:
            r = minimize_scalar(lambda x: float(self.profile([x], n, a)[0][0]), bounds=(lo, hi), method="bounded",
                                options={"xatol": 1e-10})
            if math.isfinite(r.fun):
                best = min(best, float(r.fun))
        return best

    def t(self, g: float, n, a) -> float:
        v, _ = self.profile([g], n, a)
        return max(0.0, 2.0 * (float(v[0]) - self.minimum(n, a)))


def cls_ref_block(prereg: dict, ci: int, blk: int, out: dict) -> None:
    import numpy as np
    from core.stats.toy_ensemble import toy_seed
    cl = prereg["cls_agreement"]
    c = cl["comparisons"][ci]
    case = prereg["cases"][c["case"]]
    ref = Reference(case, cl["reference_grid_points"])
    n_obs = cl["observed"][c["case"]]
    t_obs = ref.t(c["g"], n_obs, 0.0)
    key = f"{c['id']}_ref"
    out[f"{key}_blocks"] += 1
    out[f"{key}_t_obs_sum"] += t_obs
    seed = cl["seed_ref"] + cl["seed_stride"] * ci + 2 * blk
    for g_gen, sd, kk, nn in ((c["g"], seed, "k_sb", "n_sb"), (0.0, seed + 1, "k_b", "n_b")):
        _, th = ref.profile([g_gen], n_obs, 0.0)
        th_gen = float(th[0])
        nu = expected(case, g_gen, th_gen)
        for t_i in range(cl["toys_per_block"]):
            rng = np.random.default_rng(toy_seed(sd, t_i))
            n = rng.poisson(nu)
            a = float(th_gen + rng.normal()) if case.get("nuisance_width") else 0.0
            tv = ref.t(c["g"], n, a)
            if not math.isfinite(tv):
                out[f"{key}_failed"] += 1
                continue
            out[f"{key}_{nn}"] += 1
            out[f"{key}_{kk}"] += int(tv >= t_obs - 1e-9)


# ------------------------------------------------------------------------------------------------ items
def item_map(prereg: dict, i: int) -> tuple:
    fc, cl = prereg["fc_coverage"], prereg["cls_agreement"]
    n_fc = len(fc["configurations"]) * fc["toys_per_configuration"]
    if i < n_fc:
        return ("fc",) + divmod(i, fc["toys_per_configuration"])
    i -= n_fc
    per = 2 * cl["blocks"]
    ci, rest = divmod(i, per)
    impl, blk = divmod(rest, cl["blocks"])
    return ("tool" if impl == 0 else "ref", ci, blk)


def n_items(prereg: dict) -> int:
    fc, cl = prereg["fc_coverage"], prereg["cls_agreement"]
    if 2 * cl["blocks"] > cl["seed_stride"]:
        sys.exit("seed_stride must exceed twice the blocks (disjoint seeds per comparison)")
    return len(fc["configurations"]) * fc["toys_per_configuration"] + len(cl["comparisons"]) * 2 * cl["blocks"]


def run(prereg: dict, start: int, stop: int) -> dict:
    if n_items(prereg) != prereg["items"]:
        sys.exit("prereg items do not match the item map")
    if not 0 <= start < stop <= prereg["items"]:
        sys.exit(f"items must satisfy 0 <= start < stop <= {prereg['items']}")
    tool = _tool()
    out = dict.fromkeys(all_keys(prereg), 0)
    for i in range(start, stop):
        kind, a, b = item_map(prereg, i)
        if kind == "fc":
            fc_item(prereg, a, b, out, tool)
        elif kind == "tool":
            cls_tool_block(prereg, a, b, out, tool)
        else:
            cls_ref_block(prereg, a, b, out)
    return out


# ---------------------------------------------------------------------------------------------- derive
def delta(cl: float) -> float:
    return min(0.03, 0.3 * (1.0 - cl))


def derive(prereg: dict) -> dict:
    fc, cl = prereg["fc_coverage"], prereg["cls_agreement"]
    m_fc = len(fc["configurations"])
    z_fc = NORMAL.inv_cdf(1.0 - prereg["alpha"] / m_fc)
    c = fc["cl"]
    n_cmb2 = math.ceil(z_fc * z_fc * c * (1 - c) / delta(c) ** 2)
    n_bin = math.ceil(c * (1 - c) / 0.01 ** 2)
    m_cls = len(cl["comparisons"])
    z_cls = NORMAL.inv_cdf(1.0 - prereg["alpha"] / (2 * m_cls))
    z_b = NORMAL.inv_cdf(1.0 - prereg["beta"])
    need = []
    for comp in cl["comparisons"]:
        p = comp["pilot"]
        p_sb, clb = p["cls"] * p["clb"], p["clb"]
        kk = (1 - p_sb) / p_sb + (1 - clb) / clb
        need.append(math.ceil(2 * kk * ((z_cls + z_b) / cl["relative_tolerance"]) ** 2))
    cases = {}
    tool = _tool()
    for name, case in prereg["cases"].items():
        b, s, i, w = shapes(case)
        spec = tool.load_interference(tool_input(case, [int(round(x)) for x in b]), False)
        _m, reg, _p = tool._bind(spec, spec["points"][0], None)
        cases[name] = {"sigma_g": reg["sigma_g"], "sigma_h": reg["sigma_h"], "constant_ratio": reg["constant_ratio"],
                       "kappa": reg["kappa"], "excluded_g": tool._excluded(b, s, i, *case["g_range"])}
    near = {}
    for conf in fc["configurations"]:
        nu = expected(prereg["cases"][conf["case"]], conf["g_true"], conf["theta_true"])
        near[conf["name"]] = min(nu)
    return {"m_fc": m_fc, "z_fc": z_fc, "delta": delta(c), "n_cmb2": n_cmb2, "n_binomial": n_bin,
            "toys_per_configuration_min": max(n_cmb2, n_bin), "m_cls": m_cls, "z_cls": z_cls, "z_beta": z_b,
            "cls_toys_needed": need, "cls_toys_min": max(need), "items": n_items(prereg), "cases": cases,
            "min_expected_count_at_truth": near}


# --------------------------------------------------------------------------------------------- verdict
def verdict(prereg: dict, merged: dict) -> dict:
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    fc, cl = prereg["fc_coverage"], prereg["cls_agreement"]
    d = derive(prereg)
    rows, ok, complete = [], True, True
    for conf in fc["configurations"]:
        nm = conf["name"]
        n = counts.get(f"{nm}_toys", 0)
        complete &= n == fc["toys_per_configuration"]
        k = counts.get(f"{nm}_covered", 0)
        c_hat = k / n if n else float("nan")
        passed = n > 0 and c_hat >= fc["cl"] - delta(fc["cl"])
        ok &= passed
        rows.append({"configuration": nm, "case": conf["case"], "g_true": conf["g_true"],
                     "theta_true": conf["theta_true"], "toys": n, "covered": k, "coverage": c_hat,
                     "binomial_error": math.sqrt(max(c_hat * (1 - c_hat), 0.0) / n) if n else None,
                     "threshold": fc["cl"] - delta(fc["cl"]), "pass": passed,
                     **{x: counts.get(f"{nm}_{x}", 0) for x in ("observed_fit_failed", "incomplete",
                                                               "excluded_by_positivity", "inner_failed")}})
    crow, agree, power = [], True, True
    n_req = cl["blocks"] * cl["toys_per_block"]
    for comp in cl["comparisons"]:
        r: dict = {"id": comp["id"], "case": comp["case"], "g": comp["g"]}
        est = {}
        for impl in ("tool", "ref"):
            g = lambda x, impl=impl: counts.get(f"{comp['id']}_{impl}_{x}", 0)  # noqa: E731
            complete &= g("blocks") == cl["blocks"]
            # denominator ruling (a): a failed toy leaves the tool's run incomplete (no estimate), so a comparison
            # with any failed toy, in either implementation, counts as not agreeing (below)
            n_sb, n_b, k_sb, k_b = g("n_sb"), g("n_b"), g("k_sb"), g("k_b")
            r[f"{impl}_failed_toys"] = g("failed")
            if g("failed") or n_sb <= 0 or n_b <= 0 or k_b <= 0 or k_sb <= 0:
                est[impl] = None
                continue
            p_sb, clb = k_sb / n_sb, k_b / n_b
            cls = p_sb / clb
            rel2 = (1 - p_sb) / (n_sb * p_sb) + (1 - clb) / (n_b * clb)
            est[impl] = {"cls": cls, "sigma": cls * math.sqrt(rel2), "p_sb": p_sb, "clb": clb, "failed": g("failed"),
                         "t_obs": g("t_obs_sum") / max(1, g("blocks"))}
        r.update(est)
        if est.get("tool") is None or est.get("ref") is None:
            r["agree"] = False
            agree = False
        else:
            s_comb = math.hypot(est["tool"]["sigma"], est["ref"]["sigma"])
            diff = est["tool"]["cls"] - est["ref"]["cls"]
            r.update({"difference": diff, "sigma_comb": s_comb, "bound": d["z_cls"] * s_comb,
                      "agree": abs(diff) <= d["z_cls"] * s_comb,
                      "power_bound": (d["z_cls"] + d["z_beta"]) * s_comb,
                      "power_ok": (d["z_cls"] + d["z_beta"]) * s_comb
                      <= cl["relative_tolerance"] * 0.5 * (est["tool"]["cls"] + est["ref"]["cls"])})
            agree &= r["agree"]
            power &= r["power_ok"]
        crow.append(r)
    if not complete:
        v = "inconclusive"
    elif not ok or not agree:
        v = "FAIL"
    elif not power:
        v = "insufficient-power"
    else:
        v = "PASS"
    return {"study": prereg["study"], "fc_rows": rows, "cls_rows": crow, "fc_pass": ok, "cls_agree": agree,
            "cls_power": power, "toys_per_comparison": n_req, "verdict": v}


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
        print(json.dumps(derive(prereg), indent=1))
        return 0
    if args.cmd == "run":
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    res = verdict(prereg, json.loads(Path(args.merged).read_text(encoding="utf-8")))
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

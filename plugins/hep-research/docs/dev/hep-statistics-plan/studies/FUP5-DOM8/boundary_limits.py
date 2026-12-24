"""FUP5-DOM8 studies of `resonance_search.py interference-interval` next to the expected-yield positivity bound, after
the fixes that accept a minimum on that bound and that search all of g_range on every free fit (user 2026-12-23,
FUP4-DOM8 open issue 2, option (b); the search by the orchestrator's ruling of the same day). Development record
(source repository only); not a command-line tool of the plugin. Three preregistrations use this script ("part"):

coverage (boundary_coverage.prereg.json): the FUP4-DOM8 design at near-bound truths, with and without a nuisance
  that moves the bound, beyond the excluded interval in two models, and a few far from the bound.
  Item i is configuration k = i % K, pseudo-experiment j = i // K. The outer draw (numpy
  default_rng(toy_seed(seed_outer + k, j))), the input of a data set with an auxiliary value, and the test at the
  single grid value g_true are those of studies/FUP4-DOM8/limit_coverage.py, whose functions are imported (its file is
  not edited):
    fc:  intervals.neyman_grid(prob, "feldman-cousins", cl, [g_true], inner_toys, toy_seed(seed_fc + k, j), ensemble)
    cls: intervals.cls_scan(prob, _TwoSided(), cl, [g_true], inner_toys, toy_seed(seed_cls + k, j), ensemble)
  The two methods are evaluated independently: a failure of one does not skip the other (FUP4-DOM8 skipped CLs).
  For the first check_toys pseudo-experiments of every configuration the fit is compared with an independent minimizer
  (independent_check: own likelihood, dense scan in g, no code of the tool), on the data set that the item uses anyway:
    check_worse  the tool's global minimum lies above the independent one by more than check_nll_tolerance
    check_t      t at g_true differs by more than check_t_tolerance
    check_failed the tool has no good conditional fit at g_true
    check_data_failed  the fit on the data set failed
  One such data set fails the study. A data set that the tool's grid leaves g_true out of is not compared
  (check_excluded). checked + check_excluded + check_data_failed must equal check_toys in every configuration, and
  check_excluded may be at most check_excluded_max; otherwise the configuration is not complete and nothing passes.
  Reported only: check_lower (the tool lies lower) and check_g (equal likelihood, g_hat differs by more than
  check_g_reported: two minima of equal depth).

completeness (run_completeness.prereg.json): whole runs of the tool's command line at its default 41 grid values. Item
  i is run type q = run_order[i % (2 K)] (configuration q // 2, construction fc or cls), pseudo-experiment j = i // (2
  K); fc and cls of one configuration see the same data set. A run is fit-incomplete when it gives no result for a
  reason of the fits: a failed fit on the data, any failed toy fit, a rejected input or an exception. This is the only
  criterion, and the verdict is named after it: "fit-complete", not "pass" or "complete".
  An unresolved CLs value (no background-only toy reaches t_obs: too few toys, a documented property of the
  construction at g values far from the data) ends a CLs run incomplete as well. For data away from g = 0 almost every
  CLs run has some, so "the CLs run ends ok" could not pass by design and is no criterion. Reported beside the verdict
  (cls_unresolved_share), never as a pass: the runs with an unresolved value, the unresolved grid values, and the runs
  where the grid value nearest to g_true is one of them.

fit-check (high_count_fit_check.prereg.json): only that comparison, for models with many events or a wide g_range, whose
  coverage is not studied. Item i as in the coverage part; every pseudo-experiment is compared (check_toys).

Verdicts: a proven failure outranks missing data. FAIL-fit-check needs one failed check; a failed coverage result needs
all toys and a complete fit check of its own configuration; FAIL-fit-incomplete needs more fit-incomplete runs than
allowed. Only without a proven failure do missing items make a verdict inconclusive.

Every preregistered item is in the denominator (ruling (a) of 2026-12-14). Classes of a coverage result (one
configuration, one method; lo = C - delta, hi = C + delta, all-run coverage C_all, complete-run coverage C_ok):
  pass         C_all >= lo (fc: and C_all <= hi)
  over         fc only: C_all > hi
  coverage     C_all < lo, at least min_complete_runs complete runs, C_ok < lo: the construction under-covers
  incomplete   C_all < lo, at least min_complete_runs complete runs, C_ok >= lo: runs without a result explain it
  no-estimate  C_all < lo and fewer than min_complete_runs complete runs (zero included): C_ok is undefined or too
               uncertain; nothing is said about the coverage of the construction
`run` refuses a preregistration whose status does not start with FROZEN, and when a file named in tool_sha256,
base_script_sha256 or script_sha256 differs from the preregistration.
Run: boundary_limits.py derive|left-out|run|verdict --prereg P [--start A --stop B --out F | --merged M].
"""
import argparse
import contextlib
import hashlib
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
COMPARED = ("checked", "check_worse", "check_t", "check_failed", "check_lower", "check_g")   # of one compared data set
CHECKS = (*COMPARED, "check_excluded", "check_data_failed")
CHECK_FAILS = ("check_worse", "check_t", "check_failed", "check_data_failed")
CHECK_ITEMS = ("checked", "check_excluded", "check_data_failed")        # add up to check_toys
LOST = ("excluded", "observed_fit_failed", "toy_fits_failed", "error", "unresolved")   # reasons of no estimate
CHECK_FIELDS = ("toys", *CHECKS)
COVERAGE_FIELDS = ("toys", "observed_on_bound", *CHECKS) + tuple(f"{m}_{x}" for m in METHODS
                                                        for x in ("covered", *LOST, "failed_toys"))
RUN_FIELDS = ("runs", "ok", "fit_incomplete", "data_fit_failed", "toy_fits_failed", "rejected", "error",
              "unresolved_only", "failed_toys", "toy_fits_on_bound", "unresolved_values", "unresolved_at_truth")


_background_input = F4.tool_input


def tool_input(case: dict, observed: list, aux: float = 0.0) -> dict:
    """As FUP4-DOM8's, with the nuisance of a case on the signal when it declares nuisance_on = "signal": the signal
    response scales g^2 S + g I, so an auxiliary value aux is written into S and I and the width follows."""
    if case.get("nuisance_on", "background") == "background":
        return _background_input(case, observed, aux)
    b, s, i, w = F4.shapes(case)
    f = 1.0 + w * aux
    return {"observed": [int(v) for v in observed], "background": b, "signal": [x * f for x in s],
            "interference": [x * f for x in i], "g_range": list(case["g_range"]),
            "nuisances": [{"name": "ks", "width": w / f, "applies_to": "signal"}]}


F4.tool_input = tool_input              # this private copy of the module: derive and truth_rule_values use it too


def check_hashes(prereg: dict) -> None:
    """Stop unless the tool and the scripts are the preregistered files."""
    wanted = [(F4.PLUGIN / p, h) for p, h in prereg["tool_sha256"].items()]
    wanted += [(HERE / p, h) for p, h in {prereg["script"]: prereg["script_sha256"],
                                          **prereg["base_script_sha256"]}.items()]
    bad = [str(p) for p, h in wanted if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != h]
    if bad:
        sys.exit("sha256 differs from the preregistration, nothing was run: " + ", ".join(bad))


def configurations(prereg: dict) -> list:
    return prereg["configurations"]


def streams(prereg: dict) -> int:
    """Items of one pseudo-experiment index."""
    return len(configurations(prereg)) * (len(METHODS) if prereg["part"] == "completeness" else 1)


def n_items(prereg: dict) -> int:
    return streams(prereg) * prereg["toys_per_configuration"]


def empty(prereg: dict) -> dict:
    if prereg["part"] != "completeness":
        fields = COVERAGE_FIELDS if prereg["part"] == "coverage" else CHECK_FIELDS
        return {f"{c['name']}_{x}": 0 for c in configurations(prereg) for x in fields}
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
    return tool_input(case, list(n), aux)


# ------------------------------------------------------------------------------------- independent minimizer
def _response(theta, width: float):
    """Normalization response 1 +- width, HistFactory code 4 (sixth-order polynomial inside |theta| < 1)."""
    import numpy as np
    up, down = 1.0 + width, 1.0 - width
    rows = [[f(s, k) for k in range(1, 7)] for s in (1.0, -1.0) for f in (
        lambda s, k: s ** k, lambda s, k: k * s ** (k - 1), lambda s, k: k * (k - 1) * s ** (k - 2))]
    lu, ld = math.log(up), math.log(down)
    c = np.linalg.solve(np.array(rows), [up - 1.0, up * lu, up * lu * lu, down - 1.0, -down * ld, down * ld * ld])
    theta = np.asarray(theta, dtype=float)
    inside = 1.0 + sum(c[k] * theta ** (k + 1) for k in range(6))
    return np.where(theta >= 1.0, up ** np.maximum(theta, 1.0),
                    np.where(theta <= -1.0, down ** np.maximum(-theta, 1.0), inside))


def own_nll(doc: dict, g, theta):
    """-ln L without constants of the tool input doc (auxiliary value 0) at arrays g and theta; inf where nu < 0."""
    import numpy as np
    g, theta = np.broadcast_arrays(np.asarray(g, dtype=float), np.asarray(theta, dtype=float))
    b, s, i, n = (np.array(doc[k], dtype=float) for k in ("background", "signal", "interference", "observed"))
    fb = fs = np.ones(g.shape)
    for x in doc.get("nuisances", []):
        if x["applies_to"] == "background":
            fb = _response(theta, x["width"])
        else:
            fs = _response(theta, x["width"])
    nu = b * fb[..., None] + (g[..., None] ** 2 * s + g[..., None] * i) * fs[..., None]
    low = (nu < -1e-12 * b).any(-1)
    nu = np.maximum(nu, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        logs = np.where(n > 0, n * np.log(nu), 0.0)
    return np.where(low, np.inf, (nu - logs).sum(-1) + 0.5 * theta ** 2)


def own_profile(doc: dict, g):
    """(min over the nuisance, its position) at an array g: the allowed range by bisection, then golden section."""
    import numpy as np
    g = np.asarray(g, dtype=float)
    if not doc.get("nuisances"):
        return own_nll(doc, g, 0.0), np.zeros(g.shape)
    side = 1.0 if doc["nuisances"][0]["applies_to"] == "background" else -1.0     # direction that raises a low yield
    empty_doc = {**doc, "observed": [0] * len(doc["observed"])}                   # finite exactly where nu >= 0
    good, bad = np.full(g.shape, 12.0 * side), np.full(g.shape, -12.0 * side)
    everywhere = np.isfinite(own_nll(empty_doc, g, bad))
    for _ in range(60):
        mid = 0.5 * (good + bad)
        ok = np.isfinite(own_nll(empty_doc, g, mid))
        good, bad = np.where(ok, mid, good), np.where(ok, bad, mid)
    edge = np.where(everywhere, -12.0 * side, good)
    lo, hi = edge.copy(), np.full(g.shape, 12.0 * side)
    q = (math.sqrt(5.0) - 1.0) / 2.0
    for _ in range(60):
        c, d = hi - q * (hi - lo), lo + q * (hi - lo)
        fc, fd = own_nll(doc, g, c), own_nll(doc, g, d)
        left = np.isfinite(fc) & (fc < fd)
        lo, hi = np.where(left, lo, c), np.where(left, d, hi)
    mid = 0.5 * (lo + hi)
    fe, fm = own_nll(doc, g, edge), own_nll(doc, g, mid)
    return np.where(fe <= fm, fe, fm), np.where(fe <= fm, edge, mid)


def own_minimum(doc: dict) -> tuple:
    """(g, -ln L) of the global minimum in g_range: 2801 points, every local minimum of the scan zoomed in."""
    import numpy as np
    lo, hi = doc["g_range"]
    grid = np.linspace(lo, hi, 2801)
    v = own_profile(doc, grid)[0]
    left, right = np.concatenate(([np.inf], v[:-1])), np.concatenate((v[1:], [np.inf]))
    best = (math.nan, math.inf)
    for j in np.nonzero(np.isfinite(v) & (v <= left) & (v <= right))[0]:
        x, f, h = float(grid[j]), float(v[j]), (hi - lo) / 2800.0
        for _ in range(16):
            near = np.clip(np.linspace(x - h, x + h, 21), lo, hi)
            w = own_profile(doc, near)[0]
            if w.min() <= f:
                x, f = float(near[w.argmin()]), float(w.min())
            h /= 4.0
        if f < best[1]:
            best = (x, f)
    return best


def independent_check(prereg: dict, doc: dict, prob, glob, g: float) -> dict:
    """The CHECKS of one data set: the tool's fits evaluated in the own likelihood, against the own minimum."""
    out = dict.fromkeys(COMPARED, 0)
    out["checked"] = 1
    g_own, low = own_minimum(doc)
    at_tool = float(own_nll(doc, glob.x[0], glob.x[1] if len(glob.x) > 1 else 0.0))
    tol = prereg["check_nll_tolerance"]
    out["check_worse"] = int(not at_tool <= low + tol)
    out["check_lower"] = int(at_tool < low - tol)
    out["check_g"] = int(abs(at_tool - low) <= tol and abs(glob.x[0] - g_own) > prereg["check_g_reported"])
    try:
        t = prob.t_stat(None, g, glob)[0]
    except Exception:  # noqa: BLE001  (a failed conditional fit, counted)
        out["check_failed"] = 1
        return out
    own_t = 2.0 * (float(own_profile(doc, [g])[0][0]) - low)
    out["check_t"] = int(not abs(t - own_t) <= prereg["check_t_tolerance"])
    return out


# ------------------------------------------------------------------------------------------------ items
def coverage_item(prereg: dict, i: int, out: dict, tool) -> None:
    """One pseudo-experiment of the coverage part, or of the fit-check part (which stops after the comparison)."""
    from core.stats import intervals as iv
    from core.stats.toy_ensemble import toy_seed
    confs = configurations(prereg)
    methods = METHODS if prereg["part"] == "coverage" else ()
    k, j = i % len(confs), i // len(confs)
    nm, g = confs[k]["name"], confs[k]["g_true"]
    out[f"{nm}_toys"] += 1
    check = int(j < prereg["check_toys"])
    doc = draw(prereg, k, j)
    spec = tool.load_interference(doc, False)
    pt = spec["points"][0]
    if any(a < g < e for a, e in tool._excluded(spec["background"], pt["signal"], pt["interference"],
                                                *spec["g_range"])):
        out[f"{nm}_check_excluded"] += check
        for m in methods:
            out[f"{nm}_{m}_excluded"] += 1             # the tool's grid leaves g_true out
        return
    _model, _reg, prob = tool._bind(spec, pt, prereg["ensemble"])
    glob = prob.fit(None, None)
    if not glob.ok:
        out[f"{nm}_check_data_failed"] += check
        for m in methods:
            out[f"{nm}_{m}_observed_fit_failed"] += 1
        return
    if methods:
        out[f"{nm}_observed_on_bound"] += int(tool._on_bound(glob))
    if check:
        for x, v in independent_check(prereg, doc, prob, glob, g).items():
            out[f"{nm}_{x}"] += v
    for m in methods:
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
    q, j = prereg["run_order"][i % streams(prereg)], i // streams(prereg)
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
    lost = res.get("unresolved_g") or []
    out[f"{key}_unresolved_values"] += len(lost)
    if lost:
        near = min((r["g"] for r in res["rows"]), key=lambda g: abs(g - configurations(prereg)[k]["g_true"]))
        out[f"{key}_unresolved_at_truth"] += int(near in lost)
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
    if not prereg["status"].startswith("FROZEN"):
        sys.exit(f"the preregistration is not frozen, nothing was run: status {prereg['status'][:40]!r}")
    if n_items(prereg) != prereg["items"]:
        sys.exit("prereg items do not match configurations x toys_per_configuration")
    if prereg["part"] == "completeness" and sorted(prereg["run_order"]) != list(range(streams(prereg))):
        sys.exit("run_order does not hold every run type once")
    if not 0 <= start < stop <= prereg["items"]:
        sys.exit(f"items must satisfy 0 <= start < stop <= {prereg['items']}")
    check_hashes(prereg)
    tool = F4._tool()
    out = empty(prereg)
    one = completeness_item if prereg["part"] == "completeness" else coverage_item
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
    if prereg["part"] == "fit-check":
        seen = 1.0 - (1.0 - prereg["seen_share"]) ** n
        return {"data_sets_per_configuration": n, "seen_probability": seen, "items": n_items(prereg)}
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
        case = prereg["cases"][c["case"]]
        w = case.get("nuisance_width")
        nu = F4.expected(case, c["g_true"], 0.0)
        # one standard deviation of the auxiliary value moves the yield of a bin by w b, or by w |nu - b|
        pulls = [v / (w * (case["background"] if case.get("nuisance_on") != "signal" else case["background"] - v))
                 for v in nu if case.get("nuisance_on") != "signal" or v < case["background"]] if w else []
        d["configurations"][c["name"]]["excluded_probability"] = F4.NORMAL.cdf(-min(pulls)) if pulls else 0.0
    return {"sizing": sizing(prereg), "cases": d["cases"], "configurations": d["configurations"], "truths": truths}


def left_out_share(prereg: dict, case: str, width: float, multiple: float, draws: int, seed: int) -> dict:
    """How often the grid rule leaves g_true out when g_true lies `multiple` sigma_g below the bound and the background
    has a nuisance of this width: exactly, Phi(-nu_min / (b width)), and from `draws` auxiliary values. sigma_g is that
    of the case with this nuisance. No fit and no study seed."""
    import numpy as np
    tool = F4._tool()
    c = {**prereg["cases"][case], "nuisance_width": width}
    b, s, i, _w = F4.shapes(c)
    spec = tool.load_interference(tool_input(c, [int(round(x)) for x in b]), False)
    sigma = tool._bind(spec, spec["points"][0], None)[1]["sigma_g"]
    g = min(a for a, _e in tool._excluded(b, s, i, *c["g_range"]) if a > 0) - multiple * sigma
    low = min(F4.expected(c, g, 0.0))
    aux = np.random.default_rng(seed).normal(size=draws)
    change = np.array(b)[None, :] * (width * aux)[:, None]
    n = int((np.array(F4.expected(c, g, 0.0))[None, :] + change < 0.0).any(1).sum())
    return {"case": case, "width": width, "sigma_g_below": multiple, "g_true": g, "exact": F4.NORMAL.cdf(
        -low / (c["background"] * width)), "left_out": n, "draws": draws, "seed": seed}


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


def fit_check(prereg: dict, counts: dict) -> tuple:
    """(counts per configuration, those with a failed comparison or data fit, those whose items do not add up, those
    with more than check_excluded_max data sets that the grid leaves out: too few comparisons)."""
    checks = {c["name"]: {x: counts.get(f"{c['name']}_{x}", 0) for x in CHECKS} for c in configurations(prereg)}
    wrong = [nm for nm, x in checks.items() if any(x[f] for f in CHECK_FAILS)]
    missing = [nm for nm, x in checks.items() if sum(x[f] for f in CHECK_ITEMS) != prereg["check_toys"]]
    left_out = [nm for nm, x in checks.items() if x["check_excluded"] > prereg["check_excluded_max"]]
    return checks, wrong, missing, left_out


def verdict_fit_check(prereg: dict, counts: dict) -> dict:
    checks, wrong, missing, left_out = fit_check(prereg, counts)
    short = [c["name"] for c in configurations(prereg)
             if counts.get(f"{c['name']}_toys", 0) != prereg["toys_per_configuration"]]
    return {"study": prereg["study"], "sizing": sizing(prereg), "short": short, "fit_check": checks,
            "fit_check_failed": wrong, "fit_check_short": missing, "fit_check_left_out": left_out,
            "verdict": "FAIL-fit-check" if wrong else "inconclusive" if short or missing or left_out else "fits-agree"}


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
    checks, wrong, missing, left_out = fit_check(prereg, counts)
    # a failure counts as proven where the configuration has all its toys and a complete fit check
    open_ = {*short, *missing, *left_out}
    bad = {x: [r for r in by[x] if r.split("/")[0] not in open_] for x in ("coverage", "no-estimate", "incomplete")}
    v = "FAIL-fit-check" if wrong else "FAIL-coverage" if bad["coverage"] \
        else "FAIL-no-estimate" if bad["no-estimate"] else "FAIL-incomplete" if bad["incomplete"] \
        else "inconclusive" if open_ else "PASS-FC-over-covers" if by["over"] else "PASS"
    return {"study": prereg["study"], "sizing": sizing(prereg), "rows": rows, "classes": by, "short": short,
            "fit_check": checks, "fit_check_failed": wrong, "fit_check_short": missing,
            "fit_check_left_out": left_out, "verdict": v}


def verdict_completeness(prereg: dict, counts: dict) -> dict:
    sz = sizing(prereg)
    rows, short = [], []
    for c in configurations(prereg):
        for m in METHODS:
            r = {x: counts.get(f"{c['name']}_{m}_{x}", 0) for x in RUN_FIELDS}
            if r["runs"] != prereg["toys_per_configuration"]:
                short.append(f"{c['name']}/{m}")
            rows.append({"result": f"{c['name']}/{m}", **r,
                         "class": "fit-complete" if r["fit_incomplete"] <= sz["allowed_fit_incomplete"]
                         else "fit-incomplete"})
    bad = [r["result"] for r in rows if r["class"] != "fit-complete"]
    # more than the allowed number of failures in at most N runs: runs that are still missing cannot undo it
    proven = [r["result"] for r in rows if r["result"] in bad and r["runs"] <= prereg["toys_per_configuration"]]
    lost = {r["result"]: r["unresolved_only"] / r["runs"] if r["runs"] else None for r in rows
            if r["result"].endswith("/cls")}
    return {"study": prereg["study"], "sizing": sz, "rows": rows, "fit_incomplete": bad, "short": short,
            "cls_unresolved_share": lost,
            "verdict": "FAIL-fit-incomplete" if proven else "inconclusive" if short else "fit-complete"}


def verdict(prereg: dict, merged: dict) -> dict:
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    return {"coverage": verdict_coverage, "completeness": verdict_completeness,
            "fit-check": verdict_fit_check}[prereg["part"]](prereg, counts)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("derive", "left-out", "run", "verdict"):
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
    if args.cmd == "left-out":
        rows = [left_out_share(prereg, "J", w, m, 100000, 994401) for w in (0.01, 0.02, 0.05, 0.1) for m in (1.0, 3.0)]
        print(json.dumps(rows, indent=1))
        return 0
    if args.cmd == "run":
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    res = derive(prereg) if args.cmd == "derive" else verdict(prereg, json.loads(Path(args.merged).read_text(
        encoding="utf-8")))
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

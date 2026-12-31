"""BDT trainer, part 5: metrics with signed weights, the selection objective, working points, mass sculpting, regression checks.

How the parts work together: bdt_inputs.py.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from statistics import NormalDist

_ASSETS = Path(__file__).resolve().parent
for _folder in (_ASSETS, _ASSETS.parents[2]):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
from bdt_folds import fold_parts  # noqa: E402
from bdt_inputs import InputError, numeric_column  # noqa: E402
from table_reader import is_sentinel  # noqa: E402
from core.stats._poisson import asimov_q0_counting  # noqa: E402  the shared Asimov implementation (hep-statistics R5b)

ASIMOV_NEFF_WARNING = 10  # effective background entries above the best cut
WORKING_POINT_NEFF = 10  # [Proposal] effective entries of each part of a class that the uncertainty of an efficiency needs
CHOICES = 101  # signal efficiencies, at the quantiles of a normal distribution, for which the choice of a cut is repeated
CHOICE_NEFF = 100  # [Proposal] effective validation events below which the choice by a signed RMSE is called noisy
SAME_CUT = 0.42  # [Proposal] chance that two of these choices give the same cut, above which the uncertainty of a chosen cut is null
BIAS_DIFFERENCE = 3.0  # [Proposal] standard deviations between the mean bias with signed and with |w| weights from which a warning names both
SIGNED_DEFINITION = ("signed weights; with negative weights the cumulative weight can cross a quantile more than once: then the middle between the "
                     "first and the last crossing, and null when the net weight is not positive or n_eff min(q, 1 - q) < 1")
TIE_EXCESS = 0.01  # signal efficiency reached above the target, from tied scores, that a warning names
ROUNDING = 1e-12  # a sum of weights below this fraction of the sum of |w| is rounding, not a net weight
BIN_RULE = ("low <= value < high; the last bin includes its upper edge; a column whose values are all single-precision numbers is compared "
            "with the edges in single precision")
UNCERTAINTY_DEFINITION = {
    "signal_efficiency": "net weight of the signal rows with score >= score_cut over that of all signal rows of the same bin (or "
                         "sample); fixed by construction, because the cut is chosen on these rows: at least the target when all "
                         "weights are positive, and more when many signal rows share the score of the cut (signal_fraction_at_cut)",
    "signal_efficiency_uncertainty_fixed_cut": "one standard deviation with which the reached signal_efficiency estimates the "
                                               "efficiency of this cut on independent events of the same simulation",
    "background_efficiency_uncertainty_fixed_cut": "one standard deviation from the background events alone, as if the cut had been "
                                                   "given beforehand",
    "background_efficiency_uncertainty_chosen_cut": "one standard deviation of the background efficiency when the cut is chosen again "
                                                    "on every new sample: var_b + (d eps_b / d eps_s)^2 var_s, with the slope from "
                                                    "the cuts for a signal efficiency that fluctuates about the target by its "
                                                    "uncertainty, plus the variance of jumps between tied scores, without the "
                                                    "roughness that both curves have as finite samples; null "
                                                    "when two repeated choices give the same cut with a chance above 0.42",
    "statistics": "statistics-limited when a part of a class (passing, failing, all) has fewer than 10 effective entries; the "
                  "uncertainties that need it are null and limitations names it. Points just above the limit are a selection: with "
                  "an expected value below it they pass only after an upward fluctuation, and their efficiency is then too high",
    "background_rejection": "1 / background_efficiency; null without a positive net weight above the cut",
    "n_eff": "(sum W)^2 / sum W^2 over events, W = net weight of the rows of one event in that part",
    "unit": "event: the rows with one event key (event_number columns) are one entry of every variance and of n_eff. Correlations "
            "between events (events of one run, or of one simulation seed that share a condition) are not covered",
    "not_covered": "the training (another training sample gives other models, and out-of-fold scores of one sample are not fully "
                   "independent), the choice of the hyperparameters on part of the same events, and differences between "
                   "simulation and data"}
DEFAULTS = {"working_point_efficiencies": [], "asimov_scale": 1.0, "mass_bins": 20}


def check_config(cfg: dict) -> None:
    """The check of working_point_bins; those of objective, mass_column, mass_bins, the Asimov keys and
    working_point_efficiencies are in bdt_inputs.check_config."""
    bins = cfg.get("working_point_bins")
    if bins is None:
        return
    if not isinstance(bins, dict) or set(bins) != {"column", "edges"}:
        raise InputError('working_point_bins must be an object with exactly the keys "column" and "edges"')
    if not isinstance(bins["column"], str) or not bins["column"]:
        raise InputError("working_point_bins: column must be the name of a column")
    edges = bins["edges"]
    if not isinstance(edges, list) or len(edges) < 2 or not all(_is_finite_number(e) for e in edges):
        raise InputError("working_point_bins: edges must be a list of at least two finite numbers")
    if any(not float(low) < float(high) for low, high in zip(edges[:-1], edges[1:])):
        raise InputError("working_point_bins: edges must increase")
    sentinels = cfg.get("missing_values")
    if isinstance(sentinels, dict) and bins["column"] in sentinels and not _is_finite_number(sentinels[bins["column"]]):
        raise InputError(f"missing_values of the bin column {bins['column']!r} must be a finite number")
    if cfg["task"] != "classification":
        raise InputError("working_point_bins applies to a classifier only")
    if not cfg["working_point_efficiencies"]:
        raise InputError("working_point_bins needs working_point_efficiencies, the target signal efficiencies")


def _is_finite_number(value) -> bool:
    try:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    except OverflowError:  # an integer above the range of a float
        return False


def needed_columns(cfg: dict) -> list[str]:
    bins = cfg.get("working_point_bins")
    return ([cfg["mass_column"]] if cfg.get("mass_column") else []) + ([bins["column"]] if bins else [])


# ---------------------------------------------------------------- metrics (signed weights)

def weighted_auc(np, s, y, w):
    order = np.argsort(-s, kind="mergesort")
    s, y, w = s[order], y[order], w[order]
    ws, wb = np.where(y == 1, w, 0.0), np.where(y == 0, w, 0.0)
    ts, tb = ws.sum(), wb.sum()
    if ts == 0 or tb == 0:
        return float("nan")
    # group ties so tied scores share one ROC step
    _, idx = np.unique(-s, return_index=True)
    cs, cb = np.cumsum(ws), np.cumsum(wb)
    ends = np.append(idx[1:] - 1, len(s) - 1)
    tpr = np.concatenate([[0.0], cs[ends] / ts])
    fpr = np.concatenate([[0.0], cb[ends] / tb])
    return float(np.sum((fpr[1:] - fpr[:-1]) * (tpr[1:] + tpr[:-1]) / 2.0))


def asimov_z(s, b):
    if s <= 0 or b <= 0:
        return 0.0
    return math.sqrt(max(asimov_q0_counting(s, b), 0.0))


def best_asimov_cut(np, s, y, w, scale, min_background_neff=None) -> dict:
    """The cut score >= c with the largest Asimov significance: z, score_cut, signal and background (sums above the cut
    times scale) and background_n_eff there. Only distinct scores are cuts: events with equal scores stay together.
    Cuts whose background n_eff is below min_background_neff are not considered. Without a cut of positive
    significance z is 0 and the rest None."""
    order = np.lexsort((w, y, -s))  # weight and label order the ties, so the sums do not depend on the row order
    ss, ys, ws = s[order], y[order], w[order]
    ends = np.flatnonzero(np.append(ss[1:] != ss[:-1], True)) if len(ss) else np.empty(0, dtype=int)
    wb = np.where(ys == 0, ws, 0.0)
    cs = (np.cumsum(np.where(ys == 1, ws, 0.0)) * scale)[ends]
    cb, cb2 = np.cumsum(wb)[ends], np.cumsum(wb * wb)[ends]
    neff = np.divide(cb ** 2, cb2, out=np.zeros(len(ends)), where=cb2 > 0)
    best = {"z": 0.0, "score_cut": None, "signal": None, "background": None, "background_n_eff": None}
    for i, end in enumerate(ends):
        if min_background_neff is not None and neff[i] < min_background_neff:
            continue
        a, b = float(cs[i]), float(cb[i] * scale)
        z = asimov_z(a, b)
        if z > best["z"]:
            best = {"z": z, "score_cut": float(ss[end]), "signal": a, "background": b, "background_n_eff": float(neff[i])}
    return best


def best_asimov(np, s, y, w, scale, min_background_neff=None) -> float:
    return best_asimov_cut(np, s, y, w, scale, min_background_neff)["z"]


def n_eff(np, w):
    sw2 = float(np.sum(w * w))
    return float(np.sum(w)) ** 2 / sw2 if sw2 > 0 else 0.0


def ks_distance(np, a, wa, b, wb):
    """Weighted Kolmogorov distance sup |F_a - F_b| (a distance; no p-value)."""
    grid = np.unique(np.concatenate([a, b]))
    oa, ob = np.argsort(a, kind="mergesort"), np.argsort(b, kind="mergesort")
    fa = np.cumsum(wa[oa]) / wa.sum()
    fb = np.cumsum(wb[ob]) / wb.sum()
    ia = np.searchsorted(a[oa], grid, side="right") - 1
    ib = np.searchsorted(b[ob], grid, side="right") - 1
    va = np.where(ia >= 0, fa[np.clip(ia, 0, None)], 0.0)
    vb = np.where(ib >= 0, fb[np.clip(ib, 0, None)], 0.0)
    return float(np.max(np.abs(va - vb)))


def weighted_rmse(np, pred, truth, w) -> float | None:
    """With the signed weights. None when they have no positive sum, or when the mean square comes out negative."""
    if not _net_weight(np, w):
        return None
    square = np.sum(w * (pred - truth) ** 2) / np.sum(w)
    return float(math.sqrt(square)) if square >= 0 else None


def _net_weight(np, w) -> bool:
    """Whether the weights have a positive sum that is more than rounding."""
    return bool(w.sum() > ROUNDING * np.abs(w).sum())


def _quantiles(np, v, w, probabilities) -> list[float | None]:
    """Weighted quantiles. With a negative weight among the events, those of hep_metrics.signed_quantiles, which are None where the weights
    do not define them."""
    if (w < 0).any():
        from hep_metrics import signed_quantiles  # here, not at the top: it imports NumPy, and --help must work without it
        return signed_quantiles(v, _scaled(np, w), probabilities)
    return [_wquantile(np, v, w, q) for q in probabilities] if _net_weight(np, w) else [None] * len(probabilities)


def _wquantile(np, v, w, q):
    """For weights without a negative one."""
    o = np.argsort(v, kind="mergesort")
    c = np.cumsum(w[o]) / w.sum()
    return float(v[o][min(int(np.searchsorted(c, q)), len(v) - 1)])


def regression_checks(np, pred, truth, w, bins=10):
    """Response (median of pred / truth) and resolution (half the 16-84% width) in quantile bins of the truth and of
    the prediction; outlier fraction beyond 5 resolutions of the global median; closure needs a second sample. All with the
    signed weights; None where they do not define a number."""
    ok = truth != 0
    ratio, w = pred[ok] / truth[ok], w[ok]

    def summary(rows):
        low, middle, high = _quantiles(np, ratio[rows], w[rows], (0.16, 0.5, 0.84))
        return middle, None if low is None or high is None else 0.5 * (high - low)

    def binned(var):
        edges = np.unique(np.quantile(var, np.linspace(0, 1, bins + 1)))
        rows = []
        for lo, hi in zip(edges[:-1], edges[1:]):
            m = (var >= lo) & ((var < hi) | (hi == edges[-1]))
            if m.sum() < 5:
                continue
            middle, width = summary(m)
            rows.append({"low": float(lo), "high": float(hi), "n": int(m.sum()), "response": middle, "resolution": width})
        return rows
    med, res = summary(slice(None))
    out = None if res is None else float(w[np.abs(ratio - med) > 5 * res].sum() / w.sum()) if res > 0 else 0.0
    return {"response_vs_truth": binned(truth[ok]), "response_vs_reco": binned(pred[ok]),
            "closure_alt_spectrum": {"status": "not-run", "reason": "needs a second sample with another truth spectrum"},
            "outlier_fraction": out, "definition": "response = weighted median of prediction / truth; resolution = half "
                                                   "the weighted 16-84% width of that ratio; outliers = net weight "
                                                   "beyond 5 resolutions; " + SIGNED_DEFINITION,
            "computed_on": "out-of-fold predictions of every event"}


def jensen_shannon_distance(np, p, q):
    """Jensen-Shannon distance (base 2) between two histograms."""
    p, q = p / p.sum(), q / q.sum()
    m = 0.5 * (p + q)

    def kl(a, b):
        nz = a > 0
        return float(np.sum(a[nz] * np.log2(a[nz] / b[nz])))
    return math.sqrt(max(0.5 * kl(p, m) + 0.5 * kl(q, m), 0.0))


def mass_sculpting(np, mass, score, y, w, cuts, bins):
    bkg = y == 0
    mb, sb, wb = mass[bkg], score[bkg], np.abs(w[bkg])
    edges = np.unique(np.quantile(mb, np.linspace(0, 1, bins + 1)))
    edges[-1] = np.nextafter(edges[-1], np.inf)
    rows = []
    for label, cut in cuts:
        hp, _ = np.histogram(mb[sb >= cut], edges, weights=wb[sb >= cut])
        hf, _ = np.histogram(mb[sb < cut], edges, weights=wb[sb < cut])
        rows.append({"cut": label, "score_cut": float(cut),
                     "js_distance": jensen_shannon_distance(np, hp, hf) if hp.sum() > 0 and hf.sum() > 0 else None,
                     "background_pass_fraction": float(wb[sb >= cut].sum() / wb.sum())})
    return rows


def asimov_warnings(cut: dict, objective: list[float], min_neff) -> list[str]:
    """Warnings on the chosen cut of the out-of-fold scores and on a selection that compared nothing."""
    out = []
    asked = f" (asimov_min_background_neff {min_neff:g})" if min_neff else ""
    if not any(o > 0 for o in objective):
        out.append("the Asimov significance is 0 at every hyperparameter point on the validation parts, so the first "
                   f"point was kept without a comparison{asked}")
    if cut["score_cut"] is None:
        out.append(f"no cut on the out-of-fold scores has a positive Asimov significance{asked}")
    elif cut["background_n_eff"] < ASIMOV_NEFF_WARNING:
        out.append(f"the best Asimov cut keeps a background of only {cut['background_n_eff']:.3g} effective entries (below "
                   f"{ASIMOV_NEFF_WARNING}): its significance is dominated by the fluctuation of the simulated background; "
                   "set asimov_min_background_neff, or use more background events")
    return out


def validation_objective(state: dict, k: int, predictions) -> float:
    """The selection objective, larger is better, of a model's predictions for the validation part of fold k; it uses the
    signed physical weights. A regression without a net weight there gives NaN, one with a negative mean square -infinity."""
    np, cfg, va = state["np"], state["cfg"], fold_parts(state, k)["validation"]
    y, w = state["y"][va], state["w"][va]
    if state["regression"]:
        rmse = weighted_rmse(np, predictions, y, w)
        return -rmse if rmse is not None else -math.inf if _net_weight(np, w) else math.nan
    if cfg["objective"] == "auc":
        return weighted_auc(np, predictions, y, w)
    return best_asimov(np, predictions, y, w, float(cfg["asimov_scale"]), cfg.get("asimov_min_background_neff"))


def noisy_choice_warning(state: dict) -> str | None:
    """Rule: a regression with negative weights in the validation parts, whose effective events, added over the folds, are fewer than
    CHOICE_NEFF. The mean square is then a difference of two sums of almost the same size."""
    if not state["regression"]:
        return None
    np, parts = state["np"], [state["w"][fold_parts(state, k)["validation"]] for k in range(state["n_folds"])]
    effective = sum(n_eff(np, _scaled(np, w)) for w in parts)
    if not any((w < 0).any() for w in parts) or effective >= CHOICE_NEFF:
        return None
    return (f"the choice of the hyperparameter point by the signed validation RMSE is noisy: with the negative weights the {sum(map(len, parts))} "
            f"validation events count as {effective:.3g} effective ones, (sum w)^2 / sum w^2 (limit {CHOICE_NEFF}). Use more events or a larger "
            "validation_fraction, or fix the point beforehand and give one")


def signed_mean_bias(np, residual, w) -> float | None:
    """The mean bias with the signed weights, which describe the physical distribution; None when their sum is not positive."""
    w = _scaled(np, w)
    net = float(w.sum())
    return None if net <= ROUNDING * float(np.abs(w).sum()) else float((w * residual).sum()) / net


def signed_bias_warning(np, residual, w, unit=None) -> str | None:
    """A regression with negative weights learns another density than the signed one, which describes the physical distribution and is used in
    the evaluation. The text says so when the mean bias with |w| differs from the one with signed weights by more than BIAS_DIFFERENCE
    standard deviations of the difference. unit numbers the event of each row (event_units); the variance is the sum over events of the squared first-order change of the difference when the event is counted once more. It holds the
    fluctuation of the number of negative weights: with about 10 or fewer such events hardly any difference reaches the limit."""
    if not (w < 0).any():
        return None
    w = _scaled(np, w)
    absolute, net, signed = np.abs(w), float(w.sum()), signed_mean_bias(np, residual, w)
    mean = float(np.average(residual, weights=absolute))
    if signed is None:
        return ("the physical weights have no positive sum, so no metric of this regression is defined with them (null). With |physical weights|, "
                f"another mixture of events, the mean bias is {mean:+.4g}")
    change = w * (residual - signed) / net - absolute * (residual - mean) / float(absolute.sum())
    error = math.sqrt(float(np.sum(_event_sums(np, unit, change) ** 2)))
    if abs(signed - mean) <= max(BIAS_DIFFERENCE * error, ROUNDING * float(np.abs(residual).max())):
        return None
    return (f"events with negative weights have another response than the others: the mean bias is {signed:+.4g} (mean_bias) with the signed "
            f"weights, which describe the physical distribution, but {mean:+.4g} with |physical weights|; the difference is "
            f"{signed - mean:+.4g} +- {error:.2g}. All metrics use the signed weights")


def undefined_metrics_warning(test_metrics: dict, checks: dict) -> str | None:
    """The numbers of a regression that the signed weights do not define, although their sum is positive."""
    if test_metrics["mean_bias"] is None:
        return None  # signed_bias_warning says it
    names = [name for name, value in (("rmse", test_metrics["rmse"]), ("outlier_fraction", checks["outlier_fraction"])) if value is None]
    folds = [str(k) for k, value in enumerate(test_metrics["rmse_per_fold"]) if value is None]
    names += [f"rmse of fold {', '.join(folds)}"] if folds else []
    for block in ("response_vs_truth", "response_vs_reco"):
        empty = sum(row["response"] is None or row["resolution"] is None for row in checks[block])
        names += [f"{block} in {empty} of {len(checks[block])} bins"] if empty else []
    return ("the signed weights do not define these numbers, which are null (negative mean square, no net weight, or too few effective "
            f"events): {'; '.join(names)}") if names else None


def _evaluate_regression(state: dict) -> None:
    np, score, y, w, fold, K = (state[name] for name in ("np", "score", "y", "w", "fold", "n_folds"))
    ts, tw, ty = (state["training_scores"][name] for name in ("score", "weight", "label"))
    res = score - y
    signed = signed_mean_bias(np, res, w)
    test_metrics = {"rmse": weighted_rmse(np, score, y, w),
                    "mean_bias": signed if signed is None or (w < 0).any() else float(np.average(res, weights=w)),
                    "mean_bias_signed_weights": signed,
                    "rmse_per_fold": [weighted_rmse(np, score[fold == k], y[fold == k], w[fold == k])
                                      for k in range(K)],
                    "n_eff": n_eff(np, w), "evaluated_on": "out-of-fold predictions of every event, signed physical weights"}
    if warning := signed_bias_warning(np, res, w, event_units(np, state["event_keys"])):
        state["warnings"].append(warning)
    regression_validation = regression_checks(np, score, y, w)
    if warning := undefined_metrics_warning(test_metrics, regression_validation):
        state["warnings"].append(warning)
    tr_res = ts - ty
    overtraining = {"train_test_distance": {"residual": {
        "ks_distance": ks_distance(np, tr_res, np.abs(tw), res, np.abs(w)), "n_eff_train": n_eff(np, tw),
        "n_eff_test": n_eff(np, w)}}, "note": "weighted Kolmogorov distance between the training-fold and test-fold "
                                              "residual distributions, with |weight| as for a classifier; a "
                                              "distance, not a test"}
    state.update(test_metrics=test_metrics, regression_validation=regression_validation, overtraining=overtraining,
                 working_points=[])


# ---------------------------------------------------------------- working points

def _event_sums(np, unit, values):
    """One sum per event; unit numbers the event of each row, None: every row is an event of its own."""
    return values if unit is None or not len(values) else np.bincount(unit, weights=values)


def _event_n_eff(np, unit, w) -> float:
    return n_eff(np, _event_sums(np, unit, _scaled(np, w)))


def _scaled(np, w):
    """The weights divided by the largest |w|: the squares of very large or very small weights stay finite."""
    largest = np.abs(w).max(initial=0.0)
    return w / largest if largest > 0 else w


def _part(values, rows):
    return None if values is None else values[rows]


def _class_at_cut(np, score, w, unit, cut) -> dict:
    """One class above and below a cut: rows and n_eff of the parts, the efficiency, and the influence of each row on it (its
    first-order change when the row is counted once more); the squares of the sums per event add up to the variance."""
    w = _scaled(np, w)
    passed, total = score >= cut, float(w.sum())
    parts = {"passing": passed, "failing": ~passed}
    counts = {name: {"rows": int(rows.sum()), "n_eff": _event_n_eff(np, _part(unit, rows), w[rows])} for name, rows in parts.items()}
    counts["all"] = {"rows": len(w), "n_eff": _event_n_eff(np, unit, w)}
    efficiency = float(w[passed].sum()) / total if total > 0 else None
    return {"parts": counts, "efficiency": efficiency,
            "influence": None if efficiency is None else (passed - efficiency) * w / total}


def _too_few(name: str, measured: dict) -> list[str]:
    """The parts of a class with too few effective entries for the uncertainty of its efficiency."""
    if measured["efficiency"] is None:
        return [f"the net weight of the {name} is not positive"]
    return [f"{name}, {part}: {count['n_eff']:.3g} effective entries (limit {WORKING_POINT_NEFF})"
            for part, count in measured["parts"].items() if count["n_eff"] < WORKING_POINT_NEFF]


def _signal_cuts(np, sorted_score, cumulated, targets):
    """The cut that gives each signal efficiency, from the falling scores of the signal and their cumulated efficiency."""
    index = np.searchsorted(cumulated, np.asarray(targets, dtype=float) - 1e-12)
    return sorted_score[np.minimum(index, len(sorted_score) - 1)]


def _roughness(np, unit, w, passed, share) -> float:
    """What the finite number of events adds to the mean square distance between the efficiencies of a set of cuts and that of
    one cut: the sum over events of the mean of (net weight above the other cut - net weight above this one)^2, relative to the squared
    weight of the class. passed: rows above this cut; share: fraction of the other cuts that a row passes. Of two rows of one event
    the lower one passes no cut that the higher one fails, so both pass for the smaller share."""
    w = _scaled(np, w)
    near = (share > 0) & (share < 1)  # any other row passes all cuts or none
    total, w, share, passed, unit = float(w.sum()), w[near], share[near], passed[near], _part(unit, near)
    if unit is None:
        return float(np.sum(w * w * np.where(passed, 1 - share, share))) / total ** 2
    order = np.lexsort((-share, unit))
    unit, w, share, passed = unit[order], w[order], share[order], passed[order]
    first = np.flatnonzero(np.append(True, unit[1:] != unit[:-1])) if len(unit) else np.empty(0, dtype=int)
    before = np.cumsum(w) - w
    before -= np.repeat(before[first], np.diff(np.append(first, len(unit))))  # weight of the higher rows of the same event
    squares, mean, here = float(np.sum(w * share * (w + 2 * before))), _event_sums(np, unit, w * share), _event_sums(np, unit, w * passed)
    return (squares - 2 * float(np.sum(mean * here)) + float(np.sum(here ** 2))) / total ** 2


def _repeated_choice(np, chosen, target: float, sigma: float) -> dict:
    """What the choice of the cut does when the signal efficiency of a cut fluctuates by sigma. chosen(targets) gives the cuts for these
    targets and the background efficiencies there.

    slope       of the background efficiency against that of the signal
    jumps       mean square distance of the background efficiencies from the one at the target that a straight line does not
                hold: with tied scores the choice jumps
    same_cut    the chance that two choices give the same cut
    cuts        the cuts, rising"""
    away = np.array([NormalDist().inv_cdf((i + 0.5) / CHOICES) for i in range(CHOICES)])  # an odd number: the middle one is 0
    away /= math.sqrt(float(np.mean(away ** 2)))
    cuts, found = chosen(np.clip(target + sigma * away, 0.0, 1.0))
    distance = found - found[CHOICES // 2]
    per_sigma = float(np.mean(distance * away))
    return {"slope": per_sigma / sigma, "jumps": max(float(np.mean(distance ** 2)) - per_sigma ** 2, 0.0),
            "same_cut": float(np.sum((np.unique(cuts, return_counts=True)[1] / CHOICES) ** 2)), "cuts": np.sort(cuts)}


def _chosen_cut_uncertainty(np, score, y, w, unit, cut, signal_sigma, choice, signal_influence, background_influence) -> float:
    """var_b + (d eps_b / d eps_s)^2 var_s + jumps, from the influence of each event on both efficiencies: one event may hold rows
    of both classes. Both efficiency curves are those of finite samples; their own roughness between the cuts is no effect of
    the choice and is taken out of the second and third term."""
    signal, background = y == 1, y == 0
    slope, jumps, passed = choice["slope"], choice["jumps"], score >= cut
    share = np.searchsorted(choice["cuts"], score, side="right") / CHOICES
    rough = [_roughness(np, _part(unit, own), w[own], passed[own], share[own]) for own in (background, signal)]
    distance = (slope * signal_sigma) ** 2 + jumps
    kept = max(1 - (rough[0] + slope ** 2 * rough[1]) / distance, 0.0) if distance > 0 else 0.0
    influence = np.zeros(len(score))
    influence[background], influence[signal] = background_influence, -slope * math.sqrt(kept) * signal_influence
    return math.sqrt(float(np.sum(_event_sums(np, unit, influence) ** 2)) + kept * jumps)


def _uncertainties(np, score, y, w, unit, cut, target, chosen_at) -> dict:
    """The fields of a working point beside its cut and efficiencies (UNCERTAINTY_DEFINITION)."""
    signal, background = y == 1, y == 0
    s = _class_at_cut(np, score[signal], w[signal], _part(unit, signal), cut)
    b = _class_at_cut(np, score[background], w[background], _part(unit, background), cut)
    few_s, few_b = _too_few("signal", s), _too_few("background", b)
    signal_sigma = fixed = chosen = None
    if not few_s:
        signal_sigma = math.sqrt(float(np.sum(_event_sums(np, _part(unit, signal), s["influence"]) ** 2)))
        if signal_sigma <= ROUNDING * math.sqrt(float(np.sum(_event_sums(np, _part(unit, signal), np.abs(s["influence"])) ** 2))):
            signal_sigma = 0.0  # the rows of every event cancel up to the rounding of 1 - k (1/k)
    if not few_b:
        fixed = math.sqrt(float(np.sum(_event_sums(np, _part(unit, background), b["influence"]) ** 2)))
    reasons = few_s + few_b
    limited = bool(reasons)
    if not limited and signal_sigma == 0:  # every event has the same share of its rows above the cut: nothing moves the choice
        chosen = fixed
    elif not limited:
        choice = _repeated_choice(np, chosen_at, target, signal_sigma)
        if choice["same_cut"] > SAME_CUT:
            reasons.append(f"chosen cut: two repeated choices give the same cut with a chance of {choice['same_cut']:.2f} (limit "
                           f"{SAME_CUT:.2f}), because many signal rows share a score, one has a large weight, or the target lies at "
                           "a step where the same share of nearly every signal event passes; the choice jumps between a few cuts, "
                           "which one standard deviation does not describe")
        else:
            chosen = _chosen_cut_uncertainty(np, score, y, w, unit, cut, signal_sigma, choice, s["influence"], b["influence"])
    efficiency, passing = b["efficiency"], b["parts"]["passing"]
    if passing["rows"] == 0:
        reasons.append(f"no background row passes (0 of {b['parts']['all']['rows']}): give an upper limit on the efficiency "
                       "(hep-statistics, scripts/efficiency.py), not a rejection")
    at_cut = signal & (score == cut)
    return {"signal_efficiency_status": "fixed-by-construction",
            "signal_efficiency_uncertainty_fixed_cut": signal_sigma,
            "signal_fraction_at_cut": float(w[at_cut].sum()) / float(w[signal].sum()) if s["efficiency"] is not None else None,
            "background_efficiency_uncertainty_fixed_cut": fixed, "background_efficiency_uncertainty_chosen_cut": chosen,
            "background_rejection": 1.0 / efficiency if efficiency is not None and efficiency > 0 else None,
            "entries": {"signal": s["parts"], "background": b["parts"]},
            "statistics": "statistics-limited" if limited else "ok", "limitations": reasons}


def working_points(np, score, y, w, targets, unit=None) -> list[dict]:
    """The score cut at each target signal efficiency, with the efficiencies of both classes there and their uncertainties.
    unit: the number of the event of each row (0, 1, ...), None when every row is an event."""
    wps = []
    sig = np.argsort(-score[y == 1], kind="mergesort")
    s_sorted, ws_sorted = score[y == 1][sig], w[y == 1][sig]
    tot_s, tot_b = float(w[y == 1].sum()), float(w[y == 0].sum())
    cum = np.cumsum(ws_sorted) / tot_s
    falling = np.argsort(-score[y == 0], kind="mergesort")
    b_sorted, cum_b = -score[y == 0][falling], np.concatenate([[0.0], np.cumsum(w[y == 0][falling]) / tot_b])

    def chosen_at(repeated):
        cuts = _signal_cuts(np, s_sorted, cum, repeated)
        return cuts, cum_b[np.searchsorted(b_sorted, -cuts, side="right")]
    for target in map(float, targets):
        cut = float(_signal_cuts(np, s_sorted, cum, target))
        wps.append({"target_signal_efficiency": target, "score_cut": cut,
                    "signal_efficiency": float(w[(y == 1) & (score >= cut)].sum()) / tot_s,
                    "background_efficiency": float(w[(y == 0) & (score >= cut)].sum()) / tot_b,
                    "computed_on": "out-of-fold scores with physical weights (simulation)",
                    **_uncertainties(np, score, y, w, unit, cut, target, chosen_at)})
    return wps


def event_units(np, keys):
    """The number of the event of each row, or None when no two rows share a key."""
    number: dict = {}
    unit = [number.setdefault(key, len(number)) for key in keys]
    return None if len(number) == len(unit) else np.array(unit)


def _bin_values(state: dict, column: str):
    """The bin column as numbers; a value declared in missing_values becomes NaN, by the rule for features."""
    np, sentinels = state["np"], state["cfg"]["missing_values"]
    values = numeric_column(state, column)
    if column in sentinels:
        values = np.where(is_sentinel(values, [sentinels[column]]), np.nan, values)
    return values


def _comparable_edges(np, value, edges: list[float]) -> list[float]:
    """The edges, rounded to single precision when the column holds single-precision numbers only: 0.7 stored so lies below 0.7.
    An integer edge, as for run numbers, stays, and so does every edge of a column of integers: rounded, the edge 8388607.5
    would be 8388608."""
    finite = value[np.isfinite(value)]
    if np.array_equal(finite, np.rint(finite)):
        return edges
    with np.errstate(over="ignore"):
        single, rounded = finite.astype(np.float32), [e if e.is_integer() else float(np.float32(e)) for e in edges]
    if not len(finite) or not np.array_equal(single, finite):
        return edges
    if any(not low < high for low, high in zip(rounded[:-1], rounded[1:])):
        raise InputError("working_point_bins: two edges are equal in single precision, in which the column is stored")
    return rounded


def _no_working_point(target: float, reasons: list[str]) -> dict:
    """A bin without a usable class: every number is null."""
    return {"target_signal_efficiency": target, "score_cut": None, "signal_efficiency": None, "background_efficiency": None,
            "computed_on": "out-of-fold scores with physical weights (simulation)", "signal_efficiency_status": None,
            "signal_efficiency_uncertainty_fixed_cut": None, "signal_fraction_at_cut": None,
            "background_efficiency_uncertainty_fixed_cut": None, "background_efficiency_uncertainty_chosen_cut": None,
            "background_rejection": None, "entries": None, "statistics": "statistics-limited", "limitations": reasons}


def working_points_per_bin(np, score, y, w, targets, value, edges, unit=None) -> dict:
    """working_points for the rows of each bin of value, each bin with its own cut; and the rows outside all bins."""
    edges = [float(e) for e in edges]
    bins, inside_any = [], np.zeros(len(value), dtype=bool)
    limits = _comparable_edges(np, value, edges)
    for low, high, first, last in zip(edges[:-1], edges[1:], limits[:-1], limits[1:]):
        rows = (value >= first) & ((value < last) | ((value == last) & (last == limits[-1])))
        inside_any |= rows
        in_unit = None if unit is None else np.unique(unit[rows], return_inverse=True)[1]
        s, label, weight = score[rows], y[rows], w[rows]
        classes, unusable = {}, []
        for number, name in ((1, "signal"), (0, "background")):
            own = label == number
            classes[name] = {"rows": int(own.sum()), "n_eff": _event_n_eff(np, _part(in_unit, own), weight[own]),
                             "weight_sum": float(weight[own].sum())}
            if not classes[name]["weight_sum"] > ROUNDING * float(np.abs(weight[own]).sum()):
                unusable.append(f"the net weight of the {name} in the bin is not positive ({classes[name]['rows']} rows)")
        points = ([_no_working_point(float(t), unusable) for t in targets] if unusable
                  else working_points(np, s, label, weight, targets, in_unit))
        bins.append({"low": low, "high": high, **classes, "working_points": points})
    outside = ~inside_any
    return {"bins": bins, "rows_outside": {"signal": int((outside & (y == 1)).sum()), "background": int((outside & (y == 0)).sum()),
                                           "without_finite_value": int((~np.isfinite(value)).sum())}}


def _bin_warnings(block: dict) -> list[str]:
    points = [(f"[{b['low']:g}, {b['high']:g}]", wp) for b in block["bins"] for wp in b["working_points"]]
    column, out = block["column"], []
    if limited := [f"{name} at {wp['target_signal_efficiency']:g}" for name, wp in points if wp["statistics"] != "ok"]:
        out.append(f"working points per bin of {column!r}: too few effective entries (limitations) in {'; '.join(limited)}")
    if tied := [f"{name}: {wp['signal_efficiency']:.3g} for {wp['target_signal_efficiency']:g}" for name, wp in points
                if wp["signal_efficiency"] is not None
                and wp["signal_efficiency"] - wp["target_signal_efficiency"] > TIE_EXCESS
                and wp["signal_efficiency"] - wp["target_signal_efficiency"] > (wp["signal_efficiency_uncertainty_fixed_cut"] or 0)]:
        out.append(f"working points per bin of {column!r}: the signal efficiency reached is above its target, because a cut cannot "
                   f"divide rows with equal scores or a row with a large weight: {'; '.join(tied)}; more or deeper trees give more "
                   "distinct scores")
    if n := block["rows_outside"]["signal"] + block["rows_outside"]["background"]:
        out.append(f"working points per bin: {n} rows are in no bin of {column!r} (rows_outside) and have no cut")
    return out


def _add_working_points(state: dict) -> None:
    np, cfg, score, y, w = (state[name] for name in ("np", "cfg", "score", "y", "w"))
    targets, bins = cfg["working_point_efficiencies"], cfg.get("working_point_bins")
    state["working_points"] = []
    if not targets:
        return
    unit = event_units(np, state["event_keys"])
    state["working_points"] = working_points(np, score, y, w, targets, unit)
    state["result_additions"]["working_point_definition"] = UNCERTAINTY_DEFINITION
    if bins:
        block = {"column": bins["column"], "edges": [float(e) for e in bins["edges"]], "bin_rule": BIN_RULE,
                 **working_points_per_bin(np, score, y, w, targets, _bin_values(state, bins["column"]), bins["edges"], unit),
                 "definition": UNCERTAINTY_DEFINITION}
        state["result_additions"]["working_points_per_bin"] = state["summary_additions"]["working_points_per_bin"] = block
        state["warnings"] += _bin_warnings(block)


def _check_weight_sums(state: dict, test_metrics: dict) -> None:
    """A class whose weights cancel has no efficiency and no AUC, in the whole sample or in one fold: exactly 0 ends the run; a sum
    that is only rounding gives a warning and an AUC that is null."""
    np, y, w, fold = (state[name] for name in ("np", "y", "w", "fold"))
    samples = [("", np.ones(len(y), dtype=bool), test_metrics["auc_weighted"])]
    samples += [(f" of fold {k}", fold == k, auc) for k, auc in enumerate(test_metrics["auc_weighted_per_fold"])]
    for where, rows, auc in samples:
        if math.isnan(auc) or not (w[rows & (y == 1)].sum() and w[rows & (y == 0)].sum()):
            raise InputError(f"the physical weights of a class{where} sum to 0, so its efficiency and its AUC do not exist")
    empty = [[name for number, name in ((1, "signal"), (0, "background"))
              if abs(w[rows & (y == number)].sum()) <= ROUNDING * np.abs(w[rows & (y == number)]).sum()] for _, rows, _ in samples]
    for (where, _, _), names in zip(samples, empty):
        if names:
            state["warnings"].append(f"the physical weights of the {' and of the '.join(names)}{where} cancel up to rounding: the AUC{where} is "
                                     "null" + ("" if where else ", and the efficiencies of this class and its working points have no meaning"))
    if empty[0]:
        test_metrics["auc_weighted"] = None
    if any(empty[1:]):
        test_metrics["auc_weighted_per_fold"] = [None if names else auc for names, auc in zip(empty[1:], test_metrics["auc_weighted_per_fold"])]


def _evaluate_classifier(state: dict) -> None:
    np, cfg, score, y, w, fold, K = (state[name] for name in ("np", "cfg", "score", "y", "w", "fold", "n_folds"))
    ts, tw, ty = (state["training_scores"][name] for name in ("score", "weight", "label"))
    min_neff = cfg.get("asimov_min_background_neff")
    test_metrics = {"auc_weighted": weighted_auc(np, score, y, w),
                    "auc_weighted_per_fold": [weighted_auc(np, score[fold == k], y[fold == k], w[fold == k])
                                              for k in range(K)],
                    "n_eff": {"signal": n_eff(np, w[y == 1]), "background": n_eff(np, w[y == 0])},
                    "evaluated_on": "out-of-fold scores of every event, signed physical weights"}
    _check_weight_sums(state, test_metrics)
    if cfg["objective"] == "asimov":
        cut = best_asimov_cut(np, score, y, w, float(cfg["asimov_scale"]), min_neff)
        test_metrics["asimov_z_best_cut"] = cut.pop("z")
        test_metrics["asimov_best_cut"] = {**cut, "min_background_n_eff": min_neff}
        state["warnings"] += asimov_warnings(cut, state["objective"], min_neff)
    state["weights"]["evaluated_weight_sum"] = {"signal": float(w[y == 1].sum()), "background": float(w[y == 0].sum())}

    overtraining = {"train_test_distance": {}, "note": ("weighted Kolmogorov distance between the training-fold and "
                                                        "test-fold score distributions and the effective entries; a "
                                                        "distance for judgement, not a test: no p-value is computed")}
    for cls, name in ((1, "signal"), (0, "background")):
        a, wa = ts[ty == cls], np.abs(tw[ty == cls])
        b, wb = score[y == cls], np.abs(w[y == cls])
        overtraining["train_test_distance"][name] = {
            "ks_distance": ks_distance(np, a, wa, b, wb) if len(a) and len(b) else None,
            "n_eff_train": n_eff(np, tw[ty == cls]), "n_eff_test": n_eff(np, w[y == cls])}
    state.update(test_metrics=test_metrics, regression_validation=None, overtraining=overtraining)
    _add_working_points(state)


# ---------------------------------------------------------------- stage

def evaluate(args, state: dict) -> None:
    (_evaluate_regression if state["regression"] else _evaluate_classifier)(state)
    np, cfg, mass, score, wps = (state[name] for name in ("np", "cfg", "mass", "score", "working_points"))
    sculpting = None
    if mass is not None:
        cuts = ([(f"signal efficiency {wp['target_signal_efficiency']}", wp["score_cut"]) for wp in wps]
                or [("median score", float(np.median(score)))])
        sculpting = {"mass_column": cfg["mass_column"], "bins": int(cfg["mass_bins"]),
                     "working_points": mass_sculpting(np, mass, score, state["y"], state["w"], cuts, int(cfg["mass_bins"])),
                     "definition": "Jensen-Shannon distance (base 2) between the background mass shapes passing and "
                                   "failing the cut, |physical weights|, quantile bins of the background mass"}
    state["mass_sculpting"] = sculpting

"""BDT trainer, part 5: metrics with signed weights, the selection objective, working points, mass sculpting, regression checks.

How the parts work together: bdt_inputs.py.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

_ASSETS = Path(__file__).resolve().parent
for _folder in (_ASSETS, _ASSETS.parents[2]):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
from bdt_folds import fold_parts  # noqa: E402
from core.stats._poisson import asimov_q0_counting  # noqa: E402  the shared Asimov implementation (hep-statistics R5b)

ASIMOV_NEFF_WARNING = 10  # effective background entries above the best cut
DEFAULTS = {"working_point_efficiencies": [], "asimov_scale": 1.0, "mass_bins": 20}


def check_config(cfg: dict) -> None:
    """Checks of new keys go here; those of objective, mass_column, mass_bins, the Asimov keys and working_point_efficiencies
    are in bdt_inputs.check_config."""


def needed_columns(cfg: dict) -> list[str]:
    return [cfg["mass_column"]] if cfg.get("mass_column") else []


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


def weighted_rmse(np, pred, truth, w):
    return float(math.sqrt(np.sum(w * (pred - truth) ** 2) / np.sum(w)))


def _wquantile(np, v, w, q):
    o = np.argsort(v, kind="mergesort")
    c = np.cumsum(w[o]) / w.sum()
    return float(v[o][min(int(np.searchsorted(c, q)), len(v) - 1)])


def regression_checks(np, pred, truth, w, bins=10):
    """Response (median of pred / truth) and resolution (half the 16-84% width) in quantile bins of the truth and of
    the prediction; outlier fraction beyond 5 resolutions of the global median; closure needs a second sample."""
    ok = truth != 0
    ratio, aw = pred[ok] / truth[ok], np.abs(w[ok])

    def binned(var):
        edges = np.unique(np.quantile(var, np.linspace(0, 1, bins + 1)))
        rows = []
        for lo, hi in zip(edges[:-1], edges[1:]):
            m = (var >= lo) & ((var < hi) | (hi == edges[-1]))
            if m.sum() < 5:
                continue
            r, ww = ratio[m], aw[m]
            rows.append({"low": float(lo), "high": float(hi), "n": int(m.sum()), "response": _wquantile(np, r, ww, 0.5),
                         "resolution": 0.5 * (_wquantile(np, r, ww, 0.84) - _wquantile(np, r, ww, 0.16))})
        return rows
    med = _wquantile(np, ratio, aw, 0.5)
    res = 0.5 * (_wquantile(np, ratio, aw, 0.84) - _wquantile(np, ratio, aw, 0.16))
    out = float(aw[np.abs(ratio - med) > 5 * res].sum() / aw.sum()) if res > 0 else 0.0
    return {"response_vs_truth": binned(truth[ok]), "response_vs_reco": binned(pred[ok]),
            "closure_alt_spectrum": {"status": "not-run", "reason": "needs a second sample with another truth spectrum"},
            "outlier_fraction": out, "definition": "response = weighted median of prediction / truth; resolution = half "
                                                   "the weighted 16-84% width of that ratio; outliers beyond 5 resolutions",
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
    signed physical weights (a regression: their absolute values)."""
    np, cfg, va = state["np"], state["cfg"], fold_parts(state, k)["validation"]
    y, w = state["y"][va], state["w"][va]
    if state["regression"]:
        return -weighted_rmse(np, predictions, y, np.abs(w))
    if cfg["objective"] == "auc":
        return weighted_auc(np, predictions, y, w)
    return best_asimov(np, predictions, y, w, float(cfg["asimov_scale"]), cfg.get("asimov_min_background_neff"))


def _evaluate_regression(state: dict) -> None:
    np, score, y, w, fold, K = (state[name] for name in ("np", "score", "y", "w", "fold", "n_folds"))
    ts, tw, ty = (state["training_scores"][name] for name in ("score", "weight", "label"))
    res = score - y
    test_metrics = {"rmse": weighted_rmse(np, score, y, np.abs(w)), "mean_bias": float(np.average(res, weights=np.abs(w))),
                    "rmse_per_fold": [weighted_rmse(np, score[fold == k], y[fold == k], np.abs(w[fold == k]))
                                      for k in range(K)],
                    "n_eff": n_eff(np, w), "evaluated_on": "out-of-fold predictions of every event, |physical weights|"}
    regression_validation = regression_checks(np, score, y, w)
    tr_res = ts - ty
    overtraining = {"train_test_distance": {"residual": {
        "ks_distance": ks_distance(np, tr_res, np.abs(tw), res, np.abs(w)), "n_eff_train": n_eff(np, tw),
        "n_eff_test": n_eff(np, w)}}, "note": "weighted Kolmogorov distance between the training-fold and test-fold "
                                              "residual distributions; a distance, not a test"}
    state.update(test_metrics=test_metrics, regression_validation=regression_validation, overtraining=overtraining,
                 working_points=[])


def working_points(np, score, y, w, targets) -> list[dict]:
    """The score cut at each target signal efficiency, with the efficiencies of both classes there."""
    wps = []
    sig = np.argsort(-score[y == 1], kind="mergesort")
    s_sorted, ws_sorted = score[y == 1][sig], w[y == 1][sig]
    tot_s, tot_b = float(w[y == 1].sum()), float(w[y == 0].sum())
    for target in targets:
        cum = np.cumsum(ws_sorted) / tot_s
        idx = int(np.searchsorted(cum, float(target) - 1e-12))
        idx = min(idx, len(s_sorted) - 1)
        cut = float(s_sorted[idx])
        wps.append({"target_signal_efficiency": float(target), "score_cut": cut,
                    "signal_efficiency": float(w[(y == 1) & (score >= cut)].sum()) / tot_s,
                    "background_efficiency": float(w[(y == 0) & (score >= cut)].sum()) / tot_b,
                    "computed_on": "out-of-fold scores with physical weights (simulation)"})
    return wps


def _evaluate_classifier(state: dict) -> None:
    np, cfg, score, y, w, fold, K = (state[name] for name in ("np", "cfg", "score", "y", "w", "fold", "n_folds"))
    ts, tw, ty = (state["training_scores"][name] for name in ("score", "weight", "label"))
    min_neff = cfg.get("asimov_min_background_neff")
    test_metrics = {"auc_weighted": weighted_auc(np, score, y, w),
                    "auc_weighted_per_fold": [weighted_auc(np, score[fold == k], y[fold == k], w[fold == k])
                                              for k in range(K)],
                    "n_eff": {"signal": n_eff(np, w[y == 1]), "background": n_eff(np, w[y == 0])},
                    "evaluated_on": "out-of-fold scores of every event, signed physical weights"}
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
    state.update(test_metrics=test_metrics, regression_validation=None, overtraining=overtraining,
                 working_points=working_points(np, score, y, w, cfg["working_point_efficiencies"]))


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

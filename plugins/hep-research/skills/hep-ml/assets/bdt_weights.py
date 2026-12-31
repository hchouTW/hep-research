"""BDT trainer, part 3: policies for negative weights and the training weights of each fold.

A policy is one entry of POLICIES; the command line, the warning, the output and the run summary read the table. What a policy
does with the events of one fold goes into fold_weights. How the parts work together: bdt_inputs.py.

Policy "resample" (classification): cell_resample of hep_metrics.py, for each class on its own, once in the training rows and once in
the validation rows of each fold, so no cell joins two parts. The resampled validation weights serve early stopping only;
the selection and the metrics use the signed weights. Keys of the configuration:
  resample_scale    required: {feature: positive number} for every feature, or "std", the standard deviation of the feature over
                    the training rows of the fold (without weights). The distance of two events is that of feature / scale.
  resample_missing  {feature: {"fill": number, "indicator_distance": positive number}} for features with missing values: in the
                    distance the value is replaced by fill, and an event that has the feature is further away by
                    indicator_distance (in units of the scale) from one that lacks it. Without it missing values are refused.
A negative weight that is left ends the run as incomplete; in the validation part only with early stopping, since nothing else reads
these weights ("n_negative_after" of the part then still counts it). Where the weights of a cell sum to zero, rounding can leave a tiny negative
number: one below 1e-12 of the event's own weight becomes zero, and "rounded_to_zero" counts these events.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

_ASSETS = Path(__file__).resolve().parent
if str(_ASSETS) not in sys.path:
    sys.path.insert(0, str(_ASSETS))
from bdt_folds import fold_parts  # noqa: E402
from bdt_inputs import InputError, Stop, need  # noqa: E402

DEFAULTS = {"class_balancing": "none", "training_weight_scale": "mean-one"}
# refuses: a negative weight ends the run. absolute: train on |w|. keeps: negative-weight events stay in training.
# description: the training weights, in the output. density: what the model learns instead of the signed density, for the
# warning (None: no warning). treatment, treatment_in_training: labels of the run summary when negative weights are present;
# treatment_without: the first of them when there are none.
POLICIES = {
    "reject": {"refuses": True, "absolute": False, "keeps": True, "density": None,
               "description": "physical weights (none negative)",
               "treatment": "none-present", "treatment_without": "none-present", "treatment_in_training": "signed"},
    "abs-train-signed-eval": {"refuses": False, "absolute": True, "keeps": True,
                              "density": "the |w| density (positive plus negative weights)",
                              "description": "absolute values of the physical weights",
                              "treatment": "abs", "treatment_without": "abs", "treatment_in_training": "abs"},
    "drop": {"refuses": False, "absolute": False, "keeps": False,
             "density": "the positive-weight density (negative-weight events left out of training)",
             "description": "physical weights; negative-weight events left out of training",
             "treatment": "dropped", "treatment_without": "none-present", "treatment_in_training": "dropped"},
    "resample": {"refuses": False, "absolute": False, "keeps": True, "density": None,
                 "description": "physical weights after cell resampling within each class, separately in the training and in the "
                                "validation part of each fold",
                 "treatment": "resampled", "treatment_without": "none-present", "treatment_in_training": "resampled"},
}
ROUNDING = 1e-12  # far above the rounding error of a sum over a cell, relative to the summed |w|
TRAINING_DENSITY = {name: policy["density"] for name, policy in POLICIES.items() if policy["density"]}


def policy_names() -> str:
    """The policies for the help text: "a, b or c"."""
    *first, last = POLICIES
    return f"{', '.join(first)} or {last}"


def check_config(cfg: dict) -> None:
    """The keys of the resampling, which the other policies ignore; those of class_balancing and training_weight_scale are in
    bdt_inputs.check_config."""
    scale, missing, features = cfg.get("resample_scale"), cfg.get("resample_missing"), cfg["features"]
    if scale is not None and scale != "std" and not (isinstance(scale, dict) and set(scale) == set(features)
                                                     and all(_number(v) and v > 0 for v in scale.values())):
        raise InputError('resample_scale must be "std" or give a positive number for every feature and for nothing else')
    if missing is not None and not (isinstance(missing, dict) and set(missing) <= set(features) and all(
            isinstance(m, dict) and set(m) == {"fill", "indicator_distance"} and all(map(_number, m.values()))
            and m["indicator_distance"] > 0 for m in missing.values())):
        raise InputError('resample_missing must map features to {"fill": number, "indicator_distance": positive number}')


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) <= sys.float_info.max


def needed_columns(cfg: dict) -> list[str]:
    return []


def class_factors(y, w) -> dict[str, float]:
    """Factors that give both classes the same sum of training weights and keep the total (class_balancing equal-sum)."""
    sums = {name: math.fsum(w[y == cls].tolist()) for cls, name in ((1, "signal"), (0, "background"))}
    for name, total in sums.items():
        if not total > 0:
            raise InputError(f"the {name} training weights sum to {total:g}; class_balancing equal-sum needs a positive sum")
    factors = {name: 0.5 * (sums["signal"] + sums["background"]) / total for name, total in sums.items()}
    if not all(0 < f < math.inf for f in factors.values()):
        raise InputError(f"class_balancing equal-sum is not possible with the training weight sums {sums}")
    return factors


def mean_one_weights(np, w, rows) -> tuple:
    """All weights divided by the mean |w| of the training rows, and that mean. The sum is exactly rounded (math.fsum)
    and the result rounded to float32, so equal weights become exactly 1 whatever their size: a last-bit difference
    would let the backend break ties between equal splits in another way."""
    values = np.abs(w[rows]).tolist()
    try:
        mean = math.fsum(values) / len(values)
    except OverflowError:
        mean = math.inf
    if not 0 < mean < math.inf:
        raise InputError(f"the mean |training weight| of a fold is {mean:g}; it must be positive and finite")
    return (w / mean).astype(np.float32).astype(float), mean


def negative_weight_warning(policy: str, n_negative: int, regression: bool = False) -> str | None:
    """The run-output warning for a policy that trains on another density than the signed one, or None."""
    if policy not in TRAINING_DENSITY or not n_negative:
        return None
    return (f"{n_negative} negative-weight event(s) under --negative-weights {policy}: the training density is "
            f"distorted, the {'regression' if regression else 'classifier'} learns {TRAINING_DENSITY[policy]}, not the signed (positive minus negative) "
            "one; show the effect against a signed-weight or resampled training (compare weighted output "
            "distributions or the downstream sensitivity) before using the result (references/ml-analysis-weights.md, "
            '"Negative weights", options 3 and 4); '
            + ("evaluation uses the absolute values of the weights, for the selection and every metric" if regression
               else "evaluation uses the signed weights"))


def light_class_warnings(backend, hp, class_sums: list[dict], balancing: str) -> list[str]:
    """One warning when, in some fold, the training weights of the lighter class sum to less than the backend needs."""
    limit = backend.minimum_class_weight(hp)
    light = [(k, min(sums, key=sums.get), min(sums.values())) for k, sums in enumerate(class_sums)
             if min(sums.values()) < limit]
    if not light:
        return []
    remedy = ("use class_balancing: equal-sum" if balancing == "none" else
              "class_balancing: equal-sum is already set, so use more events or a smaller min_child_weight")
    where = ", ".join(f"fold {k}: {name} {total:.3g}" for k, name, total in light)
    return [f"the training weights of the lighter class sum to less than {limit:g} ({where}); the {backend.name} backend "
            f"may not be able to split that class off, and the separation is then lost; {remedy}"]


def check_resampling(state: dict) -> None:
    """Refuses, before anything is written, what the resampling can not work on."""
    np, cfg, x = state["np"], state["cfg"], state["x"]
    if state["regression"]:
        raise InputError("--negative-weights resample applies to a classifier only: it moves weight between events with different targets")
    if cfg.get("resample_scale") is None:
        raise InputError('--negative-weights resample needs resample_scale, the scale of each feature in the distance between events: '
                         '{feature: number} or "std"')
    declared = cfg.get("resample_missing") or {}
    for j, name in enumerate(cfg["features"]):
        if np.isinf(x[:, j]).any():
            raise InputError(f"feature {name!r} holds infinity: --negative-weights resample has no distance for it")
        if name not in declared and np.isnan(x[:, j]).any():
            raise InputError(f"feature {name!r} has missing values: --negative-weights resample needs resample_missing for it (a fill value and "
                             "the distance between an event that has the feature and one that lacks it)")
    need("scipy")


def resampling_distance(state: dict, train) -> tuple:
    """The coordinates in which cells are formed, for all events, and the scale of each feature. "std" uses the rows of train."""
    np, cfg, x = state["np"], state["cfg"], state["x"]
    declared, scale, columns = cfg.get("resample_missing") or {}, {}, []
    for j, name in enumerate(cfg["features"]):
        values, lacking = np.asarray(x[:, j], dtype=float), np.isnan(x[:, j])
        if cfg["resample_scale"] == "std":
            known = values[train & ~lacking]
            scale[name] = float(np.std(known)) if len(known) else 0.0
            if not 0 < scale[name] < math.inf or np.ptp(known) == 0:
                raise InputError(f'feature {name!r} has no finite, positive standard deviation in a training part: give numbers in resample_scale')
        else:
            scale[name] = float(cfg["resample_scale"][name])
        if name in declared:
            values = np.where(lacking, float(declared[name]["fill"]), values)
            columns.append(lacking * float(declared[name]["indicator_distance"]))
        with np.errstate(over="ignore"):
            columns.append(values / scale[name])
    points = np.column_stack(columns)
    if not np.isfinite(points).all() or np.abs(points).max() > 1e150:  # squared distances must stay finite
        raise InputError("feature / resample_scale is too large for a distance")
    return points, scale


def resampled_weights(state: dict, signed, train, validation):
    """The signed weights after cell resampling in the training and in the validation rows of one fold, class by class. A
    negative weight that is left ends the run, in the validation rows only if early stopping reads them."""
    from hep_metrics import cell_resample  # here, not at the top: it imports NumPy, and --help must work without it
    np, y, changed, cells = state["np"], state["y"], signed.copy(), []
    points, scale = resampling_distance(state, train)
    for part, mask in (("training", train), ("validation", validation)):
        for cls, name in ((1, "signal"), (0, "background")):
            rows = np.flatnonzero(mask & (y == cls))
            negative = int((signed[rows] < 0).sum())
            report = {"cells": 0, "median_cell_size": 0.0, "max_cell_size": 0, "cells_still_negative": 0, "n_negative_after": 0}
            rounded = 0
            if negative:
                changed[rows], found = cell_resample(points[rows], signed[rows])
                noise = (changed[rows] < 0) & (changed[rows] >= -ROUNDING * np.abs(signed[rows]))
                changed[rows[noise]], rounded = 0.0, int(noise.sum())
                report = {**{key: found[key] for key in report}, "n_negative_after": int((changed[rows] < 0).sum())}
            cells.append({"part": part, "class": name, "rows": len(rows), "n_negative_before": negative, **report, "rounded_to_zero": rounded})
    state["resampling"]["folds"].append({"scale": scale, "cells": cells})
    stops = int(state["cfg"]["early_stopping_rounds"]) > 0
    left = [c for c in cells if c["n_negative_after"] and (stops or c["part"] == "training")]
    if left:
        state["weights"]["resampling"] = state["resampling"]
        raise Stop("incomplete", weights=state["weights"], reason=(
            f"negative weights remain after the resampling for test fold {len(state['resampling']['folds']) - 1}: "
            + ", ".join(f"{c['n_negative_after']} {c['class']} event(s) of the {c['part']} part" for c in left)
            + (" (used for early stopping; a larger validation_fraction or early_stopping_rounds 0 can help)"
               if {c["part"] for c in left} == {"validation"} else "")
            + ". Either the weights of the class sum to less than zero there, or an event with a negative weight has a copy at the same "
            "point (cell_resample then can leave it negative): use more events per fold, or remove or merge the copies"))
    return changed


def fold_weights(args, state: dict, train, validation):
    """The training weights of one fold, an array over all events: the policy's weights times the class factors, divided by
    the mean |w|. train and validation are masks: the rows that are fitted, and the rows for early stopping, which take the
    same factors. Only these rows are used. The selection, the metrics and the test fold use the physical weights."""
    np, cfg, y, wk = state["np"], state["cfg"], state["y"], state["training_weight"]
    if args.negative_weights == "resample":
        wk = resampled_weights(state, wk, train, validation)
    if cfg["class_balancing"] == "equal-sum":
        factors = class_factors(y[train], wk[train])
        state["class_factors_per_fold"].append(factors)
        wk = wk * np.where(y == 1, factors["signal"], factors["background"])
    mean = 1.0
    if cfg["training_weight_scale"] == "mean-one":  # the backends compare weight sums with absolute limits
        wk, mean = mean_one_weights(np, wk, train)
    state["training_weight_scales"].append(mean)
    return wk


def weights_record(args, state: dict) -> dict:
    """The block "weights" of the run summary."""
    policy, neg, out = POLICIES[args.negative_weights], state["negative"], state["weights"]
    return {"source": state["cfg"]["weight"], "negative_weight_treatment": policy["treatment" if neg.any() else "treatment_without"],
            "class_balancing": state["cfg"]["class_balancing"], "used_in": ["loss", "metrics"],
            "training": {"negative_weight_treatment": policy["treatment_in_training"] if neg.any() else "none-present",
                         "n_negative": int(neg.sum()) if policy["keeps"] else 0, "description": out["training_weights"],
                         "scale": out["training_weight_scale"], "class_factors_per_fold": out["class_factors_per_fold"],
                         **({"resampling": out["resampling"]} if "resampling" in out else {})},
            "evaluation": {"weights": "absolute values of the physical weights" if state["regression"] else "signed physical weights", "n_negative": int(neg.sum()),
                           "negative_sum": out["negative_sum"]}}


# ---------------------------------------------------------------- stages

def apply_policy(args, state: dict) -> None:
    np, w, policy = state["np"], state["w"], POLICIES[args.negative_weights]
    neg = w < 0
    weights_out = {"physical_weight_column": state["cfg"]["weight"], "policy": args.negative_weights,
                   "negative_count": int(neg.sum()), "negative_fraction": float(neg.mean()),
                   "negative_sum": float(w[neg].sum())}
    if policy["refuses"] and neg.any():
        raise Stop("incomplete", reason=(f"{int(neg.sum())} negative weights (fraction {neg.mean():.3g}, sum "
                                         f"{w[neg].sum():.6g}) under --negative-weights reject; XGBoost refuses "
                                         "negative weights since 1.3.0. Choose resample, abs-train-signed-eval or drop"),
                   weights=weights_out)
    if args.negative_weights == "resample":
        check_resampling(state)
    weights_out["training_weights"] = policy["description"]
    if warning := negative_weight_warning(args.negative_weights, int(neg.sum()), state["regression"]):
        state["warnings"].append(warning)
    state.update(negative=neg, weights=weights_out, training_weight=np.abs(w) if policy["absolute"] else w.copy(),
                 used_in_training=np.ones(state["n"], dtype=bool) if policy["keeps"] else ~neg)


def weigh_folds(args, state: dict) -> None:
    np, cfg, y = state["np"], state["cfg"], state["y"]
    state.update(fold_weights=[], class_sums=[], class_factors_per_fold=[], training_weight_scales=[],
                 resampling={"method": "cell_resample of hep_metrics.py", "scale": cfg.get("resample_scale"),
                             "missing": cfg.get("resample_missing"), "folds": []})
    for k in range(state["n_folds"]):
        parts = fold_parts(state, k)
        train = parts["train"]
        if not state["regression"] and len(np.unique(y[train])) < 2:
            raise InputError(f"the training part of fold {k} lacks a class")
        wk = fold_weights(args, state, train, parts["early_stopping"])
        state["fold_weights"].append(wk)
        state["class_sums"].append({name: float(wk[train & (y == cls)].sum())
                                    for cls, name in ((1, "signal"), (0, "background"))})
    state["weights"].update(class_balancing=cfg["class_balancing"], class_factors_per_fold=state["class_factors_per_fold"] or None,
                            training_weight_scale={"option": cfg["training_weight_scale"],
                                                   "factor_per_fold": state["training_weight_scales"]})
    if state["resampling"]["folds"]:
        state["weights"]["resampling"] = state["resampling"]

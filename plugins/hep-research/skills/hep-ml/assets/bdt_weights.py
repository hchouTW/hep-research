"""BDT trainer, part 3: policies for negative weights and the training weights of each fold.

A policy is one entry of POLICIES; the command line, the warning, the output and the run summary read the table. What a policy
does with the events of one fold goes into fold_weights. How the parts work together: bdt_inputs.py.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

_ASSETS = Path(__file__).resolve().parent
if str(_ASSETS) not in sys.path:
    sys.path.insert(0, str(_ASSETS))
from bdt_folds import fold_parts  # noqa: E402
from bdt_inputs import InputError, Stop  # noqa: E402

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
}
TRAINING_DENSITY = {name: policy["density"] for name, policy in POLICIES.items() if policy["density"]}


def policy_names() -> str:
    """The policies for the help text: "a, b or c"."""
    *first, last = POLICIES
    return f"{', '.join(first)} or {last}"


def check_config(cfg: dict) -> None:
    """Checks of new keys go here; those of class_balancing and training_weight_scale are in bdt_inputs.check_config."""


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


def negative_weight_warning(policy: str, n_negative: int) -> str | None:
    """The run-output warning for a policy that trains on another density than the signed one, or None."""
    if policy not in TRAINING_DENSITY or not n_negative:
        return None
    return (f"{n_negative} negative-weight event(s) under --negative-weights {policy}: the training density is "
            f"distorted, the classifier learns {TRAINING_DENSITY[policy]}, not the signed (positive minus negative) "
            "one; show the effect against a signed-weight or resampled training (compare weighted output "
            "distributions or the downstream sensitivity) before using the result (references/ml-analysis-weights.md, "
            '"Negative weights", options 3 and 4); evaluation uses the signed weights')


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


def fold_weights(args, state: dict, train, validation):
    """The training weights of one fold, an array over all events: the policy's weights times the class factors, divided by
    the mean |w|. train and validation are masks: the rows that are fitted, and the rows for early stopping, which take the
    same factors. Only these rows are used. The selection, the metrics and the test fold use the physical weights."""
    np, cfg, y, wk = state["np"], state["cfg"], state["y"], state["training_weight"]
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
                         "scale": out["training_weight_scale"], "class_factors_per_fold": out["class_factors_per_fold"]},
            "evaluation": {"weights": "signed physical weights", "n_negative": int(neg.sum()),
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
                                         "negative weights since 1.3.0. Choose abs-train-signed-eval or drop, or remove "
                                         "them locally first (hep_metrics.cell_resample)"), weights=weights_out)
    weights_out["training_weights"] = policy["description"]
    if warning := negative_weight_warning(args.negative_weights, int(neg.sum())):
        state["warnings"].append(warning)
    state.update(negative=neg, weights=weights_out, training_weight=np.abs(w) if policy["absolute"] else w.copy(),
                 used_in_training=np.ones(state["n"], dtype=bool) if policy["keeps"] else ~neg)


def weigh_folds(args, state: dict) -> None:
    np, cfg, y = state["np"], state["cfg"], state["y"]
    state.update(fold_weights=[], class_sums=[], class_factors_per_fold=[], training_weight_scales=[])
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

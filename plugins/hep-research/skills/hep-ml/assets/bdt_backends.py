"""BDT trainer, part 4: the backends xgboost and scikit-learn, training over the hyperparameter grid, scores and importance.

A backend has prepare (the matrices of one fold), fit, predict, has_split, minimum_class_weight, save, importance and version.
How the parts work together: bdt_inputs.py.

What is done to save time and memory, and why no number changes (CPU):
  matrix      tree_method "hist": one QuantileDMatrix per fold for the whole grid. It holds the bins that XGBoost would make from
              a DMatrix with the same rows and weights. Other methods get a new DMatrix for every fit. XGBoost rounds features
              to float32 in both, so the rows are copied in that type.
  models      Only the models of the best grid point so far are kept.
  prediction  In blocks of rows, from the array; each row is scored on its own.
TreeSHAP is the exception: above importance_events events it is an estimate from a random subsample (Xgb.importance).
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
import sys
import warnings
from contextlib import contextmanager
from pathlib import Path

_ASSETS = Path(__file__).resolve().parent
if str(_ASSETS) not in sys.path:
    sys.path.insert(0, str(_ASSETS))
from bdt_evaluation import noisy_choice_warning, validation_objective  # noqa: E402
from bdt_folds import fold_parts  # noqa: E402
from bdt_inputs import InputError, Stop, need  # noqa: E402
from bdt_records import leftover_files  # noqa: E402
from bdt_weights import light_class_warnings  # noqa: E402

DEFAULTS = {"early_stopping_rounds": 0, "tree_method": "hist", "model_format": "json",
            "importance_events": 20_000, "device": "cpu"}
BLOCK_ROWS = 262_144
FEWEST_EVENTS = 1_000  # a mean of |TreeSHAP| that only a few percent of the events change still rests on 25 of them
FEWEST_CARRIERS = 25  # below it no error is given (mean_of_subsample)
SHAP_STREAM = 0x53484150  # with the seed of the run: the draw of the TreeSHAP events shares no random numbers with another draw


def check_config(cfg: dict) -> None:
    """The keys of this lane; those of backend, hyperparameters and model_format are in bdt_inputs.check_config."""
    events, device = cfg["importance_events"], cfg["device"]
    if events != "all" and (isinstance(events, bool) or not isinstance(events, int) or events < FEWEST_EVENTS):
        raise InputError(f'importance_events must be "all" or an integer >= {FEWEST_EVENTS}')
    if not isinstance(device, str) or not re.fullmatch(r"cpu|cuda(:\d+)?", device, re.ASCII):
        raise InputError('device must be "cpu", "cuda" or "cuda:<number>"')
    if device != "cpu" and cfg["backend"] != "xgboost":
        raise InputError("device applies to the xgboost backend only; scikit-learn runs on the CPU")


def needed_columns(cfg: dict) -> list[str]:
    return []


def explained_rows(np, n: int, cfg: dict):
    """The mask of the events whose TreeSHAP values are computed: a simple random sample without replacement, or None for all."""
    wanted = cfg["importance_events"]
    if wanted == "all" or n <= wanted:
        return None
    chosen = np.zeros(n, dtype=bool)
    chosen[np.random.default_rng([SHAP_STREAM, int(cfg["seed"]) % 2 ** 64]).choice(n, wanted, replace=False)] = True
    return chosen


def mean_of_subsample(np, sizes, n: int):
    """(mean, standard error, carriers) of the columns of sizes, the values of m events drawn without replacement from n. The error is
    that of the draw alone, for these n events; so it holds for correlated events too.

    carriers is the number of drawn events that the error rests on: (sum d^2)^2 / sum d^4 with d the distance from the mean; about k for a
    flag that is set in k of them. With few of them a draw that misses the large values looks precise. If their number has a Poisson
    distribution, the probability that a mean is given with an error and lies more than 1.96 errors off is at most 0.063 for every
    expected number when at least FEWEST_CARRIERS = 25 are asked for, 0.087 with 5."""
    m = len(sizes)
    mean = sizes.mean(axis=0)
    square = np.where(abs(sizes - mean) > 1e-7 * mean, sizes - mean, 0.0) ** 2  # below it: rounding, XGBoost gives single precision
    total = square.sum(axis=0)
    fourth = (square ** 2).sum(axis=0)
    carriers = np.divide(total ** 2, fourth, out=np.zeros(len(mean)), where=fourth > 0)
    return mean, np.sqrt(total / (m - 1) / m * (1 - m / n)), carriers


def events_off_the_common_value(np, values) -> list[int]:
    """For each column the number of events whose value is not the most common one (NaN is one value). For a flag that is rarely set, these
    events carry its effect; when the draw has none of them, the TreeSHAP values themselves do not show that anything is missing."""
    return [len(column) - int(np.unique(column, return_counts=True)[1].max()) for column in values.T]


class Xgb:
    name = "xgboost"

    def __init__(self, cfg, features):
        self.xgb, self.cfg, self.features = need("xgboost"), cfg, features
        self.keeps_matrix = cfg["tree_method"] == "hist"  # the other methods change or do not take a matrix of bins
        self.device = {} if cfg["device"] == "cpu" else {"device": cfg["device"]}

    def check_device(self, np):
        """XGBoost goes on with the CPU, with a warning only, when it finds no GPU: asks which device it took."""
        if not self.device:
            return
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                booster = self.xgb.train({**self.device, "tree_method": "hist"}, self.xgb.DMatrix(np.eye(2), label=[0, 1]), 1)
                found = json.loads(booster.save_config())["learner"]["generic_param"]["device"]
            except ValueError as exc:
                found = reason_of(exc)
        if not (found == self.cfg["device"] or found.startswith("cuda:") and self.cfg["device"] == "cuda"):
            raise Stop("incomplete", reason=f"device {self.cfg['device']} is not available to XGBoost here (it would use: {found}); "
                                            'set device to "cpu" or run on a node with a GPU')

    def check_features(self, np, x):
        """XGBoost refuses infinite values; events of the validation part would show it only after the first fit."""
        for j, name in enumerate(self.features):
            with np.errstate(over="ignore"):
                count = int(np.isinf(x[:, j].astype(np.float32)).sum())
            if count:
                raise InputError(f"feature {name!r} has {count} value(s) that are infinite in single precision, which the xgboost "
                                 "backend does not take; write NaN for a missing value")

    def prepare(self, np, x, y, w, train, early_stopping):
        """The matrices of one fold for fit; train and early_stopping are masks over all events."""
        def matrix(kind, rows, **more):
            return kind(single_precision(np, x, rows), label=y[rows], weight=w[rows], missing=np.nan, feature_names=self.features, **more)
        stops = int(self.cfg["early_stopping_rounds"]) > 0 and early_stopping.any()
        kind, more = (self.xgb.QuantileDMatrix, {"nthread": int(self.cfg["n_threads"])}) if self.keeps_matrix else (self.xgb.DMatrix, {})
        return {"train": matrix(kind, train, **more), "early_stopping": matrix(self.xgb.DMatrix, early_stopping) if stops else None}

    def fit(self, np, prepared, hp):
        reg = self.cfg["task"] == "regression"
        params = {"objective": "reg:squarederror" if reg else "binary:logistic", "eval_metric": "rmse" if reg else "logloss",
                  "tree_method": self.cfg["tree_method"], **self.device,
                  "seed": int(self.cfg["seed"]), "nthread": int(self.cfg["n_threads"]),
                  "max_depth": int(hp.get("max_depth", 6)), "eta": float(hp.get("learning_rate", 0.3))}
        for k in ("min_child_weight", "subsample", "reg_lambda"):
            if k in hp:
                params[{"reg_lambda": "lambda"}.get(k, k)] = float(hp[k])
        es = int(self.cfg["early_stopping_rounds"])
        evals, kw = [], {}
        if prepared["early_stopping"] is not None:
            evals, kw = [(prepared["early_stopping"], "val")], {"early_stopping_rounds": es}
        booster = self.xgb.train(params, prepared["train"], num_boost_round=int(hp.get("n_estimators", 100)), evals=evals,
                                 verbose_eval=False, **kw)
        best = getattr(booster, "best_iteration", None) if es > 0 else None
        n = (best + 1) if best is not None else booster.num_boosted_rounds()
        return {"booster": booster, "rounds": int(n)}

    def predict(self, np, model, x, rows):
        """The scores of the events in the mask rows."""
        places = np.flatnonzero(rows)
        score = np.empty(len(places))
        for start in range(0, len(places), BLOCK_ROWS):
            block = x[places[start:start + BLOCK_ROWS]]
            score[start:start + len(block)] = model["booster"].inplace_predict(block, iteration_range=(0, model["rounds"]), missing=np.nan)
        return score

    def has_split(self, model) -> bool:
        """Whether any tree that the prediction uses has a split."""
        return model["rounds"] > 0 and bool(model["booster"][:model["rounds"]].get_score(importance_type="weight"))

    def minimum_class_weight(self, hp) -> float:
        """Below this sum of training weights a class can be too light to be split off: 10 min_child_weight, the
        smallest summed hessian of a leaf, which is at most a quarter of the summed weight. A large reg_lambda also
        holds back a light class; this limit does not cover that."""
        return 10.0 * float(hp.get("min_child_weight", 1))

    def save(self, model, path: Path) -> Path:
        out = path.with_suffix("." + self.cfg["model_format"])
        model["booster"].save_model(str(out))
        return out

    def importance(self, np, models, x, fold):
        """Gain and cover of the fold models, and TreeSHAP of the test-fold events, each explained by the model that never saw it."""
        gain, cover, n = {}, {}, len(x)
        chosen = explained_rows(np, n, self.cfg)
        total, sizes = np.zeros(len(self.features)), []
        for k, m in enumerate(models):
            for kind, acc in (("gain", gain), ("cover", cover)):
                for f, v in m["booster"].get_score(importance_type=kind).items():
                    acc[f] = acc.get(f, 0.0) + v / len(models)
            rows = fold == k if chosen is None else (fold == k) & chosen
            if rows.any():
                d = self.xgb.DMatrix(x[rows], missing=np.nan, feature_names=self.features)
                c = m["booster"].predict(d, pred_contribs=True, iteration_range=(0, m["rounds"]))
                for i in range(len(self.features)):
                    total[i] += float(np.abs(c[:, i]).sum())
                if chosen is not None:
                    sizes.append(np.abs(c[:, :len(self.features)]).astype(float))
        result = {"gain": {f: gain.get(f, 0.0) for f in self.features},
                  "cover": {f: cover.get(f, 0.0) for f in self.features},
                  "tree_shap_mean_abs": dict(zip(self.features, (total / n).tolist())),
                  "note": "gain and cover averaged over the fold models; TreeSHAP = mean |pred_contribs| on the test folds",
                  "tree_shap_events": n, "tree_shap_events_available": n, "tree_shap_standard_error": None, "tree_shap_carriers": None}
        if chosen is not None:
            result.update(self.estimate(np, np.concatenate(sizes), x[chosen], n, set(gain)))
            result["note"] += f", from a random subsample of {result['tree_shap_events']} of {n} events. " + result.pop("more")
        return result

    def estimate(self, np, sizes, values, n: int, used: set) -> dict:
        """The TreeSHAP fields from the |TreeSHAP| (sizes) and the features (values) of the drawn events; used: the features that a tree splits
        on (the others are exactly 0). Not seen: a few far values of a feature that varies otherwise, when the draw has none of them."""
        mean, error, carriers = mean_of_subsample(np, sizes, n)
        carriers = np.minimum(carriers, events_off_the_common_value(np, values))
        unsettled = [f for f, count in zip(self.features, carriers.tolist()) if f in used and count < FEWEST_CARRIERS]
        more = ("tree_shap_standard_error is the error of this draw against the value for all events; it does not cover another training or "
                "another simulated sample. The order of features that differ by less than about two errors is not settled: set "
                'importance_events to "all"')
        if unsettled:
            more += (f". No error is given for {', '.join(unsettled)}: fewer than {FEWEST_CARRIERS} drawn events carry the variation of the value "
                     '(tree_shap_carriers), so the value itself can be far off; use "all" for them')
        return {"tree_shap_mean_abs": dict(zip(self.features, mean.tolist())), "tree_shap_events": len(sizes), "more": more,
                "tree_shap_standard_error": {f: None if f in unsettled else e for f, e in zip(self.features, error.tolist())},
                "tree_shap_carriers": {f: round(c, 1) for f, c in zip(self.features, carriers.tolist())}}

    def version(self):
        return self.xgb.__version__


class SklearnBackend:
    name = "sklearn"
    keeps_matrix = False  # scikit-learn bins the features in every fit

    def __init__(self, cfg, features):
        need("sklearn")
        from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
        self.reg = cfg["task"] == "regression"
        self.cls = HistGradientBoostingRegressor if self.reg else HistGradientBoostingClassifier
        self.cfg, self.features = cfg, features
        try:
            from threadpoolctl import threadpool_limits
            self.limits = threadpool_limits
        except ImportError:
            self.limits = None

    def _make(self, hp, n_iter):
        md = hp.get("max_depth")
        return self.cls(max_depth=None if md is None else int(md), learning_rate=float(hp.get("learning_rate", 0.1)),
                        max_iter=int(n_iter), early_stopping=False, random_state=int(self.cfg["seed"]),
                        min_samples_leaf=int(hp.get("min_child_weight", 20)),
                        l2_regularization=float(hp.get("reg_lambda", 0.0)))

    def _fit(self, est, x, y, w):
        if self.limits:
            with self.limits(limits=int(self.cfg["n_threads"])):
                return est.fit(x, y, sample_weight=w)
        return est.fit(x, y, sample_weight=w)

    def check_device(self, np):
        """Always the CPU."""

    def check_features(self, np, x):
        """Infinite values are taken."""

    def prepare(self, np, x, y, w, train, early_stopping):
        return [values[rows] for rows in (train, early_stopping) for values in (x, y, w)]

    def fit(self, np, prepared, hp):
        xtr, ytr, wtr, xva, yva, wva = prepared
        n = int(hp.get("n_estimators", 100))
        est = self._fit(self._make(hp, n), xtr, ytr, wtr)
        es = int(self.cfg["early_stopping_rounds"])
        if es > 0 and len(yva):
            losses = []
            staged = est.staged_predict(xva) if self.reg else est.staged_predict_proba(xva)
            for p in staged:
                if self.reg:
                    losses.append(float(np.sum(wva * (p - yva) ** 2) / np.sum(wva)))
                    continue
                q = np.clip(p[:, 1], 1e-12, 1 - 1e-12)
                losses.append(float(-np.sum(wva * (yva * np.log(q) + (1 - yva) * np.log(1 - q))) / np.sum(wva)))
            best, since = 0, 0
            for i, v in enumerate(losses):
                if v < losses[best]:
                    best, since = i, 0
                else:
                    since += 1
                    if since >= es:
                        break
            if best + 1 < n:
                est = self._fit(self._make(hp, best + 1), xtr, ytr, wtr)
        return {"est": est, "rounds": int(est.n_iter_)}

    def predict(self, np, model, x, rows):
        """The scores of the events in the mask rows."""
        if self.reg:
            return np.asarray(model["est"].predict(x[rows]), dtype=float)
        return np.asarray(model["est"].predict_proba(x[rows])[:, 1], dtype=float)

    def has_split(self, model) -> bool:
        """Whether any tree that the prediction uses has a split."""
        return any(len(tree.nodes) > 1 for it in model["est"]._predictors for tree in it)

    def minimum_class_weight(self, hp) -> float:
        """The same for scikit-learn, whose limit is a fixed summed hessian of 1e-3 (min_hessian_to_split)."""
        return 0.02

    def save(self, model, path: Path):
        return None  # scikit-learn has no pickle-free model format: not saved

    def tree_hash(self, model) -> bytes:
        h = hashlib.sha256()
        for it in model["est"]._predictors:
            for pred in it:
                h.update(pred.nodes.tobytes())
        h.update(repr(model["est"]._baseline_prediction.tolist()).encode())
        return h.digest()

    def importance(self, np, models, x, fold):
        return {"note": "gain, cover and TreeSHAP need the xgboost backend; use permutation importance on the test folds"}

    def version(self):
        import sklearn
        return sklearn.__version__


def single_precision(np, x, rows):
    """The rows of a mask in float32, copied in blocks."""
    places = np.flatnonzero(rows)
    out = np.empty((len(places), x.shape[1]), dtype=np.float32)
    for start in range(0, len(places), BLOCK_ROWS):
        out[start:start + BLOCK_ROWS] = x[places[start:start + BLOCK_ROWS]]
    return out


def reason_of(exc: Exception) -> str:
    """The first line of an error, without the time and the source file that XGBoost puts in front."""
    lines = str(exc).strip().splitlines() or [type(exc).__name__]
    return re.sub(r"^\[[\d:]+\] \S+: ", "", lines[0])


@contextmanager
def refusals_of(backend):
    """What the backend does not take (a hyperparameter, the tree method, a feature name) is bad input, not a fault of the program."""
    try:
        yield
    except (InputError, Stop):
        raise
    except (TypeError, ValueError, OverflowError) as exc:
        raise InputError(f"the {backend.name} backend refuses this training: {reason_of(exc)}") from exc


# ---------------------------------------------------------------- stages

def open_backend(args, state: dict) -> None:
    cfg = state["cfg"]
    backend = (Xgb if cfg["backend"] == "xgboost" else SklearnBackend)(cfg, cfg["features"])
    backend.check_device(state["np"])
    state["backend"] = backend


def check_features(args, state: dict) -> None:
    """Before the output folder is made."""
    state["backend"].check_features(state["np"], state["x"])


def train_and_select(args, state: dict) -> None:
    """Trains every grid point for every fold and keeps the point with the best mean objective on the validation parts."""
    np, cfg, backend, x = (state[name] for name in ("np", "cfg", "backend", "x"))
    K = state["n_folds"]
    grid_names = sorted(cfg["hyperparameters"])
    grid = [dict(zip(grid_names, combo)) for combo in itertools.product(*(cfg["hyperparameters"][g] for g in grid_names))]
    prepared: dict = {}
    objective, best, best_models = [], None, []
    for gi, hp in enumerate(grid):
        vals, models = [], []
        for k in range(K):
            parts = fold_parts(state, k)
            with refusals_of(backend):
                matrices = prepared.get(k) or backend.prepare(np, x, state["y"], state["fold_weights"][k], parts["train"], parts["early_stopping"])
                if backend.keeps_matrix and len(grid) > 1:
                    prepared[k] = matrices
                model = backend.fit(np, matrices, hp)
            del matrices
            models.append(model)
            if not state["validation_usable"][k]:  # nothing to score (scikit-learn refuses an empty array); nanmean skips it
                vals.append(float("nan"))
                continue
            vals.append(validation_objective(state, k, backend.predict(np, model, x, parts["validation"])))
        objective.append(float(np.nanmean(vals)) if len(vals) else float("nan"))
        if best is None or (math.isfinite(objective[gi]) and not objective[gi] <= objective[best]):  # the first of equal points
            best, best_models = gi, models
    prepared.clear()
    if state["regression"] and len(grid) == 1 and not math.isfinite(objective[0]):  # nothing to choose, so nothing to refuse
        state["warnings"].append("the validation RMSE is not defined with the signed weights (no net weight, or a negative mean square); with "
                                 "one hyperparameter point nothing depends on it")
    elif state["regression"] and not any(math.isfinite(o) for o in objective):
        raise InputError("no hyperparameter point has a defined validation RMSE with the signed weights, so there is nothing to choose by. "
                         "Either the validation parts have no net weight: use more events, a larger validation_fraction or fewer folds. Or the "
                         "mean square is negative, because the events with negative weights have larger residuals: more events need not "
                         "help. In both cases a run with one hyperparameter point works")
    elif not any(math.isfinite(o) for o in objective):
        raise InputError("no hyperparameter point has a finite validation objective (validation parts without "
                         "net weight or separable events); raise validation_fraction, "
                         "use fewer folds or more events")
    if len(grid) > 1 and (warning := noisy_choice_warning(state)):
        state["warnings"].append(warning)
    accept_models(state, grid, [o if math.isfinite(o) else None for o in objective], best, best_models)


def accept_models(state: dict, grid: list[dict], objective: list[float], best: int, models: list[dict]) -> None:
    """Stores the models of the selected grid point; a model without any split ends the run."""
    cfg, backend = state["cfg"], state["backend"]
    blind = [k for k in range(state["n_folds"]) if not backend.has_split(models[k])]
    if blind:
        leftovers = leftover_files(state["out_dir"])
        raise Stop("failed", reason=(f"the selected model of fold {', '.join(map(str, blind))} has no split in any tree: "
                                     "nothing was learned, and every event of the fold would get the same score. Check that "
                                     "the features separate the target, the size of the fold against min_child_weight, and "
                                     "the training weights (training_weight_scale, class_balancing)"
                                     + (f". {', '.join(leftovers)} in {state['out_dir']} are from an earlier run"
                                        if leftovers else "")),
                   files_of_an_earlier_run=leftovers,
                   folds_without_a_split=blind, hyperparameters={"selected": grid[best]}, weights=state["weights"])
    state.update(grid=grid, objective=objective, selected=best, models=models)
    if not state["regression"]:
        state["warnings"] += light_class_warnings(backend, grid[best], state["class_sums"], cfg["class_balancing"])


def score_events(args, state: dict) -> None:
    """Scores every event with the model of its own fold, and the training rows of each fold for the overtraining check."""
    np, backend, models, x, y, w = (state[name] for name in ("np", "backend", "models", "x", "y", "w"))
    score = np.empty(state["n"])
    train_s, train_w, train_y = [], [], []
    for k in range(state["n_folds"]):
        parts = fold_parts(state, k)
        te, tr = parts["test"], parts["train"]
        score[te] = backend.predict(np, models[k], x, te)
        train_s.append(backend.predict(np, models[k], x, tr))
        train_w.append(w[tr])
        train_y.append(y[tr])
    state.update(score=score, training_scores={"score": np.concatenate(train_s), "weight": np.concatenate(train_w),
                                               "label": np.concatenate(train_y)})


def add_importance(args, state: dict) -> None:
    state["importance"] = state["backend"].importance(state["np"], state["models"], state["x"], state["fold"])


def record_environment(args, state: dict) -> None:
    cfg, backend = state["cfg"], state["backend"]
    state["environment"] = {
        "framework": f"{backend.name} {backend.version()} (numpy {state['np'].__version__})", "device": cfg["device"], "precision": "fp32",
        "seeds": {"seed": int(cfg["seed"]), "n_threads": int(cfg["n_threads"])}}

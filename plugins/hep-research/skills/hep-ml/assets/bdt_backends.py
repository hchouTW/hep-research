"""BDT trainer, part 4: the backends xgboost and scikit-learn, training over the hyperparameter grid, scores and importance.

A backend has fit, predict, has_split, minimum_class_weight, save, importance and version. How the parts work together:
bdt_inputs.py.
"""
from __future__ import annotations

import hashlib
import itertools
import math
import sys
from pathlib import Path

_ASSETS = Path(__file__).resolve().parent
if str(_ASSETS) not in sys.path:
    sys.path.insert(0, str(_ASSETS))
from bdt_evaluation import validation_objective  # noqa: E402
from bdt_folds import fold_parts  # noqa: E402
from bdt_inputs import InputError, Stop, need  # noqa: E402
from bdt_records import leftover_files  # noqa: E402
from bdt_weights import light_class_warnings  # noqa: E402

DEFAULTS = {"early_stopping_rounds": 0, "tree_method": "hist", "model_format": "json"}


def check_config(cfg: dict) -> None:
    """Checks of new keys go here; those of backend, hyperparameters and model_format are in bdt_inputs.check_config."""


def needed_columns(cfg: dict) -> list[str]:
    return []


class Xgb:
    name = "xgboost"

    def __init__(self, cfg, features):
        self.xgb, self.cfg, self.features = need("xgboost"), cfg, features

    def fit(self, np, xtr, ytr, wtr, xva, yva, wva, hp):
        reg = self.cfg["task"] == "regression"
        params = {"objective": "reg:squarederror" if reg else "binary:logistic", "eval_metric": "rmse" if reg else "logloss",
                  "tree_method": self.cfg["tree_method"],
                  "seed": int(self.cfg["seed"]), "nthread": int(self.cfg["n_threads"]),
                  "max_depth": int(hp.get("max_depth", 6)), "eta": float(hp.get("learning_rate", 0.3))}
        for k in ("min_child_weight", "subsample", "reg_lambda"):
            if k in hp:
                params[{"reg_lambda": "lambda"}.get(k, k)] = float(hp[k])
        dtr = self.xgb.DMatrix(xtr, label=ytr, weight=wtr, missing=np.nan, feature_names=self.features)
        es = int(self.cfg["early_stopping_rounds"])
        evals, kw = [], {}
        if es > 0 and len(yva):
            evals = [(self.xgb.DMatrix(xva, label=yva, weight=wva, missing=np.nan, feature_names=self.features), "val")]
            kw["early_stopping_rounds"] = es
        booster = self.xgb.train(params, dtr, num_boost_round=int(hp.get("n_estimators", 100)), evals=evals,
                                 verbose_eval=False, **kw)
        best = getattr(booster, "best_iteration", None) if es > 0 else None
        n = (best + 1) if best is not None else booster.num_boosted_rounds()
        return {"booster": booster, "rounds": int(n)}

    def predict(self, np, model, x):
        d = self.xgb.DMatrix(x, missing=np.nan, feature_names=self.features)
        return np.asarray(model["booster"].predict(d, iteration_range=(0, model["rounds"])), dtype=float)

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

    def importance(self, np, models, x_by_fold):
        gain, cover, shap, nshap = {}, {}, dict.fromkeys(self.features, 0.0), 0
        for m, x in zip(models, x_by_fold):
            for kind, acc in (("gain", gain), ("cover", cover)):
                for f, v in m["booster"].get_score(importance_type=kind).items():
                    acc[f] = acc.get(f, 0.0) + v / len(models)
            if len(x):
                d = self.xgb.DMatrix(x, missing=np.nan, feature_names=self.features)
                c = m["booster"].predict(d, pred_contribs=True, iteration_range=(0, m["rounds"]))
                for i, f in enumerate(self.features):
                    shap[f] += float(np.abs(c[:, i]).sum())
                nshap += len(x)
        return {"gain": {f: gain.get(f, 0.0) for f in self.features},
                "cover": {f: cover.get(f, 0.0) for f in self.features},
                "tree_shap_mean_abs": {f: v / max(nshap, 1) for f, v in shap.items()},
                "note": "gain and cover averaged over the fold models; TreeSHAP = mean |pred_contribs| on the test folds"}

    def version(self):
        return self.xgb.__version__


class SklearnBackend:
    name = "sklearn"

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

    def fit(self, np, xtr, ytr, wtr, xva, yva, wva, hp):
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

    def predict(self, np, model, x):
        if self.reg:
            return np.asarray(model["est"].predict(x), dtype=float)
        return np.asarray(model["est"].predict_proba(x)[:, 1], dtype=float)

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

    def importance(self, np, models, x_by_fold):
        return {"note": "gain, cover and TreeSHAP need the xgboost backend; use permutation importance on the test folds"}

    def version(self):
        import sklearn
        return sklearn.__version__


# ---------------------------------------------------------------- stages

def open_backend(args, state: dict) -> None:
    cfg = state["cfg"]
    backend = (Xgb if cfg["backend"] == "xgboost" else SklearnBackend)(cfg, cfg["features"])
    state["backend"] = backend


def train_and_select(args, state: dict) -> None:
    """Trains every grid point for every fold and keeps the point with the best mean objective on the validation parts."""
    np, cfg, backend, x, y = (state[name] for name in ("np", "cfg", "backend", "x", "y"))
    K = state["n_folds"]
    grid_names = sorted(cfg["hyperparameters"])
    grid = [dict(zip(grid_names, combo)) for combo in itertools.product(*(cfg["hyperparameters"][g] for g in grid_names))]
    trained: dict = {}
    objective = []
    for gi, hp in enumerate(grid):
        vals = []
        for k in range(K):
            parts, wk = fold_parts(state, k), state["fold_weights"][k]
            tr, es = parts["train"], parts["early_stopping"]
            model = backend.fit(np, x[tr], y[tr], wk[tr], x[es], y[es], wk[es], hp)
            trained[(gi, k)] = model
            if not state["validation_usable"][k]:  # nothing to score (scikit-learn refuses an empty array); nanmean skips it
                vals.append(float("nan"))
                continue
            vals.append(validation_objective(state, k, backend.predict(np, model, x[parts["validation"]])))
        objective.append(float(np.nanmean(vals)) if len(vals) else float("nan"))
    if not any(math.isfinite(o) for o in objective):
        raise InputError("no hyperparameter point has a finite validation objective (validation parts without "
                         "weight or separable events); raise validation_fraction, use fewer folds or more events")
    best = max(range(len(grid)), key=lambda i: (objective[i] if math.isfinite(objective[i]) else -math.inf, -i))
    accept_models(state, grid, objective, best, [trained[(best, k)] for k in range(K)])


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
        score[te] = backend.predict(np, models[k], x[te])
        train_s.append(backend.predict(np, models[k], x[tr]))
        train_w.append(w[tr])
        train_y.append(y[tr])
    state.update(score=score, training_scores={"score": np.concatenate(train_s), "weight": np.concatenate(train_w),
                                               "label": np.concatenate(train_y)})


def add_importance(args, state: dict) -> None:
    folds = [state["x"][state["fold"] == k] for k in range(state["n_folds"])]
    state["importance"] = state["backend"].importance(state["np"], state["models"], folds)


def record_environment(args, state: dict) -> None:
    """After training, so that a seed or a thread count that is no number fails where the backend reads it."""
    cfg, backend = state["cfg"], state["backend"]
    state["environment"] = {
        "framework": f"{backend.name} {backend.version()} (numpy {state['np'].__version__})", "device": "cpu", "precision": "fp32",
        "seeds": {"seed": int(cfg["seed"]), "n_threads": int(cfg["n_threads"])}}

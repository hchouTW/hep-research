"""BDT trainer, part 1: configuration and events; and the connections between the parts (scripts/train_bdt.py runs them).

  bdt_inputs      configuration, reading                    bdt_backends    xgboost and scikit-learn, training, importance
  bdt_folds       keys, folds, validation part              bdt_evaluation  metrics, working points, sculpting
  bdt_weights     negative-weight policies, normalization   bdt_records     output files, run summary, output

This module imports no other bdt_* module; every other one may import it. A new feature goes into the module it belongs to and
needs no line in another one:

  configuration   Every module has DEFAULTS (key: default; the ones not given are listed under defaults_used),
                  check_config(cfg), which raises InputError, and needed_columns(cfg), the table columns it needs. A key
                  without a default is read with cfg.get. A column that is absent is refused by name.
  columns         numeric_column(state, name) and stored_column(state, name) give a needed column, one value per event.
                  Take columns only through them: how the table is held may change.
  state           One dictionary for the run (table below). A stage is a function (args, state); it reads what earlier stages
                  stored and stores its own results. A module may add keys.
  output          state["summary_additions"] is copied to the top level of run_summary.json and state["result_additions"] to
                  that of the JSON on stdout. A name that is already there is an error, never replaced. state["warnings"] is
                  a list of texts. Blocks that exist are built by the module of their content: folds by
                  bdt_folds.folds_record, weights by bdt_weights.weights_record, metrics by bdt_evaluation, environment by
                  bdt_backends.
  end of a run    InputError: rejected, exit 2. Stop(status, reason=..., ...): incomplete or missing-dependency (exit 3) or
                  failed (exit 1); its fields go to stdout.

Keys of state, by the stage that sets them (n events, K folds; masks are Boolean arrays over all events):

  read_configuration   np (NumPy), cfg, defaults_used, modules, warnings, summary_additions, result_additions
  open_backend         backend
  read_events          columns, n, ids (texts), regression (bool), x (n x features, NaN = missing), y (classes: 1 signal,
                       0 background), w (signed physical weights), mass (or None)
  apply_policy         negative (mask), weights (the output's "weights"), training_weight (before the factors of a fold),
                       used_in_training (mask of the policy)
  assign_folds         n_folds, fold (0 to K-1 per event), fold_rule (method, key columns, forms), grouping_key,
                       validation_rows (K masks: the validation part when fold k is the test fold);
                       event_keys (text per event from the event_number columns, always: rows with one key are one event,
                       the unit of a bootstrap) and split_groups (text per event: what must not be shared between folds,
                       written as "groups" of the fold manifest; the event key, or the group of folds that a user supplies)
  open_output          out_dir
  check_folds          split_manifest, split_manifest_sha256, split_report, validation_usable (K flags)
  weigh_folds          fold_weights (K arrays over all events), class_sums, class_factors_per_fold, training_weight_scales
  train_and_select     grid, objective (one value per grid point), selected (its index), models (K dictionaries: "rounds" is
                       the number of trees that prediction uses, an integer; the other entries belong to the backend)
  score_events         score (out of fold), training_scores: {"score", "weight", "label"} of the training rows of all folds
  evaluate             test_metrics, regression_validation, overtraining, working_points, mass_sculpting
  add_importance       importance
  record_environment   environment (block of the run summary)
  write_summary        model_hash, model_files, summary

bdt_folds.fold_parts(state, k) gives the masks of one fold: train, early_stopping, validation, test.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

BACKENDS = ("xgboost", "sklearn")
INSTALL = {"numpy": "pip install 'numpy>=2.4,<3'",
           "scipy": "pip install 'scipy>=1.17,<2'",
           "xgboost": "pip install 'xgboost>=3.4,<4'  (optional extra `bdt`: pip install '.[bdt]')",
           "sklearn": "pip install 'scikit-learn>=1.9,<2'  (optional extra `bdt`: pip install '.[bdt]')",
           "pyarrow": "pip install pyarrow  (for Parquet input; or use CSV/.npz)",
           "uproot": "pip install uproot awkward  (optional extra `root-uproot`; for ROOT input)"}
DEFAULTS = {"signal_label": 1, "seed": 0, "n_threads": 1, "missing_values": {}, "units": {}, "task": "classification"}
BALANCING = ("none", "equal-sum")
WEIGHT_SCALES = ("mean-one", "none")
REQUIRED = ("features", "label", "weight", "event_number", "folds", "backend", "hyperparameters", "objective")


class InputError(ValueError):
    """Bad input: exit 2."""


class Stop(Exception):
    """A run that ends without a result: status incomplete or missing-dependency (exit 3), or failed (exit 1)."""

    def __init__(self, status, **fields):
        super().__init__(fields.get("reason") or fields.get("error"))
        self.status, self.fields = status, fields


def need(module):
    try:
        return __import__(module)
    except ImportError as exc:
        raise Stop("missing-dependency", error=f"{module} is not installed ({exc})", install=INSTALL[module]) from exc


# ---------------------------------------------------------------- configuration

def collect_defaults(modules) -> dict:
    """The defaults of all modules in one dictionary, as fresh copies; a key may have one owner only."""
    merged: dict = {}
    for module in modules:
        if twice := sorted(set(merged) & set(module.DEFAULTS)):
            raise RuntimeError(f"{module.__name__} repeats the defaults {twice} of another module")
        merged.update(module.DEFAULTS)
    return json.loads(json.dumps(merged))


def load_config(path, modules) -> tuple[dict, list[str]]:
    """The checked configuration with the defaults of the modules filled in, and the names of the defaults used."""
    try:
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read the config {path}: {exc}") from exc
    if not isinstance(cfg, dict):
        raise InputError("the config must be a JSON object")
    missing = [k for k in REQUIRED if k not in cfg]
    if missing:
        raise InputError(f"config is missing {missing} (no defaults for these)")
    defaults = collect_defaults(modules)
    defaults_used = sorted(k for k in defaults if k not in cfg)
    cfg = {**defaults, **cfg}
    for module in modules:
        module.check_config(cfg)
    return cfg, defaults_used


def check_config(cfg: dict) -> None:
    """The checks of all keys that existed before the modules were split, in their old order: with two faults the first
    one is named. The checks of a new key go into the module that uses it."""
    if cfg["backend"] not in BACKENDS:
        raise InputError(f"backend must be one of {BACKENDS}")
    if cfg["task"] not in ("classification", "regression"):
        raise InputError("task must be classification or regression")
    if cfg["task"] == "regression":
        if cfg["objective"] != "rmse":
            raise InputError("a regression needs objective rmse (squared-error loss, lowest validation RMSE kept)")
        if cfg.get("mass_column") or cfg["working_point_efficiencies"]:
            raise InputError("mass_column and working_point_efficiencies apply to a classifier only")
    elif cfg["objective"] not in ("auc", "asimov"):
        raise InputError("objective must be auc or asimov")
    if (floor := cfg.get("asimov_min_background_neff")) is not None:
        if isinstance(floor, bool) or not isinstance(floor, (int, float)) or not 0 < floor < math.inf:
            raise InputError("asimov_min_background_neff must be a positive number")
        if cfg["objective"] != "asimov":
            raise InputError("asimov_min_background_neff applies to objective asimov only")
    if cfg["class_balancing"] not in BALANCING:
        raise InputError(f"class_balancing must be one of {BALANCING}")
    if cfg["training_weight_scale"] not in WEIGHT_SCALES:
        raise InputError(f"training_weight_scale must be one of {WEIGHT_SCALES}")
    if cfg["class_balancing"] != "none" and cfg["task"] == "regression":
        raise InputError("class_balancing applies to a classifier only")
    if not isinstance(cfg["mass_bins"], int) or isinstance(cfg["mass_bins"], bool) or cfg["mass_bins"] < 2:
        raise InputError("mass_bins must be an integer >= 2")
    if not isinstance(cfg["folds"], int) or isinstance(cfg["folds"], bool) or cfg["folds"] < 2:
        raise InputError("folds must be an integer >= 2")
    if not (isinstance(cfg["features"], list) and cfg["features"] and all(isinstance(f, str) for f in cfg["features"])):
        raise InputError("features must be a non-empty list of column names")
    hp = cfg["hyperparameters"]
    if not isinstance(hp, dict) or not hp or not all(isinstance(v, list) and v for v in hp.values()):
        raise InputError("hyperparameters must map names to non-empty lists of values")
    unknown = set(hp) - {"max_depth", "learning_rate", "n_estimators", "min_child_weight", "subsample", "reg_lambda"}
    if unknown:
        raise InputError(f"unknown hyperparameters {sorted(unknown)}")
    if not 0 < float(cfg["validation_fraction"]) < 1:
        raise InputError("validation_fraction must be in (0, 1)")
    if cfg["model_format"] not in ("json", "ubj"):
        raise InputError("model_format must be json or ubj (no pickle)")
    if cfg.get("mass_column") and cfg["mass_column"] in cfg["features"]:
        raise InputError("mass_column must not be a training feature")
    for e in cfg["working_point_efficiencies"]:
        if not 0 < float(e) <= 1:
            raise InputError("working_point_efficiencies must be in (0, 1]")


def needed_columns(cfg: dict) -> list[str]:
    return cfg["features"] + [cfg["label"], cfg["weight"]] + ([cfg["id"]] if cfg.get("id") else [])


# ---------------------------------------------------------------- events

def read_table(path: Path, cfg: dict) -> dict[str, list]:
    """Column name -> list of values (strings or numbers)."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        try:
            with open(path, newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                cols: dict[str, list] = {c: [] for c in (reader.fieldnames or [])}
                for row in reader:
                    for c in cols:
                        cols[c].append(row[c])
        except OSError as exc:
            raise InputError(f"cannot read {path}: {exc}") from exc
        return cols
    np = need("numpy")
    if suffix == ".npz":
        try:
            with np.load(path, allow_pickle=False) as z:
                return {k: z[k].tolist() for k in z.files}
        except (OSError, ValueError) as exc:
            raise InputError(f"cannot read {path}: {exc}") from exc
    if suffix == ".parquet":
        need("pyarrow")
        import pyarrow.parquet as pq
        return pq.read_table(path).to_pydict()
    if suffix == ".root":
        uproot = need("uproot")
        if not cfg.get("tree"):
            raise InputError("ROOT input needs config 'tree'")
        tree = uproot.open(path)[cfg["tree"]]
        return {k: v.tolist() for k, v in tree.arrays(library="np").items()}
    raise InputError(f"unsupported input format {suffix!r} (csv, npz, parquet, root)")


def stored_column(state: dict, name: str) -> list:
    """A needed column as the file stores it, one value per event: text or numbers, for ids, groups and class names."""
    values = state["columns"][name]
    rows = len(values) if hasattr(values, "__len__") else "no"
    if rows != state["n"]:
        raise InputError(f"column {name!r} has {rows} rows, the label column {state['n']}")
    return values


def numeric_column(state: dict, name: str):
    """A needed column as float64, NaN and infinity included; a value that is no number is refused."""
    values = stored_column(state, name)
    try:
        return state["np"].array([float(v) for v in values], dtype=float)
    except (TypeError, ValueError) as exc:
        raise InputError(f"column {name!r} is not numeric: {exc}") from exc


# ---------------------------------------------------------------- stages

def read_configuration(args, modules) -> dict:
    """The state of a new run."""
    cfg, defaults_used = load_config(args.config, modules)
    return {"np": need("numpy"), "cfg": cfg, "defaults_used": defaults_used, "modules": modules, "warnings": [],
            "summary_additions": {}, "result_additions": {}}


def read_events(args, state: dict) -> None:
    np, cfg = state["np"], state["cfg"]
    cols = read_table(Path(args.data), cfg)
    reg = cfg["task"] == "regression"
    # the event-number columns are read as well, but bdt_folds.event_keys, a later step, names the one that is absent
    needed = [c for module in state["modules"] for c in module.needed_columns(cfg)]
    absent = [c for c in needed if c not in cols]
    if absent:
        raise InputError(f"columns {absent} are not in the data")
    n = len(cols[cfg["label"]])
    if n < 2 * cfg["folds"]:
        raise InputError(f"{n} rows are too few for {cfg['folds']} folds")
    ids = [str(v).strip() for v in cols[cfg["id"]]] if cfg.get("id") else [str(i) for i in range(n)]
    if len(set(ids)) != n:
        raise InputError("row ids must be unique")
    try:
        x = np.array([[float(cols[f][i]) for f in cfg["features"]] for i in range(n)], dtype=float)
        w = np.array([float(v) for v in cols[cfg["weight"]]], dtype=float)
        if reg:
            y = np.array([float(v) for v in cols[cfg["label"]]], dtype=float)
        else:
            y = np.array([1 if str(v).strip() in (str(cfg["signal_label"]), str(float(cfg["signal_label"]))) else 0
                          for v in cols[cfg["label"]]], dtype=float)
        mass = np.array([float(v) for v in cols[cfg["mass_column"]]], dtype=float) if cfg.get("mass_column") else None
    except ValueError as exc:
        raise InputError(f"a feature, weight or label value is not numeric: {exc}") from exc
    for j, f in enumerate(cfg["features"]):
        if f in cfg["missing_values"]:
            x[x[:, j] == float(cfg["missing_values"][f]), j] = np.nan
    if not np.all(np.isfinite(w)):
        raise InputError("non-finite event weight")
    if reg and not np.all(np.isfinite(y)):
        raise InputError("non-finite regression target")
    if not reg and (y.sum() == 0 or y.sum() == n):
        raise InputError("both classes (signal_label and the rest) must be present")
    state.update(columns=cols, n=n, ids=ids, regression=reg, x=x, y=y, w=w, mass=mass)

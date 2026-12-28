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
                  Take columns only through them. Only needed columns are read: as stored when another module than this one names
                  them, or when they are id, label or key; the other features are in x only.
  state           One dictionary for the run (table below). A stage is a function (args, state); it reads what earlier stages
                  stored and stores its own results. A module may add keys.
  output          state["summary_additions"] is copied to the top level of run_summary.json and state["result_additions"] to
                  that of the JSON on stdout. A name that is already there is an error, never replaced. state["warnings"] is
                  a list of texts. Blocks that exist are built by the module of their content: folds by
                  bdt_folds.folds_record, weights by bdt_weights.weights_record, metrics by bdt_evaluation, environment by
                  bdt_backends.
  end of a run    InputError: rejected, exit 2. Stop(status, reason=..., ...): incomplete or missing-dependency (exit 3) or
                  failed (exit 1); its fields go to stdout. The files that such a run added are removed (removes_new_files).

Keys of state, by the stage that sets them (n events, K folds; masks are Boolean arrays over all events):

  read_configuration   np (NumPy), cfg, defaults_used, modules, warnings, summary_additions, result_additions
  open_backend         backend
  read_events          columns (text: list; numbers: array of the stored type), n, ids (texts), regression (bool), x (n x features,
                       float64, NaN = missing), y (classes: 1 signal, 0 background), w (signed physical weights), mass (or None)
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

import json
import math
import sys
import zipfile
from contextlib import contextmanager
from pathlib import Path

_ASSETS = Path(__file__).resolve().parent
if str(_ASSETS) not in sys.path:
    sys.path.insert(0, str(_ASSETS))
import table_reader  # noqa: E402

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
CHUNK_ROWS = 65_536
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
    if (where := non_finite(cfg)) is not None:
        raise InputError(f"{where} holds NaN or an infinite number; the config must hold finite numbers"
                         + (" (NaN always counts as missing and needs no entry)" if where.startswith("missing_values") else ""))
    missing = [k for k in REQUIRED if k not in cfg]
    if missing:
        raise InputError(f"config is missing {missing} (no defaults for these)")
    defaults = collect_defaults(modules)
    defaults_used = sorted(k for k in defaults if k not in cfg)
    cfg = {**defaults, **cfg}
    try:
        for module in modules:
            module.check_config(cfg)
        check_types(cfg)
    except InputError:
        raise
    except (TypeError, ValueError, OverflowError) as exc:
        raise InputError(f"a config value has the wrong type: {exc}") from exc
    return cfg, defaults_used


def non_finite(value, where="") -> str | None:
    """The place of the first number in the config that is NaN or infinite (1e999 too), or None."""
    if isinstance(value, float) and not math.isfinite(value):
        return where or "the config"
    parts = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for name, part in parts:
        if found := non_finite(part, f"{where}.{name}" if where else str(name)):
            return found
    return None


def check_types(cfg: dict) -> None:
    """The types that the stages rely on; what int() and float() take, such as "7", is still taken."""
    for key in ("label", "weight", "id", "mass_column"):
        if cfg.get(key) and not isinstance(cfg[key], str):
            raise InputError(f"{key} must be the name of a column")
    for key in ("label", "weight"):
        if not cfg[key]:
            raise InputError(f"{key} must be the name of a column")
    keys = cfg["event_number"] if isinstance(cfg["event_number"], list) else [cfg["event_number"]]
    if not all(isinstance(key, str) for key in keys):
        raise InputError("event_number must be the name of a column or a list of names")
    if not isinstance(cfg["missing_values"], dict) and cfg["missing_values"] != []:
        raise InputError("missing_values must map features to numbers")
    for key, convert in (("seed", int), ("n_threads", int), ("early_stopping_rounds", int), ("asimov_scale", float),
                         *((("missing_values", name), float) for name in cfg["features"] if name in cfg["missing_values"])):
        value = cfg[key] if isinstance(key, str) else cfg[key[0]][key[1]]
        try:
            convert(value)
        except (TypeError, ValueError, OverflowError) as exc:
            name = key if isinstance(key, str) else ".".join(key)
            raise InputError(f"{name} must be {'an integer' if convert is int else 'a number'}, not {value!r}") from exc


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

def read_columns(path: Path, cfg: dict, stored: list[str], numeric: list[str], nullable: list[str]) -> tuple[list[str], list[dict], dict]:
    """(names of all columns, chunks {column: values}, {column with nulls: list}) of the table. Columns in stored keep their type;
    the ones in numeric become float64, also text that float() takes, as in a CSV file. A null is NaN in a numeric column, None in
    a column of nullable, whose module has a rule for it, and refused in the others. An absent column is left out: the caller names it."""
    suffix = path.suffix.lower()
    if suffix not in table_reader.FORMATS:
        raise InputError(f"unsupported input format {suffix!r} (csv, npz, parquet, root)")
    package = {".parquet": "pyarrow", ".root": "uproot"}.get(suffix)
    if package:
        need(package)
    if suffix == ".root" and not (cfg.get("tree") and isinstance(cfg["tree"], str)):
        raise InputError("ROOT input needs config 'tree'")
    tree = cfg["tree"] if suffix == ".root" else None  # other formats never looked at it
    try:
        header = table_reader.table_columns(path, tree=tree)
        stored, numeric = ([c for c in names if c in header] for names in (stored, numeric))
        with_nulls: dict = {}
        if suffix == ".npz":
            _check_lengths(path, cfg["label"], [*stored, *numeric])
        if held := bytes_columns(path, suffix, stored):
            raise InputError(f"column(s) {held} hold bytes, not text: ids, labels and keys must be text or numbers, so that every tool "
                             "reads the same names")
        try:
            chunks = _chunks(path, suffix, tree, stored, numeric)
        except table_reader.TableError:
            texts = [c for c in numeric if suffix != ".csv" and _is_text(path, tree, c)]
            if package:
                cells = {c: table_reader.read_cells(path, [c], tree=tree)[c] for c in stored if c in nullable}
                with_nulls = {c: values for c, values in cells.items() if None in values}
            if not texts and not with_nulls:
                raise
            chunks = _chunks(path, suffix, tree, [*(c for c in stored if c not in with_nulls), *texts],
                             [c for c in numeric if c not in texts])
            for chunk in chunks:
                chunk.update({c: _floats(c, chunk[c]) for c in texts})
    except table_reader.TableError as exc:
        raise InputError(str(exc)) from exc
    except table_reader.MissingDependency as exc:
        raise Stop("missing-dependency", error=str(exc), install=INSTALL.get(exc.package, exc.install)) from exc
    return header, chunks, with_nulls


def _chunks(path, suffix, tree, stored, numeric) -> list[dict]:
    """Text of a chunk becomes a list at once: one long text would widen the array of the whole column."""
    chunks = []
    rows = None if suffix == ".npz" else CHUNK_ROWS  # .npz columns are loaded whole
    for chunk in table_reader.iter_table(path, [*stored, *numeric], as_stored=stored, chunk_rows=rows, tree=tree):
        for name in numeric:
            if chunk[name].ndim != 1 or chunk[name].dtype.kind == "O":
                raise InputError(f"column {name!r} has more than one value per event")
        for name in stored:
            if chunk[name].dtype.kind == "U" and chunk[name].ndim == 1:
                chunk[name] = chunk[name].tolist()
        chunks.append(chunk)
    return chunks


def _is_text(path, tree, name) -> bool:
    try:
        first = next(iter(table_reader.iter_table(path, [name], as_stored=[name], chunk_rows=1, tree=tree)))
    except table_reader.TableError:
        return False
    return first[name].dtype.kind == "U"


def bytes_columns(path, suffix, names) -> list[str]:
    """The columns that hold bytes. The reader decodes them, while their names were b'...' in earlier runs of this tool, with
    other folds."""
    if suffix == ".npz":
        return [name for name in names if _npz_type(path, name)[0] == "S"]
    if suffix != ".parquet":
        return []
    import pyarrow as pa
    import pyarrow.parquet as parquet

    def binary(kind):
        kind = kind.value_type if pa.types.is_dictionary(kind) else kind
        return pa.types.is_binary(kind) or pa.types.is_large_binary(kind) or pa.types.is_fixed_size_binary(kind)
    schema = parquet.read_schema(path)
    return [name for name in names if binary(schema.field(name).type)]


def _npz_type(path, name) -> tuple[str, tuple]:
    """The kind and the shape of an array from its header alone; ("", ()) when it cannot be read, which the reader then reports."""
    from numpy.lib import format as npy
    try:
        with zipfile.ZipFile(path) as archive, archive.open(f"{name}.npy") as member:
            read = {(1, 0): npy.read_array_header_1_0, (2, 0): npy.read_array_header_2_0}[npy.read_magic(member)]
            shape, _, dtype = read(member)
            return dtype.kind, shape
    except (OSError, ValueError, KeyError, RuntimeError, NotImplementedError, zipfile.BadZipFile):
        return "", ()


def _check_lengths(path, label, names) -> None:
    rows = {name: shape[0] for name in [label, *names] if (shape := _npz_type(path, name)[1])}
    for name, count in rows.items():
        if count != rows.get(label, count):
            raise InputError(f"column {name!r} has {count} rows, the label column {rows[label]}")


def whole_column(np, chunks: list[dict], name: str):
    """One column of all chunks: a list for text and lists, otherwise an array."""
    parts = [chunk[name] for chunk in chunks]
    if any(isinstance(part, list) for part in parts):
        return [value for part in parts for value in part]
    if parts[0].dtype.kind == "O":
        return [value.tolist() for part in parts for value in part]
    if parts[0].ndim > 1:
        return [value for part in parts for value in part.tolist()]
    return parts[0] if len(parts) == 1 else np.concatenate(parts)


def _floats(name: str, values):
    import numpy as np
    try:
        return np.array([float(v) for v in values], dtype=float)
    except (TypeError, ValueError) as exc:
        raise InputError(f"column {name!r} is not numeric: {exc}") from exc


def feature_matrix(np, chunks: list[dict], features: list[str], n: int):
    """The features as one float64 matrix. Empties each chunk after its use, so that the table is not held twice."""
    x, first = np.empty((n, len(features))), 0
    for chunk in chunks:
        rows = len(chunk[features[0]])
        for start in range(0, rows, CHUNK_ROWS):
            stop = min(start + CHUNK_ROWS, rows)
            for j, name in enumerate(features):
                x[first + start:first + stop, j] = chunk[name][start:stop]
        first += rows
        chunk.clear()
    return x


def stored_column(state: dict, name: str):
    """A needed column as the file stores it, one value per event: a list of texts or an array of numbers, for ids, groups and
    class names."""
    values = state["columns"][name]
    rows = len(values) if hasattr(values, "__len__") else "no"
    if rows != state["n"]:
        raise InputError(f"column {name!r} has {rows} rows, the label column {state['n']}")
    return values


def numeric_column(state: dict, name: str):
    """A needed column as float64, NaN and infinity included; a value that is no number is refused."""
    values = stored_column(state, name)
    if getattr(values, "dtype", None) is not None and values.dtype.kind in "iufb":
        return values.astype(float)
    return _floats(name, values)


def class_labels(np, values, signal_label):
    """1 for signal, 0 for the rest: a label is signal when its text is that of signal_label, or of its value as a float."""
    signal = (str(signal_label), str(float(signal_label)))
    kind = getattr(getattr(values, "dtype", None), "kind", "")
    if kind and not (kind == "f" and (np.signbit(values) & (values == 0)).any()):  # -0.0 has another text than 0.0
        kinds, number = np.unique(values, return_inverse=True)
        return np.array([1.0 if str(v).strip() in signal else 0.0 for v in kinds.tolist()])[number]
    return np.array([1.0 if str(v).strip() in signal else 0.0 for v in (values.tolist() if kind else values)])


def mark_missing(np, cfg: dict, x) -> None:
    """Sentinels become NaN. A value is one only when it equals the declared number in double precision."""
    for j, f in enumerate(cfg["features"]):
        if f in cfg["missing_values"]:
            x[x[:, j] == float(cfg["missing_values"][f]), j] = np.nan


# ---------------------------------------------------------------- end of a run

@contextmanager
def removes_new_files(out_dir, patterns):
    """When the run ends without a result, the files of the patterns that it added are removed, and the folders that it made. Files
    of an earlier run stay (the run may have replaced them). A run that ends with a split report keeps it and its manifest."""
    out_dir = Path(out_dir)
    try:
        before = {p.name for p in out_dir.iterdir()} if out_dir.is_dir() else set()
        made = [folder for folder in (out_dir, *out_dir.parents) if not folder.exists()]
    except OSError as exc:
        raise InputError(f"cannot read the output folder {out_dir}: {exc}") from exc
    try:
        yield
    except BaseException as exc:
        if not (isinstance(exc, Stop) and "split_report" in exc.fields) and out_dir.is_dir():
            for pattern in patterns:
                for path in out_dir.glob(pattern):
                    if path.name not in before:
                        path.unlink(missing_ok=True)
            for folder in made:
                try:
                    folder.rmdir()
                except OSError:  # not empty, or not made by this run
                    break
        raise


# ---------------------------------------------------------------- stages

def read_configuration(args, modules) -> dict:
    """The state of a new run."""
    cfg, defaults_used = load_config(args.config, modules)
    return {"np": need("numpy"), "cfg": cfg, "defaults_used": defaults_used, "modules": modules, "warnings": [],
            "summary_additions": {}, "result_additions": {}}


def read_events(args, state: dict) -> None:
    np, cfg = state["np"], state["cfg"]
    reg, features, label = cfg["task"] == "regression", cfg["features"], cfg["label"]
    # the event-number columns are read as well, but bdt_folds.event_keys, a later step, names the one that is absent
    needed = [c for module in state["modules"] for c in module.needed_columns(cfg)]
    keys = cfg["event_number"] if isinstance(cfg["event_number"], list) else [cfg["event_number"]]
    others = [c for module in state["modules"] if module.__name__ != __name__ for c in module.needed_columns(cfg) if c != cfg.get("mass_column")]
    stored = list(dict.fromkeys([*keys, *others, *(cfg[c] for c in ("id", "mass_column") if cfg.get(c)), *([] if reg else [label])]))
    numeric = [c for c in dict.fromkeys([*features, cfg["weight"], *([label] if reg else [])]) if c not in stored]
    header, chunks, with_nulls = read_columns(Path(args.data), cfg, stored, numeric, others)
    if absent := [c for c in needed if c not in header]:
        raise InputError(f"columns {absent} are not in the data")
    kept = [*stored, *(c for c in numeric if c in (label, cfg["weight"]))]
    columns = {c: with_nulls[c] if c in with_nulls else whole_column(np, chunks, c) for c in kept if c in header}
    n = len(columns[label])
    if n < 2 * cfg["folds"]:
        raise InputError(f"{n} rows are too few for {cfg['folds']} folds")
    ids = columns[cfg["id"]] if cfg.get("id") else range(n)
    ids = [str(v).strip() for v in (ids.tolist() if hasattr(ids, "tolist") else ids)]
    if len(set(ids)) != n:
        raise InputError("row ids must be unique")
    state.update(columns=columns, n=n, ids=ids, regression=reg)
    for name in set(features) & set(stored):  # a feature that is also a key, an id or a class
        values, first = numeric_column(state, name), 0
        for chunk in chunks:
            chunk[name] = values[first:first + len(chunk[name])]
            first += len(chunk[name])
    x = feature_matrix(np, chunks, features, n)
    w = numeric_column(state, cfg["weight"])
    try:
        y = numeric_column(state, label) if reg else class_labels(np, columns[label], cfg["signal_label"])
    except (TypeError, ValueError) as exc:
        raise InputError(f"a feature, weight or label value is not numeric: {exc}") from exc
    mass = numeric_column(state, cfg["mass_column"]) if cfg.get("mass_column") else None
    mark_missing(np, cfg, x)
    if not np.all(np.isfinite(w)):
        raise InputError("non-finite event weight")
    if reg and not np.all(np.isfinite(y)):
        raise InputError("non-finite regression target")
    if not reg and (y.sum() == 0 or y.sum() == n):
        raise InputError("both classes (signal_label and the rest) must be present")
    state.update(x=x, y=y, w=w, mass=mass)

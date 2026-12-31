"""Data side of the trainer: events, splits, training weights, preprocessing and training domain (NumPy only).

  read_events, make_synthetic   events as one dictionary: ids, x, y, w, features, labels, units, manifest, ...
                                (every format of table_reader.py; particles of set models; a class or a target)
  stored_particles              particle columns of a table as particles [N, P, F] and mask [N, P]
  run_split_check               check_split_integrity.py --strict on the manifest
  assign_splits                 row indices of train, val and test, matched by id
  training_weights              training weights from the signed evaluation weights, with a record
  draw_background_parameters    parameter columns of background events, drawn from the signal of the same split
  fit_missing_values, fit_standardization, apply_preprocessing   the preprocessing steps stored in the checkpoint
  preprocessing_warnings        what is wrong with the steps of a checkpoint of an earlier release
  is_sentinel                   where a value stands for "no value" (table_reader.py); training, filling and inference share the rule
  fill_missing                  the values that the domain check sees: sentinels replaced by their fill value
  first_particles, fit_particle_standardization, apply_particle_preprocessing, summary_features   for set models
  domain_record                 the training domain stored in the checkpoint
  domain_warnings               what the verdicts of a stored training domain do not see
No function takes a command-line namespace, and none needs PyTorch. Bad input raises InputError (exit 2 in a script).
"""
from __future__ import annotations

import contextlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))  # check_surrogate_domain.DomainModel: one domain method (PML-WP0.7)
from hep_metrics import cell_resample  # noqa: E402
from table_reader import TableError, is_sentinel, iter_table, read_table, table_columns, varying  # noqa: E402

CHECK_SCRIPT = HERE.parent / "scripts" / "check_split_integrity.py"
SPLITS = ("train", "val", "test")


class InputError(Exception):
    """Bad input data or arguments: exit 2 with a one-line message."""


_ZERO_FRACTION = re.compile(r"^([+-]?\d+)\.0*$")


def canonical_key(value, case_sensitive=False):
    """ID comparison form shared with scripts/check_split_integrity.py and make_grouped_splits.py (copy; a test pins
    the two copies together): stripped, a zero fraction dropped (1, 1.0, "1" are one key), case-folded unless
    case_sensitive; booleans, lists and objects raise ValueError."""
    if isinstance(value, bool) or isinstance(value, (list, dict, tuple, set)):
        raise ValueError(f"{value!r} is not a valid ID or group value (booleans, lists and objects are refused)")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return str(int(value))
        return repr(value)
    text = str(value).strip()
    match = _ZERO_FRACTION.match(text)
    if match:
        text = match.group(1)  # only the zero fraction goes: "007.0" is "007" and "+5.0" is "+5", as written
    return text if case_sensitive else text.casefold()


def make_synthetic(output_dir: Path, *, sizes=(8000, 2000, 2000), n_features=32, n_classes=2, group_size=8,
                   negative_fraction=0.0, seed=42) -> dict:
    """Grouped synthetic events: each group shares a latent offset, and whole groups go to one split. sizes: events of
    train, val and test. Writes split_manifest.json into output_dir; returns the same dictionary as read_events."""
    rng = np.random.default_rng(seed)
    if n_classes < 2 or min(sizes) <= 0 or group_size <= 0:
        raise InputError("need --num-classes >= 2, positive split sizes and a positive --synthetic-group-size")
    n = sum(sizes)
    n_groups = math.ceil(n / group_size)
    group = np.repeat(np.arange(n_groups), group_size)[:n]
    y = rng.integers(0, n_classes, n)
    class_means = rng.normal(0.0, 0.6, (n_classes, n_features))
    group_offset = rng.normal(0.0, 0.5, (n_groups, n_features))
    x = class_means[y] + group_offset[group] + rng.normal(size=(n, n_features))
    w = np.abs(rng.normal(1.0, 0.2, n))
    w[rng.random(n) < negative_fraction] *= -1.0
    ids = [f"evt{i:06d}" for i in range(n)]
    group_names = [f"grp{g:05d}" for g in group]

    # assign whole groups, in random order, until each split reaches its requested size
    manifest = {"_comment": "Synthetic grouped split written by train_classifier.py", "train": [], "val": [], "test": []}
    bounds = np.cumsum(sizes)
    filled = 0
    members = {g: np.flatnonzero(group == g) for g in range(n_groups)}
    for g in rng.permutation(n_groups):
        split = SPLITS[min(int(np.searchsorted(bounds, filled, side="right")), 2)]
        manifest[split].extend(ids[i] for i in members[g])
        filled += members[g].size
    manifest["groups"] = dict(zip(ids, group_names))
    path = output_dir / "split_manifest.json"
    path.write_text(json.dumps(manifest, indent=1))

    return {"ids": ids, "x": x, "y": y, "w": w, "features": [f"x{i:02d}" for i in range(n_features)],
            "labels": ["background", "signal"] if n_classes == 2 else [f"class_{i}" for i in range(n_classes)],
            "units": {f"x{i:02d}": "a.u." for i in range(n_features)}, "weight_source": "synthetic",
            "grouping_key": "synthetic_group", "manifest": path}


def _class_indices(path, values: list, label_names) -> np.ndarray:
    """Class indices from the stored labels: names of label_names, or whole numbers."""
    if label_names and not all(re.fullmatch(r"-?\d+(\.0*)?", str(v)) for v in values):
        unknown = sorted({str(v) for v in values} - set(label_names))
        if unknown:
            raise InputError(f"{path}: label(s) {unknown[:5]} are not among the label names {label_names}")
        return np.array([label_names.index(str(v)) for v in values])
    try:
        numbers = np.array([float(v) for v in values])
    except ValueError as exc:
        raise InputError(f"{path}: {exc}") from exc
    if not np.all(np.isfinite(numbers)) or np.any(numbers != np.floor(numbers)):
        raise InputError(f"{path}: labels must be whole numbers or the names given with the label names")
    return numbers.astype(int)


def _padded(path, name: str, lists: np.ndarray, lengths: np.ndarray) -> np.ndarray:
    """A list column (one array per row) as [N, P], zero behind the last entry."""
    out = np.zeros((len(lists), max(int(lengths.max(initial=0)), 1)))
    if lengths.sum():
        try:
            out[np.arange(out.shape[1]) < lengths[:, None]] = np.concatenate([np.asarray(v, dtype=np.float64) for v in lists])
        except (TypeError, ValueError) as exc:
            raise InputError(f"{path}: particle column {name!r}: {exc}") from exc
    return out


def stored_particles(table: dict, particle_features: list[str], mask_column: str | None = None,
                     path="table") -> tuple[np.ndarray, np.ndarray]:
    """(particles [N, P, F], boolean mask [N, P]) from the columns of a table as table_reader gives them.

    A column is an array [N, P], or a list column: an object array with one array per row, where every entry is a real
    particle and all columns have the same length in a row. mask_column names an array [N, P] of 0/1 or booleans, True for
    a real particle; without it every entry of an array [N, P] is a real particle. Read the mask with as_stored."""
    columns = [table[name] for name in particle_features]
    as_lists = [c.dtype == object for c in columns]
    if any(as_lists):
        if not all(as_lists) or mask_column:
            raise InputError(f"{path}: list columns of particles need no mask and cannot be mixed with arrays")
        if any(value is None for c in columns for value in c):
            raise InputError(f"{path}: a particle column has a row without a list; write an empty list")
        counts = [np.array([len(v) for v in c], dtype=int) for c in columns]
        if any((n != counts[0]).any() for n in counts):
            raise InputError(f"{path}: the particle columns {particle_features} differ in length within a row")
        mask = np.arange(max(int(counts[0].max(initial=0)), 1)) < counts[0][:, None]
        return np.stack([_padded(path, f, c, counts[0]) for f, c in zip(particle_features, columns)], axis=2), mask
    shapes = {c.shape for c in columns}
    if len(shapes) != 1 or columns[0].ndim != 2:
        raise InputError(f"{path}: the particle columns {particle_features} need one common shape [rows, particles], not "
                         f"{sorted(shapes)}")
    mask = _boolean_mask(table[mask_column]) if mask_column else np.ones(columns[0].shape, dtype=bool)
    if mask.shape != columns[0].shape:
        raise InputError(f"{path}: mask {mask_column!r} has the shape {mask.shape}, the particles {columns[0].shape}")
    return np.stack(columns, axis=2).astype(np.float64), mask


def unused_masks(path, header: list[str], used, tree=None) -> list[str]:
    """Columns that look like a particle mask nobody named: "mask" in the name and several values of 0 or 1 per row (looked at in
    the first rows). A model that ignores such a column takes padding for real particles."""
    def holds_flags(name):
        try:
            column = next(iter_table(path, [name], as_stored=[name], chunk_rows=1000, tree=tree))[name]
        except TableError:  # of a kind that no particle column has either
            return False
        if column.dtype == object:  # a list column, one array per row
            cells = [np.asarray(cell) for cell in column if isinstance(cell, (list, tuple, np.ndarray))]
            column = np.concatenate(cells) if cells and all(c.ndim == 1 for c in cells) else np.empty(0, dtype=object)
        elif column.ndim != 2:
            return False
        return column.size > 0 and column.dtype.kind in "biuf" and bool(np.isin(column, (0, 1)).all())
    return [c for c in header if "mask" in c.lower() and c not in used and holds_flags(c)]


def _numbers_per_event(path, table: dict, names: list[str]) -> np.ndarray:
    wrong = [name for name in names if table[name].ndim != 1 or table[name].dtype == object]
    if wrong:
        raise InputError(f"{path}: column(s) {wrong} hold several values per row; name them as particle features")
    return np.stack([table[name] for name in names], axis=1) if names else np.zeros((len(next(iter(table.values()))), 0))


def read_events(path, manifest, *, id_column="id", label_column="label", weight_column=None, features=None,
                label_names=None, units_file=None, grouping_key=None, task="classification", particle_features=None,
                mask_column=None, protected_column=None, parameter_columns=None, tree=None) -> dict:
    """Read a table (CSV, .npz, and what else table_reader.py knows): ids, features (float64), integer labels, signed
    weights (1.0 without a weight column).

    features and label_names are lists (default: every other column; background and signal, or class_<i>). Returns
    {"ids", "x" [N, F], "y" [N], "w" [N], "features", "labels", "units", "weight_source", "grouping_key", "manifest",
    "task"}. task "regression": label_column is the numeric target, "y" is float64 and "labels" holds its name.
    particle_features: particle columns of a set model (stored_particles), with "particles" and "mask" in the result,
    "particles_stored_as" (lists or arrays) and "unused_masks", the columns that look like a mask when none is named;
    features are then the event features, none by default. protected_column: read into "protected", not a feature unless
    features names it. parameter_columns: features whose value may be anything finite or not in background events, because
    draw_background_parameters replaces it. tree: the tree of a ROOT file.
    """
    regression = task == "regression"
    parameters, particle_names = list(parameter_columns or []), list(particle_features or [])
    try:
        header = table_columns(path, tree=tree)
        for col in filter(None, (id_column, label_column, weight_column, protected_column, mask_column)):
            if col not in header:
                raise InputError(f"{path}: column {col!r} not found")
        reserved = {id_column, label_column, weight_column, protected_column, mask_column}
        if features is None and not particle_names:
            features = [c for c in header if c not in reserved]
        features = list(features or [])
        features += [c for c in parameters if c not in features]
        missing = [f for f in features + particle_names if f not in header]
        if missing or not features + particle_names:
            raise InputError(f"{path}: feature columns missing: {missing or 'none selected'}")
        repeated = sorted({f for f in features + particle_names if (features + particle_names).count(f) > 1})
        leaked = sorted({id_column, label_column} & set(features + particle_names))
        if repeated or leaked:
            raise InputError(f"{path}: {'repeated features' if repeated else 'the id or label is among the features'}: "
                             f"{repeated or leaked}")
        stored = [c for c in (id_column, None if regression else label_column, mask_column) if c]
        wanted = [id_column, label_column, *filter(None, (weight_column, protected_column, mask_column)), *features,
                  *particle_names]
        table = read_table(path, wanted, as_stored=stored, tree=tree)
    except TableError as exc:
        raise InputError(str(exc)) from exc
    ids = table[id_column].tolist()
    if not ids:
        raise InputError(f"{path}: no rows")
    try:
        distinct = len({canonical_key(value) for value in ids})
    except ValueError as exc:
        raise InputError(f"{path}: column {id_column!r}: {exc}") from None
    if distinct != len(ids):
        raise InputError(f"{path}: duplicate ids in column {id_column!r} (after stripping whitespace, "
                         "folding case and writing 1.0 as 1, as the split tools compare them)")
    x = _numbers_per_event(path, table, features)
    w = _numbers_per_event(path, table, [weight_column])[:, 0] if weight_column else np.ones(len(ids))
    if regression:
        y, labels = _numbers_per_event(path, table, [label_column])[:, 0], [label_column]
        if not np.all(np.isfinite(y)):
            raise InputError(f"{path}: non-finite value of the target {label_column!r}")
    else:
        y = _class_indices(path, table[label_column].tolist(), label_names)
        n_classes = len(label_names) if label_names else int(y.max()) + 1
        if y.min() < 0 or y.max() >= n_classes or n_classes < 2:
            raise InputError(f"{path}: labels must be class indices 0..{n_classes - 1}, with at least two classes")
        labels = label_names or (["background", "signal"] if n_classes == 2 else [f"class_{i}" for i in range(n_classes)])
    checked = np.isfinite(x)
    checked[np.ix_(y == 0, [f in parameters for f in features])] = True
    if not np.all(checked) or not np.all(np.isfinite(w)):
        raise InputError(f"{path}: non-finite feature or weight values")
    units = {}
    if units_file:
        with open(units_file, encoding="utf-8") as handle:
            units = json.load(handle)
    events = {"ids": ids, "x": x, "y": y, "w": w, "features": features, "labels": labels, "task": task,
              "units": {f: str(units.get(f, "unspecified")) for f in features + particle_names},
              "weight_source": f"column:{weight_column}" if weight_column else "none (unit weights)",
              "grouping_key": grouping_key or "manifest groups", "manifest": Path(manifest) if manifest else None}
    if protected_column:
        events["protected"] = _numbers_per_event(path, table, [protected_column])[:, 0]
        if not np.all(np.isfinite(events["protected"])):
            raise InputError(f"{path}: non-finite value of the protected column {protected_column!r}")
    if particle_names:
        events["particles"], events["mask"] = stored_particles(table, particle_names, mask_column, path)
        events["particles_stored_as"] = "lists" if table[particle_names[0]].dtype == object else "arrays"
        events["unused_masks"] = [] if mask_column else unused_masks(path, header, wanted, tree)
        _particle_arrays(events["particles"], events["mask"], particle_names)  # refuses non-finite particles
    return events


def run_split_check(manifest: Path, output_dir: Path) -> dict:
    """Run check_split_integrity.py --strict on the manifest; a non-zero exit (failed or incomplete) is a fail."""
    report = output_dir / "split_check.json"
    if not CHECK_SCRIPT.is_file():
        return {"tool": "check_split_integrity.py", "result": "not-run", "report": None,
                "detail": f"{CHECK_SCRIPT} not found"}
    proc = subprocess.run([sys.executable, str(CHECK_SCRIPT), str(manifest), "--json", "--strict"],
                          capture_output=True, text=True, timeout=600)
    report.write_text(proc.stdout or proc.stderr)
    detail = proc.stderr.strip()
    with contextlib.suppress(json.JSONDecodeError):
        parsed = json.loads(proc.stdout)
        detail = f"status {parsed.get('status')}, failure {parsed.get('failure_kind')}"
    return {"tool": "check_split_integrity.py", "result": "pass" if proc.returncode == 0 else "fail",
            "report": str(report.resolve()), "detail": detail}


def assign_splits(events: dict) -> dict:
    """Index arrays for train/val/test from the manifest (rows matched by id), "unassigned" (events in no split) and
    "groups" (canonical id -> group). events: the dictionary of read_events or make_synthetic."""
    with open(events["manifest"], encoding="utf-8") as handle:
        manifest = json.load(handle)
    position = {canonical_key(value): i for i, value in enumerate(events["ids"])}
    out = {}
    for split in SPLITS:
        if split not in manifest:
            raise InputError(f"{events['manifest']}: split {split!r} missing (need train, val and test)")
        try:
            keys = [canonical_key(value) for value in manifest[split]]
        except ValueError as exc:
            raise InputError(f"{events['manifest']}: {split}: {exc}") from None
        unknown = [value for value in keys if value not in position]
        if unknown:
            raise InputError(f"{events['manifest']}: {len(unknown)} {split} id(s) not in the data, e.g. {unknown[:3]}")
        out[split] = np.array([position[value] for value in keys], dtype=int)
        if out[split].size == 0:
            raise InputError(f"{events['manifest']}: split {split!r} is empty")
    n_classes = len(events["labels"]) if events.get("task") != "regression" else 0  # a target has no classes
    for split in SPLITS:
        present = set(np.unique(events["y"][out[split]]).tolist())
        missing = [events["labels"][c] for c in range(n_classes) if c not in present]
        if missing:
            raise InputError(f"{events['manifest']}: split {split!r} has no events of class(es) {missing}; it cannot "
                             "be trained or evaluated (build the split with make_grouped_splits.py --label-column)")
    out["unassigned"] = len(events["ids"]) - sum(out[s].size for s in SPLITS)
    groups = manifest.get("groups") if isinstance(manifest.get("groups"), dict) else {}
    try:
        out["groups"] = {canonical_key(k): v for k, v in groups.items()}
    except ValueError as exc:
        raise InputError(f"{events['manifest']}: groups: {exc}") from None
    return out


TREATMENT = {"signed": "signed", "abs": "abs", "resample": "resampled"}  # CLI choice -> ml-artifact vocabulary


def training_weights(y: np.ndarray, w: np.ndarray, n_classes: int, *, negative_weights="signed", class_balancing="none",
                     x=None, resample_max_cell=200) -> tuple[np.ndarray, np.ndarray, dict]:
    """Training weights from the signed evaluation weights; returns (keep mask, weights, record). x: the features, whose
    spread sets the distance of the cells for negative_weights="resample"."""
    keep = np.ones(w.size, bool)
    wt = w.copy()
    extra: dict = {}
    if negative_weights == "abs" and (wt < 0).any():
        wt = np.abs(wt)
        extra["warning"] = ("trained on |w|: the learned density ratio is biased where negative weights cluster; "
                            "compare with signed or resampled training before relying on it")
        print(f"WARNING: {extra['warning']}", file=sys.stderr)
    elif negative_weights == "resample" and (wt < 0).any():
        reports = {}
        scale = np.maximum(x.std(axis=0), 1e-12) if x is not None else None
        for c in range(n_classes):
            sel = np.flatnonzero(y == c)
            if sel.size and (wt[sel] < 0).any():
                wt[sel], reports[str(c)] = cell_resample(x[sel], wt[sel], scale, resample_max_cell)
        extra["resampling"] = reports
        left = wt < 0
        if left.any():
            extra["warning"] = (f"{int(left.sum())} event(s) still have a negative weight after the resampling, "
                                f"{np.abs(wt[left]).sum() / np.abs(wt).sum():.2%} of the summed |w|; the training keeps them "
                                "with their sign")
            print(f"WARNING: {extra['warning']}", file=sys.stderr)
    if class_balancing == "equal-sum":
        target = wt[keep].sum() / n_classes
        for c in range(n_classes):
            sel = keep & (y == c)
            total = wt[sel].sum()
            if total <= 0:
                raise InputError(f"class {c} has non-positive training weight sum; cannot balance")
            wt[sel] *= target / total
    record = {"negative_weight_treatment": TREATMENT[negative_weights], "class_balancing": class_balancing,
              "n_events": int(keep.sum()),
              "sum_w_per_class": [float(wt[keep & (y == c)].sum()) for c in range(n_classes)],
              "n_negative": int((wt[keep] < 0).sum()), **extra}
    return keep, wt, record


def draw_background_parameters(x: np.ndarray, y: np.ndarray, w: np.ndarray, columns: list[int], seed) -> np.ndarray:
    """A copy of the features x of one split whose background events (y == 0) have parameter values of the signal events.

    Whole parameter points are drawn, with a probability proportional to the net signal weight at the point, so that the
    weighted distribution of the parameters is the same for signal and background on average: the parameters alone then say
    nothing about the class. w: the weights that the split is used with. seed: any seed of numpy.random.default_rng."""
    signal = y == 1
    points, at = np.unique(x[signal][:, columns], axis=0, return_inverse=True)
    net = np.bincount(at.ravel(), weights=w[signal], minlength=len(points))
    if not len(points) or np.any(net < 0) or not net.sum() > 0:
        raise InputError("parameter values for background need signal events with a net weight >= 0 at every parameter "
                         "point; use --negative-weights abs, or coarser parameter values")
    drawn = np.random.default_rng(seed).choice(len(points), size=int((~signal).sum()), p=net / net.sum())
    out = x.copy()
    out[np.ix_(~signal, columns)] = points[drawn]
    return out


def fit_missing_values(x_train: np.ndarray, sentinels: dict, features: list[str]) -> dict:
    """The preprocessing step "missing-values" from the training split only. sentinels: feature -> list of numbers that
    stand for "no value". They become the mean of the other training values (unweighted), and an indicator column says
    where. Every feature named needs a sentinel in the training split: otherwise its indicator would never be trained."""
    fill, rate = {}, {}
    names = [f for f in features if f in sentinels]
    if len(names) != len(sentinels):
        raise InputError(f"missing values declared for unknown feature(s) {sorted(set(sentinels) - set(features))}")
    for name in names:
        values = x_train[:, features.index(name)]
        absent = is_sentinel(values, sentinels[name])
        if absent.all() or not absent.any():
            raise InputError(f"feature {name!r}: {'every' if absent.all() else 'no'} training value is one of the declared "
                             f"missing values {sentinels[name]}")
        fill[name], rate[name] = float(values[~absent].mean()), float(absent.mean())
    indicators = [f"{name}_missing" for name in names]
    if set(indicators) & set(features):
        raise InputError(f"the indicator names {indicators} are taken by features")
    return {"step": "missing-values", "features": {f: [float(v) for v in sentinels[f]] for f in names}, "fill": fill,
            "indicators": indicators, "training_missing_rate": rate}


def _filled(x: np.ndarray, step: dict, features: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """x with the fill values, and the indicator columns."""
    x = np.array(x, dtype=np.float64)
    indicators = np.zeros((len(x), len(step["features"])))
    for k, (name, sentinels) in enumerate(step["features"].items()):
        if name not in features:
            raise InputError(f"the step missing-values names {name!r}, which is no feature")
        column = features.index(name)
        absent = is_sentinel(x[:, column], sentinels)
        x[absent, column] = step["fill"][name]
        indicators[:, k] = absent
    return x, indicators


def fill_missing(x: np.ndarray, steps: list[dict], features: list[str]) -> np.ndarray:
    """The event-level values that the domain check sees: sentinels replaced by their fill value, no indicator columns, not
    standardized. Without a step "missing-values" x itself."""
    for step in steps:
        if step["step"] == "missing-values":
            return _filled(x, step, features)[0]
    return x


def fit_standardization(x_train: np.ndarray, features: list[str]) -> dict:
    """The preprocessing step "standardize" from the training split only."""
    mean = x_train.mean(axis=0)
    std = x_train.std(axis=0)
    # the rounding of std grows with the rows and passes 1e-12 of the value from about 100,000 on, so the limit alone does not find a constant
    constant = [features[j] for j in np.flatnonzero(~varying(x_train) | (std <= 1e-12 * np.maximum(np.abs(mean), 1.0)))]
    if constant:  # standardizing by a floor of 1e-12 would amplify any deviation by 1e12 at inference
        raise InputError(f"feature(s) {constant} are constant on the training split; drop them or fix the input")
    return {"step": "standardize", "features": features, "mean": mean.tolist(), "std": std.tolist()}


def preprocessing_warnings(steps: list[dict], ranges: dict | None = None) -> list[str]:
    """Features that were constant in the training of a stored model and have a rounding error for their standard deviation (up to 0.101.0,
    with about 100,000 rows or more) or a floor of 1e-12 (before 0.10.0). A new event with another value is then 1e9 or more standard deviations away. ranges: the smallest and
    the largest training value of the features where they are known; for the others a std below 1e-9 of the mean, other than exactly 1, gives the warning."""
    out = []
    for step in steps:
        if step["step"] not in ("standardize", "standardize-particles"):
            continue
        known = (ranges or {}) if step["step"] == "standardize" else {}
        repair = ("a rounding error or a floor (before 0.10.0) of an earlier release, and a new event with another value gets a meaningless score. Remove the feature and train again; "
                  "another standard deviation alone does not repair the model")
        sure, maybe = [], []
        for f, m, s in zip(step["features"], step["mean"], step["std"]):
            if f in known:
                small = s <= 1e-9 * max(abs(m), 1.0) and s != 1  # another tool may have stored a usable std
                sure += [repr(f)] if small and not varying(np.array(known[f], dtype=float)) else []
            elif s <= 1e-9 * abs(m) and s != 1:
                maybe.append(repr(f))
        if sure:
            out.append(f"{', '.join(sure)}: constant in the training of this model, and the stored standard deviation is {repair}")
        if maybe:
            out.append(f"{', '.join(maybe)}: the stored standard deviation is below 1e-9 of the mean. If the feature was constant in the training, it is {repair}. "
                       "If it varied, subtract an offset from its values before the training")
    return out


def apply_preprocessing(x: np.ndarray, steps: list[dict], features: list[str]) -> np.ndarray:
    """The event-level model inputs from the features, with the steps of a checkpoint in their order. The indicator columns
    of missing values follow the features and are not standardized."""
    indicators = None
    for step in steps:
        if step["step"] == "standardize-particles":
            continue  # apply_particle_preprocessing
        if step["step"] == "missing-values" and indicators is None:
            x, indicators = _filled(x, step, features)
            continue
        if step["step"] != "standardize" or step["features"] != features:
            raise InputError(f"unsupported preprocessing step {step['step']!r}")
        x = (x - np.asarray(step["mean"])) / np.asarray(step["std"])
    return x if indicators is None else np.concatenate([x, indicators], axis=1)


# ---------------------------------------------------------------- sets of particles

def _boolean_mask(mask) -> np.ndarray:
    """A stored mask as booleans: booleans or the integers 0 and 1, True (1) for a real particle; anything else is refused."""
    mask = np.asarray(mask)
    if mask.dtype.kind in "iu" and np.isin(mask, (0, 1)).all():
        return mask.astype(bool)
    if mask.dtype != bool:
        raise InputError(f"a particle mask holds booleans or the integers 0 and 1, not other values or the type {mask.dtype}")
    return mask


def _particle_arrays(particles, mask, particle_features) -> tuple[np.ndarray, np.ndarray]:
    particles, mask = np.asarray(particles, dtype=np.float64), _boolean_mask(mask)
    if particles.shape != (*mask.shape, len(particle_features)) or mask.ndim != 2:
        raise InputError("need particles [N, P, F] with one column per particle feature and a mask [N, P]")
    if not np.all(np.isfinite(particles[mask])):
        raise InputError("non-finite feature of a real particle")
    return particles, mask


def first_particles(particles, mask, max_particles: int) -> tuple[np.ndarray, np.ndarray]:
    """Particles and mask cut to the first max_particles real particles of each row, which move to the front in their stored
    order; the rest is zero. mask: True for a real particle."""
    particles, mask = np.asarray(particles, dtype=np.float64), _boolean_mask(mask)
    if max_particles < 1:
        raise InputError("max_particles must be at least 1")
    order = np.argsort(~mask, axis=1, kind="stable")[:, :max_particles]
    kept = np.take_along_axis(mask, order, axis=1)
    cut = np.take_along_axis(particles, order[:, :, None], axis=1)
    return np.where(kept[:, :, None], cut, 0.0), kept


def fit_particle_standardization(particles, mask, particle_features: list[str]) -> dict:
    """The preprocessing step "standardize-particles": mean and standard deviation over all real particles of the training
    split, unweighted, after the cut to max_particles."""
    particles, mask = _particle_arrays(particles, mask, particle_features)
    if not mask.any():
        raise InputError("no real particle in the training split")
    return {**fit_standardization(particles[mask], particle_features), "step": "standardize-particles"}


def apply_particle_preprocessing(particles, mask, steps: list[dict], particle_features: list[str]) -> np.ndarray:
    """The particle input of the model [N, P, F]: the step "standardize-particles", if there is one, then zeros in the
    padding. The other steps belong to apply_preprocessing."""
    particles, mask = _particle_arrays(particles, mask, particle_features)
    for step in steps:
        if step["step"] == "standardize-particles":
            if step["features"] != particle_features:
                raise InputError("the step standardize-particles was made for other particle features")
            particles = (particles - np.asarray(step["mean"])) / np.asarray(step["std"])
    return np.where(mask[:, :, None], particles, 0.0)


def summary_features(names: list[str], particles, mask, particle_features: list[str], event_values=None,
                     event_features: list[str] | None = None) -> np.ndarray:
    """The columns [N, len(names)] of the domain check of a set model, from the stored particles: before preprocessing and
    before the cut to max_particles. event_values: the event features after fill_missing. Defined names; F is a particle feature:

      multiplicity    number of real particles
      sum:F, max:F    sum and largest value of F over the real particles; 0 for a row without particles
      <event feature> its value (event_values: [N, number of event features])
    """
    particles, mask = _particle_arrays(particles, mask, particle_features)
    event_features = event_features or []
    empty = ~mask.any(axis=1)
    columns = []
    for name in names:
        kind, _, feature = name.partition(":")
        if name in event_features:
            columns.append(np.asarray(event_values, dtype=np.float64)[:, event_features.index(name)])
        elif name == "multiplicity":
            columns.append(mask.sum(axis=1).astype(np.float64))
        elif kind in ("sum", "max") and feature in particle_features:
            values = particles[:, :, particle_features.index(feature)]
            columns.append(np.where(mask, values, 0.0).sum(axis=1) if kind == "sum" else
                           np.where(empty, 0.0, np.where(mask, values, -np.inf).max(axis=1, initial=-np.inf)))
        else:
            raise InputError(f"undefined summary feature {name!r}")
    return np.stack(columns, axis=1) if columns else np.zeros((len(mask), 0))


DOMAIN_MAX_POINTS = 5000  # training points kept for the k-NN part of the domain model (seeded subsample beyond)


def domain_record(x_train: np.ndarray, groups_train, quantile: float, seed: int) -> dict:
    """The training domain as scripts/check_surrogate_domain.py's DomainModel, fitted on the training split only: the
    thresholds are calibrated on held-out training rows (split by the manifest's groups when every row has one) that
    the mean, covariance and neighbours were not fit on. The per-feature range is kept as a diagnostic."""
    from check_surrogate_domain import DomainModel

    idx = np.arange(len(x_train))
    if len(idx) > DOMAIN_MAX_POINTS:
        idx = np.sort(np.random.default_rng(seed).choice(idx, DOMAIN_MAX_POINTS, replace=False))
    groups = None
    if groups_train is not None and all(g is not None for g in groups_train):
        groups = [groups_train[i] for i in idx]
    record = {"min": x_train.min(axis=0).tolist(), "max": x_train.max(axis=0).tolist(), "fit_on": "train",
              "quantile": quantile}
    try:
        model = DomainModel.fit(x_train[idx], quantile=quantile, seed=seed, groups=groups)
    except ValueError as exc:  # too few training rows or groups to hold some out: only the range can be checked, and is said so
        print(f"WARNING: training-domain model not fitted ({exc}); inference checks the per-feature range only",
              file=sys.stderr)
        return {**record, "method": "box-only (too few training rows or groups to calibrate a domain model)", "model": None,
                "range_role": "the only check"}
    return {**record, "method": DomainModel.METHOD, "model": model.to_dict(),
            "range_role": "diagnostic (a value outside the training range alone does not flag a row)"}


def domain_warnings(record: dict, names: list[str]) -> list[str]:
    """What a reader of the domain flags must know about a training domain from domain_record or from an earlier trainer: relations between
    features, a record that holds the ranges only, and the features to which a record of an earlier version is nearly blind. names: the columns of the domain check."""
    if record.get("model") is not None:
        from check_surrogate_domain import DomainModel
        return DomainModel.from_dict(record["model"]).warnings(names)
    if "model" in record:
        return [f"the training domain is only the range of each feature: {record.get('method', 'no domain model')}. An event inside all ranges is not "
                "flagged, also when it breaks a relation of the features or lies in a gap of the training"]
    if record.get("cov") is None:
        return []
    cov = np.atleast_2d(np.asarray(record["cov"], dtype=float))  # its reader inverts it with pinv, which leaves out what is below 1e-15 of the largest
    values, axes = np.linalg.eigh((cov + cov.T) / 2)
    left_out, spread = values <= 1e-15 * values.max(), np.sqrt(np.diag(cov))
    weight = np.sqrt((axes[:, ~left_out] ** 2 / values[~left_out]).sum(axis=1))  # Mahalanobis distance per unit of a change of one feature
    varies = varying(np.array([record["min"], record["max"]], dtype=float)) if "min" in record and "max" in record else True
    in_part = varies & (np.linalg.norm(axes[:, left_out], axis=1) > 1e-4) & (spread > 1e-12 * np.abs(record.get("mean", 0.0)))  # a constant has the rounding of its mean
    blind = in_part & (weight * spread < 0.1)  # with every axis it is at least 1: a change by one spread is a distance of one or more
    related, out = in_part & ~blind, []
    if blind.any():
        out.append("the training domain was stored by an earlier version, which left out directions by their variance in the units of the table: apart from "
                   f"the range of each feature it is nearly blind to {', '.join(repr(names[j]) for j in np.flatnonzero(blind))}. Train again to repair it")
    if related.any():
        out.append("the training domain was stored by an earlier version, which does not compare an event with the linear relation(s) that the training "
                   f"obeys among {', '.join(repr(names[j]) for j in np.flatnonzero(related))}. Train again to repair it")
    return out

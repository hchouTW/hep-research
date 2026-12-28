"""Data side of the classifier trainer: events, splits, training weights, preprocessing and training domain (NumPy only).

  read_events, make_synthetic   events as one dictionary: ids, x, y, w, features, labels, units, manifest, ...
  run_split_check               check_split_integrity.py --strict on the manifest
  assign_splits                 row indices of train, val and test, matched by id
  training_weights              training weights from the signed evaluation weights, with a record
  fit_standardization, apply_preprocessing   the preprocessing steps stored in the checkpoint
  domain_record                 the training domain stored in the checkpoint
No function takes a command-line namespace, and none needs PyTorch. Bad input raises InputError (exit 2 in a script).
"""
from __future__ import annotations

import contextlib
import csv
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


def read_events(path, manifest, *, id_column="id", label_column="label", weight_column=None, features=None,
                label_names=None, units_file=None, grouping_key=None) -> dict:
    """Read the CSV: ids, features (float64), integer labels, signed weights (1.0 without a weight column).

    features and label_names are lists (default: every other column; background and signal, or class_<i>). Returns
    {"ids", "x" [N, F], "y" [N], "w" [N], "features", "labels", "units", "weight_source", "grouping_key", "manifest"}.
    """
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        rows = list(reader)
    if not rows:
        raise InputError(f"{path}: no rows")
    for col in filter(None, (id_column, label_column, weight_column)):
        if col not in header:
            raise InputError(f"{path}: column {col!r} not found")
    reserved = {id_column, label_column, weight_column}
    features = list(features) if features else [c for c in header if c not in reserved]
    missing = [f for f in features if f not in header]
    if missing or not features:
        raise InputError(f"{path}: feature columns missing: {missing or 'none selected'}")
    ids = [row[id_column] for row in rows]
    if len({canonical_key(value) for value in ids}) != len(ids):
        raise InputError(f"{path}: duplicate ids in column {id_column!r} (after stripping whitespace, "
                         "folding case and writing 1.0 as 1, as the split tools compare them)")
    try:
        x = np.array([[float(row[f]) for f in features] for row in rows])
        raw_labels = [row[label_column] for row in rows]
        if label_names and not all(v.lstrip("-").isdigit() for v in raw_labels):
            y = np.array([label_names.index(v) for v in raw_labels])
        else:
            y = np.array([int(float(v)) for v in raw_labels])
        w = np.array([float(row[weight_column]) for row in rows]) if weight_column else np.ones(len(rows))
    except ValueError as exc:
        raise InputError(f"{path}: {exc}") from exc
    if not np.all(np.isfinite(x)) or not np.all(np.isfinite(w)):
        raise InputError(f"{path}: non-finite feature or weight values")
    n_classes = len(label_names) if label_names else int(y.max()) + 1
    if y.min() < 0 or y.max() >= n_classes or n_classes < 2:
        raise InputError(f"{path}: labels must be class indices 0..{n_classes - 1}, with at least two classes")
    labels = label_names or (["background", "signal"] if n_classes == 2 else [f"class_{i}" for i in range(n_classes)])
    units = {}
    if units_file:
        with open(units_file, encoding="utf-8") as handle:
            units = json.load(handle)
    return {"ids": ids, "x": x, "y": y, "w": w, "features": features, "labels": labels,
            "units": {f: str(units.get(f, "unspecified")) for f in features},
            "weight_source": f"column:{weight_column}" if weight_column else "none (unit weights)",
            "grouping_key": grouping_key or "manifest groups", "manifest": Path(manifest)}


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
    n_classes = len(events["labels"])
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


def fit_standardization(x_train: np.ndarray, features: list[str]) -> dict:
    """The preprocessing step "standardize" from the training split only."""
    mean = x_train.mean(axis=0)
    std = x_train.std(axis=0)
    constant = [features[j] for j in np.flatnonzero(std <= 1e-12 * np.maximum(np.abs(mean), 1.0))]
    if constant:  # standardizing by a floor of 1e-12 would amplify any deviation by 1e12 at inference
        raise InputError(f"feature(s) {constant} are constant on the training split; drop them or fix the input")
    return {"step": "standardize", "features": features, "mean": mean.tolist(), "std": std.tolist()}


def apply_preprocessing(x: np.ndarray, steps: list[dict], features: list[str]) -> np.ndarray:
    """The model inputs from the features, with the steps of a checkpoint in their order."""
    for step in steps:
        if step["step"] == "standardize-particles":
            continue  # apply_particle_preprocessing
        if step["step"] != "standardize" or step["features"] != features:
            raise InputError(f"unsupported preprocessing step {step['step']!r}")
        x = (x - np.asarray(step["mean"])) / np.asarray(step["std"])
    return x


# ---------------------------------------------------------------- sets of particles

def _particle_arrays(particles, mask, particle_features) -> tuple[np.ndarray, np.ndarray]:
    particles, mask = np.asarray(particles, dtype=np.float64), np.asarray(mask)
    if mask.dtype != bool or particles.shape != (*mask.shape, len(particle_features)) or mask.ndim != 2:
        raise InputError("need particles [N, P, F] with one column per particle feature and a boolean mask [N, P]")
    if not np.all(np.isfinite(particles[mask])):
        raise InputError("non-finite feature of a real particle")
    return particles, mask


def first_particles(particles, mask, max_particles: int) -> tuple[np.ndarray, np.ndarray]:
    """Particles and mask cut to the first max_particles real particles of each row, which move to the front in their stored
    order; the rest is zero. mask: True for a real particle."""
    particles, mask = np.asarray(particles, dtype=np.float64), np.asarray(mask, dtype=bool)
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
    """The columns [N, len(names)] of the domain check of a set model, from the stored values: before preprocessing and
    before the cut to max_particles. Defined names; F is a particle feature:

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
    except ValueError as exc:  # too few training rows to hold some out: only the range can be checked, and is said so
        print(f"WARNING: training-domain model not fitted ({exc}); inference checks the per-feature range only",
              file=sys.stderr)
        return {**record, "method": "box-only (too few training rows to calibrate a domain model)", "model": None,
                "range_role": "the only check"}
    return {**record, "method": DomainModel.METHOD, "model": model.to_dict(),
            "range_role": "diagnostic (a value outside the training range alone does not flag a row)"}

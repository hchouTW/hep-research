#!/usr/bin/env python3
"""Inference for checkpoints written by train_classifier.py, with input and training-domain checks.

Serves every model the trainer writes: classifiers and regressions, on a table of features or on sets of particles
(checkpoint metadata "inputs"). The model is rebuilt from its configuration (training_models.build_model) and gets the
stored preprocessing. The input table (CSV, .npz and every other format of table_reader.py) must hold every training
column by name; order does not matter, extra columns are ignored. For sets it holds one column per particle feature,
each [rows, particles] with the mask column of the checkpoint (True or 1: a real particle), or one list per row without a mask,
whichever of the two the training had. Arrays without a mask are refused for a model trained on lists, because padding would
count as particles. An unused column that looks like a mask gives a warning.

Rows without a score. A row with a non-finite feature that is no declared sentinel, or with a non-finite real particle,
gets an empty score and counts as out of domain ("outside:non-finite"); the other rows are scored. Declared sentinels
(preprocessing step missing-values) are filled as in training; "missing_values" gives their rate in this sample beside
the training rate, because a filled value looks like an ordinary one.

Parameterized models. A row with a parameter outside its training range ("parameterization" of the checkpoint, compared in
single precision) is scored and counts as out of domain, with the reason outside:parameter:<name>.

Domain. Each scored row is checked with the training-domain model stored at training time, on the domain_features of
the checkpoint (absent: the features): scripts/check_surrogate_domain.py's DomainModel (whitened Mahalanobis, k-NN and
subspace-residual distances, thresholds calibrated on held-out training rows; the same method the surrogate check uses).
For sets these are the declared summary features (multiplicity, sum and largest value of a particle feature, event
features), computed before the cut to max_particles: the check does not see the single particles. A row is 'outside'
(far from the training cloud, off a linear constraint the training data obey, or non-finite) or 'sparse' (in a hole of
the training data); both are out of domain. The per-feature training range is a diagnostic only, unless the training
sample was too small for a model. Checkpoints written before this domain model (a "mahalanobis_threshold" record) are
read with the old per-feature range and pinv-Mahalanobis check, and the summary says "legacy domain record".
--on-out-of-domain flag (default) writes a per-row out_of_domain field and counts them in the summary;
--on-out-of-domain reject exits non-zero when any row is out of domain and writes no scores.
--calibration FILE applies a calibration map recorded by calibration.py (its "calibration" block, and its
"prior_shift" when present) to a classifier. Two classes: temperature, Platt or isotonic. More classes: temperature or
vector scaling of the log-probabilities; its "classes" must equal the labels of the model, in order. A calibration
whose model_hash names another model is refused (exit 2); one without a model_hash is applied with a warning (F-08).
Every warning in the calibration file is passed on, and a map that is biased, worse than none, undecided or judged on its own
fit sample gives a warning of its own ("calibration" has outcome, verdict and the texts). So does a map whose log-odds are still
biased, though its outcome, which compares the ECE before and after, does not say so: significantly, and by a factor of 1.25 for
all odds, by 2 in a bin, or with an ECE above twice its floor. "bias_after" has the offset of every class, also a small one. The
map is applied all the same.
--split-manifest FILE compares a manifest with the split_manifest_sha256 recorded at training and reports a
difference (split_manifest_check, warnings). The summary carries the checkpoint's model_hash.

Training events. A model scores the events it was trained on better than new ones. "training_events" counts the rows whose
id is in the training, validation or test part of the split, or in none (unlisted): of the --split-manifest that has the recorded hash (or of any that is
given, when no hash is recorded), else of the file that the checkpoint names, if it is still there unchanged. Rows of the
training part give a warning, and so does a table without a single listed id, because ids in another spelling look like new
events. Rows of the validation part give only the number, and so do rows that you declare to be data
(--sample-kind data or --status observed): data often have the event numbers of a simulation. Look at the number yourself
for a model trained on data. Without such a file or an id column the status is "not-checked", with the reason and no
warning. Equal ids mean the same event here: another production that numbers its events alike needs a prefix. The numbers
also stand in the sidecar of a scored sample; score_systematics.py reads them there.

External scores (ML3 extensions): --external-scores SCORES.csv (columns id, score) from another tool (TMVA, LightGBM)
go through the same checks without a checkpoint and without PyTorch: --model-file (the external model; its sha256 is
the model_hash a calibration must name), --input (feature rows of the scored events) with --training-features (the
training rows: the same DomainModel is fitted on them and flags each scored row), --split-manifest (every scored id
the manifest lists must be in its test part, or, for a k-fold manifest {fold0.., } with a "fold" column in SCORES, in
the fold whose model scored it: a score on an event the model was trained on is refused, exit 1; scored ids the
manifest does not list are kept with a warning, since the check cannot exclude that the model was trained on them; ids are
compared as the split tools do, 1, 1.0 and "1" are one id, and without case unless the record "assignment" of the manifest says so, or a manifest without it lists ids that differ in case only),
--calibration as above, and --run-summary-out (with --labels and --grouping-key) for write_ml_artifact.py.

Precision. A cut fixed on scores of one precision fits scores of that precision only: scores in bf16 have few distinct values,
many events lie exactly on a cut, and in fp32 a part of them falls below it. --precision recorded (default) uses the one in which
the trainer made its validation and test scores ("scoring_precision" of the checkpoint; fp32 whatever the training steps used).
Older checkpoints without this entry were scored in their training precision, so bf16 or fp16 is used for them, with a warning.
"scoring_precision" in the summary and the sidecar has the precision used, the recorded one and that of the training; a warning
says when the first two differ or the checkpoint names none.

The checkpoint is loaded with weights_only=True (tensors and plain containers only); --unsafe-full-unpickle runs a
full unpickle, which can execute arbitrary code: only for files you trust.
Output: per-row CSV (--output) or, without an output file, the rows inside the JSON summary on stdout. The column is
score, or score_<class> with more than two classes; with --calibration it holds the calibrated score.
--scored-sample FILE writes the scored sample that score_systematics.py and compare_quantized_scores.py read: the
columns id, fold (empty), score, calibrated_score (only with --calibration; score is then the model output),
out_of_domain, ood_reasons and the --keep-columns with their cells unchanged, and the sidecar FILE.json with the
hashes, the calibration and the fold rule. It needs an id column without repeated values.
Region. --sample-kind says whether the rows are data or simulation; without it, the labels synthetic and asimov of
--status mean simulation and every other label means data. Data need --region control, sideband or unblinded for
--scored-sample; without --scored-sample a missing region is a warning. It is your declaration, not a check. A blinded
signal region is no accepted value: do not score one.
Output JSON: "status" (ok; refused when --on-out-of-domain reject finds out-of-domain rows; rejected; missing-dependency;
core/status.py) and "status_label" (--status, the inputs' artifact label, default unvalidated).
Exit codes: 0 done, 1 out-of-domain rows with --on-out-of-domain reject (a negative verdict; the JSON summary lists
them), 2 input error (missing features, unreadable or unsafe checkpoint), 3 a package is missing
(PyTorch, or the reader of a table format).
"""

from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import contextlib
import csv
import hashlib
import json
import math
import os
import pickle
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True  # the imports below leave no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core.status import add_status_argument  # noqa: E402


PRECISIONS = ("fp32", "bf16", "fp16")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("checkpoint", nargs="?", help="train_classifier.py checkpoint (not with --external-scores)")
    parser.add_argument("--input", required=True, help="table with (at least) the training feature columns")
    parser.add_argument("--tree", help="tree of a ROOT input file")
    parser.add_argument("--external-scores", help="CSV id,score[,fold] from an external tool (TMVA, LightGBM)")
    parser.add_argument("--external-tool", choices=("tmva", "lightgbm", "other"), help="tool that wrote the scores")
    parser.add_argument("--model-file", help="the external model file; its sha256 is the model_hash")
    parser.add_argument("--training-features", help="CSV of the training rows (external scores: domain model)")
    parser.add_argument("--run-summary-out", help="external scores: write a run summary for write_ml_artifact.py")
    parser.add_argument("--labels", help="external scores: comma-separated class labels for the run summary")
    parser.add_argument("--grouping-key", help="external scores: the split's grouping key for the run summary")
    parser.add_argument("--id-col", default="id", help="row id column, if present (default: id)")
    parser.add_argument("--output", help="per-row CSV to write (default: rows in the JSON summary)")
    parser.add_argument("--scored-sample", metavar="FILE", help="scored sample to write: CSV with raw and calibrated "
                        "score and the kept columns, and its sidecar FILE.json")
    parser.add_argument("--keep-columns", metavar="A,B,...",
                        help="input columns to copy unchanged into --scored-sample")
    parser.add_argument("--sample-kind", choices=("data", "simulation"), help="what the rows are (default: from --status; "
                        "synthetic and asimov are simulation, every other label is data)")
    parser.add_argument("--region", choices=("control", "sideband", "unblinded"), help="data only: the region you declare "
                        "the rows to be from; needed for --scored-sample")
    parser.add_argument("--on-out-of-domain", choices=("flag", "reject"), default="flag")
    parser.add_argument("--calibration", help="calibration.py output whose map is applied to the class probabilities; "
                        "refused when its model_hash names another model")
    parser.add_argument("--split-manifest", help="split manifest to compare with the one the model was trained on "
                        "(split_manifest_sha256 in the checkpoint); a difference is reported. It also tells which rows "
                        "are training events, if the file named in the checkpoint is gone")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--precision", choices=("recorded", *PRECISIONS), default="recorded", help="precision of the scores "
                        "(default: the one of the trainer's validation and test scores); fp16 on CUDA only")
    parser.add_argument("--batch-size", type=int, default=4096, help="rows per call of the model (memory only)")
    parser.add_argument("--unsafe-full-unpickle", action="store_true",
                        help="load with weights_only=False (full pickle, can run arbitrary code); only for files you trust")
    add_status_argument(parser)
    return parser


if __name__ == "__main__":
    build_parser().parse_args()  # --help and usage errors work without PyTorch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_surrogate_domain import DomainModel  # noqa: E402  (one domain method; PML-WP0.7)
from table_reader import MissingDependency, iter_table, table_columns  # noqa: E402
from training_data import (InputError, apply_particle_preprocessing, apply_preprocessing, canonical_key,  # noqa: E402
                           first_particles, is_sentinel, summary_features, unused_masks)

_EXTERNAL = __name__ == "__main__" and "--external-scores" in sys.argv[1:]
try:
    import torch
    from models import state_dict_hash
    from training_loop import predict
    from training_models import build_model
except ModuleNotFoundError as _exc:
    if __name__ != "__main__":
        raise
    if not _EXTERNAL:  # external scores need no PyTorch
        print(json.dumps({"status": "missing-dependency", "error": f"torch not available ({_exc}); check the "
                          "environment with scripts/check_pytorch_env.py", "status_label": build_parser().parse_args().status}))
        sys.exit(3)
    torch = None


CHUNK_ROWS = 20480  # rows read and scored at a time: a multiple of the batch size of predict
SIMULATION_LABELS = ("synthetic", "asimov")  # labels of --status that say the rows are no data


@contextlib.contextmanager
def refused_as(what: str):
    """An error of a library on the content of a file becomes an InputError (exit 2) that names the file or its part."""
    try:
        yield
    except (InputError, MissingDependency):
        raise
    except (ArithmeticError, AttributeError, LookupError, MemoryError, RuntimeError, TypeError, ValueError) as exc:
        raise InputError(f"{what}: {type(exc).__name__}: {exc}") from exc


def is_number(value) -> bool:
    """A finite number that fits a float; True and False are none."""
    try:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    except OverflowError:
        return False


def is_numbers(values, length: int | None = None) -> bool:
    values = values.tolist() if isinstance(values, np.ndarray) else values  # full unpickle of a foreign checkpoint
    return isinstance(values, (list, tuple)) and length in (None, len(values)) and all(map(is_number, values))


def is_names(values) -> bool:
    return isinstance(values, (list, tuple)) and all(isinstance(v, str) for v in values)


def get_device(name: str) -> "torch.device":
    if name != "auto":
        with refused_as(f"--device {name}"):
            return torch.device(name)
    if torch.cuda.is_available():
        return torch.device("cuda")
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def load_checkpoint(path: str, unsafe: bool) -> dict:
    try:
        with refused_as(f"cannot read the checkpoint {path}"):
            ckpt = torch.load(path, map_location="cpu", weights_only=not unsafe)
    except pickle.UnpicklingError as exc:
        raise InputError(f"refused to load {path} with weights_only=True: {exc}; re-run with "
                         "--unsafe-full-unpickle only if you trust this file") from exc
    except EOFError as exc:
        raise InputError(f"cannot read the checkpoint {path}: {exc}") from exc
    if not isinstance(ckpt, dict) or "metadata" not in ckpt:
        raise InputError(f"{path} has no 'metadata' (feature names, preprocessing, domain); "
                         "write it with train_classifier.py")
    state = ckpt.get("model_state_dict")
    if not isinstance(state, dict) or not state or not all(
            isinstance(k, str) and isinstance(v, torch.Tensor) for k, v in state.items()):
        raise InputError(f"{path}: 'model_state_dict' holds no weights")
    problem = metadata_problem(ckpt["metadata"])
    if problem:
        raise InputError(f"{path}: unusable metadata: {problem}; write the checkpoint with train_classifier.py")
    return ckpt


def metadata_problem(meta) -> str | None:
    """What makes the metadata unusable here, None if nothing does. Only the keys that this script reads are looked at."""
    if not isinstance(meta, dict):
        return "no object"
    for key, kind in (("model", dict), ("training_domain", dict), ("preprocessing", list), ("features", list), ("labels", list)):
        if not isinstance(meta.get(key), kind if kind is dict else (list, tuple)):
            return f"{key!r} is missing or no {'object' if kind is dict else 'list'}"
    if not is_names(meta["features"]) or not is_names(meta["labels"]) or not meta["labels"]:
        return "'features' and 'labels' must be lists of names"
    if meta.get("task", "classification") not in ("classification", "regression"):
        return f"unknown task {meta['task']!r}"
    if meta.get("domain_features") is not None and not is_names(meta["domain_features"]):
        return "'domain_features' is no list of names"
    inputs = meta.get("inputs") or {"kind": "table"}
    if not isinstance(inputs, dict) or inputs.get("kind") not in ("table", "sets"):
        return f"'inputs' of an unknown kind: {inputs!r}"
    if inputs["kind"] == "sets" and not (
            is_names(inputs.get("particle_features")) and inputs["particle_features"]
            and isinstance(inputs.get("mask"), (str, type(None))) and is_number(inputs.get("truncated_fraction"))
            and type(inputs.get("max_particles")) is int and inputs["max_particles"] > 0):
        return "'inputs' of a set model need particle_features, mask, max_particles and truncated_fraction"
    for step in meta["preprocessing"]:
        problem = step_problem(step, meta["features"], inputs.get("particle_features"))
        if problem:
            return problem
    domain = meta["training_domain"]
    if not is_numbers(domain.get("min")) or not is_numbers(domain.get("max"), len(domain["min"])):
        return "'training_domain' needs min and max, two lists of numbers of one length"
    if "model" not in domain and not (is_numbers(domain.get("mean"), len(domain["min"])) and domain.get("cov") is not None
                                      and is_number(domain.get("mahalanobis_threshold"))):
        return "'training_domain' has neither a domain model nor mean, cov and mahalanobis_threshold"
    if not isinstance(domain.get("model"), (dict, type(None))):
        return "the domain model is no object"
    ranges = parameter_ranges(meta)
    if not isinstance(ranges, dict) or not all(
            name in meta["features"] and is_numbers(r, 2) and r[0] <= r[1] for name, r in ranges.items()):
        return "'parameterization' needs a range [smallest, largest] for features of the model"
    return None


def step_problem(step, features: list[str], particle_features: list[str] | None) -> str | None:
    """The same for one preprocessing step. Steps that are not known here are left to training_data."""
    if not isinstance(step, dict) or not isinstance(step.get("step"), str):
        return "a preprocessing step without a name"
    if step["step"] in ("standardize", "standardize-particles"):
        length = len(features if step["step"] == "standardize" else particle_features or [])
        if not (is_numbers(step.get("mean"), length) and is_numbers(step.get("std"), length) and all(s > 0 for s in step["std"])):
            return f"step {step['step']!r} needs mean and std > 0 for each of its {length} features"
    if step["step"] == "missing-values":
        sentinels, fill, rates = step.get("features"), step.get("fill"), step.get("training_missing_rate")
        if not (isinstance(sentinels, dict) and set(sentinels) <= set(features) and all(map(is_numbers, sentinels.values()))
                and isinstance(fill, dict) and all(is_number(fill.get(name)) for name in sentinels)
                and is_names(step.get("indicators")) and isinstance(rates, (dict, type(None)))):
            return "step 'missing-values' needs sentinels and a fill value for features of the model, and its indicators"
    return None


def parameter_ranges(meta: dict):
    """Parameter of a parameterized model -> [smallest, largest] value in training."""
    record = meta.get("parameterization")
    return {} if record is None else record.get("range") if isinstance(record, dict) else None


def scoring_precision(asked: str, meta: dict, device, warnings: list) -> dict:
    """{"used", "recorded", "training"}: precision of the scores made here, of the trainer's validation and test scores (null when
    the checkpoint does not tell) and of the training steps. See Precision in the docstring."""
    training = meta.get("precision") if meta.get("precision") in PRECISIONS else None
    recorded = meta.get("scoring_precision", training)
    if recorded not in (*PRECISIONS, None):
        raise InputError(f"the checkpoint has the unknown scoring_precision {recorded!r}")
    if asked == "fp16" and device.type != "cuda":
        raise InputError("--precision fp16 needs a CUDA device")
    used = asked if asked != "recorded" else recorded or "fp32"
    if used == "fp16" and device.type != "cuda":
        used = "fp32"
    if recorded is None:
        warnings.append(f"the checkpoint does not say in which precision its validation and test scores were made; the scores here are in "
                        f"{used}. If the two differ, cuts and calibrations made from the scores of the training do not fit exactly")
    elif used != recorded:
        warnings.append(f"the scores here are in {used}, but the validation and test scores of the training, with its working points, are in "
                        f"{recorded}: events near a cut move, mostly to one side. Fix the cuts and the calibration again on scores in {used}")
    elif used != "fp32":
        warnings.append(f"scores in {used}, as the training made its validation and test scores and working points. Earlier versions of "
                        "inference.py used fp32 for such a checkpoint: cuts fixed on their scores need --precision fp32")
    return {"used": used, "recorded": recorded, "training": training}


def load_model(ckpt: dict, device) -> "torch.nn.Module":
    """The network of a checkpoint. A configuration without "type" is the MLP, the only model of older trainers."""
    with refused_as("the model cannot be built from its configuration"):
        model = build_model({"type": "MLPClassifier", **ckpt["metadata"]["model"]})
    with refused_as("the weights do not fit the model configuration"):
        model.load_state_dict(ckpt["model_state_dict"])
    with refused_as(f"device {device}"):
        return model.to(device)


# ---------------------------------------------------------------- reading

def input_columns(path: str, wanted: list[str], tree: str | None) -> list[str]:
    """The columns of the table, after checking that the training columns are there."""
    header = table_columns(path, tree=tree)
    missing = [c for c in wanted if c not in header]
    if missing:
        raise InputError(f"{path}: training feature(s) missing from the input: {missing}; refusing to guess "
                         f"(expected {wanted})")
    return header


def table_chunks(path: str, numeric: list[str], stored: list[str], tree: str | None = None):
    """Yield (first row number, number of rows, numeric columns as float64, stored columns as lists of the cells). The
    two groups are read separately, because one column may be asked for as a number and as stored."""
    first = 0
    passes = [iter_table(path, numeric, chunk_rows=CHUNK_ROWS, tree=tree)] if numeric else []
    if stored:
        passes.append(iter_table(path, stored, as_stored=stored, chunk_rows=CHUNK_ROWS, tree=tree))
    if not passes:
        raise InputError("the model needs no input column")
    for parts in zip(*passes, strict=True):
        numbers, cells = parts[0] if numeric else {}, parts[-1] if stored else {}
        rows = len(next(iter(parts[0].values())))
        if first + rows == 0:
            raise InputError(f"{path}: no rows")
        yield first, rows, numbers, cells
        first += rows


def row_ids(cells: dict, id_col: str, first: int, rows: int) -> list[str]:
    """The ids as text, or the row numbers for a table without the id column."""
    return [str(v) for v in cells[id_col].tolist()] if id_col in cells else [str(first + i) for i in range(rows)]


def feature_matrix(numbers: dict, names: list[str], rows: int) -> np.ndarray:
    for name in names:
        if numbers[name].ndim != 1 or numbers[name].dtype == object:
            raise InputError(f"column {name!r} holds several values per row; the model needs one")
    return np.column_stack([numbers[name] for name in names]) if names else np.empty((rows, 0))


def read_inputs(path: str, features: list[str], id_col: str, tree: str | None = None) -> tuple[list[str], np.ndarray]:
    """All ids and features [N, F] of a table."""
    header = input_columns(path, features, tree)
    ids, parts = [], []
    for first, rows, numbers, cells in table_chunks(path, features, [id_col] if id_col in header else [], tree):
        ids += row_ids(cells, id_col, first, rows)
        parts.append(feature_matrix(numbers, features, rows))
    return ids, np.concatenate(parts)


def particle_arrays(numbers: dict, mask, names: list[str], trained: dict | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Particles [N, P, F] and mask [N, P] from one column per particle feature: arrays [N, P] with their mask (None:
    every entry is a real particle), or one list per row, which is padded here. trained: "inputs" of the checkpoint."""
    columns, trained = [numbers[name] for name in names], trained or {}
    if mask is None and not any(c.dtype == object for c in columns):
        if trained.get("mask"):
            raise InputError(f"training feature(s) missing from the input: {[trained['mask']]}, the mask of the particle arrays; only "
                             "list columns need none")
        if trained.get("stored_as") == "lists":
            raise InputError(f"particle features {names} are arrays, but the model was trained on lists and has no mask column: padding "
                             "would count as particles. Store one list of the real particles per row (Parquet or ROOT)")
    if any(c.dtype == object for c in columns):
        if mask is not None or not all(c.dtype == object for c in columns):
            raise InputError(f"particle features {names}: need list columns without a mask, or arrays only")
        lists = [[np.asarray(cell, dtype=np.float64) for cell in c] for c in columns]
        if any(cell.ndim != 1 for column in lists for cell in column):
            raise InputError(f"particle features {names}: every row needs one list of numbers")
        lengths = np.array([[len(cell) for cell in column] for column in lists]).reshape(len(names), -1)
        unequal = np.flatnonzero((lengths != lengths[0]).any(axis=0))
        if unequal.size:
            raise InputError(f"particle features {names}: lists of different length in row {unequal[0] + 1} of a chunk")
        real = np.arange(max(1, lengths.max(initial=0))) < lengths[0][:, None]
        particles = np.zeros((*real.shape, len(names)))
        for j, column in enumerate(lists):
            particles[real, j] = np.concatenate([*column, np.empty(0)])
        return particles, real
    shape = columns[0].shape
    if len(shape) != 2 or any(c.shape != shape for c in columns):
        raise InputError(f"particle features {names}: need arrays [rows, particles] of one shape, not "
                         f"{[c.shape for c in columns]}")
    if mask is None:
        real = np.ones(shape, dtype=bool)
    elif mask.shape != shape or mask.dtype.kind not in "biu" or not np.isin(mask, (0, 1)).all():
        raise InputError(f"the particle mask must have the shape {shape} and hold True and False, or 1 and 0")
    else:
        real = mask.astype(bool)
    particles = np.stack(columns, axis=2)
    if shape[1] == 0:  # no row has a particle: one column of padding, so that every model can pool
        particles, real = np.zeros((shape[0], 1, len(names))), np.zeros((shape[0], 1), dtype=bool)
    return particles, real


# ---------------------------------------------------------------- model inputs

def declared_sentinels(x: np.ndarray, steps: list[dict], features: list[str]) -> np.ndarray:
    """True where a value is a sentinel that the step missing-values replaces."""
    found = np.zeros(x.shape, dtype=bool)
    for step in steps:
        if step["step"] == "missing-values":
            for name, sentinels in step["features"].items():
                found[:, features.index(name)] = is_sentinel(x[:, features.index(name)], sentinels)
    return found


def model_inputs(numbers: dict, cells: dict, rows: int, meta: dict) -> dict:
    """What one chunk of the table gives:

      usable     [rows], False for a row that gets no score; the next two hold the usable rows only
      inputs     input of predict: one array, or (particles, mask[, event features])
      domain     [usable rows, number of domain features], the values of the domain check
      parameters  one list of reasons per usable row: the parameters outside their training range
      taken_out  [other rows, number of domain features], the stored values of the rows without a score; None for sets
      sentinels  {feature with declared sentinels: number of rows with one}
      truncated  number of usable rows with more than max_particles particles
    """
    features, steps, kind = meta["features"], meta["preprocessing"], meta.get("inputs") or {"kind": "table"}
    x = feature_matrix(numbers, features, rows)
    sentinels = declared_sentinels(x, steps, features)
    usable = (np.isfinite(x) | sentinels).all(axis=1)
    sets = kind["kind"] == "sets"
    if sets:
        names = kind["particle_features"]
        particles, mask = particle_arrays(numbers, cells.get(kind["mask"]), names, kind)
        usable &= ~(mask & ~np.isfinite(particles).all(axis=2)).any(axis=1)
        particles, mask = particles[usable], mask[usable]
    x, raw = x[usable], x[~usable]
    # the domain check sees filled values, not sentinels, and no indicator columns
    filled = apply_preprocessing(x, [s for s in steps if s["step"] == "missing-values"], features)[:, :len(features)]
    event_inputs = apply_preprocessing(x, steps, features)
    out = {"usable": usable, "truncated": 0, "taken_out": None,
           "parameters": parameter_flags(filled, features, parameter_ranges(meta)), "sentinels": {
        name: int(sentinels[:, features.index(name)].sum())
        for step in steps if step["step"] == "missing-values" for name in step["features"]}}
    checked = domain_features(meta)
    if not sets:
        places = [features.index(name) for name in checked]
        return {**out, "inputs": event_inputs, "domain": filled[:, places], "taken_out": raw[:, places]}
    cut, kept = first_particles(particles, mask, kind["max_particles"])
    return {**out, "truncated": int((mask.sum(axis=1) > kind["max_particles"]).sum()),
            "inputs": (apply_particle_preprocessing(cut, kept, steps, names), kept, *([event_inputs] if features else [])),
            "domain": summary_features(checked, particles, mask, names, filled, features)}


# ---------------------------------------------------------------- training domain

def domain_features(meta: dict) -> list[str]:
    """The columns of the domain check, in the order of the training domain."""
    kind = (meta.get("inputs") or {}).get("kind", "table")
    names = meta.get("domain_features") or ([] if kind == "sets" else meta["features"])
    if not names:
        raise InputError("the checkpoint of a set model names no domain_features")
    if kind == "table" and not set(names) <= set(meta["features"]):
        raise InputError(f"domain_features {names} are not all features of the model")
    if len(meta["training_domain"]["min"]) != len(names):
        raise InputError(f"the training domain has {len(meta['training_domain']['min'])} columns for {len(names)} "
                         "domain features")
    return names


def domain_flags(x: np.ndarray, features: list[str], domain: dict) -> list[list[str]]:
    """Reasons each row is outside the training domain (empty list = inside)."""
    if "model" not in domain:
        return legacy_domain_flags(x, features, domain)
    if domain["model"] is None:  # too few training rows for a calibrated model: the range is the only check
        lo, hi = np.asarray(domain["min"]), np.asarray(domain["max"])
        return [["outside:non-finite"] if not np.all(np.isfinite(row)) else
                [f"outside:range:{features[j]}" for j in np.flatnonzero((row < lo) | (row > hi))] for row in x]
    with refused_as("the domain model of the checkpoint"):
        status, reasons = DomainModel.from_dict(domain["model"]).classify(x)
    # outside the per-feature training range alone is a diagnostic, not a flag (see the docstring)
    return [[] if st == "inside" else [f"{st}:" + "; ".join(why)] for st, why in zip(status, reasons)]


def parameter_flags(x: np.ndarray, features: list[str], ranges: dict) -> list[list[str]]:
    """The parameters of each row outside their training range, in single precision: a table may hold either precision."""
    outside = {}
    for name, (low, high) in ranges.items():
        value = x[:, features.index(name)].astype(np.float32)
        outside[name] = (value < np.float32(low)) | (value > np.float32(high))
    return [[f"outside:parameter:{name}" for name in outside if outside[name][i]] for i in range(len(x))]


def legacy_domain_flags(x: np.ndarray, features: list[str], domain: dict) -> list[list[str]]:
    """Checkpoints from before the shared domain model: per-feature range and pinv-Mahalanobis threshold."""
    lo, hi = np.asarray(domain["min"]), np.asarray(domain["max"])
    finite = np.all(np.isfinite(x), axis=1)
    with refused_as("the legacy domain record of the checkpoint"):
        precision = np.linalg.pinv(np.asarray(domain["cov"], dtype=float))
        diff = np.where(np.isfinite(x), x, 0.0) - np.asarray(domain["mean"])
        dist = np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", diff, precision, diff), 0.0))
    reasons = []
    for i in range(len(x)):
        row = []
        if not finite[i]:
            row.append("non-finite")
        outside = [features[j] for j in np.flatnonzero((x[i] < lo) | (x[i] > hi))]
        row += [f"range:{name}" for name in outside]
        if finite[i] and dist[i] > domain["mahalanobis_threshold"]:
            row.append(f"mahalanobis:{dist[i]:.3g}>{domain['mahalanobis_threshold']:.3g}")
        reasons.append(row)
    return reasons


# ---------------------------------------------------------------- events of the training

def training_manifest(given: str | None, meta: dict) -> tuple[dict | None, str | None]:
    """The split that the model was trained on, or None and the reason. The hash in the checkpoint decides; without one, the
    given file is taken at its word."""
    recorded, named = meta.get("split_manifest_sha256"), meta.get("split_manifest")
    for path in (given, named if recorded and isinstance(named, str) else None):
        if not path or not Path(path).is_file():
            continue
        content = Path(path).read_bytes()
        if recorded and "sha256:" + hashlib.sha256(content).hexdigest() != recorded:
            continue
        try:
            return json.loads(content), None
        except ValueError as exc:
            return None, f"{path} is no JSON file: {exc}"
    return None, ("no split manifest with the hash in the checkpoint: give the one of the training with --split-manifest" if recorded
                  else "the checkpoint records no hash of its split manifest; give the manifest with --split-manifest")


def training_events(ids: list | None, exact: bool, given: str | None, meta: dict) -> dict:
    """How many rows have an id of the training, validation and test part of the split, and of none ("unlisted"). ids: the stored
    cells, None without an id column. exact: False when a floating-point column cannot hold these numbers one by one."""
    def unknown(reason):
        return {"status": "not-checked", "train": None, "val": None, "test": None, "unlisted": None, "reason": reason}
    if ids is None:
        return unknown("the table has no id column")
    if not exact:
        return unknown("the ids are floating-point numbers too large for single steps; store them as integers or text")
    manifest, reason = training_manifest(given, meta)
    if reason:
        return unknown(reason)
    if not isinstance(manifest, dict) or "train" not in manifest:
        return unknown("the split manifest has no part 'train'")
    parts = {"train": manifest["train"], "val": manifest.get("val", manifest.get("validation", [])),
             "test": manifest.get("test", [])}
    if not all(isinstance(part, list) for part in parts.values()):
        return unknown("the parts of the split manifest are no lists")
    try:
        keys, listed = [canonical_key(i) for i in ids], {name: set(map(canonical_key, part)) for name, part in parts.items()}
    except ValueError as exc:
        return unknown(f"an id cannot be compared: {exc}")
    return {"status": "checked", **{name: sum(k in part for k in keys) for name, part in listed.items()},
            "unlisted": sum(not any(k in part for part in listed.values()) for k in keys), "reason": None}


def training_event_warnings(record: dict, ids: list) -> list[str]:
    rows = len(ids)
    if rows and record["unlisted"] == rows:
        return [f"none of the {rows} ids (the first is {ids[0]!r}) stands in the split manifest of the training. That is right for an "
                "independent sample. If the rows come from the sample of the training, their ids are spelled in another way and events "
                "that the model was trained on were not found"]
    if not record["train"]:
        return []
    return [f"{record['train']} of {rows} rows have the id of an event in the training part of the split. The model scores its "
            "training events better than new ones: efficiencies, templates and calibrations made from them are wrong. Score the test "
            "part or an independent sample. If these are other events that are numbered alike, give their ids a prefix"]


# ---------------------------------------------------------------- calibration

JUDGED = {"biased": "the map is biased on its evaluation sample",
          "worse": "the scores are worse after the map than before it",
          "inconclusive": "the evaluation sample does not decide whether the scores are calibrated after the map"}


# [Proposal] a bias after the map is worth a warning from these sizes on; the first two are the limits of "compatible" in calibration.py
COMMON_FACTOR, BIN_FACTOR, ECE_OVER_FLOOR, SIGNIFICANT = 1.25, 2.0, 2.0, 3.0


def log_odds_after(doc: dict) -> list[tuple[str | None, dict, dict]]:
    """(class, None for two; its table of the log-odds after the map; the block with its ECE) of every class in the file."""
    tables = doc["log_odds"].get("after") if isinstance(doc.get("log_odds"), dict) else None
    if not isinstance(tables, dict):
        return []
    if not doc["calibration"].get("classes"):
        return [(None, tables, doc["metrics"] if isinstance(doc.get("metrics"), dict) else {})]
    per_class = doc["per_class"] if isinstance(doc.get("per_class"), list) else []
    ece = {r["class"]: r for r in per_class if isinstance(r, dict) and isinstance(r.get("class"), str)}
    names = [c for c in doc["calibration"]["classes"] if isinstance(tables.get(c), dict)]
    return [(c, tables[c], ece.get(c, {})) for c in names]


def bias_left(table: dict, ece: dict) -> str | None:
    """The size of a significant bias of the log-odds after the map, None if there is none or it is too small to matter."""
    if table.get("verdict") != "biased":
        return None

    def size(row, value, error, limit):
        """(factor, text) when the bias is significant and its factor above the limit."""
        found = row.get(value), row.get(error)
        if not is_numbers(list(found)) or abs(found[0]) < max(SIGNIFICANT * found[1], math.log(limit)):
            return None
        return abs(found[0]), f"too {'high' if found[0] > 0 else 'low'} by a factor of {math.exp(min(abs(found[0]), 700)):.3g}"
    parts, offset = [], size(table, "offset", "offset_uncertainty", COMMON_FACTOR)
    if offset:
        parts.append(f"all odds {offset[1]}")
    rows = [r for r in table["bins"] if isinstance(r, dict)] if isinstance(table.get("bins"), list) else []
    bins = [(*found, r) for r in rows if (found := size(r, "bias", "uncertainty", BIN_FACTOR))]
    if bins:
        _, text, row = max(bins, key=lambda b: b[0])
        limits = [f"{word} {row[end]:.3g}" for word, end in (("from", "lo"), ("up to", "hi")) if is_number(row.get(end))]
        parts.append(f"the odds {text} for log-odds {' '.join(limits) or 'of any size'}")
    left, floor = ece.get("ece_after"), ece.get("ece_floor_after")
    if is_numbers([left, floor]) and left > ECE_OVER_FLOOR * floor:
        parts.append(f"ECE {left:.2g}, where {floor:.2g} is expected from the number of events")
    if parts and is_numbers([table.get("offset"), table.get("offset_uncertainty")]):
        parts.append(f"offset {table['offset']:+.3g} +- {table['offset_uncertainty']:.2g}")
    return ", ".join(parts) or None


def bias_warnings(doc: dict, texts: list[str]) -> list[str]:
    """One text with the classes whose log-odds are still biased after the map. calibration.py says it itself only when its outcome
    rests on the log-odds; then the texts of the file are enough."""
    if any("the calibrated log-odds are biased" in text for text in texts):
        return []
    found = [(name, bias_left(table, ece)) for name, table, ece in log_odds_after(doc)]
    said = "; ".join(size if name is None else f"class {name!r}: {size}" for name, size in found if size)
    return [f"the log-odds are still biased after the map on its evaluation sample ({said}). Its class fractions or its shapes are not "
            "those of the fit sample, or the map cannot describe the error"] if said else []


def calibration_texts(doc: dict) -> list[str]:
    """The warnings in the output of calibration.py, each once. Files of older versions may lack every one of these lists."""
    found = []
    for texts in (doc.get("warnings"), doc["calibration"].get("warnings"), doc.get("map_warnings")):
        found += [texts] if isinstance(texts, str) else [t for t in texts if isinstance(t, str)] if isinstance(texts, list) else []
    return list(dict.fromkeys(found))


def calibration_warnings(path: str, doc: dict) -> list[str]:
    """What a user of the map must know: how it was judged, and every warning of the file."""
    block = doc["calibration"]
    words = dict.fromkeys(w for w in (block.get("outcome"), doc.get("verdict")) if isinstance(w, str) and w in JUDGED)
    judged = [JUDGED[w] for w in words]
    if not judged and doc.get("inconclusive_tests"):  # two classes: the verdict rests on the ECE, the test of the log-odds is undecided
        judged.append(JUDGED["inconclusive"])
    check = block.get("sample_check")
    if isinstance(check, dict) and check.get("disjoint") is False:
        judged.append("the map was judged on its own fit sample, which says nothing about other events")
    texts = calibration_texts(doc)
    return [f"{path}: {text}" for text in [*judged, *bias_warnings(doc, texts), *texts]]


def read_calibration(path: str, model_hash: str, labels: list[str] | None, warnings: list) -> dict:
    """The output of calibration.py, checked against the model. labels: the class names of a model with more than two
    classes, None for a two-class score. A calibration that names another model is refused (F-08)."""
    with open(path, encoding="utf-8") as handle:
        doc = json.load(handle)
    cal = doc.get("calibration") if isinstance(doc, dict) else None
    if not isinstance(cal, dict) or not isinstance(cal.get("params"), dict):
        raise InputError(f"{path}: needs a 'calibration' block with 'method' and 'params' (calibration.py output)")
    made_for = doc.get("model_hash")
    if made_for is not None and made_for != model_hash:
        raise InputError(f"{path} was made for another model ({made_for}); this model is {model_hash}")
    if cal.get("classes") != labels:
        raise InputError(f"{path}: calibration for the classes {cal.get('classes') or 'of a two-class score'}; the model "
                         f"has {labels or 'a two-class score'}")
    method, par = cal.get("method"), cal["params"]
    lengths = {"temperature": {"temperature": None}, "vector": {"scale": len(labels), "offset": len(labels)}} if labels \
        else {"temperature": {"temperature": None}, "platt": {"a": None, "b": None}, "isotonic": {"x": 0, "y": 0}}
    if not isinstance(method, str) or method not in lengths:
        raise InputError(f"{path}: unknown calibration method {method!r} for {len(labels) if labels else 2} classes")
    for name, length in lengths[method].items():
        values = par.get(name)
        numbers = [values] if length is None else values if isinstance(values, list) else []
        if not numbers or (length and len(numbers) != length) or not is_numbers(numbers):
            raise InputError(f"{path}: calibration parameter {name!r} is missing or no finite "
                             f"{'number' if length is None else 'list of numbers of the right length'}")
    if method == "temperature" and par["temperature"] <= 0:
        raise InputError(f"{path}: the temperature must be positive")
    if method == "isotonic" and len(par["x"]) != len(par["y"]):
        raise InputError(f"{path}: x and y of the isotonic map differ in length")
    if labels and par.get("input") != "log-probability":
        raise InputError(f"{path}: input {par.get('input')!r}; a calibration of {len(labels)} classes needs log-probability")
    shift = doc.get("prior_shift")
    if shift is not None and not isinstance(shift, dict):
        raise InputError(f"{path}: prior_shift is no object")
    change = (shift or {}).get("prior_ratio_change")
    if change is not None and labels:
        raise InputError(f"{path}: prior_shift is defined for two classes only")
    if change is not None and not (is_number(change) and change > 0):
        raise InputError(f"{path}: prior_ratio_change must be a finite positive number")
    if made_for is None:
        warnings.append(f"{path} does not name the model it was made for (no model_hash): it cannot be checked "
                        "against this checkpoint; rerun calibration.py with --model-hash or --run-summary")
    warnings += calibration_warnings(path, doc)
    return doc


def calibration_record(path: str, doc: dict) -> dict:
    record = {"file": path, "method": doc["calibration"]["method"],
              "prior_ratio_change": (doc.get("prior_shift") or {}).get("prior_ratio_change"),
              "model_hash": doc.get("model_hash"), "outcome": doc["calibration"].get("outcome"),
              "verdict": doc.get("verdict"), "warnings": calibration_texts(doc),
              "bias_after": [{"class": name, **{k: table.get(k) for k in ("verdict", "offset", "offset_uncertainty")}}
                             for name, table, _ in log_odds_after(doc)]}
    if "ratio_working_points" in doc:
        record["ratio_working_points"] = doc["ratio_working_points"]
    return record


def calibrated_scores(p: np.ndarray, doc: dict) -> np.ndarray:
    """The recorded map on P(signal) [N] (prior shift first), or on class probabilities [N, C]."""
    method, par = doc["calibration"]["method"], doc["calibration"]["params"]
    if p.ndim == 2:
        z = np.log(np.clip(p, 1e-12, None))
        z = z / par["temperature"] if method == "temperature" else z * np.asarray(par["scale"]) + np.asarray(par["offset"])
        z = np.exp(z - z.max(axis=1, keepdims=True))
        return z / z.sum(axis=1, keepdims=True)
    z = np.log(np.clip(p, 1e-12, 1 - 1e-12)) - np.log(np.clip(1 - p, 1e-12, 1))
    prior = (doc.get("prior_shift") or {}).get("prior_ratio_change")
    if prior:
        z = z + math.log(float(prior))
    if method == "temperature":
        return 1 / (1 + np.exp(-z / float(par["temperature"])))
    if method == "platt":
        return 1 / (1 + np.exp(-(float(par["a"]) * z + float(par["b"]))))
    return np.interp(1 / (1 + np.exp(-z)), np.asarray(par["x"], float), np.asarray(par["y"], float))


# ---------------------------------------------------------------- scored sample

def is_reserved_column(name: str) -> bool:
    return name in ("id", "fold", "out_of_domain", "ood_reasons", "score", "calibrated_score") or \
        name.startswith(("score_", "calibrated_score_"))


def check_outputs(given: list, outputs: list) -> None:
    """Before anything is written: no output replaces an input or another output, and every one can be written."""
    taken = {Path(p).resolve() for p in given if p}
    for path in filter(None, outputs):
        target = Path(path)
        if target.resolve() in taken:
            raise InputError(f"{path}: an output must not replace an input or another output")
        taken.add(target.resolve())
        if target.is_dir() or not (os.access(target, os.W_OK) if target.exists() else
                                   target.parent.is_dir() and os.access(target.parent, os.W_OK | os.X_OK)):
            raise InputError(f"{path}: cannot write there (no such folder, or no permission)")


def sample_declaration(args, warnings: list) -> dict:
    """What the rows are, from --sample-kind or the label, and the region declared for data."""
    kind = args.sample_kind or ("simulation" if args.status in SIMULATION_LABELS else "data")
    if kind == "simulation" and args.status == "observed":
        raise InputError("--status observed contradicts --sample-kind simulation")
    if kind == "simulation" and args.region:
        raise InputError("--region is for data only; for data give --sample-kind data")
    if kind == "data" and not args.region:
        why = "" if args.sample_kind else f"--status {args.status} does not say simulation, so the rows are treated as data: "
        hint = ("declare --region control, sideband or unblinded (a blinded signal region must not be scored), "
                "or --sample-kind simulation")
        if args.scored_sample:
            raise InputError(f"{why}--scored-sample needs it: {hint}")
        warnings.append(f"{why}no region is declared; {hint}")
    return {"sample_kind": kind, "region": args.region}


def output_requests(args, header: list[str]) -> list[str]:
    """The kept columns, after checking everything about the output files that is known before scoring."""
    kept = [c.strip() for c in args.keep_columns.split(",") if c.strip()] if args.keep_columns else []
    if kept and not args.scored_sample:
        raise InputError("--keep-columns belongs to --scored-sample")
    if args.scored_sample and args.id_col not in header:
        raise InputError(f"{args.input}: --scored-sample needs the id column {args.id_col!r}")
    bad = [c for c in kept if is_reserved_column(c)]
    if bad or len(set(kept)) != len(kept):
        raise InputError(f"--keep-columns: {bad or kept}: " + ("name(s) of the scored sample itself" if bad else "repeated"))
    missing = [c for c in kept if c not in header]
    if missing:
        raise InputError(f"{args.input}: --keep-columns {missing} not found")
    check_outputs([args.checkpoint, args.input, args.calibration, args.split_manifest],
                  [args.output, args.scored_sample, args.scored_sample and f"{args.scored_sample}.json"])
    return kept


def write_scored_sample(path: str, rows: dict, sidecar: dict) -> None:
    """The CSV file, a column per entry of rows, and its sidecar. None becomes an empty cell."""
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(rows)
        writer.writerows(zip(*rows.values(), strict=True))
    sidecar = {"format": "hep-ml-scored-sample/1", "rows": len(rows["id"]),
               "scores_sha256": "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest(), **sidecar}
    Path(f"{path}.json").write_text(json.dumps(sidecar, indent=1, allow_nan=False) + "\n", encoding="utf-8")


def score_table(model, device, meta: dict, args, stored: list[str], header: list[str],
                precision: str = "fp32") -> dict:
    """Every row of the input: ids, values [N, C] (NaN without a score), reasons, cells of the stored columns, counts.
    stored: the kept columns, and the id column if the table has it. header: all columns of the table."""
    inputs = meta.get("inputs") or {"kind": "table"}
    sets = inputs["kind"] == "sets"
    numeric = [*meta["features"], *(inputs["particle_features"] if sets else [])]
    as_stored = list(dict.fromkeys([*stored, *([inputs["mask"]] if sets and inputs["mask"] in header else [])]))
    kind = "raw" if meta.get("task") == "regression" else "probability"
    checked, domain = domain_features(meta), meta["training_domain"]
    out = {"ids": [], "values": [], "usable": [], "reasons": [], "cells": {c: [] for c in stored}, "truncated": 0,
           "sentinels": {}, "model_flags": 0, "range_failures": 0, "exact_ids": True}
    for first, rows, numbers, cells in table_chunks(args.input, numeric, as_stored, args.tree):
        part = model_inputs(numbers, cells, rows, meta)
        usable = part["usable"]
        with refused_as("the model does not take these inputs"):
            scores = predict(model, part["inputs"], device=device, precision=precision, batch_size=args.batch_size,
                             output_kind=kind)
        values = np.full((rows, 1 if scores.ndim == 1 else scores.shape[1]), np.nan)
        values[usable] = scores.reshape(len(scores), values.shape[1])
        by_domain = domain_flags(part["domain"], checked, domain) if usable.any() else []
        out["model_flags"] += sum(map(bool, by_domain))
        out["range_failures"] += sum(map(bool, part["parameters"]))
        found = iter([one + two for one, two in zip(by_domain, part["parameters"], strict=True)])
        # a legacy domain record also names the features outside their range
        without = iter(legacy_domain_flags(part["taken_out"], checked, domain) if "model" not in domain and not sets
                       else [["outside:non-finite"]] * rows)
        out["reasons"] += [next(found) if ok else next(without) for ok in usable]
        out["ids"] += row_ids(cells, args.id_col, first, rows)
        if args.id_col in cells and cells[args.id_col].dtype.kind == "f":  # from 2^53 on (2^24 in float32) numbers are left out
            limit = 2 ** (np.finfo(cells[args.id_col].dtype).nmant + 1)
            out["exact_ids"] &= not (np.abs(cells[args.id_col]) >= limit).any()
        out["values"].append(values)
        out["usable"].append(usable)
        for name in stored:
            if cells[name].ndim != 1 or cells[name].dtype == object:
                raise InputError(f"column {name!r} holds several values per row; it cannot be an id or a kept column")
            out["cells"][name] += cells[name].tolist()
        out["truncated"] += part["truncated"]
        for name, count in part["sentinels"].items():
            out["sentinels"][name] = out["sentinels"].get(name, 0) + count
    out["values"], out["usable"] = np.concatenate(out["values"]), np.concatenate(out["usable"])
    return out


def missing_value_report(meta: dict, counts: dict, rows: int, warnings: list) -> dict:
    """Rate of the declared sentinels in this sample beside the one of the training sample."""
    step = next(s for s in meta["preprocessing"] if s["step"] == "missing-values")
    training = step.get("training_missing_rate") or {}
    unknown = [name for name in counts if name not in training]
    if unknown:
        warnings.append(f"the checkpoint records no training rate of missing values for {unknown}: a changed rate cannot "
                        "be seen, and the domain check sees filled values")
    return {name: {"rate": count / rows, "training_rate": training.get(name)} for name, count in counts.items()}


def run(args) -> int:
    ckpt = load_checkpoint(args.checkpoint, args.unsafe_full_unpickle)
    meta = ckpt["metadata"]
    labels, domain, task = meta["labels"], meta["training_domain"], meta.get("task", "classification")
    inputs = meta.get("inputs") or {"kind": "table"}
    sets = inputs["kind"] == "sets"
    checked = domain_features(meta)
    if args.batch_size < 1:
        raise InputError("--batch-size must be positive")
    # the mask is not asked for here: a table with list columns needs none (particle_arrays refuses arrays without it)
    header = input_columns(args.input, [*meta["features"], *(inputs["particle_features"] if sets else [])], args.tree)
    kept = output_requests(args, header)
    warnings = []
    declared = sample_declaration(args, warnings)
    stored = list(dict.fromkeys([*([args.id_col] if args.id_col in header else []), *kept]))
    summary = {"checkpoint": args.checkpoint, "model_hash": state_dict_hash(ckpt["model_state_dict"]),
               **declared, "warnings": warnings}
    recorded = meta.get("split_manifest_sha256")
    if args.split_manifest:
        current = "sha256:" + hashlib.sha256(Path(args.split_manifest).read_bytes()).hexdigest()
        summary["split_manifest_check"] = {"manifest": args.split_manifest, "recorded": recorded, "current": current,
                                           "match": recorded == current if recorded else None}
        if recorded is None:
            summary["warnings"].append("the checkpoint records no split_manifest_sha256 (trained before F-08)")
        elif recorded != current:
            summary["warnings"].append(f"split manifest {args.split_manifest} differs from the one the model was "
                                       "trained on: the train/val/test assignment may have changed")
    ignored = unused_masks(args.input, header, [*meta["features"], *inputs["particle_features"], inputs["mask"]],
                           args.tree) if sets and inputs["mask"] not in header else []
    if ignored:
        summary["warnings"].append(f"the column(s) {ignored} of the input look like a particle mask and are not used (the model "
                                   f"{'has the mask column ' + repr(inputs['mask']) if inputs['mask'] else 'was trained without one'}): every "
                                   "entry of the particle columns counts as a real particle")
    calibration = None
    if args.calibration:
        if task != "classification":
            raise InputError(f"--calibration applies to class probabilities, not to a {task}")
        calibration = read_calibration(args.calibration, summary["model_hash"], labels if len(labels) > 2 else None,
                                       summary["warnings"])
    device = get_device(args.device)
    precision = summary["scoring_precision"] = scoring_precision(args.precision, meta, device, summary["warnings"])
    scored = score_table(load_model(ckpt, device), device, meta, args, stored, header, precision["used"])

    ids, values, usable, reasons = scored["ids"], scored["values"], scored["usable"], scored["reasons"]
    if values.shape[1] != len(labels) and not (values.shape[1] == 1 and task == "classification" and len(labels) == 2):
        raise InputError(f"the model has {values.shape[1]} outputs for the labels {labels}")
    score_cols = ["score"] if values.shape[1] == 1 else [f"score_{name}" for name in labels]
    if args.scored_sample:
        if len(score_cols) == 2 or (task == "regression" and len(score_cols) > 1):
            raise InputError(f"--scored-sample holds one score or one probability per class of three or more, not {score_cols}")
        repeated = [i for i, n in Counter(ids).items() if n > 1]
        if repeated:
            raise InputError(f"{args.input}: --scored-sample needs unique ids; {len(repeated)} repeated in column "
                             f"{args.id_col!r}, e.g. {repeated[:3]}")
    n_ood = sum(bool(r) for r in reasons)
    summary.update({
        "n_rows": len(ids), "n_out_of_domain": n_ood,
        "n_outside": sum(any(s.startswith("outside:") or s.startswith("range:") for s in r) for r in reasons),
        "n_sparse": sum(any(s.startswith("sparse:") for s in r) for r in reasons),
        "n_mahalanobis": sum(any("ahalanobis" in s for s in r) for r in reasons),
        "n_non_finite": int((~usable).sum()),
        "domain_method": domain.get("method", "legacy domain record (per-feature range + pinv Mahalanobis)"),
        "domain_features": checked, "on_out_of_domain": args.on_out_of_domain, "status_label": args.status, "task": task,
        "score_kind": "probability" if task == "classification" else "value", "device": str(device)})
    if sets:
        summary["domain_note"] = ("the domain check uses the declared summary features of each set, before the cut to "
                                  "max_particles; it does not see the single particles")
        summary["truncation"] = {"max_particles": inputs["max_particles"], "rows": scored["truncated"],
                                 "fraction": scored["truncated"] / max(int(usable.sum()), 1),
                                 "training_fraction": inputs["truncated_fraction"]}
    if scored["sentinels"]:
        summary["missing_values"] = missing_value_report(meta, scored["sentinels"], len(ids), summary["warnings"])
    trained = training_events(scored["cells"].get(args.id_col), scored["exact_ids"], args.split_manifest, meta)
    summary["training_events"] = trained
    if not (args.sample_kind == "data" or args.status == "observed"):  # data often have the numbers of simulated events
        summary["warnings"] += training_event_warnings(trained, ids)
    if n_ood and args.on_out_of_domain == "reject":
        summary["out_of_domain_ids"] = [ids[i] for i, r in enumerate(reasons) if r][:50]
        summary["status"] = "refused"
        summary["reason"] = f"{n_ood} row(s) outside the training domain; no scores written"
        print(json.dumps(summary, indent=2))
        return 1

    has_score = np.isfinite(values).all(axis=1)
    if (usable & ~has_score).any():
        summary["warnings"].append(f"{int((usable & ~has_score).sum())} row(s) with finite inputs got no finite model output; "
                                   "their score is empty")
    calibrated = values
    if calibration:
        summary["calibration"] = calibration_record(args.calibration, calibration)
        calibrated = np.full(values.shape, np.nan)
        good = values[has_score]
        calibrated[has_score] = calibrated_scores(good[:, 0] if len(score_cols) == 1 else good, calibration).reshape(good.shape)

    def cells(column):
        return [float(v) if ok else None for v, ok in zip(column, has_score)]

    flags, why = [int(bool(r)) for r in reasons], [";".join(r) for r in reasons]
    if args.output or not args.scored_sample:
        columns = {"id": ids, **{c: cells(calibrated[:, j]) for j, c in enumerate(score_cols)}, "out_of_domain": flags,
                   "ood_reasons": why}
        rows = [dict(zip(columns, row)) for row in zip(*columns.values())]
        if args.output:
            with open(args.output, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(columns))
                writer.writeheader()
                writer.writerows(rows)
            summary["output"] = args.output
        else:
            summary["rows"] = rows
    if args.scored_sample:
        # with two kinds of check the sidecar tells them apart: only the first compares with the quantile of the domain model
        both = {"full_model": {"checked": int(usable.sum()), "flagged": scored["model_flags"]},
                "range_failures": scored["range_failures"]} if domain.get("model") and parameter_ranges(meta) else {}
        calibrated_cols = [f"calibrated_{c}" for c in score_cols] if calibration else []
        write_scored_sample(args.scored_sample, {
            "id": ids, "fold": [None] * len(ids), **{c: cells(values[:, j]) for j, c in enumerate(score_cols)},
            **{c: cells(calibrated[:, j]) for j, c in enumerate(calibrated_cols)}, "out_of_domain": flags,
            "ood_reasons": why, **{c: scored["cells"][c] for c in kept}}, {
            "score_columns": score_cols, "calibrated_score_columns": calibrated_cols, "kept_columns": kept,
            "score_kind": summary["score_kind"], "model_hash": summary["model_hash"],
            "calibration": {"sha256": "sha256:" + hashlib.sha256(Path(args.calibration).read_bytes()).hexdigest(),
                            "method": calibration["calibration"]["method"]} if calibration else None,
            "fold_rule": {"rule": "single-model", "k": None, "method": None, "salt": None, "reason": None, "fallback": None},
            **declared, "domain": {"checked": len(ids), "out_of_domain": n_ood, "not_checked": 0, **both},
            "training_events": trained, "scoring_precision": precision,
            "status_label": args.status})
        summary["scored_sample"] = {"file": args.scored_sample, "sidecar": f"{args.scored_sample}.json"}
    summary["status"] = "ok"
    print(json.dumps(summary, indent=2))
    return 0


# ---------------------------------------------------------------- scores of other tools

def _read_scores(path: str) -> tuple[list[str], np.ndarray, list[str] | None]:
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        if "id" not in header or "score" not in header:
            raise InputError(f"{path}: needs columns id and score")
        rows = list(reader)
    if not rows:
        raise InputError(f"{path}: no rows")
    try:
        scores = np.array([float(r["score"]) for r in rows], dtype=np.float64)
    except ValueError as exc:
        raise InputError(f"{path}: {exc}") from exc
    return [r["id"] for r in rows], scores, ([r["fold"] for r in rows] if "fold" in header else None)


def leakage_check(ids: list[str], folds: list[str] | None, manifest_path: str) -> dict:
    """Compare scored ids with the split manifest.

    Counts the scored ids the manifest puts in training (train/val, or another fold than the one whose model scored
    them: scored_training_ids, which run_external refuses) and the scored ids the manifest does not list at all
    (ids_not_in_manifest). The second are not refused, since scoring real data or other samples is legitimate, but the
    check cannot exclude that the model was trained on them: missing_manifest_warning() states it.
    Ids and folds are compared in the form of canonical_key, with the case rule of the manifest's "assignment". A
    manifest without this rule is read with case if it lists ids that differ in case only: these are different events.
    """
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise InputError(f"{manifest_path}: a split manifest is a JSON object")
    kfold = sorted(k for k in manifest if k.startswith("fold"))
    assignment = manifest.get("assignment")
    with_case = assignment.get("case_sensitive") if isinstance(assignment, dict) else None
    if not isinstance(with_case, bool):
        listed = [i for part in (kfold or ("train", "val", "validation", "test")) for i in manifest.get(part, [])]
        with_case = len({canonical_key(i, True) for i in listed}) > len({canonical_key(i) for i in listed})

    def key(value):
        return canonical_key(value, with_case)
    bad, missing = [], []
    if kfold:
        if folds is None:
            raise InputError("a k-fold manifest needs a 'fold' column in the score file (the fold whose model scored it)")
        where = {key(i): key(k[len("fold"):]) for k in kfold for i in manifest[k]}
        for i, f in zip(ids, folds):
            if key(i) not in where:
                missing.append(i)
            elif where[key(i)] != key(f):
                bad.append(i)
        rule = "each event scored by the model of its own fold (the model that did not see it)"
    else:
        train = {key(i) for part in ("train", "val", "validation") for i in manifest.get(part, [])}
        test = {key(i) for i in manifest.get("test", [])}
        bad = [i for i in ids if key(i) in train]
        missing = [i for i in ids if key(i) not in train and key(i) not in test]
        rule = "every scored event in the manifest's test part"
    return {"manifest": manifest_path, "rule": rule, "case_sensitive": with_case, "scored_training_ids": len(bad), "examples": bad[:20],
            "ids_not_in_manifest": len(missing),
            "sha256": "sha256:" + hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest()}


def missing_manifest_warning(leak: dict) -> str | None:
    """The warning for scored ids absent from the split manifest, or None when every scored id is listed."""
    n = leak["ids_not_in_manifest"]
    if not n:
        return None
    return (f"{n} scored event(s) are not in the split manifest, so the check cannot exclude that the model was "
            "trained on them; if they are simulated events from the training sample, the manifest is incomplete or their "
            "ids are spelled in another way there")


def run_external(args) -> int:
    for need in ("external_tool", "model_file", "training_features"):
        if not getattr(args, need):
            raise InputError(f"--external-scores needs --{need.replace('_', '-')}")
    if args.scored_sample or args.keep_columns:
        raise InputError("--scored-sample and --keep-columns need a checkpoint; --external-scores writes --output")
    if args.run_summary_out and not (args.labels and args.grouping_key):
        raise InputError("--run-summary-out needs --labels and --grouping-key")
    check_outputs([args.external_scores, args.input, args.model_file, args.training_features, args.calibration,
                   args.split_manifest], [args.output, args.run_summary_out])
    warnings = []
    declared = sample_declaration(args, warnings)
    model_hash = "sha256:" + hashlib.sha256(Path(args.model_file).read_bytes()).hexdigest()
    ids, scores, folds = _read_scores(args.external_scores)
    with refused_as(args.split_manifest or ""):
        leak = leakage_check(ids, folds, args.split_manifest) if args.split_manifest else None
    if leak and leak["scored_training_ids"]:
        print(json.dumps({"status": "refused", "external": {"tool": args.external_tool}, "model_hash": model_hash,
                          "leakage_check": leak, "status_label": args.status,
                          "warnings": [w for w in (missing_manifest_warning(leak),) if w],
                          "reason": "scores on events the model was trained on: not usable for evaluation; no scores "
                                    "written"}, indent=2))
        return 1
    features = [c for c in table_columns(args.training_features) if c != args.id_col]
    _, x_train = read_inputs(args.training_features, features, args.id_col)
    in_ids, x = read_inputs(args.input, features, args.id_col, args.tree)
    pos = {i: k for k, i in enumerate(in_ids)}
    absent = [i for i in ids if i not in pos]
    if absent:
        raise InputError(f"{len(absent)} scored id(s) have no feature row in {args.input} (e.g. {absent[:3]})")
    x = x[[pos[i] for i in ids]]
    model = DomainModel.fit(x_train[np.all(np.isfinite(x_train), axis=1)], seed=0)
    status, reasons = model.classify(x)
    reasons = [[] if st == "inside" else [f"{st}:" + "; ".join(why)] for st, why in zip(status, reasons)]
    n_ood = sum(bool(r) for r in reasons)
    summary = {"external": {"tool": args.external_tool, "scores": args.external_scores, "model_file": args.model_file},
               "model_hash": model_hash, "n_rows": len(ids), "n_out_of_domain": n_ood, "features": features,
               "domain_method": "check_surrogate_domain.DomainModel fitted on --training-features",
               "on_out_of_domain": args.on_out_of_domain, "status_label": args.status, **declared, "warnings": warnings}
    if leak:
        summary["leakage_check"] = leak
        if missing_manifest_warning(leak):
            summary["warnings"].append(missing_manifest_warning(leak))
    else:
        summary["warnings"].append("no --split-manifest: the scores were not checked for training events")
    if n_ood and args.on_out_of_domain == "reject":
        summary["status"] = "refused"
        summary["reason"] = f"{n_ood} row(s) outside the training domain; no scores written"
        print(json.dumps(summary, indent=2))
        return 1
    if args.calibration:
        calibration = read_calibration(args.calibration, model_hash, None, summary["warnings"])
        scores, summary["calibration"] = calibrated_scores(scores, calibration), calibration_record(args.calibration, calibration)
    rows = [{"id": i, "score": float(sc), "out_of_domain": int(bool(r)), "ood_reasons": ";".join(r)}
            for i, sc, r in zip(ids, scores, reasons)]
    if args.output:
        with open(args.output, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        summary["output"] = args.output
    else:
        summary["rows"] = rows
    if args.run_summary_out:
        finite = np.isfinite(x_train)
        rs = {"task": "classification", "features": features,
              "labels": [t.strip() for t in args.labels.split(",") if t.strip()], "grouping_key": args.grouping_key,
              "training_domain": {f: [float(np.min(x_train[finite[:, j], j])), float(np.max(x_train[finite[:, j], j]))]
                                  for j, f in enumerate(features) if finite[:, j].any()},
              "model_hash": model_hash, "output_semantics": "probability" if args.calibration else "score",
              "environment": {"framework": f"external: {args.external_tool}", "device": "cpu", "precision": "fp32"},
              "notes": f"scores written by {args.external_tool} and checked by assets/inference.py --external-scores",
              "scores": {"test": args.output} if args.output else {}}
        if "leakage_check" in summary:
            rs["split_manifest"] = args.split_manifest
            rs["split_manifest_sha256"] = summary["leakage_check"]["sha256"].split(":", 1)[1]
        Path(args.run_summary_out).write_text(json.dumps(rs, indent=1), encoding="utf-8")
        summary["run_summary"] = args.run_summary_out
    summary["status"] = "ok"
    print(json.dumps(summary, indent=2))
    return 0


def main() -> int:
    args = build_parser().parse_args()
    try:
        if not args.id_col:
            raise InputError("--id-col needs a name; a column without a name (the index column of pandas) cannot be the id: "
                             "name it in the file")
        if args.external_scores:
            return run_external(args)
        if not args.checkpoint:
            raise InputError("give a checkpoint, or --external-scores")
        return run(args)
    except MissingDependency as exc:
        print(json.dumps({"status": "missing-dependency", "error": str(exc), "package": exc.package, "install": exc.install,
                          "status_label": args.status}))
        return 3
    except (InputError, OSError, KeyError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": f"{type(exc).__name__}: {exc}", "status_label": args.status}))
        return 2


if __name__ == "__main__":
    sys.exit(main())

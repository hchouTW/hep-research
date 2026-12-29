#!/usr/bin/env python3
"""Correct simulated classifier inputs to data with chained quantile regression.

Purpose: change the values of simulated features so that their conditional distributions and correlations agree with
data. The correction is learned in a control sample, judged on rows that did not enter it, judged again on a declared
validation sample, and applied to other simulated tables.
Method: <plugin root>/skills/hep-ml/references/ml-analysis-decorrelation-and-systematics.md (Correcting simulated inputs to
data)

  fit    --events SIMULATION --target DATA --config FILE --out-dir PATH [--apply SIMULATION ...]
  apply  --correction PATH/correction --apply SIMULATION [...] --out-dir PATH       a stored correction, no fit
Use only stored corrections from a source you trust: hashes find damage, not intent, and a forged tree file can crash xgboost.
Tables: CSV, .npz, Parquet, ROOT. --apply is for simulation only: data are never corrected, and a file that was given as data is
refused. The data of both samples must come from control regions; never give a blinded signal region.

--config: a JSON object. Paths in it are relative to its folder. Required:
  features       the features in the order of the chain. Each one is a name (continuous) or an object:
                   {"name": , "kind": "continuous" | "spike" | "integer", "lower": , "upper": , "spike_at": }
                 lower, upper: physical bounds (optional) that no corrected value crosses. spike: a share of the rows has
                 exactly the value spike_at, at the lower or upper edge of all values (isolation of zero, a default of
                 -999); the bounds then hold for the other values. integer: whole numbers
  conditioning   the kinematic columns on which the correction depends; every condition that the mismodelling depends on
  tolerances     {"ks": , "correlation": }: the largest distance of two distribution functions, and the largest
                 difference of a rank correlation, that your use of the features can stand
  validation     {"events": FILE, "target": FILE, "description": text}: another control sample, closer to the use
Optional, with the default:
  weight_column, group_column   null, a name, or {"events": , "target": }. Group: rows that fluctuate together (event,
                 run); a group is never split. Without it every row counts as independent
  same_group_kind  null, true or false, of the split test only: are the groups of both tables the same kind of thing (runs
                 and runs, not files and runs)? null: true if both name the same column, else false. False needs more groups
                 for a decision; a wrong true gives false differences. The value used is in every "split_test"
  id_column      null; name or list of names that identify a row; needed in --apply for spike and integer features. In the
                 control and validation tables it is optional: equal ids are then reported
  negative_weights  "refuse", or "average": train on the regression of the signed weight. Closure uses signed weights
  target_background_fraction  null, or {"control": f, "validation": f}: background left in the data. It widens the bounds
  chained        true; false corrects every feature alone and leaves the correlations wrong (for comparison)
  match_conditions  true: for the comparison only, weight the simulation to the conditions of the data, with a
                 classifier fitted on rows that are not judged
  condition_bins {}, or {condition: rising edges}: distributions are also compared in these bins (rows outside are not)
  cuts           [], or [{"name": , "above": {feature: value}, "below": {feature: value}, "tolerance": }]: the share of
                 the rows that pass all conditions of a cut is compared as well; tolerance: absolute, in that share.
                 To close, at least 25 effective rows of each sample must pass and 25 must fail, each from 10 groups
  replicas       10 refits on resampled groups (0: none), the statistical uncertainty of the correction
  confidence_level 0.95    quantile_levels 21 (between 0.01 and 0.99)    seed 0
  classifier     "logistic" or "bdt", of the split test only
  training       {"rounds": 50, "max_depth": 3, "eta": 0.1, "min_child_weight": 100}

Verdict, for the held-out half of the control sample and for the validation sample:
  closes          every distance is shown to be below its tolerance
  does-not-close  at least one is shown to be above
  inconclusive    neither (too few entries for the tolerance), or the conditions themselves could not be matched
To close, a comparison also needs in each sample 25 effective rows, from 10 effective groups, that differ from the most common
value (for a correlation: in both columns). "reason_entry" names the columns that lack them: drop such a condition or cut on it.
A ks tolerance d allows an absolute error d on the efficiency of ANY cut on one feature. A tail or a narrow bump that holds a
share of the rows below d can therefore be wrong by a large factor and still close: d must be well below the efficiency of
the tightest cut, or the cut is named in "cuts". Neither does the verdict see a dependence that needs three variables. The
split test of domain_shift_report.py is reported as well and is no part of the verdict: any correction fails it at some
size.

Output in --out-dir (must not exist, or be empty):
  correction/              correction.json and the trees, to be applied later; "domain" holds rows of the conditions
  closure_report.json      verdicts, distances with bounds, errors, defaults_used
  NAME.corrected.csv|npz   every column of the --apply table; features hold corrected values, FEATURE_uncorrected the old
                           ones, correction_out_of_domain is 1 where the correction extrapolates. With a .json sidecar
  NAME.corrected.rNN.*     the same table from replica NN: score each one and take the standard deviation of the result
stdout: one JSON object with "status", "status_label" (--status), "verdict".
Exit codes: 0 closes in both samples; 1 does-not-close in one of them; 2 bad input; 3 inconclusive (status incomplete) or
xgboost missing. With exit 1 and an inconclusive verdict the files are written and carry that status; too few rows for a
fit gives exit 3 and no file. Applying a stored correction repeats its status and exit code.
Run: python3 <plugin root>/skills/hep-ml/scripts/correct_inputs.py --events FILE --target FILE --config FILE --out-dir \\
       PATH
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
import copy
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core.status import add_status_argument, artifact_labels, exit_code  # noqa: E402
import fold_rules  # noqa: E402
import table_reader  # noqa: E402

FORMAT = "hep-ml-input-correction/1"
INSTALL = "pip install 'xgboost>=3.4,<4' 'numpy>=2.4,<3' 'scipy>=1.17,<2'"
CLOSES, OPEN, UNDECIDED = "closes", "does-not-close", "inconclusive"
KINDS = ("continuous", "spike", "integer")
TRAINING = {"rounds": 50, "max_depth": 3, "eta": 0.1, "min_child_weight": 100}
DEFAULTS = {"weight_column": None, "group_column": None, "same_group_kind": None, "id_column": None, "negative_weights": "refuse",
            "target_background_fraction": None, "chained": True, "match_conditions": True, "condition_bins": {}, "cuts": [], "replicas": 10,
            "confidence_level": 0.95, "quantile_levels": 21, "seed": 0, "classifier": "logistic", "training": TRAINING}
REQUIRED = ("features", "conditioning", "tolerances", "validation")
OUTER_LEVEL = 0.01
MIN_FIT_ROWS = 500              # [Proposal] effective rows of a sample for a fit: five beyond the outermost quantile
MIN_GROUPS = 10                 # [Proposal] effective groups of a sample for a verdict
MIN_CARRIERS = 25               # [Proposal] effective rows of each sample on which an error must rest to close
LARGEST_VALUE = 1e100           # larger numbers overflow when they are squared
FAR = 10                        # [Proposal] widths of the central 90% beyond which a repeated value looks like a mark
REPEATED_SHARE = 0.01           # [Proposal] share of one repeated value above which a feature is not continuous
SHARED_SHARE = 0.01             # [Proposal] share of validation rows that are rows of the derivation half
CELLS = 512                     # points at which two distribution functions are compared with their errors
BLOCKS = 1024                   # groups are merged at random into at most this many blocks for the errors
RESAMPLES = 1000
DOMAIN_ROWS, NEIGHBOURS, DOMAIN_QUANTILE = 20_000, 10, 0.999
CHUNK_ROWS = 100_000
STREAMS = {"halves": 1, "smear": 2, "replicas": 3, "blocks": 4, "domain": 5, "cross": 6}


class InputError(ValueError):
    """Bad input: exit 2."""


class TooFewRows(Exception):
    """A sample that cannot support the fit: exit 3."""


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input."""

    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


# ---------------------------------------------------------------- configuration

def existing_file(path) -> Path:
    if not Path(path).is_file():
        raise InputError(f"no such file: {path}")
    return Path(path)


def read_json_object(path) -> dict:
    """A strict JSON object: no NaN or infinity, no repeated key."""
    def no_repeats(pairs):
        found = dict(pairs)
        if len(found) != len(pairs):
            raise ValueError("repeated key")
        return found

    def no_constant(name):
        raise ValueError(f"{name} is no JSON number")
    try:
        document = json.loads(existing_file(path).read_text(encoding="utf-8"), object_pairs_hook=no_repeats,
                              parse_constant=no_constant)
    except (OSError, ValueError, RecursionError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from None
    if not isinstance(document, dict):
        raise InputError(f"{path}: need a JSON object")
    return document


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e300


def is_whole(value, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def check_name(value, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{what}: need a non-empty text, got {value!r}")
    return value


def check_keys(entry, required, optional, what: str) -> None:
    if not isinstance(entry, dict):
        raise InputError(f"{what}: need an object")
    missing, unknown = [k for k in required if k not in entry], sorted(set(entry) - set(required) - set(optional))
    if missing or unknown:
        raise InputError(f"{what}: missing keys {missing}, unknown keys {unknown}")


def check_feature(entry) -> dict:
    """The full form of a feature: name, kind, lower, upper, spike_at."""
    entry = {"name": entry} if isinstance(entry, str) else entry
    check_keys(entry, ("name",), ("kind", "lower", "upper", "spike_at"), "features")
    name = check_name(entry["name"], "features: name")
    full = {"name": name, "kind": "continuous", "lower": None, "upper": None, "spike_at": None, **entry}
    if full["kind"] not in KINDS:
        raise InputError(f"feature {name!r}: kind must be one of {', '.join(KINDS)}")
    if (full["kind"] == "spike") != (full["spike_at"] is not None):
        raise InputError(f"feature {name!r}: spike_at belongs to the kind spike, and is needed there")
    for key in ("lower", "upper", "spike_at"):
        if full[key] is not None and not is_number(full[key]):
            raise InputError(f"feature {name!r}: {key} must be a number")
    if None not in (full["lower"], full["upper"]) and full["lower"] >= full["upper"]:
        raise InputError(f"feature {name!r}: lower must be below upper")
    if full["kind"] == "integer":       # the smallest and largest whole number inside
        full.update({k: None if full[k] is None else step(full[k]) for k, step in (("lower", math.ceil), ("upper", math.floor))})
        if None not in (full["lower"], full["upper"]) and full["lower"] >= full["upper"]:
            raise InputError(f"feature {name!r}: fewer than two whole numbers lie between lower and upper")
    return full


def check_cuts(cuts, names: list) -> None:
    if not isinstance(cuts, list):
        raise InputError("cuts: need a list")
    for cut in cuts:
        check_keys(cut, ("name", "tolerance"), ("above", "below"), "cuts")
        check_name(cut["name"], "cuts: name")
        if not is_number(cut["tolerance"]) or not 0 < cut["tolerance"] < 1:
            raise InputError(f"cut {cut['name']!r}: tolerance must be a number above 0 and below 1")
        limits = [cut.get("above", {}), cut.get("below", {})]
        if not all(isinstance(side, dict) and set(side) <= set(names) and all(is_number(v) for v in side.values()) for side in limits) or \
                not any(limits):
            raise InputError(f"cut {cut['name']!r}: above and below are objects {{feature: number}} with at least one entry")
    if len({cut["name"] for cut in cuts}) != len(cuts):
        raise InputError("cuts: a name is used twice")


def check_pair(value, what: str) -> dict:
    """A column for both kinds of table: {"events": name or null, "target": name or null}."""
    if value is None or isinstance(value, str):
        value = {"events": value, "target": value}
    check_keys(value, ("events", "target"), (), what)
    return {side: None if value[side] is None else check_name(value[side], what) for side in ("events", "target")}


def check_config(document: dict) -> tuple[dict, list[str]]:
    """The checked configuration with its defaults, and the names of the defaults taken."""
    check_keys(document, REQUIRED, DEFAULTS, "configuration")
    config = {**copy.deepcopy(DEFAULTS), **document}
    for key in ("features", "conditioning"):
        if not isinstance(config[key], list) or not config[key]:
            raise InputError(f"{key}: need a list with at least one entry")
    config["features"] = [check_feature(f) for f in config["features"]]
    config["conditioning"] = [check_name(c, "conditioning") for c in config["conditioning"]]
    names = [f["name"] for f in config["features"]] + config["conditioning"]
    if len(set(names)) != len(names):
        raise InputError("a column is named twice in features and conditioning")
    check_keys(config["tolerances"], ("ks", "correlation"), (), "tolerances")
    for key, largest in (("ks", 1), ("correlation", 2)):
        if not is_number(config["tolerances"][key]) or not 0 < config["tolerances"][key] < largest:
            raise InputError(f"tolerances: {key} must be a number above 0 and below {largest}")
    check_keys(config["validation"], ("events", "target", "description"), (), "validation")
    for key, value in config["validation"].items():
        check_name(value, f"validation: {key}")
    for key in ("weight_column", "group_column"):
        config[key] = check_pair(config[key], key)
    if set(config["weight_column"].values()) & set(names):
        raise InputError("weight_column is also a feature or a condition")
    if config["id_column"] is not None:
        given = config["id_column"] if isinstance(config["id_column"], list) else [config["id_column"]]
        config["id_column"] = [check_name(c, "id_column") for c in given]
        if not given:
            raise InputError("id_column: the list is empty")
        if {f["name"] for f in config["features"]} & set(given):
            raise InputError("id_column is also a feature")
    elif any(f["kind"] != "continuous" for f in config["features"]):
        raise InputError("spike and integer features draw a random number per row that must follow the row: name its id_column")
    if config["negative_weights"] not in ("refuse", "average"):
        raise InputError("negative_weights must be refuse or average")
    if config["classifier"] not in ("logistic", "bdt"):
        raise InputError("classifier must be logistic or bdt")
    fraction = config["target_background_fraction"]
    if fraction is not None:
        check_keys(fraction, ("control", "validation"), (), "target_background_fraction")
        if not all(is_number(f) and 0 <= f < 1 for f in fraction.values()):
            raise InputError("target_background_fraction: need numbers from 0 to below 1")
    for key in ("chained", "match_conditions"):
        if not isinstance(config[key], bool):
            raise InputError(f"{key}: need true or false")
    if not isinstance(config["condition_bins"], dict) or not set(config["condition_bins"]) <= set(config["conditioning"]):
        raise InputError("condition_bins: need an object whose keys are conditions")
    for name, edges in config["condition_bins"].items():
        if not isinstance(edges, list) or len(edges) < 2 or not all(is_number(e) for e in edges) or \
                any(a >= b for a, b in zip(edges, edges[1:])):
            raise InputError(f"condition_bins: {name}: need at least two numbers in rising order")
    check_cuts(config["cuts"], [f["name"] for f in config["features"]])
    if not is_number(config["confidence_level"]) or not 0.5 < config["confidence_level"] < 1:
        raise InputError("confidence_level must be between 0.5 and 1")
    for key, low, high in (("replicas", 0, 1000), ("quantile_levels", 5, 199), ("seed", 0, 2 ** 31 - 1)):
        if not is_whole(config[key], low, high):
            raise InputError(f"{key}: need a whole number from {low} to {high}")
    if config["same_group_kind"] is not None and not isinstance(config["same_group_kind"], bool):
        raise InputError("same_group_kind: need null, true or false")
    if config["replicas"] == 1:
        raise InputError("replicas: one refit gives no spread; use 0 or at least 2")
    check_keys(config["training"], (), TRAINING, "training")
    training = config["training"] = {**TRAINING, **config["training"]}
    if not is_whole(training["rounds"], 1, 100_000) or not is_whole(training["max_depth"], 1, 20) or \
            not is_number(training["eta"]) or not 0 < training["eta"] <= 1 or \
            not is_number(training["min_child_weight"]) or training["min_child_weight"] < 0:
        raise InputError("training: need rounds >= 1, max_depth from 1 to 20, 0 < eta <= 1, min_child_weight >= 0")
    defaults = [k for k in DEFAULTS if k not in document]
    defaults += [f"training.{k}" for k in TRAINING if "training" in document and k not in document["training"]]
    return config, defaults


# ---------------------------------------------------------------- tables

def random_numbers(seed: int, purpose: str, *more: int):
    import numpy as np
    return np.random.default_rng([seed, STREAMS[purpose], *more])


def read_columns(path, columns, as_stored=()) -> dict:
    try:
        return table_reader.read_table(path, list(dict.fromkeys(columns)), as_stored=as_stored)
    except table_reader.TableError as exc:
        raise InputError(str(exc)) from None


def stack_numbers(path, table: dict, names):
    import numpy as np
    for name in names:
        if table[name].ndim != 1 or table[name].dtype == object:
            raise InputError(f"{path}: column {name!r} has more than one number per row")
        if not np.isfinite(table[name]).all():
            row = int(np.flatnonzero(~np.isfinite(table[name]))[0])
            raise InputError(f"{path}: {name!r} is not finite (first in row {row}); give missing values a number and declare it as "
                             "a spike, or leave these rows out in all samples")
        if (np.abs(table[name].astype(float)) > LARGEST_VALUE).any():
            raise InputError(f"{path}: {name!r} holds a number beyond {LARGEST_VALUE:g}")
    return np.column_stack([table[n] for n in names]).astype(float)


def on_spike(feature: dict, values):
    """Rows with the value of the spike, compared in single precision so that float32 tables work."""
    import numpy as np
    return values.astype(np.float32) == np.float32(feature["spike_at"])


def prepare_features(path, config: dict, Y):
    """Check every feature against its declaration; spike values are set to exactly spike_at."""
    import numpy as np
    for k, feature in enumerate(config["features"]):
        name, y = feature["name"], Y[:, k]
        body = y
        if feature["kind"] == "integer" and (y != np.round(y)).any():
            raise InputError(f"{path}: {name!r} is declared integer and holds {y[y != np.round(y)][0]!r}")
        if feature["kind"] == "spike":
            spike = on_spike(feature, y)
            y[spike] = feature["spike_at"]
            body = y[~spike]
            if (body < feature["spike_at"]).any() and (body > feature["spike_at"]).any():
                raise InputError(f"{path}: {name!r} has values on both sides of its spike at {feature['spike_at']}; a spike must be "
                                 "at the lower or upper edge")
        for key, wrong in (("lower", body < (feature["lower"] if feature["lower"] is not None else -np.inf)),
                           ("upper", body > (feature["upper"] if feature["upper"] is not None else np.inf))):
            if wrong.any():
                raise InputError(f"{path}: {name!r} holds {float(body[wrong][0])!r}, beyond its declared {key} bound")
    return Y


def check_continuous(path, config: dict, Y) -> None:
    """A value repeated by many rows breaks the regression of quantiles, and must be declared."""
    import numpy as np
    for k, feature in enumerate(config["features"]):
        body = Y[:, k]
        if feature["kind"] == "integer":
            continue
        if feature["kind"] == "spike":
            body = body[body != feature["spike_at"]]
        if not len(body):
            continue
        values, counts = np.unique(body, return_counts=True)
        share = counts.max() / len(body)
        if share > REPEATED_SHARE and counts.max() > 5:
            raise InputError(f"{path}: {share:.1%} of the {'other ' if feature['kind'] == 'spike' else ''}rows have {feature['name']!r} = "
                             f"{float(values[counts.argmax()])!r}, so it is not continuous. Declare the kind spike or integer; a second "
                             "spike can not be corrected by this tool")


def repeated_marks(values, integer: bool, centre=None, edges=None) -> list:
    """[(value, rows)]: values that several rows share and that lie apart from the others, as marks of missing entries do.

    centre: the central 90% (low, high) of the reference, edges: its smallest and largest value; default: the values
    themselves. Far away two equal rows are enough; at or beyond the edge of a continuous feature more than five."""
    import numpy as np
    if not len(values):
        return []
    found, counts = np.unique(values, return_counts=True)
    low, high = np.quantile(values, (0.05, 0.95)) if centre is None else centre
    width = max(high - low, 1.0 if integer else 0.0)
    marks = (counts >= 2) & ((found < low - FAR * width) | (found > high + FAR * width))
    if not integer:
        first, last = (found[0], found[-1]) if edges is None else edges
        marks |= (counts > 5) & (((found <= first) | (found >= last)) if edges is None else ((found < first) | (found > last)))
    return [(float(v), int(n)) for v, n in zip(found[marks], counts[marks])]


def mark_notes(path, name: str, marks: list) -> list:
    """At most one warning for a column: how many repeated values, and the three with the most rows."""
    if not marks:
        return []
    shown = ", ".join(f"{value!r} ({rows} rows)" for value, rows in sorted(marks, key=lambda m: -m[1])[:3])
    return [f"{path}: {name!r} has {len(marks)} repeated value(s) apart from the other values: {shown}{', ...' if len(marks) > 3 else ''}. If "
            "one marks a missing entry, declare it as a spike in all samples or leave these rows out; it was treated as a measured value"]


def read_sample(path, side: str, config: dict) -> dict:
    """One table of a control or validation sample: conditions C, features Y, signed weights w, group codes g."""
    import numpy as np
    path = existing_file(path)
    names = [f["name"] for f in config["features"]]
    weight, group = config["weight_column"][side], config["group_column"][side]
    if group is not None and group in (*names, weight):
        raise InputError(f"group_column {group!r} is also a feature or the weight")
    numeric = [*config["conditioning"], *names, *([weight] if weight else [])]
    # a condition may also name the group (a run number); it is then read twice
    table = read_columns(path, numeric)
    labels = read_columns(path, [group], as_stored=[group])[group] if group else None
    rows = len(table[names[0]])
    if not rows:
        raise InputError(f"{path}: no rows")
    w = stack_numbers(path, table, [weight])[:, 0] if weight else np.ones(rows)
    if (w < 0).any() and config["negative_weights"] == "refuse":
        raise InputError(f"{path}: {int((w < 0).sum())} negative weights; quantile regression can not use them. Set "
                         '"negative_weights": "average" to train on the regression of the signed weight')
    if not w.sum() > 0:
        raise InputError(f"{path}: the sum of the weights is not positive")
    Y = prepare_features(path, config, stack_numbers(path, table, names))
    check_continuous(path, config, Y)
    if labels is not None and labels.ndim != 1:
        raise InputError(f"{path}: group_column {group!r} has more than one entry per row")
    codes = np.arange(rows) if labels is None else np.unique(labels, return_inverse=True)[1]
    return {"path": str(path), "C": stack_numbers(path, table, config["conditioning"]), "Y": Y, "w": w, "g": codes,
            "labels": labels, "grouped": labels is not None, "ids": read_ids(path, config["id_column"])}


def read_ids(path, columns):
    """The ids of the rows as a set, or None when the table does not have the columns."""
    if not columns or not set(columns) <= set(table_reader.table_columns(path)):
        return None
    table = read_columns(path, columns, as_stored=columns)
    try:
        return {fold_rules.event_key(parts) for parts in zip(*(fold_rules.key_form(table[c])[1] for c in columns))}
    except ValueError as exc:
        raise InputError(f"{path}: id_column: {exc}") from None


def take(sample: dict, chosen) -> dict:
    return {**sample, **{k: sample[k][chosen] for k in ("C", "Y", "w", "g", "labels") if sample[k] is not None}}


def halves(sample: dict, rng):
    """True for the rows of a random half of the groups."""
    import numpy as np
    codes, g = np.unique(sample["g"], return_inverse=True)
    first = np.zeros(len(codes), dtype=bool)
    first[rng.permutation(len(codes))[:(len(codes) + 1) // 2]] = True
    return first[g]


def effective_groups(w, g=None) -> float:
    """(sum w)^2 / sum over groups of (sum |w|)^2; rows count when g is None. Negative weights lower it."""
    import numpy as np
    size = np.abs(w) if g is None else np.bincount(g, np.abs(w))
    total = float((size ** 2).sum())
    return float(w.sum()) ** 2 / total if total > 0 and w.sum() > 0 else 0.0


# ---------------------------------------------------------------- the correction

class Trees:
    """xgboost with fixed settings; the only place that touches the library."""

    def __init__(self, config: dict, threads: int) -> None:
        import xgboost
        self.library, self.threads, self.training = xgboost, threads, config["training"]

    def fit(self, X, y, w, objective: str, **extra):
        parameters = {"objective": objective, "tree_method": "hist", "seed": 0, "nthread": self.threads, "verbosity": 0,
                      **{k: self.training[k] for k in ("max_depth", "eta", "min_child_weight")}, **extra}
        table = self.library.QuantileDMatrix(X, y, weight=w, nthread=self.threads)
        return self.library.train(parameters, table, self.training["rounds"])

    def predict(self, booster, X):
        import numpy as np
        return booster.predict(self.library.DMatrix(X, nthread=self.threads)).astype(np.float64)

    def load(self, content: bytes):
        booster = self.library.Booster({"nthread": self.threads})
        booster.load_model(bytearray(content))
        return booster


def mean_one(w):
    return w / w.mean()


def positive_weights(trees: Trees, X, w, counts=None):
    """Non-negative weights with the same weighted density: E[w | X] by least squares. counts: multiplicities."""
    import numpy as np
    counts = np.ones(len(w)) if counts is None else counts
    if (w >= 0).all():
        return w * counts
    scale = np.abs(w).mean()
    centre, spread = X.mean(axis=0), X.std(axis=0)
    X = (X - centre) / np.where(spread > 0, spread, 1)
    drawn = counts > 0
    booster = trees.fit(X[drawn], w[drawn] / scale, counts[drawn], "reg:squarederror")
    return np.maximum(trees.predict(booster, X), 0) * scale * counts


class Conditional:
    """The conditional distribution of one feature in one sample: quantiles, and the probability of a spike.

    Everything is in the coordinate y * sign, in which a spike is at the lower edge, and with a bound in the logarithm of the
    distance to it (quantiles move along with a rising function), so that no value crosses the bound. The bound of the
    continuous part is the declared one, or the spike when none is declared on its side of the spike. The quantiles are an offset by least squares (linear and squared terms, inputs clipped to their central 99%) plus trees on
    the scaled residual. Level z is the logit of the distribution function; beyond the outermost quantile the tail is
    exponential in this coordinate, a power of the distance near a bound."""

    def __init__(self, trees: Trees, state: dict, quantiles, spike) -> None:
        self.trees, self.state, self.quantiles, self.spike = trees, state, quantiles, spike

    @classmethod
    def fit(cls, trees: Trees, X, y, w, levels, bounds, sign: int, spike_at, least: float):
        import numpy as np
        y = y * sign
        low, high = (bounds if sign > 0 else (None if b is None else -b for b in reversed(bounds)))
        centre, spread = X.mean(axis=0), X.std(axis=0)
        spread = np.where(spread > 0, spread, 1.0)
        state = {"centre": centre.tolist(), "spread": spread.tolist(), "sign": sign, "levels": list(levels), "spike_share": None,
                 "least": None}
        spike = None
        if spike_at is not None:
            at = y == spike_at * sign
            low = spike_at * sign if low is None else max(low, spike_at * sign)
            # the nearest value that is not taken for the spike in a table of single precision
            state["least"] = float(np.nextafter(np.float32(spike_at * sign), np.float32(np.inf)))
            state["spike_share"] = share = float(w[at].sum() / w.sum())
            if 0 < share < 1:
                spike = trees.fit((X - centre) / spread, at.astype(float), mean_one(w), "binary:logistic", base_score=share)
            X, y, w = X[~at], y[~at], w[~at]
            if effective_groups(w) < least:
                raise TooFewRows(f"a spike leaves {effective_groups(w):.0f} effective rows in the continuous part, {least:.0f} are needed")
        state.update(low=low, high=high)
        y = cls.unbounded(y, state)
        if np.isinf(y).any():           # a row on the bound: only its place in the order matters
            finite = y[np.isfinite(y)]
            if not len(finite):
                raise InputError("all values are on a bound")
            y = np.clip(y, finite.min() - 1, finite.max() + 1)
        Z = (X - centre) / spread
        inside = np.quantile(Z, (0.005, 0.995), axis=0)
        state["clip"] = inside.tolist()
        design = cls.design(Z, state) * np.sqrt(w)[:, None]
        state["offset"] = np.linalg.lstsq(design, y * np.sqrt(w), rcond=None)[0].tolist()
        rest = y - cls.design(Z, state) @ np.array(state["offset"])
        scale = float(np.sqrt(np.average(rest ** 2, weights=w)))
        if not scale > 1e-12 * max(np.abs(y).max(), 1e-300):
            raise InputError("a feature is constant, or a function of the conditions and the features before it")
        state.update(scale=scale)
        booster = trees.fit(Z, rest / scale, mean_one(w), "reg:quantileerror", quantile_alpha=np.array(levels))
        return cls(trees, state, booster, spike)

    @staticmethod
    def unbounded(y, state: dict):
        """y on the whole axis: the logarithm of the distance to a bound; infinite on the bound."""
        import numpy as np
        low, high = state["low"], state["high"]
        if low is None and high is None:
            return y
        with np.errstate(divide="ignore"):
            return (0 if low is None else np.log(y - low)) - (0 if high is None else np.log(high - y))

    @staticmethod
    def bounded(t, state: dict):
        """The inverse of unbounded."""
        import numpy as np
        low, high = state["low"], state["high"]
        if low is None and high is None:
            return t
        with np.errstate(over="ignore"):
            if high is None:
                return low + np.exp(t)
            if low is None:
                return high - np.exp(-t)
            return low + (high - low) * np.exp(-np.logaddexp(0, -t))

    @staticmethod
    def design(Z, state: dict):
        import numpy as np
        clipped = np.clip(Z, *np.array(state["clip"]))
        return np.column_stack([np.ones(len(Z)), clipped, clipped ** 2])

    def at(self, X) -> tuple:
        """(knots: rows by levels, probability of the spike) for the rows X."""
        import numpy as np
        s = self.state
        Z = (X - np.array(s["centre"])) / np.array(s["spread"])
        knots = self.trees.predict(self.quantiles, Z).reshape(len(Z), -1) * s["scale"]
        knots = np.sort(knots + (self.design(Z, s) @ np.array(s["offset"]))[:, None], axis=1)
        share = s["spike_share"]
        if share is None:
            return knots, None
        return knots, np.full(len(X), share) if self.spike is None else np.clip(self.trees.predict(self.spike, Z), 0, 1)

    def tail_scales(self, knots) -> tuple:
        """Scale of the exponential tail on each side, from the quantiles at the outermost level and near 0.25 or 0.75."""
        import numpy as np
        levels = np.array(self.state["levels"])
        j = int(np.abs(levels - 0.25).argmin())
        ratio = math.log(levels[j] / levels[0])
        smallest = 1e-9 * self.state["scale"]
        return (np.maximum((knots[:, j] - knots[:, 0]) / ratio, smallest),
                np.maximum((knots[:, -1] - knots[:, -1 - j]) / ratio, smallest))

    def level_of(self, y, knots):
        """Logit of the distribution function at y."""
        import numpy as np
        s, levels = self.state, np.array(self.state["levels"])
        rows, y = np.arange(len(y)), self.unbounded(y * s["sign"], s)
        k = np.clip((y[:, None] > knots).sum(axis=1) - 1, 0, len(levels) - 2)
        width = knots[rows, k + 1] - knots[rows, k]
        with np.errstate(invalid="ignore"):
            part = np.where(width > 0, (y - knots[rows, k]) / np.where(width > 0, width, 1), 0.5)
        u = levels[k] + np.clip(part, 0, 1) * (levels[k + 1] - levels[k])
        z = np.log(u) - np.log1p(-u)
        below, above = y < knots[:, 0], y > knots[:, -1]
        scales = self.tail_scales(knots)
        log_u = math.log(levels[0]) - (knots[:, 0] - y) / scales[0]
        log_v = math.log(1 - levels[-1]) - (y - knots[:, -1]) / scales[1]
        z = np.where(below, log_u - np.log1p(-np.exp(np.minimum(log_u, -1e-12))), z)
        return np.where(above, np.log1p(-np.exp(np.minimum(log_v, -1e-12))) - log_v, z)

    def value_at(self, z, knots):
        """The value whose distribution function has the logit z: the inverse of level_of."""
        import numpy as np
        s, levels = self.state, np.array(self.state["levels"])
        rows = np.arange(len(z))
        log_u, log_v = -np.logaddexp(0, -z), -np.logaddexp(0, z)
        u = np.exp(log_u)
        k = np.clip(np.searchsorted(levels, u, side="right") - 1, 0, len(levels) - 2)
        part = np.clip((u - levels[k]) / (levels[k + 1] - levels[k]), 0, 1)
        y = knots[rows, k] + part * (knots[rows, k + 1] - knots[rows, k])
        below, above = u < levels[0], log_v < math.log(1 - levels[-1])
        scales = self.tail_scales(knots)
        low = knots[:, 0] - scales[0] * (math.log(levels[0]) - log_u)
        high = knots[:, -1] + scales[1] * (math.log(1 - levels[-1]) - log_v)
        y = self.bounded(np.where(above, high, np.where(below, low, y)), s)
        for limit, choose in ((s["low"], np.maximum), (s["high"], np.minimum), (s["least"], np.maximum)):   # rounding
            y = y if limit is None else choose(y, limit)
        return y * s["sign"]


def move(simulated: Conditional, real: Conditional, feature: dict, X_simulated, X_real, y, uniform):
    """Corrected values: the point of the data distribution with the same level as y has in simulation."""
    import numpy as np
    knots_s, spike_s = simulated.at(X_simulated)
    knots_d, spike_d = real.at(X_real)
    if feature["kind"] == "integer":
        y = y + uniform - 0.5
    if feature["kind"] != "spike":
        moved = real.value_at(simulated.level_of(y, knots_s), knots_d)
        if feature["kind"] != "integer":
            return moved
        moved = np.floor(moved + 0.5)
        moved = moved if feature["lower"] is None else np.maximum(moved, feature["lower"])
        return moved if feature["upper"] is None else np.minimum(moved, feature["upper"])
    at = y == feature["spike_at"]
    # log of 1 - F over spike and continuous part together; a row in the spike gets a random level inside it
    with np.errstate(divide="ignore", invalid="ignore"):
        log_v = np.where(at, np.log1p(-spike_s * uniform),
                         np.log1p(-spike_s) - np.logaddexp(0, simulated.level_of(y, knots_s)))
        stays = -np.expm1(log_v) < spike_d
        log_v = np.minimum(log_v - np.log1p(-spike_d), 0)
        z = np.log(-np.expm1(log_v)) - log_v
    moved = real.value_at(np.where(stays, 0, z), knots_d)
    return np.where(stays, feature["spike_at"], moved)


def spike_sign(feature: dict, *samples) -> int:
    """samples: columns of values. +1 when the spike is the smallest value, -1 when it is the largest; the same in every sample."""
    if feature["kind"] != "spike":
        return 1
    signs = {1 if (y >= feature["spike_at"]).all() else -1 for y in samples if (y != feature["spike_at"]).any()}
    if len(signs) > 1:
        raise InputError(f"feature {feature['name']!r}: the spike is at the lower edge in one sample and at the upper one in the other")
    return signs.pop() if signs else 1


def check_spike_side(path, chain, Y) -> None:
    """The other values must be on the side of the spike on which they were in the fit."""
    for k, (feature, (simulated, _)) in enumerate(zip(chain.config["features"], chain.links)):
        if feature["kind"] == "spike" and ((Y[:, k] - feature["spike_at"]) * simulated.state["sign"] < 0).any():
            raise InputError(f"{path}: {feature['name']!r} has values on the other side of its spike than the control sample")


class Chain:
    """The correction: for every feature the conditional distributions in simulation and in data."""

    def __init__(self, config: dict, links: list) -> None:
        self.config, self.links = config, links

    @classmethod
    def fit(cls, trees: Trees, config: dict, events: dict, target: dict, seed_numbers=(), counts=(None, None)):
        """counts: multiplicity of every row in a replica, or None for the main fit."""
        import numpy as np
        levels = np.linspace(OUTER_LEVEL, 1 - OUTER_LEVEL, config["quantile_levels"]).tolist()
        rng = random_numbers(config["seed"], "smear", *seed_numbers)
        # drawing with replacement halves the effective rows of a replica, which says nothing about the sample
        least = MIN_FIT_ROWS if counts[0] is None else MIN_FIT_ROWS / 5
        parts = []
        for sample, count in zip((events, target), counts):
            w = positive_weights(trees, np.column_stack([sample["C"], sample["Y"]]), sample["w"], count)
            chosen = w > 0
            parts.append((sample["C"][chosen], sample["Y"][chosen], w[chosen]))
            if effective_groups(w) < least:
                raise TooFewRows(f"{sample['path']}: {effective_groups(w):.0f} effective rows in the derivation half, {least:.0f} are needed")
        links = []
        for k, feature in enumerate(config["features"]):
            sign = spike_sign(feature, *(Y[:, k] for _, Y, _ in parts))
            half = 0.5 if feature["kind"] == "integer" else 0.0
            bounds = [None if b is None else b + shift for b, shift in ((feature["lower"], -half), (feature["upper"], half))]
            pair = []
            for C, Y, w in parts:
                y = Y[:, k] + (rng.uniform(-0.5, 0.5, len(Y)) if half else 0.0)
                before = Y[:, :k] if config["chained"] else Y[:, :0]
                try:
                    pair.append(Conditional.fit(trees, np.column_stack([C, before]), y, w, levels, bounds, sign, feature["spike_at"],
                                                least))
                except (InputError, TooFewRows) as exc:
                    raise type(exc)(f"feature {feature['name']!r}: {exc}") from None
            links.append(tuple(pair))
        return cls(config, links)

    def correct(self, C, Y, uniform):
        """Corrected features. uniform: rows by features, a random number in [0, 1) that belongs to the row."""
        import numpy as np
        result = np.empty_like(Y)
        for start in range(0, len(Y), CHUNK_ROWS):
            rows = slice(start, start + CHUNK_ROWS)
            done = np.empty((len(Y[rows]), 0))
            for k, (feature, (simulated, real)) in enumerate(zip(self.config["features"], self.links)):
                n = k if self.config["chained"] else 0
                moved = move(simulated, real, feature, np.column_stack([C[rows], Y[rows][:, :n]]), np.column_stack([C[rows], done[:, :n]]),
                             Y[rows][:, k], uniform[rows][:, k])
                done = np.column_stack([done, moved])
            result[rows] = done
        return result


def group_counts(sample: dict, rng):
    """Multiplicity of every row when whole groups are drawn with replacement."""
    import numpy as np
    groups, g = np.unique(sample["g"], return_inverse=True)
    return np.bincount(rng.integers(0, len(groups), len(groups)), minlength=len(groups))[g].astype(float)


# ---------------------------------------------------------------- where the correction is supported

class Domain:
    """Flags rows for which the correction extrapolates.

    Conditions: outside the range of either derivation sample, or farther from its rows than all but 0.1% of them are
    from each other (distance to the 10th neighbour, columns scaled by their interquartile range), which finds gaps.
    Features: outside the range of the simulated derivation rows; corrected values outside the range of the data. A spike is
    no part of a range: it is outside only when the derivation rows have none."""
    REASONS = ("condition-outside-range", "condition-in-sparse-region", "feature-outside-range", "corrected-outside-data-range")

    def __init__(self, state: dict, points: tuple) -> None:
        from scipy.spatial import cKDTree
        import numpy as np
        self.state, self.points = state, points
        self.trees = [cKDTree(p / np.array(state["scale"])) for p in points]

    @classmethod
    def fit(cls, features: list, events: dict, target: dict, rng):
        import numpy as np
        ranges = {"spike_at": [f["spike_at"] for f in features]}
        for side, sample in (("feature", events), ("data", target)):
            bodies = [y[y != f["spike_at"]] if f["kind"] == "spike" else y for f, y in zip(features, sample["Y"].T)]
            ranges.update({f"{side}_low": [float(y.min()) for y in bodies], f"{side}_high": [float(y.max()) for y in bodies],
                           f"{side}_has_spike": [len(b) < len(sample["Y"]) for b in bodies]})
            if side == "feature":
                ranges["feature_centre"] = [np.quantile(y, (0.05, 0.95)).tolist() for y in bodies]
        ranges["condition_centre"] = [np.quantile(c, (0.05, 0.95)).tolist() for c in events["C"].T]
        both = np.vstack([events["C"], target["C"]])
        scale = np.subtract(*np.quantile(both, (0.75, 0.25), axis=0))
        scale = np.where(scale > 0, scale, np.where(both.std(axis=0) > 0, both.std(axis=0), 1.0))
        points = tuple(s["C"][np.sort(rng.permutation(len(s["C"]))[:DOMAIN_ROWS])] for s in (events, target))
        state = {"scale": scale.tolist(), "neighbours": NEIGHBOURS, "quantile": DOMAIN_QUANTILE,
                 "condition_low": np.maximum(events["C"].min(axis=0), target["C"].min(axis=0)).tolist(),
                 "condition_high": np.minimum(events["C"].max(axis=0), target["C"].max(axis=0)).tolist(), **ranges}
        domain = cls(state, points)
        state["farthest"] = [float(np.quantile(tree.query(p / scale, NEIGHBOURS + 1)[0][:, -1], DOMAIN_QUANTILE))
                             for tree, p in zip(domain.trees, points)]
        return domain

    def flags(self, C, Y, corrected) -> dict:
        """{reason: one bool per row}."""
        import numpy as np
        s = {k: np.array(v) for k, v in self.state.items() if k != "spike_at"}
        spike = np.array([np.nan if v is None else v for v in self.state["spike_at"]])      # equal to nothing without a spike

        def beyond(values, side):
            return np.where(values == spike, ~s[f"{side}_has_spike"], (values < s[f"{side}_low"]) | (values > s[f"{side}_high"])).any(axis=1)
        far = np.zeros(len(C), dtype=bool)
        for tree, limit in zip(self.trees, self.state["farthest"]):
            far |= tree.query(C / s["scale"], NEIGHBOURS)[0][:, -1] > limit
        return dict(zip(self.REASONS, (((C < s["condition_low"]) | (C > s["condition_high"])).any(axis=1), far,
                                       beyond(Y, "feature"), beyond(corrected, "data"))))

    def marks(self, path, config: dict, C, Y) -> list:
        """Warnings for repeated values apart from the derivation rows."""
        s, notes = self.state, []
        for i, name in enumerate(config["conditioning"]):
            notes += mark_notes(path, name, repeated_marks(C[:, i], True, s["condition_centre"][i]))
        for k, feature in enumerate(config["features"]):
            body = Y[:, k][Y[:, k] != feature["spike_at"]] if feature["kind"] == "spike" else Y[:, k]
            notes += mark_notes(path, feature["name"], repeated_marks(body, feature["kind"] == "integer", s["feature_centre"][k],
                                                                      (s["feature_low"][k], s["feature_high"][k])))
        return notes


# ---------------------------------------------------------------- comparison and verdict

def largest_distance(xs, ws, xd, wd) -> float:
    """Largest |F_s - F_d| over all values, with signed weights."""
    import numpy as np
    x = np.concatenate([xs, xd])
    order = np.argsort(x, kind="stable")
    steps = np.cumsum(np.concatenate([ws / ws.sum(), -wd / wd.sum()])[order])
    last = np.append(x[order][1:] != x[order][:-1], True)
    return float(np.abs(steps[last]).max())


def block_codes(sample: dict, rng) -> tuple:
    """(block of every row, number of blocks): the groups, merged at random when there are many."""
    import numpy as np
    g = np.unique(sample["g"], return_inverse=True)[1]
    n = int(g.max()) + 1
    return (g, n) if n <= BLOCKS else (rng.permutation(n)[g] % BLOCKS, BLOCKS)


def distribution_influence(x, w, block, blocks: int, edges):
    """(F at the edges, influence of every block on it)."""
    import numpy as np
    cells = np.searchsorted(edges, x, side="left")
    sums = np.bincount(block * (len(edges) + 1) + cells, w, blocks * (len(edges) + 1)).reshape(blocks, -1)
    below = np.cumsum(sums, axis=1)[:, :-1]
    F = below.sum(axis=0) / w.sum()
    return F, (below - F * sums.sum(axis=1)[:, None]) / w.sum()


def correlation_influence(zi, zj, w, block, blocks: int):
    """(weighted correlation, influence of every block on it), or None when a column does not vary."""
    import numpy as np
    share = w / w.sum()
    zi, zj = zi - share @ zi, zj - share @ zj
    vi, vj = share @ zi ** 2, share @ zj ** 2
    if not (vi > 0 and vj > 0):
        return None
    zi, zj = zi / math.sqrt(vi), zj / math.sqrt(vj)
    rho = float(share @ (zi * zj))
    return np.array([rho]), np.bincount(block, share * (zi * zj - rho * (zi ** 2 + zj ** 2) / 2), blocks)[:, None]


def rank_scores(reference, x):
    """Mid-rank of x among the rows of the reference: the same increasing function for both samples."""
    import numpy as np
    ordered = np.sort(reference)
    return (np.searchsorted(ordered, x, "left") + np.searchsorted(ordered, x, "right")) / (2 * len(ordered))


def off_the_common_value(columns):
    """The rows in which every column differs from its most common value: the error of a distance rests on them, and that
    of a correlation on the rows in which both columns differ."""
    import numpy as np
    chosen = np.ones(len(columns[0]), dtype=bool)
    for values in columns:
        _, code, counts = np.unique(values, return_inverse=True, return_counts=True)
        chosen &= code != counts.argmax()
    return chosen


def too_few_carriers(parts: list, reason: str):
    """Why the error of an entry is not known well enough to close, or None. parts: (weights, groups) of each sample."""
    if min(effective_groups(w) for w, _ in parts) < MIN_CARRIERS:
        return reason
    return "too-few-groups-to-close" if min(round(effective_groups(w, g)) for w, g in parts) < MIN_GROUPS else None


def compare_samples(events: dict, target: dict, config: dict, background: float, seed_numbers=()) -> dict:
    """Distances of two samples with their bounds, and the verdict against the tolerances of the configuration.

    Upper bound of a distance: the largest |difference| + t * standard error over all points, a test at every point, so
    that "closes" is wrong in at most 1 - confidence_level of the cases. Lower bound: simultaneous over all points and
    entries, from Gaussian multipliers on the blocks, so that "does-not-close" has the same error rate."""
    import numpy as np
    from scipy import stats
    alpha, names = 1 - config["confidence_level"], [f["name"] for f in config["features"]]
    rng = random_numbers(config["seed"], "blocks", *seed_numbers)
    samples = (events, target)
    block = [block_codes(s, rng) for s in samples]
    noise = [rng.standard_normal((RESAMPLES, n)) for _, n in block]
    everywhere = [np.ones(len(s["w"]), dtype=bool) for s in samples]
    wanted = [("condition", "ks", (name,), None, [s["C"][:, i] for s in samples], everywhere) for i, name in enumerate(config["conditioning"])]
    selections = [(None, everywhere)]
    for name, edges in config["condition_bins"].items():
        i = config["conditioning"].index(name)
        for low, high in zip(edges, edges[1:]):
            inside = [(s["C"][:, i] >= low) & ((s["C"][:, i] < high) | ((high == edges[-1]) & (s["C"][:, i] == high))) for s in samples]
            selections.append(({"condition": name, "low": low, "high": high}, inside))
    for cut, masks in selections:
        wanted += [("feature", "ks", (name,), cut, [s["Y"][:, k] for s in samples], masks) for k, name in enumerate(names)]
    scores = [[rank_scores(target["Y"][:, k], s["Y"][:, k]) for k in range(len(names))] for s in samples]
    scores_c = [[rank_scores(target["C"][:, i], s["C"][:, i]) for i in range(len(config["conditioning"]))] for s in samples]
    for k, name in enumerate(names):
        others = [(names[j], [s[j] for s in scores]) for j in range(k)] + \
                 [(c, [s[i] for s in scores_c]) for i, c in enumerate(config["conditioning"])]
        wanted += [("feature", "correlation", (other, name), None, [(z[0], s[k]), (z[1], t[k])], everywhere)
                   for other, z in others for s, t in [scores]]
    for cut in config["cuts"]:
        above, below = cut.get("above", {}), cut.get("below", {})
        fails = [np.any([s["Y"][:, names.index(n)] <= v for n, v in above.items()] + [s["Y"][:, names.index(n)] >= v for n, v in below.items()],
                        axis=0).astype(float) for s in samples]
        wanted.append(("feature", "cut", tuple(dict.fromkeys([*above, *below])), cut, fails, everywhere))
    entries, spreads = [], []
    for of, statistic, columns, cut, values, masks in wanted:
        entry = {"of": of, "statistic": statistic, "columns": list(columns), "selection": cut, "value": None, "standard_error": None,
                 "lower": None, "upper": None, "tolerance": cut["tolerance"] if statistic == "cut" else config["tolerances"][statistic], "state": UNDECIDED, "reason": None}
        entries.append(entry)
        w = [s["w"][m] for s, m in zip(samples, masks)]
        effective = [effective_groups(v, s["g"][m]) for v, s, m in zip(w, samples, masks)]
        entry["effective_groups"] = {"events": effective[0], "target": effective[1]}
        if min(effective) < MIN_GROUPS:
            entry["reason"] = "too-few-effective-groups"
            continue
        degrees = min(effective)
        if statistic == "cut":          # the share of rows with the value 0: they pass
            found = [distribution_influence(v, u, b, n, np.zeros(1)) for v, u, (b, n) in zip(values, w, block)]
            exact = abs(float(found[0][0][0] - found[1][0][0]))
            entry["efficiency"] = {side: float(f[0][0]) for side, f in zip(("events", "target"), found)}
            for side, reason in ((0, "too-few-rows-pass-the-cut"), (1, "too-few-rows-fail-the-cut")):
                parts = [(u[v == side], s["g"][v == side]) for v, u, s in zip(values, w, samples)]
                degrees = max(min(degrees, *(effective_groups(*part) for part in parts)), 2)
                entry["reason"] = entry["reason"] or too_few_carriers(parts, reason)
        elif statistic == "ks":
            x = [v[m] for v, m in zip(values, masks)]
            pooled = np.sort(np.concatenate(x))
            edges = np.unique(pooled[np.linspace(0, len(pooled) - 1, CELLS).astype(int)])
            found = [distribution_influence(v, u, b[m], n, edges) for v, u, m, (b, n) in zip(x, w, masks, block)]
            exact = largest_distance(x[0], w[0], x[1], w[1])
        else:
            found = [correlation_influence(*pair, s["w"], b, n) for pair, s, (b, n) in zip(values, samples, block)]
            if None in found:
                entry["reason"] = "a-column-does-not-vary"
                continue
            exact = abs(float(found[0][0][0] - found[1][0][0]))
        if statistic != "cut":
            off = [off_the_common_value(x if statistic == "correlation" else (x[m],)) for x, m in zip(values, masks)]
            parts = [(v[o], s["g"][m][o]) for v, o, s, m in zip(w, off, samples, masks)]
            entry["reason"] = too_few_carriers(parts, "too-few-rows-off-the-most-common-value")
        difference = np.abs(found[0][0] - found[1][0])
        error = np.sqrt(sum(n / (n - 1) * (influence ** 2).sum(axis=0) for (_, n), (_, influence) in zip(block, found)))
        t = float(stats.t.ppf(1 - alpha, degrees - 1))
        sup = np.abs(noise[0] @ found[0][1] - noise[1] @ found[1][1]).max(axis=1) * t / stats.norm.ppf(1 - alpha)
        bias = background if statistic != "correlation" else 0.0
        # the errors are known at the edges only; what the exact distance has beyond them is added to the bound
        upper = float((difference + t * error).max()) + max(exact - float(difference.max()), 0.0) + bias
        entry.update(value=exact, standard_error=float(error.max()), upper=upper, lower=exact - bias)
        spreads.append((entry, sup, float(np.median(sup))))
    if spreads:
        studentized = np.max([sup / middle if middle > 0 else np.zeros(RESAMPLES) for _, sup, middle in spreads], axis=0)
        factor = float(np.quantile(studentized, 1 - alpha))
        for entry, _, middle in spreads:
            entry["lower"] = max(entry["lower"] - factor * middle, 0.0)
            entry["state"] = CLOSES if entry["upper"] < entry["tolerance"] and not entry["reason"] else OPEN if entry["lower"] > entry["tolerance"] else UNDECIDED
    states = {of: [e["state"] for e in entries if e["of"] == of] for of in ("condition", "feature")}
    reason = blocking = None
    if OPEN in states["condition"]:
        verdict, reason = UNDECIDED, "conditions-differ"
    elif OPEN in states["feature"]:
        verdict = OPEN
    elif set(states["feature"]) == {CLOSES}:
        verdict = CLOSES
    else:
        verdict = UNDECIDED
        blocking = next((e for e in entries if e["of"] == "feature" and e["reason"]), None)
        reason = blocking["reason"] if blocking else "errors-too-large-for-the-tolerances"
    largest = {key: max((e["value"] for e in entries if e["of"] == "feature" and e["statistic"] == key and e["value"] is not None),
                        default=None) for key in ("ks", "correlation", "cut")}
    where = blocking and {key: blocking[key] for key in ("statistic", "columns", "selection")}
    return {"verdict": verdict, "reason": reason, "reason_entry": where, "largest_ks": largest["ks"], "largest_correlation_difference": largest["correlation"],
            "largest_cut_difference": largest["cut"],
            "rows": {"events": len(events["w"]), "target": len(target["w"])}, "entries": entries}


def matching_weights(trees: Trees, train: tuple, judged: dict):
    """Weights that bring the conditions of simulated rows to those of data: the odds of a classifier of other rows."""
    import numpy as np
    events, target = train
    C = np.vstack([events["C"], target["C"]])
    centre, spread = C.mean(axis=0), C.std(axis=0)
    spread = np.where(spread > 0, spread, 1)
    w = np.concatenate([mean_one(positive_weights(trees, s["C"], s["w"])) * len(C) / (2 * len(s["w"])) for s in (events, target)])
    label = np.repeat([0.0, 1.0], [len(events["w"]), len(target["w"])])
    booster = trees.fit((C - centre) / spread, label, w, "binary:logistic", base_score=0.5)
    share = np.clip(trees.predict(booster, (judged["C"] - centre) / spread), 1e-6, 1 - 1e-6)
    return share / (1 - share)


def split_test_record(events: dict, target: dict, config: dict) -> dict:
    """The split test of domain_shift_report.py on conditions and features; reported, never part of the verdict."""
    import numpy as np
    try:
        from domain_shift_report import _group_codes, split_test
    except ImportError:
        return {"status": "not-run", "reason": "not-available"}
    if (events["w"] < 0).any() or (target["w"] < 0).any():
        return {"status": "not-run", "reason": "negative-weights"}
    group, same_kind = config["group_column"], config["same_group_kind"]
    grouped = events["grouped"] and target["grouped"]
    if same_kind is None:
        same_kind = group["events"] == group["target"]
    if grouped and same_kind:
        try:
            for sample in (events, target):
                _group_codes(sample["labels"], f"{sample['path']}: group_column")
        except ValueError as exc:  # an empty or nan label cannot be compared between the samples
            if config["same_group_kind"]:
                raise InputError(f"same_group_kind: {exc}") from None
            same_kind = False
    # a label in both samples means one group only for groups of one kind; the codes of two samples never do
    labels = [s["labels" if grouped and same_kind else "g"] if s["grouped"] else None for s in (events, target)]
    result = split_test(np.column_stack([events["C"], events["Y"]]), events["w"], labels[0],
                        np.column_stack([target["C"], target["Y"]]), target["w"], labels[1],
                        alpha=1 - config["confidence_level"], seed=config["seed"], classifier=config["classifier"], same_group_kind=same_kind)
    return {**result, "same_group_kind": same_kind if grouped else None}


def judge(trees: Trees, chain: Chain, replicas: list, domain: Domain, events: dict, target: dict, train, background: float, number: int) -> dict:
    """Closure of one sample. train: the pair of tables for the matching of the conditions, or None: each half of the sample
    is weighted by a classifier of the other half."""
    import numpy as np
    config = chain.config
    before = effective_groups(events["w"])
    if config["match_conditions"]:
        factor = np.empty(len(events["w"]))
        if train is not None:
            factor[:] = matching_weights(trees, train, events)
        else:
            rng = random_numbers(config["seed"], "cross", number)
            parts = [halves(s, rng) for s in (events, target)]
            for side in (True, False):
                other = tuple(take(s, p != side) for s, p in zip((events, target), parts))
                chosen = parts[0] == side
                factor[chosen] = matching_weights(trees, other, take(events, chosen))
        events = {**events, "w": events["w"] * factor}
        if not events["w"].sum() > 0:
            raise InputError(f"{events['path']}: the weights that match the conditions have no positive sum")
    uniform = random_numbers(config["seed"], "smear", 1_000_000 + number).random(events["Y"].shape)
    corrected = {**events, "Y": chain.correct(events["C"], events["Y"], uniform)}
    flags = domain.flags(events["C"], events["Y"], corrected["Y"])
    result = compare_samples(corrected, target, config, background, (number, 1))
    result["split_test"] = split_test_record(corrected, target, config)
    first = compare_samples(events, target, config, background, (number, 0))
    result["before_correction"] = {**{k: first[k] for k in ("verdict", "reason", "largest_ks", "largest_correlation_difference",
                                                                              "largest_cut_difference")},
                                   "split_test": split_test_record(events, target, config)}
    result["matching_of_conditions"] = {"used": config["match_conditions"], "effective_rows_before": before,
                                        "effective_rows_after": effective_groups(events["w"])}
    result["target_background_fraction"] = background
    result["out_of_domain"] = {"share": float(np.any(list(flags.values()), axis=0).mean()), "rows": {k: int(v.sum()) for k, v in flags.items()}}
    shift = corrected["Y"] - events["Y"]
    result["change_of_values"] = {f["name"]: {"mean": float(shift[:, k].mean()), "rms": float(np.sqrt((shift[:, k] ** 2).mean()))}
                                  for k, f in enumerate(config["features"])}
    result["replicas"] = None
    if replicas:
        moved = np.stack([r.correct(events["C"], events["Y"], uniform) for r in replicas])
        spread = moved.std(axis=0, ddof=1)
        distances = [[largest_distance(m[:, k], events["w"], target["Y"][:, k], target["w"]) for m in moved] for k in range(moved.shape[2])]
        result["replicas"] = {f["name"]: {"rms_spread_per_row": float(np.sqrt((spread[:, k] ** 2).mean())), "largest_ks_of_a_replica": max(distances[k])}
                              for k, f in enumerate(config["features"])}
    return result


def shared_rows(first: dict, second: dict) -> float:
    """Share of the rows of the second table whose conditions and features are those of a row of the first, in single
    precision, so that a copy stored with fewer digits is found."""
    import numpy as np
    with np.errstate(over="ignore"):
        known, asked = ({row.tobytes() for row in np.column_stack([s["C"], s["Y"]]).astype(np.float32) + np.float32(0)} for s in (first, second))
    return len(known & asked) / len(asked)


# ---------------------------------------------------------------- outputs

def digest(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


def file_digest(path) -> str:
    with open(path, "rb") as handle:
        return "sha256:" + hashlib.file_digest(handle, "sha256").hexdigest()


def write_json(path: Path, document: dict) -> None:
    path.write_text(json.dumps(document, indent=1, allow_nan=False) + "\n", encoding="utf-8")


def save_correction(folder: Path, chains: list, domain: Domain, record: dict) -> None:
    import numpy as np
    folder.mkdir()
    files, described = {}, []

    def keep(name: str, booster):
        content = bytes(booster.save_raw("json"))
        (folder / name).write_bytes(content)
        files[name] = digest(content)
        return name
    for number, chain in enumerate(chains):
        links = []
        for feature, pair in zip(range(len(chain.links)), chain.links):
            links.append([{"state": c.state, "quantiles": keep(f"c{number:03d}_f{feature:03d}_{side}_quantiles.json", c.quantiles),
                           "spike": None if c.spike is None else keep(f"c{number:03d}_f{feature:03d}_{side}_spike.json", c.spike)}
                          for side, c in zip(("events", "target"), pair)])
        described.append(links)
    np.savez(folder / "domain.npz", events=domain.points[0], target=domain.points[1])
    files["domain.npz"] = file_digest(folder / "domain.npz")
    document = {"format": FORMAT, **record, "domain": domain.state, "chains": described, "files": files}
    write_json(folder / "correction.json", {**document, "content_sha256": content_digest(document)})


def content_digest(document: dict) -> str:
    return digest(json.dumps(document, sort_keys=True).encode())


def load_correction(folder: Path, threads: int) -> tuple[list, Domain, dict]:
    """(chains, domain, record). Every file must have its recorded hash."""
    import numpy as np
    record = read_json_object(folder / "correction.json")
    if record.get("format") != FORMAT:
        raise InputError(f"{folder}: correction.json has no format {FORMAT}")
    if record.pop("content_sha256", None) != content_digest(record):
        raise InputError(f"{folder}: correction.json was changed after it was written")
    try:
        contents = {}
        for name, wanted in record["files"].items():
            if Path(name).name != name:
                raise InputError(f"{folder}: {name!r} is no file name")
            contents[name] = existing_file(folder / name).read_bytes()
            if digest(contents[name]) != wanted:
                raise InputError(f"{folder / name}: the file does not have the recorded hash")
        config = check_config(record["config"])[0]
        trees = Trees(config, threads)
        chains = []
        for links in record["chains"]:
            if len(links) != len(config["features"]):
                raise InputError(f"{folder}: a chain does not have one link per feature")
            chains.append(Chain(config, [tuple(Conditional(trees, c["state"], trees.load(contents[c["quantiles"]]),
                                                           None if c["spike"] is None else trees.load(contents[c["spike"]])) for c in pair)
                                         for pair in links]))
        with np.load(folder / "domain.npz", allow_pickle=False) as points:
            domain = Domain(record["domain"], (points["events"], points["target"]))
        for key in ("status", "verdict", "status_labels", "status_label"):
            record[key]
        [(i["side"], i["sha256"]) for i in record["inputs"]]
        exit_code(record["status"])
        # every part must work together on rows that the correction knows
        s, C = domain.state, domain.points[0][:20]
        Y = np.tile([max(f["spike_at"], low) if f["kind"] == "spike" else low for f, low in zip(config["features"], s["feature_low"])], (len(C), 1))
        for chain in chains:
            corrected = chain.correct(C, Y, np.full(Y.shape, 0.5))
            if not np.isfinite(corrected).all():
                raise ValueError("a corrected value is not finite")
        domain.flags(C, Y, corrected)
        domain.marks(folder, config, C, Y)
    except InputError:
        raise
    except Exception as exc:  # a record with fitting hashes that this version can not read
        raise InputError(f"{folder}: damaged correction ({type(exc).__name__}: {exc})") from None
    if not chains or record["status"] not in ("ok", "failed", "incomplete"):
        raise InputError(f"{folder}: damaged correction (no chain, or an unknown status)")
    return chains, domain, record


def uniform_of_rows(path, table: dict, config: dict):
    """One number in [0, 1) per row and feature from the id of the row; zeros for continuous features."""
    import numpy as np
    rows = len(table[config["conditioning"][0]])
    uniform = np.zeros((rows, len(config["features"])))
    if all(f["kind"] == "continuous" for f in config["features"]):
        return uniform
    try:
        keys = [fold_rules.event_key(parts) for parts in zip(*(fold_rules.key_form(table[c])[1] for c in config["id_column"]))]
    except ValueError as exc:
        raise InputError(f"{path}: id_column: {exc}") from None
    if len(set(keys)) != len(keys):
        raise InputError(f"{path}: {len(keys) - len(set(keys))} row(s) repeat an id; id_column must name one row, for example "
                         '["event", "photon"], because the random numbers of spike and integer features follow it')
    for k, feature in enumerate(config["features"]):
        if feature["kind"] != "continuous":
            salt = f"{config['seed']}:{feature['name']}"
            uniform[:, k] = [fold_rules.group_fraction(key, salt) for key in keys]
    return uniform


class Application:
    """One simulated table to be corrected: read and checked before anything is written."""

    def __init__(self, path, config: dict, keep) -> None:
        self.path, self.config, self.keep = existing_file(path), config, keep
        self.suffix = ".npz" if self.path.suffix == ".npz" else ".csv"
        names = [f["name"] for f in config["features"]]
        try:
            present = table_reader.table_columns(self.path)
        except table_reader.TableError as exc:
            raise InputError(str(exc)) from None
        self.columns = present if keep is None else list(dict.fromkeys([*keep, *names]))
        self.added = [f"{n}_uncorrected" for n in names] + ["correction_out_of_domain"]
        clash = sorted(set(self.columns) & set(self.added))
        if clash:
            raise InputError(f"{path}: the column(s) {clash} exist already; was this table corrected before?")
        self.read()

    def read(self) -> tuple:
        """(columns as stored, C, Y, uniform)."""
        import numpy as np
        config = self.config
        names, ids = [f["name"] for f in config["features"]], config["id_column"] or []
        numbers = read_columns(self.path, [*config["conditioning"], *names])
        others = [c for c in self.columns if c not in names]
        stored = read_columns(self.path, [*others, *ids], as_stored=[*others, *ids]) if others or ids else {}
        if self.suffix == ".csv":
            wide = [c for c in others if stored[c].ndim != 1 or stored[c].dtype == object]
            if wide:
                raise InputError(f"{self.path}: column(s) {wide} have more than one entry per row and can not go into a CSV file; "
                                 "choose the others with --keep-columns")
        C = stack_numbers(self.path, numbers, config["conditioning"])
        Y = prepare_features(self.path, config, stack_numbers(self.path, numbers, names))
        if not len(Y):
            raise InputError(f"{self.path}: no rows")
        return stored, C, Y, uniform_of_rows(self.path, {**numbers, **stored}, config)

    def write(self, folder: Path, chains: list, domain: Domain, record: dict) -> dict:
        import numpy as np
        stored, C, Y, uniform = self.read()
        check_spike_side(self.path, chains[0], Y)
        names = [f["name"] for f in self.config["features"]]
        written = []
        for number, chain in enumerate(chains):
            corrected = chain.correct(C, Y, uniform)
            if not np.isfinite(corrected).all():
                raise InputError(f"{self.path}: a corrected value is not finite; the input is far outside the control sample")
            columns = {c: corrected[:, names.index(c)] if c in names else stored[c] for c in self.columns}
            if number == 0:
                flags = domain.flags(C, Y, corrected)
                outside = np.any(list(flags.values()), axis=0)
                columns.update({f"{n}_uncorrected": Y[:, k] for k, n in enumerate(names)}, correction_out_of_domain=outside.astype(np.int8))
            path = folder / f"{self.path.stem}.corrected{f'.r{number:02d}' if number else ''}{self.suffix}"
            if self.suffix == ".npz":
                np.savez(path, **columns)
            else:
                write_csv(path, columns)
            written.append({"file": path.name, "replica": number or None, "sha256": file_digest(path)})
        summary = {"input": str(self.path), "marks": domain.marks(self.path, self.config, C, Y), "input_sha256": file_digest(self.path), "rows": len(Y), "files": written,
                   "out_of_domain": {"share": float(outside.mean()), "rows": {k: int(v.sum()) for k, v in flags.items()}}}
        write_json(folder / f"{self.path.stem}.corrected{self.suffix}.json", {**record, **summary})
        return summary


def write_csv(path: Path, columns: dict) -> None:
    """CSV with the shortest text that gives back the same number."""
    import csv
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(zip(*(values.tolist() for values in columns.values())))


def finish(folder: Path, out_dir: Path) -> None:
    """Move the finished folder to its place, in one step."""
    try:
        os.chmod(folder, 0o777 & ~current_umask())
        os.replace(folder, out_dir)
    except OSError as exc:
        raise InputError(f"cannot write {out_dir}: {exc}") from None


def current_umask() -> int:
    mask = os.umask(0)
    os.umask(mask)
    return mask


# ---------------------------------------------------------------- runs

def refuse_data(paths, data_hashes: set) -> None:
    for path in paths:
        if file_digest(existing_file(path)) in data_hashes:
            raise InputError(f"{path} is a table of data of this correction. Data are never corrected: the correction maps simulation to data, "
                             "and applied to data it would shift them away from it")


def applications(paths, config: dict, keep) -> list:
    found = [Application(p, config, keep) for p in paths]
    names = [f"{a.path.stem}{a.suffix}" for a in found]
    if len(set(names)) != len(names):
        raise InputError("two --apply tables would have the same output name; give them different file names or use two calls")
    return found


def fit_and_judge(args, config: dict, notes: list) -> tuple:
    """(chains, domain, report without inputs)."""
    base = Path(args.config).resolve().parent
    files = {("control", "events"): Path(args.events), ("control", "target"): Path(args.target)}
    files.update({("validation", side): base / config["validation"][side] for side in ("events", "target")})
    hashes = {key: file_digest(existing_file(path)) for key, path in files.items()}
    if len(set(hashes.values())) < 4:
        same = [" ".join(k) for k, v in hashes.items() if list(hashes.values()).count(v) > 1]
        raise InputError(f"the tables of {same} have the same content; control and validation, simulation and data must differ")
    samples = {key: read_sample(path, key[1], config) for key, path in files.items()}
    for sample in samples.values():
        for k, feature in enumerate(config["features"]):
            body = sample["Y"][:, k][sample["Y"][:, k] != feature["spike_at"]] if feature["kind"] == "spike" else sample["Y"][:, k]
            notes += mark_notes(sample["path"], feature["name"], repeated_marks(body, feature["kind"] == "integer"))
        for i, name in enumerate(config["conditioning"]):
            notes += mark_notes(sample["path"], name, repeated_marks(sample["C"][:, i], True))
    parts = {}
    for number, side in enumerate(("events", "target")):
        sample = samples["control", side]
        first = halves(sample, random_numbers(config["seed"], "halves", number))
        parts[side] = take(sample, first), take(sample, ~first)
        derivation, closure = parts[side]
        if not len(closure["w"]) or not derivation["w"].sum() > 0 or not closure["w"].sum() > 0:
            raise TooFewRows(f"{sample['path']}: a half of the groups has no rows or no positive sum of weights")
        rows = effective_groups(derivation["w"])
        if rows < MIN_FIT_ROWS:
            raise TooFewRows(f"{sample['path']}: {rows:.0f} effective rows in the derivation half, {MIN_FIT_ROWS} are needed")
        validation = samples["validation", side]
        share = shared_rows(derivation, validation)
        if share > SHARED_SHARE:
            raise InputError(f"{validation['path']}: {share:.1%} of the rows are rows of the control sample that the correction is fitted to; "
                             "the validation sample must be independent")
        if sample["ids"] and validation["ids"]:
            same = len(sample["ids"] & validation["ids"]) / len(validation["ids"])
            if same > SHARED_SHARE:
                notes.append(f"validation, {side}: {same:.0%} of the ids occur in the control sample as well. If they name the same events, the "
                             "validation sample is not independent")
        if share:
            notes.append(f"validation, {side}: {share:.2%} of the rows are equal to rows of the derivation half")
        if sample["grouped"]:
            known = set(sample["labels"].tolist()) & set(validation["labels"].tolist())
            if known and side == "target":
                notes.append(f"{len(known)} group(s) of the data occur in the control and in the validation sample; what these groups have in "
                             "common (a run condition) is not tested independently")
    trees = Trees(config, args.threads)
    events, target = parts["events"][0], parts["target"][0]
    chains = [Chain.fit(trees, config, events, target)]
    for number in range(1, config["replicas"] + 1):
        rng = random_numbers(config["seed"], "replicas", number)
        chains.append(Chain.fit(trees, config, events, target, (number,), tuple(group_counts(s, rng) for s in (events, target))))
    for side in ("events", "target"):
        check_spike_side(samples["validation", side]["path"], chains[0], samples["validation", side]["Y"])
        check_spike_side(samples["control", side]["path"], chains[0], samples["control", side]["Y"])
    domain = Domain.fit(config["features"], events, target, random_numbers(config["seed"], "domain"))
    fraction = config["target_background_fraction"] or {"control": 0.0, "validation": 0.0}
    closure = judge(trees, chains[0], chains[1:], domain, parts["events"][1], parts["target"][1], (events, target), fraction["control"], 0)
    validation = judge(trees, chains[0], chains[1:], domain, samples["validation", "events"], samples["validation", "target"], None,
                       fraction["validation"], 1)
    validation["description"] = config["validation"]["description"]
    verdicts = {closure["verdict"], validation["verdict"]}
    verdict = OPEN if OPEN in verdicts else UNDECIDED if UNDECIDED in verdicts else CLOSES
    inputs = [{"sample": key[0], "side": key[1], "file": str(files[key]), "sha256": hashes[key], "rows": len(samples[key]["w"]),
               "groups": len(set(samples[key]["g"].tolist())), "effective_rows": effective_groups(samples[key]["w"])} for key in files]
    if config["target_background_fraction"] is None:
        notes.append("target_background_fraction is not declared: background in the data is taken as zero, and a correction towards "
                     "contaminated data closes on data with the same contamination")
    if not config["replicas"]:
        notes.append("replicas is 0: the statistical uncertainty of the correction is not given")
    for name, result in (("control", closure), ("validation", validation)):
        if result["out_of_domain"]["share"] > 0.05:
            notes.append(f"{name}: {result['out_of_domain']['share']:.0%} of the simulated rows are outside the domain of the correction")
        if result["split_test"]["status"] != "ok":
            notes.append(f"{name}: the split test did not run ({result['split_test']['reason']}); classifier has no effect")
        if result["reason"] == "conditions-differ":
            notes.append(f"{name}: simulation and data differ in the conditions beyond the tolerance, so a difference of the features can not "
                         "be assigned to the correction")
    return chains, domain, {"verdict": verdict, "control": closure, "validation": validation, "inputs": inputs}


def check_out_dir(path: str) -> Path:
    out_dir = Path(path)
    if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
        raise InputError(f"{out_dir} exists and is not an empty folder; nothing is overwritten")
    parent = out_dir.resolve().parent
    while not parent.exists():
        parent = parent.parent
    if not parent.is_dir() or not os.access(parent, os.W_OK):
        raise InputError(f"cannot write {out_dir}")
    return out_dir


def run(args) -> tuple[str, dict]:
    if args.threads < 1:
        raise InputError("--threads must be at least 1")
    given = [name for name in ("events", "target", "config") if getattr(args, name) is not None]
    if args.correction is None:
        if len(given) < 3:
            raise InputError("a fit needs --events, --target and --config; a stored correction needs --correction and --apply")
        for path in (args.events, args.target, args.config):
            existing_file(path)
    elif given or not args.apply:
        raise InputError("--correction needs --apply and takes no --events, --target or --config")
    if args.keep_columns is not None and not args.apply:
        raise InputError("--keep-columns is about the tables of --apply, and there are none")
    out_dir = check_out_dir(args.out_dir)
    keep = None if args.keep_columns is None else [c.strip() for c in args.keep_columns.split(",") if c.strip()]
    if args.correction is None:
        config, defaults = check_config(read_json_object(args.config))
    try:
        import numpy  # noqa: F401
        import scipy  # noqa: F401
        import xgboost
    except ImportError as exc:
        return "missing-dependency", {"error": f"{exc.name} is not installed", "install": INSTALL}
    notes: list[str] = []
    if args.correction is not None:
        folder = Path(args.correction)
        chains, domain, record = load_correction(folder, args.threads)
        refuse_data(args.apply, {i["sha256"] for i in record["inputs"] if i["side"] == "target"})
        status, labels = record["status"], sorted({*record["status_labels"], args.status})
        report = {"verdict": record["verdict"], "correction": {"folder": str(folder), "sha256": file_digest(folder / "correction.json")}}
        if record["verdict"] != CLOSES:
            notes.append(f"the stored correction has the verdict {record['verdict']}")
        tables = applications(args.apply, chains[0].config, keep)
    else:
        base = Path(args.config).resolve().parent
        refuse_data(args.apply or [], {file_digest(existing_file(p)) for p in (args.target, base / config["validation"]["target"])})
        tables = applications(args.apply or [], config, keep)
        chains, domain, report = fit_and_judge(args, config, notes)
        status = {CLOSES: "ok", OPEN: "failed", UNDECIDED: "incomplete"}[report["verdict"]]
        labels = sorted(set(artifact_labels(status, [args.status])))
        report.update(defaults_used=defaults, config=config, versions={"xgboost": xgboost.__version__, "threads": args.threads})
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    working = Path(tempfile.mkdtemp(prefix=".correct_inputs_", dir=out_dir.resolve().parent))
    try:
        marks = {"status": status, "verdict": report["verdict"], "status_label": args.status, "status_labels": labels}
        if args.correction is None:
            save_correction(working / "correction", chains, domain, {**marks, "config": config, "inputs": report["inputs"],
                                                                     "versions": report["versions"]})
            report["correction"] = {"folder": "correction", "sha256": file_digest(working / "correction" / "correction.json")}
        report["applied"] = [t.write(working, chains, domain, {**marks, "correction_sha256": report["correction"]["sha256"]}) for t in tables]
        for table in report["applied"]:
            notes += table["marks"]
            if table["out_of_domain"]["share"] > 0.05:
                notes.append(f"{table['input']}: {table['out_of_domain']['share']:.0%} of the rows are outside the domain of the correction")
        report["warnings"] = notes
        if args.correction is None:
            write_json(working / "closure_report.json", {**marks, **report})
        finish(working, out_dir)
    finally:
        shutil.rmtree(working, ignore_errors=True)
    if args.correction is None:
        brief = ("verdict", "reason", "reason_entry", "largest_ks", "largest_correlation_difference", "largest_cut_difference")
        report = {"verdict": report["verdict"], **{s: {**{k: report[s][k] for k in brief}, "out_of_domain": report[s]["out_of_domain"]["share"]}
                                                    for s in ("control", "validation")},
                  "applied": report["applied"], "correction": report["correction"], "warnings": notes, "report": "closure_report.json"}
    return status, {**report, "status_labels": labels, "out_dir": str(out_dir)}


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("--events", metavar="FILE", help="simulated control sample: the table whose features are corrected")
    parser.add_argument("--target", metavar="FILE", help="control sample in data")
    parser.add_argument("--config", metavar="FILE", help="JSON: features in their order, conditioning variables, validation sample")
    parser.add_argument("--out-dir", required=True, help="folder for the correction and the closure report")
    parser.add_argument("--apply", nargs="+", metavar="FILE", help="simulated tables to be corrected (never data)")
    parser.add_argument("--correction", metavar="PATH", help="folder of a stored correction, in place of a fit")
    parser.add_argument("--keep-columns", metavar="A,B", help="columns of the --apply tables to write (default all); the features always")
    parser.add_argument("--threads", type=int, default=1, metavar="N", help="threads of xgboost (default 1)")
    add_status_argument(parser)
    args = parser.parse_args(argv)
    try:
        status, report = run(args)
    except InputError as exc:
        status, report = "rejected", {"error": str(exc)}
    except TooFewRows as exc:
        status, report = "incomplete", {"verdict": UNDECIDED, "reason": "too-few-rows", "detail": str(exc)}
    except table_reader.MissingDependency as exc:
        status, report = "missing-dependency", {"error": str(exc), "install": exc.install}
    except Exception as exc:  # exit 1 is kept for does-not-close
        import traceback
        place = traceback.extract_tb(exc.__traceback__)[-1]
        status, report = "rejected", {"error": f"unexpected {type(exc).__name__}: {exc} ({Path(place.filename).name}, line {place.lineno})"}
    print(json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False))
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())

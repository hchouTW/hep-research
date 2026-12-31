#!/usr/bin/env python3
"""Compare the scores of a model with those of its quantized version, event by event.

Purpose: how far the scores move, how many events change their decision at each threshold, how the efficiency and the
rejection change per bin, which efficiencies the few distinct scores can reach, and how many scores are clipped by the
number format; judged against declared tolerances. No tolerance has a default: without one the call is rejected.
Method: <plugin root>/skills/hep-ml/references/ml-analysis-validation-and-deployment.md, "Comparing a quantized model"

Input: two tables (CSV, .npz, Parquet, ROOT) with one row per event and the columns id and score, in any order. A scored
sample of apply_bdt.py or assets/inference.py is checked against its sidecar <file>.json. The ids must be the same set.
Label, weight, group and bin columns are read from either file; where both have one, the values must agree.

--tolerances FILE is a JSON object:
  tolerances       list, at least one: {"quantity": ..., "limit": x}, or "minimum" and/or "maximum" for a change; optional
                   "class", "thresholds" (names; default all), "bins": "everywhere" (default: the whole sample and every
                   bin), "overall" or "each". Quantities:
                     largest_difference            of |quantized - reference|, in these events only (limit 0: bit-exact)
                     difference_quantile           needs "probability", for example 0.99
                     migrated_fraction             share of the events (by |weight|) whose decision changes
                     efficiency_change             quantized - reference, absolute
                     relative_efficiency_change    quantized / reference - 1
                     relative_rejection_change     the same for 1 / efficiency
                     clipped_fraction              reference beyond the range by more than one step, whatever was stored
                                                   (saturated, wrapped, set to zero); needs number_format
                   The two on differences count every event once; the others use the weights
  thresholds       list: {"name": n, "cut": c} with a number or one per bin, and "quantized_cut" if that model has another
                   cut; or a target for which each model gets its own cut: {"name": n, "class": c, "efficiency": e,
                   "reach": "at-least" or "at-most", "per_bin": false}. An event passes with score >= cut
  label_column, classes    {"name": [labels]}; default {"signal": ["1"], "background": ["0"]}. "all" is every event
  other_labels     labels to leave out. A label that is named nowhere is refused
  weight_column    signed weights; default: every event counts 1
  group_column     events with one value are correlated and are one entry of every uncertainty; default: each event
  bins             {"column": name, "edges": [...]}
  number_format    of the quantized score: {"total_bits": W, "integer_bits": I, "signed": true}, as ap_fixed<W,I>, or
                   {"minimum": a, "maximum": b, "step": q}
  quantized_unit   the quantized score is stored as a count of this unit, for example 0.0009765625; default 1
  reference_transform, quantized_transform    "sigmoid" when the file holds logits and the comparison is to be made on the
                   probability (the number format then refers to the logit); default "none"
  score_column     default "score"; missing_score: "refuse" (default) or "leave-out"
  empty_bins       "inconclusive" (default) or "leave-out": the verdict then does not cover them
  confidence_level (0.95, one-sided), list_efficiencies (50)

Uncertainties are those of a difference between two models on the same events: only events whose decision changes
contribute. Zero migrated events have an upper limit, not a zero error, and so has every layer of weights (a factor of 2
wide) without one: a few heavy events, or whole groups, widen the interval even when none of them migrated. Weights that
the sample does not contain are not covered. For a target the interval holds for every pair of cuts that these events do not
exclude; it is conservative. It needs 10 times the largest weight of the target class on each side of the cut.
The upper limit of relative_efficiency_change is slightly low when the efficiency more than doubles: with 300 events and an
efficiency that rises from about 0.3 to 0.8 it missed the truth in 8% of 1,500 toys (5% intended); up to 40% change it holds.
pass: the interval lies inside the tolerance in every cell (class and bin). fail: in one cell it lies outside, at a level
corrected for the number of cells. Otherwise the verdict is inconclusive, with the reason.

Output: one JSON object on stdout with "status", "status_label" (--status, default unvalidated) and "verdict". Nothing is
written. Exit codes: 0 pass; 1 fail; 2 bad input; 3 inconclusive ("status": "incomplete"), or NumPy or SciPy missing.
Run: python3 <plugin root>/skills/hep-ml/scripts/compare_quantized_scores.py --reference FILE --quantized FILE \\
       --tolerances FILE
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
import hashlib
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core.status import add_status_argument, exit_code  # noqa: E402
import bdt_evaluation as evaluation  # noqa: E402
import fold_rules  # noqa: E402
import table_reader  # noqa: E402
from hand_over import label_list  # noqa: E402
from score_systematics import (FORMAT, InputError, JsonArgumentParser, SampleReader, check_edges, check_keys,  # noqa: E402
                               check_name, check_texts, existing_file, is_number, read_json_object, without_nulls)

DEFAULTS = {"score_column": "score", "label_column": None, "classes": {"signal": ["1"], "background": ["0"]}, "other_labels": [],
            "weight_column": None, "group_column": None, "bins": None, "thresholds": [], "number_format": None, "quantized_unit": 1.0,
            "reference_transform": "none", "quantized_transform": "none", "missing_score": "refuse", "empty_bins": "inconclusive",
            "confidence_level": 0.95, "list_efficiencies": 50}
CHOICES = {"reference_transform": ("none", "sigmoid"), "quantized_transform": ("none", "sigmoid"),
           "missing_score": ("refuse", "leave-out"), "empty_bins": ("inconclusive", "leave-out")}
CHANGES = ("efficiency_change", "relative_efficiency_change", "relative_rejection_change")
AT_THRESHOLD = ("migrated_fraction", *CHANGES)
QUANTITIES = ("largest_difference", "difference_quantile", "clipped_fraction", *AT_THRESHOLD)
EVERY = "all"                 # the class of every event
MIN_ENTRIES = evaluation.WORKING_POINT_NEFF
ROUNDING = 1e-12
CHOICE_SHARE = 0.4            # part of the error that goes to the choice of the cuts, divided over 6 tests; the rest to fixed cuts
CUTS_TRIED = 15               # cuts of the reference, evenly over those that may be right
SAME_VALUE = 1e-6             # relative difference of a weight or bin value in both files, as in compare_model_runs.py
LOGIT_OF_ONE = 16.6           # a probability stored as exactly 1 in single precision has at least this logit
SINGLE = 1.2e-7               # relative spacing of single-precision numbers
SPARE_BITS = 4 * sys.float_info.epsilon


# ---------------------------------------------------------------- configuration

def whole_number(value, low: int, high: int, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise InputError(f"{what}: need an integer from {low} to {high}, got {value!r}")
    return value


def check_format(entry) -> dict | None:
    """The ends and the step of the number format of the quantized score."""
    if entry is None:
        return None
    if isinstance(entry, dict) and "total_bits" in entry:
        check_keys(entry, ("total_bits", "integer_bits", "signed"), (), "number_format")
        total = whole_number(entry["total_bits"], 1, 64, "number_format: total_bits")
        integer = whole_number(entry["integer_bits"], -64, 64, "number_format: integer_bits")
        if not isinstance(entry["signed"], bool):
            raise InputError("number_format: signed must be true or false")
        step, top = 2.0 ** (integer - total), 2.0 ** (integer - entry["signed"])
        return {"minimum": -top if entry["signed"] else 0.0, "maximum": top - step, "step": step}
    check_keys(entry, ("minimum", "maximum", "step"), (), "number_format")
    if not all(is_number(v) for v in entry.values()) or not entry["minimum"] < entry["maximum"] or \
            not (entry["maximum"] - entry["minimum"]) / 2.0 ** 64 <= entry["step"] <= entry["maximum"] - entry["minimum"]:
        raise InputError("number_format: need minimum < maximum and a positive step not above their difference (at most 64 bits)")
    return {key: float(value) for key, value in entry.items()}


def check_threshold(entry, config: dict) -> dict:
    name = check_name(entry.get("name") if isinstance(entry, dict) else None, "thresholds: name")
    what, bins = f"threshold {name!r}", config["bins"]
    if "cut" in entry:
        check_keys(entry, ("name", "cut"), ("quantized_cut",), what)
        checked = {"name": name, "target": None}
        for key, side in (("cut", "reference"), ("quantized_cut", "quantized")):
            value = entry.get(key, entry["cut"])
            if isinstance(value, list):
                if bins is None or len(value) != len(bins["edges"]) - 1 or not all(map(is_number, value)):
                    raise InputError(f"{what}: a list of cuts needs bins and one number for each of them")
                checked[side] = [float(v) for v in value]
            elif is_number(value):
                checked[side] = float(value)
            else:
                raise InputError(f"{what}: {key} must be a finite number, or a list with one number per bin")
        checked["per_bin"] = isinstance(checked["reference"], list)
        if checked["per_bin"] != isinstance(checked["quantized"], list):
            raise InputError(f"{what}: give both cuts per bin, or both as one number")
        return checked
    check_keys(entry, ("name", "class", "efficiency", "reach"), ("per_bin",), what)
    per_bin = entry.get("per_bin", False)
    if not isinstance(per_bin, bool) or (per_bin and bins is None):
        raise InputError(f"{what}: per_bin must be true or false, and true needs bins")
    if entry["class"] not in (EVERY, *config["classes"]):
        raise InputError(f"{what}: unknown class {entry['class']!r}; there are {[EVERY, *config['classes']]}")
    if not is_number(entry["efficiency"]) or not 0 < entry["efficiency"] <= 1:
        raise InputError(f"{what}: efficiency must be above 0 and at most 1")
    if entry["reach"] not in ("at-least", "at-most"):
        raise InputError(f"{what}: reach must be at-least or at-most")
    return {"name": name, "target": {k: entry[k] for k in ("class", "efficiency", "reach")}, "per_bin": per_bin}


def check_tolerance(entry, config: dict) -> dict:
    quantity = entry.get("quantity") if isinstance(entry, dict) else None
    if quantity not in QUANTITIES:
        raise InputError(f"tolerances: unknown quantity {quantity!r}; there are {', '.join(QUANTITIES)}")
    at_threshold, change = quantity in AT_THRESHOLD, quantity in CHANGES
    check_keys(entry, ("quantity", *(("probability",) if quantity == "difference_quantile" else ())),
               ("limit", "class", "bins", *(("thresholds",) if at_threshold else ()), *(("minimum", "maximum") if change else ())),
               f"tolerance on {quantity}")
    given = [k for k in ("limit", "minimum", "maximum") if k in entry]
    if not given or ("limit" in given and len(given) > 1):
        raise InputError(f"tolerance on {quantity}: declare a limit" + (", or a minimum and/or a maximum" if change else "")
                         + "; there is no default")
    if not all(is_number(entry[k]) for k in given) or entry.get("limit", 0) < 0 or \
            not entry.get("minimum", -math.inf) < entry.get("maximum", math.inf):
        raise InputError(f"tolerance on {quantity}: need finite numbers, a limit not below 0, a minimum below the maximum")
    if entry.get("limit") == 0 and quantity != "largest_difference":
        raise InputError(f"tolerance on {quantity}: a limit of 0 can not be shown with a finite number of events; for a bit-exact "
                         "model declare largest_difference with the limit 0")
    names = [t["name"] for t in config["thresholds"]]
    chosen = check_texts(entry["thresholds"], f"tolerance on {quantity}: thresholds") if "thresholds" in entry else names
    if at_threshold and (not chosen or not set(chosen) <= set(names)):
        raise InputError(f"tolerance on {quantity}: needs thresholds; declared are {names}")
    label = entry.get("class", EVERY)
    if at_threshold and "class" not in entry and config["classes"]:
        raise InputError(f"tolerance on {quantity}: name the class it refers to, one of {[EVERY, *config['classes']]}")
    if label not in (EVERY, *config["classes"]):
        raise InputError(f"tolerance on {quantity}: unknown class {label!r}; there are {[EVERY, *config['classes']]}")
    if entry.get("bins", "everywhere") not in ("everywhere", "overall", "each"):
        raise InputError(f"tolerance on {quantity}: bins must be everywhere, overall or each")
    if entry.get("bins") == "each" and config["bins"] is None:
        raise InputError(f"tolerance on {quantity}: each bin needs bins")
    if quantity == "difference_quantile" and not (is_number(entry["probability"]) and 0 < entry["probability"] < 1):
        raise InputError("tolerance on difference_quantile: probability must lie between 0 and 1")
    if quantity == "clipped_fraction" and config["number_format"] is None:
        raise InputError("tolerance on clipped_fraction: declare number_format. The largest score seen in a sample is not the largest "
                         "one the format can hold, so clipping can not be judged from the scores alone")
    lower, upper = (-entry["limit"], entry["limit"]) if "limit" in entry else (entry.get("minimum"), entry.get("maximum"))
    return {"quantity": quantity, "class": label, "bins": entry.get("bins", "everywhere"), "probability": entry.get("probability"),
            "thresholds": chosen if at_threshold else [None], "minimum": lower, "maximum": upper}


def check_config(document: dict) -> tuple[dict, list[str]]:
    """The checked configuration with its defaults, and the names of the defaults taken."""
    if "tolerances" not in document:
        raise InputError(f"declare the tolerances; there is no default. Quantities: {', '.join(QUANTITIES)}")
    check_keys(document, ("tolerances",), DEFAULTS, "configuration")
    config = {**DEFAULTS, **document}
    check_name(config["score_column"], "score_column")
    for key in ("label_column", "weight_column", "group_column"):
        if config[key] is not None:
            check_name(config[key], key)
    for key, allowed in CHOICES.items():
        if config[key] not in allowed:
            raise InputError(f"{key}: need one of {', '.join(allowed)}")
    if not is_number(config["quantized_unit"]) or not config["quantized_unit"] > 0:
        raise InputError("quantized_unit: need a positive number")
    if not is_number(config["confidence_level"]) or not 0.5 < config["confidence_level"] < 1:
        raise InputError("confidence_level: need a number between 0.5 and 1")
    whole_number(config["list_efficiencies"], 0, 1_000_000, "list_efficiencies")
    if config["label_column"] is None:
        if "classes" in document or "other_labels" in document:
            raise InputError("classes and other_labels need label_column")
        config["classes"] = {}
    if not isinstance(config["classes"], dict) or EVERY in config["classes"]:
        raise InputError(f"classes: need an object of names and labels; the name {EVERY!r} stands for every event")
    config["classes"] = {check_name(name, "classes"): [label_key(v) for v in as_list(labels, f"class {name!r}")]
                         for name, labels in config["classes"].items()}
    config["other_labels"] = [label_key(v) for v in as_list(config["other_labels"], "other_labels")]
    if config["label_column"] is not None and not all(config["classes"].values()) or \
            config["label_column"] is not None and not config["classes"]:
        raise InputError("classes: need at least one class, each with at least one label")
    known = [v for labels in config["classes"].values() for v in labels] + config["other_labels"]
    if len(set(known)) != len(known):
        raise InputError("a label is named twice in classes and other_labels")
    if config["bins"] is not None:
        check_keys(config["bins"], ("column", "edges"), (), "bins")
        config["bins"] = {"column": check_name(config["bins"]["column"], "bins: column"),
                          "edges": check_edges(config["bins"]["edges"], "bins: edges")}
    config["number_format"] = check_format(config["number_format"])
    for key in ("thresholds", "tolerances"):
        if not isinstance(config[key], list):
            raise InputError(f"{key}: need a list")
    config["thresholds"] = [check_threshold(t, config) for t in config["thresholds"]]
    names = [t["name"] for t in config["thresholds"]]
    if len(set(names)) != len(names):
        raise InputError(f"thresholds: repeated name in {names}")
    if not config["tolerances"]:
        raise InputError(f"tolerances: declare at least one; there is no default. Quantities: {', '.join(QUANTITIES)}")
    config["tolerances"] = [check_tolerance(t, config) for t in config["tolerances"]]
    taken = [f"tolerances.{i}.{k}" for i, t in enumerate(document["tolerances"]) for k in ("class", "bins") if k not in t]
    return config, [k for k in DEFAULTS if k not in document] + taken


def as_list(values, what: str) -> list:
    if not isinstance(values, list) or not all(isinstance(v, (str, int, float)) for v in values):
        raise InputError(f"{what}: need a list of labels (texts or numbers)")
    return values


def label_key(value) -> str:
    """One text for 1, "1", 1.0, "1.0" and true; other texts as they are."""
    if isinstance(value, bool) or type(value).__name__ in ("bool_", "bool"):
        value = int(value)
    return fold_rules.key_form([value])[1][0]


# ---------------------------------------------------------------- the two files

def file_hash(path: Path) -> str:
    with open(path, "rb") as handle:
        return "sha256:" + hashlib.file_digest(handle, "sha256").hexdigest()


def sidecar_of(path: Path, column: str) -> dict | None:
    """The sidecar of a scored sample, None without one; it must fit its file."""
    if not Path(f"{path}.json").is_file():
        if column != "score":
            raise InputError(f"{path}: only the column 'score' is compared for a file without a sidecar")
        return None
    side = read_json_object(f"{path}.json")
    missing = [k for k in ("scores_sha256", "rows", "score_columns", "calibrated_score_columns", "score_kind", "model_hash",
                           "calibration", "fold_rule", "sample_kind", "region", "status_label") if k not in side]
    if missing or side.get("format") != FORMAT or not all(isinstance(side[k], list) for k in ("score_columns", "calibrated_score_columns")):
        raise InputError(f"{path}.json is no sidecar of the format {FORMAT} (missing keys: {missing})")
    if side["scores_sha256"] != file_hash(path):
        raise InputError(f"{path}: the file does not have the hash of its sidecar")
    if side["sample_kind"] == "data" and side["region"] not in ("control", "sideband", "unblinded"):
        raise InputError(f"{path}: data without a declared region (control, sideband or unblinded)")
    if column not in side["score_columns"] + side["calibrated_score_columns"]:
        raise InputError(f"{path}: {column!r} is no score column of the sample; there are "
                         f"{side['score_columns'] + side['calibrated_score_columns']}")
    return side


def read_file(path, config: dict) -> dict:
    """The rows of one file as arrays: id (text), score (NaN: missing) and the declared columns that it has."""
    import numpy as np
    path = existing_file(path)
    side, column = sidecar_of(path, config["score_column"]), config["score_column"]
    header = table_reader.table_columns(path)
    lacking = [c for c in ("id", column) if c not in header]
    if lacking:
        raise InputError(f"{path}: no column {lacking}; there are {header[:20]}")
    roles = {"label": config["label_column"], "weight": config["weight_column"], "group": config["group_column"],
             "bin": config["bins"] and config["bins"]["column"]}
    roles = {role: name for role, name in roles.items() if name is not None and name in header}
    if {"id", column} & set(roles.values()):
        raise InputError("the id and the score can not be label, weight, group or bin column at the same time")
    binary = Path(path).suffix.lower() in (".npz", ".parquet", ".root")
    stored = {"id", *(roles[r] for r in ("label", "group") if r in roles), *(() if binary else (column,))}
    numeric = {roles[r] for r in ("weight", "bin") if r in roles}
    if stored & numeric:
        raise InputError(f"column(s) {sorted(stored & numeric)} are used as label or group and as weight or bin")
    table = table_reader.read_table(path, list(dict.fromkeys(["id", column, *roles.values()])), as_stored=sorted(stored))
    if any(getattr(v, "ndim", 1) != 1 or v.dtype == object for v in table.values()):
        raise InputError(f"{path}: every column used must hold one value per event")
    score = np.asarray(table[column], dtype=float) if binary else SampleReader.score_values(path, table[column], 0)
    if np.isinf(score).any():
        raise InputError(f"{path}: {int(np.isinf(score).sum())} score(s) are infinite")
    if side is not None and side["rows"] != len(score):
        raise InputError(f"{path}: {len(score)} rows, the sidecar says {side['rows']}")
    for role in ("weight", "bin"):
        if role in roles and role == "weight" and not np.isfinite(table[roles[role]]).all():
            raise InputError(f"{path}: a weight is not finite")
    return {"path": path, "side": side, "id": table["id"], "score": score, **{role: table[name] for role, name in roles.items()}}


def keys_of(values) -> tuple:
    """(form, keys) of an id or group column as in fold_rules.key_form, as a text array."""
    import numpy as np
    try:
        form, keys = fold_rules.key_form(values)
    except ValueError as exc:
        raise InputError(f"an id or group: {exc}") from None
    return form, np.array(keys, dtype=str) if keys else np.empty(0, dtype="U1")


def matched_order(first: dict, second: dict) -> tuple:
    """The rows of both files in the same order of the ids. Different or repeated ids are refused."""
    import numpy as np
    sides, orders = [], []
    for events in (first, second):
        ids = events["id"].astype(str)
        if (np.char.strip(ids) == "").any():
            raise InputError(f"{events['path']}: an id is empty")
        sides.append(ids)
    if len(sides[0]) != len(sides[1]) or (np.sort(sides[0]) != np.sort(sides[1])).any():
        forms, sides = zip(*(keys_of(events["id"]) for events in (first, second)))
    for events, ids in zip((first, second), sides):
        order = np.argsort(ids, kind="stable")
        orders.append(order)
        repeated = np.flatnonzero(ids[order][1:] == ids[order][:-1])
        if len(repeated):
            raise InputError(f"{events['path']}: {len(repeated)} id(s) are repeated, for example {str(ids[order][repeated[0]])!r}")
    left, right = sides[0][orders[0]], sides[1][orders[1]]
    if len(left) != len(right) or (left != right).any():
        only = [np.setdiff1d(a, b, assume_unique=True) for a, b in ((left, right), (right, left))]
        examples = [[str(v) for v in o[:3]] for o in only]
        raise InputError(f"the files hold different events: {len(only[0])} id(s) only in the reference {examples[0]}, {len(only[1])} "
                         f"only in the quantized file {examples[1]}. Both models must score the same events")
    return orders[0], orders[1]


def shared_column(first: dict, second: dict, orders, role: str, name: str):
    """A label, weight, group or bin column in matched order, from the file that has it; two of them must agree."""
    import numpy as np
    found = []
    for events, order in zip((first, second), orders):
        if role not in events:
            continue
        values = events[role][order]
        if role == "group":
            values = keys_of(values)[1]
        elif role == "label":
            kinds, code = np.unique(values, return_inverse=True)
            values = np.array([label_key(v) for v in kinds.tolist()], dtype=str)[code] if len(kinds) else np.empty(0, dtype="U1")
        found.append(values)
    if not found:
        raise InputError(f"no file has the {role} column {name!r}")
    if len(found) == 2:
        if role in ("group", "label"):
            other = found[0] != found[1]
        else:
            other = ~((np.abs(found[0] - found[1]) <= SAME_VALUE * np.maximum(np.abs(found[0]), np.abs(found[1])))
                      | (np.isnan(found[0]) & np.isnan(found[1])))
        if other.any():
            raise InputError(f"{int(other.sum())} event(s) have another value of {name!r} in the two files")
    return found[0]


def compare_sidecars(first: dict, second: dict, column: str) -> dict:
    """What the sidecars say; two of them must agree on score kind, score columns and fold rule (interface I3)."""
    sides, report = (first["side"], second["side"]), {}
    if all(sides):
        for key in ("score_kind", "score_columns", "fold_rule"):
            if without_nulls(sides[0][key]) != without_nulls(sides[1][key]):
                raise InputError(f"the scored samples differ in {key}: {sides[0][key]} and {sides[1][key]}")
        report["checked"] = ["score_kind", "score_columns", "fold_rule"]
    else:
        report["not_checked"] = ["score_kind", "score_columns", "fold_rule"]
    for name, events in (("reference", first), ("quantized", second)):
        side = events["side"]
        report[name] = {"file": str(events["path"]), "sha256": side["scores_sha256"] if side else file_hash(events["path"]),
                        "sidecar": "present" if side else "without a sidecar", "rows": len(events["score"]),
                        "model_hash": side and side["model_hash"], "calibration": side and side["calibration"],
                        "status_label": side and side["status_label"],
                        "input_status_labels": side and label_list(side.get("input_status_labels"))}
    return report


def sigmoid(values):
    import numpy as np
    return np.where(values >= 0, 1 / (1 + np.exp(-np.abs(values))), np.exp(-np.abs(values)) / (1 + np.exp(-np.abs(values))))


def on_format_scale(reference, config: dict, warnings: list[str]):
    """The stored reference scores on the scale of the stored quantized scores, to which the number format refers."""
    import numpy as np
    before, after = config["reference_transform"], config["quantized_transform"]
    if before == after:
        return reference
    if before == "sigmoid":
        return sigmoid(reference)
    inside = (reference >= 0) & (reference <= 1)
    if not inside.all():
        raise InputError("quantized_transform sigmoid without reference_transform: the reference scores must be probabilities, but "
                         f"{int((~inside).sum())} lie outside 0 to 1")
    if ((reference == 0) | (reference == 1)).any():
        warnings.append(f"{int(((reference == 0) | (reference == 1)).sum())} reference probabilities are exactly 0 or 1 and have no logit; "
                        f"for the number format they count as a logit of {LOGIT_OF_ONE:g} in size, the least that gives them")
    logit = np.where(reference == 1, LOGIT_OF_ONE, -LOGIT_OF_ONE)
    has_one = (reference > 0) & (reference < 1)
    logit[has_one] = np.log(reference[has_one]) - np.log1p(-reference[has_one])
    return logit


def load_events(args, config: dict, warnings: list[str]) -> tuple[dict, dict]:
    """All events that are compared, in one order, and the report on the input."""
    import numpy as np
    first, second = read_file(args.reference, config), read_file(args.quantized, config)
    report = compare_sidecars(first, second, config["score_column"])
    orders = matched_order(first, second)
    n = len(orders[0])
    stored = first["score"][orders[0]]
    counts = second["score"][orders[1]]
    raw = counts * config["quantized_unit"]
    missing = np.isnan(stored) | np.isnan(raw)
    report["events"] = n
    report["missing_scores"] = {"reference": int(np.isnan(stored).sum()), "quantized": int(np.isnan(raw).sum()),
                                "in_one_file_only": int((np.isnan(stored) != np.isnan(raw)).sum())}
    if missing.any() and config["missing_score"] == "refuse":
        raise InputError(f"{int(missing.sum())} event(s) have no score in one or both files ({report['missing_scores']}); set "
                         '"missing_score": "leave-out" if the comparison may ignore them')
    if report["missing_scores"]["in_one_file_only"]:
        warnings.append(f"{report['missing_scores']['in_one_file_only']} event(s) have a score from one model only and are left out: the "
                        "verdict does not cover this disagreement")
    keep, names = ~missing, list(config["classes"])
    events = {"class": np.zeros(n, dtype=np.int64), "weight": np.ones(n), "bin": np.zeros(n, dtype=np.int64), "unit": None}
    if config["label_column"] is not None:
        label = shared_column(first, second, orders, "label", config["label_column"])
        number = {text: i for i, name in enumerate(names) for text in config["classes"][name]}
        kinds, code = np.unique(label, return_inverse=True)
        unknown = [str(k) for k in kinds if k not in number and k not in config["other_labels"]]
        if unknown:
            raise InputError(f"label(s) {unknown[:10]} belong to no class; name them in classes or other_labels")
        if n:
            events["class"] = np.array([number.get(str(k), -1) for k in kinds], dtype=np.int64)[code]
        report["left_out_by_label"] = int((events["class"] < 0).sum())
        keep &= events["class"] >= 0
    if config["weight_column"] is not None:
        events["weight"] = shared_column(first, second, orders, "weight", config["weight_column"])
    if config["group_column"] is not None:
        events["unit"] = np.unique(shared_column(first, second, orders, "group", config["group_column"]), return_inverse=True)[1]
    if config["bins"] is not None:
        value = shared_column(first, second, orders, "bin", config["bins"]["column"])
        limits = evaluation._comparable_edges(np, value[np.isfinite(value)], config["bins"]["edges"])
        place = np.searchsorted(limits, value, side="right") - 1
        place[value == limits[-1]] = len(limits) - 2
        place[~np.isfinite(value) | (place > len(limits) - 2)] = -1
        events["bin"] = place
        report["outside_the_bins"] = int(((place < 0) & keep).sum())
        report["bin_rule"] = evaluation.BIN_RULE
        if report["outside_the_bins"]:
            warnings.append(f"{report['outside_the_bins']} event(s) lie in no bin; they count in the whole sample only")
    scale_warnings(stored[keep], counts[keep], config, warnings)
    events["reference_stored"] = np.where(keep, np.nan_to_num(stored), 0.0)
    events = {key: None if values is None else values[keep] for key, values in events.items()}
    # Only ratios of weights are used. Near 1 their squares and sums stay finite; a power of 2 keeps every digit.
    events["weight"] = np.ldexp(events["weight"], -int(np.frexp(np.abs(events["weight"]).max(initial=0.0))[1]))
    events["quantized_stored"] = raw[keep]
    events["reference_stored"] = on_format_scale(events["reference_stored"], config, warnings)
    reference = stored[keep]
    events["reference"] = sigmoid(reference) if config["reference_transform"] == "sigmoid" else reference
    events["quantized"] = sigmoid(raw[keep]) if config["quantized_transform"] == "sigmoid" else raw[keep]
    report["compared"] = int(keep.sum())
    report["status_labels"] = sorted({t for k in ("reference", "quantized") for t in (report[k]["status_label"], *(report[k]["input_status_labels"] or [])) if t})
    return events, report


def scale_warnings(reference, counts, config: dict, warnings: list[str]) -> None:
    """Signs that the two files do not hold the same scale. They change nothing."""
    import numpy as np
    if not len(reference):
        return
    whole = bool((counts == np.round(counts)).all()) and np.abs(counts).max() > 1
    if whole and config["quantized_unit"] == 1 and not (reference == np.round(reference)).all():
        warnings.append("all quantized scores are whole numbers and the reference scores are not: if they are counts of the smallest step "
                        "of a fixed-point number, declare quantized_unit")
    inside = [bool(((v >= 0) & (v <= 1)).all()) for v in (reference, counts * config["quantized_unit"])]
    if inside[0] != inside[1] and config["reference_transform"] == config["quantized_transform"] == "none" and not whole:
        warnings.append(f"the {'quantized' if inside[0] else 'reference'} scores leave the range 0 to 1 and the others do not: if they are "
                        "logits, declare the transform sigmoid for that file")


# ---------------------------------------------------------------- limits

def normal_quantile(level: float) -> float:
    return evaluation.NormalDist().inv_cdf(level)


class Layers:
    """The sizes of all units of a cell, in layers a factor of 2 wide below the largest one."""
    COUNT = 64

    def __init__(self, sizes) -> None:
        import numpy as np
        self.top = float(sizes.max()) if len(sizes) else 0.0
        sums, squares = self.divide(sizes)
        self.sums, self.present = sums, sums > 0
        edges = self.top * 0.5 ** np.arange(self.COUNT)
        self.size = np.divide(squares, sums, out=edges, where=self.present)  # a layer without a whole unit: its upper edge

    def divide(self, entries) -> tuple:
        """Sum and sum of squares of the entries of each layer."""
        import numpy as np
        entries = entries[entries > 0]
        place = np.clip(np.floor(np.log2(self.top / entries)), 0, self.COUNT - 1).astype(np.int64)
        return tuple(np.bincount(place, weights=values, minlength=self.COUNT) for values in (entries, entries ** 2))


def scaled_limits(gained, lost, layers: Layers, level: float) -> tuple[float, float, float]:
    """(difference of the two sums, distance to its lower limit, distance to its upper limit), each one-sided at `level`.
    gained, lost: positive entries, a Poisson number of each; lost is None for a sum that can only gain.

    In one layer a sum of entries is k = (sum x)^2 / sum x^2 effective entries of the size s = sum x^2 / sum x; with few entries s
    is not taken below the size of all units of the layer. Entries of one layer: the exact Poisson limits, combined for the
    difference as the root of squares. More layers: the larger of two distances.
    (a) What was seen: the largest difference whose expected numbers have a Poisson deviance of at most z^2 in total,
        with 1/6 entry more in the layer of the largest variance (Poisson limits of k entries correspond to k + 1/2 + 1/6 and
        k - 1/2 + 1/6; the 1/2 of a whole-numbered count is absent from a sum of unequal weights).
    (b) What was not seen: the heaviest layers, taken together, show few entries (k < 10) although mu are expected. The chance of that is
        p = P(K <= k; mu), so the rest may fluctuate at the error (1 - level) / p: the largest (mu - k) s + rest over mu. With
        light events only it adds nothing; for a heavy layer without an entry it gives the 3.0 s of zero events."""
    import numpy as np
    from scipy.special import gammaincc, gammaincinv, ndtri
    sides = []
    for entries in (gained, gained[:0] if lost is None else lost):
        sums, squares = layers.divide(entries)
        size = np.divide(squares, sums, out=layers.size.copy(), where=sums > 0)
        size = np.where(sums < MIN_ENTRIES * size * (1 - ROUNDING), np.maximum(size, layers.size), size)
        sides.append((sums, size, sums / np.maximum(size, sys.float_info.min)))
    used = layers.present | (sides[0][0] > 0) | (sides[1][0] > 0)
    value = float(sides[0][0].sum() - sides[1][0].sum())
    if used.sum() == 1:
        low, high = [], []
        for total, size, count in ((float(a[used][0]), float(s[used][0]), float(k[used][0])) for a, s, k in sides):
            low.append(total - (size * float(gammaincinv(count, 1 - level)) if count > 0 else 0.0))
            high.append(size * float(gammaincinv(count + 1, level)) - total)
        return value, math.hypot(max(low[0], 0), max(high[1], 0) if lost is not None else 0.0), math.hypot(max(high[0], 0), max(low[1], 0))

    def seen(rising, falling, possible: bool) -> float:
        (_, up, more), (_, down, fewer) = rising, falling
        if possible:
            more = more.copy()
            more[int(np.argmax(more * up ** 2)) if more.any() else int(np.flatnonzero(used)[0])] += 1 / 6
        elif not fewer.any():
            return 0.0
        a, b = more > 0, fewer > 0
        up, more, down, fewer = up[a], more[a], down[b], fewer[b]
        left, right, budget = 0.0, 1 / float(up.max()) if possible else 1e9 / float(down.min()), normal_quantile(level) ** 2 / 2
        steps = np.arange(1, 64) / 64
        for _ in range(11):  # expected numbers more / (1 - x s) and fewer / (1 + x s): the deviance rises with x
            x = left + (right - left) * steps[:, None]
            grown, shrunk = 1 / np.maximum(1 - x * up, 1e-300), 1 / (1 + x * down)
            spent = (more * (grown - 1 - np.log(grown))).sum(axis=1) + (fewer * (shrunk - 1 - np.log(shrunk))).sum(axis=1)
            below = int((spent < budget).sum())
            left, right = left + (right - left) * below / 64, left + (right - left) * (below + 1) / 64
        return float((more * up / np.maximum(1 - left * up, 1e-300)).sum() - (fewer * down / (1 + left * down)).sum())

    def not_seen(rising, falling) -> float:
        """The same for (b), as a distance. The rest: Poisson limits expanded, z sqrt(V) + (z^2/3 + 1/6) s without the 1/2; the
        second term is the skewness, in which the two sides cancel."""
        (total, up, more), (_, down, fewer), farthest = rising, falling, 0.0
        places = np.flatnonzero(used)
        whole, whole_squares = layers.sums[places], layers.sums[places] * layers.size[places]
        for heavy in range(1, len(places) + 1):
            inside, outside = places[:heavy], places[heavy:]
            size = float(whole_squares[:heavy].sum() / whole[:heavy].sum()) if whole[:heavy].sum() > 0 else float(layers.size[places[0]])
            count = float(total[inside].sum()) / size
            if count >= MIN_ENTRIES:
                break
            above, below = float((more[outside] * up[outside] ** 2).sum()), float((fewer * down ** 2).sum())
            linear = float((more[outside] * up[outside]).sum() + (fewer * down).sum())
            expected = np.linspace(count, float(gammaincinv(count + 1, level)), 40)
            z = np.maximum(ndtri(np.clip(1 - (1 - level) / gammaincc(count + 1, expected), 0.5, 1.0)), 0.0)
            rest = z * math.sqrt(above + below) + (z > 0) * (z ** 2 / 3 + 1 / 6) * (max(above - below, 0.0) / linear if linear > 0 else 0.0)
            farthest = max(farthest, float(((expected - count) * size + rest).max()))
        return farthest
    down = max(seen(sides[1], sides[0], lost is not None) + value, not_seen(sides[1], sides[0]) if lost is not None else 0.0, 0.0)
    return value, down, max(seen(sides[0], sides[1], True) - value, not_seen(*sides), 0.0)


class Members:
    """The events of one class in one bin (or of all): what does not depend on a threshold."""

    def __init__(self, events: dict, rows) -> None:
        import numpy as np
        self.rows, self.weight, unit = rows, events["weight"][rows], evaluation._part(events["unit"], rows)
        self.unit = None if unit is None else np.unique(unit, return_inverse=True)[1]
        self.size = np.abs(self.weight)
        self.net, self.sum_of_sizes = float(self.weight.sum()), float(self.size.sum())
        self.usable = self.net > ROUNDING * self.sum_of_sizes
        sizes, nets = self.per_unit(self.size), self.per_unit(self.weight)
        self.layers, self.size_squares, self.net_squares = Layers(sizes), float((sizes ** 2).sum()), float((nets ** 2).sum())
        self.largest_unit = self.layers.top

    def per_unit(self, values, chosen=None):
        import numpy as np
        chosen = np.ones(len(values), dtype=bool) if chosen is None else chosen
        return evaluation._event_sums(np, evaluation._part(self.unit, chosen), values[chosen])


class Cell:
    """The decisions of both models for these events at one threshold: which of them change, relative to the cell."""

    def __init__(self, members: Members, before, after) -> None:
        """before, after: one decision for each of these events."""
        import numpy as np
        weight, size = members.weight, members.size
        moved = before != after
        self.members, self.net, self.sum_of_sizes, self.usable = members, members.net, members.sum_of_sizes, members.usable
        self.rows, self.migrated_rows = len(weight), {"gained": int((after & ~before).sum()), "lost": int((before & ~after).sum())}
        self.efficiency = {name: float(weight[passed].sum()) / self.net if self.usable else None
                           for name, passed in (("reference", before), ("quantized", after))}
        self.effective_entries = {"accepted_by_reference": evaluation._event_n_eff(np, evaluation._part(members.unit, before), weight[before]),
                                  "all": members.net ** 2 / members.net_squares if members.net_squares else 0.0}
        self.moves = members.per_unit(weight * (after.astype(float) - before), moved)
        self.moved_sizes = members.per_unit(size, moved)
        common = members.per_unit(weight, before & after)
        self.common_squares = float((common ** 2).sum())
        self.accepted = {"reference": float(weight[before].sum()), "quantized": float(weight[after].sum())}

    def values(self) -> dict:
        """The central value of every quantity, None where it does not exist."""
        change = self.efficiency["quantized"] - self.efficiency["reference"] if self.usable else None
        a, b = self.accepted["reference"], self.accepted["quantized"]
        relative = b / a - 1 if self.usable and a > ROUNDING * self.sum_of_sizes else None
        return {"migrated_fraction": float(self.moved_sizes.sum()) / self.sum_of_sizes if self.sum_of_sizes > 0 else None,
                "efficiency_change": change, "relative_efficiency_change": relative,
                "relative_rejection_change": a / b - 1 if relative is not None and b > ROUNDING * self.sum_of_sizes else None}

    def few(self, quantity: str) -> bool:
        """A few units carry the cell: what it does not show can not be bounded by them."""
        members = self.members
        entries = members.sum_of_sizes ** 2 / members.size_squares if members.size_squares else 0.0
        if quantity != "migrated_fraction":
            entries = min(entries, self.effective_entries["all"])
        if quantity in ("relative_efficiency_change", "relative_rejection_change"):
            entries = min(entries, self.effective_entries["accepted_by_reference"])
        return entries < MIN_ENTRIES * (1 - 1e-9)

    def limits(self, quantity: str, level: float) -> tuple[float, float] | None:
        """One-sided limits at `level` on both sides at these cuts, or None."""
        if quantity == "relative_rejection_change":
            return rejection_limits(self.limits("relative_efficiency_change", level))
        value, z = self.values()[quantity], normal_quantile(level)
        if value is None or not self.rows or self.few(quantity):
            return None
        members, layers = self.members, self.members.layers
        if quantity == "migrated_fraction":
            _, down, up = scaled_limits(self.moved_sizes, None, layers, level)
            base, common = self.sum_of_sizes, members.size_squares
        else:
            _, down, up = scaled_limits(self.moves[self.moves > 0], -self.moves[self.moves < 0], layers, level)
            base, common = (self.net, members.net_squares) if quantity == "efficiency_change" else \
                (self.accepted["reference"], self.common_squares)
        extra = z * abs(value) * math.sqrt(common)
        low, high = value - math.hypot(down, extra) / base, value + math.hypot(up, extra) / base
        return (max(low, 0.0), min(high, 1.0)) if quantity == "migrated_fraction" else (low, high)


def rejection_limits(found):
    """The limits of the relative change of the rejection from those of the efficiency."""
    if found is None:
        return None
    low, high = found
    return 1 / (1 + high) - 1 if high > -1 else math.inf, 1 / (1 + low) - 1 if low > -1 else math.inf


# ---------------------------------------------------------------- thresholds

class Ladder:
    """The distinct scores of one model in one set of events, falling; a cut lies between two of them."""

    def __init__(self, score) -> None:
        import numpy as np
        self.order = np.argsort(-score, kind="stable")
        falling = score[self.order]
        self.ends = np.flatnonzero(np.append(falling[1:] != falling[:-1], True)) if len(falling) else np.empty(0, dtype=int)
        self.scores = falling[self.ends]

    def ranks(self):
        """For each event the number of distinct scores that must pass so that it passes."""
        import numpy as np
        rank = np.empty(len(self.order), dtype=np.int64)
        rank[self.order] = np.repeat(np.arange(1, len(self.ends) + 1), np.diff(np.append(-1, self.ends)))
        return rank

    def efficiencies(self, weight):
        """The efficiency of the cut below each distinct score, or None without a positive net weight."""
        import numpy as np
        total = float(weight.sum())
        if not total > ROUNDING * float(np.abs(weight).sum()):
            return None
        return np.cumsum(weight[self.order])[self.ends] / total

    def choose(self, efficiency, target: float, reach: str) -> int:
        """How many distinct scores pass: the fewest that reach the target, or the most while no tighter cut exceeds it."""
        import numpy as np
        if reach == "at-least":
            return int(np.argmax(efficiency >= target - ROUNDING)) + 1
        above = efficiency > target + ROUNDING
        return int(np.argmax(above)) if above.any() else len(efficiency)

    def cut(self, passing: int) -> float:
        """The middle between the last score that passes and the next one; infinite when nothing passes."""
        if passing == 0:
            return math.inf
        lowest = float(self.scores[passing - 1])
        if passing == len(self.scores):
            return lowest
        following = float(self.scores[passing])
        middle = following + (lowest - following) / 2
        return middle if following < middle <= lowest else lowest

    def compatible(self, weight, unit, target: float, reach: str, chosen: int, level: float):
        """The numbers of passing scores that may be the choice in an infinite sample: neither neighbour refutes them at `level`.
        weight: 0 for the events outside the class of the target."""
        import numpy as np
        w = weight[self.order]
        if unit is None:
            entry_squares = w ** 2
            whole = entry_squares
            all_squares, largest = float(entry_squares.sum()), float(np.abs(w).max())
        else:
            u = unit[self.order]
            by_unit = np.argsort(u, kind="stable")  # the events of a unit in the order in which they pass
            running = np.cumsum(w[by_unit])
            starts = np.flatnonzero(np.append(True, np.diff(u[by_unit]) != 0))
            before = np.empty(len(w))
            before[by_unit] = running - w[by_unit] - np.repeat(running[starts] - w[by_unit][starts], np.diff(np.append(starts, len(w))))
            totals = np.bincount(u, weights=w)
            entry_squares, whole = 2 * w * before + w ** 2, w * totals[u]
            all_squares, largest = float((totals ** 2).sum()), float(np.bincount(u, weights=np.abs(w)).max())
        passed, squares, mixed = (np.append(0.0, np.cumsum(v)[self.ends]) for v in (w, entry_squares, whole))
        total, z = float(w.sum()), normal_quantile(level)
        side, side_squares, goal = (passed, squares, target) if target <= 0.5 else \
            (total - passed, all_squares - 2 * mixed + squares, 1 - target)
        variance = np.maximum(np.maximum(side_squares, squares - 2 * target * mixed + target ** 2 * all_squares), 0.0)
        # Poisson limits of effective entries, expanded; the correction for the skewness only where it widens
        refuted_low = side + z * np.sqrt(variance + largest ** 2) + largest * (z ** 2 + 2) / 3 < goal * total
        refuted_high = side - z * np.sqrt(variance) > goal * total
        too_small, too_large = (refuted_low, refuted_high) if target <= 0.5 else (refuted_high, refuted_low)
        count = len(self.scores)
        if reach == "at-most":  # eps(i) <= target < eps(i + 1)
            keep = ~too_large & ~np.append(too_small[1:], False)
        else:                   # eps(i - 1) < target <= eps(i)
            keep = ~too_small & ~np.append(True, too_large[:-1])
        keep[chosen] = True
        return np.flatnonzero(keep[:count + 1])


class Threshold:
    """One threshold: the cut of both models in each stratum (the whole sample, or each bin), the decisions and their limits."""

    def __init__(self, entry: dict, events: dict, config: dict) -> None:
        import numpy as np
        self.entry, self.events, self.target = entry, events, entry["target"]
        self.class_number = list(config["classes"]).index(self.target["class"]) if self.target and self.target["class"] != EVERY else None
        strata = len(config["bins"]["edges"]) - 1 if entry["per_bin"] else 1
        self.stratum = events["bin"] if entry["per_bin"] else np.zeros(len(events["weight"]), dtype=np.int64)
        self.covered = self.stratum >= 0
        self.rows = [np.flatnonzero(self.stratum == s) for s in range(strata)]
        self.ladders = {side: [Ladder(events[side][rows]) for rows in self.rows] for side in ("reference", "quantized")}
        self.problems, self.found_pairs, self.members, self.stratum_cells = [None] * strata, {}, {}, {}
        if self.target:
            self.choose_cuts()
        else:
            self.cuts = {side: [evaluation._comparable_edges(np, events[side], [cut])[0] for cut in
                                (entry[side] if entry["per_bin"] else [entry[side]])] for side in ("reference", "quantized")}

    def choose_cuts(self) -> None:
        """The cut of each model that meets the target; NaN in a stratum without the class. Notes why a choice has no limits."""
        import numpy as np
        weight = self.events["weight"]
        self.own = weight if self.class_number is None else np.where(self.events["class"] == self.class_number, weight, 0.0)
        self.cuts, self.passing = {}, {}
        for side, ladders in self.ladders.items():
            self.cuts[side], self.passing[side] = [], []
            for ladder, rows in zip(ladders, self.rows):
                efficiency = ladder.efficiencies(self.own[rows])
                passing = None if efficiency is None else ladder.choose(efficiency, self.target["efficiency"], self.target["reach"])
                self.passing[side].append(passing)
                self.cuts[side].append(math.nan if passing is None else ladder.cut(passing))
        for number, rows in enumerate(self.rows):
            if self.passing["reference"][number] is None:
                continue
            unit = evaluation._part(self.events["unit"], rows)
            sizes = np.abs(self.own[rows]) if unit is None else np.bincount(unit, weights=np.abs(self.own[rows]))
            rarer = min(self.target["efficiency"], 1 - self.target["efficiency"]) * float(self.own[rows].sum())
            empty = [side for side in self.ladders if self.passing[side][number] == 0]
            if empty:
                self.problems[number] = f"no usable cut: nothing passes in the {' and the '.join(empty)} model, because no cut reaches the target"
            elif rarer < MIN_ENTRIES * float(sizes.max()) * (1 - 1e-9):
                self.problems[number] = (f"the target leaves {rarer / float(sizes.max()):.3g} times the largest weight of an event or group on one side of "
                                         f"the cut; the error of the choice needs {MIN_ENTRIES}")

    def decisions(self) -> tuple:
        """(covered, passed by the reference, passed by the quantized model): one entry per event."""
        import numpy as np
        table = {side: np.array([*values, math.nan]) for side, values in self.cuts.items()}  # stratum -1: the last entry
        covered = self.covered & ~(np.isnan(table["reference"]) | np.isnan(table["quantized"]))[self.stratum]
        return covered, *(covered & (self.events[side] >= table[side][self.stratum]) for side in ("reference", "quantized"))

    def pairs(self, number: int, level: float) -> list[tuple[int, int]]:
        """Pairs of cuts, as numbers of passing scores, that may be the choice of the two models in an infinite sample: neither
        model alone nor the paired difference of their efficiencies refutes them, each test at `level`."""
        import numpy as np
        if (number, level) in self.found_pairs:
            return self.found_pairs[number, level]
        rows, reach = self.rows[number], self.target["reach"]
        own, unit = self.own[rows], evaluation._part(self.events["unit"], rows)
        ladders = [self.ladders[side][number] for side in ("reference", "quantized")]
        chosen = [self.passing[side][number] for side in ("reference", "quantized")]
        kept = [ladder.compatible(own, unit, self.target["efficiency"], reach, start, level) for ladder, start in zip(ladders, chosen)]
        ranks = [ladder.ranks() for ladder in ladders]
        members = Members({"weight": self.own, "unit": self.events["unit"]}, rows[own != 0])
        # events that pass, or fail, at every pair of cuts in question do not count
        always = [r <= k[0] - 1 for r, k in zip(ranks, kept)]
        never = [r > k[-1] + 1 for r, k in zip(ranks, kept)]
        near = (own != 0) & ~(always[0] & always[1]) & ~(never[0] & never[1])
        first, second = (r[near] for r in ranks)
        weight, near_unit = own[near], evaluation._part(unit, near)

        def difference(i, j) -> tuple[float, float]:
            """Limits of the weight that the quantized model accepts with j scores minus that of the reference with i scores."""
            change = weight * ((second <= j).astype(float) - (first <= i))
            moves = evaluation._event_sums(np, evaluation._part(near_unit, change != 0), change[change != 0])
            value, down, up = scaled_limits(moves[moves > 0], -moves[moves < 0], members.layers, level)
            return value - down, value + up
        a, b = (1, 0) if reach == "at-most" else (0, 1)
        last = [len(ladder.scores) for ladder in ladders]

        def too_loose(i, j) -> bool:   # the quantized cut accepts more than the reference with the next score
            return i + a <= last[0] and difference(i + a, j - b)[0] > 0

        def too_tight(i, j) -> bool:
            return j + a <= last[1] and difference(i - b, j + a)[1] < 0
        choices, found = kept[1], {tuple(chosen)}
        spots = np.unique(np.round(np.linspace(0, len(kept[0]) - 1, min(len(kept[0]), CUTS_TRIED))).astype(int))
        shares = [np.append(0.0, np.cumsum(own[ladder.order])[ladder.ends]) for ladder in ladders]
        for i in map(int, kept[0][spots]):
            low, high = 0, len(choices)  # the first choice that is not too tight
            while low < high:
                middle = (low + high) // 2
                low, high = (middle + 1, high) if too_tight(i, int(choices[middle])) else (low, middle)
            tightest, high = low, len(choices)
            low = 0                      # the first choice that is too loose
            while low < high:
                middle = (low + high) // 2
                low, high = (low, middle) if too_loose(i, int(choices[middle])) else (middle + 1, high)
            if tightest < low:
                between = choices[tightest:low]
                nearest = between[np.argmin(np.abs(shares[1][between] - shares[0][i]))]
                found |= {(i, int(j)) for j in (between[0], nearest, between[-1])}
        self.found_pairs[number, level] = sorted(found)
        return self.found_pairs[number, level]

    def cell_limits(self, rows, number: int, level: float) -> dict:
        """Limits of every quantity in the events `rows` of one stratum: the hull over the pairs of cuts that may be right."""
        import numpy as np
        part = 1 - level
        if "ranks" not in self.stratum_cells:
            self.stratum_cells["ranks"] = {side: np.zeros(len(self.stratum), dtype=np.int64) for side in self.ladders}
            for side, ladders in self.ladders.items():
                for ladder, own in zip(ladders, self.rows):
                    self.stratum_cells["ranks"][side][own] = ladder.ranks()
        first, second = (self.stratum_cells["ranks"][side][rows] for side in ("reference", "quantized"))
        members, hull = Members(self.events, rows), {}
        for i, j in self.pairs(number, 1 - part * CHOICE_SHARE / 6):
            cell = Cell(members, first <= i, second <= j)
            for quantity in AT_THRESHOLD:
                hull.setdefault(quantity, []).append(cell.limits(quantity, 1 - part * (1 - CHOICE_SHARE)))
        return {q: None if None in found else (min(v[0] for v in found), max(v[1] for v in found)) for q, found in hull.items()}

    def limits(self, cell: Cell, number: int | None, level: float) -> dict:
        """The limits of every quantity of a cell at `level`. number: the bin of the cell, None for the whole sample."""
        import numpy as np
        if not self.target:
            return {q: cell.limits(q, level) for q in AT_THRESHOLD}
        nothing = dict.fromkeys(AT_THRESHOLD)
        if not cell.rows or self.problem(number):
            return nothing
        rows = cell.members.rows
        if not self.entry["per_bin"]:
            return self.cell_limits(rows, 0, level)
        if number is not None:
            return self.cell_limits(rows, number, level)
        # one choice per bin: the bins are independent parts of the whole sample
        z, parts, out = normal_quantile(level), [], {}
        _, before, after = self.decisions()
        for s in np.unique(self.stratum[rows]):
            inside = rows[self.stratum[rows] == s]
            own = Cell(Members(self.events, inside), before[inside], after[inside])
            parts.append((own, own.values(), self.cell_limits(inside, int(s), level)))
        value = cell.values()
        for quantity in AT_THRESHOLD[:3]:
            if value[quantity] is None or any(v[quantity] is None or found[quantity] is None for _, v, found in parts):
                out[quantity] = None
                continue
            share = [{"migrated_fraction": c.sum_of_sizes / cell.sum_of_sizes, "efficiency_change": c.net / cell.net,
                      "relative_efficiency_change": c.accepted["reference"] / max(cell.accepted["reference"], ROUNDING)}[quantity] for c, _, _ in parts]
            spread = [z * abs(v[quantity] - value[quantity]) * abs(s) / math.sqrt(max(c.effective_entries["all"], ROUNDING)) for s, (c, v, _) in zip(share, parts)]
            join = sum if self.events["unit"] is not None else lambda terms: math.sqrt(sum(t * t for t in terms))
            down, up = (join([abs(s) * abs(found[quantity][k] - v[quantity]) for s, (_, v, found) in zip(share, parts)] + spread) for k in (0, 1))
            out[quantity] = value[quantity] - down, value[quantity] + up
        out["relative_rejection_change"] = rejection_limits(out["relative_efficiency_change"])
        return out

    def problem(self, number: int | None) -> str | None:
        """Why the choice of the cuts has no limits in this bin (None: in the whole sample), or None."""
        problems = [self.problems[number]] if self.entry["per_bin"] and number is not None else self.problems
        return next((p for p in problems if p), None)


def number_or_null(value):
    return None if value is None or not math.isfinite(value) else float(value)


def ladder_report(threshold: Threshold, config: dict) -> list[dict]:
    """For each stratum and model: the cut, the events on it and the efficiencies of the two neighbouring cuts."""
    import numpy as np
    events, out = threshold.events, []
    names = [EVERY, *config["classes"]]
    for number, rows in enumerate(threshold.rows):
        entry = {"bin": bin_name(config, number) if threshold.entry["per_bin"] else None}
        for side, ladders in threshold.ladders.items():
            ladder, cut = ladders[number], threshold.cuts[side][number]
            tables = {name: ladder.efficiencies(np.where(member(events["class"][rows], config, name), events["weight"][rows], 0.0))
                      for name in names}
            passing = 0 if math.isnan(cut) else int((ladder.scores >= cut).sum())

            def reached(count):
                if not 0 <= count <= len(ladder.scores):
                    return None
                return {name: None if t is None else float(t[count - 1]) if count else 0.0 for name, t in tables.items()}
            entry[side] = {"score_cut": number_or_null(cut), "passes": "nothing" if passing == 0 else "part" if passing < len(ladder.scores)
                           else "everything", "events_at_the_cut": int((events[side][rows] == cut).sum()),
                           "distinct_scores_passing": passing, "efficiency": reached(passing),
                           "tighter_cut": reached(passing - 1), "looser_cut": reached(passing + 1)}
        out.append(entry)
    return out


# ---------------------------------------------------------------- cells, differences, number format

def bin_name(config: dict, number: int) -> list[float]:
    return config["bins"]["edges"][number:number + 2]


def member(classes, config: dict, name: str):
    import numpy as np
    return np.ones(len(classes), dtype=bool) if name == EVERY else classes == list(config["classes"]).index(name)


def cell_rows(events: dict, config: dict) -> dict:
    """(class, bin number or None) -> the rows of the cell."""
    import numpy as np
    bins = [None, *(range(len(config["bins"]["edges"]) - 1) if config["bins"] else ())]
    return {(name, b): np.flatnonzero(member(events["class"], config, name) & (True if b is None else events["bin"] == b))
            for name in (EVERY, *config["classes"]) for b in bins}


def unit_count(events: dict, rows) -> int:
    import numpy as np
    return len(rows) if events["unit"] is None else len(np.unique(events["unit"][rows]))


def quantile_limits(ordered, units: int, probability: float, level: float) -> tuple[float, float]:
    """One-sided limits of a quantile from the order statistics (binomial), with the units as the number of entries."""
    from scipy.stats import binom
    n = len(ordered)

    def value(rank):  # the rank among the units, carried over to the rows
        return float(ordered[min(max(math.ceil(rank / units * n - 1e-9), 1), n) - 1])
    high = int(binom.ppf(level, units, probability)) + 1
    low = int(binom.ppf(1 - level, units, probability))
    return value(low) if low >= 1 else 0.0, value(high) if high <= units else math.inf


def difference_report(ordered, signed, units: int, level: float) -> dict:
    if not len(ordered):
        return {"events": 0}
    n = len(ordered)
    return {"events": n, "median": float(ordered[math.ceil(0.5 * n) - 1]), "quantile_99": float(ordered[math.ceil(0.99 * n) - 1]),
            "quantile_99_upper_limit": number_or_null(quantile_limits(ordered, units, 0.99, level)[1]), "largest": float(ordered[-1]),
            "mean_signed": float(signed.mean()), "share_that_may_exceed_the_largest": 1 - (1 - level) ** (1 / units)}


def format_flags(events: dict, config: dict, warnings: list[str]) -> dict:
    """Per event: quantized score at an end; reference beyond the range by more than one step, and then stored at that end
    (clipped), on the other half of the range (wrapped) or elsewhere; reference beyond the range by one step or less."""
    import numpy as np
    raw, reference, declared = events["quantized_stored"], events["reference_stored"], config["number_format"]
    if declared:
        low, high, step = declared["minimum"], declared["maximum"], declared["step"]
        stored = SINGLE * max(abs(low), abs(high))  # a format with more than 24 bits does not survive single precision
        wrong = (raw < low - max(step / 2, stored)) | (raw > high + max(step / 2, stored))
        if wrong.any():
            raise InputError(f"{int(wrong.sum())} quantized score(s) lie outside the number_format [{low:g}, {high:g}], for example "
                             f"{raw[wrong][0]:g}; check the format, quantized_unit and quantized_transform")
        off = np.abs((raw - low) / step - np.round((raw - low) / step)) * step > max(0.01 * step, stored)
        if off.any():
            warnings.append(f"{int(off.sum())} quantized score(s) are no multiple of the step {step:g} of number_format: the format may not be "
                            "the one of the score")
        at_low, at_high = (raw - low < max(step / 4, stored)), (high - raw < max(step / 4, stored))
        slack = step * (1 + 1e-6) + stored
        below, above = reference < low - slack, reference > high + slack
        beyond, clipped = below | above, (at_low & below) | (at_high & above)
        middle = (low + high) / 2  # a zero lies within a step of the middle of a signed format: no sign of wrapping
        wrapped = ((below & (raw > middle + step)) | (above & (raw < middle - step))) & ~clipped
        flags = {"at_smallest": at_low, "at_largest": at_high, "beyond_the_range": beyond, "clipped": clipped, "wrapped": wrapped,
                 "other_overflow": beyond & ~clipped & ~wrapped,
                 "up_to_one_step_beyond": ((reference < low - stored) | (reference > high + stored)) & ~beyond}
        for key, text in (("wrapped", "came out on the other half of the range (overflow that wraps)"),
                          ("other_overflow", "were not stored at that end (an overflow set to zero, or a format with another end)")):
            if flags[key].any():
                warnings.append(f"{int(flags[key].sum())} event(s) with a reference beyond the range of number_format {text}")
        return flags
    ends = (raw == raw.min(), raw == raw.max()) if len(raw) else (raw < 0, raw < 0)
    return {"at_smallest": ends[0], "at_largest": ends[1]}


def format_report(events: dict, flags: dict, config: dict, rows_of: dict) -> dict:
    import numpy as np
    raw, declared = events["quantized_stored"], config["number_format"]
    ends = declared or ({"minimum": float(raw.min()), "maximum": float(raw.max())} if len(raw) else {})
    report = {"ends": ends, "ends_from": "declared number_format" if declared else "smallest and largest score of these events",
              "distinct_scores": {side: len(np.unique(events[side])) for side in ("reference", "quantized")}}
    distance = np.abs(events["quantized"] - events["reference"])
    if not declared:
        between = ~(flags["at_smallest"] | flags["at_largest"])
        beyond = (~between) & (distance > distance[between].max()) if between.any() else np.zeros(len(raw), dtype=bool)
        report["hint"] = {"events_at_an_end_that_differ_more_than_any_event_between_the_ends": int(beyond.sum()),
                          "note": "may be clipped; only a declared number_format can tell. Events just beyond the end are not found"}
    report["cells"] = []
    for (name, b), rows in rows_of.items():
        size, entry = np.abs(events["weight"][rows]), {"class": name, "bin": None if b is None else bin_name(config, b), "events": len(rows)}
        for key, flag in flags.items():
            chosen = flag[rows]
            entry[key] = {"events": int(chosen.sum()), "fraction": float(chosen.mean()) if len(rows) else None,
                          "weighted_fraction": float(size[chosen].sum() / size.sum()) if size.sum() > 0 else None}
        report["cells"].append(entry)
    return report


def reachable_report(events: dict, config: dict) -> dict:
    """The efficiencies that the distinct scores of the quantized model allow, for the whole sample."""
    import numpy as np
    ladder, shown = Ladder(events["quantized"]), config["list_efficiencies"]
    tables = {name: ladder.efficiencies(np.where(member(events["class"], config, name), events["weight"], 0.0))
              for name in (EVERY, *config["classes"])}
    count = len(ladder.scores)
    ties = np.diff(np.append(-1, ladder.ends))
    return {"distinct_scores": count, "largest_share_of_events_at_one_score": float(ties.max() / ties.sum()) if count else None,
            "listed": count <= shown,
            "note": None if count <= shown else f"{count} cuts, more than list_efficiencies ({shown}); the neighbours of each cut are under "
                                                "thresholds",
            "cuts": [{"score_cut": ladder.cut(i + 1), **{name: None if t is None else float(t[i]) for name, t in tables.items()}}
                     for i in range(count)] if count <= shown else []}


# ---------------------------------------------------------------- verdict

def judge(value, limits, corrected, minimum, maximum) -> str:
    """pass: the interval inside the tolerance; fail: the corrected interval outside; otherwise inconclusive."""
    low, high = -math.inf if minimum is None else minimum, math.inf if maximum is None else maximum
    if value is None or limits is None:
        return "inconclusive"
    if low <= limits[0] and limits[1] <= high:
        return "pass"
    return "fail" if corrected[0] > high or corrected[1] < low else "inconclusive"


def run(args) -> tuple[str, dict]:
    for path in (args.reference, args.quantized):
        existing_file(path)
    document = read_json_object(args.tolerances)
    try:
        import numpy as np
        import scipy.special  # noqa: F401
        import scipy.stats  # noqa: F401
    except ImportError as exc:
        return "missing-dependency", {"error": f"NumPy and SciPy are required: {exc}", "install": "python3 -m pip install numpy scipy"}
    config, defaults = check_config(document)
    warnings: list[str] = []
    events, inputs = load_events(args, config, warnings)
    level, rows_of = config["confidence_level"], cell_rows(events, config)
    flags = format_flags(events, config, warnings)
    signed = events["quantized"] - events["reference"]
    ordered = {key: np.sort(np.abs(signed[rows])) for key, rows in rows_of.items()}
    units = {key: unit_count(events, rows) for key, rows in rows_of.items()}
    differences = [{"class": name, "bin": None if b is None else bin_name(config, b),
                    **difference_report(ordered[name, b], signed[rows], units[name, b], level)} for (name, b), rows in rows_of.items()]
    thresholds, cells, bounds_of, chosen_at, separates_nothing = [], {}, {}, {}, {}
    for entry in config["thresholds"]:
        threshold = Threshold(entry, events, config)
        covered, before, after = threshold.decisions()
        inside = {key: rows[covered[rows]] for key, rows in rows_of.items()}
        own = {key: Cell(Members(events, rows), before[rows], after[rows]) for key, rows in inside.items()}
        cells[entry["name"]], chosen_at[entry["name"]] = own, threshold
        cuts = ladder_report(threshold, config)
        both = [c["reference"]["passes"] == c["quantized"]["passes"] != "part" for c in cuts]
        separates_nothing[entry["name"]] = {b: all(both) if b is None or not entry["per_bin"] else both[b] for _, b in rows_of}
        listed = []
        for (name, b), cell in own.items():
            values = cell.values()
            found = bounds_of[entry["name"], (name, b), level] = threshold.limits(cell, b, level)
            listed.append({"class": name, "bin": None if b is None else bin_name(config, b), "events": cell.rows,
                           "effective_entries": cell.effective_entries, "migrated_events": cell.migrated_rows,
                           "efficiency": cell.efficiency,
                           **{q: {"value": values[q], "limits": found[q] and [number_or_null(v) for v in found[q]]} for q in AT_THRESHOLD}})
        thresholds.append({"name": entry["name"], "kind": "target" if threshold.target else "declared cut", "target": threshold.target,
                           "events_without_a_cut": int((~covered).sum()), "cuts": cuts, "cells": listed})
        if any(side["passes"] == "nothing" for c in thresholds[-1]["cuts"] for side in (c["reference"], c["quantized"])):
            warnings.append(f"threshold {entry['name']!r}: no event passes the cut of one of the models (passes: nothing)")
    judged, not_judged = [], []
    for number, tolerance in enumerate(config["tolerances"]):
        for name in tolerance["thresholds"]:
            for key in rows_of:
                if key[0] == tolerance["class"] and (key[1] is None) <= (tolerance["bins"] != "each") and \
                        (key[1] is not None) <= (tolerance["bins"] != "overall"):
                    empty = not (cells[name][key].rows if name else len(rows_of[key]))
                    (not_judged if empty and key[1] is not None and config["empty_bins"] == "leave-out" else judged).append(
                        (number, tolerance, name, key))
    corrected = 1 - (1 - level) / max(len(judged), 1)
    results = []
    for number, tolerance, name, key in judged:
        quantity, bounds, reason = tolerance["quantity"], (tolerance["minimum"], tolerance["maximum"]), None
        rows, allowed = rows_of[key], bounds
        if name is not None:
            cell, value = cells[name][key], cells[name][key].values()[quantity]
            if (name, key, corrected) not in bounds_of:
                bounds_of[name, key, corrected] = chosen_at[name].limits(cell, key[1], corrected)
            limits, strict = (bounds_of[name, key, c][quantity] for c in (level, corrected))
            if not cell.rows:
                reason = "no event"
            elif value is None:
                reason = "the net weight of the class, or of the events that one of the models accepts, is not positive"
            elif separates_nothing[name][key[1]]:
                limits, reason = None, ("both models accept every event or both reject every event at this threshold: nothing was compared; "
                                        "check the cut and the scale of the scores")
            elif chosen_at[name].problem(key[1]):
                limits, reason = None, chosen_at[name].problem(key[1])
            elif limits is None:
                reason = (f"fewer than {MIN_ENTRIES} effective entries in the cell, or accepted by the reference for a relative change: too few events, "
                          "or a few heavy ones carry it")
        elif not len(rows):
            value = limits = strict = None
            reason = "no event"
        elif quantity == "largest_difference":
            value = float(ordered[key][-1])
            spare = SPARE_BITS * float(max(np.abs(events["reference"][rows]).max(), np.abs(events["quantized"][rows]).max()))
            limits = strict = (value, value)
            allowed = (bounds[0], bounds[1] + spare)
        elif quantity == "difference_quantile":
            p, n = tolerance["probability"], len(rows)
            value = float(ordered[key][math.ceil(p * n) - 1])
            limits, strict = (quantile_limits(ordered[key], units[key], p, c) for c in (level, corrected))
            if limits[1] == math.inf:
                reason = f"{units[key]} independent entries are too few for an upper limit of this quantile"
        else:  # clipped_fraction: a cell in which "beyond the range" is the change of the decision
            cell = Cell(Members(events, rows), np.zeros(len(rows), dtype=bool), flags["beyond_the_range"][rows])
            value = cell.values()["migrated_fraction"]
            limits, strict = (cell.limits("migrated_fraction", c) for c in (level, corrected))
            if value is None:
                reason = "all weights are 0"
            elif limits is None:
                reason = f"fewer than {MIN_ENTRIES} effective entries: too few events, or a few heavy ones carry the cell"
        verdict = judge(value, limits, strict, *allowed)
        if verdict == "inconclusive" and reason is None:
            reason = "the interval reaches across the tolerance: more events, or another tolerance declared beforehand, are needed"
        results.append({"tolerance": number, "quantity": quantity, "probability": tolerance["probability"], "threshold": name, "class": key[0],
                        "bin": None if key[1] is None else bin_name(config, key[1]), "value": number_or_null(value),
                        "limits": limits and [number_or_null(v) for v in limits], "minimum": bounds[0], "maximum": bounds[1],
                        "verdict": verdict, "reason": reason if verdict == "inconclusive" else None})
    found = {r["verdict"] for r in results}
    verdict = "fail" if "fail" in found else "inconclusive" if "inconclusive" in found or not found else "pass"
    if not_judged:
        warnings.append(f"{len(not_judged)} empty bin(s) are not judged (empty_bins: leave-out)")
    unused = [t["name"] for t in config["thresholds"] if not any(t["name"] in c["thresholds"] for c in config["tolerances"])]
    if unused:
        warnings.append(f"threshold(s) {unused} are reported, but no tolerance refers to them")
    status = {"pass": "ok", "fail": "failed", "inconclusive": "incomplete"}[verdict]
    return status, {
        "verdict": verdict, "input_status_labels": inputs.pop("status_labels"),
        "scope": "these scores and events only: not timing, resources, the input format of the link or the firmware itself",
        "judged": results, "confidence_level": level, "confidence_level_of_fail": corrected, "inputs": inputs, "differences": differences,
        "thresholds": thresholds, "reachable_efficiencies": reachable_report(events, config),
        "number_format": format_report(events, flags, config, rows_of), "config": document, "defaults_used": defaults, "warnings": warnings}


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reference", required=True, metavar="FILE", help="scored sample of the floating-point model")
    parser.add_argument("--quantized", required=True, metavar="FILE", help="scored sample of the quantized model, same ids")
    parser.add_argument("--tolerances", required=True, metavar="FILE",
                        help="JSON with the declared tolerances, thresholds and columns (see above); no tolerance has a default")
    add_status_argument(parser)
    args = parser.parse_args(argv)
    try:
        status, report = run(args)
    except table_reader.MissingDependency as exc:
        status, report = "missing-dependency", {"error": str(exc), "install": exc.install}
    except (InputError, evaluation.InputError, table_reader.TableError, OverflowError) as exc:
        status, report = "rejected", {"error": str(exc)}
    print(json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False))
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Validate a trigger emulation: path decisions event by event, and the online inputs it is fed with.

bits: --recorded FILE --emulation FILE --key run --key event [--path NAME ...] [--confidence-level 0.95] [--max-listed 1000]
  recorded: the data taken by the experiment. Both files hold one row per event: the key columns (integers or text,
  together unique) and one column of 0/1 (or JSON true/false) per trigger path. Without --path, every column that is not
  a key is a path, and both files must have the same ones. Compare decisions of the same kind: the emulated decision
  knows no prescale, so the recorded one must be the decision before prescales.
  Rows are matched by key, never by order. Two keys match only if every key column holds the same integer or the same
  text, character by character. A CSV key column is read as integers only if every entry is a plain integer of 64 bits
  (5, -3); with any other entry (355100_1_23, 007, +5, -0) the whole column is text, and nothing is converted. It is
  also read as text if the other file holds texts. Refused, with the reason: decimal numbers (1.5, 1e5, nan), empty entries, texts with blanks at the start or end, and a column of
  integers in one file and of texts in the other. Byte strings (NumPy, ROOT) are read as UTF-8 text, or refused.
  An event in one file only makes the comparison incomplete: it is refused, unless --unmatched report leaves such events
  out and counts them.
  Per path: agreeing and disagreeing events, the disagreement rate with its central Clopper-Pearson interval, and a
  one-sided upper limit at the same level. No disagreement gives an upper limit (result "upper-limit", rate null). The same numbers
  are given for the events in which either decision fired: a rare path agrees trivially in all the others.
online-inputs: --recorded FILE --emulation FILE --input NAME ... --alpha A --data-source S --samples independent
               [--bin-by VARIABLE=e0,e1,... ...]
  Two-sample Kolmogorov-Smirnov comparison of each online input, in every bin of the declared variables (product of the
  bins, low edge included, high edge not). The two samples must be independent sets of events: emulating the very events
  of the data makes the test blind, compare those with 'bits' or event by event. The data must be unbiased (zero-bias or
  an unbiased stream); weighted events are not supported (hep-statistics two_sample.py takes weights, for small samples).
  Statistic from core/stats/distribution_tests.py; p-value: exact up to 10000 events in the larger sample, above that the
  Kolmogorov distribution at n m/(n + m) events. With ties (digitized inputs) the p-value is an upper bound where both
  files round a value in the same way: such a test flags too rarely. Other steps or another rounding in one file are flagged.
  A column stored in single or half precision in one file is compared at that precision in both, with a warning if this
  changed a number; the edges of --bin-by are rounded alike. Single precision is also recognized in doubles, JSON and CSV
  if every number of the column is a float32 number in one of these forms: all digits (%.17g), the shortest text, or 7, 8
  or 9 significant digits (%.7g, %.8g, %.9g). With 7 or 8 digits the other file is rounded to these digits, too. Text
  with 6 digits or less (%.6g) is compared at 7 digits, so a digitized input whose numbers need more, such as 1/3, is
  flagged. Not recognized, so that equal digitized numbers can be flagged: fixed point with 6 decimals (%f), which can
  pass for text with 7 digits, and the warning then says so; single precision written with 10 to 16 digits (%.12g, %.15g),
  against doubles; doubles written with 7 to 16 digits, against the full doubles, and with 7 or 8 digits also against
  single precision; a column of whole numbers up to 2^24 only; integers of a .npz or ROOT file; a column with one number in another form; and half precision, unless a .npz or
  ROOT column has that type. In these cases round the column alike in both files. If the rounding step is large for the
  values (narrow, far from 0), the warning advises to subtract a constant: do it in full precision, before the values are
  stored in the lower one, and in both files. Never subtract it from the stored values: the lost digits do not come back,
  the test flags the rounding as a difference, and no warning can say so. Without the original values, state the step as
  the limit of the comparison.
  flagged: p < alpha in one test; flagged_family: after Holm's correction for all tests of the run.
  critical_distance is the smallest distance that is flagged in one test (exact up to 1e6 pairs of events, else the
  large-sample law): an unflagged test excludes nothing smaller. It is null, with can_flag false, when the samples are too
  small to flag any difference.

Files: JSON (an object of equally long columns), CSV with a header, NumPy .npz, or ROOT with --tree (needs uproot). A JSON
file may carry "status_label", which is passed on.
Output: one JSON report. ok is true when the comparison was made; it is no verdict on the emulation: read
disagreeing_events, flagged and not_tested. The block contract holds the entries for online_inputs of a trigger-design.
Exit codes: 0 ok; 1 refused; 2 bad input; 3 missing dependency (uproot). Needs NumPy and SciPy.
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
import csv
import functools
import hashlib
import itertools
import json
import math
import re
import sys
from decimal import Decimal
from pathlib import Path

import numpy as np
from scipy import stats

PLUGIN = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
sys.path.insert(0, str(PLUGIN))
from core.stats.distribution_tests import Pooled, Statistic  # noqa: E402
from core.stats.tail_estimation import clopper_pearson, one_sided_upper  # noqa: E402
from core.status import ARTIFACT_LABELS, DEFAULT_LABEL, exit_code  # noqa: E402

LABEL = "[General method]"
EXACT_CELLS = 1_000_000  # product of the two sample sizes up to which the critical distance is exact
EXACT_LIMIT = 10_000  # events in the larger sample up to which the exact Kolmogorov-Smirnov p-value is computed
UNBIASED_SOURCES = ("zero-bias", "unbiased-stream")


class InputError(ValueError):
    """unusable input: exit 2"""


class Refusal(ValueError):
    """readable input for which the comparison would not be valid: exit 1"""


class MissingDependency(RuntimeError):
    """an optional package is needed: exit 3"""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"ok": False, "status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


# ------------------------------------------------------------------------------------------------------- files
def _unique_keys(pairs):
    names = [name for name, _ in pairs]
    if len(set(names)) != len(names):
        raise InputError(f"JSON object with a repeated name: {sorted({n for n in names if names.count(n) > 1})}")
    return dict(pairs)


def _no_constant(text):
    raise InputError(f"{text} is not a number")


INTEGER = re.compile(r"[+-]?[0-9]+")
PLAIN_INTEGER = re.compile(r"0|-?[1-9][0-9]*")  # the one way to write an integer: equal texts and equal numbers are the same thing
NUMBER = re.compile(r"[+-]?(?:(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:e[+-]?[0-9]+)?|nan|inf|infinity)", re.IGNORECASE)


class CsvColumns(dict):
    """Columns of a CSV file by name, read as numbers where possible. texts: the entries as they stand in the file, for the event keys."""

    def __init__(self, texts: dict):
        super().__init__((name, _text_column([text.strip() for text in column])) for name, column in texts.items())
        self.texts = texts


def _integers(texts):
    """64-bit integers, or None if they do not fit."""
    values = [int(text) for text in texts] if max(map(len, texts)) <= 20 else [2**64]
    for kind in (np.int64, np.uint64):
        if np.iinfo(kind).min <= min(values) and max(values) <= np.iinfo(kind).max:
            return np.array(values, dtype=kind)
    return None


def _text_column(texts):
    """CSV column as integers when every entry is one, else as numbers, else as text. Only ASCII digits, sign, point and exponent make a
    number: Python also takes 1_5 for 15. Digits after a leading zero (007) are a label, so such a column stays text."""
    if any(len(text) > 1 and text[0] == "0" and text.isdecimal() for text in texts):
        return np.array(texts)
    if texts and all(map(INTEGER.fullmatch, texts)) and (values := _integers(texts)) is not None:
        return values
    return np.array(texts).astype(float) if all(map(NUMBER.fullmatch, texts)) else np.array(texts)


def _csv_key(texts, name, path):
    """Event-key column of a CSV file: integers if every entry is written as a plain integer, else the texts as they stand."""
    stripped = [text.strip() for text in texts]
    if "" in stripped:
        raise InputError(f"{path}: key column '{name}' has an empty entry")
    if all(map(PLAIN_INTEGER.fullmatch, stripped)) and (values := _integers(stripped)) is not None:
        return values
    if all(map(NUMBER.fullmatch, stripped)) and not all(map(INTEGER.fullmatch, stripped)):
        example = next(text for text in stripped if not INTEGER.fullmatch(text))
        raise InputError(f"{path}: key column '{name}' holds decimal numbers, for example {example}: the same number can be written in several "
                         "ways, and different ones can be equal after rounding. A stable key is an integer or a text")
    padded = next((text for text, bare in zip(texts, stripped) if text != bare), None)
    if padded is not None:
        raise InputError(f"{path}: key column '{name}' holds texts, and {padded!r} has blanks at its start or end: remove them, or it is not "
                         "clear which texts are equal")
    return np.array(texts)


def _read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as stream:
        rows = csv.reader(stream)
        header = [name.strip() for name in next(rows, [])]
        if not header or "" in header or len(set(header)) != len(header):
            raise InputError(f"{path}: the header needs distinct, non-empty column names")
        body = [row for row in rows if row]
    if any(len(row) != len(header) for row in body):
        raise InputError(f"{path}: a row has another number of fields than the header")
    columns = list(zip(*body)) if body else [()] * len(header)
    return CsvColumns(dict(zip(header, columns)))


def _root_columns(tree):
    """Column name -> array, each branch read by itself. arrays() and iterate() of uproot evaluate the formulas (aliases)
    that a TTree stores, as Python code of whoever wrote the file; an RNTuple stores none."""
    if tree.classname == "ROOT::RNTuple":
        return dict(tree.arrays(library="np"))
    skip = ("UnknownInterpretation", "AsGrouped")  # not readable, or only the parent of the branches that hold the data
    names = dict.fromkeys(name for name, branch in tree.iteritems(recursive=True, full_paths=False)
                          if type(branch.interpretation).__name__ not in skip)
    # members of split objects can share a name; as with arrays(), a name stands for tree[name], not for the last of them
    # and has the entries of the tree: a branch that was filled alone can hold more
    return {name: tree[name].array(library="np", entry_stop=tree.num_entries) for name in names}


def _read_root(path, tree):
    try:
        import uproot
    except ImportError:
        raise MissingDependency("reading ROOT files needs the optional package uproot; install it, or convert the tree to "
                                "CSV, JSON or .npz") from None
    if tree is None:
        raise InputError(f"{path}: name the tree with --tree")
    with uproot.open(path) as handle:
        try:
            found = handle[tree] if tree in handle else None
        except AttributeError:  # uproot, for a name below a tree, such as tree/branch
            found = None
        if found is None:
            raise InputError(f"{path}: no tree '{tree}'")
        kind = getattr(found, "classname", type(found).__name__)
        if not (kind == "ROOT::RNTuple" or isinstance(found, uproot.behaviors.TTree.TTree)):  # TNtuple, TChain and own classes are TTrees
            raise InputError(f"{path}: '{tree}' is a {kind}, not a TTree or an RNTuple")
        return _root_columns(found)


def read_input(path: Path, tree: str | None = None):
    """(contents by name, sha256) of a JSON, CSV, .npz or ROOT file. JSON values are returned as they are."""
    try:
        with open(path, "rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        kind = path.suffix.lower()
        if kind == ".json":
            doc = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys, parse_constant=_no_constant)
            if not isinstance(doc, dict):
                raise InputError(f"{path}: the JSON document must be an object")
        elif kind == ".csv":
            doc = _read_csv(path)
        elif kind == ".npz":
            with np.load(path, allow_pickle=False) as archive:
                doc = {name: archive[name] for name in archive.files}
        elif kind == ".root":
            doc = _read_root(path, tree)
        else:
            raise InputError(f"{path}: unknown file type '{path.suffix}'; use .json, .csv, .npz or .root")
    except (InputError, MissingDependency):
        raise
    except Exception as exc:  # the readers raise many types on damaged files; each means an unreadable input
        raise InputError(f"cannot read {path}: {exc}") from None
    return doc, digest


def status_labels(given: str | None, documents) -> tuple[str, list]:
    """(status_label, all labels): the label of --status, else the one the files carry; every label is passed on."""
    labels = [given] if given else []
    for doc in documents:
        carried = doc.get("status_label", [])
        if isinstance(carried, np.ndarray):
            carried = carried.tolist()
        for label in carried if isinstance(carried, list) else [carried]:
            if not isinstance(label, str) or label not in ARTIFACT_LABELS:
                raise InputError(f"unknown status_label {label!r}; known: {', '.join(ARTIFACT_LABELS)}")
            if label not in labels:
                labels.append(label)
    labels = labels or [DEFAULT_LABEL]
    if given is None and len(labels) > 1:
        raise InputError(f"the files carry different status labels {labels}: name the label of the result with --status")
    return labels[0], labels


def _decoded(column, name, path):
    """Byte strings, or Python texts in an object column, as a text column. Different byte strings give different texts."""
    values = column.ravel().tolist()
    if all(isinstance(value, bytes) for value in values):
        try:
            values = [value.decode("utf-8") for value in values]
        except UnicodeDecodeError:
            raise InputError(f"{path}: column '{name}' holds byte strings that are not UTF-8 text: decode them before, or write integers") from None
    elif not all(isinstance(value, str) for value in values):
        return column
    if any("\0" in value for value in values):  # NumPy drops them at the end
        raise InputError(f"{path}: column '{name}' holds a text with a null character")
    return np.array(values, dtype=str).reshape(column.shape)


def _columns(doc, names, path):
    missing = [name for name in names if name not in doc]
    if missing:
        raise InputError(f"{path}: no column {missing}")
    columns = {}
    for name in names:
        try:
            column = np.asarray(doc[name])
            if isinstance(doc[name], list) and doc[name] and all(type(v) is int for v in doc[name]):  # never through a float
                column = np.array(doc[name], dtype=np.int64 if max(doc[name]) < 2**63 else np.uint64)
        except OverflowError:
            raise InputError(f"{path}: column '{name}' holds integers outside 64 bits: write them as text") from None
        except ValueError:
            column = np.empty(0, dtype=object)
        if column.dtype.kind in "SO" and column.size:
            column = _decoded(column, name, path)
        if column.ndim != 1 or column.dtype.kind not in "biufU":
            if isinstance(doc[name], (list, np.ndarray)) and len(doc[name]) == 0:
                column = np.empty(0)
            else:
                raise InputError(f"{path}: column '{name}' must be a list of numbers or texts of one type")
        if isinstance(doc[name], list) and column.dtype.kind != "b" and any(isinstance(v, bool) for v in doc[name]):
            if column.dtype.kind not in "iu" or not all(type(v) in (bool, int) for v in doc[name]):
                raise InputError(f"{path}: column '{name}' mixes types")
        if isinstance(doc[name], list) and column.dtype.kind == "U" and not all(isinstance(v, str) for v in doc[name]):
            raise InputError(f"{path}: column '{name}' mixes types")
        columns[name] = column
    sizes = {column.size for column in columns.values()}
    if len(sizes) > 1:
        raise InputError(f"{path}: the columns have different lengths")
    if sizes == {0}:
        raise InputError(f"{path}: no events")
    return columns


def _keys(doc, names, path):
    """Key columns: integers of 64 bits or texts."""
    columns = {name: _csv_key(doc.texts[name], name, path) if isinstance(doc, CsvColumns) else column for name, column in _columns(doc, names, path).items()}
    for name, column in columns.items():
        if column.dtype.kind in "fb":
            raise InputError(f"{path}: key column '{name}' holds decimal numbers or true/false: a stable key is an integer or a text")
        listed = doc.texts[name] if isinstance(doc, CsvColumns) else doc[name]
        if column.dtype.kind == "U" and isinstance(listed, (list, tuple)) and any("\0" in text for text in listed):  # NumPy drops them at the end
            raise InputError(f"{path}: key column '{name}' holds a text with a null character")
    return columns


def _pair_keys(recorded, emulation, names, paths):
    """Key columns of both files, each pair of one kind. A CSV file does not say whether 12 is a number or a text: it is what it is in
    the other file."""
    ours, theirs = _keys(recorded, names, paths[0]), _keys(emulation, names, paths[1])
    for name in names:
        for columns, others, doc in ((ours, theirs, recorded), (theirs, ours, emulation)):
            if columns[name].dtype.kind != "U" and others[name].dtype.kind == "U":
                if not isinstance(doc, CsvColumns):
                    raise InputError(f"key column '{name}' holds integers in one file and texts in the other, for example {str(others[name][0])!r}: write it "
                                     "in the same way in both files")
                columns[name] = np.array([text.strip() for text in doc.texts[name]])
    return [ours[name] for name in names], [theirs[name] for name in names]


def _numbers(column, name, path):
    if column.dtype.kind not in "iuf" or not np.all(np.isfinite(column)):
        raise InputError(f"{path}: column '{name}' must hold finite numbers")
    return column.astype(float)


def _precision(column, exact=False):
    """(floating-point type, significant digits or None) of the numbers in a column. The type is its own, or float32 for doubles and integers that are
    all float32 numbers in one of these forms: the number itself (0.10000000149011612), its shortest text (0.1) or its text with 9 digits (0.100000001),
    which keep the number, or its text with 7 or 8 digits, which does not always: then the digits are given, too. Whole numbers up to 2^24 are the same in
    every type and do not count. exact: integers of a binary file, which nobody has rounded."""
    if column.dtype.kind == "f" and column.dtype.itemsize < 8:
        return np.dtype(f"f{column.dtype.itemsize}"), None
    whole, column = column.dtype.kind != "f", column.astype(float)

    def fits(digits, values):
        with np.errstate(over="ignore"):
            single = values.astype(np.float32)
        if digits:
            return np.array_equal(_with_digits(single, digits), values)
        same = (single == values) | (single.astype(str).astype(float) == values)
        return np.all(same) or np.array_equal(_with_digits(single[~same], 9), values[~same])
    if not (whole and exact) and np.any((column % 1 != 0) | (np.abs(column) > 2.0 ** 24)):
        for digits in (None,) if whole else (7, 8, None):  # a float32 text of 7 or 8 digits without point or exponent has lost nothing
            if fits(digits, column[:1000]) and fits(digits, column):
                return np.dtype(np.float32), digits
    return np.dtype(np.float64), None


def _with_digits(values, digits):
    """values as doubles, written with this number of significant digits and read again."""
    return np.array([float(f"{v:.{digits}g}") for v in np.asarray(values, dtype=float).tolist()], dtype=float)


def _rounded(values, precision, digits=None):
    """values as doubles, rounded to the numbers of a floating-point type and then to the digits; those beyond the range of the type stay as they are."""
    values = np.asarray(values, dtype=float)
    with np.errstate(over="ignore"):
        rounded = values.astype(precision).astype(float)
    if digits:
        rounded = _with_digits(rounded, digits)
    return np.where(np.isfinite(rounded), rounded, values)


def _decisions(doc, column, name, path):
    good = column.dtype.kind in "biuf" and np.all((column == 0) | (column == 1))
    if good and column.dtype.kind == "f" and isinstance(doc, CsvColumns):  # 1e-400 is 0 and 0.99999999999999999999 is 1 only after rounding
        good = all(text.strip() in ("0", "1", "0.0", "1.0") or Decimal(text.strip()) in (0, 1) for text in doc.texts[name])
    if not good:
        raise InputError(f"{path}: path '{name}' must hold 0 or 1 in every event")
    return column.astype(bool)


# -------------------------------------------------------------------------------------------------------- bits
def match_events(data_keys: list, emulation_keys: list):
    """Row numbers (data, emulation) of the events in both samples, ordered by key, and the rows without a partner. The columns come from
    _pair_keys: integers in both files, or texts in both."""
    size = data_keys[0].size
    code = np.zeros(size + emulation_keys[0].size, dtype=np.int64)
    for ours, theirs in zip(data_keys, emulation_keys):
        if ours.dtype.kind != "U" and ours.dtype != theirs.dtype:  # int64 with uint64 would be compared as float
            ours, theirs = ours.astype(object), theirs.astype(object)
        inverse = np.unique(np.concatenate([ours, theirs]), return_inverse=True)[1]
        code = np.unique(code * (inverse.max() + 1) + inverse, return_inverse=True)[1]
    for name, codes, keys in (("recorded", code[:size], data_keys), ("emulation", code[size:], emulation_keys)):
        order = np.argsort(codes, kind="stable")
        repeated = order[1:][np.diff(codes[order]) == 0]
        if repeated.size:
            raise InputError(f"the {name} file holds {repeated.size} rows with a repeated event key, for example "
                             f"{[column[repeated[0]].item() for column in keys]}")
    _, rows, partners = np.intersect1d(code[:size], code[size:], assume_unique=True, return_indices=True)
    return (rows, partners, np.setdiff1d(np.arange(size), rows, assume_unique=True),
            np.setdiff1d(np.arange(code.size - size), partners, assume_unique=True))


def disagreement(disagreeing: int, events: int, level: float) -> dict:
    """Rate with a Clopper-Pearson interval; with no disagreement only an upper limit, no rate."""
    if events == 0:
        return {"events": 0, "disagreeing_events": 0, "result": "no-events", "disagreement_rate": None, "interval": None, "upper_limit": None}
    return {"events": events, "disagreeing_events": disagreeing, "result": "measured" if disagreeing else "upper-limit",
            "disagreement_rate": disagreeing / events if disagreeing else None,
            "interval": list(clopper_pearson(disagreeing, events, level)),
            "upper_limit": one_sided_upper(disagreeing, events, level)}


def compare_bits(data_bits: dict, emulation_bits: dict, level: float) -> tuple[list, np.ndarray]:
    """Per path the agreement of two boolean arrays over the same events, and the events with any disagreement."""
    rows, differs_anywhere = [], None
    for name, recorded in data_bits.items():
        emulated = emulation_bits[name]
        differs = recorded != emulated
        differs_anywhere = differs if differs_anywhere is None else differs_anywhere | differs
        fired = int(np.count_nonzero(recorded | emulated))
        count = int(np.count_nonzero(differs))
        rows.append({"path": name, **disagreement(count, differs.size, level), "agreeing_events": differs.size - count,
                     "fired_in_data_only": int(np.count_nonzero(recorded & ~emulated)),
                     "fired_in_emulation_only": int(np.count_nonzero(emulated & ~recorded)),
                     "among_events_fired_in_either": disagreement(count, fired, level)})
    return rows, np.flatnonzero(differs_anywhere)


def run_bits(args, recorded, emulation):
    if len(set(args.key)) != len(args.key):
        raise InputError("--key names a column twice")
    paths = args.path
    if paths is None:
        found = [[name for name in doc if name not in (*args.key, "status_label", "note")] for doc in (recorded, emulation)]
        if set(found[0]) != set(found[1]):
            raise InputError(f"the files hold different path columns: {sorted(set(found[0]) ^ set(found[1]))}; choose with --path")
        paths = found[0]
    if not paths or len(set(paths)) != len(paths) or set(paths) & set(args.key):
        raise InputError("name at least one path column, each once and none of them a key")
    ours, theirs = _columns(recorded, [*args.key, *paths], args.recorded), _columns(emulation, [*args.key, *paths], args.emulation)
    data_keys, emulation_keys = _pair_keys(recorded, emulation, args.key, (args.recorded, args.emulation))
    rows, partners, data_only, emulation_only = match_events(data_keys, emulation_keys)

    def key_of(columns, row):
        return {name: column[row].item() for name, column in zip(args.key, columns)}
    unmatched = {"data_only": int(data_only.size), "emulation_only": int(emulation_only.size),
                 "examples": {"data_only": [key_of(data_keys, i) for i in data_only[:5]],
                              "emulation_only": [key_of(emulation_keys, i) for i in emulation_only[:5]]}}
    if (data_only.size or emulation_only.size) and args.unmatched == "refuse":
        raise Refusal(f"{data_only.size} events are only in the data and {emulation_only.size} only in the emulation, for example "
                      f"{json.dumps(unmatched['examples'])}; --unmatched report leaves them out and counts them")
    if not rows.size:
        raise Refusal("no event is in both files")
    fired = {name: _decisions(recorded, ours[name], name, args.recorded)[rows] for name in paths}
    emulated = {name: _decisions(emulation, theirs[name], name, args.emulation)[partners] for name in paths}
    table, events = compare_bits(fired, emulated, args.confidence_level)
    listed = [{"key": key_of(data_keys, rows[i]), "paths": {name: {"recorded": int(fired[name][i]), "emulation": int(emulated[name][i])}
                                                       for name in paths if fired[name][i] != emulated[name][i]}}
              for i in events[:args.max_listed]]
    warnings = []
    if data_only.size or emulation_only.size:
        warnings.append("events without a partner are left out: the rates hold only if the loss does not depend on the decision")
    never = [row["path"] for row in table if not row["among_events_fired_in_either"]["events"]]
    if never:
        warnings.append(f"no event fired {never} in either file: their agreement says nothing about accepted events")
    if len(events) > len(listed):
        warnings.append(f"{len(events)} events disagree, {len(listed)} are listed (--max-listed)")
    return {"key_columns": args.key, "confidence_level": args.confidence_level,
            "interval_method": "Clopper-Pearson, central; upper_limit one-sided at the same level", "events_compared": int(rows.size),
            "unmatched_events": unmatched, "paths": table,
            "any_path": disagreement(len(events), int(rows.size), args.confidence_level),
            "disagreeing_events": listed, "disagreeing_events_total": len(events),
            "contract": {"online_inputs": {"emulator_agreement": [
                {"path": row["path"], "agreeing_events": row["agreeing_events"], "events": row["events"]} for row in table]}}}, warnings


# ----------------------------------------------------------------------------------------------- online inputs
@functools.lru_cache(maxsize=256)
def _critical_distance(first: int, second: int, alpha: float) -> tuple[float | None, str]:
    """(smallest distance with p < alpha, method). Exact for small samples; None when even separated samples have p >= alpha."""
    if max(first, second) > EXACT_LIMIT or first * second > EXACT_CELLS:
        return float(stats.kstwo.isf(alpha, max(1, round(first * second / (first + second))))), "large-sample"
    first, second = sorted((first, second))
    whole = math.lcm(first, second)
    up, across = whole // first, whole // second  # step of the difference of the two cumulative counts, in units of 1/whole
    # smallest limit that all orderings of the events reach with a probability below alpha
    low, high = 0, whole + 1  # p(low) >= alpha; nothing reaches whole + 1
    while high - low > 1:
        middle = (low + high) // 2
        if _probability_to_reach(middle, first, second, up, across) < alpha:
            high = middle
        else:
            low = middle
    if high > whole:
        return None, "exact"
    values = np.abs(up * np.arange(first + 1)[:, None] - across * np.arange(second + 1)[None, :])
    return int(values[values >= high].min()) / whole, "exact"


def _probability_to_reach(limit: int, first: int, second: int, up: int, across: int) -> float:
    """P(largest |up i - across j| >= limit) over the equally likely orderings of first and second events: one minus the share of the
    lattice paths that stay below the limit, counted row by row and rescaled."""
    paths = np.zeros(second + 1)
    positions = across * np.arange(second + 1)
    paths[positions < limit] = 1.0
    scale = 0.0
    for i in range(1, first + 1):
        inside = np.abs(up * i - positions) < limit
        paths = np.cumsum(paths * inside) * inside
        largest = paths.max()
        if not largest > 0.0:
            return 1.0
        paths /= largest
        scale += math.log(largest)
    if not paths[-1] > 0.0:
        return 1.0
    every = math.lgamma(first + second + 1) - math.lgamma(first + 1) - math.lgamma(second + 1)
    return 1.0 - math.exp(min(0.0, math.log(paths[-1]) + scale - every))


def _distance(first, second) -> float:
    return float(Statistic("ks", Pooled([first, second])).observed())


def kolmogorov_smirnov(first: np.ndarray, second: np.ndarray, alpha: float) -> dict:
    """Two-sample statistic (core), p-value, and the smallest distance that has p < alpha."""
    distance = _distance(first, second)
    effective = max(1, round(first.size * second.size / (first.size + second.size)))
    exact = max(first.size, second.size) <= EXACT_LIMIT
    if exact:
        p_value = float(stats.ks_2samp(first, second, method="exact").pvalue)
    else:
        p_value = float(stats.kstwo.sf(distance, effective))
    critical, method = _critical_distance(int(first.size), int(second.size), alpha)
    return {"distance": distance, "p_value": min(1.0, max(0.0, p_value)), "p_value_method": "exact" if exact else "large-sample",
            "critical_distance": critical, "critical_distance_method": method, "can_flag": critical is not None, "flagged": bool(p_value < alpha)}


def _holm(p_values, alpha):
    order = np.argsort(p_values, kind="stable")
    rejected = np.zeros(len(p_values), dtype=bool)
    for rank, index in enumerate(order):
        if p_values[index] >= alpha / (len(p_values) - rank):
            break
        rejected[index] = True
    return rejected


def _bin_declarations(texts):
    bins = {}
    for text in texts or []:
        name, _, edges = text.partition("=")
        try:
            values = [float(v) for v in edges.split(",")]
        except ValueError:
            values = []
        if not name or name in bins or len(values) < 2 or not all(map(math.isfinite, values)) or any(b <= a for a, b in itertools.pairwise(values)):
            raise InputError(f"--bin-by {text!r}: give VARIABLE=e0,e1,... once per variable, with increasing finite edges")
        bins[name] = values
    return bins


def run_online_inputs(args, recorded, emulation):
    if args.samples == "same-events":
        raise Refusal("data and emulation of the same events are not independent samples, and the two-sample test would hardly "
                      "ever flag: compare them event by event ('bits' for decisions), or emulate another sample")
    if args.data_source == "enhanced-bias-weighted":
        raise Refusal("enhanced-bias data need their weights, which this unweighted test does not use: take a zero-bias or "
                      "unbiased-stream sample, or hep-statistics two_sample.py with weights")
    bins = _bin_declarations(args.bin_by)
    if len(set(args.input)) != len(args.input):
        raise InputError("--input names a column twice")
    names = list(dict.fromkeys([*args.input, *bins]))
    files = [(_columns(doc, names, path), path) for doc, path in ((recorded, args.recorded), (emulation, args.emulation))]
    samples = [{name: _numbers(column, name, path) for name, column in columns.items()} for columns, path in files]
    # the same number stored in single and in double precision differs: compare at the lower of the two precisions
    warnings, rounded_edges = [], {}
    for name in names:
        forms = [_precision(columns[name], isinstance(doc[name], np.ndarray) and not isinstance(doc, CsvColumns)) for (columns, _), doc in zip(files, (recorded, emulation))]
        precision, digits = min(forms, key=lambda form: (form[0].itemsize, form[1] or 9))
        rounded = [_rounded(sample[name], precision, digits) for sample in samples]
        # the different numbers that the rounding changes: markers such as 0 or -999 are exact in every type, and any other one counts once
        changed = np.unique(np.concatenate([sample[name][sample[name] != values] for sample, values in zip(samples, rounded)]))
        if changed.size:
            typical = float(np.median(np.abs(changed)))
            step = float(np.spacing(min(precision.type(typical), np.nextafter(np.finfo(precision).max, precision.type(0)))))
            resolution, stored = float(np.finfo(precision).eps), precision.name
            if digits:
                step, resolution = max(step, 10.0 ** (math.floor(math.log10(typical)) + 1 - digits)), 10.0 ** (1 - digits)
                stored += f" with {digits} digits"
            half = changed.size // 2
            width = float(np.min(changed[half:] - changed[:changed.size - half]))  # the shortest interval with half of them: a narrow peak beside a tail counts
            warnings.append(f"'{name}': the numbers of one file have only {precision.name} precision{f' and {digits} digits' if digits else ''}, those of the other have more: both were rounded to "
                            f"{stored} before the comparison, and relative differences below {resolution:.0e} are not seen, "
                            f"here steps of {step:.2g} at {typical:.3g}, the median size of the changed numbers"
                            + (f", which is {step / width:.2g} of the shortest interval with half of them. If the original values still exist, subtract a constant from them in full "
                               f"precision, before they are stored in {precision.name}, and the same constant from the other file. Do not subtract it from the stored values: the "
                               "lost digits do not come back, and the test then flags the rounding as a difference. Without the original values leave both files as they are, and "
                               "state that differences below this step are not seen" if 0 < 0.01 * width < step else ""))
        for sample, values in zip(samples, rounded):
            sample[name] = values
        if name in bins:
            rounded_edges[name] = _rounded(bins[name], precision, digits)
    # bin number of every event in the product of the declared bins, -1 outside
    shape = [len(edges) - 1 for edges in bins.values()]
    cells = []
    for sample in samples:
        cell = np.zeros(sample[args.input[0]].size, dtype=np.int64)
        for (name, edges), size in zip(rounded_edges.items(), shape):
            index = np.searchsorted(edges, sample[name], side="right") - 1
            cell = np.where((cell < 0) | (index < 0) | (index >= size), -1, cell * size + index)
        cells.append(cell)
    tests, not_tested = [], []
    for number, position in enumerate(itertools.product(*map(range, shape))):
        where = {name: [edges[i], edges[i + 1]] for (name, edges), i in zip(bins.items(), position)}
        chosen = [cell == number for cell in cells]
        sizes = [int(np.count_nonzero(c)) for c in chosen]
        for name in args.input:
            row = {"input": name, "bin": where, "data_events": sizes[0], "emulation_events": sizes[1]}
            if min(sizes) < 2:
                not_tested.append({**row, "reason": "fewer than 2 events in one sample"})
                continue
            first, second = (sample[name][c] for sample, c in zip(samples, chosen))
            result = kolmogorov_smirnov(first, second, args.alpha)
            ties = 1.0 - np.unique(np.concatenate([first, second])).size / sum(sizes)
            tests.append({**row, **result, "tied_fraction": ties})
    if not tests:
        raise Refusal("no bin has 2 events in both samples: nothing was tested")
    for row, rejected in zip(tests, _holm(np.array([t["p_value"] for t in tests]), args.alpha)):
        row["flagged_family"] = bool(rejected)
    outside = [int(np.count_nonzero(cell < 0)) for cell in cells]
    if not_tested:
        warnings.append(f"{len(not_tested)} tests were not possible (not_tested): the agreement there is unknown")
    if sum(outside):
        warnings.append(f"outside the declared bins, not tested: {outside[0]} data and {outside[1]} emulated events")
    powerless = sum(not t["can_flag"] for t in tests)
    if powerless:
        warnings.append(f"{powerless} tests cannot flag any difference at alpha {args.alpha:g} with so few events (can_flag false): they say nothing "
                        "about the agreement")
    if not bins:
        warnings.append("no --bin-by: only the inclusive distributions are compared; opposite shifts in two conditions can cancel")
    if any(t["tied_fraction"] > 0.01 for t in tests):
        warnings.append("tied values (digitized inputs): if both files round in the same way, the p-values are upper bounds and the test flags less often than "
                        "alpha; other steps or another rounding in one file count as a difference")
    if args.data_source == "unknown":
        warnings.append("the source of the data is unknown: a trigger bias in the data would look like, or hide, a mismatch")
    return {"alpha": args.alpha, "data_source": args.data_source, "samples": args.samples, "statistic": "two-sample Kolmogorov-Smirnov distance",
            "bins": bins, "tests": tests, "not_tested": not_tested, "tests_flagged": sum(t["flagged"] for t in tests),
            "tests_flagged_family": sum(t["flagged_family"] for t in tests),
            "events_outside_bins": {"recorded": outside[0], "emulation": outside[1]},
            "contract": {"online_inputs": {"data_model_agreement": [
                {"input": t["input"], "statistic": "two-sample Kolmogorov-Smirnov distance" + "".join(
                    f", {name} in [{low:g}, {high:g})" for name, (low, high) in t["bin"].items()),
                 "value": t["distance"], "notes": f"p = {t['p_value']:.3g}, {t['data_events']} data and {t['emulation_events']} emulated events"}
                for t in tests]}}}, warnings


# ------------------------------------------------------------------------------------------------ command line
def plain(value):
    """value with NumPy types and tuples replaced by those of JSON."""
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [plain(v) for v in value]
    return value.item() if isinstance(value, np.generic) else value


def fraction(text):
    value = float(text)
    if not 0.0 < value < 1.0:
        raise argparse.ArgumentTypeError("must lie strictly between 0 and 1")
    return value


def natural(text):
    value = int(text)
    if value < 0:
        raise argparse.ArgumentTypeError("must not be negative")
    return value


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = ap.add_subparsers(dest="command", required=True)
    bits = commands.add_parser("bits", allow_abbrev=False, help="agreement of the path decisions, event by event")
    inputs = commands.add_parser("online-inputs", allow_abbrev=False, help="agreement of the distributions of the online inputs")
    for sub in (bits, inputs):
        sub.add_argument("--recorded", type=Path, required=True, help="file of the recorded data")
        sub.add_argument("--emulation", type=Path, required=True)
        sub.add_argument("--tree", help="name of the tree in ROOT files")
        sub.add_argument("--status", choices=ARTIFACT_LABELS, help="status label of the result (default: that of the files, else unvalidated)")
    bits.add_argument("--key", action="append", required=True, help="key column; repeat for a key of several columns")
    bits.add_argument("--path", action="append", help="path column; repeatable (default: every other column)")
    bits.add_argument("--confidence-level", type=fraction, default=0.95)
    bits.add_argument("--max-listed", type=natural, default=1000, help="disagreeing events listed (default 1000)")
    bits.add_argument("--unmatched", choices=("refuse", "report"), default="refuse")
    inputs.add_argument("--input", action="append", required=True, help="column of an online input; repeatable")
    inputs.add_argument("--bin-by", action="append", metavar="VARIABLE=e0,e1,...")
    inputs.add_argument("--alpha", type=fraction, required=True, help="false-alarm probability of one test")
    inputs.add_argument("--data-source", required=True, choices=(*UNBIASED_SOURCES, "enhanced-bias-weighted", "unknown"))
    inputs.add_argument("--samples", required=True, choices=("independent", "same-events"))
    args = ap.parse_args(argv)
    head = {"ok": True, "status": "ok", "label": LABEL, "command": args.command}
    try:
        recorded, recorded_digest = read_input(args.recorded, args.tree)
        emulation, emulation_digest = read_input(args.emulation, args.tree)
        head["status_label"], head["status_labels"] = status_labels(args.status, (recorded, emulation))
        head["inputs"] = {"recorded": {"file": str(args.recorded), "sha256": recorded_digest},
                          "emulation": {"file": str(args.emulation), "sha256": emulation_digest}}
        run = run_bits if args.command == "bits" else run_online_inputs
        result, warnings = run(args, recorded, emulation)
        given = {token.split("=")[0] for token in (sys.argv[1:] if argv is None else argv)}
        options = ("confidence_level", "max_listed", "unmatched") if args.command == "bits" else ()
        head["defaults_used"] = {name: getattr(args, name) for name in options if "--" + name.replace("_", "-") not in given}
        text = json.dumps(plain({**head, "warnings": warnings, **result}), indent=1, allow_nan=False)
    except (InputError, Refusal, MissingDependency) as exc:
        kind = {Refusal: "refused", MissingDependency: "missing-dependency"}.get(type(exc), "rejected")
        head.update(ok=False, status=kind, error=str(exc))
        text = json.dumps(plain(head), indent=1)
    print(text)
    return exit_code(head["status"])


if __name__ == "__main__":
    sys.exit(main())

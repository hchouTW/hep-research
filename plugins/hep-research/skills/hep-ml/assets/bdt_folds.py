"""BDT trainer, part 2: event keys, folds, the validation part of each fold and the check of the fold manifest.

Keys, folds and the validation part follow fold_rules.py, which other tools use for the same events. How the parts work
together: bdt_inputs.py.

Folds of the user. "fold_manifest" names a manifest with the splits fold0 to fold<K-1> and "groups", as
make_grouped_splits.py --folds K writes it (--mode hash: new groups then have a defined fold). It is refused unless it
passes check_split_integrity.py --strict, with its hash record if it has one, its ids are those of the column "id" (required),
all of them and no others, and the columns "fold_group_columns" give its groups. Those names can be left out when the manifest has the
record "assignment", which holds them. The rows of one event key must lie in one group. A manifest that is itself a file
which the run writes into --out-dir is refused (bdt_records.open_output): the run would replace it.
The validation part then holds whole groups: for test fold k the groups of the other folds are ordered by
fold_rules.group_hash(group, validation_salt), equal hashes by the text, and the first max(2, round(validation_fraction x
number)) are taken. When every group has one class, this is done within each class, with at least one group per class.
validation_salt is the salt of the record, otherwise the text "validation".
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import struct
import sys
from decimal import Decimal
from pathlib import Path

_ASSETS = Path(__file__).resolve().parent
for _folder in (_ASSETS, _ASSETS.parent / "scripts"):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import fold_rules  # noqa: E402
import table_reader  # noqa: E402
from bdt_inputs import InputError, Stop, stored_column  # noqa: E402
from check_split_integrity import RESERVED_KEYS, canonical_key, check, is_null_group  # noqa: E402
from fold_rules import is_validation  # noqa: E402, F401  used by importers

DEFAULTS = {"validation_fraction": 0.2}
PLAIN_INTEGER = re.compile(r"-?[1-9][0-9]*|0", re.ASCII)
NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d{1,3})?", re.ASCII | re.IGNORECASE)
SHOWN = 3  # examples that a message names


class FoldManifest:
    """The manifest of "fold_manifest", checked: the fold and the group of every id, the record and the case rule."""

    def __init__(self, path, folds: int):
        self.path = Path(path)
        try:
            content = self.path.read_bytes()
            payload = json.loads(content.decode("utf-8"), parse_constant=_no_constant)
        except (OSError, ValueError, RecursionError) as exc:
            raise InputError(f"cannot read fold_manifest {path}: {exc}") from exc
        self.sha256 = "sha256:" + hashlib.sha256(content).hexdigest()
        if not isinstance(payload, dict) or not isinstance(payload.get("groups"), dict):
            raise InputError(f"fold_manifest {path} must be a JSON object with the splits and \"groups\"")
        found = set(payload) - RESERVED_KEYS
        if len(found) != folds or found != {f"fold{k}" for k in range(folds)}:
            raise InputError(f"fold_manifest {path} has the splits {sorted(found)[:12]}, but folds is {folds}: it needs fold0 to "
                             f"fold{folds - 1}, as make_grouped_splits.py --folds {folds} writes them")
        self.record = payload.get("assignment")
        self._read_record(folds)
        try:
            if self.record is None:  # a manifest whose texts are all case-folded gives the same groups under both rules
                texts = [str(t) for t in (*payload["groups"], *payload["groups"].values()) if t is not None]
                self.case_sensitive = any(t != t.casefold() for t in texts)
            report = check(payload, strict=True, case_sensitive=self.case_sensitive)
            if report["passed"]:
                self.group_of = {canonical_key(i, self.case_sensitive): canonical_key(g, self.case_sensitive)
                                 for i, g in payload["groups"].items() if not is_null_group(g)}
                self.fold_of = {canonical_key(i, self.case_sensitive): k for k in range(folds) for i in payload[f"fold{k}"]}
        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            raise InputError(f"fold_manifest {path} is no valid split manifest: {exc}") from exc
        if not report["passed"]:
            raise InputError(f"fold_manifest {path} does not pass check_split_integrity.py --strict: {self._faults(report)}")

    def _read_record(self, folds):
        """Mode, salt, group columns and case rule of the record; check verifies the groups of a hash record."""
        self.columns, self.salt, self.by_hash = None, None, False
        if self.record is None:
            return
        record = self.record if isinstance(self.record, dict) else {}
        self.columns, self.case_sensitive, self.salt = (record.get(k) for k in ("group_columns", "case_sensitive", "salt"))
        self.by_hash = record.get("mode") == "hash"
        if not (_names(self.columns) and isinstance(self.case_sensitive, bool) and isinstance(self.salt, (str, type(None)))
                and record.get("folds") == folds and (self.salt or not self.by_hash)):
            raise InputError(f"the record \"assignment\" of fold_manifest {self.path} must hold group_columns, case_sensitive, "
                             f"folds {folds} and, for the mode hash, a salt")

    @staticmethod
    def _faults(report) -> str:
        faults = [f"{len(found)} {what}, for example {next(iter(found))!r}" for what, found in (
            ("group(s) in more than one fold", report["group_leakage"]), ("pair(s) of folds with a common id", report["overlaps_between_splits"]),
            ("fold(s) with a repeated id", report["duplicates_within_split"]), ("empty fold(s)", report["empty_splits"]),
            ("id(s) without a group", report["group_coverage"]["missing_ids"])) if found]
        return "; ".join(faults + (report.get("assignment_check") or {}).get("problems", [])) or ", ".join(report["failure_kind"]) or report["status"]


def _no_constant(text):
    raise ValueError(f"{text} is no JSON number")


def _names(value) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) for v in value) and len(set(value)) == len(value)


def check_config(cfg: dict) -> None:
    """The keys of folds that a user supplies; those of folds, event_number and validation_fraction are in
    bdt_inputs.check_config. Replaces the path of the manifest by the FoldManifest, and fills in the group columns."""
    path, columns = cfg.get("fold_manifest"), cfg.get("fold_group_columns")
    if path is None:
        if columns is not None:
            raise InputError("fold_group_columns applies to fold_manifest only")
        return
    if not isinstance(path, str) or not path:
        raise InputError("fold_manifest must be the path of a split manifest")
    if columns is not None and not _names(columns):
        raise InputError("fold_group_columns must be a list of different column names, in the order of the group key")
    if not cfg.get("id"):
        raise InputError("fold_manifest needs id, the column with the ids of the manifest: row numbers could match them in the wrong order")
    manifest = FoldManifest(path, cfg["folds"])
    if columns is None and manifest.columns is None:
        raise InputError("fold_manifest has no record \"assignment\": name the columns of its groups in fold_group_columns")
    if None not in (columns, manifest.columns) and columns != manifest.columns:
        raise InputError(f"fold_group_columns {columns} are not those of the manifest, {manifest.columns} (the order counts)")
    cfg.update(fold_manifest=manifest, fold_group_columns=columns or manifest.columns)


def needed_columns(cfg: dict) -> list[str]:
    """Without the event-number columns: event_keys looks for them, after the checks of the numeric columns."""
    return list(cfg.get("fold_group_columns") or [])


# ---------------------------------------------------------------- names: event numbers, ids and groups

def _key_values(values) -> list:
    """fold_rules refuses Booleans, lists and objects as keys; here they are text."""
    values = values.tolist() if hasattr(values, "tolist") else values
    if not {bool, list, dict} & set(map(type, values)):
        return values
    return [str(v) if isinstance(v, (bool, list, dict)) else v for v in values]


def key_column(values: list) -> tuple[list[str], str]:
    """The keys of one column as text and the form of the column, "integer" or "text", as fold_rules.key_form gives them.
    Columns of integers, of whole floats and of plain decimal integers as text take a shorter way."""
    values = _key_values(values)
    types = set(map(type, values))
    if types == {int}:
        return list(map(str, values)), "integer"
    if types == {float} and all(v.is_integer() and abs(v) < fold_rules.MAX_WHOLE_FLOAT for v in values):
        return [str(int(v)) for v in values], "integer"
    if types == {str} and all(map(PLAIN_INTEGER.fullmatch, values)):
        return list(values), "integer"
    form, keys = fold_rules.key_form(values)
    return keys, form


def _hash(text: str) -> int:
    """The hash H of fold_rules.py: the first 8 bytes of the SHA-256."""
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8])


def stored_type(args, state: dict, name: str) -> str:
    """How the table stores a column: "text", "integer", "float64", "float32", ..., or "mixed"."""
    values = state["columns"][name]
    dtype = getattr(values, "dtype", None)
    if dtype is None:
        types = set(map(type, values))
        if types <= {int} or types <= {str}:
            return "integer" if types <= {int} else "text"
        if types & {bool, list, dict} or str in types:
            return "mixed"
        try:  # the reader of the events gives Python floats: the file knows their type
            first = next(iter(table_reader.iter_table(args.data, [name], as_stored=[name], chunk_rows=1, tree=state["cfg"].get("tree"))))
            dtype = first[name].dtype
        except (table_reader.TableError, table_reader.MissingDependency, NotImplementedError):
            if not types <= {float, type(None)}:
                return "mixed"
            numbers = [v for v in values if v is not None and math.isfinite(v)]  # a null hides the type: judge by the values
            return "float32" if all(_single(v) == v for v in numbers) else "float64"
    return {"i": "integer", "u": "integer", "U": "text"}.get(dtype.kind, dtype.name if dtype.kind == "f" else "mixed")


def _single(value: float) -> float:
    """The value in single precision."""
    try:
        return struct.unpack("f", struct.pack("f", value))[0]
    except OverflowError:
        return math.inf


def lost_digits(np, values, kind: str) -> str | None:
    """Why the numbers of a float column are no names that another table repeats, or None. Exact event numbers and the
    decimal text of a fraction do not survive a narrower type."""
    if not kind.startswith("float") and kind != "longdouble":
        return None
    numbers = np.array([v for v in _key_values(values) if v is not None], dtype=float)
    numbers, info = numbers[~np.isnan(numbers)], np.finfo(kind)
    if info.nmant > 52:
        return f"it has the type {kind}, whose digits the text of a number does not keep"
    limit = 2.0 ** (info.nmant + 1)
    if (np.abs(numbers) >= limit).any():
        return f"it has the type {kind} and holds values of {limit:.0f} or more, where neighboring whole numbers are the same"
    fractions = numbers[numbers != np.floor(numbers)].tolist() if info.nmant < 52 else []
    if any(str(np.dtype(kind).type(v)) != repr(v) for v in fractions):
        return f"it has the type {kind} and holds fractions, whose text is another one in double precision"
    return None


def number_of(text: str) -> int | float | None:
    """The number a text names: an int for a whole number (exact), a float for a fraction, None for any other text."""
    if len(text) > 4000 or not NUMBER.fullmatch(text):
        return None
    exact = Decimal(text)
    if exact == exact.to_integral_value():
        return int(exact)
    return float(text) if math.isfinite(float(text)) else None


def two_spellings(texts) -> tuple[str, str] | None:
    """Two different texts that name one number: 007 and 7, 1e3 and 1000, 0.15 and 0.15000000000000002 (equal to 14
    digits), or 0.15 and its value in single precision. None when there are none."""
    seen, fractions = {}, []
    for text in dict.fromkeys(texts):
        number = number_of(text)
        if number is None:
            continue
        name = str(number) if isinstance(number, int) else f"{number:.14g}"
        if name in seen:
            return seen[name], text
        seen[name] = text
        if isinstance(number, float):
            fractions.append((number, text))
    for number, text in fractions:
        single = _single(number)
        if single != number and not single.is_integer() and seen.get(f"{single:.14g}", text) != text:
            return seen[f"{single:.14g}"], text
    return None


def event_keys(cols: dict, cfg: dict, n: int) -> tuple[list[str], dict, list[int]]:
    """Per row the event key and its fold, as fold_rules.assign_event_folds gives them; and how the folds were made, for the
    run summary."""
    key_cols = cfg["event_number"] if isinstance(cfg["event_number"], list) else [cfg["event_number"]]
    if not key_cols:
        raise InputError("event_number names no column")
    for c in key_cols:
        if c not in cols:
            raise InputError(f"event-number column {c!r} is not in the data")
        if not (isinstance(cols[c], list) or getattr(cols[c], "ndim", 0)):  # an array without rows in a .npz file
            raise InputError(f"event-number column {c!r} is a single value; it needs one per row")
        if len(cols[c]) != n:
            raise InputError(f"event-number column {c!r} has {len(cols[c])} rows, the label column {n}")
    texts, forms = zip(*(key_column(cols[c]) for c in key_cols))
    K, numbers = cfg["folds"], None
    if len(texts) == 1:
        keys = texts[0]
        if fold_rules.event_number(keys[0]) is not None:  # one key that is no number decides; saves reading all as numbers
            numbers = [fold_rules.event_number(key) for key in keys] if forms[0] == "text" or max(map(len, keys)) > 4000 else map(int, keys)
            numbers = list(numbers)
    else:  # json.dumps of the texts of every row
        keys = ["[" + ", ".join(parts) + "]" for parts in zip(*(map(json.encoder.encode_basestring_ascii, column) for column in texts))]
    if numbers is not None and None not in numbers:
        method, folds = fold_rules.number_method(K), [number % K for number in numbers]
    else:
        method, folds = fold_rules.hash_method(K), [_hash(key) % K for key in keys]
    return keys, {"method": method, "key_columns": key_cols, "key_forms": dict(zip(key_cols, forms))}, folds


def fold_parts(state: dict, k: int) -> dict:
    """The masks of the parts for test fold k: train and early_stopping hold the events that the policy for negative weights
    leaves in training, validation (which chooses the hyperparameters) and test hold all of theirs."""
    own, validation, used = state["fold"] == k, state["validation_rows"][k], state["used_in_training"]
    return {"train": ~own & ~validation & used, "early_stopping": validation & used, "validation": validation, "test": own}


def folds_record(state: dict) -> dict:
    """The block "folds" of the run summary and of the output. key_types: how the table stored the key columns."""
    return {"k": state["n_folds"], **state["fold_rule"],
            "rows_per_fold": [int((state["fold"] == k).sum()) for k in range(state["n_folds"])]}


# ---------------------------------------------------------------- stages

def assign_folds(args, state: dict) -> None:
    np, cfg, K = state["np"], state["cfg"], state["cfg"]["folds"]
    keys, rule, fold = event_keys(state["columns"], cfg, state["n"])
    names = rule["key_columns"]
    rule.update(key_types={c: stored_type(args, state, c) for c in names}, salt=None, validation_salt=None)
    state["summary_additions"].update(fold_group_columns=None, assignment=None)
    state.update(n_folds=K, event_keys=keys, fold_rule=rule)
    if cfg.get("fold_manifest") is not None:
        folds_of_manifest(args, state)
        return
    for c in names:
        if fault := name_fault(args, state, c, rule["key_types"][c], rule["key_forms"][c] == "text"):
            state["warnings"].append(f"event-number column {c!r}: {fault}. The same events in another table can get other keys and "
                                     "folds: store the column as integers, or every number in one way, before the models are applied to "
                                     "other samples")
    fold, fraction = np.array(fold), float(cfg["validation_fraction"])
    is_val = np.array([_hash("validation:" + key) / 2.0 ** 64 < fraction for key in keys])  # is_validation of fold_rules.py
    state.update(split_groups=keys, fold=fold, validation_rows=[(fold != k) & is_val for k in range(K)],
                 grouping_key="+".join(names) if isinstance(cfg["event_number"], list) else names[0])


def name_fault(args, state: dict, name: str, kind: str, compare: bool = True) -> str | None:
    """Why a column does not name events or groups in a way that another table repeats, or None. compare: also look for
    one number in two spellings."""
    np, values = state["np"], stored_column(state, name)
    if fault := lost_digits(np, values, kind):
        return fault
    if compare and (pair := two_spellings([canonical_key(v, case_sensitive=True) for v in dict.fromkeys(_key_values(values))])):
        return f"it holds {pair[0]!r} and {pair[1]!r}, two texts of one number; if they are one event, its rows can be in training and test"
    return None


# ---------------------------------------------------------------- folds of a manifest

def group_texts(state: dict, names: list[str], ids: list[str], case_sensitive: bool) -> list[str]:
    """The group of every row, as make_grouped_splits.py writes it; a row without a group value is a group of its own."""
    columns, empty = [], [False] * state["n"]
    for name in names:
        values = _plain_values(state, name)
        known = {v: None if is_null_group(v) else canonical_key(v, case_sensitive) for v in dict.fromkeys(values)}
        texts = [known[v] for v in values]
        if pair := two_spellings([t for t in known.values() if t is not None]):
            raise InputError(f"group column {name!r} holds {pair[0]!r} and {pair[1]!r}, two texts of one number: is this one group "
                             "or two? Write one group in one way, and give different groups names that are no numbers")
        empty = [e or t is None for e, t in zip(empty, texts)]
        columns.append(texts)
    groups = columns[0] if len(names) == 1 else [json.dumps(list(parts)) for parts in zip(*columns)]
    return [f"<null>:{i}" if e else g for g, i, e in zip(groups, ids, empty)]


def _plain_values(state: dict, name: str) -> list:
    """A column of names as Python numbers and texts; flags, lists and objects name nothing."""
    values = stored_column(state, name)
    values = values.tolist() if hasattr(values, "tolist") else values
    if {bool, list, dict} & set(map(type, values)):
        raise InputError(f"column {name!r} holds flags, lists or objects, which name no event or group")
    if any(isinstance(v, float) and math.isinf(v) for v in values):
        raise InputError(f"column {name!r} holds infinity, which names no event or group")
    return values


def _examples(names) -> str:
    return ", ".join(repr(name) for name in sorted(names)[:SHOWN])


def folds_of_manifest(args, state: dict) -> None:
    """Folds, groups and validation parts from the manifest of the user, after the checks of its ids and groups."""
    np, cfg, manifest = state["np"], state["cfg"], state["cfg"]["fold_manifest"]
    names, rule = cfg["fold_group_columns"], state["fold_rule"]
    for c in dict.fromkeys([cfg["id"], *names, *rule["key_columns"]]):
        if fault := lost_digits(np, _plain_values(state, c), stored_type(args, state, c)):
            raise InputError(f"column {c!r}: {fault}. With fold_manifest it must name events or groups exactly: store it as text, as "
                             "integers or in double precision")
    ids = [canonical_key(v, manifest.case_sensitive) for v in _plain_values(state, cfg["id"])]
    known, present = manifest.fold_of, set(ids)
    if len(present) != len(ids):
        raise InputError(f"column {cfg['id']!r} holds ids that are equal after the normalization of the manifest (spaces, zero "
                         "fractions" + ("" if manifest.case_sensitive else ", case") + ")")
    if absent := present - known.keys():
        raise InputError(f"{len(absent)} row(s) have no entry in fold_manifest (id {_examples(absent)})")
    if left := known.keys() - present:
        raise InputError(f"{len(left)} id(s) of fold_manifest are not in the data ({_examples(left)})")
    groups = group_texts(state, names, ids, manifest.case_sensitive)
    if wrong := [(i, g) for i, g in zip(ids, groups) if manifest.group_of[i] != g]:
        i, g = wrong[0]
        raise InputError(f"{len(wrong)} row(s) have another group in the columns {names} than in fold_manifest: id {i!r} has {g!r} and "
                         f"there {manifest.group_of[i]!r}")
    first: dict[str, str] = {}
    for key, g in zip(state["event_keys"], groups):
        if first.setdefault(key, g) != g:
            raise InputError(f"the event {key!r} is in the groups {first[key]!r} and {g!r}, so one event could be in training and test. "
                             "If event numbers repeat between groups, name the group columns in event_number too")
    fold = np.array([known[i] for i in ids])
    salt = manifest.salt or "validation"
    rule.update(method=f"group hash mod {cfg['folds']}" if manifest.by_hash else "manifest",
                salt=manifest.salt if manifest.by_hash else None, validation_salt=salt)
    state.update(split_groups=groups, fold=fold, grouping_key="+".join(names))
    rule.update(validation_groups(state, salt))
    state["summary_additions"].update(
        fold_group_columns={"columns": names, "case_sensitive": manifest.case_sensitive}, assignment=manifest.record,
        fold_manifest={"path": str(manifest.path.resolve()), "sha256": manifest.sha256})


def validation_groups(state: dict, salt: str) -> dict:
    """Stores the validation part of every test fold, drawn by whole groups, and gives the numbers for the record."""
    np, y, fold, fraction = state["np"], state["y"], state["fold"], float(state["cfg"]["validation_fraction"])
    names, number = np.unique(np.array(state["split_groups"], dtype=object), return_inverse=True)
    names = names.tolist()
    order = np.array(sorted(range(len(names)), key=lambda i: (fold_rules.group_hash(names[i], salt), names[i])))
    fold_of = np.empty(len(names), dtype=int)
    fold_of[number] = fold
    classes = [0, 1] if not state["regression"] else []
    has = {c: np.bincount(number[y == c], minlength=len(names)) > 0 for c in classes}
    within = bool(classes) and not (has[0] & has[1]).any()
    parts, taken = [], []
    for k in range(state["n_folds"]):
        rest = order[fold_of[order] != k]
        if within:
            draws = [(rest[has[c][rest]], 1) for c in classes]
        else:
            draws = [(rest, 2)]
        chosen = np.zeros(len(names), dtype=bool)
        for members, least in draws:
            chosen[members[:max(least, round(fraction * len(members)))]] = True
        validation = chosen[number]
        training = (fold != k) & ~validation & state["used_in_training"]
        for what, rows, count in (("validation", validation, int(chosen.sum())),
                                  ("training", training, len(np.unique(number[training])))):
            lacks = [("background", "signal")[c] for c in classes if not (y[rows] == c).any()]
            if count < 2 or lacks:
                raise InputError(f"the {what} part for test fold {k} has {count} group(s)" + (f" and no {lacks[0]} event" if lacks else "")
                                 + f" ({len(rest)} groups are in the other folds); it needs two groups and both classes: use more or "
                                 "finer groups, stratified folds, or another validation_fraction")
        parts.append(validation)
        taken.append(int(chosen.sum()))
    state["validation_rows"] = parts
    return {"groups_per_fold": np.bincount(fold_of, minlength=state["n_folds"]).tolist(), "validation_groups_per_fold": taken,
            "validation_draw": "within each class" if within else "all groups"}


def split_report(manifest: dict, case_sensitive: bool) -> tuple[bool, str]:
    """Whether the manifest passes, and the output of check_split_integrity.py --json --strict for it."""
    try:
        report = check(manifest, strict=True, case_sensitive=case_sensitive)
    except (ValueError, TypeError) as exc:
        return False, json.dumps({"status": "rejected", "error": f"{type(exc).__name__}: {exc}"}) + "\n"
    report["status_label"] = "unvalidated"
    return report["passed"], json.dumps(report, indent=2, allow_nan=False) + "\n"


def check_folds(args, state: dict) -> None:
    """Writes the fold manifest, checks it for leaks, and checks that every fold can be trained and validated."""
    np, y, ids, groups, fold = (state[name] for name in ("np", "y", "ids", "split_groups", "fold"))
    K, reg, out_dir = state["n_folds"], state["regression"], state["out_dir"]
    manifest = {f"fold{k}": [] for k in range(K)}
    members = list(manifest.values())
    for i, k in zip(ids, fold.tolist()):
        members[k].append(i)
    manifest["groups"] = dict(zip(ids, groups))
    source = state["cfg"].get("fold_manifest")
    if source is not None and source.record is not None:
        manifest["assignment"] = source.record
    man_path = out_dir / "fold_manifest.json"
    man_path.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    man_sha = hashlib.sha256(man_path.read_bytes()).hexdigest()
    passed, report = split_report(manifest, source is not None and source.case_sensitive)
    (out_dir / "split_report.json").write_text(report, encoding="utf-8")
    if not passed:
        raise Stop("incomplete", reason="the fold manifest did not pass check_split_integrity.py --strict",
                   split_report=str(out_dir / "split_report.json"))
    usable, parts = [], []
    for k in range(K):
        if not reg and len(np.unique(y[fold == k])) < 2:
            raise InputError(f"fold {k} lacks a class; use more events or fewer folds")
        va = state["validation_rows"][k]
        usable.append(bool(va.any()) and (reg or len(np.unique(y[va])) == 2))
        parts.append(f"fold {k}: {int(va.sum())}" + ("" if reg else f" ({int((y[va] == 1).sum())} signal)"))
    # hyperparameter selection averages the folds' validation objectives; a fold whose validation part is empty or
    # has one class adds nothing, but with no usable part every grid point is NaN, so refuse before training
    if not any(usable):
        raise InputError(f"no fold has a validation part with both classes ({'; '.join(parts)} events); whole "
                         f"event_number keys ({len(set(groups))} here) go to validation, so raise "
                         "validation_fraction, use fewer folds, a finer key or more events")
    state.update(split_manifest=man_path, split_manifest_sha256=man_sha, split_report=out_dir / "split_report.json",
                 validation_usable=usable)

#!/usr/bin/env python3
"""Build train/validation/test (or k-fold) assignments from a grouping key, never from rows.

Purpose: rows that share an event, run, luminosity block, detector period, simulation seed or generator parameter
point are correlated; splitting them across train and test measures memorization. This builds the split from the
grouping key so every group lands in exactly one split, and writes a manifest that
<plugin root>/skills/hep-ml/scripts/check_split_integrity.py checks directly.

What it does: reads a table of rows, groups them by --group-column (one column, or several for a composite key such
as run and luminosity block: a group is then one combination of values), and assigns whole groups:
  --mode random-groups  shuffles the groups with --seed (deterministic for a seed) and fills train, val, test in that
                        order until each reaches its fraction of the rows (a group goes to the split its row-midpoint
                        falls in, so achieved fractions are approximate and are reported);
  --mode temporal       orders groups by the earliest --time-column value in each group (ties by group key) and gives
                        the earliest to train, then val, then test; the manifest carries "timestamps" and
                        "temporal_order" so the chronology is checked too;
  --mode hash           the split of a group depends only on the group, --salt and the fractions (or --folds), by the
                        rule of <plugin root>/skills/hep-ml/assets/fold_rules.py: groups that are added or removed
                        later move no other group. Nothing is balanced, so the fractions scatter; the summary gives
                        the standard deviation expected for the group sizes. Use one salt for the life of a data set,
                        and another one to split a part of it again (with the same salt all of "train" would land in
                        "train" again). --seed and --stratify-column do not apply; the summary warns when the standard
                        deviation of a fraction exceeds a quarter of the requested fraction (few or unequal groups);
  --folds K             (random-groups and hash) K grouped folds instead: shuffled groups are placed largest first into
                        the fold with the fewest rows; fold i is evaluated by the model trained on the other folds.
  --stratify-column C   (random-groups only) split each stratum of C (for example the class label or a period) on its
                        own, so every stratum keeps the requested fractions or reaches every fold. A group whose rows
                        carry several strata is placed by its most frequent stratum (ties: the first in sorted order)
                        and listed under "mixed_stratum_groups"; a stratum with fewer groups than splits is assigned
                        anyway and listed under "strata_too_few_groups" (it cannot reach every split). The manifest
                        carries "strata" (ID -> stratum), from which check_split_integrity.py reports the coverage of
                        each stratum. A row without a stratum value is refused.
  --extend OLD          every group of the manifest OLD keeps its split, and only new groups are assigned. The table
                        holds the old rows and the new ones; old rows that it lacks are refused unless
                        --drop-removed-rows. Without --fractions and --folds those of the record "assignment" of OLD
                        are used; an OLD without a record gives the default fractions and a warning, and so do options
                        that differ from the record. random-groups: new groups, shuffled with --seed, fill the rows
                        each split lacks to reach its fraction of the new total, or go, largest first, to the smallest
                        fold (per stratum with --stratify-column). temporal: the time boundaries of OLD hold: a group
                        goes to the last split that begins no later than the group, so data after the old test split
                        join the test split, and --fractions only names the splits. hash: the salt is that of OLD, and
                        the result is that of a new hash split; other salts, folds or fractions are refused, because
                        old groups would move. Refused: OLD made in another mode, with other group columns, case rule
                        or splits, OLD with a group in two splits, an ID without a group or a record that its splits
                        do not follow, and an old row whose group has changed.
Without --mode hash or --extend, adding a group shuffles all of them anew: rows a model was trained on can end up in the
new test split.
Group and ID values are compared the way check_split_integrity.py compares them (same function): surrounding whitespace
stripped, a number with a zero fraction written as an integer (1, 1.0 and "1" are one group), case folded
(--case-sensitive keeps case); booleans, lists and objects are refused. Time values must be numbers or ISO-8601
dates (datetime.fromisoformat: 2024-01-10, not 2024-1-10, which would sort as text). With --label-column the summary
gives class counts per split, and a split without events of a class is refused unless --allow-empty-class. A null group (missing, empty, NaN, or nan/null/none/na) is refused unless
--null-group-policy says what to do: own-group (each such row is its own group) or drop (left out of the manifest).

Input: a CSV file (header row), a JSON-lines file (.jsonl/.ndjson, one object per line), or a JSON file holding a list
  of objects (or {"rows": [...]}), or a table that <plugin root>/skills/hep-ml/assets/table_reader.py reads (.npz with
  one array per column; .parquet and .root, with --tree, if that reader supports them); --format overrides the
  extension for CSV and JSON. A CSV file that breaks the rules of the shared reader (a blank line, a row with too few or
  too many cells, an empty or repeated column name) is read by the earlier parser with a warning, but refused with
  --mode hash and --extend. Every row needs a unique --id-column value.
Output: the split manifest (JSON) written to --out, in the format check_split_integrity.py reads: one ID list per
  split ("train"/"val"/"test", or "fold0".."foldK-1"), "groups" (ID -> normalized group), and, with --time-column,
  "timestamps" (plus "temporal_order" in temporal mode), and, with --stratify-column, "strata". With --mode hash or --extend it also holds "assignment": mode, salt, seed,
  folds, fractions, group columns, case rule, tool version, and for --extend the SHA-256 of the old manifest. The splits
  of a hash manifest follow from this record alone. A composite group is
  written as a JSON list of its normalized parts (["7", "12"]), so parts that contain separators cannot collide. A summary (mode, seed, requested and achieved fractions,
  groups and rows per split, null-group handling) is printed to stdout as strict JSON.
Exit codes: 0 manifest written, 2 bad input (unreadable table, missing column, duplicate ID, null groups without a
  policy, a time value that is not a number or ISO-8601 date, a boolean/list/object key, too few groups for the
  requested splits, a split without a class, bad fractions, a row without a stratum, --stratify-column with
  --mode temporal, options that do not go together, an old manifest that cannot be extended), 3 a package that the table
  format needs is missing (NumPy for .npz), nothing written.
Usage notes / assumptions: standard library only for CSV and JSON; PyTorch is not required. The split is only as good as the key:
  choose the coarsest key that carries correlation (see <plugin root>/skills/hep-ml/references/ml-analysis.md).
Run: python3 <plugin root>/skills/hep-ml/scripts/make_grouped_splits.py rows.csv --id-column event --group-column run --out splits.json --seed 1
     python3 <plugin root>/skills/hep-ml/scripts/make_grouped_splits.py rows.csv --id-column event --group-column run --out folds.json --mode hash --salt study-a --folds 5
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
import hashlib
import json
import math
import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_split_integrity import canonical_key, check, load_asset, parse_timestamp, split_by_hash  # noqa: E402  (shared by both tools)

STATUSES = ("synthetic", "asimov", "observed", "preliminary", "failed", "unvalidated", "user-supplied",
            "validated-in-scope", "projection", "outside-validated-range",
            "optimization-biased", "component-unclosed")  # contracts/vocab/core.json artifact_statuses
SPLITS = ("train", "val", "test")
NULL_MARKERS = {"", "nan", "null", "none", "na"}
DEFAULT_FRACTIONS = (0.6, 0.2, 0.2)
DEFAULT_SALT = "hep-ml"
LARGE_SCATTER = 0.25  # hash mode: warn when the standard deviation of a fraction exceeds this part of the fraction
FORMATS = {".csv": "csv", ".jsonl": "jsonl", ".ndjson": "jsonl", ".npz": "npz", ".parquet": "parquet", ".root": "root"}


class InputError(ValueError):
    """Bad input: exit 2."""


def _asset(name):
    try:
        return load_asset(name)
    except ValueError as exc:
        raise InputError(str(exc)) from exc


def tool_version():
    try:
        plugin = Path(__file__).resolve().parents[3]
        return json.loads((plugin / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError, IndexError):
        return "unknown"  # a copy outside the plugin


def normalize_key(value, case_sensitive=False):
    try:
        return canonical_key(value, case_sensitive)
    except ValueError as exc:
        raise InputError(str(exc)) from None


def is_null(value):
    if value is None:
        return True
    if isinstance(value, float) and value != value:
        return True
    return isinstance(value, str) and value.strip().casefold() in NULL_MARKERS


def _shared_rows(path, columns, tree):
    """Rows of a table read by the shared reader; columns: the needed ones (None: all)."""
    reader = _asset("table_reader")
    try:
        header = reader.table_columns(path, tree=tree)
        missing = [c for c in columns or () if c not in header]
        if missing:
            raise InputError(f"row 0 has no column {missing[0]!r}")
        cells = reader.read_cells(path, columns, tree=tree)
    except reader.TableError as exc:
        raise InputError(str(exc)) from exc
    return [dict(zip(cells, values)) for values in zip(*cells.values())]


def read_rows(path, fmt=None, columns=None, tree=None, strict=False, warnings=None):
    """List of dict rows from CSV, JSON lines, a JSON list (or {"rows": [...]}) or a format of the shared reader.

    A CSV file the shared reader refuses is read as before that reader existed, and `warnings` gets the reason; with
    strict it is refused.
    """
    path = Path(path)
    by_suffix = FORMATS.get(path.suffix.lower(), "json")
    fmt = fmt or by_suffix
    if tree is not None and fmt != "root":
        raise InputError("--tree applies to ROOT files only")
    if fmt not in ("json", "jsonl"):
        if fmt == by_suffix:
            try:
                rows = _shared_rows(path, columns, tree)
            except InputError as exc:
                if strict or fmt != "csv":
                    raise
                refusal = str(exc)
            else:
                if not rows:
                    raise InputError("the table has no rows")
                return rows
        elif strict or fmt != "csv":
            raise InputError(f"--format {fmt} needs a file with the suffix .{fmt} here, not {path.name}")
        else:
            refusal = None
    try:
        with open(path, encoding="utf-8", newline="") as handle:
            if fmt == "csv":
                rows = list(csv.DictReader(handle))
            elif fmt == "jsonl":
                rows = [json.loads(line) for line in handle if line.strip()]
            else:
                rows = json.load(handle)
                if isinstance(rows, dict):
                    rows = rows.get("rows")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, csv.Error) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise InputError("the table must be a list of objects (rows)")
    if not rows:
        raise InputError("the table has no rows")
    if fmt == "csv" and refusal and warnings is not None:
        warnings.append(f"read with the earlier CSV parser, because the shared reader refuses the file: {refusal}")
    return rows


def _time_value(value, row_id):
    """(sort key, value written to the manifest) for a time cell; refuses anything but numbers and ISO-8601 dates."""
    if is_null(value):
        raise InputError(f"row {row_id!r} has no time value")
    try:
        kind, key = parse_timestamp(value, row_id)
    except ValueError as exc:
        raise InputError(f"row {row_id!r}: {exc}") from None
    if kind == "number":
        shown = int(key) if isinstance(key, float) and key.is_integer() and isinstance(value, str) and \
            "." not in value and "e" not in value.lower() else key
        return key, shown
    return key, str(value).strip()


def _group_columns(group_col):
    return [group_col] if isinstance(group_col, str) else list(group_col)


def collect_groups(rows, id_col, group_col, time_col=None, null_policy=None, case_sensitive=False):
    """Map group -> list of IDs (in input order), plus timestamps and null-group bookkeeping.

    group_col is one column name or a list of them (a composite key: a JSON list of the normalized parts).
    """
    columns = _group_columns(group_col)
    groups, group_of, times, shown = {}, {}, {}, {}
    null_rows, dropped = [], set()
    for index, row in enumerate(rows):
        if id_col not in row:
            raise InputError(f"row {index} has no column {id_col!r}")
        for column in columns:
            if column not in row:
                raise InputError(f"row {index} has no column {column!r}")
        if is_null(row[id_col]):
            raise InputError(f"row {index} has an empty ID")
        rid = normalize_key(row[id_col], case_sensitive)
        if rid in group_of or rid in dropped:
            raise InputError(f"duplicate ID {rid!r} (after stripping whitespace"
                             f"{'' if case_sensitive else ' and folding case'})")
        if any(is_null(row[column]) for column in columns):
            null_rows.append(rid)
            if null_policy == "drop":
                dropped.add(rid)
                continue
            if null_policy != "own-group":
                continue  # refused below, after counting all of them
            group = f"<null>:{rid}"
        elif len(columns) == 1:
            group = normalize_key(row[columns[0]], case_sensitive)
        else:
            group = json.dumps([normalize_key(row[column], case_sensitive) for column in columns])
        if time_col is not None:
            if time_col not in row:
                raise InputError(f"row {index} has no column {time_col!r}")
            times[rid], shown[rid] = _time_value(row[time_col], rid)
        group_of[rid] = group
        groups.setdefault(group, []).append(rid)
    if null_rows and null_policy is None:
        raise InputError(f"{len(null_rows)} row(s) have a null or empty group (e.g. {null_rows[:3]}); "
                         "pass --null-group-policy own-group or drop")
    kinds = {isinstance(t, (int, float)) for t in times.values()}
    if len(kinds) > 1:
        raise InputError("time values mix numbers and dates; they cannot be ordered")
    return groups, group_of, times, {"null_group_rows": len(null_rows), "policy": null_policy,
                                     "dropped_rows": len(dropped), "shown_times": shown}


def _fill(ordered, groups, fractions):
    """Assign groups, in order, to the split whose cumulative row interval contains the group's row midpoint."""
    total = sum(len(groups[g]) for g in ordered)
    bounds, acc = [], 0.0
    for frac in fractions:
        acc += frac
        bounds.append(acc * total)
    assignment = {name: [] for name in SPLITS}
    cumulative = 0
    for group in ordered:
        size = len(groups[group])
        mid = cumulative + size / 2.0
        index = next((i for i, b in enumerate(bounds) if mid < b), len(bounds) - 1)
        while fractions[index] == 0:  # never land in a split the user switched off
            index -= 1
        assignment[SPLITS[index]].append(group)
        cumulative += size
    return {name: gs for name, gs in assignment.items() if fractions[SPLITS.index(name)] > 0}


def _folds(ordered, groups, k, placed=None):
    """Largest group first into the fold with the fewest rows; placed: groups that are in a fold already."""
    by_size = sorted(ordered, key=lambda g: -len(groups[g]))  # stable: the seeded shuffle breaks ties
    folds = [list((placed or {}).get(f"fold{i}", ())) for i in range(k)]
    rows = [sum(len(groups[g]) for g in fold) for fold in folds]
    for group in by_size:
        target = min(range(k), key=lambda i: (rows[i], i))
        folds[target].append(group)
        rows[target] += len(groups[group])
    return {f"fold{i}": gs for i, gs in enumerate(folds)}


def _fill_up(ordered, groups, fractions, placed):
    """Add new groups to splits that hold groups already, so that each comes close to its fraction of the new total."""
    out = {name: list(placed.get(name, ())) for name, f in zip(SPLITS, fractions) if f > 0}
    if not ordered:
        return out
    present = [sum(len(groups[g]) for g in out.get(name, ())) for name in SPLITS]
    total = sum(present) + sum(len(groups[g]) for g in ordered)
    lacking = [max(0.0, f * total - n) for f, n in zip(fractions, present)]
    for name, gs in _fill(ordered, groups, [x / sum(lacking) for x in lacking]).items():
        out[name] += gs
    return out


def _by_hash(ordered, fractions, folds, salt):
    """The split of every group from its text and the salt alone (assets/fold_rules.py)."""
    rules = _asset("fold_rules")
    out = {name: [] for name in ([f"fold{i}" for i in range(folds)] if folds is not None else SPLITS)}
    for group in ordered:
        out[split_by_hash(rules, group, salt, folds, fractions)].append(group)
    return {name: gs for name, gs in out.items() if folds is not None or fractions[SPLITS.index(name)] > 0}


def read_old_manifest(path, case_sensitive=False):
    """What --extend needs of a manifest: the split and the group of every ID, its record and its times."""
    try:
        content = Path(path).read_bytes()
        payload = json.loads(content.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("a split manifest is a JSON object")
        report = check(payload, case_sensitive=case_sensitive)
    except (OSError, ValueError, TypeError) as exc:
        raise InputError(f"--extend: cannot use {path}: {exc}") from exc
    faults = [name for name in ("duplicates_within_split", "overlaps_between_splits", "group_leakage") if report[name]]
    faults += [f"conflicting {name}" for name, ids in report["normalization_conflicts"].items() if ids]
    if not report["groups_checked"]:
        faults.append(f"{len(report['group_coverage']['missing_ids'])} ID(s) without a group")
    faults += [f"record: {problem}" for problem in report.get("assignment_check", {}).get("problems", ())]
    if faults:
        raise InputError(f"--extend: {path} is no sound split: {', '.join(faults)} (see check_split_integrity.py; pass "
                         "--case-sensitive if the manifest was made with it)")

    def key(value):
        return normalize_key(value, case_sensitive)
    groups = {key(i): key(g) for i, g in payload["groups"].items()}
    splits = {name: [key(i) for i in payload[name]] for name in report["splits"]}
    record = payload.get("assignment") or {}
    return {"sha256": "sha256:" + hashlib.sha256(content).hexdigest(), "splits": splits, "record": record,
            "groups": {i: groups[i] for ids in splits.values() for i in ids},
            "mode": record.get("mode") or ("temporal" if payload.get("temporal_order") else "random-groups"),
            "timestamps": {key(i): t for i, t in (payload.get("timestamps") or {}).items()}}


def division_of_old(old):
    """(folds, fractions) of the record of an old manifest; (None, None) when it has none."""
    folds, fractions = old["record"].get("folds"), old["record"].get("fractions")
    if folds is not None and (isinstance(folds, bool) or not isinstance(folds, int)):
        raise InputError(f"--extend: the old manifest has a record with folds {folds!r}")
    if fractions is not None and not (isinstance(fractions, list) and len(fractions) == 3 and all(
            isinstance(f, (int, float)) and not isinstance(f, bool) for f in fractions)):
        raise InputError(f"--extend: the old manifest has a record with fractions {fractions!r}")
    return folds, None if fractions is None or folds is not None else tuple(map(float, fractions))


def _check_same_rule(old, mode, names, group_columns, case_sensitive):
    """Refuse an extension whose options would mix two rules in one manifest."""
    if old["mode"] != mode:
        hint = "; add --mode hash, which takes the salt of the old manifest" if old["mode"] == "hash" else ""
        raise InputError(f"--extend: the old manifest was made with --mode {old['mode']}, not {mode}{hint}")
    if set(old["splits"]) != set(names):
        raise InputError(f"--extend: the old manifest has the splits {list(old['splits'])}, these options give {names}")
    for name, value in (("group_columns", group_columns), ("case_sensitive", case_sensitive)):
        if old["record"].get(name, value) != value:
            raise InputError(f"--extend: the old manifest has {name} {old['record'][name]!r}, these options give {value!r}")


def _placed_groups(old, groups, group_of, drop_removed):
    """({split: old groups that are still there, in the old order}, number of old IDs the table lacks)."""
    removed = [i for i in old["groups"] if i not in group_of]
    if removed and not drop_removed:
        raise InputError(f"--extend: {len(removed)} ID(s) of the old manifest get no split from this table (e.g. "
                         f"{removed[:3]}); give the table with the old rows and the new ones, or pass "
                         "--drop-removed-rows to leave them out")
    changed = [i for i, g in old["groups"].items() if group_of.get(i, g) != g]
    if changed:
        raise InputError(f"--extend: {len(changed)} ID(s) have another group than in the old manifest (e.g. "
                         f"{changed[:3]}); their split would no longer follow from the group")
    placed = {name: [g for g in dict.fromkeys(old["groups"][i] for i in ids) if g in groups]
              for name, ids in old["splits"].items()}
    return placed, len(removed)


def _extend_temporal(ordered, first, placed, old):
    """New groups go to the last split that begins, in the old manifest, no later than the group."""
    starts = {}
    for name in (n for n in SPLITS if n in placed):
        found = [_time_value(old["timestamps"].get(i), i)[0] for i in old["splits"][name]]
        if not found:
            raise InputError(f"--extend: the split {name!r} of the old manifest is empty, so it has no time boundary")
        starts[name] = min(found)
    out = {name: list(placed[name]) for name in starts}
    for group in ordered:
        try:
            begun = [name for name, start in starts.items() if start <= first[group]]
        except TypeError:
            raise InputError("--extend: the times of the table and of the old manifest mix numbers and dates") from None
        out[begun[-1] if begun else next(iter(starts))].append(group)
    return {name: sorted(gs, key=lambda g: (first[g], g)) for name, gs in out.items()}


def _strata(rows, id_col, stratify_col, groups, case_sensitive):
    """(row stratum by ID, group stratum by group, groups with mixed strata); a missing stratum is refused."""
    row_stratum = {}
    for index, row in enumerate(rows):
        if stratify_col not in row:
            raise InputError(f"row {index} has no column {stratify_col!r}")
        rid = normalize_key(row[id_col], case_sensitive)
        if is_null(row[stratify_col]):
            raise InputError(f"row {rid!r} has no stratum value in {stratify_col!r}; every row needs one")
        row_stratum[rid] = normalize_key(row[stratify_col], case_sensitive)
    group_stratum, mixed = {}, []
    for group, ids in groups.items():
        counts = {}
        for rid in ids:
            counts[row_stratum[rid]] = counts.get(row_stratum[rid], 0) + 1
        group_stratum[group] = min(counts, key=lambda s: (-counts[s], s))
        if len(counts) > 1:
            mixed.append(group)
    return row_stratum, group_stratum, sorted(mixed)


def make_splits(rows, id_col, group_col, time_col=None, fractions=(0.6, 0.2, 0.2), seed=0, mode="random-groups",
                folds=None, null_policy=None, case_sensitive=False, label_col=None, allow_empty_class=False,
                stratify_col=None, salt=None, old=None, drop_removed=False):
    """Return (manifest, summary); raises InputError on bad input. old: read_old_manifest() of the manifest to extend."""
    if mode not in ("random-groups", "temporal", "hash"):
        raise InputError(f"unknown mode {mode!r}")
    if mode == "hash":
        if not isinstance(salt, str) or not salt:
            raise InputError("--mode hash needs a non-empty --salt")
        if stratify_col is not None:
            raise InputError("--stratify-column does not go with --mode hash: the split of a group would depend on the "
                             "other groups of its stratum (--label-column reports the classes per split)")
    elif salt is not None:
        raise InputError("--salt works with --mode hash only")
    if mode == "temporal" and time_col is None:
        raise InputError("--mode temporal needs --time-column")
    if mode == "temporal" and stratify_col is not None:
        raise InputError("--stratify-column works with --mode random-groups only (a temporal split is ordered by time)")
    if folds is not None:
        if mode == "temporal":
            raise InputError("--folds works with --mode random-groups or hash only")
        if folds < 2:
            raise InputError("--folds must be at least 2")
    else:
        if len(fractions) != 3 or any((not math.isfinite(f)) or f < 0 for f in fractions):
            raise InputError("fractions must be three finite non-negative numbers (train val test)")
        if abs(sum(fractions) - 1.0) > 1e-6:
            raise InputError(f"fractions must sum to 1 (got {sum(fractions):.6g})")
        if sum(f > 0 for f in fractions) < 2 or fractions[0] == 0:
            raise InputError("need a positive train fraction and at least one other positive fraction")
        if mode == "hash" and fractions[2] == 0 and fractions[0] + fractions[1] < 1:
            raise InputError("without a test split the train and val fractions must sum to exactly 1 in --mode hash")

    groups, group_of, times, nulls = collect_groups(rows, id_col, group_col, time_col, null_policy, case_sensitive)
    shown_times = nulls.pop("shown_times")
    if not groups:
        raise InputError("no rows left after applying the null-group policy")
    keys = sorted(groups)
    placed, removed = {}, 0
    if old is not None:
        names = [f"fold{i}" for i in range(folds)] if folds else [n for n, f in zip(SPLITS, fractions) if f > 0]
        _check_same_rule(old, mode, names, _group_columns(group_col), case_sensitive)
        if mode == "hash" and (salt, folds, None if folds else tuple(fractions)) != (old["record"]["salt"], *division_of_old(old)):
            raise InputError("--extend: with --mode hash the salt, folds and fractions must be those of the old manifest "
                             f"(salt {old['record']['salt']!r}); others would move old groups")
        placed, removed = _placed_groups(old, groups, group_of, drop_removed)
        settled = {g for gs in placed.values() for g in gs}
        keys = [g for g in keys if g not in settled]  # from here on the new groups
    row_stratum, strata_report, too_few, mixed = None, None, [], []
    if mode == "temporal":
        first = {g: min(times[i] for i in ids) for g, ids in groups.items()}
        ordered = sorted(keys, key=lambda g: (first[g], g))
    else:
        ordered = list(keys)
        if mode == "random-groups":
            random.Random(seed).shuffle(ordered)

    def assign(order, there=placed):
        if mode == "hash":
            found = _by_hash(order, fractions, folds, salt)
            return {name: sorted([*there.get(name, ()), *gs]) for name, gs in found.items()}
        if folds is not None:
            return _folds(order, groups, folds, there)
        if old is None:
            return _fill(order, groups, list(fractions))
        if mode == "temporal":
            return _extend_temporal(order, first, there, old)
        return _fill_up(order, groups, list(fractions), there)

    if stratify_col is None:
        assignment = assign(ordered)
    else:
        row_stratum, group_stratum, mixed = _strata(rows, id_col, stratify_col, groups, case_sensitive)
        assignment = None
        strata_report = {}
        for stratum in sorted(set(group_stratum.values())):
            members = [g for g in ordered if group_stratum[g] == stratum]  # the seeded order, per stratum
            there = {name: [g for g in gs if group_stratum[g] == stratum] for name, gs in placed.items()}
            part = assign(members, there)
            members = [g for gs in part.values() for g in gs] if there else members
            if assignment is None:
                assignment = {name: [] for name in part}
            for name, gs in part.items():
                assignment[name] += gs
            if len(members) < len(part):
                too_few.append(stratum)
            strata_report[stratum] = {"groups": len(members), "rows": sum(len(groups[g]) for g in members),
                                      "splits": {name: sum(len(groups[g]) for g in gs) for name, gs in part.items()}}
    needed = len(assignment)
    if len(groups) < needed:
        raise InputError(f"{len(groups)} group(s) cannot fill {needed} splits; use fewer splits or a finer key")
    empty = [name for name, gs in assignment.items() if not gs]
    if empty:
        what = "folds" if folds and mode == "hash" else "fractions"
        raise InputError(f"split(s) {empty} received no group: the groups are too few or too unequal in size for "
                         f"these {what}; adjust --{what} or use a finer grouping key")

    manifest = {name: [rid for g in gs for rid in groups[g]] for name, gs in assignment.items()}
    manifest["groups"] = dict(sorted(group_of.items()))
    if times:
        manifest["timestamps"] = dict(sorted(shown_times.items()))
    if mode == "temporal":
        manifest["temporal_order"] = list(assignment)
    if row_stratum is not None:
        manifest["strata"] = {rid: row_stratum[rid] for rid in sorted(group_of)}
    if mode == "hash" or old is not None:
        manifest["assignment"] = {
            "mode": mode, "salt": salt, "seed": seed if mode == "random-groups" else None, "folds": folds,
            "fractions": None if folds else [float(f) for f in fractions], "group_columns": _group_columns(group_col),
            "case_sensitive": case_sensitive, "tool_version": tool_version()}
        if old is not None:
            manifest["assignment"]["extended_from"] = old["sha256"]

    total = sum(len(ids) for ids in groups.values())
    per_split = {name: {"groups": len(gs), "rows": len(manifest[name]),
                        "fraction": len(manifest[name]) / total} for name, gs in assignment.items()}
    warnings = []
    if mode == "hash":
        squares = sum(len(ids) ** 2 for ids in groups.values())
        for name, entry in per_split.items():
            wanted = 1 / folds if folds else fractions[SPLITS.index(name)]
            entry["requested_fraction"] = wanted
            entry["fraction_standard_deviation"] = math.sqrt(wanted * (1 - wanted) * squares) / total
        few = [n for n, e in per_split.items() if e["fraction_standard_deviation"] > LARGE_SCATTER * e["requested_fraction"]]
        if few:
            warnings.append(f"the fractions of {few} are uncertain: with {len(groups)} groups of these sizes (as good as "
                            f"{total ** 2 / squares:.3g} equal ones) their standard deviation is more than {LARGE_SCATTER:g} of "
                            "the requested fraction; compare the achieved fractions, or use --mode random-groups")
    empty_class = []
    if label_col is not None:
        label_of = {}
        for index, row in enumerate(rows):
            if label_col not in row:
                raise InputError(f"row {index} has no column {label_col!r}")
            label_of[normalize_key(row[id_col], case_sensitive)] = normalize_key(row[label_col], True)
        classes = sorted({label_of[rid] for ids in groups.values() for rid in ids})
        for name in assignment:
            counts = {c: 0 for c in classes}
            for rid in manifest[name]:
                counts[label_of[rid]] += 1
            per_split[name]["class_counts"] = counts
            empty_class += [f"{name}:{c}" for c, n in counts.items() if n == 0]
        if empty_class and not allow_empty_class:
            raise InputError(f"split(s) without events of a class: {empty_class}; a classifier cannot be trained or "
                             "evaluated on such a split. Use a finer grouping key or other fractions, or pass "
                             "--allow-empty-class to accept it")
    overlapping_time = []
    if mode == "temporal":
        names = list(assignment)
        for earlier, later in zip(names, names[1:]):
            latest = max(times[i] for i in manifest[earlier])
            earliest = min(times[i] for i in manifest[later])
            if latest > earliest:
                overlapping_time.append(f"{earlier}|{later}")
    summary = {
        "mode": mode, "seed": seed if mode == "random-groups" else None,
        "folds": folds, "requested_fractions": None if folds else dict(zip(SPLITS, fractions)),
        "id_column": id_col, "group_column": group_col if isinstance(group_col, str) else list(group_col),
        "time_column": time_col,
        "case_sensitive": case_sensitive,
        "input_rows": len(rows), "rows_assigned": total, "groups": len(groups),
        "null_groups": nulls, "splits": per_split,
        "time_ranges_overlap": overlapping_time,
        "label_column": label_col, "empty_classes": empty_class,
        "stratify_column": stratify_col, "strata": strata_report, "strata_too_few_groups": too_few,
        "mixed_stratum_groups": mixed,
        "note": ("groups span overlapping time ranges, so check_split_integrity.py will report a temporal violation"
                 if overlapping_time else "check the manifest with check_split_integrity.py --strict"),
    }
    if warnings:
        summary["warnings"] = warnings
    if "assignment" in manifest:
        summary["assignment"] = manifest["assignment"]
    if old is not None:
        summary["extension"] = {"old_manifest_sha256": old["sha256"], "groups_kept": len(groups) - len(keys),
                                "groups_added": len(keys), "rows_added": sum(i not in old["groups"] for i in group_of),
                                "rows_removed": removed}
    return manifest, summary


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("table", help="CSV, JSON-lines, or JSON list of rows")
    ap.add_argument("--id-column", required=True)
    ap.add_argument("--group-column", required=True, nargs="+",
                    help="run, event, period, seed, parameter point, ...; several columns form a composite key "
                    "(e.g. --group-column run lumi)")
    # --t: this abbreviation was unique before --tree came
    ap.add_argument("--time-column", "--t", metavar="TIME_COLUMN", help="time or period order (required by --mode temporal): numbers or ISO-8601 "
                    "dates (2024-01-10); anything else is refused")
    ap.add_argument("--label-column", help="class label: report class counts per split and refuse a split that has "
                    "no events of a class")
    ap.add_argument("--allow-empty-class", action="store_true", help="accept a split without events of a class")
    ap.add_argument("--stratify-column", help="split each stratum of this column (class label, period, ...) on its "
                    "own (random-groups mode); the manifest records each row's stratum")
    ap.add_argument("--mode", choices=("random-groups", "temporal", "hash"), help="default random-groups")
    ap.add_argument("--fractions", type=float, nargs=3, metavar=("TRAIN", "VAL", "TEST"), help="default 0.6 0.2 0.2")
    ap.add_argument("--folds", type=int, help="K grouped folds instead of train/val/test")
    ap.add_argument("--seed", type=int, help="order of the groups in random-groups mode (default 0)")
    ap.add_argument("--salt", help=f"text that enters every group hash in hash mode (default {DEFAULT_SALT!r}); keep it "
                    "for the life of a data set")
    ap.add_argument("--extend", metavar="OLD_MANIFEST", help="keep every group of this manifest in its split and assign "
                    "only the new groups of the table")
    ap.add_argument("--drop-removed-rows", action="store_true",
                    help="with --extend: leave out rows of the old manifest that the table no longer has "
                    "(a group that is left out and comes back later counts as new)")
    ap.add_argument("--null-group-policy", choices=("own-group", "drop"),
                    help="what to do with rows whose group is null or empty (default: refuse)")
    ap.add_argument("--case-sensitive", action="store_true", help="keep case when comparing IDs and groups")
    ap.add_argument("--format", choices=("csv", "jsonl", "json", "npz", "parquet", "root"),
                    help="override the format from the extension (CSV and JSON)")
    ap.add_argument("--tree", help="name of the tree of a ROOT file")
    ap.add_argument("--status", default="unvalidated", choices=STATUSES,
                    help="status label of the input data, echoed as status_label in the output (default unvalidated)")
    ap.add_argument("--out", required=True, help="where to write the split manifest (JSON)")
    return ap


def _division(args, old, warnings, mode):
    """(folds, fractions, which of them came from the old manifest or None): explicit options, the record, the default."""
    folds, fractions = args.folds, None if args.fractions is None else tuple(args.fractions)
    recorded = (None, None) if old is None else division_of_old(old)
    if folds is None and fractions is None:
        if recorded != (None, None):
            return recorded[0], recorded[1] or DEFAULT_FRACTIONS, "--folds" if recorded[0] else "--fractions"
        if old is not None and mode != "temporal":  # there the fractions only name the splits
            warnings.append("the old manifest has no record of its fractions; the default "
                            f"{' '.join(map(str, DEFAULT_FRACTIONS))} is used (give --fractions or --folds)")
    elif recorded != (None, None) and recorded != (folds, fractions):
        warnings.append(f"the old manifest was made with {'folds' if recorded[0] else 'fractions'} "
                        f"{recorded[0] or list(recorded[1])}; the new groups follow the options given now")
    return folds, fractions or DEFAULT_FRACTIONS, None


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    mode = args.mode or "random-groups"
    stable = mode == "hash" or args.extend is not None
    warnings = []
    try:
        if stable and args.folds is not None and args.fractions is not None:
            raise InputError("give either --folds or --fractions")
        if mode == "hash" and args.seed is not None:
            raise InputError("--seed has no effect with --mode hash; choose the split with --salt")
        if args.drop_removed_rows and args.extend is None:
            raise InputError("--drop-removed-rows works with --extend only")
        needed = [args.id_column, *args.group_column, args.time_column, args.label_column, args.stratify_column]
        rows = read_rows(args.table, args.format, list(dict.fromkeys(c for c in needed if c is not None)), args.tree,
                         strict=stable, warnings=warnings)
        old = None if args.extend is None else read_old_manifest(args.extend, args.case_sensitive)
        folds, fractions, from_old = _division(args, old, warnings, mode)
        salt = args.salt
        if mode == "hash" and salt is None:
            salt = (old["record"].get("salt") if old else None) or DEFAULT_SALT
        group_col = args.group_column[0] if len(args.group_column) == 1 else args.group_column
        manifest, summary = make_splits(rows, args.id_column, group_col, args.time_column,
                                        fractions, args.seed or 0, mode, folds,
                                        args.null_group_policy, args.case_sensitive, args.label_column,
                                        args.allow_empty_class, args.stratify_column, salt, old,
                                        args.drop_removed_rows)
        if stable:
            taken = {"--mode": args.mode is None, "--seed": args.seed is None and mode == "random-groups",
                     "--fractions": args.fractions is None and args.folds is None and from_old is None,
                     "--salt": args.salt is None and mode == "hash" and old is None}
            summary["defaults_used"] = [name for name, default in taken.items() if default]
            if old is not None:
                summary["taken_from_old_manifest"] = [from_old] * (from_old is not None) + \
                    ["--salt"] * (args.salt is None and mode == "hash")
        warnings += summary.pop("warnings", [])
        if warnings:
            summary["warnings"] = warnings
        text = json.dumps(manifest, indent=1, allow_nan=False)
        summary["manifest"] = str(args.out)
        summary["status_label"] = args.status
        summary["status"] = "ok"
        try:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
        except OSError as exc:
            raise InputError(f"cannot write {args.out}: {exc}") from exc
    except InputError as exc:
        print(json.dumps({"status": "rejected", "status_label": args.status, "error": str(exc)}))
        return 2
    except ImportError as exc:  # MissingDependency of the shared reader
        print(json.dumps({"status": "missing-dependency", "status_label": args.status, "error": str(exc),
                          "install": getattr(exc, "install", None)}))
        return 3
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    print(json.dumps(summary, indent=1, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

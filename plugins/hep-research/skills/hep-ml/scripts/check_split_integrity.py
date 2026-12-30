#!/usr/bin/env python3
"""Check train/validation/test splits for overlap, duplication, and group leakage.

Purpose: catch the failure that metrics cannot show. If the same event, run, simulation
seed or parameter point appears in more than one split, the test set is measuring memorization - and
nothing about the numbers looks wrong. Group leakage is the most common serious split
error and is invisible in every metric.

What it does: reports exact ID overlap between every pair of splits, duplicate IDs
within a split, group leakage (a group whose members span splits), and temporal
violations (training records timestamped after validation or test records, when the
split is meant to be chronological), and how many IDs carry the grouping and timestamp
metadata those checks need. Outcome: "passed" only when every check ran on complete
metadata and found nothing; "failed" when leakage is found (failure_kind "leakage");
"incomplete" when metadata is missing (the missing IDs are listed). An ID whose group
is null or empty (None, "", whitespace, NaN, or the strings nan/null/none/na) has no
usable group: it is reported under "null_group_ids", counted as missing group metadata,
and so can never pass silently. --strict, for a
split that feeds a result, turns "incomplete" into "failed" (failure_kind
"missing-metadata") and an empty split into "incomplete". Exit codes: 0 passed, 1 failed, 2 invalid input (a
timestamp that is not a finite number or an ISO-8601 date, a temporal_order naming a split the file does not have or
fewer than two, a boolean, list or object as ID or group, a misspelled reserved key), 3 incomplete, so it can gate a
pipeline; "incomplete" is never a pass.

Usage notes / assumptions: standard library only; PyTorch is not required. Input is a
JSON object mapping split names to ID lists, optionally with "groups" (ID -> group),
"timestamps" (ID -> finite number or ISO-8601 date/time string, all of one kind) and
"temporal_order" (at least two split names, each a split of the file), "strata" (ID -> stratum, written by
make_grouped_splits.py --stratify-column; reported as the coverage of each stratum: rows per split and the splits a
stratum never reaches, a report that does not change the outcome), and "roles" ({"test": NAME}, read by
write_ml_artifact.py to find the test split), and "assignment" (an object: the rule by which the splits were made, mode,
salt, folds, group columns and case rule, written by make_grouped_splits.py --mode hash or --extend). A record with an unknown
mode fails the check. A record of the mode "hash" is verified, because new samples are later assigned by its rule: every group must
be in the split that the rule of <plugin root>/skills/hep-ml/assets/fold_rules.py gives for its salt, folds or fractions
and case rule; otherwise the outcome is "failed" (failure_kind "assignment-rule") and "assignment_check" names the first
groups. It is "verified" only when every ID has a group; "ids_without_group"
counts the others, if any. The modes "random-groups" and "temporal" have no rule to verify). IDs and group values are compared after
normalization, so that a cosmetic difference cannot hide leakage: surrounding
whitespace is stripped, a number with a zero fraction is written as an integer (1, 1.0, "1" and "1.0" are the
same group) and, by default, case is folded ("Run7 " and "run7" are the
same). Folding is the conservative default (it can only add matches); --case-sensitive
turns it off for keys whose case is meaningful, and so does an "assignment" record with case_sensitive true, since its
groups were made with that rule ("case_sensitive_from" in the report then names the record). Two keys of the "groups" or
"timestamps" object that normalize to the same ID with different values are reported
under "normalization_conflicts" and treated as missing metadata. Beyond that, IDs must
be exact - this does not detect near-duplicates, which need a modality-appropriate
similarity check (see <plugin root>/skills/hep-ml/references/data-strategy.md).
Output: a text report, or the JSON report with --json (strict JSON).
Run: python3 <plugin root>/skills/hep-ml/scripts/check_split_integrity.py <plugin root>/skills/hep-ml/assets/dataset-splits.example.json
"""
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
import datetime
import difflib
import importlib
import itertools
import json
import math
import re
import sys
from pathlib import Path

STATUSES = ("synthetic", "asimov", "observed", "preliminary", "failed", "unvalidated", "user-supplied",
            "validated-in-scope", "projection", "outside-validated-range",
            "optimization-biased", "component-unclosed", "illustrative", "provisional")  # contracts/vocab/core.json artifact_statuses
RESERVED_KEYS = {"groups", "timestamps", "temporal_order", "roles", "strata", "assignment", "_comment"}
NULL_MARKERS = {"", "nan", "null", "none", "na"}
ASSIGNMENT_MODES = ("hash", "random-groups", "temporal")
SHOWN = 10  # groups in a wrong split that the report names


ZERO_FRACTION = re.compile(r"^([+-]?\d+)\.0*$")


def canonical_key(value, case_sensitive=False):
    """Comparison form of an ID or group value.

    A number with a zero fraction becomes its integer string, so 1, 1.0, "1" and "1.0" are one key; any other float
    keeps its repr. Strings are stripped and case-folded unless case_sensitive; a string of digits keeps them as written
    ("007", "+5"), and so does the same string with a zero fraction ("007.0" is "007", "+5.0" is "+5").
    Booleans, lists and objects are refused (ValueError): they are not keys.
    """
    if isinstance(value, bool) or isinstance(value, (list, dict, tuple, set)):
        raise ValueError(f"{value!r} is not a valid ID or group value (booleans, lists and objects are refused)")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return str(int(value))
        return repr(value)
    text = str(value).strip()
    match = ZERO_FRACTION.match(text)
    if match:
        text = match.group(1)  # only the zero fraction goes: "007.0" is "007" and "+5.0" is "+5", as written
    return text if case_sensitive else text.casefold()


normalize_key = canonical_key  # name used by earlier callers


def parse_timestamp(value, record):
    """Comparable form of a timestamp: a finite number (or numeric text), or an ISO-8601 date/time (fromisoformat).

    Anything else (NaN, infinity, booleans, "2024-1-10", free text) raises ValueError naming the record.
    Returns (kind, key) with kind "number" or "datetime"; dates without a time are midnight, naive.
    """
    if isinstance(value, bool) or value is None or isinstance(value, (list, dict)):
        raise ValueError(f"timestamp of {record!r} must be a finite number or an ISO-8601 date, not {value!r}")
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise ValueError(f"timestamp of {record!r} is not finite ({value!r})")
        return "number", value
    text = str(value).strip()
    try:
        number = float(text)  # a CSV cell holds numbers as text
    except ValueError:
        number = None
    if number is not None:
        if not math.isfinite(number):
            raise ValueError(f"timestamp of {record!r} is not finite ({text!r})")
        return "number", number
    try:
        parsed = datetime.datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"timestamp of {record!r} is not an ISO-8601 date or time ({text!r}; write e.g. "
                         "2024-01-10 or 2024-01-10T08:00:00)") from None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return "datetime", parsed


def is_null_group(value):
    """True for a group value that carries no grouping: None, NaN, or an empty/null-marker string."""
    if value is None:
        return True
    if isinstance(value, float) and value != value:
        return True
    return isinstance(value, str) and value.strip().casefold() in NULL_MARKERS


def _split_ids(payload, case_sensitive=False):
    splits = {}
    for name, values in payload.items():
        if name in RESERVED_KEYS:
            continue
        near = difflib.get_close_matches(str(name).casefold(), sorted(RESERVED_KEYS - {"_comment"}), n=1, cutoff=0.8)
        if near or not isinstance(values, list):
            hint = f" (did you mean {near[0]!r}?)" if near else ""
            raise ValueError(f"split {name!r} must be a list of IDs{hint}")
        splits[name] = [canonical_key(value, case_sensitive) for value in values]
    if len(splits) < 2:
        raise ValueError("need at least two splits to check for leakage")
    return splits


def find_duplicates(ids):
    """IDs appearing more than once within one split."""
    seen, duplicates = set(), set()
    for value in ids:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return sorted(duplicates)


def find_overlaps(splits):
    """Exact ID intersections between every pair of splits."""
    overlaps = {}
    for left, right in itertools.combinations(sorted(splits), 2):
        shared = set(splits[left]) & set(splits[right])
        if shared:
            overlaps[f"{left}|{right}"] = sorted(shared)
    return overlaps


def find_group_leakage(splits, groups):
    """Groups whose members appear in more than one split."""
    if not groups:
        return {}
    placement = {}
    for name, ids in splits.items():
        for value in ids:
            group = groups.get(value)
            if is_null_group(group):
                continue  # reported separately as a null group; never counted as checked
            placement.setdefault(str(group), set()).add(name)
    return {group: sorted(names) for group, names in sorted(placement.items())
            if len(names) > 1}


def find_temporal_violations(splits, timestamps, order, display=None):
    """Records in an earlier split timestamped after records in a later split.

    `order` names the intended chronological sequence, e.g. ["train", "val", "test"]; every name must be a split
    (check() refuses others). `timestamps` maps ID -> comparable key; `display` maps ID -> the value to report.
    """
    if not timestamps or not order:
        return {}
    display = display or timestamps
    bounds = {}
    for name in order:
        values = [(timestamps[value], value) for value in splits[name] if value in timestamps]
        if values:
            bounds[name] = (min(values), max(values))

    violations = {}
    for earlier, later in itertools.combinations(order, 2):
        if earlier not in bounds or later not in bounds:
            continue
        if bounds[earlier][1][0] > bounds[later][0][0]:
            violations[f"{earlier}|{later}"] = {
                "latest_in_earlier": display[bounds[earlier][1][1]],
                "earliest_in_later": display[bounds[later][0][1]],
                "overlapping_ids": sorted(
                    value for value in splits[earlier]
                    if value in timestamps and timestamps[value] > bounds[later][0][0]),
            }
    return violations


def _coverage(splits, mapping):
    ids = sorted({value for ids in splits.values() for value in ids})
    missing = [value for value in ids if value not in mapping]
    covered = len(ids) - len(missing)
    return {"covered": covered, "total": len(ids), "fraction": covered / len(ids) if ids else 1.0,
            "missing_ids": missing}


def stratum_coverage(splits, strata, case_sensitive=False):
    """Rows of each stratum per split, and the splits each stratum never reaches (None without strata)."""
    if not strata:
        return None
    by_id, _ = _normalize_mapping(strata, case_sensitive, lambda v: v)
    report = {}
    for name, ids in splits.items():
        for value in ids:
            if value in by_id:
                stratum = canonical_key(by_id[value], case_sensitive)
                entry = report.setdefault(stratum, {name_: 0 for name_ in splits})
                entry[name] += 1
    strata_out = {stratum: {"splits": counts, "missing_from": sorted(n for n, c in counts.items() if c == 0)}
                  for stratum, counts in sorted(report.items())}
    all_ids = {value for ids in splits.values() for value in ids}
    return {"strata": strata_out,
            "strata_missing_splits": [s for s, entry in strata_out.items() if entry["missing_from"]],
            "ids_with_stratum": len(all_ids & set(by_id)), "ids": len(all_ids)}


def _normalize_mapping(mapping, case_sensitive, value_key):
    """Re-key an ID -> value object by normalized ID; keys colliding with different values are conflicts."""
    out, conflicts = {}, set()
    for key, value in mapping.items():
        norm = canonical_key(key, case_sensitive)
        if norm in out and value_key(out[norm]) != value_key(value):
            conflicts.add(norm)
        out.setdefault(norm, value)
    for norm in conflicts:
        del out[norm]
    return out, sorted(conflicts)


def load_asset(name):
    """A shared module of assets/, loaded only when it is needed: the script also runs as a copy outside the plugin."""
    folder = str(Path(__file__).resolve().parents[1] / "assets")
    if folder not in sys.path:
        sys.path.append(folder)
    try:
        return importlib.import_module(name)
    except ImportError as exc:
        raise ValueError(f"this input or option needs {name}.py of the hep-ml assets folder: {exc}") from exc


def split_by_hash(rules, group, salt, folds, fractions):
    """The split of a group by its text alone. rules: the module fold_rules; folds, or fractions (train, val, test)."""
    if folds is not None:
        return f"fold{rules.group_fold(group, salt, folds)}"
    place = rules.group_fraction(group, salt)
    return "train" if place < fractions[0] else "val" if place < fractions[0] + fractions[1] else "test"


def _is_number(value):
    try:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    except OverflowError:  # an integer beyond the range of a float
        return False


def _hash_record_problems(record):
    problems = []
    folds, fractions = record.get("folds"), record.get("fractions")
    if not isinstance(record.get("salt"), str):
        problems.append("salt must be text")
    if not isinstance(record.get("case_sensitive"), bool):
        problems.append("case_sensitive must be true or false")
    if (folds is None) == (fractions is None):
        problems.append("give either folds or fractions")
    if folds is not None and (isinstance(folds, bool) or not isinstance(folds, int) or folds < 2):
        problems.append("folds must be an integer >= 2")
    if fractions is not None and not (isinstance(fractions, list) and len(fractions) == 3 and all(
            _is_number(f) and f >= 0 for f in fractions) and abs(sum(fractions) - 1) < 1e-6):
        problems.append("fractions must be three non-negative numbers that sum to 1")
    return problems


def check_assignment(payload):
    """Whether the record "assignment" is sound and, for the mode hash, whether every group is where its rule puts it.

    IDs and groups are compared with the case rule of the record, not with that of the check: the rule hashes the text.
    """
    record = payload["assignment"]
    mode = record.get("mode")
    report = {"mode": mode, "verified": False, "problems": [], "groups_in_wrong_split": 0, "first_groups": []}
    if mode not in ASSIGNMENT_MODES:
        report["problems"].append(f"unknown mode {mode!r} (one of {', '.join(ASSIGNMENT_MODES)})")
        return report
    if mode != "hash":
        return report
    report["problems"] = _hash_record_problems(record)
    if report["problems"]:
        return report
    rules, case_sensitive = load_asset("fold_rules"), record["case_sensitive"]
    group_of = {canonical_key(i, case_sensitive): group for i, group in (payload.get("groups") or {}).items()}
    placed, without_group = {}, 0
    for name, ids in payload.items():
        if name not in RESERVED_KEYS:
            for value in ids:
                group = group_of.get(canonical_key(value, case_sensitive))
                if is_null_group(group):  # nothing to verify; also reported as missing metadata
                    without_group += 1
                else:
                    placed[canonical_key(group, case_sensitive), name] = None
    wrong = []
    for group, name in placed:
        by_rule = split_by_hash(rules, group, record["salt"], record.get("folds"), record.get("fractions"))
        if by_rule != name:
            wrong.append({"group": group, "split": name, "split_by_rule": by_rule})
    if wrong:
        report["problems"].append(f"{len(wrong)} group(s) are not in the split that the rule gives")
    report.update(verified=not wrong and not without_group, groups_in_wrong_split=len(wrong), first_groups=wrong[:SHOWN])
    if without_group:
        report["ids_without_group"] = without_group
    return report


def check(payload, strict=False, case_sensitive=False):
    """Run every check and return a report with status passed / failed / incomplete. A sound record "assignment" with
    case_sensitive true has the effect of case_sensitive=True."""
    record = payload.get("assignment")
    rule_of_record = (not case_sensitive and isinstance(record, dict) and record.get("mode") in ASSIGNMENT_MODES
                      and record.get("case_sensitive") is True)
    case_sensitive = case_sensitive or rule_of_record
    splits = _split_ids(payload, case_sensitive)
    groups = payload.get("groups") or {}
    timestamps = payload.get("timestamps") or {}
    order = payload.get("temporal_order") or []
    strata = payload.get("strata") or {}
    if not isinstance(groups, dict) or not isinstance(timestamps, dict) or not isinstance(strata, dict):
        raise ValueError("'groups', 'timestamps' and 'strata' must be objects mapping ID -> value")
    if not isinstance(payload.get("assignment", {}), (dict, type(None))):
        raise ValueError("'assignment' must be an object (the rule by which the splits were made)")
    assignment = None if payload.get("assignment") is None else check_assignment(payload)
    if not isinstance(order, list):
        raise ValueError("'temporal_order' must be a list of split names")
    if order:
        unknown = [name for name in order if name not in splits]
        if unknown:
            raise ValueError(f"temporal_order names {unknown}, which are not splits of this file "
                             f"(splits: {sorted(splits)})")
        if len(order) < 2 or len(set(order)) != len(order):
            raise ValueError("temporal_order must name at least two different splits")

    def group_value(value):
        return None if is_null_group(value) else canonical_key(value, case_sensitive)

    groups, group_conflicts = _normalize_mapping(groups, case_sensitive, group_value)
    timestamps, time_conflicts = _normalize_mapping(timestamps, case_sensitive, lambda v: v)
    groups = {key: group_value(value) for key, value in groups.items()}
    display = dict(timestamps)
    parsed = {key: parse_timestamp(value, key) for key, value in timestamps.items()}
    if len({kind for kind, _ in parsed.values()}) > 1:
        raise ValueError("timestamps mix numbers and dates; they cannot be ordered")
    timestamps = {key: value for key, (_, value) in parsed.items()}
    all_ids = sorted({value for ids in splits.values() for value in ids})
    null_groups = [value for value in all_ids if value in groups and groups[value] is None]

    duplicates = {name: found for name, ids in splits.items()
                  if (found := find_duplicates(ids))}
    overlaps = find_overlaps(splits)
    group_leakage = find_group_leakage(splits, groups)
    temporal = find_temporal_violations(splits, timestamps, order, display)
    empty = sorted(name for name, ids in splits.items() if not ids)

    group_cov = _coverage(splits, {key for key, value in groups.items() if value is not None})
    time_splits = {name: ids for name, ids in splits.items() if name in order}
    time_cov = _coverage(time_splits, {str(k) for k in timestamps}) if order else None
    groups_complete = group_cov["covered"] == group_cov["total"]
    times_complete = time_cov is None or time_cov["covered"] == time_cov["total"]
    failure = []
    if duplicates or overlaps or group_leakage or temporal:
        failure.append("leakage")
    if not (groups_complete and times_complete):
        failure.append("missing-metadata")
    if assignment and assignment["problems"]:
        failure.append("assignment-rule")
    if "leakage" in failure or "assignment-rule" in failure or (strict and failure):
        status = "failed"
    elif failure or (strict and empty):
        status = "incomplete"  # an empty split under --strict: nothing in it was checked
    else:
        status = "passed"
    report = {
        "splits": {name: len(ids) for name, ids in splits.items()},
        "unique_counts": {name: len(set(ids)) for name, ids in splits.items()},
        "duplicates_within_split": duplicates,
        "overlaps_between_splits": overlaps,
        "group_leakage": group_leakage,
        "temporal_violations": temporal,
        "empty_splits": empty,
        "group_coverage": group_cov,
        "null_group_ids": null_groups,
        "normalization": {"strip_whitespace": True, "case_sensitive": case_sensitive,
                          **({"case_sensitive_from": "assignment"} if rule_of_record else {})},
        "normalization_conflicts": {"groups": group_conflicts, "timestamps": time_conflicts},
        "timestamp_coverage": time_cov,
        "stratum_coverage": stratum_coverage(splits, strata, case_sensitive),
        "groups_checked": groups_complete,
        "timestamps_checked": bool(order) and times_complete and len(
            [name for name in order if any(value in timestamps for value in splits[name])]) >= 2,
        "strict": strict,
        "status": status,
        "failure_kind": failure if status == "failed" else [],
        "passed": status == "passed",
    }
    if assignment:
        report["assignment_check"] = assignment
    return report


def _format(report):
    lines = ["Splits:"]
    for name, count in report["splits"].items():
        unique = report["unique_counts"][name]
        suffix = "" if unique == count else f"  ({unique} unique)"
        lines.append(f"  {name:<10} {count:>8}{suffix}")
    lines.append("")

    def section(title, contents, describe):
        if contents:
            lines.append(f"FAIL  {title}:")
            for key, value in list(contents.items())[:10]:
                lines.append(f"        {describe(key, value)}")
            if len(contents) > 10:
                lines.append(f"        ... and {len(contents) - 10} more")
        else:
            lines.append(f"ok    {title}: none")

    section("duplicate IDs within a split", report["duplicates_within_split"],
            lambda k, v: f"{k}: {len(v)} duplicated ID(s), e.g. {v[:3]}")
    section("ID overlap between splits", report["overlaps_between_splits"],
            lambda k, v: f"{k.replace('|', ' and ')}: {len(v)} shared, e.g. {v[:3]}")
    section("group leakage across splits", report["group_leakage"],
            lambda k, v: f"group {k!r} appears in {', '.join(v)}")
    cov = report["group_coverage"]
    if report["null_group_ids"]:
        nulls = report["null_group_ids"]
        lines.append(f"NULL  {len(nulls)} ID(s) have a null or empty group (e.g. {nulls[:3]}); "
                     "they are not grouped, so leakage through them is unchecked")
    conflicts = report["normalization_conflicts"]
    if conflicts["groups"] or conflicts["timestamps"]:
        lines.append(f"CONF  keys equal after normalization but with different values: "
                     f"groups {conflicts['groups'][:3]}, timestamps {conflicts['timestamps'][:3]}")
    if not report["groups_checked"]:
        lines.append(f"MISS  group metadata: {cov['covered']}/{cov['total']} IDs have a group "
                     f"(missing e.g. {cov['missing_ids'][:3]}); group leakage is unchecked for the rest "
                     "(the most common serious split error)")
    tcov = report["timestamp_coverage"]
    if tcov is None:
        lines.append("skip  temporal ordering: no 'temporal_order' supplied (not a chronological split)")
    else:
        section("temporal ordering", report["temporal_violations"],
                lambda k, v: (f"{k.replace('|', ' before ')}: "
                              f"{len(v['overlapping_ids'])} record(s) after "
                              f"{v['earliest_in_later']}"))
        if not report["timestamps_checked"]:
            lines.append(f"MISS  timestamps: {tcov['covered']}/{tcov['total']} IDs have one "
                         f"(missing e.g. {tcov['missing_ids'][:3]})")

    scov = report.get("stratum_coverage")
    if scov:
        for stratum, entry in scov["strata"].items():
            counts = ", ".join(f"{name} {count}" for name, count in entry["splits"].items())
            flag = "MISS " if entry["missing_from"] else "ok   "
            lines.append(f"{flag} stratum {stratum!r}: {counts}"
                         + (f" (never in {', '.join(entry['missing_from'])})" if entry["missing_from"] else ""))

    rule = report.get("assignment_check")
    if rule:
        if rule["problems"]:
            lines.append(f"FAIL  assignment record: {'; '.join(rule['problems'])}")
            lines += [f"        group {w['group']!r} is in {w['split']}, the rule gives {w['split_by_rule']}"
                      for w in rule["first_groups"]]
        elif rule.get("ids_without_group"):
            lines.append(f"MISS  assignment record: {rule['ids_without_group']} ID(s) have no group, so their split is not verified; "
                         "the groups there are follow the hash rule")
        elif rule["verified"]:
            lines.append("ok    assignment record: every group is in the split that its hash rule gives")
        else:
            lines.append(f"skip  assignment record: the mode {rule['mode']} has no rule to verify")

    lines.append("")
    if report["status"] == "passed":
        lines.append("PASSED")
    elif report["status"] == "incomplete":
        lines.append("INCOMPLETE - metadata is missing, so the split is not verified (not a pass)")
    else:
        lines.append(f"FAILED ({', '.join(report['failure_kind'])}) - see the checks above")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("splits", help="JSON file mapping split names to ID lists")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--strict", action="store_true",
                        help="every sample needs grouping (and, with temporal_order, timestamp) metadata")
    parser.add_argument("--status", default="unvalidated", choices=STATUSES,
                    help="status label of the input data, echoed as status_label in the output (default unvalidated)")
    parser.add_argument("--case-sensitive", action="store_true",
                        help="compare IDs and groups with case (default: case-folded; whitespace is always stripped)")
    args = parser.parse_args()

    try:
        with open(args.splits, encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict):
            raise ValueError("splits file must contain a JSON object")
        report = check(payload, strict=args.strict, case_sensitive=args.case_sensitive)
        report["status_label"] = args.status
        text = json.dumps(report, indent=2, allow_nan=False) if args.json else _format(report)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:  # JSON status, exit 2 (F-04)
        print(json.dumps({"status": "rejected", "status_label": args.status, "error": f"{type(exc).__name__}: {exc}"}))
        sys.exit(2)

    print(text)
    sys.exit({"passed": 0, "failed": 1, "incomplete": 3}[report["status"]])


if __name__ == "__main__":
    main()

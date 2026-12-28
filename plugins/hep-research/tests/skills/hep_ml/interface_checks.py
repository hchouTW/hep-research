"""Shared checks of the hep-ml interfaces I2 to I8 (docs/dev/hep-ml/interfaces.md, version 1).

Each check takes a file or an object and returns a list of problems; an empty list means that it fits the interface.
The producer and every consumer of an interface call the same check. The fixtures are synthetic.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path

ML = Path(__file__).resolve().parents[3] / "skills" / "hep-ml"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "interfaces"
for _folder in (ML / "assets", ML / "scripts"):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import fold_rules  # noqa: E402

SHA256 = re.compile(r"sha256:[0-9a-f]{64}")
NULL = type(None)
NUMBER = (int, float)


def sha256_of(path) -> str:
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


def strict_json(path) -> dict:
    def refuse(name):
        raise ValueError(f"{path}: {name} is not strict JSON")
    return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=refuse)


def _is(value, kinds) -> bool:
    kinds = kinds if isinstance(kinds, tuple) else (kinds,)
    if isinstance(value, bool):
        return bool in kinds
    return isinstance(value, kinds) and not (isinstance(value, float) and not math.isfinite(value))


def _fields(found, wanted: dict, where: str, optional: dict | None = None) -> list[str]:
    """Missing keys and wrong types. wanted, optional: key -> type or tuple of types."""
    if not isinstance(found, dict):
        return [f"{where}: not an object"]
    problems = [f"{where}.{k}: missing" for k in wanted if k not in found]
    for key, kinds in {**wanted, **(optional or {})}.items():
        if key in found and not _is(found[key], kinds):
            problems.append(f"{where}.{key}: wrong type or not finite: {found[key]!r}")
    return problems


def _strings(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


# ---------------------------------------------------------------- I2: run_summary.json

def fold_record_problems(summary: dict) -> list[str]:
    """The part of lane A: folds.key_columns, key_forms, method, and the factors of the training weights."""
    folds = summary.get("folds")
    problems = _fields(folds, {"k": int, "method": str, "key_columns": list, "key_forms": dict}, "folds",
                       {"salt": (str, NULL), "validation_salt": (str, NULL)})
    if problems:
        return problems
    k = folds["k"]
    if not _strings(folds["key_columns"]) or not folds["key_columns"]:
        problems.append("folds.key_columns: need a list of column names")
    if set(folds["key_forms"]) != set(folds["key_columns"]) or not set(folds["key_forms"].values()) <= set(fold_rules.KEY_FORMS):
        problems.append(f"folds.key_forms: need integer or text for every key column, not {folds['key_forms']}")
    methods = {fold_rules.number_method(k), fold_rules.hash_method(k), f"group hash mod {k}", "manifest"}
    if folds["method"] not in methods:
        problems.append(f"folds.method: {folds['method']!r} is none of {sorted(methods)}")
    if (folds.get("salt") is not None) != folds["method"].startswith("group hash"):
        problems.append("folds.salt: set exactly for the group hash")
    by_group = folds["method"].startswith("group hash") or folds["method"] == "manifest"
    salt = ((summary.get("assignment") or {}).get("salt") or "validation") if by_group else None
    if folds.get("validation_salt") != salt:
        problems.append(f"folds.validation_salt: {folds.get('validation_salt')!r}, the rule gives {salt!r}")
    weights = summary.get("weights")
    problems += _fields(weights, {"class_balancing": str, "training": dict}, "weights")
    if problems:
        return problems
    if weights["class_balancing"] not in ("none", "equal-sum"):
        problems.append(f"weights.class_balancing: {weights['class_balancing']!r}")
    training = weights["training"]
    problems += _fields(training, {"scale": dict, "class_factors_per_fold": (list, NULL)}, "weights.training")
    if problems:
        return problems
    factors = training["scale"].get("factor_per_fold")
    if training["scale"].get("option") not in ("mean-one", "none"):
        problems.append(f"weights.training.scale.option: {training['scale'].get('option')!r}")
    if not isinstance(factors, list) or len(factors) != k or not all(_is(f, NUMBER) and f > 0 for f in factors):
        problems.append(f"weights.training.scale.factor_per_fold: need {k} positive numbers, not {factors!r}")
    elif training["scale"].get("option") == "none" and any(f != 1 for f in factors):
        problems.append("weights.training.scale.factor_per_fold: must be 1.0 without a scale")
    per_class = training["class_factors_per_fold"]
    if (per_class is None) != (weights["class_balancing"] == "none"):
        problems.append("weights.training.class_factors_per_fold: null exactly without class balancing")
    elif per_class is not None and (len(per_class) != k or not all(
            isinstance(f, dict) and set(f) == {"signal", "background"} and all(_is(v, NUMBER) and v > 0 for v in f.values())
            for f in per_class)):
        problems.append(f"weights.training.class_factors_per_fold: need {k} objects with positive signal and background")
    return problems


def applied_run_problems(summary: dict, folder) -> list[str]:
    """The part of lanes B2 and C2. Absent fields are allowed; folder: where run_summary.json lies."""
    problems = _fields(summary, {}, "summary", {
        "fold_group_columns": (dict, NULL), "assignment": (dict, NULL), "rounds_per_fold": list,
        "training_sample_kind": (str, NULL), "missing_rates": dict, "domain_models": list})
    if problems:
        return problems
    k = summary["folds"]["k"]
    groups = summary.get("fold_group_columns")
    if groups is not None and not (_strings(groups.get("columns")) and isinstance(groups.get("case_sensitive"), bool)):
        problems.append(f"fold_group_columns: need columns and case_sensitive, not {groups}")
    if summary.get("assignment") is not None:
        problems += assignment_problems(summary["assignment"])
    if "rounds_per_fold" in summary and not (len(summary["rounds_per_fold"]) == k and all(
            _is(r, int) and r >= 1 for r in summary["rounds_per_fold"])):
        problems.append(f"rounds_per_fold: need {k} integers >= 1")
    if summary.get("training_sample_kind") not in ("simulation", "data", "mixed", None):
        problems.append(f"training_sample_kind: {summary['training_sample_kind']!r}")
    if "missing_rates" in summary:
        rates = summary["missing_rates"]
        if list(rates) != summary["features"] or not all(_is(r, NUMBER) and 0 <= r <= 1 for r in rates.values()):
            problems.append("missing_rates: need a fraction for every feature, in feature order")
    patterns = []
    for i, model in enumerate(summary.get("domain_models", [])):
        where = f"domain_models[{i}]"
        found = _fields(model, {"missing_features": list, "features": list, "file": str, "sha256": str, "rows": int,
                                "events": int, "seed": int}, where)
        problems += found
        if found:
            continue
        missing = model["missing_features"]
        patterns.append(tuple(missing))
        if missing != [f for f in summary["features"] if f in missing] or \
                model["features"] != [f for f in summary["features"] if f not in missing]:
            problems.append(f"{where}: missing_features and features must divide the features, in feature order")
        if not 0 < model["events"] <= model["rows"]:
            problems.append(f"{where}: events must be positive and at most rows")
        path = Path(folder) / model["file"]
        if Path(model["file"]).name != model["file"] or not path.is_file():
            problems.append(f"{where}.file: need the name of a file in the run folder")
        elif sha256_of(path) != model["sha256"]:
            problems.append(f"{where}.sha256: does not fit the file")
        else:
            from check_surrogate_domain import DomainModel
            DomainModel.from_dict(strict_json(path))
    if len(set(patterns)) != len(patterns):
        problems.append("domain_models: a pattern occurs twice")
    return problems


# ---------------------------------------------------------------- I3: scored sample

FIXED_COLUMNS = ("id", "fold", "out_of_domain", "ood_reasons")


def is_reserved_score_column(name: str) -> bool:
    """A name that a kept column must not have."""
    return name in FIXED_COLUMNS or name in ("score", "calibrated_score") or name.startswith(("score_", "calibrated_score_"))


def _cell_number(text: str) -> bool:
    try:
        return math.isfinite(float(text))
    except ValueError:
        return False


def scored_sample_problems(path) -> list[str]:
    """The CSV file and its sidecar <path>.json."""
    side = strict_json(f"{path}.json")
    problems = _fields(side, {
        "format": str, "scores_sha256": str, "rows": int, "score_columns": list, "calibrated_score_columns": list,
        "kept_columns": list, "score_kind": str, "model_hash": str, "calibration": (dict, NULL), "fold_rule": dict,
        "sample_kind": (str, NULL), "region": (str, NULL), "domain": dict, "status_label": str}, "sidecar",
        {"fallback_rows": int, "training_events": dict})
    if problems:
        return problems
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, strict=True)
        header, rows = list(reader.fieldnames or []), list(reader)
    scores, calibrated, kept = side["score_columns"], side["calibrated_score_columns"], side["kept_columns"]
    reasons = ["ood_reasons"] if "ood_reasons" in header else []
    if header != ["id", "fold", *scores, *calibrated, "out_of_domain", *reasons, *kept]:
        problems.append(f"columns {header} do not follow the order of the interface and the sidecar")
        return problems
    if side["format"] != "hep-ml-scored-sample/1":
        problems.append(f"format: {side['format']!r}")
    if side["scores_sha256"] != sha256_of(path) or side["rows"] != len(rows):
        problems.append("scores_sha256 or rows does not fit the CSV file")
    if scores != ["score"] and not (len(scores) > 2 and all(s.startswith("score_") for s in scores)):
        problems.append(f"score_columns: {scores}")
    if calibrated not in ([], [f"calibrated_{s}" for s in scores]) or bool(calibrated) != (side["calibration"] is not None):
        problems.append("calibrated_score_columns: one per score column, exactly with a calibration")
    if any(is_reserved_score_column(c) for c in kept) or len(set(kept)) != len(kept):
        problems.append(f"kept_columns: reserved or repeated name in {kept}")
    if side["score_kind"] not in ("probability", "value"):
        problems.append(f"score_kind: {side['score_kind']!r}")
    if not SHA256.fullmatch(side["model_hash"]):
        problems.append("model_hash: not sha256:<64 hex digits>")
    if side["calibration"] is not None and not (SHA256.fullmatch(str(side["calibration"].get("sha256")))
                                                and isinstance(side["calibration"].get("method"), str)):
        problems.append("calibration: need sha256 and method")
    problems += fold_rule_problems(side)
    if side["sample_kind"] not in ("simulation", "data", None):
        problems.append(f"sample_kind: {side['sample_kind']!r}")
    if side["region"] not in ("control", "sideband", "unblinded", None) or \
            (side["sample_kind"] == "data") != (side["region"] is not None):
        problems.append(f"region: {side['region']!r} for sample kind {side['sample_kind']!r}")
    k = side["fold_rule"].get("k")
    for n, row in enumerate(rows, 1):
        if (row["fold"] == "") != (k is None) or (k is not None and row["fold"] not in {str(i) for i in range(k)}):
            problems.append(f"row {n}: fold {row['fold']!r} with k = {k}")
        if any(row[c] != "" and not _cell_number(row[c]) for c in (*scores, *calibrated)):
            problems.append(f"row {n}: a score is no finite number")
        if row["out_of_domain"] not in ("0", "1", ""):
            problems.append(f"row {n}: out_of_domain {row['out_of_domain']!r}")
    if len({row["id"] for row in rows}) != len(rows):
        problems.append("id: not unique")
    flags = [row["out_of_domain"] for row in rows]
    optional = {k: v for k, v in side["domain"].items() if k in ("full_model", "range_failures")}
    if {k: v for k, v in side["domain"].items() if k not in optional} != {
            "checked": len(flags) - flags.count(""), "out_of_domain": flags.count("1"), "not_checked": flags.count("")}:
        problems.append(f"domain: {side['domain']} does not fit the column out_of_domain")
    return problems + domain_count_problems(optional, len(flags), flags.count("1")) + training_event_problems(side)


def training_event_problems(side: dict) -> list[str]:
    """The optional record of the rows by their part of the split that the model was trained with."""
    record = side.get("training_events")
    if record is None:
        return []
    problems = _fields(record, {"status": str, **dict.fromkeys(("train", "val", "test", "unlisted"), (int, NULL)), "reason": (str, NULL)}, "training_events")
    if problems:
        return problems
    counts = tuple(record[part] for part in ("train", "val", "test", "unlisted"))
    if record["status"] == "checked":
        good = record["reason"] is None and None not in counts and min(counts) >= 0 and sum(counts) == side["rows"]
    else:
        good = record["status"] == "not-checked" and record["reason"] and counts == (None,) * 4
    return [] if good else [f"training_events: {record} for {side['rows']} rows"]


def domain_count_problems(counts: dict, rows: int, out_of_domain: int) -> list[str]:
    """The optional counts of the sidecar's domain. A row that fails either check is out of domain."""
    problems = _fields(counts, {}, "domain", {"full_model": dict, "range_failures": int})
    full = counts.get("full_model", {"checked": 0, "flagged": 0})
    problems = problems or _fields(full, {"checked": int, "flagged": int}, "domain.full_model")
    if problems:
        return problems
    if not 0 <= full["flagged"] <= full["checked"] <= rows or full["flagged"] > out_of_domain:
        problems.append(f"domain.full_model: {full} for {rows} rows, {out_of_domain} out of domain")
    if not 0 <= counts.get("range_failures", 0) <= out_of_domain:
        problems.append(f"domain.range_failures: {counts['range_failures']} for {out_of_domain} rows out of domain")
    return problems


def fold_rule_problems(side: dict) -> list[str]:
    """fold_rule and fallback_rows of a sidecar."""
    rule = side["fold_rule"]
    problems = _fields(rule, {"rule": str, "k": (int, NULL), "method": (str, NULL), "salt": (str, NULL),
                              "reason": (str, NULL)}, "fold_rule", {"fallback": (str, NULL)})
    if problems:
        return problems
    if rule["rule"] not in ("own-fold", "average", "single-model"):
        problems.append(f"fold_rule.rule: {rule['rule']!r}")
    if (rule["reason"] is not None) != (rule["rule"] == "average"):
        problems.append("fold_rule.reason: set exactly for average")
    single = rule["rule"] == "single-model"
    if (rule["k"] is None) != single or (rule["method"] is None) != single or (single and rule["salt"] is not None):
        problems.append("fold_rule: k and method are null exactly for a single model")
        return problems
    fallback = fold_rules.hash_method(rule["k"]) if rule["method"] == "manifest" else None
    if rule.get("fallback") != fallback:
        problems.append(f"fold_rule.fallback: {rule.get('fallback')!r}, need {fallback!r} for method {rule['method']!r}")
    rows = side.get("fallback_rows")
    if (rows is not None) != (fallback is not None) or (rows is not None and not _is(rows, int)) or (rows or 0) < 0:
        problems.append("fallback_rows: number of rows, set exactly with a fallback")
    return problems


def template_set_problems(paths) -> list[str]:
    """Scored samples of one template set (lane E): one model, one calibration, one fold rule. A fallback that is null and
    one that is absent say the same."""
    problems = [p for path in paths for p in scored_sample_problems(path)]
    sides = [strict_json(f"{path}.json") for path in paths]
    for side in sides:
        side["fold_rule"].setdefault("fallback", None)
    return problems + [f"{key}: differs between the samples" for key in ("model_hash", "calibration", "fold_rule")
                       if any(side[key] != sides[0][key] for side in sides)]


def score_pair_problems(first, second) -> list[str]:
    """Two files of scores of the same events (lane L); each with its sidecar, or without one as id and score."""
    problems, ids, sides = [], [], []
    for path in (first, second):
        with open(path, newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle, strict=True)
            header, rows = list(reader.fieldnames or []), list(reader)
        if Path(f"{path}.json").is_file():
            problems += scored_sample_problems(path)
            sides.append(strict_json(f"{path}.json"))
        elif not {"id", "score"} <= set(header):
            problems.append(f"{path}: need the columns id and score without a sidecar")
        elif any(r["score"] != "" and not _cell_number(r["score"]) for r in rows):
            problems.append(f"{path}: a score is no finite number")
        ids.append([r.get("id") for r in rows])
        if len(set(ids[-1])) != len(ids[-1]):
            problems.append(f"{path}: id not unique")
    if set(ids[0]) != set(ids[1]):
        problems.append("the files hold different ids")
    if len(sides) == 2:
        problems += [f"{key}: differs between the files" for key in ("score_kind", "score_columns", "fold_rule")
                     if sides[0].get(key) != sides[1].get(key)]
    return problems


# ---------------------------------------------------------------- I4: split manifest

def assignment_problems(record: dict) -> list[str]:
    problems = _fields(record, {"mode": str, "salt": (str, NULL), "seed": (int, NULL), "folds": (int, NULL),
                                "fractions": (list, NULL), "group_columns": list, "case_sensitive": bool,
                                "tool_version": str}, "assignment")
    if problems:
        return problems
    if record["mode"] not in ("hash", "random-groups", "temporal"):
        problems.append(f"assignment.mode: {record['mode']!r}")
    if (record["salt"] is not None) != (record["mode"] == "hash") or \
            (record["seed"] is not None) != (record["mode"] == "random-groups"):
        problems.append("assignment: salt is set exactly for hash, seed exactly for random-groups")
    if (record["folds"] is None) == (record["fractions"] is None) or (record["folds"] or 2) < 2:
        problems.append("assignment: need either folds >= 2 or fractions")
    fractions = record["fractions"]
    if fractions is not None and not (len(fractions) == 3 and all(_is(f, NUMBER) and f >= 0 for f in fractions)
                                      and abs(sum(fractions) - 1) < 1e-6):
        problems.append(f"assignment.fractions: {fractions}")
    if not _strings(record["group_columns"]) or not record["group_columns"]:
        problems.append("assignment.group_columns: need a list of column names")
    return problems


def _case_rule(manifest: dict) -> bool:
    record = manifest.get("assignment")
    return isinstance(record, dict) and record.get("case_sensitive") is True


def manifest_problems(manifest: dict) -> list[str]:
    """The strict split check, the record, and for the mode hash every group in the split its rule gives."""
    from check_split_integrity import RESERVED_KEYS, check
    report = check(manifest, strict=True, case_sensitive=_case_rule(manifest))
    problems = [] if report["passed"] else [f"check_split_integrity: {report['status']} {report['failure_kind']}"]
    record = manifest.get("assignment")
    if record is None:
        return problems
    faults = assignment_problems(record)
    problems += faults
    if faults or record["mode"] != "hash":
        return problems
    for split, ids in manifest.items():
        if split in RESERVED_KEYS:
            continue
        for group in sorted({manifest["groups"][i] for i in ids}):
            if hash_split(group, record) != split:
                problems.append(f"group {group!r} is in {split}, its rule gives {hash_split(group, record)}")
    return problems


def hash_split(group: str, record: dict) -> str:
    """The split of a group by the record alone."""
    if record["folds"] is not None:
        return f"fold{fold_rules.group_fold(group, record['salt'], record['folds'])}"
    place, (train, val, _) = fold_rules.group_fraction(group, record["salt"]), record["fractions"]
    return "train" if place < train else "val" if place < train + val else "test"


# ---------------------------------------------------------------- I5: split test

NOT_RUN = ("too-few-groups", "too-few-rows-per-column", "not-converged", "too-many-pairs", "missing-dependency")


def split_test_inputs(shift: float = 0.0, seed: int = 5, rows: int = 2000, groups: int = 40) -> dict:
    """Two synthetic samples in groups, with the first feature of the target shifted. Arguments of split_test by name."""
    import numpy as np
    rng = np.random.default_rng(seed)
    label = np.arange(rows) % groups
    target = rng.normal(size=(rows, 2)) + np.array([shift, 0.0])
    return {"Xr": rng.normal(size=(rows, 2)), "wr": np.ones(rows), "gr": np.char.add("r", label.astype(str)),
            "Xt": target, "wt": np.ones(rows), "gt": np.char.add("t", label.astype(str))}


def split_test_problems(result: dict) -> list[str]:
    problems = _fields(result, {
        "status": str, "reason": (str, NULL), "rejects": (bool, NULL), "auc": (*NUMBER, NULL), "auc_se": (*NUMBER, NULL),
        "t": (*NUMBER, NULL), "dof": (*NUMBER, NULL), "p": (*NUMBER, NULL), "perfect_separation": bool,
        "n_test_groups": dict, "n_train_rows": int, "n_columns": int, "critical_auc": (*NUMBER, NULL), "classifier": str,
        "alpha": NUMBER, "seed": int}, "split_test")
    if problems:
        return problems
    if result["status"] not in ("ok", "not-run"):
        problems.append(f"status: {result['status']!r}")
    ran = result["status"] == "ok"
    if (result["reason"] is None) != ran or (not ran and result["reason"] not in NOT_RUN):
        problems.append(f"reason: {result['reason']!r} with status {result['status']}")
    if (result["rejects"] is None) == ran:
        problems.append("rejects: null exactly when the test did not run")
    if set(result["n_test_groups"]) != {"reference", "target"}:
        problems.append(f"n_test_groups: {result['n_test_groups']}")
    if result["classifier"] not in ("logistic", "bdt"):
        problems.append(f"classifier: {result['classifier']!r}")
    if ran:
        if result["auc"] is None or result["p"] is None or not (0 <= result["auc"] <= 1 and 0 <= result["p"] <= 1):
            problems.append("auc and p: need numbers in [0, 1]")
        elif result["rejects"] != (result["auc"] > 0.5 and result["p"] < result["alpha"]):
            problems.append("rejects: does not follow from auc, p and alpha")
        if (result["t"] is None) != (result["dof"] is None):
            problems.append("t and dof: null together, at zero variance")
    return problems


# ---------------------------------------------------------------- I6: per-event scores

def _event_scores(path) -> tuple[list[str], list[dict]]:
    if str(path).endswith(".npz"):
        import numpy as np
        with np.load(path, allow_pickle=False) as archive:
            columns = {k: [str(v) for v in archive[k].tolist()] for k in archive.files}
        return list(columns), [dict(zip(columns, row)) for row in zip(*columns.values())]
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, strict=True)
        return list(reader.fieldnames or []), list(reader)


def event_score_problems(path, metric: str = "auc") -> list[str]:
    header, rows = _event_scores(path)
    seeds = [c for c in header if c.startswith("score_")]
    problems = [f"column {c} is missing" for c in ("id", "label") if c not in header]
    if len(seeds) < 2:
        problems.append("need at least two columns score_<seed>")
    if set(header) - {"id", "label", "weight", "group", *seeds}:
        problems.append(f"unknown columns in {header}")
    if problems:
        return problems
    if len({r["id"] for r in rows}) != len(rows) or not rows:
        problems.append("id: empty or not unique")
    numbers = [c for c in ("label", "weight", *seeds) if c in header]
    bad = [f"row {n}, {c}: {r[c]!r}" for n, r in enumerate(rows, 1) for c in numbers if not _cell_number(r[c])]
    if not bad and metric == "auc" and {float(r["label"]) for r in rows} != {0.0, 1.0}:
        problems.append("label: need 0 and 1 for auc")
    return problems + bad


def event_score_pair_problems(baseline, variant, metric: str = "auc") -> list[str]:
    problems = event_score_problems(baseline, metric) + event_score_problems(variant, metric)
    if problems:
        return problems
    one, two = ({r["id"]: r for r in _event_scores(p)[1]} for p in (baseline, variant))
    if set(one) != set(two):
        return ["the files hold different ids"]
    for name, default in (("label", None), ("weight", "1"), ("group", None)):
        same = (lambda a, b: a == b) if name == "group" else (lambda a, b: float(a) == float(b))
        if any((name in one[i]) != (name in two[i]) and default is None for i in one):
            problems.append(f"{name}: in one file only")
        elif not all(same(one[i].get(name, default) or "0", two[i].get(name, default) or "0") for i in one):
            problems.append(f"{name}: differs between the files")
    return problems


# ---------------------------------------------------------------- I7: checkpoint metadata

def checkpoint_problems(checkpoint: dict) -> list[str]:
    """Structure of a loaded checkpoint; needs no PyTorch."""
    problems = _fields(checkpoint, {"epoch": int, "model_state_dict": dict, "optimizer_state_dict": dict,
                                    "scheduler_state_dict": dict, "best_metric": NUMBER, "best_metric_name": str,
                                    "best_epoch": int, "config": dict, "metadata": dict}, "checkpoint")
    return problems or metadata_problems(checkpoint["metadata"])


def metadata_problems(meta: dict) -> list[str]:
    problems = _fields(meta, {
        "task": str, "model": dict, "features": list, "units": dict, "labels": list, "preprocessing": list,
        "training_domain": dict, "weights": dict, "seeds": dict, "precision": str, "grouping_key": str,
        "split_manifest": str, "split_manifest_sha256": str}, "metadata", {"inputs": dict, "domain_features": list})
    if problems:
        return problems
    if meta["task"] not in ("classification", "regression"):
        problems.append(f"task: {meta['task']!r}")
    if not isinstance(meta["model"].get("type"), str):
        problems.append("model.type: need the registered name")
    for name in ("features", "labels", *(["domain_features"] if "domain_features" in meta else [])):
        if not _strings(meta[name]):
            problems.append(f"{name}: need a list of names")
    kinds = [step.get("step") if isinstance(step, dict) else None for step in meta["preprocessing"]]
    inputs = meta.get("inputs", {"kind": "table"})
    particles = inputs.get("particle_features") if inputs.get("kind") == "sets" else None
    if not set(kinds) <= {"missing-values", "standardize", "standardize-particles"} or kinds != sorted(set(kinds)):
        problems.append(f"preprocessing: steps {kinds}; missing-values comes before standardize, then standardize-particles, "
                        "each at most once")
        return problems
    for step in meta["preprocessing"]:
        if step["step"] == "standardize":
            if step["features"] != meta["features"] or not len(step["mean"]) == len(step["std"]) == len(meta["features"]):
                problems.append("standardize: need mean and std for the features in order")
        elif step["step"] == "standardize-particles":
            if step["features"] != particles or not len(step["mean"]) == len(step["std"]) == len(particles) or \
                    not all(_is(s, NUMBER) and s > 0 for s in step["std"]):
                problems.append("standardize-particles: only for sets, mean and positive std for particle_features in order")
        elif not (isinstance(step.get("features"), dict) and set(step["features"]) <= set(meta["features"])
                  and all(isinstance(v, list) and v for v in step["features"].values())
                  and set(step.get("fill", {})) == set(step["features"]) and _strings(step.get("indicators"))):
            problems.append("missing-values: need features (sentinels), a fill value for each of them, and indicators")
    defined = list(meta["features"])
    if inputs.get("kind") == "sets":
        problems += _set_input_problems(meta, inputs)
        defined += ["multiplicity", *(f"{kind}:{f}" for f in particles or [] for kind in ("sum", "max"))]
        if not meta.get("domain_features"):
            problems.append("domain_features: a set model needs summary features")
    elif inputs.get("kind") != "table":
        problems.append(f"inputs.kind: {inputs.get('kind')!r}")
    names = meta.get("domain_features", meta["features"])
    if not set(names) <= set(defined) or len(set(names)) != len(names):
        problems.append(f"domain_features: undefined or repeated name in {names}")
    if any(len(meta["training_domain"].get(end, ())) != len(names) for end in ("min", "max")):
        problems.append("training_domain: min and max need one number per domain feature")
    return problems


def _set_input_problems(meta: dict, inputs: dict) -> list[str]:
    problems = _fields(inputs, {"particle_features": list, "mask": (str, NULL), "event_features": list,
                                 "max_particles": int, "truncated_fraction": NUMBER}, "inputs")
    if problems:
        return problems
    if not _strings(inputs["particle_features"]) or not inputs["particle_features"]:
        problems.append("inputs.particle_features: need a list of names")
    if inputs["event_features"] != meta["features"]:
        problems.append("inputs.event_features: must be the features, in the same order")
    if any(f == "multiplicity" or f.startswith(("sum:", "max:")) for f in inputs["event_features"]):
        problems.append("inputs.event_features: a name of the closed list of summary features")
    if inputs["max_particles"] < 1 or not 0 <= inputs["truncated_fraction"] <= 1:
        problems.append("inputs: max_particles must be positive, truncated_fraction in [0, 1]")
    return problems


# ---------------------------------------------------------------- I8: calibration for more than two classes

def class_calibration_problems(document: dict, labels=None) -> list[str]:
    """labels: the class names of the model, if known."""
    problems = _fields(document, {"model_hash": (str, NULL), "calibration": dict}, "file",
                       {"ratio_working_points": list})
    if problems:
        return problems
    block = document["calibration"]
    problems += _fields(block, {"method": str, "classes": list, "params": dict, "fit_sample": str, "validation": dict,
                                "sample_check": dict, "outcome": str, "warnings": list}, "calibration")
    if problems:
        return problems
    classes, params = block["classes"], block["params"]
    if not _strings(classes) or len(classes) < 3 or len(set(classes)) != len(classes):
        problems.append(f"calibration.classes: need three or more names, not {classes}")
    if labels is not None and classes != list(labels):
        problems.append(f"calibration.classes: {classes} are not the labels of the model {list(labels)}")
    if params.get("input") != "log-probability":
        problems.append("calibration.params.input: need log-probability")
    if block["method"] == "temperature":
        if not _is(params.get("temperature"), NUMBER) or params["temperature"] <= 0:
            problems.append("calibration.params.temperature: need a positive number")
    elif block["method"] == "vector":
        for name in ("scale", "offset"):
            if not (isinstance(params.get(name), list) and len(params[name]) == len(classes)
                    and all(_is(v, NUMBER) for v in params[name])):
                problems.append(f"calibration.params.{name}: need {len(classes)} numbers")
    else:
        problems.append(f"calibration.method: {block['method']!r}")
    for i, point in enumerate(document.get("ratio_working_points", [])):
        problems += _fields(point, {"numerator": str, "denominator": str, "target_efficiency": NUMBER, "cut": NUMBER,
                                    "numerator_efficiency": NUMBER, "denominator_efficiency": NUMBER},
                            f"ratio_working_points[{i}]")
        if not {point.get("numerator"), point.get("denominator")} <= set(classes):
            problems.append(f"ratio_working_points[{i}]: unknown class")
    return problems


def apply_class_calibration(probabilities, block: dict):
    """The formula of I8, written independently of calibration.py and inference.py, to compare them with."""
    import numpy as np
    z = np.log(np.clip(np.asarray(probabilities, dtype=float), 1e-12, None))
    params = block["params"]
    z = z / params["temperature"] if block["method"] == "temperature" else \
        z * np.asarray(params["scale"]) + np.asarray(params["offset"])
    z = np.exp(z - z.max(axis=1, keepdims=True))
    return z / z.sum(axis=1, keepdims=True)


# ---------------------------------------------------------------- stubs

def stub_problems(script: str, arguments: list[str], file_options: list[str], folder) -> list[str]:
    """Contract of a tool that is not built yet: missing file exit 2, valid call incomplete with exit 3, nothing written."""
    import subprocess
    folder = Path(folder)
    given = folder / "input.json"
    given.write_text("{}")
    before = sorted(folder.rglob("*"))
    problems = []
    for path, code, status in ((folder / "missing.json", 2, "rejected"), (given, 3, "incomplete")):
        argv = [*arguments, *(part for option in file_options for part in (option, str(path)))]
        res = subprocess.run([sys.executable, "-I", str(ML / "scripts" / script), *argv], cwd=folder, capture_output=True,
                             text=True, timeout=120)
        try:
            found = json.loads(res.stdout)
        except ValueError:
            found = {}
        if (res.returncode, found.get("status")) != (code, status) or "Traceback" in res.stderr or \
                (code == 3 and found.get("reason") != "not-implemented"):
            problems.append(f"{script} {argv}: exit {res.returncode}, {res.stdout[-300:]}{res.stderr[-300:]}")
    if sorted(folder.rglob("*")) != before:
        problems.append(f"{script}: wrote files")
    return problems

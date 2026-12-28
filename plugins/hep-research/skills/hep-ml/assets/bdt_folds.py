"""BDT trainer, part 2: event keys, folds, the validation part of each fold and the check of the fold manifest.

Keys, folds and the validation part follow fold_rules.py, which other tools use for the same events. How the parts work
together: bdt_inputs.py.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

_ASSETS = Path(__file__).resolve().parent
for _folder in (_ASSETS, _ASSETS.parent / "scripts"):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import fold_rules  # noqa: E402
from bdt_inputs import InputError, Stop  # noqa: E402
from fold_rules import is_validation  # noqa: E402

SPLIT_CHECK = _ASSETS.parent / "scripts" / "check_split_integrity.py"
DEFAULTS = {"validation_fraction": 0.2}


def check_config(cfg: dict) -> None:
    """Checks of new keys go here; those of folds, event_number and validation_fraction are in bdt_inputs.check_config."""


def needed_columns(cfg: dict) -> list[str]:
    """Without the event-number columns: event_keys looks for them, after the checks of the numeric columns."""
    return []


def _key_values(values) -> list:
    """fold_rules refuses Booleans, lists and objects as keys; here they are text."""
    values = values.tolist() if hasattr(values, "tolist") else values
    if not {bool, list, dict} & set(map(type, values)):
        return values
    return [str(v) if isinstance(v, (bool, list, dict)) else v for v in values]


def key_column(values: list) -> tuple[list[str], str]:
    """The keys of one column as text and the form of the column, "integer" or "text" (fold_rules.key_form)."""
    form, keys = fold_rules.key_form(_key_values(values))
    return keys, form


def event_keys(cols: dict, cfg: dict, n: int) -> tuple[list[str], dict, list[int]]:
    """Per row the event key and its fold; and how the folds were made, for the run summary."""
    key_cols = cfg["event_number"] if isinstance(cfg["event_number"], list) else [cfg["event_number"]]
    for c in key_cols:
        if c not in cols:
            raise InputError(f"event-number column {c!r} is not in the data")
        if len(cols[c]) != n:
            raise InputError(f"event-number column {c!r} has {len(cols[c])} rows, the label column {n}")
    columns, method = [_key_values(cols[c]) for c in key_cols], None
    if len(columns) == 1 and fold_rules.event_number(key_column(columns[0][:1])[0][0]) is None:
        method = fold_rules.hash_method(cfg["folds"])  # one key that is no number decides; saves reading all as numbers
    assigned = fold_rules.assign_event_folds(columns, cfg["folds"], method=method)
    how = {"method": assigned["method"], "key_columns": key_cols, "key_forms": dict(zip(key_cols, assigned["forms"]))}
    return assigned["keys"], how, assigned["folds"]


def fold_parts(state: dict, k: int) -> dict:
    """The masks of the parts for test fold k: train and early_stopping hold the events that the policy for negative weights
    leaves in training, validation (which chooses the hyperparameters) and test hold all of theirs."""
    own, validation, used = state["fold"] == k, state["validation_rows"][k], state["used_in_training"]
    return {"train": ~own & ~validation & used, "early_stopping": validation & used, "validation": validation, "test": own}


def folds_record(state: dict) -> dict:
    """The block "folds" of the run summary and of the output."""
    return {"k": state["n_folds"], **state["fold_rule"],
            "rows_per_fold": [int((state["fold"] == k).sum()) for k in range(state["n_folds"])]}


# ---------------------------------------------------------------- stages

def assign_folds(args, state: dict) -> None:
    np, cfg, K = state["np"], state["cfg"], state["cfg"]["folds"]
    keys, rule, fold = event_keys(state["columns"], cfg, state["n"])
    fold = np.array(fold)
    is_val = np.array([is_validation(k, float(cfg["validation_fraction"])) for k in keys])
    names = cfg["event_number"]
    state.update(n_folds=K, event_keys=keys, split_groups=keys, fold=fold, fold_rule=rule,
                 validation_rows=[(fold != k) & is_val for k in range(K)],
                 grouping_key="+".join(names) if isinstance(names, list) else names)


def check_folds(args, state: dict) -> None:
    """Writes the fold manifest, checks it for leaks, and checks that every fold can be trained and validated."""
    np, cfg, y, ids, groups, fold = (state[name] for name in ("np", "cfg", "y", "ids", "split_groups", "fold"))
    n, K, reg, out_dir = state["n"], state["n_folds"], state["regression"], state["out_dir"]
    fold_of_row = fold.tolist()  # Python integers compare faster than NumPy scalars
    manifest = {f"fold{k}": [ids[i] for i in range(n) if fold_of_row[i] == k] for k in range(K)}
    manifest["groups"] = {ids[i]: groups[i] for i in range(n)}
    man_path = out_dir / "fold_manifest.json"
    man_path.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    man_sha = hashlib.sha256(man_path.read_bytes()).hexdigest()
    check = subprocess.run([sys.executable, "-B", str(SPLIT_CHECK), str(man_path), "--json", "--strict"],
                           capture_output=True, text=True, timeout=600)
    (out_dir / "split_report.json").write_text(check.stdout, encoding="utf-8")
    if check.returncode != 0:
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

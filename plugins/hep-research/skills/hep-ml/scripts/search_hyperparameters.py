#!/usr/bin/env python3
"""Hyperparameter search with grouped folds, as a local run or a batch campaign, and an honest check of its winner.

Purpose: find a better training configuration for train_bdt.py or assets/train_classifier.py without quoting the best of
many trials as performance. Four steps: plan (tables, folds, list of trials), run (train them), collect (rank them),
confirm (winner against a reference configuration on events that no trial used). The script never submits a job.
Method: <plugin root>/skills/hep-ml/references/hyperparameter-search.md

  methods    grid (every combination), random (trials points; point i depends on the seed and on i only) or halving:
             points compete with a small budget (n_estimators of the BDT, epochs of the network), the best 1/factor go
             on with factor times the budget. The winner comes from the last round; a failed trial is never promoted.
  folds      whole groups, by a salted hash of the group columns; every trial of a search has the same folds.
  objective  auc: mean of the AUC of each fold, never the pooled AUC; asimov: largest Asimov significance over the
             distinct cuts of the out-of-fold scores; rmse: of all out-of-fold predictions; command: one number that your
             program prints. The first three use the signed weights.
  nested     true: one search inside every outer fold, and one on all events that gives the recommended point. The
             outer folds then give the performance of the search procedure. It costs (outer_folds + 1) searches.
  unused     confirm needs events that no trial used: the outer folds, the test split of split_manifest, or
             --confirm-data, a table without a group of the searched one. Without them its status is incomplete, and the
             result keeps the label optimization-biased.
  replicas   winner and reference are each trained confirm.replicas times on the searched events. vary "split" (default)
             changes which groups form the validation part, "groups" resamples the groups, "seed" changes the seed of the
             trainer only and is refused when it gives the same model twice (a BDT without subsampling).
  verdict    from compare_model_runs.py with per-event scores: better-than-reference, worse-than-reference,
             no-better-than-reference (the interval includes zero and excludes a gain of confirm.smallest_effect) or
             inconclusive (it includes both, or fewer than 10 effective unused groups; status incomplete, exit 3).
             detectable_effect is the true gain that is seen with 80% probability at this level; it decides nothing. For
             outer folds the scores become ranks inside their fold, and the interval is widened by sqrt(1 + K/(K-1)).
  sequence   every confirmation with other events or another winner (after run --retry-failed) is registered in
             confirmations/ before it starts and keeps its number and verdict; confirm and collect list them all. From
             the second on, the label repeated-confirmation is set and number k uses the level 1 - (1 - confirm.level)/k.
             Scores without a record give a warning and count. A search in another folder is not known here.
  new table  --confirm-data is refused when a group or id is one of the searched table (compared by value: 007 is 7), or
             when rows with the features and label of searched ones clearly outnumber the values that repeat inside the
             tables (probability below 0.001; with continuous features ten copies from ten groups reach it, or about 100 from
             one group). A table with several equal rows per event, or with one row for each channel of a run, is in practice
             not checked by content: use an id or the original group names. Fewer are reported: identical_rows and not_checked. Case is ignored in names unless
             two names of one table differ only in case; not_checked says so.

Input of plan, --config JSON (paths are relative to its folder):
  {"trainer": "train_bdt"|"train_classifier"|"none", "events": TABLE, "features": [...], "label": COL, "group": COL or [COLS],
   "folds": K, "method": "grid"|"random"|"halving", "objective": "auc"|"asimov"|"rmse"|"command",
   "ranges": {NAME: [values] or {"kind": "linear"|"log"|"integer", "low": a, "high": b}}
   optional: "weight" (signed; default 1), "id", "signal_label" (1), "tree" (ROOT), "trials" (random points), "seed" (0),
   "fixed": {NAME: value} (all trials and the reference), "trainer_options" (other keys of the BDT configuration, there with
   the required "negative_weights", or options of the network trainer; "validation_fraction", default 0.2, for both),
   "task" ("classification", or "regression", which objective rmse needs), "halving": {"min_budget": a, "max_budget": b,
   "factor": 3, "candidates": "random"|"grid"}, "nested" (false), "outer_folds" (5), "split_manifest" (needs "id"),
   "reference": {NAME: value} (default: the trainer's own defaults), "trial_timeout_s", "asimov_scale" (1),
   "asimov_min_background_neff", "command" and "direction" ("minimize"|"maximize"),
   "confirm": {"replicas": 5, "vary": "split", "level": 0.95, "smallest_effect": x (0.01 in AUC, 2% of the RMSE)}}
  Names in ranges, fixed and reference are those of the trainer: max_depth, learning_rate, ... of train_bdt.py; the options of
  train_classifier.py without dashes (lr, hidden_dim, ...). Two classes, or one numeric target. signal_label is compared as in
  train_bdt.py; an empty label is refused.
  command runs without a shell, in the folder of the configuration, with {scores} (CSV id, fold, label, weight, score),
  {run_dir}, {params} (JSON file), {seed} and {budget} filled in. With trainer "none" it trains by itself: no table, no
  folds, no confirm, and only {params}, {seed} and {budget}.
Output: search.json, samples/, rounds/, trials/ (one record per trial, failed ones too), confirmations/ and confirmation-*/ in --out-dir; one
JSON object on stdout with "status" and "status_label" (--status, default unvalidated).
Stopping: SIGTERM, SIGINT (Ctrl-C) and SIGHUP end the running trainings too, exit 3, and leave no record of them; after
SIGKILL they run on.
Resume: run and confirm skip what is recorded, so a stopped call is simply repeated. A failed or timed-out trial stays
recorded; run --retry-failed trains it again.
Batch: plan prints the command for batch_campaign.py plan; the folder must be visible from the nodes. One campaign for each
round: collect --campaign DIR, then plan --round R for the next. In collect a success replaces a recorded failure.
Limits: a small budget favours points that learn fast (a small learning rate can lose in an early round). confirm runs
here with --jobs trainings at a time; it is not split into chunks. With 300,000 searched and 300,000 unused events,
10 features, 2 replicas and one core it took 3 to 4 minutes and 1.1 GB; a million events are not measured. A training
has one thread (n_threads of the BDT) unless OMP_NUM_THREADS and MKL_NUM_THREADS are set; PyTorch built with MKL follows the
second. A batch job does not inherit them, and a network trained with another number of threads is not identical: unset
both before a local run that is compared with chunks. The trial record of a network holds both; run and collect warn when
they differ between successful trials, confirm does not check them. A resampled table repeats a group as a weight.
Exit codes: 0 ok; 1 failed (no trial of a search succeeded); 2 bad input; 3 incomplete (trials without a record, no unused
events, a failed training in confirm, an inconclusive verdict) or a missing dependency.
Run: python3 <plugin root>/skills/hep-ml/scripts/search_hyperparameters.py plan --config search.json --out-dir search_run
     python3 <plugin root>/skills/hep-ml/scripts/search_hyperparameters.py run --manifest search_run/search.json --jobs 4
     python3 <plugin root>/skills/hep-ml/scripts/search_hyperparameters.py collect --manifest search_run/search.json
     python3 <plugin root>/skills/hep-ml/scripts/search_hyperparameters.py confirm --manifest search_run/search.json --jobs 4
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
import bisect
import contextlib
import csv
import hashlib
import itertools
import json
import math
import os
import re
import shlex
import signal
import string
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[2]
for _folder in (HERE, HERE.parent / "assets", PLUGIN):
    sys.path.insert(0, str(_folder))
import apply_bdt  # noqa: E402
import bdt_weights  # noqa: E402
import compare_model_runs  # noqa: E402
import fold_rules  # noqa: E402
import table_reader  # noqa: E402
from check_split_integrity import RESERVED_KEYS  # noqa: E402
from core.partition.engine import make_manifest  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402

TRAIN_BDT, TRAIN_NETWORK = HERE / "train_bdt.py", HERE.parent / "assets" / "train_classifier.py"
COMPARE, SPLIT_CHECK = HERE / "compare_model_runs.py", HERE / "check_split_integrity.py"
CAMPAIGN = "<plugin root>/adapters/batch-schedulers/batch_campaign.py"  # printed for the user, never loaded or started
PLAN_FORMAT, ROUND_FORMAT, TRIAL_FORMAT = "hep-ml-search-plan/1", "hep-ml-search-round/1", "hep-ml-search-trial/1"
CONFIRMATION_FORMAT, REPEATED = "hep-ml-search-confirmation/1", "repeated-confirmation"
OTHER_MODEL_ATTEMPTS = 5
BIASED = "optimization-biased"
REPEATED_BY_GROUPS = 0.25  # [Proposal] see identical_rows; independent tables of one law have about half as many or more
COPIES_BY_CHANCE = 1e-3  # [Proposal] a table is refused when chance gives so many identical rows less often; 10 copies from 10 groups reach it
MIN_EFFECTIVE_GROUPS = 10.0  # [Proposal] below this the bootstrap over the unused groups says too little
PERFORMANCE_RESAMPLES = 500
TABLE_KEYS = ("events", "features", "label", "group", "folds")
REQUIRED = ("trainer", "ranges", "method", "objective")
DEFAULTS = {"tree": None, "weight": None, "id": None, "signal_label": 1, "trainer_options": {}, "fixed": {}, "trials": None,
            "halving": None, "command": None, "direction": None, "seed": 0, "nested": False, "outer_folds": None,
            "split_manifest": None, "reference": None, "trial_timeout_s": None, "asimov_scale": 1.0,
            "asimov_min_background_neff": None, "task": None, "confirm": {}}
HALVING_DEFAULTS = {"factor": 3, "candidates": "random"}
CONFIRM_DEFAULTS = {"replicas": 5, "vary": "split", "level": 0.95, "smallest_effect": None}
BUDGET_PARAMETER = {"train_bdt": "n_estimators", "train_classifier": "epochs", "none": "budget"}
DIRECTIONS = {"auc": "maximize", "asimov": "maximize", "rmse": "minimize"}
FIELDS = {"scores", "run_dir", "params", "seed", "budget"}
# what this script sets itself in the call of a trainer
BDT_RESERVED = {"features", "label", "signal_label", "weight", "event_number", "id", "folds", "hyperparameters", "objective",
                "task", "seed", "tree", "fold_manifest", "fold_group_columns"}
NETWORK_RESERVED = {"config", "data", "tree", "split_manifest", "id_col", "label_col", "weight_col", "features", "label_names",
                    "output_dir", "seed", "status", "task", "resume", "grouping_key"}
ID, LABEL, WEIGHT, KEY = "hpsearch_id", "hpsearch_label", "hpsearch_weight", "hpsearch_key"


class InputError(ValueError):
    """Bad input: exit 2."""


class Stop(Exception):
    """A run that ends without its result: another status than ok or rejected."""

    def __init__(self, status, **fields):
        super().__init__(fields.get("reason") or fields.get("error"))
        self.status, self.fields = status, fields


class Interrupted(BaseException):
    """SIGTERM, SIGINT or SIGHUP. No Exception, so that nothing records a stopped training as a failed one."""


class TrialError(Exception):
    """A training or objective that gave no number; it becomes the record of a failed trial."""

    def __init__(self, reason, status="failed"):
        super().__init__(reason)
        self.status = status


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input."""

    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def numpy():
    try:
        import numpy as np
    except ImportError as exc:
        raise Stop("missing-dependency", error=f"numpy is not installed ({exc})", install="pip install 'numpy>=2.4,<3'") from exc
    return np


# ---------------------------------------------------------------- files

def read_json(path, what: str):
    """Strict JSON: no NaN, no repeated key."""
    def refuse(text):
        raise ValueError(f"{text} is not allowed")

    def once(pairs):
        keys = [k for k, _ in pairs]
        if len(set(keys)) != len(keys):
            raise ValueError(f"repeated key {next(k for k in keys if keys.count(k) > 1)!r}")
        return dict(pairs)
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=refuse, object_pairs_hook=once)
    except (OSError, ValueError, RecursionError) as exc:
        raise InputError(f"cannot read the {what} {path}: {exc}") from exc


def write_whole(path: Path, content) -> None:
    """Write a file under another name first, then rename it: a reader sees all of it or nothing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".part-", suffix=path.suffix)
    os.close(handle)
    try:
        if callable(content):
            content(name)
        else:
            Path(name).write_text(json.dumps(content, indent=1, allow_nan=False), encoding="utf-8")
        os.replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def file_hash(path) -> str:
    try:
        with open(path, "rb") as handle:
            return "sha256:" + hashlib.file_digest(handle, "sha256").hexdigest()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc


def object_hash(value) -> str:
    return "sha256:" + hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------- configuration

def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e300


def whole(cfg: dict, name: str, least: int, where="") -> None:
    value = cfg[name]
    if isinstance(value, bool) or not isinstance(value, int) or value < least:
        raise InputError(f"{where}{name} must be an integer of at least {least}, not {value!r}")


def filled(given, defaults: dict, where: str) -> tuple[dict, list[str]]:
    """The object with its defaults, and the names of the defaults taken. An unknown key is refused."""
    if not isinstance(given, dict):
        raise InputError(f"{where} must be a JSON object")
    unknown = sorted(set(given) - set(defaults))
    if unknown:
        raise InputError(f"{where} has unknown keys {unknown} (known: {sorted(defaults)})")
    return {**defaults, **given}, sorted(k for k in defaults if k not in given)


def check_range(name: str, spec) -> dict:
    """One searched parameter as {"kind", ...}; a list is a choice."""
    spec = {"kind": "choice", "values": spec} if isinstance(spec, list) else spec
    kind = spec.get("kind") if isinstance(spec, dict) else None
    if kind == "choice":
        values = spec.get("values")
        if set(spec) != {"kind", "values"} or not isinstance(values, list) or not values:
            raise InputError(f"range {name}: a choice needs a non-empty list of values")
        texts = [json.dumps(v) for v in values]
        if any(isinstance(v, (list, dict)) for v in values) or len(set(texts)) != len(texts):
            raise InputError(f"range {name}: the values must be different numbers, texts, true, false or null")
        return spec
    if kind not in ("linear", "log", "integer") or set(spec) != {"kind", "low", "high"}:
        raise InputError(f'range {name}: give a list of values, or {{"kind": "linear", "log" or "integer", "low": ..., "high": ...}}')
    low, high = spec["low"], spec["high"]
    if not (is_number(low) and is_number(high) and low < high):
        raise InputError(f"range {name}: low and high must be numbers with low < high")
    if kind == "integer" and not (isinstance(low, int) and isinstance(high, int) and max(abs(low), abs(high)) < 2 ** 53):
        raise InputError(f"range {name}: low and high of an integer range must be integers")
    if kind == "log" and low <= 0:
        raise InputError(f"range {name}: a log range needs low > 0")
    return spec


def command_arguments(template: str, values: dict) -> list[str]:
    """The arguments of a user command with its {fields} filled in; no shell is involved."""
    if not isinstance(template, str) or not template.strip():
        raise InputError("command must be a non-empty text")
    try:
        arguments = shlex.split(template)
        for argument in arguments:
            for _, field, spec, conversion in string.Formatter().parse(argument):
                if field is not None and (field not in values or spec or conversion):
                    raise ValueError(f"only the fields {sorted(values)} are known; write literal braces as {{{{ and }}}}")
        return [argument.format(**values) for argument in arguments]
    except ValueError as exc:
        raise InputError(f"command: {exc}") from exc


def check_parameters(name: str, given, trainer: str) -> None:
    if not isinstance(given, dict) or any(isinstance(v, (list, dict)) for v in given.values()):
        raise InputError(f"{name} must map parameter names to single values")
    reserved = {"train_bdt": BDT_RESERVED, "train_classifier": NETWORK_RESERVED, "none": set()}[trainer]
    if taken := sorted(reserved & {k.replace("-", "_") for k in given}):
        raise InputError(f"{name}: {taken} are set by the search itself")
    if bad := sorted(k for k in given if not k.isidentifier()):
        raise InputError(f"{name}: {bad} are no parameter names (letters, digits and _)")
    if trainer == "train_classifier":
        check_full_names(name, given)


def check_full_names(name: str, given) -> None:
    """The network trainer accepts the beginning of an option: "see" would set --seed, under another name in the records."""
    options = {o.replace("-", "_") for o in re.findall(r'add_argument\(\s*"--([a-z0-9-]+)"', TRAIN_NETWORK.read_text(encoding="utf-8"))}
    for key in sorted({k.replace("-", "_") for k in given} - options):
        if meant := sorted(o for o in options | NETWORK_RESERVED if o.startswith(key)):
            raise InputError(f"{name}: {key!r} is no option of train_classifier.py but the beginning of {meant}; write the full name")


def load_config(path) -> tuple[dict, list[str]]:
    given = read_json(path, "configuration")
    if not isinstance(given, dict):
        raise InputError("the configuration must be a JSON object")
    trainer = given.get("trainer")
    if trainer not in BUDGET_PARAMETER:
        raise InputError(f"trainer must be one of {sorted(BUDGET_PARAMETER)}")
    needed = REQUIRED + (TABLE_KEYS if trainer != "none" else ())
    if missing := [k for k in needed if k not in given]:
        raise InputError(f"the configuration lacks {missing} (no defaults for these)")
    table_only = {"tree", "weight", "id", "signal_label", "trainer_options", "nested", "outer_folds", "split_manifest", "confirm",
                  "asimov_scale", "asimov_min_background_neff", "task"}
    if trainer == "none" and (extra := sorted((table_only | set(TABLE_KEYS)) & set(given))):
        raise InputError(f"trainer none runs only your command and reads no table; {extra} do not apply")
    cfg, defaults = filled(given, {**dict.fromkeys(needed), **DEFAULTS}, "the configuration")
    cfg = json.loads(json.dumps(cfg))
    whole(cfg, "seed", 0)
    if cfg["seed"] >= 2 ** 31 - 10 ** 6:
        raise InputError("seed must be below 2146483648")  # replica r is trained with seed + r
    if cfg["trial_timeout_s"] is not None and not (is_number(cfg["trial_timeout_s"]) and cfg["trial_timeout_s"] > 0):
        raise InputError("trial_timeout_s must be a positive number")
    if not isinstance(cfg["nested"], bool):
        raise InputError("nested must be true or false")
    for name in ("ranges", "trainer_options", "fixed"):
        if not isinstance(cfg[name], dict):
            raise InputError(f"{name} must be a JSON object")
    if not cfg["ranges"]:
        raise InputError("ranges is empty: nothing to search")
    cfg["ranges"] = {name: check_range(name, cfg["ranges"][name]) for name in sorted(cfg["ranges"])}
    for name in ("ranges", "fixed", "reference"):
        if cfg[name] is not None:
            check_parameters(name, {k: 0 for k in cfg[name]} if name == "ranges" else cfg[name], trainer)
    if both := sorted(set(cfg["ranges"]) & set(cfg["fixed"])):
        raise InputError(f"{both} are in ranges and in fixed")
    if both := sorted(set(cfg["trainer_options"]) & (set(cfg["ranges"]) | set(cfg["fixed"]))):
        raise InputError(f"{both} are in trainer_options and also searched or fixed")
    check_method(cfg, defaults)
    check_objective(cfg)
    if trainer != "none":
        check_table_keys(cfg, defaults)
    return cfg, sorted(defaults)


def check_method(cfg: dict, defaults: list[str]) -> None:
    method = cfg["method"]
    if method not in ("grid", "random", "halving"):
        raise InputError("method must be grid, random or halving")
    if (cfg["halving"] is not None) != (method == "halving"):
        raise InputError("give the object halving with method halving, and only then")
    candidates = method
    if method == "halving":
        budget = BUDGET_PARAMETER[cfg["trainer"]]
        cfg["halving"], taken = filled(cfg["halving"], {**HALVING_DEFAULTS, "min_budget": None, "max_budget": None}, "halving")
        defaults += [f"halving.{k}" for k in taken]
        for name, least in (("factor", 2), ("min_budget", 1), ("max_budget", 1)):
            whole(cfg["halving"], name, least, "halving.")
        if cfg["halving"]["min_budget"] * cfg["halving"]["factor"] > cfg["halving"]["max_budget"]:
            raise InputError("halving needs max_budget of at least factor * min_budget (two rounds)")
        if budget in {**cfg["ranges"], **cfg["fixed"], **cfg["trainer_options"]}:
            raise InputError(f"{budget} is the budget of the halving; take it out of ranges, fixed and trainer_options")
        candidates = cfg["halving"]["candidates"]
        if candidates not in ("grid", "random"):
            raise InputError("halving.candidates must be grid or random")
    if candidates == "random":
        if cfg["trials"] is None:
            raise InputError("a random search needs trials, the number of points to draw")
        whole(cfg, "trials", 1)
    else:
        if cfg["trials"] is not None:
            raise InputError("a grid has as many trials as points; leave out trials")
        if open_ranges := [n for n, r in cfg["ranges"].items() if r["kind"] != "choice"]:
            raise InputError(f"a grid needs a list of values for {open_ranges}")


def check_objective(cfg: dict) -> None:
    objective, trainer = cfg["objective"], cfg["trainer"]
    if objective not in (*DIRECTIONS, "command"):
        raise InputError("objective must be auc, asimov, rmse or command")
    if (cfg["command"] is not None) != (objective == "command"):
        raise InputError("give command with objective command, and only then")
    if objective == "command":
        if cfg["direction"] not in ("minimize", "maximize"):
            raise InputError("objective command needs direction: minimize or maximize")
        command_arguments(cfg["command"], dict.fromkeys(FIELDS - ({"scores", "run_dir"} if trainer == "none" else set()), ""))
    elif trainer == "none":
        raise InputError("trainer none needs objective command")
    elif cfg["direction"] not in (None, DIRECTIONS[objective]):
        raise InputError(f"the direction of {objective} is {DIRECTIONS[objective]}")
    cfg["direction"] = cfg["direction"] or DIRECTIONS[objective]
    task = "regression" if objective == "rmse" else cfg["task"] or "classification"
    if cfg["task"] not in (None, task) or task not in ("classification", "regression") or (task == "regression" and objective in ("auc", "asimov")):
        raise InputError("task must be classification (auc, asimov, command) or regression (rmse, command)")
    cfg["task"] = task
    if not (is_number(cfg["asimov_scale"]) and cfg["asimov_scale"] > 0):
        raise InputError("asimov_scale must be a positive number")
    floor = cfg["asimov_min_background_neff"]
    if floor is not None and not (is_number(floor) and floor > 0 and objective == "asimov"):
        raise InputError("asimov_min_background_neff must be a positive number and applies to objective asimov only")


def check_table_keys(cfg: dict, defaults: list[str]) -> None:
    for name in ("features", "group"):
        cfg[name] = [cfg[name]] if name == "group" and isinstance(cfg[name], str) else cfg[name]
        if not (isinstance(cfg[name], list) and cfg[name] and all(isinstance(c, str) and c for c in cfg[name])
                and len(set(cfg[name])) == len(cfg[name])):
            raise InputError(f"{name} must be a non-empty list of different column names")
    for name in ("events", "label", "weight", "id", "tree", "split_manifest"):
        if cfg[name] is not None and not (isinstance(cfg[name], str) and cfg[name]):
            raise InputError(f"{name} must be a text")
    if used := sorted({cfg["label"], cfg["weight"], cfg["id"], *cfg["group"]} & set(cfg["features"])):
        raise InputError(f"{used} cannot be a feature and a label, weight, id or group")
    if taken := sorted({ID, LABEL, WEIGHT, KEY} & set(cfg["features"])):
        raise InputError(f"the feature names {taken} are used by the search itself; rename them")
    if isinstance(cfg["signal_label"], (list, dict, bool)) or cfg["signal_label"] is None:
        raise InputError("signal_label must be a number or a text")
    whole(cfg, "folds", 2)
    options, trainer = cfg["trainer_options"], cfg["trainer"]
    if taken := sorted((BDT_RESERVED if trainer == "train_bdt" else NETWORK_RESERVED) & {k.replace("-", "_") for k in options}):
        raise InputError(f"trainer_options: {taken} are set by the search itself")
    if trainer == "train_classifier":
        check_full_names("trainer_options", options)
    if trainer == "train_bdt":
        if options.get("negative_weights") not in bdt_weights.POLICIES:
            raise InputError(f"trainer_options needs negative_weights: {bdt_weights.policy_names()} (no default)")
        if "backend" not in options:
            options["backend"] = "xgboost"
            defaults.append("trainer_options.backend")
    fraction = options.get("validation_fraction", 0.2)
    if not (is_number(fraction) and 0 < fraction < 1):
        raise InputError("validation_fraction must be in (0, 1)")
    if cfg["split_manifest"] is not None and (cfg["id"] is None or cfg["outer_folds"] is not None):
        raise InputError("split_manifest needs id, the column of its event ids, and no outer_folds")
    if cfg["outer_folds"] is not None and not cfg["nested"]:
        raise InputError("outer_folds applies to nested: true")
    if cfg["nested"] and cfg["split_manifest"] is None:
        if cfg["outer_folds"] is None:
            cfg["outer_folds"] = 5
            defaults.append("outer_folds")
        whole(cfg, "outer_folds", 2)
    cfg["confirm"], taken = filled(cfg["confirm"], CONFIRM_DEFAULTS, "confirm")
    defaults += [f"confirm.{k}" for k in taken]
    confirm = cfg["confirm"]
    whole(confirm, "replicas", 2, "confirm.")
    if confirm["vary"] not in ("split", "groups", "seed"):
        raise InputError("confirm.vary must be split, groups or seed")
    if not (is_number(confirm["level"]) and 0.5 <= confirm["level"] <= 0.999):
        raise InputError("confirm.level must be between 0.5 and 0.999")
    if confirm["smallest_effect"] is not None and not (is_number(confirm["smallest_effect"]) and confirm["smallest_effect"] > 0):
        raise InputError("confirm.smallest_effect must be a positive number")


# ---------------------------------------------------------------- events, groups and folds

def regression(cfg: dict) -> bool:
    return cfg["task"] == "regression"


def read_events(cfg: dict, path: Path, warnings: list | None = None) -> dict:
    """The columns of the search: id, group (text), x, y (0 or 1, or the target), w. With an id column the rows are
    sorted by it, so their order in the file has no influence. A warning about the labels is added to the list warnings."""
    np = numpy()
    stored = [c for c in (*cfg["group"], cfg["id"], None if regression(cfg) else cfg["label"]) if c]
    columns = [*cfg["features"], cfg["label"], *([cfg["weight"]] if cfg["weight"] else []), *stored]
    try:
        table = table_reader.read_table(path, columns, as_stored=stored, tree=cfg["tree"])
    except table_reader.MissingDependency as exc:
        raise Stop("missing-dependency", error=str(exc), install=exc.install) from exc
    except table_reader.TableError as exc:
        raise InputError(str(exc)) from exc
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    rows = len(table[cfg["label"]])
    if not rows:
        raise InputError(f"{path} has no rows")
    if wide := [c for c, a in table.items() if a.ndim != 1]:
        raise InputError(f"{path}: the columns {wide} have more than one value per row")
    parts = []
    for name in cfg["group"]:
        exact = {4: 2.0 ** 24, 8: 2.0 ** 53}.get(table[name].dtype.itemsize, 2.0 ** 11) if table[name].dtype.kind == "f" else math.inf
        if table[name].dtype.kind == "f" and (np.abs(table[name]) >= exact).any():
            raise InputError(f"{path}: group column {name!r} holds numbers beyond the {table[name].dtype} integers: neighbouring "
                             "groups are no longer told apart; store it as integer or text")
        texts = [str(v).strip() for v in table[name].tolist()]
        if any(t == "" or t.lower() in ("nan", "none") for t in texts):
            raise InputError(f"{path}: group column {name!r} has an empty or nan value")
        parts.append(fold_rules.key_form(table[name].tolist())[1])
    group = np.array([fold_rules.event_key(p) for p in zip(*parts)])
    if cfg["id"]:
        ids = np.array([str(v).strip() for v in table[cfg["id"]].tolist()])
        if len(set(ids.tolist())) != rows or (ids == "").any():
            raise InputError(f"{path}: the ids of column {cfg['id']!r} must be unique and not empty")
    else:
        ids = np.array([str(i) for i in range(rows)])
    x = np.column_stack([table[f] for f in cfg["features"]])
    sentinels = cfg["trainer_options"].get("missing_values", {}) if cfg["trainer"] == "train_bdt" else {}
    if not isinstance(sentinels, dict) or not all(is_number(v) for v in sentinels.values()):
        raise InputError("trainer_options.missing_values must map features to numbers")
    for j, name in enumerate(cfg["features"]):
        if name in sentinels:  # a single-precision table holds float32(sentinel); the trainer compares exactly
            x[x[:, j] == float(np.float32(sentinels[name])), j] = float(sentinels[name])
    w = table[cfg["weight"]].astype(float) if cfg["weight"] else np.ones(rows)
    if regression(cfg):
        y = table[cfg["label"]].astype(float)
    else:
        try:
            y = np.array(table_reader.signal_mask(table[cfg["label"]], cfg["signal_label"]), dtype=float)
        except table_reader.TableError as exc:
            raise InputError(f"{path}, column {cfg['label']!r}: {exc}") from exc
        if warnings is not None:
            found = (table_reader.signal_spellings(table[cfg["label"]], y), table_reader.signal_look_alikes(table[cfg["label"]], y, cfg["signal_label"]))
            warnings.extend(f"{path}: {text}" for text in found if text)
        if y.min() == y.max():
            raise InputError(f"{path}: {'every' if y[0] else 'no'} event has the signal_label {cfg['signal_label']!r} in the column "
                             f"{cfg['label']!r}; two classes are needed")
    if not np.isfinite(w).all() or not np.isfinite(y).all():
        raise InputError(f"{path}: a weight or target is not finite")
    if cfg["trainer"] == "train_bdt" and cfg["trainer_options"]["negative_weights"] == "reject" and (w < 0).any():
        raise InputError(f"{path}: {int((w < 0).sum())} negative weights under negative_weights reject; every trial would "
                         "stop. Choose resample, abs-train-signed-eval or drop")
    order = np.argsort(ids, kind="stable") if cfg["id"] else np.arange(rows)
    return {"id": ids[order], "group": group[order], "x": x[order], "y": y[order], "w": w[order]}


def subset(events: dict, rows) -> dict:
    return {name: values[rows] for name, values in events.items()}


def folds_of(groups, salt: str, folds: int):
    """Fold of every row from the salted hash of its group (I9)."""
    np = numpy()
    names, index = np.unique(groups, return_inverse=True)
    return np.array([fold_rules.group_fold(str(g), salt, folds) for g in names])[index]


def effective_groups(groups, y, w, classes: bool) -> float:
    """(sum W_g)^2 / sum W_g^2 with the signed weight W_g of a group; for a classifier that of the poorer class."""
    np = numpy()
    index = np.unique(groups, return_inverse=True)[1]
    found = []
    for rows in ([y == 0, y == 1] if classes else [np.ones(len(y), bool)]):
        total = np.bincount(index[rows], weights=w[rows], minlength=1)
        found.append(float(total.sum() ** 2 / (total ** 2).sum()) if total.sum() > 0 else 0.0)
    return min(found)


def split_problems(done: subprocess.CompletedProcess) -> str:
    """What check_split_integrity.py found, in words: the part, group or id concerned."""
    try:
        report = json.loads(done.stdout)
    except ValueError:
        report = {}
    found = [str(report["error"])] if report.get("error") else []
    if empty := report.get("empty_splits"):
        found.append(f"no event in the split {', '.join(empty)}: leave out a split that is not used")
    coverage = report.get("group_coverage") or {}
    if missing := coverage.get("missing_ids"):
        found.append(f"{coverage['total'] - coverage['covered']} of {coverage['total']} events have no group, first {missing[0]!r}: "
                     'add "groups": {id: group} for every event')
    if groups := report.get("group_leakage"):
        first = min(groups)
        found.append(f"{len(groups)} groups are in more than one split, first {first!r} in {' and '.join(groups[first])}")
    if shared := report.get("overlaps_between_splits"):
        first = min(shared)
        found.append(f"events are in more than one split, first {shared[first][0]!r} in {first.replace('|', ' and ')}")
    if repeated := report.get("duplicates_within_split"):
        first = min(repeated)
        found.append(f"{sum(map(len, repeated.values()))} ids are listed more than once in one split, first {repeated[first][0]!r} in {first}")
    return "; ".join(found) or f"{', '.join(report.get('failure_kind') or ['no reason given'])}; run it on this file for the whole report"


def manifest_parts(cfg: dict, path: Path, events: dict):
    """The part of every event in a split manifest (I4), after check_split_integrity.py accepted it."""
    np = numpy()
    manifest = read_json(path, "split manifest")
    check = subprocess.run([sys.executable, "-B", str(SPLIT_CHECK), str(path), "--strict", "--json"], capture_output=True, text=True)
    if check.returncode:
        raise InputError(f"{path} did not pass check_split_integrity.py --strict: {split_problems(check)}")
    part = {}
    for name in (k for k in manifest if k not in RESERVED_KEYS):
        for identifier in manifest[name]:
            part[str(identifier).strip()] = name
    ids = events["id"].tolist()
    if lost := [i for i in ids if i not in part]:
        raise InputError(f"{path}: {len(lost)} events of the table are in no split, first {lost[0]!r}")
    if len(part) != len(ids):
        raise InputError(f"{path} names {len(part) - len(ids)} events that are not in the table")
    parts = np.array([part[i] for i in ids])
    pairs = {(g, p) for g, p in zip(events["group"].tolist(), parts.tolist())}
    if len(pairs) != len(set(events["group"].tolist())):
        raise InputError(f"{path}: a group of the columns {cfg['group']} is in two splits")
    return parts


def held_out_parts(cfg: dict, base: Path, events: dict) -> dict:
    """{search name: (rows searched, rows kept unused)}. "all" gives the recommended point; outer<k> leaves out fold k."""
    np = numpy()
    everything = np.ones(len(events["y"]), bool)
    nothing = ~everything
    if cfg["split_manifest"] is None:
        outer = folds_of(events["group"], f"{cfg['seed']}:outer", cfg["outer_folds"]) if cfg["nested"] else None
        names = [str(k) for k in range(cfg["outer_folds"])] if cfg["nested"] else []
        return {"all": (everything, nothing), **{f"outer{k}": (outer != int(k), outer == int(k)) for k in names}}
    parts = manifest_parts(cfg, base / cfg["split_manifest"], events)
    names = sorted(set(parts.tolist()))
    if cfg["nested"]:
        if len(names) < 2 or not all(n.startswith("fold") and n[4:].isdigit() for n in names):
            raise InputError("nested: true needs a split manifest with folds (fold0, fold1, ...)")
        return {"all": (everything, nothing), **{f"outer{n[4:]}": (parts != n, parts == n) for n in names}}
    if "test" not in names:
        raise InputError("a split manifest needs a split named test (its events stay unused), or folds with nested: true")
    return {"all": (parts != "test", parts == "test")}


# ---------------------------------------------------------------- what the trainers read

def hash_order(names, salt: str):
    """The place of every group in the order of the salted hashes."""
    np = numpy()
    hashes = [fold_rules.group_hash(str(g), salt) for g in names]
    place = np.empty(len(names), dtype=np.int64)
    place[sorted(range(len(names)), key=lambda i: (hashes[i], str(names[i])))] = np.arange(len(names))
    return place


def write_training_input(cfg: dict, folder: Path, name: str, events: dict, fold, folds: int, scored: list[int], salt: str,
                         position=None) -> dict:
    """The table (and for a network the manifests) of one training call. Fold f of the table is scored by a model that
    was trained on the other folds. The salt decides which groups go into the validation part; for a BDT, position (one
    number per row, the same for a group) can be given instead."""
    np = numpy()
    names, index = np.unique(events["group"], return_inverse=True)
    if cfg["trainer"] == "train_bdt":  # its rule for an integer key: fold = key mod K; the validation part hashes the key
        if position is None:
            position = hash_order(names, salt)[index]
        arrays = {**{f: events["x"][:, j] for j, f in enumerate(cfg["features"])}, ID: events["id"], LABEL: events["y"],
                  WEIGHT: events["w"], KEY: position * folds + fold}

        def save(path):
            with open(path, "wb") as handle:
                np.savez(handle, **arrays)
        write_whole(folder / f"{name}.npz", save)
        return {"table": f"{name}.npz", "manifests": []}

    def save_text(path):
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow([ID, LABEL, WEIGHT, *cfg["features"]])
            for i in range(len(index)):
                label = repr(float(events["y"][i])) if regression(cfg) else int(events["y"][i])
                writer.writerow([events["id"][i], label, repr(float(events["w"][i])), *map(repr, events["x"][i].tolist())])
    write_whole(folder / f"{name}.csv", save_text)
    fraction = cfg["trainer_options"].get("validation_fraction", 0.2)
    manifests = []
    for k in scored:
        validation = np.array([fold_rules.group_fraction(str(g), f"{salt}:validation:{k}") < fraction for g in names])[index]
        split = {"train": (fold != k) & ~validation, "val": (fold != k) & validation, "test": fold == k}
        manifest = {part: events["id"][rows].tolist() for part, rows in split.items()}
        manifest["groups"] = dict(zip(events["id"].tolist(), events["group"].tolist()))
        manifests.append(f"{name}-fold{k}.json")
        write_whole(folder / manifests[-1], manifest)
    return {"table": f"{name}.csv", "manifests": manifests}


STARTED: set = set()  # the running programs that this process started
STOPPED: list = []  # name of the signal that ended this call


def end_program(program) -> None:
    """End a program that this process started, together with the programs of its own session."""
    if program.poll() is None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(program.pid, signal.SIGKILL)


def interrupt(number, frame):
    if STOPPED:
        return
    STOPPED.append(signal.Signals(number).name)
    for program in list(STARTED):
        end_program(program)
    raise Interrupted(STOPPED[0])


@contextlib.contextmanager
def ended_by_signals():
    """SIGTERM, SIGINT and SIGHUP end the trainings of this process too. Handlers exist in the main thread only."""
    STOPPED.clear()
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    before = {s: signal.signal(s, interrupt) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    try:
        yield
    finally:
        for number, former in before.items():
            signal.signal(number, former)


def thread_limits(threads=1) -> dict:
    return {name: os.environ.get(name, str(threads)) for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}


def call(arguments: list, timeout, cwd=None, threads=1) -> subprocess.CompletedProcess:
    """Run a program. After the timeout it is ended together with the programs it started. The number of threads is fixed
    and does not follow the machine, so that --jobs trainings share it and a sum comes out the same everywhere."""
    limits = thread_limits(threads)
    if STOPPED:
        raise Interrupted(STOPPED[0])
    try:
        trainer_run = subprocess.Popen([str(a) for a in arguments], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                       text=True, errors="replace", cwd=cwd, start_new_session=True, env={**os.environ, **limits})
    except OSError as exc:
        raise TrialError(f"cannot start {arguments[0]}: {exc}") from exc
    STARTED.add(trainer_run)
    try:
        if STOPPED:  # the signal came between the start and the line above
            raise Interrupted(STOPPED[0])
        out, err = trainer_run.communicate(timeout=timeout)
    except BaseException as exc:
        end_program(trainer_run)
        trainer_run.communicate()
        if isinstance(exc, subprocess.TimeoutExpired):
            raise TrialError(f"stopped after trial_timeout_s = {timeout:g}", "timed-out") from None
        raise
    finally:
        STARTED.discard(trainer_run)
    if STOPPED:
        raise Interrupted(STOPPED[0])
    return subprocess.CompletedProcess(arguments, trainer_run.returncode, out, err)


def call_trainer(arguments: list, timeout, work: Path, threads=1) -> None:
    """Run a trainer. A missing package stops the search, because it is no property of the trial."""
    done = call([sys.executable, "-B", *arguments], timeout, threads=threads)
    if done.returncode == 0:
        return
    try:
        report = json.loads(done.stdout)
        reason = str(report.get("error") or report.get("reason") or report.get("status"))
    except (ValueError, AttributeError):
        report, reason = {}, " ".join((done.stderr.strip().splitlines() or ["no message"])[-1].split())
    if report.get("status") == "missing-dependency" or (done.returncode == 3 and not report):
        raise Stop("missing-dependency", error=reason, **({"install": report["install"]} if report.get("install") else {}))
    if done.returncode < 0:
        reason = f"ended by signal {-done.returncode} (memory limit?)"
    raise TrialError(reason.replace(str(work), "<run>")[:600])


def read_scores(path: Path, fold=None) -> dict:
    np = numpy()
    try:
        cells = table_reader.read_cells(path)
        score = next(cells[c] for c in ("score", "prediction") if c in cells)
        table = {"id": np.array(cells["id"], dtype=str), "y": np.array(cells["label"], dtype=float),
                 "w": np.array(cells["weight"], dtype=float), "s": np.array(score, dtype=float)}
        table["fold"] = np.array(cells["fold"], dtype=int) if fold is None else np.full(len(score), fold)
    except (OSError, KeyError, ValueError, StopIteration) as exc:
        raise TrialError(f"the trainer wrote no usable {path.name}: {type(exc).__name__} {exc}") from exc
    if not np.isfinite(table["s"]).all():
        raise TrialError("the model gave a score that is not finite")
    return table


def train(cfg: dict, folder: Path, inputs: dict, folds: int, params: dict, seed: int, work: Path) -> tuple[dict, list[str]]:
    """Scores of the held-out folds of one configuration, and the hash of each model behind them."""
    np = numpy()
    options, timeout = dict(cfg["trainer_options"]), cfg["trial_timeout_s"]
    if cfg["trainer"] == "train_bdt":
        policy = options.pop("negative_weights")
        config = {**options, "features": cfg["features"], "label": LABEL, "signal_label": 1, "weight": WEIGHT, "id": ID,
                  "event_number": KEY, "folds": folds, "seed": seed, "task": "regression" if regression(cfg) else "classification",
                  "objective": "rmse" if regression(cfg) else "auc",
                  "hyperparameters": {k: [v] for k, v in params.items()} or {"n_estimators": [100]}}  # the default of train_bdt.py
        (work / "config.json").write_text(json.dumps(config), encoding="utf-8")
        call_trainer([TRAIN_BDT, "--data", folder / inputs["table"], "--config", work / "config.json", "--negative-weights", policy,
                      "--out-dir", work / "run"], timeout, work, options.get("n_threads", 1))
        models = sorted((work / "run").glob("model_fold*"), key=lambda p: int(p.stem[len("model_fold"):]))
        summary = read_json(work / "run" / "run_summary.json", "run summary")
        return read_scores(work / "run" / "scores.csv"), [file_hash(p) for p in models] or [summary["model_hash"]] * folds
    tables, hashes = [], []
    options.pop("validation_fraction", None)
    settings = []
    for name, value in {**options, **params}.items():
        if value is None or value is False:
            continue
        settings += [f"--{name.replace('_', '-')}"] + ([] if value is True else [str(v) for v in value] if isinstance(value, list) else [str(value)])
    started = time.monotonic()
    for manifest in inputs["manifests"]:
        fold = int(manifest.rsplit("-fold", 1)[1].split(".")[0])
        out = work / f"run{fold}"
        left = None if timeout is None else max(timeout - (time.monotonic() - started), 0.001)
        try:
            call_trainer([TRAIN_NETWORK, "--data", folder / inputs["table"], "--split-manifest", folder / manifest, "--id-col", ID,
                          "--label-col", LABEL, "--weight-col", WEIGHT, "--features", ",".join(cfg["features"]), "--seed", seed,
                          *(["--task", "regression"] if regression(cfg) else []), *settings, "--output-dir", out], left, work)
        except TrialError as exc:
            raise TrialError(f"stopped after trial_timeout_s = {timeout:g}", exc.status) if exc.status == "timed-out" else exc from None
        tables.append(read_scores(out / "test_scores.csv", fold))
        hashes.append(str(read_json(out / "run_summary.json", "run summary").get("model_hash")))
    return {k: np.concatenate([t[k] for t in tables]) for k in tables[0]}, hashes


# ---------------------------------------------------------------- objectives, all with signed weights

def metric_value(metric: str, y, s, w) -> float:
    """auc or rmse of compare_model_runs.py, so that the search and the confirmation share one definition."""
    np = numpy()
    if metric == "auc" and not ((y == 0).any() and (y == 1).any()):
        return math.nan
    return float(compare_model_runs.weighted_metric(metric, y, s, w[None, :])[0])


def asimov_significance(signal_sum, background_sum):
    """sqrt(2 ((s + b) ln(1 + s/b) - s)), zero where s or b is not positive."""
    np = numpy()
    signal_sum, background_sum = np.atleast_1d(np.asarray(signal_sum, float)), np.atleast_1d(np.asarray(background_sum, float))
    good = (signal_sum > 0) & (background_sum > 0)
    s, b = np.where(good, signal_sum, 1.0), np.where(good, background_sum, 1.0)
    return np.where(good, np.sqrt(np.maximum(2.0 * ((s + b) * np.log1p(s / b) - s), 0.0)), 0.0)


def best_asimov_cut(y, s, w, scale: float, least_neff=None) -> tuple[float, float | None]:
    """Largest significance of "score >= cut" over the distinct scores, and its cut (None: no cut has a positive one)."""
    np = numpy()
    order = np.lexsort((w, y, -s))  # weight and label order the ties: the sums do not depend on the order of the rows
    s, y, w = s[order], y[order], w[order]
    last = np.flatnonzero(np.append(s[1:] != s[:-1], True))
    background = np.where(y == 0, w, 0.0)
    b, b2 = np.cumsum(background)[last], np.cumsum(background ** 2)[last]
    z = asimov_significance(np.cumsum(np.where(y == 1, w, 0.0))[last] * scale, b * scale)
    if least_neff is not None:
        z[np.divide(b ** 2, b2, out=np.zeros(len(b)), where=b2 > 0) < least_neff] = 0.0
    best = int(np.argmax(z))
    return (float(z[best]), float(s[last[best]])) if z[best] > 0 else (0.0, None)


def objective_of(cfg: dict, base: Path, scores: dict, folds: int, params: dict, seed: int, budget, work: Path) -> tuple[float, list | None]:
    """The objective of a trial and, for auc and rmse, its value in every fold."""
    if cfg["objective"] == "command":
        return user_number(cfg, base, scores, params, seed, budget, work), None
    if cfg["objective"] == "asimov":
        return best_asimov_cut(scores["y"], scores["s"], scores["w"], cfg["asimov_scale"], cfg["asimov_min_background_neff"])[0], None
    per_fold = [metric_value(cfg["objective"], *(scores[c][scores["fold"] == k] for c in ("y", "s", "w"))) for k in range(folds)]
    if not all(map(math.isfinite, per_fold)):
        bad = [k for k, v in enumerate(per_fold) if not math.isfinite(v)]
        raise TrialError(f"{cfg['objective']} is not defined in fold {bad} (a class or its net weight is missing)")
    # the AUC of a fold compares scores of one model only; the pooled AUC would compare scores of different models
    value = math.fsum(per_fold) / folds if cfg["objective"] == "auc" else metric_value("rmse", scores["y"], scores["s"], scores["w"])
    return value, per_fold


def user_number(cfg: dict, base: Path, scores, params: dict, seed: int, budget, work: Path) -> float:
    (work / "params.json").write_text(json.dumps(params), encoding="utf-8")
    values = {"params": work / "params.json", "seed": seed, "budget": "" if budget is None else budget}
    if scores is not None:
        with open(work / "scores.csv", "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["id", "fold", "label", "weight", "score"])
            writer.writerows([i, int(k), y if regression(cfg) else int(y), repr(float(w)), repr(float(s))]
                             for i, k, y, w, s in zip(*(scores[c].tolist() for c in ("id", "fold", "y", "w", "s"))))
        values.update(scores=work / "scores.csv", run_dir=work)
    done = call(command_arguments(cfg["command"], values), cfg["trial_timeout_s"], base)
    if done.returncode:
        last = (done.stderr.strip().splitlines() or ["no message"])[-1]
        raise TrialError(f"the command ended with exit code {done.returncode}: {last}".replace(str(work), "<run>")[:600])
    try:
        return float(done.stdout.strip())
    except ValueError:
        raise TrialError(f"the command must print one number, not {done.stdout.strip()[:80]!r}") from None


# ---------------------------------------------------------------- plan

def candidates_of(cfg: dict) -> list[dict]:
    """The points of the search. Point i of a random search depends on the seed and on i only."""
    ranges = cfg["ranges"]
    kind = cfg["halving"]["candidates"] if cfg["method"] == "halving" else cfg["method"]
    if kind == "grid":
        size = math.prod(len(r["values"]) for r in ranges.values())
        if size > 1_000_000:
            raise InputError(f"the grid has {size} points; use a random search")
        return [dict(zip(ranges, point)) for point in itertools.product(*(r["values"] for r in ranges.values()))]
    np = numpy()
    points = []
    for i in range(cfg["trials"]):
        rng = np.random.default_rng([cfg["seed"], i])
        point = {}
        for name, r in ranges.items():
            u = float(rng.random())
            if r["kind"] == "choice":
                point[name] = r["values"][int(u * len(r["values"]))]
            elif r["kind"] == "integer":
                point[name] = min(r["low"] + int(u * (r["high"] - r["low"] + 1)), r["high"])
            elif r["kind"] == "log":
                point[name] = min(max(math.exp(math.log(r["low"]) + u * math.log(r["high"] / r["low"])), r["low"]), r["high"])
            else:
                point[name] = min(max(r["low"] + u * (r["high"] - r["low"]), r["low"]), r["high"])
        points.append(point)
    return points


def round_schedule(cfg: dict, points: int) -> list[dict]:
    """Per round the number of points of one search and the budget of each; budget None without halving."""
    if cfg["method"] != "halving":
        return [{"points": points, "budget": None}]
    halving = cfg["halving"]
    budgets = [halving["max_budget"]]
    while budgets[0] // halving["factor"] >= halving["min_budget"]:
        budgets.insert(0, budgets[0] // halving["factor"])
    return [{"points": max(1, points // halving["factor"] ** r), "budget": b} for r, b in enumerate(budgets)]


def with_budget(cfg: dict, params: dict, budget) -> dict:
    params = {**cfg["fixed"], **params}
    if budget is not None and cfg["trainer"] != "none":
        params[BUDGET_PARAMETER[cfg["trainer"]]] = budget
    return params


def check_sample(cfg: dict, name: str, events: dict, fold, folds: int) -> None:
    for k in range(folds):
        rows = fold == k
        if not rows.any() or (not regression(cfg) and len(set(events["y"][rows].tolist())) < 2):
            raise InputError(f"search {name}: fold {k} has no events of one class; whole groups are assigned "
                             f"({len(set(events['group'].tolist()))} here), so use fewer folds, a finer group or more events")


def plan(args) -> tuple[str, dict]:
    cfg, defaults = load_config(args.config)
    base, out = Path(args.config).resolve().parent, Path(args.out_dir).resolve()
    if args.chunk_size is not None and args.chunk_size < 1:
        raise InputError("--chunk-size must be at least 1")
    events_path = base / cfg["events"] if cfg["trainer"] != "none" else None
    identity = {"config": cfg, "events": file_hash(events_path) if events_path else None,
                "split_manifest": file_hash(base / cfg["split_manifest"]) if cfg["split_manifest"] else None}
    path = out / "search.json"
    if path.exists():
        document = load_plan(path)
        if document["plan"] != object_hash(identity):
            raise InputError(f"{out} holds the plan of another configuration or table; use another --out-dir")
    elif args.round:
        raise InputError(f"{path} does not exist; plan round 0 first")
    else:
        document = new_plan(cfg, base, out, events_path, identity)
        write_whole(path, document)
    trials = plan_round(document, out, args.round, args.chunk_size)
    campaign = max(campaign_files(out, args.round), key=chunk_size_of) if args.chunk_size is None else campaign_file(out, args.round, args.chunk_size)
    report = {"manifest": str(path), "plan": document["plan"], "round": args.round, "rounds": document["schedule"],
              "searches": {name: {k: s[k] for k in ("rows", "groups", "unused_rows")} for name, s in document["searches"].items()},
              "trials_in_round": len(trials), "duplicate_points": document["duplicate_points"], "budget": budget_record(document),
              "warnings": plan_warnings(document), "batch": batch_commands(path, args.round, campaign), "defaults_used": defaults}
    return "ok", report


def new_plan(cfg: dict, base: Path, out: Path, events_path, identity: dict) -> dict:
    points, warnings = candidates_of(cfg), []
    searches = {"all": {"rows": None, "groups": None, "unused_rows": None, "input": None}}
    if cfg["trainer"] != "none":
        events = read_events(cfg, events_path, warnings)
        prepared = {}
        for name, (rows, unused) in held_out_parts(cfg, base, events).items():
            if unused.any() and not regression(cfg) and len(set(events["y"][unused].tolist())) < 2:
                raise InputError(f"search {name}: the unused events have only one class")
            if name != "all" and not unused.any():
                raise InputError(f"search {name}: the outer fold is empty; use fewer outer folds or more groups")
            sample = subset(events, rows)
            fold = folds_of(sample["group"], f"{cfg['seed']}:inner:{name}", cfg["folds"])
            check_sample(cfg, name, sample, fold, cfg["folds"])
            prepared[name] = (sample, fold, int(unused.sum()))
        for name, (sample, fold, unused) in prepared.items():
            files = write_training_input(cfg, out / "samples", name, sample, fold, cfg["folds"], list(range(cfg["folds"])),
                                         f"{cfg['seed']}:inner:{name}")
            searches[name] = {"rows": len(fold), "groups": len(set(sample["group"].tolist())), "unused_rows": unused, "input": files,
                              "input_hashes": {f: file_hash(out / "samples" / f) for f in (files["table"], *files["manifests"])},
                              "effective_groups_poorest_fold": min(effective_groups(
                                  *(sample[c][fold == k] for c in ("group", "y", "w")), not regression(cfg)) for k in range(cfg["folds"]))}
    texts = [json.dumps(p, sort_keys=True) for p in points]
    return {"format": PLAN_FORMAT, "plan": object_hash(identity), **identity, "config_folder": str(base), "points": points,
            "duplicate_points": len(texts) - len(set(texts)), "schedule": round_schedule(cfg, len(points)), "searches": searches, "warnings": warnings}


def plan_warnings(document: dict) -> list[str]:
    out = list(document.get("warnings", []))
    if document["duplicate_points"]:
        out.append(f"{document['duplicate_points']} of {len(document['points'])} points repeat an earlier one: the ranges hold few "
                   "different values")
    for name, search in document["searches"].items():
        if (found := search.get("effective_groups_poorest_fold", math.inf)) < MIN_EFFECTIVE_GROUPS:
            out.append(f"search {name}: a fold has only {found:.3g} effective groups in one class; its objective is mostly noise")
    return out


def budget_record(document: dict) -> dict:
    """Planned cost in trials times budget, against every point at the full budget."""
    schedule, searches = document["schedule"], len(document["searches"])
    planned = sum(r["points"] * (r["budget"] or 1) for r in schedule) * searches
    full = len(document["points"]) * (schedule[-1]["budget"] or 1) * searches
    return {"planned": planned, "every_point_at_full_budget": full, "fraction": planned / full}


def load_plan(path) -> dict:
    document = read_json(path, "manifest")
    keys = {"format", "plan", "config", "events", "split_manifest", "config_folder", "points", "schedule", "searches", "duplicate_points"}
    if not isinstance(document, dict) or document.get("format") != PLAN_FORMAT or not keys <= set(document):
        raise InputError(f"{path} is no search manifest; give the search.json that plan wrote")
    if document["plan"] != object_hash({k: document[k] for k in ("config", "events", "split_manifest")}):
        raise InputError(f"{path} was changed after plan wrote it")
    return document


def round_file(folder: Path, number: int) -> Path:
    return folder / "rounds" / f"round{number}.json"


def load_round(document: dict, folder: Path, number: int) -> list[dict]:
    if not 0 <= number < len(document["schedule"]):
        raise InputError(f"round {number} does not exist; the search has {len(document['schedule'])}, counted from 0")
    path = round_file(folder, number)
    if not path.is_file():
        raise Stop("incomplete", reason=f"round {number} is not planned yet; run plan --round {number} once round {number - 1} is recorded")
    content = read_json(path, "round")
    if not isinstance(content, dict) or content.get("format") != ROUND_FORMAT or content.get("plan") != document["plan"] \
            or not isinstance(content.get("trials"), list):
        raise InputError(f"{path} does not belong to this search")
    return content["trials"]


def plan_round(document: dict, folder: Path, number: int, chunk_size: int | None = None) -> list[dict]:
    """The trials of a round. A later round holds the best points of the round before; it needs all its records."""
    if not 0 <= number < len(document["schedule"]):
        raise InputError(f"round {number} does not exist; the search has {len(document['schedule'])}, counted from 0")
    cfg, step = document["config"], document["schedule"][number]
    if number == 0:
        chosen = {name: range(step["points"]) for name in document["searches"]}
    else:
        before = load_round(document, folder, number - 1)
        records, missing = stored_records(document, folder, before)
        if missing:
            raise Stop("incomplete", reason=f"{len(missing)} of {len(before)} trials of round {number - 1} have no record", missing=missing)
        chosen = {name: sorted(r["point"] for r in ranked(cfg, name, records)[:step["points"]]) for name in document["searches"]}
        if not any(chosen.values()):
            raise Stop("failed", reason=f"no trial of round {number - 1} succeeded", **counted(records, []))
    trials = [{"id": f"{name}-r{number}-p{i:05d}", "search": name, "round": number, "point": i, "budget": step["budget"],
               "params": with_budget(cfg, document["points"][i], step["budget"]), "seed": cfg["seed"]}
              for name in document["searches"] for i in chosen[name]]
    path = round_file(folder, number)
    if path.exists():
        if load_round(document, folder, number) != trials:
            raise InputError(f"{path} was planned from other records of round {number - 1}; use a new --out-dir")
    else:
        write_whole(path, {"format": ROUND_FORMAT, "plan": document["plan"], "round": number, "trials": trials})
    job = f"hpsearch-{document['plan'][7:19]}-round{number}"
    if chunk_size is not None or not campaign_files(folder, number):  # one file per chunk size: a running campaign keeps its own
        size = chunk_size or 1
        write_whole(campaign_file(folder, number, size), make_manifest(job, len(trials), size, cfg["seed"]))
    return trials


def campaign_file(folder: Path, number: int, chunk_size: int) -> Path:
    return folder / "rounds" / f"round{number}-campaign-chunks-of-{chunk_size}.json"


def campaign_files(folder: Path, number: int) -> list[Path]:
    return sorted((folder / "rounds").glob(f"round{number}-campaign-chunks-of-*.json"))


def chunk_size_of(path: Path) -> int:
    return int(path.stem.rsplit("-", 1)[1])


def batch_commands(path: Path, number: int, campaign: Path) -> dict:
    def text(value):
        return shlex.quote(str(value).replace("{", "{{").replace("}", "}}"))
    worker = " ".join([text(sys.executable), "-B", text(Path(__file__).resolve()), "run", "--manifest", text(path), "--round", str(number),
                       "--start", "{start}", "--stop", "{stop}", "--out", "{out}"])
    return {"campaign_manifest": str(campaign), "chunk_size": chunk_size_of(campaign), "worker_command": worker,
            "plan_command": " ".join(["python3", shlex.quote(CAMPAIGN), "plan", "--config", "<your batch configuration>", "--manifest",
                                      shlex.quote(str(campaign)), "--cmd", shlex.quote(worker)]),
            "note": "one campaign_dir per round; submit only with batch_campaign.py and your approval; then collect --campaign "
                    "<campaign_dir>. Do not use its merge: it would add objectives up"}


# ---------------------------------------------------------------- run and records

def record_file(folder: Path, trial: dict) -> Path:
    return folder / "trials" / f"{trial['id']}.json"


def check_record(record, trial: dict, plan_hash: str, where) -> dict:
    """The record, if it is one of this trial; otherwise InputError."""
    problem = None
    if not isinstance(record, dict) or record.get("format") != TRIAL_FORMAT or record.get("plan") != plan_hash:
        problem = "is no record of this search"
    elif any(record.get(k) != v for k, v in trial.items()):
        problem = f"does not hold the planned trial {trial['id']}"
    elif record.get("status") not in ("ok", "failed", "timed-out") or (record["status"] == "ok") != is_number(record.get("objective")):
        problem = "has no valid status and objective"
    if problem:
        raise InputError(f"{where} {problem}; remove it and run the trial again")
    return record


def stored_records(document: dict, folder: Path, trials: list[dict]) -> tuple[list[dict], list[str]]:
    records, missing = [], []
    for trial in trials:
        path = record_file(folder, trial)
        if path.is_file():
            records.append(check_record(read_json(path, "trial record"), trial, document["plan"], path))
        else:
            missing.append(trial["id"])
    return records, missing


def ranked(cfg: dict, search: str, records: list[dict]) -> list[dict]:
    """The successful trials of a search, best first; equal objectives in the order of the points."""
    sign = -1.0 if cfg["direction"] == "maximize" else 1.0
    return sorted((r for r in records if r["search"] == search and r["status"] == "ok"), key=lambda r: (sign * r["objective"], r["point"]))


def counted(records: list[dict], missing: list) -> dict:
    counts = {s: sum(r["status"] == s for r in records) for s in ("ok", "failed", "timed-out")}
    return {"counts": {"planned": len(records) + len(missing), **counts, "missing": len(missing)},
            "failures": [{"id": r["id"], "status": r["status"], "reason": r["reason"]} for r in records if r["status"] != "ok"]}


def run_trial(document: dict, folder: Path, trial: dict) -> dict:
    cfg, base, folds = document["config"], Path(document["config_folder"]), document["config"].get("folds")
    started = time.monotonic()
    record = {"format": TRIAL_FORMAT, "plan": document["plan"], **trial, "folds": folds, "status": "ok", "objective": None,
              "fold_objectives": None, "model_hashes": None, "reason": None}
    if cfg["trainer"] == "train_classifier":  # its sums depend on it; a BDT has n_threads in its configuration
        limits = thread_limits()
        record["threads"] = f"OMP {limits['OMP_NUM_THREADS']}, MKL {limits['MKL_NUM_THREADS']}"
    with tempfile.TemporaryDirectory(prefix="hpsearch-") as name:
        work = Path(name)
        try:
            scores = None
            if cfg["trainer"] != "none":
                inputs = document["searches"][trial["search"]]["input"]
                scores, record["model_hashes"] = train(cfg, folder / "samples", inputs, folds, trial["params"], trial["seed"], work)
                value, record["fold_objectives"] = objective_of(cfg, base, scores, folds, trial["params"], trial["seed"], trial["budget"], work)
            else:
                value = user_number(cfg, base, None, trial["params"], trial["seed"], trial["budget"], work)
            if not is_number(value):
                raise TrialError(f"the objective is {value}, not a finite number")
            record["objective"] = value
        except TrialError as exc:
            record.update(status=exc.status, reason=str(exc))
    record["seconds"] = round(time.monotonic() - started, 3)
    return record


def in_parallel(function, items: list, jobs: int) -> None:
    """function(item) for all items with `jobs` threads (each waits for a program). The first exception stops the rest."""
    with ThreadPoolExecutor(jobs) as pool:
        futures = [pool.submit(function, item) for item in items]
        try:
            for future in futures:
                future.result()
        except BaseException:
            pool.shutdown(wait=True, cancel_futures=True)
            raise


def check_inputs(document: dict, folder: Path) -> None:
    for search in document["searches"].values():
        for name, digest in search.get("input_hashes", {}).items():
            if file_hash(folder / "samples" / name) != digest:
                raise InputError(f"{folder / 'samples' / name} was changed after plan wrote it")


def run(args) -> tuple[str, dict]:
    document, folder = load_plan(args.manifest), Path(args.manifest).resolve().parent
    chunk = (args.start, args.stop, args.out)
    if any(v is not None for v in chunk) and (None in chunk or args.round is None):
        raise InputError("one chunk of a batch campaign needs --round, --start, --stop and --out together")
    if args.jobs < 1:
        raise InputError("--jobs must be at least 1")
    check_inputs(document, folder)
    rounds = range(len(document["schedule"])) if args.round is None else [args.round]
    records, trained = [], 0
    for number in rounds:
        trials = plan_round(document, folder, number) if args.round is None and not round_file(folder, number).exists() \
            else load_round(document, folder, number)
        if args.start is not None:
            if not 0 <= args.start < args.stop <= len(trials):
                raise InputError(f"--start and --stop must name trials of round {number}, which has {len(trials)}")
            trials = trials[args.start:args.stop]
        if args.retry_failed and round_file(folder, number + 1).exists():
            raise InputError(f"--retry-failed: round {number + 1} was already planned from the records of round {number}")
        done, missing = stored_records(document, folder, trials)
        again = set(missing) | ({r["id"] for r in done if r["status"] != "ok"} if args.retry_failed else set())
        todo = [t for t in trials if t["id"] in again]
        in_parallel(lambda t: write_whole(record_file(folder, t), run_trial(document, folder, t)), todo, args.jobs)
        trained += len(todo)
        done, _ = stored_records(document, folder, trials)
        records += done
    report = {"manifest": str(args.manifest), "rounds": list(rounds), "trials_run_now": trained, **counted(records, [])}
    if mixed := threads_warning(records):
        report["warnings"] = mixed
    if args.out is not None:  # the chunk is done when its trials are recorded, failed ones too
        write_whole(Path(args.out), {"format": "hep-ml-search-chunk/1", "plan": document["plan"], "round": args.round, "trials": records})
        return "ok", report
    if not report["counts"]["ok"]:
        return "failed", {"reason": "no trial succeeded", **report}
    return "ok", report


# ---------------------------------------------------------------- collect

def take_campaign(document: dict, folder: Path, campaign: Path) -> dict:
    """Copy the trial records out of the collected chunks of a campaign, and count them. A success replaces a recorded
    failure (a retry, or a chunk that came after --missing-as-failed), never the reverse."""
    if not (campaign / "chunks").is_dir():
        raise InputError(f"{campaign} is no campaign folder (no chunks/)")
    digest = read_json(campaign / "manifest.json", "campaign manifest")
    digest = digest.get("manifest_hash") if isinstance(digest, dict) else None

    def is_planned(path):
        planned = read_json(path, "campaign manifest")
        return isinstance(planned, dict) and planned.get("manifest_hash") == digest
    number = next((r for r in range(len(document["schedule"])) if any(map(is_planned, campaign_files(folder, r)))), None)
    if number is None or digest is None:
        raise InputError(f"{campaign} is no campaign of a round of this search")
    trials, counts = load_round(document, folder, number), {"records_from_campaign": 0, "failures_replaced": 0, "too_late": 0}
    for path in sorted((campaign / "chunks").glob("*.json")):
        chunk = read_json(path, "chunk")
        result = chunk.get("result") if isinstance(chunk, dict) else None
        records = result.get("trials") if isinstance(result, dict) else None
        if not isinstance(records, list) or chunk.get("manifest_hash") != digest or not isinstance(chunk.get("start"), int):
            raise InputError(f"{path} is no chunk of this campaign")
        planned = trials[chunk["start"]:chunk.get("stop")]
        if len(planned) != len(records):
            raise InputError(f"{path} has {len(records)} records for {len(planned)} trials")
        for trial, record in zip(planned, records):
            check_record(record, trial, document["plan"], path)
            target = record_file(folder, trial)
            stored = check_record(read_json(target, "trial record"), trial, document["plan"], target) if target.exists() else None
            if stored is None:
                write_whole(target, record)
                counts["records_from_campaign"] += 1
            elif record["status"] == "ok" and stored["status"] != "ok":
                if round_file(folder, number + 1).exists():
                    counts["too_late"] += 1  # the next round was planned from the failure
                else:
                    write_whole(target, record)
                    counts["failures_replaced"] += 1
            elif record["status"] == stored["status"] == "ok" and without_time(stored) != without_time(record):
                raise InputError(f"{path} and {target} hold different results of {trial['id']}")
    return counts


def without_time(record: dict) -> dict:
    return {k: v for k, v in record.items() if k not in ("seconds", "threads")}


def threads_warning(records: list[dict]) -> list[str]:
    found = sorted({r["threads"] for r in records if r.get("threads") and r["status"] == "ok"})
    return [f"these networks were trained with different settings of OMP_NUM_THREADS and MKL_NUM_THREADS ({'; '.join(found)}): the same trial "
            "can give slightly different models. A batch job does not inherit the settings"] if len(found) > 1 else []


def summarize(document: dict, folder: Path) -> tuple[str, dict]:
    """State and winners of the search from the records alone."""
    cfg = document["config"]
    rounds = []
    for number in range(len(document["schedule"])):
        if number and not round_file(folder, number).is_file():
            break
        trials = load_round(document, folder, number)
        rounds.append(stored_records(document, folder, trials))
    records = [r for done, _ in rounds for r in done]
    missing = [m for _, lost in rounds for m in lost]
    complete = len(rounds) == len(document["schedule"]) and not missing
    table = []
    for number, (done, _) in enumerate(rounds):
        promoted = set()
        if number + 1 < len(rounds):
            promoted = {(t["search"], t["point"]) for t in load_round(document, folder, number + 1)}
        for r in done:
            row = {k: r[k] for k in ("id", "search", "round", "point", "params", "budget", "seed", "folds", "status", "objective",
                                     "fold_objectives", "model_hashes", "reason")}
            if r.get("threads"):
                row["threads"] = r["threads"]
            table.append({**row, "eliminated": number + 1 < len(rounds) and r["status"] == "ok" and (r["search"], r["point"]) not in promoted})
    counts = counted(records, missing)
    counts["counts"]["eliminated"] = sum(r["eliminated"] for r in table)
    report = {"objective": {"name": cfg["objective"], "direction": cfg["direction"]}, "rounds": document["schedule"], **counts,
              "missing": missing, "budget": budget_record(document), "searches": {}}
    if not complete:
        step = f"run --round {len(rounds) - 1}" if missing else f"plan --round {len(rounds)}"
        return "incomplete", {"reason": f"{len(missing)} trials have no record" if missing else
                              f"round {len(rounds)} of {len(document['schedule'])} is not planned yet", "next_step": step, **report, "trials": table}
    without = []
    for name in document["searches"]:
        best = ranked(cfg, name, rounds[-1][0])[:1]
        if not best:
            without.append(name)
            continue
        report["searches"][name] = {
            "winner": {k: best[0][k] for k in ("id", "point", "params", "objective", "fold_objectives")},
            "best_of": sum(r["search"] == name and r["status"] == "ok" for r in rounds[0][0]),
            "at_the_edge_of_its_range": at_edge(cfg, best[0]["params"])}
    report["trials"] = table
    if without:
        return "failed", {"reason": f"no successful trial in the last round of search {', '.join(without)}", **report}
    return "ok", report


def at_edge(cfg: dict, params: dict) -> list[str]:
    """Searched numbers at, or within 2% of, an end of their range: the best value may lie outside."""
    out = []
    for name, r in cfg["ranges"].items():
        value = params[name]
        ends = [v for v in r["values"] if is_number(v)] if r["kind"] == "choice" else [r["low"], r["high"]]
        if len(set(ends)) < 2 or not is_number(value):
            continue
        low, high = min(ends), max(ends)
        if r["kind"] == "log":
            low, high, value = math.log(low), math.log(high), math.log(value)
        margin = 0.0 if r["kind"] in ("choice", "integer") else 0.02 * (high - low)
        if value <= low + margin or value >= high - margin:
            out.append(name)
    return out


def collect(args) -> tuple[str, dict]:
    document, folder = load_plan(args.manifest), Path(args.manifest).resolve().parent
    taken = take_campaign(document, folder, Path(args.campaign)) if args.campaign else {}
    if args.missing_as_failed:
        for number in range(len(document["schedule"])):
            if round_file(folder, number).is_file():
                trials = load_round(document, folder, number)
                lost = set(stored_records(document, folder, trials)[1])
                for trial in (t for t in trials if t["id"] in lost):
                    write_whole(record_file(folder, trial), {
                        "format": TRIAL_FORMAT, "plan": document["plan"], **trial, "folds": document["config"].get("folds"), "status": "failed",
                        "objective": None, "fold_objectives": None, "model_hashes": None, "reason": "no record: declared failed with "
                        "--missing-as-failed", "seconds": None})
    status, report = summarize(document, folder)
    confirmations = confirmations_of(document, folder)
    lost = lost_records_warning(without_record(document, folder)) + threads_warning(report["trials"])
    return status, {"status_labels": list(dict.fromkeys([args.status, BIASED])),
                    "note": "the objective of a winner is the largest of many trials on the events that chose it: it is too good on "
                            "average and is not the performance of the model. confirm gives that, on events that no trial used",
                    **taken, **report, "confirmations": confirmations, **({"warnings": lost} if lost else {})}


# ---------------------------------------------------------------- confirm

def is_rounded(a: str, b: str) -> bool:
    """Whether one of two numbers is the other one after rounding: to its decimals, or to single or half precision."""
    np = numpy()
    if apply_bdt.number_of(a) == apply_bdt.number_of(b):
        return True
    for x, y in ((Decimal(a), Decimal(b)), (Decimal(b), Decimal(a))):
        with np.errstate(over="ignore", under="ignore"):
            if float(y) in (float(np.float32(float(x))), float(np.float16(float(x)))):
                return True
        if abs(x - y) <= Decimal(1).scaleb(y.as_tuple().exponent) / 2:
            return True
    return False


def same_names(known: set[str], others: set[str], case_counts: list | None = None) -> dict[str, str]:
    """{name: the known name it equals}: as text, as a number (007 and 7), as a rounded number near it by the rule of
    apply_bdt.py (7.0000001 and 7), or as text without regard to case. If two names of one table differ only in case, case
    counts for all names, and one such name is added to the list case_counts."""
    np = numpy()
    numbers = apply_bdt.KnownTexts(known)
    lower = {k.casefold(): k for k in known}
    twice = {n for names in (known, others) for n, count in Counter(o.casefold() for o in names).items() if count > 1}
    if twice:
        lower = {}
        if case_counts is not None:
            case_counts.append(min(n for n in known | others if n.casefold() in twice))
    written = []  # the known numbers and their single-precision forms, for the neighbours of a name

    def rounded(name):
        near = numbers.other_text(name)
        if near is None or is_rounded(near, name):
            return near
        if not written:
            with np.errstate(over="ignore", under="ignore"):
                written.extend(sorted((v, k) for k in known if (n := apply_bdt.number_of(k)) is not None and abs(n) < 1e300
                                      for v in {float(n), float(np.float32(n))}))
        value = float(name)
        place = bisect.bisect_left(written, (value, ""))
        return next((k for v, k in written[max(place - 1, 0):place + 2]
                     if abs(v - value) <= apply_bdt.NAME_TOLERANCE * abs(value) and is_rounded(k, name)), None)
    found = {}
    for name in others:
        if (same := (name if name in known else rounded(name)) or lower.get(name.casefold())) is not None:
            found[name] = same
    return found


def shared_groups(cfg: dict, searched, others, case_counts: list | None = None) -> list[tuple[str, str]]:
    """(group, the group of the searched table that it equals), compared column by column."""
    def parts(groups):
        return {g: (g,) if len(cfg["group"]) == 1 else tuple(json.loads(g)) for g in set(groups.tolist())}
    known, new_names = parts(searched), parts(others)
    columns = [same_names({k[i] for k in known.values()}, {p[i] for p in new_names.values()}, case_counts) for i in range(len(cfg["group"]))]
    written = {names: g for g, names in known.items()}
    pairs = ((g, written.get(tuple(c.get(p) for c, p in zip(columns, names)))) for g, names in new_names.items())
    return sorted((g, k) for g, k in pairs if k is not None)


def chance_of_both(times: int, first: int, second: int) -> float:
    """Largest probability that a value which is in `times` of the first + second rows of two independent tables is in both:
    1 - (C(second,t) + C(first,t) w^t) / sum_i C(first,i) C(second,t-i) w^i, maximum over the odds w; about 1 - 2^(1-t)."""
    np = numpy()
    if times > min(first, second, 59):
        return 1.0
    steps = np.arange(times)
    ways_first, ways_second = (np.append(0.0, np.cumsum(np.log((n - steps) / (steps + 1.0)))) for n in (first, second))
    odds = math.log(second / first) + np.linspace(-8.0, 8.0, 641)[:, None]
    terms = ways_first + ways_second[::-1] + odds * np.arange(times + 1)
    terms = np.exp(terms - terms.max(axis=1, keepdims=True))
    return float((terms[:, 1:-1].sum(axis=1) / terms.sum(axis=1)).max())


def identical_rows(searched: dict, other: dict) -> tuple[int, int, float]:
    """Rows of the other table with the features and label of a searched row (single precision), the number of different
    values they have, and an upper limit of the probability of so many shared values if the tables are independent and
    every row can hold every value.

    A value in t rows is then in both tables with probability chance_of_both(t) at most, whatever its frequency in each
    table: values that repeat by chance do so inside the tables too. A frequent value (no hits, a sentinel) counts once.
    Values that are in the same groups, r of them, are not independent: the logarithm is divided by the mean of r over the
    values, r cut at 10.
    A value that a group can hold only once (one row for each channel of a run) has the groups as places, not the rows. That
    is assumed, and the larger of the two limits is taken, when no value repeats inside a group and many repeat inside a table:
    at least REPEATED_BY_GROUPS times the shared ones, which a copied group does not give. Known false refusals: such tables with a
    few rows that do repeat inside a group; such tables whose runs have a common offset (pedestal, temperature) or another
    change that all rows of a group share; more than 10 rows that all follow from one discrete value of their group."""
    np = numpy()
    with np.errstate(over="ignore"):
        rows = np.concatenate([np.column_stack([e["x"], e["y"]]) for e in (searched, other)]).astype(np.float32)
    rows[rows == 0] = 0.0  # one form of zero and of nan
    rows[np.isnan(rows)] = np.nan
    rows = np.ascontiguousarray(rows)
    value = np.unique(rows.view(np.dtype((np.void, rows.shape[1] * 4))).ravel(), return_inverse=True)[1].ravel()
    count = len(searched["y"])
    first, second = (np.unique(e["group"], return_inverse=True)[1] for e in (searched, other))
    group = np.concatenate([first, first.max() + 1 + second])
    times = np.bincount(value)
    searched_times = np.bincount(value[:count], minlength=len(times))
    shared = (searched_times > 0) & (searched_times < times)
    found, again = int(shared[value[count:]].sum()), times > 1
    if not again.any():
        return found, 0, 1.0
    name = np.random.default_rng(0).integers(0, 2 ** 64, int(group.max()) + 1, dtype=np.uint64)
    where = np.add.reduceat(name[group[np.argsort(value, kind="stable")]], np.cumsum(times) - times)  # equal for the same groups
    _, index, alike = np.unique(where[again], return_inverse=True, return_counts=True)
    size, of = np.unique(np.minimum(times[again], 60), return_inverse=True)
    places, inside = [(count, len(other["y"]))], again & ((searched_times > 1) | (times - searched_times > 1))
    if inside.sum() >= max(REPEATED_BY_GROUPS * shared.sum(), 1) and len(np.unique(value * (int(group.max()) + 1) + group)) == len(value):
        places.append((int(first.max()) + 1, int(second.max()) + 1))
    limit = np.array([max(chance_of_both(int(t), *p) for p in places) for t in size])
    theta = np.linspace(0.0, 50.0, 1001)[:, None]  # Chernoff bound of a sum of independent yes/no numbers
    exponent = (np.log1p(limit * np.expm1(theta)) * np.bincount(of.ravel())).sum(axis=1) - theta[:, 0] * shared.sum()
    return found, int(shared.sum()), float(np.exp(min(exponent.min(), 0.0) / np.minimum(alike[index.ravel()], 10).mean()))


def check_new_events(cfg: dict, path, searched: dict, other: dict) -> dict:
    """Refuse a table that holds events of the search, by group, id or content. Returns what was found and not checked."""
    case_counts = []
    if shared := shared_groups(cfg, searched["group"], other["group"], case_counts):
        raise InputError(f"{len(shared)} groups of {path} are also in the searched table, first {shared[0][0]!r} (there {shared[0][1]!r}). Leave "
                         "them out; if they only have the same number, add a column that tells the samples apart to group")
    unknown = []
    if cfg["id"]:
        if same := same_names(set(searched["id"].tolist()), set(other["id"].tolist()), case_counts):
            first = min(same)
            raise InputError(f"{len(same)} ids of {path} are also in the searched table, first {first!r} (there {same[first]!r}). Leave these "
                             "events out; if only the numbering is the same, make the ids different in the two tables")
    else:
        unknown.append("ids: the configuration names no id column")
    if case_counts:
        unknown.append(f"names that differ from a searched one only in case: one table holds {case_counts[0]!r} in "
                       "two spellings, so upper and lower case count as different in this column")
    found, values, probability = identical_rows(searched, other)
    if probability < COPIES_BY_CHANCE:
        raise InputError(f"{found} rows of {path} have the features and label of a searched row (single precision), {values} different values. "
                         f"Independent rows do not explain so many: values that repeat by chance do so inside the two tables as well, "
                         f"and the probability is below {max(probability, 1e-99):.1g}. Leave out the rows that are events of the search. If "
                         "the rows of a group share something discrete (all follow from one value of it, or a run shifts all its channels), the "
                         "tables can be independent all the same. If you know that they are, put both samples into one table and search with "
                         "split_manifest, this sample as its test split, or with nested: true; contents are not compared there")
    if found:
        unknown.append(f"content: {found} rows have the features and label of a searched row ({values} different values). This rule cannot tell "
                       "them from values that repeat inside the tables, so the number proves no copy and excludes none: if the features are "
                       "continuous, look where these rows come from")
    unknown.append("copies whose features were changed, for example by another calibration or by rounding")
    return {"identical_rows": found, "not_checked": unknown}


# ---------------------------------------------------------------- the confirmations of a search

def confirmations_of(document: dict, folder: Path) -> list[dict]:
    """Every confirmation of this search in the order of their start, from confirmations/<number>.json."""
    found = []
    for path in sorted((folder / "confirmations").glob("[0-9]*.json")):
        record = read_json(path, "confirmation record")
        if not isinstance(record, dict) or record.get("format") != CONFIRMATION_FORMAT or record.get("plan") != document["plan"] \
                or record.get("number") != len(found) + 1 or not isinstance(record.get("key"), str):
            raise InputError(f"{path} is no confirmation record of this search, or one before it is missing")
        found.append(record)
    return found


def without_record(document: dict, folder: Path, but=None) -> list[str]:
    """Folders with the scores of a confirmation that confirmations/ does not list: its record was removed."""
    found = {p.name for p in folder.glob("confirmation-*") if p.is_dir()}  # before the records: these are written first
    return sorted(found - {f"confirmation-{key}" for key in (but, *(r["key"] for r in confirmations_of(document, folder)))})


def lost_records_warning(lost: list[str]) -> list[str]:
    return [f"{len(lost)} confirmations have scores but no record in confirmations/ ({', '.join(lost[:5])}{', ...' if len(lost) > 5 else ''}). "
            "Their verdicts are not known here: report that they were made"] if lost else []


def register_confirmation(document: dict, folder: Path, key: str, source: str, new_table, winners: dict) -> dict:
    """The record of this confirmation, written before its first training. The same winner on the same events keeps its
    number and level."""
    while True:
        before = confirmations_of(document, folder)
        if known := next((r for r in before if r["key"] == key), None):
            return known
        number, lost = len(before) + 1, len(without_record(document, folder, key))
        level = document["config"]["confirm"]["level"]
        record = {"format": CONFIRMATION_FORMAT, "plan": document["plan"], "number": number, "key": key, "source": source,
                  "table": None if new_table is None else Path(new_table).name, "winners": winners,
                  "level": level if number + lost == 1 else 1.0 - (1.0 - level) / (number + lost),
                  "verdict": None, "outcome": "started, no result recorded"}
        path = confirmation_file(folder, number)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=path.parent, prefix=".part-")
        with os.fdopen(handle, "w", encoding="utf-8") as part:
            json.dump(record, part, indent=1)
        try:
            os.link(name, path)  # fails if another call took this number meanwhile
            return record
        except FileExistsError:
            continue
        finally:
            Path(name).unlink()


def record_result(folder: Path, record: dict, **result) -> None:
    """Write what a confirmation found. A recorded verdict stays: another result of the same confirmation is an error."""
    path = confirmation_file(folder, record["number"])
    stored = read_json(path, "confirmation record")
    if stored.get("verdict") is None:
        write_whole(path, {**record, **result})
        return
    if result.get("verdict") is None:
        return

    def numbers(found):
        return [found["difference"], *found["interval"]]
    if stored["verdict"] != result["verdict"] or not numpy().allclose(numbers(stored), numbers(result), rtol=1e-6, atol=1e-12):
        raise InputError(f"confirmation {record['number']} is recorded as {stored['verdict']} (difference {stored['difference']:.4g}); this call "
                         f"found {result['verdict']} ({result['difference']:.4g}) for the same winner and events. The recorded verdict stays. "
                         f"The scores in confirmation-{record['key']} were removed or changed, and the training does not repeat exactly")


def confirmation_file(folder: Path, number: int) -> Path:
    return folder / "confirmations" / f"{number:04d}.json"


def place_in_the_sequence(cfg: dict, record: dict, others: list[dict], lost: int) -> dict:
    """What a reader must know about the other confirmations of the same search."""
    number, total, level = record["number"], len(others) + 1, cfg["confirm"]["level"]
    bound = (1.0 - level) * math.fsum(1.0 / k for k in range(1, total + lost + 1))
    unlisted = f" and {lost} without a record" if lost else ""
    return {"number": number, "of": total, "without_record": lost, "level": record["level"],
            "others": [{k: r.get(k) for k in ("number", "source", "table", "winners", "outcome", "verdict", "difference", "interval", "level")}
                       for r in others],
            "note": "the only confirmation of this search so far" if total + lost == 1 else
            f"confirmation {number} of {total}{unlisted} of the same search. Report all of them, not the one with the best verdict. Confirmation k "
            f"uses the level 1 - (1 - {level:g})/k; the probability of at least one false claim among the {total + lost} is then at most "
            f"{min(bound, 1.0):.3g}"}


def unused_samples(document: dict, args, winners: dict, warnings: list) -> tuple[str, dict, dict]:
    """What was kept unused, {name: (events searched, events unused, parameters of the winner)}, and the checks of a new table."""
    cfg, base = document["config"], Path(document["config_folder"])
    if cfg["trainer"] == "none":
        return "none", {}, {}
    path = base / cfg["events"]
    if file_hash(path) != document["events"]:
        raise InputError(f"{path} was changed after plan read it")
    events = read_events(cfg, path)
    parts = held_out_parts(cfg, base, events)
    if args.confirm_data:
        other = read_events(cfg, Path(args.confirm_data), warnings)
        checks = check_new_events(cfg, args.confirm_data, events, other)
        return "confirm-data", {"all": (subset(events, parts["all"][0]), other, winners["all"])}, checks
    kept = {name: (subset(events, rows), subset(events, unused), winners[name]) for name, (rows, unused) in parts.items() if unused.any()}
    return ("outer folds" if cfg["nested"] else "split manifest" if kept else "none"), kept, {}


def replica_scores(cfg: dict, folder: Path, name: str, searched: dict, unused: dict, params: dict, replica: int) -> dict:
    """Scores of the unused events by a model trained on the searched ones. The result is kept, for a resumed call."""
    np = numpy()
    path = folder / f"{name}-{object_hash(params)[7:23]}-replica{replica}.npz"
    if path.is_file():
        try:
            with np.load(path, allow_pickle=False) as stored:
                kept = {"s": stored["s"], "model_hash": str(stored["model_hash"])}
            if kept["s"].shape == unused["y"].shape:
                return kept
        except (OSError, ValueError, KeyError, EOFError) as exc:
            raise InputError(f"{path} is damaged ({exc}); remove it") from exc
        raise InputError(f"{path} does not fit the unused events; remove it")
    vary, seed = cfg["confirm"]["vary"], cfg["seed"] + replica
    events = {k: np.concatenate([searched[k], unused[k]]) for k in ("group", "x", "y", "w")}
    events["id"] = np.array([f"s{i}" for i in range(len(searched["y"]))] + [f"u{i}" for i in range(len(unused["y"]))])
    fold = np.repeat([0, 1], [len(searched["y"]), len(unused["y"])])
    if vary == "groups":
        names, index = np.unique(searched["group"], return_inverse=True)
        copies = np.random.default_rng([cfg["seed"], replica]).multinomial(len(names), np.full(len(names), 1.0 / len(names)))[index]
        events["w"][:len(index)] *= copies
        rows = np.append(copies > 0, np.ones(len(unused["y"]), bool))
        events, fold = subset(events, rows), fold[rows]
    salt = f"{cfg['seed']}:replica:{replica if vary == 'split' else 0}"
    # two folds: the model that scores fold 1 (unused) is trained on fold 0 (searched) alone
    if cfg["trainer"] == "train_bdt":
        scores, hashes = train_beside_copies(cfg, events, fold, params, seed, salt)
    else:
        with tempfile.TemporaryDirectory(prefix="hpsearch-") as work_name:
            inputs = write_training_input(cfg, Path(work_name), "confirm", events, fold, 2, [1], salt)
            scores, hashes = train(cfg, Path(work_name), inputs, 2, params, seed, Path(work_name))
    found = dict(zip(scores["id"].tolist(), scores["s"].tolist()))
    kept = {"s": np.array([found[f"u{i}"] for i in range(len(unused["y"]))]), "model_hash": hashes[-1]}

    def save(target):
        with open(target, "wb") as handle:
            np.savez(handle, **kept)
    write_whole(path, save)
    return kept


def train_beside_copies(cfg: dict, events: dict, fold, params: dict, seed: int, salt: str) -> tuple[dict, list[str]]:
    """The BDT trainer also trains a model the other way round, on fold 1, which is not used here but would fail the whole
    call when fold 1 is small. So fold 1 holds copies of the searched events besides the unused ones, which have no weight.
    If the other model still fails, the copies get another validation part; the wanted model stays the same."""
    np = numpy()
    searched = subset(events, fold == 0)
    whole_table = {k: np.concatenate([v, searched[k]]) for k, v in events.items()}
    whole_table["id"] = np.concatenate([events["id"], np.char.add("copy-", searched["id"])])
    whole_table["w"][:len(fold)][fold == 1] = 0.0
    both = np.append(fold, np.ones(len(searched["y"]), int))
    names, index = np.unique(events["group"], return_inverse=True)
    own = hash_order(names, salt)[index]
    timeout = cfg["trial_timeout_s"]
    doubled = {**cfg, "trial_timeout_s": None if timeout is None else 2 * timeout}  # two models of this size are trained
    for attempt in range(OTHER_MODEL_ATTEMPTS):
        position = np.concatenate([own, len(names) * (attempt + 1) + own[fold == 0]])
        with tempfile.TemporaryDirectory(prefix="hpsearch-") as name:
            inputs = write_training_input(cfg, Path(name), "confirm", whole_table, both, 2, [1], salt, position)
            try:
                return train(doubled, Path(name), inputs, 2, params, seed, Path(name))
            except TrialError as exc:
                if exc.status != "failed" or not re.search(r"\bfold 0\b(?!, 1)", str(exc)):
                    raise
                reason = exc
    raise TrialError(f"the second model that train_bdt.py trains beside the wanted one failed {OTHER_MODEL_ATTEMPTS} times: {reason}") from reason


def check_replicas(cfg: dict, arm: str, name: str, replicas: list[dict]) -> None:
    hashes = [r["model_hash"] for r in replicas]
    if len(set(hashes)) == len(hashes) and len({r["s"].tobytes() for r in replicas}) == len(replicas):
        return
    raise InputError(f"replicas of the {arm} ({name}) are the same model, so their spread says nothing: this training does not depend on "
                     f'what confirm.vary = "{cfg["confirm"]["vary"]}" changes. Use "split" or "groups"')


def ranks(values):
    """Mean rank divided by the number of rows, in (0, 1]: scores of different models on one scale."""
    np = numpy()
    _, index, counts = np.unique(values, return_inverse=True, return_counts=True)
    return (np.cumsum(counts) - 0.5 * (counts - 1))[index] / len(values)


def write_event_scores(path: Path, samples: dict, scores: dict, pooled: bool) -> None:
    """Per-event scores for compare_model_runs.py (I6)."""
    np = numpy()
    names = list(samples)
    columns = {"id": np.concatenate([np.array([f"{n}:{i}" for i in range(len(samples[n][1]["y"]))]) for n in names]),
               **{c: np.concatenate([samples[n][1][k] for n in names]) for c, k in (("label", "y"), ("weight", "w"), ("group", "group"))}}
    for r in range(len(scores[names[0]])):
        columns[f"score_{r}"] = np.concatenate([ranks(scores[n][r]["s"]) if pooled else scores[n][r]["s"] for n in names])

    def save(target):
        with open(target, "wb") as handle:
            np.savez(handle, **columns)
    write_whole(path, save)


def performance_of(cfg: dict, metric: str, samples: dict, scores: dict, widening: float) -> dict:
    """The metric on the unused events: mean over the replicas, then over the outer folds; error from a bootstrap of
    the unused groups with the models fixed."""
    np = numpy()
    values, replicas = [], np.zeros(PERFORMANCE_RESAMPLES)
    rng = np.random.default_rng([cfg["seed"], 1])
    for name, (_, unused, _) in samples.items():
        columns = [r["s"] for r in scores[name]]
        values.append(math.fsum(metric_value(metric, unused["y"], s, unused["w"]) for s in columns) / len(columns))
        index = np.unique(unused["group"], return_inverse=True)[1]
        size, step = int(index.max()) + 1, max(1, 2 ** 21 // len(index))
        for first in range(0, PERFORMANCE_RESAMPLES, step):
            rows = min(step, PERFORMANCE_RESAMPLES - first)
            weights = rng.multinomial(size, np.full(size, 1.0 / size), size=rows)[:, index] * unused["w"]
            for s in columns:
                replicas[first:first + rows] += compare_model_runs.weighted_metric(metric, unused["y"], s, weights) / len(columns) / len(samples)
    good = replicas[np.isfinite(replicas)]
    known = len(good) >= 0.99 * PERFORMANCE_RESAMPLES and all(map(math.isfinite, values))
    return {"value": math.fsum(values) / len(values) if known else None, "per_sample": dict(zip(samples, values)) if known else None,
            "standard_error": float(np.std(good, ddof=1)) * widening if known else None}


def cross_fitted_asimov(cfg: dict, samples: dict, scores: dict) -> float | None:
    """Significance on the unused events with cuts that the counted events did not choose: the cut from one half of the
    groups counts in the other half, and the yields of the halves and outer folds are added. Mean over the replicas."""
    found = []
    for r in range(cfg["confirm"]["replicas"]):
        signal_sum = background_sum = 0.0
        for name, (_, unused, _) in samples.items():
            half, s = folds_of(unused["group"], f"{cfg['seed']}:halves", 2), scores[name][r]["s"]
            for k in (0, 1):
                choose, count = half == k, half != k
                cut = best_asimov_cut(unused["y"][choose], s[choose], unused["w"][choose], cfg["asimov_scale"], cfg["asimov_min_background_neff"])[1] \
                    if choose.any() else None
                if cut is None:
                    return None
                passed = count & (s >= cut)
                signal_sum += float(unused["w"][passed & (unused["y"] == 1)].sum()) * cfg["asimov_scale"]
                background_sum += float(unused["w"][passed & (unused["y"] == 0)].sum()) * cfg["asimov_scale"]
        if background_sum <= 0:
            return None
        found.append(float(asimov_significance(signal_sum, background_sum)[0]))
    return math.fsum(found) / len(found)


def confirm(args) -> tuple[str, dict]:
    document, folder = load_plan(args.manifest), Path(args.manifest).resolve().parent
    cfg = document["config"]
    if args.jobs < 1:
        raise InputError("--jobs must be at least 1")
    status, found = summarize(document, folder)
    if status != "ok":
        raise Stop(status, reason=f"the search is not finished: {found['reason']}", verdict="inconclusive", status_labels=[args.status, BIASED],
                   counts=found["counts"])
    if cfg["split_manifest"] and identity_changed(document):
        raise InputError("the split manifest was changed after plan read it")
    winners = {name: s["winner"]["params"] for name, s in found["searches"].items()}
    if args.confirm_data and cfg["trainer"] == "none":
        raise InputError("trainer none reads no table; --confirm-data does not apply")
    if args.confirm_data and cfg["split_manifest"] and not cfg["nested"]:
        raise InputError("the split manifest already keeps events unused; leave out --confirm-data")
    warnings: list[str] = []
    source, samples, new_events = unused_samples(document, args, winners, warnings)
    selected = {**found["searches"]["all"]["winner"], "status_labels": list(dict.fromkeys([args.status, BIASED]))}
    head = {"selected": selected, "counts": found["counts"], "failures": found["failures"], "unused_events": {"source": source, **new_events}}
    if not samples:
        raise Stop("incomplete", verdict="inconclusive", status_labels=list(dict.fromkeys([args.status, BIASED])), **head,
                   reason="no events are left that no trial used, so the selected point cannot be judged. Give --confirm-data, or plan "
                          "again with nested: true or a split manifest with a test split. New seeds do not help: they reuse the events "
                          "that chose the winner")
    metric = "rmse" if regression(cfg) else "auc"
    reference = {**cfg["fixed"], **(cfg["reference"] or {})}
    tested = {name: won for name, (_, _, won) in samples.items()}
    key = object_hash([document["plan"], file_hash(args.confirm_data) if args.confirm_data else None, tested])[7:19]
    target = folder / f"confirmation-{key}"
    record = register_confirmation(document, folder, key, source, args.confirm_data, tested)
    others = [r for r in confirmations_of(document, folder) if r["key"] != key]
    lost = without_record(document, folder)
    repeated = [REPEATED] if others or lost else []
    head["confirmation"] = place = place_in_the_sequence(cfg, record, others, len(lost))
    head["warnings"] = [*lost_records_warning(lost), *warnings]
    fits = {(name, object_hash(p), r): (p, r) for name, (_, _, won) in samples.items() for p in (reference, won)
            for r in range(cfg["confirm"]["replicas"])}
    results, problems = {}, []

    def fit(item):
        (name, digest, _), (params, replica) = item
        try:
            results[item[0]] = replica_scores(cfg, target, name, samples[name][0], samples[name][1], params, replica)
        except TrialError as exc:
            problems.append({"sample": name, "params": params, "replica": replica, "status": exc.status, "reason": str(exc)})
    in_parallel(fit, list(fits.items()), args.jobs)
    if problems:
        record_result(folder, record, outcome="trainings failed, no comparison")
        raise Stop("incomplete", verdict="inconclusive", status_labels=list(dict.fromkeys([args.status, BIASED, *repeated])), **head,
                   reason=f"{len(problems)} of {len(fits)} trainings of the confirmation failed",
                   confirmation_failures=sorted(problems, key=lambda p: (p["sample"], p["replica"], str(p["params"]))))
    arms = {arm: {name: [results[(name, object_hash(reference if arm == "reference" else won), r)] for r in range(cfg["confirm"]["replicas"])]
                  for name, (_, _, won) in samples.items()} for arm in ("reference", "winner")}
    for arm, scores in arms.items():
        for name, replicas in scores.items():
            check_replicas(cfg, arm, name, replicas)
    pooled = source == "outer folds"
    # the training samples of K outer folds overlap, so their results vary together and more than one test sample shows
    widening = math.sqrt(1.0 + len(samples) / (len(samples) - 1.0)) if pooled else 1.0
    for arm, scores in arms.items():
        write_event_scores(target / f"{arm}-events.npz", samples, scores, pooled and metric == "auc")
    joined = {c: numpy().concatenate([unused[c] for _, unused, _ in samples.values()]) for c in ("group", "y", "w")}
    effective = effective_groups(joined["group"], joined["y"], joined["w"], metric == "auc")
    performance = {arm: performance_of(cfg, metric, samples, scores, widening) for arm, scores in arms.items()}
    report = {"status_labels": list(dict.fromkeys([args.status, *repeated])), **head, "reference": {"params": reference, "declared": cfg["reference"] is not None},
              "performance": {"metric": metric, "of": "the search procedure: every outer fold may have another winner" if pooled else "the selected point",
                              **performance["winner"], "reference": performance["reference"]}}
    report["unused_events"].update(rows=len(joined["y"]), groups=len(set(joined["group"].tolist())), effective_groups=effective)
    if pooled:
        report["winners_of_the_outer_folds"] = {name: won for name, (_, _, won) in samples.items()}
    if cfg["objective"] == "asimov":
        report["performance"]["asimov"] = {
            "winner": cross_fitted_asimov(cfg, samples, arms["winner"]), "reference": cross_fitted_asimov(cfg, samples, arms["reference"]),
            "note": "cut chosen on one half of the unused groups, counted in the other; yields of the unused events times asimov_scale; no "
                    "uncertainty is computed, and the verdict rests on the AUC"}
    elif cfg["objective"] == "command":
        report["performance"]["command"] = "not evaluated on the unused events; the verdict rests on the AUC"
    same = all(object_hash(won) == object_hash(reference) for _, _, won in samples.values())
    outcome, comparison = compare_arms(cfg, target, metric, widening, effective, performance["reference"]["value"], same, place["level"])
    if comparison is None:
        record_result(folder, record, outcome="the comparison failed")
    else:
        record_result(folder, record, outcome="compared", verdict=outcome["verdict"], difference=comparison["difference"],
                      interval=comparison["interval"])
    if others:
        outcome["reason"] = f"confirmation {place['number']} of {place['of']} of this search: {outcome['reason']}"
    report.update(outcome, comparison=comparison)
    report["event_scores"] = {arm: str(target / f"{arm}-events.npz") for arm in arms}
    if cfg["confirm"]["replicas"] < 5:
        report["warnings"].append(f"only {cfg['confirm']['replicas']} replicas: the interval can be too narrow; use 5 or more")
    return ("incomplete" if outcome["verdict"] == "inconclusive" else "ok"), report


def identity_changed(document: dict) -> bool:
    return file_hash(Path(document["config_folder"]) / document["config"]["split_manifest"]) != document["split_manifest"]


def compare_arms(cfg: dict, target: Path, metric: str, widening: float, effective: float, reference_value, same: bool,
                 level: float) -> tuple[dict, dict | None]:
    """The difference and its interval from compare_model_runs.py, and the verdict."""
    try:
        done = call([sys.executable, "-B", COMPARE, "--baseline-events", target / "reference-events.npz", "--variant-events",
                     target / "winner-events.npz", "--metric", metric, "--level", repr(level), "--seed", cfg["seed"], "--json"], None)
        result = json.loads(done.stdout)
    except ValueError:
        result = {"status": "failed", "error": done.stderr.strip()[-300:]}
    except TrialError as exc:
        result = {"status": "failed", "error": str(exc)}
    if result.get("status") != "ok":
        return {"verdict": "inconclusive", "reason": f"compare_model_runs.py: {result.get('reason') or result.get('error')}", "use": None}, None
    return judge(cfg, metric, result, widening, effective, reference_value, same)


def judge(cfg: dict, metric: str, result: dict, widening: float, effective: float, reference_value, same: bool) -> tuple[dict, dict]:
    """The verdict. "No better" says that a gain of smallest_effect is not there, so the interval must exclude it."""
    difference, smallest, level = result["mean_difference"], cfg["confirm"]["smallest_effect"], result["level"]
    if smallest is None:
        smallest = 0.01 if metric == "auc" else 0.02 * (reference_value or 0.0)
    low, high = (difference + widening * (end - difference) for end in result["interval"])
    detectable = widening * result["minimum_detectable_effect"]  # at the level of the interval
    comparison = {"tool": "compare_model_runs.py", "metric": metric, "difference": difference, "interval": [low, high],
                  "level": level, "widened_by": widening, "detectable_effect": detectable, "smallest_effect": smallest,
                  "positive_means": "the winner is better", "uncertainty": result["uncertainty"], "vary": cfg["confirm"]["vary"]}
    where = f"difference {difference:.4g}, {100 * level:.6g}% interval {low:.4g} to {high:.4g}"
    if same:
        return {"verdict": "no-better-than-reference", "use": "reference", "reason": "the selected point is the reference itself"}, comparison
    if effective < MIN_EFFECTIVE_GROUPS:
        return {"verdict": "inconclusive", "use": None, "reason": f"the unused events have only {effective:.3g} effective groups in the poorer "
                f"class; at least {MIN_EFFECTIVE_GROUPS:g} are needed"}, comparison
    if low > 0:
        size = "" if low >= smallest else f"; whether the gain reaches smallest_effect = {smallest:.3g} is not shown"
        return {"verdict": "better-than-reference", "use": "winner", "reason": f"the interval excludes zero: {where}{size}"}, comparison
    if high < 0:
        return {"verdict": "worse-than-reference", "use": "reference", "reason": f"the interval excludes zero: {where}"}, comparison
    if high < smallest:
        return {"verdict": "no-better-than-reference", "use": "reference",
                "reason": f"the interval includes zero and excludes a gain of smallest_effect = {smallest:.3g}: {where}"}, comparison
    return {"verdict": "inconclusive", "use": None, "reason": f"the interval includes both zero and a gain of smallest_effect = {smallest:.3g}: "
            f"{where}. This is no evidence that the two are equal: use more unused events. With these a true gain of {detectable:.3g} is "
            "seen with 80% probability"}, comparison


# ---------------------------------------------------------------- command line

def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    planner = commands.add_parser("plan", help="write the manifest of the trials", allow_abbrev=False)
    planner.add_argument("--config", required=True, metavar="FILE", help="JSON: trainer, ranges, method, objective, folds")
    planner.add_argument("--out-dir", required=True, help="folder for the manifest, the tables and the records")
    planner.add_argument("--round", type=int, default=0, metavar="R", help="round of a halving (default 0); needs the records of round R-1")
    planner.add_argument("--chunk-size", type=int, metavar="N",
                         help="trials per chunk of the batch campaign (default: the largest size planned before for this round, else 1)")
    planner.set_defaults(run=plan)
    runner = commands.add_parser("run", help="run the trials that have no record yet, here or as one chunk of a campaign", allow_abbrev=False)
    runner.add_argument("--manifest", required=True, metavar="FILE", help="search.json that plan wrote")
    runner.add_argument("--round", type=int, metavar="R", help="only this round (default: all, each planned when its turn comes)")
    runner.add_argument("--start", type=int, metavar="I", help="first trial of a chunk; with --round, --stop and --out")
    runner.add_argument("--stop", type=int, metavar="J", help="end of the chunk (not included)")
    runner.add_argument("--out", metavar="FILE", help="records of the chunk, for collect --campaign")
    runner.add_argument("--retry-failed", action="store_true", help="also run the trials recorded as failed or timed-out again")
    runner.set_defaults(run=run)
    collector = commands.add_parser("collect", help="read the trial records and rank the trials", allow_abbrev=False)
    collector.add_argument("--manifest", required=True, metavar="FILE", help="manifest that plan wrote")
    collector.add_argument("--campaign", metavar="DIR", help="campaign_dir of batch_campaign.py: take the records of its chunks first")
    collector.add_argument("--missing-as-failed", action="store_true", help="record every planned trial without a record as failed")
    collector.set_defaults(run=collect)
    judge = commands.add_parser("confirm", help="compare the winner with the reference on events that no trial used", allow_abbrev=False)
    judge.add_argument("--manifest", required=True, metavar="FILE", help="manifest that plan wrote")
    judge.add_argument("--confirm-data", metavar="FILE", help="table with the same columns whose groups are not in the searched table")
    judge.set_defaults(run=confirm)
    for command in (runner, judge):
        command.add_argument("--jobs", type=int, default=1, metavar="N", help="trainings at the same time (default 1)")
    for command in (planner, runner, collector, judge):
        add_status_argument(command)
    args = parser.parse_args(argv)
    try:
        with ended_by_signals():
            status, report = args.run(args)
    except Interrupted as exc:
        status, report = "incomplete", {"reason": f"stopped by {exc}; the trainings of this call were ended and are not recorded. Repeat the "
                                                  "command to go on"}
    except InputError as exc:
        status, report = "rejected", {"error": str(exc)}
    except Stop as stop:
        status, report = stop.status, stop.fields
    except OSError as exc:
        status, report = "rejected", {"error": f"cannot read or write a file: {exc}"}
    print(json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False))
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())

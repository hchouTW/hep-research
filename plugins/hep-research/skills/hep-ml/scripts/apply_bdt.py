#!/usr/bin/env python3
"""Score any sample with the k-fold models of a train_bdt.py run.

Purpose: a systematic variation, another background or data gets scores by the rule that gave the training sample its
out-of-fold scores, so that data and templates describe one observable. The scored sample is the input of
score_systematics.py.
Method: <plugin root>/skills/hep-ml/references/multivariate-analysis-bdt-nn.md, "Applying a cross-trained BDT to other
samples".

  fold     own-fold (default): each event, simulated or real, is scored by the model of its own fold. The rule (method,
           number of folds, key columns, form of each key, salt) is read from run_summary.json and never derived from the
           new sample; a key that does not fit it is rejected. A run whose folds only its manifest knows: a group of the
           manifest keeps its fold, any other event gets sha256(event key) mod K ("fallback").
           average: the mean of the K models, another function of the features. It needs --reason and is refused when the
           sample may hold training events: simulation whose key or group is in the training manifest, and data unless the
           run declares training_sample_kind "simulation". Never mix the two rules in one analysis.
  checks   before a score is computed: the hashes of the models, the manifest and the domain models, the feature names,
           the recorded fold rule against every entry of the training manifest, and unique ids. Files are looked for
           next to run_summary.json first, then at the recorded path, so a run folder may move; the hash decides.
  names    event-number columns, group columns and the id must give exactly the text that the training used, because the
           text is hashed. A name that is a number, but no text of the training manifest, is compared by value with the
           training numbers of its column: it is rejected within 1e-6 (relative) or 1e-3 of the smallest training step of
           one of them, or within that of its half- or single-precision value. Event keys and ids may be time stamps, which are
           closer than 1e-6: for them only the 1e-3 of the smallest step counts, also around their values with 7 digits or in half or
           single precision where that form can tell the training values apart. New events come that near by chance, so they are counted: many more
           than chance gives are rejected, others are a warning and stand in not_checked. Coarser ones are rejected when a whole chunk
           consists of numbers of that type. Two whole numbers are compared exactly, and
           are rejected when they are equal and written differently (007 and 7). Fractions in a type narrower than double
           that the manifest does not confirm, floats from the size on where their type merges integers, flags, and
           infinity are rejected too. A value printed with six or fewer digits can still look like another group:
  groups   when the folds follow groups, stderr and "unknown_groups" always state how many events are in groups that the
           training did not have, with examples and the nearest training group, and how many training groups occur. For the
           training sample itself these are 0 and all; anything else there means that the group column was changed.
           When only the group is compared (compared_by), a wrong name that is itself a training group cannot be noticed; stderr
           says so, except between simulation and a run trained on data, or the reverse. Keep the training id in the sample to close this gap.
  no group a row whose group is empty or null (also nan, none, na) is the group "<null>:ID" of its own if the training manifest was made
           with --null-group-policy own-group. ID is the column that gave the ids of the training, which the sample must have. The rule
           of the manifest then gives a training event its own fold and a new event a fold like any new group. For another
           training such rows are rejected. "events_without_group" counts them.
  overlap  every event is looked up in the training manifest by its event key and by its id. A training event whose fold is
           not that of the training, because its run or event number changed, is refused with both fold rules: a model
           that has seen it would score it. An undeclared training_sample_kind gives a warning for data; between simulation
           and a run trained on data, or the reverse, equal names mean nothing and are only stated. "compared_by" names
           what was compared, and "not_checked" what could not be: no id column, ids of the run that are row numbers, or
           ids that are not the event keys when the folds follow groups.
  region   --region is required for data: control, sideband or unblinded. It is your declaration, written to the output,
           not a check. A blinded signal region is no accepted value. For data the output on stdout holds no statistics of
           the scores.
  domain   every event is compared with the training range of each feature (in single precision, as the model sees it), and
           --domain-events events, drawn at random with --domain-seed, with the full domain model of the training run.
           out_of_domain is 1 when a check fails, 0 when all checks of the run pass, and empty when the full model was not
           applied to the event or does not exist for its pattern of missing features, or a feature has no range and no
           model. domain.full_model gives the events checked and flagged by the full model: only this fraction compares
           with the 1% it flags of training-like events by construction. domain_check.models gives it for each pattern of missing
           features beside the fraction that the training run expects for its own population, with a 95% limit. domain.range_failures
           counts the events outside a range, among all events. An event with an infinite input gets no score.
  missing  the sentinels of the run become missing values, also as stored in single precision when the training did the same
           ("single_precision" in run_summary.json; an older run is followed as it was trained). The rates of missing values
           and the fractions of the folds are compared with those of the training sample; a difference above 0.02 and 3
           standard deviations gives a warning.
  labels   --status is the label of the sample ("status_label"). The labels of the training run and of the calibration file are
           "input_status_labels", on stdout and in the sidecar: nothing made from the scores is better than they say. A --status that is
           not among the labels of the training run gives a warning.
  calibration  every warning in the file of calibration.py is passed on: a map that is biased, worse than none, undecided, or judged on
           its own fit sample, and a fit sample that does not determine it. The sidecar has them as "calibration_warnings", and
           score_systematics.py repeats them for templates of the calibrated score.
  older runs of train_bdt.py lack some fields. The key forms are then taken from the manifest, the number of trees from
           the model files, and "not_checked" lists what could not be compared.

Input: --run-summary FILE of a run with the xgboost backend; --events, a table that assets/table_reader.py reads (.csv,
  .npz, .root, .parquet or a .parquet folder of parts) with the features, the key columns, or the group columns if the folds
  follow groups, and the columns to keep. For a leaf of a split ROOT branch the last part of its name will do if no other has it.
  The id is --id-column, or the column "id" if there is one, otherwise the event key; it must be unique.
Output: --out FILE.csv (id, fold, score, calibrated_score with --calibration, out_of_domain, ood_reasons, then the columns
  of --keep-columns with their values as stored; flags as 1 and 0) and FILE.csv.json with the hashes and the rule. Neither
  is ever replaced, and both appear only when every check has passed. SIGTERM and SIGINT end the run without output
  (incomplete, exit 3). A hard kill (SIGKILL, power loss) can leave hidden files .FILE.csv.<random>.part and
  .FILE.csv.json.<random>.part with a part of the scores, or a record without its CSV file: delete them.
  One JSON object on stdout with "status" and "status_label" (--status, default unvalidated).
Exit codes: 0 ok; 1 refused (a file whose hash or content does not fit the run, a sample that holds training events, events
  outside the domain with --on-out-of-domain reject); 2 bad input; 3 numpy, scipy, xgboost or a reader package missing, a
  numerical failure of the domain model, or a run ended by a signal.
Memory: the sample is read twice, in chunks of --chunk-rows. About 20 bytes per event stay in memory, and 8 more for each new
  number of every event-number or id column that is compared with the training; at the end of the first pass such a column
  needs about 41 bytes per number for a moment. The reader loads an .npz file whole.
Run: python3 <plugin root>/skills/hep-ml/scripts/apply_bdt.py --run-summary bdt_run/run_summary.json --events data.csv \\
       --sample-kind data --region sideband --keep-columns run,mass --out data_scores.csv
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
import csv
import hashlib
import heapq
import json
import math
import os
import re
import shutil
import signal
import sys
import uuid
from array import array
from collections import Counter
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "assets"), str(HERE.parents[2])]
import fold_rules  # noqa: E402
import hand_over  # noqa: E402
import table_reader  # noqa: E402
from check_split_integrity import RESERVED_KEYS, canonical_key, is_null_group  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402

FORMAT = "hep-ml-scored-sample/1"
GROUP_NAMES_ALONE = (
    "Folds follow the group names, and neither an id nor the event key was compared with the training. A wrong or rounded group name that "
    "is itself the name of a training group cannot be noticed: its events may be training events scored by a model that saw them. Keep the "
    "training id in the sample (--id-column) to close this gap.")
REGIONS = ("control", "sideband", "unblinded")
DEFAULTS = {"fold_rule": "own-fold", "on_out_of_domain": "flag", "domain_events": "10000", "domain_seed": 0,
            "chunk_rows": 100_000, "threads": 1}
FRACTION_DIFFERENCE = 0.02  # a warning needs this absolute difference and FRACTION_SIGMAS standard deviations
FRACTION_SIGMAS = 3.0
INSTALL = {"numpy": "pip install 'numpy>=2.4,<3'", "scipy": "pip install scipy",
           "xgboost": "pip install 'xgboost>=3.4,<4'  (optional extra `bdt`: pip install '.[bdt]')"}


class InputError(ValueError):
    """Bad input: exit 2."""


class Refused(Exception):
    """A check of the run or of the sample failed: exit 1, nothing is written."""

    def __init__(self, reason, **fields):
        super().__init__(reason)
        self.fields = fields


class Unfinished(Exception):
    """A missing package or a numerical failure: exit 3, nothing is written."""

    def __init__(self, status, **fields):
        super().__init__(fields.get("error"))
        self.status, self.fields = status, fields


class Interrupted(BaseException):
    """SIGTERM or SIGINT: the part files are removed on the way out. received: the signal is kept, because Python drops an exception that
    is raised while a __del__ runs, such as the one of an .npz file; the run then ends at the next chunk, or before the output appears."""
    received: list[str] = []


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input."""

    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def need(module):
    try:
        return __import__(module)
    except ImportError as exc:
        raise Unfinished("missing-dependency", error=f"{module} is not installed ({exc})", install=INSTALL[module]) from exc


def events_table(path, out) -> Path:
    """The path of the events: a file, or a folder of Parquet parts, in which the scores must not lie."""
    path = Path(path)
    if not (path.is_dir() and path.suffix.lower() == ".parquet"):
        return existing_file(path)
    folders = {path, *(q for part in table_files(path) for q in part.parents if path in q.parents)}  # with those behind links
    if not {q.resolve() for q in folders}.isdisjoint(out.resolve().parents):
        raise InputError(f"--out {out} lies in the folder {path} of the events: the scores would become a part of the table")
    return path


def table_files(path) -> list[Path]:
    """The file, or the parts of a folder that are read, also those behind links."""
    return [path] if path.is_file() else sorted(map(Path, table_reader.parquet_files(path)))


def table_state(path) -> list[tuple]:
    return [(str(p), (state := p.stat()).st_size, state.st_mtime_ns) for p in table_files(path)]


def table_digest(path) -> str:
    """The SHA-256 of a file; for a folder that of the lines "sha256:HASH  RELATIVE/PATH", sorted by path."""
    if path.is_file():
        return file_digest(path)
    return digest("".join(f"{file_digest(p)}  {p.relative_to(path).as_posix()}\n" for p in table_files(path)).encode())


def existing_file(path) -> Path:
    if not Path(path).is_file():
        raise InputError(f"no such file: {path}")
    return Path(path)


def digest(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


def file_digest(path) -> str:
    with open(path, "rb") as handle:
        return "sha256:" + hashlib.file_digest(handle, "sha256").hexdigest()


def json_object(content: bytes, name) -> dict:
    def no_number(text):
        raise ValueError(f"{text} is no JSON number")
    try:
        document = json.loads(content.decode("utf-8"), parse_constant=no_number)
    except ValueError as exc:
        raise InputError(f"{name} is not JSON: {exc}") from exc
    if not isinstance(document, dict):
        raise InputError(f"{name} must hold a JSON object")
    return document


def null_group(event_id: str) -> str:
    """The group of an event without one, as make_grouped_splits.py --null-group-policy own-group names it."""
    return f"<null>:{event_id}"


def is_list_of(text: str, count: int) -> bool:
    try:
        parts = json.loads(text)
    except ValueError:
        return False
    return isinstance(parts, list) and len(parts) == count and all(isinstance(p, str) for p in parts)


# ---------------------------------------------------------------- the training run

class TrainingRun:
    """What run_summary.json and the files it names say, checked against each other."""

    def __init__(self, path):
        self.path = existing_file(path)
        content = self.path.read_bytes()
        self.summary_hash = digest(content)
        self.summary = json_object(content, path)
        self.folder = self.path.resolve().parent
        self.not_checked: list[str] = []
        try:
            self._read()
        except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
            raise InputError(f"{path} is no run_summary.json of train_bdt.py: {type(exc).__name__}: {exc}") from exc

    def _read(self):
        summary = self.summary
        framework = str(summary.get("environment", {}).get("framework", ""))
        if framework.startswith("sklearn") or not summary.get("models"):
            raise InputError(f"the run ({framework or 'unknown backend'}) saved no models: the scikit-learn backend has no "
                             "pickle-free format; train again with backend xgboost")
        self.features, self.model_hash = list(summary["features"]), summary["model_hash"]
        self.task = summary.get("task", "classification")
        folds = summary["folds"]
        self.k, self.method, self.salt = folds["k"], folds["method"], folds.get("salt")
        by_group = f"group hash mod {self.k}"
        known = (fold_rules.number_method(self.k), fold_rules.hash_method(self.k), by_group, "manifest")
        if isinstance(self.k, bool) or not isinstance(self.k, int) or self.k < 2 or self.method not in known:
            raise InputError(f"unknown fold rule {self.method!r} with {self.k!r} folds")
        self.by_formula = self.method in known[:2]
        self.by_group_hash = self.method == by_group
        if self.by_group_hash and not isinstance(self.salt, str):
            raise InputError("the run records no salt for its group hash")
        self.fallback = fold_rules.hash_method(self.k) if self.method == "manifest" else None
        self.rows_per_fold = [int(n) for n in folds["rows_per_fold"]]
        if len(self.rows_per_fold) != self.k or len(summary["models"]) != self.k:
            raise InputError(f"{self.k} folds need as many models and row counts")
        self.group_columns, self.case_sensitive = [], True
        if not self.by_formula:
            record = summary.get("fold_group_columns")
            if not record:
                raise InputError(f"the folds follow groups ({self.method}), but the run names no fold_group_columns")
            self.group_columns, self.case_sensitive = list(record["columns"]), bool(record["case_sensitive"])
        self.sample_kind = summary.get("training_sample_kind")
        if self.sample_kind is None:
            self.not_checked.append("the run does not declare training_sample_kind: data may hold its training events")
        self.sentinels, self.single_precision = {}, False
        for step in summary.get("preprocessing") or []:
            if step["step"] != "missing-value sentinels to NaN" or not set(step["features"]) <= set(self.features):
                raise InputError(f"unknown preprocessing step {step['step']!r}")
            self.sentinels = {f: float(v) for f, v in step["features"].items()}
            self.single_precision = step.get("single_precision") is True  # the training took the other forms of a sentinel as missing, too
        self.ranges = {f: (float(lo), float(hi)) for f, (lo, hi) in summary.get("training_domain", {}).items()}
        if not set(self.features) <= set(self.ranges):
            self.not_checked.append(f"no training range for {sorted(set(self.features) - set(self.ranges))}")
        self.missing_rates = summary.get("missing_rates")
        if self.missing_rates is None:
            self.not_checked.append("the run records no missing_rates: the rates of missing values are not compared")
        record = summary.get("id_column")
        if record is not None and not (isinstance(record, dict) and record.get("kind") in ("column", "event-key", "row-number")
                                       and isinstance(record.get("name"), str if record["kind"] == "column" else (str, type(None)))):
            raise InputError(f"id_column: need a kind and, for the kind column, a name, not {record}")
        self.id_kind, self.id_name = (record["kind"], record.get("name")) if record else (None, None)  # what the ids of the manifest are
        self.files: dict[str, str] = {}
        self._read_models()
        self._read_manifest()
        self._read_domain_models()

    def _candidates(self, recorded):
        """Paths of a set of files: all next to the summary, then all where the run wrote them."""
        for paths in ([self.folder / Path(p).name for p in recorded], [Path(p) for p in recorded]):
            if all(p.is_file() for p in paths):
                yield paths

    def _checked_files(self, recorded, expected, what) -> list[bytes]:
        found = []
        for paths in self._candidates(recorded):
            contents = [p.read_bytes() for p in paths]
            found += [str(p) for p in paths]
            if digest(b"".join(contents)) == expected:
                self.files.update({p.name: str(p) for p in paths})
                return contents
        if not found:
            raise InputError(f"{what}: {[Path(p).name for p in recorded]} not found next to {self.path} or at the recorded path")
        raise Refused(f"{what}: the hash of {sorted(set(found))} is not the recorded {expected}; the files are not those "
                      "of this run")

    def _read_models(self):
        xgboost = need("xgboost")
        contents = self._checked_files(self.summary["models"], self.model_hash, "models")
        self.boosters, self.objectives = [], set()
        for k, content in enumerate(contents):
            booster = xgboost.Booster()
            try:
                booster.load_model(bytearray(content))
            except xgboost.core.XGBoostError as exc:
                raise InputError(f"the model of fold {k} cannot be read: {str(exc).splitlines()[0]}") from exc
            if booster.feature_names != self.features:
                raise Refused(f"the model of fold {k} has the features {booster.feature_names}, the run summary {self.features}")
            self.boosters.append(booster)
            self.objectives.add(json.loads(booster.save_config())["learner"]["objective"]["name"])
        if len(self.objectives) != 1:
            raise Refused(f"the fold models have different objectives {sorted(self.objectives)}")
        grown = [b.num_boosted_rounds() for b in self.boosters]
        self.rounds = self.summary.get("rounds_per_fold")
        if self.rounds is None:
            best = [b.attr("best_iteration") for b in self.boosters]
            self.rounds = [n if b is None else int(b) + 1 for n, b in zip(grown, best)]
            self.not_checked.append("the run records no rounds_per_fold: the number of trees is that of the model files")
        if len(self.rounds) != self.k or not all(isinstance(r, int) and 1 <= r <= n for r, n in zip(self.rounds, grown)):
            raise Refused(f"rounds_per_fold {self.rounds} does not fit models with {grown} rounds")

    def _read_manifest(self):
        recorded = self.summary["split_manifest"]
        expected = "sha256:" + self.summary["split_manifest_sha256"].removeprefix("sha256:")
        self.manifest_hash = expected
        manifest = json_object(self._checked_files([recorded], expected, "training manifest")[0], recorded)
        names = [f"fold{k}" for k in range(self.k)]
        if sorted(set(manifest) - RESERVED_KEYS) != sorted(names) or not isinstance(manifest.get("groups"), dict):
            raise InputError(f"the training manifest needs the splits {names} and their groups")
        groups = manifest["groups"]
        self.training_ids: dict[str, int] = {}  # normalized id -> fold
        self.training_groups: dict[str, int] = {}  # event key (folds by formula) or text of the group -> fold
        self.null_groups: set[str] = set()  # those of events without a group, which are groups of their own
        events, texts, folds = [], [], []
        for k, name in enumerate(names):
            for event in manifest[name]:
                if str(event) not in groups:
                    raise InputError(f"the training manifest names no group for {event!r}")
                events.append(canonical_key(event, self.case_sensitive))
                self.training_ids[events[-1]] = k
                texts.append(groups[str(event)])
                folds.append(k)
        if self.by_formula:
            self._read_key_columns(texts)
            texts = self._recorded_keys(texts)
        else:
            columns, forms = self.summary["folds"].get("key_columns"), self.summary["folds"].get("key_forms")
            if self.method == "manifest" and not (columns and forms):
                raise InputError("the run records no key columns: events of new groups would have no fold")
            self.key_columns, self.key_forms = list(columns or []), [(forms or {}).get(c) for c in columns or []]
            texts = [canonical_key(t, self.case_sensitive) for t in texts]
            self.null_groups = {t for e, t in zip(events, texts) if t == null_group(e)}
        for text, k in zip(texts, folds):
            if self.training_groups.setdefault(text, k) != k:
                raise Refused(f"the training manifest has {text!r} in fold {self.training_groups[text]} and in fold {k}")
        self.named_groups = [g for g in self.training_groups if g not in self.null_groups]
        if len(self.group_columns) > 1 and (odd := [g for g in self.named_groups if not is_list_of(g, len(self.group_columns))]):
            raise InputError(f"the training manifest has the group {odd[0]!r}, which is no list of {len(self.group_columns)} names, one for each "
                             f"of {self.group_columns}")
        if self.by_formula:
            wrong = self._formula_mismatch()
        else:
            wrong = [g for g, k in self.training_groups.items()
                     if self.by_group_hash and fold_rules.group_fold(g, self.salt, self.k) != k]
        self._judge_training_ids(events, texts)
        if wrong:
            raise Refused(f"the recorded fold rule ({self.method}) does not give the folds of the training manifest, for "
                          f"example for {wrong[0]!r}; new events cannot be assigned. Train again with the present train_bdt.py")

    def _judge_training_ids(self, events, texts):
        """Which of its two names, id and event key, a new event can be looked up by in the manifest."""
        ids_are_the_keys = self.by_formula and events == [canonical_key(t, self.case_sensitive) for t in texts]
        if self.id_kind is None:
            self.not_checked.append("the run does not record what the ids of its manifest are (id_column); judged from their form")
            self.ids_are_rows = not ids_are_the_keys and set(events) == {str(i) for i in range(len(events))}
            can_be_keys = True
        else:
            self.ids_are_rows = self.id_kind == "row-number"
            can_be_keys = self.id_kind == "event-key" or self.key_columns == [self.id_name]
        # with folds from the key, the manifest holds the key of every event; otherwise only its ids can be event keys
        self.ids_can_be_keys = can_be_keys and not self.by_formula and bool(self.key_columns) and all(map(self._is_key, events))
        self.look_up_ids = not self.ids_are_rows or self.id_kind is None and not self.by_formula  # in doubt, for a warning
        if self.ids_are_rows:
            self.not_checked.append("the ids of the training manifest are row numbers" + (
                "" if self.id_kind else ", as it seems from the values 0 to n-1") + ": an equal id does not show that an event was in "
                "the training sample")
        if not self.by_formula and not self.ids_can_be_keys:
            self.not_checked.append("the training manifest holds no event keys: a training event whose group changed can be recognized by "
                                    "its id only")
        elif not self.by_formula and self.id_kind is None and len(self.key_columns) == 1:
            self.not_checked.append(f"whether the ids of the manifest are values of {self.key_columns[0]!r} is not known: event key and id "
                                    "are both compared with them, but the key shows a training event whose group changed only if they are")

    def _is_key(self, name) -> bool:
        parts = [name]
        if len(self.key_columns) > 1:
            try:
                parts = json.loads(name)
            except ValueError:
                return False
            if not isinstance(parts, list) or len(parts) != len(self.key_columns):
                return False
        try:
            for part, form in zip(parts, self.key_forms, strict=True):
                fold_rules.keys_in_form([part], form)
        except ValueError:
            return False
        return True

    def _read_key_columns(self, keys):
        """Key columns and their forms: recorded, or for an older run from the grouping key and the keys themselves."""
        folds = self.summary["folds"]
        if folds.get("key_columns") and folds.get("key_forms"):
            self.key_columns = list(folds["key_columns"])
            self.key_forms = [folds["key_forms"][c] for c in self.key_columns]
            return
        name = self.summary["grouping_key"]
        self.key_columns = [name]
        parts = [[key] for key in keys]
        if "+" in name:
            try:
                lists = [json.loads(key) for key in keys]
            except ValueError:
                lists = []
            if lists and all(isinstance(p, list) and len(p) == len(name.split("+")) for p in lists):
                self.key_columns, parts = name.split("+"), lists
        self.key_forms = []
        for column, values in zip(self.key_columns, zip(*parts)):
            forms = {fold_rules.key_form([v])[0] for v in set(values)}
            if len(forms) > 1:
                raise Refused(f"the run records no form for the key column {column!r}, and its keys mix integers and other text; "
                              "train again with the present train_bdt.py")
            self.key_forms += forms
        self.not_checked.append(f"the run records no key columns and forms: {dict(zip(self.key_columns, self.key_forms))} is "
                                "taken from its grouping_key and manifest")

    def _recorded_keys(self, keys):
        """The keys of the manifest in the recorded forms, so that they compare equal with those of a new sample."""
        parts = [[key] for key in keys] if len(self.key_columns) == 1 else [json.loads(key) for key in keys]
        columns = [fold_rules.keys_in_form(c, f) for c, f in zip(zip(*parts, strict=True), self.key_forms, strict=True)]
        return [fold_rules.event_key(p) for p in zip(*columns)]

    def _formula_mismatch(self):
        numbers = self.method == fold_rules.number_method(self.k)
        wrong = []
        for key, k in self.training_groups.items():
            value = fold_rules.event_number(key) if numbers else key
            if value is None or fold_rules.event_fold(value, self.k) != k:
                wrong.append(key)
        return wrong

    def _read_domain_models(self):
        self.domain_models, self.expected_flags = None, {}  # by pattern of missing features
        records = self.summary.get("domain_models")
        if records is None:
            self.not_checked.append("the run stores no domain models: events are compared with the training ranges only")
            return
        need("scipy")
        from check_surrogate_domain import DomainModel
        self.domain_models = {}
        for record in records:
            content = self._checked_files([record["file"]], record["sha256"], "domain model")[0]
            model = DomainModel.from_dict(json_object(content, record["file"]))
            if list(record["features"]) != [f for f in self.features if f not in record["missing_features"]] \
                    or model.d != len(record["features"]):
                raise InputError(f"the domain model {record['file']} does not fit the features")
            self.domain_models[tuple(record["missing_features"])] = model
            expected = record.get("flagged_fraction") or {}
            self.expected_flags[tuple(record["missing_features"])] = {n: expected.get(n) for n in ("expected_at_most", "limit_95")}


# ---------------------------------------------------------------- calibration

class CalibrationMap:
    """The map of a calibration.py file: the prior shift first, then temperature, Platt or isotonic."""

    def __init__(self, path, run, warnings):
        content = existing_file(path).read_bytes()
        document = json_object(content, path)
        block = document.get("calibration")
        if not isinstance(block, dict) or not isinstance(block.get("params"), dict) or block.get("classes"):
            raise InputError(f"{path} holds no two-class calibration of calibration.py")
        if run.objectives != {"binary:logistic"}:
            raise InputError("a calibration applies to the class probability of a classifier only")
        made_for = document.get("model_hash")
        if made_for is None:
            warnings.append(f"{path} does not name the model it was made for (no model_hash): this cannot be checked")
        elif made_for != run.model_hash:
            raise Refused(f"{path} was made for the model {made_for}, not for {run.model_hash}")
        warnings += hand_over.calibration_warnings(path, document)
        self.warnings, self.labels = hand_over.calibration_warnings(None, document), hand_over.calibration_labels(document)
        import calibration
        method, params = block.get("method"), block["params"]
        try:
            self.shift = math.log(float((document.get("prior_shift") or {}).get("prior_ratio_change") or 1.0))
            numbers = [float(v) for key in {"temperature": ("temperature",), "platt": ("a", "b")}.get(method, ())
                       for v in (params[key],)]
            if method == "temperature" and numbers[0] > 0:
                self.apply = lambda z: calibration.apply_temperature(z, numbers[0])
            elif method == "platt":
                self.apply = lambda z: calibration.apply_platt(z, *numbers)
            elif method == "isotonic":
                knots = calibration.IsotonicMap(params["x"], params["y"])
                numbers = [*knots.x.tolist(), *knots.y.tolist()]
                if len(knots.x) == 0 or len(knots.x) != len(knots.y) or sorted(knots.x.tolist()) != knots.x.tolist():
                    raise ValueError("the knots do not fit")
                self.apply = lambda z: knots(calibration.sigmoid(z))
            else:
                raise ValueError(f"unknown method {method!r}")
            if not all(math.isfinite(v) for v in (*numbers, self.shift)):
                raise ValueError("a parameter is not finite")
        except (KeyError, TypeError, ValueError) as exc:
            raise InputError(f"{path}: the calibration cannot be used: {type(exc).__name__}: {exc}") from exc
        self.logit = calibration.logit
        self.record = {"sha256": digest(content), "method": method}

    def __call__(self, scores):
        return self.apply(self.logit(scores) + self.shift)


# ---------------------------------------------------------------- the sample

def is_reserved(name: str) -> bool:
    return name in ("id", "fold", "score", "calibrated_score", "out_of_domain", "ood_reasons") \
        or name.startswith(("score_", "calibrated_score_"))


def stored_text(value) -> str:
    """A stored value as a CSV cell: text as it is, flags as 1 and 0, numbers so that they can be read back exactly."""
    return value if isinstance(value, str) else repr(int(value) if isinstance(value, bool) else value)


NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d{1,3})?", re.ASCII | re.IGNORECASE)
NO_NUMBER = re.compile(r"[+-]?(?:inf|infinity|nan)", re.IGNORECASE)
NAME_TOLERANCE = 1e-6  # relative: single precision (6e-8) and printing with 7 digits (5e-7) stay below it
NARROW_TYPES = ("float32", "float16")
REACH = 500  # half a step in units of its tolerance: the surroundings that tell how many near misses chance gives
CHANCE = 1e-4  # near misses among names of events are refused only when chance gives as many with a smaller probability
STEP_TOLERANCE = 1e-3  # of the smallest step between training numbers: rounding noise of values near zero
NAME_REMEDY = ("If it is the training value, store it as in the training table: as text, as an integer or in double precision. If it is "
               "another group or event, give it a name that is not a number near a training number, such as 'g6.10', in all samples alike")


def number_of(text):
    """The number a text names: an int for a whole number (exact), a float for a fraction, None for any other text."""
    if len(text) > 4000 or not NUMBER.fullmatch(text):
        return None
    exact = Decimal(text)
    if exact == exact.to_integral_value():
        return int(exact)
    return float(text) if math.isfinite(float(text)) else None


def binomial_tail(least: int, trials: int, share: float) -> float:
    """Probability of at least this many successes; 1 when no more than the mean, where the exact value does not matter."""
    if least <= trials * share:
        return 1.0
    term = math.exp(math.lgamma(trials + 1) - math.lgamma(least + 1) - math.lgamma(trials - least + 1)
                    + least * math.log(share) + (trials - least) * math.log1p(-share))
    total = 0.0
    for successes in range(least, trials + 1):  # above the mean each term is smaller than the one before
        total += term
        term *= (trials - successes) / (successes + 1) * share / (1 - share)
        if term <= 1e-12 * total:
            break
    return min(total, 1.0)


class KnownTexts:
    """The texts of one column in the training manifest, and the search for a number that is one of them but written otherwise.
    events: the names of events, which can be closer to each other than NAME_TOLERANCE (time stamps). Then only the smallest training
    step sets the tolerance, the values in a rounded form count only if this form can tell the training numbers apart, and only an
    equal number is found one by one. Near ones also occur by chance among many events: near_misses counts them."""

    def __init__(self, texts, events=False):
        self.texts, self.events = set(texts), events
        self._read = False
        self._unknown: list = []  # numbers of the sample that are no training text, as arrays
        self._unknown_rows = 0

    def _read_numbers(self):
        """Sorted numbers with their texts: fractions and what a narrower type makes of them, and the same with the whole numbers."""
        import numpy as np
        self._read = True
        self._other_spelling, whole, self.fractions = {}, [], []
        for text in self.texts:
            number = number_of(text)
            if isinstance(number, int):
                if str(number) != text:
                    self._other_spelling[number] = text
                if number.bit_length() <= 1000:
                    whole.append((float(number), text))
            elif number is not None:
                self.fractions.append((number, text))
        steps = np.diff(np.unique([number for number, _ in whole + self.fractions]))
        self._step = STEP_TOLERANCE * float(steps.min()) if len(steps) else NAME_TOLERANCE
        self._relative = 0.0 if self.events and len(steps) else NAME_TOLERANCE
        coarsest = float(steps.min()) if self.events and len(steps) else math.inf
        self._equal = dict(whole + self.fractions)
        near = list(self.fractions)
        for number, text in self.fractions:
            forms = []  # (value, spacing of the form there)
            if self.events and number:  # groups: within NAME_TOLERANCE
                forms.append((float(f"{number:.7g}"), 10.0 ** (math.floor(math.log10(abs(number))) - 6)))
            for kind in (np.float32, np.float16):
                with np.errstate(over="ignore", under="ignore", invalid="ignore"):
                    narrow = kind(number)
                    spacing = abs(float(np.spacing(narrow)))
                forms.append((float(narrow), spacing))
                if float(narrow) == number:  # the training itself read this type: also the short decimal form of the value
                    forms.append((float(str(narrow)), spacing))
            near += [(form, text) for form, spacing in forms if not spacing > coarsest]
        self._near_fractions = sorted(pair for pair in near if math.isfinite(pair[0]))
        self._near = sorted(self._near_fractions + whole)

    def other_text(self, text):
        """The training text of the same number, up to rounding, for a text that the manifest does not hold."""
        number = None if text in self.texts else number_of(text)
        if number is None:
            return None
        if not self._read:
            self._read_numbers()
        if isinstance(number, int):  # neighboring event numbers are not near each other: whole numbers are compared exactly
            same = str(number) if str(number) in self.texts else self._other_spelling.get(number)
            if same is not None or number.bit_length() > 1000:
                return same
            pairs = self._near_fractions
        else:
            pairs = self._near
        if self.events:
            return self._equal.get(float(number)) if isinstance(number, float) else None
        place = bisect.bisect_left(pairs, (float(number), ""))
        for near, same in pairs[max(place - 1, 0):place + 1]:
            if abs(near - number) <= max(self._relative * abs(near), self._step):
                return same
        return None

    def add_unknown(self, counted):
        """Remembers the numbers of one chunk that name no training event. counted: (text, rows with it)."""
        import numpy as np
        numbers = []
        for text, rows in counted:
            if text not in self.texts and (number := number_of(text)) is not None:
                numbers.append(number)
                self._unknown_rows += rows
        for kind in (int, float):  # whole numbers are near a fraction only
            found = [float(n) for n in numbers if isinstance(n, kind) and abs(n) < 1e300]
            if found:
                self._unknown.append((kind is int, np.array(found)))

    def near_misses(self) -> dict | None:
        """Names of the sample that are nearly a training number: how many, how many chance gives, and whether that explains them.

        A new event lies within the tolerance t of a training number now and then. Two estimates of how often, each from the sample:
        1. Beside: the numbers between t and half a step (500 t) from a training number. No other training number is there, so with a
           density that is even over one step, a share of 1/500 of all numbers within half a step is within t. Runs and spills do not matter.
        2. Among themselves: how often new names are within t of each other. If new and training events come from one process, m new and n
           training names have 2 n m near pairs across for every m^2 + n^2 within the two samples (none within the training, by the
           choice of t). This covers events in bursts, which are closer than chance. If the new names are stored more coarsely (ms, whole
           seconds), events of one burst share a name, so repetitions count, too; not if most new names are near misses, as in a copy.
        "clear" needs both to give a probability below CHANCE; one near miss is never clear."""
        import numpy as np
        if not self._unknown:
            return None
        if not self._read:
            self._read_numbers()
        texts, examples, beside, inside = set(), [], 0, 0
        everything = np.unique(np.concatenate([numbers for _, numbers in self._unknown]))
        for whole, pairs in ((True, self._near_fractions), (False, self._near)):
            chosen = [numbers for is_whole, numbers in self._unknown if is_whole == whole]
            if not chosen or not pairs:
                continue
            numbers, centres = np.unique(np.concatenate(chosen)), np.array([number for number, _ in pairs])
            tolerance = np.maximum(self._relative * np.abs(centres), self._step)
            (first, last), (left, right) = ((np.searchsorted(numbers, centres - width, "left"), np.searchsorted(numbers, centres + width, "right"))
                                            for width in (tolerance, tolerance * REACH))
            inside += int((last - first).sum())
            beside += int((right - left - (last - first)).sum())
            for place in np.flatnonzero(last > first).tolist():
                texts.add(pairs[place][1])
                if len(examples) < 3:
                    examples.append((float(numbers[first[place]]), pairs[place][1]))
        if not texts:
            return None
        centres = np.array([number for number, _ in self._near])
        places = 1 + int((np.diff(centres) > self._step).sum())
        among = int((np.diff(everything) <= self._step).sum())
        if 2 * inside < len(everything):
            among += self._unknown_rows - len(everything)
        odds = 2 * places * len(everything) / (len(everything) ** 2 + places ** 2)
        count = len(texts)
        clear = (binomial_tail(count, count + beside, 1 / REACH) < CHANCE and binomial_tail(count, count + among, odds / (1 + odds)) < CHANCE)
        return {"names": count, "by_chance": max(beside / (REACH - 1), among * odds), "clear": clear, "examples": examples}

    def has_fractions(self) -> bool:
        if not self._read:
            self._read_numbers()
        return bool(self.fractions)

    def rounded(self, kind):
        """Number in the narrower type -> training text, for the fractions of the manifest."""
        import numpy as np
        if not self._read:
            self._read_numbers()
        with np.errstate(over="ignore", under="ignore"):
            return {float(kind(number)): text for number, text in self.fractions}


class NameColumn:
    """One column that enters a hash or a comparison of names, checked chunk by chunk.
    known: KnownTexts, or None when no manifest can confirm a value. nullable: an empty cell is an event without a group."""

    def __init__(self, name, text_of, known, nullable=False):
        self.name, self.text_of, self.known, self.nullable = name, text_of, known, nullable
        self.numbers: set[float] = set()  # distinct numbers, as long as all of them exist in half precision
        self.only_half = known is not None

    def check(self, path, values):
        import numpy as np
        known, where = self.known, f"{path}: column {self.name!r}"
        rows = dict(zip(*(found.tolist() for found in np.unique(values, return_counts=True))))
        texts = {value: self.text_of(value) for value in rows if not (self.nullable and is_null_group(value))}
        for value, text in texts.items():
            if NO_NUMBER.fullmatch(text) and not (known and text in known.texts):
                raise InputError(f"{where} holds {value!r}, which names no event or group")
        if values.dtype.kind == "f" and values.dtype.itemsize < 8:
            rounded = known.rounded(values.dtype.type) if known else {}
            fractions = any(not value.is_integer() for value in texts)
            for value, text in texts.items():
                if fractions and (known is None or text not in known.texts) or rounded.get(value, text) != text:
                    raise InputError(f"{where} of type {values.dtype} holds {value!r}"
                                     + (f", in the training {rounded[value]!r}" if value in rounded else "")
                                     + ": fractions of this type have another text than in the training, so another fold. Store the "
                                     "column as text or in double precision, with the values of the training table; a group that is "
                                     "really new is accepted in double precision")
        if known is None:
            return
        for value, text in texts.items():
            other = known.other_text(text)
            if other is not None:
                raise InputError(f"{where} holds {value!r}, which is no text of the training manifest but the same number, up to "
                                 f"rounding, as its {other!r}: another text gives another fold, or hides a training event. {NAME_REMEDY}")
        if known.events:
            self._refuse_rounded_events(where, texts)
            known.add_unknown((text, rows[value]) for value, text in texts.items())
        self._watch_half_precision(texts.values())

    def _refuse_rounded_events(self, where, texts):
        """Names of events that are all numbers of a narrower type, one of them a rounded training number. A single one says nothing:
        among many time stamps some are multiples of 128 s."""
        import numpy as np
        for kind in map(np.dtype, NARROW_TYPES) if self.known.has_fractions() else ():
            with np.errstate(over="ignore", under="ignore"):
                if any(number is None or abs(number) > float(np.finfo(kind).max) or float(kind.type(number)) != number
                       for number in map(number_of, texts.values())):
                    continue
            rounded = self.known.rounded(kind.type)
            for value, text in texts.items():
                same = rounded.get(float(number_of(text)))
                if same is not None and same != text and text not in self.known.texts:
                    raise InputError(f"{where} holds {value!r}, the training value {same!r} rounded to {kind}, and only numbers of this type: "
                                     f"another text gives another fold, or hides a training event. {NAME_REMEDY}")

    def _watch_half_precision(self, texts):
        """Half precision merges fractions into other training numbers (1000.01 into 1000), which then have a known text."""
        import numpy as np
        for text in texts if self.only_half else ():
            number = number_of(text)
            if number is not None:
                with np.errstate(over="ignore", under="ignore"):
                    self.only_half = abs(number) < 65504 and float(np.float16(number)) == number
                if not self.only_half:
                    self.numbers.clear()
                    return
                self.numbers.add(float(number))

    def merged(self):
        """(training text, number it became) when the column looks rounded to half precision, or None."""
        import numpy as np
        if not self.only_half or not self.numbers:
            return None
        lost = {n: t for n, t in self.known.rounded(np.float16).items() if n in self.numbers and number_of(t) != n}
        if not lost:
            return None
        number, text = next(iter(lost.items()))
        return text, number


def check_exact_numbers(path, name, values):
    """A float column names events or groups only below the precision limit of its own type: 2^24 in single precision."""
    import numpy as np
    if values.dtype.kind == "b":
        raise InputError(f"{path}: column {name!r} holds flags, which name no event or group")
    if values.dtype.kind == "f":
        limit = 2.0 ** (np.finfo(values.dtype).nmant + 1)
        if (np.abs(values) >= limit).any():
            raise InputError(f"{path}: column {name!r} of type {values.dtype} holds values of {limit:.0f} or more, where this type no "
                             "longer tells neighboring numbers apart: the event is not known. Write the column as integers")


def chunks(path, columns, stored, args, names=(), groups=()):
    """Chunks of the table with the row number of the first row; every column has one value per row. names: the columns
    that name an event or a group. groups: those in which a null is an empty cell."""
    first = 0
    for chunk in table_reader.iter_table(path, columns, as_stored=[c for c in columns if c in stored],
                                         chunk_rows=args.chunk_rows, tree=args.tree, nulls_allowed=groups):
        end_if_interrupted()
        for name, values in chunk.items():
            if values.ndim != 1 or values.dtype.kind == "O":
                raise InputError(f"{path}: column {name!r} has more than one value per row")
            if name in stored and values.dtype.kind == "f" and values.dtype.itemsize > 8:
                raise InputError(f"{path}: column {name!r} has the type {values.dtype}; write it in double precision")
            if name in names:
                check_exact_numbers(path, name, values)
        yield first, chunk
        first += len(chunk[columns[0]])


class Sample:
    """First pass over the sample: ids, folds and all checks that need no feature. Nothing is written before it ends."""

    def __init__(self, run, args, header):
        self.run, self.args = run, args
        self.id_column = args.id_column or ("id" if "id" in header else None)
        needs_key = run.by_formula or run.fallback is not None or self.id_column is None
        absent = [c for c in run.key_columns if c not in header]
        self.key_columns = run.key_columns if needs_key or run.ids_can_be_keys and not absent else []
        if self.id_column is None and not self.key_columns:
            raise InputError("the table has no column 'id': name the id with --id-column")
        self.look_up_key = run.ids_can_be_keys and bool(self.key_columns)
        self.training_id = run.id_name if run.id_name in header else self.id_column  # the column compared with the manifest
        self.look_up_id = self.training_id is not None and run.look_up_ids
        self.compared_by = ([] if run.by_formula else ["group"]) + (["event key"] if run.by_formula or self.look_up_key else []) \
            + (["id"] if self.look_up_id else [])
        self.names_alone = self.compared_by == ["group"] and {args.sample_kind, run.sample_kind} != {"simulation", "data"}
        self.not_checked = [GROUP_NAMES_ALONE] if self.names_alone else []
        self.null_events = self.null_training_events = 0
        if run.look_up_ids and run.id_name and run.id_name not in header:
            self.not_checked.append(f"the table lacks the column {run.id_name!r}, which gave the ids of the training: "
                                    + (f"{self.id_column!r} is compared with them" if self.id_column else "events are not looked up by id"))
        elif self.training_id is None and run.look_up_ids:
            self.not_checked.append("the sample has no id column: a training event whose event key changed cannot be recognized; "
                                    "name the column that holds the ids of the training with --id-column")
        if run.ids_can_be_keys and not self.key_columns:
            self.not_checked.append(f"the table lacks the key column(s) {absent}: training events are looked up by group and id only")
        self.columns = list(dict.fromkeys([*self.key_columns, *run.group_columns, *filter(None, [self.id_column, self.training_id])]))
        self.names = self._name_columns()
        self.folds, self.id_hashes = array("i"), array("q")
        self.rows = self.fallback_rows = self.training_events = self.moved_events = 0
        self.unknown_groups, self.known_groups = Counter(), set()
        self.uncertain_events = 0  # equal to an id that may be a row number
        self.moved: dict[str, list] = {}  # "event key" or "id" -> names of events with another fold than in training
        self.group_cache: dict[tuple, str] = {}
        for first, chunk in chunks(args.events, self.columns, self.columns, args, self.columns, run.group_columns):
            try:
                self._add({name: values.tolist() for name, values in chunk.items()})
                for column in self.names:
                    column.check(args.events, chunk[column.name])
            except InputError:
                raise
            except ValueError as exc:
                raise InputError(f"{args.events}, chunk that starts after row {first}: {exc}") from exc
        self._check_unique()
        self.merged = self._check_merged_names()
        self.near_misses = self._check_near_misses()

    def _check_merged_names(self) -> list[str]:
        found = []
        for column in self.names:
            merged = column.merged()
            if merged is None:
                continue
            text, number = merged
            reason = (f"column {column.name!r}: all its numbers exist in half precision, where the training value {text!r} becomes "
                      f"{number!r}; events of that value may stand under another name")
            if not (self.look_up_id or self.look_up_key):
                raise InputError(f"{self.args.events}: {reason}. Store the values of the training table, or name an id column "
                                 "(--id-column), which shows whether training events are concerned")
            found.append(reason)
        return found

    def _check_near_misses(self) -> list[str]:
        """Names of events that are nearly training names: refused when chance does not explain them, otherwise stated."""
        found, opposed = {}, {self.args.sample_kind, self.run.sample_kind} == {"simulation", "data"}
        for column in self.names:
            near = column.known.near_misses() if column.known is not None and column.known.events else None
            if near is None:
                continue
            shown = ", ".join(f"{number!r} beside {text!r}" for number, text in near["examples"])
            reason = (f"column {column.name!r}: {near['names']} training value(s) have a number of the sample beside them that differs by at most "
                      f"rounding noise ({shown}); by chance about {near['by_chance']:.2g} are expected")
            if near["clear"] and not opposed:
                raise InputError(f"{self.args.events}: {reason}. Such names have another text than in the training, which gives another fold, "
                                 f"or hides a training event. {NAME_REMEDY}")
            found[column.name] = reason + ("; not refused, because the sample is " + f"{self.args.sample_kind} and the run was trained on "
                                           f"{self.run.sample_kind}" if opposed else
                                           ". That is no proof of an error; if they are training events with a changed name, they were not "
                                           "recognized, and a model that saw them may score them")
        return list(found.values())

    def unknown_group_report(self) -> dict | None:
        """Events in groups that the training did not have: the check that depends on no rule about names."""
        if self.run.by_formula:
            return None
        events = sum(self.unknown_groups.values())
        examples = heapq.nlargest(5, self.unknown_groups, key=self.unknown_groups.get)
        return {"events": events, "share": events / self.rows if self.rows else None, "groups": len(self.unknown_groups),
                "training_groups_found": len(self.known_groups), "training_groups": len(self.run.named_groups),
                "examples": [{"group": g, "nearest_training_group": nearest_group(g, self.run.named_groups)} for g in examples]}

    def null_group_report(self) -> dict | None:
        """Events without a group, which are groups of their own by the rule of the training manifest."""
        if self.run.by_formula:
            return None
        return {"events": self.null_events, "in_training": self.null_training_events, "named_by": self.run.id_name if self.null_events else None}

    def _name_columns(self):
        """A NameColumn for every column that enters a hash or a comparison."""
        run = self.run

        def normal(text):
            return canonical_key(text, run.case_sensitive)

        def parts(texts, columns):
            return zip(*(json.loads(t) for t in texts)) if len(columns) > 1 else [texts]
        found = []
        if self.key_columns:
            keys = run.training_groups if run.by_formula else run.training_ids if run.ids_can_be_keys else None
            known = [None] * len(self.key_columns) if keys is None else [KnownTexts(p, events=True) for p in parts(keys, self.key_columns)]
            for name, form, texts in zip(self.key_columns, run.key_forms, known):
                found.append(NameColumn(name, lambda v, form=form: normal(fold_rules.keys_in_form([v], form)[0]), texts,
                                        nullable=name in run.group_columns))
        if run.group_columns:
            for name, texts in zip(run.group_columns, parts(run.named_groups, run.group_columns)):
                found.append(NameColumn(name, normal, KnownTexts(texts), nullable=True))
        for name in filter(None, dict.fromkeys([self.id_column, self.training_id])):
            compared = self.look_up_id and name == self.training_id
            found.append(NameColumn(name, normal, KnownTexts(run.training_ids, events=True) if compared else None))
        return found

    def _keys(self, cells):
        run, columns = self.run, []
        for name, form in zip(self.key_columns, run.key_forms, strict=True):
            values = cells[name]
            if name in run.group_columns and any(map(is_null_group, values)):  # one text for whatever the format writes for a null
                columns.append(["" if is_null_group(v) else fold_rules.keys_in_form([v], form)[0] for v in values])
            else:
                columns.append(fold_rules.keys_in_form(values, form))
        return [fold_rules.event_key(p) for p in zip(*columns)]

    def _group_of_its_own(self, cells, row, values) -> str:
        """The group of an event without one. Its name holds the id, so that a training event gets the fold it had."""
        run, what = self.run, f"a row has no group: {dict(zip(self.run.group_columns, values))}"
        if not run.null_groups:
            raise InputError(f"{what}. No event of the training was without a group (the manifest was made with --null-group-policy drop, or "
                             "there were none), so there is no fold for it. Leave such events out here as well, give them their group, or train "
                             "with a manifest made with --null-group-policy own-group")
        if run.id_kind != "column" or run.id_name not in cells:
            raise InputError(f"{what}. In the training such an event was a group of its own, named by its id"
                             + (f" in the column {run.id_name!r}, which this table lacks: without it a training event would get the fold of "
                                "another model. Add this column with the ids as in the training; for events that were not in the training any "
                                "unique id will do" if run.id_kind == "column" else
                                ", but the run does not record which column that was: train again with the present train_bdt.py")
                             + ", or leave the events without a group out")
        return null_group(canonical_key(cells[run.id_name][row], run.case_sensitive))

    def _groups(self, cells):
        texts = []
        for row, values in enumerate(zip(*(cells[c] for c in self.run.group_columns))):
            place = tuple((type(v), v) for v in values)
            if place not in self.group_cache:
                if any(map(is_null_group, values)):
                    texts.append(self._group_of_its_own(cells, row, values))
                    self.null_events += 1
                    self.null_training_events += texts[-1] in self.run.null_groups
                    self.null_names.add(texts[-1])
                    continue
                parts = [canonical_key(v, self.run.case_sensitive) for v in values]
                self.group_cache[place] = parts[0] if len(parts) == 1 else json.dumps(parts)
            texts.append(self.group_cache[place])
        return texts

    def ids(self, cells):
        return [stored_text(v) for v in cells[self.id_column]] if self.id_column else self._keys(cells)

    def _add(self, cells):
        run = self.run
        ids = self.ids(cells)
        if any(not i.strip() for i in ids):
            raise InputError("an id is empty")
        if run.by_formula:
            assigned = fold_rules.assign_event_folds([cells[c] for c in self.key_columns], run.k, run.key_forms, run.method)
            groups, folds = assigned["keys"], assigned["folds"]
        else:
            self.null_names = set()  # of this chunk
            groups = self._groups(cells)
            self.unknown_groups.update(g for g in groups if g not in run.training_groups and g not in self.null_names)
            self.known_groups.update(g for g in groups if g in run.training_groups and g not in run.null_groups)
            if run.by_group_hash:
                folds = [fold_rules.group_fold(g, run.salt, run.k) for g in groups]
            else:
                folds = [run.training_groups.get(g) for g in groups]
                if None in folds:
                    keys = self._keys(cells)
                    self.fallback_rows += folds.count(None)
                    folds = [fold_rules.event_fold(key, run.k) if k is None else k for key, k in zip(keys, folds)]
        # an event has two names, its key and its id; either one can show that it was in the training sample
        lookups = {}
        if self.look_up_key:
            lookups["event key"] = self._keys(cells)
        if self.look_up_id:
            lookups["id"] = [stored_text(v) for v in cells[self.training_id]]
        for row, (group, k) in enumerate(zip(groups, folds)):
            trained = {kind: run.training_ids.get(canonical_key(names[row], run.case_sensitive)) for kind, names in lookups.items()}
            matched = any(fold is not None for fold in trained.values())
            if group in run.training_groups or matched and not run.ids_are_rows:
                self.training_events += 1
            if matched and run.ids_are_rows:
                self.uncertain_events += 1
            moved = [kind for kind, fold in trained.items() if fold is not None and fold != k]
            self.moved_events += bool(moved)
            for kind in moved:
                self.moved.setdefault(kind, []).append(lookups[kind][row])
        self.folds.extend(folds)
        self.id_hashes.extend(int.from_bytes(hashlib.blake2b(i.encode(), digest_size=8).digest(), "big", signed=True) for i in ids)
        self.rows += len(ids)

    def _check_unique(self):
        import numpy as np
        ordered = np.sort(np.frombuffer(self.id_hashes, dtype=np.int64)) if self.rows else np.empty(0, dtype=np.int64)
        suspects = set(ordered[1:][ordered[1:] == ordered[:-1]].tolist())
        if not suspects:
            return
        seen = set()  # equal hashes: compare the ids themselves
        for first, chunk in chunks(self.args.events, self.columns, self.columns, self.args, groups=self.run.group_columns):
            for i, name in enumerate(self.ids({c: v.tolist() for c, v in chunk.items()})):
                if self.id_hashes[first + i] in suspects:
                    if name in seen:
                        raise InputError(f"the id {name!r} occurs twice" + ("" if self.id_column else
                                         ": the event key is the id here; name a unique column with --id-column"))
                    seen.add(name)

    def check_training_events(self, warnings):
        run, args = self.run, self.args
        if {args.sample_kind, run.sample_kind} == {"simulation", "data"}:
            if self.training_events or self.uncertain_events:
                self.not_checked.append(f"{max(self.training_events, self.uncertain_events)} event(s) share an event key, id or group with "
                                        f"the training sample; not refused, because the sample is {args.sample_kind} and the run was "
                                        f"trained on {run.sample_kind}")
            return
        average = args.fold_rule == "average"
        if average and args.sample_kind == "simulation" and self.training_events:
            raise Refused(f"{self.training_events} of {self.rows} simulated events have a name of the training sample (compared: "
                          f"{', '.join(self.compared_by)}): all but one of the models have seen them, and their average would be biased. "
                          "Use own-fold", training_events=self.training_events)
        if run.ids_are_rows:
            count = self.uncertain_events if average else self.moved_events
            if count:
                warnings.append(f"{count} event(s) have a number of the training manifest" + ("" if average else " but another fold")
                                + ": if its numbers 0 to n-1 are event numbers and not row numbers, "
                                + ("the average is biased for them" if average else "a model that has seen them scores them"))
            return
        if not self.moved_events:
            return
        found = " and ".join(f"{len(names)} by the {kind}, for example {names[0]!r}" for kind, names in self.moved.items())
        text = (f"{self.moved_events} event(s) are named like a training event but would get another fold than in training ({found}): a "
                "model that has seen them would score them")
        if args.sample_kind == "simulation" or run.sample_kind is not None:
            remedies = ["restore the run and event numbers of the training"]
            if "event key" in self.moved:
                remedies.append("if these are other events that only repeat event numbers, give them other numbers"
                                + (" or train with a key that also holds the run number" if len(run.key_columns) == 1 else ""))
            else:
                remedies.append(f"if {self.training_id!r} is not the id of the training table, " + (
                    "rename it" if run.id_name else "name another column with --id-column")
                    + "; if these are other events, give them other ids")
            raise Refused(f"{text}. Remedy: {'; '.join(remedies)}", moved_events=self.moved_events,
                          moved_by={kind: len(names) for kind, names in self.moved.items()})
        warnings.append(text + ", if the run was trained on data; it does not declare its training_sample_kind")

    def fold_fractions(self, warnings) -> dict:
        counts = [0] * self.run.k
        for k in self.folds:
            counts[k] += 1
        trained = self.run.rows_per_fold
        fractions = {"training": [n / sum(trained) for n in trained], "sample": [n / self.rows for n in counts] if self.rows else None}
        if self.rows and self.args.fold_rule == "own-fold":
            far = [k for k in range(self.run.k) if differs(counts[k], self.rows, trained[k], sum(trained))]
            if far:
                warnings.append(f"the fraction of fold {', '.join(map(str, far))} differs from the training sample by more than "
                                f"{FRACTION_DIFFERENCE:g} and {FRACTION_SIGMAS:g} standard deviations: the scores are another mixture of the "
                                "fold models than in the training sample")
        return fractions


def nearest_group(group, training_groups):
    """The training group that looks most like a new one: equal parts, then the distance of numbers or the equal letters."""
    def parts(text):
        try:
            found = json.loads(text) if text.startswith("[") else [text]
        except ValueError:
            found = [text]
        return [(p, number_of(p)) for p in map(str, found)]

    def distance(first, second):
        (a, x), (b, y) = first, second
        if a == b:
            return 0.0
        if x is not None and y is not None:
            return float(abs(x - y) / (abs(x) + abs(y) or 1))
        return 2 - sum(c == d for c, d in zip(a, b)) / max(len(a), len(b), 1)
    wanted = parts(group)
    return min(training_groups, key=lambda known: sum(map(distance, wanted, parts(known))), default=None)


def differs(count, total, reference_count, reference_total) -> bool:
    """Whether two fractions differ by more than FRACTION_DIFFERENCE and FRACTION_SIGMAS binomial standard deviations."""
    pooled = (count + reference_count) / (total + reference_total)
    sigma = math.sqrt(pooled * (1 - pooled) * (1 / total + 1 / reference_total))
    return abs(count / total - reference_count / reference_total) > max(FRACTION_DIFFERENCE, FRACTION_SIGMAS * sigma)


# ---------------------------------------------------------------- scores

class Scorer:
    """Second pass: the scores and the domain flags of one chunk after the other."""

    def __init__(self, run, args, sample, calibration):
        import numpy as np
        self.np, self.run, self.args, self.calibration = np, run, args, calibration
        self.xgboost = need("xgboost")
        for booster in run.boosters:
            booster.set_param({"nthread": args.threads})
        self.fold = np.frombuffer(sample.folds, dtype=np.int32) if sample.rows else np.empty(0, dtype=np.int32)
        self.full_check = np.zeros(sample.rows, dtype=bool)
        if run.domain_models:
            if args.domain_events == "all" or int(args.domain_events) >= sample.rows:
                self.full_check[:] = True
            else:
                rng = np.random.default_rng(args.domain_seed)
                self.full_check[rng.choice(sample.rows, size=int(args.domain_events), replace=False)] = True
        self.missing = dict.fromkeys(run.features, 0)
        self.sentinel_like, self.other_forms = {}, {}
        self.by_pattern: dict[tuple, list[int]] = {}  # events checked and flagged by the full model
        self.full_checked = self.full_flagged = self.range_failures = self.no_pattern = self.no_score = 0

    def feature_matrix(self, chunk, first):
        np = self.np
        x = np.empty((len(next(iter(chunk.values()))), len(self.run.features)))
        for j, name in enumerate(self.run.features):
            values = chunk[name]
            if values.dtype.kind == "U":  # also a kept or key column, read as text
                try:
                    values = np.array([float(v) for v in values.tolist()], dtype=float)
                except ValueError as exc:
                    raise InputError(f"feature {name!r} in the rows after {first}: {exc}") from exc
            x[:, j] = values
            if name in self.run.sentinels:
                sentinel = self.run.sentinels[name]
                if self.run.single_precision:
                    declared, *others = table_reader.sentinel_forms(sentinel)
                    missing = x[:, j] == declared
                    for other in others:
                        found = x[:, j] == other
                        self.other_forms[name, other] = self.other_forms.get((name, other), 0) + int(found.sum())
                        missing |= found
                    x[missing, j] = np.nan
                    continue
                rounded = (x[:, j] == float(np.float32(sentinel))) & (x[:, j] != sentinel)
                if rounded.any():
                    self._rounded_sentinel(name, sentinel, int(rounded.sum()))
                x[x[:, j] == sentinel, j] = np.nan
        return x

    def _rounded_sentinel(self, name, sentinel, count):
        """For runs that do not record single_precision: a sentinel stored in single precision is not the declared number, and training did
        not recognize it either. So it is a value of the training sample when the training range holds it, and otherwise a sentinel the model never saw."""
        lo, hi = self.run.ranges.get(name, (math.inf, -math.inf))
        if not lo <= float(self.np.float32(sentinel)) <= hi:
            raise InputError(f"feature {name!r} holds the sentinel {sentinel!r} rounded to single precision, which is not the declared "
                             "value; write the column in double precision")
        self.sentinel_like[name] = self.sentinel_like.get(name, 0) + count

    def scores(self, x, fold, usable):
        np, run = self.np, self.run
        out = np.full(len(x), np.nan)

        def predict(k, rows):
            table = self.xgboost.DMatrix(x[rows], missing=np.nan, feature_names=run.features, nthread=self.args.threads)
            return np.asarray(run.boosters[k].predict(table, iteration_range=(0, run.rounds[k])), dtype=float)
        if self.args.fold_rule == "average":
            if usable.any():
                out[usable] = np.mean([predict(k, usable) for k in range(run.k)], axis=0)
            return out
        for k in range(run.k):
            rows = usable & (fold == k)
            if rows.any():
                out[rows] = predict(k, rows)
        return out

    def domain(self, x, single, full):
        """(flag "0", "1" or "" , reasons) per row."""
        np, run = self.np, self.run
        n = len(x)
        flags, reasons = [""] * n, [[] for _ in range(n)]
        for j, name in enumerate(run.features):
            if name in run.ranges:
                lo, hi = (np.float32(v) for v in run.ranges[name])
                for i in np.flatnonzero((single[:, j] < lo) | (single[:, j] > hi)):
                    reasons[i].append(f"outside:range:{name}")
        self.range_failures += sum(map(bool, reasons))
        absent = np.isnan(x)
        infinite = np.isinf(single).any(axis=1)
        for i in np.flatnonzero(infinite):
            reasons[i].append("outside:non-finite")
        for pattern in np.unique(absent[~infinite], axis=0):
            rows = np.flatnonzero((absent == pattern).all(axis=1) & ~infinite)
            if run.domain_models is None:  # an older run: the ranges are the whole check, for complete rows
                if not pattern.any() and set(run.features) <= set(run.ranges):
                    for i in rows:
                        flags[i] = "0"
                continue
            gone = tuple(f for f, is_gone in zip(run.features, pattern) if is_gone)
            model = run.domain_models.get(gone)
            if model is None:
                self.no_pattern += len(rows)
                continue
            rows = rows[full[rows]]
            if not len(rows):
                continue
            self.full_checked += len(rows)
            count = self.by_pattern.setdefault(gone, [0, 0])
            count[0] += len(rows)
            for i, status, why in zip(rows, *model.classify(x[np.ix_(rows, ~pattern)])):
                flags[i] = "0"
                if status != "inside":
                    self.full_flagged += 1
                    count[1] += 1
                    reasons[i].append(f"{status}:" + "; ".join(why))
        return ["1" if why else flag for flag, why in zip(flags, reasons)], [" | ".join(why) for why in reasons]

    def __call__(self, chunk, first):
        np = self.np
        x = self.feature_matrix(chunk, first)
        with np.errstate(over="ignore"):
            single = x.astype(np.float32)  # what the model compares with its cuts
        usable = ~np.isinf(single).any(axis=1)
        for name, count in zip(self.run.features, (~np.isfinite(x)).sum(axis=0).tolist()):
            self.missing[name] += count
        rows = slice(first, first + len(x))
        scores = self.scores(x, self.fold[rows], usable)
        columns = [scores] + ([self.calibration(scores)] if self.calibration else [])
        texts = [["" if v != v else repr(v) for v in column.tolist()] for column in columns]
        self.no_score += int((~usable).sum())
        return [self.fold[rows].tolist(), *texts, *self.domain(x, single, self.full_check[rows])]


def missing_rate_report(run, scorer, rows, warnings):
    """The rates of missing values of both samples, with a warning for each feature that differs."""
    if not rows:
        return None
    rates = {f: n / rows for f, n in scorer.missing.items()}
    if run.missing_rates is not None:
        total = sum(run.rows_per_fold)
        for name, rate in rates.items():
            trained = float(run.missing_rates[name])
            if (trained == 0 and rate > 0) or differs(scorer.missing[name], rows, round(trained * total), total):
                warnings.append(f"feature {name!r} is missing in {rate:.3g} of the events, in the training sample in {trained:.3g}"
                                + ("; the models have not learned what a missing value means" if trained == 0 else ""))
    return {"training": run.missing_rates, "sample": rates}


# ---------------------------------------------------------------- run

def with_short_names(path, header, run, args) -> list[str]:
    """The column names, and the short names of ROOT leaves that the run or the call uses, as train_bdt.py takes them. A short name that
    only a check could use is left out when several leaves have it."""
    if path.suffix.lower() != ".root":
        return header
    needed = [*run.features, *run.group_columns, *kept_columns(args.keep_columns), *filter(None, [args.id_column])]
    leaves = table_reader.leaf_names(path, header, needed)
    for name in [*run.key_columns, *filter(None, [run.id_name])]:
        if name not in leaves and sum(full.rpartition("/")[2] == name for full in header) == 1:
            leaves[name] = name
    return [*header, *(name for name in leaves if name not in header)]


def kept_columns(text) -> list[str]:
    names = next(csv.reader([text]), []) if text else []
    if any(is_reserved(n) for n in names) or len(set(names)) != len(names):
        raise InputError(f"--keep-columns {names}: a name is repeated, or is a column of the scored sample itself")
    return names


def check_arguments(args) -> list[str]:
    """Rules on the arguments alone; fills in the defaults and returns their names."""
    if args.sample_kind == "data" and args.region is None:
        raise InputError(f"--sample-kind data needs --region {'|'.join(REGIONS)}: declare which region the events are from. A blinded "
                         "signal region is not scored here")
    if args.sample_kind == "simulation" and args.region is not None:
        raise InputError("--region is for data only")
    if args.sample_kind == "simulation" and args.status == "observed":
        raise InputError("--status observed contradicts --sample-kind simulation")
    defaults_used = [name for name in DEFAULTS if getattr(args, name) is None]
    for name in defaults_used:
        setattr(args, name, DEFAULTS[name])
    if args.fold_rule == "average" and not (args.reason or "").strip():
        raise InputError("--fold-rule average needs --reason: it is another function of the features than the out-of-fold scores")
    if args.fold_rule == "own-fold" and args.reason is not None:
        raise InputError("--reason belongs to --fold-rule average")
    if args.domain_events != "all" and not (args.domain_events.isdecimal() and int(args.domain_events) >= 0):
        raise InputError("--domain-events must be a number of events or 'all'")
    if args.chunk_rows < 1 or args.threads < 1 or args.domain_seed < 0:
        raise InputError("--chunk-rows and --threads must be at least 1, --domain-seed at least 0")
    return defaults_used


def output_paths(text) -> tuple[Path, Path]:
    out = Path(text)
    sidecar = Path(f"{out}.json")
    if out.suffix.lower() != ".csv":
        raise InputError("--out must end in .csv")
    if not out.parent.is_dir():
        raise InputError(f"the folder {out.parent} does not exist")
    for path in (out, sidecar):
        if path.exists() or path.is_symlink():
            raise InputError(f"{path} exists; scores are never overwritten")
    return out, sidecar


def place(part, final_path):
    """Give a finished file its name; an existing file is never replaced."""
    try:
        os.link(part, final_path)
    except FileExistsError:
        raise InputError(f"{final_path} appeared during the run; scores are never overwritten") from None
    except OSError:  # a file system without hard links
        try:
            target = open(final_path, "xb")
        except FileExistsError:
            raise InputError(f"{final_path} appeared during the run; scores are never overwritten") from None
        try:
            with target, open(part, "rb") as source:
                shutil.copyfileobj(source, target)
        except BaseException:
            Path(final_path).unlink(missing_ok=True)
            raise


def publish(part, part_sidecar, out, sidecar):
    """The scores last: they never stand without their record. Without the scores the record goes again."""
    ignore_signals()
    end_if_interrupted()
    place(part_sidecar, sidecar)
    try:
        place(part, out)
    except BaseException:
        sidecar.unlink(missing_ok=True)
        raise


def ignore_signals():
    """From here to the end the run takes no time: a signal must not leave half of the output or a part file."""
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, signal.SIG_IGN)


def interrupt(number, frame):
    ignore_signals()
    Interrupted.received.append(signal.Signals(number).name)
    raise Interrupted(Interrupted.received[0])


def end_if_interrupted():
    if Interrupted.received:
        raise Interrupted(Interrupted.received[0])


def run(args) -> tuple[str, dict]:
    defaults_used = check_arguments(args)
    existing_file(args.run_summary)
    events = events_table(args.events, Path(args.out))
    out, sidecar = output_paths(args.out)
    need("numpy")
    training = TrainingRun(args.run_summary)
    warnings: list[str] = []
    if args.fold_rule == "average" and args.sample_kind == "data" and training.sample_kind != "simulation":
        raise Refused(f"the run declares training_sample_kind {training.sample_kind!r}: the data may hold training events, and the average "
                      "of the models would then be biased. Use own-fold, or train with training_sample_kind 'simulation' declared")
    run_labels = hand_over.label_list(training.summary.get("status"))
    warnings += hand_over.label_warnings(getattr(args, "named_status", None), run_labels, "the training run")
    if not run_labels:
        training.not_checked.append("the run records no status label (train_bdt.py --status or --label)")
    calibration = CalibrationMap(args.calibration, training, warnings) if args.calibration else None
    if calibration:
        warnings += hand_over.label_warnings(None, calibration.labels, "the calibration")
    if calibration and args.fold_rule == "average":
        warnings.append("the calibration does not say for which fold rule it was made: one fitted on out-of-fold scores does not "
                        "hold for the average")
    before = table_state(events)
    header = with_short_names(events, table_reader.table_columns(events, tree=args.tree), training, args)
    kept = kept_columns(args.keep_columns)
    wanted = [*training.features, *kept, *training.group_columns, *([args.id_column] if args.id_column else [])]
    absent = sorted(set(wanted) - set(header))
    if absent:
        raise InputError(f"{events}: column(s) {absent} not found (the table has {header})")
    sample = Sample(training, args, header)
    unknown = sample.unknown_group_report()
    if unknown:
        shown = "; ".join(f"{e['group']!r} (nearest in the training: {e['nearest_training_group']!r})" for e in unknown["examples"])
        print(f"{unknown['events']} of {sample.rows} events ({100 * (unknown['share'] or 0):.3g}%) are in {unknown['groups']} group(s) that "
              "the training did not have" + (f": {shown}" if shown else "") + f"; {unknown['training_groups_found']} of the "
              f"{unknown['training_groups']} training groups occur in the sample", file=sys.stderr)
    without_group = sample.null_group_report()
    if without_group and without_group["events"]:
        print(f"{without_group['events']} event(s) have no group and are groups of their own, named by the column {training.id_name!r}; "
              f"{without_group['in_training']} of them are in the training manifest", file=sys.stderr)
    if sample.names_alone:
        print(GROUP_NAMES_ALONE, file=sys.stderr)
    warnings += sample.merged
    sample.not_checked += sample.near_misses
    if {args.sample_kind, training.sample_kind} != {"simulation", "data"}:
        warnings += sample.near_misses
    sample.check_training_events(warnings)
    fractions = sample.fold_fractions(warnings)
    if not sample.rows:
        warnings.append("the sample has no events")
    if late := table_reader.late_fields(events, args.tree, [*training.features, *sample.columns]) if events.suffix.lower() == ".root" else []:
        warnings.append(f"field(s) {late} were added to the RNTuple after its first rows; the format gives 0 or an empty text for the rows before, "
                        "and these were taken as measured")
    scorer = Scorer(training, args, sample, calibration)
    score_columns = ["score"]
    calibrated_columns = ["calibrated_score"] if calibration else []
    stored = list(dict.fromkeys([*sample.columns, *kept]))
    part, part_sidecar = (path.with_name(f".{path.name}.{uuid.uuid4().hex[:12]}.part") for path in (out, sidecar))
    flags = {"0": 0, "1": 0, "": 0}
    flagged_ids: list[str] = []
    try:
        with open(part, "x", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["id", "fold", *score_columns, *calibrated_columns, "out_of_domain", "ood_reasons", *kept])
            total = 0
            for first, chunk in chunks(events, list(dict.fromkeys([*stored, *training.features])), stored, args,
                                       groups=training.group_columns):
                cells = {c: chunk[c].tolist() for c in stored}
                ids = sample.ids(cells)
                total += len(ids)
                if total > sample.rows:
                    break
                columns = scorer(chunk, first)
                for flag in columns[-2]:
                    flags[flag] += 1
                flagged_ids += [i for i, flag in zip(ids, columns[-2]) if flag == "1"][:50 - len(flagged_ids)]
                writer.writerows(zip(ids, *columns, *([stored_text(v) for v in cells[c]] for c in kept)))
        if total != sample.rows or table_state(events) != before:
            raise InputError(f"{events} changed while it was read")
        if flags["1"] and args.on_out_of_domain == "reject":
            raise Refused(f"{flags['1']} event(s) are outside the training domain; no scores written",
                          out_of_domain=flags["1"], out_of_domain_ids=flagged_ids)
        average = args.fold_rule == "average"
        record = {
            "format": FORMAT, "scores_sha256": file_digest(part), "rows": sample.rows, "score_columns": score_columns,
            "calibrated_score_columns": calibrated_columns, "kept_columns": kept,
            "score_kind": "probability" if training.objectives == {"binary:logistic"} else "value",
            "model_hash": training.model_hash, "calibration": calibration.record if calibration else None,
            "fold_rule": {"rule": args.fold_rule, "k": training.k, "method": training.method, "salt": training.salt,
                          "reason": args.reason.strip() if average else None, "fallback": training.fallback},
            **({"fallback_rows": sample.fallback_rows} if training.fallback else {}),
            "sample_kind": args.sample_kind, "region": args.region,
            "domain": {"checked": flags["0"] + flags["1"], "out_of_domain": flags["1"], "not_checked": flags[""],
                       "full_model": {"checked": scorer.full_checked, "flagged": scorer.full_flagged},
                       "range_failures": scorer.range_failures},
            **({"calibration_warnings": calibration.warnings} if calibration else {}),
            "input_status_labels": list(dict.fromkeys([*run_labels, *(calibration.labels if calibration else [])])),
            "status_label": args.status}
        with open(part_sidecar, "x", encoding="utf-8") as handle:
            handle.write(json.dumps(record, indent=1, allow_nan=False) + "\n")
        events_hash = table_digest(events)
        missing_rates = missing_rate_report(training, scorer, sample.rows, warnings)
        publish(part, part_sidecar, out, sidecar)
    finally:
        ignore_signals()
        for path in (part, part_sidecar):
            path.unlink(missing_ok=True)
    if training.fallback and sample.fallback_rows:
        warnings.append(f"{sample.fallback_rows} event(s) of groups that the training manifest does not know got their fold from "
                        f"{training.fallback}")
    for name, count in scorer.sentinel_like.items():
        warnings.append(f"feature {name!r}: {count} value(s) equal the sentinel only in single precision; they were kept as values, as in "
                        "the training sample, whose range holds them")
    for (name, stored), count in scorer.other_forms.items():
        if count and name not in (training.summary.get("rounded_sentinels") or {}):
            warnings.append(f"feature {name!r}: {count} value(s) are {stored!r}, which equals the sentinel {training.sentinels[name]!r} in single "
                            "precision; they were taken as missing, by the rule of the training")
    if scorer.no_score:
        warnings.append(f"{scorer.no_score} event(s) with an infinite input have no score")
    return "ok", {
        "scores": str(out), "sidecar": str(sidecar), **{key: v for key, v in record.items() if key != "status_label"},
        "id": sample.id_column or f"event key ({', '.join(sample.key_columns)})",
        "key_columns": dict(zip(training.key_columns, training.key_forms)), "group_columns": training.group_columns,
        "rounds_per_fold": training.rounds,
        "training_manifest_matches": sample.training_events,
        "unknown_groups": unknown, "events_without_group": without_group, "compared_by": sample.compared_by,
        "events_in_another_fold": sample.moved_events,
        "uncertain_matches": sample.uncertain_events, "fold_fractions": fractions,
        "missing_rates": missing_rates,
        "domain_check": {"pattern_without_model": scorer.no_pattern,
                         "domain_events": args.domain_events, "domain_seed": args.domain_seed,
                         "models": [{"missing_features": list(gone), "checked": checked, "flagged": flagged, **training.expected_flags[gone]}
                                    for gone, (checked, flagged) in sorted(scorer.by_pattern.items())]},
        "inputs": {"events": {"path": str(events), "sha256": events_hash},
                   "run_summary": {"path": str(args.run_summary), "sha256": training.summary_hash,
                                   "status": training.summary.get("status")},
                   "split_manifest_sha256": training.manifest_hash, "files_used": training.files,
                   "calibration": {"path": str(args.calibration), **calibration.record} if calibration else None},
        "settings": {name: getattr(args, name) for name in DEFAULTS}, "defaults_used": defaults_used,
        "not_checked": training.not_checked + sample.not_checked, "warnings": warnings}


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run-summary", required=True, metavar="FILE", help="run_summary.json of train_bdt.py")
    parser.add_argument("--events", required=True, metavar="FILE",
                        help="sample to score: a table with the training features and the key columns")
    parser.add_argument("--sample-kind", required=True, choices=("data", "simulation"), help="what the sample is")
    parser.add_argument("--out", required=True, help="scored sample to write (CSV); its record goes to OUT.json")
    parser.add_argument("--region", choices=REGIONS, help="data only, required: the region you declare the events to be from")
    parser.add_argument("--fold-rule", choices=("own-fold", "average"), help="default own-fold")
    parser.add_argument("--reason", metavar="TEXT", help="why the average is used; required with it and recorded")
    parser.add_argument("--calibration", metavar="FILE", help="output of calibration.py for this model")
    parser.add_argument("--on-out-of-domain", choices=("flag", "reject"),
                        help="flag (default), or write nothing when an event is outside the training domain")
    parser.add_argument("--keep-columns", metavar="A,B", help="columns copied unchanged: label, weights, masses, bins")
    parser.add_argument("--id-column", metavar="NAME", help="unique id (default: column 'id', otherwise the event key)")
    parser.add_argument("--tree", metavar="NAME", help="tree of a ROOT file")
    parser.add_argument("--domain-events", metavar="N", help="events compared with the full domain model (default 10000), or all")
    parser.add_argument("--domain-seed", type=int, metavar="N", help="seed of their choice (default 0)")
    parser.add_argument("--chunk-rows", type=int, metavar="N", help="rows held in memory at once (default 100000)")
    parser.add_argument("--threads", type=int, metavar="N", help="threads of xgboost (default 1)")
    add_status_argument(parser)
    args = hand_over.parse_with_label(parser, argv)
    Interrupted.received.clear()  # the record belongs to one run
    earlier = {name: signal.signal(name, interrupt) for name in (signal.SIGTERM, signal.SIGINT)}
    try:
        status, report = run(args)
    except Interrupted as exc:
        status, report = "incomplete", {"reason": f"ended by {exc}; no scores written"}
    except Refused as exc:
        status, report = "refused", {"reason": str(exc), **exc.fields}
    except Unfinished as exc:
        status, report = exc.status, exc.fields
    except table_reader.MissingDependency as exc:
        status, report = "missing-dependency", {"error": str(exc), "install": exc.install}
    except (ValueError, OSError) as exc:  # InputError, TableError and values that fit no rule
        status, report = "rejected", {"error": str(exc)}
    except RuntimeError as exc:  # NumericalFailure of the domain model
        status, report = "incomplete", {"error": f"numerical failure: {exc}"}
    finally:
        for name, earlier_action in earlier.items():
            signal.signal(name, earlier_action)
        Interrupted.received.clear()  # so that a class used without main() is not ended by it
    print(json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False))
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())

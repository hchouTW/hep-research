#!/usr/bin/env python3
"""Turn systematic variations, scored by one frozen model, into binned templates.

Purpose: the nominal scored sample and its variations become templates with the Monte Carlo error of each difference,
as input of a fit in hep-statistics. Shape-changing variations are scored again by the same model, so that events move
between the score bins; weight-only variations are columns of the nominal sample.
Method: <plugin root>/skills/hep-ml/references/ml-analysis-decorrelation-and-systematics.md (Systematic variations as templates)

Input: scored samples (CSV with its sidecar FILE.json) of scripts/apply_bdt.py or assets/inference.py. All of them must
name the same model hash, calibration and fold rule. No event may be scored by a model that was trained on it. For
one model (inference.py) the sidecar counts the training and validation events of the file: a warning for files with such
events in a template, and for files that were not checked. Weights are signed and already normalized to the expected yield.
A sample that is not declared simulation is refused when its kind is data, mixed or unknown, when it names a region, or
when its label is observed: no output of this tool holds observed counts. A kind of null (not declared) gives a warning.
Warnings about the calibration map in the sidecars are repeated when a calibrated column is used. The labels of the samples and those
that they inherited from the training run and the calibration are "input_status_labels" of the outputs; --status does not replace them.

--config: a JSON object. Paths in it are relative to its folder. Required:
  score_column      "score", "calibrated_score" or a class column such as "score_top"
  score_edges       rising bin edges; a bin holds low <= score < high, the last one also its upper edge
  label_column      column of the true class (kept with --keep-columns)
  weight_column     column of the event weight, or null for weight 1
  samples           [{"name": , "kind": "signal" or "background", "labels": [label texts]}, ...]
  variations        [...], one entry per systematic source, each with a "name" (its fit parameter):
    {"kind": "rescored", "up": FILE or [FILES], "down": the same (optional), "events": "same-events" or "independent"}
        same-events: the varied sample holds the nominal events (matched by sample and id); events that only one of the
        two holds are allowed. An id must keep its label and its fold. When the nominal files use the same ids in
        several samples (one shared id is enough), a changed label looks like two events of which one goes and one
        comes. Such ids then give a warning with the two samples and the numbers, and no refusal, when one of the two samples
        is in acts_on and the other one is any sample or a label of other_labels; a prefix per file removes the doubt.
        Not even a warning is given for labels changed from a sample without any row in the varied files, because files that
        hold only some of the samples are allowed: compare only_varied in the diagnostics with what you expect.
        independent: another production; equal ids are then no match.
    {"kind": "weights", "up": COLUMN, "down": COLUMN (optional), "meaning": "weight" (default) or "factor"}
    both: "acts_on": [sample names], default all samples. Without "down" the variation is one-sided.
Optional, with the default:
  second_observable null, or {"column": , "edges": } for bins in score times this observable
  group_column      null, or the column that names the collision when it has several rows (jets, counter-events)
  groups_span_samples  false: equal groups of two samples are different collisions, as in separate productions that
                    number their events alike. true: they are the same collision, with rows in several samples
  other_labels      [] labels in the files that belong to no sample and are left out
  outside_edges, missing_score   "refuse", or "leave-out" for events outside the edges, or without a score
  empty_background  "refuse", or "allow" for bins in which no background is expected
  working_point     null, or a cut: the efficiency of score >= cut is compared. For a BDT, score_cut under working_points
                    in the stdout of train_bdt.py; no file of the run holds it, so keep that output
  working_point_column   the column that working_point cuts on; default the raw score that belongs to score_column ("score" for
                    "calibrated_score"), because score_cut of train_bdt.py is a cut on the raw score. For a cut that you chose on
                    calibrated scores name that column. With a calibrated score_column and the default the tool says so in a warning
  interpolation     "code4p" or "code0", of the shape-limit input; pyhf reads the workspace with code4p in any case
  channel, poi      "classifier_score", "mu"

Output in --out-dir (none of these files may exist yet):
  workspace.json         HistFactory JSON for pyhf. One parameter per source, also when it moves several samples; one
                         staterror for the channel. Its observations are the expected sum (Asimov), never data.
  shape_limit_input.json for skills/hep-statistics/scripts/syst_templates.py, only when that format can hold the set
                         (a source moves signal or background, not both; size limits); otherwise the summary says why.
                         Its counts n are the rounded expectation, a placeholder. What syst_templates.py makes of it
                         does not return to workspace.json by itself.
  template_summary.json  bins, templates, errors of the differences, diagnostics, inputs with hashes, defaults_used.
Zero contents (a warning, no refusal): the content of every sample and bin is evaluated with code4p on a grid of 0.01 for
|theta| <= 5, for each source alone, and for all sources together at one common |theta| with the worst sign of each. Not
checked: sources at different |theta|, the strength and the staterror parameters.
Differences of a weight below 1e-12 of the weight are rounding and count as no change.
stdout: one JSON object with "status", "status_label" (--status), "input_status_labels", files, warnings, diagnostics.
Exit codes: 0 ok; 1 refused (a negative content or a bin with nothing expected, nominal or varied; nothing written); 2 bad input (nothing written);
3 NumPy missing.
Run: python3 <plugin root>/skills/hep-ml/scripts/score_systematics.py --nominal FILE [FILE ...] --config FILE --out-dir PATH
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
from core.stats.likelihood_limits import SHAPE_ASYMPTOTIC_CAPS, SHAPE_MAX_NUISANCES  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402
import hand_over  # noqa: E402
import table_reader  # noqa: E402

FORMAT = "hep-ml-scored-sample/1"
SAME_IN_SET = ("model_hash", "calibration", "fold_rule")
WORKSPACE, SHAPE_INPUT, SUMMARY = "workspace.json", "shape_limit_input.json", "template_summary.json"
KINDS = ("signal", "background")
SHAPE_YIELD_MAX, SHAPE_MC_STAT_MAX = 1e6, 100.0   # signal and shifted yields, mc_stat per bin: likelihood_limits._load_shape
ROUNDING = 1e-12                # a sum of weights below this share of the sum of |w|, or a change below this share of w, is zero
MATCH_SHARE = 0.5               # [Proposal] share of common ids, or of changed kept values, that contradicts "same-events"
MATCH_CORRELATION = 0.5         # [Proposal] score correlation of equal ids that contradicts the declared "events"
LARGE_MC_ERROR = 0.2            # [Proposal] relative MC error of a bin above which a Gaussian staterror is doubtful
SAME_DIRECTION_ERRORS = 3.0     # [Proposal] up and down shifts of one sign, both above this many errors, give a warning
PARAMETER_RANGE = 5.0           # pyhf's default bound of a constrained shape parameter
PARAMETER_STEP = 0.01           # grid of the search for zero contents
CHUNK_ROWS = 200_000
DEFAULTS = {"second_observable": None, "group_column": None, "groups_span_samples": False, "other_labels": [], "outside_edges": "refuse",
            "missing_score": "refuse", "empty_background": "refuse", "working_point": None, "working_point_column": None, "interpolation": "code4p",
            "channel": "classifier_score", "poi": "mu"}
REQUIRED = ("score_column", "score_edges", "label_column", "weight_column", "samples", "variations")
CHOICES = {"outside_edges": ("refuse", "leave-out"), "missing_score": ("refuse", "leave-out"),
           "empty_background": ("refuse", "allow"), "interpolation": ("code4p", "code0")}


class InputError(ValueError):
    """Bad input: exit 2."""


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
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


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


def check_edges(edges, what: str) -> list[float]:
    if not isinstance(edges, list) or len(edges) < 2 or not all(is_number(e) for e in edges) or \
            any(a >= b for a, b in zip(edges, edges[1:])):
        raise InputError(f"{what}: need at least two finite numbers in rising order")
    return [float(e) for e in edges]


def check_texts(values, what: str, allow_empty: bool = False) -> list[str]:
    if not isinstance(values, list) or not (values or allow_empty) or len(set(map(str, values))) != len(values):
        raise InputError(f"{what}: need a list of different texts")
    return [check_name(v, what) for v in values]


def check_variation(entry, sample_names: list[str]) -> dict:
    name = check_name(entry.get("name") if isinstance(entry, dict) else None, "variations: name")
    what = f"variation {name!r}"
    kind = entry.get("kind")
    if kind not in ("rescored", "weights"):
        raise InputError(f"{what}: kind must be rescored or weights")
    own = ("events",) if kind == "rescored" else ()
    check_keys(entry, ("name", "kind", "up", *own), ("down", "acts_on", *(() if own else ("meaning",))), what)
    checked = {"name": name, "kind": kind, "acts_on": sample_names, "one_sided": "down" not in entry}
    if "acts_on" in entry:
        checked["acts_on"] = check_texts(entry["acts_on"], f"{what}: acts_on")
        if not set(checked["acts_on"]) <= set(sample_names):
            raise InputError(f"{what}: acts_on {checked['acts_on']} is not among the samples {sample_names}")
    if kind == "rescored":
        if entry["events"] not in ("same-events", "independent"):
            raise InputError(f"{what}: events must be same-events or independent")
        checked["events"] = entry["events"]
    else:
        checked["events"], checked["meaning"] = "same-events", entry.get("meaning", "weight")
        if checked["meaning"] not in ("weight", "factor"):
            raise InputError(f"{what}: meaning must be weight or factor")
    for side in ("up", "down"):
        if side in entry:
            value = entry[side]
            if kind == "rescored":
                checked[side] = check_texts([value] if isinstance(value, str) else value, f"{what}: {side}")
            else:
                checked[side] = check_name(value, f"{what}: {side}")
    return checked


def check_config(document: dict) -> tuple[dict, list[str]]:
    """The checked configuration with its defaults, and the names of the defaults taken."""
    check_keys(document, REQUIRED, DEFAULTS, "configuration")
    config = {**DEFAULTS, **document}
    for key in ("score_column", "label_column", "channel", "poi"):
        check_name(config[key], key)
    for key in ("weight_column", "group_column"):
        if config[key] is not None:
            check_name(config[key], key)
    if not isinstance(config["groups_span_samples"], bool):
        raise InputError("groups_span_samples: need true or false")
    for key, allowed in CHOICES.items():
        if config[key] not in allowed:
            raise InputError(f"{key}: need one of {', '.join(allowed)}")
    config["score_edges"] = check_edges(config["score_edges"], "score_edges")
    if config["working_point"] is not None and not is_number(config["working_point"]):
        raise InputError("working_point: need a number or null")
    if config["working_point_column"] is not None:
        check_name(config["working_point_column"], "working_point_column")
        if config["working_point"] is None:
            raise InputError("working_point_column: there is no working_point to apply")
    second = config["second_observable"]
    if second is not None:
        check_keys(second, ("column", "edges"), (), "second_observable")
        config["second_observable"] = {"column": check_name(second["column"], "second_observable: column"),
                                       "edges": check_edges(second["edges"], "second_observable: edges")}
    if not isinstance(config["samples"], list) or not isinstance(config["variations"], list):
        raise InputError("samples and variations must be lists")
    labels = check_texts(config["other_labels"], "other_labels", allow_empty=True)
    for entry in config["samples"]:
        check_keys(entry, ("name", "kind", "labels"), (), "samples")
        check_name(entry["name"], "samples: name")
        if entry["kind"] not in KINDS:
            raise InputError(f"sample {entry['name']!r}: kind must be signal or background")
        labels += check_texts(entry["labels"], f"sample {entry['name']!r}: labels")
    if len(set(labels)) != len(labels):
        raise InputError("a label is named twice in samples and other_labels")
    if {s["kind"] for s in config["samples"]} != set(KINDS):
        raise InputError("samples: need at least one signal and one background sample")
    names = [s["name"] for s in config["samples"]]
    config["variations"] = [check_variation(v, names) for v in config["variations"]]
    parameters = [config["poi"], staterror_name(config), *(v["name"] for v in config["variations"])]
    for what, found in (("sample", names), ("parameter", parameters)):
        if len(set(found)) != len(found):
            raise InputError(f"repeated {what} name in {found}")
    defaults = [k for k in DEFAULTS if k not in document]
    for given, checked in zip(document["variations"], config["variations"]):
        wanted = ("acts_on",) if checked["kind"] == "rescored" else ("acts_on", "meaning")
        defaults += [f"variations.{checked['name']}.{k}" for k in wanted if k not in given]
    return config, defaults


def staterror_name(config: dict) -> str:
    return f"staterror_{config['channel']}"


def cut_column(config: dict) -> str | None:
    """The column that working_point cuts on, None without a working point: as configured, or the raw score of score_column."""
    if config["working_point"] is None:
        return None
    raw = config["score_column"]
    return config["working_point_column"] or (raw.removeprefix("calibrated_") if raw.startswith("calibrated_score") else raw)


# ---------------------------------------------------------------- scored samples

def sidecar_of(path: Path) -> dict:
    """The sidecar of a scored sample; its hash must fit the file."""
    side = read_json_object(f"{path}.json")
    lists = ("score_columns", "calibrated_score_columns", "kept_columns")
    missing = [k for k in ("format", "scores_sha256", "rows", *lists, *SAME_IN_SET, "sample_kind", "status_label")
               if k not in side]
    if missing or side["format"] != FORMAT or not all(isinstance(side[k], list) for k in lists):
        raise InputError(f"{path}.json is no sidecar of the format {FORMAT} (missing keys: {missing})")
    with open(path, "rb") as handle:
        found = "sha256:" + hashlib.file_digest(handle, "sha256").hexdigest()
    if found != side["scores_sha256"]:
        raise InputError(f"{path}: the file does not have the hash of its sidecar")
    if side["sample_kind"] not in ("simulation", None) or side.get("region") is not None or \
            side["status_label"] == "observed":
        raise InputError(f"{path}: sample_kind {side['sample_kind']!r}, region {side.get('region')!r}, label "
                         f"{side['status_label']!r} are taken as data; templates are made from simulation")
    return side


def without_nulls(value):
    """The interface allows a null and an absent key for the same statement (fold_rule.fallback)."""
    return {k: v for k, v in value.items() if v is not None} if isinstance(value, dict) else value


def used_precision(side: dict) -> str:
    """Precision of the scores. Without a record of inference.py: single precision."""
    record = side.get("scoring_precision")
    return str(record.get("used")) if isinstance(record, dict) else "fp32"


def training_record(side: dict) -> dict:
    """The record of inference.py about training events, {"train": n, "val": n, "reason": None}, or the reason why there is none."""
    record = side.get("training_events")
    if isinstance(record, dict) and record.get("status") == "checked" and all(type(record.get(k)) is int for k in ("train", "val")):
        return {"train": record["train"], "val": record["val"], "reason": None}
    reason = record.get("reason") if isinstance(record, dict) else None
    return {"train": 0, "val": 0, "reason": str(reason) if reason else "the sidecar has no record of it"}


def named_files(paths) -> str:
    """The first files by name, and how many more there are."""
    names = [Path(p).name for p in paths]
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


class SampleReader:
    """Reads scored samples of one template set and refuses the first one that does not belong to it."""

    def __init__(self, config: dict, warnings: list[str]) -> None:
        self.config, self.warnings = config, warnings
        self.reference: tuple[Path, dict] | None = None
        self.inputs: list[dict] = []
        self.status_labels: set[str] = set()
        self.ranges_only: list[str] = []  # files with events in templates, none of them checked by the full domain model
        self.trained: dict[str, dict] = {}  # files of a single model with events in templates: their record of training events

    def check_member(self, path: Path) -> dict:
        side = sidecar_of(path)
        if self.reference is None:
            self.reference = path, side
        first, wanted = self.reference
        different = [k for k in SAME_IN_SET if without_nulls(side[k]) != without_nulls(wanted[k])]
        if different:
            raise InputError(f"{path} and {first} differ in {', '.join(different)}: templates of one set need one frozen "
                             "model, one calibration and one fold rule")
        if used_precision(side) != used_precision(wanted):
            raise InputError(f"{path} has scores in {used_precision(side)}, {first} in {used_precision(wanted)} (scoring_precision of the "
                             "sidecars): the difference would look like a systematic effect. Score all samples with one --precision")
        score = self.config["score_column"]
        if score not in side["score_columns"] + side["calibrated_score_columns"]:
            raise InputError(f"{path}: score_column {score!r} is no score column of the sample")
        if side["sample_kind"] is None:
            self.warnings.append(f"{path.name}: the kind of the sample is not declared; it is taken as simulation")
        self.status_labels.update([str(side["status_label"]), *hand_over.label_list(side.get("input_status_labels"))])
        cut = cut_column(self.config)
        if cut is not None and cut not in side["score_columns"] + side["calibrated_score_columns"]:
            raise InputError(f"{path}: working_point_column {cut!r} is no score column of the sample")
        if {score, cut} & set(side["calibrated_score_columns"]):
            self.note_calibration(path, side)
        return side

    def note_calibration(self, path: Path, side: dict) -> None:
        """What the sidecar says about the calibration map; each text once, because all samples have the same map."""
        texts = side.get("calibration_warnings")
        texts = [f"calibration of the scores: {t}" for t in hand_over.label_list(texts)] if isinstance(texts, list) else [
            f"{path.name}: the sidecar does not say how the calibration map was judged; look at the warnings of calibration.py"]
        self.warnings += [t for t in texts if t not in self.warnings]

    def read(self, paths, role: str, weight_columns=()) -> dict:
        """The rows of all files that belong to a sample of the configuration, as arrays.

        weight_columns: columns of weight variations, NaN in a file that lacks them (the caller refuses them for the
        samples a variation acts on)."""
        import numpy as np
        config, second, cut = self.config, self.config["second_observable"], cut_column(self.config)
        text = [c for c in ("id", "fold", "out_of_domain", config["score_column"], cut, config["label_column"],
                            config["group_column"]) if c]
        numeric = [c for c in (config["weight_column"], second and second["column"]) if c]
        parts, unchecked, trained = [], [], []
        for path in paths:
            path = existing_file(path)
            side = self.check_member(path)
            domain = side.get("domain")  # optional in the format, as full_model in it
            full_model = domain.get("full_model") if isinstance(domain, dict) else None
            unchecked.append(isinstance(full_model, dict) and full_model.get("checked") == 0)
            rule = side["fold_rule"]  # with several models the rule itself keeps an event away from the model it trained
            trained.append(training_record(side) if isinstance(rule, dict) and rule.get("rule") == "single-model" else None)
            columns = table_reader.table_columns(path)
            present = [c for c in weight_columns if c in columns]
            wanted = list(dict.fromkeys([*text, *numeric, *present]))
            clash = sorted(set(text) & {*numeric, *present})
            if clash:
                raise InputError(f"column(s) {clash} are used as text (id, fold, score, label, group) and as weight or observable")
            rows = 0
            for chunk in table_reader.iter_table(path, wanted, as_stored=text, chunk_rows=CHUNK_ROWS):
                size = len(chunk["id"])
                if not np.isin(chunk["out_of_domain"], ("0", "1", "")).all():
                    raise InputError(f"{path}: out_of_domain must be 0, 1 or empty (not checked)")
                part = {"id": chunk["id"], "file": np.full(size, len(unchecked) - 1),
                        "fold": chunk["fold"], "label": chunk[config["label_column"]],
                        "score": self.score_values(path, chunk[config["score_column"]], rows),
                        "domain_flag": chunk["out_of_domain"],
                        "weight": chunk[config["weight_column"]] if config["weight_column"] else np.ones(size)}
                if cut:
                    part["cut_score"] = self.score_values(path, chunk[cut], rows)
                if second:
                    part["second"] = chunk[second["column"]]
                if config["group_column"]:
                    part["group"] = chunk[config["group_column"]]
                for column in weight_columns:
                    part[f"weights:{column}"] = chunk[column] if column in present else np.full(size, np.nan)
                parts.append(part)
                rows += size
            if rows != side["rows"]:
                raise InputError(f"{path}: {rows} rows, the sidecar says {side['rows']}")
            self.inputs.append({"role": role, "file": str(path), "scores_sha256": side["scores_sha256"], "rows": rows,
                                "sample_kind": side["sample_kind"], "status_label": side["status_label"],
                                "input_status_labels": hand_over.label_list(side.get("input_status_labels")),
                                "training_events": side.get("training_events")})
        events = {key: np.concatenate([p[key] for p in parts]) for key in parts[0]}
        events["row"] = np.arange(len(events["id"]))
        return {**self.select(events, role), "paths": [Path(p) for p in paths], "unchecked": unchecked, "trained": trained}

    def note_files(self, events: dict) -> None:
        """Remember the files whose events enter templates: those of which the full domain model checked no event, and what a
        single model knows about its training events in them."""
        import numpy as np
        for number in np.unique(events["file"][events["bin"] >= 0]):
            path = str(events["paths"][number])
            if events["unchecked"][number] and path not in self.ranges_only:
                self.ranges_only.append(path)
            if events["trained"][number] is not None:
                self.trained[path] = events["trained"][number]

    def training_event_warnings(self) -> list[str]:
        """One warning for files with training or validation events of the model, one for files that were not checked."""
        found, seen = [], {p: r for p, r in self.trained.items() if r["train"] or r["val"]}
        if seen:
            train, val = (sum(r[part] for r in seen.values()) for part in ("train", "val"))
            found.append(f"{len(seen)} file(s) with events in the templates hold events that the model has seen, together {train} training and "
                         f"{val} validation events: {named_files(seen)}. A model scores its training events better than new ones, so the "
                         "templates and efficiencies do not describe new events" + ("" if train else "; validation events only chose the "
                         "epoch, which is a smaller effect") + ". Score the test part of the split, or an independent sample, and normalize "
                         "the weights to it")
        reasons = {p: r["reason"] for p, r in self.trained.items() if r["reason"]}
        if reasons:
            found.append(f"{len(reasons)} file(s) with events in the templates were not checked for training events of the model: "
                         f"{named_files(reasons)} ({'; '.join(sorted(set(reasons.values())))}). Make sure that they hold the test part of the "
                         "split or an independent sample, or score them again with inference.py --split-manifest")
        return found

    @staticmethod
    def score_values(path, cells, first_row: int):
        """Scores as numbers, NaN for an empty cell."""
        import numpy as np
        values = np.full(len(cells), np.nan)
        filled = cells != ""
        try:
            values[filled] = cells[filled].astype(float)
        except ValueError as exc:
            raise InputError(f"{path}: a score after row {first_row} is no number: {exc}") from None
        if not np.isfinite(values[filled]).all():
            raise InputError(f"{path}: a score after row {first_row} is not finite; a missing score is an empty cell")
        return values

    def select(self, events: dict, role: str) -> dict:
        """Assign samples and bins, and apply the rules for labels, missing scores and the edges."""
        import numpy as np
        config = self.config
        labels, code = np.unique(events["label"], return_inverse=True)
        sample_of = {text: i for i, s in enumerate(config["samples"]) for text in s["labels"]}
        unknown = [str(t) for t in labels if t not in sample_of and t not in config["other_labels"]]
        if unknown:
            raise InputError(f"{role}: label(s) {unknown[:10]} belong to no sample; name them in samples or other_labels")
        events["sample"] = np.array([sample_of.get(str(t), -1) for t in labels], dtype=np.int64)[code] \
            if len(labels) else np.zeros(0, dtype=np.int64)
        all_ids = (events["id"], events["sample"])
        keep, left_out = events["sample"] >= 0, {}
        left_out["other_labels"] = int((~keep).sum())
        for key in ("weight", "second"):
            if key in events and not np.isfinite(events[key][keep]).all():
                raise InputError(f"{role}: {config['weight_column'] if key == 'weight' else 'second observable'} "
                                 "is not finite for an event of a sample")
        unscored = keep & np.isnan(events["score"])
        left_out["missing_score"] = int(unscored.sum())
        if unscored.any() and config["missing_score"] == "refuse":
            raise InputError(f"{role}: {int(unscored.sum())} event(s) without a score (an input was not finite); "
                             'set "missing_score": "leave-out" if they are not part of the selection')
        keep &= ~unscored
        events = {key: values[keep] for key, values in events.items() if key != "label"}
        _, id_code = np.unique(events["id"], return_inverse=True)
        if len(np.unique(id_code * len(config["samples"]) + events["sample"])) != len(id_code):
            raise InputError(f"{role}: an id occurs twice within one sample. Two productions in one sample need ids that "
                             "differ (a prefix per file), or different labels and a sample each")
        if "group" in events:
            events["group_value"] = events["group"]
            if not config["groups_span_samples"]:
                events["group"] = np.char.add(np.char.add(events["sample"].astype(str), ":"), events["group"].astype(str))
        events["bin"] = self.bins_of(events)
        outside = events["bin"] < 0
        left_out["outside_edges"] = int(outside.sum())
        if outside.any() and config["outside_edges"] == "refuse":
            raise InputError(f"{role}: {int(outside.sum())} event(s) outside the bin edges; "
                             'widen the edges or set "outside_edges": "leave-out"')
        events["all_ids"], events["left_out"] = all_ids, left_out
        return events

    def bins_of(self, events: dict):
        """The bin of every event, score first, or -1 outside the edges."""
        import numpy as np
        bins = np.zeros(len(events["score"]), dtype=np.int64)
        outside = np.zeros(len(bins), dtype=bool)
        second = self.config["second_observable"]
        axes = [(events["score"], self.config["score_edges"])]
        if second:
            axes.append((events["second"], second["edges"]))
        for values, edges in axes:
            place = np.searchsorted(edges, values, side="right") - 1
            place[values == edges[-1]] = len(edges) - 2
            outside |= (place < 0) | (place > len(edges) - 2)
            bins = bins * (len(edges) - 1) + place
        bins[outside] = -1
        return bins


# ---------------------------------------------------------------- differences with shared events

def pair_events(nominal: dict, varied: dict, same_events: bool, what: str) -> dict:
    """One row per event of either sample: weight, bin and score in both. An event that only one of them holds has
    weight 0 and bin -1 in the other. Independent samples share no event, whatever their ids."""
    import numpy as np
    n, m = len(nominal["id"]), len(varied["id"])
    ids, code = np.unique(np.concatenate([nominal["id"], varied["id"]]), return_inverse=True)
    key = code * (int(max(nominal["sample"].max(initial=0), varied["sample"].max(initial=0))) + 1) + \
        np.concatenate([nominal["sample"], varied["sample"]])
    first, second = key[:n], key[n:]
    _, place, other = np.intersect1d(first, second, assume_unique=True, return_indices=True)
    matched = {"nominal": place, "varied": other}
    if same_events:
        alone = np.setdiff1d(np.arange(m), other, assume_unique=True)
        partner = np.full(n, -1)
        partner[place] = other
        partner = np.concatenate([partner, alone])
    else:
        partner = np.concatenate([np.full(n, -1), np.arange(m)])
    origin = np.concatenate([np.arange(n), np.full(len(partner) - n, -1)])
    in_nominal, in_varied = origin >= 0, partner >= 0
    if same_events and (nominal["fold"][place] != varied["fold"][other]).any():
        raise InputError(f"{what}: {int((nominal['fold'][place] != varied['fold'][other]).sum())} event(s) have another fold "
                         "than in the nominal sample, so another model scored them; score both samples with the event "
                         "key of the training, or declare independent if these are other events")

    def column(name, empty):
        rows = []
        for events, index, there in ((nominal, origin, in_nominal), (varied, partner, in_varied)):
            values = np.full(len(index), empty, dtype=np.asarray(events[name]).dtype)
            values[there] = events[name][index[there]]
            rows.append(values)
        return rows
    pairs = {"in_nominal": in_nominal, "in_varied": in_varied, "matched": matched}
    for name, empty in (("weight", 0.0), ("bin", -1), ("score", np.nan), *([("cut_score", np.nan)] if "cut_score" in nominal else [])):
        pairs[f"{name}_nominal"], pairs[f"{name}_varied"] = column(name, empty)
    samples = column("sample", -1)
    pairs["sample"] = np.where(in_nominal, *samples)
    if "group" in nominal:
        groups, code = np.unique(np.concatenate([nominal["group"], varied["group"]]), return_inverse=True)
        left, right = np.full(len(origin), -1), np.full(len(origin), -1)
        left[in_nominal], right[in_varied] = code[:n][origin[in_nominal]], code[n:][partner[in_varied]]
        both = in_nominal & in_varied
        if (left[both] != right[both]).any():
            raise InputError(f"{what}: an event has another value of group_column than in the nominal "
                             "sample: these are not the same events; declare independent, or correct the column")
        pairs["group"] = np.where(in_nominal, left, right + (0 if same_events else len(groups)))
    return pairs


def changed_pairs(lost, gained, changed, span: int, acting, name) -> str:
    """"3 from 'top' to 'signal' (5 left 'top', 4 entered 'signal')" for every pair of samples with a changed id, the largest
    first. A label change moves the ids of one pair together; events of different samples that share a number by chance are few
    beside those that left and entered."""
    import numpy as np
    pairs = []
    for a in np.unique(lost % span):
        for b in np.unique(gained % span):
            if a in acting or b in acting:
                ids = np.intersect1d(np.intersect1d(lost[lost % span == a] // span, gained[gained % span == b] // span), changed)
                pairs.append((len(ids), int(a), int(b)))
    pairs = sorted((p for p in pairs if p[0]), key=lambda p: (-p[0], p[1:]))
    text = "; ".join(f"{n} from {name(a)} to {name(b)} ({int((lost % span == a).sum())} left {name(a)}, "
                     f"{int((gained % span == b).sum())} entered {name(b)})" for n, a, b in pairs[:5])
    return text + (f"; and {len(pairs) - 5} more pairs" if len(pairs) > 5 else "")


def check_labels_agree(nominal, varied, acting, samples: list[str], what: str, warnings: list[str]) -> None:
    """An id that one sample loses and another one gains has a changed label, and is refused when one of the two samples
    is in `acting`.

    When the nominal files use the same ids in several samples, it can as well be two events, one that leaves the
    selection and one that enters it, and it is a warning. That holds also for an id that only one nominal sample has: files
    that number their events alike give such ids too. A sample without any row in the varied files has then lost nothing."""
    import numpy as np
    ids, code = np.unique(np.concatenate([nominal[0], varied[0]]), return_inverse=True)
    sample = np.concatenate([nominal[1], varied[1]]) + 1
    span, acting = int(sample.max(initial=0)) + 1, np.asarray(acting) + 1
    n, pair = len(nominal[0]), code * span + sample
    before, after = np.unique(pair[:n]), np.unique(pair[n:])
    lost, gained = np.setdiff1d(before, after, assume_unique=True), np.setdiff1d(after, before, assume_unique=True)
    shared = len(np.unique(before // span)) < len(before)
    if shared:
        lost = lost[np.isin(lost % span, after % span)]
    changed = np.intersect1d(lost // span, gained // span)
    moved = np.concatenate([lost, gained])
    changed = np.intersect1d(changed, moved[np.isin(moved % span, acting)] // span)
    if not len(changed):
        return
    if shared:
        pairs = changed_pairs(lost, gained, changed, span, acting, lambda k: repr(samples[k - 1]) if k else "other_labels")
        warnings.append(f"{what}: {len(changed)} id(s) are gone from one sample and new in another one, for example "
                        f"{str(ids[changed[0]])!r}: {pairs}. The nominal files use the same ids in several samples, so they are taken "
                        "as different events that leave and enter the selection. If labels changed instead, the templates are "
                        "wrong: correct the labels. A prefix per file for the ids makes this check exact")
        return
    raise InputError(f"{what}: {len(changed)} id(s) have another label than in the nominal sample, for example "
                     f"{str(ids[changed[0]])!r}. Correct the labels; if separate files use the same ids for "
                     "different events, give the ids a prefix per file")


def poisson_error(pairs: dict, chosen, values) -> float:
    """The standard error of a sum of one value per event, for a Poisson number of events: the root of the sum of the
    squares, of the events or, with a correlation group, of the sums per group."""
    import numpy as np
    if "group" in pairs:
        _, code = np.unique(pairs["group"][chosen], return_inverse=True)
        values = np.bincount(code, weights=values)
    return math.sqrt(float((values ** 2).sum()))


def weight_change(before, after):
    """after - before; a difference of the size of rounding is none."""
    import numpy as np
    change = after - before
    return np.where(np.abs(change) <= ROUNDING * np.maximum(np.abs(before), np.abs(after)), 0.0, change)


def bin_shift(pairs: dict, chosen, bins: int) -> tuple:
    """(shift, error) per bin of the chosen events: d = varied weight - nominal weight of each event in each bin."""
    import numpy as np
    w0, w1 = pairs["weight_nominal"][chosen], pairs["weight_varied"][chosen]
    b0, b1 = pairs["bin_nominal"][chosen], pairs["bin_varied"][chosen]
    index, stays = np.arange(len(w0)), b0 == b1
    rows = np.concatenate([index[stays], index[~stays], index[~stays]])
    place = np.concatenate([b0[stays], b0[~stays], b1[~stays]])
    change = np.concatenate([weight_change(w0[stays], w1[stays]), -w0[~stays], w1[~stays]])
    inside = place >= 0
    rows, place, change = rows[inside], place[inside], change[inside]
    shift = np.bincount(place, weights=change, minlength=bins)
    if "group" in pairs:
        cells, code = np.unique(pairs["group"][chosen][rows] * bins + place, return_inverse=True)
        change, place = np.bincount(code, weights=change, minlength=len(cells)), cells % bins
    return shift, np.sqrt(np.bincount(place, weights=change ** 2, minlength=bins))


def yield_change(pairs: dict, chosen) -> dict:
    """Change of the yield inside the edges."""
    import numpy as np
    w0 = np.where(pairs["bin_nominal"][chosen] >= 0, pairs["weight_nominal"][chosen], 0.0)
    w1 = np.where(pairs["bin_varied"][chosen] >= 0, pairs["weight_varied"][chosen], 0.0)
    change = weight_change(w0, w1)
    error = poisson_error(pairs, chosen, change)
    total = float(w0.sum())
    return {"absolute": float(change.sum()), "error": error, "relative": float(change.sum()) / total if total else None}


def efficiency_change(pairs: dict, chosen, cut: float) -> dict | None:
    """Efficiency of cut_score >= cut in both samples, over all scored events, and the error of its change (linear in the
    weights); None without a positive sum of weights."""
    import numpy as np
    values, influence = {}, 0.0
    for side, sign in (("nominal", -1.0), ("varied", 1.0)):
        weight = pairs[f"weight_{side}"][chosen]
        passed = np.nan_to_num(pairs[f"cut_score_{side}"][chosen], nan=-np.inf) >= cut
        total = float(weight.sum())
        if not total > 0.0:
            return None
        values[side] = float(weight[passed].sum()) / total
        influence = influence + sign * (passed - values[side]) * weight / total
    return {**values, "change": values["varied"] - values["nominal"], "error": poisson_error(pairs, chosen, influence)}


def domain_counts(events: dict, chosen) -> dict:
    """Selected events (inside the edges) outside the training domain, inside it, and not checked by the full model."""
    flags = events["domain_flag"][chosen & (events["bin"] >= 0)]
    return {name: int((flags == value).sum()) for name, value in (("flagged", "1"), ("not_flagged", "0"), ("not_checked", ""))}


def contents(events: dict, chosen, bins: int) -> tuple:
    """(content, MC error) per bin. A sum that cancels to rounding is zero."""
    import numpy as np
    inside = chosen & (events["bin"] >= 0)
    weight, place = events["weight"][inside], events["bin"][inside]
    total = np.bincount(place, weights=weight, minlength=bins)
    total[np.abs(total) <= ROUNDING * np.bincount(place, weights=np.abs(weight), minlength=bins)] = 0.0
    if "group" in events and len(weight):
        _, code = np.unique(events["group"][inside], return_inverse=True)
        cells, cell = np.unique(code * bins + place, return_inverse=True)
        weight, place = np.bincount(cell, weights=weight, minlength=len(cells)), cells % bins
    return total, np.sqrt(np.bincount(place, weights=weight ** 2, minlength=bins))


# ---------------------------------------------------------------- one variation

def varied_events(nominal: dict, variation: dict, side: str) -> dict:
    """The nominal events with the weights of a weight variation."""
    import numpy as np
    column = nominal[f"weights:{variation[side]}"]
    acting = np.isin(nominal["sample"], variation["sample_numbers"])
    if not np.isfinite(column[acting]).all():
        raise InputError(f"variation {variation['name']!r}: column {variation[side]!r} is missing in a nominal file or not "
                         f"finite for an event of {variation['acts_on']}")
    weight = column * nominal["weight"] if variation["meaning"] == "factor" else column
    return {**nominal, "weight": np.where(acting, weight, nominal["weight"])}


def compare_side(nominal: dict, varied: dict, variation: dict, side: str, config: dict, base: dict,
                 warnings: list[str]) -> dict:
    """Templates, errors and diagnostics of one side of a variation, for every sample it acts on and for the summed
    signal and background."""
    import numpy as np
    what, bins = f"variation {variation['name']!r}, {side}", base["bins"]
    for number, name in zip(variation["sample_numbers"], variation["acts_on"]):
        if not (varied["sample"] == number).any():
            raise InputError(f"{what}: no event of the sample {name!r}; leave it out of acts_on if the source does not "
                             "act on it")
    if variation["events"] == "same-events":
        check_labels_agree(nominal["all_ids"], varied["all_ids"], variation["sample_numbers"], [s["name"] for s in config["samples"]],
                           what, warnings)
    pairs = pair_events(nominal, varied, variation["events"] == "same-events", what)
    result = {"samples": {}, "kinds": {}}
    for number, name in zip(variation["sample_numbers"], variation["acts_on"]):
        chosen = pairs["sample"] == number
        shift, error = bin_shift(pairs, chosen, bins)
        content, _ = contents(varied, varied["sample"] == number, bins)
        content = np.where((shift == 0.0) & (error == 0.0), base["samples"][name]["content"], content)
        both = chosen & pairs["in_nominal"] & pairs["in_varied"]
        moved = both & (pairs["bin_nominal"] != pairs["bin_varied"])
        pulls = np.divide(np.abs(shift), error, out=np.zeros(bins), where=error > 0)
        nominal_content = base["samples"][name]["content"]
        relative = np.divide(np.abs(shift), nominal_content, out=np.zeros(bins), where=nominal_content > 0)
        efficiency = None if config["working_point"] is None else efficiency_change(pairs, chosen, config["working_point"])
        result["samples"][name] = {
            "content": content, "shift": shift, "error": error,
            "diagnostics": {
                "yield_change": yield_change(pairs, chosen),
                "largest_shift_over_error": {"bin": int(pulls.argmax()), "value": float(pulls.max())},
                "largest_relative_shift": {"bin": int(relative.argmax()), "value": float(relative.max())},
                "events": {"in_both": int(both.sum()), "changed_bin": int(moved.sum()),
                           "only_nominal": int((chosen & ~pairs["in_varied"]).sum()),
                           "only_varied": int((chosen & ~pairs["in_nominal"]).sum())},
                "working_point_efficiency": efficiency,
                "training_domain": domain_counts(varied, varied["sample"] == number)}}
        if variation["kind"] == "rescored":
            check_match(nominal, varied, pairs["matched"], number, name, variation, what, config, warnings)
    for kind in KINDS:
        numbers = [i for i in variation["sample_numbers"] if config["samples"][i]["kind"] == kind]
        shift, error = bin_shift(pairs, np.isin(pairs["sample"], numbers), bins)
        result["kinds"][kind] = {"shift": shift, "error": error, "moves": bool((shift != 0).any() or (error > 0).any())}
    return result


def check_match(nominal, varied, matched, number, name, variation, what, config, warnings) -> None:
    """Does the declared relation of the events fit the ids, the scores and the kept columns?"""
    import numpy as np
    chosen = nominal["sample"][matched["nominal"]] == number
    first, second = matched["nominal"][chosen], matched["varied"][chosen]
    a, b, same = nominal["score"][first], varied["score"][second], variation["events"] == "same-events"
    if same and not len(a):
        raise InputError(f"{what}: declared same-events, but no id of the sample {name!r} is in the nominal sample; declare "
                         "independent if this is another production, otherwise keep the ids of the nominal sample")
    smaller = min(int((events["sample"] == number).sum()) for events in (nominal, varied))
    if same and len(a) < MATCH_SHARE * smaller:
        warnings.append(f"{what}, {name}: declared same-events, but only {len(a)} of {smaller} ids are in both samples")
    known = len(a) >= 30 and bool(table_reader.varying(a) and table_reader.varying(b))
    correlation = float(np.corrcoef(a, b)[0, 1]) if known else None
    if not len(a) or (known and same == (correlation >= MATCH_CORRELATION)) or not (known or same):
        return
    shares = kept_differences(nominal, varied, first, second, config)
    seen = "; ".join(f"{column} differs for {share:.0%}" for column, share in shares.items()) or "no other column to compare"
    if not known:
        if shares and min(shares.values()) > MATCH_SHARE:
            warnings.append(f"{what}, {name}: declared same-events, but the {len(a)} equal ids have other kept values ({seen}). "
                            "If this is another production, declare it independent: the errors are too small")
    elif same:
        warnings.append(f"{what}, {name}: declared same-events, but the scores of the {len(a)} equal ids have the correlation "
                        f"{correlation:.2f} ({seen}). If this is another production with the same numbering, declare it "
                        "independent: the errors are too small")
    else:
        warnings.append(f"{what}, {name}: declared independent, but the scores of {len(a)} equal ids have the correlation "
                        f"{correlation:.2f} ({seen}). If these are the same events, declare same-events: the errors are too "
                        "large")


def kept_differences(nominal, varied, first, second, config: dict) -> dict:
    """{kept column of all files: share of the matched events with another value}, without the label and without
    columns that have one value only. Reads the files again; called only when the declaration is in doubt."""
    import numpy as np

    def kept(path):
        return read_json_object(f"{path}.json")["kept_columns"]
    others = [set(kept(path)) for path in [*nominal["paths"], *varied["paths"]]]
    columns = [c for c in kept(nominal["paths"][0]) if c != config["label_column"] and all(c in o for o in others)]
    shares = {}
    for column in columns:
        values = []
        for events, rows in ((nominal, first), (varied, second)):
            stored = np.concatenate([table_reader.read_table(p, [column], as_stored=[column])[column] for p in events["paths"]])
            values.append(stored[events["row"][rows]])
        if len(np.unique(np.concatenate(values))) > 1:
            shares[column] = float((values[0] != values[1]).mean())
    return shares


# ---------------------------------------------------------------- outputs

def refusals(config: dict, base: dict, results: dict) -> list[dict]:
    """Expectations that no Poisson model can use. They are reported, never clipped."""
    import numpy as np
    found = []

    def add(reason, where, **names):
        if where.any():
            found.append({"reason": reason, "bins": [int(i) for i in np.flatnonzero(where)], **names})
    for name, sample in base["samples"].items():
        add("negative-content", sample["content"] < 0, sample=name)
    add("nothing-expected", sum(s["content"] for s in base["samples"].values()) <= 0)
    if config["empty_background"] == "refuse":
        add("no-background-expected", base["kinds"]["background"]["content"] <= 0)
    if not base["kinds"]["signal"]["content"].sum() > 0:
        add("no-signal-expected", np.ones(base["bins"], dtype=bool))
    for source, sides in results.items():
        for side, result in sides.items():
            for name, sample in result["samples"].items():
                add("negative-content", sample["content"] < 0, sample=name, variation=source, side=side)
            total = sum(result["samples"].get(name, nominal)["content"] for name, nominal in base["samples"].items())
            add("nothing-expected", total <= 0, variation=source, side=side)
    return found


def interpolated_shift(theta, up, down):
    """Shift of a histosys modifier with code4p at theta (first axis) per bin; up and down are shifts from the nominal.
    Linear for |theta| >= 1; inside, the polynomial with the same value, slope and curvature at +-1 and value 0 at 0."""
    import numpy as np
    theta = np.asarray(theta, dtype=float)[:, None]
    odd, even = (up - down) / 2, (up + down) / 16
    inside = theta * odd + even * theta ** 2 * (15 + theta ** 2 * (3 * theta ** 2 - 10))
    return np.where(theta >= 1, theta * up, np.where(theta <= -1, -theta * down, inside))


def first_zero(nominal, shifts, sizes):
    """Per bin the first |theta| at which nominal + shift is no valid content (<= 0, or < 0 in an empty bin), or NaN."""
    import numpy as np
    content = nominal + shifts
    slack = ROUNDING * (nominal + np.abs(shifts))
    bad = np.where(nominal > 0, content <= slack, content < -slack)
    return np.where(bad.any(axis=0), sizes[bad.argmax(axis=0)], np.nan)


def zero_contents(base: dict, results: dict) -> dict:
    """Where a content reaches zero for |theta| <= 5: each source alone, and all sources together at one common |theta|
    with, per sample and bin, the sign of each that lowers the content most."""
    import numpy as np
    sizes = np.arange(1, round(PARAMETER_RANGE / PARAMETER_STEP) + 1) * PARAMETER_STEP
    alone, together = [], []
    for name, sample in base["samples"].items():
        nominal, lowest, signs = sample["content"], np.zeros((len(sizes), base["bins"])), {}
        for source, sides in results.items():
            if name not in sides["up"]["samples"] or not moves_sample(sides, name):
                continue
            up = sides["up"]["samples"][name]["shift"]
            down = sides["down"]["samples"][name]["shift"] if "down" in sides else np.zeros(base["bins"])
            plus, minus = interpolated_shift(sizes, up, down), interpolated_shift(-sizes, up, down)
            for sign, shift in ((1, plus), (-1, minus)):
                found = first_zero(nominal, shift, sizes)
                alone += [{"variation": source, "sample": name, "bin": int(b), "theta": round(sign * float(found[b]), 6)}
                          for b in np.flatnonzero(~np.isnan(found))]
            lowest += np.minimum(plus, minus)
            signs[source] = np.where(plus < minus, 1, -1)
        if len(signs) > 1:
            found = first_zero(nominal, lowest, sizes)
            for b in np.flatnonzero(~np.isnan(found)):
                at = int(np.argmin(np.abs(sizes - found[b])))
                together.append({"sample": name, "bin": int(b), "common_size": round(float(found[b]), 6),
                                 "signs": {source: int(sign[at, b]) for source, sign in signs.items()}})
    return {"checked": f"code4p, |theta| up to {PARAMETER_RANGE:g} in steps of {PARAMETER_STEP:g}: each source alone, and all "
                       "sources at one common |theta| with the worst signs", "not_checked":
            "sources at different |theta|; the strength and the staterror parameters", "alone": alone, "together": together}


def workspace_document(config: dict, base: dict, results: dict) -> dict:
    """HistFactory JSON. A source has the same modifier name in every sample that it moves: one parameter."""
    samples = []
    for entry in config["samples"]:
        name, nominal = entry["name"], base["samples"][entry["name"]]
        modifiers = [{"name": config["poi"], "type": "normfactor", "data": None}] if entry["kind"] == "signal" else []
        for source, sides in results.items():
            if name not in sides["up"]["samples"] or not moves_sample(sides, name):
                continue
            low = sides["down"]["samples"][name]["content"] if "down" in sides else nominal["content"]
            modifiers.append({"name": source, "type": "histosys", "data": {
                "hi_data": sides["up"]["samples"][name]["content"].tolist(), "lo_data": low.tolist()}})
        modifiers.append({"name": staterror_name(config), "type": "staterror", "data": nominal["error"].tolist()})
        samples.append({"name": name, "data": nominal["content"].tolist(), "modifiers": modifiers})
    return {"version": "1.0.0", "channels": [{"name": config["channel"], "samples": samples}],
            "observations": [{"name": config["channel"], "data": base["total"].tolist()}],
            "measurements": [{"name": "asimov_placeholder", "config": {"poi": config["poi"], "parameters": []}}]}


def moves_sample(sides: dict, name: str) -> bool:
    return any((r["samples"][name]["shift"] != 0).any() or (r["samples"][name]["error"] > 0).any() for r in sides.values())


def shape_limit_document(config: dict, base: dict, results: dict) -> tuple[dict | None, list[str]]:
    """The input of syst_templates.py, or None and every reason why the format cannot hold this set."""
    signal, background = (base["kinds"][k] for k in KINDS)
    reasons, nuisances = [], []
    for source, sides in results.items():
        moved = [k for k in KINDS if any(r["kinds"][k]["moves"] for r in sides.values())]
        if len(moved) == 2:
            reasons.append(f"{source} moves signal and background: a nuisance of this format acts on one of them")
        if len(moved) != 1:
            continue
        nominal = base["kinds"][moved[0]]["content"]
        up = sides["up"]["kinds"][moved[0]]
        down = sides["down"]["kinds"][moved[0]] if "down" in sides else {"shift": 0.0 * up["shift"], "error": 0.0 * up["error"]}
        entry = {"name": source, "kind": f"{moved[0]}_shape", "interpolation": config["interpolation"],
                 "up": shifted(nominal, up["shift"]), "down": shifted(nominal, down["shift"]),
                 "up_err": up["error"].tolist(), "down_err": down["error"].tolist()}
        if "down" not in sides:
            entry["two_point"] = True
        nuisances.append(entry)
    counts = [round(v) for v in base["total"].tolist()]
    largest = max([max(n[side]) for n in nuisances for side in ("up", "down")], default=0.0)
    for what, value, limit in (
            ("bins", base["bins"], SHAPE_ASYMPTOTIC_CAPS["bins"]), ("nuisances", len(nuisances), SHAPE_MAX_NUISANCES),
            ("background per bin", background["content"].max(), SHAPE_ASYMPTOTIC_CAPS["bin_b"]),
            ("signal per bin", signal["content"].max(), SHAPE_YIELD_MAX), ("shifted content", largest, SHAPE_YIELD_MAX),
            ("mc_stat per bin", background["error"].max(), SHAPE_MC_STAT_MAX),
            ("total count", sum(counts), SHAPE_ASYMPTOTIC_CAPS["total_n"])):
        if value > limit:
            reasons.append(f"{what}: {value:g} is above the limit {limit:g} of this format")
    if ((background["content"] <= 0) & (background["error"] > 0)).any():
        reasons.append("a bin without background has a MC error of the background: mc_stat needs a positive background")
    if reasons:
        return None, reasons
    bins = [{"n": n, "b": b, "s": s, "mc_stat": e} for n, b, s, e in zip(
        counts, background["content"].tolist(), signal["content"].tolist(), background["error"].tolist())]
    return {"placeholder_counts": "n is the rounded expectation at mu = 1, not data", "bins": bins,
            "nuisances": nuisances}, []


def shifted(nominal, shift) -> list[float]:
    """nominal + shift, with zero for a sum that cancels to rounding."""
    import numpy as np
    total = nominal + shift
    return np.where(np.abs(total) <= ROUNDING * (np.abs(nominal) + np.abs(shift)), 0.0, total).tolist()


def smoothing_note(sides: dict, kind: str, nominal) -> dict:
    """Can syst_templates.py smooth take this nuisance, and what must be set after a mirror-up?"""
    import numpy as np
    zero = [int(i) for i in np.flatnonzero(np.any([r["kinds"][kind]["error"] <= 0 for r in sides.values()], axis=0))]
    empty = [int(i) for i in np.flatnonzero(nominal <= 0)]
    note = {"smoothable": not zero and not empty, "bins_without_difference_error": zero, "bins_without_content": empty}
    if zero or empty:
        note["mark"] = "not-smoothable"
    if "down" not in sides:
        note["set_after_mirror_up"] = {"down_err": sides["up"]["kinds"][kind]["error"].tolist()}
    return note


def bin_table(config: dict) -> list[dict]:
    second = config["second_observable"]
    rows = [{"score": [a, b]} for a, b in zip(config["score_edges"], config["score_edges"][1:])]
    if second:
        rows = [{**r, second["column"]: [a, b]} for r in rows for a, b in zip(second["edges"], second["edges"][1:])]
    return rows


def nominal_templates(config: dict, nominal: dict) -> dict:
    import numpy as np
    bins = len(bin_table(config))
    base = {"bins": bins, "samples": {}, "kinds": {}}
    for number, entry in enumerate(config["samples"]):
        chosen = nominal["sample"] == number
        if not chosen.any():
            raise InputError(f"nominal: no event of the sample {entry['name']!r}")
        content, error = contents(nominal, chosen, bins)
        base["samples"][entry["name"]] = {"content": content, "error": error, "events": int(chosen.sum()),
                                          "training_domain": domain_counts(nominal, chosen)}
    for kind in KINDS:
        members = [i for i, s in enumerate(config["samples"]) if s["kind"] == kind]
        content, error = contents(nominal, np.isin(nominal["sample"], members), bins)
        base["kinds"][kind] = {"content": content, "error": error}
    base["total"] = sum(s["content"] for s in base["samples"].values())
    return base


def template_warnings(config: dict, base: dict, nominal: dict, results: dict, zeros: dict) -> list[str]:
    import numpy as np
    found = []
    variance = sum(s["error"] ** 2 for s in base["samples"].values())
    relative = np.sqrt(variance) / base["total"]
    for name, sample in base["samples"].items():
        counts = sample["training_domain"]
        if counts["not_checked"]:
            found.append(f"nominal, {name}: {counts['not_checked']} of {sum(counts.values())} selected events were not checked "
                         "against the training domain")
    large = [int(i) for i in np.flatnonzero(relative > LARGE_MC_ERROR)]
    if large:
        found.append(f"bins {large}: the MC error is above {LARGE_MC_ERROR:.0%} of the content; the Gaussian staterror is "
                     "doubtful there. Merge bins or use more simulation")
    empty = [int(i) for i in np.flatnonzero(base["kinds"]["background"]["content"] <= 0)]
    if empty:
        found.append(f"bins {empty}: no background is expected, and the fit has no uncertainty for that")
    if "group" in nominal:
        cells = np.unique(np.stack([np.unique(nominal["group_value"], return_inverse=True)[1], nominal["sample"]]), axis=1)[0]
        shared = int((np.bincount(cells) > 1).sum()) if cells.size else 0
        if shared and config["groups_span_samples"]:
            found.append(f"{shared} group(s) have rows in more than one sample; staterror adds the samples in quadrature "
                         "and does not know their correlation")
        elif shared:
            found.append(f"{shared} group value(s) occur in more than one sample and are taken as different collisions; if "
                         "they are the same ones, set \"groups_span_samples\": true")
    remedy = "merge bins or limit the parameter; see Contents that reach zero in the reference page"
    for source in results:
        found += [f"{source}, {e['sample']}: the content of bin {e['bin']} reaches zero at theta = {e['theta']:.2f}; {remedy}"
                  for e in sorted((e for e in zeros["alone"] if e["variation"] == source), key=lambda e: abs(e["theta"]))[:1]]
    if zeros["together"]:
        worst = min(zeros["together"], key=lambda e: e["common_size"])
        found.append(f"all sources together, {worst['sample']}: the content of bin {worst['bin']} reaches zero when every "
                     f"|theta| = {worst['common_size']:.2f}; {remedy}")
    for source, sides in results.items():
        for name, record in same_direction(sides, base).items():
            if record["significant_bins"]:
                found.append(f"{source}, {name}: up and down move bins {record['significant_bins']} the same way, so this is no "
                             "+-1 sigma pair there; the origin of the source has to explain it")
        if not any(moves_sample(sides, name) for name in sides["up"]["samples"]):
            found.append(f"{source} changes nothing: it has no modifier in the outputs")
    return found


def same_direction(sides: dict, base: dict) -> dict:
    """Per sample of a two-sided variation: bins that up and down move the same way, their share of the summed |shift|,
    and the bins where both shifts are above SAME_DIRECTION_ERRORS of their errors."""
    import numpy as np
    if "down" not in sides:
        return {}
    record = {}
    for name in sides["up"]["samples"]:
        up, down = (sides[side]["samples"][name] for side in ("up", "down"))
        same, size = up["shift"] * down["shift"] > 0, np.abs(up["shift"]) + np.abs(down["shift"])
        clear = same & np.all([np.abs(s["shift"]) > SAME_DIRECTION_ERRORS * s["error"] for s in (up, down)], axis=0)
        record[name] = {"bins": np.flatnonzero(same).tolist(), "significant_bins": np.flatnonzero(clear).tolist(),
                        "share_of_shift": float(size[same].sum() / size.sum()) if size.any() else 0.0}
    return record


def summary_of_variation(variation: dict, sides: dict, base: dict) -> dict:
    record = {k: variation[k] for k in ("name", "kind", "events", "acts_on")}
    record.update({k: variation[k] for k in ("up", "down", "meaning") if k in variation})
    record["two_point"] = variation["one_sided"]
    record["templates"] = {name: {side: {k: r["samples"][name][k].tolist() for k in ("content", "shift", "error")}
                                  for side, r in sides.items()} for name in variation["acts_on"]}
    record["diagnostics"] = {name: {side: r["samples"][name]["diagnostics"] for side, r in sides.items()}
                             for name in variation["acts_on"]}
    record["same_direction"] = same_direction(sides, base)
    record["smoothing"] = {kind: smoothing_note(sides, kind, base["kinds"][kind]["content"]) for kind in KINDS
                           if any(r["kinds"][kind]["moves"] for r in sides.values())}
    return record


def build_templates(nominal_paths, config: dict, folder: Path) -> dict:
    """Nominal templates (base), {source: {side: result}} (results), the reader, warnings and counts of events left out."""
    warnings: list[str] = []
    reader = SampleReader(config, warnings)
    if config["working_point_column"] is None and (cut := cut_column(config)) not in (None, config["score_column"]):
        warnings.append(f"working_point {config['working_point']} is applied to the raw column {cut!r}, not to {config['score_column']!r}. If the cut "
                        "was chosen on calibrated scores, name that column in working_point_column")
    names = [s["name"] for s in config["samples"]]
    columns = [v[side] for v in config["variations"] if v["kind"] == "weights" for side in ("up", "down") if side in v]
    nominal = reader.read(nominal_paths, "nominal", list(dict.fromkeys(columns)))
    reader.note_files(nominal)
    base = nominal_templates(config, nominal)
    counts, results = [{"role": "nominal", **nominal["left_out"]}], {}
    for variation in config["variations"]:
        variation["sample_numbers"] = [names.index(name) for name in variation["acts_on"]]
        acting = select_samples(nominal, variation["sample_numbers"])
        sides = results[variation["name"]] = {}
        for side in ("up", "down"):
            if side not in variation:
                continue
            if variation["kind"] == "weights":
                varied = varied_events(acting, variation, side)
            else:
                role = f"{variation['name']}:{side}"
                varied = reader.read([folder / p for p in variation[side]], role)
                counts.append({"role": role, **varied["left_out"]})
                varied = select_samples(varied, variation["sample_numbers"])
                reader.note_files(varied)
            sides[side] = compare_side(acting, varied, variation, side, config, base, warnings)
    if reader.ranges_only:
        warnings.append(f"{len(reader.ranges_only)} file(s), for example {Path(reader.ranges_only[0]).name}: the full domain model "
                        "checked no event (domain.full_model.checked is 0 in the sidecar). Events counted as not flagged there "
                        "were compared with the feature ranges only")
    warnings += reader.training_event_warnings()
    return {"base": base, "results": results, "reader": reader, "warnings": warnings, "left_out": counts, "nominal": nominal}


def select_samples(events: dict, numbers) -> dict:
    import numpy as np
    chosen = np.isin(events["sample"], numbers)
    return {k: v if k in ("all_ids", "left_out", "paths", "unchecked", "trained") else v[chosen] for k, v in events.items()}


def run(args) -> tuple[str, dict]:
    for path in args.nominal:
        existing_file(path)
    document = read_json_object(args.config)
    try:
        import numpy  # noqa: F401
    except ImportError:
        return "missing-dependency", {"error": "numpy is required", "install": table_reader.INSTALL["numpy"]}
    config, defaults = check_config(document)
    out = Path(args.out_dir)
    present = [name for name in (WORKSPACE, SHAPE_INPUT, SUMMARY) if (out / name).exists()]
    if present:
        raise InputError(f"{out} already holds {present}; give a new folder")
    built = build_templates(args.nominal, config, Path(args.config).parent)
    base, results, reader, warnings, left_out = (built[k] for k in ("base", "results", "reader", "warnings", "left_out"))
    labels = sorted(reader.status_labels)
    warnings += hand_over.label_warnings(getattr(args, "named_status", None), labels, "the set of scored samples")
    problems = refusals(config, base, results)
    if problems:
        return "refused", {"input_status_labels": labels, "problems": problems, "warnings": warnings,
                           "error": "no Poisson model can use these templates; merge bins, use more simulation or a "
                                    "smaller variation. Nothing was clipped and nothing was written"}
    zeros = zero_contents(base, results)
    warnings += template_warnings(config, base, built["nominal"], results, zeros)
    workspace = workspace_document(config, base, results)
    shape_input, reasons = shape_limit_document(config, base, results)
    variations = [summary_of_variation(v, results[v["name"]], base) for v in config["variations"]]
    _, reference = reader.reference
    summary = {
        "format": "hep-ml-template-summary/1", "status_label": args.status, "input_status_labels": labels,
        "observations": {"kind": "asimov", "mu": 1.0, "exact_expectation": base["total"].tolist(),
                         "note": "workspace observations are this sum; n of the shape-limit input is rounded. Not data"},
        **{k: reference[k] for k in SAME_IN_SET}, "inputs": reader.inputs, "events_left_out": left_out,
        "config": document, "defaults_used": defaults, "bins": bin_table(config),
        "nominal": {name: {"kind": entry["kind"], "events": base["samples"][name]["events"],
                           "content": base["samples"][name]["content"].tolist(),
                           "mc_error": base["samples"][name]["error"].tolist(),
                           "training_domain": base["samples"][name]["training_domain"]}
                    for entry in config["samples"] for name in (entry["name"],)},
        "variations": variations, "zero_contents": zeros,
        "shape_limit_input": {"written": shape_input is not None, "reasons": reasons,
                              "not_included": ["MC error of the signal"]},
        "warnings": warnings}
    files = {WORKSPACE: workspace, **({SHAPE_INPUT: shape_input} if shape_input else {}), SUMMARY: summary}
    texts = {name: json.dumps(content, indent=1, allow_nan=False) + "\n" for name, content in files.items()}
    try:
        out.mkdir(parents=True, exist_ok=True)
        for name, text in texts.items():
            (out / name).write_text(text, encoding="utf-8")
    except OSError as exc:
        raise InputError(f"cannot write to {out}: {exc}") from None
    amplified = sorted(((max(d["largest_relative_shift"]["value"] for sides in v["diagnostics"].values()
                             for d in sides.values()), v["name"]) for v in variations), reverse=True)
    return "ok", {"input_status_labels": labels, "files": [str(out / name) for name in files],
                  "shape_limit_input": summary["shape_limit_input"], "defaults_used": defaults,
                  "largest_relative_bin_shift": [{"variation": name, "value": value} for value, name in amplified],
                  "nominal_training_domain": {name: s["training_domain"] for name, s in base["samples"].items()},
                  "diagnostics": {v["name"]: v["diagnostics"] for v in variations}, "warnings": warnings}


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--nominal", required=True, nargs="+", metavar="FILE",
                        help="nominal scored sample, one or more files (CSV of apply_bdt.py or assets/inference.py)")
    parser.add_argument("--config", required=True, metavar="FILE",
                        help="JSON: bins, labels of the samples, variations (see above)")
    parser.add_argument("--out-dir", required=True, help="new folder for the templates and the summary")
    add_status_argument(parser)
    args = hand_over.parse_with_label(parser, argv)
    try:
        status, report = run(args)
    except (InputError, table_reader.TableError) as exc:
        status, report = "rejected", {"error": str(exc)}
    print(json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False))
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Turn systematic variations, scored by one frozen model, into binned templates.

Purpose: the nominal scored sample and its variations become templates with the Monte Carlo error of each difference,
as input of a fit in hep-statistics. Shape-changing variations are scored again by the same model, so that events move
between the score bins; weight-only variations are columns of the nominal sample.
Method: <plugin root>/skills/hep-ml/references/ml-analysis-decorrelation-and-systematics.md (Systematic variations as templates)

Input: scored samples (CSV with its sidecar FILE.json) of scripts/apply_bdt.py or assets/inference.py. All of them must
name the same model hash, calibration and fold rule. Weights are signed and already normalized to the expected yield.
Samples of real data are refused: no output of this tool holds observed counts.

--config: a JSON object. Paths in it are relative to its folder. Required:
  score_column      "score", "calibrated_score" or a class column such as "score_top"
  score_edges       rising bin edges; a bin holds low <= score < high, the last one also its upper edge
  label_column      column of the true class (kept with --keep-columns)
  weight_column     column of the event weight, or null for weight 1
  samples           [{"name": , "kind": "signal" or "background", "labels": [label texts]}, ...]
  variations        [...], one entry per systematic source, each with a "name" (its fit parameter):
    {"kind": "rescored", "up": FILE or [FILES], "down": the same (optional), "events": "same-events" or "independent"}
        same-events: the varied sample holds the nominal events (matched by sample and id); events that only one of the
        two holds are allowed. independent: another production; equal ids are then no match.
    {"kind": "weights", "up": COLUMN, "down": COLUMN (optional), "meaning": "weight" (default) or "factor"}
    both: "acts_on": [sample names], default all samples. Without "down" the variation is one-sided.
Optional, with the default:
  second_observable null, or {"column": , "edges": } for bins in score times this observable
  group_column      null, or the column that names the collision when it has several rows (jets, counter-events)
  other_labels      [] labels in the files that belong to no sample and are left out
  outside_edges, missing_score   "refuse", or "leave-out" for events outside the edges, or without a score
  empty_background  "refuse", or "allow" for bins in which no background is expected
  working_point     null, or a cut: the efficiency of score >= cut is compared
  interpolation     "code4p" or "code0", of the shape-limit input
  channel, poi      "classifier_score", "mu"

Output in --out-dir (none of these files may exist yet):
  workspace.json         HistFactory JSON for pyhf. One parameter per source, also when it moves several samples; one
                         staterror for the channel. Its observations are the expected sum (Asimov), never data.
  shape_limit_input.json for skills/hep-statistics/scripts/syst_templates.py, only when that format can hold the set
                         (a source moves signal or background, not both; size limits); otherwise the summary says why.
                         Its counts n are the rounded expectation, a placeholder.
  template_summary.json  bins, templates, errors of the differences, diagnostics, inputs with hashes, defaults_used.
stdout: one JSON object with "status", "status_label" (--status), "input_status_labels", files, warnings, diagnostics.
Exit codes: 0 ok; 1 refused (a negative or empty expectation; nothing written); 2 bad input (nothing written);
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
import table_reader  # noqa: E402

FORMAT = "hep-ml-scored-sample/1"
SAME_IN_SET = ("model_hash", "calibration", "fold_rule")
WORKSPACE, SHAPE_INPUT, SUMMARY = "workspace.json", "shape_limit_input.json", "template_summary.json"
KINDS = ("signal", "background")
SHAPE_YIELD_MAX, SHAPE_MC_STAT_MAX = 1e6, 100.0   # signal and shifted yields, mc_stat per bin: likelihood_limits._load_shape
ROUNDING = 1e-12                # a sum of weights below this share of the sum of |w| is zero
MATCH_CORRELATION = 0.5         # [Proposal] score correlation of equal ids that contradicts the declared "events"
LARGE_MC_ERROR = 0.2            # [Proposal] relative MC error of a bin above which a Gaussian staterror is doubtful
PARAMETER_RANGE = 5.0           # pyhf's default bound of a constrained shape parameter
CHUNK_ROWS = 200_000
DEFAULTS = {"second_observable": None, "group_column": None, "other_labels": [], "outside_edges": "refuse",
            "missing_score": "refuse", "empty_background": "refuse", "working_point": None, "interpolation": "code4p",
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
    for key, allowed in CHOICES.items():
        if config[key] not in allowed:
            raise InputError(f"{key}: need one of {', '.join(allowed)}")
    config["score_edges"] = check_edges(config["score_edges"], "score_edges")
    if config["working_point"] is not None and not is_number(config["working_point"]):
        raise InputError("working_point: need a number or null")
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
    if side["sample_kind"] == "data":
        raise InputError(f"{path}: a sample of data; templates are made from simulation")
    return side


def without_nulls(value):
    """The interface allows a null and an absent key for the same statement (fold_rule.fallback)."""
    return {k: v for k, v in value.items() if v is not None} if isinstance(value, dict) else value


class SampleReader:
    """Reads scored samples of one template set and refuses the first one that does not belong to it."""

    def __init__(self, config: dict, warnings: list[str]) -> None:
        self.config, self.warnings = config, warnings
        self.reference: tuple[Path, dict] | None = None
        self.inputs: list[dict] = []
        self.status_labels: set[str] = set()

    def check_member(self, path: Path) -> dict:
        side = sidecar_of(path)
        if self.reference is None:
            self.reference = path, side
        first, wanted = self.reference
        different = [k for k in SAME_IN_SET if without_nulls(side[k]) != without_nulls(wanted[k])]
        if different:
            raise InputError(f"{path} and {first} differ in {', '.join(different)}: templates of one set need one frozen "
                             "model, one calibration and one fold rule")
        score = self.config["score_column"]
        if score not in side["score_columns"] + side["calibrated_score_columns"]:
            raise InputError(f"{path}: score_column {score!r} is no score column of the sample")
        if side["sample_kind"] is None:
            self.warnings.append(f"{path.name}: the kind of the sample is not declared; it is taken as simulation")
        self.status_labels.add(str(side["status_label"]))
        return side

    def read(self, paths, role: str, weight_columns=()) -> dict:
        """The rows of all files that belong to a sample of the configuration, as arrays.

        weight_columns: columns of weight variations, NaN in a file that lacks them (the caller refuses them for the
        samples a variation acts on)."""
        import numpy as np
        config, second = self.config, self.config["second_observable"]
        text = [c for c in ("id", "out_of_domain", config["score_column"], config["label_column"],
                            config["group_column"]) if c]
        numeric = [c for c in (config["weight_column"], second and second["column"]) if c]
        parts = []
        for number, path in enumerate(paths):
            path = existing_file(path)
            side = self.check_member(path)
            columns = table_reader.table_columns(path)
            present = [c for c in weight_columns if c in columns]
            wanted = list(dict.fromkeys([*text, *numeric, *present]))
            clash = sorted(set(text) & {*numeric, *present})
            if clash:
                raise InputError(f"column(s) {clash} are used as text (id, score, label, group) and as weight or observable")
            rows = 0
            for chunk in table_reader.iter_table(path, wanted, as_stored=text, chunk_rows=CHUNK_ROWS):
                size = len(chunk["id"])
                part = {"id": chunk["id"], "label": chunk[config["label_column"]],
                        "score": self.score_values(path, chunk[config["score_column"]], rows),
                        "flagged": chunk["out_of_domain"] == "1", "file": np.full(size, number),
                        "weight": chunk[config["weight_column"]] if config["weight_column"] else np.ones(size)}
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
                                "sample_kind": side["sample_kind"], "status_label": side["status_label"]})
        events = {key: np.concatenate([p[key] for p in parts]) for key in parts[0]}
        return self.select(events, role, len(paths))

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

    def select(self, events: dict, role: str, files: int) -> dict:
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
        all_ids = (events["id"], events["sample"]) if files == 1 else None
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
            raise InputError(f"{role}: an id occurs twice within one sample")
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
    if same_events and nominal["all_ids"] and varied["all_ids"]:
        check_labels_agree(nominal["all_ids"], varied["all_ids"], what)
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

    def column(name, empty):
        rows = []
        for events, index, there in ((nominal, origin, in_nominal), (varied, partner, in_varied)):
            values = np.full(len(index), empty, dtype=np.asarray(events[name]).dtype)
            values[there] = events[name][index[there]]
            rows.append(values)
        return rows
    pairs = {"in_nominal": in_nominal, "in_varied": in_varied, "matched": matched}
    for name, empty in (("weight", 0.0), ("bin", -1), ("score", np.nan)):
        pairs[f"{name}_nominal"], pairs[f"{name}_varied"] = column(name, empty)
    samples = column("sample", -1)
    pairs["sample"] = np.where(in_nominal, *samples)
    if "group" in nominal:
        groups, code = np.unique(np.concatenate([nominal["group"], varied["group"]]), return_inverse=True)
        left, right = np.full(len(origin), -1), np.full(len(origin), -1)
        left[in_nominal], right[in_varied] = code[:n][origin[in_nominal]], code[n:][partner[in_varied]]
        both = in_nominal & in_varied
        if (left[both] != right[both]).any():
            raise InputError(f"{what}: an event has another value of group_column than in the nominal sample")
        pairs["group"] = np.where(in_nominal, left, right + (0 if same_events else len(groups)))
    return pairs


def check_labels_agree(nominal, varied, what: str) -> None:
    """In one file ids are unique, so an id with another sample in the varied file is a changed label."""
    import numpy as np
    _, a, b = np.intersect1d(nominal[0], varied[0], assume_unique=False, return_indices=True)
    changed = nominal[1][a] != varied[1][b]
    if changed.any():
        raise InputError(f"{what}: {int(changed.sum())} event(s) have another label than in the nominal sample, "
                         f"for example id {str(nominal[0][a][changed][0])!r}")


def poisson_error(pairs: dict, chosen, values) -> float:
    """The standard error of a sum of one value per event, for a Poisson number of events: the root of the sum of the
    squares, of the events or, with a correlation group, of the sums per group."""
    import numpy as np
    if "group" in pairs:
        _, code = np.unique(pairs["group"][chosen], return_inverse=True)
        values = np.bincount(code, weights=values)
    return math.sqrt(float((values ** 2).sum()))


def bin_shift(pairs: dict, chosen, bins: int) -> tuple:
    """(shift, error) per bin of the chosen events: d = varied weight - nominal weight of each event in each bin."""
    import numpy as np
    w0, w1 = pairs["weight_nominal"][chosen], pairs["weight_varied"][chosen]
    b0, b1 = pairs["bin_nominal"][chosen], pairs["bin_varied"][chosen]
    index, stays = np.arange(len(w0)), b0 == b1
    rows = np.concatenate([index[stays], index[~stays], index[~stays]])
    place = np.concatenate([b0[stays], b0[~stays], b1[~stays]])
    change = np.concatenate([w1[stays] - w0[stays], -w0[~stays], w1[~stays]])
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
    change = w1 - w0
    error = poisson_error(pairs, chosen, change)
    total = float(w0.sum())
    return {"absolute": float(change.sum()), "error": error, "relative": float(change.sum()) / total if total else None}


def efficiency_change(pairs: dict, chosen, cut: float) -> dict | None:
    """Efficiency of score >= cut in both samples, over all scored events, and the error of its change (linear in the
    weights); None without a positive sum of weights."""
    import numpy as np
    values, influence = {}, 0.0
    for side, sign in (("nominal", -1.0), ("varied", 1.0)):
        weight = pairs[f"weight_{side}"][chosen]
        passed = np.nan_to_num(pairs[f"score_{side}"][chosen], nan=-np.inf) >= cut
        total = float(weight.sum())
        if not total > 0.0:
            return None
        values[side] = float(weight[passed].sum()) / total
        influence = influence + sign * (passed - values[side]) * weight / total
    return {**values, "change": values["varied"] - values["nominal"], "error": poisson_error(pairs, chosen, influence)}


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
        flagged = varied["flagged"][varied["sample"] == number]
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
                "out_of_domain_events": int(flagged.sum())}}
        if variation["kind"] == "rescored":
            check_match(nominal, varied, pairs["matched"], number, name, variation, what, warnings)
    for kind in KINDS:
        numbers = [i for i in variation["sample_numbers"] if config["samples"][i]["kind"] == kind]
        shift, error = bin_shift(pairs, np.isin(pairs["sample"], numbers), bins)
        result["kinds"][kind] = {"shift": shift, "error": error, "moves": bool((shift != 0).any() or (error > 0).any())}
    return result


def check_match(nominal, varied, matched, number, name, variation, what, warnings) -> None:
    """Does the declared relation of the events fit the ids and scores?"""
    import numpy as np
    chosen = nominal["sample"][matched["nominal"]] == number
    a, b = nominal["score"][matched["nominal"][chosen]], varied["score"][matched["varied"][chosen]]
    same = variation["events"] == "same-events"
    if same and not len(a):
        raise InputError(f"{what}: declared same-events, but no id of the sample {name!r} is in the nominal sample")
    if len(a) < 30 or a.std() == 0 or b.std() == 0:
        return
    correlation = float(np.corrcoef(a, b)[0, 1])
    if same and correlation < MATCH_CORRELATION:
        warnings.append(f"{what}, {name}: the scores of equal ids have the correlation {correlation:.2f}. If this is "
                        "another production with the same numbering, declare it independent: the errors are too small")
    if not same and correlation > MATCH_CORRELATION:
        warnings.append(f"{what}, {name}: declared independent, but the scores of {len(a)} equal ids have the correlation "
                        f"{correlation:.2f}. If these are the same events, declare same-events: the errors are too large")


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
    return found


def zero_content_at(nominal, content) -> float | None:
    """The smallest |theta| >= 1 at which a bin that has content reaches zero, by linear extrapolation."""
    falling = (nominal > 0) & (content < nominal)
    return float((nominal[falling] / (nominal[falling] - content[falling])).min()) if falling.any() else None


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
        base["samples"][entry["name"]] = {"content": content, "error": error, "events": int(chosen.sum())}
    for kind in KINDS:
        members = [i for i, s in enumerate(config["samples"]) if s["kind"] == kind]
        content, error = contents(nominal, np.isin(nominal["sample"], members), bins)
        base["kinds"][kind] = {"content": content, "error": error}
    base["total"] = sum(s["content"] for s in base["samples"].values())
    return base


def template_warnings(config: dict, base: dict, nominal: dict, results: dict) -> list[str]:
    import numpy as np
    found = []
    variance = sum(s["error"] ** 2 for s in base["samples"].values())
    relative = np.sqrt(variance) / base["total"]
    large = [int(i) for i in np.flatnonzero(relative > LARGE_MC_ERROR)]
    if large:
        found.append(f"bins {large}: the MC error is above {LARGE_MC_ERROR:.0%} of the content; the Gaussian staterror is "
                     "doubtful there. Merge bins or use more simulation")
    empty = [int(i) for i in np.flatnonzero(base["kinds"]["background"]["content"] <= 0)]
    if empty:
        found.append(f"bins {empty}: no background is expected, and the fit has no uncertainty for that")
    if "group" in nominal:
        order = np.unique(np.stack([np.unique(nominal["group"], return_inverse=True)[1], nominal["sample"]]), axis=1)[0]
        spanning = int((np.bincount(order) > 1).sum()) if order.size else 0
        if spanning:
            found.append(f"{spanning} group(s) have rows in more than one sample; staterror adds the samples in quadrature "
                         "and does not know their correlation")
    for source, sides in results.items():
        for side, result in sides.items():
            for name, sample in result["samples"].items():
                theta = zero_content_at(base["samples"][name]["content"], sample["content"])
                if theta is not None and theta < PARAMETER_RANGE:
                    found.append(f"{source}, {side}, {name}: a bin reaches zero at |theta| = {theta:.2f}, inside the usual "
                                 f"range of {PARAMETER_RANGE:g}; see syst_templates.py positivity")
        if not any(moves_sample(sides, name) for name in sides["up"]["samples"]):
            found.append(f"{source} changes nothing: it has no modifier in the outputs")
    return found


def summary_of_variation(variation: dict, sides: dict, base: dict) -> dict:
    record = {k: variation[k] for k in ("name", "kind", "events", "acts_on")}
    record.update({k: variation[k] for k in ("up", "down", "meaning") if k in variation})
    record["two_point"] = variation["one_sided"]
    record["templates"] = {name: {side: {k: r["samples"][name][k].tolist() for k in ("content", "shift", "error")}
                                  for side, r in sides.items()} for name in variation["acts_on"]}
    record["diagnostics"] = {name: {side: r["samples"][name]["diagnostics"] for side, r in sides.items()}
                             for name in variation["acts_on"]}
    record["smoothing"] = {kind: smoothing_note(sides, kind, base["kinds"][kind]["content"]) for kind in KINDS
                           if any(r["kinds"][kind]["moves"] for r in sides.values())}
    return record


def build_templates(nominal_paths, config: dict, folder: Path) -> tuple[dict, dict, SampleReader, list[str], list[dict]]:
    """(nominal templates, {source: {side: result}}, reader, warnings, left-out counts)"""
    warnings: list[str] = []
    reader = SampleReader(config, warnings)
    names = [s["name"] for s in config["samples"]]
    columns = [v[side] for v in config["variations"] if v["kind"] == "weights" for side in ("up", "down") if side in v]
    nominal = reader.read(nominal_paths, "nominal", list(dict.fromkeys(columns)))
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
            sides[side] = compare_side(acting, varied, variation, side, config, base, warnings)
    return base, results, reader, warnings + template_warnings_if_valid(config, base, nominal, results), counts


def template_warnings_if_valid(config, base, nominal, results) -> list[str]:
    """No warnings about templates that are refused anyway."""
    return [] if refusals(config, base, results) else template_warnings(config, base, nominal, results)


def select_samples(events: dict, numbers) -> dict:
    import numpy as np
    chosen = np.isin(events["sample"], numbers)
    return {k: v if k in ("all_ids", "left_out") else v[chosen] for k, v in events.items()}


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
    base, results, reader, warnings, left_out = build_templates(args.nominal, config, Path(args.config).parent)
    labels = sorted(reader.status_labels)
    problems = refusals(config, base, results)
    if problems:
        return "refused", {"input_status_labels": labels, "problems": problems, "warnings": warnings,
                           "error": "no Poisson model can use these templates; merge bins, use more simulation or a "
                                    "smaller variation. Nothing was clipped and nothing was written"}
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
                           "mc_error": base["samples"][name]["error"].tolist()}
                    for entry in config["samples"] for name in (entry["name"],)},
        "variations": variations,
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
                  "diagnostics": {v["name"]: v["diagnostics"] for v in variations}, "warnings": warnings}


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--nominal", required=True, nargs="+", metavar="FILE",
                        help="nominal scored sample, one or more files (CSV of apply_bdt.py or assets/inference.py)")
    parser.add_argument("--config", required=True, metavar="FILE",
                        help="JSON: bins, labels of the samples, variations (see above)")
    parser.add_argument("--out-dir", required=True, help="new folder for the templates and the summary")
    add_status_argument(parser)
    args = parser.parse_args(argv)
    try:
        status, report = run(args)
    except (InputError, table_reader.TableError) as exc:
        status, report = "rejected", {"error": str(exc)}
    print(json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False))
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())

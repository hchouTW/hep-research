#!/usr/bin/env python3
"""Trigger rates and bandwidths of a menu from recorded events: OR, unique and per path, by stage and prescale column.

Input (JSON, --input; file names are relative to its folder):
  {"table_id": name,
   "streams": {id: {"bytes": size} | {"column": size column} | "unknown"},      event size in bytes in each output stream
   "stages": [{"id", "event_size"?: as a stream, "budget"?: {"headroom", "rate_hz"?, "bandwidth_Bps"?},
               "paths": [{"id", "streams": [ids], "column"?: bit column (default: the id), "seeds"?: [paths of earlier stages]}]}],
   "samples": [{"id", "status": [artifact labels], "source_class": zero-bias | enhanced-bias-weighted | unbiased-stream |
                simulation, "live_time_s", "weight_column": name or null, "recording": see below,
                "file": .csv .npz .json .root, "tree"? (ROOT), or "events": {column: [values]}}],
   "columns": [{"id", "prescales": {path: integer, 0 = off}, "prescale_model": coherent | independent-random, and
                "samples": [ids], or "extrapolation": {"variable", "target", "form", "points": [{"value", "samples": [ids]}],
                "alternatives"?: [forms], "form_relative_uncertainty"?: number}}]}
  recording: {"trigger": "random", "prescale": d}   events taken whatever they fire, one of d
             {"trigger": "weights"}                 weight_column holds everything that undoes the selection of the sample
             {"trigger": "menu", "bits": "raw", "prescales": {path: d}, "prescale_model"}   kept by the paths they fire; the
                                                    bits are those before the prescales
             {"trigger": "menu", "bits": "after-prescale", "prescales": {path: d}}   the bits say which paths kept the event;
                                                    only rates at these prescales can be given
A stage whose paths write to no stream needs event_size. Nothing has a silent default: what is missing is an error, and only
a size or a budget limit may be "unknown" (the results that need it are then "unknown").

Method: rate = sum(w f)/T and its uncertainty sqrt(sum((w f)^2))/T, for the live time T, the event weight w (bias-undoing
weight, times d of a random trigger, or over the probability that the recording menu kept the event) and the probability f that the
menu of the column keeps the event. T is the sum over the samples of a column.
- independent-random prescales: f = 1 - prod(1 - 1/d_i) over the fired paths; coherent (one random number per event and stage):
  f = max(1/d_i). Prescale decisions of different stages are independent.
- unique rate of a path: events that only this path keeps, after the prescales.
- bandwidth: an event counts once in every output stream that one of its keeping paths writes to; weight and size are summed event by event.
- a path with seeds needs one of them to have kept the event. With a prescaled seed the kept patterns are enumerated.
- rates are per unit of live time. The recorded rate is lower by the live fraction, which is not computed here.
- a quantity without any event has the uncertainty "unknown", not 0; a path that is switched off has the rate 0 exactly.
- extrapolation in one condition variable x: proportional (a x), quadratic-through-origin (a x + b x^2), linear-with-constant
  (c + a x, c for noise) or quadratic-with-constant. Generalized least squares on the OR rates of the points; the same point coefficients are
  applied to every quantity, so that patterns, paths and OR stay consistent. The statistical uncertainty is propagated from the points;
  that of the form is the largest deviation of the alternatives, or the stated one, otherwise "unknown".
- budget: used <= limit * (1 - headroom), judged on the central value; margin_in_uncertainties tells how close it is.
Samples with different status labels or source classes are refused. Simulated rates get the label provisional.

Output: one JSON report with ok, status, columns, and rate_table, a trigger-rate-table/1 document (contracts/trigger_design.py
rate-table FILE checks it); --table-out writes that document alone. Overlaps are for display: they do not fix the OR of three paths.
Exit codes: 0 ok; 1 a budget is exceeded, or the input is refused; 2 bad input; 3 uproot is missing, or a budget cannot be judged.
Needs NumPy; SciPy for extrapolation; uproot only for ROOT files.
Usage: trigger_rate.py --input MENU.json [--table-out TABLE.json]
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
import re
import sys
import zipfile
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
sys.path.insert(0, str(PLUGIN))
from core.status import ARTIFACT_LABELS, exit_code  # noqa: E402

LABEL = "[General method]"
TOOL = "skills/hep-detector/scripts/trigger_rate.py"
IDENTIFIER = re.compile(r"(?!unknown$)[A-Za-z0-9][A-Za-z0-9_.:-]*")
SOURCE_CLASSES = ("zero-bias", "enhanced-bias-weighted", "unbiased-stream", "simulation")
MODELS = ("coherent", "independent-random")
FORMS = {"proportional": (1,), "quadratic-through-origin": (1, 2), "linear-with-constant": (0, 1), "quadratic-with-constant": (0, 1, 2)}
BUDGET_LIMITS = {"rate_hz": "or_rate_hz", "bandwidth_Bps": "bandwidth_Bps"}
MAX_OUTCOMES = 4096           # kept patterns enumerated for one raw pattern with prescaled seeds
FEW_EFFECTIVE_EVENTS = 10.0   # Kish size below which the symmetric uncertainty is flagged
POOR_FIT = 0.01               # p-value below which the form does not describe the points
ROUNDING = 1e-12


class InputError(ValueError):
    """unusable input: exit 2"""


class Refusal(ValueError):
    """the input is readable, but the result would not be valid: exit 1"""


class MissingDependency(RuntimeError):
    """an optional package is needed for this input: exit 3"""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"ok": False, "status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


# ------------------------------------------------------------------------------------------------- reading
def fields(doc, where, required, optional=()) -> dict:
    """doc, when it is an object with exactly the known keys."""
    if not isinstance(doc, dict):
        raise InputError(f"{where}: an object is needed")
    missing, unknown = [k for k in required if k not in doc], sorted(set(doc) - {*required, *optional}, key=str)
    if missing or unknown:
        raise InputError(f"{where}: " + "; ".join([f"missing {', '.join(missing)}"] * bool(missing) + [f"unknown keys {unknown}"] * bool(unknown)))
    return doc


def number(value, where, low=None, above=None, high=None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not abs(value) < 1e100:
        raise InputError(f"{where}: a finite number is needed")
    if low is not None and value < low or above is not None and value <= above or high is not None and value > high:
        limits = [f"{sign} {limit:g}" for sign, limit in ((">=", low), (">", above), ("<=", high)) if limit is not None]
        raise InputError(f"{where}: {value:g} is not {' and '.join(limits)}")
    return float(value)


def whole(value, where, low=0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= 10 ** 15:
        raise InputError(f"{where}: an integer >= {low} is needed")
    return value


def choice(value, where, allowed) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise InputError(f"{where}: one of {', '.join(allowed)} is needed")
    return value


def identifier(value, where) -> str:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise InputError(f"{where}: a name of letters, digits and _ . : - is needed")
    return value


def items(value, where, empty=False) -> list:
    if not isinstance(value, list) or not (value or empty):
        raise InputError(f"{where}: a {'' if empty else 'non-empty '}list is needed")
    return value


def distinct(names, where) -> list:
    names = list(names)
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise InputError(f"{where}: {', '.join(twice)} listed twice")
    return names


def read_table(path, names, tree=None) -> dict:
    """{column: values} of the wanted columns of a .csv, .npz, .json or .root file."""
    path = Path(path)
    kind = path.suffix.lower()
    try:
        if kind == ".csv":
            with path.open(newline="", encoding="utf-8-sig") as stream:
                reader = csv.DictReader(stream, strict=True)
                header = reader.fieldnames or []
                distinct(header, f"{path}: header")
                rows = list(reader)
            if any(None in row or None in row.values() for row in rows):
                raise InputError(f"{path}: a row has not as many fields as the header")
            table = {name: [row[name] for row in rows] for name in header if name in names}
        elif kind == ".npz":
            with np.load(path, allow_pickle=False) as archive:
                table = {name: archive[name] for name in archive.files if name in names}
        elif kind == ".json":
            table = json.loads(path.read_text(encoding="utf-8"))
        elif kind == ".root":
            table = read_root(path, names, tree)
        else:
            raise InputError(f"{path}: use .csv, .npz, .json or .root")
    except InputError:
        raise
    except (OSError, ValueError, KeyError, EOFError, RecursionError, csv.Error, zipfile.BadZipFile) as exc:
        raise InputError(f"cannot read {path}: {exc}") from None
    if not isinstance(table, dict):
        raise InputError(f"{path}: an object of columns is needed")
    return table


def read_root(path, names, tree) -> dict:
    if not isinstance(tree, str):
        raise InputError(f"{path}: name the tree of a ROOT file")
    if not path.is_file():
        raise InputError(f"cannot read {path}: no such file")
    try:
        import uproot
    except ImportError:
        raise MissingDependency(f"{path}: ROOT files need the package uproot; install it, or convert the tree to .npz or .csv") from None
    with uproot.open(path) as source:
        branches = source[tree]
        return branches.arrays([n for n in names if n in branches], library="np")


def column_values(table, name, where) -> np.ndarray:
    """One column as finite numbers."""
    if name not in table:
        raise InputError(f"{where}: column '{name}' is missing")
    try:
        raw = np.asarray(table[name])
        if raw.dtype.kind in "US":
            raw = np.array([{"true": "1", "false": "0"}.get(v.strip().lower(), v) for v in raw.tolist()])
        values = raw.astype(float) if raw.dtype.kind in "biufUS" else None
    except (ValueError, OverflowError, TypeError):
        values = None
    if values is None or values.ndim != 1 or not np.all(np.abs(values) < 1e100):
        raise InputError(f"{where}: column '{name}' must hold one finite number per event")
    return values


# ------------------------------------------------------------------------------------------ menu and samples
def read_size(value, where):
    """{"bytes": number} | {"column": name} | "unknown"."""
    if value == "unknown":
        return value
    if isinstance(value, dict) and set(value) == {"bytes"}:
        return {"bytes": number(value["bytes"], f"{where}.bytes", low=0)}
    if isinstance(value, dict) and set(value) == {"column"} and isinstance(value["column"], str):
        return value
    raise InputError(f"{where}: give {{\"bytes\": size}}, {{\"column\": name}} or \"unknown\"")


def read_menu(doc) -> dict:
    """Paths of all stages in order, and the stages with their path positions, sizes and budgets."""
    if not isinstance(doc["streams"], dict):
        raise InputError("streams: an object is needed")
    sizes = {("stream", identifier(k, "streams")): read_size(v, f"streams.{k}") for k, v in doc["streams"].items()}
    paths, stages = [], []
    for s, stage in enumerate(items(doc["stages"], "stages")):
        fields(stage, f"stages[{s}]", ("id", "paths"), ("event_size", "budget"))
        name = identifier(stage["id"], f"stages[{s}].id")
        earlier = [p["id"] for p in paths]
        first = len(paths)
        for i, path in enumerate(items(stage["paths"], f"stage {name}: paths")):
            where = f"stage {name}: paths[{i}]"
            fields(path, where, ("id", "streams"), ("column", "seeds"))
            seeds = distinct([identifier(v, f"{where}.seeds") for v in items(path.get("seeds", []), f"{where}.seeds", empty=True)], f"{where}.seeds")
            streams = distinct([identifier(v, f"{where}.streams") for v in items(path["streams"], f"{where}.streams", empty=True)], f"{where}.streams")
            for value in streams:
                if ("stream", value) not in sizes:
                    raise InputError(f"{where}: stream '{value}' has no entry in streams")
            for value in seeds:
                if value not in earlier:
                    raise InputError(f"{where}: seed '{value}' is not a path of an earlier stage")
            identity = identifier(path["id"], f"{where}.id")
            paths.append({"id": identity, "streams": streams, "seeds": [earlier.index(v) for v in seeds],
                          "column": path.get("column", identity)})
            if not isinstance(paths[-1]["column"], str):
                raise InputError(f"{where}.column: a column name is needed")
        members = list(range(first, len(paths)))
        written = [bool(paths[i]["streams"]) for i in members]
        if any(written) and not all(written):
            raise InputError(f"stage {name}: either every path or no path writes to an output stream; for a mixed stage, list the readout as a stream of its own")
        if any(written) == ("event_size" in stage):
            raise InputError(f"stage {name}: event_size is needed when its paths write to no stream, and only then")
        if not any(written):
            sizes["stage", name] = read_size(stage["event_size"], f"stage {name}: event_size")
            targets = [("stage", name)]
        else:
            targets = [("stream", v) for v in dict.fromkeys(v for i in members for v in paths[i]["streams"])]
        writers = np.array([[t[0] == "stage" or t[1] in paths[i]["streams"] for i in members] for t in targets])
        stages.append({"id": name, "members": members, "targets": targets, "writers": writers,
                       "budget": read_budget(stage["budget"], f"stage {name}: budget") if "budget" in stage else None})
    distinct([p["id"] for p in paths], "paths")
    distinct([s["id"] for s in stages], "stages")
    return {"paths": paths, "stages": stages, "sizes": sizes}


def read_budget(budget, where) -> dict:
    fields(budget, where, ("headroom",), BUDGET_LIMITS)
    if len(budget) < 2:
        raise InputError(f"{where}: give rate_hz or bandwidth_Bps; other limits are not judged by this tool")
    return {"headroom": number(budget["headroom"], f"{where}.headroom", low=0, high=1),
            **{k: "unknown" if budget[k] == "unknown" else number(budget[k], f"{where}.{k}", low=0) for k in BUDGET_LIMITS if k in budget}}


def read_prescales(prescales, menu, where) -> np.ndarray:
    """1/d of every path of the menu, 0 for a path that is switched off."""
    names = [p["id"] for p in menu["paths"]]
    fields(prescales, where, names)
    values = [whole(prescales[n], f"{where}.{n}") for n in names]
    return np.array([1.0 / d if d else 0.0 for d in values])


def kept_share(fired, shares, model) -> np.ndarray:
    """Probability that at least one fired path (rows of a boolean matrix) keeps the event; shares are 1/d."""
    if model == "coherent":
        return np.max(np.where(fired, shares, 0.0), axis=1, initial=0.0)
    with np.errstate(divide="ignore"):
        return -np.expm1(np.sum(np.where(fired, np.log1p(-shares), 0.0), axis=1))


def recorded_weight(recording, bits, menu, where) -> tuple:
    """(factor that undoes how the sample was recorded, 1/d at which the bits were taken or None for raw bits)."""
    if not isinstance(recording, dict):
        raise InputError(f"{where}: an object is needed")
    trigger = choice(recording.get("trigger"), f"{where}.trigger", ("random", "weights", "menu"))
    if trigger == "weights":
        fields(recording, where, ("trigger",))
        return 1.0, None
    if trigger == "random":
        fields(recording, where, ("trigger", "prescale"))
        return float(whole(recording["prescale"], f"{where}.prescale", low=1)), None
    state = choice(recording.get("bits"), f"{where}.bits", ("raw", "after-prescale"))
    fields(recording, where, ("trigger", "bits", "prescales") + ("prescale_model",) * (state == "raw"), ("prescale_model",))
    shares = read_prescales(recording["prescales"], menu, f"{where}.prescales")
    if state == "after-prescale":
        if np.any(bits[:, shares == 0]):
            raise InputError(f"{where}: an event was kept by a path that was switched off")
        return 1.0, shares
    kept = kept_share(bits, shares, choice(recording["prescale_model"], f"{where}.prescale_model", MODELS))
    if np.any(kept == 0):
        raise InputError(f"{where}: {int(np.sum(kept == 0))} events fire no path that was switched on, so this menu cannot have recorded them")
    return 1.0 / kept, None


def read_sample(sample, menu, base, place) -> dict:
    where = f"samples[{place}]"
    fields(sample, where, ("id", "status", "source_class", "live_time_s", "weight_column", "recording"), ("file", "tree", "events"))
    name = identifier(sample["id"], f"{where}.id")
    where = f"sample {name}"
    labels = distinct([choice(v, f"{where}.status", ARTIFACT_LABELS) for v in items(sample["status"], f"{where}.status")], f"{where}.status")
    source_class = choice(sample["source_class"], f"{where}.source_class", SOURCE_CLASSES)
    live_time = number(sample["live_time_s"], f"{where}.live_time_s", above=0)
    weight_column = sample["weight_column"]
    if weight_column is not None and not isinstance(weight_column, str):
        raise InputError(f"{where}.weight_column: a column name, or null for unweighted events")
    weighted = source_class == "enhanced-bias-weighted" or isinstance(sample["recording"], dict) and sample["recording"].get("trigger") == "weights"
    if weight_column is None and weighted:
        raise InputError(f"{where}: this sample needs weight_column, the weights that undo its selection")
    size_columns = {v["column"] for v in menu["sizes"].values() if isinstance(v, dict) and "column" in v}
    names = {p["column"] for p in menu["paths"]} | size_columns | ({weight_column} if weight_column else set())
    if ("file" in sample) == ("events" in sample):
        raise InputError(f"{where}: give either file or events")
    source = None
    if "file" in sample:
        if not isinstance(sample["file"], str):
            raise InputError(f"{where}.file: a file name is needed")
        source = Path(base) / sample["file"]
        table = read_table(source, names, sample.get("tree"))
    else:
        table = sample["events"]
        if not isinstance(table, dict):
            raise InputError(f"{where}.events: an object of columns is needed")
    columns = {k: column_values(table, k, where) for k in sorted(names)}
    lengths = {v.size for v in columns.values()}
    if len(lengths) != 1 or lengths == {0}:
        raise InputError(f"{where}: " + ("no events" if lengths == {0} else "the columns have different lengths"))
    bits = np.empty((lengths.pop(), len(menu["paths"])), bool)
    for i, path in enumerate(menu["paths"]):
        values = columns[path["column"]]
        if not np.all((values == 0) | (values == 1)):
            raise InputError(f"{where}: column '{path['column']}' must hold only 0 and 1")
        bits[:, i] = values == 1
    weight = np.ones(len(bits)) if weight_column is None else columns[weight_column]
    if np.any(weight <= 0):
        raise InputError(f"{where}: weights that undo a selection are positive")
    if any(np.any(columns[c] < 0) for c in size_columns):
        raise InputError(f"{where}: an event size is negative")
    factor, recorded = recorded_weight(sample["recording"], bits, menu, f"{where}: recording")
    return {"id": name, "labels": sorted(labels), "source_class": source_class, "live_time_s": live_time, "bits": bits,
            "weight": weight * factor, "sizes": {k: columns[k] for k in size_columns}, "recorded_shares": recorded,
            "digest": hashlib.sha256(source.read_bytes()).hexdigest() if source else None}


# ------------------------------------------------------------------------------------------ what a column keeps
def distinct_rows(bits) -> tuple:
    """(distinct rows of a boolean matrix, row number of every event); any number of paths."""
    packed = np.packbits(bits, axis=1)
    keys = np.ascontiguousarray(packed).view(np.dtype((np.void, packed.shape[1]))).ravel()
    _, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
    return bits[first], inverse.ravel()


def sole_share(fired, shares, model) -> np.ndarray:
    """For every path: probability that it keeps the event and no other path of the stage does."""
    kept = np.where(fired, shares, 0.0)
    out = np.empty(kept.shape)
    for i in range(kept.shape[1]):
        others = fired.copy()
        others[:, i] = False
        rest = kept_share(others, shares, model)
        out[:, i] = np.maximum(kept[:, i] - rest, 0.0) if model == "coherent" else kept[:, i] * (1.0 - rest)
    return out


def subset_shares(eligible, shares, model) -> dict:
    """{kept paths: probability} of one stage for the paths that may keep an event."""
    if model == "coherent":
        out, order = {}, sorted(eligible, key=lambda i: -shares[i])
        for n in range(len(order) + 1):  # the random number lies between the shares of path n and n + 1
            high = shares[order[n - 1]] if n else 1.0
            low = shares[order[n]] if n < len(order) else 0.0
            if high > low:
                out[frozenset(order[:n])] = high - low
        return out
    out = {frozenset(): 1.0}
    for i in eligible:
        following = {}
        for kept, probability in out.items():
            for subset, factor in ((kept | {i}, shares[i]), (kept, 1.0 - shares[i])):
                if factor:
                    following[subset] = following.get(subset, 0.0) + probability * factor
        out = following
        if len(out) > MAX_OUTCOMES:
            raise Refusal(f"more than {MAX_OUTCOMES} kept patterns for one event: too many prescaled paths behind prescaled seeds")
    return out


def kept_patterns(fired, chain, paths, shares, model) -> dict:
    """{kept paths of the last stage of the chain: probability} for one raw pattern, stage after stage."""
    states = {frozenset(): 1.0}
    for stage in chain:
        following = {}
        for upstream, probability in states.items():
            eligible = [i for i in stage["members"] if fired[i] and (not paths[i]["seeds"] or upstream & set(paths[i]["seeds"]))]
            for kept, factor in subset_shares(eligible, shares, model).items():
                key = kept if stage is chain[-1] else upstream | kept
                following[key] = following.get(key, 0.0) + probability * factor
        states = following
        if len(states) > MAX_OUTCOMES:
            raise Refusal(f"more than {MAX_OUTCOMES} kept patterns for one event: too many prescaled paths behind prescaled seeds")
    return states


def stage_acceptance(bits, stage, menu, shares, model, after_prescale) -> dict:
    """Probabilities with which the menu of a column keeps the events of each distinct pattern in one stage.

    row: pattern number of every event; any, path, sole, target: probability per pattern that the stage, a path, only that path, or
    a path writing to an output keeps the event; overlaps: rates of the patterns -> rates kept by both paths of a pair;
    sets, weights: the bit patterns of the rate table and the share of each event pattern in them (None: they are the same).
    """
    paths, members = menu["paths"], stage["members"]
    own = shares[members]
    if after_prescale:
        rows, row = distinct_rows(bits[:, members])
        own, model = np.ones(len(members)), "coherent"
    else:
        needed = seed_closure(members, paths)
        prescaled = [i for i in needed if shares[i] not in (0.0, 1.0)]
        if prescaled:
            return enumerated_acceptance(bits, stage, menu, shares, model, needed)
        live = bits.copy()
        for i in sorted({*needed, *members}):  # a seed counts when it is on and has kept the event
            seeds = paths[i]["seeds"]
            if seeds:
                live[:, i] &= np.any(live[:, seeds] & (shares[seeds] > 0), axis=1)
        rows, row = distinct_rows(live[:, members])
    kept = np.where(rows, own, 0.0)

    def overlaps(rates) -> np.ndarray:
        if model == "coherent":
            return np.array([rates @ np.minimum(kept[:, [i]], kept) for i in range(len(members))])
        both = (kept * rates[:, None]).T @ kept
        np.fill_diagonal(both, rates @ kept)
        return both
    return {"row": row, "any": kept_share(rows, own, model), "path": kept, "sole": sole_share(rows, own, model), "overlaps": overlaps,
            "target": np.stack([kept_share(rows & w, own, model) for w in stage["writers"]], axis=1),
            "sets": rows, "weights": None, "state": "after-prescale" if after_prescale else "raw"}


def seed_closure(members, paths) -> list:
    """Positions of all paths that seed the members, directly or through other seeds."""
    found, waiting = set(), [s for i in members for s in paths[i]["seeds"]]
    while waiting:
        i = waiting.pop()
        if i not in found:
            found.add(i)
            waiting += paths[i]["seeds"]
    return sorted(found)


def enumerated_acceptance(bits, stage, menu, shares, model, needed) -> dict:
    members = stage["members"]
    used = [*needed, *members]
    chain = [{**s, "members": [i for i in s["members"] if i in used]} for s in menu["stages"]]
    chain = [s for s in chain if s["members"]]
    chain = chain[:next(n for n, s in enumerate(chain) if s["id"] == stage["id"]) + 1]
    rows, row = distinct_rows(bits[:, used])
    outcomes = [kept_patterns(dict(zip(used, fired, strict=True)), chain, menu["paths"], shares, model) for fired in rows.tolist()]
    patterns = sorted({k for o in outcomes for k in o if k}, key=sorted)
    sets = np.array([[i in k for i in members] for k in patterns], bool).reshape(len(patterns), len(members))
    weights = np.array([[o.get(k, 0.0) for k in patterns] for o in outcomes]).reshape(len(rows), len(patterns))
    written = np.stack([(sets & w).any(axis=1) for w in stage["writers"]], axis=1)
    return {"row": row, "any": weights.sum(axis=1), "path": weights @ sets, "sole": weights @ (sets & (sets.sum(axis=1) == 1)[:, None]),
            "overlaps": lambda rates: (sets * (rates @ weights)[:, None]).T @ sets, "target": weights @ written,
            "sets": sets, "weights": weights, "state": "after-prescale"}


# ------------------------------------------------------------------------------------------------ estimates
def weighted_sum(contributions) -> tuple:
    """(sum u, sqrt(sum u^2)) of the contributions of independent events."""
    return float(np.sum(contributions)), math.sqrt(float(np.sum(contributions ** 2)))


def stage_estimate(samples, factors, stage, menu, shares, model) -> dict:
    """Rates and bandwidths of one stage; factors: what the sum over each sample is multiplied with (1/T, or a coefficient/T)."""
    after = [s["recorded_shares"] is not None for s in samples]
    if any(after):
        same = all(s["recorded_shares"] is not None and np.array_equal(s["recorded_shares"], shares) for s in samples)
        if not same:
            raise Refusal("bits taken after the prescales give rates only at the prescales they were recorded with")
    bits = np.concatenate([s["bits"] for s in samples])
    value = np.concatenate([s["weight"] * f for s, f in zip(samples, factors, strict=True)])
    acceptance = stage_acceptance(bits, stage, menu, shares, model, any(after))
    row = acceptance["row"]
    ids = [menu["paths"][i]["id"] for i in stage["members"]]
    sizes = []
    for target in stage["targets"]:
        size = menu["sizes"][target]
        sizes.append(None if size == "unknown" else np.full(value.size, size["bytes"]) if "bytes" in size
                     else np.concatenate([s["sizes"][size["column"]] for s in samples]))
    unknown = any(size is None for size in sizes)
    on = shares[stage["members"]] > 0

    def quantity(share, size=None, off=False) -> dict:
        total, spread = weighted_sum(value * share[row] * (1.0 if size is None else size))
        seen = bool(np.any(share[row] > 0))
        return {"value": total, "uncertainty": spread if seen or off else "unknown", "effective_events": (total / spread) ** 2 if spread else 0.0}
    rate = quantity(acceptance["any"], off=not on.any())
    total = {"value": "unknown", "uncertainty": "unknown"}
    if not unknown:
        written = np.zeros(value.size)
        for t, size in enumerate(sizes):
            written += acceptance["target"][row, t] * size
        total["value"], total["uncertainty"] = weighted_sum(value * written)
        if rate["uncertainty"] == "unknown":
            total["uncertainty"] = "unknown"
    streams = {}
    for t, (kind, name) in enumerate(stage["targets"]):
        if kind == "stream":
            q = {"value": "unknown", "uncertainty": "unknown"} if sizes[t] is None else \
                quantity(acceptance["target"][:, t], sizes[t], off=not on[stage["writers"][t]].any())
            streams[name] = {"bandwidth_Bps": q["value"], "bandwidth_uncertainty_Bps": q["uncertainty"]}
    rows = []
    for i, name in enumerate(ids):
        alone, single = quantity(acceptance["path"][:, i], off=not on[i]), quantity(acceptance["sole"][:, i], off=not on[i])
        rows.append({"path": name, "rate_hz": alone["value"], "uncertainty_hz": alone["uncertainty"], "unique_rate_hz": single["value"],
                     "unique_uncertainty_hz": single["uncertainty"], "effective_events": alone["effective_events"]})
    pairs = acceptance["overlaps"](np.bincount(row, value, len(acceptance["any"])))
    return {"stage": stage["id"], "or_rate_hz": rate["value"], "or_rate_uncertainty_hz": rate["uncertainty"],
            "effective_events": rate["effective_events"], "events": int(np.sum(acceptance["any"][row] > 0)),
            "bandwidth_Bps": total["value"], "bandwidth_uncertainty_Bps": total["uncertainty"], "streams": streams, "paths": rows,
            "overlap_matrix_hz": pairs, "pattern_table": pattern_table(acceptance, value, sizes, stage, ids, model)}


def pattern_table(acceptance, value, sizes, stage, ids, model) -> dict:
    """The exclusive bit-pattern table in the form of the contract."""
    row, sets, weights = acceptance["row"], acceptance["sets"], acceptance["weights"]
    count = len(acceptance["any"])

    def per_pattern(contributions) -> np.ndarray:
        by_row = np.bincount(row, contributions, count)
        return by_row if weights is None else by_row @ weights
    rates = per_pattern(value)
    volumes = [None if size is None else per_pattern(value * size) for size in sizes]
    patterns = []
    for k, fired in enumerate(sets):
        if not fired.any():
            continue
        written = [t for t in range(len(sizes)) if np.any(fired & stage["writers"][t])]
        parts = ["unknown" if volumes[t] is None else float(volumes[t][k]) for t in written]
        pattern = {"paths": [n for n, f in zip(ids, fired, strict=True) if f], "rate_hz": float(rates[k]),
                   "bandwidth_Bps": "unknown" if "unknown" in parts else math.fsum(parts)}
        if stage["targets"][0][0] == "stream":
            pattern["stream_bandwidth_Bps"] = {stage["targets"][t][1]: v for t, v in zip(written, parts, strict=True)}
        patterns.append(pattern)
    if not patterns:  # nothing fires: the pattern without a path
        patterns = [{"paths": [], "rate_hz": float(np.sum(value)), "bandwidth_Bps": 0.0}]
    table = {"prescale_state": acceptance["state"], "patterns": patterns}
    return table if acceptance["state"] == "after-prescale" else {**table, "prescale_model": model}


def fit_coefficients(form, positions, target, variance) -> tuple:
    """(coefficient of every point in the value at the target, matrix that gives the fitted values at the points)."""
    powers = np.array(FORMS[form])
    design = (np.asarray(positions)[:, None] / target) ** powers
    root = 1.0 / np.sqrt(variance)
    inverse = np.linalg.pinv(design * root[:, None]) * root
    return inverse.sum(axis=0), design @ inverse  # every power of target/target is 1


def extrapolate(form, positions, target, rates, spreads) -> dict:
    """Least-squares extrapolation; the variances follow the fitted rates, so that low points do not pull the fit down."""
    positions, rates, spreads = map(np.asarray, (positions, rates, spreads))
    if len(set(positions.tolist())) < len(FORMS[form]):
        raise Refusal(f"the form {form} needs at least {len(FORMS[form])} different values of the condition variable")
    if not np.any(rates > 0):
        raise Refusal("no event is kept at any point: there is nothing to extrapolate")
    scale = np.where(rates > 0, spreads ** 2 / np.where(rates > 0, rates, 1.0), np.nan)  # variance per unit of rate
    scale = np.where(np.isnan(scale), np.nanmax(scale), scale)
    fitted = np.full(rates.size, rates.mean())
    for _ in range(100):
        variance = scale * fitted
        coefficients, projector = fit_coefficients(form, positions, target, variance)
        last, fitted = fitted, projector @ rates
        if np.any(fitted <= 0):
            raise Refusal(f"the form {form} gives a rate that is not positive at one of the points")
        if np.allclose(last, fitted, rtol=1e-13, atol=0):
            break
    from scipy import stats
    freedom = rates.size - len(FORMS[form])
    chi_square = float(np.sum((rates - fitted) ** 2 / variance))
    return {"coefficients": coefficients, "rate_hz": float(coefficients @ rates), "chi_square": chi_square, "degrees_of_freedom": freedom,
            "p_value": float(stats.chi2.sf(chi_square, freedom)) if freedom else "unknown"}


def read_extrapolation(doc, where, available) -> dict:
    fields(doc, where, ("variable", "target", "form", "points"), ("alternatives", "form_relative_uncertainty"))
    if not isinstance(doc["variable"], str) or not doc["variable"]:
        raise InputError(f"{where}.variable: a name is needed")
    form = choice(doc["form"], f"{where}.form", FORMS)
    points = []
    for i, point in enumerate(items(doc["points"], f"{where}.points")):
        fields(point, f"{where}.points[{i}]", ("value", "samples"))
        points.append((number(point["value"], f"{where}.points[{i}].value", above=0), chosen(point["samples"], f"{where}.points[{i}]", available)))
    distinct([s["id"] for _, samples in points for s in samples], f"{where}.points")
    if "alternatives" in doc and "form_relative_uncertainty" in doc:
        raise InputError(f"{where}: give alternatives or form_relative_uncertainty, not both")
    alternatives = distinct([choice(v, f"{where}.alternatives", FORMS) for v in items(doc.get("alternatives", []), f"{where}.alternatives", empty=True)],
                            f"{where}.alternatives")
    stated = doc.get("form_relative_uncertainty", "unknown")
    return {"variable": doc["variable"], "target": number(doc["target"], f"{where}.target", above=0), "form": form, "points": points,
            "alternatives": [a for a in alternatives if a != form],
            "stated": stated if stated == "unknown" else number(stated, f"{where}.form_relative_uncertainty", low=0)}


def extrapolated_stage(plan, stage, menu, shares, model, warnings, where) -> dict:
    positions = [value for value, _ in plan["points"]]
    if not np.any(shares[stage["members"]] > 0):  # switched off: nothing to extrapolate
        samples = plan["points"][0][1]
        return stage_estimate(samples, [1.0] * len(samples), stage, menu, shares, model)
    pooled = [[1.0 / sum(s["live_time_s"] for s in samples)] * len(samples) for _, samples in plan["points"]]
    each = [stage_estimate(samples, f, stage, menu, shares, model) for (_, samples), f in zip(plan["points"], pooled, strict=True)]
    rates = [e["or_rate_hz"] for e in each]
    spreads = [0.0 if e["or_rate_uncertainty_hz"] == "unknown" else e["or_rate_uncertainty_hz"] for e in each]
    fit = extrapolate(plan["form"], positions, plan["target"], rates, spreads)
    samples = [s for _, group in plan["points"] for s in group]
    factors = [c * f for c, group in zip(fit["coefficients"], pooled, strict=True) for f in group]
    result = stage_estimate(samples, factors, stage, menu, shares, model)
    if result["or_rate_hz"] <= 0:
        raise Refusal(f"{where}: the form {plan['form']} gives a rate that is not positive at the target")
    others, failed = {}, {}
    for form in plan["alternatives"]:
        try:
            others[form] = extrapolate(form, positions, plan["target"], rates, spreads)["rate_hz"]
        except Refusal as exc:
            failed[form] = str(exc)
    form_part = plan["stated"] if not others else max(abs(v / result["or_rate_hz"] - 1.0) for v in others.values())
    statistical = result["or_rate_uncertainty_hz"] / result["or_rate_hz"]
    if form_part == "unknown":
        warnings.append(f"{where}: the uncertainty of the form of the extrapolation is unknown; give alternatives that the points can fix, or form_relative_uncertainty")
    if fit["p_value"] != "unknown" and fit["p_value"] < POOR_FIT:
        warnings.append(f"{where}: the form {plan['form']} does not describe the points (p = {fit['p_value']:.2g})")
    if fit["p_value"] == "unknown":
        warnings.append(f"{where}: as many points as parameters, so the form {plan['form']} is not tested")
    result["extrapolation"] = {
        "variable": plan["variable"], "target": plan["target"], "form": plan["form"], "largest_point": max(positions),
        "points": [{"value": x, "samples": [s["id"] for s in group], "or_rate_hz": r, "or_rate_uncertainty_hz": u, "coefficient": float(c)}
                   for (x, group), r, u, c in zip(plan["points"], rates, [e["or_rate_uncertainty_hz"] for e in each], fit["coefficients"], strict=True)],
        **{k: fit[k] for k in ("chi_square", "degrees_of_freedom", "p_value")}, "alternatives_hz": others, "alternatives_not_possible": failed,
        "statistical_relative_uncertainty": statistical, "form_relative_uncertainty": form_part,
        "relative_uncertainty": "unknown" if form_part == "unknown" else math.hypot(statistical, form_part)}
    return result


def judge_budget(budget, stage) -> dict:
    """Verdict per limit; the margin counts in units of the uncertainty, with that of an extrapolated form added."""
    form = stage.get("extrapolation", {}).get("form_relative_uncertainty", 0.0)
    out = {}
    for limit, key in BUDGET_LIMITS.items():
        if limit not in budget:
            continue
        used, spread = stage[key], stage["or_rate_uncertainty_hz" if limit == "rate_hz" else "bandwidth_uncertainty_Bps"]
        entry = {"used": used, "limit": budget[limit], "headroom": budget["headroom"], "holds": "unknown", "margin_in_uncertainties": "unknown"}
        if "unknown" not in (used, budget[limit]):
            allowed = budget[limit] * (1.0 - budget["headroom"])
            entry.update(allowed=allowed, holds=bool(used <= allowed + ROUNDING * max(used, budget[limit])))
            if "unknown" not in (spread, form) and (combined := math.hypot(spread, form * used)) > 0:
                entry["margin_in_uncertainties"] = (allowed - used) / combined
        out[limit] = entry
    return out


# ---------------------------------------------------------------------------------------------------- report
def chosen(names, where, available) -> list:
    names = distinct([identifier(v, f"{where}.samples") for v in items(names, f"{where}.samples")], f"{where}.samples")
    for name in names:
        if name not in available:
            raise InputError(f"{where}: sample '{name}' is not listed in samples")
    return [available[n] for n in names]


def trigger_rates(doc, base=".") -> dict:
    """The report of a menu; base is the folder that file names are relative to."""
    fields(doc, "input", ("table_id", "streams", "stages", "samples", "columns"), ("note",))
    if not isinstance(doc["table_id"], str) or not doc["table_id"]:
        raise InputError("table_id: a name is needed")
    menu = read_menu(doc)
    samples = [read_sample(s, menu, base, i) for i, s in enumerate(items(doc["samples"], "samples"))]
    distinct([s["id"] for s in samples], "samples")
    digests = [s["digest"] for s in samples if s["digest"]]
    if len(set(digests)) < len(digests):
        raise InputError("samples: two samples have the same file content, so their events would count twice")
    if len({tuple(s["labels"]) for s in samples}) > 1:
        raise Refusal("samples with different status labels are not mixed: " + ", ".join(f"{s['id']} {s['labels']}" for s in samples))
    if len({s["source_class"] for s in samples}) > 1:
        raise Refusal("samples of different source classes are not mixed: " + ", ".join(f"{s['id']} {s['source_class']}" for s in samples))
    available = {s["id"]: s for s in samples}
    labels, warnings = list(samples[0]["labels"]), []
    if samples[0]["source_class"] == "simulation" and "provisional" not in labels:
        labels.append("provisional")
        warnings.append("the rates come from simulation: the label provisional is added")
    columns, entries, omitted = [], [], []
    for c, column in enumerate(items(doc["columns"], "columns")):
        fields(column, f"columns[{c}]", ("id", "prescales", "prescale_model"), ("samples", "extrapolation"))
        name = identifier(column["id"], f"columns[{c}].id")
        where = f"column {name}"
        if ("samples" in column) == ("extrapolation" in column):
            raise InputError(f"{where}: give either samples or extrapolation")
        shares = read_prescales(column["prescales"], menu, f"{where}: prescales")
        model = choice(column["prescale_model"], f"{where}: prescale_model", MODELS)
        plan = read_extrapolation(column["extrapolation"], f"{where}: extrapolation", available) if "extrapolation" in column else None
        used = chosen(column["samples"], where, available) if plan is None else [s for _, group in plan["points"] for s in group]
        live_time = sum(s["live_time_s"] for s in used)
        stages = []
        for stage in menu["stages"]:
            place = f"{where}, stage {stage['id']}"
            result = extrapolated_stage(plan, stage, menu, shares, model, warnings, place) if plan else \
                stage_estimate(used, [1.0 / live_time] * len(used), stage, menu, shares, model)
            table = result.pop("pattern_table")
            values = [v for p in table["patterns"] for v in (p["rate_hz"], p["bandwidth_Bps"]) if v != "unknown"]
            if any(v < 0 for v in values):
                omitted.append(place)
            entries.append({"column": name, "stage": stage["id"], "prescales": {menu["paths"][i]["id"]: column["prescales"][menu["paths"][i]["id"]] for i in stage["members"]},
                            "table": table, **{k: result[k] for k in ("or_rate_hz", "or_rate_uncertainty_hz", "bandwidth_Bps", "bandwidth_uncertainty_Bps")}})
            if stage["budget"] is not None:
                result["budget"] = judge_budget(stage["budget"], result)
            few = [p["path"] for p in result["paths"] if 0 < p["effective_events"] < FEW_EFFECTIVE_EVENTS]
            if few:
                warnings.append(f"{place}: fewer than {FEW_EFFECTIVE_EVENTS:g} effective events for {', '.join(few)}; a symmetric uncertainty is only a rough one")
            if result["or_rate_uncertainty_hz"] == "unknown":
                warnings.append(f"{place}: no event is kept, so the uncertainty is unknown")
            stages.append(result)
        columns.append({"column": name, "prescale_model": model, "samples": [s["id"] for s in used], "live_time_s": live_time, "stages": stages})
    distinct([c["column"] for c in columns], "columns")
    table = None
    if omitted:
        warnings.append(f"no rate table: the extrapolation makes a pattern negative in {'; '.join(omitted)}. A form with fewer parameters, "
                        "or more events, is needed for the patterns; the totals above are not affected")
    else:
        used = {s for c in columns for s in c["samples"]}
        table = {"schema": "trigger-rate-table/1", "table_id": doc["table_id"], "status": labels, "source_class": samples[0]["source_class"],
                 "samples": [s["id"] for s in samples if s["id"] in used], "producer": {"tool": TOOL},
                 "paths": {p["id"]: p["streams"] for p in menu["paths"]}, "entries": entries,
                 "notes": "Rates per unit of live time; uncertainties are statistical, without that of the form of an extrapolation."}
    verdicts = [v["holds"] for c in columns for s in c["stages"] for v in s.get("budget", {}).values()]
    status = "failed" if False in verdicts else "incomplete" if "unknown" in verdicts else "ok"
    return {"status": status, "status_label": labels[0], "status_labels": labels, "source_class": samples[0]["source_class"],
            "budgets_hold": "not-given" if not verdicts else {"failed": False, "incomplete": "unknown", "ok": True}[status],
            "warnings": warnings, "columns": columns, "rate_table": table}


def plain(value):
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [plain(v) for v in value]
    return value.item() if isinstance(value, np.generic) else value


def run_tool(compute, input_path, head) -> dict:
    """The report of compute(document, folder); every failure becomes a status and an error text."""
    try:
        try:
            raw = input_path.read_bytes()
            doc = json.loads(raw.decode("utf-8"))
        except (OSError, ValueError, RecursionError) as exc:
            raise InputError(f"cannot read {input_path}: {exc}") from None
        head["inputs"]["input_sha256"] = hashlib.sha256(raw).hexdigest()
        report = {**head, **plain(compute(doc, input_path.parent))}
        report["ok"] = report["status"] == "ok"
        json.dumps(report, allow_nan=False)
        return report
    except (InputError, Refusal, MissingDependency, ArithmeticError, ValueError, MemoryError) as exc:
        status = "refused" if isinstance(exc, Refusal) else "missing-dependency" if isinstance(exc, MissingDependency) else "rejected"
        return {**head, "status": status, "error": str(exc) or type(exc).__name__}


def report_head(input_path) -> dict:
    return {"ok": False, "status": "rejected", "label": LABEL, "inputs": {"input": str(input_path)}}


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, required=True, help="JSON file described above")
    parser.add_argument("--table-out", type=Path, help="also write the trigger-rate-table/1 document to this file")
    args = parser.parse_args(argv)
    report = run_tool(trigger_rates, args.input, report_head(args.input))
    if args.table_out is not None and "columns" in report:
        try:
            if report["rate_table"] is None:
                raise Refusal("the rate table cannot be written (see warnings)")
            args.table_out.write_text(json.dumps(report["rate_table"], indent=1) + "\n", encoding="utf-8")
            report["table_file"] = str(args.table_out)
        except (OSError, Refusal) as exc:
            report.update(ok=False, status="refused" if isinstance(exc, Refusal) else "rejected", error=str(exc))
    print(json.dumps(report, indent=1))
    return exit_code(report["status"])


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Trigger rates and bandwidths of a menu from recorded events: OR, unique and per path, by stage and prescale column.

Input (JSON, --input; file names are relative to its folder):
  {"table_id": name,
   "streams": {id: {"bytes": size} | {"column": size column} | "unknown"},      event size in bytes in each output stream
   "stages": [{"id", "event_size"?: as a stream, "budget"?: {"headroom", "rate_hz"?, "bandwidth_Bps"?},
               "paths": [{"id", "streams": [ids], "column"?: bit column (default: the id), "seeds": see below, only after the first stage,
                          "always_with"?: [paths that fire in every event in which this one fires]}]}],
   "samples": [{"id", "status": [artifact labels], "source_class": zero-bias | enhanced-bias-weighted | unbiased-stream |
                simulation, "live_time_s", "weight_column": name or null, "recording": see below,
                "file": .csv .npz .json .root, "tree"? (ROOT), or "events": {column: [values]}}],
   "columns": [{"id", "prescales": {path: integer, 0 = off}, "prescale_model": coherent | independent-random, and
                "samples": [ids], or "extrapolation": {"variable", "target", "form", "points": [{"value", "samples": [ids]}],
                "alternatives"?: [forms], "form_relative_uncertainty"?: number}}]}
  seeds: [paths of earlier stages], one of which must have kept the event; [] = every path of the stage before; "none" = the path
         reads every event, whatever the earlier stages did. A path after the first stage must say which.
  recording: {"trigger": "random", "prescale": d, "covers": C}     one of d events, whatever else they fire
             {"trigger": "weights", "covers": C}                   weight_column holds everything that undoes the selection of the sample
             {"trigger": "menu", "stage": id of the stage that wrote the events, "bits": "raw" | "after-prescale", "prescales", "prescale_model"}
      covers: "all", or the paths of which every event could be recorded. Needed for "weights" and for the source classes unbiased-stream
              and enhanced-bias-weighted, whose trigger can miss events; "all" by definition for another random trigger.
      stage: needed when the menu has more than one stage. prescales: of the paths of that stage and of those before it, no others.
      bits raw: before the prescales (always so for the triggers random and weights).
      later_stage_bits: needed with raw bits when the menu has more than one stage. "every-event": the paths after the first stage were run
              on every event of the sample; "kept-seeds-only": only where a seed had kept the event. The second is refused unless every
              path before the last stage was recorded with the prescale 1: elsewhere a 0 can mean "not run". Run the paths again first.
      bits after-prescale: which paths kept the event; gives the rates of the writing stage at these prescales and nothing else.
A stage whose paths write to no stream needs event_size. Nothing has a silent default: what is missing is an error, and only
a size or a budget limit may be "unknown" (the results that need it are then "unknown").
A run without any event is a sample too: give its columns with no values, so that its live time counts.
The same file (of a ROOT file: the same tree) in two samples is an error. A warning is given for a byte-for-byte copy of a file, and for two trees of
one ROOT file with equal values in the columns that are read. The same events saved again, in another format or with other columns are not noticed:
they count twice, and the uncertainty is too small, by sqrt(2) if every event is there twice.

Method: rate = sum(w f)/T and its uncertainty sqrt(sum((w f)^2))/T, for the live time T, the event weight w (bias-undoing
weight, times d of a random trigger, or over the probability that the recording menu kept the event through all its stages) and the probability f that the
menu of the column keeps the event. T is the sum over the samples of a column.
- independent-random prescales: f = 1 - prod(1 - 1/d_i) over the fired paths; coherent (one random number per event and stage):
  f = max(1/d_i). Prescale decisions of different stages are independent.
- unique rate of a path: events that only this path keeps, after the prescales.
- bandwidth: an event counts once in every output stream that one of its keeping paths writes to; weight and size are summed event by event.
- a path with seeds needs one of them to have kept the event. With a prescaled seed the kept patterns are enumerated.
- rates are per unit of live time. The recorded rate is lower by the live fraction, which is not computed here.
- what a sample cannot hold is "unknown", with the reason in unknown_because: a rate that needs events which the recording could not have
  kept (a path that was off or not covered, a stage before the writing one). This is decided from the declared menu, never from the events seen.
  A path is safe if its seeds, or a path of always_with, were certain to give its events a chance. Every sample of a column must cover it.
- a quantity without any event has the value 0 with the uncertainty "unknown" and the 95 % upper limit -ln(0.05) w p/T; p is the largest
  probability to keep an event through all stages, that of an event which fires every path. A path that is off, itself or with all its
  seeds, has the rate 0 exactly. The limit needs one weight w for every possible event, also for those not seen; otherwise it is
  "unknown": with a weight_column, with a recording menu (raw bits) that keeps some events more often than others (equal weights are
  certain if each path has the prescale 1, or all have one coherent prescale), and for an extrapolation.
- extrapolation in one condition variable x: proportional (a x), quadratic-through-origin (a x + b x^2), linear-with-constant
  (c + a x, c for noise) or quadratic-with-constant. Generalized least squares on the OR rates of the points; the same point coefficients are
  applied to every quantity, so that patterns, paths and OR stay consistent. The statistical uncertainty is propagated from the points;
  that of the form is the largest deviation of the alternatives (separately for the OR rate and the bandwidth), or the stated one (for both),
  otherwise "unknown". A quantity that comes out negative is "unknown"; so is a stage without events, or whose OR rate the form makes negative.
  x = 0 (no beam or source) is allowed for the forms with a constant.
- the coefficients hold for a quantity only if it follows the same form, with its own parameters. So the values at the points of every
  quantity (OR, bandwidths, paths, unique rates, overlaps, patterns) are tested with a chi-square fit of their own; points hold different
  events, so the events that a quantity shares with the OR do not enter twice. It is "contradicted" below a p-value of 0.01, shared between
  the OR rate and the bandwidth, and another 0.01 shared between all other quantities [Proposal]: then it is "unknown". It is "supported" only
  if the test would find, in 90 % of the cases [Proposal], a quantity that grows with one more power of x, or is constant where the form has
  no constant. Otherwise it is "not-tested" (few events, or as many points as parameters): the value is given and named in a warning, and
  a budget on it is not judged. "supported" does not exclude smaller departures. If parts of a total are contradicted, scaling gives the
  shift that they can cause, and a budget that it could turn over is not judged.
- one form serves a whole column; a form of its own for the bandwidth or for single paths is not offered, because patterns, paths and OR would
  no longer add up. Take a form that contains all dependences: quadratic-through-origin holds a x and b x^2, so also a size that grows with x.
- samples that are pooled are taken as the same conditions: a warning says when their OR rates or bandwidths differ (p < 0.01, shared).
- budget: used <= limit * (1 - headroom), judged on the central value; margin_in_uncertainties tells how close it is. Without a kept event,
  with an unknown rate, or with an extrapolation that the points cannot test, the verdict is "unknown".
Samples with different status labels or source classes are refused. Simulated rates get the label provisional.

Output: one JSON report with ok, status, columns, and rate_table, a trigger-rate-table/1 document (contracts/trigger_design.py
rate-table FILE checks it); --table-out writes that document alone. Overlaps are for display: they do not fix the OR of three paths.
Exit codes: 0 ok; 1 a budget is exceeded, or the input is refused; 2 bad input; 3 uproot is missing, a rate cannot be known from the samples
(status incomplete; the known ones are given), or a budget cannot be judged.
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
SELECTIVE_CLASSES = ("enhanced-bias-weighted", "unbiased-stream")  # their trigger can miss events, so the sample says which paths it covers
MODELS = ("coherent", "independent-random")
FORMS = {"proportional": (1,), "quadratic-through-origin": (1, 2), "linear-with-constant": (0, 1), "quadratic-with-constant": (0, 1, 2)}
BUDGET_LIMITS = {"rate_hz": "or_rate_hz", "bandwidth_Bps": "bandwidth_Bps"}
MAX_OUTCOMES = 4096           # kept patterns enumerated for one raw pattern with prescaled seeds
FEW_EFFECTIVE_EVENTS = 10.0   # Kish size below which the symmetric uncertainty is flagged
POOR_FIT = 0.01               # [Proposal] p-value below which a form does not describe the points; shared between the quantities tested
SUPPORT_POWER = 0.9           # [Proposal] probability to find a wrong power of x that makes a passed test count as support
ROUNDING = 1e-12
FEW_FOR_VARIANCE = 30.0       # effective events of a point below which its own variance per unit is not trusted if it is below that of all points
MOST_NAMED = 8                # names listed in one warning
MAX_ROUTES = 20000            # ways through the seeds of one path that are looked at
ZERO_EVENTS_95 = -math.log(0.05)  # 95 % upper limit on a Poisson mean when nothing is seen


class InputError(ValueError):
    """unusable input: exit 2"""


class Refusal(ValueError):
    """the input is readable, but the result would not be valid: exit 1"""


class Undetermined(ValueError):
    """the events of one stage do not fix an extrapolation: its results are unknown"""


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
            fields(path, where, ("id", "streams") + ("seeds",) * (s > 0), ("column", "seeds", "always_with"))
            seeds = read_seeds(path.get("seeds", "none"), f"{where}.seeds", [paths[i]["id"] for i in stages[-1]["members"]] if stages else [])
            companions = distinct([identifier(v, f"{where}.always_with") for v in items(path.get("always_with", []), f"{where}.always_with", empty=True)], f"{where}.always_with")
            streams = distinct([identifier(v, f"{where}.streams") for v in items(path["streams"], f"{where}.streams", empty=True)], f"{where}.streams")
            for value in streams:
                if ("stream", value) not in sizes:
                    raise InputError(f"{where}: stream '{value}' has no entry in streams")
            for value in seeds:
                if value not in earlier:
                    raise InputError(f"{where}: seed '{value}' is not a path of an earlier stage")
            identity = identifier(path["id"], f"{where}.id")
            paths.append({"id": identity, "streams": streams, "seeds": [earlier.index(v) for v in seeds],
                          "column": path.get("column", identity), "always_with": companions})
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
    names = distinct([p["id"] for p in paths], "paths")
    for path in paths:
        missing = sorted(set(path["always_with"]) - set(names))
        if missing:
            raise InputError(f"path {path['id']}: always_with names {', '.join(missing)}, which is not a path")
        path["always_with"] = [names.index(v) for v in path["always_with"]]
    distinct([s["id"] for s in stages], "stages")
    return {"paths": paths, "stages": stages, "sizes": sizes}


def read_seeds(value, where, before) -> list:
    """Names of the seeds; empty when the path reads every event."""
    if value == "none":
        return []
    seeds = distinct([identifier(v, where) for v in items(value, where, empty=True)], where)
    if not seeds and not before:
        raise InputError(f"{where}: there is no earlier stage; leave seeds out")
    return seeds or before


def read_budget(budget, where) -> dict:
    fields(budget, where, ("headroom",), BUDGET_LIMITS)
    if len(budget) < 2:
        raise InputError(f"{where}: give rate_hz or bandwidth_Bps; other limits are not judged by this tool")
    return {"headroom": number(budget["headroom"], f"{where}.headroom", low=0, high=1),
            **{k: "unknown" if budget[k] == "unknown" else number(budget[k], f"{where}.{k}", low=0) for k in BUDGET_LIMITS if k in budget}}


def read_prescales(prescales, menu, where, members=None) -> np.ndarray:
    """1/d of every path of the menu, 0 for a path that is switched off or is not one of the members."""
    members = range(len(menu["paths"])) if members is None else members
    names = [menu["paths"][i]["id"] for i in members]
    fields(prescales, where, names)
    shares = np.zeros(len(menu["paths"]))
    for i, name in zip(members, names, strict=True):
        d = whole(prescales[name], f"{where}.{name}")
        shares[i] = 1.0 / d if d else 0.0
    return shares


def kept_share(fired, shares, model) -> np.ndarray:
    """Probability that at least one fired path (rows of a boolean matrix) keeps the event; shares are 1/d."""
    if model == "coherent":
        return np.max(np.where(fired, shares, 0.0), axis=1, initial=0.0)
    with np.errstate(divide="ignore"):
        return -np.expm1(np.sum(np.where(fired, np.log1p(-shares), 0.0), axis=1))


def check_later_bits(recording, menu, shares, where) -> None:
    """A path that ran only behind kept seeds has true raw bits only when no seed was prescaled or off."""
    state = choice(recording["later_stage_bits"], f"{where}.later_stage_bits", ("every-event", "kept-seeds-only"))
    before_last = [i for s in menu["stages"][:-1] for i in s["members"]]
    if state == "kept-seeds-only" and np.any(shares[before_last] != 1.0):
        raise Refusal(f"{where}: the paths after the first stage ran only where a seed had kept the event, and not every path before the last stage is known to "
                      "have had the prescale 1, so a 0 can mean that the path was not run; run these paths again on every event of the sample")


def recorded_weight(recording, bits, menu, where, sure=True) -> tuple:
    """(factor that undoes how the sample was recorded, what the recording says about the events it holds).

    The second is {"stage": writing stage or None, "shares", "model": of a recording menu, "after": bits taken after its prescales,
    "covers": positions of the covered paths, or None for all}. sure: a random trigger takes any event, so covers may be left out.
    """
    if not isinstance(recording, dict):
        raise InputError(f"{where}: an object is needed")
    trigger = choice(recording.get("trigger"), f"{where}.trigger", ("random", "weights", "menu"))
    record = {"stage": None, "shares": None, "model": None, "after": False, "covers": None}
    names, several = [p["id"] for p in menu["paths"]], len(menu["stages"]) > 1
    later_key = ("later_stage_bits",) * (several and recording.get("bits") != "after-prescale")
    if trigger != "menu":
        given = ("trigger", *later_key, "prescale") if trigger == "random" else ("trigger", *later_key)
        fields(recording, where, given if trigger == "random" and sure else (*given, "covers"), ("covers",))
        covers = recording.get("covers", "all")
        if covers != "all":
            covers = distinct([identifier(v, f"{where}.covers") for v in items(covers, f"{where}.covers")], f"{where}.covers")
            if not set(covers) <= set(names):
                raise InputError(f"{where}.covers: {', '.join(sorted(set(covers) - set(names)))} is not a path")
            record["covers"] = [names.index(v) for v in covers]
        if several:
            check_later_bits(recording, menu, np.zeros(len(names)), where)
        return float(whole(recording["prescale"], f"{where}.prescale", low=1)) if trigger == "random" else 1.0, record
    fields(recording, where, ("trigger", "bits", "prescales", "prescale_model", *later_key) + ("stage",) * several, ("stage",))
    state = choice(recording["bits"], f"{where}.bits", ("raw", "after-prescale"))
    stage_ids = [s["id"] for s in menu["stages"]]
    place = stage_ids.index(choice(recording.get("stage", stage_ids[0]), f"{where}.stage", stage_ids))
    stage, acting = menu["stages"][place], [i for s in menu["stages"][:place + 1] for i in s["members"]]
    shares = read_prescales(recording["prescales"], menu, f"{where}.prescales", acting)
    model = choice(recording["prescale_model"], f"{where}.prescale_model", MODELS)
    record.update(stage=stage["id"], shares=shares, model=model, after=state == "after-prescale")
    if later_key:
        check_later_bits(recording, menu, shares, where)
    if record["after"]:
        if np.any(bits[:, [i for i in acting if shares[i] == 0]]):
            raise InputError(f"{where}: an event was kept by a path that was switched off")
        kept = np.zeros(len(bits), bool)
        for i in stage["members"]:
            seeds = menu["paths"][i]["seeds"]
            kept |= bits[:, i] & (np.any(bits[:, seeds], axis=1) if seeds else True)
        factor = 1.0
    else:
        acceptance = menu_acceptance(bits, stage, menu, shares, model)
        kept = acceptance["any"][acceptance["row"]]
        factor = 1.0 / np.where(kept > 0, kept, 1.0)
    if np.any(kept == 0):
        raise InputError(f"{where}: {int(np.sum(kept == 0))} events have no path of stage {stage['id']} that could keep them (with its seeds), so this menu cannot "
                         "have written them")
    return factor, record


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
    if len(lengths) != 1:
        raise InputError(f"{where}: the columns have different lengths")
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
    factor, record = recorded_weight(sample["recording"], bits, menu, f"{where}: recording", source_class not in SELECTIVE_CLASSES)
    if not record["after"]:
        for i, path in enumerate(menu["paths"]):
            if np.any(bits[:, i] & ~np.all(bits[:, path["always_with"]], axis=1)):
                raise InputError(f"{where}: {path['id']} fires in an event without a path of its always_with")
    return {"id": name, "labels": sorted(labels), "source_class": source_class, "live_time_s": live_time, "bits": bits,
            "weight": weight * factor, "sizes": {k: columns[k] for k in size_columns}, "record": record,
            "common_weight": None if weight_column is not None else factor if np.ndim(factor) == 0 else menu_weight(record, menu),
            "origin": origin(source, sample.get("tree")) if source and len(bits) else None,
            "digest": content_digest(source, columns) if source and len(bits) else None}


def origin(path, tree) -> tuple:
    """What two samples share if they hold the same events: the file, by any name, and the tree of a ROOT file, in any cycle."""
    status = path.stat()
    return status.st_dev, status.st_ino, re.sub(r";\d+", "", tree).strip("/") if path.suffix.lower() == ".root" else None


def content_digest(path, columns) -> str:
    """Equal for a byte-for-byte copy of a file, read with the same columns; not for the same events saved again."""
    digest = hashlib.sha256(path.read_bytes())
    for name in sorted(columns):
        digest.update(columns[name].tobytes())
    return digest.hexdigest()


def equal_contents(samples) -> list:
    """Warnings on samples that hold equal events in different files or trees; the same events listed twice are an error."""
    origins, digests, warnings = {}, {}, []
    for sample in samples:
        if sample["origin"] is None:
            continue
        first = origins.setdefault(sample["origin"], sample["id"])
        if first != sample["id"]:
            raise InputError(f"samples: {first} and {sample['id']} read the same file, so their events would count twice")
        first = digests.setdefault(sample["digest"], sample["id"])
        if first != sample["id"]:
            warnings.append(f"the samples {first} and {sample['id']} have equal contents in different files or trees; if one is a copy of the other, its events count twice")
    return warnings


def menu_weight(record, menu) -> float | None:
    """The weight of every event that a recording menu can write, seen or not; None if events can have different ones.

    More fired paths raise the probability to be written, so it is the same for all events if it is for the smallest ones and for the one that fires every path.
    """
    writer = next(s for s in menu["stages"] if s["id"] == record["stage"])
    try:
        patterns = smallest_events(writer, menu, record["shares"], False)
        smallest = menu_acceptance(patterns, writer, menu, record["shares"], record["model"])["any"]
        most = largest_share(writer["members"], menu, record["shares"], record["model"])
    except Refusal:  # too many ways through the seeds
        return None
    return 1.0 / most if len(smallest) and most <= smallest.min() * (1 + ROUNDING) else None


# ------------------------------------------------------------------------------------------ what a column keeps
def distinct_rows(bits) -> tuple:
    """(distinct rows of a boolean matrix, row number of every event); any number of paths."""
    if not len(bits):
        return bits, np.zeros(0, int)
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


def kept_patterns(fired, chain, paths, shares, model, every_stage=False) -> dict:
    """{kept paths of the last stage of the chain, or of every stage: probability} for one raw pattern, stage after stage."""
    states = {frozenset(): 1.0}
    for stage in chain:
        following = {}
        for upstream, probability in states.items():
            eligible = [i for i in stage["members"] if fired[i] and (not paths[i]["seeds"] or upstream & set(paths[i]["seeds"]))]
            for kept, factor in subset_shares(eligible, shares, model).items():
                key = kept if stage is chain[-1] and not every_stage else upstream | kept
                following[key] = following.get(key, 0.0) + probability * factor
            if len(following) > MAX_OUTCOMES:  # here and not after the stage: the number of patterns can be the product of those of two stages
                raise Refusal(f"more than {MAX_OUTCOMES} kept patterns for one event: too many prescaled paths behind prescaled seeds")
        states = following
    return states


def stage_acceptance(bits, stage, menu, shares, model, after_prescale) -> dict:
    """What the menu of a column keeps in one stage (menu_acceptance), or for bits taken after the prescales what they say."""
    if after_prescale:
        rows, row = distinct_rows(bits[:, stage["members"]])
        return {**closed_form(rows, row, stage, np.ones(len(stage["members"])), "coherent"), "state": "after-prescale"}
    return menu_acceptance(bits, stage, menu, shares, model)


def menu_acceptance(bits, stage, menu, shares, model) -> dict:
    """Probabilities with which a menu keeps the events of each distinct pattern in one stage, through all stages before it.

    row: pattern number of every event; any, path, sole, target: probability per pattern that the stage, a path, only that path, or
    a path writing to an output keeps the event; overlaps(rates, power): sum over the patterns of rates times that power of the probability that both paths of a pair keep the event;
    sets, weights: the bit patterns of the rate table and the share of each event pattern in them (None: they are the same).
    """
    paths, members = menu["paths"], stage["members"]
    needed = seed_closure(members, paths)
    if any(shares[i] not in (0.0, 1.0) for i in needed):
        return enumerated_acceptance(bits, stage, menu, shares, model, needed)
    live = bits.copy()
    for i in sorted({*needed, *members}):  # a seed counts when it is on and has kept the event
        seeds = paths[i]["seeds"]
        if seeds:
            live[:, i] &= np.any(live[:, seeds] & (shares[seeds] > 0), axis=1)
    return closed_form(*distinct_rows(live[:, members]), stage, shares[members], model)


def largest_share(members, menu, shares, model) -> float:
    """Largest probability with which one of these paths of a stage keeps an event, whatever it fires.

    It is that of an event which fires every path: for given prescale decisions, one more fired path never makes a menu drop an event.
    With too many outcomes of the seeds, a bound that is not smaller: the prescales of the paths alone, or the sum over the paths.
    """
    paths = menu["paths"]
    needed = seed_closure(members, paths)
    chain = [{"members": [i for i in s["members"] if i in needed]} for s in menu["stages"]]
    try:
        states = kept_patterns(dict.fromkeys(needed, True), chain, paths, shares, model, every_stage=True)
    except Refusal:
        alone = float(kept_share(np.ones((1, len(members)), bool), shares[members], model)[0])
        return alone if len(members) == 1 else min(alone, math.fsum(largest_share([i], menu, shares, model) for i in members))
    ready = np.array([[not paths[i]["seeds"] or not kept.isdisjoint(paths[i]["seeds"]) for i in members] for kept in states])
    return float(np.array(list(states.values())) @ kept_share(ready, shares[members], model))


def closed_form(rows, row, stage, own, model) -> dict:
    """The acceptance when only the prescales of the stage itself are random."""
    kept = np.where(rows, own, 0.0)

    def overlaps(rates, power=1) -> np.ndarray:
        shares = kept ** power
        if model == "coherent":
            return np.array([rates @ np.minimum(shares[:, [i]], shares) for i in range(kept.shape[1])])
        both = (shares * rates[:, None]).T @ shares
        np.fill_diagonal(both, rates @ shares)
        return both
    return {"row": row, "any": kept_share(rows, own, model), "path": kept, "sole": sole_share(rows, own, model), "overlaps": overlaps,
            "target": np.stack([kept_share(rows & w, own, model) for w in stage["writers"]], axis=1), "sets": rows, "weights": None, "state": "raw"}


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
            "overlaps": lambda rates, power=1: np.array([rates @ ((weights * sets[:, i]) @ sets) ** power for i in range(len(members))]), "target": weights @ written,
            "sets": sets, "weights": weights, "state": "after-prescale"}


# ------------------------------------------------------------------------------------------------ estimates
def weighted_sum(contributions) -> tuple:
    """(sum u, sqrt(sum u^2)) of the contributions of independent events."""
    return float(np.sum(contributions)), math.sqrt(float(np.sum(contributions ** 2)))


def routes(i, paths, shares, known=None) -> list:
    """The smallest sets of raw bits with which a menu can keep an event on path i: the path, a seed, a seed of that, ..."""
    known = {} if known is None else known
    if i not in known:
        found = {frozenset({i})} if not paths[i]["seeds"] else {r | {i} for s in paths[i]["seeds"] for r in routes(s, paths, shares, known)}
        if len(found) > MAX_ROUTES:
            raise Refusal(f"path {paths[i]['id']}: more than {MAX_ROUTES} ways through its seeds")
        known[i] = sorted(found, key=sorted) if shares[i] > 0 else []
    return known[i]


def able_to_keep(stage, menu, shares) -> np.ndarray:
    """Which paths of a stage can keep any event: they are on, with a seed that is on, and so on."""
    known: dict = {}
    return np.array([bool(routes(i, menu["paths"], shares, known)) for i in stage["members"]])


def smallest_events(stage, menu, shares, after_prescale) -> np.ndarray:
    """Bit patterns of the smallest events that each path of a stage can keep, one per route, with what always fires along.

    A recording that can hold these holds every event of the path: any other one fires a superset, and a menu that keeps an event can
    keep every superset of it. So a quantity is known exactly when none of the patterns that contribute to it is out of reach.
    """
    paths, found, known = menu["paths"], set(), {}
    for i in stage["members"]:
        if after_prescale:
            found |= {frozenset({i})} if routes(i, paths, shares, known) else set()
            continue
        for route in routes(i, paths, shares, known):
            fired, waiting = set(route), list(route)
            while waiting:
                companions = set(paths[waiting.pop()]["always_with"]) - fired
                fired |= companions
                waiting += companions
            found.add(frozenset(fired))
    patterns = np.zeros((len(found), len(paths)), bool)
    for row, fired in enumerate(sorted(found, key=sorted)):
        patterns[row, list(fired)] = True
    return patterns


def out_of_reach(sample, patterns, stage, menu) -> np.ndarray:
    """Which events (bit patterns) a sample cannot hold, by the way it was recorded."""
    record = sample["record"]
    if record["after"]:
        return np.full(len(patterns), record["stage"] != stage["id"])
    if record["stage"] is not None:
        writer = next(s for s in menu["stages"] if s["id"] == record["stage"])
        acceptance = menu_acceptance(patterns, writer, menu, record["shares"], record["model"])
        return acceptance["any"][acceptance["row"]] == 0
    if record["covers"] is None:
        return np.zeros(len(patterns), bool)
    return ~np.any(patterns[:, record["covers"]], axis=1)


def after_the_prescales(samples, shares, model, menu) -> bool:
    """Whether the bits were taken after the prescales; then the column must have the prescales of the recording."""
    records = [s["record"] for s in samples]
    if not any(r["after"] for r in records):
        return False
    first = records[0]
    if not all(r["after"] and r["stage"] == first["stage"] and r["model"] == first["model"] and np.array_equal(r["shares"], first["shares"]) for r in records):
        raise Refusal("bits taken after the prescales are only pooled with others of the same writing stage, prescales and model")
    acting = []
    for stage in menu["stages"]:
        acting += stage["members"]
        if stage["id"] == first["stage"]:
            break
    prescaled = any(first["shares"][i] not in (0.0, 1.0) for i in acting)
    if not np.array_equal(first["shares"][acting], shares[acting]) or prescaled and first["model"] != model:
        raise Refusal("bits taken after the prescales give rates only at the prescales, and with the prescale model, they were recorded with")
    return True


def stage_estimate(samples, factors, stage, menu, shares, model, extrapolated=False) -> dict:
    """Rates and bandwidths of one stage; factors: what the sum over each sample is multiplied with (1/T, or a coefficient/T).

    The smallest events of every path are added to the bit patterns with the value 0: they show which quantities need events that a
    sample cannot hold, and give every path a pattern in the rate table.
    """
    after = after_the_prescales(samples, shares, model, menu)
    patterns = smallest_events(stage, menu, shares, after)
    missing = {s["id"]: out_of_reach(s, patterns, stage, menu) for s in samples}
    lacking = [name for name, out in missing.items() if out.any()]
    extra = len(patterns) + 1  # and one event that fires nothing
    bits = np.concatenate([*(s["bits"] for s in samples), patterns, np.zeros((1, len(menu["paths"])), bool)])
    value = np.concatenate([*(s["weight"] * f for s, f in zip(samples, factors, strict=True)), np.zeros(extra)])
    acceptance = stage_acceptance(bits, stage, menu, shares, model, after)
    row, events = acceptance["row"], value.size - extra
    lost_rows = row[events:-1][np.any(list(missing.values()), axis=0)]
    lost = {k: np.any(acceptance[k][lost_rows] > 0, axis=0) for k in ("any", "path", "sole", "target")}
    ids = [menu["paths"][i]["id"] for i in stage["members"]]
    able = able_to_keep(stage, menu, shares)
    sizes = []
    for target in stage["targets"]:
        size = menu["sizes"][target]
        sizes.append(None if size == "unknown" else np.full(value.size, size["bytes"]) if "bytes" in size
                     else np.concatenate([*(s["sizes"][size["column"]] for s in samples), np.zeros(extra)]))
    weights = [s["common_weight"] for s in samples]
    zero_limit = "unknown" if extrapolated or None in weights else ZERO_EVENTS_95 / sum(s["live_time_s"] / w for s, w in zip(samples, weights, strict=True))
    unknown_because: dict = {}

    def settled(name, total, spread, seen, keepers, is_lost, volume=1.0) -> tuple:
        """(value, uncertainty, 95 % upper limit); keepers: which paths of the stage add to the quantity."""
        if is_lost:
            unknown_because[name] = (f"the recording of {', '.join(lacking)} cannot hold all events that this needs (paths off or not covered, or a stage other "
                                     "than the one that wrote the events)")
        elif total < 0:
            unknown_because[name] = "the extrapolation gives a negative value"
        else:
            if seen or not np.any(able & keepers):
                return total, spread, None
            if "unknown" in (zero_limit, volume):
                return total, "unknown", "unknown"
            share = 1.0 if after else largest_share([i for i, k in zip(stage["members"], keepers, strict=True) if k], menu, shares, model)
            return total, "unknown", zero_limit * share * volume
        return "unknown", "unknown", None

    def quantity(name, share, keepers, is_lost, size=None, volume=1.0) -> dict:
        total, spread = weighted_sum(value * share[row] * (1.0 if size is None else size))
        known, uncertainty, limit = settled(name, total, spread, bool(np.any(share[row[:events]] > 0)), keepers, is_lost, volume)
        return {"value": known, "uncertainty": uncertainty, "limit": limit, "effective_events": "unknown" if known == "unknown" else (total / spread) ** 2 if spread else 0.0}

    def constant_size(target):
        size = menu["sizes"][target]
        return size["bytes"] if isinstance(size, dict) and "bytes" in size else "unknown"
    each, everyone = np.eye(len(ids), dtype=bool), np.ones(len(ids), bool)
    rate = quantity("or_rate_hz", acceptance["any"], everyone, lost["any"])
    result = {"stage": stage["id"], "or_rate_hz": rate["value"], "or_rate_uncertainty_hz": rate["uncertainty"], "effective_events": rate["effective_events"],
              "events": int(np.sum(acceptance["any"][row[:events]] > 0)), "bandwidth_Bps": "unknown", "bandwidth_uncertainty_Bps": "unknown"}
    if rate["limit"] is not None:
        result["or_rate_upper_limit_95_hz"] = rate["limit"]
    if all(size is not None for size in sizes):
        written = np.zeros(value.size)
        for t, size in enumerate(sizes):
            written += acceptance["target"][row, t] * size
        volumes = [constant_size(t) for t in stage["targets"]]
        total, spread, limit = settled("bandwidth_Bps", *weighted_sum(value * written), result["events"] > 0, everyone, bool(np.any(lost["target"])),
                                       "unknown" if "unknown" in volumes else math.fsum(volumes))
        result.update(bandwidth_Bps=total, bandwidth_uncertainty_Bps=spread)
        if limit is not None:
            result["bandwidth_upper_limit_95_Bps"] = limit
    result["streams"] = {}
    for t, target in enumerate(stage["targets"]):
        if target[0] == "stream":
            q = {"value": "unknown", "uncertainty": "unknown", "limit": None} if sizes[t] is None else \
                quantity(f"streams.{target[1]}.bandwidth_Bps", acceptance["target"][:, t], stage["writers"][t], lost["target"][t], sizes[t], constant_size(target))
            result["streams"][target[1]] = {"bandwidth_Bps": q["value"], "bandwidth_uncertainty_Bps": q["uncertainty"],
                                            **({} if q["limit"] is None else {"bandwidth_upper_limit_95_Bps": q["limit"]})}
    result["paths"] = []
    for i, name in enumerate(ids):
        alone = quantity(f"paths.{name}.rate_hz", acceptance["path"][:, i], each[i], lost["path"][i])
        single = quantity(f"paths.{name}.unique_rate_hz", acceptance["sole"][:, i], each[i], lost["sole"][i])
        limits = {k: q["limit"] for k, q in (("upper_limit_95_hz", alone), ("unique_upper_limit_95_hz", single)) if q["limit"] is not None}
        result["paths"].append({"path": name, "rate_hz": alone["value"], "uncertainty_hz": alone["uncertainty"], "unique_rate_hz": single["value"],
                                "unique_uncertainty_hz": single["uncertainty"], "effective_events": alone["effective_events"], **limits})
    lost_paths = np.array([np.any(acceptance["path"][row[events:-1][out]] > 0, axis=0) for out in missing.values()])  # by sample
    count = len(acceptance["any"])
    by_row, squares = np.bincount(row, value, count), np.bincount(row, value ** 2, count)
    pairs, pair_spreads = acceptance["overlaps"](by_row), np.sqrt(acceptance["overlaps"](squares, 2))

    def pair_is_lost(i, j) -> bool:
        """Whether a sample misses an event that both paths can keep: the smallest ones fire what a smallest event of each path fires."""
        for sample, lost_here in zip(samples, lost_paths, strict=True):
            if lost_here[i] and lost_here[j]:
                first, second = (patterns[missing[sample["id"]] & (acceptance["path"][row[events:-1], k] > 0)] for k in (i, j))
                together = (first[:, None, :] | second[None, :, :]).reshape(-1, patterns.shape[1])
                if np.any(out_of_reach(sample, together, stage, menu)):
                    return True
        return False
    result["overlap_matrix_hz"] = [["unknown" if pairs[i, j] < 0 or pair_is_lost(i, j) else float(pairs[i, j]) for j in range(len(ids))] for i in range(len(ids))]
    if np.any(pairs < 0):
        unknown_because["overlap_matrix_hz"] = "the extrapolation gives a negative value"
    result["unknown_because"] = unknown_because
    result["pattern_table"], pattern_spreads = pattern_table(acceptance, value, sizes, stage, ids, model, able, lost_paths)
    result["spreads"] = {"overlaps": pair_spreads, "patterns": pattern_spreads}
    return result


def pattern_table(acceptance, value, sizes, stage, ids, model, on, lost) -> tuple:
    """(exclusive bit-pattern table in the form of the contract, uncertainties and kept share of its patterns).

    lost: by sample, the paths that can have lost events. A pattern is unknown when a sample can have lost events of each of its paths that is on.
    """
    row, sets, weights = acceptance["row"], acceptance["sets"], acceptance["weights"]
    count = len(acceptance["any"])

    def per_pattern(contributions, power=1) -> np.ndarray:
        by_row = np.bincount(row, contributions ** power, count)
        return by_row if weights is None else by_row @ weights ** power
    rates, rate_spreads = per_pattern(value), np.sqrt(per_pattern(value, 2))
    volumes = [None if size is None else per_pattern(value * size) for size in sizes]
    volume_spreads = [None if size is None else np.sqrt(per_pattern(value * size, 2)) for size in sizes]
    together: dict = {}  # outputs written -> uncertainty of their summed bandwidth
    patterns, spreads = [], []
    for k, fired in enumerate(sets):
        if not np.any(fired & on):  # nothing that this column could keep
            continue
        known = not np.any(np.all(lost[:, fired & on], axis=1))
        written = tuple(t for t in range(len(sizes)) if np.any(fired & stage["writers"][t]))
        parts = ["unknown" if volumes[t] is None or not known else float(volumes[t][k]) for t in written]
        pattern = {"paths": [n for n, f in zip(ids, fired, strict=True) if f], "rate_hz": float(rates[k]) if known else "unknown",
                   "bandwidth_Bps": "unknown" if "unknown" in parts else math.fsum(parts)}
        if stage["targets"][0][0] == "stream":
            pattern["stream_bandwidth_Bps"] = {stage["targets"][t][1]: v for t, v in zip(written, parts, strict=True)}
        patterns.append(pattern)
        if "unknown" not in parts and written not in together:
            together[written] = np.sqrt(per_pattern(value * sum(sizes[t] for t in written), 2))
        spreads.append({"rate_hz": rate_spreads[k], "bandwidth_Bps": together[written][k] if "unknown" not in parts else 0.0,
                        "stream_bandwidth_Bps": {stage["targets"][t][1]: 0.0 if volumes[t] is None else volume_spreads[t][k] for t in written},
                        "kept": 1.0 if weights is not None else float(acceptance["any"][k])})
    if not patterns:  # the stage is switched off
        patterns, spreads = [{"paths": [], "rate_hz": "unknown", "bandwidth_Bps": 0.0}], [None]
    table = {"prescale_state": acceptance["state"], "patterns": patterns}
    return table if acceptance["state"] == "after-prescale" else {**table, "prescale_model": model}, spreads


def unknown_stage(stage, menu, shares, reason) -> dict:
    """The report of a stage about which nothing can be said."""
    ids = [menu["paths"][i]["id"] for i in stage["members"]]
    nothing = {"bandwidth_Bps": "unknown", "bandwidth_uncertainty_Bps": "unknown"}
    streams = {name: dict(nothing) for kind, name in stage["targets"] if kind == "stream"}
    patterns = [{"paths": [name], "rate_hz": "unknown", "bandwidth_Bps": "unknown",
                 **({"stream_bandwidth_Bps": dict.fromkeys(menu["paths"][i]["streams"], "unknown")} if streams else {})}
                for i, name, able in zip(stage["members"], ids, able_to_keep(stage, menu, shares), strict=True) if able]
    return {"stage": stage["id"], "or_rate_hz": "unknown", "or_rate_uncertainty_hz": "unknown", "effective_events": "unknown", "events": "unknown", **nothing, "streams": streams,
            "paths": [{"path": n, **dict.fromkeys(("rate_hz", "uncertainty_hz", "unique_rate_hz", "unique_uncertainty_hz", "effective_events"), "unknown")} for n in ids],
            "overlap_matrix_hz": [["unknown"] * len(ids) for _ in ids], "unknown_because": {"every result of the stage": reason},
            "pattern_table": {"prescale_state": "after-prescale", "patterns": patterns}}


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
        raise Undetermined("no event is kept at any point: there is nothing to extrapolate")
    scale = np.where(rates > 0, spreads ** 2 / np.where(rates > 0, rates, 1.0), np.nan)  # variance per unit of rate
    scale = np.where(np.isnan(scale), np.nanmax(scale), scale)
    fitted = np.full(rates.size, rates.mean())
    for _ in range(100):
        variance = scale * fitted
        coefficients, projector = fit_coefficients(form, positions, target, variance)
        last, fitted = fitted, projector @ rates
        if np.any(fitted <= 0):
            raise Undetermined(f"the form {form} gives a rate that is not positive at one of the points")
        if np.allclose(last, fitted, rtol=1e-13, atol=0):
            break
    from scipy import stats
    freedom = rates.size - len(FORMS[form])
    chi_square = float(np.sum((rates - fitted) ** 2 / variance))
    return {"coefficients": coefficients, "rate_hz": float(coefficients @ rates), "chi_square": chi_square, "degrees_of_freedom": freedom,
            "p_value": float(stats.chi2.sf(chi_square, freedom)) if freedom else "unknown"}


def events_and_scale(values, spreads) -> tuple:
    """(effective events per point, variance per unit of value), for rows of values that are not all 0."""
    seen = values > 0
    scale = np.where(seen, spreads ** 2 / np.where(seen, values, 1.0), 0.0)
    events = np.where(seen, values / np.where(seen, scale, 1.0), 0.0)
    pooled = np.sum(spreads ** 2, axis=1, keepdims=True) / values.sum(axis=1, keepdims=True)
    return events, np.where(events < FEW_FOR_VARIANCE, np.maximum(scale, pooled), scale)  # few events may miss the rare large weights or sizes


def misfit(powers, positions, target, values, scale) -> np.ndarray:
    """Chi-square of a fit of its own for each row of values; scale: variance per unit of value.

    As in extrapolate the variances follow the fitted values, but not below that of one effective event: with few events the chi-square
    is then too small rather than too large.
    """
    design = (np.asarray(positions, float)[:, None] / target) ** np.array(powers)
    fitted = np.repeat(values.mean(axis=1, keepdims=True), values.shape[1], axis=1)
    for _ in range(100):
        variance = scale * np.maximum(fitted, scale)
        root = 1.0 / np.sqrt(variance)
        inverse = np.linalg.pinv(design * root[:, :, None]) * root[:, None, :]
        last, fitted = fitted, np.einsum("pk,bkq,bq->bp", design, inverse, values)
        if np.allclose(last, fitted, rtol=1e-10, atol=0):
            break
    return np.sum((values - fitted) ** 2 / variance, axis=1)


def scaling_verdicts(form, positions, target, values, spreads, limits) -> tuple:
    """(verdicts, p-values, powers): does each row of values at the points follow the form, and would the test have seen a wrong power?"""
    from scipy import stats
    powers = FORMS[form]
    events, scale = events_and_scale(values, spreads)
    chi_square = misfit(powers, positions, target, values, scale)
    freedom = len(positions) - len(powers)
    if not freedom:
        return ["not-tested"] * len(values), ["unknown"] * len(values), [0.0] * len(values)
    p_values, critical = stats.chi2.sf(chi_square, freedom), stats.chi2.isf(limits, freedom)
    power = np.ones(len(values))
    for wrong in (max(powers) + 1,) + (0,) * (0 not in powers):  # with the same number of events in all
        other = np.broadcast_to((np.asarray(positions) / target) ** wrong, values.shape)
        other = other * (events.sum(axis=1) / (other / scale).sum(axis=1))[:, None]
        shift = np.minimum(misfit(powers, positions, target, other, scale), 1e4)
        power = np.minimum(power, np.where(shift >= 1e4, 1.0, stats.ncx2.sf(critical, freedom, np.maximum(shift, 1e-12))))
    verdicts = ["contradicted" if p < limit else "supported" if w >= SUPPORT_POWER else "not-tested" for p, limit, w in zip(p_values, limits, power, strict=True)]
    return verdicts, p_values.tolist(), power.tolist()


def stage_quantities(estimate) -> dict:
    """{key: (value, uncertainty, share of it that is kept)} of all that a stage reports, and of its pattern table; a sum of 0 has the uncertainty 0."""
    def plain_spread(value) -> float:
        return 0.0 if value == "unknown" else value
    out = {("or_rate_hz",): (estimate["or_rate_hz"], plain_spread(estimate["or_rate_uncertainty_hz"]), 1.0),
           ("bandwidth_Bps",): (estimate["bandwidth_Bps"], plain_spread(estimate["bandwidth_uncertainty_Bps"]), 1.0)}
    for name, stream in estimate["streams"].items():
        out["streams", name, "bandwidth_Bps"] = (stream["bandwidth_Bps"], plain_spread(stream["bandwidth_uncertainty_Bps"]), 1.0)
    for i, path in enumerate(estimate["paths"]):
        out["paths", path["path"], "rate_hz"] = (path["rate_hz"], plain_spread(path["uncertainty_hz"]), 1.0)
        out["paths", path["path"], "unique_rate_hz"] = (path["unique_rate_hz"], plain_spread(path["unique_uncertainty_hz"]), 1.0)
        for j in range(i):
            out["overlap", estimate["paths"][j]["path"], path["path"]] = (estimate["overlap_matrix_hz"][i][j], estimate["spreads"]["overlaps"][i, j], 1.0)
    for pattern, spread in zip(estimate["pattern_table"]["patterns"], estimate["spreads"]["patterns"], strict=True):
        if spread is not None:
            fired = frozenset(pattern["paths"])
            out["pattern", fired, "rate_hz"] = (pattern["rate_hz"], spread["rate_hz"], spread["kept"])
            out["pattern", fired, "bandwidth_Bps"] = (pattern["bandwidth_Bps"], spread["bandwidth_Bps"], spread["kept"])
            for name, value in pattern.get("stream_bandwidth_Bps", {}).items():
                out["pattern", fired, "stream", name] = (value, spread["stream_bandwidth_Bps"][name], spread["kept"])
    return out


def withdraw(result, key) -> None:
    """Make a quantity unknown, with every pattern of the table from which its value could be summed again."""
    patterns = result["pattern_table"]["patterns"]

    def clear(entry, *names) -> None:
        entry.update(dict.fromkeys(names, "unknown"))

    def clear_pattern(pattern) -> None:
        clear(pattern, "rate_hz", "bandwidth_Bps")
        clear(pattern.get("stream_bandwidth_Bps", {}), *pattern.get("stream_bandwidth_Bps", {}))
    if key == ("or_rate_hz",):
        clear(result, "or_rate_hz", "or_rate_uncertainty_hz", "effective_events")
        touched = patterns
    elif key == ("bandwidth_Bps",):
        clear(result, "bandwidth_Bps", "bandwidth_uncertainty_Bps")
        for name, stream in result["streams"].items():  # they add up to the total
            clear(stream, "bandwidth_Bps", "bandwidth_uncertainty_Bps")
            result["unknown_because"].setdefault(f"streams.{name}.bandwidth_Bps", "the bandwidth of the stage, which is the sum of the streams, does not follow the form")
        for pattern in patterns:
            clear(pattern, "bandwidth_Bps")
            clear(pattern.get("stream_bandwidth_Bps", {}), *pattern.get("stream_bandwidth_Bps", {}))
        touched = []
    elif key[0] == "streams":
        clear(result["streams"][key[1]], "bandwidth_Bps", "bandwidth_uncertainty_Bps")
        for pattern in patterns:
            if key[1] in pattern["stream_bandwidth_Bps"]:
                clear(pattern, "bandwidth_Bps")
                clear(pattern["stream_bandwidth_Bps"], key[1])
        touched = []
    elif key[0] == "paths":
        path = next(p for p in result["paths"] if p["path"] == key[1])
        clear(path, *(("rate_hz", "uncertainty_hz", "effective_events") if key[2] == "rate_hz" else ("unique_rate_hz", "unique_uncertainty_hz")))
        if key[2] == "rate_hz":
            place = result["paths"].index(path)
            result["overlap_matrix_hz"][place][place] = "unknown"
        touched = [p for p in patterns if key[1] in p["paths"]]
    elif key[0] == "overlap":
        i, j = ([p["path"] for p in result["paths"]].index(name) for name in key[1:])
        result["overlap_matrix_hz"][i][j] = result["overlap_matrix_hz"][j][i] = "unknown"
        touched = [p for p in patterns if {*key[1:]} <= {*p["paths"]}]
    else:
        touched = [p for p in patterns if frozenset(p["paths"]) == key[1]]
    for pattern in touched:
        clear_pattern(pattern)


def quantity_name(key) -> str:
    if key[0] == "overlap":
        return f"overlap of {key[1]} and {key[2]}"
    if key[0] == "pattern":
        return f"rate table: {'+'.join(sorted(key[1]))} {'.'.join(key[2:])}"
    return ".".join(key)


def judge_scaling(plan, coefficients, each, result) -> dict:
    """Test every quantity at the points against the form, make the contradicted ones unknown, and return the report on it."""
    positions = [value for value, _ in plan["points"]]
    at_points = [stage_quantities(e) for e in each]
    same: dict = {}  # quantities with the same values are one test, so that they get one verdict
    for key in dict.fromkeys(k for point in at_points for k in point):
        values, spreads, kept = zip(*(point.get(key, (0.0, 0.0, 0.0)) for point in at_points), strict=True)
        if "unknown" not in values and any(values):
            unit = "bandwidth" if "bandwidth_Bps" in key or "stream" in key else "rate"
            entry = same.setdefault((unit, *(f"{v:.10g}" for v in values)), {"keys": [], "values": values, "spreads": spreads, "unit": unit, "kept": max(kept)})
            entry["keys"].append(key)
    groups = list(same.values())
    totals = np.array([("or_rate_hz",) in g["keys"] or ("bandwidth_Bps",) in g["keys"] for g in groups])
    values, spreads = (np.array([g[k] for g in groups]) for k in ("values", "spreads"))
    enough = events_and_scale(values, spreads)[0].sum(axis=1) >= FEW_EFFECTIVE_EVENTS * (1 - 1e-9)
    shared = {"totals": POOR_FIT / max(1, int(np.sum(enough & totals))), "others": POOR_FIT / max(1, int(np.sum(enough & ~totals)))}
    verdicts, p_values, powers = ["not-tested"] * len(groups), ["unknown"] * len(groups), [0.0] * len(groups)
    if enough.any():
        found = scaling_verdicts(plan["form"], positions, plan["target"], values[enough], spreads[enough], np.where(totals[enough], shared["totals"], shared["others"]))
        for place, *outcome in zip(np.flatnonzero(enough), *found, strict=True):
            verdicts[place], p_values[place], powers[place] = outcome
    report = {"p_value_limits": shared, "quantities": {}, "contradicted_patterns": [], "patterns_and_overlaps_not_tested": 0, "possible_shift": {}}
    steeper = (*FORMS[plan["form"]], max(FORMS[plan["form"]]) + 1)
    shifts: dict = {}
    for group, verdict, p_value, power in zip(groups, verdicts, p_values, powers, strict=True):
        for key in group["keys"]:
            if key[0] not in ("overlap", "pattern"):
                report["quantities"][quantity_name(key)] = {"verdict": verdict, "p_value": p_value, "power": power}
            elif verdict == "contradicted":
                report["contradicted_patterns"].append(quantity_name(key))
            report["patterns_and_overlaps_not_tested"] += key[0] in ("overlap", "pattern") and verdict == "not-tested"
            if verdict == "contradicted":
                withdraw(result, key)
                result["unknown_because"].setdefault(quantity_name(key), f"the values at the points do not follow the form {plan['form']}, so the extrapolation does not "
                                                     "hold for it; take a form that contains its dependence too")
        if verdict == "contradicted":  # what one more power of x would change
            design = (np.array(positions)[:, None] / plan["target"]) ** np.array(steeper)
            change = float(abs((np.linalg.pinv(design).sum(axis=0) - coefficients) @ np.array(group["values"]))) * group["kept"]
            kind = "pattern" if any(k[0] == "pattern" for k in group["keys"]) else "other"
            shifts.setdefault((group["unit"], kind), []).append(change)
    for unit, key in (("rate", "or_rate_hz"), ("bandwidth", "bandwidth_Bps")):
        change = max(math.fsum(shifts.get((unit, "pattern"), [])), max(shifts.get((unit, "other"), [0.0])))
        if change and result[key] != "unknown":  # patterns exclude each other, so their shifts add up; those of paths overlap
            report["possible_shift"][key] = change
    return report


def pooling_conflicts(samples, stage, menu, shares, model) -> list:
    """[(quantity, p-value)]: do pooled samples give the same OR rate and bandwidth?"""
    from scipy import stats
    each = [stage_estimate([s], [1.0 / s["live_time_s"]], stage, menu, shares, model) for s in samples]
    found = []
    for name, spread in (("or_rate_hz", "or_rate_uncertainty_hz"), ("bandwidth_Bps", "bandwidth_uncertainty_Bps")):
        values = [e[name] for e in each]
        if "unknown" not in values and any(values):
            values = np.array([values])
            events, scale = events_and_scale(values, np.array([[0.0 if e[spread] == "unknown" else e[spread] for e in each]]))
            if events.sum() >= FEW_EFFECTIVE_EVENTS:
                chi_square = misfit((0,), [1.0] * len(each), 1.0, values, scale)
                found.append((name, float(stats.chi2.sf(chi_square[0], len(each) - 1))))
    return found


def read_extrapolation(doc, where, available) -> dict:
    fields(doc, where, ("variable", "target", "form", "points"), ("alternatives", "form_relative_uncertainty"))
    if not isinstance(doc["variable"], str) or not doc["variable"]:
        raise InputError(f"{where}.variable: a name is needed")
    form = choice(doc["form"], f"{where}.form", FORMS)
    points = []
    for i, point in enumerate(items(doc["points"], f"{where}.points")):
        fields(point, f"{where}.points[{i}]", ("value", "samples"))
        lowest = {"low": 0} if 0 in FORMS[form] else {"above": 0}  # without beam or source only the constant is left
        points.append((number(point["value"], f"{where}.points[{i}].value", **lowest), chosen(point["samples"], f"{where}.points[{i}]", available)))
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
    if not np.any(able_to_keep(stage, menu, shares)):  # switched off: nothing to extrapolate
        samples = plan["points"][0][1]
        return stage_estimate(samples, [1.0] * len(samples), stage, menu, shares, model, extrapolated=True)
    pooled = [[1.0 / sum(s["live_time_s"] for s in samples)] * len(samples) for _, samples in plan["points"]]
    each = [stage_estimate(samples, f, stage, menu, shares, model) for (_, samples), f in zip(plan["points"], pooled, strict=True)]
    rates = [e["or_rate_hz"] for e in each]
    if "unknown" in rates:
        return unknown_stage(stage, menu, shares, "at a point, " + next(e["unknown_because"]["or_rate_hz"] for e in each if e["or_rate_hz"] == "unknown"))
    spreads = [0.0 if e["or_rate_uncertainty_hz"] == "unknown" else e["or_rate_uncertainty_hz"] for e in each]
    try:
        fit = extrapolate(plan["form"], positions, plan["target"], rates, spreads)
    except Undetermined as exc:
        return unknown_stage(stage, menu, shares, str(exc))
    if fit["rate_hz"] <= 0:
        return unknown_stage(stage, menu, shares, f"the form {plan['form']} gives a rate that is not positive at the target")
    samples = [s for _, group in plan["points"] for s in group]
    factors = [c * f for c, group in zip(fit["coefficients"], pooled, strict=True) for f in group]
    result = stage_estimate(samples, factors, stage, menu, shares, model, extrapolated=True)
    scaling = judge_scaling(plan, fit["coefficients"], each, result)
    others, bandwidths, failed = {}, {}, {}
    volumes = [e["bandwidth_Bps"] for e in each]
    for form in plan["alternatives"]:
        try:
            other = extrapolate(form, positions, plan["target"], rates, spreads)
            others[form] = other["rate_hz"]
            if "unknown" not in (*volumes, result["bandwidth_Bps"]):
                bandwidths[form] = float(other["coefficients"] @ volumes)
        except (Refusal, Undetermined) as exc:
            failed[form] = str(exc)
    form_part = plan["stated"] if not others else max(abs(v / fit["rate_hz"] - 1.0) for v in others.values())
    volume_part = plan["stated"] if not others else max(abs(v / result["bandwidth_Bps"] - 1.0) for v in bandwidths.values()) if bandwidths and result["bandwidth_Bps"] else "unknown"
    statistical = "unknown" if result["or_rate_hz"] == "unknown" else result["or_rate_uncertainty_hz"] / result["or_rate_hz"]
    if form_part == "unknown":
        warnings.append(f"{where}: the uncertainty of the form of the extrapolation is unknown; give alternatives that the points can fix, or form_relative_uncertainty")
    weak = [k for k, v in scaling["quantities"].items() if v["verdict"] == "not-tested"]
    if weak or scaling["patterns_and_overlaps_not_tested"]:
        named = ", ".join(weak[:MOST_NAMED]) + (f" and {len(weak) - MOST_NAMED} more" if len(weak) > MOST_NAMED else "")
        parts = [named] * bool(weak) + [f"{scaling['patterns_and_overlaps_not_tested']} patterns or overlaps"] * bool(scaling["patterns_and_overlaps_not_tested"])
        warnings.append(f"{where}: scaling not tested, only assumed, for {' and '.join(parts)}: the points have too few events, or are too few or too close, to tell "
                        f"the form {plan['form']} from another power of {plan['variable']}")
    for key, change in scaling["possible_shift"].items():
        warnings.append(f"{where}: {key} passes its own test but holds parts that do not follow the form; with one more power of {plan['variable']} for them it changes by "
                        f"about {change:.3g}")
    if fit["p_value"] != "unknown" and fit["p_value"] < POOR_FIT:
        warnings.append(f"{where}: the form {plan['form']} does not describe the points (p = {fit['p_value']:.2g})")
    if fit["p_value"] == "unknown":
        warnings.append(f"{where}: as many points as parameters, so the form {plan['form']} is not tested")
    result["extrapolation"] = {
        "variable": plan["variable"], "target": plan["target"], "form": plan["form"], "largest_point": max(positions),
        "points": [{"value": x, "samples": [s["id"] for s in group], "or_rate_hz": r, "or_rate_uncertainty_hz": u, "coefficient": float(c)}
                   for (x, group), r, u, c in zip(plan["points"], rates, [e["or_rate_uncertainty_hz"] for e in each], fit["coefficients"], strict=True)],
        **{k: fit[k] for k in ("chi_square", "degrees_of_freedom", "p_value")}, "alternatives_hz": others, "alternatives_not_possible": failed,
        "alternatives_Bps": bandwidths, "bandwidth_form_relative_uncertainty": volume_part, "scaling": scaling,
        "statistical_relative_uncertainty": statistical, "form_relative_uncertainty": form_part,
        "relative_uncertainty": "unknown" if "unknown" in (statistical, form_part) else math.hypot(statistical, form_part)}
    return result


def judge_budget(budget, stage) -> dict:
    """Verdict per limit; the margin counts in units of the uncertainty, with that of an extrapolated form added."""
    block = stage.get("extrapolation", {})
    out = {}
    for limit, key in BUDGET_LIMITS.items():
        if limit not in budget:
            continue
        used, spread = stage[key], stage["or_rate_uncertainty_hz" if limit == "rate_hz" else "bandwidth_uncertainty_Bps"]
        form = block.get("form_relative_uncertainty" if limit == "rate_hz" else "bandwidth_form_relative_uncertainty", 0.0)
        entry = {"used": used, "limit": budget[limit], "headroom": budget["headroom"], "holds": "unknown", "margin_in_uncertainties": "unknown"}
        upper = stage.get("or_rate_upper_limit_95_hz" if limit == "rate_hz" else "bandwidth_upper_limit_95_Bps")
        if upper is not None:  # no event was kept: the sample does not show that the limit holds
            entry.update(upper_limit_95=upper, reason="no event is kept")
        elif used == "unknown":
            entry["reason"] = stage["unknown_because"].get(key) or next(iter(stage["unknown_because"].values()), "an event size is unknown")
        elif budget[limit] != "unknown":
            allowed = budget[limit] * (1.0 - budget["headroom"])
            entry.update(allowed=allowed, holds=bool(used <= allowed + ROUNDING * max(used, budget[limit])))
            if "unknown" not in (spread, form) and (combined := math.hypot(spread, form * used)) > 0:
                entry["margin_in_uncertainties"] = (allowed - used) / combined
            change = block["scaling"]["possible_shift"].get(key, 0.0) if block else 0.0
            if block and block["scaling"]["quantities"].get(key, {}).get("verdict", "not-tested") != "supported" and used:
                entry.update(holds="unknown", reason="the points cannot test the scaling that the extrapolation assumes")
            elif change and ((used - change <= allowed) if not entry["holds"] else (used + change > allowed)):
                entry.update(holds="unknown", reason="parts that do not follow the form could turn the verdict over")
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
    copies = equal_contents(samples)
    if len({tuple(s["labels"]) for s in samples}) > 1:
        raise Refusal("samples with different status labels are not mixed: " + ", ".join(f"{s['id']} {s['labels']}" for s in samples))
    if len({s["source_class"] for s in samples}) > 1:
        raise Refusal("samples of different source classes are not mixed: " + ", ".join(f"{s['id']} {s['source_class']}" for s in samples))
    available = {s["id"]: s for s in samples}
    labels, warnings = list(samples[0]["labels"]), copies
    if samples[0]["source_class"] == "simulation" and "provisional" not in labels:
        labels.append("provisional")
        warnings.append("the rates come from simulation: the label provisional is added")
    columns, entries, omitted, assumed, conflicts, incomplete = [], [], [], [], [], False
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
            table, _ = result.pop("pattern_table"), result.pop("spreads", None)
            values = [v for p in table["patterns"] for v in (p["rate_hz"], p["bandwidth_Bps"]) if v != "unknown"]
            if any(v < 0 for v in values):
                omitted.append(place)
            shown = list(result["unknown_because"])
            if shown:
                incomplete = True
                for reason in dict.fromkeys(result["unknown_because"].values()):
                    named = [k for k in shown if result["unknown_because"][k] == reason]
                    named = named[:MOST_NAMED] + [f"{len(named) - MOST_NAMED} more"] * (len(named) > MOST_NAMED)
                    warnings.append(f"{place}: unknown: {', '.join(named)}; {reason}")
            if result.get("extrapolation", {}).get("scaling", {}).get("patterns_and_overlaps_not_tested"):
                assumed.append(place)
            for group in [used] if plan is None else [g for _, g in plan["points"]]:
                if len(group) > 1:
                    conflicts += [(place, [s["id"] for s in group], *found) for found in pooling_conflicts(group, stage, menu, shares, model)]
            entries.append({"column": name, "stage": stage["id"], "prescales": {menu["paths"][i]["id"]: column["prescales"][menu["paths"][i]["id"]] for i in stage["members"]},
                            "table": table, **{k: result[k] for k in ("or_rate_hz", "or_rate_uncertainty_hz", "bandwidth_Bps", "bandwidth_uncertainty_Bps")}})
            if stage["budget"] is not None:
                result["budget"] = judge_budget(stage["budget"], result)
            few = [p["path"] for p in result["paths"] if p["effective_events"] != "unknown" and 0 < p["effective_events"] < FEW_EFFECTIVE_EVENTS * (1 - 1e-9)]
            if few:
                warnings.append(f"{place}: fewer than {FEW_EFFECTIVE_EVENTS:g} effective events for {', '.join(few)}; a symmetric uncertainty is only a rough one")
            empty = [n for n, zero in [("the stage", "or_rate_upper_limit_95_hz" in result), *((p["path"], "upper_limit_95_hz" in p) for p in result["paths"])] if zero]
            if empty:
                warnings.append(f"{place}: no event is kept by {', '.join(empty)}; the rate is not zero, see the upper limits")
            stages.append(result)
        columns.append({"column": name, "prescale_model": model, "samples": [s["id"] for s in used], "live_time_s": live_time, "stages": stages})
    distinct([c["column"] for c in columns], "columns")
    for place, group, name, p_value in conflicts:
        if p_value < POOR_FIT / len(conflicts):
            warnings.append(f"{place}: the samples {', '.join(group)} do not agree on {name} (p = {p_value:.2g}): other conditions, or a recording that is stated wrongly; "
                            "the value is their mean over the live time")
    table = None
    if omitted:
        incomplete = True
        warnings.append(f"no rate table: the extrapolation makes a pattern negative in {'; '.join(omitted)}. A form with fewer parameters, "
                        "or more events, is needed for the patterns. A rate or bandwidth that is itself negative is given as unknown")
    else:
        used = {s for c in columns for s in c["samples"]}
        table = {"schema": "trigger-rate-table/1", "table_id": doc["table_id"], "status": labels, "source_class": samples[0]["source_class"],
                 "samples": [s["id"] for s in samples if s["id"] in used], "producer": {"tool": TOOL},
                 "paths": {p["id"]: p["streams"] for p in menu["paths"]}, "entries": entries,
                 "notes": "Rates per unit of live time; uncertainties are statistical, without that of the form of an extrapolation."
                 + (f" Extrapolated in {'; '.join(assumed)}: some patterns have too few events to test the form, which is only assumed for them." if assumed else "")}
    verdicts = [v["holds"] for c in columns for s in c["stages"] for v in s.get("budget", {}).values()]
    status = "failed" if False in verdicts else "incomplete" if "unknown" in verdicts or incomplete else "ok"
    return {"status": status, "status_label": labels[0], "status_labels": labels, "source_class": samples[0]["source_class"],
            "budgets_hold": "not-given" if not verdicts else False if False in verdicts else "unknown" if "unknown" in verdicts else True,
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

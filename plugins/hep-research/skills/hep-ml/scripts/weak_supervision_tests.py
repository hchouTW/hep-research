#!/usr/bin/env python3
"""Null and injection tests of a weakly supervised search: does the selection make a bump where there is no signal, and what can it find?

Purpose: repeats the whole chain (train, score out of fold, cut, fit) on many background samples without signal and judges the local
significance of the signal region; then repeats it with injected signal.
Method and advice: <plugin root>/skills/hep-ml/references/ml-analysis-training-and-data.md, "Null and injection tests"

One run: a background sample; a classifier of signal region against sidebands (CWoLa); in each fold the same fraction of events with the highest
scores is kept (ties are drawn at random); the kept events are fitted in the sideband bins, with the signal region as one bin of free yield. The local z is the signed root of the
likelihood ratio of the fits with and without this yield (core/stats/background_families.py).
Series: "control" keeps random events, "reference" gives the features of the events to other events of the run, "null" is the chain itself.

Verdict, in this order (m, s, e: mean, standard deviation and standard error of z in a series; r: number of independent runs):
  inconclusive  too-few-runs      fewer than 10 independent runs
  inconclusive  fits-failed       more than 2% of the runs of a series gave no fit or no model; or z is the same in all runs of the control, or of
                                  a reference without a bump
  inconclusive  background-model  control: |m| > 3 e, and |m| above max_control_mean or above what the test of the chain would notice
  failed        no-k-folding      reference: m > 3 e. An event was scored by a model that saw it, or the score uses the resonant variable itself
  inconclusive  fold-offset       reference: m < -3 e and m < -max_offset. For one cut on the scores of all folds together (no column fold, or one
                                  fold): no bump, and a hole in the null runs or an offset down to -max_offset not excluded by 3 e. A bump is still "failed"
  failed        sculpting         null, z divided by the width s of the reference: its p-values fail a Kolmogorov-Smirnov test of uniformity, or its
                                  mean is above zero (Student's t, r - 1 degrees of freedom)
  failed        random-sign-sculpting  the z of the null spread more than those of the reference, by more than |m|: a bump in one run, a hole in
                                  the next. p-value from signs drawn anew. Each of the three tests of the null has a third of error_rate
  inconclusive  random-cut        more than half of the kept events were drawn at random from equal scores
  inconclusive  too-little-power  a mean shift of "sculpting" upward would be found with less than min_power (for one cut on all folds: less the offset), or a
                                  spread of "spread_ratio" times that of the reference would
  passed        no-bump-found
The width comes from the reference only. The null runs of the chain are never used to calibrate it: that would hide what is looked for.

Input: --background FILE (.csv, .npz, .parquet, .root; one row per event, unweighted), cut into disjoint subsets, or the generator of the
configuration; --signal FILE with the same columns, needed for "injection". Only simulation or declared sidebands: there is no option for data of
a signal region.
Configuration (JSON). Required:
  features             list of columns; the resonant variable must not be one of them
  resonant_variable    column, for example "mass"
  range, signal_region [low, high]; low <= value < high. The rest of the range is the sidebands. Rows outside the range are dropped and counted
  background_function  {"family": "expo-poly", "order": 1}; families and orders: core/stats/background_families.py; dijet and ua2 also need "sqrt_s"
  background_sample    "simulation" or "sidebands" (recorded data; then "blinded_region": [low, high], and any row in it is refused)
  selected_fraction    fraction of the events of a run that the cut keeps
  events_per_run       events per disjoint subset (not with a generator)
  classifier           {"train_bdt": {...}}: configuration of train_bdt.py without the columns, for example {"folds": 5, "backend": "xgboost",
                       "objective": "auc", "hyperparameters": {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [50]}}; or
                       {"command": "python3 train.py {events} {scores}"}
Optional, with the default:
  runs (all subsets; required with a generator); generator (null; a command with {seed} and {out}); event_column (null; names the original event when
  the sample holds copies); identical_rows ("refuse"; "expected" if all columns are so coarse that different events can agree);
  sideband_bins ([8, 8], below and above the signal region; or a list of edges under "bin_edges", with those of the signal region);
  error_rate (0.01); sculpting (0.5, the shift of the mean calibrated z that must be found); spread_ratio (1.6, the spread of z
  over that of the reference that must be found); min_power (0.8);
  max_control_mean (0.2); max_offset (0.2);
  injection (null; {"fractions": [0.01, 0.03], "runs": 50, "target_z": 3}): injected events in the range / background events in the signal region;
                      the kept background alone is fitted too, and a note says when the injected signal makes the selection sculpt it;
  correlation_stress (null; {"feature": "x1", "amounts": [0.1, 0.3], "runs": 50}): x + amount * sd(x) * (mass - mean) / sd(mass);
  table_format ("csv" or "npz", for a command); timeout_s (600, per command); seed (1)

Command: runs without a shell, in the folder of the configuration. {events} has the columns row, event, the features, the resonant variable and
in_signal_region (1 or 0); no column says which rows are injected. It writes {scores} with row, score and fold (the model that scored the row had not
seen this fold). Folds that depend on the resonant variable are refused; other wrong labels cannot be seen. Without the column fold one cut is made on all scores together, which passes only with many runs. For a score that was trained on other data any
label with several values will do, for example event modulo 5.
Copies: two equal rows are refused, because a classifier recognizes a copy that it was trained on. With event_column all copies of an event are kept in
one subset and one fold. Runs of a generator that share events count as fewer independent runs.

Output: one JSON object on stdout, also in --out-dir/report.json: status, status_label, verdict (passed, failed, inconclusive), reason, series, tests, power,
injection, correlation_stress, notes, defaults_used, and anomaly_validation for write_ml_artifact.py. --out-dir/runs.csv has one line per run. Both are written at the end only.
All significances are local; the global one is a task of hep-statistics.
Exit codes: 0 passed; 1 failed; 2 bad input; 3 inconclusive, a command that failed, interrupted, or a missing package.
Run: python3 <plugin root>/skills/hep-ml/scripts/weak_supervision_tests.py --background FILE --signal FILE --config FILE --out-dir PATH --jobs 4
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
import multiprocessing
import os
import sys
import tempfile
from collections import Counter
from multiprocessing.connection import wait
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
for _folder in (Path(__file__).resolve().parents[3], Path(__file__).resolve().parents[1] / "assets", Path(__file__).resolve().parent):
    sys.path.insert(0, str(_folder))
import search_hyperparameters as programs  # noqa: E402  how a user command is started and ended
import table_reader  # noqa: E402
import train_bdt  # noqa: E402
from core.stats import background_families  # noqa: E402
from core.stats.distribution_tests import gof_statistic, kolmogorov_p  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402

try:  # --help works without them; run() refuses to run without them
    import numpy as np
    from scipy import stats
except ImportError:  # pragma: no cover
    np = stats = None  # type: ignore[assignment]

INSTALL = "pip install 'numpy>=2.4,<3' 'scipy>=1.17,<2'"
MIN_RUNS = 10            # [Proposal] below this a mean and a width say nothing
MAX_FAILED = 0.02        # [Proposal] share of the runs of a series without a result
STANDARD_ERRORS = 3.0    # steps a and b
SAME_Z = 1e-9             # local z that agree to this part of their size do not vary: far above the rounding of a fit, far below any statistical spread
RATIO_LIMIT = 100.0       # largest ratio of two spreads that is looked at
FOLD_CHANCE = 1e-9       # [Proposal] folds that depend on the resonant variable with a smaller p-value are refused
TESTS = 3                # tests of the null runs, which share error_rate: uniform p-values, mean above zero, spread above that of the reference
UNMOVED_ROWS = 0.05      # [Proposal] rows that keep their features in the reference, because no other event has as many copies
REQUIRED = ("features", "resonant_variable", "range", "signal_region", "background_function", "background_sample", "selected_fraction", "classifier")
DEFAULTS = {"events_per_run": None, "runs": None, "generator": None, "event_column": None, "identical_rows": "refuse", "sideband_bins": [8, 8],
            "bin_edges": None, "sqrt_s": None, "blinded_region": None, "error_rate": 0.01, "sculpting": 0.5, "min_power": 0.8, "spread_ratio": 1.6, "max_control_mean": 0.2,
            "max_offset": 0.2, "injection": None, "correlation_stress": None, "table_format": "csv", "timeout_s": 600, "seed": 1}
INJECTION = {"fractions": None, "runs": 50, "target_z": 3.0}
STRESS = {"feature": None, "amounts": None, "runs": 50}
SET_HERE = ("features", "label", "signal_label", "weight", "event_number", "id", "tree", "task", "mass_column", "fold_manifest", "fold_group_columns",
            "working_point_efficiencies", "working_point_bins", "domain_events", "n_threads", "seed", "units", "training_sample_kind")
OWN_COLUMNS = ("row", "event", "in_signal_region", "score", "fold", "one", "region")
STREAMS = {"subsets": 0, "sample": 1, "control": 2, "reference": 3, "null": 4, "injection": 5, "stress": 6}
RUN_COLUMNS = ("series", "amount", "run", "z", "fitted_yield", "events", "kept", "injected", "injected_kept", "z_background", "problem")


class InputError(ValueError):
    """Bad input: exit 2."""


class Stop(Exception):
    """The whole test ends without a verdict: status and fields of the report."""

    def __init__(self, status, **fields):
        super().__init__(status, fields)
        self.status, self.fields = status, fields

    def __reduce__(self):
        return _stop_again, (self.status, self.fields)


def _stop_again(status, fields):
    return Stop(status, **fields)


class NoResult(Exception):
    """One run gave no model or no fit; it is counted."""


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input."""

    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


# ---- configuration ---------------------------------------------------------------------------------------------------

def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def number(cfg: dict, key: str, low: float, high: float, where: str = "") -> None:
    if not is_number(cfg[key]) or not low < cfg[key] < high:
        raise InputError(f"{where}{key} must be a number above {low:g}" + (f" and below {high:g}" if math.isfinite(high) else "") + f", not {cfg[key]!r}")


def whole(cfg: dict, key: str, low: int, where: str = "") -> None:
    if not isinstance(cfg[key], int) or isinstance(cfg[key], bool) or not low <= cfg[key] < 2 ** 31:
        raise InputError(f"{where}{key} must be a whole number from {low} on, not {cfg[key]!r}")


def interval(cfg: dict, key: str) -> None:
    pair = cfg[key]
    if not (isinstance(pair, list) and len(pair) == 2 and all(map(is_number, pair)) and pair[0] < pair[1]):
        raise InputError(f"{key} must be [low, high] with low < high, not {pair!r}")


def with_defaults(cfg, defaults: dict, required, where: str) -> dict:
    if not isinstance(cfg, dict):
        raise InputError(f"{where} must be a JSON object")
    if unknown := sorted(set(cfg) - set(defaults) - set(required)):
        raise InputError(f"{where}: unknown key {', '.join(unknown)}; known are {', '.join([*required, *defaults])}")
    if missing := [k for k in required if k not in cfg]:
        raise InputError(f"{where}: {', '.join(missing)} missing (no default)")
    return {**defaults, **cfg}


def template(command, fields: dict, where: str) -> None:
    try:
        arguments = programs.command_arguments(command, fields)
    except programs.InputError as exc:
        raise InputError(f"{where}: {exc}") from exc
    if absent := [k for k, v in fields.items() if not any(v in a for a in arguments)]:
        raise InputError(f"{where}: the command does not use {', '.join('{' + k + '}' for k in absent)}")


def read_config(path: Path) -> dict:
    try:
        given = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read the configuration {path}: {exc}") from exc
    cfg = with_defaults(given, DEFAULTS, REQUIRED, "configuration")
    cfg["defaults_used"] = sorted(set(DEFAULTS) - set(given))
    names = cfg["features"]
    if not (isinstance(names, list) and names and all(isinstance(f, str) and f for f in names) and len(set(names)) == len(names)):
        raise InputError("features must be a list of different column names")
    for key in ("resonant_variable", "event_column"):
        if not (isinstance(cfg[key], str) and cfg[key]) and not (key == "event_column" and cfg[key] is None):
            raise InputError(f"{key} must be the name of a column")
    if cfg["resonant_variable"] in names:
        raise InputError(f"the resonant variable {cfg['resonant_variable']} is one of the features: a classifier of signal region against sidebands would cut on it. Take it out")
    if cfg["event_column"] in (*names, cfg["resonant_variable"]):
        raise InputError("event_column names an event; it cannot be a feature or the resonant variable")
    if taken := sorted(set(OWN_COLUMNS) & {*names, cfg["resonant_variable"]}):
        raise InputError(f"column {', '.join(taken)}: this name has a meaning of its own in the tables of this tool; rename the column")
    interval(cfg, "range")
    interval(cfg, "signal_region")
    (low, high), (a, b) = cfg["range"], cfg["signal_region"]
    if not (low <= a and b <= high and (low, high) != (a, b)):
        raise InputError("signal_region must lie inside range and leave sidebands")
    if cfg["background_sample"] not in ("simulation", "sidebands"):
        raise InputError('background_sample must be "simulation" or "sidebands"')
    if (cfg["background_sample"] == "sidebands") != (cfg["blinded_region"] is not None):
        raise InputError('blinded_region goes with background_sample "sidebands", and only with it: the region of the recorded data that nobody may look at yet')
    if cfg["blinded_region"] is not None:
        interval(cfg, "blinded_region")
        if cfg["blinded_region"][0] < high and low < cfg["blinded_region"][1]:
            raise InputError("range and blinded_region overlap; choose range and signal_region inside one sideband")
    number(cfg, "selected_fraction", 0, 1)
    number(cfg, "error_rate", 0, 0.5)
    number(cfg, "min_power", 0, 1)
    number(cfg, "spread_ratio", 1, RATIO_LIMIT)
    number(cfg, "timeout_s", 0, math.inf)
    for key in ("sculpting", "max_control_mean", "max_offset"):
        number(cfg, key, 0, math.inf)
    whole(cfg, "seed", 0)
    if cfg["generator"] is None:
        if cfg["events_per_run"] is None:
            raise InputError("events_per_run is missing: how many events of --background make one run")
        whole(cfg, "events_per_run", 100)
    else:
        if cfg["events_per_run"] is not None or cfg["background_sample"] != "simulation":
            raise InputError('a generator goes with background_sample "simulation" and without events_per_run: it decides how many events it writes')
        if cfg["runs"] is None:
            raise InputError("runs is missing: how many samples the generator shall make")
        template(cfg["generator"], {"seed": "<seed>", "out": "<out>"}, "generator")
    if cfg["runs"] is not None:
        whole(cfg, "runs", 1)
    if cfg["identical_rows"] not in ("refuse", "expected"):
        raise InputError('identical_rows must be "refuse" or "expected"')
    if cfg["table_format"] not in ("csv", "npz"):
        raise InputError('table_format must be "csv" or "npz"')
    if cfg["table_format"] == "npz" and {"file", "allow_pickle"} & {*names, cfg["resonant_variable"]}:
        raise InputError('a column named "file" or "allow_pickle" cannot be written to .npz; use table_format "csv"')
    read_bins(cfg, given)
    read_classifier(cfg)
    read_series(cfg)
    return cfg


def read_bins(cfg: dict, given: dict) -> None:
    """edges and region_bin: the sideband bins with the signal region as one bin between them."""
    (low, high), (a, b) = cfg["range"], cfg["signal_region"]
    if cfg["bin_edges"] is not None:
        if "sideband_bins" in given:
            raise InputError("give sideband_bins or bin_edges, not both")
        edges = cfg["bin_edges"]
        if not (isinstance(edges, list) and all(map(is_number, edges)) and all(x < y for x, y in zip(edges, edges[1:]))
                and edges and edges[0] == low and edges[-1] == high and a in edges and edges.index(a) + 1 < len(edges) and edges[edges.index(a) + 1] == b):
            raise InputError("bin_edges must increase from the low to the high end of range and hold the signal region as one bin")
        cfg["edges"] = [float(e) for e in edges]
    else:
        bins = cfg["sideband_bins"]
        if not (isinstance(bins, list) and len(bins) == 2 and all(isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 1000 for n in bins)):
            raise InputError("sideband_bins must be two whole numbers: bins below and above the signal region")
        cfg["edges"] = []
        for start, end, count, side in ((low, a, bins[0], "below"), (b, high, bins[1], "above")):
            if (count > 0) != (start < end):
                raise InputError(f"sideband_bins: {count} bins {side} the signal region do not fit the range; give 0 exactly when there is no sideband on this side")
            cfg["edges"] += [start + (end - start) * i / count for i in range(count)] + [end] if count else [start]
    cfg["region_bin"] = cfg["edges"].index(a)
    try:
        model = background_families.Model(cfg["background_function"], cfg["edges"], cfg["sqrt_s"])
    except background_families.FamilyError as exc:
        raise InputError(f"background_function: {exc}") from exc
    if len(cfg["edges"]) - 2 <= model.k:
        raise InputError(f"{len(cfg['edges']) - 2} sideband bins are too few for the {model.k} parameters of the background function; use more bins")


def read_classifier(cfg: dict) -> None:
    choice = cfg["classifier"]
    if not (isinstance(choice, dict) and len(choice) == 1 and set(choice) <= {"train_bdt", "command"}):
        raise InputError('classifier must be {"train_bdt": {...}} or {"command": "..."}')
    if "command" in choice:
        template(choice["command"], {"events": "<events>", "scores": "<scores>"}, "classifier")
        return
    options = choice["train_bdt"]
    if not isinstance(options, dict):
        raise InputError("classifier: train_bdt must be a JSON object, the configuration of train_bdt.py without the columns")
    if taken := sorted(set(SET_HERE) & set(options)):
        raise InputError(f"classifier: {', '.join(taken)} in train_bdt is set by this tool; leave it out")


def read_series(cfg: dict) -> None:
    for key, defaults, values in (("injection", INJECTION, "fractions"), ("correlation_stress", STRESS, "amounts")):
        if cfg[key] is None:
            continue
        required = [k for k, v in defaults.items() if v is None]
        optional = {k: v for k, v in defaults.items() if v is not None}
        cfg["defaults_used"] += [f"{key}.{k}" for k in optional if isinstance(cfg[key], dict) and k not in cfg[key]]
        cfg[key] = part = with_defaults(cfg[key], optional, required, key)
        whole(part, "runs", MIN_RUNS, f"{key}: ")
        listed = part[values]
        if not (isinstance(listed, list) and listed and all(is_number(v) and v != 0 and (v > 0 or key != "injection") for v in listed)
                and all(x < y for x, y in zip(listed, listed[1:]))):
            raise InputError(f"{key}: {values} must be increasing numbers other than 0" + (", all above 0 (the null runs are the case 0)" if key == "injection" else ""))
    if cfg["injection"]:
        number(cfg["injection"], "target_z", 0, math.inf, "injection: ")
    if cfg["correlation_stress"] and cfg["correlation_stress"]["feature"] not in cfg["features"]:
        raise InputError("correlation_stress: feature must be one of the features")


# ---- samples ---------------------------------------------------------------------------------------------------------

def row_hashes(x, mass):
    """One 64-bit number per row, equal for equal rows."""
    table = np.ascontiguousarray(np.column_stack([x, mass]) + 0.0)  # -0.0 and 0.0 are one value
    table[np.isnan(table)] = np.nan
    return np.array([int.from_bytes(hashlib.blake2b(row.tobytes(), digest_size=8).digest(), "little") for row in table], dtype=np.uint64)


def read_events(path, cfg: dict, name: str, tree=None, event_column=None) -> dict:
    """Features, resonant variable and event (a whole number per original event) of the rows inside the range."""
    try:
        numbers = table_reader.read_table(path, [*cfg["features"], cfg["resonant_variable"], *([event_column] if event_column else [])],
                                          as_stored=[event_column] if event_column else [], tree=tree)
    except table_reader.MissingDependency as exc:
        raise Stop("missing-dependency", package=exc.package, install=exc.install) from exc
    except (table_reader.TableError, ValueError, TypeError) as exc:
        raise InputError(f"{name}: {exc}") from exc
    for column in (*cfg["features"], cfg["resonant_variable"]):
        if numbers[column].ndim != 1 or numbers[column].dtype == object:
            raise InputError(f"{name}: column {column} must hold one number per row")
    x = np.column_stack([numbers[f] for f in cfg["features"]]).astype(float)
    mass = np.asarray(numbers[cfg["resonant_variable"]], float)
    if np.isinf(x).any() or not np.isfinite(mass).all():
        raise InputError(f"{name}: an infinite feature, or a resonant variable that is no finite number; remove these rows, or write an absent feature as nan")
    if cfg["blinded_region"] is not None and ((mass >= cfg["blinded_region"][0]) & (mass < cfg["blinded_region"][1])).any():
        raise InputError(f"{name}: there are rows inside the blinded region. Give a file without them")
    inside = (mass >= cfg["range"][0]) & (mass < cfg["range"][1])
    x, mass = x[inside], mass[inside]
    if event_column:
        event = np.unique(numbers[event_column][inside], return_inverse=True)[1].reshape(-1).astype(np.int64)
    else:
        event = np.arange(len(mass))
    return {"x": x, "mass": mass, "event": event, "outside": int((~inside).sum())}


def refuse_copies(sample: dict, cfg: dict, name: str):
    """The hashes of the rows; equal rows of different events are refused."""
    hashes = row_hashes(sample["x"], sample["mass"])
    if cfg["identical_rows"] == "refuse":
        pairs = np.unique(np.column_stack([hashes, sample["event"].astype(np.uint64)]), axis=0)
        copies = len(pairs) - len(np.unique(pairs[:, 0]))
        if copies:
            raise InputError(f"{name}: {copies} rows are copies of others, as in a bootstrap sample. Copies in different folds are recognized by the classifier and make a "
                             "false bump. Use disjoint events; or name the original event with event_column, which keeps its copies in one fold; or, if all columns are so coarse that "
                             'different events can agree, set identical_rows to "expected"')
    return hashes


def fold_follows(fold, mass, event) -> bool:
    """Whether the folds differ in the resonant variable: chi-square of the folds against the quarters of the variable, far beyond chance."""
    quarter = np.searchsorted(np.quantile(mass, [0.25, 0.5, 0.75]), mass, side="right")
    counts = np.zeros((fold.max() + 1, 4))
    np.add.at(counts, (fold, quarter), 1)
    expected = counts.sum(1, keepdims=True) * counts.sum(0) / counts.sum()
    if len(counts) < 2 or expected.min() < 5:
        return False
    chance = ((counts - expected) ** 2 / expected).sum() * len(np.unique(event)) / len(event)  # copies of an event are not independent
    return bool(stats.chi2.sf(chance, 3 * (len(counts) - 1)) < FOLD_CHANCE)


def random_of(cfg: dict, stream: str, *where: int):
    return np.random.default_rng([cfg["seed"], STREAMS[stream], *where])


def region_of(cfg: dict, mass):
    return (mass >= cfg["signal_region"][0]) & (mass < cfg["signal_region"][1])


def cut_into_runs(sample: dict, cfg: dict) -> tuple[list, int]:
    """Row numbers of the disjoint subsets, whole events each; and the number of events left over."""
    names, sizes = np.unique(sample["event"], return_counts=True)
    size = cfg["events_per_run"]
    possible = len(names) // size
    if not possible:
        raise InputError(f"--background has {len(names)} events in the range, fewer than events_per_run = {size}")
    count = possible if cfg["runs"] is None else cfg["runs"]
    if count > possible:
        raise InputError(f"--background gives {possible} disjoint subsets of {size} events, not {count}. Use a larger sample, a smaller events_per_run, or fewer runs")
    place = np.empty(len(names), dtype=np.int64)
    place[random_of(cfg, "subsets").permutation(len(names))] = np.arange(len(names))
    subset = np.repeat(place // size, sizes)
    rows = np.argsort(sample["event"], kind="stable")
    order = np.argsort(subset, kind="stable")
    bounds = np.searchsorted(subset[order], np.arange(count + 1))
    return [rows[order[bounds[i]:bounds[i + 1]]] for i in range(count)], len(names) - count * size


class Chain:
    """One worker's view of the test: configuration, samples and a scratch folder."""

    def __init__(self, cfg: dict, folder: str):
        self.cfg, self.folder = cfg, Path(folder)
        self.model = background_families.Model(cfg["background_function"], cfg["edges"], cfg["sqrt_s"])
        self.model.signal = np.zeros(len(cfg["edges"]) - 1)
        self.model.signal[cfg["region_bin"]] = 1.0
        load = {name: (np.load(self.folder / f"{name}.npy", mmap_mode="r") if (self.folder / f"{name}.npy").is_file() else None)
                for name in ("x", "mass", "event", "rows", "bounds", "signal_x", "signal_mass")}
        self.stored = load

    def background(self, run: int) -> dict:
        cfg = self.cfg
        if cfg["generator"] is None:
            rows = self.stored["rows"][self.stored["bounds"][run]:self.stored["bounds"][run + 1]]
            return {**{k: np.asarray(self.stored[k][rows]) for k in ("x", "mass", "event")}, "outside": 0, "hashes": None}
        with tempfile.TemporaryDirectory(dir=self.folder) as place:
            out = Path(place) / f"sample.{cfg['table_format']}"
            seed = int(random_of(cfg, "sample", run).integers(1, 2 ** 31))
            self.call(cfg["generator"], {"seed": str(seed), "out": str(out)}, out, f"the generator in run {run}")
            sample = read_events(out, cfg, f"generator, run {run}", event_column=cfg["event_column"])
        sample["hashes"] = refuse_copies(sample, cfg, f"generator, run {run}")
        return sample

    def call(self, command: str, fields: dict, out: Path, name: str) -> None:
        try:
            done = programs.call(programs.command_arguments(command, fields), self.cfg["timeout_s"], cwd=self.cfg["folder"])
        except programs.TrialError as exc:
            raise Stop("incomplete", reason="command-failed", detail=f"{name}: {exc}".replace("trial_timeout_s", "timeout_s")) from exc
        if done.returncode:
            raise Stop("incomplete", reason="command-failed", detail=f"{name} ended with exit code {done.returncode}: {done.stderr.strip()[-600:]}")
        if not out.is_file():
            raise Stop("incomplete", reason="command-failed", detail=f"{name} ended with exit code 0 but did not write its table")

    def shuffled(self, sample: dict, rng) -> dict:
        """Rows in random order and events with random numbers, so that neither shows which rows are injected."""
        order = rng.permutation(len(sample["mass"]))
        names, index = np.unique(sample["event"], return_inverse=True)
        return {"x": sample["x"][order], "mass": sample["mass"][order], "event": rng.permutation(len(names))[index.reshape(-1)][order],
                "injected": sample.get("injected", np.zeros(len(order), dtype=bool))[order]}

    def permuted(self, sample: dict, rng) -> dict:
        """The features of every event go to another event with as many rows, all features together."""
        x = np.empty_like(sample["x"])
        order = np.argsort(sample["event"], kind="stable")
        starts, sizes = np.unique(sample["event"][order], return_index=True, return_counts=True)[1:]
        for size in np.unique(sizes):
            places = order[starts[sizes == size][:, None] + np.arange(size)]
            x[places] = sample["x"][places[rng.permutation(len(places))]]
        return {**sample, "x": x}

    def with_signal(self, sample: dict, fraction: float, rng) -> dict:
        mean = fraction * int(region_of(self.cfg, sample["mass"]).sum())
        count, available = int(rng.poisson(mean)), len(self.stored["signal_mass"])
        if count > available:
            raise InputError(f"injection: a run needs {count} signal events in the range, --signal has {available}. Use a larger signal sample or smaller fractions")
        rows = rng.choice(available, count, replace=False)
        return {"x": np.concatenate([sample["x"], self.stored["signal_x"][rows]]), "mass": np.concatenate([sample["mass"], self.stored["signal_mass"][rows]]),
                "event": np.concatenate([sample["event"], sample["event"].max() + 1 + np.arange(count)]),
                "injected": np.arange(len(sample["mass"]) + count) >= len(sample["mass"])}

    # ---- scores
    def scores(self, sample: dict, run: int, series: str):
        with tempfile.TemporaryDirectory(dir=self.folder) as place:
            if "command" in self.cfg["classifier"]:
                return self.command_scores(sample, Path(place), f"the classifier in run {run} ({series})")
            return self.bdt_scores(sample, Path(place), run, series)

    def bdt_scores(self, sample: dict, place: Path, run: int, series: str):
        options = self.cfg["classifier"]["train_bdt"]
        names = {f"feature {j}": sample["x"][:, j] for j in range(sample["x"].shape[1])}
        table, config, out = place / "events.npz", place / "config.json", place / "run"
        np.savez(table, allow_pickle=False, event=sample["event"], one=np.ones(len(sample["mass"])), region=region_of(self.cfg, sample["mass"]).astype(np.int64), **names)
        seed = int(random_of(self.cfg, "null", run).integers(1, 2 ** 31))
        config.write_text(json.dumps({"importance_events": 1000, **options, "features": list(names), "label": "region", "signal_label": 1, "weight": "one",
                                      "event_number": "event", "domain_events": 0, "seed": seed}), encoding="utf-8")
        try:
            train_bdt.run(argparse.Namespace(data=str(table), config=str(config), negative_weights="reject", out_dir=str(out), label=None, status="unvalidated"))
        except train_bdt.InputError as exc:
            raise InputError(f"train_bdt.py refused run {run} ({series}): {exc}") from exc
        except train_bdt.Stop as stop:
            if stop.status == "failed":
                raise NoResult(f"train_bdt.py: {stop}") from None
            raise Stop(stop.status, **stop.fields) from stop
        scored = table_reader.read_table(out / "scores.csv", ["id", "fold", "score"])
        order = scored["id"].astype(np.int64)
        score, fold = np.empty(len(order)), np.empty(len(order), dtype=np.int64)
        score[order], fold[order] = scored["score"], scored["fold"].astype(np.int64)
        return score, fold

    def command_scores(self, sample: dict, place: Path, name: str):
        cfg = self.cfg
        events, out = (place / f"{part}.{cfg['table_format']}" for part in ("events", "scores"))
        columns = {"row": np.arange(len(sample["mass"])), "event": sample["event"], **{f: sample["x"][:, j] for j, f in enumerate(cfg["features"])},
                   cfg["resonant_variable"]: sample["mass"], "in_signal_region": region_of(cfg, sample["mass"]).astype(np.int64)}
        if cfg["table_format"] == "npz":
            with events.open("wb") as handle:
                np.savez(handle, allow_pickle=False, **columns)
        else:
            with events.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(columns)
                writer.writerows(zip(*(c.tolist() for c in columns.values())))
        self.call(cfg["classifier"]["command"], {"events": str(events), "scores": str(out)}, out, name)
        try:
            header = table_reader.table_columns(out)
            wanted = [c for c in ("row", "score", "fold") if c != "fold" or c in header]
            given = table_reader.read_table(out, wanted, as_stored=["fold"] if "fold" in header else [])
        except (table_reader.TableError, ValueError, TypeError) as exc:
            raise InputError(f"{name} wrote a table that cannot be used: {exc}") from exc
        if any(v.ndim != 1 for v in given.values()) or not np.array_equal(np.sort(given["row"]), columns["row"]):
            raise InputError(f"{name}: its table must hold every row number of {{events}} exactly once")
        if not np.isfinite(given["score"]).all():
            raise InputError(f"{name}: a score is no finite number")
        if "fold" in given and any(str(k).strip().lower() in ("", "nan", "none", "<na>") for k in np.unique(given["fold"].astype(str))):
            raise InputError(f"{name}: a row has no fold (empty or nan). Write for each row the fold of the model that scored it")
        order = np.argsort(given["row"])
        fold = np.unique(given["fold"][order], return_inverse=True)[1].reshape(-1) if "fold" in given else None
        if fold is not None and fold_follows(fold, sample["mass"], sample["event"]):
            raise InputError(f"{name}: the fold depends on {cfg['resonant_variable']}. The same fraction is kept in each fold, so such folds hide a bump. Make them from the column event, "
                             "and write for each row the fold of the model that scored it")
        rows, events_seen = len(sample["event"]), len(np.unique(sample["event"]))
        if rows > events_seen:
            if fold is None:
                raise InputError(f"{name}: the sample holds copies of events, and without a column fold nobody can see whether they were in different folds. Write the fold of each row")
            if len(np.unique(np.column_stack([sample["event"], fold]), axis=0)) > events_seen:
                raise InputError(f"{name}: copies of one event are in different folds, so the classifier recognizes them. Make the folds from the column event")
        return given["score"][order], fold

    # ---- cut and fit
    def cut(self, score, fold, rng):
        """The same fraction of the events with the highest scores in each fold."""
        keep = np.zeros(len(score), dtype=bool)
        ties = rng.random(len(score))
        for k in [None] if fold is None else np.unique(fold):
            rows = np.arange(len(score)) if k is None else np.flatnonzero(fold == k)
            order = rows[np.lexsort((ties[rows], score[rows]))]
            wanted = round(self.cfg["selected_fraction"] * len(order))
            if not wanted:
                raise InputError(f"a fold with {len(order)} events keeps none at selected_fraction = {self.cfg['selected_fraction']:g}; use fewer folds or more events per run")
            keep[order[len(order) - wanted:]] = True
        return keep

    def local_z(self, mass) -> tuple[float, float]:
        """Signed root of the likelihood ratio of the yield in the signal region, and this yield."""
        counts = np.histogram(mass, self.cfg["edges"])[0].astype(float)
        without = background_families.fit(self.model, counts)
        if not without["converged"]:
            raise NoResult("the fit without a yield did not converge")
        inside = float(counts[self.cfg["region_bin"]])
        if inside > 0 and counts.sum() == inside:  # a background that goes to 0 fits exactly: the fit has a limit (-ln L = 0), but no minimum
            return math.sqrt(2.0 * without["nll"]), inside
        start = counts[self.cfg["region_bin"]] - without["means"][self.cfg["region_bin"]]
        free = background_families.fit(self.model, counts, "free", [[*without["theta"], float(start)]])
        if not free["converged"]:
            raise NoResult("the fit with a free yield did not converge")
        return math.copysign(math.sqrt(max(0.0, 2.0 * (without["nll"] - free["nll"]))), free["mu"]), float(free["mu"])

    def record(self, series: str, amount, run: int, sample: dict, choose) -> dict:
        row = {"series": series, "amount": amount, "run": run, "z": None, "fitted_yield": None, "events": len(sample["mass"]), "kept": None,
               "injected": int(sample["injected"].sum()), "injected_kept": None, "z_background": None, "problem": None}
        try:
            keep = choose()
            row["kept"], row["injected_kept"] = int(keep.sum()), int((keep & sample["injected"]).sum())
            row["z"], row["fitted_yield"] = self.local_z(sample["mass"][keep])
            if series == "injection":
                row["z_background"] = self.local_z(sample["mass"][keep & ~sample["injected"]])[0]
        except NoResult as exc:
            row["problem"] = str(exc)
        return row

    def selected(self, sample: dict, run: int, series: str, rng, seen: dict):
        def choose():
            score, fold = self.scores(sample, run, series)
            seen["folds"] = None if fold is None else len(np.unique(fold))
            keep = self.cut(score, fold, rng)
            seen["by_chance"] = share_by_chance(score, keep, fold)
            return keep
        return choose

    def null_run(self, run: int) -> dict:
        """The same sample with random scores, with permuted features, and as it is."""
        sample = self.background(run)
        if len(sample["mass"]) < 100:
            raise InputError(f"run {run} has {len(sample['mass'])} rows in the range; at least 100 are needed")
        facts = {"outside": sample["outside"], "hashes": sample["hashes"], "copies": len(sample["mass"]) - len(np.unique(sample["event"]))}
        sizes = np.unique(sample["event"], return_counts=True)[1]
        alone = [s for s, n in zip(*np.unique(sizes, return_counts=True)) if n == 1]
        if sum(alone) > UNMOVED_ROWS * len(sample["mass"]):
            raise InputError("event_column gives many events of different sizes, so their features cannot be exchanged. It must name single events, not runs or files")
        rng = random_of(self.cfg, "control", run)
        sample = self.shuffled(sample, rng)
        rows = [self.record("control", 0.0, run, sample, lambda: self.cut(rng.random(len(sample["mass"])), None, rng)),
                self.record("no cut", 0.0, run, sample, lambda: np.ones(len(sample["mass"]), dtype=bool))]
        rng_reference = random_of(self.cfg, "reference", run)
        permuted = self.permuted(sample, rng_reference)
        rows.append(self.record("reference", 0.0, run, permuted, self.selected(permuted, run, "reference", rng_reference, facts)))
        rows.append(self.record("null", 0.0, run, sample, self.selected(sample, run, "null", random_of(self.cfg, "null", run, 1), facts)))
        return {"rows": rows, **facts}

    def injected_run(self, run: int, place: int) -> dict:
        fraction = self.cfg["injection"]["fractions"][place]
        rng = random_of(self.cfg, "injection", run, place)
        sample = self.shuffled(self.with_signal(self.background(run), fraction, rng), rng)
        return {"rows": [self.record("injection, no cut", fraction, run, sample, lambda: np.ones(len(sample["mass"]), dtype=bool)),
                         self.record("injection", fraction, run, sample, self.selected(sample, run, "injection", rng, {}))]}

    def stressed_run(self, run: int, place: int) -> dict:
        amount, column = self.cfg["correlation_stress"]["amounts"][place], self.cfg["features"].index(self.cfg["correlation_stress"]["feature"])
        rng = random_of(self.cfg, "stress", run, place)
        sample = self.shuffled(self.background(run), rng)
        x, mass = sample["x"].copy(), sample["mass"]
        x[:, column] += amount * np.nanstd(x[:, column]) * (mass - mass.mean()) / mass.std()
        sample["x"] = x
        return {"rows": [self.record("correlation stress", amount, run, sample, self.selected(sample, run, "correlation stress", rng, {}))]}

    def results_of(self, task) -> dict:
        kind, *where = task
        return {"null": self.null_run, "injection": self.injected_run, "stress": self.stressed_run}[kind](*where)


# ---- many runs -------------------------------------------------------------------------------------------------------

def work(cfg: dict, folder: str, tasks: list, pipe) -> None:
    """One worker process: does its tasks and sends the results; ends its commands when it is stopped."""
    try:
        with programs.ended_by_signals():
            chain = Chain(cfg, folder)
            for task in tasks:
                pipe.send(("done", task, chain.results_of(task)))
            pipe.send(("end", None, None))
    except programs.Interrupted:
        pass
    except (InputError, Stop) as exc:
        pipe.send(("stop", None, exc))
    except Exception as exc:  # reaches the caller as an error of the tool, not as a silent gap
        pipe.send(("stop", None, RuntimeError(f"{type(exc).__name__}: {exc}")))
        raise
    finally:
        pipe.close()


def do_all(cfg: dict, folder: str, tasks: list, jobs: int) -> dict:
    """{task: result}. The results do not depend on the number of processes."""
    context, results, workers = multiprocessing.get_context("spawn"), {}, []
    before = dict(os.environ)
    try:
        os.environ.update(programs.thread_limits())  # read by the libraries of a new process: one thread each, or the fits occupy every core
        try:
            for k in range(min(jobs, len(tasks))):
                reader, writer = context.Pipe(duplex=False)
                child = context.Process(target=work, args=(cfg, folder, tasks[k::jobs], writer), daemon=True)
                workers.append((child, reader))
                child.start()
                writer.close()
        finally:
            for name in programs.thread_limits():
                if name not in before:
                    os.environ.pop(name, None)
        running = {reader for _, reader in workers}
        while running:
            for reader in wait(list(running)):
                try:
                    kind, task, result = reader.recv()
                except EOFError:
                    raise Stop("incomplete", reason="worker-ended", detail="a worker process ended without a result, for example for lack of memory; use fewer --jobs") from None
                if kind == "stop":
                    raise result
                if kind == "end":
                    running.discard(reader)
                else:
                    results[task] = result
    finally:
        for child, reader in workers:
            if child.pid is not None and child.is_alive():
                child.terminate()  # its handler ends the command it runs
        for child, reader in workers:
            if child.pid is not None:
                child.join(10)
                if child.is_alive():
                    child.kill()
            reader.close()
    return results


# ---- judgement -------------------------------------------------------------------------------------------------------

def independent_runs(hashes: list) -> float:
    """Number of independent runs with the same error of the mean. r is the part of a run that it shares with another one, on average over
    pairs: R / (1 + (R - 1) r)."""
    runs, rows = len(hashes), sum(map(len, hashes))
    if runs < 2:
        return float(runs)
    within = sum(float((np.unique(h, return_counts=True)[1].astype(float) ** 2).sum()) for h in hashes)
    together = float((np.unique(np.concatenate(hashes), return_counts=True)[1].astype(float) ** 2).sum())
    shared = min(1.0, (together - within) / (runs * (runs - 1)) / (rows / runs))
    return runs / (1 + (runs - 1) * shared)


def different_runs(hashes: list) -> float:
    """Number of independent runs when only runs that are equal as a whole can be recognized."""
    copies = np.array(list(Counter(np.sort(h).tobytes() for h in hashes).values()), float)
    return float(copies.sum() ** 2 / (copies ** 2).sum())


def summary(values, independent: float) -> dict:
    """Mean, spread and standard error of the local z of a series; independent: the number of independent runs per run."""
    z = np.array([v for v in values if v is not None], float)
    if len(z) < 2:
        return {"runs": len(values), "without_result": len(values) - len(z), "mean_z": None, "spread": None, "standard_error": None}
    # equal z, as when each run keeps equally many events and all of them in the signal region: whether std gives 0 or 1e-15 depends on their last digit
    spread = float(z.std(ddof=1)) if np.ptp(z) > SAME_Z * np.abs(z).max() else 0.0
    return {"runs": len(values), "without_result": len(values) - len(z), "mean_z": float(z.mean()), "spread": spread,
            "standard_error": spread / math.sqrt(independent * len(z))}


def shift_tests(values, width: float, independent: float, freedom: float) -> dict:
    """The two tests of the calibrated z, and the share of small p-values."""
    z = np.array([v for v in values if v is not None], float) / width
    count = independent * len(z)
    p = stats.t.sf(z, freedom)
    distance = float(gof_statistic("ks", "uniform", {"low": 0.0, "high": 1.0}, p))
    return {"mean_calibrated_z": float(z.mean()), "p_uniform": kolmogorov_p(distance, max(1, round(count))), "p_mean_above_zero": float(stats.t.sf(z.mean() * math.sqrt(count), freedom)),
            "share_of_p_below_0.05": float((p < 0.05).mean())}


def share_by_chance(score, keep, fold) -> float:
    """Part of the kept events whose place was decided by chance: of the events with the score at the edge of the cut, the kept or the dropped ones, whichever are fewer."""
    drawn = 0
    for k in [None] if fold is None else np.unique(fold):
        rows = slice(None) if k is None else fold == k
        at_edge = score[rows] == score[rows][keep[rows]].min()
        drawn += min(int((at_edge & keep[rows]).sum()), int((at_edge & ~keep[rows]).sum()))
    return drawn / int(keep.sum())


def spread_test(null, reference, share: float) -> float:
    """p-value of "the z of the chain spread more than those of the reference". If the features do not depend on the resonant variable, the two z of a run
    can change places. So the signs of the differences of their squared distances from the mean are drawn anew. This needs no normal z and allows for
    the common events of the two. share: number of independent runs per run."""
    pairs = np.array([(a, b) for a, b in zip(null, reference) if a is not None and b is not None], float)
    more = np.subtract(*((pairs - pairs.mean(axis=0)) ** 2).T)
    rng, found, draws = np.random.default_rng(1), 0, 10_000
    seen = math.sqrt(share) * more.sum()
    for _ in range(draws // 100):
        found += int(((2.0 * rng.integers(0, 2, (100, len(more)), dtype=np.int8) - 1) @ more >= seen).sum())
    bound = math.exp(-seen ** 2 / (2 * float(more @ more))) if seen > 0 else 1.0  # Hoeffding: random signs give no larger probability; for p-values below 1 / draws
    return min((found + 1) / (draws + 1), bound)


def ratio_power(ratio: float, count: float, level: float) -> float:
    """Power of spread_test for independent normal z: normal approximation for the sum of d = a^2 - b^2, a with the spread "ratio" and b with 1."""
    mean, variance = ratio ** 2 - 1, 2 * ratio ** 4 + 2
    needed = stats.norm.isf(level) * math.sqrt(count * (variance + mean ** 2))  # the drawn signs give a sum with this spread
    return float(stats.norm.sf((needed - count * mean) / math.sqrt(count * variance)))


def smallest_ratio(count: float, level: float, power: float) -> float | None:
    """Ratio of the spreads that spread_test finds with at least this power; None when the runs are too few for any ratio."""
    if ratio_power(RATIO_LIMIT, count, level) < power:
        return None
    low, high = 1.0, RATIO_LIMIT
    for _ in range(40):
        middle = (low + high) / 2
        low, high = (low, middle) if ratio_power(middle, count, level) >= power else (middle, high)
    return high


def power_of(shift: float, count: float, level: float, freedom: float) -> float:
    """Power of the test of the mean alone, a lower limit for both tests together."""
    return float(stats.nct.sf(stats.t.isf(level, freedom), freedom, shift * math.sqrt(count)))


def judge(z: dict, effective: float, cfg: dict, one_cut: bool = False, by_chance: float = 0.0) -> dict:
    """The verdict from the local z of the three series (None: no result). effective: number of independent runs; one_cut: the scores of all folds
    were cut together, or there is one fold only; by_chance: part of the kept events that was drawn from equal scores."""
    runs = len(z["null"])
    share = effective / runs
    level = cfg["error_rate"] / TESTS
    series = {name: summary(z[name], share) for name in ("control", "reference", "null")}
    report = {"verdict": "inconclusive", "reason": None, "detail": None, "series": series, "independent_runs": effective, "tests": None, "power": None}

    def end(verdict, reason, detail):
        return {**report, "verdict": verdict, "reason": reason, "detail": detail}
    if effective < MIN_RUNS:
        return end("inconclusive", "too-few-runs", f"{effective:.3g} independent runs; at least {MIN_RUNS} are needed, and about {runs_needed(cfg)} for the declared power. Use a larger background "
                   "sample, a smaller events_per_run, or a generator that makes new events for each seed")
    if short := [f"{name} ({s['without_result']} of {s['runs']})" for name, s in series.items() if s["without_result"] > MAX_FAILED * s["runs"]]:
        return end("inconclusive", "fits-failed", f"runs without a model or a fit: {', '.join(short)}. Keep more events, use fewer bins, another background function or a classifier that can split")
    control, reference = series["control"], series["reference"]
    width, freedom = reference["spread"], effective * (1 - reference["without_result"] / runs) - 1
    if not control["spread"]:
        return end("inconclusive", "fits-failed", "the local z of the control does not vary between the runs")
    count = effective * (1 - series["null"]["without_result"] / runs)
    noticed = float(stats.t.isf(level, freedom)) * width / math.sqrt(count)
    limit = min(cfg["max_control_mean"], noticed)
    report["limits"] = {"control_mean": limit, "reference_mean_low": -cfg["max_offset"], "standard_errors": STANDARD_ERRORS, "each_test_of_the_chain": level}
    if abs(control["mean_z"]) > max(limit, STANDARD_ERRORS * control["standard_error"]):
        return end("inconclusive", "background-model", f"with random scores the fit alone gives a mean local z of {control['mean_z']:+.2f} +- {control['standard_error']:.2f}: the background "
                   "function does not describe the spectrum. Nothing is said about the selection. Change background_function or range")
    if reference["mean_z"] > STANDARD_ERRORS * reference["standard_error"]:
        return end("failed", "no-k-folding", f"with features that know nothing of the resonant variable the chain gives a mean local z of {reference['mean_z']:+.2f} +- "
                   f"{reference['standard_error']:.2f}: events were scored by a model that was trained on them, or the score uses the resonant variable or the region itself")
    if not width:  # after the test above: the same bump in every run is the clearest sign of a score that knows the resonant variable
        return end("inconclusive", "fits-failed", "the local z of the reference does not vary between the runs, so it gives no width")
    null, offset = series["null"], min(0.0, reference["mean_z"] / width) if one_cut else 0.0  # an offset between folds hides a part of a bump
    tests = shift_tests(z["null"], width, share, freedom)
    power = {"sculpting": cfg["sculpting"], "offset": offset, "power": power_of(cfg["sculpting"] + offset, count, level, freedom), "min_power": cfg["min_power"],
             "smallest_shift_found": smallest_shift(count, level, freedom, cfg["min_power"]) - offset,
             "spread_ratio": cfg["spread_ratio"], "smallest_spread_ratio_found": smallest_ratio(count, level, cfg["min_power"])}
    tests.update(spread_ratio=null["spread"] / width, p_spread_above_reference=spread_test(z["null"], z["reference"], share))
    wider = tests["p_spread_above_reference"] < level
    report.update(tests={"width": width, **tests}, power=power)
    rejected, upward = min(tests["p_uniform"], tests["p_mean_above_zero"]) < level, tests["mean_calibrated_z"] > 0
    sculpted = f"mean calibrated z {tests['mean_calibrated_z']:+.2f}, {tests['share_of_p_below_0.05']:.0%} of the p-values below 0.05"
    below, low = STANDARD_ERRORS * reference["standard_error"], null["mean_z"] < -STANDARD_ERRORS * null["standard_error"]
    known = f"mean local z {reference['mean_z']:+.2f} +- {reference['standard_error']:.2f} with features that know nothing of the resonant variable"
    if one_cut and not (rejected and upward):
        if rejected or low or reference["mean_z"] - below <= -cfg["max_offset"]:
            seen = (f"The local z also spreads {tests['spread_ratio']:.2f} times as much as with those features (p = {tests['p_spread_above_reference']:.1g}): bumps in some runs and holes in others, "
                    "which the column fold will not remove. On the mean, no bump was seen" if wider else "No bump was seen")
            return end("inconclusive", "fold-offset", f"one cut was made on the scores of all folds together, and an offset between folds makes a hole that is not told from one of the selection: "
                       f"{known}, {null['mean_z']:+.2f} +- {null['standard_error']:.2f} for the chain. Keep the same fraction in each fold: write the column fold, with the model that scored the row. {seen}; one with a "
                       f"calibrated z of {power['smallest_shift_found']:.2f} is found here with a power of {cfg['min_power']:g}")
    elif not one_cut and reference["mean_z"] < -max(cfg["max_offset"], below):
        return end("inconclusive", "fold-offset", f"{known}: the scores of the folds are offset against each other, although a fold was given. Check that the column fold names the model that scored the row")
    if wider and null["mean_z"] ** 2 <= null["spread"] ** 2 - width ** 2:  # the added scatter is larger than the shift
        return end("failed", "random-sign-sculpting", f"without signal the selection makes bumps in some runs and holes in others: the local z spreads {tests['spread_ratio']:.2f} times as much as with features "
                   f"that know nothing of the resonant variable (p = {tests['p_spread_above_reference']:.1g}), with a mean of {null['mean_z']:+.2f} +- {null['standard_error']:.2f}. A local significance of this search is too large")
    if rejected:
        return end("failed", "sculpting", f"without signal the selection makes {'a bump' if upward else 'a hole or a distorted spectrum'}: {sculpted}")
    if wider:
        return end("failed", "sculpting", f"without signal the selection makes {'bumps' if upward else 'holes'} of very different size: {sculpted}, spread {tests['spread_ratio']:.2f} times that of the reference")
    if by_chance > 0.5:
        return end("inconclusive", "random-cut", f"{by_chance:.0%} of the kept events were drawn at random from equal scores, so the runs say little about the classifier. It may have learned nothing; "
                   "use scores with more different values, or another selected_fraction")
    if power["power"] >= cfg["min_power"] and ratio_power(cfg["spread_ratio"], count, level) < cfg["min_power"]:
        return end("inconclusive", "too-little-power", f"no bump was found, but bumps and holes of random sign that make the spread of z {cfg['spread_ratio']:g} times as large would be found with a power "
                   f"of {ratio_power(cfg['spread_ratio'], count, level):.2f} only; about {runs_needed(cfg, offset)} runs are needed")
    if power["power"] < cfg["min_power"]:
        return end("inconclusive", "too-little-power", f"no bump was found, but a shift of the mean calibrated z by {cfg['sculpting']:g} would be found with a power of {power['power']:.2f} only; "
                   f"about {runs_needed(cfg, offset)} runs are needed")
    hole = f". The mean local z is below zero, {null['mean_z']:+.2f} +- {null['standard_error']:.2f}: a hole, for which no power is declared; it can hide a part of a signal" if low else ""
    return end("passed", "no-bump-found", f"no bump was found; a shift of the mean calibrated z upward from {power['smallest_shift_found']:.2f} on, or a spread of z from "
               f"{power['smallest_spread_ratio_found']:.2f} times that of the reference on, is found with a power of {cfg['min_power']:g}{hole}")


def runs_needed(cfg: dict, offset: float = 0.0) -> int:
    low, high = 1, 2
    level = cfg["error_rate"] / TESTS
    enough = lambda n: power_of(cfg["sculpting"] + offset, n, level, n - 1) >= cfg["min_power"] and ratio_power(cfg["spread_ratio"], n, level) >= cfg["min_power"]  # noqa: E731
    while not enough(high) and high < 10 ** 7:
        low, high = high, 2 * high
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (low, middle) if enough(middle) else (middle, high)
    return max(high, MIN_RUNS)


def smallest_shift(count: float, level: float, freedom: float, power: float) -> float:
    low, high = 0.0, 1.0
    while power_of(high, count, level, freedom) < power:
        high *= 2
    for _ in range(40):
        middle = (low + high) / 2
        low, high = (low, middle) if power_of(middle, count, level, freedom) >= power else (middle, high)
    return high


def injection_report(cfg: dict, rows: list, width: float, share: float) -> dict:
    """Median significance before and after the cut per injected fraction; the null runs are the fraction 0."""
    part, points = cfg["injection"], []
    for fraction in (0.0, *part["fractions"]):
        names = ("no cut", "null") if fraction == 0 else ("injection, no cut", "injection")
        before, after = ([r for r in rows if r["series"] == name and r["amount"] == fraction and r["run"] < part["runs"]] for name in names)
        point = {"fraction": fraction, "runs": len(after), "without_result": sum(r["z"] is None for r in before + after),
                 "mean_injected": float(np.mean([r["injected"] for r in after]))}
        for name, series, scale in (("z_before", before, 1.0), ("z_after", after, width)):
            z = np.array([r["z"] for r in series if r["z"] is not None]) / scale
            if len(z):
                low, middle, high = np.quantile(z, [0.16, 0.5, 0.84]).tolist()
                point[name] = {"median": middle, "from": low, "to": high}
            else:
                point[name] = None
        kept, injected = sum(r["injected_kept"] or 0 for r in after), sum(r["injected"] for r in after)
        alone = [r["z_background"] for r in after if r.get("z_background") is not None]
        point["background_alone"] = summary([z / width for z in alone], share) if len(alone) > 1 else None
        point["signal_kept"] = kept / injected if injected else None
        points.append(point)
    useful = None
    for point in reversed(points[1:]):
        good = point["z_before"] and point["z_after"] and point["without_result"] <= MAX_FAILED * 2 * point["runs"]
        if not good or point["z_after"]["median"] < part["target_z"] or point["z_after"]["median"] <= point["z_before"]["median"]:
            break
        useful = point["fraction"]
    return {"definition": "injected signal events in the range / background events in the signal region", "target_z": part["target_z"], "points": points,
            "smallest_useful_fraction": useful, "meaning": "smallest fraction of the list from which on the median local z after the cut, divided by the width, reaches target_z and is above "
            "the one before the cut" + ("; none does" if useful is None else "")}


def stress_report(cfg: dict, rows: list, width: float, share: float, freedom: float) -> dict:
    points, reference = [], [r["z"] for r in rows if r["series"] == "reference"]
    for amount in cfg["correlation_stress"]["amounts"]:
        z = [r["z"] for r in rows if r["series"] == "correlation stress" and r["amount"] == amount]
        point = {"amount": amount, "runs": len(z), "without_result": z.count(None)}
        if len(z) - z.count(None) >= 2:
            tests = {**shift_tests(z, width, share, freedom), "p_spread_above_reference": spread_test(z, reference[:len(z)], share)}
            point.update(tests, found=min(tests["p_uniform"], tests["p_mean_above_zero"], tests["p_spread_above_reference"]) < cfg["error_rate"] / TESTS)
        points.append(point)
    return {"feature": cfg["correlation_stress"]["feature"], "definition": "feature + amount * sd(feature) * (resonant variable - mean) / sd", "points": points,
            "meaning": "false bump that this dependence on the resonant variable would make; no part of the verdict"}


# ---- the test --------------------------------------------------------------------------------------------------------

def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def prepare(args, cfg: dict, folder: Path) -> tuple[int, dict]:
    """Stores the samples for the workers; the number of runs and what was read."""
    facts = {}
    if cfg["generator"] is None:
        sample = read_events(args.background, cfg, "--background", args.tree, cfg["event_column"])
        refuse_copies(sample, cfg, "--background")
        subsets, left = cut_into_runs(sample, cfg)
        facts["background"] = {"rows_in_range": len(sample["mass"]), "rows_outside_range": sample["outside"], "events_not_used": left}
        for name in ("x", "mass", "event"):
            np.save(folder / f"{name}.npy", sample[name])
        np.save(folder / "rows.npy", np.concatenate(subsets))
        np.save(folder / "bounds.npy", np.cumsum([0, *map(len, subsets)]))
        runs = len(subsets)
    else:
        runs = cfg["runs"]
    if cfg["injection"]:
        signal = read_events(args.signal, cfg, "--signal", args.tree)
        refuse_copies(signal, {**cfg, "event_column": None}, "--signal")
        if not len(signal["mass"]):
            raise InputError("--signal has no events in the range")
        facts["signal"] = {"rows_in_range": len(signal["mass"]), "rows_outside_range": signal["outside"],
                           "share_in_signal_region": float(region_of(cfg, signal["mass"]).mean())}
        np.save(folder / "signal_x.npy", signal["x"])
        np.save(folder / "signal_mass.npy", signal["mass"])
    return runs, facts


def carry_out(args, cfg: dict, folder: Path) -> tuple[str, dict, list]:
    runs, facts = prepare(args, cfg, folder)
    if runs < MIN_RUNS:
        return "incomplete", {"verdict": "inconclusive", "reason": "too-few-runs", "detail": f"{runs} runs; at least {MIN_RUNS} are needed, and about {runs_needed(cfg)} for the declared "
                              "power. Use a larger background sample, a smaller events_per_run, or a generator", "samples": facts}, []
    done = do_all(cfg, str(folder), [("null", i) for i in range(runs)], args.jobs)
    results = [done["null", i] for i in range(runs)]
    rows = [r for result in results for r in result["rows"]]
    effective = float(runs)
    if cfg["generator"] is not None:
        facts["background"] = {"rows_in_range": sum(r["rows"][0]["events"] for r in results), "rows_outside_range": sum(r["outside"] for r in results)}
        effective = (independent_runs if cfg["identical_rows"] == "refuse" else different_runs)([r["hashes"] for r in results])
    folds = {r["folds"] for r in results if "folds" in r}
    by_chance = float(np.mean([r.get("by_chance", 0.0) for r in results]))
    report = judge({name: [r["z"] for r in rows if r["series"] == name] for name in ("control", "reference", "null")}, effective, cfg, bool(folds & {None, 1}), by_chance)
    notes = []
    if report["reason"] == "fits-failed":
        problems = Counter(r["problem"] for r in rows if r["problem"])
        report["detail"] += "".join(f"; {count} times: {text}" for text, count in problems.most_common(3))
    if by_chance > 0.1:
        notes.append(f"{by_chance:.0%} of the events that the cut kept in the null runs were drawn at random from equal scores")
    if None in folds:
        notes.append("the classifier gives no fold per event: one cut was made on the scores of all folds together, which an offset between folds distorts")
    if 1 in folds:
        notes.append("the classifier names only one fold: one cut was made on all scores")
    if effective < 0.999 * runs:
        notes.append(f"the runs share events and are correlated: {runs} runs count as {effective:.3g} independent ones")
    if copies := sum(r["copies"] for r in results):
        notes.append(f"{copies} rows are copies of an event of their run. Copies are kept in one fold, but the events of a run are not independent; only the reference series corrects the width for it")
    if cfg["identical_rows"] == "expected":
        notes.append("equal rows were declared as expected: copies of events were not looked for, neither within a run nor between runs; only runs that are equal as a whole count as one")
    if cfg["background_sample"] == "sidebands":
        notes.append("the runs use recorded sideband events; signal_region is a window inside the sideband")
    share, usable = effective / runs, report["verdict"] == "passed" or report["reason"] == "too-little-power"
    for key, name, values, make in (("injection", "injection", "fractions", lambda w: injection_report(cfg, rows, w, share)),
                                    ("correlation_stress", "stress", "amounts", lambda w: stress_report(cfg, rows, w, share, effective - 1))):
        report[key] = None
        if cfg[key] is None:
            notes.append(f"{key} was not asked for" + (": nothing is known about what the search can find" if key == "injection" else ""))
        elif not usable:
            report[key] = {"not_run": f"the null runs ended with {report['reason']}; a significance after this selection would mean nothing"}
        else:
            if cfg[key]["runs"] > runs:
                notes.append(f"{key}: {runs} runs instead of {cfg[key]['runs']}, one per background sample")
            tasks = [(name, i, k) for k in range(len(cfg[key][values])) for i in range(min(runs, cfg[key]["runs"]))]
            done = do_all(cfg, str(folder), tasks, args.jobs)
            rows += [r for task in tasks for r in done[task]["rows"]]
            report[key] = make(report["tests"]["width"])
            for point in report[key]["points"]:
                alone = point.get("background_alone")
                if alone and alone["mean_z"] > STANDARD_ERRORS * alone["standard_error"]:
                    notes.append(f"injected fraction {point['fraction']:g}: the kept background alone, without the injected events, has a mean calibrated z of {alone['mean_z']:+.2f} +- "
                                 f"{alone['standard_error']:.2f}. The signal in the training makes the selection sculpt; z_after counts this as signal")
    report.update(samples=facts, notes=notes, significance="local", global_significance="hep-statistics")
    return {"passed": "ok", "failed": "failed", "inconclusive": "incomplete"}[report["verdict"]], report, rows


def validation_block(report: dict) -> dict:
    """anomaly_validation of the ml-artifact (contracts/schemas/ext_ml_artifact.json)."""
    keys = ("verdict", "reason", "detail", "independent_runs", "series", "tests", "power", "notes")
    injection = report.get("injection")
    return {"background_only": {k: report.get(k) for k in keys}, "signal_injection": injection if injection else {"not_run": "no injection in the configuration"},
            "significance": "local; the global one is a task of hep-statistics"}


def write_results(out_dir: Path, report: str, rows: list) -> None:
    """Both files are complete or absent; report.json comes last."""
    out_dir.mkdir(parents=True, exist_ok=True)
    fresh = []
    try:
        for name in ("runs.csv", "report.json"):
            handle, path = tempfile.mkstemp(dir=out_dir, prefix=f".{name}.")
            fresh.append((Path(path), out_dir / name))
            with os.fdopen(handle, "w", newline="", encoding="utf-8") as text:
                if name == "report.json":
                    text.write(report + "\n")
                else:
                    writer = csv.DictWriter(text, RUN_COLUMNS)
                    writer.writeheader()
                    writer.writerows(rows)
        mask = os.umask(0)
        os.umask(mask)
        for path, destination in fresh:
            path.chmod(0o666 & ~mask)
            path.replace(destination)
    finally:
        for path, _ in fresh:
            path.unlink(missing_ok=True)


def run(args) -> tuple[str, dict, list]:
    if not Path(args.config).is_file():
        raise InputError(f"no such file: {args.config}")
    if args.jobs < 1:
        raise InputError("--jobs must be at least 1")
    if np is None or stats is None:
        raise Stop("missing-dependency", package="numpy, scipy", install=INSTALL)
    cfg = read_config(Path(args.config))
    cfg["folder"] = str(Path(args.config).resolve().parent)
    if (args.status == "observed") != (cfg["background_sample"] == "sidebands"):
        raise InputError('--status observed goes with background_sample "sidebands", and only with it')
    if (cfg["generator"] is None) != (args.background is not None):
        raise InputError("give --background, or a generator in the configuration, not both")
    if cfg["injection"] and args.signal is None:
        raise InputError("injection needs --signal")
    used = {"config": args.config, "background": args.background, "signal": args.signal if cfg["injection"] else None}
    for path in (p for p in (args.background, args.signal) if p is not None):
        if not Path(path).is_file():
            raise InputError(f"no such file: {path}")
    out_dir = Path(args.out_dir)
    if out_dir.exists() and not out_dir.is_dir():
        raise InputError(f"--out-dir is no folder: {out_dir}")
    if {(out_dir / name).resolve() for name in ("runs.csv", "report.json")} & {Path(p).resolve() for p in used.values() if p}:
        raise InputError("--out-dir: the results would overwrite an input")
    with tempfile.TemporaryDirectory(prefix="weak-supervision-") as folder:
        status, report, rows = carry_out(args, cfg, Path(folder))
    named = {*cfg["features"], cfg["resonant_variable"], cfg["event_column"]}
    for role in ("background", "signal"):
        unused = [c for c in (table_reader.table_columns(used[role], tree=args.tree) if used[role] else []) if "weight" in c.lower() and c not in named]
        if unused:
            report.setdefault("notes", []).append(f"--{role}, not used: column {', '.join(unused)}; every row counts once")
    choices = {k: v for k, v in cfg.items() if k not in ("folder", "defaults_used", "region_bin")}
    report = {**report, "anomaly_validation": validation_block(report), "configuration": choices, "defaults_used": cfg["defaults_used"],
              "inputs": [{"role": role, "file": Path(p).name, "sha256": "sha256:" + file_hash(Path(p))} for role, p in used.items() if p]}
    if args.signal and not cfg["injection"]:
        report.setdefault("notes", []).append("--signal was not used: the configuration has no injection")
    return status, report, rows


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--background", metavar="FILE", help="background events: simulation or a declared sideband (not with a generator)")
    parser.add_argument("--signal", metavar="FILE", help="signal events to inject")
    parser.add_argument("--config", required=True, metavar="FILE", help="JSON: resonant variable, regions, selection, background function")
    parser.add_argument("--out-dir", required=True, help="folder for runs.csv and report.json")
    parser.add_argument("--jobs", type=int, default=1, metavar="N", help="processes at the same time (default 1); the result does not depend on it")
    parser.add_argument("--tree", help="tree of the ROOT files")
    add_status_argument(parser)
    args = parser.parse_args(argv)
    rows = None
    try:
        with programs.ended_by_signals():
            status, report, rows = run(args)
    except programs.Interrupted as exc:
        status, report = "incomplete", {"reason": "interrupted", "detail": f"stopped by {exc}; nothing was written"}
    except InputError as exc:
        status, report = "rejected", {"error": str(exc)}
    except Stop as stop:
        status, report = stop.status, stop.fields
    except OSError as exc:
        status, report = "rejected", {"error": f"cannot read or write a file: {exc}"}
    text = json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False)
    if rows is not None:
        try:
            write_results(Path(args.out_dir), text, rows)
        except OSError as exc:
            status, text = "rejected", json.dumps({"status": "rejected", "status_label": args.status, "error": f"--out-dir: {exc}"}, indent=1)
    print(text)
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())

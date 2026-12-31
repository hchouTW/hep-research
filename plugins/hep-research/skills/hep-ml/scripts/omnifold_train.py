#!/usr/bin/env python3
"""Train the reweighting steps of OmniFold and write per-event weights.

Purpose: unbinned unfolding by iterative reweighting (arXiv:1911.09107, with the steps for unmatched events and background of
arXiv:2105.04448; that paper first turns
data minus background into positive weights, this tool trains with the negative ones). This tool is the training side. The choice of the
number of iterations, coverage and the final result belong to
hep-statistics; the tool gives every iteration and prefers none.
Method: <plugin root>/skills/hep-ml/references/omnifold-training.md

One iteration, for simulated events with the weight w and the push weight nu (1 at the start):
  step 1    classifier at detector level, measured events against simulation with w nu; its ratio gives omega = nu * ratio
  step 1b   events without detector level ("inefficiency"): learned = the mean of omega at the same particle-level features
  step 2    classifier at particle level, w omega against w; its ratio is the new nu, a function of the particle-level features
  step 2b   events without particle level ("fakes"): learned = the mean of nu at the same detector-level features
The training of steps 1b, 2 and 2b goes on from the function of the iteration before. So what a short training did not learn is learned in
later iterations; a training that starts anew stops at the same wrong ratio every time, and with 2 folds its error doubles per iteration.
A ratio is exp(classifier margin) times the ratio of the class sums, so that a probability near 1 gives no division by zero. With
"renormalize" every ratio is scaled so that the reweighted sum equals the target sum. Every event is scored by a model of the other folds.

--config: a JSON object. Required:
  particle_features, detector_features   column names; --measured has the detector_features
  iterations        number of iterations, 1 to 100
  fakes             simulated events that pass the detector-level selection only: "none", "learned" or "prior"
  inefficiency      simulated events that pass the particle-level selection only: "none", "learned" or "prior"
                    none: there are none. The tool then refuses events that fail one selection column, a feature that is nan, and events with only
                    usual default values at one level (-999, 9999, -1 below a positive feature). It cannot see lost events that are not in the
                    table or are marked in another way at particle level. learned: step 2b or 1b. prior: they keep the weight of the simulation (fakes)
                    or of the iteration before (inefficiency)
  background        "none", or {"treatment": "add-to-simulation" | "subtract-from-data", "file": , "id": , "group": , "weight": }:
                    simulated background at detector level, normalized to the measured sample. It is added to the simulation in step 1
                    with a fixed weight, or to the measured events with a negative weight
  negative_weights  "none" (checked, in every table) or "signed" (training and results keep the sign)
  simulation        {"id": , "group": , "weight": , "particle_selection": , "detector_selection": }
  measured          {"id": , "group": , "weight": , "kind": "data" | "simulation", "region": "control" | "sideband" | "unblinded"}
                    region is required for data and is your declaration; never give a blinded signal region
                    id: column with unique ids. group: a column or a list, the unit that carries the correlation (event, run); or instead
                    "fold_manifest", a manifest of make_grouped_splits.py --folds K. Selections: columns of 0 and 1; without one all pass
Optional, with defaults: folds 5 (1: no cross-fitting), fold_salt "omnifold", members 5 (trainings with other seeds), combine "mean" or
  "median", seed 0, backend "xgboost" or "torch", training {} (below), step_two "full" or "incremental", stopping "converged" or "early" (below),
  renormalize true,
  closure true (an extra run: one half of the simulation unfolds the other), bootstrap {"replicas": 0, "sources": ["measured",
  "simulation"], "members": 1}, histograms {name: {"column": particle-level column, "edges": [...]}}, limits {"effective_events": 100,
  "effective_fraction": 0.01, "largest_share": 0.05, "unsupported_share": 0.01, "unmatched_share": 0.05,
  "support_resolution": 0.15, "refolding": 0.9, "refolding_distance": 3, "refolding_rise": 0.5, "repeated_share": 0.01, "last_change": 0.02,
  "detector_error_rate": 0.05, "detector_resolution": 0.2}, missing_quantity_values [] (values that mark a missing
  quantity in a selected event, or that are real although they repeat, such as exact zeros)
  training, xgboost: rounds 50 (trees of step 1), rounds_of_averages 100 (of steps 1b, 2, 2b), max_depth 3, learning_rate 0.1, min_child_weight 30
                     (in effective events: it grows with the spread of the weights), subsample 0.8, reg_lambda 1. Studied with 1 to 5 features
                     and 2,000 to 50,000 events
  training, torch:   hidden_dim 64, epochs 30, learning_rate 0.002, batch_size 1024, weight_decay 0.0001, patience 5,
                     validation_fraction 0.2. A network that does not lower the loss of the validation part is not used
--prior-weights A B: columns of --simulation with a positive factor per event, a function of the particle-level features. Each one is an
  alternative starting distribution and gives a full run beside the nominal one. The particle-level sum is kept, so only the shape counts.

Verdict "ok" speaks of the means of the particle-level features and of the yield, not of widths, tails and correlations ("ok_covers" in the output): study
  those separately with a known target.
The verdict and its tests hold for the last iteration only. "enough_events" per iteration in "checks" counts the events behind the weights and is no verdict:
  to judge an earlier iteration, run with "iterations" ending there. Too few events in any iteration make the run inconclusive.
"inconclusive" does not mean wrong, and good results get it often: 59% of them in a blind search, 53% with 4 or more iterations, above the conditions set
  before (35% and 20%). Half of those toys had fewer simulated than measured events and no replicas. In one of ten fixed cases 13 of 20 were ok, 70% asked.
Verdict "inconclusive" (the reasons say which one): too few effective groups, or one group with too large a share, in the measured sample less
  background and fakes, in the simulation with both levels, or in the unfolded weights; fewer effective groups in the simulation with both levels than in the measured
  sample less background and fakes (weights of the tables), without replicas that have the source "simulation" (with them it is a warning: only they contain this error. The scatter of n replicas is
  itself uncertain by about 1/sqrt(2(n-1)): 71% with 2, 16% with 20); more than unsupported_share of the measured weight where the
  simulation has almost no event, or more than unmatched_share of the simulation where almost nothing was measured (one feature, two, or all
  together; "support" in the output gives the smallest share that is found); a reweighted simulation that comes no closer to the measured
  sample at detector level, stays more than refolding_distance errors away after the last iteration, or moves away again by more than
  refolding_rise errors after an earlier iteration, counted from one error at least ("refolding" in the output: the largest difference of the cumulative distributions
  per iteration, and the iteration where it is smallest, which is no recommendation); a reweighted simulation that after the last iteration does not
  have the mean, width and shares of 10 bins of every detector-level feature, or the covariance and shares of 4 x 4 cells of every pair, of the
  measured sample less background ("detector_tests": no classifier is involved; detector_error_rate is the rate of false alarms over all
  tests together for two independent samples), or samples so small that a shift of the mean by detector_resolution widths would not be found; more than repeated_share of the weight on one
  repeated value in every feature of a level, not listed in missing_quantity_values (events without that level that are not declared?);
  not-converged: the last iteration still changed the yield, or the mean or width of a particle-level feature, by more than last_change (relative,
  or in units of that width; at least half a statistical error; "convergence" in the output has the change per iteration). Use more iterations, or
  declare stopping "early" if you stop on purpose: this is then a warning, and the bias toward the simulation is yours to estimate. The same holds for each --prior-weights.
Output in --out-dir (a new folder, written at the end in one step; an interrupted run leaves nothing):
  weights.npz       one row per simulated event, in the order of the table: id, in_particle_selection, simulation_weight and weight
                    [events, iterations], the weight that describes the unfolded particle level (0 outside its selection); if there are
                    any, member_weight, replica_weight and prior_variation_weight [events, member or replica or prior, iterations]
  histograms.json   per iteration: contents, spread of the members, covariance over the replicas of all bins together, shift per prior
  run_summary.json  all settings, checks per iteration and the block reweighting_validation, which write_ml_artifact.py copies: with verdict,
                    reasons and warnings
Tables: CSV, .npz, Parquet, ROOT. stdout: one JSON object with "status" and "status_label" (--status).
Exit codes: 0 ok; 2 bad input, also a missing declaration; 3 incomplete: verdict inconclusive (files are written, the reasons name the
iterations), no ratio could be trained or the run was interrupted (nothing is written), or a package is missing.
Run: python3 <plugin root>/skills/hep-ml/scripts/omnifold_train.py --simulation sim.npz --measured data.npz --config omnifold.json \\
       --out-dir unfolded [--prior-weights other_generator] [--threads 4]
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
import contextlib
import copy
import hashlib
import json
import math
import os
import shutil
import signal
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core.status import add_status_argument, exit_code  # noqa: E402
import fold_rules  # noqa: E402
import table_reader  # noqa: E402

INSTALL = {"xgboost": "pip install 'xgboost>=3.4,<4'", "torch": "pip install torch", "numpy": "pip install 'numpy>=2.4,<3' 'scipy>=1.17,<2'"}
REQUIRED = ("particle_features", "detector_features", "iterations", "fakes", "inefficiency", "background", "negative_weights",
            "simulation", "measured")
DECLARATIONS = {
    "fakes": "simulated events that pass the detector-level selection only: \"none\", \"learned\" or \"prior\"",
    "inefficiency": "simulated events that pass the particle-level selection only: \"none\", \"learned\" or \"prior\"",
    "background": "\"none\", or an object with treatment (add-to-simulation or subtract-from-data), file, id, group and weight",
    "negative_weights": "\"none\" or \"signed\""}
UNMATCHED = ("none", "learned", "prior")
BACKGROUNDS = ("add-to-simulation", "subtract-from-data")
REGIONS = ("control", "sideband", "unblinded")
SOURCES = ("measured", "simulation")
TRAINING = {"xgboost": {"rounds": 50, "rounds_of_averages": 100, "max_depth": 3, "learning_rate": 0.1, "min_child_weight": 30, "subsample": 0.8,
                        "reg_lambda": 1},
            "torch": {"hidden_dim": 64, "epochs": 30, "learning_rate": 0.002, "batch_size": 1024, "weight_decay": 1e-4, "patience": 5,
                      "validation_fraction": 0.2}}
WHOLE = ("rounds", "rounds_of_averages", "max_depth", "hidden_dim", "epochs", "batch_size", "patience")
# [Proposal] all of them. Below 100 effective events the relative error of a yield is above 10% from the simulation alone.
LIMITS = {"effective_events": 100, "effective_fraction": 0.01, "largest_share": 0.05, "unsupported_share": 0.01, "unmatched_share": 0.05,
          "support_resolution": 0.15, "refolding": 0.9, "refolding_distance": 3, "refolding_rise": 0.5, "repeated_share": 0.01, "last_change": 0.02,
          "detector_error_rate": 0.05, "detector_resolution": 0.2}
STOPPING = ("converged", "early")
DEFAULTS = {"folds": 5, "fold_salt": "omnifold", "members": 5, "combine": "mean", "seed": 0, "backend": "xgboost", "training": {},
            "step_two": "full", "stopping": "converged", "renormalize": True, "closure": True, "histograms": {}, "limits": LIMITS, "missing_quantity_values": [],
            "bootstrap": {"replicas": 0, "sources": list(SOURCES), "members": 1}}
SUPPORT_NEIGHBOURS, SUPPORT_RATIO = 40, 20  # [Proposal] at equal densities 2 events or fewer in such a ball have a probability below 1e-9
VANISHING = 1 / 1000  # [Proposal] weights below this part of the expected ones count as none, however many events carry them
SUPPORT_EVENTS, SUPPORT_QUERIES, SUPPORT_PAIRS = 100_000, 20_000, 300  # at most: events per sample, tested events, pairs of features
OK_COVERS = "means and yield after the last iteration; study widths, tails and correlations separately"
STREAMS = {"nominal": 1, "replicas": 2, "closure": 3, "poisson-measured": 4, "poisson-simulation": 5, "poisson-background": 6, "support": 7}
STEPS = {"step 1": 1, "step 1b": 2, "step 2": 3, "step 2b": 4}


class InputError(ValueError):
    """Bad input: exit 2."""


class Unfinished(Exception):
    """A missing package, or no ratio could be trained: exit 3, nothing is written."""

    def __init__(self, status: str, **fields) -> None:
        super().__init__(status)
        self.status, self.fields = status, fields


class Interrupted(BaseException):
    """SIGTERM or SIGINT. received: kept, because Python drops an exception that is raised while a __del__ runs."""
    received: list[str] = []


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


def number(value, what: str, low: float, high: float, whole: bool = False):
    good = isinstance(value, int if whole else (int, float)) and not isinstance(value, bool) and low <= value <= high
    if not good:
        raise InputError(f"{what}: need a {'whole ' if whole else ''}number from {low:g} to {high:g}, got {value!r}")
    return value


def chosen(value, what: str, allowed):
    if not isinstance(value, str) or value not in allowed:
        raise InputError(f"{what}: need one of {', '.join(allowed)}, got {value!r}")
    return value


def known_keys(entry, what: str, required=(), optional=()) -> dict:
    if not isinstance(entry, dict):
        raise InputError(f"{what}: need an object, got {entry!r}")
    missing, unknown = [k for k in required if k not in entry], sorted(set(entry) - set(required) - set(optional))
    if missing or unknown:
        raise InputError(f"{what}: missing keys {missing}, unknown keys {unknown}")
    return entry


def column_names(value, what: str) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not value or not all(isinstance(v, str) and v.strip() for v in value) or len(set(value)) < len(value):
        raise InputError(f"{what}: need column names, each once, got {value!r}")
    return value


def check_sample(entry, what: str, required=(), optional=()) -> dict:
    """The columns of one table. Grouped by "group" or by "fold_manifest", never both."""
    known_keys(entry, what, ("id", *required), ("group", "fold_manifest", "weight", "tree", *optional))
    if ("group" in entry) == ("fold_manifest" in entry):
        raise InputError(f"{what}: give either \"group\" (the column or columns of the unit that carries the correlation; the id column if every "
                         "row is an independent event) or \"fold_manifest\" (made by make_grouped_splits.py --folds)")
    entry = dict(entry)
    if "group" in entry:
        entry["group"] = column_names(entry["group"], f"{what}.group")
    for key in {"id", "fold_manifest", "weight", "tree", "particle_selection", "detector_selection", "file"} & set(entry):
        if not isinstance(entry[key], str) or not entry[key].strip():
            raise InputError(f"{what}.{key}: need a non-empty text, got {entry[key]!r}")
    return entry


def check_histograms(entry) -> dict:
    if not isinstance(entry, dict):
        raise InputError("histograms: need an object, name to {\"column\", \"edges\"}")
    for name, histogram in entry.items():
        known_keys(histogram, f"histograms.{name}", ("column", "edges"))
        column_names(histogram["column"] if isinstance(histogram["column"], str) else None, f"histograms.{name}.column")
        edges = histogram["edges"]
        if not isinstance(edges, list) or len(edges) < 2:
            raise InputError(f"histograms.{name}.edges: need at least two numbers")
        for edge in edges:
            number(edge, f"histograms.{name}.edges", -1e300, 1e300)
        if any(b <= a for a, b in zip(edges, edges[1:])):
            raise InputError(f"histograms.{name}.edges: need growing numbers")
    return entry


def check_config(document: dict) -> tuple[dict, list[str]]:
    """The full configuration and the names of the defaults that were taken."""
    for name, meaning in DECLARATIONS.items():
        if name not in document:
            raise InputError(f"the option \"{name}\" is missing in --config. It is a required declaration and has no default: {meaning}")
    known_keys(document, "--config", REQUIRED, DEFAULTS)
    config = {**copy.deepcopy(DEFAULTS), **copy.deepcopy(document)}
    defaults = [k for k in DEFAULTS if k not in document]
    for name in ("particle_features", "detector_features"):
        config[name] = column_names(config[name], name)
    number(config["iterations"], "iterations", 1, 100, whole=True)
    for name in ("fakes", "inefficiency"):
        chosen(config[name], name, UNMATCHED)
    chosen(config["negative_weights"], "negative_weights", ("none", "signed"))
    config["simulation"] = check_sample(config["simulation"], "simulation", (), ("particle_selection", "detector_selection"))
    config["measured"] = check_sample(config["measured"], "measured", ("kind",), ("region",))
    measured = config["measured"]
    chosen(measured["kind"], "measured.kind", ("data", "simulation"))
    if measured["kind"] == "data":
        if "region" not in measured:
            raise InputError(f"measured.region is missing: for data declare the region, one of {', '.join(REGIONS)}. A blinded signal region is "
                             "not unfolded here")
        chosen(measured["region"], "measured.region", REGIONS)
    elif "region" in measured:
        raise InputError("measured.region is for data only")
    if config["background"] != "none":
        config["background"] = check_sample(config["background"], "background", ("treatment", "file"))
        chosen(config["background"]["treatment"], "background.treatment", BACKGROUNDS)
        if config["background"]["treatment"] == "subtract-from-data" and config["negative_weights"] != "signed":
            raise InputError("background.treatment subtract-from-data trains with negative weights: declare negative_weights \"signed\", or use "
                             "add-to-simulation, which needs none")
    number(config["folds"], "folds", 1, 100, whole=True)
    number(config["members"], "members", 1, 1000, whole=True)
    number(config["seed"], "seed", 0, 2 ** 53, whole=True)
    chosen(config["combine"], "combine", ("mean", "median"))
    chosen(config["backend"], "backend", tuple(TRAINING))
    chosen(config["step_two"], "step_two", ("full", "incremental"))
    chosen(config["stopping"], "stopping", STOPPING)
    for name in ("renormalize", "closure"):
        if not isinstance(config[name], bool):
            raise InputError(f"{name}: need true or false, got {config[name]!r}")
    if not isinstance(config["fold_salt"], str) or not config["fold_salt"]:
        raise InputError("fold_salt: need a non-empty text")
    for name, given in (("limits", LIMITS), ("bootstrap", DEFAULTS["bootstrap"]), ("training", TRAINING[config["backend"]])):
        entry = known_keys(config[name], name, (), given)
        if name in document or name == "training":
            defaults += [f"{name}.{k}" for k in given if k not in entry]
        config[name] = {**given, **entry}
    for name, value in config["limits"].items():
        number(value, f"limits.{name}", 1e-12 if name == "detector_error_rate" else 0, 1e300 if name in ("effective_events", "refolding_distance", "refolding_rise") else 1)
    if not isinstance(config["missing_quantity_values"], list):
        raise InputError("missing_quantity_values: need a list of numbers")
    for value in config["missing_quantity_values"]:
        number(value, "missing_quantity_values", -1e300, 1e300)
    bootstrap = config["bootstrap"]
    number(bootstrap["replicas"], "bootstrap.replicas", 0, 10_000, whole=True)
    if bootstrap["replicas"] == 1:
        raise InputError("bootstrap.replicas: one replica gives no covariance; use 0 or at least 2")
    number(bootstrap["members"], "bootstrap.members", 1, 1000, whole=True)
    if any(s not in SOURCES for s in column_names(bootstrap["sources"], "bootstrap.sources")):
        raise InputError(f"bootstrap.sources: need some of {', '.join(SOURCES)}")
    for name, value in config["training"].items():
        low, high = {"validation_fraction": (0.01, 0.9), "subsample": (0.01, 1), "learning_rate": (1e-9, 10)}.get(
            name, (1 if name in WHOLE else 0, 1e9))
        number(value, f"training.{name}", low, high, whole=name in WHOLE)
    config["histograms"] = check_histograms(config["histograms"])
    return config, sorted(defaults)


# ---------------------------------------------------------------- tables

class Sample:
    """One table: ids, group codes, folds, weights, selections and the two feature matrices (float32)."""

    def __init__(self, ids, groups, fold, weight, particle=None, detector=None, X_particle=None, X_detector=None, extra=None) -> None:
        self.ids, self.groups, self.fold, self.weight = ids, groups, fold, weight
        self.particle, self.detector, self.X_particle, self.X_detector = particle, detector, X_particle, X_detector
        self.extra = extra or {}

    def __len__(self) -> int:
        return len(self.weight)


def named_texts(np, path, name: str, values) -> list[str]:
    """The texts of an id or group column, as make_grouped_splits.py writes them (case kept)."""
    from bdt_folds import lost_digits
    from check_split_integrity import canonical_key, is_null_group
    if values.dtype.kind == "f" and (fault := lost_digits(np, values, values.dtype.name)):
        raise InputError(f"{path}: column {name!r} names no events: {fault}. Store it as integers or text")
    stored = values.tolist()
    if any(is_null_group(v) for v in set(stored)):
        raise InputError(f"{path}: column {name!r} has an empty value")
    known = {v: canonical_key(v, case_sensitive=True) for v in set(stored)}
    return [known[v] for v in stored]


def groups_and_folds(np, path, table: dict, entry: dict, config: dict, folder: Path):
    """The group text and the fold of every row: the rule of make_grouped_splits.py --mode hash, or a manifest."""
    K = config["folds"]
    ids = named_texts(np, path, entry["id"], table[entry["id"]])
    if len(set(ids)) < len(ids):
        repeated = next(i for i, count in zip(*np.unique(ids, return_counts=True)) if count > 1)
        raise InputError(f"{path}: the id {str(repeated)!r} occurs more than once in column {entry['id']!r}")
    if "fold_manifest" in entry:
        from bdt_folds import FoldManifest
        from bdt_inputs import InputError as ManifestError
        from check_split_integrity import canonical_key
        if K < 2:
            raise InputError("a fold_manifest needs folds of at least 2")
        try:
            manifest = FoldManifest(folder / entry["fold_manifest"], K)
        except ManifestError as exc:
            raise InputError(str(exc)) from None
        keys = ids if manifest.case_sensitive else [canonical_key(i, False) for i in ids]
        absent = [i for i in keys if i not in manifest.fold_of or i not in manifest.group_of]
        if absent:
            raise InputError(f"{path}: {len(absent)} id(s) are not in {entry['fold_manifest']}, for example {absent[0]!r}. Make the manifest from this "
                             "table (make_grouped_splits.py --id-column ... --folds)")
        return ids, [manifest.group_of[i] for i in keys], np.array([manifest.fold_of[i] for i in keys], dtype=np.int64)
    columns = [named_texts(np, path, name, table[name]) for name in entry["group"]]
    groups = columns[0] if len(columns) == 1 else [json.dumps(list(parts)) for parts in zip(*columns)]
    fold_of = {g: fold_rules.group_fold(g, config["fold_salt"], K) if K > 1 else 0 for g in set(groups)}
    return ids, groups, np.array([fold_of[g] for g in groups], dtype=np.int64)


def selection(np, path, table: dict, name: str | None, rows: int):
    if name is None:
        return np.ones(rows, dtype=bool)
    values = table[name]
    if not np.isin(values, (0, 1)).all():
        raise InputError(f"{path}: the selection column {name!r} must hold 0 and 1 only")
    return values == 1


def feature_matrix(np, path, table: dict, names: list[str], used, level: str):
    """float32, finite in the rows that are used; the other rows are set to 0 and never read."""
    X = np.column_stack([table[n] for n in names]) if len(used) else np.zeros((0, len(names)))
    with np.errstate(over="ignore"):
        single = X.astype(np.float32)
    bad = ~np.isfinite(single) & used[:, None]
    if bad.any():
        row, column = np.argwhere(bad)[0]
        raise InputError(f"{path}: {names[column]!r} is {X[row, column]} in row {row + 1}, which passes the {level}-level selection. Give a missing "
                         "quantity a fixed value and add a column that marks it, or correct the selection column")
    single[~used] = 0
    return single


def read_sample(np, path, entry: dict, config: dict, folder: Path, role: str, priors=()) -> tuple[Sample, list[str]]:
    """A checked sample, and the group texts of its rows."""
    simulated = role == "simulation"
    histogram_columns = [h["column"] for h in config["histograms"].values()] if simulated else []
    features = [*(config["particle_features"] if simulated else []), *config["detector_features"]]
    names = [entry["id"], *entry.get("group", [])]
    selections = [entry[k] for k in ("particle_selection", "detector_selection") if k in entry]
    numeric = [*features, *histogram_columns, *([entry["weight"]] if "weight" in entry else []), *selections, *priors]
    if set(names) & set(features):
        raise InputError(f"{role}: {sorted(set(names) & set(features))} is an id or group column and a feature; a classifier would learn the event number")
    options = {"tree": entry["tree"]} if "tree" in entry else {}
    table = table_reader.read_table(path, list(dict.fromkeys(names)), as_stored=list(dict.fromkeys(names)), **options)
    table.update(table_reader.read_table(path, [n for n in dict.fromkeys(numeric) if n not in table], **options))
    rows = len(table[entry["id"]])
    if not rows:
        raise InputError(f"{path}: no events")
    ids, groups, fold = groups_and_folds(np, path, table, entry, config, folder)
    weight = np.asarray(table[entry["weight"]], dtype=float) if "weight" in entry else np.ones(rows)
    if not np.isfinite(weight).all():
        raise InputError(f"{path}: the weight column {entry['weight']!r} has a value that is not finite")
    if config["negative_weights"] == "none" and (weight < 0).any():
        raise InputError(f"{path}: {int((weight < 0).sum())} event(s) have a negative weight, but negative_weights is \"none\". Declare \"signed\" to train "
                         "with them")
    passed = np.ones(rows, dtype=bool)
    if not simulated:
        return Sample(ids, None, fold, weight, detector=passed,
                      X_detector=feature_matrix(np, path, table, config["detector_features"], passed, "detector")), groups
    particle = selection(np, path, table, entry.get("particle_selection"), rows)
    detector = selection(np, path, table, entry.get("detector_selection"), rows)
    extra = {}
    for name in dict.fromkeys([*histogram_columns, *priors]):
        extra[name] = np.where(particle, table[name], 0.0)
        if not np.isfinite(extra[name]).all():
            raise InputError(f"{path}: column {name!r} is not finite for an event that passes the particle-level selection")
    for name in priors:
        if not (extra[name][particle] >= 0).all() or not (extra[name][particle] > 0).any():
            raise InputError(f"--prior-weights {name}: need factors of at least 0, not all 0")
    return Sample(ids, None, fold, weight, particle, detector, feature_matrix(np, path, table, config["particle_features"], particle, "particle"),
                  feature_matrix(np, path, table, config["detector_features"], detector, "detector"), extra), groups


def check_placeholders(np, simulation: Sample, measured: Sample, config: dict, notes: list[str]) -> list[str]:
    """Refuse simulated events that pass a selection but hold only usual default values (-999, 9999, -1 below a positive feature) at that level.

    Another value that repeats in an otherwise continuous feature can be real, for example many exact zeros: a warning, or above the limit
    repeated_share a reason against the verdict, because the yield is wrong by that share if it is not. At detector
    level a value that the measured sample holds as well is no mark. Rules: sentinel_values of check_training_inputs.py."""
    from check_training_inputs import sentinel_values
    reasons = []
    for level, rows, X, names, seen in (("detector", simulation.detector, simulation.X_detector, config["detector_features"], measured.X_detector),
                                        ("particle", simulation.particle, simulation.X_particle, config["particle_features"], None)):
        marked, repeated, values, frequent = rows.copy(), rows.copy(), [], []
        for j, name in enumerate(names):
            column = X[rows, j].astype(float)
            found = {value: rule for rule, value, _, reason in sentinel_values(np, column, config["missing_quantity_values"], 10, 20.0)
                     if reason is None and (seen is None or not (seen[:, j] == np.float32(value)).any())}
            defaults = {value for value, rule in found.items() if rule == "usual-default"}
            marked &= np.isin(X[:, j], [np.float32(v) for v in defaults])
            repeated &= np.isin(X[:, j], [np.float32(v) for v in found])
            values += [f"{name} = {v:g}" for v in sorted(defaults)]
            frequent += [f"{name} = {v:g}" for v in sorted(found)]
        selection_name, declaration = ("detector_selection", "inefficiency") if level == "detector" else ("particle_selection", "fakes")
        if repeated.any() and not marked.any():
            share = float(np.abs(simulation.weight[repeated]).sum() / np.abs(simulation.weight[rows]).sum())
            above = share > config["limits"]["repeated_share"]
            (reasons if above else notes).append(f"{int(repeated.sum())} simulated event(s), {share:.3g} of the "
                         f"weight, hold one repeated value in every {level}-level feature ({', '.join(frequent)}). If they have no {level} level, the yield is "
                         f"wrong by them: name a column in simulation.{selection_name} and declare {declaration}. If the value is real, list it in "
                         "missing_quantity_values" + (f" (limit repeated_share {config['limits']['repeated_share']:g})" if above else ""))
        if marked.any():
            raise InputError(f"{int(marked.sum())} simulated event(s) count as passing the {level}-level selection, but hold only default values there "
                             f"({', '.join(values)}). If these events have no {level} level, name a column of 0 and 1 in "
                             f"simulation.{selection_name} and declare {declaration}. If the values mark a missing quantity of a "
                             f"selected event, list them in missing_quantity_values")
    return reasons


def check_unmatched(np, simulation: Sample, config: dict, notes: list[str]) -> dict:
    """Compare the declarations with the table; the numbers for the output."""
    particle, detector, weight = simulation.particle, simulation.detector, simulation.weight
    record = {}
    for name, rows, of, column, other in (("fakes", detector & ~particle, detector, "particle_selection", "particle"),
                                          ("inefficiency", particle & ~detector, particle, "detector_selection", "detector")):
        if config[name] == "none" and rows.any():
            raise InputError(f"{name} is declared \"none\", but {int(rows.sum())} simulated event(s) fail the {other}-level selection only. Declare "
                             f"{name} \"learned\" or \"prior\"; an event left out biases the result")
        if config[name] != "none" and column not in config["simulation"]:
            raise InputError(f"{name} is declared {config[name]!r}: name the column that marks these events in simulation.{column}")
        if config[name] != "none" and not rows.any():
            notes.append(f"{name} is declared {config[name]!r}, but the simulation has no such event: were they removed from the table?")
        total = float(weight[of].sum())
        record[name] = {"treatment": config[name], "events": int(rows.sum()), "weight": float(weight[rows].sum()),
                        "weight_fraction": float(weight[rows].sum()) / total if total > 0 else None}
    record["in_neither_selection"] = int((~particle & ~detector).sum())
    if not (particle & detector).any():
        raise InputError("no simulated event passes both selections")
    return record


# ---------------------------------------------------------------- backends

class XgboostTrainer:
    """Boosted trees with the logistic loss on labels between 0 and 1."""

    def __init__(self, settings: dict, threads: int) -> None:
        import xgboost
        self.xgboost, self.settings, self.threads = xgboost, settings, threads
        self.versions = {"xgboost": xgboost.__version__}

    @staticmethod
    def weight_of_an_event(weight, label) -> float:
        """Sum w^2 / sum w over the mean weight, for the class where it is larger; 1 for equal weights. A leaf limit in units of the mean
        weight would let one or two events of large weight fill a leaf, and their noise then grows from iteration to iteration."""
        import numpy as np
        classes = [part[part > 0] for part in (np.abs(weight * label), np.abs(weight * (1 - label)))]
        return max([1.0, *(float((part ** 2).sum() * len(part) / part.sum() ** 2) for part in classes if len(part))])

    def fit(self, X, label, weight, groups, seed: int, start=None, average: bool = False):
        """start: a margin per row from which the trees go on. average: a conditional mean, which has less noise than step 1 and more trees."""
        import numpy as np
        settings, signed = self.settings, (weight < 0).any()
        rounds = settings["rounds_of_averages" if average else "rounds"]
        options = {"max_depth": settings["max_depth"], "eta": settings["learning_rate"],
                   "min_child_weight": settings["min_child_weight"] * self.weight_of_an_event(weight, label),
                   "subsample": settings["subsample"], "lambda": settings["reg_lambda"], "tree_method": "hist", "nthread": self.threads,
                   "seed": seed % 2 ** 31, "verbosity": 0}
        if not signed:
            return self.xgboost.train({**options, "objective": "binary:logistic", "base_score": 0.5},
                                      self.xgboost.DMatrix(X, label=label, weight=weight, base_margin=start, nthread=self.threads), rounds)

        def signed_logistic(margin, _):  # xgboost refuses negative weights, so they enter through the gradient
            p = 1 / (1 + np.exp(-margin))
            return weight * (p - label), weight * p * (1 - p)
        return self.xgboost.train({**options, "base_score": 0.0, "disable_default_eval_metric": 1},
                                  self.xgboost.DMatrix(X, label=label, base_margin=start, nthread=self.threads), rounds, obj=signed_logistic)

    def margin(self, model, X, start=None):
        return model.predict(self.xgboost.DMatrix(X, base_margin=start, nthread=self.threads), output_margin=True).astype(float)

    @staticmethod
    def content(model) -> bytes:
        return bytes(model.save_raw("ubj"))


class TorchTrainer:
    """The network and the training loop of the shared trainer modules; z-scores from the training rows."""

    def __init__(self, settings: dict, threads: int) -> None:
        import torch
        import training_loop
        import training_models
        self.torch, self.loop, self.models, self.settings = torch, training_loop, training_models, settings
        torch.set_num_threads(threads)
        self.versions = {"torch": torch.__version__}

    def fit(self, X, label, weight, groups, seed: int, start=None, average: bool = False):
        """start: a margin per row that is added to the output of the network, so that it learns the difference from there. average is not used."""
        import numpy as np
        settings, loop = self.settings, self.loop
        loop.seed_everything(seed % 2 ** 31)
        mean, spread = X.mean(axis=0, dtype=float), X.std(axis=0, dtype=float)
        spread[~table_reader.varying(X)] = 1.0
        inputs = ((X - mean) / spread).astype(np.float32)
        units = np.unique(groups)
        drawn = np.random.default_rng(seed).permutation(units)[:max(1, round(settings["validation_fraction"] * len(units)))]
        held = np.isin(groups, drawn)
        if held.all():
            raise Unfinished("incomplete", verdict="inconclusive", reason="too-few-groups", detail="a network needs groups for training and for validation")
        network = self.with_start(self.models.build_model({"type": "MLPClassifier", "input_dim": X.shape[1], "hidden_dim": settings["hidden_dim"],
                                                           "num_classes": 1, "dropout": 0.0}))
        inputs = self.columns(inputs, start)
        batches = loop.batch_loader(inputs[~held], label[~held].astype(np.float32), weight[~held], batch_size=settings["batch_size"],
                                    seed=seed % 2 ** 31)
        tensors = [self.torch.as_tensor(a, dtype=self.torch.float32) for a in (inputs[held], label[held], weight[held])]

        def validation(model):
            model.eval()
            with self.torch.inference_mode():
                return loop.classification_loss(model(tensors[0]), *tensors[1:]).item()
        fixed = loop.FitSettings(epochs=settings["epochs"], learning_rate=settings["learning_rate"], weight_decay=settings["weight_decay"],
                                 patience=settings["patience"])
        try:
            loop.fit(network, batches, validation, loop.classification_loss, fixed)
        except loop.FitError as exc:
            raise Unfinished("incomplete", verdict="inconclusive", reason="training-failed", detail=str(exc)) from None
        with self.torch.inference_mode():
            margins = np.column_stack([network(tensors[0]).numpy().reshape(-1), inputs[held, -1]]).astype(float)
        losses = weight[held][:, None] * (np.logaddexp(0, margins) - label[held][:, None] * margins)
        if float(losses[:, 0].sum()) >= float(losses[:, 1].sum()):  # no better on the held-out rows: it learned noise, and the start stays as it is
            network.size.fill_(0.0)
        return network, mean, spread

    def with_start(self, network):
        """The network with one more input, the last one, that is added to its output. size: 1, or 0 to leave only that input."""
        torch = self.torch

        class WithStart(torch.nn.Module):
            def __init__(self) -> None:
                super().__init__()
                self.network = network
                self.register_buffer("size", torch.ones(()))

            def forward(self, rows):
                found = self.network(rows[:, :-1])
                return self.size * found + rows[:, -1].reshape([-1] + [1] * (found.ndim - 1))
        return WithStart()

    @staticmethod
    def columns(inputs, start):
        import numpy as np
        return np.column_stack([inputs, np.zeros(len(inputs)) if start is None else start]).astype(np.float32)

    def margin(self, model, X, start=None):
        network, mean, spread = model
        return self.loop.predict(network, self.columns(((X - mean) / spread).astype("float32"), start), output_kind="raw")[:, 0]

    @staticmethod
    def content(model) -> bytes:
        from models import state_dict_hash
        return (state_dict_hash(model[0].state_dict()) + repr([model[1].tolist(), model[2].tolist()])).encode()


# ---------------------------------------------------------------- the iterations

def log_of(values):
    import numpy as np
    return np.log(np.maximum(values, 1e-300))


class Unfolding:
    """One configuration; run() gives the push weights of all iterations for one set of event weights."""

    def __init__(self, config: dict, trainer) -> None:
        self.config, self.trainer = config, trainer
        self.trainings, self.hash = 0, hashlib.sha256()

    def ratio(self, X, label, fold, groups, targets, first, second, seed: tuple, keep: bool, start=None):
        """The cross-fitted ratio first/second for every target (X, fold, start). label is None if both classes are the same rows;
        first and second are the weights of each training row in the two classes, before balancing. start: log ratios of the training rows from
        which the training goes on, or None; each target has its own."""
        import numpy as np
        K = self.config["folds"]
        found = [np.zeros(len(target[1])) for target in targets]
        for k in range(K):
            train = fold != k if K > 1 else np.ones(len(fold), dtype=bool)
            train &= (first != 0) | (second != 0)
            sums = float(first[train].sum()), float(second[train].sum())
            if min(sums) <= 0:
                raise Unfinished("incomplete", verdict="inconclusive", reason="no-net-weight",
                                 detail=f"{seed[-1]}, iteration {seed[-2] + 1}: the training events outside fold {k} have the weight sums {sums[0]:g} and "
                                        f"{sums[1]:g}; both must be positive. Use fewer folds, more events, or check the normalization of a background")
            rows = np.flatnonzero(train)
            a, b = first[rows] * (0.5 * len(rows) / sums[0]), second[rows] * (0.5 * len(rows) / sums[1])
            total, shift = a + b, math.log(sums[0] / sums[1])
            # both classes are the same rows: one row with a label between 0 and 1
            y = label[rows] if label is not None else np.divide(a, total, out=np.full(len(rows), 0.5), where=total != 0)
            model = self.trainer.fit(X[rows], y, total, groups[rows], self.number(seed, k), None if start is None else start[rows] - shift, label is None)
            self.trainings += 1
            if keep:
                self.hash.update(hashlib.sha256(self.trainer.content(model)).digest())
            for values, (X_target, fold_target, start_target) in zip(found, targets):
                mine = np.flatnonzero(fold_target == k) if K > 1 else np.arange(len(fold_target))
                if len(mine):
                    values[mine] = self.trainer.margin(model, X_target[mine], None if start_target is None else start_target[mine] - shift) + shift
        if not all(np.isfinite(values).all() and (values < 600).all() for values in found):
            raise Unfinished("incomplete", verdict="inconclusive", reason="ratio-not-finite",
                             detail=f"{seed[-1]}, iteration {seed[-2] + 1}: the classifier separates some events completely "
                             "(log ratio of 600 or more). Look for a region with events of one class only; otherwise use fewer rounds, a smaller "
                             "learning_rate or a larger min_child_weight")
        return [np.exp(values) for values in found]

    def number(self, seed: tuple, fold: int) -> int:
        import numpy as np
        *numbers, step = seed
        return int(np.random.SeedSequence([self.config["seed"], *numbers, STEPS[step], fold]).generate_state(1, np.uint64)[0])

    def scale(self, wanted: float, reached: float, record: dict, step: str) -> float:
        """The factor that brings the reweighted sum to the target sum."""
        if not reached > 0:
            raise Unfinished("incomplete", verdict="inconclusive", reason="no-net-weight", detail=f"{step}: the reweighted events have no positive sum")
        record[step] = {"reached_over_wanted": reached / wanted, "applied": self.config["renormalize"]}
        return wanted / reached if self.config["renormalize"] else 1.0

    def average(self, X, weight, factor, fold, groups, seed, record, others, keep, before):
        """The mean of factor at equal X, as a ratio of the same events with and without it; for the rows and for others (X, fold, before).
        before: this mean in the last iteration. The training goes on from there, so what it did not learn then is learned later. Starting anew,
        a training that is too short stops at the same wrong mean in every iteration."""
        reached = float((weight * before).sum())
        level = float((weight * factor).sum()) / reached if reached > 0 else 1.0  # the trees learn a shape, not the ratio of the sums
        targets = [(X_all, fold_all, log_of(b * max(level, 1e-300))) for X_all, fold_all, b in ((X, fold, before), *others)]
        own, *rest = self.ratio(X, None, fold, groups, targets, weight * factor, weight, seed, keep, targets[0][2])
        scale = self.scale(float((weight * factor).sum()), float((weight * own).sum()), record, seed[-1])
        return [values * scale for values in (own, *rest)]

    def run(self, simulation: Sample, measured: Sample, background: Sample | None, weights: tuple, seed: tuple, keep: bool = False):
        """push [iterations, simulated events], and a record per iteration. weights: of simulation, measured and background."""
        import numpy as np
        config = self.config
        w, w_measured, w_background = weights
        particle, detector = simulation.particle, simulation.detector
        both, lost, fake = particle & detector, particle & ~detector, detector & ~particle
        X_p, X_d, fold, groups = simulation.X_particle, simulation.X_detector, simulation.fold, simulation.groups
        push = np.ones(len(simulation))
        subtract = background is not None and config["background"]["treatment"] == "subtract-from-data"
        parts = [(measured, w_measured, 1), *([(background, -w_background if subtract else w_background, int(subtract))] if background is not None else [])]
        X = np.concatenate([X_d[detector], *(s.X_detector for s, _, _ in parts)])
        fold_1 = np.concatenate([fold[detector], *(s.fold for s, _, _ in parts)])
        groups_1 = np.concatenate([groups[detector], *(s.groups for s, _, _ in parts)])
        label = np.concatenate([np.zeros(int(detector.sum())), *(np.full(len(s), float(c)) for s, _, c in parts)])
        fixed = np.concatenate([np.zeros(int(detector.sum())), *(v for _, v, _ in parts)])
        targets = [(X_d[detector], fold[detector], None),
                   *([(background.X_detector, background.fold, None)] if background is not None and not subtract else [])]
        at_detector = np.ones(int(both.sum()))  # the mean push weight at equal detector-level features, for step 2b
        result, records = [], []
        for iteration in range(config["iterations"]):
            record: dict = {}
            step = (*seed, iteration)
            current = fixed.copy()
            current[:int(detector.sum())] = (w * push)[detector]
            first, second = np.where(label == 1, current, 0.0), np.where(label == 0, current, 0.0)
            ratio, *at_background = self.ratio(X, label, fold_1, groups_1, targets, first, second, (*step, "step 1"), keep)
            reached = float((current[:len(ratio)] * ratio).sum()) + sum(float((w_background * r).sum()) for r in at_background)
            scale = self.scale(float(first.sum()), reached, record, "step 1")
            record["step 1"].update(measured_over_simulated=float(first.sum() / second.sum()), largest_ratio=float(ratio.max() * scale))
            omega = np.zeros(len(simulation))
            omega[detector] = push[detector] * ratio * scale
            if lost.any():
                if config["inefficiency"] == "learned":
                    _, omega[lost] = self.average(X_p[both], w[both], omega[both], fold[both], groups[both], (*step, "step 1b"), record,
                                                  [(X_p[lost], fold[lost], push[lost])], keep, push[both])
                else:
                    omega[lost] = push[lost]
            anew = np.ones(int(particle.sum()))
            start, before = (push[particle], anew) if config["step_two"] == "incremental" else (anew, push[particle])
            pulled = np.divide(omega[particle], start, out=np.zeros(len(start)), where=start > 0)
            (change,) = self.average(X_p[particle], w[particle] * start, pulled, fold[particle], groups[particle], (*step, "step 2"), record, [], keep, before)
            push = push.copy()
            push[particle] = start * change
            if fake.any() and config["fakes"] == "learned":
                at_detector, push[fake] = self.average(X_d[both], w[both], push[both], fold[both], groups[both], (*step, "step 2b"), record,
                                                       [(X_d[fake], fold[fake], push[fake])], keep, at_detector)
            result.append(push)
            records.append(record)
        return np.array(result), records


def combined(np, members, how: str):
    return np.mean(members, axis=0) if how == "mean" else np.median(members, axis=0)


# ---------------------------------------------------------------- summaries

class Bins:
    """All histograms as one vector of bins."""

    def __init__(self, np, config: dict, simulation: Sample) -> None:
        self.np, self.layout, self.index, self.values = np, [], [], {}
        rows = self.rows = simulation.particle
        for name, histogram in config["histograms"].items():
            edges = np.array(histogram["edges"], dtype=float)
            values = self.values[name] = simulation.extra[histogram["column"]]
            place = np.searchsorted(edges, values, side="right") - 1
            place[values == edges[-1]] = len(edges) - 2  # the last bin holds its upper edge, as in numpy.histogram
            inside = rows & (place >= 0) & (place < len(edges) - 1)
            start = sum(len(h["edges"]) - 1 for h in self.layout)
            self.layout.append({"name": name, "column": histogram["column"], "edges": histogram["edges"], "first_bin": start})
            self.index.append((np.flatnonzero(inside), start + place[inside]))
        self.count = sum(len(h["edges"]) - 1 for h in self.layout)

    def outside(self, weight) -> dict:
        """Per histogram the share of the yield below the first and above the last edge."""
        found = {}
        for entry in self.layout:
            values, total = self.values[entry["name"]], float(weight[self.rows].sum())
            low, high = self.rows & (values < entry["edges"][0]), self.rows & (values > entry["edges"][-1])
            found[entry["name"]] = {"below": float(weight[low].sum()) / total, "above": float(weight[high].sum()) / total} if total else None
        return found

    def fill(self, weight):
        found = self.np.zeros(self.count)
        for rows, place in self.index:
            found += self.np.bincount(place, weight[rows], self.count)
        return found


def concentration(np, weight, groups) -> tuple[float, float]:
    """Effective number of groups, (sum W)^2 / sum W^2 over the group sums W, and the largest share of one group in sum |W|."""
    sums = np.bincount(groups, weight)
    squares, absolute = float((sums ** 2).sum()), float(np.abs(sums).sum())
    return (float(sums.sum()) ** 2 / squares, float(np.abs(sums).max()) / absolute) if squares > 0 else (0.0, 1.0)


def relative(np, change, base):
    """change / base, None where base is 0."""
    return [float(c / b) if b != 0 else None for c, b in zip(change, base)]


def largest(values) -> float | None:
    sizes = [abs(v) for v in values if v is not None]
    return max(sizes) if sizes else None


def poisson_weights(np, seed: int, stream: str, replica: int, groups):
    """One Poisson(1) number per group. It depends on the seed, the sample and the set of groups, not on the order of the rows."""
    codes, inverse = np.unique(groups, return_inverse=True)
    return np.random.default_rng([seed, STREAMS[stream], replica]).poisson(1.0, len(codes)).astype(float)[inverse]


def closure_samples(np, simulation: Sample, background: Sample | None, texts: dict, salt: str):
    """Pseudo-data from one half of the groups and simulation from the other. Returns the samples and the mask of the first half."""
    def half(names):
        chosen_half = {g: fold_rules.group_fraction(g, f"closure half {salt}") < 0.5 for g in set(names)}
        return np.array([chosen_half[g] for g in names])

    def part(sample, rows):
        def cut(values):
            return None if values is None else values[rows]
        return Sample(None, cut(sample.groups), cut(sample.fold), cut(sample.weight), cut(sample.particle), cut(sample.detector),
                      cut(sample.X_particle), cut(sample.X_detector), {k: v[rows] for k, v in sample.extra.items()})
    first = half(texts["simulation"])
    pseudo = part(simulation, first & simulation.detector)
    rest = None
    if background is not None:
        first_background = half(texts["background"])
        seen = part(background, first_background)
        pseudo = Sample(None, *(np.concatenate([getattr(pseudo, k), getattr(seen, k)]) for k in ("groups", "fold", "weight")),
                        X_detector=np.concatenate([pseudo.X_detector, seen.X_detector]))
        rest = part(background, ~first_background)
    return part(simulation, ~first), pseudo, rest, part(simulation, first)


def closure_run(np, unfolding: Unfolding, config: dict, simulation, background, texts: dict) -> dict:
    """Unfold one half of the simulation with the other half; the truth is the particle level of the first half."""
    halves = closure_samples(np, simulation, background, texts, config["fold_salt"])
    simulated, pseudo, rest, truth = halves
    if not (simulated.particle & simulated.detector).any() or not len(pseudo):
        return {"status": "not-run", "reason": "too few groups for two halves"}
    weights = (simulated.weight, pseudo.weight, None if rest is None else rest.weight)
    push = combined(np, [unfolding.run(simulated, pseudo, rest, weights, (STREAMS["closure"], 0, m))[0] for m in range(config["members"])],
                    config["combine"])
    bins, bins_truth = Bins(np, config, simulated), Bins(np, config, truth)
    target, rows = bins_truth.fill(truth.weight), simulated.particle
    w = simulated.weight
    total = float(truth.weight[truth.particle].sum())
    squares = bins_truth.fill(truth.weight ** 2)
    entries = []
    for number_of_iterations, nu in enumerate(push, 1):
        reached = float((w * nu)[rows].sum())
        mean = reached / float(w[rows].sum())
        difference = bins.fill(w * nu) - target
        error = np.sqrt(squares + bins.fill((w * nu) ** 2))
        entries.append({"iteration": number_of_iterations, "yield_over_truth": reached / total if total > 0 else None,
                        "relative_weight_spread": float(np.sqrt(np.average((nu[rows] / mean - 1) ** 2, weights=np.abs(w[rows])))),
                        "relative_difference": relative(np, difference, target), "statistical_error": relative(np, error, target),
                        "largest_relative_difference": largest(relative(np, difference, target))})
    return {"status": "ran", "what": "one half of the simulated groups as pseudo-data, the other half as simulation; no verdict is given",
            "error_note": "statistical_error holds the event weights of the two halves only; the unfolding makes the true spread larger",
            "iterations": entries}


def histogram_record(np, bins: Bins, w, nominal, members, replicas, priors) -> list[dict]:
    """Per iteration the contents and their uncertainties. replicas and priors: (weights of the simulation, push) pairs."""
    entries = []
    for i, nu in enumerate(nominal):
        contents = bins.fill(w * nu)
        entry = {"iteration": i + 1, "contents": contents.tolist(), "outside_edges": bins.outside(w * nu),
                 "relative_effective_error": relative(np, np.sqrt(bins.fill((w * nu) ** 2)), contents)}
        if len(members) > 1:
            spread = np.std([bins.fill(w * m[i]) for m in members], axis=0, ddof=1)
            entry["member_standard_deviation"] = spread.tolist()
            entry["member_standard_error"] = (spread / math.sqrt(len(members))).tolist()
        if replicas:
            table = np.array([bins.fill(v * p[i]) for v, p in replicas])
            entry["replica_mean"] = table.mean(axis=0).tolist()
            entry["replica_covariance"] = np.atleast_2d(np.cov(table, rowvar=False, ddof=1)).tolist()
        if priors:
            entry["prior_shift"] = {name: (bins.fill(v * p[i]) - contents).tolist() for name, (v, p) in priors.items()}
        entries.append(entry)
    return entries


def too_few(effective: float, share: float, limits: dict) -> list[str]:
    return [*([f"effective_events {effective:.3g} is below {limits['effective_events']:g}"] if effective < limits["effective_events"] else []),
            *([f"largest_share {share:.3g} is above {limits['largest_share']:g}"] if share > limits["largest_share"] else [])]


def judge(np, config: dict, simulation: Sample, w, nominal, records: list) -> tuple[list[dict], list[str]]:
    """Per iteration: are there enough events behind the weights? The reasons name the iteration and the limit."""
    limits, rows, reasons, checks = config["limits"], simulation.particle, [], []
    groups, w = simulation.groups[rows], w[rows]
    before, _ = concentration(np, w, groups)
    for i, nu in enumerate(nominal):
        effective, share = concentration(np, w * nu[rows], groups)
        steps = {name: {"reached_over_wanted": [min(v), max(v)]} for name in records[0][i]
                 for v in [[r[i][name]["reached_over_wanted"] for r in records]]}
        first = [r[i]["step 1"] for r in records]
        entry = {"iteration": i + 1, "yield": float((w * nu[rows]).sum()), "effective_events": effective,
                 "effective_fraction": effective / before if before else None,
                 "largest_share": share, "largest_step_one_ratio": max(f["largest_ratio"] for f in first),
                 "measured_over_simulated": float(np.mean([f["measured_over_simulated"] for f in first])), "steps": steps}
        found = too_few(effective, share, limits)
        if before and effective / before < limits["effective_fraction"]:
            found.append(f"effective_fraction {effective / before:.3g} is below {limits['effective_fraction']:g}")
        entry["enough_events"] = not found  # no verdict: the other checks look at the last iteration only
        checks.append(entry)
        reasons += [f"iteration {i + 1}: {text}" for text in found]
    return checks, reasons


def judge_inputs(np, config: dict, simulation: Sample, measured: Sample, background: Sample | None) -> tuple[dict, list[str]]:
    """Effective events and largest share of the measured sample, less background and fakes, and of the simulated events with both levels."""
    detector, both = simulation.detector, simulation.particle & simulation.detector
    fake = detector & ~simulation.particle
    parts = [(measured.groups, measured.weight), *([(background.groups, -background.weight)] if background is not None else [])]
    net = float(sum(v.sum() for _, v in parts))
    if fake.any():  # learned: their share of the simulation; prior: their own weight
        total = float(simulation.weight[detector].sum())
        parts.append((simulation.groups[fake], -simulation.weight[fake] * (net / total if config["fakes"] == "learned" and total > 0 else 1.0)))
    # a group name in two tables stands for two samples, so each table keeps its own sums
    shift = int(max(g.max() for g, _ in parts)) + 1
    effective, _ = concentration(np, np.concatenate([v for _, v in parts]), np.concatenate([g + i * shift for i, (g, _) in enumerate(parts)]))
    sums, net = np.bincount(measured.groups, measured.weight), float(sum(v.sum() for _, v in parts))
    share = float(np.abs(sums).max()) / net if net > 0 else 1.0
    seen_effective, seen_share = concentration(np, simulation.weight[both], simulation.groups[both])
    found = {"measured": {"effective_events": effective if net > 0 else 0.0, "largest_share": min(share, 1.0), "net_weight": net},
             "simulation_with_both_levels": {"effective_events": seen_effective, "largest_share": seen_share}}
    names = {"measured": "measured sample (less background and fakes)", "simulation_with_both_levels": "simulated events that pass both selections"}
    return found, [f"{names[k]}: {text}" for k, v in found.items() for text in too_few(v["effective_events"], v["largest_share"], config["limits"])]


class SupportTest:
    """Is there simulation where the measured events are, and the reverse? No classifier is involved.

    Both samples are thinned to one size and brought to ranks. An event of one sample lacks the other sample if the ball with its nearest
    events of its own sample holds at most 2 events of the other one and less than 1 / SUPPORT_RATIO of the weight, or any number of them
    with a vanishing weight."""

    def __init__(self, np, names: list[str], simulation: tuple, measured: tuple, background: tuple | None, seed: int) -> None:
        """simulation, measured, background: (features, weight, groups) of the detector-level events."""
        from scipy.stats import rankdata
        self.np, self.names, self.rng = np, names, np.random.default_rng([seed, STREAMS["support"]])
        net = float(measured[1].sum()) - (float(background[1].sum()) if background is not None else 0.0)
        kept = [tuple(v[part[1] != 0] for v in part) for part in (simulation, measured)]
        self.size = min(len(kept[0][1]), len(kept[1][1]), SUPPORT_EVENTS)
        self.parts = [self.thinned(kept[0], self.size, net / float(simulation[1].sum())), self.thinned(kept[1], self.size, 1.0)]
        if background is not None:
            self.parts.append(self.thinned(background, 2 * SUPPORT_EVENTS, 1.0))
        together = np.column_stack([self.spread_ties([X[:, j] for X, _, _ in self.parts]) for j in range(len(names))])
        ranks = np.column_stack([rankdata(column) for column in together.T]) + self.rng.uniform(-0.25, 0.25, together.shape)  # breaks ties
        ends = np.cumsum([0, *(len(X) for X, _, _ in self.parts)])
        self.ranks = [ranks[a:b] for a, b in zip(ends, ends[1:])]
        effective = min(concentration(np, np.abs(w), np.arange(len(w)))[0] for _, w, _ in self.parts[:2])
        self.neighbours = math.ceil(SUPPORT_NEIGHBOURS * self.size / effective)
        self.widen_for_groups()
        d = len(names)
        pairs = [(i, j) for i in range(d) for j in range(i)][::-1]
        self.untested_pairs = max(0, len(pairs) - SUPPORT_PAIRS)
        self.subsets = [*((i,) for i in range(d)), *pairs[:SUPPORT_PAIRS], *([tuple(range(d))] if d > 2 else [])]

    def thinned(self, part: tuple, size: int, scale: float) -> tuple:
        """At most size random events; the weights are scaled to the full sum of |w|."""
        X, weight, groups = part
        if len(weight) > size:
            rows = self.rng.choice(len(weight), size, replace=False)
            scale *= float(self.np.abs(weight).sum() / self.np.abs(weight[rows]).sum())
            X, weight, groups = X[rows], weight[rows], groups[rows]
        return X, weight * scale, groups

    def spread_ties(self, columns):
        """The samples of one feature, one after the other. A value that repeats becomes uniform in its cell, so that numbers rounded in one
        sample only still meet the other. The cell of a value is the same in every sample: the largest one that a sample gives it. Features
        with fewer than 20 values stay as they are, and so does a sample with fewer than 10."""
        np = self.np
        columns = [column.astype(float) for column in columns]
        tables = [np.unique(column, return_inverse=True, return_counts=True) for column in columns]
        if max(len(distinct) for distinct, _, _ in tables) < 20:
            return np.concatenate(columns)
        cells = []  # value, lower and upper end, for the values that repeat
        for distinct, _, counts in tables:
            if len(distinct) >= 10:
                half, many = np.diff(distinct) / 2, counts > 1
                cells.append(np.column_stack([distinct, distinct - np.r_[half[0], half], distinct + np.r_[half, half[-1]]])[many])
        value, low, high = np.concatenate(cells).T if cells else np.empty((3, 0))
        if not len(value):
            return np.concatenate(columns)
        values, at = np.unique(value, return_inverse=True)
        lower, upper = np.full(len(values), np.inf), np.full(len(values), -np.inf)
        np.minimum.at(lower, at, low)
        np.maximum.at(upper, at, high)
        out = []
        for column, (distinct, inverse, counts) in zip(columns, tables):
            place = np.minimum(np.searchsorted(values, column), len(values) - 1)
            spread = (values[place] == column) & (counts[inverse] > 1) & (len(distinct) >= 10)
            out.append(np.where(spread, self.rng.uniform(lower[place], upper[place]), column))
        return np.concatenate(out)

    def widen_for_groups(self) -> None:
        """More neighbours if the nearest events belong to few groups, for example objects of one event: they are no independent events."""
        from scipy.spatial import cKDTree
        for ranks, (_, _, groups) in zip(self.ranks[:2], self.parts[:2]):
            wanted, tree, few = min(10, len(self.np.unique(groups)) / 2), cKDTree(ranks), ranks[:200]
            while 2 * self.neighbours < self.size:
                _, near = tree.query(few, self.neighbours)
                if float(self.np.median([len(set(row)) for row in groups[near].reshape(len(few), -1).tolist()])) >= wanted:
                    break
                self.neighbours *= 2

    def resolution(self, limit: float) -> float:
        """The share that a compact group of events needs to be found. The events at its edge, about 3/4 of the neighbours, count as supported;
        the rest of neighbours * 1.5 is for the fluctuation of the group."""
        return max(1.5 * limit, limit + 1.5 * self.neighbours / self.size, 2 * self.neighbours / self.size)

    def share(self, own: int) -> dict:
        """own 1: measured events without simulation; own 0: simulated events without measured ones. The largest share over the sets of features."""
        from scipy.spatial import cKDTree
        np, (_, weight, _), (_, other, _) = self.np, self.parts[own], self.parts[1 - own]
        asked = np.sort(self.rng.choice(self.size, min(self.size, SUPPORT_QUERIES), replace=False))
        absolute, found = np.abs(weight), []
        for subset in self.subsets:
            columns = list(subset)
            points = self.ranks[own][:, columns]
            distance, near = cKDTree(points).query(points[asked], self.neighbours)
            radius, inside = distance.reshape(len(asked), -1)[:, -1], absolute[near.reshape(len(asked), -1)]
            far, at = cKDTree(self.ranks[1 - own][:, columns]).query(points[asked], min(3, self.size))
            held = np.where(far <= radius[:, None], np.abs(other)[at], 0.0).sum(axis=1)
            net, error = inside.sum(axis=1), (inside ** 2).sum(axis=1)
            few, light = (far[:, -1] > radius) & (held < net / SUPPORT_RATIO), np.flatnonzero(held < net * VANISHING)
            if len(light := light[~few[light]]):  # the nearest three weigh next to nothing: what of all in the ball?
                balls = cKDTree(self.ranks[1 - own][:, columns]).query_ball_point(points[asked[light]], radius[light])
                held[light] = [np.abs(other[ball]).sum() for ball in balls]
                few[light] = held[light] < net[light] * VANISHING
            lonely = np.flatnonzero(few)
            if own == 1 and len(self.parts) > 2 and len(lonely):  # background explains measured events
                balls = cKDTree(self.ranks[2][:, columns]).query_ball_point(points[asked[lonely]], radius[lonely])
                expected = np.array([self.parts[2][1][ball].sum() for ball in balls])
                errors = np.sqrt(error[lonely] + [(self.parts[2][1][ball] ** 2).sum() for ball in balls])
                remaining = net[lonely] - expected
                lonely = lonely[(remaining > 3 * errors) & (held[lonely] < remaining / SUPPORT_RATIO)]
            found.append((float(absolute[asked[lonely]].sum() / absolute[asked].sum()), [self.names[c] for c in columns]))
        most, names = max(found, key=lambda entry: entry[0])
        return {"share": most, "features": names if most > 0 else []}


def judge_support(np, config: dict, simulation: Sample, weight, measured: Sample, background: Sample | None) -> tuple[dict, list[str]]:
    """The support test for one set of simulated weights, and what it means for the verdict."""
    limits, rows = config["limits"], simulation.detector
    support_test = SupportTest(np, config["detector_features"], (simulation.X_detector[rows], weight[rows], simulation.groups[rows]),
                       (measured.X_detector, measured.weight, measured.groups),
                       None if background is None else (background.X_detector, background.weight, background.groups), config["seed"])
    record: dict = {"events_per_sample": support_test.size, "neighbours": support_test.neighbours, "pairs_not_tested": support_test.untested_pairs}
    resolution = min(1.0, support_test.resolution(0))
    if resolution > limits["support_resolution"] or 2 * support_test.neighbours >= support_test.size:
        reason = (f"whether simulation is there for all measured events cannot be tested: {support_test.neighbours} neighbours are needed and "
                  f"the smaller sample has {support_test.size} events; only a share above {resolution:.2g} could be found (limit support_resolution {limits['support_resolution']:g})")
        return {**record, "status": "not-run", "reason": reason}, [reason] if resolution > limits["support_resolution"] else []
    reasons = []
    for key, own, limit, text in (("measured_without_simulation", 1, "unsupported_share",
                                   "of the measured weight lies where the simulation has almost no event"),
                                  ("simulation_without_measured", 0, "unmatched_share",
                                   "of the simulated weight lies where almost no event was measured")):
        entry = record[key] = {**support_test.share(own), "smallest_share_found": support_test.resolution(limits[limit])}
        if entry["share"] > limits[limit]:
            hint = "their yield is put on other events" if own else "a placeholder for lost events, other units or another selection?"
            reasons.append(f"{entry['share']:.3g} {text}, in {' and '.join(entry['features'])} ({limit} is {limits[limit]:g}): {hint}")
    return {**record, "status": "ran"}, reasons


def largest_distance(np, first, second) -> float:
    """Largest difference of two weighted cumulative distributions; each is (values, weights)."""
    values = np.concatenate([first[0], second[0]])
    steps = np.concatenate([first[1] / first[1].sum(), -second[1] / second[1].sum()])
    order = np.argsort(values, kind="stable")
    ends = np.flatnonzero(np.diff(values[order], append=np.inf) != 0)
    return float(np.abs(np.cumsum(steps[order])[ends]).max())


def refolding(np, config: dict, simulation: Sample, w, measured: Sample, background: Sample | None, nominal, effective: float) -> tuple[dict, list[str]]:
    """Does the reweighted simulation come closer to the measured sample at detector level, near enough, and does it stay there?

    Distances are the largest difference of two cumulative distributions, for each detector feature. Their error is that of two samples
    with these effective numbers; effective: that of the measured sample. The iterations use the same events, so a rise is judged against a part
    of the error at the start, which does not grow with the weights; it counts from the smallest distance or from one error."""
    rows, record, reasons, limits = simulation.detector, {}, [], config["limits"]
    added = config["background"] != "none" and config["background"]["treatment"] == "add-to-simulation"
    for j, name in enumerate(config["detector_features"]):
        seen, simulated = (measured.X_detector[:, j], measured.weight), simulation.X_detector[rows, j]

        def distance(weight, values=simulated, seen=seen, j=j):
            if background is None:
                return largest_distance(np, (values, weight), seen)
            extra = background.X_detector[:, j]
            if added:
                scaled = weight * (float(seen[1].sum()) - float(background.weight.sum())) / float(weight.sum())
                return largest_distance(np, (np.concatenate([values, extra]), np.concatenate([scaled, background.weight])), seen)
            return largest_distance(np, (values, weight), (np.concatenate([seen[0], extra]), np.concatenate([seen[1], -background.weight])))
        after = [distance((w * nu)[rows]) for nu in nominal]
        record[name] = {"before": distance(w[rows]), "after": after, "smallest_at_iteration": int(np.argmin(after)) + 1}

    def error(weight) -> float:
        return math.sqrt(1 / max(1.0, effective) + 1 / max(1.0, concentration(np, weight[rows], simulation.groups[rows])[0]))
    first, last = error(w), error(w * nominal[-1])
    name = max(record, key=lambda n: record[n]["before"])
    before, after = record[name]["before"], record[name]["after"][-1]
    if before > 5 * first and after > limits["refolding"] * before:
        reasons.append(f"the unfolded simulation is no closer to the measured {name} than before: distance {after:.3g} after the last iteration, {before:.3g} "
                       f"at the start (limit refolding {limits['refolding']:g}). Do the particle-level features determine {name}?")
    for name, entry in record.items():
        after, best = entry["after"], entry["smallest_at_iteration"]
        entry["error"] = last
        if after[-1] > max(limits["refolding_distance"] * last, 0.01):
            reasons.append(f"after the last iteration the reweighted simulation does not describe the measured {name}: distance {after[-1]:.3g}, error {last:.2g} "
                           f"(limit refolding_distance {limits['refolding_distance']:g} errors). More iterations, a longer training, or a response that does "
                           "not fit the data?")
        risen = [i + 1 for i in range(best, len(after)) if after[i] > max(after[best - 1], first) + limits["refolding_rise"] * first]  # below one error it is chance
        if risen:
            entry["risen_at_iterations"] = risen
            reasons.append(f"iteration {', '.join(map(str, risen))}: the reweighted simulation moves away from the measured {name} again, distance "
                           f"{after[best - 1]:.3g} at iteration {best} and {after[risen[-1] - 1]:.3g} at iteration {risen[-1]} (limit refolding_rise "
                           f"{limits['refolding_rise']:g} errors of {first:.2g}): the weights follow noise")
    return record, reasons


def moments_of(np, parts: list):
    """Means, widths and covariances of the pairs of one sample, and their squared errors from the scatter of the groups.
    parts: (features, weight, groups), one after the other; weights may be negative, a group belongs to one part."""
    X, weight = (np.concatenate([part[i] for part in parts]) for i in (0, 1))
    shift = np.cumsum([0, *(int(part[2].max()) + 1 for part in parts)])
    groups = np.concatenate([part[2] + offset for part, offset in zip(parts, shift)])
    share, d = weight / weight.sum(), X.shape[1]

    def error(influence) -> float:
        return float((np.bincount(groups, share * influence) ** 2).sum())
    mean = share @ X
    centered = X - mean
    variance = share @ centered ** 2
    width = np.sqrt(np.maximum(variance, 1e-300))
    found = {"mean": (mean, np.array([error(centered[:, j]) for j in range(d)])),
             "width": (width, np.array([error((centered[:, j] ** 2 - variance[j]) / (2 * width[j])) for j in range(d)]))}
    pairs = [(i, j) for i in range(d) for j in range(i)][::-1][:SUPPORT_PAIRS]
    products = [centered[:, i] * centered[:, j] for i, j in pairs]
    values = [float(share @ product) for product in products]
    found["covariance"] = np.array(values), np.array([error(product - value) for product, value in zip(products, values)])
    return found, pairs, (X, share, groups)


def cells_of(np, sample: tuple, edges: list, columns: list):
    """The shares of the cells of a grid in one or two features, and their covariance from the scatter of the groups."""
    from scipy.sparse import csr_matrix
    X, share, groups = sample
    place, count = np.zeros(len(X), dtype=np.int64), 1
    for column in columns:
        inner = edges[column]
        place, count = place * (len(inner) + 1) + np.searchsorted(inner, X[:, column], side="right"), count * (len(inner) + 1)
    table = csr_matrix((share, (groups, place)), shape=(int(groups.max()) + 1, count))
    shares, sums = np.asarray(table.sum(axis=0)).ravel(), np.asarray(table.sum(axis=1)).ravel()
    mixed = np.outer(table.T @ sums, shares)
    return shares, (table.T @ table).toarray() - mixed - mixed.T + np.outer(shares, shares) * float((sums ** 2).sum())


def particle_shifts(np, config: dict, simulation: Sample, weight, found: list) -> dict:
    """The shift of the mean of each particle-level feature, in its widths, that moves the mean of a detector-level feature by the shift that is
    found there; None if no detector-level feature follows it. From a linear fit of the detector level to the particle level in the simulation."""
    both = simulation.particle & simulation.detector
    T, R, root = simulation.X_particle[both].astype(float), simulation.X_detector[both].astype(float), np.sqrt(np.abs(weight[both]))[:, None]
    share = root[:, 0] ** 2 / float((root ** 2).sum())
    T, R = T - share @ T, R - share @ R
    width, spread = np.sqrt(share @ T ** 2), np.sqrt(share @ R ** 2)
    varies = table_reader.varying(simulation.X_particle[both])
    slopes = np.linalg.lstsq(T / np.where(width > 0, width, 1.0) * root, R * root, rcond=None)[0]  # per width of the particle-level feature
    result = {}
    for j, name in enumerate(config["particle_features"]):
        sizes = [size / abs(slope) for size, slope, s in zip(found, slopes[j], spread) if abs(slope) > 0.01 * s > 0]
        result[name] = min(sizes) if varies[j] and sizes and math.isfinite(min(sizes)) else None
    return result


def detector_tests(np, config: dict, simulation: Sample, weight, measured: Sample, background: Sample | None) -> tuple[dict, list[str]]:
    """Does the reweighted simulation describe the measured sample at detector level? No classifier and no number of trees is involved.

    Per feature the mean, the width and the shares of 10 quantile bins; per pair the covariance and a grid of 4 by 4 cells. The errors are those of two
    independent samples. The simulation was fitted to these data, so they are too large and false alarms rarer than detector_error_rate.
    Half of that rate is for the means, half for the rest, each divided by the number of tests."""
    from scipy.stats import chi2, norm
    limits, names, rows = config["limits"], config["detector_features"], simulation.detector
    seen, simulated = [(measured.X_detector.astype(float), measured.weight, measured.groups)], [(simulation.X_detector[rows].astype(float), weight[rows], simulation.groups[rows])]
    if background is not None:
        extra = (background.X_detector.astype(float), background.weight, background.groups)
        if config["background"]["treatment"] == "add-to-simulation":
            wanted, reached = float(measured.weight.sum() - background.weight.sum()), float(simulated[0][1].sum())
            simulated = [(simulated[0][0], simulated[0][1] * (wanted / reached), simulated[0][2]), extra]
        else:
            seen.append((extra[0], -extra[1], extra[2]))
    (first, pairs, sample), (second, _, other) = moments_of(np, seen), moments_of(np, simulated)
    d, found = len(names), []
    # a feature with one value in each sample has nothing but rounding for an error: equal values pass, different ones fail
    varies = table_reader.varying(np.concatenate([part[0] for part in seen + simulated]))
    spread = np.any([table_reader.varying(np.concatenate([part[0] for part in parts])) for parts in (seen, simulated)], axis=0)
    constant = {f"the {what} of {names[j]}" for j in range(d) if not spread[j] for what in ("mean", "width")}
    constant |= {f"the covariance of {names[i]} and {names[j]}" for i, j in pairs if not (spread[i] and spread[j])}
    found += [{"test": f"the mean of {names[j]}", "difference": float(second["mean"][0][j] - first["mean"][0][j]), "error": 0.0, "probability": 0.0}
              for j in range(d) if varies[j] and not spread[j]]
    labels = {"mean": [f"the mean of {n}" for n in names], "width": [f"the width of {n}" for n in names],
              "covariance": [f"the covariance of {names[i]} and {names[j]}" for i, j in pairs]}
    for kind, texts in labels.items():
        for text, a, b, x, y in zip(texts, first[kind][0], second[kind][0], first[kind][1], second[kind][1]):
            error = math.sqrt(x + y)
            if error > 0 and text not in constant:
                found.append({"test": text, "difference": float(b - a), "error": error, "probability": float(2 * norm.sf(abs(b - a) / error))})
    cells: dict = {}
    for parts in (10, 4):
        cells[parts] = [np.unique(np.quantile(measured.X_detector[:, j].astype(float), np.linspace(0, 1, parts + 1)[1:-1])) for j in range(d)]
    for parts, columns in [*((10, [j]) for j in range(d)), *((4, [i, j]) for i, j in pairs)]:
        (p, C), (q, D) = cells_of(np, sample, cells[parts], columns), cells_of(np, other, cells[parts], columns)
        used = (np.diag(C) + np.diag(D) > 0) & (p + q > 0)
        if used.sum() > 1:
            difference, values, vectors = (q - p)[used], *np.linalg.eigh((C + D)[np.ix_(used, used)])
            large = values > 1e-6 * values.max()
            size = float(((vectors.T @ difference)[large] ** 2 / values[large]).sum())
            found.append({"test": f"the shares in cells of {' and '.join(names[j] for j in columns)}", "chi_square": size, "degrees_of_freedom": int(large.sum()),
                          "probability": float(chi2.sf(size, int(large.sum())))})
    means = sum(entry["test"].startswith("the mean of") for entry in found)
    for entry in found:
        entry["limit"] = 0.5 * limits["detector_error_rate"] / (means if entry["test"].startswith("the mean of") else len(found) - means)
    if not found:
        return {"status": "not-run", "reason": "no feature varies"}, ["the detector level cannot be compared: no feature varies"]
    z = float(norm.isf(0.25 * limits["detector_error_rate"] / max(means, 1)))
    errors = {entry["test"]: entry["error"] for entry in found if entry.get("error")}
    smallest = {name: (z + 1.28) * errors[text] / float(width) for name, text, width in zip(names, labels["mean"], first["width"][0]) if text in errors and width > 0}
    at_particle = particle_shifts(np, config, simulation, weight, [(z + 1.28) * errors.get(text, math.inf) for text in labels["mean"]])
    failed = sorted((entry for entry in found if entry["probability"] < entry["limit"]), key=lambda entry: entry["probability"] / entry["limit"])
    reasons = []
    if failed:
        worst = failed[0]
        size = (f"chi-square {worst['chi_square']:.0f} for {worst['degrees_of_freedom']}" if "error" not in worst
                else f"{worst['difference'] / worst['error']:+.1f} errors" if worst["error"] else f"{worst['difference']:+.4g}, one value in each sample")
        reasons.append(f"after the last iteration the reweighted simulation does not describe the measured sample: {len(failed)} of {len(found)} tests, first "
                       f"{worst['test']} ({size}, probability {worst['probability']:.2g}, limit {worst['limit']:.2g} from detector_error_rate {limits['detector_error_rate']:g}). "
                       "Too few iterations, a training that is too short, or a response that does not fit the data?")
    coarse = max(smallest.values(), default=0.0)
    if coarse > limits["detector_resolution"]:
        reasons.append(f"the samples are too small to check the result at detector level: only a shift of {coarse:.2g} widths would be found (limit "
                       f"detector_resolution {limits['detector_resolution']:g})")
    return {"status": "ran", "tests": len(found), "failed": len(failed), "smallest_shift_found": smallest, "smallest_particle_shift_found": at_particle,
            "results": found}, reasons


def convergence(np, config: dict, simulation: Sample, w, nominal, effective: float) -> tuple[dict, str | None]:
    """How much each iteration changed the yield (relative) and the mean and width of every particle-level feature (in units of the width).
    The first entry is the change from the simulation; for the yield it is 0, because there only the luminosity changes. effective: the effective number of the measured sample."""
    rows = simulation.particle
    weights = [w[rows], *((w * nu)[rows] for nu in nominal)]
    sums = np.array([v.sum() for v in weights])
    record: dict = {"yield": [0.0, *np.abs(np.diff(sums) / sums[:-1])[1:].tolist()], "features": {}}
    for j, name in enumerate(config["particle_features"]):
        values = simulation.X_particle[rows, j].astype(float)
        mean = np.array([(v * values).sum() for v in weights]) / sums
        variance = np.array([(v * (values - m) ** 2).sum() for v, m in zip(weights, mean)]) / sums
        if (variance > 0).all() and table_reader.varying(values):
            width = np.sqrt(variance)
            record["features"][name] = {"mean": (np.abs(np.diff(mean)) / width[1:]).tolist(), "width": (np.abs(np.diff(width)) / width[1:]).tolist()}
    changes = {"the yield": record["yield"], **{f"the {kind} of {name}": v for name, entry in record["features"].items() for kind, v in entry.items()}}
    name = max(changes, key=lambda key: changes[key][-1])
    error = math.sqrt(1 / max(1.0, effective) + 1 / max(1.0, concentration(np, weights[0], simulation.groups[rows])[0]))
    limit = max(config["limits"]["last_change"], 0.5 * error)
    record.update(largest_change=[max(v[i] for v in changes.values()) for i in range(len(nominal))], limit=limit, moving=changes[name][-1] > limit)
    if not record["moving"]:
        return record, None
    return record, (f"not-converged: iteration {len(nominal)} still changed {name} by {changes[name][-1]:.3g} (limit {limit:.3g}; relative, or in units of the "
                    "width of the feature)")


def outside_range(np, measured: Sample, simulation: Sample, background: Sample | None, names: list[str]) -> dict:
    """Per detector-level feature the share of the measured weight outside the range of the simulation (and of the background)."""
    simulated, weight = simulation.X_detector[simulation.detector & (simulation.weight != 0)], np.abs(measured.weight)
    if background is not None:
        simulated = np.concatenate([simulated, background.X_detector])
    low, high = simulated.min(axis=0), simulated.max(axis=0)
    outside = (measured.X_detector < low) | (measured.X_detector > high)
    return {name: float(weight[outside[:, j]].sum() / weight.sum()) for j, name in enumerate(names)}


# ---------------------------------------------------------------- run

def digest(path) -> str:
    with open(path, "rb") as handle:
        return "sha256:" + hashlib.file_digest(handle, "sha256").hexdigest()


def check_out_dir(path: str) -> Path:
    out_dir = Path(path)
    if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
        raise InputError(f"{out_dir} exists and is not an empty folder; nothing is overwritten")
    parent = out_dir.resolve().parent
    if not parent.is_dir() or not os.access(parent, os.W_OK):
        raise InputError(f"cannot write {out_dir}: its parent folder does not exist or is not writable")
    return out_dir


def open_trainer(config: dict, threads: int):
    name = config["backend"]
    try:
        return (XgboostTrainer if name == "xgboost" else TorchTrainer)(config["training"], threads)
    except ImportError as exc:
        raise Unfinished("missing-dependency", error=f"the backend {name} needs {exc.name}, which is not installed", install=INSTALL[name]) from None


@contextlib.contextmanager
def stage(name: str):
    """An unfinished run says in which part it stopped."""
    try:
        yield
    except Unfinished as exc:
        exc.fields["detail"] = f"{name}: {exc.fields.get('detail', '')}"
        raise


def note_features(np, simulation: Sample, measured: Sample, config: dict, notes: list[str]) -> None:
    """A warning for features that hold one value: allowed, but they add nothing."""
    for level, names, tables in (("detector", config["detector_features"], (simulation.X_detector[simulation.detector], measured.X_detector)),
                                 ("particle", config["particle_features"], (simulation.X_particle[simulation.particle],))):
        flat = [name for j, name in enumerate(names) if all((X[:, j] == tables[0][0, j]).all() for X in tables)]
        if flat:
            notes.append(f"{', '.join(flat)}: one value in all events, so the {level} level learns nothing from it")


def read_all(np, args, config: dict, folder: Path, notes: list[str]) -> tuple:
    """The samples with common group codes, and the group texts of each."""
    simulation, texts = read_sample(np, args.simulation, config["simulation"], config, folder, "simulation", args.prior_weights)
    samples, names = {"simulation": simulation}, {"simulation": texts}
    samples["measured"], names["measured"] = read_sample(np, args.measured, config["measured"], config, folder, "measured")
    if config["background"] != "none":
        path = existing_file(folder / config["background"]["file"])
        samples["background"], names["background"] = read_sample(np, path, config["background"], config, folder, "background")
    code = {g: i for i, g in enumerate(sorted({g for part in names.values() for g in part}))}
    folds: dict = {}
    split = set()
    for role, sample in samples.items():
        sample.groups = np.array([code[g] for g in names[role]], dtype=np.int64)
        for g, k in zip(names[role], sample.fold.tolist()):
            if folds.setdefault(g, k) != k:
                split.add(g)
        if float(sample.weight.sum()) <= 0:
            raise InputError(f"the weights of the {role} table have no positive sum")
        if config["folds"] > 1 and len(np.unique(sample.fold)) < config["folds"]:
            raise InputError(f"the {role} table leaves a fold empty: it has {len(set(names[role]))} group(s) for {config['folds']} folds. Use fewer folds "
                             "or a finer group")
    if split:
        notes.append(f"{len(split)} group name(s), for example {sorted(split)[0]!r}, occur in two tables in different folds. If they are the same events, "
                     "use one manifest or one group rule for both")
    if config["folds"] == 1:
        notes.append("folds is 1: every event is scored by a model that was trained on it, so the weights follow its own fluctuation")
    return samples["simulation"], samples["measured"], samples.get("background"), names


def run(args) -> tuple[str, dict]:
    if args.threads < 1:
        raise InputError("--threads must be at least 1")
    for path in (args.simulation, args.measured, args.config):
        existing_file(path)
    if len(set(args.prior_weights)) < len(args.prior_weights):
        raise InputError("--prior-weights names a column twice")
    config, defaults = check_config(read_json_object(args.config))
    out_dir, folder = check_out_dir(args.out_dir), Path(args.config).resolve().parent
    try:
        import numpy as np
        import scipy.spatial  # noqa: F401  used by SupportTest
        import scipy.stats  # noqa: F401
    except ImportError as exc:
        raise Unfinished("missing-dependency", error=f"NumPy and SciPy are needed: {exc}", install=INSTALL["numpy"]) from None
    trainer = open_trainer(config, args.threads)
    notes: list[str] = []
    simulation, measured, background, texts = read_all(np, args, config, folder, notes)
    unmatched = check_unmatched(np, simulation, config, notes)
    repeated = check_placeholders(np, simulation, measured, config, notes)
    note_features(np, simulation, measured, config, notes)
    inputs, reasons = judge_inputs(np, config, simulation, measured, background)
    support, found = judge_support(np, config, simulation, simulation.weight, measured, background)
    reasons += repeated + found
    members, iterations, bootstrap = config["members"], config["iterations"], config["bootstrap"]
    replicas, priors = bootstrap["replicas"], args.prior_weights
    size = len(simulation) * iterations * (8 + 4 * ((members if members > 1 else 0) + replicas + len(priors))) / 1e9
    if size > args.max_weights_size:
        raise InputError(f"weights.npz would take {size:.1f} GB (limit --max-weights-size {args.max_weights_size:g}): "
                         "use fewer replicas per call (with another seed "
                         "in each), or raise the limit")
    unfolding = Unfolding(config, trainer)
    w, w_measured, w_background = simulation.weight, measured.weight, None if background is None else background.weight

    def ensemble(weights, stream: str, index: int, count: int, keep: bool = False):
        runs = []
        for m in range(count):
            runs.append(unfolding.run(simulation, measured, background, weights, (STREAMS[stream], index, m), keep))
            end_if_interrupted()
        return [push for push, _ in runs], [records for _, records in runs]
    with stage("nominal run"):
        all_members, records = ensemble((w, w_measured, w_background), "nominal", 0, members, keep=True)
    model_hash = "sha256:" + unfolding.hash.hexdigest()
    nominal = combined(np, all_members, config["combine"])
    checks, found = judge(np, config, simulation, w, nominal, records)
    refolded, not_closer = refolding(np, config, simulation, w, measured, background, nominal, inputs["measured"]["effective_events"])
    described, not_described = detector_tests(np, config, simulation, w * nominal[-1], measured, background)
    reasons += found + not_closer + not_described
    hidden = {name: size for name, size in described.get("smallest_particle_shift_found", {}).items() if size is None or size > config["limits"]["detector_resolution"]}
    if hidden:
        notes.append("the detector level shows only a large error of the mean at particle level: " + ", ".join(
            f"{name}: {'none, no detector-level feature follows it' if size is None else f'from {size:.2g} widths'}" for name, size in hidden.items()))
    if inputs["simulation_with_both_levels"]["effective_events"] < inputs["measured"]["effective_events"]:
        small = (f"the simulation has fewer effective events ({inputs['simulation_with_both_levels']['effective_events']:.6g}) than the measured sample "
                 f"({inputs['measured']['effective_events']:.6g}): its fluctuations dominate the error, and no check of the verdict covers them")
        if replicas and "simulation" in bootstrap["sources"]:
            notes.append(f"{small}. The replicas contain them: use their scatter as the error. With {replicas} replicas this scatter is itself uncertain by "
                         f"about {100 / math.sqrt(2 * (replicas - 1)):.0f}%")
        else:
            reasons.append(f"{small}. Use more simulated events, or set bootstrap.replicas with the source \"simulation\", which gives the size of this error")
    converged, moving = convergence(np, config, simulation, w, nominal, inputs["measured"]["effective_events"])
    if moving and config["stopping"] == "early":
        notes.append(f"{moving}. Stopping is declared \"early\": the bias toward the simulation belongs to the uncertainty (hep-statistics)")
    elif moving:
        reasons.append(f"{moving}. Use more iterations and look at the refolded distance, or declare stopping \"early\" if you stop on purpose")
    print(f"nominal run done: {unfolding.trainings} trainings", file=sys.stderr)
    replica_runs = []
    for r in range(replicas):
        drawn = [np.ones(len(simulation)), np.ones(len(measured)), None if background is None else np.ones(len(background))]
        if "simulation" in bootstrap["sources"]:
            drawn[0] = poisson_weights(np, config["seed"], "poisson-simulation", r, simulation.groups)
            if background is not None:
                drawn[2] = poisson_weights(np, config["seed"], "poisson-background", r, background.groups)
        if "measured" in bootstrap["sources"]:
            drawn[1] = poisson_weights(np, config["seed"], "poisson-measured", r, measured.groups)
        weights = (w * drawn[0], w_measured * drawn[1], None if background is None else w_background * drawn[2])
        with stage(f"bootstrap replica {r}"):
            replica_runs.append((weights[0], combined(np, ensemble(weights, "replicas", r, bootstrap["members"])[0], config["combine"])))
    prior_runs = {}
    for name in priors:  # the seeds of the nominal run, so that the difference holds less training noise
        varied = np.where(simulation.particle, w * simulation.extra[name], w)
        inside = simulation.particle  # the particle-level sum stays, so a constant factor is no other prior
        if not float(varied[inside].sum()) > 0:
            raise InputError(f"--prior-weights {name}: the particle-level events have no positive sum with it")
        varied[inside] *= float(w[inside].sum()) / float(varied[inside].sum())
        with stage(f"prior weights {name}"):
            pushes, prior_records = ensemble((varied, w_measured, w_background), "nominal", 0, members)
        prior_runs[name] = (varied, combined(np, pushes, config["combine"]))
        lost = np.abs(varied) <= VANISHING * np.abs(w)
        last = (w * nominal[-1])[inside]
        removed = float(np.abs(last[lost[inside]]).sum() / np.abs(last).sum())
        found = [f"{removed:.3g} of the unfolded yield lies where this factor is 0 or below {VANISHING:g} of its mean "
                 f"(unsupported_share is {config['limits']['unsupported_share']:g})"] \
            if removed > config["limits"]["unsupported_share"] else []
        found += judge(np, config, simulation, varied, prior_runs[name][1], prior_records)[1]
        found += judge_support(np, config, simulation, varied, measured, background)[1]
        found += refolding(np, config, simulation, varied, measured, background, prior_runs[name][1], inputs["measured"]["effective_events"])[1]
        found += detector_tests(np, config, simulation, varied * prior_runs[name][1][-1], measured, background)[1]
        moving = convergence(np, config, simulation, varied, prior_runs[name][1], inputs["measured"]["effective_events"])[1]
        if moving and config["stopping"] == "early":
            notes.append(f"prior weights {name}: {moving}")
        elif moving:
            found.append(moving)
        reasons += [f"prior weights {name}: {text}" for text in found]
    closure = {"status": "not-run", "reason": "closure is false in --config"}
    if config["closure"]:
        try:
            closure = closure_run(np, unfolding, config, simulation, background, texts)
        except Unfinished as exc:  # half of the events; the result of the full sample stays
            closure = {"status": "not-run", "reason": f"{exc.fields.get('reason')}: {exc.fields.get('detail')}"}
            notes.append(f"the closure run did not end: {closure['reason']}")
    end_if_interrupted()

    bins, rows = Bins(np, config, simulation), simulation.particle
    entries = histogram_record(np, bins, w, nominal, all_members, replica_runs, prior_runs) if bins.count else []
    if replicas and bins.count and replicas <= bins.count + 1:
        notes.append(f"{replicas} replicas for {bins.count} bins: the covariance has at most rank {replicas - 1} and cannot be inverted")
    if not config["histograms"]:
        notes.append("no histograms are declared: closure and prior dependence are given for the total yield only")
    for name, histogram in config["histograms"].items():
        if histogram["column"] not in config["particle_features"]:
            notes.append(f"histogram {name}: {histogram['column']} is no particle feature, so it is not unfolded; "
                         "it follows only as far as the features fix it")
    for layout in bins.layout if entries else []:
        ends = entries[-1]["outside_edges"][layout["name"]]
        if ends and (part := abs(ends["below"]) + abs(ends["above"])) > 0.01:
            notes.append(f"histogram {layout['name']}: {part:.3g} of the yield lies outside its edges (outside_edges in histograms.json)")
    dependence = {"status": "not-run", "reason": "no --prior-weights"} if not priors else {"status": "ran", "priors": {
        name: [{"iteration": i + 1, "yield_relative_shift": float((v * p[i])[rows].sum() / (w * nominal[i])[rows].sum() - 1),
                "largest_relative_shift": largest(relative(np, entries[i]["prior_shift"][name], entries[i]["contents"])) if entries else None}
               for i in range(iterations)] for name, (v, p) in prior_runs.items()}}
    outside = outside_range(np, measured, simulation, background, config["detector_features"])
    if (most := max(outside, key=outside.get)) and outside[most] > config["limits"]["unsupported_share"]:
        reasons.append(f"{outside[most]:.3g} of the measured weight has {most} outside the range of the simulation, above unsupported_share "
                       f"{config['limits']['unsupported_share']:g}")
    status, verdict = ("incomplete", "inconclusive") if reasons else ("ok", "ok")
    report = {"verdict": verdict, "ok_covers": OK_COVERS, "reasons": reasons, "checks": checks, "input_events": inputs, "support": support, "refolding": refolded, "detector_tests": described, "convergence": converged,
              "warnings": notes}
    used = {"simulation": rows | simulation.detector}
    domain = {name: [float(X[mask, j].min()), float(X[mask, j].max())] for names, X, mask in (
        (config["particle_features"], simulation.X_particle, rows), (config["detector_features"], simulation.X_detector, simulation.detector))
        for j, name in enumerate(names)}
    treatment = "none-present" if config["negative_weights"] == "none" else "signed"
    summary = {
        "tool": "omnifold_train.py", "status": [args.status], "run_status": status, **report, "task": "reweighting",
        "output_semantics": "score",  # "density-ratio" is read as calibrated
        "features": list(dict.fromkeys([*config["particle_features"], *config["detector_features"]])), "labels": ["simulation", "measured"],
        "grouping_key": "groups of the fold manifest" if "fold_manifest" in config["simulation"] else "+".join(config["simulation"]["group"]),
        "training_domain": domain, "model_hash": model_hash, "models_kept": False,
        "weights": {"source": config["simulation"].get("weight", "none: every event counts 1"), "negative_weight_treatment": treatment,
                    "class_balancing": "equal-sum", "used_in": ["loss", "metrics"], "training": {"negative_weight_treatment": treatment,
                                                                                                 "class_balancing": "equal-sum"},
                    "evaluation": {"treatment": "physics weights, unmodified"}},
        "environment": {"framework": " ".join([config["backend"], *trainer.versions.values()]), "device": "cpu", "precision": "fp32",
                        "seeds": {"seed": config["seed"]}},
        "threads": args.threads,
        # write_ml_artifact.py copies this block and none of the fields beside it: the result of the run stands here too
        "reweighting_validation": {"run_status": status, **{k: report[k] for k in ("verdict", "ok_covers", "reasons", "warnings")}, "closure": closure, "prior_dependence": dependence, "unmatched_events": unmatched},
        "measured_outside_simulated_range": outside, "config": config, "defaults_used": defaults, "prior_weights": priors,
        "trainings": unfolding.trainings,
        "events": {"simulation": len(simulation), "simulation_used": int(used["simulation"].sum()), "measured": len(measured),
                   "background": 0 if background is None else len(background)},
        "inputs": [{"role": role, "file": Path(path).name, "sha256": digest(path)} for role, path in (
            ("simulation", args.simulation), ("measured", args.measured), ("config", args.config),
            *([("background", folder / config["background"]["file"])] if background is not None else []))]}
    arrays = {"id": np.array(simulation.ids), "in_particle_selection": rows, "simulation_weight": w, "weight": (nominal * w * rows).T}

    def stacked(runs):  # [events, runs, iterations]
        return np.stack([(p * v * rows).T.astype(np.float32) for v, p in runs], axis=1)
    if members > 1:
        arrays["member_weight"] = stacked([(w, m) for m in all_members])
    if replica_runs:
        arrays["replica_weight"] = stacked(replica_runs)
    if prior_runs:
        arrays["prior_variation_weight"] = stacked(prior_runs.values())
    write_outputs(np, out_dir, arrays, summary, {"status_label": args.status, "run_status": status, "verdict": verdict, "histograms": bins.layout,
                                                 "replicas": replicas, "iterations": entries} if entries else None)
    brief = [{k: c[k] for k in ("iteration", "yield", "effective_events", "largest_share", "enough_events")} for c in checks]
    return status, {**report, "checks": brief, "trainings": unfolding.trainings, "out_dir": str(out_dir),
                    "files": ["weights.npz", *(["histograms.json"] if entries else []), "run_summary.json"]}


def write_outputs(np, out_dir: Path, arrays: dict, summary: dict, histograms: dict | None) -> None:
    """Everything into a hidden folder beside --out-dir, which then takes its name in one step."""
    working = Path(tempfile.mkdtemp(prefix=".omnifold_train_", dir=out_dir.resolve().parent))
    try:
        np.savez(working / "weights.npz", **arrays)
        summary["weights_sha256"] = digest(working / "weights.npz")
        for name, document in (("run_summary.json", summary), ("histograms.json", histograms)):
            if document is not None:
                (working / name).write_text(json.dumps(document, indent=1, allow_nan=False) + "\n", encoding="utf-8")
        mask = os.umask(0)
        os.umask(mask)
        os.chmod(working, 0o777 & ~mask)
        end_if_interrupted()
        os.replace(working, out_dir)
    except OSError as exc:
        raise InputError(f"cannot write {out_dir}: {exc}") from None
    finally:
        shutil.rmtree(working, ignore_errors=True)


def interrupt(number_of_signal, frame):
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, signal.SIG_IGN)
    Interrupted.received.append(signal.Signals(number_of_signal).name)
    raise Interrupted(Interrupted.received[0])


def end_if_interrupted() -> None:
    if Interrupted.received:
        raise Interrupted(Interrupted.received[0])


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("--simulation", required=True, metavar="FILE",
                        help="simulated events with particle-level and detector-level observables")
    parser.add_argument("--measured", required=True, metavar="FILE", help="events at detector level that are unfolded")
    parser.add_argument("--config", required=True, metavar="FILE",
                        help="JSON: observables, iterations, fakes, inefficiency, background, negative weights; paths in it are relative to its folder")
    parser.add_argument("--out-dir", required=True, help="new folder for the weights and the summary")
    parser.add_argument("--prior-weights", nargs="+", default=[], metavar="COLUMN", help="columns of --simulation, each an alternative prior")
    parser.add_argument("--threads", type=int, default=1, metavar="N", help="threads of the backend (default 1)")
    parser.add_argument("--max-weights-size", type=float, default=4.0, metavar="GB", help="largest size of weights.npz (default 4)")
    add_status_argument(parser)
    args = parser.parse_args(argv)
    Interrupted.received.clear()  # the record belongs to one run
    earlier = {name: signal.signal(name, interrupt) for name in (signal.SIGTERM, signal.SIGINT)}
    try:
        status, report = run(args)
    except Interrupted as exc:
        status, report = "incomplete", {"reason": f"ended by {exc}; nothing is written"}
    except Unfinished as exc:
        status, report = exc.status, exc.fields
    except table_reader.MissingDependency as exc:
        status, report = "missing-dependency", {"error": str(exc), "install": exc.install}
    except (ValueError, OSError) as exc:  # InputError, TableError and values that fit no rule
        status, report = "rejected", {"error": str(exc)}
    finally:
        for name, action in earlier.items():
            signal.signal(name, action)
        Interrupted.received.clear()
    print(json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False))
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())

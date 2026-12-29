#!/usr/bin/env python3
"""Search over trigger paths and offline cuts together, under rate and bandwidth budgets, with the values on events that did not choose.

Input (JSON, --input; file names are relative to its folder):
  {"problem_id": name, "note"?: text,
   "condition_bins": [{"id", "prescale_column", "wall_clock_s", "interval"?: [low, high], "input_rate_hz"?: for dead_time.rate "given"}],
   "condition_variable"?: {"name", "unit"}, needed with intervals and with a condition column,
   "prescale_columns": [{"id", "prescales": {path: NUMBER, an integer, 0 = off}, "budget"?: {"headroom", "rate_hz"?, "bandwidth_Bps"?}}],
   "prescale_model": independent-random | coherent,
   "budget_scope"?: each-condition-bin | time-average, needed when a prescale column has several condition bins,
   "dead_time": {"model": none | non-paralyzable | paralyzable, "tau_s", "minimum_live_fraction"?, "rate": after-prescales | before-prescales | given},
   "streams": {id: SIZE}, "paths": [{"id", "logic": LOGIC, "streams": [ids], "role"?: physics (default) | reference | unbiased | monitoring}],
   "menu": [paths] | CASES | {"gene": a subset gene}, "fixed_paths"?: [paths that every design keeps],
   "offline": [{"id", "logic": LOGIC, "plateau"?: see below}],
   "search_space": [{"name", "type": real | integer, "low", "high"} | {"name", "type": levels, "levels": [numbers]} |
                    {"name", "type": categorical, "options": [names]} | {"name", "type": subset, "options": [paths]}],
   "processes": [{"id", "kind": signal | background, "rate_per_live_second": {condition bin: number}, "paths"?: [paths that count; default: all of role physics]}],
   "samples": [{"id", "role": optimization | evaluation, "kind": rate | signal | background, "process": for signal and background,
                "condition_bin": id | [ids] | {"column": name of the condition column}, "origin": data | simulation | synthetic,
                "status": [artifact labels], "weight_column": name or null, "file" (.npz .csv .json .root, "tree") or "events": {column: [values]},
                "source_class", "live_time_s": for kind rate; "generated_weight"?: sum of weights before a skim, not below that of the file; "release_id"?}],
   "event_key"?: [integer columns that identify an event among all samples; add a dataset number if generators count from 1 again],
   "objective": {"figure_of_merit": asimov-significance | punzi | yield | efficiency-at-budget | evaluator, "punzi_a"?, "background_relative_uncertainty"?,
                 "aggregation"?: minimum | weighted | pareto, for several signals; "weights"?: {signal: number}, "evaluator"?: {"file", "sha256"}},
   "selection_rule": {"rule": best-figure-of-merit} | {"rule": smallest-use-within, "fraction": f}, with "scalar": minimum | weighted for pareto,
   "search": {"method": grid | nsga2 | knapsack | user-candidates, and "seed", "max_evaluations", "population"?, "stopping"?: {"generations", "minimum_gain"}
              for nsga2, "steps_per_budget"? for knapsack, "candidates": [{gene: value}] for user-candidates},
   "cross_fitting"?: {"folds", "seed", "minimum_effective_size"}, instead of evaluation samples,
   "flatness_step"?: step to a neighbour as a part of the range of a gene (default 0.05), "registration"?: {"ref", "sha256"} of the decision record}
  NUMBER: a number, {"gene": name}, or CASES. CASES: {"gene": categorical gene, "cases": {option: what it stands for}}; also for a variable, a
          list of paths and a SIZE, so that one gene can choose the path set, k, or the event content with its size and offline variable.
  LOGIC:  {"op": threshold, "variable", "comparison": > >= < <=, "value": NUMBER} | {"op": and | or, "terms": [LOGIC]} |
          {"op": k-of-n, "k": NUMBER, "terms": [LOGIC]} | {"op": coincidence-veto, "terms": [LOGIC], "veto": LOGIC}
  SIZE:   {"bytes": number} | {"column": name, "factor"?, "offset_bytes"?}
  plateau: {"threshold": NUMBER, "abscissa": offset | ratio, "curves": [{"bin", "points": [{"x", "efficiency"}]}], "analysis_range": [low, high],
          "trigger_variable", "delta_plateau"?: 0.01, "turn_on_applied"?: true, "shape_uncertainty" and "delta_plateau_reason", see plateau below}:
          the turn-on measured in the offline variable, at x = offline value - threshold, or offline value / threshold. For an offline cut that is
          one threshold.
A missing entry is an error. No text of the input is executed.

Method:
- Rate of a condition bin = sum(w P)/T: every event with its weight w and the probability P that the prescales keep it, from the decisions of all
  paths together: independent P = 1 - prod(1 - 1/d) over the fired paths, coherent P = max(1/d). Bandwidth: an event counts once per stream.
  Give w in Hz with live_time_s 1. Rates of paths are never added, efficiencies never multiplied.
- Live fraction f per condition bin from the input rate n of that bin: 1/(1 + n tau) or exp(-n tau); never at a mean rate. Budgets apply to the
  rate before dead time.
- Yield = sum_c eps_c f_c A_c t_c: eps_c = sum(w P offline)/sum(w), A_c the rate per unit of LIVE time, t_c the WALL-CLOCK time.
- Figures: Asimov significance (known background, or with its relative uncertainty); Punzi eps/(a/2 + sqrt(b)) and the efficiency eps, both relative
  to sum_c A_c t_c; the yield; a sum of values = efficiency-at-budget with the aggregation weighted. evaluator: a table of hep-statistics
  {"schema": "figure-table/1", "quantity", "better": larger | smaller, "status", "signal_yield", "background_yield", "figure": [rows by signal]},
  linear between its points and undefined outside. A figure without a value (no background, a negative yield) never wins.
- use = largest quantity/(budget (1 - headroom)); a design is feasible if use <= 1 and every plateau and live-fraction condition holds. There is no
  tolerance: a design exactly at its budget can be lost by rounding, which gives a warning, and one of two equal figures can win by rounding. Of
  designs with the same figure and use, one whose limits can be judged wins, then the one with the fewest paths.
- plateau, by rule TD5 of contracts/trigger_design.py: the cut lies inside analysis_range, every curve covers this whole range, and between the cut and
  the end of the range the efficiency is within delta_plateau of its largest value in analysis_range. Selected events beyond that end are not tested:
  add a cut there. The condition counts if an active physics path cuts on trigger_variable. With turn_on_applied every cut is allowed.
  turn_on_applied, or a delta_plateau above 0.01, which also needs a delta_plateau_reason, needs the relative shape_uncertainty: it lowers the signal
  yield in the figure if the cut does not keep the default 0.01. knapsack takes only cuts on the plateau of every path.
- Events that no design of the search space can accept are left out before the search; they stay in the sums of weights. The values do not change.
- grid: every combination, so it finds the best design of the space. nsga2: design_search_lib; without a real gene a design that is already known is
  replaced by a new one. The search and the front are for the combined figure and the use, with the aggregation pareto for the figure of each signal
  and the use; then converged also needs a population as large as the front. converged says that the front has stopped growing, not that the best
  design is found: compare seeds. For every method the front comes from all evaluated designs.
- knapsack: one subset gene, a yield or efficiency figure, no dead time from the menu. Dynamic program over budgets in steps, costs rounded up, so no
  budget is overfilled; with budget_scope each-condition-bin every condition bin has its own budget. The bound is the smaller one of the program with
  costs rounded down and of the relaxations to one budget. exact is stated only if the value reaches the bound. With too many budgets a greedy rule is
  used, and stated. If paths share events, values and costs do not add; then single costs are upper and marginal costs lower limits, so the choice
  stays feasible and the bound valid. No figure is above that of the menu with every path.
- Evaluation: the chosen design on the evaluation samples. Or cross-fitting, which tests the procedure and not the chosen design: the events are split
  at random into folds, equally many of every sample and bin in each; the yields of each fold with the design chosen on the others are added over the
  folds, and the figure comes from the sums. Budgets and minimum_live_fraction are judged on the mean over the folds; feasible is then "not-evaluated"
  or false. Copies of one event stay in one fold if event_key names them.
- Repeated rows inside a sample (equal in all digits that were read) give a warning without event_key: if they are copies of events, the uncertainties
  are too small.
- A limit is judged only with data: if a path is on and no rate event is kept in a condition bin, its budget and minimum_live_fraction (unless the
  dead-time rate is given, tau_s is 0 or the minimum is 0) have the verdict "unknown", within_constraints is "unknown" and feasible is not true.
  The search does not reject such a design: it counts with the rate 0, so it can be in the front and win. feasible_candidates leaves these designs
  out, candidates_without_rate_data counts them. If the limits of the chosen design cannot be judged on a sample, best_judged_design is the design that the rule
  takes from those that keep every limit with rate events of the search; it is not the chosen one. The evaluation sample does not decide, so there it
  can exceed a limit: the warning says so, and its evaluation has within_constraints false. budget_verdict is "none stated" without a budget and a minimum.
- Uncertainty of a figure, a rate and a bandwidth: first-order propagation event by event over all samples. What one event does to rate, live fraction
  and yields, in several condition bins or processes, is added before squaring: one entry with a list of bins, equal files or rows in the same order,
  or equal event_key. If all or no events of a sample pass, the spread is 0 but not the uncertainty: 1.84 events of the mean weight are then added,
  the 84 % limit at 0 observed. With generated_weight the lost events count as failed ones, with weights like those in the file. A rate sample
  without a kept event has the uncertainty "unknown", and its budget the verdict "unknown". optimism = figure on the optimization sample - figure on
  the evaluation sample; its uncertainty is the quadratic sum of both, the spread over repetitions of the study. uncertainty_for_this_design holds the
  evaluation part alone, for the optimism of the design at hand. The cross-fitted figure and its optimism have no uncertainty: it is always "unknown":
  the choice changes from sample to sample, and no rule tested on toys (bootstrap over the events with and without a correction, only stable choices)
  gives an error that holds when a budget decides between designs. Use a separate evaluation sample to get an error. The uncertainties in
  fold_results and limits are those of the held-out events with the designs of these folds held fixed. They are not the error of the procedure; do not
  combine them into figure_of_merit_uncertainty.
- The other designs of the front and the live fractions have no uncertainty of their own; the uncertainty of the chosen figure includes that of the live
  fractions.
- flatness: figures of designs one step away in one gene, relative to the chosen one, on the evaluation sample, with the paired uncertainty.
Every value from a sample that chose the design carries optimization_label "optimization-biased"; the block search, with its
hypervolume, comes from these samples too. A sample with the role measurement is refused.
The same events in both roles are refused, whatever the kinds and processes: equal files, a common event_key, or, without a key, rows in the columns
that both samples have that agree better than independent events do with a probability of 1e-4 for a whole input. This holds for any distribution, also
with repeated or rounded values: the counts of every row, or the same rows in the same order. Rows are compared as float32, and rounded to the decimals
of the file with fewer digits. About 30 equal pairs are needed for a proof. Fewer pairs that are equal in all digits, a probability up to 1e-2, and equal
sets of rows that prove nothing give a warning only; so do about 14 or more equal rows of float32 numbers, if the samples themselves repeat fewer.
Fewer equal float32 rows are not seen. Coarse values hide shared events: with 8 levels in one column half of the events can be shared unseen. Only
event_key is a proof: integers of at most 64 bits, in every file format. In one role, equal rows in another order are refused for one process; between
processes they give a warning.
Status labels are those of all inputs that enter a result, in every file, the most cautious one first. A yield also depends on the rate samples, by
the live fraction. A report and its files get failed or unvalidated from their own status. observed stays only if all these inputs are data;
unvalidated replaces validated-in-scope, which does not cover a new selection; provisional is added for simulated rates.

Output: one JSON report. --out DIR also writes pareto.json, cutflow.json (cutflow/1 of the chosen offline selection, with event tables up to 200,000
events; kind data for samples of origin data, which are separate from simulated ones; one status label for each sample, the most cautious, and all of
them in description), computational_run.json (its time is the start of the search) and trigger_design.json, a draft whose open leaves are in
unresolved_inputs. Files of an earlier run are removed from DIR at the start, if their hashes are those in its computational_run.json. If a file with
one of these names, or cutflow_*.csv, is not from a complete earlier run or was changed, the tool stops with exit code 2 and changes nothing.
The folder is checked again before the files are written, no file is written over another one, and at the end all of them must still be there. The
input and the samples that are read again for cutflow.json must have the same sha256 as before. If a check fails, the report is printed with status
rejected, error and status_of_the_search, the files that this run wrote are removed, except one that was changed meanwhile (a change of its mode
counts) or cannot be removed, which error names, and the exit code is 2. Use one folder for each run: a run
that starts after the end of another one removes its files, and one that starts while another one writes its last file can stop both.
A change of computational_run.json itself, or of spaces and line breaks in the draft, is not noticed. Nor is a change by another program during the
writing that keeps the size of a file and falls into the same tick of the clock (some milliseconds): use one folder for each run.
To complete the draft: before the search, write the decision record of the objective (category selection) and name it in registration; keep DIR and the
samples, one file for each role, inside --root. Afterwards replace every "unknown" by a value or a file, add exposure_record, online_inputs and robustness,
and remove the entries that are done from unresolved_inputs. After cross-fitting, optimism.uncertainty, flatness.value and figure_of_merit_uncertainty
have no value and stay "unknown", so the check below ends with exit code 3: a design that must pass it needs evaluation samples. Do not
change rates, prescales or paths by hand: change the input and search again. Then run contracts/trigger_design.py check --root PROJECT --artifacts DIR.
The draft has the source class of every column; if samples differ, it is simulation if one of them is simulated, and otherwise unknown.
Exit codes: 0 ok; 1 refused, no feasible design, or a budget is exceeded on the evaluation sample or in the cross-fitting; 2 bad input, or files cannot be
written; 3 uproot is missing, or a verdict or figure is unknown (status incomplete). Needs NumPy.
Usage: trigger_selection_optimize.py --input PROBLEM.json [--out DIR] [--root PROJECT] [--created TIME]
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
import datetime
import hashlib
import io
import itertools
import json
import math
import os
import random
import sys
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parent
PLUGIN = SCRIPTS.parents[2]
sys.dont_write_bytecode = True
for folder in (str(PLUGIN), str(SCRIPTS)):
    if folder not in sys.path:
        sys.path.insert(0, folder)
from contracts import CONTRACTS_VERSION  # noqa: E402
from contracts.identity import plugin_release  # noqa: E402
from contracts.trigger_design import ACCIDENTAL_FIELDS  # noqa: E402
from core import repro  # noqa: E402
from core.status import artifact_labels, exit_code  # noqa: E402
from design_search_lib import nsga2  # noqa: E402
from design_search_lib.hypervolume import dominates, hypervolume  # noqa: E402
from trigger_rate import InputError, JsonArgumentParser, Refusal, choice, distinct, fields, items, number, plain, report_head, run_tool, whole  # noqa: E402
from trigger_selection_lib.model import Problem, Space, closed_edge, column_value, decide, evaluate, fired_paths, kept_probability, combine, logic_variables, read_sample, identify_events  # noqa: E402

TOOL = "skills/hep-detector/scripts/trigger_selection_optimize.py"
BIASED = "optimization-biased"
MAX_GRID = 1_000_000          # combinations
MAX_CELLS = 4_100_000         # table of the dynamic program: 2000 steps for each of two budgets
MIN_STEPS = 50                # coarser steps are not better than the greedy rule
FEW_EFFECTIVE_EVENTS = 10.0   # Kish size below which a value is flagged
CONVERGED = 1e-3              # [Proposal] relative gain of the hypervolume over the last generations that counts as none
CONVERGENCE_GENERATIONS = 10
RATE_ERRORS = {"rate_hz": "rate_uncertainty_hz", "bandwidth_Bps": "bandwidth_uncertainty_Bps"}
MAX_TABLE_EVENTS = 200_000
CAUTION = ("failed", "illustrative", "synthetic", "asimov", "optimization-biased", "outside-validated-range", "component-unclosed", "provisional", "unvalidated", "preliminary", "user-supplied",
           "projection", "observed", "validated-in-scope")   # the most cautious label first
OUTPUT_NAMES = ("pareto.json", "cutflow.json", "computational_run.json", "trigger_design.json")
SMALL_POPULATION = 50
NO_UNCERTAINTY = ("the choice changes from sample to sample, and no rule tested on toys gives an error that holds when a budget decides between designs; "
                  "use a separate evaluation sample to get one")
UNSEEN_EVENTS = 1.841         # upper limit on a Poisson mean at 0 events, at the probability of one standard deviation: -ln(0.1587)
ROUNDING = 1e-12              # relative; the contracts take numbers this close as equal
SMALL_MARGIN = 2.0            # standard deviations below which a budget that holds is flagged
SEARCH_SETTINGS = {"population": 100, "p_crossover": 0.9, "eta_c": 15, "eta_m": 20}  # as in Deb's code; mutation 1/number of genes


def derived_labels(samples, others=(), status="ok") -> tuple:
    """(status labels of a result, the most cautious one first; remarks): the labels of all samples and other inputs that enter it, and of the run."""
    found, remarks = {v for s in samples for v in s.entry["status"]} | set(others), []
    if "validated-in-scope" in found:
        found.remove("validated-in-scope")
        found.add("unvalidated")
        remarks.append("the results carry unvalidated in place of validated-in-scope: the validation of the samples does not cover a new selection")
    foreign = sorted({s.entry["origin"] for s in samples} - {"data"} | found & {"synthetic", "asimov", "illustrative"})
    if "observed" in found and foreign:
        found = found - {"observed"} or {"unvalidated"}
        remarks.append(f"the label observed is left out of the results: they also use {' and '.join(foreign)} input")
    if any(s.entry.get("source_class") == "simulation" or s.entry["kind"] == "rate" and s.entry["origin"] == "simulation" for s in samples) and "provisional" not in found:
        found.add("provisional")
        remarks.append("the rates come from simulation: the label provisional is added")
    return sorted(artifact_labels(status, sorted(found)), key=CAUTION.index), remarks


# -------------------------------------------------------------------------------------------------------- search
class SearchStopped(Exception):
    """the hypervolume does not grow any more"""


class Record:
    """Every evaluated design of one search, and the front of the feasible ones."""

    def __init__(self, problem, events):
        self.problem, self.events = problem, events
        self.several = problem.objective.aggregation == "pareto"   # else the search is for the one combined figure
        self.axes = problem.objective.signals if self.several else ["figure_of_merit"]
        self.population = math.inf
        self.calls, self.results, self.front, self.history = 0, {}, [], []
        self.bound = None         # knapsack
        self.stopped = "every design evaluated"

    def look_at(self, design) -> dict:
        self.calls += 1
        key = self.problem.design_key(design)
        if key not in self.results:
            result = evaluate(self.problem, self.events, design)
            better = [self.problem.objective.goodness(f) for f in (result["figures"] if self.several else [result["figure"]])]
            result["objectives"] = [math.inf if v is None else -v for v in better] + [result["use"]]
            self.results[key] = result
            if result["violation"] == 0 and result["figure"] is not None:
                self.add_to_front(result)
        return self.results[key]

    def rank(self, result) -> tuple:
        """The order of designs with equal figure and use: one whose limits can be judged, then the one with the fewest paths, then the first one."""
        return keeps_limits(self.problem, result) is not True, len(result["bound"]["active"])

    def add_to_front(self, result) -> None:
        point = result["objectives"]
        if not any(dominates(old["objectives"], point) or old["objectives"] == point and self.rank(old) <= self.rank(result) for old in self.front):
            self.front = [old for old in self.front if old["objectives"] != point and not dominates(point, old["objectives"])] + [result]

    def reference_point(self) -> list:
        """Use 1, and half of the best figure on each axis (for a figure below 0, twice)."""
        best = [min(r["objectives"][k] for r in self.front) for k in range(len(self.axes))]
        return [v / 2 if v < 0 else 2 * v for v in best] + [1.0]

    def volume(self, front=None) -> float:
        return hypervolume([r["objectives"] for r in (self.front if front is None else front)], self.reference_point()) if self.front else 0.0

    def crowded(self) -> bool:
        """For several signals: the front has more designs than the population can hold; then it can stand still far from the best one."""
        return self.several and len(self.front) > self.population

    def end_generation(self, stopping) -> None:
        self.history.append((self.calls, self.front))
        if stopping and len(self.history) > stopping["generations"]:
            last = self.volume()
            if last > 0 and last - self.volume(self.history[-1 - stopping["generations"]][1]) < stopping["minimum_gain"] * last:
                raise SearchStopped

    def choose(self, designs=None, allowed=lambda result: True) -> dict | None:
        """The design that the declared rule takes from the allowed ones of the front, or of other designs."""
        good, rule = self.problem.objective.goodness, self.problem.rule
        designs = sorted(self.front if designs is None else designs, key=lambda r: (-good(r["figure"]), r["use"], self.rank(r)))
        first = next(filter(allowed, designs), None)
        if first is None or rule["rule"] != "smallest-use-within":
            return first
        best = good(first["figure"])
        least = rule["fraction"] * best if best > 0 else best / rule["fraction"]
        return next(filter(allowed, sorted((r for r in designs if good(r["figure"]) >= least), key=lambda r: (r["use"], -good(r["figure"]), self.rank(r)))))

    def summary(self) -> dict:
        results = self.results.values()
        states = [keeps_limits(self.problem, r) for r in results]
        report = {"evaluations": self.calls, "distinct_candidates": len(self.results), "feasible_candidates": states.count(True), "candidates_without_rate_data": states.count("unknown"),
                  "candidates_without_a_figure": sum(r["figure"] is None for r in results), "stopped": self.stopped, "front_designs": len(self.front)}
        if self.front:
            volumes = [{"generation": i, "evaluations": calls, "hypervolume": self.volume(front)} for i, (calls, front) in enumerate(self.history)]
            report["hypervolume"] = {"value": self.volume(), "axes": [*self.axes, "use"], "reference_point": [*(-v for v in self.reference_point()[:-1]), 1.0]}
            if volumes:
                first = volumes[max(0, len(volumes) - 1 - CONVERGENCE_GENERATIONS)]["hypervolume"]
                gain = 1.0 - first / volumes[-1]["hypervolume"] if volumes[-1]["hypervolume"] > 0 else 1.0
                report["hypervolume"].update(history=volumes, gain_of_last_generations=gain, generations_compared=CONVERGENCE_GENERATIONS,
                                             converged=len(volumes) > CONVERGENCE_GENERATIONS and gain < CONVERGED and not self.crowded())
        if self.bound:
            report["knapsack"] = self.bound
        return report


def read_search(doc, problem) -> dict:
    method = choice(doc.get("method") if isinstance(doc, dict) else None, "search.method", ("grid", "nsga2", "knapsack", "user-candidates"))
    required, optional = {"grid": ((), ()), "nsga2": (("seed", "max_evaluations"), ("population", "stopping")), "knapsack": ((), ("steps_per_budget",)),
                          "user-candidates": (("candidates",), ())}[method]
    fields(doc, "search", ("method", *required), optional)
    settings = dict(doc)
    genes = problem.space.genes
    if method == "nsga2":
        if not genes:
            raise InputError("search_space: nsga2 needs a gene")
        whole(doc["seed"], "search.seed")
        settings["population"] = whole(doc.get("population", SEARCH_SETTINGS["population"]), "search.population", low=4)
        whole(doc["max_evaluations"], "search.max_evaluations", low=settings["population"])
        if "stopping" in doc:
            fields(doc["stopping"], "search.stopping", ("generations", "minimum_gain"))
            whole(doc["stopping"]["generations"], "search.stopping.generations", low=1)
            number(doc["stopping"]["minimum_gain"], "search.stopping.minimum_gain", above=0)
    elif method == "grid":
        settings["values"] = [g.every_value() for g in genes]
        if math.prod(map(len, settings["values"])) > MAX_GRID:
            raise InputError(f"search_space: the grid has more than {MAX_GRID} designs; use nsga2, or fewer levels")
    elif method == "user-candidates":
        settings["candidates"] = []
        for i, candidate in enumerate(items(doc["candidates"], "search.candidates")):
            fields(candidate, f"search.candidates[{i}]", problem.space.by_name)
            settings["candidates"].append({g.name: g.read_value(candidate[g.name], f"search.candidates[{i}].{g.name}") for g in genes})
    else:
        check_knapsack(problem)
        if "steps_per_budget" in doc:
            whole(doc["steps_per_budget"], "search.steps_per_budget", low=1)
    return settings


def search(problem, events, settings) -> Record:
    record = Record(problem, events)
    if settings["method"] == "nsga2":
        run_nsga2(record, settings)
    elif settings["method"] == "knapsack":
        run_knapsack(record, settings.get("steps_per_budget"))
    else:
        names = [g.name for g in problem.space.genes]
        for design in settings["candidates"] if "candidates" in settings else (dict(zip(names, v, strict=True)) for v in itertools.product(*settings["values"])):
            record.look_at(design)
    return record


def run_nsga2(record, settings) -> None:
    genes = [g.library_genes() for g in record.problem.space.genes]
    flat = [g for part in genes for g in part]
    ends = list(itertools.accumulate(map(len, genes), initial=0))

    def design_of(genome) -> dict:
        return {g.name: g.decode(genome[a:b]) for g, a, b in zip(record.problem.space.genes, ends, ends[1:], strict=False)}

    def evaluate_genome(genome) -> nsga2.Individual:
        result = record.look_at(design_of(genome))
        # a design without a figure is worse than any one that breaks a budget
        return nsga2.Individual(list(genome), result["objectives"], result["violation"] + (1e9 if result["figure"] is None else 0.0))
    generator = random.Random(f"first population {settings['seed']}")
    finite = all(g["type"] != "real" for g in flat)

    def without_repeats(genome) -> list:
        """In a finite space a population soon breeds only designs that it knows; then random genes are drawn anew until the design is a new one."""
        genome, tries = list(genome), 0
        while finite and tries < 100 and record.problem.design_key(design_of(genome)) in record.results:
            place, tries = generator.randrange(len(flat)), tries + 1
            genome[place] = nsga2.from_unit([flat[place]], [generator.random()])[0]
        return genome
    first = [nsga2.from_unit(flat, [generator.random() for _ in flat]) for _ in range(settings["population"])]
    record.population = settings["population"]
    options = {**SEARCH_SETTINGS, "population": settings["population"], "seed": settings["seed"], "p_mutation": 1.0 / len(flat), "generations": 10 ** 9}
    try:
        nsga2.run(flat, first, evaluate_genome, without_repeats, lambda population: 0.0, options, settings["max_evaluations"],
                  lambda *_: record.end_generation(settings.get("stopping")))
        record.stopped = "budget of evaluations"
    except SearchStopped:
        record.stopped = "hypervolume"


# ------------------------------------------------------------------------------------------------------ knapsack
def check_knapsack(problem) -> None:
    genes, objective = problem.space.genes, problem.objective
    if len(genes) != 1 or genes[0].type != "subset" or problem.menu != {"gene": genes[0].name}:
        raise InputError("search_space: knapsack needs one subset gene, and the menu that it chooses; use nsga2 for other genes")
    if objective.kind not in ("yield", "efficiency-at-budget") or objective.aggregation not in ("single", "weighted"):
        raise InputError("objective: knapsack needs a yield or an efficiency, of one signal or weighted: other figures do not add over the paths; use nsga2")
    if problem.dead_time["model"] != "none" and problem.dead_time["rate"] != "given":
        raise InputError("dead_time: knapsack cannot treat a live fraction that depends on the chosen paths; use nsga2")


def one_budget_bound(cost, value) -> float:
    """Best value if one budget (capacity 1) counted alone and paths could be split."""
    order = np.argsort(-value / np.maximum(cost, 1e-300), kind="stable")
    room = total = 0.0
    for i in order:
        share = min(1.0, (1.0 - room) / cost[i]) if cost[i] > 0 else 1.0
        room, total = room + share * cost[i], total + share * value[i]
        if share < 1.0:
            break
    return float(total)


def dynamic_program(units, value, steps) -> tuple:
    """(best value for every filling of the budgets, function that gives the paths of one filling); units: whole cost of each path per budget."""
    table, taken = np.zeros((steps + 1,) * units.shape[1]), []
    for cost, gain in zip(units.tolist(), value.tolist(), strict=True):
        better = np.zeros(table.shape, bool)
        if max(cost) <= steps:
            above, below = tuple(slice(c, None) for c in cost), tuple(slice(0, steps + 1 - c) for c in cost)
            added = table[below] + gain
            better[above] = added > table[above]
            table[above] = np.maximum(added, table[above])
        taken.append(better)

    def paths_of(level) -> list:
        place, chosen = [level] * units.shape[1], []
        for i in reversed(range(len(taken))):
            if taken[i][tuple(place)]:
                chosen.append(i)
                place = [p - c for p, c in zip(place, units[i].tolist(), strict=True)]
        return chosen
    return table, paths_of


def run_knapsack(record, steps) -> None:
    problem = record.problem
    if any(np.any(events.weight < 0) for (kind, _), events in record.events.items() if kind in problem.objective.signals):
        raise Refusal("knapsack: negative signal weights, so the value of a menu can fall when a path is added; use nsga2")
    gene = problem.space.genes[0]
    options = gene.values

    def look(chosen) -> dict:
        return record.look_at({gene.name: tuple(p for i, p in enumerate(options) if i in chosen)})
    everything = set(range(len(options)))
    empty, full = look(set()), look(everything)
    if full["plateau_shortfall"] or full["signal_factor"] != 1.0:
        raise Refusal("knapsack: an offline cut is not on the plateau of every path, so the paths cannot be judged one by one; use nsga2, or move the cut")
    alone, without = [look({i}) for i in everything], [look(everything - {i}) for i in everything]
    if empty["violation"] > 0:
        record.stopped = "the fixed paths alone break a budget"
        return
    limits = [(q, c, b) for q, c in empty["uses"] for b in (problem.members[c] if problem.scope == "each-condition-bin" else [None])]

    def uses(result) -> np.ndarray:
        """Used part of every limit; a limit for each condition bin is one for each bin, because the largest rate of a column does not add."""
        allowed = {c: 1.0 - problem.columns[c]["budget"]["headroom"] for c in problem.columns}
        return np.array([result["uses"][q, c] if b is None else result["bins"][b][q] / (problem.columns[c]["budget"][q] * allowed[c]) for q, c, b in limits])
    room = 1.0 - uses(empty)
    most = np.array([uses(r) - uses(empty) for r in alone]).reshape(len(options), len(limits))
    least = np.array([uses(full) - uses(r) for r in without]).reshape(most.shape)
    value = np.array([r["figure"] - empty["figure"] for r in alone])
    last_value = np.array([full["figure"] - r["figure"] for r in without])
    scale = uses(full)
    adds = bool(np.all(most - least <= 1e-10 * scale) and np.all(value - last_value <= 1e-10 * full["figure"]))
    least = most if adds else np.maximum(least - 1e-12 * scale, 0.0)
    useful = np.flatnonzero(value > 0)
    binding = [k for k in range(len(limits)) if room[k] <= 0 or most[useful, k].sum() > room[k]]  # the others hold with every path
    with np.errstate(divide="ignore", invalid="ignore"):
        most, least = (np.where(c > 0, c / room, 0.0)[np.ix_(useful, binding)] for c in (most, least))
    # a limit that costs no more than another one for any path cannot decide
    keep = [k for k in range(len(binding)) if not any(np.all(most[:, k] <= most[:, j]) and np.all(least[:, k] <= least[:, j])
            and (j < k or np.any(most[:, k] < most[:, j]) or np.any(least[:, k] < least[:, j])) for j in range(len(binding)) if j != k)]
    binding, most, least = [binding[k] for k in keep], most[:, keep], least[:, keep]
    value = value[useful]
    solver, bounds = "dynamic program", [value.sum(), full["figure"] - empty["figure"]] + [one_budget_bound(least[:, k], value) for k in range(len(binding))]
    if binding:
        cells = min(MAX_CELLS, 8 * 10 ** 8 // max(1, useful.size))
        finest = min(20_000, int(cells ** (1.0 / len(binding)) + 1e-9) - 1)
        steps = min(steps or finest, finest)
        solver = "dynamic program" if finest >= MIN_STEPS else "greedy"
    if not binding:
        look(set(useful.tolist()))
        steps = None
    elif solver == "greedy":
        steps = None
        for order in (value / most.max(axis=1).clip(1e-300), value / most.sum(axis=1).clip(1e-300), value):
            used, chosen = np.zeros(len(binding)), set()
            for i in np.argsort(-order, kind="stable"):
                if np.all(used + most[i] <= 1.0):
                    used += most[i]
                    chosen.add(int(useful[i]))
                    look(chosen)
    else:
        _, paths_of = dynamic_program(np.ceil(np.minimum(most, 2.0) * steps).astype(int), value, steps)
        for level in range(0, steps + 1, max(1, steps // 1000)):
            look({int(useful[i]) for i in paths_of(level)})
        look({int(useful[i]) for i in paths_of(steps)})
        table, paths_of = dynamic_program(np.floor(np.minimum(least, 2.0) * steps * (1.0 - 1e-12)).astype(int), value, steps)
        bounds.append(float(table[(-1,) * len(binding)]))
        look({int(useful[i]) for i in paths_of(steps)})
    best = max(record.front, key=lambda r: r["figure"])
    for i in np.argsort(-value, kind="stable"):  # a path that still fits, when paths share events or steps are coarse
        chosen = {options.index(p) for p in best["design"][gene.name]} | {int(useful[i])}
        trial = look(chosen)
        best = trial if trial["violation"] == 0 and trial["figure"] > best["figure"] else best
    tried = set()
    while (menu := record.choose())["design"][gene.name] not in tried:    # leaves out the paths that add nothing; add_to_front keeps the smaller one of two equal menus
        tried.add(menu["design"][gene.name])
        chosen = {options.index(p) for p in menu["design"][gene.name]}
        for i in sorted(chosen):
            trial = look(chosen - {i})
            if trial["figure"] >= menu["figure"] and (keeps_limits(problem, trial) is True or keeps_limits(problem, menu) is not True):   # what can be judged stays so
                chosen.remove(i)
    best = max(record.front, key=lambda r: r["figure"])
    bound = empty["figure"] + min(bounds)
    if bound <= best["figure"] * (1.0 + 1e-12):  # equal up to rounding
        bound = best["figure"]
    record.stopped = solver
    record.bound = {"solver": solver, "budgets_that_bind": [f"{q}, column {c}" + (f", condition bin {b}" if b and len(problem.members[c]) > 1 else "") for k in binding for q, c, b in [limits[k]]], "steps_per_budget": steps, "paths_add": adds,
                    "optimization_label": BIASED, "value": best["figure"], "upper_bound": bound, "gap": (bound - best["figure"]) / bound if bound > 0 else 0.0, "exact": bool(bound == best["figure"])}


# -------------------------------------------------------------------------------------------- uncertainties
class Spread:
    """First-order influence of every event on the results of one design; what one event does in several places is added before squaring."""

    def __init__(self, problem, events, result):
        self.problem, self.events, self.result = problem, events, result
        self.numbers = {id(s): s.ids for s in events.values()}
        self.count = 1 + max(int(n.max(initial=-1)) for n in self.numbers.values())
        self.skims = list(dict.fromkeys(self.skim(s) for s in events.values() if s.skimmed))
        bound = result["bound"]
        self.kept = {}            # (process or "rate", bin): kept probability of each reachable event
        for (kind, name), source in events.items():
            column = problem.bins[name]["column"]
            known: dict = {}
            names = bound["active"] if kind == "rate" else problem.processes[kind]["paths"]
            masks, shares = fired_paths(bound, names, column, source.columns, known)
            kept = kept_probability(masks, shares, problem.model)
            kept = np.zeros(source.reached) if kept is None else kept.astype(float)
            if kind != "rate":
                for cut in bound["offline"]:
                    kept = kept * decide(cut, source.columns, known)
            elif problem.dead_time["rate"] == "before-prescales":
                self.kept["raw", name] = combine("or", masks, None).astype(float) if masks else np.zeros(source.reached)
            self.kept[kind, name] = kept

    @staticmethod
    def skim(source) -> tuple:
        """The same for two sets that hold the same events."""
        return source.ids.size, int(source.ids.min(initial=0)), source.total

    def contributions(self, kind, name) -> np.ndarray:
        source = self.events[kind, name]
        return source.weight[:source.reached] * self.kept[kind, name]

    def is_on(self, physics_process, name) -> bool:
        """Whether the design can accept events of a process at all."""
        shares = self.result["bound"]["shares"][self.problem.bins[name]["column"]]
        return any(shares.get(p) for p in self.problem.processes[physics_process]["paths"])

    def effective_events(self, kind, name) -> float:
        u = self.contributions(kind, name)
        squares = float(u @ u)
        return float(u.sum()) ** 2 / squares if squares > 0 else 0.0

    def by_event(self, source, values, first=0) -> np.ndarray:
        """Values of consecutive entries of a source, from the entry first on, summed for each event of the role."""
        return np.bincount(self.numbers[id(source)][first:first + values.size], values, self.count)

    def rate_uncertainty(self, names, quantity) -> float:
        """Uncertainty of the rate or bandwidth, averaged over the time of some condition bins of one prescale column."""
        clock, total = {b: self.problem.bins[b]["wall_clock_s"] for b in names}, 0.0
        for name in names:
            source, part = self.events["rate", name], self.contributions("rate", name)
            if quantity == "bandwidth_Bps":
                bound, column, known, part = self.result["bound"], self.problem.bins[name]["column"], {}, np.zeros(source.reached)
                for stream, size in bound["sizes"].items():
                    writers = [p for p in bound["active"] if stream in self.problem.paths[p]["streams"]]
                    share = kept_probability(*fired_paths(bound, writers, column, source.columns, known), self.problem.model)
                    if share is not None:
                        part += source.weight_times_size(size) * share
            total = total + self.by_event(source, part * source.scale * clock[name] / math.fsum(clock.values()))
        return math.sqrt(float(total @ total))

    def unseen(self, source, share) -> float:
        """Weight that can be missed when no event of a kind was seen: the 84 % upper limit on a Poisson mean at 0 events, times the mean weight."""
        total = abs(float(source.weight.sum()))
        return UNSEEN_EVENTS * share * float(source.weight @ source.weight) / total if total else math.nan

    def influence(self, gradient) -> tuple:
        """(change of a result by each event of the role and, for each skimmed set, by one standard deviation of the number of its events that are not in
        the file; uncertainty from kinds of events that the sample does not show); gradient: derivative of the result by the yield of each process. A sample of which all or no events pass has no spread, but its efficiency is not exactly 1 or 0."""
        total, missed, dead_time, dropped = np.zeros(self.count), {}, self.problem.dead_time, dict.fromkeys(self.skims, 0.0)
        for name, entry in self.result["bins"].items():
            live, by_rate, shares = entry["live_fraction"], 0.0, self.result["bound"]["shares"][self.problem.bins[name]["column"]]
            for physics_process, slope in gradient.items():
                expected, eff = self.problem.processes[physics_process]["expected"][name], self.result["efficiencies"][physics_process].get(name)
                if eff is None or slope == 0 or not self.is_on(physics_process, name):
                    continue
                source = self.events[physics_process, name]
                factor = slope * expected * live / source.total
                center = eff if source.skimmed else eff * source.total / (float(source.weight.sum()) or 1.0)
                if source.skimmed:
                    dropped[self.skim(source)] -= factor * center * math.sqrt(math.prod(source.left_out()))
                passed, lost = source.weight[:source.reached] * (self.kept[physics_process, name] - center), -center * source.weight[source.reached:]
                total += self.by_event(source, factor * passed) + self.by_event(source, factor * lost, source.reached)
                if float(passed @ passed + lost @ lost) <= 1e-20 * float(source.weight @ source.weight):
                    largest = center or max(shares.get(p, 0.0) for p in self.problem.processes[physics_process]["paths"])
                    missed[id(source)] = missed.get(id(source), 0.0) + abs(factor) * self.unseen(source, largest)
                by_rate += slope * expected * eff
            if dead_time["model"] != "none" and dead_time["rate"] != "given" and by_rate:
                slope = -by_rate * dead_time["tau_s"] * live ** (2 if dead_time["model"] == "non-paralyzable" else 1)
                source = self.events["rate", name]
                kept = self.kept["raw" if dead_time["rate"] == "before-prescales" else "rate", name]
                total += self.by_event(source, slope * source.scale * source.weight[:source.reached] * kept)
                if not kept.any():
                    missed[id(source)] = missed.get(id(source), 0.0) + abs(slope) * source.scale * self.unseen(source, max(shares.values(), default=0.0))
        return np.concatenate([total, list(dropped.values())]) if dropped else total, math.sqrt(math.fsum(v ** 2 for v in missed.values()))

    def figure_influence(self) -> tuple | None:
        """Influence on the figure of merit; None if it has no first-order uncertainty here."""
        for physics_process, bins in self.result["efficiencies"].items():
            on = {id(self.events[physics_process, b]): self.events[physics_process, b].weight for b in bins if self.is_on(physics_process, b)}
            if on and sum(np.count_nonzero(w) for w in on.values()) < 2:
                return None
        yields = self.result["yields"]
        slopes = figure_gradient(self.problem.objective, yields, self.result["signal_factor"], {p: size_of(self.influence({p: 1.0})) for p, v in yields.items() if not v})
        return None if slopes is None else self.influence(slopes)


def figure_gradient(objective, yields, factor, spread) -> dict | None:
    """Derivative of the figure of merit by each yield; spread: uncertainty of the yields that are 0, over which the figure is not linear."""
    center, gradient = objective.combined(objective.figures(yields, factor)), {}
    for physics_process, value in yields.items():
        step = 1e-5 * abs(value) if value else spread[physics_process]
        if step is None:
            return None
        if step == 0:                 # no path is on
            gradient[physics_process] = 0.0
            continue
        up, down = (objective.combined(objective.figures({**yields, physics_process: value + sign * step}, factor)) for sign in (1, -1))
        if center is None or up is None and down is None:
            return None
        gradient[physics_process] = (up - down) / (2 * step) if None not in (up, down) else (up - center) / step if down is None else (center - down) / step
    return gradient


def size_of(influence) -> float | None:
    """Standard deviation from an influence; None if it is not known."""
    size = math.nan if influence is None else math.hypot(math.sqrt(float(influence[0] @ influence[0])), influence[1])
    return None if math.isnan(size) else size


def unknown(value):
    return "unknown" if value is None else value


# --------------------------------------------------------------------------------------------------- reporting
def public_design(design) -> dict:
    return {k: list(v) if isinstance(v, tuple) else v for k, v in design.items()}


def describe(problem, result, role) -> dict:
    """The report of a design on one sample."""
    objective = problem.objective
    report = {"design": public_design(result["design"]), "sample_role": role, "figure_of_merit": unknown(result["figure"])}
    if role == "optimization":
        report["optimization_label"] = BIASED
    if len(objective.signals) > 1:
        report["figures"] = {p: unknown(f) for p, f in zip(objective.signals, result["figures"], strict=True)}
    report.update(use=result["use"], within_constraints=keeps_limits(problem, result), yields=dict(result["yields"]), columns=[])
    if result["signal_factor"] != 1.0:
        report["signal_factor_from_turn_on_shape"] = result["signal_factor"]
    if result["plateau_shortfall"]:
        report["plateau_shortfall"] = result["plateau_shortfall"]
    for name in problem.columns:
        report["columns"].append({"column": name, "rate_hz": column_value(problem, result["bins"], name, "rate_hz"), "bandwidth_Bps": column_value(problem, result["bins"], name, "bandwidth_Bps"),
                                  "condition_bins": [{"id": b, **result["bins"][b]} for b in problem.members[name]]})
    return report


def is_on(bound, problem, name) -> bool:
    """Whether any path is on in a condition bin; if not, its rate is 0 for certain."""
    return any(bound["shares"][problem.bins[name]["column"]].values())


def unseen_bins(problem, result) -> set:
    """Condition bins with a path that is on and no kept event of the rate sample: the rate is only known to be small."""
    return {b for b, e in result["bins"].items() if e["rate_hz"] == 0 and is_on(result["bound"], problem, b)}


def judge_limits(problem, bins, unseen) -> dict:
    """The one verdict on every stated limit, for the values of the condition bins of a design or of a mean over designs: {(quantity, prescale column) or
    "live_fraction": exceeded, unknown or holds}. unseen: the bins whose rate is only known to be small."""
    def verdict(exceeded, blind) -> str:
        return "exceeded" if exceeded else "unknown" if blind else "holds"
    found = {(q, name): verdict(column_value(problem, bins, name, q) / (column["budget"][q] * (1.0 - column["budget"]["headroom"])) > 1.0, unseen & set(problem.members[name]))
             for name, column in problem.columns.items() for q in RATE_ERRORS if q in column["budget"]}
    if problem.minimum_live is not None:
        needs_rate = problem.dead_time["rate"] != "given" and problem.dead_time["tau_s"] > 0 and problem.minimum_live > 0     # else it is the same for every rate
        found["live_fraction"] = verdict(min(e["live_fraction"] for e in bins.values()) < problem.minimum_live, needs_rate and unseen)
    return found


def together(verdicts) -> str:
    return next((v for v in ("exceeded", "unknown", "holds") if v in verdicts), "none stated")


def keeps_limits(problem, result) -> bool | str:
    """Whether a design keeps every budget and condition: False, "unknown" or True. Everything that says so about a design uses this."""
    return False if result["violation"] else "unknown" if together(judge_limits(problem, result["bins"], unseen_bins(problem, result)).values()) == "unknown" else True


def report_live_fraction(problem, bins, verdicts) -> dict:
    """The lowest live fraction against its minimum; {} if none is stated."""
    if problem.minimum_live is None:
        return {}
    lowest = min(bins, key=lambda b: bins[b]["live_fraction"])
    value = bins[lowest]["live_fraction"]
    return {"live_fraction": {"value": value, "condition_bin": lowest, "minimum": problem.minimum_live, "margin": value - problem.minimum_live, "verdict": verdicts["live_fraction"]}}


def verdict_of(report) -> str:
    """The verdict on the budgets and on the live fraction of a described design together."""
    return together([q["verdict"] for c in report["columns"] for q in c["budget"].values()] + [report[k]["verdict"] for k in ("live_fraction",) if k in report])


def describe_fully(problem, events, result, role) -> tuple:
    """(report with margins and uncertainties, influence of the events on the figure)."""
    report, spread = describe(problem, result, role), Spread(problem, events, result)
    influence = spread.figure_influence()
    report["figure_of_merit_uncertainty"] = unknown(size_of(influence))
    report["yield_uncertainties"] = {p: unknown(size_of(spread.influence({p: 1.0}))) for p in problem.processes}
    report["effective_events"] = {p: {b: spread.effective_events(p, b) for b in result["efficiencies"][p] if spread.is_on(p, b)} for p in problem.processes}
    unknown_rates = unseen_bins(problem, result)
    verdicts = judge_limits(problem, result["bins"], unknown_rates)
    report.update(report_live_fraction(problem, result["bins"], verdicts))
    for column in report["columns"]:
        members = problem.members[column["column"]]
        for entry in column["condition_bins"]:
            entry["effective_rate_events"] = spread.effective_events("rate", entry["id"])
            for quantity, error in RATE_ERRORS.items():
                entry[error] = "unknown" if entry["id"] in unknown_rates else spread.rate_uncertainty([entry["id"]], quantity)
        column["budget"] = {}
        budget = problem.columns[column["column"]]["budget"]
        for quantity, error in RATE_ERRORS.items():
            if problem.scope == "each-condition-bin":
                sigma = max(column["condition_bins"], key=lambda e: e[quantity])[error]
            else:
                sigma = "unknown" if any(e[error] == "unknown" for e in column["condition_bins"]) else spread.rate_uncertainty(members, quantity)
            column[error] = sigma
            if quantity not in budget:
                continue
            allowed, value = budget[quantity] * (1.0 - budget["headroom"]), column[quantity]
            column["budget"][quantity] = {"limit": budget[quantity], "headroom": budget["headroom"], "allowed": allowed, "value": value, "uncertainty": sigma, "margin": allowed - value,
                                          "margin_in_uncertainties": (allowed - value) / sigma if sigma not in ("unknown", 0.0) else "unknown",
                                          "verdict": verdicts[quantity, column["column"]]}
    budgets = together([v for k, v in verdicts.items() if k != "live_fraction"])
    report["budgets"] = "hold" if budgets == "holds" else budgets
    return report, influence


def flatness(problem, events, chosen, influence) -> dict:
    """Figures one step away from the chosen design in one gene, on the evaluation sample."""
    center, rows = chosen["figure"], []
    for gene in problem.space.genes:
        for value in gene.neighbours(chosen["design"][gene.name], problem.flatness_step):
            result = evaluate(problem, events, {**chosen["design"], gene.name: value})
            row = {"gene": gene.name, "value": list(value) if isinstance(value, tuple) else value, "figure_of_merit": unknown(result["figure"]), "use": result["use"],
                   "within_constraints": keeps_limits(problem, result), "relative_figure": "unknown", "relative_uncertainty": "unknown"}
            if result["figure"] is not None and center:
                row["relative_figure"] = result["figure"] / center
                other = Spread(problem, events, result).figure_influence()
                if other is not None and influence is not None:
                    back = result["figure"] / center
                    row["relative_uncertainty"] = unknown(size_of(((other[0] - back * influence[0]) / center, math.hypot(other[1], back * influence[1]) / center)))
            rows.append(row)
    known = [abs(r["relative_figure"] - 1.0) for r in rows if r["relative_figure"] != "unknown"]
    return {"sample_role": "evaluation", "step": problem.flatness_step, "neighbours": rows, "largest_relative_change": max(known, default="unknown"), "neighbours_without_a_figure": len(rows) - len(known)}


def changed_events(events, change) -> dict:
    """The event sets after a change; a set that several bins share stays shared."""
    changed = {id(source): source for source in events.values()}
    changed = {key: change(source) for key, source in changed.items()}
    return {key: changed[id(source)] for key, source in events.items()}


def balanced_folds(events, count, generator) -> np.ndarray:
    """The fold of each event of the role: random, independent of the values, and equally many of every sample and condition bin in each fold."""
    fold = np.full(1 + max(int(s.ids.max(initial=-1)) for s in events.values()), -1)
    for source in {id(s): s for s in events.values()}.values():
        unassigned = np.unique(source.ids[fold[source.ids] < 0])
        fold[generator.permutation(unassigned)] = generator.permutation(count)[np.arange(unassigned.size) % count]
    return fold


def cross_fit(problem, events, settings, count, generator) -> dict:
    """Each fold with the design chosen on the others. Folds with the same design are evaluated together, and the yields of all held-out events are
    added before the figure is computed, so equal designs in every fold give the figure of the whole sample."""
    fold, chosen, objective = balanced_folds(events, count, generator), {}, problem.objective
    for k in range(count):
        training = changed_events(events, lambda source, k=k: source.part(fold[source.ids] != k, 1.0 - 1.0 / count))
        empty = [kind for (kind, _), s in training.items() if kind != "rate" and not s.total > 0]
        if empty:
            return {"figure": None, "reason": f"without fold {k} no events of {empty[0]} are left"}
        best = search(problem, training, settings).choose()
        if best is None:
            return {"figure": None, "reason": f"no feasible design without fold {k}"}
        chosen.setdefault(problem.design_key(best["design"]), (best["design"], []))[1].append(k)

    def held_out(folds) -> dict:
        return changed_events(events, lambda source: source.part(np.isin(fold[source.ids], folds), len(folds) / count, normalized=False))
    groups = []
    for design, folds in chosen.values():
        held = held_out(folds)
        groups.append({"folds": folds, "share": len(folds) / count, "events": held, "result": evaluate(problem, held, design)})
    yields = {p: math.fsum(g["share"] * g["result"]["yields"][p] * (g["result"]["signal_factor"] if p in objective.signals else 1.0) for g in groups) for p in problem.processes}
    figure = objective.combined(objective.figures(yields))
    return {"figure": figure, "yields": yields, "groups": groups, "held_out": held_out, **({"reason": "the figure has no value on the held-out events"} if figure is None else {})}


def report_cross_fit(problem, events, settings, plan, same_sample) -> dict:
    """The cross-fitting of a search; same_sample: figure of its choice on all events."""
    count = plan["folds"]
    fitted = cross_fit(problem, events, settings, count, np.random.default_rng([plan["seed"], 0]))
    rows, sizes = [], []
    for group in fitted.get("groups", ()):
        for k in group["folds"]:
            held = fitted["held_out"]([k])
            result = evaluate(problem, held, group["result"]["design"])
            rows.append({"fold": k, **describe_fully(problem, held, result, "evaluation")[0]})
            spread = Spread(problem, held, result)
            sizes += [(spread.effective_events(kind, name), f"{kind}, {name}, fold {k}") for kind, name in held
                      if (spread.is_on(kind, name) if kind != "rate" else is_on(result["bound"], problem, name))]
    size, place = min(sizes, default=(0.0, "none"))
    out = {"folds": count, "seed": plan["seed"], "figure_of_merit": unknown(fitted["figure"]), "minimum_effective_size": plan["minimum_effective_size"],
           "smallest_effective_size": size, "smallest_effective_size_of": place, "large_enough": size >= plan["minimum_effective_size"], "distinct_designs": len(fitted.get("groups", ())),
           "fold_results": sorted(rows, key=lambda r: r["fold"]), "figure_of_merit_uncertainty": "unknown", "optimism": "unknown",
           "optimism_uncertainty": "unknown", "reason_for_no_uncertainty": NO_UNCERTAINTY, "limits": judge_folds(problem, fitted.get("groups", ()))}
    if "reason" in fitted:
        out["reason"] = fitted["reason"]
    else:
        out["optimism"] = same_sample - fitted["figure"]
    return out


def judge_folds(problem, groups) -> dict:
    """Every budgeted quantity and the live fraction on the held-out events, as the mean over the designs of the folds, against its limit."""
    if not groups:
        return {}
    spreads = [(g["share"], g["result"]["bins"], Spread(problem, g["events"], g["result"])) for g in groups]
    mean = {b: {k: math.fsum(share * bins[b][k] for share, bins, _ in spreads) for k in (*RATE_ERRORS, "live_fraction")} for b in problem.bins}
    unseen = {b for b in problem.bins if mean[b]["rate_hz"] == 0 and any(is_on(g["result"]["bound"], problem, b) for g in groups)}
    verdicts, found = judge_limits(problem, mean, unseen), {}
    for name, column in problem.columns.items():
        members, budget = problem.members[name], column["budget"]
        for quantity in (q for q in RATE_ERRORS if q in budget):
            value, allowed = column_value(problem, mean, name, quantity), budget[quantity] * (1.0 - budget["headroom"])
            judged = [max(members, key=lambda b, quantity=quantity: mean[b][quantity])] if problem.scope == "each-condition-bin" else members
            sigma = "unknown" if unseen & set(members) else math.hypot(*(share * s.rate_uncertainty(judged, quantity) for share, _, s in spreads))
            found[f"{quantity}, column {name}"] = {"value": value, "uncertainty": sigma, "allowed": allowed, "margin": allowed - value, "verdict": verdicts[quantity, name]}
    return {**found, **report_live_fraction(problem, mean, verdicts)}


def read_events(doc, problem, base) -> tuple:
    """({role: {(process or "rate", bin): EventSet}}, samples, warnings)."""
    entries = items(doc["samples"], "samples")
    roles = {s.get("role") for s in entries if isinstance(s, dict)}
    if "measurement" not in roles and "optimization" not in roles:
        raise InputError("samples: samples with the role optimization are needed")
    if "evaluation" in roles and "cross_fitting" in doc:
        raise InputError("give either evaluation samples or cross_fitting")
    samples = [read_sample(s, i, problem, base) for i, s in enumerate(entries)]
    distinct([s.entry["id"] for s in samples], "samples")
    warnings = identify_events(samples)
    if not problem.event_key:
        repeated = {s.entry["id"]: s.repeated_rows() for s in samples if s.values}
        if any(repeated.values()):
            warnings.append(f"events with the values of another one ({', '.join(f'{n} in {k}' for k, n in repeated.items() if n)}): without an event_key, copies of one event cannot be told from "
                            "events with equal values; they are treated as different events. If they are copies, the uncertainties are too small"
                            + (", the folds share events and the cross-fitted figure is too good" if "cross_fitting" in doc else ""))
    for s in samples:
        s.values, s.weight, s.keys, s.known_rows = {}, None, None, {}
    events = {role: {} for role in ("optimization", "evaluation") if role in roles}
    for sample in samples:
        for name, part in sample.parts.items():
            key = ("rate" if sample.entry["kind"] == "rate" else sample.entry["process"]), name
            if key in events[sample.entry["role"]]:
                raise InputError(f"sample {sample.entry['id']}: a second {sample.entry['role']} sample of {key[0]} in the condition bin {name}; put the events into one file")
            events[sample.entry["role"]][key] = part
    for role, found in events.items():
        needed = [("rate", b) for b in problem.bins] + [(p, b) for p, entry in problem.processes.items() for b, n in entry["expected"].items() if n > 0]
        missing = [f"{k} in {b}" for k, b in needed if (k, b) not in found]
        if missing:
            raise InputError(f"samples: no {role} sample of {', '.join(missing)}")
        events[role] = {key: found[key] for key in needed}
    return events, samples, warnings


def read_cross_fitting(plan) -> dict | None:
    if plan is None:
        return None
    if isinstance(plan, dict) and "bootstrap_replicas" in plan:
        raise InputError(f"cross_fitting.bootstrap_replicas: remove this entry; a cross-fitted figure of merit has no uncertainty: {NO_UNCERTAINTY}")
    fields(plan, "cross_fitting", ("folds", "seed", "minimum_effective_size"))
    if whole(plan["folds"], "cross_fitting.folds", low=2) > 100:
        raise InputError("cross_fitting.folds: at most 100")
    whole(plan["seed"], "cross_fitting.seed")
    number(plan["minimum_effective_size"], "cross_fitting.minimum_effective_size", above=0)
    return plan


def optimize(doc, base=".") -> tuple:
    """(report, everything that the output files need)."""
    problem = Problem(doc, base)
    settings, plan = read_search(doc["search"], problem), read_cross_fitting(doc.get("cross_fitting"))
    events, samples, warnings = read_events(doc, problem, base)
    labels, remarks = derived_labels(samples, problem.objective.table["status"] if problem.objective.table else ())
    warnings += remarks
    record = search(problem, events["optimization"], settings)
    summary = record.summary()
    if summary.get("hypervolume", {}).get("converged") is False:
        warnings.append(f"the front has {len(record.front)} designs, more than the population of {record.population}, so it is not taken as converged: use a larger population" if record.crowded()
                        else "the hypervolume still grew in the last generations: more evaluations can give a better design")
    if settings["method"] == "nsga2" and settings["population"] < SMALL_POPULATION:
        warnings.append(f"a population below {SMALL_POPULATION} often stops at a local optimum, also when it has converged: repeat the search with a larger one, or with other seeds")
    if record.bound and not record.bound["exact"]:
        warnings.append(f"the choice is not proved to be the best one: at most {100 * record.bound['gap']:.3g} % below the bound")
    bins = sorted((b["interval"], b["id"]) for b in problem.bins.values() if b["interval"])
    gaps = [f"{a[1]} and {b[1]}" for a, b in itertools.pairwise(bins) if a[0][1] < b[0][0]]
    if gaps:
        warnings.append(f"no condition bin between {', '.join(gaps)}: nothing is known there, and the draft names the bins without their intervals")
    border = sum(0.0 < r["violation"] <= ROUNDING for r in record.results.values())
    if border:
        warnings.append(f"{border} designs are above a limit by less than {ROUNDING:g} of it, which can be rounding; they are taken as not feasible: to allow them, give a slightly larger budget")
    chosen = record.choose()
    report = {"status": "ok", "problem_id": problem.id, "status_label": labels[0], "status_labels": labels, "figure_of_merit": problem.objective.kind,
              "better": "smaller" if problem.objective.smaller_is_better() else "larger", "aggregation": problem.objective.aggregation, "selection_rule": problem.rule,
              "search": {"method": settings["method"], **({"seed": settings["seed"], "settings": {**SEARCH_SETTINGS, "population": settings["population"],
                                                           "p_mutation": 1.0 / sum(len(g.library_genes()) for g in problem.space.genes)}} if "seed" in settings else {}), **summary},
              "warnings": warnings, "chosen": None, "front": [describe(problem, r, "optimization") for r in sorted(record.front, key=lambda r: r["use"])]}
    judged = events.get("evaluation")
    if settings["method"] == "user-candidates":
        report["candidates"] = []
        for design in settings["candidates"]:
            row = {"optimization": describe(problem, record.results[problem.design_key(design)], "optimization")}
            if judged:
                row["evaluation"] = describe(problem, evaluate(problem, judged, design), "evaluation")
            report["candidates"].append(row)
    if chosen is not None and not any(is_on(chosen["bound"], problem, b) for b in problem.bins):
        report.update(status="failed", feasible=False, reason="the best design within the constraints has no path that is on: no menu that keeps them gives a better figure of merit")
        add_outcome_label(report)
        return report, None
    if chosen is not None and chosen["figure"] == 0 and not problem.objective.smaller_is_better():
        warnings.append("the best figure of merit is 0: no design within the constraints selects signal events on the optimization sample")
    if chosen is None:
        report.update(status="failed", feasible=False)
        if any(keeps_limits(problem, r) for r in record.results.values()):
            report["reason"] = "designs that exceed no limit exist, but none has a figure of merit (no background event, a negative yield, or outside the evaluator table)"
        else:
            nearest = min(record.results.values(), key=lambda r: r["violation"])
            report.update(reason="no evaluated design keeps every budget and condition", nearest_design=describe(problem, nearest, "optimization"))
        add_outcome_label(report)
        return report, None
    outcome = judge(problem, events, settings, plan, chosen, record, report)
    return report, {"problem": problem, "settings": settings, "samples": samples, "events": events, "chosen": chosen, "record": record, "outcome": outcome}


def left_open(problem, bound) -> list:
    """What makes contracts/trigger_design.py reject a design although it keeps every condition of the search."""
    found = [f"path {p}: a path of the role {problem.paths[p]['role']} is switched off in every prescale column" for p in bound["active"]
             if problem.paths[p]["role"] in ("reference", "unbiased") and not any(shares[p] for shares in bound["shares"].values())]
    ties = [(decided[1], cut["plateau"]["trigger_variable"], cut["id"], problem.bound_paths(cut["plateau"], bound))
            for cut, decided in zip(problem.offline, bound["offline"], strict=True) if "plateau" in cut]
    for p in bound["active"]:
        if problem.paths[p]["role"] == "physics":
            followed = {v for offline, trigger, _, users in ties if p in users for v in (offline, trigger)}
            found += [f"path {p} cuts on {offline}, as the offline cut {name} does, and no plateau for this path is given" for offline, _, name, users in ties
                      if users and offline in logic_variables(bound["logic"][p]) - followed]
    return found


def name_best_judged(problem, judged, record, report) -> None:
    """For a chosen design whose limits cannot be judged on every sample: adds the design that the rule takes from those whose limits hold with rate events of the search, and can be judged on the evaluation sample."""
    known: dict = {}

    def can_be_judged(result) -> bool:
        key = problem.design_key(result["design"])
        if judged and key not in known:
            known[key] = evaluate(problem, judged, result["design"])
        return not judged or keeps_limits(problem, known[key]) != "unknown"
    seen = [r for r in record.results.values() if r["figure"] is not None and keeps_limits(problem, r) is True and any(is_on(r["bound"], problem, b) for b in problem.bins)]
    best = record.choose(seen, can_be_judged)
    if best is None:
        report["warnings"].append("no evaluated design with a figure of merit has limits that can be judged: more rate events are needed")
    else:
        report["best_judged_design"] = {"optimization": describe(problem, best, "optimization")}
        exceeds = ""
        if judged:
            on_evaluation = known[problem.design_key(best["design"])]
            report["best_judged_design"]["evaluation"] = describe(problem, on_evaluation, "evaluation")
            if keeps_limits(problem, on_evaluation) is False:
                exceeds = " It EXCEEDS a limit on the evaluation sample: do not take it as it is."
        report["warnings"].append("the limits of the chosen design cannot be judged on every sample; best_judged_design is the best evaluated one that keeps every limit with rate events of the search."
                                  f"{exceeds} It was not chosen: search again with more rate events, or without the designs that have none")


def judge(problem, events, settings, plan, chosen, record, report) -> dict:
    """Adds the chosen design with its evaluation, optimism, flatness and verdict; returns the evaluation of the design, if any."""
    warnings, judged = report["warnings"], events.get("evaluation")
    here, influence = describe_fully(problem, events["optimization"], chosen, "optimization")
    report["chosen"] = {"design": here["design"], "optimization": here}
    open_points, evaluated, fold_states = left_open(problem, chosen["bound"]), None, []
    no_folds = False
    if judged:
        evaluated = evaluate(problem, judged, chosen["design"])
        there, own = describe_fully(problem, judged, evaluated, "evaluation")
        report["chosen"]["evaluation"] = there
        sigma, sigma_here = there["figure_of_merit_uncertainty"], here["figure_of_merit_uncertainty"]
        known = evaluated["figure"] is not None
        report["optimism"] = {"value": chosen["figure"] - evaluated["figure"] if known else "unknown",
                              "uncertainty": math.hypot(sigma, sigma_here) if "unknown" not in (sigma, sigma_here) else "unknown", "uncertainty_for_this_design": sigma,
                              "method": "first-order propagation on both disjoint samples, added in quadrature"}
        report["flatness"] = flatness(problem, judged, evaluated, own) if known else "unknown"
        if not known:
            open_points.append("the figure of merit has no value on the evaluation sample")
        if evaluated["live_fraction_shortfall"]:
            warnings.append("the live fraction is below its minimum on the evaluation sample")
        subject = there
    elif plan:
        fitted = report["cross_fitting"] = report_cross_fit(problem, events["optimization"], settings, plan, chosen["figure"])
        report["optimism"] = {"value": fitted["optimism"], "uncertainty": fitted["optimism_uncertainty"], "method": "figure of the choice on all events - cross-fitted figure"}
        report["flatness"] = "unknown"
        fold_states = [r["verdict"] for r in fitted["limits"].values()]
        no_folds = not fitted["fold_results"] and "unknown" in judge_limits(problem, chosen["bins"], set(problem.bins)).values()    # a limit needs events
        if no_folds:
            open_points.append("the limits cannot be judged on held-out events")
        if fitted["figure_of_merit"] == "unknown":
            open_points.append(f"cross-fitting gives no value: {fitted['reason']}")
        elif not fitted["large_enough"]:
            open_points.append(f"the smallest effective size of a fold is {fitted['smallest_effective_size']:.3g} ({fitted['smallest_effective_size_of']}), below the declared minimum")
        warnings.append(f"the cross-fitted figure of merit and its optimism have no uncertainty: {NO_UNCERTAINTY}")
        subject = here
    else:
        warnings.append("no evaluation sample and no cross-fitting: every figure is optimization-biased, and the budgets are only known on the sample that chose the design")
        subject = here
    few = [f"{p}, {b}" for p, sizes in subject["effective_events"].items() for b, n in sizes.items() if n < FEW_EFFECTIVE_EVENTS]
    few += [f"rate, {e['id']}" for c in subject["columns"] for e in c["condition_bins"] if e["effective_rate_events"] < FEW_EFFECTIVE_EVENTS and is_on(chosen["bound"], problem, e["id"])]
    if few:
        warnings.append(f"fewer than {FEW_EFFECTIVE_EVENTS:g} effective events after the selection ({'; '.join(few)}): values and uncertainties are only rough")
    small = [f"{q}, column {c['column']}" for c in subject["columns"] for q, row in c["budget"].items() if row["margin_in_uncertainties"] != "unknown" and 0 <= row["margin_in_uncertainties"] < SMALL_MARGIN]
    if small:
        warnings.append(f"the margin of a budget is less than {SMALL_MARGIN:g} standard deviations of the {subject['sample_role']} sample ({'; '.join(small)}): the true value can exceed it")
    if any(r.get("live_fraction", {}).get("verdict") == "unknown" for r in (here, subject)):
        warnings.append("the minimum live fraction cannot be judged: no event of a rate sample is kept in a condition bin, so its rate and live fraction are not known")
    own = [verdict_of(here), verdict_of(subject)]                    # of the chosen design itself
    verdict = together([*own, *fold_states] + ["unknown"] * no_folds)
    if "unknown" in own:
        open_points.append("a budget or the minimum live fraction cannot be judged: no event of a rate sample is kept, so the rate is only known to be small")
        name_best_judged(problem, judged, record, report)
    elif "unknown" in fold_states:
        open_points.append("a budget or the minimum live fraction cannot be judged on the held-out events, where no event of a rate sample is kept; on all events the chosen design can be judged")
    tested = "the evaluation sample" if judged else "the held-out events, as the mean over the designs of the folds"
    if plan and not fitted["fold_results"]:
        tested = "any other events, because no limit depends on them"
    report["feasible"] = {"exceeded": False, "unknown": "unknown"}.get(verdict, True if judged else "not-evaluated")
    report["budget_verdict"] = {"exceeded": f"{verdict_of(here)} on the optimization sample, EXCEEDED on {tested}", "unknown": "unknown", "none stated": "none stated"}.get(
        verdict, f"holds on the optimization sample and on {tested}" if judged or plan else "holds on the optimization sample; not evaluated on other events")
    if plan and verdict in ("exceeded", "holds"):
        report["budget_verdict"] += "; the chosen design itself was not tested on other events"
    if verdict == "exceeded":
        report["status"] = "failed"
        report["reason"] = f"a budget or condition fails on {tested}: enlarge the headroom and repeat the search on new samples"
    elif open_points:
        report["status"] = "incomplete"
    report["open_points"] = open_points
    add_outcome_label(report)
    return {"evaluated": evaluated}


def add_outcome_label(report) -> None:
    """Adds failed or unvalidated to the labels of a report whose status is not ok."""
    report["status_labels"] = sorted(artifact_labels(report["status"], report["status_labels"]), key=CAUTION.index)
    report["status_label"] = report["status_labels"][0]


# ----------------------------------------------------------------------------------------------- output files
class NewFiles:
    """Writes files that do not exist yet and never over another one. At the end every one must still be there as written; after an error those that are
    still there as written are removed, and no other file."""

    def __init__(self, folder):
        self.folder, self.written = folder, {}

    @staticmethod
    def identity(path) -> tuple | None:
        """Tells a file from a later one with the same name; None without a file."""
        try:
            state = path.lstat()
        except OSError:
            return None
        return state.st_dev, state.st_ino, state.st_size, state.st_ctime_ns  # two writes within one tick of the clock have the same time

    def __enter__(self):
        present = [p.name for p in output_files(self.folder)]
        if present:
            raise FileExistsError(f"{', '.join(present)}: appeared during the search; use another folder")
        return self

    def __exit__(self, kind, error, _) -> None:
        own = [p for p, state in self.written.items() if state and self.identity(p) == state]
        lost = [p.name for p in self.written if p not in own]
        problems = [f"{', '.join(lost)}: removed or changed by another program while the files were written, and left as found; use one folder for each run"] if lost else []
        if kind or lost:
            for path in own:
                try:
                    path.unlink(missing_ok=True)
                except OSError as exc:
                    problems.append(f"{path.name}: left, it could not be removed ({exc.strerror})")
        if problems and (kind is None or issubclass(kind, Exception)):
            first = [] if error is None else [str(error) if isinstance(error, (OSError, InputError, Refusal)) else f"{kind.__name__}: {error}"]
            raise OSError("; ".join(first + problems)) from error

    def write(self, name, raw) -> str:
        """The sha256 of the file."""
        path = self.folder / name
        stream = path.open("xb")
        try:
            with stream:
                stream.write(raw)
        finally:
            self.written[path] = self.identity(path)
        return hashlib.sha256(raw).hexdigest()

    def write_json(self, name, document) -> str:
        return self.write(name, (json.dumps(plain(document), indent=1, allow_nan=False) + "\n").encode())


def reference(path, root) -> str:
    """A path as artifacts name it: relative to the project root if it lies inside."""
    path = Path(path).resolve()
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()


def cutflow(problem, samples, rates, result, status, role, target) -> dict:
    """cutflow/1 of one design: all events, trigger, then each offline cut; weights are expected yields. Writes the event tables."""
    names = ["all", "trigger"]
    for cut in problem.offline:
        names.append(cut["id"] if cut["id"] not in names else f"offline_{cut['id']}")
    texts = ["every event of the sample; weight = expected number in the wall-clock time",
             "kept by a path that counts for the process; the step weight holds the prescales and the live fraction"]
    texts += [json.dumps(cut["logic"]) + (f" at {json.dumps(public_design(result['design']))}" if problem.space.genes else "") for cut in problem.offline]
    steps = [{"name": n, "kind": "selection" if i else "initial", "parent": names[i - 1] if i else None, "definition": t} for i, (n, t) in enumerate(zip(names, texts, strict=True))]
    entries, bound = [], result["bound"]
    remarks = [f"values of the {role} sample"] + ["sumw2 holds only the spread of the events here, not that of the live fraction"] * bool(rates) + ["optimization-biased: these events chose the design"] * (role == "optimization")
    for (physics_process, entry), kind in itertools.product(problem.processes.items(), ("data", "mc")):
        mine = [s for s in samples if s.entry.get("process") == physics_process]
        used = [s for s in mine if (s.entry["origin"] == "data") == (kind == "data") and any(entry["expected"][b] > 0 for b in s.parts)]
        if not used:
            continue
        name_of_entry = physics_process
        if len({s.entry["origin"] == "data" for s in mine}) == 2:
            name_of_entry += f"_{kind}"
            while name_of_entry in problem.processes:
                name_of_entry += "_"
        labels, _ = derived_labels(used + rates, [BIASED] * (role == "optimization"), status)
        remarks.append(f"{name_of_entry}: status {', '.join(labels)}")
        blocks = []                              # one per event set: initial weight, trigger weight, decisions
        for sample in used:
            parts = sample.parts
            for source in {id(p): p for p in parts.values()}.values():
                first = after = 0.0
                known: dict = {}
                for name in (b for b, part in parts.items() if part is source and entry["expected"][b] > 0):
                    scale = entry["expected"][name] / source.total * source.weight
                    kept = kept_probability(*fired_paths(bound, entry["paths"], problem.bins[name]["column"], source.columns, known), problem.model)
                    first = first + scale
                    after = after + (0.0 if kept is None else scale * kept * result["bins"][name]["live_fraction"])
                if np.ndim(first):
                    after = after + np.zeros(source.weight.size)
                    blocks.append((first, after, [after != 0.0, *(decide(cut, source.columns, known) for cut in bound["offline"])]))
        first, after = (np.concatenate([b[i] for b in blocks]) for i in (0, 1))
        decisions = [np.concatenate(d) for d in zip(*(b[2] for b in blocks), strict=True)]
        alive, yields = np.ones(first.size, bool), {}
        for name, decision in zip(names, [alive, *decisions], strict=True):
            alive = alive & decision
            weight = (first if name == "all" else after)[alive]
            yields[name] = {"n": int(alive.sum()), "sumw": math.fsum(weight), "sumw2": math.fsum(weight ** 2)}
        yields["trigger"]["weight_change"] = {"kind": "other", "description": "probability that the prescales keep the event, times the live fraction"}
        sample = {"name": name_of_entry, "kind": kind, "status_label": labels[0], "weights": "signed" if np.any(first < 0) else "non-negative", "accumulation": "float64",
                  "source" if kind == "data" else "generator": f"samples {', '.join(s.entry['id'] for s in used)} of {TOOL}",
                  "normalization": {"applied": True, "kind": "live-time", "description": "rate per unit of live time x wall-clock time; the live fraction enters at the step trigger"},
                  "process_role": entry["kind"], "yields": yields}
        if first.size <= MAX_TABLE_EVENTS:
            table, stream = f"cutflow_{name_of_entry}.csv", io.StringIO(newline="")
            writer = csv.writer(stream)
            writer.writerow(["event", "weight", *names[1:], "trigger_weight"])
            writer.writerows(zip(range(first.size), first.tolist(), *(d.astype(int).tolist() for d in decisions), after.tolist(), strict=True))
            sample["events"] = {"path": table, "sha256": target.write(table, stream.getvalue().encode()), "format": "csv", "key_columns": ["event"], "weight_column": "weight",
                                "flag_semantics": "predicate", "flag_columns": {n: n for n in names[1:]}, "step_weight_columns": {"trigger": "trigger_weight"}}
        entries.append(sample)
    return {"schema": "cutflow/1", "cutflow_id": f"{problem.id}-{role}", "description": "; ".join(remarks), "steps": steps, "samples": entries, "required_extensions": []}


def contract_logic(node) -> dict:
    """A decided LOGIC in the form of the contract, which has only >= and <=."""
    op, terms, extra = node if node[0] != "threshold" else (node[0], None, None)
    if op == "threshold":
        _, variable, comparison, value = node
        return {"op": op, "variable": variable, "comparison": comparison[0] + "=", "value": closed_edge(comparison, value), "unit": "unknown"}
    out = {"op": op, "terms": [contract_logic(t) for t in terms]}
    if op == "k-of-n":
        out.update(k=extra, n=len(terms))
    elif op == "coincidence-veto":
        out.update(veto=contract_logic(extra), random_veto_loss="unknown", veto_self_inefficiency="unknown")
    if op in ("k-of-n", "coincidence-veto"):
        out.update(accidentals=dict.fromkeys(ACCIDENTAL_FIELDS, "unknown"), channel_independence={"assumption": "unknown", "test": {"method": "unknown", "result": "unknown"}})
    return out


def pattern_table(problem, sources, result, column) -> dict:
    """Rate of every combination of fired paths before the prescales, the mean over [(event set, share of the time)]."""
    bound, active, found = result["bound"], result["bound"]["active"], {}
    for source, part in sources:
        known: dict = {}
        fired = np.array([decide(bound["logic"][name], source.columns, known) for name in active], bool).reshape(len(active), source.reached)
        packed = np.packbits(fired, axis=0).T
        _, first, place = np.unique(packed, axis=0, return_index=True, return_inverse=True)
        for k, event in enumerate(first):
            chosen = place.ravel() == k
            names = tuple(p for p, on in zip(active, fired[:, event], strict=True) if on)
            row = found.setdefault(names, {"rate_hz": 0.0, **{s: 0.0 for p in names for s in problem.paths[p]["streams"]}})
            row["rate_hz"] += float(source.weight[:source.reached][chosen].sum()) * source.scale * part
            for stream in row.keys() - {"rate_hz"}:
                row[stream] += float(source.weight_times_size(bound["sizes"][stream])[chosen].sum()) * source.scale * part
        rest = found.setdefault((), {"rate_hz": 0.0})
        rest["rate_hz"] += float(source.weight[source.reached:].sum()) * source.scale * part
    for name in active:             # a path that no event fires has a pattern of rate 0
        if not any(name in names for names in found):
            found[name,] = {"rate_hz": 0.0, **dict.fromkeys(problem.paths[name]["streams"], 0.0)}
    rows = []
    for names, row in found.items():
        streams = {k: v for k, v in row.items() if k != "rate_hz"}
        rows.append({"paths": list(names), "rate_hz": row["rate_hz"], "bandwidth_Bps": math.fsum(streams.values()), **({"stream_bandwidth_Bps": streams} if streams else {})})
    return {"prescale_state": "raw", "prescale_model": problem.model, "patterns": rows}


def design_columns(problem) -> tuple:
    """(condition variable, {bin: interval}, {contract column: (prescale column, its bins)}): the contract has one rate for a column, so a limit
    for each condition bin needs a contract column for each."""
    bins, variable = problem.bins, problem.variable
    columns = {}
    for name, members in problem.members.items():
        if problem.scope == "each-condition-bin" and len(members) > 1:
            columns.update({f"{name}.{b}": (name, [b]) for b in members})
        else:
            columns[name] = (name, members)
    ordered = [sorted((bins[b]["interval"] or [0, 0]) for b in members) for members in (bins, *(m for _, m in columns.values()))]
    if all(b["interval"] for b in bins.values()) and all(a[1] == b[0] for part in ordered for a, b in itertools.pairwise(part)):  # no gap
        low, high = min(b["interval"][0] for b in bins.values()), max(b["interval"][1] for b in bins.values())
        axis = {"name": variable["name"], "unit": variable["unit"], "low": low, "high": high}
        return axis, {b: {"low": e["interval"][0], "high": e["interval"][1]} for b, e in bins.items()}, columns
    return {"name": "condition_bin", "values": list(bins)}, {b: {"values": [b]} for b in bins}, columns


def merged_interval(intervals) -> dict:
    if "values" in intervals[0]:
        return {"values": [v for i in intervals for v in i["values"]]}
    return {"low": min(i["low"] for i in intervals), "high": max(i["high"] for i in intervals)}


def source_class(samples) -> str:
    """The class of several rate samples: simulation if one of them is simulated, unknown if they differ in another way."""
    found = {s.entry["source_class"] for s in samples}
    return found.pop() if len(found) == 1 else "simulation" if "simulation" in found else "unknown"


def file_of(sample, work, root, role_files) -> object:
    """{ref, sha256} of the file with the events, unknown if a project check could not use it: outside the project folder, or one file for both roles."""
    path, digest = (sample.path, sample.sha256) if sample.path else (work["input"], work["input_sha256"])
    return {"ref": reference(path, root), "sha256": digest} if Path(path).resolve().is_relative_to(root) and len(role_files[digest]) == 1 else "unknown"


def draft_design(work, report, files, root) -> tuple:
    """(extension of a trigger-design, remarks for unresolved_inputs)."""
    problem, chosen, settings = work["problem"], work["chosen"], work["settings"]
    judged = work["events"].get("evaluation") or work["events"]["optimization"]
    result = work["outcome"]["evaluated"] or chosen
    bound, active, remarks = result["bound"], result["bound"]["active"], []
    axis, intervals, columns = design_columns(problem)
    budgets = [problem.columns[c]["budget"] for c, _ in columns.values()]
    if any(b != budgets[0] for b in budgets):
        budget = {"headroom": "unknown", **{k: "unknown" for k in ("rate_hz", "bandwidth_Bps") if any(k in b for b in budgets)}}
        remarks.append("graph.stages budget: the limits differ between the columns, and the contract has one limit for a stage; see the report of the optimizer")
    else:
        budget = {**{k: "not-applicable" for k in ("rate_hz", "bandwidth_Bps")}, **budgets[0]}
    if not any(k in b for b in budgets for k in ("rate_hz", "bandwidth_Bps")):
        budget = "not-applicable"
    dead_time = {"model": problem.dead_time["model"], **({"tau_s": problem.dead_time["tau_s"]} if problem.dead_time["model"] != "none" else {})}
    if problem.dead_time["model"] != "none":
        dead_time["live_fraction_target"] = "unknown" if problem.minimum_live is None else problem.minimum_live
    paths = [{"id": p, "stage": "trigger", "class": "event", "role": problem.paths[p]["role"], "seeds": [], "streams": problem.paths[p]["streams"], "logic": contract_logic(bound["logic"][p]),
              "probed_variables": sorted(logic_variables(bound["logic"][p])), **({} if problem.paths[p]["role"] == "physics" else {"budget_share": "unknown"})} for p in active]
    judged_role = "evaluation" if work["events"].get("evaluation") else "optimization"
    rate_samples, rates = [s for s in work["samples"] if s.entry["kind"] == "rate" and s.entry["role"] == judged_role], []
    for name, (column, members) in columns.items():
        report_role = next((c for c in (report["chosen"].get("evaluation") or report["chosen"]["optimization"])["columns"] if c["column"] == column))
        rows = [b for b in report_role["condition_bins"] if b["id"] in members]
        clock = [problem.bins[b["id"]]["wall_clock_s"] for b in rows]

        def mean(key, rows=rows, clock=clock):
            return math.fsum(t * r[key] for t, r in zip(clock, rows, strict=True)) / math.fsum(clock)

        errors = rows[0] if len(rows) == 1 else report_role
        stage = {"stage": "trigger", "or_rate_hz": mean("rate_hz"), "or_rate_uncertainty_hz": errors["rate_uncertainty_hz"], "bandwidth_Bps": mean("bandwidth_Bps"),
                 "bandwidth_uncertainty_Bps": errors["bandwidth_uncertainty_Bps"]}
        stage["pattern_table"] = pattern_table(problem, [(judged["rate", b["id"]], t / math.fsum(clock)) for b, t in zip(rows, clock, strict=True)], result, column)
        here = [s for s in rate_samples if set(s.parts) & set(members)]
        if stage["or_rate_uncertainty_hz"] == "unknown":    # no event is kept: the rate is not 0 but not known
            stage = {k: v if k == "stage" else "unknown" for k, v in stage.items()}
            remarks.append(f"rate_estimate, column {name}: no event of {', '.join(s.entry['id'] for s in here)} is kept, so the rate is not known")
        if len({s.entry["source_class"] for s in here}) > 1:
            remarks.append(f"rate_estimate, column {name}: the samples have different source classes: {', '.join(s.entry['id'] + ' ' + s.entry['source_class'] for s in here)}")
        rates.append({"column": name, "source_class": source_class(here), "stages": [stage]})
    bindings = []
    for cut, decided in zip(problem.offline, bound["offline"], strict=True):
        plateau = cut.get("plateau")
        if plateau is None:
            continue
        logic, bound_cut = contract_logic(decided), {"id": cut["id"], "unit": "unknown", "trigger_variables": [plateau["trigger_variable"]]}
        users = problem.bound_paths(plateau, bound)
        if not users:
            continue
        low, high = plateau["analysis_range"]
        bound_cut.update(variable=logic["variable"], paths=users, analysis_range={"low": low, "high": high}, cut={"low" if logic["comparison"] == ">=" else "high": logic["value"]},
                         object_multiplicity="unknown", delta_plateau=plateau.get("delta_plateau", 0.01),
                         turn_on={"model": "unknown", "bins": [{"bin": c["bin"], "curve": c["curve"]} for c in problem.placed_curves(plateau, result["design"])]})
        bound_cut.update({k: plateau[k] for k in ("delta_plateau_reason", "turn_on_applied", "shape_uncertainty") if k in plateau})
        bindings.append(bound_cut)
    objective = problem.objective
    signals = [{"id": s, **({"weight": objective.weights[s]} if objective.weights else {})} for s in objective.signals]
    kinds = {"real": "continuous", "integer": "integer"}
    search_space = [{"name": g.name, "kind": kinds.get(g.type, "categorical"), **({"low": g.low, "high": g.high} if g.type in kinds else {"values": list(g.values)})} for g in problem.space.genes]
    ids = {role: [s.entry["id"] for s in work["samples"] if s.entry["role"] == role] for role in ("optimization", "evaluation")}
    role_files = {}
    for s in work["samples"]:
        role_files.setdefault(s.sha256 or work["input_sha256"], set()).add(s.entry["role"])
    crossed = report.get("cross_fitting")
    optimism, flat = report["optimism"], report["flatness"]
    extension = {
        "schema": "trigger-design/1", "mode": "new",
        "conditions": {"variables": [axis], "bins": [{"id": b, "intervals": {axis["name"]: intervals[b]}, "wall_clock_s": e["wall_clock_s"]} for b, e in problem.bins.items()]},
        "prescale_columns": [{"id": name, "intervals": {axis["name"]: merged_interval([intervals[b] for b in members])},
                              "prescales": {p: Space.count(problem.columns[column]["prescales"][p], result["design"]) for p in active}} for name, (column, members) in columns.items()],
        "graph": {"stages": [{"id": "trigger", "kind": "unknown", "after": [], "budget": budget, "dead_time": dead_time}],
                  "streams": [{"id": s, "event_content": "unknown", "event_size_bytes": size[2] if size[0] is None else "unknown"} for s, size in bound["sizes"].items()]},
        "paths": paths,
        "samples": [{"id": s.entry["id"], "origin": s.entry["origin"], "roles": ["rate"] * (s in rate_samples) + [s.entry["role"]] + ["evaluation"] * (not ids["evaluation"]),
                     "file": file_of(s, work, root, role_files),
                     "release_id": s.entry.get("release_id", "unknown")} for s in work["samples"]],
        "rate_estimate": {"source_class": source_class(rate_samples), "samples": [s.entry["id"] for s in rate_samples],
                          "extrapolation": {"form": "none: the rates of the samples", "relative_uncertainty": "unknown"},
                          "columns": rates, "live_time": [{"stage": "trigger", "condition_bin": b, "input_rate_hz": "unknown" if e["input_rate_hz"] == 0 and problem.dead_time["rate"] != "given" and is_on(bound, problem, b) else e["input_rate_hz"]} for b, e in result["bins"].items()]},
        "efficiency_plan": [{"id": f"efficiency_of_{p}", "path": p, "method": "unknown", "bias_check": {"status": "planned", "method": "unknown"},
                             "sizing": {"samples": "not-applicable", "prescale": "unknown", "bins": [{"bin": "all", "target_sigma": "unknown", "efficiency": "unknown", "signal_probes": "unknown"}]}} for p in active if problem.paths[p]["role"] == "physics"],
        "objective": {"family": "multi-signal" if len(signals) > 1 else "single-signal", "figure_of_merit": "unknown" if objective.table else objective.kind,
                      **({"aggregation": objective.aggregation} if len(signals) > 1 else {}), "signals": signals,
                      "live_fraction": {"included": True, "evaluation": "summed-over-condition-bins", "rate": "input-rate", "time": "wall-clock", "within_bin_term": "unknown"}, "registration": problem.registration},
        "optimization": {"search_space": search_space, "method": settings["method"], "evaluations": report["search"]["evaluations"], "optimization_samples": ids["optimization"],
                         "evaluation_samples": ids["evaluation"] or ids["optimization"], "search_run": files["search_run"], "pareto_file": files["pareto_file"], "selection_rule": json.dumps(problem.rule),
                         "optimism": {k: optimism[k] for k in ("value", "uncertainty")},
                         "flatness": {"description": "largest relative change of the figure of merit one step away in one gene" + (", on the evaluation sample" if ids["evaluation"] else "; not computed in a cross-fitting"), "value": flat if flat == "unknown" else flat["largest_relative_change"]},
                         "figure_of_merit_value": (crossed or report["chosen"]["evaluation"])["figure_of_merit"],
                         "figure_of_merit_uncertainty": crossed["figure_of_merit_uncertainty"] if crossed else report["chosen"]["evaluation"]["figure_of_merit_uncertainty"]}}
    if crossed:
        remarks.append(f"optimization, figure_of_merit_uncertainty and optimism.uncertainty: {NO_UNCERTAINTY}")
        extension["optimization"]["cross_fitting"] = {"folds": crossed["folds"], "minimum_effective_size": crossed["minimum_effective_size"], "effective_size": crossed["smallest_effective_size"]}
    if bindings:
        extension["offline_binding"] = bindings
    extension["exposure_record"] = "unknown"
    return extension, remarks


def unknown_places(node, place="") -> list:
    if node == "unknown":
        return [place]
    pairs = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    return [p for key, child in pairs for p in unknown_places(child, f"{place}[{key}]" if isinstance(node, list) else f"{place}.{key}" if place else key)]


def envelope(kind, name, purpose, extension, created, inputs, outputs, status, open_inputs=()) -> dict:
    version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    return {"contract_version": CONTRACTS_VERSION, "artifact_id": name, "artifact_type": kind, "objective": purpose,
            "versions": {"plugin": version, "contracts": CONTRACTS_VERSION, "plugin_release": plugin_release()},
            "provenance": {"producer_skill": "hep-detector", "created": created, "code_paths": [TOOL]},
            "inputs": inputs, "outputs": outputs, "status": status, "unresolved_inputs": list(open_inputs), "extension": extension}


def own_code() -> list:
    """The script and the modules beside it that it has loaded."""
    loaded = {Path(m.__file__).resolve() for m in list(sys.modules.values()) if getattr(m, "__file__", None)}
    return [Path(__file__).resolve(), *sorted(p for p in loaded if p.is_relative_to(SCRIPTS) and p != Path(__file__).resolve())]


def draft_digest(draft) -> str:
    """Hash of a draft without the hash of its run file, which names this one."""
    draft = json.loads(json.dumps(plain(draft)))
    draft["extension"]["optimization"]["search_run"]["sha256"] = draft["inputs"][0]["sha256"] = ""
    return hashlib.sha256(json.dumps(draft).encode()).hexdigest()


def output_files(folder) -> list:
    """What the folder has under the names of the output files."""
    return [p for p in (*(folder / n for n in OUTPUT_NAMES), *sorted(folder.glob("cutflow_*.csv"))) if p.is_symlink() or p.exists()]


def remove_earlier_files(out) -> None:
    """Removes what an earlier run wrote to the folder, so that a run that fails leaves no design of another one. If a file with one of these names is
    not from an earlier run, or was changed since, nothing is removed."""
    known = {}
    try:
        run = json.loads((out / "computational_run.json").read_text(encoding="utf-8"))
        if run["provenance"]["code_paths"] == [TOOL]:
            known = {"computational_run.json": None, "trigger_design.json": run["extension"].get("draft_sha256"), **{Path(n).name: h for n, h in run["extension"]["output_hashes"].items()}}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass

    def is_ours(path) -> bool:
        if path.name == "trigger_design.json":
            try:
                return draft_digest(json.loads(path.read_text(encoding="utf-8"))) == known.get(path.name)
            except (ValueError, KeyError, TypeError, IndexError):
                return False
        return path.name in known and (path.name == "computational_run.json" or hashlib.sha256(path.read_bytes()).hexdigest() == known[path.name])
    found = output_files(out)
    foreign = [p.name for p in found if not is_ours(p)]
    if foreign:
        raise FileExistsError(f"{', '.join(foreign)}: not from a complete earlier run of this tool, or changed since. Nothing was removed; use another folder, or move these files")
    for path in found:
        path.unlink()


def write_files(work, report, args, doc, target) -> list:
    """The output files of --out; returns their names. pareto.json is the first one, so of two runs that write at the same time one stops there."""
    out, problem = target.folder, work["problem"]
    root = (args.root or out).resolve()
    status, biased = (sorted({*artifact_labels(report["status"], report["status_labels"]), *more}, key=CAUTION.index) for more in ((), (BIASED,)))
    pareto = {"problem_id": problem.id, "status": biased, "optimization_label": BIASED, "figure_of_merit": report["figure_of_merit"], "front": report["front"]}
    hashes = {"pareto.json": target.write_json("pareto.json", pareto)}
    role = "evaluation" if "evaluation" in work["events"] else "optimization"
    rates = [s for s in work["samples"] if s.entry["kind"] == "rate" and s.entry["role"] == role] if problem.dead_time["model"] != "none" and problem.dead_time["rate"] != "given" else []
    entries = [(i, s) for i, s in enumerate(doc["samples"]) if s["role"] == role and s["kind"] != "rate"]
    try:
        whole_samples = [read_sample(s, i, problem, args.input.parent, cull=False) for i, s in entries]
    except (InputError, Refusal) as exc:
        raise InputError(f"an input changed during the search and cannot be read again: {exc}") from None
    changed = [str(s.path) for (i, _), s in zip(entries, whole_samples, strict=True) if s.sha256 != work["samples"][i].sha256]
    if hashlib.sha256(args.input.read_bytes()).hexdigest() != work["input_sha256"]:
        changed.append(str(args.input))
    if changed:
        raise InputError(f"{', '.join(changed)}: changed during the search; repeat the run")
    table = cutflow(problem, whole_samples, rates, work["outcome"]["evaluated"] or work["chosen"], report["status"], role, target)
    hashes["cutflow.json"] = target.write_json("cutflow.json", table)
    hashes.update({s["events"]["path"]: s["events"]["sha256"] for s in table["samples"] if "events" in s})
    manifest = [{"path": reference(args.input, root), "sha256": work["input_sha256"]}] + [{"path": reference(s.path, root), "sha256": s.sha256} for s in work["samples"] if s.path]
    if "evaluator" in doc["objective"]:
        manifest.append({"path": reference(args.input.parent / doc["objective"]["evaluator"]["file"], root), "sha256": doc["objective"]["evaluator"]["sha256"]})
    command = [sys.executable, str(Path(__file__).resolve()), *work["arguments"]]
    code = exit_code(report["status"])
    run = {"input_manifest": manifest, "tools": [{"name": "trigger_selection_optimize", "version": plugin_release()}], "commands": [" ".join(command)], "argv": command,
           "script_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in own_code()}, "environment": repro.environment(numpy=np.__version__),
           "seeds": {k: v["seed"] for k, v in (("search", doc["search"]), ("cross_fitting", doc.get("cross_fitting", {}))) if "seed" in v}, "tolerances": {}, "exit_status": code,
           "output_hashes": {reference(out / name, root): digest for name, digest in hashes.items()}}
    run_status = sorted({*status, *(["failed"] if code else [])}, key=CAUTION.index)       # contracts/validate.py needs failed for every exit status but 0

    def write_run() -> str:
        return target.write_json("computational_run.json", envelope("computational-run", f"{problem.id}-search-run", "search of a trigger and offline selection", run, args.created,
                                                                   [], [{"ref": reference(out / n, root), "sha256": d} for n, d in hashes.items()], run_status))
    names = [*hashes, "computational_run.json"]
    if "optimism" not in report or "illustrative" in status:
        report["warnings"].append("no trigger_design.json: " + ("a draft needs evaluation samples or cross_fitting" if "optimism" not in report
                                                                else "a design with the label illustrative needs evidence for every number, which the tool does not have"))
        write_run()
        return names
    files = {"search_run": {"ref": reference(out / "computational_run.json", root), "sha256": ""}, "pareto_file": {"ref": reference(out / "pareto.json", root), "sha256": hashes["pareto.json"]}}
    extension, remarks = draft_design(work, report, files, root)
    open_inputs = unknown_places(plain(extension)) + remarks + ["robustness: variations of the rates are not studied by the optimizer"]
    draft_status = run_status
    if "evaluation" not in work["events"]:
        draft_status = sorted({*run_status, BIASED}, key=CAUTION.index)
        open_inputs.append("rate_estimate: the rates come from the events that chose the design; the cross-fitting tests the procedure only. A design that must pass "
                           "the project check needs evaluation samples: optimism.uncertainty, flatness.value and figure_of_merit_uncertainty stay unknown without them")
    if "offline_binding" not in extension:
        open_inputs.append("offline_binding: no offline cut has a plateau")
    if report["status"] == "failed":
        open_inputs.append("budget: exceeded on the evaluation sample; this design must not be used")
    draft = envelope("trigger-design", f"{problem.id}-trigger-design", "draft of a trigger and offline selection", extension, args.created,
                     [{**files["search_run"], "artifact_type": "computational-run", "artifact_id": f"{problem.id}-search-run", "status": run_status}], [], draft_status, open_inputs)
    run["draft_sha256"] = draft_digest(draft)        # tells a later run that the draft was not changed by hand
    draft["extension"]["optimization"]["search_run"]["sha256"] = draft["inputs"][0]["sha256"] = write_run()
    target.write_json("trigger_design.json", draft)
    return [*names, "trigger_design.json"]


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, required=True, help="JSON file described above")
    parser.add_argument("--out", type=Path, help="folder for the output files; without it only the report is printed")
    parser.add_argument("--root", type=Path, help="project folder that file names in the artifacts are relative to (default: the folder of --out)")
    parser.add_argument("--created", help="time stamp for the artifacts, YYYY-MM-DDThh:mm:ssZ (default: start of the search)")
    args = parser.parse_args(argv)
    started = datetime.datetime.now(datetime.timezone.utc)
    if "SOURCE_DATE_EPOCH" in os.environ and args.created is None:
        started = datetime.datetime.fromtimestamp(int(os.environ["SOURCE_DATE_EPOCH"]), datetime.timezone.utc)
    try:
        args.created = args.created or started.strftime("%Y-%m-%dT%H:%M:%SZ")
        datetime.datetime.strptime(args.created, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        parser.error("--created: a time YYYY-MM-DDThh:mm:ssZ is needed")

    def compute(doc, base) -> dict:
        report, work = optimize(doc, base)
        if args.out is not None:
            if work is None:
                report["warnings"].append("no output files: no design was chosen")
            else:
                work.update(input=args.input, input_sha256=head["inputs"]["input_sha256"], arguments=argv if argv is not None else sys.argv[1:])
                try:
                    args.out.mkdir(parents=True, exist_ok=True)
                    with NewFiles(args.out) as target:
                        names = write_files(work, report, args, doc, target)
                    report["files"] = {"folder": str(args.out), "names": names}
                except (OSError, InputError, Refusal) as exc:
                    report.update(status="rejected", status_of_the_search=report["status"], error=f"no result in {args.out}, the files of this run were removed, except any that is named here as left: {exc}")
                    print(report["error"], file=sys.stderr)
        return report
    if args.out is not None:
        try:
            remove_earlier_files(args.out)
        except OSError as exc:
            parser.error(f"cannot replace the files in {args.out}: {exc}")
    head = report_head(args.input)
    report = run_tool(compute, args.input, head)
    print(json.dumps(report, indent=1))
    return exit_code(report["status"])


if __name__ == "__main__":
    sys.exit(main())

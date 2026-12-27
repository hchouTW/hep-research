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
                "source_class", "live_time_s": for kind rate; "generated_weight"?: sum of weights before a skim; "release_id"?}],
   "event_key"?: [integer columns that identify an event in every sample],
   "objective": {"figure_of_merit": asimov-significance | punzi | yield | efficiency-at-budget | evaluator, "punzi_a"?, "background_relative_uncertainty"?,
                 "aggregation"?: minimum | weighted | pareto, for several signals; "weights"?: {signal: number}, "evaluator"?: {"file", "sha256"}},
   "selection_rule": {"rule": best-figure-of-merit} | {"rule": smallest-use-within, "fraction": f}, with "scalar": minimum | weighted for pareto,
   "search": {"method": grid | nsga2 | knapsack | user-candidates, and "seed", "max_evaluations", "population"?, "stopping"?: {"generations", "minimum_gain"}
              for nsga2, "steps_per_budget"? for knapsack, "candidates": [{gene: value}] for user-candidates},
   "cross_fitting"?: {"folds", "seed", "minimum_effective_size", "bootstrap_replicas"}, instead of evaluation samples,
   "flatness_step"?: step to a neighbour as a part of the range of a gene (default 0.05), "registration"?: {"ref", "sha256"} of the decision record}
  NUMBER: a number, {"gene": name}, or CASES. CASES: {"gene": categorical gene, "cases": {option: what it stands for}}; also for a variable, a
          list of paths and a SIZE, so that one gene can choose the path set, k, or the event content with its size and offline variable.
  LOGIC:  {"op": threshold, "variable", "comparison": > >= < <=, "value": NUMBER} | {"op": and | or, "terms": [LOGIC]} |
          {"op": k-of-n, "k": NUMBER, "terms": [LOGIC]} | {"op": coincidence-veto, "terms": [LOGIC], "veto": LOGIC}
  SIZE:   {"bytes": number} | {"column": name, "factor"?, "offset_bytes"?}
  plateau: {"threshold": NUMBER, "abscissa": offset | ratio, "curves": [{"bin", "points": [{"x", "efficiency"}]}], "analysis_range": [low, high],
          "trigger_variable", "delta_plateau"?: 0.01, "turn_on_applied"?: true with "shape_uncertainty"}: the turn-on measured in the offline variable,
          at x = offline value - threshold, or offline value / threshold. For an offline cut that is one threshold.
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
- use = largest quantity/(budget (1 - headroom)); a design is feasible if use <= 1 and every plateau and live-fraction condition holds.
- plateau: the whole selected range is within delta_plateau of the largest efficiency of the range, in every bin. With turn_on_applied a cut on the
  turn-on is allowed, and the signal yield in the figure is lowered by the relative shape_uncertainty.
- Events that no design of the search space can accept are left out before the search; they stay in the sums of weights. The values do not change.
- grid: every combination. nsga2: design_search_lib. In both, and for every method, the front comes from all evaluated designs.
- knapsack: one subset gene, a yield or efficiency figure, no dead time from the menu. Dynamic program over budgets in steps, costs rounded up, so no
  budget is overfilled. The bound is the smaller one of the program with costs rounded down and of the relaxations to one budget. exact is
  stated only if the value reaches the bound. With too many budgets a greedy rule is used, and stated. If paths share events, values and costs do not
  add; then single costs are upper and marginal costs lower limits, so the choice stays feasible and the bound valid.
- Evaluation: the chosen design on the evaluation samples, or cross-fitting: each fold is evaluated with the design chosen on the others.
- Uncertainty of a figure: first-order propagation event by event over all samples, with the events that rate, live fraction and yields share.
  optimism = figure on the optimization sample - figure on the evaluation sample; its uncertainty is the quadratic sum of both, the spread
  over repetitions of the study. uncertainty_for_this_design holds the evaluation part alone, for the optimism of the design at hand. Cross-fitting shares events, so the whole procedure is repeated on bootstrap_replicas resampled event sets (0: unknown).
- flatness: figures of designs one step away in one gene, relative to the chosen one, on the evaluation sample, with the paired uncertainty.
Every figure from a sample that chose the design carries optimization_label "optimization-biased". The same events in both roles are refused: the
same file, or rows with equal contents beyond chance; with event_key, any shared key. A sample with the role measurement is refused.

Output: one JSON report. --out DIR also writes pareto.json, cutflow.json (cutflow/1 of the chosen offline selection, with event tables up to 200,000 events),
computational_run.json (its time is the start of the search) and trigger_design.json, a draft whose open leaves are in unresolved_inputs.
Exit codes: 0 ok; 1 refused, no feasible design, or a budget is exceeded on the evaluation sample; 2 bad input; 3 uproot is missing, or a verdict
or figure is unknown (status incomplete). Needs NumPy.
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
from trigger_selection_lib.model import Problem, Space, column_value, decide, evaluate, fired_paths, kept_probability, combine, read_sample, refuse_shared_events  # noqa: E402

TOOL = "skills/hep-detector/scripts/trigger_selection_optimize.py"
BIASED = "optimization-biased"
MAX_GRID = 1_000_000          # combinations
MAX_CELLS = 4_100_000         # table of the dynamic program: 2000 steps for each of two budgets
MIN_STEPS = 50                # coarser steps are not better than the greedy rule
FEW_EFFECTIVE_EVENTS = 10.0   # Kish size below which a value is flagged
CONVERGED = 1e-3              # [Proposal] relative gain of the hypervolume over the last generations that counts as none
CONVERGENCE_GENERATIONS = 10
MAX_TABLE_EVENTS = 200_000
SEARCH_SETTINGS = {"population": 100, "p_crossover": 0.9, "eta_c": 15, "eta_m": 20}  # as in Deb's code; mutation 1/number of genes


# -------------------------------------------------------------------------------------------------------- search
class SearchStopped(Exception):
    """the hypervolume does not grow any more"""


class Record:
    """Every evaluated design of one search, and the front of the feasible ones."""

    def __init__(self, problem, events):
        self.problem, self.events = problem, events
        self.calls, self.results, self.front, self.history = 0, {}, [], []
        self.bound = None         # knapsack
        self.stopped = "every design evaluated"

    def look_at(self, design) -> dict:
        self.calls += 1
        key = self.problem.design_key(design)
        if key not in self.results:
            result = evaluate(self.problem, self.events, design)
            better = [self.problem.objective.goodness(f) for f in result["figures"]]
            result["objectives"] = [math.inf if v is None else -v for v in better] + [result["use"]]
            self.results[key] = result
            if result["violation"] == 0 and result["figure"] is not None:
                self.add_to_front(result)
        return self.results[key]

    def add_to_front(self, result) -> None:
        point = result["objectives"]
        if not any(old["objectives"] == point or dominates(old["objectives"], point) for old in self.front):
            self.front = [old for old in self.front if not dominates(point, old["objectives"])] + [result]

    def reference_point(self) -> list:
        """Use 1, and half of the best figure of each signal (for a figure below 0, twice)."""
        best = [min(r["objectives"][k] for r in self.front) for k in range(len(self.problem.objective.signals))]
        return [v / 2 for v in best] + [1.0]

    def volume(self, front=None) -> float:
        return hypervolume([r["objectives"] for r in (self.front if front is None else front)], self.reference_point()) if self.front else 0.0

    def end_generation(self, stopping) -> None:
        self.history.append((self.calls, self.front))
        if stopping and len(self.history) > stopping["generations"]:
            last = self.volume()
            if last > 0 and last - self.volume(self.history[-1 - stopping["generations"]][1]) < stopping["minimum_gain"] * last:
                raise SearchStopped

    def choose(self) -> dict | None:
        """The design that the declared rule takes from the front."""
        if not self.front:
            return None
        good = self.problem.objective.goodness
        rule, best = self.problem.rule, max(good(r["figure"]) for r in self.front)
        if rule["rule"] == "smallest-use-within":
            return min((r for r in self.front if good(r["figure"]) >= rule["fraction"] * best), key=lambda r: (r["use"], -good(r["figure"])))
        return min(self.front, key=lambda r: (-good(r["figure"]), r["use"]))

    def summary(self) -> dict:
        results = self.results.values()
        report = {"evaluations": self.calls, "distinct_candidates": len(self.results), "feasible_candidates": sum(r["violation"] == 0 for r in results),
                  "candidates_without_a_figure": sum(r["figure"] is None for r in results), "stopped": self.stopped, "front_designs": len(self.front)}
        if self.front:
            volumes = [{"generation": i, "evaluations": calls, "hypervolume": self.volume(front)} for i, (calls, front) in enumerate(self.history)]
            report["hypervolume"] = {"value": self.volume(), "axes": [*self.problem.objective.signals, "use"], "reference_point": [*(-v for v in self.reference_point()[:-1]), 1.0]}
            if volumes:
                first = volumes[max(0, len(volumes) - 1 - CONVERGENCE_GENERATIONS)]["hypervolume"]
                gain = 1.0 - first / volumes[-1]["hypervolume"] if volumes[-1]["hypervolume"] > 0 else 1.0
                report["hypervolume"].update(history=volumes, gain_of_last_generations=gain, generations_compared=CONVERGENCE_GENERATIONS,
                                             converged=len(volumes) > CONVERGENCE_GENERATIONS and gain < CONVERGED)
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

    def evaluate_genome(genome) -> nsga2.Individual:
        design = {g.name: g.decode(genome[a:b]) for g, a, b in zip(record.problem.space.genes, ends, ends[1:], strict=False)}
        result = record.look_at(design)
        # a design without a figure is worse than any one that breaks a budget
        return nsga2.Individual(list(genome), result["objectives"], result["violation"] + (1e9 if result["figure"] is None else 0.0))
    generator = random.Random(f"first population {settings['seed']}")
    first = [nsga2.from_unit(flat, [generator.random() for _ in flat]) for _ in range(settings["population"])]
    options = {**SEARCH_SETTINGS, "population": settings["population"], "seed": settings["seed"], "p_mutation": 1.0 / len(flat), "generations": 10 ** 9}
    try:
        nsga2.run(flat, first, evaluate_genome, lambda genome: genome, lambda population: 0.0, options, settings["max_evaluations"],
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
    if any(np.any(events.weight < 0) for (kind, _), events in record.events.items() if kind != "rate"):
        raise Refusal("knapsack: negative signal weights, so the value of a menu can fall when a path is added; use nsga2")
    gene = problem.space.genes[0]
    options = gene.values

    def look(chosen) -> dict:
        return record.look_at({gene.name: tuple(p for i, p in enumerate(options) if i in chosen)})
    everything = set(range(len(options)))
    empty, full = look(set()), look(everything)
    alone, without = [look({i}) for i in everything], [look(everything - {i}) for i in everything]
    if empty["violation"] > 0:
        record.stopped = "the fixed paths alone break a budget"
        return
    limits = list(empty["uses"])
    room = np.array([1.0 - empty["uses"][k] for k in limits])
    most = np.array([[r["uses"][k] - empty["uses"][k] for k in limits] for r in alone]).reshape(len(options), len(limits))
    least = np.array([[full["uses"][k] - r["uses"][k] for k in limits] for r in without]).reshape(most.shape)
    value = np.array([r["figure"] - empty["figure"] for r in alone])
    last_value = np.array([full["figure"] - r["figure"] for r in without])
    scale = np.array([full["uses"][k] for k in limits])
    adds = bool(np.all(most - least <= 1e-10 * scale) and np.all(value - last_value <= 1e-10 * full["figure"]))
    least = most if adds else np.maximum(least - 1e-12 * scale, 0.0)
    useful = np.flatnonzero(value > 0)
    binding = [k for k in range(len(limits)) if room[k] <= 0 or most[useful, k].sum() > room[k]]  # the others hold with every path
    with np.errstate(divide="ignore", invalid="ignore"):
        most, least = (np.where(c > 0, c / room, 0.0)[np.ix_(useful, binding)] for c in (most, least))
    value = value[useful]
    solver, bounds = "dynamic program", [value.sum()] + [one_budget_bound(least[:, k], value) for k in range(len(binding))]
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
    bound = empty["figure"] + min(bounds)
    if bound <= best["figure"] * (1.0 + 1e-12):  # equal up to rounding
        bound = best["figure"]
    record.stopped = solver
    record.bound = {"solver": solver, "budgets_that_bind": [f"{q}, column {c}" for k in binding for q, c in [limits[k]]], "steps_per_budget": steps, "paths_add": adds,
                    "value": best["figure"], "upper_bound": bound, "gap": (bound - best["figure"]) / bound if bound > 0 else 0.0, "exact": bound == best["figure"]}


# -------------------------------------------------------------------------------------------- uncertainties
class Spread:
    """First-order influence of every event on the results of one design; events that several results share are added before squaring."""

    def __init__(self, problem, events, result):
        self.problem, self.events, self.result = problem, events, result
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

    def rate_uncertainty(self, name) -> float:
        u = self.contributions("rate", name)
        return math.sqrt(float(u @ u)) * self.events["rate", name].scale

    def bandwidth_uncertainty(self, name) -> float:
        source, bound, column = self.events["rate", name], self.result["bound"], self.problem.bins[name]["column"]
        total, known = np.zeros(source.reached), {}
        for stream, size in bound["sizes"].items():
            names = [p for p in bound["active"] if stream in self.problem.paths[p]["streams"]]
            share = kept_probability(*fired_paths(bound, names, column, source.columns, known), self.problem.model)
            if share is not None:
                total += source.weight_times_size(size) * share
        return math.sqrt(float(total @ total)) * source.scale

    def influence(self, gradient) -> dict:
        """{EventSet: change of a result by each event}; gradient: derivative of the result by the yield of each process."""
        out: dict = {}

        def add(source, front, rest) -> None:
            vector = out.setdefault(id(source), np.zeros(source.weight.size))
            vector[:source.reached] += front
            vector[source.reached:] += rest
        dead_time = self.problem.dead_time
        for name, entry in self.result["bins"].items():
            live, by_rate = entry["live_fraction"], 0.0
            for physics_process, slope in gradient.items():
                expected, eff = self.problem.processes[physics_process]["expected"][name], self.result["efficiencies"][physics_process].get(name)
                if eff is None or slope == 0:
                    continue
                source = self.events[physics_process, name]
                factor = slope * expected * live / source.total
                center = eff if source.generated is None else 0.0
                add(source, factor * source.weight[:source.reached] * (self.kept[physics_process, name] - center), -factor * center * source.weight[source.reached:])
                by_rate += slope * expected * eff
            if dead_time["model"] != "none" and dead_time["rate"] != "given" and by_rate:
                slope = -dead_time["tau_s"] * live ** (2 if dead_time["model"] == "non-paralyzable" else 1)
                source = self.events["rate", name]
                kept = self.kept["raw" if dead_time["rate"] == "before-prescales" else "rate", name]
                add(source, by_rate * slope * source.scale * source.weight[:source.reached] * kept, 0.0)
        return out

    def figure_influence(self) -> dict | None:
        """Influence on the figure of merit; None if it has no first-order uncertainty here."""
        yields, objective, factor = self.result["yields"], self.problem.objective, self.result["signal_factor"]
        center, gradient = self.result["figure"], {}
        for physics_process, value in yields.items():
            step = 1e-5 * abs(value) if value else 1e-9
            up, down = (objective.combined(objective.figures({**yields, physics_process: value + sign * step}, factor)) for sign in (1, -1))
            if center is None or up is None and down is None:
                return None
            gradient[physics_process] = (up - down) / (2 * step) if None not in (up, down) else (up - center) / step if down is None else (center - down) / step
        for physics_process, bins in self.result["efficiencies"].items():
            on = [b for b in bins if self.is_on(physics_process, b)]
            seen = {id(self.events[physics_process, b]): np.count_nonzero(self.contributions(physics_process, b)) for b in on}
            if gradient[physics_process] and on and sum(seen.values()) < 2:
                return None
        return self.influence(gradient)


def size_of(influence) -> float | None:
    return None if influence is None else math.sqrt(math.fsum(float(v @ v) for v in influence.values()))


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
    report.update(use=result["use"], within_constraints=result["violation"] == 0, yields=dict(result["yields"]), columns=[])
    if result["signal_factor"] != 1.0:
        report["signal_factor_from_turn_on_shape"] = result["signal_factor"]
    if result["plateau_shortfall"]:
        report["plateau_shortfall"] = result["plateau_shortfall"]
    for name in problem.columns:
        report["columns"].append({"column": name, "rate_hz": column_value(problem, result["bins"], name, "rate_hz"), "bandwidth_Bps": column_value(problem, result["bins"], name, "bandwidth_Bps"),
                                  "condition_bins": [{"id": b, **result["bins"][b]} for b in problem.members[name]]})
    return report


def describe_fully(problem, events, result, role) -> tuple:
    """(report with margins and uncertainties, influence of the events on the figure)."""
    report, spread = describe(problem, result, role), Spread(problem, events, result)
    influence = spread.figure_influence()
    report["figure_of_merit_uncertainty"] = unknown(size_of(influence))
    report["yield_uncertainties"] = {p: size_of(spread.influence({p: 1.0})) for p in problem.processes}
    report["effective_events"] = {p: {b: spread.effective_events(p, b) for b in result["efficiencies"][p] if spread.is_on(p, b)} for p in problem.processes}
    for column in report["columns"]:
        members = problem.members[column["column"]]
        clock = {b: problem.bins[b]["wall_clock_s"] for b in members}
        for entry in column["condition_bins"]:
            entry["effective_rate_events"] = spread.effective_events("rate", entry["id"])
            seen = entry["effective_rate_events"] > 0 or not result["bound"]["active"]
            entry["rate_uncertainty_hz"] = spread.rate_uncertainty(entry["id"]) if seen else "unknown"
            entry["bandwidth_uncertainty_Bps"] = spread.bandwidth_uncertainty(entry["id"]) if seen else "unknown"
        column["budget"] = {}
        budget = problem.columns[column["column"]]["budget"]
        for quantity, error in (("rate_hz", "rate_uncertainty_hz"), ("bandwidth_Bps", "bandwidth_uncertainty_Bps")):
            if quantity not in budget:
                continue
            allowed, value = budget[quantity] * (1.0 - budget["headroom"]), column[quantity]
            if problem.scope == "each-condition-bin":
                sigma = max(column["condition_bins"], key=lambda e: e[quantity])[error]
            else:
                errors = [e[error] for e in column["condition_bins"]]
                sigma = "unknown" if "unknown" in errors else math.sqrt(math.fsum((clock[b] * s) ** 2 for b, s in zip(members, errors, strict=True))) / math.fsum(clock.values())
            unseen = any(e[error] == "unknown" for e in column["condition_bins"])
            column["budget"][quantity] = {"limit": budget[quantity], "headroom": budget["headroom"], "allowed": allowed, "value": value, "uncertainty": sigma, "margin": allowed - value,
                                          "margin_in_uncertainties": (allowed - value) / sigma if sigma not in ("unknown", 0.0) else "unknown",
                                          "verdict": "exceeded" if value / allowed > 1.0 else "unknown" if unseen else "holds"}
    verdicts = [q["verdict"] for c in report["columns"] for q in c["budget"].values()]
    report["budgets"] = "exceeded" if "exceeded" in verdicts else "unknown" if "unknown" in verdicts else "hold" if verdicts else "none stated"
    return report, influence


def flatness(problem, events, chosen, influence) -> dict:
    """Figures one step away from the chosen design in one gene, on the evaluation sample."""
    center, rows = chosen["figure"], []
    for gene in problem.space.genes:
        for value in gene.neighbours(chosen["design"][gene.name], problem.flatness_step):
            result = evaluate(problem, events, {**chosen["design"], gene.name: value})
            row = {"gene": gene.name, "value": list(value) if isinstance(value, tuple) else value, "figure_of_merit": unknown(result["figure"]), "use": result["use"],
                   "within_constraints": result["violation"] == 0, "relative_figure": "unknown", "relative_uncertainty": "unknown"}
            if result["figure"] is not None and center:
                row["relative_figure"] = result["figure"] / center
                other = Spread(problem, events, result).figure_influence()
                if other is not None and influence is not None:
                    difference = {k: other.get(k, 0.0) / center - result["figure"] / center ** 2 * influence.get(k, 0.0) for k in {*other, *influence}}
                    row["relative_uncertainty"] = size_of(difference)
            rows.append(row)
    known = [abs(r["relative_figure"] - 1.0) for r in rows if r["relative_figure"] != "unknown"]
    return {"sample_role": "evaluation", "step": problem.flatness_step, "neighbours": rows, "largest_relative_change": max(known, default="unknown")}


def changed_events(events, change) -> dict:
    """The event sets after a change; a set that several bins share stays shared."""
    changed = {id(source): source for source in events.values()}
    changed = {key: change(source) for key, source in changed.items()}
    return {key: changed[id(source)] for key, source in events.items()}


def cross_fit(problem, events, settings, plan) -> dict:
    """Each fold evaluated with the design chosen on the others."""
    folds, count, values = [], plan["folds"], []
    salt = np.uint64(plan["seed"] * 2 + 1)

    def fold_of(source) -> np.ndarray:
        mixed = (source.keys ^ salt) * np.uint64(0xD6E8FEB86659FD93)
        return (mixed >> np.uint64(33)) % np.uint64(count)
    for k in range(count):
        training = changed_events(events, lambda source, k=k: source.part(fold_of(source) != k, 1.0 - 1.0 / count))
        held_out = changed_events(events, lambda source, k=k: source.part(fold_of(source) == k, 1.0 / count))
        if any(not s.total > 0 for part in (training, held_out) for (kind, _), s in part.items() if kind != "rate"):
            return {"folds": folds, "figure": None, "reason": f"fold {k} holds no events of a process"}
        chosen = search(problem, training, settings).choose()
        if chosen is None:
            return {"folds": folds, "figure": None, "reason": f"no feasible design without fold {k}"}
        folds.append((chosen["design"], held_out, evaluate(problem, held_out, chosen["design"])))
        values.append(folds[-1][2]["figure"])
    if None in values:
        return {"folds": folds, "figure": None, "reason": "the figure has no value in a fold"}
    return {"folds": folds, "figure": math.fsum(values) / count}


def report_cross_fit(problem, events, settings, plan, same_sample) -> dict:
    fitted = cross_fit(problem, events, settings, plan)
    rows, sizes, variances = [], [], []
    for k, (design, held_out, result) in enumerate(fitted["folds"]):
        report, influence = describe_fully(problem, held_out, result, "evaluation")
        spread = Spread(problem, held_out, result)
        for (kind, name) in held_out:
            if kind != "rate" and not spread.is_on(kind, name) or kind == "rate" and not result["bound"]["active"]:
                continue
            sizes.append((spread.effective_events(kind, name), f"{kind}, {name}, fold {k}"))
        variances.append(size_of(influence))
        rows.append({"fold": k, **report})
    size, place = min(sizes, default=(0.0, "none"))
    out = {"folds": plan["folds"], "seed": plan["seed"], "figure_of_merit": unknown(fitted["figure"]), "minimum_effective_size": plan["minimum_effective_size"],
           "smallest_effective_size": size, "smallest_effective_size_of": place, "large_enough": size >= plan["minimum_effective_size"],
           "fold_results": rows, "uncertainty_for_these_folds": "unknown", "figure_of_merit_uncertainty": "unknown", "optimism": "unknown", "optimism_uncertainty": "unknown",
           "bootstrap_replicas": plan["bootstrap_replicas"]}
    if "reason" in fitted:
        out["reason"] = fitted["reason"]
        return out
    if None not in variances:
        out["uncertainty_for_these_folds"] = math.sqrt(math.fsum(v ** 2 for v in variances)) / len(variances)
    out["optimism"] = same_sample - fitted["figure"]
    pairs = []
    for r in range(plan["bootstrap_replicas"]):
        generator = np.random.default_rng([plan["seed"], 1, r])
        replica = changed_events(events, lambda source, generator=generator: source.resampled(generator))
        chosen, again = search(problem, replica, settings).choose(), cross_fit(problem, replica, settings, plan)["figure"]
        if chosen is not None and again is not None:
            pairs.append((again, chosen["figure"] - again))
    if plan["bootstrap_replicas"]:
        out["bootstrap_replicas_used"] = len(pairs)
        if len(pairs) >= max(2, 0.9 * plan["bootstrap_replicas"]):
            out["figure_of_merit_uncertainty"], out["optimism_uncertainty"] = (float(s) for s in np.std(pairs, axis=0, ddof=1))
    return out


def cross_fit_budgets(problem, fitted) -> dict:
    """Mean over the folds of every budgeted quantity, against its limit."""
    verdicts = {}
    for i, name in enumerate(problem.columns):
        for quantity, row in (fitted["fold_results"][0]["columns"][i]["budget"] if fitted["fold_results"] else {}).items():
            value = math.fsum(f["columns"][i][quantity] for f in fitted["fold_results"]) / len(fitted["fold_results"])
            unseen = any(f["columns"][i]["budget"][quantity]["uncertainty"] == "unknown" for f in fitted["fold_results"])
            verdicts[f"{quantity}, column {name}"] = {"value": value, "allowed": row["allowed"], "margin": row["allowed"] - value,
                                                       "verdict": "exceeded" if value > row["allowed"] else "unknown" if unseen else "holds"}
    return verdicts


def read_events(doc, problem, base) -> tuple:
    """({role: {(process or "rate", bin): EventSet}}, samples, warnings)."""
    entries = items(doc["samples"], "samples")
    roles = {s.get("role") for s in entries if isinstance(s, dict)}
    if "measurement" not in roles and "optimization" not in roles:
        raise InputError("samples: samples with the role optimization are needed")
    if "evaluation" in roles and "cross_fitting" in doc:
        raise InputError("give either evaluation samples or cross_fitting")
    keep_keys = "evaluation" in roles or "cross_fitting" in doc
    samples = [read_sample(s, i, problem, base, keep_keys) for i, s in enumerate(entries)]
    distinct([s.entry["id"] for s in samples], "samples")
    warnings = refuse_shared_events(samples)
    for s in samples:
        s.keys = {}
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
    fields(plan, "cross_fitting", ("folds", "seed", "minimum_effective_size", "bootstrap_replicas"))
    if whole(plan["folds"], "cross_fitting.folds", low=2) > 100:
        raise InputError("cross_fitting.folds: at most 100")
    whole(plan["seed"], "cross_fitting.seed")
    number(plan["minimum_effective_size"], "cross_fitting.minimum_effective_size", above=0)
    if whole(plan["bootstrap_replicas"], "cross_fitting.bootstrap_replicas") in range(1, 20):
        raise InputError("cross_fitting.bootstrap_replicas: 0, or at least 20")
    return plan


def optimize(doc, base=".") -> tuple:
    """(report, everything that the output files need)."""
    problem = Problem(doc, base)
    settings, plan = read_search(doc["search"], problem), read_cross_fitting(doc.get("cross_fitting"))
    events, samples, warnings = read_events(doc, problem, base)
    labels = sorted({v for s in samples for v in s.entry["status"]} | set(problem.objective.table["status"] if problem.objective.table else ()))
    if any(s.entry.get("source_class") == "simulation" for s in samples) and "provisional" not in labels:
        labels.append("provisional")
        warnings.append("the rates come from simulation: the label provisional is added")
    record = search(problem, events["optimization"], settings)
    summary = record.summary()
    if summary.get("hypervolume", {}).get("converged") is False:
        warnings.append("the hypervolume still grew in the last generations: more evaluations can give a better design")
    if record.bound and not record.bound["exact"]:
        warnings.append(f"the choice is not proved to be the best one: at most {100 * record.bound['gap']:.3g} % below the bound")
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
    if chosen is None:
        report.update(status="failed", feasible=False)
        without = [r for r in record.results.values() if r["violation"] == 0]
        if without:
            report["reason"] = "designs within the constraints exist, but none has a figure of merit (no background event, a negative yield, or outside the evaluator table)"
        else:
            nearest = min(record.results.values(), key=lambda r: r["violation"])
            report.update(reason="no evaluated design keeps every budget and condition", nearest_design=describe(problem, nearest, "optimization"))
        return report, None
    outcome = judge(problem, events, settings, plan, chosen, report)
    return report, {"problem": problem, "settings": settings, "samples": samples, "events": events, "chosen": chosen, "record": record, "outcome": outcome}


def judge(problem, events, settings, plan, chosen, report) -> dict:
    """Adds the chosen design with its evaluation, optimism, flatness and verdict; returns the evaluation of the design, if any."""
    warnings, judged = report["warnings"], events.get("evaluation")
    here, influence = describe_fully(problem, events["optimization"], chosen, "optimization")
    report["chosen"] = {"design": here["design"], "optimization": here}
    open_points, evaluated, verdict = [], None, here["budgets"]
    if judged:
        evaluated = evaluate(problem, judged, chosen["design"])
        there, own = describe_fully(problem, judged, evaluated, "evaluation")
        report["chosen"]["evaluation"] = there
        verdict = there["budgets"]
        sigma, sigma_here = there["figure_of_merit_uncertainty"], here["figure_of_merit_uncertainty"]
        known = evaluated["figure"] is not None
        report["optimism"] = {"value": chosen["figure"] - evaluated["figure"] if known else "unknown",
                              "uncertainty": math.hypot(sigma, sigma_here) if "unknown" not in (sigma, sigma_here) else "unknown", "uncertainty_for_this_design": sigma,
                              "method": "first-order propagation on both disjoint samples, added in quadrature"}
        report["flatness"] = flatness(problem, judged, evaluated, own) if known else "unknown"
        if not known:
            open_points.append("the figure of merit has no value on the evaluation sample")
        if evaluated["live_fraction_shortfall"]:
            verdict = "exceeded"
            warnings.append("the live fraction is below its minimum on the evaluation sample")
        subject = there
    elif plan:
        fitted = report["cross_fitting"] = report_cross_fit(problem, events["optimization"], settings, plan, chosen["figure"])
        report["optimism"] = {"value": fitted["optimism"], "uncertainty": fitted["optimism_uncertainty"], "method": "whole procedure repeated on resampled events"}
        report["flatness"] = "unknown"
        rows = fitted["budgets"] = cross_fit_budgets(problem, fitted)
        states = {r["verdict"] for r in rows.values()}
        verdict = "exceeded" if "exceeded" in states else "unknown" if "unknown" in states or fitted["figure_of_merit"] == "unknown" else verdict
        if fitted["figure_of_merit"] == "unknown":
            open_points.append(f"cross-fitting gives no value: {fitted['reason']}")
        elif not fitted["large_enough"]:
            open_points.append(f"the smallest effective size of a fold is {fitted['smallest_effective_size']:.3g} ({fitted['smallest_effective_size_of']}), below the declared minimum")
        if fitted["optimism_uncertainty"] == "unknown":
            warnings.append("the optimism of the cross-fitting has no uncertainty: set bootstrap_replicas")
        subject = here
    else:
        warnings.append("no evaluation sample and no cross-fitting: every figure is optimization-biased, and the budgets are only known on the sample that chose the design")
        subject = here
    few = [f"{p}, {b}" for p, sizes in subject["effective_events"].items() for b, n in sizes.items() if n < FEW_EFFECTIVE_EVENTS]
    few += [f"rate, {e['id']}" for c in subject["columns"] for e in c["condition_bins"] if e["effective_rate_events"] < FEW_EFFECTIVE_EVENTS]
    if few:
        warnings.append(f"fewer than {FEW_EFFECTIVE_EVENTS:g} effective events after the selection ({'; '.join(few)}): values and uncertainties are only rough")
    if verdict == "unknown":
        open_points.append("a budget cannot be judged: no event of a rate sample is kept, so the rate is only known to be small")
    report["feasible"] = "not-evaluated" if not judged and not plan and verdict != "unknown" else {"exceeded": False, "unknown": "unknown"}.get(verdict, True)
    report["budget_verdict"] = {"exceeded": "holds on the optimization sample, EXCEEDED on the events that did not choose the design", "unknown": "unknown"}.get(
        verdict, "holds on the optimization sample; not evaluated on other events" if not judged and not plan else "holds on both")
    if verdict == "exceeded":
        report["status"] = "failed"
        report["reason"] = "a budget or condition fails on the events that did not choose the design; the design is not feasible: enlarge the headroom and repeat the search on new samples"
    elif open_points:
        report["status"] = "incomplete"
    report["open_points"] = open_points
    return {"evaluated": evaluated}


# ----------------------------------------------------------------------------------------------- output files
def write_json(path, document) -> str:
    """Writes the document; the sha256 of the file."""
    raw = (json.dumps(plain(document), indent=1, allow_nan=False) + "\n").encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def reference(path, root) -> str:
    """A path as artifacts name it: relative to the project root if it lies inside."""
    path = Path(path).resolve()
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()


def cutflow(problem, samples, result, role, out) -> dict:
    """cutflow/1 of one design: all events, trigger, then each offline cut; weights are expected yields. Writes the event tables."""
    names = ["all", "trigger"]
    for cut in problem.offline:
        names.append(cut["id"] if cut["id"] not in names else f"offline_{cut['id']}")
    texts = ["every event of the sample; weight = expected number in the wall-clock time",
             "kept by a path that counts for the process; the step weight holds the prescales and the live fraction"]
    texts += [json.dumps(cut["logic"]) + (f" at {json.dumps(public_design(result['design']))}" if problem.space.genes else "") for cut in problem.offline]
    steps = [{"name": n, "kind": "selection" if i else "initial", "parent": names[i - 1] if i else None, "definition": t} for i, (n, t) in enumerate(zip(names, texts, strict=True))]
    entries, bound = [], result["bound"]
    for physics_process, entry in problem.processes.items():
        used = [s for s in samples if s.entry["role"] == role and s.entry.get("process") == physics_process]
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
        sample = {"name": physics_process, "kind": "mc", "status_label": used[0].entry["status"][0], "weights": "signed" if np.any(first < 0) else "non-negative", "accumulation": "float64",
                  "generator": f"samples {', '.join(s.entry['id'] for s in used)} of {TOOL}",
                  "normalization": {"applied": True, "kind": "live-time", "description": "rate per unit of live time x wall-clock time; the live fraction enters at the step trigger"},
                  "process_role": entry["kind"], "yields": yields}
        if first.size <= MAX_TABLE_EVENTS:
            path = out / f"cutflow_{physics_process}.csv"
            with path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream)
                writer.writerow(["event", "weight", *names[1:], "trigger_weight"])
                writer.writerows(zip(range(first.size), first.tolist(), *(d.astype(int).tolist() for d in decisions), after.tolist(), strict=True))
            sample["events"] = {"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "format": "csv", "key_columns": ["event"], "weight_column": "weight",
                                "flag_semantics": "predicate", "flag_columns": {n: n for n in names[1:]}, "step_weight_columns": {"trigger": "trigger_weight"}}
        entries.append(sample)
    return {"schema": "cutflow/1", "cutflow_id": f"{problem.id}-{role}", "steps": steps, "samples": entries, "required_extensions": []}


def contract_logic(node) -> dict:
    """A decided LOGIC in the form of the contract, which has only >= and <=."""
    op, terms, extra = node if node[0] != "threshold" else (node[0], None, None)
    if op == "threshold":
        _, variable, comparison, value = node
        value = {">": lambda: math.nextafter(value, math.inf), "<": lambda: math.nextafter(value, -math.inf)}.get(comparison, lambda: value)()
        return {"op": op, "variable": variable, "comparison": comparison[0] + "=", "value": value, "unit": "unknown"}
    out = {"op": op, "terms": [contract_logic(t) for t in terms]}
    if op == "k-of-n":
        out.update(k=extra, n=len(terms))
    elif op == "coincidence-veto":
        out.update(veto=contract_logic(extra), random_veto_loss="unknown", veto_self_inefficiency="unknown")
    if op in ("k-of-n", "coincidence-veto"):
        out.update(accidentals=dict.fromkeys(ACCIDENTAL_FIELDS, "unknown"), channel_independence={"assumption": "unknown", "test": {"method": "unknown", "result": "unknown"}})
    return out


def logic_variables(node) -> set:
    if node[0] == "threshold":
        return {node[1]}
    return set().union(*(logic_variables(t) for t in node[1])) | (logic_variables(node[2]) if node[0] == "coincidence-veto" else set())


def pattern_table(problem, sources, result, column) -> dict:
    """Rate of every combination of fired paths before the prescales, the mean over [(event set, share of the time)]."""
    bound, active, found = result["bound"], result["bound"]["active"], {}
    for source, part in sources:
        known: dict = {}
        fired = np.array([decide(bound["logic"][name], source.columns, known) for name in active]).reshape(len(active), source.reached)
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
    ordered = [sorted((bins[b]["interval"] or [0, 0]) for b in members) for _, members in columns.values()]
    if all(b["interval"] for b in bins.values()) and all(a[1] == b[0] for part in ordered for a, b in itertools.pairwise(part)):
        low, high = min(b["interval"][0] for b in bins.values()), max(b["interval"][1] for b in bins.values())
        axis = {"name": variable["name"], "unit": variable["unit"], "low": low, "high": high}
        return axis, {b: {"low": e["interval"][0], "high": e["interval"][1]} for b, e in bins.items()}, columns
    return {"name": "condition_bin", "values": list(bins)}, {b: {"values": [b]} for b in bins}, columns


def merged_interval(intervals) -> dict:
    if "values" in intervals[0]:
        return {"values": [v for i in intervals for v in i["values"]]}
    return {"low": min(i["low"] for i in intervals), "high": max(i["high"] for i in intervals)}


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
    rates = []
    for name, (column, members) in columns.items():
        report_role = next((c for c in (report["chosen"].get("evaluation") or report["chosen"]["optimization"])["columns"] if c["column"] == column))
        rows = [b for b in report_role["condition_bins"] if b["id"] in members]
        clock = [problem.bins[b["id"]]["wall_clock_s"] for b in rows]

        def mean(key, rows=rows, clock=clock):
            return math.fsum(t * r[key] for t, r in zip(clock, rows, strict=True)) / math.fsum(clock)

        def error(key, rows=rows, clock=clock):
            values = [r[key] for r in rows]
            return "unknown" if "unknown" in values else math.sqrt(math.fsum((t * v) ** 2 for t, v in zip(clock, values, strict=True))) / math.fsum(clock)
        stage = {"stage": "trigger", "or_rate_hz": mean("rate_hz"), "or_rate_uncertainty_hz": error("rate_uncertainty_hz"), "bandwidth_Bps": mean("bandwidth_Bps"),
                 "bandwidth_uncertainty_Bps": error("bandwidth_uncertainty_Bps")}
        stage["pattern_table"] = pattern_table(problem, [(judged["rate", b["id"]], t / math.fsum(clock)) for b, t in zip(rows, clock, strict=True)], result, column)
        rates.append({"column": name, "stages": [stage]})
    bindings = []
    for cut in problem.offline:
        plateau = cut.get("plateau")
        if plateau is None:
            continue
        logic, bound_cut = contract_logic(bind_cut(cut, result["design"])), {"id": cut["id"], "unit": "unknown", "trigger_variables": [plateau["trigger_variable"]]}
        users = [p for p in active if problem.paths[p]["role"] == "physics" and plateau["trigger_variable"] in logic_variables(bound["logic"][p])]
        if not users:
            continue
        low, high = plateau["analysis_range"]
        bound_cut.update(variable=logic["variable"], paths=users, analysis_range={"low": low, "high": high}, cut={"low" if logic["comparison"] == ">=" else "high": logic["value"]},
                         object_multiplicity="unknown", delta_plateau=plateau.get("delta_plateau", 0.01),
                         turn_on={"model": "unknown", "bins": [{"bin": c["bin"], "curve": c["curve"]} for c in problem.placed_curves(plateau, result["design"])]})
        if plateau.get("turn_on_applied"):
            bound_cut.update(turn_on_applied=True, shape_uncertainty=plateau["shape_uncertainty"])
        bindings.append(bound_cut)
    objective = problem.objective
    signals = [{"id": s, **({"weight": objective.weights[s]} if objective.weights else {})} for s in objective.signals]
    kinds = {"real": "continuous", "integer": "integer"}
    search_space = [{"name": g.name, "kind": kinds.get(g.type, "categorical"), **({"low": g.low, "high": g.high} if g.type in kinds else {"values": list(g.values)})} for g in problem.space.genes]
    ids = {role: [s.entry["id"] for s in work["samples"] if s.entry["role"] == role] for role in ("optimization", "evaluation")}
    rate_samples = [s for s in work["samples"] if s.entry["kind"] == "rate" and s.entry["role"] == ("evaluation" if ids["evaluation"] else "optimization")]
    crossed = report.get("cross_fitting")
    optimism, flat = report["optimism"], report["flatness"]
    extension = {
        "schema": "trigger-design/1-rc", "mode": "new",
        "conditions": {"variables": [axis], "bins": [{"id": b, "intervals": {axis["name"]: intervals[b]}, "wall_clock_s": e["wall_clock_s"]} for b, e in problem.bins.items()]},
        "prescale_columns": [{"id": name, "intervals": {axis["name"]: merged_interval([intervals[b] for b in members])},
                              "prescales": {p: Space.resolve(problem.columns[column]["prescales"][p], result["design"]) for p in active}} for name, (column, members) in columns.items()],
        "graph": {"stages": [{"id": "trigger", "kind": "unknown", "after": [], "budget": budget, "dead_time": dead_time}],
                  "streams": [{"id": s, "event_content": "unknown", "event_size_bytes": size[2] if size[0] is None else "unknown"} for s, size in bound["sizes"].items()]},
        "paths": paths,
        "samples": [{"id": s.entry["id"], "origin": s.entry["origin"], "roles": ["rate"] * (s in rate_samples) + [s.entry["role"]],
                     "file": {"ref": reference(s.path, root), "sha256": s.sha256} if s.path else {"ref": reference(work["input"], root), "sha256": work["input_sha256"]} if not ids["evaluation"] else "unknown",
                     "release_id": s.entry.get("release_id", "unknown")} for s in work["samples"]],
        "rate_estimate": {"source_class": next(s.entry["source_class"] for s in rate_samples), "samples": [s.entry["id"] for s in rate_samples],
                          "extrapolation": {"form": "none: the rates of the samples", "relative_uncertainty": "unknown"},
                          "columns": rates, "live_time": [{"stage": "trigger", "condition_bin": b, "input_rate_hz": e["input_rate_hz"]} for b, e in result["bins"].items()]},
        "efficiency_plan": [{"id": f"efficiency_of_{p}", "path": p, "method": "unknown", "bias_check": {"status": "planned", "method": "unknown"},
                             "sizing": {"samples": "not-applicable", "prescale": "unknown", "bins": [{"bin": "all", "target_sigma": "unknown", "efficiency": "unknown", "signal_probes": "unknown"}]}} for p in active if problem.paths[p]["role"] == "physics"],
        "objective": {"family": "multi-signal" if len(signals) > 1 else "single-signal", "figure_of_merit": "unknown" if objective.table else objective.kind,
                      **({"aggregation": objective.aggregation} if len(signals) > 1 else {}), "signals": signals,
                      "live_fraction": {"included": True, "evaluation": "summed-over-condition-bins", "rate": "input-rate", "time": "wall-clock", "within_bin_term": "unknown"}, "registration": problem.registration},
        "optimization": {"search_space": search_space, "method": settings["method"], "evaluations": report["search"]["evaluations"], "optimization_samples": ids["optimization"],
                         "evaluation_samples": ids["evaluation"] or ids["optimization"], "search_run": files["search_run"], "pareto_file": files["pareto_file"], "selection_rule": json.dumps(problem.rule),
                         "optimism": {k: optimism[k] for k in ("value", "uncertainty")},
                         "flatness": {"description": "largest relative change of the figure of merit one step away in one gene, on the evaluation sample", "value": flat if flat == "unknown" else flat["largest_relative_change"]},
                         "figure_of_merit_uncertainty": crossed["figure_of_merit_uncertainty"] if crossed else report["chosen"]["evaluation"]["figure_of_merit_uncertainty"]}}
    if crossed:
        extension["optimization"]["cross_fitting"] = {"folds": crossed["folds"], "minimum_effective_size": crossed["minimum_effective_size"], "effective_size": crossed["smallest_effective_size"]}
    if bindings:
        extension["offline_binding"] = bindings
    return extension, remarks


def bind_cut(cut, design) -> tuple:
    return "threshold", Space.resolve(cut["logic"]["variable"], design), cut["logic"]["comparison"], Space.resolve(cut["logic"]["value"], design)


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


def write_files(work, report, args, doc) -> list:
    """The output files of --out; returns their names."""
    out, problem = args.out, work["problem"]
    root = (args.root or out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    status = artifact_labels(report["status"], report["status_labels"])
    pareto = {"problem_id": problem.id, "status": status, "optimization_label": BIASED, "figure_of_merit": report["figure_of_merit"], "front": report["front"]}
    hashes = {"pareto.json": write_json(out / "pareto.json", pareto)}
    role = "evaluation" if "evaluation" in work["events"] else "optimization"
    entries = [(i, s) for i, s in enumerate(doc["samples"]) if s["role"] == role and s["kind"] != "rate"]
    whole_samples = [read_sample(s, i, problem, args.input.parent, False, cull=False) for i, s in entries]
    hashes["cutflow.json"] = write_json(out / "cutflow.json", cutflow(problem, whole_samples, work["outcome"]["evaluated"] or work["chosen"], role, out))
    hashes.update({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (out / f"cutflow_{physics_process}.csv" for physics_process in problem.processes) if p.is_file()})
    manifest = [{"path": reference(args.input, root), "sha256": work["input_sha256"]}] + [{"path": reference(s.path, root), "sha256": s.sha256} for s in work["samples"] if s.path]
    if "evaluator" in doc["objective"]:
        manifest.append({"path": reference(args.input.parent / doc["objective"]["evaluator"]["file"], root), "sha256": doc["objective"]["evaluator"]["sha256"]})
    command = [sys.executable, str(Path(__file__).resolve()), *work["arguments"]]
    code = exit_code(report["status"])
    run = {"input_manifest": manifest, "tools": [{"name": "trigger_selection_optimize", "version": plugin_release()}], "commands": [" ".join(command)], "argv": command,
           "script_sha256": {command[1]: hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}, "environment": repro.environment(numpy=np.__version__),
           "seeds": {k: v["seed"] for k, v in (("search", doc["search"]), ("cross_fitting", doc.get("cross_fitting", {}))) if "seed" in v}, "tolerances": {}, "exit_status": code,
           "output_hashes": {reference(out / name, root): digest for name, digest in hashes.items()}}
    run_status = [*status, "failed"] if code and "failed" not in status else status
    run_digest = write_json(out / "computational_run.json", envelope("computational-run", f"{problem.id}-search-run", "search of a trigger and offline selection", run, args.created,
                                                                      [{"ref": m["path"], "sha256": m["sha256"]} for m in manifest], [{"ref": reference(out / n, root), "sha256": d} for n, d in hashes.items()], run_status))
    names = [*hashes, "computational_run.json"]
    if "optimism" not in report:
        report["warnings"].append("no trigger_design.json: a draft needs evaluation samples or cross_fitting")
        return names
    files = {"search_run": {"ref": reference(out / "computational_run.json", root), "sha256": run_digest}, "pareto_file": {"ref": reference(out / "pareto.json", root), "sha256": hashes["pareto.json"]}}
    extension, remarks = draft_design(work, report, files, root)
    open_inputs = unknown_places(plain(extension)) + remarks + ["robustness: variations of the rates are not studied by the optimizer"]
    if "offline_binding" not in extension:
        open_inputs.append("offline_binding: no offline cut has a plateau")
    if report["status"] == "failed":
        open_inputs.append("budget: exceeded on the evaluation sample; this design must not be used")
    draft_status = status if extension["rate_estimate"]["source_class"] != "simulation" or "provisional" in status else [*status, "provisional"]
    write_json(out / "trigger_design.json", envelope("trigger-design", f"{problem.id}-trigger-design", "draft of a trigger and offline selection", extension, args.created,
                                                     [files["search_run"], files["pareto_file"]], [], draft_status, open_inputs))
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
                work.update(input=args.input, input_sha256=hashlib.sha256(args.input.read_bytes()).hexdigest(), arguments=argv if argv is not None else sys.argv[1:])
                try:
                    report["files"] = {"folder": str(args.out), "names": write_files(work, report, args, doc)}
                except OSError as exc:
                    raise InputError(f"cannot write to {args.out}: {exc}") from None
        return report
    report = run_tool(compute, args.input, report_head(args.input))
    print(json.dumps(report, indent=1))
    return exit_code(report["status"])


if __name__ == "__main__":
    sys.exit(main())

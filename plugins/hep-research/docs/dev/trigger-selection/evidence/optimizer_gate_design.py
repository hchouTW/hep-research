"""E1 and P1: toy problems with known optima, the reference judge of the gate, and the proof that the gate has power.

Written before `trigger_selection_optimize.py` exists; this file never imports it. A gate module may import from here
`toy_problem`, `evaluate`, `judge_design`, `judge_front`, `judge_bound`, `performance_problem` and `performance_values`.

Every event variable is digitized: level = floor(16 x) clipped to 0..127, value (level + 1/2)/16 as float32. A cut
"value > threshold" then changes only where the threshold passes a level, so that a scan over the multiples of 1/16 visits every
possible selection and finds the exact optimum over the events. Weights are multiples of 1/1024 and sizes are whole
bytes, so that sums of weights do not depend on the order of the events.

continuous    three prescaled paths, one threshold each, and one offline cut; maximize the Asimov significance
categorical   path set, k of 4 layers, event content, two thresholds and an offline cut; maximize the Punzi figure
knapsack      24 paths with a stream of their own; maximize the covered signal families

Rates are the OR rate of the menu after independent prescales; live fraction = 1/(1 + rate*dead time) in each prescale column. The
use of a design is its largest rate or bandwidth, over the columns, divided by budget*(1 - headroom); feasible: use <= 1.
"""
import functools
import hashlib
import math
import os
import pathlib
import random
import subprocess
import sys
import time

import numpy as np

from evidence_common import fraction, run_command_line, run_parallel
from trigger_kernel_benchmark import evaluate_candidate, evaluate_candidate_unblocked, make_problem, time_kernel

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[4] / "skills/hep-detector/scripts"))
from design_search_lib import hypervolume as library_hypervolume  # noqa: E402
from design_search_lib import nsga2  # noqa: E402

STEPS_PER_UNIT = 16                     # levels per unit of a variable, and scan points per unit of a threshold
LOWEST = 16                             # level index of the lower end 1.0 of every threshold range
TRIGGER_STEPS, OFFLINE_STEPS = 57, 41   # thresholds 1.0 to 4.5, offline cut 1.0 to 3.5
HEADROOM = 0.1
ROLES = ("optimization", "evaluation")
GATE_SEEDS = (7301, 7302, 7303, 7304, 7305)
DATA_SEEDS = {"continuous": (7310, 7311), "categorical": (7324, 7325), "knapsack": (7350, 7351)}  # one per role
EVALUATION_BUDGET = {"continuous": 6000, "categorical": 12000}
REFERENCE_FRACTION = 0.5                # the hypervolume counts figures of merit above this part of the optimum
REQUIRED = 0.99
VALUE_TOLERANCE = 1e-9
PATH_SETS = (("layers", "energy"), ("layers-and-energy",), ("energy", "pair-and-energy"),
             ("layers", "energy", "pair-and-energy"))
MULTIPLICITIES = (2, 3, 4)
CONTENTS = (("full", 1.0, 0), ("reduced", 0.3, 0), ("minimal", 0.0, 8000))  # name, share of the size, added bytes
PUNZI_A = 3.0
FAMILIES = 24


# ---------------------------------------------------------------- events

def digitize(x):
    return np.clip(np.floor(x * STEPS_PER_UNIT), 0, 127).astype(np.uint8)


def level_value(level):
    return (level.astype(np.float32) + np.float32(0.5)) / np.float32(STEPS_PER_UNIT)


def dyadic(weight):
    return np.rint(weight * 1024) / 1024


def continuous_events(generator):
    """Three correlated trigger variables; signal and background events come in three topologies."""
    samples = {"rate": [], "signal": [], "background": []}
    for input_rate in (4.0e4, 1.6e5):
        z = generator.standard_normal((4, 30_000))
        z[0] += 1.0                     # enhanced bias, undone by the weight
        x = 1.0 + 0.9 * z[0] + math.sqrt(0.19) * z[1:4]
        samples["rate"].append({"levels": digitize(x), "weight": dyadic(input_rate / 30_000 * np.exp(0.5 - z[0]))})
    for kind, events, shift, offline_mean, shares in (
            ("signal", 10_000, 1.2, 3.0, ((0.5, 0.75), (0.2, 0.7))),
            ("background", 20_000, 0.48, 2.2, ((0.34, 0.67), (0.34, 0.67)))):
        for low, high in shares:
            z = generator.standard_normal((5, events))
            u = generator.random(events)
            topology = (u >= low).astype(int) + (u >= high)
            x = [1.6 + shift * (topology == j) + 0.64 * z[0] + 0.48 * z[j + 1] for j in range(3)]
            x.append(offline_mean + 0.4 * z[0] + 0.8 * math.sqrt(0.75) * z[4])
            samples[kind].append({"levels": digitize(np.stack(x)), "weight": dyadic(np.exp(0.3 * z[0]))})
    return samples


def categorical_events(generator):
    """Four layers and an energy; the offline variable is known worse when less of the event is kept."""
    samples = {"rate": [], "signal": [], "background": []}

    def draw(events, latent_shift, track_share, layer_shift, energy_shift, offline_mean):
        z = generator.standard_normal((8, events))
        u = generator.random((9, events))
        z[0] += latent_shift
        track = u[0] < track_share      # crosses all layers; each layer sees it with probability 0.8
        layers = 1.0 + 0.3 * z[0] + 0.7 * z[1:5] + layer_shift * (track & (u[1:5] < 0.8)) + 2.0 * (u[5:9] < 0.15)
        energy = 1.0 + 0.48 * z[0] + 0.64 * z[5] + energy_shift * ~track
        offline = offline_mean + 0.3 * z[0] + 0.6 * z[6]
        return {"layers": np.sort(digitize(layers), axis=0)[::-1],     # largest amplitude first
                "energy": digitize(energy),
                "offline": np.stack([digitize(offline + smearing * z[7]) for smearing in (0.0, 0.3, 1.2)]),
                "size": np.rint(1000 * (60 + 30 * np.maximum(energy, 0.0)))}, z[0]

    for input_rate in (4.0e4, 1.0e5):
        sample, latent = draw(20_000, 1.0, 0.03, 2.0, 0.0, 2.0)
        samples["rate"].append(dict(sample, weight=dyadic(input_rate / 20_000 * np.exp(0.5 - latent))))
    for kind, events, layer_shift, energy_shift, offline_mean, shares in (
            ("signal", 8_000, 2.2, 2.0, 3.2, (0.65, 0.75)), ("background", 12_000, 1.8, 1.4, 2.3, (0.6, 0.4))):
        for share in shares:
            sample, latent = draw(events, 0.0, share, layer_shift, energy_shift, offline_mean)
            samples[kind].append(dict(sample, weight=dyadic(np.exp(0.3 * latent))))
    return samples


def knapsack_menu():
    """Thresholds, sizes, importances and prescales of the 24 paths; the same for both roles."""
    generator = np.random.default_rng(DATA_SEEDS["knapsack"][0])
    threshold = np.rint(generator.uniform(2.6, 4.2, FAMILIES) * STEPS_PER_UNIT) / STEPS_PER_UNIT
    size = np.rint(generator.uniform(20, 120, FAMILIES))
    importance = np.rint(generator.uniform(0.7, 1.3, FAMILIES) * np.sqrt(size * np.exp(-1.2 * (threshold - 3.4))) * 10) / 100
    prescale = np.stack([generator.choice([1, 1, 2], FAMILIES), generator.choice([1, 2, 4], FAMILIES)])
    offset = generator.uniform(-0.5, 1.2, FAMILIES)
    return {"threshold": threshold, "size": size, "importance": importance, "prescale": prescale, "signal_offset": offset}


def knapsack_events(generator, menu):
    samples = {"rate": [], "signal": []}
    group = np.arange(FAMILIES) % 4
    for input_rate in (2.0e4, 6.0e4):
        z = generator.standard_normal((FAMILIES + 5, 20_000))
        z[0] += 1.0
        x = 1.5 + 0.8 * (0.5 * z[0] + 0.5 * z[1 + group] + math.sqrt(0.5) * z[5:])
        samples["rate"].append({"levels": digitize(x), "size_factor": np.rint(100 * np.exp(0.3 * z[0])),
                                "weight": dyadic(input_rate / 20_000 * np.exp(0.5 - z[0]))})
    own = menu["threshold"][:, None] + menu["signal_offset"][:, None] + 0.8 * generator.standard_normal((FAMILIES, 500))
    samples["signal"].append({"levels": digitize(own)})     # row i: 500 unweighted events of family i, variable of path i
    return samples


def toy_problem(name):
    """The whole problem: samples of both roles, budgets, prescales and normalizations."""
    problem = {"name": name, "headroom": HEADROOM}
    if name == "continuous":
        draw_events = continuous_events
        problem.update(
            prescales=({"a": 1, "b": 1, "c": 2}, {"a": 1, "b": 2, "c": 10}), wall_clock_s=(1.0e5, 2.0e5),
            rate_budget_hz=(1000.0, 2000.0), bandwidth_budget=None, dead_time_s=1.0e-3,
            signal_per_live_second=(2.6e-3, 6.0e-4), background_per_live_second=(2.0e-2, 7.5e-3))
    elif name == "categorical":
        draw_events = categorical_events
        problem.update(
            prescales=({"layers": 1, "energy": 1, "layers-and-energy": 1, "pair-and-energy": 1},
                       {"layers": 1, "energy": 2, "layers-and-energy": 1, "pair-and-energy": 2}), wall_clock_s=(1.0e5, 2.0e5),
            rate_budget_hz=(1100.0, 640.0), bandwidth_budget=(1.0e7, 5.5e7), dead_time_s=3.0e-4,
            signal_per_live_second=(3.0e-3, 1.5e-3), background_per_live_second=(3.0e-3, 1.5e-3))
    else:
        menu = knapsack_menu()
        problem.update(menu=menu, prescales=tuple(menu["prescale"]), wall_clock_s=(1.0e5, 2.0e5),
                       rate_budget_hz=None, bandwidth_budget=(1.2e8, 2.3e8), dead_time_s=0.0)
        draw_events = functools.partial(knapsack_events, menu=menu)
    # the knapsack menu uses the bare seed; events use the sequence [seed, 1], so that the two do not share draws
    problem["samples"] = {role: draw_events(np.random.default_rng([seed, 1])) for role, seed in zip(ROLES, DATA_SEEDS[name])}
    return problem


def digest(samples):
    """sha256 over every array of a role: kind, column, then the keys in alphabetical order; little-endian bytes in C order."""
    state = hashlib.sha256()
    for kind in ("rate", "signal", "background"):
        for sample in samples.get(kind, ()):
            for key in sorted(sample):
                array = np.ascontiguousarray(sample[key])
                state.update(array.astype(array.dtype.newbyteorder("<")).tobytes())
    return state.hexdigest()


# ---------------------------------------------------------------- reference evaluation, event by event

def path_decisions(problem, design, sample):
    """Raw decision of each path of the menu, from the float32 values and the thresholds in double precision."""
    if problem["name"] == "continuous":
        values = level_value(sample["levels"])
        return {path: values[i].astype(float) > float(design[f"threshold_{path}"]) for i, path in enumerate("abc")}
    amplitude = level_value(sample["layers"]).astype(float)
    energy = level_value(sample["energy"]).astype(float)
    layers = amplitude[design["multiplicity"] - 1] > float(design["layer_threshold"])      # at least k of 4
    pair = amplitude[1] > float(design["layer_threshold"])
    high_energy = energy > float(design["energy_threshold"])
    every = {"layers": layers, "energy": high_energy, "layers-and-energy": layers & high_energy,
             "pair-and-energy": pair & (energy > 1.5)}
    return {path: every[path] for path in PATH_SETS[design["path_set"]]}


def keep_probability(decisions, prescales):
    """Probability that independent prescales keep the event: 1 - product of (1 - 1/d) over the fired paths."""
    lost = 1.0
    for path, fired in decisions.items():
        lost = lost * (1.0 - fired / prescales[path])
    return 1.0 - lost


def event_size(sample, content):
    _, share, added = CONTENTS[content]
    return np.rint(sample["size"] * share) + added


def offline_pass(problem, design, sample):
    level = sample["levels"][3] if problem["name"] == "continuous" else sample["offline"][design["event_content"]]
    return level_value(level).astype(float) > float(design["offline_cut"])


def asimov_significance(signal, background):
    return np.sqrt(np.maximum(0.0, 2 * ((signal + background) * np.log1p(signal / background) - signal)))


def figure_of_merit(problem, signal, background):
    """Expected yields (arrays over anything) to the figure; the Punzi efficiency refers to all wall-clock signal."""
    if problem["name"] == "continuous":
        return asimov_significance(signal, background)
    produced = np.dot(problem["signal_per_live_second"], problem["wall_clock_s"])
    return signal / produced / (PUNZI_A / 2 + np.sqrt(background))


def knapsack_items(problem, role="optimization"):
    """Bandwidth per column (2 x 24) and value (24) of each path."""
    menu, samples = problem["menu"], problem["samples"][role]
    edge = menu["threshold"][:, None]
    bandwidth = np.stack([((level_value(s["levels"]) > edge) * (s["weight"] * s["size_factor"])).sum(axis=1) * menu["size"] * 10
                          / menu["prescale"][c] for c, s in enumerate(samples["rate"])])
    efficiency = (level_value(samples["signal"][0]["levels"]) > edge).mean(axis=1)
    clock = np.array(problem["wall_clock_s"])
    return bandwidth, menu["importance"] * efficiency * (clock[:, None] / menu["prescale"]).sum(axis=0) / clock.sum()


def evaluate(problem, design, role="optimization"):
    """Everything the gate compares, for one design (a dictionary; for the knapsack {"paths": 24 zeros and ones})."""
    keep = 1.0 - problem["headroom"]
    if problem["name"] == "knapsack":
        bandwidth, value = knapsack_items(problem, role)
        chosen = np.asarray(design["paths"], dtype=float)
        total = bandwidth @ chosen
        use = total / (np.array(problem["bandwidth_budget"]) * keep)
        return {"figure": float(value @ chosen), "bandwidth": total.tolist(), "use": float(use.max())}
    samples, result = problem["samples"][role], {"rate_hz": [], "live_fraction": [], "bandwidth": []}
    uses, yields = [], {"signal": 0.0, "background": 0.0}
    for c, prescales in enumerate(problem["prescales"]):
        sample = samples["rate"][c]
        kept = sample["weight"] * keep_probability(path_decisions(problem, design, sample), prescales)
        rate = float(kept.sum())
        live = 1.0 / (1.0 + rate * problem["dead_time_s"])
        result["rate_hz"].append(rate)
        result["live_fraction"].append(live)
        uses.append(rate / (problem["rate_budget_hz"][c] * keep))
        if problem["bandwidth_budget"]:
            result["bandwidth"].append(float(kept @ event_size(sample, design["event_content"])))
            uses.append(result["bandwidth"][-1] / (problem["bandwidth_budget"][c] * keep))
        for kind in yields:
            sample = samples[kind][c]
            kept = keep_probability(path_decisions(problem, design, sample), prescales) * offline_pass(problem, design, sample)
            efficiency = float(sample["weight"] @ kept / sample["weight"].sum())
            yields[kind] += problem[f"{kind}_per_live_second"][c] * problem["wall_clock_s"][c] * live * efficiency
    figure = float(figure_of_merit(problem, yields["signal"], yields["background"]))
    return dict(result, use=max(uses), figure=figure, **yields)


# ---------------------------------------------------------------- exhaustive scan

def from_top(table, axis):
    return np.flip(np.cumsum(np.flip(table, axis), axis), axis)


def steps_passed(level, steps):
    """Number of scan thresholds that a level passes: it passes step i (threshold 1 + i/16) if the result is above i."""
    return np.clip(level.astype(int) - LOWEST + 1, 0, steps)


def outer_grid(problem):
    if problem["name"] == "continuous":
        return (TRIGGER_STEPS, TRIGGER_STEPS)
    return (len(PATH_SETS), len(MULTIPLICITIES), TRIGGER_STEPS)


def outer_decisions(problem, index, sample):
    """Decisions that do not depend on the last trigger threshold, and the rule for the others."""
    if problem["name"] == "continuous":
        fired = {"a": sample["levels"][0] >= LOWEST + index[0], "b": sample["levels"][1] >= LOWEST + index[1]}
        return lambda last: dict(fired, c=np.full(fired["a"].shape, last))
    path_set, k, step = index
    layers = sample["layers"][MULTIPLICITIES[k] - 1] >= LOWEST + step
    pair = (sample["layers"][1] >= LOWEST + step) & (sample["energy"] >= 1.5 * STEPS_PER_UNIT)
    every = {False: {"layers": layers, "energy": np.zeros_like(layers), "layers-and-energy": np.zeros_like(layers),
                     "pair-and-energy": pair},
             True: {"layers": layers, "energy": np.ones_like(layers), "layers-and-energy": layers, "pair-and-energy": pair}}
    return lambda last: {path: every[last][path] for path in PATH_SETS[path_set]}


def scan_tables(problem, role="optimization", keep=keep_probability, equal_weights=False):
    """Rates [column, outer..., last], bandwidths [column, content, outer..., last] and efficiencies
    [kind][column, content, outer..., last, offline] of every possible selection, from cumulative histograms."""
    continuous = problem["name"] == "continuous"
    contents = 1 if continuous else len(CONTENTS)
    shape, n, m = outer_grid(problem), TRIGGER_STEPS, OFFLINE_STEPS
    rate = np.zeros((2, *shape, n))
    bandwidth = np.zeros((2, contents, *shape, n))
    efficiency = {kind: np.zeros((2, contents, *shape, n, m)) for kind in ("signal", "background")}
    for c, prescales in enumerate(problem["prescales"]):
        for kind in ("rate", "signal", "background"):
            sample = problem["samples"][role][kind][c]
            weight = np.full(sample["weight"].size, sample["weight"].mean()) if equal_weights else sample["weight"]
            last = steps_passed(sample["levels"][2] if continuous else sample["energy"], n)
            if kind == "rate":
                sizes = [] if continuous else [event_size(sample, v) for v in range(contents)]
            else:
                offline = [sample["levels"][3]] if continuous else sample["offline"]
                cells = [last * (m + 1) + steps_passed(level, m) for level in offline]
            for index in np.ndindex(*shape):
                decide = outer_decisions(problem, index, sample)
                below, above = weight * keep(decide(False), prescales), weight * keep(decide(True), prescales)

                def summed(factor):     # over events below the last threshold and events above it
                    return (np.cumsum(np.bincount(last, below * factor, n + 1))[:n]
                            + from_top(np.bincount(last, above * factor, n + 1), 0)[1:])

                if kind == "rate":
                    rate[(c, *index)] = summed(1.0)
                    for v, size in enumerate(sizes):
                        bandwidth[(c, v, *index)] = summed(size)
                    continue
                some = above > 0
                for v, cell in enumerate(cells):
                    low, high = (np.bincount(cell[some], part[some], (n + 1) * (m + 1)).reshape(n + 1, m + 1)
                                 for part in (below, above))
                    both = np.cumsum(low, axis=0)[:n] + from_top(high, 0)[1:]
                    efficiency[kind][(c, v, *index)] = from_top(both, 1)[:, 1:] / weight.sum()
    return {"rate": rate, "bandwidth": bandwidth, "efficiency": efficiency}


def live_fractions(problem, tables):
    return 1.0 / (1.0 + tables["rate"] * problem["dead_time_s"])


def figure_table(problem, tables, live=None):
    """Figure of merit [content, outer..., last, offline]; `live` has the shape of the rates."""
    live = live_fractions(problem, tables) if live is None else live
    yields = {}
    for kind in ("signal", "background"):
        yields[kind] = sum(problem[f"{kind}_per_live_second"][c] * problem["wall_clock_s"][c]
                           * live[c][None, ..., None] * tables["efficiency"][kind][c] for c in (0, 1))
    return figure_of_merit(problem, yields["signal"], yields["background"])


def use_tables(problem, tables, keep=1.0 - HEADROOM):
    """Use of every budget: a dictionary (quantity, column) -> [content, outer..., last]."""
    uses = {("rate", c): np.broadcast_to(tables["rate"][c] / (problem["rate_budget_hz"][c] * keep), tables["bandwidth"][c].shape)
            for c in (0, 1)}
    if problem["bandwidth_budget"]:
        uses.update({("bandwidth", c): tables["bandwidth"][c] / (problem["bandwidth_budget"][c] * keep) for c in (0, 1)})
    return uses


def largest(tables):
    return np.maximum.reduce(list(tables))


def best_index(figure, use):
    """Index of the largest figure with use <= 1 (the first one in C order if several are equal)."""
    allowed = np.where((use <= 1.0)[..., None], figure, -np.inf)
    return tuple(int(i) for i in np.unravel_index(np.argmax(allowed), allowed.shape))


def design_at(problem, index):
    def threshold(step):
        return 1.0 + step / STEPS_PER_UNIT

    if problem["name"] == "continuous":
        return {"threshold_a": threshold(index[1]), "threshold_b": threshold(index[2]), "threshold_c": threshold(index[3]),
                "offline_cut": threshold(index[4])}
    return {"event_content": index[0], "path_set": index[1], "multiplicity": MULTIPLICITIES[index[2]],
            "layer_threshold": threshold(index[3]), "energy_threshold": threshold(index[4]), "offline_cut": threshold(index[5])}


# ---------------------------------------------------------------- Pareto front and judge

def pareto_front(use, figure):
    """Points with use <= 1 that no other point beats: ascending use, strictly ascending figure."""
    use, figure = np.ravel(use), np.ravel(figure)
    inside = use <= 1.0
    use, figure = use[inside], figure[inside]
    order = np.lexsort((-figure, use))
    use, figure = use[order], figure[order]
    best = np.maximum.accumulate(figure)
    improves = np.ones(use.size, dtype=bool)
    improves[1:] = best[1:] > best[:-1]
    return use[improves], figure[improves]


def front_hypervolume(use, figure, floor):
    """Area dominated between use = 1 and figure = floor (the reference point); both axes as they are."""
    use, figure = pareto_front(use, figure)
    height = np.maximum(figure - floor, 0.0)
    return float(np.sum(np.diff(np.append(use, 1.0)) * height))


def judge_design(problem, design, optimum):
    """Reference value of a chosen design: its share of the optimum and whether every budget holds."""
    result = evaluate(problem, design)
    return {"share": result["figure"] / optimum, "feasible": result["use"] <= 1.0,
            "passes": result["use"] <= 1.0 and result["figure"] >= REQUIRED * optimum}


def judge_front(problem, designs, optimum, exhaustive_hypervolume):
    """Share of the exhaustive hypervolume, with every design of the reported front evaluated again here."""
    points = [evaluate(problem, design) for design in designs]
    volume = front_hypervolume([p["use"] for p in points], [p["figure"] for p in points], REFERENCE_FRACTION * optimum)
    share = volume / exhaustive_hypervolume
    feasible = all(p["use"] <= 1.0 for p in points)
    return {"share": share, "feasible": feasible, "passes": feasible and share >= REQUIRED}


def judge_bound(value, bound, gap, optimum, loosest_bound):
    """Knapsack: the bound must hold, must not be looser than the one-column relaxation, and the gap must follow from it."""
    return {"bound_holds": bound >= optimum * (1 - VALUE_TOLERANCE), "not_loose": bound <= loosest_bound * (1 + VALUE_TOLERANCE),
            "gap_consistent": abs(gap - (bound - value) / bound) <= VALUE_TOLERANCE}


# ---------------------------------------------------------------- knapsack references

def subset_sums(items):
    sums = np.zeros(1)
    for item in items:
        sums = np.concatenate([sums, sums + item])
    return sums


def relative_costs(problem, role="optimization"):
    bandwidth, value = knapsack_items(problem, role)
    return bandwidth / (np.array(problem["bandwidth_budget"])[:, None] * (1 - problem["headroom"])), value


def greedy_choice(cost, value, order):
    used, chosen = np.zeros(2), np.zeros(value.size, dtype=int)
    for i in np.argsort(-order, kind="stable"):
        if np.all(used + cost[:, i] <= 1.0):
            used += cost[:, i]
            chosen[i] = 1
    return chosen


def one_column_relaxation(cost, value):
    """Dantzig bound: fill one column in the order of value per cost and cut the last path; the smaller of both columns."""
    bounds = []
    for column in cost:
        free, total = 1.0, 0.0
        for i in np.argsort(-value / column):
            share = min(1.0, free / column[i])
            total, free = total + share * value[i], free - share * column[i]
            if share < 1.0:
                break
        bounds.append(total)
    return min(bounds)


def grid_program(cost, value, steps, optimistic=False):
    """Two-column dynamic program with costs rounded up (every solution is feasible) or down (its value is a bound).
    Returns the best value for every pair of budgets and the choices of the full budget."""
    scaled = cost * steps
    units = (np.floor(scaled * (1 + 1e-12)) if optimistic else np.ceil(scaled * (1 - 1e-12))).astype(int)
    table, taken = np.zeros((steps + 1, steps + 1)), []
    for i in range(value.size):
        a, b = units[:, i]
        better = np.zeros(table.shape, dtype=bool)
        if a <= steps and b <= steps:
            candidate = table[:steps + 1 - a, :steps + 1 - b] + value[i]
            better[a:, b:] = candidate > table[a:, b:]
            table[a:, b:] = np.maximum(candidate, table[a:, b:])
        taken.append(better)

    def choice(row, column):
        chosen = np.zeros(value.size, dtype=int)
        for i in reversed(range(value.size)):
            if taken[i][row, column]:
                chosen[i] = 1
                row, column = row - units[0, i], column - units[1, i]
        return chosen

    return table, choice


# ---------------------------------------------------------------- P1: the kernel problem as a search

PERFORMANCE_CUTS = (0.5, 1.0, 1.5, 2.0)     # the four choices of each offline cut (categorical)
PERFORMANCE_GENES = ([{"type": "real", "lo": 0.5, "hi": 2.0}] * 6 + [{"type": "cat", "n": len(PERFORMANCE_CUTS)}] * 2)
PERFORMANCE_RATE_BUDGET = 1.5e5             # weighted sum of the OR in sample 0; no prescale, headroom or dead time
PERFORMANCE_YIELD_SCALES = (0.01, 0.1)      # signal = 0.01 * selected sum of sample 1, background = 0.1 * that of sample 2


def performance_problem(events=1_000_000):
    """The samples of the kernel benchmark, seed 6: sample 0 gives the rate, 1 the signal, 2 the background."""
    return make_problem(6, events)


def performance_values(samples, genome, evaluate_sums=evaluate_candidate):
    """Kernel sums of one candidate (6 path thresholds, 2 choices of an offline cut) and what follows from them."""
    thresholds = [*genome[:6], PERFORMANCE_CUTS[genome[6]], PERFORMANCE_CUTS[genome[7]]]
    sums = evaluate_sums(samples, thresholds)
    signal, background = (scale * sums[i]["selected"] for i, scale in zip((1, 2), PERFORMANCE_YIELD_SCALES))
    return {"use": sums[0]["or"] / PERFORMANCE_RATE_BUDGET, "figure": float(asimov_significance(signal, background)), "sums": sums}


def run_measured(command):
    """Wall time, CPU time and peak memory of one child process on one core, as P1 judges them."""
    start = time.perf_counter()
    child = subprocess.Popen(command, stdout=subprocess.DEVNULL,
                               preexec_fn=lambda: os.sched_setaffinity(0, {min(os.sched_getaffinity(0))}))
    _, status, usage = os.wait4(child.pid, 0)
    child.returncode = os.waitstatus_to_exitcode(status)
    return {"wall_seconds": time.perf_counter() - start, "cpu_seconds": usage.ru_utime + usage.ru_stime,
            "peak_memory_bytes": usage.ru_maxrss * 1024, "exit_code": child.returncode}


def evaluate_by_event_list(samples, thresholds):
    """A slower way: copies the selected events for every sum."""
    t = np.asarray(thresholds, dtype=np.float32)
    results = []
    for x, weight in samples:
        paths = (x[0] > t[0], (x[1] > t[1]) & (x[2] > t[2]), x[3] > t[3], (x[4] > t[4]) & (x[5] > t[5]))
        fired = np.flatnonzero(np.any(np.stack(paths), axis=0))
        events, kept = x[:, fired].astype(float), weight[fired]
        selected = kept[(events[6] > t[6]) & (events[7] > t[7])]
        results.append({"or": kept.sum(), "paths": [weight[p].sum() for p in paths], "selected": selected.sum(),
                        "selected_w2": (selected ** 2).sum()})
    return results


def evaluate_event_by_event(samples, thresholds):
    """The Python loop that P1 must refuse."""
    results = []
    for x, weight in samples:
        total, selected = 0.0, 0.0
        for e, w in zip(x.T.tolist(), weight.tolist()):
            if (e[0] > thresholds[0] or (e[1] > thresholds[1] and e[2] > thresholds[2]) or e[3] > thresholds[3]
                    or (e[4] > thresholds[4] and e[5] > thresholds[5])):
                total += w
                if e[6] > thresholds[6] and e[7] > thresholds[7]:
                    selected += w
        results.append({"or": total, "selected": selected})
    return results


def time_performance(fast):
    """Ratios to the kernel on this machine; only an indication, the gate is judged on a compute node."""
    samples = performance_problem(100_000 if fast else 1_000_000)
    repeats = 5 if fast else 40
    before = time_kernel(samples, repeats)
    keys, count = set(), [0]

    def costly(genome):
        keys.add(tuple(genome))
        values = performance_values(samples, genome)
        return nsga2.Individual(list(genome), [-values["figure"], values["use"]], max(0.0, values["use"] - 1.0))

    def cheap(genome):
        keys.add(tuple(genome))
        count[0] += 1
        load = sum(math.exp(-x) for x in genome[:6]) / 1.5
        return nsga2.Individual(list(genome), [-load + 0.1 * genome[6] - 0.05 * genome[7], load], max(0.0, load - 1.0))

    start = time.perf_counter()
    library_search(PERFORMANCE_GENES, costly, 1, 40 if fast else 400, 20 if fast else 100)
    search = (time.perf_counter() - start) / len(keys)
    after = time_kernel(samples, repeats)
    kernel = float(np.median(np.concatenate([before, after])))
    other = {name: float(np.median(time_kernel(samples, max(3, repeats // 4), evaluate=function))) / kernel
             for name, function in (("whole_samples_without_blocks", evaluate_candidate_unblocked),
                                    ("copies_of_the_selected_events", evaluate_by_event_list))}
    few = [(x[:, :5000], w[:5000]) for x, w in samples]
    other["python_loop_over_events"] = (float(np.median(time_kernel(few, 3, evaluate=evaluate_event_by_event)))
                                        * samples[0][1].size / 5000 / kernel)
    keys.clear()
    start = time.perf_counter()
    library_search(PERFORMANCE_GENES, cheap, 1, 1000 if fast else 11_000, 100)
    overhead = (time.perf_counter() - start) / count[0]
    child = run_measured([sys.executable, "-c", "x = bytearray(300_000_000); print(len(x))"])
    checks = [[0.75, 1.0, 1.0, 1.25, 0.75, 1.5, 0, 1], [1.5, 1.25, 1.0, 1.75, 1.0, 1.5, 2, 0], [2.0, 1.5, 1.5, 2.0, 1.5, 1.5, 1, 1]]
    return {"kernel_median_ms": 1e3 * kernel, "kernel_before_ms": 1e3 * float(np.median(before)),
            "kernel_after_ms": 1e3 * float(np.median(after)),
            "library_search_with_kernel_per_evaluation_over_kernel": search / kernel,
            "library_search_overhead_ms_per_evaluation": 1e3 * overhead,
            "distinct_candidates": {"calls": count[0], "distinct": len(keys)},
            "other_evaluations_over_kernel": other, "measured_child": child,
            "check_values": [{"genome": g, **performance_values(samples, g)} for g in checks]}


# ---------------------------------------------------------------- search studies on the tables

SEARCH_TABLES = {}      # name -> (figure, use, optimum, exhaustive hypervolume); shared with the forked workers


def library_search(genes, evaluate_genome, seed, evaluations, population, mutation=None):
    """The library's NSGA-II used directly, from a uniform random first population."""
    generator = random.Random(1_000_000 + seed)
    first = [nsga2.from_unit(genes, [generator.random() for _ in genes]) for _ in range(population)]
    settings = {"seed": seed, "population": population, "generations": 10 ** 6, "p_crossover": 0.9, "eta_c": 15, "eta_m": 20,
                "p_mutation": 1 / len(genes) if mutation is None else mutation}
    return nsga2.run(genes, first, evaluate_genome, lambda genome: genome, lambda population: 0.0, settings, evaluations)


def genes_of(name):
    trigger, offline = {"type": "real", "lo": 1.0, "hi": 4.5}, {"type": "real", "lo": 1.0, "hi": 3.5}
    if name == "continuous":
        return [trigger] * 3 + [offline]
    return [{"type": "cat", "n": 3}, {"type": "cat", "n": 4}, {"type": "int", "lo": 0, "hi": 2}, trigger, trigger, offline]


def table_index(name, genome):
    steps = [math.floor((x - 1.0) * STEPS_PER_UNIT + 0.5) if isinstance(x, float) else x for x in genome]
    return (0, *steps) if name == "continuous" else tuple(steps)


def shares(name, points):
    _, _, optimum, volume = SEARCH_TABLES[name]
    figure, use = np.array(points).T
    inside = use <= 1.0
    if not inside.any():
        return 0.0, 0.0
    return float(figure[inside].max()) / optimum, front_hypervolume(use, figure, REFERENCE_FRACTION * optimum) / volume


def search_once(name, method, seed, evaluations, population):
    """(share of the optimum, share of the hypervolume of all evaluated points, the same of the last population)."""
    figure, use, _, _ = SEARCH_TABLES[name]
    genes, points = genes_of(name), []
    if method == "random":
        generator = random.Random(seed)
        for _ in range(evaluations):
            index = table_index(name, nsga2.from_unit(genes, [generator.random() for _ in genes]))
            points.append((figure[index], use[index[:-1]]))
        return (*shares(name, points), 0.0)

    def look_up(genome):
        index = table_index(name, genome)
        points.append((float(figure[index]), float(use[index[:-1]])))
        return nsga2.Individual(list(genome), [-points[-1][0], points[-1][1]], max(0.0, points[-1][1] - 1.0))

    result = library_search(genes, look_up, seed, evaluations, population, 0.0 if method == "no-mutation" else None)
    return (*shares(name, points), shares(name, [(-p.objectives[0], p.objectives[1]) for p in result["population"]])[1])


def summarize(results):
    values = np.array(results)
    reached = values >= REQUIRED
    both = int((reached[:, 0] & reached[:, 1]).sum())
    single = fraction(both, len(values))
    return {"runs": len(values), "optimum_reached": fraction(int(reached[:, 0].sum()), len(values)),
            "hypervolume_reached": fraction(int(reached[:, 1].sum()), len(values)), "both_reached": single,
            "gate_passes_with_5_seeds": single["value"] ** 5,
            "smallest_share": values.min(axis=0).tolist(), "median_share": np.median(values, axis=0).tolist()}


def search_study(fast, processes):
    study = {}
    runs = 4 if fast else 200
    for name, budget in EVALUATION_BUDGET.items():
        cases = {"library NSGA-II, population 100": ("nsga2", budget, 100, runs),
                 "library NSGA-II, population 50": ("nsga2", budget, 50, runs // 2),
                 "library NSGA-II, population 200": ("nsga2", budget, 200, runs // 4),
                 "library NSGA-II, a tenth of the budget": ("nsga2", budget // 10, 100, runs // 2),
                 "library NSGA-II without mutation": ("no-mutation", budget, 100, runs // 4),
                 "random search": ("random", budget, 0, runs)}
        study[name] = {}
        for label, (method, evaluations, population, count) in cases.items():
            tasks = [(name, method, 1000 + i, evaluations, population) for i in range(count)]
            study[name][label] = summarize(run_parallel(search_once, tasks, processes))
        tasks = [(name, "nsga2", seed, budget, 100) for seed in GATE_SEEDS]
        study[name]["library NSGA-II, population 100, gate seeds"] = [
            {"seed": s, "optimum": r[0], "hypervolume": r[1]} for s, r in zip(GATE_SEEDS, run_parallel(search_once, tasks, processes))]
    return study


# ---------------------------------------------------------------- wrong implementations

def path_rates(problem, tables):
    """Rate of each path alone after its prescale, on the scan thresholds (continuous problem): [column][path, step]."""
    return [np.stack([from_top(np.bincount(steps_passed(s["levels"][i], TRIGGER_STEPS), s["weight"], TRIGGER_STEPS + 1), 0)[1:]
                      / problem["prescales"][c][path] for i, path in enumerate("abc")])
            for c, s in enumerate(problem["samples"]["optimization"]["rate"])]


def combine_paths(single, rule):
    a, b, c = single
    grid = a[:, None, None], b[None, :, None], c[None, None, :]
    return sum(grid) if rule == "sum" else 1.0 - (1.0 - grid[0]) * (1.0 - grid[1]) * (1.0 - grid[2])


def factorized_tables(problem, tables):
    """Efficiencies multiplied as if the paths, and the trigger and the offline cut, were independent."""
    result = {"rate": np.zeros_like(tables["rate"]), "bandwidth": tables["bandwidth"], "efficiency": {}}
    for c, sample in enumerate(problem["samples"]["optimization"]["rate"]):
        total = sample["weight"].sum()
        result["rate"][c] = total * combine_paths(path_rates(problem, tables)[c] / total, "product")
    for kind in ("signal", "background"):
        result["efficiency"][kind] = np.zeros_like(tables["efficiency"][kind])
        for c, sample in enumerate(problem["samples"]["optimization"][kind]):
            weight = sample["weight"] / sample["weight"].sum()
            single = [from_top(np.bincount(steps_passed(sample["levels"][i], n), weight, n + 1), 0)[1:]
                      for i, n in enumerate((TRIGGER_STEPS,) * 3 + (OFFLINE_STEPS,))]
            paths = [single[i] / problem["prescales"][c][path] for i, path in enumerate("abc")]
            result["efficiency"][kind][c, 0] = combine_paths(paths, "product")[..., None] * single[3]
    return result


def keep_coherent(decisions, prescales):
    return np.max([fired / prescales[path] for path, fired in decisions.items()], axis=0)


def keep_without_prescales(decisions, prescales):
    return np.any(list(decisions.values()), axis=0).astype(float)


def compare_wrong(right_figure, right_use, best, wrong_figure, wrong_use):
    """What a wrong objective or budget chooses, judged by the right one, and what it reports at the true optimum."""
    index, optimum = best_index(wrong_figure, wrong_use), right_figure[best]
    use = float(right_use[index[:-1]])
    share = float(right_figure[index] / optimum)
    return {"chosen_share_of_optimum": share, "chosen_use": use, "fails_optimum_clause": bool(use > 1.0 or share < REQUIRED),
            "figure_error_at_optimum": float(wrong_figure[best] / optimum - 1.0),
            "use_error_at_optimum": float(wrong_use[best[:-1]] / right_use[best[:-1]] - 1.0), "index": index}


def wrong_continuous(problem, tables, figure, use, best):
    clock = np.array(problem["wall_clock_s"]) / sum(problem["wall_clock_s"])
    live = live_fractions(problem, tables)
    mean_rate = clock[0] * tables["rate"][0] + clock[1] * tables["rate"][1]
    at_mean = np.stack([1.0 / (1.0 + mean_rate * problem["dead_time_s"])] * 2)
    summed = dict(tables, rate=np.stack([combine_paths(single, "sum") for single in path_rates(problem, tables)]))
    cases = {"live fraction dropped": (figure_table(problem, tables, np.ones_like(live)), use),
             "live fraction at the mean input rate": (figure_table(problem, tables, at_mean), use),
             "live-time exposure (live fraction twice)": (figure_table(problem, tables, live ** 2), use),
             "live fraction 1 - rate*dead time": (
                 figure_table(problem, tables, np.maximum(1e-6, 1.0 - tables["rate"] * problem["dead_time_s"])), use)}
    others = {"sum of the path rates instead of the OR": summed,
              "product of efficiencies": factorized_tables(problem, tables),
              "prescales ignored": scan_tables(problem, keep=keep_without_prescales),
              "coherent instead of independent prescales": scan_tables(problem, keep=keep_coherent),
              "event weights ignored": scan_tables(problem, equal_weights=True)}
    for label, wrong in others.items():
        cases[label] = figure_table(problem, wrong), largest(use_tables(problem, wrong).values())
    result = {label: compare_wrong(figure, use, best, *case) for label, case in cases.items()}
    # a sequential design: the trigger with the largest signal yield first, then the offline cut
    clocked = [problem["signal_per_live_second"][c] * problem["wall_clock_s"][c] for c in (0, 1)]
    signal = sum(clocked[c] * live[c][None, ..., None] * tables["efficiency"]["signal"][c][..., :1] for c in (0, 1))
    trigger = best_index(signal, use)[:-1]
    result["trigger first, offline cut second"] = {
        "chosen_share_of_optimum": float(figure[trigger].max() / figure[best]), "chosen_use": float(use[trigger]),
        "fails_optimum_clause": bool(figure[trigger].max() < REQUIRED * figure[best])}
    return result


def wrong_categorical(problem, tables, figure, use, best):
    uses = use_tables(problem, tables)
    live = live_fractions(problem, tables)
    sizes = [[float(s["weight"] @ event_size(s, v) / s["weight"].sum()) for v in range(len(CONTENTS))]
             for s in problem["samples"]["optimization"]["rate"]]
    keep = 1.0 - problem["headroom"]
    mean_size = {("bandwidth", c): np.stack([tables["rate"][c] * size for size in sizes[c]])
                 / (problem["bandwidth_budget"][c] * keep) for c in (0, 1)}
    recorded = {key: value * live[key[1]] for key, value in uses.items()}
    selections = {"budgets checked at column 1 only": [v for k, v in uses.items() if k[1] == 0],
                  "budgets checked at column 2 only": [v for k, v in uses.items() if k[1] == 1],
                  "budgets checked for the mean of the columns": [(uses[q, 0] + uses[q, 1]) / 2 for q in ("rate", "bandwidth")],
                  "rate budget only": [uses["rate", 0], uses["rate", 1]],
                  "bandwidth budget only": [uses["bandwidth", 0], uses["bandwidth", 1]],
                  "headroom ignored": [value * keep for value in uses.values()],
                  "budgets compared with the recorded rate": list(recorded.values()),
                  "bandwidth = rate times mean size": [uses["rate", 0], uses["rate", 1], *mean_size.values()]}
    result = {label: compare_wrong(figure, use, best, figure, largest(parts)) for label, parts in selections.items()}
    result["bandwidth = rate times mean size"]["bandwidth_error_at_optimum"] = [
        float(mean_size["bandwidth", c][best[:-1]] / uses["bandwidth", c][best[:-1]] - 1.0) for c in (0, 1)]
    result["live fraction dropped"] = compare_wrong(figure, use, best, figure_table(problem, tables, np.ones_like(live)), use)
    return result


def optimism(name, replicas):
    """Mean of (figure on its own sample - figure on a fresh sample)/(figure on the fresh sample) at the optimum."""
    differences = []
    for i in range(replicas):
        problem = toy_problem(name)
        draw_events = {"continuous": continuous_events, "categorical": categorical_events}[name]
        problem["samples"] = {role: draw_events(np.random.default_rng([7400 + i, j])) for j, role in enumerate(ROLES)}
        tables = scan_tables(problem)
        figure, use = figure_table(problem, tables), largest(use_tables(problem, tables).values())
        best = best_index(figure, use)
        differences.append(float(figure[best]) / evaluate(problem, design_at(problem, best), "evaluation")["figure"] - 1.0)
    return {"replicas": replicas, "mean": float(np.mean(differences)),
            "error": float(np.std(differences, ddof=1) / math.sqrt(replicas)), "spread": float(np.std(differences, ddof=1))}


# ---------------------------------------------------------------- the three problems

def scan_problem(name, fast):
    problem = toy_problem(name)
    tables = scan_tables(problem)
    figure, use = figure_table(problem, tables), largest(use_tables(problem, tables).values())
    best = best_index(figure, use)
    optimum = float(figure[best])
    allowed = np.where((use <= 1.0)[..., None], figure, 0.0)
    front = pareto_front(use, figure.max(axis=-1))
    volume = front_hypervolume(*front, REFERENCE_FRACTION * optimum)
    SEARCH_TABLES[name] = figure, use, optimum, volume

    # the scan against the event-by-event reference, at random designs
    generator, largest_difference = np.random.default_rng(1), 0.0
    for _ in range(10 if fast else 300):
        index = tuple(int(generator.integers(size)) for size in figure.shape)
        point = evaluate(problem, design_at(problem, index))
        largest_difference = max(largest_difference, abs(point["figure"] - figure[index]) / optimum,
                                 abs(point["use"] - use[index[:-1]]) / max(1.0, point["use"]))
    if largest_difference > VALUE_TOLERANCE:
        raise RuntimeError("the scan and the event-by-event evaluation differ")

    # the coarse grid of the method `grid`
    coarse = 5 if name == "continuous" else 8
    lattice = (slice(None),) * (figure.ndim - (4 if name == "continuous" else 3)) + (slice(None, None, coarse),) * (
        3 if name == "continuous" else 2) + (slice(None, None, 8),)
    grid_figure, grid_use = figure[lattice], use[lattice[:-1]]
    grid_best = best_index(grid_figure, grid_use)
    steps = [s.step or 1 for s in lattice]
    grid_optimum = float(grid_figure[grid_best])
    grid = {"designs": int(grid_figure.size), "trigger_step": coarse / STEPS_PER_UNIT, "offline_step": 8 / STEPS_PER_UNIT,
            "optimum": grid_optimum, "design": design_at(problem, [i * s for i, s in zip(grid_best, steps)]),
            "share_of_the_continuous_optimum": grid_optimum / optimum,
            "hypervolume": front_hypervolume(grid_use, grid_figure.max(axis=-1), REFERENCE_FRACTION * grid_optimum)}

    # the judge accepts the optimum and refuses a front of ten points
    start = time.perf_counter()
    for _ in range(20):
        evaluate(problem, design_at(problem, best))
    milliseconds = 1e3 * (time.perf_counter() - start) / 20
    judged = judge_design(problem, design_at(problem, best), optimum)
    few = [np.argmin(np.abs(front[0] - u)) for u in np.linspace(0.1, 1.0, 10)]
    few = [design_at(problem, np.argwhere((use == front[0][i])[..., None] & (figure == front[1][i]))[0].tolist()) for i in few]
    sparse = judge_front(problem, few, optimum, volume)
    if not judged["passes"] or sparse["passes"]:
        raise RuntimeError("the judge does not separate the optimum from a sparse front")

    wrong = (wrong_continuous if name == "continuous" else wrong_categorical)(problem, tables, figure, use, best)
    chosen = {"optimum": best}
    for label, entry in wrong.items():
        if "index" in entry and entry["index"] not in chosen.values():
            chosen[f"choice of: {label}"] = entry["index"]
    candidates = [{"label": label, "design": design_at(problem, index),
                   **{role: evaluate(problem, design_at(problem, index), role) for role in ROLES}}
                  for label, index in chosen.items()]
    each_use = {f"{quantity}, column {c + 1}": float(table[best[:-1]]) for (quantity, c), table in use_tables(problem, tables).items()}
    result = {"selections": int(figure.size), "optimum": optimum, "optimum_use_of_each_budget": each_use,
              "optimum_design": design_at(problem, best),
              "share_of_selections_that_are_feasible": float((use <= 1.0).mean()),
              "share_of_selections_within_1_percent": float((allowed >= REQUIRED * optimum).mean()),
              "front_points": int(front[0].size), "front_smallest_use": float(front[0][0]), "hypervolume": volume,
              "hypervolume_floor": REFERENCE_FRACTION * optimum, "scan_minus_reference": largest_difference,
              "hypervolume_share_of_10_front_points": sparse["share"], "reference_evaluation_ms": milliseconds,
              "sha256": {role: digest(problem["samples"][role]) for role in ROLES},
              "grid": grid, "candidates": candidates, "wrong_implementations": wrong,
              "evaluation_minus_optimization": candidates[0]["evaluation"]["figure"] / optimum - 1.0}
    if name == "categorical":
        by_choice = allowed.max(axis=(3, 4, 5)) / optimum
        result["best_share_by_content_path_set_multiplicity"] = by_choice.round(4).tolist()
    return result


def scan_knapsack(fast, processes):
    problem = toy_problem("knapsack")
    cost, value = relative_costs(problem)
    columns = [subset_sums(row) for row in cost]
    total, use = subset_sums(value), np.maximum(*columns)

    def best_subset(allowed):
        return int(np.argmax(np.where(allowed, total, -1.0)))

    best = best_subset(use <= 1.0)
    optimum = float(total[best])
    front = pareto_front(use, total)
    volume = front_hypervolume(*front, REFERENCE_FRACTION * optimum)

    def members(subset):
        return [(subset >> i) & 1 for i in range(FAMILIES)]

    def judged(subset):
        return {"chosen_share_of_optimum": float(total[subset] / optimum), "chosen_use": float(use[subset]),
                "fails_optimum_clause": bool(use[subset] > 1.0 or total[subset] < REQUIRED * optimum), "paths": members(subset)}

    def as_subset(chosen):
        return int(sum(int(x) << i for i, x in enumerate(chosen)))

    orders = {"cost in the fuller column": value / cost.max(axis=0), "sum of both costs": value / cost.sum(axis=0),
              "cost in column 1": value / cost[0], "cost in column 2": value / cost[1], "value alone": value}
    wrong = {f"greedy by value per {label}" if label != "value alone" else "greedy by value": judged(
        as_subset(greedy_choice(cost, value, order))) for label, order in orders.items()}
    wrong["budgets checked at column 1 only"] = judged(best_subset(columns[0] <= 1.0))
    wrong["budgets checked at column 2 only"] = judged(best_subset(columns[1] <= 1.0))
    raw = cost * problem["menu"]["prescale"]
    wrong["prescales ignored in the bandwidth"] = judged(best_subset(np.maximum(*(subset_sums(row) for row in raw)) <= 1.0))

    # one event counted once although each path writes to its own stream, at the true optimum
    chosen = np.array(members(best), dtype=bool)
    menu, once = problem["menu"], []
    for c, sample in enumerate(problem["samples"]["optimization"]["rate"]):
        fired = (level_value(sample["levels"]) > menu["threshold"][:, None]) & chosen[:, None]
        largest_size = (fired * (menu["size"] / menu["prescale"][c])[:, None]).max(axis=0) * 10
        once.append(float(sample["weight"] * sample["size_factor"] @ largest_size))
    right = evaluate(problem, {"paths": members(best)})["bandwidth"]
    wrong["an event of several streams counted once"] = {"bandwidth_error_at_optimum": [a / b - 1.0 for a, b in zip(once, right)]}

    programs = {}
    for steps in (200, 1000) if fast else (200, 500, 1000, 2000):
        table, choice = grid_program(cost, value, steps)
        level = np.arange(steps + 1)
        found = [choice(k, k) for k in level[::max(1, steps // 500)]]
        bound = float(grid_program(cost, value, steps, optimistic=True)[0][-1, -1])
        solution = judged(as_subset(choice(steps, steps)))
        programs[str(steps)] = {"share_of_optimum": solution["chosen_share_of_optimum"], "bound_over_optimum": bound / optimum,
                                "gap": 1.0 - solution["chosen_share_of_optimum"] * optimum / bound,
                                "hypervolume_share": front_hypervolume([(cost @ f).max() for f in found], [value @ f for f in found],
                                                                       REFERENCE_FRACTION * optimum) / volume}

    def search(seed):
        points = []

        def look_up(genome):
            subset = as_subset(genome)
            points.append((float(total[subset]), float(use[subset])))
            return nsga2.Individual(list(genome), [-points[-1][0], points[-1][1]], max(0.0, points[-1][1] - 1.0))

        library_search([{"type": "bit"}] * FAMILIES, look_up, seed, 20_000, 100)
        figures = np.array(points)
        return max(f for f, u in points if u <= 1.0) / optimum, front_hypervolume(
            figures[:, 1], figures[:, 0], REFERENCE_FRACTION * optimum) / volume, 0.0

    # an exact claim for the greedy choice: bound = value
    greedy = total[as_subset(greedy_choice(cost, value, value / cost.max(axis=0)))]
    loosest = one_column_relaxation(cost, value)
    if judge_bound(greedy, greedy, 0.0, optimum, loosest)["bound_holds"] or not all(
            judge_bound(optimum, loosest, 1.0 - optimum / loosest, optimum, loosest).values()):
        raise RuntimeError("the judge of the bound does not work")

    nsga = summarize([search(1000 + i) for i in range(2 if fast else 10)])
    chosen_sets = {"optimum": members(best)}
    for label, entry in wrong.items():
        if "paths" in entry and entry["paths"] not in chosen_sets.values():
            chosen_sets[f"choice of: {label}"] = entry["paths"]
    candidates = [{"label": label, "design": {"paths": paths},
                   **{role: evaluate(problem, {"paths": paths}, role) for role in ROLES}} for label, paths in chosen_sets.items()]
    return {"selections": int(total.size), "optimum": optimum, "optimum_paths": [i for i, x in enumerate(members(best)) if x],
            "optimum_use_by_column": [float(row[best]) for row in columns], "front_points": int(front[0].size), "hypervolume": volume,
            "hypervolume_floor": REFERENCE_FRACTION * optimum, "one_column_relaxation": loosest,
            "second_best_share": float(np.sort(np.partition(total[use <= 1.0], -2)[-2:])[0] / optimum),
            "sha256": {role: digest(problem["samples"][role]) for role in ROLES},
            "menu": problem["menu"], "bandwidth_bytes_per_second": knapsack_items(problem)[0], "value": value,
            "programs": programs, "library_nsga2_20000_evaluations": nsga, "wrong_implementations": wrong, "candidates": candidates,
            "evaluation_minus_optimization": candidates[0]["evaluation"]["figure"] / optimum - 1.0}


def check_hypervolume():
    """The area used here against the shipped library, on 200 random points."""
    generator = np.random.default_rng(5)
    use, figure = generator.uniform(0, 1.2, 200), generator.uniform(0, 3, 200)
    here = front_hypervolume(use, figure, 1.0)
    library = library_hypervolume.hypervolume([[u, -f] for u, f in zip(use.tolist(), figure.tolist())], [1.0, -1.0])
    if abs(here / library - 1) > 1e-12:
        raise RuntimeError("the hypervolume differs from the library")
    return here / library - 1


def compute(seed, fast, processes):
    """`seed` is not used: every seed of the gate is fixed above."""
    result = {"seed": None, "gate_seeds": GATE_SEEDS, "evaluation_budget": EVALUATION_BUDGET, "data_seeds": DATA_SEEDS,
              "hypervolume_minus_library": check_hypervolume()}
    for name in ("continuous", "categorical"):
        result[name] = scan_problem(name, fast)
    result["knapsack"] = scan_knapsack(fast, processes)
    result["optimism_categorical"] = optimism("categorical", 2 if fast else 20)
    result["performance"] = time_performance(fast)
    result["search_study"] = search_study(fast, min(processes, 2))
    return result


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=0)

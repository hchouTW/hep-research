"""Helper of the slow-tier gate modules of trigger_selection_optimize.py (E1 and P1 of docs/dev/trigger-selection/registrations.md): writes the
registered toy problems as input of the tool, runs its command line, and translates designs back. All events are SYNTHETIC."""
import functools
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from unittest import mock

import numpy as np

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "trigger_selection_optimize.py"
EVIDENCE = PLUGIN / "docs" / "dev" / "trigger-selection" / "evidence"
SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
# runs the script and writes what its search evaluated, seen where the events are read; arguments: script, its folder, file for the record, "all" to keep
# all events, arguments of the script. The search works on one event collection, the first one; a repeated design counts once. The first 100 designs show
# where a search starts.
RECORDED_RUN = """import atexit, json, pathlib, runpy, sys
script, folder, record_file, events, *rest = sys.argv[1:]
sys.path.insert(0, folder)
from trigger_selection_lib import model
collections, points, right = [], {}, model.evaluate
def evaluate(problem, events, design):
    result = right(problem, events, design)
    collections[:] = collections or [events]
    if events is collections[0]:
        points[tuple(design.values())] = (result["use"], result["figure"])
    return result
model.evaluate = evaluate
if events == "all":
    model.read_sample.__defaults__ = (False,)
def write():
    sets = list(collections[0].values()) if collections else []
    share = sum(s.reached for s in sets) / sum(s.weight.size for s in sets) if sets else None
    pathlib.Path(record_file).write_text(json.dumps({"designs": len(points), "first_designs": list(points)[:100], "points": list(points.values()),
                                                    "share_of_events_kept": share}))
atexit.register(write)
sys.argv = [script, *rest]
runpy.run_path(script, run_name="__main__")"""
CONTENT_NAMES, SET_NAMES = ("full", "reduced", "minimal"), ("layers_or_energy", "layers_and_energy", "energy_or_pair", "all_three")


@functools.cache
def load_evidence(name):
    """An evidence script; its siblings are importable only while it loads."""
    with mock.patch.object(sys, "path", [str(EVIDENCE), *sys.path]):
        spec = importlib.util.spec_from_file_location(f"evidence_{name}", EVIDENCE / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module


gate = load_evidence("optimizer_gate_design")
problem_of = functools.cache(gate.toy_problem)


@functools.cache
def registered():
    return json.loads((EVIDENCE / "results" / "optimizer_gate_design.json").read_text(encoding="utf-8"))


@functools.cache
def volumes_at_zero():
    """{problem: hypervolumes of the exhaustive front and of the coarse grid (None without one)} with the reference point at figure 0, registration text."""
    text = (EVIDENCE.parent / "registrations.md").read_text(encoding="utf-8")
    rows = [re.search(rf"^\| {label}, reference point at figure 0 \| (.+) \|$", text, re.M).group(1).split(" | ") for label in ("exhaustive hypervolume", "coarse grid: hypervolume")]
    return {name: tuple(None if v == "-" else float(v) for v in pair) for name, *pair in zip(("continuous", "categorical", "knapsack"), *rows, strict=True)}


def scanned_volumes_at_zero(name):
    """The same two numbers from every possible selection, with the scan of the evidence script; the grid takes every 5th or 8th step of the scan."""
    problem = problem_of(name)
    if name == "knapsack":
        cost, value = gate.relative_costs(problem)
        return gate.front_hypervolume(np.maximum(*(gate.subset_sums(row) for row in cost)), gate.subset_sums(value), 0.0), None
    tables = gate.scan_tables(problem)
    figure, use = gate.figure_table(problem, tables), gate.largest(gate.use_tables(problem, tables).values())
    trigger = [slice(None, None, 5)] * 3 if name == "continuous" else [slice(None, None, 8)] * 2
    grid = (*[slice(None)] * (figure.ndim - len(trigger) - 1), *trigger, slice(None, None, 8))
    return gate.front_hypervolume(use, figure.max(axis=-1), 0.0), gate.front_hypervolume(use[grid[:-1]], figure[grid].max(axis=-1), 0.0)


def cut(variable, value):
    return {"op": "threshold", "variable": variable, "comparison": ">", "value": value}


def write_sample(folder, columns, **entry):
    np.savez(folder / f"{entry['id']}.npz", **columns)
    return {"origin": "synthetic", "status": ["synthetic"], "weight_column": "weight" if "weight" in columns else None, "file": f"{entry['id']}.npz", **entry}


def samples_of(problem, folder, roles, columns_of):
    """Sample entries; columns_of(kind, sample) gives the columns of one evidence sample."""
    entries = []
    for role in roles:
        for kind in ("rate", "signal", "background"):
            for c, sample in enumerate(problem["samples"][role].get(kind, ())):
                extra = {"source_class": "zero-bias", "live_time_s": 1.0} if kind == "rate" else {"process": kind}
                entries.append(write_sample(folder, columns_of(kind, sample), id=f"{role}_{kind}_{c + 1}", role=role, kind=kind, condition_bin=f"column_{c + 1}", **extra))
    return entries


def common(problem):
    columns = []
    for c, prescales in enumerate(problem["prescales"]):
        budget = {"headroom": problem["headroom"]}
        for key, name in (("rate_budget_hz", "rate_hz"), ("bandwidth_budget", "bandwidth_Bps")):
            if problem[key]:
                budget[name] = problem[key][c]
        prescales = prescales if isinstance(prescales, dict) else {f"path_{i:02d}": int(d) for i, d in enumerate(prescales)}
        columns.append({"id": f"column_{c + 1}", "prescales": prescales, "budget": budget})
    return {"problem_id": f"toy_{problem['name']}", "note": "SYNTHETIC gate problem", "prescale_columns": columns, "prescale_model": "independent-random",
            "condition_bins": [{"id": f"column_{c + 1}", "prescale_column": f"column_{c + 1}", "wall_clock_s": t} for c, t in enumerate(problem["wall_clock_s"])],
            "dead_time": {"model": "non-paralyzable", "tau_s": problem["dead_time_s"], "rate": "after-prescales"} if problem["dead_time_s"] else {"model": "none"},
            "selection_rule": {"rule": "best-figure-of-merit"}}


def two_processes(problem):
    return [{"id": kind, "kind": kind, "rate_per_live_second": {f"column_{c + 1}": a for c, a in enumerate(problem[f"{kind}_per_live_second"])}} for kind in ("signal", "background")]


def continuous_input(problem, folder, roles, levels):
    names = ("x_a", "x_b", "x_c", "offline")
    trigger, offline = ({"type": "levels", "levels": levels[0]}, {"type": "levels", "levels": levels[1]}) if levels else (
        {"type": "real", "low": 1.0, "high": 4.5}, {"type": "real", "low": 1.0, "high": 3.5})
    return {**common(problem), "streams": {"main": {"bytes": 1}}, "menu": list("abc"),
            "paths": [{"id": p, "logic": cut(f"x_{p}", {"gene": f"threshold_{p}"}), "streams": ["main"]} for p in "abc"],
            "offline": [{"id": "offline_cut", "logic": cut("offline", {"gene": "offline_cut"})}],
            "search_space": [{"name": f"threshold_{p}", **trigger} for p in "abc"] + [{"name": "offline_cut", **offline}],
            "processes": two_processes(problem), "objective": {"figure_of_merit": "asimov-significance"},
            "samples": samples_of(problem, folder, roles, lambda kind, s: {"weight": s["weight"], **{n: gate.level_value(row) for n, row in zip(names, s["levels"])}})}


def categorical_input(problem, folder, roles, levels):
    trigger, offline = ({"type": "levels", "levels": levels[0]}, {"type": "levels", "levels": levels[1]}) if levels else (
        {"type": "real", "low": 1.0, "high": 4.5}, {"type": "real", "low": 1.0, "high": 3.5})

    def columns(kind, s):
        out = {"weight": s["weight"], "energy": gate.level_value(s["energy"]), **{f"layer_{i}": gate.level_value(row) for i, row in enumerate(s["layers"])}}
        if kind == "rate":
            return {**out, **{f"size_{name}": gate.event_size(s, i) for i, name in enumerate(CONTENT_NAMES)}}
        return {**out, **{f"offline_{name}": gate.level_value(row) for name, row in zip(CONTENT_NAMES, s["offline"])}}

    def majority(k):
        return {"op": "k-of-n", "k": k, "terms": [cut(f"layer_{i}", {"gene": "layer_threshold"}) for i in range(4)]}
    layers, energy = majority({"gene": "multiplicity"}), cut("energy", {"gene": "energy_threshold"})
    logic = {"layers": layers, "energy": energy, "layers-and-energy": {"op": "and", "terms": [layers, energy]}, "pair-and-energy": {"op": "and", "terms": [majority(2), cut("energy", 1.5)]}}

    def by_content(prefix, wrap=lambda name: name):
        return {"gene": "event_content", "cases": {n: wrap(f"{prefix}_{n}") for n in CONTENT_NAMES}}
    return {**common(problem), "streams": {"main": by_content("size", lambda name: {"column": name})},
            "menu": {"gene": "path_set", "cases": {n: list(paths) for n, paths in zip(SET_NAMES, gate.PATH_SETS, strict=True)}},
            "paths": [{"id": p, "logic": tree, "streams": ["main"]} for p, tree in logic.items()],
            "offline": [{"id": "offline_cut", "logic": cut(by_content("offline"), {"gene": "offline_cut"})}],
            "search_space": [{"name": "event_content", "type": "categorical", "options": list(CONTENT_NAMES)}, {"name": "path_set", "type": "categorical", "options": list(SET_NAMES)},
                             {"name": "multiplicity", "type": "integer", "low": 2, "high": 4}, {"name": "layer_threshold", **trigger}, {"name": "energy_threshold", **trigger},
                             {"name": "offline_cut", **offline}],
            "processes": two_processes(problem), "objective": {"figure_of_merit": "punzi", "punzi_a": gate.PUNZI_A}, "samples": samples_of(problem, folder, roles, columns)}


def knapsack_input(problem, folder, roles, levels=None):
    menu = problem["menu"]
    paths = [f"path_{i:02d}" for i in range(gate.FAMILIES)]
    entries = []
    for role in roles:
        for c, sample in enumerate(problem["samples"][role]["rate"]):
            columns = {"weight": sample["weight"], "size_factor": sample["size_factor"], **{f"x_{i:02d}": gate.level_value(row) for i, row in enumerate(sample["levels"])}}
            entries.append(write_sample(folder, columns, id=f"{role}_rate_{c + 1}", role=role, kind="rate", condition_bin=f"column_{c + 1}", source_class="zero-bias", live_time_s=1.0))
        for i, row in enumerate(problem["samples"][role]["signal"][0]["levels"]):
            entries.append(write_sample(folder, {f"x_{i:02d}": gate.level_value(row), "event": np.arange(row.size) + (row.size if role == "evaluation" else 0)},
                                        id=f"{role}_family_{i:02d}", role=role, kind="signal", process=f"family_{i:02d}", condition_bin=["column_1", "column_2"]))
    return {**common(problem), "streams": {f"stream_{i:02d}": {"column": "size_factor", "factor": 10 * size} for i, size in enumerate(menu["size"].tolist())}, "menu": {"gene": "paths"},
            "paths": [{"id": p, "logic": cut(f"x_{i:02d}", menu["threshold"].tolist()[i]), "streams": [f"stream_{i:02d}"]} for i, p in enumerate(paths)], "offline": [],
            "search_space": [{"name": "paths", "type": "subset", "options": paths}],
            "processes": [{"id": f"family_{i:02d}", "kind": "signal", "rate_per_live_second": {"column_1": 1.0, "column_2": 1.0}, "paths": [p]} for i, p in enumerate(paths)],
            "objective": {"figure_of_merit": "efficiency-at-budget", "aggregation": "weighted", "weights": {f"family_{i:02d}": v for i, v in enumerate(menu["importance"].tolist())}}, "samples": entries}


def gate_input(name, folder, search, roles=("optimization",), levels=None):
    """The input document of a registered problem; its samples are written to the folder."""
    write = {"continuous": continuous_input, "categorical": categorical_input, "knapsack": knapsack_input}[name]
    return {**write(problem_of(name), Path(folder), roles, levels), "search": search}


def to_tool(name, design):
    """A design of the evidence script as candidate of the tool."""
    if name == "categorical":
        return {**design, "event_content": CONTENT_NAMES[design["event_content"]], "path_set": SET_NAMES[design["path_set"]]}
    return {"paths": [f"path_{i:02d}" for i, on in enumerate(design["paths"]) if on]} if name == "knapsack" else dict(design)


def to_evidence(name, design):
    if name == "categorical":
        return {**design, "event_content": CONTENT_NAMES.index(design["event_content"]), "path_set": SET_NAMES.index(design["path_set"])}
    return {"paths": [int(f"path_{i:02d}" in design["paths"]) for i in range(gate.FAMILIES)]} if name == "knapsack" else dict(design)


def recorded_command(record_file, events="shipped"):
    return [sys.executable, "-c", RECORDED_RUN, str(SCRIPT), str(SCRIPT.parent), str(record_file), events]


def run_tool(document, folder, *options, command=(sys.executable, str(SCRIPT))):
    """(exit code, report) of the command line."""
    path = Path(folder) / "problem.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    done = subprocess.run([*command, "--input", str(path), *options], capture_output=True, text=True, timeout=900, check=False)
    if not done.stdout:
        raise AssertionError(done.stderr)
    return done.returncode, json.loads(done.stdout)


def run_recorded(document, folder):
    """(exit code, report, record of the search that does not come from the report)."""
    path = Path(folder) / "record.json"
    code, report = run_tool(document, folder, command=recorded_command(path))
    return code, report, json.loads(path.read_text(encoding="utf-8"))


def differences(name, block, role):
    """Largest relative difference between a reported design and the reference evaluation."""
    expected = gate.evaluate(problem_of(name), to_evidence(name, block["design"]), role)
    pairs = [(block["figure_of_merit"], expected["figure"]), (block["use"], expected["use"])]
    bins = [column["condition_bins"][0] for column in block["columns"]]
    for key, reported in (("rate_hz", "rate_hz"), ("bandwidth", "bandwidth_Bps"), ("live_fraction", "live_fraction")):
        if expected.get(key):
            pairs += [(b[reported], value) for b, value in zip(bins, expected[key], strict=True)]
    pairs += [(block["yields"][kind], expected[kind]) for kind in ("signal", "background") if kind in expected]
    return max(abs(a - b) / max(abs(b), 1e-300) if b else abs(a) for a, b in pairs)


def judge_values(name, blocks):
    """Clause 3: every number of these (block, role) pairs equals the reference evaluation."""
    return max(differences(name, block, role) for block, role in blocks)


def judge_hashes(name):
    """(registered, found) sha256 of both roles, from the registration text and from the events."""
    text = (EVIDENCE.parent / "registrations.md").read_text(encoding="utf-8")
    registered_text = {role: re.search(rf"^\| {name} \| {role} \| ([0-9a-f]{{64}}) \|$", text, re.M).group(1) for role in gate.ROLES}
    return registered_text, {role: gate.digest(problem_of(name)["samples"][role]) for role in gate.ROLES}


def labels_are_right(report, evaluated):
    """Clause 5, labels: optimization-biased on every figure from the sample that chose the design, and on nothing else."""
    biased = [*report["front"], report["chosen"]["optimization"], *(c["optimization"] for c in report.get("candidates", []))]
    biased += [report["search"]["knapsack"]] if "knapsack" in report["search"] else []
    clean = [report["chosen"]["evaluation"], *(c["evaluation"] for c in report.get("candidates", []))] if evaluated else []
    return (all(b.get("optimization_label") == "optimization-biased" for b in biased) and all("optimization_label" not in b for b in clean)
            and json.dumps(report).count("optimization_label") == len(biased) and evaluated == ("evaluation" in report["chosen"]))


def shares_of_evaluated(name, report, record):
    """Hypervolume of the reported front over that of all designs that the search evaluated, with the reference point at half of the optimum and at
    figure 0. A front from the last population alone is below 1; one without its low part is below 1 at figure 0 only."""
    problem = problem_of(name)
    front = [gate.evaluate(problem, to_evidence(name, block["design"])) for block in report["front"]]
    use, figure = zip(*((u, f) for u, f in record["points"] if f is not None and u <= 1.0), strict=True)
    return [gate.front_hypervolume([p["use"] for p in front], [p["figure"] for p in front], floor) / gate.front_hypervolume(use, figure, floor)
            for floor in (gate.REFERENCE_FRACTION * registered()[name]["optimum"], 0.0)]


def judge_search(name, report, optimum=None, volume=None, volume_at_zero=None):
    """Clauses 1 and 2 for the chosen design and the front, with every design evaluated again by the evidence script. The front is judged with the
    reference point at half of the optimum (share) and at figure 0 (share_at_zero)."""
    reference, problem = registered()[name], problem_of(name)
    optimum, volume = optimum or reference["optimum"], volume or reference["hypervolume"]
    chosen = gate.judge_design(problem, to_evidence(name, report["chosen"]["design"]), optimum)
    designs = [to_evidence(name, block["design"]) for block in report["front"]]
    points = [gate.evaluate(problem, design) for design in designs]
    share, at_zero = (gate.front_hypervolume([p["use"] for p in points], [p["figure"] for p in points], floor) / whole
                      for floor, whole in ((gate.REFERENCE_FRACTION * optimum, volume), (0.0, volume_at_zero or volumes_at_zero()[name][0])))
    return {"design": chosen, "front": {"designs": len(designs), "share": share, "share_at_zero": at_zero, "feasible": all(p["use"] <= 1.0 for p in points)},
            "largest_difference": judge_values(name, [(b, "optimization") for b in [*report["front"], report["chosen"]["optimization"]]])}

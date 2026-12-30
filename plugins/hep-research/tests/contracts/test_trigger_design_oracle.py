"""TD1 (bootstrap) and TD8 of trigger-design/1 against brute force: random menus whose events are enumerated. The truth is
computed here from the logic trees and prescales alone, with no function of contracts/trigger_design.py."""
from __future__ import annotations

import functools
import itertools
import json
import random
import sys
import unittest
from collections import Counter
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
from contracts import CONTRACTS_VERSION  # noqa: E402
from contracts.schema import Report  # noqa: E402
from contracts.trigger_design import DesignRules, logic_nodes  # noqa: E402

CUTS = (1.0, 2.0, 3.0, 4.0)
POINTS = tuple(0.5 * i for i in range(1, 10))       # every cut value, and a point in every gap between two and beyond them


# ---- events: a set of events is an integer with one bit for each
class Events:
    """All combinations of the points of the axes; axes: name -> its points. The first axis runs fastest."""

    def __init__(self, axes: dict):
        self.axes = axes
        self.size, self.step = 1, {}
        for name, points in axes.items():
            self.step[name] = self.size
            self.size *= len(points)
        self.every = (1 << self.size) - 1

    def where(self, name: str, passes) -> int:
        """The events whose value of this axis passes."""
        step, points = self.step[name], self.axes[name]
        period = 0
        for i, x in enumerate(points):
            if passes(x):
                period |= ((1 << step) - 1) << (i * step)
        width, out = step * len(points), period
        while width < self.size:
            out |= out << width
            width *= 2
        return out & self.every

    def groups(self, names) -> list:
        """The events in groups that differ in these axes only."""
        fixed = [n for n in self.axes if n not in names]
        members = [sum(i * self.step[n] for n, i in zip(names, chosen)) for chosen in itertools.product(*(range(len(self.axes[n])) for n in names))]
        return [[start + m for m in members] for start in (
            sum(i * self.step[n] for n, i in zip(fixed, chosen)) for chosen in itertools.product(*(range(len(self.axes[n])) for n in fixed)))]


def fires(node: dict, events: Events, conditions: dict) -> int:
    """The events that a logic tree accepts. conditions: signal of an external node, or path of a random one -> its events."""
    op = node["op"]
    if op == "external":
        return conditions[node["signal"]]
    if op == "threshold":
        return events.where(node["variable"], (lambda x: x >= node["value"]) if node["comparison"] == ">=" else (lambda x: x <= node["value"]))
    if op == "k-of-n" and len(node["terms"]) == 1 and node["n"] > 1:
        cut = node["terms"][0]
        parts = [fires(dict(cut, variable=f"{cut['variable']} channel {i}"), events, conditions) for i in range(node["n"])]
    else:
        parts = [fires(t, events, conditions) for t in node["terms"]]
    needed = {"and": len(parts), "or": 1}.get(op, node.get("k"))
    at_least = [events.every] + [0] * needed        # at_least[j]: events in which j of the terms so far fired
    for part in parts:
        for j in range(needed, 0, -1):
            at_least[j] |= at_least[j - 1] & part
    return at_least[needed]


class Menu:
    """What each path of a design accepts, itself and one of its seeds; off: the paths that are switched off."""

    def __init__(self, ext: dict, events: Events, conditions: dict, off: frozenset = frozenset()):
        self.ext, self.events, self.conditions, self.switched_off = ext, events, conditions, off
        self.paths = {p["id"]: p for p in ext["paths"]}
        self.after = {s["id"]: s["after"] for s in ext["graph"]["stages"]}

    def on(self, name: str) -> bool:
        path = self.paths[name]
        return name not in self.switched_off and (self.first(path) or any(self.on(s) for s in self.seeds(path)))

    def first(self, path: dict) -> bool:
        return not self.after[path["stage"]]

    def seeds(self, path: dict) -> list:
        return path["seeds"] or [k for k, p in self.paths.items() if p["stage"] in self.after[path["stage"]]]

    def accepted(self, name: str) -> int:
        path = self.paths[name]
        own = self.conditions[name] if path["logic"]["op"] == "random" else fires(path["logic"], self.events, self.conditions)
        if self.first(path):
            return own
        before = 0
        for seed in self.seeds(path):
            if self.on(seed):
                before |= self.accepted(seed)
        return own & before

    def upstream(self, name: str) -> set:
        path = self.paths[name]
        return {name}.union(*(self.upstream(s) for s in ([] if self.first(path) else self.seeds(path)) if self.on(s)))


# ---- random menus
def tree(rng: random.Random, variables: tuple, depth: int, extra: tuple = ()) -> dict:
    """extra: signals of external nodes, or nodes, that a leaf can be."""
    kind = rng.choice(("threshold", "threshold", "and", "or", "k-of-n")) if depth else "threshold"
    if kind == "threshold":
        if extra and rng.random() < 0.3:
            return dict(rng.choice(extra))
        return {"op": "threshold", "variable": rng.choice(variables), "comparison": rng.choice((">=", ">=", "<=")), "value": rng.choice(CUTS), "unit": "GeV"}
    terms = [tree(rng, variables, depth - 1, extra) for _ in range(rng.choice((2, 2, 3)))]
    return {"op": kind, "terms": terms, **({"k": rng.randint(1, len(terms)), "n": len(terms)} if kind == "k-of-n" else {})}


def menu(rng: random.Random, variables: tuple, extra: tuple = (), depth: int = 2) -> dict:
    """One to three stages of paths; 'path' and 'reference' are in the last one, or the reference is before it or seeds the path."""
    stages = [f"stage{i}" for i in range(rng.randint(1, 3))]
    paths: list = []
    for i, stage in enumerate(stages):
        before = [p["id"] for p in paths if p["stage"] == stages[i - 1]] if i else []
        last = i == len(stages) - 1
        for name in (("path", "reference") if last else [f"{stage}_{j}" for j in range(rng.randint(1, 3))]):
            seeds = rng.sample(before, rng.randint(0, len(before)))
            logic = {"op": "random", "rate_hz": 1.0} if not last and rng.random() < 0.15 else tree(rng, variables, rng.randint(0, depth), extra)
            paths.append({"id": name, "stage": stage, "logic": logic, "seeds": seeds})
    if rng.random() < 0.3:  # a path that is a tightened copy of the reference, as a real one is
        path, reference = paths[-2], paths[-1]
        path["seeds"] = list(reference["seeds"])
        path["logic"] = {"op": "and", "terms": [reference["logic"], tree(rng, variables, 0, extra)]}
    probed = sorted({variables[0], *rng.sample(variables, rng.randint(1, len(variables)))} if rng.random() < 0.5 else {variables[0]})
    for p in paths:
        p.update({"class": "event", "role": "physics", "streams": ["raw"], "probed_variables": probed})
    columns = [{"id": f"column{i}", "intervals": {}, "prescales": {p["id"]: 0 for p in paths if rng.random() < (0.03 if p["stage"] == stages[-1] else 0.2)}}
               for i in range(rng.choice((1, 1, 2, 3)))]
    if rng.random() < 0.15:
        for _ in range(rng.randint(1, 3)):
            rng.choice(columns)["prescales"][rng.choice(paths)["id"]] = "unknown"
    return {"mode": "new", "conditions": {"variables": []}, "prescale_columns": columns, "graph": {"streams": [{"id": "raw"}], "stages": [
                {"id": s, "kind": "hardware", "after": stages[max(i - 1, 0):i]} for i, s in enumerate(stages)]},
            "paths": paths, "efficiency_plan": [{
                "id": "plan", "path": "path", "method": "bootstrap", "reference_path": "reference", "both_fired_rule": "once",
                "chain": {"variable": variables[0], "nested": True}}]}


def judged(ext: dict) -> set:
    rep = Report()
    version = "3.40.0" if of_several_objects(ext) else CONTRACTS_VERSION
    rules = DesignRules({"contract_version": version, "extension": ext}, rep)
    rules.plan_method("plan", rules.plans["plan"])
    return {f"{f.severity} {f.code.rsplit('td1_', 1)[-1]}" for f in rep.findings}


def looser(events: Events, tight: int, loose: int, axes: list) -> bool:
    """Whether at some values of everything else, at which the path accepts events, the reference reaches further down, or up. Along
    several axes (the channels of one variable) further down means that no event of the path is as low in all of them."""
    lengths = [range(len(events.axes[a])) for a in axes]
    corners = list(itertools.product(*lengths))
    for group in events.groups(axes):
        first = [c for c, e in zip(corners, group) if tight >> e & 1]
        second = [c for c, e in zip(corners, group) if loose >> e & 1]
        for lower in (lambda a, b: all(x <= y for x, y in zip(a, b)), lambda a, b: all(x >= y for x, y in zip(a, b))):
            if first and any(not any(lower(a, b) for a in first) for b in second):
                return True
    return False


def worlds(ext: dict) -> list:
    """For each prescale column the sets of paths that can be switched off there: one, or one for each choice of the unknown
    prescales."""
    out = []
    for column in ext["prescale_columns"]:
        still_open = [p for p, d in column["prescales"].items() if d == "unknown"]
        out.append([frozenset(p for p, d in column["prescales"].items() if d == 0) | set(chosen)
                    for n in range(len(still_open) + 1) for chosen in itertools.combinations(still_open, n)])
    return out


def size_by_column(rng: random.Random, ext: dict) -> None:
    """Give the plan a sizing by column: one or two bins that leave columns out, or count no probes there, or an unknown number."""
    names = [c["id"] for c in ext["prescale_columns"]]
    ext["efficiency_plan"][0]["sizing"] = {"bins": [{"bin": str(i), "columns": [
        {"column": c, "prescale": 1, "signal_probes": rng.choice((0, 0, 1.0e5, "unknown"))} for c in rng.sample(names, rng.randint(1, len(names)))]}
        for i in range(rng.randint(1, 2))]}


def counted(ext: dict) -> set:
    """The columns with probes; all of them when the sizing names none."""
    rows = [r for b in ext["efficiency_plan"][0].get("sizing", {"bins": []})["bins"] for r in b["columns"]]
    return {r["column"] for r in rows if r["signal_probes"]} or {c["id"] for c in ext["prescale_columns"]}


def expected(ext: dict, events: Events, conditions: dict, channels: int = 0) -> set:
    """What holds in some column whatever its unknown prescales are; open: what depends on them. One warning stands for the errors and
    open answers of the columns that the sizing does not count."""
    out: set = set()
    known: dict = {}
    for name, column in zip((c["id"] for c in ext["prescale_columns"]), worlds(ext)):
        for off in column:
            if off not in known:
                known[off] = expected_when_off(ext, events, conditions, channels, off)
        here = set.intersection(*(known[off] for off in column))
        if len({frozenset(known[off]) for off in column}) > 1:
            here.add("unresolved input_unknown")
        if name not in counted(ext):
            here = {f if f.startswith("warning") else "warning column_not_counted" for f in here}
        out |= here
    return out


def expected_when_off(ext: dict, events: Events, conditions: dict, channels: int, off: frozenset) -> set:
    menu_ = Menu(ext, events, conditions, off)
    if not (menu_.on("path") and menu_.on("reference")):
        return set()
    tight, loose = menu_.accepted("path"), menu_.accepted("reference")
    variable = ext["efficiency_plan"][0]["chain"]["variable"]

    def axes(name: str) -> list:
        return [f"{name} channel {i}" for i in range(channels)] if channels and name == variable else [name]

    def cut(node: dict) -> bool:
        return node.get("variable") == variable or any(cut(t) for t in node.get("terms", []))
    out = set()
    if not any(cut(menu_.paths[p]["logic"]) for p in menu_.upstream("reference")) or not looser(events, tight, loose, axes(variable)):
        out.add("error reference_not_looser")
    missed = tight & ~loose
    if missed:
        measured = [a for name in {variable, *menu_.paths["path"]["probed_variables"]} for a in axes(name)]
        by_value = any(any(missed >> e & 1 for e in group) and any(loose >> e & 1 for e in group) for group in events.groups(measured))
        out.add(f"{'error' if by_value else 'warning'} chain_not_nested")
    return out


def seeds_bring_events(ext: dict) -> bool:
    menus = [Menu(ext, Events({}), {}, column[0]) for column in worlds(ext)]
    return any(m.on("path") and m.on("reference") for m in menus)


def of_several_objects(ext: dict) -> bool:
    """Whether the rules may read one variable name as several objects: two terms of a majority name it, or a term of a majority names it and the
    menu cuts on it from both sides. The events here have one value of each variable, which is how contracts 3.40.0 reads such a menu;
    test_two_objects_under_one_name has events with several objects for the later reading."""
    def cuts(node: dict) -> list:
        return [node] if node["op"] == "threshold" else [c for t in node.get("terms", []) for c in cuts(t)]

    def majorities(node: dict) -> list:
        return [node] * (node["op"] == "k-of-n") + [m for t in node.get("terms", []) for m in majorities(t)]
    logics = [p["logic"] for p in ext["paths"]]
    named = [Counter(v for t in m["terms"] for v in {c["variable"] for c in cuts(t)}) for logic in logics for m in majorities(logic)]
    signs = {(c["variable"], c["comparison"]) for logic in logics for c in cuts(logic)}
    return any({(v, ">="), (v, "<=")} <= signs for names in named for v in names) or any(
        c > 1 for logic in logics for m in majorities(logic) if m["k"] > 1 for c in Counter(v for t in m["terms"] for v in {c["variable"] for c in cuts(t)}).values())


def fired_at_random(ext: dict) -> list:
    return [p["id"] for p in ext["paths"] if p["logic"]["op"] == "random"]


class BootstrapOracle(unittest.TestCase):
    def test_thresholds_and_random_triggers(self):
        """Without a condition that is no threshold every answer is exact, and none is left open."""
        rng, seen, done = random.Random(20261226), Counter(), 0
        while done < 6000:
            variables = ("x", "y", "z")[:rng.randint(1, 3)]
            ext = menu(rng, variables)
            triggers = fired_at_random(ext)
            if not seeds_bring_events(ext) or (len(variables) == 3 and len(triggers) > 1):
                continue
            if rng.random() < 0.3:
                size_by_column(rng, ext)
            events = Events({**{v: POINTS for v in variables}, **{t: (0, 1) for t in triggers}})
            want = expected(ext, events, {t: events.where(t, bool) for t in triggers})
            self.assertEqual(judged(ext), want, ext)
            seen["several objects" if of_several_objects(ext) else "one object"] += 1
            seen[frozenset(want)] += 1
            seen["not counted"] += "warning column_not_counted" in want
            seen["open"] += "unresolved input_unknown" in want
            seen["columns differ"] += len({frozenset(expected_when_off(ext, events, {t: events.where(t, bool) for t in triggers}, 0, off))
                                           for column in worlds(ext) for off in column}) > 1 if done < 1000 else 0
            done += 1
        self.assertGreater(min(seen["open"], seen["columns differ"], seen["not counted"], seen["several objects"], seen["one object"]), 100, seen)
        self.assertGreater(min(seen[k] for k in (frozenset(), frozenset({"error chain_not_nested"}), frozenset({"error reference_not_looser"}),
                                                 frozenset({"warning chain_not_nested"}),
                                                 frozenset({"error reference_not_looser", "error chain_not_nested"}))), 50, seen)

    def test_conditions_that_are_no_threshold(self):
        """An answer that is given holds whatever the unshared conditions are; one is left open only when there is such a condition."""
        rng, seen, done = random.Random(7), Counter(), 0
        signals = tuple({"op": "external", "signal": name, **more} for name, more in (("a", {"cut_variables": []}), ("b", {"cut_variables": ["x"]}), ("c", {})))
        while done < 3000:
            variables = ("x", "y")[:rng.randint(1, 2)]
            ext = menu(rng, variables, signals, depth=1)
            if not seeds_bring_events(ext) or fired_at_random(ext):
                continue
            done += 1
            got = judged(ext)
            menu_ = Menu(ext, Events({}), {})
            unknown = "unresolved input_unknown" in got

            def named(node: dict) -> set:
                return ({node["signal"]} if "signal" in node else set()).union(*(named(t) for t in node.get("terms", [])))
            in_path, in_reference = (set().union(*(named(menu_.paths[k]["logic"]) for k in menu_.upstream(p))) for p in ("path", "reference"))
            is_open = "unresolved chain_not_decided" in got
            seen["open" if is_open else "decided"] += 1
            if not in_path | in_reference:
                self.assertFalse(is_open, ext)
            for _ in range(3):  # shared conditions hold or not at will; the others are any function of the event
                events = Events({**{v: POINTS for v in variables}, **{s: (0, 1) for s in in_path & in_reference}})
                conditions = {s: events.where(s, bool) if s in in_path & in_reference else rng.getrandbits(events.size) for s in "abc"}
                want = expected(ext, events, conditions)
                if not is_open and not unknown and not any("chain_not_nested" in f for f in got):
                    self.assertFalse({"error chain_not_nested", "warning chain_not_nested"} & want, ext)
                if "error reference_not_looser" in got:
                    self.assertIn("error reference_not_looser", want, ext)
                if "error chain_not_nested" in got or "warning chain_not_nested" in got:
                    self.assertTrue({"error chain_not_nested", "warning chain_not_nested"} & want, ext)
        self.assertGreater(min(seen.values()), 500, seen)

    def test_two_objects_under_one_name(self):
        """Events with an energy and up to four muons, each at one of seven angles. The menus ask for pairs of muons by one name, whose cuts exclude each
        other or overlap, for a muon together with a signal, for a plain muon, and have vetoes on all of these. An error is never wrong, neither
        for a bootstrap nor for an implied reference. Most paths that never fire are found."""
        angles = (-2.0, -0.8, -0.3, 0.0, 0.3, 0.8, 2.0)
        energies = POINTS[::2]
        rest = [(signals, muons) for signals in itertools.product((False, True), repeat=2)
                for n in range(5) for muons in itertools.combinations_with_replacement(angles, n)]
        every = (1 << len(energies) * len(rest)) - 1             # one bit for each event, the energies one after the other
        known: dict = {}

        def cut(name: str, sign: str, value: float) -> dict:
            return {"op": "threshold", "variable": name, "comparison": sign, "value": value, "unit": "1"}

        def muon(node: dict, angle: float) -> bool:
            return angle >= node["value"] if node["comparison"] == ">=" else angle <= node["value"]

        def holds(node: dict, signals: tuple, muons: tuple) -> bool:
            """A condition on signals and muons: one cut, several on one muon, or a majority, whose chosen terms each have a muon of their own."""
            for chosen in itertools.combinations(node["terms"], node["k"]) if node["op"] == "k-of-n" else [[node]]:
                about = [t.get("terms", [t]) for t in chosen if t.get("variable", "eta") == "eta"]
                if all(signals["ab".index(t["variable"])] for t in chosen if t.get("variable", "eta") != "eta") and any(
                        all(muon(c, m) for cuts, m in zip(about, some) for c in cuts) for some in itertools.permutations(muons, len(about))):
                    return True
            return False

        def true(node: dict) -> int:
            """The events in which the node holds."""
            if "veto" in node:
                return true({k: v for k, v in node.items() if k != "veto"}) & ~true(node["veto"])
            terms = node.get("terms", [])
            if node["op"] == "or" or (node["op"] == "and" and terms[0].get("variable") != "eta"):
                return functools.reduce(int.__or__ if node["op"] == "or" else int.__and__, map(true, terms))
            text = json.dumps(node)
            if text not in known:
                known[text] = sum(1 << i * len(rest) + j for i, energy in enumerate(energies) for j in range(len(rest)) if energy >= node["value"]) \
                    if node.get("variable") == "x" else sum(1 << j for j, other in enumerate(rest) if holds(node, *other)) * (every // ((1 << len(rest)) - 1))
            return known[text]

        def about_muons(rng: random.Random, veto: bool = False) -> dict:
            low, high = cut("eta", ">=", rng.choice((-1.0, 0.0, 1.0))), cut("eta", "<=", rng.choice((-1.0, 0.0, 1.0)))
            a, b = cut("a", ">=", 1.0), cut("b", ">=", 1.0)
            inside = {"op": "and", "terms": [cut("eta", ">=", rng.choice((-1.0, -0.6))), cut("eta", "<=", rng.choice((0.0, 0.6)))]}  # of one muon
            terms = rng.choice(([inside] if veto else [low, high], [inside, a], [inside, low], [low, high], [low, cut("eta", ">=", rng.choice((0.0, 1.0)))], [a, low, high], [low, a], [high, b], [low], [a], [a, b]))
            return terms[0] if len(terms) == 1 else {"op": "k-of-n", "k": rng.choice((1, 2, 2, 2)), "n": len(terms), "terms": terms}

        def logic(rng: random.Random) -> dict:
            energy, some = cut("x", ">=", rng.choice(CUTS)), [about_muons(rng) for _ in range(rng.choice((0, 1, 1, 2)))]
            node: dict = {"op": "and", "terms": [energy, *some]} if some else energy
            if rng.random() < 0.2:
                node = {"op": "or", "terms": [cut("x", ">=", rng.choice(CUTS)), node]}
            return {**node, "veto": rng.choice([*some, about_muons(rng, True)])} if rng.random() < 0.3 else node
        rng, seen = random.Random(37), Counter()
        for _ in range(6000):
            paths = [{"id": k, "stage": stage, "logic": logic(rng), "seeds": [], "class": "event", "role": "physics", "streams": ["raw"], "probed_variables": ["x"]}
                     for k, stage in (("seed", "first"), ("path", "second"), ("reference", "second"))]
            if rng.random() < 0.5:                                # the reference is a looser copy of the path
                looser_copy = json.loads(json.dumps(paths[1]["logic"]))
                for node in (n for n in logic_nodes({k: v for k, v in looser_copy.items() if k != "veto"}) if n["op"] == "threshold" and n["variable"] in "xeta"):
                    node["value"] += rng.choice((0.0, 1.0)) * (1 if node["comparison"] == "<=" else -1)
                paths[2]["logic"] = looser_copy
            ext = {"mode": "new", "conditions": {"variables": []}, "prescale_columns": [{"id": "column", "intervals": {}, "prescales": {}}],
                   "graph": {"streams": [{"id": "raw"}], "stages": [{"id": "first", "kind": "hardware", "after": []}, {
                       "id": "second", "kind": "hardware", "after": ["first"]}]}, "paths": paths, "efficiency_plan": [{
                           "id": "plan", "path": "path", "method": "bootstrap", "reference_path": "reference", "both_fired_rule": "once",
                           "chain": {"variable": "x", "nested": True}}]}
            seed, path, reference = (p["logic"] for p in paths)
            tight, loose = (true(seed) & true(node) for node in (path, reference))
            fires = [[events >> i * len(rest) & (1 << len(rest)) - 1 for i in range(len(energies))] for events in (tight, loose)]
            somewhere, below, reaches = functools.reduce(int.__or__, fires[0]), 0, False
            for of_path, of_reference in zip(*fires):
                below |= of_path
                reaches |= bool(of_reference & somewhere & ~below)
            rep = Report()
            rules = DesignRules({"contract_version": CONTRACTS_VERSION, "extension": ext}, rep)
            rules.paths_that_never_fire()
            never = {f.path.rsplit(".", 1)[-1] for f in rep.findings}
            for name, accepted in (("path", tight), ("reference", loose), ("seed", true(seed))):
                self.assertFalse(name in never and accepted, (name, ext))
                seen["never fires, " + ("found" if name in never else "not found")] += not accepted
            rep = Report()
            rules = DesignRules({"contract_version": CONTRACTS_VERSION, "extension": ext}, rep)
            rules.plan_method("plan", rules.plans["plan"])
            got = {f"{f.severity} {f.code.rsplit('td1_', 1)[-1]}" for f in rep.findings}
            implied, _ = rules.compare_implied("path", "reference", frozenset(), 0)
            seen["open" if any(f.startswith("unresolved") for f in got) else "decided"] += 1
            parts = path["terms"] if path["op"] == "or" else [path]
            if not all(true(seed) & true(part) & ~(true(path["veto"]) if "veto" in path else 0) for part in parts):
                # of a path that never fires, or has an alternative that never does, nothing is asked about its reference
                continue
            self.assertFalse("error reference_not_looser" in got and reaches, ext)
            self.assertFalse(any("chain_not_nested" in f and not f.startswith("unresolved") for f in got) and not tight & ~loose, ext)
            if tight & ~loose and loose & ~tight and "veto" not in json.dumps(ext):
                seen["certainly not implied, " + ("found" if "reference_not_implied" in {name for name, _, _ in implied} else "not found")] += 1
            for name, _, _ in implied:
                seen["implied: " + name] += 1
                self.assertFalse(name == "reference_not_implied" and not tight & ~loose, ext)
                self.assertFalse(name == "reference_not_looser" and loose & ~tight, ext)
        self.assertGreater(min(seen["open"], seen["decided"], seen["never fires, found"], seen["implied: reference_not_implied"], seen["implied: reference_not_looser"]), 100, seen)
        self.assertGreater(seen["never fires, found"], seen["never fires, not found"], seen)
        self.assertGreater(seen["certainly not implied, found"], 2 * seen["certainly not implied, not found"], seen)

    def test_scores_of_a_model_and_working_point(self):
        """Score nodes, or thresholds on a score at the working point (not both in one menu: the two forms are not compared). In truth
        a score is a variable of its model, cut at the working point; what is not stated can be any model or working point."""
        rng, seen, done = random.Random(23), Counter(), 0
        node = {"op": "score", "cut_variables": ["network_score"]}
        cut = {"op": "threshold", "variable": "network_score", "comparison": ">=", "value": 2.0}
        models, working_points = ("network A", "network B"), (1.0, 3.0)

        def real(logic: dict, model: str, point: float) -> dict:
            if logic["op"] == "score" or logic.get("variable") == "network_score":
                return dict(cut, variable=model, value=point)
            return dict(logic, terms=[real(t, model, point) for t in logic["terms"]]) if "terms" in logic else logic

        def scored(logic: dict) -> bool:
            return logic["op"] == "score" or logic.get("variable") == "network_score" or any(map(scored, logic.get("terms", [])))

        def certain(found: set, code: str) -> set:
            return {f for f in found if code in f and not f.startswith("unresolved")}
        while done < 3000:
            variables = ("x", "y")[:rng.randint(1, 2)]
            form = rng.choice((node, node, cut))
            ext = menu(rng, variables, (form,), depth=1)
            if not seeds_bring_events(ext) or fired_at_random(ext) or not any(scored(p["logic"]) for p in ext["paths"]):
                continue
            done += 1
            same = rng.random() < 0.4
            points = (cut["value"],) if form is cut else working_points
            for p in ext["paths"]:
                if scored(p["logic"]):
                    p["score"] = {"model": models[0] if same else rng.choice(models), "working_point": points[0] if same else rng.choice(points)}
                    if not same and rng.random() < 0.15:
                        p["score"][rng.choice(("model", "working_point"))] = "unknown"
                    if (not same or form is cut) and rng.random() < 0.15:
                        p["score"].pop("working_point")
            got = judged(ext)
            is_open = any(f.startswith("unresolved") for f in got)
            seen["same score, " * same + ("open" if is_open else "decided")] += 1
            for _ in range(1 if same else 3):
                truth = dict(ext, paths=[dict(p, logic=real(p["logic"], *(
                    rng.choice(values) if p.get("score", {}).get(k, "unknown") == "unknown" else p["score"][k]
                    for k, values in (("model", models), ("working_point", points))))) for p in ext["paths"]])
                want = expected(truth, Events({**{v: POINTS for v in variables}, **{m: (0.0, 1.5, 2.5, 4.0) for m in models}}), {})
                if same and form is cut:
                    self.assertEqual(got, want, ext)
                for code in ("reference_not_looser", "chain_not_nested"):  # of score nodes the severity is not compared
                    self.assertTrue(certain(want, code) or not certain(got, code), (code, ext))
                    self.assertTrue(certain(got, code) or is_open or not certain(want, code), (code, ext))
        self.assertGreater(min(seen.values()), 300, seen)
        self.assertGreater(seen["same score, decided"], seen["same score, open"], seen)

    def test_shared_threshold_of_several_channels(self):
        """k of n channels above, or below, one threshold: exact for every k, left open when the variable is also cut plainly."""
        rng, seen, done = random.Random(11), Counter(), 0
        while done < 1000:
            channels, plain = rng.choice((2, 3)), rng.random() < 0.3
            majority = tuple({"op": "k-of-n", "k": k, "n": channels, "terms": [
                {"op": "threshold", "variable": "charge", "comparison": sign, "value": v, "unit": "GeV"}]}
                for sign in (">=", ">=", "<=") for k in range(1, channels + 1) for v in CUTS[:3])
            ext = menu(rng, ("charge", "y"), depth=1)
            for p in ext["paths"]:
                p["logic"] = dict(rng.choice(majority)) if rng.random() < 0.6 else {"op": rng.choice(("and", "or")), "terms": [
                    dict(rng.choice(majority)), rng.choice((tree(rng, ("y",), 0), dict(rng.choice(majority))))]}
                p["probed_variables"] = ["charge"]
            if plain:
                ext["paths"][-1]["logic"] = {"op": "or", "terms": [ext["paths"][-1]["logic"], tree(rng, ("charge",), 0)]}
            if not seeds_bring_events(ext):
                continue
            done += 1
            events = Events({**{f"charge channel {i}": POINTS[:7] for i in range(channels)}, "y": POINTS})
            got = judged(ext)
            seen[plain] += 1
            if not plain:
                self.assertEqual(got, expected(ext, events, {}, channels), ext)
                continue
            if "unresolved input_unknown" in got:
                continue
            for relation in (min, max, lambda values: 0.5):  # how the plain value hangs together with the channels is not stated
                values = [events.where(f"charge channel {i}", lambda x: x >= 2.0) for i in range(channels)]
                one = values[0] if relation is min else (values[0] | values[1]) if relation is max else 0
                cut = ext["paths"][-1]["logic"]["terms"][1]
                ext["paths"][-1]["logic"]["terms"][1] = {"op": "external", "signal": "plain"}
                want = expected(ext, events, {"plain": one}, channels)
                ext["paths"][-1]["logic"]["terms"][1] = cut
                silent = not any("chain_not" in f for f in got)
                self.assertFalse(silent and want & {"error chain_not_nested", "warning chain_not_nested"}, ext)
                self.assertTrue(got & want or "error reference_not_looser" not in got, ext)
        self.assertGreater(min(seen.values()), 50, seen)


# ---- TD8
class UnreducedSampleOracle(unittest.TestCase):
    PRESCALES = (0, 1, 2, 5, 10)

    def design(self, rng: random.Random) -> tuple:
        """(extension, {column: (assumed share, least and largest kept share, whether TD2 reports that the trigger is off)} of the
        columns in which the stage can run, those in which an unknown prescale decides whether it does). The stage has the path that is
        measured, a third one, and the random trigger or not: then that is a path of another stage, and does not make this one run."""
        columns = [f"column{i}" for i in range(rng.randint(1, 3))]
        seeds = [f"seed{i}" for i in range(rng.choice((0, 0, 1, 2)))]
        same = rng.random() < 0.4
        prescales = {c: {p: rng.choice(self.PRESCALES[1:] if p != "random" else self.PRESCALES) for p in ("random", *seeds)} for c in columns}
        if same:
            prescales = dict.fromkeys(columns, prescales[columns[0]])
        others = {c: {p: rng.choice((0, 0, 1, 7, "unknown")) for p in ("measured", "third")} for c in columns}
        rows = [{"id": c, "intervals": {}, "prescales": dict(prescales[c])} for c in columns]
        kept, assumed = {}, {}
        for row in rows:
            own, *before = (Fraction(1, d) if d else Fraction(0) for d in row["prescales"].values())
            low, high = (own * min(before), own * min(Fraction(1), sum(before))) if before else (own, own)
            if rng.random() < 0.2 and high:
                low = high = Fraction(high * rng.choice((1, Fraction(1, 2), Fraction(9, 10))))
                row["kept_shares"] = {"random": float(high)}
            kept[row["id"]] = low, high
        shares = [Fraction(1, d) for d in (1, 2, 4, 5, 10, 20, 50, 100)]
        if rng.random() < 0.5:
            share = rng.choice(shares)
            sizing = {"prescale": share.denominator, "bins": [{"bin": "all", "target_sigma": 1.0, "efficiency": 0.9, "signal_probes": 1.0}]}
            assumed = dict.fromkeys(columns, share)
        else:
            bins = []
            for i in range(rng.randint(1, 2)):
                parts = [{"column": c, "prescale": rng.choice(shares).denominator, "signal_probes": rng.choice((0, 1.0, 1.0))}
                         for c in rng.sample(columns, rng.randint(1, len(columns)))]
                bins.append({"bin": str(i), "target_sigma": 1.0, "efficiency": 0.9, "columns": parts})
            for c in columns:
                assumed[c] = max((Fraction(1, p["prescale"]) for b in bins for p in b["columns"] if p["column"] == c and p["signal_probes"]), default=Fraction(0))
            sizing = {"bins": bins}
        for row in rows:
            row["prescales"].update(others[row["id"]])
        elsewhere = rng.random() < 0.4
        runs = [c for c in columns if prescales[c]["random"] and not elsewhere or any(others[c].values())]
        perhaps = [c for c in runs if (elsewhere or not prescales[c]["random"]) and not {1, 7} & set(others[c].values())]
        nowhere = not any(prescales[c]["random"] for c in columns)
        one_share = "prescale" in sizing
        needed = {c: one_share or assumed[c] or not any(assumed.values()) for c in columns}
        reported = {c: not prescales[c]["random"] and bool(nowhere or (others[c]["measured"] in (1, 7) and needed[c]) or (not one_share and assumed[c]))
                    for c in columns}
        sample = {"kind": rng.choice(("random-trigger", "random-trigger", "unreduced")), "sizing_plan": "plan"}

        def fraction(c: str) -> float:
            return float(rng.choice([assumed[c], *kept[c], sum(kept[c]) / 2, rng.choice(shares), kept[c][1] * Fraction(1001, 1000)]))
        if rng.random() < 0.6:
            sample["columns"] = [{"column": c, "fraction": min(1.0, fraction(c))} for c in columns if rng.random() < 0.9]
        if not sample.get("columns"):
            sample.pop("columns", None)
            sample["fraction"] = min(1.0, fraction(rng.choice(columns)))
        stages = [{"id": "before", "kind": "hardware", "after": []}, {"id": "readout", "kind": "front-end-self-trigger", "after": ["before"], "unreduced_sample": sample},
                  {"id": "side", "kind": "hardware", "after": ["before"]}]
        paths = [{"id": s, "stage": "before", "class": "event", "role": "monitoring", "seeds": []} for s in seeds] + [
            {"id": p, "stage": "side" if elsewhere and p == "random" else "readout", "class": "event", "role": r, "seeds": seeds if p == "random" else []} for p, r in (
                ("random", "unbiased"), ("measured", "physics"), ("third", "monitoring"))]
        return ({"mode": "new", "conditions": {"variables": []}, "prescale_columns": rows, "graph": {"streams": [], "stages": stages}, "paths": paths,
                 "efficiency_plan": [{"id": "plan", "path": "measured", "method": "unbiased-stream", "reference_path": "random", "sizing": sizing}]},
                {c: (assumed[c], *kept[c], reported[c]) for c in runs}, perhaps)

    @staticmethod
    def wrong(sample: dict, runs: dict, fraction: float, column: str) -> set:
        near = 1e-10  # float against fraction
        assumed, low, high, _ = runs[column]
        out = {"error fraction_too_small"} if fraction < assumed - near else set()
        if sample["kind"] == "random-trigger" and fraction > high + near:
            out.add("error fraction_not_kept")
        elif sample["kind"] == "random-trigger" and fraction > low + near:
            out.add("unresolved kept_share_not_stated")
        return out

    def judged_when_open(self, sample: dict, runs: dict, perhaps: list) -> set:
        """What is wrong only if the stage runs in a column in which that is unknown is one open input."""
        want = self.expected(sample, runs)
        if "error unreduced_sample_missing" in want or not perhaps:
            return want
        fractions = {r["column"]: r["fraction"] for r in sample["columns"]} if "columns" in sample else dict.fromkeys(runs, sample["fraction"])

        def errors(columns) -> set:
            """What is wrong in one of these columns, without an off trigger that TD2 reports."""
            return {f for c in columns if c in fractions for f in self.wrong(sample, runs, fractions[c], c) if f.startswith("error") and not (
                "columns" not in sample and f == "error fraction_not_kept" and not runs[c][2] and runs[c][3])}
        given = {f for f in want if f.startswith("error")}
        certain = self.expected(sample, {c: v for c, v in runs.items() if c not in perhaps})
        return want - (given - certain) | ({"unresolved input_unknown"} if given & errors(perhaps) else set())

    def expected(self, sample: dict, runs: dict) -> set:
        random_trigger = sample["kind"] == "random-trigger"
        wrong = functools.partial(self.wrong, sample, runs)
        stated = {r["column"]: r["fraction"] for r in sample.get("columns", [])}
        if not any(stated.values() or [sample.get("fraction")]):
            return {"error unreduced_sample_missing"}
        if stated:
            out = set().union(*(wrong(f, c) for c, f in stated.items() if c in runs))
            left = {c for c in set(runs) - set(stated) if not random_trigger or runs[c][2]}
            return out | ({"unresolved fraction_by_column_not_stated"} if left else set())
        each = {c: wrong(sample["fraction"], c) for c in runs}
        nothing = {c for c in runs if random_trigger and not runs[c][2]}
        out = {"error fraction_not_kept"} if any(not runs[c][3] for c in nothing) else set()
        if random_trigger and len({runs[c][1:3] for c in set(runs) - nothing}) > 1:
            low = {"error fraction_too_small"} & set.intersection(*each.values())
            return out | low | {"unresolved fraction_by_column_not_stated"} | (
                {"error fraction_not_kept"} & set.intersection(*(each[c] for c in set(runs) - nothing)))
        return out.union(*(each[c] - ({"error fraction_not_kept"} if c in nothing else set()) for c in runs))

    def test_against_the_shares_of_each_column(self):
        rng, seen = random.Random(3), Counter()
        for _ in range(4000):
            ext, runs, perhaps = self.design(rng)
            if not runs:
                continue  # the stage never runs
            rep = Report()
            DesignRules({"extension": ext}, rep).unreduced_samples()
            got = {f"{f.severity} {f.code.rsplit('td8_', 1)[-1]}" for f in rep.findings}
            want = self.judged_when_open(ext["graph"]["stages"][1]["unreduced_sample"], runs, perhaps)
            self.assertEqual(got, want, (ext, runs))
            of_sizing = Report()
            rules = DesignRules({"extension": ext}, of_sizing)
            rules.reference_paths()
            rules.sizing("plan", rules.plans["plan"])
            messages = " ".join(f.message for f in of_sizing.errors if f.code.endswith(("path_switched_off", "prescale_larger_than_sized")))
            for column, (_, _, high, reported) in runs.items():
                if not high:
                    self.assertEqual(f"'{column}'" in messages, reported, (column, messages, ext))
            seen["columns" in ext["graph"]["stages"][1]["unreduced_sample"], frozenset(want)] += 1
            silent = [c for c, (_, _, high, reported) in runs.items() if not high and not reported]
            seen["the trigger is off, the stage runs"] += bool(set(silent) - set(perhaps))
            seen["open whether the stage runs"] += "unresolved input_unknown" in want
            seen["open, the trigger keeps something"] += "unresolved input_unknown" in want and any(runs[c][2] for c in perhaps)
        self.assertGreater(sum(seen.values()), 2000)
        self.assertGreater(min(seen["the trigger is off, the stage runs"], seen["open whether the stage runs"],
                               seen["open, the trigger keeps something"]), 100, seen)
        for form in (True, False):
            self.assertGreater(seen[form, frozenset()], 100, seen)


if __name__ == "__main__":
    unittest.main()

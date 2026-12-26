"""TD1 (bootstrap) and TD8 of trigger-design/1-rc against brute force: random menus whose events are enumerated. The truth is
computed here from the logic trees and prescales alone, with no function of contracts/trigger_design.py."""
from __future__ import annotations

import itertools
import random
import sys
import unittest
from collections import Counter
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
from contracts.schema import Report  # noqa: E402
from contracts.trigger_design import DesignRules  # noqa: E402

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
    """What each path of a design accepts, itself and one of its seeds."""

    def __init__(self, ext: dict, events: Events, conditions: dict):
        self.ext, self.events, self.conditions = ext, events, conditions
        self.paths = {p["id"]: p for p in ext["paths"]}
        self.after = {s["id"]: s["after"] for s in ext["graph"]["stages"]}

    def on(self, name: str) -> bool:
        path = self.paths[name]
        return path.get("prescale", 1) != 0 and (self.first(path) or any(self.on(s) for s in self.seeds(path)))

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
            paths.append({"id": name, "stage": stage, "logic": logic, "seeds": seeds, "prescale": 0 if not last and rng.random() < 0.1 else 1})
    if rng.random() < 0.3:  # a path that is a tightened copy of the reference, as a real one is
        path, reference = paths[-2], paths[-1]
        path["seeds"] = list(reference["seeds"])
        path["logic"] = {"op": "and", "terms": [reference["logic"], tree(rng, variables, 0, extra)]}
    probed = sorted({variables[0], *rng.sample(variables, rng.randint(1, len(variables)))} if rng.random() < 0.5 else {variables[0]})
    for p in paths:
        p.update({"class": "event", "role": "physics", "streams": ["raw"], "probed_variables": probed})
    return {"mode": "new", "conditions": {"variables": []}, "prescale_columns": [{"id": "all", "intervals": {}}],
            "graph": {"streams": [{"id": "raw"}], "stages": [{"id": s, "kind": "hardware", "after": stages[max(i - 1, 0):i]} for i, s in enumerate(stages)]},
            "paths": paths, "efficiency_plan": [{
                "id": "plan", "path": "path", "method": "bootstrap", "reference_path": "reference", "both_fired_rule": "once",
                "chain": {"variable": variables[0], "nested": True}}]}


def judged(ext: dict) -> set:
    rep = Report()
    rules = DesignRules({"extension": ext}, rep)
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


def expected(ext: dict, events: Events, conditions: dict, channels: int = 0) -> set:
    menu_ = Menu(ext, events, conditions)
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
    menu_ = Menu(ext, Events({}), {})
    return menu_.on("path") and menu_.on("reference")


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
            events = Events({**{v: POINTS for v in variables}, **{t: (0, 1) for t in triggers}})
            want = expected(ext, events, {t: events.where(t, bool) for t in triggers})
            self.assertEqual(judged(ext), want, ext)
            seen[frozenset(want)] += 1
            done += 1
        self.assertGreater(min(seen[k] for k in (frozenset(), frozenset({"error chain_not_nested"}), frozenset({"error reference_not_looser"}),
                                                 frozenset({"warning chain_not_nested"}),
                                                 frozenset({"error reference_not_looser", "error chain_not_nested"}))), 100, seen)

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
                if not is_open and not any("chain_not_nested" in f for f in got):
                    self.assertFalse({"error chain_not_nested", "warning chain_not_nested"} & want, ext)
                if "error reference_not_looser" in got:
                    self.assertIn("error reference_not_looser", want, ext)
                if "error chain_not_nested" in got or "warning chain_not_nested" in got:
                    self.assertTrue({"error chain_not_nested", "warning chain_not_nested"} & want, ext)
        self.assertGreater(min(seen.values()), 500, seen)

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
        """(extension, {column: (assumed share, least and largest kept share)} of the columns in which the stage runs)."""
        columns = [f"column{i}" for i in range(rng.randint(1, 3))]
        seeds = [f"seed{i}" for i in range(rng.choice((0, 0, 1, 2)))]
        same = rng.random() < 0.4
        prescales = {c: {p: rng.choice(self.PRESCALES[1:] if p != "random" else self.PRESCALES) for p in ("random", *seeds)} for c in columns}
        if same:
            prescales = dict.fromkeys(columns, prescales[columns[0]])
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
            sizing = {"prescale": share.denominator, "bins": [{"bin": "all", "signal_probes": 1.0}]}
            assumed = dict.fromkeys(columns, share)
        else:
            bins = []
            for i in range(rng.randint(1, 2)):
                parts = [{"column": c, "prescale": rng.choice(shares).denominator, "signal_probes": rng.choice((0, 1.0, 1.0))}
                         for c in rng.sample(columns, rng.randint(1, len(columns)))]
                bins.append({"bin": str(i), "columns": parts})
            for c in columns:
                assumed[c] = max((Fraction(1, p["prescale"]) for b in bins for p in b["columns"] if p["column"] == c and p["signal_probes"]), default=Fraction(0))
            sizing = {"bins": bins}
        runs = [c for c in columns if prescales[c]["random"]]
        sample = {"kind": rng.choice(("random-trigger", "random-trigger", "unreduced")), "sizing_plan": "plan"}

        def fraction(c: str) -> float:
            return float(rng.choice([assumed[c], *kept[c], sum(kept[c]) / 2, rng.choice(shares), kept[c][1] * Fraction(1001, 1000)]))
        if rng.random() < 0.6:
            sample["columns"] = [{"column": c, "fraction": min(1.0, fraction(c))} for c in columns if rng.random() < 0.9]
        if not sample.get("columns"):
            sample.pop("columns", None)
            sample["fraction"] = min(1.0, fraction(rng.choice(columns)))
        stages = [{"id": "before", "kind": "hardware", "after": []}, {"id": "readout", "kind": "front-end-self-trigger", "after": ["before"], "unreduced_sample": sample}]
        paths = [{"id": s, "stage": "before", "class": "event", "role": "monitoring", "seeds": []} for s in seeds] + [
            {"id": "random", "stage": "readout", "class": "event", "role": "unbiased", "seeds": seeds}]
        return ({"mode": "new", "conditions": {"variables": []}, "prescale_columns": rows, "graph": {"streams": [], "stages": stages}, "paths": paths,
                 "efficiency_plan": [{"id": "plan", "path": "random", "method": "unbiased-stream", "reference_path": "random", "sizing": sizing}]},
                {c: (assumed[c], *kept[c]) for c in runs})

    def expected(self, sample: dict, runs: dict) -> set:
        random_trigger = sample["kind"] == "random-trigger"
        near = 1e-10  # float against fraction

        def wrong(fraction: float, column: str) -> set:
            assumed, low, high = runs[column]
            out = {"error fraction_too_small"} if fraction < assumed - near else set()
            if random_trigger and fraction > high + near:
                out.add("error fraction_not_kept")
            elif random_trigger and fraction > low + near:
                out.add("unresolved kept_share_not_stated")
            return out
        stated = {r["column"]: r["fraction"] for r in sample.get("columns", [])}
        if not any(stated.values() or [sample.get("fraction")]):
            return {"error unreduced_sample_missing"}
        if stated:
            out = set().union(*(wrong(f, c) for c, f in stated.items() if c in runs))
            return out | ({"unresolved fraction_by_column_not_stated"} if set(runs) - set(stated) else set())
        each = [wrong(sample["fraction"], c) for c in runs]
        if random_trigger and len({kept for _, *kept in map(tuple, runs.values()) for kept in [tuple(kept)]}) > 1:
            return {"unresolved fraction_by_column_not_stated"} | (set.intersection(*each) - {"unresolved kept_share_not_stated"})
        return set().union(*each)

    def test_against_the_shares_of_each_column(self):
        rng, seen = random.Random(3), Counter()
        for _ in range(4000):
            ext, runs = self.design(rng)
            if not runs:
                continue  # the stage never runs
            rep = Report()
            DesignRules({"extension": ext}, rep).unreduced_samples()
            got = {f"{f.severity} {f.code.rsplit('td8_', 1)[-1]}" for f in rep.findings}
            want = self.expected(ext["graph"]["stages"][1]["unreduced_sample"], runs)
            self.assertEqual(got, want, (ext, runs))
            seen["columns" in ext["graph"]["stages"][1]["unreduced_sample"], frozenset(want)] += 1
        self.assertGreater(sum(seen.values()), 2000)
        for form in (True, False):
            self.assertGreater(seen[form, frozenset()], 100, seen)


if __name__ == "__main__":
    unittest.main()

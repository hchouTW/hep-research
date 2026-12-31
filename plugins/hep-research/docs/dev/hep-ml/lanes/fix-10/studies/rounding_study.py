"""Flagged fractions of the domain check before and after FIX-10. SYNTHETIC events.
rounding_study.py PLUGIN_ROOT RECORD.json           runs the study with the code of this plugin
rounding_study.py compare BEFORE.json ... NOW.json  the records beside each other, in this order"""
import inspect
import json
import math
import sys
from pathlib import Path

import numpy as np


def related(rng, n, offset):
    first, second = offset + rng.normal(size=(2, n))
    return np.column_stack([first, second, first + second, first - second])


def forms(x):
    return {"double": x, "single": x.astype(np.float32).astype(float), "text of single": x.astype(np.float32).astype(str).astype(float)}


def runs(rng, n, step, lengths=None):
    """Start, stop and length in seconds since 1970, starting on a multiple of step; lengths of 3000 +- 300 whole seconds, or whole multiples of `lengths`."""
    start = np.round((1.7e9 + 3e7 * rng.random(n)) / step) * step
    length = np.round(rng.normal(3000, 300, n)) if lengths is None else lengths * rng.integers(1, 12, n).astype(float)
    return np.column_stack([start, start + length, length])


def main(root, record):
    sys.path.insert(0, str(Path(root, "skills/hep-ml/scripts")))
    from check_surrogate_domain import DomainModel

    def flagged(model, x, types=None):
        more = [types] if types and "stored" in inspect.signature(model.classify).parameters else []
        return np.array([status != "inside" for status in model.classify(x, *more)[0]])
    out = {"rounded doubles": {}, "both precisions": {}, "two close times": {}, "usual": {}, "broken": {}, "nearly exact": {}, "few values": {}, "continuous": {}}
    for offset in (0, 1, 10, 100, 1000, 10000):
        rates, power = {}, {}
        for seed in range(20):
            rng = np.random.default_rng([seed, offset])
            model, events = DomainModel.fit(related(rng, 2000, offset), seed=seed), related(rng, 2000, offset)
            for form, x in forms(events).items():
                rates.setdefault(form, []).append(flagged(model, x).mean())
            for size in 10.0 ** np.arange(-7, 0.1, 0.5):
                for form, x in forms(events[:300] + [0, 0, size, 0]).items():
                    power.setdefault(form, {}).setdefault(f"{size:.1e}", []).append(flagged(model, x).mean())
        out["usual"][offset] = {form: [float(np.mean(v)), float(np.max(v))] for form, v in rates.items()}
        out["broken"][offset] = {form: {size: float(np.mean(v)) for size, v in sizes.items()} for form, sizes in power.items()}
    for noise in (1e-6, 1e-5, 1e-4, 1e-3, 1e-2):  # a sum that holds within `noise` spreads only
        for offset in (0, 100, 10000):
            rates = {}
            for seed in range(10):
                rng = np.random.default_rng([seed, offset, 1])
                x = related(rng, 3000, offset)
                x[:, 2] += noise * rng.normal(size=3000)
                model = DomainModel.fit(x[:2000], seed=seed)
                for form, events in forms(x[2000:]).items():
                    rates.setdefault(form, []).append(flagged(model, events).mean())
            out["nearly exact"][f"noise {noise:g}, offset {offset}"] = {form: float(np.mean(v)) for form, v in rates.items()}
    kinds = {"jets, charge, flag": lambda rng, n: np.column_stack([rng.poisson(2, n), rng.choice([-1, 1], n), rng.random(n) < .1]).astype(float),
             "3 integers 0-2": lambda rng, n: rng.integers(0, 3, (n, 3)).astype(float), "2 flags": lambda rng, n: rng.integers(0, 2, (n, 2)).astype(float),
             "steps of 0.1 beside a normal feature": lambda rng, n: np.column_stack([rng.integers(0, 8, n) / 10, rng.normal(size=n)]),
             "steps of 0.1 in 2 features": lambda rng, n: rng.integers(0, 8, (n, 2)) / 10, "3 normal features": lambda rng, n: rng.normal(size=(n, 3))}
    for name, draw in kinds.items():
        cells = {"one call": [], "one by one": [], "one call, single": [], "differ": []}
        for seed in range(20):
            rng = np.random.default_rng([seed, 2])
            model, events = DomainModel.fit(draw(rng, 2000), seed=seed), draw(rng, 300)
            together, alone = flagged(model, events), np.array([flagged(model, row[None])[0] for row in events])
            for key, values in (("one call", together), ("one by one", alone), ("one call, single", flagged(model, forms(events)["single"])), ("differ", together != alone)):
                cells[key].append(float(values.mean()))
        out["few values"][name] = {key: [float(np.mean(v)), float(np.max(v))] for key, v in cells.items()}
    for name, draw in {"normal, 4 features": lambda rng, n: rng.normal(size=(n, 4)), "correlated, offset 1e5": lambda rng, n: 1e5 + rng.normal(size=(n, 4)) @ np.triu(np.ones((4, 4))),
                       "heavy tails": lambda rng, n: rng.standard_t(2, (n, 3)), "time in s since 1970": lambda rng, n: np.column_stack([1.7e9 + 1e7 * rng.random(n), rng.normal(size=n)])}.items():
        text = ""
        for seed in range(10):
            rng = np.random.default_rng([seed, 3])
            train, events = draw(rng, 2000), draw(rng, 3000)
            spread = train.std(axis=0)
            events[1000:2000] += spread * rng.normal(0, 2, (1000, train.shape[1]))
            events[2000:] += spread * rng.normal(0, 6, (1000, train.shape[1]))
            text += "".join(status[0] for status in DomainModel.fit(train, seed=seed).classify(events)[0])
        out["continuous"][name] = text
    for name, step, lengths in (("whole hours", 3600, None), ("10 minutes", 600, None), ("100 s", 100, None), ("minutes", 60, None), ("seconds", 1, None),
                                ("10 minutes, also the lengths", 600, 600)):
        cells = {}
        for seed in range(20):
            rng = np.random.default_rng([seed, step, 4])
            model, events = DomainModel.fit(runs(rng, 2000, step, lengths), seed=seed), runs(rng, 500, step, lengths)
            for late in (0, 30, 60, 100, 150, 200, 300):
                for kind, types in (("numbers", None), ("types", ["float64"] * 3)):
                    cells.setdefault(f"{late} s, {kind}", []).append(flagged(model, events + [0, 0, late], types).mean())
        out["rounded doubles"][name] = {key: float(np.mean(v)) for key, v in cells.items()}
    for offset in (100, 1000, 10000):
        cells = {}
        for seed in range(20):
            rng = np.random.default_rng([seed, offset, 5])
            model, events = DomainModel.fit(related(rng, 2000, offset)[:, :3], seed=seed), related(rng, 500, offset)[:, :3]
            events[:, :2] = events[:, :2].astype(np.float32)
            for size in (0, 1e-3, 1e-2):
                for kind, types in (("numbers", None), ("types", ["float32", "float32", "float64"])):
                    cells.setdefault(f"break {size:g}, {kind}", []).append(flagged(model, events + [0, 0, size], types).mean())
        out["both precisions"][offset] = {key: float(np.mean(v)) for key, v in cells.items()}
    for width in (3e-5, 1e-4, 1e-3):
        cells = {}
        for seed in range(20):
            rng = np.random.default_rng([seed, 6])
            time, x = 1.7e9 + rng.normal(size=2500), rng.normal(size=2500)
            table = np.column_stack([time, time + width * rng.normal(size=2500), x])
            model, events = DomainModel.fit(table[:2000], seed=seed), table[2000:]
            cells.setdefault("usual", []).append(flagged(model, events).mean())
            for far in (4, 5, 6):
                events[:, 2] = far
                cells.setdefault(f"third feature at {far}", []).append(flagged(model, events).mean())
        out["two close times"][f"{width:g} s"] = {key: float(np.mean(v)) for key, v in cells.items()}
    Path(record).write_text(json.dumps(out))


def compare(*records):
    old, now = records[0], records[-1]

    def beside(*keys, scale=100, digits=2):
        cells = []
        for record in records:
            for key in keys:
                record = record[key]
            cells.append(f"{scale * record:.{digits}f}")
        return " -> ".join(cells)
    print("usual events, mean flagged %")
    for offset, found in now["usual"].items():
        print(f"  offset {offset:>6}: " + "; ".join(f"{form} {beside('usual', offset, form, 0)}" for form in found))
    p1 = max(abs(v[form][0] - v["double"][0]) for v in now["usual"].values() for form in ("single", "text of single"))
    p2 = max(abs(v - old["broken"][o]["double"][s]) for o, f in now["broken"].items() for s, v in f["double"].items())
    print(f"P1 largest difference to double {100 * p1:.2f} points; P2 largest change in double {100 * p2:.2f} points")
    print("broken sum, found %, break in spreads")
    missed = []
    for offset, f in now["broken"].items():
        for size, v in f["single"].items():
            print(f"  offset {offset:>6} break {size}: " + "; ".join(f"{form} {beside('broken', offset, form, size, digits=1)}" for form in ("double", "single")))
            limit = 2 ** -23 * 4 * (float(offset) + 4) + 2e-6 * math.sqrt(3) * 2
            if float(size) > limit and min(v, f["text of single"][size]) < 1:
                missed.append((offset, size, v))
    print("P3 breaks beyond the bound that were missed:", missed)
    for title in ("nearly exact", "rounded doubles", "both precisions", "two close times"):
        print(f"{title}, flagged %")
        for name, cells in now[title].items():
            print(f"  {name}: " + "; ".join(f"{key} {beside(title, name, key, digits=1)}" for key in cells))
    print("few values, mean %")
    for name, cells in now["few values"].items():
        print(f"  {name}: " + "; ".join(f"{key} {beside('few values', name, key, 0)}" for key in cells))
    for name, text in now["continuous"].items():
        print(f"Q2 {name}: {sum(a != b for a, b in zip(text, old['continuous'][name], strict=True))} of {len(text)} verdicts changed, inside {text.count('i')}")


if __name__ == "__main__":
    if sys.argv[1] == "compare":
        compare(*(json.loads(Path(path).read_text()) for path in sys.argv[2:]))
    else:
        main(*sys.argv[1:])

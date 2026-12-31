"""Flagged fractions of the domain check before and after FIX-10. SYNTHETIC events. Usage: rounding_study.py PLUGIN_ROOT RECORD.json [compare OTHER.json]"""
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


def main(root, record, *more):
    sys.path.insert(0, str(Path(root, "skills/hep-ml/scripts")))
    from check_surrogate_domain import DomainModel

    def flagged(model, x):
        return np.array([status != "inside" for status in model.classify(x)[0]])
    out = {"usual": {}, "broken": {}, "nearly exact": {}, "few values": {}, "continuous": {}}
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
    Path(record).write_text(json.dumps(out))
    if more:
        compare(json.loads(Path(more[1]).read_text()), json.loads(json.dumps(out)))


def compare(old, now):
    print("usual events, mean (largest) flagged %; before -> after")
    for offset, forms_now in now["usual"].items():
        print(f"  offset {offset:>6}: " + "; ".join(f"{form} {100 * old['usual'][offset][form][0]:.2f} ({100 * old['usual'][offset][form][1]:.1f}) -> {100 * v[0]:.2f} ({100 * v[1]:.1f})"
                                                  for form, v in forms_now.items()))
    p1 = max(abs(v[form][0] - v["double"][0]) for v in now["usual"].values() for form in ("single", "text of single"))
    p2 = max(abs(v - old["broken"][o]["double"][s]) for o, f in now["broken"].items() for s, v in f["double"].items())
    print(f"P1 largest difference to double {100 * p1:.2f} points; P2 largest change in double {100 * p2:.2f} points")
    print("broken sum, found %, break in spreads; double before -> after, single before -> after")
    missed = []
    for offset, f in now["broken"].items():
        for size, v in f["single"].items():
            print(f"  offset {offset:>6} break {size}: " + "; ".join(f"{form} {100 * old['broken'][offset][form][size]:.1f} -> {100 * f[form][size]:.1f}" for form in ("double", "single")))
            limit = 2 ** -23 * 4 * (float(offset) + 4) + 2e-6 * math.sqrt(3) * 2
            if float(size) > limit and min(v, f["text of single"][size]) < 1:
                missed.append((offset, size, v))
    print("P3 breaks beyond the bound that were missed:", missed)
    print("nearly exact sum, flagged % of usual events; before -> after")
    for name, v in now["nearly exact"].items():
        print(f"  {name}: " + "; ".join(f"{form} {100 * old['nearly exact'][name][form]:.1f} -> {100 * v[form]:.1f}" for form in v))
    print("few values, mean (largest) %; before -> after")
    for name, v in now["few values"].items():
        print(f"  {name}: " + "; ".join(f"{key} {100 * old['few values'][name][key][0]:.2f} ({100 * old['few values'][name][key][1]:.0f}) -> {100 * w[0]:.2f} ({100 * w[1]:.0f})" for key, w in v.items()))
    for name, text in now["continuous"].items():
        print(f"Q2 {name}: {sum(a != b for a, b in zip(text, old['continuous'][name], strict=True))} of {len(text)} verdicts changed, inside {text.count('i')}")


if __name__ == "__main__":
    main(*sys.argv[1:])

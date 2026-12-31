"""Toy C, which was not used while the script was built, and the stated power of the faults of row L2 (card, item 14).
Usage: unseen_toy.py OUT.json [weak]; "weak" runs row U4 only."""
import json
import sys
from pathlib import Path

import numpy as np

import acceptance_study as study

SEED = 20270101
FEATURES = ["leakage", "angle", "charge", "time"]
FAULTS = {"factor": (2, 0.04), "shift": (3, 0.25), "decorrelate": (3, 0.8)}  # column, strength
WEAK_FAULTS = {"factor": (2, 0.025), "shift": (3, 0.14), "decorrelate": (3, 0.3)}


def toy_c(rng, rows):
    """Two bins of angle; an exponential leakage, a uniform angle, a charge with two peaks, a time with a long tail that follows the charge."""
    tilt = np.concatenate([rng.uniform(0, 30, rows), rng.uniform(30, 60, rows)])
    peak = rng.random(2 * rows) < 0.3
    charge = np.where(peak, rng.normal(6, 0.5, 2 * rows), rng.normal(3, 0.4, 2 * rows))
    time = 0.4 * (charge - 4) + 0.5 * rng.standard_t(4, 2 * rows)
    return study.sample(np.column_stack([rng.exponential(1 + tilt / 60), rng.uniform(-1, 1, 2 * rows), charge, time])), tilt


def pair(rng):
    made = [toy_c(rng, rows) for rows in (1500, 1100)]
    return [{**s, "conditions": {"energy": tilt}} for s, tilt in made]


def configuration(kind="shift"):
    column, strength = FAULTS[kind]
    return study.report.checked_config({"features": FEATURES, "conditions": [{"column": "energy", "edges": [0, 30, 60]}],
                                        "distortions": [{"kind": kind, "feature": FEATURES[column], "strength": strength, "scan": []}]})


def compare_powers(row, first_number):
    rows = []
    for number, (kind, (column, strength)) in enumerate(FAULTS.items(), first_number):
        stated = [study.reported_power(configuration(kind), *pair(rng), rng, where=0) for rng in (np.random.default_rng([SEED, number, 1000 + k]) for k in range(10))]
        found = 0
        for toy in range(400):
            rng = np.random.default_rng([SEED, number, toy])
            reference, generated = pair(rng)
            inside = generated["conditions"]["energy"] < 30
            if kind == "factor":
                generated["X"][inside, column] *= 1 + strength
            else:
                generated["X"][inside] = study.change(generated["X"][inside], (kind, column), strength, rng)
            found += any(c.startswith("energy 0 ") for c in study.verdict(configuration(kind), reference, generated)["cells"])
        rows.append({"case": f"{row}, {kind}", "result": f"stated {np.mean(stated):.3f}, found {found / 400:.3f}", "condition": "difference at most 0.10",
                     "met": bool(abs(np.mean(stated) - found / 400) <= 0.10)})
    return rows


def main():
    if len(sys.argv) > 2 and sys.argv[2] == "weak":
        FAULTS.update(WEAK_FAULTS)
        rows = compare_powers("U4", 11)
        Path(sys.argv[1]).write_text(json.dumps({"rows": rows, "not_met": [r["case"] for r in rows if not r["met"]]}, indent=1))
        return
    alarms = 0
    for toy in range(400):
        alarms += study.verdict(configuration(), *pair(np.random.default_rng([SEED, 0, toy])))["found"]
    rows = [{"case": "U1, null", "result": f"{alarms} of 400", "condition": "at most 33", "met": alarms <= 33}, *compare_powers("U2", 1)]
    for name, toy, fault, strength, size in (("only-correlation", "A", ("decorrelate", 3), 1.0, 1000), ("only-tail", "A", ("tail-loss", 0), 1.0, 6000),
                                             ("only-width", "A", ("width", 3), 0.3, 1000), ("only-zeros", "B", ("dropout", 1), 0.1, 1000)):
        stated = [study.reported_power(study.power_configuration(toy, fault, strength), *study.pair_of_samples(toy, rng, size), rng)
                  for rng in (np.random.default_rng([SEED, 9, k]) for k in range(10))]
        rows.append({"case": f"U3, {name}", "result": f"stated {np.mean(stated):.3f}", "condition": "at least 0.95", "met": bool(np.mean(stated) >= 0.95)})
    Path(sys.argv[1]).write_text(json.dumps({"rows": rows, "not_met": [r["case"] for r in rows if not r["met"]]}, indent=1))


if __name__ == "__main__":
    main()

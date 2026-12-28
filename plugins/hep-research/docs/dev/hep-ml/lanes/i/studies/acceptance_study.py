"""Acceptance study of lane I (card, "Acceptance Criteria"). Usage: acceptance_study.py CASE FIRST_TOY LAST_TOY OUT.json,
or acceptance_study.py share K N FOLDER for the toys K, K + N, ... of every case. Writes counts and values per toy; collect_results.py applies the conditions."""
import json
import math
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[6]
sys.path[:0] = [str(ROOT), str(ROOT / "skills/hep-ml/scripts"), str(Path(__file__).resolve().parent)]
import numpy as np  # noqa: E402
import generative_report as report  # noqa: E402
from toy_samples import EDGES, NAMES, TOYS, energies, sample  # noqa: E402

BASE = 20261229
CONDITIONS = [{"column": "energy", "edges": EDGES}]
CASES = {}


def case(name, row):
    def add(function):
        CASES[name] = (function, row)
        return function
    return add


def configuration(names, distortions=None, conditions=CONDITIONS, **options):
    return report.checked_config({"features": names, "conditions": conditions, **options,
                                  "distortions": distortions or [{"kind": "shift", "feature": names[0] if isinstance(names[0], str) else names[0]["name"], "strength": 0.2}]})


def features_of(toy):
    return NAMES["A"] if toy == "A" else [{"name": n, "threshold": 0.1} for n in NAMES["B"][:3]] + NAMES["B"][3:]


def pair_of_samples(toy, rng, rows=1000, rows_generated=None, same_energy=False):
    e_r = energies(rng, rows)
    e_g = e_r if same_energy else energies(rng, rows_generated or rows)
    return sample(TOYS[toy](rng, e_r), e_r), sample(TOYS[toy](rng, e_g), e_g)


def verdict(config, reference, generated):
    _, found = report.compare(config, reference, generated, with_power=False, descriptive=False)
    return {"found": found["verdict"] == "difference-found", "tests": sorted({f["test"] for f in found["findings"]}),
            "cells": sorted({f["cell"] for f in found["findings"]}), "not_comparable": sum(c["comparable"] is False for c in found["cells"]),
            "not_run": sum("not run" in r or "not tested" in r for r in found["reasons"]), "copies": found["shared_events"]["shared"]}


# ---- size of the whole report ----------------------------------------------------------------------------------------

@case("plain-A", 1)
def plain_a_toy(rng):
    return verdict(configuration(features_of("A")), *pair_of_samples("A", rng))


@case("plain-B", 2)
def plain_b_toy(rng):
    return verdict(configuration(features_of("B")), *pair_of_samples("B", rng))


@case("few-rows-B", 3)
def few_rows_b_toy(rng):
    return verdict(configuration(features_of("B")), *pair_of_samples("B", rng, 60))


@case("ten-to-one", 4)
def ten_to_one_toy(rng):
    return verdict(configuration(features_of("A")), *pair_of_samples("A", rng, 2000, 200))


@case("cauchy", 5)
def cauchy_toy(rng):
    e = [energies(rng, 500) for _ in range(2)]
    return verdict(configuration(["a", "b", "c"]), *(sample(rng.standard_cauchy((len(x), 3)) * x[:, None], x) for x in e))


@case("rare-and-discrete", 6)
def rare_and_discrete_toy(rng):
    e = [energies(rng, 1000) for _ in range(2)]
    return verdict(configuration(["flag", "count", "value"]),
                   *(sample(np.column_stack([rng.random(len(x)) < 0.003, rng.binomial(2, 0.3, len(x)), rng.normal(size=len(x))]), x) for x in e))


def grouped(rng, toy, groups, rows, offset=0.5):
    """groups particles per energy bin, each with rows showers at its energy and with its own offset."""
    e = np.repeat(energies(rng, groups), rows)
    shift = np.repeat(offset * rng.normal(size=(len(e) // rows, 4)), rows, axis=0)
    return sample(TOYS[toy](rng, e, shift), e, np.repeat(np.arange(len(e) // rows), rows))


def ungrouped(rng, toy, rows, offset=0.5):
    e = energies(rng, rows)
    return sample(TOYS[toy](rng, e, offset * rng.normal(size=(len(e), 4))), e)


GROUPS = {"group_column": "particle", "same_group_kind": False}


@case("groups-A", 7)
def groups_a_toy(rng):
    return verdict(configuration(features_of("A"), **GROUPS), grouped(rng, "A", 40, 25), grouped(rng, "A", 40, 25))


@case("groups-B", 8)
def groups_b_toy(rng):
    return verdict(configuration(features_of("B"), **GROUPS), grouped(rng, "B", 40, 25), grouped(rng, "B", 40, 25))


@case("groups-in-one", 9)
def groups_in_one_toy(rng):
    return verdict(configuration(features_of("A"), group_column={"generated": "particle"}), ungrouped(rng, "A", 1000), grouped(rng, "A", 40, 25))


@case("few-groups", 10)
def few_groups_toy(rng):
    return verdict(configuration(features_of("A"), **GROUPS), grouped(rng, "A", 12, 50), grouped(rng, "A", 12, 50))


@case("same-energies", 11)
def same_energies_toy(rng):
    return verdict(configuration(features_of("A")), *pair_of_samples("A", rng, same_energy=True))


@case("many-features", 12)
def many_features_toy(rng):
    e = [energies(rng, 200) for _ in range(2)]
    mix = np.random.default_rng(3).normal(size=(12, 12)) / 3 + np.eye(12)
    return verdict(configuration([f"x{k}" for k in range(12)]), *(sample(rng.normal(size=(len(x), 12)) @ mix, x) for x in e))


@case("other-spectrum", 13)
def other_spectrum_toy(rng):
    e = energies(rng, 1000), energies(rng, 1000, 1.0)
    return verdict(configuration(features_of("A")), *(sample(TOYS["A"](rng, x), x) for x in e))


@case("trees", 14)
def trees_toy(rng):
    return verdict(configuration(features_of("A"), classifier="bdt"), *pair_of_samples("A", rng))


# ---- p-values of one feature -----------------------------------------------------------------------------------------

@case("p-values", 15)
def p_values_toy(rng):
    """Each toy: 2,000 draws of labels at fixed margins for tables with 10 expected rows per bin in the smaller sample."""
    out = {}
    for bins, n_r, n_g in ((5, 50, 50), (20, 200, 200), (20, 2000, 200), (3, 30, 30)):
        contents = np.full(bins, (n_r + n_g) // bins)
        n = int(contents.sum())
        draws = rng.multivariate_hypergeometric(contents, n_g, size=2000)
        p = [report.homogeneity(np.repeat(np.arange(bins), contents - d), np.repeat(np.arange(bins), d), bins, None, None)["p"] for d in draws]
        out[f"{bins} bins, {n - n_g} and {n_g}"] = {str(level): int(np.sum(np.array(p) <= level)) for level in (1e-2, 1e-3)}
    for marked, n_r, n_g in ((8, 60, 60), (20, 1000, 1000), (12, 2000, 200)):
        draws = rng.hypergeometric(marked, n_r + n_g - marked, n_r, size=2000)
        p = np.array([report.fisher_p(int(a), marked, n_r, n_r + n_g) for a in draws])
        out[f"{marked} marked of {n_r} and {n_g}"] = {str(level): int(np.sum(p <= level)) for level in (1e-2, 1e-3)}
    return out


# ---- distances -------------------------------------------------------------------------------------------------------

def gaussians(d):
    fixed = np.random.default_rng(d)
    roots = [np.eye(d) + 0.3 * fixed.normal(size=(d, d)) for _ in range(2)]
    return 0.2 * fixed.normal(size=d), roots


def normal_kernel(mean_1, var_1, mean_2, var_2):
    """E (x y + 1)^4 for independent normal x and y."""
    def moments(m, v):
        return 1, m, m * m + v, m ** 3 + 3 * m * v, m ** 4 + 6 * m * m * v + 3 * v * v
    return sum(math.comb(4, k) * a * b for k, (a, b) in enumerate(zip(moments(mean_1, var_1), moments(mean_2, var_2))))


@case("closed-forms", 16)
def closed_forms_toy(rng):
    out = {}
    for d in (2, 5):
        mean, (root_r, root_g) = gaussians(d)
        c_r, c_g = root_r @ root_r.T, root_g @ root_g.T
        values, vectors = np.linalg.eig(c_r @ c_g)
        exact = float(mean @ mean + np.trace(c_r) + np.trace(c_g) - 2 * np.sqrt(values.real).sum())
        found = report.distances(rng.normal(size=(2000, d)) @ root_r.T, rng.normal(size=(2000, d)) @ root_g.T + mean, None, None, "none", rng)["frechet"]
        out[f"frechet {d}"] = (found["estimate"] - exact) / found["error"]
    exact = normal_kernel(0, 1, 0, 1) + normal_kernel(0.3, 1.2, 0.3, 1.2) - 2 * normal_kernel(0, 1, 0.3, 1.2)
    found = report.distances(rng.normal(size=(2000, 1)), 0.3 + math.sqrt(1.2) * rng.normal(size=(2000, 1)), None, None, "none", rng)["kernel"]
    out["kernel"] = (found["estimate"] - exact) / found["error"]
    return out


@case("floors", 17)
def floors_toy(rng):
    out = {}
    _, (root, _) = gaussians(4)
    for name, n_r, n_g in (("equal", 2000, 2000), ("five to one", 5000, 1000)):
        found = report.distances(rng.normal(size=(n_r, 4)) @ root.T, rng.normal(size=(n_g, 4)) @ root.T, None, None, "reference-sd", rng)["frechet"]
        floor = found["floor_of_plain"]
        out[name] = {"plain": found["plain"], "mean": floor["mean"], "above": found["plain"] > floor["quantile_95"]}
    return out


# ---- faults ----------------------------------------------------------------------------------------------------------

def change(X, kind, strength, rng):
    """The faults of the study, written without the code of the script; the strength refers to the law of the toy in the cell."""
    X = X.copy()
    kind, j = kind
    x = X[:, j]
    if kind == "shift":
        whole = (x == np.round(x)).all()
        x += strength * x.std()
        if whole:  # counts stay counts
            x[:] = np.floor(x + rng.random(len(x)))
    elif kind == "width":
        x[:] = x.mean() + (x - x.mean()) * (1 + strength)
    elif kind == "decorrelate":
        chosen = rng.choice(len(x), round(strength * len(x)), replace=False)
        x[chosen] = x[np.roll(chosen, 1)]
    elif kind == "dropout":
        x[rng.random(len(x)) < strength] = 0
    elif kind == "tail-loss":
        limit = np.quantile(x, 0.99)
        for i in np.flatnonzero((x > limit) & (rng.random(len(x)) < strength)):
            X[i] = X[rng.choice(np.flatnonzero(x <= limit))]
    return X


def faulty(toy, fault, strength, rng, rows=1000, where=2):
    reference, generated = pair_of_samples(toy, rng, rows)
    inside = (generated["conditions"]["energy"] >= EDGES[where]) & (generated["conditions"]["energy"] < EDGES[where + 1])
    generated["X"][inside] = change(generated["X"][inside], fault, strength, rng)
    return reference, generated


@case("local-fault", 18)
def local_fault_toy(rng):
    return verdict(configuration(features_of("A")), *faulty("A", ("shift", 0), 0.3, rng))


for number, (name, toy, fault, strength, rows) in enumerate((
        ("only-correlation", "A", ("decorrelate", 3), 1.0, 1000), ("only-tail", "A", ("tail-loss", 0), 1.0, 6000),
        ("only-width", "A", ("width", 3), 0.3, 1000), ("only-zeros", "B", ("dropout", 1), 0.1, 1000))):
    CASES[name] = ((lambda rng, a=(toy, fault, strength), rows=rows: verdict(configuration(features_of(a[0])), *faulty(*a, rng, rows))), 19 + number)

POWER_CASES = {"shift-A": ("A", ("shift", 3), 0.24, 1000), "width-A": ("A", ("width", 3), 0.2, 1000), "decorrelate-A": ("A", ("decorrelate", 3), 0.7, 1000),
               "dropout-B": ("B", ("dropout", 1), 0.025, 1000), "tail-loss-A": ("A", ("tail-loss", 0), 1.0, 2500), "shift-B": ("B", ("shift", 3), 0.06, 1000)}


def power_configuration(toy, fault, strength, **options):
    names = [f if isinstance(f, str) else f["name"] for f in features_of(toy)]
    return configuration(features_of(toy), [{"kind": fault[0], "feature": names[fault[1]], "strength": strength, "scan": []}], **options)


def reported_power(config, reference, generated, rng, where=2):
    cells, _ = report.make_cells(config, reference, generated)
    _, rows_r, rows_g = cells[where]
    rows_r, rows_g, _ = report.matched_rows(np.flatnonzero(rows_r), np.flatnonzero(rows_g), *(s["conditions"]["energy"][m][:, None] for s, m in
                                            ((reference, rows_r), (generated, rows_g))), *(None if s["groups"] is None else s["groups"][m]
                                            for s, m in ((reference, rows_r), (generated, rows_g))), rng)
    groups = [None if s["groups"] is None else s["groups"][m] for s, m in ((reference, rows_r), (generated, rows_g))]
    settings = report.Settings(config, len(cells))
    seed = int(reference["X"][0, 0] * 1e6) % 100_000
    return report.cell_power(settings, reference["X"][rows_r], generated["X"][rows_g], *groups, config["distortions"][0], [seed])["power"]


def in_cell(found, where=2):
    return any(c.startswith(f"energy {EDGES[where]:g} ") for c in found["cells"])


def add_power_case(name, toy, fault, strength, rows, number):
    def reported(rng):
        return {"power": reported_power(power_configuration(toy, fault, strength), *pair_of_samples(toy, rng, rows), rng)}

    def detected(rng):
        return {"found": in_cell(verdict(configuration(features_of(toy)), *faulty(toy, fault, strength, rng, rows)))}
    CASES["reported-" + name], CASES["detected-" + name] = (reported, 30 + 2 * number), (detected, 31 + 2 * number)


for number, (name, arguments) in enumerate(POWER_CASES.items()):
    add_power_case(name, *arguments, number)


@case("reported-groups", 50)
def reported_groups_toy(rng):
    config = power_configuration("A", ("shift", 3), 0.5, **GROUPS)
    return {"power": reported_power(config, grouped(rng, "A", 40, 25), grouped(rng, "A", 40, 25), rng)}


@case("detected-groups", 51)
def detected_groups_toy(rng):
    reference, generated = grouped(rng, "A", 40, 25), grouped(rng, "A", 40, 25)
    inside = (generated["conditions"]["energy"] >= EDGES[2]) & (generated["conditions"]["energy"] < EDGES[3])
    generated["X"][inside] = change(generated["X"][inside], ("shift", 3), 0.5, rng)
    return {"found": in_cell(verdict(configuration(features_of("A"), **GROUPS), reference, generated))}


@case("reported-trees", 52)
def reported_trees_toy(rng):
    config = power_configuration("A", ("decorrelate", 3), 0.6, classifier="bdt", power_repeats=40)
    return {"power": reported_power(config, *pair_of_samples("A", rng, 2000), rng)}


@case("detected-trees", 53)
def detected_trees_toy(rng):
    return {"found": in_cell(verdict(configuration(features_of("A"), classifier="bdt"), *faulty("A", ("decorrelate", 3), 0.6, rng, 2000)))}


@case("hundred-events", 54)
def hundred_events_toy(rng):
    e = [np.sort(1 + 31 * rng.random(100)) for _ in range(2)]
    config = configuration(NAMES["A"], [{"kind": "shift", "feature": "second_depth", "strength": 0.2}], [{"column": "energy", "edges": [1, 32]}], power_repeats=50)
    return {"verdict": report.compare(config, *(sample(TOYS["A"](rng, x), x) for x in e))[1]["verdict"]}


@case("copied-rows", 55)
def copied_rows_toy(rng):
    reference, generated = pair_of_samples("A", rng)
    generated["X"][:250] = reference["X"][:250]
    return {"copies": report.shared_rows(reference["X"], generated["X"])["shared"]}


@case("discrete-rows", 56)
def discrete_rows_toy(rng):
    chance = rng.uniform(0.02, 0.5, 6)
    X = [rng.poisson(rate * np.ones((int(n), 6)) * 3) for rate, n in ((chance, 3000), (chance * rng.choice([1, 0.7]), rng.choice([500, 3000])))]
    return {"copies": report.shared_rows(*(x.astype(float) for x in X))["shared"]}


COUNTS = {"plain-A": 200, "plain-B": 200, "other-spectrum": 200, "trees": 100, "p-values": 10, "closed-forms": 300, "floors": 300, "local-fault": 100,
          "only-correlation": 100, "only-tail": 100, "only-width": 100, "only-zeros": 100, "hundred-events": 51, "copied-rows": 50, "discrete-rows": 200}


def toys_of(name):
    """400 toys for the other cases, 10 reports for a stated power."""
    return COUNTS.get(name, 10 if name.startswith("reported-") else 400)


def run_case(name, toys, path):
    function, row = CASES[name]
    start = time.process_time()
    results = [function(np.random.default_rng(BASE + 10_000 * row + toy)) for toy in toys]
    path.write_text(json.dumps({"case": name, "toy_numbers": list(toys), "seconds": round(time.process_time() - start, 1), "toys": results}, default=lambda x: x.item()))


def main():
    if sys.argv[1] == "share":
        part, parts, folder = int(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4])
        for name in CASES:
            toys = range(part, toys_of(name), parts)
            if len(toys):
                run_case(name, toys, folder / f"{name}.{part}.json")
    else:
        run_case(sys.argv[1], range(int(sys.argv[2]), int(sys.argv[3])), Path(sys.argv[4]))


if __name__ == "__main__":
    main()

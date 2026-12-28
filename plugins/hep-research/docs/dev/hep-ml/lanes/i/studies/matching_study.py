"""Rows V1 to V10 of the card (item 19): samples with different spectra of the conditions, groups, and the floors.
Usage: matching_study.py ROW OUT.json, ROW one of V1 ... V10, or W1 ... W7: the confirmation with five times the toys and a new seed (item 21). Toys D and E were not used while the script was changed."""
import json
import sys
import time
from pathlib import Path

import numpy as np

import acceptance_study as study

report = study.report
SEED = 20270202
LIMITS = {200: 19, 100: 11, 1000: 70, 500: 39}
CONFIRMATION_SEED = 20270303
NAMES_D = ["deposit", "slant", "shape", "count"]
CONDITIONS_D = [{"column": "energy", "edges": [2, 10, 50]}, {"column": "angle", "edges": [0, 1]}, {"column": "depth", "edges": [0, 1]}]


def energy(rng, rows, index, low, high):
    """Spectrum energy^-index."""
    u, a = rng.random(rows), 1 - index
    return low * (high / low) ** u if abs(a) < 1e-9 else (low ** a + u * (high ** a - low ** a)) ** (1 / a)


def toy_d(rng, rows, tilt, axes, step=False):
    """A deposit that follows energy times a function of the angle with 3% noise, a feature with a kink in the angle, a shape, a count."""
    e, angle, depth = energy(rng, rows, 1 + tilt, 2, 50), rng.random(rows) ** (1 / (1 + tilt)), rng.random(rows) ** (1 / (1 + tilt)) if axes == 3 else rng.random(rows)
    if step:  # 1.5 times more rows above an energy of 5
        e = energy(rng, 3 * rows, 1, 2, 50)
        e = e[(e > 5) | (rng.random(len(e)) < 1 / 1.5)][:rows]
    X = np.column_stack([e * (1 - 0.4 * angle ** 2) * (1 + 0.03 * rng.normal(size=rows)), np.abs(angle - 0.4) + 0.05 * rng.normal(size=rows) + (0.2 * depth if axes == 3 else 0),
                         rng.gamma(3, 1, rows) * (1 + 0.3 * angle), rng.poisson(1 + np.log(e) + 2 * depth * (axes == 3))])
    return {**study.sample(X), "conditions": {"energy": e, "angle": angle, "depth": depth}}


def configuration_d(axes, **options):
    return report.checked_config({"features": NAMES_D, "conditions": CONDITIONS_D[:axes], **options, "distortions": [{"kind": "shift", "feature": "shape", "strength": 0.5}]})


def toy_e(rng, rows, index, groups=None):
    """One condition over two decades. groups: rows per group; "own" energies per row, or the energies given as an array."""
    e = energy(rng, rows, index, 1, 100)
    return features_e(rng, e, None if groups is None else np.repeat(np.arange(rows // groups), groups))


def features_e(rng, e, labels=None):
    offset = 0 if labels is None else 0.4 * rng.normal(size=labels.max() + 1)[labels]
    X = np.column_stack([e + 0.1 * np.sqrt(e) * rng.normal(size=len(e)), np.log(e) + rng.laplace(size=len(e)) * 0.3 + offset, rng.exponential(1 + 1 / e)])
    return study.sample(X, e, labels)


def configuration_e(edges=(1, 100), **options):
    return report.checked_config({"features": ["measured", "logarithm", "rest"], "conditions": [{"column": "energy", "edges": list(edges)}], **options,
                                  "distortions": [{"kind": "shift", "feature": "rest", "strength": 0.5}]})


def judge(config, reference, generated):
    found = report.compare(config, reference, generated, with_power=False, descriptive=False)[1]
    return {"verdict": found["verdict"], "refused": any(c["comparable"] is False and c["cell"] != report.ALL_BINS for c in found["cells"]),
            "reason": any("not compared" in r for r in found["reasons"]), "features": sorted({f["feature"] or "split test" for f in found["findings"]})}


def null_row(name, number, toys, make, confirm=False):
    toys = 5 * toys if confirm else toys
    results = [judge(*make(np.random.default_rng([CONFIRMATION_SEED if confirm else SEED, number, toy]))) for toy in range(toys)]
    alarms, refused = sum(r["verdict"] == "difference-found" for r in results), sum(r["refused"] for r in results)
    return {"case": name, "alarms": alarms, "toys": toys, "not_compared": refused, "limit": LIMITS[toys], "met": alarms <= LIMITS[toys]}


def grouped_d(rng, tilt):
    """500 groups of 6 rows; the two conditions belong to the group, and the shape has an offset per group."""
    labels = np.repeat(np.arange(500), 6)
    one = toy_d(rng, 500, tilt, 2)["conditions"]
    e, angle = one["energy"][labels], one["angle"][labels]
    offset = 0.3 * rng.normal(size=500)[labels]
    X = np.column_stack([e * (1 - 0.4 * angle ** 2) * (1 + 0.03 * rng.normal(size=3000)), np.abs(angle - 0.4) + 0.05 * rng.normal(size=3000),
                         rng.gamma(3, 1, 3000) * (1 + 0.3 * angle) * np.exp(offset), rng.poisson(1 + np.log(e))])
    return {**study.sample(X, None, labels), "conditions": {"energy": e, "angle": angle, "depth": angle}}


def rows_of(row, confirm=False):
    group_options = {"group_column": "particle", "same_group_kind": False}
    if row in ("V1", "V2"):
        axes = 2 if row == "V1" else 3
        return [null_row(f"{row}, {axes} conditions, {rows} rows", 10 * axes + k, 100 if rows == 16000 else 200,
                         lambda rng, rows=rows: (configuration_d(axes), toy_d(rng, rows, 0, axes), toy_d(rng, rows, 0.3, axes)), confirm)
                for k, rows in enumerate((1000, 2000, 4000, 16000))]
    if row == "V3":
        out = [null_row(f"V3, equal spectra, {axes} conditions", 40 + axes, 200, lambda rng, axes=axes: (configuration_d(axes), toy_d(rng, 2000, 0, axes), toy_d(rng, 2000, 0, axes)), confirm)
               for axes in (2, 3)]
        return [{**r, "met": r["met"] and r["not_compared"] <= (150 if confirm else 30)} for r in out]
    if row == "V4":
        return [null_row("V4, step in the spectrum", 50, 200, lambda rng: (configuration_d(2), toy_d(rng, 4000, 0, 2), toy_d(rng, 4000, 0, 2, step=True)), confirm)]
    if row == "V5":
        return [null_row(f"V5, one wide bin, {rows} rows", 60 + k, toys, lambda rng, rows=rows: (configuration_e(), toy_e(rng, rows, 1), toy_e(rng, rows, 1.5)), confirm)
                for k, (rows, toys) in enumerate(((60, 200), (1000, 200), (16000, 100)))]
    if row == "V6" and confirm:
        return [null_row("two conditions of a group, both tilted", 78, 200, lambda rng: (configuration_d(2, **group_options), grouped_d(rng, 0), grouped_d(rng, 0.3)), confirm)]
    if row in ("V6", "V8"):
        out = []
        for k, index in enumerate((1.1, 1.4) if row == "V6" else (0,)):
            results = []
            for toy in range(100):
                rng = np.random.default_rng([SEED, 70 + k if row == "V6" else 80, toy])
                if row == "V6":
                    results.append(judge(configuration_e((1, 10, 100), **group_options), toy_e(rng, 3000, 1, 20), toy_e(rng, 3000, index, 20)))
                else:
                    labels = np.repeat(np.arange(40), 50)
                    pair = study.sample(np.column_stack([rng.random(2000) < 0.05, rng.normal(size=2000)])), study.sample(
                        np.column_stack([(rng.random(40) < 0.05)[labels], rng.normal(size=2000)]), None, labels)
                    config = report.checked_config({"features": ["flag", "value"], "conditions": [], "group_column": {"generated": "particle"},
                                                    "distortions": [{"kind": "shift", "feature": "value", "strength": 0.5}]})
                    results.append(judge(config, *pair))
            good = sum(r["verdict"] == "inconclusive" and r["reason"] for r in results)
            out.append({"case": f"V6, energies vary in groups, E^-{index}" if row == "V6" else "V8, groups in one sample", "inconclusive_with_reason": good, "toys": 100, "met": good == 100})
        return out
    if row == "V7":
        def same_lists(rng):
            e, labels = energy(rng, 3000, 1, 1, 100), np.repeat(np.arange(150), 20)
            return configuration_e((1, 10, 100), **group_options), features_e(rng, e, labels), features_e(rng, e, labels)
        return [null_row("V7, the same lists of energies", 75, 200, same_lists, confirm)]
    if row == "V9":
        found = 0
        for toy in range(100):
            rng = np.random.default_rng([SEED, 90, toy])
            reference, generated = toy_d(rng, 4000, 0, 3), toy_d(rng, 4000, 0.3, 3)
            generated["X"][:, 2] += 0.5 * generated["X"][:, 2].std()
            found += "shape" in judge(configuration_d(3), reference, generated)["features"]
        return [{"case": "V9, shift of 0.5 sd", "found": found, "toys": 100, "met": found >= 90}]
    mix, out = np.array([[1, 0.4, 0], [0, 1, 0.3], [0, 0, 1]]), []
    laws = {"Gaussian": lambda rng, n: rng.normal(size=(n, 3)), "log-normal": lambda rng, n: np.exp(0.5 * rng.normal(size=(n, 3))), "gamma": lambda rng, n: rng.gamma(2, 1, size=(n, 3))}
    for a, (name, law) in enumerate(laws.items()):
        for b, (n_r, n_g) in enumerate(((800, 800), (300, 1500), (1500, 300))):
            above = np.zeros(2)
            for toy in range(300):
                rng = np.random.default_rng([SEED, 100 + 3 * a + b, toy])
                f = report.distances(law(rng, n_r) @ mix, law(rng, n_g) @ mix, None, None, "reference-sd", rng)
                above += f["frechet"]["plain"] > f["frechet"]["floor_of_plain"]["quantile_95"], f["kernel"]["estimate"] > f["kernel"]["floor"]["quantile_95"]
            rates = above / 300
            out.append({"case": f"V10, {name}, {n_r} and {n_g} rows", "frechet": round(rates[0], 4), "kernel": round(rates[1], 4), "met": bool(((rates >= 0.02) & (rates <= 0.09)).all())})
    return out


def main():
    start = time.process_time()
    row = sys.argv[1]
    rows = [{**r, "case": r["case"].replace("V", "W", 1)} for r in rows_of("V" + row[1:], True)] if row[0] == "W" else rows_of(row)
    Path(sys.argv[2]).write_text(json.dumps({"row": sys.argv[1], "rows": rows, "seconds": round(time.process_time() - start)}, indent=1))
    print(json.dumps(rows), round(time.process_time() - start), "s")


if __name__ == "__main__":
    main()

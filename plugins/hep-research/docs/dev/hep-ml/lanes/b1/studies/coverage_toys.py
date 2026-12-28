"""Do the uncertainties of the working points cover? SYNTHETIC toys through the product function working_points.

Usage: coverage_toys.py PLUGIN_ROOT OUT_DIR TASK TASKS [TOYS]     one part of the settings: OUT_DIR/coverage-<TASK>.json
       coverage_toys.py --judge OUT_DIR                           adds the parts, applies the limits of the card

The score is the feature: background N(0, 1), signal N(separation, 1), so every efficiency has a closed form. Negative weights are a
random fraction of the events; spread weights are log-normal. Three rows of one event share its weight and half the variance of
the score. The number of events follows from the wanted expected effective entries of the smallest part at the true cut.
"""
import itertools
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np

UNIT = NormalDist()
NEGATIVE, SEPARATIONS, TARGETS = (0.0, 0.05, 0.2, 0.35, 0.45), (0.5, 1.0, 2.5), (0.3, 0.7, 0.95)
KINDS = {"equal weights": {}, "spread weights": {"spread": 0.5}, "three rows per event": {"rows": 3}, "scores in steps": {"step": 0.1},
         "wide weights": {"spread": 1.0}}
ENTRIES = (3, 6, 10, 15, 25, 200)  # expected effective entries of the smallest part
MOST_EVENTS, BASE_SEED = 20000, 20270101
JUDGED = 20


def settings():
    return [dict(negative=f, separation=d, target=e, kind=k, entries=n)
            for k, f, d, e, n in itertools.product(KINDS, NEGATIVE, SEPARATIONS, TARGETS, ENTRIES)]


def truth(setting):
    """The cut and the background efficiency of the population."""
    step, d, target = KINDS[setting["kind"]].get("step", 0.0), setting["separation"], setting["target"]
    cut = d - UNIT.inv_cdf(target)
    if step:  # a score is rounded to the next step: value k covers [k - 1/2, k + 1/2) steps
        cut = (math.floor(cut / step + 0.5) - 0.5) * step
    return cut, 1 - UNIT.cdf(cut), 1 - UNIT.cdf(cut - d)


def events_needed(setting):
    """Events per class. The effective entries of n independent events with weights w are n (E w)^2 / E w^2."""
    kind = KINDS[setting["kind"]]
    per_event = (1 - 2 * setting["negative"]) ** 2 * math.exp(-kind.get("spread", 0.0) ** 2)
    _, background, signal = truth(setting)
    smallest = min(background, 1 - background, signal, 1 - signal)
    return math.ceil(setting["entries"] / per_event / smallest)


def draw(rng, setting, n):
    kind = KINDS[setting["kind"]]
    each = kind.get("rows", 1)
    events = n
    label = np.repeat([1, 0], events)
    weight = np.where(rng.random(2 * events) < setting["negative"], -1.0, 1.0) * np.exp(kind.get("spread", 0.0) * rng.normal(size=2 * events))
    unit = None
    if each == 1:
        score = rng.normal(size=2 * events)
    else:
        common = rng.normal(size=2 * events)
        label, weight, unit = (np.repeat(v, each) for v in (label, weight, np.arange(2 * events)))
        score = (common[unit] + rng.normal(size=len(unit))) * math.sqrt(0.5)
    score = score + label * setting["separation"]
    if step := kind.get("step"):
        score = np.floor(score / step + 0.5) * step
    return score, label, weight, unit


def study(module, setting, toys, seed):
    n = events_needed(setting)
    if n > MOST_EVENTS:
        return {**setting, "events": n, "skipped": "too many events"}
    rng = np.random.default_rng(seed)
    cut, background, _ = truth(setting)
    found = []
    for _ in range(toys):
        score, y, w, unit = draw(rng, setting, n)
        if w[y == 1].sum() <= 0 or w[y == 0].sum() <= 0:
            continue
        p = module.working_points(np, score, y, w, [setting["target"]], unit)[0]
        given = module._class_at_cut(np, score[y == 0], w[y == 0], None if unit is None else unit[y == 0] - unit[y == 0].min(), cut)
        given_sigma = math.sqrt(float(np.sum(module._event_sums(
            np, None if unit is None else unit[y == 0] - unit[y == 0].min(), given["influence"]) ** 2)))
        step = KINDS[setting["kind"]].get("step", 0.0)
        reached = 1 - UNIT.cdf(p["score_cut"] - step / 2 - setting["separation"])  # efficiency of this cut in the population
        found.append((p["background_efficiency"] - background, p["background_efficiency_uncertainty_fixed_cut"],
                      p["background_efficiency_uncertainty_chosen_cut"], p["signal_efficiency"] - reached,
                      p["signal_efficiency_uncertainty_fixed_cut"], given["efficiency"] - background, given_sigma))
    table = np.array(found, dtype=float)

    def compare(difference, sigma):
        has = np.isfinite(table[:, sigma])
        if has.sum() < 50:
            return {"quoted": int(has.sum())}
        off, size = table[has, difference], table[has, sigma]
        return {"quoted": int(has.sum()), "size_over_spread": float(size.mean() / off.std()), "coverage": float((np.abs(off) < size).mean()),
                "coverage_of_the_true_spread": float((np.abs(off) < off.std()).mean()),
                "bias_in_spreads": float(off.mean() / off.std()), "misses_of_all_toys": float((np.abs(off) >= size).sum() / toys)}
    return {**setting, "events": n, "toys": toys, "seed": seed, "chosen_cut": compare(0, 2), "chosen_cut_with_fixed_formula": compare(0, 1),
            "signal": compare(3, 4), "given_cut": compare(5, 6)}


def judge(folder):
    parts = [r for f in sorted(folder.glob("coverage-*.json")) for r in json.loads(f.read_text())]
    done = [r for r in parts if "skipped" not in r]
    failed, wide, low, not_quoted = [], [], [], []
    for r in done:
        for name in ("chosen_cut", "signal", "given_cut"):
            c = r[name]
            if r["entries"] >= JUDGED and c["quoted"] < 0.25 * r["toys"]:  # tied scores: no uncertainty is given
                (not_quoted if r["kind"] == "scores in steps" and name == "chosen_cut" else failed).append(
                    {**{k: r[k] for k in ("kind", "negative", "separation", "target", "entries")}, name: c})
            elif r["entries"] >= JUDGED:
                if "coverage" not in c or abs(c["coverage"] - 0.683) > 0.04 or abs(c["size_over_spread"] - 1) > 0.10:
                    (wide if r["kind"] == "wide weights" else failed).append({**{k: r[k] for k in ("kind", "negative", "separation", "target", "entries")}, name: c})
            elif c.get("misses_of_all_toys", 0) > 0.36 and name != "given_cut":
                failed.append({**{k: r[k] for k in ("kind", "negative", "separation", "target", "entries")}, name: c})
    for n in ENTRIES:
        some = [r for r in done if r["entries"] == n and r["kind"] != "wide weights"]
        with_value = [r["chosen_cut"] for r in some if "coverage" in r["chosen_cut"]]
        low.append({"entries": n, "settings": len(some), "share_with_uncertainty": [float(f([r["chosen_cut"]["quoted"] / r["toys"] for r in some])) for f in (min, np.median, max)],
                    **{k: [float(f([c[k] for c in with_value])) for f in (min, np.median, max)] for k in ("coverage", "size_over_spread", "bias_in_spreads")},
                    "fixed_formula_size_over_spread": [float(f([r["chosen_cut_with_fixed_formula"].get("size_over_spread", np.nan) for r in some])) for f in (np.nanmin, np.nanmedian, np.nanmax)]})
    # where the true standard deviation itself holds the truth in another share than 0.683 +- 0.04, no correct one can meet the limit
    shape = [r for r in failed for c in r.values() if isinstance(c, dict) and abs(c.get("size_over_spread", 9) - 1) <= 0.10
             and abs(c.get("coverage_of_the_true_spread", 0.683) - 0.683) > 0.04]
    out = {"ok": not failed and len(parts) == len(settings()), "settings": len(parts), "skipped": len(parts) - len(done),
           "failed": failed, "failed_because_of_the_shape": len(shape), "wide_weights_outside": wide, "tied_without_uncertainty": not_quoted, "by_entries": low}
    (folder / "judged.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return 0 if out["ok"] else 1


def main():
    if sys.argv[1] == "--judge":
        return judge(Path(sys.argv[2]))
    root, folder, task, tasks = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    toys = int(sys.argv[5]) if len(sys.argv) > 5 else 4000
    sys.path.insert(0, str(root / "skills/hep-ml/assets"))
    import bdt_evaluation
    rows = [study(bdt_evaluation, s, toys, BASE_SEED + i) for i, s in enumerate(settings()) if (i + i // len(ENTRIES)) % tasks == task]
    (folder / f"coverage-{task}.json").write_text(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

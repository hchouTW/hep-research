#!/usr/bin/env python3
"""The whole chain against its true distances (card, C3), and the replicas against the scatter over toys (C4).

chain_study.py run --root PLUGIN --task I --tasks N --toys T --out FILE [--threads K]    toys I, I+N, ... of every case
chain_study.py add FILE [FILE ...]                                                       rates for a range of tolerances

A toy draws a control sample, fits on one half, judges on the other as the tool does (matching of the conditions included),
and measures the true distances of this correction with 200,000 fresh simulated rows at the conditions of the data
against 2,000,000 rows of data. The verdict for any tolerance follows from the bounds of the entries.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

BASE_SEED = 2000
CASES = [dict(rows=rows, kind=kind) for rows in (2000, 10_000, 40_000) for kind in ("equal", "conditions", "signed")]
REPLICAS = {("equal", 10_000): 10, ("equal", 40_000): 10}
TOLERANCES = (0.01, 0.015, 0.02, 0.03, 0.04, 0.05, 0.07, 0.1)
FRESH, REFERENCE = 200_000, 2_000_000


def draw(rows, rng, as_target, mean_energy=1.0, signed=False):
    energy, angle = rng.exponential(mean_energy, rows), rng.uniform(-1, 1, rows)
    rho, shift, width = (0.7, 0.2, 1.15) if as_target else (0.3, 0.0, 1.0)
    first = rng.normal(size=rows)
    second = rho * first + math.sqrt(1 - rho ** 2) * rng.normal(size=rows)
    w = np.ones(rows)
    if signed:      # the sign does not depend on the features: the signed density is that of the plain sample
        w[rng.random(rows) < 0.2] = -1.0
    return {"path": "toy", "C": np.column_stack([energy, angle]), "w": w, "g": np.arange(rows), "labels": None, "grouped": False,
            "Y": np.column_stack([0.3 * energy + shift + width * first, 0.2 * angle ** 2 + shift + width * second])}


def run(args):
    sys.path.insert(0, str(Path(args.root) / "skills" / "hep-ml" / "scripts"))
    import correct_inputs as tool
    tool.split_test_record = lambda *_: {"status": "not-run", "reason": "study"}
    found = []
    fixed = draw(20_000, np.random.default_rng([BASE_SEED, 99]), False)
    for number, case in enumerate(CASES):
        config = tool.check_config({"features": ["a", "b"], "conditioning": ["energy", "angle"], "tolerances": {"ks": 0.03, "correlation": 0.03},
                                    "validation": {"events": "a", "target": "b", "description": "c"}, "negative_weights": "average",
                                    "replicas": 0})[0]
        mean, signed = (1.3 if case["kind"] == "conditions" else 1.0), case["kind"] == "signed"
        for toy in range(args.task, args.toys, args.tasks):
            rng = np.random.default_rng([BASE_SEED, number, toy])
            config["seed"] = toy
            events, target = draw(case["rows"], rng, False, 1.0, signed), draw(case["rows"], rng, True, mean)
            parts = [tool.halves(s, rng) for s in (events, target)]
            train = tuple(tool.take(s, p) for s, p in zip((events, target), parts))
            trees = tool.Trees(config, args.threads)
            try:
                chain = tool.Chain.fit(trees, config, *train)
            except tool.TooFewRows:
                found.append({**case, "toy": toy, "refused": True})
                continue
            domain = tool.Domain.fit(config["features"], *train, rng)
            result = tool.judge(trees, chain, [], domain, *(tool.take(s, ~p) for s, p in zip((events, target), parts)), train, 0.0, 0)
            fresh, reference = draw(FRESH, rng, False, mean), draw(REFERENCE, rng, True, mean)
            moved = {**fresh, "Y": chain.correct(fresh["C"], fresh["Y"], np.zeros_like(fresh["Y"]))}
            names = {"energy": ("C", 0), "angle": ("C", 1), "a": ("Y", 0), "b": ("Y", 1)}
            entries = []
            for e in result["entries"]:
                if e["statistic"] == "ks":
                    group, k = names[e["columns"][0]]
                    true = tool.largest_distance(moved[group][:, k], moved["w"], reference[group][:, k], reference["w"])
                else:
                    rho = []
                    for s in (moved, reference):
                        z = [tool.rank_scores(reference[g][::20, k], s[g][:, k]) for g, k in (names[c] for c in e["columns"])]
                        rho.append(np.corrcoef(z)[0, 1])
                    true = abs(rho[0] - rho[1])
                entries.append([e["of"], e["lower"], e["upper"], float(true)])
            record = {**case, "toy": toy, "refused": False, "entries": entries}
            count = REPLICAS.get((case["kind"], case["rows"]))
            if count:
                chains = [chain]
                for r in range(1, count + 1):
                    draws = np.random.default_rng([BASE_SEED, number, toy, r])
                    chains.append(tool.Chain.fit(trees, config, *train, (r,), tuple(tool.group_counts(s, draws) for s in train)))
                zero = np.zeros_like(fixed["Y"])
                record["efficiency"] = [float((c.correct(fixed["C"], fixed["Y"], zero) > 0.8).all(axis=1).mean()) for c in chains]
            found.append(record)
    Path(args.out).write_text(json.dumps(found))


def add(args):
    toys = [t for p in args.files for t in json.loads(Path(p).read_text())]
    failed = 0
    for case in CASES:
        chosen = [t for t in toys if (t["rows"], t["kind"]) == (case["rows"], case["kind"])]
        ran = [t for t in chosen if not t["refused"]]
        print(f"{case['rows']} rows, {case['kind']}: {len(chosen)} toys, {len(chosen) - len(ran)} without a fit")
        if not ran:
            continue
        distances = [max(e[3] for e in t["entries"] if e[0] == "feature") for t in ran]
        print(f"   true largest distance: median {np.median(distances):.4f}, 95% below {np.quantile(distances, 0.95):.4f}")
        limit = 0.05 + 3 * math.sqrt(0.05 * 0.95 / len(ran))
        for tolerance in TOLERANCES:
            outcome = {"closes": 0, "does-not-close": 0, "inconclusive": 0, "false closes": 0, "false does-not-close": 0}
            for t in ran:
                features = [e for e in t["entries"] if e[0] == "feature"]
                true = max(e[3] for e in features) < tolerance
                if any(e[1] > tolerance for e in t["entries"] if e[0] == "condition"):
                    verdict = "inconclusive"
                elif any(e[1] > tolerance for e in features):
                    verdict = "does-not-close"
                else:
                    verdict = "closes" if all(e[2] < tolerance for e in features) else "inconclusive"
                outcome[verdict] += 1
                outcome["false closes"] += verdict == "closes" and not true
                outcome["false does-not-close"] += verdict == "does-not-close" and true
            bad = [k for k in outcome if k.startswith("false") and outcome[k] > limit * len(ran)]
            failed += bool(bad)
            print(f"   tolerance {tolerance:.3f}: " + ", ".join(f"{k} {v / len(ran):.3f}" for k, v in outcome.items()) + (f"  ABOVE {limit:.3f}" if bad else ""))
        measured = [t["efficiency"] for t in ran if "efficiency" in t]
        if measured:
            values = np.array(measured)
            ratio = math.sqrt(values[:, 1:].var(axis=1, ddof=1).mean() / values[:, 0].var(ddof=1))
            good = 0.75 <= ratio <= 1.5
            failed += not good
            print(f"   efficiency of a cut: scatter over toys {values[:, 0].std(ddof=1):.5f}, replicas / scatter {ratio:.3f}{'' if good else '  OUTSIDE 0.75 to 1.5'}")
    print(f"{failed} failure(s)")
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    runs = commands.add_parser("run")
    runs.add_argument("--root", required=True)
    for name in ("task", "tasks", "toys"):
        runs.add_argument(f"--{name}", type=int, required=True)
    runs.add_argument("--threads", type=int, default=1)
    runs.add_argument("--out", required=True)
    commands.add_parser("add").add_argument("files", nargs="+")
    args = parser.parse_args()
    return run(args) if args.command == "run" else add(args)


if __name__ == "__main__":
    sys.exit(main())

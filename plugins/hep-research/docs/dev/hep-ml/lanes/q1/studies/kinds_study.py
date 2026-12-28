"""The study of chain_study.py for a feature with a spike at its bound, a spike far from a bounded body, two bounds, and whole
numbers, each followed by a correlated continuous feature. Rows E1 to E4 of the card.
  run --root PLUGIN_ROOT --task K --tasks N --toys T --out FILE     add FILE...
Truth: 100,000 fresh corrected rows against 1,000,000 rows of data. Cuts keep a few per cent of the special feature."""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

import chain_study

BASE_SEED = 7100
KINDS = {"spike": {"kind": "spike", "spike_at": 0, "lower": 0}, "default": {"kind": "spike", "spike_at": -999, "lower": 0},
         "bounded": {"lower": 0, "upper": 1}, "integer": {"kind": "integer", "lower": 0}}
CUTS = {"spike": 3.0, "default": 3.0, "bounded": 0.9, "integer": 7}
CASES = [dict(rows=rows, kind=kind) for rows in (10_000, 40_000) for kind in KINDS]
REPLICAS = {10_000: 5, 40_000: 4}
CUT_TOLERANCES = (0.002, 0.003, 0.005, 0.0075, 0.01, 0.015, 0.02, 0.03)
FRESH, REFERENCE = 100_000, 1_000_000


def poisson_quantile(u, mean):
    """Smallest n with P(N <= n) > u, for one mean per row."""
    n, term = np.zeros(len(u)), np.exp(-mean)
    total = term.copy()
    while (todo := u >= total).any() and n.max() < 60:
        n += todo
        term = np.where(todo, term * mean / np.maximum(n, 1), term)
        total = np.where(todo, total + term, total)
    return n


def draw(kind, rows, rng, as_target):
    from scipy.special import ndtr
    x = rng.uniform(0, 1, rows)
    rho = 0.6 if as_target else 0.3
    first = rng.normal(size=rows)
    second = rho * first + math.sqrt(1 - rho ** 2) * rng.normal(size=rows)
    u = ndtr(first)
    if kind in ("spike", "default"):
        share = (0.25 if as_target else 0.4) + 0.2 * (x - 0.5)
        tail = np.clip((u - share) / (1 - share), 0, 1 - 1e-12)
        value = np.where(u < share, KINDS[kind]["spike_at"], -np.log1p(-tail) * (1.25 if as_target else 1) * (1 + 0.3 * x) + 1e-9)
    elif kind == "bounded":     # distribution function 1 - (1 - v)^b
        value = 1 - (1 - u) ** (1 / ((2.0 if as_target else 2.5) + x))
    else:
        value = poisson_quantile(u, (3.5 if as_target else 3.0) + x)
    return {"path": "toy", "C": x[:, None], "w": np.ones(rows), "g": np.arange(rows), "labels": None, "grouped": False,
            "Y": np.column_stack([value, second * (1.15 if as_target else 1) + 0.3 * x])}


def outside(feature, values):
    """Corrected values that break the declaration."""
    body = values[values != feature["spike_at"]] if feature["kind"] == "spike" else values
    wrong = (body < feature["lower"]) | (body > (np.inf if feature["upper"] is None else feature["upper"]))
    return int((wrong | ((body != np.round(body)) if feature["kind"] == "integer" else False)).sum())


def run(args):
    sys.path.insert(0, str(Path(args.root) / "skills" / "hep-ml" / "scripts"))
    import correct_inputs as tool
    tool.split_test_record = lambda *_: {"status": "not-run", "reason": "study"}
    found = []
    for number, case in enumerate(CASES):
        kind, cut = case["kind"], CUTS[case["kind"]]
        config = tool.check_config({"features": [{"name": "a", **KINDS[kind]}, "b"], "conditioning": ["x"], "id_column": "id", "replicas": 0,
                                    "tolerances": {"ks": 0.03, "correlation": 0.03}, "validation": {"events": "a", "target": "b", "description": "c"},
                                    "cuts": [{"name": "tight", "above": {"a": cut}, "tolerance": 0.01}]})[0]
        fixed = draw(kind, 20_000, np.random.default_rng([BASE_SEED, 99, number]), False)
        fixed_uniform = np.random.default_rng([BASE_SEED, 98]).random(fixed["Y"].shape)
        for toy in range(args.task, args.toys, args.tasks):
            rng = np.random.default_rng([BASE_SEED, number, toy])
            config["seed"] = toy
            events, target = draw(kind, case["rows"], rng, False), draw(kind, case["rows"], rng, True)
            parts = [tool.halves(s, rng) for s in (events, target)]
            train = tuple(tool.take(s, p) for s, p in zip((events, target), parts))
            trees = tool.Trees(config, args.threads)
            chain = tool.Chain.fit(trees, config, *train)
            domain = tool.Domain.fit(config["features"], *train, rng)
            result = tool.judge(trees, chain, [], domain, *(tool.take(s, ~p) for s, p in zip((events, target), parts)), train, 0.0, 0)
            fresh, reference = draw(kind, FRESH, rng, False), draw(kind, REFERENCE, rng, True)
            moved = {**fresh, "Y": chain.correct(fresh["C"], fresh["Y"], rng.random(fresh["Y"].shape))}
            names = {"x": ("C", 0), "a": ("Y", 0), "b": ("Y", 1)}
            entries, cuts = [], []
            for e in result["entries"]:
                if e["statistic"] == "cut":
                    true = abs((moved["Y"][:, 0] > cut).mean() - (reference["Y"][:, 0] > cut).mean())
                    cuts.append([e["lower"], e["upper"], e["reason"], float(true)])
                    continue
                if e["statistic"] == "ks":
                    group, k = names[e["columns"][0]]
                    true = tool.largest_distance(moved[group][:, k], moved["w"], reference[group][:, k], reference["w"])
                else:
                    rho = [np.corrcoef([tool.rank_scores(reference[g][::20, k], s[g][:, k]) for g, k in (names[c] for c in e["columns"])])[0, 1]
                           for s in (moved, reference)]
                    true = abs(rho[0] - rho[1])
                entries.append([e["of"], e["lower"], e["upper"], float(true)])
            chains = [chain]
            for r in range(1, REPLICAS[case["rows"]] + 1):
                draws = np.random.default_rng([BASE_SEED, number, toy, r])
                chains.append(tool.Chain.fit(trees, config, *train, (r,), tuple(tool.group_counts(s, draws) for s in train)))
            tight = np.array([cut / 2, 0.8])
            efficiency = [float((c.correct(fixed["C"], fixed["Y"], fixed_uniform) > tight).all(axis=1).mean()) for c in chains]
            found.append({**case, "toy": toy, "refused": False, "entries": entries, "cuts": cuts, "efficiency": efficiency,
                          "outside": outside(config["features"][0], moved["Y"][:, 0])})
    Path(args.out).write_text(json.dumps(found))


def add(args):
    toys = [t for p in args.files for t in json.loads(Path(p).read_text())]
    chain_study.CASES = CASES
    failed = chain_study.add(args)
    for case in CASES:
        chosen = [t for t in toys if (t["rows"], t["kind"]) == (case["rows"], case["kind"])]
        if not chosen:
            continue
        broken, n = sum(t["outside"] for t in chosen), len(chosen)
        limit = 0.05 + 3 * math.sqrt(0.05 * 0.95 / n)
        failed += broken > 0
        print(f"{case['rows']} rows, {case['kind']}: {broken} of {n * FRESH} corrected values break the declaration{'  FAILED' if broken else ''}")
        for tolerance in CUT_TOLERANCES:
            rows = [(low > tolerance, high < tolerance and reason is None, true < tolerance) for t in chosen for low, high, reason, true in t["cuts"]]
            rates = {"closes": sum(c for _, c, _ in rows) / n, "does-not-close": sum(o for o, _, _ in rows) / n,
                     "false closes": sum(c and not t for _, c, t in rows) / n, "false does-not-close": sum(o and t for o, _, t in rows) / n}
            bad = max(rates["false closes"], rates["false does-not-close"]) > limit
            failed += bad
            print(f"   cut, tolerance {tolerance:.4f}: " + ", ".join(f"{k} {v:.3f}" for k, v in rates.items()) + (f"  ABOVE {limit:.3f}" if bad else ""))
    print(f"{failed} failure(s) in all")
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

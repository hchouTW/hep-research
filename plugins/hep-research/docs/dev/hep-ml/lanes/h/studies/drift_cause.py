#!/usr/bin/env python3
"""Why do the iterations run away for a shift of one width? One change at a time against the settings of review 2, the same toys for all.

  drift_cause.py OUT_FILE [--toys FIRST STOP] [--events N] [--shift S] [--processes N] [--only NAME ...]
For each variant: mean of the unfolded particle level after every iteration, distance at detector level, and in the thin upper tail (t > 2.5) the
yield over the true one. "Smooth" replaces the trees of a step by a logistic fit with 1, x, x^2, the exact form for Gaussians, on the same
events and folds.
A record of round 2: it replaces parts of the tool as it was at f63eb96f4 and does not run with later versions, whose trainers take a start.
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import omnifold_toys as toys  # noqa: E402
import omnifold_train as tool  # noqa: E402

OLD = {"rounds": 100, "max_depth": 3, "learning_rate": 0.1, "min_child_weight": 10, "subsample": 0.8, "reg_lambda": 1}
VARIANTS = {
    "as reviewed": {}, "folds 1": {"folds": 1}, "folds 2": {"folds": 2}, "folds 20": {"folds": 20}, "step two incremental": {"step_two": "incremental"},
    "no renormalize": {"renormalize": False}, "subsample 1": {"training": {"subsample": 1.0}}, "50 rounds": {"training": {"rounds": 50}},
    "300 rounds": {"training": {"rounds": 300}}, "depth 2": {"training": {"max_depth": 2}}, "lambda 30": {"training": {"reg_lambda": 30}},
    "leaf weight 30": {"training": {"min_child_weight": 30}}, "leaf weight 100": {"training": {"min_child_weight": 100}},
    "smooth step 1": {"smooth": ["step 1"]}, "smooth step 2": {"smooth": ["step 2"]}, "smooth both": {"smooth": ["step 1", "step 2"]},
    "leaf weight 100 in step 1": {"leaf": {"step 1": 100}}, "leaf weight 100 in step 2": {"leaf": {"step 2": 100}},
    "weights capped at 10": {"cap": 10.0},
    "no cross-fitting in step 1": {"all rows": ["step 1"]}, "no cross-fitting in step 2": {"all rows": ["step 2"]},
    "new folds each iteration": {"redraw": "iteration"}, "new folds each step": {"redraw": "step"},
    "leaf counts events": {"effective leaf": True}, "leaf counts events, new folds": {"effective leaf": True, "redraw": "step"},
    "sums kept in 10 slices": {"slices": 10}, "sums kept in 30 slices": {"slices": 30}, "leaf counts events, 10 slices": {"effective leaf": True, "slices": 10},
    "leaf counts events, 30 slices": {"effective leaf": True, "slices": 30}, "leaf counts events, 50 rounds": {"effective leaf": True, "training": {"rounds": 50}},
    "leaf counts events, subsample 1": {"effective leaf": True, "training": {"subsample": 1.0}}}



FINE = 1000


class Smooth:
    """Logistic fit on 1, x, x^2 by Newton steps."""

    def fit(self, X, label, weight, groups, seed):
        A = np.column_stack([np.ones(len(X)), X[:, 0], X[:, 0] ** 2]).astype(float)
        c = np.zeros(3)
        for _ in range(30):
            p = 1 / (1 + np.exp(-np.clip(A @ c, -30, 30)))
            c += np.linalg.solve(A.T @ (A * (weight * p * (1 - p))[:, None]) + 1e-6 * np.eye(3), A.T @ (weight * (label - p)))
        return c

    def margin(self, c, X):
        return np.column_stack([np.ones(len(X)), X[:, 0], X[:, 0] ** 2]).astype(float) @ c


class Variant(tool.Unfolding):
    def __init__(self, config, trainer, change):
        super().__init__(config, trainer)
        self.usual, self.change = trainer, change

    def ratio(self, X, label, weight, fold, groups, targets, first, second, seed, keep):
        step = seed[-1]
        self.trainer = Smooth() if step in self.change.get("smooth", []) else self.usual
        self.usual.settings["min_child_weight"] = self.change.get("leaf", {}).get(step, self.config["training"]["min_child_weight"])
        if self.change.get("effective leaf"):  # the weight of an average unit of weight, in units of the mean weight
            each = [np.abs(v[v != 0]) for v in (first, second)]
            self.usual.settings["min_child_weight"] *= max(float((v ** 2).sum() * len(v) / v.sum() ** 2) for v in each)
        if step in self.change.get("all rows", []):
            K, self.config["folds"] = self.config["folds"], 1
            try:
                return super().ratio(X, label, weight, fold, groups, targets, first, second, seed, keep)
            finally:
                self.config["folds"] = K
        # each event has one of FINE small folds; which of them make up a fold is drawn once, per iteration, or per step
        part = {None: 0, "iteration": seed[-2] + 1, "step": 2 * seed[-2] + 1 + (step == "step 2")}[self.change.get("redraw")]
        table = np.random.default_rng([self.config["seed"], part]).permutation(FINE) % self.config["folds"]
        fold, targets = table[fold], [(rows, table[f]) for rows, f in targets]
        slices = self.change.get("slices", 0) if step == "step 1" else 0
        if slices:
            targets = [*targets, (X[label == 1], fold[label == 1])]
        found = super().ratio(X, label, weight, fold, groups, targets, first, second, seed, keep)
        if slices:  # out of fold, the reweighted simulation has the sum of the data in every slice of the ratio, as it has within the training
            seen, (mine,) = found.pop(), found
            wished, reached = first[label == 1], second[label == 0] * mine
            order = np.argsort(np.r_[seen, mine], kind="stable")
            mass = np.r_[wished / wished.sum(), reached / reached.sum()][order].cumsum() / 2
            part = np.empty(len(order), dtype=int)
            part[order] = np.minimum((mass * slices).astype(int), slices - 1)
            wanted, got = np.bincount(part[:len(seen)], wished, slices), np.bincount(part[len(seen):], reached, slices)
            found = [mine * np.divide(wanted, got, out=np.ones(slices), where=got > 0)[part[len(seen):]]]
        if "cap" in self.change and step == "step 2":
            found = [np.minimum(values, self.change["cap"]) for values in found]
        return found


def one_toy(job):
    name, number, events, shift = job
    change, rng = VARIANTS[name], np.random.default_rng([number, 11])
    simulation = toys.gaussian_events(rng, events, 0.0, 1.0, 0)
    measured = toys.gaussian_events(rng, events, shift, 1.0, 10 ** 6)
    config = {"folds": 5, "renormalize": True, "step_two": "full", "iterations": 5, "seed": number, "inefficiency": "none", "fakes": "none", "background": "none",
              **{k: v for k, v in change.items() if k in ("folds", "renormalize", "step_two")}, "training": {**OLD, **change.get("training", {})}}
    ones, passed = np.ones(events), np.ones(events, dtype=bool)
    fold = rng.integers(0, FINE, (2, events))
    one = tool.Sample(None, np.arange(events), fold[0], ones, passed, passed, simulation["t"][:, None].astype(np.float32), simulation["r"][:, None].astype(np.float32))
    other = tool.Sample(None, np.arange(events) + events, fold[1], ones, passed, passed, None, measured["r"][:, None].astype(np.float32))
    push, _ = Variant(config, tool.XgboostTrainer(dict(config["training"]), 1), change).run(one, other, None, (ones, ones, None), (1, 0, 0))
    t = simulation["t"]
    return {"variant": name, "toy": number, "mean": [float((v * t).sum() / v.sum()) for v in push],
            "tail": [float(v[t > 2.5].sum() / (measured["t"] > 2.5).sum()) for v in push],
            "distance": [tool.largest_distance(np, (simulation["r"], v), (measured["r"], ones)) for v in push]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out")
    parser.add_argument("--toys", nargs=2, type=int, default=(0, 20))
    parser.add_argument("--events", type=int, default=10_000)
    parser.add_argument("--shift", type=float, default=1.0)
    parser.add_argument("--processes", type=int, default=1)
    parser.add_argument("--only", nargs="*", default=list(VARIANTS))
    args = parser.parse_args()
    jobs = [(name, i, args.events, args.shift) for name in args.only for i in range(*args.toys)]
    with ProcessPoolExecutor(args.processes) as pool:
        toys_found = list(pool.map(one_toy, jobs))
    result = {"events": args.events, "shift": args.shift, "closed_form": [m for m, _ in toys.gaussian_iterations((0.0, 1.0), (args.shift, 1.0), 5)], "variants": {}}
    print("closed form", np.round(result["closed_form"], 3))
    for name in args.only:
        mine = [t for t in toys_found if t["variant"] == name]
        entry = {"toys": len(mine), **{k: np.mean([t[k] for t in mine], axis=0).round(4).tolist() for k in ("mean", "tail", "distance")},
                 "worst_mean": max(t["mean"][-1] for t in mine)}
        result["variants"][name] = entry
        print(f"{name:26s} mean {entry['mean']} worst {entry['worst_mean']:.2f} tail {entry['tail']} distance {entry['distance']}", flush=True)
    Path(args.out).write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()

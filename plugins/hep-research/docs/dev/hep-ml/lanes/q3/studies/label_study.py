#!/usr/bin/env python3
"""Toys behind the numbers of "Training labels from data" (lane Q3). SYNTHETIC. Needs NumPy, SciPy and xgboost.

Four features of unit variance. Class one has the mean MU, class two -MU, both without correlation; the best AUC is
Phi(sqrt(2) |MU|) = 0.8413. The tools are called as commands, the way the page shows them.

  label_study.py train  --index I --out DIR    one seed of the trainings (contamination, sWeights)
  label_study.py features --index I --out DIR  the ways to train on sWeights with further features that carry nothing
  label_study.py checks --index I --out DIR    10 toys with and 20 without a dependence, for the independence checks
  label_study.py exact  --out DIR              what needs no training
  label_study.py merge  --out DIR --result FILE
Seed of index I: 20261228 + I. Ten indices, 0 to 9.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.stats import norm, rankdata

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[6]
SCRIPTS = PLUGIN / "skills" / "hep-ml" / "scripts"
sys.path.insert(0, str(PLUGIN / "adapters" / "unbinned-fit" / "assets"))
MU = np.array([0.5, 0.4, 0.3, 0.0])
FEATURES = ["x0", "x1", "x2", "x3"]
MORE_FEATURES = (10, 20)
BASE_SEED = 20261228
PEAK, WIDTH = 0.5, 0.05
TREES = {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [200]}


def auc(one, two):
    """AUC of two unweighted samples of scores."""
    ranks = rankdata(np.concatenate([one, two]))
    return float((ranks[:len(one)].sum() - len(one) * (len(one) + 1) / 2) / (len(one) * len(two)))


def names(x):
    return [f"x{k}" for k in range(x.shape[1])]


def padded(mean, count):
    """The mean with zeros for the features that carry nothing."""
    return np.concatenate([mean, np.zeros(count - len(mean))])


def draw(rng, n, mean):
    return rng.normal(size=(n, len(mean))) + mean


def corrected(e1, e2, c1, c2):
    """Efficiencies of the pure classes from those of the two mixtures; c1, c2: fraction of the other class."""
    d = 1 - c1 - c2
    return ((1 - c2) * e1 - c1 * e2) / d, ((1 - c1) * e2 - c2 * e1) / d


def run(script, *arguments, ok=(0,)):
    res = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, arguments)], capture_output=True, text=True, timeout=1500)
    if res.returncode not in ok:
        raise RuntimeError(f"{script} gave {res.returncode}: {res.stdout[-1500:]} {res.stderr[-1500:]}")
    return res


def save(path, x, **columns):
    np.savez(path, **dict(zip(names(x), x.T)), **columns)


def column(path, name):
    with open(path, encoding="utf-8") as handle:
        place = handle.readline().rstrip("\r\n").split(",").index(name)
    return np.loadtxt(path, delimiter=",", skiprows=1, usecols=place)


def train(folder, name, x, label, pure, *, weight=None, policy="reject", **config):
    """Train on (x, label, weight); scores of the pure events by the own-fold rule. Returns the scores and the out-of-fold scores."""
    folder = folder / name
    folder.mkdir()
    save(folder / "events.npz", x, event=np.arange(len(x)), label=label, weight=np.ones(len(x)) if weight is None else weight)
    cfg = {"features": names(x), "label": "label", "weight": "weight", "event_number": "event", "folds": 2, "backend": "xgboost",
           "hyperparameters": TREES, "objective": "auc", "n_threads": 1, **config}
    (folder / "bdt.json").write_text(json.dumps(cfg))
    run("train_bdt.py", "--data", folder / "events.npz", "--config", folder / "bdt.json", "--negative-weights", policy,
        "--out-dir", folder / "run")
    run("apply_bdt.py", "--run-summary", folder / "run" / "run_summary.json", "--events", pure, "--sample-kind", "simulation",
        "--out", folder / "pure.csv")
    scores = column(folder / "pure.csv", "score")
    table = folder / "run" / "scores.csv"
    oof = np.empty(len(x))
    oof[column(table, "id").astype(int)] = column(table, "prediction" if config.get("task") == "regression" else "score")
    return scores, oof


def signal_density(m):
    norm_in = norm.cdf((1 - PEAK) / WIDTH) - norm.cdf(-PEAK / WIDTH)
    return norm.pdf(m, PEAK, WIDTH) / norm_in


def control_sample(rng, n, signal_mean, background_mean):
    """Mass peak over a flat background, half and half. Returns x, mass, sWeight of the signal, truth."""
    from unbinned_fit import sweights
    truth = rng.random(n) < 0.5
    m = np.where(truth, rng.normal(PEAK, WIDTH, n), rng.random(n))
    x = np.where(truth[:, None], draw(rng, n, signal_mean), draw(rng, n, background_mean))
    _, _, w = sweights(np.column_stack([signal_density(m), np.ones(n)]))
    return x, m, w[:, 0], truth


def train_on_sweights(rng, scratch, pure, n_pure, count, chosen=None):
    """The ways to train on two sWeighted samples with count features, the first three of which separate; chosen: names of the ways, None for all."""
    result = {"sweights": {}}
    n, mean = 20_000, padded(MU, count)
    shift = np.where(np.arange(count) == 3, 1.5, 0.0)
    x1, m1, w1, t1 = control_sample(rng, n, mean, -mean + shift)
    x2, m2, w2, t2 = control_sample(rng, n, -mean, mean - shift)
    x, label = np.vstack([x1, x2]), np.repeat([1, 0], n)
    w, truth, m = np.concatenate([w1, w2]), np.concatenate([t1, t2]), np.concatenate([m1, m2])
    result["negative_fraction"] = float((w < 0).mean())
    window = np.abs(m - PEAK) < 2 * WIDTH
    result["window_purity"] = float(truth[window].mean())
    average = np.empty(2 * n)
    for k, part in enumerate((slice(0, n), slice(n, 2 * n))):       # each sample has a background of its own
        _, average[part] = train(scratch, f"average{k}", x[part], w[part], pure, task="regression", objective="rmse")
    result["average_outside_0_1"] = float(((average < 0) | (average > 1)).mean())
    ways = {"true labels": (truth, None, "reject"), "labels as they are": (slice(None), None, "reject"), "mass window": (window, None, "reject"),
            "abs": (slice(None), w, "abs-train-signed-eval"), "drop": (slice(None), w, "drop"), "resample": (slice(None), w, "resample"),
            "average": (slice(None), np.clip(average, 0, 1), "reject")}
    for name, (rows, weight, policy) in ways.items():
        if chosen and name not in chosen:
            continue
        scores, _ = train(scratch, name.replace(" ", "-"), x[rows], label[rows], pure, weight=None if weight is None else weight[rows], policy=policy,
                          **({"resample_scale": "std"} if policy == "resample" else {}))
        result["sweights"][name] = auc(scores[:n_pure], scores[n_pure:])
    return result


def part_train(index, out):
    rng = np.random.default_rng(BASE_SEED + index)
    result = {"seed": BASE_SEED + index, "contamination": {}}
    n_pure = 100_000
    pure_x = np.vstack([draw(rng, n_pure, MU), draw(rng, n_pure, -MU)])
    with tempfile.TemporaryDirectory() as scratch:
        scratch = Path(scratch)
        pure = scratch / "pure.npz"
        save(pure, pure_x, event=np.arange(10_000_000, 10_000_000 + 2 * n_pure))
        result["auc_best_function"] = auc(pure_x[:n_pure] @ MU, pure_x[n_pure:] @ MU)
        for n in (2_000, 20_000):
            for c in (0.0, 0.1, 0.3):
                other = rng.binomial(n, c, 2)
                x = np.vstack([draw(rng, n - other[0], MU), draw(rng, other[0], -MU), draw(rng, n - other[1], -MU), draw(rng, other[1], MU)])
                scores, oof = train(scratch, f"c{n}-{c}", x, np.repeat([1, 0], n), pure)
                row = {"auc": auc(scores[:n_pure], scores[n_pure:])}
                if n == 20_000 and c == 0.1:       # efficiencies at the median of the pure scores of class one, on independent mixtures
                    cut = float(np.quantile(scores[:n_pure], 0.3))
                    one, two = scores[:n_pure] > cut, scores[n_pure:] > cut
                    half, k = n_pure // 2, int(n_pure // 2 * c)
                    e1 = np.concatenate([one[:half - k], two[:k]]).mean()
                    e2 = np.concatenate([two[half:n_pure - k], one[half:half + k]]).mean()
                    s, b = corrected(e1, e2, c, c)
                    row["efficiencies"] = {"events": half, "mixed_one": float(e1), "mixed_two": float(e2), "corrected_one": float(s), "corrected_two": float(b),
                                           "true_one": float(one.mean()), "true_two": float(two.mean())}
                result["contamination"][f"{n}/{c}"] = row
        result.update(train_on_sweights(rng, scratch, pure, n_pure, 4))
    (out / f"train-{index}.json").write_text(json.dumps(result, indent=1))


def part_features(index, out):
    rng = np.random.default_rng(BASE_SEED + 2000 + index)
    result, n_pure = {"seed": BASE_SEED + 2000 + index, "sizes": {}}, 50_000
    for count in (4, *MORE_FEATURES):
        with tempfile.TemporaryDirectory() as scratch:
            scratch = Path(scratch)
            pure = scratch / "pure.npz"
            mean = padded(MU, count)
            save(pure, np.vstack([draw(rng, n_pure, mean), draw(rng, n_pure, -mean)]), event=np.arange(10_000_000, 10_000_000 + 2 * n_pure))
            if count == 4:                  # size against purity: 5,000 events at 10% and 20,000 at 30% have N (1 - c1 - c2)^2 = 3,200
                for n, c in ((3_200, 0.0), (5_000, 0.1)):
                    other = rng.binomial(n, c, 2)
                    x = np.vstack([draw(rng, n - other[0], MU), draw(rng, other[0], -MU), draw(rng, n - other[1], -MU), draw(rng, other[1], MU)])
                    scores, _ = train(scratch, f"c{n}", x, np.repeat([1, 0], n), pure)
                    result["sizes"][f"{n}/{c}"] = auc(scores[:n_pure], scores[n_pure:])
            else:
                result[str(count)] = train_on_sweights(rng, scratch, pure, n_pure, count, ("true labels", "mass window", "resample", "average"))
    (out / f"features-{index}.json").write_text(json.dumps(result, indent=1))


def shifted(folder, one, two, weights=None):
    """1 when domain_shift_report.py finds a difference between the two tables, 0 when not, 3 without a decision; called as on the page."""
    weights = weights or (np.ones(len(one)), np.ones(len(two)))
    for name, x, w in (("one.csv", one, weights[0]), ("two.csv", two, weights[1])):
        np.savetxt(folder / name, np.column_stack([x, w]), delimiter=",", header=",".join([*FEATURES, "weight"]), comments="", fmt="%.7g")
    res = run("domain_shift_report.py", "--reference", folder / "one.csv", "--target", folder / "two.csv", "--features", ",".join(FEATURES),
              "--weight-column", "weight", "--control-sample", "toy", "--alpha", "0.01", ok=(0, 1, 3))
    return res.returncode


def sidebands(rng, n, linear=0.0, symmetric=0.0):
    """Background outside three widths of the peak; feature x0 depends on the mass."""
    m = rng.random(n) * 0.7
    m = np.where(m > PEAK - 3 * WIDTH, m + 6 * WIDTH, m)
    x = draw(rng, n, -MU)
    distance = np.abs(m - PEAK)
    for size, shape in ((linear, m), (symmetric, distance)):
        if size:
            x[:, 0] = -MU[0] + size * (shape - shape.mean()) / shape.std() + np.sqrt(1 - size ** 2) * (x[:, 0] + MU[0])
    return x, m, distance


def probes(rng, n, mean, link, average=0.0):
    """Probes of one class, the quality of their tag and the variable, such as the occupancy, that enters both."""
    hidden = rng.normal(size=n) + average
    x = draw(rng, n, mean)
    x[:, 0] = mean[0] + link * hidden + np.sqrt(1 - link ** 2) * (x[:, 0] - mean[0])
    return x, 0.6 * hidden + 0.8 * rng.normal(size=n) > 0, hidden


def same_spectrum(tight, common, bins=10):
    """Weights that give tight and loose probes one distribution of the common variable: L / (T + L) and T / (T + L) in each bin."""
    place = np.searchsorted(np.quantile(common, np.linspace(0, 1, bins + 1)[1:-1]), common)
    n_tight, n_loose = (np.bincount(place[k], minlength=bins)[place] for k in (tight, ~tight))
    return np.where(tight, n_loose, n_tight) / (n_tight + n_loose)


def part_checks(index, out):
    rng = np.random.default_rng(BASE_SEED + 1000 + index)
    count = {}                                      # name: found, toys, without a decision

    def add(name, *codes):
        found, toys, undecided = count.get(name, (0, 0, 0))
        count[name] = (found + int(1 in codes), toys + 1, undecided + int(3 in codes))

    with tempfile.TemporaryDirectory() as scratch:
        scratch = Path(scratch)
        for kind, toys, options in (("none", 20, {}), ("linear", 10, {"linear": 0.2}), ("symmetric", 10, {"symmetric": 0.2})):
            for _ in range(toys):
                x, m, distance = sidebands(rng, 2_000, **options)
                sides = shifted(scratch, x[m < PEAK], x[m > PEAK])
                near = distance < np.median(distance)
                rings = shifted(scratch, x[near], x[~near])
                add(f"mass {kind}, low against high", sides)
                add(f"mass {kind}, near against far", rings)
                add(f"mass {kind}, either", sides, rings)
        for kind, toys, link in (("none", 20, 0.0), ("linked", 10, 0.4)):
            for _ in range(toys):
                x, tight, _ = probes(rng, 2_000, MU, link)
                add(f"tag {kind}, one class", shifted(scratch, x[tight], x[~tight]))
        for _ in range(10):                       # both classes pooled, no link, 95% and 70% of class one
            parts = [np.vstack([draw(rng, k, MU), draw(rng, 1000 - k, -MU)]) for k in (950, 700)]
            add("tag none, classes pooled", shifted(scratch, *parts))
        for link in (0.4, 0.25):                  # "loose" that contains "tight"
            for _ in range(10):
                x, tight, _ = probes(rng, 2_000, MU, link)
                add(f"tag linked {link}, loose without tight", shifted(scratch, x[tight], x[~tight]))
                add(f"tag linked {link}, loose with tight", shifted(scratch, x[tight], x))
        for _ in range(20):                       # what to do about a link: class two has another mean of the common variable
            x, tight, common = probes(rng, 2_000, -MU, 0.4, average=0.5)
            w = np.exp(0.125 - 0.5 * common)      # to the distribution of class one, exact
            add("tag linked, classes brought together", shifted(scratch, x[tight], x[~tight], (w[tight], w[~tight])))
            w = same_spectrum(tight, common)
            add("tag linked, tight and loose brought together", shifted(scratch, x[tight], x[~tight], (w[tight], w[~tight])))
            x[:, 1] += 0.2 * np.where(tight, 1, -1)      # a second link that the common variable does not explain
            add("tag linked twice, tight and loose brought together", shifted(scratch, x[tight], x[~tight], (w[tight], w[~tight])))
    (out / f"checks-{index}.json").write_text(json.dumps(count, indent=1))


def part_exact(out):
    rng = np.random.default_rng(BASE_SEED + 5000)
    n = 1_000_000
    one, two = draw(rng, n, MU), draw(rng, n, -MU)
    ratio = [np.exp(2 * x @ MU) for x in (one, two)]
    result = {"best_auc": float(norm.cdf(np.sqrt(2) * np.linalg.norm(MU)))}
    # purity that depends on a kinematic feature with the same spectrum in both classes: 5% to 45% contamination of sample one
    kin = rng.random((2, n))
    mixed = []
    for l, z in zip(ratio, kin):
        c1, c2 = 0.05 + 0.4 * z, 0.05
        mixed.append(((1 - c1) * l + c1) / (c2 * l + 1 - c2))
    result["varying_purity"] = {"auc_pure": auc(*ratio), "auc_mixture": auc(*mixed),
                                "auc_mixture_mean_in_100_bins": float(np.mean([auc(mixed[0][(kin[0] * 100).astype(int) == k], mixed[1][(kin[1] * 100).astype(int) == k])
                                                                               for k in range(100)]))}
    # average of the sWeights at equal features against the posterior of the signal
    blocks = [control_sample(rng, n // 5, MU, -MU) for _ in range(5)]       # the Newton steps of sweights() may not end at 1,000,000 events
    x, w = (np.concatenate([block[k] for block in blocks]) for k in (0, 2))
    l = np.exp(2 * x @ MU)
    posterior = l / (1 + l)
    bins = np.minimum((rankdata(posterior) / n * 10).astype(int), 9)
    result["average_of_sweights"] = [{"posterior": float(posterior[bins == k].mean()), "average": float(w[bins == k].mean()),
                                      "se": float((w - posterior)[bins == k].std() / np.sqrt((bins == k).sum()))} for k in range(10)]
    # what a dependence does: the sWeighted mean of a feature that has mean zero in the signal; background linked to the mass
    bias, n = {}, 400_000
    for size in (0.0, 0.2):
        truth = rng.random(n) < 0.5
        m = np.where(truth, rng.normal(PEAK, WIDTH, n), rng.random(n))
        distance = np.abs(m - PEAK)
        feature = np.where(truth, rng.normal(size=n), size * (distance - 0.25) * np.sqrt(48) + np.sqrt(1 - size ** 2) * rng.normal(size=n))
        from unbinned_fit import sweights
        _, _, all_w = sweights(np.column_stack([signal_density(m), np.ones(n)]))
        bias[str(size)] = float((all_w[:, 0] * feature).sum() / all_w[:, 0].sum())
    result["mean_of_signal_feature"] = bias
    # the feature that the purity depends on is left out of the training, a noisy copy of it is not
    rng, n, noise = np.random.default_rng(BASE_SEED + 6000), 1_000_000, 0.1
    scores = {"with the feature": [], "with its copy only": [], "without both": []}
    for sign in (1, -1):
        ratio_here = np.exp(2 * draw(rng, n, sign * MU) @ MU)
        z = rng.random(n)
        copy = z + noise * rng.normal(size=n)
        low, high = -copy / noise, (1 - copy) / noise
        z_from_copy = np.clip(copy - noise * (norm.pdf(high) - norm.pdf(low)) / (norm.cdf(high) - norm.cdf(low)), 0, 1)     # mean of z at a given copy
        for name, value in zip(scores, (z, z_from_copy, np.full(n, 0.5))):
            c1 = 0.05 + 0.4 * value
            scores[name].append(((1 - c1) * ratio_here + c1) / (0.05 * ratio_here + 0.95))
    result["varying_purity"]["training"] = {name: auc(*pair) for name, pair in scores.items()}
    (out / "exact.json").write_text(json.dumps(result, indent=1))


def part_merge(out, target):
    runs = [json.loads((out / f"train-{i}.json").read_text()) for i in range(10)]
    more = [json.loads((out / f"features-{i}.json").read_text()) for i in range(10)]
    checks = [json.loads((out / f"checks-{i}.json").read_text()) for i in range(10)]

    def summary(values, reference):
        d = np.asarray(reference) - np.asarray(values)
        return {"auc_mean": float(np.mean(values)), "auc_sd": float(np.std(values, ddof=1)), "loss_mean": float(d.mean()),
                "loss_se": float(d.std(ddof=1) / np.sqrt(len(d)))}
    result = {"label": "synthetic", "seeds": [r["seed"] for r in runs], "events_per_sample": 20_000, "pure_events": 200_000,
              "auc_best_function": float(np.mean([r["auc_best_function"] for r in runs])), "contamination": {}, "sweights": {}}
    for key in runs[0]["contamination"]:
        size = key.split("/")[0]
        result["contamination"][key] = summary([r["contamination"][key]["auc"] for r in runs], [r["contamination"][f"{size}/0.0"]["auc"] for r in runs])
    for key in runs[0]["sweights"]:
        result["sweights"][key] = summary([r["sweights"][key] for r in runs], [r["sweights"]["true labels"] for r in runs])
    result["further_seeds"] = [r["seed"] for r in more]
    result["more_features"] = {str(count): {key: summary([r[str(count)]["sweights"][key] for r in more], [r[str(count)]["sweights"]["true labels"] for r in more])
                                            for key in more[0][str(count)]["sweights"]} for count in MORE_FEATURES}
    result["sizes"] = {key: summary([r["sizes"][key] for r in more], [r["sizes"]["3200/0.0"] for r in more]) for key in more[0]["sizes"]}
    result["efficiencies"] = [r["contamination"]["20000/0.1"]["efficiencies"] for r in runs]
    for key in ("negative_fraction", "window_purity", "average_outside_0_1"):
        result[key] = float(np.mean([r[key] for r in runs]))
    result["checks"] = {k: [sum(c[k][0] for c in checks), sum(c[k][1] for c in checks), sum(c[k][2] for c in checks)] for k in checks[0]}
    result["exact"] = json.loads((out / "exact.json").read_text())
    target.write_text(json.dumps(result, indent=1) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("part", choices=["train", "features", "checks", "exact", "merge"])
    ap.add_argument("--index", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--result", type=Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.part == "merge":
        part_merge(a.out, a.result)
    elif a.part == "exact":
        part_exact(a.out)
    else:
        {"train": part_train, "features": part_features, "checks": part_checks}[a.part](a.index, a.out)


if __name__ == "__main__":
    main()

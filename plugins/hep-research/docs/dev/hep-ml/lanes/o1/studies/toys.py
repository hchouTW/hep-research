"""Toy studies of check_training_inputs.py (card rows S3, S5 to S8 and L1 to L11).

  toys.py run OUT_DIR TASK N_TASKS [FRACTION]   toys of this task; one JSON line per toy in OUT_DIR/toys.<TASK>.jsonl
  toys.py judge OUT_DIR                         counts, and the conditions of the card
Toy i of configuration c uses SeedSequence([20261229, c, i]), so the counts do not depend on the number of tasks.
split_test comes from the commit of lane N1 named below, read with git show, because it is not merged yet."""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[6]
SPLIT_TEST_COMMIT = "b8823a69a"
sys.path[:0] = [str(PLUGIN), str(PLUGIN / "skills" / "hep-ml" / "scripts")]
import check_training_inputs as tool  # noqa: E402

BASE_SEED = 20261229
BASE = ("--label-column", "label", "--group-column", "run", "--event-column", "id")


def load_split_test(folder):
    text = subprocess.run(["git", "show", f"{SPLIT_TEST_COMMIT}:plugins/hep-research/skills/hep-ml/scripts/domain_shift_report.py"],
                          cwd=PLUGIN, capture_output=True, text=True, check=True).stdout
    path = Path(folder) / "skills" / "hep-ml" / "scripts" / "domain_shift_report.py"  # it looks for the plugin root above
    path.parent.mkdir(parents=True)
    path.write_text(text)
    spec = importlib.util.spec_from_file_location("domain_shift_report", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["domain_shift_report"] = module
    spec.loader.exec_module(module)


def write(folder, columns, name="events"):
    path = Path(folder) / f"{name}.npz"
    with zipfile.ZipFile(path, "w") as archive:
        for name, values in columns.items():
            with archive.open(f"{name}.npy", "w", force_zip64=True) as entry:
                np.lib.format.write_array(entry, np.asarray(values), allow_pickle=False)
    return str(path)


def examine(folder, columns, *options, tables=()):
    """The report of the tool for a table, or for several."""
    paths = [write(folder, c, f"part{i}") for i, c in enumerate(tables or [columns])]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        tool.main(["--events", *paths, *options])
    return json.loads(out.getvalue())


def short(report):
    permuted = report["checks"]["permuted"]
    return {"status": report["status"],
            "to_check": sorted({v["feature"] for v in report["values_to_check"]}),
            "rules": sorted({f"{f['check']}:{f['rule']}" for f in report["findings"]}),
            "not_run": report["not_run"], "permuted_auc": permuted.get("auc")}


# ---------------------------------------------------------------- tables

def runs_table(rng, n_runs, rows_per_run, offset, classes, separation=1.0, n_features=5):
    """Rows in runs with a common offset per run. classes: the class of every run, or -1 for a run with both classes."""
    run = np.repeat(np.arange(n_runs), rows_per_run)
    label = np.where(classes[run] < 0, rng.integers(0, 2, len(run)), classes[run])
    X = rng.normal(size=(len(run), n_features)) + offset * rng.normal(size=(n_runs, n_features))[run]
    X[:, :2] += separation * label[:, None]
    return {"label": label, "run": run, "id": np.arange(len(run)), **{f"x{j}": X[:, j] for j in range(n_features)}}


def split_by_run(rng, columns):
    runs = int(columns["run"].max()) + 1
    return np.where((rng.permutation(runs) < runs // 2)[columns["run"]], "train", "valid")


def clean_features(rng, folder):
    n = 20000
    peak = np.where(rng.random(n) < 0.3, rng.normal(91.2, 2.5, n), 40 + rng.exponential(40, n))
    columns = {"peak": peak, "peak32": peak.astype("float32"), "tenth": np.round(peak / 0.25) * 0.25, "fiftieth": np.round(peak / 0.05) * 0.05,
               "counts": rng.poisson(1.2, n), "steep": rng.geometric(0.9, n) - 1, "charge": rng.choice([-1, 1], n),
               "flag": rng.random(n) < 0.01, "hits": rng.poisson(300, n), "tail": rng.pareto(1.5, n), "phi": rng.uniform(-3.1416, 3.1416, n)}
    columns = {k: np.asarray(v, dtype="float32" if k == "peak32" else float) for k, v in columns.items()}
    return short(examine(folder, {"label": rng.integers(0, 2, n), **columns}, "--label-column", "label", "--skip",
                         "constant,features,keys,duplicates,permuted,split,source"))


def planted(kind):
    def make(rng, folder):
        columns = runs_table(rng, 60, 50, 0.3, np.full(60, -1))
        if kind == "label-copy":
            columns["extra"] = columns["label"] + rng.normal(0, 0.05, len(columns["label"]))
        elif kind == "simulation-flag":  # class 1 is the simulation; a truth variable that data lack
            columns["extra"] = np.where(columns["label"] == 1, rng.exponential(1.0, len(columns["label"])), 0.0)
        else:  # 10 events a second time, under other ids and in other runs
            rows = rng.choice(3000, 10, replace=False)
            columns = {k: np.concatenate([v, v[rows]]) for k, v in columns.items()}
            columns["id"][3000:] = 10 ** 6 + np.arange(10)
            columns["run"][3000:] = (columns["run"][3000:] + rng.integers(1, 60, 10)) % 60
        return short(examine(folder, columns, *BASE, "--permutations", "20"))
    return make


def one_file_per_process(rng, folder):
    process_of_run = np.repeat([0, 1, 2], 20)
    columns = runs_table(rng, 60, 100, 0.3, (process_of_run == 0).astype(int))
    columns["x2"] += 0.7 * (process_of_run == 1)[columns["run"]]
    columns["process"] = np.array(["signal", "top", "qcd"])[process_of_run][columns["run"]]
    columns["part"] = split_by_run(rng, columns)
    tables = [{k: v[columns["process"] == p] for k, v in columns.items()} for p in ("signal", "top", "qcd")]
    return short(examine(folder, None, *BASE, "--process-column", "process", "--split-column", "part", tables=tables))


def pairs_of_rows(rng, folder):
    columns = runs_table(rng, 2000, 2, 0.5, rng.integers(0, 2, 2000))
    return short(examine(folder, {**columns, "part": split_by_run(rng, columns)}, *BASE, "--split-column", "part"))


def mixture_table(rng):
    return runs_table(rng, 60, 60, 0.5, np.concatenate([np.repeat([0, 1], 15), np.full(30, -1)]))


def mixture(rng, folder):
    columns = mixture_table(rng)
    return short(examine(folder, {**columns, "part": split_by_run(rng, columns)}, *BASE, "--split-column", "part"))


def copies_in_two_folds(rng, folder):
    """A share of the events twice under one id, but in a run of its own; expected AUC 1/2 + q/2 from the design."""
    n, n_twice = 4000, int(rng.integers(100, 2000))
    columns = runs_table(rng, n, 1, 0.0, np.full(n, -1))
    columns = {k: np.concatenate([v, v[:n_twice]]) for k, v in columns.items()}
    columns["run"][n:] = n + np.arange(n_twice)
    report = examine(folder, columns, *BASE, "--skip", "sentinels,constant,features,keys,duplicates,split,source")
    return {**short(report), "expected": 0.5 + 0.5 * 2 * n_twice / (n + n_twice) * 4 / 5}


def permuted_within_groups(rng, folder):
    """Negative control: the labels are permuted within the runs, against the rule."""
    columns = mixture_table(rng)
    kept = tool.permuted_labels

    def within(np, labels, units, generator):
        return labels[np.lexsort((generator.random(len(labels)), columns["run"]))]  # the runs are stored one after the other
    tool.permuted_labels = within
    try:
        return short(examine(folder, columns, *BASE, "--skip", "sentinels,constant,features,keys,duplicates,split,source"))
    finally:
        tool.permuted_labels = kept


def split_toy(kind):
    def make(rng, folder):
        columns = runs_table(rng, 40, 50, 0.3, np.full(40, -1))
        columns["part"] = split_by_run(rng, columns)
        if kind == "by-feature":  # runs with a high mean of one feature went to one split
            mean = np.bincount(columns["run"], columns["x3"]) / 50
            columns["part"] = np.where((mean > np.median(mean))[columns["run"]], "train", "valid")
        options = BASE if kind != "rows-as-groups" else ("--label-column", "label", "--ignore-columns", "run,id")
        return short(examine(folder, columns, *options, "--split-column", "part", "--skip",
                             "sentinels,constant,features,keys,duplicates,permuted,source"))
    return make


def source_toy(kind):
    def make(rng, folder):
        process_of_run = np.repeat([0, 1], 40)
        columns = runs_table(rng, 80, 50, 0.3, process_of_run)
        file = np.tile(np.repeat([0, 1], 20), 2) + 2 * process_of_run
        columns["x4"] += 0.7 * (file == 1)[columns["run"]] * (kind != "clean")
        columns.update(file=file[columns["run"]], process=process_of_run[columns["run"]])
        options = ("--source-column", "file", *(("--process-column", "process") if kind != "no-process" else ("--ignore-columns", "process")))
        return short(examine(folder, columns, *BASE, *options, "--skip", "sentinels,constant,features,keys,duplicates,permuted,split"))
    return make


# ---------------------------------------------------------------- added for review round 1

FEATURES_ONLY = ("--skip", "sentinels,constant,keys,duplicates,permuted,split,source")
CODES = {"charge": ([-1, 1, 2, 6, 8, 26], [.01, .8, .15, .02, .015, .005]), "layer": ([-1, 1, 2, 3, 4], None),
         "mass-points": ([200, 300, 400, 500, 600, 2000], None),
         "particle-codes": ([11, -11, 13, -13, 211, -211, 321, -321, 2212, 1000010020], [.1, .1, .1, .1, .2, .2, .05, .05, .09, .01])}


def codes_and_ratios(rng, folder):
    """The reviewer's four code features and a ratio of counts; the rules found, per feature."""
    n = int(rng.choice([2000, 20000]))
    columns = {k: rng.choice(values, n, p=shares).astype(float) for k, (values, shares) in CODES.items()}
    columns["ratio"] = rng.poisson(5, n) / np.maximum(rng.poisson(8, n), 1)
    report = examine(folder, {"label": rng.integers(0, 2, n), **columns}, "--label-column", "label", "--skip",
                     "constant,features,keys,duplicates,permuted,split,source")
    return {**short(report), "flagged": sorted({f["feature"] for f in report["findings"]})}


def separations(report):
    return {r["feature"]: r["separation"] for r in report["checks"]["features"]["single_feature_auc"] if "separation" in r}


def unrelated_features(rng, folder):
    """No feature knows the label. Runs with offsets, weights of both signs with a heavy tail."""
    n, run = 6000, np.repeat(np.arange(60), 100)
    columns = {"cauchy": rng.standard_cauchy(n), "lognormal": rng.lognormal(0, 3, n),
               "empty_or_not": np.where(rng.random(n) < 0.4, 0, rng.exponential(1, n)), "counts": rng.poisson(1.2, n),
               "codes": rng.choice(CODES["particle-codes"][0], n), "flag": rng.random(n) < 0.01,
               "integers": rng.integers(0, 2000, n), "offset": rng.normal(size=n) + rng.normal(size=60)[run]}
    weight = rng.choice([-1, 1], n, p=[0.2, 0.8]) * rng.lognormal(0, 1, n)
    report = examine(folder, {"label": rng.integers(0, 2, n), "run": run, "w": weight, **{k: np.asarray(v, dtype=float) for k, v in columns.items()}},
                     "--label-column", "label", "--group-column", "run", "--weight-column", "w", *FEATURES_ONLY)
    return {**short(report), "separation": separations(report)}


def two_widths(optimum):
    def make(rng, folder):
        label = rng.integers(0, 2, 20000)
        x = rng.normal(size=20000) * np.where(label == 1, 1, np.tan(np.pi / 2 * optimum))
        report = examine(folder, {"label": label, "x": x}, "--label-column", "label", *FEATURES_ONLY)
        return {**short(report), "separation": separations(report), "auc": report["checks"]["features"]["single_feature_auc"][0]["auc"]}
    return make


def example_of_the_review(kind):
    def make(rng, folder):
        n = 6000
        label = rng.integers(0, 2, n)
        planted = (np.where(label == 1, rng.choice([-11, 11], n), rng.choice([-211, 211], n)) if kind == "code" else
                   np.where(label == 1, rng.normal(0, 0.01, n), rng.choice([-1, 1], n) * rng.normal(5, 0.01, n)))
        columns = {"label": label, "id": np.arange(n), "x0": rng.normal(size=n) + 0.5 * label, "x1": rng.normal(size=n), "planted": planted}
        return short(examine(folder, columns, "--label-column", "label", "--event-column", "id", "--permutations", "20"))
    return make


def small_class(rng, folder):
    """500 features in one toy: 16 rows of one class among 400, no relation to the label. The separations at and above three values."""
    label, fold = np.zeros(400), rng.permutation(400) % 5
    label[rng.permutation(400)[:16]] = 1
    found = [tool.separation(np, tool.value_bins(np, rng.normal(size=400)), label == 1, np.ones(400), fold, 5) for _ in range(500)]
    return {"status": "ok", "rules": [], "tested": len(found), "above": {str(a): sum(f >= a for f in found) for a in (0.7, 0.8, 0.9)}}


def copies_under_other_ids(shift):
    def make(rng, folder):
        n, n_twice = 4000, int(rng.integers(100, 2000))
        columns = runs_table(rng, n, 1, 0.0, np.full(n, -1))
        columns = {k: np.concatenate([v, v[:n_twice]]) for k, v in columns.items()}
        columns["run"][n:] = columns["id"][n:] = n + np.arange(n_twice)
        for name in ("x0", "x1", "x2", "x3", "x4"):
            columns[name][n:] += shift
        return short(examine(folder, columns, *BASE))
    return make


# ---------------------------------------------------------------- added for review round 2

SENTINELS_ONLY = ("--label-column", "label", "--skip", "constant,features,keys,duplicates,permuted,split,source")
MEANS = ((5, 8), (3, 5), (8, 5), (10, 12), (20, 30), (30, 50), (3, 20), (50, 60))


def values_by_feature(report):
    """{feature: [values that are findings, values in values_to_check]}"""
    out = {}
    for place, records in enumerate((report["findings"], report["values_to_check"])):
        for r in records:
            out.setdefault(r["feature"], [[], []])[place].append(r["value"])
    return out


def planted_defaults(rng, folder):
    """1 to 8 values at 2% or 5% of the rows each, inside or outside the range of a normal or a positive feature; and
    defaults that a rule may let through. Per feature: is every planted value a finding, and is every one at least listed?"""
    n = 20000
    columns, planted = {}, {}

    def put(name, column, codes, share):
        column = np.array(column, dtype=float)
        rows = rng.permutation(n)
        for i, code in enumerate(codes):
            column[rows[round(i * share * n):round((i + 1) * share * n)]] = code
        columns[name], planted[name] = column, {float(c) for c in codes}
    for number in range(1, 9):
        for share in (0.02, 0.05):
            tail = f"{number}-at-{share}"
            put(f"normal-inside-{tail}", rng.normal(0, 100, n), rng.choice(np.arange(-150, 151), number, replace=False), share)
            put(f"normal-outside-{tail}", rng.normal(0, 100, n), [-600 - 10 * i for i in range(number)], share)
            put(f"positive-inside-{tail}", rng.exponential(50, n), rng.choice(np.arange(1, 101), number, replace=False), share)
            put(f"positive-outside-{tail}", rng.exponential(50, n), [-1 - i for i in range(number)], share)
    for share in (0.02, 0.1):
        put(f"count-from-1-at-{share}", 1 + rng.poisson(2, n), [-1], share)
        put(f"many-counts-at-{share}", rng.poisson(300, n), [250], share)
        put(f"ratio-zero-at-{share}", rng.poisson(20, n) / np.maximum(rng.poisson(30, n), 1), [0], share)
        put(f"ratio-negative-at-{share}", rng.poisson(20, n) / np.maximum(rng.poisson(30, n), 1), [-5], share)
    found = values_by_feature(examine(folder, {"label": rng.integers(0, 2, n), **columns}, *SENTINELS_ONLY))
    result = {}
    for name, codes in planted.items():
        findings, listed = (set(v) for v in found.get(name, [[], []]))
        result[name] = [codes <= findings, codes <= findings | listed]
    return {"status": "failed", "rules": [], "planted": result}


def ratios(rng, folder):
    """Ratios of Poisson counts and the fraction of hits used, no default: findings and listed values per setting."""
    out = {}
    for n in (2000, 20000):
        columns = {f"{a}/{b}": rng.poisson(a, n) / np.maximum(rng.poisson(b, n), 1) for a, b in MEANS}
        hits = rng.integers(5, 40, n)
        columns["hits-used"] = rng.binomial(hits, 0.9) / hits
        found = values_by_feature(examine(folder, {"label": rng.integers(0, 2, n), **columns}, *SENTINELS_ONLY))
        out.update({f"{name}, {n} rows": [len(v) for v in found.get(name, [[], []])] for name in columns})
    return {"status": "failed", "rules": [], "ratios": out}


def few_groups(rng, folder):
    """Ten run offsets that know nothing of the class, in runs of one class or with 1 of 200 rows of the other."""
    out = {}
    for runs in (8, 12, 20, 40):
        for other in (0, 1):
            run = np.repeat(np.arange(runs), 200)
            label = np.where(np.arange(len(run)) % 200 < other, 1 - run % 2, run % 2)
            X = rng.normal(size=(runs, 10))[run] + 0.02 * rng.normal(size=(len(run), 10))
            report = examine(folder, {"label": label, "run": run, **{f"x{j}": X[:, j] for j in range(10)}},
                             "--label-column", "label", "--group-column", "run", *FEATURES_ONLY)
            copied = {"label": label, "run": run, "x": label + 0.1 * rng.normal(size=len(run)), "y": X[:, 0]}
            power = examine(folder, copied, "--label-column", "label", "--group-column", "run", *FEATURES_ONLY)
            out[f"{runs} runs, {other} of 200 rows of the other class"] = [
                bool(report["findings"]), any(f["feature"] == "x" for f in power["findings"]),
                any(f["feature"] == "x" for f in power["findings"] + power["checks"]["features"]["may_be_chance"])]
    return {"status": "ok", "rules": [], "groups": out}


# number, toys, function
CONFIGURATIONS = {
    "clean-features": (0, 200, clean_features), "label-copy": (1, 100, planted("label-copy")),
    "simulation-flag": (2, 100, planted("simulation-flag")), "duplicated-events": (3, 100, planted("duplicated-events")),
    "one-file-per-process": (4, 400, one_file_per_process), "pairs-of-rows": (5, 400, pairs_of_rows), "mixture": (6, 400, mixture),
    "copies-in-two-folds": (7, 40, copies_in_two_folds), "permuted-within-groups": (8, 100, permuted_within_groups),
    "split-by-run": (9, 400, split_toy("by-run")), "split-by-feature": (10, 100, split_toy("by-feature")),
    "split-rows-as-groups": (11, 100, split_toy("rows-as-groups")), "source-clean": (12, 400, source_toy("clean")),
    "codes-and-ratios": (15, 60, codes_and_ratios), "codes-and-ratios-again": (24, 300, codes_and_ratios),
    "unrelated-features": (16, 300, unrelated_features),
    "two-widths-0.985": (17, 100, two_widths(0.985)), "two-widths-0.995": (18, 100, two_widths(0.995)),
    "review-code": (19, 100, example_of_the_review("code")), "review-continuous": (20, 100, example_of_the_review("continuous")),
    "small-class": (21, 40, small_class), "copies-under-other-ids": (22, 40, copies_under_other_ids(0.0)),
    "shifted-copies": (23, 40, copies_under_other_ids(1e-9)),
    "planted-defaults": (25, 100, planted_defaults), "ratios": (26, 100, ratios), "few-groups": (27, 100, few_groups),
    "source-shifted": (13, 100, source_toy("shifted")), "source-no-process": (14, 100, source_toy("no-process")),
}


def run(out_dir, task, n_tasks, fraction=1.0):
    toys = [(name, i) for name, (_, n, _) in CONFIGURATIONS.items() for i in range(max(1, round(n * fraction)))]
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder, open(Path(out_dir) / f"toys.{task}.jsonl", "w") as handle:
        load_split_test(folder)
        for name, i in toys[task::n_tasks]:
            number, _, make = CONFIGURATIONS[name]
            rng = np.random.default_rng(np.random.SeedSequence([BASE_SEED, number, i]))
            handle.write(json.dumps({"configuration": name, "toy": i, **make(rng, folder)}) + "\n")


def judge(out_dir):
    records = {name: [] for name in CONFIGURATIONS}
    for path in sorted(Path(out_dir).glob("toys.*.jsonl")):
        for line in path.read_text().splitlines():
            record = json.loads(line)
            records[record["configuration"]].append(record)

    def share(name, holds):
        return sum(map(holds, records[name])), len(records[name])

    def at_most(name, limit, holds=lambda r: r["status"] != "ok"):
        k, n = share(name, holds)
        return {"count": k, "toys": n, "limit": limit, "met": n > 0 and k <= limit * n}

    def at_least(name, limit, rule):
        k, n = share(name, lambda r: rule in r["rules"])
        return {"count": k, "toys": n, "at_least": limit, "met": n > 0 and k >= limit * n}
    rows = {"S3 clean features": at_most("clean-features", 0),
            "L1 label copy": at_least("label-copy", 1, "features:implausibly-strong"),
            "L1 simulation flag": at_least("simulation-flag", 1, "constant:class-only"),
            "L1 duplicated events": at_least("duplicated-events", 1, "duplicates:equal-features-under-different-events")}
    for name in ("one-file-per-process", "pairs-of-rows", "mixture"):
        rows[f"L2 {name}"] = at_most(name, 0.10)
        rows[f"L2 {name}, permuted labels"] = at_most(name, 0.01, lambda r: any(x.startswith("permuted") for x in r["rules"]))
        rows[f"L2 {name}, checks without a test"] = at_most(name, 0, lambda r: any(x.split(":")[0] not in ("permuted", "split", "source")
                                                                                 for x in r["rules"]))
    off = [r["permuted_auc"] - r["expected"] for r in records["copies-in-two-folds"]]
    rows["L3 closed form"] = {"mean_difference": float(np.mean(off)), "rms": float(np.std(off)), "largest": float(np.max(np.abs(off))),
                              "met": abs(float(np.mean(off))) <= 0.01}
    control = float(np.mean([r["permuted_auc"] for r in records["permuted-within-groups"]]))
    rows["L4 permuted within groups"] = {"mean_auc": control, "met": control > 0.52}
    rows["L5 split by run"] = at_most("split-by-run", 0.10)
    rows["L5 split by a feature"] = at_least("split-by-feature", 0.95, "split:split-recognized-from-features")
    rows["L5 rows as groups (reported)"] = at_most("split-rows-as-groups", 1)
    rows["L6 clean sources"] = at_most("source-clean", 0.10)
    rows["L6 shifted source"] = at_least("source-shifted", 0.95, "source:source-recognized-from-features")
    rows["L6 no declared process"] = at_most("source-no-process", 0)
    for name in CODES:
        rows[f"S5 {name}"] = at_most("codes-and-ratios", 0, lambda r: name in r["flagged"])
    rows["S6 ratio of counts"] = at_most("codes-and-ratios", 0.05, lambda r: "ratio" in r["flagged"])
    rows["S6 ratio of counts, unused tables"] = at_most("codes-and-ratios-again", 0.05, lambda r: "ratio" in r["flagged"])
    rows["S5 codes, unused tables"] = at_most("codes-and-ratios-again", 0, lambda r: bool(set(CODES) & set(r["flagged"])))
    other = records["copies-under-other-ids"]
    off = float(np.mean([r["permuted_auc"] for r in other])) - 0.5
    rows["L3b copies under other ids, permuted labels"] = {"mean_difference": off, "met": abs(off) <= 0.01}
    rows["L3b copies under other ids"] = at_least("copies-under-other-ids", 1, "duplicates:equal-features-under-different-events")
    rows["L3b shifted copies, found by no check"] = at_most("shifted-copies", 0)
    rows["L7 unrelated features"] = at_most("unrelated-features", 0)
    for feature in records["unrelated-features"][0]["separation"]:
        values = [r["separation"][feature] for r in records["unrelated-features"]]
        rows[f"L7 mean separation, {feature}"] = {"mean_difference": float(np.mean(values)) - 0.5, "largest": max(values),
                                                  "se": float(np.std(values, ddof=1) / len(values) ** 0.5),
                                                  "met": abs(float(np.mean(values)) - 0.5) <= 0.003}
    rule = "features:separates-without-order"
    for optimum in (0.985, 0.995):
        found = records[f"two-widths-{optimum}"]
        off = float(np.mean([r["separation"]["x"] for r in found])) - optimum
        rows[f"L8 mean separation at {optimum}"] = {"mean_difference": off, "mean_rank_auc": float(np.mean([r["auc"] for r in found])),
                                                    "met": abs(off) <= 0.003}
    rows["L8 flagged at 0.985"] = at_most("two-widths-0.985", 0.05, lambda r: rule in r["rules"])
    rows["L8 flagged at 0.995"] = at_least("two-widths-0.995", 0.95, rule)
    for kind in ("code", "continuous"):
        rows[f"L9 {kind}"] = at_least(f"review-{kind}", 1, rule)
    for a in ("0.7", "0.8", "0.9"):
        tested, above = (sum(r[k] if k == "tested" else r[k][a] for r in records["small-class"]) for k in ("tested", "above"))
        bound = tool.chance_bound(float(a), 16)
        rows[f"L10 separation of at least {a} by chance"] = {"share": above / tested, "tested": tested, "bound": bound,
                                                              "met": above / tested <= bound}
    for name in records["planted-defaults"][0]["planted"]:
        found, listed = (float(np.mean([r["planted"][name][i] for r in records["planted-defaults"]])) for i in (0, 1))
        let_through = name.startswith(("count-from-1", "many-counts", "ratio-zero"))
        rows[f"S7 {name}"] = {"all_values_found": found, "all_found_or_listed": listed, "met": listed == 1 if let_through else found >= 0.95}
    for name in records["ratios"][0]["ratios"]:
        flagged, listed = (float(np.mean([r["ratios"][name][i] > 0 for r in records["ratios"]])) for i in (0, 1))
        rows[f"S8 {name}"] = {"with_a_finding": flagged, "with_a_listed_value": listed, "met": flagged <= 0.05}
    for name in records["few-groups"][0]["groups"]:
        flagged, copy_found, copy_named = (float(np.mean([r["groups"][name][i] for r in records["few-groups"]])) for i in (0, 1, 2))
        rows[f"L11 {name}"] = {"with_a_finding": flagged, "copy_found": copy_found, "copy_found_or_named": copy_named,
                               "met": flagged <= 0.01 and copy_named == 1 and (copy_found == 1 or not name.startswith("40"))}
    clean = [r for name in ("clean-features", "one-file-per-process", "pairs-of-rows", "mixture") for r in records[name]]
    rows["S3, L2 clean tables with a listed value (reported)"] = {"count": sum(bool(r["to_check"]) for r in clean), "toys": len(clean),
                                                                 "features": sorted({f for r in clean for f in r["to_check"]}), "met": True}
    mean_auc = {n: float(np.mean([r["permuted_auc"] for r in records[n]])) for n in ("one-file-per-process", "pairs-of-rows", "mixture")}
    print(json.dumps({"all_met": all(r["met"] for r in rows.values()), "rows": rows, "mean_permuted_auc_of_clean_tables": mean_auc}, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), *map(float, sys.argv[5:]))
    else:
        judge(sys.argv[2])

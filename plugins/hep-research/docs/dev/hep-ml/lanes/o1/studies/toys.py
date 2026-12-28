"""Toy studies of check_training_inputs.py (card rows S3 and L1 to L6).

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


def examine(folder, columns, *options):
    """The report of the tool for a table."""
    path = Path(folder) / "events.npz"
    with zipfile.ZipFile(path, "w") as archive:
        for name, values in columns.items():
            with archive.open(f"{name}.npy", "w", force_zip64=True) as entry:
                np.lib.format.write_array(entry, np.asarray(values), allow_pickle=False)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        tool.main(["--events", str(path), *options])
    return json.loads(out.getvalue())


def short(report):
    permuted = report["checks"]["permuted"]
    return {"status": report["status"], "rules": sorted({f"{f['check']}:{f['rule']}" for f in report["findings"]}),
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
    columns["process"] = columns["file"] = np.array(["signal", "top", "qcd"])[process_of_run][columns["run"]]
    return short(examine(folder, {**columns, "part": split_by_run(rng, columns)}, *BASE, "--process-column", "process", "--source-column",
                         "file", "--split-column", "part"))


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


# number, toys, function
CONFIGURATIONS = {
    "clean-features": (0, 200, clean_features), "label-copy": (1, 100, planted("label-copy")),
    "simulation-flag": (2, 100, planted("simulation-flag")), "duplicated-events": (3, 100, planted("duplicated-events")),
    "one-file-per-process": (4, 400, one_file_per_process), "pairs-of-rows": (5, 400, pairs_of_rows), "mixture": (6, 400, mixture),
    "copies-in-two-folds": (7, 40, copies_in_two_folds), "permuted-within-groups": (8, 100, permuted_within_groups),
    "split-by-run": (9, 400, split_toy("by-run")), "split-by-feature": (10, 100, split_toy("by-feature")),
    "split-rows-as-groups": (11, 100, split_toy("rows-as-groups")), "source-clean": (12, 400, source_toy("clean")),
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
    mean_auc = {n: float(np.mean([r["permuted_auc"] for r in records[n]])) for n in ("one-file-per-process", "pairs-of-rows", "mixture")}
    print(json.dumps({"all_met": all(r["met"] for r in rows.values()), "rows": rows, "mean_permuted_auc_of_clean_tables": mean_auc}, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), *map(float, sys.argv[5:]))
    else:
        judge(sys.argv[2])

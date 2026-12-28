"""Compares train_bdt.py of two source trees byte for byte: exit code, stdout, stderr and every output file. SYNTHETIC data.

Usage: compare_outputs.py PARENT CHANGED REPORT.json [--jobs N] [--only TEXT] [--variants] [--repeat-parent]

PARENT and CHANGED are plugin roots. Both programs get the same command line and the same output folder, one after the
other, so no path has to be normalized. Of a traceback only the last line is compared (the line numbers of the source
move). --repeat-parent runs the parent twice, to show what differs between two runs of the same program. --variants makes
small deliberate changes in copies of CHANGED; every one must be found. Exit 0 when everything is as expected.
"""
import argparse
import contextlib
import importlib.util
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

SCRIPT = "skills/hep-ml/scripts/train_bdt.py"
WRITER = "skills/hep-ml/scripts/write_ml_artifact.py"
BASE_CONFIG = {"features": ["f0", "f1", "f2"], "label": "label", "weight": "w", "event_number": "event", "folds": 3,
               "backend": "xgboost", "objective": "auc",
               "hyperparameters": {"max_depth": [2, 3], "learning_rate": [0.2], "n_estimators": [15]}}
HIDDEN = "raise ImportError('hidden')\n"


def events(rows=600, seed=1):
    rng = np.random.default_rng(seed)
    label = (rng.random(rows) < 0.45).astype(int)
    f = rng.normal(size=(rows, 3))
    f[:, 0] += label
    f[:, 1] += 0.4 * label
    weight = rng.uniform(0.2, 2.0, rows)
    table = {"f0": f[:, 0], "f1": f[:, 1], "f2": f[:, 2], "label": label, "w": weight,
             "signed": np.where(rng.random(rows) < 0.12, -0.5, 1.0) * weight, "event": np.arange(rows) + 1000,
             "run": 1 + np.arange(rows) // 60, "mass": rng.gamma(4.0, 20.0, rows) + 10 * label,
             "energy": 5 + 2 * f[:, 0] + f[:, 1] + rng.normal(size=rows) * 0.3, "row": np.arange(rows)[::-1] + 5}
    table["gappy"] = np.where(rng.random(rows) < 0.2, -999.0, f[:, 1])
    table["coarse"] = np.round(f[:, 1])
    table["period"] = np.array([f"P{r:03d}" for r in table["run"]])
    table["whole"] = table["event"].astype(float)
    table["flag"] = np.arange(rows) % 7 > 2
    table["huge"] = 2 ** 53 + np.arange(rows)
    table["flat"] = np.ones(rows)
    table["rare"] = np.where(label == 1, 1e-5, 1.0) * weight
    table["words"] = np.array(["x1"] * rows)
    table["endless"] = np.where(np.arange(rows) == 3, np.inf, weight)
    table["zero"] = np.zeros(rows)
    table["one_run"] = np.ones(rows, dtype=int)
    table["fraction"] = table["event"] + 0.5
    return table


def write_table(table, path):
    if path.suffix == ".npz":
        np.savez(path, **table)
    elif path.suffix == ".parquet":
        import pyarrow as pa
        import pyarrow.parquet as pq
        pq.write_table(pa.table(table), path)
    elif path.suffix == ".root":
        import uproot
        with uproot.recreate(path) as out:
            out["events"] = {k: v for k, v in table.items() if v.dtype.kind in "fi"}
    elif path.suffix == ".csv":
        path.write_text(",".join(table) + "\n" + "".join(",".join(map(str, r)) + "\n" for r in zip(
            *(v.tolist() for v in table.values()))), encoding="utf-8")
    else:
        path.write_text("no table", encoding="utf-8")


def all_cases():
    """name -> (policy, input suffix, configuration, more): the product first, then one option at a time."""
    cases = {}

    def case(name, policy="reject", suffix=".npz", hidden=None, before=None, arguments=(), drop=(), columns=None, **config):
        cfg = {k: v for k, v in {**BASE_CONFIG, **config}.items() if k not in drop}
        cases[name] = {"policy": policy, "suffix": suffix, "config": cfg, "hidden": hidden, "before": before,
                       "arguments": list(arguments), "columns": columns or {}}
    regression = {"task": "regression", "objective": "rmse", "label": "energy"}
    signed = {"weight": "signed"}
    for backend in ("xgboost", "sklearn"):
        b = {"backend": backend}
        for kind, more in (("classification", {"working_point_efficiencies": [0.3, 0.9], "mass_column": "mass"}),
                           ("regression", regression)):
            for policy in ("reject", "abs-train-signed-eval", "drop"):
                for weights in ({}, signed):
                    for stop in (0, 3):
                        case(f"{backend} {kind} {policy} {'signed' if weights else 'positive'} stop{stop}", policy,
                             **{**b, **more, **weights, "early_stopping_rounds": stop})
        for suffix in (".csv", ".parquet", ".root"):
            case(f"{backend} file {suffix}", "drop", suffix, **b, **signed, tree="events")
        options = {
            "asimov": {"objective": "asimov"}, "asimov scaled with floor": {"objective": "asimov", "asimov_scale": 0.01,
                                                                           "asimov_min_background_neff": 20},
            "asimov floor too high": {"objective": "asimov", "asimov_min_background_neff": 1e6},
            "equal-sum": {"class_balancing": "equal-sum"}, "scale none": {"training_weight_scale": "none"},
            "equal-sum scale none": {"class_balancing": "equal-sum", "training_weight_scale": "none"},
            "light class": {"weight": "rare"}, "light class balanced": {"weight": "rare", "class_balancing": "equal-sum"},
            "ubj": {"model_format": "ubj"}, "approx": {"tree_method": "approx"}, "sculpting at the median": {"mass_column": "mass"},
            "sculpting bins": {"mass_column": "mass", "mass_bins": 5}, "missing values": {
                "features": ["f0", "gappy"], "missing_values": {"gappy": -999.0}, "units": {"f0": "GeV"}},
            "sentinel inside the range": {"features": ["f0", "coarse"], "missing_values": {"coarse": 0.0}},
            "stop on a noisy loss": {"early_stopping_rounds": 2, "weight": "w", "hyperparameters": {
                "max_depth": [3], "learning_rate": [0.05, 0.6, 0.9], "n_estimators": [40]}},
            "many working points": {"working_point_efficiencies": [i / 40 for i in range(1, 41)], "mass_column": "mass"},
            "id column": {"id": "row"}, "two keys": {"event_number": ["run", "event"]}, "text keys": {
                "event_number": ["period", "event"]}, "one text key": {"event_number": "period", "folds": 2},
            "float key": {"event_number": "whole"}, "large key": {"event_number": "huge", "folds": 4},
            "fraction key": {"event_number": "fraction"}, "grid": {"seed": 5, "n_threads": 2, "hyperparameters": {
                "max_depth": [2, 4], "learning_rate": [0.1, 0.4], "n_estimators": [5, 12], "min_child_weight": [2, 6],
                "subsample": [0.8], "reg_lambda": [0.5]}},
            "defaults of the backend": {"hyperparameters": {"n_estimators": [6]}}, "signal label": {"signal_label": 0},
            "validation part": {"validation_fraction": 0.4, "early_stopping_rounds": 2}, "extra key": {"comment": "none"},
            "seed is no number": {"seed": "x"}, "threads is no number": {"n_threads": "x"},
            "constant features": {"features": ["flat"]}, "zero weights": {"weight": "zero"}, "infinite weight": {
                "weight": "endless"}, "one group": {"event_number": "one_run"}, "flag key": {"event_number": "flag"},
            "flag and event key": {"event_number": ["flag", "event"]}, "no usable validation": {"validation_fraction": 1e-6}}
        for name, config in options.items():
            case(f"{backend} {name}", **{**b, **config})
            if name in ("two keys", "text keys", "float key", "missing values", "flag key"):
                case(f"{backend} {name} csv", suffix=".csv", **{**b, **config})
        for name, config in (("equal-sum", {"class_balancing": "equal-sum"}), ("scale none", {"training_weight_scale": "none"}),
                             ("asimov", {"objective": "asimov"})):
            for policy in ("abs-train-signed-eval", "drop"):
                case(f"{backend} {name} {policy}", policy, **{**b, **signed, **config})
        case(f"{backend} regression options", "drop", **{**b, **signed, **regression, "missing_values": {"gappy": -999.0},
                                                      "features": ["f0", "gappy"], "event_number": ["run", "event"]})
        case(f"{backend} regression constant features", **{**b, **regression, "features": ["flat"]})
        case(f"{backend} regression zero weights", **{**b, **regression, "weight": "zero"})
        case(f"{backend} failed after an earlier run", before=b, **{**b, "features": ["flat"]})
        case(f"{backend} refused after an earlier run", before=b, **{**b, "validation_fraction": 1e-6})
        case(f"{backend} good after an earlier run", before=b, **{**b, "folds": 2})
        for key in ("seed", "n_threads"):
            case(f"{backend} {key} is no number after an earlier run", before=b, **{**b, key: "x"})
        case(f"{backend} labels", arguments=["--label", "synthetic", "--label", "preliminary", "--status", "synthetic"], **b)
        case(f"{backend} hidden", hidden=[backend], **b)
    for name in ("numpy", "pyarrow", "uproot"):
        case(f"hidden {name}", hidden=[name], suffix={"pyarrow": ".parquet", "uproot": ".root"}.get(name, ".npz"), tree="events")
    for name, config in FAULTS.items():
        case(f"fault {name}", **config)
    for name in ("features", "folds", "objective"):
        case(f"without {name}", drop=(name,))
    case("no tree", suffix=".root")
    case("unknown suffix", suffix=".txt")
    case("unknown policy", policy="maybe")
    case("no policy", policy=None)
    case("short key column", columns={"event": np.arange(20)})
    case("one class", columns={"label": np.ones(600, dtype=int)})
    case("few rows", folds=400)
    case("group per class", columns={"event": events()["label"]}, folds=2)
    return cases


# each is refused; tried alone and in pairs, because a changed order of the checks shows only when two faults meet
FAULTS = {
    "backend": {"backend": "forest"}, "task": {"task": "ranking"}, "objective": {"objective": "accuracy"},
    "regression with auc": {"task": "regression"}, "regression with mass": {"task": "regression", "objective": "rmse",
                                                                           "mass_column": "mass"},
    "regression balanced": {"task": "regression", "objective": "rmse", "class_balancing": "equal-sum"},
    "floor": {"asimov_min_background_neff": -1}, "floor without asimov": {"asimov_min_background_neff": 5},
    "balancing": {"class_balancing": "some"}, "scale": {"training_weight_scale": "some"}, "mass bins": {"mass_bins": 1},
    "folds": {"folds": 1}, "folds type": {"folds": True}, "features": {"features": []}, "features type": {"features": "f0"},
    "hyperparameters": {"hyperparameters": {}}, "unknown hyperparameter": {"hyperparameters": {"gamma": [1]}},
    "validation fraction": {"validation_fraction": 1.0}, "format": {"model_format": "pickle"},
    "mass as feature": {"mass_column": "f0"}, "efficiency": {"working_point_efficiencies": [1.2]}}
TABLE_FAULTS = {
    "feature absent": {"features": ["f0", "nowhere"]}, "weight absent": {"weight": "nowhere"}, "label absent": {"label": "none"},
    "id absent": {"id": "no_id"}, "mass absent": {"mass_column": "no_mass"}, "key absent": {"event_number": ["run", "no_key"]},
    "id repeated": {"id": "run"}, "feature is text": {"features": ["f0", "words"]}, "weight is text": {"weight": "words"},
    "mass is text": {"mass_column": "words"}, "infinite weight": {"weight": "endless"}, "one class": {"signal_label": 9},
    "negative weight": {"weight": "signed"}, "rows": {"folds": 500}, "one group": {"event_number": "one_run"},
    "few validation events": {"validation_fraction": 1e-6}, "zero weights": {"weight": "zero"},
    "balanced zero weights": {"weight": "zero", "class_balancing": "equal-sum"}, "constant": {"features": ["flat"]},
    "regression": {"task": "regression", "objective": "rmse", "label": "words"}}


def snapshot(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()} if folder.exists() else {}


def run_program(root, folder, case, config_file="config.json"):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "COLUMNS": "100"}
    if case["hidden"]:
        env["PYTHONPATH"] = str(folder / "hidden")
    policy = [] if case["policy"] is None else ["--negative-weights", case["policy"]]
    done = subprocess.run([sys.executable, "-B", str(root / SCRIPT), "--data", str(folder / f"events{case['suffix']}"), "--config",
                           str(folder / config_file), *policy, "--out-dir", str(folder / "out"), *case["arguments"]],
                          capture_output=True, env=env, cwd=folder, timeout=900)
    err = done.stderr
    if b"Traceback (most recent call last)" in err:
        err = b"traceback: " + err.strip().splitlines()[-1]
    return {"exit code": str(done.returncode).encode(), "stdout": done.stdout, "stderr": err.replace(str(root).encode(), b"<tree>")}


def one_state(root, folder, case):
    shutil.rmtree(folder / "out", ignore_errors=True)
    if case["before"] is not None:
        run_program(root, folder, case, "before.json")
    result = run_program(root, folder, case)
    if result["exit code"] == b"0":  # the ml-artifact of the run, written by the writer of the same tree
        artifact = folder / "artifact.json"
        artifact.unlink(missing_ok=True)
        written = subprocess.run([sys.executable, "-B", str(root / WRITER), "--run-summary", str(folder / "out/run_summary.json"),
                                  "--output-semantics", "regression-value" if case["config"].get("task") == "regression" else "score",
                                  "--status", "synthetic", "--created", "2026-12-28", "--out", str(artifact)],
                                 capture_output=True, cwd=folder, timeout=900)
        result.update({"writer output": written.stdout, "artifact": artifact.read_bytes() if artifact.exists() else b"none"})
    return {**result, **{f"file {k}": v for k, v in snapshot(folder / "out").items()}}


def differences(first, second):
    out = []
    for k in sorted(set(first) | set(second)):
        a, b = first.get(k), second.get(k)
        if a != b:
            at = next((i for i, (p, q) in enumerate(zip(a or b"", b or b"")) if p != q), min(len(a or b""), len(b or b"")))
            out.append({"where": k, "first": repr((a or b"<absent>")[max(0, at - 60):at + 60]), "second": repr((b or b"<absent>")[max(0, at - 60):at + 60])})
    return out


def compare(first, second, cases, jobs):
    """case name -> what differs, how many output files there were, and the exit code."""
    with tempfile.TemporaryDirectory() as top:
        def work(item):
            number, (name, case) = item
            folder = Path(top, str(number))
            folder.mkdir()
            write_table({**events(), **case["columns"]}, folder / f"events{case['suffix']}")
            (folder / "config.json").write_text(json.dumps(case["config"]))
            (folder / "before.json").write_text(json.dumps({**BASE_CONFIG, **(case["before"] or {})}))
            for module in case["hidden"] or []:
                (folder / "hidden").mkdir(exist_ok=True)
                (folder / "hidden" / f"{module}.py").write_text(HIDDEN)
            a, b = one_state(first, folder, case), one_state(second, folder, case)
            shutil.rmtree(folder)
            return name, {"exit_code": int(a["exit code"]), "files": sum(k.startswith("file ") for k in a),
                          "artifact": a.get("artifact", b"none") != b"none", "differences": differences(a, b)}
        with ThreadPoolExecutor(jobs) as pool:
            return dict(pool.map(work, enumerate(cases.items())))


def load(root, name):
    spec = importlib.util.spec_from_file_location(name, root / SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def call(module, arguments):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = module.main(arguments)
        except Exception as exc:  # a traceback of the parent must stay the same error
            code = f"{type(exc).__name__}: {exc}"
    return code, out.getvalue()


def compare_fault_pairs(first, second):
    """Every single fault and every pair, in one process: configuration faults, then faults of the table."""
    programs, rows, codes = (load(first, "parent_program"), load(second, "changed_program")), [], {}
    with tempfile.TemporaryDirectory() as top:
        folder = Path(top)
        write_table(events(), folder / "events.npz")
        for group in (FAULTS, TABLE_FAULTS):
            for size in (1, 2):
                for names in itertools.combinations(group, size):
                    for order in itertools.permutations(names):
                        config = {**BASE_CONFIG, "backend": "sklearn", "hyperparameters": {"max_depth": [2], "n_estimators": [3]}}
                        for name in order:
                            config.update(group[name])
                        (folder / "config.json").write_text(json.dumps(config))
                        seen = []
                        for program in programs:
                            shutil.rmtree(folder / "out", ignore_errors=True)
                            code, text = call(program, ["--data", str(folder / "events.npz"), "--config", str(folder / "config.json"),
                                                        "--negative-weights", "reject", "--out-dir", str(folder / "out")])
                            seen.append({"exit code": str(code).encode(), "stdout": text.encode(), **snapshot(folder / "out")})
                        rows.append({"faults": order, "differences": differences(*seen)})
                        codes[seen[0]["exit code"].decode()[:60]] = codes.get(seen[0]["exit code"].decode()[:60], 0) + 1
    return {"combinations": len(rows), "exit_codes": codes, "different": [r for r in rows if r["differences"]]}


# file, text, changed text: every module, and results as well as wording and order
VARIANTS = (
    ("bdt_inputs.py", "x[x[:, j] == float(", "x[x[:, j] <= float("),
    ("bdt_inputs.py", '"non-finite event weight"', '"a non-finite event weight"'),
    ("bdt_folds.py", 'json.dumps(manifest, indent=1)', 'json.dumps(manifest, indent=2)'),
    ("bdt_weights.py", "wk = wk * np.where(y == 1, factors", "wk = wk * np.where(y == 0, factors"),
    ("bdt_weights.py", ".astype(np.float32).astype(float), mean", ".astype(float), mean"),
    ("bdt_backends.py", 'int(hp.get("min_child_weight", 20))', 'int(hp.get("min_child_weight", 19))'),
    ("bdt_backends.py", "if since >= es:", "if since > es:"),
    ("bdt_evaluation.py", "float(target) - 1e-12", "float(target) + 1e-3"),
    ("bdt_evaluation.py", "np.abs(ratio - med) > 5 * res", "np.abs(ratio - med) > 3 * res"),
    ("bdt_backends.py", '"device": "cpu", "precision": "fp32"', '"precision": "fp32", "device": "cpu"'),
    ("bdt_records.py", "repr(weight), repr(score)", "repr(weight), repr(round(score, 15))"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parent", type=Path)
    ap.add_argument("changed", type=Path)
    ap.add_argument("report", type=Path)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", default="")
    ap.add_argument("--variants", action="store_true")
    ap.add_argument("--repeat-parent", action="store_true")
    args = ap.parse_args()
    os.environ.update({k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")})
    parent, changed = args.parent.resolve(), args.changed.resolve()
    cases = {k: v for k, v in all_cases().items() if args.only in k}
    report = {"runs": compare(parent, changed, cases, args.jobs)}
    good = not any(r["differences"] for r in report["runs"].values())
    if args.repeat_parent:
        again = compare(parent, parent, cases, args.jobs)
        report["parent_twice_differs"] = {k: v["differences"] for k, v in again.items() if v["differences"]}
        good &= not report["parent_twice_differs"]
    if not args.only:
        report["fault_pairs"] = compare_fault_pairs(parent, changed)
        good &= not report["fault_pairs"]["different"]
    if args.variants:
        report["variants"] = []
        few = {k: v for k, v in all_cases().items() if k in (
            "xgboost sentinel inside the range", "sklearn stop on a noisy loss", "xgboost many working points", "xgboost missing values",
            "sklearn infinite weight", "xgboost equal-sum", "sklearn regression drop signed stop3",
            "sklearn classification drop signed stop3", "xgboost classification drop signed stop3")}
        for file, text, other in VARIANTS:
            with tempfile.TemporaryDirectory() as top:
                copy = Path(top, "plugin")
                shutil.copytree(changed, copy, ignore=lambda d, names: [n for n in names if n in ("docs", "tests", "examples", "__pycache__")])
                target = next(copy.glob(f"skills/hep-ml/assets/{file}"))
                source = target.read_text()
                count = source.count(text)
                target.write_text(source.replace(text, other))
                found = [k for k, v in compare(parent, copy, few, args.jobs).items() if v["differences"]]
            report["variants"].append({"file": file, "changed": other, "places": count, "found_by": found})
            good &= count > 0 and bool(found)
    exits = {}
    for r in report["runs"].values():
        exits[str(r["exit_code"])] = exits.get(str(r["exit_code"]), 0) + 1
    report = {"ok": good, "cases": len(cases), "exit_codes": exits, "different": [k for k, r in report["runs"].items() if r["differences"]], **report}
    args.report.write_text(json.dumps(report, indent=1))
    print(json.dumps({k: v for k, v in report.items() if k != "runs"}, indent=1)[:6000])
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())

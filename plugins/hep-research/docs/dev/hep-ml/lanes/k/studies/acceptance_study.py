#!/usr/bin/env python3
"""Runs weak_supervision_tests.py on toys of known truth. Usage: acceptance_study.py CASE --seed S --runs N --jobs J --out FOLDER [--events N] [--depth D]
[--amount A] [--repeat R]. Writes the report of the tool as FOLDER/CASE-<seed>.json (with runs.csv) and prints one line. It judges nothing: see check_rows.py."""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parents[5] / "skills" / "hep-ml" / "scripts" / "weak_supervision_tests.py"
CASES = {  # sample, classifier
    "valid": ("flat", "train_bdt"), "turn-on": ("turn-on", "train_bdt"), "sculpting": ("follows", "train_bdt"), "sensitivity": ("flat", "train_bdt"),
    "stress": ("flat", "train_bdt"), "folds": ("flat", "folds"), "pooled": ("flat", "pooled"), "pooled-sculpting": ("follows", "pooled"), "no-folds": ("flat", "no-folds"),
    "random-sign": ("random-sign", "linear"), "linear": ("flat", "linear")}


def configuration(args, seed):
    sample, chain = CASES[args.case]
    call = f"{sys.executable} -B {HERE}"
    if chain == "train_bdt":
        classifier = {"train_bdt": {"folds": 5, "backend": "xgboost", "objective": "auc",
                                    "hyperparameters": {"max_depth": [args.depth], "learning_rate": [0.1], "n_estimators": [50]}}}
    else:
        classifier = {"command": f"{call}/user_chain.py {chain} {args.depth} {{events}} {{scores}}"}
    cfg = {"features": [f"x{j}" for j in range(5)], "resonant_variable": "mass", "range": [100, 200], "signal_region": [140, 160],
           "background_function": {"family": "expo-poly", "order": 1}, "background_sample": "simulation", "selected_fraction": args.fraction, "runs": args.runs,
           "generator": f"{call}/toy_samples.py {sample} {{seed}} {args.events} {{out}} {args.amount}", "classifier": classifier, "table_format": "npz", "seed": seed}
    if args.case == "sensitivity":
        cfg["injection"] = {"fractions": args.fractions, "runs": 200}
    if args.case == "stress":
        cfg["correlation_stress"] = {"feature": "x0", "amounts": args.fractions, "runs": 100}
    return cfg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    for name, kind, default in (("seed", int, None), ("runs", int, 500), ("jobs", int, 1), ("events", int, 10_000), ("depth", int, 3), ("amount", float, 0.0),
                                ("fraction", float, 0.05), ("repeat", int, 1)):
        parser.add_argument(f"--{name}", type=kind, default=default, required=default is None)
    parser.add_argument("--fractions", type=float, nargs="+", default=[0.005, 0.01, 0.02, 0.04, 0.08])
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for seed in range(args.seed, args.seed + args.repeat):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            (place / "config.json").write_text(json.dumps(configuration(args, seed)))
            signal = []
            if args.case == "sensitivity":
                subprocess.run([sys.executable, "-B", str(HERE / "toy_samples.py"), "signal", str(seed), "50000", str(place / "signal.npz")], check=True)
                signal = ["--signal", str(place / "signal.npz")]
            start = time.time()
            done = subprocess.run([sys.executable, "-B", str(TOOL), "--config", str(place / "config.json"), *signal, "--out-dir", str(place / "result"),
                                   "--jobs", str(args.jobs), "--status", "synthetic"], capture_output=True, text=True)
            seconds = time.time() - start
            if not (place / "result" / "report.json").is_file():
                sys.exit(f"exit {done.returncode}\n{done.stdout[-2000:]}\n{done.stderr[-2000:]}")
            report = json.loads((place / "result" / "report.json").read_text())
            report = {"case": args.case, "seconds": seconds, "exit_code": done.returncode, "arguments": {k: v for k, v in vars(args).items() if k not in ("out", "jobs")}, **report}
            report["configuration"].pop("generator")
            report["configuration"].pop("classifier")
            report.pop("anomaly_validation")
            (args.out / f"{args.case}-{seed}.json").write_text(json.dumps(report, indent=1) + "\n")
            shutil.copy(place / "result" / "runs.csv", args.out / f"{args.case}-{seed}.csv")
            parts = [f"{n} {s['mean_z']:+.3f}+-{s['standard_error']:.3f} sd {s['spread']:.3f}" for n, s in report["series"].items() if s["mean_z"] is not None]
            tests = report["tests"] or {}
            print(args.case, seed, f"events {args.events} depth {args.depth} amount {args.amount}", done.returncode, report["verdict"], report["reason"], *parts,
                  f"KS {tests.get('p_uniform')} mean {tests.get('p_mean_above_zero')}", f"{seconds:.0f} s", flush=True)


if __name__ == "__main__":
    main()

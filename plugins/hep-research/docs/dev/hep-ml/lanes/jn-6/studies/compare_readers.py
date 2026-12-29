#!/usr/bin/env python3
"""The table readers and both BDT tools of two trees: same answers (card rows R3, S1), and time and memory at 200,000 rows (R4). SYNTHETIC data.

Run: python3 compare_readers.py BASE_PLUGIN HEAD_PLUGIN REPORT.json same | speed [PAIRS] [FORMAT ...] | memory [PAIRS] [FORMAT ...]

memory judges the memory only, so it may run on a busy node. It also reads with a copy of the head that holds 100 MB more: that copy has to fail in every format.
"""
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

FORMATS = ("csv", "npz", "parquet", "ttree.root", "ntuple.root")
FEATURES = ["pt", "eta", "gap"]


def write(path, table):
    """One table in the format of the file name; lists only where the format has them."""
    if path.suffix == ".csv":
        flat = {k: v for k, v in table.items() if k != "jets"}
        path.write_text(",".join(flat) + "\n" + "".join(",".join(map(str, row)) + "\n" for row in zip(*(np.asarray(v).tolist() for v in flat.values()))))
    elif path.suffix == ".npz":
        np.savez(path, **{k: v for k, v in table.items() if k != "jets"})
    elif path.suffix == ".root":
        import awkward
        import uproot
        columns = {k: awkward.Array(v) if k == "jets" else np.asarray(v).tolist() if np.asarray(v).dtype.kind == "U" else v for k, v in table.items()}
        with uproot.recreate(path) as out:
            if "ntuple" in path.name:
                out.mkrntuple("events", columns)
            else:
                types = {k: "var * float64" if k == "jets" else "string" if isinstance(v, list) else np.asarray(v).dtype for k, v in columns.items()}
                tree = out.mktree("events", types)
                half = len(next(iter(columns.values()))) // 2
                for part in (slice(0, half), slice(half, None)):
                    tree.extend({k: v[part] for k, v in columns.items()})
    else:
        import pyarrow as pa
        import pyarrow.parquet as parquet
        rows = pa.table(table)
        if path.name == "folder.parquet":
            for number in range(3):
                (path / f"part={number}").mkdir(parents=True)
                parquet.write_table(rows.slice(number * 700, 700 if number < 2 else None), path / f"part={number}/events.parquet")
        else:
            parquet.write_table(rows, path, row_group_size=501)


def events(rows, seed, first=0):
    rng = np.random.default_rng(seed)
    label = rng.integers(0, 2, rows)
    return {"pt": rng.normal(size=rows) + label, "eta": rng.normal(size=rows).astype(np.float32), "gap": np.where(rng.random(rows) < 0.2, -999.0, rng.random(rows)),
            "label": label, "w": rng.uniform(0.5, 2, rows), "event": np.arange(first, first + rows) + 2 ** 53, "run": np.array([f"r{i % 40:02d}" for i in range(rows)]),
            "u": np.arange(rows, dtype=np.uint64) + 2 ** 63, "flag": rng.random(rows) < 0.5, "jets": [rng.random(i % 3).tolist() for i in range(rows)]}


def folder_state(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob("*")) if p.is_file()}


# ---------------------------------------------------------------- in the process of one tree

def shown(value):
    """Type, shape and every value of an answer, as text that keeps each bit."""
    if isinstance(value, dict):
        return {k: shown(v) for k, v in value.items()}
    if isinstance(value, np.ndarray):
        content = repr([shown(v) for v in value.tolist()]) if value.dtype == object else value.tobytes()
        return [str(value.dtype), value.shape, hashlib.sha256(content if isinstance(content, bytes) else content.encode()).hexdigest()]
    if isinstance(value, (list, tuple)) and value and isinstance(value[0], np.ndarray):
        return [shown(v) for v in value]
    return hashlib.sha256(repr(value).encode()).hexdigest() if isinstance(value, (list, tuple)) else repr(value)


def attempt(call):
    try:
        return shown(call())
    except Exception as exc:  # the refusal is the answer
        return [type(exc).__name__, str(exc)]


def answers(plugin, folder):
    import bdt_inputs
    import table_reader as reader
    import train_bdt
    import training_data
    out = {}
    for name in FORMATS:
        path, tree = folder / f"events.{name}", {"tree": "events"} if name.endswith("root") else {}
        out[f"{name} columns"] = attempt(lambda: reader.table_columns(path, **tree))
        stored = ("event", "run", "u", "flag")
        for size in (1, 7, 64, None):
            if size == 1:
                calls = {"numbers": dict(columns=["pt", "eta"])}
            else:
                calls = {"numbers": dict(columns=["pt", "eta", "gap", "label"]), "stored": dict(columns=["pt"], as_stored=stored), "all": dict(as_stored=stored)}
            for what, asked in calls.items():
                out[f"{name} iter_table {what} {size}"] = attempt(lambda: [v for c in reader.iter_table(path, chunk_rows=size, **asked, **tree) for v in c.values()])
        out[f"{name} read_table"] = attempt(lambda: reader.read_table(path, as_stored=stored, **tree))
        out[f"{name} float32"] = attempt(lambda: reader.read_table(path, ["pt", "gap"], dtype="float32", **tree))
        out[f"{name} text as number"] = attempt(lambda: reader.read_table(path, ["run"], **tree))
        out[f"{name} no column"] = attempt(lambda: reader.read_table(path, ["none"], **tree))
        out[f"{name} read_cells"] = attempt(lambda: reader.read_cells(path, **tree))
    for name in (*FORMATS, "folder.parquet"):
        path = folder / (name if name.startswith("folder") else f"events.{name}")
        config = folder / f"config_{name}.json"
        for feature in ("gap", "none"):
            config.write_text(json.dumps({**CONFIG, "features": ["pt", "eta", feature], "missing_values": {"gap": -999} if feature == "gap" else {},
                                          **({"tree": "events"} if name.endswith("root") else {})}))

            def read():
                args = SimpleNamespace(config=config, data=path)
                state = bdt_inputs.read_configuration(args, train_bdt.MODULES)
                bdt_inputs.read_events(args, state)
                return {**{k: state[k] for k in ("x", "y", "w", "ids", "warnings", "rounded_sentinels")}, "columns": {k: v if isinstance(v, np.ndarray) else list(v) for k, v in state["columns"].items()}}
            out[f"{name} read_events {feature}"] = attempt(read)
    rng = np.random.default_rng(5)
    numbers = [*(rng.normal(size=1000) * 1000).tolist(), *np.round(rng.normal(size=1000) * 1000, 1).tolist(), *rng.integers(-2 ** 40, 2 ** 40, 1000).tolist(),
               *rng.normal(size=1000).astype(np.float32).astype(float).tolist(), *(10.0 ** rng.uniform(-300, 300, 1000)).tolist(),
               -999, -999.0, 0, 0.1, 1e-3, 99999999, 2 ** 30, -999.9, 1e300, 1e-50, 1e39, 1e-40, 3.4028235677973366e38, 2.2250738585072014e-308, 16777217]
    ways = [reader.sentinel_forms] if hasattr(reader, "sentinel_forms") else [training_data.sentinel_forms, lambda v: bdt_inputs.sentinel_forms(np, v)]
    forms = [[repr(way(v)) for v in numbers] for way in ways]
    assert all(f == forms[0] for f in forms)
    out["forms of 5,015 sentinels"] = shown(forms[0])
    return out


def peak_memory():
    """The peak of this program alone, in MB. ru_maxrss would start at the size of the process that started it."""
    return int(next(line for line in Path("/proc/self/status").read_text().splitlines() if line.startswith("VmHWM")).split()[1]) / 1024


def write_large(path):
    rng = np.random.default_rng(0)
    write(path, {**{f"f{i}": rng.normal(size=200_000) for i in range(20)}, "event": np.arange(200_000)})
    return {}


def timed(path):
    """Seconds to read the whole table in chunks, as the tools do, and the peak memory of the process in MB."""
    import table_reader as reader
    tree = {"tree": "events"} if path.suffix == ".root" else {}
    for _ in reader.iter_table(path, ["f0"], **tree):  # the packages are loaded
        break
    start = time.perf_counter()
    rows = sum(len(c["f0"]) for c in reader.iter_table(path, [f"f{i}" for i in range(20)], as_stored=("event",), **tree))
    return {"seconds": time.perf_counter() - start, "memory_mb": peak_memory(), "rows": rows}


CONFIG = {"features": FEATURES, "label": "label", "weight": "w", "event_number": "event", "id": "event", "folds": 2, "backend": "xgboost", "objective": "auc",
          "missing_values": {"gap": -999}, "n_threads": 1, "hyperparameters": {"max_depth": [3], "learning_rate": [0.3], "n_estimators": [20]}}


# ---------------------------------------------------------------- the comparison

def child(plugin, *arguments):
    done = subprocess.run([sys.executable, "-B", __file__, "child", str(plugin), *map(str, arguments)], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(done.stderr)
    return json.loads(done.stdout)


def tool(plugin, name, *arguments):
    done = subprocess.run([sys.executable, "-B", str(plugin / "skills/hep-ml/scripts" / name), *map(str, arguments)], capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


def same(base, head, folder):
    write_all = {f"events.{name}": events(2000, 1) for name in FORMATS} | {"folder.parquet": events(2000, 1)}
    write_all |= {f"sample.{name}": events(3000, 2, 10_000) for name in FORMATS}
    for name, table in write_all.items():
        write(folder / name, table)
    first, second = (child(p, "answers", folder) for p in (base, head))
    faults = [k for k in first.keys() | second.keys() if first.get(k) != second.get(k)]
    refusals = sum(isinstance(v, list) and len(v) == 2 and isinstance(v[1], str) and v[0].endswith("Error") for v in first.values())
    config, runs = folder / "bdt.json", {}
    config.write_text(json.dumps(CONFIG))
    for side, plugin in (("base", base), ("head", head)):
        code, _, error = tool(plugin, "train_bdt.py", "--data", folder / "events.npz", "--config", config, "--negative-weights", "reject", "--out-dir", folder / "run")
        if code:
            raise SystemExit(error)
        state = {f"run/{k}": v for k, v in folder_state(folder / "run").items()}
        summary = json.loads((folder / "run/run_summary.json").read_text())
        older = json.loads(json.dumps(summary))
        for step in older["preprocessing"]:
            step.pop("single_precision", None)
        (folder / "run/older_summary.json").write_text(json.dumps(older))
        for record in ("run_summary.json", "older_summary.json"):
            for name in FORMATS:
                out = folder / "scores.csv"
                code, answer, error = tool(plugin, "apply_bdt.py", "--run-summary", folder / "run" / record, "--events", folder / f"sample.{name}", "--sample-kind",
                                           "simulation", "--keep-columns", "pt,run", "--out", out, *(["--tree", "events"] if name.endswith("root") else []))
                state[f"{record} {name}"] = [code, answer, error, out.read_text() if out.exists() else None, Path(f"{out}.json").read_text() if out.exists() else None]
                for made in (out, Path(f"{out}.json")):
                    made.unlink(missing_ok=True)
        runs[side] = state
        for path in sorted((folder / "run").iterdir()):
            path.unlink()
    different = [k for k in runs["base"].keys() | runs["head"].keys() if runs["base"].get(k) != runs["head"].get(k)]
    scored = [v for k, v in runs["base"].items() if isinstance(v, list)]
    return {"answers_compared": len(first), "of_these_refusals": refusals, "different_answers": sorted(faults), "files_and_calls_compared": len(runs["base"]),
            "calls_that_scored": sum(v[0] == 0 for v in scored), "calls": len(scored), "different_files_or_calls": sorted(different),
            "ok": not faults and not different and all(v[0] == 0 for v in scored)}


def memory(base, head, folder, count, names):
    heavy = folder / "heavy"
    shutil.copytree(head, heavy, ignore=lambda _, found: [n for n in found if n in ("docs", "examples", "release-manifests", "profiles", "tests", "__pycache__")])
    with open(heavy / "skills/hep-ml/assets/table_reader.py", "a", encoding="utf-8") as source:
        source.write('\nHELD = b"x" * (100 << 20)\n')
    report = {"node": os.uname().nodename, "pairs": count}
    for name in names:
        child(head, "write", path := folder / f"large.{name}")
        middle = {}
        for side, plugin in (("base", base), ("head", head), ("heavy", heavy)):
            middle[side] = statistics.median(child(plugin, "timed", path)["memory_mb"] for _ in range(count))
        path.unlink()
        ratios = {side: middle[side] / middle["base"] for side in ("head", "heavy")}
        report[name] = {"memory_mb": middle, "ratios": ratios, "met": ratios["head"] <= 1.10, "heavy_copy_fails": ratios["heavy"] > 1.10}
        print(name, json.dumps(report[name]), flush=True)
    report["ok"] = all(report[name]["met"] and report[name]["heavy_copy_fails"] for name in names)
    return report


def speed(base, head, folder, count, names):
    report = {"node": os.uname().nodename, "pairs": count}
    for name in names:
        child(head, "write", path := folder / f"large.{name}")  # by another process
        runs = {"base": [], "head": []}
        for pair in range(count + 1):  # the first pair fills the file caches and is not counted
            for side, plugin in (("base", base), ("head", head))[::1 if pair % 2 else -1]:
                runs[side].append(child(plugin, "timed", path))
        path.unlink()
        middle = {side: {k: statistics.median(r[k] for r in part[1:]) for k in ("seconds", "memory_mb")} for side, part in runs.items()}
        ratios = {k: middle["head"][k] / middle["base"][k] for k in ("seconds", "memory_mb")}
        report[name] = {**middle, "ratios": ratios, "met": max(ratios.values()) <= 1.10 and all(r["rows"] == 200_000 for part in runs.values() for r in part)}
        print(name, json.dumps(report[name]), flush=True)
    report["ok"] = all(report[name]["met"] for name in names)
    return report


def main():
    if sys.argv[1] == "child":
        plugin, what, place = Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
        sys.path[:0] = [str(plugin / "skills/hep-ml" / part) for part in ("scripts", "assets")]
        print(json.dumps(answers(plugin, place) if what == "answers" else {"timed": timed, "write": write_large}[what](place)))
        return 0
    base, head, target, what = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]), sys.argv[4]
    with tempfile.TemporaryDirectory() as folder:
        if what == "same":
            report = same(base, head, Path(folder))
        else:
            report = {"speed": speed, "memory": memory}[what](base, head, Path(folder), int(sys.argv[5]) if len(sys.argv) > 5 else 5, sys.argv[6:] or FORMATS)
    target.write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return int(not report["ok"])


if __name__ == "__main__":
    sys.exit(main())

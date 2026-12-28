"""Deliberate faults in the code of lane F2: each one must make a test of the lane fail.

Usage: broken_variants.py PLUGIN_ROOT REPORT.json [JOBS]    (the tree is copied for every variant, never changed)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODULE = "tests.skills.hep_ml.test_bdt_inputs_and_backends"
INPUTS, BACKENDS, SCRIPT = "assets/bdt_inputs.py", "assets/bdt_backends.py", "scripts/train_bdt.py"
VARIANTS = {
    "ids through float": (INPUTS, "ids = [str(v).strip() for v in (", "ids = [str(int(float(v))) for v in ("),
    "keys read as numbers": (INPUTS, "stored = list(dict.fromkeys([*keys, *others,", "stored = list(dict.fromkeys([*others,"),
    "row lost at a chunk border": (INPUTS, "rows = None if suffix == \".npz\" else CHUNK_ROWS", "rows = None if suffix == \".npz\" else CHUNK_ROWS + 1"),
    "matrix block too short": (INPUTS, "stop = min(start + CHUNK_ROWS, rows)", "stop = min(start + CHUNK_ROWS - 1, rows)"),
    "chunks written to the same rows": (INPUTS, "        first += rows\n        chunk.clear()", "        chunk.clear()"),
    "chunks kept": (INPUTS, "        chunk.clear()\n", ""),
    "single precision features": (INPUTS, "np.empty((n, len(features))), 0", "np.empty((n, len(features)), dtype=np.float32), 0"),
    "every column kept": (INPUTS, 'if c in (label, cfg["weight"], cfg.get("mass_column")))', "if True)"),
    "sentinel in single precision": (INPUTS, 'x[x[:, j] == float(cfg["missing_values"][f]), j]',
                                     'x[x[:, j].astype(np.float32) == np.float32(cfg["missing_values"][f]), j]'),
    "sentinel ignored": (INPUTS, "    mark_missing(np, cfg, x)\n", ""),
    "text numbers refused": (INPUTS, 'texts = [c for c in numeric if suffix != ".csv" and _is_text(path, tree, c)]', "texts = []"),
    "nulls of a group refused": (INPUTS, "with_nulls = {c: values for c, values in cells.items() if None in values}", "with_nulls = {}"),
    "nulls of a key accepted": (INPUTS, "for c in stored if c in nullable}", "for c in stored}"),
    "bytes accepted": (INPUTS, "if held := bytes_columns(path, suffix, stored):", "if held := []:"),
    "bytes in Parquet accepted": (INPUTS, 'if suffix != ".parquet":\n        return []', 'if suffix != ".none":\n        return []'),
    "column of one value per row and axis accepted": (INPUTS, 'if chunk[name].ndim != 1 or chunk[name].dtype.kind == "O":', "if False:"),
    "lengths not compared": (INPUTS, "if count != rows.get(label, count):", "if False:"),
    "label by value": (INPUTS, 'signal = (str(signal_label), str(float(signal_label)))', 'signal = (str(signal_label),)'),
    "negative zero is zero": (INPUTS, 'if kind and not (kind == "f" and (np.signbit(values) & (values == 0)).any()):', "if kind:"),
    "spaces in a label count": (INPUTS, "np.array([1.0 if str(v).strip() in signal else 0.0 for v in (values", "np.array([1.0 if str(v) in signal else 0.0 for v in (values"),
    "non-finite config accepted": (INPUTS, "if isinstance(value, float) and not math.isfinite(value):", "if isinstance(value, float) and value != value:"),
    "lists of the config not searched": (INPUTS, "enumerate(value) if isinstance(value, list) else ()", "()"),
    "types not checked": (INPUTS, "        check_types(cfg)\n", ""),
    "wrong types escape": (INPUTS, "except (TypeError, ValueError, OverflowError) as exc:\n        raise InputError(f\"a config value",
                           "except OverflowError as exc:\n        raise InputError(f\"a config value"),
    "old files removed": (INPUTS, "if path.name not in before:", "if True:"),
    "new files stay": (INPUTS, "path.unlink(missing_ok=True)\n            for", "pass\n            for"),
    "folders stay": (INPUTS, "folder.rmdir()", "raise OSError"),
    "split report removed": (INPUTS, 'isinstance(exc, Stop) and "split_report" in exc.fields', "False"),
    "only errors clean up": (INPUTS, "except BaseException as exc:\n        if not", "except Exception as exc:\n        if not"),
    "no clean-up in the script": (SCRIPT, "with bdt_inputs.removes_new_files(args.out_dir, OUTPUT_FILES):", "if True:"),
    "features not checked": (SCRIPT, "    bdt_backends.check_features(args, state)\n", ""),
    "infinity in double precision only": (BACKENDS, "np.isinf(x[:, j].astype(np.float32)).sum()", "np.isinf(x[:, j]).sum()"),
    "backend errors escape": (BACKENDS, "except (TypeError, ValueError, OverflowError) as exc:\n        raise InputError(f\"the {backend.name}",
                              "except OverflowError as exc:\n        raise InputError(f\"the {backend.name}"),
    "source file in the message": (BACKENDS, 'return re.sub(r"^\\[[\\d:]+\\] \\S+: ", "", lines[0])', "return lines[0]"),
    "device not asked": (BACKENDS, "    backend.check_device(state[\"np\"])\n", ""),
    "another GPU accepted": (BACKENDS, 'found.startswith("cuda:") and self.cfg["device"] == "cuda"', 'found.startswith("cuda:")'),
    "device not used": (BACKENDS, '"tree_method": self.cfg["tree_method"], **self.device,', '"tree_method": self.cfg["tree_method"],'),
    "device not recorded": (BACKENDS, '"device": cfg["device"], "precision"', '"device": "cpu", "precision"'),
    "device passed for the CPU": (BACKENDS, '{} if cfg["device"] == "cpu" else', "{} if False else"),
    "matrix of the first fold for all": (BACKENDS, "data = prepared.get(k) or", "data = prepared.get(0) or"),
    "weights of the first fold": (BACKENDS, 'state["fold_weights"][k], parts["train"]', 'state["fold_weights"][0], parts["train"]'),
    "matrix not used again": (BACKENDS, "if backend.keeps_matrix and len(grid) > 1:", "if False:"),
    "matrix kept without a grid": (BACKENDS, "if backend.keeps_matrix and len(grid) > 1:", "if backend.keeps_matrix:"),
    "bins for every method": (BACKENDS, 'self.keeps_matrix = cfg["tree_method"] == "hist"', "self.keeps_matrix = True"),
    "bins of 128": (BACKENDS, '{"nthread": int(self.cfg["n_threads"])})', '{"nthread": int(self.cfg["n_threads"]), "max_bin": 128})'),
    "all trees predict": (BACKENDS, 'inplace_predict(block, iteration_range=(0, model["rounds"])', "inplace_predict(block, iteration_range=(0, 0)"),
    "block order": (BACKENDS, "score[start:start + len(block)] = model", "score[len(score) - start - len(block):len(score) - start] = model"),
    "last of equal points": (BACKENDS, "not objective[gi] <= objective[best]", "not objective[gi] < objective[best]"),
    "point without an objective wins": (BACKENDS, "(math.isfinite(objective[gi]) and not", "(not"),
    "first point stays without an objective": (BACKENDS, "not objective[gi] <= objective[best]", "objective[gi] > objective[best]"),
    "all models kept": (BACKENDS, "best, best_models = gi, models\n", "best, best_models = gi, models\n        state.setdefault('kept', []).append(models)\n"),
    "draw of another tool": (BACKENDS, "default_rng([SHAP_STREAM, int(cfg[\"seed\"]) % 2 ** 64])", 'default_rng(int(cfg["seed"]) % 2 ** 64)'),
    "draw without the seed": (BACKENDS, "default_rng([SHAP_STREAM, int(cfg[\"seed\"]) % 2 ** 64])", "default_rng(SHAP_STREAM)"),
    "draw with replacement": (BACKENDS, "replace=False)] = True", "replace=True)] = True"),
    "no factor for a finite sample": (BACKENDS, "variance / m * (1 - m / n)", "variance / m"),
    "error of one event": (BACKENDS, "variance / m * (1 - m / n)", "variance * (1 - m / n)"),
    "variance by m": (BACKENDS, "np.maximum(squares - m * mean ** 2, 0.0) / (m - 1)", "np.maximum(squares - m * mean ** 2, 0.0) / m"),
    "mean over all events": (BACKENDS, "    mean = total / m\n", "    mean = total / n\n"),
    "subsample not announced": (BACKENDS, "result[\"note\"] += (", "_ = ("),
    "default of 1,000 events": (BACKENDS, '"importance_events": 20_000', '"importance_events": 1_000'),
    "first events explained": (BACKENDS, ".choice(n, wanted, replace=False)] = True", ".choice(wanted, wanted, replace=False)] = True"),
    "cover forgotten": (BACKENDS, '(("gain", gain), ("cover", cover))', '(("gain", gain), ("gain", cover))'),
}


def main():
    root, jobs = Path(sys.argv[1]).resolve(), int(sys.argv[3]) if len(sys.argv) > 3 else 4

    def run(item):
        name, change = item
        with tempfile.TemporaryDirectory() as top:
            copy = Path(top, "plugin")
            shutil.copytree(root, copy, ignore=lambda d, names: [n for n in names if n in ("docs", "examples", "release-manifests", "profiles", "__pycache__")])
            count = 1
            if change:
                target = copy / "skills/hep-ml" / change[0]
                source = target.read_text(encoding="utf-8")
                count = source.count(change[1])
                target.write_text(source.replace(change[1], change[2]), encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", "-m", "unittest", MODULE], cwd=copy, capture_output=True, text=True, timeout=1500,
                                  env={**os.environ, "OMP_NUM_THREADS": "1"})
        failing = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M)))
        return name, {"places": count, "found_by": failing, "ran": bool(re.search(r"^Ran \d+ test", done.stderr, re.M))}
    with ThreadPoolExecutor(jobs) as pool:
        report = dict(pool.map(run, [("unchanged", None), *VARIANTS.items()]))
    unchanged = report.pop("unchanged")
    bad = [name for name, r in report.items() if r["places"] != 1 or not r["found_by"] or not r["ran"]]
    good = not bad and unchanged["ran"] and not unchanged["found_by"]
    out = {"ok": good, "variants": len(report), "found": len(report) - len(bad), "not_found": bad, "unchanged": unchanged, "runs": report}
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k != "runs"}, indent=1))
    for name in bad:
        print(name, report[name])
    return int(not good)


if __name__ == "__main__":
    sys.exit(main())

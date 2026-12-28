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
    "text numbers refused": (INPUTS, "return math.nan if value is None else float(value)", "return math.nan if value is None else float(value + 0)"),
    "nulls of a group refused": (INPUTS, "elif name not in nullable and isinstance", "elif isinstance"),
    "nulls of a key accepted": (INPUTS, "elif name not in nullable and isinstance(values, list) and None in values:", "elif False:"),
    "bytes read as text": (INPUTS, "if held := bytes_columns(path, suffix, [c for c in stored if c in leaves]):", "if held := []:"),
    "bytes in Parquet read as text": (INPUTS, 'if suffix != ".parquet":\n        return []\n    import', 'if suffix != ".none":\n        return []\n    import'),
    "column of one value per row and axis accepted": (INPUTS, 'if name not in stored and (chunk[name].ndim != 1 or chunk[name].dtype.kind == "O"):', "if False:"),
    "first leaf of an ambiguous name": (INPUTS, "        if len(found) > 1:\n", "        if False:\n"),
    "short name before the exact one": (INPUTS, "found = [name] if name in header else [full", "found = [full"),
    "leaf name in the output": (INPUTS, "chunk = {name: found[leaf] for name, leaf in leaves.items()}", "chunk = {leaf: found[leaf] for name, leaf in leaves.items()}"),
    "dot of an RNTuple field as a path": (INPUTS, "            if ntuple:  #", "            if False:  #"),
    "chunks of an RNTuple from the start": (INPUTS, '"entry_start": start,', '"entry_start": 0,'),
    "folder by file name": (INPUTS, "        for fragment in table.fragments:", '        for fragment in sorted(table.fragments, key=lambda f: f.path.rpartition("/")[2]):'),
    "partitions of a folder lost": (INPUTS, "fragment.to_batches(schema=table.schema, columns=wanted", "fragment.to_batches(columns=wanted"),
    "used name twice accepted": (INPUTS, "for name in dict.fromkeys(names) if header.count(name) > 1]:", "for name in []]:"),
    "blank line is an error": (INPUTS, "            if not row:\n                continue\n", ""),
    "open quote accepted": (INPUTS, "if not strict and reader.line_num != line + 1:", "if False:"),
    "loose quote refused": (INPUTS, "header, parts = _csv_parts(path, names, strict=False)", "raise"),
    "shifted cells accepted": (INPUTS, "or more < 0 or any(row[len(header):]):", "or more < 0:"),
    "cells after the last column in one row": (INPUTS, "if len(row) != len(header) + more or", "if"),
    "comment with NaN refused": (INPUTS, "{k: v for k, v in cfg.items() if k in defaults or k in REQUIRED}", "cfg"),
    "wrong row in the message": (INPUTS, "row {first + i + 1}: {value!r}", "row {i + 1}: {value!r}"),
    "no factor for a finite sample": (BACKENDS, "np.sqrt(total / (m - 1) / m * (1 - m / n))", "np.sqrt(total / (m - 1) / m)"),
    "error of one event": (BACKENDS, "np.sqrt(total / (m - 1) / m * (1 - m / n))", "np.sqrt(total / (m - 1) * (1 - m / n))"),
    "variance by m": (BACKENDS, "np.sqrt(total / (m - 1) / m * (1 - m / n))", "np.sqrt(total / m / m * (1 - m / n))"),
    "carriers from the values": (BACKENDS, "fourth = (square ** 2).sum(axis=0)", "fourth = (sizes ** 4).sum(axis=0)"),
    "limit of 5 events": (BACKENDS, "\nFEWEST_CARRIERS = 25", "\nFEWEST_CARRIERS = 5"),
    "rounding is variation": (BACKENDS, "abs(sizes - mean) > 1e-7 * mean", "abs(sizes - mean) >= 0"),
    "missed flag not noticed": (BACKENDS, "        carriers = np.minimum(carriers, events_off_the_common_value(np, values))\n", ""),
    "gaps are all different": (BACKENDS, "np.unique(column, return_counts=True)[1]", "np.unique(column, return_counts=True, equal_nan=False)[1]"),
    "unused feature without an error": (BACKENDS, "if f in used and count < FEWEST_CARRIERS]", "if count < FEWEST_CARRIERS]"),
    "subsample of 100 accepted": (BACKENDS, "FEWEST_EVENTS = 1_000", "FEWEST_EVENTS = 100"),
    "ids through float": (INPUTS, "ids = [str(v).strip() for v in (", "ids = [str(int(float(v))) for v in ("),
    "keys read as numbers": (INPUTS, "stored = list(dict.fromkeys([*keys, *others,", "stored = list(dict.fromkeys([*others,"),
    "matrix block too short": (INPUTS, "stop = min(start + CHUNK_ROWS, rows)", "stop = min(start + CHUNK_ROWS - 1, rows)"),
    "chunks written to the same rows": (INPUTS, "        first += rows\n        chunk.clear()", "        chunk.clear()"),
    "chunks kept": (INPUTS, "        chunk.clear()\n", ""),
    "single precision features": (INPUTS, "np.empty((n, len(features))), 0", "np.empty((n, len(features)), dtype=np.float32), 0"),
    "every column kept": (INPUTS, 'if c in (label, cfg["weight"]))', "if True)"),
    "sentinel in single precision ignored": (INPUTS, "declared, *others = sentinel_forms(np, cfg[\"missing_values\"][f])", "declared, *others = float(cfg[\"missing_values\"][f]),"),
    "sentinel ignored": (INPUTS, "    rounded = mark_missing(np, cfg, x)\n", "    rounded = {}\n"),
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
    "column that a part lacks becomes nulls": (INPUTS, "if name not in own]) and fragment.count_rows():", "if name not in own]) and False:"),
    "part without rows refused": (INPUTS, "if name not in own]) and fragment.count_rows():", "if name not in own]):"),
    "partition keys not counted as columns": (INPUTS, "*get_partition_keys(fragment.partition_expression)}", "}"),
    "shorter branch accepted": (INPUTS, "        _refuse_uneven(path, chunk)\n        chunks.append(chunk)\n    return chunks\n", "        chunks.append(chunk)\n    return chunks\n"),
    "shorter column accepted by the other way": (INPUTS, "        _refuse_uneven(path, chunk)\n        chunks.append(chunk)\n        first", "        chunks.append(chunk)\n        first"),
    "late field not seen": (INPUTS, "if column.first_element_index:", "if False:"),
    "late field inside another not seen": (INPUTS, "while fields[number].parent_field_id != number:", "while False:"),
    "late fields not announced": (INPUTS, 'late_fields(path, tree, list(leaves.values())) if suffix == ".root" else []', "[]"),
    "one-class feature not announced": (INPUTS, "if signal != background:", "if False:"),
    "one-class feature with the wrong class": (INPUTS, "{'background' if signal else 'signal'}", "{'signal' if signal else 'background'}"),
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
    "matrix of the first fold for all": (BACKENDS, "matrices = prepared.get(k) or", "matrices = prepared.get(0) or"),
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
    "subsample not announced": (BACKENDS, "result[\"note\"] += f\"", "_ = f\""),
    "default of 1,000 events": (BACKENDS, '"importance_events": 20_000', '"importance_events": 1_000'),
    "first events explained": (BACKENDS, ".choice(n, wanted, replace=False)] = True", ".choice(wanted, wanted, replace=False)] = True"),
    "cover forgotten": (BACKENDS, '(("gain", gain), ("cover", cover))', '(("gain", gain), ("gain", cover))'),
}


def main(variants=VARIANTS, modules=(MODULE,)):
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
            done = subprocess.run([sys.executable, "-B", "-m", "unittest", *modules], cwd=copy, capture_output=True, text=True, timeout=1500,
                                  env={**os.environ, "OMP_NUM_THREADS": "1"})
        failing = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M)))
        return name, {"places": count, "found_by": failing, "ran": bool(re.search(r"^Ran \d+ test", done.stderr, re.M))}
    with ThreadPoolExecutor(jobs) as pool:
        report = dict(pool.map(run, [("unchanged", None), *variants.items()]))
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

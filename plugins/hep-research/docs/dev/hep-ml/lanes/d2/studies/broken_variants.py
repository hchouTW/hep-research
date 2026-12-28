"""One defect at a time in a copy of inference.py; every one must be caught by a test. Usage: broken_variants.py PLUGIN_ROOT OUT.json"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root, report_file = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
script = "skills/hep-ml/assets/inference.py"
DEFECTS = [
    ("mask read the wrong way round", "real = mask.astype(bool)", "real = ~mask.astype(bool)"),
    ("every row usable", "usable = (np.isfinite(x) | sentinels).all(axis=1)", "usable = np.ones(rows, bool); x = np.nan_to_num(x, posinf=0.0)"),
    ("padding counts as a non-finite particle", "(mask & ~np.isfinite(particles).all(axis=2))", "(~np.isfinite(particles).all(axis=2))"),
    ("non-finite particle not looked for", "usable &= ~(mask & ~np.isfinite(particles).all(axis=2)).any(axis=1)", "particles = np.nan_to_num(particles)"),
    ("scores not put back in their rows", "values[usable] = scores.reshape(len(scores), values.shape[1])",
     "values[:len(scores)] = scores.reshape(len(scores), values.shape[1])"),
    ("domain reasons not put back in their rows", "[next(found) if ok else [non_finite] for ok in usable]",
     "[*found, *([non_finite] for ok in usable if not ok)]"),
    ("domain check after the cut", 'summary_features(checked, particles, mask, names', 'summary_features(checked, cut, kept, names'),
    ("domain check on all features", "[features.index(name) for name in checked]", "[j for j in range(len(checked))]"),
    ("domain check on stored sentinels", '"domain": filled[:', '"domain": x[:'),
    ("sentinel taken as a non-finite value only", "(np.isfinite(x) | sentinels)", "(np.isfinite(x) & ~sentinels)"),
    ("missing rate over the usable rows only", "count / rows, ", "count / (rows - 1), "),
    ("event features not standardized", "event_inputs = apply_preprocessing(x, steps, features)", "event_inputs = filled"),
    ("no cut", 'first_particles(particles, mask, kind["max_particles"])', "first_particles(particles, mask, mask.shape[1])"),
    ("regression through a sigmoid", 'kind = "raw" if', 'kind = "probability" if'),
    ("calibrated score in the column score", "**{c: cells(values[:, j]) for j, c in enumerate(score_cols)}", "**{c: cells(calibrated[:, j]) for j, c in enumerate(score_cols)}"),
    ("raw score in --output", "**{c: cells(calibrated[:, j]) for j, c in enumerate(score_cols)}, \"out_of_domain\"", "**{c: cells(values[:, j]) for j, c in enumerate(score_cols)}, \"out_of_domain\""),
    ("offset with the wrong sign", '+ np.asarray(par["offset"])', '- np.asarray(par["offset"])'),
    ("temperature multiplies", 'z = z / par["temperature"]', 'z = z * par["temperature"]'),
    ("class order not compared", 'if cal.get("classes") != labels:', 'if set(cal.get("classes") or []) != set(labels or []):'),
    ("other model accepted", "if made_for is not None and made_for != model_hash:", "if False:"),
    ("non-finite model output written", "has_score = np.isfinite(values).all(axis=1)", "has_score = usable"),
    ("kept columns through float", 'out["cells"][name] += cells[name].tolist()',
     'out["cells"][name] += [float(v) if re.fullmatch(r"[-+0-9.]+", str(v)) else v for v in cells[name].tolist()]'),
    ("row numbers restart in each chunk", "        first += rows\n", ""),
    ("repeated ids accepted", "if n > 1]", "if n > 99]"),
    ("list columns shifted by one", "< lengths[0][:, None]", "<= lengths[0][:, None]"),
    ("sidecar without the calibration", 'if calibration else None,\n            "fold_rule"', 'if False else None,\n            "fold_rule"'),
]
rows = []
for name, correct, broken in DEFECTS:
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder)
        for part in ("core", "contracts", "skills/hep-ml", "tests/skills/hep_ml"):
            shutil.copytree(root / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
        for part in ("tests/__init__.py", "tests/skills/__init__.py"):
            if (root / part).exists():
                shutil.copy(root / part, copy / part)
        text = (copy / script).read_text()
        if text.count(correct) != 1:
            rows.append({"defect": name, "caught": False, "error": f"pattern found {text.count(correct)} times"})
            continue
        (copy / script).write_text(text.replace(correct, broken).replace("import pickle\n", "import pickle\nimport re\n"))
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", "tests.skills.hep_ml.test_inference_set_models"], cwd=copy,
                              capture_output=True, text=True)
        failing = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\S+)", done.stderr, re.M)))
        rows.append({"defect": name, "caught": bool(failing), "failing": failing})
        print(rows[-1], flush=True)
report_file.write_text(json.dumps(rows, indent=1))
print("not caught:", [r for r in rows if not r["caught"]])
sys.exit(not all(r["caught"] for r in rows))

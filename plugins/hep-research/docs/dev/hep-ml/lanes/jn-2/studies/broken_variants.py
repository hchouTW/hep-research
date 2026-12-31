"""Broken variants on copies of the needed files: which tests of join JN-2 catch each one?
Usage: broken_variants.py PLUGIN_ROOT WORK_DIR [PROCESSES [TITLE_PART]]; prints one line per variant, exit 1 when one survives."""
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

root, work = Path(sys.argv[1]), Path(sys.argv[2])
ML = "skills/hep-ml/"
TEMPLATES, APPLY, NETWORK, EXAMPLE = (ML + "scripts/score_systematics.py", ML + "scripts/apply_bdt.py", ML + "assets/inference.py",
                                      "examples/analysis-to-paper/run.py")
TREES, TORCH, HAND, RUN = ("tests.skills.hep_ml.test_join_templates_bdt", "tests.skills.hep_ml.test_join_templates_torch",
                           "tests.skills.hep_ml.test_score_systematics", "tests.examples.test_analysis_to_paper")
SHARED = "        return\n    raise InputError(f\"{what}: {len(changed)} id(s) have another label"
VARIANTS = [
    ("unchanged, trees", TREES, TEMPLATES, "", ""),
    ("unchanged, network", TORCH, TEMPLATES, "", ""),
    ("unchanged, hand-made tables", HAND, TEMPLATES, "", ""),
    ("unchanged, example", RUN, TEMPLATES, "", ""),
    ("average of the models where own-fold is asked", TREES, APPLY, 'if self.args.fold_rule == "average":', "if True:"),
    ("trees after the best iteration are used", TREES, APPLY, "iteration_range=(0, run.rounds[k])", "iteration_range=(0, 0)"),
    ("the model of the row number scores an event", TREES, APPLY, "rows = usable & (fold == k)", "rows = usable & (np.arange(len(x)) % run.k == k)"),
    ("matching by row number", TREES, TEMPLATES, 'part = {"id": chunk["id"],', 'part = {"id": np.arange(rows, rows + size).astype(str),'),
    ("weights without sign", TREES, TEMPLATES, '"weight": chunk[config["weight_column"]]', '"weight": abs(chunk[config["weight_column"]])'),
    ("weights without sign, network", TORCH, TEMPLATES, '"weight": chunk[config["weight_column"]]',
     '"weight": abs(chunk[config["weight_column"]])'),
    ("calibration not compared", TREES, TEMPLATES, '("model_hash", "calibration", "fold_rule")', '("model_hash", "fold_rule")'),
    ("calibration not compared, network", TORCH, TEMPLATES, '("model_hash", "calibration", "fold_rule")', '("model_hash", "fold_rule")'),
    ("fold rule not compared", TREES, TEMPLATES, '("model_hash", "calibration", "fold_rule")', '("model_hash", "calibration")'),
    ("model not compared", TREES, TEMPLATES, '("model_hash", "calibration", "fold_rule")', '("calibration", "fold_rule")'),
    ("nominal weight used for a weight variation", TREES, TEMPLATES,
     'np.where(acting, weight, nominal["weight"])', 'nominal["weight"]'),
    ("varied event stays in its nominal bin", TREES, TEMPLATES, 'b0, b1 = pairs["bin_nominal"][chosen], pairs["bin_varied"][chosen]',
     'b0 = b1 = pairs["bin_nominal"][chosen]'),
    ("shared events taken as independent", TREES, TEMPLATES, 'pairs = pair_events(nominal, varied, variation["events"] == "same-events", what)',
     'pairs = pair_events(nominal, varied, False, what)'),
    ("a source per sample", TREES, TEMPLATES, 'modifiers.append({"name": source, "type": "histosys"',
     'modifiers.append({"name": f"{source}_{name}", "type": "histosys"'),
    ("data accepted", TREES, TEMPLATES, 'if side["sample_kind"] not in ("simulation", None) or side.get("region") is not None or',
     'if False or'),
    ("negative content clipped", TREES, TEMPLATES, 'add("negative-content", sample["content"] < 0, sample=name)', 'pass'),
    ("raw score under the name of the calibrated one", TORCH, NETWORK, '**{c: cells(calibrated[:, j]) for j, c in enumerate(calibrated_cols)}',
     '**{c: cells(1 - values[:, j]) for j, c in enumerate(calibrated_cols)}'),
    ("calibration left out of the sidecar", TORCH, NETWORK, '"calibration": {"sha256": "sha256:" + hashlib',
     '"calibration": None and {"sha256": "sha256:" + hashlib'),
    ("shared ids: refused as before", HAND, TEMPLATES, "    if shared:\n        warnings.append(", "    if False:\n        warnings.append("),
    ("shared ids: no warning", HAND, TEMPLATES, "    if shared:\n        warnings.append(", "    if shared:\n        [].append("),
    ("shared ids: only changes between two acting samples count", HAND, TEMPLATES, "lost = lost[np.isin(lost % span, after % span)]",
     "lost, gained = (v[np.isin(v % span, acting)] for v in (lost, gained))"),
    ("shared ids: labels of no sample do not count", HAND, TEMPLATES, "lost = lost[np.isin(lost % span, after % span)]",
     "gained = gained[gained % span > 0]"),
    ("shared ids: a sample that the varied files lack has lost events", HAND, TEMPLATES, "lost = lost[np.isin(lost % span, after % span)]",
     "pass"),
    ("shared ids: refused when the id is in one nominal sample only", HAND, TEMPLATES, "    if shared:\n        warnings.append(",
     "    if shared and not (np.bincount(before // span, minlength=len(ids))[changed] == 1).any():\n        warnings.append("),
    ("no warning for files that no domain model checked", HAND, TEMPLATES, "    if reader.ranges_only:", "    if False:"),
    ("a file without the optional entry gives the domain warning", HAND, TEMPLATES,
     'isinstance(full_model, dict) and full_model.get("checked") == 0', '(full_model or {}).get("checked", 0) == 0'),
    ("the domain warning ignores the varied files", HAND, TEMPLATES, "                reader.note_ranges_only(varied)\n", ""),
    ("the domain warning ignores the nominal files", HAND, TEMPLATES, "    reader.note_ranges_only(nominal)\n", ""),
    ("the domain warning counts samples that do not act", HAND, TEMPLATES,
     """                varied = select_samples(varied, variation["sample_numbers"])
                reader.note_ranges_only(varied)
""", """                reader.note_ranges_only(varied)
                varied = select_samples(varied, variation["sample_numbers"])
"""),
    ("the domain warning counts events outside the edges", HAND, TEMPLATES, 'events["file"][events["bin"] >= 0]', 'events["file"]'),
    ("own ids: a changed label is no refusal", HAND, TEMPLATES, SHARED, SHARED.replace("raise ", "return\n    raise ")),
    ("own ids: samples that do not act are refused", HAND, TEMPLATES, "moved[np.isin(moved % span, acting)]", "moved"),
    ("own ids: always taken as shared", HAND, TEMPLATES, "shared = len(np.unique(before // span)) < len(before)", "shared = True"),
    ("the example scores its training events", RUN, EXAMPLE, "x[N_TRAIN_BDT:N_TRAIN_BDT + N_TEMPLATE_BDT]", "x[:N_TEMPLATE_BDT]"),
    ("the example gives training numbers to its events", RUN, EXAMPLE, "ids = 2 * N_TRAIN_BDT + np.arange(len(label))",
     "ids = np.arange(len(label))"),
    ("the example uses other events for the variation", RUN, EXAMPLE, "x = np.concatenate(parts)\n",
     "x = np.concatenate(parts)[np.lexsort((np.sign(shift) * np.arange(len(label)), -label))]\n"),
    ("the example swaps the yields", RUN, EXAMPLE, "yields[c] / len(parts[1 - c])", "yields[1 - c] / len(parts[1 - c])"),
]
PARTS = ("core", "contracts", ".claude-plugin", "adapters/hepdata", "examples/analysis-to-paper", "tests/__init__.py", "tests/_outputs.py",
         "tests/skills/__init__.py", "tests/examples/__init__.py", "tests/examples/test_analysis_to_paper.py", "tests/skills/hep_ml",
         "skills/hep-ml", "skills/hep-statistics/scripts", "skills/hep-authoring", "skills/hep-computing/scripts", "release-manifests")


def outcome(item):
    number, (title, module, file, old, changed) = item
    text = (root / file).read_text()
    if old and text.count(old) != 1:
        return title, None, [f"the text to replace occurs {text.count(old)} times"]
    place = work / f"variant{number}"
    for part in PARTS:
        source = root / part
        (place / part).parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, place / part, ignore=shutil.ignore_patterns("__pycache__"))
        elif source.is_file():
            shutil.copy(source, place / part)
    (place / file).write_text(text.replace(old, changed) if old else text)
    res = subprocess.run([sys.executable, "-B", "-m", "unittest", module], cwd=place, capture_output=True, text=True)
    caught = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", res.stderr, re.M)))
    shutil.rmtree(place)
    return title, res.returncode, caught or res.stderr[-300:].split("\n")


if len(sys.argv) > 4:  # only the variants whose title holds this text
    VARIANTS = [v for v in VARIANTS if sys.argv[4] in v[0]]
work.mkdir(parents=True)
bad = 0
with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 4) as pool:
    for title, code, caught in pool.map(outcome, enumerate(VARIANTS)):
        good = code == 0 if title.startswith("unchanged") else code == 1 and all(re.fullmatch(r"\w+", c) for c in caught)
        bad += not good
        print("ok  " if good else "BAD ", title, "->", "passes" if code == 0 else ", ".join(caught), flush=True)
sys.exit(bool(bad))

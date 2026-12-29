"""Broken variants of the port of FIX-2 and the tests that catch them. Usage: port_variants.py PLUGIN_ROOT EMPTY_FOLDER [PARALLEL]
Each variant replaces one piece of text in a copy; a variant that no test catches is a failure of this study."""
import json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

root, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
G, C = "generative_report", "correct_inputs"
SOME = {G: ["missed", "kind_of", "names_of", "one_sample"], C: ["kind_of_the_groups", "both_samples_in", "not_split", "every_setting"]}
VARIANTS = [
    ("control", G, "", ""), ("control", C, "", ""),
    ("condition for missed groups left out", G, 'if is_grouped and result["p"] <= level else None', "if False else None"),
    ("p-value lowered instead of raised", G, '"p": max(result["p"], hidden or 0.0)', '"p": min(result["p"], hidden or 1.0)'),
    ("samples exchanged", G, '(0, 1) if side == "reference" else (1, 0)', '(1, 0) if side == "reference" else (0, 1)'),
    ("two samples in groups treated as single rows beside groups", G, "other_codes=None if shift_report.grouped_side(*codes) else codes[many]", "other_codes=None"),
    ("kind of the groups ignored", G, "ones[1], codes[1], same_kind)", "ones[1], codes[1], True)"),
    ("kind always different", G, "ones[1], codes[1], same_kind)", "ones[1], codes[1], False)"),
    ("condition not in the power", G, 'settings.config["same_group_kind"], settings.feature_level)', 'settings.config["same_group_kind"], 0.0)'),
    ("condition not in the report", G, 'config["same_group_kind"], config["error_rate"] / 2)', 'config["same_group_kind"], 0.0)'),
    ("undecided difference without a reason", G, "    if by_chance:\n", "    if False:\n"),
    ("no power claimed as known", G, '            self.reason = "only one of the samples', '            _ = "only one of the samples'),
    ("groups in one sample refused", G, "        if (ranged or together)", '        if (reference["groups"] is None) != (generated["groups"] is None):\n            refused = "groups"\n        elif (ranged or together)'),
    ("names of the groups not compared", G, "names_of_groups[0] != names_of_groups[1] and", ""),
    ("note although the user decided", G, 'and any(d.startswith("same_group_kind") for d in config["defaults_used"])', ""),
    ("one kind always", C, 'same_kind = group["events"] == group["target"]', "same_kind = True"),
    ("two kinds always", C, 'same_kind = group["events"] == group["target"]', "same_kind = False"),
    ("word of the user ignored", C, "    if same_kind is None:\n        same_kind = group", "    if True:\n        same_kind = group"),
    ("places in a list instead of labels", C, 's["labels" if grouped and same_kind else "g"]', 's["g"]'),
    ("value used not reported", C, '"same_group_kind": same_kind if grouped else None}', '"same_group_kind": None}'),
    ("reported without groups", C, '"same_group_kind": same_kind if grouped else None}', '"same_group_kind": same_kind}'),
    ("labels without a name stop the run", C, "            if config[\"same_group_kind\"]:\n", "            if True:\n"),
    ("labels without a name accepted against the user", C, "            if config[\"same_group_kind\"]:\n", "            if False:\n"),
    ("numbers taken for true and false", C, 'if config["same_group_kind"] is not None and not isinstance(config["same_group_kind"], bool):', "if False:"),
]


def check(item):
    number, (name, script, piece, instead) = item
    copy = work / str(number)
    for part in ("core", "contracts", "skills/hep-ml", "tests/skills/hep_ml", "references", ".claude-plugin"):
        if (root / part).exists():
            shutil.copytree(root / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
    for package in ("tests/__init__.py", "tests/skills/__init__.py"):
        if (root / package).exists():
            shutil.copy(root / package, copy / package)
    path = copy / f"skills/hep-ml/scripts/{script}.py"
    text = path.read_text()
    if piece and text.count(piece) != 1:
        return {"variant": name, "script": script, "error": f"text found {text.count(piece)} times"}
    path.write_text(text.replace(piece, instead) if piece else text)
    ran = subprocess.run([sys.executable, "-B", "-m", "unittest", f"tests.skills.hep_ml.test_{script}", *(a for k in SOME[script] for a in ("-k", k))],
                         cwd=copy, capture_output=True, text=True, env={**os.environ, "OMP_NUM_THREADS": "1"})
    shutil.rmtree(copy)
    failed = sorted({line.split()[1] for line in ran.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))})
    return {"variant": name, "script": script, "as_wanted": (ran.returncode == 0) == (name == "control"), "failing_tests": failed, "last": ran.stderr.splitlines()[-1:]}


with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 2) as pool:
    results = list(pool.map(check, enumerate(VARIANTS)))
print(json.dumps(results, indent=1))
sys.exit(not all(r.get("as_wanted") for r in results))

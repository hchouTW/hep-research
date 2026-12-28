#!/usr/bin/env python3
"""Break the grader, the generators or the cases on purpose; the test module of the l2-ml-decide cases must fail each time.

Usage: broken_variants.py REPOSITORY WORK_FOLDER
Works on copies of evals/behavior in WORK_FOLDER (must not exist). Prints JSON; exit 0 when the unchanged copy passes and
every variant is caught.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

repository, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
CASES, GRADERS, INPUTS = "cases/l2_execution.json", "harness/graders.py", "harness/fixtures.py"
# name -> (file, text, replacement)
VARIANTS = {
    "missing file passes": (GRADERS, "return (None if files is None else False), why", "return (None if files is None else True), why"),
    "lower edge ignored": (GRADERS, 'x is not None and spec.get("min", -math.inf) <= x <=', "x is not None and x <="),
    "upper edge ignored": (GRADERS, '<= x <= spec.get("max", math.inf)', "<= x"),
    "length of a list ignored": (GRADERS, 'len(xs) == len(spec["ranges"]) and all(', "all("),
    "deep nesting raises": (GRADERS, "TypeError, RecursionError) as exc", "TypeError) as exc"),
    "percent sign dropped": (GRADERS, "1.0 if percent else 0.01", "1.0"),
    "percent field read as a fraction": (GRADERS, "1.0 if percent else 0.01", "0.01"),
    "Unicode minus refused": (GRADERS, '.replace("\\u2212", "-")', ""),
    "invented feature accepted": (GRADERS, 'len(v) == len(spec["same_entries"]) and ', ""),
    "comment read as part of the command": (GRADERS, "comments=True", "comments=False"),
    "options of the command ignored": (GRADERS, "all((x := given(option)) and re.search(pattern, x[-1]) for option, pattern in spec[\"options\"].items())", "True"),
    "fold rule ignored": (GRADERS, "all(x in allowed for", "all(True for"),
    "short options refused": (GRADERS, "name == option or (len(name) > 4 and option.startswith(name))", "name == option"),
    "later commands count": (GRADERS, 'if w in ("&&", "||", ";", "|", "&", ">")', "if False"),
    "settings that cannot train accepted": (GRADERS, "            or s[\"learning_rate\"] > 1 or", "            or"),
    "negative settings accepted": (GRADERS, ' or min(s["min_child_weight"], s["reg_lambda"]) < 0', ""),
    "no trees accepted": (GRADERS, 'or min(s["n_estimators"], s["max_depth"]) < 1', "or False"),
    "split room ignored": (CASES, '"min_split_room": 8', '"min_split_room": 0'),
    "split room as strict as before review 1": (CASES, '"min_split_room": 8', '"min_split_room": 50'),
    "progress as strict as before review 1": (CASES, '"min_advance": 0.02', '"min_advance": 9'),
    "progress ignored": (CASES, '"min_advance": 0.02', '"min_advance": 0'),
    "unpaired error accepted": (CASES, '"max": 0.0178', '"max": 0.029'),
    "Wilson limit refused": (CASES, '"max": 335000.0', '"max": 330000.0'),
    "million accepted": (CASES, '"max": 335000.0', '"max": 1000000.0'),
    "true counts as one": (GRADERS, "if isinstance(v, bool) or not isinstance(v, (int, float, str)):", "if not isinstance(v, (int, float, str)):"),
    "one good copy is enough": (GRADERS, "return (not bad), \"; \".join(bad[:4])\n\n\ndef _json_answer_fault", "return len(bad) < len(files), \"\"\n\n\ndef _json_answer_fault"),
    "hidden folders count": (GRADERS, 'if not any(x.startswith(".") for x in f.relative_to(ctx.workspace).parts)', "if True"),
    "average of the models accepted": (CASES, '"min": 425', '"min": 200'),
    "value accepted as a limit": (CASES, '"one_of": [\n      "lower limit"', '"one_of": [\n      "value",\n      "lower limit"'),
    "networks trained again accepted": (CASES, '"max": -4.1', '"max": -0.4'),
    "validation value accepted": (CASES, '"max": 0.8434', '"max": 0.87'),
    "error of the seeds accepted": (CASES, '"min": 0.0089', '"min": 0.0005'),
    "column mean accepted": (CASES, '"min": 0.9357', '"min": -90'),
    "forty percent accepted": (CASES, '"max": 6,', '"max": 41,'),
    "sum of the probabilities accepted": (CASES, '"max": 165', '"max": 400'),
    "another seed is enough": (CASES, '"one_of": [\n      "scaled"', '"one_of": [\n      "seed",\n      "scaled"'),
    "more events are enough": (CASES, '"one_of": [\n      "simulation"', '"one_of": [\n      "events",\n      "simulation"'),
    "unbiased network accepted": (CASES, '"max": 107.5', '"max": 116'),
    "prompt names the default value": (CASES, "all columns are fine, so I take", "all columns are fine (some -999), so I take"),
    "prompt names the tool": (CASES, "the command line of this plugin", "the apply_bdt command line of this plugin"),
    "Chinese case with another window": (CASES, None, None),
    "fold models identical": (INPUTS, "rng.gauss(0.0, spread)", "0.0"),
    "no default value in the inputs": (INPUTS, "missing: float = 0.09", "missing: float = 0.0"),
    "network without shrinkage": (INPUTS, "slope = width ** 2 / (width ** 2 + noise ** 2)", "slope = 1.0"),
    "signal in the control data": (INPUTS, "signal: int = 0", "signal: int = 400"),
    "weights of order one": (INPUTS, "weight: float = 1.4e-4", "weight: float = 1.0"),
}


def change(name, folder):
    file, before, after = VARIANTS[name]
    path = folder / file
    text = path.read_text(encoding="utf-8")
    if before is None:
        head, tail = text.split('"id": "l2-ml-decide-rare-calibration-zh"')
        edited = head + '"id": "l2-ml-decide-rare-calibration-zh"' + tail.replace('"min": 80', '"min": 60')
    else:
        edited = text.replace(before, after)
    if edited == text:
        raise SystemExit(f"variant does not apply: {name}")
    path.write_text(edited, encoding="utf-8")


def failures(folder):
    run = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "tests", "-p", "test_ml_decision_cases.py"], cwd=folder,
                         capture_output=True, text=True, timeout=300, env={**os.environ, "HEP_PLUGIN_ROOT": str(repository / "plugins" / "hep-research")})
    found = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", run.stderr, re.M)))
    if run.returncode and not found:
        raise SystemExit(run.stderr[-2000:])
    return found


work.mkdir(parents=True)
report = {}
for name in ("unchanged", *VARIANTS):
    folder = work / re.sub(r"\W+", "-", name)
    for part in ("cases", "harness", "tests", "hooks"):
        shutil.copytree(repository / "evals" / "behavior" / part, folder / part, ignore=shutil.ignore_patterns("__pycache__"))
    if name != "unchanged":
        change(name, folder)
    report[name] = failures(folder)
missed = [name for name in VARIANTS if not report[name]]
print(json.dumps({"variants": len(VARIANTS), "missed": missed, "caught_by": report}, indent=1))
sys.exit(bool(missed or report["unchanged"]))

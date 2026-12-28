#!/usr/bin/env python3
"""Run the tests of lane Q3 on deliberately wrong pages. Prints JSON: which test caught which variant; exit 0 if all are caught.

Usage: broken_variants.py PLUGIN_ROOT SOURCES     (SOURCES as in check_records.py; needs xgboost)
"""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT, SOURCES = Path(sys.argv[1]).resolve(), sys.argv[2]
sys.path.insert(0, str(ROOT))
from tests.skills.hep_ml import test_lane_q3 as lane  # noqa: E402

# name, page, text of the page, wrong text, test class (None: check_records.py)
VARIANTS = (
    ("contaminations exchanged in the correction", "label", "eff_one = ((1 - c2) * e1 - c1 * e2)", "eff_one = ((1 - c1) * e1 - c2 * e2)", "ContaminationTests"),
    ("contaminations exchanged, class two", "label", "eff_two = ((1 - c1) * e2 - c2 * e1)", "eff_two = ((1 - c2) * e2 - c1 * e1)", "ContaminationTests"),
    ("wrong sign of a derivative", "label", "eff_two by -(1 - c1) d / D", "eff_two by (1 - c1) d / D", "ContaminationTests"),
    ("limits of the output exchanged", "label", "between c1 / (1 + c1 - c2)", "between c2 / (1 + c2 - c1)", "ContaminationTests"),
    ("mixture ratio with the fractions exchanged", "label", "`((1 - c1) L + c1) / (c2 L + 1 - c2)`", "`((1 - c2) L + c2) / (c1 L + 1 - c1)`", "ContaminationTests"),
    ("true value in the column of the measured one", "label", "| 0.631 and 0.079 |", "| 0.631 and 0.010 |", "ContaminationTests"),
    ("second call repeats the first", "label", "--reference sideband_near.csv --target sideband_far.csv", "--reference sideband_low.csv --target sideband_high.csv",
     "IndependenceCheckTests"),
    ("sidebands of one side only", "label", "--reference sideband_low.csv --target sideband_high.csv", "--reference sideband_low.csv --target sideband_low.csv",
     "IndependenceCheckTests"),
    ("tight tags compared with themselves", "label", "--target probes_loose_tag.csv", "--target probes_tight_tag.csv", "IndependenceCheckTests"),
    ("option that does not exist", "label", '--control-sample "probes of one class', '--sample "probes of one class', "IndependenceCheckTests"),
    ("|w| for the evaluation", "label", "**Evaluate with the signed sWeights,** never with |w|", "**Evaluate with |w|,** never with the signed sWeights", "SWeightTests"),
    ("limit of cell_resample removed", "label", "It needs continuous", "It works for all", "SWeightTests"),
    ("limit of the check removed", "label", "Exit code 0 is no proof", "Exit code 0 is the proof", "SWeightTests"),
    ("split by event, not by run", "data", "--group-column run \\\n  --label-column label --mode hash", "--group-column event \\\n  --label-column label --mode hash", "DataPageTests"),
    ("manifest missing in the configuration", "data", '"fold_manifest": "folds.json", ', "", "DataPageTests"),
    ("training sample kind missing", "data", '"training_sample_kind": "simulation",', "", "DataPageTests"),
    ("region missing for data", "data", "--sample-kind data --region control", "--sample-kind data", "DataPageTests"),
    ("wrong efficiency from wrong labels", "data", "is measured as 7.9%", "is measured as 1.1%", "DataPageTests"),
    ("link to a section that does not exist", "data", '"Input checks before training")', '"Input checks after training")', "DataPageTests"),
    ("last digit of an AUC", "label", "| 0.832 ± 0.001 |", "| 0.833 ± 0.001 |", None),
    ("last digit of a rate", "label", "8 of 200 toys", "7 of 200 toys", None),
    ("publication without a record", "label", "arXiv:1912.02590", "arXiv:1912.02591", None),
)


def caught(name, page, right, wrong, group, folder):
    attribute = {"label": "LABEL_PAGE", "data": "DATA_PAGE"}[page]
    original = getattr(lane, attribute)
    text = original.read_text(encoding="utf-8")
    if text.count(right) != 1:
        raise SystemExit(f"{name}: found {text.count(right)} times")
    # the other pages are links, so that the test of the headings still finds them
    changed = folder / original.name
    for other in original.parent.glob("*.md"):
        if other.name != original.name and not (folder / other.name).exists():
            (folder / other.name).symlink_to(other)
    changed.write_text(text.replace(right, wrong), encoding="utf-8")
    if group is None:
        result = subprocess.run([sys.executable, str(Path(__file__).with_name("check_records.py")), str(ROOT), SOURCES, "--page", str(changed)],
                                capture_output=True, text=True, timeout=120)
        return json.loads(result.stdout).get("problems", []) if result.returncode == 1 else []
    setattr(lane, attribute, changed)
    try:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(getattr(lane, group))
        with contextlib.redirect_stderr(io.StringIO()):
            result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    finally:
        setattr(lane, attribute, original)
    return sorted({str(case).split(" ")[0] for case, _ in result.failures + result.errors})


found = {}
for variant in VARIANTS:
    with tempfile.TemporaryDirectory() as scratch:
        found[variant[0]] = caught(*variant, Path(scratch))
missed = [name for name, tests in found.items() if not tests]
print(json.dumps({"variants": len(found), "missed": missed, "caught_by": found}, indent=1, ensure_ascii=False))
sys.exit(1 if missed else 0)

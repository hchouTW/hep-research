#!/usr/bin/env python3
"""Run the tests of lane Q3 on deliberately wrong pages. Prints JSON: which test caught which variant; exit 0 if all are caught.

Usage: broken_variants.py PLUGIN_ROOT SOURCES     (SOURCES as in check_records.py; needs xgboost)
"""
import contextlib
import io
import json
import re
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
    ("contaminations exchanged in the correction", "data", "eff_one = ((1 - c2) * e1 - c1 * e2)", "eff_one = ((1 - c1) * e1 - c2 * e2)", "ContaminationTests"),
    ("contaminations exchanged, class two", "data", "eff_two = ((1 - c1) * e2 - c2 * e1)", "eff_two = ((1 - c2) * e2 - c1 * e1)", "ContaminationTests"),
    ("wrong sign of a derivative", "data", "eff_two by -(1 - c1) d / D", "eff_two by (1 - c1) d / D", "ContaminationTests"),
    ("limits of the output exchanged", "data", "between c1 / (1 + c1 - c2)", "between c2 / (1 + c2 - c1)", "ContaminationTests"),
    ("mixture ratio with the fractions exchanged", "data", "`((1 - c1) L + c1) / (c2 L + 1 - c2)`", "`((1 - c2) L + c2) / (c1 L + 1 - c1)`", "ContaminationTests"),
    ("true value in the column of the measured one", "data", "| 0.631 and 0.079 |", "| 0.631 and 0.010 |", "ContaminationTests"),
    ("second call repeats the first", "data", "--reference sideband_near.csv --target sideband_far.csv", "--reference sideband_low.csv --target sideband_high.csv",
     "IndependenceCheckTests"),
    ("sidebands of one side only", "data", "--reference sideband_low.csv --target sideband_high.csv", "--reference sideband_low.csv --target sideband_low.csv",
     "IndependenceCheckTests"),
    ("tight tags compared with themselves", "data", "--target probes_loose_tag.csv", "--target probes_tight_tag.csv", "IndependenceCheckTests"),
    ("option that does not exist", "data", '--control-sample "probes of one class', '--sample "probes of one class', "IndependenceCheckTests"),
    ("|w| for the evaluation", "data", "**Evaluate with the signed sWeights,** never with |w|", "**Evaluate with |w|,** never with the signed sWeights", "SWeightTests"),
    ("limit of cell_resample removed", "data", "It also needs\n  continuous features", "It also takes\n  integer features", "SWeightTests"),
    ("limit of the check removed", "data", "Exit code 0 is no proof.", "Exit code 0 is the proof.", "SWeightTests"),
    ("split by event, not by run", "data", "--group-column run \\\n  --label-column label --mode hash", "--group-column event \\\n  --label-column label --mode hash", "DataPageTests"),
    ("manifest missing in the configuration", "data", '"fold_manifest": "folds.json", ', "", "DataPageTests"),
    ("training sample kind missing", "data", '"training_sample_kind": "simulation",', "", "DataPageTests"),
    ("region missing for data", "data", "--sample-kind data --region control", "--sample-kind data", "DataPageTests"),
    ("wrong efficiency from wrong labels", "data", "is measured as 7.9%", "is measured as 1.1%", "DataPageTests"),
    ("link to a section that does not exist", "data", '"Input checks before training")', '"Input checks after training")', "DataPageTests"),
    ("last digit of an AUC", "data", "| 0.832 ± 0.001 |", "| 0.833 ± 0.001 |", None),
    ("last digit of a rate", "data", "5 of 200 toys without", "9 of 200 toys without", None),
    ("condition of the theorem reversed", "data", "as long as c1 + c2 < 1", "as long as c1 + c2 > 1", "ContaminationTests"),
    ("condition of the theorem reversed in the summary", "summary", "add up to less than one", "add up to more than one", "ContaminationTests"),
    ("size before purity without condition", "data", "are worth N (1 - c1 - c2)² pure ones", "are worth N pure ones", "ContaminationTests"),
    ("error of the guide reversed", "data", "too hopeful for the less pure", "too strict for the less pure", "ContaminationTests"),
    ("proxy of the feature allowed", "data", "and without features that follow it", "but keep features that follow it", "ContaminationTests"),
    ("exit codes 0 and 1 exchanged", "data", "**Exit code 1 means that a dependence", "**Exit code 0 means that a dependence", "IndependenceCheckTests"),
    ("no decision read as a pass", "data", "**Exit code 3 means no decision,**", "**Exit code 3 means independence,**", "IndependenceCheckTests"),
    ("the calls see every dependence", "data", "not a dependence that is non-linear between", "also a dependence that is non-linear between", "IndependenceCheckTests"),
    ("classes pooled", "data", "- Never pool the classes", "- Always pool the classes", "IndependenceCheckTests"),
    ("loose table with the tight probes", "data", "of loose but not tight ones", "of loose ones, tight ones included", "IndependenceCheckTests"),
    ("shared events not found", "data", "if a & b else 0)", "if a - b == a else 0)", "IndependenceCheckTests"),
    ("comparison runs after shared events", "data", "probes_tight_tag.csv probes_loose_tag.csv && \\\n", "probes_tight_tag.csv probes_loose_tag.csv\n", "IndependenceCheckTests"),
    ("ids compared with their blanks", "data", "r['id'].strip()", "r['id']", "IndependenceCheckTests"),
    ("ids in different forms", "data", "`1` and `1.0` count as different", "`1` and `1.0` count as equal", "IndependenceCheckTests"),
    ("condition on the classes missing in the summary", "summary", "with the same feature distributions", "with any feature distributions", "ContaminationTests"),
    ("weight column missing in the printed call", "data", "--features x0,x1,x2,x3 --weight-column weight --control", "--features x0,x1,x2,x3 --control", "IndependenceCheckTests"),
    ("weights of tight and loose exchanged", "data", "weight L / (T + L) and the loose ones T / (T + L)", "weight T / (T + L) and the loose ones L / (T + L)", "IndependenceCheckTests"),
    ("equal classes as the remedy", "data", "are another step, for the training only", "are the remedy", "IndependenceCheckTests"),
    ("resample as the default", "data", "- **Default: averaged weights.**", "- **Averaged weights.**", "SWeightTests"),
    ("resample without its condition", "data", "but only for few features", "for any number of features", "SWeightTests"),
    ("|w| in the summary", "summary", "averaged weights, never with |w|", "averaged weights or with |w|", "SWeightTests"),
    ("mass and tag as features", "data", "the fitted mass and everything computed from the tag are no features", "the fitted mass and everything computed from the tag are good features", "SWeightTests"),
    ("mass and tag as features, leakage", "data", "anything computed from them are no features", "anything computed from them are good features", "SWeightTests"),
    ("mass and tag as features, summary", "summary", "computed from the tag are no features", "computed from the tag are good features", "SWeightTests"),
    ("groups taken out of every part", "data", "Take whole groups out of the training part only", "Take whole groups out of all parts", "SWeightTests"),
    ("full model for every event", "data", "only a part of a\n   large sample", "all of a\n   large sample", "SWeightTests"),
    ("last digit in the column of 20 features", "data", "0.828 ± 0.001", "0.999 ± 0.001", None),
    ("rate with nested tables", "data", "but 2 of 100", "but 99 of 100", None),
    ("publication without a record", "data", "arXiv:1912.02590", "arXiv:1912.02591", None),
)


def caught(name, page, right, wrong, group, folder):
    attribute = {"summary": "SUMMARY_PAGE", "data": "DATA_PAGE"}[page]
    original = getattr(lane, attribute)
    text = original.read_text(encoding="utf-8")
    places = list(re.finditer(re.sub(r"(\\ |\\\n)+", lambda _: r"\s+", re.escape(right)), text))       # line breaks count as spaces
    if len(places) != 1:
        raise SystemExit(f"{name}: found {len(places)} times")
    # the other pages are links, so that the test of the headings still finds them
    changed = folder / original.name
    for other in original.parent.glob("*.md"):
        if other.name != original.name and not (folder / other.name).exists():
            (folder / other.name).symlink_to(other)
    changed.write_text(text[:places[0].start()] + wrong + text[places[0].end():], encoding="utf-8")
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

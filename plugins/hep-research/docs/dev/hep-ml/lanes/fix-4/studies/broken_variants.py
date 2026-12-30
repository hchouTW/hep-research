"""Damaged copies of the closing texts: check_texts.py must refuse each one, and accept the undamaged copy.

Usage: python3 broken_variants.py --work EMPTY_FOLDER
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
VARIANTS = [
    ("wrong option", "CHANGELOG.md", "`--fold-rule average`", "`--fold-rules average`"),
    ("wrong script", "CHANGELOG.md", "new `scripts/apply_bdt.py`", "new `scripts/apply_bdts.py`"),
    ("P0 entry changed", "CHANGELOG.md", "an AUC near 0.5.", "an AUC near 0.6."),
    ("tool called unbuilt", "docs/capability-matrix.md", "planted sentinels,", "registered only, planted sentinels,"),
    ("parked tool promised", "skills/hep-ml/README.md", "- `sbi_diagnostics.py`:", "- `omnifold_train.py`:"),
    ("wrong name of the tool of K", "CHANGELOG.md", "new `scripts/weak_supervision_tests.py`", "new `scripts/weak_supervision_test.py`"),
    ("wrong option in the README", "skills/hep-ml/README.md", "`--mode hash --salt`", "`--mode hash --salts`"),
    ("number changed", "VALIDATION.md", "0.4955 (0.0051)", "0.4965 (0.0051)"),
    ("condition left out", "VALIDATION.md", "| 1.089 |", "| met |"),
    ("share of false findings (review 1)", "CHANGELOG.md", "13% (200 beside 15)", "3% (200 beside 15)"),
    ("runs for a pass in the CHANGELOG (review 1)", "CHANGELOG.md", "about 90 runs", "about 50 runs"),
    ("runs for a pass in the README (review 1)", "skills/hep-ml/README.md", "about 90 runs", "about 9 runs"),
    ("limits of the error rates (review 1)", "VALIDATION.md", "(limits 11 and 8)", "(limits 21 and 18)"),
    ("names that lost their value (review 1)", "VALIDATION.md", "11,555", "1,555"),
    ("parked tool in VALIDATION.md (review 1)", "VALIDATION.md", "### Not run\n\n- No run on a GPU", "### Not run\n\n- `omnifold_train.py`. No run on a GPU"),
    ("parked tool on a page (review 1)", "skills/hep-ml/references/ml-analysis.md", "(OmniFold, DCTR)", "(OmniFold: `omnifold_train.py`; DCTR)"),
    ("parked lane as prose in VALIDATION.md (review 1)", "VALIDATION.md", "- No public", "- WP-H is parked. No public"),
    ("parked tool as prose in the CHANGELOG (review 1)", "CHANGELOG.md", "nine new scripts,", "nine new scripts, an OmniFold training tool,"),
    ("number of scripts in the README", "skills/hep-ml/README.md", "twenty-eight helpers", "twenty-seven helpers"),
    ("number of new scripts", "CHANGELOG.md", "nine new scripts,", "ten new scripts,"),
    ("two numbers exchanged", "VALIDATION.md", "9,475 are stated as unknown groups; in 2,080", "2,080 are stated as unknown groups; in 9,475"),
    ("37 of 100 left out", "VALIDATION.md", " and in 37 of 100 beside 2,500 groups", ""),
    ("private path", "docs/dev/hep-ml/follow-ups.md", "# Follow-ups", "# Follow-ups /ceph/x"),
]


def run(root):
    script = root / HERE.relative_to(ROOT) / "check_texts.py"
    return subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=300).returncode


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--work", type=Path, required=True)
    copy = p.parse_args().work / "plugin"
    shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns("*.root", "*.b64", "*.npz", "__pycache__"))
    result = {"undamaged copy accepted": run(copy) == 0}
    for name, file, right_text, damaged_text in VARIANTS:
        path = copy / file
        text = path.read_text(encoding="utf-8")
        if right_text not in text:
            raise SystemExit(f"{name}: the text to damage is not in {file}")
        path.write_text(text.replace(right_text, damaged_text, 1), encoding="utf-8")
        result[name] = run(copy) == 1
        path.write_text(text, encoding="utf-8")
    shutil.rmtree(copy)
    print(json.dumps({"found": sum(result.values()), "of": len(result), "result": result}, indent=1))
    return 0 if all(result.values()) else 1


if __name__ == "__main__":
    sys.exit(main())

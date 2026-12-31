"""Existing tests against the example code of one lane: what would the lane break outside its own files?

Usage: example_tests.py PLUGIN_ROOT LANE REPORT.json [JOBS]   (LANE: B1, B2, C2, F2, or none for the unchanged code)

PLUGIN_ROOT is a whole copy of the plugin that may be changed. The example code of the lane is appended to the lane's own files.
"""
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from example_lanes import LANES

UNIT = "tests.skills.hep_ml."
MODULES = [UNIT + name for name in ("test_train_bdt", "test_train_bdt_extensions", "test_lane_s2", "test_fold_rules", "test_interfaces_bdt",
                                    "test_write_ml_artifact", "test_audit_writer_trust", "test_extract_names")]
MODULES += ["tests.contracts.test_ml_contract", "tests.contracts.test_ml_provenance_gate", "tests.contracts.test_ml_mutation_probe",
            "tests.integration.test_ml_handoffs", "tests.examples.test_ml_classifier_to_inference", "tests.core.test_r5b_other_skill_merges"]


def main():
    root, lane, jobs = Path(sys.argv[1]).resolve(), sys.argv[2], int(sys.argv[4]) if len(sys.argv) > 4 else 2
    if lane != "none" and lane not in LANES:
        sys.exit(f"unknown lane {lane!r}: one of {', '.join(LANES)}, or none")
    for file, code in LANES.get(lane, {}).items():
        path = root / "skills/hep-ml/assets" / file
        path.write_text(path.read_text(encoding="utf-8") + "\n" + code, encoding="utf-8")

    def run(module):
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", module], cwd=root, capture_output=True, text=True, timeout=3000)
        count = re.search(r"^Ran (\d+) test", done.stderr, re.M)
        failing = sorted(set(re.findall(r"^(?:FAIL|ERROR): (.+)$", done.stderr, re.M)))
        return module, {"exit_code": done.returncode, "tests": int(count[1]) if count else 0, "failing": failing,
                        "end": done.stderr[-6000:] if done.returncode else ""}
    with ThreadPoolExecutor(jobs) as pool:
        report = dict(pool.map(run, MODULES))
    Path(sys.argv[3]).write_text(json.dumps({"lane": lane, "modules": report}, indent=1))
    print(json.dumps({"lane": lane, "tests": sum(r["tests"] for r in report.values()),
                      "failing": [f for r in report.values() for f in r["failing"]]}, indent=1))
    return int(any(r["exit_code"] for r in report.values()))


if __name__ == "__main__":
    sys.exit(main())

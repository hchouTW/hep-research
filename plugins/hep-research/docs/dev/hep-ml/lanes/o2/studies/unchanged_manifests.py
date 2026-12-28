"""Compare calls without a new option with the script of the parent commit, byte for byte (first acceptance row of the card).

Run in the plugin root: python3 docs/dev/hep-ml/lanes/o2/studies/unchanged_manifests.py REPORT.json [--parent COMMIT]
"""
import argparse
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path.cwd()))
from tests.skills.hep_ml import test_make_grouped_splits_hash as lane_tests  # noqa: E402

SCRIPTS = ("check_split_integrity", "make_grouped_splits")


def parent_module(commit, folder):
    """make_grouped_splits.py of the parent, imported beside the check_split_integrity.py of the parent."""
    for name in SCRIPTS:
        source = subprocess.run(["git", "show", f"{commit}:./skills/hep-ml/scripts/{name}.py"], capture_output=True, check=True).stdout
        (Path(folder) / f"{name}.py").write_bytes(source)
    present = sys.modules.pop("check_split_integrity")
    spec = importlib.util.spec_from_file_location("parent_grouped_splits", Path(folder) / "make_grouped_splits.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # puts its own folder first on sys.path
    sys.modules["check_split_integrity"] = present
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report")
    parser.add_argument("--parent", default="e53f68aa4")
    args = parser.parse_args()
    results = {}
    with tempfile.TemporaryDirectory() as folder:
        parent = parent_module(args.parent, folder)
        for name, *case in lane_tests.unchanged_cases() + lane_tests.refused_cases():
            before, after = (lane_tests.run_case(module, *case) for module in (parent, lane_tests.mgs))
            results[name] = {
                "exit_code": before[0], "same_exit_code": before[0] == after[0], "manifest_identical": before[1] == after[1],
                "report_identical": before[2] == lane_tests.as_before(after[2]), "stdout_identical": before[2] == after[2],
                "added_keys": sorted(set(json.loads(after[2])) - set(json.loads(before[2]))),
                "pinned": lane_tests.UNCHANGED.get(name, lane_tests.REFUSED.get(name)) in (
                    tuple(map(lane_tests.digest, before[1:])), lane_tests.digest(before[2]))}
    passed = all(r["same_exit_code"] and r["manifest_identical"] and r["report_identical"] and r["pinned"] for r in results.values())
    Path(args.report).write_text(json.dumps({"passed": passed, "cases": results}, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"passed": passed, "cases": len(results)}))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

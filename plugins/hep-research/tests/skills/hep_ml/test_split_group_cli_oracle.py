"""Oracle for sci-fix ML-SPLITS through the command line of check_split_integrity.py, which is older than the fix.

The defect: the group values 1, 1.0, "1" and "1.0" of one run were read as different groups, so a run shared between
two splits passed. The manifests are synthetic."""
import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CHECK = ROOT / "skills" / "hep-ml" / "scripts" / "check_split_integrity.py"
FORMS = {"integer": int, "float": float, "text": str, "padded text": lambda i: f" {i} ",
         "text with a point": lambda i: f"{i}.", "text with .0": lambda i: f"{i}.0",
         "text with .000": lambda i: f"{i}.000"}


class SplitGroupCommandLine(unittest.TestCase):
    def check(self, groups):
        """Exit code and report for a manifest whose events 't...' are in train and 's...' in test."""
        manifest = {"train": [e for e in groups if e[0] == "t"], "test": [e for e in groups if e[0] == "s"],
                    "groups": groups}
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "manifest.json"
            path.write_text(json.dumps(manifest))
            res = subprocess.run([sys.executable, "-I", str(CHECK), str(path), "--json"], capture_output=True,
                                 text=True, timeout=120)
        self.assertIn(res.returncode, (0, 1), res.stdout[-500:] + res.stderr[-500:])
        return res.returncode, json.loads(res.stdout)

    def test_a_run_shared_between_splits_leaks_in_every_pair_of_numeric_forms(self):
        """Exhaustive over a stated domain: every integer in [-500, 500] written in each of 7 forms, all 49 ordered
        pairs (form in train, form in test). Each run is in both splits, so by construction all 1001 runs leak, each
        under its integer, and nothing else does. Control: the even runs in train and the odd runs in test share no
        run, in any pair of forms, and pass."""
        runs = range(-500, 501)
        for (name_a, a), (name_b, b) in itertools.product(FORMS.items(), repeat=2):
            with self.subTest(train=name_a, test=name_b):
                shared = {f"t{i}": a(i) for i in runs} | {f"s{i}": b(i) for i in runs}
                code, report = self.check(shared)
                leaked = {key: sorted(where) for key, where in (report["group_leakage"] or {}).items()}
                missed = [i for i in runs if leaked.get(str(i)) != ["test", "train"]]
                self.assertEqual((code, len(leaked), len(missed)), (1, 1001, 0), f"runs not reported: {missed[:5]}")
                apart = {f"{'s' if i % 2 else 't'}{i}": (b if i % 2 else a)(i) for i in runs}
                code, report = self.check(apart)
                self.assertEqual((code, len(report["group_leakage"] or {})), (0, 0))


if __name__ == "__main__":
    unittest.main()

"""hep-statistics TST-5 (contracts 3.35.0): significance.trials_method gains euler-characteristic, the 2D Vitells-Gross
Euler-characteristic expansion; gross-vitells keeps its 1D meaning. A 2D scan result with the new value is as clean as
the 1D fixture; an unknown value is still schema.enum; a scan global p-value without a trials method is still
unresolved; look_elsewhere_2d.py reports the value it used. All inputs SYNTHETIC."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from contracts import CONTRACTS_VERSION  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402

ART = ROOT / "contracts" / "fixtures" / "artifacts"
BASE = json.loads((ART / "valid" / "statres_scan_global.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "contracts" / "schemas" / "ext_statistical_result.json").read_text(encoding="utf-8"))


def codes(rep, severity=None):
    return {f.code for f in rep.findings if severity is None or f.severity == severity}


def two_d(method):
    d = copy.deepcopy(BASE)
    d["extension"]["significance"].update(trials_method=method, scan={"parameters": ["mass", "width"],
                                                                      "ranges": [[100.0, 200.0], [1.0, 5.0]]})
    return d


class TrialsMethodEuler(unittest.TestCase):
    def test_enum_values(self):
        enum = SCHEMA["properties"]["significance"]["properties"]["trials_method"]["enum"]
        self.assertEqual(enum, ["none-needed", "toys", "gross-vitells", "analytic-bound", "euler-characteristic"])

    def test_two_dimensional_scan_with_euler_characteristic_is_clean(self):
        rep = validate_artifact(two_d("euler-characteristic"))
        self.assertTrue(rep.ok)
        self.assertEqual(codes(rep), set())

    def test_unknown_value_is_still_rejected(self):
        rep = validate_artifact(two_d("vitells-gross-2d"))
        self.assertFalse(rep.ok)
        self.assertIn("schema.enum", codes(rep, "error"))

    def test_missing_trials_method_is_still_unresolved(self):
        """Without its trials method the 2D result is held exactly as the 1D one is (same findings at every version)."""
        for version in (BASE["contract_version"], CONTRACTS_VERSION):
            d2, d1 = two_d("euler-characteristic"), copy.deepcopy(BASE)
            for d in (d1, d2):
                d["contract_version"] = d["versions"]["contracts"] = version
                del d["extension"]["significance"]["trials_method"]
            self.assertEqual(codes(validate_artifact(d2)), codes(validate_artifact(d1)), version)

    def test_tool_reports_the_value(self):
        sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))
        import look_elsewhere_2d as le2
        self.assertIn("euler-characteristic", le2.__doc__)
        self.assertIn('"euler-characteristic" if used == "euler"', (ROOT / "skills" / "hep-statistics" / "scripts" /
                                                                    "look_elsewhere_2d.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

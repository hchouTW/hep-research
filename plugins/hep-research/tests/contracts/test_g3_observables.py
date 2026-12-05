"""contracts CV-G3 (planned as the minor after 3.29.0, number set at CP1; cr-flux-fits plan r15 work package G3): the optional observable axis and species
charge_sign, the validator's observable.axis_unit rule, and the comparison gate's axis check.

G3-2: a mismatched axis (energy vs rigidity) is refused by the gate, whether the axis is stated (observable.axis) or
read from a known variable name and unit; a declared variable change moves the axis with the variable. G3-1: the
committed contract fixtures keep their outcome (cases.json); the full before/after comparison over fixtures and
examples is recorded in VALIDATION.md CRFLUX-G3."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contracts import CONTRACTS_VERSION  # noqa: E402
from contracts.comparison.gate import gate  # noqa: E402
from contracts.validate import Report, check_observable, validate_artifact  # noqa: E402
from contracts.vocab import Vocabulary  # noqa: E402

FIXTURES = ROOT / "contracts" / "fixtures" / "artifacts"


def observable(axis_name="rigidity", unit="GV", edges=(2.0, 5.0, 20.0), **extra):
    obs = {"quantity": "flux", "process": "SYNTHETIC positron flux", "species": [{"name": "e+", "charge_sign": "pos"}],
           "variables": [{"name": axis_name, "unit": unit, "edges": list(edges)}],
           "phase_space": {"definition": "SYNTHETIC near Earth", "fiducial": False}, "level": "top-of-atmosphere",
           "normalization": {"kind": "exposure", "value": "not-applicable"}, "bin_semantics": "bin-integrated",
           "unit": "m^-2 sr^-1 s^-1"}
    obs.update(extra)
    return obs


def side(obs):
    return {"observable": obs, "status": ["synthetic"], "uncertainties": [], "parameter_point": {},
            "allowed_transformations": None, "corrections": [], "covariance": None}


def fields(result):
    return {m["field"]: m for m in result["mismatches"]}


class GateAxis(unittest.TestCase):
    def test_energy_against_rigidity_is_refused(self):
        res = gate(side(observable("energy", "GeV")), side(observable("rigidity", "GV")))
        self.assertFalse(res["comparable"])
        self.assertEqual(res["status"], "not-comparable")
        mm = fields(res)["axis"]
        self.assertEqual((mm["prediction"], mm["measurement"], mm["kind"]), ("energy", "rigidity", "mismatch"))

    def test_stated_axes_are_compared(self):
        res = gate(side(observable("energy", "GeV", axis="energy")), side(observable("rigidity", "GV", axis="rigidity")))
        self.assertIn("axis", fields(res))
        same = gate(side(observable("rigidity", "GV", axis="rigidity")), side(observable("rigidity", "GV")))
        self.assertTrue(same["comparable"], same["mismatches"])

    def test_same_axis_and_unknown_axes(self):
        self.assertTrue(gate(side(observable("energy", "GeV")), side(observable("energy", "GeV")))["comparable"])
        res = gate(side(observable("cos_theta", "1")), side(observable("cos_theta", "1")))
        self.assertTrue(res["comparable"], res["mismatches"])   # no axis on either side: nothing new is checked

    def test_declared_variable_change_moves_the_axis(self):
        t = {"kind": "variable-change", "owner": "hep-theory", "justification": "SYNTHETIC: E -> R for e+",
             "from": "energy", "to": "rigidity", "unit": "GV", "edges": [2.0, 5.0, 20.0],
             "jacobian": {"relation": "dE/dR = 1 for an ultra-relativistic unit charge", "ref": "SYNTHETIC"}}
        res = gate(side(observable("energy", "GeV", edges=(2.0, 5.0, 20.0))), side(observable("rigidity", "GV")),
                   transformations=[t])
        self.assertNotIn("axis", fields(res), res["mismatches"])


class ObservableAxisRule(unittest.TestCase):
    def check(self, obs):
        rep = Report()
        check_observable(obs, Vocabulary(), rep, "$.extension.observable")
        return [f.code for f in rep.errors]

    def test_axis_and_unit_agree(self):
        self.assertEqual(self.check(observable("energy", "GeV", axis="energy")), [])
        self.assertEqual(self.check(observable("kinetic_energy_per_nucleon", "GeV/n", axis="ekn")), [])
        self.assertEqual(self.check(observable("rigidity", "GeV", axis="rigidity")), ["observable.axis_unit"])
        self.assertEqual(self.check(observable("energy", "GeV")), [])   # no axis: nothing checked (3.28 outcome)

    def test_schema_fields_in_an_artifact(self):
        doc = json.loads((FIXTURES / "valid" / "prediction_v26.json").read_text(encoding="utf-8"))
        doc = copy.deepcopy(doc)
        doc["contract_version"] = CONTRACTS_VERSION
        doc["versions"]["contracts"] = CONTRACTS_VERSION
        doc["extension"]["observable"]["axis"] = "energy"
        doc["extension"]["observable"]["variables"][0]["unit"] = "GeV"
        doc["extension"]["observable"]["species"] = [{"name": "e+", "charge_sign": "pos"}]
        codes = [f.code for f in validate_artifact(doc).errors]
        self.assertNotIn("observable.axis_unit", codes)
        doc["extension"]["observable"]["species"] = [{"name": "e+", "charge_sign": "+"}]
        doc["extension"]["observable"]["axis"] = "momentum"
        codes = [f.code for f in validate_artifact(doc).errors]
        self.assertTrue([c for c in codes if c.startswith("schema")], codes)


class FixturesKeepTheirOutcome(unittest.TestCase):
    """G3-1 for the contract fixtures: each keeps the outcome cases.json records."""

    def test_cases(self):
        cases = json.loads((FIXTURES / "cases.json").read_text(encoding="utf-8"))
        for name in cases["valid"]:
            with self.subTest(valid=name):
                rep = validate_artifact(json.loads((FIXTURES / "valid" / name).read_text(encoding="utf-8")))
                self.assertEqual([f.code for f in rep.errors], [])
        for name, codes in cases["invalid"].items():
            with self.subTest(invalid=name):
                rep = validate_artifact(json.loads((FIXTURES / "invalid" / name).read_text(encoding="utf-8")))
                found = {f.code for f in rep.errors}
                self.assertTrue(set(codes) <= found, (codes, sorted(found)))


if __name__ == "__main__":
    unittest.main()

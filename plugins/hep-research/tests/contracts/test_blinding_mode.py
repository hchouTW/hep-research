"""Optional measurement-spec field blinding.mode (contracts 3.39.0): region, hidden-offset, salting. A spec without it
keeps its outcome; no mode relaxes another rule; a hidden value in the spec is a finding that never repeats the value.
All specs are SYNTHETIC."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-measurement" / "scripts"))
import review_measurement_spec as rms  # noqa: E402
from contracts.validate import Vocabulary, validate_artifact  # noqa: E402

SPEC = json.loads((ROOT / "skills/hep-measurement/assets/worked-spec.cosmic-ray.synthetic.json").read_text(encoding="utf-8"))
MASK = {"regions": ["signal region"]}
OFFSET = {"blinded": True, "mode": "hidden-offset", "hidden_parameter": "fitted mass of the B0"}
SALTING = {"blinded": True, "mode": "salting", "mask": MASK, "procedure_ref": "collaboration note SYNTHETIC-2025-01"}
B = "$.extension.blinding"
GIVEN = "measurement.blinding_value_given"


def spec(blinding, unresolved=(), **fields):
    doc = copy.deepcopy(SPEC)
    doc["extension"].update(copy.deepcopy(fields), blinding=copy.deepcopy(blinding))
    doc["unresolved_inputs"] = [*(doc.get("unresolved_inputs") or []), *unresolved]
    return doc


def report(doc):
    return validate_artifact(doc, Vocabulary(), strict=True)


def findings(doc):
    return [(f.severity, f.code, f.path) for f in report(doc).findings]


KNOWN = findings(spec({"blinded": True, "mask": MASK}))


def added(blinding, unresolved=(), **fields):
    """Findings that the same spec with a plain region mask does not have."""
    return [f for f in findings(spec(blinding, unresolved, **fields)) if f not in KNOWN]


def without(blinding, *keys):
    return {k: v for k, v in blinding.items() if k not in keys}


class Vocabulary339(unittest.TestCase):
    def test_each_mode_in_its_complete_form_adds_no_finding(self):
        for blinding in ({"blinded": True, "mode": "region", "mask": MASK}, OFFSET, {**OFFSET, "mask": MASK}, SALTING,
                         {"blinded": False, "mode": "hidden-offset"}):
            with self.subTest(blinding=blinding):
                self.assertEqual(added(blinding), [])

    def test_an_unknown_mode_is_a_schema_enum_error(self):
        for mode, code in (("offset", "schema.enum"), ("Region", "schema.enum"), ("not-applicable", "schema.enum"),
                           ("", "schema.enum"), (None, "schema.type"), (1, "schema.type")):
            for blinded in (True, False):
                with self.subTest(mode=mode, blinded=blinded):
                    self.assertEqual(added({"blinded": blinded, "mode": mode, "mask": MASK}), [("error", code, f"{B}.mode")])

    def test_a_missing_marker_is_an_open_input_and_keeps_the_mask_rule(self):
        for marker in ("unknown", "not-provided"):
            with self.subTest(marker=marker):
                blinding = {"blinded": True, "mode": marker, "mask": MASK}
                self.assertEqual(added(blinding), [("error", "measurement.unresolved_not_listed", f"{B}.mode")])
                self.assertEqual(added(blinding, ["blinding.mode: not decided"]),
                                 [("unresolved", "measurement.input_unresolved", f"{B}.mode")])
                self.assertIn(("error", "measurement.blinding_mask_missing", f"{B}.mask"),
                              added({**without(blinding, "mask"), "hidden_parameter": "mass"}, ["blinding.mode"]))


class WithoutMode(unittest.TestCase):
    """The outcome before 3.39.0, message included."""

    def test_the_offset_named_as_a_region_still_passes(self):
        self.assertEqual(added({"blinded": True, "mask": {"regions": ["hidden constant offset on the fitted mass"]}}), [])

    def test_the_new_keys_are_not_read(self):
        for extra in ({"hidden_parameter": 3.2}, {"procedure_ref": ""}, {"offset": 3.2}, {"hidden_parameter": "mass"}):
            for mode in ({}, {"mode": "region"}):
                with self.subTest(extra=extra, mode=mode):
                    self.assertEqual(added({"blinded": True, "mask": MASK, **extra, **mode}), [])
                    rep = report(spec({"blinded": True, **extra, **mode}))
                    self.assertEqual([(f.code, f.message) for f in rep.findings if f.path.startswith(B)],
                                     [("measurement.blinding_mask_missing",
                                       "a blinded measurement needs its mask (regions or observable intervals)")])

    def test_an_empty_mask_warns(self):
        for mode in ({}, {"mode": "region"}):
            self.assertEqual(added({"blinded": True, "mask": {"regions": [""]}, **mode}),
                             [("warning", "measurement.blinding_mask_empty", f"{B}.mask")])


class HiddenOffset(unittest.TestCase):
    MISSING = [("error", "measurement.blinding_hidden_parameter_missing", f"{B}.hidden_parameter")]

    def test_the_hidden_parameter_is_needed_with_and_without_a_mask(self):
        for mask in ({}, {"mask": MASK}):
            base = {**without(OFFSET, "hidden_parameter"), **mask}
            self.assertEqual(added(base), self.MISSING)
            for value in ("", "  ", "tbd", "n/a", "not-applicable", " Unknown ", None, [], ["mass"]):
                with self.subTest(value=value, mask=mask):
                    self.assertEqual(added({**base, "hidden_parameter": value}), self.MISSING)

    def test_a_listed_marker_is_an_open_input(self):
        self.assertEqual(added({**OFFSET, "hidden_parameter": "unknown"}, ["blinding.hidden_parameter"]),
                         [("unresolved", "measurement.input_unresolved", f"{B}.hidden_parameter")])

    def test_a_mask_that_names_nothing_warns(self):
        for mask in ({}, {"regions": []}, {"regions": [""]}):
            with self.subTest(mask=mask):
                self.assertEqual(added({**OFFSET, "mask": mask}),
                                 [("warning", "measurement.blinding_mask_empty", f"{B}.mask")])

    def test_names_with_digits_are_no_value(self):
        for name in ("mass of the X(3872)", "sin^2(theta_W)", "Delta m^2_{21}", "lifetime of the B_s^0", "f_0(500) width",
                     "mass difference of the D*(2010)+ and the D0", "psi(2S) mass", "K*(892)0 mass", "sin2beta",
                     "hidden constant offset on B0 -> J/psi K_S", "offset_B0",
                     "4-lepton mass", "invariant mass of the 3-prong tau decay", "2-neutrino half-life"):
            with self.subTest(name=name):
                self.assertEqual(added({**OFFSET, "hidden_parameter": name}), [])

    def test_a_value_in_the_blinding_block_is_a_finding(self):
        for place, extra in (("hidden_parameter", "offset of 3.25 MeV on the mass"), ("hidden_parameter", "mass +3.25"),
                             ("hidden_parameter", "offset3MeV"), ("hidden_parameter", "offset(3)"),
                             ("hidden_parameter", "3.25"), ("hidden_parameter", "3-MeV offset"),
                             ("hidden_parameter", "mass +3.25-lepton"), ("hidden_parameter", 3.25), ("offset", 3.25),
                             ("offset_value", "3.25 MeV"), ("seed", 325), ("offset", {"value": -3.25}), ("notes", ["325 keV"]),
                             ("unblinding_record_ref", "offset = 3.25 MeV"), ("procedure_ref", "note 7, offset of 3.25 MeV"),
                             ("mask", {"regions": ["hidden offset 3.25 MeV"]}),
                             ("mask", {"intervals": [{"variable": "mass", "low": 5, "high": 6, "offset": 3.25}]}),
                             ("mask", {"intervals": [{"variable": "hidden offset", "low": 3.25, "high": 3.25}]})):
            with self.subTest(place=place, extra=extra):
                doc = spec({**OFFSET, place: extra})
                rep = report(doc)
                hits = [f for f in rep.findings if f.code == GIVEN]
                self.assertTrue(hits)
                self.assertTrue(all(f.severity == "error" and f.path.startswith(f"{B}.{place}") for f in hits))
                for f in rep.findings:
                    self.assertNotIn("3.25", f.message)
                self.assertNotIn("3.25", rms.markdown(rms.draft(doc), "SYNTHETIC", "synthetic"))
                self.assertEqual(rms.draft(doc)["verdict"], "blocked")

    def test_a_value_elsewhere_in_the_spec_is_a_finding(self):
        source = {**SPEC["extension"]["systematics"][0], "name": "blinding offset"}
        for fields in ({"systematics": [{**source, "magnitude": 3.25}]}, {"notes": "The hidden offset is 3.25 MeV."},
                       {"notes": "hidden offset on the mass = 3.25 MeV"},
                       {"experiment_fields": {"synthetic:blinding_offset": 3.25}},
                       {"experiment_fields": {"synthetic:hidden_mass_offset_value": {"value": "3.25 MeV"}}}):
            with self.subTest(fields=fields):
                self.assertIn(GIVEN, [f[1] for f in added(OFFSET, **fields)])
        doc = spec(OFFSET)
        doc["objective"] = "SYNTHETIC: mass with a secret offset of 3.25 MeV"
        self.assertIn(("error", GIVEN, "$.objective"), findings(doc))

    def test_other_numbers_of_the_spec_are_no_value(self):
        plan = [{"test": "signal-injection", "sample": "simulation, hidden offset kept", "injected_values": [0, 1], "metric": "bias",
                 "threshold": 0.2, "action": "add as systematic"}]
        self.assertEqual(added({**OFFSET, "mask": {"intervals": [{"variable": "mass", "low": 5.2, "high": 5.3}],
                                                   "regions": ["window 5.2-5.3 GeV"]}, "unblinding_record_ref": None,
                                "procedure_ref": "note 2025-07, Sec. 3"}, method_validation_plan=plan,
                               notes="The fit runs with the hidden offset on 10 toy samples."), [])

    def test_after_unblinding_the_value_may_be_written(self):
        self.assertEqual(added({**OFFSET, "blinded": False}, notes="The hidden offset is 3.25 MeV."), [])

    def test_unknown_and_misspelled_keys(self):
        self.assertEqual(added({**OFFSET, "colour": "x"}), [("warning", "measurement.unknown_key", f"{B}.colour")])
        self.assertIn(("error", "measurement.misspelled_key", f"{B}.hidden_paramter"),
                      added({**without(OFFSET, "hidden_parameter"), "hidden_paramter": "mass"}))


class Salting(unittest.TestCase):
    def test_the_mask_and_the_procedure_are_needed(self):
        mask = ("error", "measurement.blinding_mask_missing", f"{B}.mask")
        procedure = ("error", "measurement.blinding_procedure_missing", f"{B}.procedure_ref")
        self.assertEqual(added(without(SALTING, "mask")), [mask])
        self.assertEqual(added(without(SALTING, "procedure_ref")), [procedure])
        self.assertEqual(added({"blinded": True, "mode": "salting"}), [mask, procedure])
        for value in ("", "tbd", None, 7.5):
            with self.subTest(value=value):
                self.assertIn(procedure, added({**SALTING, "procedure_ref": value}))
        self.assertEqual(added({**SALTING, "procedure_ref": "not-provided"}, ["blinding.procedure_ref"]),
                         [("unresolved", "measurement.input_unresolved", f"{B}.procedure_ref")])

    def test_the_salt_is_not_written_down(self):
        self.assertEqual(added({**SALTING, "mask": {"regions": ["which events are salt"]}}), [])
        for extra in ({"n_salt": 12}, {"notes": "12 salt events"}, {"mask": {"regions": ["12 salt events in the ROI"]}}):
            with self.subTest(extra=extra):
                self.assertIn(GIVEN, [f[1] for f in added({**SALTING, **extra})])
        self.assertIn(GIVEN, [f[1] for f in added(SALTING, notes="The data hold 12 salt events.")])


class NothingIsRelaxed(unittest.TestCase):
    def test_observed_stays_an_error_in_every_mode(self):
        for blinding in (OFFSET, SALTING, {"blinded": True, "mode": "region", "mask": MASK}):
            with self.subTest(mode=blinding["mode"]):
                doc = spec(blinding)
                doc["status"] = ["observed"]
                self.assertIn(("error", "measurement.blinded_observed", "$.status"), findings(doc))
                self.assertEqual(rms.draft(doc)["verdict"], "blocked")

    def test_the_injection_plan_rule_reads_blinded_only(self):
        plan = [{"test": "spurious-signal", "sample": "x", "metric": "x", "threshold": 1, "action": "x"}]
        for blinding in (OFFSET, SALTING):
            self.assertIn("methodval.injection_plan_missing",
                          [w["code"] for w in rms.draft(spec(blinding, method_validation_plan=plan))["warnings"]])

    def test_an_incomplete_mode_is_blocked_in_the_review(self):
        for blinding in (without(OFFSET, "hidden_parameter"), without(SALTING, "procedure_ref"), without(SALTING, "mask")):
            with self.subTest(blinding=blinding):
                self.assertEqual(rms.draft(spec(blinding))["verdict"], "blocked")

    def test_the_project_blinding_block_has_no_mode(self):
        """The project's block protects the data and stays closed: a mode there is refused, not ignored."""
        from contracts.project import BLINDING_KEYS
        self.assertNotIn("mode", BLINDING_KEYS)


if __name__ == "__main__":
    unittest.main()

"""Optional measurement-spec field blinding.mode (contracts 3.39.0): region, hidden-offset, salting. A spec without it
keeps its outcome; no mode relaxes another rule; a hidden value in the spec is a finding that never repeats the value.
All specs are SYNTHETIC."""
import copy
import json
import sys
import time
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


class HiddenValueText(unittest.TestCase):
    """What the search finds, what it leaves alone, and that no finding repeats the value."""
    NAMES = ("136Xe 0vbb half-life", "half-life of 76Ge", "half-life of ^{76}Ge", "2nubb half-life", "0νββ half-life of 136Xe",
             "sin^2 2theta_13", "muon g-2 anomaly a_mu", "tau_{1/2} of 136Xe", "T_1/2 of 14C", "mass of the 125 GeV Higgs boson",
             "offset on m (Run 2)", "BR(H->2 gamma)")
    VALUES = ("hidden offset = −3.25 MeV", "hidden offset (3.25 MeV)", "hidden offset ~3.25 MeV", "hidden offset ≈ 3.25 MeV",
              "hidden offset of about 3.25 MeV", "hidden offset by 3.25 MeV", "hidden offset equals 3.25", "hidden offset: 3.25",
              "The blinding offset, 3.25 MeV, is applied", "hidden constant offset on the fitted mass of 3.25 MeV",
              "blinding seed = 325", "The blinding seed is 325", "hidden value 3.25", "salt events: 12",
              "number of salt events is 12", "12 injected salt events", "12 salt events", "hidden  offset \n of 3.25 MeV")
    HARMLESS = ("The fit runs with the hidden offset on 10 toy samples.", "hidden offset 2 of the note",
                "hidden offset, tested on 100 toys", "the hidden offset is described in section 3",
                "10 toys with salt events", "salt events follow the procedure of 2025")

    def messages(self, doc):
        rep = report(doc)
        return " ".join(f"{f.path} {f.message}" for f in rep.findings) + rms.markdown(rms.draft(doc), "SYNTHETIC", "synthetic")

    def test_names_of_rare_event_parameters_are_no_value(self):
        for name in self.NAMES:
            with self.subTest(name=name):
                self.assertEqual(added({**OFFSET, "hidden_parameter": name}), [])

    def codes(self, blinding):
        return {code for _, code, _ in added(blinding)}

    def test_names_with_an_isotope_an_energy_or_a_flavour_count_are_no_value(self):
        for name in ("half-life of Xe-136", "half-life of Ge-76 (0vbb)", "0vββ rate in Te-130", "mass of the Σ(1385)",
                     "R(D*) at 13 TeV", "W boson mass (7 TeV data)", "electron (g-2)/2", "mass of the 3+1 sterile neutrino",
                     "delta_CP (3 flavour)"):
            with self.subTest(name=name):
                self.assertEqual(added({**OFFSET, "hidden_parameter": name}), [])
        for name in ("mass, offset 3.25 MeV", "Xe-136 half-life, 3.25", "offset B-3.25", "mass + 3.25"):
            with self.subTest(name=name):
                self.assertIn(GIVEN, self.codes({**OFFSET, "hidden_parameter": name}))

    def test_numbers_of_the_design_are_no_value(self):
        for extra in ({"custodians": 2}, {"procedure": "two-stage: 10 % of the events are open"},
                      {"unblinding_criteria": "p-value > 0.05 in all control regions"}):
            for blinding in (OFFSET, SALTING):
                with self.subTest(extra=extra, mode=blinding["mode"]):
                    self.assertNotIn(GIVEN, self.codes({**blinding, **extra}))
        for extra in ({"procedure": "the offset is 3.25 MeV"}, {"custodians": "A knows the seed: 325"}, {"scale": 2}):
            with self.subTest(extra=extra):
                self.assertIn(GIVEN, self.codes({**OFFSET, **extra}))

    def test_the_bounds_of_a_mask(self):
        for bounds in ({"low": 1.5, "high": 2.5}, {"min": 1.5, "max": 2.5}, {"range": [1.5, 2.5]}, {"edges": [1.5, 2.5]}):
            for variable, blinding, given in (("mass", OFFSET, False), ("mass", SALTING, False), ("time offset", SALTING, False),
                                              ("energy shift", SALTING, False), ("energy shift", OFFSET, True)):
                with self.subTest(bounds=bounds, variable=variable, mode=blinding["mode"]):
                    mask = {"intervals": [{"variable": variable, **bounds}]}
                    self.assertEqual(GIVEN in self.codes({**blinding, "mask": mask}), given)

    def test_a_short_value_leaves_the_paths_of_other_findings_alone(self):
        given, plain = spec({**OFFSET, "offset": 1}), spec(OFFSET)
        for document in (given, plain):
            document["extension"]["systematics"][1].pop("applied_via")
        paths = {f.path for f in report(plain).findings}
        self.assertIn("$.extension.systematics[1].applied_via", paths)
        self.assertLessEqual(paths, {f.path for f in report(given).findings})

    def test_the_value_in_another_form_is_not_repeated(self):
        for value, form in (("3,25", "3.25"), (0.0325, "3.25 %"), (1234567.0, "1.234567e+06"), ("3.250", "3.25")):
            twice = [{**SPEC["extension"]["systematics"][0], "name": f"x {form}"}] * 2
            with self.subTest(value=value, form=form):
                self.assertIn(f"x {form}", self.messages(spec(OFFSET, systematics=twice)))
                self.assertNotIn(f"x {form}", self.messages(spec({**OFFSET, "offset": value}, systematics=twice)))

    def test_many_values_are_withheld_quickly(self):
        doc = spec({**OFFSET, "notes": [f"{i}.25 MeV" for i in range(4000)]})
        start = time.perf_counter()
        self.assertGreaterEqual(sum(f.code == GIVEN for f in report(doc).findings), 4000)
        self.assertLess(time.perf_counter() - start, 10.0)

    def test_a_unit_is_no_isotope(self):
        for text in ("3MeV", "3 MeV", "5Hz", "mass, 76 GeV", "mass = 3Ge"):
            with self.subTest(text=text):
                self.assertIn(GIVEN, [f[1] for f in added({**OFFSET, "hidden_parameter": text})])

    def test_usual_forms_of_the_value_in_a_text_are_found(self):
        for text in self.VALUES:
            for blinding in (OFFSET, SALTING):
                with self.subTest(text=text, mode=blinding["mode"]):
                    self.assertIn(("error", GIVEN, "$.extension.notes"), added(blinding, notes=text))

    def test_other_numbers_near_the_words_are_left_alone(self):
        for text in self.HARMLESS:
            with self.subTest(text=text):
                self.assertNotIn(GIVEN, [f[1] for f in added(OFFSET, notes=text)])

    def test_a_reference_that_gives_the_value(self):
        for key, text in (("unblinding_record_ref", "offset 3.25 MeV"), ("procedure_ref", "seed 325")):
            self.assertIn(("error", GIVEN, f"{B}.{key}"), added({**OFFSET, key: text}))

    def test_dates_and_sections_in_the_blinding_block_are_no_value(self):
        for extra in ({"approved_on": "2026-12-01"}, {"notes": "fixed in 2025, see section 4"}):
            with self.subTest(extra=extra):
                self.assertNotIn(GIVEN, [f[1] for f in added({**OFFSET, **extra})])

    def test_no_message_path_or_review_repeats_the_value(self):
        systematic = SPEC["extension"]["systematics"][0]
        twice = [{**systematic, "name": "hidden offset 3.25 MeV"}] * 2
        for name, doc in {
                "mode": spec({"blinded": True, "mode": "hidden offset 3.25 MeV", "mask": MASK}),
                "key in blinding": spec({**OFFSET, "offset 3.25 MeV": "x"}),
                "nested key": spec({**OFFSET, "notes": {"offset 3.25 MeV": "x"}}),
                "key elsewhere": spec(OFFSET, experiment_fields={"synthetic:hidden_offset_3.25_MeV": "x"}),
                "repeated systematic": spec(OFFSET, systematics=twice),
                "status": {**spec(OFFSET), "status": ["hidden offset 3.25 MeV"]},
                "with a type error": {**spec({**OFFSET, "offset 3.25 MeV": "x"}), "status": 3}}.items():
            with self.subTest(place=name):
                self.assertNotIn("3.25", self.messages(doc))
                if name != "with a type error":
                    self.assertIn(GIVEN, [f.code for f in report(doc).findings])

    def test_a_long_text_is_searched_quickly(self):
        for text in ("hidden offset" + " " * 20000 + "value" + " " * 20000 + "x", "hidden offset" + "_" * 40000,
                     "hidden offset " * 4000, "blinding a " * 4000, "salt events " * 4000, "a" * 40000, "1" * 40000):
            start = time.perf_counter()
            report(spec({**OFFSET, "notes": text}, notes=text))
            self.assertLess(time.perf_counter() - start, 5.0, text[:20])


class ValueSearch(unittest.TestCase):
    """The tokenizer behind the search: values in words and other forms, and numbers that belong to something else."""
    FOUND = ("hidden offset of three MeV", "hidden offset (3)", "hidden offset [3.25 MeV]", "hidden offset -> 3.25", "hidden offset 1e-3",
             "hidden offset has the value 3.25 MeV", "hidden offset is roughly 3.25 MeV", "blinding phase 1.2 rad",
             "hidden offset, namely 3.4 MeV", "hidden offset, i.e. 3.4 MeV,", "hidden offset 1/3 MeV", "2.5 MeV blinding shift",
             "hidden offset on the X(3872) mass is 0.4 MeV", "hidden offset on sin2beta is 0.11", "salt fraction 3 %",
             "the blinding offset has been chosen to be 6 MeV", "The blinding offset turned out as 6.5 MeV",
             "The offset that we hide is 3.4 MeV", "mass shifted by +3.4 MeV (hidden)",
             "隐藏偏移量为 3.25 MeV", "盲化偏移 = 3.25 MeV", "隐藏偏移量为三 MeV", "The hiddenOffset is 3.25")
    LEFT = ("The hidden shift is applied to 1.5 fb^-1 of data", "hidden offset is 1 of 2 methods", "salt events of 2 kinds",
            "hidden offset is one of two methods", "hidden offset (Table 3)", "hidden offset with a width of 5 MeV",
            "hidden offset of the 125 GeV Higgs mass", "hidden offset of 13 TeV data", "hidden offset: 4-lepton mass",
            "hidden offset applied to 5 GeV electrons", "hidden offset [12]",
            "hidden offset applied; the fit error is 0.3 MeV", "signal region 5.2-5.3 GeV (blinded)", "blinding phase 2 starts in May",
            "the blinded value of the 95 % CL limit", "The hidden offset is described in arXiv:1234.5678")

    def test_values_in_words_and_other_forms_are_found(self):
        for text in self.FOUND:
            with self.subTest(text=text):
                self.assertIn(("error", GIVEN, "$.extension.notes"), added(OFFSET, notes=text))

    def test_numbers_of_something_else_are_left_alone(self):
        for text in self.LEFT:
            with self.subTest(text=text):
                self.assertNotIn(GIVEN, [f[1] for f in added(OFFSET, notes=text)])

    def test_a_key_in_camel_case_names_the_value(self):
        for key, given in (("hiddenOffset", True), ("blindingSeed", True), ("timeOffset", False), ("hidden_valley_mass", False)):
            with self.subTest(key=key):
                self.assertEqual(GIVEN in [f[1] for f in added(OFFSET, experiment_fields={f"synthetic:{key}": 3.25})], given)

    def test_a_name_joined_with_other_words(self):
        for name in ("m_hidden_offset", "delta_blinding_offset", "x_blinding_seed", "phi_s_blinding_offset", "B0_hidden_offset", "n_salt_events"):
            with self.subTest(name=name):
                self.assertIn(GIVEN, [f[1] for f in added(OFFSET, experiment_fields={f"synthetic:{name}": 3.25})])
                self.assertIn(GIVEN, [f[1] for f in added(OFFSET, notes=f"{name} = 3.25 MeV")])
        for text in ("m_offset = 3", "x_seed: 325", "offset 3 and more", "shift 3 chosen at random"):
            self.assertIn(GIVEN, [f[1] for f in added({**OFFSET, "procedure": text})])

    def test_words_after_the_value(self):
        for text in ("blinding seed = 325 generated by the custodian", "blinding seed: 325 was used", "hidden offset = 3 chosen at random",
                     "The blinding seed is 325 for all toys", "blinding seed is 325 toys", "blinding seed 325 generated by the custodian",
                     "hidden offset equals 3 units", "hidden offset: 3 units", "hidden offset is 3 chosen at random", "hidden offset of 3 7",
                     "hidden offset is 3.25 of the error", "hidden offset = 3 MeV Higgs mass", "hidden offset = 3 TeV data", "hidden offset is about 3 TeV data", "We set the hidden offset to 3.25 MeV",
                     "a hidden 3.1 MeV offset was applied", "hidden 2 GeV offset = 3",
                     "The hidden offset on the mass was changed to 3.25 MeV", "hidden offset on the mass by 3 MeV", "hidden offset value by 3",
                     "3 phi_blinding_offset = 7", "hidden offset -3 and more"):
            with self.subTest(text=text):
                self.assertIn(GIVEN, [f[1] for f in added(OFFSET, notes=text)])

    def test_a_measured_quantity_after_the_name(self):
        for text in ("hidden offset on the width is 3.25 MeV", "blinded value of the efficiency is 0.873", "blinding seed for the toys is 42",
                     "hidden offset in the signal window = 3.25 MeV", "hidden shift of the resolution is 0.3 MeV",
                     "hidden offset with an uncertainty is 3.25 MeV", "hidden offset for the luminosity: 0.02", "blinding seed = 2026-12-24"):
            with self.subTest(text=text):
                self.assertIn(GIVEN, [f[1] for f in added(OFFSET, notes=text)])

    def test_the_number_of_injected_events_in_the_design_texts(self):
        for text in ("12 injected signal events", "12 fake events are added", "Inject 12 fake signal events", "12 salt events"):
            for blinding in (SALTING, OFFSET):
                with self.subTest(text=text, mode=blinding["mode"]):
                    self.assertIn(GIVEN, [f[1] for f in added({**blinding, "procedure": text})])

    def test_design_texts_about_another_value(self):
        for text in ("the value of alpha_s is 0.118", "value of m_Z = 91.19 GeV", "seed threshold of 3 GeV", "the seed is a 128-bit number"):
            with self.subTest(text=text):
                self.assertNotIn(GIVEN, [f[1] for f in added({**OFFSET, "procedure": text})])
        for text in ("blinding seed is a 128-bit number", "the hidden shift is about ten times the error"):
            with self.subTest(text=text):
                self.assertNotIn(GIVEN, [f[1] for f in added(OFFSET, notes=text)])

    def test_an_exemption_covers_its_own_number_only(self):
        for text in ("hidden offset is 1 of 2 methods and it is 3.25 MeV", "hidden offset at 95 % CL is 3.25 MeV",
                     "hidden offset applied to 1.5 fb^-1 is 3.25 MeV", "hidden offset = 3 fb^-1", "hidden offset = 1 of 2"):
            with self.subTest(text=text):
                self.assertIn(GIVEN, [f[1] for f in added(OFFSET, notes=text)])

    def test_no_exemption_for_words_that_can_give_the_hidden_quantity(self):
        for text in ("12 of 340 salt events", "number of salt events is 12 of 340", "the salt events are 12 of 340 candidates",
                     "blinded p-value = 0.03", "the blinded p-value is 0.03", "blinded p-value 0.05", "hidden fit p-value = 0.05",
                     "hidden value with a width of 3.25 MeV", "the hidden value is 12 of 340", "hidden shift changes the luminosity to 139.2 fb^-1",
                     "hidden offset applied to 5.28 GeV mass", "the blinding seed we used is 2025-03", "blinding seed is 4711 bits",
                     "hidden offset is 95 % CL", "hidden offset of 5 % CL", "hidden offset of 3 TeV data"):
            for blinding in (OFFSET, SALTING):
                with self.subTest(text=text, mode=blinding["mode"]):
                    self.assertIn(GIVEN, [f[1] for f in added(blinding, notes=text)])
        for key, text in (("procedure", "we add 12 of 100 fake events"), ("procedure", "12 of 100 injected events"),
                          ("procedure", "12 of 340 salt events"), ("hidden_parameter", "p-value = 0.03"),
                          ("hidden_parameter", "secret shift phase\n3")):
            with self.subTest(text=text):
                self.assertIn(GIVEN, [f[1] for f in added({**OFFSET, key: text})])

    def test_the_exemptions_that_stay(self):
        for text in ("hidden offset is 1 of 2 methods", "salt events of 2 kinds", "hidden offset 2 of the note", "hidden offset for 139 fb^-1",
                     "hidden offset of 13 TeV data", "hidden offset applied to 5 GeV electrons", "hidden offset: 4-lepton mass",
                     "the blinded value of the 95 % CL limit", "hidden offset drawn from a Gaussian with a width of 5 MeV",
                     "blinding seed is a 128-bit number"):
            with self.subTest(text=text):
                self.assertNotIn(GIVEN, [f[1] for f in added(OFFSET, notes=text)])
        for key, text in (("unblinding_criteria", "p-value = 0.05"), ("notes", "approved in 2026-03"), ("hidden_parameter", "0nbb half-life")):
            with self.subTest(text=text):
                self.assertNotIn(GIVEN, [f[1] for f in added({**OFFSET, key: text})])

    def test_words_in_the_blinding_block(self):
        for key, text, given in (("hidden_parameter", "mass shifted by three MeV", True), ("hidden_parameter", "seven", True),
                                 ("hidden_parameter", "质量偏移三 MeV", True), ("procedure", "the seed is forty-two", True), ("procedure", "offset 2 of the note", False),
                                 ("hidden_parameter", "mass of the two-photon system", False),
                                 ("hidden_parameter", "one-prong tau mass", False), ("hidden_parameter", "five sigma excess", False),
                                 ("hidden_parameter", "upper limit at 90 % CL", False),
                                 ("hidden_parameter", "0nbb half-life of 82Se", False), ("notes", "fixed in March 2026", False),
                                 ("notes", "see note 2026-03, Sec. 4", False), ("notes", "approved by two custodians", False),
                                 ("unblinding_criteria", "a p-value of 0.05 or more", False)):
            with self.subTest(text=text):
                self.assertEqual(GIVEN in [f[1] for f in added({**OFFSET, key: text})], given)

    def test_the_search_runs_after_an_unrelated_type_error(self):
        for blinding, fields in (({**OFFSET, "offset": 3.25}, {}), (OFFSET, {"notes": "hidden offset of 3.25 MeV"})):
            doc = spec(blinding, **fields)
            doc["status"] = 3
            with self.subTest(fields=fields):
                self.assertIn("schema.type", [f[1] for f in findings(doc)])
                self.assertEqual([f[1] for f in findings(doc)].count(GIVEN), 1)
                self.assertEqual(rms.draft(doc)["verdict"], "blocked")
        doc = spec({"blinded": True, "mask": MASK, "offset": 3.25}, notes="hidden offset of 3.25 MeV")
        doc["status"] = 3
        self.assertNotIn(GIVEN, [f[1] for f in findings(doc)])

    def test_a_value_in_words_is_not_repeated(self):
        for value, form in (("three MeV", "three MeV"), ("three MeV", "Three  MeV"), ("twenty-five keV", "25 keV"), ("3 MeV", "3 MeV"),
                            ("one point five MeV", "1.5 MeV"), ("25 keV", "twenty-five keV"), ("3 keV", "three keV"),
                            ("three keV", "3 keV"), ("forty-two", "forty-two"), ("42", "forty-two"), ("12", "twelve"), ("seven", "seven"), ("0x1F", "0x1F"),
                            ("3 MeV", "3.0 MeV"), ("3.0 MeV", "3 MeV"), ("4×10^-3", "0.004"), ("3 %", "3 percent"), ("4×10^-3", "4×10^-3"), ("三 MeV", "三 MeV")):
            doc = spec(OFFSET, notes=f"hidden offset of {value}",
                       systematics=[{**SPEC["extension"]["systematics"][0], "name": f"x {form}"}] * 2)
            with self.subTest(value=value, form=form):
                shown = " ".join(f"{f.path} {f.message}" for f in report(doc).findings) + rms.markdown(rms.draft(doc), "SYNTHETIC", "x")
                self.assertIn(GIVEN, shown)
                self.assertNotIn(f"x {form}", shown)

    def test_long_texts_and_many_values_are_searched_quickly(self):
        for part in ("hidden offset is ", "three ", "minus ", "hidden 3 MeV ", "one point ", "offset used for ", "hidden offset (", "盲", "三",
                     "3 ", "hundred ", "nine hundred ", "1.", "1,1", "[1", "x_", "aB", "B0", "hidden offset of three MeV "):
            text = part * (40000 // len(part))
            start = time.perf_counter()
            report(spec({**OFFSET, "procedure": text, "hidden_parameter": text}, notes=text))
            self.assertLess(time.perf_counter() - start, 5.0, part)
        doc = spec(OFFSET, experiment_fields={"synthetic:x": [f"hidden offset of {i}.25 MeV" for i in range(4000)]})
        start = time.perf_counter()
        self.assertEqual(sum(f.code == GIVEN for f in report(doc).findings), 4000)
        self.assertLess(time.perf_counter() - start, 10.0)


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

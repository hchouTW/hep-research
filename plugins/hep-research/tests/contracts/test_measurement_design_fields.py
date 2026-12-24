"""Optional measurement-spec fields for cross-checks, method validation, extrapolated correction factors, proxy species,
block-wise correlation schemes and the radiative level, and the effects radiative_correction and relative_luminosity.
Only shapes, vocabularies and keys are checked here; the review rules that judge the content have their own tests. All
specs are SYNTHETIC."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from contracts import effect_catalog  # noqa: E402
from contracts.validate import Vocabulary, validate_artifact  # noqa: E402

SPEC = ROOT / "skills" / "hep-measurement" / "assets" / "worked-spec.cosmic-ray.synthetic.json"
EFFECTS = ("radiative_correction", "relative_luminosity")
ENUM_FIELDS = (("cross_checks", "kind"), ("cross_checks", "sigma_delta_method"), ("cross_checks", "outcome"),
               ("cross_checks", "disposition"), ("method_validation_plan", "test"))


def probe():
    """The worked spec with every optional design field filled."""
    doc = json.loads(SPEC.read_text(encoding="utf-8"))
    ext = doc["extension"]
    ext["observable"]["radiative_level"] = "born"
    ext["corrections"][0]["extrapolation"] = {
        "variable": "rigidity", "fit_families": ["constant", "linear-log"], "validation_region": {"low": 200, "high": 400},
        "start": 400, "max_range": 1000, "basis": "SYNTHETIC: control sample ends at 400 GV"}
    ext["corrections"][0]["proxy_species"] = ["proton"]
    ext["corrections"] += [{"effect_id": e, "category": e, "applied_in": "SYNTHETIC: measurement chain"} for e in EFFECTS]
    ext["systematics"][0]["proposed_scheme"] = [
        {"model": "full", "basis": "normalization", "variance_fraction": 0.5},
        {"model": "length", "length": 0.3, "basis": "slow trend", "variance_fraction": 0.5}]
    ext["cross_checks"] = [{"name": "second selection", "kind": "independent-analysis",
                            "sigma_delta_method": "poisson-bootstrap", "n_checks_in_family": 4,
                            "result_ref": "split.json", "outcome": "passed", "disposition": "passed-no-action"}]
    ext["method_validation_plan"] = [{"test": "signal-injection", "sample": "simulated background", "injected_values": [0, 1, 3],
                                      "metric": "bias over statistical sigma", "threshold": 0.2, "action": "add as systematic",
                                      "fixed_before_unblinding": True}]
    return doc


def findings(doc):
    return [(f.severity, f.code, f.path) for f in validate_artifact(doc, Vocabulary(), strict=True).findings]


def added(doc):
    """Findings that the unchanged worked spec does not have."""
    known = findings(json.loads(SPEC.read_text(encoding="utf-8")))
    return [f for f in findings(doc) if f not in known]


class DesignFields(unittest.TestCase):
    def test_every_field_together_adds_no_finding(self):
        self.assertEqual(added(probe()), [])

    def test_missing_markers_stay_with_the_unresolved_rule(self):
        for block, field in ENUM_FIELDS:
            for marker in ("unknown", "not-provided"):
                with self.subTest(field=field, marker=marker):
                    doc = probe()
                    doc["extension"][block][0][field] = marker
                    path = f"$.extension.{block}[0].{field}"
                    listed = doc.get("unresolved_inputs") or []
                    doc["unresolved_inputs"] = []
                    self.assertEqual([f for f in added(doc) if f[2] == path],
                                     [("error", "measurement.unresolved_not_listed", path)])
                    doc["unresolved_inputs"] = [*listed, f"{block}[0].{field}"]
                    self.assertEqual(added(doc), [("unresolved", "measurement.input_unresolved", path)])

    def test_value_outside_the_vocabulary_is_a_schema_enum_error_only(self):
        for block, field in ENUM_FIELDS:
            with self.subTest(field=field):
                doc = probe()
                doc["extension"][block][0][field] = "guess"
                self.assertEqual(added(doc), [("error", "schema.enum", f"$.extension.{block}[0].{field}")])

    def test_fields_judged_by_review_rules_are_type_only(self):
        doc = probe()
        doc["extension"]["observable"]["radiative_level"] = "partly"
        doc["extension"]["systematics"][0]["proposed_scheme"] = [{"model": "guess", "variance_fraction": 2}, {}]
        del doc["extension"]["method_validation_plan"][0]["threshold"]
        for key in ("start", "max_range"):
            del doc["extension"]["corrections"][0]["extrapolation"][key]
        self.assertEqual(added(doc), [])

    def test_free_text_scheme_stays_valid(self):
        doc = probe()
        doc["extension"]["systematics"][0]["proposed_scheme"] = "fully correlated, from the control sample"
        self.assertEqual(added(doc), [])

    def test_sub_keys_are_checked(self):
        def blocks(ext):
            return {"$.extension.cross_checks[0]": (ext["cross_checks"][0], "dispositon"),
                    "$.extension.method_validation_plan[0]": (ext["method_validation_plan"][0], "treshold"),
                    "$.extension.corrections[0].extrapolation": (ext["corrections"][0]["extrapolation"], "max_rage"),
                    "$.extension.systematics[0].proposed_scheme[1]": (ext["systematics"][0]["proposed_scheme"][1], "variance_fracton")}
        for path in blocks(probe()["extension"]):
            with self.subTest(path=path):
                doc = probe()
                item, near = blocks(doc["extension"])[path]
                item["colour"] = "x"
                item[near] = "x"
                self.assertCountEqual(added(doc), [("warning", "measurement.unknown_key", f"{path}.colour"),
                                                   ("error", "measurement.misspelled_key", f"{path}.{near}")])


class PolarizedAndRadiativeEffects(unittest.TestCase):
    def test_effects_are_in_the_catalog_and_in_the_vocabulary(self):
        catalog = effect_catalog.load_catalog()
        self.assertEqual(effect_catalog.check_catalog(catalog), [])
        effects = {e["effect_id"]: e for e in catalog["effects"]}
        terms = Vocabulary().core("response_corrections")
        for name in EFFECTS:
            self.assertTrue(effects[name]["description_required"])
            self.assertTrue(effects[name]["definition"])
            self.assertIn(name, terms)

    def test_a_correction_in_an_unlisted_category_is_still_refused(self):
        doc = probe()
        doc["extension"]["corrections"][-1]["category"] = "relative_polarization"
        self.assertEqual([f[1] for f in added(doc)], ["measurement.unknown_correction_category"])


if __name__ == "__main__":
    unittest.main()

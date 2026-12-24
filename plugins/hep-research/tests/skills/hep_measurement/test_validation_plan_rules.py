"""Review rules on cross_checks[] and method_validation_plan[] (hep-measurement strengthening, WP-A): each rule fires
alone on its defect spec, the allowed pairs of outcome and disposition are the documented ones, missing markers are left
to the validator, and specs without the fields keep their review. All specs are SYNTHETIC."""
import copy
import glob
import itertools
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-measurement" / "scripts"))
import review_measurement_spec as rms  # noqa: E402

SKILL = ROOT / "skills" / "hep-measurement"
SPEC = SKILL / "assets" / "worked-spec.cosmic-ray.synthetic.json"
OUTCOMES = ("passed", "inconclusive", "failed")
DISPOSITIONS = ("passed-no-action", "investigated-resolved", "real-effect-corrected", "folded-into-systematic",
                "inconclusive-recorded")
ALLOWED = {("passed", "passed-no-action"), ("inconclusive", "inconclusive-recorded"),
           ("inconclusive", "investigated-resolved"), ("failed", "investigated-resolved"),
           ("failed", "real-effect-corrected"), ("failed", "folded-into-systematic")}


def spec(blinded=False, unresolved=(), **fields):
    doc = json.loads(SPEC.read_text(encoding="utf-8"))
    doc["extension"].update(fields)
    if not blinded:  # the worked spec is blinded, with a valid mask
        doc["extension"]["blinding"] = {"blinded": False}
    doc["unresolved_inputs"] = list(doc.get("unresolved_inputs") or []) + list(unresolved)
    return doc


def check(outcome=None, disposition=None):
    entry = {"name": "second selection", "kind": "independent-analysis", "sigma_delta_method": "poisson-bootstrap",
             "n_checks_in_family": 4, "result_ref": "synthetic.json", "outcome": outcome, "disposition": disposition}
    return {k: v for k, v in entry.items() if v is not None}


def entry(kind="signal-injection", **changes):
    out = {"test": kind, "sample": "simulated background", "injected_values": [0, 1, 3], "metric": "bias/sigma",
           "threshold": 0.2, "action": "change the model", "fixed_before_unblinding": True}
    out.update(changes)
    return {k: v for k, v in out.items() if v is not None}


def codes(doc):
    review = rms.draft(doc)
    return sorted([d["code"] for d in review["defects"]] + [w["code"] for w in review["warnings"]]
                  + [u["code"] for u in review["unresolved"]])


class Rules(unittest.TestCase):
    def assert_adds(self, doc, expected, blinded=False):
        """The spec has exactly the expected codes on top of the same spec without the new fields."""
        base = codes(spec(blinded=blinded))
        self.assertEqual([c for c in base if c.startswith("schema.")], [])  # a shape error would silence the rules
        got = codes(doc)
        for c in base:
            self.assertIn(c, got)
            got.remove(c)
        self.assertEqual(got, sorted(expected))

    def test_every_pair(self):
        for outcome, disposition in itertools.product(OUTCOMES, DISPOSITIONS):
            pair = (outcome, disposition)
            expected = [] if pair in ALLOWED else ["crosscheck.passed_folded_into_systematic"] \
                if pair == ("passed", "folded-into-systematic") else ["crosscheck.disposition_mismatch"]
            with self.subTest(pair=pair):
                self.assert_adds(spec(cross_checks=[check(*pair)]), expected)

    def test_severity_is_warning(self):
        for disposition in ("folded-into-systematic", "real-effect-corrected"):
            self.assertEqual([f[0] for f in rms.cross_check_findings({"cross_checks": [check("passed", disposition)]})],
                             ["warning"])

    def test_missing_values_are_left_to_the_validator(self):
        for outcome, disposition in ((None, "folded-into-systematic"), ("passed", None), ("unknown", "passed-no-action"),
                                     ("passed", "unknown"), ("not-provided", "not-provided"), ("guessed", "passed-no-action"),
                                     ("passed", "guessed")):
            with self.subTest(outcome=outcome, disposition=disposition):
                self.assertEqual(rms.cross_check_findings({"cross_checks": [check(outcome, disposition)]}), [])

    def test_threshold_missing(self):
        for blank in (None, "", "  "):
            with self.subTest(threshold=blank):
                self.assert_adds(spec(method_validation_plan=[entry(threshold=blank)]), ["methodval.threshold_missing"])
        self.assertEqual([f[0] for f in rms.method_validation_findings({"method_validation_plan": [entry(threshold="")]})],
                         ["error"])
        for given in (0.2, 0, "bias below 20% of the statistical error"):
            with self.subTest(threshold=given):
                self.assert_adds(spec(method_validation_plan=[entry(threshold=given)]), [])

    def test_threshold_marker_is_left_to_the_validator(self):
        for marker in ("unknown", "not-provided"):
            doc = spec(method_validation_plan=[entry(threshold=marker)],
                       unresolved=["extension.method_validation_plan[0].threshold"])
            with self.subTest(marker=marker):
                self.assert_adds(doc, ["measurement.input_unresolved"])

    def test_injection_plan_missing(self):
        spurious = entry("spurious-signal")
        self.assert_adds(spec(blinded=True, method_validation_plan=[spurious]), ["methodval.injection_plan_missing"], True)
        self.assert_adds(spec(method_validation_plan=[spurious]), [])
        for kind in ("signal-injection", "chain-closure", "blinding-compatibility"):
            with self.subTest(test=kind):
                self.assert_adds(spec(blinded=True, method_validation_plan=[spurious, entry(kind)]), [], True)
        for marker in ("unknown", "not-provided"):
            doc = spec(blinded=True, method_validation_plan=[entry(marker)],
                       unresolved=["extension.method_validation_plan[0].test"])
            with self.subTest(test=marker):
                self.assert_adds(doc, ["measurement.input_unresolved"], True)
        ext = {"blinding": {"blinded": True}, "method_validation_plan": [spurious]}
        self.assertEqual([f[0] for f in rms.method_validation_findings(ext)], ["warning"])

    def test_every_entry_is_read(self):
        found = rms.cross_check_findings({"cross_checks": [check("passed", "passed-no-action"),
                                                           check("passed", "folded-into-systematic")]})
        self.assertEqual([f[2] for f in found], ["$.extension.cross_checks[1]"])
        found = rms.method_validation_findings({"method_validation_plan": [entry(), entry(threshold="")]})
        self.assertEqual([f[2] for f in found], ["$.extension.method_validation_plan[1]"])

    def test_no_plan_no_finding(self):
        doc = json.loads((ROOT / "contracts/fixtures/artifacts/valid/measurement_v26.json").read_text(encoding="utf-8"))
        self.assertTrue(doc["extension"]["blinding"]["blinded"])
        self.assertEqual([c for c in codes(doc) if c.startswith(("methodval.", "crosscheck."))], [])

    def test_malformed_fields_do_not_crash(self):
        for value in (None, "text", 3, {}, [], [None], ["text"], [{}], [{"outcome": ["passed"], "disposition": {}}]):
            with self.subTest(value=value):
                rms.draft(spec(cross_checks=value, method_validation_plan=value))

    def test_existing_specs_unchanged(self):
        n = 0
        for p in sorted(glob.glob(str(ROOT / "**" / "*.json"), recursive=True)):
            try:
                doc = json.loads(Path(p).read_text(encoding="utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            if not (isinstance(doc, dict) and doc.get("artifact_type") == "measurement-spec"):
                continue
            if {"cross_checks", "method_validation_plan"} & set(doc.get("extension") or {}):
                continue  # specs written to declare the fields are not "existing" specs
            n += 1
            with self.subTest(spec=p):
                self.assertEqual(rms.draft(copy.deepcopy(doc)), rms.draft(
                    copy.deepcopy(doc), cross_check_checks=False, method_validation_checks=False))
        self.assertGreater(n, 3)


class Documentation(unittest.TestCase):
    def setUp(self):
        self.text = (SKILL / "references" / "analysis-validation.md").read_text(encoding="utf-8")

    def test_documented_pairs_are_the_checked_ones(self):
        rows = re.findall(r"^\| `(passed|inconclusive|failed)` \| (.+) \|$", self.text, re.M)
        documented = {(o, d) for o, cell in rows for d in re.findall(r"`([a-z-]+)`", cell)}
        self.assertEqual(documented, ALLOWED)
        self.assertEqual({(o, d) for o, ds in rms.CROSS_CHECK_DISPOSITIONS.items() for d in ds}, ALLOWED)

    def test_vocabulary_matches_the_schema(self):
        ext = json.loads((ROOT / "contracts/schemas/ext_measurement_spec.json").read_text(encoding="utf-8"))["properties"]
        markers = {"unknown", "not-provided"}
        props = ext["cross_checks"]["items"]["properties"]
        self.assertEqual(set(props["outcome"]["enum"]) - markers, set(OUTCOMES))
        self.assertEqual(set(props["disposition"]["enum"]) - markers, set(DISPOSITIONS))
        tests = set(ext["method_validation_plan"]["items"]["properties"]["test"]["enum"]) - markers
        self.assertEqual(tests - set(rms.METHOD_TESTS_WHILE_BLINDED), {"spurious-signal"})
        guide = (SKILL / "assets" / "measurement_spec.template.md").read_text(encoding="utf-8")
        for name in tests | set(props["sigma_delta_method"]["enum"]) - markers:
            with self.subTest(name=name):
                self.assertIn(f"`{name}`", self.text)
                self.assertIn(f"`{name}`", guide)


if __name__ == "__main__":
    unittest.main()

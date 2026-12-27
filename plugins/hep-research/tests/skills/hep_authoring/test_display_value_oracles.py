"""Oracles for sci-fixes RC-A2, RC-A5 and RC-A6 through audit_communication() and audit_claims(), older than the fixes.

The project is the synthetic golden scenario of comm_fixtures: a ratio R = 1.02 +/- 0.05. Expected verdicts use integer
arithmetic on counts of the last digit; no function of the checked library computes them."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from tests.skills.hep_authoring import comm_fixtures as fx

SCRIPTS = fx.PLUGIN / "skills" / "hep-authoring" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from communication_lib.audit import audit_communication  # noqa: E402
from communication_lib.claims import audit_claims  # noqa: E402
from contracts.communication_project import resolve_context  # noqa: E402

POLICY = json.loads((SCRIPTS.parent / "assets" / "reporting-policies.json").read_text(encoding="utf-8"))


def fixed(count, digits):
    """The text of count / 10**digits (count >= 0), written digit by digit."""
    text = str(count).rjust(digits + 1, "0")
    return f"{text[:-digits]}.{text[-digits:]}" if digits else text


class DisplayedValues(unittest.TestCase):
    def setUp(self):
        self.project_root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.project_root, ignore_errors=True)
        self.p = fx.build_project(self.project_root / "project")
        self.doc = fx.clone(self.p["doc"])

    def context(self, source, shown, rounding):
        """The record with a source value and one display value of claim C1, written to the project."""
        if source is not None:
            self.p["obs"].write_text(json.dumps(fx.observed_result(source)))
            self.doc["inputs"][0]["sha256"] = fx.sha(self.p["obs"])
        for occ in self.doc["extension"]["occurrences"]:
            if occ["claim_id"] == "claim:C1":
                occ["value"] = {"value": shown, "unit": "1"}
                if rounding is not None:
                    occ["value"]["rounding"] = rounding
        fx.refresh_assessments(self.doc)
        fx.write(self.p["record"], self.doc)
        return json.loads(self.p["record"].read_text()), resolve_context(self.p["record"], self.p["root"])

    def mismatch(self, source, shown, rounding):
        """True when audit_claims reports the display as an error against its source."""
        record, context = self.context(source, shown, rounding)
        return any(f["code"] == "occurrence.value_mismatch" and f["severity"] == "error"
                   for f in audit_claims(record, context, POLICY)["findings"])

    def test_a_declared_value_passes_only_when_the_passage_prints_that_number(self):
        """RC-A2, exhaustive over a stated domain: every display 0.0 to 1.2 with one decimal, 0.00 to 1.20 with two
        and 1.001 to 1.040 without 1.020 with three (173 texts; whether 1.02
        prints 1.020 is a later rule, RC-A2b). Each passage of claim C1 prints two numbers, 1.02 and 0.05, so in
        thousandths a display is right exactly when its count is 1020 or 50; the manuscript check must exit 0 then
        and 1 otherwise. A substring is not the number: 1.0 is not 1.02."""
        displays = [(n, 1) for n in range(13)] + [(n, 2) for n in range(121)] + [(n, 3) for n in range(1001, 1041) if n != 1020]
        self.assertEqual(len(displays), 173)
        wrong = []
        for count, digits in displays:
            shown = fixed(count, digits)
            record, context = self.context(None, shown, "decimals:2")
            code = audit_communication(record, context, checks="manuscript")["exit_code"]
            if code != (0 if count * 10 ** (3 - digits) in (1020, 50) else 1):
                wrong.append((shown, code))
        self.assertEqual(wrong, [], "displays with the wrong exit code")

    def test_without_a_rule_a_display_that_is_no_rounding_of_the_source_is_an_error(self):
        """RC-A5, exhaustive over a stated domain: every source 1.000 to 1.050 in steps of 0.001 with every display of
        two decimals within two last-digit steps and of one decimal within one step. In thousandths, a display is a
        rounding of the source when it is nearer than half a step, or exactly half a step away and the upper (round
        half up) or the even (round half even) neighbor."""
        wrong, checked = [], 0
        for source in range(1000, 1051):
            for digits, step, reach in ((2, 10, 2), (1, 100, 1)):
                for count in range(source // step - reach, source // step + reach + 1):
                    away = 2 * abs(source - count * step)
                    tie = away == step and (count * step > source or count % 2 == 0)
                    checked += 1
                    if self.mismatch(fixed(source, 3), fixed(count, digits), None) != (not (away < step or tie)):
                        wrong.append((source, fixed(count, digits)))
        self.assertEqual((checked, len(wrong), wrong[:5]), (51 * 8, 0, []))

    def test_a_declared_rule_rounds_half_up(self):
        """RC-A6, exhaustive over a stated domain: every source 1.000 to 1.100 in steps of 0.001 under decimals:2,
        decimals:1, significant:3 and significant:2, with the two neighboring displays. In thousandths the right
        display is (2 source + step) // (2 step), round half up as the rule states; it must pass, the other neighbor
        must be an error."""
        wrong, ties = [], 0
        for source in range(1000, 1101):
            for rule, digits, step in (("decimals:2", 2, 10), ("significant:3", 2, 10), ("decimals:1", 1, 100),
                                       ("significant:2", 1, 100)):
                right = (2 * source + step) // (2 * step)
                ties += 2 * (source % step) == step
                for count in (source // step, source // step + 1):
                    if self.mismatch(fixed(source, 3), fixed(count, digits), rule) != (count != right):
                        wrong.append((source, rule, fixed(count, digits)))
        self.assertEqual((ties, len(wrong), wrong[:5]), (2 * 10 + 2, 0, []))


if __name__ == "__main__":
    unittest.main()

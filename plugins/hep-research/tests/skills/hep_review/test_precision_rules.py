"""The must-state points of finding classes, triage, verification and the report's layers, in their one home each."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "skills" / "hep-review" / "scripts"):
    sys.path.insert(0, str(p))

REF = Path(__file__).resolve().parents[3] / "skills" / "hep-review" / "references"


def text(name: str) -> str:
    return " ".join((REF / name).read_text("utf-8").split())


class MustState(unittest.TestCase):
    def test_classes_and_verification(self):
        t = text("evidence-and-adjudication.md")
        for x in ("## Finding, query or observation", "`[query: material]`", "`[observation]`",
                  "**A query passes three tests before it is written**", "not written, and not moved to another class",
                  "is a limit of the review, not a query", "Name it once under `missing_inputs`",
                  "An absence is a finding when a number or claim needs what is missing", "**Severity.** `major`:",
                  "`minor`: wrong, but", "never becomes `supported` because a finding was given another class",
                  "## Verification of major findings", "`adoption_policy.verification_required`",
                  "None is deleted", "counts against the dispatch limit"):
            self.assertIn(x, t, x)

    def test_triage_and_layers(self):
        t = text("workflow-and-tiers.md")
        for x in ("`applies`", "`not-applicable`", "`covered-elsewhere`", "is named under `missing_inputs`",
                  "never reported as checked", "under 1,500 words", "split by section", "one obligation per source",
                  "R0 writes no obligations", "### The report's layers", "--triage"):
            self.assertIn(x, t, x)

    def test_triage_keeps_separate_questions_separate(self):
        t = text("workflow-and-tiers.md")
        self.assertNotIn("Rows about the same sentences share one obligation", t)
        for x in ("One obligation per claim of the abstract and conclusions", "per inference pattern that applies",
                  "Merge two rows only when they ask the same question of the same sentences"):
            self.assertIn(x, t, x)

    def test_an_overstated_claim_is_a_finding_and_a_card_gap_hides_nothing_on_the_page(self):
        t = text("evidence-and-adjudication.md")
        self.assertIn("**A claim that says more than its support is a finding, never an observation**", t)
        from hep_review_support import coordinator as K
        self.assertIn("A claim that says more than its support", K.PACKET)
        m = text("domains/manuscript.md")
        self.assertIn("A card gap never removes a check the page allows", m)

    def test_a_verifier_refutes_the_defect_not_a_detail(self):
        from hep_review_support import coordinator as K
        packet = " ".join(K.VERIFIER_PACKET.split())
        for t in (packet, text("evidence-and-adjudication.md")):
            self.assertIn("wrong detail", t)
            self.assertIn("under another obligation", t)
        self.assertIn("start the reason with `Correction:`", packet)


if __name__ == "__main__":
    unittest.main()

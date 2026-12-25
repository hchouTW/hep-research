"""The must-state points of finding classes, triage, verification and the report's layers, in their one home each."""
from __future__ import annotations

import unittest
from pathlib import Path

REF = Path(__file__).resolve().parents[3] / "skills" / "hep-review" / "references"


def text(name: str) -> str:
    return " ".join((REF / name).read_text("utf-8").split())


class MustState(unittest.TestCase):
    def test_classes_and_verification(self):
        t = text("evidence-and-adjudication.md")
        for x in ("## Finding, query or observation", "`[query: material]`", "`[query: minor]`", "`[observation]`",
                  "An absence is a finding when a number or claim needs what is missing", "**Severity.** `major`:",
                  "`minor`: wrong, but", "never becomes `supported` because a finding was given another class",
                  "## Verification of major findings", "`adoption_policy.verification_required`",
                  "None is deleted", "counts against the dispatch limit"):
            self.assertIn(x, t, x)

    def test_triage_and_layers(self):
        t = text("workflow-and-tiers.md")
        for x in ("`applies`", "`not-applicable`", "`covered-elsewhere`", "is a material query",
                  "never reported as checked", "under 1,500 words", "split by section", "one obligation per source",
                  "R0 writes no obligations", "### The report's layers", "--triage"):
            self.assertIn(x, t, x)


if __name__ == "__main__":
    unittest.main()

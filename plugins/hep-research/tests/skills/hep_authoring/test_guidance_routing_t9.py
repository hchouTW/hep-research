"""paper-quality T9 review fixes (area: guidance and routing). Textual regressions that pin the routing sentences and
the scoped wording rules a reader acts on: the manuscript-review entry and its terminating chain, the lens engine's
scope in the Owns line, where a theory paper's interpretation lives, one home for the citation-stuffing rule, and the
wording rules whose earlier form was broader than their purpose. They pin meaning-bearing phrases, not prose style."""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
AUTH = PLUGIN / "skills" / "hep-authoring"
REF = AUTH / "references"
CIT = PLUGIN / "skills" / "hep-citations"


def flat(path: Path) -> str:
    """Wrapped Markdown lines joined, so a sentence can be matched across a line break."""
    return re.sub(r"\n(?![-\d#|])\s*", " ", path.read_text(encoding="utf-8"))


class ManuscriptReviewEntry(unittest.TestCase):
    """Maintainer F4, F8, F9: a recorded review of a draft's citations enters through hep-authoring; the chain ends."""

    def test_hep_citations_routes_a_recorded_draft_review_via_hep_authoring(self):
        for path in (CIT / "SKILL.md", CIT / "README.md"):
            rows = [r for r in path.read_text(encoding="utf-8").splitlines() if r.startswith("| A recorded review")]
            with self.subTest(path.name):
                self.assertEqual(len(rows), 1)
                target = rows[0].split("|")[2]
                self.assertTrue(target.strip().startswith("hep-authoring"), target)

    def test_routing_contract_has_the_manuscript_review_chain(self):
        t = (PLUGIN / "docs" / "routing-contract.md").read_text(encoding="utf-8")
        chains = t.split("## Handoff chains (must terminate)", 1)[1].split("\n## ", 1)[0]
        self.assertRegex(chains, r"MR1 hep-authoring -> hep-citations -> hep-authoring -> hep-review\s+\(ends: review "
                                 r"report with its computed tier\)")
        self.assertNotIn("hep-citations -> hep-review", chains)  # N-rr-4: the audit returns to hep-authoring
        self.assertIn("it never returns to hep-authoring", re.sub(r"\s+", " ", chains))

    def test_routing_contract_names_no_driver_of_the_review(self):
        t = (PLUGIN / "docs" / "routing-contract.md").read_text(encoding="utf-8")
        self.assertNotIn("drives this review", t)
        self.assertNotIn("driven through hep-review", t)
        self.assertIn("the review, its dispatch and its tier are hep-review's", t)


class LensEngineScope(unittest.TestCase):
    """Maintainer F10: the Owns line and description scope the lens engine away from manuscripts."""

    def test_owns_line_and_description(self):
        text = (AUTH / "SKILL.md").read_text(encoding="utf-8")
        owns = next(line for line in text.splitlines() if line.startswith("**Owns:**"))
        self.assertIn("independent review of a design note, handover note or other plain-text draft", owns)
        self.assertIn("a manuscript: recorded review via hep-review", owns)
        self.assertNotIn("independent review of a draft by", text)


class InterpretationPlacement(unittest.TestCase):
    """Maintainer F11, physics F6, F11: a Conclusions section that holds the interpretation is that section."""

    def test_theory_conclusions_hold_the_interpretation(self):
        t = flat(REF / "paper-structure.md")
        self.assertIn("| Theory and phenomenology | a Discussion, or a Conclusions section that holds the interpretation |",
                      t)
        self.assertIn("Where the Conclusions hold the interpretation (a theory paper without a Discussion), they are "
                      "that section", t)

    def test_thesis_closing_chapter_may_argue_a_synthesis(self):
        t = flat(REF / "paper-genre-variants.md")
        self.assertNotIn("without adding new interpretation", t)
        self.assertIn("an interpretation that combines chapters is argued there", t)


class OneHomeForCitationStuffing(unittest.TestCase):
    """Maintainer F12: the rule lives in paper-structure.md's related-work section."""

    def test_bibliography_links_the_rule(self):
        t = (REF / "citations-and-bibliography.md").read_text(encoding="utf-8")
        self.assertIn("paper-structure.md#related-work-and-literature-reviews-synthesis-not-a-list", t)
        self.assertNotIn("four or more references", t)
        self.assertIn("four or more references", (REF / "paper-structure.md").read_text(encoding="utf-8"))


class ScopedWordingRules(unittest.TestCase):
    """Physics F2, F3, F4(d), F8, F10: rules narrowed to their purpose; a missing number is a draft marker."""

    def test_quadrature_ban_targets_the_difference_only(self):
        t = flat(REF / "scientific-style.md")
        self.assertNotIn("a combined uncertainty in quadrature", t)
        self.assertIn("the uncertainty of a difference combined in quadrature for a compatibility claim", t)

    def test_missing_compatibility_is_a_marker_not_paper_text(self):
        for name in ("scientific-style.md", "paper-structure.md"):
            t = flat(REF / name)
            with self.subTest(name):
                self.assertNotIn("compatibility not evaluated", t)
                self.assertNotIn("compatibility was not evaluated", t)
                self.assertIn("`[VALUE NEEDED: compatibility (hep-statistics)]`", t)
                self.assertIn("no agreement word", t)

    def test_introduction_accepts_a_literature_record(self):
        t = flat(REF / "paper-structure.md")
        self.assertIn("or a literature record; without either, write `[CITATION NEEDED: ...]`", t)
        self.assertIn("still need a positioning verdict", t)

    def test_theory_layer_one(self):
        self.assertIn("the calculated result, its order and its validity domain", flat(REF / "paper-structure.md"))

    def test_common_systematics_cancel_only_when_fully_correlated_multiplicative(self):
        self.assertNotIn("(and cancel in relative variations)", flat(REF / "paper-genre-variants.md"))
        self.assertIn("fully correlated multiplicative ones cancel", flat(REF / "paper-genre-variants.md"))


class BlueprintItemTexts(unittest.TestCase):
    """Physics F9, F10: comparison items naming earlier measurements say where their values and compatibility come
    from; the common-systematics item is scoped."""

    def items(self):
        blueprints_doc = json.loads((AUTH / "assets" / "paper-blueprints.json").read_text(encoding="utf-8"))
        out = []

        def walk(node):
            if isinstance(node, dict):
                if "id" in node and "description" in node:
                    out.append(node)
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)
        walk(blueprints_doc)
        return out

    def test_comparisons_with_measurements_name_their_sources(self):
        found = 0
        for it in self.items():
            d = it["description"]
            if it["id"] == "comparison" and re.search(r"(previous|earlier|other) measurements|reference series", d):
                found += 1
                with self.subTest(d):
                    self.assertIn("hep-citations records", d)
                    self.assertIn("compatibility from hep-statistics", d)
        self.assertGreaterEqual(found, 4)

    def test_time_dependent_systematics_item(self):
        d = next(it["description"] for it in self.items() if it["id"] == "time-dependent-systematics")
        self.assertIn("fully correlated multiplicative ones cancel", d)


if __name__ == "__main__":
    unittest.main()

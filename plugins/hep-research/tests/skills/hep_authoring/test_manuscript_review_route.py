"""paper-quality A6 and A7: textual regressions over the shipped Markdown that pin how a request reaches its
reference (the SKILL.md Workflow read step, the Resources rows) and the manuscript-review route to hep-review's
manuscript and citations cards. They pin routing sentences a reader acts on, not prose style."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SKILL = PLUGIN / "skills" / "hep-authoring"
REF = SKILL / "references"


def flat(path: Path) -> str:
    """Wrapped Markdown lines joined, so a sentence can be matched across a line break."""
    return re.sub(r"\n(?![-\d#|])", " ", path.read_text(encoding="utf-8"))


def section(text: str, heading: str) -> str:
    return text.split(heading, 1)[1].split("\n## ", 1)[0]


class WorkflowReadStep(unittest.TestCase):
    """A7: the Workflow makes reading a reference part of the procedure, not a choice of a Resources row."""

    def setUp(self):
        self.workflow = section(flat(SKILL / "SKILL.md"), "## Workflow")

    def test_paper_scale_task_reads_planning_first_and_keeps_the_plan(self):
        self.assertRegex(self.workflow, r"\[planning\]\(references/paper-planning\.md\) first")
        self.assertIn("`paper-plan.json`", self.workflow)

    def test_section_reads_the_brief(self):
        self.assertRegex(self.workflow, r"A section: the \[brief\]\(references/paper-argument-design\.md\)")

    def test_manuscript_review_reads_the_review_route(self):
        self.assertIn("[reviewing](references/reviewer-style-assessment.md)", self.workflow)

    def test_short_text_is_exempt(self):
        self.assertRegex(self.workflow, r"Before writing a paragraph or more, read its reference")


class ResourcesRows(unittest.TestCase):
    """A7: one row for planning, one for manuscript checks and review; the lens engine row excludes manuscripts."""

    def setUp(self):
        self.rows = [r for r in section((SKILL / "SKILL.md").read_text(encoding="utf-8"), "## Resources").splitlines()
                     if r.startswith("| ")]

    def row(self, start: str) -> str:
        found = [r for r in self.rows if r.startswith("| " + start)]
        self.assertEqual(len(found), 1, start)
        return found[0]

    def test_planning_row(self):
        r = self.row("Planning a paper")
        for token in ("references/paper-planning.md", "paper-argument-design.md", "`check_paper_plan.py`"):
            self.assertIn(token, r)

    def test_manuscript_checks_and_review_row(self):
        r = self.row("Manuscript checks and review")
        for token in ("references/reviewer-style-assessment.md", "hep-review", "--structure", "--numbers"):
            self.assertIn(token, r)

    def test_lens_engine_row_is_not_for_manuscripts(self):
        r = self.row("Independent review")
        self.assertIn("not a manuscript", r)
        self.assertIn("references/independent-review.md", r)


class ManuscriptReviewRoute(unittest.TestCase):
    """A6: depth R0/R1/R2, the cards as the single home of the questions, the kernel's tier, no no-defect summary."""

    def setUp(self):
        self.t = flat(REF / "reviewer-style-assessment.md")

    def test_links_both_cards(self):
        for card in ("manuscript.md", "citations.md"):
            self.assertIn(f"../../hep-review/references/domains/{card}", self.t)

    def test_depths(self):
        for depth in ("R0 referee-style read", "R1 recorded review", "R2 independent review"):
            self.assertIn(depth, self.t)
        self.assertIn("never a no-defect summary", self.t)

    def test_tier_is_the_kernels(self):
        self.assertIn("The tier is the kernel's.", self.t)
        self.assertRegex(self.t, r"never declare it")

    def test_mock_referee_is_a_judgement(self):
        self.assertRegex(self.t, r"It is a judgement, not a recorded review, unless the user asks for a record")

    def test_missing_inputs_and_done_when(self):
        self.assertIn("## Missing inputs", self.t)
        sections = re.split(r"\n## ", (REF / "reviewer-style-assessment.md").read_text(encoding="utf-8"))[1:]
        for s in sections:
            with self.subTest(section=s.splitlines()[0]):
                self.assertIn("**Done when", s)

    def test_lens_engine_scope(self):
        ir = flat(REF / "independent-review.md")
        self.assertRegex(ir, r"its lens engine serves design notes, handover notes and other plain-text deliverables")
        self.assertIn("(reviewer-style-assessment.md)", ir)
        readme = (SKILL / "README.md").read_text(encoding="utf-8")
        self.assertRegex(readme, r"lens engine.*(design notes|plain-text).*manuscript", "README states the lens scope")



class InferencePatternsOneHome(unittest.TestCase):
    """T9 F2: the inference-pattern questions live in hep-review's manuscript card; the writer side links them and
    neither copy restates a hep-statistics number."""

    CARD = PLUGIN / "skills" / "hep-review" / "references" / "domains" / "manuscript.md"
    LINK = "../../hep-review/references/domains/manuscript.md#inference-patterns"

    def test_argument_design_links_the_card_and_restates_nothing(self):
        t = section((REF / "paper-argument-design.md").read_text(encoding="utf-8"), "## Inference patterns")
        self.assertIn(self.LINK, t)
        for restated in ("Peelle", "2.30", "flip-flop", "Wilks", "secondary-to-primary", "credible interval"):
            self.assertNotIn(restated, t, restated)
        self.assertIn("**Done when", t)

    def test_astroparticle_questions_link_the_shared_patterns(self):
        t = section((REF / "astroparticle-and-cosmic-ray-papers.md").read_text(encoding="utf-8"),
                    "## Interpretation questions referees ask")
        self.assertIn(self.LINK, t)
        self.assertNotIn("full bin-to-bin covariance", t)

    def test_card_links_hep_statistics_for_the_methods(self):
        t = section(self.CARD.read_text(encoding="utf-8"), "## Inference patterns")
        # N-rr-2: hep-statistics states no per-dimension threshold, so the card is the home of this one value
        self.assertEqual(t.count("2.30"), 1)
        self.assertIn("(Δχ² = 2.30, not 1, for a two-parameter 68 % region)", t)
        self.assertIn("biasing the fit low", t)
        for target in ("inference-recipes.md#profile-likelihood", "inference-recipes.md#look-elsewhere",
                       "combinations.md#multiplicative-uncertainties-peelles-pertinent-puzzle"):
            self.assertIn(target, t, target)
        self.assertIn("one home", t)


if __name__ == "__main__":
    unittest.main()

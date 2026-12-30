"""hep-review manuscript and citations domain cards (paper-quality RV1): the existing card shape, the must-state points,
links to the homes of rules instead of restating them, and registry and index entries."""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKILL = ROOT / "skills" / "hep-review"
DOMAINS = SKILL / "references" / "domains"
FIELDS = ("Typical required material", "Methods", "Evidence", "Do not confuse", "decision_required")
CASES = ("## Positive case (supported)", "## Negative case (violated)", "## Missing input")
METHODS = ("assumption and convention check", "numerical recomputation", "reproduction",
           "independent derivation or counterexample", "fix verification")
LINK = re.compile(r"\]\(([^)#\s]+)(?:#([^)\s]+))?\)")


def slug(heading: str) -> str:
    s = heading.strip().lower()
    s = re.sub(r"[^\w\- ]", "", s)
    return s.replace(" ", "-")


def card(name: str) -> str:
    return (DOMAINS / name).read_text("utf-8")


class Shape(unittest.TestCase):
    def test_cards_have_the_existing_shape(self):
        for name, owner in (("manuscript.md", "hep-authoring"), ("citations.md", "hep-citations")):
            text = card(name)
            with self.subTest(name):
                self.assertTrue(text.startswith(f"# ") and f"(owner: {owner})" in text.splitlines()[0])
                self.assertIn("Questions", text)
                for field in FIELDS:
                    self.assertIn(f"| {field} |", text)
                for case in CASES:
                    self.assertIn(case, text)
                methods_row = next(line for line in text.splitlines() if line.startswith("| Methods |"))
                self.assertTrue(any(m in methods_row for m in METHODS))

    def test_every_section_before_the_cases_ends_with_done_when(self):
        for name in ("manuscript.md", "citations.md"):
            text = card(name)
            body = text.split("## Positive case")[0]
            sections = re.split(r"\n(?=## )", body)
            for sec in sections:
                with self.subTest(name=name, section=sec.splitlines()[0]):
                    last = [line for line in sec.strip().splitlines() if line.strip()][-1]
                    self.assertTrue(sec.strip().splitlines()[-1].startswith("**Done when**")
                                    or "**Done when**" in "\n".join(sec.strip().splitlines()[-2:]), last)

    def test_index_and_registry_list_both_cards(self):
        index = card("index.md")
        reg = json.loads((SKILL / "assets" / "registry.json").read_text("utf-8"))
        packs = {p["owner"]: p for p in reg["domain_packs"]}
        for owner, name in (("hep-authoring", "manuscript.md"), ("hep-citations", "citations.md")):
            self.assertIn(f"]({name})", index)
            self.assertEqual(packs[owner]["card"], f"references/domains/{name}")
            self.assertEqual(set(packs[owner]["cases"]), {"positive", "negative", "missing_input"})
        self.assertNotIn("hep-citations, hep-authoring | none yet", index)

    def test_links_resolve_to_files_and_headings(self):
        for name in ("manuscript.md", "citations.md"):
            for target, anchor in LINK.findall(card(name)):
                if target.startswith("http"):
                    continue
                path = (DOMAINS / target).resolve()
                with self.subTest(name=name, target=target):
                    self.assertTrue(path.is_file(), target)
                    self.assertNotIn("/docs/dev/", str(path))
                    self.assertNotIn("/tests/", str(path))
                    if anchor:
                        heads = {slug(h) for h in re.findall(r"^#+ (.+)$", path.read_text("utf-8"), re.M)}
                        self.assertIn(anchor, heads, f"{target}#{anchor}")


class MustState(unittest.TestCase):
    def test_manuscript_argument_and_numbers(self):
        t = card("manuscript.md")
        for phrase in ("no qualifier lost", "circular support", "argument map", "numbers in text, abstract, tables and "
                       "captions", "scientific-style.md#significance-language", "central claim",
                       "priority claims", "each figure or table support", "generalisation unsupported",
                       "say only what the body establishes", "checker outputs are material only",
                       "clarity is a recorded observation, never a defect verdict"):
            self.assertIn(phrase.lower(), t.lower(), phrase)

    def test_manuscript_referee_points_and_links(self):
        t = card("manuscript.md")
        for phrase in ("correlate across bins", "background estimate", "local or global", "Feldman-Cousins",
                       "look-elsewhere range", "expected-limit bands", "every change after unblinding",
                       "generators and tunes", "near-to-far extrapolation", "halo model", "solar-modulation inputs",
                       "physics-plots.md#cosmic-ray-and-astroparticle-figures", "isotope assumption", "mass ordering",
                       "superseded version", "like with like", "earlier preliminary result", "rounded consistently",
                       "data and code availability", "reproduce the result"):
            self.assertIn(phrase.lower(), t.lower(), phrase)
        line = next(x for x in t.splitlines() if "reporting recommendations for direct detection" in x)
        self.assertIn("10.1140/epjc/s10052-021-09655-y", line)
        self.assertNotIn("Lafferty", t)  # the rule is linked, not restated
        self.assertNotIn("2.7", t)

    def test_manuscript_soundness_routing_and_patterns(self):
        t = card("manuscript.md")
        self.assertIn("## Analysis soundness is not this card's", t)
        for phrase in ("statistics.md", "computing.md", "detector.md", "no card yet", "There is no measurement card",
                       "keep the qualifiers and statuses of what they rest on", "model dependence",
                       "beyond the sensitivity", "confirmation", "independent test", "diagonal uncertainties",
                       "modulation epochs", "local quoted as global", "flip-flopping", "multi-parameter region", "Wilks",
                       "Peelle", "1σ shift", "unfolding-prior", "simplified-model"):
            self.assertIn(phrase, t, phrase)

    def test_citations_card_points(self):
        t = card("citations.md")
        for phrase in ("read level", "version cited", "later combination", "claim-evidence-mapping.md",
                       "one obligation per key", "never filled in or judged from memory", "read needed",
                       "`unresolved` until a reader records one"):
            self.assertIn(phrase, t, phrase)

    def test_t9_card_links_and_positive_case(self):
        """T9 F-phys-1, F-phys-7, F-src-11: the interpretation-words question links its home; the positive case does
        not call a deviation below 2 sigma global "an excess" (scientific-style significance table); the read levels
        are linked to the section that has them."""
        t = card("manuscript.md")
        self.assertIn("scientific-style.md#interpretation-wording", t)
        positive = t.split("## Positive case (supported)", 1)[1].split("## Negative case", 1)[0]
        positive = " ".join(positive.split())
        self.assertIn("global 1.4σ", positive)
        self.assertIn("no significant excess is observed", positive)
        self.assertNotIn('"an excess', positive)
        c = card("citations.md")
        self.assertIn("citation-verification.md#citation-context-audit", c)
        self.assertNotIn("#checking-evidence-against-claim-type", c)

    def test_every_row_says_when_it_is_violated_and_what_is_no_finding(self):
        t = card("manuscript.md")
        first, criteria = t.split("| Id | Violated when | Not a finding |", 1)
        ids = re.findall(r"^\| (ms-[a-z]+) \|", first, re.M)
        rows = dict(re.findall(r"^\| (ms-[a-z]+) \|(.*)\|$", criteria, re.M))
        self.assertEqual(sorted(ids), sorted(rows))
        for name, cells in rows.items():
            self.assertTrue(all(len(c.split()) >= 8 for c in cells.split("|")), name)
        for phrase in ("**An unusual choice that is correct, with its reason stated, is not a finding**",
                       "A pattern is **violated** when", "never judged from its caption",
                       "Δχ² = 1 for a two-parameter 68 % region stays wrong"):
            self.assertIn(phrase, t)
        self.assertIn("A citation is **violated** only when", card("citations.md"))
        for name in ("manuscript.md", "citations.md"):
            self.assertIn("## Unusual but correct case (supported)", card(name))
            self.assertIn("(../evidence-and-adjudication.md#finding-query-or-observation)", card(name))
            self.assertIn("(../workflow-and-tiers.md#triage-of-the-card-rows-before-step-3)", card(name))

    def test_depth_and_missing_inputs_are_stated(self):
        for name in ("manuscript.md", "citations.md"):
            t = card(name)
            with self.subTest(name):
                self.assertIn("## Depth and missing inputs", t)
                for phrase in ("R0", "R1", "R2", "non-English draft"):
                    self.assertIn(phrase, t)
        t = " ".join(card("manuscript.md").split()).lower()
        for phrase in ("Without the result artifacts", "without literature records", "without a venue"):
            self.assertTrue(phrase.lower() in t, phrase)


if __name__ == "__main__":
    unittest.main()

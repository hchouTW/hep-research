"""Runs the static routing check (tools/check_routing_static.py) as part of the test suite."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class StaticRoutingTests(unittest.TestCase):
    def test_descriptions_cover_every_case(self):
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "check_routing_static.py")], capture_output=True, text=True, timeout=600)
        rep = json.loads(p.stdout)
        self.assertEqual(p.returncode, 0, rep)
        self.assertGreaterEqual(rep["cases"], 7 * 3 + 12)

    def test_cases_file_is_generated_from_the_table(self):
        # compare without rewriting the tracked file, so a hand edit to cases.json fails every run
        generated = subprocess.run([sys.executable, str(ROOT / "tests" / "routing" / "make_cases.py"), "--stdout"],
                                   check=True, capture_output=True, timeout=600).stdout
        self.assertEqual((ROOT / "tests" / "routing" / "cases.json").read_bytes(), generated)


    def test_unpinned_phrase_report(self):
        # a report, not a failure: phrases no trigger term or description-topics entry overlaps
        sys.path.insert(0, str(ROOT / "tools"))
        import check_routing_static as crs
        d = {"s": {"use": "use when x: alpha beta, gamma delta (epsilon), pinned phrase here. ", "not_for": "", "body": ""}}
        cases = [{"expected_primary": "s", "trigger_terms": ["Pinned phrase"]},
                 {"expected_primary": "other", "trigger_terms": ["alpha beta"]},
                 {"expected_primary": "x", "turns": [{"expected": "s", "trigger_terms": ["epsilon"]}]}]
        rep = crs.unpinned_phrases(d, cases, {"s": ["gamma"]})
        self.assertEqual(rep["s"]["phrases"], ["use when x", "alpha beta"])
        self.assertEqual(rep["s"]["chars"], len("use when x") + len("alpha beta"))
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "check_routing_static.py")], capture_output=True, text=True, timeout=600)
        full = json.loads(p.stdout)["unpinned_phrases"]
        self.assertEqual(set(full), set(crs.SKILLS))


class HandoverFieldTests(unittest.TestCase):
    """handover_from is accepted only with a hand-over sentence in the text of the skill that opens first."""

    def test_the_sentence_must_be_there(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import check_routing_static as crs
        d = {"a": {"body": "---\ndescription: x\n---\n| Tuning | b: load it |\n| Other | c |\n"}, "b": {"body": ""}, "c": {"body": ""}}
        case = {"expected_primary": "b", "handover_from": "a", "handover_text": "Tuning"}
        self.assertEqual(crs.handover_errors(case, d), [])
        for change in ({"handover_text": "Other"}, {"handover_text": None}, {"handover_from": "b"}, {"handover_from": "x"}, {"not": "a"}):
            self.assertTrue(crs.handover_errors({**case, **change}, d), change)


class JourneyChains(unittest.TestCase):
    """The chain of a journey is written three times: contract block, journey table, routing case."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "tools"))
        import check_routing_static as crs
        cls.crs = crs
        cls.contract = (ROOT / "docs" / "routing-contract.md").read_text(encoding="utf-8")
        cls.table = (ROOT / "docs" / "researcher-journeys.md").read_text(encoding="utf-8")
        cls.cases = json.loads((ROOT / "tests" / "routing" / "cases.json").read_text(encoding="utf-8"))["cases"]

    def errors(self, contract=None, table=None, cases=None):
        return self.crs.chain_errors(contract or self.contract, table or self.table, cases or self.cases)

    def test_repository_agrees(self):
        self.assertEqual(self.errors(), [])
        self.assertGreaterEqual(len(self.crs.contract_chains(self.contract)), 9)

    def test_changed_contract_chain_is_found(self):
        for jid, written, planted in (("J17", "hep-detector", "hep-statistics"), ("J7", "hep-statistics", "hep-ml"), ("J4", "<->", "->")):
            with self.subTest(journey=jid):
                line = next(x for x in self.contract.splitlines() if x.startswith(jid + " "))
                errs = self.errors(contract=self.contract.replace(line, line.replace(written, planted)))
                self.assertTrue(errs and all(e.startswith(jid + ":") for e in errs), errs)

    def test_removed_or_changed_table_row_is_found(self):
        row = next(x for x in self.table.splitlines() if x.startswith("| J17 "))
        self.assertTrue(any("not in the journey table" in e for e in self.errors(table=self.table.replace(row + "\n", ""))))
        self.assertTrue(self.errors(table=self.table.replace(row, row.replace("hep-detector", "hep-ml", 1))))

    def test_changed_case_chain_is_found(self):
        # J16 is in the table only; J5 may start at the fold because its note says so
        for jid in ("J16", "J17", "J5"):
            with self.subTest(journey=jid):
                cases = [dict(c, chain=c["chain"][:-1]) if c.get("journey") == jid else c for c in self.cases]
                self.assertTrue(self.errors(cases=cases))
        cases = [dict(c, note="") if c.get("journey") == "J5" else c for c in self.cases]
        self.assertTrue(self.errors(cases=cases))


class TriggerOwners(unittest.TestCase):
    """hep-measurement and the routing contract agree on the owner of a cut on a trained score, of recorded prescaled data and of a
    turn-on fit. The tests look for the topic and the owner in one table row; the wording is free. Not read: hep-ml."""

    @staticmethod
    def rows(name, *words):
        """The table rows of a file that hold every word, whatever the case."""
        lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
        return [x for x in lines if x.startswith("|") and all(w in x.lower() for w in words)]

    @staticmethod
    def unlimited(rows):
        """Rows that hand a working point to hep-ml without the limit to the ROC curve."""
        return [x for x in rows if "hep-ml" in x and re.search(r"working[ -]points?", x, re.I) and not
                (re.search(r"\bROC\b", x) and re.search(r"\b(alone|only)\b", x, re.I))]

    def test_measurement_hands_over_only_the_roc_working_point(self):
        for name in ("skills/hep-measurement/SKILL.md", "skills/hep-measurement/README.md"):
            with self.subTest(file=name):
                self.assertEqual(self.unlimited(self.rows(name)), [])
                self.assertTrue(self.rows(name, "score", "cut", "budget"), "the score cut under a rate budget is not named")

    def test_wording_is_free(self):
        for row in ("| Classifier or BDT training | hep-ml |", "| Working point from the ROC curve alone (budgets stay here) | hep-ml |",
                    "| Training; working point taken from the ROC curve only | hep-ml |"):
            self.assertEqual(self.unlimited([row]), [])
        for row in ("| Classifier training, working point | hep-ml |", "| Working points, e.g. from the ROC curve | hep-ml |"):
            self.assertEqual(self.unlimited([row]), [row])

    def test_contract_names_the_owner_of_a_score_cut_under_a_budget(self):
        contract = "docs/routing-contract.md"
        owner = [x.split("|")[2].strip() for x in self.rows(contract, "score", "rate budget") if len(x.split("|")) == 6
                 and x.split("|")[2].strip().startswith("hep-")]
        self.assertEqual(owner, ["hep-measurement"])
        row, = self.rows(contract, "| hep-ml | \"")
        sent = re.findall(r'"([^"]*)" \u2192 (hep-[a-z]+)', row)
        self.assertEqual([skill for text, skill in sent if "score" in text and "Hz" in text], ["hep-measurement"])

    def test_prescaled_data_are_named_where_they_are_looked_for(self):
        self.assertTrue(any("weights-normalization.md" in x for x in self.rows("skills/hep-measurement/SKILL.md", "prescale")))
        self.assertTrue(any(x.split("|")[2].strip() == "hep-measurement" for x in self.rows("skills/hep-detector/README.md", "prescaled")))

    def test_turn_on_fits_go_to_statistics(self):
        cases = {c["id"]: c for c in json.loads((ROOT / "tests" / "routing" / "cases.json").read_text(encoding="utf-8"))["cases"]}
        for cid in ("ts-turnon-nb-1", "ts-turnon-nb-2"):
            with self.subTest(case=cid):
                self.assertEqual(cases[cid]["expected_primary"], "hep-statistics")


class LanguageIndependenceSTH46(unittest.TestCase):
    """STH-T4.6: natural non-English prompts need no English trigger terms; they may not quote the description; the
    owned topics listed in docs/routing-contract.md must stay named in the description."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "tools"))
        import check_routing_static as crs
        cls.crs = crs
        cls.cases = json.loads((ROOT / "tests" / "routing" / "cases.json").read_text(encoding="utf-8"))["cases"]

    def test_natural_zh_hant_statistics_cases(self):
        nat = [c for c in self.cases if c.get("natural") and c["lang"] == "zh-Hant" and c["expected_primary"] == "hep-statistics"]
        self.assertGreaterEqual(len(nat), 5)
        desc = self.crs.descriptions()["hep-statistics"]["use"]
        for c in nat:
            self.assertIsNone(self.crs.reused_ngram(c["prompt"], desc), c["id"])
            self.assertEqual(c["trigger_terms"], [])

    def test_reuse_is_detected(self):
        desc = self.crs.descriptions()["hep-statistics"]["use"]
        self.assertEqual(self.crs.reused_ngram("請做 combinations across datasets or experiments。", desc),
                         "combinations across datasets or")
        self.assertIsNone(self.crs.reused_ngram("combinations across datasets", desc))   # three words are allowed

    def test_removing_a_topic_from_the_description_fails(self):
        from unittest import mock
        real = self.crs.descriptions()

        def without_unfolding():
            d = {k: dict(v) for k, v in real.items()}
            d["hep-statistics"]["use"] = d["hep-statistics"]["use"].replace("unfolding", "")
            return d
        import contextlib
        import io
        with mock.patch.object(self.crs, "descriptions", without_unfolding), contextlib.redirect_stdout(io.StringIO()) as buf:
            code = self.crs.main()
        rep = json.loads(buf.getvalue())
        self.assertEqual(code, 1)
        self.assertIn("hep-statistics: topic 'unfolding' is not named in its description", rep["topic_errors"])

    def test_topics_table_is_read(self):
        topics = self.crs.description_topics()
        self.assertIn("folded prediction", topics["hep-statistics"])

    def test_gap_cases_and_j05_fit_half(self):
        ids = {c["id"]: c for c in self.cases}
        for cid in ("st-t46-ratio-1", "st-t46-break-1", "st-t46-bump-1", "st-t46-comb-1"):
            self.assertEqual(ids[cid]["expected_primary"], "hep-statistics")
        self.assertEqual(ids["j05-turn-fit"]["turns"][0]["expected"], "hep-statistics")


if __name__ == "__main__":
    unittest.main()

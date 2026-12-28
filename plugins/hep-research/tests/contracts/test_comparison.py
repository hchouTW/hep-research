"""Comparison gate, composition, combination and model-set tests (T03-T09, AC14, AC15).

All fixtures are SYNTHETIC and use neutral namespaces ('alpha', 'beta') unless a test is about a profile namespace."""
import copy
import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))
from contracts.comparison.combination import plan_combination  # noqa: E402
from contracts.comparison.composition import compose  # noqa: E402
from contracts.comparison.gate import gate, side_from_artifact  # noqa: E402
from contracts.comparison.model_set import envelope, model_set  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402

try:
    import numpy as np
    HAVE_NP = True
except ImportError:
    HAVE_NP = False

EDGES = [-1.0, -0.5, 0.0, 0.5, 1.0]


def obs(**kw):
    o = {"quantity": "differential-cross-section", "variables": [{"name": "x", "unit": "1", "edges": list(EDGES)}],
         "phase_space": {"definition": "synthetic", "fiducial": False}, "level": "parton", "frame": "rest",
         "normalization": {"kind": "integrated-luminosity", "value": "not-applicable"}, "bin_semantics": "bin-averaged",
         "unit": "pb", "conventions": {"energy_variable": "sqrt_s"}}
    o.update(kw)
    return o


def pred(**kw):
    return {"observable": obs(**kw), "parameter_point": {"sqrt_s_gev": 5.0}, "status": [], "uncertainties": [],
            "allowed_transformations": None}


def meas(**kw):
    return {"observable": obs(**kw), "status": ["synthetic"], "uncertainties": [], "covariance": "present", "corrections": []}


COND = {"sqrt_s_gev": 5.0}
FOLD = [{"kind": "bin-integrate", "owner": "hep-theory"},
        {"kind": "multiply-by-normalization", "owner": "hep-statistics", "normalization_kind": "integrated-luminosity",
         "value": 10.0, "unit_in": "pb", "unit_out": "1"},
        {"kind": "forward-fold", "owner": "hep-statistics", "truth_edges": EDGES, "reco_edges": EDGES, "truth_level": "parton",
         "includes": ["migration", "efficiency"], "justification": "synthetic"}]
DET = dict(quantity="event-count", unit="1", level="detector", bin_semantics="bin-integrated")


class GateTests(unittest.TestCase):
    def fields(self, res):
        return [m["field"] for m in res["mismatches"]]

    def test_identical_observables_comparable(self):
        self.assertTrue(gate(pred(), meas(), [], [], COND)["comparable"])

    def test_forward_fold_chain_comparable_and_recorded(self):
        r = gate(pred(), meas(**DET), FOLD, [], COND)
        self.assertTrue(r["comparable"], r["mismatches"])
        self.assertEqual([t["kind"] for t in r["transformations"]], ["bin-integrate", "multiply-by-normalization", "forward-fold"])
        self.assertEqual(r["final_prediction_state"]["corrections"], ["normalization", "migration", "efficiency"])

    def test_every_mismatch_has_reason_and_resolution(self):
        r = gate(pred(unit="nb", frame="lab"), meas(), [], [], {})
        self.assertFalse(r["comparable"])
        self.assertTrue(all(m["reason"] and m["resolve"] for m in r["mismatches"]))

    def test_T08_wrong_level_units_binning_rejected(self):
        self.assertIn("level", self.fields(gate(pred(level="particle-fiducial"), meas(), [], [], COND)))
        self.assertIn("unit", self.fields(gate(pred(unit="nb"), meas(), [], [], COND)))
        coarse = pred(variables=[{"name": "x", "unit": "1", "edges": [-1.0, 0.0, 1.0]}])
        self.assertIn("binning", self.fields(gate(coarse, meas(), [], [], COND)))

    def test_T08_documented_conversions_accepted(self):
        conv = [{"kind": "unit-conversion", "owner": "hep-theory", "from": "nb", "to": "pb", "factor": 1000.0, "justification": "1 nb = 1000 pb"}]
        self.assertTrue(gate(pred(unit="nb"), meas(), conv, [], COND)["comparable"])
        fine = pred(variables=[{"name": "x", "unit": "1", "edges": [-1.0, -0.75, -0.5, 0.0, 0.25, 0.5, 1.0]}])
        rb = [{"kind": "bin-integrate", "owner": "hep-theory"}, {"kind": "rebin", "owner": "hep-theory", "edges": EDGES}]
        self.assertTrue(gate(fine, meas(bin_semantics="bin-integrated", quantity="cross-section"), rb, [], COND)["comparable"])

    def test_rebin_of_averages_needs_integration_first(self):
        fine = pred(variables=[{"name": "x", "unit": "1", "edges": [-1.0, -0.75, -0.5, 0.0, 0.25, 0.5, 1.0]}])
        r = gate(fine, meas(), [{"kind": "rebin", "owner": "hep-theory", "edges": EDGES}], [], COND)
        self.assertIn("transformations[0]", self.fields(r))

    def test_point_vs_bin_needs_mapping(self):
        p = pred(bin_semantics="point")
        self.assertIn("bin_semantics", self.fields(gate(p, meas(), [], [], COND)))
        r = gate(p, meas(bin_semantics="bin-integrated", quantity="cross-section"), [{"kind": "bin-integrate", "owner": "hep-theory"}], [], COND)
        self.assertIn("transformations[0]", self.fields(r))
        ok = gate(p, meas(bin_semantics="bin-integrated", quantity="cross-section"),
                  [{"kind": "bin-integrate", "owner": "hep-theory", "method": "analytic integral of the expression"}], [], COND)
        self.assertTrue(ok["comparable"])

    def test_fiducial_vs_inclusive_and_unfolded_vs_raw(self):
        self.assertIn("phase_space.fiducial", self.fields(gate(pred(), meas(phase_space={"definition": "cut", "fiducial": True}), [], [], COND)))
        r = gate(pred(level="unfolded"), meas(level="detector"), [], [], COND)
        self.assertTrue(any("not equivalent" in m["reason"] for m in r["mismatches"]))

    def test_T07_double_counted_efficiency_caught(self):
        t = copy.deepcopy(FOLD)
        t.insert(2, {"kind": "apply-correction", "owner": "hep-statistics", "effect": "efficiency", "justification": "test"})
        r = gate(pred(), meas(**DET), t, [], COND)
        self.assertFalse(r["comparable"])
        self.assertTrue(any("efficiency" in m["reason"] for m in r["mismatches"]))

    def test_T07_folding_a_detector_level_prediction_rejected(self):
        r = gate(pred(level="detector"), meas(**DET), FOLD, [], COND)
        self.assertFalse(r["comparable"])

    def test_correction_on_both_sides_rejected(self):
        m = meas(level="particle-fiducial")
        m["corrections"] = ["efficiency"]
        t = [{"kind": "level-identification", "owner": "hep-theory", "from": "parton", "to": "particle-fiducial", "justification": "test"},
             {"kind": "apply-correction", "owner": "hep-theory", "effect": "efficiency", "justification": "test"}]
        self.assertIn("corrections", self.fields(gate(pred(), m, t, [], COND)))

    def _radiative(self, p_level, m_level, steps=(), **kw):
        p, m = pred(), meas(**kw)
        for side, level in ((p, p_level), (m, m_level)):
            if level is not None:
                side["observable"]["radiative_level"] = level
        return gate(p, m, list(steps), [], COND)

    def _step(self, **kw):
        return {"kind": "apply-correction", "owner": "hep-theory", "effect": "radiative_correction",
                "justification": "test: sigma_rad/sigma_Born of the generator", **kw}

    def test_radiative_levels_that_differ_are_a_mismatch(self):
        plain = self._radiative(None, None)
        self.assertNotIn("radiative_level", json.dumps(plain))
        same = self._radiative("born", " Born ")
        self.assertEqual((same["comparable"], len(same["mismatches"])), (plain["comparable"], len(plain["mismatches"])))
        for a, b in (("born", "with-radiation"), ("born", "non-radiative"), ("with-radiation", "born")):
            with self.subTest(prediction=a, measurement=b):
                res = self._radiative(a, b)
                self.assertEqual(res["status"], "not-comparable")
                found = [x for x in res["mismatches"] if x["field"] == "radiative_level"]
                self.assertEqual([(x["prediction"], x["measurement"], x["kind"]) for x in found], [(a, b, "mismatch")])

    def test_radiative_level_on_one_side_is_a_note(self):
        plain = self._radiative(None, None)
        for a, b in (("born", None), (None, "with-radiation"), ("born", "unknown"), ("not-provided", "born")):
            with self.subTest(prediction=a, measurement=b):
                res = self._radiative(a, b)
                self.assertEqual((res["status"], res["mismatches"]), (plain["status"], plain["mismatches"]))
                self.assertEqual([n["field"] for n in res["notes"]].count("radiative_level"), 1)
        for a, b in (("unknown", None), ("unknown", "not-provided")):
            self.assertNotIn("radiative_level", [n["field"] for n in self._radiative(a, b)["notes"]])

    def test_declared_radiative_step_changes_the_level(self):
        res = self._radiative("born", "with-radiation", [self._step(**{"from": "born", "to": "with-radiation"})])
        self.assertNotIn("radiative_level", self.fields(res))
        self.assertEqual(res["final_prediction_state"]["radiative_level"], "with-radiation")
        self.assertEqual((res["transformations"][0]["before"]["radiative_level"],
                          res["transformations"][0]["after"]["radiative_level"]), ("born", "with-radiation"))
        # without the levels the step does not say where the prediction ends: the difference stays
        self.assertIn("radiative_level", self.fields(self._radiative("born", "with-radiation", [self._step()])))
        # a wrong or an incomplete declaration
        for kw in ({"from": "non-radiative", "to": "with-radiation"}, {"to": "with-radiation"}, {"from": "born"},
                   {"from": "born", "to": "dressed"}):
            with self.subTest(step=kw):
                res = self._radiative("born", "with-radiation", [self._step(**kw)])
                self.assertFalse(res["transformations"][0]["ok"])
                self.assertIn("radiative_level", self.fields(res))
        # a prediction that states no level: 'from' and 'to' are ignored, as before 3.38.0
        for m_level in (None, "born"):
            for kw in ({"from": "with-radiation", "to": "born"}, {"to": "text"}):
                plain, named = (self._radiative(None, m_level, [self._step(**k)]) for k in ({}, kw))
                self.assertTrue(named["comparable"])
                self.assertEqual(named["mismatches"], plain["mismatches"])

    def test_radiative_correction_of_the_data_and_a_declared_step_of_the_prediction(self):
        """Both sides brought to the same stated level is no double correction; without levels it still is one."""
        kw = {"level": "particle-fiducial"}
        ident = {"kind": "level-identification", "owner": "hep-theory", "from": "parton", "to": "particle-fiducial",
                 "justification": "test"}
        for step, blocked in ((self._step(**{"from": "born", "to": "non-radiative"}), False), (self._step(), True)):
            p, m = pred(), meas(**kw)
            p["observable"]["radiative_level"], m["observable"]["radiative_level"] = "born", "non-radiative"
            m["corrections"] = ["radiative_correction"]
            res = gate(p, m, [ident, step], [], COND)
            self.assertIs("corrections" in self.fields(res), blocked)

    def test_a_radiative_step_never_hides_a_double_correction(self):
        to_rad = {"from": "born", "to": "with-radiation"}
        fold = [*FOLD[:2], {**FOLD[2], "includes": [*FOLD[2]["includes"], "radiative_correction"]}]
        both = {"m_level": "with-radiation"}
        for name, res in {
                "step, then a response with the effect": self._radiative("born", steps=[self._step(**to_rad), *fold], **both, **DET),
                "step twice, second without levels": self._radiative("born", steps=[self._step(**to_rad), self._step()], **both),
                "step twice, first without levels": self._radiative("born", steps=[self._step(), self._step(**to_rad)], **both),
                "a step without levels on a stated level": self._radiative("born", "born", [self._step()]),
                "a response with the effect, without levels": self._radiative("born", steps=fold, m_level="born", **DET)}.items():
            with self.subTest(name):
                self.assertFalse(res["comparable"])
        ident = {"kind": "level-identification", "owner": "hep-theory", "from": "parton", "to": "particle-fiducial",
                 "justification": "test"}
        # data corrected too: allowed only when both levels are stated, equal and free of radiation
        for m_level in (None, "unknown", "with-radiation"):
            with self.subTest(measurement=m_level):
                p, m = pred(), meas(level="particle-fiducial")
                p["observable"]["radiative_level"], m["corrections"] = "born", ["radiative_correction"]
                if m_level:
                    m["observable"]["radiative_level"] = m_level
                self.assertIn("corrections", self.fields(gate(p, m, [ident, self._step(**to_rad)], [], COND)))

    def test_a_response_that_contains_the_radiation_may_name_the_levels(self):
        fold = {**FOLD[2], "includes": [*FOLD[2]["includes"], "radiative_correction"], "from": "born", "to": "with-radiation"}
        res = self._radiative("born", "with-radiation", [*FOLD[:2], fold], **DET)
        self.assertEqual(res["mismatches"], [])
        res = self._radiative("non-radiative", "with-radiation", [*FOLD[:2], fold], **DET)
        self.assertIn("transformations[2]", self.fields(res))

    def test_a_step_that_ends_at_another_level_than_the_data(self):
        """The prediction states no level, but its step does."""
        res = self._radiative(None, "born", [self._step(**{"from": "born", "to": "with-radiation"})])
        self.assertEqual((res["status"], self.fields(res)), ("unresolved", ["radiative_level"]))

    def test_what_a_step_leaves_open_is_a_note(self):
        def notes(res):
            return [n["note"] for n in res["notes"] if n["field"] == "radiative_level"]
        lost = self._radiative("born", None, [self._step()])
        self.assertTrue(lost["comparable"])
        self.assertIn("no longer known", " ".join(notes(lost)))
        named = {"from": "born", "to": "with-radiation"}
        for steps, kw in (([*FOLD[:2], {**FOLD[2], **named}], DET), ([self._step(effect="acceptance", **named)], {})):
            res = self._radiative("born", "born", steps, **kw)
            self.assertTrue(res["comparable"])
            self.assertIn("does not apply the effect", " ".join(notes(res)))

    def test_detector_level_data_with_radiation_are_not_corrected_too(self):
        fold = {**FOLD[2], "includes": [*FOLD[2]["includes"], "radiative_correction"], "from": "born", "to": "with-radiation"}
        p, m = pred(), meas(**DET)
        p["observable"]["radiative_level"], m["observable"]["radiative_level"] = "born", "with-radiation"
        m["corrections"] = ["radiative_correction"]
        self.assertIn("corrections", self.fields(gate(p, m, [*FOLD[:2], fold], [], COND)))

    def test_a_radiative_level_outside_the_vocabulary_is_unresolved(self):
        for a, b in (("dressed", "dressed"), ("non_radiative", "non-radiative")):
            with self.subTest(prediction=a, measurement=b):
                self.assertEqual(self._radiative(a, b)["status"], "unresolved")

    def test_a_correction_is_found_by_its_category(self):
        doc = {"artifact_type": "measurement-spec", "extension": {"observable": obs(), "corrections": [
            {"effect_id": "qed-radiation", "category": "radiative_correction"}, {"effect_id": "eff", "category": "efficiency"}]}}
        self.assertEqual(side_from_artifact(doc)["corrections"], ["qed-radiation", "radiative_correction", "eff"])
        # both names count: the entry's own effect_id, and the effect by its category
        for effect in ("qed-radiation", "radiative_correction"):
            m = {**side_from_artifact(doc), "observable": obs(level="particle-fiducial")}
            res = gate(pred(level="particle-fiducial"), m, [self._step(effect=effect)], [], COND)
            self.assertEqual(self.fields(res), ["corrections"])

    def _included(self, level, measured, step=None, prediction=(), corrections=(), **levels):
        """A comparison at one level: `measured` and `prediction` are the included_corrections of the two observables."""
        p, m = pred(level=level, included_corrections=list(prediction)), meas(level=level, included_corrections=list(measured))
        m["corrections"] = list(corrections)
        for side, key in ((p, "p_rad"), (m, "m_rad")):
            if levels.get(key):
                side["observable"]["radiative_level"] = levels[key]
        steps = [self._step(effect=step, **levels.get("named", {}))] if step else []
        return gate(p, m, steps, [], COND)

    def test_a_correction_inside_the_measured_observable_is_not_applied_to_the_prediction_too(self):
        for level in ("unfolded", "particle-fiducial", "parton", "parameter", "top-of-instrument", "top-of-atmosphere"):
            for effect in ("efficiency", "radiative_correction", "acceptance"):
                with self.subTest(level=level, effect=effect):
                    self.assertTrue(self._included(level, [effect])["comparable"])
                    self.assertTrue(self._included(level, [], effect)["comparable"])
                    res = self._included(level, [effect], effect)
                    self.assertEqual((res["status"], self.fields(res)), ("not-comparable", ["corrections"]))
                    # the same verdict as for the same effect in the correction chain of the data, and one finding for both
                    chain = self._included(level, [], effect, corrections=[effect])
                    self.assertEqual((chain["status"], self.fields(chain)), (res["status"], self.fields(res)))
                    self.assertEqual(self.fields(self._included(level, [effect], effect, corrections=[effect])), ["corrections"])

    def test_a_correction_of_the_data_that_the_prediction_contains_without_a_plan(self):
        """The data were corrected for the effect, the prediction names it as included, no step applies it."""
        for level in ("unfolded", "particle-fiducial", "parton", "parameter", "top-of-instrument", "top-of-atmosphere"):
            with self.subTest(level=level):
                res = self._included(level, [], prediction=["efficiency"], corrections=["Efficiency"])
                self.assertEqual((res["status"], self.fields(res)), ("not-comparable", ["corrections"]))
                self.assertIn("the prediction contains it", res["mismatches"][0]["reason"])
                self.assertIn("applied to the prediction", self._included(level, [], "efficiency", corrections=["efficiency"])["mismatches"][0]["reason"])
        self.assertTrue(self._included("detector", [], prediction=["efficiency"], corrections=["efficiency"])["comparable"])

    def test_every_way_to_list_and_apply_two_effects(self):
        """All levels and all subsets of two effects: included in the data, in their chain, applied by the plan."""
        effects = ("efficiency", "acceptance")
        subsets = [set(c) for n in range(3) for c in itertools.combinations(effects, n)]
        count = 0
        corrected = ("parton", "particle-fiducial", "unfolded", "parameter", "top-of-instrument", "top-of-atmosphere")
        for level in (*corrected, "detector"):
            for included, chain, plan in itertools.product(subsets, repeat=3):
                p, m = pred(level=level), meas(level=level, included_corrections=sorted(included))
                m["corrections"] = sorted(chain)
                res = gate(p, m, [self._step(effect=e) for e in sorted(plan)], [], COND)
                twice = (included | chain) & plan if level in corrected else set()
                self.assertEqual(sorted(x["measurement"] for x in res["mismatches"]), sorted(twice), (level, included, chain, plan))
                count += 1
        self.assertEqual(count, 7 * 4 ** 3)

    def test_an_included_correction_is_matched_as_the_validator_matches_it(self):
        """Case and separators are ignored, as in measurement.correction_in_observable_and_chain."""
        for written in ("Trigger-Efficiency", "trigger efficiency", "trigger_efficiency"):
            with self.subTest(written=written):
                self.assertEqual(self.fields(self._included("unfolded", [written], "trigger_efficiency")), ["corrections"])
        self.assertTrue(self._included("unfolded", ["trigger_efficiency"], "selection_efficiency")["comparable"])

    def test_an_unfolding_to_the_born_level_and_a_radiative_step(self):
        """dis-measurements.md, Route 2: the unfolding of the data removed the radiation."""
        route2 = {"level": "unfolded", "measured": ["radiative_correction"], "m_rad": "born"}
        self.assertTrue(self._included(**route2, p_rad="born")["comparable"])
        self.assertIn("corrections", self.fields(self._included(**route2, step="radiative_correction")))
        ends_at_born = {"step": "radiative_correction", "p_rad": "non-radiative", "named": {"from": "non-radiative", "to": "born"}}
        self.assertTrue(self._included(**route2, **ends_at_born)["comparable"])

    def test_the_same_included_correction_in_both_descriptions_is_no_double_correction(self):
        """Two descriptions of one observable, as in a combination of two datasets: a note, never a refusal."""
        res = self._included("unfolded", ["efficiency"], prediction=["efficiency"])
        self.assertTrue(res["comparable"])
        self.assertEqual([n["field"] for n in res["notes"]].count("corrections"), 1)
        # a step on top of it stays a double correction, also in another spelling
        res = self._included("unfolded", ["efficiency"], "efficiency", prediction=["Efficiency"])
        self.assertEqual(self.fields(res), ["transformations[0]"])

    def test_an_included_correction_of_detector_level_data_is_a_note(self):
        p, m = pred(), meas(**DET, included_corrections=["efficiency"])
        res = gate(p, m, FOLD, [], COND)
        self.assertTrue(res["comparable"])
        self.assertEqual([n["field"] for n in res["notes"]].count("corrections"), 1)
        self.assertNotIn("corrections", [n["field"] for n in gate(p, meas(**DET), FOLD, [], COND)["notes"]])

    def test_every_spelling_and_level_statement_of_an_included_radiative_correction(self):
        """Refused unless both sides end at one stated level without radiation and the one step that gets there names its levels."""
        spellings, count = ("radiative_correction", "Radiative-Correction", "radiative correction"), 0
        levels = (None, "born", "non-radiative", "with-radiation")
        steps: list[dict] = [{}, {"from": "non-radiative", "to": "born"}, {"from": "born", "to": "non-radiative"}]
        for listed, applied, p_rad, m_rad, named in itertools.product(spellings, spellings, levels, levels, steps):
            res = self._included("unfolded", [listed], applied, p_rad=p_rad, m_rad=m_rad, named=named)
            moved = (applied == "radiative_correction" and p_rad and named.get("from") == p_rad and named["to"] == m_rad)
            self.assertIs(res["comparable"], bool(moved), (listed, applied, p_rad, m_rad, named))
            count += 1
        self.assertEqual(count, 3 * 3 * 4 * 4 * 3)

    def test_a_second_radiative_step_in_another_spelling_is_refused(self):
        p, m = pred(level="unfolded"), meas(level="unfolded", included_corrections=["radiative_correction"])
        p["observable"]["radiative_level"], m["observable"]["radiative_level"] = "non-radiative", "born"
        to_born = self._step(**{"from": "non-radiative", "to": "born"})
        self.assertTrue(gate(p, m, [to_born], [], COND)["comparable"])
        self.assertEqual(self.fields(gate(p, m, [to_born, self._step(effect="Radiative-Correction")], [], COND)), ["transformations[1]"])

    def test_a_shared_radiative_level_excuses_no_other_effect(self):
        for level in ("born", "non-radiative"):
            with self.subTest(level=level):
                self.assertEqual(self.fields(self._included("unfolded", ["efficiency"], "efficiency", p_rad=level, m_rad=level)),
                                 ["corrections"])

    def test_the_corrected_levels_are_those_the_vocabulary_describes_as_corrected(self):
        """contracts/vocab/core.json: every level but 'detector' (which includes detector effects) is one without them."""
        levels = json.loads((PLUGIN / "contracts/vocab/core.json").read_text(encoding="utf-8"))["vocabularies"]["levels"]
        self.assertEqual([k for k, text in levels.items() if "including detector effects" in text], ["detector"])
        for level in ("top-of-instrument", "top-of-atmosphere"):
            self.assertIn("corrected", levels[level])
        for level in levels:
            for args in ({"measured": ["efficiency"]}, {"measured": [], "corrections": ["efficiency"]}):
                with self.subTest(level=level, **args):
                    self.assertIs(self._included(level, step="efficiency", **args)["comparable"], level == "detector")
                    self.assertTrue(self._included(level, step="acceptance", **args)["comparable"])

    def test_corrections_of_data_at_other_levels_are_a_note(self):
        """Detector level, and a level of a profile, whose meaning the gate does not know: one note, from either list."""
        for level in ("detector", "crflux:top-of-instrument"):
            for args in ({"measured": ["efficiency"]}, {"measured": [], "corrections": ["Efficiency"]},
                         {"measured": ["efficiency"], "corrections": ["Efficiency"]}):
                with self.subTest(level=level, **args):
                    res = self._included(level, step="efficiency", **args)
                    self.assertTrue(res["comparable"])
                    self.assertEqual([n["field"] for n in res["notes"]].count("corrections"), 1)
                    res = self._included(level, step="acceptance", **args)
                    self.assertNotIn("corrections", [n["field"] for n in res["notes"]])

    def test_included_corrections_outside_the_four_corrected_levels(self):
        """Detector level (the two top levels count as corrected since SFA-2026-133; the name is kept for SFA-2026-130)."""
        res = self._included("detector", ["efficiency"], "efficiency")
        self.assertTrue(res["comparable"])
        self.assertEqual([n["field"] for n in res["notes"]].count("corrections"), 1)
        # data that state 'with radiation' contradict a radiative correction, at every level and in every spelling
        for listed in ("radiative_correction", "Radiative-Correction"):
            res = self._included("detector", [listed], "radiative_correction", p_rad="born", m_rad="with-radiation",
                                 named={"from": "born", "to": "with-radiation"})
            self.assertEqual(self.fields(res), ["corrections"])

    def test_included_names_that_name_no_applied_effect(self):
        self.assertTrue(self._included("unfolded", ["normalization"], "normalization")["comparable"])
        no_effect = {k: v for k, v in self._step().items() if k != "effect"}
        for listed, step in (("none", no_effect), ("-", {**no_effect, "effect": ""})):
            with self.subTest(listed=listed):
                res = gate(pred(level="unfolded"), meas(level="unfolded", included_corrections=[listed]), [step], [], COND)
                self.assertNotIn("corrections", self.fields(res) + [n["field"] for n in res["notes"]])

    def test_every_name_and_category_of_a_correction_entry(self):
        """The data's entry blocks its own effect_id, and radiative_correction by category; nothing else."""
        names, count = ("qed-radiation", "radiative_correction", "efficiency", "acceptance"), 0
        for level in ("unfolded", "particle-fiducial", "parton", "detector"):
            for eid, category, applied in itertools.product(names, ("radiative_correction", "efficiency", "acceptance"), names):
                doc = {"artifact_type": "measurement-spec", "extension": {
                    "observable": obs(level=level), "corrections": [{"effect_id": eid, "category": category}]}}
                res = gate(pred(level=level), side_from_artifact(doc), [self._step(effect=applied)], [], COND)
                blocked = {eid} | ({"radiative_correction"} if category == "radiative_correction" else set())
                self.assertIs(res["comparable"], level == "detector" or applied not in blocked, (level, eid, category, applied))
                count += 1
        self.assertEqual(count, 4 * 4 * 3 * 4)

    def test_every_spelling_of_an_effect_in_the_correction_chain(self):
        """The data's corrections[], the plan and the prediction's own list: case and separators never decide."""
        spellings, count = ("trigger_efficiency", "Trigger-Efficiency", "trigger efficiency"), 0
        for level in ("parton", "particle-fiducial", "unfolded", "parameter"):
            for listed, applied in itertools.product((*spellings, "acceptance"), repeat=2):
                same = (listed == "acceptance") == (applied == "acceptance")
                with self.subTest(level=level, listed=listed, applied=applied):
                    self.assertIs(self._included(level, [], applied, corrections=[listed])["comparable"], not same)
                    # already inside the prediction: the data's chain corrects it once more
                    self.assertIs(self._included(level, [], prediction=[applied], corrections=[listed])["comparable"], not same)
                    # the plan applies what the prediction already contains
                    twice = self._included(level, [], applied, prediction=[listed])
                    self.assertEqual(self.fields(twice), ["transformations[0]"] if same else [])
                    count += 1
        self.assertEqual(count, 4 * 4 * 4)

    def test_a_folding_that_includes_an_applied_effect_in_another_spelling(self):
        t = copy.deepcopy(FOLD)
        t.insert(2, self._step(effect="Efficiency"))
        self.assertFalse(gate(pred(), meas(**DET), t, [], COND)["comparable"])
        t[2] = self._step(effect="Acceptance")
        self.assertTrue(gate(pred(), meas(**DET), t, [], COND)["comparable"])

    def test_a_radiative_step_in_another_spelling_and_the_correction_chain(self):
        """At a shared level without radiation only a step that names its levels is excused, as for an included correction."""
        for level in ("born", "non-radiative"):
            args = {"corrections": ["radiative_correction"], "p_rad": level, "m_rad": level}
            self.assertTrue(self._included("unfolded", [], **args)["comparable"])
            self.assertEqual(self.fields(self._included("unfolded", [], "Radiative-Correction", **args)), ["corrections"])
        self.assertTrue(self._included("unfolded", [], "radiative_correction", corrections=["Radiative-Correction"], p_rad="non-radiative",
                                       m_rad="born", named={"from": "non-radiative", "to": "born"})["comparable"])
        self.assertEqual(self.fields(self._included("detector", [], "Radiative-Correction", corrections=["radiative_correction"],
                                                    m_rad="with-radiation")), ["corrections"])

    def test_a_normalization_in_the_correction_chain_is_not_judged_but_never_applied_twice(self):
        for listed in ("normalization", "Normalization"):
            self.assertTrue(self._included("unfolded", [], "normalization", corrections=[listed])["comparable"])
            res = gate(pred(included_corrections=[listed]), meas(**DET), FOLD, [], COND)
            self.assertIn("transformations[1]", self.fields(res))

    def test_one_effect_listed_twice_in_the_chain_is_one_finding(self):
        twice = ["efficiency", "Efficiency"]
        self.assertEqual(self.fields(self._included("unfolded", [], "efficiency", corrections=twice)), ["corrections"])
        notes = self._included("detector", [], "efficiency", corrections=twice)["notes"]
        self.assertEqual([n["field"] for n in notes].count("corrections"), 1)

    def test_a_parameter_level_counts_as_corrected(self):
        p, m = pred(level="parameter"), meas(level="parameter")
        m["corrections"] = ["efficiency"]
        t = [{"kind": "apply-correction", "owner": "hep-detector", "effect": "efficiency", "justification": "test"}]
        self.assertIn("corrections", self.fields(gate(p, m, t, [], COND)))

    def test_parameter_point_and_validity_range(self):
        self.assertIn("parameter_point.sqrt_s_gev", self.fields(gate(pred(), meas(), [], [], {"sqrt_s_gev": 6.0})))
        self.assertIn("parameter_point.sqrt_s_gev", self.fields(gate(pred(), meas(), [], [], {})))
        p = pred(validity_range={"x": [-0.5, 0.5]})
        self.assertIn("validity_range", self.fields(gate(p, meas(), [], [], COND)))

    def test_producer_restrictions_respected(self):
        p = pred()
        p["allowed_transformations"] = ["bin-integrate"]
        r = gate(p, meas(**DET), FOLD, [], COND)
        self.assertIn("transformations[1]", self.fields(r))

    def test_unjustified_level_identification_rejected(self):
        t = [{"kind": "level-identification", "owner": "hep-theory", "from": "parton", "to": "particle-fiducial"}]
        self.assertFalse(gate(pred(), meas(level="particle-fiducial"), t, [], COND)["comparable"])

    def test_T09_missing_covariance_and_envelope_stay_as_they_are(self):
        p = pred()
        p["uncertainties"] = [{"name": "scale", "kind": "scale-envelope", "correlation": "unknown"}]
        m = meas()
        m["covariance"] = "absent"
        r = gate(p, m, [], [], COND)
        self.assertTrue(r["comparable"])
        self.assertTrue(any(n["field"] == "covariance" for n in r["notes"]))
        self.assertEqual(r["measurement_covariance"], "absent")
        self.assertFalse(r["uncertainty_objects"]["prediction"][0]["gaussian_allowed"])
        self.assertFalse(r["uncertainty_objects"]["prediction"][0]["quantified"])

    def test_statuses_carried(self):
        self.assertEqual(gate(pred(), meas(), [], [], COND)["carried_statuses"], ["synthetic"])

    def test_statuses_that_are_carried(self):
        """'illustrative' since contracts 3.40.0; 'provisional' is not sticky."""
        for status in ("failed", "unvalidated", "preliminary", "synthetic", "asimov", "user-supplied", "illustrative"):
            with self.subTest(status=status):
                prediction = {**pred(), "status": [status, "provisional"]}
                self.assertEqual(gate(prediction, {**meas(), "status": ["observed"]}, [], [], COND)["carried_statuses"], [status])

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            pa, ma = Path(tmp) / "p.json", Path(tmp) / "m.json"
            pa.write_text(json.dumps({"artifact_type": "prediction", "status": [], "extension": {"observable": obs(), "parameter_point": {}}}))
            ma.write_text(json.dumps({"artifact_type": "dataset-record", "status": ["synthetic"],
                                      "extension": {"observable": obs(unit="nb"), "covariance": {"status": "present"}}}))
            run = lambda *a: subprocess.run([sys.executable, str(PLUGIN / "contracts" / "comparison" / "gate.py"), *a], capture_output=True, text=True, timeout=600)  # noqa: E731
            self.assertEqual(run(str(pa), str(ma)).returncode, 1)
            ma.write_text(json.dumps({"artifact_type": "dataset-record", "status": ["synthetic"],
                                      "extension": {"observable": obs(), "covariance": {"status": "present"}}}))
            self.assertEqual(run(str(pa), str(ma)).returncode, 0)
            self.assertEqual(run(str(pa), "/nonexistent.json").returncode, 2)


def profile(pid, ns, deps=()):
    return {"id": pid, "kind": "experiment", "version": "1.0.0", "vocabulary_namespaces": [ns], "depends_on": list(deps)}


class GateDefinitionAuditT01(unittest.TestCase):
    """Audit T01: the gate compares the physical definition (process, species, phase space) and every axis.

    Regression tests: each variant below was reported comparable before the fix."""

    def same(self, **kw):
        p, m = pred(**copy.deepcopy(kw)), meas(**copy.deepcopy(kw))
        p["parameter_point"] = {}
        return p, m

    def fields(self, res):
        return [x["field"] for x in res["mismatches"]]

    def test_identical_definitions_still_comparable(self):
        p, m = self.same(process="synthetic e+ e- -> mu+ mu-", species=[{"name": "muon"}],
                         phase_space={"definition": "synthetic fiducial region", "fiducial": True})
        self.assertTrue(gate(p, m, [], [], {})["comparable"])

    def test_a_process_change_not_comparable(self):
        p, m = self.same(process="synthetic e+ e- -> mu+ mu-")
        m["observable"]["process"] = "synthetic e+ e- -> tau+ tau-"
        r = gate(p, m, [], [], {})
        self.assertFalse(r["comparable"])
        self.assertIn("process", self.fields(r))
        self.assertEqual(r["status"], "unresolved")
        self.assertTrue(all(x["resolve"] for x in r["mismatches"]))

    def test_process_on_one_side_only_unresolved(self):
        p, m = self.same(process="synthetic e+ e- -> mu+ mu-")
        del m["observable"]["process"]
        self.assertIn("process", self.fields(gate(p, m, [], [], {})))

    def test_b_species_change_not_comparable(self):
        p, m = self.same(species=[{"name": "muon"}])
        m["observable"]["species"] = [{"name": "tau"}]
        r = gate(p, m, [], [], {})
        self.assertFalse(r["comparable"])
        self.assertIn("species", self.fields(r))

    def test_c_phase_space_change_not_comparable(self):
        p, m = self.same(phase_space={"definition": "synthetic fiducial region", "fiducial": True})
        m["observable"]["phase_space"] = {"definition": "|cos theta| < 0.5 and pT > 20 GeV", "fiducial": True}
        r = gate(p, m, [], [], {})
        self.assertFalse(r["comparable"])
        self.assertIn("phase_space", self.fields(r))

    def test_structured_phase_space_cuts_compared(self):
        cuts = [{"variable": "pT", "unit": "GeV", "low": 20.0, "high": None}]
        p, m = self.same(phase_space={"definition": "a", "fiducial": True, "cuts": cuts})
        m["observable"]["phase_space"] = {"definition": "b", "fiducial": True, "cuts": copy.deepcopy(cuts)}
        self.assertTrue(gate(p, m, [], [], {})["comparable"], "equal structured cuts decide, whatever the free text")
        m["observable"]["phase_space"]["cuts"][0]["low"] = 25.0
        r = gate(p, m, [], [], {})
        self.assertIn("phase_space.cuts", self.fields(r))
        self.assertEqual(r["status"], "not-comparable")

    def test_named_mapping_with_justification_resolves(self):
        p, m = self.same(process="e+e- -> mu+mu- (one photon)")
        m["observable"]["process"] = "e+e- -> mu+mu- (generator)"
        bare = [{"field": "process", "action": "equivalent"}]
        self.assertFalse(gate(p, m, [], bare, {})["comparable"], "a mapping without a justification is not evidence")
        mapped = [{"field": "process", "action": "equivalent", "justification": "same final state; the generator has no Z"}]
        r = gate(p, m, [], mapped, {})
        self.assertTrue(r["comparable"], r["mismatches"])
        self.assertEqual(r["definition_mappings_applied"], mapped)

    def test_d_second_axis_compared(self):
        two = [{"name": "x", "unit": "1", "edges": list(EDGES)}, {"name": "sqrt_s", "unit": "GeV", "edges": [80.0, 90.0, 100.0]}]
        p, m = self.same(variables=copy.deepcopy(two))
        self.assertTrue(gate(p, m, [], [], {})["comparable"])
        m["observable"]["variables"][1] = {"name": "pT", "unit": "TeV", "edges": [0.0, 1.0, 5.0]}
        r = gate(p, m, [], [], {})
        self.assertFalse(r["comparable"])
        self.assertTrue({"variables[1].name", "variables[1].unit", "variables[1].binning"} <= set(self.fields(r)), self.fields(r))

    def test_axis_transformations_on_multi_dimensional_rejected(self):
        two = [{"name": "x", "unit": "1", "edges": list(EDGES)}, {"name": "y", "unit": "1", "edges": [0.0, 1.0, 2.0]}]
        p, m = self.same(variables=copy.deepcopy(two), bin_semantics="bin-integrated", quantity="cross-section")
        m["observable"]["variables"][0]["edges"] = [-1.0, 0.0, 1.0]
        r = gate(p, m, [{"kind": "rebin", "owner": "hep-theory", "edges": [-1.0, 0.0, 1.0]}], [], {})
        self.assertFalse(r["comparable"])
        self.assertIn("multi-dimensional", r["mismatches"][0]["reason"])

    def test_fiducial_restriction_needs_matching_measurement_definition(self):
        cuts = [{"variable": "x", "unit": "1", "low": -0.5, "high": 0.5}]
        p = pred()
        p["parameter_point"] = {}
        m = meas(phase_space={"definition": "|x| < 0.5", "fiducial": True, "cuts": cuts},
                 variables=[{"name": "x", "unit": "1", "edges": [-0.5, 0.0, 0.5]}])
        t = [{"kind": "fiducial-restriction", "owner": "hep-theory", "variable": "x", "range": [-0.5, 0.5]}]
        r = gate(p, m, t, [], {})
        self.assertTrue(r["comparable"], r["mismatches"])
        m["observable"]["phase_space"] = {"definition": "|x| < 0.5", "fiducial": True}
        r = gate(p, m, t, [], {})
        self.assertEqual(r["status"], "unresolved")
        self.assertIn("phase_space", self.fields(r))


class VariableChangeAndUnitsSTH13(unittest.TestCase):
    """STH-T1.3: a variable change carries the image of every edge and a declared Jacobian; a unit conversion a finite
    positive factor. Both are recorded in the transformation record."""
    Y_EDGES = [0.0, 0.25, 1.0, 2.25, 4.0]  # y = (x + 1)^2 on the x edges

    def _pred_meas(self):
        p = pred()
        m = meas(variables=[{"name": "y", "unit": "1", "edges": list(self.Y_EDGES)}])
        return p, m

    def _vc(self, **kw):
        t = {"kind": "variable-change", "owner": "hep-theory", "justification": "synthetic", "from": "x", "to": "y", "unit": "1",
             "edges": list(self.Y_EDGES), "jacobian": {"expression": "dy/dx = 2 (x + 1)", "ref": "synthetic-derivation.md"}}
        t.update(kw)
        return t

    def test_declared_change_is_comparable_and_recorded(self):
        p, m = self._pred_meas()
        r = gate(p, m, [self._vc()], [], COND)
        self.assertTrue(r["comparable"], r["mismatches"])
        rec = r["transformations"][0]
        self.assertEqual(rec["edge_map"], {"from": EDGES, "to": self.Y_EDGES})
        self.assertEqual((rec["before"]["variable"], rec["after"]["variable"]), ("x", "y"))

    def test_incomplete_or_undeclared_changes(self):
        p, m = self._pred_meas()
        cases = {"no_edges": (self._vc(edges=None), "not-comparable"),
                 "short_edges": (self._vc(edges=self.Y_EDGES[:-1]), "not-comparable"),
                 "non_monotonic": (self._vc(edges=[0.0, 1.0, 0.5, 2.0, 4.0]), "not-comparable"),
                 "bare_word_jacobian": (self._vc(jacobian="yes"), "unresolved"),
                 "object_without_ref": (self._vc(jacobian={"expression": "2 (x + 1)"}), "unresolved"),
                 "same_variable": (self._vc(to="x"), "not-comparable")}
        for name, (t, status) in cases.items():
            with self.subTest(name):
                t = {k: v for k, v in t.items() if v is not None}
                self.assertEqual(gate(p, m, [t], [], COND)["status"], status)

    def test_unit_factor_is_recorded_and_checked(self):
        conv = {"kind": "unit-conversion", "owner": "hep-theory", "from": "nb", "to": "pb", "factor": 1000.0, "justification": "1 nb = 1000 pb"}
        r = gate(pred(unit="nb"), meas(), [conv], [], COND)
        self.assertTrue(r["comparable"], r["mismatches"])
        self.assertEqual(r["transformations"][0]["recorded_factor"], 1000.0)
        for f in (-3, 0, float("nan"), float("inf")):
            with self.subTest(factor=f):
                self.assertFalse(gate(pred(unit="nb"), meas(), [{**conv, "factor": f}], [], COND)["comparable"])


class CombinationIdsAndEnvelopeRowsSTH14(unittest.TestCase):
    """STH-T1.4: a dataset id used twice is not combinable; an envelope needs rows of one length."""

    def test_duplicate_id(self):
        ds = {"id": "alpha:A", "observable": obs(), "covariance": "present", "auxiliary": [], "uncertainties": []}
        r = plan_combination([dict(ds), dict(ds)], [{"between": ["alpha:A", "alpha:A"], "independent": True,
                                                    "assumption": {"justification": "synthetic", "scope": "synthetic"}}])
        self.assertEqual((r["combinable"], r["treatment"]), (False, "comparison-only"))
        self.assertIn("combine.duplicate_id", {p["code"] for p in r["problems"]})

    def test_envelope_rows(self):
        ms = {"ok": True, "alternatives": [{"id": "a"}, {"id": "b"}]}
        pres = {"kind": "min-max", "owner": "hep-theory", "justification": "synthetic"}
        bad = envelope(ms, {"a": [1, 2, 3, 4], "b": [1, 2]}, pres)
        self.assertFalse(bad["ok"])
        self.assertIn("'a': 4", bad["reason"])
        self.assertFalse(envelope(ms, {"a": [1, 2]}, pres)["ok"])
        good = envelope(ms, {"a": [1, 4], "b": [2, 3]}, pres)
        self.assertEqual((good["uncertainty"]["lower"], good["uncertainty"]["upper"]), ([1, 3], [2, 4]))


class ComposeTests(unittest.TestCase):
    def test_disjoint_namespaces_ok(self):
        r = compose([profile("experiment:a", "alpha"), profile("experiment:b", "beta")], ids=["alpha:D1", "beta:D2"])
        self.assertTrue(r["ok"], r)

    def test_namespace_collision_and_missing_dependency(self):
        r = compose([profile("experiment:a", "alpha"), profile("experiment:b", "alpha", ["experiment:c"])])
        codes = {e["code"] for e in r["errors"]}
        self.assertEqual(codes, {"compose.namespace_collision", "compose.missing_dependency"})

    def test_T06_same_local_name_distinct(self):
        r = compose([profile("experiment:ams-02", "ams02"), profile("experiment:b", "beta")], ids=["ams02:C01", "beta:C01"])
        self.assertTrue(r["ok"])
        self.assertTrue(any(n["code"] == "compose.same_local_name" for n in r["notes"]))

    def test_T06_correlation_needs_explicit_support(self):
        ps = [profile("experiment:ams-02", "ams02"), profile("experiment:b", "beta")]
        self.assertFalse(compose(ps, [{"between": ["ams02:C01", "beta:C01"]}])["ok"])
        ok = compose(ps, [{"between": ["ams02:C01", "beta:C01"], "assumption": {"justification": "synthetic test", "scope": "this test"}}])
        self.assertTrue(ok["ok"])

    def test_unqualified_and_unknown_namespace(self):
        r = compose([profile("experiment:a", "alpha")], ids=["C01", "gamma:C01"])
        self.assertEqual({e["code"] for e in r["errors"]}, {"compose.unqualified_id", "compose.unknown_namespace"})


def ds(i, aux=(), cov="present", **kw):
    return {"id": i, "observable": obs(**kw), "covariance": cov, "auxiliary": list(aux), "uncertainties": []}


ASSUME = {"justification": "synthetic test assumption", "scope": "this test only"}


class CombinationTests(unittest.TestCase):
    def codes(self, r):
        return {p["code"] for p in r["problems"]}

    def test_independence_is_never_assumed(self):
        r = plan_combination([ds("alpha:A"), ds("beta:B")])
        self.assertFalse(r["combinable"])
        self.assertEqual(r["treatment"], "comparison-only")
        self.assertIn("combine.cross_block_undeclared", self.codes(r))

    def test_declared_independence_with_scope_allowed(self):
        r = plan_combination([ds("alpha:A"), ds("beta:B")], [{"between": ["alpha:A", "beta:B"], "independent": True, "assumption": ASSUME}])
        self.assertTrue(r["combinable"], r["problems"])

    def test_T05_overlapping_auxiliary_requires_joint_treatment(self):
        dsets = [ds("alpha:A", ["alpha:lumi-calibration"]), ds("beta:B", ["alpha:lumi-calibration"])]
        r = plan_combination(dsets, [{"between": ["alpha:A", "beta:B"], "independent": True, "assumption": ASSUME}])
        self.assertIn("combine.overlap_undeclared", self.codes(r))
        self.assertIn("combine.independence_contradicted", self.codes(r))
        r = plan_combination(dsets, [{"between": ["alpha:A", "beta:B"], "source": "alpha:lumi-calibration", "assumption": ASSUME}])
        self.assertTrue(r["combinable"], r["problems"])

    def test_T09_missing_covariance_blocks_combination(self):
        r = plan_combination([ds("alpha:A", cov="absent"), ds("beta:B")],
                             [{"between": ["alpha:A", "beta:B"], "independent": True, "assumption": ASSUME}])
        self.assertIn("combine.covariance_missing", self.codes(r))

    def test_envelope_not_gaussianized(self):
        a = ds("alpha:A")
        a["uncertainties"] = [{"name": "scale", "kind": "scale-envelope", "correlation": "unknown"}]
        r = plan_combination([a, ds("beta:B")], [{"between": ["alpha:A", "beta:B"], "independent": True, "assumption": ASSUME}])
        self.assertIn("combine.non_gaussian_component", self.codes(r))

    def test_different_observables_refused(self):
        r = plan_combination([ds("alpha:A"), ds("beta:B", unit="nb")], [{"between": ["alpha:A", "beta:B"], "independent": True, "assumption": ASSUME}])
        self.assertIn("combine.not_same_observable", self.codes(r))

    def test_unsupported_correlation_refused(self):
        r = plan_combination([ds("alpha:A"), ds("beta:B")], [{"between": ["alpha:A", "beta:B"], "source": "x"}])
        self.assertIn("combine.correlation_unsupported", self.codes(r))


@unittest.skipUnless(HAVE_NP, "numpy required")
class GlsTests(unittest.TestCase):
    """T04: two illustrative datasets, same observable, declared shared covariance."""

    def doc(self, ya, yb, cov):
        n = len(ya)
        return {"datasets": [dict(ds("alpha:A", ["alpha:norm"], variables=[{"name": "x", "unit": "1", "edges": EDGES[:n + 1]}]), values=ya),
                             dict(ds("beta:B", ["alpha:norm"], variables=[{"name": "x", "unit": "1", "edges": EDGES[:n + 1]}]), values=yb)],
                "correlations": [{"between": ["alpha:A", "beta:B"], "source": "alpha:norm", "assumption": ASSUME}],
                "joint_covariance": cov}

    def test_one_bin_matches_textbook_blue(self):
        import combine_measurements as cm
        s1, s2, rho, y1, y2 = 1.0, 2.0, 0.3, 10.0, 12.0
        cov = [[s1 ** 2, rho * s1 * s2], [rho * s1 * s2, s2 ** 2]]
        r = cm.combine(self.doc([y1], [y2], cov))
        self.assertEqual(r["status"], "combined", r)
        w1 = (s2 ** 2 - rho * s1 * s2) / (s1 ** 2 + s2 ** 2 - 2 * rho * s1 * s2)
        var = (s1 ** 2 * s2 ** 2 * (1 - rho ** 2)) / (s1 ** 2 + s2 ** 2 - 2 * rho * s1 * s2)
        self.assertAlmostEqual(r["values"][0], w1 * y1 + (1 - w1) * y2, places=12)
        self.assertAlmostEqual(r["covariance"][0][0], var, places=12)

    def test_multibin_shared_normalization_matches_whitened_least_squares(self):
        import combine_measurements as cm
        ya, yb = np.array([100.0, 80.0, 60.0]), np.array([104.0, 79.0, 63.0])
        stat = np.diag(np.concatenate([ya, yb]))
        y = np.concatenate([ya, yb])
        norm = 0.02 ** 2 * np.outer(y, y)  # one shared normalization: fully correlated across both datasets
        cov = stat + norm
        r = cm.combine(self.doc(ya.tolist(), yb.tolist(), cov.tolist()))
        self.assertEqual(r["status"], "combined", r)
        L = np.linalg.cholesky(cov)
        h = np.vstack([np.eye(3), np.eye(3)])
        ref, *_ = np.linalg.lstsq(np.linalg.solve(L, h), np.linalg.solve(L, y), rcond=None)
        np.testing.assert_allclose(r["values"], ref, rtol=1e-12)

    def test_refused_without_declared_overlap(self):
        import combine_measurements as cm
        d = self.doc([1.0], [1.0], [[1.0, 0.0], [0.0, 1.0]])
        d["correlations"] = []
        self.assertEqual(cm.combine(d)["status"], "refused")

    def test_non_positive_definite_refused(self):
        import combine_measurements as cm
        self.assertEqual(cm.combine(self.doc([1.0], [1.0], [[1.0, 2.0], [2.0, 1.0]]))["status"], "refused")


def prediction_doc(aid, spec, values, status=("synthetic",)):
    return {"artifact_id": aid, "artifact_type": "prediction", "status": list(status), "bindings": {"experiments": [], "theory": []},
            "extension": {"observable": obs(), "theory_spec_ref": spec, "parameter_point": {"sqrt_s_gev": 5.0},
                          "representation": "numerical", "values": {"edges": EDGES, "values": values, "unit": "pb"},
                          "uncertainties": [], "allowed_transformations": []}}


class ModelSetTests(unittest.TestCase):
    """T03: no experiment; two competing models keep distinct assumptions."""

    def setUp(self):
        self.a = prediction_doc("model-a", "specs/a.json", [1.0, 2.0, 2.0, 1.0])
        self.b = prediction_doc("model-b", "specs/b.json", [1.2, 1.8, 2.2, 0.9])

    def test_alternatives_kept_distinct_without_experiment(self):
        ms = model_set([self.a, self.b])
        self.assertTrue(ms["ok"], ms["problems"])
        self.assertEqual([a["theory_spec_ref"] for a in ms["alternatives"]], ["specs/a.json", "specs/b.json"])
        self.assertTrue(all(a["experiment_bindings"] == [] for a in ms["alternatives"]))

    def test_shared_spec_rejected(self):
        b = copy.deepcopy(self.b)
        b["extension"]["theory_spec_ref"] = "specs/a.json"
        self.assertFalse(model_set([self.a, b])["ok"])

    def test_envelope_needs_prescription_and_is_not_gaussian(self):
        ms = model_set([self.a, self.b])
        vals = {"model-a": self.a["extension"]["values"]["values"], "model-b": self.b["extension"]["values"]["values"]}
        self.assertFalse(envelope(ms, vals)["ok"])
        env = envelope(ms, vals, {"kind": "min-max", "owner": "hep-theory", "justification": "synthetic test"})
        self.assertTrue(env["ok"])
        self.assertFalse(env["uncertainty"]["gaussian"])
        self.assertEqual(env["uncertainty"]["lower"], [1.0, 1.8, 2.0, 0.9])

    def test_validator_rejects_gaussianized_model_alternative(self):
        doc = {"contract_version": "1.0.0", "artifact_id": "x", "artifact_type": "prediction", "objective": "synthetic",
               "provenance": {"producer_skill": "hep-theory", "created": "2026-10-02"}, "status": ["synthetic"],
               "bindings": {"experiments": [], "theory": []}, "versions": {"plugin": "0.1.0", "contracts": "1.0.0", "profiles": {}},
               "inputs": [], "outputs": [], "unresolved_inputs": [],
               "extension": {"observable": obs(), "parameter_point": {}, "representation": "numerical", "allowed_transformations": [],
                             "uncertainties": [{"name": "models", "kind": "model-alternative", "correlation": "unknown", "gaussian": True}]}}
        r = validate_artifact(doc)
        self.assertIn("uncertainty.auto_gaussian", {f.code for f in r.errors})


if __name__ == "__main__":
    unittest.main()

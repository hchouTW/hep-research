"""Tests of audit_analysis_spec.py --trigger-design. Each starts from a valid synthetic design (two physics paths, both
measured on one unbiased path), introduces one defect and asserts the diagnostic. Also covers the two claims on unbiased
triggers and that a specification audited without the option keeps its outcome.
Run from the profile folder with `python3 -m unittest discover -s tests -t tests -v`."""
import contextlib
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # the ams-02 profile folder
sys.path.insert(0, str(ROOT.parents[2]))  # plugin root: core/, contracts/
sys.path.insert(0, str(ROOT / "scripts"))
import audit_analysis_spec as aas  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
SPEC, DESIGN = FIX / "spec_valid.json", FIX / "trigger_design_unbiased_stream.json"
TO_CONFIRM, NO_RULE = "trigger_design.both_fired_rule_to_confirm", "trigger_design.no_both_fired_rule"
CLAIMS = json.loads((ROOT / "evidence" / "claims.json").read_text(encoding="utf-8"))


def as_bytes(design) -> bytes:
    return json.dumps(design, indent=1).encode("utf-8")


def found(edit=None, edit_spec=None):
    """{code: severity} of the trigger-design findings, for the valid design and specification after the edits. The rules that
    a reader has to confirm are always there and are left out here; RuleTests reads them."""
    return {f["code"]: f["severity"] for f in rows(edit, edit_spec) if f["code"] != TO_CONFIRM}


def rows(edit=None, edit_spec=None):
    """The trigger-design findings of the valid design and specification after the edits."""
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    if edit is not None:
        edit(design)
    raw = as_bytes(design)
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    spec["trigger_design_ref"] = {"ref": "trigger_design.json", "sha256": hashlib.sha256(raw).hexdigest()}
    if edit_spec is not None:
        edit_spec(spec)
    report = aas.audit_spec(spec, CLAIMS, trigger_design=raw)
    return [f for f in report["findings"] if f["code"].startswith("trigger_design.")]


def plan(design, path):
    return next(p for p in design["extension"]["efficiency_plan"] if p["path"] == path)


def change(path, **fields):
    return lambda design: plan(design, path).update(fields)


def path_of(design, path_id):
    return next(p for p in design["extension"]["paths"] if p["id"] == path_id)


def later_path(*seeds, own_plan=False, **fields):
    """The valid design with a software stage whose one physics path takes everything that its seeds pass on."""
    def edit(design):
        ext = design["extension"]
        ext["graph"]["stages"].append({"id": "level3", "kind": "software", "after": ["level1"], "budget": "not-applicable",
                                       "dead_time": {"model": "none"}})
        ext["paths"].append({"id": "keep_all", "stage": "level3", "class": "event", "role": "physics", "seeds": list(seeds),
                             "streams": ["science"], "logic": {"op": "accept"}, **fields})
        if own_plan:
            ext["efficiency_plan"].append(dict(plan(design, "ions"), id="keep_all_from_unbiased", path="keep_all"))
    return edit


def random_unbiased(design):
    path_of(design, "unbiased").update({"logic": {"op": "random"}, "class": "periodic-random"})
    for row in design["extension"]["efficiency_plan"]:
        row.pop("implied_reference", None)


def switched_off(path_id):
    def edit(design):
        path_of(design, path_id)["prescale"] = 0
    return edit


def second_unbiased(**fields):
    def edit(design):
        design["extension"]["paths"].append(dict(json.loads(json.dumps(path_of(design, "unbiased"))), id="unbiased_em", prescale=1000, **fields))
    return edit


def both(*edits):
    def edit(design):
        for one in edits:
            one(design)
    return edit


class RefusedDesignTests(unittest.TestCase):
    def test_valid_design_that_the_specification_names_has_no_finding(self):
        self.assertEqual(found(), {})

    def test_only_one_of_two_physics_paths_is_measured_on_the_unbiased_trigger(self):
        def drop(design):
            design["extension"]["efficiency_plan"].remove(plan(design, "ions"))
        self.assertEqual(found(drop)["trigger_design.not_unbiased_stream"], "error")
        for method in ("simulation", "orthogonal-reference", "emulation-on-unbiased", "unknown"):
            self.assertEqual(found(change("ions", method=method)).get("trigger_design.not_unbiased_stream"), "error", method)

    def test_the_finding_names_the_path_that_is_not_measured(self):
        design = json.loads(DESIGN.read_text(encoding="utf-8"))
        change("ions", method="simulation")(design)
        report = aas.audit_spec(json.loads(SPEC.read_text(encoding="utf-8")), CLAIMS, trigger_design=as_bytes(design))
        paths = [f["path"] for f in report["findings"] if f["code"] == "trigger_design.not_unbiased_stream"]
        self.assertEqual(paths, ["trigger_design.paths.ions"])

    def test_another_method_beside_the_unbiased_one_is_accepted(self):
        def add(design):
            design["extension"]["efficiency_plan"].append(dict(plan(design, "ions"), id="cross_check", method="simulation"))
        self.assertFalse({"trigger_design.not_unbiased_stream", "trigger_design.reference_not_unbiased"} & set(found(add)))

    def test_reference_that_is_not_an_unbiased_path(self):
        def role(design):
            design["extension"]["paths"][2]["role"] = "reference"
        for edit in (role, change("ions", reference_path="single_charge"), change("ions", reference_path="unknown")):
            self.assertEqual(found(edit).get("trigger_design.reference_not_unbiased"), "error")

        def left_out(design):
            del plan(design, "ions")["reference_path"]
        self.assertEqual(found(left_out).get("trigger_design.reference_not_unbiased"), "error")

    def test_no_rule_for_events_that_fire_both(self):
        def left_out(design):
            del plan(design, "ions")["both_fired_rule"]

        def listed_unknown(design):
            place = [p["path"] for p in design["extension"]["efficiency_plan"]].index("ions")
            plan(design, "ions")["both_fired_rule"] = "unknown"
            design["unresolved_inputs"] = [f"$.extension.efficiency_plan[{place}].both_fired_rule"]
        edits = {"left out": left_out, "listed unknown": listed_unknown}
        edits.update({repr(text): change("ions", both_fired_rule=text) for text in ("", "  ", "unknown", " Unknown ", "none", "TBD")})
        for name, edit in edits.items():
            self.assertEqual(found(edit).get("trigger_design.no_both_fired_rule"), "error", name)

    def test_no_physics_path(self):
        def edit(design):
            for path in design["extension"]["paths"][:2]:
                path["role"] = "monitoring"
        self.assertEqual(found(edit).get("trigger_design.no_physics_path"), "error")


class RuleTests(unittest.TestCase):
    """The audit finds a missing rule and the listed markers; every other text is an open item for a reader."""

    def of_ions(self, text, *edits):
        design_rows = rows(both(change("ions", both_fired_rule=text), *edits))
        return [f for f in design_rows if f["path"].endswith(".ions_from_unbiased") and f["code"] in (NO_RULE, TO_CONFIRM)]

    def test_a_marker_is_an_error_wherever_it_stands(self):
        for text, marker in (("TBD", "tbd"), ("The weight of events that fire both triggers is TBD.", "tbd"),
                             ("weight one (tbc)", "tbc"), ("TBA", "tba"),
                             ("權重TBD", "tbd"), ("ＴＯＤＯ: ask the trigger group", "todo"), ("counted once; to do", "to do"), ("FIXME weight", "fixme"), ("xxx", "xxx"),
                             ("placeholder for the rule", "placeholder"), ("still undecided", "undecided"), ("we decide later", "decide later"),
                             ("If an event fires both triggers the weight is to be agreed.", "to be agreed"), ("Not  yet\ndefined!", "not yet defined"),
                             ("weight one, to-be-confirmed", "to be confirmed"),
                             *((f"weight one, to{h}be{h}decided", "to be decided") for h in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\uff0d"),
                             ("the weight is yet to be determined", "yet to be determined"),
                             ("兩個觸發都有的事例權重待定", "待定"), ("計一次，待確認", "待確認"), ("权重尚未决定", "尚未决定"), ("稍後再決定", "稍後再決定"),
                             ("權重未定", "未定"), ("N/A", "n/a"), ("N\u2013A", "n/a"), ("weight one, to be de\u00adcided", "to be decided"), ("weight one, to be de\u200bcided", "to be decided"),
                             ("weight one, to\u2043be\u2e3adecided", "to be decided"), (" none. ", "none"), ("Unknown", "unknown"),
                             ("events whose charge is not yet defined are counted once", "not yet defined")):  # a real rule: reword it
            found_rows = self.of_ions(text)
            self.assertEqual([(f["code"], f["severity"]) for f in found_rows], [(NO_RULE, "error")], text)
            self.assertIn(f"the marker '{marker}'", found_rows[0]["message"])
            self.assertIn(f"both_fired_rule is {text!r}", found_rows[0]["message"])

    def test_every_listed_marker_works_and_is_printed_in_the_page(self):
        page = (ROOT / "modules" / "methods" / "analysis-artifacts.md").read_text(encoding="utf-8")
        for marker in (*aas.MARKER_WORDS, *aas.MARKERS_ZH, *(f"{a} {b}" for a in aas.MARKER_STARTS for b in aas.MARKER_VERBS)):
            self.assertIn("marker", aas._rule_problem(f"weight one, {marker}, for both"), marker)
        for marker in aas.MARKERS_ALONE:
            self.assertIn("marker", aas._rule_problem(marker))
            self.assertIsNone(aas._rule_problem(f"{marker} is lost, weight one"))
        words, starts, chinese, alone = re.findall(r"^  - (.+)[;.]$", page[page.index("**No rule**"):page.index("- A marker counts wherever")], re.M)
        starts, verbs = starts.split(" directly before ")
        chinese = chinese.split(" (but not 未定義)")[0].split(", ")
        simplified = [m.translate(str.maketrans("決確認討論後", "决确认讨论后")) for m in chinese]
        for printed, used in ((words.split(", "), aas.MARKER_WORDS), (re.findall('"(.+?)"', starts), aas.MARKER_STARTS),
                              (re.split(", | or ", verbs), aas.MARKER_VERBS),
                              (chinese + simplified, aas.MARKERS_ZH), (alone.split(", only")[0].split(", "), aas.MARKERS_ALONE)):
            self.assertEqual(set(printed), set(used))  # both directions: a marker lost in the code or in the page

    def test_page_and_help_say_which_rules_are_not_read_and_that_no_field_closes_the_item(self):
        page = (ROOT / "modules" / "methods" / "analysis-artifacts.md").read_text(encoding="utf-8")
        for text in (page, " ".join(aas.__doc__.split())):
            for part in ("o field closes ", "trigger_design.invalid",
                         "breaks the schema (except by an empty text) or has an error in its structure, such as an unknown or repeated id or a gap",
                         "off in every prescale column, and the rules of plans of other methods"):
                self.assertIn(part, text)

        def repeated_id(design):
            design["extension"]["paths"].append(dict(design["extension"]["paths"][0]))

        def gap(design):
            design["extension"]["prescale_columns"][0]["intervals"] = {"cutoff_rigidity": {"high": 8.0}}  # the range ends at 16
        no_text = [change("ions", both_fired_rule=value) for value in (None, 7, ["once"], {"a": 1}, True)]  # the schema refuses them
        for edit in (*no_text, repeated_id, gap):
            design_rows = rows(both(edit, change("single_charge", both_fired_rule="TBD")))
            listed = [f for f in design_rows if f["code"] in (NO_RULE, TO_CONFIRM, "trigger_design.invalid")]
            self.assertEqual([(f["code"], f["severity"]) for f in listed], [("trigger_design.invalid", "error")])
        empty = rows(both(change("single_charge", both_fired_rule=""), change("ions", both_fired_rule="TBD")))  # the exception: still read
        self.assertEqual([f["code"] for f in empty if f["code"] in (NO_RULE, TO_CONFIRM, "trigger_design.invalid")], ["trigger_design.invalid", NO_RULE, NO_RULE])
        off = rows(both(switched_off("ions"), change("ions", both_fired_rule="TBD")))
        self.assertFalse([f for f in off if f["path"].endswith(".ions_from_unbiased") and f["code"] in (NO_RULE, TO_CONFIRM)])
        self.assertIn("trigger_design.physics_path_off", [f["code"] for f in off])

    def test_markdown_shows_the_rule_in_a_code_span(self):
        for text in ("weight is 1/<prescale> for both", "a `b` and ``c``", "*one* | [x](y) <!-- z", "it's \"one\"", "is \"x'. A reader must answer: `", "a\nb",
                     "`<tbd>`", "is 'tbd'"):
            design_rows = self.of_ions(text)
            markdown = aas.render_markdown({"counts": {"error": 1, "warning": 0}, "findings": design_rows, "verdict": "blocked", "note": ""})
            line = next(x for x in markdown.split("\n") if ".ions_from_unbiased`" in x)
            spans = [m.group(2) for m in re.finditer(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", line)]  # as CommonMark pairs them
            self.assertEqual(spans[2:], [repr(text)], text)
            self.assertIn(repr(text), design_rows[0]["message"])
            self.assertNotIn(f"`{text!r}", design_rows[0]["message"])  # JSON keeps the plain message

    def test_no_text_is_an_error(self):
        for text in ("", "  ", "-", "?!", "……"):
            found_rows = self.of_ions(text)
            self.assertEqual([f["code"] for f in found_rows], [NO_RULE], text)
            self.assertIn("it is empty", found_rows[0]["message"])
        self.assertEqual([aas._rule_problem(x) for x in (None, 1, ["once"])], ["it is missing", "it is no text", "it is no text"])

    def test_every_other_text_is_an_open_item_with_the_full_rule(self):
        long_rule = "an event that fires both is counted once, " + "and so on, " * 100 + "with weight one"
        for text in ("weight one", "counted once", "計一次", "compté une fois", "未定義觸發位元的事例先排除；兩者皆有者權重為一", "Weight one; no event is missing.", long_rule,
                     "events with a veto do not count, all others have weight one",  # no "to do": whole words
                     "we decide the weight later", "the prescale is pending", "Counted once, I think.",
                     "可能計一次", "see the analysis note", "no rule"):  # open, unlisted
            found_rows = self.of_ions(text)
            self.assertEqual([(f["code"], f["severity"]) for f in found_rows], [(TO_CONFIRM, "unresolved")], text)
            for part in (repr(text), "'ions'", "'unbiased'", "how is such an event counted, with which weight or prescale?"):
                self.assertIn(part, found_rows[0]["message"])

    def test_one_item_for_each_plan_that_is_asked_for_a_rule(self):
        def cross_check(design):
            design["extension"]["efficiency_plan"].append(dict(plan(design, "ions"), id="cross_check", method="simulation", both_fired_rule="TBD"))
        for edit, plans in ((None, ["ions_from_unbiased", "single_charge_from_unbiased"]), (cross_check, ["ions_from_unbiased", "single_charge_from_unbiased"]),
                            (switched_off("ions"), ["single_charge_from_unbiased"])):
            listed = [f["path"].rsplit(".", 1)[1] for f in rows(edit) if f["code"] in (NO_RULE, TO_CONFIRM)]
            self.assertEqual(sorted(listed), plans)

    def test_a_correct_specification_keeps_the_open_items(self):
        spec = json.loads(SPEC.read_text(encoding="utf-8"))
        spec["trigger_design_ref"] = {"ref": DESIGN.name, "sha256": hashlib.sha256(DESIGN.read_bytes()).hexdigest()}
        before = aas.audit_spec(json.loads(SPEC.read_text(encoding="utf-8")), CLAIMS)["counts"]
        report = aas.audit_spec(spec, CLAIMS, trigger_design=DESIGN.read_bytes())
        self.assertEqual((report["verdict"], report["counts"]), ("acceptable with open inputs", dict(before, unresolved=before["unresolved"] + 2)))
        text = aas.render_markdown(report)
        rule = plan(json.loads(DESIGN.read_text(encoding="utf-8")), "ions")["both_fired_rule"]
        self.assertIn(f"`{rule!r}`", text[text.index("## Unresolved inputs"):])

    def test_the_missing_rule_does_not_cite_the_case_of_two_unbiased_triggers(self):
        row = self.of_ions("unknown")[0]
        self.assertNotIn("C256", row["message"] + row["remedy"])


class AcceptingPathTests(unittest.TestCase):
    CODE = "trigger_design.not_unbiased_stream"

    def test_physics_seeds_with_plans_suffice(self):
        cases = {"no named seed": later_path(), "physics seeds": later_path("single_charge", "ions"),
                 "an unbiased seed beside them": later_path("single_charge", "ions", "unbiased"),
                 "a random seed beside them": both(later_path("single_charge", "ions", "unbiased"), random_unbiased),
                 "no named seed, one is random": both(later_path(), random_unbiased)}
        for name, edit in cases.items():
            self.assertEqual(found(edit), {}, name)
        for role in ("reference", "monitoring", "calibration"):
            def other(design, role=role):
                design["extension"]["paths"].append(dict(path_of(design, "ions"), id="extra", role=role))
            self.assertNotIn(self.CODE, found(both(other, later_path())), role)

    def test_own_plan_of_an_accepting_path(self):
        """It measures the events of the physics seeds. The bit of the path itself is set for every unbiased event that it gets."""
        physics = ("single_charge", "ions")
        cases = {"no named seed": later_path(own_plan=True), "physics seeds": later_path(*physics, own_plan=True),
                 "an unbiased seed beside them": later_path(*physics, "unbiased", own_plan=True),
                 "a random seed beside one": both(later_path("single_charge", "unbiased", own_plan=True), random_unbiased)}
        for name, edit in cases.items():
            self.assertEqual(found(edit), {}, name)

        def alone(design):
            later_path(own_plan=True)(design)
            for path in physics:
                design["extension"]["efficiency_plan"].remove(plan(design, path))
        self.assertEqual(found(alone).get(self.CODE), "error")  # the seeds are physics paths themselves

    def test_a_physics_seed_that_cuts_needs_its_plan(self):
        def drop(design):
            design["extension"]["efficiency_plan"].remove(plan(design, "ions"))
        for name, edit in {"named": later_path("single_charge", "ions"), "not named": later_path()}.items():
            self.assertEqual(found(both(drop, edit)).get(self.CODE), "error", name)
            self.assertEqual(found(both(change("ions", method="simulation"), edit)).get(self.CODE), "error", name)

    def test_cutting_seeds_of_another_role_count_when_no_physics_path_feeds(self):
        self.assertEqual(found(later_path("unbiased")).get(self.CODE), "error")

    def test_first_stage_that_takes_every_event_loses_nothing(self):
        def takes_all(design):
            path = path_of(design, "single_charge")
            path["logic"] = {"op": "accept"}
            del path["probed_variables"]
            design["extension"]["efficiency_plan"].remove(plan(design, "single_charge"))

        def rates(design):  # every event of the stage has the path
            stage = design["extension"]["rate_estimate"]["columns"][0]["stages"][0]
            fired = {("single_charge",): 600.0, ("single_charge", "unbiased"): 2.0, ("single_charge", "ions"): 50.0,
                     ("single_charge", "ions", "unbiased"): 0.5}
            stage["pattern_table"]["patterns"] = [{"paths": list(k), "rate_hz": v, "bandwidth_Bps": 1000 * v} for k, v in fired.items()]
            stage.update(or_rate_hz=652.5, bandwidth_Bps=652500.0)
        self.assertEqual(found(both(takes_all, rates)), {})
        self.assertEqual(found(takes_all), {"trigger_design.invalid": "error"})  # a table with events that no path took contradicts it


class SwitchedOffAndOverlapTests(unittest.TestCase):
    OFF, OVERLAP = "trigger_design.physics_path_off", "trigger_design.no_unbiased_overlap_rule"

    def test_physics_path_that_is_off_everywhere_is_a_warning(self):
        def drop(design):
            design["extension"]["efficiency_plan"].remove(plan(design, "ions"))

        def rates(design):  # no event has the path
            stage = design["extension"]["rate_estimate"]["columns"][0]["stages"][0]
            stage["pattern_table"]["patterns"] = [p for p in stage["pattern_table"]["patterns"] if "ions" not in p["paths"]]
            stage.update(or_rate_hz=102.0, bandwidth_Bps=102000.0)
        off = both(switched_off("ions"), rates)
        self.assertEqual(found(off), {self.OFF: "warning"})
        self.assertEqual(found(both(off, change("ions", method="emulation-on-unbiased"))), {self.OFF: "warning"})
        self.assertEqual(found(both(off, drop)), {self.OFF: "warning", "trigger_design.invalid": "error"})  # the contract asks for the plan
        design = json.loads(DESIGN.read_text(encoding="utf-8"))
        both(off, drop)(design)
        rows = aas.audit_spec(json.loads(SPEC.read_text(encoding="utf-8")), CLAIMS, trigger_design=as_bytes(design))["findings"]
        self.assertIn("td1_plan_missing at $.extension.paths.ions", next(f["message"] for f in rows if f["code"] == "trigger_design.invalid"))

    def test_physics_path_that_is_on_in_one_column_is_measured(self):
        def edit(design):
            switched_off("ions")(design)
            design["extension"]["prescale_columns"][0]["prescales"] = {"ions": 1}
            design["extension"]["efficiency_plan"].remove(plan(design, "ions"))
        report = found(edit)
        self.assertEqual(report.get("trigger_design.not_unbiased_stream"), "error")
        self.assertNotIn(self.OFF, report)

    def test_two_unbiased_triggers_need_a_prescale_for_events_with_both(self):
        self.assertEqual(found(second_unbiased()).get(self.OVERLAP), "warning")
        rule = "weight one; with unbiased_em as well the prescale is 1/(1/100 + 1/1000 - 1/100000)"
        ruled = [change(k, both_fired_rule=rule) for k in ("ions", "single_charge")]
        self.assertNotIn(self.OVERLAP, found(both(second_unbiased(), *ruled)))
        self.assertEqual(found(both(second_unbiased(), ruled[0])).get(self.OVERLAP), "warning")  # one of the two plans is open
        for text in ("counted once, also when unbiased_em fired", "counted once with weight 1; unbiased_em is ignored", "weight 1 with unbiased_em too",
                     "with unbiased_em the weight is 90.99", "weight one with unbiased_em. The prescale is 90.99.", "the prescale with unbiased_em2 is 90.99",
                     "weight one; for events with unbiased_em too the prescale is TBD", "the prescale is 90.99 with unbiased_em; rest to be decided"):
            named = [change(k, both_fired_rule=text) for k in ("ions", "single_charge")]
            self.assertEqual(found(both(second_unbiased(), *named)).get(self.OVERLAP), "warning", text)
        for text in ("與 unbiased_em 同時觸發者，預縮放為 90.99", "weight one; pre\u2011scaled with unbiased_em by 90.99",
                     "weight one. With unbiased_em the prescale is 90.99."):
            named = [change(k, both_fired_rule=text) for k in ("ions", "single_charge")]
            self.assertNotIn(self.OVERLAP, found(both(second_unbiased(), *named)), text)

    def test_unbiased_triggers_that_do_not_fire_together(self):
        self.assertNotIn(self.OVERLAP, found(both(second_unbiased(), switched_off("unbiased_em"))))
        self.assertNotIn(self.OVERLAP, found(both(later_path("unbiased", id="passed", role="unbiased"))))  # behind the first: one prescale

    def test_the_overlap_cites_the_thesis(self):
        design = json.loads(DESIGN.read_text(encoding="utf-8"))
        second_unbiased()(design)
        rows = aas.audit_spec(json.loads(SPEC.read_text(encoding="utf-8")), CLAIMS, trigger_design=as_bytes(design))["findings"]
        self.assertEqual(["C256" in f["remedy"] for f in rows if f["code"] == self.OVERLAP], [True, True])  # one for each plan


class FileTests(unittest.TestCase):
    def test_another_artifact_and_an_object_that_is_no_artifact(self):
        for raw in (as_bytes({"artifact_type": "measurement-spec"}), SPEC.read_bytes(), b"{}"):
            report = aas.audit_spec(json.loads(SPEC.read_text(encoding="utf-8")), CLAIMS, trigger_design=raw)
            self.assertIn("trigger_design.wrong_type", {f["code"] for f in report["findings"] if f["severity"] == "error"})

    def test_design_that_does_not_validate(self):
        def no_paths(design):
            del design["extension"]["paths"]

        def no_extension(design):
            del design["extension"]

        def wrong_type(design):
            design["extension"]["efficiency_plan"] = "later"

        def unknown_field(design):
            design["extension"]["paths"][0]["pass_name"] = "x"

        def semantic(design):
            design["extension"]["paths"][0]["stage"] = "level9"
        for edit in (no_paths, no_extension, wrong_type, unknown_field, semantic):
            self.assertEqual(found(edit).get("trigger_design.invalid"), "error", edit.__name__)

    def test_open_inputs_of_the_design_are_unresolved_and_no_error(self):
        def planned(design):
            check = plan(design, "ions")["bias_check"]
            check["status"] = "planned"
            del check["result"], check["file"]
        self.assertEqual(found(planned), {"trigger_design.open_inputs": "unresolved"})


class ReferenceTests(unittest.TestCase):
    def test_hash_of_another_file(self):
        def other(spec):
            spec["trigger_design_ref"]["sha256"] = "0" * 64
        self.assertEqual(found(edit_spec=other), {"trigger_design.hash_mismatch": "error"})

    def test_reference_that_cannot_identify_a_file(self):
        good = {"ref": "trigger_design.json", "sha256": "a" * 64}
        for bad in ("trigger_design.json", None, [], {"ref": "trigger_design.json"}, dict(good, ref=" "), dict(good, sha256="A" * 64),
                    dict(good, sha256="unknown"), dict(good, sha256=7)):
            self.assertEqual(found(edit_spec=lambda spec, bad=bad: spec.update(trigger_design_ref=bad)), {"trigger_design.bad_ref": "error"}, bad)

    def test_unknown_reference_and_no_reference(self):
        self.assertEqual(found(edit_spec=lambda spec: spec.update(trigger_design_ref="unknown")), {"trigger_design.ref_unknown": "unresolved"})
        self.assertEqual(found(edit_spec=lambda spec: spec.pop("trigger_design_ref")), {"trigger_design.not_named": "warning"})

    def test_without_a_file(self):
        spec = json.loads(SPEC.read_text(encoding="utf-8"))
        self.assertFalse([f for f in aas.audit_spec(spec, CLAIMS)["findings"] if f["code"].startswith("trigger_design.")])
        spec["trigger_design_ref"] = {"ref": "trigger_design.json", "sha256": "a" * 64}
        report = aas.audit_spec(spec, CLAIMS)
        self.assertEqual([(f["severity"], f["code"]) for f in report["findings"] if f["code"].startswith("trigger_design.")],
                         [("unresolved", "trigger_design.not_read")])
        self.assertEqual(report["verdict"], "acceptable with open inputs")


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = aas.main([str(a) for a in argv])
        return code, json.loads(buf.getvalue())

    def folder(self) -> Path:
        workdir = tempfile.TemporaryDirectory()
        self.addCleanup(workdir.cleanup)
        return Path(workdir.name)

    def test_specification_without_a_design_keeps_its_outcome(self):
        code, report = self.run_cli(SPEC)
        self.assertEqual((code, report["verdict"], report["counts"]),
                         (0, "acceptable with open inputs", {"error": 0, "warning": 0, "proposal": 1, "unresolved": 2}))

    def test_named_design_passes_and_a_refused_one_fails(self):
        folder = self.folder()
        spec = json.loads(SPEC.read_text(encoding="utf-8"))
        spec["trigger_design_ref"] = {"ref": DESIGN.name, "sha256": hashlib.sha256(DESIGN.read_bytes()).hexdigest()}
        (folder / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
        code, report = self.run_cli(folder / "spec.json", "--trigger-design", DESIGN, "--strict")
        self.assertEqual((code, report["verdict"]), (0, "acceptable with open inputs"))
        design = json.loads(DESIGN.read_text(encoding="utf-8"))
        change("ions", both_fired_rule="unknown")(design)
        (folder / "design.json").write_bytes(as_bytes(design))
        code, report = self.run_cli(folder / "spec.json", "--trigger-design", folder / "design.json")
        self.assertEqual((code, report["verdict"]), (1, "blocked"))

    def test_unreadable_design(self):
        folder = self.folder()
        (folder / "list.json").write_text("[]", encoding="utf-8")
        (folder / "text.json").write_text("no JSON", encoding="utf-8")
        (folder / "binary.json").write_bytes(b"\xff\xfe\x00")
        for name in ("list.json", "text.json", "binary.json", "missing.json"):
            code, report = self.run_cli(SPEC, "--trigger-design", folder / name)
            self.assertEqual((code, report["verdict"]), (2, "unreadable"), name)

    def test_deeply_nested_files(self):
        folder = self.folder()
        artifact = {"artifact_type": "trigger-design", "extension": None}
        for depth in (400, 100_000):
            text = json.dumps(artifact).replace("null", "[" * depth + "]" * depth)
            (folder / "deep.json").write_text(text, encoding="utf-8")
            code, report = self.run_cli(SPEC, "--trigger-design", folder / "deep.json")
            self.assertIn((code, report["verdict"]), {(2, "unreadable"), (1, "blocked")} if depth == 400 else {(2, "unreadable")}, depth)
        self.assertIn("nested too deeply", report["error"])
        code, report = self.run_cli(folder / "deep.json")  # as the specification
        self.assertEqual((code, report["verdict"]), (2, "unreadable"))

    def test_repeated_key(self):
        folder = self.folder()
        text = DESIGN.read_text(encoding="utf-8")
        name = '"both_fired_rule": '
        (folder / "twice.json").write_text(text.replace(name, name + '"unknown", ' + name, 1), encoding="utf-8")
        code, report = self.run_cli(SPEC, "--trigger-design", folder / "twice.json")
        self.assertEqual((code, report["verdict"]), (2, "unreadable"))
        self.assertIn("both_fired_rule", report["error"])

    def test_contract_warnings_are_counted_and_not_judged(self):
        code, report = self.run_cli(SPEC, "--trigger-design", DESIGN)
        listed = [f for f in validate_artifact(json.loads(DESIGN.read_text(encoding="utf-8"))).findings if f.severity == "warning"]
        self.assertGreater(len(listed), 0)
        self.assertEqual(report["trigger_design"]["contract_warnings"], len(listed))
        self.assertIn("contracts/trigger_design.py check", report["trigger_design"]["see"])
        self.assertIn(f"{len(listed)} warning(s)", aas.render_markdown(report))
        self.assertNotIn("trigger_design", self.run_cli(SPEC)[1])


class UnbiasedTriggerClaimTests(unittest.TestCase):
    BY_ID = {c["id"]: c for c in CLAIMS}

    def test_the_claims_follow_the_words_of_their_sources(self):
        """Full phrases with their numbers, as read in the sources: '1/100' alone is also part of '1/1000'."""
        proton, thesis = self.BY_ID["ams02:C255"], self.BY_ID["ams02:C256"]
        for text in ("1/100 of the events with a coincidence of signals from at least 3 TOF planes are tagged as unbiased", "N_phys / (N_phys + 100 N_unb)",
                     "constant above 20 GV within 1%", "systematic error of 1% is due to the limited statistics of the unbiased sample"):
            self.assertIn(text, proton["claim"])
        for text in ("either via the unbiased charged trigger (TOF, prescaled by 100) or via the unbiased EM trigger (ECAL, prescaled by 1000)",
                     "otherwise the prescaling factor to use is undefined", "1/f = 1/100 + 1/1000 - 1/(100 x 1000), f about 90.99",
                     "N_phys / (N_phys + sum of f N over the three classes of unbiased events)"):
            self.assertIn(text, thesis["claim"])
        self.assertEqual({c["support_kind"] for c in (proton, thesis)}, {"third_party_context"})  # tier-3 sources
        for text in ("Section 4.5.2, p. 95, eqs. (4.18)-(4.19)", "Section 3.8, pp. 40-41"):
            self.assertIn(text, thesis["location"])
        self.assertEqual((thesis["scope"]["range"], thesis["scope"]["data_period"]), ("0.5-1000 GeV (time-averaged fluxes)", "2011-05-20 to 2017-11-12"))

    def test_the_sources_of_the_claims(self):
        sources = {s["id"]: s for s in json.loads((ROOT / "evidence" / "sources.json").read_text(encoding="utf-8"))}
        for claim, source, arxiv, dois in (("ams02:C255", "ams02:S82", "1402.0467", []),
                                           ("ams02:C256", "ams02:S83", "2006.13210", ["10.18154/RWTH-2020-02650"])):
            row = sources[source]
            self.assertEqual(self.BY_ID[claim]["source_ids"], [source])
            self.assertEqual((row["arxiv_ids"], row["url"], row["dois"]), ([arxiv], f"https://arxiv.org/abs/{arxiv}", dois))
            self.assertIn(f"arXiv:{arxiv}", row["locator_text"])
            self.assertTrue(row["title"].endswith(f"arXiv:{arxiv}"))

    def test_the_combined_prescale_of_the_thesis_follows_from_its_two_prescales(self):
        self.assertAlmostEqual(1 / (1 / 100 + 1 / 1000 - 1 / (100 * 1000)), 90.99, places=2)


if __name__ == "__main__":
    unittest.main()

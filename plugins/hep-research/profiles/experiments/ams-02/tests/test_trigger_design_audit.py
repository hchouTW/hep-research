"""Tests of audit_analysis_spec.py --trigger-design. Each starts from a valid synthetic design (two physics paths, both
measured on one unbiased path), introduces one defect and asserts the diagnostic. Also covers the two claims on unbiased
triggers and that a specification audited without the option keeps its outcome.
Run from the profile folder with `python3 -m unittest discover -s tests -t tests -v`."""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # the ams-02 profile folder
sys.path.insert(0, str(ROOT.parents[2]))  # plugin root: core/, contracts/
sys.path.insert(0, str(ROOT / "scripts"))
import audit_analysis_spec as aas  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
SPEC, DESIGN = FIX / "spec_valid.json", FIX / "trigger_design_unbiased_stream.json"
CLAIMS = json.loads((ROOT / "evidence" / "claims.json").read_text(encoding="utf-8"))


def as_bytes(design) -> bytes:
    return json.dumps(design, indent=1).encode("utf-8")


def found(edit=None, edit_spec=None):
    """{code: severity} of the trigger-design findings, for the valid design and specification after the edits."""
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    if edit is not None:
        edit(design)
    raw = as_bytes(design)
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    spec["trigger_design_ref"] = {"ref": "trigger_design.json", "sha256": hashlib.sha256(raw).hexdigest()}
    if edit_spec is not None:
        edit_spec(spec)
    report = aas.audit_spec(spec, CLAIMS, trigger_design=raw)
    return {f["code"]: f["severity"] for f in report["findings"] if f["code"].startswith("trigger_design.")}


def plan(design, path):
    return next(p for p in design["extension"]["efficiency_plan"] if p["path"] == path)


def change(path, **fields):
    return lambda design: plan(design, path).update(fields)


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

    def test_path_that_accepts_all_its_seeds_is_measured_at_them(self):
        def software(*seeds):
            def edit(design):
                design["extension"]["graph"]["stages"].append({"id": "level3", "kind": "software", "after": ["level1"],
                                                               "budget": "not-applicable", "dead_time": {"model": "none"}})
                design["extension"]["paths"].append({"id": "keep_all", "stage": "level3", "class": "event", "role": "physics", "seeds": list(seeds),
                                                     "streams": ["science"], "logic": {"op": "accept"}})
            return edit
        self.assertNotIn("trigger_design.not_unbiased_stream", found(software("single_charge", "ions")))

        def seed_without_plan(design):
            software("single_charge", "ions")(design)
            design["extension"]["efficiency_plan"].remove(plan(design, "ions"))
        self.assertEqual(found(seed_without_plan).get("trigger_design.not_unbiased_stream"), "error")
        self.assertEqual(found(software()).get("trigger_design.not_unbiased_stream"), "error")  # names no seed: it states no place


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


class UnbiasedTriggerClaimTests(unittest.TestCase):
    BY_ID = {c["id"]: c for c in CLAIMS}

    def test_the_claims_follow_the_words_of_their_sources(self):
        proton, thesis = self.BY_ID["ams02:C255"], self.BY_ID["ams02:C256"]
        for text in ("at least 3 TOF planes", "1/100", "due to the limited statistics of the unbiased sample"):
            self.assertIn(text, proton["claim"])
        for text in ("either via the unbiased charged trigger", "undefined", "90.99"):
            self.assertIn(text, thesis["claim"])
        self.assertEqual({c["support_kind"] for c in (proton, thesis)}, {"third_party_context"})  # tier-3 sources

    def test_the_combined_prescale_of_the_thesis_follows_from_its_two_prescales(self):
        self.assertAlmostEqual(1 / (1 / 100 + 1 / 1000 - 1 / (100 * 1000)), 90.99, places=2)


if __name__ == "__main__":
    unittest.main()

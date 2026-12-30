"""trigger-design/1 (contracts 3.40.0): rules TD0 to TD13, the trigger-rate-table/1 reader, the project check, the
statuses illustrative and provisional, and the binding of a measurement-spec. Fixtures: trigger_design_fixtures.py."""
from __future__ import annotations

import copy
import itertools
import json
import random
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
import trigger_design_fixtures as fixtures  # noqa: E402
from contracts.dependencies import validate_dependencies  # noqa: E402
from contracts.trigger_design import (PROJECT_CHECK, check_project, check_rate_table, cover_problems,  # noqa: E402
                                      kept_fraction, sizing_sigma, table_totals)
from contracts.validate import publication_gate, validate_artifact  # noqa: E402
from core.interpreter_guard import child_flags  # noqa: E402

CODE = "trigger_design."


def codes(rep, *severities) -> set:
    return {f.code for f in rep.findings if f.severity in (severities or ("error",))}


class SingleFileRules(unittest.TestCase):
    def test_passing_designs_have_no_finding_but_the_project_check(self):
        for name, doc in fixtures.VALID.items():
            with self.subTest(name=name):
                rep = validate_artifact(doc)
                self.assertEqual(codes(rep, "error", "unresolved"), set())
                if doc["status"] != ["illustrative"]:  # the relaxed rules warn about what a structure-only encoding lacks
                    self.assertEqual(codes(rep, "warning"), {PROJECT_CHECK})

    def test_each_defect_gives_only_its_code(self):
        for name, (doc, expected) in fixtures.INVALID.items():
            with self.subTest(name=name):
                self.assertEqual(set(expected), codes(validate_artifact(doc)))

    def test_every_rule_has_a_negative_fixture(self):
        found = {int(m.group(1)) for _, c in fixtures.INVALID.values() for m in [re.match(r"trigger_design\.td(\d+)_", c[0])] if m}
        found |= {int(m.group(1)) for _, _, c in fixtures.PROJECT_CASES.values() for x in c for m in [re.match(r"trigger_design\.td(\d+)_", x)] if m}
        self.assertEqual(found, set(range(14)))

    def test_unresolved_is_not_an_error(self):
        for name, (doc, expected) in fixtures.UNRESOLVED.items():
            with self.subTest(name=name):
                rep = validate_artifact(doc)
                self.assertEqual(codes(rep), set())
                self.assertEqual(codes(rep, "unresolved"), set(expected))

    def test_illustrative_turns_relaxed_rules_into_warnings(self):
        for name, (doc, expected) in fixtures.WARNING.items():
            with self.subTest(name=name):
                rep = validate_artifact(doc)
                self.assertEqual(codes(rep, "error", "unresolved"), set())
                self.assertLessEqual(set(expected), codes(rep, "warning"))

    def test_a_written_verdict_is_ignored(self):
        doc = copy.deepcopy(fixtures.INVALID["trigger_design_td4_headroom_ignored"][0])
        fixtures.stage(doc["extension"], "software")["budget"]["verdict"] = "pass"
        doc["extension"]["robustness"][0]["verdict"] = "pass"
        self.assertEqual(codes(validate_artifact(doc)), {CODE + "td4_budget_exceeded"})

    def test_a_variation_that_need_not_hold_is_a_warning(self):
        def edit(_doc, ext):
            ext["robustness"][0]["must_hold"] = False
            ext["robustness"][0]["columns"][1]["stages"][1]["or_rate_hz"] = 241.0
        rep = validate_artifact(fixtures.trigger_design(edit))
        self.assertEqual(codes(rep), set())
        self.assertIn(CODE + "td4_budget_exceeded", codes(rep, "warning"))

    def test_an_absent_block_is_an_error(self):
        """Without an objective a design is unresolved (fixtures.OMITTED)."""
        expected = {"rate_estimate": "td3_rate_estimate_missing", "efficiency_plan": "td1_plan_missing",
                    "optimization": "td6_optimization_missing"}
        for key, code in expected.items():
            with self.subTest(key=key):
                self.assertIn(CODE + code, codes(validate_artifact(fixtures.trigger_design(lambda _d, e, k=key: e.pop(k)))))

    def test_multi_dimensional_cover(self):
        variables = [{"name": "x", "low": 0.0, "high": 2.0}, {"name": "season", "values": ["summer", "winter"]}]
        boxes = [{"id": "a", "intervals": {"x": {"low": 0.0, "high": 1.0}}},
                 {"id": "b", "intervals": {"x": {"low": 1.0, "high": 2.0}, "season": {"values": ["summer"]}}}]
        self.assertEqual([k for k, _ in cover_problems(variables, boxes)], ["gap"])
        boxes.append({"id": "c", "intervals": {"x": {"low": 0.5, "high": 2.0}, "season": {"values": ["winter"]}}})
        self.assertEqual([k for k, _ in cover_problems(variables, boxes)], ["overlap"])


class RateTable(unittest.TestCase):
    def test_kept_fraction_against_enumeration(self):
        """Independent counters: every joint counter state; coherent: every value of the shared counter."""
        for prescales in ((2, 3), (4, 4, 2), (1, 5), (6, 3, 2)):
            shares = [1.0 / d for d in prescales]
            states = list(itertools.product(*(range(d) for d in prescales)))
            kept = sum(any(c == 0 for c in s) for s in states) / len(states)
            self.assertAlmostEqual(kept_fraction(shares, "independent-random"), kept, places=12)
            shared = 60
            self.assertAlmostEqual(kept_fraction(shares, "coherent"), sum(any(u < shared / d for d in prescales) for u in range(shared)) / shared)

    def test_unique_rates_against_enumeration(self):
        generator = random.Random(1)
        prescales, streams = {"a": 2, "b": 3, "c": 0}, {"a": ["s"], "b": ["s"], "c": ["s"]}
        table = {"prescale_state": "raw", "prescale_model": "independent-random", "patterns": [
            {"paths": list(p), "rate_hz": generator.uniform(1, 9), "bandwidth_Bps": 1.0} for n in (1, 2, 3) for p in itertools.combinations("abc", n)]}
        total, unique = 0.0, dict.fromkeys("abc", 0.0)
        for pattern in table["patterns"]:
            for state in itertools.product(range(2), range(3)):
                kept = [p for p, c in zip("ab", state) if p in pattern["paths"] and c == 0]
                total += pattern["rate_hz"] / 6 * bool(kept)
                if len(kept) == 1:
                    unique[kept[0]] += pattern["rate_hz"] / 6
        got = table_totals(table, prescales, streams)
        self.assertAlmostEqual(got["rate_hz"], total)
        for path, rate in unique.items():
            self.assertAlmostEqual(got["paths"][path][1], rate)

    def test_document(self):
        self.assertEqual(check_rate_table(fixtures.rate_table()).findings, [])
        def table(edit):
            doc = fixtures.rate_table()
            edit(doc)
            return codes(check_rate_table(doc))
        self.assertEqual(table(lambda d: d["entries"][0].update(or_rate_hz=101.0)), {"trigger_rate_table.or_rate_mismatch"})
        self.assertEqual(table(lambda d: d["entries"].append(d["entries"][0])), {"trigger_rate_table.entry_repeated"})
        self.assertEqual(table(lambda d: d["paths"].pop("sw_jet")), {"trigger_rate_table.unknown_path"})
        self.assertEqual(table(lambda d: d.update(source_class="simulation")), {"trigger_rate_table.not_provisional"})
        self.assertEqual(table(lambda d: d.pop("entries")), {"schema.required"})

    def test_sizing_sigma_against_toys(self):
        """The background terms of TD2: spread of the estimator with known and with sideband-subtracted background."""
        generator = random.Random(2)
        row = {"efficiency": 0.8, "signal_probes": 900.0, "background_pass": 400.0, "background_fail": 600.0, "target_sigma": 1.0}

        def poisson(mean):  # normal approximation, the means are above 180
            return generator.gauss(mean, mean ** 0.5)
        for estimate, ratio in (("known", None), ("sideband", 2.0)):
            values = []
            for _ in range(20000):
                def subtracted(mean):
                    return mean - (poisson(mean * ratio) / ratio if ratio else mean)
                passing = poisson(720.0) + poisson(400.0) - 400.0 + subtracted(400.0)
                failing = poisson(180.0) + poisson(600.0) - 600.0 + subtracted(600.0)
                values.append(passing / (passing + failing))
            mean = sum(values) / len(values)
            spread = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
            sigma = sizing_sigma({"prescale": 1, "background_estimate": estimate, "sideband_width_ratio": ratio}, row)
            self.assertAlmostEqual(spread / sigma, 1.0, delta=0.03)


class ProjectCheckCases(unittest.TestCase):
    def test_committed_cases(self):
        expected = json.loads((fixtures.OUT / "cases.json").read_text(encoding="utf-8"))["cases"]
        self.assertEqual(set(expected), set(fixtures.PROJECT_CASES))
        for name, want in expected.items():
            with self.subTest(name=name):
                root = fixtures.OUT / name
                got = check_project(root, root / "artifacts", root / "decisions", root / "records" / "exposure.json")
                self.assertEqual(got["status"], want["status"], got)
                wrong = {f["code"] for d in got["designs"] for f in d["findings"] if f["severity"] in ("error", "unresolved")}
                self.assertEqual(wrong, set(want["codes"]))
                self.assertEqual(got["designs"][0]["measurement_specs"], ["artifacts/measurement_spec.json"])

    def test_the_committed_cases_are_the_generated_ones(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, (edits, _, _) in fixtures.PROJECT_CASES.items():
                fixtures.build_project(Path(folder) / name, **edits)
                def files(root):
                    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*.json")}
                self.assertEqual(files(Path(folder) / name), files(fixtures.OUT / name), name)

    def run_edited(self, **edits) -> set:
        with tempfile.TemporaryDirectory() as folder:
            fixtures.build_project(Path(folder) / "p", **edits)
            got = check_project(Path(folder) / "p", Path(folder) / "p" / "artifacts")
            return {f["code"] for d in got["designs"] for f in d["findings"] if f["severity"] in ("error", "unresolved")}

    def test_other_ways_to_fail(self):
        cases = {
            "file_outside_root": {"design": lambda _d, e: e["optimization"]["pareto_file"].update(ref="../outside.json")},
            "file_missing": {"design": lambda _d, e: e["optimization"]["pareto_file"].update(ref="files/absent.json")},
            "td6_registration_missing": {"design": lambda _d, e: e["objective"].pop("registration")},
            "td13_exposure_record_missing": {"design": lambda _d, e: e.pop("exposure_record")},
            "td3_table_invalid": {"table": lambda t: t["entries"][0].update(or_rate_hz=1.0)},
            "td3_table_other_source": {"table": lambda t: t.update(source_class="zero-bias")},
        }
        for code, edits in cases.items():
            with self.subTest(code=code):
                self.assertIn(CODE + code, self.run_edited(**edits))
        self.assertIn(CODE + "td6_order_not_established", self.run_edited(run=lambda r: r["provenance"].update(created="2026-11-10T01:00:00+01:00")))

    def test_a_decision_that_understates_what_was_seen(self):
        from contracts.lineage import entries_digest
        found = self.run_edited(decision=lambda r: r["seen"].update(through_seq=1, entries_sha256=entries_digest(fixtures.exposure_record(), 1)))
        self.assertTrue(any(c.startswith("lineage.") for c in found), found)

    def test_another_exposure_record_and_decision_folder(self):
        root = fixtures.OUT / "valid"
        got = check_project(root, root / "artifacts", root / "files", root / "files" / "bias_check.json")
        found = {(f["severity"], f["code"]) for f in got["designs"][0]["findings"]}
        self.assertLessEqual({("error", CODE + "td13_exposure_record_other"), ("error", CODE + "td6_decision_outside_folder")}, found)

    def test_an_artifact_that_is_a_link_out_of_the_project(self):
        with tempfile.TemporaryDirectory() as folder:
            root, outside = Path(folder) / "project", Path(folder) / "outside.json"
            fixtures.build_project(root)
            outside.write_text("{}", encoding="utf-8")
            (root / "artifacts" / "linked.json").symlink_to(outside)
            self.assertEqual([(f["severity"], f["code"]) for f in check_project(root, root / "artifacts")["findings"]],
                             [("error", CODE + "file_outside_root")])

    def test_command_line(self):
        def run(*args):
            out = subprocess.run([sys.executable, *child_flags(), str(ROOT / "contracts" / "trigger_design.py"), *map(str, args)],
                                 capture_output=True, text=True, check=False, timeout=120)
            return out.returncode, json.loads(out.stdout)
        for case, code in (("valid", 0), ("td6_run_date_only", 3), ("validated_label_unsupported", 1)):
            root = fixtures.OUT / case
            got, report = run("check", "--artifacts", root / "artifacts", "--decisions", root / "decisions", "--exposure", root / "records" / "exposure.json")
            self.assertEqual((got, report["root"]), (code, str(root)))
        self.assertEqual(run("rate-table", fixtures.OUT / "valid" / "files" / "rate_table.json")[0], 0)
        self.assertEqual(run("rate-table", fixtures.OUT / "valid" / "files" / "pareto.json")[0], 1)
        self.assertEqual(run("check", "--artifacts", fixtures.OUT / "absent")[0], 2)
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(run("check", "--artifacts", folder)[0], 1)  # no design there
            no_document = Path(folder) / "text.json"
            no_document.write_text("not a document", encoding="utf-8")
            got, report = run("rate-table", no_document)
            self.assertEqual((got, [(f["severity"], f["code"]) for f in report["findings"]]), (1, [("error", "trigger_rate_table.unreadable")]))


class StatusAndBinding(unittest.TestCase):
    def test_illustrative_fails_the_publication_gate(self):
        from make_fixtures import VALID
        result = VALID["statres_illustrative.json"]
        gate = publication_gate(result)
        self.assertEqual((gate["status"], [r["code"] for r in gate["reasons"]]), ("failed", ["gate.illustrative"]))
        self.assertEqual(publication_gate(dict(result, status=["provisional"], inputs=[]))["reasons"], [])  # provisional has no gate

    def downstream(self, source: dict, status: list) -> set:
        with tempfile.TemporaryDirectory() as folder:
            digest = fixtures.write(Path(folder) / "design.json", source)
            from make_fixtures import statres_v26
            doc = dict(statres_v26(), status=status, inputs=[{"ref": "design.json", "artifact_type": "trigger-design", "sha256": digest,
                                                              "status": source["status"]}])
            fixtures.write(Path(folder) / "result.json", doc)
            return {f["code"] for f in validate_dependencies(Path(folder) / "result.json", Path(folder))["findings"]}

    def test_illustrative_is_inherited_and_provisional_is_a_warning(self):
        illustrative = fixtures.VALID["trigger_design_illustrative"]
        self.assertTrue(any(c.startswith("dependency.status") for c in self.downstream(illustrative, ["synthetic", "unvalidated"])))
        self.assertFalse(any(c.startswith("dependency.status") for c in self.downstream(illustrative, ["illustrative", "synthetic", "unvalidated"])))
        self.assertIn("dependency.provisional_source",
                      self.downstream(fixtures.VALID["trigger_design_provisional"], ["synthetic", "unvalidated"]))

    def test_the_binding_rule_holds_whatever_version_the_specification_names(self):
        from make_fixtures import measurement_bound
        missing = {"measurement.trigger_design_input_missing", "measurement.trigger_plan_ref_missing"}
        for version in ("2.6.0", "3.39.0", "3.40.0", "3.41.0"):
            for wrong in (False, True):
                def edit(doc, ext):
                    doc["contract_version"] = doc["versions"]["contracts"] = version
                    if wrong:
                        doc["inputs"] = []
                        del ext["corrections"][0]["trigger_plan_ref"]
                with self.subTest(version=version, wrong=wrong):
                    self.assertEqual({f.code for f in validate_artifact(measurement_bound(edit)).errors}, missing if wrong else set())

    def test_a_specification_of_any_version_needs_the_capability(self):
        from make_fixtures import measurement_bound
        for version in ("2.0.0", "2.5.0", "2.6.0", "3.39.0"):
            for keys in (("trigger_design_ref",), ("trigger_plan_ref",), ("trigger_design_ref", "trigger_plan_ref")):
                def edit(doc, ext):
                    doc.update(required_capabilities=[], contract_version=version)
                    doc["versions"]["contracts"] = version
                    for block, key in ((ext, "trigger_design_ref"), (ext["corrections"][0], "trigger_plan_ref")):
                        if key not in keys:
                            del block[key]
                with self.subTest(version=version, keys=keys):
                    self.assertIn("measurement.trigger_design_capability_missing", codes(validate_artifact(measurement_bound(edit))))


if __name__ == "__main__":
    unittest.main()

"""hep-statistics R6b, contracts side of the applicability declarations and the assumption ledger (contracts 3.32.0).

R6a-design section 11: T1 (tool contract 1.2.0 schema), T2 (one negative per consistency code of design 3.4), T6
(ledger overlay and semantic rules), T8 (vocabularies), T9 (publication gate reasons and ledger_summary), T10 (the
sticky labels optimization-biased and component-unclosed), T14 (capability statuses robust and benchmarked).
"""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from contracts import CONTRACTS_VERSION  # noqa: E402
from contracts.registry import DEMONSTRATED  # noqa: E402
from contracts.tool_contract import check  # noqa: E402
from contracts.validate import LEDGER_FROM, publication_gate, validate_artifact  # noqa: E402
from core.status import ARTIFACT_LABELS, RUN_STATUSES  # noqa: E402
from tests.contracts.test_gate_adversarial import _base  # noqa: E402

CONTRACT = ROOT / "contracts" / "tool_contracts" / "poisson_diagnostics.json"
VOCAB = json.loads((ROOT / "contracts" / "vocab" / "core.json").read_text())


def vocab(name):
    return VOCAB["vocabularies"][name] if "vocabularies" in VOCAB else VOCAB[name]


def codes(res):
    return {f["code"] for f in res["findings"]}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class T1Schema(unittest.TestCase):
    def test_every_shipped_contract_still_checks(self):
        for path in sorted((ROOT / "contracts" / "tool_contracts").glob("*.json")):
            with self.subTest(path.name):
                res = check(json.loads(path.read_text()), help_check=False)
                self.assertEqual(res["status"], "pass", res["findings"])

    def test_applicability_needs_1_2_0(self):
        doc = json.loads(CONTRACT.read_text())
        doc["contract_version"] = "1.1.0"
        self.assertIn("tool.needs_1_2_0", codes(check(doc, help_check=False)))


class T2ConsistencyCodes(unittest.TestCase):
    """Each mutation of the poisson_diagnostics contract gives its code (the table check is also stale: ignored)."""

    def mutated(self, fn):
        doc = json.loads(CONTRACT.read_text())
        ops = {o["operation_id"]: o for o in doc["operations"]}
        fn(doc, ops["cls-limit"]["applicability"], ops)
        return codes(check(doc, help_check=False)) - {"tool.applicability_table_stale"}

    def test_each_code(self):
        def empty(d, a, o):
            a["conditions"] = []
            a["shared"]["flip-flopping"] = {"applies": False, "reason": "x"}

        def cond(**kw):
            def f(d, a, o):
                c = {"id": "probe", "check": {"computed": "x", "op": "true"}, "on_fail": "warn", "reason": "x"}
                c.update(kw)
                a["conditions"].append(c)
            return f

        def unbacked(d, a, o):
            o["cls-limit"]["failure_states"] = [f for f in o["cls-limit"]["failure_states"] if f["exit_code"] != 1]
            cond(on_fail="fail")(d, a, o)

        def cycle(d, a, o):
            cond(on_fail="route", route_to="fc-interval")(d, a, o)
            o["fc-interval"]["applicability"]["conditions"].append(
                {"id": "back", "check": {"computed": "y", "op": "true"}, "on_fail": "route", "route_to": "cls-limit",
                 "reason": "x"})

        cases = {
            "tool.applicability_empty": empty,
            "tool.shared_unaddressed": lambda d, a, o: a["shared"].update(davies={"applies": False}),
            "tool.on_fail_unbacked": unbacked,
            "tool.route_target_missing": cond(on_fail="route"),
            "tool.route_not_executable": cond(on_fail="route", route_to="no-such-operation"),
            "tool.route_cycle": cycle,
            "tool.calibration_input_missing": cond(on_fail="calibrate"),
            "tool.calibration_input_unknown": cond(on_fail="calibrate", calibration_input="toys"),
            "tool.threshold_missing": cond(check={"computed": "x", "op": ">="}),
            "tool.applicability_kind": cond(check={"static": {"input": "no_such_input", "min": 0}}),
            "tool.condition_duplicate": cond(id="davies"),
        }
        for code, fn in cases.items():
            with self.subTest(code):
                self.assertEqual(self.mutated(fn), {code})

    def test_a_stale_table_is_found(self):
        doc = json.loads(CONTRACT.read_text())
        doc["operations"][0]["applicability"]["conditions"][0]["reason"] += " (edited)"
        self.assertEqual(codes(check(doc, help_check=False)), {"tool.applicability_table_stale"})


GOOD_ITEMS = [
    {"name": "a", "source": "applicability:m", "result": "pass", "action": "none", "evidence": {"value": 3}},
    {"name": "b", "source": "applicability:m", "result": "fail", "action": "warned", "note": "x"},
    {"name": "c", "source": "applicability:m", "result": "fail", "action": "calibrated",
     "calibration": {"method": "toys", "n_toys": 100, "verdict": "consistent"}},
    {"name": "d", "source": "applicability:m", "result": "fail", "action": "method-switched",
     "method_switched_to": "toys"},
    {"name": "e", "source": "applicability:m", "result": "not-checked", "action": "declared", "justification": "x"},
    {"name": "f", "source": "model-spec", "result": "not-checked", "action": "none", "optional": True},
    {"name": "g", "source": "applicability:m", "result": "pass", "action": "none",
     "override": {"kind": "threshold", "default": 10, "value": 5, "justification": "studied"}},
]


def with_ledger(items, version=CONTRACTS_VERSION):
    d = _base()
    d["contract_version"] = d["versions"]["contracts"] = version
    d["extension"]["assumption_ledger"] = copy.deepcopy(items)
    return d


class T6Ledger(unittest.TestCase):
    def errors(self, doc, strict=False):
        return {f.code for f in validate_artifact(doc, strict=strict).findings if f.severity == "error"}

    def test_good_items_validate(self):
        self.assertEqual(LEDGER_FROM, "3.32.0")
        self.assertEqual(self.errors(with_ledger(GOOD_ITEMS)), set())

    def test_one_negative_per_rule(self):
        cases = {
            "stats.ledger_duplicate": [GOOD_ITEMS[0], GOOD_ITEMS[0]],
            "stats.ledger_declared": [dict(GOOD_ITEMS[4], justification="")],
            "stats.ledger_switch": [{k: v for k, v in GOOD_ITEMS[3].items() if k != "method_switched_to"}],
            "stats.ledger_calibrated": [dict(GOOD_ITEMS[2], result="pass")],
            "stats.ledger_warned": [dict(GOOD_ITEMS[1], result="pass")],
            "stats.ledger_override": [dict(GOOD_ITEMS[6], override={"kind": "assumption"})],
            "stats.ledger_optional": [dict(GOOD_ITEMS[5], source="applicability:m")],
        }
        for code, items in cases.items():
            with self.subTest(code):
                self.assertIn(code, self.errors(with_ledger(items)))

    def test_overlay_applies_from_the_new_version_and_with_strict(self):
        bad = [dict(GOOD_ITEMS[0], unknown_key=1)]
        self.assertTrue(self.errors(with_ledger(bad)))
        old = with_ledger(bad, "3.30.0")
        self.assertFalse(self.errors(old) & {"schema.additional", "stats.ledger_duplicate"}, self.errors(old))
        self.assertTrue(self.errors(old, strict=True))


class T8Vocabularies(unittest.TestCase):
    def test_ledger_actions_equal_the_overlay(self):
        overlay = json.loads((ROOT / "contracts/schemas/ext_statistical_result_v3_32.json").read_text())
        text = json.dumps(overlay)
        actions = set(vocab("ledger_actions"))
        self.assertEqual(actions, {"none", "warned", "method-switched", "calibrated", "declared"})
        for a in actions:
            self.assertIn(f'"{a}"', text)

    def test_labels_and_capability_statuses(self):
        self.assertEqual(list(vocab("artifact_statuses")), list(ARTIFACT_LABELS))
        added = {"optimization-biased", "component-unclosed", "robust", "benchmarked"} | set(vocab("ledger_actions"))
        self.assertFalse(added & {"warning", "unverified", "routed"})
        self.assertFalse((added - {"none"}) & set(RUN_STATUSES))
        caps = vocab("capability_statuses")
        for s in ("robust", "benchmarked"):
            self.assertTrue(caps[s])
            self.assertIn(s, DEMONSTRATED)
        self.assertTrue(all(caps.values()), "every capability status has a description")


class T9Gate(unittest.TestCase):
    def gate(self, items, base_dir=None, labels=None):
        d = with_ledger(items)
        if labels:
            d["status"] = d["status"] + labels
        return publication_gate(d, base_dir=base_dir)

    def gcodes(self, g):
        return {r["code"] for r in g["reasons"]}

    def test_passing_ledger_and_summary(self):
        g = self.gate([GOOD_ITEMS[0], GOOD_ITEMS[1], GOOD_ITEMS[2], GOOD_ITEMS[3], GOOD_ITEMS[5],
                       dict(GOOD_ITEMS[0], name="s", summary=True)])
        self.assertEqual(g["status"], "passed", g["reasons"])
        self.assertEqual({i["name"] for i in g["ledger_summary"]}, {"b", "c", "d", "f", "s"})
        bare = _base()
        bare["extension"].pop("assumption_ledger")
        g = publication_gate(bare)
        self.assertEqual(g["status"], "unresolved")
        self.assertEqual(self.gcodes(g), {"gate.ledger_missing"})

    def test_holding_reasons(self):
        cases = {
            "gate.ledger_fail_open": [dict(GOOD_ITEMS[1], action="none")],
            "gate.ledger_not_checked": [dict(GOOD_ITEMS[0], result="not-checked")],
            "gate.ledger_inconclusive": [dict(GOOD_ITEMS[1], result="inconclusive")],
            "gate.ledger_override_unjustified": [dict(GOOD_ITEMS[6], override={"kind": "threshold", "default": 10,
                                                                                "value": 5})],
            "gate.ledger_override_unreviewed": [dict(GOOD_ITEMS[1], override={"kind": "assumption", "holds": True,
                                                                               "justification": "x"})],
            "gate.ledger_declared_unreviewed": [GOOD_ITEMS[4]],
            "gate.ledger_evidence_unchecked": [dict(GOOD_ITEMS[0], evidence_ref={"ref": "missing.json",
                                                                                  "sha256": "0" * 64})],
            "gate.ledger_decision_unbound": [{"name": "flip-flopping", "source": "shared:flip-flopping",
                                              "result": "pass", "action": "none",
                                              "evidence_ref": {"ref": "missing.json", "sha256": "0" * 64}}],
        }
        for code, items in cases.items():
            with self.subTest(code):
                g = self.gate(items)
                self.assertEqual(g["status"], "unresolved", g["reasons"])
                self.assertIn(code, self.gcodes(g))

    def test_hash_mismatches_fail_and_good_files_pass(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "dec.json"
            p.write_text(json.dumps({"record_version": "1.1.0", "decision_id": "side", "analysis": "probe",
                                     "decision": "one-sided upper limit, fixed before unblinding", "category": "other",
                                     "actor": {"kind": "human", "id": "fixture"}, "time": "2026-12-07T12:00:00Z",
                                     "seen": {"state": "not-applicable"}, "artifacts": []}))
            flip = {"name": "flip-flopping", "source": "shared:flip-flopping", "result": "pass", "action": "none",
                    "evidence_ref": {"ref": "dec.json", "sha256": sha(p)}}
            g = self.gate([flip], base_dir=d)
            self.assertEqual(g["status"], "passed", g["reasons"])
            g = self.gate([dict(flip, evidence_ref={"ref": "dec.json", "sha256": "1" * 64})], base_dir=d)
            self.assertEqual(g["status"], "failed")
            self.assertIn("gate.ledger_decision_unbound", self.gcodes(g))
            g = self.gate([dict(GOOD_ITEMS[0], evidence_ref={"ref": "dec.json", "sha256": "1" * 64})], base_dir=d)
            self.assertIn("gate.ledger_evidence_hash_mismatch", self.gcodes(g))

    def test_a_reviewed_declaration_passes(self):
        key = "ledger:applicability:m#e"
        plan = {"context_id": "ctx", "revision": 2, "target_tier": "R1",
                "obligations": [{"id": "ob1", "assumptions": [key]}]}
        record = {"type": "verification", "context_id": "ctx", "plan_revision": 2,
                  "answers": [{"id": "a1", "obligation_id": "ob1", "verdict": "supported"}]}
        with tempfile.TemporaryDirectory() as d:
            for name, doc in (("plan.json", plan), ("record.json", record)):
                (Path(d) / name).write_text(json.dumps(doc))
            review = {"plan": {"ref": "plan.json", "sha256": sha(Path(d) / "plan.json")},
                      "record": {"ref": "record.json", "sha256": sha(Path(d) / "record.json")}, "answer_id": "a1"}
            g = self.gate([dict(GOOD_ITEMS[4], review=review)], base_dir=d)
            self.assertEqual(g["status"], "passed", g["reasons"])
            for mutate in (lambda r: r.update(type="response"), lambda r: r["answers"][0].update(verdict="refuted")):
                bad = copy.deepcopy(record)
                mutate(bad)
                (Path(d) / "record.json").write_text(json.dumps(bad))
                review["record"]["sha256"] = sha(Path(d) / "record.json")
                g = self.gate([dict(GOOD_ITEMS[4], review=review)], base_dir=d)
                self.assertIn("gate.ledger_declared_unreviewed", self.gcodes(g))
            review["record"]["sha256"] = "2" * 64
            g = self.gate([dict(GOOD_ITEMS[4], review=review)], base_dir=d)
            self.assertEqual(g["status"], "failed")
            self.assertIn("gate.ledger_review_hash_mismatch", self.gcodes(g))


class T10Labels(unittest.TestCase):
    def test_each_label_holds_the_gate_and_is_sticky(self):
        for label, code, evidence in (("optimization-biased", "gate.optimization_biased", "optimization-bias"),
                                      ("component-unclosed", "gate.component_unclosed", "component-closure")):
            with self.subTest(label):
                d = with_ledger([])
                d["status"] = ["observed", label]
                g = publication_gate(d)
                self.assertIn(code, {r["code"] for r in g["reasons"]})
                consumer = with_ledger([])
                consumer["inputs"][0]["status"] = ["observed", label]
                errs = {f.code for f in validate_artifact(consumer).findings if f.severity == "error"}
                self.assertIn("status.not_propagated", errs)
                self_declared = with_ledger([{"name": evidence, "source": "user-declaration", "result": "pass",
                                              "action": "none"}])
                self_declared["inputs"][0]["status"] = ["observed", label]
                errs = {f.code for f in validate_artifact(self_declared).findings if f.severity == "error"}
                self.assertIn("status.not_propagated", errs)
                evidenced = with_ledger([{"name": evidence, "source": "user-declaration", "result": "pass",
                                          "action": "none", "evidence_ref": {"ref": "closure.json",
                                                                             "sha256": "3" * 64}}])
                evidenced["inputs"][0]["status"] = ["observed", label]
                errs = {f.code for f in validate_artifact(evidenced).findings if f.severity == "error"}
                self.assertNotIn("status.not_propagated", errs)
                g = publication_gate(evidenced)  # the evidence file is not here: the gate does not pass it
                self.assertNotEqual(g["status"], "passed")


class T14CapabilityMatrix(unittest.TestCase):
    def test_the_first_ten_declarations_are_listed(self):
        text = (ROOT / "docs" / "capability-matrix.md").read_text()
        self.assertIn("**robust**", text)
        self.assertIn("**benchmarked**", text)
        section = text.split("## Applicability declarations", 1)[1]
        table = json.loads((ROOT / "core" / "stats" / "applicability_table.json").read_text())["entries"]
        rows = [line for line in section.splitlines() if line.startswith("| `")]
        listed = set()
        for line in rows:
            entry, op = line.split("`")[1].rsplit(" ", 1)
            self.assertIn("| declared |", line)
            self.assertIn(op, table.get(entry, {}), line)
            listed.add((entry, op))
        from tests.core.test_applicability_tools import FIRST_TEN
        self.assertLessEqual(set(FIRST_TEN), listed)
        self.assertEqual(listed, {(e, o) for e, ops in table.items() for o in ops})

if __name__ == "__main__":
    unittest.main()

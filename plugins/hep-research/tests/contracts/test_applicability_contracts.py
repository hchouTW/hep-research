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

    def test_semantic_rules_apply_only_from_3_32(self):
        """_ledger_rules is version gated: a 3.31 artifact with a malformed ledger gets no stats.ledger_* error."""
        bad = [GOOD_ITEMS[0], GOOD_ITEMS[0], dict(GOOD_ITEMS[4], justification=""),
               {k: v for k, v in GOOD_ITEMS[3].items() if k != "method_switched_to"}, dict(GOOD_ITEMS[2], result="pass")]
        current = {c for c in self.errors(with_ledger(bad)) if c.startswith("stats.ledger_")}
        self.assertEqual(current, {"stats.ledger_duplicate", "stats.ledger_declared", "stats.ledger_switch",
                               "stats.ledger_calibrated"})
        for version in ("3.31.0", "3.30.0"):
            old = {c for c in self.errors(with_ledger(bad, version)) if c.startswith("stats.ledger_")}
            self.assertEqual(old, set(), version)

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
        message = g["reasons"][0]["message"]
        self.assertIn("references/applicability.md", message)
        self.assertIn("[]", message)
        self.assertIn("only for a tool that declares no applicability conditions", message)

    def test_an_old_passing_artifact_is_held_only_for_the_missing_ledger(self):
        """End to end: a contracts 3.31 statistical-result that passed the gate before 3.32 (no ledger) now validates
        as before and is unresolved with gate.ledger_missing as its only reason."""
        old = _base()
        old["extension"].pop("assumption_ledger")
        old["contract_version"] = old["versions"]["contracts"] = "3.31.0"
        self.assertTrue(validate_artifact(old).ok, validate_artifact(old).as_dict())
        g = publication_gate(old)
        self.assertEqual((g["status"], self.gcodes(g)), ("unresolved", {"gate.ledger_missing"}), g["reasons"])
        self.assertEqual(g["ledger_summary"], [])
        g = publication_gate(dict(old, extension=dict(old["extension"], assumption_ledger=[])))
        self.assertEqual(g["status"], "passed", g["reasons"])  # the same artifact with a ledger passes as before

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
            for mutate in (lambda r: r.update(type="response"), lambda r: r["answers"][0].update(verdict="refuted"),
                           lambda r: r.update(context_id="other"), lambda r: r.update(plan_revision=1)):
                bad = copy.deepcopy(record)
                mutate(bad)
                (Path(d) / "record.json").write_text(json.dumps(bad))
                review["record"]["sha256"] = sha(Path(d) / "record.json")
                g = self.gate([dict(GOOD_ITEMS[4], review=review)], base_dir=d)
                self.assertIn("gate.ledger_declared_unreviewed", self.gcodes(g))
            (Path(d) / "record.json").write_text(json.dumps(record))
            review["record"]["sha256"] = sha(Path(d) / "record.json")
            for mutate in (lambda q: q.update(target_tier="R0"), lambda q: q.update(context_id="other"),
                           lambda q: q["obligations"][0].update(assumptions=["ledger:applicability:m#other"])):
                bad = copy.deepcopy(plan)
                mutate(bad)
                (Path(d) / "plan.json").write_text(json.dumps(bad))
                review["plan"]["sha256"] = sha(Path(d) / "plan.json")
                g = self.gate([dict(GOOD_ITEMS[4], review=review)], base_dir=d)
                self.assertIn("gate.ledger_declared_unreviewed", self.gcodes(g))
            (Path(d) / "plan.json").write_text(json.dumps(plan))
            review["plan"]["sha256"] = sha(Path(d) / "plan.json")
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
                for ref in ({"ref": "closure.json"}, {"ref": "", "sha256": "3" * 64}):  # no hash, or no file named
                    unhashed = with_ledger([{"name": evidence, "source": "user-declaration", "result": "pass",
                                             "action": "none", "evidence_ref": ref}])
                    unhashed["inputs"][0]["status"] = ["observed", label]
                    errs = {f.code for f in validate_artifact(unhashed).findings if f.severity == "error"}
                    self.assertIn("status.not_propagated", errs, ref)
                evidenced = with_ledger([{"name": evidence, "source": "user-declaration", "result": "pass",
                                          "action": "none", "evidence_ref": {"ref": "closure.json",
                                                                             "sha256": "3" * 64}}])
                evidenced["inputs"][0]["status"] = ["observed", label]
                errs = {f.code for f in validate_artifact(evidenced).findings if f.severity == "error"}
                self.assertNotIn("status.not_propagated", errs)
                g = publication_gate(evidenced)  # the evidence file is not here: the gate does not pass it
                self.assertNotEqual(g["status"], "passed")


# R4.md "First 10 to migrate" (docs/dev/hep-statistics-plan/R4.md), verbatim: an entry without an operation is a script
# with a single operation
R4_FIRST_TEN = [
    "core/stats/poisson_diagnostics.py cls-limit",
    "core/stats/poisson_diagnostics.py fc-interval",
    "core/stats/likelihood_limits.py profile-cls",
    "core/stats/likelihood_limits.py profile-significance",
    "core/stats/likelihood_limits.py shape-limit",
    "core/stats/statistical_toys.py unfold-scan",
    "core/stats/statistical_toys.py ratio-cov",
    "skills/hep-statistics/scripts/covariance_fit.py fit",
    "skills/hep-statistics/scripts/combine_measurements.py",
    "skills/hep-statistics/scripts/sensitivity_and_gof.py gof",
]


def _resolve(name, table):
    """(entry, operation id) of a name 'entry [operation]'; a bare entry needs exactly one declared operation."""
    entry, _, op = name.partition(" ")
    if not op:
        ops = list(table.get(entry, {}))
        assert len(ops) == 1, f"{entry}: a bare entry needs exactly one declared operation, has {ops}"
        op = ops[0]
    return entry, op


class T14CapabilityMatrix(unittest.TestCase):
    def table(self):
        return json.loads((ROOT / "core" / "stats" / "applicability_table.json").read_text())["entries"]

    def test_the_constant_equals_the_r4_record(self):
        text = (ROOT / "docs" / "dev" / "hep-statistics-plan" / "R4.md").read_text()
        section = text.split("### First 10 to migrate", 1)[1].split("\n## ", 1)[0]
        listed = [line.split("`")[1] for line in section.splitlines() if line[:1].isdigit() and "`" in line]
        self.assertEqual(listed, R4_FIRST_TEN)

    def test_the_first_ten_declarations_are_listed(self):
        text = (ROOT / "docs" / "capability-matrix.md").read_text()
        self.assertIn("**robust**", text)
        self.assertIn("**benchmarked**", text)
        section = text.split("## Applicability declarations", 1)[1]
        table = self.table()
        rows = [line for line in section.splitlines() if line.startswith("| `")]
        names = [line.split("`")[1] for line in rows]
        for line in rows:
            self.assertIn("| declared |", line)
        # two-way: the matrix rows include R4's names (later packages add theirs, TST-2 on), and they resolve to
        # exactly the declared operations
        self.assertLessEqual(set(R4_FIRST_TEN), set(names))
        self.assertEqual(len(names), len(set(names)))
        resolved = {_resolve(n, table) for n in names}
        self.assertEqual(resolved, {(e, o) for e, ops in table.items() for o in ops})
        from tests.core.test_applicability_tools import FIRST_TEN
        self.assertLessEqual(set(FIRST_TEN), resolved)
        self.assertEqual({_resolve(n, table) for n in R4_FIRST_TEN}, set(FIRST_TEN))

    def test_model_spec_and_toy_harness_rows_name_their_contracts(self):
        """FIX-R1B-R2-APPLICABILITY (gate-2 matrix condition C1, user decision 2026-12-10): the R1b (model-spec/1) and
        R2 (toy harness) rows claim tested, so each names a tool contract whose every operation has an applicability
        block (R6a-design.md section 7), and neither says it has no applicability operation of its own."""
        text = (ROOT / "docs" / "capability-matrix.md").read_text()
        rows = {"Shared model specification (model-spec/1)": "model_spec.json",
                "Toy harness on the model specification": "toy_ensemble.json"}
        table = self.table()
        for prefix, contract in rows.items():
            line = next(x for x in text.splitlines() if x.startswith(f"| {prefix}"))
            cells = [c.strip() for c in line.strip("|").split("|")]
            self.assertIn("hep-statistics", cells[1])
            self.assertTrue(cells[2].startswith("tested"), prefix)
            self.assertIn(f"`{contract}`", cells[2])
            self.assertIn(f"contracts/tool_contracts/{contract}", line)
            self.assertNotIn("of its own", line)
            doc = json.loads((ROOT / "contracts" / "tool_contracts" / contract).read_text())
            self.assertEqual(doc["contract_version"], "1.2.0")
            for op in doc["operations"]:
                block = op.get("applicability")
                self.assertTrue(block and block["conditions"], (contract, op["operation_id"]))
                self.assertEqual(table[doc["entry"]][op["operation_id"]], block)


if __name__ == "__main__":
    unittest.main()

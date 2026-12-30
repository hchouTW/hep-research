"""Claims are scoped by the host capabilities they need, not by a host id (references/evaluation-and-claims.md)."""
from __future__ import annotations

import copy
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-review" / "scripts"))

from hep_review_support import coordinator as K  # noqa: E402
from hep_review_support import evaluation as E  # noqa: E402

CLAIMS = ROOT / "skills" / "hep-review" / "assets" / "claims.json"
SUPPORT = ROOT / "skills" / "hep-review" / "scripts" / "hep_review_support"
LINUX, MACOS = (K.load_host_profile(profile_id=f"claude-code-cli-{x}") for x in ("linux", "macos"))
READ = re.compile(r"""(?:caps|\["capabilities"\]|"capabilities", \{\}\))\.get\(\s*"([a-z_]+)\"""")


def parts(**kw):
    return E.fingerprint_parts(model_alias="m", model_pinned=False, date="d", **kw)


def evidence(report="r1", hosts=(LINUX,), **kw):
    return {"engineering_gate": True, "graders_calibrated": True, "kind": "held-out-evaluation", "report": report,
            "results": {"found": report}, "binding": {"suite": report}, "limitations": [f"limit {report}"],
            "measured_at": f"commit-{report}", "measured_on": [E.measured_on(h) for h in hosts]} | kw


def claim(**kw):
    c = E.make_claim("t/x", {"domain": "statistics", "tier": "R2", "requires": E.requirements("R2")}, {}, results={},
                     limitations=[], parts=parts(), measured_at="x")
    return E.transition(c, "evaluated-scope", evidence=evidence(**kw), at="2026-12-25")


def problems(*claims):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "claims.json"
        path.write_text(json.dumps({"claims": list(claims)}))
        return E.check_registry(path, current=True)


def with_cap(host, name, **change):
    out = copy.deepcopy(host)
    out["capabilities"][name].update(change)
    return out


class Requirements(unittest.TestCase):
    def test_every_capability_the_code_reads_is_declared(self):
        read = set()
        for path in SUPPORT.glob("*.py"):
            if path.name not in ("evaluation.py", "materials.py"):  # materials: operating-system calls, no profile
                read |= set(READ.findall(path.read_text("utf-8")))
        self.assertLessEqual({"fresh_context_subagents", "filesystem_isolation", "reviewer_can_write_transcript",
                              "store_persistence"}, read)
        declared = {k for tier in E.REQUIRED_CAPABILITIES.values() for k in tier}
        self.assertEqual(read - declared - set(E.DISCLOSURE_ONLY), set())
        self.assertEqual(declared & set(E.DISCLOSURE_ONLY), set())
        self.assertLessEqual(declared, set(LINUX["capabilities"]))

    def test_the_fingerprint_has_the_requirements_and_no_host(self):
        self.assertNotIn("host_capabilities_digest", parts())
        self.assertNotEqual(E.fingerprint(parts(tier="R2")), E.fingerprint(parts(tier="R3")))

    def test_a_new_claim_needs_requirements_and_no_host(self):
        for scope in ({"tier": "R2"}, {"tier": "R2", "requires": {}},
                      {"tier": "R2", "requires": E.requirements("R2"), "host": "x"}):
            with self.subTest(scope), self.assertRaises(E.ClaimError):
                E.make_claim("t/y", scope, {}, results={}, limitations=[], parts=parts(), measured_at="x")


class Applicability(unittest.TestCase):
    def status(self, c, host):
        return E.applicability(c, host)["status"]

    def test_measured_applies_and_does_not_apply(self):
        c = claim()
        self.assertEqual(self.status(c, LINUX), "measured")
        self.assertEqual(self.status(c, MACOS), "applies by capability")
        for change in ({"value": None, "basis": "unknown"}, {"value": False}, {"basis": "declared"}):
            a = E.applicability(c, with_cap(LINUX, "fresh_context_subagents", **change))
            self.assertEqual(a["status"], "does not apply")
            self.assertIn("fresh_context_subagents", a["reasons"][0])

    def test_an_unneeded_capability_does_not_matter_but_a_changed_profile_is_not_measured(self):
        other = with_cap(LINUX, "parallel_dispatch", value=False)
        self.assertEqual(self.status(claim(), other), "applies by capability")
        self.assertEqual(problems(claim()), [])

    def test_evidence_before_a_fingerprint_change_is_not_measured(self):
        c = E.transition(claim(), "needs-reassessment", reason="fingerprint-changed", at="a")
        self.assertEqual(self.status(c, LINUX), "applies by capability")
        back = E.transition(c, "evaluated-scope", evidence=evidence("r2", (MACOS,)), parts=parts(), at="b")
        self.assertEqual((self.status(back, MACOS), self.status(back, LINUX)), ("measured", "applies by capability"))

    def test_shipped_claims_on_both_profiles(self):
        for c in json.loads(CLAIMS.read_text("utf-8"))["claims"]:
            live = c["state"] == "evaluated-scope"
            self.assertEqual(live, c["id"] == "hep-review/statistics-multi-step")
            measured = live or c["id"] == "hep-review/manuscript-review"  # not stale by its fingerprint: a new failure type
            self.assertEqual(self.status(c, LINUX), "measured" if measured else "applies by capability", c["id"])
            self.assertEqual(self.status(c, MACOS), "applies by capability", c["id"])


class EvidenceSteps(unittest.TestCase):
    def test_a_reassessed_claim_shows_its_new_results(self):
        c = E.transition(claim(), "needs-reassessment", reason="new-failure-type", at="a")
        c = E.transition(c, "evaluated-scope", evidence=evidence("r2", scope_limits=["one page only"]), at="b")
        self.assertEqual((c["results"], c["binding"], c["limitations"], c["measured_at"]),
                         ({"found": "r2"}, {"suite": "r2"}, ["limit r2"], "commit-r2"))
        self.assertEqual((c["scope"]["limits"], c["scope"]["domain"]), (["one page only"], "statistics"))
        self.assertEqual(problems(c), [])
        for key, value in (("results", {"found": "better"}), ("measured_at", "z"), ("limitations", [])):
            self.assertTrue(problems(c | {key: value}), key)
        wider = copy.deepcopy(c)
        del wider["scope"]["limits"]
        self.assertTrue(problems(wider))

    def test_evidence_without_its_own_results_or_with_a_new_scope_is_refused(self):
        for key in ("results", "binding", "limitations", "measured_at", "measured_on"):
            bad = evidence()
            del bad[key]
            with self.subTest(key), self.assertRaises(E.ClaimError):
                self.lift(bad)
        for extra in ({"scope": {"domain": "everything"}}, {"measured_on": []}, {"scope_limits": "x"}):
            with self.subTest(extra), self.assertRaises(E.ClaimError):
                self.lift(evidence(**extra))

    def lift(self, ev):
        c = E.make_claim("t/z", {"tier": "R2", "requires": E.requirements("R2")}, {}, results={}, limitations=[],
                         parts=parts(), measured_at="x")
        return E.transition(c, "evaluated-scope", evidence=ev, at="a")


class Registry(unittest.TestCase):
    def test_a_live_claim_needs_a_measured_host_that_still_meets_the_requirements(self):
        gone = claim(hosts=(LINUX | {"id": "claude-code-cli-nowhere"},))
        self.assertIn("no measured host", " ".join(problems(gone)))

    def test_changed_requirements_make_a_live_claim_stale(self):
        c = claim()
        old = E.REQUIRED_CAPABILITIES["R2"]
        try:
            E.REQUIRED_CAPABILITIES["R2"] = old | {"parallel_dispatch": {"values": [True], "basis": "observed"}}
            self.assertIn("fingerprint changed", " ".join(problems(c)))
            self.assertIn("requirements are not those", " ".join(problems(c)))
            c = E.transition(c, "needs-reassessment", reason="fingerprint-changed", at="a")
            c = E.transition(c, "evaluated-scope", evidence=evidence("r3"), parts=parts(), at="b")
            self.assertEqual((c["scope"]["requires"], problems(c)), (E.requirements("R2"), []))  # what its new evidence was measured under
            forged = copy.deepcopy(c)
            forged["history"][-1]["requires"] = forged["scope"]["requires"] = old
            self.assertTrue(problems(forged))
        finally:
            E.REQUIRED_CAPABILITIES["R2"] = old
        self.assertNotIn("history refused", " ".join(problems(c)))  # it still replays after the next change

    def test_migration_replays_and_keeps_the_history(self):
        for c in json.loads(CLAIMS.read_text("utf-8"))["claims"]:
            at = next((i for i, s in enumerate(c["history"]) if s.get("event") == "scope-migrated"), None)
            if at is None:  # made after the migration: its scope never named a host
                self.assertEqual(c["id"], "hep-review/manuscript-review")
                self.assertNotIn("host", c["initial"]["scope"])
                continue
            c = E._replay({**c, "history": c["history"][:at + 1]})  # the claim as the migration left it
            event = c["history"][-1]
            self.assertEqual((event["event"], event["from_scope"]["host"], event["measured_on"][0]["profile_id"]),
                             ("scope-migrated", MACOS["id"], MACOS["id"]))
            self.assertNotIn("host", c["scope"])
            self.assertEqual(c["scope"]["requires"], E.requirements("R2"))
            self.assertNotIn("measured_on", c["history"][0]["evidence"])
            back = E.transition(c, c["history"][1]["from"], evidence=evidence("new"), parts=parts(), at="z")
            self.assertEqual(back["results"], {"found": "new"})
            self.assertEqual(problems(back), [])
            with self.assertRaises(E.ClaimError):
                E.migrate_scope(c, [MACOS], at="z")
            wider = copy.deepcopy(c)
            wider["history"].append({**event, "from_scope": c["scope"], "to_scope": c["scope"] | {"domain": "all physics"}})
            wider["scope"]["domain"] = "all physics"
            self.assertTrue(problems(wider))

    def test_the_support_matrix_states_the_computed_applicability(self):
        rows = (ROOT / "skills" / "hep-review" / "references" / "support-matrix.md").read_text("utf-8").splitlines()
        head = [c.strip(" `") for c in next(r for r in rows if r.startswith("| Domain / method")).split("|")]
        for c in json.loads(CLAIMS.read_text("utf-8"))["claims"]:
            cells = [x.strip() for x in next(r for r in rows if f"`{c['id']}`" in r).split("|")]
            for host in (LINUX, MACOS):
                self.assertEqual(cells[head.index(host["id"])], E.applicability(c, host)["status"], c["id"])

    def test_the_report_says_whether_each_claim_applies_here(self):
        line = E.claims_on_host(LINUX)
        self.assertIn("hep-review/statistics-multi-step (evaluated-scope): measured", line)
        self.assertIn("hep-review/statistics-single-page (needs-reassessment): applies by capability", line)


if __name__ == "__main__":
    unittest.main()

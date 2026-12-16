"""hep-review host-profile selection (paper-quality RV3): HEP_REVIEW_HOST_PROFILE=<profile id> picks the profile, never
the platform; the selection reaches the store, the coordinator, the capability fingerprint and the claim check; the
default profile's fingerprint and the shipped claims are unchanged; the Linux profile is the one measured on 2026-12-07
inside the E0 bwrap sandbox (every capability observed or unknown with its own evidence, nothing copied from macOS),
and a recorded R2 review with fresh-context reviewers reaches R2 with it."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-review" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from hep_review_support import continuity as C  # noqa: E402
from hep_review_support import coordinator as K  # noqa: E402
from hep_review_support import evaluation as E  # noqa: E402
from hep_review_support import store as S  # noqa: E402
import store_fixtures as F  # noqa: E402

ASSETS = ROOT / "skills" / "hep-review" / "assets"
CLAIMS = ASSETS / "claims.json"
VAR = "HEP_REVIEW_HOST_PROFILE"
LINUX = "claude-code-cli-linux"
MACOS = "claude-code-cli-macos"
RECORDED_MACOS_DIGEST = "fa2dfc9565f785b94093ed94bdb5adfb99586e229f533a5e4f531027da5368d8"  # claims.json, 2026-10-29
# Linux profile measured 2026-12-07 (paper-quality RV3); a claim measured there records this digest.
RECORDED_LINUX_DIGEST = "7f9d7998882d79155c95fe95761e73bc804cc8399dce79123cf3448ce0eb9f4a"
RECORDED_DIGESTS = {MACOS: RECORDED_MACOS_DIGEST, LINUX: RECORDED_LINUX_DIGEST}


def unset():
    env = {k: v for k, v in os.environ.items() if k != VAR}
    return mock.patch.dict(os.environ, env, clear=True)


class Selection(unittest.TestCase):
    def test_default_is_the_macos_profile_whatever_the_platform(self):
        with unset():
            for platform in ("linux", "darwin", "win32"):
                with mock.patch.object(sys, "platform", platform):
                    self.assertEqual(S.select_host_profile()["id"], MACOS)
                    self.assertEqual(K.load_host_profile()["id"], MACOS)

    def test_the_variable_selects_by_id_and_an_unknown_id_is_refused(self):
        with mock.patch.dict(os.environ, {VAR: LINUX}):
            self.assertEqual(S.select_host_profile()["id"], LINUX)
            self.assertEqual(K.load_host_profile()["id"], LINUX)
        self.assertEqual(K.load_host_profile(profile_id=LINUX)["id"], LINUX)
        self.assertEqual(S.select_host_profile(environ={VAR: MACOS})["id"], MACOS)
        with self.assertRaises(S.HostProfileUnknown):
            S.select_host_profile(environ={VAR: "claude-code-cli-unmeasured-guess"})
        self.assertEqual(set(S.host_profile_files()), {MACOS, LINUX})

    def test_the_store_and_assignments_use_the_selected_profile(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.dict(os.environ, {VAR: LINUX}):
                s = S.Store(Path(d) / "store", location=F.TEMP_LOCATION)
            try:
                self.assertEqual(s.host["id"], LINUX)
            finally:
                s.close()
            with unset():
                s = S.Store(Path(d) / "store2", location=F.TEMP_LOCATION)
            try:
                self.assertEqual(s.host["id"], MACOS)
            finally:
                s.close()

    def test_a_not_measured_host_is_named_in_the_report(self):
        unmeasured = K.load_host_profile(profile_id=LINUX) | {"id": "synthetic-unmeasured", "measured": "not-measured"}
        with tempfile.TemporaryDirectory() as d:
            s = S.Store(Path(d) / "store", location=F.TEMP_LOCATION, host_profile=unmeasured)
            try:
                st = C.start_session(s, "ctx-1", "s")
                C.append(s, st, [F.intent()], "op-1")
                text = json.dumps(K.report(s, st, "ctx-1"))
            finally:
                s.close()
        self.assertIn("host profile synthetic-unmeasured is not measured", text)


MEASURED_ON = "2026-12-07"
SANDBOX = "E0 bwrap sandbox"


class LinuxMeasured(unittest.TestCase):
    def test_measured_with_evidence_for_every_capability_and_nothing_copied(self):
        linux = K.load_host_profile(profile_id=LINUX)
        macos = K.load_host_profile(profile_id=MACOS)
        self.assertEqual(linux["measured"], MEASURED_ON)
        self.assertIn("E0 sandbox only", linux["note"])
        self.assertEqual(set(linux["capabilities"]), set(macos["capabilities"]))
        for name, cap in linux["capabilities"].items():
            self.assertIn(cap["basis"], ("observed", "unknown"), name)
            if cap["basis"] == "observed":
                self.assertIsInstance(cap["value"], bool, name)
            else:
                self.assertIsNone(cap["value"], name)
            self.assertTrue(cap["evidence"].startswith(SANDBOX), name)
            self.assertNotEqual(cap["evidence"], macos["capabilities"][name]["evidence"], name)
        self.assertNotEqual(E.host_capabilities_digest(linux), E.host_capabilities_digest(macos))

    def test_observed_weaknesses_are_recorded(self):
        caps = K.load_host_profile(profile_id=LINUX)["capabilities"]
        for name, value in (("sibling_drop_files_readable", True), ("reviewer_can_write_transcript", True),
                            ("runtime_restrictions_enforced", False), ("filesystem_isolation", False)):
            self.assertEqual((caps[name]["value"], caps[name]["basis"]), (value, "observed"), name)
        self.assertEqual(K.transcript_fidelity(K.load_host_profile(profile_id=LINUX)), "not-qualified")

    def test_sandbox_only_observations_state_their_scope(self):
        """An absence inside the sandbox is not a host-wide negative, and persistence was seen only for a node-local
        store on one node across two Slurm jobs: both say so, and neither changes the capability digest."""
        linux = K.load_host_profile(profile_id=LINUX)
        caps = linux["capabilities"]
        listable, persists = caps["other_session_transcripts_listable"], caps["store_persistence"]
        self.assertEqual((listable["value"], listable["basis"]), (False, "observed"))
        self.assertIn("inside the E0 bwrap sandbox only", listable["scope"])
        self.assertIn("not a host-wide negative", listable["scope"])
        self.assertIn("not a host-wide negative", listable["evidence"])
        self.assertIn("node-local store", persists["scope"])
        self.assertIn("same node", persists["scope"])
        reworded = json.loads(json.dumps(linux))
        for cap in reworded["capabilities"].values():
            cap.pop("scope", None)
        self.assertEqual(E.host_capabilities_digest(reworded), E.host_capabilities_digest(linux))

    def test_a_recorded_r2_review_with_fresh_context_reviewers_reaches_r2(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {VAR: LINUX}):
            s = S.Store(Path(d) / "store", location=F.TEMP_LOCATION)
            try:
                host = K.load_host_profile()
                self.assertEqual(s.host["id"], LINUX)
                st = C.start_session(s, "ctx-1", "coord-1")
                seed = ([F.intent() | {"target_tier": "R2"}], [F.manifest(s)], [F.plan(1, [F.obligation("O1")])])
                for i, objs in enumerate(seed, 1):
                    C.append(s, st, objs, f"op-seed-{i}")
                asg = K.make_assignment(s, "ctx-1", host, {"via": "agent-tool", "actor": "rev-1",
                                                           "authors_declared": True, "invocation_id": "inv-rev-1"},
                                        spec_id="spec-1", plan_revision=1)
                C.append(s, st, [asg], "op-asg")
                drop = K.drop_path(Path(d) / "drops", asg["id"])
                drop.parent.mkdir(parents=True)
                raw = json.dumps({"assignment_id": asg["id"], "started_at": "2026-12-07T00:00:00Z",
                                  "ended_at": "2026-12-07T00:01:00Z", "suggested_obligations": [],
                                  "answers": [{"obligation_id": "O1", "outcome": "supported", "reasoning": "r",
                                               "missing_inputs": [], "findings": [],
                                               "attempts": [{"method": "recompute", "observation": "completed",
                                                             "tools": ["python3"]}],
                                               "evidence": [{"requirement": "E", "summary": "s"}]}]}).encode()
                drop.write_bytes(raw)
                rec = K.ingest(s, "ctx-1", asg, Path(d) / "drops", declared_digest=hashlib.sha256(raw).hexdigest())
                C.append(s, st, [rec], "op-rec")
                out = K.report(s, st, "ctx-1")
            finally:
                s.close()
        self.assertEqual(asg["conditions"]["fresh-context"], {"satisfied": True, "basis": "observed"})
        self.assertEqual(asg["conditions"]["no-other-evaluations-seen"], {"satisfied": True, "basis": "advisory"})
        self.assertEqual((out["layer1"]["target_tier"], out["layer1"]["achieved_tier"]), ("R2", "R2"))
        self.assertEqual(out["attestation"]["store_persistence"], "persistent")
        self.assertEqual(out["attestation"]["store_persistence_scope"],
                         host["capabilities"]["store_persistence"]["scope"])
        self.assertIn("store persistence was observed only for a node-local store", out["text"])
        self.assertIn("neither observed nor enforced", out["text"])
        self.assertNotIn("not measured", out["text"])


class ReportNamesTheProfile(unittest.TestCase):
    """T9 F-maint-5: the report always names the host profile it used, and the Linux profile's sandbox-only scope."""

    def report_text(self, env: dict) -> str:
        with tempfile.TemporaryDirectory() as d, unset(), mock.patch.dict(os.environ, env):
            s = S.Store(Path(d) / "store", location=F.TEMP_LOCATION)
            try:
                st = C.start_session(s, "ctx-1", "s")
                C.append(s, st, [F.intent()], "op-1")
                out = K.report(s, st, "ctx-1")
            finally:
                s.close()
        self.assertEqual(out["text"].count("disclosure: host profile "), 1, out["text"])
        return out["text"]

    def test_linux_report_names_the_profile_and_its_sandbox_only_scope(self):
        text = self.report_text({VAR: LINUX})
        self.assertIn(f"disclosure: host profile {LINUX} (measured {MEASURED_ON}): measured inside the E0 sandbox only",
                      text)

    def test_default_report_names_the_macos_profile(self):
        text = self.report_text({})
        self.assertIn(f"disclosure: host profile {MACOS} (measured 2026-10-29)\n", text)


class ShippedProfileIsSiteNeutral(unittest.TestCase):
    def test_the_linux_profile_names_no_cluster_node_or_job_id(self):
        """T9 F-maint-13: generic wording ("a Slurm compute node", "two consecutive jobs"); the measured values stay."""
        import re
        text = (ASSETS / "host_profile_linux.json").read_text("utf-8")
        self.assertIsNone(re.search(r"(?<![0-9a-f])\d{6,}(?![0-9a-f])", text))  # no job ids
        self.assertIsNone(re.search(r"\b[a-z]+-?wn\d+\b", text))  # no worker-node names
        self.assertIn("a Slurm compute node", text)
        self.assertIn("two consecutive", text)


class Fingerprint(unittest.TestCase):
    def test_default_profile_fingerprint_is_unchanged(self):
        with unset():
            self.assertEqual(E.host_capabilities_digest(K.load_host_profile()), RECORDED_MACOS_DIGEST)
            parts = E.fingerprint_parts(model_alias="m", model_pinned=False, date="d")
        self.assertEqual(parts["host_capabilities_digest"], RECORDED_MACOS_DIGEST)
        with mock.patch.dict(os.environ, {VAR: LINUX}):
            linux_parts = E.fingerprint_parts(model_alias="m", model_pinned=False, date="d")
        self.assertNotEqual(linux_parts["host_capabilities_digest"], RECORDED_MACOS_DIGEST)

    def test_shipped_claims_record_their_host_and_its_unchanged_digest(self):
        """Each shipped claim names a measured host, and that host's profile still has the digest recorded when it
        was measured (claims may come from any measured host, not only macOS; paper-quality follow-up)."""
        for c in json.loads(CLAIMS.read_text("utf-8"))["claims"]:
            host = c["scope"]["host"]
            self.assertIn(host, RECORDED_DIGESTS, c["id"])
            recorded = RECORDED_DIGESTS[host]
            for key in ("initial_fingerprint_parts", "fingerprint_parts"):
                self.assertEqual(c[key]["host_capabilities_digest"], recorded, (c["id"], key))
            self.assertEqual(E.host_capabilities_digest(E.host_for_claim(c)), recorded)

    def test_measured_profiles_keep_their_recorded_digests(self):
        for host, recorded in RECORDED_DIGESTS.items():
            with unset():
                self.assertEqual(E.host_capabilities_digest(K.load_host_profile(profile_id=host)), recorded, host)

    def test_shipped_registry_is_current_whichever_profile_is_selected(self):
        for env in ({}, {VAR: LINUX}):
            with unset(), mock.patch.dict(os.environ, env):
                self.assertEqual(E.check_registry(CLAIMS, current=True), [], env)


class ClaimHost(unittest.TestCase):
    SCOPE = {"domain": "statistics", "method": "m", "format": "f", "tier": "R2", "material": "synthetic"}
    GATE = {"engineering_gate": True, "graders_calibrated": True, "kind": "held-out-evaluation", "report": "r"}

    def live_claim(self, host_id: str) -> dict:
        parts = E.fingerprint_parts(model_alias="m", model_pinned=False, date="d",
                                    host=K.load_host_profile(profile_id=host_id))
        c = E.make_claim(f"t/{host_id}", self.SCOPE | {"host": host_id}, {}, results={}, limitations=[], parts=parts,
                         measured_at="x")
        return E.transition(c, "evaluated-scope", evidence=self.GATE, at="x")

    def check(self, *claims):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "claims.json"
            path.write_text(json.dumps({"claims": list(claims)}))
            with unset():
                return E.check_registry(path, current=True)

    def test_a_claim_measured_on_linux_is_checked_against_the_linux_profile(self):
        self.assertEqual(self.check(self.live_claim(LINUX), self.live_claim(MACOS)), [])

    def test_a_claim_naming_an_unknown_host_is_a_problem(self):
        c = self.live_claim(MACOS)
        c["scope"]["host"] = "claude-code-cli-nowhere"
        c["initial_fingerprint_parts"] = c["fingerprint_parts"]
        problems = self.check(c)
        self.assertTrue(problems and "no host profile with this id" in problems[0], problems)

    def test_a_claim_must_record_its_host(self):
        with self.assertRaises(E.ClaimError):
            E.make_claim("t/no-host", self.SCOPE, {}, results={}, limitations=[], measured_at="x",
                         parts=E.fingerprint_parts(model_alias="m", model_pinned=False, date="d"))


if __name__ == "__main__":
    unittest.main()

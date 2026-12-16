"""AGENTIC-R5 T0.3 and T0.4 (contracts 2.1.0, Q-04): release identity in artifacts, the version and capability policy
of the validator, and validation of every dependency source."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from contracts import CONTRACTS_VERSION, KNOWN_CAPABILITIES  # noqa: E402
from contracts import identity  # noqa: E402
from contracts.dependencies import validate_dependencies  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
from core.protected import identity as protected_identity  # noqa: E402

_MAJOR, _MINOR, _ = CONTRACTS_VERSION.split(".")
NEWER_MINOR = f"{_MAJOR}.{int(_MINOR) + 1}.0"  # one minor above the reader, whatever the current version is
from core.partition import campaign, states  # noqa: E402

THEORY = json.loads((ROOT / "contracts/fixtures/artifacts/valid/theory_spec.json").read_text())


def at(version: str, doc: dict = THEORY) -> dict:
    d = copy.deepcopy(doc)
    d["contract_version"] = version
    d["versions"]["contracts"] = version
    return d


def codes(rep, severity=None):
    return {f.code for f in rep.findings if severity is None or f.severity == severity}


class ReleaseIdentityT03(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "plugin"
        (self.root / ".claude-plugin").mkdir(parents=True)
        (self.root / ".claude-plugin" / "plugin.json").write_text('{"version": "9.9.9"}')
        (self.root / "core.py").write_text("x = 1\n")
        identity._plugin_release.cache_clear()

    def tearDown(self):
        identity._plugin_release.cache_clear()
        self.tmp.cleanup()

    def record(self):
        (self.root / "release-manifests").mkdir()
        man = identity.generate(self.root)
        (self.root / "release-manifests" / "9.9.9.json").write_text(json.dumps(man))
        return man

    def test_verified_release_records_its_full_digest(self):
        man = self.record()  # the recorded manifest is not part of the bundle it describes
        self.assertEqual(identity.plugin_release(self.root), {"release": "9.9.9", "digest": man["digest"]})
        self.assertEqual(len(man["digest"]), 64)

    def test_changed_or_unrecorded_tree_is_unreleased(self):
        self.assertEqual(identity.plugin_release(self.root), identity.UNKNOWN)
        self.record()
        (self.root / "core.py").write_text("x = 2\n")
        identity._plugin_release.cache_clear()
        self.assertEqual(identity.plugin_release(self.root), identity.UNKNOWN)

    def test_runtime_folder_only_at_the_root_is_outside_the_identity(self):
        """A2 (F-03): the plugin system writes `.in_use/<pid>` into an installed copy; it must not change the release.
        The same name deeper in the tree, a module beside runnable assets and a globbed data file still do."""
        man = self.record()
        (self.root / ".in_use").mkdir()
        (self.root / ".in_use" / "72").write_text("")
        self.assertEqual(identity.plugin_release(self.root), {"release": "9.9.9", "digest": man["digest"]})
        for rel in ("core/.in_use/x.py", "adapters/demo/assets/json.py", "contracts/tool_contracts/new.json"):
            with self.subTest(added=rel):
                f = self.root / rel
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("x = 1\n")
                identity._plugin_release.cache_clear()
                rep = identity.verify(self.root, man)
                self.assertEqual(rep["differences"], [{"path": rel, "change": "added"}])
                self.assertEqual(identity.plugin_release(self.root), identity.UNKNOWN)
                f.unlink()

    def test_runtime_folder_is_excluded_in_a_git_checkout_too(self):
        """bundle_files takes the `git ls-files` path inside a work tree; an untracked root `.in_use/` stays out."""
        import shutil
        import subprocess
        if shutil.which("git") is None:
            self.skipTest("git not installed")
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(git + ["init", "-q"], cwd=self.root, check=True, timeout=60)
        subprocess.run(git + ["add", "-A"], cwd=self.root, check=True, timeout=60)
        subprocess.run(git + ["commit", "-qm", "x"], cwd=self.root, check=True, timeout=60)
        before = identity.bundle_files(self.root)
        (self.root / ".in_use").mkdir()
        (self.root / ".in_use" / "97").write_text("")
        (self.root / "core").mkdir()
        (self.root / "core" / ".in_use").mkdir()
        (self.root / "core" / ".in_use" / "x.py").write_text("")
        self.assertEqual(identity.bundle_files(self.root), sorted(before + ["core/.in_use/x.py"]))

    def test_bytecode_is_reported_as_a_warning_not_a_difference(self):
        """F-25: .pyc files are outside the identity; verify() says they are there without changing the verdict."""
        man = self.record()
        self.assertNotIn("warnings", identity.verify(self.root, man))
        (self.root / "__pycache__").mkdir()
        (self.root / "__pycache__" / "core.cpython-313.pyc").write_bytes(b"\0" * 16)
        rep = identity.verify(self.root, man)
        self.assertEqual(rep["status"], "identical")
        self.assertEqual([(w["code"], w["paths"]) for w in rep["warnings"]],
                         [("identity.bytecode_unverified", ["__pycache__/core.cpython-313.pyc"])])

    def test_schema_accepts_identity_and_legacy_absence(self):
        doc = at(CONTRACTS_VERSION)
        self.assertTrue(validate_artifact(doc).ok)  # legacy: no plugin_release, identity unknown
        doc["versions"]["plugin_release"] = {"release": "0.5.0", "digest": "a" * 64}
        self.assertTrue(validate_artifact(doc).ok)
        for bad in ({"release": "0.5.0", "digest": "a" * 12}, {"release": "latest", "digest": "unknown"}, {"digest": "unknown"}):
            doc["versions"]["plugin_release"] = bad
            self.assertFalse(validate_artifact(doc).ok, bad)

    def test_truncated_digests_are_full(self):
        self.assertEqual(len(campaign.resources_hash({"resources": {"cpus": 1}})), 64)
        full = campaign.resources_hash({"resources": {"cpus": 1}})
        self.assertTrue(states.same_resources(full[:16], full))  # a campaign recorded by an older version
        self.assertFalse(states.same_resources(full[:15], full))
        self.assertFalse(states.same_resources(full, campaign.resources_hash({"resources": {"cpus": 2}})))


POSIX_MODES = os.name != "nt"   # Windows: chmod sets no executable bit and a symlink's lstat size is 0


class ReleaseIdentityPrecheck(unittest.TestCase):
    """FIX-AUDIT-TIMEOUT: plugin_release() decides by paths, sizes and modes before hashing (hashing a cold bundle on
    a shared file system took minutes); its result equals that of the full verify() in every case."""

    def setUp(self):
        protected_identity._plugin_release.cache_clear()
        self.addCleanup(protected_identity._plugin_release.cache_clear)

    def build(self):
        """A fresh synthetic release tree with its recorded manifest 9.9.9."""
        tree_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tree_dir.cleanup)
        self.root = Path(tree_dir.name) / "plugin"
        (self.root / ".claude-plugin").mkdir(parents=True)
        (self.root / ".claude-plugin" / "plugin.json").write_text('{"version": "9.9.9"}')
        (self.root / "a.py").write_text("x=1\n")
        (self.root / "sub").mkdir()
        (self.root / "sub" / "b.txt").write_text("hello")
        (self.root / "release-manifests").mkdir()
        self.man = identity.generate(self.root)
        self.manifest = self.root / "release-manifests" / "9.9.9.json"
        self.manifest.write_text(json.dumps(self.man))

    def full_verify(self) -> dict:
        """The decision without the pre-check: verify() alone, as plugin_release() made it before."""
        try:
            version = json.loads((self.root / ".claude-plugin" / "plugin.json").read_text())["version"]
            recorded = json.loads((self.root / "release-manifests" / f"{version}.json").read_text())
            if identity.verify(self.root, recorded)["status"] == "identical":
                return {"release": version, "digest": recorded["digest"]}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return dict(identity.UNKNOWN)

    def release_counting_hashes(self) -> tuple[dict, int]:
        protected_identity._plugin_release.cache_clear()
        with mock.patch.object(protected_identity, "entry", wraps=protected_identity.entry) as spy:
            rel = identity.plugin_release(self.root)
        return rel, spy.call_count

    def test_mismatching_tree_is_unreleased_without_hashing(self):
        changes = {"size": lambda: (self.root / "a.py").write_text("x=10\n"),
                   "mode": lambda: (self.root / "a.py").chmod(0o755),
                   "added": lambda: (self.root / "c.txt").write_text("n"),
                   "removed": lambda: (self.root / "sub" / "b.txt").unlink()}
        for name, change in changes.items():
            if name == "mode" and not POSIX_MODES:
                continue
            with self.subTest(name):
                self.build()
                change()
                self.assertEqual(self.release_counting_hashes(), (identity.UNKNOWN, 0))

    def test_matching_tree_is_fully_verified_and_keeps_its_release(self):
        self.build()
        rel, hashed = self.release_counting_hashes()
        self.assertEqual(rel, {"release": "9.9.9", "digest": self.man["digest"]})
        self.assertEqual(hashed, len(self.man["files"]))

    def test_same_size_content_change_is_caught_by_the_full_hash(self):
        self.build()
        (self.root / "a.py").write_text("x=2\n")
        rel, hashed = self.release_counting_hashes()
        self.assertEqual(rel, identity.UNKNOWN)
        self.assertEqual(hashed, len(self.man["files"]))

    @unittest.skipUnless(POSIX_MODES, "POSIX mode bits and symlink lstat sizes")
    def test_symlink_of_the_same_size_and_mode_is_caught_by_the_file_type(self):
        """Only the regular-file check differs: an executable 5-byte file replaced by a symlink with a 5-character
        target (lstat size 5, mode bits 0o777, so 100755 as recorded); verify() would raise RefusedFile."""
        self.build()
        (self.root / "sub" / "b.txt").chmod(0o755)
        self.man = identity.generate(self.root)
        self.manifest.write_text(json.dumps(self.man))
        (self.root / "sub" / "b.txt").unlink()
        (self.root / "sub" / "b.txt").symlink_to("../ab")
        self.assertEqual((self.root / "sub" / "b.txt").lstat().st_size, 5)
        self.assertEqual(self.full_verify(), identity.UNKNOWN)
        self.assertEqual(self.release_counting_hashes(), (identity.UNKNOWN, 0))

    def test_same_result_as_the_full_verify(self):
        def edit_manifest(**kw):
            self.manifest.write_text(json.dumps({**self.man, **kw}))

        def symlink():
            (self.root / "sub" / "b.txt").unlink()
            (self.root / "sub" / "b.txt").symlink_to("../a.py")

        def bytecode():
            (self.root / "__pycache__").mkdir()
            (self.root / "__pycache__" / "a.cpython-313.pyc").write_bytes(b"x")

        cases = {
            "identical": lambda: None,
            "content_same_size": lambda: (self.root / "a.py").write_text("x=2\n"),
            "size": lambda: (self.root / "a.py").write_text("x=10\n"),
            "mode": lambda: (self.root / "a.py").chmod(0o755),
            "added": lambda: (self.root / "c.txt").write_text("n"),
            "removed": lambda: (self.root / "sub" / "b.txt").unlink(),
            "symlink": symlink,
            "bad_manifest_digest": lambda: edit_manifest(digest="0" * 64),
            "manifest_files_not_a_list": lambda: edit_manifest(files={}),
            "manifest_entry_without_size": lambda: edit_manifest(
                files=[{k: v for k, v in f.items() if k != "size"} for f in self.man["files"]]),
            "no_manifest": lambda: self.manifest.unlink(),
            "bytecode_present": bytecode,
        }
        for name, change in cases.items():
            if name == "mode" and not POSIX_MODES:
                continue
            with self.subTest(name):
                self.build()
                change()
                expected = self.full_verify()
                protected_identity._plugin_release.cache_clear()
                self.assertEqual(identity.plugin_release(self.root), expected)
                self.assertEqual(expected["release"] == "9.9.9", name in ("identical", "bytecode_present"))


class VersionPolicyT04(unittest.TestCase):
    def test_newer_minor_warns_and_fails_for_protected_use(self):
        doc = at(NEWER_MINOR)
        self.assertIn("contract.newer_minor", codes(validate_artifact(doc), "warning"))
        self.assertTrue(validate_artifact(doc).ok)
        self.assertIn("contract.newer_minor", codes(validate_artifact(doc, protected=True), "error"))

    def test_version_stamps_agree(self):
        vocab = json.loads((ROOT / "contracts/vocab/core.json").read_text())
        self.assertEqual(vocab["contracts_version"], CONTRACTS_VERSION)

    def test_newer_major_is_an_error(self):
        self.assertIn("contract.unsupported_major", codes(validate_artifact(at("9.0.0")), "error"))

    def test_versions_contracts_must_match(self):
        doc = at(CONTRACTS_VERSION)
        doc["versions"]["contracts"] = "2.0.0"
        self.assertIn("contract.version_mismatch", codes(validate_artifact(doc), "error"))
        old = at("1.0.0")
        old["versions"]["contracts"] = "2.0.0"
        self.assertIn("contract.version_mismatch", codes(validate_artifact(old), "warning"))

    def test_required_capabilities(self):
        doc = at(CONTRACTS_VERSION)
        doc["required_capabilities"] = sorted(KNOWN_CAPABILITIES)
        self.assertTrue(validate_artifact(doc).ok)
        doc["required_capabilities"] = ["core:revocation-v9"]
        self.assertIn("contract.unknown_capability", codes(validate_artifact(doc), "error"))

    def test_unknown_top_level_key_is_a_warning(self):
        doc = at(CONTRACTS_VERSION)
        doc["approved_by_maintainer"] = True
        rep = validate_artifact(doc)
        self.assertTrue(rep.ok)
        self.assertIn("envelope.unknown_key", codes(rep, "warning"))

    def test_input_version_pattern(self):
        doc = at(CONTRACTS_VERSION)
        doc["inputs"] = [{"ref": "x.json", "version": "latest"}]
        self.assertFalse(validate_artifact(doc).ok)

    def test_data_exposure_is_structured(self):
        doc = at(CONTRACTS_VERSION)
        doc["data_exposure"] = {"state": "unknown", "basis": "legacy-text"}
        self.assertTrue(validate_artifact(doc).ok)
        doc["data_exposure"] = {"state": "probably-not", "basis": "none"}
        self.assertFalse(validate_artifact(doc).ok)


class DependencySourcesT04(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def chain(self, source: dict, **kw) -> dict:
        src = self.root / "src.json"
        src.write_text(json.dumps(source))
        sha = hashlib.sha256(src.read_bytes()).hexdigest()
        consumer = at(CONTRACTS_VERSION)
        consumer["inputs"] = [{"ref": "src.json", "sha256": sha, "status": source.get("status", [])}]
        consumer["status"] = sorted(set(consumer["status"]) | set(source.get("status", [])))
        dst = self.root / "consumer.json"
        dst.write_text(json.dumps(consumer))
        return validate_dependencies(dst, self.root, **kw)

    def test_valid_source(self):
        rep = self.chain(at(CONTRACTS_VERSION))
        self.assertEqual(rep["status"], "ok", rep["findings"])

    def test_invalid_or_unsupported_sources_are_errors(self):
        broken = at(CONTRACTS_VERSION)
        del broken["objective"]
        unknown_type = at(CONTRACTS_VERSION)
        unknown_type["artifact_type"] = "oracle-verdict"
        for name, src in (("schema-invalid", broken), ("unknown type", unknown_type), ("newer major", at("9.0.0"))):
            with self.subTest(name):
                rep = self.chain(src)
                self.assertIn("dependency.source_invalid", {f["code"] for f in rep["findings"]})
                self.assertEqual(rep["status"], "error")

    def test_newer_minor_source(self):
        rep = self.chain(at(NEWER_MINOR))
        self.assertIn("dependency.source_newer_minor", {f["code"] for f in rep["findings"]})
        self.assertEqual(rep["status"], "ok")
        self.assertEqual(self.chain(at(NEWER_MINOR), protected=True)["status"], "error")


if __name__ == "__main__":
    unittest.main()

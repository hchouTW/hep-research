"""Oracle for sci-fix ADVISORY-MATCH-V2 through the scan command of tools/scifix_advisories.py, older than the fix.

The scan runs on a synthetic project with the advisories and release manifests of the plugin tree it belongs to."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILLER = {"object": {"note": "synthetic"}, "array": ["synthetic"], "string": "synthetic", "number": 1, "integer": 1,
          "boolean": True}


class ScanSaysOnlyWhatAnArtifactShows(unittest.TestCase):
    def scan(self, documents):
        """{(artifact name, advisory): verdict} of the scan command for a project with these artifacts."""
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td) / "hep-research-artifacts"
            folder.mkdir()
            for name, doc in documents.items():
                (folder / f"{name}.json").write_text(json.dumps(doc))
            run = subprocess.run([sys.executable, str(ROOT / "tools" / "scifix_advisories.py"), "scan", td],
                                 capture_output=True, text=True, timeout=120)
        report = json.loads(run.stdout)
        self.assertEqual((run.returncode, report["artifacts_scanned"]), (0, len(documents)), run.stderr)
        return {(f["artifact"].removesuffix(".json"), f["advisory"]): f["verdict"] for f in report["findings"]}

    @staticmethod
    def document(artifact_type, release, extension):
        return {"artifact_type": artifact_type, "contract_version": "3.0.0", "versions": {"plugin": release},
                "provenance": {"producer_skill": "hep-computing"}, "extension": extension}

    def test_an_artifact_with_required_keys_only_is_never_called_affected(self):
        """Exhaustive over a stated domain: every advisory of the tree, every artifact type with an extension schema and
        every release from 0.5.0 to 0.24.0 that has a manifest. Each artifact holds only the top-level extension keys
        its schema requires, with filler values, and no execution trace. Every writer of that type produces these
        keys, so the artifact cannot tell whether the affected code ran, and 'affected' is a wrong verdict for it.
        Control: an artifact with the optional key that only the affected step writes, in an affected release, is
        called affected (three advisories, by hand)."""
        documents = {}
        releases = [p.stem for p in (ROOT / "release-manifests").glob("*.json")]
        releases = [r for r in releases if r.count(".") == 2 and (0, 5) <= tuple(map(int, r.split(".")[:2])) <= (0, 24)]
        self.assertGreater(len(releases), 5)
        schemas = sorted((ROOT / "contracts" / "schemas").glob("ext_*.json"))
        self.assertGreater(len(schemas), 5)
        for path in schemas:
            schema = json.loads(path.read_text())
            extension = {}
            for key in schema.get("required", []):
                kind = schema.get("properties", {}).get(key, {}).get("type", "string")
                extension[key] = FILLER[kind[0] if isinstance(kind, list) else kind]
            artifact_type = path.stem.removeprefix("ext_").replace("_", "-")
            for release in releases:
                documents[f"{artifact_type} {release}"] = self.document(artifact_type, release, extension)
        named = {adv for (_, adv), verdict in self.scan(documents).items() if verdict == "affected"}
        self.assertEqual(sorted(named), [], "advisories that call an artifact affected on required keys alone")
        shown = self.scan({"a": self.document("ml-artifact", "0.12.0", {"calibration": {"method": "platt"}}),
                           "b": self.document("statistical-result", "0.5.0", {"significance": {"z": 1.0}}),
                           "c": self.document("communication", "0.9.0", {"occurrences": [{"id": "o1"}]})})
        for key in (("a", "SFA-2026-003"), ("b", "SFA-2026-005"), ("c", "SFA-2026-032")):
            self.assertEqual(shown.get(key), "affected", key)


if __name__ == "__main__":
    unittest.main()

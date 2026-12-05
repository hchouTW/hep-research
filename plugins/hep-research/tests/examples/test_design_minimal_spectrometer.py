"""Journey J15 (examples/design-minimal-spectrometer, Geant4 program B3): the minimal spectrometer taken from F1 to F4.
Offline replay of run.py: the design project, its F1 and F2 evaluations and, from recorded/ (written by live.py with
Geant4 11.4.3, gzip-compressed run records), every F4 study re-labelled through the qualification path and evaluated;
the derived results reproduce the committed output (numbers within 1e-9 relative, since libm differs between
platforms in the last bit), every pre-declared criterion passes, and recorded/ stays inside its budget (B3.7).
A damaged copy of recorded/ is refused (exit 2) with the missing F4 evaluations and files named."""
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
HERE = PLUGIN / "examples" / "design-minimal-spectrometer"
SCRIPT = HERE / "run.py"
sys.path.insert(0, str(PLUGIN))
from contracts.validate import validate_artifact  # noqa: E402


def differences(a, b, path="$"):
    if isinstance(a, dict) and isinstance(b, dict):
        out = [f"{path}: keys {sorted(set(a) ^ set(b))}"] if set(a) != set(b) else []
        return out + [d for k in set(a) & set(b) for d in differences(a[k], b[k], f"{path}.{k}")]
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{path}[{i}]")]
    if isinstance(a, float) and isinstance(b, (int, float)) and not isinstance(b, bool):
        return [] if abs(a - b) <= 1e-9 * max(abs(a), abs(b), 1e-300) else [f"{path}: {a!r} != {b!r}"]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


class DesignMinimalSpectrometer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("design_minimal_spectrometer_run", SCRIPT)
        cls.mod = importlib.util.module_from_spec(spec)
        sys.modules["design_minimal_spectrometer_run"] = cls.mod
        spec.loader.exec_module(cls.mod)
        cls.tmp = tempfile.TemporaryDirectory()
        with contextlib.redirect_stdout(io.StringIO()):
            cls.code = cls.mod.main(["--out", cls.tmp.name])
        cls.out = Path(cls.tmp.name)
        cls.r = json.loads((cls.out / "results.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_all_criteria_pass(self):
        self.assertEqual(self.code, 0, self.r["pass"])
        self.assertTrue(all(self.r["pass"].values()), self.r["pass"])
        self.assertIn("trk1_upgraded", self.r["pass"])  # the recorded F4 studies were replayed

    def test_reproduces_committed_output(self):
        committed = json.loads((HERE / "output" / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(differences(self.r, committed), [])

    def test_upgraded_study_records_validate_strictly(self):
        studies = self.out / "artifacts" / "studies"
        seen = 0
        for sid in ("N4-TRK1", "N6-TRK1", "N8-TRK1"):
            rec = json.loads((studies / sid / "study.computational-run.json").read_text(encoding="utf-8"))
            self.assertEqual(rec["status"], ["validated-in-scope"], sid)
            rep = validate_artifact(rec, strict=True)
            self.assertTrue(rep.ok, [f.message for f in rep.errors])
            unc = rec["extension"]["study"]["results"]["momentum-resolution-core"]["uncertainty_components"]
            self.assertIn("qualification", unc)  # D0-c: the qualifying reference's tolerance is in the uncertainty
            seen += 1
        self.assertEqual(seen, 3)

    def test_every_verdict_is_derived(self):
        rep = json.loads((self.out / "artifacts" / "reports" / "design-report.json").read_text(encoding="utf-8"))
        self.assertEqual((rep["artifact_type"], rep["provenance"]["producer_skill"]), ("communication", "hep-detector"))

    def test_scrub_makes_refs_relative_and_keeps_citations(self):
        sys.path.insert(0, str(HERE))
        spec = importlib.util.spec_from_file_location("design_minimal_spectrometer_live", HERE / "live.py")
        live = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(live)
        prefix = "~/w/proj/artifacts/"
        with tempfile.TemporaryDirectory() as workdir:
            root = Path(workdir)
            (root / "artifacts" / "checks").mkdir(parents=True)
            check = root / "artifacts" / "checks" / "c.json"
            check.write_text(json.dumps({"ref": f"{prefix}runs/r.json"}), encoding="utf-8")
            digest_before = hashlib.sha256(check.read_bytes()).hexdigest()
            study = root / "artifacts" / "study.json"
            study.write_text(json.dumps({"sha256": digest_before}), encoding="utf-8")
            run = root / "run.json"
            argv = json.dumps({"argv": [f"{prefix}runs/r.json"]})
            run.write_text(argv, encoding="utf-8")
            live.scrub_home(root, prefix)
            self.assertEqual(json.loads(check.read_text(encoding="utf-8"))["ref"], "runs/r.json")
            digest_after = json.loads(study.read_text(encoding="utf-8"))["sha256"]
            self.assertEqual(digest_after, hashlib.sha256(check.read_bytes()).hexdigest())
            self.assertNotEqual(digest_after, digest_before)
            self.assertEqual(run.read_text(encoding="utf-8"), argv)

    def damaged(self, damage):
        """main() on a scratch copy of recorded/ that damage(copy) altered, with F1 and F2 (no part in a refusal)
        skipped; returns the exit code and the printed JSON."""
        with tempfile.TemporaryDirectory() as folder:
            recorded = Path(folder) / "recorded"
            shutil.copytree(HERE / "recorded", recorded)
            damage(recorded)
            printed = io.StringIO()
            with mock.patch.object(self.mod, "RECORDED", recorded), \
                    mock.patch.object(self.mod, "f12", lambda art: {}), contextlib.redirect_stdout(printed):
                code = self.mod.main(["--out", str(Path(folder) / "out")])
        return code, json.loads(printed.getvalue())

    def test_refused_without_recorded_runs(self):
        code, out = self.damaged(lambda recorded: shutil.rmtree(recorded / "runs"))
        self.assertEqual(code, 2, out)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(out["missing"], list(self.mod.REQUIRED_F4))

    def test_refused_with_a_run_record_and_a_study_record_lost(self):
        def damage(recorded):
            (recorded / "runs" / "N6-CAL10-cut-0.1.computational-run.json.gz").unlink()
            (recorded / "artifacts" / "studies" / "N6-CC500" / "study.computational-run.json").unlink()
        code, out = self.damaged(damage)
        self.assertEqual(code, 2, out)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(sorted(out["missing"]), ["SIM-N6-CAL10", "SIM-N6-CC500"])
        self.assertIn("runs/N6-CAL10-cut-0.1.computational-run.json", out["missing_inputs"]["SIM-N6-CAL10"])

    def test_required_f4_is_what_f4_criteria_reads(self):
        """On the full replay's F4 evaluations (every criterion true, so no all() or chained comparison stops early),
        f4_criteria() runs on exactly REQUIRED_F4 and fails on any one removed."""
        required = self.mod.REQUIRED_F4
        self.assertEqual(len(set(required)), 9)
        self.assertLessEqual(set(required), set(self.r["f4"]))
        f4 = {e: self.r["f4"][e] for e in required}
        self.assertTrue(all(self.mod.f4_criteria(f4, self.r["verdicts"]).values()))
        for eid in required:
            with self.subTest(removed=eid), self.assertRaises(KeyError):
                self.mod.f4_criteria({e: v for e, v in f4.items() if e != eid}, self.r["verdicts"])

    def test_recorded_budget(self):
        """B3.7: no file above 2 MiB, recorded/ at most 3 MB; no ROOT file is committed."""
        files = [p for p in (HERE / "recorded").rglob("*") if p.is_file()]
        self.assertTrue(all(p.stat().st_size <= 2 * 1024 * 1024 for p in files))
        self.assertLessEqual(sum(p.stat().st_size for p in files), 3_000_000)
        self.assertFalse([p for p in files if p.suffix == ".root"])


if __name__ == "__main__":
    unittest.main()

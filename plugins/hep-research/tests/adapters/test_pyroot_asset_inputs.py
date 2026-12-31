"""The two PyROOT example scripts end with exit 2 and a JSON status, not a traceback, when an input is missing. A stand-in
for ROOT is enough: a missing file is found before any ROOT call; the real ROOT is used for the other cases if present."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "adapters" / "root-uproot" / "assets"
CASES = {"pyroot_rdf_cutflow_analysis.py": [],
         "pyroot_roofit_signal_background.py": ["--hist", "h", "--min", "60", "--max", "120"]}
STUB = ("class _Any:\n    def __getattr__(self, name): return _Any()\n    def __call__(self, *a, **k): return _Any()\n"
        "def __getattr__(name):\n    if name.startswith('__'): raise AttributeError(name)\n    return _Any()\n")


class MissingInput(unittest.TestCase):
    def run_script(self, name, path, folder, stub):
        env = dict(os.environ)
        if stub:
            (Path(folder) / "stub").mkdir()
            (Path(folder) / "stub" / "ROOT.py").write_text(STUB, encoding="utf-8")
            env["PYTHONPATH"] = str(Path(folder) / "stub")
        return subprocess.run([sys.executable, str(ASSETS / name), "--input", str(path), "--output", str(Path(folder) / "out.root"),
                               *CASES[name]], capture_output=True, text=True, timeout=600, env=env)

    def check(self, p, word):
        self.assertEqual(p.returncode, 2, p.stderr[-1500:])
        self.assertNotIn("Traceback", p.stderr)
        doc = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(doc["status"], "error")
        self.assertIn(word, doc["reason"])

    def test_missing_file(self):
        for name in CASES:
            with self.subTest(script=name), tempfile.TemporaryDirectory() as d:
                self.check(self.run_script(name, Path(d) / "absent.root", d, stub=True), "absent.root")
                self.assertFalse((Path(d) / "out.root").exists())

    @unittest.skipUnless(importlib.util.find_spec("ROOT"), "ROOT is not installed")
    def test_not_a_root_file_and_missing_object(self):
        import ROOT
        for name in CASES:
            with self.subTest(script=name), tempfile.TemporaryDirectory() as d:
                (Path(d) / "text.root").write_text("no ROOT file", encoding="utf-8")
                self.check(self.run_script(name, Path(d) / "text.root", d, stub=False), "text.root")
                ROOT.TFile(str(Path(d) / "empty.root"), "RECREATE").Close()
                self.check(self.run_script(name, Path(d) / "empty.root", d, stub=False), "not found")
                f = ROOT.TFile(str(Path(d) / "wrong.root"), "RECREATE")
                for key in ("h", "Events"):  # an object of another type under the name that the script asks for
                    f.WriteObject(ROOT.TNamed(key, "x"), key)
                f.Close()
                self.check(self.run_script(name, Path(d) / "wrong.root", d, stub=False), "is a TNamed")


if __name__ == "__main__":
    unittest.main()

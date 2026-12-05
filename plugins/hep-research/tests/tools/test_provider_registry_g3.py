"""tools/provider_registry.py with the declaration fields of cr-flux-fits work package G3 (CV-G3, planned as the contracts minor
after 3.29.0; the core minor on top of CORE_VERSION 2.0.0; numbers set at CP1): a user-supplied declaration with observable_semantics and wants (the SYNTHETIC lepton toy of
tests/adapters/fixtures/cr_propagation/g3) is checked by the schema and the core rules and listed; one whose
phi_<period>_gv carries a charge sign, or that uses a new field without bin_semantics, is refused; the plugin's USINE
declaration lists isotopic-lis."""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "provider_registry.py"
G3 = ROOT / "tests" / "adapters" / "fixtures" / "cr_propagation" / "g3"


def run(*argv):
    proc = subprocess.run([sys.executable, "-I", str(TOOL), *map(str, argv)], capture_output=True, text=True,
                          timeout=120, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return proc.returncode, json.loads(proc.stdout) if proc.stdout.strip() else {}


class RegistryG3Fields(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.dir = Path(self._td.name)
        shutil.copy(G3 / "lepton_toy_provider.py", self.dir / "lepton_toy_provider.py")
        self.decl = json.loads((G3 / "lepton-toy-declaration.json").read_text(encoding="utf-8"))

    def tearDown(self):
        self._td.cleanup()

    def user(self, decl) -> Path:
        path = self.dir / "decl.json"
        path.write_text(json.dumps(decl), encoding="utf-8")
        return path

    def test_new_fields_are_accepted(self):
        code, out = run("--check", "--user-provider", self.user(self.decl))
        self.assertEqual(code, 0, out)
        self.assertIn("g3-lepton-toy", [p["id"] for p in out["providers"]])
        self.assertIn("usine", [p["id"] for p in out["providers"]])

    def test_refusals(self):
        no_sem = copy.deepcopy(self.decl)
        no_sem["observable_semantics"]["e-"].pop("bin_semantics")
        charge_period = dict(copy.deepcopy(self.decl), domain={"norm": {"min": 0.5, "max": 2.0},
                                                               "phi_2013_pos_gv": {"min": 0.0, "max": 2.0}})
        for name, bad in (("bin_semantics missing", no_sem), ("charge sign in the period", charge_period)):
            with self.subTest(case=name):
                code, out = run("--check", "--user-provider", self.user(bad))
                self.assertEqual(code, 2, out)
                self.assertEqual(out["status"], "rejected")

    def test_usine_lists_isotopic_lis(self):
        adapter = json.loads((ROOT / "adapters" / "cr-propagation" / "adapter.json").read_text(encoding="utf-8"))
        usine = next(d for d in adapter["provider"] if d["id"] == "usine")
        self.assertIn("isotopic-lis", usine["wants"])
        self.assertEqual(set(usine["observable_semantics"]), set(usine["observables"]))


if __name__ == "__main__":
    unittest.main()

"""The 0.74.0 removal of the simcal rename's compatibility layer (A46, A47, A50, A51; task card
docs/dev/simulator-calibration/simcal-tasks/id-removal.md; docs/dev/simcal-naming-map.md).

Files written by hep-research 0.69.0 and earlier under the old schema ids (`calibration-*/1`,
`g4sim-calib-eval-state/1`) are no longer read, attested or not: `core.simcal.io.load` refuses an old id at any depth
(exit 2, `simcal.legacy_schema_id_removed`, naming 0.73.x and contracts/migrate_simcal_ids.py --check), the opt-out
HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0 and the attestations named in HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS change nothing,
and the six simcal schemas accept only the new ids. The same files with the new ids are read. The alias package
`core.calibration`, the calib_*.py stubs and g4sim_calib_eval.py are gone (A47). The migration tool stays (A50): the
attestation of legacy-0.69/ (A48) is still its output.

tests/core/data/legacy-0.69/ was made with the 0.69.0 code (main 5b47c577): fixture.json is its
core/calibration/data/toy_detector_design.json, contract.json and plan.json are that fixture's two parts,
result.json, result_contract.json and snapshot_template.json are the inputs r.json, c.json and s.json of the golden case
propagate_g4sim_snapshot (tests/core/data/simcal_p5_identity.json), and ask_tell_state.json was written by the 0.69.0
emulator script (`init --purpose training`) from emulator_fixture.json.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.simcal import io, migrate  # noqa: E402
from contracts.schema import validate  # noqa: E402

LEGACY = ROOT / "tests" / "core" / "data" / "legacy-0.69"
LEGACY_ATTESTATION = ROOT / "tests" / "core" / "data" / "legacy-0.69.attestation.json"
S = ROOT / "skills" / "hep-statistics" / "scripts"
GOLDEN = ROOT / "tests" / "core" / "data" / "simcal_p5_identity.json"
RULE_VARIABLES = ("HEP_RESEARCH_SIMCAL_ATTESTED_ONLY", "HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS")   # 0.73.x only
REMOVED = "simcal.legacy_schema_id_removed: "
STEMS = ("chain", "closure", "contract", "contrib", "data", "deps", "design", "emulator", "fit", "identify", "interval",
         "kernel_check", "likelihood", "propagate", "reweight", "shift", "use", "validate")
STUBS = [(S / f"calib_{s}.py", S / f"simcal_{s}.py") for s in STEMS] + \
    [(ROOT / "adapters" / "geant4" / "assets" / "g4sim_calib_eval.py",
      ROOT / "adapters" / "geant4" / "assets" / "g4sim_simcal_eval.py")]


def clean_env(**extra) -> dict:
    """The caller's environment without the 0.73.x rule variables, plus `extra`."""
    env = {k: v for k, v in os.environ.items() if k not in RULE_VARIABLES}
    env.update(extra)
    return env


# the 0.73.x variables set as a 0.73.x user would have them: they must change nothing
OLD_RULE_ENV = {"HEP_RESEARCH_SIMCAL_ATTESTED_ONLY": "0",
                "HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS": str(LEGACY_ATTESTATION)}


def run(script: Path, *args, cwd=None, timeout=300, env=None):
    res = subprocess.run([sys.executable, "-I", str(script), *map(str, args)], capture_output=True, text=True,
                         timeout=timeout, cwd=cwd, env=clean_env() if env is None else env)
    return res.returncode, res.stdout, res.stderr


def renamed(text: str) -> str:
    """The text with each old id replaced by its new id (what a 0.70.0 writer would have written)."""
    for old_id, new_id in migrate.OLD_TO_NEW_ID.items():
        text = text.replace(f'"{old_id}"', f'"{new_id}"')
    return text


class SchemaIds(unittest.TestCase):
    def test_schemas_accept_only_the_new_id(self):
        for name, f in (("simcal_contract.json", "contract.json"), ("simcal_plan.json", "plan.json"),
                        ("simcal_fixture.json", "fixture.json"), ("simcal_result.json", "result.json"),
                        ("simcal_data_release.json", None), ("simcal_ledger.json", None)):
            schema = json.loads((ROOT / "contracts" / "schemas" / name).read_text())
            new_id = schema["properties"]["schema"]["enum"]
            self.assertEqual(len(new_id), 1, name)
            old_id = migrate.NEW_TO_OLD_ID[new_id[0]]
            if f is None:
                continue
            doc = json.loads((LEGACY / f).read_text())
            self.assertEqual(doc["schema"], old_id, name)
            self.assertFalse([e for e in validate({**doc, "schema": new_id[0]}, name).errors if e.path == "$.schema"])
            self.assertTrue([e for e in validate(doc, name).errors if e.path == "$.schema"], name)  # negative control


class Refusal(unittest.TestCase):
    """io.load (A51), in process: an old id at any depth, matched by pattern."""

    def test_removed_id_at_any_depth(self):
        for old_id in migrate.OLD_TO_NEW_ID:
            self.assertEqual(io.removed_id({"schema": old_id}), ("$", old_id))
        nested = {"schema": "simcal-fixture/1", "contract": {"schema": "calibration-contract/1"}}
        self.assertEqual(io.removed_id(nested), ("$.contract", "calibration-contract/1"))
        self.assertEqual(io.removed_id([{"x": [{"schema": "g4sim-calib-eval-state/1"}]}]),
                         ("$[0].x[0]", "g4sim-calib-eval-state/1"))
        self.assertEqual(io.removed_id({"schema": "calibration-other/1"}), ("$", "calibration-other/1"))  # pattern
        for doc in ({"schema": "simcal-fixture/1"}, {"schema": "calib-map-joint/1"}, {"schema": ["calibration-plan/1"]},
                    {"note": "calibration-plan/1"}, "calibration-plan/1", None, [1, 2],
                    {"schema": "calibration-plan/1\n"}, {"schema": " calibration-plan/1"}):   # review F7: whole value
            self.assertIsNone(io.removed_id(doc), doc)

    def test_load_refuses_with_guidance(self):
        with tempfile.TemporaryDirectory() as work_dir:
            p = Path(work_dir) / "fx.json"
            p.write_text((LEGACY / "fixture.json").read_text())
            with self.assertRaises(io.InputError) as cm:
                io.load(str(p))
            msg = str(cm.exception)
            for part in (REMOVED + "calibration-fixture/1 at $ ", "0.74.0", "hep-research 0.73.x",
                         "contracts/migrate_simcal_ids.py --check"):
                self.assertIn(part, msg)
            p.write_text(renamed((LEGACY / "fixture.json").read_text()))
            self.assertEqual(io.load(str(p))["schema"], "simcal-fixture/1")


class OldFiles(unittest.TestCase):
    """Every script family refuses the 0.69.0 files (exit 2, status rejected, the removal message), with or without
    the 0.73.x variables, and reads the same files with the new ids."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="simcal-removal-"))
        self.addCleanup(shutil.rmtree, self.d)

    def both(self, script, files: dict, *args):
        """Run `script` on the 0.69.0 files (plain, and with the 0.73.x variables) and on the renamed files."""
        out = {}
        for tag, f, env in (("old", lambda t: t, clean_env()), ("old-vars", lambda t: t, clean_env(**OLD_RULE_ENV)),
                            ("new", renamed, clean_env())):
            w = self.d / tag
            w.mkdir()
            for n, src in files.items():
                (w / n).write_text(f((LEGACY / src).read_text()))
            out[tag] = run(S / script, *args, cwd=w, env=env)
        return out

    def assert_refused(self, res, old_id, where="$"):
        rc, out, err = res
        doc = json.loads(out)
        self.assertEqual((rc, doc["status"]), (2, "rejected"), out)
        self.assertIn(f"{REMOVED}{old_id} at {where} ", doc["error"])
        self.assertEqual(err, "")

    def check(self, runs, old_id, where="$"):
        self.assert_refused(runs["old"], old_id, where)
        self.assertEqual(runs["old"], runs["old-vars"])          # the 0.73.x variables change nothing
        rc, out, err = runs["new"]
        self.assertNotIn(REMOVED, out)
        self.assertEqual(err, "")
        return rc, out

    def test_fixture_through_the_chain(self):
        rc, _ = self.check(self.both("simcal_chain.py", {"fx.json": "fixture.json"}, "p4", "--contract", "fx.json"),
                           "calibration-fixture/1")
        self.assertEqual(rc, 0)

    def test_contract_check(self):
        rc, out = self.check(self.both("simcal_contract.py", {"c.json": "contract.json"}, "check", "--contract",
                                       "c.json"), "calibration-contract/1")
        self.assertFalse([e for e in json.loads(out).get("findings", []) if "schema" in json.dumps(e)])

    def test_contract_and_plan(self):
        rc, _ = self.check(self.both("simcal_kernel_check.py", {"c.json": "contract.json", "p.json": "plan.json"}, "p0",
                                     "--contract", "c.json", "--plan", "p.json"), "calibration-contract/1")

    def test_result(self):
        """The golden case propagate_g4sim_snapshot on the 0.69.0 result: refused (A52)."""
        case = json.loads(GOLDEN.read_text())["cases"]["propagate_g4sim_snapshot"]
        files = {"r.json": "result.json", "c.json": "result_contract.json", "s.json": "snapshot_template.json"}
        runs = self.both(case["script"], files, *case["args"])
        self.assertEqual(runs["old"][0], 2)
        self.assertIn(REMOVED, json.loads(runs["old"][1])["error"])
        self.assertEqual(runs["old"], runs["old-vars"])

    def test_ask_tell_state(self):
        st = self.d / "state.json"
        st.write_text((LEGACY / "ask_tell_state.json").read_text())
        self.assert_refused(run(S / "simcal_emulator.py", "ask", "--state", st, "--n", "2"), "calibration-ask-tell/1")
        st.write_text(renamed((LEGACY / "ask_tell_state.json").read_text()))
        rc, out, err = run(S / "simcal_emulator.py", "ask", "--state", st, "--n", "2")
        self.assertEqual((rc, [q["run_id"] for q in json.loads(out)["requests"]], err),
                         (0, ["training-0000", "training-0001"], ""))

    def test_nested_old_id_in_a_new_fixture(self):
        fx = json.loads(renamed((LEGACY / "fixture.json").read_text()))
        fx["plan"]["schema"] = "calibration-plan/1"
        (self.d / "fx.json").write_text(json.dumps(fx))
        self.assert_refused(run(S / "simcal_chain.py", "p4", "--contract", "fx.json", cwd=self.d),
                            "calibration-plan/1", "$.plan")


class ToolData(unittest.TestCase):
    def test_attestation_is_the_tools_output(self):
        """A48, A50: the tool still writes, for legacy-0.69/, the attestation that ships beside it (all 13 old-id
        documents: 7 files and the contract, plan and release nested in each of the 2 fixtures)."""
        with tempfile.TemporaryDirectory() as work_dir:
            att = Path(work_dir) / "att.json"
            res = subprocess.run([sys.executable, "-I", str(ROOT / "contracts" / "migrate_simcal_ids.py"), str(LEGACY),
                                  "--base", str(LEGACY), "--attest", str(att)], capture_output=True, text=True,
                                 timeout=600, env=clean_env())
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            doc = json.loads(LEGACY_ATTESTATION.read_text())
            self.assertEqual(json.loads(att.read_text()), doc)
        self.assertFalse(validate(doc, "simcal_id_attestation.json").errors)
        self.assertEqual(len(doc["documents"]), 13)


class Removed(unittest.TestCase):
    """A47 (0.74.0): the alias package core.calibration, the 18 calib_*.py stubs and g4sim_calib_eval.py are gone;
    the renamed scripts and modules remain."""

    def test_no_stub_files(self):
        self.assertEqual(len(STUBS), 19)
        for stub, script in STUBS:
            self.assertFalse(stub.exists(), stub)               # negative control: a stub left behind
            self.assertTrue(script.is_file(), script)
        self.assertEqual(sorted(p.name for p in S.glob("calib_*.py")), [])

    def test_old_names_are_not_importable(self):
        assets = ROOT / "adapters" / "geant4" / "assets"
        code = ("import sys, importlib\n"
                f"sys.path[:0] = [{str(assets)!r}, {str(ROOT)!r}]\n"
                "import core.simcal.use, g4sim_simcal_eval\n"
                "for name in ('core.calibration', 'core.calibration.use', 'g4sim_calib_eval'):\n"
                "    try:\n"
                "        importlib.import_module(name)\n"
                "        print(name, 'imported')\n"
                "    except ModuleNotFoundError:\n"
                "        print(name, 'missing')\n")
        res = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
        self.assertEqual(res.stdout.split("\n")[:3], ["core.calibration missing", "core.calibration.use missing",
                                                      "g4sim_calib_eval missing"], res.stderr)


if __name__ == "__main__":
    unittest.main()

"""anisotropy.py (M9) connected to the general engine's applicability vocabulary (hep-statistics DOM-1, user decision
A4 #2): tool contract contracts/tool_contracts/anisotropy.json declares the operations exposure and harmonic, and the
script writes their assumption_ledger; its other outputs, warnings, statuses and exit codes are unchanged.

- identity: the 16 fixed cases of anisotropy_cases.py give, at this commit, the exit code, stderr and stdout of
  anisotropy_golden.json (written at FORK bf9f6f7c6 before the edit) once assumption_ledger is removed: exit code
  and stderr byte for byte, stdout as equal JSON with the same key order and floats to 1e-9 relative or 1e-8
  absolute (platform last digits);
  the entry ra-only-status changed once: contracts 3.40.0 made its invalid status word 'illustrative' a valid one, so
  the case uses 'no-such-status', and the list of valid statuses in its message has the two new words;
- declarations: the contract equals the generated table and passes tool_contract.check;
- conditions: each fires on an input outside it (gaussian-limit with few events, exposure-map-given without a map,
  spurious-modulation on an anti-sidereal modulation, field-of-view-model always) and the shared flip-flopping
  condition is recorded for the limit;
- ledger: it reaches result_artifact.py and passes validate_artifact;
- a missing applicability declaration is incomplete (exit 3, JSON), as in sky_anisotropy.py (review SF6).
Not every condition can fire: cl-range and live-time-positive are pre-validated by the existing input checks (an
input outside them is rejected before the ledger is written), so four of the six conditions fire here.
All inputs SYNTHETIC.
"""
import importlib.util
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import anisotropy_cases  # noqa: E402

from core.stats import applicability as ap  # noqa: E402

SCRIPT = ROOT / "skills" / "hep-measurement" / "scripts" / "anisotropy.py"
ENTRY = "skills/hep-measurement/scripts/anisotropy.py"


def run(*args):
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                       timeout=600)
    return p.returncode, json.loads(p.stdout)


def items(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


def unquoted_choices(text):
    """argparse quotes the values of 'invalid choice: ... (choose from ...)' in some Python 3.13 releases only."""
    return re.sub(r"\(choose from [^)]*\)", lambda m: m.group(0).replace("'", ""), text)


def same(case, got, want, where):
    """Equal JSON, keys in the same order; floats agree to 1e-9 relative or 1e-8 absolute, so the last digits that
    differ between platforms (macOS arm64; a CL-50 expected limit of about 1e-9, which is root-finder noise) do not
    count."""
    if isinstance(want, dict):
        case.assertIsInstance(got, dict, where)
        case.assertEqual(list(got), list(want), where)
        for k in want:
            same(case, got[k], want[k], f"{where}.{k}")
    elif isinstance(want, list):
        case.assertIsInstance(got, list, where)
        case.assertEqual(len(got), len(want), where)
        for i, (g, w) in enumerate(zip(got, want)):
            same(case, g, w, f"{where}[{i}]")
    elif isinstance(want, float) and not isinstance(got, bool) and isinstance(got, (int, float)):
        case.assertTrue(math.isclose(got, want, rel_tol=1e-9, abs_tol=1e-8), f"{where}: {got!r} != {want!r}")
    elif isinstance(want, str) and isinstance(got, str):
        case.assertEqual(unquoted_choices(got), unquoted_choices(want), where)
    else:
        case.assertEqual(got, want, where)


class Identity(unittest.TestCase):
    def test_outputs_equal_the_fork_golden_without_the_ledger(self):
        golden = json.loads((HERE / "anisotropy_golden.json").read_text(encoding="utf-8"))
        now = anisotropy_cases.run_cases(SCRIPT)
        self.assertEqual(sorted(now), sorted(golden))
        for name, want in golden.items():
            with self.subTest(case=name):
                got = now[name]
                self.assertEqual(got["exit"], want["exit"])
                same(self, got["stderr"], want["stderr"], "stderr")
                doc = json.loads(got["stdout"])
                had = "assumption_ledger" in json.loads(want["stdout"])
                self.assertFalse(had)
                if doc.get("status") in ("ok", "failed"):
                    self.assertIn("assumption_ledger", doc)
                doc.pop("assumption_ledger", None)
                same(self, doc, json.loads(want["stdout"]), "stdout")


class Conditions(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.dir = Path(self.scratch.name)

    def test_few_events_warn_in_the_ledger_only(self):
        ev = anisotropy_cases._events(self.dir / "few.csv", 40, 9, 0.0, cols=("ra_deg",))
        code, out = run("harmonic", "--events", ev)
        self.assertEqual(code, 0)
        g = items(out)["gaussian-limit"]
        self.assertEqual((g["result"], g["action"]), ("fail", "warned"))
        self.assertEqual(g["evidence"]["threshold"], 100)
        self.assertFalse(any(w.startswith("gaussian-limit") for w in out["warnings"]))  # output unchanged
        e = items(out)["exposure-map-given"]
        self.assertEqual((e["result"], e["action"]), ("fail", "warned"))
        self.assertIn(e["note"], out["warnings"])
        f = items(out)["flip-flopping"]
        self.assertEqual((f["source"], f["result"]), ("shared:flip-flopping", "not-checked"))
        self.assertEqual(items(out)["spurious-modulation"]["result"], "not-checked")

    def test_spurious_modulation_fails_and_the_exposure_model_warns(self):
        ev = anisotropy_cases._events(self.dir / "anti.csv", 3000, 3, 0.0, anti=0.6)
        code, out = run("harmonic", "--events", ev, "--time-column", "t_s", "--spurious-alpha", "0.05")
        self.assertEqual((code, out["status"]), (1, "failed"))
        s = items(out)["spurious-modulation"]
        self.assertEqual(s["result"], "fail")
        self.assertLess(s["evidence"]["anti_sidereal_p"], 0.05)
        cfg = self.dir / "exp.json"
        cfg.write_text(json.dumps({"key": "run", "start_column": "start", "duration_column": "dur",
                                   "live_fraction_column": "live", "lst_at_t0_deg": 0.0, "fov_half_width_deg": 20.0,
                                   "ra_bins": 6}), encoding="utf-8")
        per = self.dir / "p.csv"
        per.write_text("run,start,dur,live\na,0,86164.0905,1\n", encoding="utf-8")
        code, out = run("exposure", "--config", cfg, per)
        self.assertEqual(code, 0)
        self.assertEqual(items(out)["field-of-view-model"]["action"], "warned")
        self.assertEqual(items(out)["live-time-positive"]["result"], "pass")

    def test_ledger_reaches_the_artifact(self):
        ev = anisotropy_cases._events(self.dir / "d.csv", 2000, 5, 0.2)
        code, out = run("harmonic", "--events", ev, "--dec-column", "dec_deg")
        self.assertEqual(code, 0)
        spec = importlib.util.spec_from_file_location(
            "ra_result_artifact", ROOT / "skills" / "hep-statistics" / "scripts" / "result_artifact.py")
        ra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (DOM-1 ledger probe)",
                            coverage_value=None, coverage_n_toys=None, label=["synthetic"], backend=None,
                            poi=["amplitude"], model=None, prior=None, sampler=None, assume_status=None,
                            artifact_id="dom1-ra-ledger", objective="DOM-1", created="2026-12-16")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())


class MissingDeclaration(unittest.TestCase):
    """Review SF6 (user decision 2026-12-17, "Fix (1)"): a missing applicability declaration is incomplete (exit 3)
    with a JSON reason, as in sky_anisotropy.py, never a traceback."""

    def test_missing_declaration_is_incomplete(self):
        import contextlib
        import io
        spec = importlib.util.spec_from_file_location("dom1_anisotropy_m9", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        real = ap.load

        def missing(entry, op):
            raise ap.DeclarationMissing(f"no declaration for {entry} {op}")
        ap.load = missing
        self.addCleanup(setattr, ap, "load", real)
        with tempfile.TemporaryDirectory() as work_dir:
            ev = anisotropy_cases._events(Path(work_dir) / "ev.csv", 200, 3, 0.0, cols=("ra_deg",))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                code = mod.main(["harmonic", "--events", ev])
        out = json.loads(buf.getvalue())
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertEqual(out["incomplete_reasons"], ["applicability-declaration-missing"])
        self.assertNotIn("assumption_ledger", out)


class Declarations(unittest.TestCase):
    def test_contract_equals_the_table(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "anisotropy.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), ["exposure", "harmonic"])
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        self.assertTrue(table["harmonic"]["shared"]["flip-flopping"]["applies"])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


if __name__ == "__main__":
    unittest.main()

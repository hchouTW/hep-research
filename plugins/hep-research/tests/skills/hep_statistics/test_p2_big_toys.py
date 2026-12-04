"""cr-flux-fits P2, lane bigdm (escalation 107): the BIG anchored-toy adapter examples/pbar-dm-search/p2_big_toys.py.
No provider run and no campaign output is read: the pins, the private module, the BIG patch's switches, the face-rule
check (escalations 102, 104, 105) and that it refuses a module with a wrong face rule, and the CLI's refusals.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[3]
EXAMPLE = PLUGIN / "examples" / "pbar-dm-search"
if str(EXAMPLE) not in sys.path:
    sys.path.insert(0, str(EXAMPLE))

try:
    import numpy as np  # noqa: F401
    import scipy  # noqa: F401
    HAVE_DEPS = True
except ImportError:  # pragma: no cover
    HAVE_DEPS = False

if HAVE_DEPS:
    import p2_big_toys as bt  # noqa: E402


@unittest.skipUnless(HAVE_DEPS, "numpy and scipy are needed")
class BigToyAdapter(unittest.TestCase):
    def test_pins_and_private_module(self):
        psf = bt.load_module()
        self.assertEqual(psf.__name__, bt.MODULE_NAME)
        self.assertIsNot(psf, sys.modules.get("p2_slim_fit"))
        self.assertNotIn("xs1b", psf.TOY_SEEDS)                       # nothing BIG before patch
        with mock.patch.dict(bt.PINNED, {"p2_slim_fit.py": "0" * 64}):
            with self.assertRaisesRegex(bt.AdapterError, "not the pinned"):
                bt.load_module()

    def test_toy_seeds_and_constants(self):
        self.assertEqual(bt.TOY_SEEDS_BIG, {"xs1b": 2026120531, "xs2b": 2026120532})
        psf = bt.load_module()
        self.assertFalse(set(bt.TOY_SEEDS_BIG.values()) & set(psf.TOY_SEEDS.values()))
        self.assertEqual(psf.TOY_N, 7500)
        self.assertEqual(bt.BOUNDS_BIG[bt.DOMAIN_SLOT], (0.0, None))
        self.assertEqual(psf.DOMAIN_AT_BOUND_TOL, 1e-6)

    def test_patch_swaps_big_inputs_only_in_the_private_module(self):
        old = os.environ.get("CRFLUX_OUT")
        try:
            with tempfile.TemporaryDirectory() as d:
                os.environ["CRFLUX_OUT"] = d
                psf = bt.patch(bt.load_module(), check_data=False)
                self.assertEqual(psf.SETS["xs1b"], {"linear_model": bt.LINEAR["xs1b"], "records": "stage-a-BIG-xs1"})
                self.assertEqual((psf.PRIOR, psf.F1C_RESULT, psf.DIRECT_TEMPLATES, psf.RECORDS_XS1),
                                 (bt.PRIOR, bt.F1C_RESULT, bt.TEMPLATES, "stage-a-BIG-xs1"))
                self.assertEqual(psf.TOY_SEEDS["xs2b"], 2026120532)
                self.assertEqual(psf.TOY_SEEDS["xs1d"], 2026120521)
                import p2_fit_driver as drv
                self.assertTrue(issubclass(psf.drv.P2FitDriver, drv.P2FitDriver))
                self.assertIs(psf.drv._face_test, drv._face_test)
                if "p2_slim_fit" in sys.modules:
                    self.assertNotIn("xs1b", sys.modules["p2_slim_fit"].SETS)
        finally:
            if old is None:
                os.environ.pop("CRFLUX_OUT", None)
            else:
                os.environ["CRFLUX_OUT"] = old

    def test_face_rule_check_passes_on_the_pinned_code(self):
        checks = bt.face_rule_check(bt.load_module())
        self.assertTrue(all(checks.values()))
        self.assertEqual(len(checks), 14)

    # the check must fail on a wrong face rule
    def test_refuses_domain_bound_counted_as_face(self):
        psf = bt.load_module()
        psf.anchored_face_bounds = lambda bounds, slot: bounds               # pre-escalation-105: bound = face
        with self.assertRaisesRegex(bt.AdapterError, "e105"):
            bt.face_rule_check(psf)

    def test_refuses_every_bound_dropped(self):
        psf = bt.load_module()
        psf.anchored_face_bounds = lambda bounds, slot: [(None, None)] * len(bounds)   # every bound dropped
        with self.assertRaisesRegex(bt.AdapterError, "e105"):
            bt.face_rule_check(psf)

    def test_refuses_phi_nu_bounds_not_faces(self):
        psf = bt.load_module()
        real = psf.drv

        class Shim:                                   # a face test that sees only one-sided bounds
            @staticmethod
            def _face_test(bounds):
                one = [(b[0], b[1]) if (b[0] is None) != (b[1] is None) else (None, None) for b in bounds]
                return real._face_test(one)

            def __getattr__(self, n):
                return getattr(real, n)
        psf.drv = Shim()
        with self.assertRaisesRegex(bt.AdapterError, "phi face"):
            bt.face_rule_check(psf)

    def test_refuses_missing_n_domain_bound(self):
        psf = bt.load_module()
        psf._at_domain_bound = lambda theta, slot: False
        with self.assertRaisesRegex(bt.AdapterError, "n_domain_bound"):
            bt.face_rule_check(psf)

    def test_refuses_uncovered_hypothesis_not_a_face(self):
        psf = bt.load_module()
        orig = psf._anchored_toy_stat

        def no_uncovered_face(inp, ctx, draw, aux, bounds):
            inp = dict(inp, r_acc_0=float("inf"))                           # coverage ignored
            return orig(inp, ctx, draw, aux, bounds)
        psf._anchored_toy_stat = no_uncovered_face
        with self.assertRaisesRegex(bt.AdapterError, "e102"):
            bt.face_rule_check(psf)

    def test_refuses_s_up_coverage_rule(self):
        psf = bt.load_module()
        orig = psf.observed_bbnfw_rows

        def needs_ok(rows, masses):
            if any(r.get("status") != "ok" for r in rows):
                raise ValueError("s_up not covered")
            return orig(rows, masses)
        psf.observed_bbnfw_rows = needs_ok
        with self.assertRaisesRegex(bt.AdapterError, "e104"):
            bt.face_rule_check(psf)

    def test_big_inputs_refuses_other_sets_and_bounds(self):
        f = NS(theta_names=lambda: ["a", "b", "delta_gamma_inj", "c", "d", "phi", "nu"],
               domain_index={"delta_gamma_inj": 2}, bounds=list(bt.BOUNDS_BIG))
        inp = {"set": "xs1d", "f": f, "null_doc": {"family": "SLIM"}}
        psf = NS(anchored_toy_inputs=lambda *_a: inp)
        with self.assertRaisesRegex(bt.AdapterError, "BIG sets"):
            bt.big_inputs(psf, "x", "h")
        inp["set"] = "xs1b"
        with self.assertRaisesRegex(bt.AdapterError, "not a BIG null"):
            bt.big_inputs(psf, "x", "h")
        inp["null_doc"]["family"] = "BIG"
        self.assertIs(bt.big_inputs(psf, "x", "h"), inp)
        f.bounds = list(bt.BOUNDS_BIG[:5]) + [(0.2, 1.3), (-10.0, 10.0)]
        with self.assertRaisesRegex(bt.AdapterError, "bounds"):
            bt.big_inputs(psf, "x", "h")
        f.bounds, f.domain_index = list(bt.BOUNDS_BIG), {}
        with self.assertRaisesRegex(bt.AdapterError, "domain slot"):
            bt.big_inputs(psf, "x", "h")

    def run_main(self, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = bt.main(argv)
        return code, json.loads(buf.getvalue())

    def test_cli_refusals(self):
        base = ["anchored-toys", "--manifest-sha256", "0" * 64, "--seed", "2026120531", "--n-planned", "7500",
                "--start", "0", "--stop", "1"]
        old_cwd = os.getcwd()
        try:
            with tempfile.TemporaryDirectory() as d:
                os.chdir(d)
                code, out = self.run_main(base)
                self.assertEqual((code, out["status"]), (2, "failed"))
                self.assertIn("--from-campaign", out["error"])
                code, out = self.run_main(base + ["--from-campaign", "--inputs", d])
                self.assertEqual(code, 2)
                self.assertIn("refused", out["error"])
                code, out = self.run_main(base + ["--from-campaign"])
                self.assertEqual(code, 2)
                self.assertIn("not inside <campaign>/outputs/", out["error"])
                self.assertEqual(sorted(p.name for p in Path(d).iterdir()), [])
        finally:
            os.chdir(old_cwd)

    def test_selftest_cli(self):
        code, out = self.run_main(["selftest"])
        self.assertEqual((code, out["status"]), (0, "ok"))


if __name__ == "__main__":
    unittest.main()

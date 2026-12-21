"""core/simcal/engine.py, the simulator-inference engine (hep-statistics R3a): oracles (exact polynomial recovery,
the quadratic EDM), coverage (GLS chi2 with and without the emulator error component, P10), negative benchmarks
(dimension, design size, outside the box, above tolerance), ledger and label through the CLI `check`, and the
structure (simcal scripts reach the components through the engine; propagation_fit.py's response models are thin
subclasses of the engine's). Synthetic simulators only."""
import ast
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:  # pragma: no cover
    np = None

from core.simcal import engine  # noqa: E402

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENGINE = ROOT / "core" / "simcal" / "engine.py"


def _target(nb, sigma=0.1):
    return engine.Target("t", np.zeros(nb), np.full(nb, sigma), np.diag(np.full(nb, sigma) ** 2))


def _quadratic_sim(t):
    """A signed degree-2 polynomial in t per bin (3 bins, one channel)."""
    t = np.asarray(t, float)
    e = np.array([0.5, 1.0, 1.5])
    v = 0.2 - 0.7 * t[0] * e + 0.3 * t[0] ** 2 + (0.4 * t[1] * t[0] - 0.1 * t[1] ** 2 * e if len(t) > 1 else 0.0)
    return {"t": np.atleast_2d(v)}


def run_cli(doc, *extra):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "in.json"
        p.write_text(json.dumps(doc))
        res = subprocess.run([sys.executable, "-I", "-B", str(ENGINE), "check", "--input", str(p), *extra],
                             capture_output=True, text=True, timeout=120, cwd=d)
    return res.returncode, json.loads(res.stdout), res.stderr


def table_doc(n_design=24, n_held=8, degree=2, shift=0.0, seed=3):
    rng = np.random.default_rng(seed)
    lo, hi = [-1.0, 0.0], [1.0, 2.0]
    pts = rng.uniform(lo, hi, (n_design + n_held, 2))
    rows = [{"t": list(map(float, t)), "y": [float(x) for x in _quadratic_sim(t)["t"][0]]} for t in pts]
    for r in rows[n_design:]:
        r["y"] = [y + shift for y in r["y"]]
    return {"box": {"lo": lo, "hi": hi}, "degree": degree, "sigma": [0.1, 0.1, 0.1],
            "design": rows[:n_design], "held_out": rows[n_design:]}


@unittest.skipIf(np is None, "the engine's response models need NumPy and SciPy")
class EngineOracles(unittest.TestCase):
    def test_total_degree_recovers_a_polynomial_exactly(self):
        rm = engine.TotalDegreeChebyshevResponse(_quadratic_sim, [_target(3)], [-1, 0], [1, 2], 2, 20, seed=4)
        self.assertEqual(len(rm.terms), 6)
        self.assertFalse(rm.logged["t"])
        val = rm.validate(25, 1e-9, seed=8)
        self.assertTrue(val["passed"], val)
        self.assertLess(val["max_error_over_sigma"], 1e-9)

    def test_tensor_recovers_a_quadratic_exactly_and_logs_a_positive_exponential(self):
        rm = engine.TensorChebyshevResponse(_quadratic_sim, [_target(3)], [-1, 0], [1, 2], 3)
        self.assertLess(rm.validate(20, 1e-9, seed=2)["max_error_over_sigma"], 1e-9)
        sim = lambda t: {"t": np.exp(0.5 * np.asarray(t)[0] * np.array([[1.0, 2.0, 3.0]]))}  # noqa: E731
        rm = engine.TensorChebyshevResponse(sim, [_target(3)], [-1], [1], 2)
        self.assertTrue(rm.logged["t"])   # ln of an exponential is linear: exact with 2 nodes
        self.assertLess(rm.validate(10, 1e-9, seed=2)["max_error_over_sigma"], 1e-9)

    def test_from_table_equals_the_sobol_fit_on_the_same_points(self):
        from scipy.stats import qmc
        rm = engine.TotalDegreeChebyshevResponse(_quadratic_sim, [_target(3)], [-1, 0], [1, 2], 2, 16, seed=9)
        u = 2.0 * qmc.Sobol(2, scramble=True, seed=9).random(16) - 1.0
        t = np.array([rm._t(r) for r in u])
        tab = engine.TotalDegreeChebyshevResponse.from_table([_target(3)], [-1, 0], [1, 2], 2, t,
                                                             {"t": [_quadratic_sim(x)["t"] for x in t]})
        for x in ([0.3, 1.2], [-0.9, 0.1]):
            np.testing.assert_allclose(tab.components(x)["t"], rm.components(x)["t"], rtol=0, atol=1e-12)

    def test_quadratic_edm_oracle(self):
        b, A = np.array([0.4, -0.2]), np.array([[2.0, 0.5], [0.5, 1.0]])
        U = np.random.default_rng(1).uniform(-1, 1, (12, 2))
        y = 3.0 + U @ b + 0.5 * np.einsum("ij,jk,ik->i", U, A, U)
        beta, *_ = np.linalg.lstsq(engine.quadratic_features(U), y, rcond=None)
        b2, A2 = engine.quadratic_parts(beta, 2)
        np.testing.assert_allclose(b2, b, atol=1e-12)
        np.testing.assert_allclose(A2, A, atol=1e-12)
        self.assertAlmostEqual(engine.quadratic_edm(beta, 2), float(b @ np.linalg.solve(A, b) / 4.0), places=12)


@unittest.skipIf(np is None, "the engine's response models need NumPy and SciPy")
class EmulatorErrorCoverage(unittest.TestCase):
    """P10: the emulator must not be treated as exact. Without its error component a biased emulator makes the GLS chi2
    test reject far above its level; with the component (estimated out of sample: t0 is not a validation point) the
    test is conservative (rejection at most the nominal level). It is not a calibration test."""

    def test_error_component_restores_chi2_coverage(self):
        from scipy.stats import chi2
        sim = lambda t: {"t": np.atleast_2d(np.sin(2.0 * np.asarray(t)[0] + np.linspace(0, 1, 5)))}  # noqa: E731
        tgt = _target(5, sigma=0.02)
        rm = engine.TotalDegreeChebyshevResponse(sim, [tgt], [-1], [1], 2, 12, seed=5)
        t0 = np.array([0.37])
        grid = [np.array([x]) for x in np.linspace(-1, 1, 41)]    # held-out points; t0 = 0.37 is not one of them
        self.assertFalse(any(abs(float(x[0]) - 0.37) < 1e-6 for x in grid))
        rm.validate_table(grid, {"t": [sim(x)["t"] for x in grid]}, 1.0)
        bias = rm.components(t0)["t"][0] - sim(t0)["t"][0]
        self.assertTrue(np.all(rm.error["t"] >= np.abs(bias)))    # out of sample: the component covers the bias at t0
        self.assertGreater(float(np.max(np.abs(bias) / tgt.sigma)), 1.0)   # the bias matters at this sigma
        rng = np.random.default_rng(11)
        crit = chi2.ppf(0.95, 5)
        cov_plain, cov_err = tgt.cov, rm.covariance_with_error()["t"]
        np.testing.assert_allclose(np.linalg.cholesky(cov_err), rm.chol_with_error()["t"])
        n, rej_plain, rej_err = 2000, 0, 0
        pred = rm.components(t0)["t"][0]
        for _ in range(n):
            y = sim(t0)["t"][0] + rng.normal(0, 0.02, 5)
            r = y - pred
            rej_plain += r @ np.linalg.solve(cov_plain, r) > crit
            rej_err += r @ np.linalg.solve(cov_err, r) > crit
        self.assertGreater(rej_plain / n, 0.5)
        self.assertLessEqual(rej_err / n, 0.05 + 3 * (0.05 * 0.95 / n) ** 0.5)


@unittest.skipIf(np is None, "the engine's response models need NumPy and SciPy")
class EngineNegatives(unittest.TestCase):
    def test_dimension_and_design_size(self):
        with self.assertRaises(engine.EngineError) as cm:
            engine.TensorChebyshevResponse(_quadratic_sim, [_target(3)], [0] * 4, [1] * 4, 3)
        self.assertEqual(cm.exception.code, "response-model-dimension")
        with self.assertRaises(engine.EngineError) as cm:
            engine.TotalDegreeChebyshevResponse(_quadratic_sim, [_target(3)], [-1, 0], [1, 2], 2, 11, seed=1)
        self.assertEqual(cm.exception.code, "response-model-design-size")
        with self.assertRaises(engine.EngineError):
            engine.TotalDegreeChebyshevResponse(_quadratic_sim, [_target(3)], [0] * 7, [1] * 7, 1, 100, seed=1)

    def test_cli_rejects_and_refuses(self):
        code, out, _ = run_cli(table_doc(n_design=11))
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("design points", out["error"])
        code, out, _ = run_cli(table_doc(n_held=0))
        self.assertEqual((code, out["status"]), (2, "rejected"))
        doc = table_doc()
        doc["held_out"][0]["t"] = [1.5, 1.0]
        code, out, _ = run_cli(doc)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("outside the box", out["error"])
        code, out, _ = run_cli(table_doc(shift=0.05))   # 0.5 sigma off at the held-out points
        self.assertEqual((code, out["status"]), (1, "refused"))
        item = next(i for i in out["assumption_ledger"] if i["name"] == "response-within-tolerance")
        self.assertEqual((item["result"], item["action"]), ("fail", "none"))
        self.assertAlmostEqual(out["max_error_over_sigma"], 0.5, places=6)
        for bad in ({"box": {"lo": [0], "hi": [1]}}, {**table_doc(), "degree": 0}, {**table_doc(), "extra": 1},
                    {**table_doc(), "sigma": [0.1, 0.0, 0.1]}):
            code, out, _ = run_cli(bad)
            self.assertEqual((code, out["status"]), (2, "rejected"), bad)


@unittest.skipIf(np is None, "the engine's response models need NumPy and SciPy")
class EngineLedgerAndLabel(unittest.TestCase):
    def test_ok_run_records_every_condition_and_the_label(self):
        code, out, err = run_cli(table_doc())
        self.assertEqual(code, 0, err)
        self.assertEqual((out["status"], out["label"]), ("ok", "[General method]"))
        self.assertEqual([i["name"] for i in out["assumption_ledger"]],
                         ["design-size", "held-out-points", "inside-box", "held-out-fraction",
                          "response-within-tolerance"])
        self.assertTrue(all(i["result"] == "pass" for i in out["assumption_ledger"]))
        self.assertEqual(len(out["error_component"]), 3)
        self.assertEqual(out["response_model"]["kind"], "total-degree polynomial")
        self.assertIn("P10", out["covariance_rule"])

    def test_low_held_out_fraction_warns_and_override_is_recorded(self):
        code, out, _ = run_cli(table_doc(n_design=40, n_held=4))
        self.assertEqual((code, out["status"]), (0, "ok"))
        item = next(i for i in out["assumption_ledger"] if i["name"] == "held-out-fraction")
        self.assertEqual(item["action"], "warned")
        self.assertTrue(out["warnings"])
        with tempfile.TemporaryDirectory() as d:
            appl = Path(d) / "appl.json"
            appl.write_text(json.dumps({"overrides": [{"condition": "response-within-tolerance", "value": 0.6,
                                                       "justification": "test"}]}))
            code, out, _ = run_cli(table_doc(shift=0.05), "--applicability", str(appl))
        self.assertEqual((code, out["status"]), (0, "ok"))
        item = next(i for i in out["assumption_ledger"] if i["name"] == "response-within-tolerance")
        self.assertEqual(item["override"], {"kind": "threshold", "default": 0.02, "value": 0.6, "justification": "test"})
        self.assertEqual(item["result"], "pass")    # 0.5 sigma is within the overridden threshold 0.6
        self.assertEqual(out["tolerance_sigma"], 0.6)


class EngineStructure(unittest.TestCase):
    COMPONENTS = set(engine.COMPONENTS)

    def test_components_are_the_simcal_modules(self):
        if np is None:
            self.skipTest("core/simcal components need NumPy and SciPy")
        import core.simulator_inference.fit as fit_mod
        self.assertIs(engine.fit, fit_mod)
        for name in engine.COMPONENTS:
            pkg = "core.simulator_inference" if name in ("likelihood", "fit", "closure") else "core.simcal"  # FUP4-R3B
            self.assertEqual(getattr(engine, name).__name__, f"{pkg}.{name}")
        with self.assertRaises(AttributeError):
            engine.not_a_component  # noqa: B018

    def test_simcal_scripts_import_components_through_the_engine(self):
        users = set()
        for path in sorted(SCRIPTS.glob("simcal_*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.module == "core.simcal":
                    direct = {a.name for a in node.names} & self.COMPONENTS
                    self.assertFalse(direct, f"{path.name} imports {sorted(direct)} past the engine")
                if isinstance(node, ast.ImportFrom) and node.module == "core.simulator_inference.engine":  # R3b
                    users.add(path.name)
        self.assertGreaterEqual(len(users), 11)

    def test_catalogue_and_help_without_numpy(self):
        self.assertEqual(set(engine.RESPONSE_MODELS), {"kriging", "tensor-chebyshev", "total-degree-chebyshev",
                                                       "direct", "quadratic-response-surface", "emulator-pbar"})
        self.assertTrue(all(e["error_entry"] for e in engine.RESPONSE_MODELS.values()))
        code = ("import sys, runpy; sys.modules['numpy'] = None; sys.argv = ['engine.py', '--help']; "
                f"runpy.run_path({str(ENGINE)!r}, run_name='__main__')")
        res = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr[-400:])
        self.assertIn("check", res.stdout)

    @unittest.skipIf(np is None, "propagation_fit.py needs NumPy and SciPy")
    def test_propagation_fit_response_models_are_engine_subclasses(self):
        spec = importlib.util.spec_from_file_location("pf_r3a", SCRIPTS / "propagation_fit.py")
        pf = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pf)
        self.assertTrue(issubclass(pf.ResponseModel, engine.TensorChebyshevResponse))
        self.assertTrue(issubclass(pf.PolynomialResponseModel, engine.TotalDegreeChebyshevResponse))
        self.assertTrue(issubclass(pf.ProviderResponse, engine.DirectResponse))
        self.assertIs(pf._rs_edm, engine.quadratic_edm)
        ds = SimpleNamespace(name="t", y=np.zeros(3), sigma=np.full(3, 0.1), cov=np.eye(3) * 0.01)
        model = SimpleNamespace(datasets=[ds], ev=SimpleNamespace(components=_quadratic_sim),
                                values=lambda names, scales, t, fixed: np.asarray(t, float))
        rm = pf.PolynomialResponseModel(model, ["a", "b"], ["lin", "lin"], [-1, 0], [1, 2], {}, 2, 20, 4)
        ref = engine.TotalDegreeChebyshevResponse(_quadratic_sim, [ds], [-1, 0], [1, 2], 2, 20, seed=4)
        for x in ([0.2, 0.5], [-0.7, 1.9]):
            self.assertEqual(rm.components(x)["t"].tobytes(), ref.components(x)["t"].tobytes())
        self.assertEqual(rm.record()["kind"], "total-degree polynomial")
        with self.assertRaises(pf.FitRefused):
            pf.ResponseModel(model, list("abcd"), ["lin"] * 4, [0] * 4, [1] * 4, {}, 3)
        with self.assertRaises(pf.FitInputError):
            pf.PolynomialResponseModel(model, ["a", "b"], ["lin", "lin"], [-1, 0], [1, 2], {}, 2, 11, 4)
        prov = pf.ProviderResponse(model, ["a", "b"], ["lin", "lin"], [-1, 0], [1, 2], {})
        self.assertEqual(prov.validate(3, 0.02, 1)["note"], "no response model: the provider itself is evaluated")
        self.assertEqual(prov.record()["kind"], "provider (no response model)")


if __name__ == "__main__":
    unittest.main()

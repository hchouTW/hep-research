"""Fast-tier checks of the T2-F5 fit-coverage studies (hep-statistics T2-F5; Part B section 7.1, A9.6 fast tier).
These tests never claim the coverage criterion: it is judged by the preregistered Slurm studies
docs/dev/hep-statistics-plan/studies/T2-F5/{covfit,tail}_coverage (development records).
- Oracle: covariance_fit.py fit with a known covariance and a linear model returns the closed-form GLS estimate,
  the errors sqrt(diag((X' C^-1 X)^-1)) and chi2 = r' C^-1 r at the estimate (the plain fit, and the bounded
  datasets mode off its bound); at its bound the slope is the bound, its error is null and the intercept is the GLS
  estimate with the slope fixed. For a linear-Gaussian model these make the per-parameter and joint 68.27% coverage
  exact, so the study's linear configurations test the tool's numbers, not an approximation.
- The preregistrations: toy counts follow the CMB-2 rule, items = toys x configurations, bounded_line's derived
  numbers equal setup(), and their seed bases equal no seed base of any other studies/**/*.prereg.json in the tree.
- The study scripts at small N with smoke seeds outside both study streams (202661901 and 202661911, not
  202661201-202661203 or 202661301-202661303, nor the replaced 202661001-202661003 or 202661101-202661103): every key in every chunk, two partial runs sum to the one-run counts,
  and the verdict of an incomplete run is inconclusive.
"""
import contextlib
import copy
import importlib.util
import io
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

STUDIES = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies"
OWN = STUDIES / "T2-F5"
SMOKE_COVFIT, SMOKE_TAIL = 202661901, 202661911


def load(name):
    sys.path.insert(0, str(OWN))
    spec = importlib.util.spec_from_file_location(f"t2f5_{name}", OWN / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# the study scripts and the preregistrations they run (the first preregs, seeds 202661001/101, were replaced before
# any run by covfit_coverage2 and tail_coverage2: incomplete pilot disclosure, orchestrator ruling 2026-12-13)
PREREG = {"covfit_coverage": "covfit_coverage2", "tail_coverage": "tail_coverage2"}


def prereg(name):
    return json.loads((OWN / f"{PREREG[name]}.prereg.json").read_text(encoding="utf-8"))


def run_covariance_fit(tool, doc):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "in.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = tool.main(["fit", "--input", str(path)])
    return code, json.loads(buf.getvalue())


def gls(x, cov, y):
    X = np.column_stack([np.ones(len(x)), x])
    cinv = np.linalg.inv(cov)
    v = np.linalg.inv(X.T @ cinv @ X)
    theta = v @ X.T @ cinv @ y
    r = y - X @ theta
    return theta, np.sqrt(np.diag(v)), float(r @ cinv @ r)


@unittest.skipUnless(HAVE and OWN.is_dir(), "NumPy and the development records are needed")
class LinearOracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.common = load("fit_coverage_common")
        cls.study = load("covfit_coverage")
        cls.tool = cls.common.load_tool("covariance_fit")
        cls.confs = {c["name"]: c for c in prereg("covfit_coverage")["configurations"]}

    def test_plain_fit_is_the_closed_form_gls(self):
        c = self.confs["linear_known"]
        d = self.study.setup(c)
        rng = random.Random(202661921)
        for _ in range(10):
            y = d["mu"] + d["chol"] @ np.array([rng.gauss(0.0, 1.0) for _ in range(c["n"])])
            code, out = run_covariance_fit(self.tool, self.study.tool_input(c, d, y))
            self.assertEqual(code, 0, out)
            theta, err, chi2 = gls(d["x"], d["cov"], y)
            np.testing.assert_allclose(out["theta"], theta, rtol=0, atol=1e-6)
            np.testing.assert_allclose(out["theta_errors"], err, rtol=1e-4)
            self.assertAlmostEqual(out["chi2"], chi2, delta=1e-6 * max(1.0, chi2))

    def test_bounded_fit_off_and_on_its_bound(self):
        c = self.confs["bounded_line"]
        d = self.study.setup(c)
        self.assertLess(abs(d["fisher_offdiagonal"]), 1e-10)
        theta_true = np.asarray(c["theta_true"])
        for slope_pull in (0.0, 0.8, -3.0):    # off, off, on the bound (bound at -1.6 sigma)
            with self.subTest(slope_pull=slope_pull):
                y = d["mu"] + slope_pull * d["sigma_slope"] * d["x"] + 0.3 * d["chol"] @ np.linspace(-1, 1, c["n"])
                code, out = run_covariance_fit(self.tool, self.study.tool_input(c, d, y))
                self.assertEqual(code, 0, out)
                theta, err, chi2 = gls(d["x"], d["cov"], y)
                if theta[1] > d["bound"]:
                    self.assertEqual(out["at_bound"], [])
                    np.testing.assert_allclose(out["theta"], theta, atol=1e-6)
                    np.testing.assert_allclose(out["theta_errors"], err, rtol=1e-4)
                    self.assertAlmostEqual(out["chi2"], chi2, delta=1e-6)
                else:
                    self.assertEqual(out["at_bound"], [1])
                    self.assertAlmostEqual(out["theta"][1], d["bound"], delta=1e-9)
                    self.assertIsNone(out["theta_errors"][1])
                    w = np.linalg.solve(d["cov"], np.ones(c["n"]))
                    a_fixed = float(w @ (y - d["bound"] * d["x"])) / float(w.sum())
                    self.assertAlmostEqual(out["theta"][0], a_fixed, delta=1e-6)
                    self.assertAlmostEqual(out["theta_errors"][0], err[0], delta=1e-4 * err[0])
                self.assertGreater(theta_true[1], d["bound"])


@unittest.skipUnless(HAVE and OWN.is_dir(), "NumPy and the development records are needed")
class Preregistrations(unittest.TestCase):
    def test_toy_counts_and_derived_numbers(self):
        common, study = load("fit_coverage_common"), load("covfit_coverage")
        cov, tail = prereg("covfit_coverage"), prereg("tail_coverage")
        self.assertEqual(common.toy_count(cov["m"], cov["cl"]), cov["required_toys"])
        self.assertGreaterEqual(cov["toys_per_configuration"], cov["required_toys"])
        self.assertEqual(cov["items"], cov["toys_per_configuration"] * len(cov["configurations"]))
        self.assertEqual(cov["m"], 3 * len(cov["configurations"]))
        for cl in tail["cls"]:
            self.assertEqual(common.toy_count(tail["m"], cl), tail["required_toys"][str(cl)])
        self.assertEqual(tail["items"], tail["toys_per_configuration"] * len(tail["configurations"]))
        self.assertEqual(tail["m"], len(tail["cls"]) * len(tail["configurations"]))
        self.assertEqual(tail["toys_per_configuration"] % tail["chunk_size"], 0)   # a chunk stays in one configuration
        bounded = next(c for c in cov["configurations"] if c["kind"] == "bounded")
        d = study.setup(bounded)
        self.assertAlmostEqual(d["sigma_slope"], bounded["derived"]["sigma_slope"], places=12)
        self.assertAlmostEqual(d["bound"], bounded["derived"]["slope_lower_bound"], places=12)

    def test_seed_bases_are_disjoint_from_every_other_study(self):
        own = {prereg("covfit_coverage")["seed"] + k for k in range(3)} | \
              {prereg("tail_coverage")["seed"] + k for k in range(3)}
        self.assertTrue(own.isdisjoint({SMOKE_COVFIT + k for k in range(3)} | {SMOKE_TAIL + k for k in range(3)}))

        def ints(node, key=""):
            if isinstance(node, dict):
                for k, v in node.items():
                    yield from ints(v, k)
            elif isinstance(node, list):
                for v in node:
                    yield from ints(v, key)
            elif isinstance(node, int) and not isinstance(node, bool) and "seed" in key.lower():
                yield node
        others = set()
        for path in STUDIES.glob("**/*.prereg.json"):
            if path.stem not in {f"{v}.prereg" for v in PREREG.values()}:   # the replaced T2-F5 preregs included
                others |= set(ints(json.loads(path.read_text(encoding="utf-8"))))
        self.assertTrue(own.isdisjoint(others), sorted(own & others))


@unittest.skipUnless(HAVE and OWN.is_dir(), "NumPy and the development records are needed")
class StudyHarness(unittest.TestCase):
    def check(self, name, smoke_seed, per, configurations=None):
        study = load(name)
        p = copy.deepcopy(prereg(name))
        if configurations is not None:
            p["configurations"] = [c for c in p["configurations"] if c["name"] in configurations]
        p.update(seed=smoke_seed, toys_per_configuration=per, items=per * len(p["configurations"]))
        whole = study.run(p, 0, p["items"])
        keys = set(study.keys_for(p["configurations"] if name == "covfit_coverage" else p))
        self.assertEqual(set(whole), keys)
        cut = per + 1
        first, second = study.run(p, 0, cut), study.run(p, cut, p["items"])
        self.assertEqual(set(first), keys)
        self.assertEqual({k: first[k] + second[k] for k in keys}, whole)
        for c in p["configurations"]:
            self.assertEqual(whole[f"{c['name']}_toys"], per)
        res = study.verdict(prereg(name), whole)   # the real toy counts are not reached
        self.assertEqual(res["verdict"], "inconclusive")
        self.assertEqual(len(res["rows"]), prereg(name)["m"])

    def test_covfit_study_at_small_n(self):
        self.check("covfit_coverage", SMOKE_COVFIT, 3)

    def test_tail_study_at_small_n(self):
        self.check("tail_coverage", SMOKE_TAIL, 2, configurations=("exp_exp", "pow_pow"))

    def test_plugin_is_the_power_law(self):
        plugin = load("power_law_plugin")
        x = np.array([1.0, 10.0, 100.0])
        np.testing.assert_allclose(plugin.predict(np.array([np.log(1000.0), 2.7]), x), 1000.0 * x ** -2.7, rtol=1e-12)


if __name__ == "__main__":
    unittest.main()

"""INF-3: readers of saved external-sampler outputs (core/stats/sampler_formats.py) on SYNTHETIC files in the
documented layouts, plus one real-package test per format that skips when the package is not installed (as the
ArviZ oracle test of bayes_diagnostics.py does). User decision 2026-12-08: no new dependency packages."""
import importlib.util
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import sampler_formats as sf  # noqa: E402


def have(mod):
    return importlib.util.find_spec(mod) is not None


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.d = Path(self.scratch.name)
        self.rng = np.random.default_rng(1)

    def tearDown(self):
        self.scratch.cleanup()

    def test_emcee_layout(self):
        arr = self.rng.normal(size=(500, 8, 2))          # (steps, walkers, d)
        np.save(self.d / "chain.npy", arr)
        chains, flags = sf.read_emcee(self.d / "chain.npy", ["a", "b"], discard=100)
        self.assertEqual(chains["a"].shape, (8, 400))
        np.testing.assert_array_equal(chains["b"][3], arr[100:, 3, 1])
        self.assertIn("not independent", flags[0])
        with self.assertRaises(sf.FormatError):
            sf.read_emcee(self.d / "chain.npy", ["a"])
        with self.assertRaises(sf.FormatError):
            sf.read_emcee(self.d / "chain.npy", discard=500)

    def test_arviz_layout_with_divergences_and_vector_variables(self):
        div = np.zeros((4, 300), bool)
        div[1, 7] = div[2, 9] = True
        np.savez(self.d / "post.npz", mu=self.rng.normal(size=(4, 300)), theta=self.rng.normal(size=(4, 300, 2)),
                 diverging=div)
        chains, n_div, flags = sf.read_arviz_arrays(self.d / "post.npz")
        self.assertEqual(sorted(chains), ["mu", "theta[0]", "theta[1]"])
        self.assertEqual(n_div, 2)
        self.assertEqual(flags, [])
        np.savez(self.d / "nodiv.npz", mu=self.rng.normal(size=(4, 300)))
        self.assertIsNone(sf.read_arviz_arrays(self.d / "nodiv.npz")[1])

    def test_pickled_object_arrays_are_refused(self):
        np.save(self.d / "obj.npy", np.array([{"a": 1}], dtype=object), allow_pickle=True)
        with self.assertRaises(sf.FormatError):
            sf.read_emcee(self.d / "obj.npy")

    def test_dynesty_layout(self):
        n = 1000
        samples = self.rng.normal(size=(n, 1))
        logwt = np.log(np.full(n, 1.0 / n)) - 3.0
        np.savez(self.d / "dy.npz", logz=np.linspace(-10, -3.0, 50), logzerr=np.full(50, 0.12), samples=samples,
                 logwt=logwt)
        r = sf.read_dynesty_results(self.d / "dy.npz", ["x"])
        self.assertEqual((r["ln_z"], r["ln_z_error"]), (-3.0, 0.12))
        self.assertAlmostEqual(float(r["weights"].sum()), 1.0)
        s = sf.weighted_summary(r, (0.5,))
        self.assertAlmostEqual(s["parameters"]["x"]["0.5"], float(np.median(samples)), delta=0.01)
        np.savez(self.d / "bad.npz", logz=[-1.0], samples=samples)
        with self.assertRaises(sf.FormatError):
            sf.read_dynesty_results(self.d / "bad.npz")

    def test_ultranest_layout(self):
        (self.d / "run" / "info").mkdir(parents=True)
        (self.d / "run" / "chains").mkdir()
        (self.d / "run" / "info" / "results.json").write_text(json.dumps({"logz": -4.2, "logzerr": 0.08,
                                                                          "paramnames": ["a", "b"]}))
        rows = self.rng.normal(size=(200, 2))
        (self.d / "run" / "chains" / "equal_weighted_post.txt").write_text(
            "a b\n" + "\n".join(f"{x} {y}" for x, y in rows) + "\n")
        r = sf.read_ultranest_dir(self.d / "run")
        self.assertEqual((r["ln_z"], r["names"]), (-4.2, ["a", "b"]))
        self.assertEqual(r["samples"].shape, (200, 2))
        (self.d / "run" / "info" / "results.json").write_text(json.dumps({"logz": "x"}))
        with self.assertRaises(sf.FormatError):
            sf.read_ultranest_dir(self.d / "run")


@unittest.skipUnless(have("emcee"), "emcee not installed: the reader is not checked against the package")
class RealEmcee(unittest.TestCase):
    def test_get_chain_round_trip(self):
        import emcee
        rng = np.random.default_rng(2)
        s = emcee.EnsembleSampler(8, 2, lambda x: -0.5 * float(x @ x))
        s.run_mcmc(rng.normal(size=(8, 2)), 3000, progress=False)
        with tempfile.TemporaryDirectory() as scratch:
            np.save(Path(scratch) / "c.npy", s.get_chain())
            chains, _ = sf.read_emcee(Path(scratch) / "c.npy", discard=1000)
        self.assertEqual(chains["x0"].shape, (8, 2000))
        self.assertLess(abs(float(chains["x0"].mean())), 0.2)


@unittest.skipUnless(have("pymc") and have("arviz"), "PyMC/ArviZ not installed: the reader is not checked against them")
class RealPyMC(unittest.TestCase):
    def test_inference_data_export(self):
        import pymc as pm
        with pm.Model():
            pm.Normal("mu", 0.0, 1.0)
            idata = pm.sample(500, tune=500, chains=2, random_seed=3, progressbar=False)
        with tempfile.TemporaryDirectory() as scratch:
            np.savez(Path(scratch) / "p.npz", mu=idata.posterior["mu"].values,
                     diverging=idata.sample_stats["diverging"].values)
            chains, div, _ = sf.read_arviz_arrays(Path(scratch) / "p.npz")
        self.assertEqual(chains["mu"].shape, (2, 500))
        self.assertIsNotNone(div)


@unittest.skipUnless(have("dynesty"), "dynesty not installed: the reader is not checked against the package")
class RealDynesty(unittest.TestCase):
    def test_results_export(self):
        import dynesty
        ll = lambda x: -0.5 * float(x @ x) - math.log(2 * math.pi)  # noqa: E731
        s = dynesty.NestedSampler(ll, lambda u: 20.0 * u - 10.0, 2, nlive=300, rstate=np.random.default_rng(4))
        s.run_nested(print_progress=False)
        res = s.results
        with tempfile.TemporaryDirectory() as scratch:
            np.savez(Path(scratch) / "d.npz", logz=res.logz, logzerr=res.logzerr, samples=res.samples, logwt=res.logwt)
            r = sf.read_dynesty_results(Path(scratch) / "d.npz")
        self.assertLess(abs(r["ln_z"] + 2 * math.log(20.0)), 0.1 + 4 * r["ln_z_error"])


@unittest.skipUnless(have("ultranest"), "UltraNest not installed: the reader is not checked against the package")
class RealUltraNest(unittest.TestCase):
    def test_log_dir(self):
        import ultranest
        ll = lambda x: -0.5 * float(x @ x) - math.log(2 * math.pi)  # noqa: E731
        with tempfile.TemporaryDirectory() as scratch:
            s = ultranest.ReactiveNestedSampler(["a", "b"], ll, lambda u: 20.0 * u - 10.0, log_dir=scratch)
            s.run(show_status=False, viz_callback=False)
            r = sf.read_ultranest_dir(Path(scratch))
        self.assertLess(abs(r["ln_z"] + 2 * math.log(20.0)), 0.1 + 4 * r["ln_z_error"])


if __name__ == "__main__":
    unittest.main()

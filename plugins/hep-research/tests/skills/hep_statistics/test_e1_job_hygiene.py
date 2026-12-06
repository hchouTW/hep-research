"""E1 job hygiene (cr-flux-fits, resumption 2): the toy chunks of Slurm 7916744 spent 19 of their 20 minutes in the
kernel. A likelihood evaluation of covariance_fit.py's plugin model must make no file-system call once the plugin is
loaded, and the E1 driver pins every BLAS/OpenMP pool to one thread before NumPy is imported. Offline."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-statistics" / "scripts"
DRIVER = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "e1p" / "e1_campaign.py"
MODEL = PLUGIN / "profiles" / "theory" / "cr-positron-phenomenology" / "scripts" / "positron_model.py"
THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
               "VECLIB_MAXIMUM_THREADS")

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

if HAVE:
    sys.path.insert(0, str(SCRIPTS))
    import covariance_fit as cf  # noqa: E402

PROBE = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import e1_campaign as d
try:
    threads = len(os.listdir("/proc/self/task"))
except OSError:
    threads = None
print(json.dumps({"vars": {v: os.environ.get(v) for v in d.THREAD_VARS}, "threads": threads,
                  "facts": d.process_facts()}))
"""


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in THREAD_VARS}
    env.update(extra)
    return env


def run_probe(env):
    cp = subprocess.run([sys.executable, "-B", "-c", PROBE, str(DRIVER.parent)], env=env, capture_output=True,
                        text=True, timeout=300)
    if cp.returncode != 0:
        raise AssertionError(cp.stderr[-2000:])
    return json.loads(cp.stdout)


@unittest.skipUnless(HAVE, "NumPy and SciPy needed")
class ThreadPin(unittest.TestCase):
    def test_the_driver_pins_every_pool_to_one_thread(self):
        out = run_probe(clean_env())
        self.assertEqual(out["vars"], {v: "1" for v in THREAD_VARS})
        self.assertEqual(set(out["facts"]["thread_vars"]), set(THREAD_VARS))

    def test_the_pin_comes_before_numpy_is_imported(self):
        """OpenBLAS starts its pool when NumPy is imported; with the pin in place the process holds one thread even
        where the affinity mask has many CPUs (Linux only)."""
        if not Path("/proc/self/task").is_dir():
            self.skipTest("no /proc")
        out = run_probe(clean_env())
        self.assertEqual(out["threads"], 1, out)
        self.assertEqual(out["facts"]["threads"], 1, out)

    def test_a_value_set_by_the_caller_is_kept(self):
        out = run_probe(clean_env(OMP_NUM_THREADS="2"))
        self.assertEqual(out["vars"]["OMP_NUM_THREADS"], "2")
        self.assertEqual(out["vars"]["OPENBLAS_NUM_THREADS"], "1")

    def test_the_pin_is_written_before_the_first_numpy_import(self):
        src = DRIVER.read_text(encoding="utf-8")
        self.assertLess(src.index("os.environ.setdefault(_v, \"1\")"), src.index("import numpy"))


@unittest.skipUnless(HAVE, "NumPy and SciPy needed")
class PluginEvaluationMakesNoFileSystemCall(unittest.TestCase):
    def _doc(self):
        e = np.geomspace(0.5, 1000.0, 21)
        bins = np.column_stack([e[:-1], e[1:]])
        sys.path.insert(0, str(MODEL.parent))
        import positron_model as pm
        theta = [6.51e-2, -4.07, 6.80e-5, -2.58, 1.10, 0.0]
        mu = pm.bin_average(theta, bins)
        ds = {"name": "synthetic", "y": mu.tolist(), "cov": np.diag((0.03 * mu) ** 2).tolist(), "bins": bins.tolist(),
              "scale_nuisance": {"sigma": 0.02, "kind": "energy", "center": 0.01,
                                 "shape": {"x": [0.5, 2.0, 300.0, 1000.0], "factor": [2.0, 1.0, 1.0, 1.25]}}}
        return {"model": "plugin", "model_options": {"plugin": {"path": str(MODEL), "function": "predict",
                                                                 "n_params": 6}},
                "start": theta, "datasets": [ds], "bounds": [None] * 5 + [[0.0, None], None],
                "scales": [1e-2, 0.1, 1e-5, 0.1, 0.1, 1e-4, 1e-2]}

    def test_a_fit_with_a_loaded_plugin_stats_nothing(self):
        doc = self._doc()
        cf.fit_datasets(doc, allow_plugin=True)  # loads the plugin
        calls = []
        real = {n: getattr(os, n) for n in ("stat", "lstat")}

        def spy(name):
            def f(*a, **k):
                calls.append((name, str(a[0]) if a else None))
                return real[name](*a, **k)
            return f
        try:
            os.stat, os.lstat = spy("stat"), spy("lstat")
            r = cf.fit_datasets(doc, allow_plugin=True)
        finally:
            os.stat, os.lstat = real["stat"], real["lstat"]
        self.assertIn("chi2", r)
        self.assertEqual(calls, [])

    def test_a_missing_plugin_is_still_refused(self):
        doc = self._doc()
        doc["model_options"]["plugin"]["path"] = str(MODEL.parent / "no_such_model.py")
        with self.assertRaises(cf.CovFitInputError):
            cf.fit_datasets(doc, allow_plugin=True)


if __name__ == "__main__":
    unittest.main()

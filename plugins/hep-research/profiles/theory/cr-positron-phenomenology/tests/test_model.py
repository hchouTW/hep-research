"""theory:cr-positron-phenomenology closed form: bin averages against adaptive quadrature, node convergence, the
1/E_s = 0 and zero-shift limits, and refusals. Synthetic parameter points only."""
import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

try:
    import numpy as np
    from scipy import integrate
    import positron_model as pm
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

POINT = [6.51e-2, -4.07, 6.80e-5, -2.58, 1.10, 1.23e-3]


@unittest.skipUnless(HAVE, "NumPy and SciPy needed")
class ClosedForm(unittest.TestCase):
    def setUp(self):
        e = json.loads((ROOT / "benchmarks" / "start-point-bins.json").read_text(encoding="utf-8"))["edges"]
        self.bins = np.column_stack([e[:-1], e[1:]])

    def test_gauss_legendre_matches_adaptive_quadrature(self):
        for theta in (POINT, POINT[:5] + [0.0]):
            avg = pm.bin_average(theta, self.bins)
            for (lo, hi), a in zip(self.bins, avg):
                ref = integrate.quad(lambda x: float(pm.flux(theta, [x])[0]), lo, hi, epsabs=0, epsrel=1e-13)[0]
                self.assertAlmostEqual(a / (ref / (hi - lo)), 1.0, delta=1e-10)

    def test_nodes_converged(self):
        a = pm.bin_average(POINT, self.bins, nodes=16)
        b = pm.bin_average(POINT, self.bins, nodes=32)
        self.assertLess(float(np.max(np.abs(a / b - 1))), 1e-12)

    def test_limits(self):
        e = np.geomspace(0.5, 1000, 25)
        no_cut = pm.flux(POINT[:5] + [0.0], e)
        r = e / (e + POINT[4])
        ehat = e + POINT[4]
        expect = r ** 2 * (POINT[0] * (ehat / 7.0) ** POINT[1] + POINT[2] * (ehat / 60.0) ** POINT[3])
        self.assertTrue(np.allclose(no_cut, expect, rtol=1e-14, atol=0))
        zero_shift = pm.flux(POINT[:4] + [0.0, POINT[5]], e)
        expect = POINT[0] * (e / 7.0) ** POINT[1] + POINT[2] * (e / 60.0) ** POINT[3] * np.exp(-e * POINT[5])
        self.assertTrue(np.allclose(zero_shift, expect, rtol=1e-14, atol=0))
        self.assertTrue(np.all(pm.flux(POINT, e) <= no_cut))

    def test_refusals(self):
        with self.assertRaises(ValueError):
            pm.flux(POINT[:4] + [-1.0, 0.0], [0.5])
        with self.assertRaises(ValueError):
            pm.bin_average(POINT, [[2.0, 1.0]])

    def test_command_line(self):
        cp = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "positron_model.py"), "--point", "10",
                             "--bin", "10", "11", "--theta", *map(str, POINT)], capture_output=True, text=True,
                            timeout=120)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        out = json.loads(cp.stdout)
        self.assertEqual(out["status"], "ok")
        self.assertTrue(math.isfinite(out["flux"][0]) and out["bin_average"] > 0)


if __name__ == "__main__":
    unittest.main()

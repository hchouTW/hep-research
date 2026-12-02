"""CHK-AT-03-02 independent evidence: an independent implementation of the multiple-scattering curvature error, a
weighted least-squares parabola fit with an explicit scattering kink at every material plane (numpy), decides which
material enters the curvature error; the fixed multiple_scattering.py must leave out exactly that material.

Added after the fix (follow-up evidence; the fix commit is c1c9b75e, its parent 7d7e61c0); this file does not
exist at the parent, so a parent run adds this module (adapted parent: adds new modules).

Independent implementation (kind independent-implementation, basis third-party: numpy.linalg.lstsq solves the
weighted fit; nothing is imported from the module under test, no expected value is copied from its output):
- the track is fitted with y = a + b u + c u^2 (u = z - mean z) at the measuring planes, weights 1/sigma_i^2; the
  fitted curvature is k = 2c = g . y, with g the curvature row of the weighted least-squares estimator;
- a thin scatterer of thickness t = x/X0 at z_k deflects the track by an angle of variance proportional to t (the
  Highland form without its logarithm, the same form the tool's 0.0136 sqrt(x/X0) uses), which displaces every
  later plane by theta (z_i - z_k) and no earlier one; so Var(k) = const * sum_k t_k (g . d_k)^2 with
  d_k,i = max(z_i - z_k, 0); the constant (momentum, Highland constant) cancels in every ratio below;
- the tool's scattering term is the PDG uniform-material form 0.0136 sqrt(x/X0) / (0.3 B L) (prefactor not the
  layout's exact coefficient), so the comparison uses ratios that this form must reproduce exactly when it counts
  the right material: (1) the tool's outside_span_x_over_x0 equals the x/X0 of the non-measuring layers whose
  kink changes no fitted curvature (in-span passive layers sit strictly between planes, so each has a non-zero
  contribution); (2) for a layout's in-span stack and variants that add material outside the span, listed in any
  order, and optionally double every in-span layer, (scattering term ratio)^2 equals the kink-fit Var(k) ratio
  (1 when only out-of-span material is added, 2 when the in-span material is doubled).
- negative control: the pre-fix behaviour (every listed layer summed) gives (total ratio), which differs from the
  kink-fit ratio by more than 1% on every variant that adds out-of-span material, so the comparison discriminates.

Three SYNTHETIC layouts: 8 equal planes over 1 m (equal weights); 6 unequal planes over 1.2 m (equal weights); 4
planes at negative and positive z with unequal weights (the zero result does not depend on the weights).

Tolerances, fixed before the first run: relative 1e-9 between the tool's squared ratio and the kink-fit ratio (the
tool's ratio is a quotient of square roots of fsum sums, about 1e-16; the kink fit rounds at about eps times the
condition number of the centred 3-column design, below 1e4 for these layouts, so about 1e-12); a material layer
counts as "no curvature change" when its Var(k) share is below 1e-9 of the largest single share (an out-of-span
share is a rounding residue of order (1e-12)^2; the smallest in-span share here is above 1e-3); the x/X0 sums agree
within 1e-15 absolute (one rounding of sums of order 0.05); the negative control needs a relative difference above
0.01 (out-of-span budgets here are at least 10% of the in-span budget).
"""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "multiple_scattering.py"

RATIO_REL_TOL = 1e-9
ZERO_SHARE = 1e-9
SUM_ABS_TOL = 1e-15
MIN_PRE_FIX_DIFFERENCE = 0.01

# (planes z_m, fit weights, measuring x/X0 per plane, in-span passive (z_m, x/X0), out-of-span passive (z_m, x/X0))
LAYOUTS = {
    "8 equal planes": ([i / 7 for i in range(8)], [1.0] * 8, 0.003,
                       [(0.2, 0.004), (0.65, 0.002)], [(-0.05, 0.005), (1.08, 0.01), (-0.3, 0.003)]),
    "6 unequal planes": ([0.0, 0.05, 0.3, 0.32, 0.7, 1.2], [1.0] * 6, 0.004,
                         [(0.1, 0.006), (0.95, 0.003)], [(-0.02, 0.004), (1.5, 0.008)]),
    "4 planes, unequal weights": ([-0.4, -0.1, 0.25, 0.6], [1.0, 4.0, 1.0, 4.0], 0.005,
                                  [(0.0, 0.01), (0.5, 0.002)], [(-1.0, 0.006), (0.9, 0.003), (2.0, 0.002)]),
}


def kink_shares(planes, weights, materials):
    """Per-material contributions t_k (g . d_k)^2 to Var(fitted curvature), up to a common constant."""
    z = np.asarray(planes, dtype=float)
    u = z - z.mean()
    sw = np.sqrt(np.asarray(weights, dtype=float))
    design = np.column_stack([np.ones_like(u), u, u * u]) * sw[:, None]
    estimator = np.linalg.lstsq(design, np.diag(sw), rcond=None)[0]  # (3, n): coefficients = estimator @ y
    g = 2.0 * estimator[2]
    return [t * float(g @ np.maximum(z - zk, 0.0)) ** 2 for zk, t in materials]


def stack_layers(planes, t_plane, inside, outside, scale_inside=1.0):
    layers = [{"name": f"plane {i + 1}", "x_over_x0": scale_inside * t_plane, "measuring": True, "z_m": z}
              for i, z in enumerate(planes)]
    layers += [{"name": f"inner passive {i + 1}", "x_over_x0": scale_inside * t, "measuring": False, "z_m": z}
               for i, (z, t) in enumerate(inside)]
    out = [{"name": f"outer passive {i + 1}", "x_over_x0": t, "measuring": False, "z_m": z}
           for i, (z, t) in enumerate(outside)]
    return out[: len(out) // 2] + layers[::-1] + out[len(out) // 2:]  # list order is not geometry


def variants(layout):
    """(name, scale of the in-span material, out-of-span materials) for one layout."""
    _, _, _, _, outside = layout
    return [("upstream only", 1.0, [m for m in outside if m[0] < 0.0] or outside[:1]),
            ("all outside", 1.0, outside),
            ("all outside, in-span doubled", 2.0, outside)]


@unittest.skipUnless(HAVE_NUMPY, "the independent kink fit needs numpy")
class KinkFitDecidesTheScatteringBudget(unittest.TestCase):
    def setUp(self):
        self._workdir = tempfile.TemporaryDirectory()
        self.workdir = self._workdir.name

    def tearDown(self):
        self._workdir.cleanup()

    def run_layers(self, layers, name):
        stack = {"field_tesla": 0.5, "lever_arm_m": 1.0, "point_resolution_um": 10.0, "layers": layers}
        path = Path(self.workdir) / f"{name}.json"
        path.write_text(json.dumps(stack), encoding="utf-8")
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), str(path), "--rigidity", "50"],
                              capture_output=True, text=True, timeout=600)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    @staticmethod
    def materials(planes, t_plane, inside, outside, scale_inside=1.0):
        return ([(z, scale_inside * t_plane) for z in planes] + [(z, scale_inside * t) for z, t in inside]
                + list(outside))

    def test_the_tool_leaves_out_exactly_the_material_whose_kink_changes_no_fitted_curvature(self):
        for label, layout in LAYOUTS.items():
            planes, weights, t_plane, inside, outside = layout
            passive = list(inside) + list(outside)
            shares = kink_shares(planes, weights, passive)
            largest = max(shares)
            no_change = math.fsum(t for (_, t), s in zip(passive, shares) if s < ZERO_SHARE * largest)
            with self.subTest(layout=label):
                self.assertTrue(all(s >= ZERO_SHARE * largest for s in shares[: len(inside)]), shares)
                out = self.run_layers(stack_layers(planes, t_plane, inside, outside), "classify")
                self.assertLessEqual(abs(out["outside_span_x_over_x0"] - no_change), SUM_ABS_TOL,
                                     (out["outside_span_x_over_x0"], no_change))
                self.assertLessEqual(abs(out["scattering_x_over_x0"] + out["outside_span_x_over_x0"]
                                         - out["total_x_over_x0"]), SUM_ABS_TOL)

    def test_scattering_term_ratios_match_the_kink_fit_curvature_error(self):
        for label, layout in LAYOUTS.items():
            planes, weights, t_plane, inside, _ = layout
            base_var = math.fsum(kink_shares(planes, weights, self.materials(planes, t_plane, inside, [])))
            base = self.run_layers(stack_layers(planes, t_plane, inside, []), "base")
            for name, scale, outside in variants(layout):
                with self.subTest(layout=label, variant=name):
                    var = math.fsum(kink_shares(planes, weights,
                                                self.materials(planes, t_plane, inside, outside, scale)))
                    expected = var / base_var
                    out = self.run_layers(stack_layers(planes, t_plane, inside, outside, scale), "variant")
                    for key in ("scattering_term", "crossover_rigidity_gv"):  # crossover: term / slope, same slope
                        got = (out[key] / base[key]) ** 2
                        self.assertLessEqual(abs(got / expected - 1.0), RATIO_REL_TOL, (key, got, expected))

    def test_negative_control_the_summed_budget_fails_the_kink_fit(self):
        for label, layout in LAYOUTS.items():
            planes, weights, t_plane, inside, _ = layout
            base_mats = self.materials(planes, t_plane, inside, [])
            base_var = math.fsum(kink_shares(planes, weights, base_mats))
            base_total = math.fsum(t for _, t in base_mats)
            for name, scale, outside in variants(layout):
                mats = self.materials(planes, t_plane, inside, outside, scale)
                expected = math.fsum(kink_shares(planes, weights, mats)) / base_var
                pre_fix = math.fsum(t for _, t in mats) / base_total  # (scattering term ratio)^2, everything summed
                with self.subTest(layout=label, variant=name):
                    self.assertGreater(abs(pre_fix / expected - 1.0), MIN_PRE_FIX_DIFFERENCE, (pre_fix, expected))


if __name__ == "__main__":
    unittest.main()

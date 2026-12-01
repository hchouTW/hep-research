"""CHK-AT-03-02 evidence, second independent oracle kind: a broken-lines track fit (the general broken lines chi2 of
Kleinwort, arXiv:1201.4320v1, Nucl. Instrum. Meth. A 673 (2012) 107) decides which material enters the
multiple-scattering curvature error; the fixed multiple_scattering.py must count exactly that material.

Added after the fix (follow-up evidence on H-MSORACLE); this file does not exist at the fix's parent, so a parent
run adds this module (adapted parent: adds new modules); nothing else of the parent tree changes.

Oracle (kind independent-implementation, basis locator; nothing is imported from the module under test and no
expected value is copied from its output). It is a different algorithm from the parabola fits of the companion
files: the track is not a parabola plus propagated kink displacements, but a broken line whose offsets at the thin
scatterers are fit parameters and whose kinks are penalised, as the source defines:
- source, sec. 2 (p. 2): measurements are parametrized by offsets defined at equivalent thin scatterers and a common
  correction of the inverse momentum, and "multiple scattering kinks are defined by triplets of thin scatterers";
  sec. 2.6, eq. (2) (p. 3): chi2(x) = sum over measurements (H_m x - m)^T V_m^-1 (H_m x - m) + sum_{i=2}^{n_scat-1}
  (H_k,i x + k_0,i)^T V_k,i^-1 (H_k,i x + k_0,i), with x = (Delta q/p, u_1, ..., u_n_scat): only interior scatterers
  carry a kink term;
- here, one bending-plane coordinate, every listed layer (measuring or passive) is a thin scatterer at its z_m, with
  kink variance proportional to its x/X0 (the Highland form without its logarithm, the form of the tool's
  0.0136 sqrt(x/X0); the constant and the momentum cancel in every ratio below). Between neighbouring scatterers
  the track has constant curvature kappa (the bending-plane small-angle form), so the kink at interior scatterer i
  is k_i = (u_{i+1} - u_i)/(z_{i+1} - z_i) - (u_i - u_{i-1})/(z_i - z_{i-1}) - kappa (z_{i+1} - z_{i-1})/2
  (the slope after the scatterer minus the slope before it, each from the triplet's offsets and kappa);
- the tool's scattering term is the multiple-scattering part of the curvature error, so the oracle takes the
  scattering-only limit of eq. (2): V_m -> 0, the offsets at the measuring layers are fixed by the measurements, and
  the fit parameters left are kappa and the offsets of the passive scatterers. Var(kappa) is the (kappa, kappa)
  element of the inverse of J^T V_k^-1 J (J: derivatives of the interior kinks with respect to those parameters),
  computed in exact rational arithmetic (fractions.Fraction, standard library), so "unchanged" means equal.

Checks:
- oracle: on three SYNTHETIC layouts and four variants each (out-of-span material upstream only, downstream only,
  on both sides in mixed list order, and on both sides with the in-span material doubled), the tool's squared
  scattering-term and crossover ratios equal the broken-lines Var(kappa) ratios (1 exactly in the fit when only
  out-of-span material is added, 2 when the in-span material is doubled); and the tool's outside_span_x_over_x0 is
  exactly the x/X0 of the passive layers whose removal leaves the broken-lines Var(kappa) unchanged, while every
  in-span passive layer raises it, and its scattering_x_over_x0 is the measuring layers' x/X0 plus that of the
  passive layers the fit sees (the measuring layers are counted whole, end planes included, by the tool's
  convention; a kink at an end plane changes no curvature in this fit, so the convention is not decided here but by
  the absolute check below);
- invariant (property), 24 seeded random layouts: adding out-of-span passive layers at random positions and in
  random list order leaves the tool's scattering term, crossover and MDR unchanged, and scaling every in-span x/X0
  by s scales the scattering term and the crossover by sqrt(s); the broken-lines fit shows the same two properties
  (Var(kappa) unchanged exactly; multiplied by s exactly when the in-span x/X0 are scaled in rational arithmetic, since
  the float products s * x/X0 the tool is given are not exact multiples) on the same layouts;
- absolute prefactor, end planes: N = 3..12 equally spaced thin measuring planes of equal x/X0 over L, no passive
  material: the tool's scattering term divided by the broken-lines value 0.0136 sqrt(Var(kappa)) / (0.299792458 B)
  (Var(kappa) in units of the kink variance per unit x/X0, so the Highland constant and the momentum enter as in the
  tool's form) equals sqrt(N(N-2))/(N-1); in exact arithmetic the fit gives Var(kappa) = x/(d^2 (N-2)), d = L/(N-1)
  (the closed form, checked as an equality of Fractions), so (tool/exact)^2 = N x / (L^2 Var) = N(N-2)/(N-1)^2.
  Counting the end planes whole (the uniform-medium form over the full span, PDG RPP 2025 eq. (35.70)) is thus
  0.4-13% low for N = 12..3 and about 1% or better for N >= 8 (1.03% low at N = 8); excluding them gives (N-2)/(N-1) (9-50% low), which this check
  rejects (the exclusive-bounds mutant);
- negative control: the pre-fix behaviour (every listed layer summed) gives a squared ratio that misses the
  broken-lines ratio by more than 1% on every variant that adds out-of-span material, so the oracle discriminates.

What it does not check: the absolute prefactor for unequal spacing, thick planes or in-span passive material (its
position moves the exact value at the few-percent level, which the uniform-material form does not resolve); apart
from the equal-spacing check it compares ratios, so it checks which material the term counts.

Tolerances, fixed before the first run: relative 1e-12 between the tool's squared ratio and the broken-lines ratio
(the fit is exact; the tool's ratio is a quotient of square roots of fsum sums, a few 1e-16) and for the tool's
"unchanged" and sqrt(s) checks (same roundings); the MDR is a root the tool bisects in log R, so a last-bit change of
the scattering term can move it by more than one rounding: it is compared at 1e-9; the out-of-span x/X0 agrees within 1e-15 absolute (one rounding of sums
of order 0.05); the absolute check compares the tool's term with the exact factor at relative 1e-12 (added
2026-11-30, H-ENDPLANE-A; the exclusive-bounds alternative differs from it by more than 8% at N <= 12); the negative control needs a relative difference above 0.01 (out-of-span budgets here are at least
10% of the in-span budget).
"""
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "multiple_scattering.py"

RATIO_REL_TOL = 1e-12
MAX_DETECTABLE_RIGIDITY_REL_TOL = 1e-9
SUM_ABS_TOL = 1e-15
MIN_PRE_FIX_DIFFERENCE = 0.01
N_RANDOM_LAYOUTS = 24

# (measuring planes z_m, measuring x/X0 per plane, in-span passive (z_m, x/X0), upstream (z_m, x/X0),
#  downstream (z_m, x/X0)); all SYNTHETIC, distinct positions
LAYOUTS = {
    "7 equal planes": ([i / 6 for i in range(7)], 0.004, [(0.25, 0.005), (0.6, 0.003)],
                       [(-0.08, 0.006), (-0.4, 0.004)], [(1.1, 0.012)]),
    "5 unequal planes": ([0.0, 0.07, 0.4, 0.45, 1.3], 0.003, [(0.2, 0.004), (1.0, 0.007)],
                         [(-0.03, 0.005)], [(1.35, 0.004), (2.0, 0.02)]),
    "4 planes, mixed sign z": ([-0.5, -0.2, 0.15, 0.7], 0.006, [(0.0, 0.009)],
                               [(-0.9, 0.003), (-0.6, 0.004)], [(0.75, 0.002), (1.4, 0.005)]),
}


def solve(matrix, rhs):
    """Exact Gaussian elimination over Fractions (matrix square and nonsingular)."""
    n = len(matrix)
    a = [list(row) + [b] for row, b in zip(matrix, rhs)]
    for col in range(n):
        pivot = next(r for r in range(col, n) if a[r][col] != 0)
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(n):
            if r != col and a[r][col] != 0:
                f = a[r][col] / a[col][col]
                a[r] = [x - f * y for x, y in zip(a[r], a[col])]
    return [a[i][n] / a[i][i] for i in range(n)]


def broken_lines_curvature_variance(scatterers):
    """Var(kappa), up to the common kink-variance constant, of the broken-lines fit (arXiv:1201.4320 eq. (2)) in
    the limit of exact measurements. scatterers: (z_m, x/X0, measuring) with distinct z_m and x/X0 > 0."""
    points = sorted((Fraction(z), Fraction(t), measuring) for z, t, measuring in scatterers)
    if len({p[0] for p in points}) != len(points) or any(p[1] <= 0 for p in points):
        raise ValueError("the oracle needs distinct positions and positive x/X0 at every scatterer")
    free = [i for i, p in enumerate(points) if not p[2]]  # offsets of passive scatterers are fit parameters
    column = {i: 1 + k for k, i in enumerate(free)}  # column 0 is kappa
    size = 1 + len(free)
    info = [[Fraction(0)] * size for _ in range(size)]
    for i in range(1, len(points) - 1):  # kink terms of interior scatterers only (i = 2 .. n_scat - 1)
        (z0, _, _), (z1, t1, _), (z2, _, _) = points[i - 1], points[i], points[i + 1]
        row = [Fraction(0)] * size
        row[0] = -(z2 - z0) / 2
        for j, coefficient in ((i - 1, 1 / (z1 - z0)), (i, -1 / (z2 - z1) - 1 / (z1 - z0)), (i + 1, 1 / (z2 - z1))):
            if j in column:
                row[column[j]] += coefficient
        for a in range(size):
            for b in range(size):
                info[a][b] += row[a] * row[b] / t1
    return solve(info, [Fraction(1)] + [Fraction(0)] * (size - 1))[0]


def layers_of(planes, t_plane, inside, outside, scale_inside=1.0, order_seed=None):
    layers = [{"name": f"plane {i + 1}", "x_over_x0": scale_inside * t_plane, "measuring": True, "z_m": z}
              for i, z in enumerate(planes)]
    layers += [{"name": f"inner passive {i + 1}", "x_over_x0": scale_inside * t, "measuring": False, "z_m": z}
               for i, (z, t) in enumerate(inside)]
    layers += [{"name": f"outer passive {i + 1}", "x_over_x0": t, "measuring": False, "z_m": z}
               for i, (z, t) in enumerate(outside)]
    if order_seed is None:
        return layers[::-1]  # list order is not geometry
    random.Random(order_seed).shuffle(layers)
    return layers


def scatterers_of(layers):
    return [(layer["z_m"], layer["x_over_x0"], layer["measuring"]) for layer in layers]


def variants(layout):
    """(name, scale of the in-span material, out-of-span materials)."""
    _, _, _, upstream, downstream = layout
    return [("upstream only", 1.0, upstream), ("downstream only", 1.0, downstream),
            ("both sides", 1.0, upstream + downstream), ("both sides, in-span doubled", 2.0, upstream + downstream)]


def random_layout(rng):
    """SYNTHETIC: 3-9 measuring planes in [0, L], in-span passive layers strictly between them, out-of-span layers."""
    n = rng.randint(3, 9)
    length = rng.uniform(0.3, 2.0)
    planes = sorted({round(rng.uniform(0.0, length), 6) for _ in range(n - 2)} | {0.0, round(length, 6)})
    inside = [(round(rng.uniform(planes[0], planes[-1]), 6), rng.uniform(0.001, 0.01)) for _ in range(rng.randint(0, 3))]
    upstream = [(-round(rng.uniform(0.01, 1.0), 6), rng.uniform(0.001, 0.02)) for _ in range(rng.randint(1, 3))]
    downstream = [(planes[-1] + round(rng.uniform(0.01, 1.0), 6), rng.uniform(0.001, 0.02))
                  for _ in range(rng.randint(0, 2))]
    taken = set(planes)
    inside = [m for m in inside if m[0] not in taken and not taken.add(m[0])]
    outside = [m for m in upstream + downstream if m[0] not in taken and not taken.add(m[0])]
    return planes, rng.uniform(0.001, 0.01), inside, outside


class BrokenLinesDecideTheScatteringBudget(unittest.TestCase):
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

    def assert_relative(self, got, expected, tol, what):
        self.assertLessEqual(abs(got / expected - 1.0), tol, (what, got, expected))

    def test_scattering_term_ratios_match_the_broken_lines_curvature_variance(self):
        for label, layout in LAYOUTS.items():
            planes, t_plane, inside, _, _ = layout
            base_layers = layers_of(planes, t_plane, inside, [])
            base_var = broken_lines_curvature_variance(scatterers_of(base_layers))
            base = self.run_layers(base_layers, "base")
            for name, scale, outside in variants(layout):
                with self.subTest(layout=label, variant=name):
                    layers = layers_of(planes, t_plane, inside, outside, scale)
                    expected = broken_lines_curvature_variance(scatterers_of(layers)) / base_var
                    if scale == 1.0:
                        self.assertEqual(expected, 1)
                    out = self.run_layers(layers, "variant")
                    for key in ("scattering_term", "crossover_rigidity_gv"):  # crossover: term / slope, same slope
                        self.assert_relative((out[key] / base[key]) ** 2, float(expected), RATIO_REL_TOL, key)

    def test_outside_span_budget_is_the_material_the_broken_lines_fit_cannot_see(self):
        for label, layout in LAYOUTS.items():
            planes, t_plane, inside, upstream, downstream = layout
            layers = layers_of(planes, t_plane, inside, upstream + downstream)
            full = broken_lines_curvature_variance(scatterers_of(layers))
            unseen, seen = [], [layer["x_over_x0"] for layer in layers if layer["measuring"]]
            with self.subTest(layout=label):
                for k, layer in enumerate(layers):
                    if layer["measuring"]:
                        continue
                    without = broken_lines_curvature_variance(scatterers_of(layers[:k] + layers[k + 1:]))
                    if without == full:
                        unseen.append(layer["x_over_x0"])
                    else:
                        self.assertLess(without, full, layer)
                        self.assertTrue(layer["name"].startswith("inner"), layer)
                        seen.append(layer["x_over_x0"])
                self.assertEqual(len(unseen), len(upstream) + len(downstream))
                out = self.run_layers(layers, "classify")
                self.assertLessEqual(abs(out["outside_span_x_over_x0"] - math.fsum(unseen)), SUM_ABS_TOL,
                                     (out["outside_span_x_over_x0"], unseen))
                self.assertLessEqual(abs(out["scattering_x_over_x0"] - math.fsum(seen)), SUM_ABS_TOL,
                                     (out["scattering_x_over_x0"], seen))

    def test_invariant_outside_material_changes_nothing_and_in_span_scaling_is_sqrt(self):
        rng = random.Random(20261130)
        for case in range(N_RANDOM_LAYOUTS):
            planes, t_plane, inside, outside = random_layout(rng)
            scale = rng.choice([0.25, 3.0, 7.5])
            base_layers = layers_of(planes, t_plane, inside, [])
            with self.subTest(case=case, planes=len(planes), outside=len(outside), scale=scale):
                base_var = broken_lines_curvature_variance(scatterers_of(base_layers))
                with_outside = layers_of(planes, t_plane, inside, outside, order_seed=case)
                scaled = layers_of(planes, t_plane, inside, outside, scale, order_seed=case + 1000)
                self.assertEqual(broken_lines_curvature_variance(scatterers_of(with_outside)), base_var)
                exact_scaled = ([(z, Fraction(t) * Fraction(scale), m) for z, t, m in scatterers_of(base_layers)]
                                + [(z, t, False) for z, t in outside])  # in-span x/X0 times s without float rounding
                self.assertEqual(broken_lines_curvature_variance(exact_scaled) / base_var, Fraction(scale))
                base = self.run_layers(base_layers, "base")
                out = self.run_layers(with_outside, "outside")
                big = self.run_layers(scaled, "scaled")
                for key in ("scattering_term", "crossover_rigidity_gv"):
                    self.assert_relative(out[key], base[key], RATIO_REL_TOL, key)
                    self.assert_relative(big[key], base[key] * math.sqrt(scale), RATIO_REL_TOL, key)
                key = "maximum_detectable_rigidity_gv"
                self.assert_relative(out[key], base[key], MAX_DETECTABLE_RIGIDITY_REL_TOL, key)

    def test_absolute_prefactor_with_equal_planes_matches_the_broken_lines_variance(self):
        field, length, t_plane = 0.5, 1.0, Fraction(4, 1000)
        for n in range(3, 13):
            with self.subTest(planes=n):
                positions = [Fraction(i, n - 1) for i in range(n)]
                variance = broken_lines_curvature_variance([(z, t_plane, True) for z in positions])
                spacing = Fraction(1, n - 1)
                self.assertEqual(variance, t_plane / (spacing ** 2 * (n - 2)))  # closed form, exact
                self.assertEqual(n * t_plane / variance, Fraction(n * (n - 2), (n - 1) ** 2))
                layers = [{"name": f"plane {i + 1}", "x_over_x0": float(t_plane), "measuring": True, "z_m": float(z)}
                          for i, z in enumerate(positions)]
                stack = {"field_tesla": field, "lever_arm_m": length, "point_resolution_um": 10.0, "layers": layers}
                path = Path(self.workdir) / "equal.json"
                path.write_text(json.dumps(stack), encoding="utf-8")
                proc = subprocess.run([sys.executable, "-B", str(SCRIPT), str(path), "--rigidity", "50"],
                                      capture_output=True, text=True, timeout=600)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                term = json.loads(proc.stdout)["scattering_term"]
                exact = 0.0136 * math.sqrt(variance) / (0.299792458 * field)
                factor = math.sqrt(n * (n - 2)) / (n - 1)
                self.assert_relative(term / exact, factor, RATIO_REL_TOL, "tool / exact")
                self.assertGreater(abs((n - 2) / (n - 1) / factor - 1.0), MIN_PRE_FIX_DIFFERENCE)  # end planes out

    def test_negative_control_the_summed_budget_fails_the_broken_lines_fit(self):
        for label, layout in LAYOUTS.items():
            planes, t_plane, inside, _, _ = layout
            base_layers = layers_of(planes, t_plane, inside, [])
            base_var = broken_lines_curvature_variance(scatterers_of(base_layers))
            base_total = math.fsum(layer["x_over_x0"] for layer in base_layers)
            for name, scale, outside in variants(layout):
                layers = layers_of(planes, t_plane, inside, outside, scale)
                expected = float(broken_lines_curvature_variance(scatterers_of(layers)) / base_var)
                pre_fix = math.fsum(layer["x_over_x0"] for layer in layers) / base_total  # everything summed
                with self.subTest(layout=label, variant=name):
                    self.assertGreater(abs(pre_fix / expected - 1.0), MIN_PRE_FIX_DIFFERENCE, (pre_fix, expected))


if __name__ == "__main__":
    unittest.main()

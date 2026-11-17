"""CHK-AT-02-02 evidence: the curvature error of tracker_resolution.py does not depend on where the origin is.

Defect (parent): curvature_sigma formed the normal matrix of (1, x, x^2) about x = 0 and inverted it by Cramer's
rule; far from the origin the matrix loses precision, so a layout 300 m from the origin got a curvature error 8.5
times too small (1000 m: 160 times), with status ok and no warning.

Oracles (none imports the module under test; no expected value is copied from its output):
- closed form for N equally spaced points over L with one error sigma: sigma_k = (sigma / L^2) sqrt(720 (N-1)^3 /
  ((N-2) N (N+1) (N+2))), the exact least-squares value that PDG RPP 2025 eq. (35.68), p. 112, approximates by
  sqrt(720/(N+4)); it is eq. (35.69) evaluated for equal spacing (transcribed, expected_from transcribed-formula);
- general result: eq. (35.69) (PDG RPP 2025, sec. 35.12, p. 112, read 2026-11-17) is written with the covariances
  V_{s^m s^n} = <s^m s^n> - <s^m><s^n> of the measured coordinates, and the curvature of a trajectory does not
  change when the coordinate origin moves, so every translation s -> s + a gives the same curvature error. The
  reference for an unequal layout is eq. (35.69) transcribed below and evaluated on the layout at the origin (where
  the raw moments lose nothing), and the tool must give the same value for the translated layout;
- negative control: the pre-fix algorithm (uncentred normal matrix of (1, x, x^2), Cramer's rule), re-implemented
  here, misses the closed form by more than 10% at 300 m (or gives no number), so the translation check discriminates.

Tolerances, fixed before the first run: relative 1e-9 between the tool and the closed form or the reference at
every offset from 0 to 1000 m (the issue's acceptance bound; a centred fit of O(1) m spans loses about 1e-15
relatively, and the defect is 4e-5 at 30 m and 0.88 at 300 m); the negative control needs a deviation above 0.1 or a
result that is not a number.
All offsets and spacings are exact binary fractions, so the inputs are the same layout to the last bit. SYNTHETIC.
"""
import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "tracker_resolution.py"

REL_TOL = 1e-9
MIN_PRE_FIX_DEVIATION = 0.1
OFFSETS_M = (0.0, 1.0, 10.0, 30.0, 100.0, 300.0, 1000.0)
FIXED = ["--field-tesla", "1.0", "--x-over-x0", "0.01", "--charge", "1", "--beta", "1", "--pt", "10"]


def equal_spacing_sigma(n, length, sigma):
    return sigma / length ** 2 * math.sqrt(720.0 * (n - 1) ** 3 / ((n - 2) * n * (n + 1) * (n + 2)))


def pdg_curvature_sigma(positions, sigmas):
    """PDG RPP 2025 eq. (35.69), transcribed: sigma of k = 1/R from points s_i with errors eps_i."""
    w = sum(1.0 / e ** 2 for e in sigmas)

    def mean(m):
        return sum(s ** m / e ** 2 for s, e in zip(positions, sigmas)) / w

    v_ss = mean(2) - mean(1) ** 2
    v_ss2 = mean(3) - mean(1) * mean(2)
    v_s2s2 = mean(4) - mean(2) ** 2
    return (4.0 / w * v_ss / (v_ss * v_s2s2 - v_ss2 ** 2)) ** 0.5


def pre_fix_curvature_sigma(positions, sigmas):
    """The parent's algorithm: uncentred normal matrix of (1, x, x^2); the third column of its inverse by Cramer's
    rule (each column of the matrix replaced by (0, 0, 1) in turn); NaN where the lost precision makes it negative."""
    s = [[0.0] * 3 for _ in range(3)]
    for x, e in zip(positions, sigmas):
        w, f = 1.0 / (e * e), (1.0, x, x * x)
        for i in range(3):
            for j in range(3):
                s[i][j] += w * f[i] * f[j]

    def det(a):
        return (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
                + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    mi = [row[:] for row in s]
    for r in range(3):
        mi[r][2] = (0.0, 0.0, 1.0)[r]
    var_c = det(mi) / det(s)
    return 2.0 * math.sqrt(var_c) if var_c >= 0 else float("nan")


def run_momentum(positions, resolutions_um):
    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "momentum", "--positions-m", *map(str, positions),
                           "--point-resolution-um", *map(str, resolutions_um), *FIXED],
                          capture_output=True, text=True, timeout=600)
    out = json.loads(proc.stdout) if proc.stdout.lstrip().startswith("{") else None
    return proc.returncode, out, proc.stderr


class TranslationInvariance(unittest.TestCase):
    def test_equal_spacing_matches_the_closed_form_at_every_offset(self):
        base = [0.0, 0.25, 0.5, 0.75, 1.0]  # five layers over 1 m, 10 um
        expected = equal_spacing_sigma(5, 1.0, 10e-6)
        for offset in OFFSETS_M:
            with self.subTest(offset_m=offset):
                code, out, err = run_momentum([offset + x for x in base], [10.0])
                self.assertEqual(code, 0, err)
                got = out["intrinsic"]["sigma_curvature_per_m"]
                self.assertLessEqual(abs(got / expected - 1.0), REL_TOL, (offset, got, expected))

    def test_unequal_layout_matches_the_pdg_fit_at_the_origin_after_any_translation(self):
        base = [0.0, 0.125, 0.5, 1.25, 2.0]  # uneven spacing over 2 m
        res_um = [5.0, 20.0, 10.0, 40.0, 5.0]
        expected = pdg_curvature_sigma(base, [r * 1e-6 for r in res_um])
        for offset in OFFSETS_M:
            with self.subTest(offset_m=offset):
                code, out, err = run_momentum([offset + x for x in base], res_um)
                self.assertEqual(code, 0, err)
                got = out["intrinsic"]["sigma_curvature_per_m"]
                self.assertLessEqual(abs(got / expected - 1.0), REL_TOL, (offset, got, expected))

    def test_negative_control_the_pre_fix_algorithm_fails_far_from_the_origin(self):
        base = [0.0, 0.25, 0.5, 0.75, 1.0]
        expected = equal_spacing_sigma(5, 1.0, 10e-6)
        at_origin = pre_fix_curvature_sigma(base, [10e-6] * 5)
        self.assertLessEqual(abs(at_origin / expected - 1.0), REL_TOL)  # the emulation is right where it can be
        far = pre_fix_curvature_sigma([300.0 + x for x in base], [10.0 * 1e-6] * 5)
        deviation = abs(far / expected - 1.0)
        # the lost digits are rounding noise, so the parent's value at 300 m is either far off or not a number
        self.assertFalse(deviation <= MIN_PRE_FIX_DEVIATION, (far, expected))


if __name__ == "__main__":
    unittest.main()

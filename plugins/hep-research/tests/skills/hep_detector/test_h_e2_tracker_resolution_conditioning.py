"""CHK-AT-02-02 follow-up (V-H-E2-1): tracker_resolution.py refuses only ill-conditioned curvature fits, with a message
that names the cause, and accepts every well-conditioned layout however different its point resolutions.

The first fix tested the raw determinant of the weight-normalised normal matrix (d > 1e-12). That determinant falls as
ratio^-4 when one layer is much better than the rest, so six distinct layers (5 um and 10000 um) were refused with
"need three distinct positions" although the fit is well conditioned (the exact value is 0.06534666842177371 /m).

Oracles (none imports a value from the module under test):
- the exact rational value 4 (X^T W X)^-1_cc of the weighted parabola fit (fractions on the float inputs): the
  definition of the curvature variance (PDG RPP 2025 sec. 35.12, eq. (35.69), p. 112, in moments about the origin);
- the scale-free conditioning measure the documented limit names, computed here exactly: the fraction of the norm of
  the weighted u^2 column that (1, u) do not explain, rho^2 = (weighted residual sum of squares of u^2 regressed on
  1 and u) / (weighted sum of u^4), u about the weighted mean. Documented limit: refused when rho <= 1e-8.
Layouts are placed at rho = 2e-8 (accepted, within 1e-6 of the exact value) and rho = 0.5e-8 (refused, exit 2, the
ill-conditioned message) by bisection on the exact rho. All inputs SYNTHETIC.
"""
import json
import math
import subprocess
import sys
import unittest
from fractions import Fraction as Fr
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "tracker_resolution.py"
sys.path.insert(0, str(SCRIPT.parent))
import tracker_resolution as T  # noqa: E402

LIMIT = 1e-8  # the documented conditioning limit (module docstring, Method)


def exact_sigma_k(xs, ss):
    w = [1 / (Fr(s) * Fr(s)) for s in ss]
    x = [Fr(v) for v in xs]
    m = [[sum(wk * x[k] ** (i + j) for k, wk in enumerate(w)) for j in range(3)] for i in range(3)]
    det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
           + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    return 2 * math.sqrt((m[0][0] * m[1][1] - m[0][1] * m[1][0]) / det)


def exact_rho(xs, ss):
    w = [1 / (Fr(s) * Fr(s)) for s in ss]
    wsum = sum(w)
    mean = sum(wk * Fr(v) for wk, v in zip(w, xs)) / wsum
    u = [Fr(v) - mean for v in xs]
    s_uu = sum(wk * uk * uk for wk, uk in zip(w, u))
    s_u3 = sum(wk * uk ** 3 for wk, uk in zip(w, u))
    s_u4 = sum(wk * uk ** 4 for wk, uk in zip(w, u))
    s_u2 = s_uu  # sum w u^2 (the mean of u is zero)
    # residual of u^2 on (1, u): subtract its mean s_u2 / wsum and its slope s_u3 / s_uu
    rss = s_u4 - s_u2 * s_u2 / wsum - s_u3 * s_u3 / s_uu
    return math.sqrt(rss / s_u4)


def place(make, target, lo, hi, increasing):
    """make(p) -> (xs, ss); bisect p on a log scale until exact_rho is within 1 % of target."""
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        rho = exact_rho(*make(mid))
        if abs(rho / target - 1) < 0.01:
            return make(mid)
        if (rho < target) == increasing:
            lo = mid
        else:
            hi = mid
    raise AssertionError("bisection did not converge")


def cli(xs, ss_um):
    run = subprocess.run([sys.executable, "-B", str(SCRIPT), "momentum", "--positions-m", *map(repr, xs),
                          "--point-resolution-um", *map(repr, ss_um), "--field-tesla", "1", "--x-over-x0", "0",
                          "--charge", "1", "--beta", "1", "--pt", "1"], capture_output=True, text=True, timeout=120)
    return run.returncode, json.loads(run.stdout)


DOUBLET = (lambda g: ([0.0, g, 1.0], [1e-5] * 3), 1e-15, 1e-1, True)  # rho grows with the gap g
TWO_GOOD = (lambda r: ([0.0, 0.5, 1.0], [1e-5, 1e-5, 1e-5 * r]), 1.0, 1e14, False)  # rho falls with the ratio r


class Conditioning(unittest.TestCase):
    def test_verifier_cli_layout_is_accepted_and_exact(self):
        xs, um = [0, 0.2, 0.4, 0.6, 0.8, 1.0], [5, 10000, 10000, 10000, 10000, 10000]
        rc, out = cli(xs, um)
        self.assertEqual((rc, out["status"]), (0, "ok"), out)
        got = out["intrinsic"]["sigma_curvature_per_m"]
        ref = exact_sigma_k(xs, [s * 1e-6 for s in um])
        self.assertLess(abs(got / ref - 1), 1e-12)

    def test_one_precise_layer_at_extreme_ratios_is_accepted_and_exact(self):
        for r in (1e3, 1e6, 1e10):
            for xs in ([0.0, 0.5, 1.0], [0.0, 0.05, 1.0], [0.0, 1.0, 1.5, 2.0], [i / 11 for i in range(12)]):
                ss = [1e-5] + [1e-5 * r] * (len(xs) - 1)
                with self.subTest(r=r, n=len(xs)):
                    self.assertLess(abs(T.curvature_sigma(xs, ss) / exact_sigma_k(xs, ss) - 1), 1e-9)

    def _limit(self, case, cause):
        make, lo, hi, increasing = case
        inside = place(make, 2 * LIMIT, lo, hi, increasing)
        self.assertLess(abs(T.curvature_sigma(*inside) / exact_sigma_k(*inside) - 1), 1e-6)
        beyond = place(make, LIMIT / 2, lo, hi, increasing)
        with self.assertRaises(T.InputError) as ctx:
            T.curvature_sigma(*beyond)
        message = str(ctx.exception)
        self.assertIn("ill-conditioned", message)
        self.assertIn(cause, message)
        self.assertNotIn("distinct", message)
        rc, out = cli(beyond[0], [s * 1e6 for s in beyond[1]])
        self.assertEqual((rc, out["status"]), (2, "rejected"))
        self.assertIn("ill-conditioned", json.dumps(out))

    def test_nearly_coincident_positions_at_the_limit(self):
        self._limit(DOUBLET, "nearly coincident")

    def test_two_precise_layers_at_the_resolution_ratio_limit(self):
        self._limit(TWO_GOOD, "point resolutions")

    def test_fewer_than_three_distinct_positions_has_its_own_message(self):
        with self.assertRaises(T.InputError) as ctx:
            T.curvature_sigma([0.0, 1.0, 1.0], [1e-5] * 3)
        self.assertIn("three distinct", str(ctx.exception))
        self.assertNotIn("ill-conditioned", str(ctx.exception))

    def test_outer_pair_message_states_the_measure_not_a_ratio(self):
        # V-H-E2-2-2: the ratio edge depends on where the precise layers sit (outer pair of three: about 7e7), so the
        # message states the kept fraction and the limit, not a resolution ratio
        rc, out = cli([0.0, 0.5, 1.0], [1.0, 1e8, 1.0])
        self.assertEqual((rc, out["status"]), (2, "rejected"))
        text = json.dumps(out)
        self.assertIn("ill-conditioned", text)
        self.assertIn("limit 1e-08", text)
        self.assertNotIn("ratios of about", text)

    def test_basis_normalised_by_the_kept_norm(self):
        # V-H-E2-2-5 (e): one precise layer far from the origin; the mutant that normalises the Gram-Schmidt basis by
        # the column norm instead of the kept norm returns 490643621.44 here (exact 490677942.55892223)
        xs, ss = [1000.1153, 1000.1814, 1000.7363], [1e7, 1e-5, 1e7]
        ref = exact_sigma_k(xs, ss)
        self.assertLess(abs(ref / 490677942.55892223 - 1), 1e-15)
        self.assertLess(abs(T.curvature_sigma(xs, ss) / ref - 1), 1e-12)


class FloatRange(unittest.TestCase):
    """V-H-E2-2-3: a point resolution whose 1/sigma^2 underflows or overflows is rejected (exit 2), not a traceback;
    H-E2-OVERFLOW-MOMENTUM: so is a derived momentum result that overflows (exit 2, InputError)."""

    def test_cli_resolution_beyond_the_float_range_is_rejected(self):
        rc, out = cli([0.0, 0.5, 1.0], [1e176, 1e176, 1e176])
        self.assertEqual((rc, out["status"]), (2, "rejected"))
        self.assertIn("floating-point range", json.dumps(out))

    def test_weights_underflowing_against_a_precise_layer_are_rejected(self):
        for ss in ([1e-5, 1e155, 1e155], [1e-200, 1.0, 1.0], [1e170, 1e170, 1e170]):
            with self.subTest(ss=ss):
                with self.assertRaises(T.InputError) as ctx:
                    T.curvature_sigma([0.0, 0.5, 1.0], ss)
                self.assertIn("floating-point range", str(ctx.exception))

    def test_derived_result_overflowing_the_float_range_is_rejected(self):
        # H-E2-OVERFLOW-MOMENTUM: one precise layer among layers at ~1e149 m passes the weight and conditioning
        # checks, but the exact/Gluckstern variance ratio (about 1e310) overflows; exit 2 with a message, no traceback
        for ss in ([1, 1e155, 1e155], [1e155, 1, 1e155], [1e155, 1e155, 1]):
            with self.subTest(ss=ss):
                rc, out = cli([0.0, 0.5, 1.0], ss)
                self.assertEqual((rc, out["status"]), (2, "rejected"))
                self.assertIn("floating-point range", out["error"])
                self.assertIn("derived", out["error"])

    def test_lever_arm_overflowing_the_float_range_is_rejected(self):
        run = subprocess.run([sys.executable, "-B", str(SCRIPT), "momentum", "--positions-m", "0", "0.5", "1",
                              "--point-resolution-um", "10", "--field-tesla", "1", "--x-over-x0", "0", "--charge",
                              "1", "--beta", "1", "--pt", "1", "--lever-arm-m", "1e200"],
                             capture_output=True, text=True, timeout=120)
        out = json.loads(run.stdout)
        self.assertEqual((run.returncode, out["status"]), (2, "rejected"))
        self.assertIn("floating-point range", out["error"])


def cli_args(args):
    run = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True, timeout=120)
    return run.returncode, run.stdout, run.stderr


MOMENTUM_REST = ["--x-over-x0", "0.01", "--pt", "1"]
SCAN_REST = ["--x-over-x0-per-layer", "0.01", "--pt", "1", "--max-relative-resolution", "0.1"]


class FloatRangeRoutes(unittest.TestCase):
    """V-H-E2-OVF-1, -2: inputs at the edge of the floating-point range end in a refusal (exit 2, status rejected,
    a reason), never a traceback. Route 1: every 1/sigma^2 finite but their sum above the double maximum (math.fsum
    raises OverflowError instead of returning inf). Route 2: a denominator that underflows to zero."""

    def assert_refused(self, args, reason):
        rc, stdout, stderr = cli_args(args)
        self.assertNotIn("Traceback", stderr)
        out = json.loads(stdout)
        self.assertEqual((rc, out["status"]), (2, "rejected"))
        self.assertIn(reason, out["error"])

    def test_sum_of_weights_above_the_double_maximum_is_refused_in_momentum_and_scan(self):
        for res in ("1e-148", "1.2e-148"):
            with self.subTest(command="momentum", res=res):
                self.assert_refused(["momentum", "--positions-m", "0", "0.5", "1", "--point-resolution-um", res,
                                     "--field-tesla", "1", "--charge", "1", "--beta", "1", *MOMENTUM_REST],
                                    "sum of 1/sigma^2 finite")
            with self.subTest(command="scan", res=res):
                self.assert_refused(["scan", "--n-layers", "3", "--lever-arm-m", "1", "--point-resolution-um", res,
                                     "--field-tesla", "1", "--charge", "1", "--beta", "1", *SCAN_REST],
                                    "sum of 1/sigma^2 finite")

    def test_position_beyond_the_float_range_names_the_position(self):
        """V-H-E2-OVF-4: a weighted mean of the positions that overflows blames the positions, not the resolutions."""
        self.assert_refused(["momentum", "--positions-m", "1e300", "0.5", "1", "--point-resolution-um", "10",
                             "--field-tesla", "1", "--charge", "1", "--beta", "1", *MOMENTUM_REST],
                            "a layer position is outside the floating-point range")

    def test_underflowing_denominators_are_refused(self):
        mom = ["momentum", "--x-over-x0", "0.01", "--pt", "1"]
        cases = [
            (mom + ["--positions-m", "0", "0.5", "1", "--point-resolution-um", "1e-100", "--field-tesla", "1",
                    "--charge", "1", "--beta", "1", "--lever-arm-m", "1e140"], "exact/Gluckstern variance ratio"),
            (mom + ["--positions-m", "0", "0.5", "1", "--point-resolution-um", "10", "--field-tesla", "1",
                    "--charge", "1", "--beta", "1", "--lever-arm-m", "1e-170"], "lever arm squared"),
            (mom + ["--positions-m", "0", "0.5", "1", "--point-resolution-um", "10", "--field-tesla", "1e-320",
                    "--charge", "1e-10", "--beta", "1"], "z B underflows to zero"),
            (mom + ["--positions-m", "0", "0.5", "1", "--point-resolution-um", "10", "--field-tesla", "1",
                    "--charge", "1", "--beta", "5e-324"], "scattering term"),
            (mom + ["--positions-m", "1e149", "1e155", "1", "--point-resolution-um", "10", "--field-tesla", "1",
                    "--charge", "1", "--beta", "1", "--lever-arm-m", "1e-100"], "maximum detectable rigidity"),
            (mom + ["--positions-m", "0", "1e-200", "2e-200", "--point-resolution-um", "10", "--field-tesla", "1",
                    "--charge", "1", "--beta", "1"], "curvature error"),
            (["impact", "--a-um", "1", "--b-um-gev", "1", "--p-gev", "1e-320", "--theta-deg", "1e-5"],
             "impact-parameter scattering term"),
            (["scan", "--n-layers", "3", "--lever-arm-m", "1", "--point-resolution-um", "10", "--field-tesla", "1",
              "--charge", "5e-324", "--beta", "1", *SCAN_REST], "intrinsic term"),
            (["scan", "--n-layers", "3", "--lever-arm-m", "1e-200", "--point-resolution-um", "1e-100",
              "--field-tesla", "1", "--charge", "1", "--beta", "5e-324", *SCAN_REST], "scattering term"),
        ]
        for args, reason in cases:
            with self.subTest(args=" ".join(args)):
                self.assert_refused(args, reason)

    def test_ordinary_inputs_are_unchanged_by_the_guards(self):
        # a well-inside layout still gives status ok and the exact rational value
        rc, out = cli([0.0, 0.5, 1.0], [10.0, 10.0, 10.0])
        self.assertEqual((rc, out["status"]), (0, "ok"))
        ref = exact_sigma_k([0.0, 0.5, 1.0], [1e-5] * 3)
        self.assertLess(abs(out["intrinsic"]["sigma_curvature_per_m"] / ref - 1), 1e-14)


if __name__ == "__main__":
    unittest.main()

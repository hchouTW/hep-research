"""Limits and intervals do not depend on the unit of the POI (core/stats/intervals.py, likelihood_limits._root_increasing,
resonance_search.py): INTERVALS-POI-UNIT.

Up to 0.93.0 the roots of the asymptotic CLs, CLs+b and power-constrained limits stopped at a fixed length (1e-7) in the
unit of the POI, the default bracket reached at least 10 units, and the grid of the exact Neyman construction had a step of 0.001
units. With 1e-9 POI units per signal event the limits were wrong and the exact interval was empty, with status ok.

Oracles, none of which uses the code under test: the closed form of the profile likelihood of a count with a known
background; SciPy (Poisson density, bounded minimization over the nuisance, brentq) for a background known to 10 %; the
Feldman-Cousins region enumerated here from SciPy's Poisson probabilities. Invariant: a limit divided by the POI value of one signal
event is the same for every unit from 1e-12 to 1e12. Negative control: the old tolerances, rebuilt here, give a wrong limit
and an empty grid at a small unit. All inputs are SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import intervals as iv  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402

HAVE_SCIPY = importlib.util.find_spec("scipy") is not None
NORMAL = NormalDist()
UNITS = (1e-12, 1e-9, 1e-7, 1e-3, 0.37, 1.0, 1e3, 1e7, 1e12)
N, B = 16, 12.0


def count_model(unit, width=None, n=N, b=B, upper=None, form="lognormal"):
    """One bin; unit is the POI value of one signal event; width is the relative error of the background (a factor
    (1 + width)^t with a unit normal t, or the Gaussian form of the model specification)."""
    mods = [] if width is None else [{"type": "constrained-normalization", "parameter": "t"}]
    poi = {"name": "m", "role": "poi", "init": unit, "lower": 0.0}
    if upper is not None:
        poi["upper"] = upper * unit
    doc = {"schema_version": "1.0", "name": "x", "poi": "m",
           "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
           "samples": [{"name": "b", "channel": "c", "yields": [b], "modifiers": mods},
                       {"name": "s", "channel": "c", "yields": [1.0 / unit], "modifiers": [{"type": "poi", "parameter": "m"}]}],
           "constraints": [], "parameters": [poi]}
    if width is not None:
        doc["constraints"].append({"parameter": "t", "form": form, "width": width, "aux_id": "a"})
        doc["parameters"].append({"name": "t", "role": "nuisance", "init": 0.0})
    return doc


def call(tool, command, doc, *args, flag="--model"):
    """(exit code, output) of one run of a tool's main on a document."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "m.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = tool.main([command, flag, str(path), *args])
    return code, json.loads(text.getvalue())


def limits(out, unit) -> dict:
    """The limits of a cls run in signal events."""
    found = {"cls": out["upper_limit"], "clsb": out["clsb_upper_limit"]}
    for kind in ("expected", "expected_clsb"):
        found.update({f"{kind} {band}": v for band, v in out[kind].items()})
    return {k: None if v is None else v / unit for k, v in found.items()}


def p_signal(q, qa):
    """p-value of signal plus background, CCGV 2011 eqs. (59) and (66)."""
    return NORMAL.cdf(-math.sqrt(q)) if q <= qa else NORMAL.cdf(-(q + qa) / (2.0 * math.sqrt(qa)))


def p_background(q, qa):
    """1 - p_background of the background-only hypothesis."""
    return NORMAL.cdf(math.sqrt(qa) - math.sqrt(q)) if q <= qa else NORMAL.cdf((qa - q) / (2.0 * math.sqrt(qa)))


def expected_limits(q_obs, q_asimov, root, cl=0.95) -> dict:
    """The limits of the two statistics by the given root finder root(decreasing f)."""
    alpha, z = 1.0 - cl, NORMAL.inv_cdf(cl)
    found = {"cls": root(lambda m: p_signal(q_obs(m), q_asimov(m)) / p_background(q_obs(m), q_asimov(m)) - alpha),
             "clsb": root(lambda m: p_signal(q_obs(m), q_asimov(m)) - alpha)}
    for band, k in ll.BANDS:
        for kind, size in (("expected", NORMAL.inv_cdf(1.0 - alpha * NORMAL.cdf(k)) + k), ("expected_clsb", z + k)):
            found[f"{kind} {band}"] = root(lambda m, _s=size: _s - math.sqrt(q_asimov(m))) if size > 0 else 0.0
    return found


def closed_form() -> dict:
    """The limits of N events on a known background B from the closed form of q, with a plain bisection."""
    def q(mu, n):
        nu = mu + B
        return 2.0 * (nu - n - n * math.log(nu / n)) if nu > max(n, B) else 0.0

    def root(f):
        lo, hi = 1e-9, 200.0
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
        return lo
    return expected_limits(lambda m: q(m, N), lambda m: q(m, B), root)


def scipy_limits(width=0.1, observed=N, known=B, most=80.0) -> dict:
    """The limits with a background known to width, from SciPy's densities and minimizers."""
    from scipy import optimize, stats

    def profiled(mu, n, aux):
        def nll(t):
            nu = mu + known * (1.0 + width) ** t
            return nu - n * math.log(nu) - stats.norm.logpdf(t, aux) if nu > 0 else math.inf
        r = optimize.minimize_scalar(nll, bounds=(-9.0, 9.0), method="bounded", options={"xatol": 1e-11})
        return r.fun, r.x

    def statistic(n, aux):
        best = optimize.minimize_scalar(lambda m: profiled(m, n, aux)[0], bounds=(0.0, most), method="bounded",
                                        options={"xatol": 1e-10})
        low = min((best.fun, best.x), (profiled(0.0, n, aux)[0], 0.0))
        return lambda m: 0.0 if m <= low[1] else max(0.0, 2.0 * (profiled(m, n, aux)[0] - low[0]))
    t0 = profiled(0.0, observed, 0.0)[1]
    return expected_limits(statistic(observed, 0.0), statistic(known * (1.0 + width) ** t0, t0),
                           lambda f: optimize.brentq(f, 1.0, most, xtol=1e-10))


def old_root_decreasing(f, lo, hi):
    """intervals._root_decreasing up to 0.93.0: a fixed length in the unit of the POI."""
    for _ in range(100):
        m = 0.5 * (lo + hi)
        lo, hi = (m, hi) if f(m) > 0 else (lo, m)
        if hi - lo <= 1e-7 * max(1.0, abs(m)):
            break
    return 0.5 * (lo + hi)


def region(s, b, cl):
    """The Feldman-Cousins acceptance region at signal s, enumerated from SciPy's Poisson probabilities."""
    from scipy import stats
    counts = range(120)
    p, best = stats.poisson.pmf(counts, s + b), stats.poisson.pmf(counts, [max(n, b) for n in counts])
    total, accepted = 0.0, set()
    for n in sorted(counts, key=lambda k: (-p[k] / best[k], k)):
        accepted.add(n)
        total += p[n]
        if total >= cl:
            return accepted
    raise AssertionError("the enumeration ends below the confidence level")


class AsymptoticLimits(unittest.TestCase):
    def check(self, out, unit, reference, tol):
        found = limits(out, unit)
        self.assertEqual(set(found), set(reference))
        for name, v in reference.items():
            self.assertIsNotNone(found[name], (unit, name))
            self.assertLessEqual(abs(found[name] - v), tol * max(v, 1.0), (unit, name, found[name], v))

    def test_known_background_equals_the_closed_form_in_every_unit(self):
        reference = closed_form()
        for unit in UNITS:
            with self.subTest(unit=unit):
                code, out = call(iv, "cls", count_model(unit))
                self.assertEqual((code, out["status"]), (0, "ok"), out.get("error"))
                self.check(out, unit, reference, 1e-6)

    @unittest.skipUnless(HAVE_SCIPY, "the oracle needs SciPy")
    def test_uncertain_background_equals_scipy_in_every_unit(self):
        reference = scipy_limits()
        for unit in UNITS:
            for args in ((), ("--poi-range", "0", repr(30.0 * unit))):
                with self.subTest(unit=unit, args=args):
                    code, out = call(iv, "cls", count_model(unit, 0.1), *args)
                    self.assertEqual((code, out["status"]), (0, "ok"), out.get("error"))
                    self.check(out, unit, reference, 2e-6)
                    code, out = call(iv, "pcl", count_model(unit, 0.1), *args)
                    self.assertEqual((code, out["status"]), (0, "ok"), out.get("error"))
                    self.assertAlmostEqual(out["upper_limit"] / unit, reference["clsb"], delta=2e-5)
                    self.assertAlmostEqual(out["power_constraint"] / unit, reference["expected_clsb -1sigma"], delta=1e-5)

    def test_limits_scale_with_the_unit(self):
        for width in (None, 0.1):
            reference = limits(call(iv, "cls", count_model(1.0, width))[1], 1.0)
            for unit in UNITS:
                with self.subTest(width=width, unit=unit):
                    code, out = call(iv, "cls", count_model(unit, width))
                    self.assertEqual(code, 0, out.get("error"))
                    self.check(out, unit, reference, 1e-6)

    def test_ordinary_results_stay(self):
        """The values of 0.93.0 at one signal event per unit (n 16, b 12 +- 10 %)."""
        found = limits(call(iv, "cls", count_model(1.0, 0.1, form="gaussian"))[1], 1.0)
        for name, v in {"cls": 12.2348668, "clsb": 11.7447805, "expected median": 8.5195, "expected_clsb median": 6.9739}.items():
            self.assertAlmostEqual(found[name], v, delta=1e-4 if "median" in name else 2e-6)

    def test_the_bracket_stays_inside_the_bounds_of_the_poi(self):
        free = limits(call(iv, "cls", count_model(1.0, 0.1))[1], 1.0)
        for unit in (1e-9, 1.0, 1e9):
            code, out = call(iv, "cls", count_model(unit, 0.1, upper=20.0))
            self.assertEqual(code, 0, out)
            self.assertAlmostEqual(out["upper_limit"] / unit, free["cls"], delta=1e-5)

    @unittest.skipUnless(HAVE_SCIPY, "the oracle needs SciPy")
    def test_a_limit_far_above_the_fixed_nuisance_scale(self):
        """9000 events on 10000 +- 40 %: the limit is 40 times the Poisson error, null with status ok up to 0.93.0."""
        reference = scipy_limits(0.4, 9000, 1e4, 9e3)
        for unit in (1.0, 1e-9):
            code, out = call(iv, "cls", count_model(unit, 0.4, n=9000, b=1e4))
            self.assertEqual((code, out["status"]), (0, "ok"))
            self.check(out, unit, reference, 1e-5)

    def test_a_limit_beyond_the_range_is_not_ok(self):
        for unit in (1e-9, 1.0, 1e9):
            code, out = call(iv, "pcl", count_model(unit, 0.1), "--poi-range", "0", repr(0.1 * unit))
            self.assertEqual((code, out["status"], out["upper_limit"]), (3, "incomplete", None))

    def test_negative_control_the_old_tolerance_is_wrong_at_a_small_unit(self):
        reference = closed_form()["expected_clsb median"]
        size = NORMAL.inv_cdf(0.95)

        def f(m, unit):
            nu = m / unit + B
            return size - math.sqrt(2.0 * (nu - B - B * math.log(nu / B)))
        self.assertAlmostEqual(old_root_decreasing(lambda m: f(m, 1.0), 0.0, 640.0), reference, delta=1e-6)
        unit = 1e-9
        self.assertGreater(abs(old_root_decreasing(lambda m: f(m, unit), 0.0, 640.0) / unit - reference), 0.1 * reference)
        self.assertAlmostEqual(iv._root_decreasing(lambda m: f(m, unit), 0.0, 640.0) / unit, reference, delta=1e-6)

    def test_roots_are_relative(self):
        for unit in UNITS:
            for hi in (3.0 * unit, 1e6 * unit):
                self.assertAlmostEqual(ll._root_increasing(lambda m: m / unit - math.pi, 0.0, hi) / unit, math.pi, delta=1e-6)
                self.assertAlmostEqual(iv._root_decreasing(lambda m: math.pi - m / unit, 0.0, 10.0 * hi) / unit, math.pi,
                                       delta=1e-6)
            self.assertAlmostEqual(ll._root_increasing(lambda m: math.atan(m / unit - math.pi), 0.0, max(1.0, 9.0 * unit)) / unit,
                                   math.pi, delta=1e-6)

    def test_multibin_limits_of_a_tiny_signal(self):
        def run(unit):
            doc = {"bins": [{"n": n, "b": b, "s": s / unit} for n, b, s in ((12, 10.0, 2.0), (9, 8.0, 3.0))]}
            return call(ll, "multibin-limit", doc, "--toys", "0", "--seed", "1", flag="--input")
        reference = run(1.0)[1]
        for unit in (1e-5, 1e7, 1e12, 1e16):
            code, out = run(unit)
            self.assertEqual(code, 0, out)
            self.assertAlmostEqual(out["asymptotic_observed_cls_upper_limit"] / unit,
                                   reference["asymptotic_observed_cls_upper_limit"], delta=1e-5)


class NeymanGrids(unittest.TestCase):
    def test_exact_interval_scales_with_the_unit(self):
        for n, b, args in ((N, B, ("--plain-construction",)), (N, B, ()), (4, 3.0, ("--plain-construction", "--cl", "0.9"))):
            reference = call(iv, "neyman", count_model(1.0, n=n, b=b), *args)[1]["interval"]
            for unit in (1e-12, 1e-5, 1e-3, 0.37) if args else (1e-9,):
                code, out = call(iv, "neyman", count_model(unit, n=n, b=b), *args)
                self.assertEqual((code, out["status"]), (0, "ok"), out.get("error"))
                self.assertIsNotNone(out["interval"]["lower"], (n, unit))
                for end in ("lower", "upper"):
                    self.assertAlmostEqual(out["interval"][end] / unit, reference[end], delta=1e-6, msg=(n, unit))

    def test_a_large_unit_ends_with_the_same_interval(self):
        reference = call(iv, "neyman", count_model(1.0), "--plain-construction")[1]["interval"]
        for unit in (1e3, 1e12):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "m.json"
                path.write_text(json.dumps(count_model(unit)), encoding="utf-8")
                try:
                    done = subprocess.run([sys.executable, "-I", iv.__file__, "neyman", "--model", str(path),
                                           "--plain-construction"], capture_output=True, text=True, timeout=60)
                except subprocess.TimeoutExpired:
                    self.fail(f"no end within 60 s at {unit:g} POI units per event")
            interval = json.loads(done.stdout)["interval"]
            for end in ("lower", "upper"):
                self.assertAlmostEqual(interval[end] / unit, reference[end], delta=1e-6)

    def test_published_interval_in_a_small_unit(self):
        """Feldman and Cousins 1998, Table IV: n 4, b 3 at 90 % CL gives [0.00, 5.60]."""
        interval = call(iv, "neyman", count_model(1e-9, n=4, b=3.0), "--cl", "0.9")[1]["interval"]
        self.assertAlmostEqual(interval["lower"] / 1e-9, 0.0, delta=0.01)
        self.assertAlmostEqual(interval["upper"] / 1e-9, 5.60, delta=0.01)

    @unittest.skipUnless(HAVE_SCIPY, "the oracle needs SciPy")
    def test_plain_interval_equals_the_enumeration(self):
        accepted = [k for k in range(1200) if N in region(0.01 * k, B, 0.6827)]
        for unit in (1e-9, 1.0, 1e6):
            interval = call(iv, "neyman", count_model(unit), "--plain-construction")[1]["interval"]
            self.assertIsNotNone(interval["lower"], unit)
            self.assertAlmostEqual(interval["lower"] / unit, 0.01 * accepted[0], delta=0.0101)
            self.assertAlmostEqual(interval["upper"] / unit, 0.01 * accepted[-1], delta=0.0101)

    def test_negative_control_the_old_step_accepts_nothing(self):
        """A grid of 0.001 POI units at 1e-5 units per event: 0, 100, 200 signal events."""
        ordering = iv.xp.select(iv.xp.registry(), "ordering", "feldman-cousins", params={"background": B}, options={},
                                error=ValueError)
        member = iv._Membership(ordering, 0.6827)
        self.assertFalse(any(member.accepts(N, 0.001 * k / 1e-5, B) for k in range(3)))
        self.assertTrue(member.accepts(N, 4.0, B))

    def test_an_explicit_step_is_used_or_refused(self):
        for unit in (1e-9, 0.2, 1.0, 1e6):
            code, out = call(iv, "neyman", count_model(unit), "--step", repr(0.05 * unit), "--plain-construction")
            self.assertEqual(code, 0, out)
            self.assertEqual(out["exact"]["grid_step"], 0.05 * unit)
            steps = out["interval"]["upper"] / (0.05 * unit)
            self.assertAlmostEqual(steps, round(steps), delta=1e-6)
            for wrong in (0.2 * unit, 1e-6 * unit, 0.0, -unit):
                code, out = call(iv, "neyman", count_model(unit), f"--step={wrong!r}")
                self.assertEqual((code, out["status"]), (2, "rejected"))
                self.assertIn("signal events", out["error"])

    def test_an_empty_interval_is_not_ok(self):
        code, out = call(iv, "neyman", count_model(1.0, n=0, b=3.0), "--ordering", "upper", "--cl", "0.9")
        self.assertEqual((code, out["status"], out["empty"]), (3, "incomplete", True))
        self.assertIn("empty-interval", out["incomplete_reasons"])
        # a toy grid that lies wholly above the interval accepts nothing
        code, out = call(iv, "neyman", count_model(1.0, 0.1), "--toys", "50", "--seed", "1", "--ensemble",
                         "conditional-fixed-aux", "--poi-range", "40", "60", "--points", "3")
        self.assertEqual((code, out["status"], out["empty"]), (3, "incomplete", True))
        self.assertIn("empty-interval", out["incomplete_reasons"])

    def test_toy_grids_scale_with_the_unit(self):
        def run(command, unit):
            code, out = call(iv, command, count_model(unit, 0.1), "--toys", "60", "--seed", "3", "--ensemble",
                             "conditional-fixed-aux", "--poi-range", "0", repr(30.0 * unit), "--points", "7")
            self.assertEqual(code, 0, out)
            ends = out["interval"] if command == "neyman" else {"upper": out["upper_limit"], "clsb": out["clsb_upper_limit"]}
            return {k: v / unit for k, v in ends.items()}
        for command in ("neyman", "cls"):
            reference = run(command, 1.0)
            for unit in (1e-12, 1e12):
                for name, v in run(command, unit).items():
                    self.assertAlmostEqual(v, reference[name], delta=1e-6, msg=(command, unit, name))


@unittest.skipUnless(HAVE_SCIPY, "resonance_search.py needs NumPy and SciPy")
class CouplingGrid(unittest.TestCase):
    def test_a_grid_value_on_the_positivity_bound_scales_with_the_unit(self):
        """b - 3.7 g = 0 at the end of g_range: the end may move inside by rounding only (1e-9 relative)."""
        sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))
        import resonance_search
        for b, i in ((4.1, 3.7),):
            for unit in (1e-12, 1.0, 1e6):
                doc = {"background": [b, 20.0], "observed": [3, 21], "signal": [0.0, 0.0],
                       "interference": [-i / unit, 3.0 / unit], "g_range": [-2.0 * unit, b / i * unit]}
                code, out = call(resonance_search, "interference-interval", doc, "--construction", "fc", "--toys", "5", "--seed",
                                 "3", "--ensemble", "plug-in", "--theta-gen", "{}", "--points", "3", flag="--input")
                self.assertEqual(code, 0, out)
                self.assertLessEqual(abs(out["rows"][-1]["g"] / unit / (b / i) - 1.0), 2e-9, (b, unit))


if __name__ == "__main__":
    unittest.main()

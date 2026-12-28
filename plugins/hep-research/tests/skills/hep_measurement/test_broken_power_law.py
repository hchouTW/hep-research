"""ANA-P2-4: continuous broken power law with a free break. Synthetic spectrum from
skills/hep-measurement/assets/cosmic-ray-spectrum.example.json (indices 2.7 / 3.1, break 4e15), toys seeded."""
import json
import math
import random
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / 'skills' / 'hep-measurement' / 'scripts'
ASSET = ROOT / 'skills' / 'hep-measurement' / 'assets' / 'cosmic-ray-spectrum.example.json'
sys.path.insert(0, str(SCRIPTS))
from cr_spectrum_powerlaw_fit import broken_log_flux, fit_spectrum  # noqa: E402

DOC = json.loads(ASSET.read_text(encoding='utf-8'))
TRUE = DOC['generated_from']
POINTS = DOC['points']


class BrokenPowerLawTests(unittest.TestCase):
    def test_exact_spectrum_is_recovered(self):
        out = fit_spectrum(POINTS, 'broken')
        self.assertAlmostEqual(out['index_below'], TRUE['index_below_break'], places=8)
        self.assertAlmostEqual(out['index_above'], TRUE['index_above_break'], places=8)
        self.assertAlmostEqual(out['break_energy'] / TRUE['break_energy_ev'], 1.0, places=6)

    def test_model_is_continuous_at_the_break(self):
        for s in (None, 0.2):
            eb = 4e15
            lo = broken_log_flux(eb * (1 - 1e-12), 1.0, 2.7, 3.1, eb, s)
            hi = broken_log_flux(eb * (1 + 1e-12), 1.0, 2.7, 3.1, eb, s)
            self.assertLess(abs(lo - hi), 1e-9)

    def test_toys_recover_indices_and_break_within_two_sigma(self):
        rng = random.Random(20261013)
        rel = 0.05
        pulls = {'index_below': [], 'index_above': [], 'break': []}
        for _ in range(200):
            toy = [[e, f * (1 + rel * rng.gauss(0, 1)), f * rel] for e, f in POINTS]
            out = fit_spectrum(toy, 'broken')
            self.assertIsNotNone(out['p_value'])
            pulls['index_below'].append((out['index_below'] - TRUE['index_below_break']) / out['index_below_uncertainty'])
            pulls['index_above'].append((out['index_above'] - TRUE['index_above_break']) / out['index_above_uncertainty'])
            pulls['break'].append((math.log(out['break_energy'] / TRUE['break_energy_ev']))
                                  / out['log_break_energy_uncertainty'])
        for name, values in pulls.items():
            with self.subTest(name=name):
                inside = sum(1 for v in values if abs(v) < 2) / len(values)
                self.assertGreater(inside, 0.85, inside)
                self.assertLess(abs(sum(values) / len(values)), 0.5)

    def test_chi2_pvalue_and_break_label(self):
        toy = [[e, f, 0.05 * f] for e, f in POINTS]
        out = fit_spectrum(toy, 'broken')
        self.assertAlmostEqual(out['chi2'], 0.0, places=6)
        self.assertEqual(out['ndf'], len(POINTS) - 4)
        self.assertIn('global_significance.py', out['break_test']['label'])
        self.assertGreater(out['break_test']['delta_chi2_vs_single'], 0)

    def test_covariance_asymmetric_errors_pivot_and_edges(self):
        n = len(POINTS)
        cov = [[(0.05 * POINTS[i][1]) ** 2 if i == j else 0.0 for j in range(n)] for i in range(n)]
        a = fit_spectrum([[e, f, 0.05 * f] for e, f in POINTS], 'broken', pivot=1e15)
        b = fit_spectrum([[e, f] for e, f in POINTS], 'broken', covariance=cov, pivot=1e15)
        # the linearized covariance has a central finite-difference column in log E_b (h = 1e-6), so the two paths
        # agree to about eps/h relative: about 1e-8 on the supported Pythons (3.13+). Historical: 9e-8 was seen on 3.11,
        # before float sum() became compensated in 3.12; 3.11 is no longer supported and the tolerance is unchanged.
        self.assertAlmostEqual(a['index_below_uncertainty'], b['index_below_uncertainty'],
                               delta=1e-6 * a['index_below_uncertainty'])
        c = fit_spectrum([[e, f, 0.04 * f, 0.06 * f] for e, f in POINTS], 'broken')
        self.assertAlmostEqual(c['index_below'], 2.7, places=6)
        self.assertGreater(a['pivot']['flux_relative_uncertainty'], 0)
        edges = [[e / 1.1, e * 1.1] for e, _ in POINTS]
        lw = fit_spectrum([[e, f, 0.05 * f] for e, f in POINTS], 'broken', edges=edges, bin_centre='lafferty-wyatt')
        self.assertEqual(len(lw['point_energies']), n)

    def test_smooth_break_and_cli(self):
        out = fit_spectrum(POINTS, 'smooth-broken', smoothness=0.05)
        self.assertAlmostEqual(out['index_below'], 2.7, delta=0.05)
        p = subprocess.run([sys.executable, '-I', str(SCRIPTS / 'cr_spectrum_powerlaw_fit.py'), '--input', str(ASSET),
                            '--free-break', '--pivot', '1e15'], capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(json.loads(p.stdout)['break_free'])


def bin_mean(g, lo, hi):
    """Mean of E^-g over [lo, hi], closed form."""
    if g == 1.0:
        return math.log(hi / lo) / (hi - lo)
    return (hi ** (1 - g) - lo ** (1 - g)) / ((1 - g) * (hi - lo))


def exact_centre(g, lo, hi):
    """Lafferty-Wyatt energy of E^-g: x^-g = mean; its limit for g -> 0 is ln x = mean of ln E."""
    if g == 0.0:
        return math.exp((hi * math.log(hi) - lo * math.log(lo)) / (hi - lo) - 1)
    return bin_mean(g, lo, hi) ** (-1 / g)


class LaffertyWyattTests(unittest.TestCase):
    """Bin centres of rising, flat, index-1 and falling spectra: the closed form of a power law, and SciPy for a peak."""
    INDICES = (-3.0, -1.0, -0.2, -1e-3, 0.0, 1e-3, 0.5, 1 - 1e-9, 1.0, 1 + 1e-6, 2.0, 2.7, 4.0)
    EDGES = [1.0, 1.2, 1.5, 2.0, 3.0, 5.0, 9.0]

    def fit(self, g, unit=1.0):
        bins = [[a * unit, b * unit] for a, b in zip(self.EDGES, self.EDGES[1:])]
        points = [[math.sqrt(a * b), bin_mean(g, a, b), 0.01 * bin_mean(g, a, b)] for a, b in bins]
        return fit_spectrum(points, 'single', edges=bins, bin_centre='lafferty-wyatt'), bins

    def test_index_and_centres_closed_form(self):
        for g in self.INDICES:
            with self.subTest(index=g):
                out, bins = self.fit(g)
                self.assertAlmostEqual(out['index'], g, delta=1e-4)
                self.assertLess(out['chi2'], 1e-3)
                for got, (a, b) in zip(out['point_energies'], bins):
                    self.assertAlmostEqual(got / exact_centre(round(g, 5) if abs(g - 1) < 1e-4 else g, a, b), 1.0, delta=1e-4)

    def test_centres_against_sympy(self):
        # SymPy integrates J = E^-g over the bin and solves J(x) = mean
        try:
            import sympy as sp
        except ImportError:
            self.skipTest('SymPy is needed')
        e, x = sp.symbols('e x', positive=True)
        for g in (sp.Integer(-2), sp.Integer(-1), sp.Integer(1), sp.Integer(2)):
            out, bins = self.fit(float(g))
            for got, (a, b) in zip(out['point_energies'], bins):
                with self.subTest(index=int(g), bin=(a, b)):
                    lo, hi = sp.nsimplify(a), sp.nsimplify(b)
                    want = sp.solve(sp.Eq(x ** -g, sp.integrate(e ** -g, (e, lo, hi)) / (hi - lo)), x)
                    self.assertAlmostEqual(got / float(want[0]), 1.0, delta=1e-4)

    def test_energy_unit_does_not_matter(self):
        for g in (-1.0, 0.0, 2.7):
            ref = self.fit(g)[0]['index']
            for unit in (1e-6, 1e9):
                with self.subTest(index=g, unit=unit):
                    self.assertAlmostEqual(self.fit(g, unit)[0]['index'], ref, delta=1e-8)

    def test_mirror_of_a_falling_spectrum(self):
        # J(E) rising: the bin average equals J at a point inside the bin, never at an edge
        out, bins = self.fit(-1.0)
        for x, (a, b) in zip(out['point_energies'], bins):
            self.assertAlmostEqual(x, (a + b) / 2, delta=1e-5 * b)  # J = E: the arithmetic mean

    def test_peak_inside_a_bin_against_scipy(self):
        # J rises as E^1.5 up to E = 3 and falls as E^-2.5 above; bin means by quadrature, centres by a root search
        try:
            from scipy import integrate, optimize
        except ImportError:
            self.skipTest('SciPy is needed')

        def flux(e):
            return (e / 3.0) ** (1.5 if e < 3.0 else -2.5)
        edges = [1.0, 1.3, 1.7, 2.2, 3.6, 5.0, 7.0, 10.0]
        bins = [[a, b] for a, b in zip(edges, edges[1:])]
        means = [integrate.quad(flux, a, b, points=[3.0] if a < 3 < b else None, epsabs=0, epsrel=1e-12)[0] / (b - a) for a, b in bins]
        out = fit_spectrum([[math.sqrt(a * b), m, 0.01 * m] for (a, b), m in zip(bins, means)], 'broken', break_energy=3.0,
                           edges=bins, bin_centre='lafferty-wyatt')
        self.assertAlmostEqual(out['index_below'], -1.5, delta=1e-3)
        self.assertAlmostEqual(out['index_above'], 2.5, delta=1e-3)
        for x, (a, b), m in zip(out['point_energies'], bins, means):
            roots = [optimize.brentq(lambda e: flux(e) - m, lo, hi) for lo, hi in ((a, min(b, 3.0)), (max(a, 3.0), b))
                     if lo < hi and (flux(lo) - m) * (flux(hi) - m) < 0]
            want = min(roots, key=lambda v: abs(math.log(v) - 0.5 * math.log(a * b)))
            self.assertAlmostEqual(x / want, 1.0, delta=1e-4)

    def test_control_a_falling_bisection_ends_on_the_edge_of_a_rising_spectrum(self):
        # negative control: the old rule "J above the mean: go up" on J = E in [1, 9]
        a, b = 1.0, 9.0
        for _ in range(100):
            mid = math.sqrt(a * b)
            a, b = (mid, b) if mid > 5.0 else (a, mid)
        self.assertAlmostEqual(math.sqrt(a * b), 1.0, delta=1e-9)
        self.assertGreater(exact_centre(-1.0, 1.0, 9.0), 4.9)


class BreakAtTheSearchLimitTests(unittest.TestCase):
    """A free break is searched between the second and the second last energy. A best value at an end of that range is
    not a fitted break: a sharp break anywhere between the last two points describes the data equally well."""
    ENERGIES = [10 * 2 ** (k / 2) for k in range(14)]

    def points(self, eb, energies=None, unit=1.0):
        return [[e * unit, 1e-4 * (e / eb) ** (-2.0 if e < eb else -2.8), 1e-6 * (e / eb) ** (-2.0 if e < eb else -2.8)]
                for e in energies or self.ENERGIES]

    def test_break_before_the_second_point_is_not_printed(self):
        for eb, side, other in ((11.0, 'lower', 'above'), (800.0, 'upper', 'below')):
            with self.subTest(true_break=eb):
                out = fit_spectrum(self.points(eb), 'broken')
                self.assertIsNone(out['break_energy'], out['break_energy'])
                self.assertIsNone(out['log_break_energy_uncertainty'])
                self.assertIsNone(out['index_below' if side == 'lower' else 'index_above'])
                self.assertEqual(out['break_at_search_limit'], side)
                self.assertAlmostEqual(out['index_' + other], 2.8 if side == 'lower' else 2.0, places=6)

    def test_other_index_is_the_power_law_fit_of_its_own_points(self):
        # closed form: the lone point beyond the limit is fitted exactly by its own index, so the other side is the
        # straight line in log-log of the remaining points, by numpy.polyfit
        try:
            import numpy as np
        except ImportError:
            self.skipTest('NumPy is needed')
        rng = random.Random(4)
        pts = [[e, j * (1 + 0.01 * rng.gauss(0, 1)), s] for e, j, s in self.points(11.0)]
        out = fit_spectrum(pts, 'broken')
        x, y = np.log([p[0] for p in pts[1:]]), np.log([p[1] for p in pts[1:]])
        w = np.array([p[1] / p[2] for p in pts[1:]])
        slope, cov = np.polyfit(x, y, 1, w=w, cov='unscaled')
        self.assertEqual(out.get('break_at_search_limit'), 'lower')
        self.assertAlmostEqual(out['index_above'], -slope[0], places=8)
        self.assertAlmostEqual(out['index_above_uncertainty'], math.sqrt(cov[0, 0]), places=8)

    def test_degenerate_break_against_sympy(self):
        # SymPy solves for the index below that puts the first point on the curve for any break before the second point:
        # a solution exists for each, so the data hold no value of the break or of that index
        try:
            import sympy as sp
        except ImportError:
            self.skipTest('SymPy is needed')
        g1, eb = sp.symbols('g1 eb', positive=True)
        # J(10) = (10/eb)^-g1 (eb/11)^(-14/5) = (10/11)^-2 for the true break 11 and indices 2 and 14/5
        sol = sp.solve(sp.Eq(-g1 * sp.log(10 / eb) - sp.Rational(14, 5) * sp.log(eb / 11), -2 * sp.log(sp.Rational(10, 11))), g1)
        self.assertEqual(len(sol), 1)
        values = [float(sol[0].subs(eb, v)) for v in (11, 12, 14)]
        self.assertAlmostEqual(values[0], 2.0, places=9)
        self.assertGreater(values[2] - values[0], 0.5)
        out = fit_spectrum(self.points(11.0), 'broken')
        self.assertIsNone(out['index_below'], f"printed {out['index_below']}, solutions {values}")
        self.assertIsNone(out['break_energy'])

    def test_profile_against_scipy_least_squares(self):
        # numerical: chi2 profiled by scipy.optimize over log A, g1, g2 with the break held; flat below the second point
        try:
            import numpy as np
            from scipy import optimize
        except ImportError:
            self.skipTest('SciPy is needed')
        pts = self.points(11.0)
        x, y, w = np.log([p[0] for p in pts]), np.log([p[1] for p in pts]), np.array([p[1] / p[2] for p in pts])

        def chi2(eb):
            d = x - math.log(eb)
            return 2 * optimize.least_squares(lambda t: w * (t[0] - np.where(d < 0, t[1], t[2]) * d - y), [math.log(1e-4), 2, 3],
                                              xtol=1e-15, ftol=1e-15, gtol=1e-15).cost
        self.assertLess(max(chi2(v) for v in (10.5, 11.0, 12.0, 13.0, 14.142)), 1e-6)
        self.assertGreater(chi2(16.0), 1.0)
        self.assertIsNone(fit_spectrum(pts, 'broken')['break_energy'])  # not one of the equally good values

    def test_inner_break_is_unchanged_in_every_energy_unit(self):
        for unit in (1e-6, 1.0, 1e9):
            out = fit_spectrum(self.points(60.0, unit=unit), 'broken')
            self.assertAlmostEqual(out['break_energy'] / (60.0 * unit), 1.0, places=6)
            self.assertNotIn('break_at_search_limit', out)
            self.assertNotIn('warnings', out)
            self.assertIsNone(fit_spectrum(self.points(11.0, unit=unit), 'broken')['break_energy'])

    def test_pivot_beyond_the_limit_has_no_flux(self):
        out = fit_spectrum(self.points(11.0), 'broken', pivot=12.0)
        self.assertIsNone(out['pivot']['flux'])
        self.assertAlmostEqual(fit_spectrum(self.points(11.0), 'broken', pivot=100.0)['pivot']['flux'] / (1e-4 * (100 / 11) ** -2.8),
                               1.0, places=6)

    def test_open_interval_is_told(self):
        pts = [[e, j, 0.2 * j] for e, j, _ in self.points(17.0)]
        out = fit_spectrum(pts, 'broken')
        self.assertIsNotNone(out['break_energy'])
        self.assertIn('lower limit', out['warnings'][0])

    def test_cli_exit_code(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for eb, code in ((11.0, 3), (60.0, 0)):
                path = Path(d) / 'in.json'
                path.write_text(json.dumps({'points': self.points(eb)}), encoding='utf-8')
                p = subprocess.run([sys.executable, '-I', str(SCRIPTS / 'cr_spectrum_powerlaw_fit.py'), '--input', str(path),
                                    '--free-break'], capture_output=True, text=True, timeout=120)
                self.assertEqual(p.returncode, code, p.stderr)
                self.assertEqual(json.loads(p.stdout)['break_energy'] is None, code == 3)

    def test_control_a_break_at_the_second_point_fits_as_well_as_the_true_one(self):
        # negative control: chi2 alone cannot reject the limit, which is why the old output looked like a good fit
        fixed = [fit_spectrum(self.points(11.0), 'broken', break_energy=v)['chi2'] for v in (11.0, self.ENERGIES[1])]
        self.assertLess(max(fixed), 1e-12)


if __name__ == '__main__':
    unittest.main()

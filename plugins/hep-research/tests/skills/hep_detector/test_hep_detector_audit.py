"""Regression tests for the second-pass (V4) audit of the hep-detector scripts.

Added from the hep-detector audit appendix (2026-10-13); every class passes since the
fixes of DR-WP1 and DR-WP2. AuditFollowUpTests covers the second-pass findings (N-*) that the
appendix only sketched.

Each test pins one confirmed defect (IDs as in V4_E.md) and states the intended
behaviour after the fix. Expected numbers were computed independently (closed forms,
numpy lstsq, scipy brentq / beta.ppf, PDG tables) and are hard-coded here.
Standard library only; synthetic inputs only.

Place in tests/skills/hep_detector/ to run with the suite; from the work dir set
HEP_PLUGIN to the plugin root.
"""
import decimal
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(os.environ.get('HEP_PLUGIN') or Path(__file__).resolve().parents[3])
SCRIPTS = PLUGIN / 'skills' / 'hep-detector' / 'scripts'
ASSETS = PLUGIN / 'skills' / 'hep-detector' / 'assets'
sys.path.insert(0, str(SCRIPTS))
import calorimeter_resolution  # noqa: E402
import multiple_scattering  # noqa: E402
import pid_separation_power  # noqa: E402
import xmax_gaisser_hillas  # noqa: E402

# Hang guard for the script subprocesses (E-X1: the unfixed xmax script never finished). It is not a
# speed requirement: 10 s failed on loaded batch nodes for scripts that take about 1 s alone (2026-12-07,
# hep-statistics campaigns), so the guard is 60 s; a hang still fails.
TIMEOUT_S = 60


def _reject_constant(name):
    raise ValueError(f'non-standard JSON constant {name}')


def strict_json(text):
    return json.loads(text, parse_constant=_reject_constant)


def run(testcase, script, *args):
    try:
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPTS / script), *map(str, args)],
                              capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        testcase.fail(f'{script} {args} did not finish within {TIMEOUT_S} s')


def run_json(testcase, script, *args, returncode=0):
    proc = run(testcase, script, *args)
    testcase.assertNotIn('Traceback', proc.stderr)
    testcase.assertEqual(proc.returncode, returncode, proc.stderr[-400:] or proc.stdout[-400:])
    return strict_json(proc.stdout)


class _TempFiles:
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, payload):
        path = self.tmp / name
        path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding='utf-8')
        return path


# --------------------------------------------------------------------- E-X1, E-X2, N-X1
class GaisserHillasBracketingTests(unittest.TestCase):
    def test_huge_x_max_terminates(self):
        """E-X1: x_max = 1e20 hung forever (upper += step is a no-op). After the fix the
        script must finish: either a JSON error (exit 1) or a correct width. For
        x_max >> lambda the profile is Gaussian with sigma^2 = lambda (x_max - x0), so
        FWHM = 2 sqrt(2 ln2 * 60 * (1e20 + 60)) = 1.8240358e11 g/cm^2."""
        proc = run(self, 'xmax_gaisser_hillas.py', '--n-max', '1', '--x-max', '1e20',
                   '--x0', '-60', '--lambda-param', '60')
        self.assertNotIn('Traceback', proc.stderr)
        payload = strict_json(proc.stdout)
        # The fix computes the width (VALIDATION DR-WP1-02: FWHM 1.824036e11 in 0.03 s); a refusal (exit 1) would
        # also have ended the hang but is not the fixed behavior, so it fails here.
        self.assertEqual(proc.returncode, 0, msg=payload)
        fwhm_gauss = 2.0 * math.sqrt(2.0 * math.log(2.0) * 60.0 * (1e20 + 60.0))  # Gaussian limit, computed here
        self.assertAlmostEqual(payload['half_maximum_depths']['full_width_half_maximum'],
                               fwhm_gauss, delta=1e-4 * fwhm_gauss)

    def test_falling_edge_for_large_lambda(self):
        """Guard for the new bracketing: lambda=3e5 g/cm^2, x_max=750, x0=-60 has its
        falling half maximum at 213208.505291 (scipy brentq). Passes today; must keep
        passing with the multiplicative step."""
        payload = run_json(self, 'xmax_gaisser_hillas.py', '--n-max', '1', '--x-max', '750',
                           '--x0', '-60', '--lambda-param', '3e5')
        self.assertAlmostEqual(payload['half_maximum_depths']['falling_edge'], 213208.505291,
                               delta=1e-3)

    def test_wide_profile_is_not_refused_by_the_fixed_cap(self):
        """N-X2: the guard upper > x_max + 1e6 refuses a valid profile whose falling half
        maximum lies more than 1e6 g/cm^2 past x_max. x_max=5e6, x0=-60, lambda=2e5:
        falling edge 6271594.238044 (scipy brentq on the log1p form)."""
        payload = run_json(self, 'xmax_gaisser_hillas.py', '--n-max', '1', '--x-max', '5e6',
                           '--x0', '-60', '--lambda-param', '2e5')
        self.assertAlmostEqual(payload['half_maximum_depths']['falling_edge'], 6271594.238044,
                               delta=1e-3)

    def test_tiny_lambda_names_the_cause(self):
        """E-X2: lambda = 1e-300 gave 'math range error'."""
        proc = run(self, 'xmax_gaisser_hillas.py', '--n-max', '1', '--x-max', '750',
                   '--x0', '-60', '--lambda-param', '1e-300')
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('lambda', strict_json(proc.stdout)['error'])

    def test_profile_is_accurate_far_from_the_origin(self):
        """N-X1: exponent*log(base) + (x_max-X)/lambda cancels catastrophically when
        x_max >> lambda. With u = (X-x_max)/(x_max-x0), N/N_max = exp(e (log1p(u) - u)).
        For x_max=1e15, X=x_max+3e8, lambda=60: 0.47236662355903 (current: 0.47200, -8e-4)."""
        value = xmax_gaisser_hillas.gaisser_hillas(1e15 + 3e8, 1.0, 1e15, -60.0, 60.0)
        self.assertAlmostEqual(value, 0.47236662355903103, delta=1e-9)


class GaisserHillasPropertyTests(unittest.TestCase):
    """sci-fix DR-WP1-02 (axis C): the profile on a grid of x_max (750 to 1e15 g/cm^2), lambda (20 to 3e4) and depths
    x_max + t sigma (sigma = sqrt(lambda (x_max - x0)), t = -3..3) against the textbook form
    N_max ((X - x0)/(x_max - x0))^((x_max - x0)/lambda) exp((x_max - X)/lambda) in 60-digit decimal arithmetic,
    written here (no cancellation at that precision). Located source of the form: Pierre Auger Collaboration, JCAP 03
    (2019) 018, arXiv:1811.04660, eq. (2.1), p. 3 (extensive-air-showers.md). Invariants: N(x_max) = N_max, N <= N_max, and the half-maximum
    depths bracket N = N_max / 2 within the search tolerance. Negative control: the pre-fix double-precision form
    exp(e ln(base) + (x_max - X)/lambda) misses the oracle by more than 1e-6 on part of the grid. Tolerance: the
    exponent E = e (log1p(u) - u) ~ -t^2/2 is computed with relative error about 2 eps / |u| (log1p(u) - u cancels
    for small u), so N carries a relative error up to 4 eps |E| / |u| = 2 eps |t| sqrt((x_max - x0) / lambda) plus
    1e-12 (1.8e-9 at x_max = 1e15, lambda = 20, t = 3, where the old form is off by 8e-4). A first draft with a
    flat 1e-9 failed there; the bound above is derived, not fitted."""

    X0 = -60.0

    @staticmethod
    def textbook(depth, x_max, x0, lam):
        with decimal.localcontext() as ctx:
            ctx.prec = 60
            d, xm, z, la = (decimal.Decimal(repr(v)) for v in (depth, x_max, x0, lam))
            span = xm - z
            if d <= z:
                return 0.0  # the model is undefined at or below x0; N -> 0 there
            return float(((span / la) * ((d - z) / span).ln() + (xm - d) / la).exp())

    def test_profile_against_high_precision_and_the_old_form(self):
        old_misses = 0
        for x_max in (750.0, 1e4, 1e8, 1e12, 1e15):
            for lam in (20.0, 60.0, 300.0, 3e4):
                sigma = math.sqrt(lam * (x_max - self.X0))
                self.assertEqual(xmax_gaisser_hillas.gaisser_hillas(x_max, 1.0, x_max, self.X0, lam), 1.0)
                for t in (-3.0, -1.0, -0.5, 0.25, 0.5, 1.0, 3.0):
                    depth = x_max + t * sigma
                    if depth <= self.X0 + 1.0:
                        continue
                    with self.subTest(x_max=x_max, lam=lam, t=t):
                        got = xmax_gaisser_hillas.gaisser_hillas(depth, 1.0, x_max, self.X0, lam)
                        want = self.textbook(depth, x_max, self.X0, lam)
                        self.assertLessEqual(got, 1.0)
                        if want > 1e-250:
                            tol = 1e-12 + 2.0 * 2.3e-16 * abs(t) * math.sqrt((x_max - self.X0) / lam)
                            self.assertAlmostEqual(got / want, 1.0, delta=tol)
                            e, base = (x_max - self.X0) / lam, (depth - self.X0) / (x_max - self.X0)
                            old = math.exp(e * math.log(base) + (x_max - depth) / lam)  # pre-fix form
                            old_misses += abs(old / want - 1.0) > 1e-6
        self.assertGreater(old_misses, 0)  # negative control: the pre-fix form fails part of this grid

    def test_profile_reaches_the_gaussian_limit_at_large_x_max(self):
        """sci-fix DR-WP1-02, general-result oracle (expected value not from the transcribed profile): in the (L, R)
        form of Pierre Auger Collaboration, JCAP 03 (2019) 018, arXiv:1811.04660, eq. (3.1), p. 5, the profile "is a
        Gaussian with standard deviation L, multiplied by a term that distorts it, with the asymmetry governed by R",
        L = sqrt(lambda (x_max - x0)), R = sqrt(lambda / (x_max - x0)). For R -> 0 (here 1.4e-7 to 1.7e-5) the profile
        at x_max + t L must therefore be exp(-t^2 / 2) (the normal limit of the gamma shape). Tolerance, fixed before
        the first run: the distortion is ln N + t^2/2 = (t^3 R / 3)(1 + O(t R)), bounded by (2/3) |t|^3 R for
        |t R| <= 1/2, plus the fix's own rounding 2 eps |t| / R (test_profile_against_high_precision_and_the_old_form)
        and 1e-12. On the parent's double-precision form the base rounding is amplified by (x_max - x0) / lambda, about
        1e-3 at x_max = 1e15, far above the bound (2e-5)."""
        for x_max in (1e12, 1e15):
            for lam in (20.0, 60.0, 300.0):
                width = math.sqrt(lam * (x_max - self.X0))
                asym = math.sqrt(lam / (x_max - self.X0))
                for t in (-3.0, -2.0, -1.0, -0.5, 0.5, 1.0, 2.0, 3.0):
                    depth = x_max + t * width
                    t_eff = (depth - x_max) / width  # the depth as represented
                    with self.subTest(x_max=x_max, lam=lam, t=t):
                        got = xmax_gaisser_hillas.gaisser_hillas(depth, 1.0, x_max, self.X0, lam)
                        self.assertGreater(got, 0.0)
                        tol = 2.0 / 3.0 * abs(t_eff) ** 3 * asym + 2.0 * 2.3e-16 * abs(t_eff) / asym + 1e-12
                        self.assertLessEqual(abs(math.log(got) + 0.5 * t_eff * t_eff), tol)

    def test_half_maximum_depths_bracket_half_the_maximum(self):
        tol = 1e-6
        for x_max, lam in ((750.0, 60.0), (750.0, 3e5), (5e6, 2e5), (1e12, 60.0), (1e15, 30.0)):
            with self.subTest(x_max=x_max, lam=lam):
                rising, falling = xmax_gaisser_hillas.half_max_depths(1.0, x_max, self.X0, lam, tolerance=tol)
                self.assertLess(rising, x_max)
                self.assertGreater(falling, x_max)
                for edge, sign in ((rising, -1.0), (falling, 1.0)):  # N falls away from x_max on both sides
                    step = max(2.0 * tol, 1e-14 * abs(edge))
                    self.assertGreaterEqual(self.textbook(edge - sign * step, x_max, self.X0, lam), 0.5)
                    self.assertLessEqual(self.textbook(edge + sign * step, x_max, self.X0, lam), 0.5)


# --------------------------------------------------------------------- E-C1
class CherenkovChargeTests(unittest.TestCase):
    # n=1.05, p=40 GeV/c, L=2 cm, N0=100/cm, 5 mrad: He4 beta=0.995687, theta=0.296014 rad,
    # z=1 yield 17.0188937; with z^2: 68.0755750, sigma_theta = 5/sqrt(68.0756) = 0.6060024 mrad.
    # Expected values are computed here from the closed forms (sci-fix DR-WP1-01, axis C), not copied from the
    # script's output: beta = p / sqrt(p^2 + m^2), cos(theta) = 1 / (n beta), N = N0 L z^2 sin^2(theta),
    # sigma_theta = 5 mrad / sqrt(N), p_threshold = m / sqrt(n^2 - 1). Mass: CODATA 2022 alpha-particle mass in GeV
    # (m_alpha c^2 = 3727.3794118 MeV, NIST CODATA 2022), stated here independently of core/constants.
    M_ALPHA, N_INDEX, P, L_CM, N0, Z = 3.7273794118, 1.05, 40.0, 2.0, 100.0, 2
    _BETA = P / math.hypot(P, M_ALPHA)
    HE4_ANGLE = math.acos(1.0 / (N_INDEX * _BETA))
    HE4_PHOTONS = N0 * L_CM * Z ** 2 * math.sin(HE4_ANGLE) ** 2
    HE4_SIGMA_MRAD = 5.0 / math.sqrt(HE4_PHOTONS)
    HE4_THRESHOLD = M_ALPHA / math.sqrt(N_INDEX ** 2 - 1.0)
    HE4_PHOTONS_WITHOUT_Z2 = HE4_PHOTONS / Z ** 2  # the pre-fix answer (17.02): negative control

    def test_helium_yield_scales_with_z_squared(self):
        payload = run_json(self, 'cherenkov_angle.py', '--index', '1.05', '--species', 'p', 'He4',
                           '--momentum', '40')
        he4 = payload['species_b']
        self.assertEqual(he4['charge'], 2)
        self.assertAlmostEqual(he4['expected_photons'], self.HE4_PHOTONS, delta=1e-9)
        self.assertAlmostEqual(he4['track_angular_resolution_mrad'], self.HE4_SIGMA_MRAD, delta=1e-9)
        # The threshold and the angle depend on beta only, not on z.
        self.assertAlmostEqual(he4['threshold_momentum_gev'], self.HE4_THRESHOLD, delta=1e-9)
        self.assertAlmostEqual(he4['cherenkov_angle_rad'], self.HE4_ANGLE, delta=1e-12)
        # Negative control: the pre-fix yield (no z^2) is 4x low and must fail the same tolerance.
        self.assertGreater(abs(he4['expected_photons'] - self.HE4_PHOTONS_WITHOUT_Z2), 1.0)
        # z = 1 is unchanged by the fix: the proton yield follows the same closed form with z = 1.
        beta_p = self.P / math.hypot(self.P, 0.93827208943)  # CODATA 2022 proton mass, GeV
        p_yield = self.N0 * self.L_CM * (1.0 - 1.0 / (self.N_INDEX * beta_p) ** 2)
        self.assertAlmostEqual(payload['species_a']['expected_photons'], p_yield, delta=1e-9)

    def test_yield_scales_as_z_squared_at_fixed_velocity(self):
        """sci-fix DR-WP1-01 invariant: two species of the same mass and momentum have the same velocity and angle, so
        their yields differ by z^2 exactly (relative 1e-12, rounding only); the threshold and angle do not change.
        Negative control: the pre-fix yield ratio is 1 for every z."""
        for z in (2, 3, 6, 26):
            with self.subTest(z=z):
                payload = run_json(self, 'cherenkov_angle.py', '--index', '1.05', '--species', '3.7273794118:1',
                                   f'3.7273794118:{z}', '--momentum', '40')
                a, b = payload['species_a'], payload['species_b']
                self.assertAlmostEqual(b['expected_photons'] / a['expected_photons'], z * z, delta=1e-12 * z * z)
                self.assertEqual(b['cherenkov_angle_rad'], a['cherenkov_angle_rad'])
                self.assertEqual(b['threshold_momentum_gev'], a['threshold_momentum_gev'])
                self.assertGreater(abs(b['expected_photons'] / a['expected_photons'] - 1.0), 1.0)

    def test_yield_matches_the_frank_tamm_spectrum_integrated_in_wavelength(self):
        """sci-fix DR-WP1-01, second oracle kind (independent implementation): the Frank-Tamm spectrum
        d2N/dx dlambda = 2 pi alpha z^2 / lambda^2 (1 - 1/(beta^2 n^2)) integrated numerically (scipy quad) over
        300-600 nm and 2 cm against the script given the ideal-detector figure of merit N0 = 2 pi alpha
        (1/lambda1 - 1/lambda2). The formula is E7 of skills/hep-detector/references/core-detector-equations.md,
        d2N/(dx dE) ~= 370 z^2 sin^2 theta_C per eV cm (PDG RPP 2026, Passage of particles through matter, Cherenkov
        yield, eq. (34.43), p. 34), written per unit wavelength; alpha and hbar c come from the bundled CODATA 2022
        table (core/constants), and alpha/(hbar c) must be the 370 of E7. Negative control: the pre-fix yield (no
        z^2)."""
        from scipy.integrate import quad

        from core import constants
        alpha = constants.constant('fine_structure_constant').value
        hbar_c_ev_cm = constants.hbar_c().value * 1e6 * 1e-13  # MeV fm -> eV cm
        self.assertEqual(round(alpha / hbar_c_ev_cm), 370)
        lo, hi = 300e-7, 600e-7  # cm
        n0 = 2 * math.pi * alpha * (1 / lo - 1 / hi)
        for z, momentum in ((1, 40.0), (2, 40.0), (2, 12.0), (3, 25.0), (26, 400.0)):
            with self.subTest(z=z, momentum=momentum):
                payload = run_json(self, 'cherenkov_angle.py', '--index', '1.05', '--species', 'p',
                                   f'{self.M_ALPHA}:{z}', '--momentum', str(momentum), '--radiator-length', '2',
                                   '--figure-of-merit', repr(n0))
                beta = momentum / math.hypot(momentum, self.M_ALPHA)
                spectrum, _ = quad(lambda lam: 2 * math.pi * alpha * z * z / lam ** 2 * (1 - 1 / (beta * 1.05) ** 2),
                                   lo, hi, epsabs=0, epsrel=1e-13)
                got = payload['species_b']['expected_photons']
                self.assertAlmostEqual(got / (2.0 * spectrum), 1.0, delta=1e-11)
                if z > 1:
                    self.assertGreater(abs(got / z ** 2 / (2.0 * spectrum) - 1.0), 0.5)

    # CODATA 2022 masses of the named species, GeV, stated here; the released tables differ by at most 1e-8 relative
    # (10 eV), which moves these yields by less than 1e-7 relative: the two tests below use 1e-6.
    NAMED = {'p': (0.93827208943, 1), 'He3': (2.80839161112, 2), 'He4': (3.7273794118, 2)}

    def yields(self, species, momentum, radiator_length, figure_of_merit):
        """expected_photons of a species beside a proton (a proton beside a deuteron), from the command line."""
        payload = run_json(self, 'cherenkov_angle.py', '--index', '1.05', '--species', species,
                           'd' if species == 'p' else 'p', '--momentum', repr(momentum), '--radiator-length',
                           repr(radiator_length), '--figure-of-merit', repr(figure_of_merit))
        return payload['species_a']['expected_photons']

    def z_scan(self, momenta, expected, radiator_length, figure_of_merit):
        """Compare the named species first (every release accepts them; before the fix He3 and He4 are 4 times low),
        then mass:charge species up to iron."""
        wrong = {}
        for species, (mass, z) in self.NAMED.items():
            for momentum in momenta:
                ratio = self.yields(species, momentum, radiator_length, figure_of_merit) / expected(mass, z, momentum)
                if abs(ratio - 1.0) > 1e-6:
                    wrong[species, momentum] = ratio
        self.assertEqual(wrong, {})
        for z, momentum in ((1, 40.0), (3, 25.0), (6, 40.0), (26, 400.0)):
            got = self.yields(f'{self.M_ALPHA}:{z}', momentum, radiator_length, figure_of_merit)
            self.assertAlmostEqual(got / expected(self.M_ALPHA, z, momentum), 1.0, delta=1e-10, msg=(z, momentum))

    def test_named_species_follow_the_closed_form_with_z_squared(self):
        """sci-fix DR-WP1-01, analytic oracle on the interface the fix's parent has: N = N0 L z^2 sin^2(theta_C),
        cos(theta_C) = 1/(n beta), PDG RPP 2024, 34. Passage of Particles Through Matter, eqs. (34.41), p. 33, and
        (34.43), p. 34 (read 2026-12-27), with beta = p / sqrt(p^2 + m^2)."""
        def expected(mass, z, momentum):
            beta = momentum / math.hypot(momentum, mass)
            return self.N0 * self.L_CM * z ** 2 * (1.0 - 1.0 / (self.N_INDEX * beta) ** 2)

        self.z_scan((12.0, 20.0, 40.0), expected, self.L_CM, self.N0)

    def test_named_species_match_the_integrated_frank_tamm_spectrum(self):
        """sci-fix DR-WP1-01, independent implementation on the interface the fix's parent has: d2N/dx dlambda =
        2 pi alpha z^2 / lambda^2 (1 - 1/(beta n)^2), PDG RPP 2024 eq. (34.44), p. 34 (read 2026-12-27), integrated by
        scipy.integrate.quad over 300-600 nm and 2 cm, against the tool given the ideal detector's figure of merit
        2 pi alpha (1/lambda1 - 1/lambda2); alpha from scipy.constants (CODATA)."""
        from scipy.constants import fine_structure as alpha
        from scipy.integrate import quad

        lo, hi = 300e-7, 600e-7  # cm

        def expected(mass, z, momentum):
            beta = momentum / math.hypot(momentum, mass)
            spectrum, _ = quad(lambda lam: 2 * math.pi * alpha * z * z / lam ** 2 * (1 - 1 / (beta * 1.05) ** 2),
                               lo, hi, epsabs=0, epsrel=1e-13)
            return 2.0 * spectrum

        self.z_scan((12.0, 40.0), expected, 2.0, 2 * math.pi * alpha * (1 / lo - 1 / hi))

    # Geant4 11.4.3, OpNovice2 example (G4Cerenkov through G4OpticalPhysics; FTFP_BERT), run 2026-10-22: box of
    # G4_Galactic (no energy loss, no delta rays, no hadronic interactions) with a constant RINDEX 1.05 between 2.0
    # and 2.5 eV, world G4_AIR without RINDEX, primary started at x = -999.95 mm along +x through the box (half
    # length 1 m): path 199.995 cm. 2000 events per row; /gun/momentumAmp sets p; the counts are the exact totals of
    # optical photons created by the Cerenkov process (Run.cc patched to print the integer total only). G4Cerenkov's
    # own normalization is Rfact = 369.81 / (eV cm) (G4Cerenkov.cc, GetAverageNumberOfPhotons), and its photon count
    # per step is Poisson, so the total of n events is Poisson.
    G4_CERENKOV = {  # momentum GeV/c: (proton total, alpha total), 2000 events each
        40.0: (6836393, 25183431),
        20.0: (6728768, 18180150),
        12.0: (6465855, 1616253),
    }
    G4_EVENTS, G4_PATH_CM, G4_RFACT, G4_WINDOW_EV = 2000, 199.995, 369.81, 0.5

    def test_yield_matches_geant4_cerenkov_for_protons_and_alphas(self):
        """sci-fix DR-WP1-01, third-party-definition oracle: the Geant4 G4Cerenkov photon counts above (Geant4's own
        algorithm, kinematics and particle definitions, frozen with the tool and version stated) against the script
        for p and He4 at the same momentum, with N0 = Rfact x 0.5 eV (Geant4's constant) and L = 199.995 cm.
        Tolerance, fixed before the first comparison: 5 Poisson sigma of the Geant4 totals (relative 1/sqrt(total),
        6e-4 to 4e-3) plus 1e-6 for the particle masses; the He4/p ratio within 5 sigma of the two totals combined.
        The parent's yield (no z^2) is 4 times low for He4 and fails."""
        n0 = self.G4_RFACT * self.G4_WINDOW_EV
        for momentum, (proton_total, alpha_total) in self.G4_CERENKOV.items():
            with self.subTest(momentum=momentum):
                payload = run_json(self, 'cherenkov_angle.py', '--index', '1.05', '--species', 'p', 'He4',
                                   '--momentum', repr(momentum), '--radiator-length', repr(self.G4_PATH_CM),
                                   '--figure-of-merit', repr(n0))
                got_p = payload['species_a']['expected_photons']
                got_he = payload['species_b']['expected_photons']
                for got, total in ((got_p, proton_total), (got_he, alpha_total)):
                    mean = total / self.G4_EVENTS
                    tol = 5.0 * math.sqrt(total) / self.G4_EVENTS + 1e-6 * mean
                    self.assertLessEqual(abs(got - mean), tol, (got, mean))
                ratio = alpha_total / proton_total
                ratio_tol = 5.0 * ratio * math.sqrt(1.0 / alpha_total + 1.0 / proton_total)
                self.assertLessEqual(abs(got_he / got_p - ratio), ratio_tol, (got_he / got_p, ratio))

    def test_mass_colon_charge_syntax_is_accepted(self):
        payload = run_json(self, 'cherenkov_angle.py', '--index', '1.05', '--species', 'p',
                           '3.7273794118:2', '--momentum', '40')  # the CODATA 2022 mass, stated
        self.assertAlmostEqual(payload['species_b']['expected_photons'], self.HE4_PHOTONS, delta=1e-9)

    def test_rigidity_input_gives_p_equals_z_r(self):
        payload = run_json(self, 'cherenkov_angle.py', '--index', '1.05', '--species', 'p', 'He4',
                           '--rigidity', '20')
        self.assertAlmostEqual(payload['species_b']['momentum_gev'], 40.0, delta=1e-12)
        self.assertAlmostEqual(payload['species_b']['expected_photons'], self.HE4_PHOTONS, delta=1e-9)


# --------------------------------------------------------------------- E-K1..E-K4
class CalorimeterFitDefaultTests(_TempFiles, unittest.TestCase):
    ENERGIES = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]

    def _points(self):
        # Truth a=0.10, b=0.20, c=0.007 with alternating +-2 % relative scatter on sigma/E.
        points = []
        for i, e in enumerate(self.ENERGIES):
            r = math.sqrt(0.01 / e + 0.04 / e ** 2 + 0.007 ** 2) * (1.02 if i % 2 == 0 else 0.98)
            points.append([float(e), r])
        return points

    def test_unweighted_default_uses_constant_relative_error(self):
        """E-K1: without per-point errors the fit must weight y=r^2 by 1/r^4 (dr proportional to r).
        numpy lstsq with that weight: a=0.0998441202, b=0.2009894690, c=0.0069524903.
        Today's unit-weight fit gives c=0.01218 (+74 %)."""
        path = self.write('noisy.json', {'points': self._points()})
        payload = run_json(self, 'calorimeter_resolution.py', '--fit', path)
        self.assertIn('relative', payload['method'])
        self.assertAlmostEqual(payload['constant'], 0.006952490267382184, delta=1e-9)
        self.assertAlmostEqual(payload['stochastic'], 0.09984412015741675, delta=1e-9)
        self.assertAlmostEqual(payload['noise'], 0.2009894690454992, delta=1e-9)

    def test_percent_input_is_refused(self):
        """E-K2: sigma_E/E given in percent (22.4 for 22.4 %) was fitted silently."""
        path = self.write('pct.json', {'points': [[1, 22.4], [10, 3.8], [100, 1.24], [1000, 0.77]]})
        proc = run(self, 'calorimeter_resolution.py', '--fit', path)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('fraction', strict_json(proc.stdout)['error'])

    def test_negative_squared_term_is_a_failure_with_one_warnings_list(self):
        """E-K3: exit 0, a stray 'warning' key, and a half-filled result."""
        path = self.write('negc.json', {'points': [[1, 0.1], [10, 0.0316228], [100, 0.009]]})
        proc = run(self, 'calorimeter_resolution.py', '--fit', path)
        self.assertEqual(proc.returncode, 1)
        payload = strict_json(proc.stdout)
        self.assertFalse(payload['ok'])
        self.assertNotIn('warning', payload)
        self.assertTrue(any('negative' in w for w in payload['warnings']))
        self.assertIsNone(payload['stochastic'])

    def test_evaluate_without_coefficients_has_no_dominant_term(self):
        """E-K4: --evaluate alone gave resolution 0 and dominant_term 'stochastic'."""
        proc = run(self, 'calorimeter_resolution.py', '--evaluate')
        if proc.returncode == 0:
            self.assertIsNone(strict_json(proc.stdout)['dominant_term'])
        else:
            self.assertEqual(proc.returncode, 2)


# --------------------------------------------------------------------- E-P1..E-P3
class PidElectronAndUnitTests(unittest.TestCase):
    def test_electron_dedx_is_outside_the_heavy_particle_formula(self):
        """E-P1: e vs pi at 0.2 GeV/c gave n_sigma 3.39 with validity 'inside'."""
        for species in ('e', '0.00051099895'):
            with self.subTest(species=species):
                payload = run_json(self, 'pid_separation_power.py', '--mode', 'dedx', '--species',
                                   species, 'pi', '--momentum', '0.2')
                self.assertEqual(payload['validity'], 'outside')
                self.assertIsNone(payload['n_sigma'])
                self.assertIn('electron', payload['observable']['validity_reason'])

    def test_sub_picosecond_timing_is_flagged(self):
        """E-P2: --time-resolution 0.06 (ns typed as ps) gave 1840 sigma silently."""
        payload = run_json(self, 'pid_separation_power.py', '--mode', 'tof', '--species', 'pi', 'K',
                           '--momentum', '2', '--path', '1.2', '--time-resolution', '0.06')
        self.assertTrue(any('ps' in w for w in payload.get('warnings', [])))

    def test_bethe_loss_scales_as_z_squared_at_fixed_momentum_and_mass(self):
        """Invariant of E5 (core-detector-equations.md: -<dE/dx> = K z^2 (Z/A)(1/beta^2)[...], PDG RPP 2026 "Passage of
        Particles Through Matter" eq. (34.5), p. 4): at fixed momentum and mass, beta, W_max and the density term do not
        depend on the charge, so the loss scales exactly as z^2."""
        for material in ('water', 'silicon', 'argon', 'xenon'):
            for p in (0.5, 5.0, 50.0):
                base = pid_separation_power.bethe_bloch_mev_per_g_cm2(p, pid_separation_power.MASSES_GEV['He4'],
                                                                      material, charge=1)['mev_per_g_cm2']
                for z in (2, 3, 6):
                    with self.subTest(material=material, p=p, z=z):
                        loss = pid_separation_power.bethe_bloch_mev_per_g_cm2(
                            p, pid_separation_power.MASSES_GEV['He4'], material, charge=z)['mev_per_g_cm2']
                        self.assertAlmostEqual(loss / base, z * z, delta=1e-12 * z * z)

    def test_water_uses_the_pdg_mean_excitation_energy(self):
        """E-P3: PDG AtomicNuclearProperties lists I = 79.7 eV for liquid water. A muon at
        0.3 GeV/c then loses 2.03897040 MeV cm^2/g (closed form); with 75 eV, 2.05062."""
        loss = pid_separation_power.bethe_bloch_mev_per_g_cm2(
            0.3, pid_separation_power.MASSES_GEV['mu'], 'water')['mev_per_g_cm2']
        self.assertAlmostEqual(loss, 2.03897039968383, delta=1e-9)
        # Negative control: the pre-fix I = 75 eV for water, emulated in the script's material table.
        from unittest import mock
        density = pid_separation_power.MATERIALS['water'][0]
        with mock.patch.dict(pid_separation_power.MATERIALS, {'water': (density, 75.0)}):
            old = pid_separation_power.bethe_bloch_mev_per_g_cm2(
                0.3, pid_separation_power.MASSES_GEV['mu'], 'water')['mev_per_g_cm2']
        self.assertAlmostEqual(old, 2.05062, delta=1e-5)
        self.assertGreater(abs(old - loss), 1e-2)


class SpeciesMassPropertyTests(unittest.TestCase):
    """TH9: the PID species masses come from core/constants. Second oracle kind: the binding energies of d, 3He and
    4He from these (CODATA 2022) nuclear masses equal those from AME2020 atomic mass excesses, a separate evaluation
    bundled in core/constants; CODATA and AME2020 share much of their input data. The electron binding energies (H
    13.598 eV, He 24.587 + 54.418 eV) are typed here without a source in the repository: for the deuteron (Z = 1)
    they cancel exactly, so only the d comparison rests on bundled published data alone. Tolerance 3 N sigma(m_n)
    + 0.1 eV, sigma(m_n) = 0.44 eV (AME2020); observed 0.14 to 0.37 eV. The pre-fix table (8 decimals in GeV,
    10 eV steps, 23910085^) is the negative control. Invariants over every species and momentum: mass from beta
    inverts the kinematics, the masses are ordered e < mu < pi < K < p < d < 3He < 4He, and flight time grows with
    mass at fixed momentum."""

    PRE_FIX = {'p': 0.93827209, 'd': 1.87561294, 'He3': 2.80839160, 'He4': 3.72737940}
    NUCLEI = (('d', '2H', 1, 2), ('He3', '3He', 2, 3), ('He4', '4He', 2, 4))

    def binding_kev(self, masses_gev):
        from core import constants
        kev = {k: constants.constant(k, unit='GeV').value * 1e6 for k in ('proton_mass_energy', 'neutron_mass_energy')}
        u = constants.constant('atomic_mass_constant_energy', unit='GeV').value * 1e6
        m_h, m_n = (u + constants.nuclide(n)['mass_excess_keV'] for n in ('1H', 'n'))
        electron_binding = {1: 0.013598, 2: 0.024587 + 0.054418}
        out = {}
        for species, nuclide, z, a in self.NUCLEI:
            m_p = masses_gev.get('p', kev['proton_mass_energy'] / 1e6) * 1e6
            codata = z * m_p + (a - z) * kev['neutron_mass_energy'] - masses_gev[species] * 1e6
            m_atom = a * u + constants.nuclide(nuclide)['mass_excess_keV']
            ame = z * m_h + (a - z) * m_n - m_atom + z * electron_binding[1] - electron_binding[z]
            out[species] = (codata, ame, 3 * (a - z) * 0.44e-3 + 1e-4)
        return out

    def test_binding_energies_agree_with_ame2020_and_the_pre_fix_table_does_not(self):
        for species, (codata, ame, tol) in self.binding_kev(pid_separation_power.MASSES_GEV).items():
            self.assertLess(abs(codata - ame), tol, (species, codata, ame))
        missed = [s for s, (codata, ame, tol) in self.binding_kev(self.PRE_FIX).items() if abs(codata - ame) > tol]
        self.assertTrue(missed, 'the pre-fix masses agree with AME2020 too: not a negative control')

    def test_mass_from_beta_inverts_the_kinematics_and_masses_are_ordered(self):
        masses = pid_separation_power.MASSES_GEV
        names = ('e', 'mu', 'pi', 'K', 'p', 'd', 'He3', 'He4')
        self.assertEqual(sorted(masses, key=masses.get), list(names))
        for name in names:
            for p in (0.01, 0.1, 0.5, 1.0, 3.0, 10.0):
                beta = pid_separation_power.kinematics(p, masses[name])['beta']
                if beta < 1 - 1e-6:  # nearer beta = 1, 1/beta^2 - 1 cancels: ill-conditioned, not wrong
                    with self.subTest(species=name, p=p):
                        m = pid_separation_power.mass_from_beta(p, beta)
                        self.assertAlmostEqual(m / masses[name], 1.0, delta=1e-15 / (1 - beta))
        for p in (0.3, 1.0, 5.0):
            times = [pid_separation_power.time_of_flight_ns(p, masses[n], 2.0) for n in names]
            self.assertEqual(times, sorted(times))
            self.assertTrue(all(b > a for a, b in zip(times, times[1:])), (p, times))


# --------------------------------------------------------------------- E-M1..E-M3
class ScriptPhysicsOracleTests(unittest.TestCase):
    """sci-fix DR-WP2-06, axis C: the calorimeter fit and the beta(R) crossover and MDR of multiple_scattering.py
    against independent calculations, with the pre-fix rules as negative controls."""

    ENERGIES = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000)

    def test_calorimeter_toy_study_unweighted_fit_is_unbiased_and_matches_weighted_lstsq(self):
        """The fix commit's bias study in the suite: 2000 toys, 2% Gaussian relative scatter on sigma/E, truth
        a = 0.10, b = 0.20, c = 0.0070. Independent implementation: numpy lstsq with weights 1/r^4 on every toy (the
        coefficients to 1e-10 relative). Criterion: the bias of c below 10% of its per-fit spread (observed -7.7e-6,
        0.06 sd: weighting by the observed r is a second-order effect) and no negative squared term. Negative control:
        the pre-fix unit-weight fit, c^2 < 0 in about a quarter of the toys and c biased by about 10 sd."""
        import numpy as np

        e = np.array(self.ENERGIES, dtype=float)
        a, b, c = 0.10, 0.20, 0.0070
        truth = np.sqrt(a * a / e + b * b / e ** 2 + c * c)
        design = np.c_[1 / e, 1 / e ** 2, np.ones_like(e)]
        rng = np.random.default_rng(7)
        fitted, unit, unit_negative = [], [], 0
        for _ in range(2000):
            r = truth * (1 + 0.02 * rng.standard_normal(e.size))
            fit = calorimeter_resolution.fit_resolution([[float(x), float(y)] for x, y in zip(e, r)])
            self.assertEqual(fit['negative_squared_terms'], [])
            w = 1 / r ** 2
            ref = np.linalg.lstsq(design * w[:, None], r ** 2 * w, rcond=None)[0]
            got = [fit['stochastic_squared'], fit['noise_squared'], fit['constant_squared']]
            np.testing.assert_allclose(got, ref, rtol=1e-10)
            fitted.append(fit['constant'])
            pre = np.linalg.lstsq(design, r ** 2, rcond=None)[0]
            if pre[2] < 0:
                unit_negative += 1
            else:
                unit.append(math.sqrt(pre[2]))
        spread = np.std(fitted, ddof=1)
        self.assertLess(abs(np.mean(fitted) - c), 0.1 * spread, (np.mean(fitted), spread))
        self.assertGreater(unit_negative, 300)
        self.assertGreater(abs(np.mean(unit) - c), 5 * spread, np.mean(unit))

    def test_calorimeter_fit_closure_and_energy_scale_covariance(self):
        """Property tests: points on the model are fitted exactly (a, b, c to 1e-9 relative) for a grid of terms;
        with energies scaled by s, a^2 scales by s, b^2 by s^2 and c^2 not at all (the same curve in other units). The
        model is E9, sigma/E = a/sqrt(E) + b/E + c in quadrature, PDG RPP 2026 "Particle Detectors at Accelerators"
        eq. (35.50), p. 92 (core-detector-equations.md)."""
        for a, b, c in ((0.03, 0.15, 0.002), (0.10, 0.20, 0.007), (0.5, 0.5, 0.05), (0.15, 0.01, 0.01)):
            points = [[float(x), math.sqrt(a * a / x + b * b / x ** 2 + c * c)] for x in self.ENERGIES]
            fit = calorimeter_resolution.fit_resolution(points)
            for got, want in zip((fit['stochastic'], fit['noise'], fit['constant']), (a, b, c)):
                self.assertAlmostEqual(got / want, 1.0, delta=1e-9, msg=(a, b, c))
            for s in (1e-3, 0.5, 4.0):
                scaled = calorimeter_resolution.fit_resolution([[x * s, r] for x, r in points])
                self.assertAlmostEqual(scaled['stochastic_squared'] / (s * fit['stochastic_squared']), 1, delta=1e-9)
                self.assertAlmostEqual(scaled['noise_squared'] / (s * s * fit['noise_squared']), 1, delta=1e-9)
                self.assertAlmostEqual(scaled['constant_squared'] / fit['constant_squared'], 1, delta=1e-9)

    def test_calorimeter_fit_solves_the_symbolic_constant_relative_error_equations(self):
        """sci-fix DR-WP2-06-CALO, symbolic oracle: with r = sigma/E known to a constant relative error, dr = k r, the
        error of r^2 is |d(r^2)/dr| dr = 2 k r^2, so the best a^2, b^2, c^2 of E9 (PDG RPP 2024, 35. Particle Detectors
        at Accelerators, eq. (35.43), p. 82, read 2026-12-27) minimize sum((r^2 - a^2/E - b^2/E^2 - c^2)^2 / (2 k
        r^2)^2). SymPy differentiates that and solves the three equations in exact rationals; k cancels. The points lie
        off the curve, so the weights matter: unit weights (the pre-fix default) move c^2 by more than its value.
        Points on the curve are the case any weights fit (test_calorimeter_fit_closure_and_energy_scale_covariance).
        Tolerance 1e-9 relative, as there."""
        import sympy

        energy, r, k = sympy.symbols('E r k', positive=True)
        a2, b2, c2 = terms = sympy.symbols('a2 b2 c2', real=True)
        variance = (sympy.diff(r ** 2, r) * k * r) ** 2
        term = (r ** 2 - a2 / energy - b2 / energy ** 2 - c2) ** 2 / variance
        resolution_points = ((1, '9/40'), (2, '1/8'), (5, '3/50'), (10, '19/500'),
                             (50, '3/200'), (200, '1/100'), (1000, '3/400'))
        points = [(sympy.Integer(e), sympy.Rational(v)) for e, v in resolution_points]
        chi2 = sum(term.subs({energy: e, r: v}) for e, v in points)
        solution = sympy.solve([sympy.numer(sympy.together(sympy.diff(chi2, t))) for t in terms], terms, dict=True)[0]
        want = [float(solution[t]) for t in terms]
        self.assertTrue(all(v > 0 for v in want), want)
        fit = calorimeter_resolution.fit_resolution([[float(e), float(v)] for e, v in points])
        got = [fit['stochastic_squared'], fit['noise_squared'], fit['constant_squared']]
        for name, x, y in zip(('a^2', 'b^2', 'c^2'), got, want):
            self.assertAlmostEqual(x / y, 1.0, delta=1e-9, msg=name)
        unit = sympy.solve([sympy.numer(sympy.together(sympy.diff(sum(
            (v ** 2 - a2 / e - b2 / e ** 2 - c2) ** 2 for e, v in points), t))) for t in terms], terms, dict=True)[0]
        self.assertGreater(abs(float(unit[c2]) / want[2] - 1.0), 1.0)  # negative control

    def test_calorimeter_toy_study_recovers_the_truth_for_several_term_sets(self):
        """sci-fix DR-WP2-06-CALO, general-result oracle (expected values are the truth parameters of the toys, not a
        transcribed formula's output): a consistent estimator converges to the true value and its bias
        E[theta_hat] - theta should vanish (PDG RPP 2026, 40. Statistics, sec. 40.2 (a) and (b), p. 3). Toys: 2000 per
        term set, 2% Gaussian relative scatter on sigma/E, no per-point errors (the default the fix changed).
        Criteria and tolerances, fixed before the first run: (1) every term has a real value in at least 99% of the
        toys (a None counts as a failed recovery); (2) the mean of each term is within 0.003 x truth + 5 x its toy
        spread / sqrt(2000) of the truth: the 0.003 allows the second-order bias of weighting by the observed r (about
        -3.5 x 0.02^2 = -0.14% relative on a, b, c, doubled), the second term is 5 Monte Carlo sigma. The parent's
        unit-weight fit gives c^2 < 0 in about a quarter of the toys and fails (1)."""
        import numpy as np

        e = np.array(self.ENERGIES, dtype=float)
        n_toys = 2000
        for k, (a, b, c) in enumerate(((0.10, 0.20, 0.0070), (0.05, 0.10, 0.010), (0.15, 0.30, 0.020))):
            with self.subTest(a=a, b=b, c=c):
                truth = np.sqrt(a * a / e + b * b / e ** 2 + c * c)
                rng = np.random.default_rng(1000 + k)
                values = {'stochastic': [], 'noise': [], 'constant': []}
                failed = 0
                for _ in range(n_toys):
                    r = truth * (1 + 0.02 * rng.standard_normal(e.size))
                    fit = calorimeter_resolution.fit_resolution([[float(x), float(y)] for x, y in zip(e, r)])
                    if any(fit[name] is None for name in values):
                        failed += 1
                        continue
                    for name in values:
                        values[name].append(fit[name])
                self.assertLessEqual(failed, 0.01 * n_toys, failed)
                for name, want in (('stochastic', a), ('noise', b), ('constant', c)):
                    got = np.array(values[name])
                    tol = 0.003 * want + 5.0 * np.std(got, ddof=1) / math.sqrt(got.size)
                    self.assertLessEqual(abs(got.mean() - want), tol, (name, got.mean(), want, tol))

    def test_crossover_and_mdr_with_beta_of_rigidity_against_their_closed_forms(self):
        """Analytic oracle: with beta(R) = zR / sqrt((zR)^2 + m^2), ms1/beta(R) = k R squares to
        k^2 R^4 - ms1^2 R^2 - ms1^2 m^2/z^2 = 0 and hypot(ms1/beta(R), k R) = 1 to
        k^2 R^4 - (1 - ms1^2) R^2 + ms1^2 m^2/z^2 = 0 (upper root), solved here as quadratics in R^2, against the
        script's bisection, over stacks, masses and charges. Second kind (independent implementation): the same two
        defining equations solved by scipy.optimize.brentq, a third algorithm. The terms are those of
        skills/hep-detector/references/tracking-and-vertexing.md (Gluckstern, PDG "Particle detectors at
        accelerators", momentum measurement; the scattering term's 1/beta, PDG RPP 2026 eq. 35.70, sec. 35.12) with
        the stack's accumulated budget in Highland's 13.6 MeV (E4 of core-detector-equations.md). Invariant: beta(R)
        enters through m/z only, so (2m, 2z) gives the same crossover and MDR. Negative control: the pre-fix beta = 1
        crossover ms1/k."""
        from scipy.optimize import brentq

        stack = json.loads((ASSETS / 'detector-stack.example.json').read_text())
        missed = 0
        for budget_scale in (0.1, 1.0, 10.0):
            for resolution_um in (2.0, 10.0, 50.0):
                s = dict(stack, point_resolution_um=resolution_um,
                         layers=[dict(layer, x_over_x0=layer['x_over_x0'] * budget_scale) for layer in stack['layers']])
                # the spectrometer terms from the stack: Highland 13.6 MeV sqrt(x/X0) / (c B L) at beta = 1, and
                # Gluckstern sigma sqrt(720/(N+4)) / (c B L^2) with N measuring layers (c = 0.299792458 GeV/(T m))
                cbl = 0.299792458 * s['field_tesla'] * s['lever_arm_m']
                ms1 = 0.0136 * math.sqrt(math.fsum(layer['x_over_x0'] for layer in s['layers'])) / cbl
                n_meas = sum(1 for layer in s['layers'] if layer.get('measuring'))
                k = resolution_um * 1e-6 * math.sqrt(720 / (n_meas + 4)) / (cbl * s['lever_arm_m'])
                for mass, z in ((0.000511, 1), (0.10566, 1), (0.93827, 1), (3.72738, 2), (52.09, 26)):
                    with self.subTest(budget=budget_scale, resolution=resolution_um, mass=mass, z=z):
                        out = multiple_scattering.summarize(s, 10.0, charge=z, mass_gev=mass)
                        self.assertAlmostEqual(out['mdr_intrinsic_only_gv'] * k, 1.0, delta=1e-13)
                        q = ms1 * ms1 * mass * mass / (z * z)
                        cross = math.sqrt((ms1 * ms1 + math.sqrt(ms1 ** 4 + 4 * k * k * q)) / (2 * k * k))
                        self.assertAlmostEqual(out['crossover_rigidity_gv'] / cross, 1.0, delta=1e-12)
                        disc = (1 - ms1 * ms1) ** 2 - 4 * k * k * q
                        if ms1 < 1 and disc >= 0:
                            mdr = math.sqrt((1 - ms1 * ms1 + math.sqrt(disc)) / (2 * k * k))
                            self.assertAlmostEqual(out['maximum_detectable_rigidity_gv'] / mdr, 1.0, delta=1e-12)
                        else:
                            self.assertIsNone(out['maximum_detectable_rigidity_gv'])
                        missed += abs(ms1 / k / cross - 1) > 1e-3

                        def ms(r):
                            return ms1 * math.sqrt(1 + (mass / (z * r)) ** 2)  # ms1 / beta(R)
                        root = brentq(lambda r: ms(r) - k * r, 1e-6, 1e9, xtol=1e-300, rtol=1e-15)
                        self.assertAlmostEqual(out['crossover_rigidity_gv'] / root, 1.0, delta=1e-12)
                        if out['maximum_detectable_rigidity_gv'] is not None:
                            peak = math.sqrt(1 - ms1 * ms1) / k  # the beta = 1 value; the root is at or below it
                            mdr_root = brentq(lambda r: math.hypot(ms(r), k * r) - 1, root, peak * (1 + 1e-12),
                                              xtol=1e-300, rtol=1e-15)
                            self.assertAlmostEqual(out['maximum_detectable_rigidity_gv'] / mdr_root, 1.0, delta=1e-12)
                        twice = multiple_scattering.summarize(s, 10.0, charge=2 * z, mass_gev=2 * mass)
                        self.assertAlmostEqual(twice['crossover_rigidity_gv'] / out['crossover_rigidity_gv'], 1.0,
                                               delta=1e-12)
                        self.assertEqual(twice['maximum_detectable_rigidity_gv'] is None,
                                         out['maximum_detectable_rigidity_gv'] is None)
        self.assertGreater(missed, 10, missed)  # 14 of 45: low crossovers of heavy, slow species


class MultipleScatteringBetaTests(_TempFiles, unittest.TestCase):
    STACK = ASSETS / 'detector-stack.example.json'

    def test_beta_is_derived_from_rigidity_charge_and_mass(self):
        """E-M1: a proton at R = 1 GV has beta = 1/hypot(1, 0.93827209) = 0.7292562022;
        Highland with x/X0 = 0.0357: theta0 = 3.161971177e-3 rad."""
        payload = run_json(self, 'multiple_scattering.py', self.STACK, '--rigidity', '1',
                           '--mass', '0.93827209')
        self.assertAlmostEqual(payload['beta'], 0.7292562021748294, delta=1e-12)
        self.assertAlmostEqual(payload['scattering_angle_rad'], 0.003161971176904367, delta=1e-14)

    def test_helium_beta_uses_z_times_rigidity(self):
        z, rigidity, mass = 2, 2.0, 3.7273794
        expected = z * rigidity / math.hypot(z * rigidity, mass)
        payload = run_json(self, 'multiple_scattering.py', self.STACK, '--rigidity', str(rigidity),
                           '--charge', str(z), '--mass', str(mass))
        self.assertAlmostEqual(payload['beta'], expected, delta=1e-12)

    def test_conflicting_beta_and_mass_are_refused(self):
        proc = run(self, 'multiple_scattering.py', self.STACK, '--rigidity', '100', '--beta', '0.5',
                   '--mass', '0.93827209')
        self.assertEqual(proc.returncode, 2)
        # Exit 2 alone is not enough: today an unknown --mass also exits 2. The refusal must
        # be the conflict check, reported as JSON (see UniformErrorTests).
        self.assertNotIn('unrecognized arguments', proc.stderr)
        self.assertIn('beta', strict_json(proc.stdout)['error'])

    def test_crossover_solves_with_beta_of_rigidity(self):
        """B=0.5 T, L=0.5 m, 300 um, 4 layers, x/X0=0.3, proton: ms(R) = 0.0993891/beta(R),
        k = 0.0759472/GV; ms(R) = k R at R = 1.534037342 GV (brentq). Fixed beta=1 gives 1.3087."""
        stack = self.write('slow.json', {
            'field_tesla': 0.5, 'lever_arm_m': 0.5, 'point_resolution_um': 300.0,
            'layers': [{'x_over_x0': 0.075, 'measuring': True}] * 4})
        payload = run_json(self, 'multiple_scattering.py', stack, '--rigidity', '1',
                           '--mass', '0.93827209')
        self.assertAlmostEqual(payload['crossover_rigidity_gv'], 1.5340373422150493, delta=1e-6)

    def test_measuring_flag_must_be_boolean(self):
        """E-M2: "measuring": "no" counted as a measuring layer."""
        stack = self.write('str.json', {
            'field_tesla': 1, 'lever_arm_m': 1, 'point_resolution_um': 10,
            'layers': [{'x_over_x0': 0.01, 'measuring': 'no'}] * 3 + [{'x_over_x0': 0.01}]})
        proc = run(self, 'multiple_scattering.py', stack)
        self.assertEqual(proc.returncode, 1)  # file-content error: JSON + exit 1, as pileup's NaN-center test
        self.assertIn('measuring', strict_json(proc.stdout)['error'])

    def test_missing_measuring_flags_warn(self):
        stack = self.write('noflag.json', {
            'field_tesla': 1, 'lever_arm_m': 1, 'point_resolution_um': 10,
            'layers': [{'x_over_x0': 0.01}] * 3})
        payload = run_json(self, 'multiple_scattering.py', stack)
        self.assertTrue(any('measuring' in w for w in payload['warnings']))

    def test_mdr_definition_is_named(self):
        """E-M3: MDR = sqrt(1 - ms^2)/k = 3096.065 GV here; 1/k = 3096.243 GV."""
        payload = run_json(self, 'multiple_scattering.py', self.STACK)
        self.assertIn('mdr_definition', payload)


# --------------------------------------------------------------------- E-6 status labels
STATUS_CASES = {
    'calorimeter_resolution.py': ['--fit', ASSETS / 'calorimeter-response.example.json'],
    'cherenkov_angle.py': ['--index', '1.05', '--species', 'pi', 'K'],
    'frontend_response.py': ['enc', '--capacitance', '10', '--peaking', '25'],
    'multiple_scattering.py': [ASSETS / 'detector-stack.example.json'],
    'pid_separation_power.py': ['--mode', 'tof', '--species', 'pi', 'K'],
    'pileup_reweight.py': [ASSETS / 'pileup-profiles.example.json'],
    'tag_and_probe_efficiency.py': ['--pass-count', '92', '--total', '100'],
    'xmax_gaisser_hillas.py': ['--n-max', '2e7', '--x-max', '750', '--x0', '-60',
                               '--lambda-param', '60'],
}


# Scripts written after F-04 follow the plugin-wide contract of core/status.py instead: "status" is the run status
# and the artifact label is echoed as "status_label" (toy_spectrometer.py: its output is always synthetic; propagate_scale_distortion.py, build_response.py and mix_period_responses.py take --status).
OUTDIR = Path(tempfile.gettempdir())
F04_CASES = {
    'species_response.py': ['from-rates', '--rates', ASSETS / 'sign-rates.example.json', '--out', OUTDIR / 'species.json'],
    'charge_confusion_rate.py': ['gaussian-core', '--edges', '10', '100', '--sigma-inv-r', '0.002'],
    'survival_feeddown.py': ['compute', '--layers', ASSETS / 'survival-layers.example.json', '--species',
                             ASSETS / 'survival-species.example.json', '--xs', ASSETS / 'survival-xs.example.json'],
    'beam_test_checks.py': ['pointing', '--input', ASSETS / 'beam-test-checks.example.json'],
    'stress_screening.py': ['yield', '--input', ASSETS / 'stress-screening.example.json'],
    'efficiency_correction_factors.py': ['--input', ASSETS / 'efficiency-correction-factors.example.json'],
    'environment_response.py': ['fit', '--input', ASSETS / 'environment-response.example.json'],
    'trigger_rate.py': ['--input', ASSETS / 'trigger-menu.example.json'],
    'trigger_selection_optimize.py': ['--input', ASSETS / 'trigger-selection.example.json'],
    'reference_sizing.py': ['--input', ASSETS / 'reference-sizing.example.json', '--status', 'synthetic'],
    'coincidence_logic.py': ['veto', '--set', 'veto_rate_hz=1e5', '--set', 'veto_width_s=1e-6', '--set', 'veto_channels=1', '--set', 'veto_required_channels=1',
                             '--set', 'self_veto_probability=0'],
    'trigger_emulation_check.py': ['online-inputs', '--recorded', ASSETS / 'response-events.example.csv', '--emulation', ASSETS / 'response-events.example.csv',
                                   '--input', 'truth', '--alpha', '0.01', '--data-source', 'unknown', '--samples', 'independent'],
    'detector_atlas.py': ['validate', '--today', '2026-11-08'],
    'tracker_resolution.py': ['momentum', '--positions-m', '0', '0.5', '1', '--point-resolution-um', '10',
                              '--field-tesla', '1', '--x-over-x0', '0.05', '--charge', '1', '--beta', '1', '--pt', '10'],
    'mix_period_responses.py': ['stack', '--period', f"e1={ASSETS / 'response-synthetic.example.json'}", '--out',
                                OUTDIR / 'stack.json'],
    'build_response.py': ['build', ASSETS / 'response-events.example.csv', '--truth-col', 'truth', '--reco-col',
                          'reco', '--weight-col', 'weight', '--selected-col', 'selected', '--truth-edges', '0', '10',
                          '20', '30', '--reco-edges', '0', '10', '20', '30', '--variable', 'x', '--unit', 'GeV',
                          '--normalization', 'conditional_on_generated', '--acceptance', 'outside_matrix',
                          '--residual', 'difference', '--intended-use', 'forward_folding', '--artifact-id', 'a',
                          '--objective', 'SYNTHETIC', '--created', '2026-10-17', '--out', OUTDIR / 'resp.json'],
    'stability_monitor.py': [ASSETS / 'stability-series.example.csv', '--time-column', 'time_s', '--value-column',
                             'value', '--error-column', 'error', '--false-alarm', '0.05', '--toys', '500',
                             '--seed', '1'],
    'multisample_pid.py': ['charge', ASSETS / 'multisample-events.example.csv', '--layers', 'l1,l2,l3,l4',
                           '--response', ASSETS / 'multisample-response.example.json', '--method',
                           'truncated-mean', '--truncate-high', '0.25', '--no-path-correction'],
    'toy_spectrometer.py': ['resolution', ASSETS / 'toy-spectrometer.fictional.json', '--species', 'p',
                            '--rigidity', '10'],
    'propagate_scale_distortion.py': ['events', ASSETS / 'scale-distortion-events.example.csv', '--column', 'x',
                                      '--signed', '--edges', '1', '2', '4', '--mode', 'scale', '--scale', '0.01'],
    'check_geant4_study.py': ['spec', '--spec', ASSETS / 'geant4-study-spec.example.json'],
    'design_estimates.py': ['budget-sum', '--estimates', '1', '2', '--uncertainties', '0.1', '0.2'],
    'g4kit.py': ['list'],
    'evaluate_design.py': ['plan', '--artifacts', PLUGIN / 'contracts' / 'fixtures' / 'design' / 'spectrometer' / 'artifacts'],
    'geant4_benchmarks.py': ['reference', '--study-spec', ASSETS / 'geant4-study-spec.example.json', '--material',
                             'Si_study', '--particle', 'mu-', '--energy-mev', '10000', '--thickness-mm', '0.3'],
    'extract_names.py': ['--surface', 'N11', '--root', ASSETS, '--out', OUTDIR / 'naming-n11.json'],
    'software_compensation.py': ['generate', '--config', ASSETS / 'software-compensation.example.json', '--kind', 'negative', '--events-per-energy', '20', '--cells-out', OUTDIR / 'swc-f04-cells.csv', '--events-out', OUTDIR / 'swc-f04-events.csv'],
    'transition_radiation.py': ['window', '--l1-um', '15', '--l2-um', '200', '--omega1-ev', '20', '--formula-set', 'analytic', '--hypothesis', 'e=0.000511', '--momentum', '2'],
    'alignment_solver.py': ['example', '--out', OUTDIR / 'alignment-example.json'],
    'split_track_resolution.py': ['--example-out', OUTDIR / 'split-track-example.json'],
    'calibration_solver.py': ['scale', '--example', '--reference', 'absolute', '--reference-value', '135.0', '--chain-position', 'example', '--period', 'P0', '--min-entries', '100', '--tolerance', '0.01', '--offset-threshold', '0.1', '--target-precision', '0.01', '--floor', '0.003', '--out', OUTDIR / 'calibration-solver-example.json'],
    'calorimeter_cluster_shapes.py': ['example'],
    'silicon_hits.py': ['example', '--out', OUTDIR / 'silicon-hits-example.json'],
    'momentum_scale_fit.py': ['example', '--out', OUTDIR / 'momentum-scale-example.csv'],
    'cherenkov_ring_reconstruction.py': ['reconstruct', '--input', ASSETS / 'ring-reconstruction.example.json'],
    'cherenkov_time_imaging.py': ['reconstruct', '--input', ASSETS / 'time-imaging.example.json'],
}


class StatusLabelTests(_TempFiles, unittest.TestCase):
    """E-6: replicate cosmic_ray_flux.py: --status (choices = core artifact_statuses,
    default unvalidated) echoed as the top-level key 'status'."""

    # The three file-input scripts read the status of their input; the shipped assets say "synthetic".
    FILE_STATUS = {'calorimeter_resolution.py', 'multiple_scattering.py', 'pileup_reweight.py'}

    def test_every_script_echoes_status(self):
        self.assertEqual(set(STATUS_CASES) | set(F04_CASES), {p.name for p in SCRIPTS.glob('*.py')})
        self.assertFalse(set(STATUS_CASES) & set(F04_CASES))
        for script, args in STATUS_CASES.items():
            with self.subTest(script=script):
                default = run_json(self, script, *args)
                self.assertEqual(default.get('status'), 'synthetic' if script in self.FILE_STATUS else 'unvalidated')
                labelled = run_json(self, script, *args, '--status', 'synthetic')
                self.assertEqual(labelled.get('status'), 'synthetic')

    def test_f04_scripts_report_a_run_status_and_a_label(self):
        sys.path.insert(0, str(PLUGIN))
        from core.status import ARTIFACT_LABELS, RUN_STATUSES
        for script, args in F04_CASES.items():
            with self.subTest(script=script):
                payload = run_json(self, script, *args)
                self.assertIn(payload.get('status'), RUN_STATUSES)
                self.assertIn(payload.get('status_label'), ARTIFACT_LABELS)

    def test_status_in_an_input_file_propagates(self):
        stack = json.loads((ASSETS / 'detector-stack.example.json').read_text(encoding='utf-8'))
        stack['status'] = 'synthetic'
        payload = run_json(self, 'multiple_scattering.py', self.write('s.json', stack))
        self.assertEqual(payload['status'], 'synthetic')


    def test_statuses_tuple_matches_the_core_vocabulary(self):
        import ast
        vocab = json.loads((PLUGIN / 'contracts' / 'vocab' / 'core.json').read_text(encoding='utf-8'))
        expected = set(vocab['vocabularies']['artifact_statuses'])
        for path in sorted(p for p in SCRIPTS.glob('*.py') if p.name not in F04_CASES):
            with self.subTest(script=path.name):
                tree = ast.parse(path.read_text(encoding='utf-8'))
                values = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                          and any(getattr(t, 'id', None) == 'STATUSES' for t in node.targets)]
                self.assertEqual(len(values), 1)
                self.assertEqual(set(values[0]), expected)
                self.assertEqual(len(values[0]), len(expected))


# --------------------------------------------------------------------- E-17 uniform JSON errors
INVALID_CASES = [
    ('calorimeter_resolution.py', ['--evaluate', '--energy', '-1']),
    ('calorimeter_resolution.py', []),                                  # argparse: mode missing
    ('cherenkov_angle.py', ['--index', '0.9', '--species', 'pi', 'K']),
    ('frontend_response.py', ['enc', '--capacitance', '-1', '--peaking', '25']),
    ('frontend_response.py', ['no-such-command']),                      # argparse: bad choice
    ('multiple_scattering.py', [ASSETS / 'detector-stack.example.json', '--beta', '2']),
    ('pid_separation_power.py', ['--mode', 'tof', '--species', 'pi', 'pi']),
    ('pileup_reweight.py', []),                                         # argparse: bundle missing
    ('tag_and_probe_efficiency.py', ['--pass-count', '5', '--total', '3']),
    ('tag_and_probe_efficiency.py', ['--pass-count', 'x', '--total', '3']),  # argparse: type
    ('xmax_gaisser_hillas.py', ['--n-max', '1', '--x-max', '1', '--x0', '2', '--lambda-param', '1']),
]


class UniformErrorTests(unittest.TestCase):
    def test_invalid_input_is_exit_2_with_a_json_error(self):
        for script, args in INVALID_CASES:
            with self.subTest(script=script, args=[str(a) for a in args]):
                proc = run(self, script, *args)
                self.assertEqual(proc.returncode, 2)
                self.assertNotIn('Traceback', proc.stderr)
                self.assertIn('error:', proc.stderr)
                payload = strict_json(proc.stdout)
                self.assertIs(payload['ok'], False)
                self.assertEqual(payload['status'], 'failed')  # core artifact_statuses
                self.assertEqual(payload['error_kind'], 'invalid-input')
                self.assertTrue(payload['error'])


# --------------------------------------------------------------------- E-T2, E-F1, E-U1
class SmallCliTests(_TempFiles, unittest.TestCase):
    def test_tag_and_probe_names_the_interval_type(self):
        """E-T2: 0/50 at 0.95 gives the central upper end 0.0711217 (beta.ppf(0.975, 1, 50));
        the one-sided 95 % limit would be 1 - 0.05**(1/50) = 0.0581551."""
        payload = run_json(self, 'tag_and_probe_efficiency.py', '--pass-count', '0', '--total', '50')
        self.assertEqual(payload['interval_type'], 'central')
        self.assertAlmostEqual(payload['upper_bound'], 0.07112173646419764, delta=1e-9)

    def test_channels_must_be_an_integer(self):
        """E-F1: --channels 2.5 was accepted."""
        proc = run(self, 'frontend_response.py', 'noise-rate', '--threshold', '4', '--peaking', '25',
                   '--channels', '2.5', '--window', '100')
        self.assertEqual(proc.returncode, 2)

    def test_leakage_scale_has_a_subcommand(self):
        """E-F1: (263.15/293.15)^2 exp(-1.21/(2k) (1/263.15 - 1/293.15)) = 0.0525378697."""
        payload = run_json(self, 'frontend_response.py', 'leakage-scale', '--current', '1',
                           '--from-celsius', '20', '--to-celsius', '-10')
        self.assertAlmostEqual(payload['leakage_na'], 0.05253786967313066, delta=1e-12)

    def test_unsorted_bin_centers_are_refused(self):
        """E-U1."""
        path = self.write('pu.json', {'data_profile': [1, 2, 3], 'mc_profile': [1, 2, 3],
                                      'bin_centers': [2, 0, 1]})
        proc = run(self, 'pileup_reweight.py', path)
        self.assertEqual(proc.returncode, 1)  # file-content error, as test_nan_bin_center_is_not_ok
        payload = strict_json(proc.stdout)
        self.assertFalse(payload['ok'])
        self.assertIn('bin_centers', payload['error'])

    def test_raw_profile_totals_are_reported(self):
        """E-U1: the example data profile sums to 0.99964060 (mass lost above the last bin)."""
        payload = run_json(self, 'pileup_reweight.py', ASSETS / 'pileup-profiles.example.json')
        self.assertAlmostEqual(payload['input_totals']['data'], 0.9996405979750262, delta=1e-12)



# --------------------------------------------------------------------- N-C1, N-F2, E-U1 edges, E-M1 species
class AuditFollowUpTests(_TempFiles, unittest.TestCase):
    def test_radiator_length_is_checked_below_threshold(self):
        """N-C1: with both species below threshold the radiator length was never validated."""
        proc = run(self, 'cherenkov_angle.py', '--index', '1.05', '--species', 'pi', 'K', '--momentum', '0.3',
                   '--radiator-length', '-1')
        self.assertEqual(proc.returncode, 2)
        self.assertIn('radiator_length', strict_json(proc.stdout)['error'])

    def test_large_velocity_resolution_warns(self):
        payload = run_json(self, 'cherenkov_angle.py', '--index', '1.05', '--species', 'pi', 'K', '--momentum', '10',
                           '--single-photon-resolution', '5000')
        self.assertTrue(any('beta resolution' in w for w in payload['warnings']), payload['warnings'])

    def test_enc_without_noise_has_no_dominant_term(self):
        """N-F2."""
        payload = run_json(self, 'frontend_response.py', 'enc', '--capacitance', '0', '--peaking', '25')
        self.assertIsNone(payload['dominant_term'])

    def test_bin_center_outside_its_edges_is_refused(self):
        path = self.write('pu.json', {'data_profile': [1, 2, 3], 'mc_profile': [1, 2, 3],
                                      'bin_centers': [0.5, 1.5, 3.5], 'bin_edges': [0, 1, 2, 3]})
        proc = run(self, 'pileup_reweight.py', path)
        self.assertEqual(proc.returncode, 1)
        self.assertIn('outside its bin', strict_json(proc.stdout)['error'])

    def test_species_sets_mass_and_charge_and_refuses_a_conflicting_charge(self):
        stack = ASSETS / 'detector-stack.example.json'
        by_species = run_json(self, 'multiple_scattering.py', stack, '--rigidity', '2', '--species', 'He4')
        by_mass = run_json(self, 'multiple_scattering.py', stack, '--rigidity', '2', '--charge', '2',
                           '--mass', str(pid_separation_power.MASSES_GEV['He4']))
        self.assertAlmostEqual(by_species['beta'], by_mass['beta'], delta=1e-15)
        self.assertEqual(by_species['charge_number'], 2)
        proc = run(self, 'multiple_scattering.py', stack, '--species', 'He4', '--charge', '1')
        self.assertEqual(proc.returncode, 2)

    def test_mdr_with_derived_beta_is_close_to_the_relativistic_value(self):
        """At a few TV a proton has beta = 1 to 1e-7, so the MDR solved with beta(R) equals the closed form."""
        stack = ASSETS / 'detector-stack.example.json'
        fixed = run_json(self, 'multiple_scattering.py', stack)
        derived = run_json(self, 'multiple_scattering.py', stack, '--species', 'p')
        self.assertEqual(derived['beta_source'], 'derived from rigidity, charge and mass')
        self.assertAlmostEqual(derived['maximum_detectable_rigidity_gv'], fixed['maximum_detectable_rigidity_gv'],
                               delta=1e-6 * fixed['maximum_detectable_rigidity_gv'])


if __name__ == '__main__':
    unittest.main()

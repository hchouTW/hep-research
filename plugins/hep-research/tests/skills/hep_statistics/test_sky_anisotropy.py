"""skills/hep-statistics/scripts/sky_anisotropy.py (hep-statistics DOM-1): HEALPix pixelization, the exposure-map
format, the joint multipole fit with exposure (multipole coupling), the toy-calibrated isotropic null, the angular
correlation function, their applicability conditions and the propagation of the ledger.

Four-part set (spec Part B section 7.1):
- oracle: RING pix2ang/ang2pix round trip at every pixel for nside 1..32 and the nside-1 pixel centres of Gorski et al.
  (2005); equal areas (uniform directions give pixel counts compatible with equal probabilities); real harmonics
  against their closed forms for l <= 2 and orthonormal under pixel quadrature; on Asimov skies (expected counts) the
  joint fit returns the injected a_lm exactly on a partial sky, the dipole-only fit there is biased by exactly the
  coupling K11^-1 K12 a2, and the inverse-exposure estimator on a full non-uniform sky returns the injected dipole;
  pair counts against a brute-force double loop; the isotropic pair-count mean of a uniform full sky against N(N-1)/2
  (1 - cos psi)/2;
- coverage (null calibration): on a uniform full sky the toy p-value of the dipole amplitude agrees with the
  analytic chi2(3) law; the Clopper-Pearson interval of the toys against scipy (n up to 1e5) and 2000 toys through the
  CLI; the lmax-shift chi2 is calibrated with the same toys (the toy statistic equals the reported chi2); the
  correlation p at one scale has global = local and its size is at most nominal (150 isotropic skies); the covariance
  pulls are not tested here; the agreement on non-uniform maps and the injection-recovery bias are studies
  (docs/dev/hep-statistics-plan/studies/DOM-1/, development record; source repository only), not claimed here;
- negative benchmarks: a partial-sky isotropy p-value without toys is incomplete (exit 3) and never analytic; the
  inverse-exposure estimator on a partial sky fails (exit 1, multipole-coupling); a singular coupling matrix fails;
  a dipole-only fit of a sky with a quadrupole warns (lmax-sensitivity); gaussian-limit warns at 1000 events on the
  partial sky and passes at 20000 on a uniform one; coupling-conditioning warns on a polar cap at lmax 3;
  intensity-positive warns on events at the north pole; an arithmetic error is JSON (exit 1); a missing declaration is
  incomplete (exit 3); malformed maps and events, an event without
  exposure, lmax missing or above the cap, toys without a seed are rejected (exit 2); NumPy missing is incomplete;
- label and ledger: the ledger reaches result_artifact.py and the publication gate summary; the contract equals the
  generated table and passes tool_contract.check;
- amplitude upper limit (FUP4-DOM1): --upper-limit-cl gives core/stats/intervals.py norm_upper_limit on the reported
  dipole and its isotropic covariance (the construction's oracles are in tests/core/test_intervals_norm_limit.py);
  without the flag no key is added; out-of-range CLs and the inverse-exposure method are rejected.
All inputs SYNTHETIC.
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
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/sky_anisotropy.py"
OPERATIONS = ("map", "multipole", "correlation")


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"dom1_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def names(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


class Sky:
    """Temporary files for one CLI run."""

    def __init__(self, sa):
        self.tool = sa
        self.scratch = tempfile.TemporaryDirectory()
        self.dir = Path(self.scratch.name)

    def map_file(self, doc):
        p = self.dir / "map.json"
        p.write_text(json.dumps(doc))
        return str(p)

    def events_file(self, theta, phi, name="ev.csv"):
        p = self.dir / name
        lines = ["ra_deg,dec_deg"] + [f"{math.degrees(f)!r},{90 - math.degrees(t)!r}" for t, f in zip(theta, phi)]
        p.write_text("\n".join(lines) + "\n")
        return str(p)

    def run(self, *argv, appl=None):
        argv = list(argv)
        if appl is not None:
            (self.dir / "appl.json").write_text(json.dumps(appl))
            argv += ["--applicability", str(self.dir / "appl.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = self.tool.main(argv)
            except SystemExit as exc:  # argparse errors
                code = exc.code
        return code, json.loads(buf.getvalue())

    def close(self):
        self.scratch.cleanup()


def uniform_map(nside=8, frame="equatorial"):
    return {"format": "sky-exposure-map/1", "nside": nside, "ordering": "ring", "frame": frame,
            "exposure": [1.0] * (12 * nside * nside), "provenance": "SYNTHETIC uniform full sky"}


def modulated_map(sa, nside=8, eps=0.6):
    """Full sky, exposure 1 + eps z (non-uniform, every pixel exposed)."""
    v, _, _ = sa.pixel_vectors(nside)
    return {"format": "sky-exposure-map/1", "nside": nside, "ordering": "ring", "frame": "equatorial",
            "exposure": [float(1 + eps * z) for z in v[:, 2]], "provenance": "SYNTHETIC 1 + 0.6 z"}


def intensity_counts(sa, emap, coeffs, total):
    """Asimov counts: total x omega_p Omega Phi(u_p) / sum (Phi = sum a_lm Y_lm, coeffs {(l, m): a})."""
    lmax = max(ell for ell, _ in coeffs)
    _, th, ph = emap.vectors
    y = sa.real_ylm(lmax, th, ph)
    a = np.zeros(y.shape[1])
    for (ell, m), v in coeffs.items():
        a[ell * ell + ell + m] = v
    mu = emap.exposure * emap.omega * (y @ a)
    return total * mu / mu.sum(), a


@unittest.skipIf(np is None, "NumPy is needed")
class Healpix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("sky_anisotropy")

    def test_round_trip_every_pixel(self):
        for nside in (1, 2, 4, 8, 16, 32):
            p = np.arange(self.tool.npix_of(nside))
            th, ph = self.tool.pix2ang_ring(nside, p)
            np.testing.assert_array_equal(self.tool.ang2pix_ring(nside, th, ph), p)

    def test_nside1_centres(self):
        th, ph = self.tool.pix2ang_ring(1, np.arange(12))
        np.testing.assert_allclose(np.cos(th), [2 / 3] * 4 + [0] * 4 + [-2 / 3] * 4, atol=1e-15)
        np.testing.assert_allclose(np.degrees(ph), [45, 135, 225, 315, 0, 90, 180, 270, 45, 135, 225, 315], atol=1e-12)

    def test_equal_areas(self):
        rng = np.random.default_rng(20261216)
        n, nside = 400000, 8
        z, phi = rng.uniform(-1, 1, n), rng.uniform(0, 2 * math.pi, n)
        c = np.bincount(self.tool.ang2pix_ring(nside, np.arccos(z), phi), minlength=768)
        chi2 = float(((c - n / 768) ** 2 / (n / 768)).sum())
        self.assertLess(abs(chi2 - 767) / math.sqrt(2 * 767), 4.0)  # chi2(767) within 4 sigma

    def test_points_near_a_centre_stay_in_its_pixel(self):
        nside = 16
        v, th, ph = self.tool.pixel_vectors(nside)
        small = 0.05 * math.sqrt(4 * math.pi / self.tool.npix_of(nside))
        for dt, dp in ((small, 0), (-small, 0), (0, small), (0, -small)):
            t = np.clip(th + dt, 0, math.pi)
            np.testing.assert_array_equal(self.tool.ang2pix_ring(nside, t, ph + dp / np.maximum(np.sin(th), 0.05)),
                                          np.arange(self.tool.npix_of(nside)))

    def test_bad_nside(self):
        for bad in (0, 3, 12, 128, 2.0, True):
            with self.assertRaises(self.tool.SkyError):
                self.tool.check_nside(bad)

    def test_harmonics_closed_forms_and_orthonormality(self):
        v, th, ph = self.tool.pixel_vectors(4)
        y = self.tool.real_ylm(2, th, ph)
        x, yy, z = v.T
        c1, c2 = math.sqrt(3 / (4 * math.pi)), math.sqrt(15 / (4 * math.pi))
        expect = {(0, 0): np.full_like(x, 1 / math.sqrt(4 * math.pi)), (1, -1): c1 * yy, (1, 0): c1 * z,
                  (1, 1): c1 * x, (2, -2): c2 * x * yy, (2, -1): c2 * yy * z,
                  (2, 0): math.sqrt(5 / (16 * math.pi)) * (3 * z * z - 1), (2, 1): c2 * x * z,
                  (2, 2): 0.5 * c2 * (x * x - yy * yy)}
        for (ell, m), ref in expect.items():
            np.testing.assert_allclose(y[:, ell * ell + ell + m], ref, atol=1e-14, err_msg=str((ell, m)))
        _, th, ph = self.tool.pixel_vectors(16)
        y = self.tool.real_ylm(4, th, ph)
        gram = y.T @ y * (4 * math.pi / len(th))
        self.assertLess(float(np.abs(gram - np.eye(25)).max()), 2e-3)


@unittest.skipIf(np is None, "NumPy is needed")
class MultipoleOracles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("sky_anisotropy")
        cls.ground = cls.tool.read_exposure_map(cls.tool.sommers_ground_exposure(16, -35.0, 60.0))

    def test_joint_fit_recovers_asimov_coefficients_on_a_partial_sky(self):
        coeffs = {(0, 0): 1.0, (1, 1): 0.04, (1, -1): -0.03, (1, 0): 0.05, (2, 0): 0.06, (2, 2): -0.03}
        counts, a = intensity_counts(self.tool, self.ground, coeffs, 1e5)
        fit = self.tool.multipole_fit(self.ground, counts, 2)
        np.testing.assert_allclose(fit["a"] / fit["a"][0], a / a[0], atol=1e-10)
        d = fit["dipole"]["vector"]
        np.testing.assert_allclose(d, math.sqrt(3) * np.array([0.04, -0.03, 0.05]), atol=1e-10)

    def test_dipole_only_fit_is_biased_by_the_coupling(self):
        coeffs = {(0, 0): 1.0, (1, 0): 0.05, (2, 0): 0.10}
        counts, a = intensity_counts(self.tool, self.ground, coeffs, 1e5)
        fit1 = self.tool.multipole_fit(self.ground, counts, 1)
        _, k = self.tool.coupling_matrix(self.ground, 2)
        # truncated fit: a1_hat = K11^-1 (K11 a1 + K12 a2) = a1 + K11^-1 K12 a2
        pred = a[:4] + np.linalg.solve(k[:4, :4], k[:4, 4:] @ a[4:])
        np.testing.assert_allclose(fit1["a"], pred * fit1["a"][0] / pred[0], rtol=1e-9, atol=1e-9 * fit1["a"][0])
        bias_z = fit1["dipole"]["vector"][2] - math.sqrt(3) * 0.05
        self.assertGreater(abs(bias_z), 0.01)  # the quadrupole leaks into the dipole on a partial sky

    def test_inverse_exposure_on_a_full_non_uniform_sky(self):
        emap = self.tool.read_exposure_map(modulated_map(self.tool, 16))
        counts, _ = intensity_counts(self.tool, emap, {(0, 0): 1.0, (1, 1): 0.05, (1, 0): -0.04, (2, 1): 0.05}, 1e6)
        d = self.tool.inverse_exposure_dipole(emap, counts)["vector"]
        np.testing.assert_allclose(d, math.sqrt(3) * np.array([0.05, 0.0, -0.04]), atol=2e-3)

    def test_joint_and_inverse_exposure_agree_on_a_uniform_sky(self):
        emap = self.tool.read_exposure_map(uniform_map(16))
        rng = np.random.default_rng(31)
        counts = rng.multinomial(5000, np.full(emap.npix, 1 / emap.npix)).astype(float)
        j = self.tool.multipole_fit(emap, counts, 1)["dipole"]["vector"]
        s = self.tool.inverse_exposure_dipole(emap, counts)["vector"]
        np.testing.assert_allclose(j, s, atol=2e-3)

    def test_isotropic_covariance_matches_the_uniform_sky(self):
        emap = self.tool.read_exposure_map(uniform_map(16))
        counts = np.full(emap.npix, 3.0)
        cov = np.asarray(self.tool.multipole_fit(emap, counts, 1)["dipole"]["covariance"])
        np.testing.assert_allclose(cov, np.eye(3) * 3 / counts.sum(), rtol=3e-3, atol=1e-9)

    def test_clopper_pearson_against_scipy(self):
        """Review B1: the interval at n 2000, k 1000 (it overflowed) and at small and large n, against
        scipy.stats.beta.ppf."""
        try:
            from scipy.stats import beta
        except ImportError:
            self.skipTest("SciPy is not installed")
        for k, n in ((1000, 2000), (0, 2000), (1, 2000), (2000, 2000), (1100, 1100 * 2), (3, 10), (0, 1), (7, 100000)):
            lo, hi = self.tool._clopper_pearson(k, n)
            want_lo = beta.ppf(0.025, k, n - k + 1) if k > 0 else 0.0
            want_hi = beta.ppf(0.975, k + 1, n - k) if k < n else 1.0
            self.assertAlmostEqual(lo, want_lo, delta=1e-10, msg=(k, n))
            self.assertAlmostEqual(hi, want_hi, delta=1e-10, msg=(k, n))

    def test_clopper_pearson_is_the_core_interval(self):
        """FUP4-REUSE (gate-4 G4-6): the toy-fraction interval is core/stats/tail_estimation.clopper_pearson (no own
        incomplete beta), at the default 95 % and at other levels, as a list."""
        from core.stats import tail_estimation
        for k, n in ((0, 1), (1, 1), (3, 10), (1000, 2000), (0, 100000), (7, 100000), (99999, 100000)):
            for cl in (0.6827, 0.95):
                got = self.tool._clopper_pearson(k, n, cl)
                self.assertIsInstance(got, list)
                self.assertEqual(got, list(tail_estimation.clopper_pearson(k, n, cl)), (k, n, cl))
        self.assertEqual(self.tool._clopper_pearson(5, 50), list(tail_estimation.clopper_pearson(5, 50, 0.95)))
        self.assertFalse(hasattr(self.tool, "_cp_large"))

    def test_chi2_3_tail(self):
        for x, p in ((0.0, 1.0), (7.814727903251178, 0.05), (11.344866730144373, 0.01)):
            self.assertAlmostEqual(self.tool.chi2_3_sf(x), p, places=12)


@unittest.skipIf(np is None, "NumPy is needed")
class MultipoleCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("sky_anisotropy")

    def setUp(self):
        self.sky = Sky(self.tool)
        self.addCleanup(self.sky.close)

    def iso_events(self, doc, n, seed):
        emap = self.tool.read_exposure_map(doc)
        th, ph = self.tool.isotropic_directions(emap, n, np.random.default_rng(seed))
        return self.sky.events_file(th, ph)

    def test_uniform_sky_toys_agree_with_the_analytic_law(self):
        doc = uniform_map(8)
        ev = self.iso_events(doc, 2000, 41)
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "1",
                                 "--toys", "600", "--seed", "5")
        self.assertEqual(code, 0, out)
        null = out["null"]
        self.assertIn("p_analytic", null)
        self.assertLess(abs(null["fraction_exceed"] - null["p_analytic"]), 0.07)
        item = names(out)["analytic-null"]
        self.assertEqual((item["result"], item["action"]), ("pass", "none"))  # inside its domain: the check passes
        code, out2 = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "1")
        self.assertEqual(code, 0)
        self.assertEqual(out2["null"]["p_value"], out2["null"]["p_analytic"])

    def test_partial_sky_needs_toys(self):
        doc = self.tool.sommers_ground_exposure(8, -35.0, 60.0)
        ev = self.iso_events(doc, 800, 42)
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "2")
        self.assertEqual(code, 3)
        self.assertEqual(out["status"], "incomplete")
        self.assertIn("calibration-not-done", out["incomplete_reasons"])
        self.assertIsNone(out["null"]["p_value"])
        self.assertNotIn("p_analytic", out["null"])
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "2",
                                 "--toys", "200", "--seed", "6")
        self.assertEqual(code, 0, out)
        item = names(out)["analytic-null"]
        self.assertEqual((item["result"], item["action"]), ("fail", "method-switched"))
        self.assertGreater(out["null"]["p_value"], 0)
        self.assertEqual(names(out)["ensemble-consistency"]["result"], "pass")
        code, again = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax",
                                   "2", "--toys", "200", "--seed", "6")
        self.assertEqual(again["null"], out["null"])  # the same seed gives the same toys

    def test_inverse_exposure_on_a_partial_sky_fails(self):
        doc = self.tool.sommers_ground_exposure(8, -35.0, 60.0)
        ev = self.iso_events(doc, 300, 43)
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "1",
                                 "--method", "inverse-exposure")
        self.assertEqual(code, 1)
        self.assertEqual(out["status"], "failed")
        self.assertIsNone(out["dipole"])
        self.assertEqual(names(out)["multipole-coupling"]["result"], "fail")

    def test_lmax_sensitivity_warns_when_a_quadrupole_couples(self):
        doc = self.tool.sommers_ground_exposure(8, -35.0, 60.0)
        emap = self.tool.read_exposure_map(doc)
        rng = np.random.default_rng(44)
        th, ph = self.tool.isotropic_directions(emap, 60000, rng)
        z = np.cos(th)
        keep = rng.uniform(0, 1, len(z)) < (1 + 0.5 * (3 * z * z - 1)) / 2.0  # a strong quadrupole
        ev = self.sky.events_file(th[keep][:20000], ph[keep][:20000])
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "1",
                                 "--toys", "200", "--seed", "7")
        self.assertEqual(code, 0, out)
        self.assertLess(out["lmax_sensitivity"][0]["p_toys"], 0.01)  # calibrated with the same toys
        item = names(out)["lmax-sensitivity"]
        self.assertEqual(item["evidence"]["value"]["p"], "p_toys")
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertTrue(any(w.startswith("lmax-sensitivity") for w in out["warnings"]))
        self.assertEqual(out["dipole"]["conditional_on_lmax"], 1)
        self.assertEqual([r["lmax"] for r in out["lmax_sensitivity"]], [2])

    def quadrupole_run(self, lmax):
        """The multipole command on a noise-free quadrupole sky seen by the southern detector (about 1e5 events)."""
        doc = self.tool.sommers_ground_exposure(8, -35.0, 60.0)
        emap = self.tool.read_exposure_map(doc)
        v, th, ph = self.tool.pixel_vectors(8)
        rate = np.asarray(emap.exposure) * (1 + 0.1 * (1 - v[:, 2] ** 2) - 0.2 * v[:, 2] ** 2)
        n = np.rint(rate * 100000 / rate.sum()).astype(int)
        return self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events",
                            self.sky.events_file(np.repeat(th, n), np.repeat(ph, n)), "--lmax", str(lmax))[1]

    def test_the_refit_below_the_declared_lmax_is_not_held_against_it(self):
        """sci-fix SKY-LMAX-SENSITIVITY-REFIT: at the right lmax 2 only the refit at 1 moves the dipole, and the check
        passes; at the too low lmax 1 the refit at 2 moves it, and the check warns."""
        right, low = self.quadrupole_run(2), self.quadrupole_run(1)
        rows = {r["lmax"]: r["p_gaussian_limit"] for r in right["lmax_sensitivity"]}
        self.assertLess(rows[1], 1e-10)
        self.assertGreater(rows[3], 0.5)
        self.assertEqual(names(right)["lmax-sensitivity"]["result"], "pass")
        self.assertFalse(any(w.startswith("lmax-sensitivity") for w in right.get("warnings", [])))
        self.assertEqual(names(low)["lmax-sensitivity"]["action"], "warned")

    def test_refit_verdict_and_error_growth_against_scipy(self):
        """Oracle (third party): the harmonics from scipy.special.lpmv, the fits by scipy.linalg.solve and the tail from
        scipy.stats.chi2. Counts n = w f with f = sum a_lm Y_lm give a = K^-1 Y^T n; at isotropy Cov(a) = a_00 Y_00 K^-1,
        d = sqrt(3) a_1m / a_00, and the shift of a nested refit has the covariance |Cov_big - Cov_small|. The check must
        warn exactly when the refit at lmax + 1 has p < 0.05."""
        try:
            from scipy import linalg, special, stats
        except ImportError:
            self.skipTest("SciPy is not installed")
        emap = self.tool.read_exposure_map(self.tool.sommers_ground_exposure(8, -35.0, 60.0))
        v, th, ph = self.tool.pixel_vectors(8)
        w = np.asarray(emap.exposure)
        rate = w * (1 + 0.1 * (1 - v[:, 2] ** 2) - 0.2 * v[:, 2] ** 2)
        n = np.rint(rate * 100000 / rate.sum())

        def fit(order):
            cols, dip = [], {}
            for ell in range(order + 1):
                for m in range(-ell, ell + 1):
                    k = abs(m)
                    norm = math.sqrt((2 * ell + 1) / (4 * math.pi) * math.factorial(ell - k) / math.factorial(ell + k))
                    turn = 1.0 if m == 0 else math.sqrt(2) * (np.cos(k * ph) if m > 0 else np.sin(k * ph))
                    if ell == 1:
                        dip[{1: 0, -1: 1, 0: 2}[m]] = len(cols)
                    cols.append((-1) ** k * norm * special.lpmv(k, ell, np.cos(th)) * turn)
            y, at = np.array(cols).T, [dip[i] for i in range(3)]
            inverse = linalg.solve(y.T @ (w[:, None] * y), np.eye(y.shape[1]), assume_a="pos")
            a = inverse @ (y.T @ n)
            return math.sqrt(3) * a[at] / a[0], 3 / math.sqrt(4 * math.pi) * inverse[np.ix_(at, at)], a[0]

        for lmax, moves in ((2, False), (1, True)):
            out = self.quadrupole_run(lmax)
            (d, cov, a00), (d_up, cov_up, _) = fit(lmax), fit(lmax + 1)
            p = stats.chi2.sf((d_up - d) @ linalg.solve((cov_up - cov) / a00, d_up - d), 3)
            self.assertEqual(p < 0.05, moves)
            self.assertEqual(names(out)["lmax-sensitivity"]["result"], "fail" if p < 0.05 else "pass")
            shown = names(out)["lmax-sensitivity"]["evidence"]["value"]["p_value"]
            self.assertAlmostEqual(shown, p, delta=1e-6)
        first = fit(1)[1]
        for row in self.tool.dipole_error_growth(emap, 4):
            cov = fit(row["lmax"])[1]
            np.testing.assert_allclose(row["component_ratio"], np.sqrt(np.diag(cov) / np.diag(first)), rtol=1e-7)
            self.assertAlmostEqual(row["largest_ratio"], math.sqrt(linalg.eigh(cov, first, eigvals_only=True)[-1]), 6)

    def test_dipole_error_growth(self):
        """Oracle: the spread of the fitted dipole over isotropic skies, for the fits at lmax 1 and 4. The ratios of the
        three component spreads must agree with component_ratio; the largest ratio is at least each of them."""
        emap = self.tool.read_exposure_map(self.tool.sommers_ground_exposure(8, -35.0, 60.0))
        growth = getattr(self.tool, "dipole_error_growth", None)
        self.assertIsNotNone(growth)
        rows = growth(emap, 4)
        self.assertEqual([r["lmax"] for r in rows], [1, 2, 3, 4])
        np.testing.assert_allclose(rows[0]["component_ratio"] + [rows[0]["largest_ratio"]], 1.0, rtol=1e-9)
        rate = np.asarray(emap.exposure) / np.sum(emap.exposure)
        skies = np.random.default_rng(3).multinomial(10 ** 9, rate, size=4000)   # 1e9 events: the ratio to a_00 is linear
        spread = {}
        for order in (1, 4):
            y, k = self.tool.coupling_matrix(emap, order)
            a = skies @ y @ np.linalg.inv(k)
            spread[order] = np.std(a[:, [3, 1, 2]] / a[:, :1], axis=0)
        np.testing.assert_allclose(rows[3]["component_ratio"], spread[4] / spread[1], rtol=0.08)
        self.assertGreaterEqual(rows[3]["largest_ratio"], max(rows[3]["component_ratio"]) * (1 - 1e-9))

    def test_dipole_error_growth_warns_before_the_condition_number(self):
        growth = {}
        for lmax, fires in ((2, False), (4, True)):
            out = self.quadrupole_run(lmax)
            item = names(out).get("dipole-error-growth")
            self.assertIsNotNone(item)
            self.assertEqual(item["result"], "fail" if fires else "pass")
            self.assertEqual(names(out)["coupling-conditioning"]["result"], "pass")
            growth[lmax] = out["coupling"]["dipole_error_growth"]
        self.assertEqual(growth[4][:2], growth[2])

    def test_singular_coupling_fails(self):
        doc = uniform_map(2)
        v, _, _ = self.tool.pixel_vectors(2)
        doc["exposure"] = [1.0 if z > 0.6 else 0.0 for z in v[:, 2]]  # only the polar cap: 4 pixels
        rng = np.random.default_rng(45)
        emap = self.tool.read_exposure_map(doc)
        th, ph = self.tool.isotropic_directions(emap, 200, rng)
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events",
                                 self.sky.events_file(th, ph), "--lmax", "2")
        self.assertEqual(code, 1)
        self.assertEqual(names(out)["coupling-matrix-regular"]["result"], "fail")

    def test_two_thousand_toys_and_the_toy_calibrated_shift(self):
        """Review B1: --toys 2000 overflowed in the binomial interval; SF1: the lmax shift is calibrated with the toys;
        SF2: gaussian-limit warns at 1000 events on the partial sky (sigma(a_00) / a_00 about 0.097)."""
        doc = self.tool.sommers_ground_exposure(8, -35.0, 60.0)
        ev = self.iso_events(doc, 1000, 17)
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "2",
                                 "--toys", "2000", "--seed", "1")
        self.assertEqual(code, 0, out)
        null = out["null"]
        self.assertEqual(null["n_toys"], 2000)
        lo, hi = null["interval_fraction_exceed"]
        self.assertTrue(0 <= lo <= null["fraction_exceed"] <= hi <= 1)
        rows = out["lmax_sensitivity"]
        self.assertEqual([r["lmax"] for r in rows], [1, 3])
        for r in rows:
            self.assertEqual(r["p_toys"], (r["toys_k_exceed"] + r["toys_failed"] + 1) / 2001)
        item = names(out)["lmax-sensitivity"]
        shown = item["evidence"]["value"]
        self.assertEqual((shown["refit_lmax"], shown["p_value"]), (3, rows[1]["p_toys"]))
        self.assertEqual(shown["p_value_lmax_minus_1_not_judged"], rows[0]["p_toys"])
        g = names(out)["gaussian-limit"]
        self.assertEqual((g["result"], g["action"]), ("fail", "warned"))
        self.assertAlmostEqual(g["evidence"]["value"]["monopole_relative_sd"], 0.097, delta=0.005)
        self.assertNotIn("sigma_amplitude_isotropic", out["dipole"])
        cov = np.asarray(out["dipole"]["covariance_isotropic"])
        self.assertAlmostEqual(out["dipole"]["sigma_component_rms_isotropic"], math.sqrt(np.trace(cov) / 3), places=12)
        # without toys the Gaussian-limit p is the one checked
        code, out2 = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "2")
        self.assertEqual(code, 3)
        self.assertEqual(names(out2)["lmax-sensitivity"]["evidence"]["value"]["p"], "p_gaussian_limit")
        self.assertTrue(all("p_toys" not in r for r in out2["lmax_sensitivity"]))

    def test_shift_statistic_equals_the_reported_chi2(self):
        doc = self.tool.sommers_ground_exposure(8, -35.0, 60.0)
        emap = self.tool.read_exposure_map(doc)
        th, ph = self.tool.isotropic_directions(emap, 3000, np.random.default_rng(18))
        counts = self.tool.bin_events(emap, np.degrees(ph), 90 - np.degrees(th))
        for lmax in (1, 2, 3):
            fit = self.tool.multipole_fit(emap, counts, lmax)
            rows = self.tool._lmax_sensitivity(emap, counts, lmax, fit)
            stat = self.tool.ShiftStatistic(emap, lmax)
            self.assertEqual(stat.lmaxes, [r["lmax"] for r in rows])
            for r, c in zip(rows, stat.chi2(counts)):
                self.assertAlmostEqual(c, r["chi2_shift"], delta=1e-8 * max(1.0, r["chi2_shift"]))

    def test_gaussian_limit_passes_with_many_events(self):
        doc = uniform_map(8)
        ev = self.iso_events(doc, 20000, 19)
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "1")
        self.assertEqual(code, 0, out)
        g = names(out)["gaussian-limit"]
        self.assertEqual(g["result"], "pass")
        self.assertAlmostEqual(g["evidence"]["value"]["monopole_relative_sd"], 1 / math.sqrt(20000), delta=1e-4)

    def test_coupling_conditioning_warns(self):
        """SF3: a polar cap (z > 0.5, nside 8) at lmax 3 has condition number about 1.6e6, still regular.

        The events sit at the exposed pixel centres, 16 each: on this cap a sampled isotropic sky of 3000 events fits
        a_00 only about 0.3 sigma from zero, so the sign of a_00 (and the exit code) would turn on which events fall
        near the cap edge, which differs between CPUs (CI hostile-paths leg, PR #484)."""
        doc = uniform_map(8)
        v, th, ph = self.tool.pixel_vectors(8)
        doc["exposure"] = [1.0 if z > 0.5 else 0.0 for z in v[:, 2]]
        cap = v[:, 2] > 0.5
        ev = self.sky.events_file(np.repeat(th[cap], 16), np.repeat(ph[cap], 16))
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "3")
        self.assertEqual(code, 3, out)  # no toys on a partial sky: incomplete; the conditioning warn is recorded
        item = names(out)["coupling-conditioning"]
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertGreater(out["coupling"]["condition_number"], 1e6)
        self.assertEqual(names(out)["coupling-matrix-regular"]["result"], "pass")

    def test_intensity_positive_warns(self):
        """SF3: every event near the north pole fitted at lmax 1 gives a dipole above 1, a negative intensity in the
        south: the fitted-intensity covariance is not computed."""
        doc = uniform_map(8)
        rng = np.random.default_rng(21)
        z = rng.uniform(0.9, 1.0, 500)
        ev = self.sky.events_file(np.arccos(z), rng.uniform(0, 2 * math.pi, 500))
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "1")
        self.assertEqual(code, 0, out)
        item = names(out)["intensity-positive"]
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertIsNone(out["dipole"]["covariance_fitted"])
        self.assertGreater(out["dipole"]["amplitude"], 1.0)

    def test_arithmetic_error_is_reported_as_json(self):
        doc = uniform_map(4)
        ev = self.iso_events(doc, 200, 22)
        real = self.tool._clopper_pearson

        def overflow(*a, **k):
            raise OverflowError("int too large to convert to float")
        self.tool._clopper_pearson = overflow
        self.addCleanup(setattr, self.tool, "_clopper_pearson", real)
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "1",
                                 "--toys", "10", "--seed", "1")
        self.assertEqual((code, out["status"], out["failure"]), (1, "failed", "arithmetic-error"))
        self.assertIn("OverflowError", out["error"])

    def test_missing_declaration_is_incomplete(self):
        doc = uniform_map(4)
        ev = self.iso_events(doc, 200, 23)
        real = ap.load

        def missing(entry, op):
            raise ap.DeclarationMissing(f"no declaration for {entry} {op}")
        ap.load = missing
        self.addCleanup(setattr, ap, "load", real)
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events", ev, "--lmax", "1")
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertEqual(out["incomplete_reasons"], ["applicability-declaration-missing"])

    def test_rejections(self):
        doc = uniform_map(4)
        ev = self.iso_events(doc, 50, 46)
        mf = self.sky.map_file(doc)
        for argv in (["--lmax", "0"], ["--lmax", "7"], ["--lmax", "1", "--toys", "5"],
                     ["--lmax", "1", "--toys", "0", "--seed", "1"], ["--lmax", "1", "--toys", "100001", "--seed", "1"]):
            code, out = self.sky.run("multipole", "--exposure-map", mf, "--events", ev, *argv)
            self.assertEqual((code, out["status"]), (2, "rejected"), argv)
        code, out = self.sky.run("multipole", "--exposure-map", mf, "--events", ev)  # lmax has no default
        self.assertEqual((code, out["status"]), (2, "rejected"))
        bad_maps = [dict(doc, ordering="nested"), dict(doc, nside=3), dict(doc, exposure=doc["exposure"][:-1]),
                    dict(doc, exposure=[-1.0] + doc["exposure"][1:]), dict(doc, exposure=[0.0] * 192),
                    dict(doc, format="healpix"), dict(doc, frame=""), dict(doc, extra=1),
                    dict(doc, nside=128, exposure=[1.0] * 196608)]
        for bad in bad_maps:
            code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(bad), "--events", ev,
                                     "--lmax", "1")
            self.assertEqual((code, out["status"]), (2, "rejected"), str(out)[:200])
        cap = dict(doc, exposure=[1.0 if i < 96 else 0.0 for i in range(192)])
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(cap), "--events", ev, "--lmax", "1")
        self.assertEqual((code, out["status"]), (2, "rejected"))  # events in pixels without exposure
        self.assertIn("without exposure", out["error"])
        bad_ev = self.sky.dir / "bad.csv"
        bad_ev.write_text("ra_deg,dec_deg\n10,95\n")
        code, out = self.sky.run("multipole", "--exposure-map", mf, "--events", str(bad_ev), "--lmax", "1")
        self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_missing_numpy_is_incomplete_and_help_needs_no_numpy(self):
        prog = ("import sys; sys.modules['numpy'] = None; sys.argv = ['sky_anisotropy.py'] + sys.argv[1:]; "
                f"import runpy; runpy.run_path({str(SCRIPTS / 'sky_anisotropy.py')!r}, run_name='__main__')")
        r = subprocess.run([sys.executable, "-c", prog, "multipole", "--exposure-map", "m.json", "--events", "e.csv",
                            "--lmax", "1"], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "incomplete")
        r = subprocess.run([sys.executable, "-c", prog, "--help"], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("multipole", r.stdout)


@unittest.skipIf(np is None, "NumPy is needed")
class Correlation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("sky_anisotropy")

    def setUp(self):
        self.sky = Sky(self.tool)
        self.addCleanup(self.sky.close)

    def test_pair_counts_against_a_double_loop(self):
        rng = np.random.default_rng(51)
        th, ph = np.arccos(rng.uniform(-1, 1, 70)), rng.uniform(0, 2 * math.pi, 70)
        scales = np.radians([5.0, 30.0, 90.0, 180.0])
        v = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], 1)
        brute = [sum(1 for i in range(70) for j in range(i + 1, 70)
                     if math.acos(max(-1.0, min(1.0, float(v[i] @ v[j])))) <= s) for s in scales]
        self.assertEqual(list(self.tool.pair_counts(th, ph, scales, block=16)), brute)

    def test_isotropic_mean_on_a_uniform_sky(self):
        doc = uniform_map(8)
        emap = self.tool.read_exposure_map(doc)
        th, ph = self.tool.isotropic_directions(emap, 300, np.random.default_rng(52))
        code, out = self.sky.run("correlation", "--exposure-map", self.sky.map_file(doc), "--events",
                                 self.sky.events_file(th, ph), "--scales-deg", "10", "30", "--toys", "300", "--seed", "8")
        self.assertEqual(code, 0, out)
        pairs = 300 * 299 / 2
        for row in out["scales"]:
            expect = pairs * (1 - math.cos(math.radians(row["scale_deg"]))) / 2
            # toy mean of 300 skies: sd of one sky's count is below sqrt(3 expect) for these scales
            self.assertLess(abs(row["pairs_isotropic_mean"] - expect), 5 * math.sqrt(3 * expect / 300), row)
            self.assertTrue(0 < row["p_local"] <= 1)
        self.assertGreaterEqual(out["global"]["p_value"], min(r["p_local"] for r in out["scales"]))

    def test_one_scale_global_equals_local_and_size(self):
        """SF4: with one scale the global p is the local p; under isotropy P(p <= alpha) <= alpha (size), 150 skies of
        40 events on a uniform nside-4 sky, scale 30 deg, 49 toys each (integer pair counts: ties make p conservative)."""
        doc = uniform_map(4)
        emap = self.tool.read_exposure_map(doc)
        mf = self.sky.map_file(doc)
        rng = np.random.default_rng(61)
        ps = []
        for i in range(150):
            th, ph = self.tool.isotropic_directions(emap, 40, rng)
            code, out = self.sky.run("correlation", "--exposure-map", mf, "--events", self.sky.events_file(th, ph),
                                     "--scales-deg", "30", "--toys", "49", "--seed", str(1000 + i))
            self.assertEqual(code, 0, out)
            self.assertEqual(out["global"]["p_value"], out["scales"][0]["p_local"])
            ps.append(out["global"]["p_value"])
        ps = np.asarray(ps)
        for alpha in (0.05, 0.1, 0.2, 0.5):
            frac = float((ps <= alpha).mean())
            self.assertLessEqual(frac, alpha + 3 * math.sqrt(alpha * (1 - alpha) / 150), alpha)
        self.assertGreater(float((ps <= 0.5).mean()), 0.3)  # not degenerate (p not stuck at 1)

    def test_small_scale_warns_and_rejections(self):
        doc = uniform_map(4)
        emap = self.tool.read_exposure_map(doc)
        th, ph = self.tool.isotropic_directions(emap, 50, np.random.default_rng(53))
        ev = self.sky.events_file(th, ph)
        mf = self.sky.map_file(doc)
        code, out = self.sky.run("correlation", "--exposure-map", mf, "--events", ev, "--scales-deg", "2", "--toys",
                                 "10", "--seed", "9")
        self.assertEqual(code, 0)
        self.assertEqual(names(out)["scale-above-pixel"]["action"], "warned")
        for argv in (["--scales-deg", "0"], ["--scales-deg", "200"], ["--scales-deg", "5", "5"],
                     ["--scales-deg", "5", "--toys", "10"]):
            extra = [] if "--toys" in argv else ["--toys", "10", "--seed", "1"]
            code, out = self.sky.run("correlation", "--exposure-map", mf, "--events", ev, *argv, *extra)
            self.assertEqual((code, out["status"]), (2, "rejected"), argv)


@unittest.skipIf(np is None, "NumPy is needed")
class MapAndLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("sky_anisotropy")

    def setUp(self):
        self.sky = Sky(self.tool)
        self.addCleanup(self.sky.close)

    def test_map_planning_model_and_provenance(self):
        out_path = str(self.sky.dir / "g.json")
        code, out = self.sky.run("map", "--ground-latitude-deg", "-35", "--max-zenith-deg", "60", "--nside", "8",
                                 "--out", out_path)
        self.assertEqual(code, 0, out)
        doc = json.loads(Path(out_path).read_text())
        self.assertEqual(self.tool.read_exposure_map(doc).describe()["exposed_pixels"], out["map"]["exposed_pixels"])
        self.assertLess(out["map"]["sky_fraction"], 1.0)
        v, _, _ = self.tool.pixel_vectors(8)
        self.assertEqual(max(e for e, z in zip(doc["exposure"], v[:, 2]) if z > 0.7), 0.0)  # north never seen
        bare = dict(uniform_map(4))
        bare.pop("provenance")
        code, out = self.sky.run("map", "--exposure-map", self.sky.map_file(bare))
        self.assertEqual(code, 0)
        self.assertEqual(names(out)["exposure-provenance"]["action"], "warned")
        code, out = self.sky.run("map", "--ground-latitude-deg", "-35")
        self.assertEqual(code, 2)

    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        doc = self.tool.sommers_ground_exposure(8, -35.0, 60.0)
        emap = self.tool.read_exposure_map(doc)
        th, ph = self.tool.isotropic_directions(emap, 400, np.random.default_rng(54))
        code, out = self.sky.run("multipole", "--exposure-map", self.sky.map_file(doc), "--events",
                                 self.sky.events_file(th, ph), "--lmax", "1", "--toys", "50", "--seed", "10")
        self.assertEqual(code, 0, out)
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (DOM-1 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["synthetic"], backend=None,
                            poi=["dipole"], model=None, prior=None, sampler=None, assume_status=None,
                            artifact_id="dom1-ledger", objective="DOM-1", created="2026-12-16")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["analytic-null"]["action"], "method-switched")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "sky_anisotropy.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
            self.assertTrue(o["applicability"]["conditions"])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


@unittest.skipIf(np is None, "NumPy is needed")
class AmplitudeUpperLimit(unittest.TestCase):
    """--upper-limit-cl (hep-statistics FUP4-DOM1): the dipole amplitude limit is core/stats/intervals.py
    norm_upper_limit on the reported dipole vector and isotropic covariance; without the flag the output has no new key
    (released outputs unchanged); rejections."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("sky_anisotropy")
        from core.stats import intervals
        cls.iv = intervals

    def setUp(self):
        self.sky = Sky(self.tool)
        self.addCleanup(self.sky.close)
        doc = self.tool.sommers_ground_exposure(8, -35.0, 60.0)
        emap = self.tool.read_exposure_map(doc)
        th, ph = self.tool.isotropic_directions(emap, 20000, np.random.default_rng(77))
        self.args = ["multipole", "--exposure-map", self.sky.map_file(doc), "--events", self.sky.events_file(th, ph),
                     "--lmax", "1", "--toys", "20", "--seed", "8"]

    def test_limit_is_the_core_construction_and_additive(self):
        code, out = self.sky.run(*self.args, "--upper-limit-cl", "0.95")
        self.assertEqual(code, 0, out)
        ul = out["amplitude_upper_limit"]
        ref = self.iv.norm_upper_limit(out["dipole"]["vector"], out["dipole"]["covariance_isotropic"], 0.95)
        for key in ("upper_limit", "neyman_limit", "expected_limit", "power_constrained"):
            self.assertEqual(ul[key], ref[key], key)
        self.assertEqual(ul["median_isotropic_amplitude"], ref["median_null_norm"])
        self.assertGreaterEqual(ul["upper_limit"], ul["expected_limit"])
        self.assertGreater(ul["upper_limit"], out["dipole"]["amplitude"])
        self.assertIsNotNone(ul["direction_search"])  # a partial sky: anisotropic covariance, supremum over directions
        code, plain = self.sky.run(*self.args)
        self.assertEqual(code, 0)
        self.assertNotIn("amplitude_upper_limit", plain)
        self.assertEqual(plain["upper_limit"]["computed"], False)
        stripped = {k: v for k, v in out.items() if k not in ("amplitude_upper_limit", "upper_limit")}
        self.assertEqual(json.dumps(stripped, sort_keys=True),
                         json.dumps({k: v for k, v in plain.items() if k != "upper_limit"}, sort_keys=True))

    def test_rejections(self):
        for extra in (["--upper-limit-cl", "0.4"], ["--upper-limit-cl", "1.0"], ["--upper-limit-cl", "nan"],
                      ["--upper-limit-cl", "0.95", "--method", "inverse-exposure"]):
            code, out = self.sky.run(*self.args, *extra)
            self.assertEqual(code, 2, (extra, out))
            self.assertEqual(out["status"], "rejected")


if __name__ == "__main__":
    unittest.main()

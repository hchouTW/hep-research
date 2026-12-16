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
  analytic chi2(3) law; the agreement on non-uniform maps and the injection-recovery bias are studies
  (docs/dev/hep-statistics-plan/studies/DOM-1/, development record; source repository only), not claimed here;
- negative benchmarks: a partial-sky isotropy p-value without toys is incomplete (exit 3) and never analytic; the
  inverse-exposure estimator on a partial sky fails (exit 1, multipole-coupling); a singular coupling matrix fails;
  a dipole-only fit of a sky with a quadrupole warns (lmax-sensitivity); malformed maps and events, an event without
  exposure, lmax missing or above the cap, toys without a seed are rejected (exit 2); NumPy missing is incomplete;
- label and ledger: the ledger reaches result_artifact.py and the publication gate summary; the contract equals the
  generated table and passes tool_contract.check.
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
                                 "--toys", "20", "--seed", "7")
        self.assertEqual(code, 0, out)
        item = names(out)["lmax-sensitivity"]
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertTrue(any(w.startswith("lmax-sensitivity") for w in out["warnings"]))
        self.assertEqual(out["dipole"]["conditional_on_lmax"], 1)
        self.assertEqual([r["lmax"] for r in out["lmax_sensitivity"]], [2])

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


if __name__ == "__main__":
    unittest.main()

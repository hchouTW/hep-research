"""skills/hep-statistics/scripts/point_source.py (hep-statistics DOM-7): the unbinned point-source likelihood, right-
ascension scrambling, stacking, TS maps and scans with scrambled trials and the Euler-characteristic expansion, Bayesian
blocks, their applicability conditions and the propagation of the ledger.

Four-part set (spec Part B section 7.1):
- oracle: the von Mises-Fisher PSF integrates to 1 on the sphere and tends to the 2D Gaussian at small angles; the
  background-only moment int S^2 / B on a uniform full sky equals kappa coth(kappa) (so b_eff = N / (kappa coth kappa -
  1)); the MLE and TS of a sample with k events at ratio x = a and the rest at S = 0 equal the closed form n_s = k -
  (N - k) / a; the INF-1 fit (fit_ns) and the vectorized TS map agree at the same position; Bayesian blocks against an
  exhaustive search over every partition of 8 cells, and Scargle's eq. 21; the gamma interpolation of the energy PDF;
  a scramble keeps declinations, energies and PSF widths; the declination profile of a map uniform in right ascension
  is normalized and keeps every scrambled event at a positive density;
- coverage (fast checks only, never the acceptance): 300 background-only skies at a fixed position give TS > 0 in
  about half and P(TS >= 2.706) near the mixture's 0.05; an injected source is recovered within its error; the
  acceptance (the TS reference at a fixed position; scrambling against toys with a free position) is the pair of
  preregistered studies (docs/dev/hep-statistics-plan/studies/DOM-7/, development record; source repository only);
- negative benchmarks: a free spectral index or too few background events without scrambles is incomplete (exit 3,
  no p-value); the data-driven background without the declared right-ascension symmetry is refused, and scrambles on
  a map that is not uniform in right ascension are refused (exit 1); malformed inputs are rejected (exit 2); NumPy
  missing is incomplete and --help needs no NumPy; a missing declaration is incomplete; an arithmetic error is JSON;
- label and ledger: the ledger reaches result_artifact.py and the publication gate summary; the contract equals the
  generated table and passes tool_contract.check; the same seed gives the same scrambles;
- review findings (step 8): the TS map at a position followed by positions with no near event equals the fit (B1);
  a ground map with 0.1% noise in right ascension keeps every scramble (B2); failed scrambles, scans and block toys
  are counted as exceeding, warned above 1% and incomplete above 5%; the p-value, trial-factor, N_eff, energy-ratio
  and relative-exposure formulas; the fit-converged and euler-toy-check paths; the boundary-minimum item with TS = 0
  and p = 1/2; the grid, --out, PSF-width, right-ascension-span and --start/--stop guards; the PSF mass on the exposed
  sky and its warning.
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
from itertools import combinations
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
ENTRY = "skills/hep-statistics/scripts/point_source.py"
OPERATIONS = ("fit", "stack", "scan", "bayesian-blocks")
DECLARE = {"declarations": [{"name": "ra-uniform-acceptance", "justification": "SYNTHETIC isotropic sky"}]}


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"dom7_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ledger(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


def uniform_map(nside=8, frame="equatorial"):
    return {"format": "sky-exposure-map/1", "nside": nside, "ordering": "ring", "frame": frame,
            "exposure": [1.0] * (12 * nside * nside), "provenance": "SYNTHETIC uniform full sky"}


ENERGY = {"format": "point-source-energy-pdf/1", "log10_energy_edges": [2.0, 3.0, 4.0, 5.0], "gammas": [2.0, 3.0],
          "signal": [[0.2, 0.3, 0.5], [0.6, 0.3, 0.1]], "provenance": "SYNTHETIC"}


class Run:
    """Temporary files and in-process CLI runs."""

    def __init__(self, tool):
        self.tool = tool
        self.scratch = tempfile.TemporaryDirectory()
        self.dir = Path(self.scratch.name)

    def file(self, name, doc):
        p = self.dir / name
        p.write_text(doc if isinstance(doc, str) else json.dumps(doc))
        return str(p)

    def events(self, ra, dec, loge=None, sigma=None, name="ev.csv"):
        head = "ra_deg,dec_deg" + (",loge" if loge is not None else "") + (",sigma" if sigma is not None else "")
        rows = [head]
        for i in range(len(ra)):
            r = f"{float(ra[i])!r},{float(dec[i])!r}"
            if loge is not None:
                r += f",{float(loge[i])!r}"
            if sigma is not None:
                r += f",{float(sigma[i])!r}"
            rows.append(r)
        return self.file(name, "\n".join(rows) + "\n")

    def run(self, *argv, appl=None):
        argv = list(argv)
        if appl is not None:
            argv += ["--applicability", self.file("appl.json", appl)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = self.tool.main(argv)
            except SystemExit as exc:  # argparse errors
                code = exc.code
        return code, json.loads(buf.getvalue())

    def close(self):
        self.scratch.cleanup()


def iso_sky(n, seed, dec_max=90.0):
    rng = np.random.default_rng(seed)
    z = rng.uniform(-1.0, math.sin(math.radians(dec_max)), n)
    return rng.uniform(0.0, 360.0, n), np.degrees(np.arcsin(z))


@unittest.skipIf(np is None, "NumPy is needed")
class Oracles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("point_source")
        cls.sky = cls.tool._sky()

    def test_psf_normalized_and_gaussian_limit(self):
        for kappa in (3.0, 100.0, 5000.0):
            # int f dOmega = 2 pi int_{-1}^{1} f(c) dc, with c = 1 - t / kappa (the density lives at t of order 1)
            t = np.linspace(0.0, min(2.0 * kappa, 80.0), 400001)
            f = np.exp(self.tool.signal_log_density(1.0 - t / kappa, kappa))
            self.assertAlmostEqual(2 * math.pi * np.trapezoid(f, t) / kappa, 1.0, places=6)
        kappa = 1.0 / math.radians(0.5) ** 2
        psi = math.radians(0.3)
        gauss = kappa / (2 * math.pi) * math.exp(-kappa * psi ** 2 / 2)
        self.assertAlmostEqual(float(np.exp(self.tool.signal_log_density(math.cos(psi), kappa))) / gauss, 1.0,
                               places=4)

    def test_spatial_moment_uniform_sky(self):
        emap = self.sky.read_exposure_map(uniform_map(8))
        ra, dec = iso_sky(500, 1)
        ev = self.tool.Events(ra, dec, 4.0)
        bkg = self.tool.Background(ev, emap)
        kappa = float(ev.kappa[0])
        src = self.tool.unit_vector([30.0], [10.0]).reshape(-1, 3)
        self.assertAlmostEqual(self.tool._spatial_moment(bkg, src[0], kappa) / (kappa / math.tanh(kappa)), 1.0,
                               places=6)
        self.assertAlmostEqual(self.tool.b_eff(ev, bkg, src, np.array([1.0]), None),
                               500 / (kappa / math.tanh(kappa) - 1.0), places=4)

    def test_closed_form_mle(self):
        n_total, k, a = 1000, 30, 80.0
        x = np.concatenate([np.full(k, a), np.full(n_total - k, -1.0)])
        ns = k - (n_total - k) / a
        ts = 2 * (k * math.log1p(ns * a / n_total) + (n_total - k) * math.log1p(-ns / n_total))
        r = self.tool.fit_ns(x)
        self.assertAlmostEqual(r["n_s"], ns, places=4)
        self.assertAlmostEqual(r["ts"], ts, places=6)
        n2, t2 = self.tool._solve_segments(np.full(k, a), np.array([0]), np.array([float(n_total - k)]),
                                           float(n_total))
        self.assertAlmostEqual(float(n2[0]), ns, places=8)
        self.assertAlmostEqual(float(t2[0]), ts, places=8)
        # no excess: n_s = 0 on its bound, TS = 0
        r0 = self.tool.fit_ns(np.concatenate([np.full(5, 0.5), np.full(995, -0.1)]))
        self.assertEqual((r0["n_s"], r0["ts"]), (0.0, 0.0))

    def test_fit_and_map_agree(self):
        rng = np.random.default_rng(2)
        ra, dec = iso_sky(3000, 3)
        ra = np.concatenate([ra, 50 + rng.normal(0, 2, 25)])
        dec = np.concatenate([dec, 10 + rng.normal(0, 2, 25)])
        ev = self.tool.Events(ra, dec, 2.0)
        bkg = self.tool.Background(ev, None, 20)
        pos = self.tool.unit_vector(np.array([50.0, 52.0, 200.0]), np.array([10.0, 11.0, -40.0]))
        m = self.tool.ts_map(ev, bkg, pos, [None], [None])
        for j in range(3):
            r = self.tool.fit_ns(self.tool.ratios(ev, bkg, pos[j:j + 1], np.array([1.0]), None))
            self.assertAlmostEqual(float(m["ts"][j]), r["ts"], delta=1e-6 * max(1.0, r["ts"]))
            self.assertAlmostEqual(float(m["n_s"][j]), r["n_s"], delta=1e-4 * max(1.0, r["n_s"]))
        self.assertGreater(float(m["ts"][0]), 25.0)

    def test_bayesian_blocks_exhaustive(self):
        rng = np.random.default_rng(4)
        edges = np.cumsum(np.concatenate([[0.0], rng.uniform(0.5, 2.0, 8)]))
        counts = np.array([1, 0, 2, 9, 11, 8, 1, 2], float)
        ncp = 1.3

        def fitness(a, b):
            nk, t = counts[a:b].sum(), edges[b] - edges[a]
            return nk * (math.log(nk) - math.log(t)) if nk > 0 else 0.0
        best, arg = -math.inf, None
        for r in range(0, 8):
            for cut in combinations(range(1, 8), r):
                bounds = [0, *cut, 8]
                v = sum(fitness(a, b) - ncp for a, b in zip(bounds[:-1], bounds[1:]))
                if v > best + 1e-12:
                    best, arg = v, [0, *cut]
        self.assertEqual(self.tool.bayesian_blocks(edges, counts, ncp), arg)
        self.assertAlmostEqual(self.tool.change_point_prior(0.05, 100), 4 - math.log(73.53 * 0.05 * 100 ** -0.478))

    def test_gamma_rows_and_scramble(self):
        en = self.tool.read_energy_pdf(ENERGY)
        g, rows = self.tool.gamma_rows(en, 2.5)
        self.assertEqual(g, [2.5])
        np.testing.assert_allclose(rows[0], [0.4, 0.3, 0.3])
        g, rows = self.tool.gamma_rows(en, "free")
        self.assertEqual(g, [2.0, 3.0])
        ra, dec = iso_sky(200, 5)
        ev = self.tool.Events(ra, dec, 1.0, np.linspace(2, 5, 200))
        s = self.tool.scramble(ev, np.random.default_rng(6))
        np.testing.assert_array_equal(s.theta, ev.theta)
        np.testing.assert_array_equal(s.log10_energy, ev.log10_energy)
        np.testing.assert_array_equal(s.kappa, ev.kappa)
        self.assertFalse(np.allclose(s.phi, ev.phi))
        self.assertTrue(((s.phi >= 0) & (s.phi < 2 * math.pi)).all())

    def test_declination_profile(self):
        emap = self.sky.read_exposure_map(self.sky.sommers_ground_exposure(16, -35.0, 60.0))
        z, dens = self.tool.declination_profile(emap)
        zz = np.linspace(-1.0, 1.0, 200001)
        self.assertAlmostEqual(2 * math.pi * np.trapezoid(np.interp(zz, z, dens), zz), 1.0, places=6)
        self.assertTrue((np.diff(z) > 0).all())
        v, _, _ = self.sky.pixel_vectors(8)
        self.assertIsNone(self.tool.declination_profile(
            self.sky.read_exposure_map(dict(uniform_map(8), exposure=[float(1 + 0.3 * x) for x in v[:, 0]]))))
        # every event scrambled from an exposed pixel keeps a positive density (pixel edges are not iso-latitude)
        th, ph = self.sky.isotropic_directions(emap, 4000, np.random.default_rng(25))
        ev = self.tool.Events(np.degrees(ph), 90 - np.degrees(th), 2.0)
        bkg = self.tool.Background(ev, emap)
        for i in range(5):
            self.assertTrue(np.isfinite(bkg.log_density(self.tool.scramble(ev, np.random.default_rng(26 + i)))).all())

    def test_ra_symmetry(self):
        self.assertEqual(self.tool.ra_symmetry(self.sky.read_exposure_map(self.sky.sommers_ground_exposure(8, -35, 60))),
                         0.0)
        v, _, _ = self.sky.pixel_vectors(8)
        doc = dict(uniform_map(8), exposure=[float(1 + 0.3 * x) for x in v[:, 0]])
        self.assertGreater(self.tool.ra_symmetry(self.sky.read_exposure_map(doc)), 0.3)


@unittest.skipIf(np is None, "NumPy is needed")
class FitCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("point_source")

    def setUp(self):
        self.r = Run(self.tool)
        self.addCleanup(self.r.close)

    def test_null_ts_mixture_fast_check(self):
        # 300 background-only skies, uniform full sky, N = 2000, PSF 10 deg (b_eff about 64): not the acceptance
        ts = []
        src = self.tool.unit_vector([0.0], [0.0]).reshape(-1, 3)
        for i in range(300):
            ra, dec = iso_sky(2000, 1000 + i)
            ev = self.tool.Events(ra, dec, 10.0)
            ts.append(self.tool.best_over_gamma(ev, self.tool.Background(ev, None, 20), src, np.array([1.0]),
                                                [None], [None])["ts"])
        ts = np.array(ts)
        self.assertLess(abs(np.mean(ts > 1e-9) - 0.5), 0.1)
        self.assertLess(abs(np.mean(ts >= 2.706) - 0.05), 0.04)

    def test_injected_source_recovered(self):
        rng = np.random.default_rng(7)
        ra, dec = iso_sky(5000, 8)
        ra = np.concatenate([ra, 120 + rng.normal(0, 2, 60) / math.cos(math.radians(-20))])
        dec = np.concatenate([dec, -20 + rng.normal(0, 2, 60)])
        code, out = self.r.run("fit", "--events", self.r.events(ra, dec), "--psf-sigma-deg", "2", "--source-ra-deg",
                               "120", "--source-dec-deg", "-20", "--scrambles", "20", "--seed", "1", appl=DECLARE)
        self.assertEqual(code, 0, out)
        self.assertLess(abs(out["fit"]["n_s"] - 60), 3 * math.sqrt(60 + out["fit"]["b_eff"]))
        self.assertEqual(out["p_method"], "scrambles")
        self.assertAlmostEqual(out["p_value"], 1 / 21)

    def test_asymptotic_p_with_energy_and_exposure_map(self):
        rng = np.random.default_rng(9)
        ra, dec = iso_sky(20000, 10)
        loge = rng.uniform(2.0, 5.0, ra.size)
        code, out = self.r.run("fit", "--events", self.r.events(ra, dec, loge), "--psf-sigma-deg", "8",
                               "--source-ra-deg", "40", "--source-dec-deg", "0", "--exposure-map",
                               self.r.file("map.json", uniform_map(8)), "--energy-pdf", self.r.file("e.json", ENERGY),
                               "--energy-column", "loge", "--gamma", "2.5")
        self.assertEqual(code, 0, out)
        self.assertGreater(out["fit"]["b_eff"], 100)
        self.assertTrue(out["p_local"]["used"])
        self.assertEqual(out["p_method"], "asymptotic 1/2 chi2_0 + 1/2 chi2_1")
        self.assertEqual(ledger(out)["asymptotic-counts"]["result"], "pass")
        self.assertNotIn("ra-uniform-acceptance", ledger(out))  # the map is given and no scrambles run

    def test_free_gamma_and_low_counts_need_scrambles(self):
        rng = np.random.default_rng(11)
        ra, dec = iso_sky(3000, 12)
        loge = rng.uniform(2.0, 5.0, ra.size)
        ev = self.r.events(ra, dec, loge)
        args = ["fit", "--events", ev, "--psf-sigma-deg", "8", "--source-ra-deg", "40", "--source-dec-deg", "0",
                "--energy-pdf", self.r.file("e.json", ENERGY), "--energy-column", "loge", "--gamma", "free"]
        code, out = self.r.run(*args, appl=DECLARE)
        self.assertEqual((code, out["status"], out["p_value"]), (3, "incomplete", None))
        self.assertEqual(ledger(out)["gamma-identified"]["result"], "fail")
        self.assertIn("calibration-not-done", out["incomplete_reasons"])
        code, out = self.r.run(*args, "--scrambles", "10", "--seed", "2", appl=DECLARE)
        self.assertEqual(code, 0, out)
        self.assertEqual(ledger(out)["gamma-identified"]["action"], "method-switched")
        self.assertIsNone(out["p_local"]["value"])
        code, out = self.r.run("fit", "--events", ev, "--psf-sigma-deg", "2", "--source-ra-deg", "40",
                               "--source-dec-deg", "0", appl=DECLARE)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertEqual(ledger(out)["asymptotic-counts"]["result"], "fail")

    def test_symmetry_refusals(self):
        ra, dec = iso_sky(500, 13)
        ev = self.r.events(ra, dec)
        code, out = self.r.run("fit", "--events", ev, "--psf-sigma-deg", "5", "--source-ra-deg", "0",
                               "--source-dec-deg", "0")
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertEqual(ledger(out)["ra-uniform-acceptance"]["result"], "fail")
        sky = self.tool._sky()
        v, _, _ = sky.pixel_vectors(8)
        doc = dict(uniform_map(8), exposure=[float(1 + 0.3 * x) for x in v[:, 0]])
        code, out = self.r.run("fit", "--events", ev, "--psf-sigma-deg", "5", "--source-ra-deg", "0",
                               "--source-dec-deg", "0", "--exposure-map", self.r.file("m.json", doc),
                               "--scrambles", "5", "--seed", "1")
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertEqual(ledger(out)["scramble-symmetry"]["result"], "fail")

    def test_same_seed_same_scrambles(self):
        ra, dec = iso_sky(800, 14)
        args = ["fit", "--events", self.r.events(ra, dec), "--psf-sigma-deg", "3", "--source-ra-deg", "10",
                "--source-dec-deg", "5", "--scrambles", "15", "--seed", "3"]
        a = self.r.run(*args, appl=DECLARE)[1]
        b = self.r.run(*args, appl=DECLARE)[1]
        self.assertEqual(a["scrambles"], b["scrambles"])

    def test_stack(self):
        rng = np.random.default_rng(15)
        ra, dec = iso_sky(4000, 16)
        ra = np.concatenate([ra, 30 + rng.normal(0, 2, 20), 200 + rng.normal(0, 2, 20)])
        dec = np.concatenate([dec, rng.normal(0, 2, 20), rng.normal(0, 2, 20)])
        cat = self.r.file("cat.csv", "ra_deg,dec_deg,weight\n30,0,1\n200,0,1\n300,-60,0\n")
        code, out = self.r.run("stack", "--events", self.r.events(ra, dec), "--psf-sigma-deg", "2", "--catalogue", cat,
                               "--weighting", "column", "--scrambles", "10", "--seed", "4", appl=DECLARE)
        self.assertEqual(code, 0, out)
        self.assertGreater(out["fit"]["n_s"], 20)
        self.assertEqual(ledger(out)["catalogue-fixed"]["action"], "warned")
        self.assertEqual(ledger(out)["acceptance-weighting"]["action"], "warned")
        appl = {"declarations": DECLARE["declarations"] + [{"name": "catalogue-fixed-before-unblinding",
                                                            "justification": "SYNTHETIC catalogue fixed in the test"}]}
        code, out = self.r.run("stack", "--events", self.r.events(ra, dec), "--psf-sigma-deg", "2", "--catalogue", cat,
                               "--weighting", "equal", "--scrambles", "10", "--seed", "4", appl=appl)
        self.assertEqual(ledger(out)["catalogue-fixed"]["action"], "declared")

    def test_rejections(self):
        ra, dec = iso_sky(300, 17)
        ev = self.r.events(ra, dec)
        base = ["fit", "--events", ev, "--source-ra-deg", "0", "--source-dec-deg", "0"]
        cases = [[], ["--psf-sigma-deg", "31"], ["--psf-sigma-deg", "0"], ["--psf-sigma-deg", "1", "--sigma-column", "s"],
                 ["--psf-sigma-deg", "1", "--scrambles", "5"], ["--psf-sigma-deg", "1", "--scrambles", "0", "--seed", "1"],
                 ["--psf-sigma-deg", "1", "--gamma", "2"],
                 ["--psf-sigma-deg", "1", "--energy-pdf", self.r.file("e.json", ENERGY), "--gamma", "2"],
                 ["--psf-sigma-deg", "1", "--exposure-map", self.r.file("g.json", uniform_map(4, "galactic"))],
                 ["--psf-sigma-deg", "1", "--sindec-bins", "0"]]
        for extra in cases:
            code, out = self.r.run(*base, *extra, appl=DECLARE)
            self.assertEqual((code, out["status"]), (2, "rejected"), (extra, out))
        loge = np.full(300, 3.5)
        loge[0] = 9.0
        ev2 = self.r.events(ra, dec, loge, name="ev2.csv")
        for extra in (["--gamma", "2.5"], ["--gamma", "3.5"]):
            code, out = self.r.run("fit", "--events", ev2, "--source-ra-deg", "0", "--source-dec-deg", "0",
                                   "--psf-sigma-deg", "1", "--energy-pdf", self.r.file("e.json", ENERGY),
                                   "--energy-column", "loge", *extra, appl=DECLARE)
            self.assertEqual((code, out["status"]), (2, "rejected"), out)
        for bad in (dict(ENERGY, format="x"), dict(ENERGY, gammas=[3.0, 2.0]), dict(ENERGY, signal=[[1, 1, 1]]),
                    dict(ENERGY, signal=[[0, 0, 0], [1, 1, 1]]), dict(ENERGY, extra=1)):
            with self.assertRaises(self.tool.PointSourceError):
                self.tool.read_energy_pdf(bad)
        cap = dict(uniform_map(4), exposure=[1.0 if i < 96 else 0.0 for i in range(192)])
        code, out = self.r.run(*base, "--psf-sigma-deg", "1", "--exposure-map", self.r.file("c.json", cap))
        self.assertEqual((code, out["status"]), (2, "rejected"))
        code, out = self.r.run("fit", "--events", ev, "--psf-sigma-deg", "1", appl=DECLARE)  # no source
        self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_missing_declaration_and_arithmetic_error(self):
        ra, dec = iso_sky(300, 18)
        ev = self.r.events(ra, dec)
        real = ap.load

        def missing(entry, op):
            raise ap.DeclarationMissing(f"no declaration for {entry} {op}")
        ap.load = missing
        try:
            code, out = self.r.run("fit", "--events", ev, "--psf-sigma-deg", "3", "--source-ra-deg", "0",
                                   "--source-dec-deg", "0")
        finally:
            ap.load = real
        self.assertEqual((code, out["incomplete_reasons"]), (3, ["applicability-declaration-missing"]))
        real_fit = self.tool.fit_ns

        def overflow(x):
            raise OverflowError("math range error")
        self.tool.fit_ns = overflow
        try:
            code, out = self.r.run("fit", "--events", ev, "--psf-sigma-deg", "3", "--source-ra-deg", "0",
                                   "--source-dec-deg", "0", appl=DECLARE)
        finally:
            self.tool.fit_ns = real_fit
        self.assertEqual((code, out["failure"]), (1, "arithmetic-error"))

    def test_missing_numpy_is_incomplete_and_help_needs_no_numpy(self):
        prog = ("import sys; sys.modules['numpy'] = None; sys.argv = ['point_source.py'] + sys.argv[1:]; "
                f"import runpy; runpy.run_path({str(SCRIPTS / 'point_source.py')!r}, run_name='__main__')")
        r = subprocess.run([sys.executable, "-c", prog, "fit", "--events", "e.csv", "--psf-sigma-deg", "1",
                            "--source-ra-deg", "0", "--source-dec-deg", "0"], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "incomplete")
        r = subprocess.run([sys.executable, "-c", prog, "--help"], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("bayesian-blocks", r.stdout)


@unittest.skipIf(np is None, "NumPy is needed")
class ScanCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("point_source")

    def setUp(self):
        self.r = Run(self.tool)
        self.addCleanup(self.r.close)

    def test_radec_scan_with_euler(self):
        rng = np.random.default_rng(19)
        ra, dec = iso_sky(3000, 20)
        ra = np.concatenate([ra, 90 + rng.normal(0, 2, 30)])
        dec = np.concatenate([dec, 10 + rng.normal(0, 2, 30)])
        out_map = str(self.r.dir / "ts.json")
        code, out = self.r.run("scan", "--events", self.r.events(ra, dec), "--psf-sigma-deg", "2", "--grid", "radec",
                               "--ra-range", "80", "100", "--dec-range", "0", "20", "--step-deg", "1",
                               "--scrambles", "30", "--seed", "5", "--euler", "--out", out_map, appl=DECLARE)
        self.assertEqual(code, 0, out)
        self.assertLess(abs(out["hottest"]["ra_deg"] - 90) + abs(out["hottest"]["dec_deg"] - 10), 3.0)
        self.assertAlmostEqual(out["p_global"], 1 / 31)
        self.assertEqual(ledger(out)["scrambled-trials"]["action"], "method-switched")
        self.assertEqual(ledger(out)["grid-resolution"]["result"], "pass")
        self.assertIn("n1", out["euler"])
        self.assertFalse(out["euler"]["used"])
        self.assertEqual(ledger(out)["euler-toy-check"]["result"], "not-checked")  # 30 scrambles cannot resolve 0.1
        saved = json.loads(Path(out_map).read_text())
        self.assertEqual((saved["format"], len(saved["ts"])), ("point-source-ts-map/1", 441))

    def test_healpix_scan_needs_scrambles_and_coarse_grid_warns(self):
        sky = self.tool._sky()
        doc = sky.sommers_ground_exposure(8, -35.0, 60.0)
        emap = sky.read_exposure_map(doc)
        th, ph = sky.isotropic_directions(emap, 2000, np.random.default_rng(21))
        code, out = self.r.run("scan", "--events", self.r.events(np.degrees(ph), 90 - np.degrees(th)),
                               "--psf-sigma-deg", "1", "--grid", "healpix", "--nside", "4",
                               "--exposure-map", self.r.file("m.json", doc))
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertIsNone(out["p_global"])
        self.assertEqual(ledger(out)["grid-resolution"]["action"], "warned")
        self.assertEqual(ledger(out)["scrambled-trials"]["result"], "fail")
        self.assertLess(out["grid"]["n_positions"], 192)  # exposed pixels only

    def test_scan_rejections(self):
        ra, dec = iso_sky(200, 22)
        ev = self.r.events(ra, dec)
        for extra in (["--grid", "healpix"], ["--grid", "radec", "--ra-range", "0", "10"],
                      ["--grid", "healpix", "--nside", "4", "--euler"],
                      ["--grid", "radec", "--ra-range", "10", "0", "--dec-range", "0", "10", "--step-deg", "1"],
                      ["--grid", "radec", "--ra-range", "0", "359", "--dec-range", "-90", "90", "--step-deg", "1"]):
            code, out = self.r.run("scan", "--events", ev, "--psf-sigma-deg", "1", *extra, appl=DECLARE)
            self.assertEqual((code, out["status"]), (2, "rejected"), (extra, out))


@unittest.skipIf(np is None, "NumPy is needed")
class BlocksCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("point_source")

    def setUp(self):
        self.r = Run(self.tool)
        self.addCleanup(self.r.close)

    def test_flare_found_and_toys(self):
        rng = np.random.default_rng(23)
        t = np.sort(np.concatenate([rng.uniform(0, 100, 200), rng.uniform(40, 45, 60)]))
        f = self.r.file("t.csv", "time\n" + "\n".join(repr(float(x)) for x in t) + "\n")
        code, out = self.r.run("bayesian-blocks", "--events", f, "--p0", "0.05", "--toys", "50", "--seed", "6")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(out["blocks"]), 3)
        self.assertLess(abs(out["blocks"][1]["start"] - 40) + abs(out["blocks"][1]["stop"] - 45), 1.0)
        self.assertAlmostEqual(out["toys"]["p_variability"], 1 / 51)
        self.assertEqual(ledger(out)["prior-simulated"]["result"], "pass")
        code, out = self.r.run("bayesian-blocks", "--events", f, "--p0", "0.05")
        self.assertEqual(ledger(out)["prior-simulated"]["action"], "warned")

    def test_binned_mode_and_rejections(self):
        rows = ["start,stop,counts"] + [f"{i},{i + 1},{c}" for i, c in enumerate([3, 2, 4, 3, 20, 22, 3, 2, 3, 4])]
        b = self.r.file("b.csv", "\n".join(rows) + "\n")
        code, out = self.r.run("bayesian-blocks", "--bins", b, "--p0", "0.05", "--toys", "30", "--seed", "7")
        self.assertEqual(code, 0, out)
        self.assertEqual([x["start"] for x in out["blocks"]], [0.0, 4.0, 6.0])
        bad = self.r.file("bad.csv", "start,stop,counts\n0,1,2\n2,3,1\n")
        for argv in (["--bins", b, "--p0", "1.5"], ["--bins", b, "--p0", "0.05", "--events", b],
                     ["--bins", bad, "--p0", "0.05"], ["--bins", b, "--p0", "0.05", "--toys", "5"], ["--bins", b]):
            code, out = self.r.run("bayesian-blocks", *argv)
            self.assertEqual((code, out["status"]), (2, "rejected"), (argv, out))


@unittest.skipIf(np is None, "NumPy is needed")
class LedgerAndContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("point_source")

    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        r = Run(self.tool)
        self.addCleanup(r.close)
        ra, dec = iso_sky(800, 24)
        code, out = r.run("fit", "--events", r.events(ra, dec), "--psf-sigma-deg", "3", "--source-ra-deg", "10",
                          "--source-dec-deg", "5", "--scrambles", "10", "--seed", "8", appl=DECLARE)
        self.assertEqual(code, 0, out)
        ra_mod = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (DOM-7 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["synthetic"], backend=None,
                            poi=["n_s"], model=None, prior=None, sampler=None, assume_status=None,
                            artifact_id="dom7-ledger", objective="DOM-7", created="2026-12-18")
        art = ra_mod.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["asymptotic-counts"]["action"], "method-switched")
        self.assertEqual(summary["ra-uniform-acceptance"]["action"], "declared")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "point_source.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
            self.assertTrue(o["applicability"]["conditions"])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


def half_chi2_sf(ts):
    """The 1/2 chi2_0 + 1/2 chi2_1 tail at ts >= 0: 1/2 erfc(sqrt(ts / 2)) (1/2 at ts = 0, the chi2_0 half)."""
    return 0.5 * math.erfc(math.sqrt(max(ts, 0.0) / 2.0))


class FakeEuler:
    """A stand-in for core/stats/euler_characteristic.py whose toy check returns a fixed outcome."""
    EulerError = ValueError

    def __init__(self, outcome):
        self.outcome = outcome

    def local_null(self, spec):
        return spec

    def euler_samples(self, fields, levels):
        return fields

    def fit_coefficients(self, samples, levels, null):
        return {"n1": 1.0, "n2": 2.0}

    def global_p(self, u, coef, null):
        return 0.01, 0.001

    def toy_check(self, maxima, coef, null, observed=None):
        return {"outcome": self.outcome, "level": 2.0, "toy_p": 0.01, "euler_p": 0.011, "relative_difference": 0.1,
                "tolerance": 0.2}


@unittest.skipIf(np is None, "NumPy is needed")
class ReviewFindings(unittest.TestCase):
    """The step-8 review findings (B1, B2, S1-S4, N6-N9): formula assertions and the failure paths."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("point_source")
        cls.sky = cls.tool._sky()

    def setUp(self):
        self.r = Run(self.tool)
        self.addCleanup(self.r.close)

    def patched(self, name, value):
        real = getattr(self.tool, name)
        setattr(self.tool, name, value)
        self.addCleanup(setattr, self.tool, name, real)

    # B1: the vectorized map at a position followed by positions with no near event
    def test_map_with_trailing_void_positions_equals_the_fit(self):
        rng = np.random.default_rng(31)
        ra, dec = iso_sky(400, 32)
        dec = np.abs(dec)                          # a northern sky: no event near declination -60
        ra = np.concatenate([ra, 10 + rng.normal(0, 0.3, 15)])
        dec = np.concatenate([dec, 30 + rng.normal(0, 0.3, 15)])
        ev = self.tool.Events(ra, dec, 0.5)
        bkg = self.tool.Background(ev, None, 20)
        pos = self.tool.unit_vector(np.array([10.0, 200.0, 10.5, 100.0, 250.0]),
                                    np.array([30.0, -60.0, 30.2, -70.0, -65.0]))
        v = ev.vectors()
        near = (pos @ v.T >= (1.0 - self.tool.KAPPA_CUT / ev.kappa)[None, :]).sum(axis=1)
        self.assertEqual(near[[1, 3, 4]].tolist(), [0, 0, 0])   # a void inside and two at the end of the block
        self.assertTrue((near[[0, 2]] > 0).all())
        m = self.tool.ts_map(ev, bkg, pos, [None], [None])
        for j in range(pos.shape[0]):
            r = self.tool.fit_ns(self.tool.ratios(ev, bkg, pos[j:j + 1], np.array([1.0]), None))
            self.assertAlmostEqual(float(m["ts"][j]), r["ts"], delta=1e-6 * max(1.0, r["ts"]), msg=j)
            self.assertAlmostEqual(float(m["n_s"][j]), r["n_s"], delta=1e-4 * max(1.0, r["n_s"]), msg=j)
        self.assertGreater(float(m["ts"][0]), 25.0)
        # the segment solver alone: k events at ratio a, then an empty segment (the closed form of test_closed_form_mle)
        n_total, k, a = 1000, 30, 80.0
        ns = k - (n_total - k) / a
        ts = 2 * (k * math.log1p(ns * a / n_total) + (n_total - k) * math.log1p(-ns / n_total))
        n2, t2 = self.tool._solve_segments(np.full(k, a), np.array([0, k]),
                                           np.array([float(n_total - k), float(n_total)]), float(n_total))
        np.testing.assert_allclose(n2, [ns, 0.0], atol=1e-8)
        np.testing.assert_allclose(t2, [ts, 0.0], atol=1e-8)

    # FUP4-REUSE (gate-4 G4-5): the vectorized segment solver of the TS map is kept for speed; it is checked against
    # the core-engine fit (fit_ns: intervals.Problem and likelihood_ratio_test) at every position of a sky grid
    def assert_map_equals_fit(self, ev, bkg, gammas, rows, nside=4):
        th, ph = self.sky.pix2ang_ring(nside, np.arange(12 * nside * nside))
        pos = self.tool.unit_vector(np.degrees(ph), 90.0 - np.degrees(th))
        m = self.tool.ts_map(ev, bkg, pos, gammas, rows)
        positive = 0
        for j in range(pos.shape[0]):
            r = self.tool.best_over_gamma(ev, bkg, pos[j:j + 1], np.array([1.0]), gammas, rows)
            self.assertAlmostEqual(float(m["ts"][j]), r["ts"], delta=1e-6 * max(1.0, r["ts"]), msg=j)
            self.assertAlmostEqual(float(m["n_s"][j]), r["n_s"], delta=1e-4 * max(1.0, r["n_s"]), msg=j)
            positive += r["ts"] > 1e-9
        return m, positive

    def test_map_equals_the_engine_fit_on_a_sky_grid(self):
        """192 HEALPix positions (nside 4) on a sky with an injected source and per-event PSF widths, data-driven
        background: TS within 1e-6 and n_s within 1e-4 (relative above 1) of fit_ns at every position, which covers
        positions with no excess (TS = 0 on the bound), small and large TS."""
        rng = np.random.default_rng(51)
        ra, dec = iso_sky(2000, 52)
        ra = np.concatenate([ra, 120 + rng.normal(0, 3, 40)])
        dec = np.concatenate([dec, -20 + rng.normal(0, 3, 40)])
        ev = self.tool.Events(ra, dec, rng.uniform(2.0, 6.0, ra.size))
        m, positive = self.assert_map_equals_fit(ev, self.tool.Background(ev, None, 20), [None], [None])
        self.assertGreater(float(m["ts"].max()), 25.0)
        self.assertGreater(positive, 10)
        self.assertLess(positive, 182)   # both regimes occur

    def test_map_equals_the_engine_fit_with_energy_rows(self):
        """The same on a uniform exposure map with the energy PDF and a free spectral index (two gamma rows): the map's
        TS and n_s are the larger-TS row's, as best_over_gamma over fit_ns."""
        en = self.tool.read_energy_pdf(ENERGY)
        rng = np.random.default_rng(53)
        ra, dec = iso_sky(1500, 54)
        ra = np.concatenate([ra, 300 + rng.normal(0, 2, 30)])
        dec = np.concatenate([dec, 40 + rng.normal(0, 2, 30)])
        loge = np.concatenate([rng.uniform(2.0, 5.0, 1500), rng.uniform(3.5, 5.0, 30)])
        ev = self.tool.Events(ra, dec, 2.5, loge)
        bkg = self.tool.Background(ev, self.sky.read_exposure_map(uniform_map(8)), 20, en)
        gammas, rows = self.tool.gamma_rows(en, "free")
        m, _ = self.assert_map_equals_fit(ev, bkg, gammas, rows)
        self.assertGreater(float(m["ts"].max()), 25.0)

    # B2: a map with a small spread in right ascension uses the profile, so no scramble fails
    def test_noisy_ground_map_scrambles_do_not_fail(self):
        doc = self.sky.sommers_ground_exposure(8, -35.0, 60.0)
        rng = np.random.default_rng(33)
        doc = dict(doc, exposure=[float(w * (1.0 + 0.001 * rng.uniform(-1, 1))) if w > 0 else 0.0
                                  for w in doc["exposure"]])
        emap = self.sky.read_exposure_map(doc)
        self.assertGreater(self.tool.ra_symmetry(emap), 1e-6)
        self.assertLessEqual(self.tool.ra_symmetry(emap), 0.01)
        self.assertIsNotNone(self.tool.declination_profile(emap))
        th, ph = self.sky.isotropic_directions(emap, 3000, np.random.default_rng(34))
        ev = self.r.events(np.degrees(ph), 90 - np.degrees(th))
        mp = self.r.file("noisy.json", doc)
        code, out = self.r.run("fit", "--events", ev, "--psf-sigma-deg", "3", "--source-ra-deg", "100",
                               "--source-dec-deg", "-35", "--exposure-map", mp, "--scrambles", "30", "--seed", "9")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["scrambles"]["failed"], 0)
        self.assertEqual(ledger(out)["scramble-symmetry"]["result"], "pass")
        self.assertEqual(ledger(out)["toy-failure-rate"]["result"], "pass")
        code, out = self.r.run("scan", "--events", ev, "--psf-sigma-deg", "3", "--grid", "radec", "--ra-range", "90",
                               "110", "--dec-range", "-45", "-25", "--step-deg", "2", "--exposure-map", mp,
                               "--scrambles", "10", "--seed", "10")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["scrambles"]["failed"], 0)

    # B2 and S1 (M4, M10): failed scrambles count as exceeding; ties count (>=); warn above 1 %, incomplete above 5 %
    def test_failed_scrambles_counted_warned_and_incomplete(self):
        calls = []

        def fake(events, bkg, sources, weights, gammas, rows, fail=()):
            calls.append(1)
            if len(calls) - 2 in fail:           # call 1 is the observed sky, call i + 2 scramble i
                raise self.tool.PointSourceError("SYNTHETIC failure")
            return {"n_s": 1.0, "ts": 1.0, "at_bound": False, "boundary_regime": None, "gamma": None, "row": None}
        ra, dec = iso_sky(500, 35)
        ev = self.r.events(ra, dec)
        args = ["fit", "--events", ev, "--psf-sigma-deg", "3", "--source-ra-deg", "0", "--source-dec-deg", "0",
                "--seed", "1"]
        for n, fail, code_want, action in ((20, (3, 7), 3, "warned"), (60, (5,), 0, "warned"), (20, (), 0, "none")):
            calls.clear()
            self.patched("best_over_gamma", lambda *a, fail=fail: fake(*a, fail=fail))
            code, out = self.r.run(*args, "--scrambles", str(n), appl=DECLARE)
            sc = out["scrambles"]
            self.assertEqual((code, sc["failed"], sc["k_exceed"]), (code_want, len(fail), n - len(fail)), out)
            self.assertAlmostEqual(out["p_value"], (sc["k_exceed"] + sc["failed"] + 1) / (n + 1))
            item = ledger(out)["toy-failure-rate"]
            self.assertEqual(item["action"], action)
            self.assertEqual(item["result"], "pass" if not fail else "fail")
            if code_want == 3:
                self.assertIn("toy-failures", out["incomplete_reasons"])

    def test_failed_scans_and_block_toys_counted(self):
        real_map = self.tool.ts_map
        calls = []

        def fake_map(events, bkg, positions, gammas, rows):
            calls.append(1)
            if len(calls) in (4, 9):
                raise self.tool.PointSourceError("SYNTHETIC failure")
            return real_map(events, bkg, positions, gammas, rows)
        self.patched("ts_map", fake_map)
        ra, dec = iso_sky(800, 36)
        code, out = self.r.run("scan", "--events", self.r.events(ra, dec), "--psf-sigma-deg", "4", "--grid", "radec",
                               "--ra-range", "0", "20", "--dec-range", "0", "20", "--step-deg", "4",
                               "--scrambles", "20", "--seed", "2", appl=DECLARE)
        self.assertEqual((code, out["status"], out["scrambles"]["failed"]), (3, "incomplete", 2), out)
        self.assertIn("toy-failures", out["incomplete_reasons"])
        real_bb = self.tool.bayesian_blocks
        n_calls = []

        def fake_bb(edges, counts, ncp):
            n_calls.append(1)
            if len(n_calls) in (3, 5, 8):
                raise ArithmeticError("SYNTHETIC failure")
            return real_bb(edges, counts, ncp)
        self.patched("bayesian_blocks", fake_bb)
        t = np.random.default_rng(37).uniform(0, 100, 100)
        f = self.r.file("t.csv", "time\n" + "\n".join(repr(float(x)) for x in t) + "\n")
        code, out = self.r.run("bayesian-blocks", "--events", f, "--p0", "0.05", "--toys", "30", "--seed", "3")
        self.assertEqual((code, out["toys"]["failed"]), (3, 3), out)
        self.assertEqual(ledger(out)["toy-failure-rate"]["result"], "fail")

    # S1 (M1, M5): the fit's asymptotic p is the half chi2 mixture; no p when b_eff is low and nothing calibrates it
    def test_fit_p_formulas(self):
        rng = np.random.default_rng(9)
        ra, dec = iso_sky(20000, 10)
        loge = rng.uniform(2.0, 5.0, ra.size)
        code, out = self.r.run("fit", "--events", self.r.events(ra, dec, loge), "--psf-sigma-deg", "8",
                               "--source-ra-deg", "40", "--source-dec-deg", "0", "--exposure-map",
                               self.r.file("map.json", uniform_map(8)), "--energy-pdf", self.r.file("e.json", ENERGY),
                               "--energy-column", "loge", "--gamma", "2.5")
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["p_value"], half_chi2_sf(out["fit"]["ts"]), places=12)
        self.assertAlmostEqual(out["p_local"]["value"], half_chi2_sf(out["fit"]["ts"]), places=12)
        ra, dec = iso_sky(3000, 12)
        code, out = self.r.run("fit", "--events", self.r.events(ra, dec, name="low.csv"), "--psf-sigma-deg", "2",
                               "--source-ra-deg", "40", "--source-dec-deg", "0", appl=DECLARE)
        self.assertLess(out["fit"]["b_eff"], 100)
        self.assertEqual((code, out["p_value"], out["p_local"]["value"], out["p_local"]["used"]), (3, None, None, False))

    # S1 (M2, M3, M11): the scan's local p, trial factor and effective number of trials
    def test_scan_formulas(self):
        rng = np.random.default_rng(19)
        ra, dec = iso_sky(3000, 20)
        ra = np.concatenate([ra, 90 + rng.normal(0, 2, 12)])
        dec = np.concatenate([dec, 10 + rng.normal(0, 2, 12)])
        code, out = self.r.run("scan", "--events", self.r.events(ra, dec), "--psf-sigma-deg", "2", "--grid", "radec",
                               "--ra-range", "80", "100", "--dec-range", "0", "20", "--step-deg", "2",
                               "--scrambles", "30", "--seed", "5", appl=DECLARE)
        self.assertEqual(code, 0, out)
        pl, pg = out["p_local_hottest"]["value"], out["p_global"]
        self.assertAlmostEqual(pl, half_chi2_sf(out["hottest"]["ts"]), places=12)
        self.assertLess(pg, 1.0)
        self.assertAlmostEqual(out["trial_factor"], pg / pl, places=9)
        self.assertAlmostEqual(out["n_eff"], math.log1p(-pg) / math.log1p(-pl), places=9)

    # S1 (M13): the energy ratio multiplies the spatial ratio
    def test_energy_ratio_enters_the_ratios(self):
        en = self.tool.read_energy_pdf(ENERGY)
        rng = np.random.default_rng(38)
        ra, dec = iso_sky(500, 39)
        ev = self.tool.Events(ra, dec, 5.0, rng.uniform(2.0, 5.0, 500))
        bkg = self.tool.Background(ev, None, 20, en)
        src = self.tool.unit_vector([30.0], [10.0]).reshape(-1, 3)
        _, rows = self.tool.gamma_rows(en, 2.0)
        x0 = self.tool.ratios(ev, self.tool.Background(ev, None, 20), src, np.array([1.0]), None)
        xe = self.tool.ratios(ev, bkg, src, np.array([1.0]), rows[0])
        er = rows[0][bkg.ebin] / bkg.e_bkg[bkg.ebin]
        self.assertFalse(np.allclose(er, 1.0))
        np.testing.assert_allclose(xe + 1.0, (x0 + 1.0) * er, rtol=1e-9, atol=1e-12)

    # S1 (M15): the stacked weights carry the relative exposure R_k
    def test_stack_weights_carry_the_relative_exposure(self):
        doc = self.sky.sommers_ground_exposure(16, -35.0, 60.0)
        emap = self.sky.read_exposure_map(doc)
        th, ph = self.sky.isotropic_directions(emap, 4000, np.random.default_rng(40))
        rng = np.random.default_rng(41)
        ra = np.concatenate([np.degrees(ph), 60 + rng.normal(0, 2, 25)])
        dec = np.concatenate([90 - np.degrees(th), -35 + rng.normal(0, 2, 25)])
        cat = self.r.file("cat.csv", "ra_deg,dec_deg\n60,-35\n200,10\n")
        code, out = self.r.run("stack", "--events", self.r.events(ra, dec), "--psf-sigma-deg", "3", "--catalogue", cat,
                               "--weighting", "equal", "--exposure-map", self.r.file("m.json", doc))
        ev = self.tool.Events(ra, dec, 3.0)
        bkg = self.tool.Background(ev, emap)
        src = self.tool.unit_vector(np.array([60.0, 200.0]), np.array([-35.0, 10.0]))
        rk = bkg.relative_exposure(np.radians(90.0 - np.array([-35.0, 10.0])), np.radians([60.0, 200.0]))
        self.assertGreater(abs(rk[0] - rk[1]), 0.2)
        want = self.tool.fit_ns(self.tool.ratios(ev, bkg, src, rk / rk.sum(), None))
        equal = self.tool.fit_ns(self.tool.ratios(ev, bkg, src, np.array([0.5, 0.5]), None))
        self.assertAlmostEqual(out["fit"]["ts"], want["ts"], delta=1e-6 * max(1.0, want["ts"]))
        self.assertGreater(abs(want["ts"] - equal["ts"]), 0.1)

    # S2: fit-converged fails; euler-toy-check holds and fails
    def test_fit_not_converged_is_failed(self):
        iv = self.tool._core()[1]

        def no_fit(x):
            raise iv.FitFailed("fit-converged: SYNTHETIC")
        self.patched("fit_ns", no_fit)
        ra, dec = iso_sky(300, 42)
        code, out = self.r.run("fit", "--events", self.r.events(ra, dec), "--psf-sigma-deg", "3", "--source-ra-deg",
                               "0", "--source-dec-deg", "0", appl=DECLARE)
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(ledger(out)["fit-converged"]["result"], "fail")
        self.assertNotIn("p_value", out)

    def test_euler_toy_check_holds_and_fails(self):
        for outcome, result, action in (("holds", "pass", "none"), ("fails", "fail", "warned")):
            ctx = self.tool._context("scan", SimpleNamespace(applicability=None))
            fields = [np.zeros((3, 3)), np.ones((3, 3))]
            res = self.tool._euler(ctx, FakeEuler(outcome), fields, [1.0, 2.0], 5.0, [1.0, 2.0])
            item = ledger(ctx.finish({"status": "ok"}))["euler-toy-check"]
            self.assertEqual((item["result"], item["action"]), (result, action), item)
            self.assertEqual(res["toy_check"]["outcome"], outcome)
            self.assertFalse(res["used"])

    # S3 and N6: n_s on its bound 0 gives the boundary-minimum item, TS = 0 and the asymptotic p 1/2
    def test_boundary_minimum_item_and_p_at_zero(self):
        ra, dec = iso_sky(20000, 43)
        keep = self.tool.unit_vector(ra, dec) @ self.tool.unit_vector(40.0, 0.0) < math.cos(math.radians(6.0))
        code, out = self.r.run("fit", "--events", self.r.events(ra[keep], dec[keep]), "--psf-sigma-deg", "8",
                               "--source-ra-deg", "40", "--source-dec-deg", "0", appl=DECLARE)
        self.assertEqual(code, 0, out)
        self.assertEqual((out["fit"]["n_s"], out["fit"]["ts"], out["p_value"]), (0.0, 0.0, 0.5))
        item = ledger(out)["boundary-minimum"]
        self.assertEqual((item["source"], item["result"], item["evidence"]["parameters"]),
                         ("numerical-guard", "pass", ["n_s"]))

    # S4, N8, N9: rejected before any traceback
    def test_cli_guards(self):
        ra, dec = iso_sky(200, 44)
        ev = self.r.events(ra, dec)
        for extra in (["--grid", "radec", "--ra-range", "0", "10", "--dec-range", "0", "10", "--step-deg", "1e-9"],
                      ["--grid", "radec", "--ra-range", "0", "10", "--dec-range", "0", "10", "--step-deg", "1e-300"],
                      ["--grid", "radec", "--ra-range", "-10", "380", "--dec-range", "0", "10", "--step-deg", "5"],
                      ["--grid", "radec", "--ra-range", "0", "10", "--dec-range", "0", "10", "--step-deg", "5",
                       "--out", str(self.r.dir / "no" / "such" / "dir" / "ts.json")]):
            code, out = self.r.run("scan", "--events", ev, "--psf-sigma-deg", "3", *extra, appl=DECLARE)
            self.assertEqual((code, out["status"]), (2, "rejected"), (extra, out))
        for sig in ("1e-9", "0.009"):
            code, out = self.r.run("fit", "--events", ev, "--psf-sigma-deg", sig, "--source-ra-deg", "0",
                                   "--source-dec-deg", "0", appl=DECLARE)
            self.assertEqual((code, out["status"]), (2, "rejected"), out)
        b = self.r.file("b.csv", "start,stop,counts\n0,1,3\n1,2,4\n")
        for extra in (["--start", "0"], ["--stop", "2"]):
            code, out = self.r.run("bayesian-blocks", "--bins", b, "--p0", "0.05", *extra)
            self.assertEqual((code, out["status"]), (2, "rejected"), out)

    # N7: the PSF mass on the exposed sky, and the warning near the edge of the exposure
    def test_psf_on_the_exposed_sky(self):
        full = self.tool.Background(self.tool.Events([0.0, 1.0], [0.0, 1.0], 1.0),
                                    self.sky.read_exposure_map(uniform_map(8)))
        src = self.tool.unit_vector(40.0, 0.0)
        self.assertAlmostEqual(self.tool.exposed_psf_fraction(full, src, 1.0 / math.radians(3.0) ** 2), 1.0, places=6)
        v, _, _ = self.sky.pixel_vectors(16)
        # exposed above z = 0.2: the profile's edge lies between the ring centres z = 1/6 and 5/24 (declination 10.8)
        doc = dict(uniform_map(16), exposure=[1.0 if z > 0.2 else 0.0 for z in v[:, 2]])
        north = self.sky.read_exposure_map(doc)
        src = self.tool.unit_vector(40.0, math.degrees(math.asin(0.1875)))
        th, ph = self.sky.isotropic_directions(north, 3000, np.random.default_rng(45))
        ev = self.tool.Events(np.degrees(ph), 90 - np.degrees(th), 3.0)
        frac = self.tool.exposed_psf_fraction(self.tool.Background(ev, north), src, float(ev.kappa[0]))
        self.assertTrue(0.2 < frac < 0.8, frac)   # about half (the profile's edge is linear between ring centres)
        code, out = self.r.run("fit", "--events", self.r.events(np.degrees(ph), 90 - np.degrees(th)),
                               "--psf-sigma-deg", "3", "--source-ra-deg", "40", "--source-dec-deg", "10.8",
                               "--exposure-map", self.r.file("north.json", doc))
        self.assertTrue(any("of the PSF lies on the exposed sky" in w for w in out.get("warnings", [])), out)


if __name__ == "__main__":
    unittest.main()

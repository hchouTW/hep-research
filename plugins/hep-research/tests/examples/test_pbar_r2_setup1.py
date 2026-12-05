"""cr-flux-fits R2: the Setup 1 model and driver of examples/pbar-r2-setup1 (rules R2-R2/R2-R3, VALIDATION.md
CRFLUX-R2). Offline: no USINE run. The covariance test needs the W17 ancillary files under $CRFLUX_OUT and is skipped
without them."""
import contextlib
import io
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[2]
EXAMPLE_DIR = PLUGIN / "examples" / "pbar-r2-setup1"
for entry in (str(PLUGIN), str(EXAMPLE_DIR), str(PLUGIN / "examples" / "pbar-dm-search")):
    if entry not in sys.path:
        sys.path.insert(0, entry)
import r2_model as m  # noqa: E402
import r2_driver as drv  # noqa: E402
import r2_attribution as att  # noqa: E402


def table(z, a, gamma=2.8, norm=1e4, lo=0.2, hi=3000.0, n=300):
    ekn = np.geomspace(lo, hi, n)
    return m.IsotopeLIS(ekn, norm * (ekn + 1.0) ** (-gamma), z, a)


class Modulation(unittest.TestCase):
    def test_phi1_zero_is_the_force_field_of_p2(self):
        import p2_likelihood as p2l
        lis = table(1, 1)
        edges = np.geomspace(1.0, 450.0, 20)
        ours = m.isotope_bin_integrals(lis, edges, 0.6, 0.0, negative=True) / np.diff(edges)

        def lis_r(r):
            t = m.ekn_of_rigidity(r, 1, 1, lis.m)
            return lis(t) * r / (t + lis.m)
        ref = p2l.modulate_lis(lis_r, edges, 0.6, "pbar")
        self.assertLess(float(np.max(np.abs(ours / ref - 1))), 1e-12)

    def test_charge_breaking_fixed_point_and_sign(self):
        lis = table(1, 1)
        t = np.array([0.5, 2.0, 20.0])
        a = m.toa_flux_ekn(lis, t, 0.7, 0.0, negative=True)
        b = m.toa_flux_ekn(lis, t, 0.7, 0.8, negative=True)
        self.assertTrue(np.all(b < a))                   # a larger potential lowers the TOA flux at low energy
        self.assertLess(abs(b[-1] / a[-1] - 1), 0.02)     # the R0/R term fades at high rigidity
        # the fixed point: T_IS = T + phi0 + phi1 / R(T_IS); recover it from the phase-space factor
        ti = t + 0.7 + 0.8 / m.rigidity_of_ekn(t + 0.7, 1, 1, lis.m)
        for _ in range(50):
            ti = t + 0.7 + 0.8 / m.rigidity_of_ekn(ti, 1, 1, lis.m)
        want = t * (t + 2 * lis.m) / (ti * (ti + 2 * lis.m)) * lis(ti)
        self.assertLess(float(np.max(np.abs(b / want - 1))), 1e-10)

    def test_positive_nucleus_uses_z_over_a(self):
        lis = table(5, 11)
        t = np.array([1.0])
        got = m.toa_flux_ekn(lis, t, 0.66)
        ti = t + 5 / 11 * 0.66
        want = t * (t + 2 * lis.m) / (ti * (ti + 2 * lis.m)) * lis(ti)
        self.assertAlmostEqual(float(got[0] / want[0]), 1.0, places=12)

    def test_negative_needs_antiproton(self):
        with self.assertRaises(m.ModelInputError):
            m.toa_flux_ekn(table(2, 4), np.array([1.0]), 0.6, 0.5, z=2, a=4, negative=True)

    def test_lis_refuses_reading_outside_nodes(self):
        with self.assertRaises(m.ModelInputError):
            table(1, 1, lo=1.0)(np.array([0.5]))


class LinearModels(unittest.TestCase):
    def test_linear_lis_recovers_a_linear_ln_model(self):
        rng = np.random.default_rng(1)
        ekn = np.geomspace(0.3, 2000.0, 50)
        names = ["10B", "11B", "12C", "13C", "14C", "1H-bar"]
        za = {"10B": (5, 10), "11B": (5, 11), "12C": (6, 12), "13C": (6, 13), "14C": (6, 14), "1H-bar": (1, 1)}
        base = {n: rng.normal(0, 1, ekn.size) for n in names}
        grad = {n: rng.normal(0, 0.1, (5, ekn.size)) for n in names}
        u0 = np.array([64.6, 0.46, -0.9, 45.0, 0.0])
        du = np.diag([0.02, 0.01, 0.1, 2.0, 1.0])

        def tabs(u):
            return {n: m.IsotopeLIS(ekn, np.exp(base[n] + (u - u0) @ grad[n]), *za[n]) for n in names}
        lin = m.LinearLIS(tabs(u0), [tabs(u0 + du[k]) for k in range(5)], u0, du)
        u = u0 + np.array([0.01, -0.004, 0.05, 1.0, 0.3])
        for n in names:
            self.assertLess(float(np.max(np.abs(lin.at(u)[n].lf - tabs(u)[n].lf))), 1e-10)

    def test_linear_template(self):
        ekn = np.geomspace(0.3, 100.0, 10)
        e0 = np.ones(10)
        u0 = np.zeros(2)
        du = np.diag([0.5, 0.25])
        g = np.array([np.linspace(0, 1, 10), np.linspace(1, 0, 10)])
        tpl = m.LinearTemplate(ekn, e0, [e0 + du[k] @ g for k in range(2)], u0, du)
        self.assertLess(float(np.max(np.abs(tpl.at([0.2, -0.1])[1] - (e0 + np.array([0.2, -0.1]) @ g)))), 1e-12)


class NextStage(unittest.TestCase):
    def test_steps_and_skipped_done_cases(self):
        with tempfile.TemporaryDirectory() as d:
            search = {"cases": {
                "with": {"done": False, "fit": {"u": [64.6, 0.47, -0.9, 44.0, -1e-12]},
                         "sigma_cond": [1e-4, 0.05, 0.02, 3.0, 0.1], "sigma_u": [0.01] * 5},
                "without": {"done": True, "fit": {"u": [64.6, 0.47, -0.9, 44.0, 0.0]}}}}
            Path(d, "s.json").write_text(json.dumps(search))
            args = drv.argparse.Namespace(search=str(Path(d, "s.json")), name="s1", spec_out=str(Path(d, "spec.json")),
                                          stage_out=str(Path(d, "stage.json")))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(drv.cmd_next_stage(args), 0)
            spec = json.loads(Path(d, "spec.json").read_text())
            stage = json.loads(Path(d, "stage.json").read_text())
        self.assertEqual(len(spec["items"]), 6)
        self.assertEqual(list(stage["centres"]), ["with"])
        u0 = np.array(spec["items"][0]["u"])
        self.assertEqual(u0[4], 0.0)                                # V_c clipped to its bound
        h = [np.array(spec["items"][k + 1]["u"]) - u0 for k in range(5)]
        want = np.clip([1e-4, 0.05, 0.02, 3.0, 0.1], np.array(drv.H0) / 4, np.array(drv.H0) * 4)
        self.assertTrue(np.allclose([h[k][k] for k in range(5)], want))


class Verdict(unittest.TestCase):
    def quad(self, A, b, c=100.0, n=4, step=0.1):
        pf = drv._pf()
        offs = pf._stencil_offsets(n, np.full(n, step))
        vals = [c + float(np.asarray(b) @ d + d @ A @ d) for d in offs]
        return offs, vals

    def test_accepts_a_converged_quadratic_and_gets_the_edm(self):
        A = np.diag([1.0, 2.0, 0.5, 1.5])
        b = np.array([1e-3, -2e-3, 0.0, 1e-3])
        offs, vals = self.quad(A, b)
        v = drv.judge_stencil(vals, offs, 0.1, {"4": 0.2})
        g = b / 2
        self.assertAlmostEqual(v["edm"], 0.5 * g @ np.linalg.solve(A, g), places=10)
        self.assertTrue(v["accepted"], v["reasons"])
        self.assertLess(v["sigma_noise_chi2"], 1e-9)
        self.assertTrue(np.allclose(v["hessian"], A, atol=1e-6))

    def test_rejects_with_a_descending_trial(self):
        A = np.diag([1.0, 2.0, 0.5, 1.5])
        b = np.array([0.5, 0.0, 0.0, 0.0])
        offs, vals = self.quad(A, b)
        v = drv.judge_stencil(vals, offs, 0.1)
        self.assertFalse(v["accepted"])
        self.assertIn("edm_above_threshold", v["reasons"])
        self.assertLess(v["trial"]["predicted_df"], 0)
        self.assertLess(v["trial"]["offset"][0], 0)

    def test_not_positive_definite_and_failed_kkt(self):
        A = np.diag([1.0, -0.5, 0.5, 1.5])
        offs, vals = self.quad(A, np.zeros(4))
        v = drv.judge_stencil(vals, offs, 0.1, {"4": -0.01})
        self.assertIn("hessian_not_positive_definite", v["reasons"])
        self.assertIn("boundary_kkt_failed", v["reasons"])

    def test_stencil_points_at_a_bound(self):
        u = [64.5, 0.49, -0.97, 44.0, 0.0]
        F = np.diag([1e4, 1e5, 20.0, 0.2, 4.0])
        judged, at_bound, B, offs, pts, kkt = drv.stencil_points(u, F, 0.1)
        self.assertEqual(judged, [0, 1, 2, 3])
        self.assertEqual(at_bound, [4])
        self.assertEqual(len(pts), 2 * 16 + 1)
        self.assertTrue(np.allclose(pts[0], u))
        self.assertAlmostEqual(kkt[4][4], 0.1 / 2.0)
        self.assertAlmostEqual(pts[1][0] - u[0], 0.1 / 100.0)      # whitened step 0.1 in a diagonal Fisher


class FisherKeys(unittest.TestCase):
    def test_verdict_and_stencil_agree_on_the_fisher_key(self):
        F = np.diag([1.0, 2.0, 3.0, 4.0, 5.0])
        H = [[9.0, 0.5], [0.5, 8.0]]
        full = drv.full_fisher(F.tolist(), [1, 3], H)
        self.assertEqual(full[1][1], 9.0)
        self.assertEqual(full[1][3], 0.5)
        self.assertEqual(full[0][0], 1.0)
        self.assertEqual(drv.fisher_of({"fisher": full}), full)
        old = {"fisher_u_judged": F.tolist(), "judged": [0, 1, 2, 3, 4]}       # a verdict written before the fix
        self.assertEqual(drv.fisher_of(old), F.tolist())
        with self.assertRaises(SystemExit):
            drv.fisher_of({"fisher_u_judged": H, "judged": [1, 3]})


class GaussNewton(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(3)
        self.A = rng.normal(size=(40, 3))
        self.y = self.A @ np.array([1.0, -2.0, 0.5]) + rng.normal(0, 0.01, 40)

    def test_recovers_the_linear_least_squares_solution(self):
        r = drv.bounded_gauss_newton(lambda p: self.y - self.A @ p, [0, 0, 0], [-10] * 3, [10] * 3, [1e-3] * 3)
        want = np.linalg.lstsq(self.A, self.y, rcond=None)[0]
        self.assertTrue(np.allclose(r["p"], want, atol=1e-6))

    def test_holds_a_fixed_parameter(self):
        r = drv.bounded_gauss_newton(lambda p: self.y - self.A @ p, [0, 0, 0.7], [-10, -10, 0.7], [10, 10, 0.7],
                                     [1e-3] * 3)
        self.assertEqual(r["p"][2], 0.7)
        want = np.linalg.lstsq(self.A[:, :2], self.y - 0.7 * self.A[:, 2], rcond=None)[0]
        self.assertTrue(np.allclose(r["p"][:2], want, atol=1e-6))

    def test_respects_a_bound(self):
        r = drv.bounded_gauss_newton(lambda p: self.y - self.A @ p, [0, 0, 0.1], [-10, -10, 0.0], [10, 10, 0.2],
                                     [1e-3] * 3)
        self.assertGreaterEqual(r["p"][1], -10)
        self.assertLessEqual(r["p"][2], 0.2 + 1e-12)
        lo_bound = drv.bounded_gauss_newton(lambda p: self.y - self.A @ p, [0, 0, 1.0], [-10, 0.0, -10], [10, 10, 10],
                                            [1e-3] * 3)
        self.assertAlmostEqual(lo_bound["p"][1], 0.0, places=9)     # the true -2 is outside: on the bound


class TrustSigma(unittest.TestCase):
    def test_marginal_for_judged_conditional_for_bound(self):
        F = np.array([[4.0, 1.0, 0.0], [1.0, 2.0, 5.0], [0.0, 5.0, 1.0]])   # not positive definite as a whole
        sig = drv.trust_sigma(F, [0, 1])
        inv = np.linalg.inv(F[:2, :2])
        self.assertAlmostEqual(sig[0], math.sqrt(inv[0, 0]))
        self.assertAlmostEqual(sig[1], math.sqrt(inv[1, 1]))
        self.assertAlmostEqual(sig[2], 1.0)


class Toys(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(5)
        self.G = rng.normal(size=(30, 3))
        x = np.linspace(-2, 2, 30)
        self.T = [np.exp(-(x - c) ** 2) for c in (-1.0, 0.0, 1.0)]
        self.L = np.eye(30)
        self.lo, self.hi = np.array([-np.inf, -np.inf, 0.0]), np.array([np.inf, np.inf, np.inf])

    def test_no_signal_gives_zero(self):
        t = drv.toy_scan(np.zeros(30), self.G, self.T, self.L, self.lo, self.hi, np.zeros(30))
        self.assertAlmostEqual(float(np.max(t["delta_chi2"])), 0.0, places=10)
        self.assertEqual(t["s_best"], 0.0)

    def test_finds_an_injected_template(self):
        y = 3.0 * self.T[1] + self.G @ np.array([0.2, -0.1, 0.3])
        t = drv.toy_scan(np.zeros(30), self.G, self.T, self.L, self.lo, self.hi, y)
        self.assertEqual(t["best"], 1)
        self.assertAlmostEqual(t["s_best"], 3.0, places=8)
        self.assertGreater(float(t["delta_chi2"][1]), 1.0)
        self.assertTrue(np.allclose(t["dp_best"], [0.2, -0.1, 0.3], atol=1e-8))

    def test_negative_signal_stays_at_zero(self):
        t = drv.toy_scan(np.zeros(30), self.G, self.T, self.L, self.lo, self.hi, -3.0 * self.T[0])
        self.assertGreaterEqual(t["s_best"], 0.0)
        self.assertGreaterEqual(float(np.min(t["delta_chi2"])), -1e-9)

    def test_whitened_radius(self):
        F = np.diag([4.0, 9.0, 1.0, 1.0, 1.0])
        self.assertAlmostEqual(drv.whitened_radius([0.5, 1 / 3, 7.0, 0, 0], F, [0, 1]), math.sqrt(2.0))


class ToyInputs(unittest.TestCase):
    def test_pinned_inputs_from_a_campaign_tree(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "out"
            camp = root / "r2" / "campaigns" / "r2-toys"
            work = camp / "outputs" / "c0000" / "crflux-x" / "work"
            work.mkdir(parents=True)
            (camp / "manifest.json").write_text("{}")
            for name in ("ns.json", "nv.json", "ds.json"):
                (root / name).write_text(json.dumps({"x": name}))
            for c in ("nc", "dc"):
                (root / c).mkdir()
                (root / c / "requests.json").write_text(json.dumps({"c": c}))
            old = os.environ.get("CRFLUX_OUT")
            os.environ["CRFLUX_OUT"] = str(root)
            try:
                args = drv.argparse.Namespace(case="without", design_name="dmw", null_stage=str(root / "ns.json"),
                                              null_verdict=str(root / "nv.json"), design_stage=str(root / "ds.json"),
                                              null_campaign=str(root / "nc"), design_campaign=str(root / "dc"),
                                              out=str(camp / drv.TOY_INPUTS))
                with contextlib.redirect_stdout(io.StringIO()):
                    drv.cmd_toy_inputs(args)
            finally:
                if old is None:
                    os.environ.pop("CRFLUX_OUT", None)
                else:
                    os.environ["CRFLUX_OUT"] = old
            pinned = m.sha256(camp / drv.TOY_INPUTS)
            inp, got_root = drv.toy_inputs_from_campaign(work, pinned)
            self.assertEqual(got_root, root)
            self.assertEqual(inp["null_stage"], "ns.json")
            with self.assertRaises(SystemExit):
                drv.toy_inputs_from_campaign(work, "0" * 64)
            (root / "nv.json").write_text("changed")
            with self.assertRaises(SystemExit):
                drv.toy_inputs_from_campaign(work, pinned)


class Attribution(unittest.TestCase):
    def table(self):
        proj = np.geomspace(1.0, 1e5, 60)
        frag = np.geomspace(0.1, 1e3, 40)
        ds = np.where(frag[None, :] < proj[:, None] / 5, (proj[:, None] / 10.0) ** 0.1, 0.0)
        blk = np.stack([ds, 2 * ds], axis=-1)
        return {"proj": proj, "frag": frag, "targets": ["H", "He"], "blocks": {"1H -> 1H-bar": blk,
                                                                                "4He -> 1H-bar": 4 * blk}}

    def test_source_term_is_linear_and_weights_targets(self):
        t = self.table()
        f = t["proj"] ** -2.7
        q1 = att.source_term(t, f, 0 * f)
        q2 = att.source_term(t, 2 * f, 0 * f)
        self.assertTrue(np.allclose(q2, 2 * q1))
        qh = att.source_term(t, 0 * f, f)
        self.assertTrue(np.allclose(qh, 4 * q1))          # the He block is 4 x the H block here
        t1 = dict(t, blocks={"1H -> 1H-bar": t["blocks"]["1H -> 1H-bar"][..., :1]}, targets=["H"])
        self.assertTrue(np.allclose(att.source_term(t1, f, 0 * f) * (1 + 2 * att.HELIUM_TO_HYDROGEN), q1))

    def test_flux_extrapolation_is_a_power_law(self):
        e = np.array([1.0, 10.0, 100.0])
        got = att.flux_per_ekn(e, e ** -2.7, np.array([1000.0, 0.1]))
        self.assertTrue(np.allclose(got, np.array([1000.0, 0.1]) ** -2.7))

    def test_rescaled_pbar_and_low_bin_block(self):
        lis = {m.PBAR: table(1, 1)}
        frag = np.array([0.1, 10.0, 1000.0])
        out = att.rescaled_pbar(lis, frag, np.array([2.0, 2.0, 2.0]))
        self.assertTrue(np.allclose(np.exp(out[m.PBAR].lf), 2 * np.exp(lis[m.PBAR].lf)))

    def test_paper_numbers(self):
        self.assertAlmostEqual(att.PAPER_CHI2["with"]["B/C"] + att.PAPER_CHI2["with"]["pbar"]
                               + att.PAPER_CHI2["with"]["AMS/PAM"], 137.5)    # Table II rounds the total to 137.6
        self.assertAlmostEqual(att.PAPER_CHI2["without"]["total"], 81.7)


class ThreadCap(unittest.TestCase):
    def test_thread_variables_are_set(self):
        for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            self.assertIn(v, os.environ)
        src = (EXAMPLE_DIR / "r2_driver.py").read_text(encoding="utf-8")
        self.assertLess(src.index('os.environ.setdefault(_v, "2")'), src.index("import numpy as np"))


class Significance(unittest.TestCase):
    def test_paper_local_values(self):
        self.assertAlmostEqual(m.z_local(3.5), 1.87, places=2)     # Table II: 1.9 sigma
        self.assertAlmostEqual(m.z_local(0.3), 0.55, places=2)     # Table II: 0.5 sigma
        self.assertEqual(m.z_local(-0.1), 0.0)
        self.assertAlmostEqual(m.z_from_p(0.15865525393145707), 1.0, places=9)


class Driver(unittest.TestCase):
    def setUp(self):
        self.scratch_dir = tempfile.TemporaryDirectory()
        self.old = os.environ.get("CRFLUX_OUT")
        os.environ["CRFLUX_OUT"] = self.scratch_dir.name

    def tearDown(self):
        if self.old is None:
            os.environ.pop("CRFLUX_OUT", None)
        else:
            os.environ["CRFLUX_OUT"] = self.old
        self.scratch_dir.cleanup()

    def test_point_ties_injection_slopes_to_delta(self):
        u = [math.log(1.2e28), 0.50, -0.9, 40.0, 0.0]
        pt = drv.point_of(u)
        for k, v in drv.GAMMA_CAL.items():
            self.assertAlmostEqual(pt[k], v - (0.50 - drv.DELTA_CAL), places=12)
        self.assertEqual(pt["delta_gamma_inj"], 0.0)
        self.assertEqual(pt["L_kpc"], 4.0)
        self.assertAlmostEqual(pt["D0_cm2_s"], 1.2e28, delta=1e16)

    def test_requests_pass_the_protocol_checks(self):
        from core.provider import protocol
        u = [math.log(1.2e28), 0.464, -0.86, 45.1, 0.0]
        doc = drv.build_items({"items": [{"label": "c", "u": u, "kind": "1d"},
                                         {"label": "off", "u": u, "kind": "2d-off"},
                                         {"label": "dm", "u": u, "kind": "2d-dm", "mass_gev": 90.0}]})
        self.assertEqual(doc["labels"], ["c", "off", "dm"])
        for it in doc["items"]:
            self.assertEqual(protocol.check_request(it), [])
            self.assertNotIn("${CRFLUX_OUT}", json.dumps(it))
        self.assertEqual(doc["items"][0]["transport"]["geometry"]["kind"], "slab-1d")
        self.assertEqual(doc["items"][1]["transport"]["geometry"]["radius_kpc"], 20.0)
        self.assertEqual(doc["items"][2]["transport"]["dark_matter"]["sigmav_cm3_s"], drv.SIGMAV_REF)
        self.assertAlmostEqual(doc["items"][0]["transport"]["diffusion"]["breaks"][0]["delta_above"], 0.307)
        with self.assertRaises(ValueError):
            drv.build_items({"items": [{"label": "x", "u": u, "kind": "2d-dm"}]})


class Covariances(unittest.TestCase):
    def test_covariances(self):
        out = os.environ.get("CRFLUX_OUT")
        w17 = Path(out or "/nonexistent") / m.W17_DIR_DEFAULT
        if not w17.is_dir():
            self.skipTest("W17 ancillary files not available (CRFLUX_OUT)")
        d = m.Setup1Data(w17)
        bg = np.asarray(d.antiproton["values"])
        for case in ("with", "without"):
            c = d.covariance(case, bg)
            self.assertGreater(float(np.linalg.eigvalsh(c)[0]), 0.0)
        cw = d.covariance("without", bg)
        self.assertEqual(float(np.abs(cw[:67, :67] - np.diag(np.diag(cw[:67, :67]))).max()), 0.0)
        self.assertEqual(d.chi2(d.y, "with", bg), 0.0)

    def test_profiled_chi2_with_a_template(self):
        out = os.environ.get("CRFLUX_OUT")
        w17 = Path(out or "/nonexistent") / m.W17_DIR_DEFAULT
        if not w17.is_dir():
            self.skipTest("W17 ancillary files not available (CRFLUX_OUT)")
        d = m.Setup1Data(w17)
        za = {"10B": (5, 10), "11B": (5, 11), "12C": (6, 12), "13C": (6, 13), "14C": (6, 14), "1H-bar": (1, 1)}
        norm = {"10B": 1.0, "11B": 2.0, "12C": 9.0, "13C": 0.5, "14C": 1e-6, "1H-bar": 2e-3}
        lis = {n: table(*za[n], gamma=2.9, norm=norm[n]) for n in za}
        ekn = np.geomspace(0.2, 3000.0, 300)
        zero = (ekn, np.zeros_like(ekn))
        c0, x0 = drv.profiled_chi2(lis, d, "without")
        cz, xz = drv.profiled_chi2(lis, d, "without", dm=zero)
        self.assertAlmostEqual(cz, c0, places=6)
        bump = (ekn, 1e-4 * np.exp(-(np.log(ekn / 5.0)) ** 2))
        cb, xb = drv.profiled_chi2(lis, d, "without", dm=bump)
        self.assertLessEqual(cb, c0 + 1e-6)          # s >= 0 includes s = 0
        self.assertGreaterEqual(xb[2], 0.0)
        src = drv.dm_template_source(drv.argparse.Namespace(mass=None))
        self.assertIsNone(src([0, 0, 0, 0, 0]))


if __name__ == "__main__":
    unittest.main()

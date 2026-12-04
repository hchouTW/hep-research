"""cr-flux-fits P2: the SLIM fit script's own pieces (examples/pbar-dm-search/p2_slim_fit.py; no provider run, no
campaign output read): the inverse of the emulator's coordinate whitening, the face test on the fit bounds, and the
fixed constants of the rule text of 2026-12-04 (box 2.5, phi and nu bounds, the nu constraint, the GOF threshold).
"""
import math
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
EXAMPLE = PLUGIN / "examples" / "pbar-dm-search"
if str(EXAMPLE) not in sys.path:
    sys.path.insert(0, str(EXAMPLE))

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE_DEPS = True
except ImportError:  # pragma: no cover
    HAVE_DEPS = False

if HAVE_DEPS:
    import p2_slim_fit as sf  # noqa: E402
    import emulator_pbar_model as epm  # noqa: E402  (path set by p2_slim_fit)


def spec():
    ws = [[2.0, 0.5], [0.0, 3.0]]
    wt = [[1.5]]
    return {"blocks": [{"kind": "source", "parameters": ["gamma_inj_H", "abund_H"], "transforms": ["linear", "log"],
                        "centre": [2.3, 50.0], "coordinates": ["zS_a", "zS_b"], "whitening": ws},
                       {"kind": "transport", "parameters": ["delta"], "transforms": ["linear"], "centre": [0.5],
                        "coordinates": ["zT_e0"], "whitening": wt}],
            "fixed": {"V_A_kms": 0}}


@unittest.skipUnless(HAVE_DEPS, "numpy and scipy are needed")
class SlimPieces(unittest.TestCase):
    def emulator(self):
        e = object.__new__(sf.SlimEmulator)
        e.m = {"coordinates": spec()}
        e.src, e.tr = ["zS_a", "zS_b"], ["zT_e0"]
        e.source_block, e.transport_block = spec()["blocks"]
        return e

    def test_physical_inverts_the_whitening(self):
        e = self.emulator()
        z = [0.7, -1.3]
        phys = e.physical(z)
        back = epm.to_coordinates(spec(), phys, kinds=("source",))
        self.assertAlmostEqual(back["zS_a"], 0.7, places=12)
        self.assertAlmostEqual(back["zS_b"], -1.3, places=12)
        self.assertAlmostEqual(phys["delta"], 0.5, places=15)
        self.assertEqual(phys["V_A_kms"], 0.0)
        self.assertTrue(math.isfinite(phys["abund_H"]) and phys["abund_H"] > 0)

    def test_face_test_on_bounds(self):
        f = object.__new__(sf.SlimFit)
        f.bounds = [(-2.5, 2.5)] * 5 + [(0.2, 1.2), (-10.0, 10.0)]
        self.assertEqual(f.on_face([0, 0, 0, -2.5, 0, 0.6, 0]), [3])
        self.assertEqual(f.on_face([0, 0, 0, -2.4999, 0, 0.6, 0]), [])
        self.assertEqual(f.on_face([0, 0, 0, 0, 0, 1.2, 10.0]), [5, 6])

    def test_rule_constants(self):
        self.assertEqual(sf.Z_S_BOX, 2.5)
        self.assertEqual(sf.GOF_THRESHOLD, 0.01)
        self.assertEqual(sf.SIGMAV_REF, 3e-26)
        import p2_likelihood as pl
        self.assertEqual(pl.JointDataModel.fit_side_bounds, [(0.2, 1.2), (-10.0, 10.0)])
        self.assertEqual(pl.GOF_RANGES["pbar/p"], ((1.0, 8.48), (8.48, 41.9), (41.9, 525.0)))


    def test_toy_rule_constants(self):
        self.assertEqual(sf.TOY_N, 7500)
        self.assertEqual(sf.TOY_SEEDS, {"xs1rc": 2026120511, "xs2rc": 2026120512,
                                        "xs1d": 2026120521, "xs2d": 2026120522})

    def linear_record(self):
        rng = np.random.default_rng(3)
        n = {"pbar": 4, "p": 5, "He": 6, "he3_fraction": 6}
        return {"format": sf.LINEAR_FORMAT, "set": "xs1", "status": "converged",
                "theta0": [2.38, 2.33, 0.25, math.log(62.0), math.log(23.0)],
                "lis0": {k: (rng.uniform(0.5, 2.0, m)).tolist() for k, m in n.items()},
                "source_jacobian": {k: rng.standard_normal((m, 5)).tolist() for k, m in n.items()},
                "edges": {"pbar": list(range(5)), "p": list(range(6)), "He": list(range(7))},
                "source_whitening": np.diag([1 / 0.008, 1 / 0.007, 1 / 0.08, 1 / 0.037, 1 / 0.031]).tolist()}

    def test_direct_linear_background(self):
        rec = self.linear_record()
        b = sf.LinearBackground(rec)
        lis0 = b.lis(rec["theta0"])
        for k in b.KEYS:                                  # exact at theta0
            np.testing.assert_allclose(lis0[k], rec["lis0"][k], rtol=1e-14)
        d = np.array([0.001, -0.002, 0.01, 0.003, -0.004])
        lis = b.lis(np.array(rec["theta0"]) + d)          # ln-linear in theta_S
        for k in b.KEYS:
            np.testing.assert_allclose(np.log(lis[k]) - np.log(rec["lis0"][k]),
                                       np.asarray(rec["source_jacobian"][k]) @ d, rtol=1e-10, atol=1e-14)
        self.assertAlmostEqual(b.physical(rec["theta0"])["abund_H"], 62.0, places=10)
        self.assertAlmostEqual(b.zs_distance(np.array(rec["theta0"]) + [0.008, 0, 0, 0, 0]), 1.0, places=10)
        with self.assertRaises(sf.FitStop):
            b.lis(rec["theta0"], z_t=[0.0])               # transport is held
        with self.assertRaises(sf.FitStop):
            sf.LinearBackground(dict(rec, format="other"))

    def test_no_source_face_in_direct_model(self):
        f = object.__new__(sf.SlimFit)
        f.bounds = [(None, None)] * 5 + [(0.2, 1.2), (-10.0, 10.0)]
        self.assertEqual(f.on_face([9.0, -9.0, 5.0, 40.0, -3.0, 0.6, 0.0]), [])
        self.assertEqual(f.on_face([0, 0, 0, 0, 0, 0.2, 0.0]), [5])

    def direct_fit(self):
        """A SlimFit with the direct-set bounds built as __init__ builds them (escalation 100)."""
        f = object.__new__(sf.SlimFit)
        f.emu = sf.LinearBackground(self.linear_record())
        f.n_src = 5
        f.direct = True
        src = [sf.DOMAIN_BOUNDS.get(k, (None, None)) for k in f.emu.src]
        f.bounds = src + [(0.2, 1.2), (-10.0, 10.0)]
        f.domain_index = {k: f.emu.src.index(k) for k in sf.DOMAIN_BOUNDS}
        return f

    def test_escalation100_domain_constants(self):
        self.assertEqual(sf.DOMAIN_BOUNDS, {"delta_gamma_inj": (0.0, None)})
        self.assertEqual(sf.DOMAIN_UPPER_STOP, {"delta_gamma_inj": 1.0})
        self.assertEqual(sf.LinearBackground.SRC.index("delta_gamma_inj"), 2)
        f = self.direct_fit()
        self.assertEqual(f.bounds[:5], [(None, None), (None, None), (0.0, None), (None, None), (None, None)])
        self.assertEqual(f.domain_index, {"delta_gamma_inj": 2})

    def test_escalation100_domain_bound_is_flagged_not_a_face(self):
        f = self.direct_fit()
        at0 = [2.4, 2.3, 0.0, 4.1, 3.1, 0.6, 0.0]
        self.assertEqual(f.on_face(at0), [])                     # the domain bound is not a face
        self.assertEqual(f.at_domain_bound(at0), ["delta_gamma_inj"])
        self.assertEqual(f.at_domain_bound([2.4, 2.3, 5e-7, 4.1, 3.1, 0.6, 0.0]), ["delta_gamma_inj"])
        self.assertEqual(f.at_domain_bound([2.4, 2.3, 2e-6, 4.1, 3.1, 0.6, 0.0]), [])
        self.assertEqual(f.outside_domain(at0), [])
        self.assertEqual(f.outside_domain([2.4, 2.3, -0.05, 4.1, 3.1, 0.6, 0.0]), ["delta_gamma_inj"])
        self.assertEqual(f.outside_domain([2.4, 2.3, 1.01, 4.1, 3.1, 0.6, 0.0]), ["delta_gamma_inj"])
        d = f.domain_flags(at0)
        self.assertEqual(d, {"delta_gamma_inj": 0.0, "at_domain_bound": ["delta_gamma_inj"], "outside_domain": []})
        self.assertEqual(f.on_face([2.4, 2.3, 0.0, 4.1, 3.1, 1.2, 0.0]), [5])   # phi on its bound is still a face

    def test_escalation100_bounded_profile_fit(self):
        """The driver's fit with the direct-set bounds: a chi2 pulling delta_gamma_inj below 0 ends on 0."""
        import p2_fit_driver as drv
        f = self.direct_fit()

        class Quad(drv.RouteMLikelihood):
            def __init__(self, target):
                self.target, self.y, self.constraints = np.asarray(target, dtype=float), np.zeros(7), []

            def whitened(self, theta, s):
                return np.asarray(theta, dtype=float) - self.target

        lik = Quad([2.4, 2.3, -0.06, 4.1, 3.1, 0.6, 0.1])
        r = lik.fit([2.4, 2.3, 0.28, 4.1, 3.1, 0.6, 0.0], bounds=f.bounds, s_fixed=0.0)
        self.assertTrue(r["converged"])
        self.assertGreaterEqual(r["theta"][2], 0.0)
        self.assertLess(r["theta"][2], sf.DOMAIN_AT_BOUND_TOL)
        self.assertEqual(f.at_domain_bound(r["theta"]), ["delta_gamma_inj"])
        self.assertAlmostEqual(r["theta"][3], 4.1, places=6)      # the others stay unbounded and free
        free = Quad([2.4, 2.3, 0.2, 4.1, 3.1, 0.6, 0.1]).fit([2.4, 2.3, 0.28, 4.1, 3.1, 0.6, 0.0], bounds=f.bounds,
                                                               s_fixed=0.0)
        self.assertAlmostEqual(free["theta"][2], 0.2, places=6)  # inside the domain: unchanged by the bound
        self.assertEqual(f.at_domain_bound(free["theta"]), [])

    def test_direct_sets(self):
        self.assertEqual(sf.SETS["xs1d"]["linear_model"], "lanes/dm/slimdm/linear-xs1.json")
        self.assertEqual(sf.SETS["xs2d"]["records"], "stage-a-SLIM-xs2")

    def test_toy_inputs_refused_before_any_fit(self):
        import hashlib
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            null = Path(d) / "null.json"
            scan = Path(d) / "scan.json"
            null.write_text(json.dumps({"kind": "null", "set": "xs1rc", "status": "data-fit-on-face"}))
            h = hashlib.sha256(null.read_bytes()).hexdigest()
            scan.write_text(json.dumps({"kind": "scan", "templates": "bb-nfw", "variant": "nominal", "set": "xs1rc",
                                        "status": "done", "null_record_sha256": h}))
            with self.assertRaisesRegex(ValueError, "pinned"):
                sf._toy_inputs(null, scan, "0" * 64, None)
            with self.assertRaisesRegex(ValueError, "no toys"):
                sf._toy_inputs(null, scan)
            null.write_text(json.dumps({"kind": "null", "set": "xs1", "status": "converged"}))
            with self.assertRaisesRegex(ValueError, "no global toys"):
                sf._toy_inputs(null, scan)
            null.write_text(json.dumps({"kind": "null", "set": "xs1rc", "status": "converged"}))
            with self.assertRaisesRegex(ValueError, "not this null"):
                sf._toy_inputs(null, scan)                       # the scan names another null record
            h = hashlib.sha256(null.read_bytes()).hexdigest()
            scan.write_text(json.dumps({"kind": "scan", "templates": "centre:bb-einasto", "variant": "nominal",
                                        "set": "xs1rc", "status": "done", "null_record_sha256": h}))
            with self.assertRaisesRegex(ValueError, "not this null"):
                sf._toy_inputs(null, scan)
            scan.write_text(json.dumps({"kind": "scan", "templates": "bb-nfw", "variant": "nominal", "set": "xs1rc",
                                        "status": "not-computed", "null_record_sha256": h}))
            with self.assertRaisesRegex(ValueError, "no global toys"):
                sf._toy_inputs(null, scan)

    def _campaign(self, root):
        camp = Path(root) / "out" / "p2" / "campaigns" / "p2-slimdm-xs1-toys"
        work = camp / "outputs" / "c0000" / "crflux-20261204T000000-1" / "work"
        work.mkdir(parents=True)
        (camp / "manifest.json").write_text("{}")
        (camp / "toy-inputs").mkdir()
        return camp, work

    def test_toy_campaign_inputs_from_the_job_directory(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            camp, work = self._campaign(d)
            with self.assertRaisesRegex(ValueError, "missing"):
                sf.toy_campaign_inputs(work)
            (camp / "toy-inputs" / "null.json").write_text("{}")
            (camp / "toy-inputs" / "scan.json").write_text("{}")
            got = sf.toy_campaign_inputs(work)
            self.assertEqual(got, (camp.resolve(), (camp / "toy-inputs" / "null.json").resolve(),
                                   (camp / "toy-inputs" / "scan.json").resolve(), (Path(d) / "out").resolve()))
            with self.assertRaisesRegex(ValueError, "not inside"):
                sf.toy_campaign_inputs(Path(d))
            (camp / "manifest.json").unlink()
            with self.assertRaisesRegex(ValueError, "not inside"):
                sf.toy_campaign_inputs(work)

    def test_toys_from_campaign_refuses_paths_and_checks_pins(self):
        import contextlib
        import io
        import json
        import os
        import tempfile
        base = ["toys", "--null-sha256", "0" * 64, "--scan-sha256", "0" * 64, "--seed", "2026120521",
                "--n-planned", "7500", "--start", "0", "--stop", "1"]
        old_cwd, old_env = os.getcwd(), os.environ.get("CRFLUX_OUT")
        try:
            with tempfile.TemporaryDirectory() as d:
                camp, work = self._campaign(d)
                (camp / "toy-inputs" / "null.json").write_text("{}")
                (camp / "toy-inputs" / "scan.json").write_text("{}")
                os.chdir(work)
                for extra in (["--null", "x.json"], ["--scan", "x.json"], ["--crflux-out", d], ["--block-out", "b"]):
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        self.assertEqual(sf.main(base + ["--from-campaign"] + extra), 2)
                    self.assertIn("refused", json.loads(buf.getvalue())["error"])
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    self.assertEqual(sf.main(base), 2)
                self.assertIn("--from-campaign", json.loads(buf.getvalue())["error"])
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    self.assertEqual(sf.main(base + ["--from-campaign"]), 2)
                err = json.loads(buf.getvalue())["error"]
                self.assertIn("toy-inputs/null.json", err)
                self.assertIn("pinned", err)
                self.assertEqual(os.environ["CRFLUX_OUT"], str((Path(d) / "out").resolve()))
                self.assertEqual(sorted(p.name for p in work.iterdir()), [])   # nothing written: stdout only
        finally:
            os.chdir(old_cwd)
            if old_env is None:
                os.environ.pop("CRFLUX_OUT", None)
            else:
                os.environ["CRFLUX_OUT"] = old_env


    # escalation 102 (VALIDATION 829ba642d): anchored global toys
    def test_anchored_toy_stat_picks_nearest_covering_anchor_and_counts_uncovered(self):
        from types import SimpleNamespace as NS

        class Emu:
            def __init__(self, c):
                self.c = c

            def zs_distance(self, t):
                return abs(float(t[0]) - self.c)

        class Lik:
            def __init__(self, th, chi2, null=None):
                self.th, self.chi2, self.null = th, chi2, null

            def with_data(self, y, aux=None):
                return self

            def fit(self, start, attempt=0, bounds=None, s_fixed=None):
                if s_fixed == 0.0 and self.null is not None:
                    return {"converged": True, "theta": self.null[0], "chi2": self.null[1]}
                return {"converged": True, "theta": self.th, "chi2": self.chi2}
        th = lambda x: [x, 0, 0, 0, 0, 0.5, 0.0]  # noqa: E731
        inp = {"f": NS(emu=Emu(0.0), n_src=5), "masses": [10.0, 20.0],
               "base": {10.0: Lik(th(0.1), 99.0, null=(th(0.0), 100.0)), 20.0: Lik(th(1.5), 90.0)},
               "alik": {("a1", 10.0): Lik(th(2.0), 95.0), ("a2", 10.0): Lik(th(2.2), 97.0),
                        ("a1", 20.0): Lik(th(3.0), 80.0)},
               "anchors": {"a1": Emu(1.5), "a2": Emu(2.0)}, "racc": {"a1": 0.6, "a2": 0.6}, "r_acc_0": 1.0,
               "scope": {10.0: ["a1", "a2"], 20.0: ["a1"]}}
        ctx = {"mu0": np.zeros(3), "ref": NS(chol=np.eye(3)), "theta_null": th(0.0), "on_face": lambda t: False}
        r = sf._anchored_toy_stat(inp, ctx, np.zeros(3), None, None)
        # mass 10: a1 (d 0.5) and a2 (d 0.2) cover, a2 is nearest -> q 3; mass 20: a1 does not cover (d 1.5), the base
        # does not either (d 1.5 > 1): base statistic kept (q 10), one uncovered hypothesis, the toy is a face toy
        self.assertEqual(r, (10.0, 20.0, True, 1, 1))
        inp["base"][20.0] = Lik(th(0.5), 90.0)                   # now inside r_acc_0
        self.assertEqual(sf._anchored_toy_stat(inp, ctx, np.zeros(3), None, None), (10.0, 20.0, False, 0, 1))
        inp["base"][10.0] = Lik(th(0.1), 99.0, null=(th(1.2), 100.0))   # the s = 0 fit beyond r_acc_0
        self.assertEqual(sf._anchored_toy_stat(inp, ctx, np.zeros(3), None, None)[2:4], (True, 1))

    def test_anchored_toy_inputs_refused_before_any_fit(self):
        import hashlib
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            inp = Path(d)
            with self.assertRaisesRegex(ValueError, "missing"):
                sf.anchored_toy_inputs(inp, "0" * 64)
            (inp / "null.json").write_text("{}")
            man = {"format": sf.ANCHORED_MANIFEST_FORMAT, "files": {"null.json": "0" * 64}}
            (inp / "manifest.json").write_text(json.dumps(man))
            with self.assertRaisesRegex(ValueError, "pinned"):
                sf.anchored_toy_inputs(inp, "0" * 64)
            h = hashlib.sha256((inp / "manifest.json").read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "sha256 differs from the manifest"):
                sf.anchored_toy_inputs(inp, h)
            (inp / "extra.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "the manifest lists"):
                sf.anchored_toy_inputs(inp, h)

    def test_observed_rows_need_only_s_hat_covered(self):
        # escalation 104: a row with q0 (s_hat covered) but its limit not computed (s_up uncovered) still counts
        ok = {"mass_gev": 10.0, "status": "ok", "q0": 1.0, "theta_best": [0.0]}
        sup = {"mass_gev": 20.0, "status": "not computed", "reason": "uncovered s_up", "q0": 4.0, "theta_best": [0.0]}
        shat = {"mass_gev": 20.0, "status": "not computed", "reason": "uncovered s_hat,s_up"}
        self.assertEqual(sf.observed_bbnfw_rows([ok, sup], [10.0, 20.0]), [ok, sup])
        with self.assertRaisesRegex(ValueError, "s_hat not covered at \\[20.0\\]"):
            sf.observed_bbnfw_rows([ok, shat], [10.0, 20.0])
        with self.assertRaisesRegex(ValueError, "mass grid"):
            sf.observed_bbnfw_rows([ok], [10.0, 20.0])

    def test_anchored_toys_cli_refuses_paths(self):
        import contextlib
        import io
        import json
        import os
        import tempfile
        base = ["anchored-toys", "--manifest-sha256", "0" * 64, "--seed", "2026120521", "--n-planned", "7500",
                "--start", "0", "--stop", "1"]
        old_cwd, old_env = os.getcwd(), os.environ.get("CRFLUX_OUT")
        try:
            with tempfile.TemporaryDirectory() as d:
                camp, work = self._campaign(d)
                os.chdir(work)
                for extra, msg in ((["--from-campaign", "--inputs", d], "refused"), ([], "--from-campaign"),
                                   (["--from-campaign"], "manifest.json: missing")):
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        self.assertEqual(sf.main(base + extra), 2)
                    self.assertIn(msg, json.loads(buf.getvalue())["error"])
                self.assertEqual(os.environ["CRFLUX_OUT"], str((Path(d) / "out").resolve()))
                self.assertEqual(sorted(p.name for p in work.iterdir()), [])
        finally:
            os.chdir(old_cwd)
            if old_env is None:
                os.environ.pop("CRFLUX_OUT", None)
            else:
                os.environ["CRFLUX_OUT"] = old_env

if __name__ == "__main__":
    unittest.main()

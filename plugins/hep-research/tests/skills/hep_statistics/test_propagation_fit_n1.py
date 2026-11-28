"""propagation_fit.py spline-lis, cr-flux-fits plan r15 work package N1 (P16): the shared LIS as a natural cubic
spline in ln R with fit-side force-field modulation, and the Voyager 1 records as unmodulated datasets.

Checked here (offline, small configurations; the n >= 1000 closure toys run as a campaign of
tests/adapters/fixtures/cr_propagation/n1/n1_closure.py):
- the in-process force field equals solar_modulation_force_field.force_field, and the kinematics equal
  core/kinematics/relativistic.py;
- an unmodulated dataset is compared with the LIS itself, and a modulated one with phi applied per nucleus;
- a SYNTHETIC Asimov closure returns the truth; toy seeds do not depend on the chunking;
- refusals: an uncorrelated-or-not choice missing for a component (exit 3, never assumed), a LIS needed outside its
  knots (lis-range, never extrapolated), a provider LIS form (Gate F), a dataset with both a period and unmodulated;
- no file-system call inside a fit (escalation 28);
- the driver's summary rules (N1-1, N1-2) on constructed toy rows.
The datasets are the shipped AMS-02 and Voyager 1 records, used only through their bins and relative uncertainties
(closure, status synthetic) or as a unit check."""
import builtins
import copy
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "propagation_fit.py"
DRIVER = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "n1" / "n1_closure.py"
DATASET_DIR = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-measurement" / "scripts"))
sys.path.insert(0, str(DRIVER.parent))

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False
# the AMS-02 profile (its records give the bins) is absent in check_ams_optional.py's copy
HAVE_AMS = (DATASET_DIR.parent / "profile.json").is_file()
NEEDS_AMS = unittest.skipUnless(HAVE_AMS, "the AMS-02 profile is not in this copy")

KNOTS = [0.07, 0.2, 0.6, 1.8, 5.0, 15.0, 40.0, 120.0]


def truth_y(knots, norm=1e4, r0=1.0):
    return [math.log(norm) - 2.8 * math.log(r) + 1.5 * math.log(r * r / (r * r + r0 * r0)) for r in knots]


def small_config(anchor=True, closure=True, n=2):
    y = truth_y(KNOTS)
    truth = {f"lis_p_knot_{k}": v for k, v in enumerate(y)}
    truth.update({"phi_p1_gv": 0.5, "phi_p2_gv": 0.8})
    datasets = [{"name": f"ams_p_{p}", "measurement": str(DATASET_DIR / "proton-flux-2021-review.json"), "species": "p",
                 "period": p, "range": [1.0, 60.0],
                 "covariance": {"statistical": "uncorrelated", "acceptance": "uncorrelated",
                                "unfolding": "uncorrelated", "rigidity_scale": "uncorrelated"}} for p in ("p1", "p2")]
    if anchor:
        datasets += [{"name": f"voyager_p_seg{g}", "measurement": str(DATASET_DIR / "voyager1-proton-lis-2016.json"),
                      "payload_path": ["ams02:segments", g, "data"], "species": "p", "unmodulated": True,
                      "covariance": {"statistical_and_point_to_point": "uncorrelated",
                                     "absolute_intensity": "fully-correlated"}} for g in range(3)]
    cfg = {"status": "synthetic", "lis": {"form": "spline", "species": {"p": {"z": 1, "a": 1, "knots_gv": KNOTS}}},
           "datasets": datasets, "modulation": {"bounds": {"phi_p1_gv": [0.05, 2.0], "phi_p2_gv": [0.05, 2.0]}},
           "optimizer": {"max_evaluations": 4000}}
    if closure:
        cfg["closure"] = {"truth": truth, "n": n, "seed": 7, "first": 0}
    return cfg, truth


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class PhysicsTests(unittest.TestCase):
    def setUp(self):
        import propagation_fit as fit_tool
        self.fit_tool = fit_tool

    def test_force_field_equals_the_plugin_tool(self):
        import solar_modulation_force_field as ff
        for z, a in ((1, 1), (2, 4)):
            sp = self.fit_tool.SplineLIS("x", z, a, KNOTS)
            y = truth_y(KNOTS)
            spline = sp.spline(y)
            for r in (1.0, 3.3, 20.0):
                for phi in (0.3, 0.9):
                    got = float(sp.toa_flux_r(y, np.array([r]), phi)[0])
                    want = ff.force_field(r, "rigidity", sp.mass, z, phi, "modulate",
                                          lis=lambda x: float(np.exp(spline(math.log(x)))), mass_number=a)["flux_toa"]
                    self.assertAlmostEqual(got / want, 1.0, places=10, msg=(z, a, r, phi))

    def test_kinematics_equal_core(self):
        from core.kinematics.relativistic import Species, convert
        sp = self.fit_tool.SplineLIS("he", 2, 4, KNOTS)
        s = Species(Z=2, A=4, mass=sp.mass)
        for r in (0.3, 2.0, 50.0):
            ek = float(sp.kinetic_energy_from_rigidity(np.array([r]))[0])
            self.assertAlmostEqual(ek / convert(r, "rigidity", "kinetic_energy", s), 1.0, places=12)
            self.assertAlmostEqual(float(sp.rigidity_from_kinetic_energy(np.array([ek]))[0]) / r, 1.0, places=12)
        ekn = 0.25
        self.assertAlmostEqual(float(sp.kinetic_energy_from_axis(np.array([ekn]), "kinetic_energy_per_nucleon")[0]),
                               convert(ekn, "kinetic_energy_per_nucleon", "kinetic_energy", s), places=12)

    @NEEDS_AMS
    def test_unmodulated_dataset_is_the_lis_and_units_are_converted(self):
        cfg, truth = small_config()
        m = self.fit_tool.SplineModel(cfg, Path("."))
        v = next(d for d in m.datasets if d.name == "voyager_p_seg0")
        self.assertTrue(v.unmodulated)
        self.assertEqual(v.unit_factor, 1e-3)               # MeV and per MeV
        sp = m.lis["p"]
        pred = v.predict(sp, [truth[n] for n in sp.names], 0.0)
        # reference: the bin average over E (GeV) of the LIS per GeV, J_E = J_R / beta (dR/dE = 1 / (Z beta)),
        # by adaptive quadrature, then per MeV
        from scipy.integrate import quad
        y = [truth[n] for n in sp.names]

        def j_e(e):
            r = float(sp.rigidity_from_kinetic_energy(np.array([e]))[0])
            beta = math.sqrt(e * (e + 2 * sp.mass)) / (e + sp.mass)
            return float(np.exp(sp.ln_flux(y, np.log([r]))[0])) / beta
        for i in range(v.y.size):
            a_, b_ = v.lo[i] * 1e-3, v.hi[i] * 1e-3
            ref = quad(j_e, a_, b_, epsrel=1e-12)[0] / (b_ - a_) * 1e-3
            self.assertAlmostEqual(pred[i] / ref, 1.0, places=6, msg=i)   # 8 Gauss-Legendre nodes in ln R

    @NEEDS_AMS
    def test_modulation_lowers_the_flux(self):
        cfg, truth = small_config()
        m = self.fit_tool.SplineModel(cfg, Path("."))
        d = m.datasets[0]
        sp = m.lis["p"]
        y = [truth[n] for n in sp.names]
        self.assertTrue(np.all(d.predict(sp, y, 0.8) < d.predict(sp, y, 0.0)))

    @NEEDS_AMS
    def test_asimov_closure_returns_the_truth(self):
        cfg, truth = small_config(n=1)
        res = self.fit_tool.run_spline_lis(cfg, Path("."))
        a = res["closure"]["asimov"]
        self.assertTrue(a["converged"])
        self.assertLess(a["chi2"], 1e-8)
        for n, x in zip(res["parameters"], a["x"]):
            self.assertAlmostEqual(x, truth[n], places=5, msg=n)
        self.assertIn("synthetic", res["labels"])

    @NEEDS_AMS
    def test_toy_seeds_do_not_depend_on_chunking(self):
        cfg, _ = small_config(n=2)
        whole = self.fit_tool.run_spline_lis(cfg, Path("."))["closure"]["toys"]
        cfg2 = copy.deepcopy(cfg)
        cfg2["closure"].update({"first": 1, "n": 1})
        part = self.fit_tool.run_spline_lis(cfg2, Path("."))["closure"]["toys"]
        self.assertEqual(part[0]["seed"], whole[1]["seed"])
        self.assertEqual(part[0]["x"], whole[1]["x"])

    @NEEDS_AMS
    def test_element_datasets_carry_the_single_nuclide_label(self):
        """N1 review F3: Voyager H (protons and deuterium) fitted with a 1H LIS is labelled; AMS protons are not."""
        cfg, _ = small_config(n=1)
        res = self.fit_tool.run_spline_lis(cfg, Path("."))
        self.assertIn("single-nuclide-approximation", res["labels"])
        self.assertEqual({a["dataset"] for a in res["approximations"]},
                         {"voyager_p_seg0", "voyager_p_seg1", "voyager_p_seg2"})
        self.assertEqual(res["approximations"][0]["record_species"], ["hydrogen"])
        cfg, _ = small_config(anchor=False, n=1)
        res = self.fit_tool.run_spline_lis(cfg, Path("."))
        self.assertNotIn("single-nuclide-approximation", res["labels"])
        self.assertEqual(res["approximations"], [])
        m = self.fit_tool.SplineModel(small_config()[0], Path("."))
        self.assertTrue(all(self.fit_tool.SPLINE_SINGLE_NUCLIDE_SPECIES.match(n) for n in ("proton", "4He", "helium-4")))
        self.assertFalse(self.fit_tool.SPLINE_SINGLE_NUCLIDE_SPECIES.match("helium"))
        self.assertEqual([d.element for d in m.datasets][:2], [[], []])

    @NEEDS_AMS
    def test_no_file_system_call_inside_a_fit(self):
        cfg, truth = small_config(n=1)
        m = self.fit_tool.SplineModel(cfg, Path("."))
        mu = m.predict(truth)
        chol = np.linalg.cholesky(m.covariance(mu))
        calls = []
        real_stat = os.stat

        def stat(*a, **k):
            calls.append(a)
            return real_stat(*a, **k)

        def opener(*a, **k):
            raise AssertionError(f"open inside a fit: {a}")
        with mock.patch.object(os, "stat", stat), mock.patch.object(builtins, "open", opener):
            fit = self.fit_tool.spline_fit(m, mu * 1.001, chol, truth, {})
        self.assertTrue(fit["converged"])
        self.assertEqual(calls, [])


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
@NEEDS_AMS
class RefusalTests(unittest.TestCase):
    def run_cli(self, cfg):
        with tempfile.TemporaryDirectory() as work_dir:
            p = Path(work_dir) / "cfg.json"
            p.write_text(json.dumps(cfg))
            r = subprocess.run([sys.executable, str(SCRIPT), "spline-lis", "--input", str(p)], capture_output=True,
                               text=True, timeout=600)
        return r.returncode, json.loads(r.stdout)

    def test_missing_correlation_is_incomplete(self):
        cfg, _ = small_config()
        del cfg["datasets"][-1]["covariance"]["absolute_intensity"]
        code, out = self.run_cli(cfg)
        self.assertEqual((code, out["status"]), (3, "incomplete"))

    def test_unknown_correlation_word_is_refused(self):
        cfg, _ = small_config()
        cfg["datasets"][-1]["covariance"]["absolute_intensity"] = "unknown"
        self.assertEqual(self.run_cli(cfg)[0], 2)

    def test_lis_outside_its_knots_is_refused(self):
        cfg, _ = small_config(closure=False)
        cfg["status"] = None                     # observed records: period labels must be time labels (G3)
        for d, p in zip(cfg["datasets"], ("2012", "2013")):
            d["name"], d["period"] = f"ams_p_{p}", p
        cfg["modulation"]["bounds"] = {"phi_2012_gv": [0.05, 2.0], "phi_2013_gv": [0.05, 2.0]}
        cfg["lis"]["species"]["p"]["knots_gv"] = [0.5, 1.0, 5.0, 20.0, 120.0]    # Voyager needs R < 0.5 GV
        cfg["optimizer"]["start"] = {f"lis_p_knot_{k}": v for k, v in enumerate(truth_y([0.5, 1.0, 5.0, 20.0, 120.0]))}
        cfg["optimizer"]["start"].update({"phi_2012_gv": 0.5, "phi_2013_gv": 0.8})
        code, out = self.run_cli(cfg)
        self.assertEqual(code, 1)
        self.assertEqual(out["fit"]["reason"], "lis-range")

    def test_provider_lis_form_is_refused(self):
        cfg, _ = small_config()
        cfg["lis"]["form"] = "provider"
        self.assertEqual(self.run_cli(cfg)[0], 2)

    def test_period_and_unmodulated_together_are_refused(self):
        cfg, _ = small_config()
        cfg["datasets"][-1]["period"] = "p1"
        self.assertEqual(self.run_cli(cfg)[0], 2)

    def test_synthetic_needs_closure_and_closure_needs_synthetic(self):
        cfg, _ = small_config(closure=False)
        self.assertEqual(self.run_cli(cfg)[0], 2)
        cfg, _ = small_config()
        cfg["status"] = None
        self.assertEqual(self.run_cli(cfg)[0], 2)

    def test_phi_bounds_are_required(self):
        cfg, _ = small_config()
        del cfg["modulation"]["bounds"]["phi_p2_gv"]
        self.assertEqual(self.run_cli(cfg)[0], 2)

    def test_closure_fixes_only_at_the_truth(self):
        cfg, truth = small_config()
        cfg["fixed"] = {"lis_p_knot_0": truth["lis_p_knot_0"] + 0.1}
        self.assertEqual(self.run_cli(cfg)[0], 2)


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class DriverTests(unittest.TestCase):
    def setUp(self):
        import n1_closure
        self.closure = n1_closure

    @NEEDS_AMS
    def test_configs_cover_the_card(self):
        with tempfile.TemporaryDirectory() as work_dir:
            self.closure.main(["configs", "--plugin-root", str(PLUGIN), "--out", work_dir])
            sets = json.loads((Path(work_dir) / "sets.json").read_text())
            self.assertEqual(sets["sets"], self.closure.set_names())
            self.assertGreaterEqual(len(self.closure.KNOT_COUNTS), 2)       # N1-3
            for name in sets["sets"]:
                cfg = json.loads((Path(work_dir) / f"{name}.json").read_text())
                self.assertGreaterEqual(cfg["closure"]["n"], 1000)    # N1-1, N1-2
                vg = [d for d in cfg["datasets"] if d.get("unmodulated")]
                self.assertEqual(bool(vg), "noanchor" not in name)
                self.assertEqual(bool(cfg["fixed"]), "noanchor" in name)   # P16 convention only without the anchor

    def test_a_chunk_never_spans_two_sets(self):
        with self.assertRaises(SystemExit):
            self.closure.main(["chunk", "--start", "990", "--stop", "1010", "--seed", "1", "--out", "/nonexistent/out.json"])

    def test_set_order_matches_the_chunk_mapping(self):
        self.assertEqual(self.closure.set_names(), [f"knots{self.closure.KNOT_COUNTS[k // 2]}-{'anchor' if k % 2 == 0 else 'noanchor'}"
                                               for k in range(2 * len(self.closure.KNOT_COUNTS))])

    def fake(self, name, names, truth, rng, n, corr_rho):
        toys = []
        cov = np.eye(len(names))
        cov[0, -1] = cov[-1, 0] = corr_rho
        for i in range(n):
            z = rng.multivariate_normal(np.zeros(len(names)), cov)
            toys.append({"index": i, "converged": True, "x": [truth[k] + 0.1 * z[j] for j, k in enumerate(names)],
                         "sigma": [0.1] * len(names)})
        return {"set": name, "parameters": names, "closure": {"truth": truth, "toys": toys}}

    def test_summary_rules(self):
        rng = np.random.default_rng(3)
        names = ["lis_p_knot_0", "lis_p_knot_1", "phi_p1_gv"]
        truth = {n: 0.0 for n in names}
        res = self.closure.summarize([self.fake("knots8-anchor", names, truth, rng, 1000, 0.5),
                                 self.fake("knots8-noanchor", names, truth, rng, 1000, 0.95)], {})
        v = res["verdict"]["knots8"]
        self.assertTrue(all(v["N1-1"].values()), v)
        self.assertTrue(all(v["N1-2"].values()), v)
        a = res["sets"]["knots8-anchor"]
        self.assertAlmostEqual(a["max_abs_corr_phi_knot"], 0.5, delta=0.06)
        self.assertGreater(a["max_abs_corr_bootstrap_std"], 0)
        biased = self.fake("knots8-anchor", names, truth, rng, 1000, 0.95)
        biased["closure"]["truth"] = {n: 0.05 for n in names}          # estimates 0.5 sigma below the truth
        bad = self.closure.summarize([biased], {})
        self.assertFalse(bad["verdict"]["knots8"]["N1-1"]["bias"])
        self.assertNotIn("N1-2", bad["verdict"]["knots8"])       # N1-2 needs both toy sets


if __name__ == "__main__":
    unittest.main()

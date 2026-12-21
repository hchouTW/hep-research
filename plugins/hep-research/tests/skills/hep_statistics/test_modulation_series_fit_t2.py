"""modulation_series_fit.py, T2 parts (cr-flux-fits card T2): the charge-sign gate (T2-1), the three polarity families
and their Delta chi2 (T2-2), the parameter count and the refusal of one set per epoch (T2-5), the C90 ratio fit
(T2-4 tool side), the hysteresis diagnostic from a fit result only (T2-3), and the T2 campaign driver."""
import copy
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "modulation_series_fit.py"
DRIVER = PLUGIN / "examples" / "modulation-series-fit" / "t2_campaigns.py"
for p in (PLUGIN, SCRIPT.parent, PLUGIN / "skills" / "hep-measurement" / "scripts", DRIVER.parent):
    sys.path.insert(0, str(p))

try:
    import numpy as np
    import modulation_series_fit as tool
    import propagation_fit as pf_tool
    import solar_modulation_models as m1
except ImportError:  # pragma: no cover
    np = None

LENGTHS = str(PLUGIN / "skills" / "hep-statistics" / "assets" / "crflux-covariance" / "lengths.json")
AMS_DATA = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets"
S42 = AMS_DATA / "positron-to-electron-ratio-br-2018.json"
NEEDS_AMS = unittest.skipUnless(AMS_DATA.is_dir(), "the AMS-02 dataset records are absent (no-AMS run)")
EDGES = [1.0, 1.5, 2.2, 3.3, 5.0, 8.0, 13.0]
KNOTS = [0.3, 0.8, 2.0, 5.0, 12.0, 30.0]
FIRST, N_PER = 2440, 30          # rotations 2440-2469: 2012-02 to 2014-06, across the transition segment


def record(rel_stat, did, first=FIRST, n=N_PER, skip=(), edges=EDGES, module="m", variable="rigidity"):
    nb = len(edges) - 1
    per = []
    for k in range(n):
        br = first + k
        if br in skip:
            continue
        per.append({"period": f"br{br}", "bartels_rotation": br, "data": {
            "edges": edges, "values": [1.0] * nb, "unit": "m^-2 sr^-1 s^-1 GV^-1", "uncertainties": [
                {"name": "statistical", "kind": "statistical", "values": [rel_stat] * nb,
                 "ams02:time_class": "statistical (per period)"},
                {"name": "time_dependent", "kind": "systematic", "values": [0.003] * nb,
                 "ams02:time_class": "time-dependent"},
                {"name": "time_independent", "kind": "systematic", "values": [0.01] * nb,
                 "ams02:time_class": "time-independent"}]}})
    return {"status": ["unvalidated"], "extension": {
        "dataset_id": did, "source_evidence_ids": ["test:S1"], "test:method_module": {"module": module},
        "ams02:periods": per, "observable": {"quantity": "differential-flux", "species": [{"name": "proton"}],
                                             "variables": [{"name": variable, "unit": "GV", "edges": edges}]}}}


def ln_lis(r, norm):
    return math.log(norm) - 2.8 * math.log(r) + 1.5 * math.log(r * r / (r * r + 1.0))


POLARITY = {"era_a_polarity": "neg", "era_b_polarity": "pos", "switch_date": "2013-07-01",
            "transition": {"start": "2012-11-01", "end": "2014-04-01"}, "periods": "common",
            "source": "test: S42 t_rev and Sun et al. 2015 reversal months",
            "bounds": {"t_half_days": [-400.0, 400.0], "transition_days": [27.0, 2000.0], "ffsign_dphi": [-0.15, 1.0]}}
SHARED = {"segmented-transition": ["R0_mod_gv"], "two-era": ["R0_mod_gv"],
          "logistic": ["R0_mod_gv", "t_half_days", "transition_days"]}


class T2Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if np is None:
            raise unittest.SkipTest("NumPy/SciPy missing")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        for name, rec in (("p", record(0.004, "test:p")), ("pbar", record(0.03, "test:pbar"))):
            (cls.dir / f"{name}.json").write_text(json.dumps(rec))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def families_cfg(self, status="synthetic"):
        fixed = {"R0_mod_gv": 0.5}
        start = {"phi_gv": 0.6, "drift_gv": 0.2}
        for s, norm in (("p", 1e4), ("pbar", 2.0)):
            for k, r in enumerate(KNOTS):
                if k < 2:
                    fixed[f"lis_{s}_knot_{k}"] = ln_lis(r, norm)
                else:
                    start[f"lis_{s}_knot_{k}"] = ln_lis(r, norm) + 0.05
        return {"status": status,
                "lis": {"source": "spline", "species": {"p": {"z": 1, "a": 1, "knots_gv": KNOTS},
                                                        "pbar": {"z": 1, "a": 1, "knots_gv": KNOTS}}},
                "covariance": {"lengths": LENGTHS, "scale": 1, "tau_corr_days": [0, 27, 135]},
                "modulation": {"model": "cholis2016-per-period", "rigidity_side": "toa",
                               "bounds": {"phi_gv": [0.05, 2.0], "drift_gv": [0.0, 3.0], "R0_mod_gv": [0.1, 2.0]},
                               "polarity": copy.deepcopy(POLARITY)},
                "fixed": fixed, "start": start,
                "series": [{"name": "p", "measurement": str(self.dir / "p.json"), "species": "p", "range": [1, 13],
                            "charge_sign": "pos"},
                           {"name": "pbar", "measurement": str(self.dir / "pbar.json"), "species": "pbar",
                            "range": [1, 13], "charge_sign": "neg"}],
                "families": {"segmented-transition": {"shared": list(SHARED["segmented-transition"])},
                             "two-era": {"shared": list(SHARED["two-era"])},
                             "logistic": {"shared": list(SHARED["logistic"]),
                                          "start": {"t_half_days": 30.0, "transition_days": 300.0},
                                          "start_scan": {"t_half_days": [-300.0, -100.0, 100.0, 300.0]}}}}

    def model(self, family, cfg=None):
        fc, _ = tool._family_config(cfg or self.families_cfg(), family)
        return tool.SeriesModel(fc, self.dir), fc

    def truth(self, m, t_half=0.0, dt=400.0):
        tr = {}
        for s, norm in (("p", 1e4), ("pbar", 2.0)):
            for k, r in enumerate(KNOTS):
                tr[f"lis_{s}_knot_{k}"] = ln_lis(r, norm)
        tr.update(R0_mod_gv=0.5, t_half_days=t_half, transition_days=dt)
        for g, lab in enumerate(m.grid):
            tr[f"phi_{lab}_gv"] = 0.5 + 0.1 * math.sin(g / 3)
            for n in m.vnames[g]:
                if n and n.startswith("cholis_drift"):
                    tr[n] = 0.3
                elif n and n.startswith("ffsign"):
                    tr[n] = 0.05
        return {k: v for k, v in tr.items() if k in m.all_names}


class ChargeSignGate(T2Case):
    def gate_cfg(self, neg_record):
        path = self.dir / "neg_variant.json"
        path.write_text(json.dumps(neg_record))
        cfg = self.families_cfg()
        cfg["series"][1]["measurement"] = str(path)
        return cfg

    def test_pass_and_every_refusal(self):
        res = tool.run_gate(self.families_cfg(), self.dir)
        self.assertEqual(res["gate"]["status"], "pass")
        self.assertTrue(all(res["gate"]["pairs"][0]["checks"].values()))
        variants = {"edges": record(0.03, "t:n", edges=[1.0, 1.5, 2.2, 3.3, 5.0, 8.0, 14.0]),
                    "exposure": record(0.03, "t:n", module="other"),
                    "axis": record(0.03, "t:n", variable="rigidity-other")}
        for what, rec in variants.items():
            with self.subTest(what=what):
                cfg = self.gate_cfg(rec)
                if what == "axis":
                    with self.assertRaises(pf_tool.FitInputError):    # the series refuse a non-rigidity axis first
                        tool.run_gate(cfg, self.dir)
                    continue
                if what == "edges":
                    cfg["series"][1]["range"] = [1, 8]
                    cfg["series"][0]["range"] = [1, 8]
                    rec2 = record(0.03, "t:n", edges=[1.0, 1.5, 2.2, 3.3, 5.1, 8.0])
                    (self.dir / "neg_variant.json").write_text(json.dumps(rec2))
                with self.assertRaises(pf_tool.FitRefused) as cm:
                    tool.run_gate(cfg, self.dir)
                self.assertEqual(cm.exception.reason, "charge-sign-gate")
                self.assertIn(what, cm.exception.detail)

    def test_periods_must_match_unless_restricted_to_the_common_ones(self):
        cfg = self.gate_cfg(record(0.03, "t:n", skip=(2445,)))
        cfg["modulation"]["polarity"].pop("periods")
        with self.assertRaises(pf_tool.FitRefused) as cm:
            tool.run_gate(cfg, self.dir)
        self.assertIn("periods", cm.exception.detail)
        cfg["modulation"]["polarity"]["periods"] = "common"
        res = tool.run_gate(cfg, self.dir)
        self.assertEqual(res["gate"]["pairs"][0]["periods"], N_PER - 1)

    def test_one_sign_only_is_refused(self):
        cfg = self.families_cfg()
        cfg["series"][1]["charge_sign"] = "pos"
        with self.assertRaises(pf_tool.FitRefused):
            tool.run_gate(cfg, self.dir)

    def test_family_fit_records_the_gate(self):
        m, _ = self.model("two-era")
        self.assertEqual(m.charge_gate["status"], "pass")
        self.assertEqual(tool._header(m)["modulation"]["charge_sign_gate"]["status"], "pass")


class PolarityFamilies(T2Case):
    def test_epochs_follow_the_committed_dates(self):
        import datetime as dt
        sys.path.insert(0, str(PLUGIN / "skills" / "hep-theory" / "scripts"))
        import bartels_rotation as br
        for n in (1, 2426, 2463, 2575):                 # the tool's rotation dates equal hep-theory's script
            self.assertEqual(tool.rotation_bounds(n), br.bounds(n))
        self.assertEqual(str(tool.rotation_bounds(2426)[0]), "2011-05-15")
        for fam in tool.FAMILIES:
            m, _ = self.model(fam)
            for lab in m.grid:
                start, end = br.bounds(m.rotation[lab])
                mid = start + (end - start) / 2
                if fam == "segmented-transition":
                    want = "A" if mid < dt.date(2012, 11, 1) else ("B" if mid >= dt.date(2014, 4, 1) else "reversal")
                else:
                    want = "A" if mid < dt.date(2013, 7, 1) else "B"
                self.assertEqual(m.family.epoch[lab], want, (fam, lab))
        m, _ = self.model("segmented-transition")
        counts = m.family.describe()["periods_per_epoch"]
        self.assertTrue(all(counts[e] > 0 for e in ("A", "reversal", "B")), counts)

    def test_names_per_epoch(self):
        m, _ = self.model("segmented-transition")
        for g, lab in enumerate(m.grid):
            second = m.vnames[g, m.slots.index("drift_gv")]
            want = {"A": f"cholis_drift_{lab}_pos_gv", "B": f"cholis_drift_{lab}_neg_gv",
                    "reversal": f"ffsign_dphi_{lab}_neg_gv"}[m.family.epoch[lab]]
            self.assertEqual(second, want)
            self.assertEqual(m.vnames[g, m.slots.index("phi_gv")], f"phi_{lab}_gv")

    def test_phi_eff_against_m1(self):
        """The vectorized phi_eff equals M1's solve_phi per node, for each sign and each family."""
        for fam in tool.FAMILIES:
            m, _ = self.model(fam)
            tr = self.truth(m, t_half=40.0, dt=300.0)
            tr.update({n: 0.0 for n in m.nuisance_names})
            lis, glob, V, _ = m.unpack(tr)
            curves = m.source.evaluate(lis)
            for s in m.series:
                curve = curves[s.species]
                phi = m.phi_eff(s, curve, V, glob)
                for k in (0, len(s.periods) // 2, len(s.periods) - 1):
                    lab = s.periods[k]
                    g = m.grid.index(lab)
                    t = m.family.time[lab]
                    e = m.family.epoch[lab]
                    ph, sec = V[g, 0], V[g, 1]
                    if e == "reversal":
                        par = {"phi_gv": ph + (sec if s.charge_sign == "neg" else 0.0), "drift_gv": 0.0}
                    else:
                        w = float(m.family.weights(s.charge_sign, [t], glob)[0])
                        par = {"phi_gv": ph, "drift_gv": w * sec}
                    par["R0_mod_gv"] = 0.5
                    other = "neg" if s.charge_sign == "pos" else "pos"
                    for idx in [(0, 0), (2, 3), (5, 7)]:
                        r = s.nodes_r[idx]
                        ek = math.sqrt((r * curve.z) ** 2 + curve.mass ** 2) - curve.mass
                        inputs = {"charge_sign": s.charge_sign, "polarity": other, "rigidity_side": "toa"}
                        want = m1.solve_phi("cholis2016-per-period", par, ek, curve.mass, curve.z, inputs)[0]
                        self.assertAlmostEqual(phi[k][idx], want, places=12)

    def test_era_weights_put_the_drift_on_the_sign_opposite_to_the_polarity(self):
        m, _ = self.model("two-era")
        # era A: A < 0, positive particles drift; era B: A > 0, negative particles drift (Cholis H(-qA))
        self.assertEqual(list(m.family.weights("pos", [-100.0, 100.0], {})), [1.0, 0.0])
        self.assertEqual(list(m.family.weights("neg", [-100.0, 100.0], {})), [0.0, 1.0])

    def test_logistic_weights_and_the_step_limit(self):
        m, _ = self.model("logistic")
        glob = {"t_half_days": 50.0, "transition_days": 830.0}
        t = np.array([50.0 - 415.0, 50.0, 50.0 + 415.0])
        wn = m.family.weights("neg", t, glob)
        wp = m.family.weights("pos", t, glob)
        np.testing.assert_allclose(wn + wp, 1.0)
        # Delta t is the 10%-90% time: L(t_half +- Delta t / 2) = 0.1, 0.9 with Delta_80 = 4.39 (2 ln 9 = 4.394)
        self.assertAlmostEqual(wn[0], 0.1, delta=5e-4)
        self.assertAlmostEqual(wn[1], 0.5, places=12)
        self.assertAlmostEqual(wn[2], 0.9, delta=5e-4)
        # Delta t -> 0: a step at t_half, i.e. two eras at a free switch (not the reference)
        two, _ = self.model("two-era")
        times = np.array([m.family.time[lab] for lab in m.grid])
        step = m.family.weights("neg", times, {"t_half_days": 0.0, "transition_days": 1e-3})
        np.testing.assert_array_equal(step, two.family.weights("neg", times, {}))

    def test_three_family_toy_fits_and_delta_chi2(self):
        m, fc = self.model("logistic")
        cfg = self.families_cfg()
        cfg["families"]["logistic"]["start"] = {"t_half_days": 30.0, "transition_days": 300.0}
        cfg["toys"] = {"generate": "logistic", "truth": self.truth(m), "tau_corr_days": 27, "n": 1, "seed": 5}
        out = tool.run_family_toys(cfg, self.dir)
        row = out["toys"][0]
        self.assertTrue(row["all_usable"], row["fits"])
        for fam in tool.FAMILIES:
            self.assertIn(row["fits"][fam]["reason"], tool.USABLE_REASONS)
        d = row["delta_chi2"]
        f = row["fits"]
        self.assertAlmostEqual(d["segmented-transition_minus_logistic"],
                               f["segmented-transition"]["m2lnl"] - f["logistic"]["m2lnl"])
        self.assertAlmostEqual(d["two-era_minus_logistic"], f["two-era"]["m2lnl"] - f["logistic"]["m2lnl"])
        self.assertGreater(d["two-era_minus_logistic"], 0)     # generated with a 400-day transition
        self.assertEqual(set(f["logistic"]["shared"]), {"t_half_days", "transition_days"})
        self.assertEqual(out["start_equals_truth"]["logistic"], [False] * 4)
        self.assertEqual(len(f["logistic"]["start_scan"]), 4)

    def test_drift_on_its_bound_does_not_stall_the_profiling(self):
        """Truth with no drift for the negative sign (era B, as expected for p-bar near solar minimum): the per-period
        drift amplitudes sit at their bound 0, and the fits still reach a usable minimum."""
        m, _ = self.model("two-era")
        tr = self.truth(m)
        for n in list(tr):
            if n.startswith("cholis_drift_") and n.endswith("_neg_gv"):
                tr[n] = 0.0
        cfg = self.families_cfg()
        cfg["toys"] = {"generate": "two-era", "truth": tr, "tau_corr_days": 0, "n": 1, "seed": 9}
        row = tool.run_family_toys(cfg, self.dir)["toys"][0]
        for fam in tool.FAMILIES:
            self.assertIn(row["fits"][fam]["reason"], tool.USABLE_REASONS, (fam, row["fits"][fam]))
            if row["fits"][fam]["reason"] == "at-bound":     # a constrained minimum: the free-coordinate EDM
                self.assertIn("edm_free_subspace", row["fits"][fam])
                self.assertLessEqual(row["fits"][fam]["edm_free_subspace"], row["fits"][fam]["edm"] + 1e-12)

    def test_calibration_sides(self):
        observed = {"delta_chi2": [{"tau_corr_days": 27, "segmented-transition_minus_logistic": 5.0,
                                    "segmented-transition_minus_two-era": 1.0, "two-era_minus_logistic": 2.0}]}

        def doc(gen, vals):
            return {"tau_corr_days": 27, "generate": gen, "toys": [
                {"all_usable": True, "delta_chi2": {"segmented-transition_minus_logistic": v,
                                                    "segmented-transition_minus_two-era": v,
                                                    "two-era_minus_logistic": abs(v)}} for v in vals]}
        vals = [-3.0, -1.0, 0.5, 2.5, 6.0]
        cal = tool.calibrate_families(observed, [doc("segmented-transition", vals), doc("logistic", vals),
                                                 doc("two-era", vals)])["calibration"][0]["calibration"]
        ref = cal["segmented-transition"]["p_values"]["segmented-transition_minus_logistic"]
        self.assertAlmostEqual(ref["p"], 1 / 5)     # P(D >= 5) under the reference
        alt = cal["logistic"]["p_values"]["segmented-transition_minus_logistic"]
        self.assertAlmostEqual(alt["p"], 4 / 5)     # P(D <= 5) under the logistic
        nest = cal["two-era"]["p_values"]["two-era_minus_logistic"]
        self.assertAlmostEqual(nest["p"], 3 / 5)    # |v| >= 2: 3, 2.5, 6
        self.assertIn("chernoff_reference_p", nest)
        self.assertIsNone(cal["two-era"]["calibrated"])             # no rule given: not judged

    def test_failed_toy_rule_withholds_p_values(self):
        """The committed failed-toy rule (T1's, relative to the pilot): mu = n (f + 1) / (n_pilot + 2); a set with
        more failures than the 99.9% Poisson quantile of mu is not calibrated, with null p-values and a partial
        status; a set at the threshold keeps its p-values unchanged, with the bracket and "< 1/n" beside them."""
        from scipy import stats
        observed = {"delta_chi2": [{"tau_corr_days": 27, "segmented-transition_minus_logistic": 5.0,
                                    "segmented-transition_minus_two-era": 100.0, "two-era_minus_logistic": 2.0}]}
        rule = tool.failed_toy_pilot({"toys": [{"all_usable": True}] * 10})
        self.assertEqual(rule, {"pilot_failures": 0, "pilot_toys": 10})
        thr = int(stats.poisson.ppf(0.999, 300 / 12))
        self.assertEqual(thr, 42)                                     # the supplement's committed threshold

        def doc(gen, n_failed):
            vals = [float(v) for v in np.linspace(-10, 10, 300 - n_failed)]
            toys = [{"all_usable": True, "delta_chi2": {"segmented-transition_minus_logistic": v,
                                                        "segmented-transition_minus_two-era": v,
                                                        "two-era_minus_logistic": v}} for v in vals]
            toys += [{"all_usable": False, "delta_chi2": {}}] * n_failed
            return {"tau_corr_days": 27, "generate": gen, "toys": toys}
        docs = [doc("segmented-transition", thr), doc("logistic", thr + 1), doc("two-era", 0)]
        out = tool.calibrate_families(observed, docs, rule)
        free = tool.calibrate_families(observed, docs)                # the same p-values without the rule
        self.assertEqual(out["status"], "partial")
        self.assertEqual(out["uncalibrated_sets"], [{"tau_corr_days": 27, "generate": "logistic",
                                                     "failures": thr + 1, "threshold": thr}])
        cal = out["calibration"][0]["calibration"]
        ref, alt, nest = cal["segmented-transition"], cal["logistic"], cal["two-era"]
        self.assertEqual(ref["failed_toy_rule"]["mu"], 25.0)
        self.assertTrue(ref["calibrated"] and ref["failed_toy_rule"]["judged"])
        self.assertFalse(alt["calibrated"] or alt["failed_toy_rule"]["judged"])
        self.assertIsNone(alt["p_values"]["segmented-transition_minus_logistic"]["p"])
        p = ref["p_values"]["segmented-transition_minus_logistic"]
        p0 = free["calibration"][0]["calibration"]["segmented-transition"]["p_values"][
            "segmented-transition_minus_logistic"]
        self.assertEqual(p["p"], p0["p"])
        self.assertAlmostEqual(p["p"], p["k"] / p["n_usable"])
        self.assertEqual(p["bracket"], [p["k"] / 300, (p["k"] + thr) / 300])
        self.assertAlmostEqual(p["mc_error"], math.sqrt(p["p"] * (1 - p["p"]) / p["n_usable"]))
        zero = ref["p_values"]["segmented-transition_minus_two-era"]    # D_obs = 100 above every toy: k = 0
        n_ok = 300 - thr
        self.assertEqual((zero["k"], zero["p_text"]), (0, f"< 1/{n_ok} (0 of {n_ok})"))
        self.assertEqual(zero["bracket"], [0.0, thr / 300])
        self.assertIsNone(zero["mc_error"])
        self.assertAlmostEqual(zero["upper_limit_95"], 1 - 0.05 ** (1 / n_ok))
        self.assertTrue(nest["calibrated"])
        self.assertEqual(tool.calibrate_families(observed, [docs[0], docs[2]], rule)["status"], "ok")


class ParameterCount(T2Case):
    """T2-5: periods x signs + listed shared parameters; per-epoch sets refused, also when declared shared."""

    def test_count(self):
        for fam in tool.FAMILIES:
            m, _ = self.model(fam)
            c = m.parameter_count
            self.assertEqual(c["per_period_parameters"], len(m.grid) * 2)
            self.assertEqual(c["total_modulation_parameters"], len(m.grid) * 2 + len(SHARED[fam]))
            self.assertEqual(c["shared_listed"], sorted(SHARED[fam]))
            self.assertEqual(c["fixed_shared"], ["R0_mod_gv"])

    def refuse(self, cfg, family, reason):
        fc, _ = tool._family_config(cfg, family)
        with self.assertRaises(pf_tool.FitRefused) as cm:
            tool.SeriesModel(fc, self.dir)
        self.assertEqual(cm.exception.reason, reason)

    def test_negative_fixtures(self):
        cfg = self.families_cfg()
        cfg["families"]["two-era"]["shared"] = ["R0_mod_gv", "phi_era_a_gv", "phi_era_b_gv"]
        self.refuse(cfg, "two-era", "per-epoch-parameters")          # per-epoch sets declared as shared
        cfg = self.families_cfg()
        cfg["families"]["two-era"]["shared"] = {"era_a": ["phi_gv"], "era_b": ["phi_gv"]}
        self.refuse(cfg, "two-era", "per-epoch-parameters")          # a per-epoch mapping
        cfg = self.families_cfg()
        cfg["families"]["two-era"]["shared"] = ["R0_mod_gv", "drift_reversal_gv"]
        self.refuse(cfg, "two-era", "per-epoch-parameters")
        cfg = self.families_cfg()
        cfg["modulation"]["polarity"]["per_epoch"] = True
        self.refuse(cfg, "two-era", "per-epoch-parameters")          # one parameter set per epoch
        cfg = self.families_cfg()
        cfg["families"]["logistic"]["shared"] = ["R0_mod_gv"]
        self.refuse(cfg, "logistic", "shared-parameters-mismatch")   # listed shared parameters not declared
        cfg = self.families_cfg()
        cfg["families"]["two-era"]["shared"] = None
        self.refuse(cfg, "two-era", "shared-not-declared")

    def test_a_period_with_one_sign_is_refused(self):
        (self.dir / "pbar_gap.json").write_text(json.dumps(record(0.03, "t:pbar", skip=(2450,))))
        cfg = self.families_cfg()
        cfg["series"][1]["measurement"] = str(self.dir / "pbar_gap.json")
        cfg["modulation"]["polarity"].pop("periods")
        self.refuse(cfg, "two-era", "parameter-count")

    def test_command_line_refusal_exit_1(self):
        cfg = self.families_cfg(status="unvalidated")
        cfg["families"]["two-era"]["shared"] = ["R0_mod_gv", "R0_mod_era_b_gv"]
        path = self.dir / "fam.json"
        path.write_text(json.dumps(cfg))
        proc = subprocess.run([sys.executable, str(SCRIPT), "families", "--input", str(path)], capture_output=True,
                              text=True, timeout=600)
        self.assertEqual(proc.returncode, 1, proc.stdout[-500:] + proc.stderr[-500:])
        self.assertEqual(json.loads(proc.stdout or "{}").get("reason"), "per-epoch-parameters",
                         proc.stdout[:300] + proc.stderr[-800:])

    def test_inputs_are_checked(self):
        cfg = self.families_cfg()
        cfg["modulation"]["polarity"]["switch_date"] = "2015-01-01"
        with self.assertRaises(pf_tool.FitInputError):
            self.model("two-era", cfg)
        cfg = self.families_cfg()
        cfg["modulation"]["polarity"]["source"] = ""
        with self.assertRaises(pf_tool.FitInputError):
            self.model("two-era", cfg)
        cfg = self.families_cfg()
        cfg["modulation"]["model"] = "force-field"
        with self.assertRaises(pf_tool.FitInputError):
            self.model("two-era", cfg)
        cfg = self.families_cfg()
        cfg["modulation"]["rigidity_side"] = "lis"
        cfg["modulation"]["polarity"]["bounds"]["drift"] = [-0.5, 3.0]
        with self.assertRaises(pf_tool.FitInputError):
            self.model("two-era", cfg)


@NEEDS_AMS
class C90Fit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if np is None:
            raise unittest.SkipTest("NumPy/SciPy missing")
        cls.table = tool.RatioData(json.loads(S42.read_text()))
        cls.truth = tool.c90_truth(cls.table, {"transition_days": 830, "tau_days": 580, "rho": -0.33,
                                              "c_at_1gev": 1.0, "e_zero_gev": 20.0, "r0_rotations": 20})

    def test_bins_and_axis(self):
        d = self.table.describe()
        self.assertEqual((d["bins"], d["bins_below_split"], d["bins_above_split"]), (32, 14, 18))   # C248
        self.assertEqual(d["rotations"], 79)
        self.assertEqual(d["axis"]["variable"], "energy")
        self.assertEqual(self.table.t_rev, "2013-07-01")

    def test_formula(self):
        # C90 Eq. (17): R0 [1 + C / (exp(-(t - t_half) / (dt / Delta_80)) + 1)]
        for t in (-500.0, 10.0, 900.0):
            want = 0.05 * (1 + 0.8 / (math.exp(-(t - 100.0) / (830.0 / 4.39)) + 1))
            self.assertAlmostEqual(float(tool.c90_ratio(t, 0.05, 0.8, 100.0, 830.0)), want, places=14)
        j = tool._c90_jac(np.array([123.0]), 0.05, 0.8, 100.0, 830.0)[0]
        for k, h in enumerate((1e-7, 1e-6, 1e-3, 1e-3)):
            p = [0.05, 0.8, 100.0, 830.0]
            q = list(p)
            q[k] += h
            p[k] -= h
            num = (tool.c90_ratio(123.0, *q) - tool.c90_ratio(123.0, *p)) / (2 * h)
            self.assertAlmostEqual(j[k], float(num), delta=1e-7 * max(1, abs(j[k])))

    def test_noise_free_truth_is_recovered(self):
        d = copy.copy(self.table)
        d.sigma = self.table.sigma * (self.truth["mean"] / self.table.y)
        f = tool.c90_fit(d, self.truth["mean"], {"transition_days": 600.0, "t_half_days": 0.0})
        self.assertTrue(f["converged"], f.get("reason"))
        # FUP4-BENCH: the maximum-likelihood Delta t returns the truth; the reported one is corrected for its
        # first-order bias (about -2.0 d here, test_c90_bias.py checks the value)
        self.assertAlmostEqual(f["stage1"]["transition_days_mle"], 830.0, delta=1e-3)
        self.assertAlmostEqual(f["stage1"]["transition_days"],
                               830.0 - f["stage1"]["transition_days_first_order_bias"], delta=1e-3)
        self.assertEqual(f["shared"]["values"][0], f["stage1"]["transition_days"])
        self.assertEqual(f["shared"]["transition_days_mle"], f["stage1"]["transition_days_mle"])
        self.assertAlmostEqual(f["stage2"]["tau_days"], 580.0, delta=1e-3)
        self.assertAlmostEqual(f["stage2"]["rho"], -0.33, delta=1e-6)
        tb = [self.truth["bins"][i] for i in self.truth["order"]]
        for b, tr in zip(f["bins"], tb):
            self.assertAlmostEqual(b["r0"], tr["r0"], delta=1e-9)
            self.assertAlmostEqual(b["c"], tr["c"], delta=1e-6)
            if b["stage"] == 3:
                self.assertGreaterEqual(b["sigma"]["c"], b["sigma_conditional"]["c"])
        self.assertLess(f["chi2_total"], 1e-10)
        C = tool.c90_covariance_of_pulls(f)
        self.assertEqual(C.shape, (78, 78))
        np.testing.assert_allclose(C, C.T, atol=1e-12)
        self.assertGreater(np.linalg.eigvalsh(C).min(), 0)

    def test_closure_toy_and_pulls(self):
        cfg = {"status": "synthetic", "measurement": str(S42), "n": 2, "first": 0, "seed": 3,
               "truth": {"transition_days": 830, "tau_days": 580, "rho": -0.33, "c_at_1gev": 1.0,
                         "e_zero_gev": 20.0, "r0_rotations": 20}}
        out = tool.run_c90_closure(cfg, PLUGIN)
        self.assertFalse(out["start_equals_truth"])
        self.assertEqual(len(out["pull_names"]), 78)
        for t in out["toys"]:
            self.assertTrue(t["converged"], t.get("reason"))
            self.assertEqual(len(t["pulls"]), 78)
            self.assertLess(abs(t["transition_days"] - 830) / t["transition_days_sigma"], 5)
        again = tool.run_c90_closure(dict(cfg, n=1, first=1), PLUGIN)
        self.assertEqual(again["toys"][0]["pulls"], out["toys"][1]["pulls"])    # a toy depends on (seed, index)
        with self.assertRaises(pf_tool.FitInputError):
            tool.run_c90_closure(dict(cfg, status="observed"), PLUGIN)

R4_GOLDEN = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "r4" / "c90_joint_golden.json"


# The golden values are exact on the host that wrote them (VALIDATION CRFLUX-R4), whose OpenBLAS ran its SkylakeX
# (AVX-512) kernels. Under other BLAS kernels (OpenBLAS Haswell or Zen, on CI runners without AVX-512) and on macOS
# (another libm and BLAS) the fits stop at a slightly different point inside the stopping rules (the closure toys' outer
# rule is profiled EDM <= 1e-5, about 4.5e-3 sigma), so the floats are compared to 1e-3 absolute plus 1e-6 relative on
# every platform (observed: 3.0e-8 absolute at most under the Zen kernels, 5.4e-9 on a pull on macOS, and noise-free
# chi2 and EDM of 0.0 against up to 3.3e-28); a change of the joint form moves these values by far more.
GOLDEN_REL, GOLDEN_ABS = 1e-6, 1e-3


# FUP4-BENCH (sci-fix C90-FIT-DT-FIRST-ORDER-BIAS) added the first-order bias correction of the reported joint-form
# Delta t. The golden file keeps the maximum-likelihood chain of cb4e833de; _as_mle maps a new output back to it
# (Delta t := transition_days_mle, the added keys removed), so everything else is still compared unchanged.
MLE_ADDED_KEYS = ("transition_days_mle", "transition_days_first_order_bias", "bias_correction")


def _as_mle(doc):
    if isinstance(doc, list):
        return [_as_mle(x) for x in doc]
    if not isinstance(doc, dict):
        return doc
    out = {k: _as_mle(v) for k, v in doc.items() if k not in MLE_ADDED_KEYS}
    if "transition_days_mle" in doc:
        if "transition_days" in doc:
            out["transition_days"] = doc["transition_days_mle"]
        if "values" in doc and "names" in doc and doc["names"][:1] == ["transition_days"]:
            out["values"] = [doc["transition_days_mle"]] + list(doc["values"][1:])
    return out


def _same(a, b, path="$"):
    """Equal structure and non-float values; floats equal within GOLDEN_REL relative or GOLDEN_ABS absolute."""
    if isinstance(a, float) or isinstance(b, float):
        if not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
            return f"{path}: {a!r} vs {b!r}"
        return None if a == b or abs(a - b) <= max(GOLDEN_REL * max(abs(a), abs(b)), GOLDEN_ABS) else f"{path}: {a!r} vs {b!r}"
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return f"{path}: keys {sorted(set(a) ^ set(b))}"
        for k in a:
            r = _same(a[k], b[k], f"{path}.{k}")
            if r:
                return r
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{path}: length {len(a)} vs {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            r = _same(x, y, f"{path}[{i}]")
            if r:
                return r
        return None
    return None if a == b else f"{path}: {a!r} vs {b!r}"


@NEEDS_AMS
class C90PerBin(unittest.TestCase):
    """R4 (escalation 53): the per-bin stage-1 option of the C90 fit, and the joint form left unchanged."""

    @classmethod
    def setUpClass(cls):
        if np is None:
            raise unittest.SkipTest("NumPy/SciPy missing")
        cls.golden = json.loads(R4_GOLDEN.read_text())
        cls.cfg = cls.golden["config"]
        cls.table = tool._c90_data(cls.cfg, PLUGIN)
        cls.truth = tool.c90_truth(cls.table, cls.cfg["truth"])
        cls.d = copy.copy(cls.table)
        cls.d.sigma = cls.table.sigma * (cls.truth["mean"] / cls.table.y)

    def test_joint_form_is_unchanged(self):
        # the outputs written at integration cb4e833de, before the option existed (no "stage1" key = joint)
        f = tool.c90_fit(self.d, self.truth["mean"], {"transition_days": 600.0, "t_half_days": 0.0})
        f.pop("linear_map")
        now = {"noise_free_fit": f, "closure": tool.run_c90_closure(dict(self.cfg), PLUGIN),
               "predict": tool.run_c90_predict(dict(self.cfg, n=1), PLUGIN)}
        for k, v in now.items():
            got = _as_mle(json.loads(json.dumps(pf_tool._jsonable(v), sort_keys=True)))
            self.assertIsNone(_same(got, self.golden[k], k))
        explicit = tool.c90_fit(self.d, self.truth["mean"], {"transition_days": 600.0, "t_half_days": 0.0},
                                stage1="joint")
        explicit.pop("linear_map")
        self.assertIsNone(_same(_as_mle(json.loads(json.dumps(pf_tool._jsonable(explicit), sort_keys=True))),
                                self.golden["noise_free_fit"]))
        # every joint-form Delta t that is reported is the maximum-likelihood one minus its first-order bias
        s1 = f["stage1"]
        self.assertEqual(s1["transition_days"], s1["transition_days_mle"] - s1["transition_days_first_order_bias"])
        for row in now["closure"]["toys"]:
            self.assertIn("transition_days_mle", row)
            self.assertNotEqual(row["transition_days"], row["transition_days_mle"])

    def test_per_bin_recovers_the_noise_free_truth(self):
        f = tool.c90_fit(self.d, self.truth["mean"], {"transition_days": 600.0, "t_half_days": 0.0},
                         stage1="per-bin")
        self.assertTrue(f["converged"], f.get("reason"))
        s1 = f["stage1"]
        self.assertEqual((s1["form"], s1["bins"], s1["bins_converged"]), ("per-bin", 14, 14))
        low = [b for b in f["bins"] if b["stage"] == 1]
        self.assertEqual(len(low), 14)
        for b in low:
            self.assertAlmostEqual(b["transition_days"], 830.0, delta=1e-3)
            self.assertEqual(b["ndf_bin"], 79 - 4)
        v = np.array([b["sigma"]["transition_days"] ** 2 for b in low])
        self.assertAlmostEqual(s1["transition_days"], 830.0, delta=1e-3)
        self.assertAlmostEqual(s1["transition_days_sigma"], float(np.sum(1 / v) ** -0.5), places=9)
        np.testing.assert_allclose(s1["constant_fit"]["weights"], (1 / v) / np.sum(1 / v), rtol=1e-12)
        self.assertLess(s1["constant_fit"]["chi2"], 1e-12)
        self.assertEqual(s1["constant_fit"]["ndf"], 13)
        self.assertAlmostEqual(f["stage2"]["tau_days"], 580.0, delta=1e-3)
        self.assertAlmostEqual(f["stage2"]["rho"], -0.33, delta=1e-6)
        self.assertAlmostEqual(f["shared"]["covariance"][0][0], s1["transition_days_sigma"] ** 2, places=6)
        self.assertLess(f["chi2_total"], 1e-10)
        for b in f["bins"]:
            if b["stage"] == 3:
                self.assertAlmostEqual(b["transition_days_fixed"], s1["transition_days"], places=9)
                self.assertGreaterEqual(b["sigma"]["c"], b["sigma_conditional"]["c"])
        C = tool.c90_covariance_of_pulls(f)
        self.assertEqual(C.shape, (78, 78))
        np.testing.assert_allclose(C, C.T, atol=1e-12)
        self.assertGreater(np.linalg.eigvalsh(C).min(), 0)

    def test_an_undetermined_bin_is_kept_with_its_weight(self):
        y = self.truth["mean"].copy()
        k = int(np.where(self.table.low)[0][0])
        y[:, k] = y[0, k]                     # no transition in one bin: its Delta t and t_half are undetermined
        f = tool.c90_fit(self.d, y, {"transition_days": 600.0, "t_half_days": 0.0}, stage1="per-bin")
        # on every BLAS kernel (0.77.0 known limit: under OpenBLAS Haswell, Zen this stopped with stage-1-not-converged)
        self.assertTrue(f["converged"], f.get("reason"))
        s1 = f["stage1"]
        self.assertEqual((s1["bins"], s1["bins_converged"], s1["bins_undetermined"]), (14, 14, 1))  # no bin dropped ...
        self.assertEqual(s1["constant_fit"]["weights"][0], 0.0)              # ... it enters with its own weight
        self.assertEqual(s1["constant_fit"]["ndf"], 12)
        self.assertAlmostEqual(s1["transition_days"], 830.0, delta=1e-3)
        self.assertEqual(f["stage2"]["ndf"], 11)
        self.assertAlmostEqual(f["stage2"]["tau_days"], 580.0, delta=1e-3)
        b = f["bins"][0]
        self.assertEqual((b["t_half_days"], b["transition_days"], b["ndf_bin"]), (0.0, 600.0, 77))   # held at starts
        self.assertEqual((b["sigma"]["t_half_days"], b["sigma"]["transition_days"]), (math.inf, math.inf))
        self.assertAlmostEqual(b["r0"], y[0, k], delta=1e-12)
        self.assertLess(abs(b["c"]), 1e-12)
        self.assertIn("undetermined", b["transition"])
        C = tool.c90_covariance_of_pulls(f)
        self.assertEqual(C[2, 2], math.inf)                          # the bin's t_half: no error
        keep = np.delete(np.arange(78), 2)
        self.assertTrue(np.all(np.isfinite(C[np.ix_(keep, keep)])))

    def test_a_bin_that_does_not_converge_stops_the_fit(self):
        saved = pf_tool.EDM_TOL_BASE
        try:
            pf_tool.EDM_TOL_BASE = -1.0       # no EDM passes: every bin's fit counts as not converged
            f = tool.c90_fit(self.d, self.truth["mean"], {"transition_days": 600.0}, stage1="per-bin")
        finally:
            pf_tool.EDM_TOL_BASE = saved
        self.assertFalse(f["converged"])
        self.assertEqual(f["reason"], "stage-1-not-converged")
        self.assertEqual(f["stage1"]["bins_converged"], 0)
        self.assertIsNone(f["stage1"]["transition_days"])
        self.assertNotIn("stage2", f)

    def test_option_in_the_configurations(self):
        with self.assertRaises(pf_tool.FitInputError):
            tool.c90_fit(self.d, self.truth["mean"], stage1="per-energy")
        with self.assertRaises(pf_tool.FitInputError):
            tool.run_c90_fit({"status": "synthetic", "measurement": self.cfg["measurement"], "stage1": "x"}, PLUGIN)
        out = tool.run_c90_closure(dict(self.cfg, n=2, stage1="per-bin"), PLUGIN)
        self.assertEqual(out["stage1"], "per-bin")
        for t in out["toys"]:
            self.assertTrue(t["converged"], t.get("reason"))
            self.assertEqual(len(t["transition_days_per_bin"]), 14)
            self.assertGreaterEqual(t["constant_fit_chi2"], 0.0)
            self.assertEqual(len(t["pulls"]), 78)
        again = tool.run_c90_closure(dict(self.cfg, n=1, first=1, stage1="per-bin"), PLUGIN)
        self.assertEqual(again["toys"][0]["pulls"], out["toys"][1]["pulls"])
        fit = tool.run_c90_fit({"status": "synthetic", "measurement": self.cfg["measurement"],
                                "stage1": "per-bin"}, PLUGIN)
        self.assertEqual(fit["stage1"], "per-bin")
        self.assertIn("stage 1 per bin", fit["procedure"])
        joint = tool.run_c90_fit({"status": "synthetic", "measurement": self.cfg["measurement"]}, PLUGIN)
        self.assertNotIn("stage1", joint)


class KsPassProbability(unittest.TestCase):
    """No AMS-02 record needed (outside the C90Fit class and its NEEDS_AMS marker)."""

    def test_ks_pass_probability(self):
        if np is None:
            self.skipTest("NumPy missing")
        r = tool.ks_pass_probability(np.eye(20), 300, 1)
        self.assertGreater(r["pass_probability"], 0.95)
        common = np.full((20, 20), 0.9) + 0.1 * np.eye(20)
        self.assertLess(tool.ks_pass_probability(common, 300, 1)["pass_probability"], 0.5)


class Hysteresis(unittest.TestCase):
    """Synthetic fit results only: no AMS-02 record, so no NEEDS_AMS marker."""

    def result(self, cov=True, y_names=None):
        n = 60
        names, rows = [], []
        for k in range(n):
            lab = f"br{2426 + k}"
            a = 2 * math.pi * k / n
            yn = (y_names or (lambda k, lab: f"cholis_drift_{lab}_pos_gv"))(k, lab)
            rows.append({"period": lab, "parameters": {
                "phi_gv": {"name": f"phi_{lab}_gv", "value": 1.0 + 0.5 * math.cos(a)},
                "drift_gv": {"name": yn, "value": 0.5 * math.sin(a)}}})
            names += [f"phi_{lab}_gv", yn]
        m = (np.eye(len(names)) * 1e-6).tolist() if cov else None
        return {"status_label": "synthetic", "fits": [{"status": "ok", "tau_corr_days": 0,
                                                       "covariance": {"names": names, "matrix": m},
                                                       "period_series": rows}]}

    def test_loop_area_from_the_result_only(self):
        if np is None:
            self.skipTest("NumPy missing")
        out = tool.run_hysteresis(self.result(), "phi_gv", "drift_gv", 1, 0, 50, 1)
        want = 0.5 * 60 * math.sin(2 * math.pi / 60) * 0.25    # the 60-gon on a circle of radius 0.5
        self.assertAlmostEqual(out["loop_area"], want, places=9)
        self.assertGreater(out["loop_area_sigma"], 0)
        self.assertIn("no refit", out["input"])
        smooth = tool.run_hysteresis(self.result(cov=False), "phi_gv", "drift_gv", 5, 0, 50, 1)
        self.assertIsNone(smooth["loop_area_sigma"])
        self.assertLess(smooth["loop_area"], out["loop_area"])
        bad = self.result()
        bad["fits"][0]["status"] = "not-converged"
        with self.assertRaises(pf_tool.FitRefused):
            tool.run_hysteresis(bad, "phi_gv", "drift_gv", 1, 0, 50, 1)

    def test_a_loop_across_epochs_is_refused_or_segmented(self):
        """In a polarity-family fit the drift_gv slot is the positive-sign drift in era A, the negative-sign offset
        ffsign_dphi in the transition segment and the negative-sign drift in era B: one loop over all periods mixes
        three quantities and is refused; segmenting gives one loop per run, a run too short for the window is
        skipped."""
        if np is None:
            self.skipTest("NumPy missing")

        def epochs(k, lab):
            return (f"cholis_drift_{lab}_pos_gv" if k < 20 else f"ffsign_dphi_{lab}_neg_gv" if k < 30
                    else f"cholis_drift_{lab}_neg_gv")
        res = self.result(y_names=epochs)
        with self.assertRaises(pf_tool.FitRefused) as cm:
            tool.run_hysteresis(res, "phi_gv", "drift_gv", 3, 0, 20, 1)
        self.assertEqual(cm.exception.reason, "slot-changes-meaning")
        self.assertIn("ffsign_dphi_<p>_neg_gv", cm.exception.detail)
        seg = tool.run_hysteresis(res, "phi_gv", "drift_gv", 5, 0, 20, 1, segment=True)
        got = [(s["y_kind"], s["first"], s["last"], s["periods"]) for s in seg["segments"]]
        self.assertEqual(got, [("cholis_drift_<p>_pos_gv", "br2426", "br2445", 20),
                               ("ffsign_dphi_<p>_neg_gv", "br2446", "br2455", 10),
                               ("cholis_drift_<p>_neg_gv", "br2456", "br2485", 30)])
        self.assertIn("diagnostic", seg["segments"][0])
        self.assertIn("skipped", seg["segments"][1])                   # 10 periods < 2 x 5 + 2
        sub = {"fits": [dict(res["fits"][0], period_series=res["fits"][0]["period_series"][30:])]}
        self.assertEqual(seg["segments"][2]["diagnostic"]["loop_area"],
                         tool.run_hysteresis(sub, "phi_gv", "drift_gv", 5, 0, 20, 1)["loop_area"])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "result.json"
            p.write_text(json.dumps(res))
            base = [sys.executable, str(SCRIPT), "hysteresis", "--result", str(p), "--x", "phi_gv", "--y",
                    "drift_gv", "--window", "5", "--draws", "5"]
            proc = subprocess.run(base, capture_output=True, text=True, timeout=300)
            self.assertEqual(proc.returncode, 1, proc.stderr[-500:])
            self.assertEqual(json.loads(proc.stdout)["reason"], "slot-changes-meaning")
            proc = subprocess.run(base + ["--segment-by-epoch"], capture_output=True, text=True, timeout=300)
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            self.assertEqual(len(json.loads(proc.stdout)["segments"]), 3)

    def test_command_line(self):
        if np is None:
            self.skipTest("NumPy missing")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "result.json"
            p.write_text(json.dumps(self.result()))
            proc = subprocess.run([sys.executable, str(SCRIPT), "hysteresis", "--result", str(p), "--x", "phi_gv",
                                   "--y", "drift_gv", "--window", "3", "--draws", "20"], capture_output=True,
                                  text=True, timeout=300)
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            self.assertEqual(json.loads(proc.stdout)["window_periods"], 3)


class Driver(unittest.TestCase):
    @NEEDS_AMS
    def test_committed_design(self):
        if np is None:
            self.skipTest("NumPy missing")
        import t2_campaigns as t2
        cfg = t2.families_config(PLUGIN)
        self.assertEqual(cfg["modulation"]["polarity"]["switch_date"], "2013-07-01")
        self.assertEqual(cfg["modulation"]["polarity"]["transition"], {"start": "2012-11-01", "end": "2014-04-01"})
        self.assertIn("arXiv:1410.8867", cfg["modulation"]["polarity"]["source"])
        self.assertEqual(cfg["covariance"]["tau_corr_days"], [0.0, 27.0, 135.0, 675.0])
        self.assertEqual(t2.C90_TRUTH["transition_days"], 830.0)
        self.assertGreaterEqual(t2.C90_N, 500)
        self.assertNotEqual(t2.C90_START["transition_days"], t2.C90_TRUTH["transition_days"])
        self.assertEqual(len(t2.family_sets()), 12)
        for fam in tool.FAMILIES:
            fc, _ = tool._family_config(cfg, fam)
            m = tool.SeriesModel(fc, PLUGIN)
            self.assertEqual(m.parameter_count["periods"], 139)
            self.assertEqual(m.charge_gate["status"], "pass")

    def test_stdout_is_the_whole_result(self):
        """crflux_job.py tool records the tool's stdout as the chunk result: one complete JSON line, never cut."""
        import contextlib
        import io
        import t2_campaigns as t2
        doc = {"toys": [{"index": i, "pulls": [0.1] * 78} for i in range(25)]}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            t2._write(doc, None)
        self.assertGreater(len(buf.getvalue()), 2000)
        self.assertEqual(json.loads(buf.getvalue()), doc)

    @NEEDS_AMS
    def test_data_lis_start(self):
        """The LIS start from a record: demodulating the record's mean flux and modulating it back at the same phi
        returns the mean flux at the bin centres (no fit)."""
        import t2_campaigns as t2
        rec = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets" / "proton-flux-br-2025.json"
        ks = t2.knots()
        y = t2.data_lis_start(rec, 0.6, ks)
        self.assertEqual(len(y), len(ks))
        self.assertTrue(all(a > b for a, b in zip(y[1:], y[2:])))     # falling above the turnover
        cfg = t2.families_config(PLUGIN)
        self.assertEqual(cfg["start"]["lis_p_knot_3"], y[3])

    @NEEDS_AMS
    def test_supplement_design(self):
        """Design revision 3 (escalation 46, supplementary): the stated point gives every non-nuisance parameter of
        the reference family, agrees with the fixed convention, and a missing stand-in fit is refused."""
        import t2_campaigns as t2
        cfg = t2.families_config(PLUGIN)
        cfg["status"] = "synthetic"
        fc, _ = tool._family_config(cfg, t2.SUPP_GENERATE)
        m = tool.SeriesModel(fc, PLUGIN)
        tr = t2.supplement_truth(m)
        self.assertEqual(set(tr), {n for n in m.all_names if n not in m.nuisance_names})
        self.assertEqual(tr["phi_br2426_gv"], m.fixed["phi_br2426_gv"])
        self.assertEqual(tr["R0_mod_gv"], m.fixed["R0_mod_gv"])
        lo, hi = m.v_bounds()
        v = np.array([tr[n] for n in m.v_names])
        self.assertTrue(np.all(v > lo) and np.all(v < hi))            # the stated point is inside every bound
        self.assertIn("SUPPLEMENTARY", t2.SUPPLEMENT_LABEL)
        supp = {"fits": [{"tau_corr_days": 0.0, "toy": {"fits": {"two-era": {"reason": "sweep-cap"}}}}]}
        with self.assertRaises(SystemExit):
            t2.supplement_point(supp, "two-era", 0.0)
        ok = {"fits": [{"tau_corr_days": 0.0, "toy": {"fits": {"two-era": {"reason": None, "parameters": {
            "phi_br2426_gv": 0.6, "x_mode_0": 0.1}}}}}]}
        doc = {"tau_corr_days": 0.0, "generating_points": {"two-era": {"phi_br2426_gv": 0.6 + 1e-12}}}
        check = t2.supplement_consistency(ok, [doc])
        self.assertLess(check["max_abs_difference"], 1e-11)
        self.assertEqual(t2.supplement_point(ok, "two-era", 0.0), {"phi_br2426_gv": 0.6})   # nuisances dropped

    def test_supplement_gate_refuses_before_any_p_value(self):
        """supplement-calibrate checks the recomputed generating points (tolerance 1e-8) and the toy indices of
        every set before any p-value; a mismatch or a missing set is refused with exit 1 and no p-value."""
        import t2_campaigns as t2
        sets = t2.family_sets()
        supp = {"delta_chi2": [{"tau_corr_days": tau, "segmented-transition_minus_logistic": 1.0,
                                "segmented-transition_minus_two-era": 1.0, "two-era_minus_logistic": 1.0}
                               for tau in t2.TAUS],
                "fits": [{"tau_corr_days": tau, "toy": {"fits": {f: {"reason": None, "parameters": {"a": 1.0}}
                                                                 for f in tool.FAMILIES}}} for tau in t2.TAUS]}

        def doc(tau, fam, shift=0.0, n=3):
            return {"tau_corr_days": tau, "generate": fam, "chunk": {"start": 0},
                    "generating_points": {f: {"a": 1.0 + shift} for f in tool.FAMILIES},
                    "toys": [{"index": i, "all_usable": True, "delta_chi2": {
                        "segmented-transition_minus_logistic": 0.5, "segmented-transition_minus_two-era": 0.5,
                        "two-era_minus_logistic": 0.5}} for i in range(n)]}
        good = [doc(tau, fam) for tau, fam in sets]
        self.assertEqual(t2.supplement_gate(supp, good, n_per_set=3)["status"], "ok")
        bad = [doc(*sets[0], shift=1e-6)] + good[1:]
        g = t2.supplement_gate(supp, bad, n_per_set=3)
        self.assertEqual(g["status"], "refused")
        self.assertIn("generating points differ", g["problems"][0])
        g = t2.supplement_gate(supp, good[1:], n_per_set=3)
        self.assertEqual(g["status"], "refused")
        self.assertIn("missing", g["problems"][0])
        with tempfile.TemporaryDirectory() as d:
            sp = Path(d) / "supp.json"
            sp.write_text(json.dumps(supp))
            paths = []
            for k, x in enumerate(bad):
                q = Path(d) / f"c{k}.json"
                q.write_text(json.dumps(x))
                paths.append(str(q))
            pp = Path(d) / "pilot.json"
            pp.write_text(json.dumps({"toys": [{"all_usable": True}] * 10}))
            proc = subprocess.run([sys.executable, str(DRIVER), "supplement-calibrate", "--observed", str(sp),
                                   "--inputs", *paths, "--pilot", str(pp)], capture_output=True, text=True,
                                  timeout=300)
            self.assertEqual(proc.returncode, 1, proc.stderr[-400:])
            out = json.loads(proc.stdout)
            self.assertEqual(out["reason"], "supplement-gate")
            self.assertNotIn("calibration", out)

    def test_c90_summarize_rules(self):
        if np is None:
            self.skipTest("NumPy missing")
        import t2_campaigns as t2
        rng = np.random.default_rng(1)
        names = [f"x{k}" for k in range(10)]
        toys = [{"index": i, "converged": True, "transition_days": 830 + 20 * rng.standard_normal(),
                 "transition_days_sigma": 20.0, "tau_days": 580.0, "rho": -0.33,
                 "pulls": rng.standard_normal(10).tolist()} for i in range(40)]
        toys.append({"index": 40, "converged": False})
        doc = {"truth": {"transition_days": 830.0, "tau_days": 580.0, "rho": -0.33}, "pull_names": names,
               "toys": toys}
        pilot = {"toys": [{"converged": True}] * 25}
        s = t2.c90_summarize([doc], pilot)
        self.assertEqual(s["n_converged"], 40)
        self.assertFalse(s["verdict"]["n_converged_ge_500"])
        self.assertEqual(s["failed_toy_rule"]["failures"], 1)
        self.assertIn("ks_p", s["per_bin_pulls"])


if __name__ == "__main__":
    unittest.main()

"""cr-flux-fits P2, rule P2-R9: the likelihood pieces of examples/pbar-dm-search/p2_likelihood.py (no provider run).

- Modulation: the force field per unit rigidity equals the force-field tool's force_field() in the rigidity kind; phi = 0
  is the identity; the 16-point Gauss-Legendre bin average integrates a power law exactly; the log-log interpolant is
  exact for a power law and continues the edge slopes; the bin-average-preserving spline (escalation 93) reproduces
  its bin values and a power law; He = 3He + 4He with each part's own A; p-bar/p is formed after modulation; the
  node-level reference agrees with the bin-level model on a smooth fine table.
- C_xs: W17's own bins are reproduced; edge values are held outside W17's centres; the mapped correlation is
  symmetric with a unit diagonal; files whose sha256 differ from the profile are refused; the member is s s rho b b.
- J iteration: a constant J converges at the first recomputation; a J that keeps changing stops after 3 and reports.
- Family statistic: chi2 + ln det C; the comparison reports differences to the best family.
"""
import hashlib
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
EXAMPLE = PLUGIN / "examples" / "pbar-dm-search"
for p in (EXAMPLE,):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

try:
    import numpy as np
    HAVE_DEPS = True
except ImportError:  # pragma: no cover
    HAVE_DEPS = False

if HAVE_DEPS:
    import p2_likelihood as pl  # noqa: E402
    import solar_modulation_force_field as ffm  # noqa: E402  (path set by p2_likelihood)


def power_edges(lo=1.0, hi=500.0, n=40):
    return list(np.geomspace(lo, hi, n + 1))


@unittest.skipUnless(HAVE_DEPS, "numpy is needed")
class Modulation(unittest.TestCase):
    def test_force_field_equals_tool_in_rigidity_kind(self):
        lis = lambda r: 1e4 * np.asarray(r, dtype=float) ** -2.8  # noqa: E731
        for sp in ("p", "He"):
            z, a = pl.SPECIES[sp]
            m = pl.species_mass(sp)
            for r in (1.0, 3.3, 47.0):
                for phi in (0.4, 0.9):
                    got = float(pl.force_field_rigidity(lis, np.array([r]), phi, z, m)[0])
                    ref = ffm.force_field(r, "rigidity", m, z, phi, "modulate", lis=lambda x: float(lis(x)),
                                          mass_number=a)["flux_toa"]
                    self.assertAlmostEqual(got / ref, 1.0, delta=1e-12)

    def test_phi_zero_is_identity(self):
        lis = lambda r: 3.0 * np.asarray(r) ** -2.7  # noqa: E731
        r = np.array([1.5, 10.0])
        np.testing.assert_array_equal(pl.force_field_rigidity(lis, r, 0.0, 1, 0.938), lis(r))

    def test_gauss_legendre_bin_average_of_power_law(self):
        e = power_edges()
        got = pl.bin_average(lambda r: np.asarray(r) ** -2.7, e)
        lo, hi = np.array(e[:-1]), np.array(e[1:])
        exact = (hi ** -1.7 - lo ** -1.7) / -1.7 / (hi - lo)
        np.testing.assert_allclose(got, exact, rtol=1e-12)

    def test_loglog_interpolant_exact_for_power_law_and_extrapolates(self):
        e = np.array(power_edges(1.0, 100.0, 10))
        c = np.sqrt(e[:-1] * e[1:])
        lis = pl.LogLogLIS(e, 2.0 * c ** -2.5)
        r = np.array([0.9, 1.0, 7.0, 99.0, 130.0])      # below the first and above the last centre included
        np.testing.assert_allclose(lis(r), 2.0 * r ** -2.5, rtol=1e-12)

    def test_bad_lis_refused(self):
        with self.assertRaises(pl.LikelihoodInputError):
            pl.LogLogLIS([1, 2, 3], [1.0, -1.0])
        with self.assertRaises(pl.LikelihoodInputError):
            pl.LogLogLIS([1, 2], [1.0])

    def test_ratio_formed_after_modulation(self):
        ep, er, eh = power_edges(1, 1800, 72), power_edges(1, 525, 58), power_edges(1.92, 3000, 68)
        cen = lambda e: np.sqrt(np.array(e[:-1]) * np.array(e[1:]))  # noqa: E731
        lis = {"pbar": 1e-4 * cen(er) ** -2.9, "p": 1e4 * cen(ep) ** -2.8, "He": 2e3 * cen(eh) ** -2.7}
        f3 = np.full(68, 0.05)
        out = pl.modulated_observables(lis, {"pbar/p": er, "p": ep, "He": eh}, 0.6, f3)
        np.testing.assert_allclose(out["pbar/p"], out["pbar"] / pl.modulate_bins(ep, lis["p"], er, 0.6, "p"),
                                   rtol=1e-14)
        # not the modulated ratio of the LIS bins
        ratio_lis = lis["pbar"] / pl.LogLogLIS(ep, lis["p"])(cen(er))
        self.assertGreater(np.max(np.abs(out["pbar/p"] / ratio_lis - 1)), 1e-3)
        # the DM term enters the pbar flux only, added to the pbar LIS before modulation
        dm = 1e-6 * cen(er) ** -2.0
        a = pl.modulated_observables(lis, {"pbar/p": er, "p": ep, "He": eh}, 0.6, f3, dm_pbar=dm, s=2.0)
        np.testing.assert_allclose(a["p"], out["p"], rtol=0)
        np.testing.assert_allclose(a["He"], out["He"], rtol=0)
        np.testing.assert_allclose(a["pbar"], pl.modulate_bins(er, lis["pbar"] + 2.0 * dm, er, 0.6, "pbar"),
                                   rtol=1e-14)

    def test_spline_preserves_bin_averages_and_power_law(self):
        e = np.array(power_edges(1.0, 500.0, 30))
        lo, hi = e[:-1], e[1:]
        avg = (hi ** -1.8 - lo ** -1.8) / -1.8 / (hi - lo)       # exact bin averages of R^-2.8
        sp = pl.SplineLIS(e, avg)
        np.testing.assert_allclose(pl.bin_average(sp, e), avg, rtol=1e-11)
        r = np.array([1.3, 20.0, 480.0])
        np.testing.assert_allclose(sp(r), r ** -2.8, rtol=1e-9)
        curved = avg * np.exp(0.3 * np.sin(np.log(np.sqrt(lo * hi))))
        np.testing.assert_allclose(pl.bin_average(pl.SplineLIS(e, curved), e), curved, rtol=1e-11)

    def test_helium_is_helium3_plus_helium4(self):
        e = power_edges(1.92, 3000.0, 68)
        c = np.sqrt(np.array(e[:-1]) * np.array(e[1:]))
        he = 2e3 * c ** -2.7
        zero = pl.modulate_helium(e, he, np.zeros(68), 0.6)
        np.testing.assert_allclose(zero, pl.modulate_bins(e, he, e, 0.6, "He4"), rtol=1e-13)
        f3 = np.full(68, 0.1)
        mixed = pl.modulate_helium(e, he, f3, 0.6)
        np.testing.assert_allclose(mixed, pl.modulate_bins(e, 0.1 * he, e, 0.6, "He3")
                                   + pl.modulate_bins(e, 0.9 * he, e, 0.6, "He4"), rtol=1e-13)
        self.assertGreater(np.max(np.abs(mixed / zero - 1)), 1e-3)   # 3He (A/Z 1.5) modulates differently
        with self.assertRaises(pl.LikelihoodInputError):
            pl.modulate_bins(e, he, e, 0.6, "He")
        with self.assertRaises(pl.LikelihoodInputError):
            pl.modulate_helium(e, he, np.full(67, 0.1), 0.6)

    def test_helium3_fraction_from_isotopic_lis(self):
        ekn = list(np.geomspace(0.3, 1e5, 300))
        iso = {"isotopes": {"3He": {"charge": 2, "mass_number": 3, "ekn": ekn, "flux": [0.1 * t ** -2.7 for t in ekn]},
                            "4He": {"charge": 2, "mass_number": 4, "ekn": ekn, "flux": [t ** -2.7 for t in ekn]}}}
        f3 = pl.helium3_fraction(iso, power_edges(2.0, 1000.0, 20))
        self.assertTrue(np.all((f3 > 0) & (f3 < 0.2)))

    def test_node_level_reference_agrees_on_smooth_table(self):
        z, a = 1, 1
        from core.constants.physical import nuclear_mass_gev
        m = nuclear_mass_gev(z, a)
        ekn = list(np.geomspace(0.05, 1e5, 553))
        # flux per GeV/n of a power law in rigidity, J_R = R^-2.8: J_E = J_R dR/dE
        def j_ekn(t):
            r = math.sqrt(t * (t + 2 * m))
            return r ** -2.8 * (t + m) / r
        iso = {"observables": [{"id": "p", "numerator": ["1H"], "denominator": []}],
               "isotopes": {"1H": {"charge": 1, "mass_number": 1, "ekn": ekn, "flux": [j_ekn(t) for t in ekn]}}}
        e = power_edges(2.0, 200.0, 20)
        node = pl.node_level_reference(iso, "p", e, 0.6)
        lis = lambda r: np.asarray(r, dtype=float) ** -2.8  # noqa: E731
        binl = pl.bin_average(lambda r: pl.force_field_rigidity(lis, r, 0.6, z, m), e)
        np.testing.assert_allclose(binl, node, rtol=2e-4)


@unittest.skipUnless(HAVE_DEPS, "numpy is needed")
class CrossSectionMember(unittest.TestCase):
    def w17(self):
        we = list(np.geomspace(1.0, 450.0, 58))
        wc = np.log(np.sqrt(np.array(we[:-1]) * np.array(we[1:])))
        s = list(0.05 + 0.08 * np.exp(-np.arange(57) / 10.0))
        rho = np.exp(-np.abs(wc[:, None] - wc[None, :]) / 1.5)
        return {"edges": we, "s": s, "rho": rho.tolist()}

    def test_own_bins_reproduced(self):
        w = self.w17()
        m = pl.map_cross_section_covariance(w, w["edges"])
        np.testing.assert_allclose(m["s"], w["s"], rtol=1e-12)
        np.testing.assert_allclose(m["rho"], w["rho"], rtol=1e-12, atol=1e-14)
        self.assertEqual(m["held_edge_bins"], [])

    def test_mapping_held_edges_symmetric(self):
        w = self.w17()
        ours = list(np.geomspace(0.8, 525.0, 59))
        m = pl.map_cross_section_covariance(w, ours)
        rho = np.array(m["rho"])
        np.testing.assert_allclose(rho, rho.T, rtol=0)
        np.testing.assert_allclose(np.diag(rho), 1.0)
        self.assertIn(0, m["held_edge_bins"])
        self.assertIn(57, m["held_edge_bins"])
        self.assertAlmostEqual(m["s"][-1], w["s"][-1])
        self.assertAlmostEqual(m["s"][0], w["s"][0])
        self.assertTrue(min(w["s"]) - 1e-12 <= min(m["s"]) and max(m["s"]) <= max(w["s"]) + 1e-12)

    def test_member_formula(self):
        w = self.w17()
        m = pl.map_cross_section_covariance(w, w["edges"])
        b = np.linspace(1e-4, 2e-4, 57)
        c = pl.cross_section_member(m, b)
        i, j = 3, 40
        self.assertAlmostEqual(c[i, j], m["s"][i] * m["s"][j] * m["rho"][i][j] * b[i] * b[j], delta=1e-25)
        with self.assertRaises(pl.LikelihoodInputError):
            pl.cross_section_member(m, b[:-1])

    def test_files_checked_against_profile(self):
        w = self.w17()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            lines = ["# header"] + [f"{k + 1}\t{a:.6f}-{b:.6f}\t{float(s)!r}" for k, (a, b, s) in
                                    enumerate(zip(w["edges"], w["edges"][1:], w["s"]))]
            (d / "relative_uncertainty_AMS02.dat").write_text("\n".join(lines) + "\n")
            (d / "correlationmatrix_AMS02.dat").write_text(
                "# c\n" + "\n".join("\t".join(repr(float(x)) for x in row) for row in w["rho"]) + "\n")
            sha = {k: hashlib.sha256((d / f).read_bytes()).hexdigest() for k, f in
                   (("relative_uncertainty", "relative_uncertainty_AMS02.dat"),
                    ("correlation", "correlationmatrix_AMS02.dat"))}
            prof = {"flux_cross_section_covariance": {"files": {
                "relative_uncertainty": {"name": "relative_uncertainty_AMS02.dat", "sha256": sha["relative_uncertainty"]},
                "correlation": {"name": "correlationmatrix_AMS02.dat", "sha256": sha["correlation"]}}}}
            got = pl.read_w17(d, prof)
            self.assertEqual(len(got["s"]), 57)
            np.testing.assert_allclose(got["edges"], w["edges"], rtol=1e-6)
            prof["flux_cross_section_covariance"]["files"]["correlation"]["sha256"] = "0" * 64
            with self.assertRaisesRegex(pl.LikelihoodInputError, "sha256"):
                pl.read_w17(d, prof)

    def test_committed_profile_names_the_files(self):
        prof = json.loads((PLUGIN / "profiles/theory/cr-secondary-antiprotons/models/xs-winkler2017.json").read_text())
        files = prof["flux_cross_section_covariance"]["files"]
        self.assertEqual(files["relative_uncertainty"]["sha256"][:8], "4f455663")
        self.assertEqual(files["correlation"]["sha256"][:8], "a7dc4841")


@unittest.skipUnless(HAVE_DEPS, "numpy is needed")
class JacobianAndFamily(unittest.TestCase):
    def test_central_difference_exact_for_linear(self):
        a = np.arange(12.0).reshape(6, 2)
        j = pl.jacobian_central(lambda z: a @ z + 3.0, 2)
        np.testing.assert_allclose(j, a, rtol=1e-14)

    def test_constant_jacobian_converges_first_time(self):
        calls = []

        def fit(j, start):
            calls.append(list(start))
            return {"converged": True, "theta": [float(start[0]) + 0.1]}
        r = pl.iterate_jacobian(lambda th: np.ones((4, 2)), fit, [0.0])
        self.assertEqual(r["status"], "converged")
        self.assertEqual(r["iterations"], 1)
        self.assertEqual(len(calls), 2)                  # fit, recompute J, refit

    def test_changing_jacobian_stops_after_three(self):
        def fit(j, start):
            return {"converged": True, "theta": [float(start[0]) + 1.0]}
        r = pl.iterate_jacobian(lambda th: np.full((3, 1), 1.0 + 0.1 * th[0]), fit, [0.0])
        self.assertEqual(r["status"], "not-converged")
        self.assertEqual(r["iterations"], 3)
        self.assertEqual(len(r["history"]), 3)
        self.assertIn("stopped and reported", r["message"])

    def test_jacobian_change_is_relative_to_column_maximum(self):
        a = np.array([[10.0, 1.0], [1.0, 1.0]])
        b = a.copy()
        b[1, 0] += 0.05                                   # 0.5 % of column 0's maximum
        self.assertAlmostEqual(pl.jacobian_change(a, b), 0.005)

    def test_family_statistic(self):
        c = np.array([[2.0, 0.3], [0.3, 1.0]])
        self.assertAlmostEqual(pl.family_minus_two_log_likelihood(5.0, c), 5.0 + math.log(np.linalg.det(c)), places=12)
        cmp = pl.family_comparison({"SLIM": {"chi2": 900.0, "log_det": -10.0}, "BIG": {"chi2": 460.0, "log_det": -5.0}})
        self.assertEqual(cmp["best"], "BIG")
        self.assertAlmostEqual(cmp["families"]["SLIM"]["delta_minus_two_log_likelihood"], 435.0)
        self.assertEqual(cmp["families"]["BIG"]["delta_minus_two_log_likelihood"], 0.0)


if __name__ == "__main__":
    unittest.main()

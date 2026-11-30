"""propagation_fit.py, cr-flux-fits N2 step 4: the rigidity-scale nuisance (escalation 58).

One standardised shift nu (prior N(0, 1)) shared by every dataset it names; dataset d is read at
1/R_true = 1/R_meas + nu w_d with its own transcribed width w_d (TV^-1), and to first order a bin moves by
-(g + k) nu w_d R~ (g the local d ln mu / d ln R, k 2 for a flux and 0 for a ratio). Offline: no provider runs.
Checks: the configuration and its refusals; the linearised column against the exact derivative of shifted bin averages
of power laws (within 5%, declared with this test in VALIDATION.md CRFLUX-N2); the exact profiling of nu with its
prior; the Fisher column; the toy truth; and that the shift is not refused for a provider that is not decomposable.
Escalation 60: the remainder sqrt(max(tab^2 - shift^2, 0)) restored to the covariance as one fully correlated block,
the no-double-counting identity against the nominal member, and the refusals (a covariance that keeps
rigidity_scale, one whose components cannot be checked, a tabulated record that is not the dataset's).
Escalation 68: the opt-in fit-side force field with moving nodes (C1 in phi), MovingForceFieldNodes.
Escalation 69: the on-disk cache of fit-side force-field tables (fit --modulation-cache), ForceFieldDiskCache.
"""
import math
import sys
import types
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import numpy as np
    from scipy import integrate
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

DOMAIN = {"D0_cm2_s": {"min": 1e27, "max": 1e30}}
EDGES = [10.0 * (300.0 ** (i / 12)) for i in range(13)]   # 10 GV to 3 TV, 12 bins
WIDTH_PROTON_HELIUM, WIDTH_CARBON_OXYGEN = 0.034, 1.0 / 34.0                          # C64 and C171 (escalation 58)


def _ds(name, quantity, axis="rigidity", edges=EDGES, y=None):
    n = len(edges) - 1
    y = np.ones(n) if y is None else np.asarray(y, dtype=float)
    return types.SimpleNamespace(name=name, edges=list(edges), y=y, chol=np.eye(n), axis=axis, quantity=quantity)


def _bin_avg(f, a, b):
    return integrate.quad(f, a, b)[0] / (b - a)


def _measured(f, nu, w_tv, a, b):
    """Bin average over measured rigidity [a, b] when 1/R_true = 1/R_meas + nu w."""
    w = w_tv / 1000.0
    return integrate.quad(f, a / (1 + nu * w * a), b / (1 + nu * w * b))[0] / (b - a)


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class RigidityScaleNuisance(unittest.TestCase):
    def model(self, datasets, widths, **extra):
        import propagation_fit as pf
        nu = dict({"name": "rigidity_scale", "kind": "rigidity-scale", "widths_tv": widths,
                   "tabulated": {k: f"{k}.json" for k in widths}}, **extra)
        return pf.Model({"parameters": {"D0_cm2_s": {"start": 3e28}}, "nuisances": [nu]}, datasets, None, DOMAIN)

    def test_configuration_and_refusals(self):
        import propagation_fit as pf
        p, c = _ds("p", "flux"), _ds("C", "flux")
        m = self.model([p, c], {"p": WIDTH_PROTON_HELIUM, "C": WIDTH_CARBON_OXYGEN})
        n = m.nuisances[0]
        self.assertEqual((n["prior_sigma"], n["aux"]), (1.0, 0.0))
        self.assertEqual(n["widths_tv"], {"p": WIDTH_PROTON_HELIUM, "C": WIDTH_CARBON_OXYGEN})
        self.assertEqual(m.channel_nuisances(), [])
        lo, hi = m.nu_bounds()
        self.assertEqual((lo.tolist(), hi.tolist()), ([pf.RIGIDITY_SHIFT_BOUNDS[0]], [pf.RIGIDITY_SHIFT_BOUNDS[1]]))
        bad = {
            "unknown dataset": ([p], {"X": 0.03}, {}),
            "zero width": ([p], {"p": 0.0}, {}),
            "no widths": ([p], {}, {}),
            "ekn axis": ([_ds("p", "flux", axis="ekn")], {"p": 0.03}, {}),
            "one bin": ([_ds("p", "flux", edges=[10.0, 20.0])], {"p": 0.03}, {}),
            "counts": ([_ds("p", "counts")], {"p": 0.03}, {}),
            "prior not standardised": ([p], {"p": 0.03}, {"prior_sigma": 0.034}),
            "aux not zero": ([p], {"p": 0.03}, {"aux": 1.0}),
            "channel": ([p], {"p": 0.03}, {"channel": "C->B"}),
            "no tabulated record": ([p], {"p": 0.03}, {"tabulated": {}}),
        }
        for label, (dss, widths, extra) in bad.items():
            with self.subTest(refused=label), self.assertRaises(pf.FitInputError):
                self.model(dss, widths, **extra)
        two = {"parameters": {"D0_cm2_s": {"start": 3e28}},
               "nuisances": [{"name": "a", "kind": "rigidity-scale", "widths_tv": {"p": 0.03},
                              "tabulated": {"p": "p.json"}},
                             {"name": "b", "kind": "rigidity-scale", "widths_tv": {"C": 0.03},
                              "tabulated": {"C": "C.json"}}]}
        with self.assertRaisesRegex(pf.FitInputError, "at most one"):
            pf.Model(two, [p, c], None, DOMAIN)
        stray = {"parameters": {"D0_cm2_s": {"start": 3e28}},
                 "nuisances": [{"name": "a", "kind": "production-norm", "channel": "C->B", "widths_tv": {"p": 0.03}}]}
        with self.assertRaisesRegex(pf.FitInputError, "widths_tv"):
            pf.Model(stray, [p], None, DOMAIN)

    def test_linearised_column_equals_the_shifted_bin_averages(self):
        flux_a = lambda r: r ** -2.7          # noqa: E731
        flux_b = lambda r: 0.3 * r ** -3.0    # noqa: E731
        f, rt = _ds("C", "differential-flux"), _ds("B/C", "ratio")
        m = self.model([f, rt], {"C": WIDTH_CARBON_OXYGEN, "B/C": WIDTH_PROTON_HELIUM})
        bins = list(zip(EDGES, EDGES[1:]))
        mu = np.array([_bin_avg(flux_a, a, b) for a, b in bins])
        ratio = np.array([_bin_avg(flux_b, a, b) for a, b in bins]) / mu
        h = 1e-3
        w_co, w_phe = WIDTH_CARBON_OXYGEN, WIDTH_PROTON_HELIUM
        exact_f = [(_measured(flux_a, h, w_co, a, b) - _measured(flux_a, -h, w_co, a, b)) / (2 * h) for a, b in bins]
        exact_r = [(_measured(flux_b, h, w_phe, a, b) / _measured(flux_a, h, w_phe, a, b)
                    - _measured(flux_b, -h, w_phe, a, b) / _measured(flux_a, -h, w_phe, a, b)) / (2 * h)
                   for a, b in bins]
        for label, col, exact in (("flux", m.rigidity_shift(f, mu[None, :]), exact_f),
                                  ("ratio", m.rigidity_shift(rt, ratio[None, :]), exact_r)):
            with self.subTest(quantity=label):
                self.assertTrue(np.all(np.sign(col) == np.sign(exact)))
                self.assertLess(float(np.max(np.abs(col / np.array(exact) - 1.0))), 0.05)
        # a flux falling as R^-2 (g + 2 = 0) does not move; a dataset outside widths_tv is never shifted
        flat = np.array([_bin_avg(lambda r: r ** -2.0, a, b) for a, b in bins])
        self.assertLess(float(np.max(np.abs(m.rigidity_shift(f, flat[None, :]) / flat))), 1e-3)
        self.assertEqual(m.rigidity_shift(_ds("O", "flux"), mu[None, :]).tolist(), [0.0] * len(mu))

    def test_profiled_shift_recovers_the_truth_with_the_prior(self):
        mu_p = np.array([_bin_avg(lambda r: r ** -2.8, a, b) for a, b in zip(EDGES, EDGES[1:])])
        mu_c = np.array([_bin_avg(lambda r: 0.03 * r ** -2.7, a, b) for a, b in zip(EDGES, EDGES[1:])])
        p, c = _ds("p", "flux", y=mu_p), _ds("C", "flux", y=mu_c)
        m = self.model([p, c], {"p": WIDTH_PROTON_HELIUM, "C": WIDTH_CARBON_OXYGEN})
        m.bind_channels(["total"])
        comps = {"p": mu_p[None, :], "C": mu_c[None, :]}
        truth = 0.7
        ys = {ds.name: comps[ds.name][0] + truth * m.rigidity_shift(ds, comps[ds.name]) for ds in (p, c)}
        sig = 1e-3   # relative data errors, small against the shift
        for ds in (p, c):
            ds.chol = np.diag(sig * comps[ds.name][0])
        resid, nu = m.profiled(comps, ys=ys)
        cols = [np.linalg.solve(ds.chol, m.rigidity_shift(ds, comps[ds.name])) for ds in (p, c)]
        info = float(sum(col @ col for col in cols))
        self.assertAlmostEqual(float(nu[0]), truth * info / (info + 1.0), places=10)   # the N(0, 1) prior row
        self.assertAlmostEqual(float(resid[-1]), -float(nu[0]), places=12)
        # the same Fisher information enters _fisher_full's nuisance column, plus the prior's 1
        import propagation_fit as pf
        m.ev = types.SimpleNamespace(components=lambda values: comps)
        F = pf._fisher_full(m, [], [], [], {}, nu)
        self.assertAlmostEqual(float(F[0, 0]), info + 1.0, delta=1e-9 * info)
        mu_true = pf._mu_exact(m, [], [], [], {}, np.array([truth]))
        for ds in (p, c):
            self.assertTrue(np.allclose(mu_true[ds.name], ys[ds.name], rtol=1e-12))

    def test_shift_is_bounded_and_not_a_multiplier(self):
        import propagation_fit as pf
        mu = np.array([_bin_avg(lambda r: r ** -2.7, a, b) for a, b in zip(EDGES, EDGES[1:])])
        p = _ds("p", "flux", y=mu)
        cfg = {"parameters": {"D0_cm2_s": {"start": 3e28}},
               "nuisances": [{"name": "rigidity_scale", "kind": "rigidity-scale",
                              "widths_tv": {"p": WIDTH_PROTON_HELIUM}, "tabulated": {"p": "p.json"}},
                             {"name": "norm", "kind": "production-norm", "channel": "C->B", "prior_sigma": 0.1}]}
        m = pf.Model(cfg, [p], None, DOMAIN)
        self.assertEqual([n["name"] for n in m.channel_nuisances()], ["norm"])
        m.bind_channels(["C->B", "other"])
        self.assertEqual(m.assign[:, 0].tolist(), [0.0, 0.0])   # the shift owns no channel
        self.assertEqual(m.assign[:, 1].tolist(), [1.0, 0.0])
        lo, hi = m.nu_bounds()
        self.assertEqual(lo.tolist(), [pf.RIGIDITY_SHIFT_BOUNDS[0], pf.NU_BOUNDS[0]])
        self.assertEqual(hi.tolist(), [pf.RIGIDITY_SHIFT_BOUNDS[1], pf.NU_BOUNDS[1]])
        self.assertTrue(math.isfinite(float(m.rigidity_shift(p, np.vstack([0.5 * mu, 0.5 * mu])).sum())))
        with self.assertRaises(pf.FitRefused):
            m.rigidity_shift(p, np.vstack([0.0 * mu, 0.0 * mu]))
        # record mode (--record-missing): an uncached point gives NaN components, which pass through as NaN
        nan = np.full((1, len(mu)), np.nan)
        self.assertTrue(np.all(np.isnan(m.rigidity_shift(p, nan))))
        m.bind_channels(["C->B"])
        r, nu = m.profiled({"p": nan})
        self.assertTrue(np.all(np.isnan(r)) and np.all(np.isnan(nu)))


def _record(edges, y, uncertainties):
    return {"artifact_type": "dataset-record", "status": ["synthetic"],
            "extension": {"observable": {"quantity": "flux", "bin_semantics": "bin-averaged",
                                         "variables": [{"name": "rigidity", "unit": "GV"}]},
                          "data": {"values": list(map(float, y)), "edges": list(map(float, edges)),
                                   "uncertainties": uncertainties}}}


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class RigidityScaleRemainder(unittest.TestCase):
    """Escalation 60: the tabulated rigidity_scale column minus the shift, sqrt(max(tab^2 - shift^2, 0)) at the data,
    restored to the dataset's covariance as one fully correlated block; never on top of a covariance that keeps
    rigidity_scale (escalation 18)."""

    def setUp(self):
        import tempfile
        self.scratch = tempfile.TemporaryDirectory()
        self.base = Path(self.scratch.name)
        self.y = np.array([_bin_avg(lambda r: 1e4 * r ** -2.7, a, b) for a, b in zip(EDGES, EDGES[1:])])
        self.stat = 0.01 * self.y
        import propagation_fit as pf
        self.shift = pf.rigidity_shift_at_data(self.y, EDGES, WIDTH_CARBON_OXYGEN, "flux")
        # the table carries twice the shift above the fourth bin and less than it below
        self.tab = np.where(np.arange(len(self.y)) >= 4, 2.0 * self.shift, 0.5 * self.shift)
        self.write("C-h1.json", _record(EDGES, self.y, [
            {"name": "statistical", "correlation": "uncorrelated", "values": self.stat.tolist()},
            {"name": "rigidity_scale", "correlation": "fully-correlated", "values": self.tab.tolist()}]))
        self.member(keep=False)

    def tearDown(self):
        self.scratch.cleanup()

    def write(self, name, doc):
        import json
        (self.base / name).write_text(json.dumps(doc), encoding="utf-8")

    def member(self, keep, components=True, name="member.json"):
        doc = {"kind": "absolute", "matrix": np.diag(self.stat ** 2).tolist()}
        if components:
            doc["components"] = [{"name": "statistical", "in_matrix": True},
                                 {"name": "rigidity_scale", "in_matrix": keep}]
        self.write(name, doc)
        self.write("C-fit.json", _record(EDGES, self.y, [
            {"name": "total", "correlation": "covariance", "covariance_ref": name}]))

    def fit_model(self, record="C-fit.json", tabulated="C-h1.json"):
        import json
        import propagation_fit as pf
        ds = pf.Dataset("C", json.loads((self.base / record).read_text()), "C", self.base)
        cfg = {"parameters": {"D0_cm2_s": {"start": 3e28}},
               "nuisances": [{"name": "rigidity_scale", "kind": "rigidity-scale",
                              "widths_tv": {"C": WIDTH_CARBON_OXYGEN}, "tabulated": {"C": tabulated}}]}
        return ds, pf.Model(cfg, [ds], None, DOMAIN)

    def test_the_remainder_is_restored_as_one_correlated_block(self):
        ds, m = self.fit_model()
        before = ds.cov.copy()
        got = m.restore_rigidity_remainder(self.base)["C"]
        rem = np.sqrt(np.maximum(self.tab ** 2 - self.shift ** 2, 0.0))
        self.assertTrue(np.allclose(got["remainder"], rem, rtol=1e-12, atol=0))
        self.assertTrue(np.allclose(ds.cov - before, np.outer(rem, rem), rtol=1e-12, atol=0))
        self.assertEqual(rem[:4].tolist(), [0.0] * 4)                       # the shift alone exceeds the table there
        self.assertTrue(np.allclose(rem[4:], math.sqrt(3.0) * self.shift[4:], rtol=1e-12))
        self.assertEqual(ds.cov_info["rigidity_scale_remainder"]["rule"], "escalation 60")

    def test_no_double_counting_against_the_nominal_member(self):
        """Nominal C (rigidity_scale in, fully correlated) = @no-rigidity-scale C + tab tab^T. With the nuisance
        marginalised (nu ~ N(0, 1), column d = the shift at the data), no-rs C + r r^T + d d^T has the nominal
        variance wherever tab >= shift, and never less elsewhere."""
        ds, m = self.fit_model()
        m.restore_rigidity_remainder(self.base)
        nominal = np.diag(self.stat ** 2) + np.outer(self.tab, self.tab)
        marginal = ds.cov + np.outer(self.shift, self.shift)
        hi = self.tab >= self.shift
        self.assertTrue(np.allclose(np.diag(marginal)[hi], np.diag(nominal)[hi], rtol=1e-12))
        self.assertTrue(np.all(np.diag(marginal) >= np.diag(nominal) * (1 - 1e-12)))

    def test_refusals(self):
        import propagation_fit as pf
        # the record's own components keep rigidity_scale: a dataset built from the H1 record directly
        ds, m = self.fit_model(record="C-h1.json")
        with self.assertRaisesRegex(pf.FitInputError, "rigidity_scale"):
            m.restore_rigidity_remainder(self.base)
        for keep, comps, label in ((True, True, "keeps rigidity_scale"), (False, False, "lists no components")):
            with self.subTest(member=label):
                self.member(keep=keep, components=comps, name=f"member-{label.split()[0]}.json")
                ds, m = self.fit_model()
                with self.assertRaisesRegex(pf.FitInputError, label):
                    m.restore_rigidity_remainder(self.base)
        self.member(keep=False)
        self.write("C-other.json", _record(EDGES, 1.01 * self.y, [
            {"name": "rigidity_scale", "correlation": "fully-correlated", "values": self.tab.tolist()}]))
        ds, m = self.fit_model(tabulated="C-other.json")
        with self.assertRaisesRegex(pf.FitInputError, "not the dataset's"):
            m.restore_rigidity_remainder(self.base)


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class BatchedForceField(unittest.TestCase):
    """Escalation 65: the fit-side force field is one tool call per isotope table and potential, over all its E_k/n
    nodes, and equals the tool called node by node (G1's path, FitSideModulation._tool) bit for bit."""

    def table(self, z, a, index):
        ekn = [float(x) for x in np.geomspace(0.05, 2000.0, 161)]
        return {"charge": z, "mass_number": a, "ekn": ekn, "flux": [1.3e4 * e ** -index * (1 + 0.5 / e) for e in ekn]}

    def test_batched_values_equal_the_per_node_tool_bit_for_bit(self):
        import propagation_fit as pf
        cases = [("12C", self.table(6, 12, 2.7), 0.7656634032706462, 0.4, 300.0),
                 ("17O", self.table(8, 17, 2.65), 0.7656634, 1.0, 900.0),
                 ("1H", self.table(1, 1, 2.8), 0.31, 0.2, 50.0)]
        fs = pf.FitSideModulation({"x": "phi_x_gv"})
        try:
            for nuclide, iso, phi, lo, hi in cases:
                nodes, batched = fs.toa_table(nuclide, iso, phi, lo, hi)
                self.assertGreater(len(nodes), 10)
                self.assertEqual(fs.tool_calls, sum(1 for _ in fs.memo))   # node evaluations, as in G1
                _, table = fs._lis_file(nuclide, [float(x) for x in iso["ekn"]], [float(y) for y in iso["flux"]])
                per_node = [fs._tool(e, table, iso["charge"], iso["mass_number"], phi) for e in nodes]
                self.assertEqual(batched, per_node, nuclide)   # exact float equality, every node
                again = fs.toa_table(nuclide, iso, phi, lo, hi)   # memo: no new call
                self.assertEqual(again[1], batched)
            calls = []
            real = fs._tool_grid

            def spy(*args, **kw):
                calls.append(len(args[0]))
                return real(*args, **kw)
            fs._tool_grid = spy
            nodes, _ = fs.toa_table("12C", cases[0][1], 0.5, 1.0, 100.0)
            self.assertEqual(calls, [len(nodes)])   # one process for all nodes of the table
        finally:
            fs.close()


def _smooth_lis(index, e0):
    """A smooth curved LIS (GeV/n): a power law with a low-energy turnover and a mild high-energy bend."""
    return lambda e: 1e4 * e ** -index * (e / (e + e0)) ** 1.5 * (1 + (e / 300.0) ** 2) ** 0.05


def _lis_table(z, a, index, e0, per_decade=80, lo=0.05, hi=5e4):
    """The isotope's LIS tabulated at per_decade nodes per decade (USINE's raised numerics: 80)."""
    n = int(round(per_decade * math.log10(hi / lo))) + 1
    ekn = [float(x) for x in np.geomspace(lo, hi, n)]
    f = _smooth_lis(index, e0)
    return {"charge": z, "mass_number": a, "ekn": ekn, "flux": [f(e) for e in ekn]}


def _thinned(iso):
    return dict(iso, ekn=iso["ekn"][::2], flux=iso["flux"][::2])


def _in_process(fs):
    """The force field of the tool's own library in process (the tool's code, without one process per call), so a
    fine phi scan stays cheap; the tool path itself is checked in test_moving_nodes_read_the_lis_at_its_nodes."""
    sys.path.insert(0, str(PLUGIN / "skills" / "hep-measurement" / "scripts"))
    import solar_modulation_force_field as ff
    from core.constants.physical import nuclear_mass_gev

    def nodes_fn(nodes, table, z, a, phi):
        lis = ff.load_lis_table(str(table), "Ek_per_nucleon")
        m = nuclear_mass_gev(z, a)
        return [ff.force_field(e, "Ek_per_nucleon", m, z, phi, "modulate", lis, None, a)["flux_toa"] for e in nodes]
    fs._force_field_nodes = nodes_fn


def _exact_toa(z, a, index, e0, phi):
    """The force field of the analytic LIS (E_k/n, mass per nucleon M/A, shift |Z| phi / A)."""
    from core.constants.physical import nuclear_mass_gev
    f, m, s = _smooth_lis(index, e0), nuclear_mass_gev(z, a) / a, z * phi / a
    return lambda e: f(e + s) * (e * (e + 2 * m)) / ((e + s) * (e + s + 2 * m))


# (Z, A, LIS index, turnover GeV/n): the isotopes of the p, He, C, O and B/C checks of escalation 68
SPECIES = {"1H": (1, 1, 2.8, 0.9), "4He": (2, 4, 2.7, 0.8), "12C": (6, 12, 2.65, 0.7), "16O": (8, 16, 2.65, 0.7),
           "10B": (5, 10, 3.0, 0.6), "11B": (5, 11, 3.0, 0.6)}
STATED_FACTOR = 3.0   # stated interpolation error: 3 x the Richardson estimate |I - I(every other node)| / 3
CORNER_RATIO_MAX = 0.35   # J(delta / 4) / J(delta): 1/4 for a C1 function, about 1 at a corner


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class MovingForceFieldNodes(unittest.TestCase):
    """Escalation 68 (N2): modulation.force_field_nodes "moving", opt-in. The TOA nodes are E_LIS,j - |Z| phi / A, so
    the tool reads the LIS at its own nodes and the bin integrals are C1 in phi; the default "lis" is G1's scheme,
    unchanged. Checks: the default and the options; the tool path at the moving nodes; no corner on a fine phi scan
    (corner metric J(delta) = max |change of d ln I / d phi between adjacent phi intervals of width delta|, and
    J(delta/4) / J(delta) <= 0.35, where the "lis" scheme gives about 1); bin-integral accuracy against the exact force
    field of an analytic LIS, within the stated interpolation error (3 x the Richardson estimate) and 5e-4; agreement
    of the two schemes within their stated errors for 1H, 4He, 12C, 16O and B/C."""

    def schemes(self):
        import propagation_fit as pf
        out = {}
        for nodes in ("lis", "moving"):
            fs = pf.FitSideModulation({"x": "phi_x_gv"}, nodes=nodes)
            _in_process(fs)
            self.addCleanup(fs.close)
            out[nodes] = fs
        return out

    @staticmethod
    def integrals(fs, nuclide, iso, phi, edges):
        import propagation_fit as pf
        xs, ys = fs.toa_table(nuclide, iso, phi, edges[0], edges[-1])
        return np.array([pf._loglog_integral(xs, ys, lo, hi) for lo, hi in zip(edges, edges[1:])])

    def test_default_is_g1_scheme_and_the_options(self):
        import propagation_fit as pf
        fs = pf.FitSideModulation({"x": "phi_x_gv"})
        self.addCleanup(fs.close)
        self.assertEqual(fs.nodes, "lis")
        self.assertNotIn("force_field_nodes", fs.record())
        moving = pf.FitSideModulation({"x": "phi_x_gv"}, nodes="moving")
        self.addCleanup(moving.close)
        self.assertEqual(moving.record()["force_field_nodes"], "moving")
        for kw in ({"nodes": "cubic"}, {"nodes": "moving", "model": "energy-dependent-ff"}):
            with self.assertRaises(pf.FitInputError):
                pf.FitSideModulation({"x": "phi_x_gv"}, **kw)
        dss = [types.SimpleNamespace(name="p", period="2011_2018", charge_sign=None)]
        made = pf._fit_side_modulation({}, dss)
        self.addCleanup(made.close)
        self.assertEqual(made.nodes, "lis")
        made = pf._fit_side_modulation({"force_field_nodes": "moving"}, dss)
        self.addCleanup(made.close)
        self.assertEqual(made.nodes, "moving")
        with self.assertRaises(pf.FitInputError):
            pf._fit_side_modulation({"force_field_nodes": "fixed"}, dss)
        iso = _lis_table(1, 1, 2.8, 0.9)
        lis_nodes, _ = self.schemes()["lis"].toa_table("1H", iso, 0.5, 1.0, 10.0)
        self.assertTrue(set(lis_nodes) <= set(iso["ekn"]))   # G1: TOA nodes are LIS nodes

    def test_moving_nodes_read_the_lis_at_its_nodes_through_the_tool(self):
        import propagation_fit as pf
        sys.path.insert(0, str(PLUGIN / "skills" / "hep-measurement" / "scripts"))
        import solar_modulation_force_field as ff
        from core.constants.physical import nuclear_mass_gev
        fs = pf.FitSideModulation({"x": "phi_x_gv"}, nodes="moving")   # the real tool, one process per table
        self.addCleanup(fs.close)
        for nuclide, (z, a, index, e0), phi in (("1H", SPECIES["1H"], 0.73), ("12C", SPECIES["12C"], 0.61)):
            iso = _lis_table(z, a, index, e0)
            nodes, values = fs.toa_table(nuclide, iso, phi, 1.0, 20.0)
            shift = z * phi / a
            j0 = iso["ekn"].index(min(iso["ekn"], key=lambda e: abs(e - shift - nodes[0])))
            m = nuclear_mass_gev(z, a)
            for k, (e, v) in enumerate(zip(nodes, values)):
                self.assertEqual(e, iso["ekn"][j0 + k] - shift)
                lis_e = iso["ekn"][j0 + k]
                want = ff.flux_jacobian(a * e, a * lis_e, m) * iso["flux"][j0 + k]
                self.assertLess(abs(v / want - 1), 1e-12, (nuclide, e))
            self.assertLessEqual(nodes[0], 1.0)
            self.assertGreaterEqual(nodes[-1], 20.0)

    def test_no_corner_in_phi(self):
        sch = self.schemes()
        for nuclide in ("1H", "4He"):
            z, a, index, e0 = SPECIES[nuclide]
            iso = _lis_table(z, a, index, e0)
            ratio = {}
            for nodes, fs in sch.items():
                jumps = []
                for n in (151, 601):   # delta = 4e-4 and 1e-4 GV over phi 0.70-0.76 GV
                    phis = np.linspace(0.70, 0.76, n)
                    ln_i = np.log([self.integrals(fs, nuclide, iso, p, [2.0, 2.2])[0] for p in phis])
                    slopes = np.diff(ln_i) / (phis[1] - phis[0])
                    jumps.append(np.max(np.abs(np.diff(slopes))))
                ratio[nodes] = jumps[1] / jumps[0]
            self.assertLessEqual(ratio["moving"], CORNER_RATIO_MAX, nuclide)
            self.assertGreaterEqual(ratio["lis"], 0.7, nuclide)   # the metric sees G1's corners

    def test_bin_integrals_against_the_exact_force_field(self):
        sch = self.schemes()
        edges = list(np.geomspace(0.5, 1000.0, 21))
        phi = 0.73
        got = {}
        for nuclide, (z, a, index, e0) in SPECIES.items():
            iso = _lis_table(z, a, index, e0)
            exact = np.array([integrate.quad(_exact_toa(z, a, index, e0, phi), lo, hi, epsrel=1e-13)[0]
                              for lo, hi in zip(edges, edges[1:])])
            for nodes, fs in sch.items():
                value = self.integrals(fs, nuclide, iso, phi, edges)
                stated = STATED_FACTOR * np.abs(value - self.integrals(fs, nuclide + "-thin", _thinned(iso), phi,
                                                                     edges)) / 3
                self.assertTrue(np.all(np.abs(value - exact) <= stated), (nuclide, nodes))
                got[nuclide, nodes] = (value, stated)
            moving, lis = got[nuclide, "moving"], got[nuclide, "lis"]
            self.assertLess(np.max(np.abs(moving[0] / exact - 1)), 5e-4, nuclide)
            self.assertTrue(np.all(np.abs(moving[0] - lis[0]) <= moving[1] + lis[1]), nuclide)
        ratio, err = {}, {}
        for nodes in ("lis", "moving"):   # B/C: (10B + 11B) / 12C, relative errors added
            num = got["10B", nodes][0] + got["11B", nodes][0]
            ratio[nodes] = num / got["12C", nodes][0]
            err[nodes] = ratio[nodes] * ((got["10B", nodes][1] + got["11B", nodes][1]) / num
                                         + got["12C", nodes][1] / got["12C", nodes][0])
        self.assertTrue(np.all(np.abs(ratio["moving"] - ratio["lis"]) <= err["moving"] + err["lis"]))


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class ForceFieldDiskCache(unittest.TestCase):
    """Escalation 69: fit --modulation-cache keeps the fit-side force-field tables on disk between runs. Values are
    bit-identical with and without it; any change of input (phi, node scheme, LIS table, tool digest) misses; a corrupt,
    partial or foreign entry is detected and recomputed. The tool is replaced here by the tool library in process
    (_in_process), counting calls; the real tool path is MovingForceFieldNodes'."""

    def setUp(self):
        import tempfile
        self.dir = Path(tempfile.mkdtemp(prefix="ff-cache-"))
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)
        self.iso = _lis_table(*SPECIES["4He"])

    def fs(self, nodes="lis", cache=True):
        import propagation_fit as pf
        fs = pf.FitSideModulation({"x": "phi_x_gv"}, nodes=nodes)
        self.addCleanup(fs.close)
        _in_process(fs)
        compute = fs._force_field_nodes
        fs.calls = []

        def tool_grid(nodes_, table, z, a, setting, charge_sign):
            fs.calls.append(len(nodes_))
            return compute(nodes_, table, z, a, dict(setting[1])["phi_gv"]), [""] * len(nodes_)
        fs._tool_grid = tool_grid
        del fs._force_field_nodes   # back to the class method, which goes through _tool_grid (and the cache)
        if cache:
            fs.cache_dir = self.dir
        return fs

    def table(self, fs, phi, iso=None, nuclide="4He"):
        return fs.toa_table(nuclide, iso or self.iso, phi, 1.0, 50.0)

    def entries(self):
        return sorted(self.dir.rglob("*.json"))

    def test_bit_identical_with_and_without_the_cache(self):
        for nodes in ("lis", "moving"):
            plain = self.table(self.fs(nodes, cache=False), 0.73)
            cold_fs = self.fs(nodes)
            cold = self.table(cold_fs, 0.73)
            warm_fs = self.fs(nodes)   # a new process: empty memo, warm disk
            warm = self.table(warm_fs, 0.73)
            self.assertEqual(plain, cold)
            self.assertEqual(plain, warm)   # exact float equality, nodes and values
            self.assertEqual(len(cold_fs.calls), 1)
            self.assertEqual(warm_fs.calls, [])
            self.assertEqual(warm_fs.cache_stats["hits"], 1)

    def test_a_changed_input_misses(self):
        import propagation_fit as pf
        self.table(self.fs("lis"), 0.73)
        self.assertEqual(len(self.entries()), 1)
        tweaked = dict(self.iso, flux=[f * (1 + 1e-12) for f in self.iso["flux"]])
        cases = [("phi", lambda fs: self.table(fs, 0.7300001)),
                 ("scheme", lambda fs: self.table(fs, 0.73)),
                 ("table", lambda fs: self.table(fs, 0.73, tweaked))]
        for label, run in cases:
            fs = self.fs("moving" if label == "scheme" else "lis")
            run(fs)
            self.assertEqual(len(fs.calls), 1, label)
            self.assertEqual(fs.cache_stats["misses"], 1, label)
        fs = self.fs("lis")
        fs._tool_digest = pf.modulation_tool_digest()[::-1]   # another tool version
        self.table(fs, 0.73)
        self.assertEqual(len(fs.calls), 1)
        self.assertEqual(len(self.entries()), 5)

    def test_corrupt_or_partial_entries_are_recomputed(self):
        import json as _json
        want = self.table(self.fs("lis", cache=False), 0.73)
        self.table(self.fs("lis"), 0.73)
        (entry,) = self.entries()
        good = entry.read_text(encoding="utf-8")
        doc = _json.loads(good)
        damaged = {"truncated": good[: len(good) // 2],
                   "value changed": _json.dumps(dict(doc, values=[doc["values"][0] * 2] + doc["values"][1:])),
                   "one value short": _json.dumps(dict(doc, values=doc["values"][:-1])),
                   "foreign key": _json.dumps(dict(doc, key=dict(doc["key"], phi_gv="0.5"))),
                   "not finite": good.replace(repr(doc["values"][0]), "NaN", 1),
                   "empty": ""}
        for label, text in damaged.items():
            entry.write_text(text, encoding="utf-8")
            fs = self.fs("lis")
            self.assertEqual(self.table(fs, 0.73), want, label)
            self.assertEqual((len(fs.calls), fs.cache_stats["recomputed"]), (1, 1), label)
            self.assertEqual(entry.read_text(encoding="utf-8"), good, label)   # rewritten as the computed entry


class _Stop(Exception):
    def __init__(self, stage, missing):
        super().__init__(stage)
        self.stage, self.missing = stage, missing


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class StagedSearch(unittest.TestCase):
    """Escalation 66: the staged Levenberg-Marquardt start search (optimizer.search 'staged-lm') before the unchanged
    noise floor and verdict. Every stage's points are known before its values, so record mode runs one stage per
    campaign; the search replayed from a growing cache ends at the point of the direct search, bit for bit."""

    X = [0.1 * i for i in range(30)]
    TRUE = (2.0, 0.7, 0.3)

    def model(self, t):
        a, k, c = t
        return np.array([(a * math.exp(-k * x) + c - (self.TRUE[0] * math.exp(-self.TRUE[1] * x) + self.TRUE[2]))
                         / 0.01 for x in self.X])

    def run_search(self, stages=20, start=(1.0, 0.3, 0.0), resid=None):
        import propagation_fit as pf
        lo, hi = np.array([0.1, 0.01, -1.0]), np.array([5.0, 3.0, 1.0])
        return pf._staged_lm(resid or self.model, np.array(start), [1e-4, 1e-4, 1e-4], lo, hi, stages,
                             lambda stage: None)

    def test_converges_from_a_far_start_with_the_stop_rule(self):
        import propagation_fit as pf
        t, J, rec = self.run_search()
        self.assertEqual(rec["status"], "converged", rec)
        self.assertLessEqual(rec["predicted_decrease"], pf.SEARCH_STOP_DECREASE)
        self.assertLessEqual(rec["stages_used"], pf.SEARCH_MAX_STAGES)
        self.assertGreater(rec["m2lnl_start"], 1e4)
        self.assertLess(rec["m2lnl"], 0.1)
        self.assertTrue(np.allclose(t, self.TRUE, atol=1e-3), t)
        self.assertEqual(J.shape, (len(self.X), 3))
        self.assertEqual((pf.SEARCH_DAMPING_START, pf.SEARCH_STOP_DECREASE, pf.SEARCH_MAX_REJECTIONS,
                          pf.SEARCH_MAX_STAGES),
                         (1e-3, 0.1, 6, 20))   # the values committed in VALIDATION.md CRFLUX-N2

    def test_record_mode_replay_one_stage_per_campaign(self):
        """Emulated record mode: an uncached point gives NaN residuals and the barrier stops the run with its
        missing points; each stage needs at most n + 1 points (the trial and its forward differences)."""
        import propagation_fit as pf
        direct = self.run_search()
        cache, missing = {}, set()

        def resid(t):
            key = tuple(repr(float(v)) for v in t)
            if key not in cache:
                missing.add(key)
                return np.full(len(self.X), np.nan)
            return cache[key]

        def barrier(stage):
            if missing:
                raise _Stop(stage, sorted(missing))
        lo, hi = np.array([0.1, 0.01, -1.0]), np.array([5.0, 3.0, 1.0])
        stages = []
        for _ in range(60):
            missing.clear()
            try:
                out = pf._staged_lm(resid, np.array([1.0, 0.3, 0.0]), [1e-4, 1e-4, 1e-4], lo, hi, 20, barrier)
                break
            except _Stop as stop:
                stages.append((stop.stage, len(stop.missing)))
                for key in stop.missing:
                    cache[key] = self.model([float(v) for v in key])
        else:
            self.fail("the replay did not finish")
        self.assertEqual(stages[0], ("search-0", 4))                    # the start and its Jacobian
        self.assertTrue(all(n <= 4 for _, n in stages[1:]), stages)     # one trial and its Jacobian per stage
        self.assertEqual([s for s, _ in stages[1:]], [f"search-{k}" for k in range(1, len(stages))])
        self.assertEqual(out[0].tolist(), direct[0].tolist())           # bit for bit
        self.assertEqual(out[2]["status"], "converged")
        self.assertLessEqual(len(cache), 4 * (1 + pf.SEARCH_MAX_STAGES))

    def test_stalled_and_capped_searches_fail(self):
        start = np.array([1.0, 0.3, 0.0])

        def worse_everywhere(t):   # any move raises -2 ln L, so every trial is rejected
            return np.array([10.0 if np.array_equal(np.asarray(t), start) else 11.0 + float(np.sum(t))])
        _, _, rec = self.run_search(resid=worse_everywhere)
        self.assertEqual((rec["status"], rec["reason"]), ("failed", "search-stalled"))
        self.assertEqual(rec["stages_used"], 6)
        self.assertTrue(all(not s["accepted"] for s in rec["stages"]))
        self.assertEqual([s["lambda"] for s in rec["stages"]], [1e-3 * 10 ** i for i in range(6)])
        _, _, capped = self.run_search(stages=1)
        self.assertEqual((capped["status"], capped["reason"], capped["stages_used"]),
                         ("failed", "search-stage-cap", 1))

    def replay(self, start, lo, hi):
        """Emulated record mode from an empty cache: (result, [(stage, missing points)])."""
        import propagation_fit as pf
        cache, missing = {}, set()

        def resid(t):
            key = tuple(repr(float(v)) for v in t)
            if key not in cache:
                missing.add(key)
                return np.full(len(self.X), np.nan)
            return cache[key]

        def barrier(stage):
            if missing:
                raise _Stop(stage, sorted(missing))
        stages = []
        for _ in range(60):
            missing.clear()
            try:
                return pf._staged_lm(resid, np.array(start), [1e-4, 1e-4, 1e-4], lo, hi, 20, barrier), stages
            except _Stop as stop:
                stages.append((stop.stage, len(stop.missing)))
                for key in stop.missing:
                    cache[key] = self.model([float(v) for v in key])
        self.fail("the replay did not finish")

    def test_active_bounds_rule_exactly(self):
        """Escalation 67: active exactly when on the upper bound with g < 0 or on the lower bound with g > 0."""
        import propagation_fit as pf
        lo, hi = np.array([0.0] * 7), np.array([1.0] * 7)
        t = np.array([1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.5])
        g = np.array([-1e-9, 1e-9, 0.0, 1e-9, -1e-9, 0.0, -5.0])
        self.assertEqual(pf._active_bounds(t, g, lo, hi), [0, 3])   # outward at hi and at lo; the rest are free
        self.assertEqual(pf._active_bounds(np.array([1.0 - 1e-15]), np.array([-1.0]), [0.0], [1.0]), [])

    def test_minimum_outside_a_bound_converges_and_stops(self):
        """The unconstrained minimum (a = 2) lies above the bound a <= 1.5: the search reaches the bound, holds a there
        (KKT-active) and stops by the projected rule; without the projection the rule could not be met."""
        import propagation_fit as pf
        lo, hi = np.array([0.1, 0.01, -1.0]), np.array([1.5, 3.0, 1.0])
        t, J, rec = pf._staged_lm(self.model, np.array([1.0, 0.3, 0.0]), [1e-4, 1e-4, 1e-4], lo, hi, 20,
                                  lambda stage: None)
        self.assertEqual(rec["status"], "converged", rec)
        self.assertEqual(t[0], 1.5)
        self.assertEqual(rec["held_at_bound"], [0])
        self.assertLessEqual(rec["predicted_decrease"], pf.SEARCH_STOP_DECREASE)
        g = J.T @ self.model(t)
        self.assertLess(g[0], 0)                                         # -ln L still falls beyond the bound
        full = float(g @ np.linalg.pinv(J.T @ J) @ g)
        self.assertGreater(full, pf.SEARCH_STOP_DECREASE)                # the unprojected rule is not met there
        (t2, _, rec2), stages = self.replay([1.0, 0.3, 0.0], lo, hi)
        self.assertEqual(t2.tolist(), t.tolist())                        # record-mode replay, bit for bit
        self.assertEqual(rec2["held_at_bound"], [0])
        self.assertTrue(all(n <= 4 for _, n in stages), stages)

    def test_a_coordinate_on_a_bound_with_an_inward_gradient_is_released(self):
        """Start on the upper bound a = 2.5 with the minimum inside (a = 2): the gradient points inward, so a is free
        at once, leaves the bound and the search converges at the interior minimum with nothing held."""
        import propagation_fit as pf
        lo, hi = np.array([0.1, 0.01, -1.0]), np.array([2.5, 3.0, 1.0])
        t, _, rec = pf._staged_lm(self.model, np.array([2.5, 0.3, 0.0]), [1e-4, 1e-4, 1e-4], lo, hi, 20,
                                  lambda stage: None)
        self.assertEqual(rec["status"], "converged", rec)
        self.assertEqual(rec["stages"][0]["held_at_bound"], [])
        self.assertEqual(rec["held_at_bound"], [])
        self.assertLess(t[0], 2.5)
        self.assertTrue(np.allclose(t, self.TRUE, atol=1e-3), t)

    def test_options(self):
        import propagation_fit as pf
        base = {"search": "staged-lm", "max_restarts": 0, "coordinates": "whitened",
                "noise": {"mode": "declared", "sigma_m2lnl": 1e-6}}
        ok = pf._opt_cfg({"optimizer": base})
        self.assertEqual((ok["search"], ok["search_stages"]), ("staged-lm", 20))
        self.assertEqual(pf._opt_cfg({"optimizer": dict(base, search_stages=5)})["search_stages"], 5)
        for o in (dict(base, search_stages=21), dict(base, search_stages=0), dict(base, max_restarts=1),
                  {"search_stages": 5}, {"search": "none", "max_restarts": 0, "search_stages": 5}):
            with self.assertRaises(pf.FitInputError, msg=o):
                pf._opt_cfg({"optimizer": o})


if HAVE:
    from test_propagation_fit_m1 import M1Base as _M1Base
else:  # pragma: no cover
    _M1Base = unittest.TestCase


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class StagedSearchFit(_M1Base):
    """End to end with G1's isotopic toy (fit-side force field): the staged search from 0.85 x truth, then the
    noise-declared whitened verdict, converges at the truth and records its search."""

    def test_fit_with_the_staged_search_converges(self):
        import copy
        import os
        from unittest import mock

        import propagation_fit as pf
        from test_propagation_fit_g1 import PHI, TRUTH, registry
        from test_propagation_fit_g1 import FitSideModulation as G1Case
        toa = G1Case.provider_side(TRUTH)
        cfg = self.config({"by": "fit"}, ("delta", PHI), TRUTH, toa, signs=(None, None),
                          provider="g1-isotopic-toy-modulating")
        cfg["parameters"]["delta"]["step"] = 1e-4
        cfg["parameters"][PHI]["step"] = 1e-4
        cfg["optimizer"] = {"search": "staged-lm", "max_restarts": 0, "coordinates": "whitened",
                            "noise": {"mode": "declared", "sigma_m2lnl": 1e-8}}
        with mock.patch.dict(os.environ, {"G1_TOY_DECLARATION": "modulating"}):
            res = pf.run(copy.deepcopy(cfg), self.work, registry("modulating"), max_evaluations=400)
        self.assertEqual(res["status"], "ok", res.get("reason"))
        fit = res["fits"][0]
        self.assertEqual(fit["convergence"]["status"], "converged")
        self.assertEqual(fit["start_search"]["status"], "converged")
        self.assertGreaterEqual(fit["start_search"]["stages_used"], 1)
        best = {p["name"]: p["best_fit"] for p in fit["parameters"]}
        self.assertAlmostEqual(best["delta"], TRUTH["delta"], delta=1e-3)
        self.assertAlmostEqual(best[PHI], TRUTH[PHI], delta=1e-2)


if __name__ == "__main__":
    unittest.main()

"""hep-statistics UNC-3: uncertainty_breakdown.py (impacts by refit, ranking, pull-plot data, grouped breakdowns in
both conventions, statistical and systematic components). Fast tier, standard library (Hypothesis optional): the
four-part test set of spec Part B section 7.1 and a property and a metamorphic test (sections 7.2-7.3).

Oracle: a quadratic -ln L = (x - x0)^T C^-1 (x - x0) / 2 with a known covariance C. There the refit impacts equal the
linear ones exactly, +-sigma_k C_mu,k / C_k,k; freezing a group G at theta_hat leaves the conditional variance
C_mu,mu - C_mu,G C_GG^-1 C_G,mu, so the freeze-one component is sqrt(C_mu,G C_GG^-1 C_G,mu); the statistical width is
1 / sqrt(H_mu,mu) (H = C^-1). Tolerances, fixed before the first run: 1e-6 relative (impacts and widths of the Hessian
method; finite-difference Hessian with step 1e-4 on a quadratic), 1e-5 relative (profile widths, bisection to 1e-7 of
the step scale). The agreement with pyhf_nuisance_diagnostics.py is test_uncertainty_breakdown_pyhf.py."""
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
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from core.stats import applicability  # noqa: E402
from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
SCRIPT = SCRIPTS / "uncertainty_breakdown.py"


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"unc3_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TOOL = load_script("uncertainty_breakdown")
REL = 1e-6
REL_PROFILE = 1e-5
NAMES = ("mu", "a", "b", "c")


# ------------------------------------------------------------------------------------------- linear algebra
def inv(m):
    n = len(m)
    a = [list(map(float, r)) + [1.0 if i == j else 0.0 for j in range(n)] for i, r in enumerate(m)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[piv] = a[piv], a[col]
        p = a[col][col]
        a[col] = [v / p for v in a[col]]
        for r in range(n):
            if r != col:
                f = a[r][col]
                a[r] = [v - f * w for v, w in zip(a[r], a[col])]
    return [r[n:] for r in a]


def cov_from(sig, corr):
    return [[corr[i][j] * sig[i] * sig[j] for j in range(len(sig))] for i in range(len(sig))]


def explained(cov, group):
    """C_mu,G C_GG^-1 C_G,mu (indices into cov; the POI is index 0)."""
    sub = inv([[cov[i][j] for j in group] for i in group])
    v = [cov[0][i] for i in group]
    return sum(v[a] * sub[a][b] * v[b] for a in range(len(group)) for b in range(len(group)))


SIG = [0.5, 1.0, 0.8, 1.2]
CORR_MIXED = [[1.0, 0.4, -0.3, 0.2], [0.4, 1.0, 0.5, 0.0], [-0.3, 0.5, 1.0, 0.1], [0.2, 0.0, 0.1, 1.0]]
CORR_ADDITIVE = [[1.0, 0.4, -0.3, 0.2], [0.4, 1.0, 0.0, 0.0], [-0.3, 0.0, 1.0, 0.3], [0.2, 0.0, 0.3, 1.0]]
CORR_STRONG = [[1.0, 0.5, 0.5, 0.0], [0.5, 1.0, 0.8, 0.0], [0.5, 0.8, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
X0 = [1.3, 0.2, -0.4, 0.7]
GROUPS = {"A": ["a"], "B": ["b", "c"]}


def quadratic(cov, x0=X0, names=NAMES, bounds=None, cut=None):
    """ms.from_callable model with -ln L = d^T C^-1 d / 2; bounds {name: (lo, hi)}; cut (name, value): +inf where
    that parameter is >= value (a refit there fails)."""
    h = inv(cov)
    n = len(names)

    def nll(th):
        if cut is not None and th[names.index(cut[0])] >= cut[1]:
            return math.inf
        d = [t - x for t, x in zip(th, x0)]
        return 0.5 * sum(d[i] * h[i][j] * d[j] for i in range(n) for j in range(n))
    rows = []
    for k, name in enumerate(names):
        r = {"name": name, "role": "poi" if k == 0 else "nuisance", "init": 0.0}
        lo, hi = (bounds or {}).get(name, (None, None))
        if lo is not None:
            r["lower"] = lo
        if hi is not None:
            r["upper"] = hi
        rows.append(r)
    return ms.from_callable(nll, rows)


def options(doc=None):
    return applicability.parse_options(doc) if doc else applicability.read_options(None)


def run_impacts(model, prefit=None, opts=None):
    eng = TOOL.Engine(model)
    ctx = TOOL._ctx("impacts", opts or options())
    out = TOOL.impacts(eng, prefit or {}, ctx)
    return ctx.finish(out)


def run_breakdown(model, groups=GROUPS, method="hessian", stat_definition="frozen-at-postfit", stat_free=(),
                  prefit=None, opts=None):
    eng = TOOL.Engine(model)
    ctx = TOOL._ctx("breakdown", opts or options())
    out = TOOL.breakdown(eng, prefit or {}, groups, method, stat_definition, list(stat_free), ctx)
    return ctx.finish(out)


def ledger(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


def card(n_sr=(60.0, 45.0), n_cr=210.0, parameters=None, poisson=False):
    """A valid model card (adapters/pyhf-combine/assets/model_card.py), builtin binned-poisson likelihood."""
    jes = {"type": "constrained-normalization", "parameter": "jes"}
    doc = {"poi": "mu", "ensemble": "conditional-fluctuated-aux", "signal_contamination": "modeled",
           "channels": [{"name": "SR", "role": "signal-region", "observed": list(n_sr)},
                        {"name": "CR", "role": "control-region", "observed": [n_cr]}],
           "samples": [{"name": "signal", "channel": "SR", "yields": [10.0, 5.0],
                        "modifiers": [{"type": "poi", "parameter": "mu"},
                                      {"type": "constrained-normalization", "parameter": "lumi"}]},
                       {"name": "signal", "channel": "CR", "yields": [1.0],
                        "modifiers": [{"type": "poi", "parameter": "mu"},
                                      {"type": "constrained-normalization", "parameter": "lumi"}]},
                       {"name": "bkg", "channel": "SR", "yields": [40.0, 38.0],
                        "modifiers": [{"type": "free-normalization", "parameter": "k_bkg"},
                                      dict(jes, hi=1.12, lo=0.9)]},
                       {"name": "bkg", "channel": "CR", "yields": [200.0],
                        "modifiers": [{"type": "free-normalization", "parameter": "k_bkg"},
                                      dict(jes, hi=1.03, lo=0.98)]}],
           "constraints": [{"parameter": "lumi", "kind": "auxiliary-measurement", "aux_id": "lumi-run2",
                            "form": "gaussian", "width": 0.05},
                           {"parameter": "jes", "kind": "auxiliary-measurement", "aux_id": "jes-calib",
                            "form": "gaussian"}]}
    if poisson:
        doc["samples"].append({"name": "fake", "channel": "SR", "yields": [6.0, 4.0],
                               "modifiers": [{"type": "constrained-normalization", "parameter": "k_fake"}]})
        doc["constraints"].append({"parameter": "k_fake", "kind": "auxiliary-measurement", "aux_id": "fake-cr",
                                   "form": "poisson", "width": 0.2})
    if parameters is not None:
        doc["parameters"] = parameters
    return doc


def cli(op, model_doc, *args, groups=None, prefit=None, applicability_doc=None):
    with tempfile.TemporaryDirectory() as scratch_dir:
        d = Path(scratch_dir)
        (d / "model.json").write_text(json.dumps(model_doc), encoding="utf-8")
        extra = ["--model", str(d / "model.json")]
        for flag, doc, name in (("--groups", groups, "groups"), ("--prefit", prefit, "prefit"),
                                ("--applicability", applicability_doc, "app")):
            if doc is not None:
                p = d / f"{name}.json"
                p.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
                extra += [flag, str(p)]
        res = subprocess.run([sys.executable, str(SCRIPT), op, *extra, *args], capture_output=True, text=True,
                             timeout=300)
    return res.returncode, json.loads(res.stdout)


# ------------------------------------------------------------------------------------------------- oracle
class QuadraticOracle(unittest.TestCase):
    def setUp(self):
        self.cov = cov_from(SIG, CORR_MIXED)

    def close(self, a, b, rel=REL, msg=None):
        self.assertLessEqual(abs(a - b), rel * max(1.0, abs(b)), msg or f"{a} != {b}")

    def test_impacts_by_refit_equal_the_linear_ones(self):
        out = run_impacts(quadratic(self.cov))
        self.assertEqual(out["status"], "ok")
        self.close(out["best_fit"]["poi_hat"], X0[0])
        self.close(out["best_fit"]["poi_sigma_hessian"], SIG[0])
        rows = {r["name"]: r for r in out["nuisances"]}
        for k, name in enumerate(NAMES[1:], start=1):
            r = rows[name]
            want = self.cov[0][k] / math.sqrt(self.cov[k][k])
            self.close(r["sigma_postfit"], SIG[k])
            self.close(r["theta_hat"], X0[k])
            for key, sign in (("postfit_up", 1), ("postfit_down", -1)):
                self.close(r["impacts"][key], sign * want)
                self.close(r["impacts_hessian_approximation"][key], sign * want)
                self.assertEqual(r["refit_status"][key], "ok")
        want_rank = sorted(NAMES[1:], key=lambda n: -abs(self.cov[0][NAMES.index(n)]) / SIG[NAMES.index(n)])
        self.assertEqual(out["ranking"], want_rank)
        self.assertEqual([p["name"] for p in out["pull_plot"]], want_rank)
        self.assertIsNone(out["seed"])
        self.assertIn("never ranked", out["conventions"]["impact_hessian_approximation"])

    def test_prefit_impacts_pulls_and_constraints(self):
        prefit = {n: {"centre": 0.3, "sigma": 2.0, "form": "declared"} for n in NAMES[1:]}
        out = run_impacts(quadratic(self.cov), prefit)
        self.assertEqual(ledger(out)["prefit-widths-declared"]["result"], "pass")
        for r in out["nuisances"]:
            k = NAMES.index(r["name"])
            self.close(r["pull"], (X0[k] - 0.3) / 2.0)
            self.close(r["constraint"], SIG[k] / 2.0)
            for key, sign in (("prefit_up", 1), ("prefit_down", -1)):
                self.close(r["impacts"][key], sign * 2.0 * self.cov[0][k] / self.cov[k][k])

    def test_breakdown_equals_the_conditional_variances(self):
        out = run_breakdown(quadratic(self.cov))
        self.assertEqual(out["status"], "ok", out.get("warnings"))
        total = SIG[0]
        self.close(out["total"]["symmetric"], total)
        for g, idx in (("A", [1]), ("B", [2, 3])):
            comp = out["freeze_one"][g]["symmetric"]
            self.close(comp["squared_difference"], explained(self.cov, idx))
            self.close(comp["component"], math.sqrt(explained(self.cov, idx)))
        stat = 1.0 / math.sqrt(inv(self.cov)[0][0])
        self.close(out["statistical"]["width"]["symmetric"], stat)
        self.close(out["systematic_total"]["symmetric"]["component"], math.sqrt(total ** 2 - stat ** 2))
        seq = out["sequential"]
        self.close(seq["given"]["components"]["A"]["symmetric"]["component"], math.sqrt(explained(self.cov, [1])))
        self.close(seq["reversed"]["components"]["B"]["symmetric"]["component"],
                   math.sqrt(explained(self.cov, [2, 3])))
        for order in ("given", "reversed"):        # the sequential components telescope to the total
            parts = [c["symmetric"]["squared_difference"] for c in seq[order]["components"].values()]
            rem = seq[order]["remainder_all_groups_frozen"]["symmetric"]
            self.close(math.fsum(parts) + rem ** 2, total ** 2)
            self.close(rem, stat)

    def test_profile_widths_equal_the_hessian_widths_on_a_quadratic(self):
        out = run_breakdown(quadratic(self.cov), method="profile")
        self.assertEqual(out["status"], "ok")
        for side in ("up", "down"):
            self.close(out["total"][side], SIG[0], REL_PROFILE)
            self.close(out["freeze_one"]["B"][side]["component"], math.sqrt(explained(self.cov, [2, 3])), REL_PROFILE)
        self.assertEqual(ledger(out)["profile-bracketed"]["result"], "pass")
        self.assertNotIn("hessian-pd", ledger(out))

    def test_statistics_only_fit(self):
        prefit = {n: {"centre": 0.0, "sigma": 1.0, "form": "declared"} for n in NAMES[1:]}
        out = run_breakdown(quadratic(self.cov), stat_definition="stat-only-fit", prefit=prefit)
        h = inv(self.cov)
        mu_cond = X0[0] - sum(h[0][k] * (0.0 - X0[k]) for k in (1, 2, 3)) / h[0][0]
        self.close(out["statistical"]["poi_hat_stat_only"], mu_cond)
        self.close(out["statistical"]["width"]["symmetric"], 1.0 / math.sqrt(h[0][0]))
        self.assertEqual(out["statistical"]["nominal_centres"], {"a": 0.0, "b": 0.0, "c": 0.0})

    def test_stat_free_parameter_stays_free_in_the_statistical_component(self):
        out = run_breakdown(quadratic(self.cov), groups={"A": ["a"], "B": ["b"]}, stat_free=["c"])
        self.close(out["statistical"]["width"]["symmetric"], math.sqrt(self.cov[0][0] - explained(self.cov, [1, 2])))
        self.assertEqual(ledger(out)["groups-cover-nuisances"]["result"], "pass")


class NonAdditivity(unittest.TestCase):
    """Spec acceptance: a non-additive example written as a test; the difference is reported, never adjusted."""

    def test_uncorrelated_groups_close(self):
        cov = cov_from(SIG, CORR_ADDITIVE)
        out = run_breakdown(quadratic(cov))
        clo = out["closure"]["symmetric"]
        self.assertAlmostEqual(clo["ratio_quadrature_sum_to_total"], 1.0, delta=1e-6)
        self.assertEqual(ledger(out)["breakdown-closure"]["result"], "pass")

    def test_correlated_groups_report_the_difference(self):
        cov = cov_from(SIG, CORR_STRONG)
        out = run_breakdown(quadratic(cov))
        comps = {g: explained(cov, idx) for g, idx in (("A", [1]), ("B", [2, 3]))}
        stat2 = 1.0 / inv(cov)[0][0]
        want_diff = cov[0][0] - (comps["A"] + comps["B"] + stat2)
        clo = out["closure"]["symmetric"]
        self.assertAlmostEqual(clo["difference"], want_diff, delta=1e-6)
        self.assertGreater(abs(want_diff), 0.05 * cov[0][0])          # strongly non-additive by construction
        for g in comps:                                                 # components are not rescaled to close
            self.assertAlmostEqual(out["freeze_one"][g]["symmetric"]["squared_difference"], comps[g], delta=1e-6)
        item = ledger(out)["breakdown-closure"]
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertEqual(out["status"], "ok")
        self.assertTrue(any(w.startswith("breakdown-closure") for w in out["warnings"]))
        art = out["artifact_uncertainty_breakdown"]
        self.assertEqual(art["method"], "group-freeze")
        self.assertEqual(art["order"], ["A", "B"])
        self.assertEqual(art["closure"]["freeze_one_with_statistical"]["symmetric"]["difference"], clo["difference"])

    def test_closure_threshold_override_is_recorded(self):
        cov = cov_from(SIG, CORR_STRONG)
        opts = options({"overrides": [{"condition": "breakdown-closure", "value": 0.9,
                                       "justification": "test: a known correlated example"}]})
        out = run_breakdown(quadratic(cov), opts=opts)
        item = ledger(out)["breakdown-closure"]
        self.assertEqual(item["result"], "pass")
        self.assertEqual(item["override"]["value"], 0.9)
        self.assertEqual(item["override"]["default"], 0.05)

    def test_negative_squared_difference_is_null_not_clipped(self):
        """mu width exp(a/2) from -ln L = (mu - 1)^2 exp(-a) / 2 + a^2 / 2: at the nominal a = 1 of a statistics-only
        fit the width exceeds the total (a = 0 at the best fit), so sigma_total^2 - sigma_stat^2 < 0."""
        def nll(th):
            return 0.5 * (th[0] - 1.0) ** 2 * math.exp(-th[1]) + 0.5 * th[1] ** 2
        model = ms.from_callable(nll, [{"name": "mu", "role": "poi", "init": 0.0},
                                       {"name": "a", "role": "nuisance", "init": 0.0}])
        out = run_breakdown(model, groups={"A": ["a"]}, stat_definition="stat-only-fit",
                            prefit={"a": {"centre": 1.0, "sigma": 1.0, "form": "declared"}})
        sys_tot = out["systematic_total"]["symmetric"]
        self.assertIsNone(sys_tot["component"])
        self.assertAlmostEqual(sys_tot["squared_difference"], 1.0 - math.e, delta=1e-5)
        item = ledger(out)["quadrature-difference-nonnegative"]
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertIn("statistical symmetric", item["evidence"]["negative"])


class NonQuadraticOracle(unittest.TestCase):
    """Analytic oracles where the quadratic approximation is wrong (review r1 N1, N2), tolerance 1e-5 relative (fixed
    before the first run; the fits and the finite-difference Hessian are the error sources)."""
    K = 0.3

    def close(self, a, b, rel=1e-5):
        self.assertLessEqual(abs(a - b), rel * max(1.0, abs(b)), f"{a} != {b}")

    def test_refit_impacts_differ_from_the_linear_ones(self):
        """-ln L = (mu - g(a))^2 / (2 s^2) + a^2 / 2 + b^2 / 2 with g(a) = a + K a^2: best fit mu = a = 0,
        C_aa = 1 and C_mu,a = 1 (g'(0) = 1), so the linear impacts of a are +-1 while the refits give the conditional
        mu_hat(a = +-1) = g(+-1) = +-1 + K exactly."""
        s2, k = 0.25, self.K

        def nll(th):
            mu, a, b = th
            return (mu - a - k * a * a) ** 2 / (2 * s2) + 0.5 * a * a + 0.5 * b * b
        model = ms.from_callable(nll, [{"name": "mu", "role": "poi", "init": 0.1},
                                       {"name": "a", "role": "nuisance", "init": 0.1},
                                       {"name": "b", "role": "nuisance", "init": 0.1}])
        out = run_impacts(model)
        self.assertEqual(out["status"], "ok")
        row = next(r for r in out["nuisances"] if r["name"] == "a")
        self.close(row["sigma_postfit"], 1.0)
        self.close(row["impacts"]["postfit_up"], 1.0 + k)
        self.close(row["impacts"]["postfit_down"], -1.0 + k)
        self.close(row["impacts_hessian_approximation"]["postfit_up"], 1.0)
        self.close(row["impacts_hessian_approximation"]["postfit_down"], -1.0)

    def test_profile_widths_are_asymmetric(self):
        """-ln L = u(mu)^2 / (2 sigma^2) + a^2 / 2 with u(mu) = mu + K mu^2: the Hessian width is sigma; the profile
        crossings u(mu) = +-sigma give up = (-1 + sqrt(1 + 4 K sigma)) / (2 K), down = (1 - sqrt(1 - 4 K sigma)) / (2 K)."""
        sig, k = 0.5, self.K

        def nll(th):
            mu, a = th
            return (mu + k * mu * mu) ** 2 / (2 * sig * sig) + 0.5 * a * a
        model = ms.from_callable(nll, [{"name": "mu", "role": "poi", "init": 0.1},
                                       {"name": "a", "role": "nuisance", "init": 0.1}])
        out = run_breakdown(model, groups={"A": ["a"]}, method="profile")
        self.assertEqual(out["status"], "ok", out.get("warnings"))
        up = (-1 + math.sqrt(1 + 4 * k * sig)) / (2 * k)
        down = (1 - math.sqrt(1 - 4 * k * sig)) / (2 * k)
        self.close(out["total"]["up"], up)
        self.close(out["total"]["down"], down)
        self.assertGreater(out["total"]["down"] - out["total"]["up"], 0.05)
        out_h = run_breakdown(model, groups={"A": ["a"]})
        self.close(out_h["total"]["symmetric"], sig)


class BuiltinCard(unittest.TestCase):
    def test_impacts_on_a_card(self):
        code, out = cli("impacts", card())
        self.assertEqual(code, 0, out)
        self.assertEqual(out["prefit_source"], "card")
        rows = {r["name"]: r for r in out["nuisances"]}
        self.assertEqual(set(rows), {"lumi", "jes", "k_bkg"})
        self.assertIsNone(rows["k_bkg"]["sigma_prefit"])
        self.assertNotIn("prefit_up", rows["k_bkg"]["impacts"])
        self.assertEqual(rows["jes"]["sigma_prefit"], 1.0)
        self.assertAlmostEqual(rows["jes"]["pull"], rows["jes"]["theta_hat"], delta=1e-12)
        self.assertEqual(out["ranking"][0], "jes")
        self.assertEqual(ledger(out)["prefit-widths-declared"]["result"], "pass")
        for r in out["nuisances"]:                                  # signs kept, up and down separate
            self.assertLess(r["impacts"]["postfit_up"] * r["impacts"]["postfit_down"], 0)
        self.assertEqual(out["model"]["implementation"], {"kind": "builtin", "ref": "binned-poisson"})
        self.assertIn("trace", out)

    def test_poisson_constraint_is_flagged(self):
        code, out = cli("impacts", card(poisson=True))
        self.assertEqual(code, 0, out)
        row = next(r for r in out["nuisances"] if r["name"] == "k_fake")
        self.assertEqual((row["centre"], row["sigma_prefit"]), (1.0, 0.2))
        self.assertIn("Poisson constraint", row["note"])

    def test_poisson_prefit_width_scales_with_the_auxiliary_datum(self):
        """Poisson(tau a | tau f), tau = 1 / w^2: the curvature width at f = a is w sqrt(a) (review r1 N3)."""
        doc = card(poisson=True)
        model = ms.from_document(doc)
        k = [model.names[i] for i, _, _ in iv._card(model).constraints].index("k_fake")
        aux = list(model.blocks["aux"])
        aux[k] = 2.25
        table = TOOL.prefit_from_card(ms.from_document(card(poisson=True), dataset={"aux": aux}))
        self.assertEqual(table["k_fake"]["centre"], 2.25)
        self.assertAlmostEqual(table["k_fake"]["sigma"], 0.2 * 1.5, delta=1e-12)
        aux[k] = 0.0
        self.assertIsNone(TOOL.prefit_from_card(ms.from_document(card(poisson=True), dataset={"aux": aux}))
                          ["k_fake"]["sigma"])

    def test_breakdown_on_a_card_with_prefit_override(self):
        code, out = cli("breakdown", card(), groups={"norm": ["k_bkg"], "exp": ["lumi", "jes"]},
                        prefit={"k_bkg": {"centre": 1.0, "sigma": None}})
        self.assertEqual(code, 0, out)
        self.assertEqual(out["prefit_source"], "card+prefit-file")
        self.assertEqual(out["artifact_uncertainty_breakdown"]["order"], ["norm", "exp"])
        code, out = cli("breakdown", card(), "--stat-definition", "stat-only-fit",
                        groups={"norm": ["k_bkg"], "exp": ["lumi", "jes"]}, prefit={"k_bkg": {"centre": 1.0,
                                                                                           "sigma": None}})
        self.assertEqual(code, 0, out)
        self.assertEqual(out["statistical"]["nominal_centres"], {"k_bkg": 1.0, "lumi": 0.0, "jes": 0.0})


# ------------------------------------------------------------------------------------- negative benchmarks
class Rejections(unittest.TestCase):
    G = {"norm": ["k_bkg"], "exp": ["lumi", "jes"]}

    def rejected(self, op, *args, **kw):
        code, out = cli(op, kw.pop("model_doc", card()), *args, **kw)
        self.assertEqual(code, 2, out)
        self.assertEqual(out["status"], "rejected")
        return out["error"]

    def test_bad_groups(self):
        self.assertIn("disjoint", self.rejected("breakdown", groups={"x": ["jes"], "y": ["jes", "lumi"]}))
        self.assertIn("not a free nuisance", self.rejected("breakdown", groups={"x": ["mu"]}))
        self.assertIn("not a free nuisance", self.rejected("breakdown", groups={"x": ["nope"]}))
        self.assertIn("non-empty list", self.rejected("breakdown", groups={"x": []}))
        self.assertIn("non-empty JSON object", self.rejected("breakdown", groups={}))
        self.assertIn("non-empty JSON object", self.rejected("breakdown", groups=["jes"]))
        self.assertIn("not JSON", self.rejected("breakdown", groups="{not json"))

    def test_bad_prefit(self):
        self.assertIn("not a parameter", self.rejected("impacts", prefit={"nope": {"centre": 0, "sigma": 1}}))
        self.assertIn("positive", self.rejected("impacts", prefit={"jes": {"centre": 0, "sigma": 0}}))
        self.assertIn("keys centre and sigma", self.rejected("impacts", prefit={"jes": {"width": 1}}))
        self.assertIn("finite number", self.rejected("impacts", prefit={"jes": {"centre": "0", "sigma": 1}}))
        self.assertIn("JSON object", self.rejected("impacts", prefit=[1]))

    def test_statistical_definition_inputs(self):
        # k_bkg is a free normalization: no nominal centre, so a statistics-only fit cannot fix it
        self.assertIn("nominal centre", self.rejected("breakdown", "--stat-definition", "stat-only-fit", groups=self.G))
        self.assertIn("counted twice", self.rejected("breakdown", "--stat-free", "k_bkg", groups=self.G))
        self.assertIn("not a free nuisance", self.rejected("breakdown", "--stat-free", "mu", groups=self.G))

    def test_model_and_overrides(self):
        self.assertIn("model", self.rejected("impacts", model_doc={"channels": []}))
        self.assertIn("poi-declared", self.rejected("impacts", "--poi", "nope"))
        self.assertIn("no such applicability condition",
                      self.rejected("impacts", applicability_doc={"overrides": [{"condition": "nope", "value": 1}]}))
        self.assertIn("not overridable", self.rejected(
            "impacts", applicability_doc={"overrides": [{"condition": "hessian-pd", "value": 1}]}))

    def test_missing_model_file_and_help(self):
        res = subprocess.run([sys.executable, str(SCRIPT), "impacts", "--model", "/nonexistent/model.json"],
                             capture_output=True, text=True, timeout=300)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(json.loads(res.stdout)["status"], "rejected")
        res = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True, timeout=300)
        self.assertEqual(res.returncode, 0)
        self.assertIn("impacts", res.stdout)


class RefusalsAndFailures(unittest.TestCase):
    def test_flat_direction_fails_the_fit(self):
        def nll(th):
            return 0.5 * (th[0] - 1.0) ** 2 + 0.0 * th[1]
        model = ms.from_callable(nll, [{"name": "mu", "role": "poi", "init": 0.0},
                                       {"name": "z", "role": "nuisance", "init": 0.0}])
        out = run_impacts(model)                    # the fit diagnostics already see the singular direction
        self.assertEqual((out["status"], ledger(out)["fit-converged"]["result"]), ("failed", "fail"))

    def test_hessian_not_positive_definite_refuses(self):
        model = quadratic(cov_from(SIG, CORR_MIXED))
        with mock.patch.object(TOOL.Engine, "covariance", lambda self, x, frozen=(), watch=None: (None, list(self.free))):
            for out in (run_impacts(model), run_breakdown(model)):
                item = ledger(out)["hessian-pd"]
                self.assertEqual((item["result"], item["action"]), ("fail", "none"))
                self.assertEqual(out["status"], "refused")

    def test_failed_refit_fails_the_run(self):
        cov = cov_from(SIG, CORR_MIXED)
        out = run_impacts(quadratic(cov, cut=("a", 0.9)))       # theta_hat_a + sigma_a = 1.2 lies in the cut
        self.assertEqual(out["status"], "failed")
        self.assertEqual(ledger(out)["refits-converged"]["result"], "fail")
        row = next(r for r in out["nuisances"] if r["name"] == "a")
        self.assertIsNone(row["impacts"]["postfit_up"])
        self.assertEqual(row["refit_status"]["postfit_up"], "failed")
        self.assertIn("a postfit_up", [f["fit"] for f in out["failures"]])
        out = run_breakdown(quadratic(cov, cut=("a", 0.9)), stat_definition="stat-only-fit",
                            prefit={n: {"centre": 2.0, "sigma": 1.0, "form": "declared"} for n in NAMES[1:]})
        self.assertEqual(out["status"], "failed")
        self.assertIn("statistics-only fit", ledger(out)["refits-converged"]["evidence"]["failed"])
        self.assertIsNone(out["statistical"]["width"])

    def test_failed_global_fit(self):
        bad = iv.Fit([0.0] * 4, math.nan, False, ["not_converged"])
        with mock.patch.object(TOOL.iv, "_bounded_fit", lambda *a, **k: bad):
            out = run_impacts(quadratic(cov_from(SIG, CORR_MIXED)))
        self.assertEqual(out["status"], "failed")
        self.assertEqual(ledger(out)["fit-converged"]["result"], "fail")
        self.assertNotIn("nuisances", out)

    def test_invalid_boundary_stop_fails_boundary_minimum(self):
        bad = iv.Fit([0.0] * 4, 1.0, False, ["boundary_not_a_minimum"], {0: "lower"})
        with mock.patch.object(TOOL.iv, "_bounded_fit", lambda *a, **k: bad):
            out = run_breakdown(quadratic(cov_from(SIG, CORR_MIXED)))
        self.assertEqual(out["status"], "failed")
        self.assertEqual(ledger(out)["boundary-minimum"]["result"], "fail")

    def test_boundary_minimum_is_summarized_and_regular_mle_warns(self):
        cov = cov_from(SIG, CORR_MIXED)
        out = run_impacts(quadratic(cov, x0=[-0.5, 0.2, -0.4, 0.7], bounds={"mu": (0.0, None)}))
        led = ledger(out)
        self.assertEqual((led["boundary-minimum"]["result"], led["boundary-minimum"].get("summary")), ("pass", True))
        self.assertEqual((led["regular-mle"]["result"], led["regular-mle"]["action"]), ("fail", "warned"))

    def test_refit_on_a_bound_is_flagged_not_reported(self):
        """Review r1 B1: mu >= 0 with mu_hat = 0.1; the shifts that pull mu below 0 end on the bound. Their cut-off
        shifts (-0.1 against the true -0.2 and -0.15) are kept beside a null impact, never reported or ranked."""
        cov = cov_from(SIG, CORR_MIXED)
        out = run_impacts(quadratic(cov, x0=[0.1, 0.2, -0.4, 0.7], bounds={"mu": (0.0, None)}))
        led = ledger(out)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(led["regular-mle"]["result"], "pass")
        self.assertEqual((led["refits-interior"]["result"], led["refits-interior"]["action"]), ("fail", "warned"))
        self.assertIn("a postfit_down", led["refits-interior"]["evidence"]["refits"])
        self.assertIn("b postfit_up", led["refits-interior"]["evidence"]["refits"])
        rows = {r["name"]: r for r in out["nuisances"]}
        self.assertIsNone(rows["a"]["impacts"]["postfit_down"])
        self.assertEqual(rows["a"]["refit_status"]["postfit_down"], "at-bound")
        cut = rows["a"]["impacts_cut_at_bound"]["postfit_down"]
        self.assertAlmostEqual(cut["shift"], -0.1, delta=1e-6)
        self.assertEqual(cut["at_bound"], ["mu"])
        self.assertIsNone(rows["b"]["impacts"]["postfit_up"])
        want = cov[0][1] / math.sqrt(cov[1][1])                         # the interior side is still the oracle
        self.assertAlmostEqual(rows["a"]["impacts"]["postfit_up"], want, delta=1e-6)
        for r in out["pull_plot"]:
            self.assertNotIn(-0.1, [round(v, 6) for v in (r["postfit_up"], r["postfit_down"]) if v is not None])

    def test_statistics_only_fit_on_a_bound_gives_no_width(self):
        cov = cov_from(SIG, CORR_MIXED)
        prefit = {"a": {"centre": -3.0, "sigma": 1.0}, "b": {"centre": 3.0, "sigma": 1.0},
                  "c": {"centre": -2.0, "sigma": 1.0}}
        out = run_breakdown(quadratic(cov, x0=[0.1, 0.2, -0.4, 0.7], bounds={"mu": (0.0, None)}),
                            stat_definition="stat-only-fit", prefit=prefit)
        stat = out["statistical"]
        self.assertIsNone(stat["width"])
        self.assertIsNone(stat["poi_hat_stat_only"])
        self.assertEqual(stat["cut_at_bound"]["at_bound"], ["mu"])
        self.assertAlmostEqual(stat["cut_at_bound"]["poi_hat"], 0.0, delta=1e-9)
        item = ledger(out)["refits-interior"]
        self.assertEqual((item["result"], item["evidence"]["refits"]), ("fail", ["statistics-only fit"]))
        self.assertIsNone(out["systematic_total"]["symmetric"]["component"])
        self.assertEqual(ledger(run_breakdown(quadratic(cov)))["refits-interior"]["result"], "pass")

    def test_failed_fit_with_a_parameter_on_a_bound_blames_fit_converged(self):
        """Review r1 N6: a failure for another reason is not a boundary-minimum failure."""
        bad = iv.Fit([0.0] * 4, 1.0, False, ["not_converged"], {0: "lower"})
        with mock.patch.object(TOOL.iv, "_bounded_fit", lambda *a, **k: bad):
            out = run_impacts(quadratic(cov_from(SIG, CORR_MIXED)))
        led = ledger(out)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(led["fit-converged"]["result"], "fail")
        self.assertNotEqual(led.get("boundary-minimum", {}).get("result"), "fail")

    def test_unbracketed_profile_width_fails(self):
        params = [{"name": "mu", "role": "poi", "init": 1.0, "lower": -5.0, "upper": 2.0},
                  {"name": "k_bkg", "role": "nuisance", "init": 1.0, "lower": 0.0},
                  {"name": "lumi", "role": "nuisance", "init": 0.0, "constraint": "lumi-run2"},
                  {"name": "jes", "role": "nuisance", "init": 0.0, "constraint": "jes-calib"}]
        code, out = cli("breakdown", card(parameters=params), "--sigma-method", "profile",
                        groups={"norm": ["k_bkg"], "exp": ["lumi", "jes"]})
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(ledger(out)["profile-bracketed"]["result"], "fail")
        self.assertIn("total", ledger(out)["profile-bracketed"]["evidence"]["not_bracketed"])

    def test_warnings(self):
        cov = cov_from(SIG, CORR_MIXED)
        out = run_impacts(quadratic(cov, bounds={"a": (-0.5, None)}))
        led = ledger(out)
        self.assertEqual(led["prefit-widths-declared"]["action"], "warned")          # no pre-fit widths given
        self.assertEqual(led["shift-inside-bounds"]["action"], "warned")
        row = next(r for r in out["nuisances"] if r["name"] == "a")
        self.assertIsNone(row["impacts"]["postfit_down"])
        self.assertEqual(row["refit_status"]["postfit_down"], "outside-bounds")
        self.assertEqual(out["status"], "ok")
        out = run_breakdown(quadratic(cov), groups={"A": ["a"]})
        item = ledger(out)["groups-cover-nuisances"]
        self.assertEqual((item["action"], item["evidence"]["ungrouped"]), ("warned", ["b", "c"]))


# ---------------------------------------------------------------------------------- label and ledger propagation
class LedgerPropagation(unittest.TestCase):
    def test_every_operation_prints_its_ledger(self):
        for op, kw, method in (("impacts", {}, "refit-impacts"),
                               ("breakdown", {"groups": {"norm": ["k_bkg"], "exp": ["lumi", "jes"]}},
                                "group-freeze-breakdown")):
            code, out = cli(op, card(), **kw)
            self.assertEqual(code, 0, out)
            own = [i for i in out["assumption_ledger"] if i["source"] == f"applicability:{method}"]
            self.assertTrue(own, op)
            self.assertIn("fit-converged", [i["name"] for i in own])
            self.assertIn("model-spec", {i["source"] for i in out["assumption_ledger"]})   # the model's own items

    def test_ledger_and_breakdown_reach_the_artifact_and_the_gate(self):
        model = card()
        groups = {"norm": ["k_bkg"], "exp": ["lumi"]}                  # jes ungrouped: a warning to carry
        code, out = cli("breakdown", model, groups=groups)
        self.assertEqual(code, 0, out)
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="asymptotic", test_statistic="t-mu",
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["synthetic"], backend=None, poi=["mu"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id="unc3", objective="UNC-3",
                            created="2026-12-10")
        art = ra.build(out, a, None)
        ext = art["extension"]
        self.assertEqual(json.dumps(ext["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        self.assertEqual(ext["uncertainty_breakdown"], out["artifact_uncertainty_breakdown"])
        from contracts.validate import publication_gate, validate_artifact
        rep = validate_artifact(art)
        self.assertFalse([f for f in rep.findings if f.severity == "error"], [f.message for f in rep.findings])
        summary = [i["name"] for i in publication_gate(art)["ledger_summary"]]
        self.assertIn("groups-cover-nuisances", summary)

    def test_failed_status_reaches_the_artifact(self):
        cov = cov_from(SIG, CORR_MIXED)
        out = run_impacts(quadratic(cov, cut=("a", 0.9)))
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="asymptotic", test_statistic="t-mu",
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["synthetic"], backend=None, poi=["mu"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id="unc3f", objective="UNC-3",
                            created="2026-12-10")
        art = ra.build(out, a, None)
        self.assertIn("failed", art["status"])
        self.assertEqual(art["extension"]["fit_status"], "failed")


# ------------------------------------------------------------------------------- property and metamorphic
class PropertyAndMetamorphic(unittest.TestCase):
    def test_breakdown_properties_on_random_covariances(self):
        """For any covariance: freeze-one components lie in [0, sigma_total], equal sqrt(C_mu,G C_GG^-1 C_G,mu), and
        the sequential components telescope to sigma_total^2 in both orders."""
        try:
            from hypothesis import given, settings, strategies as st
        except ImportError:
            self.skipTest("Hypothesis not installed")
        unit = st.floats(min_value=-1.0, max_value=1.0)

        @settings(max_examples=15, deadline=None)
        @given(st.lists(unit, min_size=12, max_size=12), st.lists(st.floats(min_value=0.3, max_value=3.0),
                                                                    min_size=4, max_size=4))
        def prop(entries, sig):
            # C = L L^T + 0.2 I with a random lower-triangular L: positive definite, any correlation pattern
            lo = [[0.0] * 4 for _ in range(4)]
            it = iter(entries)
            for i in range(4):
                for j in range(i + 1):
                    lo[i][j] = next(it) if not (i == j) else 1.0
            raw = [[sum(lo[i][k] * lo[j][k] for k in range(4)) + (0.2 if i == j else 0.0) for j in range(4)]
                   for i in range(4)]
            d = [math.sqrt(raw[i][i]) for i in range(4)]
            cov = [[raw[i][j] / d[i] / d[j] * sig[i] * sig[j] for j in range(4)] for i in range(4)]
            out = run_breakdown(quadratic(cov))
            total = out["total"]["symmetric"]
            self.assertAlmostEqual(total, sig[0], delta=1e-6 * sig[0])
            for g, idx in (("A", [1]), ("B", [2, 3])):
                comp = out["freeze_one"][g]["symmetric"]["component"]
                self.assertIsNotNone(comp)
                self.assertLessEqual(comp, total * (1 + 1e-9))
                self.assertAlmostEqual(comp ** 2, explained(cov, idx), delta=1e-6 * sig[0] ** 2)
            for order in ("given", "reversed"):
                seq = out["sequential"][order]
                parts = [c["symmetric"]["squared_difference"] for c in seq["components"].values()]
                rem = seq["remainder_all_groups_frozen"]["symmetric"]
                self.assertAlmostEqual(math.fsum(parts) + rem ** 2, total ** 2, delta=1e-6 * total ** 2)
        prop()

    def test_nuisance_rescaling_leaves_impacts_and_breakdown_unchanged(self):
        """Metamorphic (reparametrization a -> c a): post-fit impacts and every POI width are invariant; theta_hat
        and sigma_postfit of a scale by c."""
        cov = cov_from(SIG, CORR_MIXED)
        c = 3.5
        scaled = [row[:] for row in cov]
        for j in range(4):
            scaled[1][j] *= c
            scaled[j][1] *= c
        x0 = list(X0)
        x0[1] *= c
        base_i, sc_i = run_impacts(quadratic(cov)), run_impacts(quadratic(scaled, x0=x0))
        rb = {r["name"]: r for r in base_i["nuisances"]}
        rs = {r["name"]: r for r in sc_i["nuisances"]}
        for name in NAMES[1:]:
            for key in ("postfit_up", "postfit_down"):
                self.assertAlmostEqual(rs[name]["impacts"][key], rb[name]["impacts"][key], delta=1e-6)
        self.assertAlmostEqual(rs["a"]["theta_hat"], c * rb["a"]["theta_hat"], delta=1e-6)
        self.assertAlmostEqual(rs["a"]["sigma_postfit"], c * rb["a"]["sigma_postfit"], delta=1e-6 * c)
        base_b, sc_b = run_breakdown(quadratic(cov)), run_breakdown(quadratic(scaled, x0=x0))
        for g in GROUPS:
            self.assertAlmostEqual(sc_b["freeze_one"][g]["symmetric"]["component"],
                                   base_b["freeze_one"][g]["symmetric"]["component"], delta=1e-6)
        self.assertAlmostEqual(sc_b["statistical"]["width"]["symmetric"],
                               base_b["statistical"]["width"]["symmetric"], delta=1e-6)



# ------------------------------------------------------------------------------- the width_coverage study, fast tier
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "UNC-3"
SEED_KEYS = {"study", "supersedes", "seed", "seed_rule", "seed_disjointness", "failure_policy", "pilot", "disclosure"}


def load_study():
    spec = importlib.util.spec_from_file_location("unc3_width_coverage", STUDY / "width_coverage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class WidthCoverageStudy(unittest.TestCase):
    """A9.6 tier 1 for studies/UNC-3 (review r1 N4): count schema, determinism, partial runs merging, the verdict on
    synthetic counts and the merged-file layout. Seed 7, never a study seed; the preregistrations are only read."""

    @classmethod
    def setUpClass(cls):
        cls.mod = load_study()
        cls.prereg = json.loads((STUDY / "width_coverage2.prereg.json").read_text(encoding="utf-8"))
        cls.small = dict(cls.prereg, seed=7, items=4)

    def test_prereg_follows_the_coverage_rule_and_supersedes_the_first(self):
        p = self.prereg
        c, delta = p["cl"], min(0.03, 0.3 * (1 - p["cl"]))
        self.assertEqual(p["m"], len(self.mod.TESTS))
        self.assertGreaterEqual(p["items"], p["z"] ** 2 * c * (1 - c) / delta ** 2)
        self.assertLessEqual(math.sqrt(c * (1 - c) / p["items"]), 0.01)
        self.assertEqual(p["items"] % p["chunk_size"], 0)
        old = json.loads((STUDY / "width_coverage.prereg.json").read_text(encoding="utf-8"))
        changed = {k for k in set(old) | set(p) if old.get(k) != p.get(k)}
        self.assertLessEqual(changed, SEED_KEYS)
        self.assertNotEqual(old["seed"], p["seed"])
        self.assertIn(p["seed"], range(202633000, 202634000))
        self.assertIn("width_coverage.prereg.json", p["supersedes"])

    def test_partial_runs_merge_to_the_whole_and_repeat(self):
        whole = self.mod.run(self.small, 0, 4)
        self.assertEqual(set(whole), {"toys", "failed", "total_covered", "statistical_covered"})
        self.assertEqual(whole["toys"], 4)
        a, b = self.mod.run(self.small, 0, 1), self.mod.run(self.small, 1, 4)
        self.assertEqual({k: a[k] + b[k] for k in a}, whole)
        self.assertEqual(self.mod.run(self.small, 0, 4), whole)
        for t in self.mod.TESTS:
            self.assertLessEqual(whole[f"{t}_covered"], whole["toys"] - whole["failed"])

    def test_verdict_on_synthetic_counts(self):
        n = self.prereg["items"]
        counts = {"toys": n, "failed": 0, "total_covered": 1640, "statistical_covered": 1567}
        self.assertEqual(self.mod.verdict(self.prereg, counts)["verdict"], "pass")       # 0.6833, 0.6529 >= 0.6527
        self.assertEqual(self.mod.verdict(self.prereg, dict(counts, statistical_covered=1566))["verdict"], "fail")
        self.assertEqual(self.mod.verdict(self.prereg, dict(counts, failed=49))["verdict"], "inconclusive")
        self.assertEqual(self.mod.verdict(self.prereg, dict(counts, failed=48))["verdict"], "pass")
        self.assertEqual(self.mod.verdict(self.prereg, dict(counts, toys=n - 1))["verdict"], "inconclusive")

    def test_verdict_reads_the_batch_campaign_merged_layout(self):
        counts = {"toys": self.prereg["items"], "failed": 0, "total_covered": 1700, "statistical_covered": 1700}
        with tempfile.TemporaryDirectory() as workdir:
            pre = Path(workdir) / "p.json"
            pre.write_text(json.dumps(self.prereg))
            runs = {}
            for name, doc in (("merged", {"status": "complete", "merged": counts, "problems": []}),
                              ("bare", counts),
                              ("partial", {"status": "incomplete", "merged": counts, "problems": ["c0000 missing"]}),
                              ("empty", {"status": "complete", "merged": {}}),
                              ("nested", {"results": counts})):
                m = Path(workdir) / f"{name}.json"
                m.write_text(json.dumps(doc))
                so = io.StringIO()
                with contextlib.redirect_stdout(so), contextlib.redirect_stderr(io.StringIO()):
                    code = self.mod.main(["verdict", "--prereg", str(pre), "--merged", str(m)])
                runs[name] = (code, json.loads(so.getvalue())["verdict"] if so.getvalue() else None)
        self.assertEqual(runs["merged"], (0, "pass"))
        self.assertEqual(runs["bare"], (0, "pass"))
        self.assertEqual(runs["partial"], (1, "inconclusive"))
        self.assertEqual(runs["empty"], (2, None))
        self.assertEqual(runs["nested"], (2, None))

if __name__ == "__main__":
    unittest.main()

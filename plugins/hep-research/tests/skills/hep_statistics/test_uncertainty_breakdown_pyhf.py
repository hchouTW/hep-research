"""hep-statistics UNC-3 acceptance "agreement with the pyhf version on the same model": uncertainty_breakdown.py
against adapters/pyhf-combine/assets/pyhf_nuisance_diagnostics.py on one model card (model_card.to_pyhf gives the
workspace; normsys code4, the pyhf 0.7 default, equals the card's builtin interpolation).

Two tests (spec deviation, A6.1 item 1, agreed by the user 2026-12-10; development record UNC-3, source repository
only):
  RealPyhf    runs only where pyhf, NumPy and SciPy are installed (skipped otherwise, and then unverified here);
  StandIn     always runs where NumPy and SciPy are: pyhf_nuisance_diagnostics.diagnostics() is driven through a
              stand-in "pyhf" module that implements the interface it uses (Workspace, Model.config, logpdf,
              infer.mle.fit) for normfactor and normsys (code4) modifiers with Gaussian constraints, with SciPy
              L-BFGS-B as the optimizer. It checks the conventions and algorithms of the two tools on the same
              likelihood (pulls, constraints, refit impacts, ranking, freeze-one, statistical and sequential
              breakdowns); it does not check pyhf's likelihood itself.
Tolerances, fixed before the first run: POI-scale quantities (impacts, widths, breakdown components) agree within
1e-3 sigma_total absolute; nuisance-scale quantities (theta_hat, sigma_postfit, pull, constraint) within 1e-3 absolute;
the rankings are equal. The two tools use different finite-difference Hessian steps and optimizers, so exact equality
is not expected. No random numbers."""
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
ASSETS = ROOT / "adapters" / "pyhf-combine" / "assets"
SCRIPT = ROOT / "skills" / "hep-statistics" / "scripts" / "uncertainty_breakdown.py"
TOL_POI = 1e-3          # times sigma_total
TOL_NUISANCE = 1e-3

try:
    import numpy as np
    from scipy.optimize import minimize
    HAVE_SCIPY = True
except ImportError:
    HAVE_SCIPY = False
try:
    import pyhf  # noqa: F401
    HAVE_PYHF = HAVE_SCIPY
except ImportError:
    HAVE_PYHF = False

GROUPS = {"norm": ["k_bkg"], "exp": ["lumi", "jes"]}


def card():
    jes = {"type": "constrained-normalization", "parameter": "jes"}
    lumi = {"type": "constrained-normalization", "parameter": "lumi"}
    return {"poi": "mu", "ensemble": "conditional-fluctuated-aux", "signal_contamination": "modeled",
            "channels": [{"name": "SR", "role": "signal-region", "observed": [60.0, 45.0]},
                         {"name": "CR", "role": "control-region", "observed": [210.0]}],
            "samples": [{"name": "signal", "channel": "SR", "yields": [10.0, 5.0],
                         "modifiers": [{"type": "poi", "parameter": "mu"}, dict(lumi)]},
                        {"name": "signal", "channel": "CR", "yields": [1.0],
                         "modifiers": [{"type": "poi", "parameter": "mu"}, dict(lumi)]},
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


def load_isolated(path, name, pyhf_module):
    """Import a file under a private module name with sys.modules["pyhf"] set to pyhf_module during the import
    (restored afterwards; the module keeps its own reference)."""
    saved = sys.modules.get("pyhf", None)
    had = "pyhf" in sys.modules
    sys.modules["pyhf"] = pyhf_module
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        if had:
            sys.modules["pyhf"] = saved
        else:
            sys.modules.pop("pyhf", None)
    return mod


def model_card_module():
    sys.path.insert(0, str(ASSETS))
    try:
        spec = importlib.util.spec_from_file_location("unc3_model_card", ASSETS / "model_card.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(ASSETS))
    return mod


# ------------------------------------------------------------------------------------------ the stand-in
def stand_in_pyhf():
    """A module with the part of the pyhf interface pyhf_nuisance_diagnostics uses (see the module docstring)."""
    from core.stats.model_spec import code4_factor, code4_poly

    class FailedMinimization(Exception):
        pass

    class Config:
        def __init__(self, spec, meas):
            mods = {}
            for ch in spec["channels"]:
                for s in ch["samples"]:
                    for m in s["modifiers"]:
                        mods[m["name"]] = m["type"]
            self.par_order = sorted(mods)
            self.par_names = list(self.par_order)
            self.kinds = mods
            conf = meas["config"]
            self.poi_name = conf["poi"]
            self.poi_index = self.par_order.index(self.poi_name)
            given = {p["name"]: p["bounds"][0] for p in conf.get("parameters", []) if "bounds" in p}
            self.bounds = [list(given.get(n, [0.0, 10.0] if mods[n] == "normfactor" else [-5.0, 5.0]))
                           for n in self.par_order]

        def param_set(self, name):
            constrained = self.kinds[name] == "normsys"
            return types.SimpleNamespace(n_parameters=1, constrained=constrained, auxdata=[0.0] if constrained else [],
                                         pdf_type="normal" if constrained else None,
                                         sigmas=[1.0] if constrained else None)

        def par_slice(self, name):
            i = self.par_order.index(name)
            return slice(i, i + 1)

        def suggested_fixed(self):
            return [False] * len(self.par_order)

        def suggested_init(self):
            return [1.0 if self.kinds[n] == "normfactor" else 0.0 for n in self.par_order]

        def suggested_bounds(self):
            return [tuple(b) for b in self.bounds]

    class Model:
        def __init__(self, spec, meas):
            self.config = Config(spec, meas)
            idx = self.config.par_order.index
            self.samples, self.nbins, self.offsets = [], 0, {}
            for ch in spec["channels"]:
                self.offsets[ch["name"]] = self.nbins
                self.nbins += len(ch["samples"][0]["data"])
                for s in ch["samples"]:
                    mods = []
                    for m in s["modifiers"]:
                        if m["type"] == "normfactor":
                            mods.append(("scale", idx(m["name"]), None))
                        else:
                            hi, lo = m["data"]["hi"], m["data"]["lo"]
                            mods.append(("code4", idx(m["name"]), (hi, lo, code4_poly(hi, lo))))
                    self.samples.append((self.offsets[ch["name"]], list(s["data"]), mods))
            self.constrained = [i for i, n in enumerate(self.config.par_order)
                                if self.config.kinds[n] == "normsys"]
            self.config.nmaindata = self.nbins
            self.config.auxdata_order = [self.config.par_order[i] for i in self.constrained]

        def expected(self, q):
            nu = [0.0] * self.nbins
            for off, ys, mods in self.samples:
                f = 1.0
                for kind, i, extra in mods:
                    f *= q[i] if kind == "scale" else code4_factor(q[i], *extra)
                for k, y in enumerate(ys):
                    nu[off + k] += f * y
            return nu

        def expected_actualdata(self, q):
            return np.array(self.expected(q))

        def logpdf(self, q, pyhf_data):
            q = [float(v) for v in q]
            main, aux = list(pyhf_data[:self.nbins]), list(pyhf_data[self.nbins:])
            val = 0.0
            for n, v in zip(main, self.expected(q)):
                if not v > 0:
                    return np.array([-np.inf])
                val += n * math.log(v) - v - math.lgamma(n + 1.0)
            for a, i in zip(aux, self.constrained):
                val += -0.5 * (a - q[i]) ** 2 - 0.5 * math.log(2 * math.pi)
            return np.array([val])

    class Workspace:
        def __init__(self, spec):
            self.spec = spec

        def model(self, measurement_name=None, **_settings):
            meas = self.spec["measurements"][0] if measurement_name is None else next(
                m for m in self.spec["measurements"] if m["name"] == measurement_name)
            return Model(self.spec, meas)

        def observation_vector(self, model):
            obs = {o["name"]: o["data"] for o in self.spec["observations"]}
            main = [v for ch in self.spec["channels"] for v in obs[ch["name"]]]
            return main + [0.0] * len(model.constrained)

    setattr(Workspace, "data", Workspace.observation_vector)   # pyhf's name for it (Workspace.data(model))

    def fit(pyhf_data, model, init_pars=None, fixed_params=None, return_fitted_val=False):
        init = np.array(init_pars if init_pars is not None else model.config.suggested_init(), float)
        fixed = list(fixed_params if fixed_params is not None else model.config.suggested_fixed())
        free = [i for i, f in enumerate(fixed) if not f]
        bounds = [model.config.suggested_bounds()[i] for i in free]

        def nll(x):
            q = init.copy()
            q[free] = x
            return -float(model.logpdf(q, pyhf_data)[0])
        r = minimize(nll, init[free], method="L-BFGS-B", bounds=bounds,
                     options={"ftol": 1e-15, "gtol": 1e-11, "maxiter": 20000})
        if not r.success and not np.isfinite(r.fun):
            raise FailedMinimization(r.message)
        q = init.copy()
        q[free] = r.x
        return (q, 2.0 * r.fun) if return_fitted_val else q

    mod = types.ModuleType("pyhf")
    mod.__version__ = "stand-in (UNC-3 test)"
    mod.set_backend = lambda *a, **k: None
    mod.optimize = types.SimpleNamespace(scipy_optimizer=lambda **k: None)
    mod.Workspace = Workspace
    mod.infer = types.SimpleNamespace(mle=types.SimpleNamespace(fit=fit))
    mod.exceptions = types.SimpleNamespace(InvalidSpecification=ValueError, FailedMinimization=FailedMinimization)
    return mod


# ------------------------------------------------------------------------------------------- comparison
def run_tool(op, *args):
    with tempfile.TemporaryDirectory() as scratch_dir:
        d = Path(scratch_dir)
        (d / "card.json").write_text(json.dumps(card()), encoding="utf-8")
        (d / "groups.json").write_text(json.dumps(GROUPS), encoding="utf-8")
        extra = ["--groups", str(d / "groups.json")] if op == "breakdown" else []
        res = subprocess.run([sys.executable, str(SCRIPT), op, "--model", str(d / "card.json"), *extra, *args],
                             capture_output=True, text=True, timeout=300)
    assert res.returncode == 0, res.stdout + res.stderr
    return json.loads(res.stdout)


class Agreement:
    """Mixin: self.ref is the pyhf_nuisance_diagnostics output on the same card, with GROUPS."""

    @classmethod
    def compare_setup(cls):
        cls.imp = run_tool("impacts")
        cls.bd = run_tool("breakdown")
        cls.sigma = cls.ref["best_fit"]["poi_sigma_hessian"]

    def poi_close(self, a, b, what):
        self.assertIsNotNone(a, what)
        self.assertIsNotNone(b, what)
        self.assertLessEqual(abs(a - b), TOL_POI * self.sigma, f"{what}: {a} vs {b}")

    def nuisance_close(self, a, b, what):
        self.assertLessEqual(abs(a - b), TOL_NUISANCE, f"{what}: {a} vs {b}")

    def test_status(self):
        self.assertEqual(self.ref["status"], "ok", self.ref["failures"])
        self.assertEqual((self.imp["status"], self.bd["status"]), ("ok", "ok"))

    def test_best_fit(self):
        self.poi_close(self.imp["best_fit"]["poi_hat"], self.ref["best_fit"]["poi_hat"], "poi_hat")
        self.poi_close(self.imp["best_fit"]["poi_sigma_hessian"], self.sigma, "sigma_total")

    def test_pulls_constraints_and_impacts(self):
        ours = {r["name"]: r for r in self.imp["nuisances"]}
        theirs = {r["name"]: r for r in self.ref["nuisances"]}
        self.assertEqual(set(ours), set(theirs))
        for name, t in theirs.items():
            o = ours[name]
            self.nuisance_close(o["theta_hat"], t["theta_hat"], f"{name} theta_hat")
            self.nuisance_close(o["sigma_postfit"], t["sigma_postfit"], f"{name} sigma_postfit")
            for key in ("pull", "constraint"):
                self.assertEqual(key in o, key in t, f"{name} {key}")
                if key in t:
                    self.nuisance_close(o[key], t[key], f"{name} {key}")
            self.assertEqual(set(o["impacts"]), set(t["impacts"]), name)
            for key, v in t["impacts"].items():
                self.poi_close(o["impacts"][key], v, f"{name} {key}")

    def test_ranking(self):
        self.assertEqual(self.imp["ranking"], self.ref["ranking"])

    def test_breakdown(self):
        ref = self.ref["breakdown"]
        self.poi_close(self.bd["total"]["symmetric"], ref["sigma_total"], "total")
        for g in GROUPS:
            self.poi_close(self.bd["freeze_one"][g]["symmetric"]["component"], ref["freeze_one"][g], f"freeze-one {g}")
            for order in ("given", "reversed"):
                self.poi_close(self.bd["sequential"][order]["components"][g]["symmetric"]["component"],
                               ref["sequential"][order][g], f"sequential {order} {g}")
        self.poi_close(self.bd["statistical"]["width"]["symmetric"], ref["sigma_stat_all_frozen"], "statistical")
        ratio = self.bd["closure"]["symmetric"]["ratio_quadrature_sum_to_total"]
        self.assertAlmostEqual(ratio, ref["closure"]["ratio_to_total"], delta=TOL_POI)


@unittest.skipUnless(HAVE_SCIPY, "NumPy or SciPy not installed: the stand-in agreement is unverified")
class StandIn(Agreement, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        diag = load_isolated(ASSETS / "pyhf_nuisance_diagnostics.py", "unc3_diag_stand_in", stand_in_pyhf())
        spec = model_card_module().to_pyhf(card())
        cls.ref, cls.code = diag.diagnostics(spec, groups=GROUPS)
        cls.compare_setup()

    def test_stand_in_was_used(self):
        self.assertEqual(self.ref["pyhf_version"], "stand-in (UNC-3 test)")
        self.assertEqual(self.code, 0)


@unittest.skipUnless(HAVE_PYHF, "pyhf, NumPy or SciPy not installed: agreement with real pyhf is unverified here")
class RealPyhf(Agreement, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pyhf as real
        diag = load_isolated(ASSETS / "pyhf_nuisance_diagnostics.py", "unc3_diag_real", real)
        spec = model_card_module().to_pyhf(card())
        cls.ref, cls.code = diag.diagnostics(spec, groups=GROUPS)
        cls.compare_setup()


if __name__ == "__main__":
    unittest.main()

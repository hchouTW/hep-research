"""The guarded exact inverse CDFs of the toy chain (core/simcal/toy.py: `_poisson_ppf`, `Binomial.sample`): the fast
path force-enabled through the in-process test hook gives scipy's ppf bit for bit on a dense grid and on adversarial
u, the guard catches a deliberately wrong candidate, its recompute count equals this module's own predicate, invalid
arguments and an unlisted (scipy version, machine) pair go to scipy, and every toy-chain consumer (the bootstrap V_data,
`reference`, the registered toy evaluators, generated data, validation and closure runs, a toy fit through
simcal_fit.py) is identical with the fast path on and off. The worker test splits arrays over
HEP_SIMCAL_PPF_WORKERS processes (1 against up to 4 workers, and 16 capped at the CPU affinity).

Standalone (the run behind a listed version pair, recorded in simcal-performance.md):
  python tests/core/test_simcal_toy_ppf.py --adversarial [--full]
prints one JSON object: the interpreter's scipy/numpy/python versions, platform.machine(), the point and pass counts
per kind, and status passed|failed (exit 0|1). --full uses every CDF value in range instead of a sample (the slow tier
does the same, HEP_SLOW_TESTS=1)."""
from __future__ import annotations

import contextlib
import io
import json
import os
import platform
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import scipy
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "core"))

from core.simcal import evaluator as E  # noqa: E402
from core.simcal import toy  # noqa: E402
from core.simcal import toy_problem as TP  # noqa: E402

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
ULP_STEPS = 1000                                   # the 2^-53 (one-ulp) grid within +-1000 steps of each CDF value
OUTSIDE = 1.0001e-6                                # points just outside the band, F(k)(1 +- OUTSIDE)

POISSON_MU = [0.0, 1e-300, 1e-200, 1e-3, 0.3, 2.5, 17.0, 150.0, 333.3, 2000.0, 1e4]
POISSON_OUT_OF_RANGE = [1e4 * (1 + 1e-12), 2e4]
BINOM_NP = [(0.0, 0.3), (1.0, 0.5), (7.0, 0.25), (80.0, 0.25), (400.0, 0.25), (5000.0, 1e-3), (1e4, 0.5),
            (1e6, 0.25), (1e6, 1e-6), (1e6, 0.999), (50.0, 0.0), (50.0, 1.0)]
BINOM_OUT_OF_RANGE = [(1e6 + 1, 0.25), (3e6, 0.5)]
BINOM_INVALID = [(10.5, 0.3), (-1.0, 0.3), (10.0, 1.2), (10.0, -0.1), (np.nan, 0.3), (10.0, np.nan), (np.inf, 0.3),
                 (10.0, np.inf)]
POISSON_INVALID = [np.nan, -1.0, np.inf, -np.inf]
U_SPECIAL = [0.0, 5e-324, 1e-300, 2.0 ** -53, 0.5, 1 - 2.0 ** -53, np.nextafter(1.0, 0.0), 1.0, 1.5, -0.1, -0.0,
             np.nan, np.inf, -np.inf]


# ------------------------------------------------------------------ helpers
def scipy_ppf(kind, u, args):
    """The plain call of the base code (toy.py before WP4)."""
    if kind == "poisson":
        return stats.poisson.ppf(u, np.maximum(args[0], 1e-300)).astype(float)
    return stats.binom.ppf(u, *args).astype(float)


def kernel(kind, u, args):
    return toy._poisson_ppf(u, args[0]) if kind == "poisson" else toy._binom_ppf(u, *args)


def cdf(kind, k, args):
    if kind == "poisson":
        return stats.poisson.cdf(k, np.maximum(args[0], 1e-300))
    return stats.binom.cdf(k, *args)


def guarded(kind, u, args) -> np.ndarray:
    """This module's own predicate of spec WP4 item 3, from scipy's ppf and cdf: True where the element must be
    recomputed. Written independently of toy.ppf_guard."""
    u = np.asarray(u, float)
    with np.errstate(invalid="ignore"):
        k = scipy_ppf(kind, u, args)
        f_lo, f_hi = cdf(kind, k - 1, args), cdf(kind, k, args)
        ok = np.isfinite(u) & (u > 0) & (u < 1)
        if kind == "poisson":
            mu = np.maximum(args[0], 1e-300) + np.zeros_like(u)
            ok &= np.isfinite(mu) & (mu >= 1e-300) & (mu <= 1e4)
        else:
            n, p = (np.asarray(a, float) + np.zeros_like(u) for a in args)
            ok &= np.isfinite(n) & (n >= 0) & (n <= 1e6) & (n == np.floor(n)) & np.isfinite(p) & (p >= 0) & (p <= 1)
        accept = (ok & (f_lo < u) & (u <= f_hi)
                  & ~(np.abs(u - f_lo) <= 1e-6 * f_lo) & ~(np.abs(u - f_hi) <= 1e-6 * f_hi)
                  & ~(f_lo < 1e-12) & ~(1 - f_hi < 1e-12))
    return ~accept


@contextlib.contextmanager
def fast(shift=0, force=True):
    """The fast path force-enabled through the test hook (force=False: the version gate decides)."""
    old = toy.PPF_TEST_HOOK
    toy.PPF_TEST_HOOK = hook = toy.PpfTestHook(force=force, shift=shift)
    try:
        yield hook
    finally:
        toy.PPF_TEST_HOOK = old


@contextlib.contextmanager
def plain():
    """The fast path off whatever the version list says."""
    old = toy.PPF_TEST_HOOK
    toy.PPF_TEST_HOOK = None
    try:
        with mock.patch.object(toy, "PPF_FAST_PAIRS", frozenset()):
            yield
    finally:
        toy.PPF_TEST_HOOK = old


def bits(a) -> bytes:
    a = np.asarray(a)
    return a.dtype.str.encode() + str(a.shape).encode() + a.tobytes()


def same(a, b, path="") -> list:
    """Paths where two nested results differ (arrays and floats bit for bit)."""
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return [f"{path}: keys {sorted(map(str, set(a) ^ set(b)))}"]
        return [d for k in a for d in same(a[k], b[k], f"{path}/{k}")]
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        if len(a) != len(b):
            return [f"{path}: length"]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in same(x, y, f"{path}[{i}]")]
    if isinstance(a, (np.ndarray, np.generic, float)) or isinstance(b, (np.ndarray, np.generic, float)):
        aa, bb = np.asarray(a), np.asarray(b)
        if aa.dtype == object or bb.dtype == object:
            return [] if np.array_equal(aa, bb) else [path]
        return [] if bits(aa) == bits(bb) else [path]
    if hasattr(a, "__dict__") and hasattr(b, "__dict__") and type(a) is type(b):
        return same(vars(a), vars(b), path)
    if callable(a) and callable(b):
        return []
    return [] if a == b else [path]


def adversarial_points(kind, args, n_k, rng):
    """{set name: u array} for one parameter point: the one-ulp grid within +-1000 steps of n_k CDF values (all of
    them in the band), the points F(k)(1 +- 1.0001e-6) for those CDF values (outside it), a dense grid, and the special
    u."""
    lo, hi = scipy_ppf(kind, np.array([1e-15, 1 - 1e-15]), args)
    lo, hi = (0.0, 0.0) if not np.isfinite(lo) else (max(lo - 2, 0.0), hi + 2 if np.isfinite(hi) else lo + 2)
    ks = np.unique(np.round(np.linspace(lo, hi, min(n_k, int(hi - lo) + 1))))
    f = cdf(kind, ks, args)
    f = f[(f > 0) & (f < 1)]
    j = np.arange(-ULP_STEPS, ULP_STEPS + 1)
    ulp = (f[:, None] + j[None, :] * np.spacing(f)[:, None]).ravel()
    ulp = ulp[(ulp > 0) & (ulp < 1)]
    out = np.concatenate([f * (1 + OUTSIDE), f * (1 - OUTSIDE)])
    out = out[(out > 0) & (out < 1)]
    dense = (np.arange(4000) + 0.5) / 4000
    return {"ulp": ulp, "outside": out, "dense": np.concatenate([dense, rng.random(4000)]),
            "special": np.array(U_SPECIAL, float)}


def run_adversarial(full: bool = False, seed: int = 20261205) -> dict:
    """The adversarial test over every parameter point: identity with scipy, the guard's counts against the
    predicate, the band recomputed, points outside the band accepted, wrong candidates caught. Returns a report."""
    rng = np.random.default_rng(seed)
    n_k = 400 if full else 12
    report = {"scipy": scipy.__version__, "numpy": np.__version__, "python": platform.python_version(),
              "machine": platform.machine(), "listed": toy.ppf_fast_listed(), "full": full, "kinds": {}, "failures": []}
    points = [("poisson", (mu,)) for mu in POISSON_MU + POISSON_OUT_OF_RANGE + POISSON_INVALID] + \
             [("binom", np_) for np_ in BINOM_NP + BINOM_OUT_OF_RANGE + BINOM_INVALID]
    for kind, args in points:
        r = report["kinds"].setdefault(kind, {"points": 0, "identical": 0, "accepted": 0, "recomputed": 0,
                                              "predicate_guarded": 0, "band_points": 0, "band_accepted": 0,
                                              "outside_points": 0, "outside_accepted": 0, "wrong_candidate_points": 0,
                                              "wrong_candidate_accepted": 0, "wrong_candidate_identical": 0})
        sets = adversarial_points(kind, args, n_k, rng)
        for name, u in sets.items():
            if not u.size:
                continue
            ref = scipy_ppf(kind, u, args)
            pred = guarded(kind, u, args)
            with fast() as h:
                got = kernel(kind, u, args)
            acc, rec = h.accepted[kind], h.recomputed[kind]
            r["points"] += u.size
            same_bits = bits(got) == bits(ref)
            r["identical"] += u.size if same_bits else int(np.sum((got == ref) | (np.isnan(got) & np.isnan(ref))))
            r["accepted"] += acc
            r["recomputed"] += rec
            r["predicate_guarded"] += int(pred.sum())
            tag = f"{kind}{tuple(float(a) for a in args)}/{name}"
            if not same_bits:
                report["failures"].append(f"{tag}: not identical to scipy")
            if rec != int(pred.sum()) or acc + rec != u.size:
                report["failures"].append(f"{tag}: recomputed {rec}, predicate {int(pred.sum())}")
            if name == "ulp":
                r["band_points"] += u.size
                r["band_accepted"] += acc
                if acc or not pred.all():
                    report["failures"].append(f"{tag}: a point within the band was accepted")
            if name == "outside":
                r["outside_points"] += u.size
                r["outside_accepted"] += acc
            for shift in (1, -1):
                with fast(shift=shift) as hw:
                    wrong = kernel(kind, u, args)
                r["wrong_candidate_points"] += u.size
                r["wrong_candidate_accepted"] += hw.accepted[kind]
                r["wrong_candidate_identical"] += u.size if bits(wrong) == bits(ref) else 0
                if hw.accepted[kind] or bits(wrong) != bits(ref):
                    report["failures"].append(f"{tag}: a wrong candidate (shift {shift}) was not caught")
    for kind, r in report["kinds"].items():
        if not r["outside_accepted"]:
            report["failures"].append(f"{kind}: no point at F(k)(1 +- 1.0001e-6) was accepted")
    report["status"] = "failed" if report["failures"] else "passed"
    return report


# ------------------------------------------------------------------ the guard
class Adversarial(unittest.TestCase):
    """Spec WP4, Validation: identity, the guard's counts, wrong candidates, with the fast path force-enabled."""

    @classmethod
    def setUpClass(cls):
        cls.report = run_adversarial(full=SLOW)

    def test_identical_to_scipy_and_counts_equal_the_predicate(self):
        self.assertEqual(self.report["failures"], [])
        for kind, r in self.report["kinds"].items():
            self.assertEqual(r["identical"], r["points"], kind)
            self.assertEqual(r["recomputed"], r["predicate_guarded"], kind)
            self.assertGreater(r["accepted"], 0, kind)

    def test_every_point_in_the_band_is_recomputed(self):
        for kind, r in self.report["kinds"].items():
            self.assertGreater(r["band_points"], 0, kind)
            self.assertEqual(r["band_accepted"], 0, kind)

    def test_points_just_outside_the_band_are_accepted(self):
        for kind, r in self.report["kinds"].items():
            self.assertGreater(r["outside_accepted"], 0, kind)

    def test_a_wrong_candidate_is_always_caught(self):
        for kind, r in self.report["kinds"].items():
            self.assertEqual(r["wrong_candidate_accepted"], 0, kind)
            self.assertEqual(r["wrong_candidate_identical"], r["wrong_candidate_points"], kind)

    def test_every_k0_element_is_recomputed(self):
        u = np.random.default_rng(3).random(20_000)
        mu = np.full(u.size, 0.7)                           # P(k = 0) = 0.50
        k = scipy_ppf("poisson", u, (mu,))
        with fast() as h:
            got = toy._poisson_ppf(u, mu)
        self.assertEqual(bits(got), bits(k))
        self.assertGreaterEqual(h.recomputed["poisson"], int(np.sum(k == 0)))
        self.assertEqual(h.recomputed["poisson"], int(guarded("poisson", u, (mu,)).sum()))


class ArgumentsAndGate(unittest.TestCase):
    def test_invalid_or_out_of_range_arguments_go_to_scipy(self):
        u = np.random.default_rng(4).random(500)
        cases = [("poisson", (np.full(u.size, m),)) for m in POISSON_INVALID + POISSON_OUT_OF_RANGE]
        cases += [("binom", (np.full(u.size, n), p)) for n, p in BINOM_INVALID + BINOM_OUT_OF_RANGE]
        for kind, args in cases:
            with self.subTest(kind=kind, args=float(np.ravel(args[0])[0])):
                with fast() as h:
                    got = kernel(kind, u, args)
                self.assertEqual(bits(got), bits(scipy_ppf(kind, u, args)))
                self.assertEqual((h.accepted[kind], h.recomputed[kind]), (0, u.size))

    def test_mixed_arrays_keep_valid_elements_on_the_fast_path(self):
        rng = np.random.default_rng(5)
        u = rng.random(3000)
        n = np.floor(rng.uniform(50, 500, u.size))
        n[::7], n[1::11] = np.nan, 10.5
        u[::13] = np.nan
        with fast() as h:
            got = toy._binom_ppf(u, n, 0.25)
        self.assertEqual(bits(got), bits(scipy_ppf("binom", u, (n, 0.25))))
        self.assertEqual(h.recomputed["binom"], int(guarded("binom", u, (n, 0.25)).sum()))
        self.assertGreater(h.accepted["binom"], 0)

    def test_the_version_list_holds_only_the_recorded_pairs(self):
        """Task g4sim-digi WP4: a pair is listed only after its adversarial run is recorded in simcal-performance.md (full
        tier, Slurm job 8206412: scipy 1.16.1 and 1.17.1 on x86_64)."""
        self.assertEqual(toy.PPF_FAST_PAIRS, frozenset({("1.16.1", "x86_64"), ("1.17.1", "x86_64")}))

    def test_an_unlisted_pair_takes_the_plain_path(self):
        u = np.random.default_rng(6).random(2000)
        mu = np.full(u.size, 40.0)
        here = (scipy.__version__, platform.machine())
        for pairs in (frozenset(), frozenset({(here[0], "not-" + here[1]), ("0.0.0", here[1])})):
            with mock.patch.object(toy, "PPF_FAST_PAIRS", pairs), fast(force=False) as h, \
                    mock.patch.object(toy.stats.poisson, "ppf", wraps=toy.stats.poisson.ppf) as spy:
                got = toy._poisson_ppf(u, mu)
            self.assertEqual(bits(got), bits(scipy_ppf("poisson", u, (mu,))))
            self.assertEqual((h.accepted["poisson"], h.recomputed["poisson"], h.slices), (0, 0, []))
            self.assertEqual(spy.call_count, 1)
            self.assertEqual(spy.call_args.args[0].size, u.size)
        with mock.patch.object(toy, "PPF_FAST_PAIRS", frozenset({here})), fast(force=False) as h:
            got = toy._poisson_ppf(u, mu)                   # a listed pair takes the fast path without the hook
        self.assertEqual(bits(got), bits(scipy_ppf("poisson", u, (mu,))))
        self.assertGreater(h.accepted["poisson"], 0)

    def test_the_guard_uses_the_cdf_the_ppf_uses(self):
        """poisson: pdtr; binom: the Boost _binom_cdf of scipy.special._ufuncs, not special.bdtr."""
        import inspect
        from scipy.stats import _discrete_distns as D
        self.assertIn("pdtr(", inspect.getsource(D.poisson_gen._cdf))
        self.assertIn("pdtrik(", inspect.getsource(D.poisson_gen._ppf))
        self.assertIn("_binom_cdf(", inspect.getsource(D.binom_gen._cdf))
        self.assertIn("_binom_ppf(", inspect.getsource(D.binom_gen._ppf))
        from scipy.special import _ufuncs as scu
        k = np.arange(0, 401, dtype=float)
        self.assertEqual(bits(stats.binom.cdf(k, 400, 0.25)), bits(scu._binom_cdf(k, 400.0, 0.25)))
        from scipy import special
        self.assertEqual(bits(stats.poisson.cdf(k, 150.0)), bits(special.pdtr(k, 150.0)))


# ------------------------------------------------------------------ the toy chain on and off
def _small_problem(val=False, exposure=200, mc=2000):
    cal = ["beam1_e_mean", "beam2_e_mean", "beam4_e_mean", "light_e_mean", "light_e_width", "spe_e_mean"]
    vals = ["beam2_e_width", "beam4_e_width"] if val else None
    return TP.ToyProblem(lambda n: toy.build_toy(n, "subgraph"), cal,
                         {"pde": {"bounds": (0.01, 0.99), "prior": (0.2, 0.3)},
                          "gain": {"bounds": (1, 100), "prior": (8, 12)}}, exposure, mc, val_names=vals)


def _on_off(fn):
    """(result on, result off, hook): fn() run with the fast path force-enabled and with it off."""
    with fast() as h:
        on = fn()
    with plain():
        off = fn()
    return on, off, h


class ChainIdentity(unittest.TestCase):
    """The fast path changes no number of the toy chain's consumers (spec WP4, Validation)."""

    def assert_same(self, on, off, hook, kinds=("poisson", "binom")):
        self.assertEqual(same(on, off), [])
        for k in kinds:
            self.assertGreater(hook.accepted[k], 0, f"the fast path did not run for {k}")

    def test_bootstrap_vhat_and_reference(self):
        beta = np.array([0.27, 10.5])

        def go():
            p = _small_problem()
            params, _ = p.params_of(beta)
            return {"vhat": p.bootstrap_vhat(params, 11), "ref": p.reference(beta, beta)}
        self.assert_same(*_on_off(go))

    def test_registered_toy_evaluators_and_generated_data(self):
        thetas = [{}, {"pde": 0.22, "gain": 11.0}, {"light_yield": 90.0, "enf": 1.3}]
        for kind in ("toy-detector", "toy-detector-subgraph", "toy-detector-bimodal"):
            def go(kind=kind):
                ev = E.make({"seeds": {"nominal": 7}, "evaluator": {"kind": kind, "events": 1500}})
                ok = [t for t in thetas if all(n in ev.model.nominal for n in t)] if kind.endswith("bimodal") \
                    else thetas
                return {"evaluate": [ev.evaluate(t) for t in ok],
                        "generate": ev.generate(13, params={**ev.model.nominal, **(ok[-1] if ok else {})})}
            with self.subTest(kind=kind):
                on, off, h = _on_off(go)
                self.assertEqual(same(on, off), [])
                if not kind.endswith("bimodal"):
                    self.assertGreater(h.accepted["poisson"] + h.accepted["binom"], 0)

    def test_declared_chain_evaluator(self):
        spec = {"nodes": [{"id": "src", "kernel": "poisson", "args": {"out": "n", "rate": "rate"}},
                          {"id": "det", "kernel": "binomial", "args": {"out": "k", "n_parent": "n", "prob": "eff"},
                           "parents": ["src"]}],
                "runs": [{"id": "run", "n": 5000}],
                "observables": [{"name": "k_mean", "run": "run", "node": "det", "var": "k"}],
                "nominal": {"rate": 30.0, "eff": 0.4}, "param_nodes": {"rate": ["src"], "eff": ["det"]}}

        def go():
            ev = E.make({"seeds": {"nominal": 3}, "evaluator": {"kind": "chain", "spec": spec}})
            return {"evaluate": [ev.evaluate(t) for t in ({}, {"rate": 33.0}, {"eff": 0.35})],
                    "generate": ev.generate(5, params={"rate": 28.0, "eff": 0.45})}
        self.assert_same(*_on_off(go))

    def test_validation_runs(self):
        truth = np.array([0.26, 10.2])

        def go():
            p = _small_problem(val=True)
            obs = p.simulate(truth, np.random.default_rng(21), nominal=False)
            q = p.with_data(obs)
            return {"observed": obs, "simulate_val": p.simulate_val(truth, np.random.default_rng(22), nominal=False),
                    "h_val": p.h_val(truth), "val": q.val}
        self.assert_same(*_on_off(go))

    @unittest.skipUnless(SLOW, "slow: set HEP_SLOW_TESTS=1")
    def test_closure_runs(self):
        """G8-style closure on the toy chain: pseudo-data at the truth, a fit each (closure.run_point)."""
        from core.simulator_inference import closure as C
        from core.simulator_inference import fit as F
        truth = np.array([0.26, 10.2])

        def go():
            p = _small_problem()

            def make_pseudo(s):
                return p.with_data(p.simulate(truth, np.random.default_rng(100 + s), nominal=False))

            def fit_and_cover(pr, s):
                f = F.iterate(pr, pr.initial_beta())
                err = f.beta[:2] - truth
                return f.converged, err, np.abs(err) <= f.sigma_tot, np.abs(err) <= 1.96 * f.sigma_tot, \
                    {"n": 0, "X": 0}, True
            return C.run_point(make_pseudo, fit_and_cover, 2, range(10))
        self.assert_same(*_on_off(go))

    @unittest.skipUnless(SLOW, "slow: set HEP_SLOW_TESTS=1")
    def test_toy_fit_through_simcal_fit(self):
        """simcal_fit.py fit on the toy-detector fixture (core/simcal/data/toy_detector.json): the same theta-hat,
        intervals (sigma_tot) and gate states with the fast path on and off."""
        script = ROOT / "skills" / "hep-statistics" / "scripts" / "simcal_fit.py"
        import importlib.util
        import tempfile
        spec_ = importlib.util.spec_from_file_location("simcal_fit_wp4", script)
        cli = importlib.util.module_from_spec(spec_)
        spec_.loader.exec_module(cli)
        fx = json.loads((ROOT / "core" / "simcal" / "data" / "toy_detector.json").read_text())
        cal = ["beam1_e_mean", "beam2_e_mean", "beam4_e_mean", "light_e_mean", "light_e_width", "spe_e_mean"]
        bounds = {"pde": ([0.2, 0.3], [0.01, 0.99]), "gain": ([8, 12], [1, 100])}
        contract = dict(fx["contract"])
        contract["parameters"] = [dict(q, sampling_bounds=bounds[q["name"]][0], physical_bounds=bounds[q["name"]][1])
                                  for q in fx["contract"]["parameters"] if q["name"] in bounds]
        contract["observables"] = [{"name": n, "role": "calibration", "block": "gaussian", "link": "log"} for n in cal]
        contract["exposure"] = {"all": 400}
        plan = dict(fx["plan"], evaluator={"kind": "toy-detector", "events": 3000,
                                           "runs": ["beam1", "beam2", "beam4", "light", "spe"]})
        with plain():
            p = TP.ToyProblem(lambda n: toy.build_toy(n, "subgraph"), cal,
                              {"pde": {"bounds": (0.01, 0.99), "prior": (0.2, 0.3)},
                               "gain": {"bounds": (1, 100), "prior": (8, 12)}}, 400, 3000)
            y = np.exp(p.simulate(np.array([0.25, 10.0]), np.random.default_rng(3), nominal=False).y_gauss)
        values = dict(zip(cal, y.tolist()))
        with tempfile.TemporaryDirectory() as d:
            paths = {}
            for name, doc in (("c", {**fx, "contract": contract, "plan": plan}), ("v", values)):
                paths[name] = Path(d) / f"{name}.json"
                paths[name].write_text(json.dumps(doc))

            def go():
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = cli.main(["fit", "--contract", str(paths["c"]), "--values", str(paths["v"])])
                return code, json.loads(buf.getvalue())
            on, off, h = _on_off(go)
        self.assertEqual(same(on, off), [])
        code, out = on
        self.assertIn(out["status"], ("passed", "failed", "incomplete"), out)
        self.assertIn("theta", out["fit"])
        self.assertIn("sigma_tot", out["fit"])
        self.assertIn("G1", out)
        self.assertGreater(h.accepted["poisson"], 0)
        self.assertGreater(h.accepted["binom"], 0)


# ------------------------------------------------------------------ workers (spec WP4 item 6)
class Workers(unittest.TestCase):
    """HEP_SIMCAL_PPF_WORKERS: 1 and up to 4 workers give identical results with the fast path on in every worker;
    16 is capped at the CPU affinity. On a host with more than 5 CPUs (the login host) the test process is first
    restricted to 2 of them, so it starts at most 2 workers; on the 5-CPU Slurm allocation it uses the allocation."""

    @classmethod
    def setUpClass(cls):
        cls.saved_affinity = None
        if hasattr(os, "sched_getaffinity"):
            cpus = sorted(os.sched_getaffinity(0))
            if len(cpus) > 5:
                cls.saved_affinity = set(cpus)
                os.sched_setaffinity(0, set(cpus[:2]))
            cls.cap = len(os.sched_getaffinity(0))
        else:
            cls.cap = os.cpu_count() or 1

    @classmethod
    def tearDownClass(cls):
        pool = toy._PPF_POOL.get("pool")
        if pool is not None:
            pool.shutdown(wait=True)
        toy._PPF_POOL.clear()
        if cls.saved_affinity is not None:
            os.sched_setaffinity(0, cls.saved_affinity)

    def _env(self, n):
        return mock.patch.dict(os.environ, {toy.PPF_WORKERS_ENV: str(n)})

    def test_worker_count_is_capped_at_the_affinity(self):
        with self._env(16):
            self.assertEqual(toy.ppf_workers(), min(16, self.cap))
        with self._env(1):
            self.assertEqual(toy.ppf_workers(), 1)
        for bad in ("0", "-2", "two"):
            with self._env(bad), self.assertRaises(ValueError):
                toy.ppf_workers()

    def test_small_arrays_stay_in_the_process(self):
        u = np.random.default_rng(8).random(toy.PPF_WORKER_MIN - 1)
        with self._env(4), fast() as h:
            toy._poisson_ppf(u, np.full(u.size, 50.0))
        self.assertEqual([s["pid"] for s in h.slices], [os.getpid()])

    def test_one_and_four_workers_identical_and_16_capped(self):
        if self.cap < 2:
            self.skipTest("one CPU: no worker process can run")
        rng = np.random.default_rng(9)
        n = 2 * toy.PPF_WORKER_MIN + 17
        u = rng.random(n)
        mu = rng.uniform(80, 330, n)
        nb = np.floor(mu)
        results = {}
        for w in (1, 4, 16):
            with self._env(w), fast() as h:
                results[w] = (toy._poisson_ppf(u, mu), toy._binom_ppf(u, nb, 0.25))
            want = min(w, self.cap)
            for kind in ("poisson", "binom"):
                sl = [s for s in h.slices if s["kind"] == kind]
                self.assertEqual(len(sl), want, (w, kind))
                self.assertEqual(sum(s["n"] for s in sl), n)
                self.assertTrue(all(s["fast"] and s["accepted"] > 0 for s in sl), sl)
                pids = {s["pid"] for s in sl}
                if want > 1:
                    self.assertNotIn(os.getpid(), pids)
                    self.assertLessEqual(len(pids), want)
                self.assertEqual(h.recomputed[kind] + h.accepted[kind], n)
            self.assertEqual(h.recomputed["poisson"], int(guarded("poisson", u, (mu,)).sum()))
        ref = (scipy_ppf("poisson", u, (mu,)), scipy_ppf("binom", u, (nb, 0.25)))
        for w, r in results.items():
            self.assertEqual([bits(x) for x in r], [bits(x) for x in ref], w)

    def test_workers_follow_the_parent_decision(self):
        """The hook is a module attribute of the parent; spawned workers do not see it, the decision travels."""
        if self.cap < 2:
            self.skipTest("one CPU: no worker process can run")
        u = np.random.default_rng(10).random(toy.PPF_WORKER_MIN + 5)
        mu = np.full(u.size, 120.0)
        with self._env(2), fast(force=False) as h, mock.patch.object(toy, "PPF_FAST_PAIRS", frozenset()):
            off = toy._poisson_ppf(u, mu)                    # plain path, split over workers
        self.assertEqual(bits(off), bits(scipy_ppf("poisson", u, (mu,))))
        self.assertTrue(h.slices and all(not s["fast"] and s["accepted"] == 0 for s in h.slices))
        with self._env(2), fast(shift=1) as h:
            wrong = toy._poisson_ppf(u, mu)                  # the injected candidate travels too, and is caught
        self.assertEqual(bits(wrong), bits(off))
        self.assertEqual(h.accepted["poisson"], 0)

    def test_bootstrap_vhat_with_workers(self):
        if self.cap < 2 or not SLOW:
            self.skipTest("slow: set HEP_SLOW_TESTS=1 (and more than one CPU)")
        beta = np.array([0.27, 10.5])
        out = {}
        for w in (1, 4):
            with self._env(w), fast() as h:
                p = _small_problem(exposure=400)
                params, _ = p.params_of(beta)
                out[w] = p.bootstrap_vhat(params, 11)
            self.assertGreater(h.accepted["binom"], 0)
        with plain():
            p = _small_problem(exposure=400)
            params, _ = p.params_of(beta)
            base = p.bootstrap_vhat(params, 11)
        self.assertEqual(bits(out[1]), bits(base))
        self.assertEqual(bits(out[4]), bits(base))


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="the WP4 adversarial test, standalone")
    ap.add_argument("--adversarial", action="store_true", help="run the adversarial test and print a JSON report")
    ap.add_argument("--full", action="store_true", help="every CDF value in range (the slow tier's set)")
    args, rest = ap.parse_known_args(argv)
    if not args.adversarial:
        unittest.main(argv=[sys.argv[0], *rest])
        return 0
    rep = run_adversarial(full=args.full)
    print(json.dumps(rep, indent=1))
    return 0 if rep["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())

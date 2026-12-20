"""hep-statistics R5b: the fixed-kernel random-walk Metropolis loop of core/stats/mcmc.py (random_walk_metropolis),
shared by the three domain-bound samplers that had their own copy of it: metropolis_posterior of
core/simcal/interval.py, bayes_diagnostics.py demo_sampler and propagation_fit.py run_posterior.

Golden tests: each reference below is the loop of that sampler as it was before the merge (FORK b73d9d431, copied
verbatim apart from the function wrapper). The merged code must give the same draws bit for bit (array bytes and
float equality, never a tolerance) for several seeds, dimensions and burn-in lengths; the kernel's own contract
(rejection outside the box without a density call or a uniform draw, kept states from keep_from on, copies) is
tested beside it.
"""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False


# ----------------------------------------------------------------- the loops before the merge (FORK b73d9d431)
def old_simcal_draws(log_post, x0, scale, n, seed_int, chains):
    rng = np.random.default_rng(seed_int)
    d = x0.size
    draws = []
    for _ in range(chains):
        x = x0 + scale * rng.normal(size=d)
        lp = log_post(x)
        ch = []
        for _ in range(n):
            y = x + scale * rng.normal(size=d)
            ly = log_post(y)
            if math.log(rng.uniform()) < ly - lp:
                x, lp = y, ly
            ch.append(x.copy())
        draws.append(np.array(ch[n // 2:]))
    return draws


def old_demo_sampler(n, b, chains, draws, seed, step=1.0, burn=1000):
    rng = np.random.default_rng(seed)
    out = np.empty((chains, draws))

    def logp(s):
        return -np.inf if s < 0 else (n * math.log(s + b) if n > 0 else 0.0) - (s + b)
    for c in range(chains):
        s = rng.exponential(1.0 + n)
        lp = logp(s)
        for i in range(burn + draws):
            prop = s + step * rng.normal()
            lq = logp(prop)
            if math.log(rng.random()) < lq - lp:
                s, lp = prop, lq
            if i >= burn:
                out[c, i - burn] = s
    return out


def old_box_sampler(chi2, z_hat, L, lo, hi, chains_n, steps, burn, seed):
    """propagation_fit.py run_posterior's loop, with sf.chi2(z, None, aux) as chi2(z) and sf.lo/hi as lo/hi."""
    rng = np.random.default_rng(seed)
    draws = np.zeros((chains_n, steps - burn, len(z_hat)))
    outside, accepted = 0, 0
    for c in range(chains_n):
        z = np.clip(z_hat + 2.0 * L @ rng.normal(size=len(z_hat)) / 2.38, lo, hi)
        lp = -0.5 * chi2(z)
        for s in range(steps):
            prop_z = z + L @ rng.normal(size=len(z))
            if np.any(prop_z < lo) or np.any(prop_z > hi):
                outside += 1
            else:
                lp_new = -0.5 * chi2(prop_z)
                if math.log(rng.uniform()) < lp_new - lp:
                    z, lp = prop_z, lp_new
                    accepted += 1
            if s >= burn:
                draws[c, s - burn] = z
    return draws, outside, accepted


def new_box_sampler(chi2, z_hat, L, lo, hi, chains_n, steps, burn, seed):
    """The merged run_posterior loop (same statements as propagation_fit.py after R5b)."""
    from core.stats.mcmc import random_walk_metropolis
    rng = np.random.default_rng(seed)
    draws = np.zeros((chains_n, steps - burn, len(z_hat)))
    outside, accepted = 0, 0
    for c in range(chains_n):
        z = np.clip(z_hat + 2.0 * L @ rng.normal(size=len(z_hat)) / 2.38, lo, hi)
        run = random_walk_metropolis(lambda v: -0.5 * chi2(v), z, -0.5 * chi2(z), steps, rng,
                                     lambda v, g: v + L @ g.normal(size=len(v)), keep_from=burn,
                                     inside=lambda v: not (np.any(v < lo) or np.any(v > hi)))
        outside, accepted = outside + run["outside"], accepted + run["accepted"]
        if run["kept"]:
            draws[c] = run["kept"]
    return draws, outside, accepted


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class SimcalPosterior(unittest.TestCase):
    def test_draws_and_summary_unchanged(self):
        from core.simulator_inference import fit as F
        from core.simcal import interval as Iv
        cases = [(lambda x: -0.5 * float(x @ x), np.zeros(2), np.ones(2), 400, 3, 4),
                 (lambda x: -0.5 * float(((x - 1.0) / 0.3) @ ((x - 1.0) / 0.3)), np.array([0.5]), np.array([0.2]),
                  301, 11, 3),
                 (lambda x: -abs(float(x[0])) - 0.5 * float(x[1:] @ x[1:]), np.zeros(3), np.array([1.0, 0.5, 2.0]),
                  250, "17", 2)]
        for log_post, x0, scale, n, seed, chains in cases:
            with self.subTest(n=n, seed=seed):
                old = old_simcal_draws(log_post, x0, scale, n, F._seed_int(seed), chains)
                D = np.stack(old)
                flat = D.reshape(-1, x0.size)
                q = np.quantile(flat, [0.16, 0.84, 0.025, 0.975], axis=0)
                expected = {"label": "credible-interval", "method": "mcmc", "rhat": Iv.split_rhat(D).tolist(),
                            "ess": Iv.bulk_ess(D).tolist(), "c68": q[:2].T.tolist(), "c95": q[2:].T.tolist(),
                            "priors": {"t": "declared"}, "flags": ["bayesian"], "frequentist_coverage_claim": False}
                got = Iv.metropolis_posterior(log_post, x0, scale, n, seed, chains=chains,
                                              priors_declared={"t": "declared"})
                self.assertEqual(got, expected)


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class DemoSampler(unittest.TestCase):
    def test_draws_unchanged(self):
        sys.path.insert(0, str(SCRIPTS))
        import bayes_diagnostics as bd
        for args in [(0, 0.0, 4, 500, 11), (3, 1.2, 2, 300, 5), (12, 0.5, 3, 200, 9)]:
            for kw in ({}, {"step": 0.4, "burn": 50}, {"burn": 0}):
                with self.subTest(args=args, kw=kw):
                    self.assertEqual(bd.demo_sampler(*args, **kw).tobytes(), old_demo_sampler(*args, **kw).tobytes())


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class BoxSampler(unittest.TestCase):
    def test_draws_and_counts_unchanged(self):
        rng = np.random.default_rng(7)
        for d, steps, burn, seed in [(2, 400, 200, 1), (3, 301, 0, 2), (1, 50, 50, 3), (4, 200, 120, 4)]:
            a = rng.normal(size=(d, d))
            cov = a @ a.T + d * np.eye(d)
            L = np.linalg.cholesky((2.38 ** 2 / d) * cov + 1e-12 * np.eye(d))
            inv = np.linalg.inv(cov)
            z_hat = rng.normal(size=d)
            lo, hi = z_hat - 1.5, z_hat + 2.0          # a box that the proposals leave often

            def chi2(v, _m=z_hat, _i=inv):
                r = v - _m
                return float(r @ _i @ r)
            with self.subTest(d=d, steps=steps, burn=burn):
                fork_run = old_box_sampler(chi2, z_hat, L, lo, hi, 3, steps, burn, seed)
                merged_run = new_box_sampler(chi2, z_hat, L, lo, hi, 3, steps, burn, seed)
                self.assertEqual(merged_run[0].tobytes(), fork_run[0].tobytes())
                self.assertEqual(merged_run[1:], fork_run[1:])
                self.assertGreater(fork_run[1], 0)        # the box branch is exercised


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class RunPosterior(unittest.TestCase):
    """propagation_fit.py run_posterior itself (not a transcription), with its surrogate, response-model reuse test
    and diagnostics replaced by stubs, against the FORK loop old_box_sampler: the draws handed to diagnose, the
    outside-box count, the acceptance and the burn-in (step-8 review SF1)."""

    def test_posterior_draws_and_counts_unchanged(self):
        import types
        from unittest import mock
        sys.path.insert(0, str(SCRIPTS))
        import propagation_fit as pf
        nan = float("nan")
        shapes = [lambda z: float(z @ z), lambda z: nan if z[0] > 0.5 else float(z @ z),
                  lambda z: math.inf if z[0] < -0.3 else float(z @ z)]
        for d in (2, 3):
            a = np.random.default_rng(d).normal(size=(d, d))
            cov = a @ a.T + np.eye(d)
            for shape_i, fn in enumerate(shapes):
                for half in ((0.8, 1.2), (50.0, 50.0)):
                    lo, hi = -np.ones(d) * half[0], np.ones(d) * half[1]
                    for chains_n, steps, bf, seed in ((2, 100, 0.5, 3), (3, 101, 0.5, 4), (2, 100, 0.0, 5),
                                                      (2, 100, 0.999, 6), (3, 80, 0.25, 7)):
                        captured = {}

                        def diagnose(draws, _q, _rh, _ess, _c=captured):
                            _c["draws"] = draws
                            return {"status": "converged",
                                    "parameters": {k: {"rhat": 1.0, "ess_bulk": 1e9, "ess_tail": 1e9} for k in draws}}

                        class Surrogate:
                            def __init__(self, *_a, _lo=lo, _hi=hi):
                                self.lo, self.hi = _lo, _hi

                            def chi2(self, z, _n, _aux, _f=fn):
                                return _f(z)

                        class Response:
                            def record(self):
                                return {}
                        model = types.SimpleNamespace(nuisances=[{"aux": 1.0, "name": "nu", "prior_sigma": 0.1}])
                        fit = {"family": "f", "_internal": {
                            "names": [f"p{i}" for i in range(d - 1)], "scales": ["lin"] * (d - 1),
                            "bounds": [(-9, 9)] * (d - 1), "Ffull": None, "cov_full": cov, "t_hat": np.zeros(d - 1),
                            "nu": np.ones(1), "fixed": {}}}
                        pcfg = {"chains": chains_n, "steps": steps, "seed": seed, "burn_fraction": bf}
                        with mock.patch.object(pf, "_refuse_priors", lambda *_a: None), \
                                mock.patch.object(pf, "_exactly_flat", lambda _f: False), \
                                mock.patch.object(pf, "_covers", lambda *_a: True), \
                                mock.patch.object(pf, "SurrogateFit", Surrogate), \
                                mock.patch.dict(sys.modules,
                                                {"bayes_diagnostics": types.SimpleNamespace(diagnose=diagnose)}):
                            out = pf.run_posterior(model, fit, pcfg, {"half_width_sigma": 3}, {}, Response())
                        z_hat = np.concatenate([np.zeros(d - 1), np.ones(1)])
                        L = np.linalg.cholesky((2.38 ** 2 / d) * cov + 1e-12 * np.eye(d))
                        burn = int(steps * bf)
                        ref, outside, accepted = old_box_sampler(fn, z_hat, L, lo, hi, chains_n, steps, burn, seed)
                        got = np.array([captured["draws"][k] for k in captured["draws"]], dtype=float)
                        with self.subTest(d=d, shape=shape_i, box=half, steps=steps, bf=bf, chains=chains_n):
                            self.assertEqual(np.transpose(got, (1, 2, 0)).tobytes(), ref.tobytes())
                            self.assertEqual(out["proposals_outside_box"], outside)
                            self.assertEqual(out["acceptance"], accepted / (chains_n * steps))
                            self.assertEqual(out["sampler"]["burn_in"], burn)
                            if half == (0.8, 1.2):
                                self.assertGreater(outside, 0)        # the box branch is exercised


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class Kernel(unittest.TestCase):
    def test_outside_proposals_use_no_density_and_no_uniform(self):
        from core.stats.mcmc import random_walk_metropolis
        calls = []

        def logp(v):
            calls.append(v)
            return 0.0
        rng = np.random.default_rng(1)
        run = random_walk_metropolis(logp, 0.0, 0.0, 10, rng, lambda v, g: v + 1.0, inside=lambda v: v < 0)
        self.assertEqual((run["outside"], run["accepted"], calls), (10, 0, []))
        self.assertEqual(rng.random(), np.random.default_rng(1).random())   # no draw was consumed
        self.assertEqual(run["kept"], [0.0] * 10)

    def test_kept_states_are_copies_from_keep_from_on(self):
        from core.stats.mcmc import random_walk_metropolis
        rng = np.random.default_rng(2)
        run = random_walk_metropolis(lambda v: 0.0, np.zeros(2), 0.0, 6, rng, lambda v, g: v + 1.0, keep_from=4)
        self.assertEqual([k.tolist() for k in run["kept"]], [[5.0, 5.0], [6.0, 6.0]])   # log(u) < 0: always accepted
        run["x"][0] = 99.0
        self.assertEqual(run["kept"][-1].tolist(), [6.0, 6.0])
        self.assertEqual((run["accepted"], run["outside"], run["lp"]), (6, 0, 0.0))

    def test_minus_infinity_is_rejected(self):
        from core.stats.mcmc import random_walk_metropolis
        rng = np.random.default_rng(3)
        run = random_walk_metropolis(lambda v: -math.inf, 0.0, 0.0, 5, rng, lambda v, g: v + 1.0)
        self.assertEqual((run["accepted"], run["kept"]), (0, [0.0] * 5))


if __name__ == "__main__":
    unittest.main()

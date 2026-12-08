"""R8 controlled extension-point registry: core/provider/extensions.py (generic registry, loader, closure records) and
core/stats/extension_points.py (the seven statistical points). Four-part set (spec Part B section 7.1): oracles of the
built-ins, the user-defined test component of every point, negative benchmarks (refusals and rejections), and label and
ledger propagation (component-unclosed into the artifact and the publication gate). Standard library only, except the
--allow-plugin record test of covariance_fit.py (NumPy and SciPy, skipped without them)."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.provider import extensions as ext  # noqa: E402
from core.stats import applicability as ap  # noqa: E402
from core.stats import extension_points as xp  # noqa: E402

FIXTURES = ROOT / "tests" / "core" / "data" / "extension_points"
DECL = FIXTURES / "components.json"
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"


def user_registry():
    reg = xp.registry()
    xp.load_user_file(reg, DECL, allow_plugin=True)
    return reg


def write_decl(folder: Path, components, copy_module=True) -> Path:
    if copy_module:
        shutil.copy(FIXTURES / "user_components.py", folder / "user_components.py")
    p = folder / "decl.json"
    p.write_text(json.dumps({"format": "extension-registry/1", "components": components}), encoding="utf-8")
    return p


def component(point, cid, fn, **extra):
    c = {"point": point, "id": cid, "version": "1", "entrypoint": f"user_components.py:{fn}",
         "applicability": {"conditions": []}}
    c.update(extra)
    return c


def closure_options(folder: Path) -> dict:
    f = folder / "closure.json"
    f.write_text('{"closure": "injection-and-recovery passed"}\n', encoding="utf-8")
    return ap.parse_options({"evidence": [{"for": "component-closure", "ref": f.name,
                                           "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}]})


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"r8_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class BuiltinOracles(unittest.TestCase):
    """Part 1: every point has a built-in component, checked against an independent value."""

    def test_every_point_has_a_builtin(self):
        reg = xp.registry()
        for point in xp.POINTS:
            self.assertTrue([c for c in reg.components(point) if c.origin == "builtin"], point)
        listing = reg.describe()
        self.assertEqual([p["name"] for p in listing["points"]], list(xp.POINTS))
        json.dumps(listing)  # JSON-ready: no callables

    def test_normalization_quadrature(self):
        cases = [(lambda x: -0.5 * x * x - 0.5 * math.log(2 * math.pi), -math.inf, math.inf),
                 (lambda x: -x, 0.0, math.inf), (lambda x: x, -math.inf, 0.0),
                 (lambda x: -0.5 * math.log(x) - math.log(2.0), 0.0, 1.0),   # endpoint singularity 1/(2 sqrt x)
                 (lambda x: -math.log(3.0), 2.0, 5.0)]
        for f, lo, hi in cases:
            self.assertLess(xp.normalization_error(f, lo, hi), 1e-7, (lo, hi))
        self.assertAlmostEqual(xp.normalization_error(lambda x: 0.0, 0.0, 5.0), 4.0, places=9)
        self.assertEqual(xp.normalization_error(lambda x: float("nan"), 0.0, 1.0), math.inf)

    def test_uniform_prior_passes_and_jeffreys_is_declared_improper(self):
        reg = xp.registry()
        sel = xp.select(reg, "prior", "uniform", params={"lower": 0, "upper": 4})
        self.assertAlmostEqual(sel.prior()(1.0), -math.log(4.0))
        item = next(i for i in sel.ctx.items if i["name"] == "prior-normalized")
        self.assertEqual((item["result"], item["action"]), ("pass", "none"))
        jef = xp.select(reg, "prior", "jeffreys-poisson")
        self.assertAlmostEqual(jef.prior()(4.0), -0.5 * math.log(4.0))
        item = next(i for i in jef.ctx.items if i["name"] == "prior-normalized")
        self.assertEqual((item["result"], item["action"]), ("not-checked", "declared"))
        self.assertTrue(item["justification"])
        self.assertTrue(jef.record()["improper"])

    def test_exponential_kernel_matrix_and_proposal_label(self):
        sel = xp.select(xp.registry(), "correlation", "exponential", params={"sigma": 2.0, "length": 1.0})
        cov = sel.covariance([0.0, 1.0, 3.0])
        self.assertAlmostEqual(cov["matrix"][0][1], 4.0 * math.exp(-1.0))
        self.assertAlmostEqual(cov["matrix"][0][2], 4.0 * math.exp(-3.0))
        self.assertEqual(cov["label"], "[Proposal]")
        self.assertGreater(cov["min_eigenvalue"], 0.0)

    def test_q_mu_and_q_tilde_mu(self):
        reg = xp.registry()
        prof = lambda m: 0.5 * (m - 0.4) ** 2 / 0.25  # noqa: E731  Gaussian profile: mu_hat 0.4, sigma 0.5
        q = xp.select(reg, "test-statistic", "q-mu")
        self.assertAlmostEqual(q.statistic(1.4, {"mu_hat": 0.4, "nll_hat": 0.0, "profile": prof}), 4.0)
        self.assertEqual(q.statistic(0.2, {"mu_hat": 0.4, "nll_hat": 0.0, "profile": prof}), 0.0)
        qt = xp.select(reg, "test-statistic", "q-tilde-mu")
        neg = lambda m: 0.5 * (m + 0.5) ** 2 / 0.25  # noqa: E731  mu_hat -0.5 < 0: compare with mu = 0
        self.assertAlmostEqual(qt.statistic(1.0, {"mu_hat": -0.5, "nll_hat": 0.0, "profile": neg}),
                               2 * (neg(1.0) - neg(0.0)))

    def test_asymptotic_only_inside_asymptotic_counts(self):
        reg = xp.registry()
        sel = xp.select(reg, "test-statistic", "q-mu")
        self.assertEqual(sel.calibration(25.0), "asymptotic")
        sel = xp.select(reg, "test-statistic", "q-mu")
        self.assertEqual(sel.calibration(3.0), "toys")
        item = next(i for i in sel.ctx.items if i["name"] == "asymptotic-counts")
        self.assertEqual((item["result"], item["action"], item["method_switched_to"]), ("fail", "method-switched",
                                                                                       "toys"))
        over = ap.parse_options({"overrides": [{"condition": "asymptotic-counts", "value": 2.0,
                                                "justification": "checked with toys elsewhere"}]})
        sel = xp.select(reg, "test-statistic", "q-mu", options=over)
        self.assertEqual(sel.calibration(3.0), "asymptotic")

    def test_feldman_cousins_table(self):
        """Feldman and Cousins (1998) Table I: mu = 0.5, b = 3.0, 90% CL: acceptance n = 0..6, probability 0.935."""
        sel = xp.select(xp.registry(), "ordering", "feldman-cousins", params={"background": 3.0})
        acc = sel.acceptance(0.5, 0.90)
        self.assertEqual(acc["counts"], list(range(7)))
        self.assertAlmostEqual(acc["probability"], 0.935, places=3)

    def test_central_and_upper_orderings(self):
        reg = xp.registry()
        up = xp.select(reg, "ordering", "upper", params={"background": 0.0}).acceptance(2.3026, 0.90)
        self.assertEqual(up["counts"][0], 1)    # P(n >= 1 | 2.3026) = 0.9000: the upper limit at n = 0 is 2.30
        cen = xp.select(reg, "ordering", "central", params={"background": 0.0}).acceptance(5.0, 0.90)
        lam = 5.0
        cdf = lambda k: sum(math.exp(j * math.log(lam) - lam - math.lgamma(j + 1)) for j in range(k + 1))  # noqa
        self.assertLessEqual(cdf(cen["counts"][0] - 1), 0.05 + 1e-12)
        self.assertLessEqual(1 - cdf(cen["counts"][-1]), 0.05 + 1e-12)

    def test_central_is_equal_tailed(self):
        """The built-in central against the per-tail definition: lo the largest count with P(n < lo) <= (1 - cl)/2,
        hi the smallest with P(n > hi) <= (1 - cl)/2 (step-8 review B1), over a grid of mu, b and cl."""
        def pmf(k, lam):
            return math.exp(k * math.log(lam) - lam - math.lgamma(k + 1))

        def cdf(k, lam):    # P(n <= k), by direct summation
            return sum(pmf(j, lam) for j in range(k + 1)) if k >= 0 else 0.0

        reg = xp.registry()
        for b in (0.0, 3.0):
            sel = xp.select(reg, "ordering", "central", params={"background": b})
            for cl in (0.68, 0.90, 0.95):
                half = (1 - cl) / 2
                for i in range(1, 200, 3):
                    mu = i / 10
                    lam = mu + b
                    lo = max(k for k in range(200) if cdf(k - 1, lam) <= half)
                    hi = min(k for k in range(200) if 1 - cdf(k, lam) <= half)
                    acc = sel.acceptance(mu, cl)
                    with self.subTest(mu=mu, b=b, cl=cl):
                        self.assertEqual(acc["counts"], list(range(lo, hi + 1)))
                        self.assertLessEqual(cdf(lo - 1, lam), half + 1e-12)
                        self.assertLessEqual(1 - cdf(hi, lam), half + 1e-12)
                        self.assertGreaterEqual(acc["probability"], cl - 1e-12)
        cen = xp.select(reg, "ordering", "central", params={"background": 0.0})
        with self.assertRaisesRegex(ext.ExtensionError, "too small"):    # re-review M3: never a silent truncation
            cen.acceptance(50.0, 0.90, x_max=10)
        with self.assertRaisesRegex(ext.ExtensionError, "too small"):
            xp.select(reg, "ordering", "feldman-cousins").acceptance(50.0, 0.90, x_max=10)
        self.assertEqual(cen.acceptance(5.5, 0.90)["counts"], list(range(2, 11)))   # the greedy fill gave [2, 9]
        self.assertEqual(cen.acceptance(5.0, 0.95)["counts"], list(range(1, 11)))   # the greedy fill gave [1, 9]

    def test_tikhonov_limits(self):
        sel = xp.select(xp.registry(), "regularization", "tikhonov")
        resp = [[0.9, 0.1, 0.0], [0.1, 0.8, 0.1], [0.0, 0.1, 0.9]]
        truth = [100.0, 150.0, 120.0]
        obs = [sum(r * t for r, t in zip(row, truth)) for row in resp]
        for got, want in zip(sel.unfold(resp, obs, 0.0), truth):    # no penalty: the exact inverse
            self.assertAlmostEqual(got, want, places=8)
        linear = sel.unfold(resp, obs, 1e9)    # infinite penalty: a straight line (zero second difference)
        self.assertAlmostEqual(linear[0] - 2 * linear[1] + linear[2], 0.0, places=4)
        self.assertEqual(next(i for i in sel.ctx.items if i["name"] == "interface-check")["result"], "pass")

    def test_core_newton_is_the_oracle(self):
        sel = xp.select(xp.registry(), "sampler-optimizer", "core-newton")
        got = sel.minimize(lambda x: (x[0] - 3) ** 2 + (x[1] + 1) ** 2, [0.0, 0.0])
        self.assertAlmostEqual(got["x"][0], 3.0, places=6)
        self.assertAlmostEqual(got["x"][1], -1.0, places=6)

    def test_builtin_model_binds_through_model_spec(self):
        sel = xp.select(xp.registry(), "model", "gaussian-chi2-line")
        spec = sel.model(dataset={"x": [1.0, 2.0], "y": [1.0, 2.0], "cov": [[1.0, 0.0], [0.0, 1.0]]})
        self.assertAlmostEqual(spec.nll([0.0, 1.0]), 0.0)
        self.assertAlmostEqual(spec.nll([0.0, 0.0]) - spec.nll([0.0, 1.0]), 0.5 * (1 + 4))

    def test_builtins_are_never_labeled(self):
        sel = xp.select(xp.registry(), "correlation", "exponential", params={"sigma": 1.0, "length": 1.0})
        sel.covariance([0.0, 1.0])
        out = xp.finish({"status": "ok"}, [sel])
        self.assertEqual(out["status"], "ok")
        self.assertNotIn("component_label", out)
        self.assertEqual(out["extension_components"][0]["closure"], "builtin")


class UserComponents(unittest.TestCase):
    """Part 2: the user-defined test component of every point runs and is labeled component-unclosed without
    closure; with closure evidence attached it is not."""

    def test_one_user_component_per_point(self):
        reg = user_registry()
        for point in xp.POINTS:
            self.assertTrue([c for c in reg.components(point) if c.user_supplied], point)
        c = reg.get("prior", "half-normal")
        self.assertEqual(c.sha256, hashlib.sha256((FIXTURES / "user_components.py").read_bytes()).hexdigest())
        self.assertTrue(c.source.endswith("user_components.py:half_normal"))

    def run_all(self, options=None):
        reg = user_registry()
        sels = []
        s = xp.select(reg, "model", "user-line", options=options)
        spec = s.model(dataset={"x": [0.0, 1.0, 2.0], "y": [1.0, 3.0, 5.0]})
        self.assertAlmostEqual(spec.nll([1.0, 2.0]), 0.0)
        sels.append(s)
        s = xp.select(reg, "prior", "half-normal", params={"scale": 2.0}, options=options)
        self.assertAlmostEqual(s.prior()(0.0), math.log(2.0) - 0.5 * math.log(2 * math.pi) - math.log(2.0))
        s.check("scale-positive", 2.0)
        s.fulfil("prior-sensitivity", {"method": "prior-sensitivity", "outcome": "holds", "verdict": "shift < 0.1 sigma"})
        sels.append(s)
        s = xp.select(reg, "correlation", "squared-exponential", params={"sigma": 1.0, "length": 2.0}, options=options)
        self.assertGreaterEqual(s.covariance([0.0, 0.5, 1.0, 4.0])["min_eigenvalue"], -1e-12)
        sels.append(s)
        s = xp.select(reg, "test-statistic", "two-sided", options=options)
        self.assertEqual(s.calibration(1000.0), "toys")       # a user statistic: always toys
        self.assertAlmostEqual(s.statistic(0.0, {"mu_hat": 1.0, "nll_hat": 0.0, "profile": lambda m: (m - 1) ** 2}),
                               2.0)
        s.fulfil("toy-calibration", {"method": "toys", "n_toys": 2000, "outcome": "holds"})
        sels.append(s)
        s = xp.select(reg, "ordering", "probability", params={"background": 3.0}, options=options)
        self.assertGreaterEqual(s.acceptance(0.5, 0.9)["probability"], 0.9)
        s.fulfil("coverage-toys", {"method": "toys", "n_toys": 5000, "outcome": "holds"})
        sels.append(s)
        s = xp.select(reg, "regularization", "ridge", options=options)
        self.assertEqual(len(s.unfold([[1.0, 0.0], [0.0, 1.0]], [3.0, 4.0], 0.0)), 2)
        s.fulfil("coverage-report", {"method": "outer-coverage", "outcome": "holds"})
        sels.append(s)
        s = xp.select(reg, "sampler-optimizer", "nelder-mead", options=options)
        self.assertAlmostEqual(s.minimize(lambda x: (x[0] - 2) ** 2, [0.0])["x"][0], 2.0, places=4)
        sels.append(s)
        s = xp.select(reg, "sampler-optimizer", "metropolis", options=options)
        sels.append(s)
        return xp.finish({"status": "ok"}, sels)

    def test_without_closure_every_user_result_is_labeled(self):
        out = self.run_all()
        self.assertEqual(out["status"], "ok", out.get("incomplete_reasons"))
        self.assertEqual(out["component_label"], "component-unclosed")
        self.assertEqual({r["closure"] for r in out["extension_components"]}, {"missing"})
        self.assertEqual(len(out["extension_components"]), 8)
        oracle = [i for i in out["assumption_ledger"] if i["name"] == "oracle-comparison"]
        self.assertEqual([i["result"] for i in oracle], ["pass", "pass"])

    def test_with_closure_evidence_no_label(self):
        with tempfile.TemporaryDirectory() as scratch_dir:
            out = self.run_all(closure_options(Path(scratch_dir)))
        self.assertNotIn("component_label", out)
        self.assertEqual({r["closure"] for r in out["extension_components"]}, {"attached"})
        self.assertIn("component-closure", [i["name"] for i in out["assumption_ledger"]])

    def test_obligation_not_fulfilled_is_incomplete(self):
        reg = user_registry()
        s = xp.select(reg, "test-statistic", "two-sided")
        out = xp.finish({"status": "ok"}, [s])
        self.assertEqual(out["status"], "incomplete")
        self.assertEqual(out["incomplete_reasons"], ["calibration-not-done"])
        item = next(i for i in out["assumption_ledger"] if i["name"] == "toy-calibration")
        self.assertEqual((item["result"], item["action"]), ("fail", "none"))
        from core.status import exit_code
        self.assertEqual(exit_code(out["status"]), 3)

    def test_own_conditions_are_evaluated(self):
        reg = user_registry()
        s = xp.select(reg, "prior", "half-normal", params={"scale": -1.0}, error=ext.ExtensionError)
        with self.assertRaises(ext.ExtensionError):
            s.check("scale-positive", -1.0)    # the component's own reject condition


class NegativeBenchmarks(unittest.TestCase):
    """Part 3: what must be refused or rejected is."""

    def test_user_code_needs_allow_plugin(self):
        reg = xp.registry()
        with self.assertRaisesRegex(ext.ExtensionError, "--allow-plugin"):
            xp.load_user_file(reg, DECL, allow_plugin=False)
        self.assertFalse([c for c in reg.components() if c.user_supplied])   # nothing half-loaded

    def test_unnormalized_prior_is_refused(self):
        with tempfile.TemporaryDirectory() as scratch_dir:
            p = write_decl(Path(scratch_dir), [component("prior", "flat5", "unnormalized", declares={"normalized": True})])
            reg = xp.registry()
            xp.load_user_file(reg, p, allow_plugin=True)
            sel = xp.select(reg, "prior", "flat5")
            with self.assertRaises(xp.ComponentRefused):
                sel.prior()
            out = xp.finish({"status": "ok"}, [sel])
        self.assertEqual(out["status"], "refused")
        item = next(i for i in out["assumption_ledger"] if i["name"] == "prior-normalized")
        self.assertEqual(item["result"], "fail")
        self.assertAlmostEqual(item["evidence"]["value"], 4.0, places=6)

    def test_prior_declaration_rules(self):
        with tempfile.TemporaryDirectory() as scratch_dir:
            for declares in ({}, {"normalized": True, "improper": True}, {"improper": True}):
                p = write_decl(Path(scratch_dir), [component("prior", "x", "half_normal", declares=declares)])
                with self.assertRaises(ext.ExtensionError, msg=declares):
                    xp.load_user_file(xp.registry(), p, allow_plugin=True)

    def test_non_psd_kernel_is_refused_never_repaired(self):
        with tempfile.TemporaryDirectory() as scratch_dir:
            p = write_decl(Path(scratch_dir), [component("correlation", "anti", "anti_correlated")])
            reg = xp.registry()
            xp.load_user_file(reg, p, allow_plugin=True)
            sel = xp.select(reg, "correlation", "anti")
            with self.assertRaises(xp.ComponentRefused):
                sel.covariance([0.0, 1.0, 2.0])
        item = next(i for i in sel.ctx.items if i["name"] == "covariance-psd")
        self.assertEqual(item["result"], "fail")
        self.assertAlmostEqual(sel.notes["covariance"]["min_eigenvalue"], 1 - 1.8, places=9)
        self.assertEqual(xp.finish({"status": "ok"}, [sel])["status"], "refused")

    def test_regularization_interface_is_checked(self):
        with tempfile.TemporaryDirectory() as scratch_dir:
            p = write_decl(Path(scratch_dir), [component("regularization", "short", "wrong_length")])
            reg = xp.registry()
            xp.load_user_file(reg, p, allow_plugin=True)
            with self.assertRaises(xp.ComponentRefused):
                xp.select(reg, "regularization", "short").unfold([[1.0, 0.0], [0.0, 1.0]], [1.0, 2.0], 0.1)

    def test_optimizer_and_sampler_against_the_oracle(self):
        with tempfile.TemporaryDirectory() as scratch_dir:
            p = write_decl(Path(scratch_dir), [component("sampler-optimizer", "lazy", "stays_put", declares={"kind": "optimizer"}),
                                       component("sampler-optimizer", "broken", "raises", declares={"kind": "sampler"})])
            reg = xp.registry()
            xp.load_user_file(reg, p, allow_plugin=True)
            for cid in ("lazy", "broken"):
                with self.assertRaises(xp.ComponentRefused, msg=cid):
                    xp.select(reg, "sampler-optimizer", cid)

    def test_user_code_failure_is_user_code_error(self):
        with tempfile.TemporaryDirectory() as scratch_dir:
            p = write_decl(Path(scratch_dir), [component("test-statistic", "boom", "raises")])
            reg = xp.registry()
            xp.load_user_file(reg, p, allow_plugin=True)
            with self.assertRaises(ext.UserCodeError):
                xp.select(reg, "test-statistic", "boom").statistic(1.0, {})
            bad = Path(scratch_dir) / "broken.py"
            bad.write_text("raise ImportError('nope')\n", encoding="utf-8")
            with self.assertRaises(ext.UserCodeError):
                ext.load_callable("broken.py:f", scratch_dir, allow=True)

    def test_declaration_problems_are_rejected(self):
        with tempfile.TemporaryDirectory() as scratch_dir:
            folder = Path(scratch_dir)
            bad = [
                [component("prior", "uniform", "half_normal", declares={"normalized": True})],   # shadows a built-in
                [component("nowhere", "x", "half_normal")],                                     # unknown point
                [component("ordering", "Bad Id", "probability_rank")],
                [dict(component("ordering", "x", "probability_rank"), applicability={})],      # no conditions
                [component("ordering", "x", "probability_rank",
                           applicability={"conditions": [{"id": "c", "check": {"computed": "v", "op": ">="},
                                                          "on_fail": "warn", "reason": "r"}]})],  # no threshold
                [component("ordering", "x", "probability_rank",
                           applicability={"conditions": [{"id": "coverage-toys", "check": {"declared": "d"},
                                                          "on_fail": "warn", "reason": "r"}]})],  # reserved id
                [component("ordering", "x", "missing_function")],
                [component("ordering", "x", "probability_rank"), component("ordering", "x", "probability_rank")],
                [dict(component("ordering", "x", "probability_rank"), entrypoint="../user_components.py:probability_rank")],
                [component("sampler-optimizer", "x", "nelder_mead", declares={"kind": "annealer"})],
                [component("model", "x", "line_nll", declares={"parameters": [], "builtin": "gaussian-chi2/line"})],
            ]
            for comps in bad:
                p = write_decl(folder, comps)
                reg = xp.registry()
                with self.assertRaises(ext.ExtensionError, msg=json.dumps(comps)[:200]):
                    xp.load_user_file(reg, p, allow_plugin=True)
                self.assertFalse([c for c in reg.components() if c.user_supplied])

    def test_links_are_refused(self):
        with tempfile.TemporaryDirectory() as scratch_dir:
            folder = Path(scratch_dir)
            shutil.copy(FIXTURES / "user_components.py", folder / "real.py")
            os.symlink(folder / "real.py", folder / "user_components.py")
            p = write_decl(folder, [component("ordering", "x", "probability_rank")], copy_module=False)
            with self.assertRaisesRegex(ext.ExtensionError, "links refused"):
                xp.load_user_file(xp.registry(), p, allow_plugin=True)

    def test_absolute_paths_and_linked_folders_are_refused(self):
        """Entrypoints are relative to the declaration folder: an absolute path and a path through a linked folder
        are refused (step-8 review B3); a real subfolder is accepted."""
        with tempfile.TemporaryDirectory() as scratch_dir, tempfile.TemporaryDirectory() as other_dir:
            folder, other = Path(scratch_dir), Path(other_dir)
            shutil.copy(FIXTURES / "user_components.py", other / "uc.py")
            p = write_decl(folder, [component("ordering", "x", "probability_rank")], copy_module=False)
            doc = json.loads(p.read_text(encoding="utf-8"))
            for entry, why in ((f"{other / 'uc.py'}:probability_rank", "relative"),
                               ("uc\0.py:probability_rank", "NUL"),
                               ("linkdir/uc.py:probability_rank", "links refused")):
                if entry.startswith("linkdir"):
                    os.symlink(other, folder / "linkdir")
                doc["components"][0]["entrypoint"] = entry
                p.write_text(json.dumps(doc), encoding="utf-8")
                with self.subTest(entry=entry), self.assertRaisesRegex(ext.ExtensionError, why):
                    xp.load_user_file(xp.registry(), p, allow_plugin=True)
            (folder / "sub").mkdir()
            shutil.copy(FIXTURES / "user_components.py", folder / "sub" / "uc.py")
            doc["components"][0]["entrypoint"] = "sub/uc.py:probability_rank"
            p.write_text(json.dumps(doc), encoding="utf-8")
            reg = xp.registry()
            xp.load_user_file(reg, p, allow_plugin=True)
            self.assertEqual(reg.get("ordering", "x").origin, "user")

    def test_user_model_that_breaks_model_spec_is_rejected(self):
        with tempfile.TemporaryDirectory() as scratch_dir:
            p = write_decl(Path(scratch_dir), [component("model", "dup", "line_nll", declares={
                "parameters": [{"name": "a", "role": "poi", "init": 0.0}, {"name": "a", "role": "poi", "init": 0.0}]})])
            reg = xp.registry()
            xp.load_user_file(reg, p, allow_plugin=True)
            with self.assertRaisesRegex(ext.ExtensionError, "model-spec"):
                xp.select(reg, "model", "dup").model(dataset={"x": [0.0], "y": [1.0]})

    def test_unknown_component_names_the_available_ones(self):
        with self.assertRaisesRegex(ext.ExtensionError, "feldman-cousins"):
            xp.registry().get("ordering", "neyman")
        with self.assertRaises(ext.ExtensionError):
            xp.select(xp.registry(), "ordering", "central").minimize(lambda x: 0.0, [0.0])


class LabelAndLedgerPropagation(unittest.TestCase):
    """Part 4: component-unclosed and the ledger reach the statistical-result artifact and the publication gate."""

    def artifact(self, cli):
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="neyman", test_statistic="q_mu", coverage_check=
                            "not-checked", coverage_method="not studied (R8 probe)", coverage_value=None,
                            coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"], model=None, prior=None,
                            sampler=None, assume_status=None, artifact_id="r8-label", objective="R8",
                            created="2026-12-07")
        return ra.build(cli, a, None)

    def cli(self, user: bool):
        reg = user_registry() if user else xp.registry()
        cid = "squared-exponential" if user else "exponential"
        sel = xp.select(reg, "correlation", cid, params={"sigma": 1.0, "length": 1.0})
        sel.covariance([0.0, 1.0])
        return xp.finish({"status": "ok", "label": "[General method]", "estimate": 2.0}, [sel])

    def test_unclosed_label_reaches_the_gate(self):
        from contracts.validate import publication_gate, validate_artifact
        art = self.artifact(self.cli(user=True))
        self.assertIn("component-unclosed", art["status"])
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        g = publication_gate(art)
        self.assertEqual(g["status"], "unresolved")
        self.assertIn("gate.component_unclosed", {r["code"] for r in g["reasons"]})

    def test_builtin_result_has_no_component_label(self):
        from contracts.validate import publication_gate
        cli = self.cli(user=False)
        art = self.artifact(cli)
        self.assertNotIn("component-unclosed", art["status"])
        self.assertEqual(art["extension"]["assumption_ledger"], cli["assumption_ledger"])
        self.assertNotIn("gate.component_unclosed", {r["code"] for r in publication_gate(art)["reasons"]})


class AllowPluginRecord(unittest.TestCase):
    """The existing --allow-plugin options keep their behaviour and gain the additive extension_components record."""

    def test_covariance_fit_plugin_record(self):
        try:
            import numpy  # noqa: F401
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("NumPy and SciPy are needed by covariance_fit.py")
        with tempfile.TemporaryDirectory() as scratch_dir:
            folder = Path(scratch_dir)
            (folder / "lin.py").write_text("def predict(theta, x):\n    return theta[0] + theta[1] * x\n",
                                           encoding="utf-8")
            doc = {"model": "plugin", "model_options": {"plugin": {"path": "lin.py", "function": "predict",
                                                                    "n_params": 2}},
                   "x": [1.0, 2.0, 3.0, 4.0], "y": [2.1, 3.9, 6.2, 7.8],
                   "cov": [[0.04 if i == j else 0.0 for j in range(4)] for i in range(4)], "start": [0.0, 1.0]}
            (folder / "in.json").write_text(json.dumps(doc), encoding="utf-8")
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            run = subprocess.run([sys.executable, str(SCRIPTS / "covariance_fit.py"), "fit", "--input",
                                  str(folder / "in.json"), "--allow-plugin"], capture_output=True, text=True, env=env,
                                 timeout=120)
            out = json.loads(run.stdout)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            rec = out["extension_components"]
            self.assertEqual(len(rec), 1)
            self.assertEqual((rec[0]["point"], rec[0]["origin"], rec[0]["closure"]), ("model", "user", "not-assessed"))
            self.assertEqual(rec[0]["sha256"], hashlib.sha256((folder / "lin.py").read_bytes()).hexdigest())
            self.assertNotIn("component_label", out)    # phase 2: the --allow-plugin label is unchanged
            run = subprocess.run([sys.executable, str(SCRIPTS / "covariance_fit.py"), "fit", "--input",
                                  str(folder / "in.json")], capture_output=True, text=True, env=env, timeout=120)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("--allow-plugin", run.stdout)
            self.assertFalse(list(folder.glob("__pycache__")))

    @staticmethod
    def load_script(name):
        spec = importlib.util.spec_from_file_location(f"r8_{name}", SCRIPTS / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    @staticmethod
    def call_main(mod, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = mod.main(argv)
        return code, json.loads(buf.getvalue())

    def test_covariance_fit_record_is_per_run(self):
        """In one process, a run without a plugin carries no extension_components after a run with one, and every
        (file, function) used is recorded (step-8 review B2)."""
        try:
            import numpy  # noqa: F401
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("NumPy and SciPy are needed by covariance_fit.py")
        old = sys.dont_write_bytecode
        self.addCleanup(setattr, sys, "dont_write_bytecode", old)
        cf = self.load_script("covariance_fit")
        with tempfile.TemporaryDirectory() as scratch_dir:
            folder = Path(scratch_dir)
            (folder / "lin.py").write_text("def predict(theta, x):\n    return theta[0] + theta[1] * x\n\n\n"
                                           "def predict2(theta, x):\n    return theta[0] + theta[1] * x\n",
                                           encoding="utf-8")
            base = {"x": [1.0, 2.0, 3.0, 4.0], "y": [2.1, 3.9, 6.2, 7.8],
                    "cov": [[0.04 if i == j else 0.0 for j in range(4)] for i in range(4)], "start": [0.0, 1.0]}
            plug = dict(base, model="plugin", model_options={"plugin": {"path": "lin.py", "function": "predict",
                                                                         "n_params": 2}})
            (folder / "a.json").write_text(json.dumps(plug), encoding="utf-8")
            (folder / "b.json").write_text(json.dumps(dict(base, model="line")), encoding="utf-8")
            code, out = self.call_main(cf, ["fit", "--input", str(folder / "a.json"), "--allow-plugin"])
            self.assertEqual(code, 0, out)
            self.assertEqual([r["source"].rsplit(":", 1)[1] for r in out["extension_components"]], ["predict"])
            code, out = self.call_main(cf, ["fit", "--input", str(folder / "b.json")])
            self.assertEqual(code, 0, out)
            self.assertNotIn("extension_components", out)
            cf._PLUGIN_USED.clear()
            for fn in ("predict", "predict2"):    # the same file with two functions: both are recorded
                cf._plugin({"path": "lin.py", "function": fn, "n_params": 2}, allow=True, base_dir=folder)
            self.assertEqual(sorted(f for _, f in cf._PLUGIN_USED), ["predict", "predict2"])

    def test_covariance_fit_record_after_a_relative_load(self):
        """The plugin loaded first by a relative path (fit() with base_dir None, from the working folder), then by
        main() with the same file as an absolute path: the record names the resolved file, no traceback
        (step-8 re-review NB1)."""
        try:
            import numpy  # noqa: F401
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("NumPy and SciPy are needed by covariance_fit.py")
        old = sys.dont_write_bytecode
        self.addCleanup(setattr, sys, "dont_write_bytecode", old)
        self.addCleanup(os.chdir, os.getcwd())
        cf = self.load_script("covariance_fit")
        with tempfile.TemporaryDirectory() as scratch_dir:
            folder = Path(os.path.realpath(scratch_dir))
            os.chdir(folder)
            (folder / "lin.py").write_text("def predict(theta, x):\n    return theta[0] + theta[1] * x\n",
                                           encoding="utf-8")
            x, y = [1.0, 2.0, 3.0, 4.0], [2.1, 3.9, 6.2, 7.8]
            cov = [[0.04 if i == j else 0.0 for j in range(4)] for i in range(4)]
            cf.fit(y, cov, "plugin", x=x, start=[0.0, 1.0], allow_plugin=True,
                   model_options={"plugin": {"path": "lin.py", "function": "predict", "n_params": 2}})
            doc = {"x": x, "y": y, "cov": cov, "start": [0.0, 1.0], "model": "plugin",
                   "model_options": {"plugin": {"path": str(folder / "lin.py"), "function": "predict",
                                                "n_params": 2}}}
            (folder / "abs.json").write_text(json.dumps(doc), encoding="utf-8")
            code, out = self.call_main(cf, ["fit", "--input", str(folder / "abs.json"), "--allow-plugin"])
            os.chdir(Path(__file__).resolve().parent)
            self.assertEqual(code, 0, out)
            self.assertEqual([r["source"] for r in out["extension_components"]], [f"{folder / 'lin.py'}:predict"])
            self.assertEqual(out["extension_components"][0]["sha256"],
                             hashlib.sha256((folder / "lin.py").read_bytes()).hexdigest())

    def test_tail_extrapolation_record(self):
        """tail_extrapolation.py --allow-plugin adds the additive record (id allow-plugin, file hash, closure
        not-assessed, no label), and a later run without a plugin in the same process has none (N8, B2)."""
        try:
            import numpy  # noqa: F401
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("NumPy and SciPy are needed by tail_extrapolation.py")
        old = sys.dont_write_bytecode
        self.addCleanup(setattr, sys, "dont_write_bytecode", old)
        te = self.load_script("tail_extrapolation")
        edges = [float(x) for x in range(100, 205, 5)]
        counts = [round(2000.0 * (math.exp(-0.01 * (a - 100)) - math.exp(-0.01 * (b - 100))))
                  for a, b in zip(edges[:-1], edges[1:])]
        base = {"variable": "SYNTHETIC mass", "edges": edges, "counts": counts, "control_region": [100.0, 160.0],
                "signal_region": [160.0, 200.0], "validation_region": [145.0, 160.0], "max_extrapolation": 60.0,
                "validation_alpha": 0.05, "cl": 0.6827}
        with tempfile.TemporaryDirectory() as scratch_dir:
            folder = Path(scratch_dir)
            (folder / "flat.py").write_text("START = [10.0]\n\ndef bin_integral(theta, lo, hi):\n"
                                            "    return theta[0] * (hi - lo)\n", encoding="utf-8")
            (folder / "a.json").write_text(json.dumps(dict(base, models=["plugin"], nominal="plugin",
                                                           plugin="flat.py")), encoding="utf-8")
            (folder / "b.json").write_text(json.dumps(dict(base, models=["exponential"], nominal="exponential")),
                                           encoding="utf-8")
            code, out = self.call_main(te, ["--input", str(folder / "a.json"), "--allow-plugin"])
            self.assertIn(code, (0, 1), out)
            rec = out["extension_components"]
            self.assertEqual(len(rec), 1)
            self.assertEqual((rec[0]["point"], rec[0]["id"], rec[0]["closure"], rec[0]["source"].rsplit(":", 1)[1]),
                             ("model", "allow-plugin", "not-assessed", "bin_integral"))
            self.assertEqual(rec[0]["sha256"], hashlib.sha256((folder / "flat.py").read_bytes()).hexdigest())
            self.assertNotIn("component_label", out)
            code, out = self.call_main(te, ["--input", str(folder / "b.json")])
            self.assertIn(code, (0, 1), out)
            self.assertNotIn("extension_components", out)
            self.assertFalse(list(folder.glob("__pycache__")))

    def test_model_spec_plugin_messages_unchanged(self):
        from core.stats import model_spec
        with tempfile.TemporaryDirectory() as scratch_dir:
            (Path(scratch_dir) / "bad.py").write_text("raise ValueError('boom')\n", encoding="utf-8")
            doc = {"schema": "model-spec/1", "parameters": [{"name": "a", "role": "poi", "init": 0.0}],
                   "nll": {"family": "user-supplied", "implementation": {"kind": "plugin", "ref": "bad.py:f"}}}
            with self.assertRaisesRegex(model_spec.ModelSpecError, r"failed to load: ValueError: boom"):
                model_spec.from_document(doc, allow_plugin=True, base_dir=scratch_dir)


if __name__ == "__main__":
    unittest.main()

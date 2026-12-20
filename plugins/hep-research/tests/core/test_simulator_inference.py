"""core/simulator_inference/engine.py (hep-statistics R3b): the move of the engine out of core/simcal (alias identity,
the command line at both paths, the contract entry and the steward), and closure_study, the closure test G8 for any
client of the engine, on a linear-Gaussian toy client whose estimate is exact: oracle (the record against G8's own
N_c, injection points and seed streams), coverage (an exact estimator passes G8), negative benchmarks (a biased
estimator and an undercovering interval fail G8, failing fits stop the ensemble by its ratio test, bad inputs raise
EngineError closure-input) and the count of non-converged fits per reason. Synthetic clients only; seeds are not
study seeds."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:  # pragma: no cover
    np = None

from core.simulator_inference import engine  # noqa: E402

NEW_PATH = ROOT / "core" / "simulator_inference" / "engine.py"
OLD_PATH = ROOT / "core" / "simcal" / "engine.py"
SEED = 7101


class Moved(unittest.TestCase):
    def test_alias_is_the_same_module(self):
        import core.simcal.engine as old
        self.assertIs(old, engine)
        self.assertEqual(engine.ENTRY, "core/simulator_inference/engine.py")
        self.assertIn("closure_study", engine.CLIENTS["propagation_fit"]["uses"])

    def test_cli_help_at_both_paths_without_numpy(self):
        for path in (NEW_PATH, OLD_PATH):
            with self.subTest(path=path.name):
                code = ("import sys, runpy; sys.modules['numpy'] = None; sys.argv = ['engine.py', '--help']; "
                        f"runpy.run_path({str(path)!r}, run_name='__main__')")
                res = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True,
                                     timeout=60)
                self.assertEqual(res.returncode, 0, res.stderr[-400:])
                self.assertIn("check", res.stdout)

    def test_contract_table_and_steward(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "simcal_engine.json").read_text("utf-8"))
        self.assertEqual(contract["entry"], engine.ENTRY)
        table = json.loads((ROOT / "core" / "stats" / "applicability_table.json").read_text("utf-8"))
        self.assertIn(engine.ENTRY, table["entries"] if "entries" in table else table)
        owners = json.loads((ROOT / "core" / "OWNERS.json").read_text("utf-8"))["modules"]
        self.assertEqual(owners["simulator_inference"]["steward"], "hep-statistics")
        self.assertIn("engine", owners["simulator_inference"]["files"])
        self.assertIn("engine", owners["simcal"]["files"])   # the alias stays a file of core/simcal

    @unittest.skipIf(np is None, "the check operation needs NumPy")
    def test_check_runs_at_the_old_path(self):
        """The documented CLI path keeps working: the same output at both paths."""
        import tempfile
        t = np.linspace(-1, 1, 12)
        doc = {"box": {"lo": [-1.0], "hi": [1.0]}, "degree": 2, "sigma": [0.1, 0.1],
               "design": [{"t": [float(x)], "y": [float(1 + x), float(x * x)]} for x in t[::2]],
               "held_out": [{"t": [float(x)], "y": [float(1 + x), float(x * x)]} for x in t[1::2]]}
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir) / "in.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            outs = [subprocess.run([sys.executable, str(path), "check", "--input", str(p)], capture_output=True,
                                   text=True, timeout=120) for path in (NEW_PATH, OLD_PATH)]
        self.assertEqual([o.returncode for o in outs], [0, 0], outs[0].stderr[-400:])
        self.assertEqual(outs[0].stdout, outs[1].stdout)


def _client(bias=0.0, width=1.0, fail_every=0, reason=None):
    """A linear-Gaussian client: pseudo-data y ~ N(point, sigma^2) per parameter, the estimate y + bias sigma, the
    interval estimate +- z_c width sigma (width 1: exact coverage); every fail_every-th fit does not converge (with
    `reason` as the seventh entry when given)."""
    from scipy.stats import norm
    sigma = np.array([0.1, 0.2])
    z68, z95 = norm.ppf(0.84), norm.ppf(0.975)
    calls = {"n": 0}

    def make_pseudo(pt, seed):
        return np.asarray(pt) + sigma * np.random.default_rng(seed).normal(size=len(pt))

    def fit_and_cover(pt, y, seed):
        calls["n"] += 1
        if fail_every and calls["n"] % fail_every == 0:
            return (False, None, None, None, {"n": 0, "X": 0}, True) + ((reason,) if reason else ())
        est = y + bias * sigma
        err = est - np.asarray(pt)
        return True, err, np.abs(err) <= z68 * width * sigma, np.abs(err) <= z95 * width * sigma, \
            {"n": 0, "X": 0}, True
    return make_pseudo, fit_and_cover, sigma


BOUNDS = [(0.0, 5.0), (-3.0, 3.0)]
CENTER = [1.0, 0.0]


@unittest.skipIf(np is None, "closure_study needs NumPy and SciPy")
class ClosureStudy(unittest.TestCase):
    def run_study(self, level="standard", seed=SEED, **kw):
        mk, fc, sigma = _client(**kw)
        return engine.closure_study(mk, fc, ["a", "b"], sigma, BOUNDS, CENTER, seed, level, which=0)

    def test_oracle_record(self):
        from core.simulator_inference import closure as C
        from core.stats.toy_ensemble import toy_seed
        rec = self.run_study()
        nc = C.n_c(2, "standard")
        self.assertEqual(rec["N_c"], nc)
        self.assertEqual(rec["N_c"]["N_c"], 93)
        interior, boundary = C.injection_points(None, BOUNDS, np.array([0.1, 0.2]), np.array(CENTER), 0)
        self.assertEqual(rec["injection_points"], {"interior": interior.tolist(), "boundary": boundary.tolist()})
        self.assertAlmostEqual(rec["injection_points"]["boundary"][0], 0.0 + 0.5 * 0.1)
        for k in ("interior", "boundary"):
            self.assertEqual(rec["ensembles"][k]["converged"], 93)
            self.assertEqual(rec["ensembles"][k]["not_converged"], 0)
            self.assertEqual(rec["ensembles"][k]["not_converged_reasons"], {})
        seeds = list(engine.closure_seeds(SEED, engine.BOUNDARY_INDEX_OFFSET))[:3]
        self.assertEqual(seeds, [toy_seed(SEED, engine.BOUNDARY_INDEX_OFFSET + i) for i in range(3)])
        self.assertEqual(rec["boundary_parameter"], "a")
        self.assertEqual(rec["decision"]["family"], 3 * 2)        # bias for 2 parameters + 68% at 2 points x 2
        ens = rec["ensembles"]["interior"]
        for i, n in enumerate(("a", "b")):                         # the additive counts reproduce G8's bias
            self.assertAlmostEqual(ens["error_sum"][n] / ens["converged"], rec["decision"]["b_bar"][i], places=12)
            self.assertLessEqual(ens["cover68"][n], ens["cover95"][n])
            self.assertGreaterEqual(ens["error_sum_sq"][n], ens["error_sum"][n] ** 2 / ens["converged"])
        self.assertEqual(rec, self.run_study())                    # deterministic in the seed

    def test_exact_client_passes_both_levels(self):
        for level, n in (("standard", 93), ("full", 483)):
            with self.subTest(level=level):
                rec = self.run_study(level=level)
                self.assertEqual(rec["N_c"]["N_c"], n)
                self.assertEqual((rec["status"], rec["decision"]["status"]), ("passed", "passed"),
                                 rec["decision"].get("fails"))

    def test_biased_client_fails_bias(self):
        rec = self.run_study(bias=1.0)
        self.assertEqual(rec["status"], "failed")
        self.assertEqual(rec["decision"]["finding"], "g8.closure")
        self.assertIn("bias", {f["test"] for f in rec["decision"]["fails"]})

    def test_undercovering_interval_fails_coverage(self):
        rec = self.run_study(width=0.5)
        self.assertEqual(rec["status"], "failed")
        self.assertIn("cover68", {f["test"] for f in rec["decision"]["fails"]})
        self.assertNotIn("bias", {f["test"] for f in rec["decision"]["fails"]})

    def test_failing_fits_stop_the_ensemble(self):
        rec = self.run_study(fail_every=3)          # a third of the fits fail: far above eps_max = 1%
        self.assertEqual((rec["status"], rec["decision"]["finding"]), ("failed", "g8.ratio_test"))
        self.assertLess(rec["ensembles"]["interior"]["converged"], 93)

    def test_rare_failures_are_replaced(self):
        rec = self.run_study(fail_every=150)        # below the ratio test's k*: replaced, not counted as not covered
        self.assertEqual(rec["ensembles"]["interior"]["converged"], 93)
        self.assertGreater(rec["ensembles"]["interior"]["not_converged"] + rec["ensembles"]["boundary"]
                           ["not_converged"], 0)
        self.assertNotEqual(rec["decision"].get("finding"), "g8.ratio_test")
        for k in ("interior", "boundary"):        # a client without a reason: counted as unrecorded
            e = rec["ensembles"][k]
            self.assertEqual(sum(e["not_converged_reasons"].values()), e["not_converged"])
            self.assertEqual(set(e["not_converged_reasons"]) - {"unrecorded"}, set())

    def test_failure_reasons_are_counted(self):
        rec = self.run_study(fail_every=150, reason="fit:restart-cap")
        n = {k: rec["ensembles"][k]["not_converged"] for k in ("interior", "boundary")}
        self.assertGreater(sum(n.values()), 0)
        for k, v in n.items():
            self.assertEqual(rec["ensembles"][k]["not_converged_reasons"], {"fit:restart-cap": v} if v else {})
        plain = self.run_study(fail_every=150)    # the reason is recorded, nothing else changes
        for k in ("interior", "boundary"):
            plain["ensembles"][k].pop("not_converged_reasons")
            rec["ensembles"][k].pop("not_converged_reasons")
        self.assertEqual(rec, plain)

    def test_bad_inputs(self):
        mk, fc, sigma = _client()
        cases = [dict(level="loose"), dict(sigma_design=[0.1]), dict(sigma_design=[0.1, 0.0]), dict(which=2),
                 dict(bounds=[(0.0, 0.3), (-3.0, 3.0)]), dict(bounds=[(-np.inf, 5.0), (-3.0, 3.0)])]
        for kw in cases:
            with self.subTest(**{k: str(v) for k, v in kw.items()}):
                args = dict(names=["a", "b"], sigma_design=sigma, bounds=BOUNDS, center=CENTER, seed=SEED,
                            level="standard", which=0)
                args.update(kw)
                with self.assertRaises(engine.EngineError) as cm:
                    engine.closure_study(mk, fc, **args)
                self.assertEqual(cm.exception.code, "closure-input")


MOVED = ("likelihood", "fit", "closure")          # FUP4-R3B (user decision 2026-12-20, option A)
STAYED = ("design", "emulator", "pooling")         # simcal workflow modules (the recorded remaining deviation)
# Importers left on the old paths on purpose: the simcal task's gate and study harnesses (tests/core/simcal_phase*.py;
# the phase-1..4 gates are protected by tests/core/simcal_phase5_gates.py PROTECTED, the others are the records of
# finished simcal studies), which may change only with the simcal author's approval. The aliases serve them.
OLD_PATH_IMPORTERS_KEPT = "tests/core/simcal_phase"


def _fresh(code: str) -> dict:
    """Run `code` in a fresh interpreter (empty module cache) and return the JSON it prints."""
    res = subprocess.run([sys.executable, "-I", "-B", "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r})\n" + code],
                         capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        raise AssertionError(res.stderr[-800:])
    return json.loads(res.stdout)


@unittest.skipIf(np is None, "the moved components need NumPy and SciPy")
class ComponentsMoved(unittest.TestCase):
    """FUP4-R3B: likelihood, fit and closure live in core/simulator_inference; each old core/simcal path is the same
    module object and warns once (DeprecationWarning naming the new path); the new paths and every in-tree caller
    give no warning."""

    WATCH = ("import json, warnings\nwarnings.simplefilter('always')\n"
             "with warnings.catch_warnings(record=True) as caught:\n"
             "    warnings.simplefilter('always')\n")

    def test_old_paths_are_the_same_module_and_warn_once(self):
        for name in MOVED:
            with self.subTest(component=name):
                out = _fresh(self.WATCH
                             + f"    import core.simcal.{name} as a\n"
                             + f"    import core.simcal.{name} as b\n"
                             + f"    from core.simcal import {name} as c\n"
                             + f"    import core.simulator_inference.{name} as n\n"
                             + "    import core.simcal as pkg\n"
                             + "print(json.dumps({'same': a is b is c is n and getattr(pkg, %r) is n, 'name': n.__name__,"
                               " 'file': n.__file__, 'dep': [str(w.message) for w in caught"
                               " if issubclass(w.category, DeprecationWarning)]}))" % name)
                self.assertTrue(out["same"])
                self.assertEqual(out["name"], f"core.simulator_inference.{name}")
                self.assertTrue(out["file"].endswith(f"core/simulator_inference/{name}.py"))
                old = [m for m in out["dep"] if f"core.simcal.{name}" in m]
                self.assertEqual(len(old), 1, out["dep"])
                self.assertIn(f"core.simulator_inference.{name}", old[0])

    def test_new_paths_and_in_tree_callers_do_not_warn(self):
        out = _fresh(self.WATCH
                     + "    from core.simulator_inference import likelihood, fit, closure, engine\n"
                     + "    from core.simcal import pooling, design, emulator, identify, validate, shift, interval\n"
                     + "    from core.simcal import vmodel_infer, toys_linear, data_checks, design_noise, problems\n"
                     + "    from core.simcal import toy_problem, evaluator_problem, cherenkov_standin\n"
                     + "    from core.stats import sample_covariance\n"
                     + "    [getattr(engine, c) for c in engine.COMPONENTS]\n"
                     + "print(json.dumps([str(w.message) for w in caught if 'core.simcal.' in str(w.message)]))")
        self.assertEqual(out, [])

    def test_engine_components(self):
        for name in MOVED:
            self.assertEqual(getattr(engine, name).__name__, f"core.simulator_inference.{name}")
        for name in STAYED:
            self.assertEqual(getattr(engine, name).__name__, f"core.simcal.{name}")

    def test_no_in_tree_import_of_an_old_path(self):
        """Every .py file of the plugin imports the moved components by their new path, except the aliases
        themselves, the alias tests and the simcal harnesses named in OLD_PATH_IMPORTERS_KEPT."""
        import ast
        aliases = {f"core/simcal/{n}.py" for n in MOVED}
        bad = []
        for path in sorted(ROOT.rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            if rel in aliases or rel == "tests/core/test_simulator_inference.py" or \
                    rel.startswith(OLD_PATH_IMPORTERS_KEPT) or "/." in "/" + rel:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            in_simcal = rel.startswith("core/simcal/")
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    hit = [a.name for a in node.names if a.name in {f"core.simcal.{n}" for n in MOVED}]
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    names = {a.name for a in node.names}
                    hit = []
                    if mod in {f"core.simcal.{n}" for n in MOVED}:
                        hit = [mod]
                    elif mod == "core.simcal" or (in_simcal and node.level == 1 and not mod):
                        hit = sorted(names & set(MOVED))
                    elif in_simcal and node.level == 1 and mod in MOVED:
                        hit = [mod]
                else:
                    continue
                if hit:
                    bad.append(f"{rel}:{node.lineno} {hit}")
        self.assertEqual(bad, [])

    def test_steward_files(self):
        owners = json.loads((ROOT / "core" / "OWNERS.json").read_text("utf-8"))["modules"]
        for name in MOVED:
            self.assertIn(name, owners["simulator_inference"]["files"])
            self.assertIn(name, owners["simcal"]["files"])    # the alias stays a file of core/simcal
            self.assertTrue((ROOT / "core" / "simulator_inference" / f"{name}.py").is_file())


if __name__ == "__main__":
    unittest.main()

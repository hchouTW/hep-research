"""tail_extrapolation.py with target sf: extrapolation of a data/MC correction factor beyond its control sample
(hep-measurement strengthening, WP-B). Oracles: hep-detector's efficiency_correction_factors.py for the fits inside the
control sample, a closed-form weighted mean and generalized least squares, a fully correlated systematic, the refusal
beyond the declared range, and coverage in toys with a known factor. Inputs are SYNTHETIC."""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "tail_extrapolation.py"
PRODUCER = PLUGIN / "skills" / "hep-detector" / "scripts" / "efficiency_correction_factors.py"
sys.path[:0] = [str(PLUGIN), str(SCRIPT.parent)]
try:
    import numpy as np
    import scipy  # noqa: F401
    import build_covariance
    import tail_extrapolation as te
    HAVE = True
except ImportError:
    HAVE = False

EDGES = [2.0 ** i for i in range(9)]
FAMILIES = ("constant", "linear", "log-linear", "log-quadratic")


def run(command, folder, document, *options):
    path = Path(folder) / "input.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    done = subprocess.run([sys.executable, "-B", str(command), "--input", str(path), *options],
                          capture_output=True, text=True, timeout=300)
    return done.returncode, json.loads(done.stdout) if done.stdout.strip() else done.stderr


def settings(**changes):
    out = {"target": "sf", "variable": "SYNTHETIC x", "control_region": [1, 256], "validation_region": [64, 256],
           "start": 128, "max_range": 512, "evaluate_at": [150, 300, 512], "models": ["constant", "log-linear"],
           "nominal": "log-linear", "validation_alpha": 0.05, "cl": 0.6827}
    out.update(changes)
    return {k: v for k, v in out.items() if v is not ...}


@unittest.skipUnless(HAVE, "NumPy or SciPy is missing")
class Extrapolation(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.x = np.sqrt(np.array(EDGES[:-1]) * np.array(EDGES[1:]))

    def factors(self, slope=-0.008, seed=3, model=None, weighted=False, systematics=(), trials=60000):
        """An output of hep-detector's tool for a factor 1 + slope ln x."""
        rng = np.random.default_rng(seed)
        total = np.rint(trials * self.x ** -0.8).astype(int)
        passing = rng.binomial(total, 0.85 * (1 + slope * np.log(self.x)))
        passing_mc = rng.binomial(2 * total, 0.85)
        document = {"variable": {"name": "x", "unit": "1"}, "edges": EDGES, "mode": "model" if model else "binned",
                    "data": {"pass": passing.tolist(), "total": total.tolist()},
                    "mc": {"pass": passing_mc.tolist(), "total": (2 * total).tolist()}}
        if weighted:
            weights = [rng.gamma(4, 0.25, 2 * n) for n in total]
            document["mc"] = {"pass_weights": [w[:k].tolist() for w, k in zip(weights, passing_mc)],
                              "fail_weights": [w[k:].tolist() for w, k in zip(weights, passing_mc)]}
        if model:
            document["model"] = model
        if systematics:
            document["systematics"] = list(systematics)
        code, result = run(PRODUCER, self.folder, document)
        self.assertEqual(code, 0, result)
        (self.folder / "factors.json").write_text(json.dumps(result), encoding="utf-8")
        return result

    def extrapolate(self, code=0, options=(), **changes):
        got, result = run(SCRIPT, self.folder, settings(**{"correction_factors": "factors.json", **changes}), *options)
        self.assertEqual(got, code, result)
        return result

    def test_fits_of_the_detector_tool(self):
        for weighted in (False, True):
            for family in FAMILIES:
                with self.subTest(family=family, weighted=weighted):
                    oracle = self.factors(model=family, weighted=weighted, trials=6000 if weighted else 60000)["fit"]
                    fit = self.extrapolate(validation_region=..., evaluate_at=self.x.tolist(), models=[family],
                                           nominal=family)["models"][family]["fit"]
                    error = np.sqrt(np.diag(oracle["covariance"]))
                    shift = np.abs(np.array(fit["parameters"]) - oracle["parameters"]) / error
                    self.assertLess(shift.max(), 1e-4)
                    np.testing.assert_allclose(np.array(fit["covariance"]) / np.outer(error, error),
                                               np.array(oracle["covariance"]) / np.outer(error, error), atol=1e-4)

    def test_chi_square_form_is_generalized_least_squares(self):
        errors = np.geomspace(0.004, 0.02, 8)
        covariance = np.outer(errors, errors) * (np.eye(8) + 0.3 * (np.eye(8, k=1) + np.eye(8, k=-1)))
        values = 1 - 0.01 * np.log(self.x) + errors * [1, -1, 0.5, 0, -0.5, 1, 0.3, -0.8]
        source = {"edges": EDGES, "x": self.x.tolist(), "values": values.tolist(), "covariance": covariance.tolist()}
        result = self.extrapolate(correction_factors=..., factors=source)
        points = np.array([150.0, 300.0, 512.0])
        design, target = np.stack([np.ones(8), np.log(self.x)], 1), np.stack([np.ones(3), np.log(points)], 1)
        weight = np.linalg.inv(covariance)
        fitted = np.linalg.inv(design.T @ weight @ design)
        found = result["models"]["log-linear"]["points"]
        np.testing.assert_allclose(found["value"], target @ fitted @ design.T @ weight @ values, rtol=1e-9)
        np.testing.assert_allclose(found["sigma_stat"], np.sqrt(np.diag(target @ fitted @ target.T)), rtol=1e-9)
        # validation: the residuals of the last two bins against the fit of the first six
        early, late = design[:6], design[6:]
        gain = np.linalg.inv(early.T @ np.linalg.inv(covariance[:6, :6]) @ early) @ early.T @ np.linalg.inv(covariance[:6, :6])
        residual = np.hstack([-late @ gain, np.eye(2)])
        inverse = np.linalg.inv(residual @ covariance @ residual.T)
        check = result["models"]["log-linear"]["validation"]
        self.assertAlmostEqual(check["sigma"], 1 / math.sqrt(inverse.sum()), places=12)
        self.assertAlmostEqual(check["deviation"], (inverse @ residual @ values).sum() / inverse.sum(), places=12)

    def test_common_systematic_stays_common(self):
        self.factors(systematics=[{"name": "common", "sigma": [0.004] * 8, "correlation": "full"}])
        result = self.extrapolate(models=list(FAMILIES), validation_region=[64, 256])
        for family in FAMILIES:
            with self.subTest(family=family):
                np.testing.assert_allclose(result["models"][family]["points"]["sigma_syst"], 0.004, rtol=1e-9)

    def test_refusal_beyond_the_declared_range(self):
        self.factors()
        inside = self.extrapolate(evaluate_at=[300, 512])
        self.assertEqual(inside["status"], "ok")
        self.assertEqual([p["region"] for p in inside["points"]], ["extrapolated", "extrapolated"])
        refused = self.extrapolate(code=1, evaluate_at=[300, 512.001])
        self.assertEqual(refused["status"], "refused")
        self.assertTrue(all(m["points"] is None for m in refused["models"].values()))
        self.assertIsNone(refused["handover"])
        self.assertEqual([refused["envelope"][k] for k in ("low", "high", "interval", "gaussian_sigma")], [None] * 4)
        self.assertEqual((self.condition(inside), self.condition(refused)), ("pass", "fail"))

    @staticmethod
    def condition(result, name="sf-range-within-max-range"):
        found = [row for row in result["assumption_ledger"] if name in json.dumps(row)]
        assert len(found) == 1, found
        return found[0]["result"]

    def test_extrapolation_downwards(self):
        self.factors()
        lower = {"validation_region": [1, 4], "start": 2, "control_region": [1, 256], "max_range": 0.5}
        result = self.extrapolate(evaluate_at=[0.5, 1.5, 3], **lower)
        self.assertEqual([p["region"] for p in result["points"]], ["extrapolated", "fitted", "before start"])
        self.assertEqual(self.extrapolate(code=1, evaluate_at=[0.49], **lower)["status"], "refused")

    def test_inputs_without_a_declared_limit(self):
        self.factors()
        for case, changes in {"no start": {"start": ...}, "no range": {"max_range": ...}, "no level": {"cl": ...},
                              "no validation level": {"validation_alpha": ...}, "range inside": {"max_range": 200},
                              "start outside": {"start": 300}, "extrapolation without validation": {"validation_region": ...},
                              "validation region not at the edge": {"validation_region": [16, 64]},
                              "validation region is everything": {"validation_region": [1, 256]},
                              "far side": {"evaluate_at": [0.5]}, "misspelled key": {"max_rnage": 512},
                              "both sources": {"factors": {"edges": EDGES, "values": [1.0] * 8,
                                                            "covariance": (1e-4 * np.eye(8)).tolist()}}, "unknown family": {"models": ["cubic"], "nominal": "cubic"},
                              "nominal not fitted": {"nominal": "linear"}}.items():
            with self.subTest(case=case):
                code, result = run(SCRIPT, self.folder, settings(**{"correction_factors": "factors.json", **changes}))
                self.assertEqual(code, 2, result)

    def test_wrong_family_fails_and_gives_no_envelope(self):
        x, errors = self.x, np.full(8, 0.004)
        source = {"edges": EDGES, "x": x.tolist(), "covariance": np.diag(errors ** 2).tolist(),
                  "values": (0.99 - 0.04 * np.maximum(0, np.log(x / 20))).tolist()}
        result = self.extrapolate(code=1, correction_factors=..., factors=source)
        self.assertFalse(result["models"]["log-linear"]["validation"]["passed"])
        self.assertIsNone(result["envelope"]["interval"])
        self.assertIsNone(result["handover"])
        self.assertIn("not a correction factor", json.dumps(result["assumption_ledger"]))

    def test_envelope_and_handover(self):
        self.factors(slope=-0.002, systematics=[{"name": "a", "sigma": [0.002] * 8, "correlation": "none"}])
        plain = self.extrapolate()
        self.assertEqual(plain["envelope"]["models"], ["constant", "log-linear"])
        self.assertIsNone(plain["envelope"]["gaussian_sigma"])
        self.assertEqual(len(plain["handover"]["build_covariance_sources"]), 1)
        values = np.array([plain["models"][k]["points"]["value"] for k in ("constant", "log-linear")])
        np.testing.assert_allclose(plain["envelope"]["low"], values.min(axis=0))
        np.testing.assert_allclose(plain["envelope"]["high"], values.max(axis=0))
        spread = self.extrapolate(envelope_prescription="half-range")
        half = (values.max(axis=0) - values.min(axis=0)) / 2
        np.testing.assert_allclose(spread["envelope"]["gaussian_sigma"], half)
        handover = spread["handover"]
        flux = np.array([3.0, 2.0, 1.0])
        built = build_covariance.build({"values": flux.tolist(), "sources": handover["build_covariance_sources"]})
        value = np.array(handover["value"])
        relative = np.array(handover["covariance"]) / np.outer(value, value) + np.outer(half / value, half / value)
        np.testing.assert_allclose(built["total"], relative * np.outer(flux, flux), rtol=1e-9)

    def test_bins_without_a_factor_are_left_out(self):
        self.factors()
        document = json.loads((self.folder / "factors.json").read_text(encoding="utf-8"))
        whole = self.extrapolate()
        document["status"] = "refused"
        (self.folder / "factors.json").write_text(json.dumps(document), encoding="utf-8")
        code, _ = run(SCRIPT, self.folder, settings(correction_factors="factors.json"))
        self.assertEqual(code, 2)
        document["status"] = "ok"
        document["bins"][2]["data"].pop("efficiency")
        used = [i for i in range(8) if i != 2]
        components = {k: np.array(v)[np.ix_(used, used)].tolist() for k, v in document["covariance"]["components"].items()}
        document["covariance"].update(bins=used, components=components)
        (self.folder / "factors.json").write_text(json.dumps(document), encoding="utf-8")
        fewer = self.extrapolate()
        self.assertTrue(any("[2]" in w for w in fewer["warnings"]))
        self.assertGreater(fewer["models"]["constant"]["points"]["sigma_stat"][0],
                           whole["models"]["constant"]["points"]["sigma_stat"][0])

    def test_control_region_ends_with_the_factors(self):
        """Declared bins without a factor at an end would hide an extrapolation."""
        document = self.factors()
        for empty in ([4, 5, 6, 7], [7], [5, 7], [0]):
            with self.subTest(empty=empty):
                changed = json.loads(json.dumps(document))
                used = [i for i in range(8) if i not in empty]
                for i in empty:
                    changed["bins"][i]["data"].pop("efficiency")
                blocks = {k: np.array(v)[np.ix_(used, used)].tolist() for k, v in changed["covariance"]["components"].items()}
                changed["covariance"].update(bins=used, components=blocks)
                (self.folder / "factors.json").write_text(json.dumps(changed), encoding="utf-8")
                for extra in ({"validation_region": ..., "evaluate_at": [150]}, {"validation_region": [32, 256]}):
                    code, result = run(SCRIPT, self.folder, settings(correction_factors="factors.json", **extra))
                    self.assertEqual(code, 2)
                    self.assertRegex(result["error"], "no factor|no bin with a factor")

    @staticmethod
    def best_efficiency(r, k, n, m, w):
        """Numerical maximum of the likelihood of one bin over its MC efficiency."""
        from scipy.optimize import minimize_scalar
        from scipy.special import xlogy

        def loss(e):
            return -(xlogy(k, r * e) + xlogy(n - k, max(0.0, 1 - r * e)) + xlogy(m, e) + xlogy(w - m, 1 - e))
        top = min(1.0, 1.0 / r)
        inner = minimize_scalar(loss, bounds=(1e-6, top), method="bounded", options={"xatol": 1e-12})
        return min(((loss(e), e) for e in (inner.x, top) if np.isfinite(loss(e))))

    def test_validation_error_in_counts_mode(self):
        """Constant family: the error of the mean deviation from the bin variances, the fit and an independent systematic."""
        for size in (0.0, 0.01):
            with self.subTest(systematic=size):
                extra = [{"name": "a", "sigma": [size] * 8, "correlation": "none"}] if size else []
                document = self.factors(slope=0.0, systematics=extra)
                rows = [(b["data"]["pass"], b["data"]["total"], b["mc"]["pass"], b["mc"]["total"]) for b in document["bins"]]
                from scipy.optimize import minimize_scalar
                r = minimize_scalar(lambda v: sum(self.best_efficiency(v, *row)[0] for row in rows[:6]),
                                    bounds=(0.9, 1.1), method="bounded", options={"xatol": 1e-10}).x
                variance = []
                for row in rows:
                    e, (_, n, _, w) = self.best_efficiency(r, *row)[1], row
                    variance.append(r ** 2 * ((1 - r * e) / (n * r * e) + (1 - e) / (w * e)))
                share = 1 / np.array(variance[:6])
                fitted = 1 / share.sum() + size ** 2 * (share ** 2).sum() / share.sum() ** 2
                total = np.diag(np.array(variance[6:]) + size ** 2) + fitted
                sigma = 1 / math.sqrt(np.linalg.inv(total).sum())
                check = self.extrapolate(models=["constant"], nominal="constant")["models"]["constant"]["validation"]
                self.assertAlmostEqual(check["sigma"] / sigma, 1, places=4)

    def test_bins_where_every_event_passes(self):
        """The fit against a direct maximization when the factor is above 1 and some data bins have no failing event."""
        from scipy.optimize import minimize_scalar
        document = self.factors()
        rows = [(50, 50, 180, 200), (100, 100, 185, 200), (400, 400, 1140, 1200), (900, 1000, 1700, 2000)] * 2
        for entry, (k, n, m, w) in zip(document["bins"], rows):
            entry["data"].update({"pass": k, "total": n, "efficiency": k / n})
            entry["mc"].update({"pass": m, "total": w, "efficiency": m / w})
        (self.folder / "factors.json").write_text(json.dumps(document), encoding="utf-8")
        best = minimize_scalar(lambda v: sum(self.best_efficiency(v, *row)[0] for row in rows), bounds=(0.9, 1.2),
                               method="bounded", options={"xatol": 1e-9}).x
        self.assertGreater(best * 0.95, 1)  # the limit e = 1/r is reached in a bin
        fit = self.extrapolate(models=["constant"], nominal="constant", validation_region=...,
                               evaluate_at=[150])["models"]["constant"]["fit"]
        self.assertTrue(fit["converged"], fit)
        self.assertAlmostEqual(fit["parameters"][0], best, places=6)

    def test_goodness_of_fit(self):
        """Deviations that cancel in the validation are reported by the fit; systematics count as errors of the factors."""
        source = {"edges": EDGES, "x": self.x.tolist(), "values": [1, 1, 1, 1, 1, 1, 1.05, 0.95],
                  "covariance": (0.005 ** 2 * np.eye(8)).tolist()}
        chosen = {"correction_factors": ..., "models": ["constant"], "nominal": "constant"}
        result = self.extrapolate(factors=source, **chosen)
        self.assertTrue(result["models"]["constant"]["validation"]["passed"])
        self.assertLess(result["models"]["constant"]["fit"]["p_value"], 1e-30)
        self.assertEqual(self.condition(result, "sf-fit-describes-factors"), "fail")
        rng, p_values = np.random.default_rng(20261228), []
        for _ in range(400):
            values = 1 + math.hypot(0.005, 0.02) * rng.standard_normal(8) + 0.01 * rng.standard_normal()
            document = settings(factors={**source, "values": values.tolist(), "systematics": {
                "separate": (0.02 ** 2 * np.eye(8)).tolist(), "common": np.full((8, 8), 0.01 ** 2).tolist()}}, **chosen)
            p_values.append(te.analyse(document, self.folder)["models"]["constant"]["fit"]["p_value"])
        self.assertAlmostEqual(float(np.mean(p_values)), 0.5, delta=4 / math.sqrt(12 * 400))
        self.assertLess(np.mean(np.array(p_values) < 0.01), 0.03)

    def test_goodness_of_fit_values(self):
        """Against the chi-square of contrasts orthogonal to a constant, with comparable statistical and systematic errors."""
        from scipy.linalg import null_space
        from scipy.stats import chi2
        contrast = null_space(np.ones((1, 8))).T
        size = 0.005
        values = np.array([1.003, 0.996, 1.008, 0.991, 1.002, 1.011, 0.994, 1.001])

        def expected(measured, variance):
            vector = contrast @ measured
            return vector @ np.linalg.solve(contrast @ np.diag(variance) @ contrast.T, vector)
        source = {"edges": EDGES, "x": self.x.tolist(), "values": values.tolist(),
                  "covariance": (size ** 2 * np.eye(8)).tolist(), "systematics": {"a": (size ** 2 * np.eye(8)).tolist()}}
        chosen = {"models": ["constant"], "nominal": "constant"}
        fit = self.extrapolate(correction_factors=..., factors=source, **chosen)["models"]["constant"]["fit"]
        statistic = expected(values, np.full(8, 2 * size ** 2))
        self.assertAlmostEqual(fit["statistic"], statistic, places=9)
        self.assertAlmostEqual(fit["p_value"], chi2.sf(statistic, 7), places=9)
        straight = null_space(np.stack([np.ones(8), np.log(self.x)])).T  # two parameters
        fit = self.extrapolate(correction_factors=..., factors=source, models=["log-linear"])["models"]["log-linear"]["fit"]
        statistic = ((straight @ values) ** 2).sum() / (2 * size ** 2)
        self.assertAlmostEqual(fit["statistic"], statistic, places=9)
        self.assertAlmostEqual(fit["p_value"], chi2.sf(statistic, 6), places=9)
        document = self.factors(slope=0.0, systematics=[{"name": "a", "sigma": [size] * 8, "correlation": "none"}])
        fit = self.extrapolate(**chosen)["models"]["constant"]["fit"]
        r, variance, measured = fit["parameters"][0], [], []
        for entry in document["bins"]:
            k, n, m, w = entry["data"]["pass"], entry["data"]["total"], entry["mc"]["pass"], entry["mc"]["total"]
            e = self.best_efficiency(r, k, n, m, w)[1]
            variance.append(r ** 2 * ((1 - r * e) / (n * r * e) + (1 - e) / (w * e)) + size ** 2)
            measured.append(k / n / (m / w))
        # equal to second order only: the binomial fit is not exactly linear in the factors
        self.assertAlmostEqual(fit["statistic"] / expected(np.array(measured), np.array(variance)), 1, delta=2e-3)
        # two parameters: the residuals have a second-order part in the space of the fit, which must not count
        fit = self.extrapolate(models=["log-linear"])["models"]["log-linear"]["fit"]
        vector = straight @ measured
        statistic = vector @ np.linalg.solve(straight @ np.diag(variance) @ straight.T, vector)
        self.assertAlmostEqual(fit["statistic"] / statistic, 1, delta=1e-2)

    def test_no_degree_of_freedom_is_not_checked(self):
        source = {"edges": [1, 4, 16, 64], "x": [2, 8, 32], "values": [1, 0.99, 0.98],
                  "covariance": (0.005 ** 2 * np.eye(3)).tolist()}
        result = self.extrapolate(correction_factors=..., factors=source, control_region=[1, 64], validation_region=...,
                                  start=16, max_range=128, evaluate_at=[32], models=["log-quadratic"],
                                  nominal="log-quadratic")
        self.assertIsNone(result["models"]["log-quadratic"]["fit"]["p_value"])
        self.assertEqual(self.condition(result, "sf-fit-describes-factors"), "not-checked")

    def test_goodness_of_fit_of_counts_with_systematics(self):
        rng, p_values = np.random.default_rng(20261229), []
        document = self.factors(slope=0.0, systematics=[{"name": "a", "sigma": [0.02] * 8, "correlation": "none"}])
        for _ in range(300):
            for entry in document["bins"]:
                n, w = entry["data"]["total"], entry["mc"]["total"]
                k, m = rng.binomial(n, 0.85 * (1 + 0.02 * rng.standard_normal())), rng.binomial(w, 0.85)
                entry["data"].update({"pass": int(k), "efficiency": k / n})
                entry["mc"].update({"pass": int(m), "efficiency": m / w})
            (self.folder / "factors.json").write_text(json.dumps(document), encoding="utf-8")
            chosen = settings(correction_factors="factors.json", models=["constant"], nominal="constant")
            p_values.append(te.analyse(chosen, self.folder)["models"]["constant"]["fit"]["p_value"])
        self.assertAlmostEqual(float(np.mean(p_values)), 0.5, delta=4 / math.sqrt(12 * 300))

    def test_failed_family_is_not_in_the_envelope(self):
        source = {"edges": EDGES, "x": self.x.tolist(), "covariance": (0.002 ** 2 * np.eye(8)).tolist(),
                  "values": (1 - 0.01 * np.log(self.x)).tolist()}
        result = self.extrapolate(correction_factors=..., factors=source)
        self.assertFalse(result["models"]["constant"]["validation"]["passed"])
        self.assertEqual(result["envelope"]["models"], ["log-linear"])
        self.assertEqual(result["envelope"]["low"], result["models"]["log-linear"]["points"]["value"])
        self.assertEqual(result["envelope"]["high"], result["envelope"]["low"])

    def test_no_regular_maximum_is_a_failure(self):
        self.factors()
        document = json.loads((self.folder / "factors.json").read_text(encoding="utf-8"))
        for row in document["bins"]:
            row["data"].update({"total": 60, "pass": 60, "efficiency": 1.0})
            row["mc"].update({"total": 120, "pass": 120, "efficiency": 1.0})
        (self.folder / "factors.json").write_text(json.dumps(document), encoding="utf-8")
        result = self.extrapolate(code=1)
        self.assertFalse(result["models"]["log-linear"]["fit"]["converged"])
        self.assertIsNone(result["handover"])

    def test_plugin_family(self):
        self.factors()
        (self.folder / "curve.py").write_text("import math\nSTART = [1.0, 0.0]\n\n\ndef value(theta, x):\n"
                                              "    return theta[0] + theta[1] * math.log(x)\n", encoding="utf-8")
        chosen = {"models": ["log-linear", "plugin"], "plugin": "curve.py"}
        code, _ = run(SCRIPT, self.folder, settings(correction_factors="factors.json", **chosen))
        self.assertEqual(code, 2)
        found = self.extrapolate(options=["--allow-plugin"], **chosen)["models"]
        for key in ("value", "sigma_stat"):
            np.testing.assert_allclose(found["plugin"]["points"][key], found["log-linear"]["points"][key], rtol=1e-5)

    def test_background_mode_has_the_condition(self):
        counts = [900, 600, 400, 270, 180, 120, 80, 55, 36, 24]
        document = {"edges": list(range(100, 201, 10)), "counts": counts, "control_region": [100, 160],
                    "validation_region": [140, 160], "signal_region": [160, 200], "models": ["exponential"],
                    "nominal": "exponential", "max_extrapolation": 40, "validation_alpha": 0.05, "cl": 0.6827}
        _, result = run(SCRIPT, self.folder, document)
        self.assertEqual(self.condition(result), "pass")

    def test_coverage(self):
        """300 toys at the far end; the registered study has 4,000 per truth."""
        rng, errors = np.random.default_rng(20261227), np.geomspace(0.004, 0.02, 8)
        truth = 1 - 0.008 * np.log(self.x)
        source = {"edges": EDGES, "x": self.x.tolist(), "covariance": np.diag(errors ** 2).tolist()}
        covered = 0
        for _ in range(300):
            document = settings(factors={**source, "values": (truth + errors * rng.standard_normal(8)).tolist()},
                                evaluate_at=[512], models=["log-linear"])
            low, high = te.analyse(document, self.folder)["models"]["log-linear"]["points"]["interval"][0]
            covered += low <= 1 - 0.008 * math.log(512) <= high
        self.assertLess(abs(covered / 300 - 0.6827), 4 * math.sqrt(0.6827 * 0.3173 / 300))


if __name__ == "__main__":
    unittest.main()

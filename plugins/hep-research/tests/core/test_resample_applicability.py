"""hep-statistics INF-2: the applicability conditions of core/stats/resample.py (contracts/tool_contracts/resample.json).

Every declared condition of every operation is driven to fire on an input outside it (and to pass inside it), each
route runs the operation switched to in-process (the output carries method_switched_from and both ledgers), the exit
codes follow core/status.py (refused and failed 1, rejected 2, incomplete 3), overrides and declarations are recorded,
the validated-range caps behave as declared, and the ledger reaches the statistical-result artifact and the
publication gate unchanged (spec 7.1 parts 3 and 4). All inputs SYNTHETIC.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402
from core.stats import resample as rs  # noqa: E402


def gauss(n, seed, mu=0.0):
    r = random.Random(seed)
    return [r.gauss(mu, 1.0) for _ in range(n)]


def autoregressive_series(n, rho, seed):
    r = random.Random(seed)
    x, prev = [], 0.0
    for _ in range(n):
        prev = rho * prev + r.gauss(0, 1)
        x.append(prev)
    return x


class Base(unittest.TestCase):
    def setUp(self):
        self.workdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.workdir.cleanup)

    def file(self, doc, name="in.json"):
        p = Path(self.workdir.name) / name
        p.write_text(json.dumps(doc))
        return str(p)

    def run_cli(self, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rs.main(argv)
        return code, json.loads(buf.getvalue())

    def sample(self, x, order="exchangeable", **extra):
        return self.file(dict(sample=x, order=order, **extra))

    def item(self, out, name, source=None):
        hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name
                and (source is None or i["source"] == source)]
        return hits[-1] if hits else None


class Routes(Base):
    def test_serial_correlation_routes_to_the_block_bootstrap(self):
        f = self.sample(autoregressive_series(600, 0.6, 1), order="sequential")
        code, out = self.run_cli(["bootstrap", "--input", f, "--statistic", "mean", "--method", "bca", "--seed", "1",
                                  "--resamples", "500"])
        self.assertEqual(code, 0, out)
        self.assertEqual(out["operation"], "block-bootstrap")
        self.assertEqual(out["method_switched_from"], "bootstrap")
        it = self.item(out, "serial-correlation")
        self.assertEqual((it["result"], it["action"], it["method_switched_to"]), ("fail", "method-switched",
                                                                                 "block-bootstrap"))
        self.assertEqual(out["block"]["length"], rs.default_block_length(600))
        self.assertIn("rule", out["block"])
        # an exchangeable sample is not tested (the condition does not apply, so it is not listed)
        code, out = self.run_cli(["bootstrap", "--input", self.sample(autoregressive_series(600, 0.6, 1)), "--statistic", "mean",
                                  "--method", "bca", "--seed", "1", "--resamples", "500"])
        self.assertIsNone(self.item(out, "serial-correlation"))
        self.assertEqual(out["operation"], "bootstrap")

    def test_serial_correlation_passes_on_independent_sequential_values(self):
        code, out = self.run_cli(["bootstrap", "--input", self.sample(gauss(300, 4), order="sequential"),
                                  "--statistic", "mean", "--method", "percentile", "--seed", "1", "--resamples", "500"])
        self.assertEqual(self.item(out, "serial-correlation")["result"], "pass")
        self.assertEqual(out["operation"], "bootstrap")

    def test_extreme_value_statistic_routes_to_the_parametric_bootstrap(self):
        f = self.sample(gauss(100, 2))
        code, out = self.run_cli(["bootstrap", "--input", f, "--statistic", "max", "--method", "percentile",
                                  "--seed", "1", "--resamples", "500", "--family", "gaussian"])
        self.assertEqual((code, out["operation"]), (0, "parametric-bootstrap"))
        self.assertEqual(self.item(out, "smooth-statistic")["method_switched_to"], "parametric-bootstrap")
        self.assertEqual(out["interval_method"], "basic")
        # without a family the route cannot run: rejected, never an i.i.d. bootstrap of the maximum
        code, out = self.run_cli(["bootstrap", "--input", f, "--statistic", "min", "--method", "percentile",
                                  "--seed", "1", "--resamples", "500"])
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("--family", out["error"])

    def test_small_sample_mean_routes_to_the_jackknife_student_t(self):
        x = gauss(7, 3)
        code, out = self.run_cli(["bootstrap", "--input", self.sample(x), "--statistic", "mean", "--method", "bca",
                                  "--seed", "1", "--cl", "0.9"])
        self.assertEqual((code, out["operation"]), (0, "jackknife"))
        it = self.item(out, "small-sample-mean")
        self.assertEqual(it["evidence"], {"value": 7, "threshold": 10, "op": ">="})
        se = math.sqrt(rs._var(x) / 7)
        self.assertAlmostEqual(out["interval"]["high"] - out["estimate"], rs.t_quantile(0.95, 6) * se, places=12)
        # another statistic at so few values warns instead
        code, out = self.run_cli(["bootstrap", "--input", self.sample(x), "--statistic", "median", "--method",
                                  "percentile", "--seed", "1"])
        self.assertEqual((code, out["operation"]), (0, "bootstrap"))
        self.assertEqual(self.item(out, "small-sample")["action"], "warned")

    def test_estimate_near_a_bound_warns_and_never_routes_to_m_out_of_n(self):
        # step-8 decision: the equal-tailed m-out-of-n interval undercovers near a bound, so the bootstrap no longer
        # routes there; it reports the clipped interval with a warning naming the Neyman / FC construction
        x = gauss(100, 5, mu=0.05)
        code, out = self.run_cli(["bootstrap", "--input", self.sample(x, parameter_bounds={"lower": 0.0}),
                                  "--statistic", "mean", "--method", "percentile", "--seed", "1"])
        self.assertEqual((code, out["status"], out["operation"]), (0, "ok", "bootstrap"))
        self.assertNotIn("method_switched_from", out)
        it = self.item(out, "interior-parameter")
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"))
        self.assertTrue(any("interior-parameter" in w and "Feldman-Cousins" in w for w in out["warnings"]))
        self.assertGreaterEqual(out["interval"]["low"], 0.0)
        # far from the bound: the item passes
        code, out = self.run_cli(["bootstrap", "--input", self.sample(gauss(100, 5, mu=3.0),
                                                                     parameter_bounds={"lower": 0.0}),
                                  "--statistic", "mean", "--method", "percentile", "--seed", "1"])
        self.assertEqual(out["operation"], "bootstrap")
        self.assertEqual(self.item(out, "interior-parameter")["result"], "pass")

    def test_explicit_m_out_of_n_near_a_bound_warns_with_the_measured_coverage(self):
        x = gauss(400, 6, mu=0.05)
        code, out = self.run_cli(["m-out-of-n", "--input", self.sample(x, parameter_bounds={"lower": 0.0}),
                                  "--statistic", "mean", "--seed", "1", "--resamples", "1000"])
        self.assertEqual((code, out["operation"]), (0, "m-out-of-n"))
        it = self.item(out, "boundary-coverage")
        self.assertEqual(it["action"], "warned")
        self.assertTrue(any("boundary-coverage" in w and "undercovers" in w for w in out["warnings"]))
        # without declared bounds the condition is not evaluated
        code, out = self.run_cli(["m-out-of-n", "--input", self.sample(x), "--statistic", "mean", "--seed", "1",
                                  "--resamples", "1000"])
        self.assertIsNone(self.item(out, "boundary-coverage"))

    def test_routes_that_ignore_declared_bounds_say_so(self):
        series = autoregressive_series(300, 0.6, 3)
        f = self.sample(series, order="sequential", parameter_bounds={"lower": -10.0})
        code, out = self.run_cli(["bootstrap", "--input", f, "--statistic", "mean", "--method", "percentile",
                                  "--seed", "1", "--resamples", "500"])
        self.assertEqual(out["operation"], "block-bootstrap")
        self.assertTrue(any(w.startswith("parameter_bounds: declared, but block-bootstrap") for w in out["warnings"]))


class Conditions(Base):
    def test_sample_varies_is_a_reject(self):
        for op, extra in (("bootstrap", ["--method", "bca", "--seed", "1"]), ("jackknife", []),
                          ("block-bootstrap", ["--scheme", "moving", "--seed", "1"]),
                          ("m-out-of-n", ["--seed", "1"]), ("parametric-bootstrap", ["--family", "gaussian",
                                                                                      "--seed", "1"])):
            with self.subTest(op):
                code, out = self.run_cli([op, "--input", self.sample([2.0] * 30), "--statistic", "mean", *extra])
                self.assertEqual((code, out["status"]), (2, "rejected"))
                self.assertIn("sample-varies", out["error"])
        code, out = self.run_cli(["permutation", "--input", self.file({"a": [1.0, 1.0], "b": [1.0, 1.0], "paired": False,
                                                                       "order": "exchangeable"}),
                                  "--statistic", "mean", "--seed", "1"])
        self.assertEqual(code, 2)

    def test_warnings_of_the_bootstrap(self):
        r = random.Random(6)
        skewed = [math.exp(2.0 * r.gauss(0, 1)) for _ in range(60)]
        code, out = self.run_cli(["bootstrap", "--input", self.sample(skewed), "--statistic", "mean", "--method",
                                  "bca", "--seed", "1", "--resamples", "200"])
        self.assertEqual((code, out["status"]), (0, "ok"))
        for name in ("enough-resamples", "validated-sample-size", "moderate-skewness", "independent-draws"):
            self.assertEqual(self.item(out, name)["action"], "warned", name)
            self.assertTrue(any(w.startswith(name + ":") for w in out["warnings"]), name)
        code, out = self.run_cli(["bootstrap", "--input", self.sample(gauss(150, 2)), "--statistic", "mean",
                                  "--method", "bca", "--seed", "1", "--resamples", "1000"])
        for name in ("enough-resamples", "validated-sample-size", "moderate-skewness", "bca-defined"):
            self.assertEqual(self.item(out, name)["result"], "pass", name)

    def test_degenerate_replicates_fail(self):
        x = [0.0] * 98 + [1.0, 2.0]  # the median of every resample is 0
        code, out = self.run_cli(["bootstrap", "--input", self.sample(x), "--statistic", "median", "--method",
                                  "percentile", "--seed", "1", "--resamples", "300"])
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(self.item(out, "nondegenerate-distribution")["result"], "fail")

    def test_undefined_bca_fails(self):
        nan = {"z0": math.inf, "acceleration": 0.0, "low": math.nan, "high": math.nan, "alpha_low": None,
               "alpha_high": None}
        with mock.patch.object(rs, "bca_interval", return_value=nan):
            code, out = self.run_cli(["bootstrap", "--input", self.sample(gauss(120, 1)), "--statistic", "mean",
                                      "--method", "bca", "--seed", "1", "--resamples", "300"])
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(self.item(out, "bca-defined")["result"], "fail")
        self.assertIsNone(out["interval"]["low"])

    def test_block_bootstrap_conditions(self):
        f = self.sample(autoregressive_series(400, 0.6, 3), order="sequential")
        code, out = self.run_cli(["block-bootstrap", "--input", f, "--statistic", "mean", "--scheme", "stationary",
                                  "--block-length", "100", "--seed", "1", "--resamples", "300"])
        self.assertEqual(code, 0)
        for name in ("blocks-per-sample", "stationary-series", "validated-dependence", "validated-sample-size",
                     "enough-resamples"):
            self.assertEqual(self.item(out, name)["action"], "warned", name)
        self.assertEqual(out["block"], {"scheme": "stationary", "length": 100, "rule": "declared by the user",
                                        "meaning": "mean of geometric block lengths"})
        code, out = self.run_cli(["block-bootstrap", "--input", self.sample(autoregressive_series(2500, 0.1, 3), order="sequential"),
                                  "--statistic", "mean", "--scheme", "moving", "--seed", "1", "--resamples", "1000"])
        for name in ("blocks-per-sample", "validated-dependence", "validated-sample-size", "enough-resamples"):
            self.assertEqual(self.item(out, name)["result"], "pass", name)
        code, out = self.run_cli(["block-bootstrap", "--input", f, "--statistic", "max", "--scheme", "moving",
                                  "--seed", "1"])
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertEqual(self.item(out, "smooth-statistic")["result"], "fail")

    def test_m_out_of_n_conditions(self):
        code, out = self.run_cli(["m-out-of-n", "--input", self.sample(gauss(40, 1)), "--statistic", "mean",
                                  "--m", "30", "--seed", "1", "--resamples", "300"])
        self.assertEqual(code, 0)
        for name in ("m-fraction", "root-n-rate", "independent-draws", "enough-resamples"):
            self.assertEqual(self.item(out, name)["action"], "warned", name)
        code, out = self.run_cli(["m-out-of-n", "--input", self.sample(gauss(400, 1)), "--statistic", "mean",
                                  "--seed", "1"])
        self.assertEqual(self.item(out, "m-fraction")["result"], "pass")
        self.assertEqual(self.item(out, "enough-resamples")["result"], "pass")

    def test_parametric_conditions(self):
        r = random.Random(2)
        code, out = self.run_cli(["parametric-bootstrap", "--input", self.sample([r.expovariate(1) for _ in range(50)]),
                                  "--statistic", "mean", "--family", "exponential", "--seed", "1",
                                  "--resamples", "300"])
        self.assertEqual(code, 0)
        self.assertEqual(self.item(out, "enough-resamples")["action"], "warned")
        self.assertEqual(self.item(out, "independent-draws")["action"], "warned")
        code, out = self.run_cli(["parametric-bootstrap", "--input", self.sample(gauss(30, 1)), "--statistic", "mean",
                                  "--family", "exponential", "--seed", "1"])
        self.assertEqual(code, 2)  # negative values for the exponential family

    def test_jackknife_conditions(self):
        for st in ("median", "quantile", "max", "min"):
            with self.subTest(st):
                argv = ["jackknife", "--input", self.sample(gauss(30, 1)), "--statistic", st]
                code, out = self.run_cli(argv + (["--quantile", "0.3"] if st == "quantile" else []))
                self.assertEqual((code, out["status"]), (1, "refused"))
        code, out = self.run_cli(["jackknife", "--input", self.sample(autoregressive_series(300, 0.7, 2), order="sequential"),
                                  "--statistic", "std"])
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertEqual(self.item(out, "serial-correlation")["action"], "warned")
        self.assertEqual(self.item(out, "smooth-statistic")["result"], "pass")

    def test_permutation_conditions(self):
        a, b = autoregressive_series(200, 0.7, 1), autoregressive_series(200, 0.7, 2)
        f = self.file({"a": a, "b": b, "paired": False, "order": "sequential"})
        code, out = self.run_cli(["permutation", "--input", f, "--statistic", "mean", "--seed", "1"])
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertIsNone(out["p_value"])
        # the outcome is overridable with a justification: the test then runs and the item stays result fail
        opts = self.file({"overrides": [{"condition": "serial-correlation", "holds": True,
                                         "justification": "blocks of independent runs, order within block irrelevant"}]},
                         "o.json")
        code, out = self.run_cli(["permutation", "--input", f, "--statistic", "mean", "--seed", "1",
                                  "--resamples", "500", "--applicability", opts])
        self.assertEqual(code, 0)
        it = self.item(out, "serial-correlation")
        self.assertEqual((it["result"], it["action"], it["override"]["kind"]), ("fail", "none", "assumption"))
        self.assertEqual(self.item(out, "enough-resamples")["action"], "warned")
        # exact enumeration: no enough-resamples item; the exchangeability declaration is recorded as declared
        decl = self.file({"declarations": [{"name": "exchangeable-under-null", "justification": "randomized"}]},
                         "d.json")
        f2 = self.file({"a": gauss(6, 1), "b": gauss(6, 2), "paired": True, "order": "exchangeable"}, "p.json")
        code, out = self.run_cli(["permutation", "--input", f2, "--statistic", "median", "--seed", "1",
                                  "--applicability", decl])
        self.assertEqual(out["method"], "exact")
        self.assertIsNone(self.item(out, "enough-resamples"))
        it = self.item(out, "exchangeable-under-null")
        self.assertEqual((it["result"], it["action"], it["justification"]), ("not-checked", "declared", "randomized"))

    def test_one_sided_permutation_records_flip_flopping(self):
        f = self.file({"a": gauss(6, 1), "b": gauss(6, 2), "paired": False, "order": "exchangeable"})
        code, out = self.run_cli(["permutation", "--input", f, "--statistic", "mean", "--seed", "1",
                                  "--alternative", "greater"])
        self.assertEqual(self.item(out, "flip-flopping")["result"], "not-checked")
        rec = self.file({"decision_records": [{"ref": "decisions/sided.json", "sha256": "a" * 64}]}, "r.json")
        code, out = self.run_cli(["permutation", "--input", f, "--statistic", "mean", "--seed", "1",
                                  "--alternative", "greater", "--applicability", rec])
        self.assertEqual(self.item(out, "flip-flopping")["result"], "pass")
        code, out = self.run_cli(["permutation", "--input", f, "--statistic", "mean", "--seed", "1"])
        self.assertIsNone(self.item(out, "flip-flopping"))


class OverridesAndExitCodes(Base):
    def test_threshold_override_is_recorded_and_unknown_overrides_are_rejected(self):
        x = gauss(8, 3)
        opts = self.file({"overrides": [{"condition": "small-sample-mean", "value": 5,
                                         "justification": "pilot study"}]}, "o.json")
        code, out = self.run_cli(["bootstrap", "--input", self.sample(x), "--statistic", "mean", "--method",
                                  "percentile", "--seed", "1", "--applicability", opts])
        self.assertEqual(out["operation"], "bootstrap")
        it = self.item(out, "small-sample-mean")
        self.assertEqual(it["override"], {"kind": "threshold", "default": 10, "value": 5,
                                          "justification": "pilot study"})
        bad = self.file({"overrides": [{"condition": "no-such-condition", "value": 1}]}, "b.json")
        code, out = self.run_cli(["bootstrap", "--input", self.sample(gauss(50, 1)), "--statistic", "mean",
                                  "--method", "percentile", "--seed", "1", "--applicability", bad])
        self.assertEqual((code, out["status"]), (2, "rejected"))
        # an override of a condition of the routed-to operation reaches that operation
        o2 = self.file({"overrides": [{"condition": "blocks-per-sample", "value": 2}]}, "o2.json")
        code, out = self.run_cli(["bootstrap", "--input", self.sample(autoregressive_series(500, 0.6, 1), order="sequential"),
                                  "--statistic", "mean", "--method", "percentile", "--seed", "1",
                                  "--applicability", o2])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.item(out, "blocks-per-sample")["override"]["value"], 2)

    def test_declaration_satisfies_the_independence_assumption(self):
        decl = self.file({"declarations": [{"name": "independent-draws", "justification": "separate runs"}]}, "d.json")
        code, out = self.run_cli(["bootstrap", "--input", self.sample(gauss(120, 1)), "--statistic", "mean",
                                  "--method", "percentile", "--seed", "1", "--applicability", decl])
        self.assertEqual(self.item(out, "independent-draws")["action"], "declared")
        self.assertNotIn("warnings", out)

    def test_missing_declaration_is_incomplete(self):
        with mock.patch.object(ap, "load", side_effect=ap.DeclarationMissing("no declaration")):
            code, out = self.run_cli(["jackknife", "--input", self.sample(gauss(20, 1)), "--statistic", "mean"])
        self.assertEqual((code, out["status"]), (3, "incomplete"))

    def test_caps(self):
        f = self.sample(gauss(1000, 1))
        code, out = self.run_cli(["bootstrap", "--input", f, "--statistic", "mean", "--method", "percentile",
                                  "--seed", "1", "--resamples", "100001", "--allow-outside-validated-range"])
        self.assertEqual(code, 2)
        self.assertIn("partition", out["error"])
        with mock.patch.object(rs, "MAX_DRAWS", 1000 * 150):
            code, out = self.run_cli(["bootstrap", "--input", f, "--statistic", "mean", "--method", "percentile",
                                      "--seed", "1", "--resamples", "200"])
            self.assertEqual(code, 2)
            code, out = self.run_cli(["bootstrap", "--input", f, "--statistic", "mean", "--method", "percentile",
                                      "--seed", "1", "--resamples", "200", "--allow-outside-validated-range"])
        self.assertEqual(code, 0)
        self.assertEqual(out["range_label"], "outside-validated-range")
        self.assertEqual(out["outside_validated_range"][0]["cap"], "bootstrap draws")

    def test_declared_caps_equal_the_code(self):
        table = ap.table()["entries"][rs.ENTRY]
        for op, decl in table.items():
            for cap in decl["validated_range"]:
                limit = rs.MAX_RESAMPLES if cap["cap"] == "resamples" else rs.MAX_DRAWS
                self.assertEqual(cap["limit"], limit, (op, cap))
                self.assertEqual(cap["overridable"], cap["cap"] != "resamples")

    def test_malformed_inputs_are_rejected(self):
        for doc in ([1, 2], {}, {"sample": [1, 2, 3]}, {"sample": [1, float("nan")], "order": "exchangeable"},
                    {"sample": [1.0], "order": "exchangeable"}, {"sample": [1, 2], "order": "sequential", "w": 1},
                    {"sample": [1, 2, 3], "order": "exchangeable", "parameter_bounds": {"lower": 2, "upper": 1}}):
            with self.subTest(doc=doc):
                code, out = self.run_cli(["jackknife", "--input", self.file(doc), "--statistic", "mean"])
                self.assertEqual((code, out["status"]), (2, "rejected"))


class ContractAndTable(Base):
    def test_every_operation_is_declared_and_routes_are_operations(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "resample.json").read_text())
        ops = {o["operation_id"]: o for o in contract["operations"]}
        self.assertEqual(set(ops), set(rs.OPERATIONS))
        table = ap.table()["entries"][rs.ENTRY]
        for name, o in ops.items():
            self.assertEqual(o["applicability"], table[name])
            for c in o["applicability"]["conditions"]:
                if c["on_fail"] == "route":
                    self.assertIn(c["route_to"], rs.RUNNERS)

    def test_the_contract_passes_with_the_help_check(self):
        from contracts.tool_contract import check
        doc = json.loads((ROOT / "contracts" / "tool_contracts" / "resample.json").read_text())
        res = check(doc)
        self.assertEqual(res["status"], "pass", res["findings"])


class LedgerPropagation(Base):
    def artifact(self, cli):
        spec = importlib.util.spec_from_file_location("ra_inf2", ROOT / "skills" / "hep-statistics" / "scripts" /
                                                      "result_artifact.py")
        ra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        a = SimpleNamespace(paradigm="likelihood-only", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["synthetic"], backend=None, poi=["estimate"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id="inf2-ledger",
                            objective="INF-2 ledger propagation", created="2026-12-07")
        return ra.build(cli, a, None)

    def test_a_routed_ledger_reaches_the_artifact_and_the_gate(self):
        code, cli = self.run_cli(["bootstrap", "--input", self.sample(autoregressive_series(600, 0.6, 1), order="sequential"),
                                  "--statistic", "mean", "--method", "percentile", "--seed", "1"])
        art = self.artifact(cli)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(cli["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        names = [i["name"] for i in publication_gate(art)["ledger_summary"]]
        self.assertIn("serial-correlation", names)
        self.assertIn("stationary-series", names)
        self.assertEqual(hashlib.sha256(json.dumps(cli["assumption_ledger"]).encode()).hexdigest(),
                         hashlib.sha256(json.dumps(art["extension"]["assumption_ledger"]).encode()).hexdigest())


if __name__ == "__main__":
    unittest.main()

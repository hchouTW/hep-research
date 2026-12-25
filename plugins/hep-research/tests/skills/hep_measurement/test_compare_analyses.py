"""compare_analyses.py (hep-measurement strengthening, WP-A). bounds: Barlow's bounds on the error of the difference of
two methods on the same data (hep-ex/0207026, Sec. 4.1) against a closed-form case, the efficient limit, and pairs of
linear estimators whose true error is known. convert: real outputs of cutflow_stats.py variation and
poisson_bootstrap.py covariance become input that split_consistency.py accepts, with the source's own covariance; an
output with a failed precondition is refused. All numbers are SYNTHETIC."""
import copy
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "hep-measurement" / "scripts" / "compare_analyses.py"
VARIATION = ROOT / "skills" / "hep-statistics" / "scripts" / "cutflow_stats.py"
BOOTSTRAP = ROOT / "core" / "stats" / "poisson_bootstrap.py"
SPLIT = ROOT / "skills" / "hep-statistics" / "scripts" / "split_consistency.py"
sys.path.insert(0, str(SCRIPT.parent))
import compare_analyses as ca  # noqa: E402

SUBSET = {"quantity": "cross section", "estimator": {"kind": "maximum-likelihood", "efficient": True},
          "mc_correction": "changes-with-cut", "complement_independent": True, "nested": True, "tighter": "higher",
          "nominal": {"name": "nominal", "cut": 0.5, "value": 10.2, "sigma": 0.31, "mc_sigma": 0.12, "events": 1040},
          "variations": [{"name": "tight", "cut": 0.6, "value": 10.6, "sigma": 0.36, "mc_sigma": 0.14, "events": 770}]}
SCHEME = {"scope": "cross-analysis", "kind": "data", "fields": {"run": "run", "event": "event"},
          "stream_policy": "physical-event"}


def run(script, *args):
    return subprocess.run([sys.executable, "-I", "-B", str(script), *map(str, args)], capture_output=True, text=True,
                          timeout=300)


def methods(**changes):
    doc = {"analyses": [{"id": "fit", "values": [100.0], "sigmas": [5.0]},
                        {"id": "count", "values": [110.0], "sigmas": [13.0]}],
           "sigma_0": [3.0], "sigma_0_source": "SYNTHETIC"}
    doc.update(changes)
    return doc


class Bounds(unittest.TestCase):
    def test_known_case(self):
        row = ca.run_bounds(methods())["bins"][0]
        self.assertTrue(math.isclose(row["sigma_delta_lower"], math.sqrt(160) - 4, rel_tol=1e-12))
        self.assertTrue(math.isclose(row["sigma_delta_upper"], math.sqrt(160) + 4, rel_tol=1e-12))
        self.assertEqual(row["difference"], -10.0)
        self.assertTrue(math.isclose(row["z_min"], 10 / (math.sqrt(160) + 4), rel_tol=1e-12))
        self.assertTrue(math.isclose(row["z_max"], 10 / (math.sqrt(160) - 4), rel_tol=1e-12))

    def test_bounds_coincide_for_an_efficient_method(self):
        for s0, s2 in ((3.0, 5.0), (0.1, 0.1000001), (7.3, 91.0)):
            for pair in ((s0, s2), (s2, s0)):
                with self.subTest(sigmas=pair):
                    lower, upper = ca.barlow_bounds(*pair, s0)
                    self.assertEqual(lower, upper)
                    self.assertTrue(math.isclose(lower, math.sqrt((s2 - s0) * (s2 + s0)), rel_tol=1e-12))

    def test_true_error_of_linear_estimators_lies_within(self):
        """Weighted means of the same six Gaussian observations: sigma_0 is the error of the inverse-variance mean and
        sigma_Delta^2 = sum (w1 - w2)^2 s^2."""
        rng = random.Random(20261224)
        for k in range(200):
            s = [rng.uniform(0.5, 3.0) for _ in range(6)]
            w1, w2 = ([x / sum(raw) for x in raw] for raw in ([rng.random() for _ in s], [rng.random() for _ in s]))
            s0 = 1.0 / math.sqrt(sum(1.0 / x ** 2 for x in s))
            s1, s2 = (math.sqrt(sum((w * x) ** 2 for w, x in zip(ws, s))) for ws in (w1, w2))
            true = math.sqrt(sum(((a - b) * x) ** 2 for a, b, x in zip(w1, w2, s)))
            lower, upper = ca.barlow_bounds(s1, s2, s0)
            with self.subTest(pair=k):
                self.assertLessEqual(lower, true * (1 + 1e-9))
                self.assertGreaterEqual(upper, true * (1 - 1e-9))

    def test_every_bin_uses_its_own_numbers(self):
        doc = {"analyses": [{"id": "fit", "values": [1.0, 100.0], "sigmas": [2.0, 5.0]},
                            {"id": "count", "values": [4.0, 110.0], "sigmas": [2.5, 13.0]}], "sigma_0": [1.5, 3.0]}
        out = ca.run_bounds(doc)
        self.assertEqual([b["difference"] for b in out["bins"]], [-3.0, -10.0])
        for row, expected in zip(out["bins"], (2.0 - math.sqrt(1.75), math.sqrt(160) - 4)):
            self.assertTrue(math.isclose(row["sigma_delta_lower"], expected, rel_tol=1e-12))
        self.assertIn("sigma_0_source", out["warnings"][0])
        self.assertEqual(ca.run_bounds(methods())["warnings"], [])

    def test_overflow_is_rejected(self):
        far, steep = methods(), methods(sigma_0=[1e-10])
        far["analyses"][0]["values"], far["analyses"][1]["values"] = [1.7e308], [-1.7e308]
        steep["analyses"][0].update(values=[1e300], sigmas=[1e-10])
        steep["analyses"][1]["sigmas"] = [2e-10]
        wide = methods()  # equal values, but the upper bound is infinite
        for one in wide["analyses"]:
            one.update(values=[1.0], sigmas=[1.7e308])
        for doc in (far, steep, wide):
            with self.assertRaises(ca.InputError):
                ca.run_bounds(doc)

    def test_bounds_are_reached(self):
        """Estimators displaced from the efficient one along one direction, to the same or to opposite sides."""
        s0, d = 1.0, 0.75
        same = ca.barlow_bounds(math.hypot(s0, d), math.hypot(s0, 2 * d), s0)[0]
        opposite = ca.barlow_bounds(math.hypot(s0, d), math.hypot(s0, 2 * d), s0)[1]
        self.assertTrue(math.isclose(same, d, rel_tol=1e-12))
        self.assertTrue(math.isclose(opposite, 3 * d, rel_tol=1e-12))

    def test_equal_errors_leave_no_upper_limit(self):
        doc = methods()
        doc["analyses"][1]["sigmas"] = [5.0]
        row = ca.run_bounds(doc)["bins"][0]
        self.assertEqual(row["sigma_delta_lower"], 0.0)
        self.assertIsNone(row["z_max"])
        doc["analyses"][1]["values"] = [100.0]
        row = ca.run_bounds(doc)["bins"][0]
        self.assertEqual((row["z_min"], row["z_max"]), (0.0, 0.0))

    def test_two_efficient_methods_that_differ_are_pointed_out(self):
        doc = methods(sigma_0=[5.0])
        doc["analyses"][1]["sigmas"] = [5.0]
        out = ca.run_bounds(doc)
        self.assertIsNone(out["bins"][0]["z_min"])
        self.assertIn("must be equal", out["warnings"][0])

    def test_sigma_0_missing_or_impossible(self):
        with self.assertRaises(ca.Incomplete):
            ca.run_bounds(methods(sigma_0=None))
        with self.assertRaises(ca.Refused):
            ca.run_bounds(methods(sigma_0=[5.1]))
        ca.run_bounds(methods(sigma_0=[5.0 * (1 + 1e-12)]))  # rounding is not a violation

    def test_invalid_input(self):
        one, three = methods(), methods()
        one["analyses"] = one["analyses"][:1]
        three["analyses"].append(dict(three["analyses"][0], id="third"))
        bad = [one, three, methods(sigma_0=[3.0, 3.0]), methods(sigma_0=[0.0]), methods(sigma_0=["3"]),
               methods(sigma_0=[True]), methods(sigma0=[3.0])]
        for key, value in (("sigmas", [0.0]), ("sigmas", [-1.0]), ("values", []), ("values", [1.0, 2.0]), ("id", "count"),
                           ("id", " "), ("values", [10 ** 400])):
            doc = methods()
            doc["analyses"][0][key] = value
            bad.append(doc)
        for key in ("values", "sigmas"):  # a bin more in the second analysis only
            doc = methods()
            doc["analyses"][1][key] *= 2
            bad.append(doc)
        for doc in bad:
            with self.subTest(doc=str(doc)[:200]), self.assertRaises(ca.InputError):
                ca.run_bounds(doc)


class Convert(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.dir = Path(cls.tmp.name)
        cls.subset = cls.variation(SUBSET)
        rng = random.Random(7)
        shared = [[rng.gauss(0, 1) for _ in range(1200)] for _ in range(2)]
        names = ("main_1", "main_2", "check_1", "check_2")
        cls.replicas = {"chain": "fits rerun per replica", "measurements": [
            {"name": n, "analysis": n[:-2], "scheme": SCHEME, "first_replica": 0, "nominal": 50.0 + 3 * i,
             "effective_events": 400, "replicas": [50.0 + 3 * i + 2 * shared[i % 2][r] + rng.gauss(0, 1)
                                                   for r in range(1200)]} for i, n in enumerate(names)]}
        cls.bootstrap = cls.covariance(cls.replicas)

    @classmethod
    def _tool(cls, script, *args):
        p = run(script, *args)
        return json.loads(p.stdout)

    @classmethod
    def _file(cls, name, doc):
        path = cls.dir / name
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path

    @classmethod
    def variation(cls, doc, **options):
        args = ["--applicability", cls._file("options.json", options)] if options else []
        return cls._tool(VARIATION, "variation", "--variations", cls._file("variation.json", doc), *args)

    @classmethod
    def covariance(cls, doc, declared=True, **options):
        args = ["--applicability", cls._file("declared.json", {"declarations": [
            {"name": "weights-through-chain", "justification": "SYNTHETIC: every step rerun per replica"}], **options})]
        return cls._tool(BOOTSTRAP, "covariance", "--input", cls._file("replicas.json", doc), *(args if declared else []))

    def consistency(self, converted):
        p = run(SPLIT, "--input", self._file("splits.json", converted))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return json.loads(p.stdout)

    def test_bootstrap_covariance_is_copied(self):
        self.assertEqual(self.bootstrap["status"], "ok", self.bootstrap)
        # an order other than the source's, so that a block taken by position instead of by name is seen
        out = ca.run_convert(self.bootstrap, [["check", "check_2", "check_1"], ["main", "main_2", "main_1"]])
        conv, cov, names = out["split_consistency_input"], self.bootstrap["covariance"], self.bootstrap["measurements"]
        at = {n: i for i, n in enumerate(names)}
        a, b = ["check_2", "check_1"], ["main_2", "main_1"]
        self.assertEqual(conv["splits"][0]["covariance"], [[cov[at[r]][at[c]] for c in a] for r in a])
        self.assertEqual(conv["splits"][1]["covariance"], [[cov[at[r]][at[c]] for c in b] for r in b])
        self.assertEqual(conv["cross_covariance"], [{"a": "check", "b": "main",
                                                     "block": [[cov[at[r]][at[c]] for c in b] for r in a]}])
        self.assertEqual(conv["splits"][0]["values"], [59.0, 56.0])
        self.assertEqual(out["source"]["scheme_digest"], self.bootstrap["scheme_digest"])
        self.consistency(conv)

    def test_bootstrap_pair_chi2(self):
        doc = dict(self.replicas, measurements=[self.replicas["measurements"][i] for i in (0, 2)])
        src = self.covariance(doc)
        got = self.consistency(ca.run_convert(src, None)["split_consistency_input"])["pairs"][0]["chi2"]
        c = src["covariance"]
        self.assertTrue(math.isclose(got, 6.0 ** 2 / (c[0][0] + c[1][1] - 2 * c[0][1]), rel_tol=1e-9))

    def test_variation_gives_the_stated_error(self):
        conv = ca.run_convert(self.subset, None)["split_consistency_input"]
        (va,), (vb,) = (s["covariance"][0] for s in conv["splits"])
        cross = conv["cross_covariance"][0]["block"][0][0]
        stated = self.subset["tests"][0]
        self.assertTrue(math.isclose(va, 0.31 ** 2 + 0.12 ** 2, rel_tol=1e-12))
        self.assertTrue(math.isclose(cross, va, rel_tol=1e-12))  # subset: Cov = variance of the full sample
        self.assertTrue(math.isclose(va + vb - 2 * cross, stated["sigma_diff"] ** 2, rel_tol=1e-12))
        chi2 = self.consistency(conv)["pairs"][0]["chi2"]
        self.assertTrue(math.isclose(chi2, stated["z"] ** 2, rel_tol=1e-9))

    def related(self, relation, value=10.6, sigma=0.36, mc="changes-with-cut", **fields):
        """A nominal result and one varied result with a declared relation instead of a nested scan."""
        doc = {k: copy.deepcopy(SUBSET[k]) for k in ("quantity", "estimator", "complement_independent", "nominal")}
        doc["mc_correction"] = mc
        doc["variations"] = [{"name": "varied", "value": value, "sigma": sigma, "mc_sigma": 0.14, "events": 770,
                              "relation": relation, **fields}]
        if mc != "changes-with-cut":
            for point in (doc["nominal"], doc["variations"][0]):
                del point["mc_sigma"]
        return doc

    def test_every_relation_returns_the_source_z(self):
        cases = {"subset": self.related("subset"),
                 "superset": self.related("superset", sigma=0.27, events=1400),
                 "disjoint": self.related("disjoint"),
                 "overlap": self.related("overlap", correlation=0.6, mc_correlation=0.5),
                 "no simulation part": self.related("subset", mc="none")}
        cases["superset"]["variations"][0]["mc_sigma"] = 0.10
        full, own = 0.31 ** 2 + 0.12 ** 2, 0.36 ** 2 + 0.14 ** 2
        expected = {"subset": full, "superset": 0.27 ** 2 + 0.10 ** 2, "disjoint": 0.0,
                    "overlap": 0.6 * 0.31 * 0.36 + 0.5 * 0.12 * 0.14, "no simulation part": 0.31 ** 2}
        for name, doc in cases.items():
            with self.subTest(relation=name):
                source = self.variation(doc)
                out = ca.run_convert(source, None)
                self.assertEqual(out["warnings"], [])
                conv = out["split_consistency_input"]
                cross = conv["cross_covariance"][0]["block"][0][0]
                self.assertTrue(math.isclose(cross, expected[name], rel_tol=1e-12, abs_tol=1e-15 * own))
                chi2 = self.consistency(conv)["pairs"][0]["chi2"]
                self.assertTrue(math.isclose(chi2, source["tests"][0]["z"] ** 2, rel_tol=1e-9))

    def test_two_variations_without_a_scan(self):
        """No trend test is possible there; the covariance of each pair with the nominal result still holds."""
        doc = self.related("subset")
        doc["variations"].append({"name": "looser", "value": 10.1, "sigma": 0.27, "mc_sigma": 0.10, "events": 1400,
                                  "relation": "superset"})
        source = self.variation(doc)
        self.assertIn(("trend-available", "fail"), {(e["name"], e["result"]) for e in source["assumption_ledger"]})
        for name in ("varied", "looser"):
            ca.run_convert(source, [["a", "nominal"], ["b", name]])

    def test_loosened_threshold_is_refused(self):
        few = dict(self.replicas, measurements=[dict(m, effective_events=3) for m in self.replicas["measurements"]])
        split = [["a", "main_1"], ["b", "check_1"]]
        for value, justified in ((1, few), (5, self.replicas)):
            source = self.covariance(justified, overrides=[{"condition": "bootstrap-counts-sufficient", "value": value,
                                                            "justification": "SYNTHETIC"}])
            with self.subTest(value=value):
                self.assertEqual(source["status"], "ok", source)
                with self.assertRaisesRegex(ca.Refused, "bootstrap-counts-sufficient"):
                    ca.run_convert(source, split)
        few = dict(self.replicas, measurements=[dict(m, replicas=m["replicas"][:200]) for m in self.replicas["measurements"]])
        source = self.covariance(few, overrides=[{"condition": "replicas-converged", "value": 0.2, "justification": "SYNTHETIC"}])
        self.assertEqual(source["status"], "ok", str(source)[:500])
        with self.assertRaisesRegex(ca.Refused, "replicas-converged"):  # here a larger threshold is the looser one
            ca.run_convert(source, split)
        strict = self.covariance(self.replicas, overrides=[{"condition": "bootstrap-counts-sufficient", "value": 50,
                                                            "justification": "SYNTHETIC"}])
        ca.run_convert(strict, split)
        tight = copy.deepcopy(SUBSET)
        tight["variations"][0]["events"] = 1035  # five events in the complement
        with self.assertRaisesRegex(ca.Refused, "large-sample"):
            ca.run_convert(self.variation(tight, overrides=[{"condition": "large-sample", "value": 1,
                                                             "justification": "SYNTHETIC"}]), None)

    def test_positive_definite(self):
        self.assertTrue(ca._positive_definite([[4.0, 1.0, 1.0], [1.0, 1.0, 0.2], [1.0, 0.2, 1.0]]))
        for off, expected in ((0.49, True), (0.51, False)):  # every pair alone is fine; the limit for three is 1/2
            matrix = [[1.0, -off, -off], [-off, 1.0, -off], [-off, -off, 1.0]]
            self.assertIs(ca._positive_definite(matrix), expected)
        self.assertTrue(ca._positive_definite([[1.0, 0.9, 0.9], [0.9, 1.0, 0.7], [0.9, 0.7, 1.0]]))
        self.assertFalse(ca._positive_definite([[1.0, 0.9, 0.9], [0.9, 1.0, 0.6], [0.9, 0.6, 1.0]]))
        self.assertFalse(ca._positive_definite([[float("inf"), 0.0], [0.0, 1.0]]))

    def test_singular_covariance_is_refused(self):
        source = self.variation(self.related("overlap", correlation=1.0, mc_correlation=1.0, value=10.9, sigma=0.62))
        doc = dict(source, tests=[dict(source["tests"][0], sigma_diff=math.hypot(0.62, 0.14) - math.hypot(0.31, 0.12))])
        with self.assertRaisesRegex(ca.Refused, "positive definite"):
            ca.run_convert(doc, None)

    def test_correlate_output(self):
        events = [{"key": {"run": 1, "event": i}, "channels": {"main": float(i % 4 != 0), "check": float(i % 3 != 0)}}
                  for i in range(400)]
        doc = {"scheme": SCHEME, "events": events, "measurements": [
            {"name": n, "statistic": "sum", "channel": n} for n in ("main", "check")]}
        source = self._tool(BOOTSTRAP, "correlate", "--input", self._file("events.json", doc), "--replicas", "1200")
        self.assertEqual(source["status"], "ok", str(source)[:500])
        conv = ca.run_convert(source, None)["split_consistency_input"]
        self.assertEqual(conv["cross_covariance"][0]["block"], [[source["covariance"][0][1]]])
        self.consistency(conv)

    def test_significant_shift_is_not_a_failed_precondition(self):
        entry = [e for e in self.subset["assumption_ledger"] if e["name"] == "shift-consistent-with-statistics"]
        self.assertEqual([e["result"] for e in entry], ["fail"])  # the case above converts although this entry failed

    def test_failed_precondition_is_refused(self):
        doc = copy.deepcopy(SUBSET)
        doc["variations"][0]["sigma"] = 0.30  # sigma_sub below sigma_full
        with self.assertRaisesRegex(ca.Refused, "subset-error-larger"):
            ca.run_convert(self.variation(doc), None)

    def test_undeclared_chain_is_refused(self):
        """poisson_bootstrap.py completes without the declaration that the replicas reran the whole chain, but reports it
        as a failed condition: the correlation of corrected estimates is then not established."""
        source = self.covariance(self.replicas, declared=False)
        self.assertEqual(source["status"], "ok")
        with self.assertRaisesRegex(ca.Refused, "weights-through-chain"):
            ca.run_convert(source, [["a", "main_1"], ["b", "check_1"]])

    def test_every_precondition_is_read(self):
        for source in (self.subset, self.bootstrap):
            split = None if source is self.subset else [["a", "main_1"], ["b", "check_1"]]
            for i, entry in enumerate(source["assumption_ledger"]):
                if entry["name"] in ("shift-consistent-with-statistics", "systematic-listing"):  # about the outcome
                    continue
                doc = copy.deepcopy(source)
                doc["assumption_ledger"][i].update(result="fail", action="none")  # as an override records it
                with self.subTest(condition=entry["name"]), self.assertRaisesRegex(ca.Refused, entry["name"]):
                    ca.run_convert(doc, split)

    def test_unfinished_source_is_refused(self):
        for status in ("incomplete", "rejected", None):
            with self.subTest(status=status), self.assertRaises(ca.Refused):
                ca.run_convert(dict(self.subset, status=status), None)
        with self.assertRaisesRegex(ca.Refused, "poisson_bootstrap.py covariance"):
            ca.run_convert(dict(self.subset, operation="variation-bootstrap"), None)

    def test_unchecked_precondition_is_passed_on(self):
        declared = ca.run_convert(self.bootstrap, [["a", "main_1"], ["b", "check_1"]])
        self.assertIn("weights-through-chain", declared["warnings"][0])
        doc = copy.deepcopy(self.subset)
        doc["assumption_ledger"][0]["result"] = "not-checked"
        self.assertIn(doc["assumption_ledger"][0]["name"], ca.run_convert(doc, None)["warnings"][0])
        self.assertEqual(ca.run_convert(self.subset, None)["warnings"], [])

    def test_variations_not_compared_with_each_other(self):
        doc = copy.deepcopy(SUBSET)
        doc["variations"].append({"name": "tighter", "cut": 0.7, "value": 10.5, "sigma": 0.42, "mc_sigma": 0.17,
                                  "events": 560})
        src = self.variation(doc)
        ca.run_convert(src, [["a", "nominal"], ["b", "tighter"]])
        with self.assertRaises(ca.Refused):
            ca.run_convert(src, [["a", "tight"], ["b", "tighter"]])

    def test_missing_nominal_value(self):
        doc = dict(self.bootstrap, nominal=[None, 53.0, 56.0, 59.0])
        with self.assertRaises(ca.Incomplete):
            ca.run_convert(doc, [["a", "main_1"], ["b", "check_1"]])
        ca.run_convert(doc, [["a", "main_2"], ["b", "check_2"]])

    def test_invalid_splits(self):
        for given in (None, [["a", "main_1"]], [["a", "main_1"], ["a", "check_1"]], [["a", "main_1"], ["b", "nowhere"]],
                      [["a", "main_1"], ["b", "main_1"]], [["a", "main_1", "main_2"], ["b", "check_1"]],
                      [["a"], ["b", "check_1"]]):
            with self.subTest(given=given), self.assertRaises(ca.InputError):
                ca.run_convert(self.bootstrap, given)

    def test_other_documents_are_rejected(self):
        for doc in ({}, {"operation": "weights", "status": "ok"}, {k: v for k, v in self.subset.items()
                                                                   if k != "assumption_ledger"}):
            with self.subTest(doc=str(doc)[:60]), self.assertRaises(ca.InputError):
                ca.run_convert(doc, None)
        for part, field in (("assumption_ledger", "name"), ("tests", "variation"), ("points", "name")):
            doc = copy.deepcopy(self.subset)
            doc[part][0][field] = ["a list"]
            with self.subTest(part=part), self.assertRaises(ca.InputError):
                ca.run_convert(doc, None)
        doc = copy.deepcopy(self.subset)
        doc["points"][0]["sigma"] = 1e200
        p = run(SCRIPT, "convert", "--input", self._file("huge.json", doc))
        self.assertEqual((p.returncode, json.loads(p.stdout)["status"]), (2, "rejected"))
        self.assertNotIn("Traceback", p.stderr)

    def test_command_line(self):
        out = self.dir / "converted.json"
        p = run(SCRIPT, "convert", "--input", self._file("source.json", self.subset), "--out", out, "--status",
                "synthetic")
        self.assertEqual(p.returncode, 0, p.stderr)
        doc = json.loads(p.stdout)
        self.assertEqual((doc["status"], doc["status_label"]), ("ok", "synthetic"))
        self.assertEqual(json.loads(out.read_text(encoding="utf-8")), doc["split_consistency_input"])
        for changes, code, status in (({"sigma_0": [5.1]}, 1, "refused"), ({"sigma_0": [0.0]}, 2, "rejected"),
                                      ({"sigma_0": None}, 3, "incomplete")):
            with self.subTest(status=status):
                p = run(SCRIPT, "bounds", "--input", self._file("methods.json", methods(**changes)))
                self.assertEqual((p.returncode, json.loads(p.stdout)["status"]), (code, status))


if __name__ == "__main__":
    unittest.main()

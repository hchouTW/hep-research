"""cutflow_stats.py efficiency (hep-statistics SEL-2): oracles, exact single-step coverage, negative benchmarks, ledger
propagation and metamorphic relations (spec Part B section 6.6 SEL-2, section 7.1). All inputs SYNTHETIC.

The exact-coverage acceptance follows docs/dev/hep-statistics-plan/studies/SEL-2/exact_coverage.prereg.json
(development record; source repository only): its n set, chain set, CL set and delta are read from that file, the grid
is SEL-1's pre-registered grid. The toy parts of the acceptance (cumulative covariance, weighted delta method) are the
preregistered study covariance_toys in the same folder (evidence, not a committed test)."""
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "cutflow_stats.py"
EFF = PLUGIN / "skills" / "hep-statistics" / "scripts" / "efficiency.py"
EXAMPLE = PLUGIN / "skills" / "hep-measurement" / "assets" / "cutflow.synthetic.json"
PREREG = PLUGIN / "docs" / "dev" / "hep-statistics-plan" / "studies" / "SEL-2" / "exact_coverage.prereg.json"

try:
    import numpy as np
    from scipy import stats
except ImportError:  # pragma: no cover
    np = stats = None


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(*args):
    """The tool's main() in this process (stdout captured); exit code and parsed JSON."""
    mod = sys.modules.get("cutflow_stats_under_test") or load(SCRIPT, "cutflow_stats_under_test")
    sys.modules["cutflow_stats_under_test"] = mod
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            code = mod.main([str(a) for a in args])
        except SystemExit as exc:  # argparse errors print JSON and exit 2
            code = exc.code
    try:
        out = json.loads(buf.getvalue())
    except ValueError:
        out = None
    return code, out, ""


def subprocess_cli(*args):
    cp = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, cwd=str(PLUGIN),
                        timeout=300)
    try:
        out = json.loads(cp.stdout)
    except ValueError:
        out = None
    return cp.returncode, out, cp.stderr


def ledger(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


def chain(names, counts, weights="unit", sample_kind="data", **extra):
    """A linear unit-weight (or other) cutflow/1 document with one sample."""
    steps = [{"name": names[0], "kind": "initial", "parent": None, "definition": "all"}]
    steps += [{"name": b, "kind": "selection", "parent": a, "definition": f"cut {b}"} for a, b in zip(names, names[1:])]
    sample = {"name": "s", "kind": sample_kind, "status_label": "synthetic", "weights": weights,
              "yields": {n: ({"n": c} if isinstance(c, int) else c) for n, c in zip(names, counts)}}
    if sample_kind == "mc":
        sample.update(generator="synthetic", normalization={"applied": False})
    sample.update(extra)
    return {"schema": "cutflow/1", "cutflow_id": "test_cutflow", "required_extensions": [], "steps": steps,
            "samples": [sample]}


def tree(children_decl, counts):
    """root -> sel -> {a, b} with the children of sel declared children_decl."""
    doc = chain(["root", "sel"], counts[:2])
    doc["steps"][1]["children"] = children_decl
    doc["steps"] += [{"name": "a", "kind": "region", "parent": "sel", "definition": "region a"},
                     {"name": "b", "kind": "region", "parent": "sel", "definition": "region b"}]
    doc["samples"][0]["yields"].update(a={"n": counts[2]}, b={"n": counts[3]})
    return doc


@unittest.skipIf(np is None, "NumPy and SciPy needed")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if str(PLUGIN) not in sys.path:
            sys.path.insert(0, str(PLUGIN))
        cls.cs = sys.modules.get("cutflow_stats_under_test") or load(SCRIPT, "cutflow_stats_under_test")
        sys.modules["cutflow_stats_under_test"] = cls.cs
        cls.e = load(EFF, "efficiency_for_cutflow_test")
        from contracts import cutflow
        cls.cf = cutflow
        cls.tmp = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def write(self, name, doc):
        p = Path(self.tmp.name) / name
        p.write_text(json.dumps(doc))
        return p

    def table(self, doc, base=None, **kw):
        report, view = self.cf.read_cutflow(doc, base)
        self.assertNotEqual(report["status"], "rejected", report["findings"])
        m = self.cs.SampleModel(view, view.samples[0], base)
        return self.cs.efficiency_table(m, **kw)

    @staticmethod
    def rows(t, kind):
        return {r["step"]: r for r in t[kind]}

    @staticmethod
    def cov(t, kind):
        c = t[kind]
        return {(a, b): c["matrix"][i][j] for i, a in enumerate(c["steps"]) for j, b in enumerate(c["steps"])}


class Oracles(Base):
    def test_unit_chain_multinomial_covariance(self):
        n0, ns = 200, [160, 96, 48]
        t = self.table(chain(["all", "c1", "c2", "c3"], [n0] + ns))
        cov = self.cov(t, "cumulative_covariance")
        e = dict(zip(["c1", "c2", "c3"], [n / n0 for n in ns]))
        for j in e:
            for k in e:
                lo, hi = (j, k) if e[j] >= e[k] else (k, j)   # lo is the looser (earlier) step
                self.assertAlmostEqual(cov[(j, k)], e[hi] * (1 - e[lo]) / n0, places=15)
        cond = self.rows(t, "conditional")
        for st, par in (("c1", "all"), ("c2", "c1"), ("c3", "c2")):
            n, d = cond[st]["n"], cond[st]["n_parent"]
            self.assertAlmostEqual(cond[st]["sigma"] ** 2, (n / d) * (1 - n / d) / d, places=15)
        ccov = self.cov(t, "conditional_covariance")
        for a in ("c1", "c2", "c3"):
            for b in ("c1", "c2", "c3"):
                if a != b:
                    self.assertAlmostEqual(ccov[(a, b)], 0.0, places=15)   # martingale differences

    def test_disjoint_siblings_and_may_overlap(self):
        t = self.table(tree("partition", [100, 60, 36, 24]))
        cov = self.cov(t, "cumulative_covariance")
        self.assertAlmostEqual(cov[("a", "b")], -0.36 * 0.24 / 100, places=15)
        ccov = self.cov(t, "conditional_covariance")
        self.assertAlmostEqual(ccov[("a", "b")], -0.6 * 0.4 / 60, places=15)   # eps_b = 1 - eps_a: correlation -1
        t = self.table(tree("may-overlap", [100, 60, 36, 30]))
        cov = self.cov(t, "cumulative_covariance")
        self.assertIsNone(cov[("a", "b")])
        self.assertIn("may overlap", t["cumulative_covariance"]["null_reasons"]["a|b"])
        self.assertFalse(t["covariance_complete"])

    def test_weighted_delta_method_matches_spec_formula(self):
        doc = json.loads(EXAMPLE.read_text())
        t = self.table(doc, EXAMPLE.parent)     # event table
        s = doc["samples"][0]
        y = s["yields"]
        prods = {(p["ancestor"], p["descendant"]): p["value"] for p in s["weight_products"]}
        top = "all_generated"

        def c(a, b):
            if a == b:
                return y[a]["sumw2"]
            order = [st["name"] for st in doc["steps"]]
            a, b = sorted((a, b), key=order.index)
            if (a, b) in prods:
                return prods[(a, b)]
            if {a, b} == {"cr_ttbar_njet_eq3", "sr_njet_ge4"}:
                return 0.0
            return y[b]["sumw2"]
        w0 = y[top]["sumw"]
        cov = self.cov(t, "cumulative_covariance")
        steps = ["mass_window_100_300", "njet_ge3", "cr_ttbar_njet_eq3", "sr_njet_ge4"]
        for j in steps:
            for k in steps:
                ej, ek = y[j]["sumw"] / w0, y[k]["sumw"] / w0
                want = (c(j, k) - ek * c(top, j) - ej * c(top, k) + ej * ek * c(top, top)) / w0 ** 2
                self.assertAlmostEqual(cov[(j, k)] / want, 1.0, places=9, msg=(j, k))
        # aggregates with weight_products give the same covariance as the event table
        noev = copy.deepcopy(doc)
        del noev["samples"][0]["events"]
        t2 = self.table(noev)
        self.assertEqual(t2["covariance_inputs"], "aggregates")
        cov2 = self.cov(t2, "cumulative_covariance")
        for key, v in cov.items():
            self.assertAlmostEqual(cov2[key] / v, 1.0, places=9)

    def test_weight_change_without_products_is_incomplete(self):
        doc = json.loads(EXAMPLE.read_text())
        s = doc["samples"][0]
        del s["events"], s["weight_products"]
        doc["samples"] = [s]
        p = self.write("nochange.json", doc)
        code, out, _ = cli("efficiency", "--cutflow", p)
        self.assertEqual(code, 3, out)
        self.assertEqual(out["status"], "incomplete")
        self.assertIn("covariance-inputs-insufficient", out["incomplete_reasons"])
        reasons = out["cumulative_covariance"]["null_reasons"]
        self.assertTrue(any("weight change" in r for r in reasons.values()))

    def test_unit_intervals_are_the_sel1_intervals(self):
        for n, k in ((10, 0), (10, 3), (10, 10), (57, 2), (57, 56)):
            for method in ("wilson", "jeffreys", "clopper-pearson"):
                t = self.table(chain(["all", "c1"], [n, k]), cl=0.95, method=method)
                r = self.rows(t, "conditional")["c1"]
                want = self.e.interval_of(method, k, n, 0.95, True)
                self.assertAlmostEqual(r["interval"][0], want[0], places=14)
                self.assertAlmostEqual(r["interval"][1], want[1], places=14)
                if k in (0, n):
                    self.assertEqual(r["one_sided"]["statement"], "one-sided")
                    self.assertEqual(r["one_sided"]["kind"], "upper" if k == 0 else "lower")
                else:
                    self.assertNotIn("one_sided", r)

    def test_weighted_interval_at_effective_counts(self):
        events = [{"w": 1.0 + (i % 7) * 0.25, "pass": [i % 3 != 0, i % 5 != 0]} for i in range(300)]
        y = {"all": {"n": 300, "sumw": sum(e["w"] for e in events), "sumw2": sum(e["w"] ** 2 for e in events)}}
        p1 = [e for e in events if e["pass"][0]]
        p2 = [e for e in p1 if e["pass"][1]]
        y["c1"] = {"n": len(p1), "sumw": sum(e["w"] for e in p1), "sumw2": sum(e["w"] ** 2 for e in p1)}
        y["c2"] = {"n": len(p2), "sumw": sum(e["w"] for e in p2), "sumw2": sum(e["w"] ** 2 for e in p2)}
        d = chain(["all", "c1", "c2"], [y["all"], y["c1"], y["c2"]], weights="non-negative", sample_kind="mc")
        t = self.table(d)
        r = self.rows(t, "conditional")["c2"]
        eps, var = r["estimate"], r["sigma"] ** 2
        self.assertAlmostEqual(var, ((1 - eps) ** 2 * y["c2"]["sumw2"] + eps ** 2 * (y["c1"]["sumw2"] - y["c2"]["sumw2"]))
                               / y["c1"]["sumw"] ** 2, places=15)   # the SEL-1 weighted-ratio variance
        n_eff = eps * (1 - eps) / var
        lo, hi = self.e.wilson_score(eps, n_eff, 0.6827)
        self.assertAlmostEqual(r["interval"][0], lo, places=14)
        self.assertAlmostEqual(r["interval"][1], hi, places=14)
        self.assertAlmostEqual(r["n_eff"], n_eff, places=9)

    def test_conditional_toys_reproduce_the_spec_example(self):
        """Three steps, n_top = 5, p = 0.4 per step: requiring every eps_k defined gives corr(eps_1, eps_2) about -0.6,
        and eps_3 stays uncorrelated (Part B SEL-2). Toys at the true cell fractions."""
        report, view = self.cf.read_cutflow(chain(["all", "c1", "c2", "c3"], [5, 2, 1, 1]))
        m = self.cs.SampleModel(view, view.samples[0], None)
        probs = [0.6, 0.4 * 0.6, 0.16 * 0.6, 0.064]
        out = self.cs.conditional_toys(m, ["c1", "c2", "c3"], 60000, 7, probs=probs)
        corr = out["correlation"]
        self.assertAlmostEqual(corr[0][1], -0.60, delta=0.03)
        self.assertAlmostEqual(corr[0][2], 0.0, delta=0.03)
        self.assertAlmostEqual(corr[1][2], 0.0, delta=0.03)
        self.assertAlmostEqual(out["accepted"] / 60000, 1 - 0.84 ** 5, delta=0.01)   # P(n_2 >= 1), n_2 ~ Bin(5, 0.16)

    def test_telescoping_consistency(self):
        t = self.table(chain(["all", "c1", "c2", "c3"], [1000, 700, 350, 140]))
        for r in t["consistency"]:
            self.assertAlmostEqual(r["relative_difference"], 0.0, places=12)
        c3 = next(r for r in t["consistency"] if r["step"] == "c3")
        self.assertAlmostEqual(c3["cumulative_relative_error"] ** 2, 1 / 140 - 1 / 1000, places=15)

    def test_independent_quadrature_of_cumulative_yields_is_wrong(self):
        """Negative test (spec SEL-2): adding the relative errors of the cumulative yield n_k and of n_0 in quadrature,
        as if independent, overstates the error of E_k by sqrt((1 + E)/(1 - E)); the tool never does it."""
        n0, nk = 1000, 600
        t = self.table(chain(["all", "c1"], [n0, nk]))
        e = nk / n0
        right = self.rows(t, "cumulative")["c1"]["sigma"]
        wrong = e * math.sqrt(1 / nk + 1 / n0)
        self.assertAlmostEqual(right, math.sqrt(e * (1 - e) / n0), places=15)
        self.assertAlmostEqual(wrong / right, math.sqrt((1 + e) / (1 - e)), places=12)
        self.assertGreater(wrong / right, 1.9)

    def test_yield_covariance_models(self):
        d = chain(["all", "c1"], [100, 40])
        t = self.table(d)
        self.assertIsNone(t["yield_covariance"]["matrix"])
        d["samples"][0]["initial_count"] = "poisson"
        cov = self.cov(self.table(d), "yield_covariance")
        self.assertEqual((cov[("all", "all")], cov[("all", "c1")], cov[("c1", "c1")]), (100.0, 40.0, 40.0))
        d["samples"][0]["initial_count"] = "fixed"
        cov = self.cov(self.table(d), "yield_covariance")
        self.assertAlmostEqual(cov[("all", "all")], 0.0, places=12)
        self.assertAlmostEqual(cov[("c1", "c1")], 40 * 0.6, places=12)

    def test_binned_cutflow_per_bin(self):
        d = chain(["all", "c1"], [{"n": 100, "bins": [{"n": 60}, {"n": 40}]}, {"n": 50, "bins": [{"n": 36}, {"n": 14}]}])
        d["binning"] = {"variable": "x", "unit": "GeV", "edges": [0, 1, 2], "assignment": "fixed", "outside": "explicit"}
        p = self.write("binned.json", d)
        code, out, _ = cli("efficiency", "--cutflow", p)
        self.assertEqual(code, 0, out)
        b0 = out["bins"][0]["conditional"][0]
        self.assertAlmostEqual(b0["estimate"], 36 / 60)
        self.assertAlmostEqual(out["bins"][1]["conditional"][0]["estimate"], 14 / 40)
        self.assertIn("independent", out["bin_correlation"])


class ExactCoverage(Base):
    """Exact single-step coverage by the SEL-1 criterion (pre-registered: exact_coverage.prereg.json)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pre = json.loads(PREREG.read_text())
        cls.grid = list(cls.e.COVERAGE_GRID)
        cls.cache = {}

    def intervals(self, n, method, cl):
        """Intervals of the tool for k = 0..n: efficiency_table on the two-step document (top n, step k); the document
        is validated once per n and the count of the step replaced (both are counts entries of unit weights)."""
        key = (n, method, cl)
        if key not in self.cache:
            report, view = self.cf.read_cutflow(chain(["all", "c1"], [n, 0]))
            self.assertEqual(report["status"], "ok")
            ivs = []
            for k in range(n + 1):
                view.samples[0]["yields"]["c1"]["n"] = k
                m = self.cs.SampleModel(view, view.samples[0], None)
                t = self.cs.efficiency_table(m, cl=cl, method=method)
                c = t["conditional"][0]["interval"]
                self.assertEqual(c, t["cumulative"][0]["interval"])
                ivs.append(c)
            self.cache[key] = np.array(ivs)
        return self.cache[key]

    def coverage(self, n, method, cl):
        ivs = self.intervals(n, method, cl)
        ks = np.arange(n + 1)
        out = []
        for e in self.grid:
            p = stats.binom.pmf(ks, n, e)
            out.append(float(p[(ivs[:, 0] <= e) & (e <= ivs[:, 1])].sum()))
        return np.array(out)

    def test_prereg_and_grid(self):
        self.assertEqual(self.pre["grid"]["points"], len(self.grid))
        self.assertEqual(self.pre["delta"], self.e.COVERAGE_DELTA)

    def test_identity_with_sel1_intervals(self):
        for n in (2, 10, 51):
            for method in ("wilson", "jeffreys", "clopper-pearson", "wald"):
                for cl in self.pre["cl"]:
                    ivs = self.intervals(n, method, cl)
                    want = np.array([self.e.interval_of(method, k, n, cl, True) for k in range(n + 1)])
                    self.assertLess(float(np.max(np.abs(ivs - want))), 1e-12)

    def test_single_step_mean_coverage(self):
        delta = self.pre["delta"]
        for n in self.pre["n"]:
            for cl in self.pre["cl"]:
                for method in ("wilson", "jeffreys", "clopper-pearson"):
                    cov = self.coverage(n, method, cl)
                    with self.subTest(n=n, cl=cl, method=method, mean=float(cov.mean()), minimum=float(cov.min())):
                        self.assertGreaterEqual(cov.mean(), cl - delta)
                        if method == "clopper-pearson":
                            self.assertGreaterEqual(cov.min(), cl - 1e-12)

    def test_chain_conditional_coverage(self):
        delta = self.pre["delta"]
        for n0 in self.pre["chain"]["n0"]:
            for p1 in self.pre["chain"]["p1"]:
                w = stats.binom.pmf(np.arange(n0 + 1), n0, p1)
                for cl in self.pre["cl"]:
                    for method in ("wilson", "jeffreys", "clopper-pearson"):
                        tot = sum(w[n1] * self.coverage(n1, method, cl) for n1 in range(1, n0 + 1)) / (1 - w[0])
                        with self.subTest(n0=n0, p1=p1, cl=cl, method=method, mean=float(tot.mean())):
                            self.assertGreaterEqual(tot.mean(), cl - delta)
                            if method == "clopper-pearson":
                                self.assertGreaterEqual(tot.min(), cl - 1e-12)

    def test_wald_negative_control(self):
        for n in (10, 20):
            for cl in self.pre["cl"]:
                self.assertLess(self.coverage(n, "wald", cl).mean(), cl - self.pre["delta"])


class Routing(Base):
    """Routes, applicability conditions and ledger propagation through the CLI."""

    def test_small_counts_route_to_toys(self):
        p = self.write("small.json", chain(["all", "c1", "c2", "c3"], [5, 2, 1, 1]))
        code, out, _ = cli("efficiency", "--cutflow", p, "--n-toys", "20000")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["operation"], "efficiency-toys")
        first = out["assumption_ledger"][0:3]
        item = next(i for i in first if i["name"] == "steps-defined-probable")
        self.assertEqual((item["result"], item["action"], item["method_switched_to"]),
                         ("fail", "method-switched", "efficiency-toys"))
        self.assertLess(out["conditional_covariance"]["correlation"][0][1], -0.2)

    def test_large_counts_stay_on_delta_method(self):
        p = self.write("large.json", chain(["all", "c1", "c2"], [5000, 3000, 1500]))
        code, out, _ = cli("efficiency", "--cutflow", p)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["operation"], "efficiency")
        self.assertEqual(ledger(out)["steps-defined-probable"]["result"], "pass")
        self.assertEqual(out["status_label"], "synthetic")

    def test_toy_conditions_warn(self):
        p = self.write("small2.json", chain(["all", "c1", "c2"], [3, 2, 1]))
        code, out, _ = cli("efficiency-toys", "--cutflow", p, "--n-toys", "500")
        self.assertEqual(code, 0, out)
        led = ledger(out)
        self.assertEqual(led["toy-count"]["action"], "warned")
        self.assertEqual(led["accepted-toys"]["action"], "warned")

    def test_interval_conditions_warn(self):
        p = self.write("wald.json", chain(["all", "c1"], [50, 20]))
        code, out, _ = cli("efficiency", "--cutflow", p, "--method", "wald")
        self.assertEqual(code, 0, out)
        self.assertEqual(ledger(out)["wald-requested"]["action"], "warned")
        code, out, _ = cli("efficiency", "--cutflow", p, "--method", "jeffreys", "--no-boundary-modification")
        self.assertEqual(code, 0, out)
        led = ledger(out)
        self.assertEqual(led["boundary-modification"]["action"], "warned")
        self.assertEqual(led["wald-requested"]["result"], "pass")
        self.assertEqual(len(out["warnings"]), 1)

    def test_signed_weights_warn_and_bootstrap(self):
        code, out, _ = cli("efficiency", "--cutflow", EXAMPLE, "--sample", "ttbar_synthetic")
        self.assertEqual(code, 0, out)
        led = ledger(out)
        self.assertEqual(led["signed-weight-intervals"]["action"], "warned")
        self.assertEqual(led["effective-sample-size"]["result"], "pass")
        code, boot, _ = cli("efficiency-bootstrap", "--cutflow", EXAMPLE, "--sample", "ttbar_synthetic",
                            "--n-boot", "1000", "--seed", "3")
        self.assertEqual(code, 0, boot)
        delta = {r["step"]: r["sigma"] for r in out["cumulative"]}
        for r in boot["cumulative"]:
            self.assertLess(abs(r["sigma"] / delta[r["step"]] - 1), 0.15, r)
            self.assertLessEqual(r["interval"][0], r["estimate"])
            self.assertGreaterEqual(r["interval"][1], r["estimate"])
        self.assertEqual(ledger(boot)["bootstrap-replicates"]["result"], "pass")
        code, again, _ = cli("efficiency-bootstrap", "--cutflow", EXAMPLE, "--sample", "ttbar_synthetic",
                             "--n-boot", "1000", "--seed", "3")
        self.assertEqual(boot["cumulative"], again["cumulative"])

    def test_small_effective_sample_routes_to_bootstrap(self):
        folder = Path(self.tmp.name) / "ess"
        folder.mkdir(exist_ok=True)
        ws = [1.0, 2.0, -0.5, 1.5, 0.7, 3.0]
        flags = [1, 1, 0, 1, 0, 1]
        raw = ("key,w,f_c1\n" + "".join(f"{i},{w!r},{f}\n" for i, (w, f) in enumerate(zip(ws, flags)))).encode()
        (folder / "ev.csv").write_bytes(raw)
        sel = [w for w, f in zip(ws, flags) if f]
        y = {"all": {"n": 6, "sumw": sum(ws), "sumw2": sum(w * w for w in ws)},
             "c1": {"n": len(sel), "sumw": sum(sel), "sumw2": sum(w * w for w in sel)}}
        d = chain(["all", "c1"], [y["all"], y["c1"]], weights="signed", sample_kind="mc",
                  events={"path": "ev.csv", "sha256": hashlib.sha256(raw).hexdigest(), "format": "csv",
                          "key_columns": ["key"], "weight_column": "w", "flag_semantics": "predicate",
                          "flag_columns": {"c1": "f_c1"}})
        p = folder / "ess.json"
        p.write_text(json.dumps(d))
        code, out, _ = cli("efficiency", "--cutflow", p, "--n-boot", "500")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["operation"], "efficiency-bootstrap")
        led = ledger(out)
        self.assertEqual(led["effective-sample-size"]["action"], "method-switched")
        self.assertEqual(led["bootstrap-replicates"]["action"], "warned")
        self.assertEqual(led["bootstrap-denominator-positive"]["action"], "warned")
        self.assertEqual(led["interval-inside-unit"]["action"], "warned")
        # without the event table the bootstrap cannot run: incomplete, never a silent delta-method answer
        del d["samples"][0]["events"]
        p2 = folder / "ess_noevents.json"
        p2.write_text(json.dumps(d))
        code, out, _ = cli("efficiency", "--cutflow", p2)
        self.assertEqual(code, 3, out)
        self.assertEqual(out["incomplete_reasons"], ["event-table-missing"])
        self.assertEqual(ledger(out)["effective-sample-size"]["action"], "method-switched")

    def test_zero_count_gives_null_with_reason(self):
        p = self.write("zero.json", chain(["all", "c1", "c2", "c3"], [40, 0, 0, 0]))
        code, out, stderr = cli("efficiency", "--cutflow", p)
        self.assertEqual(code, 0, (out, stderr))
        cond = {r["step"]: r for r in out["conditional"]}
        self.assertEqual(cond["c1"]["estimate"], 0.0)
        for st in ("c2", "c3"):
            self.assertIsNone(cond[st]["estimate"])
            self.assertEqual(cond[st]["reason"], "undefined: n_parent=0")
        json.dumps(out, allow_nan=False)

    def test_masked_and_missing_entries(self):
        code, out, _ = cli("efficiency", "--cutflow", EXAMPLE, "--sample", "pseudo_data")
        self.assertEqual(code, 0, out)
        self.assertEqual({r["step"]: r.get("reason") for r in out["cumulative"]}["sr_njet_ge4"], "masked (blinded)")
        self.assertEqual(out["top"], "mass_window_100_300")   # the root is not-applicable for the data
        d = chain(["all", "c1", "c2"], [100, {"missing": "not-provided"}, 20])
        code, out, _ = cli("efficiency", "--cutflow", self.write("missing.json", d))
        self.assertEqual(code, 3, out)
        self.assertIn("cutflow-incomplete", out["incomplete_reasons"])
        cond = {r["step"]: r for r in out["conditional"]}
        self.assertEqual(cond["c2"]["reason"], "parent 'c1' missing: not-provided")


class Negative(Base):
    def test_rejected_inputs(self):
        bad = chain(["all", "c1"], [10, 12])   # CF-03: a count rises
        cases = [
            (["efficiency", "--cutflow", Path(self.tmp.name) / "absent.json"], "cannot read"),
            (["efficiency", "--cutflow", self.write("bad.json", bad)], "rejected by contracts/cutflow.py"),
            (["efficiency", "--cutflow", EXAMPLE], "name one sample"),
            (["efficiency", "--cutflow", EXAMPLE, "--sample", "nope"], "no sample"),
            (["efficiency", "--cutflow", self.write("ok.json", chain(["all", "c1"], [10, 5])), "--cl", "1.5"], "--cl"),
            (["efficiency-toys", "--cutflow", self.write("ok2.json", chain(["all", "c1"], [10, 5])), "--n-toys", "10"],
             "--n-toys"),
            (["efficiency-toys", "--cutflow", EXAMPLE, "--sample", "ttbar_synthetic"], "unit or constant weights"),
            (["efficiency", "--cutflow", self.write("ok3.json", chain(["all", "c1"], [10, 5])), "--bogus"], "unrecognized"),
        ]
        for args, text in cases:
            with self.subTest(args=args[:3]):
                code, out, _ = cli(*args)
                self.assertEqual(code, 2, out)
                self.assertEqual(out["status"], "rejected")
                self.assertIn(text, out["error"])
        code, out, _ = cli("efficiency", "--cutflow", self.write("bad2.json", bad))
        self.assertIn("cutflow.cf03_count_rises", [f["code"] for f in out["validator"]["findings"]])

    def test_cli_process(self):
        code, out, _ = subprocess_cli("efficiency", "--cutflow", EXAMPLE, "--sample", "pseudo_data")
        self.assertEqual((code, out["status"]), (0, "ok"))
        code, out, _ = subprocess_cli("efficiency", "--cutflow", Path(self.tmp.name) / "absent.json")
        self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_published_sample_refused(self):
        d = chain(["all", "c1"], [100, 50])
        d["samples"].append({"name": "pub", "kind": "published", "status_label": "user-supplied", "weights": "signed",
                             "source": "a table", "yields": {"all": {"sumw": 10.0}, "c1": {"sumw": 5.0}}})
        code, out, _ = cli("efficiency", "--cutflow", self.write("pub.json", d), "--sample", "pub")
        self.assertEqual(code, 2, out)
        self.assertIn("published", out["error"])

    def test_bootstrap_without_events_is_incomplete(self):
        d = chain(["all", "c1"], [{"n": 10, "sumw": 9.0, "sumw2": 9.5}, {"n": 5, "sumw": 4.0, "sumw2": 4.2}],
                  weights="non-negative", sample_kind="mc")
        code, out, _ = cli("efficiency-bootstrap", "--cutflow", self.write("noev.json", d))
        self.assertEqual(code, 3, out)
        self.assertEqual(out["incomplete_reasons"], ["event-table-missing"])


class Metamorphic(Base):
    def test_constant_weights_equal_unit_weights(self):
        u = self.table(chain(["all", "c1", "c2"], [400, 250, 90]))
        c = self.table(chain(["all", "c1", "c2"], [400, 250, 90], weights="constant", sample_kind="mc",
                             weight_value=0.37))
        for kind in ("cumulative_covariance", "conditional_covariance"):
            a, b = self.cov(u, kind), self.cov(c, kind)
            for key in a:
                self.assertAlmostEqual(a[key], b[key], places=15)
        self.assertEqual([r["interval"] for r in u["cumulative"]], [r["interval"] for r in c["cumulative"]])

    def test_weight_scaling_leaves_efficiencies_unchanged(self):
        doc = json.loads(EXAMPLE.read_text())
        doc["samples"] = [doc["samples"][0]]
        del doc["samples"][0]["events"]
        base = self.table(doc)
        scaled = copy.deepcopy(doc)
        s = scaled["samples"][0]
        for e in s["yields"].values():
            for key in ("sumw", "sumw_pos", "sumw_neg"):
                e[key] *= 2.5
            e["sumw2"] *= 6.25
        for wp in s["weight_products"]:
            wp["value"] *= 6.25
        t = self.table(scaled)
        for kind in ("cumulative_covariance", "conditional_covariance"):
            a, b = self.cov(base, kind), self.cov(t, kind)
            scale = max(abs(v) for v in a.values())
            for key in a:
                self.assertLess(abs(b[key] - a[key]), 1e-12 * scale, key)
        for r1, r2 in zip(base["cumulative"], t["cumulative"]):
            self.assertAlmostEqual(r1["estimate"], r2["estimate"], places=14)


if __name__ == "__main__":
    unittest.main()

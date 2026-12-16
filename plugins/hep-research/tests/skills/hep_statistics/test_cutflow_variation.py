"""cutflow_stats.py variation and variation-bootstrap (hep-statistics SEL-5): oracles, negative benchmarks, the
preconditions and their routes, ledger propagation and metamorphic relations (spec Part B section 6.6 SEL-5, section
7.1). All inputs SYNTHETIC.

The acceptance of the p-value uniformity and of the detection of injected biases is the preregistered study
docs/dev/hep-statistics-plan/studies/SEL-5/variation_null.prereg.json (development record; source repository only):
evidence, not a committed test. StudyScript runs its script at small N on development seeds outside the study stream
(schema, determinism, merging); it never claims the criterion."""
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "cutflow_stats.py"
STUDY = PLUGIN / "docs" / "dev" / "hep-statistics-plan" / "studies" / "SEL-5" / "variation_null.py"
PREREG = STUDY.with_name("variation_null.prereg.json")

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


def tool():
    mod = sys.modules.get("cutflow_stats_under_test") or load(SCRIPT, "cutflow_stats_under_test")
    sys.modules["cutflow_stats_under_test"] = mod
    return mod


def cli(*args):
    """The tool's main() in this process (stdout captured): exit code and parsed JSON."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            code = tool().main([str(a) for a in args])
        except SystemExit as exc:  # argparse errors print JSON and exit 2
            code = exc.code
    try:
        out = json.loads(buf.getvalue())
    except ValueError:
        out = None
    return code, out


def ledger(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


def results_doc(points, nested=True, mc="none", efficient=True, independent=True, **extra):
    """A results document: points[0] is the nominal; each point (name, cut, value, sigma, extra fields)."""
    nom, *var = points
    doc = {"quantity": "synthetic mean", "estimator": {"kind": "maximum-likelihood", "efficient": efficient},
           "mc_correction": mc, "complement_independent": independent, "nominal": nom, "variations": var}
    if nested:
        doc.update(nested=True, tighter="higher")
    doc.update(extra)
    return doc


def scan(values=(1.0, 1.01, 0.98, 1.02), sigmas=(0.05, 0.06, 0.07, 0.085), events=(400, 280, 200, 140)):
    return [{"name": n, "cut": c, "value": v, "sigma": s, "events": e}
            for n, c, v, s, e in zip(("nom", "t1", "t2", "t3"), (0.0, 0.25, 0.5, 0.75), values, sigmas, events)]


@unittest.skipIf(np is None, "NumPy and SciPy needed")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if str(PLUGIN) not in sys.path:
            sys.path.insert(0, str(PLUGIN))
        cls.cs = tool()
        cls.folder = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def write(self, name, doc):
        p = Path(self.folder.name) / name
        p.write_text(json.dumps(doc))
        return p

    def run_doc(self, doc, *extra, op="variation"):
        return cli(op, "--variations", self.write(f"{self.id().split('.')[-1]}.json", doc), *extra)


class Oracles(Base):
    def test_barlow_subset_formula(self):
        pts = scan()[:2]
        code, out = self.run_doc(results_doc(pts))
        self.assertEqual(code, 0, out)
        t = out["tests"][0]
        expect = math.sqrt(0.06 ** 2 - 0.05 ** 2)
        self.assertAlmostEqual(t["sigma_diff"], expect, places=14)
        self.assertAlmostEqual(t["z"], 0.01 / expect, places=12)
        self.assertAlmostEqual(t["p_value"], 2 * stats.norm.sf(0.01 / expect), places=14)
        self.assertEqual(t["method"], "barlow-subset")
        self.assertEqual(out["decision"]["basis"], "difference-test")
        # never the independent form for a subset (it would understate the significance)
        self.assertNotAlmostEqual(t["sigma_diff"], math.hypot(0.05, 0.06), places=3)

    def test_superset_variation_uses_the_variation_as_full_sample(self):
        pts = [{"name": "nom", "cut": 0.5, "value": 1.0, "sigma": 0.07},
               {"name": "loose", "cut": 0.25, "value": 1.03, "sigma": 0.05}]
        code, out = self.run_doc(results_doc(pts))
        self.assertEqual(code, 0, out)
        t = out["tests"][0]
        self.assertEqual(t["relation"], "superset")
        self.assertAlmostEqual(t["sigma_diff"], math.sqrt(0.07 ** 2 - 0.05 ** 2), places=14)

    def test_gaussian_mean_oracle(self):
        """For the mean of N(mu, s) events with known s, Var(mean_sub - mean_full) = s^2 (1/n_sub - 1/n_full)
        exactly; the Barlow form gives the same number."""
        s, n_full, n_sub = 2.0, 500, 300
        pts = [{"name": "nom", "cut": 0.0, "value": 0.1, "sigma": s / math.sqrt(n_full)},
               {"name": "tight", "cut": 1.0, "value": 0.2, "sigma": s / math.sqrt(n_sub)}]
        code, out = self.run_doc(results_doc(pts))
        self.assertAlmostEqual(out["tests"][0]["sigma_diff"] ** 2, s * s * (1 / n_sub - 1 / n_full), places=14)

    def test_disjoint_and_overlap_differences(self):
        pts = [{"name": "nom", "value": 1.0, "sigma": 0.05},
               {"name": "other", "value": 1.1, "sigma": 0.06, "relation": "disjoint"},
               {"name": "shifted", "value": 1.05, "sigma": 0.055, "relation": "overlap", "correlation": 0.6}]
        code, out = self.run_doc(results_doc(pts, nested=False))
        self.assertEqual(code, 0, out)
        t = {r["variation"]: r for r in out["tests"]}
        self.assertAlmostEqual(t["other"]["sigma_diff"], math.hypot(0.05, 0.06), places=14)
        self.assertEqual(t["other"]["method"], "independent-difference")
        self.assertAlmostEqual(t["shifted"]["sigma_diff"],
                               math.sqrt(0.05 ** 2 + 0.055 ** 2 - 2 * 0.6 * 0.05 * 0.055), places=14)
        self.assertEqual(t["shifted"]["method"], "overlap-correlation")
        # two variations without a trend: Bonferroni, warned as conservative
        d = out["decision"]
        self.assertEqual(d["basis"], "bonferroni-over-differences")
        self.assertAlmostEqual(d["p_value"], min(1.0, 2 * min(r["p_value"] for r in out["tests"])), places=14)
        self.assertEqual(ledger(out)["trend-available"]["action"], "warned")

    def test_simulation_part_gets_the_same_subset_treatment(self):
        pts = scan()[:2]
        pts[0]["mc_sigma"], pts[1]["mc_sigma"] = 0.02, 0.03
        code, out = self.run_doc(results_doc(pts, mc="changes-with-cut"))
        self.assertEqual(code, 0, out)
        t = out["tests"][0]
        self.assertAlmostEqual(t["variance_parts"]["simulation"], 0.03 ** 2 - 0.02 ** 2, places=15)
        self.assertAlmostEqual(t["sigma_diff"] ** 2, (0.06 ** 2 - 0.05 ** 2) + (0.03 ** 2 - 0.02 ** 2), places=15)

    def test_trend_is_generalized_least_squares_with_the_subset_covariance(self):
        pts = scan()
        code, out = self.run_doc(results_doc(pts))
        self.assertEqual(code, 0, out)
        sig = np.array([p["sigma"] for p in pts])
        cuts = np.array([p["cut"] for p in pts])
        x = np.array([p["value"] for p in pts])
        v = np.array([[sig[min(i, j)] ** 2 for j in range(4)] for i in range(4)])   # nested: the looser's variance
        design = np.stack([np.ones(4), cuts - cuts[0]], axis=1)
        vi = np.linalg.inv(v)
        bc = np.linalg.inv(design.T @ vi @ design)
        beta = bc @ design.T @ vi @ x
        tr = out["trend"]
        self.assertTrue(tr["available"])
        self.assertAlmostEqual(tr["slope"], beta[1], places=12)
        self.assertAlmostEqual(tr["slope_sigma"], math.sqrt(bc[1, 1]), places=12)
        r = x - design @ beta
        self.assertAlmostEqual(tr["chi2"], float(r @ vi @ r), places=10)
        self.assertEqual(tr["ndf"], 2)
        self.assertEqual(out["decision"]["basis"], "trend-test")
        self.assertAlmostEqual(out["decision"]["p_value"], tr["p_value"])

    def test_cutflow_input_efficiency_corrected_yields(self):
        doc = cutflow_doc()
        p = self.write("cf.json", doc)
        code, out = cli("variation", "--cutflow", p, "--sample", "data", "--mc-sample", "sim", "--nominal", "c1",
                        "--varied", "c2,c3", "--cut-value", "c1=0.2", "--cut-value", "c2=0.4", "--cut-value", "c3=0.6")
        self.assertEqual(code, 0, out)
        y, ym = doc["samples"][0]["yields"], doc["samples"][1]["yields"]
        n0 = ym["all"]["n"]
        pts = {q["name"]: q for q in out["points"]}
        for st in ("c1", "c2", "c3"):
            e = ym[st]["n"] / n0
            self.assertAlmostEqual(pts[st]["value"], y[st]["n"] / e, places=9)
            self.assertAlmostEqual(pts[st]["sigma"], math.sqrt(y[st]["n"]) / e, places=9)
            # multinomial Var(E) = E (1 - E) / n0, so sigma_mc(x) = x sqrt(Var E) / E
            self.assertAlmostEqual(pts[st]["mc_sigma"], pts[st]["value"] * math.sqrt(e * (1 - e) / n0) / e, places=9)
        t = {r["variation"]: r for r in out["tests"]}
        self.assertEqual(t["c2"]["relation"], "subset")
        self.assertAlmostEqual(t["c2"]["variance_parts"]["data"], pts["c2"]["sigma"] ** 2 - pts["c1"]["sigma"] ** 2)
        self.assertTrue(out["trend"]["available"])
        self.assertEqual(out["mc_correction"], "changes-with-cut")


def cutflow_doc(n_data=(4000, 3200, 2600, 1900), n_mc=(10000, 8000, 6500, 4800), events=False, folder=None, seed=5):
    """data and sim samples on the chain all > c1 > c2 > c3; with events, CSV event tables in folder (cut variable u
    ~ U(0, 1), c_k: u > 0.2 k ... built so that the counts follow from the tables)."""
    names = ["all", "c1", "c2", "c3"]
    steps = [{"name": "all", "kind": "initial", "parent": None, "definition": "all"}]
    steps += [{"name": b, "kind": "selection", "parent": a, "definition": f"cut {b}"} for a, b in zip(names, names[1:])]
    samples = []
    for name, kind, counts in (("data", "data", n_data), ("sim", "mc", n_mc)):
        s = {"name": name, "kind": kind, "status_label": "synthetic", "weights": "unit"}
        if kind == "mc":
            s.update(generator="synthetic", normalization={"applied": False})
        if events:
            rng = np.random.default_rng(seed + len(samples))
            u = rng.uniform(size=counts[0])
            flags = [u > 0.2, u > 0.4, u > 0.6]
            counts = [counts[0]] + [int(f.sum()) for f in flags]
            rows = "key,f_c1,f_c2,f_c3\n" + "".join(
                f"{i},{int(flags[0][i])},{int(flags[1][i])},{int(flags[2][i])}\n" for i in range(len(u)))
            raw = rows.encode()
            (folder / f"{name}.csv").write_bytes(raw)
            s["events"] = {"path": f"{name}.csv", "sha256": hashlib.sha256(raw).hexdigest(), "format": "csv",
                           "key_columns": ["key"], "flag_semantics": "cumulative",
                           "flag_columns": {"c1": "f_c1", "c2": "f_c2", "c3": "f_c3"}}
        s["yields"] = {n: {"n": c, "sumw": float(c), "sumw2": float(c)} for n, c in zip(names, counts)}
        samples.append(s)
    return {"schema": "cutflow/1", "cutflow_id": "variation_test", "required_extensions": [], "steps": steps,
            "samples": samples}


class Preconditions(Base):
    """Negative benchmarks and routes (section 7.1 part 3)."""

    def test_subset_error_smaller_switches_to_the_poisson_bootstrap(self):
        pts = scan()[:2]
        pts[1]["sigma"] = 0.045   # sigma_sub < sigma_full: no Barlow variance exists
        code, out = self.run_doc(results_doc(pts))
        self.assertEqual(code, 3, out)   # routed, and without replicas the bootstrap cannot run
        self.assertEqual(out["operation"], "variation-bootstrap")
        item = ledger(out)["subset-error-larger"]
        self.assertEqual((item["result"], item["action"], item["method_switched_to"]),
                         ("fail", "method-switched", "variation-bootstrap"))
        self.assertIn("never an absolute value", item["note"])
        self.assertIn("bootstrap-replicas-missing", out["incomplete_reasons"])
        self.assertNotIn("tests", out)

    def test_subset_error_rule_is_not_overridable(self):
        opts = self.write("ovr.json", {"overrides": [{"condition": "subset-error-larger", "value": -1.0,
                                                      "justification": "x"}]})
        code, out = self.run_doc(results_doc(scan()[:2]), "--applicability", opts)
        self.assertEqual(code, 2, out)

    def test_routed_run_with_replicas_uses_them(self):
        pts = scan()[:2]
        pts[1]["sigma"] = 0.045
        rng = np.random.default_rng(11)
        base = rng.normal(size=2000)
        reps = {"nom": (1.0 + 0.05 * base).tolist(),
                "t1": (1.01 + 0.05 * base + 0.03 * rng.normal(size=2000)).tolist()}
        doc = results_doc(pts, bootstrap={"scheme": {"scope": "single-analysis", "seed": 7}, "replicas": reps})
        code, out = self.run_doc(doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["operation"], "variation-bootstrap")
        t = out["tests"][0]
        diff = np.array(reps["t1"]) - np.array(reps["nom"])
        self.assertAlmostEqual(t["sigma_diff"], float(np.std(diff, ddof=1)), places=10)
        self.assertEqual(t["method"], "poisson-bootstrap-difference")
        self.assertEqual(ledger(out)["subset-error-larger"]["action"], "method-switched")

    def test_inefficient_estimator_and_dependent_complement_route(self):
        for kw, cond in (({"efficient": False}, "estimator-efficient"),
                         ({"independent": False}, "complement-independent")):
            code, out = self.run_doc(results_doc(scan()[:2], **kw))
            self.assertEqual(code, 3, out)
            self.assertEqual(ledger(out)[cond]["action"], "method-switched")
        doc = results_doc(scan()[:2])
        doc["estimator"]["kind"] = "other"   # declared efficient, but not a kind the formula covers
        code, out = self.run_doc(doc)
        self.assertEqual(ledger(out)["estimator-efficient"]["action"], "method-switched")

    def test_overlap_without_correlation_routes(self):
        pts = [{"name": "nom", "value": 1.0, "sigma": 0.05},
               {"name": "shifted", "value": 1.05, "sigma": 0.055, "relation": "overlap"}]
        code, out = self.run_doc(results_doc(pts, nested=False))
        self.assertEqual(code, 3, out)
        self.assertEqual(ledger(out)["overlap-correlation-given"]["action"], "method-switched")

    def test_rejected_inputs(self):
        good = results_doc(scan()[:2])
        bad = []
        for key in ("estimator", "mc_correction", "complement_independent"):
            d = copy.deepcopy(good)
            del d[key]
            bad.append(d)
        d = copy.deepcopy(good)
        d["variations"][0]["relation"] = "superset"   # contradicts the cut values (tighter higher)
        bad.append(d)
        d = copy.deepcopy(good)
        del d["variations"][0]["cut"]
        bad.append(d)
        d = copy.deepcopy(good)
        d["variations"][0]["sigma"] = -0.1
        bad.append(d)
        d = copy.deepcopy(good)
        d["mystery"] = 1
        bad.append(d)
        d = results_doc(scan()[:2], mc="changes-with-cut")   # no mc_sigma
        bad.append(d)
        d = results_doc([{"name": "nom", "value": 1, "sigma": 0.1},
                         {"name": "v", "value": 1, "sigma": 0.1, "relation": "overlap", "correlation": 1.5}],
                        nested=False)
        bad.append(d)
        d = results_doc([{"name": "nom", "value": 1, "sigma": 0.1}, {"name": "v", "value": 1, "sigma": 0.2}],
                        nested=False)   # no relation and no nested scan
        bad.append(d)
        for k, d in enumerate(bad):
            code, out = cli("variation", "--variations", self.write(f"bad{k}.json", d))
            self.assertEqual(code, 2, (k, out))
            self.assertEqual(out["status"], "rejected")
        p = self.write("good.json", good)
        self.assertEqual(cli("variation", "--variations", p, "--cutflow", p)[0], 2)
        self.assertEqual(cli("variation")[0], 2)
        code, out = cli("variation", "--cutflow", self.write("cf2.json", cutflow_doc()), "--sample", "data",
                        "--nominal", "c1", "--varied", "c2")
        self.assertEqual(code, 2, out)   # no --mc-sample: raw yields of nested selections are not one quantity
        self.assertIn("mc-sample", out["error"])

    def test_fixed_correction_is_warned_and_small_complement_is_warned(self):
        pts = scan()[:2]
        pts[1]["events"] = 395   # 5 events removed by the tighter cut
        code, out = self.run_doc(results_doc(pts, mc="fixed"))
        self.assertEqual(code, 0, out)
        led = ledger(out)
        self.assertEqual(led["simulation-correction-treated"]["action"], "warned")
        self.assertEqual(led["large-sample"]["action"], "warned")
        self.assertEqual(led["large-sample"]["evidence"]["value"], 5.0)

    def test_weighted_cutflow_routes_to_the_bootstrap(self):
        doc = cutflow_doc()
        doc["samples"][0]["weights"] = "non-negative"
        code, out = cli("variation", "--cutflow", self.write("w.json", doc), "--sample", "data", "--mc-sample", "sim",
                        "--nominal", "c1", "--varied", "c2")
        self.assertEqual(code, 3, out)
        self.assertEqual(ledger(out)["estimator-efficient"]["action"], "method-switched")
        self.assertIn("event-table-missing", out["incomplete_reasons"])


class Decisions(Base):
    def test_injected_bias_is_listed_with_its_reason(self):
        pts = scan(values=(1.0, 1.06, 1.12, 1.2))   # a strong cut dependence
        code, out = self.run_doc(results_doc(pts))
        self.assertEqual(code, 0, out)
        d = out["decision"]
        self.assertTrue(d["significant"])
        self.assertEqual([x["variation"] for x in d["listed_as_systematic"]], ["t1", "t2", "t3"])
        led = ledger(out)
        self.assertEqual(led["shift-consistent-with-statistics"]["action"], "warned")
        reasons = led["systematic-listing"]["evidence"]["listed"]
        self.assertTrue(all("trend test significant" in r["reason"] for r in reasons), reasons)

    def test_statistical_shift_is_not_listed_unless_a_physics_reason_is_given(self):
        pts = scan()
        code, out = self.run_doc(results_doc(pts))
        self.assertEqual(out["decision"]["listed_as_systematic"], [])
        self.assertEqual(ledger(out)["shift-consistent-with-statistics"]["result"], "pass")
        pts[2]["physics_reason"] = "the cut enters the turn-on region of the trigger"
        code, out = self.run_doc(results_doc(pts))
        listed = out["decision"]["listed_as_systematic"]
        self.assertEqual([x["variation"] for x in listed], ["t2"])
        self.assertIn("physics reason: the cut enters", listed[0]["reason"])
        self.assertEqual(ledger(out)["systematic-listing"]["evidence"]["listed"], listed)

    def test_level_is_an_overridable_threshold(self):
        pts = scan(values=(1.0, 1.03, 1.05, 1.07))
        code, base = self.run_doc(results_doc(pts))
        p = base["decision"]["p_value"]
        self.assertGreater(p, 0.05)
        opts = self.write("lvl.json", {"overrides": [{"condition": "shift-consistent-with-statistics",
                                                      "value": min(0.5, 2 * p), "justification": "test"}]})
        code, out = self.run_doc(results_doc(pts), "--applicability", opts)
        self.assertEqual(code, 0, out)
        self.assertTrue(out["decision"]["significant"])
        self.assertEqual(ledger(out)["shift-consistent-with-statistics"]["override"]["kind"], "threshold")


class Bootstrap(Base):
    def test_cutflow_bootstrap_matches_barlow_and_is_deterministic(self):
        folder = Path(self.folder.name) / "ev"
        folder.mkdir(exist_ok=True)
        doc = cutflow_doc(n_data=(3000, 0, 0, 0), n_mc=(6000, 0, 0, 0), events=True, folder=folder)
        p = folder / "cf.json"
        p.write_text(json.dumps(doc))
        args = ["--cutflow", p, "--sample", "data", "--mc-sample", "sim", "--nominal", "c1", "--varied", "c2,c3",
                "--cut-value", "c1=0.2", "--cut-value", "c2=0.4", "--cut-value", "c3=0.6"]
        code, ana = cli("variation", *args)
        self.assertEqual(code, 0, ana)
        code, boot = cli("variation-bootstrap", *args, "--n-boot", "1500", "--seed", "4")
        self.assertEqual(code, 0, boot)
        a = {r["variation"]: r for r in ana["tests"]}
        for r in boot["tests"]:
            self.assertLess(abs(r["sigma_diff"] / a[r["variation"]]["sigma_diff"] - 1), 0.12, (r, a[r["variation"]]))
        self.assertTrue(boot["trend"]["available"])
        self.assertEqual(ledger(boot)["bootstrap-replicates"]["result"], "pass")
        code, again = cli("variation-bootstrap", *args, "--n-boot", "1500", "--seed", "4")
        self.assertEqual(boot["tests"], again["tests"])

    def test_cutflow_overlap_correlation_from_the_event_table(self):
        folder = Path(self.folder.name) / "ov"
        folder.mkdir(exist_ok=True)
        rng = np.random.default_rng(3)
        docs = {}
        for name, n in (("data", 3000), ("sim", 6000)):
            u, w = rng.uniform(size=n), rng.uniform(size=n)
            f = {"a": u > 0.3, "b": w > 0.3}   # two overlapping selections below "sel"
            raw = ("key,f_a,f_b\n" + "".join(f"{i},{int(f['a'][i])},{int(f['b'][i])}\n" for i in range(n))).encode()
            (folder / f"{name}.csv").write_bytes(raw)
            docs[name] = (n, int(f["a"].sum()), int(f["b"].sum()), raw, f)
        steps = [{"name": "sel", "kind": "initial", "parent": None, "definition": "all"},
                 {"name": "a", "kind": "region", "parent": "sel", "definition": "u > 0.3"},
                 {"name": "b", "kind": "region", "parent": "sel", "definition": "w > 0.3"}]
        samples = []
        for name, kind in (("data", "data"), ("sim", "mc")):
            n, na, nb, raw, f = docs[name]
            s = {"name": name, "kind": kind, "status_label": "synthetic", "weights": "unit",
                 "yields": {"sel": {"n": n, "sumw": float(n), "sumw2": float(n)},
                            "a": {"n": na, "sumw": float(na), "sumw2": float(na)},
                            "b": {"n": nb, "sumw": float(nb), "sumw2": float(nb)}},
                 "events": {"path": f"{name}.csv", "sha256": hashlib.sha256(raw).hexdigest(), "format": "csv",
                            "key_columns": ["key"], "flag_semantics": "predicate",
                            "flag_columns": {"a": "f_a", "b": "f_b"}}}
            if kind == "mc":
                s.update(generator="synthetic", normalization={"applied": False})
            samples.append(s)
        doc = {"schema": "cutflow/1", "cutflow_id": "overlap_test", "required_extensions": [], "steps": steps,
               "samples": samples}
        p = folder / "ov.json"
        p.write_text(json.dumps(doc))
        code, out = cli("variation", "--cutflow", p, "--sample", "data", "--mc-sample", "sim", "--nominal", "a",
                        "--varied", "b")
        self.assertEqual(code, 0, out)
        t = out["tests"][0]
        self.assertEqual(t["method"], "overlap-correlation")
        n, na, nb, _, f = docs["data"]
        rho = float(np.sum(f["a"] & f["b"])) / math.sqrt(na * nb)   # C_ab / sqrt(S_a S_b), the UNC-2 sum limit
        pts = {q["name"]: q for q in out["points"]}
        self.assertAlmostEqual(pts["b"]["correlation"], rho, places=12)
        # without the event tables the overlap correlation is unknown: routed, and the bootstrap is incomplete
        for s in doc["samples"]:
            del s["events"]
        p2 = folder / "ov2.json"
        p2.write_text(json.dumps(doc))
        code, out = cli("variation", "--cutflow", p2, "--sample", "data", "--mc-sample", "sim", "--nominal", "a",
                        "--varied", "b")
        self.assertEqual(code, 3, out)
        self.assertEqual(ledger(out)["overlap-correlation-given"]["action"], "method-switched")

    def test_replica_inputs_are_checked(self):
        pts = scan()[:2]
        reps = {"nom": [1.0, 1.1, 0.9], "t1": [1.0, 1.2]}
        doc = results_doc(pts, bootstrap={"scheme": {"scope": "single-analysis", "seed": 7}, "replicas": reps})
        self.assertEqual(self.run_doc(doc, op="variation-bootstrap")[0], 2)
        doc["bootstrap"]["replicas"] = {"nom": [1.0, 1.1, 0.9]}
        self.assertEqual(self.run_doc(doc, op="variation-bootstrap")[0], 2)
        doc["bootstrap"]["scheme"] = {"scope": "nowhere"}
        self.assertEqual(self.run_doc(doc, op="variation-bootstrap")[0], 2)
        rng = np.random.default_rng(2)
        nom = rng.normal(1.0, 0.05, 1200)
        r = {"nom": nom.tolist(), "t1": (nom + rng.normal(0, 0.03, 1200)).tolist()}
        r["t1"][5] = None   # an undefined replica: left out of every result, warned
        doc = results_doc(pts, bootstrap={"scheme": {"scope": "single-analysis", "seed": 7}, "replicas": r})
        code, out = self.run_doc(doc, op="variation-bootstrap")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["bootstrap"]["used"], 1199)
        self.assertEqual(ledger(out)["replicas-defined"]["action"], "warned")
        doc = results_doc([dict(p, mc_sigma=0.01 * (k + 1)) for k, p in enumerate(pts)], mc="changes-with-cut",
                          bootstrap={"scheme": {"scope": "single-analysis", "seed": 7}, "replicas": r})
        code, out = self.run_doc(doc, op="variation-bootstrap")
        self.assertEqual(code, 3, out)
        self.assertIn("mc-replicas-missing", out["incomplete_reasons"])


class ReviewR1(Base):
    """Regression tests of the step-8 review r1 findings C1-C3 and N3."""

    def mc_doc(self, mc_reps, data_reps=None):
        pts = [dict(p, mc_sigma=0.01 * (k + 1)) for k, p in enumerate(scan()[:2])]
        rng = np.random.default_rng(9)
        nom = rng.normal(1.0, 0.05, 1200)
        reps = data_reps or {"nom": nom.tolist(), "t1": (nom + 0.01 + rng.normal(0, 0.03, 1200)).tolist()}
        return results_doc(pts, mc="changes-with-cut",
                           bootstrap={"scheme": {"scope": "single-analysis", "seed": 7}, "replicas": reps,
                                      "mc_replicas": mc_reps})

    def mc_reps(self):
        rng = np.random.default_rng(10)
        base = rng.normal(0, 1, 1200)
        return {"nom": (1.0 + 0.01 * base).tolist(), "t1": (1.01 + 0.01 * base + 0.015 * rng.normal(size=1200)).tolist()}

    def test_c1_undefined_simulation_replicas_are_counted_and_warned(self):
        mc = self.mc_reps()
        code, ok = self.run_doc(self.mc_doc(mc), op="variation-bootstrap")
        self.assertEqual(code, 0, ok)
        self.assertEqual(ledger(ok)["replicas-defined"]["result"], "pass")
        mc["t1"][3] = None
        code, out = self.run_doc(self.mc_doc(mc), op="variation-bootstrap")
        self.assertEqual(code, 0, out)
        item = ledger(out)["replicas-defined"]
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertEqual(out["bootstrap"]["dropped_undefined"], {"data": 0, "simulation": 1})
        self.assertEqual(out["bootstrap"]["used_simulation"], 1199)

    def test_c2_replicas_of_a_correction_factor_are_rejected(self):
        rng = np.random.default_rng(11)
        eff = {"nom": rng.normal(0.8, 0.004, 1200).tolist(), "t1": rng.normal(0.6, 0.005, 1200).tolist()}
        code, out = self.run_doc(self.mc_doc(eff), op="variation-bootstrap")
        self.assertEqual(code, 2, out)
        self.assertIn("replicas-are-results", out["error"])
        self.assertIn("RESULT", out["error"])

    def test_c3_level_override_outside_the_unit_interval_is_rejected(self):
        for level in (-1.0, 0.0, 1.0, 1.5):
            opts = self.write(f"lvl{level}.json", {"overrides": [{"condition": "shift-consistent-with-statistics",
                                                                "value": level, "justification": "test"}]})
            code, out = self.run_doc(results_doc(scan()), "--applicability", opts)
            self.assertEqual(code, 2, (level, out))
            self.assertIn("(0, 1)", out["error"])

    def test_n3_declared_disjoint_children_are_labelled_disjoint(self):
        names = ["sel", "a", "b"]
        steps = [{"name": "sel", "kind": "initial", "parent": None, "definition": "all", "children": "disjoint"},
                 {"name": "a", "kind": "region", "parent": "sel", "definition": "a"},
                 {"name": "b", "kind": "region", "parent": "sel", "definition": "b"}]
        samples = []
        for name, kind, counts in (("data", "data", (3000, 1400, 1300)), ("sim", "mc", (6000, 2800, 2700))):
            smp = {"name": name, "kind": kind, "status_label": "synthetic", "weights": "unit",
                   "yields": {n: {"n": c, "sumw": float(c), "sumw2": float(c)} for n, c in zip(names, counts)}}
            if kind == "mc":
                smp.update(generator="synthetic", normalization={"applied": False})
            samples.append(smp)
        doc = {"schema": "cutflow/1", "cutflow_id": "disjoint_test", "required_extensions": [], "steps": steps,
               "samples": samples}
        code, out = cli("variation", "--cutflow", self.write("dj.json", doc), "--sample", "data", "--mc-sample", "sim",
                        "--nominal", "a", "--varied", "b")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["tests"][0]["relation"], "disjoint")
        self.assertEqual(out["tests"][0]["method"], "independent-difference")


class ReviewR2(Base):
    """Regression tests of the focused review r2 findings C6 and N12."""

    def test_c6_few_replicas_skip_the_centring_check(self):
        pts = scan()[:2]
        # three legitimate replicas far from the values in replica-SD units (a tiny spread): not a rejection
        reps = {"nom": [1.30, 1.31, 1.29], "t1": [1.32, 1.33, 1.30]}
        doc = results_doc(pts, bootstrap={"scheme": {"scope": "single-analysis", "seed": 7}, "replicas": reps})
        code, out = self.run_doc(doc, op="variation-bootstrap")
        self.assertEqual(code, 0, out)
        led = ledger(out)
        self.assertEqual(led["replicas-centring-checkable"]["action"], "warned")
        self.assertEqual(led["replicas-are-results"]["result"], "not-checked")
        # the same offsets with 20 replicas are rejected
        rng = np.random.default_rng(4)
        reps = {"nom": (1.30 + 0.01 * rng.normal(size=20)).tolist(), "t1": (1.32 + 0.01 * rng.normal(size=20)).tolist()}
        doc = results_doc(pts, bootstrap={"scheme": {"scope": "single-analysis", "seed": 7}, "replicas": reps})
        code, out = self.run_doc(doc, op="variation-bootstrap")
        self.assertEqual(code, 2, out)
        self.assertIn("(replica counts {'data': 20})", out["error"])

    def test_n12_level_guard_applies_before_a_route(self):
        pts = scan()[:2]
        pts[1]["sigma"] = 0.045   # routes, and without replicas the run would end incomplete
        opts = self.write("lvl_route.json", {"overrides": [{"condition": "shift-consistent-with-statistics",
                                                            "value": 1.5, "justification": "test"}]})
        code, out = self.run_doc(results_doc(pts), "--applicability", opts)
        self.assertEqual(code, 2, out)


class ReviewR3(Base):
    """Regression tests of the focused review r3 findings C7, N16 and N17."""

    def doc(self, n_mc):
        pts = [dict(p, mc_sigma=0.01 * (k + 1)) for k, p in enumerate(scan()[:2])]
        rng = np.random.default_rng(21)
        eff = {"nom": rng.normal(0.8, 0.004, 1000).tolist(), "t1": rng.normal(0.6, 0.005, 1000).tolist()}
        mc = {"nom": (1.0 + 0.01 * rng.normal(size=n_mc)).tolist(), "t1": (1.01 + 0.01 * rng.normal(size=n_mc)).tolist()}
        return results_doc(pts, mc="changes-with-cut", bootstrap={"scheme": {"scope": "single-analysis", "seed": 7},
                                                                  "replicas": eff, "mc_replicas": mc})

    def test_c7_short_simulation_set_does_not_skip_the_data_check(self):
        for n_mc in (5, 9):
            code, out = self.run_doc(self.doc(n_mc), op="variation-bootstrap")
            self.assertEqual(code, 2, (n_mc, out))
            self.assertIn("replicas-are-results", out["error"])

    def test_c7_only_the_short_part_is_not_checked(self):
        pts = [dict(p, mc_sigma=0.01 * (k + 1)) for k, p in enumerate(scan()[:2])]
        rng = np.random.default_rng(22)
        nom = rng.normal(1.0, 0.05, 1000)
        reps = {"nom": nom.tolist(), "t1": (nom + 0.01 + rng.normal(0, 0.03, 1000)).tolist()}
        mc = {"nom": [1.0, 1.01, 0.99, 1.0, 1.02], "t1": [1.01, 1.0, 1.02, 1.01, 1.0]}
        doc = results_doc(pts, mc="changes-with-cut", bootstrap={"scheme": {"scope": "single-analysis", "seed": 7},
                                                                 "replicas": reps, "mc_replicas": mc})
        code, out = self.run_doc(doc, op="variation-bootstrap")
        self.assertEqual(code, 0, out)
        led = ledger(out)
        self.assertEqual(out["bootstrap"]["centring_not_checked"], ["simulation"])
        self.assertIn("['simulation']", led["replicas-centring-checkable"]["note"])
        self.assertEqual(led["replicas-are-results"]["result"], "pass")
        # N16: the short simulation set is warned by bootstrap-replicates too
        self.assertEqual(led["bootstrap-replicates"]["action"], "warned")
        self.assertIn("'simulation': 5", led["bootstrap-replicates"]["note"])

    def test_n17_negative_replica_count_override_is_rejected(self):
        opts = self.write("neg.json", {"overrides": [{"condition": "replicas-centring-checkable", "value": -1,
                                                      "justification": "test"}]})
        code, out = self.run_doc(self.doc(20), "--applicability", opts, op="variation-bootstrap")
        self.assertEqual(code, 2, out)
        self.assertIn("must not be negative", out["error"])


class Metamorphic(Base):
    """Section 7.3: transformations with a known effect on the output."""

    def test_scale_and_translation_invariance(self):
        pts = scan(values=(1.0, 1.04, 1.03, 1.09))
        code, ref = self.run_doc(results_doc(pts))
        k, shift, dc = 7.5, -3.0, 10.0
        moved = [dict(p, value=k * p["value"] + shift, sigma=k * p["sigma"], cut=p["cut"] + dc) for p in pts]
        code, out = self.run_doc(results_doc(moved))
        for a, b in zip(ref["tests"], out["tests"]):
            self.assertAlmostEqual(a["z"], b["z"], places=10)
            self.assertAlmostEqual(a["p_value"], b["p_value"], places=10)
        self.assertAlmostEqual(ref["trend"]["z"], out["trend"]["z"], places=9)
        self.assertAlmostEqual(out["trend"]["slope"], k * ref["trend"]["slope"], places=9)

    def test_reordering_variations_and_swapping_roles(self):
        pts = scan(values=(1.0, 1.04, 1.03, 1.09))
        code, ref = self.run_doc(results_doc(pts))
        code, out = self.run_doc(results_doc([pts[0], pts[3], pts[1], pts[2]]))
        a = {r["variation"]: r["p_value"] for r in ref["tests"]}
        b = {r["variation"]: r["p_value"] for r in out["tests"]}
        self.assertEqual(a.keys(), b.keys())
        for name in a:
            self.assertAlmostEqual(a[name], b[name], places=12)
        self.assertAlmostEqual(ref["trend"]["p_value"], out["trend"]["p_value"], places=10)
        # nominal and variation swapped: the shift changes sign, its error and p-value do not
        code, sw = self.run_doc(results_doc([pts[1], pts[0]]))
        code, st = self.run_doc(results_doc(pts[:2]))
        self.assertAlmostEqual(sw["tests"][0]["shift"], -st["tests"][0]["shift"], places=14)
        self.assertAlmostEqual(sw["tests"][0]["sigma_diff"], st["tests"][0]["sigma_diff"], places=14)
        self.assertAlmostEqual(sw["tests"][0]["p_value"], st["tests"][0]["p_value"], places=14)


class ArtifactPropagation(Base):
    """Part 4 of section 7.1: the ledger and the status reach result_artifact.py and the publication gate."""

    def build(self, out):
        from types import SimpleNamespace
        ra = load(PLUGIN / "skills" / "hep-statistics" / "scripts" / "result_artifact.py", "result_artifact_sel5")
        a = SimpleNamespace(paradigm="likelihood-only", construction=None, test_statistic=None,
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["synthetic"], backend=None, poi=["shift"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id="sel5", objective="SEL-5",
                            created="2026-12-12")
        art = ra.build(out, a, None)
        from contracts.validate import publication_gate, validate_artifact
        rep = validate_artifact(art)
        self.assertFalse([f for f in rep.findings if f.severity == "error"], [f.message for f in rep.findings])
        return art, publication_gate(art)

    def test_significant_shift_and_route_reach_the_gate(self):
        code, out = self.run_doc(results_doc(scan(values=(1.0, 1.06, 1.12, 1.2))))
        art, gate = self.build(out)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        summary = {(i["name"], i["result"], i["action"]) for i in gate["ledger_summary"]}
        self.assertIn(("shift-consistent-with-statistics", "fail", "warned"), summary)
        pts = scan()[:2]
        pts[1]["sigma"] = 0.045
        code, out = self.run_doc(results_doc(pts))
        art, gate = self.build(out)
        summary = {(i["name"], i["result"], i["action"]) for i in gate["ledger_summary"]}
        self.assertIn(("subset-error-larger", "fail", "method-switched"), summary)


@unittest.skipIf(np is None, "NumPy and SciPy needed")
class StudyScript(unittest.TestCase):
    """The study script at small N on development seeds 31 and 32 (outside the study stream): output keys are
    additive, the run is deterministic, and two partial runs merge to the one-run result. No criterion is judged."""

    def test_small_runs_merge(self):
        if not STUDY.is_file():
            self.skipTest("study script not present")
        study = load(STUDY, "sel5_study_under_test")
        prereg = json.loads(PREREG.read_text())
        for seed in (31, 32):
            dev = dict(prereg, seed=seed)
            whole = study.run(dev, 0, 6)
            parts = [study.run(dev, 0, 2), study.run(dev, 2, 6)]
            merged = {k: parts[0][k] + parts[1][k] for k in whole}
            self.assertEqual(set(parts[0]), set(whole))
            for k in whole:
                self.assertAlmostEqual(merged[k], whole[k], places=9, msg=k)
            self.assertEqual(whole, study.run(dev, 0, 6))
            self.assertEqual(whole["toys"], 6)
            bad = [k for k in whole if any(w in k for w in ("seed", "mean", "median"))]
            self.assertFalse(bad)


if __name__ == "__main__":
    unittest.main()

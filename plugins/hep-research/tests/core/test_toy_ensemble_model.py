"""toy_ensemble.run_model: toys of any model-spec/1 model (hep-statistics R2; design R1a-design.md section 9).

Four-part set (plan section 7.1):
- oracles: the rng_factory streams (default random.Random, unchanged for every existing caller; numpy-pcg64 =
  numpy.random.default_rng(toy_seed(seed, i))); coverage of the exact classical Poisson upper limit through
  run_model on the builtin binned-poisson model agrees with its exact value (sum over counts);
- coverage, bit-identical with the existing tools at the same seed and EnsembleSpec (R2 acceptance, fast tier at
  small toy counts; the committed 20,000-toy coverage grid is reproduced in the slow tier: the same covered counts,
  the interval endpoints at the benchmark's own tolerance): the coverage-grid
  benchmark's asymptotic profile limit (counting-on-off), shape-limit's q-tilde test (likelihood-limits-shape, all
  four ensembles) and the modulation-series closure (modulation-series, numpy-pcg64); the template-fit generator is
  bb-toys' own draw;
- negative benchmarks: a model without a generator or the kind, a declared ensemble or generator.rng that
  contradicts the request, an object that is not a ModelSpec, a bad rng_factory, merging toys of two models;
- label and ledger propagation: the ensemble kind and the model record travel with the result and through merge();
  the Toy records give R6b's ensemble-consistency signature (applicability.ensemble_kinds) the requested kind; the
  model-spec ledger items reach a statistical-result through result_artifact.py and the publication gate holds the
  non-optional ones (R1b's deferred part-4 test); the ledgers of the two operations' own applicability conditions
  (model_spec check, toy_ensemble run-model; FIX-R1B-R2-APPLICABILITY) reach the gate the same way.
Metamorphic / property: any partition of a run_model study merges to the single run (Hypothesis when installed,
a fixed set of partitions otherwise). The independent-seed agreement of the R2 acceptance is a batch study
(docs/dev/hep-statistics-plan/studies/R2/). All inputs SYNTHETIC.
"""
import copy
import importlib
import math
import os
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
# One BLAS/OpenMP thread, set before NumPy loads (fast tier on 1 CPU; the study script pins the same for its runs).
# A caller's explicit setting is kept; when NumPy is already loaded in this process the setting has no effect.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import model_adapters  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats import template_fit as tf  # noqa: E402
from core.stats import toy_ensemble as te  # noqa: E402
from core.stats.poisson_diagnostics import upper_limit  # noqa: E402

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None
try:
    from hypothesis import given, settings
    from hypothesis import strategies as st
except ImportError:  # pragma: no cover
    given = None

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
GRID_DIR = ROOT / "examples" / "stats-benchmarks" / "coverage-grid"
Q_95 = 1.6448536269514722 ** 2          # asymptotic one-sided 95% threshold of q-tilde
SHAPE_DOC = {"bins": [{"n": 4, "b": 3.0, "s": 1.0}, {"n": 2, "b": 1.5, "s": 0.8}],
             "nuisances": [{"name": "bkg", "kind": "background_norm", "sigma": 0.1}]}
TEMPLATES = {"data": [40, 60, 45, 30, 20], "templates": {"sig": [5, 20, 30, 20, 5], "bkg": [40, 30, 20, 15, 10]}}


def grid_module():
    sys.path.insert(0, str(GRID_DIR))
    return importlib.import_module("run")


def counting_doc(sig):
    return {"schema": "model-spec/1", "metadata": {"provenance": {"sigma_b": sig}},
            "nll": {"family": "binned-poisson", "implementation": {"kind": "adapter", "ref": "counting-on-off"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln n!", "ln(sigma_b sqrt(2 pi))"]}}


def single_bin(n=3, b=1.0, ensemble=None):
    doc = {"poi": "mu",
           "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
           "samples": [{"name": "s", "channel": "c", "yields": [1.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                       {"name": "b", "channel": "c", "yields": [b], "modifiers": []}],
           "constraints": []}
    if ensemble:
        doc["ensemble"] = ensemble
    return doc


def card_with_nuisance():
    return {"poi": "mu",
            "channels": [{"name": "c", "role": "signal-region", "observed": [12, 8]}],
            "samples": [{"name": "s", "channel": "c", "yields": [3.0, 5.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": [9.0, 4.0],
                         "modifiers": [{"type": "constrained-normalization", "parameter": "nb", "hi": 1.1, "lo": 0.9}]}],
            "constraints": [{"parameter": "nb", "kind": "auxiliary-measurement", "aux_id": "nb-aux", "form": "gaussian"}]}


def template_card(bb=True):
    """template_fit's input TEMPLATES as a card: yields = counts / MC events, mc_counts the raw counts."""
    names = list(TEMPLATES["templates"])
    mc = {k: float(sum(v)) for k, v in TEMPLATES["templates"].items()}
    doc = {"poi": "sig", "channels": [{"name": "c", "role": "signal-region", "observed": TEMPLATES["data"]}],
           "samples": [{"name": k, "channel": "c", "yields": [v / mc[k] for v in TEMPLATES["templates"][k]],
                        "modifiers": [{"type": "poi" if k == "sig" else "free-normalization", "parameter": k}]}
                       for k in names],
           "constraints": [],
           "nll": {"family": "binned-poisson-bb" if bb else "binned-poisson",
                   "implementation": {"kind": "adapter", "ref": "template-fit"}, "constants": "theta-free-dropped"}}
    blocks = {"mc_counts": [float(v) for k in names for v in TEMPLATES["templates"][k]]}
    return doc, blocks


def exact_classical_coverage(s, b, cl=0.95):
    def pmf(n, mu):
        return math.exp(-mu + n * math.log(mu) - math.lgamma(n + 1))
    tot, n = 0.0, 0
    while True:
        p = pmf(n, s + b)
        ul = upper_limit(n, b, cl)["upper_limit_on_signal"]
        if ul is not None and ul >= s:
            tot += p
        if n > s + b + 60:
            return tot
        n += 1


class RngFactory(unittest.TestCase):
    def test_default_is_random_random(self):
        spec = te.EnsembleSpec("plug-in", 21, 15)
        gen = lambda rng, i: rng.random()  # noqa: E731
        a = te.run(spec, gen, lambda d, i: d)
        b = te.run(spec, gen, lambda d, i: d, rng_factory=random.Random)
        c = te.run(spec, gen, lambda d, i: d, rng_factory="python-random")
        self.assertEqual(a["rows"], b["rows"])
        self.assertEqual(a["rows"], c["rows"])
        self.assertEqual([r[2] for r in a["rows"]], [random.Random(te.toy_seed(21, i)).random() for i in range(15)])

    @unittest.skipIf(np is None, "needs NumPy")
    def test_numpy_default_rng_stream(self):
        spec = te.EnsembleSpec("plug-in", 4, 6)
        res = te.run(spec, lambda rng, i: float(rng.standard_normal()), lambda d, i: d, rng_factory="numpy-pcg64")
        want = [float(np.random.default_rng(te.toy_seed(4, i)).standard_normal()) for i in range(6)]
        self.assertEqual([r[2] for r in res["rows"]], want)

    def test_bad_factories(self):
        spec = te.EnsembleSpec("plug-in", 1, 2)
        with self.assertRaises(te.EnsembleError):
            te.run(spec, lambda rng, i: 0, lambda d, i: d, rng_factory="mersenne")
        with self.assertRaises(te.EnsembleError):
            te.run(spec, lambda rng, i: 0, lambda d, i: d, rng_factory=3)


class Oracle(unittest.TestCase):
    def test_exact_classical_coverage_through_run_model(self):
        """The 95% classical upper limit at s = 3, b = 1: toy coverage through run_model on the builtin binned-poisson
        model lies in the 99.9% exact interval around the exact coverage (sum over counts)."""
        s, b = 3.0, 1.0
        model = ms.from_document(single_bin(b=b))
        res = te.run_model(te.EnsembleSpec("plug-in", 2026, 4000), model, [s],
                           lambda toy, i: upper_limit(int(toy.main[0]), b, 0.95)["upper_limit_on_signal"] or -1.0)
        cov = te.coverage(res, lambda ul: ul >= s, 0.95, interval_cl=0.999)
        lo, hi = cov["headline"]["interval"]
        exact = exact_classical_coverage(s, b)
        self.assertLessEqual(lo, exact)
        self.assertGreaterEqual(hi, exact)
        self.assertEqual(cov["ensemble"], "plug-in")
        self.assertEqual(res["model"]["implementation"], {"kind": "builtin", "ref": "binned-poisson"})
        self.assertEqual(res["model"]["theta"], {"mu": 3.0})
        self.assertEqual(res["model"]["data_sha256"], model.data_sha256())


class BitIdentical(unittest.TestCase):
    """R2 acceptance, first clause: same seed and EnsembleSpec give the tools' coverage exactly (fast tier)."""

    def test_counting_on_off_is_the_coverage_grid(self):
        grid = grid_module()
        toys, seed = 300, 20261012
        ref = grid.profile_coverage(toys, seed)
        for k, (s, b, sig) in enumerate(grid.PROFILE_POINTS):
            m = ms.from_document(counting_doc(sig), dataset={"observed": [0], "aux": [b]})
            res = te.run_model(te.EnsembleSpec("plug-in", seed + k, toys), m, [s, b],
                               lambda toy, i, sig=sig: grid.asymptotic_profile_limit(toy.main, toy.aux[0], sig))
            cov = te.coverage(res, lambda ul, s=s: ul >= s, grid.CL)
            gate = te.coverage_gate(cov, grid.GATE["max_deficit"], len(grid.PROFILE_POINTS), grid.GATE["gate_cl"])
            self.assertEqual(cov["headline"]["value"], ref[k]["coverage"])
            self.assertEqual(cov["headline"]["interval"], ref[k]["interval_95"])
            self.assertEqual(cov["outcomes"], ref[k]["outcomes"])
            self.assertEqual(gate, ref[k]["gate"])

    def test_shape_limit_q_tilde_in_every_ensemble(self):
        spec_model = model_adapters.shape_spec(SHAPE_DOC)
        tool = spec_model._binding.notes["model"]
        tool_ref = ll._ShapeModel(*ll._load_shape(SHAPE_DOC))
        for kind in te.ENSEMBLES:
            ens = te.EnsembleSpec(kind, 17, 120)
            ref = te.run(ens, ll.shape_toy_generator(tool_ref, tool_ref.aux_obs(), 1.0, kind,
                                                     [0.0] if kind == "plug-in" else None),
                         ll.shape_q_evaluator(tool_ref, 1.0))
            ev = ll.shape_q_evaluator(tool, 1.0)
            got = te.run_model(ens, spec_model, [1.0, 0.0], lambda toy, i: ev((list(toy.main), list(toy.aux)), i))
            self.assertEqual([r[:2] for r in got["rows"]], [r[:2] for r in ref["rows"]])
            self.assertEqual([r[2] for r in got["rows"]], [r[2] for r in ref["rows"]])
            covered = lambda q: q <= Q_95  # noqa: E731
            self.assertEqual(te.coverage(got, covered, 0.95), te.coverage(ref, covered, 0.95))

    @unittest.skipIf(np is None, "needs NumPy and SciPy")
    def test_modulation_series_is_the_closure(self):
        from tests.skills.hep_statistics import test_modulation_series_fit as msf
        tool = msf.tool
        cfg, truth = msf.base_config(4)
        cfg, params = msf.with_truth_values(cfg, truth)
        cfg["status"] = "synthetic"
        start = cfg.pop("start")
        cfg["series"][0]["measurement"]["status"] = ["synthetic"]
        cfg["closure"] = {"truth": {k: v for k, v in params.items() if not k.startswith("p_time")},
                          "tau_corr_days": 27.0, "n": 5, "seed": 5, "first": 0, "start": start}
        ref = tool.run_closure(copy.deepcopy(cfg), msf.PLUGIN)["closure"]
        model = tool.closure_model_spec(copy.deepcopy(cfg), msf.PLUGIN)
        stp = model._binding.notes["closure"]
        theta = [stp["truth"][n] for n in model.names]
        self.assertEqual(model.nll(theta), 0.0)       # the records hold the truth prediction
        res = te.run_model(te.EnsembleSpec("unconditional-prior", 5, 5), model, theta,
                           lambda toy, i: (toy.theta_gen, tool.closure_fit(stp["model"], stp["tau"], toy.main,
                                                                          stp["weights"], stp["start"])))
        self.assertEqual(res["model"]["rng"], "numpy-pcg64")
        nu = [model.names.index(n) for n in stp["model"].nuisance_names]
        for row, (i, outcome, (th_gen, fit)) in zip(ref["toys"], res["rows"]):
            self.assertEqual(outcome, "ok")
            self.assertEqual(row["index"], i)
            self.assertEqual([th_gen[j] for j in nu], row["b_true"])
            self.assertEqual(fit["x"], row["x"])
            self.assertEqual(fit["sigma"], row["sigma"])
        k = ref["parameters"].index("phi_br2426_gv")
        tr = ref["truth"]["phi_br2426_gv"]
        cov_ref = sum(abs(t["x"][k] - tr) <= t["sigma"][k] for t in ref["toys"])
        cov_new = te.coverage(res, lambda v: abs(v[1]["x"][k] - tr) <= v[1]["sigma"][k], 0.6827)
        self.assertEqual(cov_new["covered"], cov_ref)
        with self.assertRaises(te.EnsembleError):
            te.run_model(te.EnsembleSpec("plug-in", 5, 2), model, theta, lambda toy, i: 0)
        moved = list(theta)                              # a nonzero nuisance would be silently replaced: refused
        moved[nu[0]] = 0.5
        with self.assertRaisesRegex(ms.ModelSpecError, "draws the nuisances from their prior"):
            te.run_model(te.EnsembleSpec("unconditional-prior", 5, 2), model, moved, lambda toy, i: 0)

    def test_template_fit_generator_is_bb_toys_draw(self):
        doc, blocks = template_card()
        model = ms.from_document(doc, dataset=blocks)
        y = [60.0, 120.0]
        mc = [float(sum(v)) for v in TEMPLATES["templates"].values()]
        p = [[c / t for c in v] for v, t in zip(TEMPLATES["templates"].values(), mc)]
        res = te.run_model(te.EnsembleSpec("plug-in", 3, 25), model, y, lambda toy, i: toy)
        for i, _, toy in res["rows"]:
            mt, dt = tf.bb_toy_draw(random.Random(te.toy_seed(3, i)), mc, p, y)
            self.assertEqual(toy.main["observed"], [float(v) for v in dt])
            self.assertEqual(toy.main["mc_counts"], [float(v) for row in mt for v in row])
            self.assertEqual(toy.theta_gen, (60.0, 120.0))
            self.assertTrue(math.isfinite(model.nll(y, dataset=toy.main)))
        naive = ms.from_document(template_card(bb=False)[0])
        toy = naive.toy_generator("plug-in", [1.0, 1.0])(random.Random(1), 0)
        self.assertEqual(set(toy.main), {"observed"})       # exact templates: only the data are drawn
        with self.assertRaises(te.EnsembleError):
            model.toy_generator("conditional-fixed-aux", y)

    @unittest.skipUnless(SLOW, "slow (about 30 s, the committed 20,000-toy coverage grid): set HEP_SLOW_TESTS=1")
    @unittest.skipUnless((GRID_DIR / "output" / "results.json").is_file(), "no committed output in this copy")
    def test_committed_coverage_grid_reproduced_through_run_model(self):
        import json
        grid = grid_module()
        ref = json.loads((GRID_DIR / "output" / "results.json").read_text())
        toys, seed = ref["toys"], ref["seed"]
        for k, row in enumerate(ref["asymptotic_profile"]):
            s, b, sig = row["s"], row["b"], row["sigma_b"]
            m = ms.from_document(counting_doc(sig), dataset={"observed": [0], "aux": [b]})
            res = te.run_model(te.EnsembleSpec("plug-in", seed + k, toys), m, [s, b],
                               lambda toy, i, sig=sig: grid.asymptotic_profile_limit(toy.main, toy.aux[0], sig))
            cov = te.coverage(res, lambda ul, s=s: ul >= s, grid.CL)
            self.assertEqual(cov["headline"]["value"], row["coverage"])     # the same covered count of the same toys
            self.assertEqual(cov["outcomes"], row["outcomes"])
            # the Clopper-Pearson endpoints are recomputed from the same counts; the committed file predates the current
            # tail_estimation code by a last-digit change, so they are compared at the benchmark's own tolerance
            for a, c in zip(cov["headline"]["interval"], row["interval_95"]):
                self.assertTrue(math.isclose(a, c, rel_tol=1e-9, abs_tol=1e-12), (k, a, c))


class KeptBehaviour(unittest.TestCase):
    """R2 correctness conditions: failure accounting, exact intervals, ensemble declaration, partition and merge."""

    def test_partitions_merge_with_the_model_record(self):
        m = ms.from_document(card_with_nuisance())
        ev = lambda toy, i: sum(toy.main)  # noqa: E731
        single = te.run_model(te.EnsembleSpec("conditional-fluctuated-aux", 8, 30), m, [1.0, 0.0], ev)
        parts = [te.run_model(te.EnsembleSpec("conditional-fluctuated-aux", 8, 30, task_id=t, n_tasks=4), m, [1.0, 0.0], ev)
                 for t in range(4)]
        merged = te.merge(parts)
        self.assertEqual(merged["rows"], single["rows"])
        self.assertEqual(merged["model"], single["model"])
        other = te.run_model(te.EnsembleSpec("conditional-fluctuated-aux", 8, 30, task_id=3, n_tasks=4), m, [2.0, 0.0], ev)
        with self.assertRaises(te.EnsembleError):
            te.merge(parts[:3] + [other])                     # another parameter point: another model record
        plain = te.run(te.EnsembleSpec("plug-in", 1, 4), lambda rng, i: 0, lambda d, i: d)
        self.assertNotIn("model", te.merge([plain]))         # results of run() merge as before

    def test_failures_are_counted_and_the_policy_picks_the_headline(self):
        m = ms.from_document(single_bin(b=1.0))

        def ev(toy, i):
            if i % 10 == 3:
                raise te.ToyFailure("fit_failed")
            if i % 31 == 5:
                raise ValueError("unclassified")
            return upper_limit(int(toy.main[0]), 1.0, 0.95)["upper_limit_on_signal"] or -1.0
        for policy in te.FAILURE_POLICIES:
            res = te.run_model(te.EnsembleSpec("plug-in", 9, 400, failure_policy=policy), m, [3.0], ev)
            self.assertEqual(sum(res["outcomes"].values()), 400)
            self.assertEqual(res["outcomes"]["fit_failed"], 40)
            self.assertEqual(res["outcomes"]["error"], sum(1 for i in range(400) if i % 31 == 5 and i % 10 != 3))
            cov = te.coverage(res, lambda ul: ul >= 3.0, 0.95)
            if policy == "count-as-noncovering":
                self.assertEqual(cov["headline"], cov["failures_as_noncovering"])
            elif policy == "count-as-covering":
                self.assertEqual(cov["headline"], cov["failures_as_covering"])
            else:
                self.assertIn("bounds", cov["headline"])
            self.assertLessEqual(cov["failures_as_noncovering"]["value"], cov["conditional_on_success"]["value"])


class Refusals(unittest.TestCase):
    def test_no_generator_or_kind(self):
        opaque = ms.from_callable(lambda th: th[0] ** 2, [{"name": "x", "role": "poi", "init": 0.0}])
        with self.assertRaises(te.EnsembleError):
            te.run_model(te.EnsembleSpec("plug-in", 1, 3), opaque, [0.0], lambda toy, i: 0)
        m = ms.from_document(counting_doc(0.3), dataset={"observed": [4], "aux": [3.0]})
        with self.assertRaises(te.EnsembleError):
            te.run_model(te.EnsembleSpec("conditional-fixed-aux", 1, 3), m, [1.0, 3.0], lambda toy, i: 0)

    def test_declared_ensemble_and_rng_must_match(self):
        m = ms.from_document(single_bin(ensemble="plug-in"))
        te.run_model(te.EnsembleSpec("plug-in", 1, 2), m, [1.0], lambda toy, i: 0)
        with self.assertRaises(te.EnsembleError):
            te.run_model(te.EnsembleSpec("unconditional-prior", 1, 2), m, [1.0], lambda toy, i: 0)
        doc = dict(counting_doc(0.3), generator={"provides": True, "rng": "numpy-pcg64"})
        m = ms.from_document(doc, dataset={"observed": [4], "aux": [3.0]})
        with self.assertRaises(te.EnsembleError):
            te.run_model(te.EnsembleSpec("plug-in", 1, 2), m, [1.0, 3.0], lambda toy, i: 0)

    def test_not_a_model_spec(self):
        with self.assertRaises(te.EnsembleError):
            te.run_model(te.EnsembleSpec("plug-in", 1, 2), lambda rng, i: 0, [1.0], lambda toy, i: 0)


class LabelsAndSignature(unittest.TestCase):
    def test_toys_carry_the_requested_ensemble_signature(self):
        """The Toy records run_model passes on give R6b's ensemble-consistency check (applicability.ensemble_kinds)
        a signature that contains the requested kind, and only it where the signature is unique."""
        from core.stats import applicability as ap
        m = ms.from_document(card_with_nuisance())
        for kind in te.ENSEMBLES:
            res = te.run_model(te.EnsembleSpec(kind, 12, 30), m, [1.0, 0.0], lambda toy, i: toy)
            toys = [v for _, o, v in res["rows"] if o == "ok"]
            cond = list(toys[0].theta_gen) if kind.startswith("conditional") else None
            kinds = ap.ensemble_kinds([t.aux for t in toys], [t.theta_gen for t in toys], cond)
            self.assertIn(kind, kinds)
            if kind != "plug-in":
                self.assertEqual(kinds, {kind})
            self.assertEqual(te.coverage(res, lambda v: True, 0.95)["ensemble"], kind)
            self.assertEqual(res["ensemble"]["kind"], kind)


class ModelSpecLedgerPropagation(unittest.TestCase):
    """R1b's deferred four-part test, part 4 (R1b record, Deferred metamorphic tests; assigned to R2): the model-spec
    ledger items (ModelSpec.ledger_items) reach a statistical-result unchanged through result_artifact.py (R6b's
    extension.assumption_ledger), validate, and the publication gate holds exactly the non-optional ones."""

    def build(self, items):
        from types import SimpleNamespace
        from unittest import mock

        from contracts import identity
        from tests.core.test_applicability_tools import load_script
        ra = load_script("result_artifact")
        # versions.plugin_release is the checkout's code identity: computing it hashes every plugin file (minutes on a
        # shared filesystem) and it plays no part in the ledger path tested here; tests/contracts/
        # test_identity_and_versions.py covers it. The artifact then carries the unreleased identity.
        a = SimpleNamespace(paradigm="frequentist", construction="asymptotic", test_statistic="q0",
                            coverage_check="not-checked", coverage_method="not studied (R2 ledger probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="r2-ledger",
                            objective="R2", created="2026-12-07")
        cli = {"status": "ok", "label": "[General method]", "upper_limit": 2.0, "cl": 0.95, "assumption_ledger": items}
        with mock.patch.object(ra, "plugin_release", lambda: dict(identity.UNKNOWN)):
            return ra.build(cli, a, None)

    def test_items_reach_the_result_and_the_gate(self):
        import json
        from contracts.validate import publication_gate, validate_artifact
        opaque = ms.from_callable(lambda th: th[0] ** 2, [{"name": "x", "role": "poi", "init": 0.0}])
        for cross in (False, True):
            items = opaque.ledger_items(reports_cross_dataset_statistic=cross)
            self.assertTrue(all(i["source"] == "model-spec" for i in items))
            art = self.build(items)
            self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                             json.dumps(items, sort_keys=True))
            self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
            g = publication_gate(art)
            self.assertEqual([i["name"] for i in g["ledger_summary"]], [i["name"] for i in items])
            blocking = [i for i in items if not i["optional"]]
            self.assertEqual(len(blocking), 2 if cross else 1)    # data hash; plus constant terms for a GoF-type statistic
            self.assertEqual(sum(r["code"] == "gate.ledger_not_checked" for r in g["reasons"]), len(blocking))
        bound = ms.from_document(single_bin())                    # a declared builtin with exposed data: nothing blocks
        g = publication_gate(self.build(bound.ledger_items()))
        self.assertNotIn("gate.ledger_not_checked", {r["code"] for r in g["reasons"]})


    def test_harness_and_check_ledgers_reach_the_result_and_the_gate(self):
        """FIX-R1B-R2-APPLICABILITY: the ledgers of the two operations' own applicability conditions (model_spec check,
        toy_ensemble run-model) reach a statistical-result unchanged through result_artifact.py and validate; the
        publication gate lists the warned items without holding on them and holds a failed ensemble-consistency."""
        import json
        from contracts.validate import publication_gate, validate_artifact
        from tests.core.test_model_spec_applicability import liar

        def ev(toy, i):
            if i % 25 == 0:
                raise te.ToyFailure("fit_failed")
            return 0
        good = te.run_model(te.EnsembleSpec("plug-in", 3, 50), ms.from_document(card_with_nuisance()), [1.0, 0.0], ev)
        bad = te.run_model(te.EnsembleSpec("conditional-fixed-aux", 3, 20), liar("conditional-fixed-aux", "fluctuated-aux"),
                           [1.0, 0.0], lambda toy, i: 0)
        checked = ms.check_document(single_bin())
        for res, held in ((good, False), (bad, True), (checked, False)):
            items = res["assumption_ledger"]
            self.assertTrue(any(i["source"].startswith(("applicability:model-spec", "shared:")) for i in items))
            art = self.build(items)
            self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                             json.dumps(items, sort_keys=True))
            self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
            g = publication_gate(art)
            summary = {i["name"] for i in g["ledger_summary"]}
            warned = {i["name"] for i in items if i["action"] == "warned"}
            self.assertLessEqual(warned, summary)
            codes = [r["code"] for r in g["reasons"]]
            self.assertEqual("gate.ledger_fail_open" in codes, held, codes)
        self.assertEqual({i["name"] for i in good["assumption_ledger"] if i["action"] == "warned"}, {"toy-failure-rate"})
        self.assertEqual({i["name"] for i in checked["assumption_ledger"] if i["action"] == "warned"},
                         {"data-hash-declared"})


class StudyScript(unittest.TestCase):
    """The R2 independent-seed study (docs/dev/hep-statistics-plan/studies/R2/independent_seeds.py) at small N, one
    comparison per model (fast tier: schema, determinism, two partial runs merge to the one-run counts; 40 toys in
    chunks of 20, the smallest chunk bb-toys accepts; about 11 s on 1 CPU). It never claims the acceptance criterion: that is the preregistered batch
    study."""

    @unittest.skipIf(np is None, "needs NumPy and SciPy (modulation-series)")
    def test_small_runs_merge_and_verdict_schema(self):
        import json
        d = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "R2"
        sys.path.insert(0, str(d))
        study = importlib.import_module("independent_seeds")
        prereg = json.loads((d / "independent_seeds.prereg.json").read_text(encoding="utf-8"))
        self.assertEqual(prereg["m"], len(prereg["comparisons"]))
        self.assertGreaterEqual(prereg["n_toys"], prereg["n_toys_minimum"])
        n, half = 40, 20
        small = dict(prereg, n_toys=n, chunk_size=half,
                     comparisons=[c for c in prereg["comparisons"] if c["id"] in ("c01", "c09", "c13", "c15")])
        a, b = study.run(small, 0, half), study.run(small, half, n)
        both = study.run(small, 0, n)
        self.assertEqual({k: a[k] + b[k] for k in a}, both)
        self.assertEqual(set(both), set(study.all_keys(small)))
        self.assertEqual(study.run(small, n, n + half), dict.fromkeys(study.all_keys(small), 0))   # past n_toys: zeros
        out = study.verdict(small, {"status": "complete", "merged": both})
        self.assertIn(out["verdict"], ("pass", "fail", "insufficient-power", "inconclusive"))
        self.assertEqual(out["verdict"], "insufficient-power" if all(c["agree"] for c in out["comparisons"]) else "fail")
        self.assertTrue(all(c["old"]["n"] + (c["old"]["failed"] if c["id"] == "c15" else 0) == n for c in out["comparisons"]))
        with self.assertRaises(SystemExit):
            study.run(small, 5, 25)                       # off the chunk grid


class PartitionInvariance(unittest.TestCase):
    """Metamorphic: splitting a run_model study into any number of tasks and merging gives the single run."""

    def check(self, n_toys, n_tasks):
        m = ms.from_document(counting_doc(0.5), dataset={"observed": [3], "aux": [2.0]})
        ev = lambda toy, i: (toy.main, toy.aux[0])  # noqa: E731
        single = te.run_model(te.EnsembleSpec("plug-in", 77, n_toys), m, [1.0, 2.0], ev)
        parts = [te.run_model(te.EnsembleSpec("plug-in", 77, n_toys, task_id=t, n_tasks=n_tasks), m, [1.0, 2.0], ev)
                 for t in reversed(range(n_tasks))]
        self.assertEqual(te.merge(parts)["rows"], single["rows"])

    def test_fixed_partitions(self):
        for n_toys, n_tasks in ((1, 1), (7, 3), (20, 20), (31, 4)):
            self.check(n_toys, n_tasks)

    if given is not None:
        @settings(max_examples=25, deadline=None)
        @given(st.integers(min_value=1, max_value=40), st.integers(min_value=1, max_value=40))
        def test_any_partition(self, n_toys, n_tasks):
            self.check(n_toys, min(n_tasks, n_toys))


if __name__ == "__main__":
    unittest.main()

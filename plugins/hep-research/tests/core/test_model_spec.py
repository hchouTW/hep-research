"""Executable layer of model-spec/1, core/stats/model_spec.py (hep-statistics R1b; design R1a-design.md sections 7-8).

Four-part set (plan section 7.1):
- oracles: a single-bin Poisson NLL in closed form, a two-point Gaussian chi2 by hand, the code4 polynomial against
  hi^t and lo^-t at t = +-1 (value, slope, curvature), the model-data/1 hash of a hand-built byte stream;
- coverage: not here (R2 runs coverage through toy_ensemble.run_model);
- negative benchmarks: refusals of a bad document (duplicate names, bounds, an unknown builtin or adapter, a plugin
  without allow_plugin, a data hash that does not match), NaN from an NLL, toys from a model without a generator,
  an unsupported ensemble kind;
- label and ledger propagation: ledger_items of an opaque model (optional flags of the design's table) and of a
  declared builtin; the Toy record (main, aux, theta_gen) through toy_ensemble.run. Propagation of the items into a
  statistical-result needs the R6b ledger: deferred (record R1b, Deferred metamorphic tests).
Property tests (design D9, Hypothesis, skipped without it): the declared properties match the model (extended,
weighted_events, nll_finite_everywhere, symmetries, degenerate_directions, boundary_parameters), and a deliberately
mis-declared copy is caught. Metamorphic: relabeling two identical templates leaves the NLL unchanged.
All inputs SYNTHETIC.
"""
import copy
import hashlib
import json
import math
import random
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from core.stats import model_adapters  # noqa: E402,F401
from core.stats import model_spec as ms  # noqa: E402
from core.stats import toy_ensemble as te  # noqa: E402

try:
    from hypothesis import given, settings
    from hypothesis import strategies as st
except ImportError:  # pragma: no cover
    given = None


def single_bin(n=7, s=3.0, b=2.0):
    return {"poi": "mu", "ensemble": "plug-in",
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "s", "channel": "c", "yields": [s], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": [b], "modifiers": []}],
            "constraints": []}


def two_templates(same=False):
    t1 = [5.0, 3.0, 2.0]
    t2 = list(t1) if same else [1.0, 2.0, 6.0]
    return {"schema": "model-spec/1", "poi": "a", "ensemble": "plug-in",
            "channels": [{"name": "c", "role": "signal-region", "observed": [9, 6, 7]}],
            "samples": [{"name": "s1", "channel": "c", "yields": t1, "modifiers": [{"type": "poi", "parameter": "a"}]},
                        {"name": "s2", "channel": "c", "yields": t2,
                         "modifiers": [{"type": "free-normalization", "parameter": "b"}]}],
            "constraints": [],
            "parameters": [{"name": "a", "role": "poi", "init": 1.0, "lower": 0.0},
                           {"name": "b", "role": "nuisance", "init": 1.0, "lower": 0.0}],
            "nll": {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}}


class Oracles(unittest.TestCase):
    def test_single_bin_poisson(self):
        m = ms.from_document(single_bin())
        for mu in (0.0, 0.5, 1.0, 2.7):
            nu = mu * 3.0 + 2.0
            self.assertAlmostEqual(m.nll([mu]), nu - 7 * math.log(nu), places=13)
        self.assertEqual(m.nll([-1.0]), math.inf)   # nu < 0 is outside the domain

    def test_two_point_chi2(self):
        doc = {"schema": "model-spec/1", "parameters": [{"name": "c", "role": "poi", "init": 0.0}],
               "nll": {"family": "gaussian-chi2", "implementation": {"kind": "builtin", "ref": "gaussian-chi2/constant"},
                       "constants": "theta-free-dropped", "dropped_terms": ["ln det C"]}}
        m = ms.from_document(doc, dataset={"x": [0.0, 1.0], "y": [1.0, 3.0], "cov": [[1.0, 0.5], [0.5, 2.0]]})
        # C^-1 = [[2, -0.5], [-0.5, 1]] / 1.75; r = (1 - c, 3 - c)
        for c in (0.0, 1.5, 2.0):
            r = (1.0 - c, 3.0 - c)
            want = 0.5 * (2.0 * r[0] ** 2 - 2 * 0.5 * r[0] * r[1] + 1.0 * r[1] ** 2) / 1.75
            self.assertAlmostEqual(m.nll([c]), want, places=13)

    def test_code4_matches_exponential_branches(self):
        hi, lo = 1.2, 0.85
        poly = ms.code4_poly(hi, lo)
        f = lambda t: ms.code4_factor(t, hi, lo, poly)  # noqa: E731
        inner = lambda t: 1.0 + sum(b * t ** (k + 1) for k, b in enumerate(poly))  # noqa: E731
        for t, want in ((1.0, hi), (-1.0, lo)):
            self.assertAlmostEqual(inner(t), want, places=12)
        h = 1e-5
        self.assertAlmostEqual((inner(1 + h) - inner(1 - h)) / (2 * h), hi * math.log(hi), places=6)
        self.assertAlmostEqual((inner(-1 + h) - inner(-1 - h)) / (2 * h), -lo * math.log(lo), places=6)
        self.assertAlmostEqual(f(0.0), 1.0)
        self.assertAlmostEqual(f(2.0), hi ** 2)

    def test_data_hash_byte_stream(self):
        blocks = {"y": [1, 2.5], "a": [[1.0, 0.0], [0.0, 1.0]]}
        h = hashlib.sha256()
        for name, shape, vals in (("a", [2, 2], [1.0, 0.0, 0.0, 1.0]), ("y", [2], [1.0, 2.5])):
            h.update(json.dumps({"dtype": "<f8", "name": name, "shape": shape}, sort_keys=True,
                                separators=(",", ":")).encode())
            h.update(struct.pack(f"<{len(vals)}d", *vals))
        self.assertEqual(ms.data_sha256(blocks), h.hexdigest())
        self.assertEqual(ms.data_sha256({"y": [1, 2.5]}), ms.data_sha256({"y": [1.0, 2.5]}))   # spelling-independent
        self.assertNotEqual(ms.data_sha256({"y": [1.0, 2.5]}), ms.data_sha256({"y": [2.5, 1.0]}))


class Refusals(unittest.TestCase):
    def test_bad_parameter_tables(self):
        for rows in ([{"name": "a", "role": "poi", "init": 0.0}, {"name": "a", "role": "nuisance", "init": 0.0}],
                     [{"name": "a", "role": "poi", "init": 0.0, "lower": 1.0, "upper": 0.0}],
                     [{"name": "a", "role": "poi", "init": 5.0, "upper": 1.0}],
                     [{"name": "a", "role": "other", "init": 0.0}]):
            with self.assertRaises(ms.ModelSpecError):
                ms.parameters_from(rows)

    def test_unknown_builtin_adapter_and_plugin_without_permission(self):
        doc = two_templates()
        for impl in ({"kind": "builtin", "ref": "nope"}, {"kind": "adapter", "ref": "not-registered"},
                     {"kind": "plugin", "ref": "x.py:f"}, {"kind": "opaque", "ref": "f"}):
            d = copy.deepcopy(doc)
            d["nll"]["implementation"] = impl
            with self.assertRaises(ms.ModelSpecError):
                ms.from_document(d)

    def test_data_hash_mismatch(self):
        doc = two_templates()
        good = ms.from_document(doc).data_sha256()
        doc["nll"]["data_sha256"] = good
        ms.from_document(doc)
        doc["nll"]["data_sha256"] = "0" * 64
        with self.assertRaises(ms.ModelSpecError):
            ms.from_document(doc)

    def test_nan_raises_and_inf_outside_bounds(self):
        m = ms.from_callable(lambda th: float("nan") if th[0] > 1 else th[0] ** 2,
                             [{"name": "x", "role": "poi", "init": 0.0, "lower": -2.0, "upper": 2.0}])
        self.assertEqual(m.nll([0.5]), 0.25)
        with self.assertRaises(ms.ModelEvaluationError):
            m.nll([1.5])
        self.assertEqual(m.nll([3.0]), math.inf)
        self.assertEqual(m.nll([float("nan")]), math.inf)        # a NaN parameter is outside the domain (optimizers)
        unbounded = ms.from_callable(lambda th: -math.inf, [{"name": "x", "role": "poi", "init": 0.0}])
        with self.assertRaises(ms.ModelEvaluationError):
            unbounded.nll([0.0])

    def test_family_must_match_the_builtin(self):
        doc = two_templates()
        doc["nll"]["family"] = "gaussian-chi2"
        with self.assertRaises(ms.ModelSpecError):
            ms.from_document(doc)

    def test_reregistration(self):
        """The same factory (source file and qualified name) may register again; another factory under the id may not."""
        ms.register_adapter(model_adapters.SHAPE_ID, model_adapters._shape_factory)

        def _shape_factory(doc, **kw):   # the same __qualname__ as the real factory, another __module__
            raise AssertionError
        _shape_factory.__module__ = "somewhere.else"
        with self.assertRaises(ms.ModelSpecError):
            ms.register_adapter(model_adapters.SHAPE_ID, _shape_factory)
        self.assertIs(ms._ADAPTERS[model_adapters.SHAPE_ID], model_adapters._shape_factory)

    def test_reregistration_under_another_module_name(self):
        """A script loaded by path under another module name (as tests load scripts) registers its factories again."""
        import importlib.util
        saved = dict(ms._ADAPTERS)
        try:
            spec = importlib.util.spec_from_file_location("r1b_alias_model_adapters", model_adapters.__file__)
            alias = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(alias)
            self.assertIs(ms._ADAPTERS[model_adapters.SHAPE_ID], alias._shape_factory)
        finally:
            ms._ADAPTERS.clear()
            ms._ADAPTERS.update(saved)

    def test_shape_adapter_refuses_non_integer_counts(self):
        card = {"poi": "mu", "ensemble": "plug-in",
                "channels": [{"name": "c", "role": "signal-region", "observed": [14.4, 11, 6]}],
                "samples": [{"name": "s", "channel": "c", "yields": [2.0, 4.5, 3.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                            {"name": "b", "channel": "c", "yields": [10.0, 6.0, 2.5], "modifiers": []}],
                "constraints": []}
        impl = {"family": "binned-poisson", "constants": "theta-free-dropped", "dropped_terms": ["ln n!"],
                "implementation": {"kind": "adapter", "ref": model_adapters.SHAPE_ID}}
        params = [{"name": "mu", "role": "poi", "init": 1.0, "lower": 0.0}]
        with self.assertRaises(ms.ModelSpecError):
            ms.from_document(dict(card, schema="model-spec/1", parameters=params, nll=impl))
        card["channels"][0]["observed"] = [14, 11, 6]
        m = ms.from_document(dict(card, schema="model-spec/1", parameters=params, nll=impl))
        with self.assertRaises(ms.ModelSpecError):
            m.nll([1.0], {"observed": [14.5, 11.0, 6.0]})
        self.assertTrue(math.isfinite(m.nll([1.0], {"observed": [14.0, 11.0, 6.0]})))

    def test_theta_mapping(self):
        m = ms.from_document(two_templates())
        self.assertEqual(m.nll({"a": 1.0, "b": 2.0}), m.nll([1.0, 2.0]))
        with self.assertRaises(ms.ModelSpecError):
            m.nll({"a": 1.0})
        with self.assertRaises(ms.ModelSpecError):
            m.nll([1.0])

    def test_plugin_with_permission(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "user_nll.py").write_text("def nll(theta, blocks):\n    return 0.5 * (theta[0] - blocks['y'][0]) ** 2\n")
            doc = {"schema": "model-spec/1", "parameters": [{"name": "m", "role": "poi", "init": 0.0}],
                   "nll": {"family": "user-supplied", "implementation": {"kind": "plugin", "ref": "user_nll.py:nll"},
                           "constants": "full"}}
            m = ms.from_document(doc, allow_plugin=True, base_dir=d, dataset={"y": [2.0]})
            self.assertEqual(m.nll([1.0]), 0.5)
            with self.assertRaises(ms.ModelSpecError):
                ms.from_document(doc, base_dir=d, dataset={"y": [2.0]})


def one_constraint(form, width, n=7):
    return {"poi": "mu", "ensemble": "unconditional-prior",
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "s", "channel": "c", "yields": [3.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": [2.0],
                         "modifiers": [{"type": "constrained-normalization", "parameter": "k"}]}],
            "constraints": [{"parameter": "k", "kind": "auxiliary-measurement", "aux_id": "k-aux", "form": form,
                             "width": width}]}


class ConstraintForms(unittest.TestCase):
    """Closed-form oracles for the log-normal and Poisson constraint forms of the binned-poisson builtin (review
    item 5), and the declared prior of the Poisson form's unconditional-prior draw."""

    def test_lognormal(self):
        m = ms.from_document(one_constraint("lognormal", 0.2))
        self.assertEqual(m.aux_obs(), [0.0])
        for mu, t in ((1.0, 0.3), (0.4, -1.2), (2.5, 2.0)):
            nu = 3.0 * mu + 2.0 * math.exp(math.log(1.2) * t)
            self.assertAlmostEqual(m.nll([mu, t]), nu - 7 * math.log(nu) + 0.5 * t * t, places=12)
        nu = 3.0 + 2.0 * math.exp(math.log(1.2) * 0.5)
        self.assertAlmostEqual(m.nll([1.0, 0.5], {"aux": [0.7]}), nu - 7 * math.log(nu) + 0.5 * 0.2 ** 2, places=12)

    def test_poisson(self):
        m = ms.from_document(one_constraint("poisson", 0.1))
        tau = 100.0
        self.assertEqual(m.aux_obs(), [1.0])
        for mu, f in ((1.0, 1.0), (0.4, 0.8), (2.5, 1.3)):
            nu = 3.0 * mu + 2.0 * f
            self.assertAlmostEqual(m.nll([mu, f]), nu - 7 * math.log(nu) + tau * f - tau * math.log(f), places=10)
        self.assertEqual(m.nll([1.0, 0.0]), math.inf)          # f > 0 is the domain (lower bound 0, ln f)
        nu = 3.0 + 2.0 * 0.9
        self.assertAlmostEqual(m.nll([1.0, 0.9], {"aux": [1.1]}), nu - 7 * math.log(nu) + tau * 0.9 - tau * 1.1 * math.log(0.9),
                               places=10)

    def test_poisson_prior_draw(self):
        """unconditional-prior draws f ~ Gamma(shape tau a, scale 1/tau): the posterior under the scale prior
        pi(f) ~ 1/f, mean a, variance a / tau (a flat prior would give shape tau a + 1)."""
        m = ms.from_document(one_constraint("poisson", 0.1))
        gen = m.toy_generator("unconditional-prior", [1.0, 1.0])
        rng = random.Random(20261207)
        draws = [gen(rng, i).theta_gen[1] for i in range(20000)]
        mean = math.fsum(draws) / len(draws)
        var = math.fsum((d - mean) ** 2 for d in draws) / (len(draws) - 1)
        self.assertLess(abs(mean - 1.0), 5 * math.sqrt(0.01 / len(draws)))      # flat prior: mean 1.01, 14 SE away
        self.assertLess(abs(var / 0.01 - 1.0), 0.05)


class Toys(unittest.TestCase):
    def card(self):
        return {"poi": "mu", "ensemble": "conditional-fluctuated-aux",
                "channels": [{"name": "c", "role": "signal-region", "observed": [12, 8]}],
                "samples": [{"name": "s", "channel": "c", "yields": [3.0, 5.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                            {"name": "b", "channel": "c", "yields": [9.0, 4.0],
                             "modifiers": [{"type": "constrained-normalization", "parameter": "nb", "hi": 1.1, "lo": 0.9}]}],
                "constraints": [{"parameter": "nb", "kind": "auxiliary-measurement", "aux_id": "nb-aux", "form": "gaussian"}]}

    def test_toy_record_through_run(self):
        m = ms.from_document(self.card())
        for kind in ms.ENSEMBLE_KINDS:
            gen = m.toy_generator(kind, [1.0, 0.0])
            res = te.run(te.EnsembleSpec(kind, 5, 20), gen, lambda toy, i: toy)
            toys = [v for _, o, v in res["rows"] if o == "ok"]
            self.assertEqual(len(toys), 20)
            for toy in toys:
                self.assertIsInstance(toy, ms.Toy)
                self.assertEqual(len(toy.main), 2)
                self.assertEqual(len(toy.aux), 1)
                self.assertEqual(len(toy.theta_gen), 2)
                self.assertEqual(toy.theta_gen[0], 1.0)
            if kind in ("conditional-fixed-aux", "unconditional-prior", "plug-in"):
                self.assertTrue(all(t.aux == (0.0,) for t in toys))
            if kind == "plug-in":
                self.assertTrue(all(t.theta_gen == (1.0, 0.0) for t in toys))
            if kind == "conditional-fluctuated-aux":
                self.assertGreater(len({t.aux for t in toys}), 1)
            again = te.run(te.EnsembleSpec(kind, 5, 20), m.toy_generator(kind, [1.0, 0.0]), lambda toy, i: toy)
            self.assertEqual(res["rows"], again["rows"])   # same seed, same toys

    def test_conditional_generation_point(self):
        m = ms.from_document(self.card())
        toy = m.toy_generator("conditional-fixed-aux", [0.0, 0.0])(random.Random(1), 0)
        self.assertNotEqual(toy.theta_gen[1], 0.0)     # the nuisance is profiled on the observed data at mu = 0

    def test_refusals(self):
        opaque = ms.from_callable(lambda th: th[0] ** 2, [{"name": "x", "role": "poi", "init": 0.0}])
        with self.assertRaises(te.EnsembleError):
            opaque.toy_generator("plug-in", [0.0])
        chi2 = ms.from_document({"schema": "model-spec/1", "parameters": [{"name": "c", "role": "poi", "init": 0.0}],
                                 "nll": {"family": "gaussian-chi2", "constants": "theta-free-dropped",
                                         "implementation": {"kind": "builtin", "ref": "gaussian-chi2/constant"}}},
                                dataset={"x": [0.0], "y": [1.0], "cov": [[1.0]]})
        with self.assertRaises(te.EnsembleError):
            chi2.toy_generator("conditional-fluctuated-aux", [0.0])
        with self.assertRaises(te.EnsembleError):
            chi2.toy_generator("bootstrap", [0.0])

    def test_generator_block_is_applied(self):
        """generator.provides false removes the generator; generator.kinds narrows the kinds; a declared kind the
        implementation cannot generate is refused (design D8; review item 3)."""
        base = dict(single_bin(), schema="model-spec/1", parameters=[{"name": "mu", "role": "poi", "init": 1.0}],
                    nll={"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                         "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]})
        m = ms.from_document(dict(base, generator={"provides": False}))
        self.assertEqual(m.generator_kinds, ())
        with self.assertRaises(te.EnsembleError):
            m.toy_generator("plug-in", [1.0])
        m = ms.from_document(dict(base, generator={"provides": True, "kinds": ["plug-in"]}))
        self.assertEqual(m.generator_kinds, ("plug-in",))
        m.toy_generator("plug-in", [1.0])
        with self.assertRaises(te.EnsembleError):
            m.toy_generator("conditional-fixed-aux", [1.0])
        chi2 = {"schema": "model-spec/1", "parameters": [{"name": "c", "role": "poi", "init": 0.0}],
                "generator": {"provides": True, "kinds": ["conditional-fluctuated-aux"]},
                "nll": {"family": "gaussian-chi2", "constants": "theta-free-dropped",
                        "implementation": {"kind": "builtin", "ref": "gaussian-chi2/constant"}}}
        with self.assertRaises(ms.ModelSpecError):
            ms.from_document(chi2, dataset={"x": [0.0], "y": [1.0], "cov": [[1.0]]})

    def test_shape_adapter_toys_are_the_tools(self):
        """Same seed, same stream: the adapter's Toy main and aux equal shape_toy_generator's output."""
        from core.stats import likelihood_limits as ll
        spec = model_adapters.shape_spec({"bins": [{"n": 6, "b": 4.0, "s": 2.0}, {"n": 3, "b": 1.5, "s": 1.0}],
                                          "nuisances": [{"kind": "background_norm", "sigma": 0.2}]})
        tool = spec._binding.notes["model"]
        for kind in ms.ENSEMBLE_KINDS:
            a = spec.toy_generator(kind, [1.0, 0.0])(random.Random(9), 0)
            b = ll.shape_toy_generator(tool, tool.aux_obs(), 1.0, kind, [0.0] if kind == "plug-in" else None)(random.Random(9), 0)
            self.assertEqual((list(a.main), list(a.aux)), (list(b[0]), list(b[1])))


class Ledger(unittest.TestCase):
    def test_opaque_items(self):
        m = ms.from_callable(lambda th: th[0] ** 2, [{"name": "x", "role": "poi", "init": 0.0}])
        items = {i["name"]: i for i in m.ledger_items(needed_properties=("boundary_parameters",))}
        for it in items.values():
            self.assertEqual((it["source"], it["result"], it["action"]), ("model-spec", "not-checked", "none"))
        self.assertTrue(items["model-analytic-gradient"]["optional"])
        self.assertTrue(items["model-properties"]["optional"])
        self.assertTrue(items["model-generator"]["optional"])
        self.assertTrue(items["model-constant-terms"]["optional"])
        self.assertFalse(items["model-data-hash"]["optional"])
        cross = {i["name"]: i for i in m.ledger_items(reports_cross_dataset_statistic=True)}
        self.assertFalse(cross["model-constant-terms"]["optional"])

    def test_declared_builtin_items(self):
        m = ms.from_document(two_templates())
        names = [i["name"] for i in m.ledger_items()]
        self.assertEqual(names, ["model-analytic-gradient", "model-generator"] if not m.generator_kinds
                         else ["model-analytic-gradient"])
        with self.assertRaises(ms.ModelSpecError):
            m.ledger_items(needed_properties=("not-a-property",))


# ------------------------------------------------------------------------------------- property declarations
def check_extended(model, theta) -> bool:
    """Scaling every expected count by k changes the NLL by exactly (k - 1) sum(nu) - N ln k (the Poisson term)."""
    doc = copy.deepcopy(model.doc)
    k = 1.7
    for s in doc["samples"]:
        s["yields"] = [k * v for v in s["yields"]]
    scaled = ms.from_document(doc)
    nu = sum(v * (theta[0] if s["modifiers"] and s["modifiers"][0]["parameter"] == "a" else theta[1])
             for s in model.doc["samples"] for v in s["yields"])
    n = sum(model.doc["channels"][0]["observed"])
    return abs((scaled.nll(theta) - model.nll(theta)) - ((k - 1) * nu - n * math.log(k))) < 1e-9


def multinomial(model):
    """A non-extended copy: the multinomial NLL (the extended one minus the total-yield Poisson term)."""
    def nll(th):
        n = sum(model.doc["channels"][0]["observed"])
        nu = sum(v * (th[0] if s["modifiers"][0]["parameter"] == "a" else th[1])
                 for s in model.doc["samples"] for v in s["yields"])
        return model.nll(th) - (nu - n * math.log(nu))
    return nll


def check_symmetry(model, sym, rng) -> bool:
    i, j = (model.index(p) for p in sym["parameters"])
    for _ in range(20):
        th = [0.2 + 3 * rng.random() for _ in model.parameters]
        sw = list(th)
        sw[i], sw[j] = th[j], th[i]
        if abs(model.nll(th) - model.nll(sw)) > 1e-12 * (1 + abs(model.nll(th))):
            return False
    return True


def check_degenerate(model, direction, at) -> bool:
    idx = [model.index(p) for p in direction["parameters"]]
    v = [0.0] * len(model.parameters)
    v[idx[0]], v[idx[1]] = 1.0, -1.0
    h = 1e-3
    up = [a + h * d for a, d in zip(at, v)]
    dn = [a - h * d for a, d in zip(at, v)]
    curv = (model.nll(up) - 2 * model.nll(at) + model.nll(dn)) / h ** 2
    return abs(curv) < 1e-6


class Properties(unittest.TestCase):
    def test_extended_declaration(self):
        m = ms.from_document(two_templates())
        self.assertTrue(check_extended(m, [1.2, 0.8]))
        wrong = ms.from_callable(multinomial(m), m.doc["parameters"], properties={"extended": True})
        th = [1.2, 0.8]
        # the identity of an extended model does not hold for the multinomial copy: its declaration is caught
        k = 1.7
        scaled_doc = copy.deepcopy(m.doc)
        for s in scaled_doc["samples"]:
            s["yields"] = [k * v for v in s["yields"]]
        scaled = ms.from_callable(multinomial(ms.from_document(scaled_doc)), m.doc["parameters"])
        nu = sum(v * (th[0] if s["modifiers"][0]["parameter"] == "a" else th[1]) for s in m.doc["samples"] for v in s["yields"])
        diff = scaled.nll(th) - wrong.nll(th)
        self.assertGreater(abs(diff - ((k - 1) * nu - 22 * math.log(k))), 1e-6)

    def test_symmetry_and_degeneracy(self):
        same = ms.from_document(two_templates(same=True))
        sym = {"kind": "label-swap", "parameters": ["a", "b"]}
        self.assertTrue(check_symmetry(same, sym, random.Random(3)))
        self.assertTrue(check_degenerate(same, {"parameters": ["a", "b"], "kind": "exact"}, [1.0, 1.0]))
        differ = ms.from_document(two_templates(same=False))       # a wrong declaration on distinct templates
        self.assertFalse(check_symmetry(differ, sym, random.Random(3)))
        self.assertFalse(check_degenerate(differ, {"parameters": ["a", "b"], "kind": "exact"}, [1.0, 1.0]))

    def test_weighted_events_false(self):
        m = ms.from_document(two_templates())
        self.assertEqual(m.nll([1.0, 1.0]), m.nll([1.0, 1.0], {"weights": [1.0, 1.0, 1.0]}))  # no weight block read

    def test_boundary_parameters_have_bounds(self):
        m = ms.from_document(two_templates())
        for p in m.parameters:
            self.assertIsNotNone(p.lower)
        self.assertEqual(m.nll([-0.1, 1.0]), math.inf)

    if given is not None:
        @settings(max_examples=60, deadline=None)
        @given(st.floats(0.0, 50.0), st.floats(0.0, 50.0))
        def test_nll_finite_inside_bounds(self, a, b):
            m = ms.from_document(two_templates())
            v = m.nll([a, b])
            self.assertTrue(math.isfinite(v) or (a == 0.0 and b == 0.0))

        @settings(max_examples=40, deadline=None)
        @given(st.floats(0.1, 20.0), st.floats(0.1, 20.0))
        def test_label_swap_metamorphic(self, a, b):
            m = ms.from_document(two_templates(same=True))
            self.assertAlmostEqual(m.nll([a, b]), m.nll([b, a]), places=9)


class OptionalAdapters(unittest.TestCase):
    def test_unbinned_adapter_plumbing(self):
        try:
            import numpy  # noqa: F401
            sys.path.insert(0, str(ROOT / "adapters" / "unbinned-fit" / "assets"))
            import unbinned_fit as uf
        except ImportError:
            self.skipTest("needs NumPy and SciPy")
        rng = random.Random(4)
        x = [rng.uniform(0.0, 10.0) for _ in range(40)]
        doc = {"schema": "model-spec/1", "parameters": [],
               "nll": {"family": "unbinned-extended", "implementation": {"kind": "adapter", "ref": "unbinned-gauss-exp"},
                       "constants": "theta-free-dropped", "dropped_terms": ["ln N!"], "normalization": {"method": "analytic"}}}
        doc.pop("parameters")
        m = ms.from_document(doc, dataset={"x": x, "range": [0.0, 10.0]})
        th = [10.0, 30.0, 5.0, 1.0, -0.1]
        import numpy as np
        self.assertEqual(m.nll(th), uf.nll(th, np.asarray(x), 0.0, 10.0))
        self.assertEqual(m.names, tuple(uf.NAMES))

    def test_covariance_fit_plugin_needs_permission(self):
        try:
            import numpy  # noqa: F401
            sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))
            import covariance_fit  # noqa: F401
        except ImportError:
            self.skipTest("needs NumPy and SciPy")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pred.py").write_text("def f(theta, x):\n    return theta[0] * x\n")
            doc = {"schema": "model-spec/1", "parameters": [{"name": "k", "role": "poi", "init": 1.0}],
                   "nll": {"family": "gaussian-chi2", "implementation": {"kind": "adapter", "ref": "covariance-fit"},
                           "constants": "theta-free-dropped", "dropped_terms": ["ln det C"]},
                   "metadata": {"provenance": {"covariance_fit_model": "plugin",
                                               "model_options": {"plugin": {"path": "pred.py", "function": "f", "n_params": 1}}}}}
            blocks = {"x": [1.0, 2.0], "y": [2.0, 4.5], "cov": [[1.0, 0.0], [0.0, 1.0]]}
            with self.assertRaises(ms.ModelSpecError):
                ms.from_document(doc, base_dir=d, dataset=blocks)
            m = ms.from_document(doc, allow_plugin=True, base_dir=d, dataset=blocks)
            self.assertAlmostEqual(m.nll([2.0]), 0.5 * 0.25)

    def test_counting_on_off_toys_are_the_examples(self):
        sys.path.insert(0, str(ROOT / "examples" / "stats-benchmarks" / "coverage-grid"))
        import run as grid
        doc = {"schema": "model-spec/1", "metadata": {"provenance": {"sigma_b": 0.3}},
               "nll": {"family": "binned-poisson", "implementation": {"kind": "adapter", "ref": "counting-on-off"},
                       "constants": "theta-free-dropped", "dropped_terms": ["ln n!", "ln(sigma_b sqrt(2 pi))"]}}
        m = ms.from_document(doc, dataset={"observed": [4], "aux": [3.2]})
        self.assertAlmostEqual(m.nll([1.0, 3.0]), 4.0 - 4 * math.log(4.0) + 0.5 * (0.2 / 0.3) ** 2, places=12)
        res = te.run(te.EnsembleSpec("plug-in", 11, 50), m.toy_generator("plug-in", [2.0, 3.0]), lambda toy, i: toy)
        ref = te.run(te.EnsembleSpec("plug-in", 11, 50), lambda rng, i: grid.counting_draw(rng, 2.0, 3.0, 0.3),
                     lambda d, i: d)
        self.assertEqual([(v.main, v.aux[0]) for _, _, v in res["rows"]], [tuple(v) for _, _, v in ref["rows"]])

    def test_tail_extrapolation_adapter(self):
        """Review item 6: the tail-extrapolation adapter's NLL at the tool's control-region MLE equals _fit()'s value,
        for the built-in families and a plugin (exponential written as a user file); the plugin needs allow_plugin."""
        try:
            import numpy  # noqa: F401
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("NumPy and SciPy not installed")
        sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))
        import tail_extrapolation as tx
        edges = [float(v) for v in range(1, 12)]
        counts = [400, 260, 170, 115, 74, 50, 33, 21, 15, 9]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "user_tail.py").write_text(
                "import math\nSTART = [1000.0, 0.4]\n"
                "def bin_integral(t, lo, hi):\n    return t[0] * (math.exp(-t[1] * (lo - 1.0)) - math.exp(-t[1] * (hi - 1.0)))\n")
            src = {"edges": edges, "counts": counts, "control_region": [1.0, 7.0], "validation_region": [5.0, 7.0],
                   "signal_region": [9.0, 11.0], "models": ["exponential", "exp+power", "plugin"], "nominal": "exponential",
                   "max_extrapolation": 5.0, "validation_alpha": 0.05, "cl": 0.95, "plugin": "user_tail.py"}
            m = tx.parse(src, Path(d), True)
            idx = tx._bins(m, *m["cr"])
            blocks = {"edges": edges[idx[0]:idx[-1] + 2], "counts": [counts[i] for i in idx]}
            for name in ("exponential", "exp+power", "plugin"):
                fit = tx._fit(m, name, idx)
                th = [math.exp(v) for v in fit["log_theta"]]
                doc = {"schema": "model-spec/1",
                       "parameters": [{"name": f"p{i}", "role": "poi", "init": v, "lower": 0.0} for i, v in enumerate(th)],
                       "metadata": {"provenance": {"tail_extrapolation_model": name, "x0": m["x0"],
                                                   "plugin": "user_tail.py"}},
                       "nll": {"family": "binned-poisson", "implementation": {"kind": "adapter", "ref": tx.MODEL_SPEC_ID},
                               "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}}
                model = ms.from_document(doc, dataset=blocks, allow_plugin=True, base_dir=d)
                self.assertAlmostEqual(model.nll(th), fit["nll"], places=9)
                self.assertEqual(model.nll([0.0] + th[1:]), math.inf)       # theta > 0 (the tool fits log theta)
                self.assertEqual(model.generator_kinds, ())
            with self.assertRaises(ms.ModelSpecError):
                ms.from_document(doc, dataset=blocks, base_dir=d)            # a plugin without allow_plugin

    def test_binding_fields_of_builtins(self):
        """gradient is None and the rng is named for every builtin and core adapter (positional Binding fields)."""
        bb = ms.from_document(dict(two_templates(), nll={"family": "binned-poisson-bb", "constants": "theta-free-dropped",
                                                         "implementation": {"kind": "builtin", "ref": "binned-poisson-bb"}}),
                              dataset={"mc_counts": [50.0, 30.0, 20.0, 10.0, 20.0, 60.0]})
        tf = ms.from_document(dict(two_templates(), nll={"family": "binned-poisson", "constants": "theta-free-dropped",
                                                         "implementation": {"kind": "adapter", "ref": "template-fit"}}))
        for m in (bb, tf, ms.from_document(two_templates())):
            self.assertIsNone(m.gradient([1.0, 1.0]))
            self.assertEqual(m.rng, "python-random")

    def test_pyhf_adapter_skips_without_pyhf(self):
        try:
            import pyhf  # noqa: F401
        except ImportError:
            self.skipTest("pyhf is an optional dependency")
        sys.path.insert(0, str(ROOT / "adapters" / "pyhf-combine" / "assets"))
        import model_card  # noqa: F401
        card = single_bin()
        card["nll"] = {"family": "binned-poisson", "implementation": {"kind": "adapter", "ref": "pyhf-workspace"},
                       "constants": "full"}
        m = ms.from_document(card)
        b = ms.from_document(single_bin())
        mu_i = m.index("mu")
        d_pyhf = m.nll([2.0 if i == mu_i else p.init for i, p in enumerate(m.parameters)]) - \
            m.nll([1.0 if i == mu_i else p.init for i, p in enumerate(m.parameters)])
        self.assertAlmostEqual(d_pyhf, b.nll([2.0]) - b.nll([1.0]), places=8)


if __name__ == "__main__":
    unittest.main()

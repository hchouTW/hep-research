"""model-spec/1 adapters for the core/stats tool models (hep-statistics R1b): importing this module registers them.

  likelihood-limits-shape  likelihood_limits._ShapeModel (shape-limit's model): nll(mu, th, ns, aux), already -ln L,
                           INVALID (+inf) kept; toys from shape_toy_generator (all four ensemble kinds, python-random)
                           returned as Toy. Built from a card (one fitted channel; one signal sample with the poi and
                           optional constrained normalizations; one background sample with constrained normalizations;
                           Gaussian constraints with hi/lo or 1 +- width, code4) or from a shape-limit input
                           (shape_spec(), which also accepts shape nuisances and mc_stat; those are outside what a card
                           can express, so they have no builtin twin).
  template-fit             template_fit._ll_naive (nll.family binned-poisson) and _ll_bb (binned-poisson-bb): +ln L
                           negated, NEG (-1e300) mapped to +inf. A card with one channel and one free-normalization
                           yield per sample (yields = template counts / MC events, so the parameter is the fitted
                           yield); the raw MC counts come from the data block mc_counts. Generator (hep-statistics R2):
                           plug-in, python-random; with mc_counts it is template_fit.bb_toy_draw (the MC counts redrawn,
                           then the data, the stream of bb-toys), Toy.main = {"observed", "mc_counts"}; without
                           mc_counts the templates are exact and only the data are drawn (template_fit's poisson_draw).

  eft-quadratic            the quadratic (EFT-like) form of eft_scan.py and syst_templates.py morph --method quadratic,
                           registered by core/stats/eft_quadratic.py, which this module imports (hep-statistics DOM-11).

The tools are unchanged: the adapters only call them. Standard library only.
"""
from __future__ import annotations

import math

from core.stats import eft_quadratic as _eft  # noqa: F401  (registers the eft-quadratic adapter, DOM-11)
from core.stats import likelihood_limits as _ll
from core.stats import template_fit as _tf
from core.stats.model_spec import Binding, ModelSpec, ModelSpecError, Toy, parameters_from, register_adapter

SHAPE_ID = "likelihood-limits-shape"
TEMPLATE_ID = "template-fit"


# ----------------------------------------------------------------------------------- likelihood-limits-shape
def card_to_shape_input(doc: dict) -> tuple[dict, list]:
    """(shape-limit input, nuisance parameter names in the model's order) of a restricted card (module docstring)."""
    chans = [ch for ch in doc.get("channels", []) if ch.get("role") != "validation-region"]
    if len(chans) != 1:
        raise ModelSpecError(f"{SHAPE_ID}: the card needs exactly one fitted channel")
    ch = chans[0]
    cons = {c.get("parameter"): c for c in doc.get("constraints", [])}
    sig = bkg = None
    for s in doc.get("samples", []):
        if s.get("channel") != ch["name"]:
            continue
        kinds = {m.get("type") for m in s.get("modifiers", [])}
        if "free-normalization" in kinds:
            raise ModelSpecError(f"{SHAPE_ID}: free normalizations are not part of the shape model")
        if "poi" in kinds:
            if sig is not None:
                raise ModelSpecError(f"{SHAPE_ID}: one signal sample only")
            sig = s
        else:
            if bkg is not None:
                raise ModelSpecError(f"{SHAPE_ID}: one background sample only (sum the backgrounds)")
            bkg = s
    if sig is None:
        raise ModelSpecError(f"{SHAPE_ID}: no sample carries the poi")
    nbins = len(ch["observed"])
    bins = [{"n": _count(ch["observed"][i], "observed"), "b": float(bkg["yields"][i]) if bkg else 0.0, "s": float(sig["yields"][i])}
            for i in range(nbins)]
    nuis, names = [], []
    for s, kind in ((bkg, "background_norm"), (sig, "signal_norm")):
        for m in (s or {}).get("modifiers", []):
            if m.get("type") != "constrained-normalization":
                continue
            c = cons.get(m.get("parameter"))
            if c is None or c.get("form") != "gaussian":
                raise ModelSpecError(f"{SHAPE_ID}: '{m.get('parameter')}' needs a Gaussian constraint")
            if "hi" in m and "lo" in m:
                hi, lo = float(m["hi"]), float(m["lo"])
            elif c.get("width") is not None and 0 < c["width"] < 1:
                hi, lo = 1.0 + c["width"], 1.0 - c["width"]
            else:
                raise ModelSpecError(f"{SHAPE_ID}: '{m.get('parameter')}' needs hi/lo or a width in (0, 1)")
            if m["parameter"] in names:
                raise ModelSpecError(f"{SHAPE_ID}: '{m['parameter']}' modifies two samples; the shape model has one "
                                     "nuisance per sample")
            nuis.append({"kind": kind, "hi": hi, "lo": lo, "interpolation": "code4", "name": m["parameter"]})
            names.append(m["parameter"])
    return {"bins": bins, "nuisances": nuis}, names


def _count(v, block: str) -> int:
    """An observed count of the shape model: a non-negative integer (the tool's likelihood has no ln Gamma term, so a
    non-integer count is refused, never rounded)."""
    f = float(v)
    if not (math.isfinite(f) and f >= 0 and f == int(f)):
        raise ModelSpecError(f"{SHAPE_ID}: data block {block} holds {v!r}; the shape model needs non-negative integer counts")
    return int(f)


def _shape_binding(shape_input: dict, nuis_names: list, poi_index: int, n_index: list, blocks: dict) -> Binding:
    bins, nuis, chol = _ll._load_shape(shape_input, asymptotic=True)
    model = _ll._ShapeModel(bins, nuis, chol)
    flat = {"observed": [float(v) for v in model.n], "aux": [float(v) for v in model.aux_obs()]}
    flat.update(blocks)
    shapes = {"observed": [len(model.n)], "aux": [len(flat["aux"])]}

    def split(th):
        return th[poi_index], [th[i] for i in n_index]

    def nll(th, b):
        mu, nth = split(th)
        return model.nll(mu, nth, [_count(v, "observed") for v in b["observed"]], list(b["aux"]))

    def magnitude(th, b):
        mu, nth = split(th)
        mags = [abs(n * math.log(v)) + v if v > 0 and n > 0 else abs(v)
                for n, v in zip(b["observed"], model.expected(mu, nth))]
        return math.fsum(mags) + abs(model.constraint(nth, list(b["aux"])))

    def generator(kind, th, aux_obs):
        mu, nth = split(th)
        aux0 = list(flat["aux"]) if aux_obs is None else list(aux_obs)
        gen = _ll.shape_toy_generator(model, aux0, mu, kind, nth if kind == "plug-in" else None)
        if kind.startswith("conditional"):
            th_c, _ = model.cond(mu, model.n, aux0)
            th_gen = list(th)
            for k, i in enumerate(n_index):
                th_gen[i] = th_c[k]
        elif kind == "plug-in":
            th_gen = list(th)
        else:   # unconditional-prior: the tool draws the nuisances inside generate and does not expose them
            th_gen = [v if i == poi_index else None for i, v in enumerate(th)]

        def generate(rng, index):
            ns, aux = gen(rng, index)
            return Toy(ns, tuple(aux), tuple(th_gen))
        return generate

    return Binding(nll, flat, shapes, magnitude, generator, None,
                   ("conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior", "plug-in"),
                   "python-random", "aux", {"tool": "core/stats/likelihood_limits.py _ShapeModel", "model": model,
                                            "nuisance_names": nuis_names},
                   aux_names=tuple(nuis_names) if len(model.aux_obs()) == len(nuis_names) else None,
                   same_side=tuple(q for q, d in zip(nuis_names, nuis) if d["name"] in model.same_side))


def _shape_factory(doc: dict, *, blocks, allow_plugin=False, base_dir=None):
    del allow_plugin, base_dir
    shape_input, names = card_to_shape_input(doc)
    params = parameters_from(doc["parameters"]) if "parameters" in doc else None
    if params is None:
        rows = [{"name": doc["poi"], "role": "poi", "init": 1.0, "lower": 0.0}]
        rows += [{"name": nm, "role": "nuisance", "init": 0.0} for nm in names]
        params = parameters_from(rows)
    pnames = [p.name for p in params]
    if doc.get("poi") not in pnames or any(nm not in pnames for nm in names):
        raise ModelSpecError(f"{SHAPE_ID}: the parameter table must name the poi and every constrained normalization")
    binding = _shape_binding(shape_input, names, pnames.index(doc["poi"]), [pnames.index(nm) for nm in names], blocks)
    binding.names = tuple(pnames)     # a card without a table has the card's order, not this one
    return binding, params


def shape_spec(shape_input: dict, *, poi: str = "mu") -> ModelSpec:
    """A ModelSpec of a shape-limit input (any nuisances the tool accepts, mc_stat included)."""
    bins, nuis, _ = _ll._load_shape(shape_input, asymptotic=True)
    names = [d["name"] for d in nuis]
    rows = [{"name": poi, "role": "poi", "init": 1.0, "lower": 0.0}] + [{"name": nm, "role": "nuisance", "init": 0.0}
                                                                          for nm in names]
    doc = {"schema": "model-spec/1", "parameters": rows,
           "nll": {"family": "binned-poisson", "implementation": {"kind": "adapter", "ref": SHAPE_ID},
                   "constants": "theta-free-dropped",
                   "dropped_terms": ["ln n!", "ln(sqrt(2 pi)) of the Gaussian constraints"] +
                   (["mc_stat factors profiled inside the NLL"] if any("mc_stat" in x for x in shape_input["bins"]) else [])},
           "generator": {"provides": True, "rng": "python-random",
                         "kinds": ["conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior", "plug-in"]}}
    binding = _shape_binding(shape_input, names, 0, list(range(1, len(names) + 1)), {})
    return ModelSpec(doc, parameters_from(rows), binding)


# ------------------------------------------------------------------------------------------------ template-fit
def _template_factory(doc: dict, *, blocks, allow_plugin=False, base_dir=None):
    del allow_plugin, base_dir
    chans = [ch for ch in doc.get("channels", []) if ch.get("role") != "validation-region"]
    if len(chans) != 1:
        raise ModelSpecError(f"{TEMPLATE_ID}: the card needs exactly one fitted channel")
    family = (doc.get("nll") or {}).get("family", "binned-poisson")
    if family not in ("binned-poisson", "binned-poisson-bb"):
        raise ModelSpecError(f"{TEMPLATE_ID}: nll.family must be binned-poisson (naive) or binned-poisson-bb (bb)")
    samples = [s for s in doc.get("samples", []) if s.get("channel") == chans[0]["name"]]
    names = []
    for s in samples:
        mods = s.get("modifiers", [])
        if len(mods) != 1 or mods[0].get("type") not in ("free-normalization", "poi"):
            raise ModelSpecError(f"{TEMPLATE_ID}: every sample has exactly one yield parameter (free-normalization or poi)")
        names.append(mods[0]["parameter"])
    params = parameters_from(doc["parameters"]) if "parameters" in doc else parameters_from(
        [{"name": nm, "role": "poi" if nm == doc.get("poi") else "nuisance", "init": 1.0, "lower": 0.0} for nm in names])
    pnames = [p.name for p in params]
    if sorted(pnames) != sorted(names):
        raise ModelSpecError(f"{TEMPLATE_ID}: the parameter table must list exactly the sample yields")
    order = [pnames.index(nm) for nm in names]
    nbins = len(chans[0]["observed"])
    flat = {"observed": [float(v) for v in chans[0]["observed"]]}
    flat.update(blocks)
    shapes = {"observed": [nbins]}
    ys = [[float(v) for v in s["yields"]] for s in samples]
    if "mc_counts" in flat:
        mcc = flat["mc_counts"]
        if len(mcc) != nbins * len(samples):
            raise ModelSpecError(f"{TEMPLATE_ID}: mc_counts needs {nbins * len(samples)} values")
        m = [list(mcc[j * nbins:(j + 1) * nbins]) for j in range(len(samples))]
        mc = []
        for j in range(len(samples)):
            ratios = {round(m[j][i] / ys[j][i], 9) for i in range(nbins) if ys[j][i] > 0}
            if len(ratios) != 1:
                raise ModelSpecError(f"{TEMPLATE_ID}: sample {j}: yields must be the MC counts divided by one MC total")
            mc.append(m[j][0] / ys[j][0] if ys[j][0] > 0 else next(m[j][i] / ys[j][i] for i in range(nbins) if ys[j][i] > 0))
        shapes["mc_counts"] = [nbins * len(samples)]
    elif family == "binned-poisson-bb":
        raise ModelSpecError(f"{TEMPLATE_ID}: the bb likelihood needs the data block mc_counts")
    else:
        m, mc = ys, [1.0] * len(samples)
    ll_fn = _tf._ll_naive if family == "binned-poisson" else _tf._ll_bb

    def yields(th):
        return [th[i] for i in order]

    def nll(th, b):
        y = yields(th)
        if any(v < 0 for v in y):
            return math.inf
        if ll_fn is _tf._ll_bb and any(v == 0 for v in y):
            # _ll_bb leaves a template with p = 0 out of the per-bin profiling, dropping its MC term
            # sum_i (m_i ln m_i - m_i): the tool's value at exactly 0 is not the limit y -> 0+ (template_fit's fits clamp
            # yields at 1e-9 and never evaluate 0). The adapter keeps the tool's domain y > 0 for bb instead of
            # returning a discontinuous value; naive is continuous at 0 and evaluates there.
            return math.inf
        mm = m
        if "mc_counts" in b and b["mc_counts"] is not flat.get("mc_counts"):
            mm = [list(b["mc_counts"][j * nbins:(j + 1) * nbins]) for j in range(len(samples))]
        v = ll_fn(list(b["observed"]), mm, mc, y)
        return math.inf if v <= _tf.NEG / 2 else -v

    def magnitude(th, b):
        y = yields(th)
        tot = 0.0
        for i, n in enumerate(b["observed"]):
            nu = sum(y[j] * m[j][i] / mc[j] for j in range(len(y)))
            tot += (abs(n * math.log(nu)) if n > 0 and nu > 0 else 0.0) + abs(nu)
            if family == "binned-poisson-bb":
                tot += sum(m[j][i] * (1.0 + abs(math.log(m[j][i]))) for j in range(len(y)) if m[j][i] > 0)
        return tot

    def generator(kind, th, aux_obs):
        del kind, aux_obs   # plug-in only: every parameter is a free yield, there is no auxiliary measurement
        y = yields(th)
        p = [[m[j][i] / mc[j] for i in range(nbins)] for j in range(len(samples))]

        def generate(rng, index):
            if "mc_counts" in flat:
                mt, dt = _tf.bb_toy_draw(rng, mc, p, y)
                return Toy({"observed": [float(v) for v in dt], "mc_counts": [float(v) for row in mt for v in row]},
                           (), tuple(th))
            dt = [_tf.poisson_draw(rng, sum(y[j] * p[j][i] for j in range(len(y)))) for i in range(nbins)]
            return Toy({"observed": [float(v) for v in dt]}, (), tuple(th))
        return generate

    return Binding(nll, flat, shapes, magnitude, generator, None, ("plug-in",), "python-random", None,
                   {"tool": f"core/stats/template_fit.py {ll_fn.__name__}"}, tuple(pnames)), params


register_adapter(SHAPE_ID, _shape_factory)
register_adapter(TEMPLATE_ID, _template_factory)

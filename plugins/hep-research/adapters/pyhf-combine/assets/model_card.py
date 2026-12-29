#!/usr/bin/env python3
"""Build a pyhf workspace from a statistical model card, and check simultaneous signal/control-region fits with
Asimov closure (hep-statistics audit T15).

A model card (contracts/schemas/statistical_model.json) lists channels with their role and observed counts, samples
with their modifiers (poi, free-normalization, constrained-normalization with hi/lo factors), constraints with the
auxiliary measurement each encodes (aux_id) and the toy ensemble. The card is validated first
(contracts.validate.check_model_card): an auxiliary measurement used twice, a prior in a frequentist model or an
undefined parameter is refused before any fit. A constrained-normalization parameter shared by samples in several
channels (a luminosity, a transfer factor's uncertainty) becomes one pyhf normsys parameter, so its auxiliary
measurement enters once.

asimov_closure(card, truth) fits the card's model to the Asimov data of a truth model (expected counts, nuisances at
nominal): the fitted poi must equal the true one within CLOSURE_TOL. When the truth has signal in a control region and
the card omits it, the background normalization absorbs it and the poi is biased: the closure check detects it.

Usage: model_card.py --card CARD.json [--truth TRUTH.json] [--out REPORT.json]
Exit codes: 0 the card is valid, its fit converged and (with --truth) the closure passes; 1 the closure fails or a fit
fails; 2 the card cannot be read or is refused (status rejected); 3 pyhf is not installed (status
missing-dependency). Needs pyhf (tested with 0.7.6) and NumPy.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import json
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(PLUGIN))

from contracts.schema import Report, validate  # noqa: E402
from contracts.validate import check_model_card, check_model_form, check_model_spec  # noqa: E402

CLOSURE_TOL = 1e-3  # |mu_hat - mu_true| <= CLOSURE_TOL * max(1, |mu_true|) on Asimov data (optimizer tolerance 1e-10)


class CardRefused(ValueError):
    """The card does not validate or uses a feature this converter does not map."""


def check(card: dict, paradigm: str = "frequentist") -> None:
    rep = validate(card, "statistical_model.json")
    check_model_form(card, rep, "$")
    if rep.ok:
        check_model_card(card, paradigm, rep, "$")
        check_model_spec(card, paradigm, rep, "$")
    if rep.ok and "channels" not in card:
        raise CardRefused("a model-spec document without channels (spec form) has no pyhf workspace: this converter "
                          "maps binned channels and samples only")
    errors = [f"{f.code}: {f.message}" for f in rep.findings if f.severity == "error"]
    if errors:
        raise CardRefused("; ".join(errors))


WIDTH_TOL = 1e-9  # a constraint width must equal the modifier's hi - 1 and 1 - lo when both are given


def fitted_channels(card: dict) -> list[dict]:
    """Channels that enter the likelihood: signal and control regions. A validation region is a check of the fitted
    model, never part of the fit (STH-T3.12: before, its counts pulled the fit)."""
    return [ch for ch in card["channels"] if ch.get("role") != "validation-region"]


def _normsys(m: dict, c: dict) -> dict:
    """hi/lo of a constrained normalization: as given, or from the constraint width (1 +- width); refused when both
    are given and disagree (the card would describe two different constraints)."""
    w = c.get("width")
    if "hi" in m and "lo" in m:
        if w is not None and (abs(m["hi"] - 1.0 - w) > WIDTH_TOL or abs(1.0 - m["lo"] - w) > WIDTH_TOL):
            raise CardRefused(f"'{m['parameter']}': constraint width {w} disagrees with the modifier's hi/lo "
                              f"({m['hi']}, {m['lo']}); give one consistent description")
        return {"hi": m["hi"], "lo": m["lo"]}
    if w is None:
        raise CardRefused(f"'{m['parameter']}' needs hi/lo on the modifier or a width on its constraint")
    if not 0 < w < 1:
        raise CardRefused(f"'{m['parameter']}': width {w} must lie in (0, 1) to map to hi/lo = 1 +- width")
    return {"hi": 1.0 + w, "lo": 1.0 - w}


def to_pyhf(card: dict, observed: dict | None = None) -> dict:
    """pyhf workspace spec of the card; observed overrides the card's counts per channel (for Asimov data).
    Validation-region channels are left out of the likelihood; constraint widths reach the normsys hi/lo."""
    check(card)
    cons = {c["parameter"]: c for c in card["constraints"]}
    channels = []
    for ch in fitted_channels(card):
        samples = []
        for s in card["samples"]:
            if s["channel"] != ch["name"]:
                continue
            mods = []
            for m in s["modifiers"]:
                if m["type"] in ("poi", "free-normalization"):
                    mods.append({"name": m["parameter"], "type": "normfactor", "data": None})
                else:
                    c = cons[m["parameter"]]
                    if c["form"] != "gaussian":
                        raise CardRefused(f"constraint form {c['form']} of '{m['parameter']}' is not mapped (gaussian only)")
                    mods.append({"name": m["parameter"], "type": "normsys", "data": _normsys(m, c)})
            samples.append({"name": s["name"], "data": list(map(float, s["yields"])), "modifiers": mods})
        channels.append({"name": ch["name"], "samples": samples})
    fitted = {ch["name"] for ch in fitted_channels(card)}
    obs = {k: v for k, v in (observed or {ch["name"]: ch["observed"] for ch in card["channels"]}).items() if k in fitted}
    params = [{"name": card["poi"], "bounds": [[-10.0, 50.0]]}]
    free = {m["parameter"] for s in card["samples"] if s["channel"] in fitted for m in s["modifiers"]
            if m["type"] == "free-normalization"}
    params += [{"name": p, "bounds": [[0.0, 50.0]]} for p in sorted(free)]
    return {"channels": channels, "observations": [{"name": k, "data": [float(x) for x in v]} for k, v in obs.items()],
            "measurements": [{"name": "card", "config": {"poi": card["poi"], "parameters": params}}], "version": "1.0.0"}


def expected_counts(card: dict, values: dict | None = None) -> dict:
    """Expected counts per channel at the given parameter values (poi and free normalizations; nuisances nominal)."""
    values = values or {}
    out = {ch["name"]: [0.0] * len(ch["observed"]) for ch in card["channels"]}
    for s in card["samples"]:
        f = 1.0
        for m in s["modifiers"]:
            if m["type"] in ("poi", "free-normalization"):
                f *= values.get(m["parameter"], 1.0)
        out[s["channel"]] = [a + f * y for a, y in zip(out[s["channel"]], s["yields"])]
    return out


def fit(card: dict, observed: dict | None = None) -> dict:
    import numpy as np
    import pyhf
    spec = to_pyhf(card, observed)
    pyhf.set_backend("numpy", pyhf.optimize.scipy_optimizer(tolerance=1e-10))
    try:
        ws = pyhf.Workspace(spec)
        model = ws.model(modifier_settings={"normsys": {"interpcode": "code4"}})
        data = ws.data(model)
        pars, twice_nll = pyhf.infer.mle.fit(data, model, return_fitted_val=True)
        init = np.asarray(model.config.suggested_init())
        pulls = {}
        for name in model.config.par_order:
            if model.config.param_set(name).constrained:
                sl = model.config.par_slice(name)
                pulls[name] = float(pars[sl][0] - init[sl][0])
        values = {n: float(pars[model.config.par_slice(n)][0]) for n in model.config.par_order}
    finally:
        pyhf.set_backend("numpy", "scipy")
    return {"values": values, "poi_hat": values[card["poi"]], "twice_nll": float(twice_nll), "pulls": pulls,
            "validation_regions_excluded": [ch["name"] for ch in card["channels"] if ch.get("role") == "validation-region"],
            "ensemble": card.get("ensemble"),
            "ensemble_note": "recorded from the card, not used here: this converter fits once and generates no toys"}


def asimov_closure(card: dict, truth: dict, truth_values: dict) -> dict:
    """Fit the card's model to the Asimov data of the truth card at truth_values; closure passes when the fitted poi
    equals the truth's within CLOSURE_TOL (relative to max(1, |mu|)) and no constrained nuisance is pulled by more than
    CLOSURE_TOL."""
    asimov = expected_counts(truth, truth_values)
    r = fit(card, asimov)
    mu = truth_values.get(truth["poi"], 1.0)
    bias = r["poi_hat"] - mu
    ok = abs(bias) <= CLOSURE_TOL * max(1.0, abs(mu)) and all(abs(p) <= CLOSURE_TOL for p in r["pulls"].values())
    return {"status": "pass" if ok else "fail", "mu_true": mu, "mu_hat": r["poi_hat"], "bias": bias,
            "pulls": r["pulls"], "fitted": r["values"], "tolerance": CLOSURE_TOL, "asimov": asimov}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--card", required=True)
    ap.add_argument("--truth", help="truth card for the Asimov closure (default: the card itself)")
    ap.add_argument("--truth-values", default="{}", help="JSON object of poi and free-normalization values of the truth")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        import pyhf  # noqa: F401
    except ImportError:
        print(json.dumps({"status": "missing-dependency", "reason": "pyhf is not installed: pip install 'pyhf>=0.7'"}))
        return 3
    try:
        card = json.loads(Path(a.card).read_text())
        truth = json.loads(Path(a.truth).read_text()) if a.truth else card
        check(card)
        check(truth)
        tv = json.loads(a.truth_values)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "reason": str(exc)}))  # bad input: exit 2 (core/status.py)
        return 2
    rep = {"fit": fit(card), "closure": asimov_closure(card, truth, tv)}
    text = json.dumps(rep, indent=1)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0 if rep["closure"]["status"] == "pass" else 1


# ------------------------------------------------------------------------------- model-spec/1 adapter (R1b)
MODEL_SPEC_ID = "pyhf-workspace"


def _model_spec_factory(doc, *, blocks, allow_plugin=False, base_dir=None):
    """model-spec adapter of a card through its pyhf workspace (to_pyhf, normsys code4, NumPy backend in float64):
    -ln L = -model.logpdf, which keeps every constant (ln n!, Gaussian normalizations: nll.constants full). Optional
    dependency: without pyhf the adapter refuses (ModelSpecError) and its tests skip. A document's parameter table must
    use pyhf's names in pyhf's order (par_order: by modifier type, then by first use over the channels and samples in
    alphabetical order; the refusal prints it). A card without a table keeps the card's order (the poi first,
    core/stats/model_spec.py), and from_document matches it by name (Binding.names), also in the toys; the auxiliary
    values stay in pyhf's auxdata order (Binding.aux_names) at the end of the data block pyhf_data; a block aux
    replaces them there."""
    from core.stats.model_spec import Binding, ModelSpecError, _card_parameters, parameters_from
    try:
        import numpy as np
        import pyhf
    except ImportError as exc:
        raise ModelSpecError(f"{MODEL_SPEC_ID} needs pyhf and NumPy (optional dependency): {exc}") from exc
    try:
        spec = to_pyhf(doc)
    except CardRefused as exc:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: {exc}") from exc
    pyhf.set_backend("numpy")
    ws = pyhf.Workspace(spec)
    model = ws.model(modifier_settings={"normsys": {"interpcode": "code4"}})
    obs = np.asarray(ws.data(model), dtype=np.float64)
    own = []            # one name per scalar parameter
    for name in model.config.par_order:
        sl = model.config.par_slice(name)
        own += [name] if sl.stop - sl.start == 1 else [f"{name}[{k}]" for k in range(sl.stop - sl.start)]
    if doc.get("parameters") and [p.get("name") for p in doc["parameters"]] != own:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: the parameter table must follow pyhf's order {own}")
    table = {p.name: p for p in (parameters_from(doc["parameters"]) if doc.get("parameters") else _card_parameters(doc))}
    if sorted(table) != sorted(own):
        raise ModelSpecError(f"{MODEL_SPEC_ID}: the card's parameters {list(table)} are not those of its pyhf workspace "
                             f"{own} (a parameter of a validation region only is not fitted)")
    aux_names = tuple(model.config.auxdata_order)       # to_pyhf writes normsys only: one value per constrained parameter
    flat = {"pyhf_data": obs.tolist()}
    flat.update({k: v for k, v in blocks.items() if k != "aux"})
    if "aux" in blocks:
        if "pyhf_data" in blocks:
            raise ModelSpecError(f"{MODEL_SPEC_ID}: give the auxiliary values in aux or in pyhf_data, not in both")
        if len(blocks["aux"]) != len(aux_names):
            raise ModelSpecError(f"{MODEL_SPEC_ID}: aux has {len(blocks['aux'])} values, the model {len(aux_names)} "
                                 f"constrained parameters {list(aux_names)}")
        flat["pyhf_data"] = obs.tolist()[:len(obs) - len(aux_names)] + list(blocks["aux"])

    def nll(th, b):
        return -float(model.logpdf(np.asarray(th, dtype=np.float64), np.asarray(b["pyhf_data"], dtype=np.float64))[0])

    # roles and bounds of the document, not pyhf's suggestions, as in ModelSpec.nll and the builtin likelihoods
    generator = toy_generator(model, nll, flat["pyhf_data"], [(table[n].lower, table[n].upper) for n in own],
                              [table[n].role for n in own])
    return Binding(nll, flat, {"pyhf_data": [len(obs)]}, None, generator, None, GENERATOR_KINDS, "numpy-pcg64", None,
                   {"tool": "pyhf", "pyhf_version": getattr(pyhf, "__version__", "?")}, tuple(own), aux_names), None


GENERATOR_KINDS = ("conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior", "plug-in")


def constraint_rows(model) -> list:
    """(first parameter index, pdf type, width) per auxiliary datum in pyhf's auxdata order: width is the Gaussian
    sigma (normal) or the Poisson factor tau (poisson: aux ~ Poisson(tau theta)). Reads only model.config
    (auxdata_order, par_slice, param_set(name).pdf_type, .sigmas if set, .factors), so a stand-in object can test it."""
    cfg = model.config
    out = []
    for name in cfg.auxdata_order:
        sl, ps = cfg.par_slice(name), cfg.param_set(name)
        kind = getattr(ps, "pdf_type", None)
        if kind == "normal":    # pyhf sets no sigmas attribute when every width is 1 (normsys, histosys)
            sigmas = getattr(ps, "sigmas", None)
            widths = [1.0] * (sl.stop - sl.start) if sigmas is None else list(sigmas)
        else:
            widths = list(ps.factors) if kind == "poisson" else None
        if widths is None:
            raise ValueError(f"constraint of {name!r}: pdf type {kind!r} is neither normal nor poisson")
        for k, w in enumerate(widths):
            out.append((sl.start + k, kind, float(w)))
    return out


def bounded_minimum(f, x0, bounds) -> list:
    """Minimum of f within bounds (projected Newton, numerical derivatives taken inside the bounds). A parameter rests on
    a bound only while the derivative there points outward, so one that starts or lands on a bound is released when the
    minimum lies inside. A direction in which f does not change keeps its value. Accepted when the expected decrease
    of f over the released parameters is at most fit_diagnostics.EDM_TOL; otherwise EnsembleError."""
    import numpy as np
    from core.stats.fit_diagnostics import EDM_TOL
    from core.stats.toy_ensemble import EnsembleError
    lo = np.array([-np.inf if b[0] is None else b[0] for b in bounds], dtype=float)
    hi = np.array([np.inf if b[1] is None else b[1] for b in bounds], dtype=float)
    x, k = np.clip(np.asarray(x0, dtype=float), lo, hi), len(bounds)

    def value(z):
        v = float(f([float(t) for t in z]))
        return v if np.isfinite(v) else np.inf

    fx, edm = value(x), np.inf
    small = np.full(k, np.inf)      # the largest step allowed so far (see below)
    for _ in range(200):
        h = np.minimum(np.minimum(1e-4 * np.maximum(1.0, np.abs(x)), (hi - lo) / 8), small)
        c, e = np.clip(x, lo + 2 * h, hi - 2 * h), np.diag(h)       # every point of the differences is inside
        fc, up, down = value(c), [value(c + d) for d in e], [value(c - d) for d in e]
        g, hess = np.zeros(k), np.zeros((k, k))
        for a in range(k):
            g[a] = (up[a] - down[a]) / (2 * h[a])
            hess[a, a] = (up[a] - 2 * fc + down[a]) / h[a] ** 2
            for b in range(a):
                hess[a, b] = hess[b, a] = (value(c + e[a] + e[b]) - value(c + e[a] - e[b]) - value(c - e[a] + e[b])
                                           + value(c - e[a] - e[b])) / (4 * h[a] * h[b])
        # a step above 1e-2 of the parameter's own error 1 / sqrt(d2f/dx2) (a normalization of order 1e-4 of a large
        # yield) does not see the minimum, or leaves the domain of f: repeat with a smaller one
        diag = np.diag(hess)
        wide = np.array([not np.isfinite(diag[a]) or (diag[a] > 0 and h[a] * np.sqrt(diag[a]) > 1e-2) for a in range(k)])
        if wide.any() and np.isfinite(fx) and np.all(h[wide] > 1e-14 * np.maximum(1e-3, np.abs(x[wide]))):
            small[wide] = h[wide] / 10
            continue
        if not (np.all(np.isfinite(g)) and np.all(np.isfinite(hess))):
            break
        g = g + hess @ (x - c)
        flat = np.array([up[a] == fc == down[a] for a in range(k)])
        move = ~(flat | ((x <= lo) & (g >= 0)) | ((x >= hi) & (g <= 0)))
        if not move.any():
            return [float(v) for v in x]
        unit = np.ones(int(move.sum()))
        w, u = np.linalg.eigh(hess[np.ix_(move, move)])
        if np.abs(w).min() < 1e-10 * max(1.0, float(np.abs(w).max())):   # parameters of very different size: in units of
            unit = np.where(diag[move] > 0, np.sqrt(np.abs(diag[move])), 1.0)     # their errors, or the floor below hides one
            w, u = np.linalg.eigh(hess[np.ix_(move, move)] / np.outer(unit, unit))
        w = np.maximum(np.abs(w), 1e-10 * max(1.0, float(np.abs(w).max())))
        step = np.zeros(k)
        step[move] = -(u @ ((u.T @ (g[move] / unit)) / w)) / unit
        edm, t, trial, f_trial = -0.5 * float(g @ step), 1.0, x, np.inf
        while t > 1e-12:
            trial = np.clip(x + t * step, lo, hi)
            f_trial = value(trial)
            if f_trial < fx:
                break
            t /= 2
        if not f_trial < fx:
            if edm <= EDM_TOL:
                return [float(v) for v in x]
            break
        x, fx = trial, f_trial
        if edm <= 1e-10:
            return [float(v) for v in x]
    raise EnsembleError(f"{MODEL_SPEC_ID}: the conditional fit of the nuisances did not converge (expected decrease "
                        f"{edm:.2g}): no toy is generated")


def toy_generator(model, nll, pyhf_data, bounds, roles):
    """The model-spec generator(kind, theta, aux_obs) -> generate(rng, index) of a pyhf model (INF-1): main counts
    ~ Poisson(model.expected_actualdata(theta_gen)); auxiliary data per constraint (normal: theta + sigma N(0, 1);
    poisson: Poisson(tau theta) ... as pyhf's constraint terms); conditional kinds generate at the nuisances' best fit
    to the observed data with the POI (and fixed parameters) held, fitted by bounded_minimum inside the parameter
    bounds (a fit that does not converge is refused); unconditional-prior draws the constrained nuisances per toy from their constraint given the observed
    auxiliary data (normal: N(aux, sigma); poisson: Gamma(aux, 1/tau)). A toy's data block is pyhf_data = main + aux.
    The numpy-pcg64 generator of toy_ensemble (seeded by toy_seed) is the only randomness."""
    rows = constraint_rows(model)
    n_main = len(pyhf_data) - len(rows)
    aux_nominal = [float(v) for v in pyhf_data[n_main:]]
    free = [i for i, r in enumerate(roles) if r == "nuisance"]

    def conditional(th, aux):
        """Nuisances at their best fit within their bounds, POI and fixed parameters held."""
        block = {"pyhf_data": list(pyhf_data[:n_main]) + list(aux)}

        def f(x):
            z = list(th)
            for v, i in zip(x, free):
                z[i] = v
            return nll(z, block)
        z = list(th)
        if free:
            for v, i in zip(bounded_minimum(f, [th[i] for i in free], [bounds[i] for i in free]), free):
                z[i] = v
        return z

    def generator(kind, th, aux_obs):
        aux0 = aux_nominal if aux_obs is None else [float(v) for v in aux_obs]
        if len(aux0) != len(rows):
            raise ValueError(f"aux_obs has {len(aux0)} values, the model {len(rows)} auxiliary data")
        th_gen = conditional(list(th), aux0) if kind.startswith("conditional") else list(th)

        def generate(rng, index):
            t = list(th_gen)
            if kind == "unconditional-prior":
                for (i, form, w), a in zip(rows, aux0):
                    t[i] = float(rng.gamma(a, 1.0 / w)) if form == "poisson" and a > 0 else (
                        0.0 if form == "poisson" else float(a + w * rng.normal()))
            expected = [max(float(v), 0.0) for v in model.expected_actualdata(t)]
            main = [float(rng.poisson(v)) for v in expected]
            if kind == "conditional-fluctuated-aux":
                aux = [float(rng.poisson(max(w * t[i], 0.0))) if form == "poisson" else float(t[i] + w * rng.normal())
                       for i, form, w in rows]
            else:
                aux = list(aux0)
            from core.stats.model_spec import Toy
            return Toy({"pyhf_data": main + aux}, tuple(aux), tuple(t))
        return generate
    return generator


def register_model_spec_adapter() -> None:
    from core.stats.model_spec import register_adapter
    register_adapter(MODEL_SPEC_ID, _model_spec_factory)


register_model_spec_adapter()


_ = Report  # re-exported for callers that build reports themselves
if __name__ == "__main__":
    sys.exit(main())

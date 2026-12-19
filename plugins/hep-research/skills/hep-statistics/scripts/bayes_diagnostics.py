#!/usr/bin/env python3
"""Convergence diagnostics for MCMC chains, prior-sensitivity reweighting, and a demonstration sampler.

Purpose: the Bayesian invariant "state the priors, the sampler and its convergence diagnostics" needs numbers. This
script computes them for chains you supply, and (INF-3) runs the general sampler, the evidence and Bayes factors on a
model-spec model. Needs NumPy.

Subcommands:
  diagnose   chains from JSON {"param": [[chain 1 draws], [chain 2 draws], ...], ...} or a .npy array of shape
             (chains, draws) or (chains, draws, params). Per parameter: rank-normalized split-R-hat (the maximum of
             the bulk and the folded, tail-sensitive versions), bulk ESS, tail ESS (the smaller ESS of the 5% and 95%
             quantile indicators), and the Monte Carlo standard error of requested quantiles (Vehtari, Gelman, Simpson,
             Carpenter, Buerkner 2021, Bayesian Analysis 16, doi:10.1214/20-BA1221). Status per parameter and overall:
             converged     R-hat < --rhat-max (1.01) and bulk and tail ESS >= --min-ess-per-chain (100) x chains;
             not-converged otherwise;
             incomplete    fewer than 2 chains or fewer than 50 draws per chain: the diagnostics cannot be computed
                           reliably (4 or more chains are recommended; fewer is flagged).
             Applicability (hep-statistics T2; operation diagnose of contracts/tool_contracts/bayes_diagnostics.json;
             --applicability FILE): "assumption_ledger" with rhat-below-max and ess-sufficient (fail: the
             not-converged verdict above, status and exit unchanged) and recommended-chains (warn below 4 chains,
             RECOMMENDED_CHAINS); none is listed for an incomplete run (the diagnostics were not computed).
  reweight   importance-reweight posterior draws to another prior: JSON {"param": "mu", "draws": [...],
             "old_prior": PRIOR, "new_prior": PRIOR, "quantiles": [0.5, 0.95]} with PRIOR one of
             {"form": "uniform", "low", "high"}, {"form": "normal", "mean", "sd"}, {"form": "lognormal", "mu", "sigma"},
             {"form": "exponential", "rate"}, {"form": "gamma", "shape", "rate"}, {"form": "halfnormal", "sd"}.
             Reports the shift of each quantile and the weight ESS (sum w)^2 / sum w^2. When the weight ESS is below
             --min-ess-fraction (10% [Proposal]) of the draws, or the new prior puts mass where the old one had none,
             the result says a rerun is required: reweighting cannot represent it.
  demo-sampler  a seeded random-walk Metropolis sampler for the counting model n ~ Pois(s + b), known b, flat prior
             on s >= 0 (the model of skills/hep-measurement/scripts/counting_reference.py). A DEMONSTRATION and test
             oracle only, not a production sampler. Prints the upper credible bound with its MCSE and the diagnostics;
             --artifact FILE writes a statistical-result (paradigm bayesian, status synthetic) with them.
             --sampler core-metropolis runs the same model on the general sampler (default demo: unchanged apart
             from an added "sampler" key and three more provenance code paths in the artifact).
  posterior  general posterior (INF-3): JSON {"model": model-spec document, "data"?: blocks, "priors": {param:
             {"component": <R8 prior id>, "params": {...}}} for every free parameter, "sensitivity"?: {param: [prior,
             ...]}, "start"?, "scales"?, "seed", "draws"? (5000), "chains"? (4), "burn"? (= draws), "quantiles"?,
             "sampler"? (R8 sampler id, default core-metropolis), "sampler_params"?}. Quantiles with their MCSE,
             R-hat, bulk and tail ESS per parameter, the prior-sensitivity report (importance reweighting to the
             alternatives) and the assumption ledger. Conditions (--applicability overrides): rhat-max <= 1.01,
             ess-bulk-min and ess-tail-min >= 400 [Proposal] (on_fail fail: status failed, exit 1), chains-min 2 and
             draws-min 50 (reject), quantile-mcse (fail); every prior needs a sensitivity report (else incomplete,
             exit 3). --extension-registry FILE with --allow-plugin adds user priors and samplers (R8).
  evidence   ln Z of the same input by core nested sampling ("n_live"? 400, "n_steps"? 20 + 10 d, "dlogz"? 0.01),
             the evidence of record, cross-checked by bridge sampling on draws of the general sampler
             (evidence-bridge-agreement: |difference| <= 3 [Proposal] combined standard errors, else failed); priors
             must be proper with a finite support (evidence-proper-priors: refused); the sensitivity alternatives are
             rerun with the nested sampler.
  bayes-factor  {"models": {label: evidence input, label: evidence input}, "shared": [params], shared keys
             (seed, n_live, ...) at the top}: ln B of the first label over the second with its error. Refused when a
             parameter not shared by both models has an improper prior (bayes-factor-proper-nonshared), when the
             models differ in data or constant-term convention (bayes-factor-same-data: model-spec data hash,
             nll.constants and dropped_terms must agree, and the family unless constants is full; an NLL that holds
             its data itself must declare nll.data_sha256), or when a shared
             parameter has different priors (bayes-factor-shared-priors); incomplete without an alternative prior
             for every non-shared parameter (bayes-factor-prior-range: the scan of ln B over those alternatives is
             required). Each model's convergence items are in the ledger under applicability:bayes-factor_model-<k>.
  import     saved output of an external sampler (core/stats/sampler_formats.py; not run against the packages in
             the plugin's test environment): --format emcee (get_chain() .npy), arviz-npz (posterior arrays and
             diverging, numpy.savez), dynesty-npz (logz, logzerr, samples, logwt) or ultranest-dir (log_dir). Chains
             are diagnosed as by diagnose (--out writes them as diagnose input); divergences > 0 give fit_status
             converged-with-warnings at best; evidence formats report the package's own ln Z and weighted quantiles.

Exit codes: 0 converged / ok; 1 not converged, or reweighting not representable, or (posterior, evidence,
bayes-factor) failed or refused; 2 rejected input; 3 incomplete.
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
import math
import re
import sys
from pathlib import Path

_SHA256 = re.compile(r"[0-9a-f]{64}")
# the nll block model_spec.from_document binds a card-form document (no nll) to: the binned-poisson builtin with
# constants theta-free-dropped and no dropped_terms named; the card form's convention and family are read from it
_CARD_NLL = {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
             "constants": "theta-free-dropped"}

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from core.protected.guard import guard, protected_main  # noqa: E402

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

from core.stats.mcmc import (MIN_CHAINS, MIN_DRAWS, RECOMMENDED_CHAINS, _autocov, _beta_ppf, _ess,  # noqa: E402,F401
                              _normal_quantile, _rank_normalize, _rhat, _split, classify, diagnose_param,
                              weighted_quantile)


def diagnose(chains, quantiles, rhat_max, min_ess_per_chain):
    guard("bayes_diagnostics.diagnose")
    params = {}
    for name, x in chains.items():
        r = diagnose_param(x, quantiles)
        r["status"] = classify(r, rhat_max, min_ess_per_chain)
        params[name] = r
    statuses = {r["status"] for r in params.values()}
    overall = "incomplete" if "incomplete" in statuses else ("not-converged" if "not-converged" in statuses else "converged")
    return {"status": overall, "rhat_max": rhat_max, "min_ess_per_chain": min_ess_per_chain, "parameters": params,
            "method": "rank-normalized split-R-hat (bulk and folded), bulk and tail ESS, quantile MCSE; Vehtari et al. 2021"}


# ---------------------------------------------------------------- prior reweighting
def _log_prior(spec, x):
    f = spec.get("form")
    x = np.asarray(x, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        if f == "uniform":
            lo, hi = float(spec["low"]), float(spec["high"])
            return np.where((x >= lo) & (x <= hi), -math.log(hi - lo), -np.inf)
        if f == "normal":
            mu, sd = float(spec["mean"]), float(spec["sd"])
            return -0.5 * ((x - mu) / sd) ** 2 - math.log(sd)
        if f == "halfnormal":
            sd = float(spec["sd"])
            return np.where(x >= 0, -0.5 * (x / sd) ** 2 - math.log(sd), -np.inf)
        if f == "lognormal":
            mu, s = float(spec["mu"]), float(spec["sigma"])
            return np.where(x > 0, -0.5 * ((np.log(x) - mu) / s) ** 2 - np.log(x) - math.log(s), -np.inf)
        if f == "exponential":
            r = float(spec["rate"])
            return np.where(x >= 0, math.log(r) - r * x, -np.inf)
        if f == "gamma":
            k, r = float(spec["shape"]), float(spec["rate"])
            return np.where(x > 0, (k - 1) * np.log(x) - r * x, -np.inf)
    raise ValueError(f"unknown prior form {f!r}")


def _support_exceeds(old, new):
    """True when the new prior has mass where the old prior has none (checked for the bounded forms)."""
    def bounds(s):
        f = s.get("form")
        if f == "uniform":
            return float(s["low"]), float(s["high"])
        if f == "normal":
            return -math.inf, math.inf
        return 0.0, math.inf
    (ol, oh), (nl, nh) = bounds(old), bounds(new)
    return nl < ol or nh > oh


def reweight(doc, min_ess_fraction=0.10):
    x = np.asarray(doc["draws"], float)
    if x.ndim != 1 or x.size < MIN_DRAWS or not np.all(np.isfinite(x)):
        raise ValueError(f"draws must be a finite flat list of at least {MIN_DRAWS} values")
    qs = [float(q) for q in doc.get("quantiles", [0.05, 0.5, 0.95])]
    lo_old = _log_prior(doc["old_prior"], x)
    if np.any(~np.isfinite(lo_old)):
        raise ValueError("some draws lie outside the old prior's support")
    lw = _log_prior(doc["new_prior"], x) - lo_old
    w = np.exp(lw - np.max(lw)) if np.any(np.isfinite(lw)) else np.zeros_like(x)
    ess = float(w.sum() ** 2 / np.sum(w * w)) if w.sum() > 0 else 0.0
    res = {"param": doc.get("param", "x"), "draws": int(x.size), "weight_ess": ess, "weight_ess_fraction": ess / x.size,
           "quantiles": {}}
    if w.sum() > 0:
        for p in qs:
            old_q = float(np.quantile(x, p))
            new_q = weighted_quantile(x, w, p)
            res["quantiles"][str(p)] = {"old": old_q, "new": new_q, "shift": new_q - old_q}
    problems = []
    if ess < min_ess_fraction * x.size:
        problems.append(f"weight ESS {ess:.1f} is below {min_ess_fraction:.0%} of the draws")
    if _support_exceeds(doc["old_prior"], doc["new_prior"]):
        problems.append("the new prior has support where the old prior had none")
    res["status"] = "rerun-required" if problems else "ok"
    if problems:
        res["reason"] = "; ".join(problems) + ": rerun the sampler with the new prior, do not reweight"
    return res, (1 if problems else 0)


# ---------------------------------------------------------------- demonstration sampler
def demo_sampler(n, b, chains, draws, seed, step=1.0, burn=1000):
    """Random-walk Metropolis for p(s | n) proportional to Pois(n | s + b), s >= 0. Demonstration only."""
    rng = np.random.default_rng(seed)
    out = np.empty((chains, draws))

    def logp(s):
        return -np.inf if s < 0 else (n * math.log(s + b) if n > 0 else 0.0) - (s + b)
    from core.stats.mcmc import random_walk_metropolis  # the shared fixed-kernel loop (R5b)
    for c in range(chains):
        s = rng.exponential(1.0 + n)
        run = random_walk_metropolis(logp, s, logp(s), burn + draws, rng, lambda v, g: v + step * g.normal(),
                                     keep_from=burn)
        out[c, :] = run["kept"]
    return out


# ---------------------------------------------------------------- general engine (INF-3)
ENTRY = "skills/hep-statistics/scripts/bayes_diagnostics.py"
DEFAULT_QUANTILES = (0.05, 0.5, 0.95)
EXIT = {"ok": 0, "failed": 1, "refused": 1, "incomplete": 3}


class BayesInputError(ValueError):
    """Unusable input of posterior, evidence, bayes-factor or import (rejected, exit 2)."""


def _read_json(path) -> dict:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise BayesInputError("the input is a JSON object")
    return doc


def _int(doc, key, default, lo=1):
    v = doc.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int) or v < lo:
        raise BayesInputError(f"{key} must be an integer >= {lo}")
    return v


def _quantiles(doc):
    qs = doc.get("quantiles", list(DEFAULT_QUANTILES))
    if not isinstance(qs, list) or not qs or not all(isinstance(q, (int, float)) and 0 < q < 1 for q in qs):
        raise BayesInputError("quantiles is a non-empty list of numbers in (0, 1)")
    return tuple(float(q) for q in qs)


class _Setup:
    """One model with its priors, start point and the R8 selections of the run."""

    def __init__(self, doc: dict, args, opts, reg, base_dir: Path, label: str = "", tag: str = "",
                 used: set | None = None) -> None:
        from core.stats import extension_points as xp
        from core.stats import model_spec
        where = f"{label}: " if label else ""
        if not isinstance(doc.get("model"), dict):
            raise BayesInputError(f"{where}model is a model-spec document (core/stats/model_spec.py)")
        try:
            self.model = model_spec.from_document(doc["model"], allow_plugin=bool(getattr(args, "allow_plugin", False)),
                                                  base_dir=base_dir, dataset=doc.get("data"))
        except model_spec.ModelSpecError as exc:
            raise BayesInputError(f"{where}model: {exc}") from None
        self.free = [p for p in self.model.parameters if p.role != "fixed"]
        self.names = [p.name for p in self.free]
        if not self.names:
            raise BayesInputError(f"{where}the model has no free parameter")
        priors = doc.get("priors")
        if not isinstance(priors, dict) or set(priors) != set(self.names):
            raise BayesInputError(f"{where}priors names exactly the free parameters {self.names} (a missing prior is "
                                  "not a flat prior)")
        self.selections, self.priors, self.prior_kind, self.improper = [], {}, {}, {}
        self.tag = tag
        self.used = used if used is not None else set()
        for n, t in zip(self.names, _tags(self.names)):
            sel, lp, support = self._prior(xp, reg, priors[n], opts, f"{where}priors.{n}")
            _retag(sel, f"{tag}-{t}" if tag else t, self.used)
            self.selections.append(sel)
            self.priors[n] = (lp, support)
            self.prior_kind[n] = "uniform" if sel.component.component_id == "uniform" and not sel.component.user_supplied \
                else "tabulated"
            self.improper[n] = bool(sel.notes.get("improper"))
        self.by_name = dict(zip(self.names, self.selections))
        alts = doc.get("sensitivity", {})
        if not isinstance(alts, dict) or set(alts) - set(self.names):
            raise BayesInputError(f"{where}sensitivity maps free parameters to lists of alternative priors")
        self.alternatives, self.alt_records = {}, []
        for n, lst in alts.items():
            if not isinstance(lst, list) or not lst:
                raise BayesInputError(f"{where}sensitivity.{n} is a non-empty list of priors")
            rows = []
            for k, spec in enumerate(lst):
                sel, lp, support = self._prior(xp, reg, spec, opts, f"{where}sensitivity.{n}[{k}]")
                label_k = f"{spec['component']}{json.dumps(spec.get('params', {}), sort_keys=True)}"
                rows.append((label_k, lp, support, sel))
                self.alt_records.append(dict(sel.record(), parameter=n, alternative=label_k))
            self.alternatives[n] = rows
        init = {p.name: p.init for p in self.model.parameters}
        start = doc.get("start", {})
        scales = doc.get("scales", {})
        for key, val in (("start", start), ("scales", scales)):
            if not isinstance(val, dict) or set(val) - set(self.names) or not all(
                    isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in val.values()):
                raise BayesInputError(f"{where}{key} maps free parameters to finite numbers")
        if any(v <= 0 for v in scales.values()):
            raise BayesInputError(f"{where}scales must be positive")
        self.x0 = [float(start.get(n, init[n])) for n in self.names]
        self.scales = [float(scales.get(n, 1.0)) for n in self.names]
        self._fixed = init

    @staticmethod
    def _prior(xp, reg, spec, opts, where):
        if not isinstance(spec, dict) or not isinstance(spec.get("component"), str) or not isinstance(
                spec.get("params", {}), dict):
            raise BayesInputError(f"{where}: a prior is {{'component': <id>, 'params': {{...}}}}")
        sel = _select(xp, reg, "prior", spec["component"], spec.get("params", {}), opts)
        lp = sel.prior()
        return sel, lp, tuple(sel.notes["support"])

    def theta(self, free):
        full = dict(self._fixed)
        full.update(zip(self.names, free))
        return [full[p.name] for p in self.model.parameters]

    def log_likelihood(self, free) -> float:
        return -self.model.nll(self.theta(free))

    def log_posterior(self, free) -> float:
        lp = 0.0
        for n, v in zip(self.names, free):
            lp += self.priors[n][0](float(v))
            if lp == -math.inf:
                return -math.inf
        return lp + self.log_likelihood(free)

    def _nll(self) -> dict:
        """The model's nll block; for the card form (no nll) the block model_spec builds for it (_CARD_NLL)."""
        nll = self.model.doc.get("nll")
        if nll is None:
            return _CARD_NLL
        return nll if isinstance(nll, dict) else {}

    def convention(self) -> dict:
        """The constant-term convention of exp(-nll): ln Z is defined only up to the terms nll drops (model-spec
        nll.constants and dropped_terms), so two ln Z values compare only on the same data and convention."""
        nll = self._nll()
        # no data blocks: the hash of an empty block set says nothing; only a declared nll.data_sha256 (64 lower-case
        # hex digits, the schema's form) identifies the data a plugin NLL holds itself (None: not identified)
        if self.model.blocks:
            sha, src = self.model.data_sha256(), "blocks"
        else:
            want = nll.get("data_sha256")
            ok = isinstance(want, str) and _SHA256.fullmatch(want) is not None
            sha = want if ok else None
            src = "declared nll.data_sha256" if ok else ("not identified" if want is None else
                                                         "not identified (nll.data_sha256 is not 64 lower-case hex digits)")
        return {"constants": nll.get("constants"), "dropped_terms": sorted(nll.get("dropped_terms") or []),
                "data_sha256": sha, "data_from": src, "family": self.family()}

    def family(self):
        """The likelihood family: a builtin's from its ref (model_spec checks a declared family against it), the
        card form's binned-poisson, otherwise the declared nll.family when it is one of model_spec.FAMILIES; None
        when undeclared or unknown (the schema has no default)."""
        nll = self._nll()
        impl = nll.get("implementation") or {}
        if impl.get("kind") == "builtin":
            return impl["ref"].split("/", 1)[0]
        from core.stats.model_spec import FAMILIES
        fam = nll.get("family")
        return fam if isinstance(fam, str) and fam in FAMILIES else None

    def prior_key(self, n):
        s = self.by_name[n]
        return {"component": s.component.component_id, "params": s.params, "user_supplied": s.component.user_supplied}

    def describe(self) -> dict:
        conv = self.convention()
        return {"free_parameters": self.names, "family": conv["family"], "data_sha256": conv["data_sha256"],
                "priors": [{"parameter": n, "component": s.component.component_id, "params": s.params,
                            "support": list(self.priors[n][1]), "improper": self.improper[n],
                            "ledger_source": s.ctx.source}
                           for n, s in zip(self.names, self.selections)]}


def _sampler(xp, reg, doc, opts, setup, burn):
    sid = doc.get("sampler", "core-metropolis")
    params = doc.get("sampler_params", {})
    if not isinstance(sid, str) or not isinstance(params, dict):
        raise BayesInputError("sampler is a component id and sampler_params an object")
    if sid == "core-metropolis":
        params = dict(params, scales=setup.scales, burn=burn)
    sel = _select(xp, reg, "sampler-optimizer", sid, params, opts)
    if sel.component.declares.get("kind") != "sampler":
        raise BayesInputError(f"sampler {sid!r} is an optimizer, not a sampler")
    return sel


def _retag(sel, tag: str, used: set) -> None:
    """Give an R8 Selection's ledger items the source applicability:<point>_<id>_<tag>. One Selection per parameter
    (and per model of a bayes-factor run) would otherwise repeat (source, name), which contracts.validate refuses
    (stats.ledger_duplicate). used: the sources taken in this run; a source that would repeat one (after the
    63-character truncation, or when two parameter names map to the same tag) gets a hashed suffix instead; the
    describe() priors give each prior's source."""
    import hashlib
    old = sel.ctx.source
    base = sel.ctx.decl["method"]
    method, k = f"{base}_{tag}"[:63], 0
    while method in used:
        k += 1
        method = f"{base[:50]}_{hashlib.sha256(f'{tag}#{k}'.encode()).hexdigest()[:12]}"
    used.add(method)
    sel.ctx.decl = dict(sel.ctx.decl, method=method)
    for item in sel.ctx.items:
        if item["source"] == old:
            item["source"] = sel.ctx.source


def _tags(names) -> list[str]:
    """Ledger-safe tags ([a-z0-9_-]) of the parameter names, unique; p<k> where a name does not give one."""
    out = []
    for k, n in enumerate(names):
        t = re.sub(r"[^a-z0-9_-]", "-", n.lower()).strip("-_")[:24]
        out.append(t if t and t not in out else f"p{k + 1}")
    return out


def _only(opts, ids):
    """The --applicability options with the overrides restricted to the condition ids of one Context."""
    return dict(opts, overrides=[o for o in opts["overrides"] if o["condition"] in ids])


def _select(xp, reg, point, cid, params, opts):
    """xp.select with the overrides that belong to this component's Context (each Context refuses the others)."""
    comp = reg.get(point, cid)
    t = xp.POINT_TABLE[point]
    conds = list(t["conditions"]) + list(t.get("user_conditions" if comp.user_supplied else "builtin_conditions", []))
    conds += list(comp.applicability.get("conditions", []))
    return xp.select(reg, point, cid, params=params, options=_only(opts, {c["id"] for c in conds}),
                     error=BayesInputError)


def _context(op, opts, part=None):
    """The operation's Context; part (e.g. "model-1") gives a sub-Context with its own ledger source
    applicability:<op>_<part>, so that the items of each model of a bayes-factor run stay in the ledger."""
    from core.stats import applicability
    decl = applicability.load(ENTRY, op)
    if part:
        decl = dict(decl, method=f"{decl['method']}_{part}")
    return applicability.Context(decl, _only(opts, {c["id"] for c in decl.get("conditions", [])}),
                                 error=BayesInputError)


def _merge(ctx, sub) -> None:
    """Carry a sub-Context's own items, warnings, incomplete reasons and status into the run's Context."""
    ctx.items += [i for i in sub.items if i["source"] == sub.source]
    ctx.warnings += [w for w in sub.warnings if w not in ctx.warnings]
    for r in sub.incomplete_reasons:
        ctx._incomplete(r)
    for k, v in sub.fired.items():
        ctx.fired.setdefault(k, v)
    ctx._raise_status(sub._status)


def _overrides_used(opts, ctx, sels):
    known = set(ctx.conditions)
    for sel in sels:
        known |= set(sel.ctx.conditions)
    unknown = sorted({o["condition"] for o in opts["overrides"]} - known)
    if unknown:
        raise BayesInputError(f"override of {unknown}: no such applicability condition of this run")


def _run_posterior(setup, sampler_sel, ctx, doc, quantiles):
    from core.stats import mcmc
    draws = _int(doc, "draws", 5000)
    chains = _int(doc, "chains", 4)
    seed = doc.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise BayesInputError("seed is a non-negative integer (required)")
    res = mcmc.posterior(setup.log_likelihood, setup.priors, setup.names, setup.x0, ctx, draws=draws, chains=chains,
                         seed=seed, quantiles=quantiles, sample=sampler_sel.sample, scales=setup.scales,
                         alternatives={n: [(lab, lp, sup) for lab, lp, sup, _ in rows]
                                       for n, rows in setup.alternatives.items()})
    return res, seed


def _parameters(res) -> dict:
    out = {}
    arr = res["draws"]
    for j, (n, r) in enumerate(res["summary"].items()):
        x = arr[:, :, j]
        out[n] = dict(r, mean=float(x.mean()), sd=float(x.std(ddof=1)))
    return out


def _fulfil_reweighting(setup, report):
    for n, sel in setup.by_name.items():
        rows = [r for r in (report or {}).get("alternatives", []) if r["parameter"] == n]
        if not rows:
            continue
        bad = [r for r in rows if not r["representable"]]
        shifts = [abs(q["shift"]) for r in rows for q in r["quantiles"].values()]
        sel.fulfil("prior-sensitivity", {
            "method": "importance reweighting to alternative priors", "outcome": "undecided" if bad else "holds",
            "verdict": (f"{len(bad)} alternative(s) not representable by reweighting: rerun with them" if bad else
                        f"{len(rows)} alternative(s); largest quantile shift {max(shifts) if shifts else 0:.4g}")})


def cmd_posterior(args) -> tuple[dict, int]:
    from core.stats import applicability, extension_points as xp
    doc = _read_json(args.input)
    opts = applicability.read_options(args.applicability, BayesInputError)
    reg = xp.registry()
    if args.extension_registry:
        xp.load_user_file(reg, args.extension_registry, allow_plugin=args.allow_plugin)
    quantiles = _quantiles(doc)
    ctx = _context("posterior", opts)
    sels = []
    try:
        setup = _Setup(doc, args, opts, reg, Path(args.input).resolve().parent)
        sels = list(setup.selections)
        burn = doc.get("burn")
        if burn is not None and (isinstance(burn, bool) or not isinstance(burn, int) or burn < 0):
            raise BayesInputError("burn is an integer >= 0")
        smp = _sampler(xp, reg, doc, opts, setup, burn)
        sels.append(smp)
        _overrides_used(opts, ctx, sels)
        res, seed = _run_posterior(setup, smp, ctx, doc, quantiles)
    except xp.ComponentRefused as exc:
        out = ctx.finish({"status": "ok", "operation": "posterior", "error": str(exc)})
        return xp.finish(out, sels + ([exc.selection] if exc.selection not in sels else []), base="refused"), 1
    _fulfil_reweighting(setup, res.get("prior_sensitivity"))
    out = {"status": "ok", "operation": "posterior", "paradigm": "bayesian",
           "method": "general sampler (R8 point sampler-optimizer) with rank-normalized split R-hat, bulk and tail ESS "
                     "and quantile MCSE (Vehtari et al. 2021)",
           "model": setup.describe(), "parameters": _parameters(res), "convergence": res["convergence"],
           "sampler": dict(res["sampler"], name=smp.component.component_id), "quantiles": list(quantiles)}
    if "prior_sensitivity" in res:
        out["prior_sensitivity"] = res["prior_sensitivity"]
    if setup.alt_records:
        out["sensitivity_priors"] = setup.alt_records
    out = ctx.finish(out)
    out = xp.finish(out, sels)
    return out, EXIT[out["status"]]


def _evidence_of(setup, ctx, doc, xp, reg, opts, quantiles, seed_offset=0, run_bridge=True):
    from core.stats import evidence as ev
    seed = doc.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise BayesInputError("seed is a non-negative integer (required)")
    n_live = _int(doc, "n_live", 400, lo=10)
    n_steps = doc.get("n_steps")
    if n_steps is not None:
        n_steps = _int(doc, "n_steps", 1)
    dlogz = doc.get("dlogz", 0.01)
    if isinstance(dlogz, bool) or not isinstance(dlogz, (int, float)) or not dlogz > 0:
        raise BayesInputError("dlogz must be > 0")

    def ns(priors):
        try:
            tr, recs = ev.prior_transform([(setup.prior_kind[n], priors[n][0], priors[n][1]) for n in setup.names])
        except ev.BayesError as exc:
            raise BayesInputError(str(exc)) from None
        r = ev.nested_sampling(setup.log_likelihood, tr, len(setup.names), n_live=n_live, seed=seed + seed_offset,
                               n_steps=n_steps, dlogz=float(dlogz))
        r["prior_transform"] = recs
        return r
    out = {"nested": ns(setup.priors)}
    if run_bridge:
        smp = _sampler(xp, reg, doc, opts, setup, doc.get("burn"))
        res, _ = _run_posterior(setup, smp, ctx, doc, quantiles)
        out["posterior"] = {"parameters": _parameters(res), "convergence": res["convergence"],
                            "sampler": dict(res["sampler"], name=smp.component.component_id)}
        out["sampler_selection"] = smp
        if ctx.status() == "ok":
            out["bridge"] = ev.bridge_sampling(setup.log_posterior, res["draws"], seed + seed_offset)
            a = ev.agreement(out["nested"]["ln_z"], out["nested"]["ln_z_error"], out["bridge"]["ln_z"],
                             out["bridge"]["ln_z_error"], z=float(ctx.threshold("evidence-bridge-agreement")))
            zval = abs(a["difference"]) / a["combined_error"] if a["combined_error"] > 0 else math.inf
            ctx.check("evidence-bridge-agreement", zval, evidence={"value": zval, "threshold": a["z"], "op": "<=",
                                                                   "difference": a["difference"],
                                                                   "combined_error": a["combined_error"]})
            out["agreement"] = a
    # prior sensitivity: rerun the nested sampler with each alternative prior
    sens = []
    for n, rows in setup.alternatives.items():
        for lab, lp, sup, sel in rows:
            if sel.notes.get("improper"):
                raise BayesInputError(f"sensitivity.{n}: an alternative prior of an evidence must be proper")
            pri = dict(setup.priors)
            pri[n] = (lp, sup)
            kind = dict(setup.prior_kind)
            kind[n] = "uniform" if sel.component.component_id == "uniform" and not sel.component.user_supplied else "tabulated"
            saved, setup.prior_kind = setup.prior_kind, kind
            try:
                r = ns(pri)
            finally:
                setup.prior_kind = saved
            sens.append({"parameter": n, "alternative": lab, "ln_z": r["ln_z"], "ln_z_error": r["ln_z_error"],
                         "shift": r["ln_z"] - out["nested"]["ln_z"]})
    out["sensitivity"] = sens
    return out


def _fulfil_rerun(setup, sens, what="ln Z"):
    for n, sel in setup.by_name.items():
        rows = [r for r in sens if r["parameter"] == n]
        if rows:
            sel.fulfil("prior-sensitivity", {"method": "rerun with alternative priors", "outcome": "holds",
                                             "verdict": f"{len(rows)} alternative(s); largest |shift of {what}| "
                                                        f"{max(abs(r['shift']) for r in rows):.4g}"})


def cmd_evidence(args) -> tuple[dict, int]:
    from core.stats import applicability, extension_points as xp
    doc = _read_json(args.input)
    opts = applicability.read_options(args.applicability, BayesInputError)
    reg = xp.registry()
    if args.extension_registry:
        xp.load_user_file(reg, args.extension_registry, allow_plugin=args.allow_plugin)
    quantiles = _quantiles(doc)
    ctx = _context("evidence", opts)
    sels = []
    try:
        setup = _Setup(doc, args, opts, reg, Path(args.input).resolve().parent)
        sels = list(setup.selections)
        _overrides_used(opts, ctx, sels + [_sampler(xp, reg, doc, opts, setup, doc.get("burn"))])
        ctx.check("evidence-proper-priors", not any(setup.improper.values()))
        if ctx.status() != "ok":
            out = ctx.finish({"status": "ok", "operation": "evidence", "model": setup.describe()})
            return xp.finish(out, sels), 1
        r = _evidence_of(setup, ctx, doc, xp, reg, opts, quantiles)
    except xp.ComponentRefused as exc:
        out = ctx.finish({"status": "ok", "operation": "evidence", "error": str(exc)})
        return xp.finish(out, sels + ([exc.selection] if exc.selection not in sels else []), base="refused"), 1
    sels.append(r.pop("sampler_selection"))
    _fulfil_rerun(setup, r["sensitivity"])
    out = {"status": "ok", "operation": "evidence", "paradigm": "bayesian", "model": setup.describe(),
           "ln_z": r["nested"]["ln_z"], "ln_z_error": r["nested"]["ln_z_error"],
           "ln_z_convention": setup.convention(),
           "evidence_of_record": "nested sampling (core); bridge sampling is the cross-check", **r}
    out = ctx.finish(out)
    out = xp.finish(out, sels)
    return out, EXIT[out["status"]]


def cmd_bayes_factor(args) -> tuple[dict, int]:
    from core.stats import applicability, extension_points as xp
    doc = _read_json(args.input)
    opts = applicability.read_options(args.applicability, BayesInputError)
    reg = xp.registry()
    if args.extension_registry:
        xp.load_user_file(reg, args.extension_registry, allow_plugin=args.allow_plugin)
    models = doc.get("models")
    if not isinstance(models, dict) or len(models) != 2:
        raise BayesInputError("models maps two model labels to {model, data, priors, sensitivity, ...}")
    shared = doc.get("shared", [])
    if not isinstance(shared, list) or not all(isinstance(s, str) for s in shared):
        raise BayesInputError("shared is a list of parameter names common to both models")
    quantiles = _quantiles(doc)
    ctx = _context("bayes-factor", opts)
    base = Path(args.input).resolve().parent
    setups, sels, ev_out, subs, used = {}, [], {}, {}, set()
    try:
        for lab, m in models.items():
            if not isinstance(m, dict):
                raise BayesInputError(f"models.{lab} is an object")
            m = dict(m)
            for k in ("seed", "n_live", "n_steps", "dlogz", "draws", "chains", "burn", "sampler", "sampler_params"):
                if k in doc and k not in m:
                    m[k] = doc[k]
            setups[lab] = (_Setup(m, args, opts, reg, base, label=f"models.{lab}", tag=f"m{len(setups) + 1}",
                                  used=used), m)
            sels += setups[lab][0].selections
        _overrides_used(opts, ctx, sels + [_sampler(xp, reg, doc, opts, next(iter(setups.values()))[0],
                                                     doc.get("burn"))])
        for s in shared:
            if not all(s in st.names for st, _ in setups.values()):
                raise BayesInputError(f"shared parameter {s!r} is not a free parameter of both models")
        nonshared_improper = [f"{lab}.{n}" for lab, (st, _) in setups.items() for n in st.names
                              if n not in shared and st.improper[n]]
        ctx.check("bayes-factor-proper-nonshared", not nonshared_improper,
                  evidence={"improper_nonshared": nonshared_improper})
        if ctx.status() != "ok":
            out = ctx.finish({"status": "ok", "operation": "bayes-factor",
                              "reason": "with an improper prior on a parameter not shared by both models the Bayes "
                                        "factor is undefined (its arbitrary constant does not cancel)"})
            return xp.finish(out, sels), 1
        ctx.check("evidence-proper-priors", not any(v for st, _ in setups.values() for v in st.improper.values()))
        if ctx.status() != "ok":
            out = ctx.finish({"status": "ok", "operation": "bayes-factor",
                              "reason": "the evidence engine needs proper priors on the shared parameters too: give "
                                        "both models the same proper prior there (it cancels in the ratio)"})
            return xp.finish(out, sels), 1
        conv = {lab: st.convention() for lab, (st, _) in setups.items()}
        (ca, cb) = conv.values()
        differ = [k for k in ("data_sha256", "constants", "dropped_terms") if ca[k] != cb[k]]
        no_family = []
        if ca["constants"] != "full":   # dropped or saturated terms depend on the likelihood family too
            no_family = [lab for lab, c in conv.items() if c["family"] is None]
            if not no_family and ca["family"] != cb["family"]:
                differ.append("family")
        undeclared = [lab for lab, c in conv.items() if c["constants"] is None]
        unidentified = [lab for lab, c in conv.items() if c["data_sha256"] is None]
        ctx.check("bayes-factor-same-data", not differ and not undeclared and not unidentified and not no_family,
                  evidence={"differ": differ, "constants_undeclared": undeclared,
                            "data_not_identified": unidentified, "family_undeclared": no_family, "models": conv})
        if ctx.status() != "ok":
            out = ctx.finish({"status": "ok", "operation": "bayes-factor", "models": conv,
                              "reason": "the two ln Z are not shown to be on the same data with the same constant-term "
                                        "convention (model-spec data blocks or nll.data_sha256, nll.constants, "
                                        "dropped_terms, and the family unless constants is full): the dropped terms "
                                        "may not cancel and ln B would be arbitrary. A model whose NLL holds its data "
                                        "itself must declare nll.data_sha256 or receive the data as data blocks"})
            return xp.finish(out, sels), 1
        (sa, _), (sb, _) = setups.values()
        diff_prior = [n for n in shared if sa.prior_key(n) != sb.prior_key(n)]
        ctx.check("bayes-factor-shared-priors", not diff_prior,
                  evidence={"shared_with_different_priors": diff_prior})
        if ctx.status() != "ok":
            out = ctx.finish({"status": "ok", "operation": "bayes-factor",
                              "reason": "a shared parameter cancels in the Bayes factor only with the same prior in "
                                        "both models"})
            return xp.finish(out, sels), 1
        for k, (lab, (st, m)) in enumerate(setups.items()):
            subs[lab] = _context("bayes-factor", opts, part=f"model-{k + 1}")
            ev_out[lab] = _evidence_of(st, subs[lab], m, xp, reg, opts, quantiles, seed_offset=k)
            smp = ev_out[lab].pop("sampler_selection")
            _retag(smp, f"m{k + 1}", used)
            sels.append(smp)
    except xp.ComponentRefused as exc:
        for sub in subs.values():
            _merge(ctx, sub)
        out = ctx.finish({"status": "ok", "operation": "bayes-factor", "error": str(exc)})
        return xp.finish(out, sels + ([exc.selection] if exc.selection not in sels else []), base="refused"), 1
    for sub in subs.values():
        _merge(ctx, sub)
    (la, ea), (lb, eb) = ev_out.items()
    ln_b = ea["nested"]["ln_z"] - eb["nested"]["ln_z"]
    err = math.hypot(ea["nested"]["ln_z_error"], eb["nested"]["ln_z_error"])
    # the scan of ln B covers the non-shared parameters only: an alternative prior of a shared parameter in one
    # model would no longer cancel (bayes-factor-shared-priors); its ln Z shift stays in models.<label>.sensitivity
    scan = [{"model": lab, **r, "ln_b": (ln_b + r["shift"]) if lab == la else (ln_b - r["shift"])}
            for lab, e in ev_out.items() for r in e["sensitivity"] if r["parameter"] not in shared]
    for lab, (st, _) in setups.items():
        _fulfil_rerun(st, ev_out[lab]["sensitivity"], "ln Z")
    need = [f"{lab}.{n}" for lab, (st, _) in setups.items() for n in st.names if n not in shared]
    have = {f"{r['model']}.{r['parameter']}" for r in scan}
    missing = [x for x in need if x not in have]
    calib = None if missing else {"method": "prior-range scan (nested sampling rerun per alternative prior)",
                                  "outcome": "holds",
                                  "verdict": (f"ln B in [{min(r['ln_b'] for r in scan):.4g}, "
                                              f"{max(r['ln_b'] for r in scan):.4g}] over {len(scan)} alternative(s)"
                                              if scan else "every parameter is shared: no non-shared prior to scan")}
    ctx.check("bayes-factor-prior-range", False, calibration=calib,
              evidence={"non_shared": need, "without_alternative": missing})
    out = {"status": "ok", "operation": "bayes-factor", "paradigm": "bayesian", "numerator": la, "denominator": lb,
           "ln_bayes_factor": ln_b, "ln_bayes_factor_error": err, "shared": shared,
           "models": {lab: {"model": st.describe(), "ln_z_convention": conv[lab], "ledger_source": subs[lab].source,
                            **ev_out[lab]} for lab, (st, _) in setups.items()},
           "prior_range_scan": scan,
           "note": "a Bayes factor depends on the priors of the parameters not shared by the models (Bartlett, "
                   "Lindley): read it together with prior_range_scan"}
    out = ctx.finish(out)
    out = xp.finish(out, sels)
    return out, EXIT[out["status"]]


def cmd_import(args) -> tuple[dict, int]:
    from core.stats import sampler_formats as sf
    qs = tuple(float(v) for v in args.quantiles.split(","))
    if not all(0 < q < 1 for q in qs):
        raise BayesInputError("quantiles must lie in (0, 1)")
    names = args.names.split(",") if args.names else None
    try:
        if args.format in sf.CHAIN_FORMATS:
            if args.format == "emcee":
                chains, flags = sf.read_emcee(args.input, names, args.discard)
                div = None
            else:
                if names:
                    raise BayesInputError("--names is read from the .npz keys for arviz-npz")
                chains, div, flags = sf.read_arviz_arrays(args.input, args.discard)
            res = diagnose(chains, qs, args.rhat_max, args.min_ess_per_chain)
            res["source"] = {"format": args.format, "file": Path(args.input).name, "flags": flags, "discard": args.discard}
            if div is not None:
                res["divergences"] = div
                if div > 0:
                    res["source"]["flags"].append(f"{div} divergent transitions: fit_status must not be converged")
                    if res["status"] == "converged":
                        res["fit_status"] = "converged-with-warnings"
            if args.out:
                Path(args.out).write_text(json.dumps({k: v.tolist() for k, v in chains.items()}) + "\n",
                                          encoding="utf-8")
            return res, {"converged": 0, "not-converged": 1, "incomplete": 3}[res["status"]]
        evd = sf.read_dynesty_results(args.input, names) if args.format == "dynesty-npz" else (
            sf.read_ultranest_dir(args.input))
    except sf.FormatError as exc:
        raise BayesInputError(str(exc)) from None
    res = {"status": "ok", "source": {"format": args.format, "file": Path(args.input).name},
           "ln_z": evd["ln_z"], "ln_z_error": evd["ln_z_error"], "posterior": sf.weighted_summary(evd, qs),
           "note": "the external sampler's own ln Z and error, read as saved; the plugin's evidence of record is "
                   "bayes_diagnostics.py evidence (core nested sampling with a bridge-sampling cross-check)"}
    return res, 0


def demo_general(n, b, chains, draws, seed):
    """The demo-sampler's model on the general sampler (mcmc.sample_chains, core-metropolis)."""
    from core.stats import mcmc

    def logp(x):
        s = x[0]
        return -math.inf if s < 0 else (n * math.log(s + b) if n > 0 else 0.0) - (s + b)
    arr, _ = mcmc.sample_chains(logp, [1.0 + n], draws, chains=chains, seed=seed)
    return arr[:, :, 0]


@protected_main("bayes_diagnostics")
def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("diagnose")
    d.add_argument("--input", required=True)
    d.add_argument("--quantiles", default="0.05,0.5,0.95")
    d.add_argument("--rhat-max", type=float, default=1.01)
    d.add_argument("--min-ess-per-chain", type=float, default=100)
    from core.stats import applicability
    applicability.add_argument(d)
    r = sub.add_parser("reweight")
    r.add_argument("--input", required=True)
    r.add_argument("--min-ess-fraction", type=float, default=0.10)
    s = sub.add_parser("demo-sampler")
    s.add_argument("--n", type=int, required=True)
    s.add_argument("--b", type=float, required=True)
    s.add_argument("--chains", type=int, default=4)
    s.add_argument("--draws", type=int, default=5000)
    s.add_argument("--seed", type=int, required=True)
    s.add_argument("--cl", type=float, default=0.95)
    s.add_argument("--artifact")
    s.add_argument("--sampler", choices=("demo", "core-metropolis"), default="demo")
    for name in ("posterior", "evidence", "bayes-factor"):
        e = sub.add_parser(name)
        e.add_argument("--input", required=True)
        e.add_argument("--extension-registry")
        e.add_argument("--allow-plugin", action="store_true")
        applicability.add_argument(e)
    im = sub.add_parser("import")
    im.add_argument("--format", required=True, choices=("emcee", "arviz-npz", "dynesty-npz", "ultranest-dir"))
    im.add_argument("--input", required=True)
    im.add_argument("--names")
    im.add_argument("--discard", type=int, default=0)
    im.add_argument("--quantiles", default="0.05,0.5,0.95")
    im.add_argument("--rhat-max", type=float, default=1.01)
    im.add_argument("--min-ess-per-chain", type=float, default=100)
    im.add_argument("--out")
    args = p.parse_args(argv)
    if np is None:
        print(json.dumps({"status": "rejected", "error": "NumPy is required"}))
        return 2
    if args.cmd in ("posterior", "evidence", "bayes-factor", "import"):
        return _engine_main(args)
    try:
        if args.cmd == "diagnose":
            qs = tuple(float(v) for v in args.quantiles.split(","))
            if not all(0 < q < 1 for q in qs):
                raise ValueError("quantiles must lie in (0, 1)")
            src = Path(args.input)
            if src.suffix == ".npy":
                arr = np.load(src)
                if arr.ndim == 2:
                    chains = {"x": arr}
                elif arr.ndim == 3:
                    chains = {f"x{k}": arr[:, :, k] for k in range(arr.shape[2])}
                else:
                    raise ValueError("a .npy input must have shape (chains, draws) or (chains, draws, params)")
            else:
                raw = json.loads(src.read_text(encoding="utf-8"))
                if not isinstance(raw, dict) or not raw:
                    raise ValueError("JSON input must map parameter names to lists of chains")
                chains = {}
                for k, v in raw.items():
                    lens = {len(c) for c in v} if isinstance(v, list) and all(isinstance(c, list) for c in v) else set()
                    if len(lens) != 1:
                        raise ValueError(f"{k}: chains must be lists of equal length")
                    chains[k] = np.asarray(v, float)
            try:
                ctx = applicability.Context(applicability.load(ENTRY, "diagnose"),
                                            applicability.read_options(args.applicability, BayesInputError),
                                            error=BayesInputError)
            except applicability.DeclarationMissing as exc:
                print(json.dumps({"status": "incomplete", "incomplete_reasons": ["applicability-declaration-missing"],
                                  "error": str(exc)}))
                return 3
            res = diagnose(chains, qs, args.rhat_max, args.min_ess_per_chain)
            code = {"converged": 0, "not-converged": 1, "incomplete": 3}[res["status"]]
            res = _diagnose_conditions(ctx, res)
        elif args.cmd == "reweight":
            if not 0 < args.min_ess_fraction < 1:
                raise ValueError("--min-ess-fraction must be in (0, 1)")
            res, code = reweight(json.loads(Path(args.input).read_text(encoding="utf-8")), args.min_ess_fraction)
        else:
            if args.n < 0 or not (math.isfinite(args.b) and args.b >= 0) or args.chains < 1 or args.draws < 1 or not 0 < args.cl < 1:
                raise ValueError("need n >= 0, b >= 0, chains >= 1, draws >= 1, 0 < cl < 1")
            general = args.sampler == "core-metropolis"
            x = (demo_general if general else demo_sampler)(args.n, args.b, args.chains, args.draws, args.seed)
            diag = diagnose({"s": x}, (args.cl,), 1.01, 100)
            q = diag["parameters"]["s"]
            res = {"label": ("general sampler core-metropolis (core/stats/mcmc.py) on the demonstration model" if general
                             else "DEMONSTRATION sampler (random-walk Metropolis), a test oracle, not a production sampler"),
                   "sampler": args.sampler,
                   "model": f"n ~ Pois(s + b), n = {args.n}, b = {args.b}, flat prior on s >= 0", "seed": args.seed,
                   "chains": args.chains, "draws_per_chain": args.draws, "upper_bound": q.get("quantiles", {}).get(str(args.cl)),
                   "cl": args.cl, "diagnostics": diag}
            code = {"converged": 0, "not-converged": 1, "incomplete": 3}[diag["status"]]
            if args.artifact:
                Path(args.artifact).write_text(json.dumps(_artifact(res, q, code), indent=1) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps(res, indent=1))
    return code


def _diagnose_conditions(ctx, res: dict) -> dict:
    """The declared conditions of diagnose (T2) on a completed run; the verdict and exit code stay the tool's own."""
    params = res["parameters"]
    if res["status"] == "incomplete":
        return ctx.finish(res, base="incomplete")
    rhat = {k: v["rhat"] for k, v in params.items()}
    need = {k: res["min_ess_per_chain"] * v["chains"] for k, v in params.items()}
    ess = {k: min(v["ess_bulk"], v["ess_tail"]) for k, v in params.items()}
    finite = lambda x: isinstance(x, (int, float)) and math.isfinite(x)  # noqa: E731
    ctx.check("rhat-below-max", all(finite(r) and r < res["rhat_max"] for r in rhat.values()),
              evidence={"rhat": rhat, "rhat_max": res["rhat_max"]})
    ctx.check("ess-sufficient", all(finite(ess[k]) and ess[k] >= need[k] for k in params),
              evidence={"min_bulk_tail_ess": ess, "required": need})
    ctx.check("recommended-chains", min(v["chains"] for v in params.values()),
              message=f"fewer than {ctx.threshold('recommended-chains'):g} chains: R-hat has little power to detect "
                      "chains stuck in different modes; run 4 or more")
    return ctx.finish(res, base=res["status"])


def _engine_main(args) -> int:
    """posterior, evidence, bayes-factor, import: exit 0 ok, 1 failed or refused, 2 rejected, 3 incomplete."""
    from core.provider.extensions import ExtensionError, UserCodeError
    from core.stats import mcmc
    from core.stats.applicability import ApplicabilityError
    from core.stats.model_spec import ModelEvaluationError
    fn = {"posterior": cmd_posterior, "evidence": cmd_evidence, "bayes-factor": cmd_bayes_factor,
          "import": cmd_import}[args.cmd]
    try:
        res, code = fn(args)
    except (BayesInputError, ExtensionError, ApplicabilityError, mcmc.BayesError, OSError, ValueError, KeyError,
            TypeError) as exc:
        print(json.dumps({"status": "rejected", "operation": args.cmd, "error": str(exc)}))
        return 2
    except (mcmc.SamplerError, UserCodeError, ModelEvaluationError) as exc:
        print(json.dumps({"status": "failed", "operation": args.cmd, "error": str(exc)}))
        return 1
    print(json.dumps(res, indent=1, default=float))
    return code


def _artifact(res, q, code):
    from datetime import date
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from contracts import CONTRACTS_VERSION
    from contracts import trace
    from contracts.identity import plugin_release
    plugin = json.loads((Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json").read_text())["version"]
    status = ["synthetic", "unvalidated"] + (["failed"] if code == 1 else [])
    return {
        "contract_version": CONTRACTS_VERSION, "artifact_id": "synthetic-demo-bayesian-counting",
        "artifact_type": "statistical-result",
        "objective": "SYNTHETIC demonstration of the Bayesian path: flat-prior upper bound for a counting model",
        "bindings": {"experiments": [], "theory": []},
        "versions": {"plugin": plugin, "contracts": CONTRACTS_VERSION, "profiles": {}, "plugin_release": plugin_release()},
        "provenance": {"producer_skill": "hep-statistics", **trace.provenance(), "created": date.today().isoformat(), "evidence_ids": []},
        "inputs": [], "outputs": [], "status": status, "unresolved_inputs": [],
        "extension": {
            "paradigm": "bayesian", "likelihood": {"form": "poisson", "model": res["model"]},
            "parameters_of_interest": ["s"], "nuisances": [],
            "priors": [{"parameter": "s", "form": "uniform[0, inf) (improper flat; posterior proper for this model)"}],
            "sampler": {"name": ("adaptive random-walk Metropolis (core-metropolis)" if res.get("sampler") == "core-metropolis"
                                 else "random-walk Metropolis (demonstration)"), "seed": res["seed"], "chains": res["chains"],
                        "draws_per_chain": res["draws_per_chain"]},
            "convergence": {"rhat": {"s": q.get("rhat")}, "ess_bulk": {"s": q.get("ess_bulk")},
                            "ess_tail": {"s": q.get("ess_tail")}, "status": res["diagnostics"]["status"]},
            "fit_status": {0: "converged", 1: "failed"}.get(code, "converged-with-warnings"),
            "results": {"upper_bound": res["upper_bound"], "cl": res["cl"]}},
    }


if __name__ == "__main__":
    sys.exit(main())

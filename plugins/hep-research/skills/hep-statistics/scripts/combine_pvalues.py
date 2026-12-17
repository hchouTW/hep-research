#!/usr/bin/env python3
"""Combination of p-values into one test of the global null (every combined null true): Fisher, Stouffer (weighted),
Tippett, Bonferroni of the smallest p, the harmonic mean p-value (Wilson 2019, Landau-corrected), Brown's method for
Fisher under Gaussian dependence, and toy calibration under a declared Gaussian dependence.

Purpose: combined evidence of several analyses when only their p-values are available. A p-value combination is a
fallback: when the analyses' likelihoods are available, combine at the likelihood level (combine_likelihoods.py,
skills/hep-statistics/references/combinations.md); the condition likelihood-combination-unavailable warns unless it
is declared. A product of p-values is not a p-value; skills/hep-statistics/references/multiple-testing.md
(section "Combining p-values") says which method answers which question. It is not a multiplicity correction
(multiple_testing.py) and not a look-elsewhere correction of a scan (look_elsewhere.py).

Subcommands (each is an operation of contracts/tool_contracts/combine_pvalues.json):
  fisher      X = -2 sum ln p_i, chi-square with 2L degrees of freedom; needs independent p-values, otherwise it
              routes to brown (applicability fisher-independence).
  brown       Fisher's X with Brown's (1975) scaled chi-square c chi2_f: E[X] = 2L, Var[X] = 4L + 2 sum_{i<j} C(rho_ij),
              c = Var / (4L), f = 8L^2 / Var; C(rho) = Cov(-2 ln p_i, -2 ln p_j) of jointly Gaussian statistics with
              correlation rho, from the Hermite (Mehler) series of -2 ln p (one- or two-sided; exact at rho = 0 and
              rho = 1 up to the series remainder, reported). An approximation (moments matched), named in the output.
              Needs independent or Gaussian dependence; otherwise it routes to bonferroni (brown-dependence-model).
              NumPy and SciPy imported when used.
  stouffer    Z = sum w_i z_i / sqrt(w^T R w), z_i = Phi^-1(1 - p_i), p = 1 - Phi(Z); R the identity (independent) or
              the declared correlation (gaussian: exact for jointly Gaussian statistics). Needs one-sided p-values
              (stouffer-one-sided; otherwise it routes to fisher) and an independent or Gaussian dependence
              (stouffer-dependence; otherwise it routes to bonferroni). Optional positive weights.
  tippett     p = 1 - (1 - p_min)^L (the Sidak correction of the smallest p); independent tests, or Gaussian statistics
              that are two-sided (any correlation) or one-sided with non-negative correlations (then conservative);
              otherwise it routes to bonferroni (tippett-dependence; the sidak rule of multiple_testing.py).
  bonferroni  p = min(1, L p_min); valid under any dependence.
  hmp         harmonic mean p-value with Wilson's (2019) correction: 1/HMP = (1/L) sum 1/p_i, and p = P(Y >= 1/HMP),
              Y Landau with location ln L + 1 - gamma + ln(pi/2) (Wilson's 0.874) and scale pi/2 (the generalized
              central limit law of the mean of L independent 1/U); asymptotically exact under independence. The
              uncorrected HMP is reported as harmonic_mean but is not a p-value (anti-conservative). Needs
              independence (hmp-independence; otherwise it routes to bonferroni) and L >= 10 tests [Proposal]
              (hmp-number-of-tests; otherwise it routes to tippett). SciPy imported when used.
  toys        calibrates the statistic of --statistic (fisher, stouffer, tippett or hmp) with --toys B toy families
              z ~ N(0, R) under the declared Gaussian (or independent) null, p-values one- or two-sided as declared:
              p = (1 + #{T_b >= T_obs}) / (B + 1). Needs a dependence model (toys-dependence-model; otherwise it routes
              to bonferroni). --statistic stouffer with two-sided p-values is calibrated but loses the direction of
              the effects (noted in the output). NumPy and SciPy imported when used.

Input JSON (--input), the format of multiple_testing.py plus weights: {"pvalues": [p, ...] or {"name": p, ...},
  "dependence": "independent" | "prds" | "gaussian" | "arbitrary" (default arbitrary: not declared; prds gives no
  combination rule and is treated as arbitrary), "sidedness": "one-sided" | "two-sided",
  "correlation": [[...]] (gaussian only: correlation of the test statistics, each oriented so that large values reject),
  "weights": [w, ...] or {"name": w} (stouffer and toys --statistic stouffer only; positive)}
Every p-value must lie in (0, 1]: a p-value of 0 (for example k/B with k = 0 toys) is rejected; give (1 + k)/(B + 1).
Output JSON: status, method_requested, method (after the routes), route (the operations visited), m, dependence,
sidedness, statistic {name, value}, combined_p, combined_z (the one-sided Gaussian significance of combined_p;
null when combined_p underflows to 0), tests, notes; non-finite numbers (the z-score of p = 1) are written as null;
method details, approximation (brown, hmp), assumption_ledger (the items of every operation visited), warnings.
The applicability conditions are declared in the tool contract (through core/stats/applicability_table.json);
--applicability FILE gives overrides and declarations (skills/hep-statistics/references/applicability.md).
Usage: python3 combine_pvalues.py {fisher,brown,stouffer,tippett,bonferroni,hmp} --input FILE [--applicability FILE]
       python3 combine_pvalues.py toys --input FILE --statistic S --toys B --seed N [--applicability FILE]
Exit codes: 0 ok; 2 rejected input; 3 incomplete (NumPy or SciPy missing for brown, hmp or toys; applicability
declaration missing).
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
import importlib.util
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

ENTRY = "skills/hep-statistics/scripts/combine_pvalues.py"  # key of the declarations in the applicability table
METHODS = ("fisher", "brown", "stouffer", "tippett", "bonferroni", "hmp")
OPERATIONS = METHODS + ("toys",)
TOY_STATISTICS = ("fisher", "stouffer", "tippett", "hmp")
NEEDS_SCIPY = ("brown", "hmp", "toys")
LANDAU_LOCATION_CONSTANT = 1.0 - 0.5772156649015329 + math.log(math.pi / 2)  # 1 - Euler's gamma + ln(pi/2) = 0.87437
LANDAU_SCALE = math.pi / 2
HERMITE_TERMS = 160  # terms of the Mehler series of Cov(-2 ln p_i, -2 ln p_j)
TOY_LIMITS = (99, 1_000_000)  # --toys range: resolution 1/(B + 1) at least 0.01; the cap bounds memory and time
TOY_BLOCK = 20_000  # toy families drawn at a time
STD = NormalDist()


class Incomplete(RuntimeError):
    """A required library is missing (exit 3)."""


def _plugin_import(name: str):
    """core.stats.<name>, imported when first used (the plugin root is added to sys.path only if needed)."""
    import importlib
    try:
        return importlib.import_module(f"core.stats.{name}")
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        return importlib.import_module(f"core.stats.{name}")


def _sibling(name: str):
    """A sibling skill script loaded as a module (multiple_testing.py: input checks and the Sidak dependence rule)."""
    key = f"_hep_statistics_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, Path(__file__).with_name(f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


def _scientific():
    try:
        import numpy as np
        from scipy import special, stats
    except ImportError as exc:
        raise Incomplete(f"this operation needs NumPy and SciPy ({exc})") from exc
    return np, special, stats


# ---------------------------------------------------------------- input
def _named_numbers(raw, what: str):
    if isinstance(raw, dict):
        names, vals = [str(k) for k in raw], list(raw.values())
    elif isinstance(raw, list):
        names, vals = [str(i) for i in range(len(raw))], raw
    else:
        raise ValueError(f"{what} must be a list of numbers or an object {{name: value}}")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in vals):
        raise ValueError(f"every entry of {what} must be a finite number")
    return names, [float(v) for v in vals]


def load(doc) -> dict:
    """Validate the input: {names, pvalues, dependence, sidedness, correlation, weights}; ValueError when malformed.
    The p-value range is the applicability condition p-values-in-unit-interval (checked by the operation)."""
    if not isinstance(doc, dict):
        raise ValueError("input must be a JSON object")
    extra = set(doc) - {"pvalues", "dependence", "sidedness", "correlation", "weights"}
    if extra:
        raise ValueError(f"unknown input fields: {', '.join(sorted(extra))}")
    weights = doc.get("weights")
    mt_doc = {k: v for k, v in doc.items() if k != "weights"}
    inp = _sibling("multiple_testing").load(mt_doc)  # pvalues, dependence, sidedness, correlation (PSD, never repaired)
    if weights is not None:
        wnames, wvals = _named_numbers(weights, "weights")
        if len(wvals) != len(inp["pvalues"]):
            raise ValueError("weights must have one entry per p-value")
        if isinstance(weights, dict) != isinstance(doc.get("pvalues"), dict) or (
                isinstance(weights, dict) and wnames != inp["names"]):
            raise ValueError("weights must be given in the same form and order as pvalues (the same names)")
        if any(w <= 0 for w in wvals):
            raise ValueError("every weight must be positive")
        inp["weights"] = wvals
    else:
        inp["weights"] = None
    return inp


def _correlation(inp: dict) -> list[list[float]] | None:
    """The declared correlation matrix, or None for the identity (independent tests: no L x L matrix is built)."""
    return inp["correlation"]


# ---------------------------------------------------------------- applicability evidence
def dependence_evidence(inp: dict) -> dict:
    return _sibling("multiple_testing").dependence_evidence(inp)


def dependence_modelled(inp: dict) -> bool:
    """Independent, or jointly Gaussian statistics with the declared correlation."""
    return inp["dependence"] in ("independent", "gaussian")


def sidak_rule(inp: dict) -> bool:
    return _sibling("multiple_testing").supports_sidak(inp)


# ---------------------------------------------------------------- methods (plain floats in (0, 1])
def fisher_statistic(ps: list[float]) -> float:
    return -2.0 * math.fsum(math.log(p) for p in ps)


def chi2_even_sf(x: float, k: int) -> float:
    """P(chi2 with 2k degrees of freedom > x) = exp(-x/2) sum_{j<k} (x/2)^j / j!, summed in log space."""
    if x <= 0:
        return 1.0
    h = x / 2.0
    logs = [j * math.log(h) - math.lgamma(j + 1) - h for j in range(k)]
    top = max(logs)
    return min(1.0, math.exp(top) * math.fsum(math.exp(v - top) for v in logs))


def fisher(ps: list[float]) -> dict:
    x = fisher_statistic(ps)
    return {"statistic": {"name": "fisher-X", "value": x}, "combined_p": chi2_even_sf(x, len(ps)),
            "degrees_of_freedom": 2 * len(ps)}


def z_score(p: float) -> float:
    """z = Phi^-1(1 - p), computed as -Phi^-1(p) (accurate for small p); p = 1 gives -inf."""
    if p >= 1.0:
        return -math.inf
    return -STD.inv_cdf(p)


def upper_tail(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def stouffer(ps: list[float], weights: list[float] | None, corr: list[list[float]] | None) -> dict:
    """corr None: the identity (w^T w, linear in L)."""
    m = len(ps)
    w = weights or [1.0] * m
    zs = [z_score(p) for p in ps]
    if corr is None:
        var = math.fsum(x * x for x in w)
    else:
        var = math.fsum(w[i] * w[j] * corr[i][j] for i in range(m) for j in range(m))
    if not var > 1e-12 * math.fsum(x * x for x in w):
        raise ValueError("the weighted sum of the z-scores has zero variance under the declared correlation "
                         "(w^T R w = 0): the Stouffer combination is undefined")
    num = -math.inf if any(z == -math.inf for z in zs) else math.fsum(wi * zi for wi, zi in zip(w, zs))
    big = num / math.sqrt(var)
    return {"statistic": {"name": "stouffer-Z", "value": big}, "combined_p": upper_tail(big),
            "z_scores": zs, "weights": w, "denominator": math.sqrt(var)}


def tippett(ps: list[float]) -> dict:
    mt = _plugin_import("multiplicity")
    return {"statistic": {"name": "min-p", "value": min(ps)}, "combined_p": min(mt.adjust(ps, "sidak"))}


def bonferroni(ps: list[float]) -> dict:
    mt = _plugin_import("multiplicity")
    return {"statistic": {"name": "min-p", "value": min(ps)}, "combined_p": min(mt.adjust(ps, "bonferroni"))}


def landau_location(m: int) -> float:
    return math.log(m) + LANDAU_LOCATION_CONSTANT


def landau_tail(y: float, m: int) -> float:
    """P(Y >= y) for Y the Landau law of 1/HMP of m independent uniform p-values (Wilson 2019)."""
    _, _, stats = _scientific()
    if not hasattr(stats, "landau"):
        raise Incomplete("hmp needs scipy.stats.landau (SciPy 1.15 or later)")
    return min(1.0, float(stats.landau.sf((y - landau_location(m)) / LANDAU_SCALE)))


def harmonic_mean_pvalue(ps: list[float]) -> dict:
    m = len(ps)
    y = math.fsum(1.0 / p for p in ps) / m
    return {"statistic": {"name": "inverse-harmonic-mean", "value": y}, "combined_p": landau_tail(y, m),
            "harmonic_mean": 1.0 / y, "landau": {"location": landau_location(m), "scale": LANDAU_SCALE},
            "approximation": "Wilson (2019): 1/HMP of L independent uniform p-values is asymptotically Landau "
                             "(generalized central limit theorem); harmonic_mean itself is not a p-value"}


_HERMITE: dict = {}


def hermite_coefficients(two_sided: bool):
    """Coefficients a_n (n = 1..HERMITE_TERMS) of -2 ln p(Z) in normalized Hermite polynomials, Z standard normal,
    p = 1 - Phi(Z) (one-sided) or 2 (1 - Phi(|Z|)) (two-sided); Cov(-2 ln p_i, -2 ln p_j) = sum a_n^2 rho^n for
    jointly Gaussian statistics with correlation rho (Mehler's formula). Returns (a, remainder), remainder =
    4 - sum a_n^2 (Var(-2 ln p) = 4), which bounds the truncation error at |rho| <= 1."""
    if two_sided in _HERMITE:
        return _HERMITE[two_sided]
    np, special, _ = _scientific()
    x, w = np.polynomial.legendre.leggauss(600)
    nodes = np.concatenate([15.0 * x - 15.0, 15.0 * x + 15.0])  # [-30, 0] and [0, 30]: the kink at 0 is a node edge
    wts = np.concatenate([15.0 * w, 15.0 * w]) * np.exp(-nodes * nodes / 2.0) / math.sqrt(2.0 * math.pi)
    if two_sided:
        f = -2.0 * (math.log(2.0) + special.log_ndtr(-np.abs(nodes)))
    else:
        f = -2.0 * special.log_ndtr(-nodes)
    prev, cur = np.ones_like(nodes), nodes.copy()
    a = [float(np.sum(wts * f * cur))]
    for n in range(1, HERMITE_TERMS):
        prev, cur = cur, (nodes * cur - math.sqrt(n) * prev) / math.sqrt(n + 1)
        a.append(float(np.sum(wts * f * cur)))
    coef = np.array(a)
    out = (coef, max(0.0, 4.0 - float(np.sum(coef * coef))))
    _HERMITE[two_sided] = out
    return out


def brown_covariance(rho: float, two_sided: bool) -> float:
    a, _ = hermite_coefficients(two_sided)
    n = range(1, len(a) + 1)
    return math.fsum(float(c) * float(c) * rho ** k for c, k in zip(a, n))


def brown(ps: list[float], corr: list[list[float]] | None, two_sided: bool) -> dict:
    """corr None: the identity (no covariance terms; Brown equals Fisher)."""
    _, _, stats = _scientific()
    m = len(ps)
    x = fisher_statistic(ps)
    cov = 0.0 if corr is None else math.fsum(brown_covariance(corr[i][j], two_sided) for i in range(m)
                                             for j in range(i + 1, m) if corr[i][j] != 0.0)
    var = 4.0 * m + 2.0 * cov
    if not var > 0:
        raise ValueError("Brown's variance of Fisher's statistic is not positive for the declared correlation")
    scale, df = var / (4.0 * m), 8.0 * m * m / var
    _, rem = hermite_coefficients(two_sided)
    return {"statistic": {"name": "fisher-X", "value": x}, "combined_p": float(stats.chi2.sf(x / scale, df)),
            "brown": {"mean": 2.0 * m, "variance": var, "scale": scale, "degrees_of_freedom": df,
                      "covariance_series_remainder": rem},
            "approximation": "Brown (1975): Fisher's statistic as c chi2_f with its first two moments under the "
                             "declared Gaussian dependence"}


def _toy_statistic(name: str, logp, np):
    """Statistic per toy family (rows), larger rejects; logp = ln p of each toy p-value."""
    if name == "fisher":
        return -2.0 * logp.sum(axis=1)
    if name == "tippett":
        return -logp.min(axis=1)
    if name == "hmp":
        return np.exp(-logp).mean(axis=1)
    raise AssertionError(name)


def toys(inp: dict, statistic: str, n_toys: int, seed: int) -> dict:
    np, special, _ = _scientific()
    ps, m = inp["pvalues"], len(inp["pvalues"])
    two_sided = inp["sidedness"] == "two-sided"
    declared = _correlation(inp)
    root = None  # None: independent toys, z ~ N(0, I) drawn directly (no L x L matrix)
    if declared is not None:
        vals, vecs = np.linalg.eigh(np.array(declared, dtype=float))
        root = vecs * np.sqrt(np.clip(vals, 0.0, None))  # the declared matrix passed the semidefinite check
        # unrepaired; eigenvalues within rounding below zero are set to zero only for the factorization
    w = np.array(inp["weights"] or [1.0] * m)
    obs_logp = np.log(np.array(ps))
    if statistic == "stouffer":
        zs = np.array([z_score(p) for p in ps])
        t_obs = float(np.sum(w * zs)) if np.all(np.isfinite(zs)) else -math.inf
    else:
        t_obs = float(_toy_statistic(statistic, obs_logp[None, :], np)[0])
    rng = np.random.default_rng(seed)
    exceed, done = 0, 0
    while done < n_toys:
        b = min(TOY_BLOCK, n_toys - done)
        z = rng.standard_normal((b, m))
        if root is not None:
            z = z @ root.T
        if statistic == "stouffer":
            zt = -special.ndtri(special.ndtr(-np.abs(z)) * 2.0) if two_sided else z
            t = zt @ w
        else:
            logp = math.log(2.0) + special.log_ndtr(-np.abs(z)) if two_sided else special.log_ndtr(-z)
            t = _toy_statistic(statistic, logp, np)
        exceed += int(np.count_nonzero(t >= t_obs))
        done += b
    out = {"statistic": {"name": {"fisher": "fisher-X", "stouffer": "stouffer-weighted-sum", "tippett": "-ln min-p",
                                  "hmp": "inverse-harmonic-mean"}[statistic], "value": t_obs},
            "combined_p": (1 + exceed) / (n_toys + 1),
            "toys": {"statistic": statistic, "n_toys": n_toys, "seed": seed, "n_at_or_above": exceed,
                     "rule": "(1 + #{T_b >= T_obs}) / (B + 1)",
                     "null": "z ~ N(0, R) with the declared correlation (identity when independent); p-values "
                             + ("two-sided" if two_sided else "one-sided")}}
    if statistic == "stouffer" and two_sided:
        # unlike the stouffer operation (stouffer-one-sided routes two-sided input to fisher), toys keep the request:
        # the calibration stays valid, but the sum runs over Phi^-1(1 - p) of two-sided p-values, so the direction of
        # each effect is lost and it is not Stouffer's signed combination
        out["notes"] = ["toys --statistic stouffer with two-sided p-values: the weighted sum of Phi^-1(1 - p) of "
                        "two-sided p-values is calibrated by the toys, but the direction of the effects is lost (not "
                        "Stouffer's signed combination); combine one-sided p-values for a directional test"]
    return out


def _finite(x):
    """JSON has no infinities: a non-finite number (a z-score of p = 1, for example) is written as null."""
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, dict):
        return {k: _finite(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_finite(v) for v in x]
    return x


# ---------------------------------------------------------------- operations and routes
class Runner:
    """Runs one operation, follows its routes (each visited operation evaluates its own declared conditions)."""

    def __init__(self, inp: dict, options: dict, args):
        self.inp, self.options, self.args = inp, options, args
        self.contexts: list = []
        self.route: list[str] = []

    def context(self, op: str):
        ap = _plugin_import("applicability")
        ctx = ap.Context(ap.load(ENTRY, op), self.options, error=ValueError)
        self.contexts.append(ctx)
        self.route.append(op)
        return ctx

    @staticmethod
    def _switched(item: dict) -> str | None:
        return item["method_switched_to"] if item.get("action") == "method-switched" else None

    def run(self, op: str) -> dict:
        if op in self.route:
            raise AssertionError(f"route cycle at {op}")  # the contract checker forbids cycles
        inp, ps = self.inp, self.inp["pvalues"]
        ctx = self.context(op)
        ctx.check("p-values-in-unit-interval", all(0 < p <= 1 for p in ps), evidence={"min_p": min(ps),
                                                                                       "max_p": max(ps)})
        ctx.check("likelihood-combination-unavailable")
        if op == "fisher":
            nxt = self._switched(ctx.check("fisher-independence", inp["dependence"] == "independent",
                                           evidence=dependence_evidence(inp)))
            return self.run(nxt) if nxt else fisher(ps)
        if op == "brown":
            nxt = self._switched(ctx.check("brown-dependence-model", dependence_modelled(inp),
                                           evidence=dependence_evidence(inp)))
            if nxt:
                return self.run(nxt)
            return brown(ps, _correlation(inp), inp["sidedness"] == "two-sided")
        if op == "stouffer":
            nxt = self._switched(ctx.check("stouffer-one-sided", inp["sidedness"] == "one-sided",
                                           evidence={"sidedness": inp["sidedness"]}))
            if nxt:
                return self.run(nxt)
            nxt = self._switched(ctx.check("stouffer-dependence", dependence_modelled(inp),
                                           evidence=dependence_evidence(inp)))
            return self.run(nxt) if nxt else stouffer(ps, inp["weights"], _correlation(inp))
        if op == "tippett":
            nxt = self._switched(ctx.check("tippett-dependence", sidak_rule(inp), evidence=dependence_evidence(inp)))
            return self.run(nxt) if nxt else tippett(ps)
        if op == "bonferroni":
            return bonferroni(ps)
        if op == "hmp":
            nxt = self._switched(ctx.check("hmp-independence", inp["dependence"] == "independent",
                                           evidence=dependence_evidence(inp)))
            if nxt:
                return self.run(nxt)
            nxt = self._switched(ctx.check("hmp-number-of-tests", len(ps)))
            return self.run(nxt) if nxt else harmonic_mean_pvalue(ps)
        if op == "toys":
            nxt = self._switched(ctx.check("toys-dependence-model", dependence_modelled(inp),
                                           evidence=dependence_evidence(inp)))
            if nxt:
                return self.run(nxt)
            if inp["sidedness"] is None:
                raise ValueError("toys need sidedness (one-sided or two-sided) to draw the toy p-values")
            return toys(inp, self.args.statistic, self.args.toys, self.args.seed)
        raise AssertionError(op)

    def finish(self, requested: str, result: dict) -> dict:
        inp = self.inp
        if inp["weights"] is not None and self.route[-1] not in ("stouffer", "toys"):
            result.setdefault("notes", []).append(f"weights are used only by stouffer; {self.route[-1]} ignores them")
        p = result["combined_p"]
        out = {"status": "ok", "method_requested": requested, "method": self.route[-1], "route": list(self.route),
               "m": len(inp["pvalues"]), "dependence": inp["dependence"], "sidedness": inp["sidedness"]}
        out.update(result)
        out["combined_z"] = z_score(p) if p > 0 else None
        if p == 0:
            out.setdefault("notes", []).append("combined_p is below the double-precision range (underflow to 0); "
                                               "combined_z is not given")
        out["tests"] = [{"name": n, "p": q} for n, q in zip(inp["names"], inp["pvalues"])]
        out = _finite(out)
        ledger, warnings, status = [], [], "ok"
        for ctx in self.contexts:
            ledger += ctx.ledger()
            warnings += [w for w in ctx.warnings if w not in warnings]
            status = ctx.status(status)
        out["assumption_ledger"] = ledger
        if warnings:
            out["warnings"] = warnings
        out["status"] = status
        return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Combine p-values into one test of the global null (Fisher, Brown, "
                                            "Stouffer, Tippett, Bonferroni, harmonic mean p-value, toys) with "
                                            "declared applicability.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in OPERATIONS:
        g = sub.add_parser(name, help=f"{name} combination" if name != "toys" else "toy-calibrated combination")
        g.add_argument("--input", required=True,
                       help="JSON: pvalues, dependence, sidedness, correlation, weights")
        if name == "toys":
            g.add_argument("--statistic", required=True, choices=TOY_STATISTICS, help="statistic to calibrate")
            g.add_argument("--toys", type=int, required=True,
                           help=f"number of toy families B, {TOY_LIMITS[0]} to {TOY_LIMITS[1]}")
            g.add_argument("--seed", type=int, required=True, help="seed of numpy.random.default_rng (>= 0)")
        _plugin_import("applicability").add_argument(g)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    ap = _plugin_import("applicability")
    try:
        if args.cmd == "toys":
            if not TOY_LIMITS[0] <= args.toys <= TOY_LIMITS[1]:
                raise ValueError(f"--toys must be in [{TOY_LIMITS[0]}, {TOY_LIMITS[1]}] (not overridable)")
            if args.seed < 0:
                raise ValueError("--seed must be >= 0")
        try:
            options = ap.read_options(args.applicability, ValueError)
            ap.load(ENTRY, args.cmd)
        except ap.DeclarationMissing as exc:
            print(json.dumps({"status": "incomplete", "error": str(exc)}))
            return 3
        with open(args.input, encoding="utf-8") as fh:
            inp = load(json.load(fh, object_pairs_hook=_sibling("multiple_testing")._no_duplicate_keys))
        runner = Runner(inp, options, args)
        out = runner.finish(args.cmd, runner.run(args.cmd))
    except Incomplete as exc:
        print(json.dumps({"status": "incomplete", "error": str(exc)}))
        return 3
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps(out, indent=1, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Spurious-signal test: the declared threshold, the verdict over a mass scan, and the systematic it carries
(hep-statistics MOD-5; shared with MOD-3's choice of background function). Standard library only.

The spurious signal S_spur(m) is the signal yield fitted at mass m on a background-only template (or Asimov data)
with the background model under test. This module does not fit: the caller gives the scan rows
{mass, width, yield, error_data, error_mc}, where error_data is the yield's statistical error with data-like bin
variances (the scale of a fraction-of-data-error threshold) and error_mc the template's own statistical error
propagated through the same estimator (0 for an analytic template). nonparametric.yield_scan produces the rows for
the GP and spline smoothers; a parametric family gives them the same way.

Rules (spec Part B section 6.4, MOD-3 and MOD-5):
- The threshold is declared, never defaulted: {"kind": "fraction-of-data-error", "value": f} compares
  |S_spur(m)| with f x error_data(m) at every mass; {"kind": "events", "value": N} compares max |S_spur| with N.
- A candidate whose spurious signal exceeds the threshold anywhere in the scan is rejected (verdict
  exceeds-threshold).
- The measured spurious signal of a passing candidate is still carried as a systematic: max over the scan of
  |S_spur(m)| (systematic()); it is never dropped because it is below the threshold.
- The maximum of |S| over the scan is biased upward by template statistics. The MC statistical error at the maximum
  is always reported; an optional allowance (the declared quantile of max |S_toy - S_smooth| over templates
  fluctuated by their own statistics, nonparametric.scan_toy_maxima) is subtracted before the comparison and
  recorded; the systematic carried stays the measured maximum.

Usage:
    from core.stats import spurious_signal as SS
    thr = SS.threshold(doc["threshold"], error=MyError)
    rec = SS.verdict(rows, thr, allowance=None)
    rec["verdict"], SS.systematic(rec)
"""
from __future__ import annotations

import math

THRESHOLD_KINDS = ("fraction-of-data-error", "events")
VERDICTS = ("below-threshold", "exceeds-threshold")
SCHEMA = "spurious-signal/1"


class SpuriousSignalError(ValueError):
    """A malformed threshold or scan (exit 2 in the command line)."""


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def threshold(doc, error: type[Exception] = SpuriousSignalError) -> dict:
    """The declared threshold {kind, value}; there is no default."""
    if not isinstance(doc, dict) or set(doc) != {"kind", "value"} or doc.get("kind") not in THRESHOLD_KINDS \
            or not _number(doc.get("value")) or doc["value"] <= 0:
        raise error('the spurious-signal threshold is declared as {"kind": "fraction-of-data-error" | "events", '
                    '"value": > 0}; there is no default')
    return {"kind": doc["kind"], "value": float(doc["value"])}


def _check_rows(rows, error) -> None:
    if not isinstance(rows, list) or not rows:
        raise error("the scan needs at least one mass")
    for r in rows:
        if not isinstance(r, dict) or not all(_number(r.get(k)) for k in ("mass", "yield", "error_data")) \
                or r["error_data"] <= 0 or not _number(r.get("error_mc", 0.0)) or r.get("error_mc", 0.0) < 0:
            raise error("every scan row is {mass, yield, error_data > 0, error_mc >= 0}")


def verdict(rows, thr: dict, allowance: float | None = None, error: type[Exception] = SpuriousSignalError) -> dict:
    """The spurious-signal record of one candidate: the maximum |S_spur|, where it is, its MC error, the comparison
    with the declared threshold (minus the optional MC allowance, in events) and the verdict."""
    _check_rows(rows, error)
    if allowance is not None and not (_number(allowance) and allowance >= 0):
        raise error("the MC allowance is a number >= 0 (events)")
    a = float(allowance or 0.0)
    imax = max(range(len(rows)), key=lambda i: abs(rows[i]["yield"]))
    top = rows[imax]
    if thr["kind"] == "events":
        excess = max(abs(r["yield"]) for r in rows) - a
        ratio = excess / thr["value"]
        worst = top
    else:
        ratios = [(abs(r["yield"]) - a) / r["error_data"] for r in rows]
        iworst = max(range(len(rows)), key=lambda i: ratios[i])
        worst = rows[iworst]
        ratio = ratios[iworst] / thr["value"]
    rec = {"schema": SCHEMA, "threshold": dict(thr), "max_abs_yield": abs(top["yield"]), "at_mass": top["mass"],
           "signed_yield_at_max": top["yield"], "mc_error_at_max": float(top.get("error_mc", 0.0)),
           "error_data_at_max": top["error_data"], "allowance": a if allowance is not None else None,
           "worst_mass": worst["mass"], "threshold_ratio": ratio,
           "verdict": "below-threshold" if ratio <= 1.0 else "exceeds-threshold", "masses": len(rows),
           "mass_range": [min(r["mass"] for r in rows), max(r["mass"] for r in rows)]}
    if thr["kind"] == "fraction-of-data-error":
        rec["max_fraction_of_data_error"] = max(abs(r["yield"]) / r["error_data"] for r in rows)
    return rec


def systematic(rec: dict) -> float:
    """The systematic carried by a candidate: the measured maximum |S_spur| over the scan (events), also when the
    verdict is below-threshold."""
    return float(rec["max_abs_yield"])


def mc_precision(rec: dict) -> float:
    """MC error of the spurious signal at the maximum relative to the threshold there (events): the comparison is
    decided by template statistics when this is not small."""
    thr = rec["threshold"]
    scale = thr["value"] if thr["kind"] == "events" else thr["value"] * rec["error_data_at_max"]
    return rec["mc_error_at_max"] / scale


def allowance_from_maxima(maxima, quantile: float, error: type[Exception] = SpuriousSignalError) -> float:
    """The declared quantile (0 < q < 1) of the toy maxima (the empirical quantile, linear interpolation)."""
    vals = sorted(float(v) for v in maxima)
    if not vals or not (0 < quantile < 1):
        raise error("an allowance needs toy maxima and a quantile in (0, 1)")
    pos = quantile * (len(vals) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)


def total_error(stat: float, rec: dict) -> float:
    """sqrt(stat^2 + S_spur^2): the yield error with the spurious signal carried as a systematic."""
    return math.hypot(float(stat), systematic(rec))

#!/usr/bin/env python3
"""Multiple-testing corrections of a family of p-values: Bonferroni, Holm, Sidak (familywise error rate, FWER) and
Benjamini-Hochberg, Benjamini-Yekutieli (false discovery rate, FDR).

Purpose: when several hypotheses are tested, say which error rate the reported rejections control. The FWER methods
bound the probability of any false rejection; the FDR methods bound the expected fraction of false rejections among
the rejections. Neither replaces the look-elsewhere correction of one scan over a continuous parameter (use
look_elsewhere.py or global_significance.py); skills/hep-statistics/references/multiple-testing.md says which question
each one answers. The procedures are those of core/stats/multiplicity.py (shared with core/simcal and hep-computing's
check_definitions.py).

Subcommands (one per method; each is an operation of contracts/tool_contracts/multiple_testing.json):
  bonferroni  FWER, any dependence.
  holm        FWER, any dependence; step-down, rejects at least what bonferroni rejects.
  sidak       FWER; needs independence, or Gaussian test statistics that are two-sided (any correlation) or one-sided
              with non-negative correlations. Otherwise it routes to bonferroni (applicability sidak-dependence).
  bh          FDR; needs independence or positive regression dependence (PRDS) of the true-null p-values. Declared
              PRDS is accepted for one-sided tests only; one-sided Gaussian statistics with non-negative correlations
              are PRDS (Benjamini-Yekutieli 2001). Otherwise, also when the dependence is not declared, it routes to
              by (applicability bh-dependence).
  by          FDR, any dependence.

Input JSON (--input): {"pvalues": [p, ...] or {"name": p, ...},
  "dependence": "independent" | "prds" | "gaussian" | "arbitrary" (default arbitrary: not declared),
  "sidedness": "one-sided" | "two-sided" (needed for prds and gaussian),
  "correlation": [[...]] (gaussian only: the correlation matrix of the test statistics, in the order of pvalues, each
  statistic oriented so that large values reject; a test that rejects for small values enters with its sign flipped,
  which flips the signs of its correlations)}
Duplicate names in the pvalues object (or any repeated JSON key) are rejected, never collapsed.
--level L (alpha for FWER, q for FDR) adds the rejections; without it only adjusted p-values are reported.
Output JSON: status, method_requested, method (after a route), error_rate, level, m, dependence, sidedness, tests
[{name, p, adjusted_p, rejected}], n_rejected, assumption_ledger, warnings. The applicability conditions are declared in
the tool contract (through core/stats/applicability_table.json); --applicability FILE gives overrides
(skills/hep-statistics/references/applicability.md).
Usage: python3 multiple_testing.py {bonferroni,holm,sidak,bh,by} --input FILE [--level L] [--applicability FILE]
Exit codes: 0 ok; 2 rejected input; 3 incomplete (applicability declaration missing).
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
import sys
from pathlib import Path

ENTRY = "skills/hep-statistics/scripts/multiple_testing.py"  # key of the declarations in the applicability table
METHODS = ("bonferroni", "holm", "sidak", "bh", "by")
DEPENDENCE = ("independent", "prds", "gaussian", "arbitrary")
SIDEDNESS = ("one-sided", "two-sided")
PSD_TOL = 1e-10  # a pivot below -PSD_TOL (relative to the diagonal) means the correlation matrix is not semidefinite


def _plugin_import(name: str):
    """core.stats.<name>, imported when first used: importing this module changes neither sys.path nor the bytecode
    setting (the plugin root is added only if the import needs it, as when the file is run as a script)."""
    import importlib
    try:
        return importlib.import_module(f"core.stats.{name}")
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        return importlib.import_module(f"core.stats.{name}")


def _positive_semidefinite(r: list[list[float]]) -> bool:
    """Cholesky with zero pivots allowed (a semidefinite matrix such as full correlation passes); no repair."""
    n = len(r)
    low = [[0.0] * n for _ in range(n)]
    for j in range(n):
        d = r[j][j] - math.fsum(low[j][k] ** 2 for k in range(j))
        if d < -PSD_TOL:
            return False
        if d <= PSD_TOL:
            for i in range(j + 1, n):  # a zero pivot: the rest of the column must vanish too
                if abs(r[i][j] - math.fsum(low[i][k] * low[j][k] for k in range(j))) > 1e-8:
                    return False
            continue
        low[j][j] = math.sqrt(d)
        for i in range(j + 1, n):
            low[i][j] = (r[i][j] - math.fsum(low[i][k] * low[j][k] for k in range(j))) / low[j][j]
    return True


def _no_duplicate_keys(pairs):
    """json object_pairs_hook: a repeated key is an error (json.load would keep only the last value)."""
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise ValueError(f"repeated key(s) in the input: {', '.join(dup)}")
    return dict(pairs)


def load(doc) -> dict:
    """Validate the input: {names, pvalues, dependence, sidedness, correlation}; ValueError when malformed."""
    if not isinstance(doc, dict):
        raise ValueError("input must be a JSON object")
    extra = set(doc) - {"pvalues", "dependence", "sidedness", "correlation"}
    if extra:
        raise ValueError(f"unknown input fields: {', '.join(sorted(extra))}")
    raw = doc.get("pvalues")
    if isinstance(raw, dict):
        names, vals = [str(k) for k in raw], list(raw.values())
    elif isinstance(raw, list):
        names, vals = [str(i) for i in range(len(raw))], raw
    else:
        raise ValueError("pvalues must be a list of numbers or an object {name: p}")
    if not vals:
        raise ValueError("pvalues is empty")
    if any(isinstance(p, bool) or not isinstance(p, (int, float)) or not math.isfinite(p) for p in vals):
        raise ValueError("every p-value must be a finite number")
    dep = doc.get("dependence", "arbitrary")
    if dep not in DEPENDENCE:
        raise ValueError(f"dependence must be one of {', '.join(DEPENDENCE)}")
    side = doc.get("sidedness")
    if side is not None and side not in SIDEDNESS:
        raise ValueError(f"sidedness must be one of {', '.join(SIDEDNESS)}")
    if dep in ("prds", "gaussian") and side is None:
        raise ValueError(f"dependence {dep} needs sidedness (one-sided or two-sided)")
    corr = doc.get("correlation")
    if (corr is not None) != (dep == "gaussian"):
        raise ValueError("correlation is given exactly when dependence is gaussian")
    if corr is not None:
        m = len(vals)
        square = isinstance(corr, list) and len(corr) == m
        if not (square and all(isinstance(row, list) and len(row) == m for row in corr)):
            raise ValueError(f"correlation must be a {m} x {m} matrix (one row and column per p-value)")
        for row in corr:
            if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or abs(x) > 1
                   for x in row):
                raise ValueError("correlation entries must be finite numbers in [-1, 1]")
        corr = [[float(x) for x in row] for row in corr]
        if any(corr[i][i] != 1.0 for i in range(m)):
            raise ValueError("the correlation matrix must have a unit diagonal")
        if any(abs(corr[i][j] - corr[j][i]) > 1e-12 for i in range(m) for j in range(i)):
            raise ValueError("the correlation matrix must be symmetric")
        if not _positive_semidefinite(corr):
            raise ValueError("the correlation matrix is not positive semidefinite (it is not repaired)")
    return {"names": names, "pvalues": [float(p) for p in vals], "dependence": dep, "sidedness": side,
            "correlation": corr}


def _min_correlation(corr) -> float | None:
    m = len(corr)
    return min((corr[i][j] for i in range(m) for j in range(i)), default=None)


def dependence_evidence(inp: dict) -> dict:
    """The evidence of the dependence conditions: what was declared and, for gaussian, the smallest correlation."""
    ev = {"dependence": inp["dependence"], "sidedness": inp["sidedness"]}
    if inp["correlation"] is not None:
        ev["min_correlation"] = _min_correlation(inp["correlation"])
    ev["basis"] = {"independent": "declared in the input, not checked from the data",
                   "prds": "declared in the input, not checked from the data",
                   "gaussian": "checked from the declared correlation matrix of Gaussian test statistics",
                   "arbitrary": "no dependence structure declared"}[inp["dependence"]]
    return ev


def supports_benjamini_hochberg(inp: dict) -> bool:
    """Independence, declared PRDS of one-sided tests, or one-sided Gaussian statistics with correlations >= 0."""
    dep, side = inp["dependence"], inp["sidedness"]
    if dep == "independent":
        return True
    if dep == "prds":
        return side == "one-sided"
    if dep == "gaussian":
        mc = _min_correlation(inp["correlation"])
        return side == "one-sided" and (mc is None or mc >= 0)
    return False


def supports_sidak(inp: dict) -> bool:
    """Independence, two-sided Gaussian statistics (Sidak 1967), or one-sided ones with correlations >= 0 (Slepian)."""
    dep, side = inp["dependence"], inp["sidedness"]
    if dep == "independent":
        return True
    if dep == "gaussian":
        mc = _min_correlation(inp["correlation"])
        return side == "two-sided" or mc is None or mc >= 0
    return False


ROUTE_CHECKS = {"bh": ("bh-dependence", supports_benjamini_hochberg), "sidak": ("sidak-dependence", supports_sidak)}


def run_method(inp: dict, method: str, level: float | None, ctx) -> dict:
    """Check the declared conditions of `method`, follow a route, and compute the result."""
    mt = _plugin_import("multiplicity")
    ps = inp["pvalues"]
    ctx.check("p-values-in-unit-interval", all(0 <= p <= 1 for p in ps), evidence={"min_p": min(ps), "max_p": max(ps)})
    used = method
    if method in ROUTE_CHECKS:
        cond, supported = ROUTE_CHECKS[method]
        item = ctx.check(cond, supported(inp), evidence=dependence_evidence(inp))
        if item.get("action") == "method-switched":
            used = item["method_switched_to"]
    adjusted = mt.adjust(inp["pvalues"], used)
    tests = [{"name": n, "p": p, "adjusted_p": a} for n, p, a in zip(inp["names"], inp["pvalues"], adjusted)]
    out = {"status": "ok", "method_requested": method, "method": used, "error_rate": mt.ERROR_RATE[used],
           "level": level, "m": len(tests), "dependence": inp["dependence"], "sidedness": inp["sidedness"]}
    if used == "by":
        out["by_constant"] = mt.by_constant(len(tests))
    if level is not None:
        for t, r in zip(tests, mt.reject(inp["pvalues"], used, level)):
            t["rejected"] = r
        out["n_rejected"] = sum(t["rejected"] for t in tests)
    out["tests"] = tests
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Multiple-testing corrections (FWER: Bonferroni, Holm, Sidak; FDR: "
                                            "Benjamini-Hochberg, Benjamini-Yekutieli) with declared applicability.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in METHODS:
        g = sub.add_parser(name, help=f"{name} adjusted p-values and rejections")
        g.add_argument("--input", required=True, help="JSON: pvalues, dependence, sidedness, correlation")
        g.add_argument("--level", type=float, default=None,
                       help="alpha (FWER methods) or q (FDR methods) in (0, 1); adds the rejections")
        _plugin_import("applicability").add_argument(g)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    ap = _plugin_import("applicability")
    try:
        if args.level is not None and not (math.isfinite(args.level) and 0 < args.level < 1):
            raise ValueError("--level must be in (0, 1)")
        try:
            options = ap.read_options(args.applicability, ValueError)
            ctx = ap.Context(ap.load(ENTRY, args.cmd), options, error=ValueError)
        except ap.DeclarationMissing as exc:
            print(json.dumps({"status": "incomplete", "error": str(exc)}))
            return 3
        with open(args.input, encoding="utf-8") as fh:
            inp = load(json.load(fh, object_pairs_hook=_no_duplicate_keys))
        out = ctx.finish(run_method(inp, args.cmd, args.level, ctx))
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

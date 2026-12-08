#!/usr/bin/env python3
"""Combine measurements of one binned observable by generalized least squares, after the combination plan allows it.

Purpose: a combination is only as good as its joint covariance. This script first runs the contracts combination
plan (same observable after the comparison gate, covariance present for every input, every cross-dataset block
declared with evidence or a scoped assumption, shared auxiliary measurements declared, no envelope put into a
Gaussian matrix). Only then does it solve x = (H^T C^-1 H)^-1 H^T C^-1 y with the full joint covariance C.

Input JSON: {"datasets": [{"id", "observable", "covariance": "present", "auxiliary": [...], "uncertainties": [...],
              "values": [...]}...], "correlations": [...], "joint_covariance": [[...]]}
  joint_covariance is the full matrix over the concatenated values (dataset order), cross blocks included.
  Every dataset must have the same number of bins. The cross blocks must agree with the declared correlations: a pair
  declared only independent needs an all-zero block, a pair with a declared correlation needs a non-zero block.
Output: JSON {"status": "combined" | "refused", "plan", "values", "covariance", "chi2", "ndf",
  "joint_covariance_conditioning"}. joint_covariance_conditioning (hep-statistics R7b) is the condition number of the
  joint covariance judged on its correlation matrix (scale-free, as covariance_fit.py), with near_singular above
  COND_WARN = 1e10; a near-singular matrix (for example a correlation 1 - 1e-12) is combined, not regularized, and
  carries a warning: the weights and chi2 then depend on poorly determined directions.
Exit codes: 0 combined, 1 refused by the plan, a matrix contradicting the declared correlations or a
non-positive-definite matrix, 2 unreadable input or numpy not installed.
Run: python3 <plugin root>/skills/hep-statistics/scripts/combine_measurements.py input.json [--applicability FILE]
Applicability (hep-statistics R6b): the run checks the conditions declared in
contracts/tool_contracts/combine_measurements.json (through core/stats/applicability_table.json) and prints them as
"assumption_ledger"; --applicability FILE gives declarations (skills/hep-statistics/references/applicability.md).
Requires numpy (not needed for --help).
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

import json
import sys
from pathlib import Path

try:
    import numpy as np
except ImportError:  # --help works without numpy; combine() reports it
    np = None

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from contracts.comparison.combination import plan_combination  # noqa: E402
from core.protected.guard import guard, protected_main  # noqa: E402
from contracts import KNOWN_CAPABILITIES  # noqa: E402
from core.stats import applicability  # noqa: E402

ENTRY = "skills/hep-statistics/scripts/combine_measurements.py"  # key of the declarations in the applicability table
USAGE = "usage: combine_measurements.py [-h] [--applicability APPLICABILITY] input"
COND_WARN = 1e10  # as covariance_fit.py: above it the combination depends on poorly determined directions (R7b)


def gls(values_list, cov):
    if len({len(v) for v in values_list}) != 1:
        raise ValueError(f"every dataset needs the same number of bins; got {[len(v) for v in values_list]}")
    y = np.concatenate([np.asarray(v, float) for v in values_list])
    n = len(values_list[0])
    h = np.vstack([np.eye(n)] * len(values_list))
    c = np.asarray(cov, float)
    if c.shape != (len(y), len(y)) or not np.allclose(c, c.T, rtol=0, atol=1e-12 * np.abs(c).max()):
        raise ValueError("joint covariance must be square, symmetric and match the concatenated values")
    np.linalg.cholesky(c)  # raises LinAlgError when not positive definite
    ci = np.linalg.inv(c)
    cov_x = np.linalg.inv(h.T @ ci @ h)
    x = cov_x @ h.T @ ci @ y
    r = y - h @ x
    return x, cov_x, float(r @ ci @ r), len(y) - n


def conditioning(cov) -> dict:
    """Condition number of a positive-definite joint covariance judged on its correlation matrix (scale-free: values
    in different units or decades do not make a well-conditioned matrix look singular; hep-statistics R7b)."""
    c = np.asarray(cov, float)
    d = np.sqrt(np.diag(c))
    ev = np.linalg.eigvalsh(c / np.outer(d, d))
    # below the double-precision resolution of the eigenvalues (n eps lambda_max) the smallest one is not resolved:
    # the condition number is then reported as its lower bound, finite, never inf in the JSON (step-8 review N8)
    floor = len(ev) * np.finfo(float).eps * float(ev[-1])
    resolved = bool(ev[0] > floor)
    cond = float(ev[-1] / (ev[0] if resolved else floor))
    out = {"condition_number": cond, "near_singular": not cond <= COND_WARN, "threshold": COND_WARN,
           "judged_on": "correlation matrix (scale-free)"}
    if not resolved:
        out["lower_bound"] = True
    return out


def conditioning_warning(info: dict) -> str:
    bound = "at least " if info.get("lower_bound") else ""
    return (f"the joint covariance is near-singular (condition number {bound}{info['condition_number']:.3g} > "
            f"{COND_WARN:g} on its correlation matrix): the weights and chi2 depend on poorly determined directions "
            "(for example a correlation of almost 1, or a duplicated measurement); it is not regularized, check the "
            "correlation model")


def cross_block_conflicts(datasets, cov, plan) -> list:
    """Cross blocks of the joint covariance that contradict the declared correlations (plan["cross_blocks"])."""
    c = np.asarray(cov, float)
    starts = np.cumsum([0] + [len(d["values"]) for d in datasets])
    if c.ndim != 2 or c.shape[0] != starts[-1] or c.shape[1] != starts[-1]:
        return []  # gls reports the shape mismatch
    atol = 1e-12 * np.abs(c).max() if c.size else 0.0
    conflicts = []
    for i, a in enumerate(datasets):
        for j in range(i + 1, len(datasets)):
            b = datasets[j]
            decl = plan["cross_blocks"].get(" x ".join(sorted((a["id"], b["id"]))), [])
            nonzero = bool(np.any(np.abs(c[starts[i]:starts[i + 1], starts[j]:starts[j + 1]]) > atol))
            correlated = any(not d.get("independent") for d in decl)
            if decl and not correlated and nonzero:
                conflicts.append(f"{a['id']} and {b['id']} are declared independent but their joint_covariance cross block is non-zero")
            elif correlated and not nonzero:
                conflicts.append(f"{a['id']} and {b['id']} have a declared correlation but their joint_covariance cross block is zero")
    return conflicts


def combine(doc: dict) -> dict:
    guard("combine_measurements.combine")
    if np is None:
        raise ImportError("numpy is required to combine measurements; install it (pip install numpy)")
    plan = plan_combination(doc["datasets"], doc.get("correlations", []))
    if not plan["combinable"]:
        return {"status": "refused", "plan": plan}
    try:
        conflicts = cross_block_conflicts(doc["datasets"], doc["joint_covariance"], plan)
        if conflicts:
            return {"status": "refused", "plan": plan,
                    "reason": "joint_covariance contradicts the declared correlations: " + "; ".join(conflicts)}
        x, cov, chi2, ndf = gls([d["values"] for d in doc["datasets"]], doc["joint_covariance"])
    except (ValueError, np.linalg.LinAlgError) as exc:
        return {"status": "refused", "plan": plan, "reason": str(exc)}
    out = {"status": "combined", "plan": plan, "values": x.tolist(), "covariance": cov.tolist(), "chi2": chi2, "ndf": ndf,
           "joint_covariance_conditioning": conditioning(doc["joint_covariance"])}
    if out["joint_covariance_conditioning"]["near_singular"]:
        out["warnings"] = [conditioning_warning(out["joint_covariance_conditioning"])]
    return out


@protected_main("combine_measurements", capabilities=KNOWN_CAPABILITIES)
def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help"):
        print(USAGE + "\n\n" + __doc__)
        return 0
    appl_path = None
    if applicability.OPTION in args:
        k = args.index(applicability.OPTION)
        if k + 1 >= len(args):
            print(USAGE + "\n\n" + __doc__)
            return 2
        appl_path = args[k + 1]
        del args[k:k + 2]
    if len(args) != 1:
        print(USAGE + "\n\n" + __doc__)
        return 2
    try:
        doc = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    try:
        ctx = applicability.Context(applicability.load(ENTRY, "combine"), applicability.read_options(appl_path))
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"status": "incomplete", "error": str(exc)}))
        return 3
    except applicability.ApplicabilityError as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    try:
        res = combine(doc)
    except ImportError as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    _ledger(ctx, res)
    res = ctx.finish(res, res["status"])
    print(json.dumps(res, indent=1))
    return 0 if res["status"] == "combined" else 1


def _ledger(ctx: applicability.Context, res: dict) -> None:
    """The declared conditions, from the plan and the refusal reason of combine() (R6b)."""
    plan, reason = res.get("plan") or {}, res.get("reason") or ""
    ctx.check("combination-plan", bool(plan.get("combinable")), evidence={"combinable": bool(plan.get("combinable"))},
              message="the combination plan refused the inputs (see plan)")
    if not plan.get("combinable"):
        return
    crossed = reason.startswith("joint_covariance contradicts")
    ctx.check("cross-blocks-consistent", not crossed, message=reason or None)
    if crossed:
        return
    if res["status"] == "combined" or "positive definite" in reason:
        ctx.check("joint-covariance-positive-definite", res["status"] == "combined", message=reason or None)
    info = res.get("joint_covariance_conditioning")
    if isinstance(info, dict):   # E1 of the numerical-guard layer (R7b): warn, never regularize
        text = conditioning_warning(info)
        item = ctx.check("joint-covariance-conditioning", info["condition_number"], message=text)
        if item.get("action") == "warned":   # the ledger's warning replaces combine()'s own copy of the text
            res["warnings"] = [w for w in res.get("warnings") or [] if w != text]


if __name__ == "__main__":
    sys.exit(main())

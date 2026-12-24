#!/usr/bin/env python3
"""Linear Hessian profiling (Hessian reweighting) of a published Hessian PDF set with new data (S12).

Purpose: the effect of new data on a Hessian set, its consistency with the set (the penalty term), the updated central
prediction and uncertainties, without refitting. See <plugin root>/skills/hep-statistics/references/pdf-fit-statistics.md.
Method (Paukkunen and Zurita, arXiv:1402.6623v3, Sec. 3, Eqs. 3.1-3.12; read 2026-10-23), linear version:
  D_ik = (y_i[S_k+] - y_i[S_k-]) / 2,   tbar_k = (t_k+ + t_k-) / 2 (tolerance; sqrt(Delta chi^2) for a fixed tolerance)
  B = D^T C^-1 D + diag(tbar_k^2),   a = D^T C^-1 (y[S_0] - y),   w_min = -B^-1 a              (Eqs. 3.5-3.7)
  penalty P = sum_k (tbar_k w_k,min)^2  (Eq. 3.8; P << Delta chi^2: consistent; P >~ Delta chi^2: tension)
  profiled prediction O_new = O[S_0] + sum_k D^O_k w_k,min                                   (Eqs. 3.2, 3.9)
  profiled uncertainty: new error sets along the eigenvectors of B with tolerance t^ (Eq. 3.12), so
  delta O_new = t^ sqrt(D^O^T B^-1 D^O), t^ = sqrt(Delta chi^2) of the original set (--tolerance)
The linearity check (this script's heuristic) compares each member's prediction with the linear model: the asymmetry
|(y[S_k+] + y[S_k-]) / 2 - y[S_0]| relative to |D_k| (0 for a linear dependence, and always 0 for a symmhessian set);
a large value warns that the linear approximation may not hold (their Sec. 3 gives a non-linear extension, not
implemented). With a dynamic tolerance the penalty is not interpreted and the profiled uncertainty is not given (the
Eq. 3.12 construction uses one tolerance).
Input JSON: {"set": name, "error_type": "hessian" (asymmetric pairs) | "symmhessian", "tolerance_delta_chi2": value
from the set's documentation, "members": [[y_i for each data point] for S_0, S_1+, S_1-, ...] (hessian) or
[S_0, S_1, ...] (symmhessian, S_k- taken as 2 S_0 - S_k+), "data": [...], "covariance": [[...]], "observables":
{name: [O for each member]} (optional), "dynamic_tolerance": [[t_k+, t_k-] ...] (optional)}.
Exit codes (core/status.py): 0 ok (with a warning when the linearity check fails); 1 refused (not a Hessian set; an
asymmetric set whose eigenvector-member count, central excluded, is odd; a covariance that is not positive definite);
2 rejected (unreadable or inconsistent input; a bad --applicability file); 3 incomplete (NumPy missing, or the
applicability declaration is missing). Requires NumPy (core stack).
Applicability (hep-statistics DOM-11; contracts/tool_contracts/hessian_profiling.json through
core/stats/applicability_table.json; --applicability FILE): "assumption_ledger" lists hessian-set, eigenvector-pairs
and covariance-positive-definite (each refuses, as above; a refused run carries the ledger up to the condition that
fired) and linearity: a warning when the members' largest relative asymmetry exceeds the declared [Proposal] default
0.1 (overridable); asymmetries at the rounding level of the member values (at most 64 machine epsilons of their
magnitude) count as zero in this check, so it never fires on rounding alone.
Model specification (DOM-11): importing this module registers the model-spec/1 adapter "hessian-profiling"
(model_spec_document() writes its document). It is not among the core adapters of core/stats/model_adapters.py:
a command that binds a document (model_spec.py check, intervals.py) reports it as not registered unless the
caller has imported hessian_profiling first (in Python). It has no poi (every parameter is a nuisance w_k) and no
generator, so intervals and toys do not apply to it: -ln L(w) = [chi2_new(w) + sum_k (tbar_k w_k)^2] / 2 with
chi2_new(w) = (y[S_0] + D w - y)^T C^-1 (y[S_0] + D w - y), one nuisance w_k per eigenvector (Gaussian penalty of
width 1 / tbar_k), data block "data"; its minimum is w_min and -ln L(w_min) = (chi2_new_data_after + penalty_P) / 2.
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

sys.dont_write_bytecode = True  # importing core leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core.status import add_status_argument, exit_code  # noqa: E402
from core.stats import applicability  # noqa: E402

ENTRY = "skills/hep-statistics/scripts/hessian_profiling.py"  # key of the declaration in the applicability table
# the refusals in the order profile() reaches them (a refused run's ledger passes the ones before)
REFUSALS = ("hessian-set", "covariance-positive-definite", "eigenvector-pairs")
ROUNDING_ULPS = 64  # asymmetries up to this many machine epsilons of the member values count as zero (linearity)

SOURCE = "Paukkunen and Zurita, arXiv:1402.6623v3, Sec. 3, Eqs. 3.1-3.12 (read 2026-10-23)"


class ProfError(ValueError):
    def __init__(self, msg, status="rejected", condition=None):
        super().__init__(msg)
        self.status = status
        self.condition = condition  # the applicability condition a refusal belongs to


def split_members(arr, error_type):
    """central y0 (n), plus and minus arrays (K x n)."""
    import numpy as np
    y0, rest = arr[0], arr[1:]
    if error_type == "hessian":
        if len(rest) % 2:
            raise ProfError(f"an asymmetric Hessian set has pairs of eigenvector members; {len(rest)} members after the "
                            "central one is odd (LHAPDF counts the central member: 1 + 2N in total)", status="refused",
                            condition="eigenvector-pairs")
        return y0, rest[0::2], rest[1::2]
    return y0, rest, 2 * y0[None, :] - rest


def profile(doc: dict) -> dict:
    import numpy as np
    et = doc.get("error_type")
    if et not in ("hessian", "symmhessian"):
        raise ProfError(f"error_type {et!r} is not a Hessian set (replica sets go to pdf_reweighting.py)",
                        status="refused", condition="hessian-set")
    try:
        mem = np.asarray(doc["members"], dtype=float)
        y = np.asarray(doc["data"], dtype=float)
        c = np.asarray(doc["covariance"], dtype=float)
        tol = float(doc["tolerance_delta_chi2"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ProfError(f"input needs members, data, covariance, tolerance_delta_chi2: {exc}") from exc
    if mem.ndim != 2 or mem.shape[1] != y.size or c.shape != (y.size, y.size) or mem.shape[0] < 2:
        raise ProfError("members must be M x n (central first), data n, covariance n x n")
    if not (np.all(np.isfinite(mem)) and np.all(np.isfinite(y)) and np.all(np.isfinite(c))) or not (
            math.isfinite(tol) and tol > 0):
        raise ProfError("non-finite input or a non-positive tolerance")
    if not np.allclose(c, c.T, rtol=1e-12, atol=0):
        raise ProfError("the covariance is not symmetric")
    try:
        np.linalg.cholesky(c)
    except np.linalg.LinAlgError as exc:
        raise ProfError("the covariance is not positive definite", status="refused",
                        condition="covariance-positive-definite") from exc
    y0, yp, ym = split_members(mem, et)
    K = yp.shape[0]
    D = ((yp - ym) / 2.0).T  # n x K
    if doc.get("dynamic_tolerance") is not None:
        tt = np.asarray(doc["dynamic_tolerance"], dtype=float)
        if tt.shape != (K, 2) or not np.all(tt > 0):
            raise ProfError("dynamic_tolerance must be K pairs of positive [t+, t-]")
        tbar = tt.mean(axis=1)
    else:
        tbar = np.full(K, math.sqrt(tol))
    ci = np.linalg.inv(c)
    B = D.T @ ci @ D + np.diag(tbar ** 2)
    a = D.T @ ci @ (y0 - y)
    w = -np.linalg.solve(B, a)
    penalty = float(np.sum((tbar * w) ** 2))
    chi2_before = float((y0 - y) @ ci @ (y0 - y))
    ynew = y0 + D @ w
    chi2_after = float((ynew - y) @ ci @ (ynew - y))
    scale = np.maximum(np.abs(D.T), 1e-300)
    nonlin = np.abs((yp + ym) / 2.0 - y0[None, :]) / scale
    out = {"n_eigenvectors": int(K), "w_min": w.tolist(), "penalty_P": penalty, "tolerance_delta_chi2": tol,
           "consistency": ("not interpreted: with a dynamic tolerance the single-Delta chi^2 reading is lost "
                           "(Paukkunen and Zurita, Sec. 3); check that each z_k = tbar_k w_k stays within its tolerance"
                           if doc.get("dynamic_tolerance") is not None else
                           "P << Delta chi^2 (here P < 0.1 Delta chi^2, this script's convention): consistent with the set"
                           if penalty < 0.1 * tol else
                           "P comparable to or above Delta chi^2: tension with the set" if penalty >= tol else
                           "P below Delta chi^2"),
           "chi2_new_data_before": chi2_before, "chi2_new_data_after": chi2_after,
           "linearity_max_relative_asymmetry": float(np.max(nonlin)) if nonlin.size else 0.0}
    binv = np.linalg.inv(B)
    obs = {}
    for name, vals in (doc.get("observables") or {}).items():
        o = np.asarray(vals, dtype=float)
        if o.shape != (mem.shape[0],) or not np.all(np.isfinite(o)):
            raise ProfError(f"observable {name} needs one finite value per member")
        o0, op, om = split_members(o[:, None], et)
        dO = ((op - om) / 2.0)[:, 0]
        obs[name] = {"central_before": float(o0[0]), "central_after": float(o0[0] + dO @ w),
                     "symmetric_uncertainty_before": float(np.sqrt(np.sum(dO ** 2))),
                     "uncertainty_after": (None if doc.get("dynamic_tolerance") is not None else
                                           math.sqrt(tol) * float(np.sqrt(dO @ binv @ dO))),
                     "note": "before: the set's symmetric Hessian sum at its own tolerance; after: Eq. 3.12 with "
                             "t^ = sqrt(Delta chi^2)"}
    out["observables"] = obs
    return out


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = input the tool cannot use."""

    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input", help="JSON input (see the module docstring)")
    add_status_argument(ap)
    applicability.add_argument(ap)
    a = ap.parse_args(argv)
    base = {"status_label": a.status, "inputs": {"input": a.input}}
    ctx = None
    try:
        try:
            import numpy  # noqa: F401
        except ImportError as exc:
            raise ProfError(f"NumPy is needed: {exc}", status="missing-dependency") from exc
        try:
            doc = json.loads(Path(a.input).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ProfError(f"cannot read {a.input}: {exc}") from exc
        if not isinstance(doc, dict):
            raise ProfError("the input must be a JSON object")
        try:
            ctx = applicability.Context(applicability.load(ENTRY, "profile"),
                                        applicability.read_options(a.applicability, ProfError), error=ProfError)
        except applicability.DeclarationMissing as exc:
            raise ProfError(str(exc), status="incomplete") from None
        out = profile(doc)
        _apply(ctx, doc, out)
    except ProfError as exc:
        res = {"status": exc.status, **base, "reason": str(exc)}
        if ctx is not None and exc.status == "refused" and exc.condition in REFUSALS:
            for cond in REFUSALS[:REFUSALS.index(exc.condition)]:
                ctx.check(cond, True)
            ctx.check(exc.condition, False, message=str(exc))
            res["assumption_ledger"] = ctx.ledger()
        print(json.dumps(res, indent=1))
        return exit_code(exc.status)
    res = ctx.finish({"status": "ok", **base, "method": SOURCE, "outputs": out})
    print(json.dumps(res, indent=1))
    return exit_code(res["status"])


def linearity_check_value(doc: dict) -> float:
    """The value the linearity condition compares with its threshold: linearity_max_relative_asymmetry with every
    asymmetry at the rounding level of the member values (<= ROUNDING_ULPS machine epsilons of their magnitude) set to
    zero, so that an insensitive point (|D_ik| near 0) cannot fire the warning by rounding alone."""
    import numpy as np
    mem = np.asarray(doc["members"], dtype=float)
    y0, yp, ym = split_members(mem, doc["error_type"])
    asym = np.abs((yp + ym) / 2.0 - y0[None, :])
    floor = ROUNDING_ULPS * np.finfo(float).eps * np.maximum(np.maximum(np.abs(yp), np.abs(ym)), np.abs(y0)[None, :])
    asym = np.where(asym <= floor, 0.0, asym)
    rel = asym / np.maximum(np.abs((yp - ym) / 2.0), 1e-300)
    return float(np.max(rel)) if rel.size else 0.0


def _apply(ctx, doc: dict, out: dict) -> None:
    """The declared conditions (DOM-11) of a run that passed the refusals of profile()."""
    for cond in REFUSALS:
        ctx.check(cond, True)
    value = linearity_check_value(doc)
    ctx.check("linearity", value,
              message=f"the largest relative asymmetry of the members is {value:.3g}, above "
                      f"{ctx.threshold('linearity'):g}: the members depart from the linear model and the linear "
                      "profiling may not hold (the non-linear extension of Paukkunen and Zurita, Sec. 3, is not "
                      "implemented)")


# ------------------------------------------------------------------------------- model-spec/1 adapter (DOM-11)
MODEL_SPEC_ID = "hessian-profiling"


def model_spec_document(doc: dict) -> dict:
    """The model-spec/1 document of a Hessian-profiling input (data block "data": the new data y); one nuisance w_k
    per eigenvector, init 0 (the set's central member)."""
    import numpy as np
    profile(doc)  # the tool's own refusals and rejections first
    _, yp, _ = split_members(np.asarray(doc["members"], dtype=float), doc["error_type"])
    keys = ("error_type", "members", "covariance", "tolerance_delta_chi2", "dynamic_tolerance")
    return {"schema": "model-spec/1",
            "parameters": [{"name": f"w{k + 1}", "role": "nuisance", "init": 0.0} for k in range(yp.shape[0])],
            "nll": {"family": "gaussian-chi2", "implementation": {"kind": "adapter", "ref": MODEL_SPEC_ID},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln det C", "n ln(2 pi) / 2"]},
            "generator": {"provides": False},
            "metadata": {"provenance": {"hessian_profiling_input": {k: doc[k] for k in keys if doc.get(k) is not None}}}}


def _model_spec_factory(doc, *, blocks, allow_plugin=False, base_dir=None):
    """model-spec adapter of profile()'s linear model: -ln L(w) = [chi2_new(w) + sum_k (tbar_k w_k)^2] / 2 with the
    tool's own pieces (split_members, D, tbar); the input set from metadata.provenance.hessian_profiling_input, the new
    data from the block "data". No generator (the set's members are not a sampling model of the data)."""
    import numpy as np
    from core.stats.model_spec import Binding, ModelSpecError
    del allow_plugin, base_dir
    src = ((doc.get("metadata") or {}).get("provenance") or {}).get("hessian_profiling_input")
    if not isinstance(src, dict) or "data" not in blocks:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: needs metadata.provenance.hessian_profiling_input and the data block "
                             "data")
    try:
        profile(dict(src, data=list(blocks["data"])))
    except ProfError as exc:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: {exc}") from None
    mem = np.asarray(src["members"], dtype=float)
    y0, yp, ym = split_members(mem, src["error_type"])
    d_mat = ((yp - ym) / 2.0).T
    n_ev = yp.shape[0]
    if src.get("dynamic_tolerance") is not None:
        tbar = np.asarray(src["dynamic_tolerance"], dtype=float).mean(axis=1)
    else:
        tbar = np.full(n_ev, math.sqrt(float(src["tolerance_delta_chi2"])))
    cov = np.asarray(src["covariance"], dtype=float)
    chol = np.linalg.cholesky(cov)
    if len(doc.get("parameters") or []) != n_ev:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: the set has {n_ev} eigenvectors; the table lists "
                             f"{len(doc.get('parameters') or [])} parameters")

    def parts(th, b):
        w = np.asarray(th, dtype=float)
        r = np.linalg.solve(chol, y0 + d_mat @ w - np.asarray(b["data"], dtype=float))
        return r * r, (tbar * w) ** 2

    def nll(th, b):
        chi, pen = parts(th, b)
        return 0.5 * float(np.sum(chi) + np.sum(pen))

    def magnitude(th, b):
        chi, pen = parts(th, b)
        return 0.5 * float(np.sum(np.abs(chi)) + np.sum(pen))

    return Binding(nll, dict(blocks), {"data": [y0.size]}, magnitude, None, None, (), "numpy-pcg64", None,
                   {"tool": "hessian_profiling.py (linear profiling)", "eigenvectors": int(n_ev)},
                   tuple(f"w{k + 1}" for k in range(n_ev))), None


def register_model_spec_adapter() -> None:
    """Register the hessian-profiling adapter (model-spec/1); idempotent."""
    from core.stats.model_spec import register_adapter
    register_adapter(MODEL_SPEC_ID, _model_spec_factory)


register_model_spec_adapter()


if __name__ == "__main__":
    sys.exit(main())

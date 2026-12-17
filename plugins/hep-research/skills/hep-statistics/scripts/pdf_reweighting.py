#!/usr/bin/env python3
"""Bayesian reweighting of a Monte Carlo replica set of PDFs (or nPDFs, FFs) with new data (S12).

Purpose: update a published replica set with a new measurement without refitting, with the effective number of
replicas that says when a refit is needed. See <plugin root>/skills/hep-statistics/references/pdf-fit-statistics.md.
Method (sources read 2026-10-23):
  chi2_k = (d - t_k)^T C^-1 (d - t_k) for replica k (n data points, N replicas, covariance C supplied by the user)
  NNPDF weights   w_k proportional to (chi2_k)^((n - 1)/2) exp(-chi2_k / 2)  (Ball et al., arXiv:1012.0836v4, Eqs. 8-9)
  Giele-Keller    w_k proportional to exp(-chi2_k / 2)                       (Giele, Keller, arXiv:hep-ph/9803393v1)
  normalized so that sum_k w_k = N;  N_eff = exp( (1/N) sum_k w_k ln(N / w_k) )   (Ball et al. 1012.0836, Eq. 10)
The choice between the two weight forms is debated (Ball et al. 1012.0836 call the Giele-Keller form an error;
Paukkunen and Zurita, arXiv:1402.6623v3, Sec. 4, find a conclusive answer still to be given) and is recorded as an
alternative-method object;
both are always reported, the requested one is the headline. Reweighted mean of an observable: sum_k w_k O_k / N;
standard deviation likewise. Optional unweighted replica indices (a midpoint variant of 1108.1758 Sec. 3, Eq. 24). The Kish
effective sample size (sum w)^2 / sum w^2 used by `bayes_diagnostics.py reweight` is reported as well; it is a
different quantity from N_eff.
Hessian sets: replicas generated from a Hessian set (Watt and Thorne, arXiv:1205.4024v2) may be reweighted only when
flagged (input "origin": "hessian-generated" and --allow-hessian-replicas), and then only with Giele-Keller weights
and chi2 / Delta chi^2 ("tolerance_delta_chi2"; Paukkunen and Zurita, Sec. 5, Eq. 5.2); a Hessian set itself (central + eigenvectors) is refused (use
`hessian_profiling.py`).
Input JSON: {"set": name, "kind": "replicas", "origin": "native-replicas" | "hessian-generated", "predictions": [[t_k for
each data point] for each replica k], "data": [...], "covariance": [[...]], "observables": {name: [O_k ...]}
(optional)}; replica 0 must not be included (pass replicas 1..N).
Exit codes (core/status.py): 0 ok (with a warning when N_eff is below --min-neff); 1 refused (a Hessian set, Hessian
replicas without the flag, fewer replicas than --min-replicas, a covariance that is not positive definite); 2 rejected
(unreadable or inconsistent input, non-finite values; a bad --applicability file); 3 incomplete (NumPy missing, or the
applicability declaration is missing). Requires NumPy (core stack).
Applicability (hep-statistics T2; contracts/tool_contracts/pdf_reweighting.json through
core/stats/applicability_table.json; --applicability FILE): "assumption_ledger" lists minimum-replicas and
covariance-positive-definite (both refuse, as above; since DOM-11 a refused run carries the ledger up to the condition
that refused) and effective-replicas: without --min-neff, a warning when N_eff
is below the declared [Proposal] default 10 (a very small effective sample: the reweighted moments rest on a few
replicas; refit); with --min-neff the user's threshold is used instead (item effective-replicas-user-threshold).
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

ENTRY = "skills/hep-statistics/scripts/pdf_reweighting.py"  # key of the declaration in the applicability table

SOURCES = {"nnpdf": "Ball et al., arXiv:1012.0836v4, Eqs. 8-10 (read 2026-10-23)",
           "giele-keller": "Giele and Keller, arXiv:hep-ph/9803393v1 (read 2026-10-23)"}


class RwError(ValueError):
    def __init__(self, msg, status="rejected", condition=None):
        super().__init__(msg)
        self.status = status
        self.condition = condition  # the applicability condition a refusal belongs to (DOM-11)


# the declared refusals in the order run() reaches them (a refused run's ledger passes the ones before; DOM-11)
REFUSALS = ("minimum-replicas", "covariance-positive-definite")


def weights(chi2, n_data: int, form: str):
    import numpy as np
    chi2 = np.asarray(chi2, dtype=float)
    if form == "nnpdf" and n_data > 1:
        logw = 0.5 * (n_data - 1) * np.log(np.maximum(chi2, 1e-300)) - 0.5 * chi2
    else:
        logw = -0.5 * chi2
    logw -= logw.max()
    w = np.exp(logw)
    return w * len(w) / w.sum()


def neff(w) -> float:
    import numpy as np
    w = np.asarray(w, dtype=float)
    n = len(w)
    nz = w[w > 0]
    # log(n) - log(w), not log(n / w): a subnormal weight overflowed n / w to inf and N_eff with it (T2-F1)
    return float(math.exp(float(np.sum(nz * (math.log(n) - np.log(nz)))) / n))


def unweight(w, n_out: int) -> list[int]:
    """Deterministic unweighting by the cumulative weight, sampled at the midpoints (j + 0.5)/N' (a variant of Ball et
    al. 1108.1758, Sec. 3, Eq. 24, which uses the right edges j/N')."""
    import numpy as np
    p = np.cumsum(np.asarray(w, dtype=float) / np.sum(w))
    targets = (np.arange(n_out) + 0.5) / n_out
    return [int(np.searchsorted(p, t)) for t in targets]


def run(doc: dict, form: str, min_replicas: int, min_neff: float | None, n_unweight: int | None,
        allow_hessian: bool = False) -> dict:
    import numpy as np
    if doc.get("kind") != "replicas":
        raise RwError("only replica sets are reweighted here; a Hessian set goes to hessian_profiling.py",
                      status="refused")
    origin = doc.get("origin")
    if origin not in ("native-replicas", "hessian-generated"):
        raise RwError('"origin" must be "native-replicas" or "hessian-generated"')
    if origin == "hessian-generated" and not allow_hessian:
        raise RwError("replicas generated from a Hessian set (Watt and Thorne) need --allow-hessian-replicas",
                      status="refused")
    tol = None
    if origin == "hessian-generated":
        if form != "giele-keller":
            raise RwError("replicas generated from a Hessian set are reweighted with Giele-Keller weights and chi2 / "
                          "Delta chi^2 (Paukkunen and Zurita, arXiv:1402.6623v3, Sec. 5, Eq. 5.2; NNPDF weights fail "
                          "there, their Sec. 6)", status="refused")
        tol = doc.get("tolerance_delta_chi2")
        if not isinstance(tol, (int, float)) or isinstance(tol, bool) or not (math.isfinite(tol) and tol > 0):
            raise RwError("Hessian-generated replicas need tolerance_delta_chi2 (the set's Delta chi^2)")
    try:
        t = np.asarray(doc["predictions"], dtype=float)
        d = np.asarray(doc["data"], dtype=float)
        c = np.asarray(doc["covariance"], dtype=float)
    except (KeyError, TypeError, ValueError) as exc:
        raise RwError(f"input needs numeric predictions, data, covariance: {exc}") from exc
    if t.ndim != 2 or d.ndim != 1 or t.shape[1] != d.size or c.shape != (d.size, d.size):
        raise RwError("predictions must be N x n, data n, covariance n x n")
    if not (np.all(np.isfinite(t)) and np.all(np.isfinite(d)) and np.all(np.isfinite(c))):
        raise RwError("non-finite values in the input")
    if t.shape[0] < min_replicas:
        raise RwError(f"{t.shape[0]} replicas are fewer than --min-replicas {min_replicas}", status="refused",
                      condition="minimum-replicas")
    if not np.allclose(c, c.T, rtol=1e-12, atol=0):
        raise RwError("the covariance is not symmetric")
    try:
        L = np.linalg.cholesky(c)
    except np.linalg.LinAlgError as exc:
        raise RwError("the covariance is not positive definite", status="refused",
                      condition="covariance-positive-definite") from exc
    r = np.linalg.solve(L, (d[None, :] - t).T)
    chi2 = np.sum(r * r, axis=0)
    n = d.size
    chi2_w = chi2 / tol if tol else chi2
    w_main = weights(chi2_w, n, form)
    other = "giele-keller" if form == "nnpdf" else "nnpdf"
    w_alt = weights(chi2_w, n, other)
    out = {"n_data": n, "n_replicas": int(t.shape[0]), "chi2": chi2.tolist(), "weight_form": form,
           "chi2_rescaled_by_delta_chi2": tol, "weights": w_main.tolist(), "N_eff": neff(w_main), "kish_ess": float(w_main.sum() ** 2 / np.sum(w_main ** 2)),
           "alternative_method": {"weight_form": other, "N_eff": neff(w_alt),
                                  "note": "the choice of weight form is debated; an alternative-method object"}}
    obs = doc.get("observables") or {}
    res = {}
    for name, vals in obs.items():
        o = np.asarray(vals, dtype=float)
        if o.shape != (t.shape[0],) or not np.all(np.isfinite(o)):
            raise RwError(f"observable {name} needs one finite value per replica")
        for key, w in (("reweighted", w_main), ("alternative", w_alt), ("prior", np.ones_like(w_main))):
            m = float(np.sum(w * o) / len(w))
            sd = float(math.sqrt(max(np.sum(w * (o - m) ** 2) / len(w), 0.0)))
            res.setdefault(name, {})[key] = {"mean": m, "std": sd}
    out["observables"] = res
    if n_unweight:
        out["unweighted_indices"] = unweight(w_main, n_unweight)
    warnings = []
    if min_neff is not None and out["N_eff"] < min_neff:
        warnings.append(f"N_eff = {out['N_eff']:.1f} is below {min_neff}: refit rather than reweight further")
    out["warnings"] = warnings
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
    ap.add_argument("--weights", choices=("nnpdf", "giele-keller"), required=True)
    ap.add_argument("--min-replicas", type=int, required=True, help="the user's minimum replica count")
    ap.add_argument("--min-neff", type=float, help="warn when N_eff falls below this (the user's threshold)")
    ap.add_argument("--unweight", type=int, help="also return this many unweighted replica indices")
    ap.add_argument("--allow-hessian-replicas", action="store_true", help="accept replicas generated from a Hessian set")
    add_status_argument(ap)
    applicability.add_argument(ap)
    a = ap.parse_args(argv)
    base = {"status_label": a.status, "inputs": {k: v for k, v in vars(a).items() if k != "status"}}
    ctx = None
    try:
        try:
            import numpy  # noqa: F401
        except ImportError as exc:
            raise RwError(f"NumPy is needed: {exc}", status="missing-dependency") from exc
        try:
            doc = json.loads(Path(a.input).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RwError(f"cannot read {a.input}: {exc}") from exc
        if not isinstance(doc, dict):
            raise RwError("the input must be a JSON object")
        if a.min_replicas < 2 or (a.unweight is not None and a.unweight < 1):
            raise RwError("--min-replicas must be >= 2 and --unweight >= 1")
        try:
            ctx = applicability.Context(applicability.load(ENTRY, "reweight"),
                                        applicability.read_options(a.applicability, RwError), error=RwError)
        except applicability.DeclarationMissing as exc:
            raise RwError(str(exc), status="incomplete") from None
        out = run(doc, a.weights, a.min_replicas, a.min_neff, a.unweight, a.allow_hessian_replicas)
        _apply(ctx, out, a)
    except RwError as exc:
        res = {"status": exc.status, **base, "reason": str(exc)}
        if ctx is not None and exc.status == "refused" and exc.condition in REFUSALS:
            for cond in REFUSALS[:REFUSALS.index(exc.condition)]:
                ctx.check(cond, True)
            ctx.check(exc.condition, False, message=str(exc))
            res["assumption_ledger"] = ctx.ledger()  # the refused run's ledger (hep-statistics DOM-11)
        print(json.dumps(res, indent=1))
        return exit_code(exc.status)
    res = ctx.finish({"status": "ok", **base, "method": SOURCES[a.weights], "outputs": out})
    if "warnings" in res:  # the warnings stay in outputs.warnings, where they always were
        out["warnings"] = out["warnings"] + [w for w in res.pop("warnings") if w not in out["warnings"]]
    print(json.dumps(res, indent=1))
    return exit_code(res["status"])


def _apply(ctx, out: dict, a) -> None:
    """The declared conditions (T2) of a run that passed the refusals of run()."""
    ctx.check("minimum-replicas", out["n_replicas"] >= a.min_replicas,
              evidence={"replicas": out["n_replicas"], "min_replicas": a.min_replicas})
    ctx.check("covariance-positive-definite", True)
    if a.min_neff is None:
        ctx.check("effective-replicas", out["N_eff"],
                  message=f"N_eff = {out['N_eff']:.1f} is below {ctx.threshold('effective-replicas'):g}: the "
                          "reweighted moments rest on a few replicas; refit rather than reweight")
    else:
        ctx.check("effective-replicas-user-threshold", out["N_eff"] >= a.min_neff,
                  evidence={"N_eff": out["N_eff"], "min_neff": a.min_neff})
        # its text is the run's own --min-neff warning (outputs.warnings)
        ctx.warnings = [w for w in ctx.warnings if not w.startswith("effective-replicas-user-threshold:")]


if __name__ == "__main__":
    sys.exit(main())

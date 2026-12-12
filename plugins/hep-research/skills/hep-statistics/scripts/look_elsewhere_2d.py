#!/usr/bin/env python3
"""Global significance of a two-dimensional scan (look-elsewhere effect in 2D): the Vitells-Gross Euler-characteristic
expansion, with brute-force toys as its check and its fallback.

Purpose: a scan over two parameters (position and width, or two sky coordinates) reports the largest local excess; its
global p-value must account for every point tried. `euler` estimates it from the mean Euler characteristic of the
excursion sets of background-only toy fields (core/stats/euler_characteristic.py):
  p_global(u) ~= rho0(u) + N1 c1(u) + N2 c2(u),
with N1 and N2 fitted at two or more low thresholds (default 1 and 2) and the Euler-characteristic densities of the
declared local null: a chi2 field with s free parameters per point ("chi2", dof s; for s = 1 the Vitells-Gross form
P(chi2_1 > u) + e^(-u/2) (N1 + N2 sqrt(u))) or the one-sided q0 field (half chi2_1). The s = 1 form is never used for
s >= 2. `brute` is the fraction of the same toy fields whose maximum reaches the observed maximum.

Subcommands (operations of contracts/tool_contracts/look_elsewhere_2d.json):
  euler  the expansion at the observed maximum, N1, N2 and their covariance, the error of the global p from it, and a
         run-time check against the toys at the observed maximum when 10 or more toys reach it, else at the highest
         level they resolve (10 exceedances). It routes
         to brute when the expansion does not apply: a one-sided field with s >= 2 (local-null-covered), a grid that is
         coarse for the field's correlation length (grid-resolution), a local statistic that does not follow its
         declared null at the fitting thresholds, for example at low counts (local-null-marginal), a global p above
         0.1 (global-p-range), or the toy check fails (expansion-toy-check, calibrate).
  brute  global p = k/n of the toy maxima with its exact interval (a bound when no toy reaches the observed maximum).

Input JSON (--input): {"local_null": {"kind": "chi2", "dof": s} | {"kind": "q0"} | {"kind": "one-sided-chi2",
  "dof": s}, "observed_max": u_obs or "observed_field": [[q over the grid]], and the background-only toy fields of the
  same scan, "toy_fields": [[[q]]] (n_toys x n1 x n2) or "toy_fields_npy": path of a .npy array of that shape
  (relative to the input file), "thresholds": [u1, u2, ...] (optional, default [1, 2]; positive, increasing),
  "axes": [name1, name2] (optional), "levels": [u, ...] (optional: the expansion at more levels)}.
The grid is the full rectangle of the scan (boundary included); every value finite and non-negative.
--applicability FILE: overrides and declarations (skills/hep-statistics/references/applicability.md); declare
"toys-under-null" when the toy fields are background-only repetitions of the whole scan.
Output JSON: status, method_requested, method, trials_method (euler-characteristic or toys), local_null, observed_max,
local_p, local_z, global_p, global_z, trials_factor, coefficients (euler), brute (the toy result, always), checks,
assumption_ledger, warnings.
Usage: python3 look_elsewhere_2d.py {euler,brute} --input FILE [--applicability FILE]
Needs NumPy. Exit codes: 0 ok; 1 failed (coefficients not identified); 2 rejected input; 3 incomplete (the toy check
could not decide, or the applicability declaration is missing).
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

ENTRY = "skills/hep-statistics/scripts/look_elsewhere_2d.py"  # key of the declarations in the applicability table
COMMANDS = ("euler", "brute")
DEFAULT_THRESHOLDS = (1.0, 2.0)
MAX_FIELDS = 5_000_000    # toys x grid points accepted from JSON (a .npy file has no limit beyond memory)


def _plugin_import(name: str):
    """core.stats.<name>, imported when first used (the plugin root is added only if the import needs it)."""
    import importlib
    try:
        return importlib.import_module(f"core.stats.{name}")
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        return importlib.import_module(f"core.stats.{name}")


def _phi_bar(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def _z_of_p(p):
    """One-sided Z for p in (0, 1) by bisection on the normal tail; None for p outside (0, 1)."""
    if p is None or not 0 < p < 1:
        return None
    lo, hi = -40.0, 40.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _phi_bar(mid) > p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def load(doc: dict, base: Path) -> dict:
    """Validate the input; returns {null, fields [n, n1, n2], observed, thresholds, axes, levels}."""
    import numpy as np
    ec = _plugin_import("euler_characteristic")
    if not isinstance(doc, dict):
        raise ValueError("input must be a JSON object")
    extra = set(doc) - {"local_null", "observed_max", "observed_field", "toy_fields", "toy_fields_npy", "thresholds",
                        "axes", "levels"}
    if extra:
        raise ValueError(f"unknown input fields: {', '.join(sorted(extra))}")
    null = ec.local_null(doc.get("local_null"))
    if ("toy_fields" in doc) == ("toy_fields_npy" in doc):
        raise ValueError("give exactly one of toy_fields and toy_fields_npy")
    if "toy_fields" in doc:
        raw = doc["toy_fields"]
        if not isinstance(raw, list) or not raw:
            raise ValueError("toy_fields must be a non-empty list of 2D grids")
        try:
            fields = np.asarray(raw, dtype=float)
        except (TypeError, ValueError):
            raise ValueError("toy_fields must be numbers on a common rectangular grid") from None
        if fields.size > MAX_FIELDS:
            raise ValueError(f"toy_fields holds {fields.size} values (more than {MAX_FIELDS}): use toy_fields_npy")
    else:
        p = doc["toy_fields_npy"]
        if not isinstance(p, str) or not p:
            raise ValueError("toy_fields_npy must be a path")
        path = Path(p) if Path(p).is_absolute() else base / p
        try:
            fields = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            raise ValueError(f"cannot read toy_fields_npy: {exc}") from None
        fields = np.asarray(fields, dtype=float)
    if fields.ndim != 3 or fields.shape[1] < 2 or fields.shape[2] < 2:
        raise ValueError("toy fields must have shape (n_toys, n1, n2) with n1, n2 >= 2")
    if fields.shape[0] < 2:
        raise ValueError("at least two toy fields are needed")
    if not np.all(np.isfinite(fields)) or np.any(fields < 0):
        raise ValueError("toy field values must be finite and non-negative (a test statistic)")
    if ("observed_max" in doc) == ("observed_field" in doc):
        raise ValueError("give exactly one of observed_max and observed_field")
    if "observed_field" in doc:
        try:
            obs_field = np.asarray(doc["observed_field"], dtype=float)
        except (TypeError, ValueError):
            raise ValueError("observed_field must be a 2D grid of numbers") from None
        if obs_field.shape != fields.shape[1:]:
            raise ValueError("observed_field must have the grid shape of the toy fields")
        if not np.all(np.isfinite(obs_field)) or np.any(obs_field < 0):
            raise ValueError("observed_field values must be finite and non-negative")
        observed = float(obs_field.max())
        at = [int(i) for i in np.unravel_index(int(np.argmax(obs_field)), obs_field.shape)]
    else:
        observed = doc["observed_max"]
        if isinstance(observed, bool) or not isinstance(observed, (int, float)) or not math.isfinite(observed) \
                or observed < 0:
            raise ValueError("observed_max must be a finite, non-negative number")
        observed, at = float(observed), None
    thr = doc.get("thresholds", list(DEFAULT_THRESHOLDS))
    if not isinstance(thr, list) or len(thr) < 2 or any(isinstance(u, bool) or not isinstance(u, (int, float))
                                                        or not math.isfinite(u) or u <= 0 for u in thr):
        raise ValueError("thresholds must be a list of two or more positive numbers")
    if any(b <= a for a, b in zip(thr, thr[1:])):
        raise ValueError("thresholds must be strictly increasing")
    axes = doc.get("axes", ["axis_1", "axis_2"])
    if not (isinstance(axes, list) and len(axes) == 2 and all(isinstance(a, str) and a for a in axes)):
        raise ValueError("axes must be two names")
    levels = doc.get("levels", [])
    if not isinstance(levels, list) or any(isinstance(u, bool) or not isinstance(u, (int, float))
                                           or not math.isfinite(u) or u <= 0 for u in levels):
        raise ValueError("levels must be a list of positive numbers")
    return {"null": null, "fields": fields, "observed": observed, "at": at, "thresholds": [float(u) for u in thr],
            "axes": axes, "levels": [float(u) for u in levels]}


def brute_result(maxima, observed: float) -> dict:
    """The toy global p: exceedances of the observed maximum among the toy maxima."""
    tail = _plugin_import("tail_estimation")
    k = int(sum(1 for m in maxima if m >= observed - 1e-12))
    rec = tail.toy_tail(k, len(maxima))
    p = rec["estimate"]
    return {"global_p": p, "global_p_upper_95": (rec.get("upper_bound") or {}).get("value"),
            "global_z": _z_of_p(p), "exceedances": k, "toys": len(maxima), "tail": rec}


def run(inp: dict, cmd: str, ctx) -> dict:
    import numpy as np
    ec = _plugin_import("euler_characteristic")
    null, fields, u_obs = inp["null"], inp["fields"], inp["observed"]
    maxima = fields.reshape(fields.shape[0], -1).max(axis=1)
    brute = brute_result(maxima.tolist(), u_obs)
    p_loc = ec.local_tail(u_obs, null) if ec.covered(null) else None
    out = {"status": "ok", "method_requested": cmd, "method": cmd, "local_null": null, "observed_max": u_obs,
           "observed_at": None if inp["at"] is None else dict(zip(inp["axes"], inp["at"])),
           "grid": {"shape": [int(fields.shape[1]), int(fields.shape[2])], "axes": inp["axes"]},
           "local_p": p_loc, "local_z": _z_of_p(p_loc), "toys": int(fields.shape[0]), "brute": brute}
    ctx.check("toys-under-null")
    if cmd == "brute":
        ctx.check("observed-within-toy-reach", brute["exceedances"] >= 1,
                  evidence={"exceedances": brute["exceedances"], "toys": brute["toys"]})
        return _fill_result(out, "brute", brute, p_loc)
    used = "euler"
    checks = {}
    item = ctx.check("local-null-covered", ec.covered(null), evidence=null)
    if item.get("action") == "method-switched":
        used = "brute"
    nc = ec.neighbour_correlation(fields)
    checks["neighbour_correlation"] = nc
    if used == "euler":
        item = ctx.check("grid-resolution", nc["min"], evidence=nc["min"])
        if item.get("action") == "method-switched":
            used = "brute"
    if used == "euler":
        marg = ec.marginal_tail_deviation(fields, inp["thresholds"], null)
        checks["local_null_marginal"] = marg
        item = ctx.check("local-null-marginal", marg["max_relative_deviation"], evidence=marg["max_relative_deviation"])
        if item.get("action") == "method-switched":
            used = "brute"
    if used == "euler":
        try:
            coef = ec.fit_coefficients(ec.euler_samples(fields, inp["thresholds"]), inp["thresholds"], null)
        except ec.EulerError as exc:
            coef, reason = None, str(exc)
        identified = coef is not None and math.isfinite(coef["n2"]) and coef["n2"] > 0
        ctx.check("coefficients-identified", identified,
                  evidence={"n1": None if coef is None else coef["n1"], "n2": None if coef is None else coef["n2"]}
                  if coef is not None else {"error": reason})
        if not identified:
            out["status"] = "failed"
            return _fill_result(out, "euler", None, p_loc)
        p_ec, s_ec = ec.global_p(u_obs, coef, null)
        out["coefficients"] = {k: coef[k] for k in ("n1", "n2", "covariance", "thresholds", "mean_ec", "mean_ec_error",
                                                    "n_toys")}
        out["curve"] = [{"level": u, "global_p": ec.global_p(u, coef, null)[0], "error": ec.global_p(u, coef, null)[1]}
                        for u in inp["levels"]]
        item = ctx.check("global-p-range", p_ec, evidence=p_ec)
        if item.get("action") == "method-switched":
            used = "brute"
        else:
            chk = ec.toy_check(maxima.tolist(), coef, null, observed=u_obs)
            checks["toy_check"] = chk
            cal = {"method": "brute-force toy maxima", "n_toys": int(fields.shape[0]), "tolerance": chk.get("tolerance"),
                   "quantile": chk.get("toy_p"), "verdict": chk["verdict"], "outcome": chk["outcome"]}
            if chk["outcome"] == "fails":
                cal["method_switched_to"] = "brute"
            item = ctx.check("expansion-toy-check", chk["outcome"] == "holds", evidence=chk, calibration=cal)
            if item.get("action") == "method-switched":
                used = "brute"
            elif item.get("result") != "pass" and item.get("action") != "calibrated":
                out["checks"] = checks
                out["status"] = "incomplete"
                return _fill_result(out, "euler", {"global_p": min(1.0, max(p_ec, p_loc)), "global_p_error": s_ec}, p_loc,
                              reported=False)
            if used == "euler":
                out["checks"] = checks
                return _fill_result(out, "euler", {"global_p": min(1.0, max(p_ec, p_loc)), "global_p_error": s_ec,
                                             "global_p_unclipped": p_ec}, p_loc)
    out["checks"] = checks
    return _fill_result(out, "brute", brute, p_loc)


def _fill_result(out: dict, used: str, res: dict | None, p_loc, reported: bool = True) -> dict:
    """Fill the method, trials_method and global fields from the result used."""
    out["method"] = used
    out["trials_method"] = "euler-characteristic" if used == "euler" else "toys"
    if res is None or not reported:
        out.update(global_p=None, global_z=None, trials_factor=None)
        if res is not None:
            out["euler_not_reported"] = res
        return out
    p = res["global_p"]
    out["global_p"] = p
    if "global_p_error" in res:
        out["global_p_error"] = res["global_p_error"]
    if used == "brute" and p is None:
        out["global_p_upper_95"] = res["global_p_upper_95"]
    if p is not None and p_loc is not None and p < p_loc:
        out.setdefault("warnings", []).append("the toy estimate fell below the local p-value (Monte Carlo noise)")
    out["global_z"] = _z_of_p(p)
    out["trials_factor"] = None if p is None or not p_loc else p / p_loc
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Global significance of a 2D scan: the Vitells-Gross Euler-characteristic "
                                            "expansion (euler) or brute-force toys (brute) from background-only toy "
                                            "fields, with declared applicability.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in COMMANDS:
        g = sub.add_parser(name, help={"euler": "Euler-characteristic expansion (routes to brute where it does not "
                                                 "apply)", "brute": "fraction of toy maxima at or above the observed"}[name])
        g.add_argument("--input", required=True, help="JSON: local_null, observed_max or observed_field, toy_fields or "
                                                      "toy_fields_npy, thresholds, axes, levels")
        _plugin_import("applicability").add_argument(g)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        import numpy  # noqa: F401
    except ImportError:
        print(json.dumps({"status": "incomplete", "error": "NumPy is required"}))
        return 3
    ap = _plugin_import("applicability")
    ec = _plugin_import("euler_characteristic")
    try:
        try:
            options = ap.read_options(args.applicability, ValueError)
            ctx = ap.Context(ap.load(ENTRY, args.cmd), options, error=ValueError)
        except ap.DeclarationMissing as exc:
            print(json.dumps({"status": "incomplete", "error": str(exc)}))
            return 3
        path = Path(args.input)
        with open(path, encoding="utf-8") as fh:
            inp = load(json.load(fh), path.resolve().parent)
        out = ctx.finish(run(inp, args.cmd, ctx))
    except (OSError, ValueError, ec.EulerError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps({"tool": "look_elsewhere_2d", "command": args.cmd, **out}, indent=1))
    return {"ok": 0, "failed": 1, "refused": 1, "incomplete": 3}.get(out["status"], 1)


if __name__ == "__main__":
    sys.exit(main())

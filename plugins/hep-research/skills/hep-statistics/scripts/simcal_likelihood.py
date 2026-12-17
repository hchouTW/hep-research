#!/usr/bin/env python3
"""The joint likelihood (simulator calibration workflow, Part B section 2.1, 5.4; owner of the blocks, link
functions, nu and eta, the V_model principal components, the event-level bootstrap at theta_ref and the pass/fail
summaries of weighted MC; phase 2).

  simcal_likelihood.py layout   --contract FILE                  the blocks and the order of beta
  simcal_likelihood.py vmodel   --components FILE [--keep-all]   V_model principal components (conditions 1 and 2)
  simcal_likelihood.py binomial --moments FILE                   variance-matched n_eff, k_eff and the scope
  simcal_likelihood.py bootstrap-size --p P                      B >= max(500, 50 p)
Phase 3 (section 6.7, D28; the engine in core/simcal/map_term.py):
  simcal_likelihood.py map-term --input FILE   the map term U(theta) phi_map at theta: {mode: fixed | shared |
                       independent, U: [U_j], rows, n_link, surrogate (record), theta, theta_names?, fallback?}; U,
                       d U / d theta and U U^T; with fallback: true, the nearest design point's covariance (held fixed)
Phase 5 (section 5.4 "Inferred"; the engine in core/simcal/vmodel_infer.py):
  simcal_likelihood.py vmodel-infer --contract FILE --input FILE [--likelihood marginal|conditional]
                       f, ell of the components carrying `infer`, by the marginal likelihood over nu, as a separate
                       version (holdout only); input {names, residual, V, flat?, nuisance?, calibration_rows?} in link
                       space; the conditional likelihood of nu is rejected (f nu not identifiable)
Output: one JSON object; ok (exit 0), rejected (exit 2). The engine needs NumPy and SciPy. Phase 2 (section 17).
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

try:
    MISSING = None
    import numpy as np
    from core.simcal import io, linear, map_term as MT, vmodel_infer as VI
    from core.simulator_inference.engine import emulator, likelihood as L
except ImportError as _exc:                   # the engine needs NumPy and SciPy: a JSON message, exit 2
    MISSING = str(_exc)


def _missing(argv):
    a = argv if argv is not None else sys.argv[1:]
    if MISSING and "-h" not in a and "--help" not in a:
        print(json.dumps({"status": "rejected", "error": f"needs NumPy and SciPy ({MISSING})"}))
        return True
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    if _missing(argv):
        return 2
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("layout").add_argument("--contract", required=True)
    v = sub.add_parser("vmodel")
    v.add_argument("--components", required=True, help="JSON {R: matrix, calibration_rows: [...], V_G: matrix}")
    v.add_argument("--keep-all", action="store_true")
    sub.add_parser("binomial").add_argument("--moments", required=True)
    sub.add_parser("bootstrap-size").add_argument("--p", type=int, required=True)
    sub.add_parser("map-term").add_argument("--input", required=True)
    vi = sub.add_parser("vmodel-infer")
    vi.add_argument("--contract", required=True)
    vi.add_argument("--input", required=True)
    vi.add_argument("--likelihood", choices=("marginal", "conditional"), default="marginal")
    args = ap.parse_args(argv)

    def go():
        try:
            if args.cmd == "vmodel-infer":
                return vmodel_infer(args)
            if args.cmd == "map-term":
                return map_term(io.load_object(args.input, ("mode", "U", "rows", "n_link")))
            if args.cmd == "bootstrap-size":
                return {"status": "ok", "B_min": L.bootstrap_size(args.p)}
            if args.cmd == "layout":
                contract, _, _ = io.contract_and_plan(args.contract)
                obs = linear.calibration_observables(contract)
                th = [p["name"] for p in contract.get("parameters", []) if p["role"] == "theta"]
                ph = [p["name"] for p in contract.get("parameters", []) if p["role"] == "phi"
                      and p.get("mode", "profile") == "profile"]
                lay = L.build_layout(obs, th, ph, 0, 0)
                return {"status": "ok", "blocks": [{"name": b.name, "kind": b.kind, "link": b.link,
                                                    "rows": b.index.tolist()} for b in lay.blocks],
                        "beta": lay.sizes}
            if args.cmd == "vmodel":
                c = io.load(args.components)
                R = np.asarray(c["R"], float)
                VG = np.asarray(c["V_G"], float) if c.get("V_G") is not None else None
                rows = np.asarray(c.get("calibration_rows", list(range(R.shape[0]))))
                pc = L.principal_components(R, rows, None if VG is None else np.linalg.inv(VG), keep_all=args.keep_all)
                return io.jsonable({"status": "ok", **pc})
            m = io.load(args.moments)
            n, k = L.binomial_effective(m["W_P"], m["S_P"], m["W_F"], m["S_F"], m.get("V_PF", 0.0))
            out = {"status": "ok", "n_eff": n, "k_eff": k}
            if "T_P" in m:
                out["scope"] = L.binomial_scope(k / n, n, m["S_P"], m["S_F"], m["T_P"], m["T_F"])
            return out
        except (L.LikelihoodError, MT.MapTermError, emulator.EmulatorError, VI.VmodelInferError) as exc:
            return {"status": "rejected", "code": exc.code, "error": str(exc)}
    return io.run(lambda: io.jsonable(go()))


def vmodel_infer(args) -> dict:
    contract, _, _ = io.contract_and_plan(args.contract)
    x = io.load_object(args.input, ("names", "residual", "V"))
    try:
        rec = VI.infer(contract, list(x["names"]), x["residual"], x["V"], x.get("flat"), x.get("nuisance"),
                       likelihood=args.likelihood, calibration_rows=x.get("calibration_rows"))
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, VI.VmodelInferError):
            raise
        raise io.InputError(f"malformed input: {exc!r}") from None
    return {"status": "ok", "version": rec}


def map_term(x: dict) -> dict:
    try:
        U = [np.asarray(u, float) for u in x["U"]]
        sur = emulator.Surrogate.from_record(x["surrogate"]) if x.get("surrogate") is not None else None
        theta = {k: float(v) for k, v in (x.get("theta") or {}).items()}
        if x.get("fallback"):
            if sur is None:
                raise io.InputError("--input: the fallback needs the surrogate (its design points)")
            return {"status": "ok", **MT.fallback_covariance(U, sur, theta)}
        names = x.get("theta_names") or (sur.parameters if sur is not None else [])
        term = MT.MapTerm(U, x["rows"], int(x["n_link"]), x["mode"], surrogate=sur, theta_names=names)
        return {"status": "ok", **term.record(), "U": term.U(theta), "dU": dict(zip(names, term.derivatives(theta))),
                "covariance": term.covariance(theta)}
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, (MT.MapTermError, emulator.EmulatorError, io.InputError)):
            raise
        raise io.InputError(f"malformed input: {exc!r}") from None


if __name__ == "__main__":
    sys.exit(main())

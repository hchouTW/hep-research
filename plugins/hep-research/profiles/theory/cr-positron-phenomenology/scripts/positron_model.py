#!/usr/bin/env python3
"""Diffuse-plus-source parametrization of the cosmic-ray positron flux at the top of the atmosphere (closed form).

Phi(E) = (E^2 / Ehat^2) [C_d (Ehat / E1)^gamma_d + C_s (Ehat / E2)^gamma_s exp(-Ehat inv_E_s)],  Ehat = E + shift,
with E1 = 7.0 GeV and E2 = 60.0 GeV fixed [eplus:C01]. Parameters, in this order (the canonical names of the
cr-flux-fits plan, N13):

  0 C_d               diffuse normalization, m^-2 sr^-1 s^-1 GeV^-1 (the flux unit; E1, Ehat in GeV)
  1 gamma_d           diffuse index (negative for a falling spectrum)
  2 C_s               source normalization, m^-2 sr^-1 s^-1 GeV^-1
  3 gamma_s           source index
  4 ehat_shift_gev    the built-in energy shift (Ehat = E + shift), GeV: part of the parametrization, not a
                      modulation parameter of core/provider or propagation_fit.py (the model is top of atmosphere by
                      construction and is never modulated again, P17)
  5 inv_E_s_per_gev   1 / E_s, GeV^-1; 0 is allowed (no cutoff) and is the null of the cutoff test; a fit bounds it
                      at >= 0 (a negative value is the analytic continuation, a rising exponential, never a physical
                      result)

`predict(theta, edges)` is the plugin function for `covariance_fit.py fit --allow-plugin` (model "plugin",
n_params 6, a dataset with "bins"): the bin average (1 / (E_hi - E_lo)) int_{E_lo}^{E_hi} Phi(E) dE of every bin,
by Gauss-Legendre quadrature in ln E with NODES nodes per bin (the fit uses bin integrals, never a representative
abscissa such as E~ of the tables, P19). `flux(theta, e)` is the point value. NumPy only.

Usage (a quick look, no fit):  python3 positron_model.py --point 10 --theta C_d gamma_d C_s gamma_s shift inv_E_s
Exit 0 ok, 2 bad input. Output JSON with "status".
"""
from __future__ import annotations

import argparse
import json
import sys

sys.dont_write_bytecode = True

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]

E1_GEV = 7.0
E2_GEV = 60.0
NODES = 16
PARAMETERS = ("C_d", "gamma_d", "C_s", "gamma_s", "ehat_shift_gev", "inv_E_s_per_gev")
UNITS = ("m^-2 sr^-1 s^-1 GeV^-1", "1", "m^-2 sr^-1 s^-1 GeV^-1", "1", "GeV", "GeV^-1")


def flux(theta, e):
    """Phi(E) at energies e (GeV), m^-2 sr^-1 s^-1 GeV^-1."""
    c_d, g_d, c_s, g_s, shift, inv_es = (float(v) for v in theta)
    e = np.asarray(e, dtype=float)
    ehat = e + shift
    if np.any(ehat <= 0):
        raise ValueError("E + ehat_shift_gev must be positive at every energy")
    return (e / ehat) ** 2 * (c_d * (ehat / E1_GEV) ** g_d + c_s * (ehat / E2_GEV) ** g_s * np.exp(-ehat * inv_es))


def bin_average(theta, edges, nodes=NODES):
    """(1 / (hi - lo)) int_lo^hi Phi dE per row of edges ((n, 2), GeV), Gauss-Legendre in u = ln E."""
    edges = np.asarray(edges, dtype=float)
    if edges.ndim != 2 or edges.shape[1] != 2 or np.any(edges[:, 0] <= 0) or np.any(edges[:, 1] <= edges[:, 0]):
        raise ValueError("edges must be (n, 2) with 0 < low < high")
    t, w = np.polynomial.legendre.leggauss(int(nodes))
    lo, hi = np.log(edges[:, 0]), np.log(edges[:, 1])
    half = 0.5 * (hi - lo)
    u = 0.5 * (hi + lo)[:, None] + half[:, None] * t[None, :]
    e = np.exp(u)
    integral = half * np.sum(w[None, :] * flux(theta, e) * e, axis=1)
    return integral / (edges[:, 1] - edges[:, 0])


def predict(theta, edges):
    """Plugin entry for covariance_fit.py: bin averages on the dataset's (n, 2) bin edges."""
    return bin_average(theta, edges)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--point", type=float, nargs="+", help="energies in GeV")
    ap.add_argument("--bin", type=float, nargs=2, metavar=("LOW", "HIGH"), help="one bin in GeV")
    ap.add_argument("--theta", type=float, nargs=6, required=True, metavar="P", help=" ".join(PARAMETERS))
    a = ap.parse_args(argv)
    if np is None:
        print(json.dumps({"status": "missing-dependency", "error": "NumPy is required"}))
        return 3
    try:
        out = {"status": "ok", "parameters": dict(zip(PARAMETERS, a.theta)), "units": dict(zip(PARAMETERS, UNITS)),
               "flux_unit": UNITS[0]}
        if a.point:
            out["flux"] = flux(a.theta, a.point).tolist()
        if a.bin:
            out["bin_average"] = float(bin_average(a.theta, [a.bin])[0])
    except ValueError as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

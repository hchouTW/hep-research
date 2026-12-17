"""Synthetic samples for amplitude_and_angular.py (hep-statistics DOM-9): the generators of the tests and of the DOM-9
recovery study. SYNTHETIC. Every generator takes a numpy Generator and returns the tool's input document plus the true
parameter values.

amplitude: m in [0, 1], x = cos(theta) in [-1, 1]; components A_0 = BW(m; 0.40, 0.10) (S wave),
  A_1 = BW(m; 0.65, 0.12) x (P wave), A_2 = 1 (non-resonant), BW(m; m0, g) = 1 / (m0^2 - m^2 - i m0 g); data from
  |sum c_k A_k|^2 by accept-reject on the uniform (m, x) square, MC events uniform (phase space flat in (m, x), no
  efficiency).
decay: true time t ~ e^(-t/tau) [1 + f (C cos(dm t) - S sin(dm t))] for initial flavour f = +-1 (dgamma = 0), tag q = f
  with probability 1 - omega, -f with omega, untagged with probability 1 - eff_tag; per-event eta uniform on
  [0.10, 0.45], omega = p0 + p1 (eta - eta_ref); measured t = t_true + bias + N(0, sigma_t); kept with the histogram
  acceptance of the measured time; range [lo, hi].
moments: (c = cos(theta), phi) from f = (1 / 4 pi) [1 + a1 P1(c) + a2 P2(c) + b2 cos(2 phi) + s2 sin(2 phi) +
  q P1(c) cos(2 phi)] by accept-reject, kept with efficiency 1 - 0.3 c^2 and weighted 1 / efficiency (known weights).
tagging: flavour f = +1 with probability (1 + A) / 2, tags as for decay.
"""
from __future__ import annotations

import math

import numpy as np

AMP_TRUTH = {"re_P": 1.2, "im_P": 1.0, "re_NR": -3.0, "im_NR": 4.0}
DECAY_TRUTH = {"tau": 1.52, "dm": 0.51, "S": 0.70, "C": 0.0, "dgamma": 0.0, "A_dg": 0.0}
CAL_TRUTH = {"p0": 0.30, "p1": 0.90, "eta_ref": 0.30}
HIST_ACC = {"kind": "histogram", "edges": [0.2, 0.4, 0.7, 1.0, 2.0, 15.0], "values": [0.35, 0.65, 0.85, 0.97, 1.0]}
MOM_TRUTH = {"a1": 0.30, "a2": -0.40, "b2": 0.25, "s2": -0.15, "q": 0.20}


def breit_wigner(m, m0, g):
    return 1.0 / (m0 * m0 - m * m - 1j * m0 * g)


def amplitudes(m, x):
    return np.column_stack([breit_wigner(m, 0.40, 0.10), breit_wigner(m, 0.65, 0.12) * x, np.ones_like(m) + 0j])


def amplitude_sample(rng, n_data: int, n_mc: int, truth=AMP_TRUTH):
    c = np.array([1.0, truth["re_P"] + 1j * truth["im_P"], truth["re_NR"] + 1j * truth["im_NR"]])
    gm, gx = np.meshgrid(np.linspace(0, 1, 401), np.linspace(-1, 1, 41))
    fmax = 1.2 * float(np.max(np.abs(amplitudes(gm.ravel(), gx.ravel()) @ c) ** 2))
    out_m, out_x = [], []
    while sum(len(a) for a in out_m) < n_data:
        m, x = rng.random(4 * n_data), 2 * rng.random(4 * n_data) - 1
        keep = rng.random(m.size) * fmax < np.abs(amplitudes(m, x) @ c) ** 2
        out_m.append(m[keep])
        out_x.append(x[keep])
    m, x = np.concatenate(out_m)[:n_data], np.concatenate(out_x)[:n_data]
    A = amplitudes(m, x)
    B = amplitudes(rng.random(n_mc), 2 * rng.random(n_mc) - 1)
    doc = {"components": ["S", "P", "NR"], "data": {"re": A.real.tolist(), "im": A.imag.tolist()},
           "mc": {"re": B.real.tolist(), "im": B.imag.tolist()},
           "start": {"P": [truth["re_P"], truth["im_P"]], "NR": [truth["re_NR"], truth["im_NR"]]}}
    return doc, dict(truth)


def _mistags(rng, n, cal):
    eta = 0.10 + 0.35 * rng.random(n)
    return eta, cal["p0"] + cal["p1"] * (eta - cal["eta_ref"])


def decay_sample(rng, n: int, *, sigma_t=0.05, bias=0.0, eff_tag=0.8, truth=DECAY_TRUTH, cal=CAL_TRUTH,
                 acceptance=HIST_ACC, lo=0.2, hi=15.0):
    edges, vals = np.array(acceptance["edges"]), np.array(acceptance["values"])
    ts, qs, etas = [], [], []
    have = 0
    while have < n:
        k = 3 * n
        f = np.where(rng.random(k) < 0.5, 1.0, -1.0)
        t = rng.exponential(truth["tau"], k)
        amp = math.hypot(truth["C"], truth["S"])
        keep = rng.random(k) * (1 + amp) < 1 + f * (truth["C"] * np.cos(truth["dm"] * t) - truth["S"] * np.sin(truth["dm"] * t))
        f, t = f[keep], t[keep]
        eta, om = _mistags(rng, t.size, cal)
        q = np.where(rng.random(t.size) < om, -f, f)
        q = np.where(rng.random(t.size) < eff_tag, q, 0.0)
        tm = t + bias + sigma_t * rng.standard_normal(t.size)
        inside = (tm >= lo) & (tm <= hi)
        idx = np.clip(np.searchsorted(edges, tm, side="right") - 1, 0, vals.size - 1)
        acc = np.where((tm >= edges[0]) & (tm < edges[-1]), vals[idx], 0.0)
        keep = inside & (rng.random(tm.size) < acc)
        ts.append(tm[keep])
        qs.append(q[keep])
        etas.append(eta[keep])
        have += int(keep.sum())
    t, q, eta = (np.concatenate(a)[:n] for a in (ts, qs, etas))
    doc = {"t": t.tolist(), "tag": q.tolist(), "eta": eta.tolist(), "range": [lo, hi],
           "physics": {k: truth[k] for k in ("tau", "dm", "S", "C", "dgamma", "A_dg")}, "free": ["S", "C"],
           "resolution": {"sigma_t": sigma_t, "bias": bias}, "acceptance": dict(acceptance),
           "calibration": {"p0": cal["p0"], "p1": cal["p1"], "eta_ref": cal["eta_ref"],
                           "covariance": [[0.0, 0.0], [0.0, 0.0]]}}
    return doc, dict(truth)


def moments_density(c, phi, t=MOM_TRUTH):
    p1, p2 = c, 0.5 * (3 * c * c - 1)
    return (1 + t["a1"] * p1 + t["a2"] * p2 + t["b2"] * np.cos(2 * phi) + t["s2"] * np.sin(2 * phi)
            + t["q"] * p1 * np.cos(2 * phi)) / (4 * math.pi)


def moments_sample(rng, n: int, truth=MOM_TRUTH):
    """Events with acceptance 1 - 0.3 c^2 and weights 1 / acceptance. True coefficients (f = 1/(4 pi) + sum c_j g_j):
    P1: a1 / (4 pi), P2: a2 / (4 pi), cos 2phi: b2 / (4 pi), sin 2phi: s2 / (4 pi), P1 cos 2phi: q / (4 pi)."""
    fmax = 1.2 * (1 + sum(abs(v) for v in truth.values())) / (4 * math.pi)
    cs, ps = [], []
    have = 0
    while have < n:
        c, phi = 2 * rng.random(4 * n) - 1, math.pi * (2 * rng.random(4 * n) - 1)
        keep = rng.random(c.size) * fmax < moments_density(c, phi, truth)
        c, phi = c[keep], phi[keep]
        keep = rng.random(c.size) < 1 - 0.3 * c * c
        cs.append(c[keep])
        ps.append(phi[keep])
        have += int(keep.sum())
    c, phi = np.concatenate(cs)[:n], np.concatenate(ps)[:n]
    doc = {"variables": {"c": {"kind": "cos", "values": c.tolist()}, "phi": {"kind": "angle", "values": phi.tolist()}},
           "basis": [{"c": {"legendre": 1}}, {"c": {"legendre": 2}}, {"phi": {"cos": 2}}, {"phi": {"sin": 2}},
                     {"c": {"legendre": 1}, "phi": {"cos": 2}}],
           "weights": {"kind": "known", "values": (1.0 / (1 - 0.3 * c * c)).tolist()}}
    coef = {"c(legendre:1)": truth["a1"], "c(legendre:2)": truth["a2"], "phi(cos:2)": truth["b2"],
            "phi(sin:2)": truth["s2"], "c(legendre:1) * phi(cos:2)": truth["q"]}
    return doc, {k: v / (4 * math.pi) for k, v in coef.items()}


def tagging_sample(rng, n: int, asym=0.2, eff_tag=0.75, cal=CAL_TRUTH):
    f = np.where(rng.random(n) < 0.5 * (1 + asym), 1.0, -1.0)
    eta, om = _mistags(rng, n, cal)
    q = np.where(rng.random(n) < om, -f, f)
    q = np.where(rng.random(n) < eff_tag, q, 0.0)
    doc = {"tag": q.tolist(), "eta": eta.tolist(), "asymmetry": True,
           "calibration": {"p0": cal["p0"], "p1": cal["p1"], "eta_ref": cal["eta_ref"],
                           "covariance": [[0.0, 0.0], [0.0, 0.0]]}}
    return doc, {"A": asym}

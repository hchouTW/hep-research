#!/usr/bin/env python3
"""Published antiproton production cross-section sets of theory:cr-secondary-antiprotons (cr-flux-fits P1, rule P21).

Two sets from different publications, each covering the channels pp, pHe, Hep and HeHe with antineutrons and hyperons:
  winkler2017        models/xs-winkler2017.json: the tables of arXiv:1701.04866's ancillary files (Setup 1 of
                     Heisig et al. 2020), read in place from a local folder whose files must match the recorded sha256
  korsmeier2018-IIB  models/xs-korsmeier2018-IIB.json: Param. II-B of arXiv:1802.03030 in closed form
Each set lists its parameter uncertainties as nuisances (nuisances()), and has an external benchmark whose tolerance
was committed before it was run (benchmarks/published-xs-*.json):
  winkler2017        the paper's printed pp formulas against its own pp table
  korsmeier2018-IIB  the closed form against USINE V3.5's independent tabulation of the same parametrization
                     (XS_ANTINUC/dSdEProd_pbar_1Hto30Si+HHe_Boudaud19.dat, read in place, never copied), and, a
                     second entry, against the authors' own Supplemental Material table
                     (supplementary__XS_table_Param_II_B.dat of PRD 97 103019, read from a local copy, never shipped);
                     a third entry reads that table's columns by their header labels (crpb:C19), the second
                     having read the (Z,A) = (1,2) and (6,12) columns (its record is kept as it stands);
                     a fourth entry (korsmeier2018-IIB-authors-linear-R) runs the model as it ships, with the
                     authors' linear R exponent (crpb:C20); the earlier three evaluate the printed exponent

Kinematics (crpb:C06): projectile nucleon of kinetic energy T' per nucleon on a nucleon at rest; s = 2 m_p (E' + m_p);
x_R = E*/E*_max with E*_max = (s - 8 m_p^2)/(2 sqrt(s)); x_F = 2 p*_L / sqrt(s);
dsigma/dT = 2 pi p int_{cos theta_max}^1 E d3sigma/dp3 dcos(theta) (the integral of scripts/published_benchmark.py),
evaluated on a fixed log grid in u = 1 - cos(theta) (vectorized). Source term (crpb:C01):
q(T) = sum_ij 4 pi n_j int dT' Phi_i(T') dsigma_ij/dT(T', T), Phi_i per GeV/n.

Usage:
  python3 published_sets.py nuisances --set winkler2017|korsmeier2018-IIB
  python3 published_sets.py benchmark --set winkler2017 --tables DIR [--out R.json]
  python3 published_sets.py benchmark --set korsmeier2018-IIB --usine-data DIR [--out R.json]
  python3 published_sets.py benchmark --set korsmeier2018-IIB --authors-table FILE [--authors-entry KEY]
                                       [--out R.json]
  python3 published_sets.py source-term --set S [--tables DIR] --energies 1,10,100 [--out R.json]
Exit codes: 0 ok (benchmark: the pass rule holds), 1 a benchmark fails its rule, 2 bad input or a file whose sha256
differs, 3 numpy missing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROFILE = HERE.parent
sys.dont_write_bytecode = True  # no __pycache__ in the plugin from the sibling import below
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from published_benchmark import M_P_GEV as M_P  # noqa: E402  GeV, CODATA 2018, pinned there (crpb:C06)
MB_CM2 = 1e-27
SETS = {"winkler2017": "models/xs-winkler2017.json", "korsmeier2018-IIB": "models/xs-korsmeier2018-IIB.json"}
RESULTS = "benchmarks/published-xs-results.json"
BENCHMARKS = {"winkler2017": "benchmarks/published-xs-winkler2017.json",
              "korsmeier2018-IIB": "benchmarks/published-xs-korsmeier2018-IIB.json",
              "korsmeier2018-IIB-authors": "benchmarks/published-xs-korsmeier2018-IIB-authors.json",
              "korsmeier2018-IIB-authors-header-columns":
                  "benchmarks/published-xs-korsmeier2018-IIB-authors-header-columns.json",
              "korsmeier2018-IIB-authors-linear-R": "benchmarks/published-xs-korsmeier2018-IIB-authors-linear-R.json"}
CHANNELS = {"pp": ((1, 1), (1, 1)), "pHe": ((1, 1), (4, 2)), "Hep": ((4, 2), (1, 1)), "HeHe": ((4, 2), (4, 2))}
USINE_TABLE = "XS_ANTINUC/dSdEProd_pbar_1Hto30Si+HHe_Boudaud19.dat"
# Entry korsmeier2018-IIB-authors (8165298f5) only, kept so its record reproduces: these are the authors' full-row
# column indices (crpb:C19), but read_k18_authors_table's 'values' starts after the two energy columns, so they select
# (Z,A) = (1,2) on p, He for pp, pHe and (6,12) on p, He for Hep, HeHe. The later entry selects by header label.
AUTHORS_COLUMNS = {"pp": 2, "pHe": 3, "Hep": 8, "HeHe": 9}
AUTHORS_COLUMN_LABELS = {"pp": "Z= 1, A= 1 (ISM p )", "pHe": "Z= 1, A= 1 (ISM He)", "Hep": "Z= 2, A= 4 (ISM p )",
                         "HeHe": "Z= 2, A= 4 (ISM He)"}
# The entries committed before the model took the authors' linear R exponent (47fa022a8, 8165298f5, 454605612)
# evaluate the printed reading, so their records reproduce unchanged.
R_PRINTED = {"R_linear": False}
AUTHORS_LINEAR_R = "korsmeier2018-IIB-authors-linear-R"
AUTHORS_ENTRIES = ("korsmeier2018-IIB-authors", "korsmeier2018-IIB-authors-header-columns", AUTHORS_LINEAR_R)
AUTHORS_LABEL = re.compile(r"Z=\s*\d+,\s*A=\s*\d+\s*\(ISM (?:p |He)\)")
M2_PER_MB = 1e-31
N_U = 400  # nodes of the angular grid


class SetError(ValueError):
    """Bad input: an unknown set, a missing table or a table whose sha256 differs."""


def load(rel: str) -> dict:
    return json.loads((PROFILE / rel).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ---------------------------------------------------------------- invariant cross sections (mb GeV^-2)
def _winkler_shape(np, s, x_r, m_t, c5, c6, c7, c8, r):
    """sigma_in-free part of the Winkler form: R c5 (1 - x_R)^c6 [1 + X (m_T - m_p)]^(-1/(X c7))."""
    rs = np.sqrt(s)
    x = c8 * np.log(rs / (4.0 * M_P)) ** 2
    d = m_t - M_P
    with np.errstate(divide="ignore", invalid="ignore"):
        expo = np.where(x * d > 1e-12, -np.log1p(x * d) / np.where(x > 0, x * c7, 1.0), -d / c7)
    return r * c5 * np.clip(1.0 - x_r, 0.0, None) ** c6 * np.exp(expo)


def _low_r(np, s, x_r, e_max, a, b, squared: bool):
    rs = np.sqrt(s)
    x_min = M_P / e_max
    gap = 10.0 - rs
    gap = np.where(rs < 10.0, gap, 0.0)  # R = 1 at and above sqrt(s) = 10 GeV
    lin = gap ** 2 if squared else gap
    return (1.0 + a * gap ** 5) * np.exp(b * lin * (x_r - x_min) ** 2)


def sigma_in_mb(np, s, c):
    lr = np.log(np.sqrt(s))
    return c[0] + c[1] * lr + c[2] * lr ** 2


def delta_is(np, s, c1, c2, c3):
    return c1 / (1.0 + (s / c2) ** c3)


def delta_lambda(np, s, b, c1, c2, c3, c4):
    return b * (c1 + c2 / (1.0 + (c3 / s) ** c4))


def f_pro(np, x_f, table):
    return np.interp(x_f, table["x_F"], table["value"], left=0.0, right=1.0)


def invariant_w17(xs: dict, overrides: dict | None = None):
    """E d3sigma/dp3 (mb GeV^-2) of all antiprotons in pp, from the printed formulas of the Winkler 2017 set."""
    import numpy as np
    c = dict(xs["analytic_pp"]["c"], **(overrides or {}))

    def inv(s, x_r, p_t, x_f, e_max):
        m_t = np.sqrt(p_t ** 2 + M_P ** 2)
        r = _low_r(np, s, x_r, e_max, c["c9"], c["c10"], squared=False)
        f0 = sigma_in_mb(np, s, (c["c11_mb"], c["c12_mb"], c["c13_mb"])) * _winkler_shape(
            np, s, x_r, m_t, c["c5_mb_gev2_per_mb"], c["c6"], c["c7_gev"], c["c8_per_gev"], r)
        gal = 2.0 + delta_is(np, s, c["c14"], c["c15_gev2"], c["c16"]) + 2.0 * delta_lambda(
            np, s, 0.81, c["c1"], c["c2"], c["c3_gev2"], c["c4"])
        return f0 * gal
    return inv


def invariant_k18(xs: dict, channel: str, overrides: dict | None = None):
    """E d3sigma/dp3 (mb GeV^-2) of all antiprotons in one channel of Param. II-B (models/xs-korsmeier2018-IIB.json),
    or with overrides (the benchmark's header values; keys C1-C6, D1, D2, c1_IS..., or 'Delta_IS_constant'; 'R_linear'
    true takes the R exponent with (10 - sqrt(s)) as in Winkler 2017, false with (10 - sqrt(s))^2 as printed in
    eqn::param_Winkler_III; without it the model file's pp.R_exponent decides, 1 since cr-flux-fits P1 dispatch 5, as
    in the authors' code, crpb:C20)."""
    import numpy as np
    o = overrides or {}
    cc = dict(xs["pp"]["C"], **{k: v for k, v in o.items() if k.startswith("C")})
    dd = dict(xs["nuclear"]["D"], **{k: v for k, v in o.items() if k in ("D1", "D2")})
    g = dict(xs["galaxy_factor"]["values"], **{k: v for k, v in o.items() if k in xs["galaxy_factor"]["values"]})
    (a1, z1), (a2, z2) = CHANNELS[channel]
    table = xs["nuclear"]["F_pro"]
    if "R_linear" in o:
        squared = not o["R_linear"]
    elif xs["pp"].get("R_exponent") in (1, 2):
        squared = xs["pp"]["R_exponent"] == 2
    else:
        raise SetError("models/xs-korsmeier2018-IIB.json: pp.R_exponent must be 1 or 2")

    def inv(s, x_r, p_t, x_f, e_max):
        m_t = np.sqrt(p_t ** 2 + M_P ** 2)
        r = _low_r(np, s, x_r, e_max, cc["C5"], cc["C6"], squared=squared)
        f0 = sigma_in_mb(np, s, (30.9, -1.74, 0.71)) * _winkler_shape(np, s, x_r, m_t, cc["C1"], cc["C2"], cc["C3"],
                                                                       cc["C4"], r)
        d_is = (np.full_like(s, o["Delta_IS_constant"]) if "Delta_IS_constant" in o
                else delta_is(np, s, g["c1_IS"], g["c2_IS_gev2"], g["c3_IS"]))
        d_l = delta_lambda(np, s, g["b_L"], g["c1_L"], g["c2_L"], g["c3_L_gev2"], g["c4_L"])
        fp = f_pro(np, x_f, table)
        nuc = (a1 * a2) ** dd["D1"] * (a1 ** dd["D2"] * (1.0 + (a1 - z1) / a1 * d_is) * fp
                                       + a2 ** dd["D2"] * (1.0 + (a2 - z2) / a2 * d_is) * (1.0 - fp))
        return f0 * nuc * (2.0 + d_is + 2.0 * d_l)
    return inv


# ---------------------------------------------------------------- dsigma/dT
def dsigma_dt(inv, t_p, t):
    """dsigma/dT (mb/GeV) for projectile kinetic energies per nucleon t_p (array) at antiproton kinetic energy t."""
    import numpy as np
    t_p = np.atleast_1d(np.asarray(t_p, dtype=float))
    e_p = t_p + M_P
    e_b = t + M_P
    s = 2.0 * M_P * (e_p + M_P)
    rs = np.sqrt(s)
    e_max = (s - 8.0 * M_P ** 2) / (2.0 * rs)
    p_p = np.sqrt(np.maximum(e_p ** 2 - M_P ** 2, 0.0))
    p_b = math.sqrt(e_b ** 2 - M_P ** 2)
    with np.errstate(divide="ignore", invalid="ignore"):
        c_max = (e_b * (e_p + M_P) - M_P * (e_p - 3.0 * M_P)) / (p_b * p_p)
    ok = (e_max > M_P) & (c_max < 1.0)
    out = np.zeros_like(t_p)
    if not ok.any():
        return out
    u_max = 1.0 - np.maximum(c_max[ok], -1.0)
    lu = np.linspace(-12.0 * math.log(10.0), 0.0, N_U)  # u = u_max * 10^(-12 ... 0)
    u = u_max[:, None] * np.exp(lu)[None, :]
    cos_t = 1.0 - u
    v = (p_p[ok] / (e_p[ok] + M_P))[:, None]
    gam = ((e_p[ok] + M_P) / rs[ok])[:, None]
    e_star = gam * (e_b - v * p_b * cos_t)
    pl_star = gam * (p_b * cos_t - v * e_b)
    x_r = e_star / e_max[ok][:, None]
    x_f = 2.0 * pl_star / rs[ok][:, None]
    p_t = p_b * np.sqrt(np.clip(u * (2.0 - u), 0.0, None))
    ss = np.broadcast_to(s[ok][:, None], u.shape)
    em = np.broadcast_to(e_max[ok][:, None], u.shape)
    val = np.where((x_r >= 0.0) & (x_r < 1.0), inv(ss, x_r, p_t, x_f, em), 0.0) * u  # d u = u d ln u
    out[ok] = 2.0 * math.pi * p_b * np.trapezoid(val, lu, axis=1)
    return out


# ---------------------------------------------------------------- tables
def read_w17_tables(directory: Path, xs: dict) -> dict:
    """channel -> (T' nodes, T nodes, dsigma/dT matrix [T', T]) from the ancillary files; sha256 checked."""
    import numpy as np
    out = {}
    for ch, info in xs["tables"]["files"].items():
        path = Path(directory) / info["name"]
        if not path.is_file():
            raise SetError(f"{info['name']} not found in {directory} (ancillary files of arXiv:1701.04866)")
        if sha256(path) != info["sha256"]:
            raise SetError(f"{info['name']}: sha256 differs from the recorded {info['sha256']}")
        table_rows = np.loadtxt(path, comments="#")
        tp, t = np.unique(table_rows[:, 0]), np.unique(table_rows[:, 1])
        if len(tp) * len(t) != len(table_rows):
            raise SetError(f"{info['name']}: not a full grid")
        out[ch] = (tp, t, table_rows[:, 2].reshape(len(tp), len(t)))
    return out


def read_usine_table(path: Path) -> dict:
    """USINE production table -> {'proj': nodes, 'frag': nodes, 'header': {...}, 'blocks': {reaction: [nproj, nfrag,
    ntargets]}}; the loop order is read from the file and checked against the kinematic zeros."""
    import numpy as np
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    header, body = {}, []
    for ln in lines:
        if ln.startswith("#"):
            if "=" in ln:
                k, _, v = ln[1:].partition("=")
                try:
                    header[k.strip()] = float(v)
                except ValueError:
                    pass
        elif ln.strip():
            body.append(ln.strip())
    targets = body[0].split()[2].split(",")
    pmin, pmax, npr = (float(x) for x in body[1].split())
    fmin, fmax, nfr = (float(x) for x in body[2].split())
    order = int(body[3])
    npr, nfr = int(npr), int(nfr)
    blocks, i = {}, 4
    while i < len(body):
        name = body[i]
        vals = np.array([[float(x) for x in r.split()] for r in body[i + 1:i + 1 + npr * nfr]])
        if order == 1:
            arr = vals.reshape(nfr, npr, len(targets)).transpose(1, 0, 2)
        else:
            arr = vals.reshape(npr, nfr, len(targets))
        blocks[name] = arr
        i += 1 + npr * nfr
    proj = np.geomspace(pmin, pmax, npr)
    frag = np.geomspace(fmin, fmax, nfr)
    pp = blocks.get("1H -> 1H-bar")
    if pp is not None:  # a fragment above the projectile energy cannot be produced
        bad = sum(pp[a, b, 0] > 0 for a in range(npr) for b in range(nfr) if frag[b] > proj[a])
        if bad:
            raise SetError(f"{Path(path).name}: loop order {order} gives {bad} nonzero entries with T > T'")
    return {"proj": proj, "frag": frag, "targets": targets, "header": header, "blocks": blocks, "order": order}


# ---------------------------------------------------------------- nuisances
def nuisances(set_id: str) -> list[dict]:
    """The set's parameter uncertainties as nuisance parameters (P1-5): name, kind, central, sigma; eigenmode entries
    expanded to their count."""
    if set_id not in SETS:
        raise SetError(f"unknown set {set_id!r}: one of {sorted(SETS)}")
    xs = load(SETS[set_id])
    out = []
    for n in xs["nuisances"]:
        if "<k>" in n["name"]:
            count = n.get("count", 57)
            out += [dict(n, name=n["name"].replace("<k>", str(k + 1)), mode=k + 1) for k in range(count)]
        else:
            out.append(dict(n))
    return out


def eigenmodes(cov):
    """(sqrt(lambda_k) v_k) columns of a covariance, largest first."""
    import numpy as np
    w, v = np.linalg.eigh(np.asarray(cov, dtype=float))
    order = np.argsort(w)[::-1]
    return v[:, order] * np.sqrt(np.clip(w[order], 0.0, None))


def k18_parameter_shift(xs: dict, theta: dict) -> dict:
    """Parameter values of Param. II-B at nuisance values theta (names of nuisances('korsmeier2018-IIB'))."""
    import numpy as np
    names = ["C1", "C2", "C3", "C5", "C6"]
    sig = np.array([xs["pp"]["C_sigma"][k] for k in names])
    cov = np.outer(sig, sig) * np.array(xs["pp"]["correlation_C1_C2_C3_C5_C6"])
    modes = eigenmodes(cov)
    t = np.array([theta.get(f"xs_pbar_k18_pp_mode_{k + 1}", 0.0) for k in range(5)])
    out = {k: xs["pp"]["C"][k] + float(modes[i] @ t) for i, k in enumerate(names)}
    dsig = np.array([xs["nuclear"]["D_sigma"][k] for k in ("D1", "D2")])
    dmodes = eigenmodes(np.outer(dsig, dsig) * np.array(xs["nuclear"]["correlation_D1_D2"]))
    td = np.array([theta.get(f"xs_pbar_k18_pa_mode_{k + 1}", 0.0) for k in range(2)])
    out.update({k: xs["nuclear"]["D"][k] + float(dmodes[i] @ td) for i, k in enumerate(("D1", "D2"))})
    g = xs["galaxy_factor"]["values"]
    for name, key in (("xs_pbar_k18_c1_is", "c1_IS"), ("xs_pbar_k18_hyperon_br", "b_L"),
                      ("xs_pbar_k18_c1_lambda", "c1_L"), ("xs_pbar_k18_c2_lambda", "c2_L")):
        sigma = next(n["sigma"] for n in xs["nuisances"] if n["name"] == name)
        out[key] = g[key] + sigma * theta.get(name, 0.0)
    return out


# ---------------------------------------------------------------- benchmarks
def benchmark_w17(tables_dir: Path) -> dict:
    import numpy as np
    xs, bench = load(SETS["winkler2017"]), load(BENCHMARKS["winkler2017"])
    tp, t, tab = read_w17_tables(tables_dir, xs)["pp"]
    inv = invariant_w17(xs)
    rows = []
    for i in range(0, len(tp), 5):
        if not 7.0 <= tp[i] <= 1e5:
            continue
        row_max = tab[i].max()
        for j in range(0, len(t), 10):
            ref = tab[i, j]
            if row_max <= 0 or ref < 1e-3 * row_max:
                continue
            val = float(dsigma_dt(inv, [tp[i]], float(t[j]))[0])
            rs = math.sqrt(2.0 * M_P * (tp[i] + 2.0 * M_P))
            rows.append({"T_proj_gev": float(tp[i]), "T_pbar_gev": float(t[j]), "sqrt_s_gev": rs, "table": float(ref),
                         "computed": val, "rel_dev": val / ref - 1.0})
    return _verdict("winkler2017", bench, rows, {"tables_sha256": {k: v["sha256"] for k, v in
                                                                  xs["tables"]["files"].items()}})


def k18_header_overrides(header: dict) -> dict:
    return {"C1": header["C1"], "C2": header["C2"], "C3": header["C3"], "C4": header["C4"], "C5": header["C5"],
            "C6": header["C6"], "D1": header["D1"], "D2": header["D2"], "Delta_IS_constant": header["C1_IS"],
            "b_L": header["C0_lambda"], "c1_L": header["C1_lambda"], "c2_L": header["C2_lambda"],
            "c3_L_gev2": header["sqrt_C3_lambda"] ** 2, "c4_L": header["C4_lambda"]}


def benchmark_k18(usine_data: Path) -> dict:
    xs, bench = load(SETS["korsmeier2018-IIB"]), load(BENCHMARKS["korsmeier2018-IIB"])
    path = Path(usine_data) / USINE_TABLE
    if not path.is_file():
        raise SetError(f"{USINE_TABLE} not found under {usine_data} (USINE's inputs folder, HEP_USINE_DATA)")
    tab = read_usine_table(path)
    over = k18_header_overrides(tab["header"])
    plan = {"1H on H": ("1H -> 1H-bar", 0, "pp"), "1H on He": ("1H -> 1H-bar", 1, "pHe"),
            "4He on H": ("4He -> 1H-bar", 0, "Hep"), "4He on He": ("4He -> 1H-bar", 1, "HeHe")}
    rows = []
    for label, (block, col, ch) in plan.items():
        arr = tab["blocks"][block][:, :, col]
        inv = invariant_k18(xs, ch, {**over, **R_PRINTED})
        for i in range(0, len(tab["proj"]), 10):
            e = tab["proj"][i]
            if not 10.0 <= e <= 1e5:
                continue
            row_max = arr[i].max()
            for j in range(0, len(tab["frag"]), 10):
                ref = arr[i, j]
                if row_max <= 0 or ref < 1e-3 * row_max:
                    continue
                val = float(dsigma_dt(inv, [e], float(tab["frag"][j]))[0])
                rows.append({"channel": label, "T_proj_gev_per_n": float(e), "T_pbar_gev": float(tab["frag"][j]),
                             "table": float(ref), "computed": val, "rel_dev": val / ref - 1.0})
    return _verdict("korsmeier2018-IIB", bench, rows, {"table": USINE_TABLE, "table_sha256": sha256(path),
                                                       "header_parameters": over, "loop_order": tab["order"]})


def read_k18_authors_table(path: Path, sha: str | None = None) -> dict:
    """The authors' Param. II-B table -> {'proj': nodes, 'frag': nodes, 'values': [nproj, nfrag, ncol] in m^2/GeV,
    'labels': the header's label of each 'values' column, or None without that header line}; the antiproton energy
    runs fastest; sha, when given, must equal the file's sha256."""
    import numpy as np
    path = Path(path)
    if not path.is_file():
        raise SetError(f"{path} not found (the Supplemental Material table supplementary__XS_table_Param_II_B.dat)")
    if sha and sha256(path) != sha:
        raise SetError(f"{path.name}: sha256 differs from the recorded {sha}")
    text = path.read_text(encoding="utf-8", errors="replace")
    if "Param. II-B" not in text or "m^2/GeV" not in text:
        raise SetError(f"{path.name}: header does not name Param. II-B and m^2/GeV")
    rows = np.array([[float(x) for x in ln.split()] for ln in text.splitlines()
                     if ln.strip() and not ln.startswith("#")])
    proj = np.unique(rows[:, 0])
    frag = np.unique(rows[:, 1])
    if len(proj) * len(frag) != len(rows):
        raise SetError(f"{path.name}: {len(rows)} rows are not a {len(proj)} x {len(frag)} grid")
    vals = rows[:, 2:].reshape(len(proj), len(frag), rows.shape[1] - 2)
    if not (np.allclose(rows[:, 0].reshape(len(proj), len(frag)), proj[:, None])
            and np.allclose(rows[:, 1].reshape(len(proj), len(frag)), frag[None, :])):
        raise SetError(f"{path.name}: rows are not ordered with the antiproton energy fastest")
    labels = None
    for ln in text.splitlines():
        if ln.startswith("#") and "T_{proj}" in ln and "T_{pbar}" in ln:
            labels = [_authors_label(m) for m in AUTHORS_LABEL.findall(ln)]
            if len(labels) != vals.shape[2]:
                raise SetError(f"{path.name}: header labels {len(labels)} columns, the rows have {vals.shape[2]}")
            break
    return {"proj": proj, "frag": frag, "values": vals, "labels": labels}


def _authors_label(raw: str) -> str:
    """A header label in the table's own spacing, e.g. 'Z= 1, A=12 (ISM p )'."""
    z, a, ism = re.match(r"Z=\s*(\d+),\s*A=\s*(\d+)\s*\(ISM (p|He)", raw).groups()
    return f"Z={int(z):2d}, A={int(a):2d} (ISM {ism:<2})"


def authors_columns_by_label(tab: dict) -> dict:
    """Index into tab['values'] of each channel's column, found by its header label (crpb:C19)."""
    labels = tab.get("labels")
    if not labels:
        raise SetError("the table has no column-label header line ('#  T_{proj}/n [GeV]  T_{pbar} [GeV] ...')")
    out = {}
    for ch, lab in AUTHORS_COLUMN_LABELS.items():
        if labels.count(lab) != 1:
            raise SetError(f"header label {lab!r} for {ch} found {labels.count(lab)} times, expected once")
        out[ch] = labels.index(lab)
    return out


def benchmark_k18_authors(table_path: Path, key: str = "korsmeier2018-IIB-authors") -> dict:
    """Closed form with the printed parameters against the authors' own table: entry korsmeier2018-IIB-authors (the
    second K18 entry, columns AUTHORS_COLUMNS as recorded), korsmeier2018-IIB-authors-header-columns (the third,
    columns by header label; both with the printed R exponent) or korsmeier2018-IIB-authors-linear-R (the fourth,
    columns by header label, the model file as it ships, i.e. the authors' linear R exponent, crpb:C20). The
    attribution envelope spans the printed and the linear reading in every entry."""
    if key not in AUTHORS_ENTRIES:
        raise SetError(f"unknown authors-table benchmark entry {key!r}")
    xs, bench = load(SETS["korsmeier2018-IIB"]), load(BENCHMARKS[key])
    tab = read_k18_authors_table(table_path, bench["reference"]["sha256"])
    columns = AUTHORS_COLUMNS if key == "korsmeier2018-IIB-authors" else authors_columns_by_label(tab)
    rows = []
    for ch, col in columns.items():
        arr = tab["values"][:, :, col]
        inv_printed, inv_lin = invariant_k18(xs, ch, R_PRINTED), invariant_k18(xs, ch, {"R_linear": True})
        inv = invariant_k18(xs, ch) if key == AUTHORS_LINEAR_R else inv_printed
        for i in range(0, len(tab["proj"]), 10):
            e = float(tab["proj"][i])
            if not 10.0 <= e <= 1e5:
                continue
            row_max = arr[i].max()
            for j in range(0, len(tab["frag"]), 10):
                ref = float(arr[i, j])
                if row_max <= 0 or ref < 1e-3 * row_max:
                    continue
                t = float(tab["frag"][j])
                val = float(dsigma_dt(inv, [e], t)[0]) * M2_PER_MB
                rs = math.sqrt(2.0 * M_P * (e + 2.0 * M_P))
                row = {"channel": ch, "T_proj_gev_per_n": e, "T_pbar_gev": t, "sqrt_s_gev": rs, "table": ref,
                       "computed": val, "rel_dev": val / ref - 1.0}
                if rs < 10.0:
                    alt = float(dsigma_dt(inv_lin, [e], t)[0]) * M2_PER_MB
                    edge = val if key != AUTHORS_LINEAR_R else float(dsigma_dt(inv_printed, [e], t)[0]) * M2_PER_MB
                    lo, hi = sorted((edge / ref - 1.0, alt / ref - 1.0))
                    row["envelope_R_reading"] = [lo, hi]
                    row["table_inside_envelope"] = bool(lo <= 0.0 <= hi)
                rows.append(row)
    extra = {"table": bench["reference"]["file"], "table_sha256": bench["reference"]["sha256"]}
    if key != "korsmeier2018-IIB-authors":
        extra["columns"] = {ch: {"values_index": col, "file_column_1_based": col + 3, "label": tab["labels"][col]}
                            for ch, col in columns.items()}
    out = _verdict(key, bench, rows, extra)
    misses = out["misses"]
    unattributed = [r for r in misses if not r.get("table_inside_envelope", False)]
    out["misses_attributed_R_reading"] = len(misses) - len(unattributed)
    out["misses_unattributed"] = len(unattributed)
    out["counts_for_p1_1"] = bool(out["rule_80_percent"] and not unattributed)
    out["max_abs_rel_dev_above_sqrt_s_10_gev"] = max((abs(r["rel_dev"]) for r in rows if r["sqrt_s_gev"] >= 10.0),
                                                     default=None)
    return out


TOLERANCE_RULE = re.compile(r"^\|computed / table - 1\| <= ([0-9.]+(?:[eE][-+]?\d+)?) at a point$")


def committed_tolerance(bench: dict) -> float:
    """The relative tolerance the benchmark entry committed (its tolerance.rule), so the code checks what was committed
    first rather than a constant (physics review F8)."""
    m = TOLERANCE_RULE.match(str((bench.get("tolerance") or {}).get("rule", "")))
    if not m:
        raise SetError("benchmark entry has no tolerance rule of the form '|computed / table - 1| <= X at a point'")
    return float(m.group(1))


def _verdict(set_id: str, bench: dict, rows: list, extra: dict) -> dict:
    tol = committed_tolerance(bench)
    for r in rows:
        r["pass"] = bool(abs(r["rel_dev"]) <= tol)
    n_pass = int(sum(r["pass"] for r in rows))
    frac = n_pass / len(rows) if rows else 0.0
    misses = [r for r in rows if not r["pass"]]
    return {"set": set_id, "benchmark": BENCHMARKS[set_id], "tolerance": tol, "points": len(rows), "passed": n_pass,
            "pass_fraction": float(frac), "rule_80_percent": bool(frac >= 0.8),
            "max_abs_rel_dev": max((abs(r["rel_dev"]) for r in rows), default=None),
            "misses": misses, "rows": rows, **extra, "illustrative": False}


# ---------------------------------------------------------------- source term
def w17_dsigma(tables: dict, ch: str, t_p, t: float):
    """Bilinear interpolation in (ln T', ln T) of ln dsigma/dT of the Winkler 2017 tables; 0 outside or at a zero."""
    import numpy as np
    tp, tt, tab = tables[ch]
    t_p = np.atleast_1d(np.asarray(t_p, dtype=float))
    out = np.zeros_like(t_p)
    if not tt[0] <= t <= tt[-1]:
        return out
    j = min(int(np.searchsorted(tt, t) - 1), len(tt) - 2)
    j = max(j, 0)
    wt = (math.log(t) - math.log(tt[j])) / (math.log(tt[j + 1]) - math.log(tt[j]))
    lt = np.log(tp)
    for k, x in enumerate(t_p):
        if not tp[0] <= x <= tp[-1]:
            continue
        i = max(min(int(np.searchsorted(tp, x) - 1), len(tp) - 2), 0)
        wp = (math.log(x) - lt[i]) / (lt[i + 1] - lt[i])
        corners = tab[i:i + 2, j:j + 2]
        if (corners <= 0).any():
            continue
        lc = np.log(corners)
        out[k] = math.exp((1 - wp) * ((1 - wt) * lc[0, 0] + wt * lc[0, 1]) + wp * ((1 - wt) * lc[1, 0] + wt * lc[1, 1]))
    return out


def primary_flux(spec: dict, species: str, t_p):
    """Phi in cm^-2 s^-1 sr^-1 (GeV/n)^-1 for a power law A (T/GeV)^-gamma given in m^-2."""
    import numpy as np
    a, g = spec[species]["A_m2_s_sr_GeV"], spec[species]["gamma"]
    return a * 1e-4 * np.asarray(t_p) ** (-g)


DEFAULT_INPUTS = {
    "label": "published inputs of Kappl and Winkler 2014 (crpb:S06, arXiv:1408.0299, section 'The Source Term'): "
             "interstellar power laws fitted to AMS-02 p and He and densities n_H = 0.9, n_He = 0.1 cm^-3",
    "p": {"A_m2_s_sr_GeV": 17407.0, "gamma": 2.775},
    "He": {"A_m2_s_sr_GeV": 597.2, "gamma": 2.630},
    "n_cm3": {"H": 0.9, "He": 0.1},
    "projectile_range_gev_per_n": [5.5, 1.0e6],
}


def source_term(set_id: str, energies, tables_dir: Path | None = None, inputs: dict | None = None,
                theta: dict | None = None) -> dict:
    """q(T) per channel (cm^-3 s^-1 GeV^-1) and the channel fractions at the antiproton energies given."""
    import numpy as np
    inputs = inputs or DEFAULT_INPUTS
    xs = load(SETS[set_id]) if set_id in SETS else None
    if xs is None:
        raise SetError(f"unknown set {set_id!r}: one of {sorted(SETS)}")
    lo, hi = inputs["projectile_range_gev_per_n"]
    grid = np.geomspace(lo, hi, 300)
    tables = read_w17_tables(tables_dir, xs) if set_id == "winkler2017" else None
    over = k18_parameter_shift(xs, theta or {}) if set_id == "korsmeier2018-IIB" else None
    per = {ch: [] for ch in CHANNELS}
    for t in energies:
        for ch, ((a1, _), (a2, _)) in CHANNELS.items():
            proj = "p" if a1 == 1 else "He"
            targ = "H" if a2 == 1 else "He"
            if tables is not None:
                ds = w17_dsigma(tables, ch, grid, float(t))
            else:
                ds = dsigma_dt(invariant_k18(xs, ch, over), grid, float(t))
            integrand = ds * primary_flux(inputs, proj, grid) * grid
            q = 4.0 * math.pi * inputs["n_cm3"][targ] * float(np.trapezoid(integrand, np.log(grid))) * MB_CM2
            per[ch].append(q)
    total = [sum(per[ch][k] for ch in CHANNELS) for k in range(len(energies))]
    frac = {ch: [per[ch][k] / total[k] if total[k] > 0 else 0.0 for k in range(len(energies))] for ch in CHANNELS}
    return {"set": set_id, "energies_gev": list(map(float, energies)), "q_total": total, "q_channels": per,
            "channel_fractions": frac, "flagged_channels": [], "unit": "cm^-3 s^-1 GeV^-1",
            "inputs": inputs["label"]}


GAUSS_LEGENDRE_NODES = 8  # nodes per bin, linear in T (crpb:bin_average)


def bin_averages(set_id: str, edges, tables_dir: Path | None = None) -> dict:
    """Bin averages (1/dT) int q dT of the total source term and of each channel (crpb:bin_average)."""
    import numpy as np
    x, w = np.polynomial.legendre.leggauss(GAUSS_LEGENDRE_NODES)
    nodes, weights = [], []
    for lo, hi in zip(edges, edges[1:]):
        nodes += list(0.5 * (hi - lo) * x + 0.5 * (hi + lo))
        weights += list(0.5 * w)
    st = source_term(set_id, nodes, tables_dir)
    n = GAUSS_LEGENDRE_NODES
    avg = lambda vals: [float(sum(weights[k * n + i] * vals[k * n + i] for i in range(n)))  # noqa: E731
                        for k in range(len(edges) - 1)]
    total = avg(st["q_total"])
    chans = {ch: avg(v) for ch, v in st["q_channels"].items()}
    return {"edges": list(map(float, edges)), "total": total, "channels": chans,
            "fractions": {ch: [c / t if t > 0 else 0.0 for c, t in zip(v, total)] for ch, v in chans.items()},
            "inputs": st["inputs"]}


PREDICTION_EDGES = [1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0, 200.0, 500.0]
PREDICTION_CREATED = "2026-11-27"  # conventions and provenance last rewritten (cr-flux-fits P1 rework 1, review F3)
SET_CONVENTIONS = {
    "winkler2017": "published set winkler2017 (models/xs-winkler2017.json, status published-tables): the ancillary "
                   "tables of arXiv:1701.04866 (crpb:S03; Setup 1 of Heisig et al. 2020), dsigma/dT of all "
                   "antiprotons (prompt, from antineutrons and from hyperons) for pp, pHe, Hep and HeHe, read in place "
                   "with their sha256 checked and interpolated bilinearly in (ln T', ln T); the other published set is "
                   "a model-alternative uncertainty object, never a Gaussian per bin [crpb:C05]",
    "korsmeier2018-IIB": "published set korsmeier2018-IIB (models/xs-korsmeier2018-IIB.json, status "
                         "published-parametrization): Param. II-B of arXiv:1802.03030 (crpb:S01) in closed form, the "
                         "R exponent linear as tabulated in the Supplemental Material (crpb:S09) and coded in CRXS "
                         "(crpb:S10, claim crpb:C20), with the nuclear factor and the Galaxy factor "
                         "(2 + Delta_IS + 2 Delta_Lambda); the other published set is a model-alternative uncertainty "
                         "object, never a Gaussian per bin [crpb:C05]",
}


def prediction(set_id: str, tables_dir: Path | None = None, alternative: str | None = None) -> dict:
    """Prediction artifact (contracts ext_prediction) of the source term with set_id nominal; the other published set
    is a model-alternative uncertainty object when alternative names it (crpb:C05: never a Gaussian per bin)."""
    import copy
    base = load("predictions/source-term-benchmark.prediction.json")
    xs = load(SETS[set_id])
    res = bin_averages(set_id, PREDICTION_EDGES, tables_dir)
    art = copy.deepcopy(base)
    sid = set_id.replace("IIB", "iib")
    art["artifact_id"] = f"crpb-prediction-source-term-{sid}"
    art["objective"] = (f"Secondary antiproton source term with the published cross-section set {set_id} nominal "
                        f"({xs['source']}), for the published primary fluxes and gas densities of {DEFAULT_INPUTS['label']}")
    art["provenance"]["evidence_ids"] = sorted(set(art["provenance"]["evidence_ids"]) | set(xs["claims"]) | {xs["source"]})
    art["status"] = ["unvalidated"]
    art["inputs"] = []  # the toy theory-spec of the profile is not an input of a published-set prediction
    from make_artifacts import CONTRACTS, PLUGIN_VERSION, PROFILE_ID, PROFILE_VERSION
    art["contract_version"] = CONTRACTS
    art["versions"] = {"plugin": PLUGIN_VERSION, "contracts": CONTRACTS, "profiles": {PROFILE_ID: PROFILE_VERSION}}
    art["provenance"]["created"] = PREDICTION_CREATED
    ext = art["extension"]
    ext["theory_spec_ref"] = SETS[set_id]  # the published set's specification, not the toy theory-spec
    conv = ext["observable"]["conventions"]
    conv["crpb:cross_sections"] = SET_CONVENTIONS[set_id]
    conv["crpb:bin_average"] = ("a binned value is the total source term averaged linearly in T_pbar over the bin, "
                                f"(1/Delta T) int q dT (Gauss-Legendre, {GAUSS_LEGENDRE_NODES} nodes per bin, no split; "
                                "every bin lies above the production threshold)")
    ext["values"] = {"edges": res["edges"], "values": res["total"], "unit": "cm^-3 s^-1 GeV^-1"}
    ext["observable"]["process"] = ("secondary antiproton production (prompt, from antineutrons and from hyperons) by "
                                    f"cosmic-ray p and He on interstellar H and He, cross-section set {set_id}")
    ext["parameter_point"] = {"cross_section_set": set_id, "cross_section_file": SETS[set_id],
                              "primary_fluxes": DEFAULT_INPUTS["label"], "n_H_cm3": DEFAULT_INPUTS["n_cm3"]["H"],
                              "n_He_cm3": DEFAULT_INPUTS["n_cm3"]["He"], "channel_fractions": res["fractions"],
                              "flagged_channels": [],
                              "cross_section_nuisances": [] if set_id == "winkler2017" else
                              [n["name"] for n in nuisances(set_id) if n["kind"] != "covariance-eigenmode"
                               or "flux_mode" not in n["name"]]}
    if set_id == "winkler2017":  # review F5: the table set's parameter nuisances act on nothing here
        ext["parameter_point"]["cross_section_nuisances_note"] = (
            "none applicable: the parameter nuisances of models/xs-winkler2017.json (norm, c8, c9, c10, hyperon "
            "factor) have no implementation on the table set, and its 57 flux eigenmodes, their alternative, act only "
            "in a fit on the 57 AMS-02 bins; the two are never used together")
    unc = []
    if alternative:
        alt = bin_averages(alternative, PREDICTION_EDGES, tables_dir)
        unc.append({"name": f"cross-section set {alternative} instead of {set_id}", "kind": "model-alternative",
                    "correlation": "fully-correlated", "gaussian": False,
                    "values": [a - b for a, b in zip(alt["total"], res["total"])]})
    ext["uncertainties"] = unc
    return art


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=("nuisances", "benchmark", "source-term", "prediction"))
    ap.add_argument("--set", required=True, choices=sorted(SETS))
    ap.add_argument("--tables", type=Path, help="folder with the Winkler 2017 ancillary files")
    ap.add_argument("--usine-data", type=Path, help="USINE's inputs folder (HEP_USINE_DATA)")
    ap.add_argument("--authors-table", type=Path,
                    help="local copy of supplementary__XS_table_Param_II_B.dat (PRD 97 103019 Supplemental Material)")
    ap.add_argument("--authors-entry", default="korsmeier2018-IIB-authors-header-columns", choices=AUTHORS_ENTRIES,
                    help="which authors'-table benchmark entry to run (default: the header-label one)")
    ap.add_argument("--energies", default="1,2,5,10,20,50,100,200,500")
    ap.add_argument("--out", type=Path)
    opts = ap.parse_args(argv)
    try:
        import numpy  # noqa: F401
    except ImportError:
        print(json.dumps({"status": "failed", "error": "missing required package: numpy"}))
        return 3
    try:
        if opts.action == "nuisances":
            out = {"set": opts.set, "nuisances": nuisances(opts.set)}
        elif opts.action == "benchmark":
            if opts.set == "winkler2017":
                if not opts.tables:
                    raise SetError("--tables is needed for the winkler2017 benchmark")
                out = benchmark_w17(opts.tables)
            elif opts.authors_table:
                out = benchmark_k18_authors(opts.authors_table, opts.authors_entry)
            else:
                if not opts.usine_data:
                    raise SetError("--usine-data or --authors-table is needed for the korsmeier2018-IIB benchmark")
                out = benchmark_k18(opts.usine_data)
        elif opts.action == "prediction":
            other = next(k for k in SETS if k != opts.set)
            out = prediction(opts.set, opts.tables, alternative=other)
        else:
            energies = [float(x) for x in opts.energies.split(",")]
            out = source_term(opts.set, energies, opts.tables)
    except (SetError, KeyError, ValueError, OSError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}))
        return 2
    text = json.dumps(out, indent=1) + "\n"
    if opts.out:
        opts.out.write_text(text, encoding="utf-8")
    sys.stdout.write(json.dumps({k: v for k, v in out.items() if k not in ("rows", "misses")}, indent=1)[:4000] + "\n")
    return 0 if opts.action != "benchmark" or out.get("counts_for_p1_1", out["rule_80_percent"]) else 1


if __name__ == "__main__":
    sys.exit(main())

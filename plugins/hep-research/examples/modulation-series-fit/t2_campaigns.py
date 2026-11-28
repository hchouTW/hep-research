"""T2 (cr-flux-fits) campaigns of modulation_series_fit.py: the C90 ratio-fit closure (criterion T2-4) and the
polarity-family comparison on the AMS-02 proton and antiproton per-rotation records with its toy calibration (T2-2),
by the design committed in VALIDATION.md (CRFLUX-T2) before any toy or fit ran.

  t2_campaigns.py c90-predict --out OUT
      pre-toy Fisher prediction of the per-bin pull correlation and of the KS clause (no toy)
  t2_campaigns.py c90-chunk --start A --stop B --seed S [--out OUT]
      C90 closure toys [A, B) (SYNTHETIC: the truth below on the S42 ratio table's grid and errors)
  t2_campaigns.py c90-summarize --inputs FILE... --pilot FILE --out OUT
      the T2-4 quantities by the committed rules
  t2_campaigns.py families-config --out FILE
      the observed proton/antiproton configuration of the three polarity families
  t2_campaigns.py families-chunk --start 0 --stop 1 --seed S [--out OUT]
      the data fits of the three families at every tau alternative (one chunk; OBSERVED data)
  t2_campaigns.py family-toys-chunk --observed RESULT --start A --stop B --seed S [--out OUT]
      family-calibration toys [A, B) of the item list (tau x generating family x toy), generated at each family's
      fit to the data (RESULT, the families-chunk output), each fitted by all three families
  t2_campaigns.py families-calibrate --observed RESULT --inputs FILE... --pilot PILOT --out OUT
      the toy-calibrated p-values of the observed Delta chi2; a set above the failed-toy threshold of the pilot's
      rule is not calibrated (calibrated false, p null)
  t2_campaigns.py supplement-data-chunk | supplement-toys-chunk [--observed SUPP] | supplement-calibrate ...
      design revision 3, SUPPLEMENTARY (escalation 46): the same comparison on a synthetic stand-in generated from
      the reference family at a stated point on the same grid; never the T2-2 verdict

Thread pools are pinned to one before NumPy loads, and nothing touches the file system inside a fit (escalation 28):
records and the observed result are read once, before any fit.
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"

import argparse  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

DATASET_DIR = "profiles/experiments/ams-02/datasets/"
LENGTHS = "skills/hep-statistics/assets/crflux-covariance/lengths.json"

# ---- C90 closure (T2-4)
C90_RECORD = DATASET_DIR + "positron-to-electron-ratio-br-2018.json"
C90_N = 600                     # >= 500 converged toys needed (T2-4)
C90_SEED = 2611291
C90_TRUTH = {"transition_days": 830.0, "tau_days": 580.0, "rho": -0.33,   # the C90 central values, as synthetic truth
             "c_at_1gev": 1.0, "e_zero_gev": 20.0, "r0_rotations": 20}
C90_START = {"transition_days": 600.0, "t_half_days": 0.0, "c": 0.5}       # never the truth (recorded)

# ---- polarity families (T2-2)
FAMILY_SOURCE = ("switch date: t_rev = 1 July 2013, the centre of the period without well-defined polarity "
                 "(AMS PRL 121, 051102 (2018), S42, text before Eq. (4), and C90); transition segment: November 2012 "
                 "(northern polar field reversal) to the end of March 2014 (southern), Sun, Hoeksema, Liu and Zhao, "
                 "ApJ 798, 114 (2015), arXiv:1410.8867 abstract and Sec. 3.1, the source S42 cites as [17] for that "
                 "period; A < 0 before and A > 0 after (S42 Fig. 3)")
POLARITY = {"era_a_polarity": "neg", "era_b_polarity": "pos", "switch_date": "2013-07-01",
            "transition": {"start": "2012-11-01", "end": "2014-04-01"}, "source": FAMILY_SOURCE, "periods": "common",
            "bounds": {"t_half_days": [-700.0, 700.0], "transition_days": [27.0, 2500.0], "ffsign_dphi": [-0.15, 1.0]}}
TAUS = (0.0, 27.0, 135.0, 675.0)      # H2's committed tau set
KNOT_RANGE_GV = (1.0, 60.0)
N_KNOTS = 8
PHI_BOUNDS, DRIFT_BOUNDS = [0.2, 2.0], [0.0, 3.0]
R0_MOD_GV = 0.5                       # Cholis, Hooper and Linden 2016 best fit (M1 reference table), fixed
PHI_CONVENTION = {"period": "br2426", "value_gv": 0.6}   # P16: fixes the common shift the two free LIS absorb
FAMILY_N = 300                        # toys per (tau, generating family)
FAMILY_SEED0 = 2611301                # seed of set k = FAMILY_SEED0 + k, set = (tau, family) in TAUS x FAMILIES order
START = {"phi_gv": 0.6, "drift_gv": 0.1}            # every period (by tool parameter); never a truth
START_LIS_PHI_GV = 0.6                                 # the LIS knots start from each record demodulated at this phi
LOGISTIC_START = {"t_half_days": 0.0, "transition_days": 400.0}
LOGISTIC_START_SCAN = {"t_half_days": [-450.0, -150.0, 150.0, 450.0]}   # revision 2: several minima in t_half


def _tool():
    import modulation_series_fit as tool
    return tool


def knots():
    lo, hi = (math.log(v) for v in KNOT_RANGE_GV)
    return [math.exp(lo + (hi - lo) * k / (N_KNOTS - 1)) for k in range(N_KNOTS)]


def data_lis_start(record_path: Path, phi_gv: float, knots_gv: list, mass_gev: float = 0.938272075843718) -> list:
    """Start values (not a truth) of the LIS knots of a z = 1 species from its own record: the flux averaged over
    every period of the record, at the geometric bin centres, demodulated with the force field at phi_gv (J_LIS,R(R')
    = J_TOA,R(R) E'(E' + 2m) / (E (E + 2m)) beta' / beta, E' = E + phi), then ln J_LIS interpolated linearly in ln R
    at the knots and continued linearly beyond the outermost points. Read once, before any fit."""
    rec = json.loads(Path(record_path).read_text(encoding="utf-8"))
    ext = rec["extension"]
    periods = ext[[k for k in ext if k == "periods" or k.endswith(":periods")][0]]
    edges = periods[0]["data"]["edges"]
    n = len(edges) - 1
    mean = [sum(q["data"]["values"][i] for q in periods) / len(periods) for i in range(n)]
    pts = []
    for i in range(n):
        r = math.sqrt(edges[i] * edges[i + 1])
        e = math.sqrt(r * r + mass_gev ** 2) - mass_gev
        e2 = e + phi_gv
        r2 = math.sqrt(e2 * (e2 + 2 * mass_gev))
        beta, beta2 = r / (e + mass_gev), r2 / (e2 + mass_gev)
        jac = e2 * (e2 + 2 * mass_gev) / (e * (e + 2 * mass_gev))
        pts.append((math.log(r2), math.log(mean[i] * jac * beta2 / beta)))
    out = []
    for k in knots_gv:
        x = math.log(k)
        j = 0 if x <= pts[0][0] else (len(pts) - 2 if x >= pts[-1][0] else
                                      max(i for i in range(len(pts) - 1) if pts[i][0] <= x))
        (x0, y0), (x1, y1) = pts[j], pts[j + 1]
        out.append(y0 + (y1 - y0) * (x - x0) / (x1 - x0))
    return out


def families_config(root: Path) -> dict:
    ks = knots()
    start = dict(START)
    for s, rec in (("p", "proton-flux-br-2025.json"), ("pbar", "antiproton-flux-br-2025.json")):
        for k, v in enumerate(data_lis_start(root / DATASET_DIR / rec, START_LIS_PHI_GV, ks)):
            start[f"lis_{s}_knot_{k}"] = v
    shared = ["R0_mod_gv"]
    return {"status": "unvalidated",
            "lis": {"source": "spline", "species": {"p": {"z": 1, "a": 1, "knots_gv": ks},
                                                    "pbar": {"z": 1, "a": 1, "knots_gv": ks}}},
            "covariance": {"lengths": str(root / LENGTHS), "scale": 1.0, "tau_corr_days": list(TAUS)},
            "modulation": {"model": "cholis2016-per-period", "rigidity_side": "toa",
                           "bounds": {"phi_gv": PHI_BOUNDS, "drift_gv": DRIFT_BOUNDS, "R0_mod_gv": [0.1, 2.0]},
                           "polarity": json.loads(json.dumps(POLARITY))},
            "fixed": {"R0_mod_gv": R0_MOD_GV, f"phi_{PHI_CONVENTION['period']}_gv": PHI_CONVENTION["value_gv"]},
            "series": [{"name": "proton", "measurement": str(root / DATASET_DIR / "proton-flux-br-2025.json"),
                        "species": "p", "range": [1.0, 41.9], "charge_sign": "pos", "derive_time_independent": True},
                       {"name": "antiproton", "measurement": str(root / DATASET_DIR / "antiproton-flux-br-2025.json"),
                        "species": "pbar", "range": [1.0, 41.9], "charge_sign": "neg",
                        "derive_time_independent": True}],
            "start": start,
            "families": {"segmented-transition": {"shared": shared}, "two-era": {"shared": shared},
                         "logistic": {"shared": shared + ["t_half_days", "transition_days"],
                                      "start": dict(LOGISTIC_START),
                                      "start_scan": json.loads(json.dumps(LOGISTIC_START_SCAN))}}}


def c90_config(root: Path, start: int, n: int) -> dict:
    return {"status": "synthetic", "measurement": str(root / C90_RECORD), "truth": dict(C90_TRUTH),
            "start": dict(C90_START), "n": n, "first": start, "seed": C90_SEED}


def _write(doc, out):
    """The whole result as one JSON line on stdout (tools/crflux_job.py tool keeps --out for itself and records the
    tool's stdout as the chunk's result, so stdout is never shortened) and, with --out, the same in OUT."""
    text = json.dumps(doc)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text + "\n", encoding="utf-8")
    print(text)


def _proc():
    return {"thread_vars": {v: os.environ.get(v) for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS")},
            "affinity": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None}


def cmd_c90_predict(args):
    tool = _tool()
    _write(tool.run_c90_predict(c90_config(PLUGIN, 0, 1), PLUGIN), args.out)


def cmd_c90_chunk(args):
    tool = _tool()
    doc = tool.run_c90_closure(c90_config(PLUGIN, args.start, args.stop - args.start), PLUGIN)
    doc.update(process=_proc(), chunk={"start": args.start, "stop": args.stop, "seed_arg": args.seed})
    _write(doc, args.out)


def _ks_normal(x):
    from scipy import stats
    return float(stats.kstest(x, "norm").pvalue)


def c90_summarize(docs: list, pilot: dict | None) -> dict:
    """T2-4 by the committed rules: n_converged >= 500; bias of the common Delta t = mean(dt_hat - dt_true) /
    sd(dt_hat) within 0.1 in absolute value; the per-bin mean pulls m_k (every per-bin free parameter, 78) with
    sqrt(n) m_k tested against N(0, 1) by KS, p > 0.01. Failed toys: not judged above the 99.9% Poisson quantile of
    N (f + 1) / (n_pilot + 2), f the pilot's failures. Supplementary (not for the verdict): pull widths, KS per
    parameter kind, Delta t pull."""
    import numpy as np
    from scipy import stats
    toys = {t["index"]: t for d in docs for t in d["toys"]}
    n_all = len(toys)
    ok = [t for t in toys.values() if t["converged"]]
    truth = docs[0]["truth"]
    names = docs[0]["pull_names"]
    out = {"n_toys": n_all, "indices_unique": n_all == sum(len(d["toys"]) for d in docs), "n_converged": len(ok)}
    if pilot is not None:
        f = sum(1 for t in pilot["toys"] if not t["converged"])
        mu = n_all * (f + 1) / (len(pilot["toys"]) + 2)
        thr = int(stats.poisson.ppf(0.999, mu))
        out["failed_toy_rule"] = {"pilot_failures": f, "pilot_toys": len(pilot["toys"]), "mu": mu, "threshold": thr,
                                  "failures": n_all - len(ok), "judged": (n_all - len(ok)) <= thr}
    if not ok:
        return out
    dt = np.array([t["transition_days"] for t in ok])
    sdt = np.array([t["transition_days_sigma"] for t in ok])
    bias = float((dt.mean() - truth["transition_days"]) / dt.std(ddof=1))
    pulls = np.array([t["pulls"] for t in ok])
    n = pulls.shape[0]
    m = pulls.mean(axis=0)
    ks_p = _ks_normal(np.sqrt(n) * m)
    kinds = {}
    for k in ("r0", "c", "t_half_days"):
        idx = [i for i, nm in enumerate(names) if nm.endswith("_" + k)]
        if not idx:
            continue
        kinds[k] = {"n": len(idx), "ks_p": _ks_normal(np.sqrt(n) * m[idx]),
                    "pull_width_range": [float(pulls[:, idx].std(axis=0, ddof=1).min()),
                                         float(pulls[:, idx].std(axis=0, ddof=1).max())]}
    corr = np.corrcoef(pulls.T)
    off = corr[~np.eye(corr.shape[0], dtype=bool)]
    out.update({
        "transition_days": {"truth": truth["transition_days"], "mean": float(dt.mean()), "sd": float(dt.std(ddof=1)),
                            "mean_sigma": float(sdt.mean()), "bias_sigma": bias, "bias_pass": abs(bias) <= 0.1,
                            "pull_mean": float(((dt - truth["transition_days"]) / sdt).mean()),
                            "pull_width": float(((dt - truth["transition_days"]) / sdt).std(ddof=1))},
        "tau_days": {"truth": truth["tau_days"], "mean": float(np.mean([t["tau_days"] for t in ok])),
                     "sd": float(np.std([t["tau_days"] for t in ok], ddof=1))},
        "rho": {"truth": truth["rho"], "mean": float(np.mean([t["rho"] for t in ok])),
                "sd": float(np.std([t["rho"] for t in ok], ddof=1))},
        "per_bin_pulls": {"n_parameters": len(names), "ks_p": ks_p, "ks_pass": ks_p > 0.01,
                          "max_abs_sqrt_n_mean": float(np.abs(np.sqrt(n) * m).max()),
                          "pull_width_range": [float(pulls.std(axis=0, ddof=1).min()),
                                               float(pulls.std(axis=0, ddof=1).max())]},
        "supplementary": {"per_kind": kinds, "toy_pull_correlation": {"mean_offdiagonal": float(off.mean()),
                                                                      "max_abs_offdiagonal": float(np.abs(off).max())},
                          "note": "not used for the verdict"},
        "verdict": {"n_converged_ge_500": len(ok) >= 500, "bias": abs(bias) <= 0.1, "ks": ks_p > 0.01}})
    return out


def cmd_c90_summarize(args):
    docs = [json.loads(Path(p).read_text()) for p in args.inputs]
    pilot = json.loads(Path(args.pilot).read_text()) if args.pilot else None
    _write(c90_summarize(docs, pilot), args.out)


def cmd_families_config(args):
    _write(families_config(PLUGIN), args.out)


def cmd_families_chunk(args):
    tool = _tool()
    doc = tool.run_families(families_config(PLUGIN), PLUGIN)
    doc.update(process=_proc(), chunk={"start": args.start, "stop": args.stop, "seed_arg": args.seed})
    _write(doc, args.out)


def family_sets():
    tool = _tool()
    return [(tau, fam) for tau in TAUS for fam in tool.FAMILIES]


def family_truth(observed: dict, fam: str, tau: float) -> dict:
    """Every non-nuisance parameter of a family's fit to the data at tau (the generating point of its toys)."""
    fit = next(f for f in observed["families"][fam]["fits"] if f["tau_corr_days"] == tau)
    pars = {p["name"]: p["value"] for p in fit["parameters"]}
    for n, v in observed["families"][fam]["header"]["fixed"].items():
        pars[n] = v
    return {n: v for n, v in pars.items() if "_mode_" not in n}


def run_family_toy_chunk(observed: dict, start: int, stop: int) -> dict:
    tool = _tool()
    sets = family_sets()
    k0, k1 = start // FAMILY_N, (stop - 1) // FAMILY_N
    if k0 != k1:
        raise SystemExit("a chunk never spans two sets")
    tau, fam = sets[k0]
    cfg = families_config(PLUGIN)
    cfg["status"] = "synthetic"
    cfg["toys"] = {"generate": fam, "truth": family_truth(observed, fam, tau), "tau_corr_days": tau,
                   "n": stop - start, "first": start % FAMILY_N, "seed": FAMILY_SEED0 + k0}
    for f in tool.FAMILIES:          # every family starts from its own fit to the data (recorded)
        cfg["families"][f]["start"] = family_truth(observed, f, tau)
    return tool.run_family_toys(cfg, PLUGIN)


def cmd_family_toys_chunk(args):
    observed = json.loads(Path(args.observed).read_text())
    doc = run_family_toy_chunk(observed, args.start, args.stop)
    doc.update(process=_proc(), chunk={"start": args.start, "stop": args.stop, "seed_arg": args.seed})
    _write(doc, args.out)


# ---- design revision 3: the synthetic SUPPLEMENT to T2-2 (escalation 46 answer (A); never the T2-2 verdict)
SUPPLEMENT_LABEL = "SUPPLEMENTARY (synthetic stand-in; not the T2-2 verdict, escalation 46)"
SUPP_GENERATE = "segmented-transition"     # the reference family generates the stand-in data
SUPP_DATA_SEED = 2611311                   # the stand-in realisation at each tau: toy index 0 of this seed
SUPP_TOY_SEED0 = 2611321                   # family-toy set k (TAUS x FAMILIES order): seed SUPP_TOY_SEED0 + k
SUPP_DRIFT_GV, SUPP_DPHI_GV = 0.3, 0.05    # stated point: every drift amplitude, every reversal-segment offset
GENERATING_POINT_TOL = 1e-8                # |recomputed - stand-in| allowed per value before any p-value


def supplement_phi(rotation: int) -> float:
    """The stated phi_<p>_gv of the stand-in (GV): 0.6 at br2426 (the fixed convention), a solar-cycle term and a
    short ripple."""
    k = rotation - 2426
    return 0.6 + 0.2 * math.sin(2 * math.pi * k / 148.0) + 0.03 * math.sin(2 * math.pi * k / 7.3)


def supplement_truth(model) -> dict:
    """The stated generating point of the reference family on the 139 common rotations: the LIS knots at their
    data-derived start (from each record demodulated at START_LIS_PHI_GV), phi from supplement_phi, every drift
    amplitude SUPP_DRIFT_GV, every reversal offset SUPP_DPHI_GV, R0_mod_gv fixed at R0_MOD_GV."""
    start = families_config(PLUGIN)["start"]
    out = {}
    for n in model.all_names:
        if n in model.nuisance_names:
            continue
        if n.startswith("lis_"):
            out[n] = start[n]
        elif n.startswith("phi_br"):
            out[n] = supplement_phi(int(n[len("phi_br"):-len("_gv")]))
        elif n.startswith("cholis_drift_"):
            out[n] = SUPP_DRIFT_GV
        elif n.startswith("ffsign_dphi_"):
            out[n] = SUPP_DPHI_GV
        elif n == "R0_mod_gv":
            out[n] = R0_MOD_GV
    return out


def run_supplement_data(start: int, stop: int, taus=TAUS) -> dict:
    """The stand-in data fit: at each tau, the reference family's prediction at the stated point with one
    realisation of noise and nuisances (seed SUPP_DATA_SEED, index 0), fitted by all three families (every fitted
    value kept for the family toys)."""
    tool = _tool()
    cfg = families_config(PLUGIN)
    cfg["status"] = "synthetic"
    fc, _ = tool._family_config(cfg, SUPP_GENERATE)
    truth = supplement_truth(tool.SeriesModel(fc, PLUGIN))
    rows = []
    for tau in taus:
        cfg["toys"] = {"generate": SUPP_GENERATE, "truth": truth, "tau_corr_days": tau, "n": 1, "first": 0,
                       "seed": SUPP_DATA_SEED, "return_parameters": True}
        doc = tool.run_family_toys(cfg, PLUGIN)
        rows.append({"tau_corr_days": tau, "toy": doc["toys"][0], "start_equals_truth": doc["start_equals_truth"]})
    return {"status": "ok", "label": SUPPLEMENT_LABEL, "status_label": "synthetic", "generate": SUPP_GENERATE,
            "seed": SUPP_DATA_SEED, "truth": truth, "taus": list(taus), "fits": rows,
            "delta_chi2": [dict({"tau_corr_days": r["tau_corr_days"]}, **(r["toy"]["delta_chi2"] or {}))
                           for r in rows]}


def supplement_point(supp: dict, fam: str, tau: float) -> dict:
    row = next(r for r in supp["fits"] if r["tau_corr_days"] == tau)
    f = row["toy"]["fits"][fam]
    if "parameters" not in f:
        raise SystemExit(f"no usable stand-in fit of {fam} at tau {tau}: {f.get('reason')}")
    return {n: v for n, v in f["parameters"].items() if "_mode_" not in n}


def run_supplement_toy_chunk(supp: dict | None, start: int, stop: int) -> dict:
    """Supplement toys [start, stop) of the item list. Without supp, the chunk first repeats the stand-in data fit of
    its tau (deterministic: the same seed and code as supplement-data-chunk) and generates at those fits; the
    generating points are recorded so that supplement-calibrate checks them against the stand-in campaign."""
    tool = _tool()
    sets = family_sets()
    k0, k1 = start // FAMILY_N, (stop - 1) // FAMILY_N
    if k0 != k1:
        raise SystemExit("a chunk never spans two sets")
    tau, fam = sets[k0]
    if supp is None:
        supp = run_supplement_data(0, 1, taus=(tau,))
    cfg = families_config(PLUGIN)
    cfg["status"] = "synthetic"
    cfg["toys"] = {"generate": fam, "truth": supplement_point(supp, fam, tau), "tau_corr_days": tau,
                   "n": stop - start, "first": start % FAMILY_N, "seed": SUPP_TOY_SEED0 + k0}
    for f in tool.FAMILIES:          # every family starts from its own fit to the stand-in data (recorded)
        cfg["families"][f]["start"] = supplement_point(supp, f, tau)
    doc = tool.run_family_toys(cfg, PLUGIN)
    doc["label"] = SUPPLEMENT_LABEL
    doc["generating_points"] = {f: supplement_point(supp, f, tau) for f in tool.FAMILIES}
    return doc


def cmd_supplement_data_chunk(args):
    doc = run_supplement_data(args.start, args.stop)
    doc.update(process=_proc(), chunk={"start": args.start, "stop": args.stop, "seed_arg": args.seed})
    _write(doc, args.out)


def cmd_supplement_toys_chunk(args):
    supp = json.loads(Path(args.observed).read_text()) if args.observed else None
    doc = run_supplement_toy_chunk(supp, args.start, args.stop)
    doc.update(process=_proc(), chunk={"start": args.start, "stop": args.stop, "seed_arg": args.seed})
    _write(doc, args.out)


def supplement_consistency(supp: dict, docs: list) -> dict:
    """Largest absolute difference between the generating points a toy chunk recomputed and the stand-in
    campaign's fits (they must agree: the same seed and code)."""
    worst = 0.0
    for d in docs:
        for f, pts in (d.get("generating_points") or {}).items():
            ref = supplement_point(supp, f, d["tau_corr_days"])
            worst = max([worst] + [abs(pts[n] - ref[n]) for n in ref])
    return {"max_abs_difference": worst, "chunks": len(docs)}


def supplement_gate(supp: dict, docs: list, n_per_set: int = FAMILY_N) -> dict:
    """Checks run before any p-value: every chunk's recomputed generating points equal the stand-in campaign's
    within GENERATING_POINT_TOL, and every (tau, family) set has toys 0..n_per_set-1 exactly once. Returns
    {status: ok | refused, problems}."""
    problems = []
    for d in docs:
        pts = d.get("generating_points")
        if not pts:
            problems.append(f"chunk {d.get('chunk')}: no generating points recorded")
            continue
        worst = supplement_consistency(supp, [d])["max_abs_difference"]
        if not worst <= GENERATING_POINT_TOL:
            problems.append(f"chunk {d.get('chunk')} (tau {d.get('tau_corr_days')}, {d.get('generate')}): "
                            f"generating points differ from the stand-in fits by {worst:.3g} > {GENERATING_POINT_TOL}")
    seen = {}
    for d in docs:
        for t in d.get("toys") or []:
            seen.setdefault((d.get("tau_corr_days"), d.get("generate")), []).append(t["index"])
    for tau, fam in family_sets():
        idx = seen.get((tau, fam), [])
        if sorted(idx) != list(range(n_per_set)):
            missing = len(set(range(n_per_set)) - set(idx))
            problems.append(f"set (tau {tau}, {fam}): {len(idx)} toys, {missing} missing, "
                            f"{len(idx) - len(set(idx))} duplicated")
    return {"status": "ok" if not problems else "refused", "tolerance": GENERATING_POINT_TOL, "problems": problems,
            "chunks": len(docs)}


def cmd_supplement_calibrate(args):
    tool = _tool()
    supp = json.loads(Path(args.observed).read_text())
    docs = [json.loads(Path(p).read_text()) for p in args.inputs]
    gate = supplement_gate(supp, docs)
    if gate["status"] != "ok":                 # no p-value from inconsistent or incomplete toys
        _write({"status": "refused", "reason": "supplement-gate", "gate": gate, "label": SUPPLEMENT_LABEL}, args.out)
        return 1
    out = tool.calibrate_families(supp, docs, tool.failed_toy_pilot(json.loads(Path(args.pilot).read_text())))
    out["generating_point_check"] = dict(supplement_consistency(supp, docs), tolerance=GENERATING_POINT_TOL)
    out["gate"] = gate
    out["label"] = SUPPLEMENT_LABEL
    _write(out, args.out)
    return 0


def cmd_families_calibrate(args):
    tool = _tool()
    observed = json.loads(Path(args.observed).read_text())
    docs = [json.loads(Path(p).read_text()) for p in args.inputs]
    _write(tool.calibrate_families(observed, docs, tool.failed_toy_pilot(json.loads(Path(args.pilot).read_text()))),
           args.out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("c90-predict")
    p.add_argument("--out")
    for name in ("c90-chunk", "families-chunk", "family-toys-chunk", "supplement-data-chunk",
                 "supplement-toys-chunk"):
        c = sub.add_parser(name)
        c.add_argument("--start", type=int, required=True)
        c.add_argument("--stop", type=int, required=True)
        c.add_argument("--seed", type=int, default=0, help="the manifest's chunk seed (recorded only)")
        c.add_argument("--out")
        if name == "family-toys-chunk":
            c.add_argument("--observed", required=True)
        if name == "supplement-toys-chunk":
            c.add_argument("--observed", help="the stand-in data fit (default: repeat it for the chunk's tau)")
    s = sub.add_parser("c90-summarize")
    s.add_argument("--inputs", nargs="+", required=True)
    s.add_argument("--pilot")
    s.add_argument("--out")
    f = sub.add_parser("families-config")
    f.add_argument("--out")
    for name in ("families-calibrate", "supplement-calibrate"):
        k = sub.add_parser(name)
        k.add_argument("--observed", required=True)
        k.add_argument("--inputs", nargs="+", required=True)
        k.add_argument("--pilot", required=True, help="the toy pilot's output: sets the committed failed-toy rule")
        k.add_argument("--out")
    args = ap.parse_args(argv)
    rc = {"c90-predict": cmd_c90_predict, "c90-chunk": cmd_c90_chunk, "c90-summarize": cmd_c90_summarize,
     "families-config": cmd_families_config, "families-chunk": cmd_families_chunk,
     "family-toys-chunk": cmd_family_toys_chunk, "families-calibrate": cmd_families_calibrate,
     "supplement-data-chunk": cmd_supplement_data_chunk, "supplement-toys-chunk": cmd_supplement_toys_chunk,
     "supplement-calibrate": cmd_supplement_calibrate}[args.command](args)
    return 1 if args.command == "supplement-calibrate" and rc == 1 else 0


if __name__ == "__main__":
    sys.exit(main())

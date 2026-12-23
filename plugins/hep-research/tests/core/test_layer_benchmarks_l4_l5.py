"""Layer benchmarks L4 and L5 of hep-statistics FUP4-BENCH (Part B §7.7, §8), exactly as registered before the run in
docs/dev/hep-statistics-plan/studies/FUP4-BENCH/layer_benchmarks_l4_l5.prereg.json. Deterministic: no toys, no seeds.

- FUP4-B-L4, combine_measurements.py: the Tevatron top-quark mass average (CDF and D0, arXiv:1608.01881v1, BLUE of 12
  inputs) from the committed fixture tests/core/fixtures/tevatron_mtop_2016.json (source pinned by SHA-256). The joint
  covariance is the fixture's category model (stat plus 15 categories, each rule 0 or 100%, the CDF-II Lxy
  backgrounds in the l+jets channel). Pass: exit 0 and status combined; |m - 174.30| <= 0.03 GeV; |sigma - 0.65| <=
  0.01 GeV; |chi2 - 10.8| <= 0.3; ndf = 11. Reported, not gated: the GLS weights against Table IV, and the result with
  the published Table II correlations times the Table I totals.
- FUP4-B-L5, modulation_series_fit.py c90-fit (joint form): the CRFLUX-R4 rows unchanged on the S42 record (Delta t
  830 +- 15 d; sigma(Delta t) 0.7-1.4 x 30 d; rho -0.33 +- 0.04; tau 580 +- 19 d; at most 5 of 32 bins with chi2
  outside the central 95% interval; summed chi2 for 2449 dof in [2272.49, 2633.03]). The benchmark counts only with
  the c90_closure_fob pass (registry); this test checks the rows.

`python3 -m tests.core.test_layer_benchmarks_l4_l5 --report OUT.json` writes both results (the record FUP4-BENCH.md).
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for _p in (str(ROOT), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE_NP = True
except ImportError:  # pragma: no cover
    np = None
    HAVE_NP = False

FIXTURE = ROOT / "tests" / "core" / "fixtures" / "tevatron_mtop_2016.json"
FIXTURE_SOURCE_SHA256 = "94ea4e7b7a43c976d934948904e56cfd76798f039150ce189b332a08dbb65489"
S42 = ROOT / "profiles" / "experiments" / "ams-02" / "datasets" / "positron-to-electron-ratio-br-2018.json"
L4_WINDOWS = {"mt_gev": (174.30, 0.03), "sigma_gev": (0.65, 0.01), "chi2": (10.8, 0.3)}
L4_NDF = 11
L5_DT, L5_SIGMA_RANGE, L5_RHO, L5_TAU = (830.0, 15.0), (0.7 * 30.0, 1.4 * 30.0), (-0.33, 0.04), (580.0, 19.0)
L5_MAX_BINS_OUTSIDE, L5_SUM_WINDOW, L5_NDF_TOTAL = 5, (2272.49, 2633.03), 2449
OBSERVABLE = {"quantity": "top-quark-mass", "variables": [{"name": "inclusive", "unit": "1", "edges": [0.0, 1.0]}],
              "phase_space": {"definition": "top-quark pair and single-top events, as each input", "fiducial": False},
              "level": "parton", "frame": "lab", "normalization": {"kind": "not-applicable", "value": "not-applicable"},
              "bin_semantics": "bin-averaged", "unit": "GeV", "conventions": {"mass_scheme": "MC mass as measured"}}


def fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _u(x) -> float:
    return 0.0 if x in ("n/a", "n/e") else float(x)


def _rho(rule: str, a: dict, b: dict) -> float:
    if a["id"] == b["id"]:
        return 1.0
    if rule == "all":
        return 1.0
    if rule == "uncorrelated":
        return 0.0
    if rule == "same-experiment":
        return float(a["experiment"] == b["experiment"])
    if rule == "same-experiment-same-run":
        return float(a["experiment"] == b["experiment"] and a["run"] == b["run"])
    if rule == "same-channel":
        return float(a["background_channel"] == b["background_channel"])
    if rule == "same-channel-same-run-same-experiment":
        return float(a["background_channel"] == b["background_channel"] and a["run"] == b["run"]
                     and a["experiment"] == b["experiment"])
    if rule.startswith("uncorrelated, except D0-II l+jets and D0-II ll"):
        return float({a["id"], b["id"]} == {"D0-II l+jets", "D0-II ll"})
    raise ValueError(f"unknown correlation rule {rule!r}")


def category_covariance(fx: dict) -> list:
    inp, rules = fx["inputs"], fx["correlation_model"]["rules"]
    n = len(inp)
    cov = [[0.0] * n for _ in range(n)]
    for c in fx["categories"]:
        for i in range(n):
            for j in range(n):
                cov[i][j] += _rho(rules[c], inp[i], inp[j]) * _u(inp[i]["categories_gev"][c]) * _u(
                    inp[j]["categories_gev"][c])
    for i in range(n):
        cov[i][i] += inp[i]["stat_gev"] ** 2
    return cov


def published_table_covariance(fx: dict) -> list:
    inp, low = fx["inputs"], fx["published"]["correlation_lower_triangle"]
    n = len(inp)
    return [[(low[max(i, j)][min(i, j)]) * inp[i]["total_gev"] * inp[j]["total_gev"] for j in range(n)]
            for i in range(n)]


def combination_input(fx: dict, cov: list) -> dict:
    ds = [{"id": f"tevatron:{x['id'].replace(' ', '-').replace('+', 'p')}", "observable": OBSERVABLE,
           "covariance": "present", "auxiliary": [], "uncertainties": [], "values": [x["mt_gev"]]} for x in fx["inputs"]]
    assume = {"justification": "published correlation model of arXiv:1608.01881v1, section Correlations (fixture "
                               "correlation_model)", "scope": "the 12 Tevatron top-quark mass inputs of that note"}
    corr = [{"between": [ds[i]["id"], ds[j]["id"]], "source": "categories bJES, cJES, Signal (100% for all) and the "
             "other category rules", "assumption": assume} for i in range(len(ds)) for j in range(i + 1, len(ds))]
    return {"datasets": ds, "correlations": corr, "joint_covariance": cov}


def _combine(doc: dict) -> tuple[int, dict]:
    import combine_measurements as cm
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "in.json"
        p.write_text(json.dumps(doc), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                code = cm.main([str(p)])
            except SystemExit as e:  # the protected entry point may exit
                code = int(e.code or 0)
    return code, json.loads(buf.getvalue())


def gls_weights(cov: list) -> list:
    ci = np.linalg.inv(np.asarray(cov, float))
    w = ci.sum(axis=1)
    return (w / w.sum()).tolist()


def run_l4() -> dict:
    fx = fixture()
    cov = category_covariance(fx)
    code, out = _combine(combination_input(fx, cov))
    res = {"id": "FUP4-B-L4", "exit_code": code, "status": out.get("status")}
    if out.get("status") != "combined":
        res.update(passed=False, output=out)
        return res
    q = {"mt_gev": out["values"][0], "sigma_gev": math.sqrt(out["covariance"][0][0]), "chi2": out["chi2"]}
    rows = {k: {"value": v, "published": L4_WINDOWS[k][0], "window": L4_WINDOWS[k][1],
                "pass": abs(v - L4_WINDOWS[k][0]) <= L4_WINDOWS[k][1]} for k, v in q.items()}
    rows["ndf"] = {"value": out["ndf"], "published": L4_NDF, "pass": out["ndf"] == L4_NDF}
    w = gls_weights(cov)
    alt_code, alt = _combine(combination_input(fx, published_table_covariance(fx)))
    res.update(rows=rows, passed=code == 0 and all(r["pass"] for r in rows.values()),
               reported={"weights": w, "weights_published": fx["published"]["weight"],
                         "max_abs_weight_difference": max(abs(a - b) for a, b in zip(w, fx["published"]["weight"])),
                         "published_table_covariance": {"exit_code": alt_code, "status": alt.get("status"),
                                                        "mt_gev": (alt.get("values") or [None])[0],
                                                        "sigma_gev": math.sqrt(alt["covariance"][0][0])
                                                        if alt.get("covariance") else None, "chi2": alt.get("chi2")}})
    return res


def run_l5() -> dict:
    import modulation_series_fit as tool
    table = tool.RatioData(json.loads(S42.read_text(encoding="utf-8")))
    f = tool.c90_fit(table, start={"transition_days": 600.0, "t_half_days": 0.0, "c": 0.5})
    res = {"id": "FUP4-B-L5", "converged": f["converged"]}
    if not f["converged"]:
        res.update(passed=False, reason=f.get("reason"))
        return res
    from scipy import stats
    s1, s2 = f["stage1"], f["stage2"]
    outside = []
    for b in f["bins"]:
        lo, hi = stats.chi2.ppf([0.025, 0.975], b["ndf_bin"])
        if not lo <= b["chi2"] <= hi:
            outside.append(b["bin"])
    rows = {"transition_days": {"value": s1["transition_days"], "mle": s1["transition_days_mle"],
                                "pass": abs(s1["transition_days"] - L5_DT[0]) <= L5_DT[1]},
            "transition_days_sigma": {"value": s1["transition_days_sigma"],
                                      "pass": L5_SIGMA_RANGE[0] <= s1["transition_days_sigma"] <= L5_SIGMA_RANGE[1]},
            "rho": {"value": s2["rho"], "pass": abs(s2["rho"] - L5_RHO[0]) <= L5_RHO[1]},
            "tau_days": {"value": s2["tau_days"], "pass": abs(s2["tau_days"] - L5_TAU[0]) <= L5_TAU[1]},
            "bins_outside_95": {"value": outside, "pass": len(outside) <= L5_MAX_BINS_OUTSIDE},
            "chi2_total": {"value": f["chi2_total"], "ndf": f.get("ndf_total"),
                           "pass": L5_SUM_WINDOW[0] <= f["chi2_total"] <= L5_SUM_WINDOW[1]}}
    res.update(rows=rows, passed=all(r["pass"] for r in rows.values()))
    return res


@unittest.skipUnless(HAVE_NP, "NumPy/SciPy missing")
class L4Benchmark(unittest.TestCase):
    def test_fixture_is_the_pinned_transcription(self):
        fx = fixture()
        self.assertEqual(fx["source"]["download"]["sha256"], FIXTURE_SOURCE_SHA256)
        self.assertEqual(len(fx["inputs"]), 12)
        # quadrature of the printed categories gives the printed totals: 16 terms each rounded by up to 0.005 move it
        # by at most sum(u_i) 0.005 / total plus the total's own 0.005 (0.013-0.019 for these inputs, a worst case);
        # 0.01 is the check (largest difference 0.0067, CDF-II all-jets)
        for x in fx["inputs"]:
            quad = math.sqrt(x["stat_gev"] ** 2 + sum(_u(v) ** 2 for v in x["categories_gev"].values()))
            self.assertAlmostEqual(quad, x["total_gev"], delta=0.01, msg=x["id"])

    def test_fup4_b_l4_tevatron_average(self):
        res = run_l4()
        self.assertTrue(res["passed"], json.dumps(res, indent=1)[:4000])


@unittest.skipUnless(HAVE_NP, "NumPy/SciPy missing")
@unittest.skipUnless(S42.is_file(), "the AMS-02 profile is not in this copy (the AMS-optional check removes it)")
class L5Benchmark(unittest.TestCase):
    def test_fup4_b_l5_crflux_r4_rows(self):
        res = run_l5()
        self.assertTrue(res["passed"], json.dumps(res, indent=1)[:4000])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--report", required=True, help="write the L4 and L5 results to this JSON file")
    a = ap.parse_args(argv)
    rep = {"registry": "docs/dev/hep-statistics-plan/studies/FUP4-BENCH/layer_benchmarks_l4_l5.prereg.json",
           "L4": run_l4(), "L5": run_l5()}
    Path(a.report).write_text(json.dumps(rep, indent=1, default=float) + "\n", encoding="utf-8")
    print(json.dumps({k: v.get("passed") for k, v in rep.items() if isinstance(v, dict)}))
    return 0 if all(v.get("passed") for v in rep.values() if isinstance(v, dict)) else 1


if __name__ == "__main__":
    sys.exit(main())

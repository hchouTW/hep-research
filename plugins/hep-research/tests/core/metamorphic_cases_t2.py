"""Metamorphic cases of hep-statistics T2 (robust Step 0 default tools; Part B §7.3 and the STEP0 transformations of
tests/core/metamorphic.py), registered through tests/core/metamorphic.py and run by tests/core/test_metamorphic.py.

Tolerances: REL 1e-9 relative to max(1, |value|) for closed-form results evaluated in another order (a few ulps of
sums and logarithms); ROOT 1e-7 for results found by bisection (core/stats/poisson_diagnostics.py solves to far below
that); LINALG 1e-8 for the generalized least squares of split_consistency (Cholesky solves of matrices with condition
numbers below 1e4 here).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for _p in (str(ROOT), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tests.core.metamorphic import Case  # noqa: E402

REL, ROOT_TOL, LINALG = 1e-9, 1e-7, 1e-8


def _close(tc, a, b, tol, what):
    tc.assertLessEqual(abs(a - b), tol * max(1.0, abs(a)), f"{what}: {a} vs {b}")


def _cls_count_increment(tc):
    from core.stats import poisson_diagnostics as pd
    for b in (0.0, 0.5, 3.0, 12.0):
        prev = None
        for n in range(0, 15):
            lim = pd.cls_limit(n, b, 0.95)["observed_upper_limit"]
            if prev is not None:
                tc.assertGreaterEqual(lim, prev - ROOT_TOL, f"n={n} b={b}")
            prev = lim


def _cls_background_increment(tc):
    from core.stats import poisson_diagnostics as pd
    for n in (0, 2, 7):
        prev = None
        for b in (0.0, 0.5, 1.0, 2.0, 4.0, 8.0):
            lim = pd.cls_limit(n, b, 0.95)["observed_upper_limit"]
            if prev is not None:
                tc.assertLessEqual(lim, prev + ROOT_TOL, f"n={n} b={b}")
            prev = lim


def _li_ma_count_increment(tc):
    import li_ma_significance as lm
    for n_off, alpha in ((20, 0.2), (5, 1.0), (40, 0.05)):
        prev = None
        for n_on in range(0, 30):
            z = lm.li_ma_significance(n_on, n_off, alpha)["significance"]
            if prev is not None:
                tc.assertGreaterEqual(z, prev - REL, f"n_on={n_on}")
            prev = z


def _li_ma_swap(tc):
    import li_ma_significance as lm
    for n_on, n_off, alpha in ((30, 50, 0.3), (12, 4, 2.0), (7, 70, 0.1), (25, 25, 1.0)):
        z = lm.li_ma_significance(n_on, n_off, alpha)["significance"]
        zs = lm.li_ma_significance(n_off, n_on, 1.0 / alpha)["significance"]
        _close(tc, z, -zs, REL, f"{n_on},{n_off},{alpha}")


def _efficiency_swap(tc):
    import efficiency as ef
    for n in (1, 5, 20, 137):
        for k in range(0, n + 1, max(1, n // 7)):
            for method in ("wilson", "jeffreys", "clopper-pearson"):
                lo, hi = ef.interval(k, n, 0.6827, method)["interval"]
                lo2, hi2 = ef.interval(n - k, n, 0.6827, method)["interval"]
                _close(tc, lo, 1.0 - hi2, ROOT_TOL, f"{method} k={k} n={n} lower")
                _close(tc, hi, 1.0 - lo2, ROOT_TOL, f"{method} k={k} n={n} upper")


def _model():
    import project_uncertainty as pu
    return pu.parse({"quantity": "x", "stat": 0.8, "systematics": [
        {"name": "a", "scaling": "statistical-like", "sigma": 0.5, "control_grows_with_exposure": True},
        {"name": "f", "scaling": "floor", "sigma": 0.2, "control_grows_with_exposure": False},
        {"name": "m", "scaling": "mixed", "a": 0.1, "b": 0.4, "control_grows_with_exposure": True}]})


def _exposure_composition(tc):
    import project_uncertainty as pu
    for k1, k2 in ((2.0, 3.0), (0.5, 8.0), (10.0, 10.0)):
        model = _model()
        direct = pu.project(model, k1 * k2)
        at1 = {"stat": model["stat"] / math.sqrt(k1), "systematics": [
            dict(s, sigma=pu.systematic_at(s, k1)) if s["scaling"] != "mixed" else
            dict(s, b=s["b"] / math.sqrt(k1) if s["grows"] else s["b"]) for s in model["systematics"]]}
        two = pu.project(at1, k2)
        _close(tc, direct["total"], two["total"], REL, f"k1={k1} k2={k2}")


def _splits(c=1.0, ids=("a", "b", "c"), order=(0, 1, 2)):
    vals = [[1.0, 2.1, 2.9], [1.2, 1.8, 3.3], [0.9, 2.2, 3.1]]
    covs = [[[0.04, 0.01, 0.0], [0.01, 0.05, 0.01], [0.0, 0.01, 0.06]],
            [[0.03, 0.0, 0.0], [0.0, 0.04, 0.005], [0.0, 0.005, 0.05]],
            [[0.05, 0.01, 0.0], [0.01, 0.04, 0.0], [0.0, 0.0, 0.07]]]
    rows = [{"id": ids[i], "values": [c * v for v in vals[i]], "covariance": [[c * c * x for x in r] for r in covs[i]]}
            for i in order]
    return rows


def _split(rows):
    import split_consistency as sc
    return sc.analyse(rows, [])


def _split_permutation(tc):
    base = _split(_splits())
    perm = _split(_splits(order=(2, 0, 1)))
    _close(tc, base["overall"]["chi2"], perm["overall"]["chi2"], LINALG, "overall chi2")
    pairs = {frozenset((p["a"], p["b"])): p["chi2"] for p in base["pairs"]}
    for p in perm["pairs"]:
        _close(tc, pairs[frozenset((p["a"], p["b"]))], p["chi2"], LINALG, f"pair {p['a']}-{p['b']}")


def _split_rescaling(tc):
    base = _split(_splits())
    for c in (1e-3, 7.0, 1e4):
        r = _split(_splits(c=c))
        _close(tc, base["overall"]["chi2"], r["overall"]["chi2"], LINALG, f"c={c} chi2")
        _close(tc, base["overall"]["p_asymptotic"], r["overall"]["p_asymptotic"], LINALG, f"c={c} p")
        for m0, m1 in zip(base["overall"]["common_value"], r["overall"]["common_value"]):
            _close(tc, c * m0, m1, LINALG, f"c={c} common value")


def _split_renaming(tc):
    base = _split(_splits())
    ren = {"a": "run-2016", "b": "run-2017", "c": "run-2018"}
    r = _split(_splits(ids=tuple(ren.values())))
    _close(tc, base["overall"]["chi2"], r["overall"]["chi2"], REL, "chi2")
    for p, q in zip(base["pairs"], r["pairs"]):
        tc.assertEqual((ren[p["a"]], ren[p["b"]]), (q["a"], q["b"]))
        _close(tc, p["chi2"], q["chi2"], REL, "pair chi2")


def _pdf_permutation(tc):
    import pdf_reweighting as pr
    chi2 = [52.0, 61.5, 48.2, 70.1, 55.5, 49.9, 58.3, 66.0, 51.2, 47.7]
    perm = [3, 7, 0, 9, 1, 5, 2, 8, 6, 4]
    for form in ("giele-keller", "nnpdf"):
        w = pr.weights(chi2, 40, form)
        wp = pr.weights([chi2[i] for i in perm], 40, form)
        _close(tc, pr.neff(w), pr.neff(wp), REL, f"{form} neff")
        for i, j in enumerate(perm):
            _close(tc, w[j], wp[i], REL, f"{form} weight {j}")


def _fc_count_increment(tc):
    from core.stats import poisson_diagnostics as pd
    prev = None
    for n in range(0, 6):
        up = pd.fc_interval(n, 1.0, 0.90, 0.05)["upper"]
        if prev is not None:   # the upper end is a grid point (step 0.05): non-decreasing on the grid
            tc.assertGreaterEqual(up, prev - 1e-12, f"n={n}")
        prev = up


def _profile_significance_count_increment(tc):
    from core.stats import likelihood_limits as ll
    for b, sig in ((3.0, 0.0), (5.0, 1.0)):
        prev = None
        for n in range(0, 20):
            p = ll.profile_significance(n, b, sig, 100, 1)["p_value_half_chi2_asymptotic"]
            if prev is not None:
                tc.assertLessEqual(p, prev + 1e-12, f"n={n} b={b}")
            prev = p


def _profile_cls_count_increment(tc):
    """The observed limit is a toy estimate: the upper end of the MC range at n + 1 is not below the lower end at n
    (the ranges are the tool's own Monte Carlo uncertainty of the limit)."""
    from core.stats import likelihood_limits as ll
    prev = None
    for n in range(0, 6):
        r = ll.profile_cls(n, 2.0, 0.5, 0.95, 200, 0, 1)
        lo, hi = r["observed_limit_mc_range"]
        if prev is not None and hi is not None and prev is not None:
            tc.assertGreaterEqual(hi, prev - 1e-9, f"n={n}")
        prev = lo if lo is not None else r["observed_upper_limit"]


def _shape_significance_count_increment(tc):
    """No nuisance: dq0/dn_i = 2 ln(nu_i(mu_hat) / b_i) >= 0 for mu_hat >= 0 (envelope theorem), so one more event in
    a signal bin does not decrease q0."""
    from core.stats import likelihood_limits as ll
    prev = None
    for n in range(0, 25, 3):
        doc = {"bins": [{"n": n, "b": 4.0, "s": 3.0}, {"n": 6, "b": 6.0, "s": 0.5}]}
        q = ll.shape_significance(doc, 0, 1)["q0_observed"]
        if prev is not None:
            tc.assertGreaterEqual(q, prev - 1e-9, f"n={n}")
        prev = q


def _c90_rescaling(tc):
    import copy as _copy
    import modulation_series_fit as tool
    from tests.core.test_properties_step0 import c90_table
    d, truth = c90_table()
    start = {"transition_days": 600.0, "t_half_days": 0.0}
    f = tool.c90_fit(d, truth["mean"], start)
    for c in (1e-3, 4.0):
        e = _copy.copy(d)
        e.y, e.sigma = d.y * c, d.sigma * c
        g = tool.c90_fit(e, e.y, start)
        tc.assertTrue(g["converged"])
        _close(tc, f["stage1"]["transition_days"], g["stage1"]["transition_days"], 1e-6, f"c={c} transition")
        _close(tc, f["stage2"]["rho"], g["stage2"]["rho"], 1e-6, f"c={c} rho")
        for a, b in zip(f["bins"], g["bins"]):
            _close(tc, c * a["r0"], b["r0"], 1e-6, f"c={c} r0")
            _close(tc, a["c"], b["c"], 1e-6, f"c={c} C")


def _ratio_cov_reordering(tc):
    from core.stats import statistical_toys as stt
    num, den, perm = [100.0, 50.0, 80.0, 30.0], [300.0, 200.0, 250.0, 90.0], [2, 0, 3, 1]
    a = stt.ratio_cov({"numerator": num, "denominator": den, "systematics": []}, 300, 1)
    b = stt.ratio_cov({"numerator": [num[i] for i in perm], "denominator": [den[i] for i in perm], "systematics": []},
                      300, 1)
    for k, i in enumerate(perm):
        _close(tc, a["nominal_ratio"][i], b["nominal_ratio"][k], REL, f"bin {i}")
    _close(tc, a["weighted_mean_ratio"], b["weighted_mean_ratio"], REL, "weighted mean")


def _bayes_chain_permutation(tc):
    import numpy as np
    import bayes_diagnostics as bd
    x = np.random.default_rng(7).normal(size=(4, 600))
    x[1] += 0.4
    a = bd.diagnose({"x": x.tolist()}, [0.1, 0.5, 0.9], 1.01, 100)
    b = bd.diagnose({"x": x[[3, 1, 0, 2]].tolist()}, [0.1, 0.5, 0.9], 1.01, 100)
    tc.assertEqual(a["status"], b["status"])
    for key in ("rhat", "ess_bulk", "ess_tail"):
        _close(tc, a["parameters"]["x"][key], b["parameters"]["x"][key], REL, key)


def _simcal_permutation(tc):
    import json
    import random
    from core.simcal import chain
    for name in ("ecal", "rich", "tracker"):
        contract = json.loads((ROOT / "core" / "simcal" / "data" / f"{name}.json").read_text())["contract"]
        perm = json.loads(json.dumps(contract))
        rng = random.Random(3)
        rng.shuffle(perm["stage_graph"]["nodes"])
        rng.shuffle(perm["stage_graph"]["edges"])
        tc.assertEqual(chain.check_graph(contract["stage_graph"]), chain.check_graph(perm["stage_graph"]))
        a, b = chain.p4(contract), chain.p4(perm)
        tc.assertEqual((a["status"], sorted(map(str, a["unconstrainable"]))),
                       (b["status"], sorted(map(str, b["unconstrainable"]))), name)


def _lee_inputs(extra):
    import numpy as np
    x = np.linspace(0.5, 19.5, 20)
    b = 30.0 * np.exp(-x / 10.0)
    n = np.round(b).astype(float)
    n[9] += extra
    grid = np.linspace(2.0, 18.0, 9)
    t = np.exp(-0.5 * ((x[None, :] - grid[:, None]) / 1.0) ** 2)
    return b, n, grid, t / t.sum(axis=1, keepdims=True)


def _lee_count_increment(tc):
    """Same seed, so the same toys: a larger observed maximum q0 is exceeded by no more toys (brute) and gives a smaller
    upcrossing extrapolation (gross-vitells)."""
    import look_elsewhere as le
    prev = None
    for extra in (4, 6, 8, 10):
        b, n, grid, t = _lee_inputs(extra)
        br = le.brute(b, n, grid, t, "m", 400, 5)["global"]
        gv = le.gross_vitells(b, n, grid, t, "m", 200, 5, 0.5)["global"]
        pb = br["global_p"] if br["global_p"] is not None else 0.0
        if prev is not None:
            tc.assertLessEqual(pb, prev[0] + 1e-12, f"brute extra={extra}")
            tc.assertLessEqual(gv["global_p"], prev[1] + 1e-12, f"gv extra={extra}")
        prev = (pb, gv["global_p"])


def _gof_reordering(tc):
    import sensitivity_and_gof as sg
    obs, bkg, sig = [12, 30, 25, 9, 4, 18], [10.0, 28.0, 27.0, 11.0, 5.0, 16.0], [1.0, 2.0, 3.0, 2.0, 1.0, 0.5]
    perm = [4, 2, 0, 5, 1, 3]
    a, _ = sg.gof({"observed": obs, "templates": {"b": bkg, "s": sig}}, 200, 1)
    b, _ = sg.gof({"observed": [obs[i] for i in perm], "templates": {"b": [bkg[i] for i in perm],
                                                                     "s": [sig[i] for i in perm]}}, 200, 1)
    _close(tc, a["observed"], b["observed"], 1e-8, "deviance")
    _close(tc, a["asymptotic_reference"]["p_value"], b["asymptotic_reference"]["p_value"], 1e-8, "asymptotic p")


def _combine_permutation(tc):
    import combine_measurements as cm
    from tests.core.test_fault_injection import _combine_doc
    doc = _combine_doc(0.3)
    doc["datasets"][1]["values"] = [11.2]
    doc["joint_covariance"] = [[1.0, 0.3], [0.3, 2.0]]
    rev = _combine_doc(0.3)
    rev["datasets"] = list(reversed(doc["datasets"]))
    rev["joint_covariance"] = [[2.0, 0.3], [0.3, 1.0]]
    a, b = cm.combine(doc), cm.combine(rev)
    tc.assertEqual((a["status"], b["status"]), ("combined", "combined"))
    _close(tc, a["values"][0], b["values"][0], REL, "combined value")
    _close(tc, a["covariance"][0][0], b["covariance"][0][0], REL, "variance")
    _close(tc, a["chi2"], b["chi2"], REL, "chi2")


def _unfold_scan_reordering(tc):
    """Truth and reco bins permuted together: D'Agostini with a flat start is equivariant, but the toys draw the reco
    bins in another order, so the bias agrees within four Monte Carlo errors of the toy mean (spread / sqrt(toys))."""
    from core.stats import statistical_toys as stt
    r = [[0.6, 0.2, 0.0], [0.2, 0.5, 0.2], [0.0, 0.2, 0.6]]
    truth, perm, toys = [1000.0, 600.0, 200.0], [2, 0, 1], 400
    rp = [[r[i][j] for j in perm] for i in perm]
    a = stt.unfold_scan({"response": r, "truth": truth, "max_iterations": 5}, toys, 1)
    b = stt.unfold_scan({"response": rp, "truth": [truth[j] for j in perm], "max_iterations": 5}, toys, 2)
    for x, y in zip(a["scan"], b["scan"]):
        tol = 4.0 * max(x["rms_relative_spread"], y["rms_relative_spread"]) / math.sqrt(toys)
        tc.assertLessEqual(abs(x["rms_relative_bias"] - y["rms_relative_bias"]), tol, x["iterations"])


def _closure_reordering(tc):
    """TSVD truncation keeps the largest singular values of the Poisson-weighted response, which a simultaneous
    permutation of truth and reco bins leaves unchanged: the noise-free closure bias is permutation invariant."""
    from core.stats import unfolding_diagnostics as ud
    from tests.core.test_stats_unfolding_diagnostics import make_doc
    doc = make_doc(test_tilt=0.4)
    perm = [2, 0, 3, 1]
    p = dict(doc)
    p["response"] = [[doc["response"][i][j] for j in perm] for i in perm]
    for key in ("truth", "test_truth", "mc_events_per_truth_bin"):
        p[key] = [doc[key][j] for j in perm]
    p.pop("truth_edges", None)
    q = dict(doc)
    q.pop("truth_edges", None)
    a, b = ud.closure(q, "tsvd", 3, 50, 1), ud.closure(p, "tsvd", 3, 50, 1)
    _close(tc, a["closure_rms_relative_bias"], b["closure_rms_relative_bias"], 1e-8, "closure bias")
    for k, j in enumerate(perm):
        _close(tc, a["closure_relative_bias_per_bin"][j], b["closure_relative_bias_per_bin"][k], 1e-8, f"bin {j}")


def _tail_rescaling(tc):
    """The variable in other units (x -> c x, every edge and region boundary alike): exponential and power-law shapes
    are closed under it, so the signal-region predictions are unchanged (1e-5 relative: fitted, not closed form)."""
    import tail_extrapolation as tx
    from tests.skills.hep_statistics.test_tail_extrapolation import EDGES, doc
    counts = [round(20000.0 * (math.exp(-0.05 * (a - 100)) - math.exp(-0.05 * (b - 100))))
              for a, b in zip(EDGES[:-1], EDGES[1:])]
    base = doc(counts)
    a = tx.analyse(base)
    c = 1e-3
    scaled = dict(base, edges=[c * e for e in base["edges"]], max_extrapolation=c * base["max_extrapolation"])
    for key in ("control_region", "validation_region", "signal_region"):
        scaled[key] = [c * v for v in base[key]]
    b = tx.analyse(scaled)
    tc.assertEqual((a["failed"], b["failed"]), (False, False))
    for m in base["models"]:
        _close(tc, a["models"][m]["signal_region"]["prediction"], b["models"][m]["signal_region"]["prediction"],
               1e-5, m)


def _result_artifact_ledger_order(tc):
    import io
    import json
    import tempfile
    from contextlib import redirect_stdout
    import result_artifact as ra
    from contracts.validate import publication_gate
    items = [{"name": n, "source": "applicability:test", "result": r, "action": a, "evidence": {}}
             for n, r, a in (("asymptotic-counts", "pass", "none"), ("fit-converged", "pass", "none"),
                             ("toy-failure-rate", "fail", "warned"))]
    outs = []
    with tempfile.TemporaryDirectory() as workdir:
        for k, ledger in enumerate((items, list(reversed(items)))):
            src, out = Path(workdir) / f"cli{k}.json", Path(workdir) / f"res{k}.json"
            src.write_text(json.dumps({"status": "ok", "observed_upper_limit": 3.0, "assumption_ledger": ledger}))
            with redirect_stdout(io.StringIO()):
                code = ra.main(["--cli-output", str(src), "--poi", "mu", "--construction", "asymptotic",
                                "--test-statistic", "q_mu_tilde", "--label", "synthetic", "--artifact-id",
                                "synthetic-t2", "--out", str(out)])
            tc.assertEqual(code, 0)
            outs.append(json.loads(out.read_text()))
    key = lambda it: json.dumps(it, sort_keys=True)  # noqa: E731
    tc.assertEqual(sorted(map(key, outs[0]["extension"]["assumption_ledger"])),
                   sorted(map(key, outs[1]["extension"]["assumption_ledger"])))
    tc.assertEqual(publication_gate(outs[0])["status"], publication_gate(outs[1])["status"])


CASES = [
    Case("t2-cls-limit-count-increment", "count-increment", _cls_count_increment),
    Case("t2-li-ma-count-increment", "count-increment", _li_ma_count_increment),
    Case("t2-cls-limit-background-increment", "background-increment", _cls_background_increment),
    Case("t2-split-consistency-permutation", "input-order-permutation", _split_permutation, needs=("numpy", "scipy")),
    Case("t2-pdf-reweighting-permutation", "input-order-permutation", _pdf_permutation, needs=("numpy",)),
    Case("t2-li-ma-region-swap", "region-label-swap", _li_ma_swap),
    Case("t2-split-consistency-unit-rescaling", "unit-rescaling", _split_rescaling, needs=("numpy", "scipy")),
    Case("t2-projection-exposure-composition", "exposure-composition", _exposure_composition),
    Case("t2-efficiency-success-failure-swap", "success-failure-swap", _efficiency_swap),
    Case("t2-split-consistency-renaming", "identifier-renaming", _split_renaming, needs=("numpy", "scipy")),
    Case("t2-fc-interval-count-increment", "count-increment", _fc_count_increment),
    Case("t2-profile-significance-count-increment", "count-increment", _profile_significance_count_increment),
    Case("t2-profile-cls-count-increment", "count-increment", _profile_cls_count_increment),
    Case("t2-shape-significance-count-increment", "count-increment", _shape_significance_count_increment),
    Case("t2-c90-fit-unit-rescaling", "unit-rescaling", _c90_rescaling, needs=("numpy", "scipy")),
    Case("t2-ratio-cov-bin-reordering", "bin-reordering", _ratio_cov_reordering),
    Case("t2-bayes-diagnose-chain-permutation", "input-order-permutation", _bayes_chain_permutation, needs=("numpy",)),
    Case("t2-simcal-chain-permutation", "input-order-permutation", _simcal_permutation),
    Case("t2-look-elsewhere-count-increment", "count-increment", _lee_count_increment, needs=("numpy",)),
    Case("t2-gof-bin-reordering", "bin-reordering", _gof_reordering, needs=("numpy", "scipy")),
    Case("t2-combine-permutation", "input-order-permutation", _combine_permutation, needs=("numpy",)),
    Case("t2-unfold-scan-bin-reordering", "bin-reordering", _unfold_scan_reordering),
    Case("t2-closure-bin-reordering", "bin-reordering", _closure_reordering),
    Case("t2-tail-extrapolation-unit-rescaling", "unit-rescaling", _tail_rescaling, needs=("numpy", "scipy")),
    Case("t2-result-artifact-ledger-order", "input-order-permutation", _result_artifact_ledger_order),
]

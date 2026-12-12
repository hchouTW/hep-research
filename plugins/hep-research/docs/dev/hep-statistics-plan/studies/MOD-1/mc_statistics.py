"""MOD-1 study mc_statistics: toy coverage and POI-variance accuracy of the effective likelihood with finite MC
templates, agreement with the full Barlow-Beeston likelihood at moderate MC statistics (MC/data equivalent-count
ratio k = 0.5), the naive fit as the negative control, and the large-MC limit as an extra check (task spec Part B
section 6.4 MOD-1 acceptance; R2 acceptance rules). Development record (source repository only).

Every item is one toy index j with generator random.Random(toy_ensemble.toy_seed(seed, j)); it draws, in this order,
the three configurations of the preregistration (8 bins; signal template p_s,i = (i + 1) / 36, background
p_b,i = (8 - i) / 36; true yields Y_s = Y_b = 1500, mu_true = 1):
  U  unweighted MC: per template M = mc_events generated events spread over the bins multinomially with p (sequential
     conditional binomials, random.binomialvariate), mc_events = M; then the data n_i ~ Poisson(sum_j Y_j p_ji);
  W  weighted MC: the same M events per template, each with a weight ~ Uniform(w_lo, w_hi) drawn bin by bin (sum w
     and sum w^2 per bin); mc_events = the generated total weight (sum over all bins); then the data;
  L  as U with the large MC size.
The MC of every toy is a fresh simulated sample (the templates fluctuate as well as the data). Fits with
core/stats/template_fit.py as its CLI runs them: U and L bb_fit (naive and full Barlow-Beeston) and eff_fit (effective
likelihood); W wbb_fit (effective-count Barlow-Beeston) and eff_fit. The POI is the signal yield.

Counted (additive only), per configuration and method (eff, bb or wbb, naive): runs; failed (outcome not-converged or
infeasible, or no Hessian error); covered (|Y_hat - Y_s| <= sigma_hat, failed counted as not covering); over the
converged fits with an error, n and the sums of d, d^2, d^3, d^4 (d = Y_hat - Y_s), v, v^2, v d, v d^2
(v = sigma_hat^2), which give the toy variance, the mean reported variance and the delta-method error of their ratio.

Every tolerance is read from a key of the preregistration (REQUIRED_KEYS); a missing key stops the script before any
computation.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

from core.stats import template_fit as tf  # noqa: E402
from core.stats.statistical_toys import poisson_draw  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

REQUIRED_KEYS = ("study", "items", "chunk_size", "chunks", "seed", "family_alpha", "beta", "coverage_level",
                 "coverage_delta", "binomial_error_max", "tau_approx", "max_failed_fraction", "control_margin_z",
                 "bins", "true_yields", "configurations", "coverage_tests", "approximation_tests",
                 "negative_controls", "large_mc_tests")
METHODS = {"U": ("eff", "bb", "naive"), "W": ("eff", "wbb", "naive"), "L": ("eff", "bb", "naive")}
SUMS = ("n", "d", "d2", "d3", "d4", "v", "v2", "vd", "vd2")


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"the preregistration lacks {missing}")
    if set(prereg["configurations"]) != set(METHODS):
        raise SystemExit("configurations are U, W and L")
    for fam in ("coverage_tests", "approximation_tests", "negative_controls", "large_mc_tests"):
        for t in prereg[fam]:
            if t["configuration"] not in METHODS or t["method"] not in METHODS[t["configuration"]]:
                raise SystemExit(f"unknown test {t}")


def templates(prereg: dict):
    b = prereg["bins"]
    return [[(i + 1) / 36 for i in range(b)], [(b - i) / 36 for i in range(b)]]


def empty(prereg: dict) -> dict:
    out = {}
    for conf, methods in METHODS.items():
        for m in methods:
            out[f"{conf}_{m}_runs"] = 0
            out[f"{conf}_{m}_failed"] = 0
            out[f"{conf}_{m}_covered"] = 0
            for s in SUMS:
                out[f"{conf}_{m}_sum_{s}"] = 0.0
    return out


def multinomial(rng: random.Random, n: int, p) -> list:
    """Counts of n events over the bins with probabilities p (sequential conditional binomials)."""
    out, left, rest = [], n, 1.0
    for q in p[:-1]:
        k = rng.binomialvariate(left, min(1.0, q / rest)) if left > 0 and rest > 0 else 0
        out.append(k)
        left -= k
        rest -= q
    out.append(left)
    return out


def draw(prereg: dict, conf: str, rng: random.Random, p) -> dict:
    c = prereg["configurations"][conf]
    ys = prereg["true_yields"]
    b = prereg["bins"]
    tmpl, mc_events = {}, {}
    for name, pj in zip(("sig", "bkg"), p):
        counts = multinomial(rng, c["mc_events"], pj)
        if c["weights"] == "unit":
            tmpl[name] = counts
            mc_events[name] = c["mc_events"]
        else:
            sw, s2 = [0.0] * b, [0.0] * b
            for i in range(b):
                for _ in range(counts[i]):
                    w = rng.uniform(c["w_lo"], c["w_hi"])
                    sw[i] += w
                    s2[i] += w * w
            tmpl[name] = {"sumw": sw, "sumw2": s2}
            mc_events[name] = math.fsum(sw)
    counts = [poisson_draw(rng, ys["sig"] * p[0][i] + ys["bkg"] * p[1][i]) for i in range(b)]
    return {"data": counts, "templates": tmpl, "mc_events": mc_events}


def _fit_block(res: dict, key: str):
    """(yield, error) of the signal from a template_fit result block, or None when the fit failed."""
    blk = res.get(key)
    if not blk:
        return None
    if blk["diagnostics"]["outcome"] in tf.FAILED_OUTCOMES or blk["sig"]["error"] is None:
        return None
    return blk["sig"]["yield"], blk["sig"]["error"]


def fits(conf: str, doc: dict) -> dict:
    out = {}
    try:
        e = tf.eff_fit(doc)
        out["eff"] = _fit_block(e, "effective_likelihood")
    except tf.ToyError:
        out["eff"] = None
    try:
        other = tf.bb_fit(doc) if conf in ("U", "L") else tf.wbb_fit(doc)
        out["bb" if conf in ("U", "L") else "wbb"] = _fit_block(other, "barlow_beeston")
        out["naive"] = _fit_block(other, "naive")
    except tf.ToyError:
        out["bb" if conf in ("U", "L") else "wbb"] = None
        out["naive"] = None
    return out


def toy(prereg: dict, j: int, out: dict) -> None:
    rng = random.Random(toy_seed(prereg["seed"], j))
    p = templates(prereg)
    ytrue = prereg["true_yields"]["sig"]
    for conf in ("U", "W", "L"):
        res = fits(conf, draw(prereg, conf, rng, p))
        for m in METHODS[conf]:
            k = f"{conf}_{m}"
            out[k + "_runs"] += 1
            r = res.get(m)
            if r is None:
                out[k + "_failed"] += 1
                continue
            y, s = r
            d, v = y - ytrue, s * s
            out[k + "_covered"] += int(abs(d) <= s)
            for name, val in (("n", 1.0), ("d", d), ("d2", d * d), ("d3", d ** 3), ("d4", d ** 4), ("v", v),
                              ("v2", v * v), ("vd", v * d), ("vd2", v * d * d)):
                out[f"{k}_sum_{name}"] += val


def run(prereg: dict, start: int, stop: int) -> dict:
    check_prereg(prereg)
    if not 0 <= start < stop <= prereg["items"]:
        raise SystemExit("need 0 <= start < stop <= items")
    out = empty(prereg)
    for j in range(start, stop):
        toy(prereg, j, out)
    return out


def variance_ratio(merged: dict, key: str):
    """(Delta = mean(v) / var_toy(d) - 1, delta-method standard error of Delta, n) from the additive sums."""
    g = lambda s: merged[f"{key}_sum_{s}"]  # noqa: E731
    n = g("n")
    if n < 10:
        return None, None, n
    m1, m2, m3, m4 = g("d") / n, g("d2") / n, g("d3") / n, g("d4") / n
    ev, ev2, evd, evd2 = g("v") / n, g("v2") / n, g("vd") / n, g("vd2") / n
    var = (m2 - m1 * m1) * n / (n - 1)
    mu4 = m4 - 4 * m1 * m3 + 6 * m1 * m1 * m2 - 3 * m1 ** 4
    sig2 = m2 - m1 * m1
    var_v = ev2 - ev * ev
    cov = (evd2 - 2 * m1 * evd + m1 * m1 * ev) - ev * sig2
    ratio = ev / var
    rel2 = var_v / (n * ev * ev) + (mu4 - sig2 * sig2) / (n * sig2 * sig2) - 2 * cov / (n * ev * sig2)
    return ratio - 1.0, ratio * math.sqrt(max(rel2, 0.0)), n


def verdict(prereg: dict, merged: dict) -> dict:
    check_prereg(prereg)
    z = lambda m: NormalDist().inv_cdf(1 - prereg["family_alpha"] / m)  # noqa: E731
    zb = NormalDist().inv_cdf(1 - prereg["beta"])
    tau = prereg["tau_approx"]
    reasons, rows, ok = [], [], True
    for k in [f"{c}_{m}" for c, ms in METHODS.items() for m in ms]:
        if merged[k + "_runs"] != prereg["items"]:
            reasons.append(f"{k}: {merged[k + '_runs']} runs, not {prereg['items']}")
        if merged[k + "_failed"] > prereg["max_failed_fraction"] * prereg["items"]:
            reasons.append(f"{k}: failed fraction {merged[k + '_failed'] / prereg['items']:.4f} above the limit")
    # family 1: coverage (section 7.1 CMB-2 pattern)
    mc = len(prereg["coverage_tests"])
    thr = prereg["coverage_level"] - prereg["coverage_delta"]
    for t in prereg["coverage_tests"]:
        k = f"{t['configuration']}_{t['method']}"
        n = merged[k + "_runs"]
        c = merged[k + "_covered"] / n
        se = math.sqrt(c * (1 - c) / n)
        passed = c >= thr
        ok &= passed
        if se > prereg["binomial_error_max"]:
            reasons.append(f"{k}: binomial error {se:.4f} above the maximum")
        rows.append({"family": "coverage", "test": k, "coverage": c, "binomial_error": se, "threshold": thr,
                     "m": mc, "pass": passed})
    # family 2: the R1 approximation rule on the reported POI variance, with the negative controls
    ma = len(prereg["approximation_tests"])
    za = z(2 * ma)
    for t in prereg["approximation_tests"]:
        k = f"{t['configuration']}_{t['method']}"
        delta, sd, n = variance_ratio(merged, k)
        if delta is None:
            reasons.append(f"{k}: too few converged fits")
            continue
        passed = abs(delta) <= tau + za * sd
        ok &= passed
        if (za + zb) * sd > tau:
            reasons.append(f"{k}: power condition (z + z_beta) sigma_comb = {(za + zb) * sd:.4f} > tau")
        rows.append({"family": "approximation", "test": k, "delta": delta, "sigma_comb": sd, "n": n,
                     "bound": tau + za * sd, "m": ma, "pass": passed})
    for t in prereg["negative_controls"]:
        k = f"{t['configuration']}_{t['method']}"
        delta, sd, n = variance_ratio(merged, k)
        if delta is None:
            reasons.append(f"{k}: too few converged fits (control)")
            continue
        rejected = abs(delta) > tau + za * sd
        need = tau + (za + prereg["control_margin_z"]) * sd
        if abs(delta) < need:
            reasons.append(f"{k}: control error {abs(delta):.4f} below the requirement {need:.4f}")
        ok &= rejected
        rows.append({"family": "negative-control", "test": k, "delta": delta, "sigma_comb": sd, "n": n,
                     "bound": tau + za * sd, "requirement": need, "rejected": rejected})
    # family 3: large-MC limit (extra check, no control)
    ml = len(prereg["large_mc_tests"])
    zl = z(2 * ml)
    for t in prereg["large_mc_tests"]:
        k = f"{t['configuration']}_{t['method']}"
        delta, sd, n = variance_ratio(merged, k)
        if delta is None:
            reasons.append(f"{k}: too few converged fits")
            continue
        passed = abs(delta) <= tau + zl * sd
        ok &= passed
        rows.append({"family": "large-mc", "test": k, "delta": delta, "sigma_comb": sd, "n": n,
                     "bound": tau + zl * sd, "m": ml, "pass": passed})
    # descriptive: mean reported variance of the effective likelihood over that of the Barlow-Beeston fit
    desc = {}
    for conf, other in (("U", "bb"), ("W", "wbb"), ("L", "bb")):
        a, b = merged[f"{conf}_eff_sum_v"], merged[f"{conf}_{other}_sum_v"]
        na, nb = merged[f"{conf}_eff_sum_n"], merged[f"{conf}_{other}_sum_n"]
        if na and nb:
            desc[f"{conf}_eff_over_{other}_mean_variance"] = (a / na) / (b / nb)
    label = "inconclusive" if reasons else ("pass" if ok else "fail")
    return {"study": prereg["study"], "verdict": label, "inconclusive_reasons": reasons, "rows": rows,
            "descriptive": desc}


def main(argv=None) -> int:
    ap_ = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap_.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    args = ap_.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.command == "run":
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    res = verdict(prereg, merged.get("counts", merged))
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

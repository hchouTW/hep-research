"""TST-5 study ec_2d: the Vitells-Gross Euler-characteristic expansion of the global p-value of a 2D scan against
brute-force toys, by the R1 approximation rule, with the s = 1 form on a chi2_2 field as the negative control (task spec
Part B section 6.3 TST-5, acceptance). Development record (source repository only). Configuration: ec_2d.prereg.json.

The oracle is a stationary Gaussian random field with analytically known N1 and N2 (spec Appendix C). Every item is one
toy index i with its own generator, numpy default_rng(toy_ensemble.toy_seed(seed, i)), drawing in this order:
  rectangle: white noise on a (size + 2 pad)^2 grid, twice (X1, X2), smoothed by a Gaussian kernel of width `width`
             grid units (FFT) and cropped to size x size (not periodic), scaled to unit variance;
  torus:     white noise on a torus^2 grid, twice (Y1, Y2), smoothed the same way and kept periodic.
Fields: chi2_1 = X1^2, chi2_2 = X1^2 + X2^2, q0 = max(X1, 0)^2 (rectangle) and nc = Y1^2 + Y2^2 (a chi2_2 field on a
torus). Per field the toy contributes its Euler characteristics at the fitting thresholds and whether its maximum
exceeds each preregistered level. The rectangle fields use the tool's own code (core/stats/euler_characteristic.py,
the full rectangle with its boundary); the torus field uses the periodic Euler characteristic (neighbours across the
edges too: periodic_euler_characteristic), so that its domain has no boundary (N1 = 0) and Euler characteristic 0, as
the negative control of the spec asks (a chi2_2 field with N1 = 0 and N2 >= 50). The counts
are additive: n, sums of the Euler characteristics and of their products, the exceedance counts and the sums of the
Euler characteristics over the exceeding toys. They give the expansion (N1, N2 fitted from the mean Euler
characteristics, as the tool does) and the brute-force p at each level, and the exact covariance of the two (the same
toys feed both), so sigma_comb includes the error of N1 and N2.

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

import numpy as np  # noqa: E402

from core.stats import euler_characteristic as ec  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

FIELDS = ("chi2_1", "chi2_2", "q0", "nc")


def kernels(geo: dict):
    """Fourier kernels of the rectangle (padded) and torus grids, with the factor that gives unit variance."""
    out = {}
    for name, tot in (("rect", geo["size"] + 2 * geo["pad"]), ("torus", geo["torus"])):
        k1 = np.fft.fftfreq(tot) * 2 * np.pi
        k2 = np.fft.rfftfreq(tot) * 2 * np.pi
        kern = np.exp(-0.5 * geo["width"] ** 2 * (k1[:, None] ** 2 + k2[None, :] ** 2))
        real = np.fft.irfft2(kern, s=(tot, tot))
        out[name] = (tot, kern / math.sqrt(float(np.sum(real * real))))
    return out


def toy_fields(rng, geo: dict, kern: dict) -> dict:
    """The four fields of one toy (order of the draws fixed: X1, X2 on the padded rectangle, then Y1, Y2)."""
    tot, kr = kern["rect"]
    s, pad = geo["size"], geo["pad"]
    x = np.fft.irfft2(np.fft.rfft2(rng.standard_normal((2, tot, tot))) * kr, s=(tot, tot))[:, pad:pad + s, pad:pad + s]
    tt, kt = kern["torus"]
    y = np.fft.irfft2(np.fft.rfft2(rng.standard_normal((2, tt, tt))) * kt, s=(tt, tt))
    return {"chi2_1": x[0] ** 2, "chi2_2": x[0] ** 2 + x[1] ** 2, "q0": np.maximum(x[0], 0.0) ** 2,
            "nc": y[0] ** 2 + y[1] ** 2}


def periodic_euler_characteristic(mask) -> int:
    """V - E + F of a boolean grid on a torus: neighbours and unit squares also across the edges."""
    m = np.asarray(mask, dtype=bool)
    r1, r2 = np.roll(m, 1, axis=0), np.roll(m, 1, axis=1)
    r12 = np.roll(r1, 1, axis=1)
    return int(m.sum()) - int((m & r1).sum()) - int((m & r2).sum()) + int((m & r1 & r2 & r12).sum())


def keys(prereg: dict) -> list:
    k = len(prereg["fitting_thresholds"])
    out = ["toys"]
    for f in FIELDS:
        out += [f"{f}_ec{j}" for j in range(k)]
        out += [f"{f}_ec{j}x{jj}" for j in range(k) for jj in range(j, k)]
        for t in range(len(prereg["levels"][f])):
            out.append(f"{f}_exc{t}")
            out += [f"{f}_exc{t}_ec{j}" for j in range(k)]
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    geo, thr = prereg["geometry"], prereg["fitting_thresholds"]
    kern = kernels(geo)
    out = dict.fromkeys(keys(prereg), 0)
    k = len(thr)
    for i in range(start, stop):
        rng = np.random.default_rng(toy_seed(prereg["seed"], i))
        flds = toy_fields(rng, geo, kern)
        out["toys"] += 1
        for f in FIELDS:
            q = flds[f]
            euler = periodic_euler_characteristic if f == "nc" else ec.euler_characteristic
            vals = [int(euler(q > u)) for u in thr]
            qmax = float(q.max())
            for j in range(k):
                out[f"{f}_ec{j}"] += vals[j]
                for jj in range(j, k):
                    out[f"{f}_ec{j}x{jj}"] += vals[j] * vals[jj]
            for t, lev in enumerate(prereg["levels"][f]):
                if qmax > lev["u"]:
                    out[f"{f}_exc{t}"] += 1
                    for j in range(k):
                        out[f"{f}_exc{t}_ec{j}"] += vals[j]
    return out


def compare(merged: dict, field: str, t: int, u: float, null: dict, thr: list) -> dict:
    """The expansion with N1, N2 fitted from the merged mean Euler characteristics of `field` (local null `null`),
    against the brute-force p at level u; sigma of the relative difference by the delta method with the exact
    covariance of the per-toy terms (both estimates are means over the same toys)."""
    n = merged["toys"]
    k = len(thr)
    mean = np.array([merged[f"{field}_ec{j}"] / n for j in range(k)])
    second = np.empty((k, k))
    for j in range(k):
        for jj in range(j, k):
            second[j, jj] = second[jj, j] = merged[f"{field}_ec{j}x{jj}"] / n
    cov_ec = (second - np.outer(mean, mean)) * n / (n - 1)     # per-toy covariance of the Euler characteristics
    terms = [ec.euler_terms(x, null) for x in thr]
    rho0 = np.array([a[0] for a in terms])
    design = np.array([[a[1], a[2]] for a in terms])
    lin = np.linalg.inv(design) if k == 2 else np.linalg.solve(design.T @ np.linalg.inv(cov_ec) @ design,
                                                                design.T @ np.linalg.inv(cov_ec))
    coef = lin @ (mean - rho0)
    r0, c1, c2 = ec.euler_terms(u, null)
    grad = np.array([c1, c2]) @ lin                       # p_ec = r0 + grad . (mean_ec - rho0)
    p_ec = r0 + float(c1 * coef[0] + c2 * coef[1])
    kk = merged[f"{field}_exc{t}"]
    p_toy = kk / n
    if kk == 0:
        return {"field": field, "level": u, "null": null, "toys": n, "exceedances": 0, "p_toy": 0.0, "p_euler": p_ec,
                "relative_difference": math.inf, "sigma_rel": math.inf, "n1": float(coef[0]), "n2": float(coef[1])}
    exc_ec = np.array([merged[f"{field}_exc{t}_ec{j}"] / n for j in range(k)])
    cov_ec_exc = (exc_ec - mean * p_toy) * n / (n - 1)    # per-toy covariance of (Euler characteristics, exceedance)
    var_ec = float(grad @ cov_ec @ grad) / n
    var_toy = p_toy * (1 - p_toy) / (n - 1)
    cov = float(grad @ cov_ec_exc) / n
    rel = p_ec / p_toy - 1.0
    # r = p_ec / p_toy: var(r) = var_ec / p_toy^2 + p_ec^2 var_toy / p_toy^4 - 2 p_ec cov / p_toy^3
    var_rel = var_ec / p_toy ** 2 + p_ec ** 2 * var_toy / p_toy ** 4 - 2 * p_ec * cov / p_toy ** 3
    return {"field": field, "level": u, "null": null, "toys": n, "exceedances": kk, "p_toy": p_toy, "p_euler": p_ec,
            "relative_difference": rel, "sigma_rel": math.sqrt(max(var_rel, 0.0)),
            "sigma_rel_independent": math.sqrt(var_ec / p_toy ** 2 + p_ec ** 2 * var_toy / p_toy ** 4),
            "n1": float(coef[0]), "n2": float(coef[1])}


def verdict(prereg: dict, merged: dict) -> dict:
    """R1 approximation rule per comparison: |p_euler / p_toy - 1| <= tau_approx + z sigma_rel (tested forms); the
    negative control must give |relative difference| > tau_approx + z sigma_rel. pass: every tested comparison passes
    and the control is rejected; fail otherwise; inconclusive when the merged toys differ from the preregistered
    count."""
    m = prereg["m"]
    z = NormalDist().inv_cdf(1.0 - prereg["family_alpha"] / (2 * m))
    thr = prereg["fitting_thresholds"]
    rows, ok = [], True
    for f in FIELDS:
        for t, lev in enumerate(prereg["levels"][f]):
            row = compare(merged, f, t, lev["u"], lev["form"], thr)
            row.update(label=lev["label"], role=lev["role"], tau_approx=lev["tau_approx"])
            row["bound"] = lev["tau_approx"] + z * row["sigma_rel"]
            if lev["role"] == "tested":
                row["pass"] = row["exceedances"] > 0 and abs(row["relative_difference"]) <= row["bound"]
            else:
                row["pass"] = row["exceedances"] > 0 and abs(row["relative_difference"]) > row["bound"]
            ok &= row["pass"]
            rows.append(row)
    complete = merged.get("toys") == prereg["items"]
    bias = {r["field"]: r["relative_difference"] for r in rows if r["role"] == "tested" and r["label"].endswith("0.1")}
    return {"study": prereg["study"], "m": m, "z": z, "toys": merged.get("toys"), "rows": rows,
            "bias_at_p_0_1": bias, "verdict": ("pass" if ok else "fail") if complete else "inconclusive"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    args = ap.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.command == "run":
        if not 0 <= args.start < args.stop <= prereg["items"]:
            print(f"range [{args.start}, {args.stop}) outside the {prereg['items']} items", file=sys.stderr)
            return 2
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    merged = merged.get("results") or merged.get("merged") or merged  # batch_campaign merge nests the counts
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

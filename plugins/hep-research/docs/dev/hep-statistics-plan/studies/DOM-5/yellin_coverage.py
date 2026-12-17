"""DOM-5 study yellin_coverage: coverage of the Yellin upper limits of rare_event_limits.py (maximum gap and optimum
interval) in toys with a known background, and their median against the median upper limit of a toy-calibrated
(Neyman) unbinned likelihood ratio with the same spectra and the known background (task spec Part B section 6.8 DOM-5
acceptance). Development record (source repository only).
Every item i is one data set of the configuration whose index range holds i (preregistration "configurations", in
order): numpy.random.default_rng(toy_seed(seed, i)) draws n_s ~ Pois(mu) signal energies exactly from the declared
piecewise-linear spectrum and n_b ~ Pois(b) background energies uniform on the window. The Yellin limits are the
tool's own (unit_positions, max_gap_limit, optimum_interval_limit with the registered calibration). The reference
limit (configurations with "reference": true) is the Neyman construction of q_mu = 2 (NLL(mu) - NLL(mu-hat)) for
mu-hat <= mu (else 0), mu-hat >= 0, NLL(mu) = mu - sum ln(1 + mu w_i) + const, w_i = f_s(E_i) / (b f_b(E_i)), with
pl_toys toys per grid value of the tool's MU_GRID drawn from default_rng(toy_seed(pl_seed, 1000 c + j)) (c the
configuration index, j the grid index); p(mu) = fraction of toys with q >= q_obs; the limit is the linear
interpolation of the first crossing of p = 1 - cl.
Counted (additive only), per configuration: items, and per method (mg, oi, pl where computed): covered (limit >= mu),
noest (no limit: above the grid, a calibration-table mismatch, or the computation raised), for pl also below (excluded
at the lowest grid value: a valid limit below 0.5, ranked lowest), and in reference configurations the histogram bin_K
of the limit in bins of width bin_width (K = floor(limit / width), the last bin collects everything above).
Verdict (every tolerance from a key of the preregistration): see the preregistration's "criteria".
  run --prereg P --start A --stop B --out F   items A <= i < B; writes every key in every chunk
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import importlib.util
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

from core.stats import toy_ensemble as te  # noqa: E402

_ND = NormalDist()
METHODS = ("mg", "oi", "pl")
REQUIRED_KEYS = ("study", "seed", "pl_seed", "pl_toys", "cl", "spectrum", "window", "configurations", "family_alpha",
                 "m", "bin_width", "n_bins", "max_failed_fraction", "items", "chunk_size", "criteria")


def tool():
    spec = importlib.util.spec_from_file_location("dom5_rare_event_limits",
                                                  PLUGIN / "skills" / "hep-statistics" / "scripts" /
                                                  "rare_event_limits.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"preregistration lacks {missing}")
    if sum(c["items"] for c in prereg["configurations"]) != prereg["items"]:
        raise SystemExit("the configurations' items do not add up to items")
    m = sum(len(c["tests"]) for c in prereg["configurations"])
    if m != prereg["m"]:
        raise SystemExit(f"m = {prereg['m']} in the preregistration, but the configurations list {m} tests")


class Setup:
    def __init__(self, prereg: dict, np=None) -> None:
        import numpy
        self.np = np or numpy
        self.R = tool()
        self.cl = prereg["cl"]
        lo, hi = prereg["window"]
        sp = prereg["spectrum"]
        self.spec = self.R.Spectrum(sp["energies"], sp["rates"], (lo, hi))
        self.lo, self.hi = lo, hi
        e, r = self.np.array(sp["energies"], float), self.np.array(sp["rates"], float)
        self.e, self.r = e, r
        mass = 0.5 * (e[1:] - e[:-1]) * (r[1:] + r[:-1])
        self.cum = self.np.concatenate([[0.0], self.np.cumsum(mass)])
        self.cal = self.R.OptimumCalibration(np=self.np)
        self.table = self.R.registered_table(self.cl)
        self.reference_cache: dict = {}
        self.prereg = prereg

    def sample_signal(self, rng, n: int):
        """Exact draws from the piecewise-linear density (segment by mass, then the inverse of its quadratic CDF)."""
        np = self.np
        v = rng.random(n) * self.cum[-1]
        k = np.clip(np.searchsorted(self.cum, v, side="right") - 1, 0, len(self.e) - 2)
        r0, r1, h = self.r[k], self.r[k + 1], self.e[k + 1] - self.e[k]
        c = (v - self.cum[k]) / h            # r0 t + (r1 - r0) t^2 / 2 = c
        a = 0.5 * (r1 - r0)
        disc = np.sqrt(np.maximum(r0 * r0 + 4.0 * a * c, 0.0))
        t = np.where(np.abs(a) > 1e-15, 2.0 * c / (r0 + disc), c / np.maximum(r0, 1e-300))
        return self.e[k] + np.clip(t, 0.0, 1.0) * h

    def dataset(self, rng, mu: float, b: float):
        np = self.np
        ns, nb = rng.poisson(mu), rng.poisson(b)
        sig = self.sample_signal(rng, ns)
        bkg = self.lo + (self.hi - self.lo) * rng.random(nb)
        return np.sort(np.concatenate([sig, bkg]))

    def weights(self, energies, b: float):
        """w = f_s(E) / (b f_b(E)), f_s the normalized spectrum, f_b = 1 / (hi - lo)."""
        fs = self.np.interp(energies, self.e, self.r) / self.spec.total
        return fs * (self.hi - self.lo) / b

    # ------------------------------------------------------------------ reference likelihood ratio
    def _q_many(self, w, mu: float):
        """q_mu for rows of padded weights w (zeros pad): mu-hat by bisection on the decreasing score."""
        np = self.np
        score0 = w.sum(axis=1) - 1.0
        lo = np.zeros(w.shape[0])
        hi = np.maximum(w.shape[1] * 1.0 + 1.0, 1.0) * np.ones(w.shape[0]) * 4.0
        pos = score0 > 0
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            s = (w / (1.0 + mid[:, None] * w)).sum(axis=1) - 1.0
            lo = np.where(s > 0, mid, lo)
            hi = np.where(s > 0, hi, mid)
        mu_hat = np.where(pos, 0.5 * (lo + hi), 0.0)
        nll = lambda m: m - np.log1p(m[:, None] * w).sum(axis=1)  # noqa: E731
        q = 2.0 * (nll(np.full(w.shape[0], mu)) - nll(mu_hat))
        return np.where(mu_hat <= mu, np.maximum(q, 0.0), 0.0)

    def reference_point(self, c: int, j: int, b: float):
        key = (c, j)
        if key not in self.reference_cache:
            np = self.np
            mu = self.R.MU_GRID[j]
            rng = np.random.default_rng(te.toy_seed(self.prereg["pl_seed"], 1000 * c + j))
            k = self.prereg["pl_toys"]
            ns, nb = rng.poisson(mu, size=k), rng.poisson(b, size=k)
            top = max(1, int((ns + nb).max()))
            pos = np.arange(top)[None, :]
            sig_mask = pos < ns[:, None]
            bkg_mask = (pos >= ns[:, None]) & (pos < (ns + nb)[:, None])
            w = np.zeros((k, top))
            w[sig_mask] = self.weights(self.sample_signal(rng, int(ns.sum())), b)
            w[bkg_mask] = self.weights(self.lo + (self.hi - self.lo) * rng.random(int(nb.sum())), b)
            self.reference_cache[key] = np.sort(self._q_many(w, mu))
        return self.reference_cache[key]

    def reference_limit(self, energies, c: int, b: float):
        np = self.np
        w = self.weights(energies, b)[None, :] if len(energies) else np.zeros((1, 1))
        alpha = 1.0 - self.cl
        prev = None
        k = self.prereg["pl_toys"]
        for j, mu in enumerate(self.R.MU_GRID):
            q_obs = float(self._q_many(w, mu)[0])
            toys = self.reference_point(c, j, b)
            p = (k - int(np.searchsorted(toys, q_obs - 1e-12 * max(1.0, q_obs), side="left"))) / k
            if p < alpha:
                if prev is None:
                    return -math.inf     # excluded already at the lowest grid value: below the grid, not a failure
                mu0, p0 = prev
                return mu0 + (mu - mu0) * (p0 - alpha) / (p0 - p)
            prev = (mu, p)
        return None


def empty(prereg: dict) -> dict:
    out = {}
    for cfg in prereg["configurations"]:
        cid = cfg["id"]
        out[f"{cid}/items"] = 0
        for meth in METHODS if cfg.get("reference") else METHODS[:2]:
            out[f"{cid}/{meth}/covered"] = 0
            out[f"{cid}/{meth}/noest"] = 0
            if meth == "pl":
                out[f"{cid}/pl/below"] = 0
            for k in range(prereg["n_bins"] if cfg.get("reference") else 0):
                out[f"{cid}/{meth}/bin_{k:04d}"] = 0
    return out


def _bin(prereg: dict, v: float) -> int:
    return min(prereg["n_bins"] - 1, int(math.floor(v / prereg["bin_width"])))


def config_of(prereg: dict, i: int) -> tuple:
    start = 0
    for c, cfg in enumerate(prereg["configurations"]):
        if i < start + cfg["items"]:
            return c, cfg
        start += cfg["items"]
    raise SystemExit(f"item {i} outside the configurations")


def run(prereg: dict, start: int, stop: int, setup: Setup | None = None) -> dict:
    check_prereg(prereg)
    st = setup or Setup(prereg)
    if st.table is None:
        raise SystemExit("no registered C_max-bar table for this cl")
    counts = empty(prereg)
    for i in range(start, stop):
        c, cfg = config_of(prereg, i)
        cid, mu, b = cfg["id"], cfg["mu"], cfg["b"]
        counts[f"{cid}/items"] += 1
        rng = st.np.random.default_rng(te.toy_seed(prereg["seed"], i))
        energies = st.dataset(rng, mu, b)
        u = st.R.unit_positions([float(x) for x in energies], st.spec)
        limits = {}
        try:
            limits["mg"] = st.R.max_gap_limit(u, st.cl)["upper_limit"]
        except Exception:  # noqa: BLE001  (a failed limit is counted, never dropped)
            limits["mg"] = None
        try:
            r = st.R.optimum_interval_limit(u, st.cl, st.cal, st.table)
            limits["oi"] = r["upper_limit"] if not r["table_mismatch"] else None
        except Exception:  # noqa: BLE001
            limits["oi"] = None
        if cfg.get("reference"):
            try:
                limits["pl"] = st.reference_limit(energies, c, b)
            except Exception:  # noqa: BLE001
                limits["pl"] = None
        for meth, v in limits.items():
            if meth == "pl" and v == -math.inf:
                counts[f"{cid}/pl/below"] += 1
                continue
            if v is None or not math.isfinite(v):
                counts[f"{cid}/{meth}/noest"] += 1
                continue
            counts[f"{cid}/{meth}/covered"] += int(v >= mu)
            if cfg.get("reference"):
                counts[f"{cid}/{meth}/bin_{_bin(prereg, v):04d}"] += 1
    return counts


# ---------------------------------------------------------------------------------------------- verdict
def _quantile_bins(prereg: dict, merged: dict, cid: str, meth: str, n_total: int, noest_high: bool):
    """Values (bin centres) at ranks r (1-based) over all n_total items; 'below' items (pl) rank lowest, no-estimate
    items rank above every value when noest_high and below every value otherwise."""
    w = prereg["bin_width"]
    counts = [merged[f"{cid}/{meth}/bin_{k:04d}"] for k in range(prereg["n_bins"])]
    noest = merged[f"{cid}/{meth}/noest"]
    below = merged.get(f"{cid}/{meth}/below", 0)

    def at(rank: int):
        low = below + (0 if noest_high else noest)
        cum = low
        if rank <= low:
            return -math.inf
        for k, n in enumerate(counts):
            cum += n
            if cum >= rank:
                return (k + 0.5) * w
        return math.inf
    return at


def _order_stat(at, n: int) -> dict:
    """Lower median at rank ceil(n / 2) and the distribution-free interval at ranks n/2 -+ sqrt(n)/2."""
    half = math.sqrt(n) / 2.0
    med = at(math.ceil(n / 2))
    lo, hi = at(max(1, math.floor(n / 2 - half))), at(min(n, math.ceil(n / 2 + half)))
    return {"value": med, "interval": [lo, hi], "sigma": 0.5 * (hi - lo)}


def _grid_step(R, v: float) -> float:
    g = R.MU_GRID
    for a, b in zip(g, g[1:]):
        if a < v <= b + 1e-12:
            return b - a
    return 0.0


def verdict(prereg: dict, merged: dict) -> dict:
    check_prereg(prereg)
    R = tool()
    m, alpha = prereg["m"], prereg["family_alpha"]
    z1 = _ND.inv_cdf(1.0 - alpha / m)
    z2 = _ND.inv_cdf(1.0 - alpha / (2.0 * m))
    cl = prereg["cl"]
    crit = prereg["criteria"]
    sig_cal_oi = math.sqrt(cl * (1.0 - cl) / R.CAL_TOYS)
    w = prereg["bin_width"]
    rows, over_failure = [], []
    for cfg in prereg["configurations"]:
        cid = cfg["id"]
        n = merged[f"{cid}/items"]
        if n == 0:
            raise SystemExit(f"no items for {cid}")
        for meth in METHODS if cfg.get("reference") else METHODS[:2]:
            if merged[f"{cid}/{meth}/noest"] / n > prereg["max_failed_fraction"]:
                over_failure.append(f"{cid}/{meth}")
        for test_id in cfg["tests"]:
            kind, meth = test_id.split(":")
            if kind == "coverage":
                k = merged[f"{cid}/{meth}/covered"]
                point = k / n   # the 2026-12-14 denominator ruling (a): no estimate counts as not covering
                sb = math.sqrt(cl * (1.0 - cl) / n)
                sc = sig_cal_oi if meth == "oi" else 0.0
                bound = cl - z1 * math.sqrt(sb * sb + sc * sc)
                rows.append({"configuration": cid, "test": test_id, "covered": k, "n": n,
                             "noest": merged[f"{cid}/{meth}/noest"], "coverage": point, "sigma_binom": sb,
                             "sigma_cal": sc, "bound": bound, "outcome": "pass" if point >= bound else "fail"})
                continue
            # failed items (noest) bound the medians: ranked below every value and above every value (the 2026-12-14
            # denominator ruling: every item counts); a Yellin limit above the grid is a failure here too
            ys = {h: _order_stat(_quantile_bins(prereg, merged, cid, meth, n, h), n) for h in (False, True)}
            rs = {h: _order_stat(_quantile_bins(prereg, merged, cid, "pl", n, h), n) for h in (False, True)}
            combos = [(ys[a], rs[c]) for a in (False, True) for c in (False, True)]
            if kind == "median-not-below":
                def median_bound(yel, ref):
                    sigma = math.sqrt(yel["sigma"] ** 2 + ref["sigma"] ** 2 + 2.0 * w * w / 12.0)
                    return yel["value"] >= ref["value"] - z1 * sigma, sigma
                res = [median_bound(y, r) for y, r in combos]
                outcome = "pass" if all(ok for ok, _ in res) else ("fail" if not any(ok for ok, _ in res)
                                                                    else "undecided")
                rows.append({"configuration": cid, "test": test_id, "yellin": ys[False], "yellin_noest_high": ys[True],
                             "reference": rs[False], "reference_noest_high": rs[True],
                             "sigma_comb": [sg for _, sg in res], "z": z1, "outcome": outcome})
            else:   # agreement (R1 agreement rule)
                # the optimum interval reports the first excluded grid value (conservative by at most one grid step):
                # that step is the preregistered allowance; its calibration noise enters through the medians' spread
                def agreement_bound(yel, ref):
                    step_y = _grid_step(R, yel["value"]) if meth == "oi" and math.isfinite(yel["value"]) else 0.0
                    sigma = math.sqrt(yel["sigma"] ** 2 + ref["sigma"] ** 2 + 2.0 * w * w / 12.0)
                    delta = yel["value"] - ref["value"]
                    ok = math.isfinite(delta) and abs(delta) <= step_y + z2 * sigma
                    power = math.isfinite(ref["value"]) and \
                        (z2 + crit["z_beta"]) * sigma <= crit["power_tolerance_rel"] * abs(ref["value"])
                    return ok, power, {"delta": delta, "sigma_comb": sigma, "allowance": step_y}
                res = [agreement_bound(y, r) for y, r in combos]
                if not any(ok for ok, _, _ in res):
                    outcome = "fail"
                elif all(ok for ok, _, _ in res):
                    outcome = "pass" if all(pw for _, pw, _ in res) else "underpowered"
                else:
                    outcome = "undecided"
                rows.append({"configuration": cid, "test": test_id, "yellin": ys[False], "yellin_noest_high": ys[True],
                             "reference": rs[False], "reference_noest_high": rs[True], "z": z2,
                             "bounds": [d for _, _, d in res], "power_condition_met": all(pw for _, pw, _ in res),
                             "outcome": outcome})
    if over_failure:
        result = "inconclusive"
    elif any(r["outcome"] == "fail" for r in rows):
        result = "fail"
    elif any(r["outcome"] != "pass" for r in rows):
        result = "inconclusive"
    else:
        result = "pass"
    return {"study": prereg["study"], "verdict": result, "m": m, "z_one_sided": z1, "z_two_sided": z2,
            "tests": rows, "over_failure_limit": over_failure}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    a = p.parse_args(argv)
    prereg = json.loads(Path(a.prereg).read_text(encoding="utf-8"))
    if a.command == "run":
        if not 0 <= a.start < a.stop <= prereg["items"]:
            raise SystemExit("need 0 <= start < stop <= items")
        Path(a.out).write_text(json.dumps(run(prereg, a.start, a.stop), indent=1, sort_keys=True), encoding="utf-8")
        return 0
    merged = json.loads(Path(a.merged).read_text(encoding="utf-8"))
    merged = merged.get("counts", merged)
    print(json.dumps(verdict(prereg, merged), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

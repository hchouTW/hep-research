"""DOM-5 follow-up study yellin_coverage2 (task spec A9.6; designed AFTER the preregistered study yellin_coverage
failed, see the preregistration's "disclosures"): the same 12 tests of the Yellin limits of rare_event_limits.py,
with new seeds, unbinned medians and the reference's own calibration error in sigma_comb. The FAIL of
yellin_coverage is not changed by anything here. Development record (source repository only).
Data sets, the Yellin limits and the reference construction are those of yellin_coverage.py (imported, not copied):
item i of the configuration whose index range holds i draws from default_rng(toy_seed(seed, i)); the reference is
the Neyman construction of the unbinned likelihood ratio with reference_toys[c] toys per grid value of the tool's
MU_GRID from default_rng(toy_seed(pl_seed, 1000 c + j)). Two changes against yellin_coverage, both preregistered:
  - unbinned: every finite limit of a reference configuration is kept (list keys "<id>/<method>/values", merged by
    concatenation in item order), so the medians and their order-statistic intervals use the values themselves;
  - the reference's calibration error: each finite reference limit L also stores the secant slope |p(mu_a) - p(mu_b)|
    / (mu_b - mu_a) of its p-value, mu_a the largest grid value <= 0.9 L (at least the first), mu_b the smallest grid
    value >= 1.1 L (at most the last) ("<id>/pl/slopes"); sigma_cal_ref = sqrt(alpha (1 - alpha) / k) / s, s the
    median slope, k the configuration's reference_toys, alpha = 1 - cl. It enters sigma_comb of the
    median and agreement tests. All items of a configuration share one calibration, so this error is common to them
    and is not reduced by the number of items.
Counted per configuration: items; per method covered (limit >= mu) and noest (no limit); for pl also below (excluded
at the lowest grid value: ranked lowest). Verdict: see the preregistration's "criteria".
  run --prereg P --start A --stop B --out F   items A <= i < B; writes every key in every chunk
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent


def _base():
    spec = importlib.util.spec_from_file_location("dom5_yellin_coverage", HERE / "yellin_coverage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


base = _base()
te = base.te
_ND = NormalDist()
METHODS = base.METHODS
REQUIRED_KEYS = ("study", "seed", "pl_seed", "cl", "spectrum", "window", "configurations", "family_alpha", "m",
                 "max_failed_fraction", "items", "chunk_size", "criteria", "merge_rules")


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"preregistration lacks {missing}")
    if sum(c["items"] for c in prereg["configurations"]) != prereg["items"]:
        raise SystemExit("the configurations' items do not add up to items")
    m = sum(len(c["tests"]) for c in prereg["configurations"])
    if m != prereg["m"]:
        raise SystemExit(f"m = {prereg['m']} in the preregistration, but the configurations list {m} tests")
    for cfg in prereg["configurations"]:
        if cfg.get("reference") and not (isinstance(cfg.get("reference_toys"), int) and cfg["reference_toys"] >= 100):
            raise SystemExit(f"configuration {cfg['id']}: a reference configuration needs reference_toys >= 100")
    want = {k for cfg in prereg["configurations"] if cfg.get("reference") for k in list_keys(cfg)}
    if set(prereg["merge_rules"]) != want or set(prereg["merge_rules"].values()) != {"concat"}:
        raise SystemExit("merge_rules must declare concat for exactly the list keys")


def list_keys(cfg: dict) -> list:
    cid = cfg["id"]
    return [f"{cid}/{meth}/values" for meth in METHODS] + [f"{cid}/pl/slopes"]


class Setup(base.Setup):
    """yellin_coverage's setup with the reference toy count of each configuration and the slope at the crossing."""

    def __init__(self, prereg: dict, np=None) -> None:
        super().__init__({**prereg, "pl_toys": None}, np=np)
        self.prereg = prereg
        self.toys = {c: cfg.get("reference_toys") for c, cfg in enumerate(prereg["configurations"])}

    def reference_point(self, c: int, j: int, b: float):
        key = (c, j)
        if key not in self.reference_cache:
            np = self.np
            mu = self.R.MU_GRID[j]
            rng = np.random.default_rng(te.toy_seed(self.prereg["pl_seed"], 1000 * c + j))
            k = self.toys[c]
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

    def _p_value(self, w, c: int, j: int, b: float) -> float:
        q_obs = float(self._q_many(w, self.R.MU_GRID[j])[0])
        toys = self.reference_point(c, j, b)
        k = self.toys[c]
        return (k - int(self.np.searchsorted(toys, q_obs - 1e-12 * max(1.0, q_obs), side="left"))) / k

    def reference_limit_and_slope(self, energies, c: int, b: float):
        """(limit, slope): the limit as yellin_coverage (linear interpolation at the first grid value with
        p < alpha; -inf when excluded at the lowest grid value; None above the grid) and the secant |dp/dmu| over
        the grid values that bracket 0.9 and 1.1 times the limit."""
        np = self.np
        grid = self.R.MU_GRID
        w = self.weights(energies, b)[None, :] if len(energies) else np.zeros((1, 1))
        alpha = 1.0 - self.cl
        p_at: dict = {}
        limit = None
        for j, mu in enumerate(grid):
            p_at[j] = self._p_value(w, c, j, b)
            if p_at[j] < alpha:
                if j == 0:
                    return -math.inf, None
                mu0, p0 = grid[j - 1], p_at[j - 1]
                limit = mu0 + (mu - mu0) * (p0 - alpha) / (p0 - p_at[j])
                break
        if limit is None:
            return None, None
        ja = max([0] + [i for i, mu in enumerate(grid) if mu <= 0.9 * limit])
        jb = min([len(grid) - 1] + [i for i, mu in enumerate(grid) if mu >= 1.1 * limit])
        for j in (ja, jb):
            if j not in p_at:
                p_at[j] = self._p_value(w, c, j, b)
        return limit, abs(p_at[ja] - p_at[jb]) / (grid[jb] - grid[ja])


def empty(prereg: dict) -> dict:
    out: dict = {}
    for cfg in prereg["configurations"]:
        cid = cfg["id"]
        out[f"{cid}/items"] = 0
        for meth in METHODS if cfg.get("reference") else METHODS[:2]:
            out[f"{cid}/{meth}/covered"] = 0
            out[f"{cid}/{meth}/noest"] = 0
            if meth == "pl":
                out[f"{cid}/pl/below"] = 0
        if cfg.get("reference"):
            for k in list_keys(cfg):
                out[k] = []
    return out


def run(prereg: dict, start: int, stop: int, setup: Setup | None = None) -> dict:
    check_prereg(prereg)
    st = setup or Setup(prereg)
    if st.table is None:
        raise SystemExit("no registered C_max-bar table for this cl")
    counts = empty(prereg)
    for i in range(start, stop):
        c, cfg = base.config_of(prereg, i)
        cid, mu, b = cfg["id"], cfg["mu"], cfg["b"]
        counts[f"{cid}/items"] += 1
        rng = st.np.random.default_rng(te.toy_seed(prereg["seed"], i))
        energies = st.dataset(rng, mu, b)
        u = st.R.unit_positions([float(x) for x in energies], st.spec)
        limits: dict = {}
        try:
            limits["mg"] = st.R.max_gap_limit(u, st.cl)["upper_limit"]
        except Exception:  # noqa: BLE001  (a failed limit is counted, never dropped)
            limits["mg"] = None
        try:
            r = st.R.optimum_interval_limit(u, st.cl, st.cal, st.table)
            limits["oi"] = r["upper_limit"] if not r["table_mismatch"] else None
        except Exception:  # noqa: BLE001
            limits["oi"] = None
        slope = None
        if cfg.get("reference"):
            try:
                limits["pl"], slope = st.reference_limit_and_slope(energies, c, b)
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
                counts[f"{cid}/{meth}/values"].append(float(v))
                if meth == "pl":
                    counts[f"{cid}/pl/slopes"].append(float(slope))
    return counts


# ---------------------------------------------------------------------------------------------- verdict
def _ranked(merged: dict, cid: str, meth: str, noest_high: bool):
    """The value at rank r (1-based) over all items: 'below' (pl) lowest, no estimate lowest or highest."""
    values = sorted(merged[f"{cid}/{meth}/values"])
    below = merged.get(f"{cid}/{meth}/below", 0)
    low = below + (0 if noest_high else merged[f"{cid}/{meth}/noest"])

    def at(rank: int):
        if rank <= low:
            return -math.inf
        if rank - low <= len(values):
            return values[rank - low - 1]
        return math.inf
    return at


def _median_cal_slope(merged: dict, cid: str):
    s = sorted(merged[f"{cid}/pl/slopes"])
    return s[(len(s) - 1) // 2] if s else None


def verdict(prereg: dict, merged: dict) -> dict:
    check_prereg(prereg)
    R = base.tool()
    m, alpha_family = prereg["m"], prereg["family_alpha"]
    z1 = _ND.inv_cdf(1.0 - alpha_family / m)
    z2 = _ND.inv_cdf(1.0 - alpha_family / (2.0 * m))
    cl = prereg["cl"]
    alpha = 1.0 - cl
    crit = prereg["criteria"]
    sig_cal_oi = math.sqrt(cl * (1.0 - cl) / R.CAL_TOYS)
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
            slope = _median_cal_slope(merged, cid)
            sig_ref_cal = (math.sqrt(alpha * (1.0 - alpha) / cfg["reference_toys"]) / slope
                           if slope and slope > 0 else None)
            ys = {h: base._order_stat(_ranked(merged, cid, meth, h), n) for h in (False, True)}
            rs = {h: base._order_stat(_ranked(merged, cid, "pl", h), n) for h in (False, True)}
            combos = [(ys[a], rs[r]) for a in (False, True) for r in (False, True)]
            common = {"configuration": cid, "test": test_id, "yellin": ys[False], "yellin_noest_high": ys[True],
                      "reference": rs[False], "reference_noest_high": rs[True], "median_slope": slope,
                      "sigma_cal_ref": sig_ref_cal}
            if sig_ref_cal is None:
                rows.append({**common, "outcome": "undecided", "note": "no finite reference limit: no slope"})
                continue

            def sigma_of(yel, ref):
                return math.sqrt(yel["sigma"] ** 2 + ref["sigma"] ** 2 + sig_ref_cal ** 2)
            if kind == "median-not-below":
                res = [(y["value"] >= r["value"] - z1 * sigma_of(y, r), sigma_of(y, r)) for y, r in combos]
                outcome = "pass" if all(ok for ok, _ in res) else ("fail" if not any(ok for ok, _ in res)
                                                                    else "undecided")
                rows.append({**common, "sigma_comb": [sg for _, sg in res], "z": z1, "outcome": outcome})
                continue

            def agreement_bound(yel, ref):
                step_y = base._grid_step(R, yel["value"]) if meth == "oi" and math.isfinite(yel["value"]) else 0.0
                sigma = sigma_of(yel, ref)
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
            rows.append({**common, "z": z2, "bounds": [d for _, _, d in res],
                         "power_condition_met": all(pw for _, pw, _ in res), "outcome": outcome})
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

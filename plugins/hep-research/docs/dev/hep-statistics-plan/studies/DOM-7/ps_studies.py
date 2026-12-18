"""DOM-7 studies of skills/hep-statistics/scripts/point_source.py (task spec Part B section 6.8 DOM-7 acceptance;
coverage part of the section 7.1 test set). Development record (source repository only). Two studies, chosen by the
preregistration's "study" key:

fixed_ts   With the position and the spectral index fixed and the background under the PSF in the asymptotic regime,
           the background-only distribution of the tool's TS (the `fit` operation's statistic: best_over_gamma, the
           INF-1 fit of n_s >= 0 and its likelihood-ratio test of n_s = 0, with the exposure-map background and the
           energy PDF at the declared gamma) against the asymptotic 1/2 chi2_0 + 1/2 chi2_1, compared on the tail
           probabilities P(TS >= u_k) at the preregistered thresholds u_k by the R1 approximation rule; negative
           control: Wilks chi2_1 (twice the mixture tail), which must be rejected at every threshold. Background-only
           skies: directions from the map's declination profile (point_source.declination_profile, the background the
           tool's likelihood uses for a map uniform in right ascension; rejection sampling) and energy bins
           drawn from the declared background PMF (log10 energy uniform inside the bin); numpy default_rng(toy_seed(
           seed, i)). A toy whose fit fails counts as exceeding every threshold (2026-12-14 denominator ruling (a)).
scan_null  With the position free (a scan on a rectangular grid), the null distribution of the largest TS over the grid
           from right-ascension scrambles of one background-only observed sky (the tool's `scan --scrambles` stream:
           point_source.scramble with numpy default_rng(toy_seed(seed_scramble, i))) against background-only toy skies
           drawn from the same profile (default_rng(toy_seed(seed_toys, i))): two null constructions, compared on the tail
           probabilities at the preregistered thresholds u_k by the R1 approximation rule; negative control: the
           fixed-position mixture 1/2 chi2_0 + 1/2 chi2_1 used as the global p, which must be rejected at every
           threshold. The observed sky is drawn once with default_rng(toy_seed(seed_observed, 0)). A scan that fails
           counts as exceeding every threshold.

Every tolerance and setting is read from a machine-readable key of the preregistration; `derive` recomputes the
deterministic quantities (the fixed_ts thresholds, z, the tolerances), and `run` and `verdict` stop unless the
preregistered values equal them (relative 1e-9). `place` (scan_null only, a disclosed placement step on a seed outside
every study stream) fits the Euler-characteristic coefficients of the toy TS maps and solves for the thresholds at the
target global p; it never reads a scramble.

  derive --prereg P                                    the deterministic quantities of P (no random numbers)
  place --prereg P --seed S --items N                  scan_null threshold placement (toys only, seed S not a study seed)
  run --prereg P --start A --stop B --out F            items A <= i < B; writes additive counts only
  verdict --prereg P --merged M                        the preregistered verdict from the merged counts (login node)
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

import numpy as np  # noqa: E402

from core.stats import euler_characteristic as ec  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "point_source_study", PLUGIN / "skills" / "hep-statistics" / "scripts" / "point_source.py")
TOOL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(TOOL)
SKY = TOOL._sky()

COMMON_KEYS = ("study", "package", "items", "chunk_size", "chunks", "map", "n_events", "psf_sigma_deg",
               "family_alpha", "beta", "tail_probabilities", "thresholds", "tau_rel")
STUDY_KEYS = {
    "fixed_ts": ("seed", "source", "energy_pdf", "gamma", "background_energy_pmf"),
    "scan_null": ("seed_toys", "seed_scramble", "seed_observed", "grid"),
}
RTOL = 1e-9


def _z(q: float) -> float:
    return NormalDist().inv_cdf(q)


def z_family(prereg: dict) -> float:
    m = len(prereg["thresholds"])
    return _z(1.0 - prereg["family_alpha"] / (2 * m))


def tau_of(p: float) -> float:
    """tau_approx(p): the spec's TST-5 example, 0.20 at p <= 1e-2, 0.15 at p = 0.1, log-linear between."""
    return ec.approximation_tolerance(p)


def derive(prereg: dict) -> dict:
    out = {"tau_rel": [tau_of(p) for p in prereg["tail_probabilities"]]}
    if prereg["study"] == "fixed_ts":
        out["thresholds"] = [_z(1.0 - p) ** 2 for p in prereg["tail_probabilities"]]
    return out


def check_prereg(prereg: dict) -> None:
    study = prereg.get("study")
    if study not in STUDY_KEYS:
        raise SystemExit(f"unknown study {study!r}")
    missing = [k for k in COMMON_KEYS + STUDY_KEYS[study] if k not in prereg]
    if missing:
        raise SystemExit(f"preregistration lacks {missing}")
    if prereg["chunks"] != math.ceil(prereg["items"] / prereg["chunk_size"]):
        raise SystemExit("chunks != ceil(items / chunk_size)")
    for key, value in derive(prereg).items():
        got, want = np.asarray(value, float), np.asarray(prereg[key], float)
        if got.shape != want.shape or not np.allclose(got, want, rtol=RTOL, atol=0.0):
            raise SystemExit(f"preregistered {key} = {prereg[key]} differs from the derived {value}")


def sky_map(prereg: dict):
    m = prereg["map"]
    return SKY.read_exposure_map(SKY.sommers_ground_exposure(m["nside"], m["ground_latitude_deg"], m["max_zenith_deg"]))


def profile_directions(profile, n: int, rng):
    """n directions from the declination profile (point_source.declination_profile): cos(theta) by rejection from
    the piecewise-linear density on [-1, 1], right ascension uniform. Returns (theta, phi) in radians."""
    zc, dens = profile
    top = float(dens.max())
    out = np.empty(0)
    while out.size < n:
        z = rng.uniform(-1.0, 1.0, 2 * (n - out.size) + 64)
        keep = rng.uniform(0.0, top, z.size) < np.interp(z, zc, dens)
        out = np.concatenate([out, z[keep]])
    return np.arccos(out[:n]), rng.uniform(0.0, 2.0 * math.pi, n)


def background_sky(emap, prereg: dict, rng, energy: bool):
    th, ph = profile_directions(TOOL.declination_profile(emap), prereg["n_events"], rng)
    loge = None
    if energy:
        edges = np.asarray(prereg["energy_pdf"]["log10_energy_edges"], float)
        b = rng.choice(edges.size - 1, size=prereg["n_events"], p=np.asarray(prereg["background_energy_pmf"], float))
        loge = edges[b] + (edges[b + 1] - edges[b]) * rng.uniform(size=b.size)
    return TOOL.Events(np.degrees(ph), 90.0 - np.degrees(th), prereg["psf_sigma_deg"], loge)


def grid_positions(prereg: dict):
    g = prereg["grid"]
    ra = np.linspace(g["ra_range"][0], g["ra_range"][1], int(round((g["ra_range"][1] - g["ra_range"][0]) / g["step_deg"])) + 1)
    dec = np.linspace(g["dec_range"][0], g["dec_range"][1],
                      int(round((g["dec_range"][1] - g["dec_range"][0]) / g["step_deg"])) + 1)
    dd, rr = np.meshgrid(dec, ra, indexing="ij")
    return TOOL.unit_vector(rr.ravel(), dd.ravel()), (dec.size, ra.size)


class FixedTS:
    def __init__(self, prereg: dict) -> None:
        self.p = prereg
        self.emap = sky_map(prereg)
        self.energy = TOOL.read_energy_pdf(prereg["energy_pdf"])
        self.gammas, self.rows = TOOL.gamma_rows(self.energy, float(prereg["gamma"]))
        self.src = TOOL.unit_vector([prereg["source"]["ra_deg"]], [prereg["source"]["dec_deg"]]).reshape(-1, 3)

    def ts(self, i: int) -> float:
        rng = np.random.default_rng(toy_seed(self.p["seed"], i))
        ev = background_sky(self.emap, self.p, rng, True)
        bkg = TOOL.Background(ev, self.emap, energy=self.energy)
        return TOOL.best_over_gamma(ev, bkg, self.src, np.array([1.0]), self.gammas, self.rows)["ts"]


class ScanNull:
    def __init__(self, prereg: dict) -> None:
        self.p = prereg
        self.emap = sky_map(prereg)
        self.pos, self.shape = grid_positions(prereg)
        self.observed = background_sky(self.emap, prereg, np.random.default_rng(toy_seed(prereg["seed_observed"], 0)),
                                       False)
        self.bkg_obs = TOOL.Background(self.observed, self.emap)

    def toy_map(self, rng):
        ev = background_sky(self.emap, self.p, rng, False)
        return TOOL.ts_map(ev, TOOL.Background(ev, self.emap), self.pos, [None], [None])["ts"]

    def toy(self, i: int) -> float:
        return float(self.toy_map(np.random.default_rng(toy_seed(self.p["seed_toys"], i))).max())

    def scramble(self, i: int) -> float:
        ev = TOOL.scramble(self.observed, np.random.default_rng(toy_seed(self.p["seed_scramble"], i)))
        return float(TOOL.ts_map(ev, self.bkg_obs, self.pos, [None], [None])["ts"].max())


def run(prereg: dict, start: int, stop: int) -> dict:
    us = prereg["thresholds"]
    if prereg["study"] == "fixed_ts":
        study = FixedTS(prereg)
        counts = {"n_items": 0, "failed": 0, "ts_positive": 0, **{f"exceed_{k}": 0 for k in range(len(us))}}
        for i in range(start, stop):
            counts["n_items"] += 1
            try:
                t = study.ts(i)
            except Exception:  # noqa: BLE001  (a failed fit counts as exceeding every threshold, ruling (a))
                counts["failed"] += 1
                continue
            counts["ts_positive"] += int(t > 0)
            for k, u in enumerate(us):
                counts[f"exceed_{k}"] += int(t >= u)
        return counts
    study = ScanNull(prereg)
    counts = {"n_items": 0}
    for side in ("toys", "scrambles"):
        counts[f"{side}_failed"] = 0
        for k in range(len(us)):
            counts[f"{side}_exceed_{k}"] = 0
    for i in range(start, stop):
        counts["n_items"] += 1
        for side, fn in (("toys", study.toy), ("scrambles", study.scramble)):
            try:
                t = fn(i)
            except Exception:  # noqa: BLE001
                counts[f"{side}_failed"] += 1
                continue
            for k, u in enumerate(us):
                counts[f"{side}_exceed_{k}"] += int(t >= u)
    return counts


def _compare(p_ref: float, p_toy: float, sigma: float, tau: float, z: float) -> dict:
    bound = tau * p_toy + z * sigma
    return {"difference": p_ref - p_toy, "bound": bound, "agrees": abs(p_ref - p_toy) <= bound}


def verdict(prereg: dict, merged: dict) -> dict:
    z = z_family(prereg)
    zb = _z(1.0 - prereg["beta"])
    n = merged["n_items"]
    if n != prereg["items"]:
        raise SystemExit(f"merged n_items {n} != preregistered items {prereg['items']}")
    rows, ok, power, control = [], True, True, True
    for k, (u, q, tau) in enumerate(zip(prereg["thresholds"], prereg["tail_probabilities"], prereg["tau_rel"])):
        if prereg["study"] == "fixed_ts":
            f = merged["failed"]
            p_toy = (merged[f"exceed_{k}"] + f) / n
            sigma = math.sqrt(p_toy * (1 - p_toy) / n)
            approx = q
            ctrl = 2.0 * q
            row = {"threshold": u, "p_approx": approx, "p_toy": p_toy, "sigma": sigma, "tau": tau}
            row["test"] = _compare(approx, p_toy, sigma, tau, z)
            row["control_wilks_chi2_1"] = dict(_compare(ctrl, p_toy, sigma, tau, z), p_control=ctrl)
        else:
            ft, fs = merged["toys_failed"], merged["scrambles_failed"]
            p_toy = (merged[f"toys_exceed_{k}"] + ft) / n
            p_scr = (merged[f"scrambles_exceed_{k}"] + fs) / n
            sigma = math.sqrt(p_toy * (1 - p_toy) / n + p_scr * (1 - p_scr) / n)
            ctrl = 0.5 * ec.chi2_sf(u, 1)
            sigma_c = math.sqrt(p_toy * (1 - p_toy) / n)
            row = {"threshold": u, "p_scrambles": p_scr, "p_toy": p_toy, "sigma": sigma, "tau": tau,
                   "trial_factor": p_toy / ctrl if ctrl > 0 else None}
            row["test"] = _compare(p_scr, p_toy, sigma, tau, z)
            row["control_fixed_position_mixture"] = dict(_compare(ctrl, p_toy, sigma_c, tau, z), p_control=ctrl)
        row["power_met"] = (z + zb) * row["sigma"] <= tau * p_toy
        ctrl_key = "control_wilks_chi2_1" if prereg["study"] == "fixed_ts" else "control_fixed_position_mixture"
        ok &= row["test"]["agrees"]
        power &= row["power_met"]
        control &= not row[ctrl_key]["agrees"]
        rows.append(row)
    if not ok:
        result = "fail"
    elif not control:
        result = "inconclusive (the negative control was not rejected)"
    elif not power:
        result = "inconclusive (the power condition is not met at the realized tail probability)"
    else:
        result = "pass"
    out = {"study": prereg["study"], "n_items": n, "z": z, "z_beta": zb, "rows": rows, "verdict": result}
    if prereg["study"] == "fixed_ts":
        out["reported_ts_positive_fraction"] = merged["ts_positive"] / n
        out["failed"] = merged["failed"]
    else:
        out["failed"] = {"toys": merged["toys_failed"], "scrambles": merged["scrambles_failed"]}
    return out


def place(prereg: dict, seed: int, items: int) -> dict:
    """scan_null threshold placement: toy TS maps (seed outside every study stream), the Euler-characteristic
    coefficients of the q0 field at levels 1 and 2, and the thresholds where the expansion gives tail_probabilities."""
    if prereg["study"] != "scan_null":
        raise SystemExit("place is for scan_null only")
    study = ScanNull(prereg)
    fields = np.stack([study.toy_map(np.random.default_rng(toy_seed(seed, i))).reshape(study.shape)
                       for i in range(items)])
    null = ec.local_null({"kind": "q0"})
    coef = ec.fit_coefficients(ec.euler_samples(fields, [1.0, 2.0]), [1.0, 2.0], null)
    out = {"seed": seed, "items": items, "n1": coef["n1"], "n2": coef["n2"], "thresholds": [], "trial_factors": []}
    for q in prereg["tail_probabilities"]:
        lo, hi = 2.0, 60.0
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            if ec.global_p(mid, coef, null)[0] > q:
                lo = mid
            else:
                hi = mid
        u = 0.5 * (lo + hi)
        out["thresholds"].append(u)
        out["trial_factors"].append(q / (0.5 * ec.chi2_sf(u, 1)))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("derive")
    d.add_argument("--prereg", required=True)
    pl = sub.add_parser("place")
    pl.add_argument("--prereg", required=True)
    pl.add_argument("--seed", type=int, required=True)
    pl.add_argument("--items", type=int, required=True)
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
    if args.cmd == "derive":
        print(json.dumps(derive(prereg), indent=1))
        return 0
    if args.cmd == "place":
        print(json.dumps(place(prereg, args.seed, args.items), indent=1))
        return 0
    check_prereg(prereg)
    if args.cmd == "run":
        if not 0 <= args.start < args.stop <= prereg["items"]:
            raise SystemExit("need 0 <= start < stop <= items")
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    merged = merged.get("merged", merged) if isinstance(merged, dict) else merged
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

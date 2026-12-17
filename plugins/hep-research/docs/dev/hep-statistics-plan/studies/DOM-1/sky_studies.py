"""DOM-1 studies of skills/hep-statistics/scripts/sky_anisotropy.py (task spec Part B section 6.8 DOM-1 acceptance;
coverage part of the section 7.1 test set). Development record (source repository only). Two studies, chosen by the
preregistration's "study" key:

null_agreement   Under isotropy, the null distribution of the dipole amplitude |d| that the tool's toys produce
                 (multinomial pixel counts from sky_anisotropy.sky_model's plug-in generator, the generator behind
                 `multipole --toys`, numpy-pcg64 from toy_ensemble.toy_seed(seed_tool, i)) against brute-force
                 isotropic skies drawn here (this script's own sampler: directions uniform on the sphere, kept with
                 probability omega_p / max omega for the pixel p = ang2pix_ring(direction), until n_events are kept;
                 numpy default_rng(toy_seed(seed_brute, i))). Both are analysed by the tool's statistic
                 (DipoleEstimator(map, lmax, "joint").amplitude). Compared: the tail fractions P(|d| >= t_k) at the
                 preregistered thresholds t_k, by the R1 agreement rule (two implementations of the same quantity).
                 A toy with no finite amplitude counts as exceeding every threshold (the tool's p = (k + F + 1) /
                 (N + 1) convention; 2026-12-14 denominator ruling (a)).
injection_recovery  Skies with an injected dipole and quadrupole (the tool's sky_model generator at the declared
                 c_lm = a_lm / a_00) on a partial-sky map, fitted jointly at the declared lmax (multipole_fit): the
                 bias of each dipole component against the prediction 0 by the R1 approximation rule (tau = tau_rel x
                 sigma_c, sigma_c the Gaussian-limit fitted-intensity standard deviation of the Asimov sky), with the
                 negative control the dipole-only fit (lmax 1) of the same skies, whose true bias is the coupling term
                 K11^-1 K12 a2 of the Asimov sky (preregistered value), tested against the same prediction 0. A sky
                 whose fit gives no dipole (singular, a_00 <= 0) counts as failed: allowed up to max_failed_fraction,
                 otherwise the verdict is fail.

Every tolerance and setting is read from a machine-readable key of the preregistration; `derive` recomputes the
deterministic quantities (thresholds, sigma_c, the predicted control bias), and `run` and `verdict` stop unless the
preregistered values equal them (relative 1e-9; the null thresholds by their Gaussian-limit tails within 1e-8).

  derive --prereg P                          the deterministic quantities of P (no random numbers)
  run --prereg P --start A --stop B --out F  items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M              the preregistered verdict from the merged counts (login node)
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

from core.stats.toy_ensemble import rng_factory_for, toy_seed  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "sky_anisotropy_study", PLUGIN / "skills" / "hep-statistics" / "scripts" / "sky_anisotropy.py")
TOOL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(TOOL)

COMMON_KEYS = ("study", "package", "items", "chunk_size", "chunks", "map", "n_events", "lmax", "family_alpha", "beta")
STUDY_KEYS = {
    "null_agreement": ("seed_tool", "seed_brute", "tail_probabilities", "thresholds", "power_tolerance_rel"),
    "injection_recovery": ("seed", "c_lm", "tau_rel", "control_lmax", "sigma_c", "control_bias_predicted",
                           "control_component", "max_failed_fraction"),
}
COMPONENTS = ("x", "y", "z")
RTOL = 1e-9  # injection_recovery: sigma_c and the control bias are closed-form linear algebra


def _z(q: float) -> float:
    return NormalDist().inv_cdf(q)


def check_prereg(prereg: dict) -> None:
    study = prereg.get("study")
    if study not in STUDY_KEYS:
        raise SystemExit(f"unknown study {study!r}")
    missing = [k for k in COMMON_KEYS + STUDY_KEYS[study] if k not in prereg]
    if missing:
        raise SystemExit(f"preregistration lacks {missing}")
    if prereg["chunks"] != math.ceil(prereg["items"] / prereg["chunk_size"]):
        raise SystemExit("chunks != ceil(items / chunk_size)")
    if prereg["study"] == "null_agreement":
        # the thresholds are checked by their Gaussian-limit tail probabilities (derive solves for them)
        emap = sky_map(prereg)
        counts, _ = asimov_counts(emap, prereg)
        cov = TOOL.multipole_fit(emap, counts, prereg["lmax"])["dipole"]["covariance"]
        for t, q in zip(prereg["thresholds"], prereg["tail_probabilities"]):
            if abs(gaussian_tail(cov, t) - q) > 1e-8:
                raise SystemExit(f"threshold {t} does not give the Gaussian-limit tail {q}")
        return
    got = derive(prereg)
    for key, value in got.items():
        want = prereg[key]
        flat_g = np.atleast_1d(np.asarray(value, float))
        flat_w = np.atleast_1d(np.asarray(want, float))
        if flat_g.shape != flat_w.shape or not np.allclose(flat_g, flat_w, rtol=RTOL, atol=0.0):
            raise SystemExit(f"preregistered {key} = {want} differs from the derived {value}")


def sky_map(prereg: dict):
    m = prereg["map"]
    doc = TOOL.sommers_ground_exposure(m["nside"], m["ground_latitude_deg"], m["max_zenith_deg"])
    return TOOL.read_exposure_map(doc)


def theta_of(prereg: dict) -> list:
    """c_lm in the order of sky_model's parameters (harmonic_index(lmax)[1:])."""
    c = prereg.get("c_lm", {})
    return [float(c.get(f"{ell},{m}", 0.0)) for ell, m in TOOL.harmonic_index(prereg["lmax"])[1:]]


def asimov_counts(emap, prereg: dict):
    model = TOOL.sky_model(emap, prereg["n_events"], prereg["lmax"])
    th = theta_of(prereg) if prereg["study"] == "injection_recovery" else [0.0] * (len(model.names))
    prob = emap.exposure / emap.exposure.sum()
    _, theta, phi = emap.vectors
    y = TOOL.real_ylm(prereg["lmax"], theta, phi)[:, 1:] * math.sqrt(4.0 * math.pi)
    w = prob * (1.0 + y @ np.asarray(th, float))
    return prereg["n_events"] * w / w.sum(), model


def gaussian_tail(cov, t: float, nodes: int = 400) -> float:
    """P(|g| >= t) for g ~ N(0, cov) (3 x 3), in spherical coordinates: P(|g| <= t) = (2 pi)^-3/2 det(cov)^-1/2
    int_S2 R(a(n), t) dOmega with a(n) = n^T cov^-1 n and the closed radial integral R(a, t) = int_0^t r^2 exp(-a r^2
    / 2) dr = sqrt(pi / 2) a^-3/2 erf(t sqrt(a / 2)) - t exp(-a t^2 / 2) / a; the smooth integrand over the sphere is
    summed with Gauss-Legendre nodes in cos(theta) and the periodic trapezoid in phi (both converge exponentially)."""
    from scipy.special import erf
    cov = np.asarray(cov, float)
    inv = np.linalg.inv(cov)
    zq, wq = np.polynomial.legendre.leggauss(nodes)
    phi = (np.arange(2 * nodes) + 0.5) * math.pi / nodes
    s = np.sqrt(1.0 - zq * zq)
    n = np.stack([np.outer(s, np.cos(phi)), np.outer(s, np.sin(phi)), np.outer(zq, np.ones_like(phi))], -1)
    a = np.einsum("ijk,kl,ijl->ij", n, inv, n)
    radial = math.sqrt(math.pi / 2.0) * a ** -1.5 * erf(t * np.sqrt(a / 2.0)) - t * np.exp(-a * t * t / 2.0) / a
    inside = float((radial * wq[:, None]).sum()) * (math.pi / nodes)
    inside /= (2.0 * math.pi) ** 1.5 * math.sqrt(float(np.linalg.det(cov)))
    return 1.0 - inside


def gaussian_quantile(cov, tail: float) -> float:
    from scipy.optimize import brentq
    s = math.sqrt(float(np.trace(np.asarray(cov))))
    return float(brentq(lambda t: gaussian_tail(cov, t) - tail, 1e-3 * s, 10.0 * s, xtol=1e-15, rtol=1e-13))


def derive(prereg: dict) -> dict:
    emap = sky_map(prereg)
    counts, _ = asimov_counts(emap, prereg)
    if prereg["study"] == "null_agreement":
        cov = TOOL.multipole_fit(emap, counts, prereg["lmax"])["dipole"]["covariance"]
        return {"thresholds": [gaussian_quantile(cov, q) for q in prereg["tail_probabilities"]]}
    fit = TOOL.multipole_fit(emap, counts, prereg["lmax"])
    sig = [math.sqrt(v) for v in np.diag(np.asarray(fit["dipole_cov_fitted"]))]
    ctl = TOOL.multipole_fit(emap, counts, prereg["control_lmax"])
    truth = math.sqrt(3.0) * np.asarray([prereg["c_lm"].get(k, 0.0) for k in ("1,1", "1,-1", "1,0")], float)
    return {"sigma_c": sig, "control_bias_predicted": [float(v) for v in np.asarray(ctl["dipole"]["vector"]) - truth]}


# ------------------------------------------------------------------------------------------- run
def brute_counts(emap, n_events: int, rng):
    """This study's own isotropic sky (module docstring), binned into the map's pixels."""
    accept = emap.exposure / emap.exposure.max()
    rate = float(accept.mean())
    pix_kept, have = [], 0
    while have < n_events:
        m = int((n_events - have) / rate * 1.2) + 64
        z = rng.uniform(-1.0, 1.0, m)
        phi = rng.uniform(0.0, 2.0 * math.pi, m)
        pix = TOOL.ang2pix_ring(emap.nside, np.arccos(z), phi)
        ok = rng.uniform(0.0, 1.0, m) < accept[pix]
        pix_kept.append(pix[ok])
        have += int(ok.sum())
    return np.bincount(np.concatenate(pix_kept)[:n_events], minlength=emap.npix).astype(float)


def empty(prereg: dict) -> dict:
    if prereg["study"] == "null_agreement":
        out = {}
        for ens in ("tool", "brute"):
            out[f"{ens}_runs"] = 0
            out[f"{ens}_failed"] = 0
            for k in range(len(prereg["thresholds"])):
                out[f"{ens}_exceed_{k}"] = 0
        return out
    out = {}
    for fit in ("joint", "control"):
        out[f"{fit}_runs"] = 0
        out[f"{fit}_failed"] = 0
        for c in COMPONENTS:
            out[f"{fit}_sum_dev_{c}"] = 0.0
            out[f"{fit}_sum_dev2_{c}"] = 0.0
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    if not 0 <= start < stop <= prereg["items"]:
        raise SystemExit(f"bad item range [{start}, {stop})")
    emap = sky_map(prereg)
    out = empty(prereg)
    make_rng = rng_factory_for("numpy-pcg64")
    if prereg["study"] == "null_agreement":
        est = TOOL.DipoleEstimator(emap, prereg["lmax"], "joint")
        model = TOOL.sky_model(emap, prereg["n_events"], 1)
        gen = model.toy_generator("plug-in", [0.0, 0.0, 0.0])
        thr = prereg["thresholds"]
        for i in range(start, stop):
            for ens in ("tool", "brute"):
                if ens == "tool":
                    counts = gen(make_rng(toy_seed(prereg["seed_tool"], i)), i).main
                else:
                    counts = brute_counts(emap, prereg["n_events"], np.random.default_rng(toy_seed(prereg["seed_brute"], i)))
                amp = est.amplitude(counts)
                out[f"{ens}_runs"] += 1
                if not math.isfinite(amp):
                    out[f"{ens}_failed"] += 1
                    continue
                for k, t in enumerate(thr):
                    out[f"{ens}_exceed_{k}"] += int(amp >= t)
        return out
    model = TOOL.sky_model(emap, prereg["n_events"], prereg["lmax"])
    gen = model.toy_generator("plug-in", theta_of(prereg))
    truth = math.sqrt(3.0) * np.asarray([prereg["c_lm"].get(k, 0.0) for k in ("1,1", "1,-1", "1,0")], float)
    for i in range(start, stop):
        counts = gen(make_rng(toy_seed(prereg["seed"], i)), i).main
        for fit_name, lmax in (("joint", prereg["lmax"]), ("control", prereg["control_lmax"])):
            out[f"{fit_name}_runs"] += 1
            try:
                fit = TOOL.multipole_fit(emap, counts, lmax)
                vec = None if fit["singular"] else np.asarray(fit["dipole"]["vector"], float)
            except TOOL.SkyError:
                vec = None
            if vec is None or not np.isfinite(vec).all():
                out[f"{fit_name}_failed"] += 1
                continue
            dev = vec - truth
            for c, v in zip(COMPONENTS, dev):
                out[f"{fit_name}_sum_dev_{c}"] += float(v)
                out[f"{fit_name}_sum_dev2_{c}"] += float(v * v)
    return out


# ------------------------------------------------------------------------------------------- verdict
def verdict_null(prereg: dict, merged: dict) -> dict:
    m = len(prereg["thresholds"])
    z = _z(1.0 - prereg["family_alpha"] / (2 * m))
    zb = _z(1.0 - prereg["beta"])
    rows, ok_all, powered = [], True, True
    emap = sky_map(prereg)
    counts, _ = asimov_counts(emap, prereg)
    cov = np.asarray(TOOL.multipole_fit(emap, counts, prereg["lmax"])["dipole"]["covariance"])
    sbar2 = float(np.trace(cov)) / 3.0
    for k, t in enumerate(prereg["thresholds"]):
        n1, n2 = merged["tool_runs"], merged["brute_runs"]
        p1 = (merged[f"tool_exceed_{k}"] + merged["tool_failed"]) / n1
        p2 = (merged[f"brute_exceed_{k}"] + merged["brute_failed"]) / n2
        pbar = (p1 * n1 + p2 * n2) / (n1 + n2)
        s = math.sqrt(pbar * (1 - pbar) * (1 / n1 + 1 / n2))
        agree = abs(p1 - p2) <= z * s
        power_ok = (z + zb) * s <= prereg["power_tolerance_rel"] * pbar
        ok_all &= agree
        powered &= power_ok
        rows.append({"threshold": t, "tail_nominal_gaussian_limit": prereg["tail_probabilities"][k],
                     "p_tool": p1, "p_brute": p2, "delta": p1 - p2, "sigma_comb": s, "bound": z * s,
                     "agree": agree, "power_condition_met": power_ok,
                     "reported_rayleigh_chi2_3_isotropic_sigma": TOOL.chi2_3_sf(t * t / sbar2),
                     "reported_gaussian_limit": gaussian_tail(cov, t)})
    res = "pass" if ok_all and powered else ("fail" if not ok_all else "inconclusive")
    return {"study": prereg["study"], "verdict": res, "m": m, "z": z, "rows": rows,
            "runs": {"tool": merged["tool_runs"], "brute": merged["brute_runs"]},
            "failed": {"tool": merged["tool_failed"], "brute": merged["brute_failed"]},
            "note": "pass needs every threshold to agree (R1 agreement rule) and the power condition at the realized "
                    "pooled tail fraction; agreement with an unmet power condition is inconclusive. The Rayleigh and "
                    "Gaussian-limit columns are reported only (negative benchmark, not tested)."}


def verdict_injection(prereg: dict, merged: dict) -> dict:
    m = len(COMPONENTS)
    z = _z(1.0 - prereg["family_alpha"] / (2 * m))
    zb = _z(1.0 - prereg["beta"])
    out = {"study": prereg["study"], "m": m, "z": z}
    rows = {}
    for fit_name in ("joint", "control"):
        n_ok = merged[f"{fit_name}_runs"] - merged[f"{fit_name}_failed"]
        rows[fit_name] = []
        for j, c in enumerate(COMPONENTS):
            tau = prereg["tau_rel"] * prereg["sigma_c"][j]
            if n_ok < 2:
                rows[fit_name].append({"component": c, "n": n_ok, "within": False})
                continue
            s1, s2 = merged[f"{fit_name}_sum_dev_{c}"], merged[f"{fit_name}_sum_dev2_{c}"]
            bias = s1 / n_ok
            var = max(0.0, (s2 - n_ok * bias * bias) / (n_ok - 1))
            se = math.sqrt(var / n_ok)
            rows[fit_name].append({"component": c, "n": n_ok, "bias": bias, "se": se, "tau": tau,
                                   "bound": tau + z * se, "within": abs(bias) <= tau + z * se,
                                   "power_condition_met": (z + zb) * se <= tau,
                                   "reported_pull_sd": math.sqrt(var) / prereg["sigma_c"][j]})
    out["rows"] = rows
    failed_frac = merged["joint_failed"] / max(1, merged["joint_runs"])
    j = COMPONENTS.index(prereg["control_component"])
    ctl = rows["control"][j]
    pred = prereg["control_bias_predicted"][j]
    ctl_valid = "se" in ctl and abs(pred) >= ctl["tau"] + (z + 3.1) * ctl["se"]
    ctl_rejected = not ctl["within"]
    joint_ok = all(r["within"] for r in rows["joint"]) and failed_frac <= prereg["max_failed_fraction"]
    powered = all(r.get("power_condition_met", False) for r in rows["joint"])
    out.update(failed_fraction=failed_frac, control={"component": prereg["control_component"],
                                                      "predicted_bias": pred, "valid": ctl_valid,
                                                      "rejected": ctl_rejected})
    if not joint_ok:
        out["verdict"] = "fail"
    elif not (powered and ctl_valid):
        out["verdict"] = "inconclusive"
    else:
        out["verdict"] = "pass" if ctl_rejected else "fail"
    out["note"] = ("pass needs every joint-fit component within tau + z SE, the failed share at most "
                   "max_failed_fraction, the power condition (z + z_beta) SE <= tau, a valid control (|predicted bias| "
                   ">= tau + (z + 3.1) SE) and the control rejected; a control that is not rejected fails the study")
    return out


def main(argv=None) -> int:
    ap_ = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap_.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("derive")
    d.add_argument("--prereg", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    a = ap_.parse_args(argv)
    prereg = json.loads(Path(a.prereg).read_text(encoding="utf-8"))
    if a.cmd == "derive":
        print(json.dumps(derive(prereg), indent=1))
        return 0
    check_prereg(prereg)
    if a.cmd == "run":
        Path(a.out).write_text(json.dumps(run(prereg, a.start, a.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    merged = json.loads(Path(a.merged).read_text(encoding="utf-8"))
    merged = merged.get("merged", merged) if isinstance(merged, dict) else merged
    res = verdict_null(prereg, merged) if prereg["study"] == "null_agreement" else verdict_injection(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

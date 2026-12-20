"""FUP4-DOM1 coverage study of the dipole amplitude upper limit of skills/hep-statistics/scripts/sky_anisotropy.py
`multipole --upper-limit-cl` (core/stats/intervals.py norm_upper_limit; task spec Part B section 6.8 DOM-1 correctness
condition on amplitude upper limits, coverage part of the section 7.1 test set). Development record (source repository
only).

Each item draws, at every preregistered point p, one sky on the preregistered partial-sky map with a true dipole d_p
(multinomial pixel counts from sky_anisotropy.sky_model's plug-in generator at c_lm = d / sqrt(3), numpy-pcg64 from
toy_ensemble.toy_seed(seed_p, i)), fits it jointly at the preregistered lmax (multipole_fit) and computes the tool's
limit (the code path of --upper-limit-cl: _amplitude_upper_limit with the isotropic-null covariance of d). The item
covers when the limit is at least |d_p|. A sky whose fit gives no dipole or no limit counts as not covering (2026-12-14
denominator ruling (a)). Verdict per point: coverage >= cl - z_{1 - family_alpha / m} sqrt(cl (1 - cl) / N), with m the
number of points; the study passes when every point passes.

Every setting is read from a machine-readable key of the preregistration; `derive` recomputes the deterministic
quantities (the Asimov isotropic covariance of d, its eigen-axes, the expected limit and the true dipoles), and `run`
and `verdict` stop unless the preregistered values equal them (relative 1e-9).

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

from core.stats import intervals  # noqa: E402
from core.stats.toy_ensemble import rng_factory_for, toy_seed  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "sky_anisotropy_fup4_dom1", PLUGIN / "skills" / "hep-statistics" / "scripts" / "sky_anisotropy.py")
TOOL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(TOOL)

KEYS = ("study", "package", "items", "chunk_size", "chunks", "map", "n_events", "lmax", "cl", "family_alpha",
        "beta", "points", "asimov_covariance", "expected_limit")
RTOL = 1e-9


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= RTOL * max(abs(a), abs(b), 1e-300)


def sky_map(prereg: dict):
    m = prereg["map"]
    doc = TOOL.sommers_ground_exposure(m["nside"], m["ground_latitude_deg"], m["max_zenith_deg"])
    return TOOL.read_exposure_map(doc)


def theta_of(dipole, lmax: int) -> list:
    """c_lm in the order of sky_model's parameters (harmonic_index(lmax)[1:]) for a dipole vector d = sqrt(3) (c_11,
    c_1-1, c_10) (Cartesian x, y, z of the frame)."""
    c = {(1, 1): dipole[0] / math.sqrt(3.0), (1, -1): dipole[1] / math.sqrt(3.0), (1, 0): dipole[2] / math.sqrt(3.0)}
    return [float(c.get((ell, m), 0.0)) for ell, m in TOOL.harmonic_index(lmax)[1:]]


def derive(prereg: dict) -> dict:
    """The Asimov isotropic covariance of d (the joint fit of the expected isotropic counts), its eigenvalues, the
    expected limit at the preregistered cl, and the true dipole of every point (a multiple of the expected limit along
    the point's preregistered unit direction in the frame's Cartesian x, y, z)."""
    emap = sky_map(prereg)
    prob = emap.exposure / emap.exposure.sum()
    fit = TOOL.multipole_fit(emap, prereg["n_events"] * prob, prereg["lmax"])
    cov = [[float(x) for x in row] for row in np.asarray(fit["dipole"]["covariance"], float)]
    res = intervals.norm_upper_limit([0.0, 0.0, 0.0], cov, prereg["cl"])
    lam = np.linalg.eigvalsh(np.asarray(cov))
    points = []
    for p in prereg["points"]:
        axis = np.asarray(p["direction"], float)
        if abs(float(np.linalg.norm(axis)) - 1.0) > 1e-12:
            raise SystemExit(f"point {p['name']}: direction is not a unit vector")
        s = p["multiple_of_expected"] * res["expected_limit"]
        points.append({"name": p["name"], "amplitude": s, "dipole": [float(x) for x in s * axis]})
    return {"asimov_covariance": cov, "eigenvalues": [float(x) for x in lam], "expected_limit": res["expected_limit"],
            "points": points}


def check_prereg(prereg: dict) -> None:
    missing = [k for k in KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"preregistration lacks {missing}")
    if prereg["items"] != prereg["chunk_size"] * prereg["chunks"]:
        raise SystemExit("items != chunk_size x chunks")
    d = derive(prereg)
    if not _close(d["expected_limit"], prereg["expected_limit"]):
        raise SystemExit(f"expected_limit {prereg['expected_limit']} != derived {d['expected_limit']}")
    for row_p, row_d in zip(prereg["asimov_covariance"], d["asimov_covariance"]):
        if not all(_close(a, b) for a, b in zip(row_p, row_d)):
            raise SystemExit("asimov_covariance differs from the derived one")
    seeds = [p["seed"] for p in prereg["points"]]
    if len(set(seeds)) != len(seeds):
        raise SystemExit("every point needs its own seed")
    for p, q in zip(prereg["points"], d["points"]):
        if p["name"] != q["name"] or not _close(p["amplitude"], q["amplitude"]) or not all(
                _close(a, b) or abs(a - b) <= 1e-15 for a, b in zip(p["dipole"], q["dipole"])):
            raise SystemExit(f"point {p['name']} differs from the derived one")


def empty(prereg: dict) -> dict:
    out = {}
    for p in prereg["points"]:
        for key in ("runs", "failed", "covered", "power_constrained"):
            out[f"{p['name']}_{key}"] = 0
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    if not 0 <= start < stop <= prereg["items"]:
        raise SystemExit(f"bad item range [{start}, {stop})")
    emap = sky_map(prereg)
    model = TOOL.sky_model(emap, prereg["n_events"], prereg["lmax"])
    make_rng = rng_factory_for("numpy-pcg64")
    out = empty(prereg)
    gens = [(p, model.toy_generator("plug-in", theta_of(p["dipole"], prereg["lmax"]))) for p in prereg["points"]]
    for i in range(start, stop):
        for p, gen in gens:
            name = p["name"]
            out[f"{name}_runs"] += 1
            counts = gen(make_rng(toy_seed(p["seed"], i)), i).main
            try:
                fit = TOOL.multipole_fit(emap, counts, prereg["lmax"])
                if fit["singular"] or not fit["a"][0] > 0:
                    raise TOOL.SkyError("no dipole")
                dip = {"vector": fit["dipole"]["vector"], "covariance_isotropic": fit["dipole"]["covariance"]}
                ul = TOOL._amplitude_upper_limit(dip, prereg["cl"])
            except (TOOL.SkyError, ArithmeticError):
                out[f"{name}_failed"] += 1
                continue
            limit = ul["upper_limit"]
            if limit is None or not math.isfinite(limit):
                out[f"{name}_failed"] += 1
                continue
            out[f"{name}_covered"] += int(limit >= p["amplitude"])
            out[f"{name}_power_constrained"] += int(bool(ul["power_constrained"]))
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    cl, m = prereg["cl"], len(prereg["points"])
    z = NormalDist().inv_cdf(1.0 - prereg["family_alpha"] / m)
    rows, ok = [], True
    for p in prereg["points"]:
        name = p["name"]
        n = merged[f"{name}_runs"]
        if n != prereg["items"]:
            raise SystemExit(f"point {name}: {n} runs, preregistered {prereg['items']}")
        cov = merged[f"{name}_covered"] / n  # failures are in the denominator and do not cover (ruling (a))
        line = cl - z * math.sqrt(cl * (1.0 - cl) / n)
        passed = cov >= line
        ok = ok and passed
        rows.append({"point": name, "amplitude": p["amplitude"], "runs": n, "failed": merged[f"{name}_failed"],
                     "covered": merged[f"{name}_covered"], "coverage": cov,
                     "coverage_sd": math.sqrt(cov * (1.0 - cov) / n), "pass_line": line,
                     "power_constrained_fraction": merged[f"{name}_power_constrained"] / n,
                     "verdict": "pass" if passed else "fail"})
    return {"study": prereg["study"], "z": z, "m": m, "points": rows, "verdict": "pass" if ok else "fail"}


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
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

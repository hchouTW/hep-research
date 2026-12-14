"""Shared code of the T2-F4 look-elsewhere studies (task spec Part B section 7.1 item 2 and the R1 approximation rule;
T2 follow-up plan, section T2-F4) for skills/hep-statistics/scripts/look_elsewhere.py brute and gross-vitells.
Development record (source repository only); not a command-line tool (see brute_size.py and gv_approx.py).

Scan geometry (every configuration): 50 bins of width 2 on [0, 100] (centers 1, 3, ..., 99), a flat known background
`background` per bin, a Gaussian signal of width `width` (the tool's template, unit total over the bins) scanned on the
46 grid points 5, 7, ..., 95. This is the geometry of tests/skills/hep_statistics/test_look_elsewhere.py (S05).

brute_size: pseudo-experiment j of configuration k draws its observed counts under the background-only hypothesis,
n_i ~ Poisson(b_i), from numpy default_rng(toy_ensemble.toy_seed(seed + k, j)), then the tool seed from the same
generator (integers(0, 2**62)); it runs look_elsewhere.py brute end to end through its command line (main, in process,
stdout captured as the JSON a user reads) with --toys inner_toys --seed <tool seed>, and counts a rejection at level
alpha when the reported global p is at most alpha. A global p that no inner toy reached (global_p None, only the
95% upper bound) counts as p = 0 (a rejection at every level). A run that does not exit 0 or reports no global p also
counts as a rejection (count-as-rejection, the worst case for a size criterion) and is counted by kind. The run's local
p (the scan maximum's asymptotic local p, no trials factor) is counted the same way: the negative control.

gv_approx: toy i of configuration k draws n_i ~ Poisson(b_i) from default_rng(toy_seed(seed + k, i)); the tool's own
q0_scan gives q0 at every grid point, the tool's upcrossings() the number nu of upcrossings of the reference level c0,
and the maximum qmax. The additive counts are: toys, the sums of nu and nu^2, and on a fixed grid of levels g_l the
number of toys with qmax >= g_l and the sum of nu over those toys. They give the tool's Gross-Vitells formula
p_gv(c) = min(1, Phi_bar(sqrt(c)) + <nu> exp(-(c - c0) / 2)) with <nu> from all toys, the brute-force p at every grid
level, and the exact covariance of the two (the same toys feed both), so sigma_comb includes the error of <nu>.
All inputs SYNTHETIC.
"""
import contextlib
import io
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(1, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

import numpy as np  # noqa: E402

import look_elsewhere as le  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

LEVEL_KEYS = {0.05: "a05", 0.01: "a01"}
BINS = 50
GRID_POINTS = 46


def scan_doc(conf: dict, observed) -> dict:
    """The tool's input for configuration conf with the given observed counts."""
    return {"background": [float(conf["background"])] * BINS, "observed": [int(v) for v in observed],
            "scan": {"parameter": "mass", "grid": [5.0 + 2.0 * k for k in range(GRID_POINTS)],
                     "bin_centers": [1.0 + 2.0 * i for i in range(BINS)],
                     "signal_shape": {"kind": "gaussian", "width": float(conf["width"])}}}


def geometry(conf: dict):
    """(background, templates) of a configuration, through the tool's own load()."""
    b, _, _, t, _ = le.load(scan_doc(conf, [0] * BINS))
    return b, t


def normal_quantile(prob: float) -> float:
    return NormalDist().inv_cdf(prob)


def phi_bar(x: float) -> float:
    return 0.5 * math.erfc(x / math.sqrt(2.0))


# ------------------------------------------------------------------ size rule (brute_size)
def size_delta(alpha: float) -> float:
    """CMB-2 delta at C = 1 - alpha: min(0.03, 0.3 (1 - C))."""
    return min(0.03, 0.3 * alpha)


def size_toy_count(alpha: float, m: int, family_alpha: float = 0.05) -> int:
    """N >= z^2_{1 - family_alpha / m} C (1 - C) / delta^2 at C = 1 - alpha, and the binomial error <= 0.01."""
    c = 1.0 - alpha
    z = normal_quantile(1.0 - family_alpha / m)
    return max(math.ceil(z * z * c * (1.0 - c) / size_delta(alpha) ** 2), math.ceil(c * (1.0 - c) / 1e-4))


def run_main(argv: list) -> tuple[int, dict]:
    """look_elsewhere.main(argv) in process: (exit code, the JSON it printed). A SystemExit is read as the exit code."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = le.main([str(a) for a in argv])
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 2
    try:
        doc = json.loads(buf.getvalue())
    except json.JSONDecodeError:
        doc = {}
    return int(code or 0), doc


def brute_keys(prereg: dict) -> list:
    keys = ["runs", "ok", "failed", "rejected", "incomplete", "p_missing", "no_exceedance", "floored_to_local",
            "low_count_warned"]
    for alpha in prereg["alphas"]:
        keys += [f"global_rej_{LEVEL_KEYS[alpha]}", f"local_rej_{LEVEL_KEYS[alpha]}"]
    return keys


def brute_empty(prereg: dict) -> dict:
    return {c["name"]: {k: 0 for k in brute_keys(prereg)} for c in prereg["configurations"]}


def brute_tally(cell: dict, prereg: dict, code: int, doc: dict) -> None:
    """Add one run's outcome to the configuration's counts (module docstring: count-as-rejection)."""
    cell["runs"] += 1
    kind = {0: "ok", 1: "failed", 2: "rejected", 3: "incomplete"}.get(code, "failed")
    cell[kind] += 1
    g = doc.get("global") if isinstance(doc.get("global"), dict) else {}
    p_global = g.get("global_p")
    if code == 0 and p_global is None and "global_p_upper_95" in g:
        cell["no_exceedance"] += 1
        p_global = 0.0
    if code == 0 and isinstance(p_global, (int, float)) and "fell below the local" in str(g.get("note", "")):
        cell["floored_to_local"] += 1
    if code != 0 or not isinstance(p_global, (int, float)):
        p_global = None
        cell["p_missing"] += 1
    if any(str(w).startswith("asymptotic-counts") for w in doc.get("warnings", [])):
        cell["low_count_warned"] += 1
    mx = doc.get("max") if isinstance(doc.get("max"), dict) else {}
    p_local = mx.get("local_p") if code == 0 else None
    for alpha in prereg["alphas"]:
        key = LEVEL_KEYS[alpha]
        cell[f"global_rej_{key}"] += int(p_global is None or p_global <= alpha)
        cell[f"local_rej_{key}"] += int(not isinstance(p_local, (int, float)) or p_local <= alpha)


def brute_run(prereg: dict, start: int, stop: int) -> dict:
    """Items start <= i < stop; item i is pseudo-experiment i % N of configuration i // N."""
    per = prereg["runs_per_configuration"]
    out = brute_empty(prereg)
    tables = {c["name"]: geometry(c)[0] for c in prereg["configurations"]}
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "scan.json"
        for i in range(start, stop):
            k, j = divmod(i, per)
            conf = prereg["configurations"][k]
            rng = np.random.default_rng(toy_seed(prereg["seed"] + k, j))
            observed = rng.poisson(tables[conf["name"]])
            tool_seed = int(rng.integers(0, 2 ** 62))
            path.write_text(json.dumps(scan_doc(conf, observed)), encoding="utf-8")
            code, doc = run_main(["brute", "--input", path, "--toys", prereg["inner_toys"], "--seed", tool_seed])
            brute_tally(out[conf["name"]], prereg, code, doc)
    return out


def brute_verdict(prereg: dict, merged: dict) -> dict:
    """The preregistered size verdict (brute_size.prereg.json "rule")."""
    per, rows, complete = prereg["runs_per_configuration"], [], True
    for conf in prereg["configurations"]:
        cell = merged[conf["name"]]
        complete &= cell["runs"] == per
        for alpha in prereg["alphas"]:
            key, bound = LEVEL_KEYS[alpha], alpha + size_delta(alpha)
            rej = cell[f"global_rej_{key}"]
            share = rej / cell["runs"] if cell["runs"] else None
            rows.append({"configuration": conf["name"], "alpha": alpha, "runs": cell["runs"], "rejections": rej,
                         "rejection_share": share, "bound": bound,
                         "binomial_error": None if share is None else math.sqrt(share * (1 - share) / cell["runs"]),
                         "passes": share is not None and share <= bound})
    nc_conf, nc_alpha = prereg["negative_control"]["configuration"], prereg["negative_control"]["alpha"]
    cell = merged[nc_conf]
    nc_rej = cell[f"local_rej_{LEVEL_KEYS[nc_alpha]}"]
    nc_share = nc_rej / cell["runs"] if cell["runs"] else None
    nc_bound = nc_alpha + size_delta(nc_alpha)
    control = {"configuration": nc_conf, "alpha": nc_alpha, "runs": cell["runs"], "local_rejections": nc_rej,
               "rejection_share": nc_share, "bound": nc_bound, "rejected": nc_share is not None and nc_share > nc_bound}
    recorded = {c["name"]: {f"local_share_{LEVEL_KEYS[a]}": merged[c["name"]][f"local_rej_{LEVEL_KEYS[a]}"]
                            / max(merged[c["name"]]["runs"], 1) for a in prereg["alphas"]}
                for c in prereg["configurations"]}
    if not complete:
        status = "inconclusive"
    elif all(r["passes"] for r in rows) and control["rejected"]:
        status = "pass"
    else:
        status = "fail"
    outcomes = {c["name"]: {k: merged[c["name"]][k] for k in ("ok", "failed", "rejected", "incomplete", "p_missing",
                                                              "no_exceedance", "floored_to_local", "low_count_warned")}
                for c in prereg["configurations"]}
    return {"study": prereg["study"], "verdict": status, "comparisons": rows, "negative_control": control,
            "local_p_shares_recorded": recorded, "outcomes": outcomes}


# ------------------------------------------------------------------ R1 approximation rule (gv_approx)
def level_grid(prereg: dict):
    g = prereg["level_grid"]
    return np.arange(int(g["count"])) * float(g["step"])


def gv_p(nu_avg: float, c: float, c0: float) -> float:
    """The tool's Gross-Vitells global p at level c (look_elsewhere.gross_vitells): min(1, p_local + <N(c0)> e^...)."""
    return min(1.0, phi_bar(math.sqrt(c)) + nu_avg * math.exp(-(c - c0) / 2))


def gv_empty(prereg: dict) -> dict:
    n_levels = int(prereg["level_grid"]["count"])
    return {c["name"]: {"toys": 0, "nu_sum": 0, "nu2_sum": 0, "count_ge": [0] * n_levels, "nu_ge_sum": [0] * n_levels}
            for c in prereg["configurations"]}


def gv_add(cell: dict, levels, qmax, nu) -> None:
    above = qmax[:, None] >= levels[None, :]
    cell["toys"] += int(qmax.size)
    cell["nu_sum"] += int(nu.sum())
    cell["nu2_sum"] += int((nu * nu).sum())
    cell["count_ge"] = [a + int(b) for a, b in zip(cell["count_ge"], above.sum(axis=0))]
    cell["nu_ge_sum"] = [a + int(b) for a, b in zip(cell["nu_ge_sum"], (nu[:, None] * above).sum(axis=0))]


def gv_run(prereg: dict, start: int, stop: int, batch: int = 2000) -> dict:
    """Items start <= i < stop; item i is toy i of every configuration."""
    out, levels, c0 = gv_empty(prereg), level_grid(prereg), float(prereg["reference_level_c0"])
    for k, conf in enumerate(prereg["configurations"]):
        b, t = geometry(conf)
        for lo in range(start, stop, batch):
            hi = min(stop, lo + batch)
            n = np.stack([np.random.default_rng(toy_seed(prereg["seed"] + k, i)).poisson(b) for i in range(lo, hi)])
            q = le.q0_scan(n.astype(float), b, t)
            gv_add(out[conf["name"]], levels, q.max(axis=1), le.upcrossings(q, c0).astype(np.int64))
    return out


def gv_compare(cell: dict, levels, c0: float, target: float):
    """Place the level of a target p (smallest grid level whose Gross-Vitells p from the merged <nu> is <= target)
    and return (level index, p_gv, p_brute, relative difference, sigma_comb, extra) or None if no grid level reaches it."""
    n = cell["toys"]
    nu_avg = cell["nu_sum"] / n
    var_nu = cell["nu2_sum"] / n - nu_avg ** 2
    idx = next((i for i, c in enumerate(levels) if gv_p(nu_avg, float(c), c0) <= target), None)
    if idx is None:
        return None
    c = float(levels[idx])
    p_e, p_b = gv_p(nu_avg, c, c0), cell["count_ge"][idx] / n
    expo = math.exp(-(c - c0) / 2)
    var_e = expo ** 2 * var_nu / n
    var_b = p_b * (1 - p_b) / n
    cov = expo * (cell["nu_ge_sum"][idx] / n - nu_avg * p_b) / n
    if p_b > 0:
        rel = p_e / p_b - 1
        var_r = var_e / p_b ** 2 + p_e ** 2 * var_b / p_b ** 4 - 2 * p_e * cov / p_b ** 3
        sigma = math.sqrt(max(var_r, 0.0))
    else:
        rel, sigma = None, None
    extra = {"level_q0": c, "exceedances": cell["count_ge"][idx], "mean_upcrossings_c0": nu_avg,
             "mean_upcrossings_error": math.sqrt(var_nu / n), "p_local": phi_bar(math.sqrt(c))}
    return idx, p_e, p_b, rel, sigma, extra


def gv_verdict(prereg: dict, merged: dict) -> dict:
    """The preregistered R1 approximation verdict (gv_approx.prereg.json "verdict_rule")."""
    levels, c0, z = level_grid(prereg), float(prereg["reference_level_c0"]), prereg["z"]
    z_beta = normal_quantile(1 - prereg["beta"])
    complete = all(merged[c["name"]]["toys"] == prereg["toys_per_configuration"] for c in prereg["configurations"])
    rows, ok = [], True
    for conf in prereg["configurations"]:
        cell = merged[conf["name"]]
        for tgt in prereg["targets"]:
            res = gv_compare(cell, levels, c0, tgt["p"])
            row = {"configuration": conf["name"], "target_p": tgt["p"], "tau_approx": tgt["tau_approx"]}
            if res is None or res[3] is None:
                row.update(passes=False, reason="no grid level or no exceedance")
                ok = False
            else:
                _, p_e, p_b, rel, sigma, extra = res
                bound = tgt["tau_approx"] + z * sigma
                row.update(p_gv=p_e, p_brute=p_b, relative_difference=rel, sigma_comb=sigma, bound=bound,
                           passes=abs(rel) <= bound, power_condition=(z + z_beta) * sigma <= tgt["tau_approx"], **extra)
                ok &= row["passes"]
            rows.append(row)
    nc = prereg["negative_control"]
    cell = merged[nc["configuration"]]
    res = gv_compare(cell, levels, c0, nc["target_p"])
    control = {"configuration": nc["configuration"], "target_p": nc["target_p"], "tau_approx": nc["tau_approx"]}
    valid = False
    if res is not None and res[3] is not None:
        _, _, p_b, _, _, extra = res
        p_loc = extra["p_local"]
        rel = p_loc / p_b - 1
        sigma = math.sqrt(p_loc ** 2 * (p_b * (1 - p_b) / cell["toys"]) / p_b ** 4)
        bound = nc["tau_approx"] + z * sigma
        trials = p_b / p_loc
        valid = trials >= nc["min_trials_factor"]
        control.update(p_local=p_loc, p_brute=p_b, relative_difference=rel, sigma_comb=sigma, bound=bound,
                       trials_factor=trials, rejected=abs(rel) > bound, level_q0=extra["level_q0"],
                       required_design=nc["tau_approx"] + (z + 3.1) * sigma)
    if not complete or not valid:
        status = "inconclusive"
    elif ok and control.get("rejected"):
        status = "pass"
    else:
        status = "fail"
    bias = {r["configuration"]: r.get("relative_difference") for r in rows if r["target_p"] == 0.1}
    return {"study": prereg["study"], "verdict": status, "comparisons": rows, "negative_control": control,
            "bias_at_p_0_1": bias, "toys": {c["name"]: merged[c["name"]]["toys"] for c in prereg["configurations"]}}


# ------------------------------------------------------------------ command line of the study scripts
def main_for(run, verdict, title: str):
    def main(argv=None) -> int:
        import argparse
        ap = argparse.ArgumentParser(description=title)
        sub = ap.add_subparsers(dest="cmd", required=True)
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
        if args.cmd == "run":
            if not 0 <= args.start < args.stop <= prereg["items"]:
                print(f"range [{args.start}, {args.stop}) outside [0, {prereg['items']})", file=sys.stderr)
                return 2
            Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop)) + "\n", encoding="utf-8")
            return 0
        merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
        merged = merged.get("results") or merged.get("merged") or merged  # batch_campaign merge nests the counts
        res = verdict(prereg, merged)
        print(json.dumps(res, indent=1))
        return 0 if res["verdict"] == "pass" else 1
    return main

"""MOD-3 study acceptance: bias tests with injected signals and coverage of discrete profiling (task spec Part B
section 6.4 MOD-3 acceptance; coverage part of the section 7.1 test set). Development record (source repository only).

Every item is one toy index j. Each configuration c (preregistration order over part A then part B) draws its toy
spectrum Poisson(b + S s) with numpy.random.default_rng(toy_ensemble.toy_seed(seed + c, j)); b is the configuration's
true background (a function of core/stats/background_families.py with fixed parameters, or the preregistered
"modexp" shape outside every family), s the unit Gaussian signal of the spectrum.

Part A (bias of a signal yield with the spurious signal carried). Per chunk, deterministically: the spurious-signal
scan of the configuration's function on the background-only Asimov template b (background_families.yield_scan,
spurious_signal.verdict with the preregistered threshold); S_spur(m) the signed yield at the signal mass. Per toy: the
background-only fit, then the signal-plus-background fit started from it (as background_functions.py signal-fit); a
run fails when either fit does not converge. Counted: runs, failed, covered (|mu-hat - S| <= sqrt(error^2 +
max|S_spur|^2), the tool's total_error) and, over runs not failed, the sums of d and d^2, d = mu-hat - (S +
S_spur(m)); function_accepted = 1 per chunk when the scan is below the threshold.

Part B (coverage of discrete profiling). The candidates' envelope interval (background_functions.py _envelope, the
tool's own code: free fits, Lambda(mu) = min_f [2 NLL_f(mu) + penalty k_f], interval {Lambda - min <= z^2}) on each
toy. Configurations whose truth is a candidate test the envelope interval with all candidates (covered_envelope);
configurations whose truth is outside the family run the tool's procedure: the candidates whose spurious signal on
the truth's Asimov template exceeds the threshold are left out, and the total interval carries the largest spurious
signal of the retained candidates (covered_total). A run fails when the envelope cannot be built.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
Every tolerance is read from a machine-readable key of the preregistration (REQUIRED_KEYS). All inputs SYNTHETIC.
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

from core.stats import background_families as BF  # noqa: E402
from core.stats import spurious_signal as SS  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

REQUIRED_KEYS = ("study", "items", "chunk_size", "chunks", "seed", "family_alpha", "beta", "coverage_level",
                 "coverage_delta", "binomial_error_max", "power_tolerance_relative", "max_failed_fraction",
                 "spurious_threshold", "spectra", "part_a", "part_b")


def _tool():
    spec = importlib.util.spec_from_file_location("mod3_study_background_functions",
                                                  PLUGIN / "skills" / "hep-statistics" / "scripts"
                                                  / "background_functions.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def configurations(prereg: dict) -> list:
    """Part A then part B, in preregistration order; the index is the seed offset."""
    return [dict(c, part="a") for c in prereg["part_a"]["configurations"]] + \
        [dict(c, part="b") for c in prereg["part_b"]["configurations"]]


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"the preregistration lacks {missing}")
    names = [c["name"] for c in configurations(prereg)]
    if len(set(names)) != len(names):
        raise SystemExit("configuration names repeat")
    for c in configurations(prereg):
        if c["spectrum"] not in prereg["spectra"]:
            raise SystemExit(f"configuration {c['name']}: unknown spectrum")
    if prereg["chunks"] != math.ceil(prereg["items"] / prereg["chunk_size"]):
        raise SystemExit("chunks != ceil(items / chunk_size)")


def edges_of(sp: dict) -> list:
    return [sp["lo"] + sp["bin_width"] * i for i in range(sp["bins"] + 1)]


def truth_counts(sp: dict, truth: dict):
    """Expected background counts per bin of a preregistered truth."""
    import numpy as np
    edges = edges_of(sp)
    if truth["kind"] == "function":
        return BF.Model(truth["function"], edges, sp.get("sqrt_s")).background(truth["theta"])
    if truth["kind"] == "modexp":       # norm exp(-slope u) (1 + amp sin(freq u)) per unit x, integrated over each bin
        m = BF.Model({"family": "expo-poly", "order": 1}, edges)
        dens = truth["norm"] * np.exp(-truth["slope"] * m.u) * (1 + truth["amp"] * np.sin(truth["freq"] * m.u))
        return np.sum(m.weights * dens, axis=1)
    raise SystemExit(f"unknown truth kind {truth['kind']}")


def scan_masses(sp: dict) -> list:
    sc = sp["spurious_scan"]
    n = int(round((sc["stop"] - sc["start"]) / sc["step"])) + 1
    return [sc["start"] + sc["step"] * i for i in range(n)]


def spurious(prereg: dict, sp: dict, function: dict, template) -> dict:
    scan = BF.yield_scan(function, edges_of(sp), template, scan_masses(sp), sp["signal"]["width"], sp.get("sqrt_s"))
    if scan["failed_masses"]:
        return {"record": None, "at_signal_mass": None}
    rec = SS.verdict(scan["rows"], SS.threshold(prereg["spurious_threshold"]))
    at = [r["yield"] for r in scan["rows"] if abs(r["mass"] - sp["signal"]["mass"]) < 1e-9]
    if len(at) != 1:
        raise SystemExit("the signal mass is not one of the scan masses")
    return {"record": rec, "at_signal_mass": at[0]}


def run(prereg: dict, start: int, stop: int) -> dict:
    import numpy as np
    check_prereg(prereg)
    confs = configurations(prereg)
    tool = _tool()
    level = NormalDist().inv_cdf(0.5 + prereg["coverage_level"] / 2) ** 2
    out, setup = {}, {}
    for conf in confs:
        n, sp = conf["name"], prereg["spectra"][conf["spectrum"]]
        edges = edges_of(sp)
        b = truth_counts(sp, conf["truth"] if conf["part"] == "b" else sp["truth"])
        s = BF.signal_template(edges, sp["signal"]["mass"], sp["signal"]["width"])
        st = {"edges": edges, "b": b, "s": s, "sp": sp}
        if conf["part"] == "a":
            st["spur"] = spurious(prereg, sp, conf["function"], b)
            acc = st["spur"]["record"] is not None and st["spur"]["record"]["verdict"] == "below-threshold"
            out.update({f"{n}_runs": 0, f"{n}_failed": 0, f"{n}_covered": 0, f"{n}_sum_d": 0.0, f"{n}_sum_d2": 0.0,
                        f"{n}_function_accepted": int(acc)})
        else:
            cands = prereg["part_b"]["candidates"]
            keep, syst = list(range(len(cands))), 0.0
            if conf["truth_outside_family"]:
                recs = [spurious(prereg, sp, f, b)["record"] for f in cands]
                keep = [i for i, r in enumerate(recs) if r is not None and r["verdict"] == "below-threshold"]
                syst = max((SS.systematic(recs[i]) for i in keep), default=0.0)
            models = {}
            for i in keep:
                m = BF.Model(cands[i], edges, sp.get("sqrt_s"))
                m.signal = s
                models[BF.label(cands[i])] = m
            st.update(models=models, syst=syst)
            out.update({f"{n}_runs": 0, f"{n}_failed": 0, f"{n}_covered_envelope": 0, f"{n}_covered_total": 0,
                        f"{n}_retained_candidates": len(keep)})
        setup[n] = st
    for j in range(start, stop):
        for c, conf in enumerate(confs):
            n, S = conf["name"], float(conf["injected"])
            st = setup[n]
            rng = np.random.default_rng(toy_seed(prereg["seed"] + c, j))
            y = rng.poisson(st["b"] + S * st["s"]).astype(float)
            out[f"{n}_runs"] += 1
            if conf["part"] == "a":
                m = BF.Model(conf["function"], st["edges"], st["sp"].get("sqrt_s"))
                m.signal = st["s"]
                bkg = BF.fit(m, y, None)
                r = BF.fit(m, y, "free", [list(bkg["theta"]) + [0.0]] if bkg["theta"] is not None else ())
                if not (bkg["converged"] and r["converged"]):
                    out[f"{n}_failed"] += 1
                    continue
                mu, err = float(r["mu"]), math.sqrt(float(r["cov"][-1, -1]))
                sp_rec = st["spur"]
                tot = SS.total_error(err, sp_rec["record"]) if sp_rec["record"] is not None else err
                out[f"{n}_covered"] += int(abs(mu - S) <= tot)
                d = mu - (S + (sp_rec["at_signal_mass"] or 0.0))
                out[f"{n}_sum_d"] += d
                out[f"{n}_sum_d2"] += d * d
            else:
                if not st["models"]:
                    out[f"{n}_failed"] += 1
                    continue
                try:
                    env, lo, hi = tool._envelope(st["models"], y, prereg["part_b"]["penalty_per_parameter"], level)
                except BF.FamilyError:
                    out[f"{n}_failed"] += 1
                    continue
                mu0, Ssp = env["mu_hat"], st["syst"]
                tlo, thi = mu0 - math.hypot(mu0 - lo, Ssp), mu0 + math.hypot(hi - mu0, Ssp)
                out[f"{n}_covered_envelope"] += int(lo <= S <= hi)
                out[f"{n}_covered_total"] += int(tlo <= S <= thi)
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    """Section 7.1 coverage rule (CMB-2 pattern) per configuration: covered / runs >= C - delta, failed runs count as
    not covering, binomial error at the nominal level <= binomial_error_max. Families (each at family_alpha):
    A-coverage (every part A configuration, |mu-hat - S| <= total error), A-recovery (part A with injected > 0, the R1
    agreement rule |mean d| <= z_(1 - alpha / (2 m)) sd(d) / sqrt(n), valid only when (z + z_(1 - beta)) sd / sqrt(n) <=
    power_tolerance_relative x injected), B-envelope (part B, truth a candidate: the envelope interval), B-total (part
    B, truth outside the family: the total interval). Inconclusive when a run count differs from the
    preregistration, more than max_failed_fraction of a configuration's runs failed, a part A function was not
    accepted by its spurious-signal scan in every chunk, a part B outside-family configuration retained no candidate,
    or a power condition fails; otherwise pass when every test passes, fail when any fails."""
    check_prereg(prereg)
    confs, n_req, a = configurations(prereg), prereg["items"], prereg["family_alpha"]
    C, delta = prereg["coverage_level"], prereg["coverage_delta"]
    if abs(delta - min(0.03, 0.3 * (1.0 - C))) > 1e-12:
        raise SystemExit("coverage_delta is not min(0.03, 0.3 (1 - C))")
    rec_confs = [c for c in confs if c["part"] == "a" and c["injected"] > 0]
    m_rec = len(rec_confs)
    z_rec = NormalDist().inv_cdf(1 - a / (2 * m_rec)) if m_rec else float("nan")
    z_beta = NormalDist().inv_cdf(1 - prereg["beta"])
    rows, ok, reasons = [], True, []
    for conf in confs:
        name = conf["name"]
        n, f = merged.get(f"{name}_runs", 0), merged.get(f"{name}_failed", 0)
        if n != n_req:
            reasons.append(f"{name}: {n} runs, {n_req} preregistered")
        if f > prereg["max_failed_fraction"] * n:
            reasons.append(f"{name}: {f} failed runs")
        berr_nominal = math.sqrt(C * (1 - C) / n) if n else float("nan")
        if not berr_nominal <= prereg["binomial_error_max"]:
            reasons.append(f"{name}: binomial error at the nominal level {berr_nominal:.4g}")
        row = {"configuration": name, "part": conf["part"], "spectrum": conf["spectrum"],
               "injected": conf["injected"], "runs": n, "failed": f, "nominal": C, "delta": delta}
        if conf["part"] == "a":
            k = merged.get(f"{name}_covered", 0)
            acc = merged.get(f"{name}_function_accepted", 0)
            if acc != prereg["chunks"]:
                reasons.append(f"{name}: function accepted by the spurious-signal scan in {acc} of "
                               f"{prereg['chunks']} chunks")
            cov = k / n if n else float("nan")
            row.update(family="A-coverage", function=BF.label(conf["function"]), covered=k, coverage=cov,
                       binomial_error=math.sqrt(cov * (1 - cov) / n) if n else float("nan"),
                       coverage_pass=bool(n and cov >= C - delta))
            ok &= row["coverage_pass"]
            if conf["injected"] > 0:
                nn = n - f
                mean = merged.get(f"{name}_sum_d", 0.0) / nn if nn else float("nan")
                var = (merged.get(f"{name}_sum_d2", 0.0) - nn * mean * mean) / (nn - 1) if nn > 1 else float("nan")
                sig_c = math.sqrt(max(var, 0.0) / nn) if nn else float("nan")
                tol = prereg["power_tolerance_relative"] * conf["injected"]
                powered = bool((z_rec + z_beta) * sig_c <= tol)
                if not powered:
                    reasons.append(f"{name}: power condition fails")
                row.update(mean_d=mean, sd_d=math.sqrt(max(var, 0.0)), sigma_comb=sig_c, z=z_rec,
                           recovery_bound=z_rec * sig_c, power_tolerance=tol, power_condition=powered,
                           recovery_pass=bool(abs(mean) <= z_rec * sig_c))
                ok &= row["recovery_pass"]
        else:
            key = "covered_total" if conf["truth_outside_family"] else "covered_envelope"
            k = merged.get(f"{name}_{key}", 0)
            if conf["truth_outside_family"] and merged.get(f"{name}_retained_candidates", 0) == 0:
                reasons.append(f"{name}: no candidate retained by the spurious-signal test")
            cov = k / n if n else float("nan")
            other = merged.get(f"{name}_covered_envelope" if conf["truth_outside_family"] else f"{name}_covered_total",
                               0)
            row.update(family="B-total" if conf["truth_outside_family"] else "B-envelope", covered=k, coverage=cov,
                       binomial_error=math.sqrt(cov * (1 - cov) / n) if n else float("nan"),
                       coverage_pass=bool(n and cov >= C - delta),
                       other_interval_coverage=other / n if n else float("nan"),
                       retained_candidates_summed_over_chunks=merged.get(f"{name}_retained_candidates", 0))
            ok &= row["coverage_pass"]
        rows.append(row)
    fams = {}
    for r in rows:
        fams[r["family"]] = fams.get(r["family"], 0) + 1
    return {"study": prereg["study"], "families": {k: {"m": v, "z": NormalDist().inv_cdf(1 - a / v)}
                                                  for k, v in fams.items()},
            "m_recovery": m_rec, "rows": rows, "inconclusive_reasons": reasons,
            "verdict": "inconclusive" if reasons else ("pass" if ok else "fail")}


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
    check_prereg(prereg)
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

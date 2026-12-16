"""SEL-5 study variation_null: with purely statistical cut variations the p-values of the variation tests of
skills/hep-statistics/scripts/cutflow_stats.py are uniform, and real cut-dependent biases, when injected, are detected
(task spec Part B section 6.6 SEL-5, acceptance). Development record (source repository only). The configuration is
variation_null.prereg.json.

Each toy draws, from numpy PCG64(toy_seed(seed, i)) and in this order, the samples of six settings (see the
preregistration): U1 Barlow test of one half-sample subset (mean of Gaussian events, plug-in errors), U2 trend test of
a nested scan of four cut values (same estimator), U3 Barlow test of efficiency-corrected counts with a simulation
efficiency that changes with the cut, P1 and P2 the U2 and U1 settings with an injected cut-dependent bias. The tests
go through the tool's own code path (variation_set_from_document, _test_pairs, difference_tests, VariationSet.covariance,
_trend); a toy whose Barlow precondition subset-error-larger fails (the tool would switch to the bootstrap) is counted
as routed and as not rejected. The negative control NC is the independent-sample error sqrt(sigma_1^2 + sigma_2^2) on
the U1 samples, computed here.

  run --prereg P --start A --stop B --out F   toys A <= i < B; additive counts only
  verdict --prereg P --merged M               the pre-registered tests (see the preregistration)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))

import importlib.util  # noqa: E402
from statistics import NormalDist  # noqa: E402

import numpy as np  # noqa: E402

from core.stats.toy_ensemble import toy_seed  # noqa: E402

UNIFORM = ("U1", "U2", "U3")
POWER = ("P1", "P2")
QUANTILES = (0.01, 0.05, 0.10, 0.50)


def _tool():
    name = "sel5_study_cutflow_stats"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, ROOT / "skills" / "hep-statistics" / "scripts" / "cutflow_stats.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def _qkey(q: float) -> str:
    return f"{q:.2f}".replace(".", "p")


def _gauss_point(name, cut, x):
    n = len(x)
    return {"name": name, "cut": cut, "value": float(np.mean(x)), "sigma": float(np.std(x, ddof=1) / math.sqrt(n)),
            "events": n}


def _doc(points, mc="none", kind="maximum-likelihood"):
    return {"quantity": "study", "estimator": {"kind": kind, "efficient": True}, "mc_correction": mc,
            "complement_independent": True, "nested": True, "tighter": "higher", "nominal": points[0],
            "variations": points[1:]}


def _p_value(doc, trend: bool):
    """(p-value or None, routed): the decisive p-value of the tool's path for this document."""
    C = _tool()
    vs = C.variation_set_from_document(doc)
    pairs = C._test_pairs(vs)
    if any(not e[3] > 0 for e in vs.nested_excess(pairs)):
        return None, True
    if trend:
        cov, why = vs.covariance()
        tr = C._trend(vs, cov, why)
        return (tr["p_value"] if tr.get("available") else None), False
    return C.difference_tests(vs)[0]["p_value"], False


def _gaussian_set(rng, m: dict, cuts, beta: float):
    """Events x ~ N(beta c, 1), c ~ U(0, 1); the result at cut t is the mean of x over c > t."""
    c = rng.uniform(size=m["events"])
    x = rng.normal(size=m["events"]) + beta * c
    return [_gauss_point(f"c{k}", float(t), x[c > t]) for k, t in enumerate(cuts)]


def _counting_set(rng, m: dict):
    """N ~ Poisson(lambda) data events and M simulation events, c ~ U(0, 1) for both; at cut t the efficiency
    eps_t = m_t / M from the simulation and the result x_t = n_t / eps_t (efficiency-corrected count)."""
    n_events = int(rng.poisson(m["expected_events"]))
    c = rng.uniform(size=n_events)
    cm = rng.uniform(size=m["mc_events"])
    pts = []
    for k, t in enumerate(m["cuts"]):
        n_t = int(np.sum(c > t))
        eps = float(np.sum(cm > t)) / m["mc_events"]
        x = n_t / eps
        pts.append({"name": f"c{k}", "cut": float(t), "value": x, "sigma": math.sqrt(n_t) / eps,
                    "mc_sigma": abs(x) * math.sqrt(eps * (1 - eps) / m["mc_events"]) / eps, "events": n_t})
    return pts


def run(prereg: dict, start: int, stop: int) -> dict:
    s = prereg["settings"]
    out = {"toys": 0}
    for name in UNIFORM + POWER + ("NC",):
        out[f"{name}_routed"] = 0
        out[f"{name}_undefined"] = 0
        for q in QUANTILES:
            out[f"{name}_le_{_qkey(q)}"] = 0
    zdist = NormalDist()

    def add(name, p, routed):
        if routed:
            out[f"{name}_routed"] += 1
            return
        if p is None:
            out[f"{name}_undefined"] += 1
            return
        for q in QUANTILES:
            out[f"{name}_le_{_qkey(q)}"] += int(p <= q)
    for i in range(start, stop):
        rng = np.random.Generator(np.random.PCG64(toy_seed(prereg["seed"], i)))
        u1 = _gaussian_set(rng, s["U1"], s["U1"]["cuts"], 0.0)
        add("U1", *_p_value(_doc(u1), False))
        f, t = u1
        naive = math.hypot(f["sigma"], t["sigma"])
        add("NC", 2.0 * (1.0 - zdist.cdf(abs(t["value"] - f["value"]) / naive)), False)
        u2 = _gaussian_set(rng, s["U2"], s["U2"]["cuts"], 0.0)
        add("U2", *_p_value(_doc(u2), True))
        u3 = _counting_set(rng, s["U3"])
        add("U3", *_p_value(_doc(u3, mc="changes-with-cut", kind="counting"), False))
        p1 = _gaussian_set(rng, s["P1"], s["P1"]["cuts"], s["P1"]["beta"])
        add("P1", *_p_value(_doc(p1), True))
        p2 = _gaussian_set(rng, s["P2"], s["P2"]["cuts"], s["P2"]["beta"])
        add("P2", *_p_value(_doc(p2), False))
        out["toys"] += 1
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    n = prereg["items"]
    if merged.get("toys") != n:
        return {"verdict": "incomplete", "reason": f"{merged.get('toys')} toys merged, {n} pre-registered"}
    t = prereg["tests"]
    m = len(UNIFORM) * len(QUANTILES)
    z = NormalDist().inv_cdf(1.0 - t["family_alpha"] / (2 * m))
    zb = NormalDist().inv_cdf(1.0 - t["beta"])
    tau = t["tau_approx_relative"]
    res = {"z": z, "z_beta": zb, "m": m, "toys": n, "uniformity": [], "power": [], "routed": {}}
    ok, power_ok = True, True
    for name in UNIFORM:
        res["routed"][name] = merged[f"{name}_routed"]
        for q in QUANTILES:
            frac = merged[f"{name}_le_{_qkey(q)}"] / n
            sig = math.sqrt(q * (1 - q) / n)
            band = tau * q + z * sig
            passed = abs(frac - q) <= band
            cond = (z + zb) * sig <= tau * q
            ok &= passed
            power_ok &= cond
            res["uniformity"].append({"setting": name, "quantile": q, "fraction": frac, "difference": frac - q,
                                      "band": band, "passed": passed, "power_condition": cond})
    q = t["control_quantile"]
    frac = merged[f"NC_le_{_qkey(q)}"] / n
    sig = math.sqrt(q * (1 - q) / n)
    nc_rejected = abs(frac - q) > tau * q + z * sig
    nc_requirement = abs(frac - q) >= tau * q + (z + 3.1) * sig
    res["negative_control"] = {"quantile": q, "fraction": frac, "band": tau * q + z * sig, "rejected": nc_rejected,
                               "error_meets_requirement": nc_requirement}
    det = True
    for name in POWER:
        rate = merged[f"{name}_le_{_qkey(t['detection_level'])}"] / n
        passed = rate >= t["detection_rate_min"]
        det &= passed
        res["power"].append({"setting": name, "detection_rate": rate, "passed": passed,
                             "routed": merged[f"{name}_routed"]})
    routed_frac = max(merged[f"{x}_routed"] + merged[f"{x}_undefined"] for x in UNIFORM + POWER) / n
    res["max_routed_or_undefined_fraction"] = routed_frac
    if not (ok and nc_rejected and det):
        res["verdict"] = "fail"
    elif not power_ok or not nc_requirement or routed_frac > t["routed_fraction_max"]:
        res["verdict"] = "inconclusive"
    else:
        res["verdict"] = "pass"
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run")
    run_parser.add_argument("--prereg", required=True)
    run_parser.add_argument("--start", type=int, required=True)
    run_parser.add_argument("--stop", type=int, required=True)
    run_parser.add_argument("--out", required=True)
    verdict_parser = sub.add_parser("verdict")
    verdict_parser.add_argument("--prereg", required=True)
    verdict_parser.add_argument("--merged", required=True)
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

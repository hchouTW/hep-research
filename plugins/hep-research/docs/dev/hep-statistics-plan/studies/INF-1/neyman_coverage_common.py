"""Shared code of the INF-1 coverage studies boundary_coverage and nuisance_grid_coverage (task spec Part B section
6.2 INF-1: "boundary-case coverage verified with toys; coverage of FC and Neyman constructions with nuisances is
checked on a declared grid of true nuisance values (including +-2 sigma from the auxiliary measurement)").
Development record (source repository only); not a command-line tool (see the two study scripts).

Coverage toy j of configuration k: random.Random(toy_ensemble.toy_seed(seed + k, j)) draws the main count from
Poisson(nu(mu_true, theta_true)) and the auxiliary measurement from N(theta_true, 1) (the card's unit Gaussian
constraint); the card is bound to that data set and core/stats/intervals.py neyman_grid tests mu_true with the
preregistered inner toys (ensemble and ordering as preregistered, inner seed toy_seed(inner_seed + k, j)). The
interval contains mu_true exactly when the test at mu_true accepts: p > 1 - cl (the engine's rule). A data set whose
observed fit fails counts as not covering (toy_ensemble count-as-noncovering); inner failed toys are counted.
"""
import json
import math
import random
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

from core.stats import extension_points as xp  # noqa: E402
from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

PART = {"feldman-cousins": "two-sided", "upper": "upper"}


def card(prereg: dict, n: int, aux: float) -> dict:
    m = prereg["model"]
    doc = json.loads(json.dumps(m["card"]))
    doc["channels"][0]["observed"] = [n]
    return doc, {"observed": [n], "aux": [aux]}


def cl_tag(cl: float) -> str:
    return f"cl{round(cl * 100)}"


def all_keys(prereg: dict) -> list:
    out = []
    for c in prereg["configurations"]:
        out += [f"{c['name']}_toys", f"{c['name']}_observed_fit_failed"]
        for o in prereg["orderings"]:
            out.append(f"{c['name']}_{o}_inner_failed")
            out += [f"{c['name']}_{o}_{cl_tag(cl)}_covered" for cl in prereg["cls"]]
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    out = dict.fromkeys(all_keys(prereg), 0)
    per, confs = prereg["toys_per_configuration"], prereg["configurations"]
    stop = min(stop, per * len(confs))
    qmu = xp.select(xp.registry(), "test-statistic", prereg["upper_statistic"], options={}, error=ValueError)
    template = ms.from_document(prereg["model"]["card"])
    for i in range(start, stop):
        k, j = divmod(i, per)
        c = confs[k]
        rng = random.Random(toy_seed(prereg["seed"] + k, j))
        th = template.init()
        th[template.index(prereg["model"]["poi"])] = c["mu_true"]
        th[template.index(prereg["model"]["nuisance"])] = c["theta_true"]
        nu = iv.expected_counts(template, th)[0]
        n = ms.poisson_draw(rng, nu)
        aux = c["theta_true"] + rng.gauss(0.0, 1.0)
        doc, blocks = card(prereg, n, aux)
        prob = iv.Problem(ms.from_document(doc, dataset=blocks))
        out[f"{c['name']}_toys"] += 1
        for o in prereg["orderings"]:
            try:
                res = iv.neyman_grid(prob, o, 0.95, [c["mu_true"]], prereg["inner_toys"],
                                     toy_seed(prereg["inner_seed"] + k, j), prereg["ensemble"],
                                     stat_sel=qmu if o == "upper" else None)
            except iv.IntervalsError:
                out[f"{c['name']}_observed_fit_failed"] += 1 if o == prereg["orderings"][0] else 0
                continue
            mu_test = res["rows"][0]["tests"][PART[o]]
            out[f"{c['name']}_{o}_inner_failed"] += mu_test["failed"]
            for cl in prereg["cls"]:
                out[f"{c['name']}_{o}_{cl_tag(cl)}_covered"] += int(mu_test["p"] is not None and mu_test["p"] > 1.0 - cl)
    return out


def delta(cl: float) -> float:
    return min(0.03, 0.3 * (1.0 - cl))


def verdict(prereg: dict, merged: dict) -> dict:
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    per = prereg["toys_per_configuration"]
    rows, ok, complete = [], True, True
    for c in prereg["configurations"]:
        n = counts.get(f"{c['name']}_toys", 0)
        complete &= n == per
        for o in prereg["orderings"]:
            for cl in prereg["cls"]:
                k = counts.get(f"{c['name']}_{o}_{cl_tag(cl)}_covered", 0)
                c_hat = k / n if n else float("nan")
                err = math.sqrt(max(c_hat * (1.0 - c_hat), 0.0) / n) if n else float("nan")
                passed = c_hat >= cl - delta(cl)
                ok &= passed
                rows.append({"configuration": c["name"], "mu_true": c["mu_true"], "theta_true": c["theta_true"],
                             "ordering": o, "cl": cl, "toys": n, "covered": k, "coverage": c_hat,
                             "binomial_error": err, "delta": delta(cl), "pass": passed,
                             "observed_fit_failed": counts.get(f"{c['name']}_observed_fit_failed", 0),
                             "inner_failed": counts.get(f"{c['name']}_{o}_inner_failed", 0)})
    return {"study": prereg["study"], "m": prereg["m"], "rows": rows,
            "verdict": "inconclusive" if not complete else ("pass" if ok else "fail")}


def toy_count(m: int, cls, alpha: float = 0.05) -> dict:
    """CMB-2 pattern (Part B section 7.1 item 2): N >= z^2_{1-alpha/m} C (1 - C) / delta^2 and binomial error <= 0.01."""
    z = NormalDist().inv_cdf(1.0 - alpha / m)
    need = {cl: max(math.ceil(z * z * cl * (1 - cl) / delta(cl) ** 2), math.ceil(cl * (1 - cl) / 0.01 ** 2))
            for cl in cls}
    return {"z": z, "per_cl": need, "n": max(need.values())}


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="INF-1 Neyman/Feldman-Cousins coverage study")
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
            print(f"range [{args.start}, {args.stop}) outside the {prereg['items']} items", file=sys.stderr)
            return 2
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    res = verdict(prereg, json.loads(Path(args.merged).read_text(encoding="utf-8")))
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1

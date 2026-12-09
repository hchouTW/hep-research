"""INF-1 study toy_cls_agreement: toy CLs of core/stats/intervals.py (the general engine) against the existing core
toy CLs, by the R1 agreement rule (task spec Part B section 6.2 INF-1, acceptance "agreement with the existing tools
(R1 tolerances)", with the toy-CLs clause of section 4 R1). Development record (source repository only).

Comparisons and rules are in toy_cls_agreement2.prereg.json. At each preregistered POI value of each model, CLs =
p_s+b / (1 - p_b) is estimated by two implementations with independent seeds:
  new  intervals.py: the toys of the likelihood-limits-shape model-spec adapter (conditional-fluctuated-aux), fitted
       with intervals.Problem (bounded fits) and the R8 q-tilde-mu statistic;
  old  the existing tool: likelihood_limits._toy_cls at that single POI (shape-limit --cls-toys; one call per toy) for
       the multi-bin model, or likelihood_limits._cls_at (profile-cls) for the single count.
Toy i of comparison c uses toy_ensemble.toy_seed(seed_c, i) for each ensemble (see the prereg's seeds).

  run --prereg P --start A --stop B --out F   toys A <= i < B; additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict (login node)
All inputs SYNTHETIC.
"""
import argparse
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
from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import model_adapters as ma  # noqa: E402
from core.stats import toy_ensemble as te  # noqa: E402

IMPLS = ("new", "old")
ENS = ("sb", "b")
WHATS = ("n", "k", "failed")


def key(cid: str, impl: str, ens: str, what: str) -> str:
    return f"{cid}_{impl}_{ens}_{what}"


def all_keys(prereg: dict) -> list:
    return [key(c["id"], i, e, w) for c in prereg["comparisons"] for i in IMPLS for e in ENS for w in WHATS]


class Model:
    """Everything one model needs, built once per run: the shape document, its model-spec adapter and the tool's own
    model, the observed fits and each comparison's q_obs (computed by each implementation on the data)."""

    def __init__(self, spec: dict) -> None:
        self.spec = spec
        self.doc = spec["doc"]
        self.model = ma.shape_spec(self.doc)
        self.prob = iv.Problem(self.model)
        self.sel = xp.select(xp.registry(), "test-statistic", "q-tilde-mu", options={}, error=ValueError)
        self.glob = self.prob.fit()
        if not self.glob.ok:
            raise SystemExit(f"{spec['name']}: the observed global fit failed")
        bins, nuis, chol = ll._load_shape(self.doc)
        self.sm = ll._ShapeModel(bins, nuis, chol)
        self.aux0 = self.sm.aux_obs()
        self.g_obs = self.sm.glob(self.sm.n, self.aux0)
        self.q_new = {}
        self.gen = {}

    def q_obs_new(self, mu: float) -> float:
        if mu not in self.q_new:
            self.q_new[mu] = self.sel.statistic(mu, self.prob.fit_record(None, self.glob))
        return self.q_new[mu]

    def generator(self, mu: float):
        if mu not in self.gen:
            th = self.model.init()
            th[self.prob.p] = mu
            self.gen[mu] = self.model.toy_generator("conditional-fluctuated-aux", th)
        return self.gen[mu]

    def q_new_toy(self, mu: float, mu_gen: float, seed: int):
        """q-tilde at mu of the toy generated at mu_gen with toy_ensemble's python-random stream; None: a failed fit."""
        rng = random.Random(seed)
        toy = self.generator(mu_gen)(rng, 0)
        ds = iv.toy_dataset(self.model, toy)
        g = self.prob.fit(ds)
        if not g.ok:
            return None
        try:
            return self.sel.statistic(mu, self.prob.fit_record(ds, g))
        except te.ToyFailure:
            return None


def _old_shape(m: Model, mu: float, seed: int):
    """likelihood_limits._toy_cls at the single POI mu with one toy per ensemble: (sb exceeds, b exceeds, failed)."""
    r = ll._toy_cls(m.sm, m.aux0, m.g_obs, 0.95, 1, seed, mu, 1)
    row = r["exceedance_counts"][0]
    return row["k_sb"], row["k_b"], r["toys_with_a_failed_fit"]


def _old_count(c: dict, mu: float, seed: int):
    """likelihood_limits._cls_at (profile-cls) for the single count with one toy per ensemble."""
    p = c["profile_cls"]
    rng = random.Random(seed)
    u1, g1 = ll._draws(rng, 1)
    u2, g2 = ll._draws(rng, 1)
    sb, bo, _ = ll._cls_at(p["n"], p["b"], p["sigma_b"], mu * p["s_per_unit_poi"], u2, g2, u1, g1)
    return int(sb), int(bo), 0


def run(prereg: dict, start: int, stop: int) -> dict:
    out = dict.fromkeys(all_keys(prereg), 0)
    stop = min(stop, prereg["n_toys"])
    if start >= stop:
        return out
    models = {s["name"]: Model(s) for s in prereg["models"]}
    for idx, c in enumerate(prereg["comparisons"], start=1):
        m, mu = models[c["model"]], c["mu"]
        q_obs = m.q_obs_new(mu)
        seeds = {name: prereg["seed"] + 100 * idx + off for name, off in prereg["seed_offsets"].items()}
        for i in range(start, stop):
            for ens, mu_gen, s_key in (("sb", mu, "new_sb"), ("b", 0.0, "new_b")):
                q = m.q_new_toy(mu, mu_gen, te.toy_seed(seeds[s_key], i))
                if q is None:
                    out[key(c["id"], "new", ens, "failed")] += 1
                    continue
                out[key(c["id"], "new", ens, "n")] += 1
                out[key(c["id"], "new", ens, "k")] += int(q >= q_obs - 1e-9)
            sd = te.toy_seed(seeds["old"], i)
            k_sb, k_b, failed = (_old_shape(m, mu, sd) if c["old"] == "shape-limit" else _old_count(c, mu, sd))
            if failed:
                out[key(c["id"], "old", "sb", "failed")] += 1
                out[key(c["id"], "old", "b", "failed")] += 1
                continue
            for ens, k in (("sb", k_sb), ("b", k_b)):
                out[key(c["id"], "old", ens, "n")] += 1
                out[key(c["id"], "old", ens, "k")] += k
    return out


def _cls(n_sb, k_sb, n_b, k_b):
    """CLs and its MC variance (R1: sigma^2(CLs)/CLs^2 = sigma^2(p_sb)/p_sb^2 + sigma^2(p_b)/(1 - p_b)^2)."""
    if not (n_sb and n_b and k_sb and k_b):
        return float("nan"), float("inf")
    p_sb, clb = k_sb / n_sb, k_b / n_b
    cls = p_sb / clb
    rel2 = (1.0 - p_sb) / (n_sb * p_sb) + (1.0 - clb) / (n_b * clb)
    return cls, cls * cls * rel2


def _bounds(n, k, f):
    """report-bounds: the fraction with failed toys left out, counted as not exceeding, and as exceeding."""
    return [(n, k), (n + f, k), (n + f, k + f)]


def verdict(prereg: dict, merged: dict) -> dict:
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    counts = counts.get("results", counts) if isinstance(counts.get("results"), dict) else counts
    m, alpha, beta, tol = prereg["m"], prereg["alpha"], prereg["beta"], prereg["relative_tolerance"]
    nd = NormalDist()
    z, zb = nd.inv_cdf(1.0 - alpha / (2 * m)), nd.inv_cdf(1.0 - beta)
    rows, agree_all, powered_all, complete = [], True, True, True
    for c in prereg["comparisons"]:
        est, variants = {}, {}
        for impl in IMPLS:
            got = {e: [counts.get(key(c["id"], impl, e, w), 0) for w in WHATS] for e in ENS}
            complete &= all(n + f == prereg["n_toys"] for n, _, f in got.values())
            cls, var = _cls(got["sb"][0], got["sb"][1], got["b"][0], got["b"][1])
            est[impl] = {"sb": dict(zip(WHATS, got["sb"])), "b": dict(zip(WHATS, got["b"])), "cls": cls,
                         "variance": var}
            variants[impl] = [_cls(*sb, *b) for sb in _bounds(*got["sb"]) for b in _bounds(*got["b"])]
        agree = True
        for cn, vn in variants["new"]:
            for co, vo in variants["old"]:
                agree &= abs(cn - co) <= z * math.sqrt(vn + vo)
        sig = math.sqrt(est["new"]["variance"] + est["old"]["variance"])
        ref = 0.5 * (est["new"]["cls"] + est["old"]["cls"])
        powered = (z + zb) * sig <= tol * ref
        agree_all &= agree
        powered_all &= powered
        rows.append({"id": c["id"], "model": c["model"], "mu": c["mu"], "old_tool": c["old"], "new": est["new"],
                     "old": est["old"], "delta": est["new"]["cls"] - est["old"]["cls"], "sigma_comb": sig,
                     "bound": z * sig, "agree": agree, "power_check": (z + zb) * sig, "power_limit": tol * ref,
                     "powered": powered})
    status = ("inconclusive" if not complete else "fail" if not agree_all
              else "pass" if powered_all else "insufficient-power")
    return {"study": prereg["study"], "m": m, "alpha": alpha, "z": z, "z_beta": zb, "relative_tolerance": tol,
            "verdict": status, "complete": complete, "comparisons": rows}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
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


if __name__ == "__main__":
    sys.exit(main())

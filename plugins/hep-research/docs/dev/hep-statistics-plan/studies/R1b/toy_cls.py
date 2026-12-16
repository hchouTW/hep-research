"""R1b study toy_cls: toy CLs of two implementations of the same model agree (task spec Part B section 4 R1, the R1
agreement rule; design R1a-design.md section 8 item 4). Development record (source repository only).

old = likelihood_limits' shape model (_ShapeModel through shape_toy_generator and shape_q_evaluator: the tool's own
generation, fits and q-tilde); twin = the builtin binned-poisson model of core/stats/model_spec.py on the same card
(its own generator, newton_fit fits on its own NLL, q-tilde computed here from those fits). Independent seeds for every
(model, point, implementation, ensemble). At each preregistered point: CLs+b toys at (mu, nuisances profiled on the
observed data at mu), CLb toys at (0, nuisances profiled at mu = 0), auxiliary measurements redrawn
(conditional-fluctuated-aux at those two points); the statistic q-tilde_mu; the observed statistic q_obs is computed
once by the old implementation and used by both (the deterministic difference of the two q_obs is checked separately).

  run --prereg P --start A --stop B --out F   toys A <= i < B (toy i uses toy_ensemble.toy_seed(seed of the cell, i));
                                              writes additive counts only, the full key set of the grid in every
                                              chunk (zero for points not covered)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)

A toy whose fit fails (including a ModelEvaluationError inside a fit) counts as not exceeding q_obs and is counted in
"failed"; the verdict is inconclusive when any
cell has more than the preregistered failure fraction. All inputs SYNTHETIC.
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

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import model_adapters  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats.fit_diagnostics import newton_fit  # noqa: E402
from core.stats.toy_ensemble import ToyFailure, toy_seed  # noqa: E402

IMPLS = ("old", "twin")
ENSEMBLES = ("sb", "b")
EXCEED_EPS = 1e-12


class Cell:
    """One model of the preregistration, with both implementations."""

    def __init__(self, entry: dict) -> None:
        self.name = entry["name"]
        self.card = entry["card"]
        self.params = entry["parameters"]
        doc = dict(self.card, schema="model-spec/1", parameters=self.params)
        self.old_spec = ms.from_document(dict(doc, nll={"family": "binned-poisson", "constants": "theta-free-dropped",
                                                         "dropped_terms": ["ln n!"],
                                                         "implementation": {"kind": "adapter", "ref": model_adapters.SHAPE_ID}}))
        self.twin = ms.from_document(dict(doc, nll={"family": "binned-poisson", "constants": "theta-free-dropped",
                                                    "dropped_terms": ["ln n!"],
                                                    "implementation": {"kind": "builtin", "ref": "binned-poisson"}}))
        self.tool = self.old_spec._binding.notes["model"]
        self.names = self.old_spec._binding.notes["nuisance_names"]
        self.poi = self.twin.index(self.card["poi"])
        self.nuis = [i for i, p in enumerate(self.twin.parameters) if p.role == "nuisance"]

    # old implementation: the tool's own pieces
    def q_obs_old(self, mu: float) -> float:
        return self.tool.q(mu, self.tool.n, self.tool.aux_obs())

    def old_toys(self, mu: float, gen_mu: float):
        gen = ll.shape_toy_generator(self.tool, self.tool.aux_obs(), gen_mu, "conditional-fluctuated-aux")
        ev = ll.shape_q_evaluator(self.tool, mu)
        return gen, ev

    # twin implementation: the builtin model and its own fits
    def _fit(self, f, x0):
        try:
            r = newton_fit(f, x0)
        except ms.ModelEvaluationError as exc:      # a NaN or -inf NLL inside the fit: a failed fit
            raise ToyFailure("fit_failed") from exc
        if not (r.ok and math.isfinite(r.fval)):
            raise ToyFailure("fit_failed")
        return r

    def q_new(self, mu: float, blocks: dict) -> float:
        m = self.twin
        k = len(m.parameters)

        def full(x):
            return m.nll(x, blocks)
        x0 = [p.init for p in m.parameters]
        x0[self.poi] = max(mu, 0.5)
        try:
            g = newton_fit(full, x0)
        except ms.ModelEvaluationError as exc:      # a NaN or -inf NLL inside the fit: a failed fit
            raise ToyFailure("fit_failed") from exc
        if not math.isfinite(g.fval):
            raise ToyFailure("fit_failed")
        mu_hat, glob = g.x[self.poi], g.fval

        def cond_at(v):
            def f(t):
                z = [0.0] * k
                z[self.poi] = v
                for a, i in enumerate(self.nuis):
                    z[i] = t[a]
                return full(z)
            return self._fit(f, [g.x[i] for i in self.nuis]).fval
        if mu_hat < 0.0:
            mu_hat, glob = 0.0, cond_at(0.0)
        elif not g.ok:
            raise ToyFailure("fit_failed")
        if mu_hat > mu:
            return 0.0
        return max(0.0, 2.0 * (cond_at(mu) - glob))

    def new_toys(self, mu: float, gen_mu: float):
        th = [p.init for p in self.twin.parameters]
        th[self.poi] = gen_mu
        gen = self.twin.toy_generator("conditional-fluctuated-aux", th)

        def ev(toy, index):
            return self.q_new(mu, {"observed": [float(v) for v in toy.main], "aux": list(toy.aux)})
        return gen, ev


def cell_seed(base: int, mi: int, pi: int, impl: str, ens: str) -> int:
    return base + 1000 * mi + 10 * pi + 2 * IMPLS.index(impl) + ENSEMBLES.index(ens)


def key(model: str, mu: float, impl: str, ens: str, what: str) -> str:
    return f"{model}|mu={mu:g}|{impl}|{ens}|{what}"


def all_keys(prereg: dict) -> list:
    """Every count key of the preregistered grid (model, point, implementation, ensemble, n/k/failed)."""
    return [key(entry["name"], pt["mu"], impl, ens, what) for entry in prereg["models"] for pt in entry["points"]
            for impl in IMPLS for ens in ENSEMBLES for what in ("n", "k", "failed")]


def run(prereg: dict, start: int, stop: int) -> dict:
    # every chunk writes the full key set (zeros for points whose toy count ends before start): batch_campaign's merge
    # sums chunk results key by key and refuses chunks with different keys (toy-cls3, A4 #14)
    counts: dict = dict.fromkeys(all_keys(prereg), 0)
    for mi, entry in enumerate(prereg["models"]):
        cell = None
        for pi, pt in enumerate(entry["points"]):
            mu, q_obs, n_toys = pt["mu"], pt["q_obs_old"], pt["n_toys"]
            hi = min(stop, n_toys)
            if start >= hi:
                continue
            cell = cell or Cell(entry)
            for impl in IMPLS:
                for ens in ENSEMBLES:
                    gen_mu = mu if ens == "sb" else 0.0
                    gen, ev = (cell.old_toys if impl == "old" else cell.new_toys)(mu, gen_mu)
                    seed = cell_seed(prereg["seed"], mi, pi, impl, ens)
                    n = k = failed = 0
                    for i in range(start, hi):
                        rng = random.Random(toy_seed(seed, i))
                        n += 1
                        try:
                            q = ev(gen(rng, i), i)
                        except ToyFailure:
                            failed += 1
                            continue
                        k += q >= q_obs - EXCEED_EPS
                    for what, v in (("n", n), ("k", k), ("failed", failed)):
                        counts[key(cell.name, mu, impl, ens, what)] = v
    return counts


def verdict(prereg: dict, merged: dict) -> dict:
    nd = NormalDist()
    m = prereg["m"]
    z = nd.inv_cdf(1.0 - prereg["alpha"] / (2 * m))
    rows, ok, inconclusive = [], True, False
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged   # batch_campaign merge output
    for entry in prereg["models"]:
        cell = Cell(entry)
        for pt in entry["points"]:
            mu = pt["mu"]
            q_new = cell.q_new(mu, {"observed": [float(v) for v in cell.tool.n], "aux": cell.twin.aux_obs()})
            dq = abs(q_new - pt["q_obs_old"])
            q_ok = dq <= 2e-3 + 2e-3 * pt["q_obs_old"]
            est = {}
            for impl in IMPLS:
                c = {e: {w: counts.get(key(cell.name, mu, impl, e, w), 0) for w in ("n", "k", "failed")} for e in ENSEMBLES}
                p_sb = c["sb"]["k"] / c["sb"]["n"]
                clb = c["b"]["k"] / c["b"]["n"]       # CLb = P(q >= q_obs | b) = 1 - p_b
                cls = p_sb / clb if clb > 0 else math.inf
                # sigma^2(CLs) = CLs^2 [sigma^2(p_sb) / p_sb^2 + sigma^2(p_b) / (1 - p_b)^2], written without dividing
                # by p_sb (1 - p_b = CLb); binomial variances, independent ensembles
                var = (p_sb * (1 - p_sb) / c["sb"]["n"] + cls ** 2 * clb * (1 - clb) / c["b"]["n"]) / clb ** 2 \
                    if clb > 0 else math.inf
                fail = max(c[e]["failed"] / c[e]["n"] for e in ENSEMBLES)
                est[impl] = {"cls": cls, "clb": clb, "p_sb": p_sb, "sigma": math.sqrt(var), "n_sb": c["sb"]["n"],
                             "n_b": c["b"]["n"], "failed_fraction": fail}
            sig = math.hypot(est["old"]["sigma"], est["twin"]["sigma"])
            d = abs(est["twin"]["cls"] - est["old"]["cls"])
            agree = d <= z * sig
            bad_fail = max(est[i]["failed_fraction"] for i in IMPLS) > prereg["max_failed_fraction"]
            short = any(est[i][f] < pt["n_toys"] for i in IMPLS for f in ("n_sb", "n_b"))
            inconclusive |= bad_fail or short
            ok &= agree and q_ok
            rows.append({"model": cell.name, "mu": mu, "old": est["old"], "twin": est["twin"], "delta_cls": d,
                         "sigma_comb": sig, "bound": z * sig, "agree": agree, "q_obs_old": pt["q_obs_old"],
                         "q_obs_new": q_new, "q_obs_ok": q_ok, "failed_fraction_exceeded": bad_fail, "toys_short": short})
    status = "inconclusive" if inconclusive else ("pass" if ok else "fail")
    return {"study": "R1b toy_cls", "z": z, "m": m, "alpha": prereg["alpha"], "verdict": status, "points": rows}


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
    a = ap.parse_args(argv)
    prereg = json.loads(Path(a.prereg).read_text(encoding="utf-8"))
    if a.cmd == "run":
        if not 0 <= a.start < a.stop:
            print(json.dumps({"status": "rejected", "error": "need 0 <= start < stop"}))
            return 2
        Path(a.out).write_text(json.dumps(run(prereg, a.start, a.stop), sort_keys=True) + "\n", encoding="utf-8")
        return 0
    res = verdict(prereg, json.loads(Path(a.merged).read_text(encoding="utf-8")))
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

"""INF-1 study pyhf_toy_cls: toy CLs of core/stats/intervals.py on a pyhf workspace (the pyhf-workspace model-spec
adapter of adapters/pyhf-combine/assets/model_card.py and its toy generator) against the core result
(likelihood_limits._toy_cls, shape-limit --cls-toys, on the same likelihood) and against RooStats
(FrequentistCalculator on the same likelihood built in RooFit with HistFactory interpolation code 4), by the R1
agreement rule (task spec Part B section 6.2 INF-1, last acceptance clause). Development record (source repository
only).

NOT RUN in the INF-1 package: pyhf and ROOT are not installed where it was built, and the user decided on 2026-12-08
(option b) to record this clause as a spec deviation and commit this preregistered study for a site where pyhf 0.7.x,
NumPy and PyROOT (ROOT 6.30 or later) exist. The RooStats part has never been executed; a first run must start with
a pilot chunk and check its counts by hand.

The likelihood: bins i with observed n_i, signal s_i mu and background b_i f(alpha), f the code-4 interpolation of the
factors hi/lo, alpha with a unit Gaussian constraint around its auxiliary observable (nominal 0). It is the card of
the preregistration (to_pyhf: normsys, code4), the shape-limit document (background_norm with hi/lo, interpolation
code4) and the RooFit model (PiecewiseInterpolation, interpolation code 4, positive definite) at once.
Comparisons: at each preregistered POI value, CLs = p_s+b / (1 - p_b) from s+b toys at (mu, alpha profiled on the
data at mu) and b-only toys at (0, alpha profiled at 0), auxiliary observable redrawn (conditional-fluctuated-aux).
  pyhf  intervals.py: toy i of each ensemble uses the numpy-pcg64 stream numpy.random.default_rng(toy_seed(s, i));
  core  likelihood_limits._toy_cls at that POI, one toy per call, seed toy_seed(s, i);
  roostats  RooStats FrequentistCalculator (ProfileLikelihoodTestStat, one-sided, POI bounded below by 0) with the
        toys of one chunk from one sequential stream: RooRandom seed toy_seed(s, chunk start) (the R2 precedent for a
        sequential-stream tool, studies/R2/independent_seeds.prereg.json).

  run --prereg P --start A --stop B --out F   toys A <= i < B; additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict (login node)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "adapters" / "pyhf-combine" / "assets"))

from core.stats import extension_points as xp  # noqa: E402
from core.stats import intervals as iv  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats import toy_ensemble as te  # noqa: E402

PAIRS = (("pyhf", "core"), ("pyhf", "roostats"))
IMPLS = ("pyhf", "core", "roostats")
ENS = ("sb", "b")
WHATS = ("n", "k", "failed")


def key(cid, impl, ens, what):
    return f"{cid}_{impl}_{ens}_{what}"


def all_keys(prereg):
    return [key(c["id"], i, e, w) for c in prereg["comparisons"] for i in (c["pair"]) for e in ENS for w in WHATS]


def shape_doc(prereg):
    m = prereg["model"]
    return {"bins": [{"n": n, "b": b, "s": s} for n, b, s in zip(m["observed"], m["background"], m["signal"])],
            "nuisances": [{"name": "alpha", "kind": "background_norm", "hi": m["hi"], "lo": m["lo"],
                           "interpolation": "code4"}]}


def card(prereg):
    m = prereg["model"]
    chans = [{"name": f"c{i}", "role": "signal-region", "observed": [n]} for i, n in enumerate(m["observed"])]
    samples = []
    for i, (b, s) in enumerate(zip(m["background"], m["signal"])):
        samples.append({"name": f"sig{i}", "channel": f"c{i}", "yields": [s],
                        "modifiers": [{"type": "poi", "parameter": "mu"}]})
        samples.append({"name": f"bkg{i}", "channel": f"c{i}", "yields": [b],
                        "modifiers": [{"type": "constrained-normalization", "parameter": "alpha",
                                       "hi": m["hi"], "lo": m["lo"]}]})
    return {"poi": "mu", "ensemble": "conditional-fluctuated-aux", "channels": chans, "samples": samples,
            "constraints": [{"parameter": "alpha", "kind": "auxiliary-measurement", "form": "gaussian",
                             "aux_id": "alpha-aux"}],
            "nll": {"family": "binned-poisson", "implementation": {"kind": "adapter", "ref": "pyhf-workspace"},
                    "constants": "full"}}


class Pyhf:
    def __init__(self, prereg):
        import model_card  # noqa: F401  (registers pyhf-workspace; needs pyhf and NumPy)
        import numpy as np
        self.np = np
        # the preregistered model bounds the POI below by 0; a card without a parameter table leaves it unbounded. The
        # adapter refuses a table that is not in pyhf's own order
        table = [{"name": "mu", "role": "poi", "init": 1.0, "lower": 0.0},
                 {"name": "alpha", "role": "nuisance", "init": 0.0, "constraint": "alpha-aux"}]
        self.model = ms.from_document(dict(card(prereg), parameters=table))
        lo = self.model.parameters[self.model.index("mu")].lower
        if lo is None or lo < 0:
            raise SystemExit("pyhf: the POI must be bounded below by 0 (the preregistered model)")
        self.prob = iv.Problem(self.model, "mu")
        self.sel = xp.select(xp.registry(), "test-statistic", "q-tilde-mu", options={}, error=ValueError)
        self.glob = self.prob.fit()
        if not self.glob.ok:
            raise SystemExit("pyhf: the observed global fit failed")
        self.gens, self.qobs = {}, {}

    def q_obs(self, mu):
        if mu not in self.qobs:
            self.qobs[mu] = self.sel.statistic(mu, self.prob.fit_record(None, self.glob))
        return self.qobs[mu]

    def toy_q(self, mu, mu_gen, seed):
        if mu_gen not in self.gens:
            th = self.model.init()
            th[self.prob.p] = mu_gen
            self.gens[mu_gen] = self.model.toy_generator("conditional-fluctuated-aux", th)
        toy = self.gens[mu_gen](self.np.random.default_rng(seed), 0)
        ds = iv.toy_dataset(self.model, toy)
        g = self.prob.fit(ds)
        if not g.ok:
            return None
        try:
            return self.sel.statistic(mu, self.prob.fit_record(ds, g))
        except te.ToyFailure:
            return None


class Core:
    def __init__(self, prereg):
        bins, nuis, chol = ll._load_shape(shape_doc(prereg))
        self.sm = ll._ShapeModel(bins, nuis, chol)
        self.aux0 = self.sm.aux_obs()
        self.g = self.sm.glob(self.sm.n, self.aux0)

    def toy(self, mu, seed):
        r = ll._toy_cls(self.sm, self.aux0, self.g, 0.95, 1, seed, mu, 1)
        row = r["exceedance_counts"][0]
        return row["k_sb"], row["k_b"], r["toys_with_a_failed_fit"]


class RooStats:
    """The same likelihood in RooFit; FrequentistCalculator toys at one POI value (never executed in INF-1)."""

    def __init__(self, prereg):
        import ROOT  # noqa: N811  (PyROOT, optional)
        self.R = ROOT
        m = prereg["model"]
        ROOT.RooMsgService.instance().setGlobalKillBelow(ROOT.RooFit.ERROR)
        w = ROOT.RooWorkspace("w")
        mu = ROOT.RooRealVar("mu", "mu", 1.0, 0.0, prereg["roostats_mu_max"])
        alpha = ROOT.RooRealVar("alpha", "alpha", 0.0, -5.0, 5.0)
        alpha_obs = ROOT.RooRealVar("alpha_obs", "alpha_obs", 0.0, -10.0, 10.0)
        alpha_obs.setConstant(True)
        one = ROOT.RooRealVar("one", "one", 1.0)
        hi, lo = ROOT.RooRealVar("hi", "hi", m["hi"]), ROOT.RooRealVar("lo", "lo", m["lo"])
        f = ROOT.PiecewiseInterpolation("f", "f", one, ROOT.RooArgList(lo), ROOT.RooArgList(hi),
                                        ROOT.RooArgList(alpha))
        f.setPositiveDefinite(True)
        f.setAllInterpCodes(4)
        unit = ROOT.RooRealVar("unit", "unit", 1.0)
        terms, obs, keep = ROOT.RooArgList(), ROOT.RooArgSet(), [mu, alpha, alpha_obs, one, hi, lo, f, unit]
        cons = ROOT.RooGaussian("cons", "cons", alpha_obs, alpha, unit)
        terms.add(cons)
        keep.append(cons)
        for i, (n, b, s) in enumerate(zip(m["observed"], m["background"], m["signal"])):
            nv = ROOT.RooRealVar(f"n{i}", f"n{i}", n, 0.0, 10.0 * n + 100.0)
            sv, bv = ROOT.RooRealVar(f"s{i}", "s", s), ROOT.RooRealVar(f"b{i}", "b", b)
            lam = ROOT.RooFormulaVar(f"lam{i}", "@0*@1 + @2*@3", ROOT.RooArgList(mu, sv, bv, f))
            pois = ROOT.RooPoisson(f"pois{i}", f"pois{i}", nv, lam, True)
            keep += [nv, sv, bv, lam, pois]
            terms.add(pois)
            obs.add(nv)
        pdf = ROOT.RooProdPdf("model", "model", terms)
        observed = ROOT.RooDataSet("data", "data", obs)
        observed.add(obs)
        w.Import(pdf)
        w.Import(observed)
        self.keep, self.w, self.nbins = keep, w, len(m["observed"])

    def chunk(self, mu, n_toys, seed):
        """(k_sb, k_b, n_sb, n_b) of n_toys toys per ensemble at mu, one sequential stream seeded with seed."""
        R, w = self.R, self.w
        mc_sb = R.RooStats.ModelConfig("sb", w)
        mc_sb.SetPdf("model")
        mc_sb.SetParametersOfInterest("mu")
        mc_sb.SetObservables(",".join(f"n{i}" for i in range(self.nbins)))
        mc_sb.SetNuisanceParameters("alpha")
        mc_sb.SetGlobalObservables("alpha_obs")
        w.var("mu").setVal(mu)
        mc_sb.SetSnapshot(R.RooArgSet(w.var("mu")))
        mc_b = mc_sb.Clone("b")
        w.var("mu").setVal(0.0)
        mc_b.SetSnapshot(R.RooArgSet(w.var("mu")))
        R.RooRandom.randomGenerator().SetSeed(seed)
        calc = R.RooStats.FrequentistCalculator(w.data("data"), mc_b, mc_sb)
        calc.SetToys(n_toys, n_toys)
        ts = R.RooStats.ProfileLikelihoodTestStat(mc_sb.GetPdf())
        ts.SetOneSided(True)
        calc.GetTestStatSampler().SetTestStatistic(ts)
        res = calc.GetHypoTest()
        null_n = res.GetNullDistribution().GetSize()      # s+b toys (the null of a limit is the s+b hypothesis)
        alt_n = res.GetAltDistribution().GetSize()
        k_sb = int(round(res.CLsplusb() * null_n))
        k_b = int(round(res.CLb() * alt_n))
        return k_sb, k_b, null_n, alt_n


def run(prereg, start, stop):
    out = dict.fromkeys(all_keys(prereg), 0)
    stop = min(stop, prereg["n_toys"])
    if start >= stop:
        return out
    need = {i for c in prereg["comparisons"] for i in c["pair"]}
    impl = {"pyhf": Pyhf(prereg)} if "pyhf" in need else {}
    if "core" in need:
        impl["core"] = Core(prereg)
    if "roostats" in need:
        impl["roostats"] = RooStats(prereg)
    for idx, c in enumerate(prereg["comparisons"], start=1):
        mu, seeds = c["mu"], {n: prereg["seed"] + 100 * idx + o for n, o in prereg["seed_offsets"].items()}
        p = impl["pyhf"]
        q_obs = p.q_obs(mu)
        for i in range(start, stop):
            for ens, mu_gen in (("sb", mu), ("b", 0.0)):
                q = p.toy_q(mu, mu_gen, te.toy_seed(seeds[f"pyhf_{ens}"], i))
                if q is None:
                    out[key(c["id"], "pyhf", ens, "failed")] += 1
                else:
                    out[key(c["id"], "pyhf", ens, "n")] += 1
                    out[key(c["id"], "pyhf", ens, "k")] += int(q >= q_obs - 1e-9)
        other = c["pair"][1]
        if other == "core":
            for i in range(start, stop):
                k_sb, k_b, failed = impl["core"].toy(mu, te.toy_seed(seeds["core"], i))
                for ens, k in (("sb", k_sb), ("b", k_b)):
                    if failed:
                        out[key(c["id"], "core", ens, "failed")] += 1
                    else:
                        out[key(c["id"], "core", ens, "n")] += 1
                        out[key(c["id"], "core", ens, "k")] += k
        else:
            k_sb, k_b, n_sb, n_b = impl["roostats"].chunk(mu, stop - start, te.toy_seed(seeds["roostats"], start))
            for ens, k, n in (("sb", k_sb, n_sb), ("b", k_b, n_b)):
                out[key(c["id"], "roostats", ens, "n")] += n
                out[key(c["id"], "roostats", ens, "k")] += k
                out[key(c["id"], "roostats", ens, "failed")] += (stop - start) - n
    return out


def _cls(n_sb, k_sb, n_b, k_b):
    if not (n_sb and n_b and k_sb and k_b):
        return float("nan"), float("inf")
    p_sb, clb = k_sb / n_sb, k_b / n_b
    cls = p_sb / clb
    return cls, cls * cls * ((1.0 - p_sb) / (n_sb * p_sb) + (1.0 - clb) / (n_b * clb))


def verdict(prereg, merged):
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    m, alpha, beta, tol = prereg["m"], prereg["alpha"], prereg["beta"], prereg["relative_tolerance"]
    nd = NormalDist()
    z, zb = nd.inv_cdf(1.0 - alpha / (2 * m)), nd.inv_cdf(1.0 - beta)
    rows, agree_all, powered_all, complete = [], True, True, True
    for c in prereg["comparisons"]:
        est = {}
        for impl in c["pair"]:
            got = {e: [counts.get(key(c["id"], impl, e, w), 0) for w in WHATS] for e in ENS}
            complete &= all(n + f == prereg["n_toys"] for n, _, f in got.values())
            cls, var = _cls(got["sb"][0], got["sb"][1], got["b"][0], got["b"][1])
            fails = got["sb"][2] + got["b"][2]
            est[impl] = {"sb": dict(zip(WHATS, got["sb"])), "b": dict(zip(WHATS, got["b"])), "cls": cls,
                         "variance": var, "failed": fails}
        a, b = (est[i] for i in c["pair"])
        sig = math.sqrt(a["variance"] + b["variance"])
        agree = abs(a["cls"] - b["cls"]) <= z * sig
        if a["failed"] or b["failed"]:
            complete = False      # failure policy: failed toys make the comparison inconclusive (prereg)
        powered = (z + zb) * sig <= tol * 0.5 * (a["cls"] + b["cls"])
        agree_all &= agree
        powered_all &= powered
        rows.append({"id": c["id"], "pair": c["pair"], "mu": c["mu"], "estimates": est,
                     "delta": a["cls"] - b["cls"], "sigma_comb": sig, "bound": z * sig, "agree": agree,
                     "powered": powered})
    status = ("inconclusive" if not complete else "fail" if not agree_all
              else "pass" if powered_all else "insufficient-power")
    return {"study": prereg["study"], "m": m, "z": z, "z_beta": zb, "verdict": status, "comparisons": rows}


def main(argv=None):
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

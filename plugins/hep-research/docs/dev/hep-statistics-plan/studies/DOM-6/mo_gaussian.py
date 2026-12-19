"""DOM-6 study mo_gaussian: the toy distribution of the mass-ordering statistic T = 2 (NLL_IO - NLL_NO) of
oscillation_stats.py against the Gaussian-limit approximation T ~ N(+T0, 2 sqrt T0) under the normal ordering and
N(-T0, 2 sqrt T0) under the inverted ordering (Blennow, Coloma, Huber and Schwetz 2014), by the R1 approximation rule,
with Wilks chi2_1 for T as the preregistered negative control (task spec Part B section 6.8 DOM-6 acceptance and section
4 R2, the DOM-6 default control). Development record (source repository only).

Every item is one toy index i. For each configuration c and ordering h of the preregistration ("streams", in that
order) the toy is drawn exactly as oscillation_stats.py mass-ordering draws its toys: random.Random(toy_seed(seed_ch,
i)) passed to the generator of the ordering's model (build_model on the ordering's parameter table, kind plug-in at the
declared values), seed_ch = seed + the stream's offset (the tool uses --seed for the normal and --seed + 1 for the
inverted ordering, so configuration A's two streams are the tool's own toys at --seed equal to the study seed). T is
evaluated with the tool's fits (_fit_hyp: the multistart bounded fit of each ordering).

Thresholds: t_q of ordering h at the preregistered levels q is the point where the normal approximation's outer tail
equals q: normal t_q = T0 + 2 sqrt(T0) z_(1-q) with tail P(T >= t_q); inverted t_q = -T0 - 2 sqrt(T0) z_(1-q) with tail
P(T <= t_q); T0 of each (c, h) from the Asimov data set at the declared values (deterministic, recomputed by run and by
verdict). Counted (additive only), per stream: n (toys with a value), failed (a fit failed or the toy raised), k_j (toys
in the outer tail of level j), sum_t, sum_t2 (descriptive moments), and k_control (normal streams: T >= t_q of the
control level).

Verdict (every tolerance from a key of the preregistration): failed toys enter the denominator and bound the tail
fraction between k / N and (k + failed) / N, N = n + failed (the 2026-12-14 denominator ruling (a)); a comparison agrees
when |q - p| <= tau q + z sigma(p) at both bounds (z = z_(1 - alpha / (2 m)), sigma(p) = sqrt(p (1 - p) / N)),
disagrees when it fails at both, else is undecided; the control is rejected when it disagrees. pass: every comparison
agrees and the control is rejected; fail: a comparison disagrees; inconclusive otherwise, or when the control is not
rejected, or when a stream has more than max_failed_fraction failed.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import importlib.util
import json
import math
import os
import random
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

from core.stats import toy_ensemble as te  # noqa: E402

_ND = NormalDist()
REQUIRED_KEYS = ("study", "seed", "streams", "configurations", "levels", "tau_rel", "family_alpha", "m", "beta",
                 "control", "max_failed_fraction", "items", "chunk_size", "ensemble")


def tool():
    spec = importlib.util.spec_from_file_location("dom6_oscillation_stats",
                                                  PLUGIN / "skills" / "hep-statistics" / "scripts" /
                                                  "oscillation_stats.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"preregistration lacks {missing}")
    if prereg["ensemble"] != "plug-in":
        raise SystemExit("this study generates plug-in toys at the declared values only")
    m = len(prereg["streams"]) * len(prereg["levels"])
    if m != prereg["m"]:
        raise SystemExit(f"m = {prereg['m']} in the preregistration, but streams x levels = {m}")


class Setup:
    """Models, Asimov T0 and thresholds of every stream (deterministic)."""

    def __init__(self, prereg: dict) -> None:
        O = tool()
        self.O = O
        self.exps, self.models, self.streams = {}, {}, []
        for cid, doc in prereg["configurations"].items():
            exp = O.parse_experiment(doc)
            self.exps[cid] = exp
            self.models[cid] = {"normal": O.build_model(exp, O._ordering_rows(exp, False)),
                                "inverted": O.build_model(exp, O._ordering_rows(exp, True))}
        for s in prereg["streams"]:
            cid, h = s["configuration"], s["ordering"]
            t0 = self.t0(cid, h)
            sign = 1.0 if h == "normal" else -1.0
            thr = [sign * (t0 + 2.0 * math.sqrt(t0) * _ND.inv_cdf(1.0 - q)) for q in prereg["levels"]]
            self.streams.append({"key": f"{cid}/{h}", "configuration": cid, "ordering": h,
                                 "seed": prereg["seed"] + s["offset"], "t0": t0, "thresholds": thr})
        ctl = prereg["control"]
        self.control = next(s for s in self.streams if s["key"] == ctl["stream"])
        self.control_threshold = self.control["thresholds"][prereg["levels"].index(ctl["level"])]

    def t0(self, cid: str, h: str) -> float:
        O, exp, models = self.O, self.exps[cid], self.models[cid]
        other = "inverted" if h == "normal" else "normal"
        th = models[h].init()
        asimov = {"observed": exp.expected(th), "aux": models[h].measured_aux(th)}
        a_h, a_o = O._fit_hyp(models[h], exp, asimov), O._fit_hyp(models[other], exp, asimov)
        if not (a_h.ok and a_o.ok):
            raise SystemExit(f"the Asimov fits of {cid}/{h} failed")
        return 2.0 * (a_o.nll - a_h.nll)

    def statistic(self, cid: str, toy) -> float | None:
        O, exp, models = self.O, self.exps[cid], self.models[cid]
        ds = {"observed": list(toy.main), "aux": list(toy.aux)}
        fn, fi = O._fit_hyp(models["normal"], exp, ds), O._fit_hyp(models["inverted"], exp, ds)
        if not (fn.ok and fi.ok):
            return None
        return 2.0 * (fi.nll - fn.nll)


def empty(prereg: dict) -> dict:
    out = {}
    for s in prereg["streams"]:
        key = f"{s['configuration']}/{s['ordering']}"
        out.update({f"{key}/n": 0, f"{key}/failed": 0, f"{key}/sum_t": 0.0, f"{key}/sum_t2": 0.0,
                    f"{key}/k_control": 0})
        for j in range(len(prereg["levels"])):
            out[f"{key}/k_{j}"] = 0
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    check_prereg(prereg)
    setup = Setup(prereg)
    counts = empty(prereg)
    gens = {s["key"]: setup.models[s["configuration"]][s["ordering"]].toy_generator(
        prereg["ensemble"], setup.models[s["configuration"]][s["ordering"]].init()) for s in setup.streams}
    for i in range(start, stop):
        for s in setup.streams:
            key = s["key"]
            try:
                toy = gens[key](random.Random(te.toy_seed(s["seed"], i)), i)
                t = setup.statistic(s["configuration"], toy)
            except Exception:  # noqa: BLE001  (a failed toy is counted, never dropped)
                t = None
            if t is None or not math.isfinite(t):
                counts[f"{key}/failed"] += 1
                continue
            counts[f"{key}/n"] += 1
            counts[f"{key}/sum_t"] += t
            counts[f"{key}/sum_t2"] += t * t
            for j, thr in enumerate(s["thresholds"]):
                if (t >= thr) if s["ordering"] == "normal" else (t <= thr):
                    counts[f"{key}/k_{j}"] += 1
            if key == setup.control["key"] and t >= setup.control_threshold:
                counts[f"{key}/k_control"] += 1
    return counts


def _agree(pred: float, k: int, failed: int, n: int, tau: float, z: float) -> str:
    total = n + failed
    res = []
    for kk in (k, k + failed):
        p = kk / total
        sigma = math.sqrt(max(p * (1.0 - p), 0.0) / total)
        res.append(abs(pred - p) <= tau * pred + z * sigma)   # tau q: the preregistered tau_basis (q, the prediction)
    return "agrees" if all(res) else ("disagrees" if not any(res) else "undecided")


def chi2_1_tail(t: float) -> float:
    return 1.0 if t <= 0 else 2.0 * (1.0 - _ND.cdf(math.sqrt(t)))


def verdict(prereg: dict, merged: dict) -> dict:
    check_prereg(prereg)
    setup = Setup(prereg)
    z = _ND.inv_cdf(1.0 - prereg["family_alpha"] / (2.0 * prereg["m"]))
    tau = prereg["tau_rel"]
    rows, bad_fail = [], []
    for s in setup.streams:
        key = s["key"]
        n, failed = merged[f"{key}/n"], merged[f"{key}/failed"]
        if n + failed == 0:
            raise SystemExit(f"no toys for {key}")
        if failed / (n + failed) > prereg["max_failed_fraction"]:
            bad_fail.append(key)
        mean = merged[f"{key}/sum_t"] / n if n else None
        sd = math.sqrt(max(merged[f"{key}/sum_t2"] / n - mean ** 2, 0.0) * n / (n - 1)) if n > 1 else None
        for j, q in enumerate(prereg["levels"]):
            k = merged[f"{key}/k_{j}"]
            rows.append({"stream": key, "level": q, "threshold": s["thresholds"][j], "t0": s["t0"], "k": k, "n": n,
                         "failed": failed, "toy_tail": k / (n + failed), "approx_tail": q,
                         "outcome": _agree(q, k, failed, n, tau, z),
                         "toy_mean": mean, "toy_sd": sd, "approx_mean": (1 if s["ordering"] == "normal" else -1) * s["t0"],
                         "approx_sd": 2.0 * math.sqrt(s["t0"])})
    ck = setup.control["key"]
    kc = merged[f"{ck}/k_control"]
    nc, fc = merged[f"{ck}/n"], merged[f"{ck}/failed"]
    pc = chi2_1_tail(setup.control_threshold)
    ctl = {"stream": ck, "level": prereg["control"]["level"], "threshold": setup.control_threshold,
           "control_tail": pc, "toy_tail": kc / (nc + fc), "outcome": _agree(pc, kc, fc, nc, tau, z)}
    ctl["rejected"] = ctl["outcome"] == "disagrees"
    if any(r["outcome"] == "disagrees" for r in rows):
        result = "fail"
    elif bad_fail or not ctl["rejected"] or any(r["outcome"] != "agrees" for r in rows):
        result = "inconclusive"
    else:
        result = "pass"
    return {"study": prereg["study"], "verdict": result, "z": z, "tau_rel": tau, "m": prereg["m"],
            "comparisons": rows, "control": ctl, "streams_over_failure_limit": bad_fail}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    a = p.parse_args(argv)
    prereg = json.loads(Path(a.prereg).read_text(encoding="utf-8"))
    if a.command == "run":
        if not 0 <= a.start < a.stop <= prereg["items"]:
            raise SystemExit("need 0 <= start < stop <= items")
        Path(a.out).write_text(json.dumps(run(prereg, a.start, a.stop), indent=1, sort_keys=True), encoding="utf-8")
        return 0
    merged = json.loads(Path(a.merged).read_text(encoding="utf-8"))
    merged = merged.get("counts", merged)
    print(json.dumps(verdict(prereg, merged), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

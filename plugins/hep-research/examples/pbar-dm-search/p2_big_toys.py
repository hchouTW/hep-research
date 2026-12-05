#!/usr/bin/env python3
"""cr-flux-fits P2, lane bigdm (escalation 107): BIG's anchored global toys on lane dm's committed anchored-toy code.

The toys are exactly p2_slim_fit.py's `anchored-toys` / `anchored-toys-merge` (sha256-pinned below, nothing of it is
edited), run on BIG's model: the BIG direct-run sets xs1b / xs2b (the fixed-code nulls of escalation 103, the anchors
and r_acc of the BIG anchored final records, the BIG DM templates). So escalation 102 (an uncovered toy hypothesis, or
an uncovered toy s = 0 fit, counts as a face), escalation 104 (the observed statistic needs every bb-NFW nominal s_hat
covered, not its s_up), escalation 105 (the delta_gamma_inj >= 0 domain bound is not a face, phi/nu bounds are; per toy
n_domain_bound; the merge refuses blocks without it) are lane dm's code, unchanged. Before any toy, `face_rule_check`
runs the loaded module on stub inputs and refuses if it does not behave by those rules.

BIG's family inputs are swapped into a private instance of p2_slim_fit (module name _p2_slim_fit_big; the module
p2_slim_fit itself is not touched), as lanes/bigdm/bigdm_scan.py 2339f480 did for the BIG nulls, scans and checks:
  - sets xs1b / xs2b: linear records lanes/bigdm/linear/linear-xs{1,2}.json, data fit-records/stage-a-BIG-xs{1,2}
    (BIG xs1's joint data are checked equal to SLIM xs1's in every numeric field; xs2b's data files equal BIG xs1's);
  - the BIG transport prior and F1C block (fit-records/stage-a-BIG-xs1/transport-prior-BIG.json, r16-BIG-6), driver
    family "BIG";
  - the BIG DM templates emulator/dm-big1d/templates.json (P2-R10, 175 templates);
  - toy seeds xs1b 2026120531, xs2b 2026120532 (escalation 107 rule entry, lane bigdm); N 7500 (P2-R8).
Blocks and merged reports carry family "BIG" and a "big_adapter" block (this script's and the pinned files' sha256).

usage:
  p2_big_toys.py anchored-toys (--from-campaign | --inputs DIR) --manifest-sha256 H --seed S --n-planned N
                               --start A --stop B
      as p2_slim_fit.py anchored-toys (block JSON on stdout only; exit 0 done, 1 not computed / stopped, 2 bad input).
      --from-campaign: inputs <campaign>/toy-inputs, CRFLUX_OUT = the campaign's parents[2]. --inputs: CRFLUX_OUT from
      the environment.
  p2_big_toys.py anchored-toys-merge --inputs DIR --manifest-sha256 H --blocks FILE [FILE ...] --out GLOBAL.json
      as p2_slim_fit.py anchored-toys-merge (exit 0 merged, 1 not merged, 2 bad input).
  p2_big_toys.py check-inputs --inputs DIR --manifest-sha256 H
      the job's own reader on a staged toy-inputs folder (no toy is run); prints a summary. Exit 0 ok, 2 refused.
  p2_big_toys.py selftest
      face_rule_check on the pinned module (no input is read). Exit 0 ok, 1 refused.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINNED = {  # lane dm's escalation-105 code (1f699fb09) and the escalation-103 fixed likelihood
    "p2_slim_fit.py": "b591192e54850a215cd65c2562fede320108a30568f00d1a58a1e9d79bab3ff3",
    "p2_likelihood.py": "a14b1b51d23a117b132b6b144fb187061f79859cb41cc801de7fbad07fa1934b",
    "p2_fit_driver.py": "483a7f4fb063e513c0169c951ba7c265490fcbe54487dc69e85814e893053b71",
}
MODULE_NAME = "_p2_slim_fit_big"
LINEAR = {"xs1b": "lanes/bigdm/linear/linear-xs1.json", "xs2b": "lanes/bigdm/linear/linear-xs2.json"}
RECORDS = {"xs1b": "stage-a-BIG-xs1", "xs2b": "stage-a-BIG-xs2"}
PRIOR = "fit-records/stage-a-BIG-xs1/transport-prior-BIG.json"
F1C_RESULT = "f1c/record/r16-BIG-6/result.json"
TEMPLATES = "emulator/dm-big1d/templates.json"
TOY_SEEDS_BIG = {"xs1b": 2026120531, "xs2b": 2026120532}
DOMAIN_NAME = "delta_gamma_inj"
DOMAIN_SLOT = 2                                     # theta index of delta_gamma_inj in the BIG direct-run fits


class AdapterError(ValueError):
    """The adapter refuses (bad pin, BIG inputs differ from the null's, face rule not as escalations 102/104/105)."""


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_module():
    """A private instance of the pinned p2_slim_fit (its imports p2_fit_driver / p2_likelihood are pinned too)."""
    for name, want in PINNED.items():
        got = sha(HERE / name)
        if got != want:
            raise AdapterError(f"{name}: sha256 {got} is not the pinned {want}")
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    spec = importlib.util.spec_from_file_location(MODULE_NAME, HERE / "p2_slim_fit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for m in (mod.drv, mod.pl):
        if sha(m.__file__) != PINNED[Path(m.__file__).name]:
            raise AdapterError(f"{m.__file__}: the module imported is not the pinned file")
    return mod


def patch(psf, check_data: bool = True):
    """BIG's family inputs into the private module (bigdm_scan.py 2339f480's patch, plus the BIG toy seeds)."""
    import numpy as np
    out_root, p2 = psf.roots()
    for s, lin in LINEAR.items():
        psf.SETS[s] = {"linear_model": lin, "records": RECORDS[s]}
        if (p2 / lin).exists():
            rec = json.loads((p2 / lin).read_text())
            if rec.get("family") != "BIG":
                raise AdapterError(f"{lin}: not a BIG linear record")
            if (Path(rec["records_dir"]) != p2 / "fit-records" / RECORDS[s] or Path(rec["prior"]) != p2 / PRIOR
                    or Path(rec["f1c_result"]) != out_root / F1C_RESULT):
                raise AdapterError(f"{lin}: records/prior/F1C differ from this adapter's")
    psf.PRIOR, psf.F1C_RESULT, psf.DIRECT_TEMPLATES = PRIOR, F1C_RESULT, TEMPLATES
    psf.RECORDS_XS1 = RECORDS["xs1b"]
    psf.TOY_SEEDS = dict(psf.TOY_SEEDS, **TOY_SEEDS_BIG)
    if check_data:
        jb = psf.pl.load_joint_data(p2 / "fit-records" / RECORDS["xs1b"])
        js = psf.pl.load_joint_data(p2 / "fit-records" / "stage-a-SLIM-xs1")
        for k in ("names", "y", "edges", "sizes", "c_data", "widths_tv", "quantity", "rigidity_remainder"):
            x, y = jb[k], js[k]
            same = (all(np.array_equal(np.asarray(x[i]), np.asarray(y[i])) for i in x) if isinstance(x, dict)
                    else np.array_equal(np.asarray(x, dtype=object), np.asarray(y, dtype=object))
                    if isinstance(x, list) else np.array_equal(x, y))
            if not same:
                raise AdapterError(f"BIG xs1 joint data differ from SLIM xs1's in {k}")
    drv = psf.drv

    class BigDriver(drv.P2FitDriver):
        def __init__(self, family, *a, **k):
            super().__init__("BIG", *a, **k)

    class DrvShim:
        P2FitDriver = BigDriver

        def __getattr__(self, n):
            return getattr(drv, n)
    psf.drv = DrvShim()

    def direct_templates(p2_, which, variant, edges_pbar):
        path = p2_ / TEMPLATES
        doc = json.loads(path.read_text())
        if doc.get("problems") or doc.get("n_templates") != 175 or doc.get("rule") != "P2-R10":
            raise psf.FitStop("BIG templates record is not a clean P2-R10 175")
        prefix = "bb-nfw-M" if which == "bb-nfw" else (which.split(":", 1)[1] + "-M" if which.startswith("centre:")
                                                       else None)
        if prefix is None:
            raise psf.FitStop(f"templates {which!r}")
        out = {float(k[len(prefix):]): np.asarray(v["pbar"], dtype=float) for k, v in doc["templates"].items()
               if k.startswith(prefix) and k[len(prefix):].replace(".", "", 1).isdigit()}
        if not out:
            raise psf.FitStop(f"no BIG template starts with {prefix!r}")
        if any(e.size != len(edges_pbar) - 1 for e in out.values()):
            raise psf.FitStop("BIG template bins differ from the pbar/p bins")
        prov = {"source": "direct 2D runs: pbar(DM-on) - pbar(DM-off) at BIG T centre (P2-R10)",
                "templates_sha256": sha(path), "variant": variant, "count": len(out)}
        if variant == "ratio-scaled":
            factor = np.asarray(doc["ratio_scale_pbar_1d_over_2d"], dtype=float)
            out = {m: e * factor for m, e in out.items()}
            prov["ratio_scale_factor"] = {"min": float(factor.min()), "max": float(factor.max()),
                                          "from": "p2-sb-big1 'BIG T centre' pbar / 2D DM-off pbar (P2-R10)"}
        elif variant != "nominal":
            raise psf.FitStop(f"variant {variant!r}")
        return dict(sorted(out.items())), prov
    psf.direct_templates = direct_templates
    return psf


# ---------------------------------------------------------------------------------------------- face rule check
class _Lik:
    """Likelihood stub: fit returns a fixed point (the s = 0 fit its own), with P2-R8's shared-data members."""
    def __init__(self, th, chi2, null=None):
        import numpy as np
        self.th, self.chi2, self.null = th, chi2, null
        self.y, self.cov, self.constraints, self.chol = np.zeros(3), np.eye(3), [], np.eye(3)

    def with_data(self, y, aux=None):
        return self

    def fit(self, start, attempt=0, bounds=None, s_fixed=None):
        if s_fixed == 0.0 and self.null is not None:
            return {"converged": True, "theta": self.null[0], "chi2": self.null[1]}
        return {"converged": True, "theta": self.th, "chi2": self.chi2}

    def predict(self, theta, s):
        import numpy as np
        return np.zeros(3)


class _Emu:
    def __init__(self, c=0.0):
        self.c = c

    def zs_distance(self, t):
        return abs(float(t[0]) - self.c)


BOUNDS_BIG = [(None, None), (None, None), (0.0, None), (None, None), (None, None), (0.2, 1.2), (-10.0, 10.0)]


def _stub_inputs(null_theta, best_theta, best_chi2=99.0, r_acc_0=10.0, anchors=None):
    from types import SimpleNamespace as NS
    import numpy as np
    f = NS(emu=_Emu(0.0), n_src=5, bounds=list(BOUNDS_BIG), domain_index={DOMAIN_NAME: DOMAIN_SLOT},
           driver=NS(reports=[]))
    obs = {"points": [{"mass": 10.0, "result": {"q0": 1.0, "best": {"theta": best_theta},
                                                "null": {"theta": null_theta}}}]}
    inp = {"f": f, "masses": [10.0], "base": {10.0: _Lik(best_theta, best_chi2, null=(null_theta, 100.0))},
           "alik": {}, "anchors": {}, "racc": {}, "r_acc_0": r_acc_0, "scope": {10.0: []},
           "theta0": np.asarray(null_theta, dtype=float), "observed": obs}
    if anchors:
        for a, (centre, racc, th, chi2) in anchors.items():
            inp["anchors"][a] = _Emu(centre)
            inp["racc"][a] = racc
            inp["alik"][(a, 10.0)] = _Lik(th, chi2)
            inp["scope"][10.0].append(a)
    return inp


def _merge_counts(psf, with_count: bool):
    """run_anchored_toy_merge of the loaded module on one stub block (4 toys, n_domain_bound 0/2/1/0), with its
    reader and TOY_N/TOY_SEEDS swapped for the call only: (n_domain_bound_toys, n_domain_bound_fits, n_face), or
    "refused" if it raises the escalation-105 refusal."""
    import tempfile
    at_dom = [0.0, 2.3, 0.0, 4.1, 3.1, 0.6, 0.0]
    inp = _stub_inputs(at_dom, at_dom)
    d = object.__new__(psf.drv.P2FitDriver)
    d.reports = []
    inp["f"].driver = d
    inp.update(null_doc={"covariance_sha256": "c"}, set="xs1b", files={"null.json": "n", "final.json": "f"})
    toys = [{"i": i, "t_glob": 0.5, "best_mass": 10.0, "face": False, "n_uncovered": 0, "n_anchor_used": 0,
             "n_domain_bound": nd} for i, nd in enumerate([0, 2, 1, 0])]
    if not with_count:
        for t in toys:
            del t["n_domain_bound"]
    blk = {"kind": "global-toy-block", "status": "done", "start": 0, "stop": 4, "masses": [10.0],
           "seed": TOY_SEEDS_BIG["xs1b"], "n_planned": 4, "theta_null": at_dom, "mu0_sha256": "m",
           "covariance_sha256": "c", "q0_observed": [1.0], "anchored": True, "manifest_sha256": "h", "toys": toys}
    saved = (psf.anchored_toy_inputs, psf.TOY_N, psf.TOY_SEEDS)
    psf.anchored_toy_inputs, psf.TOY_N = (lambda *_a: inp), 4
    psf.TOY_SEEDS = dict(saved[2], **TOY_SEEDS_BIG)
    try:
        with tempfile.TemporaryDirectory() as toy_dir:
            bf = Path(toy_dir) / "b.json"
            bf.write_text(json.dumps(blk))
            try:
                doc, code = psf.run_anchored_toy_merge(Path(toy_dir), "h", [bf])
            except ValueError as exc:
                return "refused" if "escalation 105" in str(exc) else f"error: {exc}"
            if code != 0:
                return f"code {code}"
            return doc["n_domain_bound_toys"], doc["n_domain_bound_fits"], doc["n_face"]
    finally:
        psf.anchored_toy_inputs, psf.TOY_N, psf.TOY_SEEDS = saved


def face_rule_check(psf) -> dict:
    """Run the loaded module's anchored-toy pieces on stub inputs with BIG's bounds; refuse unless they follow
    escalation 102 (uncovered toy hypothesis or s = 0 fit = face), 104 (s_hat-only coverage of the observed rows) and
    105 (delta_gamma_inj bound not a face, n_domain_bound counted; phi/nu bounds faces; merge needs n_domain_bound)."""
    import numpy as np
    inside = [0.0, 2.3, 0.1, 4.1, 3.1, 0.6, 0.0]
    at_dom = [0.0, 2.3, 0.0, 4.1, 3.1, 0.6, 0.0]
    on_phi = [0.0, 2.3, 0.1, 4.1, 3.1, 1.2, 0.0]
    on_nu = [0.0, 2.3, 0.1, 4.1, 3.1, 0.6, 10.0]
    far = [5.0, 2.3, 0.1, 4.1, 3.1, 0.6, 0.0]
    checks = {}

    def need(name, cond):
        checks[name] = bool(cond)
        if not cond:
            raise AdapterError(f"face rule check failed: {name}")

    fb = psf.anchored_face_bounds(BOUNDS_BIG, DOMAIN_SLOT)
    need("e105 face bounds drop only the delta_gamma_inj lower bound",
         fb[DOMAIN_SLOT] == (None, None) and [tuple(b) for b in fb[:DOMAIN_SLOT]] == BOUNDS_BIG[:DOMAIN_SLOT]
         and [tuple(b) for b in fb[DOMAIN_SLOT + 1:]] == BOUNDS_BIG[DOMAIN_SLOT + 1:])
    # data precondition (e105): a data fit at the domain bound is accepted, one on a phi face blocks
    ctx = psf._anchored_prepare(_stub_inputs(at_dom, at_dom), TOY_SEEDS_BIG["xs1b"], 7500)
    need("e105 data fit at the domain bound accepted", "report" not in ctx and ctx.get("domain_slot") == DOMAIN_SLOT)
    rep = psf._anchored_prepare(_stub_inputs(inside, on_phi), TOY_SEEDS_BIG["xs1b"], 7500).get("report")
    need("e105 data fit on a phi face blocks", rep is not None and rep.get("reason") == "data-fit-on-face")

    def toy(null_theta, best_theta, r_acc_0=10.0, anchors=None):
        inp = _stub_inputs(inside, inside, r_acc_0=r_acc_0, anchors=anchors)
        c = psf._anchored_prepare(inp, TOY_SEEDS_BIG["xs1b"], 7500)
        inp["base"][10.0] = _Lik(best_theta, 99.0, null=(null_theta, 100.0))
        return psf._anchored_toy_stat(inp, c, np.zeros(3), None, BOUNDS_BIG)
    r = toy(at_dom, at_dom)
    need("e105 toy fits at the domain bound: no face, n_domain_bound 2", r is not None and r[2] is False and r[5] == 2)
    need("e105 toy s_hat on a phi face is a face", toy(inside, on_phi)[2] is True)
    need("e105 toy s_hat on a nu face is a face", toy(inside, on_nu)[2] is True)
    need("e105 toy s = 0 fit on a phi face is a face", toy(on_phi, inside)[2] is True)
    r = toy(inside, far, r_acc_0=1.0)
    need("e102 uncovered toy hypothesis is a face (n_uncovered 1)", r[2] is True and r[3] == 1)
    r = toy(far, inside, r_acc_0=1.0)
    need("e102 toy s = 0 fit beyond r_acc_0 is a face", r[2] is True and r[3] >= 1)
    r = toy(inside, far, r_acc_0=1.0, anchors={"a2": (5.0, 0.5, far, 98.0)})
    need("e102 hypothesis covered by its anchor is not a face", r[2] is False and r[3] == 0 and r[4] == 1)
    # e104: the observed rows need only s_hat covered
    ok = {"mass_gev": 10.0, "status": "ok", "q0": 1.0, "theta_best": [0.0]}
    sup = {"mass_gev": 20.0, "status": "not computed", "q0": 4.0, "theta_best": [0.0]}
    shat = {"mass_gev": 20.0, "status": "not computed"}
    try:
        accepted = psf.observed_bbnfw_rows([ok, sup], [10.0, 20.0]) == [ok, sup]
    except ValueError:
        accepted = False
    need("e104 observed row with s_hat covered counts", accepted)
    try:
        psf.observed_bbnfw_rows([ok, shat], [10.0, 20.0])
        refused = False
    except ValueError:
        refused = True
    need("e104 observed row without s_hat refuses", refused)
    need("e105 merge counts n_domain_bound", _merge_counts(psf, with_count=True) == (2, 3, 0))
    need("e105 merge refuses blocks without n_domain_bound", _merge_counts(psf, with_count=False) == "refused")
    return checks


# ---------------------------------------------------------------------------------------------------- the CLI
def adapter_block(psf) -> dict:
    return {"script_sha256": sha(__file__), "pinned": dict(PINNED), "module": MODULE_NAME,
            "toy_seeds": dict(TOY_SEEDS_BIG), "prior": PRIOR, "f1c_result": F1C_RESULT, "templates": TEMPLATES,
            "rule": "escalation 107 (BIG toys = escalations 102, 104, 105 on lane dm's 1f699fb09 anchored-toy code)"}


def big_inputs(psf, inputs, manifest_sha):
    inp = psf.anchored_toy_inputs(Path(inputs), manifest_sha)
    if inp["set"] not in TOY_SEEDS_BIG:
        raise AdapterError(f"set {inp['set']!r}: p2_big_toys.py is for the BIG sets xs1b / xs2b only")
    f = inp["f"]
    names = f.theta_names()
    if f.domain_index != {DOMAIN_NAME: DOMAIN_SLOT} or names[DOMAIN_SLOT] != DOMAIN_NAME:
        raise AdapterError(f"domain slot {f.domain_index} / names {names}: not BIG's delta_gamma_inj at {DOMAIN_SLOT}")
    if [tuple(b) for b in f.bounds] != BOUNDS_BIG:
        raise AdapterError(f"fit bounds {f.bounds} differ from the BIG direct-run bounds {BOUNDS_BIG}")
    if inp["null_doc"].get("family") != "BIG":
        raise AdapterError("null.json is not a BIG null record")
    return inp


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    at = sub.add_parser("anchored-toys")
    at.add_argument("--manifest-sha256", required=True)
    at.add_argument("--inputs")
    at.add_argument("--from-campaign", action="store_true")
    for k in ("--seed", "--n-planned", "--start", "--stop"):
        at.add_argument(k, type=int, required=True)
    am = sub.add_parser("anchored-toys-merge")
    am.add_argument("--inputs", required=True)
    am.add_argument("--manifest-sha256", required=True)
    am.add_argument("--blocks", nargs="+", required=True)
    am.add_argument("--out", required=True)
    ci = sub.add_parser("check-inputs")
    ci.add_argument("--inputs", required=True)
    ci.add_argument("--manifest-sha256", required=True)
    sub.add_parser("selftest")
    args = ap.parse_args(argv)
    if args.cmd == "selftest":
        try:
            checks = face_rule_check(load_module())
        except AdapterError as exc:
            print(json.dumps({"status": "refused", "error": str(exc)}))
            return 1
        print(json.dumps({"status": "ok", "checks": checks, "script_sha256": sha(__file__)}))
        return 0
    try:
        psf = load_module()
        checks = face_rule_check(psf)
        if args.cmd == "anchored-toys":
            if args.from_campaign:
                if args.inputs:
                    raise ValueError("--from-campaign reads <campaign>/toy-inputs and writes stdout only: "
                                     "--inputs is refused")
                inputs, out_root = psf.anchored_campaign_inputs(Path.cwd())
                os.environ["CRFLUX_OUT"] = str(out_root)
            elif args.inputs:
                inputs = Path(args.inputs)
            else:
                raise ValueError("anchored-toys needs --inputs DIR or --from-campaign")
            patch(psf)
            big_inputs(psf, inputs, args.manifest_sha256)        # BIG-only checks before any toy
            doc, code = psf.run_anchored_toy_block(Path(inputs), args.manifest_sha256, args.seed, args.n_planned,
                                                   args.start, args.stop)
            doc = dict(doc, family="BIG", big_adapter=dict(adapter_block(psf), face_rule_check=checks))
            print(json.dumps(doc))
            return code
        patch(psf)
        if args.cmd == "check-inputs":
            inp = big_inputs(psf, args.inputs, args.manifest_sha256)
            print(json.dumps({"status": "ok", "set": inp["set"], "masses": len(inp["masses"]),
                              "r_acc": {"a0": inp["r_acc_0"], **inp["racc"]},
                              "scope_sizes": {str(m): len(v) for m, v in inp["scope"].items()},
                              "toy_seed": TOY_SEEDS_BIG[inp["set"]], "big_adapter": adapter_block(psf)}))
            return 0
        big_inputs(psf, args.inputs, args.manifest_sha256)
        doc, code = psf.run_anchored_toy_merge(Path(args.inputs), args.manifest_sha256, args.blocks)
        doc = dict(doc, family="BIG", big_adapter=dict(adapter_block(psf), face_rule_check=checks))
        Path(args.out).write_text(json.dumps(doc, indent=1) + "\n")
        print(json.dumps({k: doc.get(k) for k in ("kind", "set", "family", "status", "n_run", "n_failed", "n_face",
                                                  "p_global", "z_global", "n_domain_bound_toys",
                                                  "n_domain_bound_fits") if k in doc} | {"out_sha256": sha(args.out)}))
        return code
    except AdapterError as exc:
        print(json.dumps({"status": "failed", "error": f"AdapterError: {exc}"}))
        return 2
    except RuntimeError as exc:                                  # p2_slim_fit.FitStop of the private module
        if type(exc).__name__ != "FitStop":
            raise
        print(json.dumps({"status": "stopped", "reason": str(exc)}))
        return 1
    except (OSError, KeyError, ValueError) as exc:
        print(json.dumps({"status": "failed", "error": f"{type(exc).__name__}: {exc}"}))
        return 2


if __name__ == "__main__":
    sys.exit(main())

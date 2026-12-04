#!/usr/bin/env python3
"""The SLIM fits of P2-2 and P2-3 in the P2-R9 likelihood (cr-flux-fits P2; VALIDATION.md CRFLUX-P2, rule P2-R9 and the
rule text "P2-R9 made concrete for the SLIM fits", 2026-12-04). No provider run: the LIS comes from the committed SLIM
emulators, the centre-only DM templates from the direct runs already collected.

Chain: emulator LIS bins at (z_S, z_T = 0) -> p2_likelihood.JointDataModel (escalation 93 modulation, rigidity shift
on p and He, nu pseudo-row) -> p2_fit_driver route-M likelihood with C = C_data + J Sigma_T J^T + C_xs, J and C_xs at
the null best point by p2_likelihood.iterate_jacobian.
  theta = (z_S[5], phi, nu); bounds |z_S| <= 2.5, phi in [0.2, 1.2] GV, nu in [-10, 10]; s = <sigma v>/<sigma v>_ref.
  J_z: central differences +/- 1 along each whitened transport direction of the emulator (DM-off, nu included);
  J = J_z W (W the emulator's transport whitening, W Sigma_T W^T = 1 checked).

Direct-run sets (escalation 98, VALIDATION c0ee9bdd0, the P2-R10 addendum for SLIM): xs1d / xs2d. The background is
the linear source model of the set's converged direct-run null (lanes/dm/slimdm/linear-<set>.json, written by lane
dm's slimdm_fit.py): ln y_LIS(theta_S) = ln y_LIS(theta0) + J_S (theta_S - theta0) on the pbar, p, He bins and the
run's own 3He fraction (carried ln-linearly), theta_S = (gamma_inj_H, gamma_inj_He, delta_gamma_inj, ln abund_H,
ln abund_He); J (route-M at the null) and the C_xs background ratio are the record's, fixed; templates
from the direct 2D centre runs (emulator/slimdm-templates/templates.json), both sets.
Escalation 100 (maintainer, VALIDATION 61b0574de): every fit is profiled inside the provider's declared domain
delta_gamma_inj >= 0 (bound (0, None)); the other source coordinates stay unbounded. The domain bound is not a face
(at_domain_bound reports it); a scan row records delta_gamma_inj at s_hat, s = 0 and the profiled s_up point, and a
limit with delta_gamma_inj at the bound is flagged limit_at_domain_bound. delta_gamma_inj > 1 (the domain's upper end)
anywhere in a record is a stop.

Sets (--set): xs1 = background of emulator/dm-slim1/model.json (sb-slim1x), f3 from p2-sb-slim1 'SLIM T centre';
xs2 = emulator/sb-slim2y/model.json, f3 from p2-sb-slim2y 'SLIM T centre'. Both use the set-1 DM templates
(escalation 82), the stage-A SLIM fit-records' data and covariances, F1C r17-SLIM-final's fisher_full (S6) and the W17
C_xs map. Paths are under $CRFLUX_OUT/p2 (and $CRFLUX_OUT/f1c).

usage:
  p2_slim_fit.py null --set xs1|xs2 --out NULL.json
      the null fit with the J iteration; goodness of fit per dataset and range; chi2 + ln det C. Exit 0 converged,
      1 stopped (J iteration not converged, a fit failed, or the null on a face), 2 bad input.
  p2_slim_fit.py scan --null NULL.json --templates bb-nfw | centre:<prefix> [--variant nominal|ratio-scaled]
                      [--masses M1,M2,...] --out SCAN.json
      P2FitDriver.mass_scan over the template set (local q0, Z, s_95 and <sigma v>_95, the DM best fit's goodness of
      fit), with the P2-R9 interpretation labels. <prefix> is a centre-only label of p2-dm-slim1 (bb-einasto, WW-nfw,
      bb-cosmixs-nfw, bb-nfw-core0.5). Exit 0 done, 1 not computed (a data fit on a face or restart-cap), 2 bad input.
  p2_slim_fit.py he3-check --set xs2 --out CHECK.json
      escalation 93's f3 check on the set's own source-varied stage-B points (0.05 sigma_data at phi 0.4/0.6/0.9).
      Exit 0 PASS, 1 FAIL.
  p2_slim_fit.py toys --null NULL.json --null-sha256 H --scan SCAN.json --scan-sha256 H --seed S --n-planned N
                      --start A --stop B [--crflux-out DIR] [--block-out FILE]
  p2_slim_fit.py toys --from-campaign --null-sha256 H --scan-sha256 H --seed S --n-planned N --start A --stop B
      toys [A, B) of the P2-R8 global toys of a re-centred set (VALIDATION, lane dm, escalation 97): the scan must be
      this null's bb-nfw nominal scan, done; seed and N are the rule's for the set. The block JSON is printed on
      stdout (the batch tool's `tool` kind keeps it) and written to --block-out. Exit 0 done, 1 not computed (a data
      fit on a face or an incomplete observed scan), 2 bad input.
      --from-campaign (batch jobs; a frozen command names no data path): the campaign folder is the ancestor of the
      working directory that holds outputs/ and manifest.json (crflux_job.py tool runs in
      <campaign>/outputs/<chunk>/crflux-*/work); the inputs are <campaign>/toy-inputs/null.json and scan.json, each
      checked against its pinned sha256; CRFLUX_OUT is the campaign's parents[2] (<out>/p2/campaigns/<name>); the
      block goes to stdout only (--null, --scan, --crflux-out and --block-out are refused).
  p2_slim_fit.py anchored-toys (--from-campaign | --inputs DIR) --manifest-sha256 H --seed S --n-planned N
                               --start A --stop B
      escalation 102 (VALIDATION 829ba642d): toys [A, B) of a direct-run set's global toys under the anchors. The
      inputs are <campaign>/toy-inputs (or DIR): manifest.json (pinned) and the files it lists with their sha256
      (null.json, final.json = the anchored final record, checkjudge.json = the anchor check judgement, and per anchor
      its linear record and profiles record). The draw, seed, N, mu0 and C are the unanchored toys'. Each toy: s = 0
      fit with the base model; each bb-nfw mass's s_hat fit with the nearest covering anchor of its A1 scope, else the
      base inside r_acc_0; uncovered = n_face. Block on stdout only. Exit codes as toys.
      Escalation 105 (VALIDATION 709701d8d): the delta_gamma_inj = 0 domain bound is not a face here, for the data
      fits (precondition) and the toy fits alike; phi/nu bounds stay faces. A toy's s = 0 fit and chosen s_hat fits
      with delta_gamma_inj <= 1e-6 are counted per toy (n_domain_bound), never in face.
  p2_slim_fit.py anchored-toys-merge --inputs DIR --manifest-sha256 H --blocks FILE [FILE ...] --out GLOBAL.json
      every toy exactly once, then the global_toys report against the anchored observed statistic, with the
      fraction of uncovered toy hypotheses and of anchor-model fits, and the escalation-105 counts
      n_domain_bound_toys (toys with >= 1 fit at the domain bound) and n_domain_bound_fits (all such fits).
  p2_slim_fit.py toys-merge --null NULL.json --scan SCAN.json --blocks FILE [FILE ...] --out GLOBAL.json
      every toy 0..N-1 exactly once (block files or the tool's result files), then the global_toys report.
      Exit 0 merged, 1 not merged, 2 bad input.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[1]
for _p in (str(HERE), str(PLUGIN / "adapters" / "cr-propagation" / "assets")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np  # noqa: E402

import emulator_pbar_model as epm  # noqa: E402
import p2_fit_driver as drv  # noqa: E402
import p2_likelihood as pl  # noqa: E402

FORMAT = "p2-slim-fit/1"
SIGMAV_REF = 3e-26
Z_S_BOX = 2.5
S_MAX = 1e4
GOF_THRESHOLD = 0.01            # P2-R9 interpretation: the DM fit's pbar/p goodness of fit p >= 0.01
# escalation 100 (VALIDATION 61b0574de): the provider's declared domain of delta_gamma_inj is [0, 1]; P2-R10 profiles
# every hypothesis of the direct-run sets inside delta_gamma_inj >= 0 (the lower end is a bound, the upper a stop)
DOMAIN_BOUNDS = {"delta_gamma_inj": (0.0, None)}
DOMAIN_UPPER_STOP = {"delta_gamma_inj": 1.0}
DOMAIN_AT_BOUND_TOL = 1e-6
DCHI2_95, DCHI2_95_TOL = 2.71, 0.01
E0_CHECK_RTOL, E0_CHECK_MIN_FRACTION = 1e-6, 1e-3
SETS = {
    "xs1": {"background": "emulator/dm-slim1/model.json", "f3_campaign": "p2-sb-slim1", "records": "stage-a-SLIM-xs1",
            "stage_a": "stages-a/sigma-loc-SLIM-xs1.json"},
    "xs2": {"background": "emulator/sb-slim2y/model.json", "f3_campaign": "p2-sb-slim2y",
            "records": "stage-a-SLIM-xs2", "stage_a": "stages-a/sigma-loc-SLIM-xs2.json"},
    # escalation 96 (a): the re-centred stage B (VALIDATION 511fe22c2); phi starts at the centre record's phi
    "xs1rc": {"background": "emulator/sb-slim1rc/model.json", "f3_campaign": "p2-sb-slim1rc",
              "records": "stage-a-SLIM-xs1", "stage_a": "stages-a/sigma-loc-SLIM-xs1.json",
              "centre": "lanes/dm/recentre/centre-xs1.json"},
    "xs2rc": {"background": "emulator/sb-slim2rc/model.json", "f3_campaign": "p2-sb-slim2rc",
              "records": "stage-a-SLIM-xs2", "stage_a": "stages-a/sigma-loc-SLIM-xs2.json",
              "centre": "lanes/dm/recentre/centre-xs2.json"},
    # escalation 98: SLIM by direct runs (P2-R10 addendum for SLIM, c0ee9bdd0)
    "xs1d": {"linear_model": "lanes/dm/slimdm/linear-xs1.json", "records": "stage-a-SLIM-xs1"},
    "xs2d": {"linear_model": "lanes/dm/slimdm/linear-xs2.json", "records": "stage-a-SLIM-xs2"},
}
DIRECT_TEMPLATES = "emulator/slimdm-templates/templates.json"
LINEAR_FORMAT = "p2-slimdm-linear/1"
DM_MODEL = "emulator/dm-slim1/model.json"
DM_JUDGEMENT = "emulator/dm-slim1/dm-judgement-esc90.json"
DM_CAMPAIGNS = ("p2-dm-slim1", "p2-dm-slim1-r2")
RECORDS_XS1 = "stage-a-SLIM-xs1"
CROSS_SECTION_MAP = "fit-records/cxs-w17/cxs-w17-pbar-p-2021.json"
PRIOR = "fit-records/stage-a-SLIM-xs1/transport-prior-SLIM.json"
F1C_RESULT = "f1c/record/r17-SLIM-final/result.json"
T_CENTRE = "SLIM T centre"
TOY_N = 7500                                               # VALIDATION 913d728c8 (escalation 97)
TOY_SEEDS = {"xs1rc": 2026120511, "xs2rc": 2026120512,
             "xs1d": 2026120521, "xs2d": 2026120522}             # c0ee9bdd0 (escalation 98)
SPECIES_KEY = {("antiproton", "proton"): "pbar/p", ("antiproton",): "pbar", ("proton",): "p", ("helium",): "He"}


class FitStop(RuntimeError):
    """A stop of the rule (reported, exit 1)."""


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def roots() -> tuple[Path, Path]:
    out = os.environ.get("CRFLUX_OUT")
    if not out:
        raise SystemExit("CRFLUX_OUT is not set")
    return Path(out), Path(out) / "p2"


# ------------------------------------------------------------------------------------------------ inputs
def response(p2: Path, campaign: str, k: int) -> dict:
    """The provider response of chunk k (its latest attempt), as lanes/dm/check_modulation.py."""
    att = sorted(glob.glob(str(p2 / f"campaigns/{campaign}/outputs/c{k:04d}/c{k:04d}-a[0-9][0-9].json")))
    if not att:
        raise FitStop(f"{campaign} c{k:04d}: no output")
    rec = json.loads(Path(att[-1]).read_text())["result"]["records"][0]["records"][0]
    return json.loads(Path(rec["response"]).read_text())["results"][0]


def predictions(resp: dict) -> dict:
    out = {}
    for p in resp["predictions"]:
        key = SPECIES_KEY[tuple(s["name"] for s in p["observable"]["species"])]
        if p["observable"]["bin_semantics"] != "bin-averaged":
            raise FitStop(f"{key}: not bin-averaged")
        out[key] = p["values"]
    return out


def labels(p2: Path, campaign: str) -> list:
    return json.loads((p2 / f"campaigns/{campaign}/requests.json").read_text())["labels"]


def helium3_reference(p2: Path, campaign: str, he_edges) -> tuple:
    lab = labels(p2, campaign)
    k = lab.index(T_CENTRE)
    r = response(p2, campaign, k)
    e = predictions(r)["He"]["edges"]
    if not np.allclose(e, he_edges, rtol=1e-12, atol=0):
        raise FitStop(f"{campaign} T centre: He edges differ from the data's")
    return pl.helium3_fraction(r["isotopic_lis"], e), {"campaign": campaign, "chunk": f"c{k:04d}", "label": T_CENTRE}


class SlimEmulator:
    """Background LIS bins of a SLIM emulator at (z_S, z_T)."""

    def __init__(self, model: dict):
        self.m = model
        bg = model["background"]
        self.src, self.tr = bg["source_coordinates"], bg["transport_coordinates"]
        self.edges = {o["id"]: o["edges"] for o in bg["observables"]}
        blocks = {b["kind"]: b for b in model["coordinates"]["blocks"]}
        self.source_block, self.transport_block = blocks["source"], blocks["transport"]

    def lis(self, z_s, z_t=None) -> dict:
        z = dict(zip(self.src, map(float, z_s)))
        z.update(dict(zip(self.tr, map(float, z_t if z_t is not None else [0.0] * len(self.tr)))))
        b = epm.background(self.m, z)
        return {"pbar": np.asarray(b["pbar"]), "p": np.asarray(b["p"]), "He": np.asarray(b["He"])}

    def physical(self, z_s) -> dict:
        """The source parameters of z_S (z = W (u - c), u ln for a log parameter), transport at its centre."""
        out = {}
        for blk, z in ((self.source_block, np.asarray(z_s, dtype=float)),
                       (self.transport_block, np.zeros(len(self.tr)))):
            u = np.linalg.solve(np.asarray(blk["whitening"], dtype=float), z)
            for p, t, c, du in zip(blk["parameters"], blk["transforms"], blk["centre"], u):
                out[p] = float(math.exp(math.log(c) + du) if t == "log" else c + du)
        out.update({k: float(v) for k, v in (self.m["coordinates"].get("fixed") or {}).items()})
        return out


class LinearBackground:
    """The direct-run linear source model of escalation 98 (P2-R10): the SlimEmulator interface on theta_S."""
    SRC = ["gamma_inj_H", "gamma_inj_He", "delta_gamma_inj", "ln_abund_H", "ln_abund_He"]
    KEYS = ("pbar", "p", "He", "he3_fraction")

    def __init__(self, rec: dict):
        if rec.get("format") != LINEAR_FORMAT:
            raise FitStop(f"linear model format {rec.get('format')!r}")
        self.rec = rec
        self.src, self.tr = list(self.SRC), []
        self.theta0 = np.asarray(rec["theta0"], dtype=float)
        self.ln0 = {k: np.log(np.asarray(rec["lis0"][k], dtype=float)) for k in self.KEYS}
        self.jac = {k: np.asarray(rec["source_jacobian"][k], dtype=float) for k in self.KEYS}
        for k in self.KEYS:
            if self.jac[k].shape != (self.ln0[k].size, 5) or not np.all(np.isfinite(self.jac[k])):
                raise FitStop(f"linear model: J_S[{k}] shape or values")
        self.edges = {k: rec["edges"][k] for k in ("pbar", "p", "He")}

    def lis(self, theta_s, z_t=None) -> dict:
        if z_t is not None:
            raise FitStop("the direct-run model has no transport coordinate (transport held)")
        d = np.asarray(theta_s, dtype=float) - self.theta0
        return {k: np.exp(self.ln0[k] + self.jac[k] @ d) for k in self.KEYS}

    def physical(self, theta_s) -> dict:
        t = np.asarray(theta_s, dtype=float)
        return {"gamma_inj_H": float(t[0]), "gamma_inj_He": float(t[1]), "delta_gamma_inj": float(t[2]),
                "abund_H": float(math.exp(t[3])), "abund_He": float(math.exp(t[4]))}

    def zs_distance(self, theta_s) -> float:
        """||z_S|| from theta0 in the set's stage-A Sigma_loc whitening (the r_acc metric)."""
        return float(np.linalg.norm(np.asarray(self.rec["source_whitening"], dtype=float)
                                    @ (np.asarray(theta_s, dtype=float) - self.theta0)))


def direct_templates(p2: Path, which: str, variant: str, edges_pbar) -> tuple[dict, dict]:
    """Escalation 98: E from the direct 2D centre runs (slimdm_templates.py record), every template set."""
    path = p2 / DIRECT_TEMPLATES
    doc = json.loads(path.read_text())
    if doc.get("problems") or doc.get("n_templates") != 175 or \
            doc.get("held_transport_check", {}).get("compared_items") != 176:
        raise FitStop("direct templates record is not a clean 175/176")
    prefix = "bb-nfw-M" if which == "bb-nfw" else (which.split(":", 1)[1] + "-M" if which.startswith("centre:") else None)
    if prefix is None:
        raise FitStop(f"templates {which!r}")
    out = {float(k[len(prefix):]): np.asarray(v["pbar"], dtype=float) for k, v in doc["templates"].items()
           if k.startswith(prefix) and k[len(prefix):].replace(".", "", 1).isdigit()}
    if not out:
        raise FitStop(f"no direct template starts with {prefix!r}")
    if any(e.size != len(edges_pbar) - 1 for e in out.values()):
        raise FitStop("direct template bins differ from the pbar/p bins")
    prov = {"source": "direct 2D runs: pbar(DM-on) - pbar(DM-off) at SLIM T centre (escalation 98)",
            "templates_sha256": sha(path), "variant": variant, "count": len(out)}
    if variant == "ratio-scaled":
        factor = np.asarray(doc["ratio_scale_pbar_1d_over_2d"], dtype=float)
        out = {m: e * factor for m, e in out.items()}
        prov["ratio_scale_factor"] = {"min": float(factor.min()), "max": float(factor.max()), "from": doc["ratio_from"]}
    elif variant != "nominal":
        raise FitStop(f"variant {variant!r}")
    return dict(sorted(out.items())), prov


def dm_templates(p2: Path, which: str, variant: str, edges_pbar) -> tuple[dict, dict]:
    """{mass: E (pbar LIS excess at <sigma v>_ref on the pbar/p edges)} and provenance."""
    dm_model = json.loads((p2 / DM_MODEL).read_text())
    lab = labels(p2, DM_CAMPAIGNS[0])
    off_k = lab.index(f"{T_CENTRE} | DM-off")
    off = predictions(response(p2, DM_CAMPAIGNS[0], off_k))["pbar"]
    if not np.allclose(off["edges"], edges_pbar, rtol=1e-12, atol=0):
        raise FitStop("DM-off pbar edges differ from the data's pbar/p edges")
    off_v = np.asarray(off["values"], dtype=float)
    r2_items = set()
    r2_labels = labels(p2, DM_CAMPAIGNS[1]) if (p2 / f"campaigns/{DM_CAMPAIGNS[1]}/requests.json").exists() else []

    def direct(label):
        if label in r2_labels:
            r2_items.add(label)
            return np.asarray(predictions(response(p2, DM_CAMPAIGNS[1], r2_labels.index(label)))["pbar"]["values"])
        return np.asarray(predictions(response(p2, DM_CAMPAIGNS[0], lab.index(label)))["pbar"]["values"])

    out, prov = {}, {"source": None, "dm_model_sha256": sha(p2 / DM_MODEL), "variant": variant}
    if which == "bb-nfw":
        jud = json.loads((p2 / DM_JUDGEMENT).read_text())
        prov.update(source="dm-slim1 emulator E0 at z_T = 0", judgement_sha256=sha(p2 / DM_JUDGEMENT),
                    judgement_verdict=jud.get("verdict") or jud.get("status"))
        worst = 0.0
        for t in dm_model["dm"]["templates"]:
            if t["sigmav_ref_cm3_s"] != SIGMAV_REF:
                raise FitStop(f"{t['key']}: sigmav_ref {t['sigmav_ref_cm3_s']}")
            e0 = np.asarray(t["centre"]["pbar"], dtype=float)
            # the direct construction reproduces E0 (rule text 2026-12-04)
            d = direct(f"{T_CENTRE} | bb-nfw M{t['mass_gev']:g}") - off_v
            sel = np.abs(d) >= E0_CHECK_MIN_FRACTION * off_v
            if np.any(sel):
                worst = max(worst, float(np.max(np.abs(e0[sel] / d[sel] - 1))))
            out[float(t["mass_gev"])] = e0
        prov["e0_vs_direct_worst_rel"] = worst
        if worst > E0_CHECK_RTOL:
            raise FitStop(f"emulator E0 differs from DM-on - DM-off by {worst:.3g} relative (> {E0_CHECK_RTOL})")
    elif which.startswith("centre:"):
        prefix = f"{T_CENTRE} | centre-only {which.split(':', 1)[1]} M"
        hits = [x for x in lab if x.startswith(prefix)]
        if not hits:
            raise FitStop(f"no centre-only label starts with {prefix!r}")
        for x in hits:
            out[float(x[len(prefix):])] = direct(x) - off_v
        prov.update(source="direct 2D runs: pbar(DM-on) - pbar(DM-off) at SLIM T centre", labels=len(hits),
                    from_r2=sorted(r2_items))
    else:
        raise FitStop(f"templates {which!r}")
    if variant == "ratio-scaled":
        lab1 = labels(p2, "p2-sb-slim1")
        one_d = np.asarray(predictions(response(p2, "p2-sb-slim1", lab1.index(T_CENTRE)))["pbar"]["values"])
        factor = one_d / off_v
        out = {m: e * factor for m, e in out.items()}
        prov["ratio_scale_factor"] = {"min": float(factor.min()), "max": float(factor.max()),
                                      "from": "p2-sb-slim1 'SLIM T centre' pbar / p2-dm-slim1 DM-off pbar"}
    elif variant != "nominal":
        raise FitStop(f"variant {variant!r}")
    return dict(sorted(out.items())), prov


class SlimFit:
    """Everything one SLIM family x set needs: data, emulator, data model, driver, bounds."""

    def __init__(self, set_name: str):
        self.out_root, self.p2 = roots()
        cfg = SETS[set_name]
        self.set_name = set_name
        self.files = {}
        rec_dir = self.p2 / "fit-records" / cfg["records"]
        self.joint = pl.load_joint_data(rec_dir)
        if cfg["records"] != RECORDS_XS1:
            ref = pl.load_joint_data(self.p2 / "fit-records" / RECORDS_XS1)
            if ref["files"] != self.joint["files"]:
                raise FitStop("xs2 data records differ from xs1's (the rule needs the same files)")
        self.files.update({f"records/{k}": v for k, v in self.joint["files"].items()})
        self.direct = "linear_model" in cfg
        if self.direct:
            model_path = self.p2 / cfg["linear_model"]
            self.linear = json.loads(model_path.read_text())
            if self.linear.get("set") != set_name[:-1] or self.linear.get("status") != "converged":
                raise FitStop(f"{cfg['linear_model']}: not this set's converged direct-run null")
            self.emu = LinearBackground(self.linear)
            self.files["linear_model"] = sha(model_path)
        else:
            model_path = self.p2 / cfg["background"]
            self.emu = SlimEmulator(json.loads(model_path.read_text()))
            self.files["background_model"] = sha(model_path)
        for name, key in (("pbar/p", "pbar"), ("p", "p"), ("He", "He")):
            if not np.allclose(self.emu.edges[key], self.joint["edges"][name], rtol=1e-12, atol=0):
                raise FitStop(f"emulator {key} edges differ from the data's {name} edges")
        if self.direct:
            self.f3 = np.exp(self.emu.ln0["he3_fraction"])        # the default; each call passes its own f3
            self.f3_ref = {"kind": "each direct run's own (escalation 93, BIG clause; c0ee9bdd0)"}
            self.phi_stage_a = float(self.linear["fit_side0"][0])
        else:
            self.f3, self.f3_ref = helium3_reference(self.p2, cfg["f3_campaign"], self.joint["edges"]["He"])
            sa = json.loads((self.p2 / cfg["stage_a"]).read_text())
            self.phi_stage_a = float(sa["best_fit_natural"]["phi_2011_2018_gv"])
            self.files["stage_a"] = sha(self.p2 / cfg["stage_a"])
        if "centre" in cfg:
            cen = json.loads((self.p2 / cfg["centre"]).read_text())
            if cen.get("format") != "p2-slim-recentre/1" or f"{cen['set']}rc" != set_name:
                raise FitStop(f"{cfg['centre']}: not this set's centre record")
            self.phi_stage_a = float(cen["best_fit_natural"]["phi_2011_2018_gv"])
            self.files["centre"] = sha(self.p2 / cfg["centre"])
        self.model = pl.JointDataModel(self.joint, self.f3, phi_start=self.phi_stage_a)
        prior = json.loads((self.p2 / PRIOR).read_text())
        f1c = json.loads((self.out_root / F1C_RESULT).read_text())["fits"][0]["fisher_full"]
        self.driver = drv.P2FitDriver("SLIM", prior, runs_used=0, f1c_fisher_full=f1c)
        self.sigma_t = np.asarray(self.driver.prior["matrix"], dtype=float)
        if self.direct:
            self.whitening = None
        elif list(self.driver.prior["coordinates"]) != ["ln(D0_cm2_s)", "delta", "R_break_gv", "delta_below"] or \
                self.emu.transport_block["parameters"] != ["D0_cm2_s", "delta", "R_break_gv", "delta_below"] or \
                self.emu.transport_block["transforms"] != ["log", "linear", "linear", "linear"]:
            raise FitStop("transport coordinates of the prior and the emulator differ")
        else:
            self.whitening = np.asarray(self.emu.transport_block["whitening"], dtype=float)
        self.cross_section_map = json.loads((self.p2 / CROSS_SECTION_MAP).read_text())
        self.files.update(prior=sha(self.p2 / PRIOR), f1c_result=sha(self.out_root / F1C_RESULT),
                          cross_section_map=sha(self.p2 / CROSS_SECTION_MAP))
        self.n_src = len(self.emu.src)
        if self.direct:
            src_bounds = [DOMAIN_BOUNDS.get(k, (None, None)) for k in self.emu.src]
        else:
            src_bounds = [(-Z_S_BOX, Z_S_BOX)] * self.n_src
        self.bounds = src_bounds + list(pl.JointDataModel.fit_side_bounds)
        self.domain_index = {k: self.emu.src.index(k) for k in DOMAIN_BOUNDS} if self.direct else {}
        self.nu_index = self.n_src + 1
        self.constraints = [{"index": self.nu_index, "centre": 0.0, "sigma": 1.0, "name": "rigidity_scale"}]

    # forward pieces
    def predict(self, theta, s=0.0, e=None, z_t=None):
        th = np.asarray(theta, dtype=float)
        return self.model.predict(self.emu.lis(th[:self.n_src], z_t), th[self.n_src:], e, s)

    def forward(self, e=None):
        return lambda theta, s: self.predict(theta, s, e)

    def jacobian_x(self, theta):
        cols = []
        for k in range(len(self.emu.tr)):
            zt = np.zeros(len(self.emu.tr))
            zt[k] = 1.0
            cols.append((self.predict(theta, z_t=zt) - self.predict(theta, z_t=-zt)) / 2.0)
        return pl.transport_jacobian_from_whitened(np.column_stack(cols), self.whitening, self.sigma_t)

    def background_ratio(self, theta):
        if self.direct:                                   # the record's b: the stencil centre at the J fit side
            return np.asarray(self.linear["cxs_background_ratio"], dtype=float)
        th = np.asarray(theta, dtype=float)
        return self.model.observables(self.emu.lis(th[:self.n_src]), th[self.n_src:])["pbar/p"]

    def xs_member(self, theta):
        idx = self.joint["names"].index("pbar/p")
        return pl.embed_block(pl.cross_section_member(self.cross_section_map, self.background_ratio(theta)),
                              self.joint["sizes"], idx)

    def likelihood(self, jac, xs_member, e=None):
        return self.driver.likelihood(self.joint["y"], self.joint["c_data"], jac, self.forward(e),
                                      extra_covariance=xs_member, constraints=self.constraints)

    def on_face(self, theta) -> list:
        out = []
        dom = set(getattr(self, "domain_index", {}).values())
        for i, (x, (lo, hi)) in enumerate(zip(theta, self.bounds)):
            if lo is None or hi is None or i in dom:
                continue                                  # no source face in the direct-run model; the domain bound
            tol = 1e-6 * (hi - lo)
            if x - lo <= tol or hi - x <= tol:
                out.append(i)
        return out

    def at_domain_bound(self, theta) -> list:
        """Escalation 100: the names of the domain-bounded coordinates on their bound (not a face)."""
        out = []
        for k, i in getattr(self, "domain_index", {}).items():
            lo, hi = self.bounds[i]
            x = float(theta[i])
            if (lo is not None and x - lo <= DOMAIN_AT_BOUND_TOL) or (hi is not None and hi - x <= DOMAIN_AT_BOUND_TOL):
                out.append(k)
        return out

    def outside_domain(self, theta) -> list:
        """Escalation 100: domain coordinates beyond the declared upper end (a stop) or below a bound."""
        out = []
        for k, i in getattr(self, "domain_index", {}).items():
            x, (lo, _hi) = float(theta[i]), self.bounds[i]
            if (lo is not None and x < lo - DOMAIN_AT_BOUND_TOL) or x > DOMAIN_UPPER_STOP.get(k, math.inf):
                out.append(k)
        return out

    def domain_flags(self, theta) -> dict:
        th = np.asarray(theta, dtype=float)
        return {k: float(th[i]) for k, i in getattr(self, "domain_index", {}).items()} | \
            {"at_domain_bound": self.at_domain_bound(th), "outside_domain": self.outside_domain(th)}

    def theta_names(self) -> list:
        return list(self.emu.src) + list(pl.JointDataModel.FIT_SIDE)

    def gof(self, lik, theta, s, e=None, n_free=7):
        th = np.asarray(theta, dtype=float)
        r = self.joint["y"] - self.predict(th, s, e)
        return pl.marginal_gof(r, lik.cov, self.joint, n_free=n_free,
                               constraint_rows=[(th[self.nu_index] - c["centre"]) / c["sigma"]
                                                for c in lik.constraints])


def provenance(extra: dict) -> dict:
    return {"script_sha256": sha(Path(__file__)), "p2_likelihood_sha256": sha(HERE / "p2_likelihood.py"),
            "p2_fit_driver_sha256": sha(HERE / "p2_fit_driver.py"), "driver_version": drv.DRIVER_VERSION,
            "emulator_pbar_model_sha256": sha(Path(epm.__file__)), **extra}


# ------------------------------------------------------------------------------------------------ null
def run_null_direct(set_name: str) -> tuple[dict, int]:
    """Escalation 98: the null of the linear source model at the direct-run null theta0 (J and C fixed, the record's).
    The staged LM on direct runs converged at theta0 (predicted decrease <= 0.1); this refit gives the record."""
    f = SlimFit(set_name)
    rec = f.linear
    jac = np.asarray(rec["transport_jacobian"], dtype=float)
    cx = f.xs_member(None)
    lik = f.likelihood(jac, cx)
    start = list(map(float, rec["theta0"])) + list(map(float, rec["fit_side0"]))
    fit = fit_with_restarts(lik, start, f.bounds)
    doc = {"format": FORMAT, "kind": "null", "set": set_name, "family": "SLIM",
           "rule": "P2-R10 addendum for SLIM (escalation 98, c0ee9bdd0) in P2-R9", "theta_names": f.theta_names(),
           "bounds": f.bounds, "theta_start": start, "f3_reference": f.f3_ref, "files": f.files}
    if not fit.get("converged", True) or "theta" not in fit:
        doc.update(status="stopped", reason=f"null fit {fit.get('status')}")
        return dict(doc, provenance=provenance({})), 1
    theta = np.asarray(fit["theta"], dtype=float)
    chi2 = lik.chi2(theta, 0.0)
    face = f.on_face(theta)
    gof = f.gof(lik, theta, 0.0)
    p_pbar = gof["datasets"]["pbar/p"]["p"]
    dflags = f.domain_flags(theta)
    stopped = bool(face or dflags["outside_domain"])
    doc.update(
        status="converged" if not stopped else ("outside-domain" if dflags["outside_domain"] else "data-fit-on-face"),
        face_coordinates=[f.theta_names()[i] for i in face], domain=dflags,
        domain_rule="escalation 100: delta_gamma_inj >= 0 bound, not a face (VALIDATION 61b0574de)",
        theta=theta.tolist(), physical=f.emu.physical(theta[:f.n_src]), phi_gv=float(theta[f.n_src]),
        rigidity_scale=float(theta[f.nu_index]), chi2=chi2, fit=fit, gof=gof, log_det_c=lik.log_det,
        minus_two_log_likelihood=chi2 + lik.log_det, zs_from_theta0=f.emu.zs_distance(theta[:f.n_src]),
        direct_m2lnl_at_theta0=rec.get("m2lnl"), jacobian_point=start, jacobian=jac.tolist(),
        cxs_background_ratio=f.background_ratio(None).tolist(),
        covariance_sha256=hashlib.sha256(np.ascontiguousarray(lik.cov).tobytes()).hexdigest(),
        interpretation={"null_pbar_p_gof_p": p_pbar, "label_conditional": bool(p_pbar < GOF_THRESHOLD),
                        "label": (f"conditional on a background model that fails goodness of fit (p = {p_pbar:.2g})"
                                  if p_pbar < GOF_THRESHOLD else None)})
    return dict(doc, provenance=provenance({})), (0 if not stopped else 1)


def run_null(set_name: str) -> tuple[dict, int]:
    if "linear_model" in SETS[set_name]:
        return run_null_direct(set_name)
    f = SlimFit(set_name)
    theta_start = [0.0] * f.n_src + [f.phi_stage_a, 0.0]
    cache = {}

    def jacobian_at(theta):
        key = tuple(np.round(np.asarray(theta, dtype=float), 15))
        j = f.jacobian_x(theta)
        cache[key] = (j, f.xs_member(theta))
        cache["last_point"] = list(map(float, theta))
        return j

    def fit_null(j, start):
        key = tuple(np.round(np.asarray(start, dtype=float), 15))
        _j, cx = cache[key]
        lik = f.likelihood(j, cx)
        res = fit_with_restarts(lik, start, f.bounds)
        res["jacobian_point"] = list(map(float, start))
        return res

    it = pl.iterate_jacobian(jacobian_at, fit_null, theta_start)
    fit = it["fit"]
    doc = {"format": FORMAT, "kind": "null", "set": set_name, "family": "SLIM",
           "rule": "P2-R9 as made concrete 2026-12-04 (VALIDATION, lane dm)", "theta_names": f.theta_names(),
           "bounds": f.bounds, "theta_start": theta_start, "f3_reference": f.f3_ref, "f3": f.f3.tolist(),
           "jacobian_iteration": {"status": it["status"], "iterations": it.get("iterations"),
                                  "history": it["history"], "message": it.get("message")},
           "files": f.files}
    if it["status"] != "converged":
        doc.update(status="stopped", reason=f"J iteration {it['status']}")
        return dict(doc, provenance=provenance({})), 1
    j_point = fit["jacobian_point"]
    jac, cx = cache[tuple(np.round(np.asarray(j_point, dtype=float), 15))]
    lik = f.likelihood(jac, cx)
    theta = np.asarray(fit["theta"], dtype=float)
    chi2 = lik.chi2(theta, 0.0)
    face = f.on_face(theta)
    gof = f.gof(lik, theta, 0.0)
    dom = epm.domain_status(f.emu.m["coordinates"], f.emu.physical(theta[:f.n_src]))
    p_pbar = gof["datasets"]["pbar/p"]["p"]
    doc.update(
        status="converged" if not face else "data-fit-on-face", face_coordinates=[f.theta_names()[i] for i in face],
        theta=theta.tolist(), physical=f.emu.physical(theta[:f.n_src]), phi_gv=float(theta[f.n_src]),
        rigidity_scale=float(theta[f.nu_index]), chi2=chi2, fit=fit, gof=gof,
        log_det_c=lik.log_det, minus_two_log_likelihood=chi2 + lik.log_det,
        emulator_domain={"status": dom[0], "outside": dom[1]},
        jacobian_point=j_point, jacobian=jac.tolist(), cxs_background_ratio=f.background_ratio(j_point).tolist(),
        covariance_sha256=hashlib.sha256(np.ascontiguousarray(lik.cov).tobytes()).hexdigest(),
        interpretation={"null_pbar_p_gof_p": p_pbar, "label_conditional": bool(p_pbar < GOF_THRESHOLD),
                        "label": (f"conditional on a background model that fails goodness of fit (p = {p_pbar:.2g})"
                                  if p_pbar < GOF_THRESHOLD else None)})
    return dict(doc, provenance=provenance({})), (0 if not face else 1)


def fit_with_restarts(lik, start, bounds, s_fixed=0.0):
    """The null fit with the P2-4 restarts (scan_limits.fit_mass_point)."""
    import scan_limits as sl
    r = sl.fit_mass_point(lambda _m, a: lik.fit(start, attempt=a, bounds=bounds, s_fixed=s_fixed), 0.0)
    if r["status"] != "ok":
        return {"converged": False, "status": r["status"]}
    return dict(r["result"], attempts=r.get("attempts"))


# ------------------------------------------------------------------------------------------------ scan
def rebuild(null_doc: dict) -> tuple[SlimFit, object, np.ndarray, np.ndarray, np.ndarray]:
    f = SlimFit(null_doc["set"])
    if f.files != null_doc["files"]:
        raise FitStop("input files changed since the null record")
    jac = np.asarray(null_doc["jacobian"], dtype=float)
    cx = f.xs_member(null_doc["jacobian_point"])
    lik = f.likelihood(jac, cx)
    h = hashlib.sha256(np.ascontiguousarray(lik.cov).tobytes()).hexdigest()
    if h != null_doc["covariance_sha256"]:
        raise FitStop("the rebuilt covariance differs from the null record's")
    return f, lik, jac, cx, np.asarray(null_doc["theta"], dtype=float)


def run_scan(null_path: Path, which: str, variant: str, masses_opt) -> tuple[dict, int]:
    null_doc = json.loads(null_path.read_text())
    if null_doc.get("status") != "converged":
        raise FitStop(f"null record status {null_doc.get('status')!r}: no scan")
    f, lik0, jac, cx, theta0 = rebuild(null_doc)
    temps, prov = (direct_templates if f.direct else dm_templates)(f.p2, which, variant, f.joint["edges"]["pbar/p"])
    masses = sorted(temps) if not masses_opt else [float(m) for m in masses_opt.split(",")]
    liks = {m: f.likelihood(jac, cx, temps[m]) for m in masses}
    rep = f.driver.mass_scan(lambda m: liks[m], masses, theta0.tolist(), bounds=f.bounds, s_max=S_MAX)
    rows, data_face, outside, limits_at_bound, s_up_problems = [], [], [], [], []
    p_null = null_doc["gof"]["datasets"]["pbar/p"]["p"]
    for pt in rep["points"]:
        m = pt["mass"]
        row = {"mass_gev": m, "status": pt["status"], "attempts": pt.get("attempts")}
        if pt["status"] == "ok":
            res = pt["result"]
            best, null = res["best"], res["null"]
            faces = f.on_face(best["theta"]) + f.on_face(null["theta"])
            if faces:
                data_face.append(m)
            g = f.gof(liks[m], best["theta"], best["s"], temps[m], n_free=8)
            row.update(q0=res["q0"], z_local=math.sqrt(res["q0"]), s_hat=best["s"],
                       sigmav_hat_cm3_s=best["s"] * SIGMAV_REF, s_95=res["s_upper_95"],
                       sigmav_95_cm3_s=res["s_upper_95"] * SIGMAV_REF, chi2_best=best["chi2"], chi2_null=null["chi2"],
                       theta_best=best["theta"], face=bool(faces), gof_best={
                           "pbar/p": g["datasets"]["pbar/p"], "joint": g["joint"], "ranges": g["ranges"]},
                       pbar_p_gof_ok=bool(g["datasets"]["pbar/p"]["p"] >= GOF_THRESHOLD))
            if f.direct:                                  # escalation 100: the domain flags and the s_up point
                up = s_up_profile(liks[m], row, f.bounds) if row["s_95"] is not None else None
                row.update(domain_s_hat=f.domain_flags(best["theta"]), domain_s0=f.domain_flags(null["theta"]),
                           theta_s_up=None if up is None else up["theta"],
                           chi2_s_up=None if up is None else up["chi2"],
                           domain_s_up=None if up is None else f.domain_flags(up["theta"]))
                if row["s_95"] is not None and (up is None or abs(up["chi2"] - best["chi2"] - DCHI2_95) > DCHI2_95_TOL):
                    s_up_problems.append(m)
                row["limit_at_domain_bound"] = bool(row["domain_s_up"] and row["domain_s_up"]["at_domain_bound"])
                if row["limit_at_domain_bound"]:
                    limits_at_bound.append(m)
                if any(d and d["outside_domain"] for d in (row["domain_s_hat"], row["domain_s0"], row["domain_s_up"])):
                    outside.append(m)
        rows.append(row)
    ok = [r for r in rows if r["status"] == "ok"]
    status = "done"
    if rep.get("restart_cap_hit"):
        status = "not-computed"
    if data_face or outside or s_up_problems:
        status = "not-computed"
    best = max(ok, key=lambda r: r["q0"]) if ok else None
    doc = {"format": FORMAT, "kind": "scan", "set": null_doc["set"], "family": "SLIM", "templates": which,
           "variant": variant, "template_provenance": prov, "null_record": str(null_path),
           "null_record_sha256": sha(null_path), "status": status, "data_face_masses": data_face,
           "domain_rule": ("escalation 100: delta_gamma_inj >= 0 bound, not a face (VALIDATION 61b0574de)"
                           if f.direct else None),
           "limit_at_domain_bound_masses": limits_at_bound, "outside_domain_masses": outside,
           "s_up_refit_problem_masses": s_up_problems,
           "restart_cap_hit": rep.get("restart_cap_hit"), "points": rows,
           "best_mass_gev": best["mass_gev"] if best else None, "q0_max": best["q0"] if best else None,
           "z_local_max": best["z_local"] if best else None,
           "trials_set": "global (P2-R8/P2-R9)" if which == "bb-nfw" else "local only (outside the global claim)",
           "interpretation": {
               "null_pbar_p_gof_p": p_null,
               "limits_label": (f"conditional on a background model that fails goodness of fit (p = {p_null:.2g})"
                                if p_null < GOF_THRESHOLD else None),
               "preference_possible": "only with global >= 3 sigma in every surviving combination, the DM fit's "
                                      "pbar/p GOF p >= 0.01, and C_xs included (P2-R9); no global significance here",
           },
           "observed_scan_for_global_toys": {"points": [{"mass": p["mass"], "status": p["status"],
                                                         "result": p.get("result")} for p in rep["points"]],
                                             "restart_cap_hit": rep.get("restart_cap_hit")}}
    if status != "done":
        doc["message"] = ("a data fit on a face of the box, a restart-cap mass, a profiled point outside the declared "
                          "domain or an s_up refit off 2.71: no significance or limits for this template set (P2-R9, "
                          "escalation 100); stop and report")
    return dict(doc, provenance=provenance({})), (0 if status == "done" else 1)


def s_up_profile(lik, row, bounds) -> dict | None:
    """The profile fit at s_up as RouteMLikelihood.upper_limit evaluates it (start theta_best, the row's successful
    attempt, the record's bounds, s_fixed = s_95); None if it does not converge."""
    att = max(0, int(row.get("attempts") or 1) - 1)
    r = lik.fit(row["theta_best"], attempt=att, bounds=bounds, s_fixed=row["s_95"])
    return r if r.get("converged") else None


# ------------------------------------------------------------------------------------------------ he3 check
def run_helium3_check(set_name: str) -> tuple[dict, int]:
    f = SlimFit(set_name)
    camp = SETS[set_name]["f3_campaign"]
    lab = labels(f.p2, camp)
    reruns = {}
    r2 = f.p2 / f"campaigns/{camp}-r2/requests.json"
    if r2.exists():
        reruns = {x: i for i, x in enumerate(json.loads(r2.read_text())["labels"])}
    sig = np.sqrt(np.diag(f.joint["c_data"]))[sum(f.joint["sizes"][:2]):]
    rows, worst = [], {"dev": -1.0}
    pts = [(k, x) for k, x in enumerate(lab) if x == T_CENTRE or x.startswith("SLIM S ") or x.startswith("SLIM SH ")]
    for k, x in pts:
        r = response(f.p2, f"{camp}-r2", reruns[x]) if x in reruns else response(f.p2, camp, k)
        he = predictions(r)["He"]
        v = np.asarray(he["values"], dtype=float)
        f3 = pl.helium3_fraction(r["isotopic_lis"], he["edges"])
        row = {"label": x, "f3_max_rel_diff": float(np.max(np.abs(f3 / f.f3 - 1)))}
        for phi in (0.4, 0.6, 0.9):
            d = np.abs(pl.modulate_helium(he["edges"], v, f.f3, phi) - pl.modulate_helium(he["edges"], v, f3, phi)) / sig
            i = int(d.argmax())
            row[f"phi{phi}"] = {"max_dev_sigma": float(d[i]), "bin": i}
            if d[i] > worst["dev"]:
                worst = {"dev": float(d[i]), "label": x, "phi": phi, "bin": i}
        rows.append(row)
    ok = worst["dev"] <= 0.05
    doc = {"format": FORMAT, "kind": "he3-check", "set": set_name, "rule": "escalation 93 SLIM option (i) with the "
           "2026-12-04 xs2 reference: fixed f3 from the set's 1D T-centre run, <= 0.05 sigma_data at phi 0.4/0.6/0.9 "
           "on the set's source-varied stage-B points", "reference": f.f3_ref, "verdict": "PASS" if ok else "FAIL",
           "points": len(rows), "worst": worst, "rows": rows}
    return dict(doc, provenance=provenance({})), (0 if ok else 1)


# ------------------------------------------------------------------------------------------------ global toys
def _toy_inputs(null_path: Path, scan_path: Path, null_sha=None, scan_sha=None) -> tuple:
    if null_sha is not None and sha(null_path) != null_sha:
        raise ValueError(f"{null_path}: sha256 differs from the pinned {null_sha}")
    if scan_sha is not None and sha(scan_path) != scan_sha:
        raise ValueError(f"{scan_path}: sha256 differs from the pinned {scan_sha}")
    null_doc = json.loads(null_path.read_text())
    scan_doc = json.loads(scan_path.read_text())
    if null_doc.get("kind") != "null" or null_doc.get("status") != "converged":
        raise ValueError(f"null record status {null_doc.get('status')!r}: no toys")
    if null_doc["set"] not in TOY_SEEDS:
        raise ValueError(f"set {null_doc['set']!r} has no global toys (rule: {', '.join(sorted(TOY_SEEDS))})")
    if (scan_doc.get("kind"), scan_doc.get("templates"), scan_doc.get("variant"), scan_doc.get("set")) != \
            ("scan", "bb-nfw", "nominal", null_doc["set"]) or scan_doc.get("null_record_sha256") != sha(null_path):
        raise ValueError("the scan is not this null's bb-nfw nominal scan")
    if scan_doc.get("status") != "done":
        raise ValueError(f"scan status {scan_doc.get('status')!r}: no global toys")
    f, _lik0, jac, cx, theta0 = rebuild(null_doc)
    temps, prov = (direct_templates if f.direct else dm_templates)(f.p2, "bb-nfw", "nominal",
                                                                   f.joint["edges"]["pbar/p"])
    masses = sorted(temps)
    obs = scan_doc["observed_scan_for_global_toys"]
    if [p["mass"] for p in obs["points"]] != masses:
        raise ValueError("the scan's masses are not the bb-nfw grid")
    liks = {m: f.likelihood(jac, cx, temps[m]) for m in masses}
    return f, null_doc, scan_doc, masses, liks, obs, theta0


TOY_INPUTS = "toy-inputs"


def toy_campaign_inputs(cwd) -> tuple[Path, Path, Path, Path]:
    """(campaign, null.json, scan.json, CRFLUX_OUT) of a toy job run inside a campaign's outputs/ tree."""
    here = Path(cwd).resolve()
    for d in (here, *here.parents):
        if d.name == "outputs" and (d.parent / "manifest.json").is_file():
            campaign = d.parent
            break
    else:
        raise ValueError(f"{here}: not inside <campaign>/outputs/ of a campaign with manifest.json")
    if campaign.parent.name != "campaigns" or campaign.parents[1].name != "p2":
        raise ValueError(f"{campaign}: not a P2 campaign folder (<out>/p2/campaigns/<name>)")
    inputs = campaign / TOY_INPUTS
    null_path, scan_path = inputs / "null.json", inputs / "scan.json"
    for q in (null_path, scan_path):
        if not q.is_file():
            raise ValueError(f"{q}: missing")
    return campaign, null_path, scan_path, campaign.parents[2]


def run_toy_block(null_path: Path, null_sha: str, scan_path: Path, scan_sha: str, seed: int, n_planned: int,
                  start: int, stop: int) -> tuple[dict, int]:
    f, null_doc, _scan, masses, liks, obs, theta0 = _toy_inputs(null_path, scan_path, null_sha, scan_sha)
    if seed != TOY_SEEDS[null_doc["set"]] or n_planned != TOY_N:
        raise ValueError(f"seed {seed} / N {n_planned}: the rule fixes {TOY_SEEDS[null_doc['set']]} / {TOY_N}")
    import time
    t0 = time.time()
    blk = f.driver.global_toy_block(lambda m: liks[m], masses, theta0.tolist(), n_planned, obs, seed, start, stop,
                                    bounds=f.bounds)
    if blk.get("status") == "done" and blk["covariance_sha256"] != null_doc["covariance_sha256"]:
        raise FitStop("the toy covariance differs from the null record's")
    doc = dict(blk, format=FORMAT, set=null_doc["set"], family="SLIM", templates="bb-nfw", variant="nominal",
               null_record_sha256=null_sha, scan_record_sha256=scan_sha, wall_s=round(time.time() - t0, 1),
               provenance=provenance({}))
    return doc, (0 if blk.get("status") == "done" else 1)


def run_toy_merge(null_path: Path, scan_path: Path, block_files: list) -> tuple[dict, int]:
    f, null_doc, _scan, masses, _liks, obs, _t = _toy_inputs(null_path, scan_path)
    blocks = []
    for b in block_files:
        d = json.loads(Path(b).read_text())
        d = d.get("output", d) if "toys" not in d else d          # a tool result file keeps the block as output
        if d is None or d.get("null_record_sha256") != sha(null_path) or \
                d.get("scan_record_sha256") != sha(scan_path):
            raise ValueError(f"{b}: not a block of this null and scan")
        blocks.append(d)
    try:
        rep = f.driver.merge_global_toys(blocks, obs)
    except drv.DriverError as exc:
        return {"format": FORMAT, "kind": "global-toys", "set": null_doc["set"], "status": "not-merged",
                "reason": str(exc), "blocks": len(blocks)}, 1
    if rep["covariance_sha256"] != null_doc["covariance_sha256"] or rep["seed"] != TOY_SEEDS[null_doc["set"]] or \
            rep["n_planned"] != TOY_N:
        raise FitStop("merged toys: covariance, seed or N differ from the null record and the rule")
    doc = dict(rep, format=FORMAT, kind="global-toys", set=null_doc["set"], family="SLIM", templates="bb-nfw",
               variant="nominal", null_record_sha256=sha(null_path), scan_record_sha256=sha(scan_path),
               block_files={str(b): sha(b) for b in block_files}, provenance=provenance({}))
    return doc, 0


# ------------------------------------------------------------------------------------------- anchored global toys
# Escalation 102 (VALIDATION, lane dm 829ba642d): the global toys use the same source model as the observed statistic.
ANCHORED_MANIFEST_FORMAT = "p2-anchored-toy-inputs/1"
ANCHOR_REL_TOL = 1e-6                                       # the anchor rule's coverage tolerance (b9a342cca)


def anchored_campaign_inputs(cwd) -> tuple[Path, Path]:
    """(<campaign>/toy-inputs, CRFLUX_OUT) of an anchored toy job run inside a campaign's outputs/ tree."""
    here = Path(cwd).resolve()
    for d in (here, *here.parents):
        if d.name == "outputs" and (d.parent / "manifest.json").is_file():
            campaign = d.parent
            break
    else:
        raise ValueError(f"{here}: not inside <campaign>/outputs/ of a campaign with manifest.json")
    if campaign.parent.name != "campaigns" or campaign.parents[1].name != "p2":
        raise ValueError(f"{campaign}: not a P2 campaign folder (<out>/p2/campaigns/<name>)")
    return campaign / TOY_INPUTS, campaign.parents[2]


def _likelihood_with(f: SlimFit, emu, jac, cx, e):
    """The set's likelihood (the null's C, J, C_xs member and nu row) with the source model emu (base or anchor)."""
    def forward(theta, s):
        th = np.asarray(theta, dtype=float)
        return f.model.predict(emu.lis(th[:f.n_src]), th[f.n_src:], e, s)
    return f.driver.likelihood(f.joint["y"], f.joint["c_data"], jac, forward, extra_covariance=cx,
                               constraints=f.constraints)


def anchored_toy_inputs(inputs: Path, manifest_sha: str) -> dict:
    """Read and check the anchored toy inputs. <inputs>/manifest.json (sha256-pinned) lists every other file of
    <inputs> with its sha256: null.json, final.json (bigdm_anchor 'final' record: the observed statistic),
    checkjudge.json (the anchor check judgement: r_acc_a), and per anchor a<k> linear-<set>-a<k>.json (its model) and
    profiles-<set>-a<k>.json (its A1 (a) scope: the hypotheses profiled under it)."""
    inputs = Path(inputs)
    mpath = inputs / "manifest.json"
    if not mpath.is_file():
        raise ValueError(f"{mpath}: missing")
    if sha(mpath) != manifest_sha:
        raise ValueError(f"{mpath}: sha256 differs from the pinned {manifest_sha}")
    man = json.loads(mpath.read_text())
    if man.get("format") != ANCHORED_MANIFEST_FORMAT:
        raise ValueError(f"manifest format {man.get('format')!r}")
    files = man["files"]
    present = sorted(p.name for p in inputs.iterdir() if p.name != "manifest.json")
    if present != sorted(files):
        raise ValueError(f"toy-inputs holds {present}, the manifest lists {sorted(files)}")
    for name, h in files.items():
        if sha(inputs / name) != h:
            raise ValueError(f"{inputs / name}: sha256 differs from the manifest")

    def load(n):
        return json.loads((inputs / n).read_text())
    null_doc, fin, cja = load("null.json"), load("final.json"), load("checkjudge.json")
    set_name = null_doc.get("set")
    if null_doc.get("kind") != "null" or null_doc.get("status") != "converged":
        raise ValueError(f"null record status {null_doc.get('status')!r}: no toys")
    if set_name not in TOY_SEEDS or "linear_model" not in SETS.get(set_name, {}):
        raise ValueError(f"set {set_name!r}: anchored toys are for the direct-run sets only")
    nsha = files["null.json"]
    if fin.get("format") != "p2-anchor-final/1" or fin.get("set") != set_name or fin.get("null_record_sha256") != nsha:
        raise ValueError("final.json is not this null's anchored final record")
    if cja.get("format") != "p2-anchor-checkjudge/1" or cja.get("null_record_sha256") != nsha or cja.get("problems") \
            or str(cja.get("verdict", "")).startswith("STOP"):
        raise ValueError(f"checkjudge.json: not a clean judgement of this null ({cja.get('verdict')!r})")
    if fin.get("checkjudge_anchor_sha256") != files["checkjudge.json"]:
        raise ValueError("final.json was not made with this checkjudge.json")
    if not fin.get("global_significance_possible"):
        raise ValueError("final.json: not every bb-nfw nominal s_hat point is covered: no global significance "
                         "(anchor rule item 6)")
    racc = {a: float(v) for a, v in cja["r_acc"].items() if v is not None}
    if {a: float(v) for a, v in fin["r_acc_anchors"].items()} != racc:
        raise ValueError("final.json and checkjudge.json differ in r_acc")
    f, _lik0, jac, cx, theta0 = rebuild(null_doc)
    anchors, scope_rows = {}, {}
    for name in sorted(files):
        if name.startswith(f"linear-{set_name}-a"):
            a = name[len(f"linear-{set_name}-"):-len(".json")]
            rec = load(name)
            if rec.get("anchor", {}).get("name") != a:
                raise ValueError(f"{name}: anchor name")
            for k in ("transport_jacobian", "cxs_background_ratio", "source_whitening", "fit_side0", "edges"):
                if rec[k] != f.linear[k]:
                    raise ValueError(f"{name}: {k} differs from the base record")
            anchors[a] = LinearBackground(rec)
        elif name.startswith(f"profiles-{set_name}-a"):
            a = name[len(f"profiles-{set_name}-"):-len(".json")]
            d = load(name)
            if d.get("format") != "p2-anchor-profiles/1" or d.get("anchor") != a or d.get("null_record_sha256") != nsha:
                raise ValueError(f"{name}: not this null's profiles of {a}")
            if fin["profiles"].get(a, {}).get("sha256") != files[name]:
                raise ValueError(f"{name}: not the profiles final.json used")
            scope_rows[a] = {float(r["mass_gev"]) for r in d["rows"]
                             if r["templates"] == "bb-nfw" and r["variant"] == "nominal"}
    if sorted(anchors) != sorted(scope_rows) or sorted(fin["profiles"]) != sorted(anchors):
        raise ValueError(f"anchors: linear {sorted(anchors)}, profiles {sorted(scope_rows)}, "
                         f"final {sorted(fin['profiles'])}")
    temps, _prov = direct_templates(f.p2, "bb-nfw", "nominal", f.joint["edges"]["pbar/p"])
    masses = sorted(temps)
    rows = observed_bbnfw_rows(fin["sets"]["bb-nfw|nominal"]["rows"], masses)
    observed = {"points": [{"mass": m, "result": {"q0": float(r["q0"]), "best": {"theta": r["theta_best"]},
                                                  "null": {"theta": null_doc["theta"]}}}
                           for m, r in zip(masses, rows)]}
    usable = {a for a in anchors if a in racc}
    scope = {m: sorted(a for a in usable if m in scope_rows[a]) for m in masses}
    base = {m: _likelihood_with(f, f.emu, jac, cx, temps[m]) for m in masses}
    alik = {(a, m): _likelihood_with(f, anchors[a], jac, cx, temps[m]) for m in masses for a in scope[m]}
    return {"f": f, "null_doc": null_doc, "theta0": theta0, "masses": masses, "base": base, "alik": alik,
            "anchors": anchors, "racc": racc, "r_acc_0": float(fin["r_acc_0"]), "scope": scope,
            "observed": observed, "manifest_sha256": manifest_sha, "files": files, "set": set_name}


def observed_bbnfw_rows(rows, masses):
    """The observed statistic's rows of final.json (bb-nfw nominal): the mass grid, each row with its s_hat point
    covered, i.e. carrying q0 and theta_best. Anchor rule item 6 as corrected by escalation 104 (VALIDATION 709e145fb,
    bigdm_anchor 19a3bf3a): s_up coverage is not needed, so a row whose limit is 'not computed' still counts."""
    if [float(r["mass_gev"]) for r in rows] != list(masses):
        raise ValueError("final.json's bb-nfw nominal rows are not the mass grid")
    missing = [float(r["mass_gev"]) for r in rows if "q0" not in r or "theta_best" not in r]
    if missing:
        raise ValueError(f"final.json: bb-nfw nominal s_hat not covered at {missing}: no global significance")
    return rows


def anchored_face_bounds(bounds, slot):
    """Escalation 105 (VALIDATION 709701d8d): the bounds the anchored toys' face test is built from: the fit bounds
    with slot `slot`'s (delta_gamma_inj's) lower bound replaced by None. For the face test only, never for a fit."""
    if bounds is None or slot is None:
        return bounds
    out = [tuple(b) for b in bounds]
    out[slot] = (None, out[slot][1])
    return out


def _domain_slot(f):
    """theta_S index of delta_gamma_inj in a direct-run fit (escalation 100/105), else None."""
    return getattr(f, "domain_index", {}).get("delta_gamma_inj")


def _at_domain_bound(theta, slot) -> bool:
    lo = DOMAIN_BOUNDS["delta_gamma_inj"][0]
    return slot is not None and float(theta[slot]) - lo <= DOMAIN_AT_BOUND_TOL


def _anchored_prepare(inp, seed: int, n_planned: int) -> dict:
    """P2FitDriver._global_prepare for the anchored toys under escalation 105: the same steps (observed grid, the
    background-only fit to the data with the fit bounds f.bounds, mu0, the shared-likelihood check), but the face test
    is built from anchored_face_bounds(f.bounds, delta_gamma_inj slot), so a data fit at delta_gamma_inj = 0 does not
    block the toys (it is reported in data_domain_bound_masses / null_at_domain_bound); a data fit on a phi/nu face
    still does (status not-computed, reason data-fit-on-face)."""
    import scan_limits as sl
    f, masses, observed = inp["f"], list(inp["masses"]), inp["observed"]
    d = f.driver
    slot = _domain_slot(f)
    if [p["mass"] for p in observed.get("points", [])] != masses:
        raise drv.DriverError("the observed scan's masses are not the grid")
    base = {"masses": masses, "seed": seed, "n_planned": n_planned, "rule": "P2-R8 (face clause: P2-R9)",
            "face_rule_escalation_105": "delta_gamma_inj domain bound is not a face (VALIDATION 709701d8d)"}
    on_face = drv._face_test(anchored_face_bounds(f.bounds, slot))
    q_obs = [float(p["result"]["q0"]) for p in observed["points"]]
    liks = [inp["base"][m] for m in masses]
    ref = liks[0]
    null = sl.fit_mass_point(lambda _m, a: ref.fit(inp["theta0"].tolist(), attempt=a, bounds=f.bounds, s_fixed=0.0),
                             masses[0])
    if null["status"] != "ok":
        raise sl.FitFailed("the background-only fit to the data did not converge: no toys")
    theta_null = null["result"]["theta"]
    pts = observed["points"]
    data_face = [m for m, p in zip(masses, pts)
                 if on_face(p["result"]["best"]["theta"]) or on_face(p["result"]["null"]["theta"])]
    dom = dict(null_at_domain_bound=_at_domain_bound(theta_null, slot),
               data_domain_bound_masses=[m for m, p in zip(masses, pts)
                                         if _at_domain_bound(p["result"]["best"]["theta"], slot)
                                         or _at_domain_bound(p["result"]["null"]["theta"], slot)])
    if on_face(theta_null) or data_face:
        rep = dict(base, status="not-computed", reason="data-fit-on-face", data_face_masses=data_face,
                   null_on_face=on_face(theta_null), **dom,
                   message="a fit to the data lies on a phi/nu face of the box: no global significance for this set "
                           "(rules P2-R9, escalation 105)")
        d.reports.append({"step": "global-toys", "status": "not-computed"})
        return {"report": rep}
    mu0 = ref.predict(theta_null, 0.0)
    for m, lik in zip(masses[1:], liks[1:]):
        if not (np.array_equal(lik.y, ref.y) and np.allclose(lik.cov, ref.cov, rtol=1e-12, atol=0.0)
                and lik.constraints == ref.constraints
                and np.allclose(lik.predict(theta_null, 0.0), mu0, rtol=1e-12, atol=0.0)):
            raise drv.DriverError(f"mass {m}: the likelihoods of the grid must share the data, the covariance and "
                                  "the s = 0 prediction (rule P2-R8)")
    return {"base": dict(base, **dom), "masses": masses, "liks": liks, "ref": ref, "theta_null": theta_null,
            "mu0": mu0, "on_face": on_face, "q_obs": q_obs, "t_obs": max(q_obs), "domain_slot": slot}


def _anchored_toy_stat(inp, ctx, draw, aux_i, bounds):
    """One toy under escalation 102. The s = 0 fit uses the base model (as the observed q0's null record); each mass's
    s_hat fit uses the nearest anchor of its A1 scope whose r_acc_a covers the fitted point, else the base model inside
    r_acc_0. A hypothesis (or the s = 0 fit) that neither covers keeps its base-model statistic and counts as a face
    fit (n_face, P2-R8/R9 S1). ctx["on_face"] skips the delta_gamma_inj slot (escalation 105); the s = 0 fit and each
    mass's chosen s_hat fit with delta_gamma_inj <= 1e-6 (slot ctx["domain_slot"]) are counted in n_domain_bound.
    Returns (t_glob, best mass, face, n_uncovered, n_anchor_used, n_domain_bound), None if a fit failed."""
    import scan_limits as sl
    f, masses, on_face = inp["f"], inp["masses"], ctx["on_face"]
    yt = ctx["mu0"] + ctx["ref"].chol @ draw

    def wd(lk):
        return lk.with_data(yt) if aux_i is None else lk.with_data(yt, aux_i)
    tol = 1 + ANCHOR_REL_TOL
    slot = ctx.get("domain_slot")
    n0 = wd(inp["base"][masses[0]])
    n = sl.fit_mass_point(lambda _m, a: n0.fit(ctx["theta_null"], attempt=a, bounds=bounds, s_fixed=0.0), masses[0])
    if n["status"] != "ok":
        return None
    th_n = n["result"]["theta"]
    uncovered = int(f.emu.zs_distance(np.asarray(th_n, dtype=float)[:f.n_src]) > inp["r_acc_0"] * tol)
    face = on_face(th_n) or bool(uncovered)
    n_dom = int(_at_domain_bound(th_n, slot))
    chi2_null, start = n["result"]["chi2"], th_n
    qs, n_anchor = [], 0
    for m in masses:
        cands = []
        for a in inp["scope"][m]:
            t = wd(inp["alik"][(a, m)])
            b = sl.fit_mass_point(lambda _m, at, t=t: t.fit(start, attempt=at, bounds=bounds), m)
            if b["status"] != "ok":
                return None
            d = inp["anchors"][a].zs_distance(np.asarray(b["result"]["theta"], dtype=float)[:f.n_src])
            if d <= inp["racc"][a] * tol:
                cands.append((d, a, b["result"]))
        if cands:
            best = min(cands, key=lambda c: (c[0], c[1]))[2]
            n_anchor += 1
        else:
            t = wd(inp["base"][m])
            b = sl.fit_mass_point(lambda _m, at, t=t: t.fit(start, attempt=at, bounds=bounds), m)
            if b["status"] != "ok":
                return None
            best = b["result"]
            if f.emu.zs_distance(np.asarray(best["theta"], dtype=float)[:f.n_src]) > inp["r_acc_0"] * tol:
                uncovered += 1
                face = True
        face = face or on_face(best["theta"])
        n_dom += int(_at_domain_bound(best["theta"], slot))
        qs.append(max(0.0, chi2_null - best["chi2"]))
    k = int(np.argmax(qs))
    return qs[k], masses[k], bool(face), uncovered, n_anchor, n_dom


def run_anchored_toy_block(inputs: Path, manifest_sha: str, seed: int, n_planned: int, start: int,
                           stop: int) -> tuple[dict, int]:
    import time
    import scan_limits as sl
    t_start = time.time()
    inp = anchored_toy_inputs(inputs, manifest_sha)
    f, null_doc = inp["f"], inp["null_doc"]
    if seed != TOY_SEEDS[inp["set"]] or n_planned != TOY_N:
        raise ValueError(f"seed {seed} / N {n_planned}: the rule fixes {TOY_SEEDS[inp['set']]} / {TOY_N}")
    if not (0 <= start < stop <= n_planned):
        raise ValueError(f"toy block [{start}, {stop}) is not inside [0, {n_planned})")
    d = f.driver
    ctx = _anchored_prepare(inp, seed, n_planned)
    common = dict(format=FORMAT, set=inp["set"], family="SLIM", templates="bb-nfw", variant="nominal",
                  anchored=True, rule="escalation 102 (829ba642d); P2-R8; anchor rule b9a342cca / 18f749ea8, A1; "
                                      "escalation 105 face test (709701d8d)",
                  manifest_sha256=manifest_sha, null_record_sha256=inp["files"]["null.json"],
                  final_record_sha256=inp["files"]["final.json"],
                  r_acc={"a0": inp["r_acc_0"], **inp["racc"]}, scope={str(m): v for m, v in inp["scope"].items()},
                  provenance=provenance({}))
    if "report" in ctx:
        return dict(ctx["report"], kind="global-toy-block", start=start, stop=stop, **common), 1
    draws, aux = d._global_draws(ctx, n_planned, seed)
    toys = []
    for i in range(start, stop):
        try:
            r = _anchored_toy_stat(inp, ctx, draws[i], aux[i], f.bounds)
        except sl.ConfigurationError:
            raise
        except (sl.FitFailed, ArithmeticError, ValueError):
            r = None
        if r is None or not math.isfinite(r[0]):
            toys.append({"i": i, "t_glob": None, "best_mass": None, "face": None})
        else:
            toys.append({"i": i, "t_glob": float(r[0]), "best_mass": r[1], "face": r[2], "n_uncovered": r[3],
                         "n_anchor_used": r[4], "n_domain_bound": r[5]})

    def digest(a):
        return hashlib.sha256(np.ascontiguousarray(np.asarray(a, dtype=float)).tobytes()).hexdigest()
    cov_sha = digest(ctx["ref"].cov)
    if cov_sha != null_doc["covariance_sha256"]:
        raise FitStop("the toy covariance differs from the null record's")
    doc = dict(ctx["base"], kind="global-toy-block", status="done", start=start, stop=stop,
               theta_null=[float(x) for x in ctx["theta_null"]], mu0_sha256=digest(ctx["mu0"]),
               covariance_sha256=cov_sha, q0_observed=ctx["q_obs"], toys=toys,
               wall_s=round(time.time() - t_start, 1), **common)
    return doc, 0


def run_anchored_toy_merge(inputs: Path, manifest_sha: str, block_files: list) -> tuple[dict, int]:
    inp = anchored_toy_inputs(inputs, manifest_sha)
    blocks = []
    for b in block_files:
        d = json.loads(Path(b).read_text())
        d = d.get("output", d) if "toys" not in d else d          # a tool result file keeps the block as output
        if d is None or not d.get("anchored") or d.get("manifest_sha256") != manifest_sha:
            raise ValueError(f"{b}: not an anchored block of this manifest")
        blocks.append(d)
    try:
        rep = inp["f"].driver.merge_global_toys(blocks, inp["observed"])
    except drv.DriverError as exc:
        return {"format": FORMAT, "kind": "global-toys", "set": inp["set"], "anchored": True, "status": "not-merged",
                "reason": str(exc), "blocks": len(blocks)}, 1
    if rep["covariance_sha256"] != inp["null_doc"]["covariance_sha256"] or rep["seed"] != TOY_SEEDS[inp["set"]] or \
            rep["n_planned"] != TOY_N:
        raise FitStop("merged toys: covariance, seed or N differ from the null record and the rule")
    run = [t for b in blocks for t in b["toys"] if t["t_glob"] is not None]
    n_hyp = len(inp["masses"]) * len(run)
    n_unc = sum(t["n_uncovered"] for t in run)
    if any("n_domain_bound" not in t for t in run):
        raise ValueError("a block predates escalation 105 (no n_domain_bound): rerun it with the current code")
    doc = dict(rep, format=FORMAT, kind="global-toys", set=inp["set"], family="SLIM", templates="bb-nfw",
               variant="nominal", anchored=True, manifest_sha256=manifest_sha,
               null_record_sha256=inp["files"]["null.json"], final_record_sha256=inp["files"]["final.json"],
               uncovered_toy_hypotheses=n_unc, uncovered_fraction=(n_unc / n_hyp) if n_hyp else None,
               anchor_used_fraction=(sum(t["n_anchor_used"] for t in run) / n_hyp) if n_hyp else None,
               n_domain_bound_toys=sum(1 for t in run if t["n_domain_bound"] > 0),
               n_domain_bound_fits=sum(t["n_domain_bound"] for t in run),
               domain_bound_rule="escalation 105 (VALIDATION 709701d8d): toy fits at delta_gamma_inj <= 1e-6 are kept, "
                                 "not in n_face; uncovered toy hypotheses stay in n_face (escalation 102)",
               block_files={str(b): sha(b) for b in block_files}, provenance=provenance({}))
    return doc, 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("null")
    a.add_argument("--set", choices=sorted(SETS), required=True)
    a.add_argument("--out", required=True)
    b = sub.add_parser("scan")
    b.add_argument("--null", required=True)
    b.add_argument("--templates", required=True)
    b.add_argument("--variant", default="nominal", choices=("nominal", "ratio-scaled"))
    b.add_argument("--masses")
    b.add_argument("--out", required=True)
    c = sub.add_parser("he3-check")
    c.add_argument("--set", choices=sorted(SETS), required=True)
    c.add_argument("--out", required=True)
    t = sub.add_parser("toys")
    for k in ("--null-sha256", "--scan-sha256"):
        t.add_argument(k, required=True)
    t.add_argument("--null")
    t.add_argument("--scan")
    t.add_argument("--from-campaign", action="store_true")
    for k in ("--seed", "--n-planned", "--start", "--stop"):
        t.add_argument(k, type=int, required=True)
    t.add_argument("--crflux-out")
    t.add_argument("--block-out")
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
    g = sub.add_parser("toys-merge")
    g.add_argument("--null", required=True)
    g.add_argument("--scan", required=True)
    g.add_argument("--blocks", nargs="+", required=True)
    g.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    if getattr(args, "crflux_out", None):
        os.environ["CRFLUX_OUT"] = args.crflux_out
    if args.cmd == "anchored-toys":
        try:
            if args.from_campaign:
                if args.inputs:
                    raise ValueError("--from-campaign reads <campaign>/toy-inputs and writes stdout only: "
                                     "--inputs is refused")
                inputs, out_root = anchored_campaign_inputs(Path.cwd())
                os.environ["CRFLUX_OUT"] = str(out_root)
            elif args.inputs:
                inputs = Path(args.inputs)
            else:
                raise ValueError("anchored-toys needs --inputs DIR or --from-campaign")
            doc, code = run_anchored_toy_block(inputs, args.manifest_sha256, args.seed, args.n_planned, args.start,
                                               args.stop)
        except FitStop as exc:
            print(json.dumps({"status": "stopped", "reason": str(exc)}))
            return 1
        except (OSError, KeyError, ValueError) as exc:
            print(json.dumps({"status": "failed", "error": f"{type(exc).__name__}: {exc}"}))
            return 2
        print(json.dumps(doc))
        return code
    if args.cmd == "toys":
        try:
            if args.from_campaign:
                if args.null or args.scan or args.crflux_out or args.block_out:
                    raise ValueError("--from-campaign reads <campaign>/toy-inputs and writes stdout only: "
                                     "--null, --scan, --crflux-out and --block-out are refused")
                _camp, null_p, scan_p, out_root = toy_campaign_inputs(Path.cwd())
                os.environ["CRFLUX_OUT"] = str(out_root)
            elif args.null and args.scan:
                null_p, scan_p = Path(args.null), Path(args.scan)
            else:
                raise ValueError("toys needs --null and --scan, or --from-campaign")
            doc, code = run_toy_block(null_p, args.null_sha256, scan_p, args.scan_sha256, args.seed,
                                      args.n_planned, args.start, args.stop)
        except FitStop as exc:
            print(json.dumps({"status": "stopped", "reason": str(exc)}))
            return 1
        except (OSError, KeyError, ValueError) as exc:
            print(json.dumps({"status": "failed", "error": f"{type(exc).__name__}: {exc}"}))
            return 2
        text = json.dumps(doc)
        if args.block_out:
            Path(args.block_out).write_text(text + "\n")
        print(text)
        return code
    try:
        if args.cmd == "null":
            doc, code = run_null(args.set)
        elif args.cmd == "anchored-toys-merge":
            doc, code = run_anchored_toy_merge(Path(args.inputs), args.manifest_sha256, args.blocks)
        elif args.cmd == "toys-merge":
            doc, code = run_toy_merge(Path(args.null), Path(args.scan), args.blocks)
        elif args.cmd == "scan":
            doc, code = run_scan(Path(args.null), args.templates, args.variant, args.masses)
        else:
            doc, code = run_helium3_check(args.set)
    except FitStop as exc:
        print(json.dumps({"status": "stopped", "reason": str(exc)}))
        return 1
    except (OSError, KeyError, ValueError) as exc:
        print(json.dumps({"status": "failed", "error": f"{type(exc).__name__}: {exc}"}))
        return 2
    Path(args.out).write_text(json.dumps(doc, indent=1) + "\n")
    summary = {k: doc.get(k) for k in ("kind", "set", "status", "verdict", "chi2", "minus_two_log_likelihood",
                                       "best_mass_gev", "z_local_max", "worst", "n_run", "n_failed", "n_face",
                                       "p_global", "z_global", "method") if k in doc}
    if doc.get("kind") == "null":
        summary["gof"] = {k: (round(v["chi2"], 2), v["n"], v["p"]) for k, v in
                          list(doc["gof"]["datasets"].items()) + list(doc["gof"]["ranges"].items())} \
            if "gof" in doc else None
        summary["joint"] = doc.get("gof", {}).get("joint")
    summary["out_sha256"] = sha(args.out)
    print(json.dumps(summary))
    return code


if __name__ == "__main__":
    sys.exit(main())

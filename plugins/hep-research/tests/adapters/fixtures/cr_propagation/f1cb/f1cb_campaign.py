#!/usr/bin/env python3
"""cr-flux-fits F1Cb: the chi^2 gap of BIG with the C and O source abundances normalised to AMS-02 (plan r15 card
F1C step 6, criterion F1C-7; rule F1Cb-R1 in VALIDATION.md CRFLUX-F1CB).

Like F1C's driver (../f1c/f1c_campaign.py) it runs on the login node and never starts USINE: provider points are
evaluated only by batch campaigns of tools/crflux_job.py provider-batch on compute nodes. Everything it writes goes to
--work ($CRFLUX_OUT/f1cb) or to the fixture named by --out, never elsewhere in the repository.

  rows [--phi-gv PHI]               the AMS-02 normalisation rows of C and O (below) and the sources.abundances text
                                    of the AMS arm, as JSON on stdout
  identity-record --f1c-configs DIR --out FILE
                                    the translator identity fixture: for every merged F1C configuration under DIR
                                    (usine-0.5.0 and usine-0.6.0-raised), the transport, the start point, the B/C bin
                                    edges, the sha256 of the translation and of every rendered run file, and the
                                    point hash at provider usine 0.6.0, written with the translator as merged
                                    (before F1Cb's change); tests/adapters/test_cr_propagation.py F1CbNormalisationRows checks
                                    the current translator against it
  configs --work W --f1c-work F     F1Cb-R1's two configurations under W/configs/: BIG-baseline (F1C's
                                    usine-0.6.0-raised/BIG-whitened with the provider version of adapter.json and the
                                    start at F1C's final BIG point, record/r16-BIG-6) and BIG-amsco (the same with the
                                    AMS-02 C and O normalisation of `rows`), and BIG-amsco-phi (the rows' phi raised
                                    by 0.1 GV, F1Cb-R1 (d) S2)
  stage --work W --f1c-work F --stage S1|S2|S3|S4 --registry R [--cache C] [--exclude REQUESTS.json]
                                    F1Cb-R1 (d): the stage's points (S3 and S4 from the previous analysis) through
                                    propagation_fit's own objective in record mode (no USINE run): values from the cache
                                    C (default W/cache), missing points written as W/stages/<stage>/missing.json and
                                    the provider-batch list W/stages/<stage>/requests.json; values to
                                    W/stages/<stage>/values.json (exit 3 while any point is missing)
  analyse --work W --stage S2|S3|S4 F1Cb-R1 (d)/(e) at the stage's centre: baseline check (S2), gradient, stencil
                                    diagonal, EDM, the clipped Newton step, Delta(-2 ln L), Delta delta_below and
                                    Delta delta with their uncertainties, the phi sensitivity (S2); writes
                                    W/stages/<stage>/analysis.json with the next stage or 'done'
  normlog --campaign DIR [...] --config C --out FILE
                                    F1Cb-R1 (e): USINE's final source-normalisation error and warning per kept run,
                                    per arm, and the bound of its effect on -2 ln L
  merge-cache --campaign DIR --into C
                                    a campaign's per-chunk provider caches into C (as f1c_campaign.py merge-cache)

Normalisation rows (F1Cb-R1 (a)). Sources: H1's records profiles/experiments/ams-02/datasets/carbon-flux-2023.json
and oxygen-flux-2023.json (AMS-02, PRL 130, 211002 (2023), Supplemental Tables VII and VIII; 2011-05-19 to
2021-05-06; bin-averaged fluxes in m^-2 sr^-1 s^-1 GV^-1 against rigidity). The normalisation is fixed at the energy of
BIG's HEAO-3 point, E_k/n = 10.6 GeV/n, converted to rigidity per element for its dominant isotope (12C, 16O; |Z| and A
from the isotope, nuclear mass from core/constants, AME2020 x m_u c^2 - Z m_e c^2) by the shared kinematics module
core/kinematics/relativistic.py (plan rule P19): R0 = 22.99 GV for both. USINE compares an element's model flux with
the row at the row's own rigidity (src/TUModelBase.cc CalculateScaleFactor: element flux on USINE's rigidity grid,
force-field modulated with the row's phi, interpolated log-log), so no unit conversion of the flux is needed: AMS-02's
flux per GV is USINE's flux per GV on an 'R' axis row. The flux at R0 is the log-log interpolation between the two
bins whose representative rigidities bracket R0, each bin's representative rigidity being the Lafferty-Wyatt point of
a spectrum proportional to R^-2.7 (the AMS convention for plotting, ams02:C79; P19 keeps it out of fits, and here it
is a normalisation point, not a fit); `rows` also prints the value for the local index of the two bins themselves as
the size of that choice. Statistical and total systematic errors are interpolated the same way (USINE does not use
them for the normalisation). phi of the rows: F1C's final BIG phi_2011_2016_gv (0.7656634 GV), held fixed (F1Cb-R1:
no force-field value of the 2011-2021 period is in the ledger; its effect is measured by F1Cb-R1's sensitivity run).
N stays on HEAO-3 at 10.6 GeV/n (escalation 52), as do F to Fe; H and He stay on PAMELA at 20 GeV/n.
Exit 0 ok, 1 a refused input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[4]
sys.dont_write_bytecode = True
for p in (str(PLUGIN), str(PLUGIN / "adapters" / "cr-propagation" / "assets")):
    if p not in sys.path:
        sys.path.insert(0, p)

DATASETS = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets"
RECORDS = {"C": ("carbon-flux-2023.json", 6, 12), "O": ("oxygen-flux-2023.json", 8, 16)}   # element: (file, Z, A)
NORM_EKN_GEV = 10.6          # BIG's HEAO-3 point (F1C's sources.abundances HEAO@10.6)
LAFFERTY_WYATT_INDEX = 2.7               # Lafferty-Wyatt representative rigidity for R^-2.7 (ams02:C79)
EXPERIMENT = "F1CbAMS02"     # the rows' experiment name: no other group's experiment is a substring of it
BASELINE_PHI_GV = 0.7656634032706462   # F1C record/r16-BIG-6 phi_2011_2016_gv
F1C_ABUNDANCES = ("data-normalised usine:crdata_crdb20170523.dat H,He:PAMELA@20;C,N,O,F,Ne,Na,Mg,Al,Si,P,S,Cl,Ar,K,"
                  "Ca,Sc,Ti,V,Cr,Mn,Fe:HEAO@10.6 pure:13C,15N,17O,18O")
HEAO_AFTER = "N,F,Ne,Na,Mg,Al,Si,P,S,Cl,Ar,K,Ca,Sc,Ti,V,Cr,Mn,Fe"
IDENTITY_CONFIGS = ("usine-0.5.0/BIG-whitened.json", "usine-0.5.0/SLIM-whitened.json",
                    "usine-0.5.0/QUAINT-Vc0-whitened.json", "usine-0.5.0/BIG-Vc0-whitened.json",
                    "usine-0.6.0-raised/BIG-whitened.json", "usine-0.6.0-raised/SLIM-whitened.json",
                    "usine-0.6.0-raised/QUAINT-Vc0-whitened.json", "usine-0.6.0-raised/SLIM-check.json",
                    "usine-0.6.0-raised/QUAINT-Vc0-check.json")


def norm_rigidity(z: int, a: int) -> float:
    from core import constants
    from core.kinematics.relativistic import Species, convert
    sp = Species(Z=z, A=a, mass=constants.nuclear_mass_gev(z, a))
    return convert(NORM_EKN_GEV, "kinetic_energy_per_nucleon", "rigidity", sp, unit="GeV/n")


def lafferty_wyatt(lo: float, hi: float, gamma: float) -> float:
    """R~ with F(R~) = bin average of F proportional to R^-gamma over [lo, hi]."""
    avg = (hi ** (1.0 - gamma) - lo ** (1.0 - gamma)) / ((1.0 - gamma) * (hi - lo))
    return avg ** (-1.0 / gamma)


def _loglog(x, x1, x2, y1, y2):
    return math.exp(math.log(y1) + (math.log(y2) - math.log(y1)) * (math.log(x) - math.log(x1))
                    / (math.log(x2) - math.log(x1)))


def element_row(element: str, phi_gv: float) -> dict:
    fname, z, a = RECORDS[element]
    doc = json.loads((DATASETS / fname).read_text(encoding="utf-8"))
    ext = doc["extension"]
    table = ext["data"]
    if table["unit"] != "m^-2 sr^-1 s^-1 GV^-1" or ext["observable"]["variables"][0]["name"] != "rigidity":
        raise ValueError(f"{fname}: expected a flux per GV against rigidity")
    edges, vals = table["edges"], table["values"]
    stat = next(u["values"] for u in table["uncertainties"] if u["kind"] == "statistical")
    syst = ext["ams02:systematic_total"]["values"]
    r0 = norm_rigidity(z, a)
    rt = [lafferty_wyatt(lo, hi, LAFFERTY_WYATT_INDEX) for lo, hi in zip(edges[:-1], edges[1:])]
    k = next(i for i in range(len(rt) - 1) if rt[i] <= r0 < rt[i + 1])
    value = _loglog(r0, rt[k], rt[k + 1], vals[k], vals[k + 1])
    rel_stat = _loglog(r0, rt[k], rt[k + 1], stat[k] / vals[k], stat[k + 1] / vals[k + 1])
    rel_syst = _loglog(r0, rt[k], rt[k + 1], syst[k] / vals[k], syst[k + 1] / vals[k + 1])
    # the size of the representative-rigidity choice: the two bins' own local index instead of 2.7
    g_loc = -math.log(vals[k + 1] / vals[k]) / math.log(math.sqrt(edges[k + 1] * edges[k + 2])
                                                        / math.sqrt(edges[k] * edges[k + 1]))
    rt_loc = [lafferty_wyatt(edges[i], edges[i + 1], g_loc) for i in (k, k + 1)]
    value_loc = _loglog(r0, rt_loc[0], rt_loc[1], vals[k], vals[k + 1])
    t = ext["ams02:transcription"]
    return {"element": element, "experiment": EXPERIMENT, "axis": "R", "rigidity_gv": r0,
            "bin_low_gv": edges[k], "bin_high_gv": edges[k + 2], "flux": value, "err_stat": rel_stat * value,
            "err_syst": rel_syst * value, "phi_gv": phi_gv,
            "start": ext["period"]["start"].replace("-", "/"), "stop": ext["period"]["end"].replace("-", "/"),
            "derivation": {"record": f"profiles/experiments/ams-02/datasets/{fname}", "source_url": t["source_url"],
                           "source_sha256": t["sha256"], "bins": [[edges[k], edges[k + 1]], [edges[k + 1], edges[k + 2]]],
                           "bin_values": [vals[k], vals[k + 1]], "representative_rigidity_gv": [rt[k], rt[k + 1]],
                           "lafferty_wyatt_index": LAFFERTY_WYATT_INDEX, "isotope": f"{a}{element}", "norm_ekn_gev": NORM_EKN_GEV,
                           "local_index": g_loc, "flux_with_local_index": value_loc,
                           "relative_effect_of_index_choice": value_loc / value - 1.0}}


def row_token(r: dict) -> str:
    return "|".join([r["element"], r["experiment"], r["axis"], repr(r["rigidity_gv"]), repr(r["bin_low_gv"]),
                     repr(r["bin_high_gv"]), repr(r["flux"]), repr(r["err_stat"]), repr(r["err_syst"]),
                     repr(r["phi_gv"]), r["start"], r["stop"]])


def amsco_abundances(phi_gv: float = BASELINE_PHI_GV) -> tuple[str, list[dict]]:
    rows = [element_row(e, phi_gv) for e in ("C", "O")]
    groups = ";".join(["H,He:PAMELA@20"] + [f"{r['element']}:{EXPERIMENT}@{r['rigidity_gv']!r}GV" for r in rows]
                      + [f"{HEAO_AFTER}:HEAO@10.6"])
    text = (f"data-normalised usine:crdata_crdb20170523.dat {groups} pure:13C,15N,17O,18O rows:"
            + ";".join(row_token(r) for r in rows))
    return text, rows


def cmd_rows(a) -> int:
    text, rows = amsco_abundances(a.phi_gv)
    print(json.dumps({"status": "ok", "abundances": text, "rows": rows}, indent=1))
    return 0


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def identity_entry(cfg: dict) -> dict:
    """The translator's output for a configuration's start point, as hashes (no run)."""
    import usine_provider
    import usine_translate
    from core.provider.hashing import point_hash
    point = dict(cfg["fixed"])
    point.update({n: p["start"] for n, p in cfg["parameters"].items()})
    edges = cfg["datasets"][0]["measurement"]["extension"]["data"]["edges"]
    obs = [{"id": "B/C", "axis": "rigidity", "unit": "GV", "bins": [[x, y] for x, y in zip(edges[:-1], edges[1:])]}]
    transport, notes = usine_provider.transport_for({"transport": cfg["transport"]}, point)
    phi, mods = usine_provider.run_options(point)
    spec = usine_provider.point_spec(transport, "identity", obs, phi, mods, usine_provider.numerics(point))
    files = usine_translate.render(spec, "<TOOL_HOME>/inputs", "<RUN_DIR>")
    return {"transport": cfg["transport"], "point": point, "edges": edges,
            "spec_sha256": _sha(json.dumps(spec, sort_keys=True)),
            "files_sha256": {n: _sha(t) for n, t in sorted(files.items())},
            "point_hash_0.6.0": point_hash(cfg["transport"], "usine", "0.6.0", point)}


def cmd_identity_record(a) -> int:
    base = Path(a.f1c_configs)
    out = {"format": "f1cb-translator-identity/1",
           "note": "written by f1cb_campaign.py identity-record with the translator as merged at F1C (integration "
                   "005320e9a), before F1Cb's sources.abundances change; F1C's configurations from "
                   "$CRFLUX_OUT/f1c/configs (start point of each, dataset bins only)",
           "configs": {}}
    for rel in IDENTITY_CONFIGS:
        cfg = json.loads((base / rel).read_text(encoding="utf-8"))
        out["configs"][rel] = identity_entry(cfg)
    Path(a.out).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "configs": len(out["configs"])}))
    return 0


def cmd_configs(a) -> int:
    import usine_provider
    work, f1c = Path(a.work), Path(a.f1c_work)
    src = json.loads((f1c / "configs" / "usine-0.6.0-raised" / "BIG-whitened.json").read_text(encoding="utf-8"))
    acc = json.loads((f1c / "record" / "r16-BIG-6" / "accepted.json").read_text(encoding="utf-8"))
    if src["transport"]["sources"]["abundances"] != F1C_ABUNDANCES:
        print(json.dumps({"status": "refused", "reason": "F1C's BIG abundances differ from the recorded text"}))
        return 1
    version = usine_provider.declaration()["version"]
    dst = work / "configs"
    dst.mkdir(parents=True, exist_ok=True)
    written = {}
    for arm in ("baseline", "amsco", "amsco-phi"):
        cfg = json.loads(json.dumps(src))
        cfg["provider"]["version"] = version
        for n, v in acc["point"].items():
            cfg["parameters"][n]["start"] = float(v)
        if arm == "amsco":
            cfg["transport"]["sources"]["abundances"] = amsco_abundances()[0]
        elif arm == "amsco-phi":
            cfg["transport"]["sources"]["abundances"] = amsco_abundances(BASELINE_PHI_GV + PHI_SENSITIVITY_GV)[0]
        # every arm: the gate compares these with the start point's prediction (F1C's were for F1C's own start)
        cfg["gate_plan"]["measurement_conditions"] = provider_conditions(cfg)
        path = dst / f"BIG-{arm}.json"
        path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
        written[arm] = str(path)
    print(json.dumps({"status": "ok", "provider_version": version, "configs": written}, indent=1))
    return 0


# F1Cb-R1 (c)-(e)
PHI_SENSITIVITY_GV = 0.1
STEP_U = 0.1                      # whitened stencil step a
EDM_THRESHOLD = 1e-5              # F1C's max(1e-5, sigma_f) at sigma_f = 6.2e-6
SIGMA_NOISE = 1.2392535540562735e-05   # F1C-R16 BIG noise floor in -2 ln L (r16-BIG-6 fits[0].noise.sigma_m2lnl)
BASELINE_CHI2 = 83.8052860265765      # r16-BIG-6 accepted -2 ln L
BASELINE_TOLERANCE = 2.0 * SIGMA_NOISE
PHI_STRUCTURE = 8.8e-4            # F1C-R18a item 1, peak to peak of the residual phi structure (systematic on Delta)
DELTA_BELOW_BASELINE = -0.204654543935783
HELD = ("V_A_kms",)


def provider_conditions(cfg: dict) -> dict:
    """transport_substitutes of the start point as the provider writes them (as f1c_campaign.provider_conditions)."""
    import usine_provider
    point = dict(cfg["fixed"])
    point.update({n: p["start"] for n, p in cfg["parameters"].items()})
    transport, notes = usine_provider.transport_for({"transport": cfg["transport"]}, point)
    phi, mods = usine_provider.run_options(point)
    edges = cfg["datasets"][0]["measurement"]["extension"]["data"]["edges"]
    obs = [{"id": "B/C", "axis": "rigidity", "unit": "GV", "bins": [[x, y] for x, y in zip(edges[:-1], edges[1:])]}]
    spec = usine_provider.point_spec(transport, "conditions", obs, phi, mods, usine_provider.numerics(point))
    return {"transport_substitutes": notes + list(spec["substitutes"])}


def _load(path: Path, name: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def objective(cfg_path: Path, registry: str, cache: Path):
    """(resid, t0, lo, hi, model, names) of propagation_fit's objective for the configuration, in record mode."""
    import os
    import numpy as np
    pf = _load(PLUGIN / "skills" / "hep-statistics" / "scripts" / "propagation_fit.py", "propagation_fit")
    f1c = _load(HERE.parent / "f1c" / "f1c_campaign.py", "f1c_campaign")
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))

    class _Stop(Exception):
        pass

    def jac_probe(fun, steps, lo, hi):
        def jac(t):
            raise _Stop((fun, np.asarray(t, dtype=float), np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)))
        return jac
    pf._difference_jacobian = jac_probe
    env_bin = os.environ.pop("HEP_USINE_BIN", None)
    try:
        pf.run(cfg, Path(cfg_path).resolve().parent, registry, cache_dir=str(cache), max_evaluations=100000,
               out_dir=None, cfg_ref=Path(cfg_path).name, record_missing=True)
        raise RuntimeError("the fit did not reach its Jacobian")
    except _Stop as stop:
        resid, t0, lo, hi = stop.args[0]
    finally:
        if env_bin is not None:
            os.environ["HEP_USINE_BIN"] = env_bin
    return resid, t0, lo, hi, f1c._model_of(resid), list(cfg["families"][0]["free"])


def basis(f1c_work: Path, names: list[str]):
    """(judged indices, B) of F1Cb-R1 (c): B = (L^T)^-1, F_JJ = L L^T from r16-BIG-6's Fisher matrix."""
    import numpy as np
    fit = json.loads((f1c_work / "record" / "r16-BIG-6" / "result.json").read_text(encoding="utf-8"))["fits"][0]
    F = np.asarray(fit["fisher"]["matrix"], dtype=float)
    judged = [i for i, n in enumerate(names) if n not in HELD]
    L = np.linalg.cholesky(F[np.ix_(judged, judged)])
    return judged, np.linalg.inv(L.T), np.asarray(fit["best_fit_coordinates"], dtype=float)


def clip_factor(t, du, B, judged, lo, hi, a=STEP_U) -> float:
    """The largest s in (0, 1] keeping t + s du and its stencil t + s du +- a B_j inside [lo, hi]."""
    import numpy as np
    s = 1.0
    offsets = [np.zeros(len(t))]
    for j in range(len(judged)):
        for sgn in (1.0, -1.0):
            o = np.zeros(len(t))
            o[judged] = sgn * a * B[:, j]
            offsets.append(o)
    for o in offsets:
        base = t + o
        for i in range(len(t)):
            if du[i] > 0 and base[i] + du[i] > hi[i]:
                s = min(s, (hi[i] - base[i]) / du[i])
            elif du[i] < 0 and base[i] + du[i] < lo[i]:
                s = min(s, (lo[i] - base[i]) / du[i])
    return max(0.0, s)


def stage_points(work: Path, stage: str, judged, B, t0, lo, hi) -> dict:
    """{config label: [(tag, t)]} of the stage, and the stage's centre."""
    import numpy as np
    def stencil(c):
        out = [("centre", c)]
        for j in range(len(judged)):
            for sgn, tag in ((1.0, "+"), (-1.0, "-")):
                t = c.copy()
                t[judged] = c[judged] + sgn * STEP_U * B[:, j]
                out.append((f"u{j}{tag}", t))
        return out
    if stage == "S1":
        return {"amsco": [("centre", t0.copy())]}, t0
    if stage == "S2":
        st = stencil(t0.copy())
        return {"baseline": [("centre", t0.copy())], "amsco": st, "amsco-phi": [("centre", t0.copy())]}, t0
    prev = {"S3": "S2", "S4": "S3"}[stage]
    an = json.loads((work / "stages" / prev / "analysis.json").read_text(encoding="utf-8"))
    if an.get("next") != stage:
        raise ValueError(f"{prev}'s analysis gives next {an.get('next')!r}, not {stage}")
    c = np.asarray(an["newton_point"], dtype=float)
    return {"amsco": stencil(c)}, c


def cmd_stage(a) -> int:
    import numpy as np
    work = Path(a.work)
    cache = Path(a.cache) if a.cache else work / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    out = work / "stages" / a.stage
    out.mkdir(parents=True, exist_ok=True)
    configs = {"baseline": work / "configs" / "BIG-baseline.json", "amsco": work / "configs" / "BIG-amsco.json",
               "amsco-phi": work / "configs" / "BIG-amsco-phi.json"}
    values, missing, meta = {}, [], {}
    plan = None
    for label in ("amsco", "baseline", "amsco-phi"):
        resid, t0, lo, hi, model, names = objective(configs[label], a.registry, cache)
        judged, B, best = basis(Path(a.f1c_work), names)
        if not np.allclose(t0, best, rtol=0, atol=1e-12):
            raise ValueError(f"{label}: the start is not r16-BIG-6's best fit")
        if plan is None:
            plan, centre = stage_points(work, a.stage, judged, B, t0, lo, hi)
            meta = {"names": names, "judged": judged, "B": B.tolist(), "t0": t0.tolist(), "lo": list(map(float, lo)),
                    "hi": list(map(float, hi)), "centre": np.asarray(centre).tolist()}
        if label not in plan:
            continue
        vals = []
        for tag, t in plan[label]:
            n0 = len(model.ev.missing)
            r = resid(np.clip(t, lo, hi))
            ok = len(model.ev.missing) == n0 and bool(np.all(np.isfinite(r)))
            vals.append({"tag": tag, "t": t.tolist(), "m2lnl": float(r @ r) if ok else None})
        missing += list(model.ev.missing.values())
        values[label] = vals
    seen, items = set(), []
    for ex in a.exclude or []:   # requests already frozen in another campaign (S2 without S1's pilot point)
        seen.update(json.dumps(r, sort_keys=True) for r in json.loads(Path(ex).read_text(encoding="utf-8"))["items"])
    for req in missing:
        key = json.dumps(req, sort_keys=True)
        if key not in seen:
            seen.add(key)
            items.append(req)
    (out / "values.json").write_text(json.dumps(dict(meta, stage=a.stage, values=values), indent=1) + "\n",
                                     encoding="utf-8")
    (out / "missing.json").write_text(json.dumps({"stage": f"f1cb-{a.stage}", "requests": items}, indent=1) + "\n",
                                      encoding="utf-8")
    (out / "requests.json").write_text(json.dumps({"format": "f1c-provider-requests/1", "items": items,
                                                   "sources": {"f1cb_campaign.py stage": a.stage}}, indent=1) + "\n",
                                       encoding="utf-8")
    counts = {k: sum(v["m2lnl"] is not None for v in vs) for k, vs in values.items()}
    print(json.dumps({"status": "ok" if not items else "incomplete-cache", "stage": a.stage, "missing": len(items),
                      "cached": counts}, indent=1))
    return 0 if not items else 3


def cmd_analyse(a) -> int:
    import numpy as np
    work = Path(a.work)
    st = json.loads((work / "stages" / a.stage / "values.json").read_text(encoding="utf-8"))
    names, judged, B = st["names"], st["judged"], np.asarray(st["B"], dtype=float)
    lo, hi, c = np.asarray(st["lo"]), np.asarray(st["hi"]), np.asarray(st["centre"], dtype=float)
    ams = {v["tag"]: v["m2lnl"] for v in st["values"]["amsco"]}
    if any(v is None for v in ams.values()):
        print(json.dumps({"status": "incomplete", "reason": "a point has no value"}))
        return 3
    res = {"format": "f1cb-analysis/1", "stage": a.stage, "rule": "VALIDATION.md CRFLUX-F1CB F1Cb-R1",
           "centre": c.tolist(), "m2lnl_centre": ams["centre"]}
    if a.stage == "S2":
        base = st["values"]["baseline"][0]["m2lnl"]
        phi = st["values"]["amsco-phi"][0]["m2lnl"]
        res["baseline"] = {"m2lnl": base, "f1c": BASELINE_CHI2, "difference": base - BASELINE_CHI2,
                           "tolerance": BASELINE_TOLERANCE, "passed": abs(base - BASELINE_CHI2) <= BASELINE_TOLERANCE}
        res["phi_sensitivity_per_gv"] = (phi - ams["centre"]) / PHI_SENSITIVITY_GV
        if not res["baseline"]["passed"]:
            res["next"] = "stop"
            (work / "stages" / a.stage / "analysis.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
            print(json.dumps({"status": "baseline-failed", "baseline": res["baseline"]}, indent=1))
            return 1
        base_m = base
    else:
        base_m = json.loads((work / "stages" / "S2" / "analysis.json").read_text(encoding="utf-8"))["baseline"]["m2lnl"]
    n = len(judged)
    f0 = ams["centre"] / 2.0
    fp = np.array([ams[f"u{j}+"] for j in range(n)]) / 2.0
    fm = np.array([ams[f"u{j}-"] for j in range(n)]) / 2.0
    g = (fp - fm) / (2.0 * STEP_U)
    h = (fp + fm - 2.0 * f0) / STEP_U ** 2
    edm = 0.5 * float(g @ g)
    prev_m = None
    if a.stage != "S2":
        prev = {"S3": "S2", "S4": "S3"}[a.stage]
        prev_m = json.loads((work / "stages" / prev / "analysis.json").read_text(encoding="utf-8"))["m2lnl_centre"]
    converged = edm <= EDM_THRESHOLD and (prev_m is None or ams["centre"] <= prev_m + BASELINE_TOLERANCE)
    du = np.zeros(len(c))
    du[judged] = -(B @ g)
    s = clip_factor(c, du, B, judged, lo, hi)
    newton = c + s * du
    sigma_g = (SIGMA_NOISE / 2.0) / (math.sqrt(2.0) * STEP_U)
    ib, idl = names.index("delta_below"), names.index("delta")
    jb, jd = judged.index(ib), judged.index(idl)
    lam = (float(min(h)), float(max(h)))
    corr = -float(g @ g)
    tpred = {}
    for lab, lam_k in (("gauss_newton", 1.0), ("lambda_min", lam[0]), ("lambda_max", lam[1])):
        t = c.copy()
        t[judged] = c[judged] - (B @ g) / lam_k
        tpred[lab] = t
    res.update({
        "gradient_u": g.tolist(), "stencil_diagonal_u": h.tolist(), "edm": edm, "edm_threshold": EDM_THRESHOLD,
        "converged": bool(converged), "sigma_gradient": sigma_g,
        "newton_point": newton.tolist(), "clip_factor": s, "clipped": s < 1.0,
        "delta_m2lnl": ams["centre"] - base_m,
        "quadratic_correction": corr, "hessian_interval_lambda": lam,
        "delta_m2lnl_estimate": ams["centre"] - base_m + corr,
        "delta_m2lnl_estimate_interval": sorted([ams["centre"] - base_m + corr / lam[0],
                                                 ams["centre"] - base_m + corr / lam[1]]) if lam[0] > 0 else None,
        "delta_m2lnl_noise": math.sqrt(2.0) * SIGMA_NOISE, "delta_m2lnl_phi_structure": PHI_STRUCTURE,
        "delta_below_centre": float(c[ib]), "delta_below_predicted": float(tpred["gauss_newton"][ib]),
        "delta_delta_below": float(tpred["gauss_newton"][ib] - DELTA_BELOW_BASELINE),
        "delta_delta_below_noise": sigma_g * float(np.linalg.norm(B[jb, :])),
        "delta_delta_below_interval": sorted([float(tpred["lambda_min"][ib] - DELTA_BELOW_BASELINE),
                                              float(tpred["lambda_max"][ib] - DELTA_BELOW_BASELINE)]),
        "delta_predicted": float(tpred["gauss_newton"][idl]),
        "delta_delta": float(tpred["gauss_newton"][idl] - np.asarray(st["t0"])[idl]),
        "delta_delta_noise": sigma_g * float(np.linalg.norm(B[jd, :])),
    })
    if converged or a.stage == "S4" or s < 1.0:
        res["next"] = "done"
    else:
        res["next"] = {"S2": "S3", "S3": "S4"}[a.stage]
    (work / "stages" / a.stage / "analysis.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("stage", "m2lnl_centre", "delta_m2lnl", "delta_m2lnl_estimate", "edm",
                                          "converged", "clip_factor", "delta_delta_below", "next")}, indent=1))
    return 0


NORM_LINE = "worst difference with data in normalization Max(Delta q)/q="
NORM_WARNING = "NORMALISATION TO CR DATA: convergence not reached"


def cmd_normlog(a) -> int:
    import numpy as np
    arms: dict = {}
    for camp in a.campaign:
        for run in sorted((Path(camp) / "usine-runs").glob("*")):
            log = run / "out" / "usine.last_run.log"
            tr = run / "translation.json"
            if not (log.is_file() and tr.is_file()):
                continue
            arm = "amsco" if json.loads(tr.read_text(encoding="utf-8")).get("norm_rows") else "baseline"
            text = log.read_text(encoding="utf-8", errors="replace")
            eps = [float(line.split(NORM_LINE)[1].split()[0]) for line in text.splitlines() if NORM_LINE in line]
            d = arms.setdefault(arm, {"runs": 0, "warned": 0, "max_eps": 0.0, "no_norm_line": 0})
            d["runs"] += 1
            d["warned"] += NORM_WARNING in text
            if eps:
                d["max_eps"] = max(d["max_eps"], eps[-1])
            else:
                d["no_norm_line"] += 1
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    ds = cfg["datasets"][0]["measurement"]["extension"]
    cov = json.loads(Path(ds["covariance"]["ref"]).read_text(encoding="utf-8"))["matrix"]
    d = np.asarray(ds["data"]["values"], dtype=float)
    snr2 = float(np.sum(d ** 2 / np.diag(np.asarray(cov, dtype=float))))
    m = BASELINE_CHI2
    for arm in arms.values():
        e2 = 2.0 * arm["max_eps"]
        arm["bound_m2lnl"] = 2.0 * e2 * math.sqrt(snr2) * math.sqrt(m) + e2 ** 2 * snr2
    out = {"format": "f1cb-normlog/1", "rule": "VALIDATION.md CRFLUX-F1CB F1Cb-R1 (e)", "arms": arms,
           "sum_d_over_sigma_squared": snr2}
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


def cmd_merge_cache(a) -> int:
    import shutil
    into = Path(a.into)
    copied = same = 0
    for chunk in sorted((Path(a.campaign) / "provider-cache").glob("*")):
        for f in chunk.glob("*/*.json"):
            target = into / f.parent.name / f.name
            if target.is_file():
                same += 1
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
            copied += 1
    print(json.dumps({"status": "ok", "copied": copied, "already_present": same}))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("rows")
    p.add_argument("--phi-gv", type=float, default=BASELINE_PHI_GV)
    p = sub.add_parser("identity-record")
    p.add_argument("--f1c-configs", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("configs")
    p.add_argument("--work", required=True)
    p.add_argument("--f1c-work", required=True)
    p = sub.add_parser("stage")
    p.add_argument("--work", required=True)
    p.add_argument("--f1c-work", required=True)
    p.add_argument("--stage", required=True, choices=("S1", "S2", "S3", "S4"))
    p.add_argument("--registry", required=True)
    p.add_argument("--cache")
    p.add_argument("--exclude", action="append", help="a requests.json whose items are left out")
    p = sub.add_parser("analyse")
    p.add_argument("--work", required=True)
    p.add_argument("--stage", required=True, choices=("S2", "S3", "S4"))
    p = sub.add_parser("normlog")
    p.add_argument("--campaign", action="append", required=True)
    p.add_argument("--config", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("merge-cache")
    p.add_argument("--campaign", required=True)
    p.add_argument("--into", required=True)
    a = ap.parse_args(argv)
    return {"rows": cmd_rows, "identity-record": cmd_identity_record, "configs": cmd_configs, "stage": cmd_stage,
            "analyse": cmd_analyse, "normlog": cmd_normlog, "merge-cache": cmd_merge_cache}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

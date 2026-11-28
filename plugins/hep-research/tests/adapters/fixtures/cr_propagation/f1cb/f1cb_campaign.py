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
                                    (before F1Cb's change); tests/adapters/test_cr_propagation.py F1CbIdentity checks
                                    the current translator against it
  configs --work W --f1c-work F     F1Cb-R1's two configurations under W/configs/: BIG-baseline (F1C's
                                    usine-0.6.0-raised/BIG-whitened with the provider version of adapter.json and the
                                    start at F1C's final BIG point, record/r16-BIG-6) and BIG-amsco (the same with the
                                    AMS-02 C and O normalisation of `rows`)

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
    for arm in ("baseline", "amsco"):
        cfg = json.loads(json.dumps(src))
        cfg["provider"]["version"] = version
        for n, v in acc["point"].items():
            cfg["parameters"][n]["start"] = float(v)
        if arm == "amsco":
            cfg["transport"]["sources"]["abundances"] = amsco_abundances()[0]
        cfg["label"] = f"F1Cb BIG-{arm} (F1Cb-R1)"
        path = dst / f"BIG-{arm}.json"
        path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
        written[arm] = str(path)
    print(json.dumps({"status": "ok", "provider_version": version, "configs": written}, indent=1))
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
    a = ap.parse_args(argv)
    return {"rows": cmd_rows, "identity-record": cmd_identity_record, "configs": cmd_configs}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

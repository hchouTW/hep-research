#!/usr/bin/env python3
"""cr-provider/1 entrypoint of DRAGON2's lepton propagation (cr-flux-fits E2): local interstellar e+ and e- fluxes and
the positron fraction on the energy axis, with energy losses on (plan rule P20), from one DRAGON2 run per shape point.

What one run holds (DRAGON2 cd588707, dragon.cc 276-314 and the ASCII writer dragon.cc 538-572): protons and helium
(Zmin 1, Zmax 2) propagated first; secondary e- and e+ produced by them on the gas (CrossSection leptopt "Kamae");
primary electrons (InjectionIndexElectrons, normalised by DRAGON2 to ElNormFlux at ElNormEn_GeV); optionally the
"extra component" (PropExtraComponent: one charge-symmetric lepton population with its own source distribution,
injection index and exponential cutoff, normalised to ElNormFluxExtra at ElNormEnExtra_GeV; the column is labelled
Extra_e+ although DRAGON2 propagates it as uid -1000) and optionally dark-matter leptons (DarkMatter, PropDMLepton).
Columns read: Sec_e+, Sec_e-, Pri_e-, Extra_e+, DM_e+, DM_e-.

Losses (P20; E2-1). The run always sets eloss_flag 1. For A = 0 DRAGON2 then applies ionization and Coulomb
(particle.cc 150-151) and bremsstrahlung, synchrotron and inverse Compton (particle.cc 154-160). The inverse-Compton
rate integrates the ISRF (GALPROP-format FITS of HEP_DRAGON2_DATA, constants.h ISRFfile) against a Compton loss kernel
e_loss_Compton (eloss.cc 559-583) that uses the full Klein-Nishina expression (f1, f2 of eloss.h 96-118, after Jones)
and its Thomson-side series only where gamma (nu gamma)^3 < 4e-5; the synchrotron rate uses the energy density of the
magnetic-field model (eloss.cc 197-247). A transport whose 'losses' omit synchrotron or inverse-compton is refused:
P20 makes both mandatory for e+-, and 'losses' is not an off switch here. Gas: Galprop (DRAGON2's nuclear Coulomb loss
diverges where n_HII = 0, the reason dragon2_run.py gives).

Point parameters (canonical names of the cr-flux-fits plan only; ALL-4): transport D0_cm2_s, delta, L_kpc, V_c_kms,
V_A_kms (DRAGON2's Ptuskin94 whole-halo speed; a transport stating another zone is refused, no conversion); the extra
component ("pulsar-population" template) C_s (its per-sign LIS flux at E_REF_EXTRA_GEV, m^-2 sr^-1 s^-1 GeV^-1),
gamma_s (exponent of the injection, Q ~ p^gamma_s, so DRAGON2's alpha_0 = -gamma_s) and inv_E_s_per_gev (1/E_cut of
DRAGON2's exp(-E_k/E_cut), spectrum.cc 115; 0: no cutoff, DRAGON2's 1e12 GeV); dark matter ("dm-annihilation-ee"
template) dm_mass_gev and sigma_v_cm3_s (annihilation into an e+ e- line: DRAGON2 Model "Delta" with EkDelta =
dm_mass_gev, which neglects m_e against the mass, below 5.2e-5 relative over the domain; NFW profile and SSDensity
0.41 GeV cm^-3 as in DRAGON2's own examples/run_2D_DM.xml, a recorded choice, not a literature value). C_s and
sigma_v_cm3_s enter linearly (DRAGON2 rescales the extra component to its normalisation and the DM source is
proportional to sigma_v), so the run is made at the reference values C_S_REF and SIGMA_V_REF and the columns are
scaled: a request whose points differ only in C_s or sigma_v_cm3_s makes one run (in-process memo); a value 0 drops
the component and its block from the run. Primary electrons, protons and helium keep DRAGON2's BaseModel injection
and normalisations (BASE_CR below): none is a point parameter, because the plan's canonical table has no name for
them; a joint e+ e- fit (card step 4) needs those names first (reported, not invented).

Not expressible (refused, never approximated): a single pulsar at a given distance and age (DRAGON2 cd588707 solves the
steady state; a 2D point source is a ring), any other DM channel or a decaying DM, losses switched off, a diffusion
break, V_A in a thin-disc zone. These stay in the family table as refused templates (E2-2).

Grid (recorded in the spec): DRAGON2's example lepton grid, Rmax 12 kpc, DimR 41, DimZ 2L/0.1 kpc + 1, observer
(8.3, 0, 0) kpc, Ekfactor 1.2, E_k from LOWEST_KINETIC_ENERGY_GEV to max(1.25 x the highest bin edge,
1.25 x dm_mass_gev, 2000 GeV);
the numerical tolerance NUMERICAL_TOLERANCE (0.5 since 0.1.1) is the largest relative bin difference of e+, e- and
the fraction between Ekfactor 1.2 and 1.1 at the pilot point, rounded up (VALIDATION CRFLUX-E2, rule E2-R2 (ii)); the
vertical-step half of that study is missing (DRAGON2 crashed) and the secondary e+- also depend on the E_k grid top,
so the provider stays labelled unvalidated. Values: bin integrals in total energy E = E_k + m_e (r3 P2): DRAGON2's columns
are fluxes per GeV of kinetic energy, so dN/dE = dN/dE_k and each bin [E1, E2] is integrated over [E1 - m_e, E2 - m_e]
with the log-log rule of dragon2_to_prediction.flux_integral. Fluxes are bin-averaged (integral over width), the
fraction is bin-integrated (integral of e+ over the sum of integrals; G3). Unmodulated local interstellar values; this
provider never modulates.

Usage:
  python3 dragon2_leptons.py --request REQUEST.json --response RESPONSE.json [--run-dir DIR]
                             [--allow-outside-validated-range]
  python3 dragon2_leptons.py --request REQUEST.json --work DIR   (DIR/response.json and DIR/runs; batch jobs)
  python3 dragon2_leptons.py --request-list LIST.json --item K --work DIR   (item K of {"items": [{"request",
      "numerics"}]}; numerics dz_kpc, energy_factor override the grid for a resolution study and enter the run name)
  python3 dragon2_leptons.py --serve [--run-dir DIR]
--run-dir (or HEP_DRAGON2_RUN_DIR) keeps every run folder (XML, source.param, output, computational-run record).
Exit codes: 0 ok, 1 refused or every point failed, 3 some points failed, 2 unreadable request or unwritable response.
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADAPTER = HERE.parent
PLUGIN_ROOT = ADAPTER.parents[1]
sys.dont_write_bytecode = True
for entry in (str(PLUGIN_ROOT), str(HERE)):
    if entry not in sys.path:
        sys.path.insert(0, entry)
from core.constants.physical import constant  # noqa: E402
from core.provider.entrypoint import provider_main  # noqa: E402
from core.provider.hashing import point_hash  # noqa: E402

import dragon2_run  # noqa: E402
import dragon2_to_prediction as reader  # noqa: E402

SpecError = dragon2_run.SpecError
PROVIDER_ID = "dragon2-leptons"
NUMERICAL_TOLERANCE = 0.5  # 0.1.1: E2-R2 (ii), Ekfactor half only (VALIDATION CRFLUX-E2); above 0.05: unvalidated
RUN_TIMEOUT_S = 6 * 3600.0
ELECTRON_MASS_GEV = constant("electron_mass_energy", unit="GeV").value
LOWEST_KINETIC_ENERGY_GEV = 0.1
KINETIC_ENERGY_CAP_FLOOR_GEV = 2000.0
DZ_KPC = 0.1
ENERGY_FACTOR = 1.2
DEFAULT_GRID = {"dz_kpc": DZ_KPC, "energy_factor": ENERGY_FACTOR}
GRID = dict(DEFAULT_GRID)   # changed only by --request-list numerics (resolution study)
E_REF_EXTRA_GEV = 60.0
C_S_REF = 1.0e-5
SIGMA_V_REF = 3.0e-26
NO_CUTOFF_GEV = 1.0e12
DM_PROFILE = "NFW"
DM_LOCAL_DENSITY_GEV_CM3 = 0.41
REQUIRED_LOSSES = {"synchrotron", "inverse-compton"}
KNOWN_LOSSES = REQUIRED_LOSSES | {"ionization", "coulomb", "bremsstrahlung", "adiabatic"}
TRANSPORT_POINT = {"D0_cm2_s": ("diffusion", "D0_cm2_s"), "delta": ("diffusion", "delta"),
                   "L_kpc": ("geometry", "L_kpc"), "V_c_kms": ("convection", "V_c_kms"),
                   "V_A_kms": ("reacceleration", "V_A_kms")}
EXTRA_POINT = ("C_s", "gamma_s", "inv_E_s_per_gev")
DM_POINT = ("dm_mass_gev", "sigma_v_cm3_s")
# DRAGON2 BaseModel (examples/BaseModel_DRAGONxsec.xml) values kept fixed: normalisations and electron injection;
# the nuclei injection slopes and abundances come from its BaseModel_DRAGONxsec.source.param, as in that example
BASE_CR = {"ProtNormEn_GeV": 53.645, "ProtNormFlux": 2.57e-1, "ElNormEn_GeV": 33.0, "ElNormFlux": 0.0046,
           "electron_breaks_gv": [1.0, 5.0, 7.0], "electron_slopes": [1.6, 1.6, 1.6, 2.7], "CutoffRigEl": 1000.0}
MAGNETIC_FIELD = {"type": "Pshirkov", "B0disk": 2.0e-6, "B0halo": 4.0e-6, "B0turb": 7.5e-6}
# observable -> {species column: sign}; the extra component is a pair source, its column counts once for each sign
COLUMNS = {"e+": ["Sec_e+", "Extra_e+", "DM_e+"], "e-": ["Pri_e-", "Sec_e-", "Extra_e+", "DM_e-"]}
SPECIES = {"e+": [{"name": "positron", "charge_sign": "pos"}], "e-": [{"name": "electron", "charge_sign": "neg"}],
           "e+/(e++e-)": [{"name": "positron", "charge_sign": "pos"}, {"name": "electron", "charge_sign": "neg"}]}
OBSERVABLES = tuple(SPECIES)
DEFAULT_TRANSPORT = {
    "geometry": {"kind": "cylinder-2d", "L_kpc": 4.0, "radius_kpc": 12.0},
    "diffusion": {"form": "beta^eta (R/R0)^delta", "D0_cm2_s": 3.7e28, "R0_gv": 4.0, "eta": 1.0, "delta": 0.45,
                  "breaks": []},
    "reacceleration": {"V_A_kms": 13.0, "zone": "whole-halo", "relation": "Ptuskin94"},
    "convection": {"V_c_kms": 0.0, "dVc_dz_kms_per_kpc": 0.0},
    "losses": ["ionization", "coulomb", "bremsstrahlung", "synchrotron", "inverse-compton"],
    "gas": {"model": "Galprop"},
    "sources": {"spatial": "Ferriere", "abundances": "dragon2:BaseModel_DRAGONxsec.source.param"},
    "species": {"network_top": "He-4", "isotopic": False},
    "family": "dragon2-lepton-base",
    "free": [],
}


def declaration() -> dict:
    adapter = json.loads((ADAPTER / "adapter.json").read_text(encoding="utf-8"))
    decls = adapter["provider"] if isinstance(adapter["provider"], list) else [adapter["provider"]]
    decl = dict(next(d for d in decls if d["id"] == PROVIDER_ID))
    decl.setdefault("version", adapter["version"])
    return decl


def transport_for(request: dict, point: dict) -> dict:
    """The request's transport (or DEFAULT_TRANSPORT) with the point's transport values written into their blocks;
    refuses (SpecError) what this provider cannot express."""
    t = copy.deepcopy(request.get("transport") or DEFAULT_TRANSPORT)
    for name, (block, key) in TRANSPORT_POINT.items():
        if name in point:
            t.setdefault(block, {})[key] = float(point[name])
    losses = set(t.get("losses") or [])
    if not REQUIRED_LOSSES <= losses:
        raise SpecError(f"losses {sorted(losses)}: e+- propagation needs synchrotron and inverse-compton (plan rule "
                        "P20); DRAGON2 applies them with eloss_flag 1 and this provider never runs leptons without")
    if losses - KNOWN_LOSSES:
        raise SpecError(f"losses {sorted(losses - KNOWN_LOSSES)}: not among {sorted(KNOWN_LOSSES)}")
    if (t.get("diffusion") or {}).get("breaks"):
        raise SpecError("diffusion breaks: not translated for the lepton run (DRAGON2 Constant diffusion)")
    reacc = t.get("reacceleration") or {}
    if float(reacc.get("V_A_kms", 0.0)) > 0 and reacc.get("zone") != "whole-halo":
        raise SpecError(f"reacceleration zone {reacc.get('zone')!r}: only DRAGON2's own whole-halo Ptuskin94 V_A is "
                        "taken; no convention conversion is made for leptons")
    if (t.get("gas") or {}).get("model", "Galprop") != "Galprop":
        raise SpecError("gas: Galprop only (DRAGON2's nuclear Coulomb loss diverges where n_HII = 0)")
    return t


def lepton_spec(transport: dict, point: dict, name: str, ek_max_gev: float) -> dict:
    """The run spec of one lepton run: grid, transport, the extra and DM blocks at their reference amplitudes."""
    geo, dif = transport["geometry"], transport["diffusion"]
    big_l = float(geo["L_kpc"])
    spec = {"name": name,
            "grid": {"Rmax_kpc": float(geo.get("radius_kpc", 12.0)), "DimR": 41, "L_kpc": big_l,
                     "DimZ": int(round(2 * big_l / GRID["dz_kpc"])) + 1, "observer_kpc": [8.3, 0.0, 0.0],
                     "Ekmin_GeV": LOWEST_KINETIC_ENERGY_GEV, "Ekmax_GeV": float(ek_max_gev),
                     "Ekfactor": GRID["energy_factor"], "Zmin": 1, "Zmax": 2},
            "diffusion": {"D0_1e28": float(dif["D0_cm2_s"]) / 1e28, "DiffRefRig_GV": float(dif.get("R0_gv", 4.0)),
                          "delta": float(dif["delta"]), "etaT": float(dif.get("eta", 1.0))},
            "reacceleration": float((transport.get("reacceleration") or {}).get("V_A_kms", 0.0)),
            "convection": float((transport.get("convection") or {}).get("V_c_kms", 0.0)),
            "dvdz": float((transport.get("convection") or {}).get("dVc_dz_kms_per_kpc", 0.0)),
            "source_distribution": (transport.get("sources") or {}).get("spatial", "Ferriere"),
            "magnetic_field": dict(MAGNETIC_FIELD), "cr": dict(BASE_CR), "extra": None, "dm": None,
            "substitutes": ["primary electrons, protons and helium: DRAGON2 BaseModel injection and normalisations "
                            "(not fitted; no canonical parameter names for them)",
                            "losses: eloss_flag 1, all five DRAGON2 lepton losses (ionization, Coulomb, "
                            "bremsstrahlung, synchrotron, inverse Compton with the Klein-Nishina kernel)"]}
    if GRID != DEFAULT_GRID:
        spec["substitutes"].append(f"numerical study grid: vertical step {GRID['dz_kpc']} kpc, Ekfactor "
                                   f"{GRID['energy_factor']} (default {DZ_KPC} kpc, {ENERGY_FACTOR})")
    if float(point.get("C_s", 0.0)) > 0:
        inv = float(point.get("inv_E_s_per_gev", 0.0))
        spec["extra"] = {"alpha": -float(point["gamma_s"]), "cutoff_gev": 1.0 / inv if inv > 0 else NO_CUTOFF_GEV,
                         "norm_energy_gev": E_REF_EXTRA_GEV, "norm_flux": C_S_REF,
                         "distribution": "GiguereKaspi"}
        spec["substitutes"].append("pulsar-population template: DRAGON2 extra component, GiguereKaspi radial "
                                   "distribution, charge symmetric (the column counts for e+ and for e-)")
    if float(point.get("sigma_v_cm3_s", 0.0)) > 0:
        spec["dm"] = {"mass_gev": float(point["dm_mass_gev"]), "sigma_v": SIGMA_V_REF, "profile": DM_PROFILE,
                      "density": DM_LOCAL_DENSITY_GEV_CM3}
        spec["substitutes"].append("dm-annihilation-ee template: DRAGON2 Delta injection at EkDelta = dm_mass_gev, "
                                   f"{DM_PROFILE}, SSDensity {DM_LOCAL_DENSITY_GEV_CM3} GeV cm^-3")
    return spec


def _injection(tag: str, breaks: list, slopes: list, extra: str) -> str:
    rows = [f'    <rho_{i} value="{b}" />' for i, b in enumerate(breaks)]
    rows += [f'    <alpha_{i} value="{s}" />' for i, s in enumerate(slopes)]
    return f"  <{tag}>\n" + "\n".join(rows) + f"\n    {extra}\n  </{tag}>"


def render_xml(spec: dict) -> str:
    g, d, cr, b = spec["grid"], spec["diffusion"], spec["cr"], spec["magnetic_field"]
    x, y, z = g["observer_kpc"]
    extra, dm = spec.get("extra"), spec.get("dm")
    chain = "    <PropLepton />" + ("\n    <PropExtraComponent />" if extra else "")
    galaxy_extra = f'\n  <SNR_Extra type="{extra["distribution"]}" />' if extra else ""
    cr_extra = (f'\n  <ElNormEnExtra_GeV value="{extra["norm_energy_gev"]}" />\n'
                f'  <ElNormFluxExtra value="{extra["norm_flux"]}" />\n'
                + _injection("InjectionIndexExtraComponent", [1.0], [extra["alpha"], extra["alpha"]],
                             f'<CutoffRigExtra value="{extra["cutoff_gev"]}" />')) if extra else ""
    dm_block = (f'\n<DarkMatter Reaction="Annihilation" Model="Delta" Profile="{dm["profile"]}">\n'
                f'  <PropDMLepton />\n  <Mass value="{dm["mass_gev"]}" />\n  <SigmaV value="{dm["sigma_v"]}" />\n'
                f'  <SSDensity value="{dm["density"]}" />\n  <EkDelta value="{dm["mass_gev"]}" />\n'
                f'</DarkMatter>') if dm else ""
    reacc = (f'\n  <Reacceleration type="Ptuskin94">\n    <vA_kms value="{spec["reacceleration"]}" />\n'
             f'  </Reacceleration>') if spec["reacceleration"] > 0 else ""
    conv = (f'\n  <Convection type="Constant">\n    <v0_kms value="{spec["convection"]}" />\n'
            f'    <dvdz_kmskpc value="{spec["dvdz"]}" />\n    <z_k_kpc value="0.1" />\n    <f_b value="1" />\n'
            f'  </Convection>') if spec["convection"] > 0 or spec["dvdz"] != 0 else ""
    return f"""<?xml version="1.0" ?>
<Output>
  <partialstore />
  <feedback value="1" />
</Output>
<Grid type="2D">
  <Observer>
    <x value="{x}" />
    <y value="{y}" />
    <z value="{z}" />
  </Observer>
  <Rmax value="{g['Rmax_kpc']}" />
  <L value="{g['L_kpc']}" />
  <DimR value="{g['DimR']}" />
  <DimZ value="{g['DimZ']}" />
  <Ekmin value="{g['Ekmin_GeV']}" />
  <Ekmax value="{g['Ekmax_GeV']}" />
  <Ekfactor value="{g['Ekfactor']}" />
  <NuclearChain>
    <Zmax value="{g['Zmax']}" />
    <Zmin value="{g['Zmin']}" />
{chain}
  </NuclearChain>
</Grid>
<Algorithm>
  <OpSplit>
    <Nrept value="30" />
    <Dtfactor value=".25" />
    <Dtmin value="0.001" />
    <Dtmax value="64." />
  </OpSplit>
</Algorithm>
<Galaxy>
  <Gas type="Galprop" />
  <SNR type="{spec['source_distribution']}" />{galaxy_extra}
  <XCOmode type="SM96" />
  <Diffusion type="Constant">
    <D0_1e28 value="{d['D0_1e28']}" />
    <DiffRefRig value="{d['DiffRefRig_GV']}" />
    <Delta value="{d['delta']}" />
    <etaT value="{d['etaT']}" />
  </Diffusion>{reacc}{conv}
  <CrossSection type="DRAGON2" leptopt="Kamae" apopt="Winkler" ApCs="2" />
  <MagneticField type="{b['type']}">
    <B0disk value="{b['B0disk']}" />
    <B0halo value="{b['B0halo']}" />
    <B0turb value="{b['B0turb']}" />
  </MagneticField>
</Galaxy>
<Flags>
  <diff_flag value="1" />
  <conv_flag value="{int(bool(conv))}" />
  <reacc_flag value="{int(bool(reacc))}" />
  <eloss_flag value="1" />
  <decay_flag value="0" />
  <spall_flag value="1" />
</Flags>
<CR>
  <ProtNormEn_GeV value="{cr['ProtNormEn_GeV']}" />
  <ProtNormFlux value="{cr['ProtNormFlux']}" />
  <ElNormEn_GeV value="{cr['ElNormEn_GeV']}" />
  <ElNormFlux value="{cr['ElNormFlux']}" />{cr_extra}
{_injection("InjectionIndexElectrons", cr["electron_breaks_gv"], cr["electron_slopes"],
            f'<CutoffRigEl value="{cr["CutoffRigEl"]}" />')}
</CR>{dm_block}
"""


def prepare(spec: dict, run_dir: Path, data_dir: Path, source_param: Path) -> dict:
    """Write the run folder (XML, source.param, data links); return the input hashes."""
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "output").mkdir(exist_ok=True)
    links = run_dir / "data"
    links.mkdir(exist_ok=True)
    name = spec["name"]
    (run_dir / f"{name}.xml").write_text(render_xml(spec), encoding="utf-8")
    shutil.copyfile(source_param, run_dir / f"{name}.source.param")
    for f in sorted(data_dir.iterdir()):
        link = links / f.name
        if not (link.is_symlink() or link.exists()):
            link.symlink_to(f.resolve())
    return {p: dragon2_run.sha256(run_dir / p) for p in (f"{name}.xml", f"{name}.source.param")}


def run_dragon2(spec: dict, run_dir: Path) -> tuple[Path, dict]:
    binary, data_path = os.environ.get("HEP_DRAGON2_BIN"), os.environ.get("HEP_DRAGON2_DATA")
    if not (binary and Path(binary).is_file() and os.access(binary, os.X_OK)):
        raise RuntimeError("DRAGON2 executable not found: set HEP_DRAGON2_BIN (missing tool, R4)")
    if not (data_path and Path(data_path).is_dir()):
        raise RuntimeError("DRAGON2 data directory not found: set HEP_DRAGON2_DATA (missing tool, R4)")
    data_dir = Path(data_path)
    inputs = prepare(spec, run_dir, data_dir, data_dir.parent / "examples" / "BaseModel_DRAGONxsec.source.param")
    command = [str(Path(binary).resolve()), f"{spec['name']}.xml"]
    started = time.monotonic()
    with open(run_dir / "dragon.log", "w", encoding="utf-8") as log:
        code = subprocess.run(command, cwd=run_dir, stdout=log, stderr=subprocess.STDOUT,
                              timeout=RUN_TIMEOUT_S).returncode
    seconds = time.monotonic() - started
    txt = run_dir / "output" / f"{spec['name']}.txt"
    if code != 0 or not txt.is_file():
        tail = (run_dir / "dragon.log").read_text(encoding="utf-8", errors="replace")[-600:]
        raise RuntimeError(f"DRAGON2 exit {code}, output {'present' if txt.is_file() else 'missing'}: {tail}")
    args = type("RunArgs", (), {"dragon": Path(binary).resolve(),
                                "program_version": os.environ.get("HEP_DRAGON2_VERSION", "unknown")})
    rec = dragon2_run.record(args, spec, run_dir, inputs, command, code,
                             {f"output/{txt.name}": dragon2_run.sha256(txt)}, None, seconds)
    return txt, rec


def scaled_columns(cols: dict, point: dict) -> dict:
    """The run's lepton columns with the extra component and the DM leptons scaled from their reference amplitudes to
    the point's C_s and sigma_v_cm3_s (absent components are zero)."""
    n = len(next(iter(cols.values())))
    out = {}
    for name in ("Sec_e+", "Sec_e-", "Pri_e-"):
        if name not in cols:
            raise ValueError(f"DRAGON2 output has no column {name} (lepton propagation off?)")
        out[name] = list(cols[name])
    c_s, sv = float(point.get("C_s", 0.0)), float(point.get("sigma_v_cm3_s", 0.0))
    out["Extra_e+"] = [v * c_s / C_S_REF for v in cols["Extra_e+"]] if c_s > 0 else [0.0] * n
    for name in ("DM_e+", "DM_e-"):
        out[name] = [v * sv / SIGMA_V_REF for v in cols[name]] if sv > 0 else [0.0] * n
    return out


def bin_integrals(ek: list, cols: dict, columns: list, bins: list) -> list:
    """Integral of the summed columns over each total-energy bin [E1, E2] (GeV): over E_k in [E1 - m_e, E2 - m_e]."""
    out = []
    for lo, hi in bins:
        out.append(sum(reader.flux_integral(ek, cols[c], float(lo) - ELECTRON_MASS_GEV, float(hi) - ELECTRON_MASS_GEV)
                       for c in columns))
    return out


def values_for(obs: dict, ek: list, cols: dict) -> list:
    bins = obs["bins"]
    if obs["id"] == "e+/(e++e-)":
        pos, ele = bin_integrals(ek, cols, COLUMNS["e+"], bins), bin_integrals(ek, cols, COLUMNS["e-"], bins)
        return [p / (p + e) for p, e in zip(pos, ele)]
    return [v / (float(hi) - float(lo)) for v, (lo, hi) in zip(bin_integrals(ek, cols, COLUMNS[obs["id"]], bins), bins)]


def prediction(obs: dict, values: list, point: dict, spec: dict) -> dict:
    edges = [float(obs["bins"][0][0])] + [float(hi) for _, hi in obs["bins"]]
    fraction = obs["id"] == "e+/(e++e-)"
    return {
        "observable": {
            "quantity": "fraction" if fraction else "flux",
            "process": f"unmodulated local interstellar {obs['id']} from a DRAGON2 lepton run (losses on): "
                       + ("bin integral of e+ over the sum of the e+ and e- bin integrals" if fraction else
                          "bin integral of " + "+".join(c for c in COLUMNS[obs['id']]) + " over the bin width"),
            "species": SPECIES[obs["id"]],
            "variables": [{"name": "energy", "unit": "GeV", "edges": edges}],
            "phase_space": {"definition": "DRAGON2 local spectrum at the observer position (8.3, 0, 0) kpc, before "
                                          "solar modulation", "fiducial": False},
            "level": "crsr:local-interstellar",
            "normalization": {"kind": "exposure", "value": "not-applicable",
                              "convention": "fraction of bin integrals" if fraction else
                              "flux per total energy, m^-2 s^-1 sr^-1 GeV^-1"},
            "bin_semantics": "bin-integrated" if fraction else "bin-averaged",
            "unit": "1" if fraction else "m^-2 s^-1 sr^-1 GeV^-1",
            "conventions": {"energy_variable": "total energy E = E_k + m_e in GeV; DRAGON2 columns per GeV of E_k",
                            "frame": "Galactic rest frame",
                            "mass_approximation": "electron mass from core.constants (CODATA)"},
            "validity_range": {"variable": "energy", "min": edges[0], "max": edges[-1], "unit": "GeV"},
        },
        "derivation_status": "numerical-evidence",
        "parameter_point": {**{k: float(v) for k, v in point.items()}, "dragon2_run": spec["name"],
                            "transport_substitutes": list(spec["substitutes"])},
        "representation": "numerical",
        "values": {"edges": edges, "values": values, "unit": "1" if fraction else "m^-2 s^-1 sr^-1 GeV^-1"},
        "uncertainties": [],
        "allowed_transformations": ["solar modulation per charge sign (outside this provider)",
                                    "rebin (recompute the bin integrals from the run output)"],
    }


def run_key(request: dict, point: dict) -> dict:
    """The point without its linear amplitudes (C_s, sigma_v_cm3_s set to their reference when nonzero): equal keys
    share one run."""
    shape = {k: float(v) for k, v in point.items() if k not in ("C_s", "sigma_v_cm3_s")}
    if float(point.get("C_s", 0.0)) <= 0:
        for k in ("gamma_s", "inv_E_s_per_gev"):
            shape.pop(k, None)
    else:
        shape["C_s"] = C_S_REF
    if float(point.get("sigma_v_cm3_s", 0.0)) <= 0:
        shape.pop("dm_mass_gev", None)
    else:
        shape["sigma_v_cm3_s"] = SIGMA_V_REF
    return shape


_RUNS: dict = {}


def evaluate_point(request: dict, point: dict, context: dict) -> dict:
    if float(point.get("C_s", 0.0)) > 0 and "gamma_s" not in point:
        raise ValueError("C_s > 0 needs gamma_s (the extra component's injection exponent)")
    if float(point.get("sigma_v_cm3_s", 0.0)) > 0 and "dm_mass_gev" not in point:
        raise ValueError("sigma_v_cm3_s > 0 needs dm_mass_gev")
    transport = transport_for(request, point)
    shape = run_key(request, point)
    top = max(float(hi) for obs in request["observables"] for _, hi in obs["bins"])
    ek_max = max(1.25 * top, 1.25 * float(shape.get("dm_mass_gev", 0.0)), KINETIC_ENERGY_CAP_FLOOR_GEV)
    name = "l" + point_hash(request.get("transport"), request["provider"], request["provider_version"],
                            dict(shape, ek_max_gev=ek_max, **(GRID if GRID != DEFAULT_GRID else {})))[:16]
    spec = lepton_spec(transport, shape, name, ek_max)
    if name not in _RUNS:
        keep = os.environ.get("HEP_DRAGON2_RUN_DIR")
        with tempfile.TemporaryDirectory(prefix="dragon2-leptons-") as scratch:
            run_dir = Path(keep) / name if keep else Path(scratch) / name
            txt, rec = run_dragon2(spec, run_dir)
            if keep:
                (run_dir / f"{name}.computational-run.json").write_text(json.dumps(rec, indent=1) + "\n",
                                                                         encoding="utf-8")
                (run_dir / f"{name}.spec.json").write_text(json.dumps(spec, indent=1) + "\n", encoding="utf-8")
            ek, cols = reader.read_output(txt)
        _RUNS[name] = (ek, cols, rec["artifact_id"] if keep else None)
    ek, cols, ref = _RUNS[name]
    scaled = scaled_columns(cols, point)
    preds = [prediction(obs, values_for(obs, ek, scaled), point, spec) for obs in request["observables"]]
    out = {"labels": ["synthetic", "unvalidated"], "numerical_tolerance": NUMERICAL_TOLERANCE,
           "computational_run_ref": ref}
    if "lis" in context["want"]:
        out["predictions"] = preds
    return out


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--request-list" in argv:   # a batch chunk: item k of a committed request list, with optional grid numerics
        i = argv.index("--request-list")
        try:
            j = argv.index("--item")
            items = json.loads(Path(argv[i + 1]).read_text(encoding="utf-8"))["items"]
            item = items[int(argv[j + 1])]
        except (ValueError, IndexError, KeyError, OSError) as exc:
            print(json.dumps({"status": "rejected", "error": f"--request-list LIST --item K: {exc}"}))
            return 2
        unknown = set(item.get("numerics") or {}) - set(GRID)
        if unknown:
            print(json.dumps({"status": "rejected", "error": f"numerics {sorted(unknown)}: only {sorted(GRID)}"}))
            return 2
        GRID.update({k: float(v) for k, v in (item.get("numerics") or {}).items()})
        work = next((Path(argv[k + 1]) for k in range(len(argv) - 1) if argv[k] == "--work"), None)
        if work is None:
            print(json.dumps({"status": "rejected", "error": "--request-list needs --work"}))
            return 2
        work.mkdir(parents=True, exist_ok=True)
        (work / "request.json").write_text(json.dumps(item["request"], indent=1) + "\n", encoding="utf-8")
        for flag in ("--request-list", "--item"):
            k = argv.index(flag)
            del argv[k:k + 2]
        argv += ["--request", str(work / "request.json")]
    if "--work" in argv:   # a batch job's work folder: the response and the run folders go inside it
        i = argv.index("--work")
        if i + 1 >= len(argv) or "--response" in argv or "--run-dir" in argv:
            print(json.dumps({"status": "rejected", "error": "--work needs a folder, and replaces --response and "
                                                             "--run-dir"}))
            return 2
        work = Path(argv[i + 1])
        argv[i:i + 2] = ["--response", str(work / "response.json"), "--run-dir", str(work / "runs")]
    if "--run-dir" in argv:
        i = argv.index("--run-dir")
        if i + 1 >= len(argv):
            print(json.dumps({"status": "rejected", "error": "--run-dir needs a folder"}))
            return 2
        os.environ["HEP_DRAGON2_RUN_DIR"] = argv[i + 1]
        Path(argv[i + 1]).mkdir(parents=True, exist_ok=True)
        del argv[i:i + 2]
    return provider_main(declaration(), evaluate_point, argv, description=__doc__.splitlines()[0])

if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""cr-provider/1 entrypoint of USINE: one USINE V3.5 run per parameter point, read into ratios of bin integrals.

It wraps this adapter's translator and reader (usine_translate.py translate and run_usine, usine_to_prediction.py
ratio_of_bin_integrals; no second implementation) behind the provider protocol of core/provider: a request names
parameter points in the canonical names and bins of B/C, 10Be/9Be or Be/B on the axis ekn (GeV/n) or rigidity (GV);
each point is one USINE run and gets one prediction per observable.

Transport: the request's 'transport' block (contracts ext_theory_spec.transport, r3 5.4) if given, else the built-in
DEFAULT_TRANSPORT (harmonized-v1 with the isotopic network and the isotopic ILLUSTRATIVE cross sections, equal to the
fixture tests/adapters/fixtures/cr_propagation/usine/specs/d1-isotopic.json, checked by the adapter tests). A point
overrides D0_cm2_s, delta and eta (diffusion), L_kpc (geometry), V_c_kms (convection) and V_A_kms (reacceleration, in
the transport's zone), and (work package F1):
- R_break_gv and delta_below: the transport's one low break (its s and s_convention stay); a point naming them with no
  low break, or with more than one, fails (provider-error). A point that sets delta keeps each high break's slope
  change Deltabreak = delta - delta_above of the transport block (USINE's shipped K formula and the initialisation
  files of Génolini et al. 2019 parameterize the high break by Deltabreak), so the run's delta_above is the point's
  delta minus that change; recorded in transport_substitutes.
- phi_<period>_gv: the force-field modulation potential of the observable's data period; USINE modulates each isotope
  (SolMod0DFF, Phi = |Z| phi / A, before the reader forms ratios, r3 P4) and the predictions are top-of-atmosphere
  values. At most one phi per point (one period per request); without it the values are unmodulated. This is the
  declared exception to the protocol's "providers never modulate" (contracts 3.15.0: the declaration's modulation
  block in adapter.json, contracts/schemas/cr_provider.json): the per-isotope modulation is USINE's own, the code of
  the reproduced analysis, and passed the conformance gate (tools/provider_registry.py --conformance usine, through
  isotope_tables below: USINE's SolMod0DFF output equals the plugin's force-field tool applied to USINE's own isotopic
  LIS within the declared tolerance); recorded in every modulated prediction.
- xs_norm_<proj>_<target>_<frag>, xs_slope_<proj>_<target>_<frag>, xs_threshold_<proj>_<target>_<frag>_gev (for
  example xs_norm_12C_H_11B): one production channel of USINE's own cross sections times norm, and below the threshold
  (E_k/n in GeV/n) times (E_k/n / threshold)^slope (USINE's fit-mode Norm, SlopeLE and EThresh; usine_translate.py
  production modifiers); the three are given together or not at all. Cross sections: the ILLUSTRATIVE sets of theory:cr-secondary-ratio
(usine_translate.ILLUSTRATIVE_SETS), or USINE's own cross-section files with data-normalised source abundances
('usine:<file>' names, read in place from HEP_USINE_DATA, never copied; work package B1X); a transport naming another
set fails the point with provider-error, never replaced. What USINE cannot express exactly is listed in each prediction's parameter_point.transport_substitutes;
what it cannot express at all fails the point. An observable whose isotopes are not in the network (Be/B or 10Be/9Be
with the element-level set) fails the point.
Grid: the translator's (20 E_k/n nodes per decade from below 0.8 times the lowest to above 1.25 times the highest E_k/n
the bins need; 100 Fourier-Bessel terms in the 2D model). The run is located through HEP_USINE_BIN and
HEP_USINE_DATA; without them a point fails with provider-error (R4), nothing falls back.

Values: the ratio of the bin-integrated summed numerator and denominator (r3 P2), isotopes summed at equal rigidity
on the axis rigidity and at equal E/n on the axis ekn (P3); fluxes per E_k/n from USINE's tables (P11). Unmodulated
unless the point carries phi_<period>_gv (above). Not decomposable. Labels: synthetic and unvalidated with the ILLUSTRATIVE cross sections,
unvalidated with USINE's own inputs.
Isotopic LIS (cr-flux-fits work package G3, provider version 0.4.0): with want "isotopic-lis" (listed in the
declaration's wants) a result also carries isotopic_lis, the unmodulated per-isotope tables of the same run (E_k/n
nodes and flux per E_k/n in USINE's unit, every isotope of each requested observable's numerator and denominator):
the tables isotope_tables returns for the point, built by one function (isotopic_lis), for fit-side modulation (P17:
each isotope modulated with its Z and A before the sum). core/provider refuses isotopic-lis at a point carrying a
nonzero phi_<period>_gv (the LIS is unmodulated), so these tables are never modulated.
Antiprotons (cr-flux-fits work package P1, provider version 0.5.0): with USINE's own inputs, a transport with
species.antiprotons true adds USINE's antinucleus module (usine_translate.py _antiprotons: 1H-bar from 1H and 4He on
the gas targets, USINE's XS_ANTINUC production, annihilating, non-annihilating and tertiary files, ionization and
Coulomb losses required, tertiaries on unless species.pbar_tertiaries is false, which is recorded as an
approximation). Observables: pbar, the bin-averaged antiproton flux (usine_to_prediction.flux_bin_averages; lis, or
top-of-atmosphere with phi_<period>_gv, |Z|/A = 1), and pbar/p, the ratio of the bin integrals of 1H-bar and 1H
(lis only in the declaration: a top-of-atmosphere pbar/p needs each term modulated with its own charge sign, which
the one force-field potential of a point cannot give, so it is formed fit-side, propagation_fit.py
pbar_over_p_fit_side, rules P17, P18). The isotopic_lis block then holds 1H-bar (charge -1) and 1H.
numerical_tolerance NUMERICAL_TOLERANCE (0.005): a rounded-up bound on the largest relative change of B/C (2-1000 GV)
and 10Be/9Be (0.05-10 GeV/n) bins between this grid and one with 80 nodes per decade and 200 Bessel terms (2.0e-3,
with reacceleration; VALIDATION CRPROP-B1); not a physics uncertainty.
Reading (provider 0.5.0, F1C; VALIDATION.md CRFLUX-F1C): the isotope fluxes are read from the run's ROOT plot
macros with 16 significant digits (usine_to_prediction.macro_values, checked to round to the 6-digit tables at every
node), so -2 ln L no longer carries the 6-digit rounding noise of 0.4.0 and earlier. HEP_USINE_READ=table selects the
earlier reading (6-digit tables) for comparisons only; it changes the values without changing the cache key, so use it only
with a provider cache of its own. Every prediction names its reading in observable.process.
Numerical settings (provider 0.6.0, F1C dispatch 5; VALIDATION.md CRFLUX-F1C F1C-R15): a point may carry the declared
parameters numerics_points_per_decade (energy-grid nodes per decade), numerics_eps_iterconv, numerics_eps_integr,
numerics_eps_normdata (USINE's UsineRun@Calculation tolerances) and numerics_write_digits (significant digits of every
number the translator writes); they are in the domain, so they enter the point hash and the cache key, and a raised
value can never be served for a default one or the reverse. Absent, the translator's defaults (20 per decade, 1e-6,
1e-4, 1e-10; 10 digits in the initialisation file, 7 in the modified production table). The dispatch-4 environment
override HEP_USINE_NUMERICS is refused.
Normalisation rows (provider 0.6.1, cr-flux-fits F1Cb): sources.abundances may also give rigidity groups and
normalisation rows that the translator writes into the run directory (usine_translate.py, sources.abundances 'rows:'),
so an element can be normalised to data that USINE's shipped files do not hold; the rows are part of the transport
text, so of the cache key. A transport without them translates byte-identically to 0.6.0; only the version differs.
Primary providers (provider 0.7.0, cr-flux-fits N2):
- Step 0 (r3 known issue 2): a transport whose injection items do not all state spectrum_variable is refused
  (provider-error), never defaulted; the run record carries the run's source abundances (extension
  source_abundances: the text, the normalisation groups, the pure secondaries and, with abundances as parameters,
  the reference element, each abund_<X> and the per-isotope source values written).
- Step 1: the flux observables p (1H), He, C and O, the bin-averaged flux of every isotope of the element
  (usine_to_prediction FLUXES; lis, or top-of-atmosphere with the declared force field, per isotope); the isotopes
  they need are tabulated beside the reader's set.
- Step 2: injection slopes per element (an injection item with species_group 'H' or 'He', ...) and one injection
  break {R_break_gv, delta_gamma, s} shared by every item; a point sets them with gamma_inj (the slope of every
  primary without an item of its own), gamma_inj_<X> (the item of element X), R_break_inj_gv and delta_gamma_inj (the
  transport's break; its s stays). A point naming an item or a break the transport does not have fails.
- Step 3: abund_<X>, the source abundance of element X relative to the reference element, the one element the
  transport normalises to data (usine_translate.py _apply_abundances); the transport may fix others with
  'abund:<X>=<value>,...' in sources.abundances, and the point's values win.
Dark matter and declared tables (provider 0.8.0, cr-flux-fits P2, decisions.md escalation 74): a transport with a
dark_matter block (geometry cylinder-2d only, refused in slab-1d) adds USINE's halo source of antiprotons; a point
sets its mass and annihilation rate with dm_mass_gev and dm_sigmav_cm3_s (declared parameters, so part of the point
hash and the cache key); the antiproton cross-section sets may name declared per-set tables ('declared:<sha256>:<path>')
whose digests the run record lists. A request without either translates and runs byte-identically to 0.7.0 (only the
version, so the cache key, differs).
0.8.1 (cr-flux-fits P2, decisions.md escalation 78): the DM_HALO Species line is written before ASTRO_STD's so USINE
registers the source; 0.8.0 DM results are invalid and 0.8.0 is not in REUSABLE_RUN_VERSIONS. With a declared table
and data-normalised source abundances, source_q is filled on the caller's spec before staging (escalation 85).
Kept runs (HEP_USINE_RUN_DIR): a run folder already there for the point (this version's run name, or the name a
version in REUSABLE_RUN_VERSIONS gave it, whose reader alone differs) is read again instead of running USINE when its
translation.json equals the new translation and every output its computational-run record lists has that sha256;
the prediction then names the kept run. Without HEP_USINE_BIN a point with no such run fails (R4). A folder of this
version's run name that is not reusable (an attempt interrupted before its record was written, or an output that
changed) is removed before the point is run again, so a rerun never mixes old and new outputs; the record is written
last.
Runs: each run directory (initialisation file, cross-section tables, outputs, computational-run record) is kept under
HEP_USINE_RUN_DIR/<run name> when that folder is set, and its record id is the evaluation's computational_run_ref;
otherwise the run lives in a temporary folder removed after reading and the reference is null. The run name is 'p'
plus the first 16 hex digits of the point hash, so equal requests give equal responses.

Usage:
  python3 usine_provider.py --request REQUEST.json --response RESPONSE.json [--allow-outside-validated-range]
  python3 usine_provider.py --serve [--allow-outside-validated-range]
Exit codes: 0 ok, 1 refused or every point failed, 3 some points failed, 2 unreadable request or unwritable response.
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADAPTER = HERE.parent
PLUGIN_ROOT = ADAPTER.parents[1]
sys.dont_write_bytecode = True
for entry in (str(PLUGIN_ROOT), str(HERE)):
    if entry not in sys.path:
        sys.path.insert(0, entry)
from core.provider.entrypoint import provider_main  # noqa: E402
from core.provider.hashing import point_hash  # noqa: E402

import usine_to_prediction as reader  # noqa: E402
import usine_translate as translator  # noqa: E402

PROVIDER_ID = "usine"
READING_DEFAULT = "macro"   # 0.5.0 (F1C): 16-digit plot-macro values; "table" is the 6-digit reading up to 0.4.0
# versions whose run folders hold the same USINE run (only the reader changed): 0.3.0; 0.4.0 (G3's isotopic-lis reads
# the same run, and F1C's campaigns of 2026-11-23 ran under that number with this reader)
REUSABLE_RUN_VERSIONS = ("0.3.0", "0.4.0", "0.5.0")
READING_NOTES = {"macro": "values read from USINE's ROOT plot macros with 16 significant digits, each checked to "
                          "round to the 6-digit table",
                 "table": "values read from USINE's 6-digit tables (HEP_USINE_READ=table)"}
NUMERICAL_TOLERANCE = 0.005
RUN_TIMEOUT_S = 3600.0
POINT_TARGETS = {"D0_cm2_s": ("diffusion", "D0_cm2_s"), "delta": ("diffusion", "delta"), "eta": ("diffusion", "eta"),
                 "L_kpc": ("geometry", "L_kpc"), "V_c_kms": ("convection", "V_c_kms"),
                 "V_A_kms": ("reacceleration", "V_A_kms"),
                 # provider 0.8.0 (cr-flux-fits P2, escalation 74 (1)): the dark-matter halo source of a transport with
                 # a dark_matter block (2D model only; usine_translate._dark_matter)
                 "dm_mass_gev": ("dark_matter", "mass_gev"), "dm_sigmav_cm3_s": ("dark_matter", "sigmav_cm3_s")}
DEFAULT_TRANSPORT = {
    "geometry": {"kind": "cylinder-2d", "L_kpc": 4.0, "radius_kpc": 20.0, "disc_halfwidth_pc": 100},
    "diffusion": {"form": "beta^eta (R/R0)^delta with smooth breaks", "D0_cm2_s": 3.0e28, "R0_gv": 1.0, "eta": 1.0,
                  "delta": 0.5, "breaks": []},
    "reacceleration": {"V_A_kms": 0.0, "zone": "thin-disc", "relation": "Seo-Ptuskin 1994", "w": 1.0},
    "convection": {"V_c_kms": 0.0, "dVc_dz_kms_per_kpc": 0.0},
    "losses": [],
    "decay": {"enabled": False, "lorentz_dilation": True, "ec_treatment": "fully-stripped"},
    "gas": {"model": "uniform, n_H = 1 cm^-3", "He_to_H_number": 0.1},
    "sources": {"spatial": "not fixed by harmonized-v1; each code records its choice",
                "injection": [{"species_group": "all primaries", "gamma": 2.3, "breaks": [],
                               "spectrum_variable": "kinetic_energy_per_nucleon"}],
                "abundances": "fixed by the parent list of theory:cr-secondary-ratio"},
    "cross_sections": {
        "production_set": "theory:cr-secondary-ratio models/xs-illustrative-decay.json (ILLUSTRATIVE, isotopic)",
        "inelastic_set": "theory:cr-secondary-ratio models/xs-illustrative-decay.json (ILLUSTRATIVE, isotopic)",
        "ghost_threshold": "off: ghost nuclei and tertiary chains off on both sides"},
    "species": {"network_top": "O-16", "isotopic": True},
    "family": "SLIM",
    "free": [],
}


def declaration() -> dict:
    adapter = json.loads((ADAPTER / "adapter.json").read_text(encoding="utf-8"))
    decls = adapter["provider"] if isinstance(adapter["provider"], list) else [adapter["provider"]]
    decl = dict(next(d for d in decls if d["id"] == PROVIDER_ID))
    decl.setdefault("version", adapter["version"])
    return decl


LOW_BREAK_TARGETS = ("R_break_gv", "delta_below")
PHI_NAME = re.compile(r"phi_([A-Za-z0-9]+(?:_[A-Za-z0-9]+)*)_gv")
XS_NAME = re.compile(r"xs_(norm|slope|threshold)_(\d+[A-Z][a-z]?)_(H|He)_(\d+[A-Z][a-z]?)(_gev)?")
XS_KEYS = {"norm": "norm", "slope": "slope_le", "threshold": "threshold_ekn_gev"}
ABUND_NAME = re.compile(r"abund_([A-Z][a-z]?)")
GAMMA_INJ_NAME = re.compile(r"gamma_inj(?:_([A-Z][a-z]?))?")
INJ_BREAK_TARGETS = {"R_break_inj_gv": "R_break_gv", "delta_gamma_inj": "delta_gamma"}


class PointError(ValueError):
    """A point the provider cannot turn into one USINE run (provider-error)."""


def run_options(point: dict) -> tuple[float, list[dict]]:
    """(phi in GV, production modifiers) carried by the point's phi_<period>_gv and xs_* parameters."""
    phis = [name for name in point if PHI_NAME.fullmatch(name)]
    if len(phis) > 1:
        raise PointError(f"one modulation period per request, the point carries {sorted(phis)}")
    channels: dict = {}
    for name, value in point.items():
        m = XS_NAME.fullmatch(name)
        if not m:
            continue
        if (m.group(1) == "threshold") != bool(m.group(5)):
            raise PointError(f"{name}: the threshold is xs_threshold_<channel>_gev, norm and slope have no unit suffix")
        channel = f"{m.group(2)}+{m.group(3)}->{m.group(4)}"
        channels.setdefault(channel, {"channel": channel})[XS_KEYS[m.group(1)]] = float(value)
    mods = []
    for channel, mod in sorted(channels.items()):
        missing = [k for k in XS_KEYS.values() if k not in mod]
        if missing:
            raise PointError(f"production channel {channel}: give xs_norm, xs_slope and xs_threshold together "
                             f"(missing {missing}); nothing is defaulted")
        mods.append(mod)
    return (float(point[phis[0]]) if phis else 0.0), mods


def transport_for(request: dict, point: dict) -> tuple[dict, list[str]]:
    """The request's transport (or DEFAULT_TRANSPORT) with the point's transport values written into their blocks,
    and the notes of what the point changed beyond a plain value (for transport_substitutes)."""
    transport = copy.deepcopy(request.get("transport") or DEFAULT_TRANSPORT)
    notes: list[str] = []
    breaks = transport.get("diffusion", {}).get("breaks") or []
    if "delta" in point:
        for brk in breaks:
            if isinstance(brk, dict) and brk.get("kind") == "high" and "delta_above" in brk:
                change = float(transport["diffusion"]["delta"]) - float(brk["delta_above"])
                brk["delta_above"] = float(point["delta"]) - change
                notes.append(f"high break at {brk.get('R_break_gv')} GV: slope change Deltabreak = {change:.10g} of the "
                             f"transport block kept, delta_above = point delta - Deltabreak = {brk['delta_above']:.10g}")
    for name, value in point.items():
        if name in POINT_TARGETS:
            block, key = POINT_TARGETS[name]
            if block == "dark_matter" and not isinstance(transport.get("dark_matter"), dict):
                raise PointError(f"{name}: the transport has no dark_matter block (provider 0.8.0: a dark-matter "
                                 "source is declared in the transport, 2D model only)")
            transport.setdefault(block, {})[key] = float(value)
        elif name in LOW_BREAK_TARGETS:
            lows = [b for b in breaks if isinstance(b, dict) and b.get("kind") == "low"]
            if len(lows) != 1:
                raise PointError(f"{name}: the transport block has {len(lows)} low breaks, the point can set only one")
            lows[0][name] = float(value)
        elif GAMMA_INJ_NAME.fullmatch(name):
            group = GAMMA_INJ_NAME.fullmatch(name).group(1)
            inj = (transport.get("sources") or {}).get("injection") or []
            items = [i for i in inj if isinstance(i, dict) and ((i.get("species_group") == group) if group else
                                                                 i.get("species_group") not in
                                                                 translator.SYMBOLS)]
            if len(items) != 1:
                raise PointError(f"{name}: the transport has {len(items)} injection items "
                                 + (f"for species_group {group!r}" if group else "without an element species_group"))
            items[0]["gamma"] = float(value)
        elif name in INJ_BREAK_TARGETS:
            inj = (transport.get("sources") or {}).get("injection") or []
            brks = [b for i in inj if isinstance(i, dict) for b in (i.get("breaks") or [])]
            if not inj or len(brks) != len(inj):
                raise PointError(f"{name}: every injection item of the transport must carry the injection break")
            for b in brks:
                b[INJ_BREAK_TARGETS[name]] = float(value)
        elif not (PHI_NAME.fullmatch(name) or XS_NAME.fullmatch(name) or name in NUMERICS_PARAMETERS
                  or ABUND_NAME.fullmatch(name)):
            raise PointError(f"parameter {name!r} is not read by this provider")
    return transport, notes


def point_abundances(point: dict) -> dict:
    """{element: value} of the point's abund_<X> parameters (N2 step 3)."""
    return {ABUND_NAME.fullmatch(n).group(1): float(v) for n, v in point.items() if ABUND_NAME.fullmatch(n)}


def flux_isotopes(observables: list[dict]) -> list[str]:
    """The isotopes the requested primary fluxes need beside the reader's tabulated set (N2 step 1)."""
    return sorted({iso for obs in observables if obs["id"] in reader.PRIMARY_FLUXES
                   for iso in reader.FLUXES[obs["id"]][0]})


def ekn_range(observables: list[dict], species) -> tuple[float, float]:
    """(lowest, highest) E_k/n in GeV/n that every requested bin of every isotope involved needs."""
    lo, hi = float("inf"), 0.0
    for obs in observables:
        num, den = reader.present(obs["id"], species)
        edges = [float(obs["bins"][0][0])] + [float(b) for _, b in obs["bins"]]
        for nuclide in num + den:
            z, a = reader.charge_and_mass(nuclide)
            lims = edges if obs["axis"] == "ekn" else [reader.ekn_from_rigidity(r, z, a) for r in edges]
            lo, hi = min(lo, lims[0]), max(hi, lims[-1])
    return lo, hi


def reading() -> str:
    value = os.environ.get("HEP_USINE_READ") or READING_DEFAULT
    if value not in reader.READINGS:
        raise RuntimeError(f"HEP_USINE_READ={value!r}: one of {reader.READINGS}")
    return value


# F1C dispatch 5 (provider 0.6.0, VALIDATION.md CRFLUX-F1C F1C-R15): the run's numerical settings are declared point
# parameters (in the domain, so part of the point hash and the cache key); absent, the translator's defaults
NUMERICS_PARAMETERS = {"numerics_points_per_decade": ("points_per_decade", None),
                       "numerics_eps_iterconv": ("usine_tolerances", "EPS_ITERCONV"),
                       "numerics_eps_integr": ("usine_tolerances", "EPS_INTEGR"),
                       "numerics_eps_normdata": ("usine_tolerances", "EPS_NORMDATA"),
                       "numerics_write_digits": ("write_digits", None)}


def numerics(point: dict) -> dict:
    """The translator options of the point's numerics_* parameters ({} for none). The dispatch-4 environment override
    HEP_USINE_NUMERICS (values without a cache key of their own) is refused from 0.6.0 on."""
    if os.environ.get("HEP_USINE_NUMERICS", "").strip():
        raise PointError("HEP_USINE_NUMERICS is not read from provider 0.6.0 on: give numerics_* point parameters, "
                         "which are part of the cache key")
    kw: dict = {}
    for name, (option, key) in NUMERICS_PARAMETERS.items():
        if name not in point:
            continue
        v = float(point[name])
        if option == "usine_tolerances":
            kw.setdefault("tolerances", {})[key] = v
        else:
            if v != int(v):
                raise PointError(f"{name} = {point[name]!r}: an integer")
            kw[option] = int(v)
    return kw


def point_spec(transport: dict, name: str, observables: list[dict], phi_gv: float = 0.0,
               modifiers: list | None = None, numerics_kw: dict | None = None, abundances: dict | None = None) -> dict:
    """The translation of one point (no run)."""
    extra = {"extra_species": flux_isotopes(observables)} if flux_isotopes(observables) else {}
    if abundances:
        extra["abundances"] = abundances
    probe = translator.translate(transport, name, (1.0, 10.0), **extra)
    lo, hi = ekn_range(observables, probe["species"])
    if phi_gv:   # the force field reads the LIS at E_k/n + |Z| phi / A (at most phi per nucleon): cover it
        hi += phi_gv
    return translator.translate(transport, name, (lo, hi), phi_gv=phi_gv, production_modifiers=modifiers,
                                **(numerics_kw or {}), **extra)


def run_point(transport: dict, name: str, observables: list[dict], run_dir: Path, phi_gv: float = 0.0,
              modifiers: list | None = None, numerics_kw: dict | None = None,
              abundances: dict | None = None) -> tuple[dict, dict, dict]:
    """Translate and run one point; (spec, run result, isotope tables, modulated at phi_gv). Raises on any failure
    (R4)."""
    binary, data_path = os.environ.get("HEP_USINE_BIN"), os.environ.get("HEP_USINE_DATA")
    if not (binary and Path(binary).is_file() and os.access(binary, os.X_OK)):
        raise RuntimeError("USINE executable not found: set HEP_USINE_BIN (missing tool, R4)")
    if not (data_path and Path(data_path).is_dir()):
        raise RuntimeError("USINE inputs folder not found: set HEP_USINE_DATA (missing tool, R4)")
    spec = point_spec(transport, name, observables, phi_gv, modifiers, numerics_kw, abundances)
    result = translator.run_usine(spec, run_dir, Path(binary), Path(data_path), RUN_TIMEOUT_S)
    if not result["ok"]:
        raise RuntimeError(f"USINE run failed (exit {result['exit_status']}): {result['log_tail'][-400:]}")
    return spec, result, reader.read_run(Path(run_dir) / "out", spec["model"], spec["species"], phi_gv, reading())


def _comparable(spec: dict) -> dict:
    return {k: v for k, v in spec.items() if k not in ("name", "source_q")}   # source_q: filled at prepare (N2)


def kept_run(keep: Path, names: list[str], spec: dict, phi_gv: float):
    """(run folder, computational-run record, tables) of a kept run of this translation, or None."""
    for name in names:
        run_dir = Path(keep) / name
        try:
            kept_spec = json.loads((run_dir / "translation.json").read_text(encoding="utf-8"))
            rec = json.loads((run_dir / f"{name}.computational-run.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if _comparable(kept_spec) != _comparable(json.loads(json.dumps(spec))):
            continue
        hashes = (rec.get("extension") or {}).get("output_hashes") or {}
        if "failed" in (rec.get("status") or []) or not hashes or any(
                not (run_dir / rel).is_file() or translator.sha256(run_dir / rel) != h for rel, h in hashes.items()):
            continue
        tables = reader.read_run(run_dir / "out", kept_spec["model"], kept_spec["species"], phi_gv, reading())
        return run_dir, rec, kept_spec, tables
    return None


def isotopic_lis(observables: list[dict], species, tables: dict) -> dict:
    """The isotopic_lis block (cr-provider/1, G3) of one run: every isotope of each observable's numerator and
    denominator with its charge, mass number, E_k/n nodes and flux, and each observable's terms in request order. The
    same tables as isotope_tables' "isotopes" for the same run."""
    isotopes, terms = {}, []
    for obs in observables:
        num, den = reader.present(obs["id"], species)
        terms.append({"id": obs["id"], "numerator": list(num), "denominator": list(den)})
        for nuclide in num + den:
            z, a = reader.charge_and_mass(nuclide)
            isotopes[nuclide] = {"charge": z, "mass_number": a, "ekn": [float(x) for x in tables[nuclide][0]],
                                 "flux": [float(x) for x in tables[nuclide][1]]}
    return {"variable": "kinetic_energy_per_nucleon", "unit": "GeV/n", "flux_unit": reader.FLUX_UNIT,
            "isotopes": isotopes, "observables": terms}


def evaluate_point(request: dict, point: dict, context: dict) -> dict:
    transport, notes = transport_for(request, point)
    phi_gv, modifiers = run_options(point)
    num = numerics(point)
    abund = point_abundances(point)
    name = "p" + point_hash(request.get("transport"), request["provider"], request["provider_version"], point)[:16]
    keep = os.environ.get("HEP_USINE_RUN_DIR")
    how = reading()
    with tempfile.TemporaryDirectory(prefix="usine-provider-") as scratch:
        found = None
        if keep:
            spec = point_spec(transport, name, request["observables"], phi_gv, modifiers, num, abund)
            spec["substitutes"] = notes + spec["substitutes"]
            names = [name] + ["p" + point_hash(request.get("transport"), request["provider"], v, point)[:16]
                              for v in REUSABLE_RUN_VERSIONS if v != request["provider_version"]]
            found = kept_run(Path(keep), names, spec, phi_gv)
        if found is not None:
            run_dir, rec, spec, tables = found
        else:
            run_dir = Path(keep) / name if keep else Path(scratch) / name
            if keep and run_dir.exists():   # a leftover of an interrupted attempt: never mixed with a new run
                shutil.rmtree(run_dir)
            spec, result, tables = run_point(transport, name, request["observables"], run_dir, phi_gv, modifiers,
                                             num, abund)
            spec["substitutes"] = notes + spec["substitutes"]
            rec = translator.record(spec, result, Path(os.environ["HEP_USINE_BIN"]))
            if keep:   # the record last: a folder without it is never reused
                (run_dir / "translation.json").write_text(json.dumps(spec, indent=1) + "\n", encoding="utf-8")
                (run_dir / f"{name}.computational-run.json").write_text(json.dumps(rec, indent=1) + "\n",
                                                                       encoding="utf-8")
        predictions = []
        for obs in request["observables"]:
            edges = [float(obs["bins"][0][0])] + [float(b) for _, b in obs["bins"]]
            values = (reader.flux_bin_averages(tables, obs["id"], edges, obs["axis"]) if obs["id"] in reader.FLUXES
                      else reader.ratio_of_bin_integrals(tables, obs["id"], edges, obs["axis"]))
            pred = reader.prediction(obs["id"], obs["axis"], edges, values, point, spec)
            pred["observable"]["process"] += f"; {READING_NOTES[how]}"
            predictions.append(pred)
    labels = ["unvalidated"] if spec.get("mode") == "usine-inputs" else ["synthetic", "unvalidated"]
    out = {"labels": labels, "numerical_tolerance": NUMERICAL_TOLERANCE,
           "computational_run_ref": rec["artifact_id"] if keep else None}
    if "lis" in context["want"]:
        out["predictions"] = predictions
    if "isotopic-lis" in context["want"]:
        out["isotopic_lis"] = isotopic_lis(request["observables"], spec["species"], tables)
    return out


def isotope_tables(request: dict, point: dict) -> dict:
    """Conformance hook of the declared modulation (contracts 3.15.0; tools/provider_registry.py --conformance): one
    USINE run at the point, as evaluate_point makes it, and the per-isotope tables of the requested observables:
    {"phi_gv": phi (0 without a phi_<period>_gv), "isotopes": {nuclide: {"charge", "mass_number", "ekn", "flux"}},
    "substitutes": [...]}. With a phi the tables are USINE's SolMod0DFF output (first column the top-of-atmosphere
    E_k/n), without one the local interstellar fluxes. The run lives in a temporary folder."""
    transport, notes = transport_for(request, point)
    phi_gv, modifiers = run_options(point)
    num = numerics(point)
    abund = point_abundances(point)
    name = "c" + point_hash(request.get("transport"), request["provider"], request["provider_version"], point)[:16]
    with tempfile.TemporaryDirectory(prefix="usine-conformance-") as scratch:
        spec, _, tables = run_point(transport, name, request["observables"], Path(scratch) / name, phi_gv, modifiers,
                                    num, abund)
    isotopes = isotopic_lis(request["observables"], spec["species"], tables)["isotopes"]
    return {"phi_gv": phi_gv, "isotopes": isotopes, "substitutes": notes + list(spec["substitutes"])}


def main(argv=None) -> int:
    return provider_main(declaration(), evaluate_point, argv, description=__doc__.splitlines()[0])


if __name__ == "__main__":
    sys.exit(main())

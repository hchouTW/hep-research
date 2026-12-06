#!/usr/bin/env python3
"""Solar modulation model library: force field, energy-dependent force field and charge-sign-dependent forms.

Purpose: one tool, one contract (contracts/tool_contracts/solar_modulation_models.json) for every fit-side solar
modulation model of the plugin (cr-flux-fits plan r15, card M1). A model maps an isotope's local interstellar spectrum
(LIS) to its top-of-atmosphere (TOA) flux at 1 AU. Every model here is a force field (Gleeson and Axford 1968) whose
potential is replaced by an effective potential phi_eff at the TOA point; the force field itself is the existing
hep-measurement script solar_modulation_force_field.py, whose force_field() function is called, not rewritten.
<plugin root>/skills/hep-theory/references/solar-modulation-models.md lists the models; the derivation records, unit
checks and limit tests are in the heliospheric-modulation theory-domain profile listed in
<plugin root>/profiles/registry.json (its derivations folder).

Models (--model; parameters with --param NAME=VALUE, every one required, GV unless stated):
  force-field          phi_eff = phi_gv. The plain force field.
  energy-dependent-ff  Corti et al. 2016 (ApJ 829, 8; arXiv:1511.08790), Sec. 3, Eq. (7): phi_eff = phi(T) with
                       phi = phi_L = low_energy_phi_gv for T < T_L, phi_H = high_energy_phi_gv for T > T_H, and
                       phi_L + (phi_H - phi_L) t^2 (3 - 2 t), t = (T - T_L) / (T_H - T_L), in between; T_L = 0.125
                       GeV and T_H = 4.65 GeV fixed (not parameters, as in the paper). T is the kinetic energy of the
                       nucleus at TOA (its Eq. (1)); the paper fits protons only, so another species is outside its
                       validated use and carries the note "outside-validated-species".
  cholis2016           Cholis, Hooper and Linden 2016 (PRD 93, 043016; arXiv:1511.01507v3), Eq. (12) (= Eq. (2)):
                       phi_eff = phi0_gv (B / 4 nT) + phi1_gv H(-qA) (B / 4 nT) (1 + (R/R0)^2) / (beta (R/R0)^3)
                       (alpha / (pi/2))^4, R0 = R0_mod_gv; inputs --field-strength (B, field at Earth, nT), --tilt-deg
                       (alpha, current-sheet tilt, degrees, 0-90), --polarity (sign of A), --charge-sign (sign of q),
                       --rigidity-side (required). The paper names R and beta "the rigidity and velocity of the CR"
                       without saying which side; Table II tabulates Phi against its argument R and cannot tell the
                       two readings apart (it does support beta of the proton mass). So the side is a model
                       alternative (P25): toa reads R and beta at the TOA point; lis reads them at the LIS energy,
                       solving T_LIS = T + |Z| Phi(R(T_LIS)) (unique root: Phi falls with R). The two agree at high R
                       and differ strongly near 1 GV for qA < 0. |B| must lie in 0.5-50 nT. Applicable for R >~ R0
                       (paper, after Eq. (7)): a point read below R0 carries the note "below-R0".
  cholis2016-per-period  the same rigidity and charge dependence with the period's two amplitudes free (for fits that
                       give each period its own parameters, P18): phi_eff = phi_gv + H(-qA) drift_gv (1 + (R/R0)^2) /
                       (beta (R/R0)^3), R0 = R0_mod_gv; inputs --polarity, --charge-sign. In cholis2016 terms phi_gv =
                       phi0 B / 4 nT and drift_gv = phi1 (B / 4 nT) (alpha / (pi/2))^4; also --rigidity-side.
  Kuhlen and Mertsch 2019 (extended force field with drifts): optional in M1, not implemented.
The charge-dependent models (cholis2016, cholis2016-per-period) need --charge-sign, --polarity and --rigidity-side;
H(-qA) is 1 when the two signs differ (qA < 0) and 0 otherwise. Every model reduces to the force field:
energy-dependent-ff with low_energy_phi_gv = high_energy_phi_gv, the Cholis forms with qA > 0 or phi1_gv (drift_gv)
= 0.

Subcommands:
  modulate  one model at one or more TOA points of one isotope: --energy X [X ...] in --energy-kind (Ek_total GeV,
            Ek_per_nucleon GeV/n with --mass-number, rigidity GV), --mass (GeV, whole nucleus), --charge (|Z|), a LIS
            (--lis-normalization and --lis-index, or --lis-table {"variable": <kind>, "points": [[x, flux], ...]},
            log-log interpolated, never extrapolated). One energy: the force-field script's output fields plus model,
            parameters, phi_effective_gv; several: the same per point under "points".
  inputs    heliospheric inputs per Bartels rotation for cholis2016: the tilt-angle and field series (daily CSV) are
            averaged over each rotation shifted earlier by --helio-lag-days through
            <plugin root>/skills/hep-theory/scripts/bartels_rotation.py average (run as a process, its documented CLI),
            with --min-coverage; output "heliosphere": {"br<NNNN>": {"b_tot_nt", "tilt_deg", "polarity"}} in the form
            propagation_fit.py reads (modulation.heliosphere), plus each rotation's coverage. The polarity is given
            (--polarity, one epoch per call: polarity epochs are segmented by the caller, P18), never inferred. This is
            a one-rotation average with one whole-day lag, shared by both charge signs: the paper's sign-dependent
            windows (the 3 months before the data for qA > 0, 3-12 months for qA < 0; Sec. IV) are not implemented,
            and one (B, alpha) for both signs of a p-bar/p ratio is an approximation.
  models    the model declarations: parameters with units, inputs, charge_dependent, source and equation.
Status: --status (default unvalidated; one of the core artifact_statuses) is echoed as status.
Exit codes: 0 ok; 1 the computation failed; 2 usage or invalid input (NaN, inf, an unknown or missing parameter, a
point that needs the LIS outside its table): one JSON object with status failed and error_kind invalid-input on stdout;
3 incomplete (inputs: a rotation below --min-coverage).
Run: python3 <plugin root>/skills/hep-measurement/scripts/solar_modulation_models.py modulate --model cholis2016
       --energy 1.0 --energy-kind rigidity --mass 0.938272 --charge 1 --charge-sign neg --polarity pos
       --field-strength 5.3 --tilt-deg 67.3 --rigidity-side toa --param phi0_gv=0.35 --param phi1_gv=3.9
       --param R0_mod_gv=0.5
       --lis-normalization 1e4 --lis-index 2.7
     python3 <plugin root>/skills/hep-measurement/scripts/solar_modulation_models.py models
Standard library only.
"""
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import functools
import json
import math
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[2]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(HERE))
import solar_modulation_force_field as ff  # noqa: E402  (the force field itself: called, never rewritten)
from core import constants  # noqa: E402

BARTELS = PLUGIN / "skills" / "hep-theory" / "scripts" / "bartels_rotation.py"
CHARGE_SIGNS = ("pos", "neg")
INPUT_FLAGS = {"b_tot_nt": "--field-strength", "tilt_deg": "--tilt-deg", "polarity": "--polarity",
               "charge_sign": "--charge-sign", "rigidity_side": "--rigidity-side"}   # the option of each model input
RIGIDITY_SIDES = ("toa", "lis")   # where R and beta of Cholis Eq. (12) are read; the paper does not say (P25)
CORTI_T_LOW_GEV = 0.125    # Corti et al. 2016, Sec. 3, below Table 2: T_L fixed at 0.125 GeV
CORTI_T_HIGH_GEV = 4.65    # ... and T_H at 4.65 GeV
CHOLIS_FIELD_REFERENCE = 4.0      # Cholis et al. 2016, Eq. (12): |B_tot| / 4 nT
CHOLIS_TILT_REF_DEG = 90.0  # alpha / (pi / 2), alpha in degrees
FIELD_PLAUSIBLE_RANGE = (0.5, 50.0)   # |B| at Earth; the paper quotes ~4-8 nT monthly (Sec. II): catches a value in T or G
PROTON_MASS_GEV = constants.constant("proton_mass_energy", unit="GeV").value   # core/constants (CODATA); Corti
# et al. fit protons only, and a mass more than 1e-3 away from it gets the note outside-validated-species

MODELS = {
    "force-field": {
        "parameters": {"phi_gv": "GV"}, "inputs": [], "charge_dependent": False,
        "source": "Gleeson and Axford, ApJ 154 (1968) 1011, Eqs. (13)-(16), through solar_modulation_force_field.py",
        "equation": "phi_eff = phi_gv"},
    "energy-dependent-ff": {
        "parameters": {"low_energy_phi_gv": "GV", "high_energy_phi_gv": "GV"}, "inputs": [], "charge_dependent": False,
        "fixed": {"T_L_gev": CORTI_T_LOW_GEV, "T_H_gev": CORTI_T_HIGH_GEV},
        "source": "Corti, Bindi, Consolandi and Whitman, ApJ 829 (2016) 8, arXiv:1511.08790v1, Sec. 3, Eq. (7)",
        "equation": "phi_eff = phi_low (T < T_L); phi_low + (phi_high - phi_low) t^2 (3 - 2t), t = (T - T_L)/(T_H - "
                    "T_L) (T_L <= T <= T_H); phi_high (T > T_H); T the TOA kinetic energy of the nucleus (Eq. (1))"},
    "cholis2016": {
        "parameters": {"phi0_gv": "GV", "phi1_gv": "GV", "R0_mod_gv": "GV"},
        "inputs": ["b_tot_nt", "tilt_deg", "polarity", "charge_sign", "rigidity_side"], "charge_dependent": True,
        "source": "Cholis, Hooper and Linden, PRD 93 (2016) 043016, arXiv:1511.01507v3, Eq. (12) (= Eq. (2))",
        "equation": "phi_eff = phi0 (B/4 nT) + phi1 H(-qA) (B/4 nT) (1 + (R/R0)^2) / (beta (R/R0)^3) "
                    "(alpha/(pi/2))^4; R, beta at TOA (rigidity_side toa) or at the LIS (lis: T_LIS = T + |Z| "
                    "Phi(R(T_LIS)), solved self-consistently)"},
    "cholis2016-per-period": {
        "parameters": {"phi_gv": "GV", "drift_gv": "GV", "R0_mod_gv": "GV"},
        "inputs": ["polarity", "charge_sign", "rigidity_side"], "charge_dependent": True,
        "source": "Cholis, Hooper and Linden 2016, Eq. (12), with phi_gv = phi0 B/4 nT and drift_gv = phi1 (B/4 nT) "
                  "(alpha/(pi/2))^4 free per period",
        "equation": "phi_eff = phi_gv + drift_gv H(-qA) (1 + (R/R0)^2) / (beta (R/R0)^3); R, beta at TOA or at the "
                    "LIS (rigidity_side), as cholis2016"},
}


def corti_phi(t_kin_gev: float, phi_low: float, phi_high: float) -> float:
    """Corti et al. 2016 Eq. (7): the energy-dependent potential at the TOA kinetic energy T (GeV)."""
    if t_kin_gev < CORTI_T_LOW_GEV:
        return phi_low
    if t_kin_gev > CORTI_T_HIGH_GEV:
        return phi_high
    t = (t_kin_gev - CORTI_T_LOW_GEV) / (CORTI_T_HIGH_GEV - CORTI_T_LOW_GEV)
    return phi_low + (phi_high - phi_low) * t * t * (3.0 - 2.0 * t)


def drift_shape(rigidity_gv: float, beta: float, r0_gv: float) -> float:
    """(1 + (R/R0)^2) / (beta (R/R0)^3) of Cholis et al. 2016 Eq. (12), dimensionless."""
    x = rigidity_gv / r0_gv
    return (1.0 + x * x) / (beta * x ** 3)


def opposite_signs(charge_sign: str, polarity: str) -> bool:
    """H(-qA) = 1 when the particle's charge sign and the field polarity A differ (qA < 0)."""
    return charge_sign != polarity


def effective_phi(model: str, params: dict, ek_toa: float, mass: float, charge: int, inputs: dict) -> float:
    """phi_eff (GV) of a model at a TOA point of total kinetic energy ek_toa (GeV) of a nucleus (mass GeV, |Z|)."""
    if model == "force-field":
        return params["phi_gv"]
    if model == "energy-dependent-ff":
        return corti_phi(ek_toa, params["low_energy_phi_gv"], params["high_energy_phi_gv"])
    p = math.sqrt(ek_toa * (ek_toa + 2.0 * mass))          # momentum, GeV
    rigidity, beta = p / charge, p / (ek_toa + mass)        # GV, 1
    h = 1.0 if opposite_signs(inputs["charge_sign"], inputs["polarity"]) else 0.0
    if model == "cholis2016":
        g = inputs["b_tot_nt"] / CHOLIS_FIELD_REFERENCE
        f = (inputs["tilt_deg"] / CHOLIS_TILT_REF_DEG) ** 4
        return params["phi0_gv"] * g + params["phi1_gv"] * h * g * drift_shape(rigidity, beta, params["R0_mod_gv"]) * f
    if model == "cholis2016-per-period":
        return params["phi_gv"] + params["drift_gv"] * h * drift_shape(rigidity, beta, params["R0_mod_gv"])
    raise ValueError(f"unknown model {model!r}")


def solve_phi(model: str, params: dict, ek_toa: float, mass: float, charge: int, inputs: dict) -> tuple[float, float]:
    """(phi_eff in GV, the kinetic energy in GeV at which R and beta were read). rigidity_side lis (Cholis models)
    solves
    T_LIS = T + |Z| Phi(R(T_LIS)) by bisection: Phi falls with R, so g(x) = x - T - |Z| Phi(x) rises and its root in
    [T, T + |Z| Phi(T)] is unique (g(T) <= 0 <= g(T + |Z| Phi(T))). Every other case reads at the TOA energy."""
    if inputs.get("rigidity_side") != "lis":
        return effective_phi(model, params, ek_toa, mass, charge, inputs), ek_toa
    lo, hi = ek_toa, ek_toa + charge * effective_phi(model, params, ek_toa, mass, charge, inputs)
    for _ in range(400):
        if hi - lo <= 1e-15 * hi:
            break
        mid = 0.5 * (lo + hi)
        if mid - ek_toa - charge * effective_phi(model, params, mid, mass, charge, inputs) > 0:
            hi = mid
        else:
            lo = mid
    root = 0.5 * (lo + hi)
    return (root - ek_toa) / charge, root


def check_model(model: str, params: dict, inputs: dict) -> tuple[dict, dict]:
    """(parameters, inputs) of a model, validated: every parameter given and finite (potentials >= 0, R0 > 0), no
    unknown one; the inputs the model needs given (B > 0 nT, tilt in [0, 90] degrees, signs pos or neg)."""
    if model not in MODELS:
        raise ValueError(f"model must be one of {sorted(MODELS)}")
    decl = MODELS[model]
    unknown = sorted(set(params) - set(decl["parameters"]))
    missing = sorted(set(decl["parameters"]) - set(params))
    if unknown or missing:
        raise ValueError(f"model {model} takes the parameters {sorted(decl['parameters'])}"
                         + (f"; unknown {unknown}" if unknown else "") + (f"; missing {missing}" if missing else ""))
    out = {}
    for name, value in params.items():
        out[name] = ff._finite(value, name, allow_zero=name != "R0_mod_gv")
    used = {}
    for name in decl["inputs"]:
        value = inputs.get(name)
        if value is None:
            raise ValueError(f"model {model} is charge dependent and needs {INPUT_FLAGS[name]}"
                             if name in ("charge_sign", "polarity") else
                             f"model {model} needs {INPUT_FLAGS[name]} (one of {list(RIGIDITY_SIDES)}: the paper does "
                             "not say where R and beta are read, a model alternative)" if name == "rigidity_side" else
                             f"model {model} needs {INPUT_FLAGS[name]}")
        if name in ("charge_sign", "polarity"):
            if value not in CHARGE_SIGNS:
                raise ValueError(f"{name} must be one of {list(CHARGE_SIGNS)}")
            used[name] = value
        elif name == "rigidity_side":
            if value not in RIGIDITY_SIDES:
                raise ValueError(f"rigidity_side must be one of {list(RIGIDITY_SIDES)}")
            used[name] = value
        elif name == "b_tot_nt":
            used[name] = ff._finite(value, name, allow_zero=False)
            if not FIELD_PLAUSIBLE_RANGE[0] <= used[name] <= FIELD_PLAUSIBLE_RANGE[1]:
                raise ValueError(f"b_tot_nt {used[name]!r} lies outside the plausible field at Earth "
                                 f"[{FIELD_PLAUSIBLE_RANGE[0]:g}, {FIELD_PLAUSIBLE_RANGE[1]:g}] nT: give it in nT, not T or G")
        else:
            used[name] = ff._finite(value, name)
            if used[name] > CHOLIS_TILT_REF_DEG:
                raise ValueError("tilt_deg must lie in [0, 90] degrees")
    extra = sorted(k for k, v in inputs.items() if v is not None and k not in decl["inputs"])
    if extra:
        raise ValueError(f"model {model} takes no {', '.join(INPUT_FLAGS[k] for k in extra)}")
    return out, used


def modulate_point(model, params, inputs, value, kind, mass, charge, lis, mass_number=None) -> dict:
    """One TOA point: phi_eff from the model, then the force field of solar_modulation_force_field.py at phi_eff."""
    ek = ff.to_total_kinetic(ff._finite(value, "energy", allow_zero=False), kind, mass, charge, mass_number)
    phi_eff, ek_read = solve_phi(model, params, ek, mass, charge, inputs)
    if not math.isfinite(phi_eff) or phi_eff < 0:
        raise ValueError(f"the effective potential {phi_eff!r} GV is not finite and nonnegative at {value:g}")
    out = ff.force_field(value, kind, mass, charge, phi_eff, "modulate", lis, None, mass_number)
    out["phi_effective_gv"] = phi_eff
    notes = []
    if MODELS[model]["charge_dependent"]:
        p = math.sqrt(ek * (ek + 2.0 * mass))
        out["rigidity_toa_gv"] = p / charge
        out["rigidity_side"] = inputs["rigidity_side"]
        out["rigidity_read_gv"] = math.sqrt(ek_read * (ek_read + 2.0 * mass)) / charge
        out["qa_negative"] = opposite_signs(inputs["charge_sign"], inputs["polarity"])
        if out["rigidity_read_gv"] < params["R0_mod_gv"]:
            notes.append("below-R0: R < R0, where the paper expects the rigidity-dependent term not to apply "
                         "(Cholis et al. 2016, after Eq. (7))")
    if model == "energy-dependent-ff" and (charge != 1 or abs(mass / PROTON_MASS_GEV - 1.0) > 1e-3):
        notes.append("outside-validated-species: Corti et al. 2016 fit protons only; phi(T) is read here at the "
                     "nucleus's total TOA kinetic energy (their Eq. (1)), an extrapolation")
    if notes:
        out["note"] = "; ".join(notes)
    return out


def _param(text: str) -> tuple[str, float]:
    name, sep, value = text.partition("=")
    if not sep or not name:
        raise ValueError(f"--param takes NAME=VALUE, got {text!r}")
    try:
        number = float(value)
    except ValueError:
        raise ValueError(f"--param {name}: {value!r} is not a number") from None
    return name, number


def run_modulate(args) -> dict:
    mass = ff._finite(args.mass, "mass", allow_zero=False)
    charge = ff._validate_charge(args.charge)
    if args.mass_number is not None and (args.mass_number < charge or args.mass_number <= 0):
        raise ValueError("mass_number must be a positive integer of at least charge")
    params = dict(_param(t) for t in (args.param or []))
    if len(params) != len(args.param or []):
        raise ValueError("a parameter is given twice")
    inputs = {"b_tot_nt": args.b_tot_nt, "tilt_deg": args.tilt_deg, "polarity": args.polarity,
              "charge_sign": args.charge_sign, "rigidity_side": args.rigidity_side}
    params, inputs = check_model(args.model, params, inputs)
    if args.lis_table and (args.lis_normalization is not None or args.lis_index is not None):
        raise ValueError("give --lis-table or the power-law parameters, not both")
    if not args.lis_table and (args.lis_normalization is None or args.lis_index is None):
        raise ValueError("modulate requires --lis-normalization and --lis-index (or --lis-table)")
    if args.lis_table:
        lis_desc = {"lis_table": args.lis_table}
    else:
        if not math.isfinite(args.lis_index):
            raise ValueError("lis_index must be a finite number")
        lis_desc = {"lis_normalization": ff._finite(args.lis_normalization, "lis_normalization", allow_zero=False),
                    "lis_index": args.lis_index}
    lis_flux = (ff.load_lis_table(args.lis_table, args.energy_kind) if args.lis_table else
                functools.partial(ff.power_law_lis, normalization=lis_desc.get("lis_normalization"),
                                  index=args.lis_index))
    points = [modulate_point(args.model, params, inputs, e, args.energy_kind, mass, charge, lis_flux, args.mass_number)
              for e in args.energy]
    head = {"method": f"solar modulation model {args.model} (force field at the model's effective potential, "
                      "solar_modulation_force_field.py)", "model": args.model,
            "charge_dependent": MODELS[args.model]["charge_dependent"], "parameters": params, "model_inputs": inputs,
            **lis_desc}
    if len(points) == 1:
        return {**head, **points[0]}
    return {**head, "points": points}


def run_inputs(args) -> tuple[dict, int]:
    """Rotation averages of the tilt angle and the field through bartels_rotation.py average, with the lag."""
    if args.polarity not in CHARGE_SIGNS:
        raise ValueError(f"polarity must be one of {list(CHARGE_SIGNS)}")
    if not math.isfinite(args.helio_lag_days) or args.helio_lag_days != int(args.helio_lag_days):
        raise ValueError("helio_lag_days must be a whole number of days (bartels_rotation.py average)")
    rot = (["--rotation", *map(str, args.rotation)] if args.rotation else
           ["--range", *map(str, args.range)] if args.range else None)
    if rot is None:
        raise ValueError("give --rotation N [...] or --range N M")
    series = {}
    worst = 0
    for name, path, column in (("tilt_deg", args.tilt_series, args.tilt_column),
                               ("b_tot_nt", args.field_series, args.field_column)):
        if not Path(path).is_file():
            raise ValueError(f"{name} series {path} is not a readable file")
        argv = [sys.executable, "-I", str(BARTELS), "average", "--series", str(path), "--date-column",
                args.date_column, "--value-column", column, *rot, "--lag-days", repr(float(args.helio_lag_days)),
                "--min-coverage", repr(float(args.min_coverage)), "--status", args.status]
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=300)
        try:
            doc = json.loads(proc.stdout)
        except ValueError:
            doc = None
        if proc.returncode not in (0, 3) or not isinstance(doc, dict):
            raise ValueError(f"bartels_rotation.py average on the {name} series exited {proc.returncode}: "
                             f"{(proc.stdout or proc.stderr)[-300:]}")
        worst = max(worst, proc.returncode)
        series[name] = doc
    rows = {}
    for name, doc in series.items():
        for row in doc.get("rows") or []:
            label = f"br{int(row['rotation']):04d}"
            rows.setdefault(label, {"polarity": args.polarity, "coverage": {}})
            rows[label][name] = row.get("mean")
            rows[label]["coverage"][name] = row.get("coverage")
    for label, row in rows.items():
        if row.get("tilt_deg") is not None and not 0.0 <= row["tilt_deg"] <= CHOLIS_TILT_REF_DEG:
            raise ValueError(f"{label}: mean tilt {row['tilt_deg']!r} degrees outside [0, 90]")
    out = {"method": "rotation averages of the heliospheric inputs of cholis2016 through bartels_rotation.py average",
           "inputs": {"tilt_series": str(args.tilt_series), "field_series": str(args.field_series),
                      "helio_lag_days": float(args.helio_lag_days), "min_coverage": float(args.min_coverage),
                      "polarity": args.polarity},
           "heliosphere": {k: {"b_tot_nt": v.get("b_tot_nt"), "tilt_deg": v.get("tilt_deg"), "polarity": v["polarity"]}
                           for k, v in sorted(rows.items())},
           "coverage": {k: v["coverage"] for k, v in sorted(rows.items())},
           "complete": worst == 0}
    return out, worst


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input."""

    def error(self, message):
        print(json.dumps({"status": "failed", "ok": False, "error_kind": "invalid-input", "error": message}, indent=2))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=JsonArgumentParser)
    m = sub.add_parser("modulate", help="one model at one or more TOA points of one isotope")
    m.add_argument("--model", choices=sorted(MODELS), required=True)
    m.add_argument("--param", action="append", metavar="NAME=VALUE",
                   help="a model parameter (GV), repeated; every parameter of the model is required")
    m.add_argument("--energy", type=float, nargs="+", required=True, help="TOA value(s) of the energy variable")
    m.add_argument("--energy-kind", choices=ff.ENERGY_KINDS, default="Ek_total", dest="energy_kind")
    m.add_argument("--mass", type=float, required=True, help="rest mass of the nucleus in GeV")
    m.add_argument("--charge", type=int, required=True, help="absolute charge |Z| (positive integer)")
    m.add_argument("--mass-number", type=int, dest="mass_number", help="mass number A (for Ek_per_nucleon)")
    m.add_argument("--charge-sign", choices=CHARGE_SIGNS, dest="charge_sign",
                   help="sign of the particle's charge q (charge-dependent models)")
    m.add_argument("--polarity", choices=CHARGE_SIGNS, help="sign of the heliospheric field polarity A")
    m.add_argument("--field-strength", type=float, dest="b_tot_nt", help="(cholis2016) field strength at Earth, nT")
    m.add_argument("--tilt-deg", type=float, dest="tilt_deg", help="(cholis2016) current-sheet tilt angle, degrees")
    m.add_argument("--rigidity-side", choices=RIGIDITY_SIDES, dest="rigidity_side",
                   help="(Cholis models, required) read R and beta at TOA or at the LIS (self-consistent)")
    m.add_argument("--lis-normalization", type=float, dest="lis_normalization")
    m.add_argument("--lis-index", type=float, dest="lis_index")
    m.add_argument("--lis-table", dest="lis_table")
    m.add_argument("--status", choices=ff.STATUSES, default="unvalidated")
    i = sub.add_parser("inputs", help="heliospheric inputs per Bartels rotation (bartels_rotation.py average)")
    i.add_argument("--tilt-series", type=Path, required=True, dest="tilt_series")
    i.add_argument("--tilt-column", required=True, dest="tilt_column")
    i.add_argument("--field-series", type=Path, required=True, dest="field_series")
    i.add_argument("--field-column", required=True, dest="field_column")
    i.add_argument("--date-column", required=True, dest="date_column")
    i.add_argument("--rotation", type=int, nargs="+")
    i.add_argument("--range", type=int, nargs=2, metavar=("N", "M"))
    i.add_argument("--helio-lag-days", type=float, required=True, dest="helio_lag_days")
    i.add_argument("--min-coverage", type=float, required=True, dest="min_coverage")
    i.add_argument("--polarity", choices=CHARGE_SIGNS, required=True)
    i.add_argument("--status", choices=ff.STATUSES, default="unvalidated")
    d = sub.add_parser("models", help="the model declarations")
    d.add_argument("--status", choices=ff.STATUSES, default="unvalidated")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    code = 0
    try:
        if args.command == "modulate":
            result = run_modulate(args)
        elif args.command == "inputs":
            result, code = run_inputs(args)
        else:
            result = {"method": "solar modulation model declarations", "models": MODELS}
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    status = "incomplete" if code == 3 else args.status
    print(json.dumps({"status": status, **result}, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())

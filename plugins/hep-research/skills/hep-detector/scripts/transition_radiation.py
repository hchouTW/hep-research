#!/usr/bin/env python3
"""Transition radiation (TR): the gamma window of a radiator, the TR yield and spectrum (also an independent reference
for a Geant4 XTR run), per-track log-likelihood ratios from per-layer TRD references, efficiencies and rejection,
and the closure test and negative control of the TRD page.

Purpose: the Tool hooks of <plugin root>/skills/hep-detector/references/transition-radiation-detectors.md. Every
radiator, gas, layer and reference number is an input; nothing describes a particular detector.

Subcommands:
- window: gamma_thr, gamma_sat and omega_max of a regular radiator (--l1-um foil thickness, --l2-um spacing,
  --omega1-ev foil plasma energy) with --formula-set analytic (gamma_thr = l1 omega1 / c, gamma_sat =
  0.6 omega1 sqrt(l1 l2) / c, omega_max = l1 omega1^2 / (2 pi c)) or practical (3e3 omega1 l1, 3e3 omega1 sqrt(l1 l2),
  0.65 l1 omega1^2; omega1 in eV, lengths in mm, omega_max in keV), one set for both thresholds (PDG RPP 2026
  detectors review sec. 35.6.5, pp. 44-45). The two sets differ: only gamma_sat agrees. With --hypothesis NAME=MASS_GEV
  (repeatable) and --momentum P (GeV/c) or --rigidity R (GV) with --charge Z: gamma = sqrt(1 + (p/m)^2), p = |Z| R,
  and the status per hypothesis: below-onset (gamma < gamma_thr), TR-saturated (gamma > gamma_sat) or rising; a
  measured onset curve (--onset-range LO HI --onset-rise G1 --onset-plateau G2) governs inside its gamma range.
  --validity SPECIES=LO:HI (repeatable, a tuned radiator's validity ranges in gamma) is tested as a union, never
  the hull: a gamma outside the union, not covered by the onset curve's range, is out-of-range.
- spectrum: dW/d(hbar omega) (keV per keV) and dN/d(hbar omega) (photons per keV) on a log energy grid
  (--energy-min, --energy-max in keV, --points), total energy (keV), photon count and mean energy in that window,
  per particle of charge --charge crossing with Lorentz factor --gamma. --configuration:
    interface  one boundary between media 1 and 2, closed form (arXiv:1111.4188 sec. 2.1, eq. 3);
    foil       one foil of --foil-um in medium 2: eq. 1 times the interference factor 4 sin^2(phi1/2) (eq. 4),
               integrated over the angle numerically (no absorption);
    stack      --n-foils foils of --foil-um spaced by --gap-um, regular: the angle-integrated sum over interference
               maxima with absorption (eq. 10-11, sec. 2.4; derived from eq. 5 in the many-foil limit), with
               sigma = l1/lambda1 + l2/lambda2 per period from --foil-attenuation and --gap-attenuation tables, or
               --no-absorption stated explicitly. Irregular radiators (fibre, foam) enter only as an equivalent
               regular radiator (sec. 2.3): say so in the record.
  Media: --foil-plasma-ev, or --foil-density (g/cm3) with --foil-z-over-a (hbar omega_p = 28.81 eV
  sqrt(rho <Z/A>), PDG RPP 2026 passage review eq. 34.46, p. 35); the same for the gap (--gap-plasma-ev 0 is
  vacuum). Attenuation tables are CSV with energy_keV and either mu_over_rho_cm2_g (needs the density) or absorption_length_cm;
  log-log interpolation, no extrapolation. --detector-attenuation with --detector-thickness-cm (and
  --detector-density for mu_over_rho) adds the detected fraction 1 - exp(-t/lambda) and the detected totals.
  Validity: gamma >> 1, xi^2 = (omega_p/omega)^2 << 1, small angles; a window reaching below the foil plasma energy
  is warned. --compare-csv FILE --column NAME compares the per-event mean of a simulation column (default
  xtr_created_MeV, --compare-unit MeV) with the reference energy (--compare-quantity exit, the radiator-exit energy,
  or detected) at a relative --tolerance fixed in the arguments: interval mean +- z se at --cl (normal
  approximation); passed if |mean - ref| <= tol ref and z se <= tol ref; failed if |mean - ref| > tol ref + z se;
  inconclusive otherwise or with fewer than --min-events. The reference never reads Geant4 material dumps or the
  adapter: compare only a run with the same radiator, gamma, charge and energy window.
- score HITS.csv --references REF.json: per track, the log-likelihood ratio per hypothesis pair (sum over layers
  of log p(E|a)/p(E|b)) and the layers used; track statuses ok, insufficient-layers, conditions-mismatch,
  out-of-range; per hypothesis gamma statuses (below-onset, TR-saturated, rising) and out-of-range.
- efficiency VALUES.csv: per bin of --bin-column (--bins edges), the working point fixed on the signal sample at
  --signal-efficiency before the background is counted (value >= threshold is signal-like), signal and
  background efficiency with Clopper-Pearson intervals at --cl, rejection = 1 / background efficiency (with no
  background passing, only a lower limit 1 / upper bound).
- closure HITS.csv --references REF.json: references built on the reference half (the hits' half column, values ref
  and test): per reference bin, at the Sidak level (1 - alpha)^(1 / n_bins), the interval on the test half's signal
  efficiency minus the reference half's (the target) and on the background-efficiency difference (Newcombe hybrid
  score from Wilson intervals) must hold 0; signal half-width at most --signal-tolerance (default
  0.25 (1 - eps_target)), the reference half's background interval half-width at most --background-fraction
  (default 0.5) of its efficiency, with at least --min-background (default 10) passing reference-half background
  events, else the bin is inconclusive. passed: no bin fails, the inconclusive share is at most --max-inconclusive
  (default and cap 0.3) and one bin is conclusive; failed: a bin fails; else inconclusive. A tolerance above its
  default needs --justification.
- negative-control HITS.csv --references REF.json: electrons (--signal) and muons (--control) at equal beta gamma in
  each --gamma-bins bin, scored with gamma-binned references (momentum-binned ones are rebinned on a copy through
  each species' mass; a gamma bin not inside one rebinned bin of both species is inapplicable). The working point
  is fixed on the reference-half electrons; the muons' efficiency minus that of the test-half electrons must have an
  interval holding 0 at the closure level, half-width within --signal-tolerance (else inconclusive); bins combine as
  in closure. Every track is scored with the bin of its own gamma (true species mass): the gamma-only estimator
  under test. An inconclusive or inapplicable control is reported as not done and claims no momentum
  independence; a pass covers only the reference version tested; a separation means the estimator uses momentum
  or mismatched references, not TR.

HITS.csv: one row per hit; columns track, layer, deposit_keV (gain-calibrated), path_cm (needed when the references
give path_length_cm: deposits are scaled by path_length_cm / path_cm, the path-length normalisation), momentum_GeV or
rigidity_GV with charge, the run-condition columns named in the references' conditions, and for closure and
negative-control species and half. Optional slice_* columns (slice charges) are checked against the deposit but never
multiplied as independent factors. Track-level values must agree on every row of a track.
REF.json (trd-references/1): {"format", "version", "status_label", "binning": "momentum"|"gamma",
"species_mass_GeV": {name: m}, "min_layers", "path_length_cm", "conditions": {name: [lo, hi]}, "radiator":
{"formula_set", "gamma_thr", "gamma_sat", "onset_curve": {"gamma_range", "gamma_rise", "gamma_plateau"}, "tuned":
{"parameters", "validity": {species: [lo, hi]}}}, "bins": [{"low", "high", "species": {name: {"layers": {layer:
{"edges": [...], "density": [...]}}}}}]}. Densities are normalised to unit area per layer (a warning when they were
not); empty bins get a floor of 1e-12 times the largest density of the layer and are counted; a deposit outside the
edges contributes no term and is counted. Layers are assumed independent (the page's layer likelihood, arXiv:1111.4188
eqs. 12-13); time slices are correlated and are not used as factors.

Labels (the input-label rule; lists imported from contracts/validate.py and core/status.py): every input file the
run reads (REF.json, HITS.csv, VALUES.csv, the attenuation tables, --compare-csv) contributes labels. JSON: the
top-level keys status, status_label, status_labels (any case). CSV: a status_label or status_labels column, comment
lines '# status_label: ...', '# status_labels: ...' or '# status: ...' (any case, ':' or '='), and a comment whose
first word is SYNTHETIC or ASIMOV. Tokens split at commas, semicolons and whitespace, any case. A status_label(s)
token must be an artifact label (ARTIFACT_LABELS); a status token is an artifact label or a run status, carried as
core.status.artifact_labels(status, ()) (ok: nothing, fail: failed, incomplete: unvalidated); a run status after
which no artifact may exist (rejected, refused, error, ...), an unknown token or a non-string value is rejected
(exit 2). Only the sticky labels (STICKY_STATUSES) are carried: an input's observed or validated-in-scope is never
adopted. --status (default None, then unvalidated) is added to them, never replaces them; an upgrading --status
(UPGRADED: observed, validated-in-scope) while a sticky label is carried is rejected (exit 2). The tool writes no
file: stdout and every rejection carry status_label (first of failed, synthetic, asimov, preliminary,
user-supplied, unvalidated, then the --status value), status_labels (all), carried_labels (from the inputs) and
not_observed (synthetic or asimov among them). No qualifying benchmark dataset exists, so results are unvalidated,
or synthetic on synthetic inputs.
Output: JSON with status, the labels above, label "[General method]" (the method tag, not a status), inputs,
defaults_used, warnings and the results. Checks give check_status passed, failed, inconclusive or inapplicable.
Exit codes: 0 ok or passed; 1 failed; 2 invalid input (status rejected); 3 inconclusive or inapplicable (status
incomplete).
Run: python3 <plugin root>/skills/hep-detector/scripts/transition_radiation.py window --l1-um 15 --l2-um 200 \\
         --omega1-ev 20 --formula-set analytic --hypothesis e=0.000511 --momentum 2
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
import bisect
import csv
import json
import math
import re
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing core leaves no __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from contracts.validate import NOT_OBSERVED_STATUSES, STICKY_STATUSES, UPGRADED  # noqa: E402
from core import constants  # noqa: E402
from core.stats.tail_estimation import clopper_pearson  # noqa: E402
from core.status import (ARTIFACT_LABELS, DEFAULT_LABEL, RUN_STATUSES, add_status_argument,  # noqa: E402
                         artifact_labels, exit_code)

LABEL = "[General method]"
ALPHA_FS = constants.constant("fine_structure_constant").value  # CODATA 2022, from core/constants
HBARC_EV_UM = constants.hbar_c("eV m").value * 1e6  # hbar c in eV um (exact, from core/constants)
PLASMA_COEFF_EV = 28.81  # PDG passage review eq. 34.46
PDF_FLOOR = 1e-12
NORMAL = statistics.NormalDist()
CHECK_RUN_STATUS = {"passed": "passed", "failed": "failed", "inconclusive": "incomplete", "inapplicable": "incomplete"}
SIGNAL_TOL_FACTOR = 0.25
BKG_FRACTION_DEFAULT = 0.5
MIN_BKG_DEFAULT = 10
INCONCLUSIVE_CAP = 0.3


class InputError(ValueError):
    """Invalid input or arguments (status rejected, exit 2)."""


LABEL_KEYS = ("status", "status_label", "status_labels")
TOKEN_SPLIT = re.compile(r"[,;\s]+")
COMMENT_KEY = re.compile(r"^(status_labels|status_label|status)\s*[:=]\s*(.*)$", re.IGNORECASE)
COMMENT_FIRST_WORD = {"SYNTHETIC": "synthetic", "ASIMOV": "asimov"}


def label_precedence(label):
    """The documented order of status_label: failed, the not-observed labels (synthetic, asimov), the other sticky
    labels in contracts order with unvalidated last, then a non-sticky --status value."""
    if label in STICKY_STATUSES:
        rank = 0 if label == "failed" else 1 if label in NOT_OBSERVED_STATUSES else 3 if label == DEFAULT_LABEL else 2
        return rank, STICKY_STATUSES.index(label)
    return 4, ARTIFACT_LABELS.index(label)


def label_tokens(key, value, what):
    """The artifact labels one status, status_label or status_labels value declares (a string or a list of strings).
    A status_label(s) token must be an artifact label; a status token may also be a run status, carried as
    core.status.artifact_labels(status, ()); a run status after which no artifact may exist, an unknown token or a
    non-string value is an InputError, never dropped."""
    k = key.lower()
    out = []
    for item in value if isinstance(value, list) else [value]:
        if not isinstance(item, str):
            raise InputError(f"{what} {key}: {item!r} is not a status label (a string)")
        for tok in TOKEN_SPLIT.split(item.strip().lower()):
            if not tok:
                continue
            if tok in ARTIFACT_LABELS:
                out.append(tok)
            elif k == "status" and tok in RUN_STATUSES:
                added = artifact_labels(tok, ())
                if added is None:
                    raise InputError(f"{what} {key}: '{tok}' is a run status after which no artifact may exist; "
                                     "this input cannot be used")
                out.extend(added)
            else:
                raise InputError(f"{what} {key}: '{tok}' is not a known status label ({', '.join(ARTIFACT_LABELS)})"
                                 + (" or run status" if k == "status" else ""))
    return out


class Labels:
    """The sticky labels (contracts/validate.py STICKY_STATUSES) carried from every input the run reads, plus
    --status, which is added and never replaces them; an upgrading --status (UPGRADED) is refused once a sticky label
    is carried; an input's non-sticky label is never carried."""

    def __init__(self, given):
        self.given = given
        self.carried = []

    def add(self, tokens):
        for x in tokens:
            if x in STICKY_STATUSES and x not in self.carried:
                self.carried.append(x)
        self.carried.sort(key=label_precedence)
        if self.carried and self.given in UPGRADED:
            raise InputError(f"--status {self.given}: an input carries the sticky label(s) {', '.join(self.carried)}; "
                             "a run cannot upgrade them (contracts/validate.py STICKY_STATUSES)")

    def add_doc(self, doc, what):
        if isinstance(doc, dict):
            for key, value in doc.items():
                if isinstance(key, str) and key.lower() in LABEL_KEYS:
                    self.add(label_tokens(key, value, what))

    def labels(self):
        if self.carried and self.given in UPGRADED:
            return list(self.carried)  # the upgrade was refused: what was carried
        return sorted(set(self.carried) | {self.given or DEFAULT_LABEL}, key=label_precedence)

    def stamp(self, record):
        labels = self.labels()
        return {"status": record["status"], "status_label": labels[0], "status_labels": labels,
                "carried_labels": list(self.carried), "not_observed": any(x in NOT_OBSERVED_STATUSES for x in labels),
                **record}


def read_csv(path, what, labels):
    """(fieldnames, rows) of a CSV file whose '#' lines are comments; labels from comment lines (status_label,
    status_labels or status keys with ':' or '=', or a first word SYNTHETIC or ASIMOV) and from status_label or
    status_labels columns (any case) are added to labels."""
    csv_lines = []
    with Path(path).open(newline="") as fh:
        for line in fh:
            if not line.lstrip().startswith("#"):
                csv_lines.append(line)
                continue
            body = line.strip().lstrip("#").strip()
            m = COMMENT_KEY.match(body)
            if m:
                labels.add(label_tokens(m.group(1), m.group(2), f"{what} comment"))
            elif body:
                first = body.split()[0].strip(":;,.-").upper()
                if first in COMMENT_FIRST_WORD:
                    labels.add([COMMENT_FIRST_WORD[first]])
    reader = csv.DictReader(csv_lines)
    rows = list(reader)
    names = reader.fieldnames
    for col in [c for c in names or [] if isinstance(c, str) and c.strip().lower() in LABEL_KEYS[1:]]:
        for i, r in enumerate(rows):
            v = r.get(col)
            if v not in (None, ""):
                labels.add(label_tokens(col.strip(), v, f"{what} row {i + 1}"))
    return names, rows


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps(Labels(None).stamp({"status": "rejected", "error": message}), indent=2))
        self.print_usage(sys.stderr)
        self.exit(exit_code("rejected"), f"{self.prog}: error: {message}\n")


def _finite(v, what):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise InputError(f"{what}: not a number ({v!r})") from None
    if not math.isfinite(x):
        raise InputError(f"{what}: not finite")
    return x


def _positive(v, what):
    x = _finite(v, what)
    if x <= 0:
        raise InputError(f"{what} must be > 0")
    return x


# ----------------------------------------------------------------------------------------------- kinematics, window
def lorentz_gamma(p_gev, mass_gev):
    return math.sqrt(1.0 + (p_gev / mass_gev) ** 2)


def momentum_of(momentum, rigidity, charge):
    if momentum is not None:
        return _positive(momentum, "momentum")
    if rigidity is None:
        raise InputError("give a momentum or a rigidity")
    if charge is None or _finite(charge, "charge") == 0:
        raise InputError("a rigidity needs a non-zero charge")
    return abs(_finite(charge, "charge")) * _positive(rigidity, "rigidity")


def window_values(l1_um, l2_um, omega1_ev, formula_set):
    if formula_set == "analytic":
        return {"gamma_thr": l1_um * omega1_ev / HBARC_EV_UM,
                "gamma_sat": 0.6 * omega1_ev * math.sqrt(l1_um * l2_um) / HBARC_EV_UM,
                "omega_max_keV": l1_um * omega1_ev ** 2 / (2.0 * math.pi * HBARC_EV_UM) / 1000.0}
    l1, l2 = l1_um / 1000.0, l2_um / 1000.0
    return {"gamma_thr": 3e3 * omega1_ev * l1, "gamma_sat": 3e3 * omega1_ev * math.sqrt(l1 * l2),
            "omega_max_keV": 0.65 * l1 * omega1_ev ** 2}


def interval_union(ranges):
    """Merged, sorted closed intervals (the union, never the hull)."""
    ivs = sorted((float(a), float(b)) for a, b in ranges)
    out = []
    for a, b in ivs:
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def in_union(x, union):
    return any(a <= x <= b for a, b in union)


def check_onset(onset):
    if onset is None:
        return None
    try:
        lo, hi = (float(v) for v in onset["gamma_range"])
        rise, plateau = float(onset["gamma_rise"]), float(onset["gamma_plateau"])
    except (KeyError, TypeError, ValueError):
        raise InputError("onset curve needs gamma_range [lo, hi], gamma_rise and gamma_plateau") from None
    if not (0 < lo < hi and lo <= rise < plateau <= hi):
        raise InputError("onset curve: need 0 < lo <= gamma_rise < gamma_plateau <= hi")
    return {"gamma_range": [lo, hi], "gamma_rise": rise, "gamma_plateau": plateau}


def gamma_status(gamma, thr, sat, formula_set, onset):
    """(status, basis): the onset curve governs inside its gamma range, the recorded threshold set elsewhere."""
    if onset is not None and onset["gamma_range"][0] <= gamma <= onset["gamma_range"][1]:
        if gamma < onset["gamma_rise"]:
            return "below-onset", "onset-curve"
        if gamma >= onset["gamma_plateau"]:
            return "TR-saturated", "onset-curve"
        return "rising", "onset-curve"
    basis = f"formula-set:{formula_set}"
    if gamma < thr:
        return "below-onset", basis
    if gamma > sat:
        return "TR-saturated", basis
    return "rising", basis


def validity_status(gamma, union, onset):
    """'in-range', or 'out-of-range' outside the tuned validity union with no onset curve covering gamma."""
    if not union:
        return "in-range"
    if in_union(gamma, union):
        return "in-range"
    if onset is not None and onset["gamma_range"][0] <= gamma <= onset["gamma_range"][1]:
        return "in-range"
    return "out-of-range"


def parse_validity(items):
    out = {}
    for item in items or []:
        try:
            name, rng = item.split("=", 1)
            lo, hi = (float(v) for v in rng.split(":"))
        except ValueError:
            raise InputError(f"--validity {item!r}: use SPECIES=LO:HI") from None
        if not (0 < lo < hi):
            raise InputError(f"--validity {item!r}: need 0 < LO < HI")
        out[name] = [lo, hi]
    return out


def parse_hypotheses(items):
    out = {}
    for item in items or []:
        try:
            name, m = item.split("=", 1)
        except ValueError:
            raise InputError(f"--hypothesis {item!r}: use NAME=MASS_GEV") from None
        out[name] = _positive(m, f"mass of {name}")
    return out


def run_window(args, warnings, defaults):
    l1, l2, w1 = _positive(args.l1_um, "--l1-um"), _positive(args.l2_um, "--l2-um"), _positive(args.omega1_ev,
                                                                                               "--omega1-ev")
    vals = window_values(l1, l2, w1, args.formula_set)
    other = window_values(l1, l2, w1, "practical" if args.formula_set == "analytic" else "analytic")
    res = {"formula_set": args.formula_set, **vals,
           "ratio_gamma_sat_over_gamma_thr": vals["gamma_sat"] / vals["gamma_thr"],
           "other_formula_set": {"formula_set": "practical" if args.formula_set == "analytic" else "analytic",
                                 **other, "note": "reported for comparison only; use one set for both"},
           "source": "PDG RPP 2026 detectors review sec. 35.6.5, pp. 44-45 (estimates)"}
    onset = None
    if args.onset_range is not None or args.onset_rise is not None or args.onset_plateau is not None:
        if args.onset_range is None or args.onset_rise is None or args.onset_plateau is None:
            raise InputError("an onset curve needs --onset-range, --onset-rise and --onset-plateau")
        onset = check_onset({"gamma_range": args.onset_range, "gamma_rise": args.onset_rise,
                             "gamma_plateau": args.onset_plateau})
        res["onset_curve"] = onset
    validity = parse_validity(args.validity)
    union = interval_union(validity.values())
    if validity:
        res["tuned_validity"] = {"per_species": validity, "union": union}
    hyps = parse_hypotheses(args.hypothesis)
    if hyps:
        p = momentum_of(args.momentum, args.rigidity, args.charge)
        res["momentum_GeV"] = p
        rows = {}
        for name, m in hyps.items():
            g = lorentz_gamma(p, m)
            st, basis = gamma_status(g, vals["gamma_thr"], vals["gamma_sat"], args.formula_set, onset)
            rows[name] = {"mass_GeV": m, "gamma": g, "status": st, "status_basis": basis,
                          "range_status": validity_status(g, union, onset)}
        res["hypotheses"] = rows
    elif args.momentum is not None or args.rigidity is not None:
        warnings.append("a momentum or rigidity without --hypothesis gives no per-hypothesis status")
    return res


# ------------------------------------------------------------------------------------------------------ spectrum
def plasma_energy(plasma, density, z_over_a, what):
    if plasma is not None:
        x = _finite(plasma, f"{what} plasma energy")
        if x < 0:
            raise InputError(f"{what} plasma energy must be >= 0")
        return x, "given"
    if density is None or z_over_a is None:
        raise InputError(f"{what}: give a plasma energy, or a density and <Z/A>")
    return PLASMA_COEFF_EV * math.sqrt(_positive(density, f"{what} density") * _positive(z_over_a, f"{what} <Z/A>")), \
        "28.81 eV sqrt(rho <Z/A>)"


def read_table(path, density, what, labels):
    """Absorption length (cm) as a function of energy (keV) from a CSV table, log-log interpolation."""
    p = Path(path)
    if not p.is_file():
        raise InputError(f"{what}: file not found: {path}")
    _names, rows = read_csv(p, what, labels)
    if not rows or "energy_keV" not in rows[0]:
        raise InputError(f"{what}: needs a column energy_keV")
    e, lam = [], []
    for i, r in enumerate(rows):
        en = _positive(r["energy_keV"], f"{what} row {i + 1} energy_keV")
        if r.get("absorption_length_cm") not in (None, ""):
            la = _positive(r["absorption_length_cm"], f"{what} row {i + 1} absorption_length_cm")
        elif r.get("mu_over_rho_cm2_g") not in (None, ""):
            if density is None:
                raise InputError(f"{what}: mu_over_rho_cm2_g needs the medium's density")
            la = 1.0 / (_positive(r["mu_over_rho_cm2_g"], f"{what} row {i + 1} mu_over_rho_cm2_g") * density)
        else:
            raise InputError(f"{what}: row {i + 1} needs absorption_length_cm or mu_over_rho_cm2_g")
        e.append(en)
        lam.append(la)
    if len(e) < 2 or any(b <= a for a, b in zip(e, e[1:])):
        raise InputError(f"{what}: energies must be strictly increasing, at least two rows")
    return {"e": e, "lam": lam, "what": what}


def table_length_cm(table, energy_kev):
    e = table["e"]
    if energy_kev < e[0] * (1 - 1e-12) or energy_kev > e[-1] * (1 + 1e-12):
        raise InputError(f"{table['what']}: energy {energy_kev:g} keV outside the table {e[0]:g}-{e[-1]:g} keV "
                         "(no extrapolation)")
    i = min(max(bisect.bisect_right(e, energy_kev) - 1, 0), len(e) - 2)
    t = (math.log(energy_kev) - math.log(e[i])) / (math.log(e[i + 1]) - math.log(e[i]))
    return math.exp(math.log(table["lam"][i]) + t * (math.log(table["lam"][i + 1]) - math.log(table["lam"][i])))


def interface_shape(r1, r2):
    """int_0^inf x (1/(r1+x) - 1/(r2+x))^2 dx = ((r1+r2)/(r1-r2)) ln(r1/r2) - 2 (eq. 3 in scale-free form)."""
    if r1 <= 0 or r2 <= 0:
        raise InputError("non-positive formation phase (gamma or plasma energies)")
    d = r1 - r2
    if abs(d) <= 1e-6 * max(r1, r2):  # series in u = d / r2 to avoid cancellation: u^2/6 - u^3/6 + ...
        u = d / r2
        return u * u / 6.0 - u ** 3 / 6.0 + 3.0 * u ** 4 / 20.0
    return ((r1 + r2) / d) * math.log(r1 / r2) - 2.0


def _f_derivs(x, r1, r2):
    """f(x) = x g(x)^2 with g = 1/(r1+x) - 1/(r2+x), and its first three derivatives."""
    a, b = 1.0 / (r1 + x), 1.0 / (r2 + x)
    g = a - b
    g1 = -a * a + b * b
    g2 = 2 * a ** 3 - 2 * b ** 3
    g3 = -6 * a ** 4 + 6 * b ** 4
    f = x * g * g
    f1 = g * g + 2 * x * g * g1
    f2 = 4 * g * g1 + 2 * x * (g1 * g1 + g * g2)
    f3 = 6 * (g1 * g1 + g * g2) + 2 * x * (3 * g1 * g2 + g * g3)
    return f, f1, f2, f3


def _panels(lo, hi, scale):
    """Breakpoints on [lo, hi]: geometric (ratio 1.15) from scale/100, at most 0.4 apart."""
    pts = [lo]
    x = max(lo, scale / 100.0)
    if x > lo:
        pts.append(x)
    while pts[-1] < hi:
        nxt = min(pts[-1] * 1.15 if pts[-1] > 0 else scale / 100.0, pts[-1] + 0.4, hi)
        if nxt <= pts[-1]:
            nxt = hi
        pts.append(nxt)
    return pts


def _simpson_panels(func, pts):
    s = 0.0
    for a, b in zip(pts, pts[1:]):
        s += (b - a) / 6.0 * (func(a) + 4.0 * func(0.5 * (a + b)) + func(b))
    return s


def foil_cos_integral(r1, r2):
    """C = int_0^inf f(x) cos(r1 + x) dx: Simpson panels up to X, integration by parts beyond X."""
    xm = max(0.0, 60.0 - min(r1, r2))
    num = 0.0
    if xm > 0:
        num = _simpson_panels(lambda x: _f_derivs(x, r1, r2)[0] * math.cos(r1 + x), _panels(0.0, xm, min(r1, r2)))
    f, f1, f2, f3 = _f_derivs(xm, r1, r2)
    s, c = math.sin(r1 + xm), math.cos(r1 + xm)
    return num + (-f * s - f1 * c + f2 * s + f3 * c)


def foil_shape(r1, r2):
    """int_0^inf f(x) 4 sin^2((r1 + x)/2) dx = 2 (I0 - C)."""
    return 2.0 * (interface_shape(r1, r2) - foil_cos_integral(r1, r2))


def stack_shape(r1, r2, kappa, n_eff, notes):
    """(4 / (kappa+1)) n_eff sum_n theta_n (1/(r1+theta_n) - 1/(r2+theta_n))^2 (1 - cos(r1+theta_n)), eq. 10-11
    without the factor alpha; n_eff = (1 - exp(-N sigma)) / sigma (N without absorption)."""
    step = 2.0 * math.pi / (1.0 + kappa)
    n0 = math.floor((r1 + kappa * r2) / (2.0 * math.pi)) + 1
    i0 = interface_shape(r1, r2)
    dr = abs(r1 - r2)
    theta_cut = max(2.0 * max(r1, r2), 85.0 * dr ** (2.0 / 3.0), 50.0)
    n_terms = int(theta_cut / step) + 1
    capped = n_terms > 2_000_000
    if capped:
        n_terms = 2_000_000
    total = 0.0
    theta = 0.0
    for k in range(n_terms):
        theta = (2.0 * math.pi * (n0 + k) - (r1 + kappa * r2)) / (1.0 + kappa)
        if theta <= 0:
            continue
        g = 1.0 / (r1 + theta) - 1.0 / (r2 + theta)
        total += theta * g * g * (1.0 - math.cos(r1 + theta))
    edge = theta + 0.5 * step
    head = _simpson_panels(lambda x: _f_derivs(x, r1, r2)[0], _panels(0.0, edge, min(r1, r2)))
    tail = max(i0 - head, 0.0) / step
    bound = _f_derivs(edge, r1, r2)[0] / max(abs(math.sin(0.5 * step)), 1e-300)
    total += tail
    rel = bound / total if total > 0 else 0.0
    if capped or rel > 1e-3:
        notes.add(f"stack sum truncated: relative bound on the omitted oscillating part up to {rel:.1e}")
    return 4.0 / (1.0 + kappa) * n_eff * total


def simpson_log(xs, ys):
    """int y dx on a log grid with an odd number of points: Simpson in ln x of y x."""
    u = [math.log(x) for x in xs]
    h = (u[-1] - u[0]) / (len(u) - 1)
    w = [y * x for x, y in zip(xs, ys)]
    s = w[0] + w[-1] + 4.0 * sum(w[1:-1:2]) + 2.0 * sum(w[2:-1:2])
    return s * h / 3.0


def run_spectrum(args, warnings, defaults):
    gamma = _positive(args.gamma, "--gamma")
    if gamma < 10:
        raise InputError("--gamma must be >> 1 (the formulas need gamma >> 1)")
    z = _finite(args.charge, "--charge")
    if z == 0:
        raise InputError("--charge must be non-zero")
    w1, w1_src = plasma_energy(args.foil_plasma_ev, args.foil_density, args.foil_z_over_a, "foil (medium 1)")
    w2, w2_src = plasma_energy(args.gap_plasma_ev, args.gap_density, args.gap_z_over_a, "gap (medium 2)")
    if w1 <= w2:
        raise InputError("the foil plasma energy must exceed the gap's (medium 1 is the denser one)")
    emin, emax = _positive(args.energy_min, "--energy-min"), _positive(args.energy_max, "--energy-max")
    if emax <= emin:
        raise InputError("--energy-max must exceed --energy-min")
    npts = int(args.points)
    if npts < 3:
        raise InputError("--points must be >= 3")
    if npts % 2 == 0:
        npts += 1
        warnings.append(f"--points raised to {npts} (Simpson's rule needs an odd count)")
    if emin * 1000.0 < w1:
        warnings.append("the window reaches below the foil plasma energy: xi^2 >= 1 there, outside the formulas' "
                        "validity")
    cfg = args.configuration
    l1 = l2 = None
    nf = None
    if cfg in ("foil", "stack"):
        if args.foil_um is None:
            raise InputError(f"--configuration {cfg} needs --foil-um")
        l1 = _positive(args.foil_um, "--foil-um")
    if cfg == "stack":
        if args.gap_um is None or args.n_foils is None:
            raise InputError("--configuration stack needs --gap-um and --n-foils")
        l2 = _positive(args.gap_um, "--gap-um")
        nf = int(args.n_foils)
        if nf < 1:
            raise InputError("--n-foils must be >= 1")
        has_tables = args.foil_attenuation is not None or args.gap_attenuation is not None
        if has_tables and args.no_absorption:
            raise InputError("give attenuation tables or --no-absorption, not both")
        if not has_tables and not args.no_absorption:
            raise InputError("stack: give --foil-attenuation and --gap-attenuation, or state --no-absorption")
        if has_tables and (args.foil_attenuation is None or args.gap_attenuation is None):
            raise InputError("stack: give both --foil-attenuation and --gap-attenuation")
    elif args.foil_attenuation or args.gap_attenuation:
        warnings.append(f"radiator absorption is applied only to a stack; ignored for --configuration {cfg}")
    foil_tab = gap_tab = det_tab = None
    if cfg == "stack" and not args.no_absorption:
        foil_tab = read_table(args.foil_attenuation, args.foil_density, "--foil-attenuation", args.labels)
        gap_tab = read_table(args.gap_attenuation, args.gap_density, "--gap-attenuation", args.labels)
    if args.detector_attenuation is not None:
        if args.detector_thickness_cm is None:
            raise InputError("--detector-attenuation needs --detector-thickness-cm")
        det_tab = read_table(args.detector_attenuation, args.detector_density, "--detector-attenuation",
                             args.labels)
        t_det = _positive(args.detector_thickness_cm, "--detector-thickness-cm")
    notes = set()
    ratio = (emax / emin) ** (1.0 / (npts - 1))
    energies = [emin * ratio ** i for i in range(npts)]
    energies[-1] = emax
    dwde, sigmas = [], []
    pref = ALPHA_FS * z * z / math.pi
    for e_kev in energies:
        e_ev = e_kev * 1000.0
        a1 = 1.0 / gamma ** 2 + (w1 / e_ev) ** 2
        a2 = 1.0 / gamma ** 2 + (w2 / e_ev) ** 2
        if cfg == "interface":
            dwde.append(pref * interface_shape(a1, a2))
            continue
        k1 = e_ev * l1 / (2.0 * HBARC_EV_UM)
        r1, r2 = k1 * a1, k1 * a2
        if cfg == "foil":
            dwde.append(pref * foil_shape(r1, r2))
            continue
        sigma = 0.0
        if foil_tab is not None:
            sigma = l1 * 1e-4 / table_length_cm(foil_tab, e_kev) + l2 * 1e-4 / table_length_cm(gap_tab, e_kev)
        sigmas.append(sigma)
        n_eff = float(nf) if sigma < 1e-12 else -math.expm1(-nf * sigma) / sigma
        # eq. 10: 4 alpha / (sigma (kappa + 1)) (1 - exp(-N sigma)) sum_n ...; alpha/pi * pi restores alpha
        dwde.append(pref * math.pi * stack_shape(r1, r2, l2 / l1, n_eff, notes))
    dnde = [w / e for w, e in zip(dwde, energies)]
    total = simpson_log(energies, dwde)
    count = simpson_log(energies, dnde)
    res = {"configuration": cfg, "gamma": gamma, "charge": z,
           "media": {"foil_plasma_eV": w1, "foil_plasma_source": w1_src, "gap_plasma_eV": w2,
                     "gap_plasma_source": w2_src},
           "window_keV": [emin, emax], "points": npts,
           "total_energy_keV": total, "photon_count": count, "mean_energy_keV": (total / count) if count > 0 else None,
           "units": {"energy": "keV", "dW_dE": "keV per keV", "dN_dE": "photons per keV", "per": "particle"}}
    if cfg == "interface":
        res["formula"] = "arXiv:1111.4188 sec. 2.1 eq. 3 (closed form, angle-integrated)"
        res["vacuum_interface_total_keV"] = ALPHA_FS * z * z * gamma * w1 / 3.0 / 1000.0 if w2 == 0 else None
    elif cfg == "foil":
        res["foil_um"] = l1
        res["formula"] = "arXiv:1111.4188 eqs. 1 and 4, angle integral numerical; no absorption"
    else:
        res.update({"foil_um": l1, "gap_um": l2, "n_foils": nf, "absorption": "none (stated)" if args.no_absorption
                    else "sigma = l1/lambda1 + l2/lambda2 per period from the attenuation tables",
                    "formula": "arXiv:1111.4188 sec. 2.4 eqs. 10-11 (sum over interference maxima, many-foil limit "
                               "of eq. 5); regular radiator; an irregular one only as an equivalent regular radiator"})
        if sigmas and max(sigmas) > 0:
            res["foils_to_saturation_at_window_low_edge"] = 1.0 / sigmas[0] if sigmas[0] > 0 else None
    res["spectrum"] = [{"energy_keV": e, "dW_dE": w, "dN_dE": n} for e, w, n in zip(energies, dwde, dnde)]
    if det_tab is not None:
        frac = [-math.expm1(-t_det / table_length_cm(det_tab, e)) for e in energies]
        for row, f in zip(res["spectrum"], frac):
            row["detected_fraction"] = f
        res["detected_energy_keV"] = simpson_log(energies, [w * f for w, f in zip(dwde, frac)])
        res["detected_photon_count"] = simpson_log(energies, [n * f for n, f in zip(dnde, frac)])
        res["detector_thickness_cm"] = t_det
    for n in sorted(notes):
        warnings.append(n)
    if args.compare_csv is not None:
        res["comparison"] = compare_csv(args, res, warnings, defaults)
    return res


def compare_csv(args, res, warnings, defaults):
    p = Path(args.compare_csv)
    if not p.is_file():
        raise InputError(f"--compare-csv: file not found: {args.compare_csv}")
    if args.tolerance is None:
        raise InputError("--compare-csv needs --tolerance (relative, fixed before the comparison)")
    tol = _positive(args.tolerance, "--tolerance")
    if args.compare_quantity == "detected" and "detected_energy_keV" not in res:
        raise InputError("--compare-quantity detected needs --detector-attenuation")
    ref = res["detected_energy_keV"] if args.compare_quantity == "detected" else res["total_energy_keV"]
    scale = 1000.0 if args.compare_unit == "MeV" else 1.0
    names, rows = read_csv(p, "--compare-csv", args.labels)
    if names is None or args.column not in names:
        raise InputError(f"--compare-csv: no column {args.column!r}")
    vals = [_finite(r[args.column], f"{args.column} row {i + 1}") * scale for i, r in enumerate(rows)]
    n = len(vals)
    if n == 0:
        raise InputError("--compare-csv: no events")
    cl = _finite(args.cl, "--cl")
    zq = NORMAL.inv_cdf(0.5 + cl / 2.0)
    mean = sum(vals) / n
    se = statistics.stdev(vals) / math.sqrt(n) if n > 1 else float("inf")
    half = zq * se
    band = tol * ref
    diff = mean - ref
    if n < args.min_events or not math.isfinite(half):
        check = "inconclusive"
    elif abs(diff) > band + half:
        check = "failed"
    elif abs(diff) <= band and half <= band:
        check = "passed"
    else:
        check = "inconclusive"
    return {"check_status": check, "column": args.column, "unit": args.compare_unit, "events": n,
            "mean_keV": mean, "standard_error_keV": se if math.isfinite(se) else None,
            "interval_keV": [mean - half, mean + half] if math.isfinite(half) else None, "cl": cl,
            "reference_keV": ref, "reference_quantity": args.compare_quantity, "relative_tolerance": tol,
            "relative_difference": diff / ref if ref else None, "min_events": args.min_events,
            "rule": "passed: |mean-ref| <= tol ref and z se <= tol ref; failed: |mean-ref| > tol ref + z se; "
                    "else inconclusive",
            "note": "independent reference: no adapter import, no Geant4 material dump; the run must use the same "
                    "radiator, gamma, charge and energy window"}


# ---------------------------------------------------------------------------------------------------- references
def load_references(path, warnings, labels):
    p = Path(path)
    if not p.is_file():
        raise InputError(f"--references: file not found: {path}")
    try:
        ref = json.loads(p.read_text())
    except json.JSONDecodeError as exc:
        raise InputError(f"--references: not JSON ({exc})") from None
    labels.add_doc(ref, "--references")
    if not isinstance(ref, dict) or ref.get("format") != "trd-references/1":
        raise InputError("--references: format must be trd-references/1")
    if ref.get("binning") not in ("momentum", "gamma"):
        raise InputError("--references: binning must be momentum or gamma")
    masses = ref.get("species_mass_GeV") or {}
    for k, v in masses.items():
        _positive(v, f"species_mass_GeV {k}")
    bins = ref.get("bins")
    if not isinstance(bins, list) or not bins:
        raise InputError("--references: bins must be a non-empty list")
    prev = None
    norm_warn = False
    for b in bins:
        lo, hi = _positive(b.get("low"), "bin low"), _positive(b.get("high"), "bin high")
        if hi <= lo or (prev is not None and lo < prev):
            raise InputError("--references: bins must be increasing and non-overlapping")
        prev = hi
        sp = b.get("species")
        if not isinstance(sp, dict) or not sp:
            raise InputError("--references: every bin needs species")
        for name, block in sp.items():
            layers = (block or {}).get("layers")
            if not isinstance(layers, dict) or not layers:
                raise InputError(f"--references: bin {lo}-{hi} species {name} has no layers")
            for lname, pdf in layers.items():
                edges, dens = pdf.get("edges"), pdf.get("density")
                if not isinstance(edges, list) or not isinstance(dens, list) or len(edges) != len(dens) + 1 \
                        or len(dens) < 1:
                    raise InputError(f"--references: layer {lname} of {name} needs edges (n+1) and density (n)")
                edges = [_finite(e, "edge") for e in edges]
                if any(b2 <= a2 for a2, b2 in zip(edges, edges[1:])):
                    raise InputError(f"--references: layer {lname} of {name}: edges must increase")
                dens = [_finite(d, "density") for d in dens]
                if any(d < 0 for d in dens):
                    raise InputError(f"--references: layer {lname} of {name}: negative density")
                area = sum(d * (b2 - a2) for d, a2, b2 in zip(dens, edges, edges[1:]))
                if area <= 0:
                    raise InputError(f"--references: layer {lname} of {name}: empty density")
                if abs(area - 1.0) > 1e-6:
                    norm_warn = True
                pdf["edges"], pdf["density"] = edges, [d / area for d in dens]
    if norm_warn:
        warnings.append("reference densities were normalised to unit area")
    rad = ref.get("radiator") or {}
    if rad:
        if rad.get("formula_set") not in ("analytic", "practical"):
            raise InputError("--references radiator: formula_set must be analytic or practical")
        rad["gamma_thr"] = _positive(rad.get("gamma_thr"), "radiator gamma_thr")
        rad["gamma_sat"] = _positive(rad.get("gamma_sat"), "radiator gamma_sat")
        rad["onset_curve"] = check_onset(rad.get("onset_curve"))
        tuned = rad.get("tuned") or {}
        validity = tuned.get("validity") or {}
        for k, v in validity.items():
            if not (isinstance(v, list) and len(v) == 2 and 0 < float(v[0]) < float(v[1])):
                raise InputError(f"--references radiator: validity of {k} must be [lo, hi] with 0 < lo < hi")
        rad["_union"] = interval_union(validity.values())
    ref["radiator"] = rad
    conds = ref.get("conditions") or {}
    for k, v in conds.items():
        if not (isinstance(v, list) and len(v) == 2 and float(v[0]) <= float(v[1])):
            raise InputError(f"--references conditions: {k} must be [lo, hi]")
    ref["conditions"] = conds
    if not conds:
        warnings.append("the references record no conditions range: run conditions are not checked")
    ref["min_layers"] = int(ref.get("min_layers", 1))
    if ref.get("path_length_cm") is not None:
        ref["path_length_cm"] = _positive(ref["path_length_cm"], "path_length_cm")
    return ref


def find_bin(bins, x):
    for i, b in enumerate(bins):
        if b["low"] <= x < b["high"] or (i == len(bins) - 1 and x == b["high"]):
            return i
    return None


def density_at(pdf, x):
    e = pdf["edges"]
    if x < e[0] or x > e[-1]:
        return None
    i = min(bisect.bisect_right(e, x) - 1, len(pdf["density"]) - 1)
    return pdf["density"][i]


def read_hits(path, ref, labels, need_species=False, need_half=False):
    p = Path(path)
    if not p.is_file():
        raise InputError(f"hits file not found: {path}")
    _names, rows = read_csv(p, "hits file", labels)
    if not rows:
        raise InputError("hits file: no rows")
    cols = set(rows[0])
    for c in ("track", "layer", "deposit_keV"):
        if c not in cols:
            raise InputError(f"hits file: missing column {c}")
    if "momentum_GeV" not in cols and not {"rigidity_GV", "charge"} <= cols:
        raise InputError("hits file: needs momentum_GeV, or rigidity_GV and charge")
    if ref.get("path_length_cm") is not None and "path_cm" not in cols:
        raise InputError("hits file: the references give path_length_cm, so path_cm is required")
    for c in ref["conditions"]:
        if c not in cols:
            raise InputError(f"hits file: missing run-condition column {c}")
    if need_species and "species" not in cols:
        raise InputError("hits file: missing column species")
    if need_half and "half" not in cols:
        raise InputError("hits file: missing column half (ref or test)")
    slices = sorted(c for c in cols if c.startswith("slice_"))
    tracks = {}
    order = []
    track_keys = ["momentum_GeV", "rigidity_GV", "charge", "species", "half"] + list(ref["conditions"])
    for i, r in enumerate(rows):
        tid = r["track"]
        if tid not in tracks:
            tracks[tid] = {"track": tid, "hits": [], "row": {k: r.get(k) for k in track_keys}}
            order.append(tid)
        else:
            for k in track_keys:
                if r.get(k) != tracks[tid]["row"][k]:
                    raise InputError(f"hits file: track {tid} has different {k} values on its rows")
        dep = _finite(r["deposit_keV"], f"row {i + 1} deposit_keV")
        path_cm = _positive(r["path_cm"], f"row {i + 1} path_cm") if "path_cm" in cols and r.get("path_cm") \
            else None
        sl = [_finite(r[c], f"row {i + 1} {c}") for c in slices if r.get(c) not in (None, "")]
        tracks[tid]["hits"].append({"layer": r["layer"], "deposit": dep, "path": path_cm, "slices": sl})
    return [tracks[t] for t in order], slices


def track_momentum(trk):
    row = trk["row"]
    if row.get("momentum_GeV") not in (None, ""):
        return _positive(row["momentum_GeV"], f"track {trk['track']} momentum_GeV")
    if row.get("rigidity_GV") in (None, "") or row.get("charge") in (None, ""):
        raise InputError(f"track {trk['track']}: needs momentum_GeV, or rigidity_GV and charge")
    q = _finite(row["charge"], f"track {trk['track']} charge")
    if q == 0:
        raise InputError(f"track {trk['track']}: charge must be non-zero for a rigidity")
    return abs(q) * _positive(row["rigidity_GV"], f"track {trk['track']} rigidity_GV")


def conditions_ok(trk, ref):
    bad = []
    for k, (lo, hi) in ref["conditions"].items():
        v = _finite(trk["row"][k], f"track {trk['track']} {k}")
        if not (float(lo) <= v <= float(hi)):
            bad.append(k)
    return bad


def normalised_deposits(trk, ref, counters):
    lp = ref.get("path_length_cm")
    out = {}
    for h in trk["hits"]:
        d = h["deposit"]
        if h["slices"]:
            if abs(sum(h["slices"]) - d) > 1e-6 * max(abs(d), 1.0):
                counters["slice_sum_mismatch"] += 1
        if lp is not None:
            if h["path"] is None:
                raise InputError(f"track {trk['track']}: layer {h['layer']} has no path_cm")
            d = d * lp / h["path"]
        if h["layer"] in out:
            raise InputError(f"track {trk['track']}: layer {h['layer']} appears twice")
        out[h["layer"]] = d
    return out


def log_ratio_sum(deps, block_a, block_b, counters):
    """Sum over layers of log(p_a / p_b); returns (llr, layers_used)."""
    s, used = 0.0, 0
    for layer, x in deps.items():
        pa, pb = block_a["layers"].get(layer), block_b["layers"].get(layer)
        if pa is None or pb is None:
            counters["layer_without_reference"] += 1
            continue
        da, db = density_at(pa, x), density_at(pb, x)
        if da is None or db is None:
            counters["outside_edges"] += 1
            continue
        floor = PDF_FLOOR * max(max(pa["density"]), max(pb["density"]))
        if da <= 0 or db <= 0:
            counters["floored_bins"] += 1
        s += math.log(max(da, floor)) - math.log(max(db, floor))
        used += 1
    return s, used


def parse_pairs(text, species):
    if not text:
        return [(a, b) for i, a in enumerate(species) for b in species[i + 1:]], True
    pairs = []
    for item in text.split(","):
        try:
            a, b = item.split(":")
        except ValueError:
            raise InputError(f"--pairs {item!r}: use A:B") from None
        if a not in species or b not in species:
            raise InputError(f"--pairs {item!r}: unknown species (references have {species})")
        pairs.append((a, b))
    return pairs, False


def score_track(trk, ref, pairs, counters):
    rad = ref["radiator"]
    masses = ref.get("species_mass_GeV") or {}
    out = {"track": trk["track"]}
    p = track_momentum(trk)
    out["momentum_GeV"] = p
    hyp_names = sorted({h for pr in pairs for h in pr})
    hyps = {}
    for h in hyp_names:
        row = {}
        m = masses.get(h)
        if m is not None:
            g = lorentz_gamma(p, m)
            row["gamma"] = g
            if rad:
                row["gamma_status"], row["gamma_status_basis"] = gamma_status(
                    g, rad["gamma_thr"], rad["gamma_sat"], rad["formula_set"], rad["onset_curve"])
                row["range_status"] = validity_status(g, rad["_union"], rad["onset_curve"])
            else:
                row["range_status"] = "in-range"
        else:
            row["range_status"] = "in-range"
        hyps[h] = row
    out["hypotheses"] = hyps
    out["llr"] = {f"{a}/{b}": None for a, b in pairs}
    out["layers_used"] = 0
    bad = conditions_ok(trk, ref)
    if bad:
        out["status"] = "conditions-mismatch"
        out["conditions_outside"] = bad
        return out
    bins = ref["bins"]
    if ref["binning"] == "momentum":
        bi = find_bin(bins, p)
        if bi is None or any(hyps[h]["range_status"] == "out-of-range" for h in hyp_names):
            out["status"] = "out-of-range"
            for h in hyp_names:
                if bi is None:
                    hyps[h]["range_status"] = "out-of-range"
            return out
        hyp_bin = {h: bi for h in hyp_names}
    else:
        hyp_bin = {}
        for h in hyp_names:
            if "gamma" not in hyps[h]:
                raise InputError(f"gamma-binned references need species_mass_GeV for {h}")
            bi = find_bin(bins, hyps[h]["gamma"])
            if bi is None:
                hyps[h]["range_status"] = "out-of-range"
            hyp_bin[h] = bi
    deps = normalised_deposits(trk, ref, counters)
    used_max = 0
    any_pair = False
    for a, b in pairs:
        if hyps[a]["range_status"] == "out-of-range" or hyps[b]["range_status"] == "out-of-range":
            continue
        ba, bb = bins[hyp_bin[a]]["species"].get(a), bins[hyp_bin[b]]["species"].get(b)
        if ba is None or bb is None:
            counters["species_missing_in_bin"] += 1
            continue
        any_pair = True
        llr, used = log_ratio_sum(deps, ba, bb, counters)
        used_max = max(used_max, used)
        if used >= ref["min_layers"]:
            out["llr"][f"{a}/{b}"] = llr
    out["layers_used"] = used_max
    if not any_pair:
        out["status"] = "out-of-range"
    elif used_max < ref["min_layers"]:
        out["status"] = "insufficient-layers"
        out["llr"] = {k: None for k in out["llr"]}
    else:
        out["status"] = "ok"
    return out


def new_counters():
    return {"outside_edges": 0, "floored_bins": 0, "layer_without_reference": 0, "species_missing_in_bin": 0,
            "slice_sum_mismatch": 0}


def counter_warnings(counters, slices, warnings):
    if counters["outside_edges"]:
        warnings.append(f"{counters['outside_edges']} layer deposits outside the reference edges contributed no term "
                        "(the edges must cover the full deposit range)")
    if counters["floored_bins"]:
        warnings.append(f"{counters['floored_bins']} terms used the empty-bin floor ({PDF_FLOOR:g} x the largest "
                        "density of the layer)")
    if counters["layer_without_reference"]:
        warnings.append(f"{counters['layer_without_reference']} hits on layers without a reference were skipped")
    if counters["species_missing_in_bin"]:
        warnings.append(f"{counters['species_missing_in_bin']} pairs skipped: a species has no reference in its bin")
    if slices:
        warnings.append("slice charges were read but not multiplied as independent factors (time bins are "
                        "correlated); only the deposit enters the likelihood")
    if counters["slice_sum_mismatch"]:
        warnings.append(f"{counters['slice_sum_mismatch']} hits whose slice charges do not sum to the deposit")


def reference_summary(ref):
    rad = {k: v for k, v in ref["radiator"].items() if not k.startswith("_")}
    return {"version": ref.get("version"), "binning": ref["binning"], "n_bins": len(ref["bins"]),
            "min_layers": ref["min_layers"], "path_length_cm": ref.get("path_length_cm"),
            "conditions": ref["conditions"], "radiator": rad, "reference_status_label": ref.get("status_label")}


def run_score(args, warnings, defaults):
    ref = load_references(args.references, warnings, args.labels)
    tracks, slices = read_hits(args.hits, ref, args.labels)
    species = list(dict.fromkeys(s for b in ref["bins"] for s in b["species"]))
    pairs, defaulted = parse_pairs(args.pairs, species)
    if defaulted:
        defaults.append("--pairs: every pair of the references' species, in their order")
    counters = new_counters()
    rows = [score_track(t, ref, pairs, counters) for t in tracks]
    counter_warnings(counters, slices, warnings)
    tally = {}
    for r in rows:
        tally[r["status"]] = tally.get(r["status"], 0) + 1
    return {"references": reference_summary(ref), "pairs": [f"{a}/{b}" for a, b in pairs],
            "independence": "layers assumed independent", "track_status_counts": tally, "tracks": rows}


# ------------------------------------------------------------------------------------------ efficiency and checks
def wilson(k, n, cl):
    zq = NORMAL.inv_cdf(0.5 + cl / 2.0)
    p = k / n
    den = 1 + zq * zq / n
    c = (p + zq * zq / (2 * n)) / den
    h = zq * math.sqrt(p * (1 - p) / n + zq * zq / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def newcombe(k1, n1, k2, n2, cl):
    """Interval on p1 - p2 (Newcombe's hybrid score, method 10, from Wilson intervals)."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1, cl)
    l2, u2 = wilson(k2, n2, cl)
    d = p1 - p2
    return d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)


def working_point(signal_values, eps):
    """Threshold t with the ceil(eps n) largest signal values at or above it (fixed before background is seen)."""
    vals = sorted(signal_values, reverse=True)
    k = max(1, math.ceil(eps * len(vals) - 1e-9))
    return vals[k - 1]


def eff_block(k, n, cl):
    lo, hi = clopper_pearson(k, n, cl)
    return {"passed": k, "total": n, "efficiency": k / n, "interval": [lo, hi]}


def run_efficiency(args, warnings, defaults):
    p = Path(args.values)
    if not p.is_file():
        raise InputError(f"values file not found: {args.values}")
    eps = _finite(args.signal_efficiency, "--signal-efficiency")
    if not 0 < eps < 1:
        raise InputError("--signal-efficiency must be in (0, 1)")
    cl = _finite(args.cl, "--cl")
    if not 0 < cl < 1:
        raise InputError("--cl must be in (0, 1)")
    edges = [_finite(x, "--bins") for x in args.bins.split(",")]
    if len(edges) < 2 or any(b <= a for a, b in zip(edges, edges[1:])):
        raise InputError("--bins: at least two increasing edges")
    _names, rows = read_csv(p, "values file", args.labels)
    for c in (args.value_column, args.label_column, args.bin_column):
        if not rows or c not in rows[0]:
            raise InputError(f"values file: missing column {c}")
    per = [{"sig": [], "bkg": []} for _ in edges[:-1]]
    skipped = 0
    for i, r in enumerate(rows):
        lab = r[args.label_column]
        if lab not in (args.signal_label, args.background_label):
            skipped += 1
            continue
        x = _finite(r[args.bin_column], f"row {i + 1} {args.bin_column}")
        j = bisect.bisect_right(edges, x) - 1
        if x == edges[-1]:
            j = len(edges) - 2
        if j < 0 or j >= len(edges) - 1:
            skipped += 1
            continue
        per[j]["sig" if lab == args.signal_label else "bkg"].append(_finite(r[args.value_column], f"row {i + 1}"))
    if skipped:
        warnings.append(f"{skipped} rows outside the bins or with another label were skipped")
    out = []
    for j, b in enumerate(per):
        row = {"bin": [edges[j], edges[j + 1]], "signal_events": len(b["sig"]), "background_events": len(b["bkg"])}
        if not b["sig"]:
            row["status"] = "no-signal"
            out.append(row)
            continue
        t = working_point(b["sig"], eps)
        ks = sum(v >= t for v in b["sig"])
        row.update({"threshold": t, "signal": eff_block(ks, len(b["sig"]), cl)})
        if b["bkg"]:
            kb = sum(v >= t for v in b["bkg"])
            bk = eff_block(kb, len(b["bkg"]), cl)
            row["background"] = bk
            if kb > 0:
                row["rejection"] = len(b["bkg"]) / kb
                row["rejection_interval"] = [1.0 / bk["interval"][1], 1.0 / bk["interval"][0]]
            else:
                row["rejection"] = None
                row["rejection_lower_limit"] = 1.0 / bk["interval"][1]
        row["status"] = "ok"
        out.append(row)
    return {"bin_column": args.bin_column, "target_signal_efficiency": eps, "cl": cl,
            "interval": "Clopper-Pearson, central", "convention": "working point fixed on the signal sample before "
            "the background is counted; value >= threshold is signal-like; rejection = 1 / background efficiency",
            "bins": out}


def tolerances(args, eps):
    just = (args.justification or "").strip()
    default_tol = SIGNAL_TOL_FACTOR * (1.0 - eps)
    tol = default_tol if args.signal_tolerance is None else _positive(args.signal_tolerance, "--signal-tolerance")
    frac = BKG_FRACTION_DEFAULT if getattr(args, "background_fraction", None) is None else \
        _positive(args.background_fraction, "--background-fraction")
    share = INCONCLUSIVE_CAP if args.max_inconclusive is None else _finite(args.max_inconclusive,
                                                                           "--max-inconclusive")
    if not 0 <= share < 1:
        raise InputError("--max-inconclusive must be in [0, 1)")
    over = [n for n, v, d in (("--signal-tolerance", tol, default_tol), ("--background-fraction", frac,
                              BKG_FRACTION_DEFAULT), ("--max-inconclusive", share, INCONCLUSIVE_CAP)) if v > d + 1e-12]
    if over and not just:
        raise InputError(f"{', '.join(over)} above the page's default needs --justification")
    return tol, frac, share, over, just


def combine(bin_rows, share_cap):
    states = [b["bin_status"] for b in bin_rows]
    n = len(states)
    n_inc = states.count("inconclusive")
    if "failed" in states:
        return "failed"
    if n == 0 or n_inc == n or n_inc / n > share_cap + 1e-12:
        return "inconclusive"
    return "passed"


def species_bin(trk, ref, p, species_name, bins):
    if ref["binning"] == "momentum":
        return find_bin(bins, p)
    m = (ref.get("species_mass_GeV") or {}).get(species_name)
    if m is None:
        raise InputError(f"gamma-binned references need species_mass_GeV for {species_name}")
    return find_bin(bins, lorentz_gamma(p, m))


def run_closure(args, warnings, defaults):
    ref = load_references(args.references, warnings, args.labels)
    tracks, slices = read_hits(args.hits, ref, args.labels, need_species=True, need_half=True)
    eps = _finite(args.signal_efficiency, "--signal-efficiency")
    if not 0 < eps < 1:
        raise InputError("--signal-efficiency must be in (0, 1)")
    alpha = _finite(args.alpha, "--alpha")
    if not 0 < alpha < 1:
        raise InputError("--alpha must be in (0, 1)")
    tol, frac, share, over, just = tolerances(args, eps)
    min_bkg = int(args.min_background)
    bins = ref["bins"]
    n_bins = len(bins)
    level = (1.0 - alpha) ** (1.0 / n_bins)
    sig, bkg = args.signal, args.background
    counters = new_counters()
    samples_by_bin = [{"ref": {"sig": [], "bkg": []}, "test": {"sig": [], "bkg": []}} for _ in bins]
    skipped = 0
    for trk in tracks:
        sp, half = trk["row"]["species"], trk["row"]["half"]
        if sp not in (sig, bkg) or half not in ("ref", "test"):
            skipped += 1
            continue
        if conditions_ok(trk, ref):
            skipped += 1
            continue
        p = track_momentum(trk)
        bi = species_bin(trk, ref, p, sp, bins)
        if bi is None:
            skipped += 1
            continue
        bs, bb = bins[bi]["species"].get(sig), bins[bi]["species"].get(bkg)
        if bs is None or bb is None:
            skipped += 1
            continue
        llr, used = log_ratio_sum(normalised_deposits(trk, ref, counters), bs, bb, counters)
        if used < ref["min_layers"]:
            skipped += 1
            continue
        samples_by_bin[bi][half]["sig" if sp == sig else "bkg"].append(llr)
    counter_warnings(counters, slices, warnings)
    if skipped:
        warnings.append(f"{skipped} tracks skipped (other species or half, conditions, range or too few layers)")
    rows = []
    for bi, d in enumerate(samples_by_bin):
        b = bins[bi]
        row = {"bin": [b["low"], b["high"]], "counts": {h: {k: len(v) for k, v in d[h].items()} for h in d}}
        if not d["ref"]["sig"] or not d["test"]["sig"] or not d["ref"]["bkg"] or not d["test"]["bkg"]:
            row["bin_status"] = "inconclusive"
            row["reason"] = "a half has no signal or no background events"
            rows.append(row)
            continue
        t = working_point(d["ref"]["sig"], eps)
        ksr, nsr = sum(v >= t for v in d["ref"]["sig"]), len(d["ref"]["sig"])
        kst, nst = sum(v >= t for v in d["test"]["sig"]), len(d["test"]["sig"])
        kbr, nbr = sum(v >= t for v in d["ref"]["bkg"]), len(d["ref"]["bkg"])
        kbt, nbt = sum(v >= t for v in d["test"]["bkg"]), len(d["test"]["bkg"])
        ds = newcombe(kst, nst, ksr, nsr, level)
        db = newcombe(kbt, nbt, kbr, nbr, level)
        br_lo, br_hi = clopper_pearson(kbr, nbr, level)
        eb_ref = kbr / nbr
        s_half = 0.5 * (ds[1] - ds[0])
        b_half_ref = 0.5 * (br_hi - br_lo)
        row.update({"threshold": t, "signal_efficiency": {"ref": ksr / nsr, "test": kst / nst},
                    "signal_difference_interval": list(ds), "signal_half_width": s_half,
                    "background_efficiency": {"ref": eb_ref, "test": kbt / nbt},
                    "background_difference_interval": list(db), "background_ref_interval": [br_lo, br_hi],
                    "background_ref_passing": kbr})
        if ds[0] > 0 or ds[1] < 0 or db[0] > 0 or db[1] < 0:
            row["bin_status"] = "failed"
        elif s_half > tol or kbr < min_bkg or eb_ref <= 0 or b_half_ref > frac * eb_ref:
            row["bin_status"] = "inconclusive"
        else:
            row["bin_status"] = "passed"
        rows.append(row)
    check = combine(rows, share)
    return {"check": "closure", "check_status": check, "references": reference_summary(ref),
            "signal": sig, "background": bkg, "target_signal_efficiency": eps, "alpha": alpha, "n_bins": n_bins,
            "per_bin_level": level, "level_rule": "(1 - alpha)^(1/n_bins) (Sidak; the page's convention)",
            "signal_tolerance": tol, "background_fraction": frac, "min_background": min_bkg,
            "max_inconclusive_share": share, "tolerances_above_default": over, "justification": just or None,
            "interval": "Newcombe hybrid score (Wilson) on differences; Clopper-Pearson on the reference half",
            "bins": rows}


def rebinned_species_bins(ref, name):
    """[(gamma_lo, gamma_hi, bin index)] of one species: momentum bins mapped through its mass (a copy)."""
    m = (ref.get("species_mass_GeV") or {}).get(name)
    if m is None:
        return None
    out = []
    for i, b in enumerate(ref["bins"]):
        if name in b["species"]:
            out.append((lorentz_gamma(b["low"], m), lorentz_gamma(b["high"], m), i))
    return out


def run_negative_control(args, warnings, defaults):
    ref = load_references(args.references, warnings, args.labels)
    tracks, slices = read_hits(args.hits, ref, args.labels, need_species=True, need_half=True)
    eps = _finite(args.signal_efficiency, "--signal-efficiency")
    if not 0 < eps < 1:
        raise InputError("--signal-efficiency must be in (0, 1)")
    alpha = _finite(args.alpha, "--alpha")
    if not 0 < alpha < 1:
        raise InputError("--alpha must be in (0, 1)")
    args.background_fraction = None
    tol, _frac, share, over, just = tolerances(args, eps)
    edges = [_positive(x, "--gamma-bins") for x in args.gamma_bins.split(",")]
    if len(edges) < 2 or any(b <= a for a, b in zip(edges, edges[1:])):
        raise InputError("--gamma-bins: at least two increasing edges")
    n_bins = len(edges) - 1
    level = (1.0 - alpha) ** (1.0 / n_bins)
    sig, ctl, bkg = args.signal, args.control, args.background
    masses = ref.get("species_mass_GeV") or {}
    base = {"check": "negative-control", "references": reference_summary(ref), "signal": sig, "control": ctl,
            "background": bkg, "target_signal_efficiency": eps, "alpha": alpha, "n_bins": n_bins,
            "per_bin_level": level, "signal_tolerance": tol, "max_inconclusive_share": share,
            "tolerances_above_default": over, "justification": just or None,
            "estimator": "each track scored with the reference bin of its own gamma (true species mass)",
            "claim_rule": "an inconclusive or inapplicable control is not done and claims no momentum independence; "
                          "a pass covers only the reference version tested; a separation means the estimator uses "
                          "momentum or mismatched references, not TR"}
    for name in (sig, ctl):
        if name not in masses:
            raise InputError(f"species_mass_GeV must give the mass of {name}")
    if ref["binning"] == "gamma":
        maps = {s: [(b["low"], b["high"], i) for i, b in enumerate(ref["bins"])] for s in (sig, bkg)}
        base["reference_copy"] = "gamma-binned as given"
    else:
        maps = {s: rebinned_species_bins(ref, s) for s in (sig, bkg)}
        base["reference_copy"] = "momentum bins rebinned to gamma through each species' mass (a copy)"
        if any(v is None for v in maps.values()):
            return {**base, "check_status": "inapplicable", "done": False, "momentum_independence": "not shown",
                    "reason": f"no mass for {bkg}: the momentum-binned references cannot be rebinned"}
    bin_refs = []
    for j in range(n_bins):
        lo, hi = edges[j], edges[j + 1]
        pick = {}
        for s in (sig, bkg):
            hit = [i for a, b, i in maps[s] if a <= lo and hi <= b]
            pick[s] = hit[0] if hit else None
        bin_refs.append(pick)
    if any(None in p.values() for p in bin_refs):
        bad = [[edges[j], edges[j + 1]] for j, p in enumerate(bin_refs) if None in p.values()]
        return {**base, "check_status": "inapplicable", "done": False, "momentum_independence": "not shown",
                "reason": f"gamma bins {bad} are not inside one (rebinned) reference bin of both {sig} and {bkg}"}
    counters = new_counters()
    samples_by_bin = [{"ref_sig": [], "test_sig": [], "ctl": []} for _ in range(n_bins)]
    skipped = 0
    for trk in tracks:
        sp, half = trk["row"]["species"], trk["row"]["half"]
        if sp not in (sig, ctl) or conditions_ok(trk, ref):
            skipped += 1
            continue
        g = lorentz_gamma(track_momentum(trk), masses[sp])
        j = bisect.bisect_right(edges, g) - 1
        if g == edges[-1]:
            j = n_bins - 1
        if not 0 <= j < n_bins:
            skipped += 1
            continue
        bs = ref["bins"][bin_refs[j][sig]]["species"][sig]
        bb = ref["bins"][bin_refs[j][bkg]]["species"].get(bkg)
        if bb is None:
            skipped += 1
            continue
        llr, used = log_ratio_sum(normalised_deposits(trk, ref, counters), bs, bb, counters)
        if used < ref["min_layers"]:
            skipped += 1
            continue
        if sp == ctl:
            samples_by_bin[j]["ctl"].append(llr)
        elif half == "ref":
            samples_by_bin[j]["ref_sig"].append(llr)
        elif half == "test":
            samples_by_bin[j]["test_sig"].append(llr)
        else:
            skipped += 1
    counter_warnings(counters, slices, warnings)
    if skipped:
        warnings.append(f"{skipped} tracks skipped (other species, conditions, gamma range or too few layers)")
    rows = []
    for j, d in enumerate(samples_by_bin):
        row = {"gamma_bin": [edges[j], edges[j + 1]], "counts": {k: len(v) for k, v in d.items()}}
        if not d["ref_sig"] or not d["test_sig"] or not d["ctl"]:
            row["bin_status"] = "inconclusive"
            row["reason"] = "no reference-half signal, test-half signal or control events"
            rows.append(row)
            continue
        t = working_point(d["ref_sig"], eps)
        kc, nc = sum(v >= t for v in d["ctl"]), len(d["ctl"])
        ke, ne = sum(v >= t for v in d["test_sig"]), len(d["test_sig"])
        iv = newcombe(kc, nc, ke, ne, level)
        half_w = 0.5 * (iv[1] - iv[0])
        row.update({"threshold": t, "control_efficiency": kc / nc, "signal_test_efficiency": ke / ne,
                    "control_rejection": (nc / kc) if kc else None, "difference_interval": list(iv),
                    "half_width": half_w})
        if iv[0] > 0 or iv[1] < 0:
            row["bin_status"] = "failed"
        elif half_w > tol:
            row["bin_status"] = "inconclusive"
        else:
            row["bin_status"] = "passed"
        rows.append(row)
    check = combine(rows, share)
    res = {**base, "check_status": check, "bins": rows}
    if check == "failed":
        res["note"] = ("a simulated bremsstrahlung difference may be reported beside this failure, never instead of "
                       "it: a momentum-using estimator reproduces it")
    res["done"] = check in ("passed", "failed")
    if check != "passed":
        res["momentum_independence"] = "not shown"
    return res


# --------------------------------------------------------------------------------------------------------- main
def build_parser():
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    w = sub.add_parser("window", help="gamma_thr, gamma_sat, omega_max and per-hypothesis gamma statuses")
    w.add_argument("--l1-um", type=float, required=True, help="foil thickness (um)")
    w.add_argument("--l2-um", type=float, required=True, help="spacing between foils (um)")
    w.add_argument("--omega1-ev", type=float, required=True, help="foil plasma energy hbar omega1 (eV)")
    w.add_argument("--formula-set", required=True, choices=("analytic", "practical"))
    w.add_argument("--hypothesis", action="append", help="NAME=MASS_GEV (repeatable)")
    w.add_argument("--momentum", type=float, help="GeV/c")
    w.add_argument("--rigidity", type=float, help="GV (with --charge)")
    w.add_argument("--charge", type=float)
    w.add_argument("--onset-range", type=float, nargs=2, metavar=("LO", "HI"))
    w.add_argument("--onset-rise", type=float)
    w.add_argument("--onset-plateau", type=float)
    w.add_argument("--validity", action="append", help="SPECIES=LO:HI, tuned-radiator validity in gamma (repeatable)")
    s = sub.add_parser("spectrum", help="TR spectrum and yield; optional comparison with a simulation column")
    s.add_argument("--configuration", required=True, choices=("interface", "foil", "stack"))
    s.add_argument("--gamma", type=float, required=True)
    s.add_argument("--charge", type=float, default=1.0, help="charge number z (default 1)")
    s.add_argument("--foil-plasma-ev", type=float)
    s.add_argument("--foil-density", type=float, help="g/cm3")
    s.add_argument("--foil-z-over-a", type=float)
    s.add_argument("--gap-plasma-ev", type=float, help="0 for vacuum")
    s.add_argument("--gap-density", type=float, help="g/cm3")
    s.add_argument("--gap-z-over-a", type=float)
    s.add_argument("--foil-um", type=float)
    s.add_argument("--gap-um", type=float)
    s.add_argument("--n-foils", type=int)
    s.add_argument("--foil-attenuation", help="CSV energy_keV, mu_over_rho_cm2_g or absorption_length_cm")
    s.add_argument("--gap-attenuation", help="CSV as --foil-attenuation")
    s.add_argument("--no-absorption", action="store_true", help="state that the stack has no absorption")
    s.add_argument("--detector-attenuation", help="CSV for the detecting gas")
    s.add_argument("--detector-density", type=float, help="g/cm3 (with mu_over_rho tables)")
    s.add_argument("--detector-thickness-cm", type=float)
    s.add_argument("--energy-min", type=float, required=True, help="keV")
    s.add_argument("--energy-max", type=float, required=True, help="keV")
    s.add_argument("--points", type=int, default=201, help="log-spaced energies (default 201)")
    s.add_argument("--compare-csv", help="per-event simulation output to compare with the reference")
    s.add_argument("--column", default="xtr_created_MeV", help="column of --compare-csv (default xtr_created_MeV)")
    s.add_argument("--compare-unit", choices=("MeV", "keV"), default="MeV")
    s.add_argument("--compare-quantity", choices=("exit", "detected"), default="exit")
    s.add_argument("--tolerance", type=float, help="relative tolerance, fixed before the comparison")
    s.add_argument("--cl", type=float, default=0.95, help="confidence level of the mean's interval (default 0.95)")
    s.add_argument("--min-events", type=int, default=30, help="fewer events give inconclusive (default 30)")
    sc = sub.add_parser("score", help="per-track log-likelihood ratios and statuses")
    sc.add_argument("hits")
    sc.add_argument("--references", required=True)
    sc.add_argument("--pairs", help="A:B,C:D (default: every pair of the references' species)")
    ef = sub.add_parser("efficiency", help="signal and background efficiency, rejection versus a bin variable")
    ef.add_argument("values")
    ef.add_argument("--value-column", default="llr")
    ef.add_argument("--label-column", default="species")
    ef.add_argument("--bin-column", default="momentum_GeV")
    ef.add_argument("--signal-label", required=True)
    ef.add_argument("--background-label", required=True)
    ef.add_argument("--bins", required=True, help="comma-separated edges")
    ef.add_argument("--signal-efficiency", type=float, required=True)
    ef.add_argument("--cl", type=float, default=0.6827)
    for name, helptext in (("closure", "closure test on two halves"),
                           ("negative-control", "electrons against radiator-first muons at equal beta gamma")):
        c = sub.add_parser(name, help=helptext)
        c.add_argument("hits")
        c.add_argument("--references", required=True)
        c.add_argument("--signal", required=True)
        c.add_argument("--background", required=True)
        c.add_argument("--signal-efficiency", type=float, required=True)
        c.add_argument("--alpha", type=float, default=0.05)
        c.add_argument("--signal-tolerance", type=float, help="default 0.25 (1 - eps_target)")
        c.add_argument("--max-inconclusive", type=float, help="default and cap 0.3")
        c.add_argument("--justification", help="the record's reason for a tolerance above its default")
        if name == "closure":
            c.add_argument("--background-fraction", type=float, help="default 0.5")
            c.add_argument("--min-background", type=int, default=MIN_BKG_DEFAULT)
        else:
            c.add_argument("--control", required=True)
            c.add_argument("--gamma-bins", required=True, help="comma-separated gamma edges")
    for sp in sub.choices.values():
        add_status_argument(sp, default=None, help_text="artifact status label added to the labels the inputs carry "
                            "(default none given: unvalidated); observed or validated-in-scope is refused when an "
                            "input carries a sticky label")
    return parser


DEFAULTED = {"spectrum": ("--charge", "--points", "--column", "--compare-unit", "--compare-quantity", "--cl",
                          "--min-events"),
             "efficiency": ("--value-column", "--label-column", "--bin-column", "--cl"),
             "closure": ("--alpha", "--signal-tolerance", "--max-inconclusive", "--background-fraction",
                         "--min-background"),
             "negative-control": ("--alpha", "--signal-tolerance", "--max-inconclusive")}
RUNNERS = {"window": run_window, "spectrum": run_spectrum, "score": run_score, "efficiency": run_efficiency,
           "closure": run_closure, "negative-control": run_negative_control}


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    defaults = [k for k in DEFAULTED.get(args.command, ()) if k not in given]
    if args.command == "spectrum" and args.compare_csv is None:
        defaults = [k for k in defaults if k in ("--charge", "--points")]
    warnings = []
    inputs = {k: v for k, v in vars(args).items() if k != "status"}
    labels = args.labels = Labels(args.status)
    try:
        result = RUNNERS[args.command](args, warnings, defaults)
        check = result.get("check_status")
        if check is None and isinstance(result.get("comparison"), dict):
            check = result["comparison"]["check_status"]
        status = CHECK_RUN_STATUS[check] if check else "ok"
        out = labels.stamp({"status": status, "label": LABEL, "command": args.command, "inputs": inputs,
                            "defaults_used": defaults, "warnings": warnings, **result})
    except InputError as exc:
        out = labels.stamp({"status": "rejected", "inputs": inputs, "error": str(exc)})
    except (OverflowError, ZeroDivisionError, ValueError) as exc:
        out = labels.stamp({"status": "rejected", "inputs": inputs, "error": f"numerical range: {exc}"})
    try:
        text = json.dumps(out, indent=2, allow_nan=False)
    except ValueError:
        out = labels.stamp({"status": "rejected", "error": "a result is not finite"})
        text = json.dumps(out, indent=2)
    print(text)
    return exit_code(out["status"])


if __name__ == "__main__":
    raise SystemExit(main())

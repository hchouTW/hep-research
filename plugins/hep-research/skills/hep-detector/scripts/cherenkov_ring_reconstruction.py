#!/usr/bin/env python3
"""Per-photon Cherenkov-angle reconstruction for ring-imaging counters: per-hit angle, per-pixel (binary) Poisson
likelihood per mass hypothesis, the velocity likelihood, charge from the yield, and the closure and negative-control
checks of the Tool hooks of <plugin root>/skills/hep-detector/references/cherenkov-ring-reconstruction.md.
DIRC and time-of-propagation counters: cherenkov_time_imaging.py (same folder).

Subcommands (every one reads one JSON file, format cherenkov-ring-input/1):
  reconstruct     --input FILE [--out FILE] [--status LABEL]
  check-discrete  --input FILE [--out FILE] [--status LABEL]   (block "check_discrete" required)
  check-velocity  --input FILE [--out FILE] [--status LABEL]   (block "check_velocity" required)

Conventions: lengths mm, momenta GeV/c, angles rad, times ns, natural log, Delta ln L = ln L_h - ln L_ref
(reference_hypothesis). Radiator faces and the detection plane are perpendicular to z; tracks run towards +z.

Input (cherenkov-ring-input/1):
  hypotheses: names of pid_separation_power.py's mass table (e, mu, pi, K, p, d, He3, He4) or
      {"name", "mass_gev", "charge"}; reference_hypothesis: one of them.
  radiators: [{"name", "z_entry_mm", "thickness_mm", "photons_per_mm" (N_0: photons emitted per mm per unit
      sin^2 theta_c for Z = 1 in the detected band, before transmission and detection), "single_photon_sigma_rad",
      "emission_fraction" (depth of the mean emission point as a fraction of the thickness, default 0.5, reported),
      "absorption_length_mm", "scattering_length_mm" (optional; transmission exp(-d / Lambda) from the mean emission
      point, 1/Lambda the sum of both inverses), "tiles": [{"id", "x_range_mm", "y_range_mm", "index",
      "absorption_length_mm", "scattering_length_mm"}]}] (a tile's own lengths replace the radiator's, key by key).
      A tile index is a number; or {"value", "slope": {VAR: dn/dVAR}, "reference": {VAR: v0}} with the event's (or the
      top-level) "conditions" {VAR: v} (temperature, pressure or a monitoring value); or a table {"wavelength_nm",
      "value", "weight"} whose weighted mean is used (weights default equal). The track position at the mean emission
      depth picks the tile (tiled radiators side by side); every radiator the track crosses is reconstructed.
  optics: {"kind": "proximity", "detection_plane_z_mm", "gap_index" (default 1)}: inverse ray tracing from the mean
      emission point through the radiator exit face (Snell) and the expansion gap; photons beyond total internal
      reflection never reach the plane. Or {"kind": "spherical-mirror", "centre_mm": [x, y, z], "radius_mm",
      "detection_plane_z_mm", "alignment"}: the reflection point S solves a d sin(alpha - 2 beta_S) + R (a sin beta_S -
      d sin(alpha - beta_S)) = 0 by Newton-Raphson from alpha/2 (arXiv:physics/0104033 sec. 4.2, eqs. 3-9); theta_c is
      the angle between the track and ES. Emission point and hits must lie inside the sphere. alignment (optional,
      the measured misalignment): {"tilt_rad": [a_x, a_y], "axis": [x, y, z] (centre to vertex, default [0, 0, 1]),
      "offset_mm": [dx, dy, dz]}: the sphere is rotated about its vertex V = centre + radius * axis by a_x about x,
      then a_y about y, and shifted by offset; the aligned centre is reported (aligned_mirror_centre_mm).
  pixels: {"grid": {"nx", "ny", "pitch_mm", "size_mm", "x0_mm", "y0_mm"} (pixel id = iy * nx + ix, centre
      x0 + ix pitch, y0 + iy pitch) or "list": [{"id", "x_mm", "y_mm", "size_mm"}]; "efficiency" (default 1),
      "efficiency_map" {id: eff}, "dead": [ids] (dead pixels are excluded from the likelihood, never counted as unhit),
      "background_per_pixel" (expected random hits per pixel and event in the window) and "background_map" {id: b},
      "subdivisions" (the pixel is integrated on an m x m midpoint grid; default "auto": per pixel the smallest m,
      3 to 16, whose sub-cell spans at most 0.25 sigma in theta; an integer 1 to 8 fixes m. A warning is given when
      a sub-cell spans half a sigma or more: with a fixed m, or with "auto" at its cap of 16 (small sigma on coarse
      pixels); and when the span cannot be computed (a point a quarter pixel from the centre is not reached, e.g. a
      pixel at the edge of a mirror's sphere): "auto" then uses 16. The midpoint error in Delta ln L falls as 1/m^2,
      depends on the event and grows with the number of hits in a hypothesis's tail: on synthetic events it was 0.02
      to 2.4 at m = 3, and at "auto" (uncapped) about 0.3 % of |Delta ln L| or less, up to 0.19 on a Delta ln L of
      -56 with 33 tail hits)}.
  window_sigmas (default 3), overlap_fraction (default 0.5), time_window_ns [t1, t2] (optional; hits outside are
  dropped), velocity {"background_fraction"} (optional), report_pixel_expectations (bool, default false; also
  reports per radiator the subdivision m used per pixel, pixel_subdivisions).
  events: [{"id", "conditions", "hits": [{"pixel", "photoelectrons" (default 1), "time_ns"}], "tracks": [{"id",
      "position_mm", "direction", "momentum_gev", "covariance" (an object, echoed; its "direction_rad2", the
      2 x 2 covariance of the direction's small angles about two perpendicular axes, gives the track direction width
      sqrt((C_11 + C_22) / 2), the azimuth average, reported as track_direction_sigma_rad and added in quadrature to
      the single-photon width: an approximation, the error being common to the track's photons), "direction_sigma_rad"
      (optional, that width given directly; not together with direction_rad2), and for the checks "true_species" or "reference"}]}].

Model: per live pixel i, n_h,i = sum over the radiators of eff_i T_i N_gamma,h integral_pixel G(theta - theta_h;
sigma) / (2 pi) dtheta dphi + b_i, N_gamma,h = Z^2 N_0 L sin^2 theta_h, theta_h from cos theta_h = 1 / (n beta_h), the
Jacobian d(theta, phi)/d(x, y) by central differences over each sub-cell of the midpoint grid. Binary pixels: ln L_h = -N_h +
sum_hit [n_h,i + ln(1 - exp(-n_h,i))], N_h = sum over all live pixels (arXiv:2008.06251 sec. 3, eqs. 2-5; the
review's eq. 3 drops the n_h,i term of the hit sum, which with N_h over all pixels is hypothesis dependent: derived
here, not copied). Per radiator the same likelihood with that radiator's signal alone is reported too.
Velocity: L(theta) = prod_i [(1 - b) G(theta_i - theta; sigma) + b / D]^(n_i) over the hits in [0, theta_max + 5
sigma] (D that width; the residual is the per-hit angle, not a distance on the plane), maximized on a grid of sigma/5
and refined by golden section; sigma(theta_c) from the curvature; beta = 1 / (n cos theta_c), sigma(beta) = beta tan
theta_c sigma(theta_c) (arXiv:hep-ex/0210044 sec. 2, eqs. 2-3; PDG 2026 eq. 35.12). b defaults to the expected
background in that range over the observed photoelectrons (reported). Charge: Z^2 = N_pe / (N_0 L sin^2 theta_c
eps_tot), N_pe the photoelectrons within window_sigmas of theta_c minus the expected background there, eps_tot the
detected fraction (transmission, visible ring on live pixels, efficiency) in the same window (arXiv:0709.2154 eq. 3;
arXiv:hep-ex/0210044 eqs. 4-6).

Per-track statuses: out-of-acceptance (no radiator crossed), below-threshold (no hypothesis radiates), no-ring (no
live hit within window_sigmas of a radiating hypothesis), overlap (more than overlap_fraction of the track's in-window
hits are in the window of another track's best hypothesis), ok. Statuses in that order of precedence.

check-discrete block: momentum_edges_gev, min_tracks, separation_threshold (in measured per-track widths),
  median_margin, working_point_cut, misid_margin, control_min_widths, momentum_range_in_use_gev [lo, hi],
  measured_width_rad (a number, or {species: number or one per bin}), radiator (default the first). Every value is
  required and echoed: they are fixed before the check runs. Per species (true_species) and momentum bin: below
  min_tracks inconclusive; pairs (true, h) with |theta_true - theta_h| / width above separation_threshold at the
  bin's median momentum are tested (theta 0 below threshold), the others listed; tested pairs need median
  Delta ln L(true - h) > median_margin and a fraction below working_point_cut at most the Gaussian expectation
  1 - Phi((S^2/2 - cut) / S) plus misid_margin. Negative control per tested h: momenta scaled by m_h/m_true (same beta
  under h), only where the true species still radiates and its scaled and unscaled angles differ by more than
  control_min_widths widths (others listed, not counted); each rerun must give median Delta ln L(true - h) <= 0. A bin
  fails if a test fails or a control passes; with no tested pair it is inconclusive.
check-velocity block: momentum_edges_gev, min_tracks, pull_mean_margin, pull_width_margin, reference_error_fraction,
  z2_peak_margin, z2_width_max, momentum_scale_factor, control_min_spreads (must exceed pull_mean_margin),
  n0_scale_factor (its Z^2 shift must exceed z2_peak_margin, else the input is rejected), momentum_range_in_use_gev,
  radiator. Tracks carry reference {"mass_gev", "charge", "momentum_relative_error"} (beta from momentum,
  Delta beta / beta = (Delta p / p) / gamma^2) or {"beta", "beta_sigma", "charge"} from an independent detector. Per
  (charge, mass) and bin: pull mean within its margin; pull width within its margin of 1 only where the median
  reference error is below reference_error_fraction of the median RICH error (else listed as not tested); Z^2 median
  within z2_peak_margin of Z^2 and its width (1.4826 MAD) at most z2_width_max. Controls: momenta scaled by
  momentum_scale_factor, only where that moves the expected beta by more than control_min_spreads times the measured
  beta spread about the reference (others listed); N_0 scaled by n0_scale_factor. Each control must fail.
Both checks: worst bin decides (failed, then inconclusive, then passed); inconclusive if no bin qualifies or the
qualifying bins of a species miss the momentum range in use; inconclusive is not a pass.

Labels: a top-level status, status_label or status_labels key in the input carries its sticky labels
(contracts/validate.py STICKY_STATUSES); --status is added, never replaces them; an upgrading --status is refused when
a sticky label is carried. No output of this tool has been compared with a qualifying RICH dataset: results are
unvalidated, or synthetic on synthetic inputs (the shipped example assets/ring-reconstruction.example.json).
Output: JSON with status (core.status run status), check_status for the checks, the labels, label "[General
method]", conventions, warnings and the results. Exit codes: 0 ok or passed; 1 failed; 2 invalid input (rejected);
3 inconclusive (status incomplete).
Run: python3 <plugin root>/skills/hep-detector/scripts/cherenkov_ring_reconstruction.py reconstruct \\
         --input <plugin root>/skills/hep-detector/assets/ring-reconstruction.example.json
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
import json
import math
import re
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
sys.path.insert(0, str(Path(__file__).resolve().parent))
from contracts.validate import NOT_OBSERVED_STATUSES, STICKY_STATUSES, UPGRADED  # noqa: E402
from core.status import ARTIFACT_LABELS, DEFAULT_LABEL, RUN_STATUSES, artifact_labels, exit_code  # noqa: E402
from pid_separation_power import CHARGES, MASSES_GEV  # noqa: E402

LABEL = "[General method]"
FORMAT = "cherenkov-ring-input/1"
TWO_PI = 2.0 * math.pi
SQRT_TWO_PI = math.sqrt(TWO_PI)
NORMAL = statistics.NormalDist()
AUTO_SUBDIV = (3, 16)  # range of the automatic per-pixel subdivision m
AUTO_SPAN = 0.25  # its sub-cell spans at most this many sigma in theta
COARSE_SPAN = 0.5  # a fixed subdivision whose sub-cell spans this many sigma or more is warned about
CHECK_RUN_STATUS = {"passed": "passed", "failed": "failed", "inconclusive": "incomplete"}
SEVERITY = {"failed": 0, "inconclusive": 1, "passed": 2}
CONVENTIONS = {"length": "mm", "momentum": "GeV/c", "angle": "rad", "time": "ns", "log": "natural",
               "delta_ln_likelihood": "ln L_h - ln L_ref", "beam_axis": "+z, radiator faces and plane normal to z",
               "binary_pixel": "ln L_h = -N_h + sum_hit [n_h,i + ln(1 - exp(-n_h,i))], N_h over all live pixels",
               "N_h": "includes the expected background of every live pixel"}
MAD_SCALE = 1.4826


class InputError(ValueError):
    """Invalid input or arguments (status rejected, exit 2)."""


# ----------------------------------------------------------------------------------------------------- labels
LABEL_KEYS = ("status", "status_label", "status_labels")
TOKEN_SPLIT = re.compile(r"[,;\s]+")


def label_precedence(label):
    if label in STICKY_STATUSES:
        rank = 0 if label == "failed" else 1 if label in NOT_OBSERVED_STATUSES else 3 if label == DEFAULT_LABEL else 2
        return rank, STICKY_STATUSES.index(label)
    return 4, ARTIFACT_LABELS.index(label)


def label_tokens(key, value, what):
    out = []
    for item in value if isinstance(value, list) else [value]:
        if not isinstance(item, str):
            raise InputError(f"{what} {key}: {item!r} is not a status label (a string)")
        for tok in TOKEN_SPLIT.split(item.strip().lower()):
            if not tok:
                continue
            if tok in ARTIFACT_LABELS:
                out.append(tok)
            elif key.lower() == "status" and tok in RUN_STATUSES:
                added = artifact_labels(tok, ())
                if added is None:
                    raise InputError(f"{what} {key}: '{tok}' is a run status after which no artifact may exist")
                out.extend(added)
            else:
                raise InputError(f"{what} {key}: '{tok}' is not a known status label")
    return out


class Labels:
    """Sticky labels carried from the input plus --status (added, never replacing them)."""

    def __init__(self, given):
        self.given = given
        self.carried = []

    def add_doc(self, doc, what):
        if not isinstance(doc, dict):
            return
        for key, value in doc.items():
            if isinstance(key, str) and key.lower() in LABEL_KEYS:
                for x in label_tokens(key, value, what):
                    if x in STICKY_STATUSES and x not in self.carried:
                        self.carried.append(x)
        self.carried.sort(key=label_precedence)
        if self.carried and self.given in UPGRADED:
            raise InputError(f"--status {self.given}: the input carries the sticky label(s) "
                             f"{', '.join(self.carried)}; a run cannot upgrade them")

    def labels(self):
        if self.carried and self.given in UPGRADED:
            return list(self.carried)
        return sorted(set(self.carried) | {self.given or DEFAULT_LABEL}, key=label_precedence)

    def stamp(self, record):
        labels = self.labels()
        return {"status": record["status"], "status_label": labels[0], "status_labels": labels,
                "carried_labels": list(self.carried), "not_observed": any(x in NOT_OBSERVED_STATUSES for x in labels),
                **record}


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps(Labels(None).stamp({"status": "rejected", "error": message}), indent=2))
        self.print_usage(sys.stderr)
        self.exit(exit_code("rejected"), f"{self.prog}: error: {message}\n")


# ------------------------------------------------------------------------------------------------ input helpers
def num(v, what, positive=False, nonneg=False):
    if isinstance(v, bool):
        raise InputError(f"{what}: not a number ({v!r})")
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise InputError(f"{what}: not a number ({v!r})") from None
    if not math.isfinite(x):
        raise InputError(f"{what}: not finite")
    if positive and x <= 0:
        raise InputError(f"{what} must be > 0")
    if nonneg and x < 0:
        raise InputError(f"{what} must be >= 0")
    return x


def vec3(v, what):
    if not isinstance(v, list) or len(v) != 3:
        raise InputError(f"{what}: three numbers expected")
    return [num(x, f"{what}[{i}]") for i, x in enumerate(v)]


def direction_variance(track, what):
    """Azimuth-averaged variance of the per-photon angle from the track direction error: (C_11 + C_22) / 2 of the
    2 x 2 covariance covariance.direction_rad2 of the direction's two small angles about axes perpendicular to the
    track (any orthonormal pair: only the trace enters). 0 without it; the covariance itself is echoed."""
    cov = track.get("covariance")
    if cov is None:
        return 0.0
    if not isinstance(cov, dict):
        raise InputError(f"{what}.covariance: an object ({{\"direction_rad2\": [[c11, c12], [c12, c22]], ...}})")
    m = cov.get("direction_rad2")
    if m is None:
        return 0.0
    w = f"{what}.covariance.direction_rad2"
    if not isinstance(m, list) or len(m) != 2 or not all(isinstance(r, list) and len(r) == 2 for r in m):
        raise InputError(f"{w}: a 2 x 2 matrix")
    (a, b), (b2, c) = [[num(x, w) for x in r] for r in m]
    if b != b2 or a < 0 or c < 0 or a * c < b * b:
        raise InputError(f"{w}: not a symmetric positive semi-definite matrix")
    return 0.5 * (a + c)


def unit(v, what="direction"):
    n = math.sqrt(sum(x * x for x in v))
    if not n > 0:
        raise InputError(f"{what}: zero vector")
    return [x / n for x in v]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def frame(t):
    """Two unit vectors perpendicular to t (and to each other)."""
    seed_axis = [1.0, 0.0, 0.0] if abs(t[0]) < 0.9 else [0.0, 1.0, 0.0]
    e1 = unit(cross(t, seed_axis))
    return e1, cross(t, e1)


def angles_of(u, t, e1, e2):
    c = max(-1.0, min(1.0, dot(u, t)))
    return math.acos(c), math.atan2(dot(u, e2), dot(u, e1))


def wrap(dphi):
    while dphi > math.pi:
        dphi -= TWO_PI
    while dphi < -math.pi:
        dphi += TWO_PI
    return dphi


def gauss(x, s):
    return math.exp(-0.5 * (x / s) ** 2) / (s * SQRT_TWO_PI)


def required(block, key, what):
    if key not in block:
        raise InputError(f"{what}: '{key}' is required (fixed before the check runs)")
    return block[key]


def edges_of(v, what):
    if not isinstance(v, list) or len(v) < 2:
        raise InputError(f"{what}: at least two edges")
    e = [num(x, f"{what}[{i}]") for i, x in enumerate(v)]
    if any(b <= a for a, b in zip(e, e[1:])):
        raise InputError(f"{what}: edges must increase")
    return e


def median(xs):
    return statistics.median(xs) if xs else None


# --------------------------------------------------------------------------------------------------- the model
def parse_hypotheses(items):
    if not isinstance(items, list) or not items:
        raise InputError("hypotheses: a non-empty list")
    out = []
    for i, h in enumerate(items):
        if isinstance(h, str):
            if h not in MASSES_GEV:
                raise InputError(f"hypotheses[{i}]: unknown species {h!r}; use {sorted(MASSES_GEV)} or an object")
            out.append({"name": h, "mass_gev": MASSES_GEV[h], "charge": CHARGES.get(h, 1)})
        elif isinstance(h, dict) and isinstance(h.get("name"), str):
            out.append({"name": h["name"], "mass_gev": num(h.get("mass_gev"), f"hypotheses[{i}].mass_gev", positive=True),
                        "charge": num(h.get("charge", 1), f"hypotheses[{i}].charge", positive=True)})
        else:
            raise InputError(f"hypotheses[{i}]: a name or {{name, mass_gev, charge}}")
    names = [h["name"] for h in out]
    if len(set(names)) != len(names):
        raise InputError("hypotheses: duplicate names")
    return out


def tile_index(tile, conditions, what):
    idx = tile.get("index")
    if isinstance(idx, dict) and "wavelength_nm" in idx:
        values = idx.get("value")
        if not isinstance(values, list) or not values or not isinstance(idx["wavelength_nm"], list) \
                or len(idx["wavelength_nm"]) != len(values):
            raise InputError(f"{what}.index: wavelength_nm and value lists of equal length")
        weights = idx.get("weight", [1.0] * len(values))
        if not isinstance(weights, list) or len(weights) != len(values):
            raise InputError(f"{what}.index: weight list of the same length")
        w = [num(x, f"{what}.index.weight", nonneg=True) for x in weights]
        v = [num(x, f"{what}.index.value", positive=True) for x in values]
        if sum(w) <= 0:
            raise InputError(f"{what}.index: weights sum to zero")
        n = sum(a * b for a, b in zip(w, v)) / sum(w)
    elif isinstance(idx, dict):
        n = num(idx.get("value"), f"{what}.index.value", positive=True)
        slope = idx.get("slope", {}) or {}
        ref = idx.get("reference", {}) or {}
        if not isinstance(slope, dict) or not isinstance(ref, dict):
            raise InputError(f"{what}.index: slope and reference are objects")
        for var, s in slope.items():
            if var not in conditions:
                raise InputError(f"{what}.index: condition {var!r} not given in conditions")
            n += num(s, f"{what}.index.slope.{var}") * (num(conditions[var], f"conditions.{var}")
                                                        - num(ref.get(var, 0.0), f"{what}.index.reference.{var}"))
    else:
        n = num(idx, f"{what}.index", positive=True)
    if n <= 1.0:
        raise InputError(f"{what}: refractive index {n} must exceed 1")
    return n


TRANSMISSION_KEYS = ("absorption_length_mm", "scattering_length_mm")


def inverse_length(radiator, tile, what):
    """1 / Lambda = sum of the inverse absorption and scattering lengths; a tile's own value replaces the radiator's."""
    inv = 0.0
    for key in TRANSMISSION_KEYS:
        v = tile.get(key, radiator.get(key))
        if v is not None:
            inv += 1.0 / num(v, f"{what}.{key}", positive=True)
    return inv


def rotate_xy(v, ax, ay):
    """v rotated by ax about x, then by ay about y (right-handed)."""
    x, y, z = v
    y, z = y * math.cos(ax) - z * math.sin(ax), y * math.sin(ax) + z * math.cos(ax)
    x, z = x * math.cos(ay) + z * math.sin(ay), -x * math.sin(ay) + z * math.cos(ay)
    return [x, y, z]


def aligned_centre(centre, radius, alignment):
    """The curvature centre after the measured tilt about the vertex and offset."""
    if alignment is None:
        return centre
    if not isinstance(alignment, dict):
        raise InputError("optics.alignment: an object")
    tilt = alignment.get("tilt_rad", [0.0, 0.0])
    if not isinstance(tilt, list) or len(tilt) != 2:
        raise InputError("optics.alignment.tilt_rad: two numbers")
    ax, ay = (num(x, "optics.alignment.tilt_rad") for x in tilt)
    axis = unit(vec3(alignment.get("axis", [0.0, 0.0, 1.0]), "optics.alignment.axis"), "optics.alignment.axis")
    off = vec3(alignment.get("offset_mm", [0.0, 0.0, 0.0]), "optics.alignment.offset_mm")
    vertex = [centre[i] + radius * axis[i] for i in range(3)]
    arm = rotate_xy([centre[i] - vertex[i] for i in range(3)], ax, ay)
    return [vertex[i] + arm[i] + off[i] for i in range(3)]


class Model:
    def __init__(self, doc):
        if not isinstance(doc, dict):
            raise InputError("input: a JSON object")
        if doc.get("format") != FORMAT:
            raise InputError(f"input: format must be {FORMAT!r}")
        self.doc = doc
        self.hyps = parse_hypotheses(doc.get("hypotheses"))
        self.names = [h["name"] for h in self.hyps]
        self.ref = doc.get("reference_hypothesis", self.names[0])
        if self.ref not in self.names:
            raise InputError("reference_hypothesis: not among the hypotheses")
        self.conditions = doc.get("conditions", {}) or {}
        self.radiators = self._radiators(doc.get("radiators"))
        self.optics = self._optics(doc.get("optics"))
        self.pixels, self.pixel_by_id, self.subdiv = self._pixels(doc.get("pixels"))
        self.coarse_pixels = 0
        self.unspanned_pixels = 0  # pixel table rows whose sub-cell span could not be computed
        self.window = num(doc.get("window_sigmas", 3.0), "window_sigmas", positive=True)
        self.overlap = num(doc.get("overlap_fraction", 0.5), "overlap_fraction", nonneg=True)
        tw = doc.get("time_window_ns")
        self.time_window = None if tw is None else edges_of(tw, "time_window_ns")[:2]
        vel = doc.get("velocity", {}) or {}
        self.vel_b = None if vel.get("background_fraction") is None else \
            num(vel["background_fraction"], "velocity.background_fraction", nonneg=True)
        if self.vel_b is not None and self.vel_b >= 1:
            raise InputError("velocity.background_fraction must be < 1")
        self.report_pixels = bool(doc.get("report_pixel_expectations", False))
        self.events = doc.get("events")
        if not isinstance(self.events, list) or not self.events:
            raise InputError("events: a non-empty list")

    def _radiators(self, items):
        if not isinstance(items, list) or not items:
            raise InputError("radiators: a non-empty list")
        out = []
        for i, r in enumerate(items):
            w = f"radiators[{i}]"
            if not isinstance(r, dict):
                raise InputError(f"{w}: an object")
            rad = {"name": str(r.get("name", f"radiator{i}")),
                   "z_entry": num(r.get("z_entry_mm"), f"{w}.z_entry_mm"),
                   "thickness": num(r.get("thickness_mm"), f"{w}.thickness_mm", positive=True),
                   "n0": num(r.get("photons_per_mm"), f"{w}.photons_per_mm", positive=True),
                   "sigma": num(r.get("single_photon_sigma_rad"), f"{w}.single_photon_sigma_rad", positive=True),
                   "emission_fraction": num(r.get("emission_fraction", 0.5), f"{w}.emission_fraction", nonneg=True)}
            if rad["emission_fraction"] > 1:
                raise InputError(f"{w}.emission_fraction must be in [0, 1]")
            rad["inv_length"] = inverse_length(r, {}, w)
            tiles = r.get("tiles")
            if not isinstance(tiles, list) or not tiles:
                raise InputError(f"{w}.tiles: a non-empty list")
            rad["tiles"] = []
            for j, t in enumerate(tiles):
                tw = f"{w}.tiles[{j}]"
                if not isinstance(t, dict):
                    raise InputError(f"{tw}: an object")
                xr, yr = edges_of(t.get("x_range_mm"), f"{tw}.x_range_mm"), edges_of(t.get("y_range_mm"), f"{tw}.y_range_mm")
                rad["tiles"].append({"id": str(t.get("id", j)), "x": xr[:2], "y": yr[:2], "raw": t, "what": tw,
                                     "inv_length": inverse_length(r, t, f"{w} / {tw}")})
            out.append(rad)
        return out

    def _optics(self, o):
        if not isinstance(o, dict):
            raise InputError("optics: an object")
        kind = o.get("kind")
        z_det = num(o.get("detection_plane_z_mm"), "optics.detection_plane_z_mm")
        if kind == "proximity":
            gap = num(o.get("gap_index", 1.0), "optics.gap_index", positive=True)
            for r in self.radiators:
                if z_det <= r["z_entry"] + r["thickness"]:
                    raise InputError("optics: the detection plane must lie downstream of every radiator")
            return {"kind": kind, "z_det": z_det, "gap_index": gap}
        if kind == "spherical-mirror":
            centre = vec3(o.get("centre_mm"), "optics.centre_mm")
            radius = num(o.get("radius_mm"), "optics.radius_mm", positive=True)
            return {"kind": kind, "z_det": z_det, "nominal_centre": centre, "radius": radius,
                    "centre": aligned_centre(centre, radius, o.get("alignment"))}
        raise InputError("optics.kind: 'proximity' or 'spherical-mirror'")

    def _pixels(self, p):
        if not isinstance(p, dict):
            raise InputError("pixels: an object")
        eff0 = num(p.get("efficiency", 1.0), "pixels.efficiency", nonneg=True)
        b0 = num(p.get("background_per_pixel", 0.0), "pixels.background_per_pixel", nonneg=True)
        effmap = p.get("efficiency_map", {}) or {}
        bmap = p.get("background_map", {}) or {}
        dead = {str(x) for x in (p.get("dead", []) or [])}
        sub = p.get("subdivisions", "auto")
        if sub != "auto" and (isinstance(sub, bool) or not isinstance(sub, int) or not 1 <= sub <= 8):
            raise InputError("pixels.subdivisions: \"auto\" or an integer from 1 to 8")
        raw = []
        if "grid" in p:
            g = p["grid"]
            if not isinstance(g, dict):
                raise InputError("pixels.grid: an object")
            nx, ny = g.get("nx"), g.get("ny")
            if isinstance(nx, bool) or isinstance(ny, bool) or not isinstance(nx, int) or not isinstance(ny, int) \
                    or nx < 1 or ny < 1 or nx * ny > 100000:
                raise InputError("pixels.grid: nx and ny positive integers (at most 100000 pixels)")
            pitch = num(g.get("pitch_mm"), "pixels.grid.pitch_mm", positive=True)
            size = num(g.get("size_mm", pitch), "pixels.grid.size_mm", positive=True)
            if size > pitch:
                raise InputError("pixels.grid: size_mm exceeds pitch_mm (pixels would overlap)")
            x0, y0 = num(g.get("x0_mm", 0.0), "pixels.grid.x0_mm"), num(g.get("y0_mm", 0.0), "pixels.grid.y0_mm")
            for iy in range(ny):
                for ix in range(nx):
                    raw.append((str(iy * nx + ix), x0 + ix * pitch, y0 + iy * pitch, size))
        elif isinstance(p.get("list"), list) and p["list"]:
            for k, e in enumerate(p["list"]):
                if not isinstance(e, dict):
                    raise InputError(f"pixels.list[{k}]: an object")
                raw.append((str(e.get("id", k)), num(e.get("x_mm"), f"pixels.list[{k}].x_mm"),
                            num(e.get("y_mm"), f"pixels.list[{k}].y_mm"),
                            num(e.get("size_mm"), f"pixels.list[{k}].size_mm", positive=True)))
        else:
            raise InputError("pixels: a grid or a non-empty list")
        pixels, by_id = [], {}
        for pid, x, y, size in raw:
            if pid in by_id:
                raise InputError(f"pixels: duplicate id {pid}")
            px = {"id": pid, "x": x, "y": y, "size": size, "live": pid not in dead,
                  "eff": num(effmap.get(pid, eff0), f"pixels.efficiency_map.{pid}", nonneg=True),
                  "bkg": num(bmap.get(pid, b0), f"pixels.background_map.{pid}", nonneg=True)}
            pixels.append(px)
            by_id[pid] = px
        unknown = dead - set(by_id)
        if unknown:
            raise InputError(f"pixels.dead: unknown ids {sorted(unknown)[:5]}")
        return pixels, by_id, sub

    # --------------------------------------------------------------------------------------- optics, inverse
    def photon_direction(self, cross, x, y):
        """(u, path in the radiator) of the photon from the mean emission point to (x, y) on the plane, or None."""
        e = cross["emission"]
        if self.optics["kind"] == "proximity":
            return inverse_proximity(e, x, y, cross["z_exit"], self.optics["z_det"], cross["n"], self.optics["gap_index"])
        return inverse_mirror(e, [x, y, self.optics["z_det"]], self.optics["centre"], self.optics["radius"])

    def angles_at(self, cross, x, y):
        got = self.photon_direction(cross, x, y)
        if got is None:
            return None
        u, path = got
        th, ph = angles_of(u, cross["t"], cross["e1"], cross["e2"])
        return th, ph, path


def inverse_proximity(e, x, y, z_exit, z_det, n, n_gap):
    """Photon direction in the radiator from emission point e to (x, y, z_det): refraction at the exit face z_exit
    (n sin a = n_gap sin a'), straight lines in the radiator and the gap; None beyond total internal reflection."""
    h1, h2 = z_exit - e[2], z_det - z_exit
    if h1 < 0 or h2 <= 0:
        return None
    dx, dy = x - e[0], y - e[1]
    rho = math.hypot(dx, dy)
    ratio = n / n_gap
    a_max = math.asin(1.0 / ratio) if ratio > 1 else 0.5 * math.pi
    a_max -= 1e-12

    def f(a):
        s2 = ratio * math.sin(a)
        if s2 >= 1:
            return float("inf"), float("inf")
        c2 = math.sqrt(1 - s2 * s2)
        val = h1 * math.tan(a) + h2 * s2 / c2 - rho
        der = h1 / math.cos(a) ** 2 + h2 * ratio * math.cos(a) / c2 ** 3
        return val, der

    if rho == 0:
        a = 0.0
    else:
        lo, hi = 0.0, a_max
        a = min(rho / (h1 + h2 * ratio), 0.5 * (lo + hi))
        for _ in range(100):
            val, der = f(a)
            if val > 0:
                hi = a
            else:
                lo = a
            step = val / der if math.isfinite(der) and der > 0 else float("inf")
            trial = a - step
            if not (lo < trial < hi):
                trial = 0.5 * (lo + hi)
            if abs(trial - a) < 1e-14:
                a = trial
                break
            a = trial
    psi = math.atan2(dy, dx)
    sa = math.sin(a)
    u = [sa * math.cos(psi), sa * math.sin(psi), math.cos(a)]
    return u, h1 / math.cos(a)


def inverse_mirror(e, d, c, radius):
    """Photon direction from e via a point S of the sphere (centre c, radius) to d, law of reflection, by the
    reflection condition a d sin(alpha - 2 beta) + R (a sin beta - d sin(alpha - beta)) = 0 (arXiv:physics/0104033
    sec. 4.2) for 0 < beta < alpha; None when e or d is outside the sphere. Newton-Raphson from alpha / 2; where it
    does not converge to a point between the two directions, bisection (the condition changes sign between them)."""
    ce = [e[i] - c[i] for i in range(3)]
    cd = [d[i] - c[i] for i in range(3)]
    a, dd = math.sqrt(dot(ce, ce)), math.sqrt(dot(cd, cd))
    if not (0 < a < radius and 0 < dd < radius):
        return None
    ehat = [v / a for v in ce]
    along = dot(cd, ehat)
    perp = [cd[i] - along * ehat[i] for i in range(3)]
    pn = math.sqrt(dot(perp, perp))
    alpha = math.atan2(pn, along)
    if pn < 1e-12 * dd:
        beta, w = 0.0, [0.0, 0.0, 0.0]  # d on the line CE: S on that line
    else:
        w = [v / pn for v in perp]
        beta, converged = 0.5 * alpha, False

        def condition(b):
            return a * dd * math.sin(alpha - 2 * b) + radius * (a * math.sin(b) - dd * math.sin(alpha - b))
        for _ in range(60):
            g = condition(beta)
            gp = -2 * a * dd * math.cos(alpha - 2 * beta) + radius * (a * math.cos(beta) + dd * math.cos(alpha - beta))
            if gp == 0:
                break
            step = g / gp
            beta -= step
            if abs(step) < 1e-14:
                converged = True
                break
        if not converged or not (-1e-9 <= beta <= alpha + 1e-9):
            lo, hi = 0.0, alpha  # condition(0) = dd (a - R) sin(alpha) < 0 < a (R - dd) sin(alpha) = condition(alpha)
            for _ in range(60):
                beta = 0.5 * (lo + hi)
                if condition(beta) < 0:
                    lo = beta
                else:
                    hi = beta
    s = [c[i] + radius * (math.cos(beta) * ehat[i] + math.sin(beta) * w[i]) for i in range(3)]
    es = [s[i] - e[i] for i in range(3)]
    length = math.sqrt(dot(es, es))
    return [v / length for v in es], length


# ------------------------------------------------------------------------------------------- per-track geometry
def track_crossings(model, track, conditions, what):
    pos = vec3(track.get("position_mm"), f"{what}.position_mm")
    t = unit(vec3(track.get("direction"), f"{what}.direction"), f"{what}.direction")
    if t[2] <= 0:
        raise InputError(f"{what}.direction: tracks run towards +z")
    e1, e2 = frame(t)
    out = []
    for r in model.radiators:
        z_e = r["z_entry"] + r["emission_fraction"] * r["thickness"]
        lam = (z_e - pos[2]) / t[2]
        e = [pos[0] + lam * t[0], pos[1] + lam * t[1], z_e]
        tile = next((tl for tl in r["tiles"] if tl["x"][0] <= e[0] <= tl["x"][1] and tl["y"][0] <= e[1] <= tl["y"][1]), None)
        if tile is None:
            continue
        n = tile_index(tile["raw"], conditions, tile["what"])
        out.append({"radiator": r, "tile": tile["id"], "n": n, "inv_length": tile["inv_length"], "emission": e,
                    "z_exit": r["z_entry"] + r["thickness"], "path": r["thickness"] / t[2], "t": t, "e1": e1, "e2": e2})
    return out


def pixel_table(model, cross, sigma):
    """Per live pixel: sub-cell angles and Jacobians, transmission and area, for pixels within reach of the cone."""
    theta_max = math.acos(1.0 / cross["n"])
    reach = theta_max + 6 * sigma
    inv = cross["inv_length"]
    rows = {}
    for px in model.pixels:
        if not px["live"]:
            continue
        x, y, size = px["x"], px["y"], px["size"]
        centre = model.angles_at(cross, x, y)
        if centre is None:
            continue
        h = size / 4.0
        pts = [model.angles_at(cross, x + h, y), model.angles_at(cross, x - h, y),
               model.angles_at(cross, x, y + h), model.angles_at(cross, x, y - h)]
        if any(p is None for p in pts):
            grad = float("inf")
        else:
            grad = math.hypot((pts[0][0] - pts[1][0]) / (2 * h), (pts[2][0] - pts[3][0]) / (2 * h))
        extent = grad * size if math.isfinite(grad) else float("inf")
        if centre[0] - extent > reach:
            continue
        if model.subdiv == "auto":
            m = AUTO_SUBDIV[1] if not math.isfinite(extent) else \
                min(AUTO_SUBDIV[1], max(AUTO_SUBDIV[0], math.ceil(extent / (AUTO_SPAN * sigma))))
        else:
            m = model.subdiv
        if not math.isfinite(extent):  # a point a quarter pixel from the centre is not reached: span unknown
            model.unspanned_pixels += 1
        elif extent / m >= COARSE_SPAN * sigma:  # fixed m, or "auto" at its cap
            model.coarse_pixels += 1
        subs = sub_cells(model, cross, x, y, size, m)
        trans = math.exp(-centre[2] * inv) if inv > 0 else 1.0
        rows[px["id"]] = {"theta": centre[0], "phi": centre[1], "subs": subs, "m": m,
                          "weight": px["eff"] * trans * size * size / (m * m) / TWO_PI}
    return rows


def sub_cells(model, cross, x, y, size, m):
    """(theta, Jacobian d(theta, phi)/d(x, y)) at each midpoint of an m x m split of the pixel, the Jacobian by
    central differences over that sub-cell (one-sided where a neighbour point is beyond reach); points never
    reached are left out."""
    step = size / (2 * m)
    nodes = {}

    def at(a, b):
        if (a, b) not in nodes:
            nodes[(a, b)] = model.angles_at(cross, x - size / 2 + a * step, y - size / 2 + b * step)
        return nodes[(a, b)]

    def slope(lo, mid, hi):
        if lo is not None and hi is not None:
            return (hi[0] - lo[0]) / (2 * step), wrap(hi[1] - lo[1]) / (2 * step)
        if hi is not None:
            return (hi[0] - mid[0]) / step, wrap(hi[1] - mid[1]) / step
        if lo is not None:
            return (mid[0] - lo[0]) / step, wrap(mid[1] - lo[1]) / step
        return None

    out = []
    for i in range(m):
        for j in range(m):
            a, b = 2 * i + 1, 2 * j + 1
            mid = at(a, b)
            if mid is None:
                continue
            gx, gy = slope(at(a - 1, b), mid, at(a + 1, b)), slope(at(a, b - 1), mid, at(a, b + 1))
            if gx is None or gy is None:
                continue
            out.append((mid[0], abs(gx[0] * gy[1] - gy[0] * gx[1])))
    return out


def hypothesis_angle(n, p, mass):
    beta = p / math.sqrt(p * p + mass * mass)
    c = 1.0 / (n * beta)
    return math.acos(c) if c < 1 else None


class TrackGeometry:
    """Everything of a track that does not depend on its momentum: crossings and pixel tables (cached for reruns)."""

    def __init__(self, model, track, conditions, what):
        self.track = track
        self.what = what
        self.crossings = track_crossings(model, track, conditions, what)
        extra = num(track.get("direction_sigma_rad", 0.0), f"{what}.direction_sigma_rad", nonneg=True)
        var = direction_variance(track, what)
        if var > 0 and "direction_sigma_rad" in track:
            raise InputError(f"{what}: direction_sigma_rad and covariance.direction_rad2 both given (counted twice)")
        extra = math.sqrt(var) if var > 0 else extra
        self.direction_sigma = extra
        for c in self.crossings:
            c["sigma"] = math.hypot(c["radiator"]["sigma"], extra)
            c["pixels"] = pixel_table(model, c, c["sigma"])


def signal_map(cross, theta_h, n_gamma):
    out = {}
    if theta_h is None:
        return out
    s = cross["sigma"]
    for pid, row in cross["pixels"].items():
        if not row["subs"] or row["weight"] == 0:
            continue
        acc = 0.0
        for th, jac in row["subs"]:
            d = th - theta_h
            if abs(d) < 8 * s:
                acc += jac * gauss(d, s)
        if acc > 0:
            out[pid] = row["weight"] * n_gamma * acc
    return out


def binary_ln_l(expect, hit_ids):
    """ln L = -N + sum_hit [n + ln(1 - exp(-n))] over live pixels; expect holds n for every live pixel."""
    total = sum(expect.values())
    acc = -total
    for pid in hit_ids:
        n = expect.get(pid, 0.0)
        if n <= 0:
            return float("-inf")
        acc += n + math.log(-math.expm1(-n))
    return acc


def velocity_fit(cross, hits_angles, b_given, background_in_range):
    """Maximize the mixture likelihood over theta; returns (theta, sigma, b used, D)."""
    s = cross["sigma"]
    theta_max = math.acos(1.0 / cross["n"])
    hi = theta_max + 5 * s
    used = [(th, w) for th, w in hits_angles if 0 <= th <= hi]
    if not used:
        return None
    width = hi
    npe = sum(w for _, w in used)
    b = b_given if b_given is not None else min(0.999, max(0.001, background_in_range / npe))

    def lnl(theta):
        return sum(w * math.log((1 - b) * gauss(th - theta, s) + b / width) for th, w in used)

    step = s / 5.0
    grid = [step * k for k in range(1, int(theta_max / step) + 1)] + [theta_max]
    best = max(grid, key=lnl)
    lo, hi2 = max(1e-9, best - step), min(theta_max, best + step)
    g = (math.sqrt(5) - 1) / 2
    a, bb = lo, hi2
    c, d = bb - g * (bb - a), a + g * (bb - a)
    fc, fd = lnl(c), lnl(d)
    for _ in range(80):
        if fc > fd:
            bb, d, fd = d, c, fc
            c = bb - g * (bb - a)
            fc = lnl(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (bb - a)
            fd = lnl(d)
        if bb - a < 1e-10:
            break
    theta = 0.5 * (a + bb)
    h = s / 10.0
    curv = (lnl(theta + h) - 2 * lnl(theta) + lnl(theta - h)) / (h * h)
    sig = 1.0 / math.sqrt(-curv) if curv < 0 else None
    return theta, sig, b, width


def reconstruct_track(model, geo, hits, momentum_scale=1.0, n0_scale=1.0):
    """The track's likelihoods and per-radiator results; hits {pixel id: photoelectrons} of live pixels."""
    track = geo.track
    p = num(track.get("momentum_gev"), f"{geo.what}.momentum_gev", positive=True) * momentum_scale
    res = {"id": track.get("id"), "momentum_gev": p}
    if "covariance" in track:
        res["covariance"] = track["covariance"]
    res["track_direction_sigma_rad"] = geo.direction_sigma
    if not geo.crossings:
        res.update(status="out-of-acceptance", radiators=[])
        return res
    hit_ids = sorted(hits)
    combined = {h["name"]: {} for h in model.hyps}
    per_rad = []
    radiating_any = False
    in_window_any = False
    for c in geo.crossings:
        rad = c["radiator"]
        angles, sig_maps, n_gamma = {}, {}, {}
        for h in model.hyps:
            th = hypothesis_angle(c["n"], p, h["mass_gev"])
            angles[h["name"]] = th
            ng = 0.0 if th is None else h["charge"] ** 2 * rad["n0"] * n0_scale * c["path"] * math.sin(th) ** 2
            n_gamma[h["name"]] = ng
            sig_maps[h["name"]] = signal_map(c, th, ng)
            for pid, v in sig_maps[h["name"]].items():
                combined[h["name"]][pid] = combined[h["name"]].get(pid, 0.0) + v
            radiating_any = radiating_any or th is not None
        hit_rows = []
        hit_angles = []
        for pid in hit_ids:
            row = c["pixels"].get(pid)
            if row is None:
                got = model.angles_at(c, model.pixel_by_id[pid]["x"], model.pixel_by_id[pid]["y"])
                if got is None:
                    hit_rows.append({"pixel": pid, "theta_rad": None, "phi_rad": None})
                    continue
                th_i, ph_i = got[0], got[1]
            else:
                th_i, ph_i = row["theta"], row["phi"]
            hit_rows.append({"pixel": pid, "theta_rad": th_i, "phi_rad": ph_i})
            hit_angles.append((th_i, hits[pid]))
        k = model.window * c["sigma"]
        lnl, observed, exp_sig, exp_bkg = {}, {}, {}, {}
        for h in model.hyps:
            name = h["name"]
            expect = {px["id"]: px["bkg"] for px in model.pixels if px["live"]}
            for pid, v in sig_maps[name].items():
                expect[pid] += v
            lnl[name] = binary_ln_l(expect, hit_ids)
            th = angles[name]
            exp_sig[name] = sum(sig_maps[name].values())
            if th is None:
                observed[name], exp_bkg[name] = 0.0, 0.0
                continue
            observed[name] = sum(hits[r["pixel"]] for r in hit_rows if r["theta_rad"] is not None
                                 and abs(r["theta_rad"] - th) < k)
            exp_bkg[name] = sum(model.pixel_by_id[pid]["bkg"] for pid, row in c["pixels"].items()
                                if abs(row["theta"] - th) < k)
            if observed[name] > 0:
                in_window_any = True
        theta_max = math.acos(1.0 / c["n"])
        bkg_range = sum(model.pixel_by_id[pid]["bkg"] for pid, row in c["pixels"].items()
                        if 0 <= row["theta"] <= theta_max + 5 * c["sigma"])
        fit = velocity_fit(c, hit_angles, model.vel_b, bkg_range)
        block = {"radiator": rad["name"], "tile": c["tile"], "index": c["n"], "emission_point_mm": c["emission"],
                 "path_length_mm": c["path"], "single_photon_sigma_rad": c["sigma"],
                 "hypothesis_angles_rad": angles, "ln_likelihood": lnl,
                 "delta_ln_likelihood": delta(lnl, model.ref),
                 "expected_signal": exp_sig, "expected_background_in_window": exp_bkg,
                 "observed_in_window": observed, "hits": hit_rows}
        if model.report_pixels:
            block["pixel_subdivisions"] = {pid: row["m"] for pid, row in c["pixels"].items()}
        if fit is None:
            block.update(theta_c_rad=None, theta_c_sigma_rad=None, beta=None, beta_sigma=None, z_squared=None,
                         eps_tot=None, background_estimate=None, observed_photoelectrons=0.0)
        else:
            theta, sig, b, width = fit
            beta = 1.0 / (c["n"] * math.cos(theta))
            n_win = sum(w for th, w in hit_angles if abs(th - theta) < k)
            b_win = sum(model.pixel_by_id[pid]["bkg"] for pid, row in c["pixels"].items() if abs(row["theta"] - theta) < k)
            unit_map = signal_map(c, theta, 1.0)
            eps = sum(v for pid, v in unit_map.items() if abs(c["pixels"][pid]["theta"] - theta) < k)
            denom = rad["n0"] * n0_scale * c["path"] * math.sin(theta) ** 2 * eps
            block.update(theta_c_rad=theta, theta_c_sigma_rad=sig,
                         theta_c_expected_sigma_rad=c["sigma"] / math.sqrt(n_win) if n_win > 0 else None,
                         beta=beta, beta_sigma=None if sig is None else beta * math.tan(theta) * sig,
                         background_fraction_used=b, velocity_window_rad=width,
                         observed_photoelectrons=n_win, background_estimate=b_win, eps_tot=eps,
                         z_squared=(n_win - b_win) / denom if denom > 0 else None)
        per_rad.append(block)
    totals = {}
    lnl_c = {}
    for h in model.hyps:
        name = h["name"]
        expect = {px["id"]: px["bkg"] for px in model.pixels if px["live"]}
        for pid, v in combined[name].items():
            expect[pid] += v
        lnl_c[name] = binary_ln_l(expect, hit_ids)
        sig_total = sum(combined[name].values())
        bkg_total = sum(px["bkg"] for px in model.pixels if px["live"])
        totals[name] = {"signal": sig_total, "background": bkg_total, "total": sig_total + bkg_total}
        if model.report_pixels:
            res.setdefault("pixel_expectations", {})[name] = expect
    best = max(model.names, key=lambda nm: lnl_c[nm])
    status = "ok"
    if not radiating_any:
        status = "below-threshold"
    elif not in_window_any:
        status = "no-ring"
    res.update(status=status, best_hypothesis=best, reference_hypothesis=model.ref, ln_likelihood=lnl_c,
               delta_ln_likelihood=delta(lnl_c, model.ref), expected=totals, radiators=per_rad)
    return res


def delta(lnl, ref):
    r = lnl[ref]
    out = {}
    for k, v in lnl.items():
        out[k] = None if not (math.isfinite(v) and math.isfinite(r)) else v - r
    return out


def event_hits(model, event, what, counters):
    hits = {}
    for i, h in enumerate(event.get("hits", []) or []):
        if not isinstance(h, dict):
            raise InputError(f"{what}.hits[{i}]: an object")
        pid = str(h.get("pixel"))
        if model.time_window is not None and h.get("time_ns") is not None:
            t = num(h["time_ns"], f"{what}.hits[{i}].time_ns")
            if not model.time_window[0] <= t <= model.time_window[1]:
                counters["outside_time_window"] += 1
                continue
        px = model.pixel_by_id.get(pid)
        if px is None:
            counters["not_in_map"] += 1
            continue
        if not px["live"]:
            counters["on_dead_pixels"] += 1
            continue
        hits[pid] = hits.get(pid, 0.0) + num(h.get("photoelectrons", 1.0), f"{what}.hits[{i}].photoelectrons", positive=True)
    return hits


def window_hits(model, res, geo):
    """Hit pixels in the window of the track's best hypothesis (any radiator)."""
    out = set()
    if res.get("status") in ("out-of-acceptance", "below-threshold"):
        return out
    best = res["best_hypothesis"]
    for block, c in zip(res["radiators"], geo.crossings):
        th = block["hypothesis_angles_rad"].get(best)
        if th is None:
            continue
        k = model.window * c["sigma"]
        out |= {r["pixel"] for r in block["hits"] if r["theta_rad"] is not None and abs(r["theta_rad"] - th) < k}
    return out


class Sample:
    """All events' track geometries and hits, computed once; reconstruct with momentum or N_0 scaled."""

    def __init__(self, model):
        self.model = model
        self.counters = {"not_in_map": 0, "on_dead_pixels": 0, "outside_time_window": 0}
        self.events = []
        for ei, ev in enumerate(model.events):
            what = f"events[{ei}]"
            if not isinstance(ev, dict):
                raise InputError(f"{what}: an object")
            cond = dict(model.conditions)
            cond.update(ev.get("conditions", {}) or {})
            tracks = ev.get("tracks")
            if not isinstance(tracks, list) or not tracks:
                raise InputError(f"{what}.tracks: a non-empty list")
            geos = []
            for ti, tr in enumerate(tracks):
                if not isinstance(tr, dict):
                    raise InputError(f"{what}.tracks[{ti}]: an object")
                geos.append(TrackGeometry(model, tr, cond, f"{what}.tracks[{ti}]"))
            self.events.append({"id": ev.get("id", ei), "hits": event_hits(model, ev, what, self.counters), "geos": geos})

    def run(self, momentum_scale=None, n0_scale=1.0):
        """Per event, per track results; momentum_scale maps (event index, track index) to a factor."""
        out = []
        for ei, ev in enumerate(self.events):
            results = []
            for ti, geo in enumerate(ev["geos"]):
                f = 1.0 if momentum_scale is None else momentum_scale.get((ei, ti), 1.0)
                results.append(reconstruct_track(self.model, geo, ev["hits"], f, n0_scale))
            sets = [window_hits(self.model, r, g) for r, g in zip(results, ev["geos"])]
            for i, r in enumerate(results):
                if r["status"] != "ok" or not sets[i]:
                    continue
                others = set().union(*[s for j, s in enumerate(sets) if j != i]) if len(sets) > 1 else set()
                shared = len(sets[i] & others) / len(sets[i])
                r["shared_hit_fraction"] = shared
                if shared > self.model.overlap:
                    r["status"] = "overlap"
            out.append({"id": ev["id"], "tracks": results})
        return out


# ------------------------------------------------------------------------------------------------- reconstruct
def run_reconstruct(model, warnings):
    sample = Sample(model)
    events = sample.run()
    counts = {}
    for ev in events:
        for t in ev["tracks"]:
            counts[t["status"]] = counts.get(t["status"], 0) + 1
    for key, v in sample.counters.items():
        if v:
            warnings.append(f"{v} hit(s) {key.replace('_', ' ')}: not used")
    out = {"events": events, "track_status_counts": counts, "hit_counters": sample.counters}
    if model.optics["kind"] == "spherical-mirror":
        out["aligned_mirror_centre_mm"] = model.optics["centre"]
    return out


# ------------------------------------------------------------------------------------------------ check helpers
def bin_of(p, edges):
    for i in range(len(edges) - 1):
        if edges[i] <= p < edges[i + 1]:
            return i
    return None


def radiator_index(model, block, what):
    name = block.get("radiator", model.radiators[0]["name"])
    names = [r["name"] for r in model.radiators]
    if name not in names:
        raise InputError(f"{what}.radiator: {name!r} is not a radiator")
    return name


def covers(bins_ok, edges, rng):
    """Whether the union of the qualifying bins' ranges covers [lo, hi]."""
    lo, hi = rng
    spans = sorted((edges[b], edges[b + 1]) for b in bins_ok)
    cur = lo
    for a, b in spans:
        if a > cur + 1e-12:
            break
        cur = max(cur, b)
        if cur >= hi:
            return True
    return cur >= hi


def overall(bins, ranges_ok):
    states = [b["bin_status"] for b in bins]
    if "failed" in states:
        return "failed", "a bin failed"
    if "inconclusive" in states:
        return "inconclusive", "a bin is inconclusive (worst bin decides)"
    if not states:
        return "inconclusive", "no bin qualifies"
    if not ranges_ok:
        return "inconclusive", "the qualifying bins miss the momentum range in use"
    return "passed", "every bin passed and the range in use is covered"


def width_for(widths, species, b, nbins, what):
    if isinstance(widths, dict):
        if species not in widths:
            raise InputError(f"{what}.measured_width_rad: no width for {species}")
        w = widths[species]
    else:
        w = widths
    if isinstance(w, list):
        if len(w) != nbins:
            raise InputError(f"{what}.measured_width_rad: one width per bin for {species}")
        w = w[b]
    return num(w, f"{what}.measured_width_rad", positive=True)


def finite_delta(a, b):
    """a - b with an impossible hypothesis (ln L = -inf) taken as -1e300: ordering kept, no infinity in medians."""
    a = a if math.isfinite(a) else -1e300
    b = b if math.isfinite(b) else -1e300
    return a - b


def rad_block(res, name):
    return next((b for b in res.get("radiators", []) if b["radiator"] == name), None)


def crossing_index(model, geo, name):
    return next((c["n"] for c in geo.crossings if c["radiator"]["name"] == name), None)


# ---------------------------------------------------------------------------------------------- check-discrete
def run_check_discrete(model, warnings):
    what = "check_discrete"
    cfg = model.doc.get(what)
    if not isinstance(cfg, dict):
        raise InputError(f"{what}: the block is required")
    edges = edges_of(required(cfg, "momentum_edges_gev", what), f"{what}.momentum_edges_gev")
    min_tracks = required(cfg, "min_tracks", what)
    if isinstance(min_tracks, bool) or not isinstance(min_tracks, int) or min_tracks < 1:
        raise InputError(f"{what}.min_tracks: a positive integer")
    sep_thr = num(required(cfg, "separation_threshold", what), f"{what}.separation_threshold", positive=True)
    margin = num(required(cfg, "median_margin", what), f"{what}.median_margin")
    cut = num(required(cfg, "working_point_cut", what), f"{what}.working_point_cut")
    misid_margin = num(required(cfg, "misid_margin", what), f"{what}.misid_margin", nonneg=True)
    ctrl_k = num(required(cfg, "control_min_widths", what), f"{what}.control_min_widths", positive=True)
    rng = edges_of(required(cfg, "momentum_range_in_use_gev", what), f"{what}.momentum_range_in_use_gev")[:2]
    widths = required(cfg, "measured_width_rad", what)
    rad_name = radiator_index(model, cfg, what)
    masses = {h["name"]: h["mass_gev"] for h in model.hyps}
    sample = Sample(model)
    nominal = sample.run()
    groups = {}
    excluded = {}
    for ei, ev in enumerate(sample.events):
        for ti, geo in enumerate(ev["geos"]):
            sp = geo.track.get("true_species")
            if sp not in masses:
                raise InputError(f"events[{ei}].tracks[{ti}].true_species: one of the hypotheses is required")
            res = nominal[ei]["tracks"][ti]
            if res["status"] == "out-of-acceptance" or crossing_index(model, geo, rad_name) is None:
                excluded[res["status"]] = excluded.get(res["status"], 0) + 1
                continue
            b = bin_of(res["momentum_gev"], edges)
            if b is None:
                excluded["outside-bins"] = excluded.get("outside-bins", 0) + 1
                continue
            groups.setdefault((sp, b), []).append((ei, ti, res, geo))
    bins = []
    qualifying = {}
    for sp in model.names:
        for b in range(len(edges) - 1):
            members = groups.get((sp, b), [])
            row = {"species": sp, "bin": [edges[b], edges[b + 1]], "tracks": len(members)}
            bins_append = True
            if not members:
                bins_append = False
            if not bins_append:
                continue
            if len(members) < min_tracks:
                row.update(bin_status="inconclusive", reason=f"fewer than min_tracks ({min_tracks})")
                bins.append(row)
                continue
            w = width_for(widths, sp, b, len(edges) - 1, what)
            p_med = median([m[2]["momentum_gev"] for m in members])
            n_idx = median([crossing_index(model, m[3], rad_name) for m in members])
            th_true = hypothesis_angle(n_idx, p_med, masses[sp])
            pairs, untested, controls, no_control = [], [], [], []
            fails = []
            for h in model.names:
                if h == sp:
                    continue
                th_h = hypothesis_angle(n_idx, p_med, masses[h])
                sep = abs((th_true or 0.0) - (th_h or 0.0)) / w
                if sep <= sep_thr:
                    untested.append({"hypothesis": h, "separation_widths": sep})
                    continue
                dl = [finite_delta(m[2]["ln_likelihood"][sp], m[2]["ln_likelihood"][h]) for m in members]
                med = median(dl)
                frac = sum(1 for x in dl if x < cut) / len(dl)
                expected = 1.0 - NORMAL.cdf((sep * sep / 2.0 - cut) / sep)
                ok = med > margin and frac <= expected + misid_margin
                pair = {"hypothesis": h, "separation_widths": sep, "median_delta_ln_likelihood": med,
                        "fraction_below_cut": frac, "expected_fraction_below_cut": expected, "passed": ok}
                pairs.append(pair)
                if not ok:
                    fails.append(f"pair {sp}-{h}")
                scale = masses[h] / masses[sp]
                th_scaled = hypothesis_angle(n_idx, p_med * scale, masses[sp])
                if th_scaled is None or th_true is None or abs(th_scaled - th_true) / w <= ctrl_k:
                    no_control.append({"hypothesis": h, "reason": "true species does not radiate after scaling"
                                       if th_scaled is None or th_true is None else
                                       "scaled and unscaled predictions within control_min_widths"})
                    continue
                rerun = sample.run({(m[0], m[1]): scale for m in members})
                dl2 = [finite_delta(rerun[m[0]]["tracks"][m[1]]["ln_likelihood"][sp],
                                    rerun[m[0]]["tracks"][m[1]]["ln_likelihood"][h]) for m in members]
                med2 = median(dl2)
                detected = med2 <= 0
                controls.append({"hypothesis": h, "momentum_scale": scale, "median_delta_ln_likelihood": med2,
                                 "control_failed_as_required": detected})
                if not detected:
                    fails.append(f"control {h} passed")
            row.update(measured_width_rad=w, median_momentum_gev=p_med, tested_pairs=pairs, untested_pairs=untested,
                       controls=controls, controls_not_applicable=no_control)
            if not pairs:
                row.update(bin_status="inconclusive", reason="no pair above separation_threshold")
            elif fails:
                row.update(bin_status="failed", reason="; ".join(fails))
            else:
                row.update(bin_status="passed")
                qualifying.setdefault(sp, []).append(b)
            bins.append(row)
    species_present = sorted({k[0] for k in groups})
    ranges_ok = all(covers(qualifying.get(sp, []), edges, rng) for sp in species_present) and bool(species_present)
    state, why = overall(bins, ranges_ok)
    return {"check_status": state, "reason": why,
            "fixed_in_advance": {"momentum_edges_gev": edges, "min_tracks": min_tracks,
                                 "separation_threshold": sep_thr, "median_margin": margin,
                                 "working_point_cut": cut, "misid_margin": misid_margin,
                                 "control_min_widths": ctrl_k, "momentum_range_in_use_gev": rng,
                                 "measured_width_rad": widths, "radiator": rad_name,
                                 "hypotheses": model.names},
            "bins": bins, "excluded_tracks": excluded,
            "range_covered": {sp: covers(qualifying.get(sp, []), edges, rng) for sp in species_present}}


# ---------------------------------------------------------------------------------------------- check-velocity
def reference_beta(ref, p, what, momentum_scale=1.0):
    if not isinstance(ref, dict):
        raise InputError(f"{what}.reference: an object is required")
    charge = num(ref.get("charge"), f"{what}.reference.charge", positive=True)
    if "beta" in ref:
        return (num(ref["beta"], f"{what}.reference.beta", positive=True),
                num(ref.get("beta_sigma"), f"{what}.reference.beta_sigma", nonneg=True), charge, False,
                f"beta Z={charge:g}")
    m = num(ref.get("mass_gev"), f"{what}.reference.mass_gev", positive=True)
    rel = num(ref.get("momentum_relative_error"), f"{what}.reference.momentum_relative_error", nonneg=True)
    p = p * momentum_scale
    beta = p / math.sqrt(p * p + m * m)
    gamma2 = 1.0 / (1.0 - beta * beta)
    return beta, beta * rel / gamma2, charge, True, f"Z={charge:g} m={m:.6g}"


def pull_stats(rows):
    pulls = [r[0] for r in rows]
    mean = statistics.fmean(pulls)
    sd = statistics.stdev(pulls) if len(pulls) > 1 else 0.0
    return mean, sd


def run_check_velocity(model, warnings):
    what = "check_velocity"
    cfg = model.doc.get(what)
    if not isinstance(cfg, dict):
        raise InputError(f"{what}: the block is required")
    edges = edges_of(required(cfg, "momentum_edges_gev", what), f"{what}.momentum_edges_gev")
    min_tracks = required(cfg, "min_tracks", what)
    if isinstance(min_tracks, bool) or not isinstance(min_tracks, int) or min_tracks < 1:
        raise InputError(f"{what}.min_tracks: a positive integer")
    pm = num(required(cfg, "pull_mean_margin", what), f"{what}.pull_mean_margin", positive=True)
    pw = num(required(cfg, "pull_width_margin", what), f"{what}.pull_width_margin", positive=True)
    ref_frac = num(required(cfg, "reference_error_fraction", what), f"{what}.reference_error_fraction", positive=True)
    zpm = num(required(cfg, "z2_peak_margin", what), f"{what}.z2_peak_margin", positive=True)
    zw = num(required(cfg, "z2_width_max", what), f"{what}.z2_width_max", positive=True)
    f_p = num(required(cfg, "momentum_scale_factor", what), f"{what}.momentum_scale_factor", positive=True)
    k_ctrl = num(required(cfg, "control_min_spreads", what), f"{what}.control_min_spreads", positive=True)
    g_n0 = num(required(cfg, "n0_scale_factor", what), f"{what}.n0_scale_factor", positive=True)
    rng = edges_of(required(cfg, "momentum_range_in_use_gev", what), f"{what}.momentum_range_in_use_gev")[:2]
    rad_name = radiator_index(model, cfg, what)
    if k_ctrl <= pm:
        raise InputError(f"{what}.control_min_spreads must exceed pull_mean_margin")
    if f_p == 1.0 or g_n0 == 1.0:
        raise InputError(f"{what}: the control factors must differ from 1")
    sample = Sample(model)
    nominal = sample.run()
    charged = sample.run(n0_scale=g_n0)
    groups, excluded = {}, {}
    for ei, ev in enumerate(sample.events):
        for ti, geo in enumerate(ev["geos"]):
            tw = f"events[{ei}].tracks[{ti}]"
            res = nominal[ei]["tracks"][ti]
            block = rad_block(res, rad_name)
            if block is None or block.get("beta") is None or block.get("beta_sigma") is None \
                    or block.get("z_squared") is None:
                excluded["no-velocity-fit"] = excluded.get("no-velocity-fit", 0) + 1
                continue
            ref = geo.track.get("reference")
            b_ref, s_ref, charge, from_p, key = reference_beta(ref, res["momentum_gev"], tw)
            b = bin_of(res["momentum_gev"], edges)
            if b is None:
                excluded["outside-bins"] = excluded.get("outside-bins", 0) + 1
                continue
            z2_c = rad_block(charged[ei]["tracks"][ti], rad_name)["z_squared"]
            groups.setdefault((key, b), []).append({"res": res, "block": block, "ref": ref, "beta_ref": b_ref,
                                                    "sigma_ref": s_ref, "charge": charge, "from_p": from_p,
                                                    "z2_control": z2_c, "what": tw})
    bins, qualifying = [], {}
    for key, b in sorted(groups, key=lambda k: (k[0], k[1])):
        members = groups[(key, b)]
        row = {"species": key, "bin": [edges[b], edges[b + 1]], "tracks": len(members)}
        if len(members) < min_tracks:
            row.update(bin_status="inconclusive", reason=f"fewer than min_tracks ({min_tracks})")
            bins.append(row)
            continue
        charge = members[0]["charge"]
        if abs(charge * charge * (1.0 / g_n0 - 1.0)) <= zpm:
            raise InputError(f"{what}.n0_scale_factor: its Z^2 shift for Z={charge:g} does not exceed z2_peak_margin")
        rows = [((m["block"]["beta"] - m["beta_ref"]) / math.hypot(m["block"]["beta_sigma"], m["sigma_ref"]),)
                for m in members]
        mean, sd = pull_stats(rows)
        diffs = [m["block"]["beta"] - m["beta_ref"] for m in members]
        spread = statistics.stdev(diffs) if len(diffs) > 1 else 0.0
        med_ref = median([m["sigma_ref"] for m in members])
        med_rich = median([m["block"]["beta_sigma"] for m in members])
        width_tested = med_ref < ref_frac * med_rich
        z2 = [m["block"]["z_squared"] for m in members]
        z2_med = median(z2)
        z2_w = MAD_SCALE * median([abs(x - z2_med) for x in z2])
        fails = []
        if abs(mean) > pm:
            fails.append("pull mean")
        if width_tested and abs(sd - 1.0) > pw:
            fails.append("pull width")
        if abs(z2_med - charge * charge) > zpm:
            fails.append("Z^2 peak")
        if z2_w > zw:
            fails.append("Z^2 width")
        controls, listed = [], []
        if all(m["from_p"] for m in members):
            p_med = median([m["res"]["momentum_gev"] for m in members])
            mass = num(members[0]["ref"]["mass_gev"], "reference.mass_gev", positive=True)
            shift = abs(f_p * p_med / math.hypot(f_p * p_med, mass) - p_med / math.hypot(p_med, mass))
            if spread > 0 and shift > k_ctrl * spread:
                rows2 = []
                for m in members:
                    b2, s2, _, _, _ = reference_beta(m["ref"], m["res"]["momentum_gev"], m["what"], f_p)
                    rows2.append(((m["block"]["beta"] - b2) / math.hypot(m["block"]["beta_sigma"], s2),))
                mean2, _ = pull_stats(rows2)
                detected = abs(mean2) > pm
                controls.append({"control": "momentum", "factor": f_p, "pull_mean": mean2,
                                 "control_failed_as_required": detected})
                if not detected:
                    fails.append("momentum control passed")
            else:
                listed.append({"control": "momentum", "reason": "expected beta shift within control_min_spreads spreads",
                               "beta_shift": shift, "spread": spread})
        else:
            listed.append({"control": "momentum", "reason": "reference beta from an independent detector"})
        z2c = [m["z2_control"] for m in members if m["z2_control"] is not None]
        z2c_med = median(z2c)
        detected = z2c_med is None or abs(z2c_med - charge * charge) > zpm
        controls.append({"control": "N0", "factor": g_n0, "z2_median": z2c_med, "control_failed_as_required": detected})
        if not detected:
            fails.append("N0 control passed")
        row.update(pull_mean=mean, pull_width=sd, pull_width_tested=width_tested, beta_spread=spread,
                   median_reference_error=med_ref, median_rich_error=med_rich, z2_median=z2_med, z2_width=z2_w,
                   expected_z2=charge * charge, controls=controls, controls_not_applicable=listed)
        if fails:
            row.update(bin_status="failed", reason="; ".join(fails))
        else:
            row.update(bin_status="passed")
            qualifying.setdefault(key, []).append(b)
        bins.append(row)
    keys = sorted({k[0] for k in groups})
    ranges_ok = bool(keys) and all(covers(qualifying.get(k, []), edges, rng) for k in keys)
    state, why = overall(bins, ranges_ok)
    return {"check_status": state, "reason": why,
            "fixed_in_advance": {"momentum_edges_gev": edges, "min_tracks": min_tracks, "pull_mean_margin": pm,
                                 "pull_width_margin": pw, "reference_error_fraction": ref_frac,
                                 "z2_peak_margin": zpm, "z2_width_max": zw, "momentum_scale_factor": f_p,
                                 "control_min_spreads": k_ctrl, "n0_scale_factor": g_n0,
                                 "momentum_range_in_use_gev": rng, "radiator": rad_name},
            "bins": bins, "excluded_tracks": excluded}


# --------------------------------------------------------------------------------------------------------- main
RUNNERS = {"reconstruct": run_reconstruct, "check-discrete": run_check_discrete, "check-velocity": run_check_velocity}


def build_parser():
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    helps = {"reconstruct": "per-hit angles, per-track likelihoods, theta_c, beta and Z^2",
             "check-discrete": "closure and negative control of the discrete-hypothesis path",
             "check-velocity": "closure and negative controls of the velocity and charge path"}
    for name, text in helps.items():
        sp = sub.add_parser(name, help=text)
        sp.add_argument("--input", required=True, type=Path, help="cherenkov-ring-input/1 JSON file")
        sp.add_argument("--out", type=Path, help="also write the JSON report here")
        sp.add_argument("--status", choices=ARTIFACT_LABELS, default=None,
                        help="artifact label added to the input's labels (default unvalidated)")
    return parser


def finish(out, path):
    try:
        text = json.dumps(out, indent=1, allow_nan=False)
    except ValueError:
        out = {k: out[k] for k in ("status", "status_label", "status_labels", "carried_labels", "not_observed")}
        out.update(status="rejected", error="a result is not finite")
        text = json.dumps(out, indent=1)
    if path is not None and out["status"] != "rejected":
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text + "\n", encoding="utf-8")
        except OSError as exc:
            out = {**out, "status": "rejected", "error": f"cannot write --out: {exc}"}
            text = json.dumps(out, indent=1, allow_nan=False)
    print(text)
    return exit_code(out["status"])


def main(argv=None):
    args = build_parser().parse_args(argv)
    labels = Labels(args.status)
    warnings = []
    try:
        try:
            doc = json.loads(args.input.read_text(encoding="utf-8"))
        except OSError as exc:
            raise InputError(f"cannot read --input: {exc}") from None
        except ValueError as exc:
            raise InputError(f"--input is not JSON: {exc}") from None
        labels.add_doc(doc, "input")
        model = Model(doc)
        result = RUNNERS[args.command](model, warnings)
        if model.coarse_pixels:
            hint = (f"auto reached its cap m = {AUTO_SUBDIV[1]}" if model.subdiv == "auto" else "use \"auto\"")
            warnings.append(f"pixels.subdivisions {model.subdiv}: a sub-cell spans half a sigma or more in theta on "
                            f"{model.coarse_pixels} pixel table row(s); the midpoint error in Delta ln L falls as "
                            f"1/m^2 ({hint})")
        if model.unspanned_pixels:
            used = f"m = {AUTO_SUBDIV[1]} (the cap of auto)" if model.subdiv == "auto" else f"m = {model.subdiv}"
            warnings.append(f"pixels.subdivisions {model.subdiv}: the sub-cell span in theta could not be computed on "
                            f"{model.unspanned_pixels} pixel table row(s) (a point a quarter pixel from the centre is not "
                            f"reached by the optics); {used} was used there without the half-sigma check")
        check = result.get("check_status")
        status = CHECK_RUN_STATUS[check] if check else "ok"
        out = labels.stamp({"status": status, "label": LABEL, "command": args.command, "input": str(args.input),
                            "conventions": CONVENTIONS, "warnings": warnings, **result})
    except InputError as exc:
        out = labels.stamp({"status": "rejected", "command": args.command, "error": str(exc)})
    except (OverflowError, ZeroDivisionError, ValueError, RecursionError) as exc:
        out = labels.stamp({"status": "rejected", "command": args.command, "error": f"numerical range: {exc}"})
    return finish(out, args.out)


if __name__ == "__main__":
    raise SystemExit(main())

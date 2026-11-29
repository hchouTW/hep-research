#!/usr/bin/env python3
"""DIRC angle imaging and time-of-propagation (TOP) time imaging: per-track likelihoods per mass hypothesis, the
most likely photon path, a start-time offset fit, and the time-residual closure and negative control of the Tool
hooks of <plugin root>/skills/hep-detector/references/dirc-and-time-of-propagation-reconstruction.md.
Ring imaging in an expansion volume: cherenkov_ring_reconstruction.py (same folder; its input helpers are reused).

Subcommands (one JSON file, format cherenkov-time-imaging-input/1):
  reconstruct  --input FILE [--out FILE] [--status LABEL]
  check-time   --input FILE [--out FILE] [--status LABEL]   (block "check_time" required)

Conventions: lengths mm, momenta GeV/c, angles rad, hit times ns, transit-time spreads in ps (as the page's Tool
hooks give them), natural log, Delta ln L = ln L_h - ln L_ref. Bar frame: x along the bar from 0 to length_mm, the
readout face at x = length_mm; y across the width, z across the thickness, both centred on 0. Hit times are measured
from the event start: t_rel = t_hit - t0 - module offset, so a hypothesis's prediction includes its time of flight
(flight_path_mm from the start to the bar entry point, default 0).

Input (cherenkov-time-imaging-input/1):
  mode: "time-imaging" (TOP) or "angle-imaging" (DIRC); hypotheses and reference_hypothesis as in the ring tool.
  bar: {"length_mm", "width_mm", "thickness_mm", "index" (phase), "group_index" (default index), "outside_index"
      (default 1), "far_end": "absorber" | "mirror", "mirror_reflectivity" (default 1), "surface_reflectivity" (per
      internal reflection, default 1), "attenuation_length_mm" (optional), "photons_per_mm" (N_0 per unit sin^2
      theta_c for Z = 1)}. Photons are trapped only where the incidence on every reflecting face exceeds the critical
      angle (sin i > outside_index / index).
  window_ns [t1, t2]; include_poisson_term (default true); report_peaks (default false: write every track's path
      peaks per hypothesis and pixel).
  time-imaging: pixels on the readout face, {"grid": {"ny", "nz", "pitch_y_mm", "pitch_z_mm", "size_y_mm",
      "size_z_mm", "y0_mm", "z0_mm"}} (id = iz * ny + iy) or {"list": [{"id", "y_mm", "z_mm", "size_y_mm",
      "size_z_mm"}]}, with "efficiency" (default 1), "efficiency_map", "tube" (default tube name) and "tube_map";
      tubes {NAME: {"components": [{"fraction", "offset_ps", "width_ps"}]}} (the measured multi-Gaussian transit-time
      spread per tube); electronics {"sigma_ps", "reference_amplitude"} (sigma_electronics = sigma_ps * reference / amplitude
      per photon when both are given); peak_width_floor_ns (default 0, added in quadrature to every path peak).
      Path peaks per (pixel, hypothesis) are computed for the rectangular bar by unfolding: images
      y_k = k W + (-1)^k y, z_k = k T + (-1)^k z (and x = -L via the far-end mirror); the emission point on the track
      segment inside the bar is the root of angle(Q - P(s), track) = theta_h (monotonic in s); t_ck = t_flight +
      s / (beta c) + l n_g / c; the expected count N_ck = eff_c Z^2 N_0 sin^2 theta_h / (2 pi |d(Y, Z)/d(s, phi)|)
      integrated over the pixel on a 3 x 3 midpoint grid whose cells are split 2 x 2, up to twice, while the edge of
      the region reached by a trapped path may cross them (its first-order signed distance from the angle margins at
      the segment ends and the total-internal-reflection margins, each over its gradient on the plane); a last cell
      still crossed counts the part on the reached side of that straight edge (parts not reached, or reached without
      total internal reflection, count zero), times the reflectivities and the attenuation; t_ck and sigma_ck the density-weighted
      mean and standard deviation of the path time over the pixel (between the cells, plus within each cell that of
      the least-squares time gradient, which on a full uniform grid is the m^2 / (m^2 - 1) scaling of the midpoint
      variance), sigma_ck combined in quadrature with peak_width_floor_ns. A track may instead carry "peaks": {HYP: {PIXEL: [{"t_ns", "sigma_ns", "n_expected", "path"}]}}
      (a supplied per-pixel peak table, times from the event start).
      Likelihood (arXiv:2504.19090 sec. 8.2, eqs. 12-14): ln L_h = sum_i ln[(N_h S_h(c_i, t_i) + N_B B(c_i, t_i)) /
      (N_h + N_B)] + ln P_mu(N), S_h = (1 / N_h) sum_k N_ck sum_j f_j G(t - t_ck - t_TTS,j; sigma_ck (+) sigma_TTS,j
      (+) sigma_electronics), N_h the in-window signal, B = (eps_c / sum eps) / (t2 - t1).
  angle-imaging: pixels {"list": [{"id", "position_mm": [x, y, z]}]} on the detection surface beyond the readout
      face, expansion {"index", "group_index" (default index), "pinhole_mm" (default the face centre)},
      photon_angle_sigma_rad, photon_time_sigma_ns, time_window_sigmas (default 3), detection_fraction (detected over
      emitted photons), background_angle_range_rad (default pi/2). Per photon the direction from the pinhole, refracted
      back into the bar, gives the eight path ambiguities (sign of the y and z components, direct or via the far-end
      mirror); those within time_window_sigmas of their predicted time are kept, and per hypothesis the one closest
      to theta_h is used: ln L_h = sum_i ln[(N_h G(theta_i - theta_h; sigma) + N_B / D) / (N_h + N_B)] + ln P_mu(N),
      N_h = Z^2 N_0 L sin^2 theta_h times detection_fraction (arXiv:hep-ex/0010068 p. 3; arXiv:2002.07990 secs. 2-3).
  background: {"track_free_modules": [{"module", "hits_in_window"}], "fallback_per_module"}: N_B is the mean count of
      the track-free modules of the event; without any, the fallback is used and the track carries the flag
      background-fallback; without either the input is rejected. An event may override it.
  start_time: {"value_ns", "source", "uncertainty_ns" (reported with the result, not used in the likelihood),
      "kind": "independent" | "fitted-disjoint-half"} or {"fit":
      {"range_ns": [lo, hi], "step_ns", "bunch_period_ns", "bunch_phase_ns"}}: the common offset maximizing the summed
      ln L of the tracks identified outside this likelihood (identified_as), over the photons of one window fixed in
      hit time ([t1 + lo, t2 + hi] for every trial offset, N_B scaled to its length), rounded to the bunch clock when a
      period is given, else unrounded. An event may override it. module_offsets_ns {MODULE: offset} and module_offsets_kind
      ("independent" | "fitted-disjoint-half").
  events: [{"id", "tracks": [{"id", "module", "position_mm", "direction", "momentum_gev", "covariance" (an object,
      echoed; in angle imaging its "direction_rad2" widens photon_angle_sigma_rad in quadrature by sqrt((C_11 +
      C_22) / 2) as in the ring tool, reported as track_direction_sigma_rad; in time imaging it is carried only, the
      direction error not being propagated into the path times), "flight_path_mm", "identified_as", "hits": [{"pixel", "time_ns", "amplitude"}],
      "peaks"}]}].

Per-track statuses: out-of-acceptance (the track misses the bar), start-time-missing (no start time, or a fit with no
identified track), no-photons (no hit in the window), ok; flag background-fallback. Per photon: the most likely path
under the best hypothesis and whether the background is more likely.

check-time block (Tool hooks closure): pixel_groups {NAME: [pixel ids]} (groups are formed per module),
  assignment_half_window_widths, tolerance_ns, z, min_count, control_group {"module", "group"}, control_k,
  read_back_fraction (of a shift, from simulation), zero_bias_expectation_ns (a number or {group: value}, from
  simulation with the same assignment), pixel_share_min. All required and echoed. The start time must not be fitted
  to the checked tracks' photons (start_time value with kind independent or fitted-disjoint-half; a fit block is
  rejected) and every checked track carries identified_as. Photons in the window are assigned to the most likely path
  of the identified hypothesis; those within assignment_half_window_widths peak widths of its convolved mean
  (t_ck + sum_j f_j t_TTS,j) give the residual. Per group the mean residual has the uniform background of eq. 14 in
  the same windows subtracted (using N_B; overlapping windows are counted once per window) and
  zero_bias_expectation_ns subtracted; it must lie within tolerance_ns + z s (s its statistical uncertainty,
  reported). A group below min_count is below-count (listed, not tested). The hooks fix min_count so that the expected
  s is at most a third of the tolerance: the tool reports its estimate (median convolved peak width / sqrt(min_count),
  background and peak overlap ignored) and min_count_rule_met; when it is not met the check is inconclusive (unless
  it failed). The negative control shifts the photon
  times of the control group by control_k * tolerance_ns with the start time and offsets held; it is valid only when
  the shift times read_back_fraction exceeds the widened tolerance by at least 3 s and the shift stays below half the
  smallest peak spacing of the group, and must fail. check: failed if a group fails or the control passes; else
  inconclusive if min_count does not meet that rule, no valid control group or k exists, or the groups above the
  count cover less than pixel_share_min of the pixels; else passed. inconclusive is not a pass. bias_classes lists
  what the check can see: common (only with an independent start time), module (only with independent module
  offsets), group.

Labels as in the ring tool: sticky labels of the input are carried, --status is added. No output has been compared
with a qualifying DIRC or TOP dataset: results are unvalidated, or synthetic on synthetic inputs (the shipped
example assets/time-imaging.example.json).
Output: JSON with status (core.status run status), check_status for check-time, the labels, label "[General
method]", conventions, warnings and the results. Exit codes: 0 ok or passed; 1 failed; 2 invalid input (rejected);
3 inconclusive (status incomplete).
Run: python3 <plugin root>/skills/hep-detector/scripts/cherenkov_time_imaging.py reconstruct \\
         --input <plugin root>/skills/hep-detector/assets/time-imaging.example.json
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
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cherenkov_ring_reconstruction import (CHECK_RUN_STATUS, InputError, JsonArgumentParser, Labels,  # noqa: E402
                                           delta, direction_variance, dot, edges_of, finish, frame, gauss, median, num,
                                           parse_hypotheses, required, unit, vec3)
from core import constants  # noqa: E402
from core.status import ARTIFACT_LABELS  # noqa: E402

LABEL = "[General method]"
FORMAT = "cherenkov-time-imaging-input/1"
C_MM_NS = constants.constant("speed_of_light").value * 1e-6  # mm/ns, CODATA 2022 (exact)
TWO_PI = 2.0 * math.pi
NORMAL = statistics.NormalDist()
SCAN_POINTS = 17
MAX_IMAGES = 2000  # images per direction; beyond it the input is rejected (a peak table is the way)
SUBCELLS = 3  # each pixel image starts as a 3 x 3 grid of midpoint cells;
MAX_SPLITS = 2  # a cell that the edge of the reached, trapped region may cross is split 2 x 2, up to twice
CONVENTIONS = {"length": "mm", "momentum": "GeV/c", "angle": "rad", "time": "ns (transit-time spreads in ps)",
               "log": "natural", "delta_ln_likelihood": "ln L_h - ln L_ref",
               "bar_frame": "x along the bar to the readout face at length_mm; y width, z thickness, centred",
               "time_origin": "event start: t_rel = t_hit - t0 - module offset; predictions include the time of flight",
               "extended_likelihood": "arXiv:2504.19090 eq. 12, ln P_mu(N) included unless include_poisson_term false"}


def positive_int(v, what):
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        raise InputError(f"{what}: a positive integer")
    return v


def beta_of(p, m):
    return p / math.sqrt(p * p + m * m)


def theta_of(n, beta):
    c = 1.0 / (n * beta)
    return math.acos(c) if c < 1 else None


class Model:
    def __init__(self, doc):
        if not isinstance(doc, dict):
            raise InputError("input: a JSON object")
        if doc.get("format") != FORMAT:
            raise InputError(f"input: format must be {FORMAT!r}")
        self.doc = doc
        self.mode = doc.get("mode")
        if self.mode not in ("time-imaging", "angle-imaging"):
            raise InputError("mode: 'time-imaging' or 'angle-imaging'")
        self.hyps = parse_hypotheses(doc.get("hypotheses"))
        self.names = [h["name"] for h in self.hyps]
        self.ref = doc.get("reference_hypothesis", self.names[0])
        if self.ref not in self.names:
            raise InputError("reference_hypothesis: not among the hypotheses")
        self.radiator_bar = self._parse_bar(doc.get("bar"))
        w = edges_of(doc.get("window_ns"), "window_ns")
        self.t1, self.t2 = w[0], w[1]
        self.poisson = bool(doc.get("include_poisson_term", True))
        self.report_peaks = bool(doc.get("report_peaks", False))
        if self.mode == "time-imaging":
            self._time_imaging(doc)
        else:
            self._angle_imaging(doc)
        self.eff_sum = sum(px["eff"] for px in self.pixels.values())
        if self.eff_sum <= 0:
            raise InputError("pixels: the efficiencies sum to zero")
        self.background = doc.get("background")
        self.start_time = doc.get("start_time")
        offs = doc.get("module_offsets_ns", {}) or {}
        if not isinstance(offs, dict):
            raise InputError("module_offsets_ns: an object")
        self.offsets = {str(k): num(v, f"module_offsets_ns.{k}") for k, v in offs.items()}
        self.offsets_kind = doc.get("module_offsets_kind", "independent")
        if self.offsets_kind not in ("independent", "fitted-disjoint-half"):
            raise InputError("module_offsets_kind: 'independent' or 'fitted-disjoint-half'")
        self.events = doc.get("events")
        if not isinstance(self.events, list) or not self.events:
            raise InputError("events: a non-empty list")
        self.peak_cache = {}

    def _parse_bar(self, b):
        if not isinstance(b, dict):
            raise InputError("bar: an object")
        n = num(b.get("index"), "bar.index", positive=True)
        if n <= 1:
            raise InputError("bar.index must exceed 1")
        radiator_bar = {"L": num(b.get("length_mm"), "bar.length_mm", positive=True),
               "W": num(b.get("width_mm"), "bar.width_mm", positive=True),
               "T": num(b.get("thickness_mm"), "bar.thickness_mm", positive=True),
               "n": n, "ng": num(b.get("group_index", n), "bar.group_index", positive=True),
               "n0": num(b.get("outside_index", 1.0), "bar.outside_index", positive=True),
               "far_end": b.get("far_end", "absorber"),
               "mirror_refl": num(b.get("mirror_reflectivity", 1.0), "bar.mirror_reflectivity", nonneg=True),
               "surface_refl": num(b.get("surface_reflectivity", 1.0), "bar.surface_reflectivity", nonneg=True),
               "N0": num(b.get("photons_per_mm"), "bar.photons_per_mm", positive=True)}
        if radiator_bar["far_end"] not in ("absorber", "mirror"):
            raise InputError("bar.far_end: 'absorber' or 'mirror'")
        att = b.get("attenuation_length_mm")
        radiator_bar["inv_att"] = 0.0 if att is None else 1.0 / num(att, "bar.attenuation_length_mm", positive=True)
        radiator_bar["cos_trap"] = math.sqrt(max(0.0, 1.0 - (radiator_bar["n0"] / n) ** 2))  # |u_normal| below this is trapped
        return radiator_bar

    def _time_imaging(self, doc):
        p = doc.get("pixels")
        if not isinstance(p, dict):
            raise InputError("pixels: an object")
        tubes = doc.get("tubes")
        if not isinstance(tubes, dict) or not tubes:
            raise InputError("tubes: an object of transit-time spreads per tube")
        self.tubes = {}
        for name, t in tubes.items():
            comps = t.get("components") if isinstance(t, dict) else None
            if not isinstance(comps, list) or not comps:
                raise InputError(f"tubes.{name}.components: a non-empty list")
            fr = [num(c.get("fraction"), f"tubes.{name}.fraction", positive=True) for c in comps]
            tot = sum(fr)
            self.tubes[str(name)] = [{"f": f / tot, "o": num(c.get("offset_ps", 0.0), f"tubes.{name}.offset_ps") * 1e-3,
                                      "w": num(c.get("width_ps"), f"tubes.{name}.width_ps", positive=True) * 1e-3}
                                     for f, c in zip(fr, comps)]
        el = doc.get("electronics", {}) or {}
        self.sigma_electronics = num(el.get("sigma_ps", 0.0), "electronics.sigma_ps", nonneg=True) * 1e-3
        self.ref_amp = None if el.get("reference_amplitude") is None else \
            num(el["reference_amplitude"], "electronics.reference_amplitude", positive=True)
        self.floor = num(doc.get("peak_width_floor_ns", 0.0), "peak_width_floor_ns", nonneg=True)
        eff0 = num(p.get("efficiency", 1.0), "pixels.efficiency", nonneg=True)
        effmap = p.get("efficiency_map", {}) or {}
        tube0 = p.get("tube", next(iter(self.tubes)))
        tubemap = p.get("tube_map", {}) or {}
        raw = []
        if "grid" in p:
            g = p["grid"]
            ny, nz = positive_int(g.get("ny"), "pixels.grid.ny"), positive_int(g.get("nz"), "pixels.grid.nz")
            py, pz = num(g.get("pitch_y_mm"), "pixels.grid.pitch_y_mm", positive=True), \
                num(g.get("pitch_z_mm"), "pixels.grid.pitch_z_mm", positive=True)
            sy, sz = num(g.get("size_y_mm", py), "pixels.grid.size_y_mm", positive=True), \
                num(g.get("size_z_mm", pz), "pixels.grid.size_z_mm", positive=True)
            y0, z0 = num(g.get("y0_mm"), "pixels.grid.y0_mm"), num(g.get("z0_mm"), "pixels.grid.z0_mm")
            for iz in range(nz):
                for iy in range(ny):
                    raw.append((str(iz * ny + iy), y0 + iy * py, z0 + iz * pz, sy, sz))
        elif isinstance(p.get("list"), list) and p["list"]:
            for k, e in enumerate(p["list"]):
                w = f"pixels.list[{k}]"
                raw.append((str(e.get("id", k)), num(e.get("y_mm"), f"{w}.y_mm"), num(e.get("z_mm"), f"{w}.z_mm"),
                            num(e.get("size_y_mm"), f"{w}.size_y_mm", positive=True),
                            num(e.get("size_z_mm"), f"{w}.size_z_mm", positive=True)))
        else:
            raise InputError("pixels: a grid or a non-empty list")
        self.pixels = {}
        for pid, y, z, sy, sz in raw:
            if abs(y) > self.radiator_bar["W"] / 2 + 1e-9 or abs(z) > self.radiator_bar["T"] / 2 + 1e-9:
                raise InputError(f"pixels: pixel {pid} lies outside the readout face")
            tube = str(tubemap.get(pid, tube0))
            if tube not in self.tubes:
                raise InputError(f"pixels: pixel {pid} names an unknown tube {tube!r}")
            self.pixels[pid] = {"id": pid, "y": y, "z": z, "sy": sy, "sz": sz, "tube": tube,
                                "eff": num(effmap.get(pid, eff0), f"pixels.efficiency_map.{pid}", nonneg=True)}

    def _angle_imaging(self, doc):
        p = doc.get("pixels")
        if not isinstance(p, dict) or not isinstance(p.get("list"), list) or not p["list"]:
            raise InputError("pixels: {\"list\": [{id, position_mm}]} for angle imaging")
        ex = doc.get("expansion")
        if not isinstance(ex, dict):
            raise InputError("expansion: an object")
        self.n_exp = num(ex.get("index"), "expansion.index", positive=True)
        self.expansion_group_index = num(ex.get("group_index", self.n_exp), "expansion.group_index", positive=True)
        self.pinhole = vec3(ex.get("pinhole_mm", [self.radiator_bar["L"], 0.0, 0.0]), "expansion.pinhole_mm")
        self.sig_theta = num(doc.get("photon_angle_sigma_rad"), "photon_angle_sigma_rad", positive=True)
        self.sig_time = num(doc.get("photon_time_sigma_ns"), "photon_time_sigma_ns", positive=True)
        self.k_time = num(doc.get("time_window_sigmas", 3.0), "time_window_sigmas", positive=True)
        self.det_frac = num(doc.get("detection_fraction"), "detection_fraction", positive=True)
        self.d_angle = num(doc.get("background_angle_range_rad", math.pi / 2), "background_angle_range_rad", positive=True)
        eff0 = num(p.get("efficiency", 1.0), "pixels.efficiency", nonneg=True)
        self.pixels = {}
        for k, e in enumerate(p["list"]):
            pid = str(e.get("id", k))
            pos = vec3(e.get("position_mm"), f"pixels.list[{k}].position_mm")
            if pos[0] <= self.pinhole[0]:
                raise InputError(f"pixels.list[{k}]: the detection surface lies beyond the readout face (x > pinhole)")
            self.pixels[pid] = {"id": pid, "pos": pos, "eff": num(e.get("efficiency", eff0), f"pixels.list[{k}].efficiency", nonneg=True)}


# ------------------------------------------------------------------------------------------------ track geometry
def bar_segment(radiator_bar, p0, t):
    """[s_in, s_out] of the track inside the bar box, or None."""
    lo, hi = -1e300, 1e300
    bounds = ((0.0, radiator_bar["L"]), (-radiator_bar["W"] / 2, radiator_bar["W"] / 2), (-radiator_bar["T"] / 2, radiator_bar["T"] / 2))
    for i, (a, b) in enumerate(bounds):
        if abs(t[i]) < 1e-15:
            if not a <= p0[i] <= b:
                return None
            continue
        s1, s2 = (a - p0[i]) / t[i], (b - p0[i]) / t[i]
        lo, hi = max(lo, min(s1, s2)), min(hi, max(s1, s2))
    if hi - lo <= 1e-9:
        return None
    return lo, hi


class Track:
    def __init__(self, model, tr, what):
        self.raw = tr
        self.what = what
        self.id = tr.get("id")
        self.module = str(tr.get("module", "0"))
        self.p0 = vec3(tr.get("position_mm"), f"{what}.position_mm")
        self.t = unit(vec3(tr.get("direction"), f"{what}.direction"), f"{what}.direction")
        self.e1, self.e2 = frame(self.t)
        self.p = num(tr.get("momentum_gev"), f"{what}.momentum_gev", positive=True)
        self.flight = num(tr.get("flight_path_mm", 0.0), f"{what}.flight_path_mm", nonneg=True)
        self.direction_var = direction_variance(tr, what)
        self.identified = tr.get("identified_as")
        if self.identified is not None and self.identified not in model.names:
            raise InputError(f"{what}.identified_as: not among the hypotheses")
        self.segment = bar_segment(model.radiator_bar, self.p0, self.t)
        self.hits = []
        for i, h in enumerate(tr.get("hits", []) or []):
            if not isinstance(h, dict):
                raise InputError(f"{what}.hits[{i}]: an object")
            pid = str(h.get("pixel"))
            if pid not in model.pixels:
                raise InputError(f"{what}.hits[{i}]: unknown pixel {pid}")
            amp = h.get("amplitude")
            self.hits.append({"pixel": pid, "time": num(h.get("time_ns"), f"{what}.hits[{i}].time_ns"),
                              "amplitude": None if amp is None else num(amp, f"{what}.hits[{i}].amplitude", positive=True)})
        self.table = tr.get("peaks")
        self.peaks = {}

    def point(self, s):
        return [self.p0[i] + s * self.t[i] for i in range(3)]

    def emit_time(self, s, beta):
        return (self.flight + (s - self.segment[0])) / (beta * C_MM_NS)


# --------------------------------------------------------------------------------------------- time-imaging peaks
def solve_path(track, q, theta, ends=None):
    """The emission parameter s on the track segment with angle(q - P(s), t) = theta, or None (monotonic in s); ends
    optionally gives the angle minus theta at both segment ends."""
    s_in, s_out = track.segment
    px, py, pz = track.p0
    tx, ty, tz = track.t
    qx, qy, qz = q

    def f(s):
        vx, vy, vz = qx - px - s * tx, qy - py - s * ty, qz - pz - s * tz
        c = (vx * tx + vy * ty + vz * tz) / math.sqrt(vx * vx + vy * vy + vz * vz)
        return math.acos(max(-1.0, min(1.0, c))) - theta

    fa, fb = ends if ends is not None else (f(s_in), f(s_out))
    if fa > 0 or fb < 0:
        return None
    a, b = s_in, s_out
    tol = 1e-9 * (1.0 + abs(s_out - s_in))
    side = 0
    for _ in range(200):  # regula falsi, Illinois variant, on the bracket [a, b]
        if b - a <= tol:
            break
        m = (a * fb - b * fa) / (fb - fa) if fb > fa else 0.5 * (a + b)
        if not a < m < b:
            m = 0.5 * (a + b)
        fm = f(m)
        if abs(fm) < 1e-14:
            return m
        if fm < 0:
            a, fa = m, fm
            if side < 0:
                fb *= 0.5
            side = -1
        else:
            b, fb = m, fm
            if side > 0:
                fa *= 0.5
            side = 1
    return 0.5 * (a + b)


def image_rows(model, track, theta, qx, yk):
    """Z interval(s) of the unfolded readout plane x = qx, row Y = yk, reached by the cone from the segment."""
    c2 = math.cos(theta) ** 2
    t = track.t
    s_in, s_out = track.segment
    zs = []
    for k in range(SCAN_POINTS):
        s = s_in + (s_out - s_in) * k / (SCAN_POINTS - 1)
        pnt = track.point(s)
        dx, dy = qx - pnt[0], yk - pnt[1]
        a = dx * t[0] + dy * t[1]
        b = dx * dx + dy * dy
        qa, qb, qc = t[2] * t[2] - c2, 2 * a * t[2], a * a - c2 * b
        roots = []
        if abs(qa) < 1e-14:
            if abs(qb) > 1e-300:
                roots = [-qc / qb]
        else:
            disc = qb * qb - 4 * qa * qc
            if disc >= 0:
                r = math.sqrt(disc)
                roots = [(-qb - r) / (2 * qa), (-qb + r) / (2 * qa)]
        zs.extend(pnt[2] + dz for dz in roots if a + t[2] * dz > 0)
    return zs


def path_time_and_density(model, track, theta, q, beta, zsq, ends=None):
    """(t, l, u, density per mm^2 on the unfolded plane) of the path to q, or None. The density is N_0 Z^2 sin^2
    theta / (2 pi) over the Jacobian of (s, phi) -> (Y, Z) on the plane x = q_x, from the ray P(s) + lambda u(phi):
    dY/ds = t_y - t_x u_y / u_x, dY/dphi = lambda (u'_y - u'_x u_y / u_x), likewise for Z."""
    s = solve_path(track, q, theta, ends)
    if s is None:
        return None
    pnt = track.point(s)
    v = [q[i] - pnt[i] for i in range(3)]
    length = math.sqrt(dot(v, v))
    u = [x / length for x in v]
    tt = track.emit_time(s, beta) + length * model.radiator_bar["ng"] / C_MM_NS
    if abs(u[0]) < 1e-15:
        return None
    st = math.sin(theta)
    t, e1, e2 = track.t, track.e1, track.e2
    cp, sp = dot(u, e1), dot(u, e2)  # st cos(phi), st sin(phi)
    du = [cp * e2[i] - sp * e1[i] for i in range(3)]  # d u / d phi
    ys, zs_ = t[1] - t[0] * u[1] / u[0], t[2] - t[0] * u[2] / u[0]
    yp, zp = length * (du[1] - du[0] * u[1] / u[0]), length * (du[2] - du[0] * u[2] / u[0])
    jac = abs(ys * zp - yp * zs_)
    if jac <= 0:
        return None
    dens = zsq * model.radiator_bar["N0"] * st * st / TWO_PI / jac
    return tt, length, u, dens


def reach_margin(track, q, s, theta, sign):
    """(signed distance on the plane x = q_x, inward normal y, z) of q from the edge where the cone from P(s)
    reaches it, sign +1 at the segment start (inside while the angle to q is below theta), -1 at its end; first
    order: the angle's gradient with respect to q is -(t - cos(a) v / |v|) / (|v| sin a)."""
    tx, ty, tz = track.t
    vx, vy, vz = q[0] - track.p0[0] - s * tx, q[1] - track.p0[1] - s * ty, q[2] - track.p0[2] - s * tz
    n = math.sqrt(vx * vx + vy * vy + vz * vz)
    c = max(-1.0, min(1.0, (vx * tx + vy * ty + vz * tz) / n))
    gy, gz = sign * (ty - c * vy / n), sign * (tz - c * vz / n)  # times |v| sin a: the gradient of the margin
    g = math.hypot(gy, gz)
    margin = sign * (theta - math.acos(c))
    if g < 1e-12:
        return (float("inf") if margin >= 0 else -float("inf")), 0.0, 1.0
    return margin * n * math.sqrt(max(0.0, 1.0 - c * c)) / g, gy / g, gz / g


def path_sample(model, track, theta, beta, zsq, q, ky, kz):
    """(time, density, signed edge distance in mm, inward normal y, z) at q on the unfolded plane; time and density
    None where no path reaches q (a path that is not trapped has a negative distance). The edge distance is the
    first-order distance of q from the nearest edge of the region reached by a trapped path (negative outside): the
    angle margins at the two segment ends and the total-internal-reflection margins of the faces met, each over its
    gradient on the plane."""
    radiator_bar = model.radiator_bar
    s_in, s_out = track.segment
    edges = [reach_margin(track, q, s_in, theta, 1.0), reach_margin(track, q, s_out, theta, -1.0)]
    worst = min(edges)
    if worst[0] < 0:
        return (None, None) + worst
    got = path_time_and_density(model, track, theta, q, beta, zsq)
    if got is None:
        return None, None, 0.0, 1.0, 0.0
    tt, length, u, dens = got
    t = track.t
    w = [t[i] - dot(u, t) * u[i] for i in range(3)]
    s2 = math.sin(theta) ** 2
    for k, image in ((1, ky), (2, kz)):
        if image == 0:
            continue
        sg = 1.0 if u[k] >= 0 else -1.0
        grad = [-sg * ((1.0 if j == k else 0.0) - u[k] * u[j] - w[k] * w[j] / s2) / length for j in (1, 2)]
        g = math.hypot(grad[0], grad[1])
        margin = radiator_bar["cos_trap"] - abs(u[k])
        edges.append((margin / g, grad[0] / g, grad[1] / g) if g > 1e-15 else
                     ((float("inf") if margin >= 0 else -float("inf")), 1.0, 0.0))
    worst = min(edges)  # negative where a face it meets does not reflect it totally
    return (tt, dens * math.exp(-length * radiator_bar["inv_att"])) + worst


def clip_fraction(a, b, d, ny, nz):
    """(fraction, centroid y, z) of the part of the rectangle [-a, a] x [-b, b] where ny y + nz z + d >= 0."""
    poly = [(-a, -b), (a, -b), (a, b), (-a, b)]
    out = []
    for i, p in enumerate(poly):
        q = poly[(i + 1) % 4]
        fp, fq = ny * p[0] + nz * p[1] + d, ny * q[0] + nz * q[1] + d
        if fp >= 0:
            out.append(p)
        if (fp >= 0) != (fq >= 0):
            r = fp / (fp - fq)
            out.append((p[0] + r * (q[0] - p[0]), p[1] + r * (q[1] - p[1])))
    if len(out) < 3:
        return 0.0, 0.0, 0.0
    area = cy = cz = 0.0
    for i, p in enumerate(out):
        q = out[(i + 1) % len(out)]
        cross = p[0] * q[1] - q[0] * p[1]
        area += cross
        cy += (p[0] + q[0]) * cross
        cz += (p[1] + q[1]) * cross
    if abs(area) < 1e-300:
        return 0.0, 0.0, 0.0
    return abs(area) / 2 / (4 * a * b), cy / (3 * area), cz / (3 * area)


def pixel_points(model, track, theta, beta, zsq, px, qx, yk, zk, sgn_y, sgn_z, ky, kz):
    """(time, density, area fraction, dy, dz, cy, cz) of the cells of the pixel's image where a trapped path exists
    (time and density at the offset (dy, dz) from the pixel centre, cy, cz the centroid of the part counted from
    there, all in mm across the pixel): a
    SUBCELLS x SUBCELLS midpoint grid whose cells are split 2 x 2, up to MAX_SPLITS times, while the edge of the
    reached region may cross them (so that a part reached between the midpoints is found); a last cell still crossed
    counts the part on the reached side of the straight edge through it, with its own time and density or, where no
    path reaches its midpoint, those of the nearest reached cell."""
    pts, partial = [], []
    diag = math.hypot(px["sy"], px["sz"])
    h0 = 0.5 / SUBCELLS
    stack = [((i + 0.5) / SUBCELLS - 0.5, (j + 0.5) / SUBCELLS - 0.5, h0, 0)
             for i in range(SUBCELLS) for j in range(SUBCELLS)]
    while stack:
        fy, fz, h, depth = stack.pop()
        dy, dz = fy * px["sy"], fz * px["sz"]
        tt, dens, edge, ny, nz = path_sample(model, track, theta, beta, zsq,
                                             [qx, yk + sgn_y * dy, zk + sgn_z * dz], ky, kz)
        if depth < MAX_SPLITS and abs(edge) < h * diag:
            stack.extend((fy + a * h / 2, fz + b * h / 2, h / 2, depth + 1) for a in (-1, 1) for b in (-1, 1))
            continue
        hy, hz = h * px["sy"], h * px["sz"]
        frac, cy, cz = (1.0 if edge >= 0 else 0.0), 0.0, 0.0
        if abs(edge) < hy * abs(ny) + hz * abs(nz):  # the edge crosses this last cell
            frac, cy, cz = clip_fraction(hy, hz, edge, sgn_y * ny, sgn_z * nz)
        if frac <= 0:
            continue
        if tt is not None:
            pts.append((tt, dens, 4 * h * h * frac, dy, dz, cy, cz))
        else:
            partial.append((4 * h * h * frac, dy + cy, dz + cz))
    if pts:
        for area, y, z in partial:
            near = min(pts, key=lambda p: (p[3] - y) ** 2 + (p[4] - z) ** 2)
            pts.append((near[0], near[1], area, near[3], near[4], y - near[3], z - near[4]))
    return pts


def path_moments(pts, px):
    """(weight, mean, variance) of the path time over the pixel, density weighted. A time gradient is fitted to the
    sampled cells by weighted least squares; each cell's time is moved by it from its sample to the centroid of the
    part counted, and the variance is that between the cells plus, within each cell, that of the gradient across it:
    for a full uniform m x m grid the midpoint-grid variance scaled by m^2 / (m^2 - 1)."""
    weight = sum(w * a for _, w, a, _, _, _, _ in pts)
    gy = gz = 0.0
    if len(pts) >= 3:
        my = sum(w * a * y for _, w, a, y, _, _, _ in pts) / weight
        mz = sum(w * a * z for _, w, a, _, z, _, _ in pts) / weight
        mt = sum(w * a * t for t, w, a, _, _, _, _ in pts) / weight
        syy = sum(w * a * (y - my) ** 2 for _, w, a, y, _, _, _ in pts)
        szz = sum(w * a * (z - mz) ** 2 for _, w, a, _, z, _, _ in pts)
        syz = sum(w * a * (y - my) * (z - mz) for _, w, a, y, z, _, _ in pts)
        sty = sum(w * a * (t - mt) * (y - my) for t, w, a, y, _, _, _ in pts)
        stz = sum(w * a * (t - mt) * (z - mz) for t, w, a, _, z, _, _ in pts)
        det = syy * szz - syz * syz
        if syy + szz <= 1e-9 * weight * (px["sy"] ** 2 + px["sz"] ** 2):
            pass  # one sampled point: no gradient
        elif det > 1e-6 * (syy + szz) ** 2:
            gy, gz = (sty * szz - stz * syz) / det, (stz * syy - sty * syz) / det
        elif syy + szz > 0:  # cells along one line: the gradient along it only
            ang = 0.5 * math.atan2(2 * syz, syy - szz)
            dy, dz = math.cos(ang), math.sin(ang)
            spread = dy * dy * syy + 2 * dy * dz * syz + dz * dz * szz
            if spread > 0:
                g = (dy * sty + dz * stz) / spread
                gy, gz = g * dy, g * dz
    times = [(t + gy * cy + gz * cz, w * a) for t, w, a, _, _, cy, cz in pts]
    mean = sum(t * wa for t, wa in times) / weight
    between = sum(wa * (t - mean) ** 2 for t, wa in times) / weight
    within = sum(w * a * a * (gy * gy * px["sy"] ** 2 + gz * gz * px["sz"] ** 2) for _, w, a, _, _, _, _ in pts) / 12 / weight
    return weight, mean, between + within


def computed_peaks(model, track, hyp):
    """{pixel: [peak]} for one hypothesis, by unfolding the rectangular bar."""
    radiator_bar = model.radiator_bar
    beta = beta_of(track.p, hyp["mass_gev"])
    theta = theta_of(radiator_bar["n"], beta)
    out = {pid: [] for pid in model.pixels}
    if theta is None:
        return out, None
    zsq = hyp["charge"] ** 2
    l_max = max(0.0, model.t2) * C_MM_NS / radiator_bar["ng"] + radiator_bar["L"]
    ky_max = int(math.ceil(l_max / radiator_bar["W"])) + 1
    if ky_max > MAX_IMAGES:
        raise InputError(f"bar and window: more than {MAX_IMAGES} images across the width; use a supplied peak table")
    images_x = [("direct", radiator_bar["L"])] + ([("mirror", -radiator_bar["L"])] if radiator_bar["far_end"] == "mirror" else [])
    for pid, px in model.pixels.items():
        for label, qx in images_x:
            for ky in range(-ky_max, ky_max + 1):
                yk = ky * radiator_bar["W"] + (-1) ** (ky % 2) * px["y"]
                zs = image_rows(model, track, theta, qx, yk)
                if not zs:
                    continue
                lo, hi = min(zs) - radiator_bar["T"], max(zs) + radiator_bar["T"]
                if (hi - lo) / radiator_bar["T"] > MAX_IMAGES:
                    raise InputError(f"bar and window: more than {MAX_IMAGES} images across the thickness; "
                                     "use a supplied peak table")
                for kz in range(int(math.floor(lo / radiator_bar["T"])) - 1, int(math.ceil(hi / radiator_bar["T"])) + 2):
                    zk = kz * radiator_bar["T"] + (-1) ** (kz % 2) * px["z"]
                    if not lo <= zk <= hi:
                        continue
                    sgn_y, sgn_z = (-1) ** (ky % 2), (-1) ** (kz % 2)
                    pts = pixel_points(model, track, theta, beta, zsq, px, qx, yk, zk, sgn_y, sgn_z, ky, kz)
                    if not pts:
                        continue
                    weight, mean, var = path_moments(pts, px)
                    if mean > model.t2 + 1.0 or mean < model.t1 - 50.0:
                        continue
                    refl = radiator_bar["surface_refl"] ** (abs(ky) + abs(kz)) * (radiator_bar["mirror_refl"] if label == "mirror" else 1.0)
                    n_exp = px["eff"] * weight * px["sy"] * px["sz"] * refl
                    sig = math.sqrt(var + model.floor ** 2)
                    if sig <= 0:
                        sig = 1e-4
                    out[pid].append({"path": f"{label} ky={ky} kz={kz}", "t_ns": mean, "sigma_ns": sig,
                                     "n_expected": n_exp, "reflections": abs(ky) + abs(kz) + (1 if label == "mirror" else 0),
                                     "pixel_fraction_reached": sum(p[2] for p in pts)})
    return out, theta


def table_peaks(model, track, name):
    tab = track.table.get(name) if isinstance(track.table, dict) else None
    if not isinstance(tab, dict):
        raise InputError(f"{track.what}.peaks: no table for hypothesis {name}")
    out = {pid: [] for pid in model.pixels}
    for pid, items in tab.items():
        if str(pid) not in model.pixels:
            raise InputError(f"{track.what}.peaks.{name}: unknown pixel {pid}")
        for j, e in enumerate(items or []):
            w = f"{track.what}.peaks.{name}.{pid}[{j}]"
            out[str(pid)].append({"path": str(e.get("path", j)), "t_ns": num(e.get("t_ns"), f"{w}.t_ns"),
                                  "sigma_ns": num(e.get("sigma_ns"), f"{w}.sigma_ns", positive=True),
                                  "n_expected": num(e.get("n_expected"), f"{w}.n_expected", nonneg=True)})
    return out


def peaks_for(model, track):
    """Path peaks per hypothesis; computed peaks are shared by tracks of the same geometry and momentum."""
    if track.peaks:
        return track.peaks
    key = (tuple(track.p0), tuple(track.t), track.p, track.flight)
    if track.table is None and key in model.peak_cache:
        track.peaks = model.peak_cache[key]
        return track.peaks
    for h in model.hyps:
        if track.table is not None:
            track.peaks[h["name"]] = (table_peaks(model, track, h["name"]), None)
        else:
            track.peaks[h["name"]] = computed_peaks(model, track, h)
    if track.table is None:
        model.peak_cache[key] = track.peaks
    return track.peaks


def electronics_sigma_for(model, amp):
    if model.ref_amp is not None and amp is not None:
        return model.sigma_electronics * model.ref_amp / amp
    return model.sigma_electronics


def peak_components(model, pid, peak, sigma_electronics):
    """(weight, mean, sigma) of the convolved Gaussians of one path peak."""
    return [(peak["n_expected"] * c["f"], peak["t_ns"] + c["o"],
             math.sqrt(peak["sigma_ns"] ** 2 + c["w"] ** 2 + sigma_electronics ** 2))
            for c in model.tubes[model.pixels[pid]["tube"]]]


def peak_moments(model, pid, peak):
    """Mean t_ck + sum_j f_j t_TTS,j and standard deviation of the convolved peak (nominal electronics)."""
    comps = model.tubes[model.pixels[pid]["tube"]]
    mo = sum(c["f"] * c["o"] for c in comps)
    var = peak["sigma_ns"] ** 2 + model.sigma_electronics ** 2 + sum(c["f"] * (c["w"] ** 2 + c["o"] ** 2) for c in comps) - mo * mo
    return peak["t_ns"] + mo, math.sqrt(max(var, 1e-30))


def in_window_signal(model, peaks, window):
    a, b = window
    tot = 0.0
    for pid, items in peaks.items():
        for pk in items:
            for w, m, s in peak_components(model, pid, pk, model.sigma_electronics):
                tot += w * (NORMAL.cdf((b - m) / s) - NORMAL.cdf((a - m) / s))
    return tot


def signal_density(model, peaks, pid, t, sigma_electronics):
    best, best_path, acc = 0.0, None, 0.0
    for pk in peaks.get(pid, []):
        v = sum(w * gauss(t - m, s) for w, m, s in peak_components(model, pid, pk, sigma_electronics))
        acc += v
        if v > best:
            best, best_path = v, pk
    return acc, best, best_path


def poisson_ln(n, mu):
    if mu <= 0:
        return 0.0 if n == 0 else float("-inf")
    return n * math.log(mu) - mu - math.lgamma(n + 1)


# --------------------------------------------------------------------------------------------- per-track likelihood
def track_log_likelihood_time(model, track, t0, n_b, window=None, only=None):
    """ln L per hypothesis in a window of times from the start ([t1, t2] by default); N_B scales with its length."""
    a, b = window or (model.t1, model.t2)
    n_b = n_b * (b - a) / (model.t2 - model.t1)
    peaks = peaks_for(model, track)
    off = model.offsets.get(track.module, 0.0)
    photons = [h for h in track.hits if a <= h["time"] - t0 - off <= b]
    out, n_h = {}, {}
    bkg_unit = 1.0 / (model.eff_sum * (b - a))
    for h in model.hyps:
        if only is not None and h["name"] != only:
            continue
        pk = peaks[h["name"]][0]
        nh = in_window_signal(model, pk, (a, b))
        n_h[h["name"]] = nh
        acc = 0.0
        for ph in photons:
            t = ph["time"] - t0 - off
            dens, _, _ = signal_density(model, pk, ph["pixel"], t, electronics_sigma_for(model, ph["amplitude"]))
            tot = dens + n_b * model.pixels[ph["pixel"]]["eff"] * bkg_unit
            if tot <= 0 or nh + n_b <= 0:
                acc = float("-inf")
                break
            acc += math.log(tot / (nh + n_b))
        if model.poisson and math.isfinite(acc):
            acc += poisson_ln(len(photons), nh + n_b)
        out[h["name"]] = acc
    return out, n_h, photons


def angle_candidates(model, track, ph, t0, beta):
    """(theta, label, predicted time) of each time-consistent path of a photon for one hypothesis's beta."""
    radiator_bar = model.radiator_bar
    px = model.pixels[ph["pixel"]]
    seg = track.segment
    s_mid = 0.5 * (seg[0] + seg[1])
    pm = track.point(s_mid)
    d = [px["pos"][i] - model.pinhole[i] for i in range(3)]
    dist = math.sqrt(dot(d, d))
    d = [x / dist for x in d]
    ty, tz = d[1] * model.n_exp / radiator_bar["n"], d[2] * model.n_exp / radiator_bar["n"]
    if ty * ty + tz * tz >= 1:
        return []
    dx = math.sqrt(1 - ty * ty - tz * tz)
    out = []
    off = model.offsets.get(track.module, 0.0)
    t = ph["time"] - t0 - off
    ends = [("direct", 1.0)] + ([("mirror", -1.0)] if radiator_bar["far_end"] == "mirror" else [])
    for label, sx in ends:
        for sy in (1.0, -1.0):
            for sz in (1.0, -1.0):
                u = [sx * dx, sy * ty, sz * tz]
                if abs(u[1]) >= radiator_bar["cos_trap"] or abs(u[2]) >= radiator_bar["cos_trap"]:
                    continue
                length = ((radiator_bar["L"] - pm[0]) if sx > 0 else (pm[0] + radiator_bar["L"])) / dx
                tp = track.emit_time(s_mid, beta) + length * radiator_bar["ng"] / C_MM_NS + dist * model.expansion_group_index / C_MM_NS
                if abs(t - tp) > model.k_time * model.sig_time:
                    continue
                theta = math.acos(max(-1.0, min(1.0, dot(u, track.t))))
                out.append((theta, f"{label} y{'+' if sy > 0 else '-'} z{'+' if sz > 0 else '-'}", tp))
    return out


def track_log_likelihood_angle(model, track, t0, n_b, window=None, only=None):
    a, b = window or (model.t1, model.t2)
    n_b = n_b * (b - a) / (model.t2 - model.t1)
    off = model.offsets.get(track.module, 0.0)
    photons = [h for h in track.hits if a <= h["time"] - t0 - off <= b]
    seg_len = track.segment[1] - track.segment[0]
    sig_theta = math.sqrt(model.sig_theta ** 2 + track.direction_var)
    out, n_h, chosen = {}, {}, {}
    for h in model.hyps:
        if only is not None and h["name"] != only:
            continue
        beta = beta_of(track.p, h["mass_gev"])
        th = theta_of(model.radiator_bar["n"], beta)
        nh = 0.0 if th is None else h["charge"] ** 2 * model.radiator_bar["N0"] * seg_len * math.sin(th) ** 2 * model.det_frac
        n_h[h["name"]] = nh
        acc = 0.0
        picks = []
        for ph in photons:
            cands = angle_candidates(model, track, ph, t0, beta)
            if th is not None and cands:
                best = min(cands, key=lambda c: abs(c[0] - th))
                sig = nh * gauss(best[0] - th, sig_theta)
            else:
                best, sig = None, 0.0
            picks.append(best)
            tot = sig + n_b / model.d_angle
            if tot <= 0 or nh + n_b <= 0:
                acc = float("-inf")
                break
            acc += math.log(tot / (nh + n_b))
        if model.poisson and math.isfinite(acc):
            acc += poisson_ln(len(photons), nh + n_b)
        out[h["name"]] = acc
        chosen[h["name"]] = picks
    return out, n_h, photons, chosen


def event_background(model, event, what):
    bg = event.get("background", model.background)
    if not isinstance(bg, dict):
        raise InputError(f"{what}: background {{track_free_modules, fallback_per_module}} is required")
    free = bg.get("track_free_modules", []) or []
    if free:
        counts = [num(m.get("hits_in_window"), f"{what}.background.hits_in_window", nonneg=True) for m in free]
        return statistics.fmean(counts), False, len(counts)
    if bg.get("fallback_per_module") is None:
        raise InputError(f"{what}: no track-free module and no fallback_per_module")
    return num(bg["fallback_per_module"], f"{what}.background.fallback_per_module", nonneg=True), True, 0


def log_likelihood_for(model, track, t0, n_b, window=None, only=None):
    if model.mode == "time-imaging":
        log_likelihood, n_h, photons = track_log_likelihood_time(model, track, t0, n_b, window, only)
        return log_likelihood, n_h, photons, None
    return track_log_likelihood_angle(model, track, t0, n_b, window, only)


def fit_start(model, tracks, n_b, spec, what):
    fit = spec["fit"]
    if not isinstance(fit, dict):
        raise InputError(f"{what}.start_time.fit: an object")
    rng = edges_of(fit.get("range_ns"), f"{what}.start_time.fit.range_ns")[:2]
    step = num(fit.get("step_ns"), f"{what}.start_time.fit.step_ns", positive=True)
    if (rng[1] - rng[0]) / step > 20000:
        raise InputError(f"{what}.start_time.fit: more than 20000 steps")
    used = [t for t in tracks if t.identified is not None and t.segment is not None]
    if not used:
        return None

    def objective(t0):
        # the photons stay those of one window fixed in hit time, [t1 + lo, t2 + hi], whatever the trial offset
        window = (model.t1 + rng[0] - t0, model.t2 + rng[1] - t0)
        tot = 0.0
        for t in used:
            v = log_likelihood_for(model, t, t0, n_b, window, t.identified)[0][t.identified]
            tot += v if math.isfinite(v) else -1e300
        return tot

    k = int(math.floor((rng[1] - rng[0]) / step))
    grid = [rng[0] + i * step for i in range(k + 1)]
    best = max(grid, key=objective)
    a, b = max(rng[0], best - step), min(rng[1], best + step)
    g = (math.sqrt(5) - 1) / 2
    c, d = b - g * (b - a), a + g * (b - a)
    fc, fd = objective(c), objective(d)
    for _ in range(60):
        if fc > fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = objective(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = objective(d)
        if b - a < 1e-6:
            break
    t0 = 0.5 * (a + b)
    result = {"fitted_offset_ns": t0, "tracks_used": len(used), "rounded": False}
    if fit.get("bunch_period_ns") is not None:
        period = num(fit["bunch_period_ns"], f"{what}.start_time.fit.bunch_period_ns", positive=True)
        phase = num(fit.get("bunch_phase_ns", 0.0), f"{what}.start_time.fit.bunch_phase_ns")
        result.update(rounded=True, bunch_period_ns=period, start_time_ns=phase + period * round((t0 - phase) / period))
    else:
        result["start_time_ns"] = t0
    return result


def start_of(model, event, tracks, n_b, what):
    spec = event.get("start_time", model.start_time)
    if spec is None:
        return None, {"source": None}
    if not isinstance(spec, dict):
        raise InputError(f"{what}.start_time: an object")
    if "fit" in spec:
        res = fit_start(model, tracks, n_b, spec, what)
        if res is None:
            return None, {"source": "fit", "error": "no identified track for the offset fit"}
        return res["start_time_ns"], {"source": "fit", **res}
    t0 = num(spec.get("value_ns"), f"{what}.start_time.value_ns")
    return t0, {"source": spec.get("source"), "uncertainty_ns": spec.get("uncertainty_ns"),
                "kind": spec.get("kind", "independent"), "start_time_ns": t0}


def reconstruct_event(model, event, what):
    trs = event.get("tracks")
    if not isinstance(trs, list) or not trs:
        raise InputError(f"{what}.tracks: a non-empty list")
    tracks = [Track(model, tr, f"{what}.tracks[{i}]") for i, tr in enumerate(trs)]
    n_b, fallback, n_free = event_background(model, event, what)
    t0, start = start_of(model, event, tracks, n_b, what)
    results = []
    for tr in tracks:
        res = {"id": tr.id, "module": tr.module, "flags": ["background-fallback"] if fallback else [],
               "N_B": n_b, "track_free_modules": n_free}
        if "covariance" in tr.raw:
            res["covariance"] = tr.raw["covariance"]
        if model.mode == "angle-imaging":
            res["track_direction_sigma_rad"] = math.sqrt(tr.direction_var)
        if tr.segment is None:
            res["status"] = "out-of-acceptance"
            results.append(res)
            continue
        if t0 is None:
            res["status"] = "start-time-missing"
            results.append(res)
            continue
        log_likelihood, n_h, photons, chosen = log_likelihood_for(model, tr, t0, n_b)
        best = max(model.names, key=lambda k: log_likelihood[k] if math.isfinite(log_likelihood[k]) else -1e300)
        res.update(status="ok" if photons else "no-photons", ln_likelihood=log_likelihood,
                   delta_ln_likelihood=delta(log_likelihood, model.ref), reference_hypothesis=model.ref, best_hypothesis=best,
                   N_h=n_h, photons_in_window=len(photons), photons=photon_paths(model, tr, photons, best, t0, n_b, chosen))
        if model.mode == "time-imaging":
            res["hypothesis_angles_rad"] = {k: v[1] for k, v in tr.peaks.items()}
            if model.report_peaks:
                res["peaks"] = {k: {pid: items for pid, items in v[0].items() if items} for k, v in tr.peaks.items()}
        results.append(res)
    return {"id": event.get("id"), "start_time": start, "tracks": results}, tracks, t0, n_b


def photon_paths(model, tr, photons, best, t0, n_b, chosen):
    off = model.offsets.get(tr.module, 0.0)
    out = []
    if model.mode == "angle-imaging":
        for ph, pick in zip(photons, chosen[best]):
            out.append({"pixel": ph["pixel"], "time_ns": ph["time"], "t_rel_ns": ph["time"] - t0 - off,
                        "hypothesis": best, "most_likely_path": None if pick is None else pick[1],
                        "theta_rad": None if pick is None else pick[0]})
        return out
    peaks = tr.peaks[best][0]
    bkg_unit = 1.0 / (model.eff_sum * (model.t2 - model.t1))
    for ph in photons:
        t = ph["time"] - t0 - off
        _, top, path = signal_density(model, peaks, ph["pixel"], t, electronics_sigma_for(model, ph["amplitude"]))
        bk = n_b * model.pixels[ph["pixel"]]["eff"] * bkg_unit
        out.append({"pixel": ph["pixel"], "time_ns": ph["time"], "t_rel_ns": t, "hypothesis": best,
                    "most_likely_path": None if path is None else path["path"],
                    "path_time_ns": None if path is None else path["t_ns"], "background_more_likely": bk > top})
    return out


def run_reconstruct(model, warnings):
    events, counts = [], {}
    for ei, ev in enumerate(model.events):
        if not isinstance(ev, dict):
            raise InputError(f"events[{ei}]: an object")
        res, _, _, _ = reconstruct_event(model, ev, f"events[{ei}]")
        events.append(res)
        for t in res["tracks"]:
            counts[t["status"]] = counts.get(t["status"], 0) + 1
    return {"mode": model.mode, "events": events, "track_status_counts": counts}


# ------------------------------------------------------------------------------------------------------ check-time
def assign(model, peaks, pid, t, amp, half):
    """(residual, mean, sigma) of a photon assigned to its most likely path, or None."""
    _, top, path = signal_density(model, peaks, pid, t, electronics_sigma_for(model, amp))
    if path is None or top <= 0:
        return None
    m, s = peak_moments(model, pid, path)
    if abs(t - m) > half * s:
        return None
    return t - m, m, s


def resolved_spacing(moments):
    """Smallest spacing between resolved peaks of one pixel: peaks closer than the larger of their widths are one
    peak (their mean), since a shift cannot move a photon between them."""
    clusters = []
    for m, s in sorted(moments):
        if clusters and m - clusters[-1][1] < max(s, clusters[-1][2]):
            c = clusters[-1]
            clusters[-1] = (c[0] + [m], m, max(s, c[2]))
        else:
            clusters.append(([m], m, s))
    centres = [statistics.fmean(c[0]) for c in clusters]
    gaps = [b - a for a, b in zip(centres, centres[1:])]
    return min(gaps) if gaps else float("inf")


def group_stats(model, items, half, shift=0.0):
    """Residual mean (background subtracted), its uncertainty and counts for one (module, group)."""
    res, b_sum, rb_sum = [], 0.0, 0.0
    bkg_unit = 1.0 / (model.eff_sum * (model.t2 - model.t1))
    spacing = float("inf")
    widths = []
    for tr, n_b, t0, pixels in items:
        peaks = tr.peaks[tr.identified][0]
        off = model.offsets.get(tr.module, 0.0)
        for ph in tr.hits:
            if ph["pixel"] not in pixels:
                continue
            t = ph["time"] - t0 - off + shift
            if not model.t1 <= t <= model.t2:
                continue
            got = assign(model, peaks, ph["pixel"], t, ph["amplitude"], half)
            if got is not None:
                res.append(got[0])
        for pid in pixels:
            moments = []
            for pk in peaks.get(pid, []):
                m, s = peak_moments(model, pid, pk)
                widths.append(s)
                moments.append((m, s))
                lo, hi = max(model.t1, m - half * s), min(model.t2, m + half * s)
                if hi > lo:
                    nb = n_b * model.pixels[pid]["eff"] * bkg_unit * (hi - lo)
                    b_sum += nb
                    rb_sum += nb * (0.5 * (lo + hi) - m)
            spacing = min(spacing, resolved_spacing(moments))
    n = len(res)
    eff_n = n - b_sum
    out = {"photons": n, "expected_background": b_sum, "smallest_peak_spacing_ns": None if spacing == float("inf") else spacing,
           "median_peak_width_ns": median(widths)}
    if n < 2 or eff_n <= 0:
        out.update(mean=None, s=None)
        return out
    mean = (sum(res) - rb_sum) / eff_n
    s = statistics.stdev(res) * math.sqrt(n) / eff_n
    out.update(mean=mean, s=s)
    return out


def run_check_time(model, warnings):
    what = "check_time"
    cfg = model.doc.get(what)
    if not isinstance(cfg, dict):
        raise InputError(f"{what}: the block is required")
    if model.mode != "time-imaging":
        raise InputError(f"{what}: the time-residual check needs mode time-imaging")
    groups = required(cfg, "pixel_groups", what)
    if not isinstance(groups, dict) or not groups:
        raise InputError(f"{what}.pixel_groups: an object of pixel lists")
    seen = {}
    for g, ids in groups.items():
        if not isinstance(ids, list) or not ids:
            raise InputError(f"{what}.pixel_groups.{g}: a non-empty list")
        for pid in ids:
            pid = str(pid)
            if pid not in model.pixels:
                raise InputError(f"{what}.pixel_groups.{g}: unknown pixel {pid}")
            if pid in seen:
                raise InputError(f"{what}.pixel_groups: pixel {pid} in two groups")
            seen[pid] = g
    half = num(required(cfg, "assignment_half_window_widths", what), f"{what}.assignment_half_window_widths", positive=True)
    tol = num(required(cfg, "tolerance_ns", what), f"{what}.tolerance_ns", positive=True)
    z = num(required(cfg, "z", what), f"{what}.z", nonneg=True)
    min_count = positive_int(required(cfg, "min_count", what), f"{what}.min_count")
    ctrl = required(cfg, "control_group", what)
    if not isinstance(ctrl, dict) or str(ctrl.get("group")) not in groups:
        raise InputError(f"{what}.control_group: {{module, group}} naming a pixel group")
    ctrl_key = (str(ctrl.get("module", "0")), str(ctrl["group"]))
    k = num(required(cfg, "control_k", what), f"{what}.control_k", positive=True)
    rbf = num(required(cfg, "read_back_fraction", what), f"{what}.read_back_fraction", positive=True)
    zero = required(cfg, "zero_bias_expectation_ns", what)
    share_min = num(required(cfg, "pixel_share_min", what), f"{what}.pixel_share_min", nonneg=True)
    start_kinds = set()
    items = {}
    modules = set()
    for ei, ev in enumerate(model.events):
        w = f"events[{ei}]"
        spec = ev.get("start_time", model.start_time) if isinstance(ev, dict) else None
        if not isinstance(spec, dict) or "fit" in spec or spec.get("value_ns") is None:
            raise InputError(f"{w}: check-time needs a start time not fitted to the checked tracks' photons "
                             "(value_ns with kind independent or fitted-disjoint-half)")
        kind = spec.get("kind", "independent")
        if kind not in ("independent", "fitted-disjoint-half"):
            raise InputError(f"{w}.start_time.kind: 'independent' or 'fitted-disjoint-half'")
        start_kinds.add(kind)
        _, tracks, t0, n_b = reconstruct_event(model, ev, w)
        for tr in tracks:
            if tr.segment is None:
                continue
            if tr.identified is None:
                raise InputError(f"{tr.what}: check-time needs identified_as (identified without this likelihood)")
            peaks_for(model, tr)
            modules.add(tr.module)
            for g, ids in groups.items():
                items.setdefault((tr.module, g), []).append((tr, n_b, t0, {str(x) for x in ids}))
    rows, failed, above = [], [], []
    for key in sorted(items):
        st = group_stats(model, items[key], half)
        mu0 = zero.get(key[1]) if isinstance(zero, dict) else zero
        if mu0 is None:
            raise InputError(f"{what}.zero_bias_expectation_ns: no value for group {key[1]}")
        mu0 = num(mu0, f"{what}.zero_bias_expectation_ns")
        row = {"module": key[0], "group": key[1], "pixels": len(groups[key[1]]), **st, "zero_bias_expectation_ns": mu0}
        if st["photons"] < min_count or st["mean"] is None:
            row["group_status"] = "below-count"
        else:
            bound = tol + z * st["s"]
            row.update(bias_ns=st["mean"] - mu0, widened_tolerance_ns=bound,
                       group_status="passed" if abs(st["mean"] - mu0) <= bound else "failed")
            above.append(key)
            if row["group_status"] == "failed":
                failed.append(key)
        rows.append(row)
    control = {"module": ctrl_key[0], "group": ctrl_key[1], "shift_ns": k * tol}
    valid = False
    if ctrl_key not in above:
        control["reason"] = "the control group is not above the count"
    else:
        base = next(r for r in rows if (r["module"], r["group"]) == ctrl_key)
        shift = k * tol
        widened = tol + z * base["s"]
        cond_read = shift * rbf >= widened + 3 * base["s"]
        spacing = base["smallest_peak_spacing_ns"]
        cond_spacing = spacing is None or shift < spacing / 2
        control.update(read_back_condition=cond_read, spacing_condition=cond_spacing, widened_tolerance_ns=widened)
        if not (cond_read and cond_spacing):
            control["reason"] = "no valid k: " + ("read-back shift within the widened tolerance plus 3 s"
                                                   if not cond_read else "shift not below half the peak spacing")
        else:
            valid = True
            shifted = group_stats(model, items[ctrl_key], half, shift=shift)
            mu0 = base["zero_bias_expectation_ns"]
            if shifted["mean"] is None:
                detected = True
                control["read_back_ns"] = None
            else:
                bound = tol + z * shifted["s"]
                detected = abs(shifted["mean"] - mu0) > bound
                control.update(read_back_ns=shifted["mean"] - base["mean"],
                               read_back_fraction_measured=(shifted["mean"] - base["mean"]) / shift)
            control["control_failed_as_required"] = detected
    all_pixels = len(model.pixels) * max(1, len(modules))
    covered = sum(len(groups[g]) for _, g in above)
    share = covered / all_pixels
    widths = [r["median_peak_width_ns"] for r in rows if r.get("median_peak_width_ns") is not None]
    s_exp = median(widths) / math.sqrt(min_count) if widths else None
    if failed or (valid and not control.get("control_failed_as_required", True)):
        state = "failed"
        why = "a group failed its closure" if failed else "the negative control passed"
    elif s_exp is not None and s_exp > tol / 3:
        state, why = "inconclusive", "min_count gives an expected s above a third of the tolerance"
    elif not valid:
        state, why = "inconclusive", control["reason"]
    elif share < share_min:
        state, why = "inconclusive", "the groups above the count cover less than pixel_share_min of the pixels"
    else:
        state, why = "passed", "every group above the count passed and the control failed"
    classes = ["group"]
    if model.offsets_kind == "independent":
        classes.insert(0, "module")
    if start_kinds == {"independent"}:
        classes.insert(0, "common")
    return {"check_status": state, "reason": why, "bias_classes": classes, "pixel_share": share,
            "expected_s_at_min_count_ns": s_exp, "min_count_rule_met": None if s_exp is None else s_exp <= tol / 3,
            "fixed_in_advance": {"pixel_groups": groups, "assignment_half_window_widths": half, "tolerance_ns": tol,
                                 "z": z, "min_count": min_count, "control_group": ctrl, "control_k": k,
                                 "read_back_fraction": rbf, "zero_bias_expectation_ns": zero,
                                 "pixel_share_min": share_min},
            "groups": rows, "control": control}


# ------------------------------------------------------------------------------------------------------------ main
RUNNERS = {"reconstruct": run_reconstruct, "check-time": run_check_time}


def build_parser():
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("reconstruct", "per-track likelihoods, start-time fit and per-photon paths"),
                       ("check-time", "time-residual closure per pixel group and its negative control")):
        sp = sub.add_parser(name, help=text)
        sp.add_argument("--input", required=True, type=Path, help="cherenkov-time-imaging-input/1 JSON file")
        sp.add_argument("--out", type=Path, help="also write the JSON report here")
        sp.add_argument("--status", choices=ARTIFACT_LABELS, default=None,
                        help="artifact label added to the input's labels (default unvalidated)")
    return parser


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

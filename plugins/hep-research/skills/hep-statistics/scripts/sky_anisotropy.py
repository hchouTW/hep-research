#!/usr/bin/env python3
"""Full-sky anisotropy on a HEALPix exposure map: the exposure-map format, the joint multipole fit with exposure
correction (partial-sky multipole coupling), the inverse-exposure full-sky dipole, the toy-calibrated isotropic null of
the dipole amplitude, and the angular correlation function (hep-statistics DOM-1).

Purpose: the full-sky part of the anisotropy design in <plugin root>/skills/hep-measurement/references/
cosmic-ray-measurements.md, "Anisotropy" (the right-ascension analysis stays in hep-measurement's anisotropy.py). The
exposure map is an input (hep-measurement or hep-detector provides it); this tool assembles the model and converts
the data, and its toys run in core/stats/toy_ensemble.py (the model is a model-spec/1 opaque model whose generator
draws the isotropic sky on the map, core/stats/model_spec.py).

Exposure-map format sky-exposure-map/1 (a JSON object; the data-format import of hep-statistics DOM-7):
  format "sky-exposure-map/1"; nside (a power of 2, 1 to MAX_NSIDE); ordering "ring" (HEALPix RING numbering,
  Gorski et al. 2005, ApJ 622, 759; "nested" is rejected); frame (a non-empty name of the coordinate frame, for
  example "equatorial" or "galactic"; events must be given in the same frame); exposure: 12 nside^2 finite values
  >= 0, the relative directional exposure of each pixel (any common scale; a pixel with 0 is outside the field of
  view), at least one > 0; optional provenance, description, exposure_unit (strings).
  Pixel p has centre (theta, phi) from pix2ang_ring, colatitude theta = 90 deg - latitude and longitude phi (for the
  equatorial frame: declination and right ascension); every pixel covers 4 pi / (12 nside^2) sr. The exposure is
  constant over a pixel (the model of this tool and of its toys).

Subcommands (each is an operation of contracts/tool_contracts/sky_anisotropy.json):
  map          validates an exposure map and describes it (sky fraction, uniformity, pixel area); with
               --ground-latitude-deg and --max-zenith-deg writes the declination-only exposure of an Earth-fixed
               detector with full duty cycle (Sommers 2001, Astropart. Phys. 14, 271; arXiv:astro-ph/0004016 pp. 6-7; a planning model) at
               --nside, with --out.
  multipole    the events (CSV, longitude and latitude columns in degrees) are binned into the map's pixels and the
               intensity Phi(u) = sum_{l <= lmax} a_lm Y_lm(u) (real orthonormal harmonics) is fitted jointly with
               the exposure: expected counts mu_p proportional to omega_p Omega Phi(u_p). --method joint (default):
               the linear least-squares fit with isotropic-null weights (Billoir and Deligny 2008, JCAP 02, 009):
               a = K^-1 b, b_lm = sum_p n_p Y_lm(u_p), K = sum_p omega_p Omega Y_lm Y_l'm' (the exposure-coupling
               matrix: under partial coverage the coefficients are not independent, so all a_lm up to the declared
               --lmax are fitted together). --lmax has no default (fix it before looking); the dipole is conditional
               on it, and the fit is repeated at lmax - 1 (if >= 1) and lmax + 1: the shifts of the dipole vector and
               their chi2 (Gaussian limit, covariance difference of the nested fits) are reported; lmax-sensitivity
               judges the refit at lmax + 1 only (a shift at lmax - 1 says that l = lmax is needed); with --toys that chi2 is calibrated with the same isotropic toys (p_toys, the
               p checked), otherwise its p is valid only in the Gaussian limit. gaussian-limit warns when
               sigma(a_00) / a_00 of the joint fit is above 0.03 [Proposal] (the contract threshold; the dipole is a
               ratio to a_00). --method inverse-exposure: Sommers' estimator d = 3 sum (u/omega) / sum (1/omega),
               which ignores multipole coupling and is valid only with exposure in every pixel (multipole-coupling:
               failed otherwise). Dipole d = sqrt(3) (a_11, a_1-1, a_10) / a_00 (Cartesian x, y, z of the frame),
               its amplitude and direction; Gaussian-limit covariances of a (at isotropy: (a_00 / sqrt(4 pi)) K^-1;
               at the fitted intensity: K^-1 C K^-1 with C = sum_p mu_p Y Y') and of d (delta method).
               Isotropy test of the dipole amplitude: with --toys N --seed S the null distribution is calibrated with
               N isotropic skies on the same map with the observed number of events (multinomial pixel counts, the
               plug-in ensemble at a_lm = 0 for l >= 1, toy_seed(S, i)), p = (k + 1) / (N + 1) with k the toys whose
               amplitude is at least the observed one (and the exact binomial interval of k / N). The analytic
               reference (|d|^2 N / 3 ~ chi2(3), the 3D Rayleigh law of a uniform full sky) is used only for a uniform
               full-sky exposure and at least ASYMPTOTIC_EVENTS events (analytic-null); otherwise the analytic form is
               never reported and toys are required (without them: incomplete, exit 3).
  correlation  angular two-point correlation of the events: pair counts within each of the declared --scales-deg
               (cumulative, separation <= psi), compared with isotropic skies drawn on the map (continuous
               directions: uniform on the sphere, kept with probability omega_p / max omega; the pixel of each
               direction from ang2pix_ring) with the observed number of events: per scale the toy mean, the local p
               (k + 1) / (N + 1) of an excess, and the global p of the smallest local p over the declared scales
               calibrated with the same toys (the scan over scales is a trials factor). --toys and --seed required.

Input: --exposure-map FILE (sky-exposure-map/1); --events FILE (CSV with a header; --lon-column, default ra_deg;
--lat-column, default dec_deg; degrees, latitude in [-90, 90]). An event in a pixel without exposure is rejected (it
cannot occur under the model). Caps (rejected above, not overridable): nside <= MAX_NSIDE, lmax <= MAX_LMAX, toys <=
MAX_TOYS (partition beyond), correlation events <= MAX_PAIR_EVENTS, scales <= MAX_SCALES.
Output JSON: status, label, operation, frame, settings, and per operation the result; multipole: n_events,
coefficients [{l, m, value}], dipole {vector, amplitude, ra_deg / dec_deg (longitude, latitude of the direction),
covariance_isotropic, covariance_fitted, sigma_component_rms_isotropic (sqrt(tr C / 3), the rms of the component sds,
not the sd of the amplitude)}, coupling {condition_number, sky_fraction,
dipole_error_growth (per lmax 1 ... L: the dipole error relative to lmax 1; dipole-error-growth warns)}, lmax_sensitivity (per refit: shift,
chi2_shift, p_gaussian_limit valid only in the Gaussian limit, and with --toys p_toys from the same toys),
null {p_value, method, n_toys, k_exceed, interval}, upper_limit (not computed: see the command
reference); with --upper-limit-cl CL (method joint) also amplitude_upper_limit {upper_limit, neyman_limit,
expected_limit, power_constrained, median_isotropic_amplitude, direction_search}: the Neyman upper limit on |d| with
the dipole direction a nuisance (supremum over directions), power-constrained at the expected limit, from the
isotropic-null Gaussian-limit covariance of d (core/stats/intervals.py norm_upper_limit); assumption_ledger, warnings.
Applicability conditions are declared in the tool contract (through
core/stats/applicability_table.json); --applicability FILE gives overrides and declarations
(skills/hep-statistics/references/applicability.md).
Importable (sky utilities for other tools): read_exposure_map, check_nside, npix_of, pix2ang_ring, ang2pix_ring,
pixel_vectors, real_ylm, bin_events, multipole_fit, dipole_from_coefficients, sky_model, isotropic_counts,
isotropic_directions, pair_counts.
Usage:
  python3 sky_anisotropy.py map --exposure-map map.json
  python3 sky_anisotropy.py multipole --exposure-map map.json --events events.csv --lmax 2 --toys 2000 --seed 1
  python3 sky_anisotropy.py correlation --exposure-map map.json --events events.csv --scales-deg 5 10 20 \\
      --toys 500 --seed 2
Exit codes: 0 ok; 1 failed (multipole-coupling: the inverse-exposure estimator on a partial sky; the exposure-coupling
matrix singular; ensemble-consistency); 2 rejected input; 3 incomplete (the isotropy p-value needs toys, NumPy is
missing, or the applicability declaration is missing).
Requires NumPy (not needed for --help).
"""
from __future__ import annotations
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
import csv
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing core leaves no __pycache__
_PLUGIN_ROOT = str(Path(__file__).resolve().parents[3])

ENTRY = "skills/hep-statistics/scripts/sky_anisotropy.py"   # key of the declarations in the applicability table
LABEL = "[General method]"
FORMAT = "sky-exposure-map/1"
OPERATIONS = ("map", "multipole", "correlation")
MAX_NSIDE = 64             # 49152 pixels: validated runtime of the dense harmonic tables
MAX_LMAX = 6               # (lmax + 2)^2 = 64 harmonics in the lmax + 1 refit
MAX_TOYS = 100000          # toys per run (partitioning cap)
MAX_PAIR_EVENTS = 20000    # correlation: pair counting is O(N^2)
MAX_SCALES = 50
MAX_EVENTS = 10_000_000
ASYMPTOTIC_EVENTS = 100    # [Proposal] analytic-null: events needed for the chi2(3) law on a uniform full sky
UNIFORM_RTOL = 1e-9        # an exposure map is uniform when max / min - 1 <= UNIFORM_RTOL
DEFAULT_LON, DEFAULT_LAT = "ra_deg", "dec_deg"


class SkyError(ValueError):
    """Unusable input (rejected, exit 2)."""


class NumpyMissing(RuntimeError):
    """NumPy is not installed (incomplete, exit 3)."""


def _np():
    try:
        import numpy
    except ImportError as exc:  # pragma: no cover - exercised by the missing-dependency test
        raise NumpyMissing("sky_anisotropy.py needs NumPy (pip install numpy); --help works without it") from exc
    return numpy


def _core():
    if _PLUGIN_ROOT not in sys.path:
        sys.path.insert(0, _PLUGIN_ROOT)
    from core.stats import applicability, model_spec, toy_ensemble
    return applicability, model_spec, toy_ensemble


# ------------------------------------------------------------------------------------------------ HEALPix (RING)
def check_nside(nside) -> int:
    if isinstance(nside, bool) or not isinstance(nside, int) or nside < 1 or nside & (nside - 1):
        raise SkyError(f"nside must be a power of 2 (1, 2, 4, ...), got {nside!r}")
    if nside > MAX_NSIDE:
        raise SkyError(f"nside {nside} is above the cap {MAX_NSIDE} (not overridable)")
    return nside


def npix_of(nside: int) -> int:
    return 12 * nside * nside


def pix2ang_ring(nside: int, ipix):
    """(theta, phi) in radians of the centres of RING pixels ipix (array-like of ints), Gorski et al. 2005."""
    np = _np()
    nside = check_nside(nside)
    p = np.asarray(ipix, dtype=np.int64)
    npix, ncap = npix_of(nside), 2 * nside * (nside - 1)
    if p.size and (p.min() < 0 or p.max() >= npix):
        raise SkyError(f"pixel index outside [0, {npix})")
    z = np.empty(p.shape, dtype=float)
    phi = np.empty(p.shape, dtype=float)
    north = p < ncap
    south = p >= npix - ncap
    eq = ~(north | south)
    if north.any():
        q = p[north]
        iring = (1 + np.floor(np.sqrt(1 + 2 * q + 0.5)).astype(np.int64)) // 2
        iring = _fix_ring(iring, q, lambda r: 2 * r * (r - 1))
        iphi = q + 1 - 2 * iring * (iring - 1)
        z[north] = 1.0 - iring.astype(float) ** 2 / (3.0 * nside * nside)
        phi[north] = (iphi - 0.5) * math.pi / (2.0 * iring)
    if eq.any():
        q = p[eq] - ncap
        iring = q // (4 * nside) + nside
        iphi = q % (4 * nside) + 1
        fodd = np.where((iring + nside) % 2 == 1, 1.0, 0.5)
        z[eq] = (2 * nside - iring) * 2.0 / (3.0 * nside)
        phi[eq] = (iphi - fodd) * math.pi / (2.0 * nside)
    if south.any():
        q = npix - p[south]
        iring = (1 + np.floor(np.sqrt(2 * q - 1 + 0.5)).astype(np.int64)) // 2
        iring = _fix_ring(iring, q - 1, lambda r: 2 * r * (r - 1))
        iphi = 4 * iring + 1 - (q - 2 * iring * (iring - 1))
        z[south] = -1.0 + iring.astype(float) ** 2 / (3.0 * nside * nside)
        phi[south] = (iphi - 0.5) * math.pi / (2.0 * iring)
    return np.arccos(np.clip(z, -1.0, 1.0)), phi


def _fix_ring(iring, q, first):
    """Integer correction of a floating-point ring estimate: the ring r of index q satisfies first(r) <= q <
    first(r + 1)."""
    np = _np()
    iring = np.maximum(iring, 1)
    iring = np.where(first(iring) > q, iring - 1, iring)
    iring = np.where(first(iring + 1) <= q, iring + 1, iring)
    return iring


def ang2pix_ring(nside: int, theta, phi):
    """RING pixel indices of directions (theta colatitude, phi longitude, radians; array-like), Gorski et al. 2005."""
    np = _np()
    nside = check_nside(nside)
    th = np.asarray(theta, dtype=float)
    ph = np.asarray(phi, dtype=float)
    if th.shape != ph.shape:
        raise SkyError("theta and phi need the same shape")
    if th.size and (not np.isfinite(th).all() or not np.isfinite(ph).all() or th.min() < 0 or th.max() > math.pi):
        raise SkyError("theta must be finite and in [0, pi], phi finite")
    z = np.cos(th)
    za = np.abs(z)
    tt = np.mod(ph * (2.0 / math.pi), 4.0)
    tt = np.where(tt >= 4.0, 0.0, tt)
    npix, ncap, nl4 = npix_of(nside), 2 * nside * (nside - 1), 4 * nside
    out = np.empty(th.shape, dtype=np.int64)
    eq = za <= 2.0 / 3.0
    if eq.any():
        t1 = nside * (0.5 + tt[eq])
        t2 = nside * z[eq] * 0.75
        jp = np.floor(t1 - t2).astype(np.int64)
        jm = np.floor(t1 + t2).astype(np.int64)
        ir = nside + 1 + jp - jm
        kshift = 1 - (ir & 1)
        ip = ((jp + jm - nside + kshift + 1 + 2 * nl4) // 2) % nl4
        out[eq] = ncap + (ir - 1) * nl4 + ip
    cap = ~eq
    if cap.any():
        tc = tt[cap]
        tp = tc - np.floor(tc)
        ring_scale = nside * np.sqrt(3.0 * (1.0 - za[cap]))
        jp = np.floor(tp * ring_scale).astype(np.int64)
        jm = np.floor((1.0 - tp) * ring_scale).astype(np.int64)
        ir = jp + jm + 1
        ip = np.floor(tc * ir).astype(np.int64)
        ip = np.where(ip >= 4 * ir, ip - 4 * ir, ip)
        north = z[cap] > 0
        out[cap] = np.where(north, 2 * ir * (ir - 1) + ip, npix - 2 * ir * (ir + 1) + ip)
    return out


def pixel_vectors(nside: int):
    """Unit vectors (npix, 3) of the RING pixel centres and their (theta, phi)."""
    np = _np()
    th, ph = pix2ang_ring(nside, np.arange(npix_of(nside)))
    st = np.sin(th)
    return np.stack([st * np.cos(ph), st * np.sin(ph), np.cos(th)], axis=1), th, ph


# ------------------------------------------------------------------------------------------ spherical harmonics
def harmonic_index(lmax: int) -> list[tuple[int, int]]:
    """(l, m) of the real harmonics up to lmax, in the order l = 0, 1, ..., m = -l..l (index l^2 + l + m)."""
    return [(ell, m) for ell in range(lmax + 1) for m in range(-ell, ell + 1)]


def real_ylm(lmax: int, theta, phi):
    """Real orthonormal spherical harmonics, shape (len(theta), (lmax + 1)^2), columns in harmonic_index order:
    Y_l0 = N_l0 P_l(cos theta); Y_lm = sqrt(2) N_lm P_l^m(cos theta) cos(m phi) and Y_l,-m = sqrt(2) N_lm
    P_l^m sin(m phi) for m > 0, with N_lm = sqrt((2l + 1) / (4 pi) (l - m)! / (l + m)!) and P_l^m without the
    Condon-Shortley phase, so Y_11, Y_1-1, Y_10 = sqrt(3 / (4 pi)) (x, y, z)."""
    np = _np()
    x = np.cos(np.asarray(theta, dtype=float))
    ph = np.asarray(phi, dtype=float)
    s = np.sqrt(np.clip(1.0 - x * x, 0.0, None))
    n = x.shape[0]
    out = np.empty((n, (lmax + 1) ** 2))
    pmm = np.ones(n)
    for m in range(lmax + 1):
        if m > 0:
            pmm = pmm * (2 * m - 1) * s          # P_m^m = (2m - 1)!! s^m (no Condon-Shortley phase)
        plm2, plm1 = None, pmm
        for ell in range(m, lmax + 1):
            if ell == m:
                plm = pmm
            elif ell == m + 1:
                plm = x * (2 * m + 1) * pmm
            else:
                plm = ((2 * ell - 1) * x * plm1 - (ell + m - 1) * plm2) / (ell - m)
            if ell > m:
                plm2, plm1 = plm1, plm
            norm = math.sqrt((2 * ell + 1) / (4.0 * math.pi) * math.exp(math.lgamma(ell - m + 1) - math.lgamma(ell + m + 1)))
            if m == 0:
                out[:, ell * ell + ell] = norm * plm
            else:
                out[:, ell * ell + ell + m] = math.sqrt(2.0) * norm * plm * np.cos(m * ph)
                out[:, ell * ell + ell - m] = math.sqrt(2.0) * norm * plm * np.sin(m * ph)
    return out


# ------------------------------------------------------------------------------------------------- exposure map
class ExposureMap:
    """A validated sky-exposure-map/1 document."""

    def __init__(self, nside: int, exposure, frame: str, doc: dict | None = None) -> None:
        np = _np()
        self.nside = check_nside(nside)
        self.npix = npix_of(nside)
        self.exposure = np.asarray(exposure, dtype=float)
        self.frame = frame
        self.doc = doc or {}
        self.omega = 4.0 * math.pi / self.npix
        self._vec = None

    @property
    def vectors(self):
        if self._vec is None:
            self._vec = pixel_vectors(self.nside)
        return self._vec

    def describe(self) -> dict:
        np = _np()
        e = self.exposure
        exposed = e > 0
        lo, hi = float(e[exposed].min()), float(e.max())
        return {"format": FORMAT, "nside": self.nside, "npix": self.npix, "ordering": "ring", "frame": self.frame,
                "pixel_area_sr": self.omega, "sky_fraction": float(exposed.mean()),
                "exposed_pixels": int(exposed.sum()), "exposure_min_exposed": lo, "exposure_max": hi,
                "uniform_full_sky": bool(exposed.all() and hi / lo - 1.0 <= UNIFORM_RTOL),
                "exposure_mean_over_max": float(np.mean(e) / hi)}

    @property
    def uniform_full_sky(self) -> bool:
        return self.describe()["uniform_full_sky"]


def read_exposure_map(doc) -> ExposureMap:
    """Validate a sky-exposure-map/1 document (a dict, module docstring) and return it as an ExposureMap."""
    np = _np()
    if not isinstance(doc, dict):
        raise SkyError("the exposure map must be a JSON object")
    if doc.get("format") != FORMAT:
        raise SkyError(f"the exposure map needs \"format\": \"{FORMAT}\", got {doc.get('format')!r}")
    known = {"format", "nside", "ordering", "frame", "exposure", "provenance", "description", "exposure_unit"}
    extra = sorted(set(doc) - known)
    if extra:
        raise SkyError(f"unknown exposure-map keys: {', '.join(extra)}")
    nside = check_nside(doc.get("nside"))
    if doc.get("ordering") != "ring":
        raise SkyError(f"ordering must be \"ring\" (HEALPix RING numbering), got {doc.get('ordering')!r}")
    frame = doc.get("frame")
    if not isinstance(frame, str) or not frame.strip():
        raise SkyError("frame must be a non-empty string naming the coordinate frame (for example \"equatorial\")")
    for k in ("provenance", "description", "exposure_unit"):
        if k in doc and not isinstance(doc[k], str):
            raise SkyError(f"{k} must be a string")
    e = doc.get("exposure")
    if not isinstance(e, list) or len(e) != npix_of(nside):
        raise SkyError(f"exposure must be a list of 12 nside^2 = {npix_of(nside)} values")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in e):
        raise SkyError("exposure values must be numbers")
    arr = np.asarray(e, dtype=float)
    if not np.isfinite(arr).all() or (arr < 0).any():
        raise SkyError("exposure values must be finite and >= 0")
    if not (arr > 0).any():
        raise SkyError("the exposure map has no exposed pixel")
    return ExposureMap(nside, arr, frame.strip(), doc)


def sommers_ground_exposure(nside: int, latitude_deg: float, max_zenith_deg: float, frame: str = "equatorial") -> dict:
    """Relative exposure of an Earth-fixed detector at latitude a0 with full efficiency up to zenith angle theta_m and
    a uniform duty cycle in sidereal time (Sommers 2001, arXiv:astro-ph/0004016 pp. 6-7): omega(delta) = cos a0 cos delta sin alpha_m + alpha_m
    sin a0 sin delta, alpha_m = 0 if xi > 1, pi if xi < -1, else arccos(xi), xi = (cos theta_m - sin a0 sin delta) /
    (cos a0 cos delta). Evaluated at the pixel centres; a planning model, not a measured exposure."""
    np = _np()
    for v, name, lo, hi in ((latitude_deg, "latitude", -90.0, 90.0), (max_zenith_deg, "max zenith", 0.0, 90.0)):
        if not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
            raise SkyError(f"{name} must be in [{lo:g}, {hi:g}] deg")
    if max_zenith_deg <= 0:
        raise SkyError("max zenith must be > 0 deg")
    _, th, _ = pixel_vectors(check_nside(nside))
    dec = math.pi / 2 - th
    a0, tm = math.radians(latitude_deg), math.radians(max_zenith_deg)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = (math.cos(tm) - math.sin(a0) * np.sin(dec)) / (math.cos(a0) * np.cos(dec))
    am = np.where(xi > 1, 0.0, np.where(xi < -1, math.pi, np.arccos(np.clip(xi, -1, 1))))
    w = math.cos(a0) * np.cos(dec) * np.sin(am) + am * math.sin(a0) * np.sin(dec)
    w = np.where(w > 1e-12 * np.max(w), w, 0.0)
    w = w / np.max(w)
    return {"format": FORMAT, "nside": nside, "ordering": "ring", "frame": frame, "exposure": [float(x) for x in w],
            "provenance": f"Sommers 2001 planning model: latitude {latitude_deg:g} deg, max zenith "
                          f"{max_zenith_deg:g} deg, full duty cycle (sky_anisotropy.py map)"}


# ---------------------------------------------------------------------------------------------------- events
def read_events(path, lon_col: str = DEFAULT_LON, lat_col: str = DEFAULT_LAT):
    np = _np()
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise SkyError(f"cannot read events {path}: {exc}") from None
    if not rows:
        raise SkyError(f"no events in {path}")
    if len(rows) > MAX_EVENTS:
        raise SkyError(f"{len(rows)} events above the cap {MAX_EVENTS}")
    for c in (lon_col, lat_col):
        if c not in rows[0]:
            raise SkyError(f"events {path}: no column {c!r} (columns: {', '.join(rows[0])})")
    try:
        lon = np.array([float(r[lon_col]) for r in rows])
        lat = np.array([float(r[lat_col]) for r in rows])
    except (TypeError, ValueError):
        raise SkyError(f"events {path}: {lon_col} and {lat_col} must be numbers") from None
    if not (np.isfinite(lon).all() and np.isfinite(lat).all()) or (np.abs(lat) > 90).any():
        raise SkyError(f"events {path}: coordinates must be finite, latitude in [-90, 90] deg")
    return lon, lat


def event_angles(lon_deg, lat_deg):
    np = _np()
    return np.radians(90.0 - np.asarray(lat_deg, float)), np.mod(np.radians(np.asarray(lon_deg, float)), 2 * math.pi)


def bin_events(emap: ExposureMap, lon_deg, lat_deg):
    """Pixel counts (npix,) of the events; an event in a pixel without exposure is rejected."""
    np = _np()
    th, ph = event_angles(lon_deg, lat_deg)
    pix = ang2pix_ring(emap.nside, th, ph)
    bad = emap.exposure[pix] <= 0
    if bad.any():
        raise SkyError(f"{int(bad.sum())} event(s) fall in pixels without exposure (for example pixel {int(pix[bad][0])}):"
                       " they cannot occur under the exposure map (wrong frame, wrong map, or a mask to apply first)")
    return np.bincount(pix, minlength=emap.npix).astype(float)


# ------------------------------------------------------------------------------------------- multipole fits
def coupling_matrix(emap: ExposureMap, lmax: int):
    """(Y, K): harmonics at the pixel centres (npix, (lmax + 1)^2) and K = sum_p omega_p Omega Y Y^T."""
    _, th, ph = emap.vectors
    y = real_ylm(lmax, th, ph)
    k = (y * (emap.exposure * emap.omega)[:, None]).T @ y
    return y, k


def dipole_from_coefficients(a, cov=None) -> dict:
    """Dipole vector d = sqrt(3) (a_11, a_1-1, a_10) / a_00 of coefficients in harmonic_index order, amplitude and
    direction; with cov (Gaussian-limit covariance of a) the covariance of d by the delta method."""
    np = _np()
    a = np.asarray(a, float)
    if a[0] <= 0:
        raise SkyError("the fitted monopole a_00 is not positive")
    idx = [3, 1, 2]  # (1, 1) -> x, (1, -1) -> y, (1, 0) -> z
    vec = math.sqrt(3.0) * a[idx] / a[0]
    amp = float(np.linalg.norm(vec))
    out = {"vector": [float(v) for v in vec], "amplitude": amp,
           "ra_deg": float(math.degrees(math.atan2(vec[1], vec[0])) % 360.0) if amp > 0 else None,
           "dec_deg": float(math.degrees(math.asin(max(-1.0, min(1.0, vec[2] / amp))))) if amp > 0 else None}
    if cov is not None:
        jac = np.zeros((3, a.size))
        for row, j in enumerate(idx):
            jac[row, j] = math.sqrt(3.0) / a[0]
            jac[row, 0] = -vec[row] / a[0]
        out["covariance"] = (jac @ np.asarray(cov) @ jac.T).tolist()
    return out


def multipole_fit(emap: ExposureMap, counts, lmax: int) -> dict:
    """Joint linear multipole fit up to lmax (module docstring): coefficients, their Gaussian-limit covariances at
    isotropy and at the fitted intensity, the dipole, the condition number of K."""
    np = _np()
    if isinstance(lmax, bool) or not isinstance(lmax, int) or not 1 <= lmax <= MAX_LMAX + 1:
        raise SkyError(f"lmax must be an integer in [1, {MAX_LMAX}]")
    counts = np.asarray(counts, float)
    y, k = coupling_matrix(emap, lmax)
    eig = np.linalg.eigvalsh(k)
    cond = float(eig[-1] / eig[0]) if eig[0] > 0 else math.inf
    if not eig[0] > 1e-12 * eig[-1]:
        return {"singular": True, "condition_number": cond, "lmax": lmax}
    kinv = np.linalg.inv(k)
    kinv = 0.5 * (kinv + kinv.T)
    b = y.T @ counts
    a = kinv @ b
    cov_iso = (a[0] / math.sqrt(4.0 * math.pi)) * kinv
    mu = emap.exposure * emap.omega * (y @ a)
    exposed = emap.exposure > 0
    positive = bool((mu[exposed] > 0).all())
    cov_fit = kinv @ ((y * mu[:, None]).T @ y) @ kinv if positive else None
    dip = dipole_from_coefficients(a, cov_iso)
    dip_fit = dipole_from_coefficients(a, cov_fit) if cov_fit is not None else None
    return {"singular": False, "lmax": lmax, "a": a, "cov_isotropic": cov_iso, "cov_fitted": cov_fit,
            "condition_number": cond, "dipole": dip, "dipole_cov_fitted": dip_fit["covariance"] if dip_fit else None,
            "intensity_positive": positive, "n_events": float(counts.sum())}


def inverse_exposure_dipole(emap: ExposureMap, counts) -> dict:
    """Sommers' full-sky estimator d = 3 sum_p n_p u_p / omega_p / sum_p n_p / omega_p (pixels with exposure)."""
    np = _np()
    vec_u, _, _ = emap.vectors
    exposed = emap.exposure > 0
    w = np.where(exposed, np.asarray(counts, float) / np.where(exposed, emap.exposure, 1.0), 0.0)
    vec = 3.0 * (w[:, None] * vec_u).sum(axis=0) / w.sum()
    amp = float(np.linalg.norm(vec))
    return {"vector": [float(v) for v in vec], "amplitude": amp,
            "ra_deg": float(math.degrees(math.atan2(vec[1], vec[0])) % 360.0) if amp > 0 else None,
            "dec_deg": float(math.degrees(math.asin(max(-1.0, min(1.0, vec[2] / amp))))) if amp > 0 else None}


class DipoleEstimator:
    """The dipole amplitude of pixel counts for a fixed map and lmax (precomputed K^-1 Y^T): used for the data and
    every toy, so the null distribution is that of exactly the reported statistic."""

    def __init__(self, emap: ExposureMap, lmax: int, method: str = "joint") -> None:
        np = _np()
        self.method = method
        if method == "joint":
            y, k = coupling_matrix(emap, lmax)
            self.proj = np.linalg.inv(k) @ y.T          # a = proj @ counts
        else:
            vec_u, _, _ = emap.vectors
            exposed = emap.exposure > 0
            inv = np.where(exposed, 1.0 / np.where(exposed, emap.exposure, 1.0), 0.0)
            self.proj = np.vstack([inv, (vec_u * inv[:, None]).T])  # rows: sum n / omega, sum n u / omega

    def amplitude(self, counts) -> float:
        np = _np()
        v = self.proj @ np.asarray(counts, float)
        if self.method == "joint":
            if v[0] <= 0:
                return math.nan
            return float(math.sqrt(3.0) * np.linalg.norm(v[[3, 1, 2]]) / v[0])
        return float(3.0 * np.linalg.norm(v[1:]) / v[0])


def chi2_3_sf(x: float) -> float:
    """P(chi2(3) >= x) = erfc(sqrt(x / 2)) + sqrt(2 x / pi) exp(-x / 2)."""
    if x <= 0:
        return 1.0
    return math.erfc(math.sqrt(x / 2.0)) + math.sqrt(2.0 * x / math.pi) * math.exp(-x / 2.0)


# ------------------------------------------------------------------------------------------- the sky model (toys)
def sky_model(emap: ExposureMap, n_events: int, lmax: int):
    """model-spec/1 opaque model of the pixel counts: multinomial with probabilities proportional to omega_p (1 +
    sum_{l >= 1} c_lm Y_lm(u_p) sqrt(4 pi)) (c_lm = a_lm / a_00, the monopole fixed by n_events), parameters c_l_m
    for l = 1..lmax; generator kind plug-in (numpy-pcg64): toys at a parameter point with n_events events."""
    np = _np()
    _, model_spec, _ = _core()
    _, th, ph = emap.vectors
    y = real_ylm(lmax, th, ph)[:, 1:] * math.sqrt(4.0 * math.pi)
    base = emap.exposure / emap.exposure.sum()
    names = [f"c_{ell}_{m}" for ell, m in harmonic_index(lmax)[1:]]
    params = [{"name": n, "init": 0.0, "lower": -10.0, "upper": 10.0, "role": "nuisance"} for n in names]
    state = {"counts": None}

    def probabilities(theta):
        w = base * (1.0 + y @ np.asarray(theta, float))
        if (w[base > 0] <= 0).any():
            return None
        return w / w.sum()

    def nll(theta, blocks):
        prob = probabilities(theta)
        if prob is None:
            return math.inf
        c = np.asarray(blocks.get("counts", state["counts"] if state["counts"] is not None else []), float)
        if c.size == 0:
            return 0.0
        sel = c > 0
        if (prob[sel] <= 0).any():
            return math.inf
        return float(-(c[sel] * np.log(prob[sel])).sum())

    def generator(kind, theta, aux_obs):
        if kind != "plug-in":
            raise model_spec.ModelSpecError("the sky model has no nuisance constraint: only plug-in toys")
        prob = probabilities(theta)
        if prob is None:
            raise model_spec.ModelSpecError("the intensity is negative in an exposed pixel at this parameter point")
        th_gen = tuple(float(t) for t in theta)

        def generate(rng, index):
            return model_spec.Toy(rng.multinomial(int(n_events), prob).astype(float), (), th_gen)
        return generate

    binding = model_spec.Binding(nll, {}, {}, generator=generator, kinds=("plug-in",), rng="numpy-pcg64")
    doc = {"schema": model_spec.SCHEMA, "mode": "opaque", "parameters": params,
           "nll": {"family": "user-supplied", "implementation": {"kind": "opaque", "ref": "sky_anisotropy.sky_model"}},
           "generator": {"provides": True}}
    return model_spec.ModelSpec(doc, model_spec.parameters_from(params), binding, opaque=True)


def isotropic_counts(emap: ExposureMap, n_events: int, rng):
    """One isotropic sky as pixel counts (multinomial, probabilities proportional to omega_p)."""
    return rng.multinomial(int(n_events), emap.exposure / emap.exposure.sum()).astype(float)


def isotropic_directions(emap: ExposureMap, n_events: int, rng):
    """One isotropic sky as continuous directions (theta, phi): uniform on the sphere, kept with probability
    omega_p / max omega for the pixel p of each direction (ang2pix_ring), until n_events are kept."""
    np = _np()
    keep_t, keep_p, have = [], [], 0
    accept = emap.exposure / emap.exposure.max()
    rate = float(accept.mean())
    while have < n_events:
        m = int((n_events - have) / rate * 1.1) + 16
        z = rng.uniform(-1.0, 1.0, m)
        phi = rng.uniform(0.0, 2 * math.pi, m)
        theta = np.arccos(z)
        pix = ang2pix_ring(emap.nside, theta, phi)
        ok = rng.uniform(0.0, 1.0, m) < accept[pix]
        keep_t.append(theta[ok])
        keep_p.append(phi[ok])
        have += int(ok.sum())
    return np.concatenate(keep_t)[:n_events], np.concatenate(keep_p)[:n_events]


# ------------------------------------------------------------------------------------------- correlation
def pair_counts(theta, phi, scales_rad, block: int = 2048):
    """Cumulative pair counts: number of distinct pairs with separation <= each scale (sorted ascending)."""
    np = _np()
    st = np.sin(theta)
    v = np.stack([st * np.cos(phi), st * np.sin(phi), np.cos(theta)], axis=1)
    cos_s = np.cos(np.asarray(scales_rad, float))
    n = v.shape[0]
    out = np.zeros(len(cos_s), dtype=np.int64)
    for i0 in range(0, n, block):
        dots = v[i0:i0 + block] @ v.T
        rows = np.arange(i0, min(i0 + block, n))
        mask = np.arange(n)[None, :] > rows[:, None]
        d = dots[mask]
        for j, c in enumerate(cos_s):
            out[j] += int(np.count_nonzero(d >= c - 1e-12))
    return out


# ------------------------------------------------------------------------------------------- CLI helpers
class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "label": LABEL, "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def _read_json(path, what: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise SkyError(f"cannot read {what} {path}: {exc}") from None
    except json.JSONDecodeError as exc:
        raise SkyError(f"{what} {path} is not valid JSON: {exc}") from None


def _context(op: str, args):
    applicability, _, _ = _core()
    return applicability.Context(applicability.load(ENTRY, op), applicability.read_options(args.applicability, SkyError),
                                 error=SkyError)


def _toy_settings(args, required: bool):
    if args.toys is None:
        if required:
            raise SkyError("--toys N and --seed S are required")
        return None
    if isinstance(args.toys, bool) or args.toys < 1 or args.toys > MAX_TOYS:
        raise SkyError(f"--toys must be in [1, {MAX_TOYS}] (partition larger studies)")
    if args.seed is None:
        raise SkyError("--toys needs --seed so the result can be reproduced")
    return args.toys


def _clopper_pearson(k: int, n: int, cl: float = 0.95) -> list:
    """Exact binomial (Clopper-Pearson) interval of k / n: core/stats/tail_estimation.clopper_pearson (the regularized
    incomplete beta in log space, so it holds for every n <= MAX_TOYS; review of DOM-1, B1), as a list."""
    if _PLUGIN_ROOT not in sys.path:
        sys.path.insert(0, _PLUGIN_ROOT)
    from core.stats.tail_estimation import clopper_pearson
    return list(clopper_pearson(k, n, cl))


# ------------------------------------------------------------------------------------------- operations
def run_map(args) -> dict:
    ctx = _context("map", args)
    if args.ground_latitude_deg is not None or args.max_zenith_deg is not None:
        if args.ground_latitude_deg is None or args.max_zenith_deg is None or args.nside is None or not args.out:
            raise SkyError("the planning model needs --ground-latitude-deg, --max-zenith-deg, --nside and --out")
        doc = sommers_ground_exposure(args.nside, args.ground_latitude_deg, args.max_zenith_deg, args.frame)
        Path(args.out).write_text(json.dumps(doc) + "\n", encoding="utf-8")
        written = args.out
    else:
        if not args.exposure_map:
            raise SkyError("give --exposure-map FILE, or the planning-model options")
        doc = _read_json(args.exposure_map, "exposure map")
        written = None
    emap = read_exposure_map(doc)
    desc = emap.describe()
    prov = doc.get("provenance")
    ctx.check("exposure-provenance", bool(prov and prov.strip()), evidence={"provenance": prov},
              message="the map states no provenance: say whether the exposure is simulated (acceptance times live "
                      "time per direction) or data-driven, and what that method cannot see")
    out = {"status": "ok", "label": LABEL, "operation": "map", "map": desc, "written": written,
           "note": "a planning model (Sommers 2001), not a measured exposure" if written else None}
    return ctx.finish(out)


def run_multipole(args) -> dict:
    np = _np()
    _, _, te = _core()
    ctx = _context("multipole", args)
    toys = _toy_settings(args, required=False)
    if args.lmax is None:
        raise SkyError("--lmax is required (no default): declare the largest multipole before looking at the data")
    ul_cl = getattr(args, "upper_limit_cl", None)
    if ul_cl is not None:
        if args.method != "joint":
            raise SkyError("--upper-limit-cl needs --method joint (the inverse-exposure estimator has no covariance)")
        if not 0.5 <= ul_cl < 1.0:
            raise SkyError(f"--upper-limit-cl must lie in [0.5, 1), got {ul_cl} (below 0.5 the expected limit is empty)")
    if isinstance(args.lmax, bool) or not 1 <= args.lmax <= MAX_LMAX:
        raise SkyError(f"--lmax must be in [1, {MAX_LMAX}] (not overridable)")
    emap = read_exposure_map(_read_json(args.exposure_map, "exposure map"))
    lon, lat = read_events(args.events, args.lon_column, args.lat_column)
    counts = bin_events(emap, lon, lat)
    n = int(counts.sum())
    desc = emap.describe()
    out: dict = {"status": "ok", "label": LABEL, "operation": "multipole", "frame": emap.frame,
                 "settings": {"method": args.method, "lmax": args.lmax, "toys": toys, "seed": args.seed,
                              "nside": emap.nside},
                 "n_events": n, "map": {k: desc[k] for k in ("sky_fraction", "uniform_full_sky", "nside")},
                 "upper_limit": {"computed": False,
                                 "note": "no amplitude upper limit here: see the command reference (Full-sky "
                                         "anisotropy); never a symmetric Wald interval on the amplitude"}}
    full_sky = desc["sky_fraction"] >= 1.0
    shift_stat = None  # the joint fit's lmax-shift statistic (ShiftStatistic), evaluated on every toy
    if args.method == "inverse-exposure":
        item = ctx.check("multipole-coupling", full_sky, evidence={"sky_fraction": desc["sky_fraction"]})
        ctx.check("gaussian-limit", True, evidence={"method": "inverse-exposure",
                                                     "note": "no Gaussian-limit covariance or chi2 is reported"})
        if item["result"] == "fail":
            out["dipole"] = None
            return ctx.finish(out)
        out["dipole"] = inverse_exposure_dipole(emap, counts)
        out["dipole"]["note"] = ("Sommers' inverse-exposure estimator: independent coefficients, valid with exposure "
                                 "in every pixel; no covariance reported (use --method joint)")
    else:
        ctx.check("multipole-coupling", True, evidence={"sky_fraction": desc["sky_fraction"], "method": "joint",
                                                        "lmax": args.lmax})
        fit = multipole_fit(emap, counts, args.lmax)
        if fit["singular"]:
            ctx.check("coupling-matrix-regular", False, evidence={"condition_number": fit["condition_number"]})
            out["coupling"] = {"condition_number": fit["condition_number"], "sky_fraction": desc["sky_fraction"]}
            return ctx.finish(out)
        ctx.check("coupling-matrix-regular", True)
        ctx.check("coupling-conditioning", fit["condition_number"], evidence={"condition_number": fit["condition_number"]})
        growth = dipole_error_growth(emap, args.lmax)
        largest = growth[-1]["largest_ratio"]
        ctx.check("dipole-error-growth", largest, evidence={"largest_ratio": largest, "lmax": args.lmax},
                  message=f"at lmax = {args.lmax} the dipole error along its worst direction is {largest:.3g} times that "
                          "of a fit at lmax = 1 on this map: the coverage determines the dipole poorly at this lmax "
                          "(coupling.dipole_error_growth gives the ratio at each lmax)")
        ctx.check("intensity-positive", fit["intensity_positive"],
                  message="the fitted intensity is negative in an exposed pixel: the fitted-intensity covariance is "
                          "not computed (only the isotropic one); the truncation at lmax may not describe the sky")
        rel_sd = math.sqrt(float(fit["cov_isotropic"][0, 0])) / float(fit["a"][0]) if fit["a"][0] > 0 else math.inf
        ctx.check("gaussian-limit", rel_sd, evidence={"monopole_relative_sd": rel_sd, "n_events": n},
                  message=f"sigma(a_00) / a_00 = {rel_sd:.3g}: the dipole is a ratio to a_00, so its Gaussian-limit "
                          "covariances (and the chi2 p of lmax_sensitivity without toys) are not reliable here; use "
                          "the toy-calibrated p-values")
        out["coefficients"] = [{"l": ell, "m": m, "value": float(v)}
                               for (ell, m), v in zip(harmonic_index(args.lmax), fit["a"])]
        dip = fit["dipole"]
        sig_rms = math.sqrt(float(np.trace(np.asarray(dip["covariance"]))) / 3.0)  # not the sd of the amplitude
        out["dipole"] = {"vector": dip["vector"], "amplitude": dip["amplitude"], "ra_deg": dip["ra_deg"],
                         "dec_deg": dip["dec_deg"], "covariance_isotropic": dip["covariance"],
                         "covariance_fitted": fit["dipole_cov_fitted"], "sigma_component_rms_isotropic": sig_rms,
                         "conditional_on_lmax": args.lmax,
                         "note": f"joint fit of all a_lm with l <= {args.lmax} with the exposure; the dipole is "
                                 f"conditional on lmax = {args.lmax} (lmax_sensitivity); covariances are Gaussian-limit "
                                 "(gaussian-limit); sigma_component_rms_isotropic = sqrt(tr C / 3) is the rms of the "
                                 "three component sds at isotropy, not the sd of the amplitude"}
        out["coupling"] = {"condition_number": fit["condition_number"], "sky_fraction": desc["sky_fraction"],
                           "dipole_error_growth": growth}
        out["lmax_sensitivity"] = _lmax_sensitivity(emap, counts, args.lmax, fit)
        shift_stat = ShiftStatistic(emap, args.lmax)
    # isotropy test of the dipole amplitude
    amp_obs = out["dipole"]["amplitude"]
    analytic_ok = desc["uniform_full_sky"] and n >= ASYMPTOTIC_EVENTS
    null: dict = {"statistic": "dipole amplitude", "observed": amp_obs}
    if analytic_ok:
        x = n * amp_obs ** 2 / 3.0
        null.update(p_analytic=chi2_3_sf(x), analytic="|d|^2 N / 3 ~ chi2(3) (uniform full sky)")
    if toys:
        est = DipoleEstimator(emap, args.lmax, "joint" if args.method == "joint" else "inverse-exposure")
        model = sky_model(emap, n, 1)
        spec = te.EnsembleSpec(kind="plug-in", seed=args.seed, n_toys=toys)
        joint = args.method == "joint"

        def evaluate(toy, i):  # the amplitude, and for the joint fit the lmax-shift chi2 of the same toy
            return est.amplitude(toy.main), (shift_stat.chi2(toy.main) if joint else None)
        res = te.run_model(spec, model, [0.0, 0.0, 0.0], evaluate)
        ok_rows = [v for _, o, v in res["rows"] if o == "ok" and v is not None]
        vals = [v[0] for v in ok_rows if v[0] is not None and math.isfinite(v[0])]
        failed = toys - len(vals)
        if joint:
            _calibrate_shifts(out["lmax_sensitivity"], shift_stat, counts, ok_rows, toys)
        k = sum(1 for v in vals if v >= amp_obs)
        null.update(method="isotropic toys on the exposure map (multinomial pixel counts, observed N; plug-in "
                           "ensemble)", n_toys=toys, n_failed=failed, k_exceed=k,
                    p_value=(k + failed + 1) / (toys + 1), fraction_exceed=k / toys,
                    interval_fraction_exceed=_clopper_pearson(k, toys),
                    p_note="p = (k + F + 1) / (N + 1): a failed toy counts as exceeding (conservative)")
        ctx.items.extend(dict(item) for item in res.get("assumption_ledger", []))  # run-model's own conditions
        ctx.warnings.extend(w for w in res.get("warnings", []) if w not in ctx.warnings)
        if res.get("status", "ok") != "ok":
            out["status"] = res["status"]
        cal = {"method": f"{toys} isotropic toys on the map", "n_toys": toys,
               "outcome": "holds" if analytic_ok else "fails",
               "method_switched_to": None if analytic_ok else "toy-calibrated null (p_value)"}
        if analytic_ok:
            cal["verdict"] = "analytic chi2(3) law inside its domain; the toy p-value is reported beside it"
        ctx.check("analytic-null", analytic_ok, calibration=cal,
                  evidence={"uniform_full_sky": desc["uniform_full_sky"], "n_events": n})
    else:
        ctx.check("analytic-null", analytic_ok, evidence={"uniform_full_sky": desc["uniform_full_sky"], "n_events": n})
        if analytic_ok:
            null.update(p_value=null["p_analytic"], method="analytic chi2(3) (uniform full sky)")
        else:
            null.update(p_value=None, method=None,
                        note="non-uniform or partial exposure (or few events): the analytic Rayleigh law is not used; "
                             "give --toys N --seed S")
    out["null"] = null
    if ul_cl is not None and out.get("dipole") is not None:
        out["amplitude_upper_limit"] = _amplitude_upper_limit(out["dipole"], ul_cl)
        out["upper_limit"]["note"] = ("not a limit of this key: the dipole amplitude limit is amplitude_upper_limit "
                                      "(--upper-limit-cl); never a symmetric Wald interval on the amplitude")
    if "lmax_sensitivity" in out:
        # judged apart: only the refit at lmax + 1 can show that higher multipoles shift the dipole of the declared fit;
        # a shift at lmax - 1 shows that l = lmax is needed there, which is expected of a well-chosen lmax
        key = "p_toys" if toys else "p_gaussian_limit"
        p_of = {r["lmax"]: r.get(key) for r in out["lmax_sensitivity"]}
        above = p_of.get(args.lmax + 1)
        ctx.check("lmax-sensitivity", above, evidence={"p": key, "refit_lmax": args.lmax + 1, "p_value": above,
                                                       "p_value_lmax_minus_1_not_judged": p_of.get(args.lmax - 1)})
    return ctx.finish(out)


def _amplitude_upper_limit(dipole: dict, cl: float) -> dict:
    """The upper limit on the dipole amplitude |d| from core/stats/intervals.py norm_upper_limit (hep-statistics
    INF-1): Neyman, the dipole direction a nuisance (supremum over directions), power-constrained at the expected
    limit, with the isotropic-null Gaussian-limit covariance of d."""
    if _PLUGIN_ROOT not in sys.path:
        sys.path.insert(0, _PLUGIN_ROOT)
    from core.stats import intervals
    try:
        res = intervals.norm_upper_limit(dipole["vector"], dipole["covariance_isotropic"], cl)
    except intervals.IntervalsError as exc:
        raise SkyError(f"amplitude upper limit: {exc}") from None
    return {"statistic": "dipole amplitude |d|", "confidence_level": res["confidence_level"],
            "upper_limit": res["upper_limit"], "neyman_limit": res["neyman_limit"],
            "expected_limit": res["expected_limit"], "power_constrained": res["power_constrained"],
            "median_isotropic_amplitude": res["median_null_norm"], "covariance": "covariance_isotropic",
            "direction_search": res["direction_search"],
            "construction": res["construction"] + " (core/stats/intervals.py norm_upper_limit)",
            "note": "Gaussian limit (gaussian-limit) with the isotropic-null covariance of d, the same at every true "
                    "amplitude; conditional on lmax; declare before looking that this limit is reported whatever the "
                    "isotropy p-value (flip-flopping); never a symmetric Wald interval"}


def dipole_error_growth(emap, lmax: int) -> list:
    """The dipole errors of joint fits at 1 ... lmax relative to the fit at lmax 1, on the same map with the same number
    of events, at isotropy: Cov(d) is proportional to the dipole block of K^-1, so the ratios depend on the map alone.
    component_ratio is per x, y, z; largest_ratio the largest over all directions (generalized eigenvalue)."""
    np = _np()
    k = coupling_matrix(emap, lmax)[1]   # ordered by l: the matrix of a lower lmax is its leading block
    idx, rows, root = [3, 1, 2], [], None
    for order in range(1, lmax + 1):
        size = (order + 1) ** 2
        cov = np.linalg.inv(k[:size, :size])[np.ix_(idx, idx)]
        if root is None:
            first, root = np.diag(cov).copy(), np.linalg.inv(np.linalg.cholesky(cov))
        rows.append({"lmax": order, "component_ratio": [float(v) for v in np.sqrt(np.diag(cov) / first)],
                     "largest_ratio": math.sqrt(float(np.linalg.eigvalsh(root @ cov @ root.T)[-1]))})
    return rows


def _lmax_sensitivity(emap, counts, lmax, fit) -> list:
    """The dipole refitted at lmax - 1 (if >= 1) and lmax + 1: the shift from the declared fit and its chi2 in the
    Gaussian limit (nested linear fits with the same weights: Cov(shift) = |Cov_big - Cov_small| at isotropy)."""
    np = _np()
    rows = []
    for other in (lmax - 1, lmax + 1):
        if other < 1:
            continue
        f2 = multipole_fit(emap, counts, other)
        if f2["singular"]:
            rows.append({"lmax": other, "singular": True, "condition_number": f2["condition_number"]})
            continue
        d1, d2 = np.asarray(fit["dipole"]["vector"]), np.asarray(f2["dipole"]["vector"])
        # isotropic-null covariance of d for both fits with the same normalization (the declared fit's a_00):
        # 3 / (sqrt(4 pi) a_00) [K^-1]_dipole; the difference of the nested fits is then positive semidefinite
        scale = 3.0 / (math.sqrt(4.0 * math.pi) * float(fit["a"][0]))
        idx = [3, 1, 2]
        c1 = scale * np.linalg.inv(coupling_matrix(emap, lmax)[1])[np.ix_(idx, idx)]
        c2 = scale * np.linalg.inv(coupling_matrix(emap, other)[1])[np.ix_(idx, idx)]
        big, small = (c2, c1) if other > lmax else (c1, c2)
        cdiff = big - small
        shift = d2 - d1
        w, v = np.linalg.eigh(0.5 * (cdiff + cdiff.T))
        keep = w > 1e-10 * max(float(w.max()), 1e-300)
        chi2 = float(sum((v[:, i] @ shift) ** 2 / w[i] for i in range(3) if keep[i]))
        dof = int(keep.sum())
        p = _chi2_sf(chi2, dof) if dof else None
        tests = ("whether multipoles above the declared lmax shift its dipole (judged by lmax-sensitivity)" if other > lmax
                 else "whether lmax - 1 would have sufficed (a shift is expected if l = lmax is needed; not judged)")
        rows.append({"lmax": other, "tests": tests, "dipole_vector": [float(x) for x in d2], "amplitude": f2["dipole"]["amplitude"],
                     "shift": [float(x) for x in shift], "chi2_shift": chi2, "dof": dof, "p_gaussian_limit": p,
                     "p_gaussian_limit_note": "valid only in the Gaussian limit (gaussian-limit); with --toys the "
                                              "toy-calibrated p_toys is the one checked",
                     "condition_number": f2["condition_number"]})
    return rows


class ShiftStatistic:
    """The chi2 of the dipole shift between the declared fit and its refits at lmax - 1 and lmax + 1, as a function of
    the pixel counts (precomputed projections), so that the observed value and every isotropic toy use exactly the
    same statistic. Same normalization as _lmax_sensitivity (the declared fit's a_00)."""

    def __init__(self, emap: ExposureMap, lmax: int) -> None:
        np = _np()
        y, k = coupling_matrix(emap, lmax)
        self.proj = np.linalg.inv(k) @ y.T
        idx = [3, 1, 2]
        self.others = []
        kinv1 = np.linalg.inv(k)[np.ix_(idx, idx)]
        for other in (lmax - 1, lmax + 1):
            if other < 1:
                continue
            y2, k2 = coupling_matrix(emap, other)
            eig = np.linalg.eigvalsh(k2)
            if not eig[0] > 1e-12 * eig[-1]:
                continue
            kinv2 = np.linalg.inv(k2)
            big, small = (kinv2[np.ix_(idx, idx)], kinv1) if other > lmax else (kinv1, kinv2[np.ix_(idx, idx)])
            cdiff = big - small  # times 3 / (sqrt(4 pi) a_00) is the covariance of the shift at isotropy
            w, v = np.linalg.eigh(0.5 * (cdiff + cdiff.T))
            keep = w > 1e-10 * max(float(w.max()), 1e-300)
            self.others.append((other, kinv2 @ y2.T, w[keep], v[:, keep]))

    @property
    def lmaxes(self) -> list:
        return [o for o, _, _, _ in self.others]

    def chi2(self, counts) -> list:
        np = _np()
        c = np.asarray(counts, float)
        a = self.proj @ c
        if not a[0] > 0:
            return [math.nan] * len(self.others)
        d1 = math.sqrt(3.0) * a[[3, 1, 2]] / a[0]
        scale = 3.0 / (math.sqrt(4.0 * math.pi) * float(a[0]))
        out = []
        for _, proj2, w, v in self.others:
            a2 = proj2 @ c
            if not a2[0] > 0:
                out.append(math.nan)
                continue
            shift = math.sqrt(3.0) * a2[[3, 1, 2]] / a2[0] - d1
            out.append(float(((v.T @ shift) ** 2 / (scale * w)).sum()))
        return out


def _calibrate_shifts(rows: list, stat: ShiftStatistic, counts, toy_rows: list, toys: int) -> None:
    """Adds p_toys to each lmax_sensitivity row: (k + F + 1) / (N + 1) with k the toys whose shift chi2 is at least the
    observed one (the same ShiftStatistic for both) and F the toys without a value (failed counts as exceeding)."""
    observed = dict(zip(stat.lmaxes, stat.chi2(counts)))
    for row in rows:
        other = row["lmax"]
        if other not in observed or row.get("singular"):
            continue
        j = stat.lmaxes.index(other)
        vals = [v[1][j] for v in toy_rows if v[1] is not None and math.isfinite(v[1][j])]
        failed = toys - len(vals)
        k = sum(1 for x in vals if x >= observed[other])
        row.update(p_toys=(k + failed + 1) / (toys + 1), toys_k_exceed=k, toys_failed=failed,
                   p_toys_note="the shift chi2 calibrated with the same isotropic toys as the amplitude")


def _chi2_sf(x: float, k: int) -> float:
    if k == 3:
        return chi2_3_sf(x)
    if k == 1:
        return math.erfc(math.sqrt(max(x, 0.0) / 2.0))
    if k == 2:
        return math.exp(-max(x, 0.0) / 2.0)
    raise ValueError("dof must be 1, 2 or 3")


def run_correlation(args) -> dict:
    np = _np()
    _, _, te = _core()
    ctx = _context("correlation", args)
    toys = _toy_settings(args, required=True)
    scales = args.scales_deg
    if not scales or len(scales) > MAX_SCALES:
        raise SkyError(f"--scales-deg needs 1 to {MAX_SCALES} angles")
    if any(not math.isfinite(s) or not 0 < s <= 180 for s in scales) or len(set(scales)) != len(scales):
        raise SkyError("--scales-deg: distinct angles in (0, 180] deg")
    scales = sorted(scales)
    emap = read_exposure_map(_read_json(args.exposure_map, "exposure map"))
    lon, lat = read_events(args.events, args.lon_column, args.lat_column)
    if len(lon) > MAX_PAIR_EVENTS:
        raise SkyError(f"{len(lon)} events above the pair-counting cap {MAX_PAIR_EVENTS} (not overridable)")
    if len(lon) < 2:
        raise SkyError("pair counting needs at least two events")
    bin_events(emap, lon, lat)  # rejects events outside the exposure
    th, ph = event_angles(lon, lat)
    rad = np.radians(scales)
    pixel_deg = math.degrees(math.sqrt(emap.omega))
    ctx.check("scale-above-pixel", scales[0] / pixel_deg,
              evidence={"smallest_scale_deg": scales[0], "pixel_size_deg": pixel_deg})
    obs = pair_counts(th, ph, rad)
    n = len(lon)

    def generate(rng, index):
        return isotropic_directions(emap, n, rng)

    spec = te.EnsembleSpec(kind="plug-in", seed=args.seed, n_toys=toys)
    res = te.run(spec, generate, lambda sky, i: [int(x) for x in pair_counts(sky[0], sky[1], rad)],
                 rng_factory="numpy-pcg64")
    rows = [v for _, o, v in res["rows"] if o == "ok"]
    failed = toys - len(rows)
    mat = np.asarray(rows, float).reshape(len(rows), len(scales)) if rows else np.zeros((0, len(scales)))
    # local p of an excess at each scale: (k + F + 1) / (N + 1); the global p of the smallest local p
    k_obs = (mat >= obs[None, :]).sum(axis=0) if rows else np.zeros(len(scales))
    p_obs = (k_obs + failed + 1.0) / (toys + 1.0)
    if rows:
        ranks = np.empty_like(mat)
        for j in range(len(scales)):  # local p of each toy against the other toys (its own included)
            col = mat[:, j]
            srt = np.sort(col)
            ranks[:, j] = (len(col) - np.searchsorted(srt, col, side="left") + failed + 1.0) / (toys + 1.0)
        pmin_toys = ranks.min(axis=1)
        k_glob = int((pmin_toys <= p_obs.min()).sum())
    else:
        k_glob = 0
    p_global = (k_glob + failed + 1.0) / (toys + 1.0)
    out = {"status": "ok", "label": LABEL, "operation": "correlation", "frame": emap.frame,
           "settings": {"scales_deg": scales, "toys": toys, "seed": args.seed, "nside": emap.nside},
           "n_events": n, "n_pairs": n * (n - 1) // 2,
           "scales": [{"scale_deg": s, "pairs_observed": int(o), "pairs_isotropic_mean": float(mat[:, j].mean()) if rows else None,
                       "p_local": float(p_obs[j]), "k_exceed": int(k_obs[j])} for j, (s, o) in enumerate(zip(scales, obs))],
           "global": {"p_value": p_global, "statistic": "smallest local p over the declared scales",
                      "k_exceed": k_glob, "n_toys": toys, "n_failed": failed},
           "note": "isotropic skies drawn as continuous directions on the exposure map; a failed toy counts as exceeding"}
    return ctx.finish(out)


# ------------------------------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    p = JsonParser(prog="sky_anisotropy.py", description=__doc__.split("\n\n")[0],
                   formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=JsonParser)
    m = sub.add_parser("map", help="validate and describe an exposure map, or write the ground-array planning model")
    m.add_argument("--exposure-map", help="sky-exposure-map/1 JSON")
    m.add_argument("--ground-latitude-deg", type=float, help="planning model: detector latitude (deg)")
    m.add_argument("--max-zenith-deg", type=float, help="planning model: maximum zenith angle (deg)")
    m.add_argument("--nside", type=int, help="planning model: HEALPix nside")
    m.add_argument("--frame", default="equatorial", help="planning model: frame name (default equatorial)")
    m.add_argument("--out", help="planning model: output file")
    mp = sub.add_parser("multipole", help="joint multipole fit, dipole and its toy-calibrated isotropic null")
    cr = sub.add_parser("correlation", help="angular two-point correlation against isotropic skies on the map")
    for s in (mp, cr):
        s.add_argument("--exposure-map", required=True, help="sky-exposure-map/1 JSON")
        s.add_argument("--events", required=True, help="CSV with longitude and latitude columns (deg)")
        s.add_argument("--lon-column", default=DEFAULT_LON, help=f"longitude column (default {DEFAULT_LON})")
        s.add_argument("--lat-column", default=DEFAULT_LAT, help=f"latitude column (default {DEFAULT_LAT})")
        s.add_argument("--toys", type=int, required=s is cr, help="isotropic toys")
        s.add_argument("--seed", type=int, required=s is cr, help="seed of the toys (toy_seed(seed, i))")
    mp.add_argument("--lmax", type=int, required=True, help="largest multipole of the joint fit (no default)")
    mp.add_argument("--method", choices=["joint", "inverse-exposure"], default="joint",
                    help="joint (default) or Sommers' inverse-exposure estimator (full sky only)")
    mp.add_argument("--upper-limit-cl", type=float,
                    help="optional: also the upper limit on the dipole amplitude at this CL in [0.5, 1) (joint only)")
    cr.add_argument("--scales-deg", type=float, nargs="+", required=True, help="declared angular scales (deg)")
    for s in (m, mp, cr):
        s.add_argument("--applicability", help="overrides and declarations (references/applicability.md)")
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        _np()
    except NumpyMissing as exc:
        print(json.dumps({"status": "incomplete", "label": LABEL, "incomplete_reasons": ["numpy-missing"],
                          "error": str(exc)}, indent=1))
        return 3
    try:
        applicability, _, _ = _core()
        try:
            out = {"map": run_map, "multipole": run_multipole, "correlation": run_correlation}[args.cmd](args)
        except applicability.DeclarationMissing as exc:
            print(json.dumps({"status": "incomplete", "label": LABEL,
                              "incomplete_reasons": ["applicability-declaration-missing"], "error": str(exc)}, indent=1))
            return 3
    except (SkyError, applicability.ApplicabilityError) as exc:
        print(json.dumps({"status": "rejected", "label": LABEL, "error": str(exc)}, indent=1))
        return 2
    except ArithmeticError as exc:  # an overflow or division by zero inside the computation: never a traceback
        print(json.dumps({"status": "failed", "label": LABEL, "failure": "arithmetic-error",
                          "error": f"{type(exc).__name__}: {exc}"}, indent=1))
        return 1
    print(json.dumps(_jsonable(out), indent=1))
    return {"ok": 0, "failed": 1, "refused": 1, "incomplete": 3}.get(out["status"], 1)


def _jsonable(x):
    if isinstance(x, dict):
        return {k: _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if hasattr(x, "tolist"):
        return x.tolist()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


if __name__ == "__main__":
    sys.exit(main())

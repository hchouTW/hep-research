#!/usr/bin/env python3
"""Point sources and variability in astroparticle event data (hep-statistics DOM-7): the unbinned point-source
likelihood (spatial PSF and energy PDF), right-ascension scrambling, stacking with a declared weighting, TS maps and
sky scans with scrambled trials (and the Euler-characteristic expansion of core/stats/euler_characteristic.py on a
rectangular grid), and Bayesian blocks.

Purpose: the tool for <plugin root>/skills/hep-statistics/references/astroparticle-statistics.md, "Point sources, test
statistics, periodicity and variability". The point-spread function and the exposure come from hep-detector (inputs
here); this tool builds the likelihood and converts the data. The fit of n_s at a fixed position and the likelihood
ratio test of n_s = 0 run in core/stats/intervals.py (INF-1) on an opaque model-spec/1 model; scrambles run through
core/stats/toy_ensemble.py; the sky pixelization and the exposure-map format sky-exposure-map/1 are imported from
sky_anisotropy.py (DOM-1, a data-format import).

Likelihood (Braun et al. 2008, Astropart. Phys. 29, 299): for N events,
  L(n_s, gamma) = prod_i [ n_s / N S_i(gamma) + (1 - n_s / N) B_i ],   0 <= n_s <= N,
  TS = 2 ln [ L(n_s_hat, gamma_hat) / L(0) ] >= 0.
  S_i is the signal density of event i: the spatial PSF (a von Mises-Fisher density on the sphere,
  kappa_i = 1 / sigma_i^2 with sigma_i in radians, from --psf-sigma-deg or the per-event --sigma-column) around the
  source position, times the signal energy PDF of the event's energy bin at spectral index gamma. B_i is the background
  density: the spatial background (--exposure-map: an isotropic background seen through the exposure, omega_p /
  (sum_q omega_q Omega_pix) per sr; a map uniform in right ascension ring by ring within PROFILE_TOL (0.01, the
  scramble-symmetry threshold: every map that scrambling accepts) is used as a declination profile instead, the ring
  means linear in cos(theta) between ring centres, so that a scrambled event keeps its density; otherwise the data-driven density of the events in sin(declination), --sindec-bins
  equal bins on [-1, 1], uniform in right ascension: the scrambled-data background), times the background energy PDF
  (the events' own histogram in the energy bins). Events with kappa_i (1 - cos psi) above KAPPA_CUT contribute
  S_i = 0 (their spatial density is below e^-40 of its peak). S is normalized on the whole sphere: near the edge of
  the exposure part of the PSF falls where no event can be seen, so E[S / B] < 1 under the signal and the fit is
  conservative there; fit, stack and scan (at the hottest position) warn when less than EXPOSED_PSF_MIN (0.99
  [Proposal]) of the PSF lies on the exposed sky. PSF widths below MIN_SIGMA_DEG (0.01 deg [Proposal]) are rejected:
  kappa (1 - cos psi) loses its precision in double there.
  Energy PDF format point-source-energy-pdf/1 (from detector simulation, hep-detector): format, log10_energy_edges
  (k + 1 increasing values), gammas (m increasing spectral indices), signal (m rows of k non-negative values: the
  probability of each energy bin for a source with that index; each row is normalized here), optional provenance,
  description. --gamma G fixes the index (linear interpolation between the two neighbouring rows, inside the grid);
  --gamma free profiles over the grid rows (TS is the largest over them).

Subcommands (each is an operation of contracts/tool_contracts/point_source.json):
  fit              one source at a fixed position (--source-ra-deg, --source-dec-deg): n_s_hat, gamma_hat, TS. The
                   local p-value: with the position and gamma fixed and the background under the PSF large
                   (asymptotic-counts: b_eff = N / (E_B[(S / B)^2] - 1), the background-only Gaussian-limit variance of
                   n_s_hat at n_s = 0 expressed as a count, the expectation over the background density by quadrature,
                   at least 100 [Proposal]) the asymptotic reference 1/2 chi2_0 + 1/2 chi2_1 (Chernoff 1954; the INF-1
                   likelihood-ratio test with n_s on its bound); with gamma free (gamma-identified fails: not identified
                   at n_s = 0, the Davies problem) or b_eff below the threshold, both conditions are calibrated by
                   scrambles (--scrambles N --seed S: p = (k + F + 1) / (N + 1) with k scrambles at or above the
                   observed TS and F failed ones; the ledger records method-switched); without scrambles the run is
                   incomplete and reports no p-value. With no excess n_s stops on its bound 0 (a valid boundary
                   minimum, ledger item boundary-minimum): TS = 0 and the asymptotic p is 1/2, the chi2_0 half of the
                   mixture (Chernoff), not 1.
  stack            a catalogue of sources (CSV, ra_deg and dec_deg columns; with --weighting column a weight column,
                   with --weighting equal none): one n_s for the stacked signal S_i = sum_k w_k R_k S_ik / sum_k w_k R_k
                   (R_k the relative exposure at the source, from --exposure-map, else 1); the reference and the
                   scrambles as fit. The catalogue and weights must be fixed before looking (catalogue-fixed: declared).
  scan             a TS map on a grid (--grid healpix --nside n: the pixel centres, exposed pixels only with a map;
                   --grid radec --ra-range LO HI --dec-range LO HI --step-deg D: a rectangular grid), the hottest
                   position, its local p (asymptotic, for reference only), and the global p of the largest TS over the
                   grid from scrambles (each scramble is scanned on the same grid, so the trials are those of the scan:
                   the Davies problem of a free position; without scrambles, scrambled-trials leaves the run incomplete
                   with no global p). Trial factor p_global / p_local and N_eff = ln(1 - p_global)
                   / ln(1 - p_local). With --grid radec and --euler, the Euler-characteristic expansion of the global p
                   (Vitells-Gross 2D, the q0 local null; N1, N2 fitted from the scrambled TS maps at --euler-levels) is
                   reported beside the scrambles with its toy check (TST-5); it never replaces them. --out FILE writes
                   the whole map (point-source-ts-map/1).
  bayesian-blocks  Bayesian blocks (Scargle et al. 2013, ApJ 764, 167): the optimal segmentation of event times (--events
                   with --time-column) or of binned counts (--bins: CSV with start, stop, counts) into blocks of constant
                   rate; the prior on the number of change points from the declared false-positive rate --p0 (Scargle
                   eq. 21, an empirical calibration for event data); blocks with counts, rate and its Poisson error.
                   With --toys N --seed S: constant-rate data sets with the same counts and span, segmented the same
                   way: the fraction with at least one change point (the false-positive check of the prior) and the p of
                   variability (k + F + 1) / (N + 1), k the toys with at least as many blocks as observed. A change point
                   alone is not a significant flare: quote the p of variability with its trials.

Scrambling (fit, stack, scan): each scramble draws a new right ascension, uniform in [0, 360) deg, for every event and
keeps its declination, energy and PSF width; it is valid only if the acceptance is uniform in right ascension (the
detector symmetry): with --exposure-map the map is checked ring by ring (scramble-symmetry, refuse), without a map the
symmetry must be declared (ra-uniform-acceptance, refuse; the data-driven background assumes it too). Scramble i uses
toy_seed(S, i) (numpy-pcg64); a scramble whose fit fails counts as exceeding the observed TS. toy-failure-rate (fit,
stack, scan and the Bayesian-blocks toys): a failed fraction above 0.01 [Proposal] warns, above TOY_FAIL_LIMIT (0.05
[Proposal]) the run is incomplete (exit 3, reason toy-failures; the conservative p is then mostly failures).
Input: --events FILE (CSV with a header; --ra-column default ra_deg, --dec-column default dec_deg, degrees, equatorial
frame; optional --sigma-column (deg), --energy-column (log10 energy, inside the energy PDF's edges)); --exposure-map
FILE (sky-exposure-map/1 in the equatorial frame); --energy-pdf FILE; --applicability FILE (overrides and declarations,
skills/hep-statistics/references/applicability.md). Caps (rejected above, not overridable): events MAX_EVENTS, grid
positions MAX_POSITIONS, scrambles and toys MAX_SCRAMBLES (partition beyond), catalogue sources MAX_SOURCES, block cells
MAX_CELLS, gamma rows MAX_GAMMAS, PSF width in [MIN_SIGMA_DEG, MAX_SIGMA_DEG]; a radec grid spans at most 360 deg in
right ascension and is checked against MAX_POSITIONS before it is built; --start and --stop apply to event times only.
Output JSON: status, label, operation, settings, and per operation: fit and stack: n_events, fit {n_s, gamma, ts,
b_eff, sigma_n_s_null}, p_local {value, reference} (null when not applicable), scrambles {n, k_exceed, failed, p_value},
p_value and p_method; scan: grid, n_positions, hottest {ra_deg, dec_deg, ts, n_s, gamma}, top, p_local_hottest,
scrambles {...}, p_global, trial_factor, n_eff, euler (with --euler); bayesian-blocks: mode, n_cells, ncp_prior, blocks
[{start, stop, counts, rate, rate_error}], change_points, toys {...}; assumption_ledger, warnings.
Importable: read_events, read_energy_pdf, Background, signal_log_density, ratios, fit_ns, ts_map, scramble,
bayesian_blocks, change_point_prior, declination_profile, exposed_psf_fraction.
Usage:
  python3 point_source.py fit --events ev.csv --psf-sigma-deg 1 --source-ra-deg 83.6 --source-dec-deg 22.0 \\
      --exposure-map map.json --scrambles 1000 --seed 1
  python3 point_source.py scan --events ev.csv --psf-sigma-deg 1 --grid radec --ra-range 60 100 --dec-range 0 40 \\
      --step-deg 0.5 --exposure-map map.json --scrambles 200 --seed 2 --euler
  python3 point_source.py bayesian-blocks --events times.csv --time-column t --p0 0.05 --toys 200 --seed 3
Exit codes: 0 ok; 1 refused or failed (scrambling without the right-ascension symmetry; a fit on the data failed); 2
rejected input (also an --out file that cannot be written); 3 incomplete (a p-value that needs scrambles was not
calibrated, more than TOY_FAIL_LIMIT of the scrambles or toys failed, NumPy is missing, or the applicability
declaration is missing).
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
import importlib.util
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing core leaves no __pycache__
_PLUGIN_ROOT = str(Path(__file__).resolve().parents[3])

ENTRY = "skills/hep-statistics/scripts/point_source.py"   # key of the declarations in the applicability table
LABEL = "[General method]"
ENERGY_FORMAT = "point-source-energy-pdf/1"
MAP_FORMAT = "point-source-ts-map/1"
OPERATIONS = ("fit", "stack", "scan", "bayesian-blocks")
MAX_EVENTS = 200000
MAX_POSITIONS = 20000
MAX_SCRAMBLES = 100000
MAX_SOURCES = 1000
MAX_CELLS = 20000
MAX_GAMMAS = 64
MAX_SIGMA_DEG = 30.0
MIN_SIGMA_DEG = 0.01       # [Proposal] smallest PSF width: kappa (1 - cos psi) keeps its precision in double (N8)
MAX_BB_WORK = 4.0e11       # toys x cells^2 of the Bayesian-blocks dynamic programme
PROFILE_TOL = 0.01         # ra_symmetry at or below which the map is used as a declination profile: equal to the
#                            scramble-symmetry threshold, so every map that scrambling accepts keeps scrambled events
#                            at a positive density (step-8 ruling B2)
TOY_FAIL_LIMIT = 0.05      # [Proposal] failed fraction of scrambles or toys above which the run is incomplete (exit 3);
#                            above toy-failure-rate's 0.01 [Proposal] the run warns
EXPOSED_PSF_MIN = 0.99     # [Proposal] PSF mass on the exposed sky below which fit, stack and scan warn (N7)
KAPPA_CUT = 40.0           # kappa (1 - cos psi) above which the spatial signal density is taken as 0
PAIR_BLOCK = 4_000_000     # positions x events per block of the TS map
DEFAULT_RA, DEFAULT_DEC, DEFAULT_TIME = "ra_deg", "dec_deg", "time"
LOG_2PI = math.log(2.0 * math.pi)


class PointSourceError(ValueError):
    """Unusable input (rejected, exit 2)."""


class NumpyMissing(RuntimeError):
    """NumPy is not installed (incomplete, exit 3)."""


def _np():
    try:
        import numpy
    except ImportError as exc:  # pragma: no cover - exercised by the missing-dependency test
        raise NumpyMissing("point_source.py needs NumPy (pip install numpy); --help works without it") from exc
    return numpy


def _core():
    if _PLUGIN_ROOT not in sys.path:
        sys.path.insert(0, _PLUGIN_ROOT)
    from core.stats import applicability, euler_characteristic, intervals, model_spec, toy_ensemble
    return applicability, intervals, model_spec, toy_ensemble, euler_characteristic


def _fit_diagnostics():
    if _PLUGIN_ROOT not in sys.path:
        sys.path.insert(0, _PLUGIN_ROOT)
    from core.stats import fit_diagnostics
    return fit_diagnostics


_SKY: list = []


def _sky():
    """sky_anisotropy.py (DOM-1): the HEALPix RING utilities and the sky-exposure-map/1 reader (data-format import)."""
    if not _SKY:
        spec = importlib.util.spec_from_file_location("hep_statistics_sky_anisotropy",
                                                      Path(__file__).with_name("sky_anisotropy.py"))
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _SKY.append(mod)
    return _SKY[0]


# ------------------------------------------------------------------------------------------------ inputs
class Events:
    """Event directions (equatorial, radians: colatitude theta, right ascension phi), PSF widths and energies."""

    def __init__(self, ra_deg, dec_deg, sigma_deg, log10_energy=None) -> None:
        np = _np()
        self.ra_deg = np.asarray(ra_deg, float)
        self.dec_deg = np.asarray(dec_deg, float)
        self.n = int(self.ra_deg.size)
        self.theta = np.radians(90.0 - self.dec_deg)
        self.phi = np.mod(np.radians(self.ra_deg), 2.0 * math.pi)
        self.sigma_deg = np.broadcast_to(np.asarray(sigma_deg, float), (self.n,)).copy()
        self.kappa = 1.0 / np.radians(self.sigma_deg) ** 2
        self.log10_energy = None if log10_energy is None else np.asarray(log10_energy, float)

    def with_ra(self, phi):
        """A copy with new right ascensions (radians): a scramble."""
        np = _np()
        ev = Events.__new__(Events)
        ev.__dict__.update(self.__dict__)
        ev.phi = np.asarray(phi, float)
        ev.ra_deg = np.degrees(ev.phi)
        return ev

    def vectors(self):
        np = _np()
        st = np.sin(self.theta)
        return np.stack([st * np.cos(self.phi), st * np.sin(self.phi), np.cos(self.theta)], axis=1)


def _float_column(rows, col: str, path) -> list:
    try:
        return [float(r[col]) for r in rows]
    except (TypeError, ValueError):
        raise PointSourceError(f"events {path}: column {col!r} must hold numbers") from None


def _read_csv(path, what: str) -> list:
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise PointSourceError(f"cannot read {what} {path}: {exc}") from None
    if not rows:
        raise PointSourceError(f"no rows in {what} {path}")
    return rows


def read_events(path, ra_col: str = DEFAULT_RA, dec_col: str = DEFAULT_DEC, sigma_col: str | None = None,
                psf_sigma_deg: float | None = None, energy_col: str | None = None) -> Events:
    """Events from a CSV file: directions in degrees (declination in [-90, 90]), the PSF width per event (a column) or
    one width for all, and the log10 energy (a column) when an energy PDF is used."""
    np = _np()
    rows = _read_csv(path, "events")
    if len(rows) > MAX_EVENTS:
        raise PointSourceError(f"{len(rows)} events above the cap {MAX_EVENTS}")
    if len(rows) < 2:
        raise PointSourceError("at least two events are needed")
    need = [ra_col, dec_col] + [c for c in (sigma_col, energy_col) if c]
    for c in need:
        if c not in rows[0]:
            raise PointSourceError(f"events {path}: no column {c!r} (columns: {', '.join(rows[0])})")
    ra = np.array(_float_column(rows, ra_col, path))
    dec = np.array(_float_column(rows, dec_col, path))
    if not (np.isfinite(ra).all() and np.isfinite(dec).all()) or (np.abs(dec) > 90).any():
        raise PointSourceError(f"events {path}: coordinates must be finite, declination in [-90, 90] deg")
    if (sigma_col is None) == (psf_sigma_deg is None):
        raise PointSourceError("give the PSF width: --psf-sigma-deg (one value) or --sigma-column (per event), not both")
    if sigma_col:
        sig = np.array(_float_column(rows, sigma_col, path))
    else:
        assert psf_sigma_deg is not None  # the check above: exactly one of the two is given
        sig = np.full(len(rows), float(psf_sigma_deg))
    if not np.isfinite(sig).all() or (sig < MIN_SIGMA_DEG).any() or (sig > MAX_SIGMA_DEG).any():
        raise PointSourceError(f"PSF widths must be finite and in [{MIN_SIGMA_DEG}, {MAX_SIGMA_DEG}] deg (the von "
                               "Mises-Fisher PSF; below the lower cap kappa (1 - cos psi) loses its precision in double)")
    loge = None
    if energy_col:
        loge = np.array(_float_column(rows, energy_col, path))
        if not np.isfinite(loge).all():
            raise PointSourceError(f"events {path}: energies must be finite")
    return Events(ra, dec, sig, loge)


def read_energy_pdf(doc) -> dict:
    """Validate a point-source-energy-pdf/1 document (module docstring): edges, gammas and normalized signal rows."""
    np = _np()
    if not isinstance(doc, dict) or doc.get("format") != ENERGY_FORMAT:
        raise PointSourceError(f"the energy PDF needs \"format\": \"{ENERGY_FORMAT}\"")
    extra = sorted(set(doc) - {"format", "log10_energy_edges", "gammas", "signal", "provenance", "description"})
    if extra:
        raise PointSourceError(f"unknown energy-PDF keys: {', '.join(extra)}")

    def numbers(v, what):
        if not isinstance(v, list) or any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in v):
            raise PointSourceError(f"{what} must be a list of numbers")
        a = np.asarray(v, float)
        if not np.isfinite(a).all():
            raise PointSourceError(f"{what} must be finite")
        return a
    edges = numbers(doc.get("log10_energy_edges"), "log10_energy_edges")
    if edges.size < 2 or (np.diff(edges) <= 0).any():
        raise PointSourceError("log10_energy_edges must hold at least two strictly increasing values")
    gammas = numbers(doc.get("gammas"), "gammas")
    if gammas.size < 1 or gammas.size > MAX_GAMMAS or (np.diff(gammas) <= 0).any():
        raise PointSourceError(f"gammas must hold 1 to {MAX_GAMMAS} strictly increasing values")
    sig = doc.get("signal")
    if not isinstance(sig, list) or len(sig) != gammas.size:
        raise PointSourceError("signal must hold one row per gamma")
    rows = np.stack([numbers(r, "signal row") for r in sig]) if sig else None
    if rows is None or rows.shape[1] != edges.size - 1 or (rows < 0).any() or (rows.sum(axis=1) <= 0).any():
        raise PointSourceError("each signal row needs one value >= 0 per energy bin, with a positive sum")
    for k in ("provenance", "description"):
        if k in doc and not isinstance(doc[k], str):
            raise PointSourceError(f"{k} must be a string")
    return {"edges": edges, "gammas": gammas, "signal": rows / rows.sum(axis=1, keepdims=True),
            "provenance": doc.get("provenance")}


def _read_json(path, what: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise PointSourceError(f"cannot read {what} {path}: {exc}") from None
    except json.JSONDecodeError as exc:
        raise PointSourceError(f"{what} {path} is not valid JSON: {exc}") from None


# ------------------------------------------------------------------------------------------------ densities
def signal_log_density(cos_psi, kappa):
    """ln of the von Mises-Fisher density on the sphere, kappa / (2 pi (1 - e^(-2 kappa))) e^(kappa (cos psi - 1))."""
    np = _np()
    return np.log(kappa) - LOG_2PI - np.log1p(-np.exp(-2.0 * kappa)) + kappa * (cos_psi - 1.0)


class Background:
    """The spatial background density (per sr) of each event and the background energy PMF.

    mode exposure-map: an isotropic background seen through the exposure. When the map is uniform in right ascension
    within PROFILE_TOL ring by ring (ra_symmetry), the exposure is a function of declination only: the ring means at
    the ring centres, linear in cos(theta) between them (constant beyond the polar-most centres), normalized on the
    sphere. Events scrambled in right ascension then keep their background density; a pixel lookup would not, since
    HEALPix pixel edges are not lines of constant declination. Otherwise the pixel density
    omega_p / (sum_q omega_q Omega_pix).
    mode data-dec: the events' density in sin(declination) (bins equal bins on [-1, 1]) / 2 pi, uniform in right
    ascension (the scrambled-data background)."""

    def __init__(self, events: Events, emap=None, sindec_bins: int = 20, energy: dict | None = None) -> None:
        np = _np()
        self.emap = emap
        self.mode = "exposure-map" if emap is not None else "data-dec"
        if emap is None:
            if isinstance(sindec_bins, bool) or not isinstance(sindec_bins, int) or not 1 <= sindec_bins <= 1000:
                raise PointSourceError("--sindec-bins must be an integer in [1, 1000]")
            self.edges = np.linspace(-1.0, 1.0, sindec_bins + 1)
            counts = np.histogram(np.cos(events.theta), bins=self.edges)[0].astype(float)
            self.density = counts / (events.n * np.diff(self.edges) * 2.0 * math.pi)
        else:
            self.norm = 1.0 / (float(emap.exposure.sum()) * emap.omega)
            self.profile = declination_profile(emap)
            if (self.density_at(events.theta, events.phi) <= 0).any():
                raise PointSourceError("an event lies where the map has no exposure: it cannot occur under the exposure "
                                       "map (wrong frame or map, or a mask to apply first)")
        self.energy = energy
        if energy is not None:
            if events.log10_energy is None:
                raise PointSourceError("the energy PDF needs --energy-column")
            e = events.log10_energy
            edges = energy["edges"]
            if (e < edges[0]).any() or (e > edges[-1]).any():
                raise PointSourceError("every event energy must lie inside the energy PDF's log10_energy_edges")
            self.ebin = np.clip(np.searchsorted(edges, e, side="right") - 1, 0, edges.size - 2)
            self.e_bkg = np.bincount(self.ebin, minlength=edges.size - 1).astype(float) / events.n

    def log_density(self, events: Events):
        np = _np()
        if self.mode == "data-dec":
            k = np.clip(np.searchsorted(self.edges, np.cos(events.theta), side="right") - 1, 0, self.edges.size - 2)
            return np.log(self.density[k])
        dens = self.density_at(events.theta, events.phi)
        if (dens <= 0).any():
            raise PointSourceError("a scrambled event lies where the map has no exposure: the map is not uniform in "
                                   "right ascension")
        return np.log(dens)

    def density_at(self, theta, phi):
        """The spatial background density (per sr) at directions (theta, phi), 0 outside the exposure (map mode)."""
        np = _np()
        if self.profile is not None:
            return np.interp(np.cos(theta), self.profile[0], self.profile[1])
        pix = _sky().ang2pix_ring(self.emap.nside, np.asarray(theta, float), np.asarray(phi, float))
        return self.emap.exposure[pix] * self.norm

    def energy_ratio(self, gamma_row):
        """S_E / B_E per event for one signal energy PMF row (None without an energy PDF)."""
        if self.energy is None:
            return None
        return gamma_row[self.ebin] / self.e_bkg[self.ebin]

    def relative_exposure(self, theta, phi):
        np = _np()
        if self.emap is None:
            return np.ones(np.shape(theta))
        peak = float(self.profile[1].max()) if self.profile is not None else float(self.emap.exposure.max()) * self.norm
        return self.density_at(theta, phi) / peak


def declination_profile(emap):
    """(z, density): a map uniform in right ascension within PROFILE_TOL as a declination profile, the ring-mean
    exposure at the ring centres z = cos(theta) (increasing), normalized so that 2 pi int density(z) dz = 1 with
    density linear in z between centres and constant beyond the extreme ones (np.interp); None for any other map."""
    np = _np()
    if ra_symmetry(emap) > PROFILE_TOL:
        return None
    th, _ = _sky().pix2ang_ring(emap.nside, np.arange(emap.npix))
    rings = np.unique(np.round(th, 12))
    z = np.cos(rings)[::-1]
    w = np.array([emap.exposure[np.abs(th - t) < 1e-9].mean() for t in rings])[::-1]
    zz, ww = np.concatenate([[-1.0], z, [1.0]]), np.concatenate([[w[0]], w, [w[-1]]])
    area = 2.0 * math.pi * float(np.sum(0.5 * (ww[1:] + ww[:-1]) * np.diff(zz)))
    return z, w / area


def gamma_rows(energy: dict | None, gamma) -> tuple[list, list]:
    """The signal energy PMF rows to use: (gammas, rows). gamma None (no energy PDF), a number (fixed; interpolated
    linearly between neighbouring rows inside the grid) or 'free' (every row of the grid)."""
    np = _np()
    if energy is None:
        if gamma is not None:
            raise PointSourceError("--gamma needs --energy-pdf")
        return [None], [None]
    if gamma is None:
        raise PointSourceError("with --energy-pdf give --gamma G (fixed) or --gamma free (profiled over the grid)")
    g = energy["gammas"]
    if gamma == "free":
        return [float(x) for x in g], list(energy["signal"])
    gv = float(gamma)
    if not g[0] <= gv <= g[-1]:
        raise PointSourceError(f"--gamma {gv} lies outside the energy PDF's grid [{g[0]}, {g[-1]}]")
    j = int(np.searchsorted(g, gv, side="right") - 1)
    if j >= g.size - 1:
        return [gv], [energy["signal"][-1]]
    w = (gv - g[j]) / (g[j + 1] - g[j])
    row = (1.0 - w) * energy["signal"][j] + w * energy["signal"][j + 1]
    return [gv], [row / row.sum()]


def unit_vector(ra_deg, dec_deg):
    np = _np()
    th, ph = np.radians(90.0 - np.asarray(dec_deg, float)), np.radians(np.asarray(ra_deg, float))
    st = np.sin(th)
    return np.stack([st * np.cos(ph), st * np.sin(ph), np.cos(th)], axis=-1)


def ratios(events: Events, bkg: Background, sources, weights, row):
    """x_i = S_i / B_i - 1 for every event: the stacked spatial signal (sources: unit vectors (K, 3), weights summing to
    1) times the energy ratio of the PMF row (None without an energy PDF)."""
    np = _np()
    v = events.vectors()
    logb = bkg.log_density(events)
    s = np.zeros(events.n)
    for k in range(sources.shape[0]):
        c = v @ sources[k]
        far = events.kappa * (1.0 - c) > KAPPA_CUT
        dens = np.exp(signal_log_density(c, events.kappa) - logb)
        dens[far] = 0.0
        s += weights[k] * dens
    er = bkg.energy_ratio(row)
    if er is not None:
        s = s * er
    return s - 1.0


# ------------------------------------------------------------------------------------------------ fits
def fit_ns(x) -> dict:
    """n_s_hat and TS at one position: the global fit of -ln L(n_s) = -sum ln(1 + n_s x_i / N) with 0 <= n_s <= N and
    the likelihood-ratio test of n_s = 0, both in core/stats/intervals.py (INF-1: bounded fit, boundary minimum judged).
    Raises intervals.FitFailed when the fit does not converge."""
    np = _np()
    _, iv, ms, _, _ = _core()
    xs = np.asarray(x, float)
    n_total = float(xs.size)

    def nll(theta):
        a = 1.0 + (theta[0] / n_total) * xs
        if not (a > 0).all():
            return math.inf
        return float(-np.log(a).sum())
    params = [{"name": "n_s", "init": min(1.0, n_total / 2.0), "lower": 0.0, "upper": n_total, "role": "poi"}]
    model = ms.from_callable(nll, params)
    prob = iv.Problem(model, "n_s")
    glob = prob.fit()
    if not glob.ok:
        raise iv.FitFailed("fit-converged: the fit of n_s did not converge (" + ", ".join(glob.reasons) + ")")
    res = iv.likelihood_ratio_test(prob, glob, 0.0, "upper")
    regime = glob.boundary.get("regime") if glob.at_bound and isinstance(glob.boundary, dict) else None
    return {"n_s": float(glob.x[0]), "ts": float(res["t"]), "at_bound": bool(glob.at_bound),
            "boundary_regime": regime}


def _direction_events(vec):
    """An Events object at unit vectors vec (M, 3) for evaluating the background density there."""
    np = _np()
    th = np.arccos(np.clip(vec[:, 2], -1.0, 1.0))
    ph = np.mod(np.arctan2(vec[:, 1], vec[:, 0]), 2.0 * math.pi)
    return Events(np.degrees(ph), 90.0 - np.degrees(th), 1.0)


def _psf_inverse_background(bkg: Background, src, kappa: float, tmax: float):
    """Quadrature nodes around the unit vector src for a von Mises-Fisher PSF of concentration kappa: t = kappa (1 -
    cos psi) by Gauss-Legendre on [0, tmax] (weights wt) and 48 azimuths alpha; returns (t, wt, inv_b) with inv_b
    (t.size, 48) the inverse background density at the nodes, 0 where the background is 0 (outside the exposure)."""
    np = _np()
    xg, wg = np.polynomial.legendre.leggauss(48)
    t = 0.5 * tmax * (xg + 1.0)
    wt = 0.5 * tmax * wg
    n_alpha = 48
    alpha = np.arange(n_alpha) * (2.0 * math.pi / n_alpha)
    e1 = np.cross(src, [0.0, 0.0, 1.0] if abs(src[2]) < 0.9 else [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(src, e1)
    cpsi = 1.0 - t / kappa
    spsi = np.sqrt(np.clip(1.0 - cpsi * cpsi, 0.0, None))
    tt, aa = np.meshgrid(np.arange(t.size), alpha, indexing="ij")
    vec = (cpsi[tt][..., None] * src + spsi[tt][..., None] * (np.cos(aa)[..., None] * e1 + np.sin(aa)[..., None] * e2))
    vec = vec.reshape(-1, 3)
    if bkg.mode == "data-dec":
        logb = bkg.log_density(_direction_events(vec))
        inv_b = np.exp(-logb)
    else:
        dens = bkg.density_at(np.arccos(np.clip(vec[:, 2], -1, 1)), np.mod(np.arctan2(vec[:, 1], vec[:, 0]), 2 * math.pi))
        inv_b = np.where(dens > 0, 1.0 / np.where(dens > 0, dens, 1.0), 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        inv_b = np.where(np.isfinite(inv_b), inv_b, 0.0)
    return t, wt, inv_b.reshape(t.size, n_alpha)


def _spatial_moment(bkg: Background, src, kappa: float) -> float:
    """int S^2 / B dOmega over the exposed sky (B > 0) for a von Mises-Fisher PSF of concentration kappa around the
    unit vector src: with t = kappa (1 - cos psi), dOmega = dt dalpha / kappa and S^2 = c^2 e^(-2 t),
    c = kappa / (2 pi (1 - e^(-2 kappa))); Gauss-Legendre in t on [0, min(20, 2 kappa)] and the trapezoid rule in the
    azimuth alpha (the integrand is periodic)."""
    np = _np()
    t, wt, inv_b = _psf_inverse_background(bkg, src, kappa, min(20.0, 2.0 * kappa))
    inner = inv_b.mean(axis=1) * 2.0 * math.pi
    c = kappa / (2.0 * math.pi * -math.expm1(-2.0 * kappa))
    return float(c * c / kappa * np.sum(wt * np.exp(-2.0 * t) * inner))


def exposed_psf_fraction(bkg: Background, src, kappa: float) -> float:
    """The PSF mass int S dOmega on the sky where the background is positive (the exposure), S normalized on the whole
    sphere: 1 away from the edge of the exposure. Below 1 the signal density near the edge integrates to less than 1
    over the observable sky, so E[S / B] < 1 under the signal: the fit is conservative there (N7)."""
    np = _np()
    t, wt, inv_b = _psf_inverse_background(bkg, src, kappa, min(KAPPA_CUT, 2.0 * kappa))
    inside = (inv_b > 0).mean(axis=1) * 2.0 * math.pi
    c = kappa / (2.0 * math.pi * -math.expm1(-2.0 * kappa))
    return float(min(1.0, c / kappa * np.sum(wt * np.exp(-t) * inside)))


def b_eff(events: Events, bkg: Background, sources, weights, row) -> float:
    """N / (E_B[(S / B)^2] - 1): the Gaussian-limit variance of n_s_hat at n_s = 0 under the background-only
    hypothesis (the background events under the PSF, in the asymptotic sense). E_B[(S / B)^2] is the product of the
    spatial moment int S^2 / B (averaged over the events' PSF widths, in at most 16 quantile groups) and the energy
    moment sum_e s_e^2 / b_e; for a catalogue sum_k w_k int S_k^2 / B, an upper bound of int (sum_k w_k S_k)^2 / B
    (Jensen), so b_eff is then a lower bound."""
    np = _np()
    kap = np.sort(events.kappa)
    groups = np.array_split(kap, min(16, kap.size))
    moment = 0.0
    for k in range(sources.shape[0]):
        if weights[k] <= 0:
            continue
        mk = sum(g.size * _spatial_moment(bkg, sources[k], float(g.mean())) for g in groups if g.size) / kap.size
        moment += weights[k] * mk
    if row is not None:
        eb = bkg.e_bkg
        sel = eb > 0
        moment *= float(np.sum(row[sel] ** 2 / eb[sel]))
    excess = moment - 1.0
    return events.n / excess if excess > 0 else math.inf


def best_over_gamma(events, bkg, sources, weights, gammas, rows) -> dict:
    best = None
    for g, row in zip(gammas, rows):
        x = ratios(events, bkg, sources, weights, row)
        r = fit_ns(x)
        r["gamma"] = g
        r["row"] = row
        if best is None or r["ts"] > best["ts"]:
            best = r
    assert best is not None
    return best


def _solve_segments(x, seg_start, m_far, n_total: float):
    """Vectorized MLE of n_s for many positions: segments of x (positions' near events) starting at seg_start, m_far
    events with S = 0 per position. -ln L is convex in n_s, so the score g(n) = sum x / (N + n x) - m / (N - n) is
    decreasing; its root in [0, N) by Newton steps safeguarded by bisection. Returns (n_s_hat, TS)."""
    np = _np()
    n_pos = seg_start.size
    has = np.diff(np.append(seg_start, x.size)) > 0

    def segsum(v):
        # a trailing 0 keeps every start a valid index (an empty last segment starts at x.size) without clipping, so
        # the last non-empty segment keeps its last element (step-8 finding B1); empty segments are masked
        if x.size == 0:
            return np.zeros(n_pos)
        out = np.add.reduceat(np.append(v, 0.0), seg_start)
        return np.where(has, out, 0.0)
    owner = np.repeat(np.arange(n_pos), np.diff(np.append(seg_start, x.size)))
    g0 = segsum(x) / n_total - m_far / n_total
    lo = np.zeros(n_pos)
    hi = np.full(n_pos, n_total * (1.0 - 1e-12))
    n = np.zeros(n_pos)
    active = g0 > 0
    for _ in range(200):
        if not active.any():
            break
        nn = n[owner]
        den = n_total + nn * x
        g = segsum(x / den) - m_far / (n_total - n)
        gp = -segsum((x / den) ** 2) - m_far / (n_total - n) ** 2
        lo = np.where(active & (g > 0), n, lo)
        hi = np.where(active & (g <= 0), n, hi)
        with np.errstate(divide="ignore", invalid="ignore"):
            step = np.where(gp < 0, n - g / gp, 0.5 * (lo + hi))
        bad = ~((step > lo) & (step < hi))
        n_next = np.where(bad, 0.5 * (lo + hi), step)
        n_next = np.where(active, n_next, n)
        done = active & ((np.abs(n_next - n) <= 1e-12 * n_total) | (hi - lo <= 1e-12 * n_total))
        n = n_next
        active = active & ~done
    ts = 2.0 * (segsum(np.log1p(n[owner] * x / n_total)) + m_far * np.log1p(-n / n_total))
    return n, np.maximum(ts, 0.0)


def ts_map(events: Events, bkg: Background, positions, gammas, rows) -> dict:
    """TS and n_s_hat at every position (unit vectors (J, 3)): the largest over the gamma rows. Events with
    kappa (1 - cos psi) > KAPPA_CUT enter with S = 0 (x = -1)."""
    np = _np()
    v = events.vectors()
    logb = bkg.log_density(events)
    n_total = float(events.n)
    ers = [bkg.energy_ratio(r) for r in rows]
    j_pos = positions.shape[0]
    best_ts = np.full(j_pos, -1.0)
    best_ns = np.zeros(j_pos)
    best_g = np.zeros(j_pos, dtype=int)
    block = max(1, PAIR_BLOCK // max(events.n, 1))
    cut = 1.0 - KAPPA_CUT / events.kappa
    for j0 in range(0, j_pos, block):
        p = positions[j0:j0 + block]
        c = p @ v.T
        jj, ii = np.nonzero(c >= cut[None, :])
        cc = c[jj, ii]
        base = np.exp(signal_log_density(cc, events.kappa[ii]) - logb[ii])
        counts = np.bincount(jj, minlength=p.shape[0])
        seg_start = np.concatenate([[0], np.cumsum(counts)[:-1]])
        m_far = (events.n - counts).astype(float)
        for gi, er in enumerate(ers):
            x = (base * er[ii] if er is not None else base) - 1.0
            ns, ts = _solve_segments(x, seg_start, m_far, n_total)
            sl = slice(j0, j0 + p.shape[0])
            better = ts > best_ts[sl]
            best_ts[sl] = np.where(better, ts, best_ts[sl])
            best_ns[sl] = np.where(better, ns, best_ns[sl])
            best_g[sl] = np.where(better, gi, best_g[sl])
    return {"ts": best_ts, "n_s": best_ns, "gamma_index": best_g}


def scramble(events: Events, rng) -> Events:
    """Right-ascension scramble: a new uniform right ascension for every event; declination, energy and PSF kept."""
    return events.with_ra(rng.uniform(0.0, 2.0 * math.pi, events.n))


def ra_symmetry(emap) -> float:
    """Largest relative spread (max - min) / max of the exposure within a HEALPix ring over the exposed rings: 0 for
    a map uniform in right ascension."""
    np = _np()
    th, _ = _sky().pix2ang_ring(emap.nside, np.arange(emap.npix))
    worst = 0.0
    for t in np.unique(np.round(th, 12)):
        w = emap.exposure[np.abs(th - t) < 1e-9]
        if w.max() > 0:
            worst = max(worst, float((w.max() - w.min()) / w.max()))
    return worst


# ------------------------------------------------------------------------------------------------ Bayesian blocks
def change_point_prior(p0: float, n_cells: int) -> float:
    """Scargle et al. (2013) eq. 21: ncp_prior = 4 - ln(73.53 p0 N^-0.478), an empirical calibration for event data."""
    return 4.0 - math.log(73.53 * p0 * n_cells ** -0.478)


def bayesian_blocks(edges, counts, ncp_prior: float) -> list:
    """Optimal partition (Scargle et al. 2013, the dynamic programme of their section 3) of cells (edges: n + 1
    increasing values, counts: n values >= 0) with the Poisson fitness N_k (ln N_k - ln T_k); returns the indices of
    the first cell of every block (the change points), starting with 0."""
    np = _np()
    e = np.asarray(edges, float)
    c = np.asarray(counts, float)
    n = c.size
    cum = np.concatenate([[0.0], np.cumsum(c)])
    best = np.zeros(n)
    last = np.zeros(n, dtype=int)
    for k in range(n):
        width = e[k + 1] - e[:k + 1]
        nk = cum[k + 1] - cum[:k + 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            fit = np.where(nk > 0, nk * (np.log(nk) - np.log(width)), 0.0)
        a = fit - ncp_prior
        a[1:] += best[:k]
        r = int(np.argmax(a))
        last[k], best[k] = r, a[r]
    cps, k = [], n
    while k > 0:
        r = int(last[k - 1])
        cps.append(r)
        k = r
    return sorted(cps)


def _event_cells(times, start, stop):
    np = _np()
    t = np.sort(np.asarray(times, float))
    u, cnt = np.unique(t, return_counts=True)
    edges = np.concatenate([[start], 0.5 * (u[1:] + u[:-1]), [stop]])
    return edges, cnt.astype(float)


# ------------------------------------------------------------------------------------------------ CLI helpers
class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "label": LABEL, "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def _context(op: str, args):
    applicability = _core()[0]
    return applicability.Context(applicability.load(ENTRY, op),
                                 applicability.read_options(args.applicability, PointSourceError), error=PointSourceError)


def _count_setting(value, name: str, cap: int, seed):
    if value is None:
        return None
    if isinstance(value, bool) or value < 1 or value > cap:
        raise PointSourceError(f"--{name} must be in [1, {cap}] (partition larger runs)")
    if seed is None:
        raise PointSourceError(f"--{name} needs --seed so the result can be reproduced")
    return value


def _load_common(args):
    """Events, background, energy PDF and the gamma rows of the point-source operations."""
    emap = None
    if args.exposure_map:
        sky = _sky()
        try:
            emap = sky.read_exposure_map(_read_json(args.exposure_map, "exposure map"))
        except sky.SkyError as exc:
            raise PointSourceError(f"exposure map: {exc}") from None
        if emap.frame.lower() != "equatorial":
            raise PointSourceError(f"the exposure map's frame is {emap.frame!r}: the events and the right-ascension "
                                   "scrambles are equatorial, give a map in the equatorial frame")
    energy = read_energy_pdf(_read_json(args.energy_pdf, "energy PDF")) if args.energy_pdf else None
    gamma = args.gamma
    if gamma is not None and gamma != "free":
        try:
            gamma = float(gamma)
        except ValueError:
            raise PointSourceError("--gamma must be a number or 'free'") from None
        if not math.isfinite(gamma):
            raise PointSourceError("--gamma must be finite")
    if energy is not None and not args.energy_column:
        raise PointSourceError("the energy PDF needs --energy-column")
    events = read_events(args.events, args.ra_column, args.dec_column, args.sigma_column, args.psf_sigma_deg,
                         args.energy_column if energy is not None else None)
    bkg = Background(events, emap, args.sindec_bins, energy)
    gammas, rows = gamma_rows(energy, gamma)
    return events, bkg, emap, energy, gamma, gammas, rows


def _symmetry_checks(ctx, emap, scrambling: bool) -> bool:
    """The right-ascension symmetry that scrambling and the data-driven background need: scramble-symmetry (a map is
    given and scrambles run: checked ring by ring) or ra-uniform-acceptance (no map: declared). Both refuse; returns
    False when one fired (the run is then refused and gives no p-value)."""
    if emap is not None:
        if scrambling:
            ctx.check("scramble-symmetry", ra_symmetry(emap))
    else:
        ctx.check("ra-uniform-acceptance")
    return not ({"scramble-symmetry", "ra-uniform-acceptance"} & set(ctx.fired))


def _p_scrambles(te, n, seed, observed, stat) -> dict:
    """Scrambles through toy_ensemble.run: p = (k + F + 1) / (N + 1); a failed scramble counts as exceeding."""
    spec = te.EnsembleSpec(kind="plug-in", seed=int(seed), n_toys=int(n))
    res = te.run(spec, lambda rng, i: rng, lambda rng, i: stat(rng), "numpy-pcg64")
    vals = [v for _, o, v in res["rows"] if o == "ok"]
    failed = len(res["rows"]) - len(vals)
    k = sum(1 for v in vals if v >= observed)
    return {"n": int(n), "seed": int(seed), "k_exceed": k, "failed": failed,
            "p_value": (k + failed + 1) / (n + 1), "outcomes": res["outcomes"], "values": vals}


def _toy_failures(ctx, failed: int, n: int, out: dict) -> None:
    """toy-failure-rate: the failed fraction of the scrambles or toys (counted as exceeding, never dropped) warns above
    its threshold (0.01 [Proposal]); above TOY_FAIL_LIMIT the run is incomplete (exit 3, reason toy-failures): the
    conservative p is then dominated by failures and the test has lost its power (step-8 finding B2)."""
    frac = failed / max(1, n)
    ctx.check("toy-failure-rate", frac, evidence={"value": frac, "failed": failed, "n": n,
                                                  "incomplete_above": TOY_FAIL_LIMIT})
    if frac > TOY_FAIL_LIMIT:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = list(dict.fromkeys(list(out.get("incomplete_reasons") or []) + ["toy-failures"]))


def _psf_edge_warning(bkg: Background, src, weights, kappa: float, where: str):
    """A warning when less than EXPOSED_PSF_MIN of the PSF lies on the exposed sky (N7), else None."""
    frac = sum(float(w) * exposed_psf_fraction(bkg, src[k], kappa) for k, w in enumerate(weights) if w > 0)
    if frac >= EXPOSED_PSF_MIN:
        return None
    return (f"{where}: only {frac:.3f} of the PSF lies on the exposed sky (below {EXPOSED_PSF_MIN} [Proposal]); the "
            "signal density is normalized on the whole sphere, so near the edge of the exposure E[S / B] < 1 under the "
            "signal and n_s and TS are biased low (conservative)")


def _settings(args, bkg: Background, energy, gamma) -> dict:
    return {"background": bkg.mode, "sindec_bins": args.sindec_bins if bkg.mode == "data-dec" else None,
            "energy_pdf": bool(energy), "gamma": gamma, "psf": "per-event column" if args.sigma_column else
            {"sigma_deg": args.psf_sigma_deg}, "scrambles": args.scrambles, "seed": args.seed}


# ------------------------------------------------------------------------------------------------ operations
def _fixed_position(args, op: str) -> dict:
    np = _np()
    applicability, iv, _, te, _ = _core()
    ctx = _context(op, args)
    scr = _count_setting(args.scrambles, "scrambles", MAX_SCRAMBLES, args.seed)
    events, bkg, emap, energy, gamma, gammas, rows = _load_common(args)
    if op == "fit":
        if args.source_ra_deg is None or args.source_dec_deg is None:
            raise PointSourceError("--source-ra-deg and --source-dec-deg are required")
        if not (math.isfinite(args.source_ra_deg) and math.isfinite(args.source_dec_deg)
                and -90.0 <= args.source_dec_deg <= 90.0):
            raise PointSourceError("the source position must be finite, declination in [-90, 90] deg")
        ra_s, dec_s, w = np.array([args.source_ra_deg]), np.array([args.source_dec_deg]), np.array([1.0])
        sources_out = {"ra_deg": float(ra_s[0]), "dec_deg": float(dec_s[0])}
    else:
        if args.weighting is None:
            raise PointSourceError("--weighting is required (equal or column): declare the weighting scheme")
        rows_c = _read_csv(args.catalogue, "catalogue")
        if len(rows_c) > MAX_SOURCES:
            raise PointSourceError(f"{len(rows_c)} catalogue sources above the cap {MAX_SOURCES}")
        cols = [args.ra_column, args.dec_column] + (["weight"] if args.weighting == "column" else [])
        for c in cols:
            if c not in rows_c[0]:
                raise PointSourceError(f"catalogue: no column {c!r}")
        ra_s = np.array(_float_column(rows_c, args.ra_column, args.catalogue))
        dec_s = np.array(_float_column(rows_c, args.dec_column, args.catalogue))
        w = (np.array(_float_column(rows_c, "weight", args.catalogue)) if args.weighting == "column"
             else np.ones(len(rows_c)))
        if not (np.isfinite(ra_s).all() and np.isfinite(dec_s).all()) or (np.abs(dec_s) > 90).any():
            raise PointSourceError("catalogue positions must be finite, declination in [-90, 90] deg")
        if not np.isfinite(w).all() or (w < 0).any() or w.sum() <= 0:
            raise PointSourceError("catalogue weights must be finite, >= 0, with a positive sum")
        ctx.check("catalogue-fixed")
        ctx.check("acceptance-weighting", emap is not None)
        sources_out = {"n_sources": int(ra_s.size), "weighting": args.weighting}
    src = unit_vector(ra_s, dec_s).reshape(-1, 3)
    if op == "stack":
        th_s, ph_s = np.radians(90.0 - dec_s), np.radians(ra_s)
        w = w * bkg.relative_exposure(th_s, ph_s)
        if w.sum() <= 0:
            raise PointSourceError("every weighted source lies outside the exposure")
    w = w / w.sum()
    if not _symmetry_checks(ctx, emap, bool(scr)):
        return ctx.finish({"status": "ok", "label": LABEL, "operation": op,
                           "settings": _settings(args, bkg, energy, gamma), "p_value": None})
    try:
        obs = best_over_gamma(events, bkg, src, w, gammas, rows)
    except iv.FitFailed as exc:
        ctx.check("fit-converged", False, message=str(exc))
        return ctx.finish({"status": "failed", "label": LABEL, "operation": op, "settings": _settings(args, bkg, energy,
                                                                                                        gamma)})
    ctx.check("fit-converged", True)
    if obs["at_bound"]:   # n_s on a bound where the KKT conditions hold (R7b): TS = 0 at n_s = 0, no Hessian error
        ctx.guard_item(_fit_diagnostics().boundary_ledger_item(["n_s"], {obs["boundary_regime"] or "strict": 1}, note=(
            "n_s stopped on its bound (n_s = 0: no excess, TS = 0, the asymptotic p is 1/2, the chi2_0 half of the "
            "mixture) where the first- and second-order Karush-Kuhn-Tucker conditions hold: a valid boundary minimum; "
            "sigma_n_s_null is the background-only width, not a Hessian error")))
    obs["b_eff"] = b_eff(events, bkg, src, w, obs.pop("row"))
    free_gamma = gamma == "free"
    out: dict = {"status": "ok", "label": LABEL, "operation": op, "settings": _settings(args, bkg, energy, gamma),
                 "n_events": events.n, "source": sources_out,
                 "fit": {"n_s": obs["n_s"], "gamma": obs["gamma"], "ts": obs["ts"], "b_eff": obs["b_eff"],
                         "sigma_n_s_null": math.sqrt(obs["b_eff"]) if math.isfinite(obs["b_eff"]) else None}}
    edge = _psf_edge_warning(bkg, src, w, float(np.median(events.kappa)), "source" if op == "fit" else "catalogue")
    if edge:
        out["warnings"] = [edge]
    sres = None
    if scr:
        def stat(rng):
            return best_over_gamma(scramble(events, rng), bkg, src, w, gammas, rows)["ts"]
        sres = _p_scrambles(te, scr, args.seed, obs["ts"], stat)
        sres.pop("values")
        _toy_failures(ctx, sres["failed"], scr, out)
    cal = None if sres is None else {"method": "scrambles", "n_toys": scr, "outcome": "fails",
                                     "method_switched_to": "scrambles",
                                     "verdict": "the p-value from right-ascension scrambles replaces the asymptotic one"}
    ctx.check("gamma-identified", not free_gamma, calibration=cal)
    ctx.check("asymptotic-counts", obs["b_eff"], calibration=cal)
    use_asym = not ({"gamma-identified", "asymptotic-counts"} & set(ctx.fired))
    p_ref = iv.p_reference(obs["ts"], "half-chi2")
    out["p_local"] = {"value": p_ref if use_asym else None, "reference": "1/2 chi2_0 + 1/2 chi2_1", "used": use_asym}
    out["scrambles"] = sres
    if sres is not None:
        out["p_value"], out["p_method"] = sres["p_value"], "scrambles"
    elif use_asym:
        out["p_value"], out["p_method"] = p_ref, "asymptotic 1/2 chi2_0 + 1/2 chi2_1"
    else:
        out["p_value"], out["p_method"] = None, None
    return ctx.finish(out)


def run_fit(args) -> dict:
    return _fixed_position(args, "fit")


def run_stack(args) -> dict:
    if not args.catalogue:
        raise PointSourceError("--catalogue FILE is required")
    return _fixed_position(args, "stack")


def _grid(args, emap, events: Events):
    np = _np()
    if args.grid == "healpix":
        if args.nside is None:
            raise PointSourceError("--grid healpix needs --nside")
        sky = _sky()
        try:
            sky.check_nside(args.nside)
        except sky.SkyError as exc:
            raise PointSourceError(str(exc)) from None
        th, ph = sky.pix2ang_ring(args.nside, np.arange(sky.npix_of(args.nside)))
        keep = np.ones(th.size, dtype=bool)
        if emap is not None:
            keep &= _exposed(emap, th, ph)
        if args.dec_range:
            dec = 90.0 - np.degrees(th)
            keep &= (dec >= args.dec_range[0]) & (dec <= args.dec_range[1])
        ra, dec = np.degrees(ph[keep]), 90.0 - np.degrees(th[keep])
        spacing = math.degrees(math.sqrt(4.0 * math.pi / sky.npix_of(args.nside)))
        return ra, dec, None, spacing
    if args.ra_range is None or args.dec_range is None or args.step_deg is None:
        raise PointSourceError("--grid radec needs --ra-range, --dec-range and --step-deg")
    (r0, r1), (d0, d1), s = args.ra_range, args.dec_range, args.step_deg
    if not all(math.isfinite(v) for v in (r0, r1, d0, d1, s)) or s <= 0 or r1 <= r0 or d1 <= d0 \
            or d0 < -90 or d1 > 90 or r1 - r0 > 360.0:
        raise PointSourceError("the radec grid needs finite ranges with LO < HI, a right-ascension span of at most "
                               "360 deg, declinations in [-90, 90] and a step > 0")
    span_ra, span_dec = (r1 - r0) / s, (d1 - d0) / s
    if (span_ra + 1.0) * (span_dec + 1.0) > 2.0 * MAX_POSITIONS:   # before rounding and allocating (S4)
        raise PointSourceError(f"the radec grid holds about {(span_ra + 1) * (span_dec + 1):.3g} positions, above the "
                               f"cap {MAX_POSITIONS}: use a larger --step-deg")
    n_ra, n_dec = int(round(span_ra)) + 1, int(round(span_dec)) + 1
    if n_ra < 2 or n_dec < 2:
        raise PointSourceError("the radec grid needs at least 2 x 2 positions")
    ra_g, dec_g = np.linspace(r0, r1, n_ra), np.linspace(d0, d1, n_dec)
    dd, rr = np.meshgrid(dec_g, ra_g, indexing="ij")
    return rr.ravel(), dd.ravel(), (n_dec, n_ra), s


def _exposed(emap, th, ph):
    """Grid positions in exposed pixels of the map."""
    pix = _sky().ang2pix_ring(emap.nside, th, ph)
    return emap.exposure[pix] > 0


def run_scan(args) -> dict:
    np = _np()
    _, iv, _, te, ec = _core()
    ctx = _context("scan", args)
    scr = _count_setting(args.scrambles, "scrambles", MAX_SCRAMBLES, args.seed)
    if args.grid is None:
        raise PointSourceError("--grid is required (healpix or radec)")
    events, bkg, emap, energy, gamma, gammas, rows = _load_common(args)
    ra, dec, shape, spacing = _grid(args, emap, events)
    if ra.size == 0:
        raise PointSourceError("the grid holds no position (check the ranges and the exposure)")
    if ra.size > MAX_POSITIONS:
        raise PointSourceError(f"{ra.size} grid positions above the cap {MAX_POSITIONS}")
    if args.euler and shape is None:
        raise PointSourceError("--euler needs --grid radec (a rectangular grid: the Euler characteristic of "
                               "core/stats/euler_characteristic.py is defined on it)")
    pos = unit_vector(ra, dec)
    ratio = spacing / float(np.median(events.sigma_deg))
    ctx.check("grid-resolution", ratio)
    if not _symmetry_checks(ctx, emap, bool(scr)):
        return ctx.finish({"status": "ok", "label": LABEL, "operation": "scan",
                           "settings": _settings(args, bkg, energy, gamma), "p_global": None})
    m = ts_map(events, bkg, pos, gammas, rows)
    j = int(np.argmax(m["ts"]))
    ts_max = float(m["ts"][j])
    order = np.argsort(-m["ts"])[:5]
    top = [{"ra_deg": float(ra[i]), "dec_deg": float(dec[i]), "ts": float(m["ts"][i]), "n_s": float(m["n_s"][i])}
           for i in order]
    p_loc = iv.p_reference(ts_max, "half-chi2")
    out: dict = {"status": "ok", "label": LABEL, "operation": "scan", "settings": _settings(args, bkg, energy, gamma),
                 "n_events": events.n, "grid": {"kind": args.grid, "n_positions": int(ra.size), "spacing_deg": spacing,
                                                 "shape": list(shape) if shape else None},
                 "hottest": {"ra_deg": float(ra[j]), "dec_deg": float(dec[j]), "ts": ts_max, "n_s": float(m["n_s"][j]),
                             "gamma": gammas[int(m["gamma_index"][j])]},
                 "top": top,
                 "p_local_hottest": {"value": p_loc, "reference": "1/2 chi2_0 + 1/2 chi2_1 (local only: the position "
                                     "was chosen as the largest TS; never a global p)"},
                 "scrambles": None, "p_global": None, "trial_factor": None, "n_eff": None, "euler": None}
    edge = _psf_edge_warning(bkg, pos[j:j + 1], [1.0], float(np.median(events.kappa)), "hottest position")
    if edge:
        out["warnings"] = [edge]
    if args.out:
        try:
            Path(args.out).write_text(json.dumps({"format": MAP_FORMAT, "grid": out["grid"], "ra_deg": ra.tolist(),
                                                  "dec_deg": dec.tolist(), "ts": m["ts"].tolist(),
                                                  "n_s": m["n_s"].tolist()}) + "\n", encoding="utf-8")
        except OSError as exc:
            raise PointSourceError(f"cannot write --out {args.out}: {exc}") from None
        out["written"] = args.out
    if not scr:
        ctx.check("scrambled-trials", False)
        return ctx.finish(out)
    fields = []

    def stat(rng):
        mm = ts_map(scramble(events, rng), bkg, pos, gammas, rows)
        if args.euler:
            fields.append(mm["ts"].reshape(shape))
        return float(mm["ts"].max())
    sres = _p_scrambles(te, scr, args.seed, ts_max, stat)
    maxima = sres.pop("values")
    out["scrambles"] = sres
    _toy_failures(ctx, sres["failed"], scr, out)
    ctx.check("scrambled-trials", False, calibration={"method": "scrambles", "n_toys": scr, "outcome": "fails",
                                                     "method_switched_to": "scrambles",
                                                     "verdict": "the global p of the largest TS comes from scrambled "
                                                                "scans of the same grid"})
    pg = sres["p_value"]
    out["p_global"] = pg
    if 0 < p_loc < 1:
        out["trial_factor"] = pg / p_loc
        out["n_eff"] = math.log1p(-min(pg, 1 - 1e-16)) / math.log1p(-p_loc) if pg < 1 else None
    if args.euler:
        out["euler"] = _euler(ctx, ec, fields, maxima, ts_max, args.euler_levels)
    return ctx.finish(out)


def _euler(ctx, ec, fields, maxima, ts_max, levels) -> dict:
    np = _np()
    null = ec.local_null({"kind": "q0"})
    if len(fields) < 2:
        ctx.check("euler-toy-check", None)
        return {"used": False, "note": "fewer than two scrambled maps"}
    try:
        samples = ec.euler_samples(np.stack(fields), levels)
        coef = ec.fit_coefficients(samples, levels, null)
    except ec.EulerError as exc:
        raise PointSourceError(f"Euler characteristic: {exc}") from None
    p_ec, s_ec = ec.global_p(ts_max, coef, null)
    chk = ec.toy_check(maxima, coef, null, observed=ts_max)
    holds = None if chk["outcome"] == "undecided" else chk["outcome"] == "holds"
    ctx.check("euler-toy-check", holds, evidence={k: chk.get(k) for k in ("outcome", "level", "toy_p", "euler_p",
                                                                          "relative_difference", "tolerance")})
    return {"used": False, "global_p": p_ec, "global_p_error": s_ec, "n1": coef["n1"], "n2": coef["n2"],
            "levels": list(levels), "local_null": "q0", "toy_check": chk,
            "note": "reported beside the scrambles (the p_global used); the expansion is asymptotic in the threshold"}


def run_bayesian_blocks(args) -> dict:
    np = _np()
    _, _, _, te, _ = _core()
    ctx = _context("bayesian-blocks", args)
    toys = _count_setting(args.toys, "toys", MAX_SCRAMBLES, args.seed)
    if args.p0 is None or not 0.0 < args.p0 < 1.0:
        raise PointSourceError("--p0 is required: the declared false-positive rate per change point, in (0, 1)")
    if bool(args.events) == bool(args.bins):
        raise PointSourceError("give event times (--events) or binned counts (--bins), one of them")
    if args.events:
        rows = _read_csv(args.events, "events")
        if args.time_column not in rows[0]:
            raise PointSourceError(f"events: no column {args.time_column!r}")
        t = np.array(_float_column(rows, args.time_column, args.events))
        if not np.isfinite(t).all():
            raise PointSourceError("event times must be finite")
        start = float(t.min()) if args.start is None else args.start
        stop = float(t.max()) if args.stop is None else args.stop
        if not (math.isfinite(start) and math.isfinite(stop)) or stop <= start or t.min() < start or t.max() > stop:
            raise PointSourceError("--start and --stop must enclose every event time, with start < stop")
        edges, counts = _event_cells(t, start, stop)
        if (np.diff(edges) <= 0).any():
            raise PointSourceError("the event times leave a cell of zero width (an event at --start or --stop and a "
                                   "second one at the same time): widen the span")
        mode = "events"
    else:
        if args.start is not None or args.stop is not None:
            raise PointSourceError("--start and --stop apply to event times only: binned counts take their span from "
                                   "the bins")
        rows = _read_csv(args.bins, "bins")
        for c in ("start", "stop", "counts"):
            if c not in rows[0]:
                raise PointSourceError(f"bins: no column {c!r}")
        lo = np.array(_float_column(rows, "start", args.bins))
        hi = np.array(_float_column(rows, "stop", args.bins))
        counts = np.array(_float_column(rows, "counts", args.bins))
        if not (np.isfinite(lo).all() and np.isfinite(hi).all() and np.isfinite(counts).all()) or (hi <= lo).any() \
                or (counts < 0).any() or (counts != np.round(counts)).any() or (lo[1:] != hi[:-1]).any():
            raise PointSourceError("bins must be contiguous (each start equals the previous stop), stop > start, "
                                   "counts non-negative integers")
        edges = np.concatenate([lo, hi[-1:]])
        mode = "bins"
    n_cells = int(counts.size)
    if n_cells > MAX_CELLS:
        raise PointSourceError(f"{n_cells} cells above the cap {MAX_CELLS}")
    if counts.sum() < 1:
        raise PointSourceError("no counts")
    if toys and toys * float(n_cells) ** 2 > MAX_BB_WORK:
        raise PointSourceError(f"toys x cells^2 above {MAX_BB_WORK:.0e}: partition the toys")
    ncp = change_point_prior(args.p0, n_cells)
    cps = bayesian_blocks(edges, counts, ncp)
    blocks = []
    bounds = cps + [n_cells]
    for a, b in zip(bounds[:-1], bounds[1:]):
        nk, width = float(counts[a:b].sum()), float(edges[b] - edges[a])
        blocks.append({"start": float(edges[a]), "stop": float(edges[b]), "counts": nk, "rate": nk / width,
                       "rate_error": math.sqrt(nk) / width})
    ctx.check("prior-simulated", bool(toys))
    out: dict = {"status": "ok", "label": LABEL, "operation": "bayesian-blocks", "mode": mode, "n_cells": n_cells,
                 "n_counts": float(counts.sum()), "p0": args.p0, "ncp_prior": ncp,
                 "ncp_prior_source": "Scargle et al. 2013 eq. 21 (empirical, event data)",
                 "blocks": blocks, "change_points": [b["start"] for b in blocks[1:]], "toys": None,
                 "note": "a change point is not by itself a significant flare: quote the p of variability (constant-rate "
                         "toys, --toys) with its trials"}
    if toys:
        total = int(counts.sum())
        width = np.diff(edges)

        def generate(rng, i):
            if mode == "events":
                return _event_cells(rng.uniform(edges[0], edges[-1], total), edges[0], edges[-1])
            return edges, rng.multinomial(total, width / width.sum()).astype(float)

        def evaluate(cells, i):
            e, c = cells
            return len(bayesian_blocks(e, c, change_point_prior(args.p0, int(c.size))))
        spec = te.EnsembleSpec(kind="plug-in", seed=int(args.seed), n_toys=int(toys))
        res = te.run(spec, generate, evaluate, "numpy-pcg64")
        vals = [v for _, o, v in res["rows"] if o == "ok"]
        failed = len(res["rows"]) - len(vals)
        k = sum(1 for v in vals if v >= len(blocks))
        fp = sum(1 for v in vals if v > 1)
        out["toys"] = {"n": int(toys), "seed": int(args.seed), "failed": failed, "k_at_least_observed_blocks": k,
                       "p_variability": (k + failed + 1) / (toys + 1), "false_positive_fraction": fp / max(len(vals), 1),
                       "constant_rate": "event times uniform on the span with the observed count" if mode == "events"
                       else "multinomial counts proportional to the bin widths with the observed total",
                       "outcomes": res["outcomes"]}
        _toy_failures(ctx, failed, toys, out)
    return ctx.finish(out)


def build_parser() -> argparse.ArgumentParser:
    p = JsonParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=JsonParser)

    def common(s):
        s.add_argument("--events", required=True)
        s.add_argument("--ra-column", default=DEFAULT_RA)
        s.add_argument("--dec-column", default=DEFAULT_DEC)
        s.add_argument("--sigma-column")
        s.add_argument("--psf-sigma-deg", type=float)
        s.add_argument("--energy-column")
        s.add_argument("--energy-pdf")
        s.add_argument("--gamma", help="a spectral index of the energy PDF's grid range, or 'free'")
        s.add_argument("--exposure-map")
        s.add_argument("--sindec-bins", type=int, default=20)
        s.add_argument("--scrambles", type=int)
        s.add_argument("--seed", type=int)
        s.add_argument("--applicability")
    f = sub.add_parser("fit", help="one source at a fixed position")
    common(f)
    f.add_argument("--source-ra-deg", type=float, required=True)
    f.add_argument("--source-dec-deg", type=float, required=True)
    st = sub.add_parser("stack", help="stacking of a catalogue with a declared weighting")
    common(st)
    st.add_argument("--catalogue", required=True)
    st.add_argument("--weighting", choices=("equal", "column"), required=True)
    sc = sub.add_parser("scan", help="TS map and sky scan with scrambled trials")
    common(sc)
    sc.add_argument("--grid", choices=("healpix", "radec"), required=True)
    sc.add_argument("--nside", type=int)
    sc.add_argument("--ra-range", type=float, nargs=2)
    sc.add_argument("--dec-range", type=float, nargs=2)
    sc.add_argument("--step-deg", type=float)
    sc.add_argument("--euler", action="store_true")
    sc.add_argument("--euler-levels", type=float, nargs="+", default=[1.0, 2.0])
    sc.add_argument("--out")
    bb = sub.add_parser("bayesian-blocks", help="Bayesian blocks of event times or binned counts")
    bb.add_argument("--events")
    bb.add_argument("--time-column", default=DEFAULT_TIME)
    bb.add_argument("--bins")
    bb.add_argument("--p0", type=float, required=True)
    bb.add_argument("--start", type=float)
    bb.add_argument("--stop", type=float)
    bb.add_argument("--toys", type=int)
    bb.add_argument("--seed", type=int)
    bb.add_argument("--applicability")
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
    applicability = _core()[0]
    try:
        try:
            out = {"fit": run_fit, "stack": run_stack, "scan": run_scan,
                   "bayesian-blocks": run_bayesian_blocks}[args.cmd](args)
        except applicability.DeclarationMissing as exc:
            print(json.dumps({"status": "incomplete", "label": LABEL,
                              "incomplete_reasons": ["applicability-declaration-missing"], "error": str(exc)}, indent=1))
            return 3
    except (PointSourceError, applicability.ApplicabilityError) as exc:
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

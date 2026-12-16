#!/usr/bin/env python3
"""The g4sim evaluator of the simulator calibration workflow (Part B sections 6.3, 6.6, 7.1, 11.4; phase 3, WP-B): the
section 7.1 interface for g4sim-backed problems, over the products of g4sim runs (`cells.csv`, `primaries.csv`) and the
three g4sim specifications with `response-pipeline/1`. No Geant4 runs here: resimulation is requested (run cards) through
ask/tell and the products are told back.

  g4sim_simcal_eval.py evaluate --plan PLAN.json --theta THETA.json [--batch NAME]
  g4sim_simcal_eval.py ask      --plan PLAN.json --points POINTS.json --state STATE.json --series S --study S
                               --events N [--use design] [--ensemble surrogate] [--out DIR]
  g4sim_simcal_eval.py tell     --state STATE.json --point ID --run-id RUN_ID --parts BATCH.json [BATCH.json ...]
  g4sim_simcal_eval.py digi-assess --plan PLAN.json --contract CONTRACT.json --batch NAME --evaluations N
                               [--threshold-core-min M] [--apply OUT_PLAN.json]
Output: one JSON object with a status key; exit 0 ok, 2 rejected (bad input), 3 incomplete (a resimulation is needed).

Methods (derived from the binding of each theta, section 11.4 Table 2; outside to inside, section 6.5):
- source of the request (node 0): analytic reweighting with `source-density/1`, w = p_theta(E) / q(E) of the primary;
- Birks k_B of a detector-spec material: deterministic rerun from `edep_by_dedx_class` (no event weights, D75), each
  class's deposit times 1 / (1 + k_B x_c), with `g4sim_simulate.reweighting_bound` reported; with downstream
  scintillation, E^L and E^S of `edep_visible_ly_split` scale by the volume's visible-energy ratio (the split stays the
  nominal k_B's, the section 5.4 approximation: `kB-split-nominal`, P0 at the k_B extremes);
- response-pipeline/1 and condition-snapshot/1 values: re-digitization through `core/simulation/digitize.py` on the
  `g4sim-digi-job/1` path (job built by `design_g4sim.job_from_documents`, run_seed = logical_run_seed, replica = 0), the
  same Geant4 events and Philox keys at every theta (common random numbers, section 6.6);
- a PDE under the split of section 6.7 (spec `pde`: {parameter, route 2_1 | 1, component, nominal}): the job's
  efficiencies p eps_c of the efficiency-1 map (route 2_1), or the per-photon thinning nested in p (route 1); route 3
  ({route 3, photons, primaries (the efficiency-1 mapping run's CSV files), centre_mm, table, parameter and pointer
  /pde/table/value/<k> when a table value is theta}): sum_i PDE(E_i)/n_b and the PDE-weighted transit; all by
  `core/simcal/pde_split.py`;
- any other detector-spec, run-card or request field: resimulation (`g4sim_run`), requested by ask.
The detector-spec Birks constant stays nominal (g4sim_run refuses a read-back difference, section 11.4)."""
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
import hashlib
import json
import math
import os
import platform
import random
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

try:  # NumPy (and the engine, which needs it) is reported by main() as a missing dependency (exit 3)
    import numpy as np

    import g4sim_simulate as simulate
    from core.simcal import design_g4sim as DG
    from core.simcal import evaluator as engine_evaluator
    from core.simcal import pde_split
    from core.simcal import io as calib_io
    from core.simcal import reweight, toy
    from core.canonical import canonical_sha256
    from core import hostcaps
    from core.simulation import conditions, digitize, efficiency_map, response, rng, source_density
    import scipy
    from scipy import stats
    MISSING = None
except ImportError as _exc:
    MISSING = _exc.name or "numpy"

KIND = "g4sim"
STATE_SCHEMA = "g4sim-simcal-eval-state/1"
QUANTITIES = ("primary_energy", "edep_visible", "photoelectrons", "charge", "code", "photon_hits", "cherenkov_angle",
              "ring_radius")
PHOTON_QUANTITIES = ("photon_hits", "cherenkov_angle", "ring_radius")
COUPLINGS = ("quantile", "g4sim")
DIGITIZED = ("photoelectrons", "charge", "code")
DIGITIZERS = ("python", "g4sim_digi")      # plan["evaluator"]["digitizer"] (task g4sim-digi; D-3: a plan item, in kappa)
DIGI_BIN_ENV = "HEP_G4SIM_DIGI_BIN"         # the g4sim_digi executable, located only by this variable
RESIMULATION_DOCUMENTS = ("detector", "run", "request")


class ResimulationRequired(LookupError):
    """theta needs a Geant4 run that has not been told: the caller asks (exit 3, incomplete)."""

    def __init__(self, message: str, parameters=()):
        super().__init__(message)
        self.parameters = list(parameters)


def method_of(binding: dict) -> str:
    """The method a binding implies (section 11.4 Table 2)."""
    doc, ptr = binding["document"], binding["pointer"]
    if doc == "request" and ptr.startswith("/source/"):
        return "analytic-reweighting"
    if doc == "detector" and ptr.endswith("/birks_mm_per_MeV"):
        return "rerun"
    if doc in ("pipeline", "conditions"):
        return "re-digitization"
    if doc in RESIMULATION_DOCUMENTS:
        return "resimulation"
    raise DG.CheckError("binding.document", f"unknown document {doc!r}")


# ------------------------------------------------------------------ products of a g4sim run
def batch_tables(batch: dict, scorers: dict) -> dict:
    """Per-event tables of one batch (one interval of Geant4 events): primaries {event: E}, dedx {(event, volume): [(class,
    E)]}, split rows (event, volume, bin, E^L, E^S, n^L) from cells.csv (bin 2b holds E^L_b with n^L_b summands, 2b + 1
    holds E^S_b; bin -1 is the direct sum)."""
    first, n = int(batch["first_event"]), int(batch["events"])
    prim = {int(r[0]): float(r[1]) for r in batch.get("primaries", [])}
    direction = {int(r[0]): np.array([float(x) for x in r[5:8]]) for r in batch.get("primaries", []) if len(r) >= 8}
    photons: dict = {}
    for r in batch.get("photons", []):       # photons.csv (S7): event, scorer, volume, arrival, transit, energy eV,
        event = int(r[0])                    # emission point (3), arrival direction (3), parent track
        if not first <= event < first + n:
            raise DG.CheckError("batch.event", f"photon of event {event} is outside the batch [{first}, +{n})")
        photons.setdefault(event, []).append((str(r[1]), int(r[2]), np.array([float(x) for x in r[9:12]])))
    dedx: dict = {}
    split: dict = {}
    for r in batch.get("cells", []):
        event, scorer, volume, b = int(r[0]), str(r[1]), int(r[2]), int(r[3])
        if not first <= event < first + n:
            raise DG.CheckError("batch.event", f"event {event} is outside the batch [{first}, +{n})")
        if b < 0:
            continue
        if scorer == scorers.get("dedx"):
            dedx.setdefault((event, volume), []).append((b, float(r[4])))
        elif scorer == scorers.get("split"):
            row = split.setdefault((event, volume, b // 2), [0.0, 0.0, 0])
            if b % 2 == 0:
                row[0], row[2] = float(r[4]), int(r[5])
            else:
                row[1] = float(r[4])
    return {"first": first, "n": n, "primaries": prim, "directions": direction, "photons": photons, "dedx": dedx,
            "split": [(e, v, b, L, S, k) for (e, v, b), (L, S, k) in sorted(split.items())]}


def merge_parts(parts: list) -> dict:
    """One member from runs on disjoint first_event ranges (array tasks, section 7.1): one logical_run_seed, ranges that
    are disjoint and contiguous; rows are per event, so the merge is their union."""
    if not parts:
        raise DG.CheckError("batch.parts", "no parts")
    seed = {int(p["logical_run_seed"]) for p in parts}
    if len(seed) != 1:
        raise DG.CheckError("batch.parts", f"parts of one member share one logical_run_seed, not {sorted(seed)}")
    ps = sorted(parts, key=lambda p: int(p["first_event"]))
    for a, b in zip(ps, ps[1:]):
        if int(a["first_event"]) + int(a["events"]) != int(b["first_event"]):
            raise DG.CheckError("batch.parts", "the parts' event ranges must be disjoint and contiguous")
    photons = [r for p in ps for r in p.get("photons", [])]        # photons.csv (S7) of optical runs, kept
    return {"logical_run_seed": seed.pop(), "first_event": int(ps[0]["first_event"]),
            "events": sum(int(p["events"]) for p in ps), "cells": [r for p in ps for r in p.get("cells", [])],
            "primaries": [r for p in ps for r in p.get("primaries", [])], **({"photons": photons} if photons else {}),
            **({"point": ps[0]["point"]} if "point" in ps[0] else {})}


class TableView:
    """NumPy columns of one batch_tables result, kept next to it and never inside it (WP2 of task g4sim-digi): the
    batch's event numbers, their positions, the primary energies per event, and the (event, volume) keys of the
    edep_by_dedx_class rows with the class geometry Birks needs. Read-only: every array is unwriteable."""

    def __init__(self, tab: dict):
        self.tab = tab                                       # held by reference (the cache key is the batch object)
        self.first, self.n = tab["first"], tab["n"]
        self.events = _frozen(np.arange(self.first, self.first + self.n))
        self.primaries = _frozen(np.array([tab["primaries"].get(int(e), np.nan) for e in self.events]))
        self._rows = None                                    # one slot: (rows, columns) of the last channel rows
        self._dedx = None                                    # the edep_by_dedx_class rows as columns (on first use)
        self._birks: list = []                               # two slots: (k_B, (reweighted, bound)) per (event, volume)
        self._typed = None

    def dedx_typed(self) -> bool:
        if self._typed is None:
            self._typed = all(type(n) is int and type(e) is float for rows in self.tab["dedx"].values()
                              for n, e in rows)
        return self._typed

    def birks(self, kb):
        """{(event, volume): g4sim_simulate.reweighted(rows, kb)} and {(event, volume): reweighting_bound(rows, kb)},
        the same numbers: each term by the same IEEE operations in the same order on the class geometry class_x gives
        (+ - x / sqrt only), and each (event, volume)'s terms summed by math.fsum."""
        for k, out in self._birks:
            if k == kb and type(k) is type(kb):
                return out
        if self._dedx is None:
            keys, numbers, energy, size = [], [], [], []
            for key, rows in self.tab["dedx"].items():
                keys.append(key)
                size.append(len(rows))
                for number, e in rows:
                    numbers.append(number)
                    energy.append(e)
            geometry = {c: simulate.class_x(c) for c in set(numbers)}
            low = np.array([geometry[c][1] for c in numbers], dtype=np.float64)
            high = np.array([geometry[c][2] for c in numbers], dtype=np.float64)
            zero = np.array([geometry[c][0] == "zero_length" for c in numbers], dtype=bool)
            ends = np.cumsum([0] + size)
            self._dedx = (keys, np.array(energy, dtype=np.float64), low, high, zero, ends.tolist())
        keys, energy, low, high, zero, ends = self._dedx
        rw = np.where(zero, energy, energy / (1 + kb * np.sqrt(low * high))).tolist()
        bd = np.where(zero, 0.0, energy * kb * (high - low) / (1 + kb * low)).tolist()
        out = ({k: math.fsum(rw[a:b]) for k, a, b in zip(keys, ends, ends[1:])},
               {k: math.fsum(bd[a:b]) for k, a, b in zip(keys, ends, ends[1:])})
        self._birks = (self._birks + [(kb, out)])[-2:]
        return out

    def standard(self, events) -> bool:
        """True when `events` are this batch's events in order (what _observe passes)."""
        return events is self.events or (len(events) == self.n and (self.n == 0 or (
            int(events[0]) == self.first and np.array_equal(events, self.events))))

    def row_columns(self, rows):
        """(position, volume, channel, {column: float values}) of channel rows (event, volume, channel, photoelectrons,
        charge, code), None read as 0.0, every value converted by float() as the per-row loop did; None when a row is
        not of that form (the caller then takes the per-row loop)."""
        if rows is None:
            return None
        if self._rows is not None and self._rows[0] is rows:
            return self._rows[1]
        cols = None
        if rows:
            ev, vol, ch, pe, q, code = (np.array(c) for c in zip(*rows))
            if ev.dtype.kind == vol.dtype.kind == ch.dtype.kind == "i":
                pos = ev - self.first
                if pos.min() >= 0 and pos.max() < self.n:
                    vals = {}
                    for k, c in ((3, pe), (4, q), (5, code)):
                        if c.dtype.kind not in "if":
                            c = np.array([0.0 if v is None else float(v) for v in c.tolist()])
                        vals[k] = c.astype(np.float64)
                    cols = (pos, vol, ch, vals)
        else:
            cols = (np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros(0, np.int64),
                    {k: np.zeros(0) for k in (3, 4, 5)})
        self._rows = (rows, cols)
        return cols


def _frozen(a):
    a.flags.writeable = False
    return a


def _members(column, allowed: set):
    """The rows whose value is in `allowed`, by Python's `in` on the column's distinct values."""
    keep = [u for u in np.unique(column).tolist() if u in allowed]
    return np.isin(column, keep)


def read_csv_rows(path: Path) -> list:
    with path.open(encoding="utf-8", newline="") as fh:
        return [row for row in csv.reader(fh) if row and not row[0].startswith("#") and row[0] != "event"]


def photon_values(o: dict, tab: dict, events) -> np.ndarray:
    """Per-event values from photons.csv (g4sim S7, full optical tracking), the detected photons of the observable's
    scorer (o['scorer']) and volumes: `photon_hits`, their number; `cherenkov_angle`, the mean angle between each
    photon's arrival direction and the axis (o['axis'], else the event's primary direction from primaries.csv);
    `ring_radius`, the mean of expansion_mm x tan(angle), the radius on a detection plane at distance o['expansion_mm']
    from the emission (a direct ring: photons no surface turned; o['max_angle_rad'] drops wider ones, e.g. reflected).
    An event without a photon has no angle or radius (NaN: it does not enter the functional)."""
    q = o["quantity"]
    vols = set(o["volumes"]) if o.get("volumes") is not None else None
    scorer = o.get("scorer")
    cut = float(o.get("max_angle_rad", np.pi))
    if q == "ring_radius" and not float(o.get("expansion_mm", 0.0)) > 0:
        raise DG.CheckError("evaluator.observable", f"{o['name']}: ring_radius needs a positive expansion_mm")
    out = np.full(len(events), np.nan if q != "photon_hits" else 0.0)
    fixed = np.asarray(o["axis"], float) if o.get("axis") is not None else None
    for i, e in enumerate(events):
        hits = [d for s, v, d in tab["photons"].get(int(e), []) if (scorer is None or s == scorer)
                and (vols is None or v in vols)]
        if q == "photon_hits":
            out[i] = len(hits)
            continue
        if not hits:
            continue
        axis = fixed if fixed is not None else tab["directions"].get(int(e))
        if axis is None:
            raise DG.CheckError("evaluator.observable", f"{o['name']}: event {e} has no primary direction or axis")
        axis = axis / np.linalg.norm(axis)
        ang = [float(np.arccos(np.clip(d @ axis / np.linalg.norm(d), -1.0, 1.0))) for d in hits]
        ang = [a for a in ang if a <= cut]
        if q == "cherenkov_angle" and ang:
            out[i] = float(np.mean(ang))
        elif q == "ring_radius":
            ang = [a for a in ang if a < np.pi / 2]
            if ang:
                out[i] = float(np.mean(float(o["expansion_mm"]) * np.tan(ang)))
    return out


# ------------------------------------------------------------------ re-digitization coupled across theta
def quantile_counts(left, U, P):
    """The channel counts K (bins x channels, int64) of the quantile coupling, from N_b (`left`, int64), the channel
    uniforms U and the efficiencies P (float64, bins x channels): the conditional binomials of the multinomial by
    scipy's binomial quantile function, q = clip(P / rest, 0, 1) with q = 0 where rest <= 0, rest updated by sequential
    float subtraction, k = 0 unless left > 0 and q > 0, NaN as 0, then k = min(k, left). The one copy of this step,
    shared by coupled_digitize and the g4sim_digi hybrid (task g4sim-digi WP1b item 2)."""
    count = P.shape[1]
    rest = np.ones(len(left))
    K = np.zeros((len(left), count), dtype=np.int64)
    for c in range(count):
        q = np.clip(np.divide(P[:, c], rest, out=np.zeros_like(rest), where=rest > 0), 0.0, 1.0)
        k = np.where((left > 0) & (q > 0), stats.binom.ppf(U[:, c], left, q), 0.0)
        K[:, c] = np.minimum(np.nan_to_num(k, nan=0.0).astype(np.int64), left)
        left = left - K[:, c]
        rest = rest - P[:, c]
    return K


def coupled_digitize(job: dict, rows: list) -> list:
    """The channel rows of digitize.digitize (event, volume, channel index, photoelectrons, charge, code) with the
    multinomial of each bin drawn by a quantile coupling, so that every draw is monotone in theta for fixed uniforms
    and one more photon moves at most a few channel counts (common random numbers that vary smoothly, section 11.4
    "Re-digitization and common random numbers"); the marginal law is g4sim's exactly.

    Per (event, volume, bin), on g4sim's own sub-stream (the scintillation stage's volume key, counter (event, volume
    ID, bin)), the same for every theta: N_b = response.bin_photons (the same draw as g4sim's: inverse transform below
    a mean of 10, the rounded Gaussian of one Box-Muller group above, both monotone in the mean); then one output group
    per channel c, whose first variate u_c gives k_c = F^-1_Binomial(u_c; N_b - sum_{c'<c} k_c', eps_c / (1 - sum_{c'<c}
    eps_c')), the conditional binomials of a multinomial by their quantile functions. The yield factor, the sensor and
    the electronics stages (with conditions) are g4sim's draws on g4sim's streams (continuous in their parameters).
    g4sim's own multinomial (inverse transform or BTPE, rejection with a theta-dependent number of variates) cannot be
    reproduced by a monotone coupling, so the channel split is not g4sim's realization, only its law. Timing (one time
    per detected photon) is not coupled: a job with timing is refused."""
    digitize.check_job(job)
    if job.get("timing"):
        raise DG.CheckError("evaluator.coupling_timing", "the quantile coupling draws no photon times; use coupling "
                            "g4sim for a job with timing")
    stage, sensor, electronics = job["stage"], job["sensor"], job["electronics"]
    document = {"run_seed": job["run_seed"], "replica": job["replica"]}
    count = len(job["channels"])
    key = rng.volume_key(job["run_seed"], stage["name"], job["replica"])
    grouped: dict = {}
    for event, volume, b, large, small, steps in rows:
        bins = grouped.setdefault((int(event), int(volume)), {})
        if b in bins:
            raise digitize.DigiError("bin-twice", f"event {event}, volume {volume}: bin {b} appears twice")
        bins[b] = (large, small, steps)
    owners, totals, uniforms, effs = [], [], [], []
    for (event, volume), bins in sorted(grouped.items()):
        factor = response.yield_factor(document, event, volume, stage.get("yield_relative_width", 0.0))
        for b in sorted(bins):
            eff = job["efficiencies"].get(str(b))
            if eff is None:
                raise digitize.DigiError("efficiencies", f"bin {b} has no efficiencies")
            stream = rng.SubStream(key, event, volume, b)
            large, small, steps = bins[b]
            totals.append(response.bin_photons(stream, stage["light_yield_per_MeV"], stage["resolution_scale"], large,
                                               small, steps, factor))
            uniforms.append([stream.group()[0] for _ in range(count)])
            effs.append(eff)
            owners.append((event, volume))
    pe: dict = {k: np.zeros(count, dtype=np.int64) for k in grouped}
    if totals:
        K = quantile_counts(np.asarray(totals, dtype=np.int64), np.asarray(uniforms, float), np.asarray(effs, float))
        for i, o in enumerate(owners):
            pe[o] += K[i]
    sensor_key = rng.channel_key(job["run_seed"], job["readout"], sensor["name"], job["replica"])
    electronics_key = rng.channel_key(job["run_seed"], job["readout"], electronics["name"], job["replica"])
    out = []
    for (event, volume) in sorted(grouped):
        for at in range(count):
            cell = volume * count + at
            state = {"gain_factor": 1.0, "dead": False}
            if "conditions" in job:
                time = job["event_time_ns"].get(str(event))
                if time is None:
                    raise digitize.DigiError("event-time", f"event {event} has no time")
                state = conditions.at(job["conditions"], time, {"volume": volume, "channel": at})
            n_pe = int(pe[(event, volume)][at])
            charge = response.sensor_response(rng.SubStream(sensor_key, event, cell), n_pe,
                                              sensor["gain"] * state["gain_factor"], sensor["excess_noise"],
                                              sensor["dark_rate_per_ns"], sensor["gate_ns"])
            code = response.electronics_response(rng.SubStream(electronics_key, event, cell), charge,
                                                 electronics["noise_sigma"], state.get("threshold",
                                                                                       electronics["threshold"]),
                                                 electronics["lsb"], electronics["bits"])
            out.append((event, volume, at, n_pe, charge, None if state["dead"] else code))
    return out


# ------------------------------------------------------------------ g4sim_digi (task g4sim-digi WP1a)
def digitizer_binary() -> str:
    """The g4sim_digi executable named by HEP_G4SIM_DIGI_BIN (never a plan field or a PATH search)."""
    path = os.environ.get(DIGI_BIN_ENV)
    if not path or not os.path.isfile(path) or not os.access(path, os.X_OK | os.R_OK):
        raise DG.CheckError("evaluator.digitizer_binary", f"{DIGI_BIN_ENV} names no executable g4sim_digi "
                            f"({path!r})")
    return path


def eligible_job(job: dict, rows: list, route: str | None = None) -> dict:
    """The canonical job for g4sim_digi, after Python's own checks in the run order (WP1a item 3): check_job (raises
    as the Python reference would), eligibility and job_with_keys and the canonical job (digitize.canonical_job, the
    one copy of the rules), and the bin rows (digitize.canonical_bins); evaluator.digitizer_ineligible otherwise. A job
    with conditions comes back with the marker conditions_table still None: conditions_table() builds its side table."""
    digitize.check_job(job)
    doc, reasons = digitize.canonical_job(digitize.job_with_keys(job), route=route)
    reasons = reasons + digitize.canonical_bins(rows)
    if reasons:
        raise DG.CheckError("evaluator.digitizer_ineligible", "this call's job cannot run in g4sim_digi: "
                            + "; ".join(reasons[:5]))
    return doc


def conditions_table(job: dict, rows: list, token: str | None = None) -> tuple:
    """(marker, text): the side table of a conditions job for g4sim_digi --conditions (task g4sim-digi WP3 item 2), and
    the canonical job's marker conditions_table {id, cells, bytes} that matches it. Python resolves the snapshot exactly
    as digitize.digitize and coupled_digitize do, so C++ parses no snapshot and no event time (epoch ns beyond 2^53):

      line 1             the id, a fresh random token per call (secrets.token_hex(16)), also in the marker
      e,EVENT,SEGMENT    the event's IOV segment (the index of the IOV that covers its time, by exact comparisons)
      c,SEGMENT,VOLUME,CHANNEL,GAIN,THRESHOLD,DEAD   gain = sensor gain * gain_factor and the threshold as float.hex(),
                         dead 0 or 1

    Only the (event, volume) pairs with bin rows are looked up, in Python's (event, volume, channel) order, an event's
    segment at its first cell; the first problem in that order decides. What conditions.at or forming gain * gain_factor
    raises (no-iov, a missing event time, a TypeError) propagates: the caller applies the error rule (the Python
    reference's exception, or evaluator.digitizer_divergence), and C++ does not run. A gain or threshold that is not an
    int or float, is a bool, or fails WP1a item 3's bounds (or a threshold below 0) is a refusal:
    evaluator.digitizer_ineligible, whether or not Python would raise."""
    snapshot, times = job["conditions"], job["event_time_ns"]
    sensor, electronics = job["sensor"], job["electronics"]
    count = len(job["channels"])
    pairs = sorted({(e, v) for e, v, *_ in rows})
    segments: dict = {}
    cells: dict = {}
    for event, volume in pairs:
        for at in range(count):
            time = times.get(str(event))
            if time is None:
                raise digitize.DigiError("event-time", f"event {event} has no time")
            state = conditions.at(snapshot, time, {"volume": volume, "channel": at})
            if event not in segments:
                segments[event] = next(k for k, iov in enumerate(snapshot["iovs"])
                                       if iov["start_ns"] <= time < iov["end_ns"])
            key = (segments[event], volume, at)
            if key in cells:
                continue
            gain = sensor["gain"] * state["gain_factor"]
            threshold = state.get("threshold", electronics["threshold"])
            reasons = (digitize.real_field(gain, f"conditions gain of volume {volume}, channel {at}")
                       + digitize.real_field(threshold, f"conditions threshold of volume {volume}, channel {at}"))
            if not reasons and threshold < 0:
                reasons.append(f"conditions threshold of volume {volume}, channel {at}: below 0 (code -1 collision)")
            if reasons:
                raise DG.CheckError("evaluator.digitizer_ineligible", "this call's job cannot run in g4sim_digi: "
                                    + "; ".join(reasons))
            cells[key] = f"c,{key[0]},{volume},{at},{float(gain).hex()},{float(threshold).hex()},{int(bool(state['dead']))}\n"
    token = token or secrets.token_hex(16)
    text = token + "\n" + "".join(f"e,{e},{k}\n" for e, k in segments.items()) + "".join(cells.values())
    return {"id": token, "cells": len(cells), "bytes": len(text.encode("ascii"))}, text


def _write_table(folder: Path, table: str | None) -> list:
    """The --conditions argument for a side table written into the call's folder ([] without one)."""
    if table is None:
        return []
    path = folder / "conditions.txt"
    path.write_bytes(table.encode("ascii"))
    return ["--conditions", str(path)]


def _write_bins(path: Path, rows: list) -> None:
    with path.open("w", encoding="ascii") as fh:
        fh.writelines(f"{e},{v},{b},{L.hex()},{S.hex()},{n}\n" for e, v, b, L, S, n in rows)


def _channel_rows(path: Path, expected: int) -> list | None:
    """g4sim_digi's CHANNELS file as digitize.digitize's channel rows, or None if it is missing, malformed or does not
    hold `expected` rows."""
    if not path.is_file():
        return None
    lines = [ln.split(",") for ln in path.read_text(encoding="ascii").splitlines() if ln]
    if len(lines) != expected:
        return None
    try:
        return [(int(e), int(v), int(c), int(n), digitize.from_bits(q), None if int(code) == -1 else int(code))
                for e, v, c, n, q, code in lines]
    except ValueError:
        return None


def run_g4sim_digi(binary: str, doc: dict, rows: list, channels: int, table: str | None = None) -> list | None:
    """g4sim_digi --no-times on the canonical job: the channel rows (event, volume, channel, photoelectrons, charge,
    code or None) in digitize.digitize's order, or None when it exits nonzero, is killed, or writes the wrong number of
    rows (the caller applies the error rule). A fresh temporary folder per call; `table`, the conditions side table of
    a job with the marker conditions_table (conditions_table()), goes with --conditions."""
    with tempfile.TemporaryDirectory(prefix="g4sim-digi-") as folder:
        jp, bp, cp = (Path(folder) / n for n in ("job.json", "bins.csv", "channels.csv"))
        jp.write_text(json.dumps(doc, allow_nan=False), encoding="utf-8")
        _write_bins(bp, rows)
        done = subprocess.run([binary, "--no-times", *_write_table(Path(folder), table), str(jp), str(bp), str(cp)],
                              capture_output=True, text=True, check=False)
        if done.returncode != 0:
            return None
        return _channel_rows(cp, len({(e, v) for e, v, *_ in rows}) * channels)


INT64_MAX = 2 ** 63 - 1
DRAWS_SCHEMA = "g4sim-digi-quantile-draws/1"      # mode 1's header (g4sim_digi --quantile-draws)
PHOTOELECTRONS_SCHEMA = "g4sim-digi-quantile-pe/1"  # mode 2's input header (g4sim_digi --quantile-channels)


def _exchange_sums(K, starts) -> np.ndarray | None:
    """Per (event, volume) group (rows from each of `starts` to the next) the per-channel sums of K, or None when one
    leaves int64. coupled_digitize adds with `pe[o] += K[i]`, which would wrap silently; the hybrid checks the exact sum
    instead (WP1a item 9), and a sum outside int64 takes the error rule as a C++ failure does."""
    sums = np.add.reduceat(K, starts, axis=0)
    bound = np.add.reduceat(np.abs(K.astype(float)), starts, axis=0)     # far from 2^63: no int64 sum can have wrapped
    ends = list(starts[1:]) + [len(K)]
    for g, c in zip(*np.nonzero(bound >= 2.0 ** 62)):
        exact = sum(int(x) for x in K[starts[g]:ends[g], c])
        if not -INT64_MAX - 1 <= exact <= INT64_MAX:
            return None
    return sums


def run_quantile_hybrid(binary: str, doc: dict, job: dict, rows: list, table: str | None = None) -> list | None:
    """Coupling quantile through g4sim_digi (task g4sim-digi WP1b): mode 1 (--quantile-draws) draws per bin N_b and the
    channel uniforms on coupled_digitize's sub-streams; Python's step computes the counts with scipy's binomial quantile
    function (quantile_counts, the one copy) and sums them per (event, volume) and channel, range-checked; mode 2
    (--quantile-channels) runs the sensor and the electronics. The files are binary (int64, float64, little-endian) in a
    fresh temporary folder, each checked against its header. Returns coupled_digitize's channel rows, or None on any
    failure of the binary, of an exchange file, or of the Python step (the caller applies the error rule). `doc` is
    the canonical job, `job` the original (its efficiencies are those coupled_digitize reads); `table` the conditions
    side table, given to both modes with --conditions."""
    count = len(job["channels"])
    with tempfile.TemporaryDirectory(prefix="g4sim-digi-") as scratch:
        folder = Path(scratch)
        jp, bp, hp, np_, up = (folder / n for n in ("job.json", "bins.csv", "draws.json", "photons.i8", "uniforms.f8"))
        jp.write_text(json.dumps(doc, allow_nan=False), encoding="utf-8")
        _write_bins(bp, rows)
        conditions_option = _write_table(folder, table)
        done = subprocess.run([binary, "--quantile-draws", *conditions_option, str(jp), str(bp), str(hp), str(np_), str(up)],
                              capture_output=True, text=True, check=False)
        if done.returncode != 0:
            return None
        n = len(rows)
        try:
            header = json.loads(hp.read_text(encoding="utf-8"))
            if (header.get("schema") != DRAWS_SCHEMA or header.get("bins") != n or header.get("channels") != count
                    or header.get("photons_bytes") != 8 * n or header.get("uniforms_bytes") != 8 * n * count
                    or np_.stat().st_size != 8 * n or up.stat().st_size != 8 * n * count):
                return None
            totals = np.fromfile(np_, dtype="<i8").astype(np.int64)
            U = np.fromfile(up, dtype="<f8").astype(np.float64).reshape(n, count)
            ev = np.array([r[:3] for r in rows], dtype=np.int64).reshape(n, 3)
            order = np.lexsort((ev[:, 2], ev[:, 1], ev[:, 0]))             # g4sim_digi's (and Python's sorted) order
            ev = ev[order]
            if n:
                bins, at = np.unique(ev[:, 2], return_inverse=True)
                P = np.asarray([job["efficiencies"][str(int(b))] for b in bins], float)[at]
                K = quantile_counts(totals, U, P)
                starts = np.flatnonzero(np.r_[True, np.any(ev[1:, :2] != ev[:-1, :2], axis=1)])
                pe = _exchange_sums(K, starts)
                if pe is None:
                    return None
            else:
                pe = np.zeros((0, count), dtype=np.int64)
        except Exception:  # noqa: BLE001 - any failure of the exchange or of the Python step takes the error rule
            return None
        pairs = len(pe)
        ph, pp, cp = folder / "pe.json", folder / "pe.i8", folder / "channels.csv"
        ph.write_text(json.dumps({"schema": PHOTOELECTRONS_SCHEMA, "order": ["event", "volume", "channel"], "pairs": pairs,
                                  "channels": count, "bytes": 8 * pairs * count}), encoding="utf-8")
        np.ascontiguousarray(pe, dtype="<i8").tofile(pp)
        done = subprocess.run([binary, "--quantile-channels", *conditions_option, str(jp), str(bp), str(ph), str(pp), str(cp)],
                              capture_output=True, text=True, check=False)
        if done.returncode != 0:
            return None
        return _channel_rows(cp, pairs * count)


def digitize_with_g4sim_digi(job: dict, rows: list, coupling: str = "g4sim", binary: str | None = None,
                             route: str | None = None) -> list:
    """One call of the C++ digitization (task g4sim-digi WP1a, WP1b, WP3), with the job and rows that
    digitize.digitize (coupling g4sim) or coupled_digitize (coupling quantile) would take: Python's checks and the
    canonical job first (eligible_job; coupling quantile refuses a job with timing as coupled_digitize does), then for
    a job with conditions the side table (conditions_table), then g4sim_digi or the quantile hybrid. On any failure,
    and when the side table's build raises, the Python reference runs on the same input: its exception is raised, or
    evaluator.digitizer_divergence when it gives a value (never its output: one implementation per plan)."""
    reference = coupled_digitize if coupling == "quantile" else digitize.digitize
    if coupling == "quantile":
        digitize.check_job(job)
        if job.get("timing"):
            raise DG.CheckError("evaluator.coupling_timing", "the quantile coupling draws no photon times; use coupling "
                                "g4sim for a job with timing")
    doc, table = eligible_job(job, rows, route), None
    if "conditions" in job:
        try:
            marker, table = conditions_table(job, rows)
        except DG.CheckError as exc:
            if exc.code == "evaluator.digitizer_ineligible":
                raise
            marker = None
        except Exception:  # noqa: BLE001 - what Python's lookup raises: the error rule decides
            marker = None
        if marker is None:
            reference(job, rows)                              # raises Python's error, if Python has one
            raise DG.CheckError("evaluator.digitizer_divergence", "the conditions side table could not be built "
                                "where the Python reference gives a value")
        doc = {**doc, "conditions_table": marker}
    if coupling == "quantile":
        out = run_quantile_hybrid(binary or digitizer_binary(), doc, job, rows, table)
    else:
        out = run_g4sim_digi(binary or digitizer_binary(), doc, rows, len(job["channels"]), table)
    if out is None:
        reference(job, rows)                                  # raises Python's error, if Python has one
        raise DG.CheckError("evaluator.digitizer_divergence", "g4sim_digi failed where the Python reference gives "
                            "a value (a class C++ refuses by design, or a defect)")
    return out


def check_digitizer(spec: dict) -> None:
    """evaluator.digitizer is python or g4sim_digi when present (WP5 item 1): any other value (a typo, another type,
    null) is evaluator.digitizer_unknown, never python."""
    if "digitizer" in spec and not DG.known_digitizer(spec["digitizer"]):
        raise DG.CheckError("evaluator.digitizer_unknown", f"evaluator.digitizer {spec['digitizer']!r} is one of "
                            f"{DIGITIZERS}")


# ------------------------------------------------------------------ build identity, G5 and the self-check (WP5)
ASSETS = Path(__file__).resolve().parent
G5_FILE = ASSETS / "g4sim_digi" / "g5_confirmed.txt"     # outside sources.txt and the self-check key (rule 8)


def _g5_confirmed() -> str:
    try:
        return G5_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


# The source hash the maintainer confirmed G5 for, read from g5_confirmed.txt (empty until G5 is recorded). The one
# test hook: tests set this module attribute after importing the module; no variable, plan field or flag reaches it.
G5_CONFIRMED_SOURCE_SHA256 = _g5_confirmed()
# The hosts on which g4sim_digi is validated bit-identical to Python: Linux x86_64. CPython's math.lgamma is its own
# algorithm, which g4sim_digi follows; where CPython is compiled with fused multiply-adds (measured: Python 3.13 on
# macOS arm64, Apple clang) math.lgamma differs from that algorithm in its last bit, and PTRS can accept another count
# (VALIDATION G4SIM-DIGI-PLATFORM). Other hosts are not validated: build() refuses g4sim_digi there and digi-assess
# finds it ineligible.
VALIDATED_PLATFORMS = (("Linux", "x86_64"),)


def host_platform() -> tuple:
    return platform.system(), platform.machine()


def platform_reason() -> str | None:
    """None on a validated host; otherwise why g4sim_digi cannot run here."""
    system, machine = host_platform()
    if (system, machine) in VALIDATED_PLATFORMS:
        return None
    return (f"host {system} {machine}: g4sim_digi is validated bit-identical to Python only on Linux x86_64 (on other "
            "hosts Python's math.lgamma may be compiled with fused multiply-adds and differ from the algorithm "
            "g4sim_digi follows)")
CPP_COUPLINGS = ("g4sim", "quantile")   # couplings g4sim_digi runs (quantile through the WP1b hybrid)
SLICE_EVENTS = 2000               # the plan part of the self-check and the digi-assess measurement: the first events
SELF_CHECK_SCHEMA = "g4sim-digi-self-check/1"
HOST_KEY_FILES = ("core/simulation/rng.py", "core/simulation/response.py", "core/simulation/digitize.py",
                  "core/simulation/conditions.py", "core/simulation/efficiency_map.py",
                  "adapters/geant4/assets/g4sim_simcal_eval.py")       # relative to the plugin root
SQUARE_LITERAL = float.fromhex("0x1.83e0b101c793ep+0")   # x ** 2 != x * x on glibc (WP1a item 5)
# The exceptions a digitization can raise on bad input (WP5 item 3): a self-check or assessment that meets one fails
# or is rejected, naming it; anything else is a defect and keeps its traceback.
DIGI_ERRORS = (DG.CheckError, digitize.DigiError, source_density.SourceError, efficiency_map.MapError, rng.RngError,
               response.ResponseError, conditions.ConditionError, ArithmeticError, ValueError, TypeError,
               AttributeError, KeyError, IndexError) if MISSING is None else ()


def file_sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


_BINARY_SHA: dict = {}


def binary_sha256(path: str) -> str:
    """The SHA-256 of the g4sim_digi binary, kept per (path, size, mtime)."""
    st = os.stat(path)
    key = (str(path), st.st_size, st.st_mtime_ns)
    if key not in _BINARY_SHA:
        _BINARY_SHA[key] = file_sha256(path)
    return _BINARY_SHA[key]


def source_paths(assets: Path = ASSETS) -> list:
    """The files of g4sim_digi/sources.txt, relative to adapters/geant4/assets/ (# starts a comment line)."""
    lines = (assets / "g4sim_digi" / "sources.txt").read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line and not line.startswith("#")]


def source_sha256(assets: Path = ASSETS) -> str:
    """The source hash of g4sim_digi (WP1a item 2): one line "<sha256>  <path>\\n" per file of sources.txt, sorted by
    path in code-point order, concatenated with no separator; the lowercase hex SHA-256 of that text (CMakeLists.txt
    computes the same)."""
    text = "".join(f"{file_sha256(assets / p)}  {p}\n" for p in sorted(source_paths(assets)))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def binary_identity(binary: str) -> dict:
    """What `g4sim_digi --source-sha256` reports ({source_sha256, compiler, compiler_version, fp_contract}), or
    {"error": ...} when it does not report it."""
    try:
        done = subprocess.run([binary, "--source-sha256"], capture_output=True, text=True, timeout=60, check=False)
        found = json.loads(done.stdout.splitlines()[0]) if done.returncode == 0 and done.stdout.strip() else None
    except (OSError, subprocess.SubprocessError, ValueError, IndexError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    if not isinstance(found, dict):
        return {"error": f"--source-sha256 exited {done.returncode} without its JSON line"}
    return found


def identity_check(binary: str) -> dict:
    """The build identity of WP1a item 2: the binary's source hash is the checkout's and its FP contraction is
    declared off; "unset" and "unknown" (a plain build, another compiler) count as stale. Never cached."""
    found = binary_identity(binary)
    want = source_sha256()
    out = {"reported": found, "checkout_source_sha256": want}
    if "error" in found:
        return {**out, "passed": False, "reason": f"stale binary: {found['error']}"}
    if found.get("source_sha256") != want:
        return {**out, "passed": False, "reason": f"stale binary: its source hash {found.get('source_sha256')!r} is "
                f"not this checkout's {want}"}
    if found.get("fp_contract") != "off":
        return {**out, "passed": False, "reason": f"stale binary: fp_contract {found.get('fp_contract')!r}, not off"}
    return {**out, "passed": True, "reason": None}


def _cpu_model() -> str:
    try:
        with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.lower().startswith(("model name", "hardware", "cpu model")):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def host_key(binary: str) -> dict:
    """The key of the host part's cached verdict (WP5 item 4): host name, CPU model, libc, the binary's SHA-256, the
    Python, SciPy and NumPy versions, and the SHA-256 of the Python reference's files and of this module."""
    return {"schema": SELF_CHECK_SCHEMA, "hostname": socket.gethostname(), "cpu_model": _cpu_model(),
            "libc": list(platform.libc_ver()), "binary_sha256": binary_sha256(binary),
            "python": sys.version, "scipy": scipy.__version__, "numpy": np.__version__,
            "files": {rel: file_sha256(ROOT / rel) for rel in HOST_KEY_FILES}}


def square_values(scale: float = 1.0, high: float = 3.0, count: int = 2, seed: int = 20261124,
                  tries: int = 200000) -> list:
    """Values whose square Python's `x ** 2` (libm pow) rounds differently from x * x: the literal of WP1a item 5
    times `scale` (a power of two, so the square's rounding is the literal's), then up to `count` more from a seeded
    search of [0.5, high) (none on a libm whose pow is correctly rounded there)."""
    out = [SQUARE_LITERAL * scale]
    chooser = random.Random(seed)
    for _ in range(tries):
        if len(out) > count:
            break
        x = chooser.uniform(0.5, high)
        if x ** 2 != x * x:
            out.append(x)
    return out


EXPONENTIAL_TIMING = {"decay_ns": 2.1, "rise_ns": 0.5, "transit": {"kind": "exponential", "transit_ns": 1.0}}


def _grid_job(seed: int, channels: int = 4, bins: int = 8, **stage) -> dict:
    """A small analytic job without timing (efficiencies of each bin well below one in sum)."""
    names = [f"c{at}" for at in range(channels)]
    eff = {str(b): [round(0.6 / channels * (1 + (b + at) % 3) / 3, 6) for at in range(channels)] for b in range(bins)}
    return {"schema": digitize.SCHEMA, "run_seed": seed, "replica": 0, "readout": "bar", "channels": names,
            "stage": {"name": "scintillation", "light_yield_per_MeV": 100.0, "resolution_scale": 0.5, **stage},
            "efficiencies": eff,
            "sensor": {"name": "sensor", "gain": 1.0, "excess_noise": 0.1, "dark_rate_per_ns": 1e-4, "gate_ns": 100.0},
            "electronics": {"name": "electronics", "noise_sigma": 0.5, "threshold": 2.0, "lsb": 0.25, "bits": 12}}


def _grid_rows(events: int, seed: int, volumes=(3, 17), bins: int = 8) -> list:
    chooser = random.Random(seed)
    rows = []
    for event in range(events):
        for volume in volumes:
            for b in sorted(chooser.sample(range(bins), chooser.randint(1, bins))):
                large = 10 ** chooser.uniform(-4, 0.3) if chooser.random() < 0.8 else 0.0
                rows.append((event, volume, b, large, 10 ** chooser.uniform(-5, -1), chooser.randint(0, 60) if large else 0))
    return rows


def _mapped_timing(seed: int, bins=range(8), edges: int = 41) -> dict:
    chooser = random.Random(seed)
    return {"decay_ns": 40.0, "transit": {"kind": "mapped", "edges_ns": [0.25 * k for k in range(edges)],
                                          "counts": {str(b): [chooser.randint(0, 50) for _ in range(edges - 1)]
                                                     for b in bins}}}


def _with(job: dict, section: str, **fields) -> dict:
    return {**job, section: {**job[section], **fields}}


# events of the rs = 1e20 case on which every photon draw lies below 0 (clamped to 0 in both implementations)
CLAMPED_EVENTS = (0, 1, 2, 4)


def host_grid_job() -> list:
    """The host part's fixed grid on the `job` path (digitize.digitize against g4sim_digi --no-times on the canonical
    job): only eligible jobs on which both implementations succeed (WP5 item 4). One job per regime of Validation WP1a
    "Physics and options", the fixed-grid cases of WP1a item 5 that succeed in both with the CMake build, and a float
    resolution_scale and yield_relative_width from the squares search. Each case names what it covers."""
    cases = []

    def add(name, covers, job, rows):
        cases.append({"name": name, "path": "job", "covers": tuple(covers), "job": job, "rows": rows})
    means = (0.0, 1e-3, 2.5, 9.999999999999998, 10.0, 10.000000000000002, 10.5, 29.9, 30.0, 31.0, 1e3, 1e5)
    regimes = [(event, 3 + at, at % 8, mean / 100.0, 0.0, 7) for event in range(3) for at, mean in enumerate(means)]
    add("regimes", ("poisson", "gaussian"), _grid_job(11), regimes)
    add("resolution-zero", ("poisson", "gaussian"), _grid_job(12, resolution_scale=0.0), regimes)
    rows = _grid_rows(3, 21)
    add("yield-absent", ("yield-off",), _grid_job(13), rows)
    for width in (0.0, -0.25, 0.05, 0.3):
        add(f"yield-{width}", ("yield-on" if width > 0 else "yield-off",), _grid_job(13, yield_relative_width=width),
            rows)
    for channels in (1, 2, 3, 7):
        job = _grid_job(30 + channels, channels=channels)
        job["efficiencies"]["2"] = [0.0] * channels
        job["efficiencies"]["5"] = [1.0] + [0.0] * (channels - 1)
        add(f"channels-{channels}", ("channel-counts", "empty-bins"), job,
            _grid_rows(2, 40 + channels) + [(9, 5, 4, 0.0, 0.0, 0), (9, 6, 2, 0.5, 0.1, 3)])
    edge_rows = _grid_rows(2, 50) + [(7, 9, 0, 0.0, 0.0, 0)]
    for i, fields in enumerate(({"noise_sigma": 0.0, "threshold": 0.0}, {"noise_sigma": 0.0, "threshold": 5e-324},
                                {"threshold": 0.0}, {"threshold": 1e300})):
        add(f"threshold-{i}", ("threshold-edges",), _with(_grid_job(51), "electronics", **fields), edge_rows)
    for i, fields in enumerate(({"bits": 1, "lsb": 1e-3}, {"bits": 3, "lsb": 0.5}, {"bits": 62, "lsb": 1e-300})):
        add(f"adc-{i}", ("adc-saturation",), _with(_grid_job(51), "electronics", **fields), edge_rows)
    timed = _grid_rows(2, 60)
    for name, timing, covers in (("exponential-rise", EXPONENTIAL_TIMING, ("timing-exponential", "timing-rise")),
                                 ("exponential-rise-0", {**EXPONENTIAL_TIMING, "rise_ns": 0.0}, ("timing-exponential",)),
                                 ("exponential", {"decay_ns": 3.0, "transit": {"kind": "exponential", "transit_ns": 2.0}},
                                  ("timing-exponential",)),
                                 ("mapped", _mapped_timing(61), ("timing-mapped",)),
                                 ("mapped-rise", {**_mapped_timing(62), "rise_ns": 1.5}, ("timing-mapped", "timing-rise"))):
        add(f"timing-{name}", covers, {**_grid_job(63), "timing": timing}, timed)
    block = {**_grid_job(80, channels=2), "timing": EXPONENTIAL_TIMING}
    block["efficiencies"] = {str(b): [0.5, 0.5] for b in range(8)}
    add("time-blocks", ("time-blocks",), block, [(0, 3, 1, 420.0, 0.0, 9)])   # ~42,000 photons: two blocks of 2^15
    unused = {**_grid_job(70), "timing": _mapped_timing(71, bins=range(7))}  # bin 7 has no transit row
    unused["timing"]["transit"]["counts"]["4"] = [0] * 40                    # bin 4 has zero counts
    unused["efficiencies"]["7"] = unused["efficiencies"]["4"] = [0.0] * 4    # neither detects a photon
    add("transit-unused-bins", ("transit-unused-bins",), unused, [(0, 3, b, 0.2, 0.01, 4) for b in range(8)])
    kept = (0, 1, 2, 5, 6)                                               # WP6: rows found by their bin value
    gaps = {**_grid_job(72), "timing": _mapped_timing(73, bins=kept)}
    add("transit-gaps", ("transit-gaps",), gaps, [(e, 3, b, 0.2, 0.01, 4) for e in range(2) for b in kept])
    add("event-time-alone", ("event-time-alone",),
        {**_grid_job(74), "event_time_ns": {"0": 2 ** 60 + 1, "1": 5}}, _grid_rows(2, 75))
    add("negative-draw-clamped", ("negative-draw-clamped",), _grid_job(350, resolution_scale=1e20),
        [(event, 3, 1, 0.11, 0.0, 0) for event in CLAMPED_EVENTS])
    for mean, eff in ((8e18, [0.3, 0.7]), (9.2e18, [0.45, 0.55])):
        job = _with(_grid_job(400, channels=2, light_yield_per_MeV=1e6), "sensor", dark_rate_per_ns=0.0)
        job["efficiencies"] = {"0": eff}
        add(f"btpe-{mean:g}", ("btpe-6e18",), job, [(event, 3, 0, mean / 1e6, 0.0, 1) for event in range(6)])
    tiny = [(e, v, b, large * 1e-12, small * 1e-12, n) for e, v, b, large, small, n in _grid_rows(2, 76)]
    add("int-resolution-scale", ("int-bounds",),
        _grid_job(77, resolution_scale=2 ** 26, light_yield_per_MeV=2 ** 53 - 1), tiny)
    add("int-gain", ("int-bounds",), _with(_grid_job(78), "sensor", gain=10 ** 8), _grid_rows(2, 79))
    add("int-gain-3", ("int-bounds",), _with(_grid_job(78), "sensor", gain=3), _grid_rows(2, 79))
    square_rows = [(event, 101, b, 0.4, 0.05, 6) for event in range(3) for b in range(4)] + regimes[:24]
    for i, x in enumerate(square_values()):
        add(f"square-resolution-scale-{i}", ("square-resolution-scale",), _grid_job(90 + i, resolution_scale=x),
            square_rows)
    for i, x in enumerate(square_values(scale=0.5, high=1.0)):    # a Gamma shape 1 / x^2 of at least 1
        add(f"square-yield-width-{i}", ("square-yield-width",), _grid_job(95 + i, yield_relative_width=x), square_rows)
    for name, job in _conditions_jobs():
        add(name, ("conditions-gain", "conditions-threshold", "conditions-dead", "conditions-iov-change"), job,
            _grid_rows(4, 81))
    return cases


def _snapshot() -> dict:
    """A condition-snapshot/1 of the grid's readout: gain factors, threshold overrides and dead channels, in two IOVs
    (an IOV change between events 1 and 2; event 3 at an epoch time above 2^53)."""
    def row(volume, channel, **values):
        return {"cell": {"volume": volume, "channel": channel}, **values}
    return {"schema": "condition-snapshot/1", "readout": "bar", "fields": ["volume", "channel"],
            "defaults": {"gain_factor": 1.0},
            "iovs": [{"start_ns": 0, "end_ns": 1000, "rows": [row(3, 0, gain_factor=1.3), row(3, 1, threshold=0.5),
                                                              row(17, 2, dead=True)]},
                     {"start_ns": 1000, "end_ns": 2 ** 62, "rows": [row(3, 0, gain_factor=0.7, threshold=3.0),
                                                                     row(17, 2, dead=False), row(17, 3, dead=True),
                                                                     row(3, 2, gain_factor=2)]}]}


def _conditions_jobs() -> list:
    times = {"0": 10, "1": 999, "2": 1000, "3": 2 ** 60 + 1}
    job = {**_grid_job(82), "conditions": _snapshot(), "event_time_ns": times}
    gain3 = _with({**_grid_job(83), "conditions": _snapshot(), "event_time_ns": times}, "sensor", gain=3)
    return [("conditions", job), ("conditions-int-gain", gain3)]


def host_grid_job_coupled() -> list:
    """The host part's grid on the `job-coupled` path (coupled_digitize against the WP1b hybrid): no timing (the
    quantile coupling refuses it), bins with N_b = 0 among them, and photon counts far below where scipy's binomial
    quantile function slows down (about 1e15 photons per bin), with and without conditions."""
    cases = []

    def add(name, covers, job, rows):
        cases.append({"name": name, "path": "job-coupled", "covers": tuple(covers), "job": job, "rows": rows})
    zero = [(event, volume, b, 0.0, 0.0, 0) for event in range(2) for volume in (3, 17) for b in (0, 3)]
    add("coupled", ("coupled",), _grid_job(110), _grid_rows(4, 111))
    add("coupled-zero-photons", ("coupled", "coupled-zero-photons"), _grid_job(112), _grid_rows(3, 113) + [
        (5, 9, b, 0.0, 0.0, 0) for b in range(4)] + [(6, 9, 1, 1e-9, 0.0, 1)])
    add("coupled-only-zero-photons", ("coupled-zero-photons",), _grid_job(114, resolution_scale=0.0), zero)
    add("coupled-yield", ("coupled",), _grid_job(115, yield_relative_width=0.2), _grid_rows(3, 116))
    add("coupled-gaussian", ("coupled",), _grid_job(117), [(e, 3, b, 1e3, 0.0, 9) for e in range(2) for b in range(3)])
    for channels in (1, 5):
        job = _grid_job(118 + channels, channels=channels)
        job["efficiencies"]["2"] = [0.0] * channels
        add(f"coupled-channels-{channels}", ("coupled",), job, _grid_rows(3, 120 + channels))
    for name, job in _conditions_jobs():
        add(f"coupled-{name}", ("coupled-conditions",), job, _grid_rows(4, 124))
    return cases


# The host part's grids; each case names its path (`job`: digitize.digitize against g4sim_digi; `job-coupled`:
# coupled_digitize against the WP1b hybrid), both with and without WP3 conditions.
SELF_CHECK_GRIDS = [host_grid_job, host_grid_job_coupled]
REQUIRED_COVERAGE = frozenset({
    "poisson", "gaussian", "yield-on", "yield-off", "channel-counts", "empty-bins", "threshold-edges", "adc-saturation",
    "timing-exponential", "timing-mapped", "timing-rise", "time-blocks", "transit-unused-bins", "transit-gaps",
    "conditions-gain", "conditions-threshold", "conditions-dead", "conditions-iov-change", "coupled",
    "coupled-zero-photons", "coupled-conditions",
    "event-time-alone", "negative-draw-clamped", "btpe-6e18", "int-bounds", "square-resolution-scale",
    "square-yield-width"})


def _exact(rows) -> list:
    return [(*r[:4], float(r[4]).hex(), r[5]) for r in rows]


def _compare(binary: str, case: dict, coupling: str):
    """None when the Python reference (digitize.digitize, or coupled_digitize for coupling quantile) and the C++ path
    (digitize_with_g4sim_digi: the run order, the conditions side table, g4sim_digi or the hybrid) both succeed with
    identical channel rows, else why not."""
    job, rows = case["job"], case["rows"]
    try:
        py = coupled_digitize(job, rows) if coupling == "quantile" else digitize.digitize(job, rows)[0]
    except Exception as exc:   # noqa: BLE001 - a grid case the reference refuses fails the host, never the caller
        return f"{case['name']}: the Python reference raised {type(exc).__name__}: {exc}"
    try:
        cpp = digitize_with_g4sim_digi(job, rows, coupling, binary)
    except DIGI_ERRORS as exc:
        return f"{case['name']}: the C++ path failed ({type(exc).__name__}: {exc})"
    if _exact(cpp) != _exact(py):
        return f"{case['name']}: the channel rows differ"
    return None


def _compare_job(binary: str, case: dict):
    return _compare(binary, case, "g4sim")


def _compare_job_coupled(binary: str, case: dict):
    return _compare(binary, case, "quantile")


SELF_CHECK_PATHS = {"job": _compare_job, "job-coupled": _compare_job_coupled}


def self_check_cache(binary: str, environ=None) -> Path:
    """The file of the host part's verdict for this key, under core.hostcaps.state_dir (created when written)."""
    key = host_key(binary)
    return hostcaps.state_dir("g4sim-digi", "self-check", environ=environ) / f"{canonical_sha256(key)}.json"


def host_self_check(binary: str, environ=None) -> dict:
    """The host part, the fixed grid: its verdict cached per host key (WP5 item 4), written atomically."""
    start = time.perf_counter()
    key = host_key(binary)
    path = hostcaps.state_dir("g4sim-digi", "self-check", environ=environ) / f"{canonical_sha256(key)}.json"
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
        if held.get("key") == key and isinstance(held.get("verdict", {}).get("passed"), bool):
            return {**held["verdict"], "cached": True, "seconds": time.perf_counter() - start}
    except (OSError, ValueError, AttributeError):
        pass
    cases = [case for grid in SELF_CHECK_GRIDS for case in grid()]
    failures = [r for r in (SELF_CHECK_PATHS[case["path"]](binary, case) for case in cases) if r]
    verdict = {"passed": not failures, "cases": len(cases), "failures": failures[:20],
               "reason": f"the host grid fails: {failures[0]}" if failures else None}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        calib_io.write_json(str(path), {"schema": SELF_CHECK_SCHEMA, "key": key, "verdict": verdict})
        written = True
    except (OSError, calib_io.InputError):
        written = False                       # an unwritable state folder: checked again next time, never wrong
    return {**verdict, "cached": False, "cache_written": written, "seconds": time.perf_counter() - start}


def batch_slice(batch: dict, events: int = SLICE_EVENTS) -> dict:
    """The batch's first min(events, batch events) events (the plan part of the self-check; never cached)."""
    n = min(int(events), int(batch["events"]))
    end = int(batch["first_event"]) + n
    out = dict(batch, events=n)
    for key in ("cells", "primaries", "photons"):
        if key in batch:
            out[key] = [r for r in batch[key] if int(r[0]) < end]
    return out


def slice_inputs(ev: "G4simEvaluator", batch: dict):
    """(values, tab, slice, kb, kb0) of the nominal theta on the batch's slice, as _digitize takes them."""
    part = batch_slice(batch)
    values = dict(ev.nominal_theta)
    kb, kb0 = ev._birks(values, part)
    return values, batch_tables(part, ev.scorers), part, kb, kb0


def compare_slice(python_rows, cpp_rows) -> dict:
    if _exact(python_rows) != _exact(cpp_rows):
        return {"passed": False, "reason": "the batch slice: g4sim_digi's channel rows differ from Python's"}
    return {"passed": True, "reason": None, "rows": len(python_rows)}


def plan_self_check(ev: "G4simEvaluator", batch: dict) -> dict:
    """The plan part: the batch's slice at the nominal theta digitized by both implementations, identical channel
    rows required (both raising does not pass). Never cached."""
    start = time.perf_counter()
    inputs = slice_inputs(ev, batch)
    held = ev.digitizer
    try:
        ev.digitizer = "python"
        py = ev._digitize(*inputs)
        ev.digitizer = "g4sim_digi"
        cc = ev._digitize(*inputs)
    except DIGI_ERRORS as exc:
        return {"passed": False, "reason": f"the batch slice: {type(exc).__name__}: {exc}",
                "seconds": time.perf_counter() - start}
    finally:
        ev.digitizer = held
    return {**compare_slice(py, cc), "events": inputs[2]["events"], "seconds": time.perf_counter() - start}


def self_check(binary: str, plan_part=None, environ=None) -> dict:
    """WP5 item 4: the build identity (never cached), the host part (cached), then the plan part (a callable giving
    its verdict, or None to leave it to the caller). Passed only when every part passes; the first failure is the
    reason. A stale binary fails without running the grid."""
    out = {"identity": identity_check(binary)}
    if not out["identity"]["passed"]:
        return {**out, "passed": False, "reason": out["identity"]["reason"]}
    out["host"] = host_self_check(binary, environ=environ)
    if not out["host"]["passed"]:
        return {**out, "passed": False, "reason": out["host"]["reason"]}
    if plan_part is not None:
        out["plan"] = plan_part()
        if not out["plan"]["passed"]:
            return {**out, "passed": False, "reason": out["plan"]["reason"]}
    return {**out, "passed": True, "reason": None}


# ------------------------------------------------------------------ the evaluator
class G4simEvaluator:
    """Section 7.1 over g4sim products. spec (plan['evaluator']): documents {detector, request, run, pipeline, maps:
    {name: map}, conditions}, readout, map (a name of maps), scorers {split, dedx}, birks_material, batches {name: batch},
    nominal (batch name), reference (an independent batch for P0), observables [{name, quantity, functional, volumes,
    channels, threshold}], run (the label of the observables' exposure, default g4sim)."""

    def __init__(self, spec: dict, plan: dict):
        check_digitizer(spec)                              # as build() checks it first (WP5 item 1)
        plan = DG.resolve(plan, spec.get("contract"))    # the contract's locked bindings (section 5.1)
        self.spec, self.plan = spec, plan
        self.documents = spec["documents"]
        self.readout = spec.get("readout")
        self.scorers = spec.get("scorers") or {}
        self.run = spec.get("run", KIND)
        self.bindings = DG.bindings(plan)
        self.parameters = list(self.bindings)
        self.methods = {p: method_of(b) for p, b in self.bindings.items()}
        self.pde = spec.get("pde")       # the PDE split of section 6.7 (see the module docstring)
        if self.pde and self.pde.get("route", "2_1") not in ("2_1", "1", "3"):
            raise DG.CheckError("evaluator.pde_route", "the PDE-split routes are 2_1, 1 and 3")
        if self.pde and self.pde.get("route") == "3":    # the efficiency-1 mapping run's photons.csv (section 6.7)
            self.pde_run = pde_split.binned(self.documents["maps"][spec["map"]],
                                            pde_split.read_photons(self.pde["photons"]),
                                            pde_split.read_primaries(self.pde["primaries"]), self.pde["centre_mm"])
            self.pde_index = int(str(self.pde.get("pointer", "/pde/table/value/0")).rsplit("/", 1)[1])
        if self.pde and self.pde.get("parameter"):
            self.bindings[self.pde["parameter"]] = {"document": "evaluator", "pointer": "/pde"}
            self.parameters.append(self.pde["parameter"])
            self.methods[self.pde["parameter"]] = "re-digitization"
        self.light_yield_density = spec.get("light_yield_density", "poisson")       # section 15.3.19 (A24): "normal" only in its test
        if self.light_yield_density not in ("poisson", "normal"):
            raise DG.CheckError("evaluator.light_yield_density", "the photon-count density is poisson (or normal, a test)")
        for p, m in (plan.get("methods") or {}).items():
            if p in self.methods and m == "analytic-reweighting" and self.methods[p] == "re-digitization" \
                    and self._is_ly(p):        # section 11.4 Table 2: LY only, Poisson interval only (A24)
                self.methods[p] = m
                continue
            if p in self.methods and m != self.methods[p] and not (m == "surrogate-model"
                                                                   and self.methods[p] == "resimulation"):
                raise DG.CheckError("evaluator.method", f"{p}: the plan's method {m} is not the one its binding allows "
                                    f"({self.methods[p]}, section 11.4 Table 2)")
        src = (self.documents.get("request") or {}).get("source") or {}
        if src.get("density") != "analytic" and any(b["document"] == "request" for b in self.bindings.values()):
            raise DG.CheckError("evaluator.source_density", "node 0 is reweighted only with an analytic source "
                                "(source-density/1); an external source is rejected (section 5.2)")
        self.nominal_theta = {p: DG.nominal_value(self.documents, b)
                              for p, b in self.bindings.items() if b["document"] != "evaluator"}
        if self.pde and self.pde.get("parameter"):
            self.nominal_theta[self.pde["parameter"]] = float(self.pde["table"]["value"][self.pde_index]) \
                if self.pde.get("route") == "3" else float(self.pde.get("nominal", 1.0))
        self.coupling = spec.get("coupling", "quantile")   # re-digitization coupled across theta (default), or g4sim's
        if self.coupling not in COUPLINGS:              # own stream exactly (digitize.digitize)
            raise DG.CheckError("evaluator.coupling", f"coupling {self.coupling!r} is one of {COUPLINGS}")
        self.digitization_path = "job-coupled" if self.coupling == "quantile" else "job"
        self.digitizer = spec.get("digitizer", "python")
        self.observable_specs = list(spec.get("observables") or [])
        for o in self.observable_specs:
            if o["quantity"] not in QUANTITIES:
                raise DG.CheckError("evaluator.observable", f"{o['name']}: quantity {o['quantity']!r}")
        self.observables = [o["name"] for o in self.observable_specs]
        self.batches = dict(spec.get("batches") or {})
        self.nominal_batch = spec.get("nominal", "nominal")
        self.state_path = spec.get("state")
        self._check_batches()

    # ---- common random numbers and independence (section 6.6)
    def _check_batches(self):
        """Batches are independent sets of Geant4 events: pairwise non-overlapping (logical_run_seed, interval) unless
        declared the same set; checked by simcal_design's implementation of the section 6.6 check."""
        evs = [{"run_id": name, "use": b.get("use", "evaluation"), "set": b.get("set", name),
                "logical_run_seed": b["logical_run_seed"], "first_event": b["first_event"], "events": b["events"],
                "run_seed": b["logical_run_seed"], "replica": 0} for name, b in self.batches.items()]
        r = DG.interval_findings({"evaluations": evs})
        if r["findings"]:
            raise DG.CheckError("evaluator.batches", "; ".join(f["message"] for f in r["findings"]))

    def default_method(self, par: str) -> str:
        return self.methods[par]

    def _is_ly(self, par: str) -> bool:
        b = self.bindings.get(par) or {}
        return b.get("document") == "pipeline" and str(b.get("pointer", "")).endswith("/light_yield_per_MeV/value")

    def _ly_weights(self, par, value, tab, events, batch):
        """Section 11.4 Table 2, LY by analytic reweighting when only LY changes and only the Poisson interval is used:
        per (event, volume, bin) the photon count N_b of g4sim's own draw at the nominal LY (the scintillation stage's
        sub-stream, response.bin_photons: Poisson below a mean of 10) weighted by p(N_b; mu_b LY'/LY0) / p(N_b; mu_b),
        p the registered density (`light_yield_density`: Poisson; normal only for the section 15.3.19 negative test). A bin whose
        mean at LY0 or LY' exceeds the Poisson interval is refused (re-digitization is then the method)."""
        docs = self.documents
        job = DG.job_from_documents(docs["pipeline"], docs["maps"][self.spec["map"]], self.readout,
                                    sorted({r[2] for r in tab["split"]}) or [0], int(batch["logical_run_seed"]))
        stage = job["stage"]
        ly0, ly1 = float(stage["light_yield_per_MeV"]), float(value)
        document = {"run_seed": job["run_seed"], "replica": job["replica"]}
        key = rng.volume_key(job["run_seed"], stage["name"], job["replica"])
        idx = {int(e): i for i, e in enumerate(events)}
        logw = np.zeros(len(events))
        for e, v, b, large, small, steps in tab["split"]:
            factor = response.yield_factor(document, int(e), int(v), stage.get("yield_relative_width", 0.0))
            m0 = ly0 * (large + small) * factor
            m1 = ly1 * (large + small) * factor
            if max(m0, m1) > response.POISSON_LIMIT:
                raise DG.CheckError("evaluator.poisson_interval", f"{par}: event {e}, volume {v}, bin {b} has a mean "
                                    f"of {max(m0, m1):.3g} photons > {response.POISSON_LIMIT} (Table 2: analytic "
                                    "reweighting of LY only in the Poisson interval; re-digitize)")
            n = response.bin_photons(rng.SubStream(key, int(e), int(v), int(b)), ly0, stage["resolution_scale"],
                                     large, small, steps, factor)
            if self.light_yield_density == "normal":
                lp = stats.norm.logpdf(n, m1, math.sqrt(max(m1, 1e-300))) - stats.norm.logpdf(n, m0, math.sqrt(max(m0, 1e-300)))
            else:
                lp = stats.poisson.logpmf(n, m1) - stats.poisson.logpmf(n, m0)
            logw[idx[int(e)]] += lp
        return np.exp(logw)

    def _batch(self, seeds: dict | None, theta: dict):
        name = (seeds or {}).get("batch", self.nominal_batch)
        resim = [p for p in theta if self.methods.get(p) == "resimulation" and not _same(theta[p], self.nominal_theta[p])]
        if resim:
            name = self._told_batch({p: theta[p] for p in resim})
            if name is None:
                raise ResimulationRequired(f"{resim} at {theta} need a g4sim_run that has not been told (ask)", resim)
        if name not in self.batches:
            raise DG.CheckError("evaluator.batch", f"no batch {name!r}")
        return name, self.batches[name]

    def _told_batch(self, point: dict):
        for name, b in self.batches.items():
            pt = b.get("point") or {}
            if pt and all(p in pt and _same(pt[p], v) for p, v in point.items()):
                return name
        for pid, rec in (_load_state(self.state_path).get("points") or {}).items() if self.state_path else ():
            if rec.get("status") == "told" and all(_same(rec["theta"].get(p), v) for p, v in point.items()):
                self.batches[f"point:{pid}"] = rec["batch"]
                return f"point:{pid}"
        return None

    # ---- section 7.1 interface
    def evaluate(self, theta: dict, phi: dict | None = None, psi: dict | None = None, model: str = "nominal",
                 effects_off=(), seeds: dict | None = None, names=None) -> dict:
        """The prediction at theta (phi and psi bound like theta): reweighting of node 0, the Birks rerun and the
        re-digitization on the batch `seeds['batch']` (default: the nominal batch), so every theta uses the same
        Geant4 events and Philox keys; resimulation-level theta read the batch told for that point. effects_off
        ({effect: {parameter: value after removal}}, section 10.5) sets those parameters last, with the same methods."""
        if model != "nominal":
            raise DG.CheckError("evaluator.model", "enumerated models are separate g4sim specifications (phase 4)")
        try:                                                       # section 10.5: the declared values after removal
            removal = engine_evaluator.removal_values(effects_off)
        except ValueError as exc:
            raise DG.CheckError("evaluator.effects_off", str(exc)) from exc
        unknown = sorted(set(removal) - set(self.nominal_theta))
        if unknown:
            raise DG.CheckError("evaluator.effects_off", f"effects_off removes parameters {unknown} that this "
                                "evaluator does not evaluate")
        values = {**self.nominal_theta, **(psi or {}), **(phi or {}), **(theta or {}), **removal}
        bname, batch = self._batch(seeds, values)
        return self._observe(values, bname, batch, names)

    def birks_parameter(self):
        """The k_B parameter evaluated by the deterministic rerun (section 5.4), or None."""
        kb_pars = [p for p, m in self.methods.items() if m == "rerun"]
        return kb_pars[0] if kb_pars else None

    def birks_bound_shift(self, theta: dict, sign: int, names=None, seeds: dict | None = None) -> dict:
        """The prediction at theta with every (event, volume) visible energy moved by sign x its class-discretization
        bound (g4sim_simulate.reweighting_bound at theta's k_B; section 5.4), carried into the scintillation bins
        the same way as the rerun itself; the P5 feasibility item of section 5.4 compares it with the plain one."""
        if sign not in (-1, 1):
            raise DG.CheckError("evaluator.birks_bound", "sign is +1 or -1")
        self._bound_sign = int(sign)
        try:
            return self.evaluate(theta, seeds=seeds, names=names)
        finally:
            self._bound_sign = 0

    def _kb_visible(self, rows, kb):
        """edep_visible of one (event, volume) at k_B, moved by the bound when birks_bound_shift asks for it (the
        downward move stops at 0: a visible energy is never negative)."""
        v = simulate.reweighted(rows, kb)
        s = getattr(self, "_bound_sign", 0)
        return max(v + s * simulate.reweighting_bound(rows, kb), 0.0) if s else v

    def _tables(self, bname: str, batch: dict):
        """(batch_tables of the batch, its TableView), computed on the batch's first use and kept per evaluator (the
        tables depend on the scorers) under the batch's name, with the batch object held by reference: a different
        object under that name (a told batch read again from the state file) is computed afresh. A bad batch fails
        when it is used, as without the cache, and is not kept; a batch never used is never read. Read-only."""
        cache = self.__dict__.setdefault("_table_cache", {})
        hit = cache.get(bname)
        if hit is not None and hit[0] is batch:
            return hit[1], hit[2]
        tab = batch_tables(batch, self.scorers)
        view = TableView(tab)
        cache[bname] = (batch, tab, view)
        return tab, view

    def _view(self, tab: dict) -> TableView:
        """The TableView of a tab: the cached one, else (a tab from batch_tables called directly) one built for it."""
        for _, t, v in self.__dict__.get("_table_cache", {}).values():
            if t is tab:
                return v
        slot = self.__dict__.get("_view_slot")
        if slot is None or slot.tab is not tab:
            slot = self._view_slot = TableView(tab)
        return slot

    def _observe(self, values: dict, bname: str, batch: dict, names=None, given=None) -> dict:
        tab, view = self._tables(bname, batch)
        events = view.events
        changed = {p: v for p, v in values.items() if p in self.methods and not _same(v, self.nominal_theta[p])}
        flags = []
        w, missing, diag = self._weights(values, changed, tab, events, batch)
        kb, kb0 = self._birks(values, batch)
        vis, bound = self._visible(tab, events, kb) if kb is not None else (None, None)
        need_digi = any(o["quantity"] in DIGITIZED for o in self.observable_specs)
        rows = None
        if need_digi:
            rows = given if given is not None else self._digitize(values, tab, batch, kb, kb0)
            if kb is not None and not _same(kb, kb0):
                flags.append("kB-split-nominal")
        per = {}
        for o in self.observable_specs:
            per[o["name"]] = self._values(o, tab, events, vis, rows)
        specs = [o for o in self.observable_specs if names is None or o["name"] in names]
        obs = [toy.Observable(o["name"], self.run, (lambda ev, n=o["name"]: ev["values"][n]),
                              o.get("functional", "mean"),
                              (lambda ev, n=o["name"]: np.isfinite(ev["values"][n]))) for o in specs]
        holder = type("M", (), {"observables": obs})()
        out = toy.observe(holder, {self.run: {"values": per}}, {self.run: w}, [o.name for o in obs])
        if bound is not None:                       # the mean over events of each event's bound (section 5.4)
            out["birks_bound_MeV"] = {o["name"]: float(np.mean(self._values({**o, "functional": "mean"}, tab, events,
                                      bound, rows))) for o in specs if o["quantity"] == "edep_visible"}
        out.update({"V_emu": None, "V_learn": None, "node_diag": diag, "theta": values, "batch": bname,
                    "methods": {p: self.methods[p] for p in changed}, "missing_support_runs": missing,
                    "flags": flags, "digitization": self.digitization_path if need_digi else None,
                    "digitizer": self.digitizer_record() if need_digi else None, "seeds": {"logical_run_seed": int(batch["logical_run_seed"]),
                                              "first_event": tab["first"], "events": tab["n"]}})
        return out

    def _weights(self, values, changed, tab, events, batch=None):
        w = np.ones(len(events))
        diag: dict = {}
        for p in [p for p in changed if self.methods[p] == "analytic-reweighting" and self._is_ly(p)
                  and not getattr(self, "_reference", False)]:   # the reference (P0) re-digitizes LY at theta
            if any(self.methods[q] == "rerun" for q in changed):
                raise DG.CheckError("evaluator.poisson_interval", "LY is reweighted only when LY alone changes in the "
                                    "scintillation stage (Table 2); a k_B change re-digitizes")
            w = w * self._ly_weights(p, values[p], tab, events, batch)
            diag["photon_generation"] = {"n_eff": reweight.kish(w), "pareto_k": reweight.pareto_k(w),
                                         "max_weight_fraction": float(w.max() / w.sum()) if w.sum() > 0 else None}
        src = [p for p in changed if self.methods[p] == "analytic-reweighting" and not self._is_ly(p)]
        if not src:
            return w, [], diag
        request = self.documents["request"]
        target = DG.apply_theta({"request": request}, self.plan, {p: values[p] for p in src})["request"]
        q = source_density.density(request["source"])
        p = source_density.density(target["source"])
        missing = []
        for i, e in enumerate(events):
            E = tab["primaries"].get(int(e))
            if E is None:
                raise DG.CheckError("evaluator.primaries", f"event {e} has no primary (primaries.csv)")
            qe = source_density.energy_density(q, E)
            if qe <= 0:
                missing.append(self.run)
                w[i] = 0.0
                continue
            w[i] *= source_density.energy_density(p, E) / qe
        node = {"n_eff": reweight.kish(w), "pareto_k": reweight.pareto_k(w),
                "max_weight_fraction": float(w.max() / w.sum()) if w.sum() > 0 else None}
        return w, sorted(set(missing)), {**diag, "source": node}

    def _birks(self, values, batch=None):
        """(k_B at theta, k_B the batch's split was scored at): the nominal k_B, or the k_B of a run told at a k_B
        point (a full g4sim_run at k_B', whose split is already k_B''s and is not scaled again)."""
        kb_pars = [p for p, m in self.methods.items() if m == "rerun"]
        if not kb_pars:
            return None, None
        p = kb_pars[0]
        own = ((batch or {}).get("point") or {}).get(p)
        return float(values[p]), float(self.nominal_theta[p] if own is None else own)

    def _visible(self, tab, events, kb):
        """edep_visible per (event, volume) from edep_by_dedx_class at k_B, with the section 5.4 discretization bound."""
        if not self._birks_columns(tab, kb):
            vis, bound = {}, {}
            for key, rows in tab["dedx"].items():
                vis[key] = self._kb_visible(rows, kb)
                bound[key] = simulate.reweighting_bound(rows, kb)
            return vis, bound
        rw, bound = self._view(tab).birks(kb)
        s = getattr(self, "_bound_sign", 0)
        vis = {key: max(v + s * bound[key], 0.0) for key, v in rw.items()} if s else dict(rw)
        return vis, dict(bound)

    def _birks_columns(self, tab, kb) -> bool:
        """The NumPy Birks terms apply to a float k_B and Python float energies with int class numbers (batch_tables
        makes them); anything else takes g4sim_simulate's per-row functions."""
        return type(kb) is float and self._view(tab).dedx_typed()

    def _digitize(self, values, tab, batch, kb, kb0):
        pde = (self.pde or {}).get("parameter")
        redigi = ("re-digitization",) + (("analytic-reweighting",) if getattr(self, "_reference", False) else ())
        docs = DG.apply_theta(self.documents, self.plan, {p: v for p, v in values.items() if p != pde and (
            self.methods.get(p) == "re-digitization" or (self.methods.get(p) in redigi and self._is_ly(p)))})
        rows = tab["split"]
        if kb is not None and (not _same(kb, kb0) or getattr(self, "_bound_sign", 0)):
            scaled = []
            factors: dict = {}                    # per (event, volume): the same factor for each of its bins
            fast = self._birks_columns(tab, kb) and self._birks_columns(tab, kb0)
            if fast:
                rw0 = self._view(tab).birks(kb0)[0]
                vis = self._visible(tab, None, kb)[0]
            for e, v, b, L, S, k in rows:
                f = factors.get((e, v))
                if f is None:
                    d = tab["dedx"].get((e, v))
                    if d is None:
                        raise DG.CheckError("evaluator.birks", f"event {e}, volume {v}: no edep_by_dedx_class rows to "
                                            "carry a k_B change into the scintillation bins")
                    r0 = rw0[(e, v)] if fast else simulate.reweighted(d, kb0)
                    f = factors[(e, v)] = (vis[(e, v)] if fast else self._kb_visible(d, kb)) / r0 if r0 > 0 else 1.0
                scaled.append((e, v, b, L * f, S * f, k))
            rows = scaled
        job = self._job(docs, rows, tab, batch, values)
        if pde and self.pde.get("route", "2_1") == "1":
            if self.digitizer == "g4sim_digi":         # the nested thinning of route 1
                raise DG.CheckError("evaluator.digitizer_ineligible", "PDE route 1 thins per photon in Python "
                                    "only: a route-1 plan is never g4sim_digi")
            p = float(values.get(pde, self.nominal_theta[pde]))
            return pde_split.digitize_route1(job, rows, p, int(self.pde.get("component", 1)))[0]
        if self.digitizer == "g4sim_digi":
            return self._digitize_cpp(job, rows)
        if self.coupling == "quantile":
            return coupled_digitize(job, rows)
        channel_rows, _ = digitize.digitize(job, rows)
        return channel_rows

    def _job(self, docs, rows, tab, batch, values):
        """The g4sim-digi-job/1 of these bin rows from the documents at theta (`docs`, apply_theta's): the map and
        readout of the spec, the snapshot and the plan's event-time rule, and the PDE split's efficiencies (route 3:
        sum_i PDE(E_i)/n_b and the PDE-weighted transit; route 2_1: p eps; route 1 thins later, in _digitize)."""
        pde = (self.pde or {}).get("parameter")
        light = self.documents["maps"][self.spec["map"]]
        snapshot = docs.get("conditions")
        job = DG.job_from_documents(docs["pipeline"], light, self.readout,
                                    sorted({r[2] for r in rows}) or [0], int(batch["logical_run_seed"]),
                                    conditions=snapshot, event_time=self.plan.get("event_time"),
                                    interval=(tab["first"], tab["n"]) if snapshot is not None else None)
        if self.pde and self.pde.get("route") == "3":
            table = {"energy_eV": list(self.pde["table"]["energy_eV"]), "value": list(self.pde["table"]["value"])}
            if pde:
                table["value"][self.pde_index] = float(values.get(pde, self.nominal_theta[pde]))
            return pde_split.route3_job(job, pde_split.route3(light, self.pde_run, table))
        if pde and self.pde.get("route", "2_1") != "1":
            return pde_split.route21_job(job, float(values.get(pde, self.nominal_theta[pde])))
        return job

    def digitizer_record(self) -> dict:
        """The `digitizer` output field (WP5 item 6): the implementation and the binary's SHA-256, nothing of the
        host (the host key stays in the self-check cache)."""
        sha = None
        if self.digitizer == "g4sim_digi":
            path = os.environ.get(DIGI_BIN_ENV)
            sha = binary_sha256(path) if path and os.path.isfile(path) else None
        return {"implementation": self.digitizer, "binary_sha256": sha}

    def _digitize_cpp(self, job, rows):
        """The same channel rows through g4sim_digi: coupling g4sim directly (WP1a), coupling quantile through the
        hybrid (WP1b); digitize_with_g4sim_digi applies the run order and the error rule."""
        return digitize_with_g4sim_digi(job, rows, self.coupling)

    def _values(self, o, tab, events, vis, rows):
        """Per-event values of one observable. On this batch's own events the sums run in NumPy (np.add.at, in the
        order of the rows and of vis, with each value converted as below), else in the per-row loop: the same
        numbers either way (WP2 of task g4sim-digi)."""
        q = o["quantity"]
        if q not in PHOTON_QUANTITIES:
            view = self._view(tab)
            if view.standard(events):
                if q == "primary_energy":
                    return view.primaries.copy()
                x = self._sums(o, view, vis, rows)
                if x is not None:
                    if o.get("functional") == "fraction":
                        x = (x >= float(o.get("threshold", 0.0))).astype(float)
                    return x
        return self._values_loop(o, tab, events, vis, rows)

    def _sums(self, o, view, vis, rows):
        vols = set(o["volumes"]) if o.get("volumes") is not None else None
        x = np.zeros(view.n)
        if o["quantity"] == "edep_visible":
            if vis is None:
                return None                                       # the loop raises
            slot = self.__dict__.get("_vis_slot")
            if slot is None or slot[0] is not vis:
                keys = list(vis)
                if not all(type(e) is int and type(v) is int for e, v in keys):
                    return None
                ev = np.array([e for e, _ in keys], dtype=np.int64) - view.first
                if len(ev) and (ev.min() < 0 or ev.max() >= view.n):
                    return None
                slot = self._vis_slot = (vis, ev, np.array([v for _, v in keys], dtype=np.int64),
                                         np.array([float(val) for val in vis.values()], dtype=np.float64))
            _, pos, vol, val = slot
            keep = slice(None) if vols is None else _members(vol, vols)
            np.add.at(x, pos[keep], val[keep])
            return x
        cols = view.row_columns(rows)
        if cols is None:
            return None
        pos, vol, ch, vals = cols
        keep = np.ones(len(pos), dtype=bool)
        if vols is not None:
            keep &= _members(vol, vols)
        if o.get("channels") is not None:
            keep &= _members(ch, set(o["channels"]))
        col = {"photoelectrons": 3, "charge": 4, "code": 5}[o["quantity"]]
        np.add.at(x, pos[keep], vals[col][keep])
        return x

    def _values_loop(self, o, tab, events, vis, rows):
        q = o["quantity"]
        idx = {int(e): i for i, e in enumerate(events)}
        x = np.zeros(len(events))
        vols = set(o["volumes"]) if o.get("volumes") is not None else None
        if q == "primary_energy":
            return np.array([tab["primaries"].get(int(e), np.nan) for e in events])
        if q in PHOTON_QUANTITIES:
            x = photon_values(o, tab, events)
            return (x >= float(o.get("threshold", 0.0))).astype(float) if o.get("functional") == "fraction" else x
        if q == "edep_visible":
            if vis is None:
                raise DG.CheckError("evaluator.observable", f"{o['name']}: edep_visible needs a k_B binding and "
                                    "edep_by_dedx_class")
            for (e, v), val in vis.items():
                if vols is None or v in vols:
                    x[idx[e]] += val
        else:
            col = {"photoelectrons": 3, "charge": 4, "code": 5}[q]
            chans = set(o["channels"]) if o.get("channels") is not None else None
            for r in rows:
                if (vols is None or r[1] in vols) and (chans is None or r[2] in chans):
                    x[idx[r[0]]] += 0.0 if r[col] is None else float(r[col])
        if o.get("functional") == "fraction":
            x = (x >= float(o.get("threshold", 0.0))).astype(float)
        return x

    def resample(self, node: str, theta: dict, phi: dict | None, psi: dict | None, model: str, inputs,
                 seeds: dict) -> object:
        """Direct sampling of a node (section 7.1): node 1 (transport) is a g4sim_run, read from the batch told at
        theta; a response stage is the digitization of the batch `seeds['batch']` (new Geant4 events, its own keys)
        at theta, recomputed as a whole segment from the stored scorer quantities (no stage 2 -> 3 hand-off)."""
        values = {**self.nominal_theta, **(psi or {}), **(phi or {}), **(theta or {})}
        self._reference = True                    # the direct sampling: LY re-digitized, never reweighted (P0's reference)
        try:
            return self._resample(node, values, seeds, theta)
        finally:
            self._reference = False

    def _resample(self, node, values, seeds, theta):
        if node == "transport":                   # the run told at theta (every parameter off nominal, e.g. a light-yield
            name = self._told_batch({p: values[p] for p in self.methods  # spot check, section 5.4)
                                     if self.methods[p] in ("rerun", "resimulation")
                                     or not _same(values[p], self.nominal_theta[p])})
            if name is None:
                raise ResimulationRequired(f"node {node} at {theta} is a g4sim_run that has not been told (ask)")
            return {"batch": name}
        bname, batch = self._batch(seeds, values)
        tab, _ = self._tables(bname, batch)
        kb, kb0 = self._birks(values, batch)
        return {"batch": bname, "channel_rows": self._digitize(values, tab, batch, kb, kb0)}

    def evaluate_from(self, node: str, samples, theta: dict, phi: dict | None, psi: dict | None, model: str,
                      seeds: dict, names=None) -> dict:
        """The observables from a node's output (for P0): the batch of the samples, with the given channel rows."""
        values = {**self.nominal_theta, **(psi or {}), **(phi or {}), **(theta or {})}
        batch = self.batches[samples["batch"]]
        self._reference = True                    # P0's reference: LY re-digitized at theta, not reweighted
        try:
            out = self._observe(values, samples["batch"], batch, names, given=samples.get("channel_rows"))
        finally:
            self._reference = False
        out["independent_runs"] = [] if self._same_set(samples["batch"], self.nominal_batch) else [self.run]
        return out

    def _same_set(self, a: str, b: str) -> bool:
        """Two batches are one set of Geant4 events (paired, section 6.6) when they are the same batch, or declare the same
        `set` on the same logical_run_seed and interval (a rerun of those events at another k_B: without optical photons
        k_B draws no random number in transport)."""
        if a == b:
            return True
        x, y = self.batches[a], self.batches[b]
        key = ("logical_run_seed", "first_event", "events")
        return "set" in x and x.get("set") == y.get("set") and all(x[k] == y[k] for k in key)

    def learned_closure(self, fold):
        raise NotImplementedError("learned density ratios are not g4sim's (phase 5)")

    # ---- ask/tell (section 7.1): resimulation requests and their products
    def ask(self, points: list, state_path: str, *, series: str, study: str, events: int, use: str = "design",
            ensemble: str = "surrogate", registered=()) -> list:
        """One g4sim_run request per design point (section 6.4: only the fields holding theta change), all on one seed
        block and one event interval (common random numbers across the design, section 6.6); the state file records
        each point's request and, after tell, its run_id."""
        seed, t = DG.block_seed(series, study, use, ensemble, 0, registered)
        first, n = DG.member_interval(0, int(events), 1)
        state = _load_state(state_path)
        out = []
        for i, theta in enumerate(points):
            unknown = [p for p in theta if p not in self.methods]
            if unknown:
                raise DG.CheckError("evaluator.parameter", f"point {i}: no binding for {unknown}")
            docs = DG.apply_theta(self.documents, self.plan, theta)
            card = json.loads(json.dumps(docs["run"]))
            card.setdefault("run", {}).update(logical_run_seed=seed, first_event=first, events=n)
            pid = f"{i}"
            req = {"point_id": pid, "theta": dict(theta), "logical_run_seed": seed, "seed_t": t, "first_event": first,
                   "events": n, "run": card, "detector": docs["detector"], "request": docs["request"],
                   "run_sha256": canonical_sha256(card), "detector_sha256": canonical_sha256(docs["detector"]),
                   "request_sha256": canonical_sha256(docs["request"])}
            state.setdefault("points", {})[pid] = {"theta": dict(theta), "status": "asked", "run_id": None,
                                                    "run_sha256": req["run_sha256"],
                                                    "detector_sha256": req["detector_sha256"],
                                                    "logical_run_seed": seed, "first_event": first, "events": n}
            out.append(req)
        state["schema"] = STATE_SCHEMA
        calib_io.write_json(state_path, state)
        return out

    @staticmethod
    def tell(state_path: str, point_id: str, run_id: str, parts: list) -> dict:
        """Record a point's run_id and its products (parts on disjoint first_event ranges, merged); the merged member
        must be the asked seed and interval."""
        state = _load_state(state_path)
        rec = (state.get("points") or {}).get(point_id)
        if rec is None:
            raise DG.CheckError("tell.point", f"no asked point {point_id!r}")
        batch = merge_parts(parts)
        if (batch["logical_run_seed"], batch["first_event"], batch["events"]) != (rec["logical_run_seed"],
                                                                                  rec["first_event"], rec["events"]):
            raise DG.CheckError("tell.interval", f"point {point_id}: the products are not the asked seed and interval")
        batch["point"] = rec["theta"]
        rec.update(status="told", run_id=run_id, batch=batch)
        calib_io.write_json(state_path, state)
        return rec


def _same(a, b) -> bool:
    return a is not None and b is not None and abs(float(a) - float(b)) <= 1e-15 * max(1.0, abs(float(b)))


def _load_state(path) -> dict:
    if not path or not Path(path).is_file():
        return {"schema": STATE_SCHEMA, "points": {}}
    return calib_io.load(str(path))


def build(spec: dict, plan: dict) -> G4simEvaluator:
    """The builder registered with core/simcal/evaluator.py under the plan's evaluator kind `g4sim`. evaluator.digitizer
    is checked before anything else (evaluator.digitizer_unknown). A plan with digitizer g4sim_digi requires (WP5
    item 4), in this order: a validated host, Linux x86_64 (evaluator.digitizer_platform); the binary named by HEP_G4SIM_DIGI_BIN (evaluator.digitizer_binary); G5 confirmed for its
    source hash, G5_CONFIRMED_SOURCE_SHA256 (evaluator.digitizer_unconfirmed); the nominal batch (evaluator.batch); and
    a passing self-check, the build identity, the host grid (cached per host) and the nominal batch's slice at the
    nominal theta (evaluator.digitizer_self_check). It never falls back to python."""
    check_digitizer(spec)
    if spec.get("digitizer") != "g4sim_digi":
        return G4simEvaluator(spec, plan)
    unsupported = platform_reason()
    if unsupported:
        raise DG.CheckError("evaluator.digitizer_platform", f"{unsupported} (set evaluator.digitizer to python)")
    binary = digitizer_binary()
    found = binary_identity(binary).get("source_sha256")
    if not G5_CONFIRMED_SOURCE_SHA256 or found != G5_CONFIRMED_SOURCE_SHA256:
        raise DG.CheckError("evaluator.digitizer_unconfirmed", f"G5 is not confirmed for this g4sim_digi's source "
                            f"({found!r}; confirmed: {G5_CONFIRMED_SOURCE_SHA256 or 'none'}): the plan cannot run "
                            "unconfirmed C++ (set evaluator.digitizer to python)")
    ev = G4simEvaluator(spec, plan)
    if ev.nominal_batch not in ev.batches:
        raise DG.CheckError("evaluator.batch", f"no nominal batch {ev.nominal_batch!r}: the self-check of g4sim_digi "
                            "digitizes its first events")
    verdict = self_check(binary, lambda: plan_self_check(ev, ev.batches[ev.nominal_batch]))
    ev.self_check = verdict
    if not verdict["passed"]:
        raise DG.CheckError("evaluator.digitizer_self_check", f"g4sim_digi fails the self-check on this host: "
                            f"{verdict['reason']}")
    return ev


if MISSING is None:
    engine_evaluator.register(KIND, build)


# ------------------------------------------------------------------ CLI
def _resolve(plan: dict, base: Path) -> dict:
    """The plan's evaluator spec with document and product paths read (relative to the plan's folder)."""
    spec = json.loads(json.dumps(plan.get("evaluator") or {}))
    docs = spec.get("documents") or {}
    for k, v in list(docs.items()):
        if k == "maps":
            docs[k] = {m: calib_io.load(str(base / p)) if isinstance(p, str) else p for m, p in v.items()}
        elif isinstance(v, str):
            docs[k] = calib_io.load(str(base / v))
    for b in (spec.get("batches") or {}).values():
        for key in ("cells", "primaries", "photons"):
            if isinstance(b.get(key), str):
                b[key] = read_csv_rows(base / b[key])
    for key in ("photons", "primaries"):          # route 3 of the PDE split: the mapping run's CSV files as text
        if isinstance((spec.get("pde") or {}).get(key), str):
            spec["pde"][key] = (base / spec["pde"][key]).read_text(encoding="utf-8")
    if isinstance(spec.get("state"), str):
        spec["state"] = str(base / spec["state"])
    return spec


# ------------------------------------------------------------------ digi-assess (task g4sim-digi WP5 item 3)
class AssessRejected(Exception):
    def __init__(self, step: str, code: str | None, error: str, cls: str | None = None):
        super().__init__(error)
        self.step, self.code, self.cls = step, code, cls


def _guarded(step: str, fn):
    """fn() with the input and digitization errors of WP5 item 3 turned into a rejection naming class and step."""
    try:
        return fn()
    except DIGI_ERRORS as exc:
        raise AssessRejected(step, getattr(exc, "code", None), str(exc), type(exc).__name__) from None


def _timed(fn):
    start = time.perf_counter()
    out = fn()
    return out, time.perf_counter() - start


def digi_assess(plan: dict, base: Path, contract: dict, batch: str, evaluations: int, threshold: float,
                apply: str | None = None) -> dict:
    """Whether this plan's digitization should run in g4sim_digi (D-2, D-3): eligibility, the two measurements on
    the batch's first min(2000, events) events at the nominal theta, the self-check, the projection over the declared
    evaluations, and the recommendation (design_g4sim.digi_recommendation). The evaluators are constructed directly,
    one per implementation, without build(): a plan already set to g4sim_digi is assessed, not refused."""
    if not isinstance(evaluations, int) or evaluations < 1:
        raise AssessRejected("input", "assess.evaluations", "--evaluations is a positive number of evaluate calls")
    spec = _guarded("input", lambda: _resolve(plan, base))
    if spec.get("kind") != KIND:
        raise AssessRejected("input", "assess.kind", f"the plan's evaluator kind is {spec.get('kind')!r}, not {KIND}")
    if "contract" in spec and spec["contract"] != contract:
        raise AssessRejected("input", "assess.contract", "the plan's inline evaluator.contract differs from --contract")
    whole = {**plan, "evaluator": spec}
    docs = spec.get("documents") or {}
    documents = {"pipeline": docs.get("pipeline"), "maps": docs.get("maps") or {}, "conditions": docs.get("conditions")}
    findings = _guarded("digi-jobs", lambda: DG.digi_job_findings(whole, documents, contract))
    other = [f for f in findings if f["code"] not in DG.ASSESSED_FINDINGS]
    if other:
        raise AssessRejected("digi-jobs", other[0]["code"], "the plan has digi-jobs findings: "
                             + "; ".join(f"{f['code']}: {f['message']}" for f in other[:5]))
    base_spec = {**spec, "contract": contract}
    py = _guarded("evaluator", lambda: G4simEvaluator({**base_spec, "digitizer": "python"}, whole))
    if batch not in py.batches:
        raise AssessRejected("input", "evaluator.batch", f"no batch {batch!r} in the plan (batches: "
                             f"{sorted(py.batches)})")
    full = py.batches[batch]
    inputs = _guarded("measure-python", lambda: slice_inputs(py, full))
    values, tab, part, kb, kb0 = inputs
    py_rows, py_seconds = _guarded("measure-python", lambda: _timed(lambda: py._digitize(*inputs)))
    n = int(part["events"])
    # 1. eligibility: the digi-jobs findings this assessment is about, every job over the contract's ranges, and the
    # path g4sim_digi runs for this coupling
    eligible = [f"{f['code']}: {f['message']}" for f in findings if f["code"] == "design.digi_implementation_mismatch"]
    rows = tab["split"]
    job = _guarded("eligibility", lambda: py._job(py.documents, rows, tab, part, values))   # at the nominal theta
    eligible += _guarded("eligibility", lambda: DG.plan_eligibility(
        whole, documents, contract, [("the evaluator's job", job, lambda d: py._job(d, rows, tab, part, values))]))
    if py.coupling not in CPP_COUPLINGS:
        eligible.append(f"coupling {py.coupling}: g4sim_digi runs the couplings {list(CPP_COUPLINGS)} in this build")
    unsupported = platform_reason()
    if unsupported:
        eligible.append(unsupported)
    # 2-3. the C++ measurement on the same slice, the self-check (its plan part is that slice)
    path = os.environ.get(DIGI_BIN_ENV)
    try:
        binary = digitizer_binary()
    except DG.CheckError:
        binary = None
    cpp_ms, check, binary_info = None, None, {"path": path, "sha256": None, "source_sha256": None}
    if binary:
        binary_info.update(sha256=binary_sha256(binary), source_sha256=binary_identity(binary).get("source_sha256"))
    if binary and not eligible:
        cc = _guarded("evaluator", lambda: G4simEvaluator({**base_spec, "digitizer": "g4sim_digi"}, whole))
        measured = {}

        def plan_part():
            try:
                rows_cc, seconds = _timed(lambda: cc._digitize(*inputs))
            except DG.CheckError as exc:     # divergence or a refusal of the C++ path: the self-check fails
                return {"passed": False, "reason": f"the batch slice: {exc.code}: {exc}"}
            measured["seconds"] = seconds
            return {**compare_slice(py_rows, rows_cc), "events": n, "seconds": seconds}
        check = _guarded("self-check", lambda: self_check(binary, plan_part))
        if "seconds" in measured:
            cpp_ms = 1e3 * measured["seconds"] / max(n, 1)
    elif binary:
        check = {"passed": False, "reason": "not run: the plan is not eligible"}
    # 4-5. projection and recommendation
    projection = DG.digi_projection({"python": 1e3 * py_seconds / max(n, 1), "g4sim_digi": cpp_ms},
                                    int(full["events"]), evaluations)
    g5 = bool(G5_CONFIRMED_SOURCE_SHA256) and binary_info["source_sha256"] == G5_CONFIRMED_SOURCE_SHA256
    decision = DG.digi_recommendation({"eligible": eligible, "binary": bool(binary), "self_check": check, "g5": g5},
                                      projection, threshold)
    out = {"status": "ok", **decision, "eligibility": {"eligible": not eligible, "reasons": eligible},
           "measurement": {"batch": batch, "events": n, "python_seconds": py_seconds,
                           "python_ms_per_event": 1e3 * py_seconds / max(n, 1),
                           "g4sim_digi_ms_per_event": cpp_ms},
           "self_check": check, "projection": projection, "threshold_core_minutes": threshold,
           "g5": {"confirmed": g5, "confirmed_source_sha256": G5_CONFIRMED_SOURCE_SHA256 or None,
                  **({} if g5 else {"label": "G5 not confirmed"})},
           "binary": binary_info, "written": None}
    if apply and decision["recommendation"] == "g4sim_digi":
        written = json.loads(json.dumps(plan))
        written["evaluator"]["digitizer"] = "g4sim_digi"
        for entry in written.get("digi_jobs") or []:
            entry["implementation"] = "g4sim_digi"
            entry["job"] = digitize.job_with_keys({k: v for k, v in entry["job"].items() if k != "keys"})
        calib_io.write_json(apply, written)
        out["written"] = apply
    return out


def _assess_main(args) -> dict:
    plan = calib_io.load_object(args.plan, ("evaluator",))
    contract = calib_io.load_object(args.contract)
    try:
        return digi_assess(plan, Path(args.plan).resolve().parent, contract, args.batch, args.evaluations,
                           args.threshold_core_min, args.apply)
    except AssessRejected as exc:
        return {"status": "rejected", "step": exc.step, "code": exc.code, "class": exc.cls, "error": str(exc)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    ev = sub.add_parser("evaluate")
    ev.add_argument("--plan", required=True)
    ev.add_argument("--theta", required=True)
    ev.add_argument("--batch")
    ak = sub.add_parser("ask")
    for a in ("--plan", "--points", "--state", "--series", "--study"):
        ak.add_argument(a, required=True)
    ak.add_argument("--events", type=int, required=True)
    ak.add_argument("--use", default="design")
    ak.add_argument("--ensemble", default="surrogate")
    tl = sub.add_parser("tell")
    for a in ("--state", "--point", "--run-id"):
        tl.add_argument(a, required=True)
    tl.add_argument("--parts", nargs="+", required=True)
    da = sub.add_parser("digi-assess", help="whether the plan's digitization should run in g4sim_digi (D-2)")
    for a in ("--plan", "--contract", "--batch"):
        da.add_argument(a, required=True)
    da.add_argument("--evaluations", type=int, required=True, help="the number of evaluate calls the study makes")
    da.add_argument("--threshold-core-min", type=float, default=10.0,
                    help="M: g4sim_digi is recommended only above this projected Python time (core-minutes)")
    da.add_argument("--apply", help="write the plan set to g4sim_digi here, only when that is the recommendation")
    args = ap.parse_args(argv)
    if MISSING:  # exit 3, a missing dependency (hep-computing script contract)
        print(json.dumps({"status": "missing-dependency", "reason": f"{MISSING} is not installed: pip install numpy"}))
        return 3

    if args.cmd == "digi-assess":
        return calib_io.run(lambda: calib_io.jsonable(_assess_main(args)))

    def go():
        try:
            if args.cmd == "tell":
                rec = G4simEvaluator.tell(args.state, args.point, args.run_id, [calib_io.load(p) for p in args.parts])
                return {"status": "ok", "point": args.point, "run_id": rec["run_id"]}
            plan = calib_io.load_object(args.plan, ("evaluator",))
            spec = _resolve(plan, Path(args.plan).resolve().parent)
            if spec.get("kind") != KIND:
                raise calib_io.InputError(f"the plan's evaluator kind is {spec.get('kind')!r}, not {KIND}")
            e = engine_evaluator.make({**plan, "evaluator": spec})
            if args.cmd == "evaluate":
                theta = calib_io.load_object(args.theta)
                r = e.evaluate(theta, seeds={"batch": args.batch} if args.batch else None)
                return {"status": "ok", "names": r["names"], "pred": r["pred"], "V_MC": r["V_MC"], "n_eff": r["n_eff"],
                        "node_diag": r["node_diag"], "methods": r["methods"], "batch": r["batch"], "seeds": r["seeds"],
                        "flags": r["flags"], "digitizer": r.get("digitizer"), **({"birks_bound_MeV": r["birks_bound_MeV"]}
                                                                    if "birks_bound_MeV" in r else {})}
            reqs = e.ask(calib_io.load(args.points), args.state, series=args.series, study=args.study,
                         events=args.events, use=args.use, ensemble=args.ensemble)
            return {"status": "ok", "requests": reqs}
        except ResimulationRequired as exc:
            return {"status": "incomplete", "reason": str(exc), "parameters": exc.parameters}
        except (DG.CheckError, digitize.DigiError, source_density.SourceError) as exc:
            return {"status": "rejected", "code": getattr(exc, "code", None), "error": str(exc)}
    return calib_io.run(lambda: calib_io.jsonable(go()))


if __name__ == "__main__":
    sys.exit(main())

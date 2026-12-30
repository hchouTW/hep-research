"""The digitization of scintillation bins (g4sim plan, Sections 10.3 to 10.5, S8): the composition of response.py's normative stages that
g4sim_digi, its C++ build, reproduces. Pure computation: the caller reads and writes files.

A g4sim-digi-job/1 holds everything the draws need: the run seed and replica; the scintillation stage (name, light yield, resolution scale
and the optional yield variation); the channels; per segmentation bin the efficiencies, already taken from the map (analytic, or mapped with
its Dirichlet replica, which draws once per bin and not per event); the photon timing (decay and rise of the component, and the transit:
exponential, or the bin's arrival-time distribution); the sensor and the electronics stages with their names. Bins are rows
(event, volume ID, bin, E^L, E^S, n^L) of edep_visible_ly_split.

For each (event, volume): the yield factor; for each bin, on the volume stream of the stage at sub-index bin, N_b and its multinomial in
channel order, then, if timing is on, one time per detected photon (response.photon_times), given to the channels in channel order; then for
each channel c, cell volume x C + c, the sensor on its channel stream and the electronics on theirs. Every draw comes from the sub-stream
the response-pipeline/1 table names, so the order of events, volumes and bins does not matter (Section 10.2).

Conditions (S9, Section 17): a job may carry `conditions`, a condition-snapshot/1 of its readout whose cells are {volume, channel}, and
`event_time_ns`, each event's time. A channel then takes the conditions of its cell at its event's time: gain_factor multiplies the sensor
gain, threshold replaces the electronics threshold, and a dead channel reads no code. Every draw is still made, so a condition changes no
other channel's numbers. g4sim_digi reads them through a side table its caller resolves in Python (the canonical job's marker
`conditions_table`, see canonical_job): it never parses a snapshot or an event time.
"""
from __future__ import annotations

import math
import struct

from core.simulation import conditions, efficiency_map, response, rng

SCHEMA = "g4sim-digi-job/1"
TRANSIT_KINDS = ("exponential", "mapped")


class DigiError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def check_job(job: dict) -> None:
    if job.get("schema") != SCHEMA:
        raise DigiError("schema", f"{job.get('schema')!r} is not {SCHEMA}")
    channels = job["channels"]
    if not channels or len(set(channels)) != len(channels):
        raise DigiError("channels", "the channels are named once each")
    for bin_index, values in job["efficiencies"].items():
        if len(values) != len(channels) or any(not 0.0 <= value <= 1.0 for value in values) or math.fsum(values) > 1.0:
            raise DigiError("efficiencies", f"bin {bin_index}: {values}")
    timing = job.get("timing")
    if timing is not None:
        if not isinstance(timing, dict) or "transit" not in timing:
            raise DigiError("timing", "timing is null or an object with decay_ns and transit")
        transit = timing["transit"]
        if transit["kind"] not in TRANSIT_KINDS:
            raise DigiError("transit", f"transit {transit['kind']!r}")
        if timing["decay_ns"] <= 0 or timing.get("rise_ns", 0.0) < 0:
            raise DigiError("timing", "decay must be positive and rise not negative")
        if transit["kind"] == "exponential" and not transit.get("transit_ns", 0.0) > 0:
            raise DigiError("transit", "an exponential transit needs a positive transit_ns")
        if transit["kind"] == "mapped" and any(not isinstance(count, int) or count < 0 for counts in transit["counts"].values() for count in counts):
            raise DigiError("transit", "transit counts are non-negative integers")
    electronics = job["electronics"]
    if not isinstance(electronics["bits"], int) or not 1 <= electronics["bits"] <= 62 or not electronics["lsb"] > 0:
        raise DigiError("electronics", "bits is an integer from 1 to 62 and lsb positive (g4sim_digi holds codes in 64 bits)")
    if "conditions" in job:
        snapshot = job["conditions"]
        if snapshot.get("readout") != job["readout"]:
            raise DigiError("conditions", f"the snapshot is of readout {snapshot.get('readout')!r}, the job's is {job['readout']!r}")
        try:
            conditions.check_snapshot(snapshot, fields=("volume", "channel"))
        except conditions.ConditionError as err:
            raise DigiError(err.code, str(err)) from err
        if not isinstance(job.get("event_time_ns"), dict):
            raise DigiError("event-time", "a job with conditions gives each event's time in event_time_ns")
    names = [job["stage"]["name"], job["sensor"]["name"], job["electronics"]["name"]]
    if len(set(names)) != 3:
        raise DigiError("stage-name", "the scintillation, sensor and electronics stages need distinct names")
    refusal = _dark_count_refusal(job["sensor"])
    if refusal:
        raise DigiError("dark-counts", refusal)


def _dark_count_refusal(sensor: dict) -> str | None:
    """Why the mean dark count of a channel, dark_rate_per_ns x gate_ns, is too large to draw, or None. The check is on the job, so it holds for
    Python and for g4sim_digi alike, which the evaluator calls only after check_job. Values that are no finite numbers are refused elsewhere."""
    rate, gate = sensor.get("dark_rate_per_ns"), sensor.get("gate_ns")
    if rate is None or gate is None or type(rate) not in (int, float) or type(gate) not in (int, float):
        return None
    try:
        mean = float(rate * gate)
    except OverflowError:  # an integer beyond the doubles: refused when the job is made canonical, or by the draw
        return None
    if not (math.isfinite(rate) and math.isfinite(gate)):
        return None
    refusal = rng.poisson_mean_refusal(mean)
    return f"dark counts (dark_rate_per_ns x gate_ns): {refusal}" if refusal else None


def from_bits(text: str) -> float:
    """A continuous value of g4sim_digi's output: the 16 hex digits of its IEEE 754 bits."""
    return struct.unpack(">d", bytes.fromhex(text))[0]


TIME_BLOCKS = 64  # keys for 64 blocks of 2^15 photons: 2^21 detected photons in one bin


def job_with_keys(job: dict, blocks: int = TIME_BLOCKS) -> dict:
    """The job for g4sim_digi: the same job with the two key words of every stream it draws from, computed here with canonical/1, so the
    C++ side needs no canonical encoder (g4sim/Philox.hh). A job with conditions gets its keys too (A67)."""
    seed, replica, stage = job["run_seed"], job["replica"], job["stage"]["name"]
    keys = {"stage": list(rng.volume_key(seed, stage, replica)), "yield": list(rng.volume_key(seed, response.YIELD_STAGE, replica)),
            "sensor": list(rng.channel_key(seed, job["readout"], job["sensor"]["name"], replica)),
            "electronics": list(rng.channel_key(seed, job["readout"], job["electronics"]["name"], replica)),
            "time_blocks": [list(rng.volume_key(seed, f"{stage}/time/{block}", replica)) for block in range(blocks)]}
    return {**job, "keys": keys}


INT_REAL_BOUND = 2 ** 53          # an int in a real field (above it C++ would round where Python stays exact)
INT_SCALE_BOUND = 2 ** 26        # an int resolution_scale: rs * rs * ly is the one chain of three int factors
INT64 = 2 ** 63
STAGE_REALS = ("light_yield_per_MeV", "resolution_scale")
SENSOR_REALS = ("gain", "excess_noise", "dark_rate_per_ns", "gate_ns")
ELECTRONICS_REALS = ("noise_sigma", "threshold", "lsb")
INTEGER_FIELDS = {"electronics.bits": (1, 62)}  # integer fields a binding can reach, with their ranges (`bounds`)


def _real(value, where: str, reasons: list, bound: int = INT_REAL_BOUND):
    """A real field as C++ reads it: an int (not bool) with |v| <= bound, or a finite float; float(v), else None."""
    if type(value) is float:
        if math.isfinite(value):
            return value
        reasons.append(f"{where}: not finite ({value!r})")
        return None
    if type(value) is int:
        if abs(value) <= bound:
            return float(value)
        reasons.append(f"{where}: the int {value} is beyond {bound}")
        return None
    reasons.append(f"{where}: {type(value).__name__} is not a JSON number")
    return None


def _integer(value, where: str, reasons: list, low: int = 0, high: int = INT_REAL_BOUND):
    if type(value) is int and low <= value <= high:
        return value
    reasons.append(f"{where}: {value!r} is not an integer in [{low}, {high}]")
    return None


def _key(key, where: str, reasons: list) -> bool:
    try:
        ok = isinstance(key, str) and str(int(key)) == key and -INT64 <= int(key) < INT64
    except ValueError:
        ok = False
    if not ok:
        reasons.append(f"{where}: the key {key!r} is not a canonical int64")
    return ok


def _threshold_ok(value) -> bool:
    """Eligibility of a threshold: an int or float, not bool, with threshold >= 0 (which excludes NaN). A threshold
    below 0 would collide with g4sim_digi's code -1 for "below threshold"."""
    return type(value) in (int, float) and value >= 0


def canonical_job(job: dict, bounds: dict | None = None, *, route: str | None = None) -> tuple:
    """(the job g4sim_digi reads, written in one fixed form, or None; the reasons it cannot be). Pure, never raises.

    Eligibility (task g4sim-digi WP1a item 7): every threshold an int or float >= 0, the snapshot's defaults and rows
    included; not PDE route 1; a `conditions` key (even null) needs a snapshot object. Canonical form (item 3): every
    field ReadJob reads present with the JSON type it needs, real fields as float (an int real field within 2^53, 2^26
    for resolution_scale; finite floats), integer fields true ints in [0, 2^53], keys of efficiencies and transit counts
    canonical int64, stage.name copied, the `keys` of job_with_keys copied; run_seed, replica, readout, the stage names
    and event_time_ns dropped; `conditions` replaced by the marker `conditions_table`, written here as None for the
    caller to fill with the side table's {id, cells, bytes} (WP3: the side table depends on the call's bin rows, and
    g4sim_digi refuses a null marker). `bounds` ({field: (low, high)} of a theta-bound field over its declared range
    after the binding, e.g. "electronics.threshold") adds the design-time range checks. Call it on the job that runs
    (Python's reference runs on the original job)."""
    reasons: list = []
    try:
        out = _canonical(job, bounds or {}, route, reasons)
    except Exception as exc:              # a malformed document: a refusal, never an exception
        reasons.append(f"job: {type(exc).__name__}: {exc}")
        out = None
    if reasons:
        return None, reasons
    _assert_preserved(job, out)                  # a canonicalizer defect, not a refusal: it is raised
    return out, reasons


def _canonical(job, bounds, route, reasons):
    if not isinstance(job, dict):
        reasons.append("job: not an object")
        return None
    if route == "1":
        reasons.append("pde: route 1 thins per photon in Python only")
    out: dict = {"schema": job.get("schema")}
    if "conditions" in job:
        _conditions_thresholds(job["conditions"], reasons)
        out["conditions_table"] = None
    if job.get("schema") != SCHEMA:
        reasons.append(f"schema: {job.get('schema')!r}")
    stage = job.get("stage")
    if not isinstance(stage, dict) or "name" not in stage:
        reasons.append("stage: an object with a name")
        return None
    st = {"name": stage["name"]}
    for f in STAGE_REALS:
        if f not in stage:
            reasons.append(f"stage.{f}: missing")
            continue
        st[f] = _real(stage[f], f"stage.{f}", reasons, INT_SCALE_BOUND if f == "resolution_scale" else INT_REAL_BOUND)
    if "yield_relative_width" in stage:
        st["yield_relative_width"] = _real(stage["yield_relative_width"], "stage.yield_relative_width", reasons)
    out["stage"] = st
    channels = job.get("channels")
    if not isinstance(channels, list) or not channels:
        reasons.append("channels: a non-empty list")
        return None
    out["channels"] = list(channels)
    eff = job.get("efficiencies")
    if not isinstance(eff, dict):
        reasons.append("efficiencies: an object")
        return None
    out["efficiencies"] = {}
    for k, values in eff.items():
        if not _key(k, "efficiencies", reasons):
            continue
        if not isinstance(values, list) or len(values) != len(channels):
            reasons.append(f"efficiencies[{k}]: one value per channel")
            continue
        out["efficiencies"][k] = [_real(v, f"efficiencies[{k}]", reasons) for v in values]
    timing = job.get("timing")
    if timing is not None:
        out["timing"] = _canonical_timing(timing, reasons)
    for name, fields in (("sensor", SENSOR_REALS), ("electronics", ELECTRONICS_REALS)):
        doc = job.get(name)
        if not isinstance(doc, dict):
            reasons.append(f"{name}: an object")
            return None
        out[name] = {}
        for f in fields:
            if f not in doc:
                reasons.append(f"{name}.{f}: missing")
                continue
            out[name][f] = _real(doc[f], f"{name}.{f}", reasons)
    el = job["electronics"]
    if "threshold" in el and not _threshold_ok(el["threshold"]):
        reasons.append(f"electronics.threshold: {el['threshold']!r} is not a number >= 0 (code -1 collision)")
    if "bits" not in el:
        reasons.append("electronics.bits: missing")
    else:
        out["electronics"]["bits"] = _integer(el["bits"], "electronics.bits", reasons, 1, 62)
    for field, (low, high) in sorted(bounds.items()):
        if field.endswith("threshold") and not (_threshold_ok(low) and _threshold_ok(high)):
            reasons.append(f"{field}: its range [{low!r}, {high!r}] reaches below 0 (code -1 collision)")
        if field in INTEGER_FIELDS:                  # an integer field bound as theta: the integer rule over its range
            for v in (low, high):
                _integer(v, f"{field} range", reasons, *INTEGER_FIELDS[field])
            continue
        bound = INT_SCALE_BOUND if field.endswith("resolution_scale") else INT_REAL_BOUND
        for v in (low, high):
            _real(v, f"{field} range", reasons, bound)
    if "keys" in job:
        out["keys"] = _canonical_keys(job["keys"], reasons)
    else:
        reasons.append("keys: missing (digitize.job_with_keys)")
    return out


def _conditions_thresholds(snapshot, reasons):
    """Eligibility of a snapshot, checked statically over its defaults and every row (WP1a item 7): each threshold an
    int or float >= 0. The cell values themselves are checked when the side table is built."""
    if not isinstance(snapshot, dict):
        reasons.append("conditions: a condition-snapshot/1 object")
        return
    places = [("conditions.defaults", snapshot.get("defaults") or {})]
    for at, iov in enumerate(snapshot.get("iovs") or []):
        places += [(f"conditions.iovs[{at}].rows[{k}]", row) for k, row in enumerate(iov.get("rows") or [])]
    for where, values in places:
        if isinstance(values, dict) and "threshold" in values and not _threshold_ok(values["threshold"]):
            reasons.append(f"{where}.threshold: {values['threshold']!r} is not a number >= 0 (code -1 collision)")


def real_field(value, where: str, bound: int = INT_REAL_BOUND) -> list:
    """The reasons a real value cannot be written for g4sim_digi ([] when it can): an int (not bool) with |v| <= bound,
    or a finite float (WP1a item 3). Used for the cell values of the conditions side table."""
    reasons: list = []
    _real(value, where, reasons, bound)
    return reasons


def _canonical_timing(timing, reasons):
    if not isinstance(timing, dict):
        reasons.append("timing: null or an object")
        return None
    out = {}
    for f in ("decay_ns", "rise_ns"):
        if f in timing or f == "decay_ns":
            if f not in timing:
                reasons.append("timing.decay_ns: missing")
                continue
            out[f] = _real(timing[f], f"timing.{f}", reasons)
    transit = timing.get("transit")
    if not isinstance(transit, dict) or transit.get("kind") not in TRANSIT_KINDS:
        reasons.append("timing.transit: exponential or mapped")
        return out
    t = {"kind": transit["kind"]}
    if transit["kind"] == "exponential":
        if "transit_ns" not in transit:
            reasons.append("timing.transit.transit_ns: missing")
        else:
            t["transit_ns"] = _real(transit["transit_ns"], "timing.transit.transit_ns", reasons)
    else:
        edges, counts = transit.get("edges_ns"), transit.get("counts")
        if not isinstance(edges, list) or not isinstance(counts, dict):
            reasons.append("timing.transit: mapped needs edges_ns and counts")
            return out
        t["edges_ns"] = [_real(v, "timing.transit.edges_ns", reasons) for v in edges]
        t["counts"] = {}
        for k, row in counts.items():
            if not _key(k, "timing.transit.counts", reasons):
                continue
            if not isinstance(row, list):
                reasons.append(f"timing.transit.counts[{k}]: a list")
                continue
            t["counts"][k] = [_integer(v, f"timing.transit.counts[{k}]", reasons) for v in row]
    out["transit"] = t
    return out


def _canonical_keys(keys, reasons):
    def pair(v, where):
        if isinstance(v, list) and len(v) == 2 and all(type(x) is int and 0 <= x < 2 ** 32 for x in v):
            return list(v)
        reasons.append(f"keys.{where}: two 32-bit words")
        return None
    if not isinstance(keys, dict):
        reasons.append("keys: an object")
        return None
    out = {k: pair(keys.get(k), k) for k in ("stage", "yield", "sensor", "electronics")}
    blocks = keys.get("time_blocks")
    if isinstance(blocks, list):
        out["time_blocks"] = [pair(v, "time_blocks") for v in blocks]
    else:
        reasons.append("keys.time_blocks: a list")
    return out


def _assert_preserved(job, out):
    """Every value written for a field C++ reads equals the original numerically (task g4sim-digi WP1a item 3)."""
    def same(a, b):
        assert type(b) in (float, int) and float(repr(b)) == b and a == b, (a, b)
    for f, v in out["stage"].items():
        if f != "name":
            same(job["stage"][f], v)
    for k, row in out["efficiencies"].items():
        for a, b in zip(job["efficiencies"][k], row):
            same(a, b)
    for name in ("sensor", "electronics"):
        for f, v in out[name].items():
            same(job[name][f], v)


def canonical_bins(rows) -> list:
    """The reasons bin rows (event, volume, bin, E^L, E^S, n^L) cannot go to g4sim_digi, [] when they can: the energies
    Python floats (written as hex floats; an int or bool energy would be evaluated exactly by Python), n^L a true int in
    [0, 2^53], and event, volume and bin true ints within int64. Pure, never raises."""
    reasons = []
    for r in rows:
        try:
            e, v, b, large, small, n = r
        except (TypeError, ValueError):
            reasons.append(f"bin row {r!r}: six fields")
            continue
        if not all(type(x) is int and -INT64 <= x < INT64 for x in (e, v, b)):
            reasons.append(f"bin row {r!r}: event, volume and bin are int64 integers")
        if type(large) is not float or type(small) is not float:
            reasons.append(f"bin row {r!r}: the energies are floats")
        if type(n) is not int or not 0 <= n <= INT_REAL_BOUND:
            reasons.append(f"bin row {r!r}: n^L is an integer in [0, 2^53]")
        if len(reasons) >= 5:
            break
    return reasons


def _transit_document(job: dict) -> dict | None:
    """An efficiency-map/1 skeleton holding only what response.photon_times reads of a mapped transit."""
    transit = job["timing"]["transit"]
    if transit["kind"] != "mapped":
        return None
    rows = [{"bin": int(index), "transit_counts": counts} for index, counts in sorted(transit["counts"].items(), key=lambda item: int(item[0]))]
    return {"form": {"kind": efficiency_map.FORM, "transit_edges_ns": transit["edges_ns"], "bins": rows}}


def digitize(job: dict, rows: list) -> tuple[list, list]:
    """(channel rows, time rows). A channel row is (event, volume, channel index, photoelectrons, charge, code or None); a time row is
    (event, volume, bin, channel index, time in ns). Rows come out sorted by event, volume, then channel (and bin for times)."""
    check_job(job)
    stage, sensor, electronics = job["stage"], job["sensor"], job["electronics"]
    document = {"run_seed": job["run_seed"], "replica": job["replica"]}
    pipeline_stage = {"name": stage["name"], "parameters": {"light_yield_per_MeV": {"value": stage["light_yield_per_MeV"]},
                                                            "resolution_scale": {"value": stage["resolution_scale"]}}}
    count = len(job["channels"])
    timing = job.get("timing")
    transit_document = _transit_document(job) if timing else None
    sensor_key = rng.channel_key(job["run_seed"], job["readout"], sensor["name"], job["replica"])
    electronics_key = rng.channel_key(job["run_seed"], job["readout"], electronics["name"], job["replica"])
    grouped: dict = {}
    for event, volume, bin_index, large, small, steps in rows:
        if not (math.isfinite(large) and math.isfinite(small)):
            raise DigiError("bin-energy", f"event {event}, volume {volume}, bin {bin_index}: energies must be finite")
        bins = grouped.setdefault((event, volume), {})
        if bin_index in bins:
            raise DigiError("bin-twice", f"event {event}, volume {volume}: bin {bin_index} appears twice")
        bins[bin_index] = (large, small, steps)
    channel_rows, time_rows = [], []
    for (event, volume), bins in sorted(grouped.items()):
        factor = response.yield_factor(document, event, volume, stage.get("yield_relative_width", 0.0))
        key = rng.volume_key(job["run_seed"], stage["name"], job["replica"])
        photoelectrons = [0] * count
        for bin_index in sorted(bins):
            large, small, steps = bins[bin_index]
            efficiencies = job["efficiencies"].get(str(bin_index))
            if efficiencies is None:
                raise DigiError("efficiencies", f"bin {bin_index} has no efficiencies")
            stream = rng.SubStream(key, event, volume, bin_index)
            photons = response.bin_photons(stream, pipeline_stage["parameters"]["light_yield_per_MeV"]["value"],
                                           pipeline_stage["parameters"]["resolution_scale"]["value"], large, small, steps, factor)
            counts = stream.multinomial(photons, efficiencies)[:count]
            for at, drawn in enumerate(counts):
                photoelectrons[at] += drawn
            if timing and sum(counts):
                times = response.photon_times(document, stage["name"], event, volume, bin_index, sum(counts), timing["decay_ns"],
                                              timing["transit"].get("transit_ns", 0.0), transit_document, timing.get("rise_ns", 0.0))
                start = 0
                for at, drawn in enumerate(counts):
                    time_rows += [(event, volume, bin_index, at, value) for value in times[start:start + drawn]]
                    start += drawn
        for at in range(count):
            cell = volume * count + at
            state = {"gain_factor": 1.0, "dead": False}
            if "conditions" in job:
                time = job["event_time_ns"].get(str(event))
                if time is None:
                    raise DigiError("event-time", f"event {event} has no time")
                try:
                    state = conditions.at(job["conditions"], time, {"volume": volume, "channel": at})
                except conditions.ConditionError as err:
                    raise DigiError(err.code, str(err)) from err
            charge = response.sensor_response(rng.SubStream(sensor_key, event, cell), photoelectrons[at], sensor["gain"] * state["gain_factor"],
                                              sensor["excess_noise"], sensor["dark_rate_per_ns"], sensor["gate_ns"])
            code = response.electronics_response(rng.SubStream(electronics_key, event, cell), charge, electronics["noise_sigma"],
                                                 state.get("threshold", electronics["threshold"]), electronics["lsb"], electronics["bits"])
            if state["dead"]:
                code = None
            channel_rows.append((event, volume, at, photoelectrons[at], charge, code))
    time_rows.sort(key=lambda row: row[:4])  # stable: within a (event, volume, bin, channel) the draw order is kept
    return channel_rows, time_rows

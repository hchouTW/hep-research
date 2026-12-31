"""Task g4sim-digi WP1a item 9: the differential fuzz test of g4sim_digi against core/simulation/digitize.py, the
normative Python digitizer, through the evaluator's own path (adapters/geant4/assets/g4sim_simcal_eval.py).

Each job follows WP1a item 3: `check_job`, eligibility, `job_with_keys`, the canonical job (`eligible_job`), then
`g4sim_digi --no-times` (`run_g4sim_digi`), with the error rule of item 5 (`G4simEvaluator._digitize_cpp`); the Python
reference (`digitize.digitize`) runs on the ORIGINAL job. Exactly one outcome of item 9's table (WP1a column) holds:

- both succeed: identical channel rows (ints exact, charges as float.hex);
- both fail: g4sim_digi exits 2 (never a signal or another code) and the evaluator re-raises the reference's exception;
- class (a) or (b) of item 5: g4sim_digi exits 2 naming the class (transit-edges, int64-range), the reference gives a
  value, and the evaluator gives evaluator.digitizer_divergence;
- refused before C++: check_job raised (the evaluator re-raises it), or the job is ineligible or not canonical
  (evaluator.digitizer_ineligible), with its reason, and g4sim_digi never ran.
Anything else fails the run, printing the job and the bin rows (repr: exact for NaN, big ints and non-str keys).

The generator is seeded (HEP_G4SIM_DIGI_FUZZ_SEED, else random; printed): a valid base job and bin table, each field
perturbed with the fixed probability PERTURB_P, plus a fixed set of deliberate jobs every run (each C++-stricter class,
each canonical refusal, and NaN, +-inf, subnormal, huge, negative and huge int literals in every numeric field). Tiers:
the fast tier (default) runs FAST_N jobs; HEP_SLOW_TESTS=1 runs SLOW_N within SLOW_BUDGET_S, asserted here;
HEP_G4SIM_DIGI_FUZZ_N sets the count. Skipped without a C++ compiler, and on hosts other than Linux x86_64
(HEP_G4SIM_DIGI_TEST_ANY_HOST=1 runs it there).

Halves: the WP1a half above, and the WP1b half (coupled_digitize, the normative quantile coupling, against the hybrid of
WP1b through the evaluator's coupling quantile), with its own generator (QUANTILE_TIMING_OFF of its base jobs with timing
off and no conditions; bins whose N_b could fall where scipy's binomial quantile function is impractically slow are
redrawn, the same for both sides) and classifier (item 9's WP1b column: identical rows, the same exception class at
whatever step, class (b) in mode 2 or in the Python step's exact sum, refused before C++ with its reason, including
coupling quantile's refusal of timing); WP3 adds the row SIDE_TABLE to the halves' rows."""
from __future__ import annotations

import copy
import math
import os
import random
import subprocess
import sys
import tempfile
import time
import types
import unittest
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "adapters" / "geant4" / "assets"))

import g4sim_digi_support as GS  # noqa: E402
import g4sim_simcal_eval as E  # noqa: E402
from core.simcal import design_g4sim as DG  # noqa: E402
from core.simulation import conditions, digitize  # noqa: E402

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
FAST_N, SLOW_N = 800, 10_000
SLOW_BUDGET_S = 600.0                 # WP1a item 9: the slow tier's own budget
PERTURB_P = 0.02                      # per field (item 9 validation: at most 0.4)
NAN_WIDTH_P = 0.005                   # NaN yield_relative_width: a small fixed fraction (about 0.43 s each in Python)
BOTH_SUCCEED_FLOOR = 0.30
PHOTONS_PER_BIN, PHOTONS_PER_JOB = 10 ** 4, 10 ** 5   # the cap on detected photons in timing jobs

BOTH_SUCCEED, BOTH_FAIL, STRICTER, REFUSED = "both succeed", "both fail", "class (a) or (b)", "refused before C++"
SIDE_TABLE = "side-table build raised"   # WP3: the conditions side table's build raised; C++ not run
OUTCOME_ROWS = (BOTH_SUCCEED, BOTH_FAIL, STRICTER, REFUSED)
STRICTER_CLASSES = {"transit-edges:": "(a)", "int64-range:": "(b)"}   # the closed list of item 5, by g4sim_digi's code

NAN, INF = float("nan"), float("inf")
DOUBLE_MAX = 1.7976931348623157e308


# ------------------------------------------------------------------ cases and outcomes
@dataclass
class Case:
    job: dict
    rows: list
    route: str | None = None
    labels: list = field(default_factory=list)
    expect: tuple | None = None          # deliberate jobs: (row, a substring of the detail)
    raw_conditions_null: bool = False    # also send the job raw to g4sim_digi with "conditions": null (exit 2)

    def text(self) -> str:
        return f"labels={self.labels} route={self.route!r}\njob={self.job!r}\nrows={self.rows!r}"


@dataclass
class Result:
    row: str
    detail: str
    kind: str = ""              # the histogram's sub-row: the refusal's field or step, the error codes, the class


class Unallowed(AssertionError):
    pass


class Recorder:
    """Stands in for the evaluator module's `subprocess`: runs and records each call."""

    def __init__(self):
        self.calls = []

    def run(self, *args, timeout=None, **kwargs):
        done = subprocess.run(*args, timeout=timeout or 600, **kwargs)
        self.calls.append(done)
        return done


# ------------------------------------------------------------------ the WP1a classifier
def _same_rows(a: list, b: list) -> bool:
    return GS.exact(a) == GS.exact(b) and [type(r[5]) for r in a] == [type(r[5]) for r in b]


def job_outcome(recorder: Recorder, case: Case) -> Result:
    """The evaluator's run order on the job and the reference on the original; raises Unallowed off the table."""
    job, rows = copy.deepcopy(case.job), copy.deepcopy(case.rows)
    recorder.calls.clear()
    stub = types.SimpleNamespace(coupling="g4sim", digitizer="g4sim_digi")
    out, err = None, None
    try:
        if case.route is not None:       # _digitize refuses route 1 before _digitize_cpp; eligible_job carries the rule
            E.eligible_job(copy.deepcopy(case.job), copy.deepcopy(case.rows), route=case.route)
        out = E.G4simEvaluator._digitize_cpp(stub, job, rows)
    except Exception as exc:  # noqa: BLE001 - every exception is classified below
        err = exc
    if not recorder.calls:
        return side_table_outcome(case, out, err, GS.reference) or _refused(case, out, err)
    if len(recorder.calls) != 1 or recorder.calls[0].args[1] != "--no-times":
        raise Unallowed(f"g4sim_digi ran {len(recorder.calls)} times, or not with --no-times")
    done = recorder.calls[0]
    code = done.returncode
    if code not in (0, 2):
        raise Unallowed(f"g4sim_digi exited {code} (a signal when negative): {done.stderr.strip()[-300:]}")
    ref = GS.reference(copy.deepcopy(case.job), copy.deepcopy(case.rows))
    if code == 0:
        if ref[0] == "raise":
            raise Unallowed(f"Python raises {type(ref[1]).__name__}: {ref[1]}; g4sim_digi exits 0 "
                            f"(evaluator: {type(err).__name__ if err else 'rows'})")
        if err is not None:
            raise Unallowed(f"g4sim_digi exits 0 but the evaluator raised {type(err).__name__}: {err}")
        if not _same_rows(out, ref[1]):
            diff = [(a, b) for a, b in zip(GS.exact(out), GS.exact(ref[1])) if a != b][:3]
            raise Unallowed(f"channel rows differ ({len(out)} C++, {len(ref[1])} Python), first: {diff}")
        return Result(BOTH_SUCCEED, "identical rows")
    stderr = done.stderr.strip()
    if ref[0] == "raise":
        if type(err) is not type(ref[1]):
            raise Unallowed(f"Python raises {type(ref[1]).__name__}: {ref[1]}; the evaluator raised "
                            f"{type(err).__name__}: {err}")
        cpp = stderr.split("g4sim_digi: ", 1)[-1].split(":")[0][:40]
        return Result(BOTH_FAIL, f"{type(ref[1]).__name__}: {ref[1]} / {stderr}", f"{type(ref[1]).__name__} / {cpp}")
    klass = next((k for tag, k in STRICTER_CLASSES.items() if tag in stderr), None)
    if klass is None:
        raise Unallowed(f"Python gives a value; g4sim_digi exits 2 outside the closed list (a), (b): {stderr[-300:]}")
    if not (isinstance(err, DG.CheckError) and err.code == "evaluator.digitizer_divergence"):
        raise Unallowed(f"class {klass}: the evaluator gave {type(err).__name__}: {err}, not digitizer_divergence")
    return Result(STRICTER, f"{klass} {stderr}", f"{klass} {stderr.split('g4sim_digi: ', 1)[-1][:60]}")


def _refused(case: Case, out, err) -> Result:
    if err is None:
        raise Unallowed(f"g4sim_digi never ran, yet the evaluator returned {out!r:.200}")
    if isinstance(err, DG.CheckError):
        if err.code != "evaluator.digitizer_ineligible":
            raise Unallowed(f"refused with {err.code}: {err}")
        reasons = str(err).split("g4sim_digi: ", 1)[-1]
        first = reasons.split("; ")[0]
        kind = "bin row: " + first.rsplit("): ", 1)[-1] if first.startswith("bin row") else first.split(":")[0].split("[")[0]
        return Result(REFUSED, f"ineligible: {reasons}", "ineligible " + kind)
    try:
        digitize.check_job(copy.deepcopy(case.job))
    except Exception as exc:  # noqa: BLE001
        if type(exc) is not type(err):
            raise Unallowed(f"check_job raises {type(exc).__name__}, the evaluator {type(err).__name__}") from err
        return Result(REFUSED, f"check_job: {type(err).__name__}: {err}",
                      f"check_job {type(err).__name__} {getattr(err, 'code', '')}".strip())
    # check_job passed and eligibility never raises: the step that raised is job_with_keys (a field Python reads for the
    # stream keys, e.g. run_seed); accepted as a refusal only where the reference raises the same
    ref = GS.reference(copy.deepcopy(case.job), copy.deepcopy(case.rows))
    if ref[0] != "raise" or type(ref[1]) is not type(err):
        raise Unallowed(f"the evaluator raised {type(err).__name__}: {err} before g4sim_digi, the reference "
                        f"{'gives a value' if ref[0] == 'ok' else type(ref[1]).__name__}")
    return Result(REFUSED, f"job_with_keys: {type(err).__name__}: {err}", f"job_with_keys {type(err).__name__}")


def side_table_outcome(case: Case, out, err, reference: Callable) -> Result | None:
    """WP3: no C++ run, a job with conditions that passed check_job and the canonical job, and whose side table's
    build raised something other than a refusal: the evaluator re-raised the reference's exception, or gave
    evaluator.digitizer_divergence when the reference gives a value. None when the case is not that."""
    job, rows = copy.deepcopy(case.job), copy.deepcopy(case.rows)
    if "conditions" not in job or err is None:
        return None
    try:
        E.eligible_job(copy.deepcopy(job), copy.deepcopy(rows), route=case.route)
    except Exception:  # noqa: BLE001 - refused earlier: not this row
        return None
    try:
        E.conditions_table(copy.deepcopy(job), copy.deepcopy(rows))
    except DG.CheckError as exc:
        if exc.code == "evaluator.digitizer_ineligible":
            return None
        raised = exc
    except Exception as exc:  # noqa: BLE001
        raised = exc
    else:
        raise Unallowed(f"C++ never ran though the side table builds; the evaluator raised {type(err).__name__}: {err}")
    ref = reference(copy.deepcopy(job), copy.deepcopy(rows))
    if ref[0] == "raise":
        if type(err) is not type(ref[1]):
            raise Unallowed(f"side table raised {type(raised).__name__}; the reference {type(ref[1]).__name__}, the "
                            f"evaluator {type(err).__name__}: {err}")
        return Result(SIDE_TABLE, f"{type(raised).__name__}: {raised} / reference {type(ref[1]).__name__}",
                      f"{type(raised).__name__} / {type(ref[1]).__name__} {getattr(ref[1], 'code', '')}".strip())
    if not (isinstance(err, DG.CheckError) and err.code == "evaluator.digitizer_divergence"):
        raise Unallowed(f"side table raised {type(raised).__name__}, the reference gives a value, the evaluator "
                        f"{type(err).__name__}: {err}")
    return Result(SIDE_TABLE, f"{type(raised).__name__}: {raised} / divergence", f"{type(raised).__name__} / divergence")


def conditions_deliberate(r: random.Random) -> list:
    """WP3 cases for both halves (timing off): conditions that run (gain factors, overrides, dead channels, an IOV split
    mid-run above 2^53), a side table whose build raises (no-iov, a missing event time, a TypeError), refusals of cell
    values, and class (b) for photoelectrons plus dark counts above 2^53 in a conditions job."""
    def rich(c):
        rich_snapshot(random.Random(r.random()), c)

    def plain(c, **defaults):          # every cell on the snapshot's defaults
        rich(c)
        for iov in c.job["conditions"]["iovs"]:
            iov["rows"] = []
        c.job["conditions"]["defaults"] = defaults

    def at_cell0(c, **values):
        c.job["conditions"]["iovs"][0]["rows"] = [{"cell": {"volume": 0, "channel": 0}, **values}]
        c.job["conditions"]["iovs"][1]["rows"] = []

    out = []
    for at in range(3):
        out.append(_with(base_case(r, "off"), f"conditions rich {at}", rich, (BOTH_SUCCEED, "")))
    out += [
        _with(base_case(r, "off"), "conditions no-iov",
              lambda c: (rich(c), c.job["event_time_ns"].update({str(c.rows[0][0]): 1})), (SIDE_TABLE, "ConditionError")),
        _with(base_case(r, "off"), "conditions missing event time",
              lambda c: (rich(c), c.job["event_time_ns"].pop(str(c.rows[0][0]))), (SIDE_TABLE, "DigiError")),
        _with(base_case(r, "off"), "conditions float gain, gain_factor '2' (TypeError)",
              lambda c: (plain(c, gain_factor="2"), c.job["sensor"].update(gain=1.5)),
              (SIDE_TABLE, "TypeError")),
        _with(base_case(r, "off"), "conditions int gain, gain_factor '2' (a string: refused)",
              lambda c: (plain(c, gain_factor="2"), c.job["sensor"].update(gain=3)),
              (REFUSED, "not a JSON number")),
        _with(base_case(r, "off"), "conditions gain_factor nan (refused)",
              lambda c: plain(c, gain_factor=NAN), (REFUSED, "not finite")),
        _with(base_case(r, "off"), "conditions threshold -1 (refused statically)",
              lambda c: (rich(c), c.job["conditions"].update(defaults={"threshold": -1})), (REFUSED, "threshold")),
        _with(_single(r, ly=1.0, large=2.0 ** 54), "(b) conditions job with photoelectrons above 2^53",
              lambda c: (rich(c), c.job["sensor"].update(gain=3), at_cell0(c, gain_factor=1),
                         c.job["event_time_ns"].update({"0": c.job["conditions"]["iovs"][0]["start_ns"]})), (STRICTER, "(b)")),
        _with(_single(r, ly=1000.0, large=1.0), "conditions dead channel, lsb subnormal (raises as alive)",
              lambda c: (rich(c), at_cell0(c, dead=True), c.job["electronics"].update(lsb=5e-324, threshold=0.0),
                         c.job["event_time_ns"].update({"0": c.job["conditions"]["iovs"][0]["start_ns"]})),
              (BOTH_FAIL, "OverflowError")),
    ]
    return out


def raw_conditions_null(binary: Path, folder: Path, case: Case) -> str | None:
    """`"conditions": null` sent raw to g4sim_digi (check_job raises first in Python): it must exit 2 (the job keyed as it
    is, and its canonical form when it has one, with the key added). None when it does, and None for a bin table the
    binary's input cannot carry (rows refused by canonical_bins, such as a row of five fields: nothing to write)."""
    if digitize.canonical_bins(case.rows):
        return None
    job = {k: v for k, v in case.job.items() if k != "conditions"}
    try:
        keyed = digitize.job_with_keys(job)
    except Exception:  # noqa: BLE001 - a job without the fields of the stream keys goes as it is
        keyed = job
    canonical, _ = digitize.canonical_job(keyed)
    problems = []
    for doc in (keyed, canonical):
        if doc is None:
            continue
        got = GS.run(binary, folder, {**doc, "conditions": None}, case.rows, no_times=True)
        if got.code != 2:
            problems.append(f"g4sim_digi exited {got.code} on \"conditions\": null: {got.stderr.strip()[-200:]}")
    return "; ".join(problems) or None


# ------------------------------------------------------------------ the generator
def base_case(r: random.Random, timing: str | None = None) -> Case:
    """A valid job and bin table: 1-4 channels, 1-6 bins, up to 4 events x 3 volumes; timing off, exponential or
    mapped; small photon counts with timing on (the reference loops per photon)."""
    if timing is None:
        timing = r.choice(["off", "off", "exponential", "mapped"])
    channels = r.randint(1, 4)
    nbins = r.randint(1, 6)
    names = [f"c{at}" for at in range(channels)]
    eff = {}
    for b in range(nbins):
        top = r.uniform(0.05, 0.95)
        eff[str(b)] = [r.uniform(0, top / channels) for _ in range(channels)]
    real = (lambda lo, hi: r.uniform(lo, hi) if r.random() < 0.8 else int(r.uniform(lo, hi)) or 1)
    stage = {"name": "scintillation", "light_yield_per_MeV": real(5.0, 200.0),
             "resolution_scale": r.choice([r.uniform(0.0, 2.0), 0.0, 1, 0.5])}
    if r.random() < 0.3:
        stage["yield_relative_width"] = r.choice([r.uniform(0.0, 0.3), 0, 0.0])
    job = {"schema": digitize.SCHEMA, "run_seed": r.randrange(2 ** 31), "replica": r.choice([0, 0, 0, 1, 3]),
           "readout": "bar", "channels": names, "stage": stage, "efficiencies": eff,
           "sensor": {"name": "sensor", "gain": r.choice([real(0.5, 2.0), 10 ** 6, 1.0]), "excess_noise": r.uniform(0, 0.3),
                      "dark_rate_per_ns": r.choice([r.uniform(0, 1e-3), 0.0, 0.05]), "gate_ns": real(10.0, 200.0)},
           "electronics": {"name": "electronics", "noise_sigma": r.uniform(0, 2.0), "threshold": real(0.0, 5.0),
                           "lsb": r.choice([r.uniform(0.05, 1.0), 1]), "bits": r.randint(1, 16)}}
    if timing == "exponential":
        job["timing"] = {"decay_ns": r.uniform(1, 10), "transit": {"kind": "exponential", "transit_ns": r.uniform(0.5, 5)}}
    elif timing == "mapped":
        cells = r.randint(2, 8)
        edges = sorted(r.uniform(0, 50) for _ in range(cells + 1))
        counts = {}
        for b in range(nbins):
            row = [r.randint(0, 20) for _ in range(cells)]
            row[r.randrange(cells)] += 1
            counts[str(b)] = row
        job["timing"] = {"decay_ns": r.uniform(1, 10), "transit": {"kind": "mapped", "edges_ns": edges, "counts": counts}}
    if timing != "off" and r.random() < 0.4:
        job["timing"]["rise_ns"] = r.choice([0.0, r.uniform(0, 2)])
    timed = timing != "off"
    emax = 0.3 if timed else r.choice([0.3, 5.0, 5.0, 200.0])
    rows = []
    for e in r.sample(range(6), r.randint(1, 4)):
        for v in r.sample(range(4), r.randint(1, 3)):
            for b in r.sample(range(nbins), r.randint(1, nbins)):
                large = r.uniform(0, emax)
                rows.append((e, v, b, large, r.uniform(0, emax * 0.2), r.randint(0, 40)))
    r.shuffle(rows)
    return Case(job, rows, labels=[f"timing {timing}"])


def _timed(case: Case) -> bool:
    return isinstance(case.job.get("timing"), dict)


def _numeric_slots(case: Case) -> list:
    """(name, container, key) of every numeric field present, and the optional ones that may be added."""
    job, slots = case.job, []
    for part, names in (("stage", ("light_yield_per_MeV", "resolution_scale", "yield_relative_width")),
                        ("sensor", digitize.SENSOR_REALS), ("electronics", digitize.ELECTRONICS_REALS + ("bits",))):
        for f in names:
            slots.append((f"{part}.{f}", job[part], f))
    slots += [("run_seed", job, "run_seed"), ("replica", job, "replica")]
    b = next(iter(job["efficiencies"]))
    slots.append(("efficiencies[]", job["efficiencies"][b], 0))
    if _timed(case):
        t = job["timing"]
        slots += [("timing.decay_ns", t, "decay_ns"), ("timing.rise_ns", t, "rise_ns")]
        tr = t["transit"]
        if tr["kind"] == "exponential":
            slots.append(("timing.transit.transit_ns", tr, "transit_ns"))
        else:
            slots.append(("timing.transit.edges_ns[]", tr["edges_ns"], 0))
            slots.append(("timing.transit.counts[]", tr["counts"][next(iter(tr["counts"]))], 0))
    if case.rows:
        for at, name in enumerate(("row.event", "row.volume", "row.bin", "row.E_large", "row.E_small", "row.n")):
            slots.append((name, case.rows, (0, at)))
    return slots


def _get(container, key):
    if isinstance(key, tuple):
        return container[key[0]][key[1]]
    return container.get(key, 0.0) if isinstance(container, dict) else container[key]


def _set(container, key, value):
    if isinstance(key, tuple):
        row = list(container[key[0]])
        row[key[1]] = value
        container[key[0]] = tuple(row)
    else:
        container[key] = value


PHOTON_FIELDS = {"stage.light_yield_per_MeV", "stage.resolution_scale", "stage.yield_relative_width", "row.E_large",
                 "row.E_small", "row.n"}
BIG_LABELS = {"huge", "huge-max", "int 10**400", "int -10**400", "int 2**53+1", "int 2**26+1", "int 2**53", "huge-1e18"}


def bad_values(v) -> list:
    """(label, value) of item 9's first bullet and the type errors of item 3's table."""
    finite = type(v) in (int, float) and math.isfinite(v)
    out = [("nan", NAN), ("+inf", INF), ("-inf", -INF), ("subnormal", 5e-324), ("subnormal", 2.0 ** -1060),
           ("huge", 1e300), ("huge-max", DOUBLE_MAX), ("huge-1e18", 1e18),
           ("negative", -abs(v) if finite and v else -1.0), ("negative", -1),
           ("int 10**400", 10 ** 400), ("int -10**400", -10 ** 400), ("int 2**53+1", 2 ** 53 + 1), ("int 2**53", 2 ** 53),
           ("int 2**26+1", 2 ** 26 + 1), ("bool", True), ("bool", False), ("string", "1.5"), ("null", None),
           ("list", [v]), ("zero", 0), ("zero", -0.0)]
    if finite:
        out += [("int", int(v)), ("float", float(v))]
    return out


def perturb_numeric(r: random.Random, case: Case, slot, label: str | None = None) -> str | None:
    name, container, key = slot
    if isinstance(key, tuple) and not case.rows:
        return None
    choices = bad_values(_get(container, key))
    if _timed(case) and name in PHOTON_FIELDS:      # the photon cap: nothing that raises the photon count
        choices = [c for c in choices if c[0] not in BIG_LABELS]
    if name == "stage.yield_relative_width":       # NaN width is drawn apart, with NAN_WIDTH_P
        choices = [c for c in choices if c[0] != "nan"]
    if label is not None:
        choices = [c for c in choices if c[0] == label] or choices[:0]
        if not choices:
            return None
    lab, value = r.choice(choices)
    _set(container, key, value)
    return f"{name}={lab}"


def _rename(d: dict, old, renamed):
    items = [(renamed if k == old else k, v) for k, v in d.items()]
    d.clear()
    d.update(items)


NONCANONICAL = ("0{k}", "{k}x", " {k}", "+{k}", "{k}.0", "-0", "9223372036854775808", "-9223372036854775809")


def p_key(r, case, where="efficiencies"):
    d = case.job["efficiencies"] if where == "efficiencies" else case.job["timing"]["transit"]["counts"]
    k = r.choice(list(d))
    form = r.choice(NONCANONICAL + ("int",))
    renamed = int(k) if form == "int" else form.format(k=k)
    _rename(d, k, renamed)
    return f"{where} key {k!r}->{renamed!r}"


def p_key_pair(r, case, where="efficiencies"):
    d = case.job["efficiencies"] if where == "efficiencies" else case.job["timing"]["transit"]["counts"]
    k = r.choice(list(d))
    twin = r.choice([f"0{k}", int(k)] + (["-0"] if k == "0" else []))
    d[twin] = list(d[k])
    return f"{where} int-equal pair {k!r},{twin!r}"


def p_eff_length(r, case):
    row = case.job["efficiencies"][r.choice(list(case.job["efficiencies"]))]
    if row and r.random() < 0.5:
        row.pop()
        return "efficiencies row short"
    row.append(0.0)
    return "efficiencies row long"


def p_edges_length(r, case):
    edges = case.job["timing"]["transit"]["edges_ns"]
    mode = r.choice(["long", "short", "empty"])
    if mode == "long":
        edges.append(edges[-1] + 1.0)
    elif mode == "short":
        edges.pop()
    else:
        edges.clear()
    return f"edges {mode}"


def p_counts_length(r, case):
    counts = case.job["timing"]["transit"]["counts"]
    row = counts[r.choice(list(counts))]
    mode = r.choice(["long", "short", "empty"])
    if mode == "long":
        row.append(r.randint(0, 3))
    elif mode == "short":
        row.pop()
    else:
        row.clear()
    return f"counts row {mode}"


def p_gap(r, case):
    counts = case.job["timing"]["transit"]["counts"]
    keys = sorted(counts, key=lambda k: int(k))
    if len(keys) < 2:
        return None
    k = r.choice(keys[:-1])
    del counts[k]
    return f"transit gap at {k}"


def p_empty(r, case):
    what = r.choice(["rows", "efficiencies", "counts"] if case.job.get("timing", {}).get("transit", {}).get("kind")
                    == "mapped" else ["rows", "efficiencies"])
    if what == "rows":
        case.rows = []
    elif what == "efficiencies":
        case.job["efficiencies"] = {}
    else:
        case.job["timing"]["transit"]["counts"] = {}
    return f"empty {what}"


def p_huge_energy(r, case):
    if _timed(case) or not case.rows:
        return None
    at = r.randrange(len(case.rows))
    value = r.choice([1e18, 6e18, 1e300, DOUBLE_MAX, 1e100])
    row = list(case.rows[at])
    row[r.choice([3, 4])] = value
    case.rows[at] = tuple(row)
    return f"huge energy {value:g}"


def p_missing(r, case):
    job = case.job
    places = [(job, k, k) for k in job] + [(job[p], f"{p}.{k}", k) for p in ("stage", "sensor", "electronics")
                                            for k in job[p]]
    if _timed(case):
        places += [(job["timing"], f"timing.{k}", k) for k in job["timing"]]
        places += [(job["timing"]["transit"], f"transit.{k}", k) for k in job["timing"]["transit"]]
    container, name, key = r.choice(places)
    del container[key]
    return f"missing {name}"


def p_extra(r, case):
    job = case.job
    places = [("job", job), ("stage", job["stage"]), ("sensor", job["sensor"]), ("electronics", job["electronics"])]
    if _timed(case):
        places += [("timing", job["timing"]), ("transit", job["timing"]["transit"])]
    name, container = r.choice(places)
    container[r.choice(["unexpected", "keys", "notes"])] = r.choice([1.0, "x", None, {"a": 1}])
    return f"extra key in {name}"


def p_channels(r, case):
    names = case.job["channels"]
    mode = r.choice(["duplicate", "empty", "string", "int"])
    case.job["channels"] = {"duplicate": names + names[:1], "empty": [], "string": "c0", "int": len(names)}[mode]
    return f"channels {mode}"


def p_schema(r, case):
    case.job["schema"] = r.choice(["g4sim-digi-job/2", None, 1])
    return "schema"


def p_names(r, case):
    case.job["stage"]["name"] = r.choice([case.job["sensor"]["name"], 7, None])
    return "stage name"


def snapshot(job: dict, readout=None) -> dict:
    return {"schema": conditions.SCHEMA, "readout": job.get("readout") if readout is None else readout,
            "iovs": [{"start_ns": 0, "end_ns": 10 ** 15, "rows": [{"cell": {"volume": 0, "channel": 0}, "dead": True}]}],
            "defaults": {"threshold": 1.0}}


def event_times(case: Case, value=1000) -> dict:
    return {str(e): value for e in sorted({row[0] for row in case.rows if type(row[0]) is int})}


def rich_snapshot(r: random.Random, case: Case) -> None:
    """WP3: a snapshot with two IOVs split mid-run at an epoch-ns time above 2^53, rows for random cells with gain
    factors (float or int), threshold overrides and dead flags, defaults; event times on both sides of the split."""
    t0 = 2 ** 60 + r.randrange(10 ** 6)
    rows = []
    for _ in range(r.randint(0, 4)):
        row = {"cell": {"volume": r.randrange(4), "channel": r.randrange(len(case.job["channels"]) or 1)}}
        if r.random() < 0.6:
            row["gain_factor"] = r.choice([r.uniform(0.5, 1.5), 2, 1, 0.0])
        if r.random() < 0.4:
            row["threshold"] = r.choice([r.uniform(0, 3), 0, 2])
        if r.random() < 0.3:
            row["dead"] = r.choice([True, False, 1, 0])
        rows.append(row)
    seen, unique = set(), []
    for row in rows:
        key = tuple(sorted(row["cell"].items()))
        if key not in seen:
            seen.add(key)
            unique.append(row)
    split = t0 + 500
    case.job["conditions"] = {"schema": conditions.SCHEMA, "readout": case.job.get("readout"),
                              "defaults": r.choice([{}, {"gain_factor": 1.0}, {"threshold": 0.5}, {"gain_factor": 1}]),
                              "iovs": [{"start_ns": t0, "end_ns": split, "rows": unique},
                                       {"start_ns": split, "end_ns": t0 + 10 ** 6, "rows": unique[:1]}]}
    case.job["event_time_ns"] = {str(e): t0 + r.choice([0, 499, 500, 9999]) for e in
                                 sorted({row[0] for row in case.rows if type(row[0]) is int})}
    case.job["event_time_ns"]["999"] = 3            # an event without bin rows is never looked up


def p_conditions(r, case):
    mode = r.choice(["with times", "without times", "null", "wrong readout", "times alone", "rich", "rich", "no-iov",
                     "missing time", "gain string"])
    if mode in ("rich", "no-iov", "missing time", "gain string"):
        rich_snapshot(r, case)
        times = case.job["event_time_ns"]
        if mode == "no-iov" and len(times) > 1:
            times[r.choice([k for k in times if k != "999"])] = 1
        elif mode == "missing time" and len(times) > 1:
            del times[r.choice([k for k in times if k != "999"])]
        elif mode == "gain string":
            case.job["conditions"]["defaults"]["gain_factor"] = "2"
    elif mode == "with times":
        case.job["conditions"], case.job["event_time_ns"] = snapshot(case.job), event_times(case)
    elif mode == "without times":
        case.job["conditions"] = snapshot(case.job)
    elif mode == "null":
        case.job["conditions"] = None
        case.raw_conditions_null = True
    elif mode == "wrong readout":
        case.job["conditions"], case.job["event_time_ns"] = snapshot(case.job, "other"), event_times(case)
    else:                                   # item 1: event_time_ns alone stays accepted, even above 2^53 or not finite
        case.job["event_time_ns"] = event_times(case, r.choice([2 ** 60, NAN, -1, "x", 10 ** 400]))
    return f"conditions {mode}"


def p_threshold(r, case):
    value = r.choice([-0.5, -1, NAN, "2", True, False, None, [1.0], -INF, INF, -0.0])
    case.job["electronics"]["threshold"] = value
    return f"threshold {value!r}"


def p_timing(r, case):
    mode = r.choice(["null", "string", "kind", "no transit"] + (["exponential no transit_ns"] if _timed(case) else []))
    if mode == "null":
        case.job["timing"] = None
    elif mode == "string":
        case.job["timing"] = "on"
    elif mode == "kind" and _timed(case):
        case.job["timing"]["transit"]["kind"] = r.choice(["uniform", None, 1])
    elif mode == "no transit" and _timed(case):
        del case.job["timing"]["transit"]
    elif mode == "exponential no transit_ns" and case.job["timing"]["transit"]["kind"] == "exponential":
        del case.job["timing"]["transit"]["transit_ns"]
    else:
        return None
    return f"timing {mode}"


def p_route(r, case):
    case.route = r.choice(["1", "3", "2_1"])
    return f"route {case.route}"


def p_row(r, case):
    if not case.rows:
        return None
    at = r.randrange(len(case.rows))
    row = list(case.rows[at])
    mode = r.choice(["duplicate", "int energy", "bool energy", "float n", "event<0", "event 2**32", "event 2**63",
                     "volume<0", "volume 2**64", "volume 2**61", "bin 2**16", "bin<0", "bin missing", "bin str",
                     "five fields"])
    if mode == "duplicate":
        case.rows.append(tuple(row))
        return "row duplicate"
    if mode == "five fields":
        case.rows[at] = tuple(row[:5])
        return "row five fields"
    index, value = {"int energy": (3, 1), "bool energy": (4, False), "float n": (5, 1.0), "event<0": (0, -1),
                    "event 2**32": (0, 2 ** 32), "event 2**63": (0, 2 ** 63), "volume<0": (1, -1),
                    "volume 2**64": (1, 2 ** 64), "volume 2**61": (1, 2 ** 61), "bin 2**16": (2, 2 ** 16),
                    "bin<0": (2, -1), "bin missing": (2, 4000), "bin str": (2, "1")}[mode]
    row[index] = value
    case.rows[at] = tuple(row)
    return f"row {mode}"


def p_counts_value(r, case):
    counts = case.job["timing"]["transit"]["counts"]
    row = counts[r.choice(list(counts))]
    if not row:
        return None
    value = r.choice([2 ** 53 + 1, 10 ** 400, -1, 1.5, True, None, 0])
    row[r.randrange(len(row))] = value
    return f"count {value!r}"


def _mapped(case):
    return _timed(case) and isinstance(case.job["timing"].get("transit"), dict) and \
        case.job["timing"]["transit"].get("kind") == "mapped"


# (name, applies(case), perturb(r, case)); each is one "field" drawn with PERTURB_P
STRUCTURAL = [
    ("key", lambda c: bool(c.job["efficiencies"]), p_key),
    ("key pair", lambda c: bool(c.job["efficiencies"]), p_key_pair),
    ("counts key", _mapped, lambda r, c: p_key(r, c, "counts")),
    ("counts key pair", _mapped, lambda r, c: p_key_pair(r, c, "counts")),
    ("efficiency length", lambda c: bool(c.job["efficiencies"]), p_eff_length),
    ("edges length", _mapped, p_edges_length),
    ("counts length", _mapped, p_counts_length),
    ("counts value", _mapped, p_counts_value),
    ("gap", _mapped, p_gap),
    ("empty", lambda c: True, p_empty),
    ("huge energy", lambda c: True, p_huge_energy),
    ("missing", lambda c: True, p_missing),
    ("extra", lambda c: True, p_extra),
    ("channels", lambda c: True, p_channels),
    ("schema", lambda c: True, p_schema),
    ("names", lambda c: True, p_names),
    ("conditions", lambda c: True, p_conditions),
    ("threshold", lambda c: True, p_threshold),
    ("timing", lambda c: True, p_timing),
    ("route", lambda c: True, p_route),
    ("row", lambda c: True, p_row),
]


def random_case(r: random.Random, case: Case | None = None) -> Case:
    """A base job (by default base_case's) with each field perturbed with probability PERTURB_P (structural
    perturbations go last, so the numeric slots exist when drawn)."""
    case = case or base_case(r)
    for slot in _numeric_slots(case):
        if r.random() < PERTURB_P:
            label = perturb_numeric(r, case, slot)
            if label:
                case.labels.append(label)
    if r.random() < NAN_WIDTH_P:
        case.job["stage"]["yield_relative_width"] = NAN
        case.labels.append("stage.yield_relative_width=nan")
    for name, applies, fn in STRUCTURAL:
        if r.random() < PERTURB_P and applies(case):
            try:
                label = fn(r, case)
            except (KeyError, IndexError, TypeError, AttributeError, ValueError):   # an earlier perturbation changed the field
                label = None
            if label:
                case.labels.append(label)
    return case


# ------------------------------------------------------------------ deliberate jobs (every run)
def _single(r, ly=1.0, large=0.0, small=0.0, n=0, bins=1, channels=1) -> Case:
    """A non-timing job whose Gaussian photon draw is exact (resolution_scale 0, E^S 0, n 0): floor(mean + 0.5)."""
    case = base_case(r, "off")
    job = case.job
    job["channels"] = [f"c{at}" for at in range(channels)]
    job["efficiencies"] = {str(b): [1.0] + [0.0] * (channels - 1) for b in range(bins)}
    job["stage"] = {"name": "scintillation", "light_yield_per_MeV": ly, "resolution_scale": 0.0}
    job["sensor"]["dark_rate_per_ns"] = 0.0
    case.rows = [(0, 0, b, large, small, n) for b in range(bins)]
    return case


def _with(case: Case, label: str, fn: Callable, expect: tuple) -> Case:
    fn(case)
    case.labels.append(label)
    case.expect = expect
    return case


def _mapped_base(r, cells=3) -> Case:
    case = base_case(r, "mapped")
    t = case.job["timing"]["transit"]
    t["edges_ns"] = [float(at) for at in range(cells + 1)]
    t["counts"] = {k: [5] + [0] * (cells - 1) for k in case.job["efficiencies"]}
    return case


def _set_path(case: Case, path: tuple, value) -> None:
    d = case.job
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = value


def _row_field(case: Case, at: int, value) -> None:
    row = list(case.rows[0])
    row[at] = value
    case.rows[0] = tuple(row)


def deliberate_cases(r: random.Random) -> list:
    """Each C++-stricter class ((a) both directions, (b) three ways) and each canonical refusal, with its expected
    outcome; then NaN, +-inf, subnormal, huge, negative and huge int literals in every numeric field."""
    A, B = (STRICTER, "(a)"), (STRICTER, "(b)")
    ineligible = (lambda text: (REFUSED, text))
    out = [
        _with(_mapped_base(r), "(a) edges longer", lambda c: c.job["timing"]["transit"]["edges_ns"].append(9.0), A),
        _with(_mapped_base(r), "(a) edges shorter, cell before the missing edge",
              lambda c: c.job["timing"]["transit"]["edges_ns"].pop(), A),
        _with(_mapped_base(r), "(a) edges shorter, no detected photon",
              lambda c: (c.job["efficiencies"].update({k: [0.0] * len(c.job["channels"]) for k in c.job["efficiencies"]}),
                         c.job["timing"]["transit"].update(edges_ns=[0.0])), A),
        _with(_single(r, ly=100.0, large=1e18), "(b) photon draw >= 2^63", lambda c: None, B),
        _with(_single(r, ly=1.0, large=6e18, bins=2), "(b) photoelectrons sum beyond int64", lambda c: None, B),
        _with(_single(r, ly=1.0, large=float(2 ** 63 - 1024)), "(b) photoelectrons plus dark counts beyond int64",
              lambda c: c.job["sensor"].update(dark_rate_per_ns=1.0, gate_ns=1e4), B),
        # the largest dark-count mean that is drawn (rng.POISSON_MEAN_LIMIT), and one above it, refused by check_job
        _with(base_case(r, "off"), "dark counts at the limit",
              lambda c: c.job["sensor"].update(dark_rate_per_ns=1e10, gate_ns=100), (BOTH_SUCCEED, "")),
        _with(base_case(r, "off"), "dark counts above the limit",
              lambda c: c.job["sensor"].update(dark_rate_per_ns=0.05, gate_ns=2 ** 53), (REFUSED, "check_job: DigiError: dark counts")),
        # canonical refusals (item 3 and item 5's list) and eligibility (item 7)
        _with(base_case(r, "off"), "key outside int64",
              lambda c: c.job["efficiencies"].update({"9223372036854775808": [0.0] * len(c.job["channels"])}),
              ineligible("canonical int64")),
        _with(base_case(r, "off"), "key '01'", lambda c: _rename(c.job["efficiencies"], "0", "00"),
              ineligible("canonical int64")),
        _with(base_case(r, "off"), "key '-0'", lambda c: _rename(c.job["efficiencies"], "0", "-0"),
              ineligible("canonical int64")),
        _with(base_case(r, "off"), "key '0x'", lambda c: _rename(c.job["efficiencies"], "0", "0x"),
              ineligible("canonical int64")),
        _with(base_case(r, "off"), "int-equal key pair '0', '00'",
              lambda c: c.job["efficiencies"].update({"00": list(c.job["efficiencies"]["0"])}), ineligible("canonical int64")),
        _with(base_case(r, "off"), "int key 0", lambda c: _rename(c.job["efficiencies"], "0", 0),
              ineligible("canonical int64")),
        _with(_mapped_base(r), "counts key '01'",
              lambda c: _rename(c.job["timing"]["transit"]["counts"], "0", "00"), ineligible("canonical int64")),
        _with(base_case(r, "off"), "bool gain", lambda c: c.job["sensor"].update(gain=True), ineligible("bool")),
        _with(base_case(r, "off"), "bool bits", lambda c: c.job["electronics"].update(bits=True), ineligible("bits")),
        _with(base_case(r, "off"), "bool efficiency",
              lambda c: c.job["efficiencies"]["0"].__setitem__(0, False), ineligible("bool")),
        _with(base_case(r, "off"), "int gain 2**53+1", lambda c: c.job["sensor"].update(gain=2 ** 53 + 1),
              ineligible("beyond")),
        _with(base_case(r, "off"), "int resolution_scale 2**26+1",
              lambda c: c.job["stage"].update(resolution_scale=2 ** 26 + 1), ineligible("beyond")),
        _with(base_case(r, "off"), "int lsb 10**400", lambda c: c.job["electronics"].update(lsb=10 ** 400),
              ineligible("beyond")),
        _with(base_case(r, "off"), "int energy", lambda c: _row_field(c, 3, 1), ineligible("energies are floats")),
        _with(base_case(r, "off"), "bool energy", lambda c: _row_field(c, 4, False), ineligible("energies are floats")),
        _with(base_case(r, "off"), "lsb inf", lambda c: c.job["electronics"].update(lsb=INF), ineligible("not finite")),
        _with(base_case(r, "exponential"), "transit_ns inf",
              lambda c: c.job["timing"]["transit"].update(transit_ns=INF), ineligible("not finite")),
        _with(base_case(r, "exponential"), "decay_ns nan", lambda c: c.job["timing"].update(decay_ns=NAN),
              ineligible("not finite")),
        _with(base_case(r, "off"), "yield_relative_width nan",
              lambda c: c.job["stage"].update(yield_relative_width=NAN), ineligible("not finite")),
        _with(base_case(r, "off"), "dark_rate inf", lambda c: c.job["sensor"].update(dark_rate_per_ns=INF),
              ineligible("not finite")),
        _with(base_case(r, "off"), "gain string", lambda c: c.job["sensor"].update(gain="1.0"),
              ineligible("not a JSON number")),
        _with(base_case(r, "off"), "missing gate_ns, empty rows",
              lambda c: (c.job["sensor"].pop("gate_ns"), c.rows.clear()), ineligible("missing")),
        _with(base_case(r, "off"), "missing noise_sigma, empty rows",
              lambda c: (c.job["electronics"].pop("noise_sigma"), c.rows.clear()), ineligible("missing")),
        _with(_mapped_base(r), "missing edges_ns, no photon",
              lambda c: (c.job["efficiencies"].update({k: [0.0] * len(c.job["channels"]) for k in c.job["efficiencies"]}),
                         c.job["timing"]["transit"].pop("edges_ns")), ineligible("edges_ns")),
        _with(_mapped_base(r), "transit count 2**53+1",
              lambda c: c.job["timing"]["transit"]["counts"]["0"].__setitem__(0, 2 ** 53 + 1), ineligible("integer")),
        _with(base_case(r, "off"), "n 2**53+1", lambda c: _row_field(c, 5, 2 ** 53 + 1), ineligible("n^L")),
        _with(base_case(r, "off"), "n negative", lambda c: _row_field(c, 5, -1), ineligible("n^L")),
        _with(base_case(r, "off"), "n float", lambda c: _row_field(c, 5, 1.0), ineligible("n^L")),
        _with(base_case(r, "off"), "event 2**63", lambda c: _row_field(c, 0, 2 ** 63), ineligible("int64")),
        _with(base_case(r, "off"), "route 1", lambda c: setattr(c, "route", "1"), ineligible("route 1")),
        _with(base_case(r, "off"), "conditions with event times",
              lambda c: c.job.update(conditions=snapshot(c.job), event_time_ns=event_times(c)), (BOTH_SUCCEED, "")),
        *conditions_deliberate(r),
        _with(base_case(r, "off"), "conditions without event times",
              lambda c: c.job.update(conditions=snapshot(c.job)), (REFUSED, "check_job: DigiError")),
        _with(base_case(r, "off"), "conditions null",
              lambda c: (c.job.update(conditions=None), setattr(c, "raw_conditions_null", True)),
              (REFUSED, "check_job: AttributeError")),
        _with(base_case(r, "off"), "schema", lambda c: c.job.update(schema="g4sim-digi-job/2"), (REFUSED, "check_job")),
        _with(base_case(r, "off"), "event_time_ns alone, above 2^53 and NaN",
              lambda c: c.job.update(event_time_ns={"0": 2 ** 60, "1": NAN}), (BOTH_SUCCEED, "")),
        _with(base_case(r, "off"), "route 3", lambda c: setattr(c, "route", "3"), (BOTH_SUCCEED, "")),
        # item 5's table: a mapped transit with a gap in its bins (C++ finds rows by key; Python by bin after WP6)
        _with(_single(r, ly=10.0, large=1.0, bins=3), "transit gap, photons above it",
              lambda c: (c.job["efficiencies"].pop("1"), c.rows.pop(1),
                         c.job.update(timing={"decay_ns": 1.0, "transit": {"kind": "mapped", "edges_ns": [0.0, 1.0],
                                                                            "counts": {"0": [1], "2": [1]}}})),
              (BOTH_SUCCEED, "")),
        # item 5's table, where both raise: a finite signal over a subnormal lsb, rs finite with rs ** 2 not
        _with(_single(r, ly=1000.0, large=1.0), "lsb subnormal",  # far above the noise: never below threshold 0
              lambda c: c.job["electronics"].update(lsb=5e-324, threshold=0.0), (BOTH_FAIL, "signal-range")),
        _with(_single(r, ly=10.0, large=1.0), "resolution_scale 1e155",
              lambda c: c.job["stage"].update(resolution_scale=1e155), (BOTH_FAIL, "square-range")),
    ]
    for value in (-0.5, -1, NAN, "2", True, None, [1.0]):
        out.append(_with(base_case(r, "off"), f"threshold {value!r}",
                         lambda c, v=value: c.job["electronics"].update(threshold=v), ineligible("threshold")))
    labels = ("nan", "+inf", "-inf", "subnormal", "huge", "negative", "int 10**400", "int 2**53+1")
    for timing in ("off", "exponential", "mapped"):
        template = base_case(random.Random(r.random()), timing)
        names = [s[0] for s in _numeric_slots(template)]
        if timing != "off":
            names = [n for n in names if n.startswith("timing.")]
        for name in names:
            for label in labels:
                case = base_case(random.Random(r.random()), timing)
                slot = next(s for s in _numeric_slots(case) if s[0] == name)
                got = perturb_numeric(r, case, slot, label)
                if got is None and name == "stage.yield_relative_width" and label == "nan":
                    continue           # drawn in "yield_relative_width nan" above
                if got is None and timing != "off" and name in PHOTON_FIELDS:
                    continue
                if got:
                    case.labels.append(got)
                    out.append(case)
    return out


# ------------------------------------------------------------------ the photon cap of timing jobs
def within_photon_cap(case: Case) -> bool:
    """A timing job that reaches the reference holds at most PHOTONS_PER_BIN detected photons per (event, volume) (so
    per bin) and PHOTONS_PER_JOB in all: checked by the reference with timing off (the photon counts do not depend on
    the time draws). A job the timing-off reference refuses is kept: the generator never raises photon counts in a
    timing job, so its error comes before any large photon loop."""
    if not _timed(case):
        return True
    try:
        E.eligible_job(copy.deepcopy(case.job), copy.deepcopy(case.rows))
    except Exception:  # noqa: BLE001 - refused before C++: the reference does not run
        return True
    off = {k: v for k, v in copy.deepcopy(case.job).items() if k != "timing"}
    got = GS.reference(off, copy.deepcopy(case.rows))
    if got[0] != "ok":
        return True
    per: Counter = Counter()
    for e, v, _, pe, _, _ in got[1]:
        per[(e, v)] += pe
    return max(per.values(), default=0) <= PHOTONS_PER_BIN and sum(per.values()) <= PHOTONS_PER_JOB


# ------------------------------------------------------------------ halves
@dataclass
class Half:
    name: str
    rows: tuple                                   # the rows of item 9's table that apply at this stage
    classify: Callable                            # (recorder, case) -> Result, raising Unallowed
    random_case: Callable                         # (random.Random) -> Case
    deliberate: Callable                          # (random.Random) -> [Case]


# ------------------------------------------------------------------ the WP1b half: coupled_digitize against the hybrid
QUANTILE_TIMING_OFF = 0.7          # the share of WP1b base jobs with timing off and no conditions (item 9: >= 60 %)
QUANTILE_SPLIT_CAP = (1e15, 3e19)  # bins whose N_b may land here are redrawn: scipy's binom.ppf can take minutes there


def coupled_reference(job: dict, rows: list):
    try:
        return ("ok", E.coupled_digitize(job, rows))
    except Exception as err:  # noqa: BLE001 - any exception of the normative path is the expected outcome
        return ("raise", err)


def within_quantile_cap(case: Case) -> bool:
    """False when a bin's photon number may fall where scipy's binomial quantile function is impractically slow
    (N_b from about 1e16 below int64, split over channels): a bound mean + 10 sigma from the job's own numbers, with the
    yield between a low quantile of its Gamma factor (Wilson-Hilferty, 7 sigma) and 1 + 20 relative widths. A job is above the
    range only when its smallest yield is. A width of zero or less is no width, as in response.yield_factor. A job whose
    numbers cannot form the bound is kept (it is refused or raises before the quantile step)."""
    try:
        stage = case.job["stage"]
        ly, rs = float(stage["light_yield_per_MeV"]), float(stage["resolution_scale"])
        width = stage.get("yield_relative_width", 0.0) or 0.0
        width = 0.0 if width <= 0 else float(width)
        factor = 1.0 + 20.0 * width if math.isfinite(width) else 1.0
        lowest = max(0.0, 1.0 - width ** 2 / 9.0 - 7.0 * width / 3.0) ** 3 if math.isfinite(width) else 1.0
        for row in case.rows:
            large, small, n = float(row[3]), float(row[4]), float(row[5])
            photons = ly * (large + small)
            mean = photons * factor
            top = mean + 10.0 * math.sqrt(abs(rs * rs * ly * large + ly * small + n / 12.0) * factor)
            if math.isfinite(top) and QUANTILE_SPLIT_CAP[0] < top and photons * lowest < QUANTILE_SPLIT_CAP[1]:
                return False
    except Exception:  # noqa: BLE001
        return True
    return True


def coupled_case(r: random.Random) -> Case:
    """A WP1b job: QUANTILE_TIMING_OFF of the base jobs with timing off and no conditions, the rest with timing (which
    coupling quantile refuses), then the perturbations of random_case; redrawn when within_quantile_cap fails."""
    while True:
        case = random_case(r, base_case(r, "off" if r.random() < QUANTILE_TIMING_OFF else r.choice(["exponential", "mapped"])))
        if within_quantile_cap(case):
            return case


def coupled_deliberate(r: random.Random) -> list:
    """The class (b) cases of the hybrid (the Python step's exact sum past int64; photoelectrons plus dark counts in mode
    2), the refusals before C++ (timing, ineligible, check_job), where both raise, and the timing-off numeric sweep of
    deliberate_cases."""
    B, ineligible = (STRICTER, "(b)"), (lambda text: (REFUSED, text))
    out = [
        _with(_single(r, ly=1.0, large=6e18, bins=2), "sum beyond int64, negative after wrapping (sqrt raises in Python)",
              lambda c: None, (BOTH_FAIL, "ValueError")),
        _with(_single(r, ly=1.0, large=7e18, bins=3), "(b) sum past 2^63, positive after wrapping", lambda c: None, B),
        _with(_single(r, ly=1.0, large=float(2 ** 63 - 1024)), "(b) photoelectrons plus dark counts beyond int64",
              lambda c: c.job["sensor"].update(dark_rate_per_ns=1.0, gate_ns=1e4), B),
        # the largest dark-count mean that is drawn (rng.POISSON_MEAN_LIMIT), and one above it, refused by check_job
        _with(base_case(r, "off"), "dark counts at the limit",
              lambda c: c.job["sensor"].update(dark_rate_per_ns=1e10, gate_ns=100), (BOTH_SUCCEED, "")),
        _with(base_case(r, "off"), "dark counts above the limit",
              lambda c: c.job["sensor"].update(dark_rate_per_ns=0.05, gate_ns=2 ** 53), (REFUSED, "check_job: DigiError: dark counts")),
        _with(_single(r, ly=100.0, large=1e18), "photon draw >= 2^63 (np.asarray raises)", lambda c: None,
              (BOTH_FAIL, "OverflowError")),
        _with(_single(r, ly=1000.0, large=1.0), "lsb subnormal",  # far above the noise: never below threshold 0
              lambda c: c.job["electronics"].update(lsb=5e-324, threshold=0.0), (BOTH_FAIL, "OverflowError")),
        _with(_single(r, ly=10.0, large=1.0), "resolution_scale 1e155",
              lambda c: c.job["stage"].update(resolution_scale=1e155), (BOTH_FAIL, "OverflowError")),
        _with(_single(r, ly=10.0, large=1.0, bins=2), "bin without efficiencies",
              lambda c: c.job["efficiencies"].pop("1"), (BOTH_FAIL, "DigiError")),
        _with(base_case(r, "exponential"), "timing", lambda c: None, (REFUSED, "coupling_timing")),
        _with(base_case(r, "mapped"), "timing mapped", lambda c: None, (REFUSED, "coupling_timing")),
        _with(base_case(r, "off"), "yield_relative_width nan",
              lambda c: c.job["stage"].update(yield_relative_width=NAN), ineligible("not finite")),
        _with(base_case(r, "off"), "bool bits", lambda c: c.job["electronics"].update(bits=True), ineligible("bits")),
        _with(base_case(r, "off"), "bool efficiency",
              lambda c: c.job["efficiencies"]["0"].__setitem__(0, False), ineligible("bool")),
        _with(base_case(r, "off"), "int energy", lambda c: _row_field(c, 3, 1), ineligible("energies are floats")),
        _with(base_case(r, "off"), "key '01'", lambda c: _rename(c.job["efficiencies"], "0", "00"),
              ineligible("canonical int64")),
        _with(base_case(r, "off"), "route 1", lambda c: setattr(c, "route", "1"), ineligible("route 1")),
        _with(base_case(r, "off"), "conditions null",
              lambda c: (c.job.update(conditions=None), setattr(c, "raw_conditions_null", True)),
              (REFUSED, "check_job: AttributeError")),
        _with(base_case(r, "off"), "event_time_ns alone, above 2^53 and NaN",
              lambda c: c.job.update(event_time_ns={"0": 2 ** 60, "1": NAN}), (BOTH_SUCCEED, "")),
    ]
    for value in (-0.5, -1, NAN, "2", True, None, [1.0]):
        out.append(_with(base_case(r, "off"), f"threshold {value!r}",
                         lambda c, v=value: c.job["electronics"].update(threshold=v), ineligible("threshold")))
    sweep = [c for c in deliberate_cases(r) if c.expect is None and not _timed(c)]
    return out + conditions_deliberate(r) + [c for c in sweep if within_quantile_cap(c)]


def coupled_outcome(recorder: Recorder, case: Case) -> Result:
    """The hybrid through the evaluator's run order (coupling quantile) and coupled_digitize on the original job; the
    WP1b column of item 9's table; raises Unallowed off it."""
    job, rows = copy.deepcopy(case.job), copy.deepcopy(case.rows)
    recorder.calls.clear()
    stub = types.SimpleNamespace(coupling="quantile", digitizer="g4sim_digi")
    sums_failed = []
    real_sums = E._exchange_sums

    def sums(K, starts):
        got = real_sums(K, starts)
        sums_failed.append(got is None)
        return got
    out, err = None, None
    try:
        with mock.patch.object(E, "_exchange_sums", sums):
            if case.route is not None:
                E.eligible_job(copy.deepcopy(case.job), copy.deepcopy(case.rows), route=case.route)
            out = E.G4simEvaluator._digitize_cpp(stub, job, rows)
    except Exception as exc:  # noqa: BLE001 - every exception is classified below
        err = exc
    if not recorder.calls:
        if isinstance(err, DG.CheckError) and err.code == "evaluator.coupling_timing":
            if not _timed(case):
                raise Unallowed(f"coupling_timing for a job without timing: {err}")
            return Result(REFUSED, f"coupling_timing: {err}", "coupling_timing")
        return side_table_outcome(case, out, err, coupled_reference) or _refused(case, out, err)
    modes = [c.args[1] for c in recorder.calls]
    if modes not in (["--quantile-draws"], ["--quantile-draws", "--quantile-channels"]):
        raise Unallowed(f"g4sim_digi ran as {modes}")
    codes = [c.returncode for c in recorder.calls]
    if any(code not in (0, 2) for code in codes):
        raise Unallowed(f"g4sim_digi exited {codes} (a signal when negative): {recorder.calls[-1].stderr.strip()[-300:]}")
    stderr = recorder.calls[-1].stderr.strip()
    ref = coupled_reference(copy.deepcopy(case.job), copy.deepcopy(case.rows))
    if err is None:
        if ref[0] == "raise":
            raise Unallowed(f"coupled_digitize raises {type(ref[1]).__name__}: {ref[1]}; the hybrid gave rows")
        if codes != [0, 0] or not _same_rows(out, ref[1]):
            diff = [(a, b) for a, b in zip(GS.exact(out), GS.exact(ref[1])) if a != b][:3]
            raise Unallowed(f"channel rows differ ({len(out)} hybrid, {len(ref[1])} Python), first: {diff}")
        return Result(BOTH_SUCCEED, "identical rows")
    if ref[0] == "raise":
        if type(err) is not type(ref[1]):
            raise Unallowed(f"coupled_digitize raises {type(ref[1]).__name__}: {ref[1]}; the hybrid raised "
                            f"{type(err).__name__}: {err}")
        where = "C++ " + stderr.split("g4sim_digi: ", 1)[-1].split(":")[0][:40] if 2 in codes else "the Python step"
        return Result(BOTH_FAIL, f"{type(ref[1]).__name__}: {ref[1]} / {where}", f"{type(ref[1]).__name__} / {where}")
    if not (isinstance(err, DG.CheckError) and err.code == "evaluator.digitizer_divergence"):
        raise Unallowed(f"coupled_digitize gives a value; the hybrid raised {type(err).__name__}: {err}")
    if 2 in codes and "int64-range:" in stderr:
        return Result(STRICTER, f"(b) {stderr}", f"(b) {stderr.split('g4sim_digi: ', 1)[-1][:60]}")
    if codes == [0] and any(sums_failed):
        return Result(STRICTER, "(b) a per-channel sum of the Python step beyond int64", "(b) Python step sum")
    raise Unallowed(f"coupled_digitize gives a value; the hybrid diverged outside class (b): codes {codes}, {stderr[-300:]}")


HALVES = [Half("WP1a", OUTCOME_ROWS + (SIDE_TABLE,), job_outcome, random_case, deliberate_cases),
          Half("WP1b", OUTCOME_ROWS + (SIDE_TABLE,), coupled_outcome, coupled_case, coupled_deliberate)]


def job_count() -> int:
    if os.environ.get("HEP_G4SIM_DIGI_FUZZ_N"):
        return int(os.environ["HEP_G4SIM_DIGI_FUZZ_N"])
    return SLOW_N if SLOW else FAST_N


def run_half(half: Half, binary: Path, folder: Path, seed: int, total: int) -> dict:
    """Runs one half: the deliberate jobs, then random jobs up to `total`. Returns the histogram, the details, the
    failures and the deliberate jobs that missed their expected outcome."""
    r = random.Random(seed)
    recorder = Recorder()
    histogram, details, failures, missed, labels = Counter(), Counter(), [], [], Counter()
    redrawn = 0
    cases = half.deliberate(r)
    with mock.patch.object(E, "subprocess", recorder), mock.patch.dict(os.environ, {E.DIGI_BIN_ENV: str(binary)}):
        at = 0
        while at < max(total, len(cases)):
            if at < len(cases):
                case = cases[at]
            else:
                case = half.random_case(r)
                if not within_photon_cap(case):
                    redrawn += 1
                    continue
            at += 1
            labels.update(case.labels)
            try:
                got = half.classify(recorder, case)
            except Unallowed as exc:
                failures.append((case, str(exc)))
                histogram["UNALLOWED"] += 1
                continue
            histogram[got.row] += 1
            details[(got.row, got.kind)] += 1
            if case.raw_conditions_null:
                problem = raw_conditions_null(binary, folder, case)
                if problem:
                    failures.append((case, problem))
            if case.expect is not None and (got.row != case.expect[0] or case.expect[1] not in got.detail):
                missed.append((case, f"expected {case.expect}, got {got.row}: {got.detail[:200]}"))
    return {"histogram": histogram, "details": details, "failures": failures, "missed": missed, "jobs": at,
            "redrawn": redrawn, "labels": labels}


# Identical rows are promised on Linux x86_64 only. macOS arm64 failed at seed 3417218870, because Python's math.lgamma there
# rounds differently (fused multiply-adds); rng.log_gamma removes that cause, but no run there has confirmed it yet
@unittest.skipUnless(GS.equivalence_runs_here(), f"g4sim_digi is validated only on Linux x86_64 ({GS.ANY_HOST_ENV}=1 runs this anyway)")
@unittest.skipIf(GS.COMPILER is None, "no C++ compiler: g4sim_digi is not built")
class DifferentialFuzz(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="g4sim-digi-fuzz-")
        cls.binary = GS.build(Path(cls.tmp.name), defines=GS.identity_defines())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_differential_fuzz(self):
        seed = int(os.environ.get("HEP_G4SIM_DIGI_FUZZ_SEED") or random.SystemRandom().randrange(2 ** 32))
        total = job_count()
        print(f"\ng4sim_digi fuzz: seed {seed} (HEP_G4SIM_DIGI_FUZZ_SEED={seed} repeats it), {total} jobs per half, "
              f"{'slow' if SLOW else 'fast'} tier", file=sys.stderr)
        start = time.monotonic()
        for half in HALVES:
            with self.subTest(half=half.name):
                self.check_half(half, seed, total)
        wall = time.monotonic() - start
        print(f"g4sim_digi fuzz: wall {wall:.1f} s (seed {seed})", file=sys.stderr)
        if SLOW:
            self.assertGreaterEqual(total, SLOW_N if not os.environ.get("HEP_G4SIM_DIGI_FUZZ_N") else 0)
            self.assertLess(wall, SLOW_BUDGET_S, f"the slow tier's budget is {SLOW_BUDGET_S} s")

    def check_half(self, half: Half, seed: int, total: int):
        t0 = time.monotonic()
        res = run_half(half, self.binary, Path(self.tmp.name) / f"raw-{half.name}", seed, total)
        hist = res["histogram"]
        lines = [f"{half.name}: {res['jobs']} jobs in {time.monotonic() - t0:.1f} s (seed {seed}, "
                 f"{res['redrawn']} timing jobs redrawn over the photon cap)"]
        lines += [f"  {row:<22} {hist[row]:>6}  {hist[row] / max(res['jobs'], 1):6.1%}" for row in half.rows]
        if hist["UNALLOWED"]:
            lines.append(f"  {'UNALLOWED':<22} {hist['UNALLOWED']:>6}")
        for (row, detail), n in sorted(res["details"].items(), key=lambda item: (item[0][0], -item[1])):
            if row != BOTH_SUCCEED:
                lines.append(f"    {row} | {detail[:90]}: {n}")
        print("\n".join(lines), file=sys.stderr)
        report = []
        for case, why in res["failures"][:8]:
            report.append(f"UNALLOWED: {why}\n{case.text()}")
        for case, why in res["missed"][:8]:
            report.append(f"DELIBERATE MISSED: {why}\n{case.text()}")
        if report:
            print("\n\n".join(report), file=sys.stderr)
        self.assertEqual(res["failures"], [], f"{len(res['failures'])} jobs outside the allowed outcomes (seed {seed})")
        self.assertEqual(res["missed"], [], f"{len(res['missed'])} deliberate jobs missed their outcome (seed {seed})")
        for row in half.rows:
            self.assertGreaterEqual(hist[row], 1, f"no job gave the outcome {row!r} (seed {seed})")
        self.assertGreaterEqual(hist[BOTH_SUCCEED], BOTH_SUCCEED_FLOOR * res["jobs"],
                                f"under {BOTH_SUCCEED_FLOOR:.0%} both succeed (seed {seed})")


if __name__ == "__main__":
    unittest.main()

"""Gate C1 of docs/dev/trigger-selection/registrations.md: trigger_rate.py on the eight registered toy checks, slow tier
(HEP_SLOW_TESTS=1). The checks (event classes, sizes, numbers of toys, limits) come from evidence/rate_gate_design.py; the
events are generated here one by one, with raw bits and real prescale decisions. Every toy goes through the whole tool.
A check fails if |mean pull| > 0.11, with the true sigma in the pull, or if the mean reported variance over the true one leaves its interval.
Gate seed 26122601, registered before the first run; the seed of the planted faults is 26122612 (26122611 was used by a run that stopped on an error of that test). All events are SYNTHETIC."""
import contextlib
import importlib.util
import math
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "trigger_rate.py"
EVIDENCE = PLUGIN / "docs" / "dev" / "trigger-selection" / "evidence"
SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
GATE_SEED, FAULT_SEED = 26122601, 26122612
LIVE_TIME = 37.5       # not 1 s, so that a missing live time is seen
SIZE_UNIT = 1000.0     # bytes per unit of the registered size
PATHS = ("path_a", "path_b", "path_c")


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_script():
    return load_module(SCRIPT, "trigger_rate_under_test")


def load_evidence(name):
    """An evidence script; its siblings are importable only while it loads."""
    with mock.patch.object(sys, "path", [str(EVIDENCE), *sys.path]):
        return load_module(EVIDENCE / f"{name}.py", f"evidence_{name}")


design = load_evidence("rate_gate_design")


def registered_check(number):
    return design.registered_checks()[number]


def variance_interval(check):
    return design.variance_interval(check)


def fired_paths(generator, multiplicity):
    """Bits of three paths, exactly `multiplicity` of them in every event."""
    order = np.argsort(generator.random((multiplicity.size, 3)), axis=1)
    bits = np.zeros((multiplicity.size, 3), bool)
    np.put_along_axis(bits, order, np.arange(3) < multiplicity[:, None], axis=1)
    return bits


def draw_events(check, generator):
    """(bits, weight, size, recording) of the accepted events of one toy."""
    prescaled, coherent = "prescale" in check["name"], "coherent" in check["name"]
    counts, multiplicity, weights, sizes = [], [], [], []
    for c in check["classes"]:
        # with prescales the generated events are drawn, and the decisions below accept them
        n = generator.poisson(c["events"] * (c["weight"] if prescaled else 1.0))
        counts.append(n)
        multiplicity.append(np.full(n, c["paths"]))
        weights.append(c["weight"] * (generator.standard_exponential(n) if c["law"] == "exponential" else np.ones(n)))
        shape = check["size_shape"]
        sizes.append(np.ones(n) if shape is None else c["mean_size"] * generator.gamma(shape, 1.0 / shape, n))
    multiplicity, weights, sizes = map(np.concatenate, (multiplicity, weights, sizes))
    if not prescaled:
        bits = fired_paths(generator, generator.integers(1, 4, multiplicity.size))
        return bits, weights, sizes, {"trigger": "weights", "covers": "all"}
    bits = fired_paths(generator, multiplicity)
    draws = generator.random((bits.shape[0], 1 if coherent else 3)) < 1.0 / design.PRESCALE
    kept = np.any(bits & draws, axis=1)
    recording = {"trigger": "menu", "bits": "raw", "prescales": dict.fromkeys(PATHS, design.PRESCALE), "prescale_model": "coherent" if coherent else "independent-random"}
    return bits[kept], None, sizes[kept], recording


def toy_stage(module, check, generator):
    """The stage report of the tool for one toy of a check."""
    bits, weights, sizes, recording = draw_events(check, generator)
    events = {**{p: bits[:, i] for i, p in enumerate(PATHS)}, "size": sizes * SIZE_UNIT}
    if weights is not None:
        events["weight"] = weights
    document = {"table_id": "gate", "streams": {"main": {"column": "size"}}, "stages": [{"id": "stage", "paths": [{"id": p, "streams": ["main"]} for p in PATHS]}],
                "samples": [{"id": "toy", "status": ["synthetic"], "source_class": "zero-bias" if weights is None else "enhanced-bias-weighted", "live_time_s": LIVE_TIME,
                             "weight_column": None if weights is None else "weight", "recording": recording, "events": events}],
                "columns": [{"id": "raw", "samples": ["toy"], "prescales": dict.fromkeys(PATHS, 1), "prescale_model": "coherent"}]}
    return module.trigger_rates(document)["columns"][0]["stages"][0]


def run_check(module, check, toys, seed):
    """(mean pull with the true sigma, mean reported variance over the true variance)."""
    generator = np.random.default_rng(seed)
    sized = check["size_shape"] is not None
    scale = (SIZE_UNIT if sized else 1.0) / LIVE_TIME
    value, spread = ("bandwidth_Bps", "bandwidth_uncertainty_Bps") if sized else ("or_rate_hz", "or_rate_uncertainty_hz")
    stages = [toy_stage(module, check, generator) for _ in range(toys)]
    true, variance = check["moments"][1] * scale, check["moments"][2] * scale ** 2
    return (float(np.mean([s[value] - true for s in stages])) / math.sqrt(variance), float(np.mean([s[spread] ** 2 for s in stages])) / variance)


def passes(check, pull, ratio):
    low, high = variance_interval(check)
    return abs(pull) <= design.BIAS_LIMIT and low <= ratio <= high


# ---- the wrong implementations of the registration, planted in the module of the tool
@contextlib.contextmanager
def faults(module, name):
    real = {k: getattr(module, k) for k in ("stage_acceptance", "kept_share", "read_sample", "weighted_sum", "stage_estimate", "recorded_weight")}

    def acceptance(change):
        def wrong(bits, stage, *rest):
            out = real["stage_acceptance"](bits, stage, *rest)
            return {**out, **change(out)}
        return {"stage_acceptance": wrong}

    def recorded(share):  # weight 1 / share(fired paths, 1/d) in place of the right one
        def wrong(recording, bits, *rest):
            factor, state = real["recorded_weight"](recording, bits, *rest)
            return (factor if recording["trigger"] != "menu" else 1.0 / share(bits.sum(axis=1), 1.0 / design.PRESCALE), state)
        return {"recorded_weight": wrong}

    def sample(change):
        def wrong(*args):
            out = real["read_sample"](*args)
            return {**out, "weight": change(out["weight"])}
        return {"read_sample": wrong}

    def spread(rule):
        return {"weighted_sum": lambda u: (float(np.sum(u)), math.sqrt(rule(u)))}

    def bandwidth(rule):
        def wrong(samples, *rest):
            out = real["stage_estimate"](samples, *rest)
            sizes, weights = (np.concatenate(v) for v in ([s["sizes"]["size"] for s in samples], [s["weight"] for s in samples]))
            value, sigma = rule(out, sizes, weights)
            return {**out, "bandwidth_Bps": value, "bandwidth_uncertainty_Bps": sigma}
        return {"stage_estimate": wrong}
    root = math.sqrt(design.size_moment(2, design.SIZE_SHAPE))
    raw_mean = sum(share * size for share, size in design.MULTIPLICITY.values()) * SIZE_UNIT
    planted = {
        "sum of the path rates instead of the OR": lambda: acceptance(lambda out: {"any": out["path"].sum(axis=1), "target": out["path"].sum(axis=1)[:, None]}),
        "weight d for every event": lambda: recorded(lambda m, s: s * np.ones(m.size)),
        "weight d/m (first order in 1/d)": lambda: recorded(lambda m, s: s * m),
        "formula of independent prescales": lambda: recorded(lambda m, s: 1 - (1 - s) ** m),
        "prescales ignored": lambda: recorded(lambda m, s: np.ones(m.size)),
        "only events that fire one path": lambda: acceptance(lambda out: {k: out[k] * (out["sets"].sum(axis=1) == 1).reshape((-1,) + (1,) * (out[k].ndim - 1))
                                                                          for k in ("any", "target")}),
        "weights ignored": lambda: sample(np.ones_like),
        "weights cut at 100": lambda: sample(lambda w: np.minimum(w, 100.0)),
        "variance = sum of w": lambda: spread(lambda u: float(np.sum(u)) / LIVE_TIME),
        "variance = number of events": lambda: spread(lambda u: u.size / LIVE_TIME ** 2),
        "variance (sum w)^2/N": lambda: spread(lambda u: float(np.sum(u)) ** 2 / u.size),
        "binomial variance, 5 % accepted": lambda: spread(lambda u: float(np.sum(u * u)) * (1 - design.ACCEPTED_FRACTION)),
        "variance without the spread of the sizes": lambda: bandwidth(lambda out, z, w: (out["bandwidth_Bps"], out["or_rate_uncertainty_hz"] * out["bandwidth_Bps"] / out["or_rate_hz"])),
        "bandwidth = rate x mean size of all generated events": lambda: bandwidth(lambda out, z, w: (out["or_rate_hz"] * raw_mean, out["or_rate_uncertainty_hz"] * raw_mean * root)),
        "bandwidth = rate x plain mean size of accepted events": lambda: bandwidth(lambda out, z, w: (out["or_rate_hz"] * z.mean(), out["or_rate_uncertainty_hz"] * z.mean() * root)),
    }
    with contextlib.ExitStack() as stack:
        for attribute, replacement in planted[name]().items():
            stack.enter_context(mock.patch.object(module, attribute, replacement))
        yield


# checks (0 and 1 coherent, 2 and 3 Exp(1), 4 and 5 enhanced bias, 6 and 7 independent; odd: bandwidth) in which each fault must fail
CAUGHT_BY = {"sum of the path rates instead of the OR": (0, 1, 6, 7), "weight d for every event": (6, 7), "weight d/m (first order in 1/d)": (0, 1, 6, 7),
             "formula of independent prescales": (0, 1), "prescales ignored": (0, 1, 6, 7), "only events that fire one path": (0, 1, 6, 7),
             "weights ignored": (0, 1, 2, 3, 4, 5, 6, 7), "weights cut at 100": (4, 5), "variance = sum of w": (0, 1, 2, 3, 4, 5, 6, 7),
             "variance = number of events": (0, 1, 2, 3, 4, 5, 6, 7), "variance (sum w)^2/N": (1, 2, 3, 4, 5, 6, 7),
             "binomial variance, 5 % accepted": (0, 1, 2, 3, 4, 6, 7), "variance without the spread of the sizes": (1, 3, 5, 7),
             "bandwidth = rate x mean size of all generated events": (7,), "bandwidth = rate x plain mean size of accepted events": (7,)}
FAULT_TOYS_HEAVY = 200  # enhanced bias has 46099 events per toy; the interval is widened to that number of toys


@unittest.skipUnless(SLOW, "slow (the registered toys of gate C1): set HEP_SLOW_TESTS=1")
class RateGate(unittest.TestCase):
    def test_registered_checks(self):
        module, failed = load_script(), []
        for number, check in enumerate(design.registered_checks()):
            pull, ratio = run_check(module, check, check["toys"], [GATE_SEED, number])
            low, high = variance_interval(check)
            print(f"C1 {check['name']}: toys {check['toys']}, mean pull {pull:+.4f} (limit 0.11), variance ratio {ratio:.5f} in [{low:.5f}, {high:.5f}]", file=sys.stderr)
            if not passes(check, pull, ratio):
                failed.append(check["name"])
        self.assertEqual(failed, [])


if __name__ == "__main__":
    unittest.main()

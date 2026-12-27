"""Gate C6 of docs/dev/trigger-selection/registrations.md: realized against predicted width of the efficiency, slow tier
(HEP_SLOW_TESTS=1). For every check reference_sizing.py chooses the prescale; the kept probes are the registered numbers, and the standard
deviation of 2000 toys (generator of evidence/sizing_gate_design.py) must lie within 5 % of the predicted one, which must meet the target. The
exact comparisons of the gate are in test_reference_sizing.py. Gate seed 26122606, registered before the first run; the
seed of the planted faults is 26122617 (26122616 was used by a first version of that test, which let the wrong tool choose another prescale). All events are SYNTHETIC."""
import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "reference_sizing.py"
EVIDENCE = PLUGIN / "docs" / "dev" / "trigger-selection" / "evidence"
SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
GATE_SEED, FAULT_SEED = 26122606, 26122617
LEVEL = 0.6827


def load_script(planted=None):
    """The tool, or a copy with one text replaced (right, wrong)."""
    text = SCRIPT.read_text(encoding="utf-8")
    if planted:
        right, wrong = planted
        if text.count(right) != 1:
            raise AssertionError(f"{text.count(right)} places for {right!r}")
        text = text.replace(right, wrong)
    module = importlib.util.module_from_spec(importlib.util.spec_from_file_location("reference_sizing_under_test", SCRIPT))
    exec(compile(text, str(SCRIPT), "exec"), module.__dict__)
    return module


def load_evidence(name):
    """An evidence script; its siblings are importable only while it loads."""
    with mock.patch.object(sys, "path", [str(EVIDENCE), *sys.path]):
        spec = importlib.util.spec_from_file_location(f"evidence_{name}", EVIDENCE / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


design = load_evidence("sizing_gate_design")
# name -> (efficiency, kept signal probes, fail background per signal probe, sideband width ratio, prescale)
CHECKS = {"eps = 0.5": (0.5, 10_000, 0.0, None, 40), "eps = 0.9": (0.9, 3_600, 0.0, None, 10), "eps = 0.99": (0.99, 10_000, 0.0, None, 7),
          "fail background known": (0.99, 10_000, 0.1, None, 25), "fail background from a sideband, r = 2": (0.99, 10_000, 0.1, 2.0, 3)}


def sized(module, eff, probes, fail, ratio, prescale, stated="search", **changes):
    """Report of the tool for probes * prescale expected probes; the target allows exactly this prescale. A stated prescale is not searched."""
    target = 1.0001 * np.sqrt(eff * (1 - eff) / probes * design.variance_inflation(eff, 0.0, fail, ratio))
    background = {"estimate": "none"} if not fail else {"estimate": "sideband", "sideband_width_ratio": ratio} if ratio else {"estimate": "known"}
    counts = {"signal_probes": probes * prescale, **({"background_pass": 0.0, "background_fail": fail * probes * prescale} if fail else {})}
    return module.reference_sizing({"width": "standard-deviation", "weight_inflation": 1.0, "background": background,
                                    "columns": [{"column": "all", "prescale": stated}],
                                    "bins": [{"bin": "all", "efficiency": eff, "target_sigma": float(target), "columns": [{"column": "all", **counts}]}], **changes})


def realized_width(eff, probes, fail, ratio, seed):
    return design.estimates(np.random.default_rng(seed), design.TOYS, eff, probes, 0.0, fail, ratio).std(ddof=1)


@unittest.skipUnless(SLOW, "the registered toys of gate C6: set HEP_SLOW_TESTS=1")
class SizingGate(unittest.TestCase):
    def test_realized_width(self):
        module, failed = load_script(), []
        for number, (name, (eff, probes, fail, ratio, prescale)) in enumerate(CHECKS.items()):
            report = sized(module, eff, probes, fail, ratio, prescale)
            predicted = report["bins"][0]["predicted_sigma"]
            quotient = realized_width(eff, probes, fail, ratio, [GATE_SEED, number]) / predicted
            print(f"C6 {name}: prescale {report['largest_prescale']}, predicted {predicted:.6g}, target {report['bins'][0]['target']:.6g}, realized/predicted {quotient:.4f}", file=sys.stderr)
            if report["largest_prescale"] != prescale or predicted > report["bins"][0]["target"] or abs(quotient - 1) > design.TOLERANCE:
                failed.append(name)
        self.assertEqual(failed, [])

    def test_mean_clopper_pearson_half_width(self):
        module = load_script()
        for number, (eff, probes, *_) in enumerate(list(CHECKS.values())[:3]):
            report = sized(module, eff, probes, 0.0, None, 1, width="clopper-pearson-half-width", confidence_level=LEVEL)
            predicted = report["bins"][0]["predicted_width"]
            self.assertEqual((report["width"], report["bins"][0]["kept_signal_probes"]), ("clopper-pearson-half-width", probes))
            counts = np.random.default_rng([GATE_SEED, 10 + number]).binomial(probes, eff, design.TOYS)
            low, high = design.interval("clopper-pearson", counts, probes, LEVEL)
            quotient = float(np.mean(high - low)) / 2 / predicted
            print(f"C6 Clopper-Pearson, eps = {eff}: mean half-width/predicted {quotient:.4f}", file=sys.stderr)
            self.assertLessEqual(abs(quotient - 1), design.TOLERANCE)

    def test_planted_faults_are_caught(self):
        right = 'value = plan["weight_inflation"] * (eff * (1.0 - eff) / signal + background / signal ** 2)'
        naive = 'value = plan["weight_inflation"] * eff * (1.0 - eff) / signal * (signal + passing + failing) / signal'
        module = load_script((right, naive))
        for number, name in enumerate(list(CHECKS)[3:]):
            eff, probes, fail, ratio, _ = CHECKS[name]
            quotient = realized_width(eff, probes, fail, ratio, [FAULT_SEED, number]) / sized(module, eff, probes, fail, ratio, 1, stated=1)["bins"][0]["predicted_sigma"]
            self.assertGreater(abs(quotient - 1), design.TOLERANCE, name)
        for number, (name, (eff, probes, fail, ratio, _)) in enumerate(CHECKS.items()):  # 10 % in sigma, either way
            for factor in (0.9, 1.1):
                module = load_script((right, right.replace("value = ", f"value = {factor ** 2} * ")))
                quotient = realized_width(eff, probes, fail, ratio, [FAULT_SEED, 10 + number]) / sized(module, eff, probes, fail, ratio, 1, stated=1)["bins"][0]["predicted_sigma"]
                self.assertGreater(abs(quotient - 1), design.TOLERANCE, (name, factor))


if __name__ == "__main__":
    unittest.main()

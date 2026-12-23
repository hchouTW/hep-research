"""stress_screening.py: false alarms for ADC counts with a gain, an offset, or both per channel. Thresholds and seeds were
registered before the code; full toy counts with HEP_SLOW_TESTS=1. All inputs are SYNTHETIC."""
import unittest
from unittest import mock

import numpy as np

from tests.skills.hep_detector import test_stress_screening as base

BATCH = 10


def rate(units, seed, kind, width, channels, runs, spread, declared):
    rng, found = np.random.default_rng(seed), 0
    for _ in range(units // BATCH):
        rows = []
        for u in range(BATCH):
            gain = 5 * (1 + 0.05 * rng.normal(size=channels)) if kind != "offset" else np.full(channels, 5.0)
            offset = rng.uniform(0, 50, channels) if kind != "gain" else 0.0
            x = np.round(rng.uniform(20, 70, channels) + width * rng.normal(size=(runs + 1, channels))) * gain + offset
            run = [{"q0": v.tolist()} for v in x]
            rows.append({"unit": f"U{u}", "before": run[:-1], "after": run[-1], **({"resolution": {"q0": gain.tolist()}} if declared else {})})
        found += sum(r["significant_change"] for r in base.screening.compare({"units": rows, "spread": spread}, base.limits())[0]["units"])
    return found / units


class Calibrated(unittest.TestCase):
    def test_false_alarms(self):
        cases = [(kind, w, m, runs, spread, declared) for kind in ("gain", "offset", "both") for w in (0.2, 0.5, 1.0) for m in (4, 128)
                 for runs in (2, 5, 20) for spread in ("channel", "pooled") for declared in (True, False)]
        for k, case in enumerate(cases):
            if not base.SLOW and k % 5:
                continue
            units, limit = (400, 0.09) if not base.SLOW else (4000, 0.065) if case[2] < 128 else (2000, 0.07)
            with self.subTest(case=case):
                self.assertLessEqual(rate(units, [20261421, k], *case), limit)
        with mock.patch.object(base.screening, "looks_rounded", lambda before, after: False):
            self.assertGreater(rate(200, [1], "gain", 0.2, 128, 5, "channel", False), 0.3)


if __name__ == "__main__":
    unittest.main()

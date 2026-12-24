"""environment_response.py (K4): few, paired or irregular readings of the variable, in the fit and in a later correction, by toys.
Gates K4-SPARSE and K4-LATER-READINGS; full size with HEP_SLOW_TESTS=1."""
import json
import os
import unittest

import numpy as np

from tests.skills.hep_detector.test_environment_response import COEFFICIENT, LAG, READINGS, document, tool

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"


class Readings(unittest.TestCase):
    def test_few_readings_are_never_silent(self):
        """a wrong interval of the coefficient without a flag, for a cycle of 24 h with and without a random walk, read every 2 to 8 h, or every
        3 or 6 h by two or three readings close together, or at irregular times, or often at first"""
        cases = [(m, hours, walk, kind) for m in ("delay", "first-order") for hours, kind in ((2, "even"), (3, "even"), (4, "even"), (6, "even"), (8, "even"), (3, "pairs"), (6, "pairs"), (4, "irregular"), (6, "bursts"), (6, "burst at the start"),
                                                                           (6, "wide bursts"), (6, "dense, then sparse"))
                 for walk in (False, True)]
        for k, (model, hours, walk, kind) in enumerate(cases):
            if not SLOW and k not in (2, 7, 12, 20, 46):
                continue
            rng, toys, silent = np.random.default_rng([20261624, k]), 300 if SLOW else 40, 0
            for _ in range(toys):
                doc = document(rng, model, 100, confidence_level=0.95)
                if not walk:
                    cycle = 20 + 3 * np.sin(2 * np.pi * (READINGS / 24 + rng.uniform()))
                    followed = tool.lagged({"time": READINGS, "value": cycle}, np.array(doc["response"]["time"]), model, [LAG])[0]
                    doc["environment"]["value"], doc["response"]["value"] = cycle.tolist(), (100 + COEFFICIENT * (followed - 20) + rng.normal(0, 0.5, 100)).tolist()
                chosen = np.arange(0, len(READINGS) - 4 * hours, 4 * hours)
                chosen = {"even": chosen, "pairs": np.union1d(chosen, chosen + 1), "bursts": np.unique([chosen, chosen + 1, chosen + 2]), "burst at the start": np.union1d(chosen, [1, 2]),
                          "wide bursts": np.unique([chosen, chosen + 4, chosen + 8]), "dense, then sparse": np.union1d(np.arange(240), chosen),
                          "irregular": chosen + rng.integers(0, 2 * hours, len(chosen))}[kind]
                for key in ("time", "value"):
                    doc["environment"][key] = np.array(doc["environment"][key])[chosen].tolist()
                found = tool.fit(doc)[0]["intervals"]
                low, high = found["coefficient"]["interval"]
                silent += not low <= COEFFICIENT <= high and not found["flagged"]
            with self.subTest(model=model, hours=hours, walk=walk, kind=kind):
                self.assertLessEqual(silent / toys, 0.02)

    def test_correction_with_fewer_later_readings(self):
        """fit with readings every hour, later readings every 1 to 6 h, some in bursts or often at first: true correction outside the interval of 95 %; for 6 h a warning"""
        cases = [(m, hours, size) for m in ("delay", "first-order") for hours, size in ((1, 1), (2, 1), (3, 1), (3, 2), (3, 3), (6, 1), (4, "dense, then sparse"))]
        for k, (model, hours, size) in enumerate(cases):
            if not SLOW and k not in (4, 9):
                continue
            rng, missed, warned = np.random.default_rng([20261625, k]), [], []
            toys = 200 if SLOW else 40
            for _ in range(4 * toys):  # a flagged fit, or a series without a corrected value, does not count
                if len(missed) == toys:
                    break
                doc = document(rng, model, 100, confidence_level=0.95)
                for key in ("time", "value"):
                    doc["environment"][key] = doc["environment"][key][::4]
                found = tool.fit(doc)[0]
                if found["intervals"]["flagged"]:
                    continue
                later = document(rng, model, 200)
                truth = COEFFICIENT * (tool.lagged({"time": READINGS, "value": np.array(later["environment"]["value"])}, np.array(later["response"]["time"]), model, [LAG])[0] - 20)
                chosen = np.unique([np.arange(0, len(READINGS) - 2, 4 * hours) + shift for shift in range(size if size in (1, 2, 3) else 1)])
                chosen = chosen if size in (1, 2, 3) else np.union1d(np.arange(480), chosen)  # every 0.25 h until 60 h
                environment = {**later["environment"], **{key: np.array(later["environment"][key])[chosen].tolist() for key in ("time", "value")}, "max_gap": 1.1 * hours}
                out, warnings, _ = tool.apply({"response": later["response"], "environment": environment, "time_unit": "h"}, json.loads(json.dumps(tool._plain({**found, "status": "ok"}))))
                rows = [(row["correction_interval"], value) for row, value in zip(out["series"], truth) if row["corrected"] is not None]
                if not rows:
                    continue
                missed.append(np.mean([not low <= value <= high for (low, high), value in rows]))
                warned.append(any("too few readings" in w for w in warnings))
            with self.subTest(model=model, hours=hours, size=size):
                self.assertEqual(len(missed), toys)
                if hours < 6:
                    self.assertLessEqual(np.mean(missed), 0.09 if SLOW else 0.12)
                else:
                    self.assertTrue(all(warned))


if __name__ == "__main__":
    unittest.main()

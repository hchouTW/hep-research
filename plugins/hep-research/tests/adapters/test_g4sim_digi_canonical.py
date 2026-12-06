"""Task g4sim-digi WP1a item 3: the canonical job g4sim_digi reads (core/simulation/digitize.canonical_job and
canonical_bins, called by the g4sim evaluator through eligible_job). Refusals give evaluator.digitizer_ineligible and
never an uncaught exception; every other job is written so that strtod reads back the exact values; the int bounds of
the author's decision (A67: 2^26 for an int resolution_scale, 2^53 for any other real field) hold against the binary
on their edges. Synthetic (the S8 gate fixtures)."""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "adapters" / "geant4" / "assets"))
sys.path.insert(0, str(ROOT / "adapters" / "geant4" / "tests" / "g4proto" / "s8_gates"))

import digi_determinism as S8  # noqa: E402
import g4sim_digi_support as GS  # noqa: E402
import g4sim_simcal_eval as E  # noqa: E402
from core.simcal import design_g4sim as DG  # noqa: E402
from core.simulation import digitize  # noqa: E402

A, B = S8.fixture_jobs(1)["A"], S8.fixture_jobs(1)["B"]
ROWS = S8.fixture_bins(6, 3)


def edited(job, path, value):
    job = copy.deepcopy(job)
    *head, last = path
    target = job
    for k in head:
        target = target[k]
    if value is KeyError:
        target.pop(last)
    else:
        target[last] = value
    return job


def refused(case, job, rows=ROWS, route=None):
    with case.assertRaises(DG.CheckError) as cm:
        E.eligible_job(job, rows, route)
    case.assertEqual(cm.exception.code, "evaluator.digitizer_ineligible")
    return str(cm.exception)


class Refusals(unittest.TestCase):
    def test_keys(self):
        for key in ("01", "-0", "1x", " 1", str(2 ** 63), str(-2 ** 63 - 1)):
            job = edited(A, ("efficiencies", key), A["efficiencies"]["1"])
            doc, reasons = digitize.canonical_job(digitize.job_with_keys(job))
            self.assertIsNone(doc)
            self.assertTrue(any("canonical int64" in r for r in reasons), key)
            job = edited(B, ("timing", "transit", "counts", key), [1] * 40)
            self.assertTrue(any("canonical int64" in r for r in digitize.canonical_job(digitize.job_with_keys(job))[1]))

    def test_booleans_types_and_non_finite(self):
        for path, value in [(("electronics", "bits"), True), (("electronics", "lsb"), True),
                            (("sensor", "gain"), "1.0"), (("sensor", "gain"), None), (("sensor", "gain"), [1.0]),
                            (("stage", "light_yield_per_MeV"), float("inf")), (("sensor", "dark_rate_per_ns"), float("nan")),
                            (("stage", "yield_relative_width"), float("nan")), (("timing", "decay_ns"), float("inf")),
                            (("timing", "transit", "transit_ns"), float("nan")), (("efficiencies", "0"), [True, 0.1, 0.1, 0.1]),
                            (("electronics", "threshold"), -0.5), (("electronics", "threshold"), float("nan"))]:
            job = edited(A, path, value)
            doc, reasons = digitize.canonical_job(digitize.job_with_keys(job) if "keys" not in job else job)
            self.assertIsNone(doc, (path, value))
            self.assertTrue(reasons, (path, value))

    def test_int_bounds(self):
        for path, ok, bad in [(("stage", "resolution_scale"), 2 ** 26, 2 ** 26 + 1),
                              (("stage", "light_yield_per_MeV"), 2 ** 53, 2 ** 53 + 1),
                              (("sensor", "gain"), 10 ** 8, 2 ** 53 + 1), (("electronics", "lsb"), 2 ** 53, 10 ** 400),
                              (("timing", "transit", "transit_ns"), 7, 2 ** 60)]:
            self.assertEqual(digitize.canonical_job(digitize.job_with_keys(edited(A, path, ok)))[1], [], path)
            self.assertTrue(digitize.canonical_job(digitize.job_with_keys(edited(A, path, bad)))[1], path)
            self.assertTrue(digitize.canonical_job(digitize.job_with_keys(edited(A, path, -bad)))[1], path)
        self.assertEqual(digitize.canonical_job(digitize.job_with_keys(edited(A, ("stage", "resolution_scale"),
                                                                              float(2 ** 40))))[1], [])

    def test_bin_rows(self):
        for row in [(0, 3, 1, 1, 0.5, 2), (0, 3, 1, 0.5, True, 2), (0, 3, 1, 10 ** 400, 0.5, 2),
                    (0, 3, 1, 0.5, 0.5, -1), (0, 3, 1, 0.5, 0.5, 2 ** 53 + 1), (0, 3, 1, 0.5, 0.5, 2.0),
                    (True, 3, 1, 0.5, 0.5, 2), (0, 2 ** 63, 1, 0.5, 0.5, 2), (0, 3, "1", 0.5, 0.5, 2)]:
            self.assertTrue(digitize.canonical_bins([row]), row)
        self.assertEqual(digitize.canonical_bins([(0, 2 ** 33 + 5, 7, 1e308, 0.0, 2 ** 53)]), [])

    def test_missing_fields_and_conditions(self):
        for path in [("sensor", "gate_ns"), ("electronics", "noise_sigma"), ("stage", "light_yield_per_MeV"),
                     ("timing", "decay_ns"), ("timing", "transit", "transit_ns")]:
            self.assertTrue(digitize.canonical_job(digitize.job_with_keys(edited(A, path, KeyError)))[1], path)
        keyed = digitize.job_with_keys(A)
        self.assertTrue(digitize.canonical_job(edited(keyed, ("keys",), KeyError))[1])
        self.assertTrue(digitize.canonical_job(edited(keyed, ("keys", "stage"), [1, 2 ** 32]))[1])
        # WP3: a snapshot becomes the marker conditions_table, None until the caller builds the side table; null is
        # refused, and so is a threshold below 0 among the snapshot's defaults or rows (checked statically)
        self.assertIn("conditions: a condition-snapshot/1 object", digitize.canonical_job(dict(keyed, conditions=None))[1])
        doc, reasons = digitize.canonical_job(dict(keyed, conditions={}, event_time_ns={"0": 2 ** 60}))
        self.assertEqual(reasons, [])
        self.assertEqual((doc["conditions_table"], "conditions" in doc, "event_time_ns" in doc), (None, False, False))
        for snapshot in ({"defaults": {"threshold": -1.0}}, {"iovs": [{"rows": [{"threshold": "2"}]}]},
                         {"iovs": [{"rows": [{"threshold": True}]}]}):
            self.assertTrue(any("threshold" in r for r in digitize.canonical_job(dict(keyed, conditions=snapshot))[1]))
        self.assertIn("route 1", " ".join(digitize.canonical_job(keyed, route="1")[1]))
        self.assertEqual(digitize.canonical_job(keyed, route="3")[1], [])

    def test_never_raises(self):
        for junk in (None, [], {"schema": digitize.SCHEMA}, {"stage": 3}, {"schema": digitize.SCHEMA, "stage": {"name": 1},
                     "channels": "abc"}):
            doc, reasons = digitize.canonical_job(junk)
            self.assertIsNone(doc)
            self.assertTrue(reasons)
        self.assertTrue(digitize.canonical_bins([None, (1, 2)]))

    def test_evaluator_refusal(self):
        refused(self, edited(A, ("electronics", "threshold"), -1.0))
        refused(self, A, ROWS + [(9, 3, 1, 1, 0.5, 2)])
        refused(self, A, route="1")
        with self.assertRaises(digitize.DigiError):                 # check_job's own error comes first, as Python's
            E.eligible_job(edited(A, ("channels",), []), ROWS)


class Written(unittest.TestCase):
    def test_round_trip_and_dropped_fields(self):
        for job in (A, B, edited(A, ("timing",), None), edited(edited(A, ("stage", "yield_relative_width"), KeyError),
                                                                  ("timing", "rise_ns"), KeyError)):
            doc = E.eligible_job(job, ROWS)
            back = json.loads(json.dumps(doc, allow_nan=False))
            self.assertEqual(back, doc)
            for f in ("run_seed", "replica", "readout", "event_time_ns"):
                self.assertNotIn(f, doc)
            self.assertNotIn("name", doc["sensor"])
            self.assertEqual(doc["stage"]["name"], job["stage"]["name"])
            self.assertEqual(doc["keys"], digitize.job_with_keys(job)["keys"])
            for f, v in doc["stage"].items():
                if f != "name":
                    self.assertIs(type(v), float)
                    self.assertEqual(float(repr(v)), job["stage"][f])

    def test_event_time_alone_is_accepted(self):
        job = dict(A, event_time_ns={"0": 2 ** 60, "1": float("inf")})
        doc = E.eligible_job(job, ROWS)
        self.assertNotIn("event_time_ns", doc)


@unittest.skipIf(GS.COMPILER is None, "no C++ compiler: g4sim_digi is not built")
class Edges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.binary = str(GS.build(Path(cls.tmp.name), defines=GS.identity_defines()))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def same(self, job, rows=ROWS):
        doc = E.eligible_job(job, rows)
        cpp = E.run_g4sim_digi(self.binary, doc, rows, len(job["channels"]))
        py = digitize.digitize(job, rows)[0]
        self.assertIsNotNone(cpp)
        self.assertEqual([(*r[:4], r[4].hex(), r[5]) for r in py], [(*r[:4], r[4].hex(), r[5]) for r in cpp])

    def test_int_resolution_scale_and_gain_at_their_bounds(self):
        tiny = [(e, v, b, L * 1e-12, S * 1e-12, n) for e, v, b, L, S, n in ROWS[:40]]
        job = edited(edited(A, ("stage", "resolution_scale"), 2 ** 26), ("stage", "light_yield_per_MeV"), 2 ** 53 - 1)
        self.same(edited(job, ("timing",), None), tiny)
        self.same(edited(edited(A, ("sensor", "gain"), 10 ** 8), ("timing",), None))
        self.same(edited(B, ("sensor", "gain"), 3))


if __name__ == "__main__":
    unittest.main()

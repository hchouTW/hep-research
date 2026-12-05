"""Task g4sim-digi WP2: the per-evaluator cache of batch_tables and the NumPy paths of the g4sim evaluator
(adapters/geant4/assets/g4sim_simcal_eval.py), against the per-row code they replace: identical numbers (float.hex),
a bad batch failing where it failed and only when used, the cache keyed on the batch object, read-only columns, and
the per-row fallbacks. The comparison with the base commit is tests/core/test_simcal_g4sim_eval_base.py. Synthetic."""
from __future__ import annotations

import copy
import math
import random
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "adapters" / "geant4" / "assets"))

import simcal_g4sim_eval_fixtures as GE  # noqa: E402
import test_simcal_g4sim_eval_base as TB  # noqa: E402
import g4sim_simcal_eval as E  # noqa: E402
import g4sim_simulate as simulate  # noqa: E402
from core.simcal import design_g4sim as DG  # noqa: E402


def evaluator(**kw):
    plan = TB._plan(**kw)
    return E.G4simEvaluator(plan["evaluator"], plan)


THETAS = [{}, {"light_yield": 230.0}, {"birks": 0.13}, {"gain": 1.2, "birks": 0.08}, {"beam_mean": "530"}]


class Cache(unittest.TestCase):
    def test_cached_equals_uncached(self):
        for coupling in ("quantile", "g4sim"):
            cached, fresh = evaluator(coupling=coupling), evaluator(coupling=coupling)
            for theta in THETAS * 2:
                fresh.__dict__.pop("_table_cache", None)
                fresh.__dict__.pop("_view_slot", None)
                for seeds in (None, {"batch": "other"}):
                    self.assertEqual(TB.exact(cached.evaluate(theta, seeds=seeds)),
                                     TB.exact(fresh.evaluate(theta, seeds=seeds)), (coupling, theta, seeds))
            self.assertEqual(sorted(cached._table_cache), ["nominal", "other"])

    def test_one_table_per_batch_object(self):
        e = evaluator()
        e.evaluate({})
        tab, view = e._table_cache["nominal"][1:]
        e.evaluate({"gain": 1.1})
        self.assertIs(e._table_cache["nominal"][1], tab)
        e.batches["nominal"] = copy.deepcopy(e.batches["nominal"])        # same name, another object: computed afresh
        r = e.evaluate({"gain": 1.1})
        self.assertIsNot(e._table_cache["nominal"][1], tab)
        self.assertEqual(TB.exact(r), TB.exact(evaluator().evaluate({"gain": 1.1})))

    def test_bad_batch_fails_when_used_and_only_then(self):
        plan = TB._plan()
        bad = GE.batch(303, 5000, 10, use="validation")
        bad["cells"] = bad["cells"] + [[99999, GE.SPLIT, 1, 0, 1.0, 2, 0.0]]       # an event outside the interval
        plan["evaluator"]["batches"]["bad"] = bad
        e = E.G4simEvaluator(plan["evaluator"], plan)
        e.evaluate({})                                                          # never used: no failure
        for _ in range(2):                                                      # used: fails each time, not kept
            with self.assertRaises(DG.CheckError) as cm:
                e.evaluate({}, seeds={"batch": "bad"})
            self.assertEqual(cm.exception.code, "batch.event")
            self.assertNotIn("bad", e._table_cache)

    def test_columns_are_read_only(self):
        e = evaluator()
        e.evaluate({"birks": 0.12})
        view = e._table_cache["nominal"][2]
        for a in (view.events, view.primaries):
            with self.assertRaises(ValueError):
                a[0] = 1
        tab = e._table_cache["nominal"][1]
        self.assertIsInstance(tab["split"], list)            # batch_tables' return value is unchanged in form
        self.assertFalse(any(isinstance(v, np.ndarray) for v in tab.values() if not isinstance(v, dict)))

    def test_told_batch_from_state_is_read_afresh(self):
        e = evaluator()
        told = GE.batch(404, 0, 20, use="fit", point={"wrapping": "0.7"})
        e.batches["point:0"] = told
        a = e.evaluate({"wrapping": "0.7"})
        self.assertIn("point:0", e._table_cache)
        e.batches["point:0"] = copy.deepcopy(told)
        b = e.evaluate({"wrapping": "0.7"})
        self.assertEqual(TB.exact(a), TB.exact(b))


class Birks(unittest.TestCase):
    def test_numpy_terms_equal_g4sim_simulate(self):
        rnd = random.Random(7)
        for trial in range(300):
            rows = [(rnd.choice([rnd.randrange(0, 200), rnd.randrange(600, 800), rnd.randrange(0, 800)]),
                     rnd.choice([rnd.uniform(0, 5), rnd.uniform(0, 1e-6), 10 ** rnd.uniform(-30, 3)]))
                    for _ in range(rnd.randrange(0, 40))]
            tab = {"first": 0, "n": 1, "primaries": {}, "dedx": {(0, 1): rows, (0, 2): rows[::-1]}}
            kb = rnd.choice([0.0, 0.126, rnd.uniform(0, 1), 10 ** rnd.uniform(-6, 2)])
            rw, bd = E.TableView(tab).birks(kb)
            for key, r in tab["dedx"].items():
                self.assertEqual(rw[key].hex(), simulate.reweighted(r, kb).hex(), (trial, key))
                self.assertEqual(bd[key].hex(), simulate.reweighting_bound(r, kb).hex(), (trial, key))

    def test_visible_with_bound_shift(self):
        e = evaluator()
        batch = e.batches["nominal"]
        tab = E.batch_tables(batch, e.scorers)
        events = np.arange(tab["first"], tab["first"] + tab["n"])
        for sign in (0, 1, -1):
            e._bound_sign = sign
            vis, bound = e._visible(tab, events, 0.13)
            for key, rows in tab["dedx"].items():
                self.assertEqual(vis[key].hex(), e._kb_visible(rows, 0.13).hex())
                self.assertEqual(bound[key].hex(), simulate.reweighting_bound(rows, 0.13).hex())
        e._bound_sign = 0

    def test_non_float_inputs_take_the_per_row_functions(self):
        e = evaluator()
        tab = E.batch_tables(e.batches["nominal"], e.scorers)
        key = next(iter(tab["dedx"]))
        tab["dedx"][key] = [(n, int(1000 * x) or 1) for n, x in tab["dedx"][key]]      # int energies
        vis, bound = e._visible(tab, None, 0.13)
        self.assertEqual(vis[key].hex(), simulate.reweighted(tab["dedx"][key], 0.13).hex())
        vis, _ = e._visible(E.batch_tables(e.batches["nominal"], e.scorers), None, 1)        # an int k_B
        self.assertTrue(all(type(v) is float for v in vis.values()))


class Values(unittest.TestCase):
    def setUp(self):
        self.e = evaluator()
        self.tab = E.batch_tables(self.e.batches["nominal"], self.e.scorers)
        self.events = np.arange(self.tab["first"], self.tab["first"] + self.tab["n"])
        self.vis, _ = self.e._visible(self.tab, self.events, 0.1)
        self.rows = self.e._digitize(self.e.nominal_theta, self.tab, self.e.batches["nominal"], 0.1, 0.1)

    def check(self, rows, events=None, vis=None):
        events = self.events if events is None else events
        for o in TB.OBSERVABLES:
            fast = self.e._values(o, self.tab, events, self.vis if vis is None else vis, rows)
            loop = self.e._values_loop(o, self.tab, events, self.vis if vis is None else vis, rows)
            self.assertEqual(TB.exact(fast), TB.exact(loop), o["name"])

    def test_vectorized_equals_loop(self):
        self.check(self.rows)
        self.check([])
        self.check(self.rows, vis={})

    def test_huge_and_none_values(self):
        rows = [(e, v, c, n * 2 ** 70 + 1, q, None if c else code) for e, v, c, n, q, code in self.rows]
        self.check(rows)

    def test_other_events_and_foreign_rows_take_the_loop(self):
        self.check(self.rows, events=self.events[::-1].copy())
        rows = self.rows + [(10 ** 6, 1, 0, 1, 1.0, 1)]
        with self.assertRaises(KeyError):
            self.e._values(TB.OBSERVABLES[0], self.tab, self.events, self.vis, rows)
        with self.assertRaises(TypeError):
            self.e._values(TB.OBSERVABLES[0], self.tab, self.events, self.vis, None)

    def test_float_volume_ids_take_the_loop(self):
        rows = [(e, float(v), c, n, q, code) for e, v, c, n, q, code in self.rows]
        self.check(rows)


if __name__ == "__main__":
    unittest.main()

"""training_data.py with .npz, Parquet and ROOT tables: particle columns, masks, ids, missing values, parameter values.

The list columns of table_reader.py (interface I1: an object array with one float array per row) are built by hand here, and
read from a real file as soon as the reader has that format."""
import contextlib
import io
import importlib.util
import json
import sys
import tempfile
import unittest
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "assets"))
import table_reader  # noqa: E402
import training_data  # noqa: E402
from training_data import InputError  # noqa: E402

PARTICLES = {"pt": [[30.0, 20.0, 5.0], [7.0], [], [9.0, 8.0]], "eta": [[0.1, -0.2, 0.3], [1.0], [], [-1.0, 0.5]]}
PADDED = {"pt": [[30, 20, 5], [7, 0, 0], [0, 0, 0], [9, 8, 0]], "eta": [[0.1, -0.2, 0.3], [1, 0, 0], [0, 0, 0], [-1, 0.5, 0]]}
MASK = np.array([[1, 1, 1], [1, 0, 0], [0, 0, 0], [1, 1, 0]])


def lists(rows):
    out = np.empty(len(rows), dtype=object)
    for i, row in enumerate(rows):
        out[i] = np.array(row, dtype=float)
    return out


class ParticleColumnTests(unittest.TestCase):
    def test_list_columns_equal_the_padded_form(self):
        particles, mask = training_data.stored_particles({f: lists(v) for f, v in PARTICLES.items()}, ["pt", "eta"])
        self.assertEqual(mask.tolist(), MASK.astype(bool).tolist())
        self.assertEqual(particles.tolist(), np.stack([PADDED["pt"], PADDED["eta"]], axis=2).tolist())
        again, same = training_data.stored_particles({**{f: np.array(v) for f, v in PADDED.items()}, "real": MASK},
                                                     ["pt", "eta"], "real")
        self.assertEqual((again.tolist(), same.tolist()), (particles.tolist(), mask.tolist()))

    def test_without_a_mask_every_entry_of_an_array_is_real(self):
        _, mask = training_data.stored_particles({"pt": np.array(PADDED["pt"])}, ["pt"])
        self.assertTrue(mask.all())

    def test_lists_that_do_not_fit_are_refused(self):
        uneven = {"pt": lists([[1, 2]]), "eta": lists([[1]])}
        absent = {"pt": np.array([None], dtype=object)}
        mixed = {"pt": lists([[1, 2]]), "eta": np.zeros((1, 2))}
        for table, names, mask, message in ((uneven, ["pt", "eta"], None, "differ in length"), (absent, ["pt"], None, "without a list"),
                                            (mixed, ["pt", "eta"], None, "mixed"), ({"pt": np.zeros(3)}, ["pt"], None, "shape"),
                                            ({"pt": np.zeros((2, 3)), "real": np.ones((2, 2), int)}, ["pt"], "real", "shape")):
            with self.subTest(message=message), self.assertRaisesRegex(InputError, message):
                training_data.stored_particles(table, names, mask)

    def test_masks_of_zeros_and_ones(self):
        """A13: integers 0/1 count as booleans in every function that takes stored values; everything else is refused."""
        particles = np.arange(24.0).reshape(4, 3, 2)
        names = ["pt", "eta"]
        step = {"step": "standardize-particles", "features": names, "mean": [1.0, 2.0], "std": [2.0, 3.0]}
        calls = {
            "summary_features": lambda m: training_data.summary_features(["multiplicity", "sum:pt", "max:eta"], particles, m, names),
            "first_particles": lambda m: np.concatenate([a.ravel() for a in training_data.first_particles(particles, m, 2)]),
            "fit_particle_standardization": lambda m: training_data.fit_particle_standardization(particles, m, names)["mean"],
            "apply_particle_preprocessing": lambda m: training_data.apply_particle_preprocessing(particles, m, [step], names),
            "stored_particles": lambda m: training_data.stored_particles({"pt": particles[:, :, 0], "real": m}, ["pt"], "real")[1]}
        for name, call in calls.items():
            with self.subTest(function=name):
                expected = np.asarray(call(MASK.astype(bool)))
                for kind in ("int64", "uint8"):
                    np.testing.assert_array_equal(np.asarray(call(MASK.astype(kind))), expected)
                for wrong in (MASK * 2, -MASK, MASK.astype(float), MASK.astype(str)):
                    with self.assertRaisesRegex(InputError, "mask"):
                        call(wrong)

    def test_cut_keeps_the_first_real_particles(self):
        particles = np.arange(1.0, 9.0).reshape(2, 4, 1)
        cut, kept = training_data.first_particles(particles, np.array([[0, 1, 1, 1], [0, 0, 0, 1]]), 2)
        self.assertEqual(cut[:, :, 0].tolist(), [[2, 3], [8, 0]])
        self.assertEqual(kept.tolist(), [[True, True], [True, False]])


class ReadEventsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.dir = Path(self.folder.name)

    def stored_table(self, **columns):
        path = self.dir / f"events{len(list(self.dir.iterdir()))}.npz"
        np.savez(path, **columns)
        return path

    def test_large_integer_ids_and_class_names(self):
        path = self.stored_table(event=np.array([2**53 + 1, 2**53 + 2, 5]), kind=np.array(["photon", "electron", "photon"]),
                        e=np.array([1.0, 2.0, 3.0], dtype="float32"), w=np.array([1.0, -1.0, 2.0]))
        events = training_data.read_events(path, "m.json", id_column="event", label_column="kind", weight_column="w",
                                           label_names=["photon", "electron"])
        self.assertEqual(events["ids"], [2**53 + 1, 2**53 + 2, 5])
        self.assertEqual(training_data.canonical_key(events["ids"][0]), "9007199254740993")
        self.assertEqual((events["y"].tolist(), events["w"].tolist(), events["features"]), ([0, 1, 0], [1, -1, 2], ["e"]))

    def test_regression_target_and_protected_column(self):
        path = self.stored_table(id=np.arange(3), energy=np.array([1.5, -2.0, 0.0]), a=np.ones(3), mass=np.array([9.0, 8.0, 7.0]))
        events = training_data.read_events(path, None, label_column="energy", task="regression", protected_column="mass")
        self.assertEqual((events["y"].tolist(), events["labels"], events["features"]), ([1.5, -2, 0], ["energy"], ["a"]))
        self.assertEqual(events["protected"].tolist(), [9, 8, 7])

    def test_refusals(self):
        good = {"id": np.arange(2), "label": np.array([0, 1]), "a": np.array([1.0, 2.0])}
        for change, options, message in (
                ({"label": np.array([0.0, 1.5])}, {}, "whole numbers"), ({"id": np.array([3, 3])}, {}, "duplicate ids"),
                ({"id": np.array([True, False])}, {}, "booleans"), ({"a": np.array([1.0, np.nan])}, {}, "non-finite"),
                ({"a": np.ones((2, 3))}, {}, "several values per row"), ({}, {"features": ["b"]}, "missing"),
                ({}, {"features": ["a", "label"]}, "label is among"), ({}, {"tree": "events"}, "ROOT"),
                ({"pt": np.array([[1.0, np.inf], [1.0, 1.0]])}, {"particle_features": ["pt"]}, "non-finite feature of a real"),
                ({"label": np.array(["x", "y"])}, {"label_names": ["x", "z"]}, "not among the label names")):
            with self.subTest(message=message), self.assertRaisesRegex(InputError, message):
                training_data.read_events(self.stored_table(**{**good, **change}), "m.json", **options)

    def check_lists_from(self, path, **options):
        """A table with list columns: refused with the reader's own message while it lacks the format, right afterwards."""
        if path.suffix not in table_reader.FORMATS:
            with self.assertRaisesRegex(InputError, "unsupported table format"):
                training_data.read_events(path, "m.json", particle_features=["pt", "eta"], **options)
            return
        events = training_data.read_events(path, "m.json", particle_features=["pt", "eta"], features=["met"], **options)
        self.assertEqual(events["mask"].tolist(), MASK.astype(bool).tolist())
        np.testing.assert_allclose(events["particles"][:, :, 0], PADDED["pt"])
        self.assertEqual((events["x"].tolist(), events["y"].tolist()), ([[1], [2], [3], [4]], [0, 1, 0, 1]))
        self.assertEqual([str(v) for v in events["ids"]], ["1", "2", "3", "4"])

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow not installed")
    def test_parquet(self):
        import pyarrow
        import pyarrow.parquet
        path = self.dir / "events.parquet"
        pyarrow.parquet.write_table(pyarrow.table({"id": [1, 2, 3, 4], "label": [0, 1, 0, 1], "met": [1.0, 2.0, 3.0, 4.0],
                                                   **PARTICLES}), path)
        self.check_lists_from(path)

    @unittest.skipUnless(importlib.util.find_spec("uproot") and importlib.util.find_spec("awkward"), "uproot not installed")
    def test_root(self):
        import awkward
        import uproot
        path = self.dir / "events.root"
        with uproot.recreate(path) as folder:
            folder["events"] = {"id": np.arange(1, 5), "label": np.array([0, 1, 0, 1]), "met": np.array([1.0, 2.0, 3.0, 4.0]),
                                **{f: awkward.values_astype(awkward.Array(v), "float64") for f, v in PARTICLES.items()}}
        self.check_lists_from(path, tree="events")


class PreprocessingTests(unittest.TestCase):
    def test_a_stored_rounding_error_gives_a_warning(self):
        """What releases up to 0.101.0 stored for the constant 91.2 of a million rows. The training range of a feature, where it is known, decides."""
        step = {"step": "standardize", "features": ["a", "b", "c"], "mean": [91.2, 1.8e9, 3e9], "std": [1.7e-9, 0.3, 1.0]}
        warn = training_data.preprocessing_warnings
        (sure,) = warn([step], {"a": (91.2, 91.2), "b": (1.8e9, 1.8e9 + 1), "c": (2.9e9, 3.1e9)})
        self.assertRegex(sure, "^'a': constant in the training.*train again")
        self.assertIn("a rounding error or a floor (before 0.10.0)", sure)
        self.assertEqual(warn([{**step, "std": [1.0, 0.3, 1.0]}], {f: (m, m) for f, m in zip("abc", step["mean"])})[0][:4], "'b':")
        for std in (1.0, 20.0):  # a constant, but the std comes from another tool and is no rounding error
            self.assertEqual(warn([{**step, "features": ["a"], "mean": [91.2], "std": [std]}], {"a": (91.2, 91.2)}), [])
        self.assertEqual(len(warn([{**step, "features": ["a"], "mean": [0.0], "std": [1e-12]}], {"a": (0.0, 0.0)})), 1)  # the floor
        (maybe,) = warn([{**step, "step": "standardize-particles"}], {"a": (0.0, 1.0)})  # the ranges are those of event features
        self.assertRegex(maybe, "^'a', 'b': .*train again.*If it varied, subtract an offset")
        self.assertEqual(warn([{"step": "missing-values"}, {**step, "std": [1.0, 1.0, 1.0]}]), [])

    def test_whole_numbers_as_float_labels(self):
        for names in (None, ["background", "signal"]):
            self.assertEqual(training_data._class_indices("t", [0.0, 1.0, 1.0], names).tolist(), [0, 1, 1])
        self.assertEqual(training_data._class_indices("t", ["signal", "background"], ["background", "signal"]).tolist(), [1, 0])
        with self.assertRaisesRegex(InputError, "1.7"):
            training_data._class_indices("t", [0.0, 1.7], ["background", "signal"])

    def test_negative_weights_that_the_resampling_leaves(self):
        x, label = np.array([[0.0], [0.0], [1.0], [2.0]]), np.zeros(4, dtype=int)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            _, w, record = training_data.training_weights(label, np.array([-1.0, 1.0, 1.0, 1.0]), 1, negative_weights="resample", x=x)
        self.assertEqual((record["n_negative"], record["resampling"]["0"]["cells_still_negative"]), (int((w < 0).sum()), 0))
        self.assertGreater(record["n_negative"], 0)
        share = np.abs(w[w < 0]).sum() / np.abs(w).sum()
        self.assertIn(f"{record['n_negative']} event(s) still have a negative weight", err.getvalue())
        self.assertIn(f"{share:.2%} of the summed |w|", err.getvalue())
        self.assertIn(record["warning"], err.getvalue())
        with contextlib.redirect_stderr(io.StringIO()) as err:  # without a repeated point nothing is left and nothing said
            _, w, record = training_data.training_weights(label, np.array([-1.0, 3.0, 1.0, 1.0]), 1, negative_weights="resample",
                                                          x=np.arange(4.0)[:, None])
        self.assertEqual((record["n_negative"], err.getvalue(), "warning" in record), (0, "", False))

    def test_sentinel_in_single_precision(self):
        values = np.array([-999.9, float(np.float32(-999.9)), -999.8, np.nan])
        self.assertEqual(training_data.is_sentinel(values, [-999.9]).tolist(), [True, True, False, False])
        far = np.array([1e39, np.inf, -np.inf, 1.7976931348623157e308, 3.4028234663852886e38])   # beyond float32 there is one spelling
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            for sentinel, found in ((1e39, 0), (1.7976931348623157e308, 3), (3.4028234663852886e38, 4), (3.4028235e38, 4)):
                self.assertEqual(np.flatnonzero(training_data.is_sentinel(far, [sentinel])).tolist(), [found])
        self.assertEqual(seen, [])

    def test_forms_of_a_sentinel(self):
        """The cases of the one rule (table_reader.sentinel_forms): declared value, table, rows that match."""
        single = float(np.float32(-999.9))
        tiny, smallest = 2.2250738585072014e-308, float(np.finfo(np.float32).smallest_subnormal)
        cases = (
            (-999.9, np.array([-999.9, single, -999.8]), [0, 1]), (-999.9, np.array([-999.9, 0], np.float32), [0]),
            (single, np.array([-999.9, single, -999.8]), [0, 1]), (single, np.array([-999.9, 0], np.float32), [0]),
            (single, np.array([float("-999.9")]), [0]),                                                # as a CSV file stores it
            (tiny, np.array([0.0, -0.0, 1.0, tiny]), [3]), (tiny, np.array([0, 1], np.float32), []),   # underflow is not zero
            (1e-50, np.array([0.0, 1e-50]), [1]), (1e-50, np.array([0, 1], np.float32), []),
            (1e-40, np.array([0.0, 1e-40, float(np.float32(1e-40))]), [1]),                            # denormal: too coarse for a second form
            (smallest, np.array([0.0, smallest]), [1]), (smallest, np.array([0, smallest], np.float32), [1]),
            (1e39, np.array([1e39, np.inf]), [0]), (1e39, np.array([np.inf, 1], np.float32), []), (-1e39, np.array([-np.inf, -1e39]), [1]),
            (3.4028235677973366e38, np.array([np.inf, 3.4028235677973366e38]), [1]),
            (3.4028235e38, np.array([3.4028234663852886e38, np.inf], np.float32), [0]),
            (0, np.array([0.0, -0.0, tiny, 1e-50]), [0, 1]), (0.0, np.array([0, smallest], np.float32), [0]),
            (-999, np.array([-999, 0, 999]), [0]), (-999, np.array([-999, 0], np.float32), [0]),
            (16777217, np.array([16777216, 16777217, 16777218]), [0, 1]), (0.5, np.array([0.5, 0.25]), [0]))
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            for declared, values, rows in cases:
                with self.subTest(declared=declared, kind=values.dtype):
                    self.assertEqual(np.flatnonzero(training_data.is_sentinel(values, [declared])).tolist(), rows)
            self.assertEqual(training_data.is_sentinel(np.array([0.0, 1e39, -999.9]), [1e39, single]).tolist(), [False, True, True])
        self.assertEqual(seen, [])

    def test_missing_values_on_a_hand_made_table(self):
        """A12: fill value, rate, indicators, order and the standardization of the filled values, computed by hand."""
        x = np.array([[1.0, 10.0], [3.0, -999.0], [5.0, 30.0], [-1.0, -999.0]])
        step = training_data.fit_missing_values(x, {"b": [-999.0], "a": [-1.0]}, ["a", "b"])
        self.assertEqual(step, {"step": "missing-values", "features": {"a": [-1.0], "b": [-999.0]}, "fill": {"a": 3.0, "b": 20.0},
                                "indicators": ["a_missing", "b_missing"], "training_missing_rate": {"a": 0.25, "b": 0.5}})
        filled = training_data.fill_missing(x, [step], ["a", "b"])
        self.assertEqual(filled.tolist(), [[1, 10], [3, 20], [5, 30], [3, 20]])
        self.assertEqual(x[1, 1], -999.0)  # the caller's array is untouched
        steps = json.loads(json.dumps([step, training_data.fit_standardization(filled, ["a", "b"])]))
        inputs = training_data.apply_preprocessing(x, steps, ["a", "b"])
        np.testing.assert_allclose(inputs, [[-2 / 2**0.5, -(2**0.5), 0, 0], [0, 0, 0, 1], [2**0.5, 2**0.5, 0, 0], [0, 0, 1, 1]])

    def test_sentinel_of_a_single_precision_file(self):
        x = np.array([[1.0], [2.0], [-99.9]], dtype="float32").astype("float64")
        self.assertNotEqual(x[2, 0], -99.9)
        self.assertEqual(training_data.fit_missing_values(x, {"a": [-99.9]}, ["a"])["fill"], {"a": 1.5})

    def test_a_sentinel_that_training_never_saw_is_refused(self):
        for values, message in (([1.0, 2.0], "no training value"), ([-1.0, -1.0], "every training value")):
            with self.assertRaisesRegex(InputError, message):
                training_data.fit_missing_values(np.array(values)[:, None], {"a": [-1.0]}, ["a"])
        with self.assertRaisesRegex(InputError, "taken by features"):
            training_data.fit_missing_values(np.array([[1.0, 1.0], [-1.0, 1.0]]), {"a": [-1.0]}, ["a", "a_missing"])

    def test_background_parameters_follow_the_net_signal_weight(self):
        """Signal: point (1, 10) with net weight 3, (2, 20) with net weight 1. Whole points are drawn, 3 to 1."""
        signal = np.array([[1.0, 10.0]] * 4 + [[2.0, 20.0]])
        x = np.concatenate([signal, np.full((40000, 2), np.nan)])
        w = np.concatenate([[2, 2, -2, 1, 1], np.full(40000, -5.0)])
        y = np.concatenate([np.ones(5, int), np.zeros(40000, int)])
        out = training_data.draw_background_parameters(x, y, w, [0, 1], 3)
        self.assertEqual(out[:5].tolist(), signal.tolist())
        self.assertEqual({tuple(p) for p in out[5:].tolist()}, {(1.0, 10.0), (2.0, 20.0)})
        self.assertAlmostEqual(float((out[5:, 0] == 1).mean()), 0.75, delta=4 * (0.75 * 0.25 / 40000) ** 0.5)
        np.testing.assert_array_equal(out, training_data.draw_background_parameters(x, y, w, [0, 1], 3))
        with self.assertRaisesRegex(InputError, "net weight"):
            training_data.draw_background_parameters(x, y, -np.abs(w), [0], 3)


if __name__ == "__main__":
    unittest.main()

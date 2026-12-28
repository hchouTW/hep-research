"""Step S2: the split of train_bdt.py into the assets bdt_*.py, and the connections that later features use.

That a run gives the same bytes as before the split was checked against the parent program (docs/dev). Here: the connections.
No BDT backend is needed.
"""
import ast
import importlib.util
import re
import sys
import types
import unittest
import unittest.mock
from pathlib import Path

ML = Path(__file__).resolve().parents[3] / "skills" / "hep-ml"
sys.path[:0] = [str(ML / "assets"), str(ML / "scripts"), str(ML.parents[1])]
import bdt_folds  # noqa: E402
import bdt_inputs  # noqa: E402
import bdt_records  # noqa: E402
import bdt_weights  # noqa: E402
import train_bdt  # noqa: E402

PARTS = ("bdt_inputs", "bdt_folds", "bdt_weights", "bdt_backends", "bdt_evaluation", "bdt_records")
HAS_NUMPY = importlib.util.find_spec("numpy") is not None
CONFIG = {"features": ["a", "b"], "label": "y", "weight": "w", "event_number": "event", "folds": 2, "backend": "sklearn",
          "hyperparameters": {"max_depth": [2]}, "objective": "auc"}


def imported_parts(name):
    tree = ast.parse((ML / "assets" / f"{name}.py").read_text(encoding="utf-8"))
    names = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    names += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    return {n for n in names if n and n.startswith("bdt_")}


class Modules(unittest.TestCase):
    def test_every_part_has_the_three_connections(self):
        self.assertEqual([m.__name__ for m in train_bdt.MODULES], list(PARTS))
        for module in train_bdt.MODULES:
            self.assertIsInstance(module.DEFAULTS, dict)
            self.assertTrue(callable(module.check_config) and callable(module.needed_columns))

    def test_imports_have_no_cycle_and_start_at_the_inputs(self):
        graph = {name: imported_parts(name) for name in PARTS}
        self.assertEqual(graph["bdt_inputs"], set())
        while graph:
            free = [name for name, needs in graph.items() if not needs & set(graph)]
            self.assertTrue(free, f"import cycle in {graph}")
            for name in free:
                del graph[name]

    def test_no_pickle_in_the_parts(self):
        """The rule of test_train_bdt.py for the script, now that the code lies in other files."""
        for name in PARTS:
            text = (ML / "assets" / f"{name}.py").read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"import pickle|joblib|pickle\.(load|dump)", text), name)


class Configuration(unittest.TestCase):
    def load(self, extra, *modules):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "bdt.json")
            path.write_text(json.dumps({**CONFIG, **extra}), encoding="utf-8")
            return bdt_inputs.load_config(path, (*train_bdt.MODULES, *modules))

    def part(self, **fields):
        return types.SimpleNamespace(**{"__name__": "part", "DEFAULTS": {}, "check_config": lambda cfg: None,
                                        "needed_columns": lambda cfg: [], **fields})

    def test_a_default_of_a_module_is_filled_in_and_reported(self):
        part = self.part(DEFAULTS={"new_option": [1]})
        cfg, used = self.load({}, part)
        self.assertEqual((cfg["new_option"], "new_option" in used), ([1], True))
        cfg["new_option"].append(2)
        self.assertEqual(part.DEFAULTS, {"new_option": [1]})
        cfg, used = self.load({"new_option": 5}, part)
        self.assertEqual((cfg["new_option"], "new_option" in used), (5, False))

    def test_a_check_of_a_module_sees_the_whole_configuration(self):
        def check(cfg):
            if cfg["folds"] == 2:
                raise bdt_inputs.InputError("not with two folds")
        with self.assertRaisesRegex(bdt_inputs.InputError, "not with two folds"):
            self.load({}, self.part(check_config=check))

    def test_two_modules_cannot_own_one_key(self):
        with self.assertRaisesRegex(RuntimeError, "seed"):
            self.load({}, self.part(DEFAULTS={"seed": 3}))


class Records(unittest.TestCase):
    def test_an_added_field_never_replaces_one(self):
        self.assertEqual(bdt_records.with_additions({"a": 1}, {"b": 2}), {"a": 1, "b": 2})
        with self.assertRaisesRegex(RuntimeError, "'a'"):
            bdt_records.with_additions({"a": 1}, {"a": 1})

    def test_every_policy_has_every_entry(self):
        fields = {frozenset(policy) for policy in bdt_weights.POLICIES.values()}
        self.assertEqual(len(fields), 1)
        names = list(bdt_weights.POLICIES)
        self.assertEqual(re.split(r", | or ", bdt_weights.policy_names()), names)
        self.assertTrue(bdt_weights.policy_names().endswith(f" or {names[-1]}"))


@unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
class Events(unittest.TestCase):
    def setUp(self):
        import numpy as np
        self.np = np

    def test_columns_for_a_module(self):
        state = {"np": self.np, "n": 2, "columns": {"pt": ["1.5", "nan"], "period": ["007", "8"], "one": 3, "short": [1]}}
        self.assertEqual(bdt_inputs.stored_column(state, "period"), ["007", "8"])
        self.assertEqual(bdt_inputs.numeric_column(state, "pt")[0], 1.5)
        self.assertTrue(self.np.isnan(bdt_inputs.numeric_column(state, "pt")[1]))
        for name in ("one", "short"):
            with self.assertRaisesRegex(bdt_inputs.InputError, name):
                bdt_inputs.stored_column(state, name)
        state["columns"]["period"] = ["P1", "P2"]
        with self.assertRaisesRegex(bdt_inputs.InputError, "period"):
            bdt_inputs.numeric_column(state, "period")

    def test_the_parts_of_a_fold(self):
        """Rows 0 to 5, folds 0 0 1 1 2 2, validation rows 1, 3, 5, and row 0 and 3 left out of training."""
        fold = self.np.array([0, 0, 1, 1, 2, 2])
        chosen = self.np.array([0, 1, 0, 1, 0, 1], bool)
        state = {"fold": fold, "validation_rows": [(fold != k) & chosen for k in range(3)],
                 "used_in_training": self.np.array([0, 1, 1, 0, 1, 1], bool)}
        rows = {name: mask.nonzero()[0].tolist() for name, mask in bdt_folds.fold_parts(state, 0).items()}
        self.assertEqual(rows, {"train": [2, 4], "early_stopping": [5], "validation": [3, 5], "test": [0, 1]})
        rows = {name: mask.nonzero()[0].tolist() for name, mask in bdt_folds.fold_parts(state, 1).items()}
        self.assertEqual(rows, {"train": [4], "early_stopping": [1, 5], "validation": [1, 5], "test": [2, 3]})

    def test_keys_that_are_no_numbers_or_text(self):
        """Booleans, lists and objects are text keys, as before the split; fold_rules alone refuses them."""
        for values, keys in (([True, False], ["True", "False"]), ([[1], {"a": 1}], ["[1]", "{'a': 1}"])):
            self.assertEqual(bdt_folds.key_column(values), (keys, "text"))
        self.assertEqual(bdt_folds.key_column(self.np.array([True, False])), (["True", "False"], "text"))

    def test_a_missing_scipy_is_a_missing_dependency(self):
        """The resampling and the domain model of later features need SciPy."""
        with unittest.mock.patch.dict(sys.modules, {"scipy": None}), self.assertRaises(bdt_inputs.Stop) as caught:
            bdt_inputs.need("scipy")
        self.assertEqual(caught.exception.status, "missing-dependency")
        self.assertIn("pip install 'scipy", caught.exception.fields["install"])


if __name__ == "__main__":
    unittest.main()

"""survival_feeddown.py with cross sections given as tables in energy, momentum or rigidity (--points). Oracles: P =
exp(-x N_A sigma / A) by hand at the nodes and between them; a constant table equals the number; the derivative equals a
finite difference; feed-down summed by hand. Inputs without tables give what the version before the tables gave
(survival_feeddown_before_tables.json). All inputs are SYNTHETIC."""
import contextlib
import copy
import importlib.util
import io
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.skills.hep_detector import test_survival_feeddown as base

spec = importlib.util.spec_from_file_location("survival_feeddown", base.SCRIPT)
survival = importlib.util.module_from_spec(spec)
spec.loader.exec_module(survival)
BEFORE = Path(__file__).with_name("survival_feeddown_before_tables.json")
AXIS = {"variable": "kinetic_energy", "unit": "GeV", "basis": "per_nucleon"}
LAYERS = {"layers": [{"name": "top", "grammage_g_cm2": 10.0, "composition": [{"target": "C", "A": 12.0, "mass_fraction": 1.0}]},
                     {"name": "plate", "grammage_g_cm2": 2.0, "composition": [{"target": "Al", "A": 27.0, "mass_fraction": 1.0}]}]}
XS = {"source": "SYNTHETIC: invented", "unit": "mb", "axis": AXIS, "interpolation": "linear",
      "inelastic": {"antiproton": {"C": {"x": [1.0, 2.0, 10.0], "sigma": [500.0, 400.0, 300.0]}, "Al": 600.0},
                    "O": {"C": {"x": [0.5, 20.0], "sigma": [900.0, 800.0]}, "Al": {"x": [0.5, 20.0], "sigma": [1300.0, 1200.0]}},
                    "N": {"C": 850.0, "Al": 1200.0}}}
SPECIES = {"species": [{"name": "antiproton"}, {"name": "O"}, {"name": "N"}]}
POINTS = {"axis": AXIS, "x": [1.0, 1.5, 2.0, 10.0]}


def survive(sigma_c, sigma_al, scale=1.0):
    return math.exp(-scale * base.NA * base.MB * (10.0 * sigma_c / 12.0 + 2.0 * sigma_al / 27.0))


def edited(doc, **changes):
    doc = copy.deepcopy(doc)
    for path, value in changes.items():
        *way, last = path.split("__")
        place = doc
        for key in way:
            place = place[key]
        if value is None:
            del place[last]
        else:
            place[last] = value
    return doc


class EnergyTables(unittest.TestCase):
    def run_tool(self, xs=XS, points=POINTS, species=SPECIES, layers=LAYERS, *extra):
        with tempfile.TemporaryDirectory() as d:
            args = ["compute"]
            for name, doc in (("layers", layers), ("species", species), ("xs", xs), ("points", points)):
                if doc is not None:
                    path = Path(d) / f"{name}.json"
                    path.write_text(json.dumps(doc), encoding="utf-8")
                    args += [f"--{name}", str(path)]
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                code = survival.main([*args, *extra])
        return code, json.loads(text.getvalue())

    def points_of(self, *args, **kw):
        code, out = self.run_tool(*args, **kw)
        self.assertEqual(code, 0, out)
        return out["points"], out

    def rejected(self, text, *args, **kw):
        code, out = self.run_tool(*args, **kw)
        self.assertEqual((code, out["status"]), (2, "rejected"), text)
        self.assertIn(text, out["error"])

    def check_by_hand(self):
        points, out = self.points_of(XS, POINTS, SPECIES, LAYERS, "--scale-nuisance", "0.1")
        rows = {r["species"]: r for r in points["species"]}
        for i, sigma in enumerate((500.0, 450.0, 400.0, 300.0)):
            p = survive(sigma, 600.0)
            self.assertAlmostEqual(rows["antiproton"]["survival_probability"][i], p, places=12)
            self.assertAlmostEqual(rows["antiproton"]["correction_factor"][i], 1 / p, places=12)
            step = 1e-5
            finite = (survive(sigma, 600.0, 1 + step) - survive(sigma, 600.0, 1 - step)) / 2 / step
            self.assertAlmostEqual(rows["antiproton"]["dP_dscale"][i], finite, places=9)
            self.assertAlmostEqual(rows["antiproton"]["scale_variation"]["up"][i], survive(sigma, 600.0, 1.1), places=12)
            self.assertAlmostEqual(rows["antiproton"]["scale_variation"]["down"][i], survive(sigma, 600.0, 0.9), places=12)
        for i, x in enumerate(POINTS["x"]):
            self.assertAlmostEqual(rows["O"]["survival_probability"][i], survive(900 - 100 * (x - 0.5) / 19.5, 1300 - 100 * (x - 0.5) / 19.5), places=12)
            self.assertAlmostEqual(rows["N"]["survival_probability"][i], survive(850.0, 1200.0), places=12)
        self.assertEqual([r["from_table"] for r in points["species"]], [True, True, False])
        self.assertEqual([r["species"] for r in out["species"]], ["N"])  # the one that no table enters
        self.assertEqual({s["step_id"] for s in out["recipe_steps"]}, {"survival-antiproton", "survival-o", "survival-n"})

    def test_by_hand(self):
        self.check_by_hand()
        original = survival.interpolate
        with mock.patch.object(survival, "interpolate", lambda x, sigma, at, log, where: original(x, sigma, x[0], log, where)):
            with self.assertRaises(AssertionError):  # the first node at every point
                self.check_by_hand()

    def test_log_log(self):
        points, _ = self.points_of(edited(XS, interpolation="log-log"))
        for i, sigma in enumerate((500.0, 500.0 * (400 / 500) ** (math.log(1.5) / math.log(2)), 400.0, 300.0)):
            self.assertAlmostEqual(points["species"][0]["survival_probability"][i], survive(sigma, 600.0), places=12)

    def test_constant_table_equals_the_number(self):
        for way in ("linear", "log-log"):
            table = {"x": [0.3, 1.7, 40.0], "sigma": [456.7, 456.7, 456.7]}
            points, _ = self.points_of(edited(XS, interpolation=way, inelastic__antiproton__C=table), {"axis": AXIS, "x": [0.3, 0.77, 1.7, 33.3, 40.0]},
                                       {"species": [{"name": "antiproton"}]})
            number = self.run_tool(edited(XS, inelastic__antiproton__C=456.7), None, {"species": [{"name": "antiproton"}]})[1]["species"][0]
            for key in ("survival_probability", "correction_factor", "dP_dscale"):
                for value in points["species"][0][key]:
                    self.assertLessEqual(abs(value / number[key] - 1), 1e-12)

    def test_feed_down_by_hand(self):
        xs = {**XS, "fragmentation_fraction": {"O": {"N": 0.1}, "N": {"O": 0.0}}}
        arriving = [1000.0, 500.0, 200.0, 10.0]
        points, out = self.points_of(xs, {**POINTS, "arriving": {"O": arriving}})
        feed = points["feeddown"][0]
        self.assertEqual((feed["from"], feed["to"], feed["fraction"]), ("O", "N", 0.1))
        for i, x in enumerate(POINTS["x"]):
            p = survive(900 - 100 * (x - 0.5) / 19.5, 1300 - 100 * (x - 0.5) / 19.5)
            self.assertAlmostEqual(feed["events"][i], arriving[i] * (1 - p) * 0.1, places=9)
            self.assertAlmostEqual(feed["dN_dscale"][i], -arriving[i] * 0.1 * p * math.log(p), places=9)
        self.assertEqual(points["feeddown"][1]["events"], [None] * 4)
        self.assertTrue(any("no 'arriving' count for N" in w for w in out["warnings"]))
        self.assertIn("feeddown-o-to-n", [s["step_id"] for s in out["recipe_steps"]])
        for axis in ({"variable": "rigidity", "unit": "GV", "basis": "total"}, {**AXIS, "basis": "total"}):
            self.rejected("feed-down per point needs kinetic energy or momentum per nucleon", {**xs, "axis": axis}, {**POINTS, "axis": axis})
        momentum = {"variable": "momentum", "unit": "GeV/c", "basis": "per_nucleon"}
        self.points_of({**xs, "axis": momentum}, {**POINTS, "axis": momentum})
        self.rejected("give 'arriving' per point", xs, POINTS, {"species": [{"name": "O", "arriving": 5}, {"name": "N"}]})
        # both species of the feed-down with plain numbers, a third one with a table: the count given once is used and not missed
        plain = {**edited(XS, fragmentation_fraction={"O": {"N": 0.1}}), "inelastic": {**XS["inelastic"], "O": {"C": 1000, "Al": 1400}, "N": {"C": 900, "Al": 1300}}}
        third = {"species": [{"name": "O", "arriving": 5}, {"name": "N"}, {"name": "antiproton"}]}
        points, out = self.points_of(plain, POINTS, third)
        self.assertGreater(out["feeddown"][0]["events"], 0)
        self.assertEqual(points["feeddown"][0]["events"], [None] * 4)
        self.assertFalse(any("count for O" in w for w in out["warnings"]))

    def test_nothing_outside_a_table(self):
        inside = {"axis": AXIS, "x": [1.0, 10.0]}
        self.points_of(XS, inside)
        for x in (1.0 - 1e-9, 10.0 + 1e-9):
            self.rejected("outside the table", XS, {"axis": AXIS, "x": [2.0, x]})
        unused = edited(XS, inelastic__antiproton__Si={"x": [3.0, 4.0], "sigma": [1.0, 1.0]})  # a target in no layer
        self.points_of(unused, inside)

    def test_guards(self):
        table = "inelastic__antiproton__C__"
        for text, xs in (("must increase", edited(XS, **{table + "x": [2.0, 1.0, 10.0]})), ("must increase", edited(XS, **{table + "x": [1.0, 1.0, 10.0]})),
                         ("same length", edited(XS, **{table + "x": [1.0, 10.0]})), ("same length", edited(XS, **{table + "x": [1.0], table + "sigma": [1.0]})),
                         ("an axis with variable, unit and basis", edited(XS, axis=None)), ("an axis with", edited(XS, axis__basis=None)),
                         ("an axis with", edited(XS, axis__unit=None)), ("unit of kinetic_energy", edited(XS, axis__unit="GV")),
                         ("variable must be", edited(XS, axis__variable="speed")), ("basis must be", edited(XS, axis__basis="per_charge")),
                         ("xs.interpolation", edited(XS, interpolation=None)), ("xs.interpolation", edited(XS, interpolation="spline")),
                         ("sigma > 0", edited(XS, interpolation="log-log", **{table + "sigma": [1.0, 0.0, 1.0]})),
                         ("must be >= 0", edited(XS, **{table + "sigma": [1.0, -1.0, 1.0]})), ("x > 0", edited(XS, interpolation="log-log", **{table + "x": [0.0, 1.0, 10.0]})),
                         ("not a finite number", edited(XS, **{table + "sigma": [1.0, None, 1.0]})), ("a table has x, sigma", edited(XS, **{table + "error": [1.0]})),
                         ("nothing is converted", edited(XS, inelastic__O__C__axis={**AXIS, "basis": "total"})),
                         ("nothing is converted", edited(XS, inelastic__O__C__axis={"variable": "momentum", "unit": "GeV/c", "basis": "per_nucleon"}))):
            with self.subTest(text=text):
                self.rejected(text, xs)
        for text, points in (("--points", None), ("nothing is converted", {**POINTS, "axis": {**AXIS, "unit": "MeV"}}), ("an axis with", {"x": [1.0]}),
                             ("non-empty list", {**POINTS, "x": []}), ("unknown entries", {**POINTS, "arrive": {}}), ("one count per point", {**POINTS, "arriving": {"O": [1.0]}}),
                             ("for species of --species", {**POINTS, "arriving": {"Fe": [1.0] * 4}}),
                             ("total for rigidity", {**POINTS, "axis": {"variable": "rigidity", "unit": "GV", "basis": "per_nucleon"}})):
            with self.subTest(text=text):
                self.rejected(text, XS, points)
        self.rejected("layers must be", XS, POINTS, SPECIES, {"layers": [3]})
        self.rejected("species must be", XS, POINTS, {"species": ["O"]})
        self.rejected("no inelastic cross sections for species 'Fe'", XS, POINTS, {"species": [{"name": "Fe"}]})
        self.rejected("no inelastic cross section for O on 'C'", edited(XS, inelastic__O__C=None))

    def test_heavy_species_with_one_number_and_light_one_with_a_table(self):
        xs = edited(XS, inelastic__O={"C": 900.0, "Al": 1300.0}, inelastic__N__C={"x": [0.5, 20.0], "sigma": [850.0, 800.0]},
                    fragmentation_fraction={"O": {"N": 0.1}})
        self.rejected("give 'arriving' per point", xs, POINTS, {"species": [{"name": "O", "arriving": 100}, {"name": "N"}]})

    def test_any_malformed_input_ends_in_json(self):
        junk = (None, True, "a", [], {}, ["x"], {"p": None}, -1, 0, 10 ** 400, float("nan"), [[1]])
        docs = {"xs": edited(XS, fragmentation_fraction={"O": {"N": 0.1}}), "points": {**POINTS, "arriving": {"O": [1.0] * 4}}, "species": SPECIES, "layers": LAYERS}
        constant = {"xs": {"source": "SYNTHETIC", "unit": "mb", "inelastic": {"O": {"C": 900.0, "Al": 1300.0}, "N": {"C": 850.0, "Al": 1200.0}},
                           "fragmentation_fraction": {"O": {"N": 0.1}}}, "points": None, "species": {"species": [{"name": "O", "arriving": 5}, {"name": "N"}]}, "layers": LAYERS}

        def places(doc, path=()):
            items = doc.items() if isinstance(doc, dict) else list(enumerate(doc))[:1] if isinstance(doc, list) else ()
            return ([path] if path else []) + [q for key, value in items for q in places(value, (*path, key))]
        for docs, name in [(d, name) for d in (docs, constant) for name in d]:
            doc = docs[name]
            for path in places(doc):
                for value in junk:
                    changed = copy.deepcopy(doc)
                    here = changed
                    for key in path[:-1]:
                        here = here[key]
                    here[path[-1]] = value
                    code, out = self.run_tool(**{**docs, name: changed})
                    self.assertIn((code, out["status"]), ((0, "ok"), (2, "rejected")), (name, path, value))

    def test_axis_of_the_tables_instead_of_the_file(self):
        xs = edited(XS, axis=None, inelastic__antiproton__C__axis=AXIS, inelastic__O__C__axis=AXIS, inelastic__O__Al__axis=AXIS)
        self.assertEqual(self.points_of(xs)[0], {**self.points_of()[0]})

    def test_inputs_without_tables_are_unchanged(self):
        """exact text, or equal to 13 digits where the mathematical library of another system rounds differently"""
        def rounded(x):
            if isinstance(x, float):
                return float(f"{x:.13g}")
            if isinstance(x, dict):
                return {k: rounded(v) for k, v in x.items()}
            return [rounded(v) for v in x] if isinstance(x, list) else x
        cases = json.loads(BEFORE.read_text(encoding="utf-8"))["cases"]
        self.assertGreaterEqual(len(cases), 8)
        for case in cases:
            with self.subTest(case=case["name"]), tempfile.TemporaryDirectory() as d:
                args = ["compute"]
                for name in ("layers", "species", "xs"):
                    (Path(d) / f"{name}.json").write_text(json.dumps(case[name]), encoding="utf-8")
                    args += [f"--{name}", str(Path(d) / f"{name}.json")]
                text = io.StringIO()
                with contextlib.redirect_stdout(text):
                    code = survival.main([*args, *case["options"]])
                self.assertEqual(code, case["exit_code"])
                # the output holds the path as JSON writes it: other than ASCII characters escaped
                found, expected = text.getvalue().replace(json.dumps(d)[1:-1], "DIR"), case["output"]
                if found != expected:
                    self.assertEqual(json.dumps(rounded(json.loads(found))), json.dumps(rounded(json.loads(expected))))


if __name__ == "__main__":
    unittest.main()

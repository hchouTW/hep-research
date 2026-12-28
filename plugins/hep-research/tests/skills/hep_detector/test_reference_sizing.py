"""reference_sizing.py, fast tier (gate C6 of docs/dev/trigger-selection/registrations.md: the exact comparisons; its toys are in
test_reference_sizing_gate.py). Oracles: evidence/sizing_formula_reference.py, which the tool never imports; direct enumeration of integers;
the rules TD2 and TD8 of the trigger-design contract on a whole design. All inputs are SYNTHETIC."""
import contextlib
import copy
import io
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from contracts.validate import validate_artifact
from tests.skills.hep_detector.test_reference_sizing_gate import PLUGIN, SCRIPT, load_evidence, load_script

sizing = load_script()
reference = load_evidence("sizing_formula_reference")
FIXTURE = PLUGIN / "contracts" / "fixtures" / "artifacts" / "valid" / "trigger_design.json"


def document(bins, searched=None, target=None):
    """The input of the tool for bins of the reference; `searched` is the index of the column to search."""
    first = bins[0]
    estimate = "fitted" if first["fitted"] else "sideband" if first["ratio"] else "known"
    background = {"estimate": estimate, **({"sideband_width_ratio": first["ratio"]} if first["ratio"] else {})}
    names = [f"column_{i}" for i in range(len(first["columns"]))]
    return {"width": "standard-deviation", "weight_inflation": first["kish"], "background": background,
            "columns": [{"column": n, "prescale": "search" if i == searched else c["prescale"]} for i, (n, c) in enumerate(zip(names, first["columns"]))],
            "bins": [{"bin": f"bin_{j}", "efficiency": b["eps"], "target_sigma": target or b["target"],
                      **({"fitted_background_variance": b["fitted"]} if b["fitted"] else {}),
                      "columns": [{"column": n, "signal_probes": c["signal"], "background_pass": c["pass"], "background_fail": c["fail"]} for n, c in zip(names, b["columns"])]}
                     for j, b in enumerate(bins)]}


def run_cli(doc, raw=None, folder=None):
    """(exit code, report)."""
    with tempfile.TemporaryDirectory() as fresh:
        path = Path(folder or fresh) / "sizing.json"
        path.write_text(json.dumps(doc) if raw is None else raw)
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(io.StringIO()):
            code = sizing.main(["--input", str(path), "--status", "synthetic"])
        return code, json.loads(stream.getvalue())


def rejected_points(module):
    """Letters of the registered points at which the predicted sigma differs from the closed form by more than 1e-12."""
    out = []
    for name, b in reference.POINTS.items():
        got = module.reference_sizing(document([b], target=1.0))["bins"][0]["predicted_sigma"]
        if not math.isclose(got, reference.sigma(b), rel_tol=reference.FORMULA_TOLERANCE, abs_tol=0):
            out.append(name[0])
    return out


def rejected_cases(module):
    """Letters of the registered integer cases that a module does not return exactly."""
    out = []
    for name, (bins, searched) in reference.EDGES.items():
        report = module.reference_sizing(document(bins, searched))
        d = reference.largest_prescale(bins, searched)
        if report["largest_prescale"] != d or (report["status"] == "ok") != (d is not None):
            out.append(name[0])
    return out


REGISTERED_PRESCALES = {"h": 177, "i": 19, "j": 20, "k": 47, "l": 57, "m": 25, "n": 33, "o": None, "p": 133333}
REGISTERED_SIGMA = {"a": 0.0057008771, "b": 0.0056920998, "c": 0.0071519228, "d": 0.0040373258, "e": 0.0078453808, "f": 0.0065, "g": 0.0069868681}
REGISTERED_FRACTIONS = {"h": 0.00562500, "i": 0.05115, "j": 0.04831, "l": 0.0174814815}

# defect -> (text of the tool, planted text)
SUM = "(math.fsum(count * share for count, share in zip(row[key], shares, strict=True)) for key in COUNTS)"
PASS_AND_FAIL = "((1.0 - eff) ** 2 * passing + eff ** 2 * failing)"
VALUE = 'value = plan["weight_inflation"] * (eff * (1.0 - eff) / signal + background / signal ** 2)'
FITTED = 'value + row["fitted_variance"] / shares[0]'
FACTOR = '= plan["background_factor"] * ('
RATIO = 'plan["sideband_width_ratio"]'
PLANTED_FORMULAS = {
    "pass background dropped": (PASS_AND_FAIL, "(eff ** 2 * failing)"),
    "fail background dropped": (PASS_AND_FAIL, "((1.0 - eff) ** 2 * passing)"),
    "eps and 1 - eps exchanged in the background term": (PASS_AND_FAIL, "(eff ** 2 * passing + (1.0 - eff) ** 2 * failing)"),
    "(S + B)/S": (VALUE, 'value = plan["weight_inflation"] * eff * (1.0 - eff) / signal * (signal + passing + failing) / signal'),
    "sideband factor left out": (FACTOR, "= 1.0 * ("),
    "sideband factor 1 + r": (FACTOR, f"= (1.0 + ({RATIO} or 0.0)) * ("),
    "sideband ratio fixed at 2": (FACTOR, f"= (1.5 if {RATIO} else 1.0) * ("),
    "Kish factor left out": (VALUE, VALUE.replace('plan["weight_inflation"]', "1.0")),
    "Kish factor inverted, N_eff/N": (VALUE, VALUE.replace('plan["weight_inflation"]', '1.0 / plan["weight_inflation"]')),
    "Kish factor on the signal term only": (VALUE, 'value = plan["weight_inflation"] * eff * (1.0 - eff) / signal + background / signal ** 2'),
    "Kish factor on sigma instead of the variance": (VALUE, VALUE.replace('plan["weight_inflation"]', 'plan["weight_inflation"] ** 2')),
    "fitted variance left out": (FITTED, "value"),
    "fitted variance not scaled with the prescale": (FITTED, 'value + row["fitted_variance"]'),
    "fitted term added to sigma": (FITTED, '(math.sqrt(value) + math.sqrt(row["fitted_variance"] / shares[0])) ** 2'),
    "fitted variance multiplied by the Kish factor": (FITTED, 'value + plan["weight_inflation"] * row["fitted_variance"] / shares[0]'),
    "background fluctuation left out with a fit": (FACTOR, '= (0.0 if row["fitted_variance"] else plan["background_factor"]) * ('),
    "prescales ignored": ("signal, passing, failing =", "shares = [1.0] * len(shares)\n    signal, passing, failing ="),
    "background not prescaled": (SUM, '(math.fsum(count * (share if key == "signal" else 1.0) for count, share in zip(row[key], shares, strict=True)) for key in COUNTS)'),
    "mean prescale for all columns": ("signal, passing, failing =", "shares = [len(shares) / sum(1.0 / s for s in shares)] * len(shares)\n    signal, passing, failing ="),
    "first column only": (SUM, "(row[key][0] * shares[0] for key in COUNTS)")}


class ClosedFormTests(unittest.TestCase):
    def test_predicted_sigma_at_the_registered_points(self):
        self.assertEqual(rejected_points(sizing), [])
        for name, b in reference.POINTS.items():
            self.assertAlmostEqual(sizing.reference_sizing(document([b], target=1.0))["bins"][0]["predicted_sigma"], REGISTERED_SIGMA[name[0]], 10)

    def test_every_planted_formula_is_rejected_where_registered(self):
        self.assertEqual(set(PLANTED_FORMULAS), set(reference.wrong_formulas()))
        table = reference.compare_formulas()
        for name, (right, wrong) in PLANTED_FORMULAS.items():
            with self.subTest(fault=name):
                self.assertEqual(rejected_points(load_script((right, wrong))), table[name]["rejected_at"])

    def test_inflation_of_the_background_checks(self):
        for ratio, inflation in ((None, 10.9), (2.0, 15.85)):
            b = reference.make_bin(0.99, [reference.column(10_000, 0, 1_000)], ratio=ratio)
            got = sizing.reference_sizing(document([b], target=1.0))["bins"][0]["predicted_sigma"]
            self.assertAlmostEqual(got ** 2 / (0.99 * 0.01 / 10_000), inflation, 9)


class IntegerPrescaleTests(unittest.TestCase):
    def test_registered_cases(self):
        self.assertEqual(rejected_cases(sizing), [])
        for name, (bins, searched) in reference.EDGES.items():
            report = sizing.reference_sizing(document(bins, searched))
            self.assertEqual(report["largest_prescale"], REGISTERED_PRESCALES[name[0]])
            if report["status"] == "ok":
                self.assertTrue(all(b["meets_target"] and b["predicted_sigma"] <= b["target"] * (1 + 1e-12) for b in report["bins"]))
                self.assertGreater(max(b["width_over_target_at_next_prescale"] for b in report["bins"]), 1 + 1e-12)
            else:
                self.assertIsNone(report["trigger_design_sizing"])
                self.assertIn("no prescale is allowed", report["reason"])

    def test_every_wrong_choice_of_the_integer_is_rejected_where_registered(self):
        table = reference.compare_edges()
        for name, rule in reference.wrong_prescales().items():
            real = {n: rule(*case) for n, case in reference.EDGES.items()}
            expected = [n[0] for n, row in table.items() if name in row["wrong_choices_rejected"]]
            caught = []
            for case, (bins, searched) in reference.EDGES.items():
                with mock.patch.object(sizing, "largest_prescale", lambda plan, value=real[case]: value):
                    report = sizing.reference_sizing(document(bins, searched))
                if report["largest_prescale"] != reference.largest_prescale(bins, searched):
                    caught.append(case[0])
            with self.subTest(fault=name):
                self.assertEqual(caught, expected)
                self.assertTrue(caught)

    def test_planted_margins_are_rejected(self):
        for margin, expected in (("0.0", ["n"]), ("1e-3", ["h", "p"])):
            self.assertEqual(rejected_cases(load_script(("EDGE_MARGIN = 1e-12 ", f"EDGE_MARGIN = {margin} "))), expected)

    def test_smallest_fraction(self):
        for name, (bins, _) in reference.EDGES.items():
            if len(bins[0]["columns"]) > 1:
                continue
            doc = document(bins)
            doc["columns"][0] = {"column": "column_0", "unreduced_fraction": "search"}
            report, exact = sizing.reference_sizing(doc), reference.smallest_fraction(bins)
            self.assertTrue(math.isclose(report["smallest_unreduced_fraction"], exact, rel_tol=1e-12), name)
            self.assertEqual(report["ok"] if "ok" in report else report["status"] == "ok", exact <= 1)
            if name[0] in REGISTERED_FRACTIONS:
                self.assertAlmostEqual(report["smallest_unreduced_fraction"], REGISTERED_FRACTIONS[name[0]], 10)

    def test_random_cases_against_a_scan_of_all_integers(self):
        generator, found = np.random.default_rng(8), 0
        for _ in range(150):
            columns = [reference.column(*map(float, generator.uniform((100, 0, 0), (4000, 6000, 6000))), int(generator.integers(1, 5))) for _ in range(2)]
            bins = [reference.make_bin(float(generator.uniform(0.3, 0.97)), columns, target=float(generator.uniform(0.01, 0.05)))]
            allowed = [d for d in range(1, 3000) if reference.sigma(reference.with_prescale(bins[0], d, 1)) <= bins[0]["target"] * (1 + 1e-12)]
            report = sizing.reference_sizing(document(bins, 1))
            if 2999 in allowed:  # the first column is enough
                self.assertIsNone(report["largest_prescale"])
                self.assertIn("alone", report["reason"])
            elif 1 in allowed:
                found += 1
                self.assertEqual(report["largest_prescale"], max(allowed))
            else:
                self.assertIsNone(report["largest_prescale"])
        self.assertGreater(found, 10)

    def test_a_bin_that_a_background_rich_column_spoils(self):
        """Bin 0 needs the searched column; bin 1 is met without it and fails between two prescales."""
        clean = reference.make_bin(0.5, [reference.column(1, 0, 0), reference.column(100_000, 0, 0)], target=0.01)
        dirty = reference.make_bin(0.9, [reference.column(1_000, 0, 0), reference.column(100_000, 0, 1_000_000)], target=0.0097)

        def allowed(bins):
            return [d for d in range(1, 200_000 if len(bins) == 1 else 200)
                    if all(reference.sigma(reference.with_prescale(b, d, 1)) <= b["target"] * (1 + 1e-12) for b in bins)]
        alone = allowed([dirty])
        self.assertGreater(len(alone), max(d for d in alone if d < 200))  # allowed again at large prescales
        both = allowed([clean, dirty])
        self.assertTrue(1 in both and max(both) < max(allowed([clean])))
        self.assertEqual(sizing.reference_sizing(document([clean, dirty], 1))["largest_prescale"], max(both))

    def test_a_target_that_any_prescale_meets_is_refused(self):
        doc = document([reference.make_bin(0.5, [reference.column(1e90, 0, 0)], target=0.01)], 0)
        self.assertEqual(run_cli(doc)[0], 1)


class WidthDefinitionTests(unittest.TestCase):
    def test_clopper_pearson_prediction_at_integer_counts(self):
        from core.stats.tail_estimation import clopper_pearson
        for eff, probes, level in ((0.9, 100, 0.6827), (0.5, 40, 0.95), (0.99, 1000, 0.6827)):
            low, high = clopper_pearson(round(eff * probes), probes, level)
            self.assertAlmostEqual(sizing.half_width(eff, probes, level), (high - low) / 2, 9)

    def test_search_with_the_half_width_as_target(self):
        doc = document([reference.make_bin(0.99, [reference.column(200_000, 0, 0)], target=0.004)], 0)
        doc.update(width="clopper-pearson-half-width", confidence_level=0.6827)
        report = sizing.reference_sizing(doc)
        d = report["largest_prescale"]
        self.assertLessEqual(sizing.half_width(0.99, 200_000 / d, 0.6827), 0.004)
        self.assertGreater(sizing.half_width(0.99, 200_000 / (d + 1), 0.6827), 0.004)
        self.assertTrue(math.isclose(sizing.half_width(0.99, 200_000 * report["smallest_unreduced_fraction"], 0.6827), 0.004, rel_tol=1e-9))
        self.assertTrue(any("no acceptance test is registered" in w for w in report["warnings"]))
        self.assertIsNotNone(report["trigger_design_sizing"])
        doc["confidence_level"] = 0.95
        report = sizing.reference_sizing(doc)
        self.assertEqual(report["status"], "ok")
        self.assertIsNone(report["trigger_design_sizing"])

    def test_half_width_with_weights_background_and_several_bins(self):
        """n effective probes from the closed form; the strictest bin decides."""
        bins = [reference.make_bin(e, [reference.column(200_000, 5_000, b)], target=t, kish=1.5, ratio=2.0) for e, b, t in ((0.9, 4_000, 0.01), (0.6, 9_000, 0.02))]
        doc = {**document(bins, 0), "width": "clopper-pearson-half-width", "confidence_level": 0.6827}
        report = sizing.reference_sizing(doc)
        d, shares = report["largest_prescale"], []
        for b, row in zip(bins, report["bins"]):
            sigma = reference.sigma(reference.with_prescale(b, d))
            self.assertAlmostEqual(row["predicted_width"], sizing.half_width(b["eps"], b["eps"] * (1 - b["eps"]) / sigma ** 2, 0.6827), 12)
            share = report["smallest_unreduced_fraction"]
            sigma = reference.sigma(reference.with_prescale(b, 1 / share))
            shares.append(sizing.half_width(b["eps"], b["eps"] * (1 - b["eps"]) / sigma ** 2, 0.6827) / b["target"])
        self.assertAlmostEqual(max(shares), 1.0, 9)
        self.assertLess(min(shares), 0.99)

    def test_a_half_width_that_any_sample_meets_is_refused_with_a_reason(self):
        doc = document([reference.make_bin(0.99, [reference.column(50_000, 0, 0)], target=0.6)], 0)
        doc.update(width="clopper-pearson-half-width", confidence_level=0.6827)
        code, report = run_cli(doc)
        self.assertEqual((code, report["status"]), (1, "refused"))
        self.assertIn("never above 0.5", report["error"])
        doc["bins"][0]["target_sigma"] = 0.4999
        self.assertIn(run_cli(doc)[1]["status"], ("ok", "refused"))

    def test_required_reference_events_meet_the_target_exactly(self):
        for name, (bins, searched) in reference.EDGES.items():
            if len(bins[0]["columns"]) > 1:
                continue
            for b, row in zip(bins, sizing.reference_sizing(document(bins, searched))["bins"]):
                self.assertTrue(math.isclose(reference.sigma(reference.with_prescale(b, b["columns"][0]["signal"] / row["required_reference_events"])), b["target"], rel_tol=1e-9), name)

    def test_too_few_probes_for_the_first_order_formula_are_flagged(self):
        for target, flagged in ((0.2, True), (0.05, True), (0.007, True), (0.003, False)):  # 0.007: about 200 kept probes, 2 failing
            report = sizing.reference_sizing(document([reference.make_bin(0.99, [reference.column(50_000, 0, 0)], target=target)], 0))
            self.assertEqual(any("first-order" in w for w in report["warnings"]), flagged, target)

    def test_a_large_subtracted_background_is_flagged(self):
        """Toys (20000 each, seed 26122681) show a width more than 5 % above the prediction in every flagged case, and none in the others."""
        design = load_evidence("sizing_gate_design")
        for number, (eff, signal, passing, failing, ratio, flagged) in enumerate(((0.9, 1000, 0, 20_000, None, True), (0.9, 1000, 0, 20_000, 2.0, True), (0.9, 2000, 0, 40_000, 2.0, True),
                                                                                 (0.9, 1000, 500, 500, None, False), (0.9, 3000, 0, 40_000, 2.0, False), (0.3, 2000, 15_000, 0, None, False))):
            b = reference.make_bin(eff, [reference.column(10 * signal, 10 * passing, 10 * failing, 10)], target=1.0, ratio=ratio)
            report = sizing.reference_sizing(document([b]))
            row = report["bins"][0]
            self.assertEqual((report["status"], row["predicted_sigma"]), ("ok", math.sqrt(sizing.variance({"efficiency": eff, "signal": [signal], "passing": [passing], "failing": [failing], "fitted_variance": 0.0},
                                                                                                    [1.0], {"weight_inflation": 1.0, "background_factor": 1.0 + (1 / ratio if ratio else 0)}))))
            toys = design.estimates(np.random.default_rng([26122681, number]), 20_000, eff, signal, passing / signal, failing / signal, ratio)
            with self.subTest(case=number):
                self.assertEqual(toys.std(ddof=1) / row["predicted_sigma"] > 1.05, flagged)
                self.assertEqual(any("subtracted background" in w for w in report["warnings"]), flagged)
        # weights, a fit (sigma 60 of 500 signal probes: V_fit = (0.9 * 60/500)^2, at prescale 4), and the other width; 0.12 in each
        for changes, given in (({"kish": 1.44}, {}), ({"fitted": (0.9 * 0.12) ** 2 / 4}, {}), ({"kish": 1.44}, {"width": "clopper-pearson-half-width", "confidence_level": 0.6827})):
            for scale, flagged in ((1.0, True), (0.6, False)):
                failing = 0 if "fitted" in changes else 10_000 * scale
                b = reference.make_bin(0.9, [reference.column(4 * 1000, 0, 4 * failing, 4)], target=0.4, **{k: v * (scale if k == "fitted" else 1) for k, v in changes.items()})
                report = sizing.reference_sizing({**document([b]), **given})
                self.assertEqual(any("uncertain by 12 %" in w for w in report["warnings"]), flagged, (changes, given))
                self.assertEqual(any("subtracted background" in w for w in report["warnings"]), flagged, (changes, given))

    def test_help_and_output_state_the_conventions(self):
        flat = " ".join(sizing.__doc__.split())
        for text in ("V_fit is the variance that the background fit adds to the efficiency for the sample WITHOUT prescale", "No acceptance test is registered for a",
                     "u up to 0.1 the realized standard deviation is larger by about 1.5 u^2 to 4 u^2", "Above 0.1, where the warning is given, the excess grows faster",
                     "In toys at u = 0.2 it is mostly 7 to 30 %, without a stable upper value"):
            self.assertIn(text, flat)
        report = sizing.reference_sizing(document([reference.POINTS["e: fitted, weights 1.5, prescale 5"]], target=1.0))
        self.assertIn("without prescale", report["fitted_background_convention"])
        self.assertAlmostEqual(report["trigger_design_sizing"]["bins"][0]["fitted_background_variance"], 5 * 4e-6, 18)


def design_with(block, plan_id="tight_bootstrap"):
    """The complete design of the contract fixtures with one sizing replaced."""
    doc = json.loads(FIXTURE.read_text())
    plan = next(p for p in doc["extension"]["efficiency_plan"] if p["id"] == plan_id)
    plan["sizing"] = {"samples": plan["sizing"]["samples"], **block}
    return doc


def contract_errors(doc):
    report = validate_artifact(doc)
    return [f.code for f in report.findings if f.severity == "error" and "td2" in f.code or f.severity == "error" and "schema" in f.code]


class ContractTests(unittest.TestCase):
    def test_the_fixture_is_valid_as_it_is(self):
        self.assertEqual([f.code for f in validate_artifact(json.loads(FIXTURE.read_text())).findings if f.severity == "error"], [])

    def test_blocks_are_accepted_and_one_more_is_not(self):
        """The plan's reference path has prescale 20 in the fixture, so a sizing with d >= 20 is within it."""
        accepted = 0
        for name, (bins, searched) in reference.EDGES.items():
            report = sizing.reference_sizing(document(bins, searched))
            block = report["trigger_design_sizing"]
            if block is None or name[0] in "ik":  # d = 19, below the path's prescale; two columns, below
                continue
            with self.subTest(case=name):
                doc = design_with(block)
                self.assertEqual([f.code for f in validate_artifact(doc).findings if f.severity == "error"], [])
                accepted += 1
                worse = copy.deepcopy(block)
                worse["prescale"] += 1
                for row in worse["bins"]:
                    if "fitted_background_variance" in row:
                        row["fitted_background_variance"] *= worse["prescale"] / block["prescale"]
                self.assertIn("trigger_design.td2_target_not_met", contract_errors(design_with(worse)))
        self.assertEqual(accepted, 6)

    def test_sizing_by_column(self):
        b = reference.make_bin(0.6, [reference.column(90_000, 18_000, 9_000, 25), reference.column(100_000, 50_000, 10_000)], target=0.008)
        doc = document([b], 1)
        for i, name in enumerate(("low_intensity", "high_intensity")):
            doc["columns"][i]["column"] = doc["bins"][0]["columns"][i]["column"] = name
        report = sizing.reference_sizing(doc)
        self.assertGreaterEqual(report["largest_prescale"], 20)
        self.assertEqual(contract_errors(design_with(report["trigger_design_sizing"])), [])
        worse = copy.deepcopy(report["trigger_design_sizing"])
        worse["bins"][0]["columns"][1]["prescale"] += 1
        self.assertIn("trigger_design.td2_target_not_met", contract_errors(design_with(worse)))

    def test_unreduced_fraction_and_sideband(self):
        bins, _ = reference.EDGES["i: sideband r = 0.5, weights 2"]
        doc = document([{**b, "target": 0.011} for b in bins])
        doc["columns"][0] = {"column": "column_0", "unreduced_fraction": "search"}
        block = sizing.reference_sizing(doc)["trigger_design_sizing"]
        self.assertEqual(set(block) & {"prescale", "unreduced_fraction", "sideband_width_ratio"}, {"unreduced_fraction", "sideband_width_ratio"})
        self.assertEqual(contract_errors(design_with(block)), [])
        block["unreduced_fraction"] *= 0.999
        self.assertIn("trigger_design.td2_target_not_met", contract_errors(design_with(block)))


class InputTests(unittest.TestCase):
    BASE = {"width": "standard-deviation", "weight_inflation": 1.0, "background": {"estimate": "sideband", "sideband_width_ratio": 2.0},
            "columns": [{"column": "all", "prescale": "search"}],
            "bins": [{"bin": "low", "efficiency": 0.9, "target_sigma": 0.01, "columns": [{"column": "all", "signal_probes": 50000, "background_pass": 100, "background_fail": 50}]}]}

    def test_rates_times_live_time(self):
        doc = copy.deepcopy(self.BASE)
        doc["columns"][0]["live_time_s"] = 1000.0
        doc["bins"][0]["columns"][0] = {"column": "all", "signal_rate_hz": 50.0, "background_pass_rate_hz": 0.1, "background_fail_rate_hz": 0.05}
        self.assertEqual(run_cli(doc)[1]["bins"], run_cli(self.BASE)[1]["bins"])
        del doc["columns"][0]["live_time_s"]
        self.assertEqual(run_cli(doc)[0], 2)

    def test_bins_and_weights_from_files(self):
        rows = {"bin": ["low", "high"], "efficiency": [0.9, 0.95], "target_sigma": [0.01, 0.01], "signal_probes": [50000, 40000], "background_pass": [100, 0], "background_fail": [50, 5]}
        weights = np.array([1.0, 1.0, 1.0, 5.0])
        doc = copy.deepcopy(self.BASE)
        doc["weight_inflation"] = 4 * 28 / 64
        doc["bins"] = [{"bin": rows["bin"][i], "efficiency": rows["efficiency"][i], "target_sigma": rows["target_sigma"][i],
                        "columns": [{"column": "all", **{k: rows[k][i] for k in ("signal_probes", "background_pass", "background_fail")}}]} for i in range(2)]
        expected = sizing.reference_sizing(doc)
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "b.csv").write_text("\n".join([",".join(rows), *(",".join(map(str, r)) for r in zip(*rows.values()))]))
            (base / "b.json").write_text(json.dumps(rows))
            np.savez(base / "b.npz", **{k: np.array(v) for k, v in rows.items()})
            np.savez(base / "w.npz", w=weights)
            for name in ("b.csv", "b.json", "b.npz"):
                doc.update(bins={"file": name}, weight_inflation={"file": "w.npz", "column": "w"})
                self.assertEqual(sizing.reference_sizing(doc, base), expected, name)
            doc["bins"] = {"file": "b.root", "tree": "bins"}
            (base / "b.root").write_bytes(b"root")
            with mock.patch.dict("sys.modules", {"uproot": None}):
                code, report = run_cli(doc, folder=folder)
            self.assertEqual((code, report["status"]), (3, "missing-dependency"))

    def test_every_missing_key_is_an_error(self):
        for place in ((), ("background",), ("columns", 0), ("bins", 0), ("bins", 0, "columns", 0)):
            here = self.BASE
            for step in place:
                here = here[step]
            for key in here:
                doc = copy.deepcopy(self.BASE)
                target = doc
                for step in place:
                    target = target[step]
                del target[key]
                code, report = run_cli(doc)
                self.assertEqual((code, report["status"], report["ok"]), (2, "rejected", False), (place, key))

    def test_named_bad_values(self):
        part = ("bins", 0, "columns", 0)
        for path, value in ((("bins",), []), (("columns",), []), (("weight_inflation",), 0.5), (("weight_inflation",), "unknown"), (("columns", 0, "prescale"), 0), (("columns", 0, "prescale"), 2.5),
                            (("columns", 0, "prescale"), "unknown"), (("bins", 0, "efficiency"), 1.0), (("bins", 0, "efficiency"), 0.0), (("bins", 0, "target_sigma"), 0),
                            (("bins", 0, "target_sigma"), float("nan")), ((*part, "signal_probes"), -5), ((*part, "signal_probes"), float("nan")), ((*part, "background_fail"), -1),
                            (("background", "sideband_width_ratio"), 0), (("background", "estimate"), "unknown"), (("width",), "wald")):
            doc = copy.deepcopy(self.BASE)
            here = doc
            for step in path[:-1]:
                here = here[step]
            here[path[-1]] = value
            code, report = run_cli(doc)
            self.assertEqual((code, report["status"]), (2, "rejected"), (path, value))

    def test_junk_never_gives_a_traceback(self):
        def places(value, path=()):
            found = [path] if path else []
            for key, item in (value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()):
                found += places(item, (*path, key))
            return found
        for path in places(self.BASE):
            for value in (None, True, "a", [], {}, -1, 0, 10 ** 400, 1e99, 1e-99, float("nan"), float("inf"), [[1]], {"a": 1}, {"file": 3}, 0.5):
                doc = copy.deepcopy(self.BASE)
                here = doc
                for step in path[:-1]:
                    here = here[step]
                here[path[-1]] = value
                code, report = run_cli(doc)
                self.assertIn(code, (0, 1, 2), (path, value))
                self.assertEqual(report["ok"], code == 0)
        for raw in ("", "[]", "3", "{", "\x00"):
            self.assertEqual(run_cli(None, raw=raw)[0], 2)

    def test_no_probes_and_fixed_prescale(self):
        doc = copy.deepcopy(self.BASE)
        doc["bins"][0]["columns"][0]["signal_probes"] = 0
        code, report = run_cli(doc)
        self.assertEqual((code, report["largest_prescale"], report["bins"][0]["predicted_sigma"]), (1, None, None))
        doc = copy.deepcopy(self.BASE)
        best = run_cli(doc)[1]["largest_prescale"]
        for d, code in ((best, 0), (best + 1, 1)):
            doc["columns"][0]["prescale"] = d
            self.assertEqual(run_cli(doc)[0], code)

    def test_unsupported_combinations(self):
        doc = copy.deepcopy(self.BASE)
        doc["columns"].append({"column": "more", "prescale": "search"})
        self.assertEqual(run_cli(doc)[0], 2)
        doc["columns"][1]["prescale"] = 3
        doc["background"] = {"estimate": "fitted"}
        self.assertEqual(run_cli(doc)[0], 2)

    def test_the_tool_never_imports_adapters_or_evidence(self):
        self.assertNotRegex(SCRIPT.read_text(), r"(import|from)\s+adapters|docs/dev|sizing_formula_reference")


if __name__ == "__main__":
    unittest.main()

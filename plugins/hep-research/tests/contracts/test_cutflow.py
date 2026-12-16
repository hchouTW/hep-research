"""cutflow/1 schema and validator (hep-statistics R10b; task specification Part B 3.4 and R10; contracts 3.34.0).

Four-part set adapted to a validator:
- oracle: the shipped example (R10a design section 10 numbers, with an event table) and hand-computed tolerances;
- negative benchmarks: the three acceptance errors of R10 (rising unweighted counts, missing sumw2 -> incomplete exit 3,
  an undeclared weight change), the undeclared change the aggregates cannot see (s = 1.05 on a cut keeping half of
  sumw2: passes CF-09, caught by CF-11 from the event table), and one negative per further rule;
- property: random event sets aggregated by the independent reference of cutflow_fixtures validate ok (sequential,
  chunked and float32 sums); a stored sqrt(sumw2) is caught exactly when wbar^2 > w_rms/sqrt(n) (Hypothesis, optional);
- label and ledger propagation: the applicability ledger (three warn-only conditions, each with a firing input) and the
  CLI exit codes; make_yield_table.py's label column is tested in tests/skills/hep_measurement/test_yield_table.py.
The deterministic adjacent-cut swap is the metamorphic case module tests/core/metamorphic_cases_r10b.py.
All inputs SYNTHETIC.
"""
import copy
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from contracts import cutflow  # noqa: E402
from contracts.schema import load_schema  # noqa: E402
from core.interpreter_guard import child_flags  # noqa: E402
from tests.contracts import cutflow_fixtures as fx  # noqa: E402

try:
    from hypothesis import HealthCheck, given, settings
    from hypothesis import strategies as st
    HAVE_HYPOTHESIS = True
except ImportError:  # pragma: no cover
    HAVE_HYPOTHESIS = False

SCRIPT = ROOT / "contracts" / "cutflow.py"
EXAMPLE = json.loads(fx.EXAMPLE.read_text(encoding="utf-8"))


def no_events():
    """The example without its event table (the R10a design section 10 document)."""
    doc = copy.deepcopy(EXAMPLE)
    del doc["samples"][0]["events"]
    return doc


def codes(report, severity=None):
    return [f["code"] for f in report["findings"] if severity is None or f["severity"] == severity]


def check(doc, base=None, **kw):
    report, _ = cutflow.read_cutflow(doc, base, **kw)
    return report


def run_cli(*args, cwd=None):
    # child_flags: -X utf8 on Windows, where the guard needs UTF-8 mode and -I ignores PYTHONUTF8
    return subprocess.run([sys.executable, *child_flags(), "-I", "-B", str(SCRIPT), *args], capture_output=True,
                          text=True, timeout=120, cwd=cwd)


def linear_mc(n_parent=3000, n_child=2000, w_parent=6.0, w_child=6.0, change=False):
    """root -> sel -> sr with constant-magnitude weights (sumw2 = w^2 n)."""
    steps = fx.chain_steps(["root", "sel", "sr"])
    y = {"root": {"n": 10000, "sumw": w_parent * 10000, "sumw2": w_parent ** 2 * 10000},
         "sel": {"n": n_parent, "sumw": w_parent * n_parent, "sumw2": w_parent ** 2 * n_parent},
         "sr": {"n": n_child, "sumw": w_child * n_child, "sumw2": w_child ** 2 * n_child}}
    if change:
        y["sr"]["weight_change"] = {"kind": "scale-factor", "description": "scale factor"}
    return fx.document(steps, [fx.mc_sample("mc", y, weights="non-negative")])


class Oracle(unittest.TestCase):
    def test_shipped_example_is_ok_with_the_masked_warning(self):
        report = check(EXAMPLE, fx.EXAMPLE.parent)
        self.assertEqual(report["status"], "ok", report["findings"])
        self.assertEqual(codes(report), ["cutflow.cf14_masked_recoverable"])
        self.assertIn("recoverable by subtraction", report["findings"][0]["message"])
        d = report["derived"]
        self.assertEqual(d["ttbar_synthetic"]["covariance_inputs"], "events")
        self.assertTrue(d["ttbar_synthetic"]["event_table_checked"])
        self.assertEqual(d["pseudo_data"]["effective"]["njet_ge3"], {"sumw": 15100.0, "sumw2": 15100.0})
        self.assertEqual(report["step_paths"]["sr_njet_ge4"],
                         ["all_generated", "mass_window_100_300", "njet_ge3", "sr_njet_ge4"])

    def test_example_numbers_by_hand(self):
        """Design section 10: |w| = 6 before the SR, 0.95 x 6 in it; C_ab = 0.95 x 36 x 1200 = 41,040."""
        y = EXAMPLE["samples"][0]["yields"]
        for step in ("all_generated", "mass_window_100_300", "njet_ge3", "cr_ttbar_njet_eq3"):
            self.assertEqual(y[step]["sumw2"], 36 * y[step]["n"])
        self.assertAlmostEqual(y["sr_njet_ge4"]["sumw2"], 0.95 ** 2 * 36 * 1200, places=6)
        self.assertAlmostEqual(EXAMPLE["samples"][0]["weight_products"][0]["value"], 0.95 * 36 * 1200, places=6)
        self.assertLess(41040.0, math.sqrt(108000.0 * 38988.0))

    def test_without_events_the_products_carry_the_covariance(self):
        report = check(no_events())
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["derived"]["ttbar_synthetic"]["covariance_inputs"], "weight-products")
        doc = no_events()
        doc["samples"][0]["weight_products"].pop()
        self.assertEqual(check(doc)["derived"]["ttbar_synthetic"]["covariance_inputs"], "insufficient")

    def test_tolerance_by_hand(self):
        chk = cutflow._Checker({}, None, 4.0)
        self.assertEqual(chk.rel(10000, {}), 4.0 * 10000 * 2.0 ** -53)
        self.assertEqual(chk.rel(10 ** 9, {"accumulation": "float32"}), 4.0)   # n eps > 1: no power left
        self.assertEqual(chk.rel(None, {}), 4.0)
        self.assertEqual(chk.d_sumw({"n": 4, "sumw": 0.0, "sumw2": 9.0}, {}), 4.0 * 4 * 2.0 ** -53 * 6.0)
        self.assertEqual(chk.d_sumw({"n": 4, "sumw": 0.0, "sumw2": 9.0, "sumabsw": 5.0}, {}), 4.0 * 4 * 2.0 ** -53 * 5.0)

    def test_tol_factor_is_echoed(self):
        self.assertEqual(check(no_events(), tol_factor=8.0)["tolerance"]["tol_factor"], 8.0)

    def test_view_regions_and_totals(self):
        _, view = cutflow.read_cutflow(no_events())
        self.assertEqual(view.regions(), ["cr_ttbar_njet_eq3", "sr_njet_ge4"])
        pseudo = view.sample("pseudo_data")
        self.assertEqual(view.entry(pseudo, "sr_njet_ge4"), ("masked", "blinded"))
        self.assertEqual(view.entry(pseudo, "all_generated"), ("not-applicable", None))
        self.assertEqual(view.totals(pseudo, "cr_ttbar_njet_eq3")["sumw2"], 9050.0)

    def test_published_sample_without_sumw2_is_complete(self):
        doc = no_events()
        doc["samples"].append({"name": "paper", "kind": "published", "status_label": "user-supplied",
                               "weights": "signed", "source": "synthetic table 1",
                               "yields": {"sr_njet_ge4": {"sumw": 5400.0, "uncertainty": 200.0},
                                          "cr_ttbar_njet_eq3": {"sumw": 8600.0},
                                          **{k: {"missing": "not-applicable"} for k in
                                             ("all_generated", "mass_window_100_300", "njet_ge3")}}})
        report = check(doc)
        self.assertEqual(report["status"], "ok", report["findings"])
        self.assertEqual(report["derived"]["paper"]["uncertainty"],
                         {"sr_njet_ge4": "given", "cr_ttbar_njet_eq3": "not-given"})


class AcceptanceErrors(unittest.TestCase):
    """The three errors R10 requires the validator to catch."""

    def test_rising_unweighted_count(self):
        doc = no_events()
        doc["samples"][1]["yields"]["njet_ge3"]["n"] = 42000
        report = check(doc)
        self.assertEqual(report["status"], "rejected")
        self.assertIn("cutflow.cf03_count_rises", codes(report))

    def test_rising_count_across_a_not_applicable_step(self):
        doc = no_events()
        doc["samples"][1]["yields"]["mass_window_100_300"] = {"missing": "not-applicable"}
        doc["samples"][1]["yields"]["njet_ge3"]["n"] = 9000   # 9000 < CR 9050
        self.assertIn("cutflow.cf03_count_rises", codes(check(doc)))

    def test_missing_sumw2_is_incomplete_never_sumw(self):
        doc = no_events()
        del doc["samples"][0]["yields"]["njet_ge3"]["sumw2"]
        report = check(doc)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(codes(report, "unresolved"), ["cutflow.cf04_sumw2_missing"])
        with tempfile.TemporaryDirectory() as work_dir:
            f = Path(work_dir) / "c.json"
            f.write_text(json.dumps(doc))
            p = run_cli("validate", str(f))
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"], "incomplete")

    def test_undeclared_weight_change_raising_sumw2(self):
        """SR scaled by 1.4 with n = 2000 <= 3000: sumw2 = 2000 x 8.4^2 = 141,120 > 108,000 (design section 9)."""
        doc = linear_mc(w_child=6.0 * 1.4)
        self.assertAlmostEqual(doc["samples"][0]["yields"]["sr"]["sumw2"], 141120.0, places=6)
        report = check(doc)
        self.assertEqual(report["status"], "rejected")
        self.assertIn("cutflow.cf09_undeclared_weight_change", codes(report))
        self.assertEqual(check(linear_mc(w_child=6.0 * 1.4, change=True))["status"], "ok")

    def test_undetectable_change_passes_aggregates_and_is_caught_by_the_event_table(self):
        """s = 1.05 on a cut keeping about half of sumw2: s^2 f < 1, so the aggregates cannot see it (Q17)."""
        rng = random.Random(7)
        steps = fx.chain_steps(["root", "half"])
        events = fx.random_events(rng, steps, 400, signed=False)
        for e in events:
            e["pred"]["half"] = e["key"] % 2
        true_y = fx.aggregate(events, steps, "non-negative")
        wrong = copy.deepcopy(true_y)
        for key in ("sumw", "sumw2", "sumw_pos"):
            wrong["half"][key] = true_y["half"][key] * (1.05 if key != "sumw2" else 1.05 ** 2)
        f = true_y["half"]["sumw2"] / true_y["root"]["sumw2"]
        self.assertLess(1.05 ** 2 * f, 1.0)
        doc = fx.document(steps, [fx.mc_sample("mc", wrong, weights="non-negative")])
        report = check(doc)
        self.assertEqual(report["status"], "ok", report["findings"])          # CF-09 cannot see it
        with tempfile.TemporaryDirectory() as work_dir:
            doc["samples"][0]["events"] = fx.write_events(Path(work_dir), events, steps)
            report = check(doc, work_dir)
            self.assertEqual(report["status"], "rejected")
            self.assertIn("cutflow.cf11_aggregate_mismatch", codes(report))
            doc["samples"][0]["yields"] = true_y
            self.assertEqual(check(doc, work_dir)["status"], "ok")


class Negatives(unittest.TestCase):
    def assert_rejected(self, doc, code, base=None):
        report = check(doc, base)
        self.assertEqual(report["status"], "rejected", report["findings"])
        self.assertIn(code, codes(report), report["findings"])
        return report

    def test_schema_count_written_as_float(self):
        doc = no_events()
        doc["samples"][0]["yields"]["njet_ge3"]["n"] = 3000.0
        report = self.assert_rejected(doc, "schema.type")
        self.assertIn("$.samples[0].yields.njet_ge3.n", [f["path"] for f in report["findings"]])
        self.assertNotIn("schema.one_of", codes(report))

    def test_schema_nan(self):
        doc = no_events()
        doc["samples"][0]["yields"]["njet_ge3"]["sumw"] = float("nan")
        self.assert_rejected(doc, "cutflow.cf01_not_finite")

    def test_schema_revalidation_names_the_field(self):
        doc = no_events()
        doc["samples"][1]["yields"]["sr_njet_ge4"] = {"masked": {"reason": "lost"}}
        report = self.assert_rejected(doc, "schema.enum")
        self.assertIn("$.samples[1].yields.sr_njet_ge4.masked.reason", [f["path"] for f in report["findings"]])

    def test_schema_requiredness_by_kind(self):
        doc = no_events()
        del doc["samples"][0]["generator"]
        self.assert_rejected(doc, "cutflow.cf01_mc_field_missing")
        doc = no_events()
        doc["samples"][1]["weights"] = "constant"
        self.assert_rejected(doc, "cutflow.cf01_weight_value_missing")

    def test_schema_not_a_cutflow(self):
        self.assert_rejected({"schema": "cutflow/2"}, "cutflow.cf01_not_cutflow")
        self.assert_rejected([], "cutflow.cf01_not_cutflow")

    def test_step_tree(self):
        doc = no_events()
        doc["steps"][2]["parent"] = "sr_njet_ge4"
        self.assert_rejected(doc, "cutflow.cf02_parent_unknown")
        doc = no_events()
        doc["steps"][1]["parent"] = None
        self.assert_rejected(doc, "cutflow.cf02_root_kind")
        doc = no_events()
        doc["samples"][1]["yields"]["typo_step"] = {"n": 1}
        self.assert_rejected(doc, "cutflow.cf02_step_unknown")
        doc = no_events()
        doc["steps"].append(dict(doc["steps"][3]))
        self.assert_rejected(doc, "cutflow.cf02_step_duplicate")

    def test_extensions(self):
        doc = no_events()
        doc["extensions"] = {"cutflow:variants-v1": {}}
        self.assert_rejected(doc, "cutflow.cf02_undeclared_extension")
        doc = no_events()
        doc["required_extensions"] = ["cutflow:variants-v1"]
        self.assert_rejected(doc, "cutflow.cf02_unknown_required_extension")
        doc = no_events()
        doc["optional_extensions"] = ["cutflow:variants-v1"]
        doc["extensions"] = {"cutflow:variants-v1": {"x": 1}}
        report = check(doc)
        self.assertEqual(report["status"], "ok")
        self.assertIn("cutflow.cf02_unknown_optional_extension", codes(report, "warning"))

    def test_absent_and_marked_entries(self):
        doc = no_events()
        del doc["samples"][1]["yields"]["cr_ttbar_njet_eq3"]
        report = check(doc)
        self.assertEqual(report["status"], "incomplete")
        self.assertIn("cutflow.cf05_entry_missing", codes(report))
        doc = no_events()
        doc["samples"][1]["yields"]["cr_ttbar_njet_eq3"] = {"missing": "unknown"}
        self.assertEqual(check(doc)["status"], "incomplete")
        doc = no_events()
        doc["samples"][0]["events"] = copy.deepcopy(EXAMPLE["samples"][0]["events"])
        self.assertIn("cutflow.cf05_events_unreadable", codes(check(doc)))         # no base folder
        with tempfile.TemporaryDirectory() as work_dir:
            self.assertIn("cutflow.cf05_events_unreadable", codes(check(doc, work_dir)))  # no such file

    def test_unit_and_constant_weights(self):
        doc = no_events()
        doc["samples"][1]["yields"]["njet_ge3"]["sumw2"] = 15101.0
        self.assert_rejected(doc, "cutflow.cf06_declared_weights")
        doc = no_events()
        s = doc["samples"][1]
        s["weights"], s["weight_value"] = "constant", 0.5
        s["yields"]["njet_ge3"].update(sumw=7550.0, sumw2=3775.0)
        self.assertEqual(check(doc)["status"], "ok")
        s["yields"]["njet_ge3"]["sumw2"] = 7550.0
        self.assert_rejected(doc, "cutflow.cf06_declared_weights")

    def test_cauchy_schwarz_stored_square_root(self):
        doc = no_events()
        y = doc["samples"][0]["yields"]["njet_ge3"]
        y["sumw2"] = math.sqrt(y["sumw2"])
        self.assert_rejected(doc, "cutflow.cf07_cauchy_schwarz")
        doc = linear_mc()
        doc["samples"][0]["yields"]["sr"]["sumw"] = -1.0
        self.assert_rejected(doc, "cutflow.cf07_negative_sum")
        doc = no_events()
        doc["samples"][0]["yields"]["njet_ge3"].update(n=0)
        doc["samples"][0]["yields"]["cr_ttbar_njet_eq3"].update(n=0)
        doc["samples"][0]["yields"]["sr_njet_ge4"].update(n=0)
        self.assert_rejected(doc, "cutflow.cf07_cauchy_schwarz")

    def test_sign_components(self):
        doc = no_events()
        doc["samples"][0]["yields"]["njet_ge3"]["sumw_neg"] = 1900.0
        self.assert_rejected(doc, "cutflow.cf08_components")
        doc = no_events()
        doc["samples"][0]["yields"]["njet_ge3"]["n_neg"] = 3001
        self.assert_rejected(doc, "cutflow.cf08_components")

    def test_component_rises_without_weight_change(self):
        doc = no_events()
        doc["samples"][0]["yields"]["cr_ttbar_njet_eq3"].update(sumw_neg=2000.0, sumw_pos=10640.0)
        self.assert_rejected(doc, "cutflow.cf09_undeclared_weight_change")

    def test_weight_products(self):
        doc = no_events()
        doc["samples"][0]["weight_products"][2]["value"] = 70000.0   # bound sqrt(108000 x 38988) = 64,890
        self.assert_rejected(doc, "cutflow.cf10_bound")
        doc = no_events()
        doc["samples"][0]["weight_products"].append({"ancestor": "all_generated", "descendant": "njet_ge3",
                                                     "value": 100000.0})
        self.assert_rejected(doc, "cutflow.cf10_equals_sumw2")
        doc = no_events()
        doc["samples"][0]["weight_products"].append({"ancestor": "cr_ttbar_njet_eq3", "descendant": "sr_njet_ge4",
                                                     "value": 1.0})
        self.assert_rejected(doc, "cutflow.cf10_not_on_path")

    def test_event_table(self):
        base = fx.EXAMPLE.parent
        doc = copy.deepcopy(EXAMPLE)
        doc["samples"][0]["events"]["sha256"] = "0" * 64
        self.assert_rejected(doc, "cutflow.cf11_sha256_mismatch", base)
        doc = copy.deepcopy(EXAMPLE)
        doc["samples"][0]["yields"]["cr_ttbar_njet_eq3"].update(n=1801)   # flags inconsistent with the counts
        doc["samples"][0]["yields"]["sr_njet_ge4"].update(n=1199)
        self.assert_rejected(doc, "cutflow.cf11_aggregate_mismatch", base)
        doc = copy.deepcopy(EXAMPLE)
        doc["samples"][0]["events"]["flag_columns"]["njet_ge3"] = "no_such_column"
        self.assert_rejected(doc, "cutflow.cf11_column_missing", base)

    def test_event_table_empty_predicate(self):
        rng = random.Random(3)
        steps = fx.chain_steps(["root", "a", "b"])
        events = fx.random_events(rng, steps, 60)
        failed_a = next(e["key"] for e in events if e["pred"]["a"] == 0)
        passed_a = next(e["key"] for e in events if e["pred"]["a"] == 1 and e["pred"]["b"] == 0)
        with tempfile.TemporaryDirectory() as work_dir:
            doc = fx.document(steps, [fx.mc_sample("mc", fx.aggregate(events, steps))])
            doc["samples"][0]["events"] = fx.write_events(Path(work_dir), events, steps, empty={(failed_a, "b")})
            self.assertEqual(check(doc, work_dir)["status"], "ok")      # empty below a failed ancestor: allowed
            doc["samples"][0]["events"] = fx.write_events(Path(work_dir), events, steps, empty={(passed_a, "b")})
            self.assert_rejected(doc, "cutflow.cf11_empty_predicate", work_dir)

    def test_event_table_children(self):
        doc = copy.deepcopy(EXAMPLE)
        doc["steps"][1]["children"] = "partition"   # mass window has one child (njet_ge3): not a partition
        self.assert_rejected(doc, "cutflow.cf11_children", fx.EXAMPLE.parent)

    def test_bins(self):
        doc = linear_mc()
        doc["binning"] = {"variable": "x", "unit": "1", "edges": [0, 1, 2], "assignment": "fixed", "outside": "explicit"}
        for y in doc["samples"][0]["yields"].values():
            n = y["n"]
            y["bins"] = [{"n": n // 2, "sumw": 3.0 * n, "sumw2": 18.0 * n}, {"n": n - n // 2, "sumw": 3.0 * n, "sumw2": 18.0 * n}]
        self.assertEqual(check(doc)["status"], "ok", check(doc)["findings"])
        doc["samples"][0]["yields"]["sel"]["bins"][0]["n"] += 1
        self.assert_rejected(doc, "cutflow.cf12_bins_do_not_add_up")
        doc["samples"][0]["yields"]["sel"]["bins"].pop()
        self.assert_rejected(doc, "cutflow.cf12_bins_length")
        doc = linear_mc()
        doc["samples"][0]["yields"]["sel"]["bins"] = [{"n": 1}]
        self.assert_rejected(doc, "cutflow.cf12_bins_without_binning")

    def test_counts_rise_in_a_bin(self):
        doc = linear_mc()
        doc["binning"] = {"variable": "x", "unit": "1", "edges": [0, 1, 2], "assignment": "fixed", "outside": "dropped"}
        for y in doc["samples"][0]["yields"].values():
            y["bins"] = [{"n": 0, "sumw": 0.0, "sumw2": 0.0}, {"n": y["n"], "sumw": y["sumw"], "sumw2": y["sumw2"]}]
        doc["samples"][0]["yields"]["sr"]["bins"] = [{"n": 1, "sumw": 6.0, "sumw2": 36.0},
                                                    {"n": 1999, "sumw": 11994.0, "sumw2": 71964.0}]
        self.assert_rejected(doc, "cutflow.cf03_count_rises")

    def test_partition_does_not_add_up(self):
        doc = no_events()
        doc["samples"][1]["yields"]["cr_ttbar_njet_eq3"]["n"] = 9000
        doc["samples"][1]["yields"]["sr_njet_ge4"] = {"n": 6000}
        self.assert_rejected(doc, "cutflow.cf15_children")
        doc = no_events()
        doc["steps"][2]["children"] = "disjoint"
        doc["samples"][0]["yields"]["cr_ttbar_njet_eq3"].update(n=2000)
        self.assert_rejected(doc, "cutflow.cf15_children")


class Applicability(unittest.TestCase):
    """Each warn-only condition of method cutflow-consistency: passes on the example, fires on an input outside it."""

    def ledger(self, doc, base=None):
        with tempfile.TemporaryDirectory() as work_dir:
            if base is None:
                f = Path(work_dir) / "c.json"
                f.write_text(json.dumps(doc))
            else:
                f = Path(base) / "c.json"
                f.write_text(json.dumps(doc))
            p = run_cli("validate", str(f))
        out = json.loads(p.stdout)
        return p.returncode, out, {i["name"]: i for i in out.get("assumption_ledger", [])}

    def test_contract_declares_the_three_conditions(self):
        doc = json.loads((ROOT / "contracts/tool_contracts/cutflow.json").read_text())
        block = doc["operations"][0]["applicability"]
        self.assertEqual(block["method"], "cutflow-consistency")
        self.assertEqual([(c["id"], c["on_fail"]) for c in block["conditions"]],
                         [("sum-rule-resolution", "warn"), ("weight-change-detectable", "warn"),
                          ("sumw2-swap-detectable", "warn")])
        table = json.loads((ROOT / "core/stats/applicability_table.json").read_text())["entries"]
        self.assertEqual(table["contracts/cutflow.py"]["validate"], block)

    def test_example_passes_all(self):
        with tempfile.TemporaryDirectory() as work_dir:
            for name in ("cutflow.synthetic.json", "cutflow.synthetic.events.csv"):
                (Path(work_dir) / name).write_bytes((fx.EXAMPLE.parent / name).read_bytes())
            p = run_cli("validate", str(Path(work_dir) / "cutflow.synthetic.json"))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        items = {i["name"]: i for i in json.loads(p.stdout)["assumption_ledger"]}
        self.assertEqual({k: v["result"] for k, v in items.items()},
                         {"sum-rule-resolution": "pass", "weight-change-detectable": "pass",
                          "sumw2-swap-detectable": "pass"})

    def test_weight_change_detectable_fires_without_event_table(self):
        code, out, items = self.ledger(no_events())
        self.assertEqual(code, 0)
        self.assertEqual(items["weight-change-detectable"]["action"], "warned")
        self.assertEqual(items["weight-change-detectable"]["evidence"]["samples_without_event_table"],
                         ["ttbar_synthetic"])
        self.assertTrue(any(w.startswith("weight-change-detectable") for w in out["warnings"]))

    def test_sum_rule_resolution_fires_for_float32_and_large_n(self):
        doc = linear_mc()
        doc["samples"][0]["accumulation"] = "float32"
        code, out, items = self.ledger(doc)
        self.assertEqual(code, 0)
        self.assertEqual(out["sum_rules"], "weak")
        self.assertEqual(items["sum-rule-resolution"]["result"], "fail")
        self.assertEqual(items["sum-rule-resolution"]["action"], "warned")
        self.assertAlmostEqual(items["sum-rule-resolution"]["evidence"]["value"], 4 * 10000 * 2.0 ** -24)

    def test_sumw2_swap_detectable_fires_for_small_weights(self):
        """Equal weights w = 0.01, n = 100: wbar^2 = 1e-4 < w_rms/sqrt(n) = 1e-3, and sqrt(sumw2) = 0.1 < sumw^2 = 1:
        a stored sqrt(sumw2) would pass CF-07."""
        steps = fx.chain_steps(["root"])
        y = {"root": {"n": 100, "sumw": 1.0, "sumw2": 100 * 1e-4}}
        doc = fx.document(steps, [fx.mc_sample("mc", y, weights="non-negative")])
        code, out, items = self.ledger(doc)
        self.assertEqual(items["sumw2-swap-detectable"]["action"], "warned")
        swapped = copy.deepcopy(doc)
        swapped["samples"][0]["yields"]["root"]["sumw2"] = math.sqrt(100 * 1e-4)
        self.assertEqual(check(swapped)["status"], "ok")      # the swap is indeed not caught here

    def test_override_of_a_declared_threshold_is_refused(self):
        with tempfile.TemporaryDirectory() as work_dir:
            f, a = Path(work_dir) / "c.json", Path(work_dir) / "a.json"
            f.write_text(json.dumps(linear_mc()))
            a.write_text(json.dumps({"overrides": [{"condition": "sum-rule-resolution", "value": 1.0,
                                                    "justification": "x"}]}))
            p = run_cli("validate", str(f), "--applicability", str(a))
        self.assertEqual(p.returncode, 2)
        self.assertEqual(json.loads(p.stdout)["status"], "rejected")


class Cli(unittest.TestCase):
    def test_help_under_isolated_mode(self):
        p = run_cli("validate", "--help")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("exit codes", p.stdout.lower())

    def test_missing_and_unreadable_file(self):
        p = run_cli("validate", "/nonexistent/cutflow.json")
        self.assertEqual(p.returncode, 2)
        self.assertEqual(json.loads(p.stdout)["status"], "rejected")
        with tempfile.TemporaryDirectory() as work_dir:
            f = Path(work_dir) / "c.json"
            f.write_text('{"schema": ')
            p = run_cli("validate", str(f))
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("Traceback", p.stderr)

    def test_bad_tol_factor(self):
        p = run_cli("validate", str(fx.EXAMPLE), "--tol-factor", "nan")
        self.assertEqual(p.returncode, 2)

    def test_rejected_exit_2(self):
        doc = no_events()
        doc["samples"][1]["yields"]["njet_ge3"]["n"] = 42000
        with tempfile.TemporaryDirectory() as work_dir:
            f = Path(work_dir) / "c.json"
            f.write_text(json.dumps(doc))
            p = run_cli("validate", str(f))
        self.assertEqual(p.returncode, 2)
        out = json.loads(p.stdout)
        self.assertEqual(out["status"], "rejected")
        self.assertNotIn("assumption_ledger", out)


class Schema(unittest.TestCase):
    def test_schema_names_no_experiment_quantity_and_reuses_vocabularies(self):
        s = load_schema("cutflow.json")
        props = s["$defs"]["sample"]["properties"]
        self.assertEqual(props["status_label"]["x-vocab"], "artifact_statuses")
        self.assertEqual(props["normalization"]["properties"]["kind"]["x-vocab"], "normalization_kinds")
        self.assertEqual(s["$defs"]["missing_entry"]["properties"]["missing"]["x-vocab"], "missing_markers")


@unittest.skipUnless(HAVE_HYPOTHESIS, "hypothesis not installed")
class Properties(unittest.TestCase):
    """Random event sets aggregated by the independent reference validate ok; a stored sqrt(sumw2) is caught exactly
    when wbar^2 > w_rms/sqrt(n) or, for non-negative weights, sqrt(sumw2) > sumw^2 (away from the boundaries)."""

    if HAVE_HYPOTHESIS:
        @settings(max_examples=60, deadline=None, derandomize=True, database=None,
                  suppress_health_check=list(HealthCheck))
        @given(seed=st.integers(0, 10 ** 6), n=st.integers(0, 300), depth=st.integers(1, 5),
               mode=st.sampled_from(["sequential", "chunked", "float32"]), signed=st.booleans())
        def test_reference_aggregates_validate(self, seed, n, depth, mode, signed):
            rng = random.Random(seed)
            steps = fx.chain_steps([f"s{i}" for i in range(depth)])
            events = fx.random_events(rng, steps, n, signed=signed)
            y = fx.aggregate(events, steps, "signed" if signed else "non-negative", mode)
            s = fx.mc_sample("mc", y, weights="signed" if signed else "non-negative")
            if mode == "float32":
                s["accumulation"] = "float32"
            report = check(fx.document(steps, [s]))
            self.assertEqual(report["status"], "ok", report["findings"])

        @settings(max_examples=60, deadline=None, derandomize=True, database=None,
                  suppress_health_check=list(HealthCheck))
        @given(seed=st.integers(0, 10 ** 6), n=st.integers(2, 200), spread=st.floats(0.0, 2.0),
               scale=st.sampled_from([1e-4, 1e-2, 1.0, 30.0]))
        def test_sqrt_swap_caught_iff_detectable(self, seed, n, spread, scale):
            rng = random.Random(seed)
            ws = [scale * math.exp(rng.gauss(0.0, spread)) for _ in range(n)]
            sw, sw2 = math.fsum(ws), math.fsum(w * w for w in ws)
            y = {"root": {"n": n, "sumw": sw, "sumw2": math.sqrt(sw2)}}
            doc = fx.document(fx.chain_steps(["root"]), [fx.mc_sample("mc", y, weights="non-negative")])
            caught = "cutflow.cf07_cauchy_schwarz" in codes(check(doc))
            h, low, high = math.sqrt(sw2), sw * sw / n, sw * sw
            if min(abs(h - low) / low, abs(h - high) / high) > 1e-9:
                self.assertEqual(caught, h < low or h > high, (h, low, high, n, scale))


if __name__ == "__main__":
    unittest.main()

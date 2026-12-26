"""trigger_rate.py, fast tier (gate C1 of docs/dev/trigger-selection/registrations.md; its toys are in test_trigger_rate_gate.py).
Oracles: enumeration of every prescale decision in exact fractions; the rate-table reader of the contract, run as a command;
least squares by the normal equations. All inputs are SYNTHETIC."""
import contextlib
import copy
import io
import itertools
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

import numpy as np

from tests.skills.hep_detector.test_trigger_rate_gate import PLUGIN, SCRIPT, faults, load_script, registered_check, run_check, variance_interval

rate = load_script()
TOLERANCE = 1e-12
STREAMS = {"main": 700, "monitor": 30}
PATHS = {"loose": ["main"], "tight": ["main"], "other": ["main", "monitor"]}
POPULATION = {("loose",): 400, ("tight",): 200, ("other",): 100, ("loose", "tight"): 300, ("loose", "other"): 100, ("tight", "other"): 500,
              ("loose", "tight", "other"): 600}  # raw events; multiples of 100, so that prescales 2, 5 and 10 keep whole numbers


def decisions(prescales, model):
    """[(probability, paths that are open)] over every outcome of the prescale decisions, in fractions."""
    if model == "coherent":
        cycle = math.lcm(*[d for d in prescales.values() if d])
        return [(Fraction(1, cycle), {p for p, d in prescales.items() if d and n * d < cycle}) for n in range(cycle)]
    out = []
    for flags in itertools.product((True, False), repeat=len(prescales)):
        probability = math.prod((Fraction(1, d) if d else Fraction(0)) if f else 1 - (Fraction(1, d) if d else 0)
                                for f, d in zip(flags, prescales.values()))
        out.append((probability, {p for p, f in zip(prescales, flags) if f}))
    return [o for o in out if o[0]]


def enumerated(population, prescales, model, streams=None):
    """OR, unique and per-path counts and the bandwidth in exact fractions."""
    streams = streams or PATHS
    out = {"or": Fraction(0), "bandwidth": Fraction(0), "path": dict.fromkeys(prescales, Fraction(0)), "unique": dict.fromkeys(prescales, Fraction(0))}
    for fired, events in population.items():
        for probability, open_paths in decisions(prescales, model):
            kept = open_paths & set(fired)
            n = events * probability
            out["or"] += n * bool(kept)
            out["bandwidth"] += n * sum(STREAMS[s] for s in {s for p in kept for s in streams[p]})
            for p in kept:
                out["path"][p] += n
            if len(kept) == 1:
                out["unique"][next(iter(kept))] += n
    return out


def event_columns(counts):
    rows = [[p in fired for p in PATHS] for fired, n in counts.items() for _ in range(int(n))]
    return {p: [int(r[i]) for r in rows] for i, p in enumerate(PATHS)}


def menu_document(columns, recording=None, prescales=None, model="independent-random", live_time=2.5, streams=None, **changes):
    doc = {"table_id": "synthetic_menu", "streams": {k: {"bytes": v} for k, v in STREAMS.items()},
           "stages": [{"id": "software", "paths": [{"id": p, "streams": s} for p, s in (streams or PATHS).items()]}],
           "samples": [{"id": "sample_a", "status": ["synthetic"], "source_class": "zero-bias", "live_time_s": live_time, "weight_column": None,
                        "recording": recording or {"trigger": "random", "prescale": 1}, "events": columns}],
           "columns": [{"id": "nominal", "samples": ["sample_a"], "prescale_model": model, "prescales": prescales or dict.fromkeys(PATHS, 1)}]}
    return {**doc, **changes}


def only_stage(doc):
    return rate.trigger_rates(doc)["columns"][0]["stages"][0]


def run_cli(doc, *extra, raw=None):
    """(exit code, report) of the tool on a document."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "menu.json"
        path.write_text(json.dumps(doc) if raw is None else raw)
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = rate.main(["--input", str(path), *extra])
            except SystemExit as exc:
                code = exc.code
        return code, json.loads(stream.getvalue())


CASES = {"a: no prescale": (dict.fromkeys(PATHS, 1), "independent-random"),
         "b: independent 2, 5, 10": ({"loose": 2, "tight": 5, "other": 10}, "independent-random"),
         "c: coherent 2, 5, 10": ({"loose": 2, "tight": 5, "other": 10}, "coherent"),
         "e: a path switched off, independent": ({"loose": 2, "tight": 0, "other": 10}, "independent-random"),
         "e: a path switched off, coherent": ({"loose": 0, "tight": 5, "other": 10}, "coherent")}  # (d), two streams, is in all of them


def enumeration_failures(module):
    """Registered enumerated cases that a module does not reproduce to 1e-12."""
    failed = set()
    for name, (prescales, model) in CASES.items():
        exact = enumerated(POPULATION, prescales, model)
        doc = menu_document(event_columns(POPULATION), prescales=prescales, model=model)
        # the menu predicted from raw bits, and the raw menu recovered from the events it kept
        jobs = [("predicted", doc, exact)]
        if 0 not in prescales.values():
            kept = {fired: n * sum(p for p, open_paths in decisions(prescales, model) if open_paths & set(fired)) for fired, n in POPULATION.items()}
            assert all(n.denominator == 1 for n in kept.values())
            recording = {"trigger": "menu", "bits": "raw", "prescales": prescales, "prescale_model": model}
            jobs.append(("recovered", menu_document(event_columns(kept), recording), enumerated(POPULATION, dict.fromkeys(PATHS, 1), "coherent")))
        for job, document, expected in jobs:
            stage = module.trigger_rates(document)["columns"][0]["stages"][0]
            pairs = [("or", stage["or_rate_hz"], expected["or"]), ("bandwidth", stage["bandwidth_Bps"], expected["bandwidth"])]
            for row in stage["paths"]:
                pairs += [("path", row["rate_hz"], expected["path"][row["path"]]), ("unique", row["unique_rate_hz"], expected["unique"][row["path"]])]
            failed |= {(name[0], job, q) for q, value, want in pairs if not math.isclose(value * 2.5, float(want), rel_tol=TOLERANCE, abs_tol=0)}
    return failed


class EnumerationTests(unittest.TestCase):
    def test_every_registered_case(self):
        self.assertEqual(enumeration_failures(rate), set())

    def test_the_weight_of_a_coherent_menu_is_the_smallest_fired_prescale(self):
        fired = np.array([[1, 1, 0], [0, 1, 1], [0, 0, 1], [1, 1, 1]], bool)
        np.testing.assert_array_equal(1 / rate.kept_share(fired, 1 / np.array([2.0, 5.0, 10.0]), "coherent"), [2, 5, 10, 2])

    def test_large_prescales_keep_their_precision(self):
        got = rate.kept_share(np.ones((1, 2), bool), np.array([1e-9, 1e-9]), "independent-random")[0]
        self.assertTrue(math.isclose(got, float(1 - (1 - Fraction(1, 10 ** 9)) ** 2), rel_tol=1e-8))

    def test_uncertainty_is_the_root_of_the_sum_of_squared_weights(self):
        columns = {**event_columns({("loose",): 2, ("tight",): 1, ("loose", "tight"): 1}), "w": [0.5, 2.0, 3.0, 7.0], "size": [10.0, 20.0, 40.0, 5.0]}
        doc = menu_document(columns, prescales={"loose": 2, "tight": 4, "other": 1})
        doc["samples"][0]["weight_column"] = "w"
        doc["streams"]["main"] = {"column": "size"}
        stage = only_stage(doc)
        kept = [0.5 * 0.5, 2.0 * 0.5, 3.0 * 0.25, 7.0 * (1 - 0.5 * 0.75)]
        self.assertAlmostEqual(stage["or_rate_hz"], sum(kept) / 2.5, 14)
        self.assertAlmostEqual(stage["or_rate_uncertainty_hz"], math.sqrt(sum(k * k for k in kept)) / 2.5, 14)
        volume = [k * z for k, z in zip(kept, (10, 20, 40, 5))]
        self.assertAlmostEqual(stage["bandwidth_uncertainty_Bps"], math.sqrt(sum(v * v for v in volume)) / 2.5, 12)
        self.assertAlmostEqual(stage["overlap_matrix_hz"][0][1], 7 / 8 / 2.5, 14)
        self.assertAlmostEqual(stage["overlap_matrix_hz"][0][0], stage["paths"][0]["rate_hz"], 14)

    def test_faults_of_the_enumeration_are_caught(self):
        """unequal prescales handled as equal; streams not counted separately."""
        real = rate.read_prescales

        def equal(*args):
            shares = real(*args)
            return np.where(shares > 0, shares.max(), 0.0)
        with mock.patch.object(rate, "read_prescales", equal):
            self.assertLessEqual({("b", "predicted", "or"), ("c", "predicted", "or"), ("b", "recovered", "or"), ("c", "recovered", "or")}, enumeration_failures(rate))
        real_stage = rate.stage_acceptance

        def one_stream(bits, stage, *rest):  # an event counts once, with the size of its first stream
            out = real_stage(bits, stage, *rest)
            target = out["target"].copy()
            target[:, 1:] = 0
            return {**out, "target": target}
        with mock.patch.object(rate, "stage_acceptance", one_stream):
            self.assertEqual({f[0] for f in enumeration_failures(rate) if f[2] == "bandwidth"}, {"a", "b", "c", "e"})
        with mock.patch.object(rate, "sole_share", lambda fired, shares, model: np.where(fired, shares, 0.0)):
            self.assertTrue({f for f in enumeration_failures(rate) if f[2] == "unique"})


class SeededStageTests(unittest.TestCase):
    """A second stage behind prescaled seeds, against the enumeration of all decisions of both stages."""
    FIRST, SECOND = {"seed_a": 2, "seed_b": 5}, {"path_a": 4, "path_b": 1, "path_c": 10}
    SEEDS = {"path_a": ["seed_a"], "path_b": ["seed_a", "seed_b"], "path_c": []}

    def document(self, model, columns, first=None):
        doc = menu_document(columns, model=model, prescales={**(first or self.FIRST), **self.SECOND})
        doc["stages"] = [{"id": "hardware", "event_size": {"bytes": 1000}, "paths": [{"id": p, "streams": []} for p in self.FIRST]},
                         {"id": "software", "paths": [{"id": p, "streams": ["main"] + ["monitor"] * (p == "path_c"), "seeds": s} for p, s in self.SEEDS.items()]}]
        return doc

    def test_against_enumeration(self):
        generator = np.random.default_rng(5)
        names = [*self.FIRST, *self.SECOND]
        bits = generator.random((400, 5)) < 0.5
        columns = {n: bits[:, i].astype(int).tolist() for i, n in enumerate(names)}
        for model, first in itertools.product(("coherent", "independent-random"), (self.FIRST, {"seed_a": 1, "seed_b": 0}, {"seed_a": 1, "seed_b": 5})):
            with self.subTest(model=model, first=first):
                doc = self.document(model, columns, first)
                report = rate.trigger_rates(doc)
                stage = report["columns"][0]["stages"][1]
                total, volume, unique = Fraction(0), Fraction(0), dict.fromkeys(self.SECOND, Fraction(0))
                for row in bits.tolist():
                    fired = {n for n, f in zip(names, row) if f}
                    for (p1, open1), (p2, open2) in itertools.product(decisions(first, model), decisions(self.SECOND, model)):
                        kept = {p for p in fired & open2 if not self.SEEDS[p] or fired & open1 & set(self.SEEDS[p])}
                        total += p1 * p2 * bool(kept)
                        volume += p1 * p2 * (700 * bool(kept) + 30 * ("path_c" in kept))
                        if len(kept) == 1:
                            unique[next(iter(kept))] += p1 * p2
                self.assertTrue(math.isclose(stage["or_rate_hz"] * 2.5, total, rel_tol=TOLERANCE))
                self.assertTrue(math.isclose(stage["bandwidth_Bps"] * 2.5, volume, rel_tol=TOLERANCE))
                for row in stage["paths"]:
                    self.assertTrue(math.isclose(row["unique_rate_hz"] * 2.5, unique[row["path"]], rel_tol=1e-11, abs_tol=1e-12), row)
                self.assertEqual(contract_findings(report["rate_table"]), [])

    def test_too_many_outcomes_are_refused(self):
        paths = [f"p{i}" for i in range(20)]
        doc = menu_document({n: [1] for n in ["seed", *paths]}, prescales={"seed": 2, **dict.fromkeys(paths, 3)})
        doc["stages"] = [{"id": "hardware", "event_size": {"bytes": 1}, "paths": [{"id": "seed", "streams": []}]},
                         {"id": "software", "paths": [{"id": p, "streams": ["main"], "seeds": ["seed"]} for p in paths]}]
        code, report = run_cli(doc)
        self.assertEqual((code, report["status"], report["ok"]), (1, "refused", False))


def contract_findings(table):
    """Findings of `contracts/trigger_design.py rate-table` on a table."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "table.json"
        path.write_text(json.dumps(rate.plain(table)))
        run = subprocess.run([sys.executable, str(PLUGIN / "contracts/trigger_design.py"), "rate-table", str(path)], capture_output=True, text=True, timeout=120)
    report = json.loads(run.stdout)
    return report["findings"] or ([] if run.returncode == 0 else [run.returncode])


class ContractTests(unittest.TestCase):
    def test_written_tables_are_read_by_the_contract(self):
        columns = event_columns(POPULATION)
        for prescales, model in CASES.values():
            with self.subTest(model=model), tempfile.TemporaryDirectory() as folder:
                out = Path(folder) / "table.json"
                code, report = run_cli(menu_document(columns, prescales=prescales, model=model), "--table-out", str(out))
                self.assertEqual((code, report["ok"]), (0, True))
                self.assertEqual(json.loads(out.read_text()), report["rate_table"])
                run = subprocess.run([sys.executable, str(PLUGIN / "contracts/trigger_design.py"), "rate-table", str(out)], capture_output=True, text=True, timeout=120)
                self.assertEqual((run.returncode, json.loads(run.stdout)["findings"]), (0, []))

    def test_the_contract_rejects_the_sum_of_the_path_rates(self):
        table = rate.plain(rate.trigger_rates(menu_document(event_columns(POPULATION)))["rate_table"])
        self.assertEqual(contract_findings(table), [])
        table["entries"][0]["or_rate_hz"] *= 1.5
        self.assertTrue(contract_findings(table))

    def test_bits_after_the_prescales(self):
        prescales = {"loose": 2, "tight": 5, "other": 10}
        doc = menu_document(event_columns(POPULATION), {"trigger": "menu", "bits": "after-prescale", "prescales": prescales}, prescales)
        report = rate.trigger_rates(doc)
        self.assertEqual(report["rate_table"]["entries"][0]["table"]["prescale_state"], "after-prescale")
        self.assertAlmostEqual(report["columns"][0]["stages"][0]["or_rate_hz"], sum(POPULATION.values()) / 2.5, 9)
        self.assertEqual(contract_findings(report["rate_table"]), [])
        doc["columns"][0]["prescales"] = {**prescales, "other": 20}
        self.assertEqual(run_cli(doc)[0], 1)

    def test_nothing_fires(self):
        report = rate.trigger_rates(menu_document({p: [0, 0] for p in PATHS}))
        stage = report["columns"][0]["stages"][0]
        self.assertEqual((stage["or_rate_hz"], stage["or_rate_uncertainty_hz"], stage["bandwidth_uncertainty_Bps"]), (0.0, "unknown", "unknown"))
        self.assertEqual(contract_findings(report["rate_table"]), [])

    def test_a_path_that_is_off_has_the_rate_zero_exactly(self):
        stage = only_stage(menu_document(event_columns(POPULATION), prescales={"loose": 1, "tight": 0, "other": 1}))
        self.assertEqual([stage["paths"][1][k] for k in ("rate_hz", "uncertainty_hz", "unique_uncertainty_hz")], [0, 0, 0])

    def test_unknown_size(self):
        doc = menu_document(event_columns(POPULATION))
        doc["streams"]["monitor"] = "unknown"
        report = rate.trigger_rates(doc)
        self.assertEqual(report["columns"][0]["stages"][0]["bandwidth_Bps"], "unknown")
        self.assertNotIn("error", [f["severity"] for f in contract_findings(report["rate_table"])])

    def test_more_than_64_paths(self):
        names = [f"path_{i:03d}" for i in range(150)]
        bits = np.random.default_rng(3).random((500, 150)) < 0.01
        bits[0], bits[1] = False, False
        bits[0, 0], bits[1, 128] = True, True  # would be the same pattern in a mask of 64 bits
        doc = menu_document({n: bits[:, i] for i, n in enumerate(names)}, prescales=dict.fromkeys(names, 1), streams=dict.fromkeys(names, ["main"]))
        report = rate.trigger_rates(doc)
        self.assertAlmostEqual(report["columns"][0]["stages"][0]["or_rate_hz"], bits.any(axis=1).sum() / 2.5, 10)
        listed = [p["paths"] for p in report["rate_table"]["entries"][0]["table"]["patterns"]]
        self.assertIn(["path_000"], listed)
        self.assertIn(["path_128"], listed)
        self.assertEqual(contract_findings(report["rate_table"]), [])


class SampleTests(unittest.TestCase):
    def two_samples(self, **changes):
        doc = menu_document(event_columns(POPULATION))
        doc["samples"].append({**copy.deepcopy(doc["samples"][0]), "id": "sample_b", "live_time_s": 7.5, **changes})
        doc["columns"][0]["samples"] = ["sample_a", "sample_b"]
        return doc

    def test_samples_are_added_over_their_live_time(self):
        self.assertAlmostEqual(only_stage(self.two_samples())["or_rate_hz"], 2 * sum(POPULATION.values()) / 10.0, 9)

    def test_different_status_or_source_is_refused(self):
        for change in ({"status": ["observed"]}, {"status": ["synthetic", "preliminary"]}, {"source_class": "unbiased-stream"}):
            code, report = run_cli(self.two_samples(**change))
            self.assertEqual((code, report["status"], report["ok"]), (1, "refused", False), change)

    def test_labels_are_passed_on(self):
        doc = menu_document(event_columns(POPULATION))
        doc["samples"][0].update(status=["preliminary", "observed"])
        report = rate.trigger_rates(doc)
        self.assertEqual(set(report["rate_table"]["status"]), {"observed", "preliminary"})
        doc["samples"][0].update(status=["synthetic"], source_class="simulation")
        report = rate.trigger_rates(doc)
        self.assertEqual(report["rate_table"]["status"], ["synthetic", "provisional"])
        self.assertEqual(contract_findings(report["rate_table"]), [])

    def test_all_formats_agree(self):
        columns = event_columns(POPULATION)
        names = list(columns)
        expected = only_stage(menu_document(columns))["or_rate_hz"]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "e.csv").write_text("\n".join([",".join(names), *(",".join(map(str, r)) for r in zip(*columns.values()))]))
            (base / "t.csv").write_text("\n".join([",".join(names), *(",".join(str(bool(v)) for v in r) for r in zip(*columns.values()))]))
            (base / "e.json").write_text(json.dumps(columns))
            np.savez(base / "e.npz", **{k: np.array(v, bool) for k, v in columns.items()})
            (base / "e.root").write_bytes(b"root")
            for name in ("e.csv", "t.csv", "e.json", "e.npz"):
                doc = menu_document(columns)
                del doc["samples"][0]["events"]
                doc["samples"][0]["file"] = name
                self.assertEqual(rate.trigger_rates(doc, base)["columns"][0]["stages"][0]["or_rate_hz"], expected, name)
            doc["samples"][0].update(file="e.root", tree="events")
            (base / "menu.json").write_text(json.dumps(doc))
            with mock.patch.dict(sys.modules, {"uproot": None}), contextlib.redirect_stdout(io.StringIO()) as out:
                code = rate.main(["--input", str(base / "menu.json")])
            report = json.loads(out.getvalue())
            self.assertEqual((code, report["status"], report["ok"]), (3, "missing-dependency", False))
            self.assertIn("uproot", report["error"])
            doc["samples"] = [{**doc["samples"][0], "file": "e.csv"}, {**doc["samples"][0], "id": "again", "file": "e.csv"}]
            for sample in doc["samples"]:
                del sample["tree"]
            with self.assertRaisesRegex(rate.InputError, "count twice"):
                rate.trigger_rates(doc, base)

    @unittest.skipUnless(__import__("importlib").util.find_spec("uproot"), "uproot is not installed")
    def test_root_file(self):
        import uproot
        columns = event_columns(POPULATION)
        with tempfile.TemporaryDirectory() as folder:
            with uproot.recreate(Path(folder) / "e.root") as out:
                out["events"] = {k: np.array(v, np.int32) for k, v in columns.items()}
            doc = menu_document(columns)
            del doc["samples"][0]["events"]
            doc["samples"][0].update(file="e.root", tree="events")
            self.assertEqual(rate.trigger_rates(doc, folder)["columns"][0]["stages"][0]["or_rate_hz"], only_stage(menu_document(columns))["or_rate_hz"])


class ExtrapolationTests(unittest.TestCase):
    def document(self, counts, positions, form, live_time=10.0, **changes):
        """One path that fires counts[i] events at position i, with a second path in every tenth event."""
        doc = menu_document({}, prescales={"loose": 1, "tight": 1, "other": 1})
        doc["samples"] = [{"id": f"point_{i}", "status": ["synthetic"], "source_class": "zero-bias", "live_time_s": live_time, "weight_column": None,
                           "recording": {"trigger": "random", "prescale": 1},
                           "events": {"loose": np.ones(n), "tight": np.arange(n) % 10 == 0, "other": np.zeros(n)}} for i, n in enumerate(counts)]
        del doc["columns"][0]["samples"]
        doc["columns"][0]["extrapolation"] = {"variable": "intensity", "target": 20.0, "form": form,
                                              "points": [{"value": x, "samples": [f"point_{i}"]} for i, x in enumerate(positions)], **changes}
        return doc

    def test_exact_points_give_the_exact_value(self):
        for form, law in (("proportional", lambda x: 100 * x), ("quadratic-through-origin", lambda x: 100 * x + 10 * x * x),
                          ("linear-with-constant", lambda x: 500 + 100 * x), ("quadratic-with-constant", lambda x: 200 + 50 * x + 10 * x * x)):
            with self.subTest(form=form):
                positions = [2, 5, 10, 15]
                report = rate.trigger_rates(self.document([law(x) for x in positions], positions, form, alternatives=["quadratic-with-constant"]))
                stage = report["columns"][0]["stages"][0]
                self.assertTrue(math.isclose(stage["or_rate_hz"], law(20) / 10, rel_tol=1e-9), stage["or_rate_hz"])
                if report["rate_table"] is not None:
                    self.assertEqual(contract_findings(report["rate_table"]), [])

    def test_against_the_normal_equations(self):
        positions, counts = np.array([2.0, 5.0, 10.0, 15.0]), np.array([230, 610, 1950, 3900])
        fit = rate.extrapolate("quadratic-through-origin", positions, 20.0, counts / 10, np.sqrt(counts) / 10)
        design, fitted = np.stack([positions, positions ** 2], axis=1), counts / 10
        for _ in range(200):  # variances from the fitted rates, as for Poisson counts
            weight = 10 / fitted
            covariance = np.linalg.inv(design.T @ (design * weight[:, None]))
            parameters = covariance @ design.T @ (weight * counts / 10)
            fitted = design @ parameters
        self.assertAlmostEqual(fit["rate_hz"], float(np.array([20, 400]) @ parameters), 8)
        self.assertAlmostEqual(fit["chi_square"], float(np.sum((counts / 10 - fitted) ** 2 * weight)), 8)

    def test_bias_and_uncertainty_of_the_extrapolation(self):
        """1000 toys, seed 26122631: pull mean within 4 / sqrt(1000), mean variance ratio within 4 standard errors."""
        generator = np.random.default_rng(26122631)
        positions = np.array([3.0, 6.0, 10.0])
        mean = 20 * positions + 3 * positions ** 2
        counts = generator.poisson(mean, (1000, 3))
        fits = [rate.extrapolate("quadratic-through-origin", positions, 20.0, c.astype(float), np.sqrt(c)) for c in counts]
        values = np.array([f["rate_hz"] for f in fits])
        reported = np.array([np.sum(f["coefficients"] ** 2 * c) for f, c in zip(fits, counts)])
        exact = rate.fit_coefficients("quadratic-through-origin", positions, 20.0, mean)[0]
        variance = float(np.sum(exact ** 2 * mean))
        self.assertLess(abs(np.mean(values - 1600) / math.sqrt(variance)), 4 / math.sqrt(1000))
        self.assertLess(abs(np.mean(reported) / variance - 1), 4 * np.std(reported / variance) / math.sqrt(1000) + 0.01)
        self.assertLess(abs(np.var(values) / variance - 1), 4 * math.sqrt(2 / 1000))

    def test_uncertainty_of_the_form(self):
        positions, counts = [2, 5, 10], [200, 500, 1000]
        report = rate.trigger_rates(self.document(counts, positions, "proportional", alternatives=["quadratic-through-origin", "linear-with-constant"]))
        block = report["columns"][0]["stages"][0]["extrapolation"]
        self.assertAlmostEqual(block["form_relative_uncertainty"], 0.0, 9)
        self.assertGreater(block["relative_uncertainty"], 0)
        self.assertEqual(contract_findings(report["rate_table"]), [])
        silent = rate.trigger_rates(self.document(counts, positions, "proportional"))
        self.assertEqual(silent["columns"][0]["stages"][0]["extrapolation"]["relative_uncertainty"], "unknown")
        self.assertTrue(any("form" in w for w in silent["warnings"]))
        stated = rate.trigger_rates(self.document(counts, positions, "proportional", form_relative_uncertainty=0.2))
        self.assertAlmostEqual(stated["columns"][0]["stages"][0]["extrapolation"]["relative_uncertainty"], math.hypot(0.2, 1700 ** -0.5), 9)

    def test_wrong_form_and_impossible_fits(self):
        bent = rate.trigger_rates(self.document([400, 2500, 10000], [2, 5, 10], "proportional"))
        self.assertTrue(any("does not describe" in w for w in bent["warnings"]))
        for counts, positions, form in (([100], [2], "quadratic-through-origin"), ([100, 100], [2, 2], "linear-with-constant"), ([1000, 10], [2, 10], "quadratic-through-origin")):
            code, report = run_cli(rate.plain(self.document(counts, positions, form)))
            self.assertEqual((code, report["status"]), (1, "refused"), (counts, form))

    def test_a_negative_pattern_gives_no_table(self):
        doc = self.document([300, 1200, 3000], [2, 6, 10], "quadratic-through-origin")
        doc["samples"][0]["events"]["other"][:] = 1  # a pattern that exists only at the lowest point
        report = rate.trigger_rates(doc)
        self.assertIsNone(report["rate_table"])
        self.assertGreater(report["columns"][0]["stages"][0]["or_rate_hz"], 0)
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "table.json"
            code, written = run_cli(rate.plain(doc), "--table-out", str(out))
            self.assertEqual((code, written["ok"], out.exists()), (1, False, False))


class BudgetTests(unittest.TestCase):
    def judged(self, budget, **changes):
        doc = menu_document(event_columns(POPULATION), **changes)
        doc["stages"][0]["budget"] = budget
        return run_cli(doc)

    def test_headroom_decides(self):
        used = sum(POPULATION.values()) / 2.5  # 880 Hz
        for limit, code, holds in ((used / 0.8, 0, True), (used / 0.8 * 0.999, 1, False)):
            got, report = self.judged({"headroom": 0.2, "rate_hz": limit})
            self.assertEqual((got, report["ok"], report["budgets_hold"]), (code, code == 0, holds))
        entry = self.judged({"headroom": 0.0, "rate_hz": 1000.0})[1]["columns"][0]["stages"][0]["budget"]["rate_hz"]
        self.assertAlmostEqual(entry["margin_in_uncertainties"], (1000 - used) / (math.sqrt(2200) / 2.5), 9)

    def test_the_budget_uses_the_or_and_not_the_sum(self):
        stage = only_stage(menu_document(event_columns(POPULATION)))
        total = sum(p["rate_hz"] for p in stage["paths"])
        self.assertEqual(self.judged({"headroom": 0.0, "rate_hz": (total + stage["or_rate_hz"]) / 2})[0], 0)

    def test_unknown_limit_and_missing_numbers(self):
        self.assertEqual(self.judged({"headroom": 0.1, "bandwidth_Bps": "unknown"})[0], 3)
        for budget in ({"rate_hz": 5}, {"headroom": 0.1}, {"headroom": 0.1, "cpu_s_per_event": 1.0}, {"headroom": 1.5, "rate_hz": 1}, 3):
            self.assertEqual(self.judged(budget)[0], 2, budget)


class HostileInputTests(unittest.TestCase):
    def test_every_missing_key_is_an_error(self):
        base = menu_document(event_columns({("loose",): 3}))
        optional = {"column", "seeds"}
        for place in ((), ("streams",), ("stages", 0), ("stages", 0, "paths", 0), ("samples", 0), ("samples", 0, "recording"), ("samples", 0, "events"), ("columns", 0),
                      ("columns", 0, "prescales")):
            here = base
            for step in place:
                here = here[step]
            for key in set(here) - optional:
                doc = copy.deepcopy(base)
                target = doc
                for step in place:
                    target = target[step]
                del target[key]
                code, report = run_cli(doc)
                self.assertEqual((code, report["status"], report["ok"]), (2, "rejected", False), (place, key))

    def test_junk_never_gives_a_traceback(self):
        base = menu_document(event_columns({("loose",): 3}))
        junk = (None, True, "a", [], {}, -1, 0, 10 ** 400, float("nan"), float("inf"), [[1]], ["a"], {"a": 1}, 0.5)

        def places(value, path=()):
            found = [path] if path else []
            for key, item in (value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()):
                found += places(item, (*path, key))
            return found
        for path in places(base):
            for value in junk:
                doc = copy.deepcopy(base)
                here = doc
                for step in path[:-1]:
                    here = here[step]
                here[path[-1]] = value
                code, report = run_cli(doc)
                self.assertIn(code, (0, 1, 2), (path, value))
                self.assertEqual(report["ok"], code == 0)
        for raw in ("", "[]", "3", "{", "\x00", "[" * 100000):
            self.assertEqual(run_cli(None, raw=raw)[0], 2)

    def test_named_bad_values(self):
        def changed(path, value):
            doc = menu_document({**event_columns({("loose",): 3}), "w": [1.0, 2.0, 3.0], "size": [1.0, 2.0, 3.0]})
            doc["samples"][0]["weight_column"], doc["streams"]["main"] = "w", {"column": "size"}
            here = doc
            for step in path[:-1]:
                here = here[step]
            here[path[-1]] = value
            return run_cli(doc)
        events = ("samples", 0, "events")
        self.assertEqual(changed((*events, "w"), [1.0, 2.0, 3.0])[0], 0)
        for path, value in (((*events, "w"), [1.0, float("nan"), 1.0]), ((*events, "w"), [1.0, -2.0, 1.0]), ((*events, "w"), [1.0, 0.0, 1.0]), ((*events, "size"), [1.0, -2.0, 1.0]),
                            ((*events, "loose"), [1, 2, 0]), ((*events, "loose"), [1, 0]), ((*events, "loose"), []), (("samples", 0, "live_time_s"), 0), (("samples", 0, "live_time_s"), -3.0),
                            (("columns", 0, "prescales", "loose"), -1), (("columns", 0, "prescales", "loose"), 2.5), (("columns", 0, "prescales", "loose"), "unknown"),
                            (("samples", 0, "recording", "prescale"), 0), (("samples", 0, "status"), ["good"]), (("samples", 0, "source_class"), "unknown"),
                            (("streams", "main"), {"bytes": -1}), (("columns", 0, "samples"), ["other"]), (("samples", 0, "events"), {p: [] for p in (*PATHS, "w", "size")})):
            code, report = changed(path, value)
            self.assertEqual((code, report["status"]), (2, "rejected"), (path, value))

    def test_an_event_the_recording_menu_cannot_have_kept(self):
        recording = {"trigger": "menu", "bits": "raw", "prescales": {"loose": 0, "tight": 1, "other": 1}, "prescale_model": "coherent"}
        self.assertEqual(run_cli(menu_document(event_columns({("loose",): 1}), recording))[0], 2)

    def test_enhanced_bias_without_weights(self):
        doc = menu_document(event_columns({("loose",): 1}))
        doc["samples"][0]["source_class"] = "enhanced-bias-weighted"
        self.assertEqual(run_cli(doc)[0], 2)

    def test_the_tool_never_imports_adapters_or_evidence(self):
        text = SCRIPT.read_text()
        self.assertNotRegex(text, r"(import|from)\s+adapters|docs/dev|rate_gate_design")


class GateSmokeTests(unittest.TestCase):
    """The machinery of the registered toys on few toys; the gate is test_trigger_rate_gate.py."""

    def test_the_registered_generators_give_the_registered_moments(self):
        for number in (0, 1, 6, 7):
            check = registered_check(number)
            pull, ratio = run_check(rate, check, 100, 26122632 + number)
            self.assertLess(abs(pull), 4 / math.sqrt(100), check["name"])
            self.assertLess(abs(ratio - 1), 4.5 * check["s"] * math.sqrt(check["toys"] / 100), check["name"])

    def test_the_sum_of_the_paths_is_caught(self):
        check = registered_check(0)
        with faults(rate, "sum of the path rates instead of the OR"):
            pull, ratio = run_check(rate, check, 20, 26122640)
        low, high = variance_interval(check)
        self.assertGreater(abs(pull), 1.0)
        self.assertFalse(low <= ratio <= high)


if __name__ == "__main__":
    unittest.main()

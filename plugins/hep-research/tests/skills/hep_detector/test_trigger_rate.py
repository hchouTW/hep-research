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

from contracts.trigger_design import check_rate_table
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
                         {"id": "software", "paths": [{"id": p, "streams": ["main"] + ["monitor"] * (p == "path_c"), "seeds": s or "none"} for p, s in self.SEEDS.items()]}]
        doc["samples"][0]["recording"]["later_stage_bits"] = "every-event"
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

    def test_one_stage_stops_at_the_bound(self):
        self.assertEqual(len(rate.subset_shares(range(12), [0.5] * 12, "independent-random")), rate.MAX_OUTCOMES)
        with self.assertRaises(rate.Refusal):  # here, not only in kept_patterns after all patterns of the stage are listed
            rate.subset_shares(range(13), [0.5] * 13, "independent-random")

    def test_too_many_outcomes_are_refused(self):
        paths = [f"p{i}" for i in range(20)]
        doc = menu_document({n: [1] for n in ["seed", *paths]}, prescales={"seed": 2, **dict.fromkeys(paths, 3)})
        doc["stages"] = [{"id": "hardware", "event_size": {"bytes": 1}, "paths": [{"id": "seed", "streams": []}]},
                         {"id": "software", "paths": [{"id": p, "streams": ["main"], "seeds": ["seed"]} for p in paths]}]
        doc["samples"][0]["recording"]["later_stage_bits"] = "every-event"
        code, report = run_cli(doc)
        self.assertEqual((code, report["status"], report["ok"]), (1, "refused", False))

    def test_the_bound_on_the_kept_patterns(self):
        """found in review: no test noticed a bound of 512. Coherent prescales 1, 2, ..., n of a stage keep n patterns of its paths, independent ones 2^n:
        4096 patterns pass and 4097, or 8192 in one stage, are refused, with the numbers of the enumeration below it."""
        def kept(model, *sizes):
            paths = [{"seeds": []} for _ in range(sum(sizes))]
            chain, shares, start = [], [], 0
            for size in sizes:
                chain.append({"members": list(range(start, start + size))})
                shares += [1 / (n + 1) if model == "coherent" else 0.5 for n in range(size)]
                start += size
            return rate.kept_patterns(dict.fromkeys(range(start), True), chain, paths, np.array(shares), model, every_stage=True)
        for model, passes, refused in (("coherent", (16, 256), (17, 241)), ("independent-random", (12,), (13,)), ("independent-random", (6, 6), (6, 7))):
            with self.subTest(model=model, passes=passes):
                found = kept(model, *passes)
                self.assertEqual(len(found), 4096)
                self.assertAlmostEqual(sum(found.values()), 1.0, places=12)
                with self.assertRaisesRegex(rate.Refusal, "more than 4096 kept patterns"):
                    kept(model, *refused)
        for number, code in ((12, 0), (13, 1)):                # as a menu: seeds with prescale 2 before one path
            seeds = [f"s{i}" for i in range(number)]
            doc = menu_document({n: [1] for n in [*seeds, "last"]}, prescales={**dict.fromkeys(seeds, 2), "last": 1})
            doc["stages"] = [{"id": "hardware", "event_size": {"bytes": 1}, "paths": [{"id": p, "streams": []} for p in seeds]},
                             {"id": "software", "paths": [{"id": "last", "streams": ["main"], "seeds": seeds}]}]
            doc["samples"][0]["recording"]["later_stage_bits"] = "every-event"
            found, report = run_cli(doc)
            self.assertEqual(found, code, report)
            if not code:
                self.assertAlmostEqual(report["columns"][0]["stages"][1]["or_rate_hz"] * 2.5, 1 - 0.5 ** 12, places=12)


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
        doc = menu_document(event_columns(POPULATION), {"trigger": "menu", "bits": "after-prescale", "prescales": prescales, "prescale_model": "independent-random"}, prescales)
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
        for change in ({"status": ["observed"]}, {"status": ["synthetic", "preliminary"]}, {"source_class": "unbiased-stream", "recording": {"trigger": "random", "prescale": 1, "covers": "all"}}):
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

    def test_only_the_same_events_are_refused(self):
        """Runs x and y: 5 events in 4 s. Two trees of a file, and equal contents of two files, are two samples; one tree is not."""
        from scipy import stats  # noqa: F401  before sys.modules is patched
        runs = {"run1": {"a": np.array([1, 1, 0]), "b": np.array([0, 1, 1])}, "dir/run2": {"a": np.array([1, 0]), "b": np.array([1, 1])}, "copy": {"a": np.array([1, 1, 0]), "b": np.array([0, 1, 1])}}

        class Branches(dict):
            def arrays(self, names, library):
                return {n: self[n] for n in names}

        class File:
            __enter__ = lambda self: self  # noqa: E731
            __exit__ = lambda self, *error: None  # noqa: E731
            __getitem__ = lambda self, tree: Branches(runs[tree.split(";")[0]])  # noqa: E731

        def report(first, second):
            doc = menu_document({}, prescales={"a": 1, "b": 1}, streams={"a": ["main"], "b": ["main"]}, live_time=2.0)
            del doc["samples"][0]["events"]
            doc["samples"] = [{**doc["samples"][0], "id": name, **place} for name, place in (("x", first), ("y", second))]
            doc["columns"][0]["samples"] = ["x", "y"]
            return rate.trigger_rates(doc, folder)
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(sys.modules, {"uproot": mock.Mock(open=lambda path: File())}):
            base = Path(folder)
            (base / "f.root").write_bytes(b"root")
            for name in ("r1.csv", "r2.csv"):
                (base / name).write_text("a,b\n1,0\n0,1\n")
            (base / "link.csv").symlink_to(base / "r1.csv")
            two = report({"file": "f.root", "tree": "run1"}, {"file": "f.root", "tree": "dir/run2"})
            self.assertEqual((two["status"], two["columns"][0]["stages"][0]["or_rate_hz"]), ("ok", 5 / 4))
            self.assertFalse(any("equal contents" in w for w in two["warnings"]))
            for first, second, rate_hz in (({"file": "r1.csv"}, {"file": "r2.csv"}, 4 / 4), ({"file": "f.root", "tree": "run1"}, {"file": "f.root", "tree": "copy"}, 6 / 4)):
                equal = report(first, second)
                self.assertEqual((equal["status"], equal["columns"][0]["stages"][0]["or_rate_hz"]), ("ok", rate_hz))
                self.assertEqual(len([w for w in equal["warnings"] if "samples x and y have equal contents" in w]), 1)
            (base / "again.json").write_text(json.dumps({"a": [1, 0], "b": [0, 1]}))
            (base / "more.csv").write_text("a,b,c\n1,0,5\n0,1,5\n")
            for other in ("again.json", "more.csv"):  # a limit that the help states
                again = report({"file": "r1.csv"}, {"file": other})
                self.assertEqual((again["columns"][0]["stages"][0]["or_rate_hz"], [w for w in again["warnings"] if "equal contents" in w]), (4 / 4, []), other)
            text = " ".join(rate.__doc__.split())
            self.assertIn("A warning is given for a byte-for-byte copy of a file", text)
            self.assertIn("The same events saved again, in another format or with other columns are not noticed", text)
            for first, second in (({"file": "r1.csv"}, {"file": "r1.csv"}), ({"file": "r1.csv"}, {"file": "./r1.csv"}), ({"file": "r1.csv"}, {"file": "link.csv"}),
                                  ({"file": "f.root", "tree": "run1"}, {"file": "f.root", "tree": "run1"}), ({"file": "f.root", "tree": "run1"}, {"file": "f.root", "tree": "run1;1"})):
                with self.assertRaisesRegex(rate.InputError, "x and y read the same file.*count twice"):
                    report(first, second)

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
        for counts, positions, form in (([100], [2], "quadratic-through-origin"), ([100, 100], [2, 2], "linear-with-constant")):
            code, report = run_cli(rate.plain(self.document(counts, positions, form)))
            self.assertEqual((code, report["status"]), (1, "refused"), (counts, form))
        code, report = run_cli(rate.plain(self.document([1000, 10], [2, 10], "quadratic-through-origin")))
        self.assertEqual((code, report["ok"], report["columns"][0]["stages"][0]["or_rate_hz"]), (3, False, "unknown"))  # negative at the target

    def test_a_negative_pattern_gives_no_table(self):
        doc = self.document([280, 1320, 3000], [2, 6, 10], "quadratic-through-origin")
        doc["samples"][0]["events"]["other"][:9] = 1  # patterns with too few events for a test, at the lowest point only
        report = rate.trigger_rates(doc)
        self.assertIsNone(report["rate_table"])
        self.assertGreater(report["columns"][0]["stages"][0]["or_rate_hz"], 0)
        self.assertEqual(report["columns"][0]["stages"][0]["paths"][2]["rate_hz"], "unknown")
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


class SyntheticMenu:
    """A random menu with its own enumeration of what it keeps; nothing here comes from the tool."""

    def __init__(self, generator):
        self.stages, self.seeds, self.streams = [], {}, {}
        for s in range(int(generator.integers(1, 4))):
            members = [f"s{s}_p{i}" for i in range(int(generator.integers(1, 3 if s else 4)))]
            for path in members:
                before = [q for stage in self.stages for q in stage]
                draw = generator.random()
                self.seeds[path] = None if not s or draw < 0.15 else [] if draw < 0.4 else \
                    sorted(generator.choice(before, int(generator.integers(1, min(3, len(before)) + 1)), replace=False).tolist())
                self.streams[path] = [["main"], ["main", "monitor"], ["monitor"]][generator.integers(3)]
            self.stages.append(members)
        self.paths = [p for stage in self.stages for p in stage]
        self.always_with = {}
        if len(self.paths) > 1 and generator.random() < 0.5:
            first, second = generator.choice(self.paths, 2, replace=False).tolist()
            self.always_with[first] = [second]
        subsets = [frozenset(c) for n in range(len(self.paths) + 1) for c in itertools.combinations(self.paths, n)]
        self.patterns = [b for b in subsets if all(q in b for p, others in self.always_with.items() if p in b for q in others)]

    def stage_documents(self):
        out = []
        for s, members in enumerate(self.stages):
            out.append({"id": f"stage_{s}", "paths": [{"id": p, "streams": self.streams[p], **({"seeds": "none" if self.seeds[p] is None else self.seeds[p]} if s else {}),
                                                       **({"always_with": self.always_with[p]} if p in self.always_with else {})} for p in members]})
        return out

    def prescales(self, generator, last=None):
        members = [p for stage in self.stages[:None if last is None else last + 1] for p in stage]
        return {p: int(generator.choice([0, 1, 1, 2, 3])) for p in members}

    def outcomes(self, fired, prescales, model, last):
        """[(probability, paths that kept the event in the stages up to `last`)] over all decisions of these stages."""
        states = [(Fraction(1), frozenset())]
        for s, members in enumerate(self.stages[:last + 1]):
            following = {}
            for probability, kept in states:
                before = set(self.stages[s - 1]) if s else set()
                ready = {p for p in members if p in fired and (self.seeds[p] is None or kept & (set(self.seeds[p]) or before))}
                for share, open_paths in decisions({p: prescales[p] for p in members}, model):
                    key = kept | (ready & open_paths)
                    following[key] = following.get(key, 0) + probability * share
            states = [(v, k) for k, v in following.items()]
        return states


SIZES = {"main": 700, "monitor": 30}


def quantities(menu, stage, outcomes):
    """{quantity: expected value for one event} of a stage."""
    out = {}
    for probability, kept in outcomes:
        here = kept & set(menu.stages[stage])
        terms = {("or",): bool(here), **{("path", p): p in here for p in menu.stages[stage]}, **{("unique", p): here == {p} for p in menu.stages[stage]},
                 **{("stream", t): SIZES[t] * any(t in menu.streams[p] for p in here) for t in SIZES}}
        terms.update({("overlap", p, q): p in here and q in here for p in menu.stages[stage] for q in menu.stages[stage]})
        terms["bandwidth",] = sum(v for k, v in terms.items() if k[0] == "stream")
        for key, value in terms.items():
            out[key] = out.get(key, 0) + probability * value
    return out


def reported(stage):
    out = {("or",): stage["or_rate_hz"], ("bandwidth",): stage["bandwidth_Bps"]}
    ids = [p["path"] for p in stage["paths"]]
    out.update({("overlap", p, q): stage["overlap_matrix_hz"][i][j] for i, p in enumerate(ids) for j, q in enumerate(ids)})
    for row in stage["paths"]:
        out["path", row["path"]], out["unique", row["path"]] = row["rate_hz"], row["unique_rate_hz"]
    return {**out, **{("stream", k): v["bandwidth_Bps"] for k, v in stage["streams"].items()}}


class RecordingMenuTests(unittest.TestCase):
    """Random menus of one to three stages, recorded by other menus or by triggers that cover some paths, against the enumeration of every
    decision for every possible event. An event of chance K in the sample is entered once with the weight K, so that the sum is exact."""

    def sample(self, menu, name, rows, live_time, recording):
        events = {p: [int(p in fired) for fired, _ in rows] for p in menu.paths}
        return {"id": name, "status": ["synthetic"], "source_class": "unbiased-stream", "live_time_s": live_time, "weight_column": "weight", "recording": recording,
                "events": {**events, "weight": [float(w) * live_time for _, w in rows]}}

    def recorded(self, menu, generator, name, population):
        """(sample, events that it can hold)."""
        live_time = float(generator.uniform(0.5, 4))
        if generator.random() < 0.3:
            covers = "all" if generator.random() < 0.3 else sorted(generator.choice(menu.paths, int(generator.integers(1, len(menu.paths) + 1)), replace=False).tolist())
            d = int(generator.integers(1, 9))
            chance = {b: Fraction(1, d) * (covers == "all" or bool(b & set(covers))) for b in population}
            recording = {"trigger": "random", "prescale": d, "covers": covers}
        else:
            writer = int(generator.integers(len(menu.stages)))
            prescales, model = menu.prescales(generator, writer), rate.MODELS[generator.integers(2)]
            chance = {b: sum(p for p, kept in menu.outcomes(b, prescales, model, writer) if kept & set(menu.stages[writer])) for b in population}
            recording = {"trigger": "menu", "stage": f"stage_{writer}", "bits": "raw", "prescales": prescales, "prescale_model": model}
        if len(menu.stages) > 1:
            recording["later_stage_bits"] = "every-event"
        rows = [(b, chance[b] * n) for b, n in population.items() if chance[b]]
        return self.sample(menu, name, rows, live_time, recording), {b for b in population if chance[b]}

    def document(self, menu, samples, prescales, model):
        return {"table_id": "random", "streams": {k: {"bytes": v} for k, v in SIZES.items()}, "stages": menu.stage_documents(), "samples": samples,
                "columns": [{"id": "target", "samples": [s["id"] for s in samples], "prescales": prescales, "prescale_model": model}]}

    def test_known_exactly_when_the_samples_hold_it_and_then_right(self):
        generator, known, unknown = np.random.default_rng(26122641), 0, 0
        for trial in range(300):
            menu = SyntheticMenu(generator)
            population = {b: int(generator.integers(1, 50)) for b in menu.patterns}
            pairs = [self.recorded(menu, generator, f"sample_{i}", population) for i in range(int(generator.integers(1, 3)))]
            held = set.intersection(*(h for _, h in pairs))
            prescales, model = menu.prescales(generator), rate.MODELS[generator.integers(2)]
            report = rate.trigger_rates(self.document(menu, [s for s, _ in pairs], prescales, model))
            truth_held = True
            for s in range(len(menu.stages)):
                each = {b: quantities(menu, s, menu.outcomes(b, prescales, model, s)) for b in population}
                stage = report["columns"][0]["stages"][s]
                for key, value in reported(stage).items():
                    lost = any(each[b].get(key) for b in population if b not in held)
                    if key[0] == "path" and not any(each[b].get(key) for b in population):  # off, or behind seeds that are off
                        row = next(r for r in stage["paths"] if r["path"] == key[1])
                        self.assertEqual((row["rate_hz"], row["uncertainty_hz"], "upper_limit_95_hz" in row), (0, 0, False), (trial, s, key))
                    self.assertEqual(value == "unknown", lost, (trial, s, key, stage["unknown_because"]))
                    truth_held &= not lost
                    if lost:
                        unknown += 1
                    else:
                        known += 1
                        exact = float(sum(n * each[b].get(key, 0) for b, n in population.items()))
                        self.assertTrue(math.isclose(value, exact, rel_tol=1e-10, abs_tol=1e-10), (trial, s, key, value, exact))
            self.assertEqual(report["status"], "ok" if truth_held else "incomplete")
            findings = [f.severity for f in check_rate_table(rate.plain(report["rate_table"])).findings]
            self.assertEqual(set(findings), set() if truth_held else {"unresolved"}, trial)
        self.assertGreater(min(known, unknown), 500)

    def test_bits_after_the_prescales_give_the_writing_stage_only(self):
        generator = np.random.default_rng(26122642)
        for trial in range(100):
            menu = SyntheticMenu(generator)
            menu.always_with, writer = {}, int(generator.integers(len(menu.stages)))
            population = {b: int(generator.integers(1, 50)) for b in menu.patterns}
            prescales, model, rows = menu.prescales(generator), rate.MODELS[generator.integers(2)], []
            for b, n in population.items():
                rows += [(kept, p * n) for p, kept in menu.outcomes(b, prescales, model, writer) if kept & set(menu.stages[writer])]
            acting = {p: prescales[p] for stage in menu.stages[:writer + 1] for p in stage}
            recording = {"trigger": "menu", "stage": f"stage_{writer}", "bits": "after-prescale", "prescales": acting, "prescale_model": model}
            report = rate.trigger_rates(self.document(menu, [self.sample(menu, "kept", rows, 2.0, recording)], prescales, model))
            subsets = [frozenset(c) for n in range(len(menu.paths) + 1) for c in itertools.combinations(menu.paths, n)]
            for s, stage in enumerate(report["columns"][0]["stages"]):
                each = {b: quantities(menu, s, menu.outcomes(b, prescales, model, s)) for b in subsets}
                for key, value in reported(stage).items():
                    if s != writer:
                        self.assertEqual(value, "unknown" if any(each[b].get(key) for b in subsets) else 0, (trial, s, key))
                    else:
                        self.assertTrue(math.isclose(value, float(sum(n * each[b].get(key, 0) for b, n in population.items())), rel_tol=1e-10, abs_tol=1e-10), (trial, s, key))

    # ---- the inputs of the review
    def two_stages(self, events=50, **recording):
        doc = menu_document({"l1": [1] * events, "hlt": [1] * events}, {"trigger": "menu", "stage": "HLT", "bits": "raw", "prescales": {"l1": 10, "hlt": 1}, "prescale_model": "coherent",
                                                                        **({} if recording.get("bits") == "after-prescale" else {"later_stage_bits": "every-event"}), **recording}, {"l1": 10, "hlt": 1}, "coherent", live_time=1.0)
        doc["stages"] = [{"id": "L1", "event_size": {"bytes": 1}, "paths": [{"id": "l1", "streams": []}]}, {"id": "HLT", "paths": [{"id": "hlt", "streams": ["main"], "seeds": ["l1"]}]}]
        return doc

    def test_a_menu_with_two_stages_at_its_own_prescales(self):
        for change in ({}, {"bits": "after-prescale"}):
            first, second = rate.trigger_rates(self.two_stages(**change))["columns"][0]["stages"]
            self.assertAlmostEqual(second["or_rate_hz"], 50.0, 10)
            self.assertAlmostEqual(second["or_rate_uncertainty_hz"], math.sqrt(50), 10)
            self.assertEqual((first["or_rate_hz"], first["paths"][0]["unique_rate_hz"]), ("unknown", "unknown"))
            self.assertIn("stage other", first["unknown_because"]["or_rate_hz"])
        doc = self.two_stages()
        doc["columns"][0]["prescales"] = {"l1": 1, "hlt": 1}
        self.assertAlmostEqual(rate.trigger_rates(doc)["columns"][0]["stages"][1]["or_rate_hz"], 500.0, 9)
        written_first = self.two_stages(stage="L1", prescales={"l1": 10})
        first, second = rate.trigger_rates(written_first)["columns"][0]["stages"]
        self.assertAlmostEqual(first["or_rate_hz"], 50.0, 10)
        self.assertAlmostEqual(second["or_rate_hz"], 50.0, 10)

    def test_the_writing_stage_must_be_stated(self):
        doc = self.two_stages()
        del doc["samples"][0]["recording"]["stage"]
        self.assertEqual(run_cli(doc)[0], 2)
        self.assertEqual(run_cli(self.two_stages(stage="L1"))[0], 2)  # prescales of a stage that did not act
        doc = self.two_stages()
        del doc["stages"][1]["paths"][0]["seeds"]
        self.assertEqual(run_cli(doc)[0], 2)
        doc = self.two_stages()
        doc["columns"][0]["prescale_model"] = "independent-random"
        doc["samples"][0]["recording"]["bits"] = "after-prescale"
        del doc["samples"][0]["recording"]["later_stage_bits"]
        self.assertEqual(run_cli(doc)[0], 1)

    def test_paths_that_ran_behind_kept_seeds_only(self):
        """A 0 of hlt can then mean that it was not run, unless l1 kept every event it fired in."""
        doc = self.two_stages()
        del doc["samples"][0]["recording"]["later_stage_bits"]
        self.assertEqual(run_cli(doc)[0], 2)
        for l1, code in ((10, 1), (0, 1), (1, 0)):
            doc = self.two_stages(prescales={"l1": l1, "hlt": 1}, later_stage_bits="kept-seeds-only")
            if code:
                self.assertEqual((run_cli(doc)[0], run_cli(doc)[1]["status"]), (code, "refused"))
            else:
                self.assertAlmostEqual(rate.trigger_rates(doc)["columns"][0]["stages"][1]["or_rate_hz"], 5.0, 10)
        doc = self.two_stages()
        doc["samples"][0]["recording"] = {"trigger": "random", "prescale": 4, "later_stage_bits": "kept-seeds-only"}
        self.assertEqual(run_cli(doc)[1]["status"], "refused")

    def test_events_of_an_earlier_stage_only(self):
        """They cannot come from a menu that writes in the second stage, and add nothing to that stage in a random sample."""
        doc = self.two_stages()
        doc["samples"][0]["events"]["hlt"][0] = 0
        self.assertEqual(run_cli(doc)[0], 2)
        doc["samples"][0]["recording"] = {"trigger": "random", "prescale": 4, "later_stage_bits": "every-event"}
        first, second = rate.trigger_rates(doc)["columns"][0]["stages"]
        self.assertAlmostEqual(first["or_rate_hz"], 50 * 4 / 10, 10)
        self.assertAlmostEqual(second["or_rate_hz"], 49 * 4 / 10, 10)

    def test_a_path_that_was_off_while_recording(self):
        doc = menu_document({"a": [1, 1, 1], "b": [0, 1, 0]}, {"trigger": "menu", "bits": "raw", "prescales": {"a": 1, "b": 0}, "prescale_model": "coherent"}, {"a": 1, "b": 1},
                            streams={"a": ["main"], "b": ["monitor"]}, live_time=1.0)
        code, report = run_cli(doc)
        stage = report["columns"][0]["stages"][0]
        self.assertEqual((code, report["ok"], report["status"]), (3, False, "incomplete"))
        self.assertEqual([stage["or_rate_hz"], stage["bandwidth_Bps"], stage["streams"]["monitor"]["bandwidth_Bps"], stage["paths"][1]["rate_hz"], stage["paths"][1]["unique_rate_hz"]], ["unknown"] * 5)
        self.assertEqual((stage["paths"][0]["rate_hz"], stage["paths"][0]["unique_rate_hz"], stage["streams"]["main"]["bandwidth_Bps"]), (3.0, 2.0, 2100.0))
        self.assertEqual({f["severity"] for f in contract_findings(report["rate_table"])}, {"unresolved"})
        doc["stages"][0]["paths"][1]["always_with"] = ["a"]  # declared: b adds nothing that a would not record
        self.assertEqual(only_stage(doc)["paths"][1]["rate_hz"], 1.0)
        doc["samples"][0]["events"]["a"][1] = 0  # and the events contradict it
        self.assertEqual(run_cli(doc)[0], 2)

    def test_triggers_that_miss_events_say_what_they_cover(self):
        columns = event_columns(POPULATION)
        for source, recording in (("unbiased-stream", {"trigger": "random", "prescale": 1}), ("enhanced-bias-weighted", {"trigger": "weights"})):
            doc = menu_document({**columns, "w": [1.0] * len(columns["loose"])}, dict(recording))
            doc["samples"][0].update(source_class=source, weight_column="w")
            self.assertEqual(run_cli(doc)[0], 2)
            doc["samples"][0]["recording"]["covers"] = ["loose", "tight"]
            stage = only_stage(doc)
            self.assertEqual((stage["or_rate_hz"], stage["paths"][2]["rate_hz"]), ("unknown", "unknown"))
            self.assertAlmostEqual(stage["paths"][0]["rate_hz"], 1400 / 2.5, 9)
            doc["samples"][0]["recording"]["covers"] = "all"
            self.assertAlmostEqual(only_stage(doc)["or_rate_hz"], 2200 / 2.5, 9)

    def test_random_prescale_is_undone(self):
        doc = menu_document(event_columns(POPULATION), {"trigger": "random", "prescale": 7})
        self.assertAlmostEqual(only_stage(doc)["or_rate_hz"], 7 * 2200 / 2.5, 8)
        self.assertAlmostEqual(only_stage(doc)["or_rate_uncertainty_hz"], 7 * math.sqrt(2200) / 2.5, 8)


class ZeroEventTests(unittest.TestCase):
    def test_a_limit_is_not_shown_to_hold_without_events(self):
        doc = menu_document({p: [0] * 5 for p in PATHS}, {"trigger": "random", "prescale": 1000}, live_time=1e-3)
        doc["stages"][0]["budget"] = {"headroom": 0.1, "rate_hz": 10.0}
        code, report = run_cli(doc)
        stage = report["columns"][0]["stages"][0]
        self.assertEqual((code, report["ok"], stage["budget"]["rate_hz"]["holds"], report["budgets_hold"]), (3, False, "unknown", "unknown"))
        self.assertAlmostEqual(stage["or_rate_upper_limit_95_hz"], -math.log(0.05) * 1e6, 3)
        self.assertEqual(stage["budget"]["rate_hz"]["upper_limit_95"], stage["or_rate_upper_limit_95_hz"])

    def test_upper_limits(self):
        """Exact Poisson: the limit on the rate of events before the prescale, times the largest share of an event."""
        doc = menu_document({"loose": [1, 0], "tight": [0, 0], "other": [0, 0]}, {"trigger": "random", "prescale": 4}, {"loose": 1, "tight": 5, "other": 0}, live_time=2.0)
        doc["samples"].append({**copy.deepcopy(doc["samples"][0]), "id": "empty_run", "live_time_s": 6.0, "recording": {"trigger": "random", "prescale": 2}, "events": {p: [] for p in PATHS}})
        doc["columns"][0]["samples"].append("empty_run")
        report = rate.trigger_rates(doc)
        stage = report["columns"][0]["stages"][0]
        loose, tight, other = stage["paths"]
        self.assertAlmostEqual(tight["upper_limit_95_hz"], -math.log(0.05) / (2 / 4 + 6 / 2) / 5, 12)
        self.assertEqual((loose["rate_hz"], tight["rate_hz"], tight["uncertainty_hz"], other["uncertainty_hz"]), (4 / 8, 0, "unknown", 0))
        self.assertNotIn("upper_limit_95_hz", loose)
        self.assertNotIn("upper_limit_95_hz", other)
        self.assertAlmostEqual(stage["streams"]["main"]["bandwidth_Bps"], 350, 9)
        self.assertTrue(any("tight" in w and "upper limit" in w for w in report["warnings"]))

    def test_limits_against_the_enumeration_of_all_events(self):
        """Random menus without events, recorded by random menus with raw bits. The limit is -ln(0.05)/T times the largest kept share of any possible event, over its chance
        to be recorded; it is given exactly when that chance is the same for all events that can be recorded."""
        generator, given, withheld, below_own = np.random.default_rng(26122682), 0, 0, 0
        for trial in range(150):
            menu, model = SyntheticMenu(generator), rate.MODELS[generator.integers(2)]
            writer, recording_model, d = int(generator.integers(len(menu.stages))), rate.MODELS[generator.integers(2)], int(generator.integers(1, 4))
            recorded = {p: d if s == writer else 1 for s in range(writer + 1) for p in menu.stages[s]} if trial % 2 else menu.prescales(generator, writer)
            chances = {sum(p for p, kept in menu.outcomes(b, recorded, recording_model, writer) if kept & set(menu.stages[writer])) for b in menu.patterns} - {0}
            recording = {"trigger": "menu", "stage": f"stage_{writer}", "bits": "raw", "prescales": recorded, "prescale_model": recording_model,
                         **({"later_stage_bits": "every-event"} if len(menu.stages) > 1 else {})}
            sample = {"id": "none", "status": ["synthetic"], "source_class": "zero-bias", "live_time_s": 2.0, "weight_column": None, "recording": recording, "events": {p: [] for p in menu.paths}}
            prescales = menu.prescales(generator)
            stages = rate.trigger_rates({"table_id": "none", "streams": {k: {"bytes": v} for k, v in SIZES.items()}, "stages": menu.stage_documents(), "samples": [sample],
                                         "columns": [{"id": "target", "samples": ["none"], "prescales": prescales, "prescale_model": model}]})["columns"][0]["stages"]
            for s, stage in enumerate(stages):
                each = [quantities(menu, s, menu.outcomes(b, prescales, model, s)) for b in menu.patterns]
                limits = {("or",): stage.get("or_rate_upper_limit_95_hz"), ("bandwidth",): stage.get("bandwidth_upper_limit_95_Bps"),
                          **{("stream", k): v.get("bandwidth_upper_limit_95_Bps") for k, v in stage["streams"].items()},
                          **{("path", p["path"]): p.get("upper_limit_95_hz") for p in stage["paths"]}, **{("unique", p["path"]): p.get("unique_upper_limit_95_hz") for p in stage["paths"]}}
                for key, limit in limits.items():
                    if limit is None:  # off, or not held by the sample
                        continue
                    self.assertEqual(limit == "unknown", len(chances) != 1, (trial, s, key, chances))
                    if limit == "unknown":
                        withheld += 1
                        continue
                    given += 1
                    exact = -math.log(0.05) / 2 / float(next(iter(chances))) * float(max(e.get(key, 0) for e in each))
                    self.assertGreaterEqual(limit, exact * (1 - 1e-12), (trial, s, key))
                    if key[0] not in ("unique", "bandwidth"):  # for these two only a bound is used
                        self.assertTrue(math.isclose(limit, exact, rel_tol=1e-12), (trial, s, key, limit, exact))
                    below_own += key[0] == "path" and limit < 0.99 * -math.log(0.05) / 2 / float(next(iter(chances))) / prescales[key[1]]
        self.assertGreater(min(given, withheld, below_own), 20)

    def test_the_limit_behind_prescaled_seeds(self):
        """The input of the review, 0.01498 Hz in both stages; two seeds with prescale 2 keep 3/4 when both fire, not 1/2; and 13 of them, too many to enumerate."""
        def limits(seeds, paths, prescales):
            doc = menu_document({p: [0] * 5 for p in prescales}, {"trigger": "random", "prescale": 1, "later_stage_bits": "every-event"}, prescales, live_time=2.0)
            doc["stages"] = [{"id": "L1", "event_size": {"bytes": 1}, "paths": [{"id": p, "streams": []} for p in seeds]},
                             {"id": "HLT", "paths": [{"id": p, "streams": ["main"], "seeds": s} for p, s in paths.items()]}]
            stages = rate.trigger_rates(doc)["columns"][0]["stages"]
            return [s["or_rate_upper_limit_95_hz"] * 2 / -math.log(0.05) for s in stages] + [p["upper_limit_95_hz"] * 2 / -math.log(0.05) for p in stages[1]["paths"]]
        np.testing.assert_allclose(limits(["l1"], {"hlt": ["l1"]}, {"l1": 100, "hlt": 1}), [0.01, 0.01, 0.01], rtol=1e-12)
        np.testing.assert_allclose(limits(["s", "t"], {"hlt": ["s", "t"]}, {"s": 2, "t": 2, "hlt": 1}), [0.75, 0.75, 0.75], rtol=1e-12)
        many = [f"s{i}" for i in range(13)]
        found = limits(many, {"h": many, "k": ["s0"]}, {**dict.fromkeys(many, 2), "h": 3, "k": 5})
        np.testing.assert_allclose(found, [1 - 0.5 ** 13, 1 / 3 + 1 / 10, 1 / 3, 1 / 10], rtol=1e-12)

    def test_the_limit_of_bits_taken_after_the_prescales(self):
        """Such bits hold the prescale already: the limit is -ln(0.05)/T and not that over the prescale. Raw bits have the prescale in the limit."""
        for bits, share in (("after-prescale", 1), ("raw", 1 / 4)):
            recording = {"trigger": "menu", "bits": bits, "prescales": {"a": 4}, "prescale_model": "coherent"}
            if bits == "raw":
                recording = {"trigger": "random", "prescale": 1}
            stage = only_stage(menu_document({"a": []}, recording, {"a": 4}, "coherent", 2.0, {"a": ["main"]}))
            expected = -math.log(0.05) / 2.0 * share
            for found in (stage["or_rate_upper_limit_95_hz"], stage["paths"][0]["upper_limit_95_hz"], stage["paths"][0]["unique_upper_limit_95_hz"], stage["bandwidth_upper_limit_95_Bps"] / STREAMS["main"]):
                self.assertAlmostEqual(found, expected, delta=1e-12, msg=bits)

    def test_the_limit_behind_two_stages_of_prescaled_seeds_stops_early(self):
        """found in review: 10 and 10 prescaled paths before a stage without events gave 2^20 patterns, 28 s and 850 MB, before the bound was used"""
        first, second = [f"a{i}" for i in range(10)], [f"b{i}" for i in range(10)]
        columns = {**{p: [int(i in (0, 1)), 0] for i, p in enumerate(first)}, **{p: [int(i == 0), 0] for i, p in enumerate(second)}, "last": [0, 0]}
        doc = menu_document(columns, {"trigger": "random", "prescale": 1, "later_stage_bits": "every-event"}, {**dict.fromkeys([*first, *second], 2), "last": 3}, live_time=2.0)
        doc["stages"] = [{"id": "one", "event_size": {"bytes": 1}, "paths": [{"id": p, "streams": []} for p in first]},
                         {"id": "two", "event_size": {"bytes": 1}, "paths": [{"id": p, "streams": [], "seeds": []} for p in second]},
                         {"id": "three", "paths": [{"id": "last", "streams": ["main"], "seeds": []}]}]
        sizes = []
        original = rate.subset_shares

        def counted(*arguments):
            found = original(*arguments)
            sizes.append(len(found))
            return found
        with mock.patch.object(rate, "subset_shares", counted):
            stage = rate.trigger_rates(doc)["columns"][0]["stages"][2]
        self.assertAlmostEqual(stage["or_rate_upper_limit_95_hz"], -math.log(0.05) / 2.0 / 3, delta=1e-12)  # the bound: the prescale of the last path alone
        self.assertLess(sum(sizes), 100_000)

    def test_a_recording_menu_gives_a_limit_only_with_one_weight(self):
        for prescales, model, weight in (((1, 1), "independent-random", 1), ((4, 4), "coherent", 4), ((4, 0), "independent-random", 4), ((4, 4), "independent-random", None), ((1, 2), "coherent", 1)):  # the last: b never fires without a, which keeps every event
            recording = {"trigger": "menu", "bits": "raw", "prescales": dict(zip("ab", prescales)), "prescale_model": model}
            doc = menu_document({"a": [1, 1], "b": [0, 0]}, recording, {"a": 1, "b": 1}, streams={"a": ["main"], "b": ["main"]}, live_time=2.0)
            doc["stages"][0]["paths"][1]["always_with"] = ["a"]  # so that b is known also where it was off
            limit = only_stage(doc)["paths"][1]["upper_limit_95_hz"]
            self.assertEqual(limit if weight is None else round(limit, 12), "unknown" if weight is None else round(-math.log(0.05) * weight / 2, 12), (prescales, model))

    def test_unequal_weights_give_no_limit(self):
        doc = menu_document({**{p: [0] for p in PATHS}, "w": [2.0]})
        doc["samples"][0]["weight_column"] = "w"
        self.assertEqual(only_stage(doc)["or_rate_upper_limit_95_hz"], "unknown")

    def test_an_empty_run_counts_its_live_time(self):
        doc = menu_document({p: [1, 1] for p in PATHS}, live_time=1.0)
        doc["samples"].append({**copy.deepcopy(doc["samples"][0]), "id": "empty_run", "events": {p: [] for p in PATHS}})
        doc["columns"][0]["samples"].append("empty_run")
        self.assertEqual(only_stage(doc)["or_rate_hz"], 1.0)
        doc["columns"][0]["samples"] = ["empty_run"]
        report = rate.trigger_rates(doc)
        self.assertEqual(report["columns"][0]["stages"][0]["or_rate_hz"], 0)
        self.assertEqual(contract_findings(report["rate_table"]), [])


class ExtrapolatedSignTests(unittest.TestCase):
    """Counts 20 x + 3 x^2 at x = 3, 6, 10; path b fires, with large events, at x = 3 only."""

    def document(self, form="quadratic-through-origin", **changes):
        samples = []
        for x in (3, 6, 10):
            n = 20 * x + 3 * x * x
            large = np.arange(n) < (40 if x == 3 else 0)
            samples.append({"id": f"x{x}", "status": ["synthetic"], "source_class": "zero-bias", "live_time_s": 1.0, "weight_column": None, "recording": {"trigger": "random", "prescale": 1},
                            "events": {"a": [1] * n, "b": large.astype(int).tolist(), "size": np.where(large, 1e5, 100.0).tolist()}})
        return {"table_id": "bent", "streams": {"main": {"column": "size"}}, "samples": samples,
                "stages": [{"id": "stage", "budget": {"headroom": 0.0, "rate_hz": 2000.0, "bandwidth_Bps": 1e6}, "paths": [{"id": "a", "streams": ["main"]}, {"id": "b", "streams": ["main"]}]}],
                "columns": [{"id": "target", "prescales": {"a": 1, "b": 1}, "prescale_model": "coherent",
                             "extrapolation": {"variable": "x", "target": 20, "form": form, "points": [{"value": x, "samples": [f"x{x}"]} for x in (3, 6, 10)], **changes}}]}

    def test_negative_values_are_unknown(self):
        code, report = run_cli(self.document(alternatives=["quadratic-with-constant"]))
        stage = report["columns"][0]["stages"][0]
        self.assertEqual((code, report["ok"], report["budgets_hold"]), (3, False, "unknown"))
        self.assertAlmostEqual(stage["or_rate_hz"], 1600.0, 6)
        self.assertEqual([stage["bandwidth_Bps"], stage["streams"]["main"]["bandwidth_Bps"], stage["paths"][1]["rate_hz"], stage["bandwidth_uncertainty_Bps"]], ["unknown"] * 4)
        self.assertEqual((stage["budget"]["rate_hz"]["holds"], stage["budget"]["bandwidth_Bps"]["holds"]), ("unknown", "unknown"))
        self.assertIn("negative", stage["unknown_because"]["bandwidth_Bps"])
        self.assertFalse(any("not affected" in w for w in report["warnings"]))
        self.assertEqual({p["rate_hz"] for p in report["rate_table"]["entries"][0]["table"]["patterns"] if "b" in p["paths"]}, {"unknown"})  # contradicted by the points

    def test_a_negative_pattern_behind_positive_totals(self):
        """The events that fire all three paths exist at the lowest point only: no pair, path or total is negative, but the report is not ok."""
        doc = self.document()
        doc["stages"][0]["paths"].append({"id": "c", "streams": ["main"]})
        del doc["stages"][0]["budget"]
        doc["columns"][0]["prescales"]["c"] = 1
        for sample in doc["samples"]:
            n = len(sample["events"]["a"])
            kinds = [(1, 1, 1) if sample["id"] == "x3" and i < 5 else [(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0), (1, 0, 1), (0, 1, 1)][i % 6] for i in range(n)]
            sample["events"] = {**dict(zip("abc", map(list, zip(*kinds)))), "size": [100.0] * n}
        report = rate.trigger_rates(doc)
        self.assertEqual(report["columns"][0]["stages"][0]["unknown_because"], {})
        self.assertEqual((report["status"], report["rate_table"]), ("incomplete", None))
        self.assertTrue(any("makes a pattern negative" in w for w in report["warnings"]))

    def test_one_stage_without_events_does_not_stop_the_others(self):
        doc = self.document()
        doc["stages"][0]["budget"] = {"headroom": 0.0, "rate_hz": 1e6}
        doc["stages"].append({"id": "empty", "paths": [{"id": "never", "streams": ["main"], "seeds": []}], "budget": {"headroom": 0.0, "rate_hz": 1.0}})
        doc["columns"][0]["prescales"]["never"] = 1
        for sample in doc["samples"]:
            sample["recording"]["later_stage_bits"] = "every-event"
            sample["events"]["never"] = [0] * len(sample["events"]["a"])
        code, report = run_cli(doc)
        first, second = report["columns"][0]["stages"]
        self.assertGreater(first["or_rate_hz"], 0)
        self.assertEqual((code, second["or_rate_hz"], second["budget"]["rate_hz"]["holds"]), (3, "unknown", "unknown"))
        self.assertEqual({f["severity"] for f in contract_findings(report["rate_table"])}, {"unresolved"})

    def test_a_point_that_does_not_cover_a_path(self):
        doc = self.document(form="proportional")
        doc["samples"][1]["recording"] = {"trigger": "menu", "bits": "raw", "prescales": {"a": 0, "b": 1}, "prescale_model": "coherent"}
        doc["samples"][1]["events"]["b"] = doc["samples"][1]["events"]["a"]
        stage = rate.trigger_rates(doc)["columns"][0]["stages"][0]
        self.assertEqual((stage["or_rate_hz"], stage["paths"][0]["rate_hz"]), ("unknown", "unknown"))

    def test_exact_uncertainties_at_the_target(self):
        """Two points and two parameters: the coefficients are those of the interpolation, one of them negative."""
        doc = self.document(alternatives=["proportional", "linear-with-constant"])
        doc["columns"][0]["extrapolation"]["points"] = [{"value": 3, "samples": ["x3"]}, {"value": 10, "samples": ["x10", "x6"]}]
        doc["samples"][2]["live_time_s"] = 3.0
        for sample in doc["samples"]:
            sample["events"]["b"] = [0] * len(sample["events"]["a"])
            sample["events"]["size"] = [10.0] * len(sample["events"]["a"])
        doc["stages"][0]["budget"] = {"headroom": 0.0, "rate_hz": 2000.0}
        low, high = 87.0, (500 + 228) / 4.0
        first, second = 20 * (20 - 10) / (3 * (3 - 10)), 20 * (20 - 3) / (10 * (10 - 3))
        stage = rate.trigger_rates(doc)["columns"][0]["stages"][0]
        value, spread = first * low + second * high, math.sqrt(first ** 2 * low + second ** 2 * high / 4.0)
        self.assertAlmostEqual(stage["or_rate_hz"], value, 7)
        self.assertAlmostEqual(stage["or_rate_uncertainty_hz"], spread, 7)
        self.assertAlmostEqual(stage["paths"][0]["uncertainty_hz"], spread, 7)
        self.assertAlmostEqual(stage["bandwidth_uncertainty_Bps"], 10 * spread, 6)
        block = stage["extrapolation"]
        self.assertAlmostEqual(block["statistical_relative_uncertainty"], spread / value, 10)
        self.assertEqual(rate.trigger_rates(doc)["columns"][0]["live_time_s"], 1 + 1 + 3)
        largest = max(abs(v / value - 1) for v in block["alternatives_hz"].values())
        self.assertEqual(len(block["alternatives_hz"]), 2)
        self.assertAlmostEqual(block["form_relative_uncertainty"], largest, 10)
        self.assertGreater(largest, 1.1 * min(abs(v / value - 1) for v in block["alternatives_hz"].values()))
        self.assertAlmostEqual(stage["budget"]["rate_hz"]["margin_in_uncertainties"], (2000 - value) / math.hypot(spread, largest * value), 8)


class ScalingTests(unittest.TestCase):
    """A quantity that does not follow the form of the OR rate is found by its own values at the points."""

    def document(self, first, second, size, positions=(10, 20, 40), form="proportional", target=60.0, budget=None, **changes):
        """Path a fires first(x) and path b second(x) events in 10 s, never together; size(x) bytes."""
        samples = []
        for x in positions:
            a, b = round(first(x)), round(second(x))
            samples.append({"id": f"x{x}", "status": ["synthetic"], "source_class": "zero-bias", "live_time_s": 10.0, "weight_column": None, "recording": {"trigger": "random", "prescale": 1},
                            "events": {"a": [1] * a + [0] * b, "b": [0] * a + [1] * b, "size": [size(x)] * (a + b)}})
        stage = {"id": "stage", "paths": [{"id": "a", "streams": ["main"]}, {"id": "b", "streams": ["main"]}], **({"budget": budget} if budget else {})}
        return {"table_id": "scaling", "streams": {"main": {"column": "size"}}, "stages": [stage], "samples": samples,
                "columns": [{"id": "target", "prescales": {"a": 1, "b": 1}, "prescale_model": "coherent",
                             "extrapolation": {"variable": "x", "target": target, "form": form, "points": [{"value": x, "samples": [f"x{x}"]} for x in positions], **changes}}]}

    def result(self, doc):
        report = rate.plain(rate.trigger_rates(doc))
        return report, report["columns"][0]["stages"][0]

    def test_event_size_that_grows_with_the_condition(self):
        """The input of the second review: the true bandwidth at 60 is 3.6036e7 B/s, the coefficients of the OR rate give half of it."""
        budget = {"headroom": 0.1, "bandwidth_Bps": 3e7, "rate_hz": 1e4}
        doc = self.document(lambda x: 100 * x, lambda x: x / 10, lambda x: 1000 * x, budget=budget, alternatives=["linear-with-constant"])
        code, report = run_cli(doc)
        stage = report["columns"][0]["stages"][0]
        self.assertEqual((code, report["ok"], report["budgets_hold"]), (3, False, "unknown"))
        self.assertEqual([stage["bandwidth_Bps"], stage["bandwidth_uncertainty_Bps"], stage["streams"]["main"]["bandwidth_Bps"], stage["budget"]["bandwidth_Bps"]["holds"]], ["unknown"] * 4)
        self.assertAlmostEqual(stage["or_rate_hz"], 600.6, 9)
        self.assertIs(stage["budget"]["rate_hz"]["holds"], True)
        for pattern in report["rate_table"]["entries"][0]["table"]["patterns"]:
            self.assertEqual((pattern["bandwidth_Bps"], pattern["stream_bandwidth_Bps"]), ("unknown", {"main": "unknown"}))
        self.assertEqual({f["severity"] for f in contract_findings(report["rate_table"])}, {"unresolved"})
        doc["columns"][0]["extrapolation"]["form"] = "quadratic-through-origin"  # holds both dependences
        self.assertAlmostEqual(self.result(doc)[1]["bandwidth_Bps"] / 3.6036e7, 1, 9)

    def test_a_path_that_grows_faster(self):
        """The other input of the review, 60 Hz where the points say 160 Hz: path b is unknown, also as a sum over the rate table."""
        doc = self.document(lambda x: 1000 * x, lambda x: x * x / 4, lambda x: 10.0, target=80.0)
        report, stage = self.result(doc)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual([stage["paths"][1][k] for k in ("rate_hz", "uncertainty_hz", "unique_rate_hz", "effective_events")] + [stage["overlap_matrix_hz"][1][1]], ["unknown"] * 5)
        self.assertAlmostEqual(stage["paths"][0]["rate_hz"], 8000, 8)
        self.assertEqual({p["paths"][0]: p["rate_hz"] == "unknown" for p in report["rate_table"]["entries"][0]["table"]["patterns"]}, {"a": False, "b": True})
        self.assertEqual({f["severity"] for f in contract_findings(report["rate_table"])}, {"unresolved"})
        self.assertAlmostEqual(stage["extrapolation"]["scaling"]["possible_shift"]["or_rate_hz"], 100, 6)
        used = stage["or_rate_hz"]
        for limit, holds in ((used + 50, "unknown"), (used + 150, True), (used - 50, "unknown"), (used - 150, False)):
            doc["stages"][0]["budget"] = {"headroom": 0.0, "rate_hz": limit}
            self.assertEqual(self.result(doc)[1]["budget"]["rate_hz"]["holds"], holds, limit - used)
        doc["columns"][0]["prescales"]["b"] = 4  # a quarter of path b, and of its shift
        self.assertAlmostEqual(self.result(doc)[1]["extrapolation"]["scaling"]["possible_shift"]["or_rate_hz"], 25, 2)

    def patterns_document(self, laws, size, **changes):
        """laws: {paths that fire together: number of events at x}."""
        ids = sorted({p for fired in laws for p in fired})
        doc = self.document(lambda x: 0, lambda x: 0, size, **changes)
        doc["stages"][0]["paths"] = [{"id": p, "streams": ["main"]} for p in ids]
        doc["columns"][0]["prescales"] = dict.fromkeys(ids, 1)
        for sample in doc["samples"]:
            x = int(sample["id"][1:])
            rows = [fired for fired, law in laws.items() for _ in range(round(law(x)))]
            sample["events"] = {**{p: [int(p in fired) for fired in rows] for p in ids}, "size": [size(x)] * len(rows)}
        return doc

    def test_a_total_off_its_form_leaves_no_parts_in_the_table(self):
        """30 paths of 7 events in 10 streams: none is contradicted alone, but the bandwidth of all is, and must not follow from the parts."""
        doc = self.patterns_document({(f"p{i:02d}",): lambda x: x / 10 for i in range(30)}, lambda x: 1000.0 * x)
        doc["streams"] = {f"s{i}": {"column": "size"} for i in range(10)}
        for i, path in enumerate(doc["stages"][0]["paths"]):
            path["streams"] = [f"s{i % 10}"]
        report, stage = self.result(doc)
        verdicts = {k: v["verdict"] for k, v in stage["extrapolation"]["scaling"]["quantities"].items()}
        self.assertEqual((verdicts["bandwidth_Bps"], verdicts["streams.s0.bandwidth_Bps"]), ("contradicted", "not-tested"))
        self.assertEqual({stage["bandwidth_Bps"], *(v["bandwidth_Bps"] for v in stage["streams"].values())}, {"unknown"})
        self.assertIn("streams.s0.bandwidth_Bps", stage["unknown_because"])
        patterns = report["rate_table"]["entries"][0]["table"]["patterns"]
        self.assertEqual({v for p in patterns for v in (p["bandwidth_Bps"], *p["stream_bandwidth_Bps"].values())}, {"unknown"})
        self.assertNotIn("unknown", [p["rate_hz"] for p in patterns])

    def test_a_pattern_that_grows_faster_behind_good_paths(self):
        doc = self.patterns_document({("a",): lambda x: 1000 * x, ("b",): lambda x: 1000 * x, ("a", "b", "c"): lambda x: 1000 * x, ("a", "b"): lambda x: x * x / 4}, lambda x: 10.0)
        report, stage = self.result(doc)
        self.assertNotIn("unknown", [p[k] for p in stage["paths"] for k in ("rate_hz", "unique_rate_hz")] + [v for row in stage["overlap_matrix_hz"] for v in row])
        self.assertEqual([p["paths"] for p in report["rate_table"]["entries"][0]["table"]["patterns"] if p["rate_hz"] == "unknown"], [["a", "b"]])
        self.assertEqual(report["status"], "incomplete")
        self.assertIn("rate table: a+b rate_hz", stage["unknown_because"])

    def test_the_p_value_is_shared_between_the_tests(self):
        """Tested here: OR rate and bandwidth; rate and bandwidth of a and of b."""
        limits = self.result(self.document(lambda x: 1000 * x, lambda x: 25 * x, lambda x: 10.0))[1]["extrapolation"]["scaling"]["p_value_limits"]
        self.assertEqual(limits, {"totals": 0.01 / 2, "others": 0.01 / 4})

    def test_an_or_rate_off_its_form_is_unknown(self):
        report, stage = self.result(self.document(lambda x: x * x, lambda x: 0, lambda x: 10.0, budget={"headroom": 0.0, "rate_hz": 1e6}))
        self.assertEqual([stage["or_rate_hz"], stage["paths"][0]["rate_hz"], stage["budget"]["rate_hz"]["holds"], stage["extrapolation"]["relative_uncertainty"]], ["unknown"] * 4)
        self.assertEqual({p["rate_hz"] for p in report["rate_table"]["entries"][0]["table"]["patterns"] if p["paths"] == ["a"]}, {"unknown"})

    def test_too_little_power_is_said(self):
        """1, 2, 4 events, and as many points as parameters: the value stays, but nothing calls its scaling confirmed."""
        report, stage = self.result(self.document(lambda x: 100 * x, lambda x: x / 10, lambda x: 10.0))
        verdicts = {k: v["verdict"] for k, v in stage["extrapolation"]["scaling"]["quantities"].items()}
        self.assertEqual((verdicts["or_rate_hz"], verdicts["paths.a.rate_hz"], verdicts["paths.b.rate_hz"]), ("supported", "supported", "not-tested"))
        self.assertAlmostEqual(stage["paths"][1]["rate_hz"], 0.6, 9)
        self.assertTrue(any("only assumed, for paths.b.rate_hz" in w for w in report["warnings"]))
        self.assertIn("only assumed", report["rate_table"]["notes"])
        doc = self.document(lambda x: 100 * x, lambda x: x, lambda x: 10.0, positions=(10, 40), form="linear-with-constant", budget={"headroom": 0.0, "rate_hz": 1e6})
        report, stage = self.result(doc)
        self.assertEqual({v["verdict"] for v in stage["extrapolation"]["scaling"]["quantities"].values()}, {"not-tested"})
        self.assertEqual((report["status"], stage["budget"]["rate_hz"]["holds"]), ("incomplete", "unknown"))
        close = self.result(self.document(lambda x: 100 * x, lambda x: x, lambda x: 10.0, positions=(10, 11, 12)))[1]
        self.assertEqual(close["extrapolation"]["scaling"]["quantities"]["or_rate_hz"]["verdict"], "not-tested")

    def test_chi_square_and_power_by_hand(self):
        """Proportional form, Poisson counts n at x: the fit is sum(n)/sum(x)."""
        x, n = np.array([10.0, 20.0, 40.0]), np.array([44.0, 95.0, 211.0])
        fitted = x * n.sum() / x.sum()
        verdicts, p_values, powers = rate.scaling_verdicts("proportional", x.tolist(), 60.0, n[None], np.sqrt(n)[None], np.array([0.01]))
        from scipy import stats
        self.assertAlmostEqual(p_values[0], stats.chi2.sf(np.sum((n - fitted) ** 2 / fitted), 2), 9)
        other = x ** 2 * n.sum() / np.sum(x ** 2)
        shifts = [np.sum((o - fitted) ** 2 / fitted) for o in (other, np.full(3, n.sum() / 3))]
        self.assertAlmostEqual(powers[0], min(stats.ncx2.sf(stats.chi2.isf(0.01, 2), 2, v) for v in shifts), 9)
        self.assertEqual(verdicts, ["supported"])
        few = np.array([[3.0, 1.0, 0.0, 12.0]])  # the fit is negative at 30: the variance there is that of one event, not 0
        self.assertGreater(rate.scaling_verdicts("quadratic-through-origin", [10.0, 20.0, 30.0, 40.0], 60.0, few, np.sqrt(few), np.array([0.005]))[1][0], 1e-3)
        for second, expected in ((200.0, "contradicted"), (101.0, "not-tested")):  # two points at the same x can only disagree
            row = np.array([[100.0, second, 300.0]])
            self.assertEqual(rate.scaling_verdicts("linear-with-constant", [10.0, 10.0, 20.0], 60.0, row, np.sqrt(row), np.array([0.005]))[0], [expected])

    def test_false_alarms_and_power(self):
        """4000 toys, seed 26122672: a correct form is contradicted no more often than the stated p-value allows, wrong ones are found."""
        generator, x = np.random.default_rng(26122672), np.array([10.0, 20.0, 40.0])

        def share(shape, events, form="proportional") -> float:
            counts = generator.poisson(events * shape / shape.sum(), (4000, 3)).astype(float)
            counts = counts[counts.sum(axis=1) >= 10]
            verdicts = rate.scaling_verdicts(form, x.tolist(), 60.0, counts, np.sqrt(counts), np.full(len(counts), 0.01))[0]
            return verdicts.count("contradicted") / 4000
        for events in (15, 100, 2000):
            self.assertLess(share(x, events), 0.01 + 4 * math.sqrt(0.01 / 4000))
            self.assertLess(share(x, events, "quadratic-through-origin"), 0.01 + 4 * math.sqrt(0.01 / 4000))  # fitted values near or below 0
        self.assertGreater(share(x ** 2, 525), 0.99)

    def test_one_verdict_for_equal_quantities(self):
        """One path, one stream: OR, path and unique rate are the same numbers, so they are known or unknown together."""
        doc = self.document(lambda x: 4 * x + x * x / 20, lambda x: 0, lambda x: 10.0)
        doc["stages"][0]["paths"].pop()
        del doc["columns"][0]["prescales"]["b"]
        for first in np.linspace(0.02, 0.4, 20):
            for sample in doc["samples"]:
                x = float(sample["id"][1:])
                n = round(20 * x + first * x * x)
                sample["events"] = {"a": [1] * n, "size": [10.0] * n}
            _, stage = self.result(doc)
            row = stage["paths"][0]
            self.assertEqual(len({v == "unknown" for v in (stage["or_rate_hz"], row["rate_hz"], row["unique_rate_hz"], stage["overlap_matrix_hz"][0][0])}), 1)
            self.assertEqual(stage["bandwidth_Bps"] == "unknown", stage["streams"]["main"]["bandwidth_Bps"] == "unknown")

    def test_a_point_without_beam(self):
        """5 events in 5 s at 0 and 50 at 20: 1 + 40 * 9/20 = 19 Hz at 40."""
        doc = self.document(lambda x: 5 + 45 * x / 20, lambda x: 0, lambda x: 10.0, positions=(0, 20), form="linear-with-constant", target=40.0, alternatives=["proportional"])
        for sample in doc["samples"]:
            sample["live_time_s"] = 5.0
        report, stage = self.result(doc)
        self.assertAlmostEqual(stage["or_rate_hz"], 19, 9)
        self.assertIn("proportional", stage["extrapolation"]["alternatives_not_possible"])
        doc["columns"][0]["extrapolation"].update(form="proportional", alternatives=[])
        self.assertEqual(run_cli(doc)[0], 2)

    def test_form_uncertainty_of_the_bandwidth_is_its_own(self):
        """Size 10 + x with a form that holds it: the alternative without a square is far off for the bandwidth and exact for the rate."""
        doc = self.document(lambda x: 100 * x, lambda x: 0, lambda x: 10.0 + x, form="quadratic-through-origin", alternatives=["proportional"], positions=(5, 10, 20, 40),
                            budget={"headroom": 0.0, "bandwidth_Bps": 1e6})
        _, stage = self.result(doc)
        block, volumes = stage["extrapolation"], [10 * x * (10 + x) for x in (5, 10, 20, 40)]
        self.assertAlmostEqual(block["form_relative_uncertainty"], 0, 9)
        self.assertAlmostEqual(block["bandwidth_form_relative_uncertainty"], abs(60 * sum(volumes) / 75 / (600 * 70) - 1), 9)  # equal scale: sum over sum
        margin = (1e6 - 600 * 70) / math.hypot(stage["bandwidth_uncertainty_Bps"], block["bandwidth_form_relative_uncertainty"] * 600 * 70)
        self.assertAlmostEqual(stage["budget"]["bandwidth_Bps"]["margin_in_uncertainties"], margin, 6)

    def test_pooled_samples_that_disagree(self):
        """The same menu recorded with prescale 10, stated as 1 for the second run: the mean is given, with a warning."""
        columns = {p: [1] * 300 for p in PATHS}
        for second, warned in ((30, True), (220, True), (290, False)):  # p = 4.5e-4 for 220
            doc = menu_document(columns, live_time=1.0)
            doc["samples"].append({**copy.deepcopy(doc["samples"][0]), "id": "second_run", "events": {p: [1] * second for p in PATHS}})
            doc["columns"][0]["samples"].append("second_run")
            report = rate.trigger_rates(doc)
            self.assertEqual(any("do not agree on or_rate_hz" in w for w in report["warnings"]), warned)


class SeedsOffTests(unittest.TestCase):
    def test_the_spread_of_an_overlap_behind_a_prescaled_seed(self):
        """9 events that fire all, kept by both paths with the probability 1/2 * 1/3 each: sum 9/6, spread sqrt(9)/6."""
        doc = menu_document({p: [1] * 9 for p in ("s", "a", "b")}, {"trigger": "random", "prescale": 1, "later_stage_bits": "every-event"}, {"s": 2, "a": 3, "b": 1}, live_time=1.0)
        doc["stages"] = [{"id": "L1", "event_size": {"bytes": 1}, "paths": [{"id": "s", "streams": []}]}, {"id": "H", "paths": [{"id": p, "streams": ["main"], "seeds": ["s"]} for p in "ab"]}]
        menu = rate.read_menu(doc)
        estimate = rate.stage_estimate([rate.read_sample(doc["samples"][0], menu, ".", 0)], [1.0], menu["stages"][1], menu, np.array([1 / 2, 1 / 3, 1.0]), "independent-random")
        self.assertAlmostEqual(estimate["overlap_matrix_hz"][0][1], 9 / 6, 12)
        self.assertAlmostEqual(estimate["spreads"]["overlaps"][0, 1], 3 / 6, 12)

    def test_a_path_with_all_its_seeds_off_has_the_rate_zero(self):
        doc = menu_document({"a": [1, 0], "b": [1, 1], "ha": [1, 1]}, {"trigger": "random", "prescale": 1, "later_stage_bits": "every-event"}, {"a": 0, "b": 1, "ha": 1}, live_time=10.0)
        doc["stages"] = [{"id": "L1", "event_size": {"bytes": 1}, "paths": [{"id": "a", "streams": []}, {"id": "b", "streams": []}]},
                         {"id": "H", "budget": {"headroom": 0.1, "rate_hz": 100.0}, "paths": [{"id": "ha", "streams": ["main"], "seeds": ["a"]}]}]
        report = rate.plain(rate.trigger_rates(doc))
        stage = report["columns"][0]["stages"][1]
        self.assertEqual((report["status"], stage["or_rate_hz"], stage["or_rate_uncertainty_hz"], stage["budget"]["rate_hz"]["holds"]), ("ok", 0, 0, True))
        self.assertNotIn("or_rate_upper_limit_95_hz", stage)
        self.assertFalse(any("not zero" in w for w in report["warnings"]))
        self.assertFalse([f for f in contract_findings(report["rate_table"]) if f["severity"] == "error"])


class ExactCaseTests(unittest.TestCase):
    def test_unique_uncertainty_streams_and_coherent_overlap(self):
        stage = only_stage(menu_document(event_columns(POPULATION), prescales={"loose": 2, "tight": 5, "other": 10}, model="coherent"))
        # unique share of loose: 1/2 alone, 1/2 - 1/5 with tight, 1/2 - 1/10 with other, 1/2 - 1/5 with both
        squares = 400 * 0.5 ** 2 + 300 * 0.3 ** 2 + 100 * 0.4 ** 2 + 600 * 0.3 ** 2
        self.assertAlmostEqual(stage["paths"][0]["unique_uncertainty_hz"], math.sqrt(squares) / 2.5, 10)
        self.assertAlmostEqual(stage["overlap_matrix_hz"][0][1], (300 + 600) / 5 / 2.5, 10)
        self.assertAlmostEqual(stage["streams"]["monitor"]["bandwidth_Bps"], 30 * 1300 / 10 / 2.5, 8)
        self.assertAlmostEqual(stage["streams"]["monitor"]["bandwidth_uncertainty_Bps"], 30 * math.sqrt(1300) / 10 / 2.5, 8)

    def test_a_bandwidth_budget(self):
        doc = menu_document(event_columns(POPULATION))
        used = (2200 * 700 + 1300 * 30) / 2.5
        for limit, headroom, holds in ((used * 1.01, 0.0, True), (used * 0.99, 0.0, False), (used / 0.75 * 1.01, 0.25, True), (used / 0.75 * 0.99, 0.25, False)):
            doc["stages"][0]["budget"] = {"headroom": headroom, "bandwidth_Bps": limit}
            entry = only_stage(doc)["budget"]["bandwidth_Bps"]
            self.assertEqual((entry["holds"], round(entry["used"], 6)), (holds, round(used, 6)))
        spread = math.sqrt(900 * 700 ** 2 + 1300 * 730 ** 2) / 2.5
        self.assertAlmostEqual(entry["margin_in_uncertainties"], (used * 0.99 - used) / spread, 8)

    def test_few_effective_events_are_flagged(self):
        for n, flagged in ((9, True), (10, False)):
            report = rate.trigger_rates(menu_document({p: [1] * n for p in PATHS}))
            self.assertEqual(any("effective events" in w for w in report["warnings"]), flagged)

    def test_large_independent_prescales_pass_the_contract(self):
        for d in (10 ** 7, 10 ** 8, 10 ** 10, 10 ** 15):
            report = rate.trigger_rates(menu_document({"a": [1] * 50, "b": [1] * 50}, prescales={"a": d, "b": d - 1}, streams={"a": ["main"], "b": ["main"]}, live_time=1.0))
            exact = 50 * (1 - (1 - Fraction(1, d)) * (1 - Fraction(1, d - 1)))
            self.assertTrue(math.isclose(report["columns"][0]["stages"][0]["or_rate_hz"], exact, rel_tol=1e-14))
            self.assertEqual(contract_findings(report["rate_table"]), [])

    def test_every_path_has_a_pattern(self):
        """An inline table of a design must hold every path of its stage, also one without events."""
        report = rate.trigger_rates(menu_document({"loose": [1], "tight": [0], "other": [0]}))
        self.assertIn({"paths": ["tight"], "rate_hz": 0.0, "bandwidth_Bps": 0.0, "stream_bandwidth_Bps": {"main": 0.0}}, report["rate_table"]["entries"][0]["table"]["patterns"])


class HostileInputTests(unittest.TestCase):
    def test_every_missing_key_is_an_error(self):
        base = menu_document(event_columns({("loose",): 3}))
        optional = {"column", "seeds"}  # not in the document, or not needed in a first stage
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
                            (("streams", "main"), {"bytes": -1}), (("columns", 0, "samples"), ["other"])):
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

"""Task g4sim-digi WP3: condition snapshots in g4sim_digi. Python resolves the snapshot into a side table
(g4sim_simcal_eval.conditions_table: per event its IOV segment, per (segment, volume, channel) the gain, threshold and
dead flag) and replaces `conditions` in the canonical job by the marker conditions_table {id, cells, bytes}; g4sim_digi
reads the table with --conditions and parses no snapshot and no event time. Against digitize.digitize (coupling g4sim)
and coupled_digitize (coupling quantile, the hybrid of WP1b): gain factors, threshold overrides, dead channels (their
photoelectrons and charge kept, code None), an IOV change mid-run, event times above 2^53, events without bin rows never
looked up; no-iov and a missing event time re-raised from the Python reference with C++ not run; the marker's checks in
the binary (missing, foreign, truncated table; a table without the marker); a dead channel that fails as an alive one;
an int gain with a channel total above 2^53 (digitizer_divergence), and a gain_factor "2" (refused with an int gain,
TypeError with a float one). Builds the binary into a temporary folder; skipped without a C++17 compiler. Synthetic."""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "adapters" / "geant4" / "assets"))

import g4sim_digi_support as GS  # noqa: E402
import g4sim_simcal_eval as E  # noqa: E402
import test_g4sim_digi_equiv as EQ  # noqa: E402  (its grid helpers; its test class is not collected from here)
from core.simcal import design_g4sim as DG  # noqa: E402
from core.simulation import conditions, digitize  # noqa: E402

T0 = 2 ** 60 + 12345                      # epoch ns above 2^53: C++ never sees it
SPLIT = T0 + 1000                         # the IOV changes here, mid-run
COUPLINGS = {"g4sim": lambda job, rows: digitize.digitize(job, rows)[0], "quantile": E.coupled_digitize}


def snapshot(rows_a: list, rows_b: list, defaults: dict | None = None) -> dict:
    return {"schema": conditions.SCHEMA, "readout": "bar", "defaults": {"gain_factor": 1.0} if defaults is None else defaults,
            "iovs": [{"start_ns": T0, "end_ns": SPLIT, "rows": rows_a}, {"start_ns": SPLIT, "end_ns": T0 + 10 ** 9, "rows": rows_b}]}


def cell(volume: int, channel: int, **values) -> dict:
    return {"cell": {"volume": volume, "channel": channel}, **values}


def conditioned(job: dict, rows: list, snap: dict, early=(0, 1, 2)) -> dict:
    """The job with the snapshot; events in `early` before the split, the others after; an extra event without bin
    rows whose time no IOV covers (looked up, it would raise no-iov)."""
    events = sorted({r[0] for r in rows})
    times = {str(e): T0 + 7 if e in early else SPLIT + e for e in events}
    times["9999"] = 5
    return {**job, "conditions": snap, "event_time_ns": times}


def rich(job: dict) -> dict:
    """Gain factors (float and int), threshold overrides (float and int), dead channels, differing per IOV."""
    a = [cell(3, 0, gain_factor=1.7), cell(3, 1, threshold=0.0, dead=True), cell(17, 2, gain_factor=2, threshold=4),
         cell(17, 3, dead=True, gain_factor=0.5), cell(3, 3, threshold=1e300)]
    b = [cell(3, 0, gain_factor=0.25, dead=True), cell(17, 1, threshold=0.5), cell(3, 2, gain_factor=1)]
    return snapshot(a, b, {"gain_factor": 1.0, "threshold": 1.5})


def run_cpp(job: dict, rows: list, coupling: str, program) -> list:
    return E.digitize_with_g4sim_digi(job, rows, coupling, binary=str(program))


@unittest.skipUnless(GS.COMPILER, "no C++ compiler")
class Conditions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.program = GS.build(cls.folder)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def assert_same(self, job: dict, rows: list) -> dict:
        out = {}
        for coupling, reference in COUPLINGS.items():
            expected = reference(copy.deepcopy(job), rows)
            got = run_cpp(copy.deepcopy(job), rows, coupling, self.program)
            self.assertEqual(GS.exact(got), GS.exact(expected), coupling)
            self.assertEqual([type(r[5]) for r in got], [type(r[5]) for r in expected])
            out[coupling] = got
        return out

    def assert_reraised(self, job: dict, rows: list) -> None:
        """The side table's build raises: the reference's exception is re-raised and g4sim_digi never runs."""
        for coupling, reference in COUPLINGS.items():
            with self.assertRaises(Exception) as want:
                reference(copy.deepcopy(job), rows)
            with mock.patch.object(E.subprocess, "run") as run, self.assertRaises(Exception) as got:
                run_cpp(copy.deepcopy(job), rows, coupling, self.program)
            run.assert_not_called()
            self.assertIs(type(got.exception), type(want.exception), coupling)
            self.assertEqual(getattr(got.exception, "code", None), getattr(want.exception, "code", None))

    def assert_code(self, job: dict, rows: list, code: str, ran: bool = True) -> None:
        for coupling in COUPLINGS:
            with mock.patch.object(E.subprocess, "run", wraps=E.subprocess.run) as run, self.assertRaises(DG.CheckError) as cm:
                run_cpp(copy.deepcopy(job), rows, coupling, self.program)
            self.assertEqual(cm.exception.code, code, coupling)
            self.assertEqual(run.called, ran, coupling)

    # identical results
    def test_gain_factors_overrides_dead_channels_and_an_iov_change(self):
        rows = EQ.bin_rows(8, 900)
        job = conditioned(GS.base_job(seed=901), rows, rich(GS.base_job()))
        out = self.assert_same(job, rows)
        plain = digitize.digitize(GS.base_job(seed=901), rows)[0]
        dead = [(r, p) for r, p in zip(out["g4sim"], plain) if r[5] is None and p[5] is not None]
        self.assertTrue(dead)
        self.assertTrue(all(r[3] == p[3] for r, p in zip(out["g4sim"], plain)))      # photoelectrons unchanged
        self.assertNotEqual(GS.exact(out["g4sim"]), GS.exact(plain))
        for r, p in zip(out["g4sim"], plain):                    # (3, 1) before the split: dead, gain unchanged
            if r[0] in (0, 1, 2) and (r[1], r[2]) == (3, 1):
                self.assertEqual((r[4], r[5]), (p[4], None))     # charge kept, code None

    def test_int_gain_and_threshold_types_and_defaults(self):
        rows = EQ.bin_rows(5, 910)
        for gain, defaults in ((3, {"gain_factor": 1}), (2.5, {"gain_factor": 2}), (1, {"gain_factor": 1.25, "threshold": 0}),
                               (10 ** 6, {})):
            job = GS.base_job(seed=911)
            job["sensor"] = {**job["sensor"], "gain": gain}
            self.assert_same(conditioned(job, rows, snapshot([cell(3, 1, gain_factor=3)], [], defaults)), rows)

    def test_events_without_bin_rows_are_not_looked_up(self):
        rows = EQ.bin_rows(3, 920)
        job = conditioned(GS.base_job(seed=921), rows, rich(GS.base_job()))
        job["event_time_ns"]["4242"] = "not a time"                                  # would raise TypeError if compared
        self.assert_same(job, rows)
        marker, text = E.conditions_table(job, rows)
        events = [line.split(",")[1] for line in text.splitlines()[1:] if line.startswith("e,")]
        self.assertEqual(sorted(events, key=int), sorted({str(r[0]) for r in rows}, key=int))
        self.assertNotIn(str(T0), text)                                              # no time reaches C++
        self.assertEqual(marker["bytes"], len(text))
        self.assertEqual(marker["cells"], sum(line.startswith("c,") for line in text.splitlines()))

    def test_the_canonical_job_carries_the_marker_not_the_snapshot(self):
        rows = EQ.bin_rows(2, 930)
        job = conditioned(GS.base_job(seed=931), rows, rich(GS.base_job()))
        seen = []
        real = E.subprocess.run

        def spy(command, **kw):
            seen.append(json.loads(Path(command[command.index("--conditions") + 2]).read_text()))
            return real(command, **kw)
        with mock.patch.object(E.subprocess, "run", spy):
            run_cpp(job, rows, "g4sim", self.program)
        doc = seen[0]
        self.assertNotIn("conditions", doc)
        self.assertNotIn("event_time_ns", doc)
        self.assertRegex(doc["conditions_table"]["id"], "^[0-9a-f]{32}$")
        self.assertIn("keys", doc)

    def test_a_larger_grid_with_conditions(self):
        import random
        chooser = random.Random(940)
        for case in range(6):
            channels = chooser.randint(1, 5)
            job = GS.base_job(seed=941 + case, channels=channels, yield_relative_width=chooser.choice((0.0, 0.1)))
            rows = EQ.bin_rows(10, 950 + case)
            a = [cell(chooser.choice((3, 17)), chooser.randrange(channels), gain_factor=chooser.uniform(0.2, 3),
                      threshold=chooser.choice((0.0, 1.0, 3)), dead=chooser.random() < 0.3) for _ in range(3)]
            uniq = list({(c["cell"]["volume"], c["cell"]["channel"]): c for c in a}.values())
            self.assert_same(conditioned(job, rows, snapshot(uniq, uniq[:1]), early=range(0, 10, 2)), rows)

    # the side table's build raises: Python's exception, C++ not run
    def test_no_iov_and_a_missing_event_time(self):
        rows = EQ.bin_rows(4, 960)
        job = conditioned(GS.base_job(seed=961), rows, rich(GS.base_job()))
        no_iov = copy.deepcopy(job)
        no_iov["event_time_ns"]["2"] = T0 - 1
        self.assert_reraised(no_iov, rows)
        missing = copy.deepcopy(job)
        del missing["event_time_ns"]["1"]
        self.assert_reraised(missing, rows)

    def test_gain_factor_string(self):
        rows = EQ.bin_rows(2, 970)
        job = GS.base_job(seed=971)
        job["sensor"] = {**job["sensor"], "gain": 3}                                  # 3 * "2" is "222": refused
        self.assert_code(conditioned(job, rows, snapshot([], [], {"gain_factor": "2"})), rows,
                         "evaluator.digitizer_ineligible", ran=False)
        job["sensor"] = {**job["sensor"], "gain": 1.5}                                # 1.5 * "2" raises TypeError
        self.assert_reraised(conditioned(job, rows, snapshot([], [], {"gain_factor": "2"})), rows)
        for gain, bad in ((1.0, float("nan")), (1.0, float("inf")), (3, 2 ** 53), (1e300, 1e10)):   # not finite, int beyond 2^53
            job = GS.base_job(seed=972)
            job["sensor"] = {**job["sensor"], "gain": gain}
            self.assert_code(conditioned(job, rows, snapshot([cell(3, 0, gain_factor=bad)], [])), rows,
                             "evaluator.digitizer_ineligible", ran=False)
        self.assert_reraised(conditioned(GS.base_job(seed=974), rows, snapshot([cell(3, 0, gain_factor=None)], [])), rows)
        self.assert_same(conditioned(GS.base_job(seed=975), rows, snapshot([cell(3, 0, gain_factor=True)], [])), rows)
        self.assert_code(conditioned(GS.base_job(seed=973), rows, snapshot([cell(3, 0, threshold=-1.0)], [])), rows,
                         "evaluator.digitizer_ineligible", ran=False)

    # semantics: a dead channel runs everything and fails as an alive one
    def test_a_dead_channel_still_fails_as_in_python(self):
        rows = [(0, 3, b, 0.5, 0.01, 4) for b in range(4)]
        for electronics in ({"lsb": 5e-324, "threshold": 0.0}, {"noise_sigma": float("nan")}):
            job = GS.base_job(seed=980)
            job["electronics"] = {**job["electronics"], **electronics}
            job = conditioned(job, rows, snapshot([cell(3, c, dead=True) for c in range(4)], []))
            for coupling, reference in COUPLINGS.items():
                with self.assertRaises(Exception):
                    reference(copy.deepcopy(job), rows)
            if "noise_sigma" in electronics:                                          # refused before C++ (not finite)
                self.assert_code(job, rows, "evaluator.digitizer_ineligible", ran=False)
                continue
            for coupling, reference in COUPLINGS.items():
                with self.assertRaises(OverflowError):
                    run_cpp(copy.deepcopy(job), rows, coupling, self.program)
        job = GS.base_job(seed=981)                                                   # NaN signal: a NaN gain via
        job["sensor"] = {**job["sensor"], "gain": 1e308, "excess_noise": 1e308}       # inf - inf in the charge
        job = conditioned(job, rows, snapshot([cell(3, c, dead=True) for c in range(4)], []))
        for coupling, reference in COUPLINGS.items():
            with self.assertRaises(Exception) as want:
                reference(copy.deepcopy(job), rows)
            with self.assertRaises(Exception) as got:
                run_cpp(copy.deepcopy(job), rows, coupling, self.program)
            self.assertIs(type(got.exception), type(want.exception))

    def test_int_gain_with_a_channel_total_above_2_53_diverges(self):
        job = GS.base_job(seed=990, channels=1, light_yield_per_MeV=1.0, resolution_scale=0.0)
        job["efficiencies"] = {"0": [1.0]}
        job["sensor"] = {**job["sensor"], "gain": 3, "dark_rate_per_ns": 0.0}
        rows = [(0, 3, 0, 2.0 ** 53 + 2.0 ** 50, 0.0, 0)]                             # N_b exactly 2^53 + 2^50
        job = conditioned(job, rows, snapshot([cell(3, 0, gain_factor=1)], []))
        for reference in COUPLINGS.values():
            self.assertGreater(reference(copy.deepcopy(job), rows)[0][3], 2 ** 53)
        self.assert_code(job, rows, "evaluator.digitizer_divergence")
        under = copy.deepcopy(job)
        under["conditions"]["iovs"][0]["rows"] = []
        under_rows = [(0, 3, 0, 2.0 ** 52, 0.0, 0)]
        self.assert_same(under, under_rows)

    # the marker, in the binary
    def test_the_marker_and_its_table(self):
        rows = EQ.bin_rows(3, 1000)
        job = conditioned(GS.base_job(seed=1001), rows, rich(GS.base_job()))
        doc = E.eligible_job(job, rows)
        marker, text = E.conditions_table(job, rows)
        doc = {**doc, "conditions_table": marker}
        folder = self.folder / "marker"
        folder.mkdir(exist_ok=True)
        (folder / "job.json").write_text(json.dumps(doc))
        (folder / "plain.json").write_text(json.dumps({k: v for k, v in doc.items() if k != "conditions_table"}))
        GS.write_bins(folder / "bins.csv", rows)
        tables = {"good": text, "foreign": E.conditions_table(job, rows)[1], "truncated": text[:-20],
                  "short-by-a-cell": text[:text.rindex("c,")] + "\n" * (len(text) - text.rindex("c,"))}
        for name, body in tables.items():
            (folder / f"{name}.txt").write_text(body)

        def run(job_name, table=None, mode=()):
            command = [str(self.program), *mode, *(["--conditions", str(folder / f"{table}.txt")] if table else []),
                       str(folder / job_name), str(folder / "bins.csv")]
            command += [str(folder / n) for n in (("h", "p", "u") if mode == ("--quantile-draws",) else ("out.csv",))]
            return subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
        for mode in ((), ("--no-times",), ("--quantile-draws",)):
            self.assertEqual(run("job.json", "good", mode).returncode, 0, run("job.json", "good", mode).stderr)
            for job_name, table, reason in (("job.json", None, "name its table"), ("job.json", "foreign", "foreign"),
                                            ("job.json", "truncated", "bytes"), ("job.json", "short-by-a-cell", "table row"),
                                            ("plain.json", "good", "no conditions_table marker")):
                done = run(job_name, table, mode)
                self.assertEqual(done.returncode, 2, (mode, job_name, table))
                self.assertIn(reason, done.stderr, (mode, job_name, table))
        raw = {**{k: v for k, v in doc.items() if k != "conditions_table"}, "conditions": job["conditions"]}
        (folder / "raw.json").write_text(json.dumps(raw))
        self.assertEqual(run("raw.json").returncode, 2)                              # a raw snapshot stays refused
        self.assertEqual(run("raw.json", "good").returncode, 2)

    def test_stale_and_missing_keys_of_conditions_jobs(self):
        job = conditioned(GS.base_job(seed=1010), EQ.bin_rows(1, 1), rich(GS.base_job()))
        keyed = digitize.job_with_keys(job)
        self.assertEqual(keyed["keys"], digitize.job_with_keys(GS.base_job(seed=1010))["keys"])
        stale = digitize.job_with_keys(dict(job, run_seed=job["run_seed"] + 1))["keys"]
        self.assertNotEqual(stale, keyed["keys"])


if __name__ == "__main__":
    unittest.main()

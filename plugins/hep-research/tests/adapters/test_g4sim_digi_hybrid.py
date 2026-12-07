"""Task g4sim-digi WP1b: coupling `quantile` through the Python/C++ hybrid (g4sim_simcal_eval.digitize_with_g4sim_digi with
coupling quantile): g4sim_digi --quantile-draws (N_b and the channel uniforms), Python's binomial quantile step
(quantile_counts, shared with coupled_digitize), g4sim_digi --quantile-channels (sensor and electronics), with binary
little-endian exchange files. Against coupled_digitize, the normative reference, on the fixed grid (timing off; bins
with N_b = 0 included): identical channel rows where it gives a value, its exception where it raises; the exchanged
N_b and uniforms bit for bit against coupled_digitize's own draws; monotonicity in theta for fixed uniforms; a
truncated or inconsistent exchange file takes the C++-failure path (the error rule); a per-channel sum past 2^63 that
stays positive after wrapping gives evaluator.digitizer_divergence, and no OverflowError escapes. Builds the binary
into a temporary folder; skipped where no C++17 compiler is found. Synthetic."""
from __future__ import annotations

import os
import shutil
import shlex
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "adapters" / "geant4" / "assets"))

import g4sim_digi_support as GS  # noqa: E402
import g4sim_simcal_eval as E  # noqa: E402
import test_g4sim_digi_equiv as EQ  # noqa: E402  (its grid helpers; its test class is not collected from here)
from core.simcal import design_g4sim as DG  # noqa: E402
from core.simulation import digitize  # noqa: E402

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"


def reference(job: dict, rows: list):
    """('ok', coupled_digitize's channel rows) or ('raise', its exception)."""
    try:
        return ("ok", E.coupled_digitize(job, rows))
    except Exception as err:  # noqa: BLE001 - any exception of the normative path is the expected outcome
        return ("raise", err)


def hybrid(program, job: dict, rows: list):
    try:
        return ("ok", E.digitize_with_g4sim_digi(job, rows, "quantile", binary=str(program)))
    except Exception as err:  # noqa: BLE001
        return ("raise", err)


# The damage is done by this interpreter, not by coreutils: truncate, sed and rm differ between GNU, BSD and the uutils
# of Ubuntu 25.10 (the ROOT container of the optional CI job), where a shell damage step changed nothing and the test
# failed without saying which damage. Each step appends "<op> changed|unchanged <file>" to $DAMAGE_LOG.
DAMAGE_SCRIPT = r"""
import os, sys
op, path, log = sys.argv[1], sys.argv[2], os.environ["DAMAGE_LOG"]
before = open(path, "rb").read() if os.path.exists(path) else None
if op.startswith("shrink:"):
    os.truncate(path, max(len(before) - int(op.split(":", 1)[1]), 0))
elif op.startswith("replace:"):
    old, new = op.split(":", 1)[1].split("=>", 1)
    open(path, "wb").write(before.replace(old.encode(), new.encode()))
elif op == "drop-first-line":
    open(path, "wb").write(before.split(b"\n", 1)[1] if b"\n" in before else b"")
elif op == "remove":
    os.remove(path)
else:
    raise SystemExit("unknown damage " + op)
after = open(path, "rb").read() if os.path.exists(path) else None
with open(log, "a", encoding="utf-8") as f:
    f.write(f"{op} {'changed' if after != before else 'unchanged'} {path}\n")
"""


def wrapper(folder: Path, program: Path, name: str, script: str) -> Path:
    """A shell script standing in for g4sim_digi: `script` runs around the real binary ($REAL), e.g. to damage a file
    with `"$PY" "$DMG" OP FILE` (see DAMAGE_SCRIPT)."""
    path = folder / name
    damage = folder / "damage.py"
    damage.write_text(DAMAGE_SCRIPT, encoding="utf-8")
    log = folder / f"{name}.damage-log"
    log.unlink(missing_ok=True)
    head = (f'REAL={shlex.quote(str(program))}\nDAMAGE_LOG={shlex.quote(str(log))}\nexport DAMAGE_LOG\n'
            f'PY={shlex.quote(sys.executable)}\nDMG={shlex.quote(str(damage))}\n')
    path.write_text(f'#!/bin/sh\n{head}{script}\n', encoding="utf-8")  # hostile paths: any characters
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


@unittest.skipUnless(GS.COMPILER, "no C++ compiler")
class Hybrid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.program = GS.build(cls.folder)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def assert_same(self, job: dict, rows: list) -> list:
        expected = reference(job, rows)
        self.assertEqual(expected[0], "ok", expected[1:])
        got = hybrid(self.program, job, rows)
        self.assertEqual(got[0], "ok", got[1:])
        self.assertEqual(GS.exact(got[1]), GS.exact(expected[1]))
        self.assertIs(type(got[1]), list)
        self.assertTrue(all(type(r) is tuple for r in got[1]))
        return expected[1]

    def assert_both_raise(self, job: dict, rows: list) -> BaseException:
        """coupled_digitize raises; the hybrid raises the same exception class (re-raised by the error rule)."""
        expected = reference(job, rows)
        self.assertEqual(expected[0], "raise", "coupled_digitize gave a value")
        got = hybrid(self.program, job, rows)
        self.assertEqual(got[0], "raise", "the hybrid gave a value")
        self.assertIs(type(got[1]), type(expected[1]), (got[1], expected[1]))
        self.assertEqual(getattr(got[1], "code", None), getattr(expected[1], "code", None))
        return got[1]

    def assert_code(self, job: dict, rows: list, code: str, program=None) -> None:
        with self.assertRaises(DG.CheckError) as cm:
            E.digitize_with_g4sim_digi(job, rows, "quantile", binary=str(program or self.program))
        self.assertEqual(cm.exception.code, code)

    # the grid, timing off
    def test_poisson_and_gaussian_regimes_and_empty_bins(self):
        means = (0.0, 1e-3, 2.5, 9.999999999999998, 10.0, 10.000000000000002, 10.5, 29.9, 30.0, 31.0, 1e3, 1e5)
        rows = [(event, 3 + at, at % 8, mean / 100.0, 0.0, 7) for event in range(6) for at, mean in enumerate(means)]
        rows += [(7, 1, b, 0.0, 0.0, 0) for b in range(8)]                 # N_b = 0 in every bin of a volume
        out = self.assert_same(GS.base_job(seed=11), rows)
        self.assertTrue(any(r[3] == 0 for r in out))
        self.assert_same(GS.base_job(seed=12, resolution_scale=0.0), rows)
        self.assert_same(GS.base_job(seed=13, resolution_scale=EQ.SQUARE_LITERAL), rows)

    def test_the_yield_factor_on_and_off(self):
        rows = EQ.bin_rows(6, 21)
        for width in (0.0, -0.25, 0.05, 0.3, 1.0):
            self.assert_same(GS.base_job(seed=13, yield_relative_width=width), rows)
        self.assert_same(GS.base_job(seed=14, yield_relative_width=EQ.SQUARE_LITERAL / 4), rows)

    def test_several_channel_counts_and_bins_that_detect_nothing_or_everything(self):
        for channels in (1, 2, 3, 7):
            job = GS.base_job(seed=30 + channels, channels=channels)
            job["efficiencies"]["2"] = [0.0] * channels
            job["efficiencies"]["5"] = [1.0] + [0.0] * (channels - 1)
            job["efficiencies"]["6"] = [1.0 / channels] * channels if channels in (1, 2) else [0.0] * (channels - 1) + [1.0]
            rows = EQ.bin_rows(4, 40 + channels) + [(9, 5, 4, 0.0, 0.0, 0), (9, 6, 2, 0.5, 0.1, 3), (9, 7, 5, 0.5, 0.1, 3),
                                                    (9, 7, 6, 2.0, 0.0, 3)]
            self.assert_same(job, rows)

    def test_threshold_edges_and_adc_saturation(self):
        rows = EQ.bin_rows(4, 50) + [(7, 9, 0, 0.0, 0.0, 0)]
        for electronics in ({"noise_sigma": 0.0, "threshold": 0.0}, {"noise_sigma": 0.0, "threshold": 5e-324}, {"threshold": 0.0},
                            {"bits": 1, "lsb": 1e-3}, {"bits": 3, "lsb": 0.5}, {"bits": 62, "lsb": 1e-300}, {"threshold": 1e300},
                            {"threshold": 3}):
            job = GS.base_job(seed=51)
            job["electronics"] = {**job["electronics"], **electronics}
            self.assert_same(job, rows)

    def test_int_fields_within_their_bounds(self):
        rows = EQ.bin_rows(3, 52)
        job = GS.base_job(seed=53, light_yield_per_MeV=120, resolution_scale=2 ** 26)
        job["sensor"] = {**job["sensor"], "gain": 3, "gate_ns": 100}
        self.assert_same(job, rows)

    def test_large_photon_numbers(self):
        """N_b up to about 1e15 for split channels, and in [6e18, 2^63) where one channel takes every photon. Beyond about
        1e16 scipy's binomial quantile function (1.16.1) can run for minutes on a single value with 0 < q < 1, in
        coupled_digitize as in the hybrid (the same Python step), so the grid splits no larger photon number."""
        for mean, efficiencies in ((1e15, [0.3, 0.7]), (5e14, [0.45, 0.55]), (3e12, [0.2, 0.3]), (8e18, [1.0, 0.0]),
                                   (9.2e18, [0.0, 1.0]), (6.00001e18, [1.0, 0.0])):
            job = GS.base_job(seed=400, channels=2, light_yield_per_MeV=1e6, resolution_scale=0.5)
            job["efficiencies"] = {"0": efficiencies}
            job["sensor"] = {**job["sensor"], "dark_rate_per_ns": 0.0}
            out = self.assert_same(job, [(event, 3, 0, mean / 1e6, 0.0, 1) for event in range(40)])
            self.assertTrue(all(a[3] + b[3] > mean / 4 for a, b in zip(out[::2], out[1::2])))

    @unittest.skipUnless(SLOW, "HEP_SLOW_TESTS=1")
    def test_a_larger_grid(self):
        import random
        chooser = random.Random(90)
        for case in range(40):
            job = GS.base_job(seed=100 + case, channels=chooser.randint(1, 6), light_yield_per_MeV=10 ** chooser.uniform(0, 4),
                              resolution_scale=chooser.uniform(0, 3), yield_relative_width=chooser.choice((0.0, 0.02, 0.2)))
            self.assert_same(job, EQ.bin_rows(40, 200 + case, volumes=(1, 2, 2 ** 33 + 5)))

    # where coupled_digitize raises, the hybrid raises the same (C++ exits 2, the error rule re-raises the reference's)
    def test_inputs_on_which_coupled_digitize_raises(self):
        rows = [(0, 3, b, 0.5, 0.01, 4) for b in range(4)]
        missing = GS.base_job(seed=600)
        del missing["efficiencies"]["2"]
        self.assert_both_raise(missing, rows)                             # DigiError efficiencies
        self.assert_both_raise(GS.base_job(seed=601), rows + [rows[1]])   # DigiError bin-twice
        for scale in (1e155, -1e155):                                     # OverflowError of resolution_scale ** 2
            self.assertIsInstance(self.assert_both_raise(GS.base_job(seed=602, resolution_scale=scale), rows), OverflowError)
        big = GS.base_job(seed=603, channels=1, light_yield_per_MeV=1e6)  # N_b about 1e20: np.asarray(totals, int64) raises
        big["efficiencies"] = {"0": [1.0]}
        self.assertIsInstance(self.assert_both_raise(big, [(0, 3, 0, 1e14, 0.0, 1)]), OverflowError)
        subnormal = GS.base_job(seed=604)
        subnormal["electronics"] = {**subnormal["electronics"], "lsb": 5e-324, "threshold": 0.0}
        self.assert_both_raise(subnormal, rows)                           # int(inf) raises OverflowError
        infinite = GS.base_job(seed=605)
        infinite["sensor"] = {**infinite["sensor"], "gain": 1e308, "excess_noise": 0.0}
        self.assert_both_raise(infinite, rows)                            # signal / lsb infinite above the threshold
        self.assert_both_raise(GS.base_job(seed=606, yield_relative_width=1e200), rows)

    def test_timing_is_refused_before_cpp_as_in_coupled_digitize(self):
        job = {**GS.base_job(seed=610), "timing": EQ.EXPONENTIAL}
        self.assertEqual(reference(job, EQ.bin_rows(1, 1))[1].code, "evaluator.coupling_timing")
        with mock.patch.object(E.subprocess, "run") as run:
            self.assert_code(job, EQ.bin_rows(1, 1), "evaluator.coupling_timing")
        run.assert_not_called()
        got = GS.run(self.program, self.folder / "timing", GS.keyed(job), EQ.bin_rows(1, 1))  # sent raw: mode 1 refuses it
        draws = self.folder / "timing-draws"
        draws.mkdir(exist_ok=True)
        done = E.subprocess.run([str(self.program), "--quantile-draws", str(self.folder / "timing" / "job.json"),
                                 str(self.folder / "timing" / "bins.csv"), *(str(draws / n) for n in ("h", "p", "u"))],
                                capture_output=True, text=True, check=False)
        self.assertEqual(got.code, 0)
        self.assertEqual(done.returncode, 2)
        self.assertIn("timing", done.stderr)

    def test_ineligible_jobs_are_refused_before_cpp(self):
        for job in (GS.base_job(seed=620, yield_relative_width=float("nan")),
                    {**GS.base_job(seed=621), "electronics": {**GS.base_job()["electronics"], "threshold": -0.5}},
                    {**GS.base_job(seed=622), "electronics": {**GS.base_job()["electronics"], "bits": True}},
                    {**GS.base_job(seed=623), "electronics": {**GS.base_job()["electronics"], "noise_sigma": float("nan")}}):
            with mock.patch.object(E.subprocess, "run") as run:
                self.assert_code(job, EQ.bin_rows(1, 2), "evaluator.digitizer_ineligible")
            run.assert_not_called()

    # the exchange
    def test_the_exchanged_draws_are_coupled_digitizes_bit_for_bit(self):
        seen = []
        real = E.quantile_counts

        def spy(left, U, P):
            seen.append((np.asarray(left).tobytes(), np.asarray(U).tobytes(), np.asarray(P).tobytes(), np.asarray(left).dtype,
                         np.asarray(U).dtype))
            return real(left, U, P)
        rows = EQ.bin_rows(12, 700) + [(13, 2, 1, 0.0, 0.0, 0)]
        rows = rows[::-1]                                                 # any input order: both sort
        for job in (GS.base_job(seed=701), GS.base_job(seed=702, yield_relative_width=0.3, channels=3)):
            seen.clear()
            with mock.patch.object(E, "quantile_counts", spy):
                a = E.coupled_digitize(job, rows)
                b = E.digitize_with_g4sim_digi(job, rows, "quantile", binary=str(self.program))
            self.assertEqual(len(seen), 2)
            self.assertEqual(seen[0], seen[1])
            self.assertEqual(GS.exact(a), GS.exact(b))

    def test_monotone_in_theta_for_fixed_uniforms(self):
        """Poisson regime (inverse transform, monotone in the mean), no yield factor: every channel's photoelectrons are
        non-decreasing in the light yield, and the uniforms are the same at every theta (common random numbers)."""
        rows = [(event, volume, b, 0.004 * (1 + b), 0.001, 2) for event in range(30) for volume in (1, 2) for b in range(8)]
        previous, uniforms = None, []
        real = E.quantile_counts

        def spy(left, U, P):
            uniforms.append(np.asarray(U).tobytes())
            return real(left, U, P)
        for light_yield in (20.0, 40.0, 60.0, 80.0, 100.0, 120.0, 160.0, 200.0):
            job = GS.base_job(seed=710, light_yield_per_MeV=light_yield)
            with mock.patch.object(E, "quantile_counts", spy):
                out = self.assert_same(job, rows)
            pe = [r[3] for r in out]
            if previous is not None:
                self.assertTrue(all(a <= b for a, b in zip(previous, pe)), light_yield)
            previous = pe
        self.assertEqual(len(set(uniforms)), 1)
        self.assertGreater(sum(previous), 0)

    def test_a_truncated_or_inconsistent_exchange_takes_the_error_rule(self):
        job, rows = GS.base_job(seed=720), EQ.bin_rows(4, 721)
        # each file damage goes through DAMAGE_SCRIPT run by this interpreter, never coreutils
        def after(mode: str, op: str, arg: int) -> str:     # damage file argument $arg after the real run of `mode`
            return f'"$REAL" "$@"; rc=$?; [ "$1" = {mode} ] && "$PY" "$DMG" {shlex.quote(op)} "${arg}"; exit $rc'

        def before(mode: str, op: str, arg: int) -> str:    # damage input file argument $arg, then run the real binary
            return f'[ "$1" = {mode} ] && "$PY" "$DMG" {shlex.quote(op)} "${arg}"; exec "$REAL" "$@"'
        damage = {
            "uniforms": after("--quantile-draws", "shrink:8", 6),
            "photons": after("--quantile-draws", "shrink:1", 5),
            "header": after("--quantile-draws", 'replace:"bins": =>"bins": 1', 4),
            "no-header": after("--quantile-draws", "remove", 4),
            "pe": before("--quantile-channels", "shrink:8", 5),
            "pe-header": before("--quantile-channels", 'replace:"pairs": =>"pairs": 1', 4),
            "channels": after("--quantile-channels", "drop-first-line", 6),
            "killed": '[ "$1" = --quantile-channels ] && kill -9 $$; exec "$REAL" "$@"'}
        for name, script in damage.items():
            with self.subTest(damage=name):
                program = wrapper(self.folder, self.program, f"damaged-{name}", script)
                self.assert_code(job, rows, "evaluator.digitizer_divergence", program)
                if name != "killed":   # every file damage must have changed its file, or the test proves nothing
                    log = (self.folder / f"damaged-{name}.damage-log").read_text(encoding="utf-8").splitlines()
                    self.assertTrue(log and all(" changed " in line for line in log), log)
        boom = digitize.DigiError("bin-twice", "the reference's own error")
        with mock.patch.object(E, "coupled_digitize", side_effect=boom):
            with self.assertRaises(digitize.DigiError) as cm:
                E.digitize_with_g4sim_digi(job, rows, "quantile", binary=str(wrapper(self.folder, self.program, "damaged-x", damage["pe"])))
        self.assertIs(cm.exception, boom)

    def test_a_channel_sum_past_2_63_that_stays_positive_after_wrapping(self):
        job = GS.base_job(seed=730, channels=1, light_yield_per_MeV=1e6)
        job["efficiencies"] = {str(b): [1.0] for b in range(3)}
        job["sensor"] = {**job["sensor"], "dark_rate_per_ns": 0.0}
        rows = [(0, 3, b, 7e12, 0.0, 1) for b in range(3)]                # three times about 7e18 photoelectrons
        expected = reference(job, rows)
        self.assertEqual(expected[0], "ok")                               # coupled_digitize wraps silently
        self.assertGreater(expected[1][0][3], 0)
        self.assertLess(expected[1][0][3], 2 ** 63 - 3 * 7 * 10 ** 18 + 2 ** 64)
        with mock.patch.object(E.subprocess, "run", wraps=E.subprocess.run) as run:
            self.assert_code(job, rows, "evaluator.digitizer_divergence")
        self.assertEqual([c.args[0][1] for c in run.call_args_list], ["--quantile-draws"])  # mode 2 never ran

    def test_a_python_step_failure_takes_the_error_rule(self):
        job, rows = GS.base_job(seed=740), EQ.bin_rows(2, 741)
        with mock.patch.object(E.stats.binom, "ppf", side_effect=OverflowError("python step")):
            with self.assertRaises(OverflowError):                        # the reference raises it too: re-raised
                E.digitize_with_g4sim_digi(job, rows, "quantile", binary=str(self.program))
        calls = []
        real = E.quantile_counts

        def once(*a):
            calls.append(1)
            if len(calls) == 1:
                raise OverflowError("only in the hybrid")
            return real(*a)
        with mock.patch.object(E, "quantile_counts", once):
            self.assert_code(job, rows, "evaluator.digitizer_divergence")

    def test_no_rows(self):
        self.assertEqual(hybrid(self.program, GS.base_job(seed=750), []), ("ok", []))


if __name__ == "__main__":
    unittest.main()

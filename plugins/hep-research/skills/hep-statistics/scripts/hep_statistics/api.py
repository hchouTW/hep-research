"""Entry points of the hep-statistics tools for Python callers (R9): the same command-line entry, run in this process.

run(tool, *args, subcommand=None, input=None, input_option=None, **options) runs `python3 <plugin root>/<tool>
[subcommand] [input] [args] [--option value ...]` as the CLI would, without a new interpreter:
- the tool file is executed as `__main__` (runpy.run_path), with sys.argv set as the CLI sets it and the tool's folder
  first on sys.path;
- the plugin's own modules (core, contracts, skill scripts; not tests) are hidden from sys.modules for the call and
  imported fresh, then the caller's modules are put back, so the run sees no state from earlier calls and the
  provenance block (`trace.code_paths`, `code_tags`) lists the modules the CLI would load, not this package;
- stdout and stderr are captured as UTF-8 bytes; SystemExit gives the exit code; an uncaught exception prints its
  traceback to the captured stderr and gives exit 1, as the interpreter does.
The returned Result holds the exit code and the exact stdout bytes, so API and CLI outputs are bit-identical when both
run with the same arguments, working directory and environment (HEP_RESEARCH_REPRODUCIBLE, read by the tool, rounds
in both or neither), under these caller-state conditions:
- no other thread prints or imports a plugin module during a call: the lock serializes API calls only, while the
  stdout/stderr redirection and the hiding of plugin modules in sys.modules are process-wide (another thread's print
  would land in the captured output; a plugin module it imports would be a fresh copy, removed after the call);
- the caller's warning filters (warnings.catch_warnings copies them: under `-W error` or a test runner's filters a tool
  warning can become an exception, exit 1, where the CLI succeeds) and NumPy error state (np.seterr) are the CLI's
  defaults;
- sys.path is the caller's with the tool folder first, where the CLI has only the tool folder and site: a caller
  path that shadows a module the tool imports changes the run.

Options become flags: sigma_b=0.5 -> `--sigma-b 0.5`; True -> the bare flag; False or None -> left out; a list or tuple
-> the flag repeated once per item. Values are passed as str(value) (a float's str round-trips exactly). `input` is a
path (str or Path, passed as given; a relative path resolves against the caller's working directory, as on the CLI),
a dict or list (written as JSON to a temporary file for the call), or a Result (its stdout written to a temporary file;
for result_artifact's --cli-output). The temporary file is deleted before run returns: Result.argv then names a path
that no longer exists, and a tool that echoes its input path prints the temporary name; to keep a runnable argv, write
the input to a file and pass its path. Where it goes is the entry point's
input_option: a flag such as "--input", or "positional" (right after the subcommand).

ENTRY_POINTS names one entry point per Step 0 default tool (the frozen list of the R4 work-package record,
development record; source repository only) and per tool the Default column gained later (efficiency.py interval,
T2's re-pointed efficiency default; bayes_diagnostics.py posterior; model_comparison.py lrt; look_elsewhere_2d.py
euler, TST-5's 2D scan default), plus the RooFitResult
reader (roofit_fit_check.py result). Each is also a
function of this module: hs.cls_limit(n=2, b=3.7). Calls are serialized by a lock (see the thread condition above).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import runpy
import sys
import tempfile
import threading
import traceback
import warnings
from dataclasses import dataclass
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[4]
_PLUGIN_PREFIX = str(PLUGIN) + os.sep
_NOT_HIDDEN = ("tests",)  # the test suite's own modules stay loaded (they are not in the provenance block either)
_LOCK = threading.RLock()


@dataclass(frozen=True)
class EntryPoint:
    """One CLI entry: the tool path relative to the plugin root, its subcommand, where `input` goes, and whether it
    is a Step 0 default tool."""
    tool: str
    subcommand: str | None
    input_option: str | None
    step0: bool = True


S = "skills/hep-statistics/scripts/"
C = "core/stats/"
ENTRY_POINTS: dict[str, EntryPoint] = {
    # the frozen Step 0 default tools, in the order of the R4 record's "All" list
    "cls_limit": EntryPoint(C + "poisson_diagnostics.py", "cls-limit", None),
    "fc_interval": EntryPoint(C + "poisson_diagnostics.py", "fc-interval", None),
    "profile_cls": EntryPoint(C + "likelihood_limits.py", "profile-cls", None),
    "shape_limit": EntryPoint(C + "likelihood_limits.py", "shape-limit", "--input"),
    "contour": EntryPoint(C + "likelihood_limits.py", "contour", "--input"),
    "covariance_fit": EntryPoint(S + "covariance_fit.py", "fit", "--input"),
    "pdf_reweighting": EntryPoint(S + "pdf_reweighting.py", None, "positional"),
    "c90_fit": EntryPoint(S + "modulation_series_fit.py", "c90-fit", "--input"),
    "ratio_cov": EntryPoint(C + "statistical_toys.py", "ratio-cov", "--input"),
    "bayes_diagnose": EntryPoint(S + "bayes_diagnostics.py", "diagnose", "--input"),
    "simcal_check": EntryPoint(S + "simcal_chain.py", "check", "--contract"),
    "simcal_p4": EntryPoint(S + "simcal_chain.py", "p4", "--contract"),
    "profile_significance": EntryPoint(C + "likelihood_limits.py", "profile-significance", None),
    "shape_significance": EntryPoint(C + "likelihood_limits.py", "shape-significance", "--input"),
    "li_ma_significance": EntryPoint(S + "li_ma_significance.py", None, None),
    "look_elsewhere_brute": EntryPoint(S + "look_elsewhere.py", "brute", "--input"),
    "look_elsewhere_gross_vitells": EntryPoint(S + "look_elsewhere.py", "gross-vitells", "--input"),
    "gof": EntryPoint(S + "sensitivity_and_gof.py", "gof", "--input"),
    "split_consistency": EntryPoint(S + "split_consistency.py", None, "--input"),
    "combine_measurements": EntryPoint(S + "combine_measurements.py", None, "positional"),
    "unfold_scan": EntryPoint(C + "statistical_toys.py", "unfold-scan", "--input"),
    "unfolding_closure": EntryPoint(C + "unfolding_diagnostics.py", "closure", "--input"),
    "project_uncertainty": EntryPoint(S + "project_uncertainty.py", None, "positional"),
    "tail_extrapolation": EntryPoint(S + "tail_extrapolation.py", None, "--input"),
    "pcl_efficiency": EntryPoint(S + "pcl_efficiency_ratio.py", "efficiency", None),
    "result_artifact": EntryPoint(S + "result_artifact.py", None, "--cli-output"),
    # Default-column tools added after the R4 freeze: the efficiency interval tool the Step 0 efficiency row is
    # re-pointed to (user ruling 2026-12-10, T2), the Bayesian posterior (INF-3) and the nested likelihood ratio (INF-4)
    "efficiency_interval": EntryPoint(S + "efficiency.py", "interval", None),
    "bayes_posterior": EntryPoint(S + "bayes_diagnostics.py", "posterior", "--input"),
    "model_comparison_lrt": EntryPoint(S + "model_comparison.py", "lrt", "--input"),
    # the 2D look-elsewhere default of the "Scan look-elsewhere" row (TST-5)
    "look_elsewhere_2d_euler": EntryPoint(S + "look_elsewhere_2d.py", "euler", "--input"),
    # a format reader with a CLI only (RooFitResult, PyROOT): not a Step 0 tool
    "roofit_result": EntryPoint(S + "roofit_fit_check.py", "result", None, step0=False),
}
del S, C


@dataclass(frozen=True)
class Result:
    """What the CLI run gave: exit code, the exact stdout and stderr bytes, and the CLI command that reproduces it
    (`argv`, the tool path relative to the plugin root and the other arguments as given: run it from the caller's
    working directory with the tool path made absolute; a temporary input file named in it is already deleted)."""
    exit_code: int
    stdout_bytes: bytes
    stderr_bytes: bytes
    argv: tuple[str, ...]

    @property
    def stdout(self) -> str:
        return self.stdout_bytes.decode("utf-8")

    @property
    def stderr(self) -> str:
        return self.stderr_bytes.decode("utf-8", errors="replace")

    @property
    def json(self):
        """The parsed stdout (the tool's JSON document), or None when stdout is not one JSON document."""
        try:
            return json.loads(self.stdout_bytes)
        except ValueError:
            return None

    @property
    def status(self) -> str | None:
        doc = self.json
        return doc.get("status") if isinstance(doc, dict) else None


def options_to_flags(options: dict) -> list[str]:
    """`--name value` flags from keyword options (see the module docstring); order kept."""
    out: list[str] = []
    for key, value in options.items():
        flag = "--" + key.replace("_", "-")
        if value is None or value is False:
            continue
        if value is True:
            out.append(flag)
        elif isinstance(value, (list, tuple)):
            for item in value:
                out += [flag, str(item)]
        else:
            out += [flag, str(value)]
    return out


def _is_plugin_module(mod) -> bool:
    path = getattr(mod, "__file__", None)
    if not isinstance(path, str):
        return False
    real = os.path.realpath(path)
    if not real.startswith(_PLUGIN_PREFIX):
        return False
    return real[len(_PLUGIN_PREFIX):].split(os.sep, 1)[0] not in _NOT_HIDDEN


def _exit_code(code, err) -> int:
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    print(code, file=err)  # the interpreter prints a non-integer SystemExit argument and exits 1
    return 1


def _execute(path: Path, argv: list[str]) -> tuple[int, bytes, bytes]:
    out_buf, err_buf = io.BytesIO(), io.BytesIO()
    out = io.TextIOWrapper(out_buf, encoding="utf-8")
    err = io.TextIOWrapper(err_buf, encoding="utf-8", errors="backslashreplace")
    with _LOCK:
        saved_argv, saved_path, saved_dwb = sys.argv, list(sys.path), sys.dont_write_bytecode
        hidden = {k: m for k, m in sys.modules.items() if k != "__main__" and _is_plugin_module(m)}
        for k in hidden:
            del sys.modules[k]
        code = 0
        try:
            sys.argv = [str(path), *argv]
            sys.path.insert(0, str(path.parent))
            with warnings.catch_warnings(), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    runpy.run_path(str(path), run_name="__main__")
                except SystemExit as exc:
                    code = _exit_code(exc.code, err)
                except KeyboardInterrupt:
                    raise
                except BaseException:  # noqa: BLE001 - the interpreter's behaviour: traceback on stderr, exit 1
                    traceback.print_exc(file=err)
                    code = 1
                out.flush()
                err.flush()
        finally:
            for k in [k for k, m in sys.modules.items() if k != "__main__" and _is_plugin_module(m)]:
                del sys.modules[k]
            sys.modules.update(hidden)
            sys.argv, sys.dont_write_bytecode = saved_argv, saved_dwb
            sys.path[:] = saved_path
    return code, out_buf.getvalue(), err_buf.getvalue()


def run(tool: str, *args, subcommand: str | None = None, input=None, input_option: str | None = None,
        **options) -> Result:
    """Run one tool's CLI entry in this process (module docstring). tool: a path relative to the plugin root (for
    example "core/stats/poisson_diagnostics.py") or absolute; args: further positional arguments, as strings."""
    path = Path(tool)
    if not path.is_absolute():
        path = PLUGIN / path
    if not path.is_file():
        raise FileNotFoundError(f"no tool {tool!r} under {PLUGIN}")
    with tempfile.TemporaryDirectory(prefix="hep-statistics-api-") as scratch_dir:
        given: list[str] = []
        if input is not None:
            if input_option is None:
                raise TypeError(f"{tool} {subcommand or ''}: this entry point takes no input file")
            if isinstance(input, (str, os.PathLike)):
                ref = os.fspath(input)
            else:
                ref = os.path.join(scratch_dir, "input.json")
                if isinstance(input, Result):
                    Path(ref).write_bytes(input.stdout_bytes)
                elif isinstance(input, (dict, list)):
                    Path(ref).write_text(json.dumps(input), encoding="utf-8")
                else:
                    raise TypeError("input must be a path, a dict or list (JSON), or a Result")
            given = [ref] if input_option == "positional" else [input_option, ref]
        argv = ([subcommand] if subcommand else []) + given + [str(a) for a in args] + options_to_flags(options)
        code, stdout, stderr = _execute(path, argv)
    shown = os.path.relpath(path, PLUGIN) if str(path).startswith(_PLUGIN_PREFIX) else str(path)
    return Result(code, stdout, stderr, ("python3", Path(shown).as_posix(), *argv))


def entry_point(name: str):
    """The function of one named entry point (ENTRY_POINTS)."""
    spec = ENTRY_POINTS[name]

    def call(*args, input=None, **options) -> Result:
        return run(spec.tool, *args, subcommand=spec.subcommand, input=input, input_option=spec.input_option,
                   **options)
    call.__name__ = call.__qualname__ = name
    call.__doc__ = (f"python3 {spec.tool}{' ' + spec.subcommand if spec.subcommand else ''} ..., in this process "
                    f"(input: {spec.input_option or 'none'}); see hep_statistics.api.run.")
    return call


NAMES = list(ENTRY_POINTS)
for _name in NAMES:
    globals()[_name] = entry_point(_name)
del _name
__all__ = ["ENTRY_POINTS", "EntryPoint", "Result", "entry_point", "options_to_flags", "run", *NAMES]

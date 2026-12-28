#!/usr/bin/env python3
"""Train the reweighting steps of OmniFold and write per-event weights.

Purpose: two-step iterative reweighting with declared fakes, inefficiency and background; the weights go to
hep-statistics, which owns coverage and the final result.
Method: <plugin root>/skills/hep-ml/references/ml-analysis-training-and-data.md

Not built yet: a valid call checks its arguments and input files and returns "status": "incomplete" with "reason":
"not-implemented" (exit 3). It reads no table and writes nothing.
Output: one JSON object on stdout with "status" and "status_label" (--status, default unvalidated).
Exit codes: 2 bad input (missing file or argument); 3 incomplete.
Run: python3 <plugin root>/skills/hep-ml/scripts/omnifold_train.py --simulation FILE --measured FILE --config FILE \\
       --out-dir PATH
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core.status import add_status_argument, exit_code  # noqa: E402


class InputError(ValueError):
    """Bad input: exit 2."""


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input."""

    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def existing_file(path: str) -> Path:
    if not Path(path).is_file():
        raise InputError(f"no such file: {path}")
    return Path(path)


def run(args) -> tuple[str, dict]:
    for path in (args.simulation, args.measured, args.config):
        existing_file(path)
    return "incomplete", {"reason": "not-implemented"}


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--simulation", required=True, metavar="FILE",
                        help="simulated events with particle-level and detector-level observables")
    parser.add_argument("--measured", required=True, metavar="FILE", help="events at detector level that are unfolded")
    parser.add_argument("--config", required=True, metavar="FILE",
                        help="JSON: observables, iterations, fakes, inefficiency, background, negative weights")
    parser.add_argument("--out-dir", required=True, help="folder for the weights and the summary")
    add_status_argument(parser)
    args = parser.parse_args(argv)
    try:
        status, report = run(args)
    except InputError as exc:
        status, report = "rejected", {"error": str(exc)}
    print(json.dumps({"status": status, "status_label": args.status, **report}, indent=1, allow_nan=False))
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())

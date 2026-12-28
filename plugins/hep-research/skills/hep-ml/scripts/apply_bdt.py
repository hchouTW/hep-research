#!/usr/bin/env python3
"""Score any sample with the k-fold models of a train_bdt.py run.

Purpose: every event, simulated or real, is scored by the model of its own fold, with the fold rule that the training
run recorded; the scored sample is the input of score_systematics.py.
Method: <plugin root>/skills/hep-ml/references/multivariate-analysis-bdt-nn.md

Not built yet: a valid call checks its arguments and input files and returns "status": "incomplete" with "reason":
"not-implemented" (exit 3). It reads no table and writes nothing.
Output: one JSON object on stdout with "status" and "status_label" (--status, default unvalidated).
Exit codes: 2 bad input (missing file or argument); 3 incomplete.
Run: python3 <plugin root>/skills/hep-ml/scripts/apply_bdt.py --run-summary FILE --events FILE --sample-kind \\
       data|simulation --out PATH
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
    for path in (args.run_summary, args.events):
        existing_file(path)
    return "incomplete", {"reason": "not-implemented"}


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run-summary", required=True, metavar="FILE", help="run_summary.json of train_bdt.py")
    parser.add_argument("--events", required=True, metavar="FILE",
                        help="sample to score: a table with the training features and the key columns")
    parser.add_argument("--sample-kind", required=True, choices=("data", "simulation"), help="what the sample is")
    parser.add_argument("--out", required=True, help="scored sample to write (CSV)")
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

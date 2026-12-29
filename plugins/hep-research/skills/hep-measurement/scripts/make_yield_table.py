#!/usr/bin/env python3
"""Render a HEP yield CSV (region,sample,yield[,uncertainty]) or a cutflow/1 document as Markdown tables with a status line.

Status: --status (required; one of the core artifact_statuses) is printed above the tables, so unlabeled
numbers never reach a note. Yields and uncertainties must be finite numbers (nan and inf are refused). Pipes and
line breaks in region and sample names are escaped so they cannot break the Markdown table. --totals adds a total per
region: yields summed, uncertainties added in quadrature, which assumes independent samples (stated under the table).
--cutflow FILE (instead of --input) reads a cutflow/1 document through the plugin's contracts/cutflow.py validator
(rules CF-01 to CF-15): one table per step of kind region (else per leaf of the step tree; --step NAME, repeatable,
picks others), yield sumw (n for unit weights), uncertainty sqrt(sumw2) for mc samples only (data print the count
without an uncertainty, published samples their stated uncertainty), masked entries print "masked (blinded)" and
not-applicable entries are left out; a Label column shows each sample's status_label and a line under the table names
labels that differ from --status. In cutflow mode --totals adds only the mc samples and prints no total for a region
where an mc entry is masked (the CSV mode sums every row). An entry with bins but no top-level totals, in a binning that drops
the outside (`outside` not `explicit`), has no total yield: no table is written and the exit code is 3.
Exit codes: 0 written; 2 usage or invalid input (missing file or column, non-numeric, NaN or inf; a rejected cutflow);
3 incomplete (a cutflow with missing entries, n, sumw or sumw2, or a copy of this script outside the plugin asked to
read a cutflow).
Run: python3 <plugin root>/skills/hep-measurement/scripts/make_yield_table.py --input yields.csv --status synthetic
     python3 <plugin root>/skills/hep-measurement/scripts/make_yield_table.py --cutflow cutflow.json --status synthetic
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
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path


REQUIRED_COLUMNS = {"region", "sample", "yield"}
STATUSES = ("failed", "unvalidated", "preliminary", "synthetic", "asimov", "observed", "user-supplied",
            "validated-in-scope", "projection", "outside-validated-range",
            "optimization-biased", "component-unclosed", "illustrative", "provisional")  # contracts/vocab/core.json artifact_statuses


class Incomplete(Exception):
    """A cutflow that lacks information the table needs (exit 3)."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, help="CSV with region,sample,yield[,uncertainty]")
    source.add_argument("--cutflow", type=Path, help="cutflow/1 JSON document (validated by contracts/cutflow.py)")
    parser.add_argument("--precision", default=3, type=int, help="Digits after the decimal point")
    parser.add_argument("--status", required=True, choices=STATUSES, help="status label printed with the tables")
    parser.add_argument("--totals", action="store_true",
                        help="add a total row per region (sum; uncertainties in quadrature, independent samples; "
                             "cutflow mode: mc samples only)")
    parser.add_argument("--step", action="append", default=None, metavar="NAME",
                        help="cutflow mode: render this step (repeatable; default the steps of kind region, else the "
                             "leaves)")
    return parser.parse_args()


def _number(text: str, what: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"{what} must be a finite number, got {text.strip()!r}")
    return value


def md(text: str) -> str:
    """A Markdown table cell: pipes escaped, line breaks turned into spaces."""
    return " ".join(str(text).replace("|", "\\|").split())


def format_yield(row: dict[str, str], precision: int) -> str:
    value = _number(row["yield"], "yield")
    uncertainty = (row.get("uncertainty") or "").strip()
    if uncertainty:
        return f"{value:.{precision}f} +/- {_number(uncertainty, 'uncertainty'):.{precision}f}"
    return f"{value:.{precision}f}"


def _load_cutflow_reader():
    try:
        from contracts import cutflow
    except ImportError:
        raise Incomplete("--cutflow needs the hep-research contracts package (run the copy inside the plugin)") from None
    return cutflow


def cutflow_lines(args) -> list[str]:
    """The tables of a cutflow/1 document (module docstring, cutflow mode)."""
    cutflow = _load_cutflow_reader()
    try:
        document = json.loads(args.cutflow.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FileNotFoundError(f"cutflow file does not exist: {args.cutflow}") from None
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cutflow file {args.cutflow} is not JSON: {exc}") from None
    report, view = cutflow.read_cutflow(document, args.cutflow.resolve().parent)
    first = next((f for f in report["findings"] if f["severity"] in ("error", "unresolved")), None)
    where = f" ({first['code']} at {first['path']}: {first['message']})" if first else ""
    if report["status"] == "rejected":
        raise ValueError(f"cutflow {args.cutflow} is rejected by contracts/cutflow.py{where}")
    if report["status"] == "incomplete":
        raise Incomplete(f"cutflow {args.cutflow} is incomplete{where}")
    names = [s["name"] for s in view.steps]
    selected = args.step or view.regions()
    unknown = [s for s in selected if s not in names]
    if unknown:
        raise ValueError(f"--step {unknown[0]!r} is not a step of the cutflow (steps: {', '.join(names)})")
    lines = [f"Status: {args.status}", ""]
    differ = [f"{s['name']}: {s['status_label']}" for s in view.samples if s["status_label"] != args.status]
    prec = args.precision
    for step in selected:
        lines += [f"## {md(step)}", "", "| Sample | Label | Yield |", "| --- | --- | ---: |"]
        mc_parts, blocked = [], []
        for s in view.samples:
            form, value = view.entry(s, step)
            if form == "not-applicable":
                continue
            if form == "masked":
                cell = "masked (blinded)"
                if s["kind"] == "mc":
                    blocked.append(f"{s['name']} masked")
            else:
                c = view.totals(s, step)
                if c is None or c.get("sumw") is None:
                    raise Incomplete(f"no total yield for sample {s['name']!r} at step {step!r}")
                if s["kind"] == "data":
                    cell = str(c["n"]) if s["weights"] == "unit" and c.get("n") is not None else f"{c['sumw']:.{prec}f}"
                elif s["kind"] == "published":
                    cell = f"{c['sumw']:.{prec}f}"
                    if c.get("uncertainty") is not None:
                        cell += f" +/- {c['uncertainty']:.{prec}f}"
                else:
                    if c.get("sumw2") is None:
                        raise Incomplete(f"no sumw2 for sample {s['name']!r} at step {step!r}")
                    cell = f"{c['sumw']:.{prec}f} +/- {math.sqrt(c['sumw2']):.{prec}f}"
                    mc_parts.append(c)
            lines.append(f"| {md(s['name'])} | {md(s['status_label'])} | {cell} |")
        if args.totals:
            if blocked:
                lines += ["", f"total not available: {', '.join(blocked)}"]
            elif mc_parts:
                total = math.fsum(c["sumw"] for c in mc_parts)
                err = math.sqrt(math.fsum(c["sumw2"] for c in mc_parts))
                lines.append(f"| **Total (mc)** |  | {total:.{prec}f} +/- {err:.{prec}f} |")
                lines += ["", "Total: yields of the mc samples summed; uncertainties added in quadrature (assumes "
                              "independent samples)."]
        if differ:
            lines += ["", f"labels differ: {', '.join(differ)}"]
        lines.append("")
    return lines


def main() -> None:
    args = parse_args()
    if args.cutflow is not None:
        print("\n".join(cutflow_lines(args)))
        return
    if args.step:
        raise ValueError("--step needs --cutflow")
    if not args.input.exists():
        raise FileNotFoundError(f"Yield CSV does not exist: {args.input}")

    with args.input.open(newline="", encoding="utf-8") as input_file:
        reader = csv.DictReader(input_file)
        if reader.fieldnames is None:
            raise ValueError("Yield CSV is missing a header row")
        missing = REQUIRED_COLUMNS.difference(reader.fieldnames)
        if missing:
            raise ValueError(f"Yield CSV is missing required columns: {sorted(missing)}")

        rows_by_region: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in reader:
            rows_by_region[row["region"]].append(row)

    lines = [f"Status: {args.status}", ""]
    for region in sorted(rows_by_region):
        lines += [f"## {md(region)}", "", "| Sample | Yield |", "| --- | ---: |"]
        rows = sorted(rows_by_region[region], key=lambda item: item["sample"])
        for row in rows:
            lines.append(f"| {md(row['sample'])} | {format_yield(row, args.precision)} |")
        if args.totals:
            total = math.fsum(_number(r["yield"], "yield") for r in rows)
            uncs = [(r.get("uncertainty") or "").strip() for r in rows]
            cell = f"{total:.{args.precision}f}"
            if all(uncs):
                err = math.sqrt(math.fsum(_number(u, "uncertainty") ** 2 for u in uncs))
                cell += f" +/- {err:.{args.precision}f}"
            lines.append(f"| **Total** | {cell} |")
            lines += ["", "Total: yields summed; uncertainties added in quadrature (assumes independent samples)."]
        lines.append("")
    print("\n".join(lines))


if __name__ == "__main__":
    try:
        main()
    except Incomplete as exc:
        print(f"make_yield_table.py: incomplete: {exc}", file=sys.stderr)
        sys.exit(3)
    except (OSError, ValueError) as exc:
        print(f"make_yield_table.py: error: {exc}", file=sys.stderr)
        sys.exit(2)

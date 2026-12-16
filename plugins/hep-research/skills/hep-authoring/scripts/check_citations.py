#!/usr/bin/env python3
"""Check every citation of a draft against literature records and evidence ledgers: never a citation from memory.

Usage: python3 check_citations.py DRAFT [DRAFT ...] [--record LITERATURE.json ...] [--ledger SOURCES.json ...]
                                  [--format json|markdown] [--out REPORT]

DRAFT files are read by extension: `.tex` (\\cite-family keys; % comments skipped), `.bib` (entry keys with their doi,
eprint and INSPIRE fields), `.md` (pandoc `[@key]` citations and bare `arXiv:` or DOI identifiers). A cited key is
resolved to its `.bib` entry when one of the DRAFT files defines it. --record is a hep-citations `literature-record`
artifact (or a bare record written before contracts 2.13.0); --ledger is a profile evidence ledger's `sources.json`.
Each citation is matched on stable identifiers first (DOI, arXiv id without version, INSPIRE record id), then on the
citation key a record stores; titles are never compared. A citation found nowhere is reported `not-verified`
(unresolved): hand it to hep-citations or mark it in the text, never fill it from memory. A citation found only at
read level not-verified, not-opened or metadata-only is a warning (the record shows the paper exists, not what it
says), and so is an arXiv version that differs from the recorded one.

One JSON report (report_version 1.0.0; markdown with --format markdown) on stdout or --out (never an input path).
Exit codes: 0 every citation found; 3 a citation not verified (incomplete); 2 invalid invocation or unreadable input.
Read-only; no lookup is performed (online verification is hep-citations's, through the host's tools). Whether each
citing sentence is supported by its source is a reading task: hep-citations' audit_citation_support.py lists one row
per (citing sentence, key) with the read level its claim type needs.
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

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[2]
sys.dont_write_bytecode = True  # importing plugin packages leaves no __pycache__ (F-10)
if str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))

from contracts import audit_report as R  # noqa: E402
# the citation parser and the source matching live in core/evidence/citations.py (steward hep-citations), shared with
# hep-citations' audit_citation_support.py; the names below are re-exported unchanged
from core.evidence.citations import (ARXIV_TEXT_RE, BIB_ENTRY_RE, BIB_FIELD_RE, CITE_RE, DOI_TEXT_RE,  # noqa: E402,F401
                                     PANDOC_KEY_RE, PANDOC_RE, extract, load_sources, match, parse_bib,
                                     strip_tex_comments)

TOOL = "check_citations"
CHECKS = ("extract", "match", "read-levels", "versions")
WEAK_LEVELS = ("not-verified", "not-opened", "metadata-only")
NOTE = ("offline check: citations are matched to records and ledgers by identifier, then by stored key; nothing was "
        "looked up, and a match says the citation has a record, not that the cited text supports the claim")


def check(drafts: list[Path], records: list[Path], ledgers: list[Path]) -> dict:
    citations, bib = extract(drafts)
    sources = load_sources(records, ledgers)
    findings, rows = [], []
    for c in sorted(citations, key=lambda c: (c["locations"][0], c["value"])):
        where = ", ".join(c["locations"])
        s, how = match(c, sources)
        row = {"citation": c["value"], "kind": c["kind"], "locations": c["locations"],
               "identifiers": {k: v for k, v in (c.get("identifiers") or {}).items() if v}}
        if s is None:
            row["status"] = "not-verified"
            findings.append(R.finding("citation.not_verified", "unresolved", where,
                                      f"{c['value']} is in no literature record or evidence ledger given",
                                      "hand it to hep-citations for a record, or mark it unverified in the text ([CITATION NEEDED]); never fill it from memory",
                                      source=TOOL))
        else:
            row.update(status="found", matched_by=how, source_id=s["id"], origin=s["origin"], read_level=s["level"],
                       verification_date=s["date"])
            if s["level"] in WEAK_LEVELS:
                findings.append(R.finding("citation.read_level_low", "warning", where,
                                          f"{c['value']} is recorded as {s['id']} at read level {s['level']}: it shows the paper exists, not what it says",
                                          "read the cited passage (page or full-text) before it supports a claim", source=TOOL, source_id=s["id"]))
            cv, rv = row["identifiers"].get("arxiv_version"), s["ids"].get("arxiv_version")
            if cv and rv and cv != rv:
                findings.append(R.finding("citation.version_differs", "warning", where,
                                          f"{c['value']} cites arXiv {cv}; the record holds {rv} ({s['id']})",
                                          "cite the version that was read, or reread the cited passage in the recorded version",
                                          source=TOOL, source_id=s["id"]))
        rows.append(row)
    notes = [] if citations else [{"code": "citation.none_found", "message": "the drafts cite nothing this tool recognizes"}]
    counts = {"citations": len(rows), "found": sum(r["status"] == "found" for r in rows),
              "not_verified": sum(r["status"] == "not-verified" for r in rows), "sources_given": len(sources)}
    return R.assemble(TOOL, {"drafts": [str(p) for p in drafts], "records": [str(p) for p in records],
                             "ledgers": [str(p) for p in ledgers], "bib_entries": len(bib)}, findings,
                      checks_run=list(CHECKS),
                      checks_not_run=[{"check": "online-lookup", "reason": "offline; lookups are hep-citations's", "required": False},
                                      {"check": "claim-support", "reason": "a record says a source exists and how far it was read; "
                                       "whether its text supports the claim is a reading task", "required": False}],
                      notes=notes, citations=rows, counts_citations=counts, note=NOTE)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="check_citations.py", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("drafts", type=Path, nargs="*", help="draft files: .tex, .bib, .md")
    ap.add_argument("--record", type=Path, action="append", default=[], help="literature-record artifact (repeatable)")
    ap.add_argument("--ledger", type=Path, action="append", default=[], help="evidence-ledger sources.json (repeatable)")
    ap.add_argument("--format", choices=("json", "markdown"), default="json")
    ap.add_argument("--out", type=Path, help="write the report here instead of stdout (never an input path)")
    try:
        args = ap.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        return 2 if exc.code else 0

    def fail(msg: str) -> int:
        print(json.dumps(R.input_error_report(TOOL, msg, CHECKS), indent=1))
        print(f"error: {msg}", file=sys.stderr)
        return 2
    if not args.drafts:
        return fail("name at least one draft file (.tex, .bib or .md)")
    for p in args.drafts + args.record + args.ledger:
        if not p.is_file():
            return fail(f"{p} is not a readable file")
    try:
        rep = check(args.drafts, args.record, args.ledger)
    except (OSError, UnicodeDecodeError) as exc:
        return fail(f"cannot read an input: {exc}")
    except ValueError as exc:
        return fail(str(exc))
    return R.emit(rep, args.format, args.out, args.drafts + args.record + args.ledger)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
build_lit_matrix.py -- turn a CSV of paper reading notes into a formatted
markdown comparison table for a literature review or related-work section.

Reads a CSV with an arbitrary header row (column names are flexible -- e.g.
key,year,method,dataset,result,notes) and writes a GitHub-flavored markdown
table with the same columns, optionally sorted by one of them.

Read-only with respect to the input; only ever writes the single output file
(or stdout). Standard library only (csv module).

--require-provenance (Com4): the CSV must have an `identifier` column (arXiv:YYMM.NNNNN, doi:10.x/..., inspire:NNN or
isbn:...) and a `read_level` column holding one of the plugin's verification levels (not-verified, not-opened,
metadata-only, abstract+metadata, page, full-text; contracts/vocab/core.json); every row that lacks either is listed on
stderr and the run exits 1, so a matrix never presents a paper nobody opened as if it had been read.

--compare (paper-quality C1): comparison mode. Implies --require-provenance and needs, per row, quantity and
quantity_definition, convention (units, per-nucleon or total, CL, local or global; `key=value; key=value` pairs are
compared key by key), regime (energy or rigidity range, period, channel), uncertainty and uncertainty_type, status
(published, preliminary, superseded, erratum, retracted) and version. Optional columns, compared when two rows both
declare them: phase_space (fiducial or total), unfolding_level (unfolded or detector), energy_variable, dataset
(experiment=...; period=...; selection=...: rows declaring the same experiment or the same dataset are flagged as
possibly sharing data), oscillation_conventions, correlation_matrix; also key (citation key), locator, value,
superseded_by. Rows whose declared fields differ are flagged (an optional field only one row declares is flagged
declared-in-one-row-only), never ranked; values are never converted (hep-theory's)
and compatibility is never judged (hep-statistics'); equal declared fields do not prove comparability. The table is
written as usual and a positioning JSON (schema_version 1.1.0, assets/literature-positioning.schema.json) beside it
(--positioning-out, default <output>.positioning.json): the comparability flags; with --positioning (the reader's
recorded inputs: gap type, closest prior results, coverage, priority-claim verdicts with sources searched, query and
date) the positioning output, where a row read below `page` never supports a number, a supported priority claim needs
every source it names read at `full-text` (the policy's priority level), a retracted closest prior result or source is
a problem (an erratum a note), and a missing verdict or search record is flagged; the advance axis only with
--user-result (the user's result artifact); with --draft the comparison completeness list (prior results the draft
does not cite, cites only in a superseded version or in another arXiv version, cites although retracted or with an
erratum, and cross-experiment comparisons whose declared fields differ). The script records verdicts a reader gave; it
decides none.

Exit codes: 0 written; 1 a row without a valid identifier or read level (--require-provenance), or without a required
comparison field or a known status (--compare); 2 bad input (invalid invocation, a missing or malformed input, an
output naming an input: -o and --positioning-out are checked against the CSV and every --compare input) or an
unwritable output, with one JSON object holding "status" on stdout; 3 (--compare) written, but the positioning is
incomplete (no positioning input, an empty matrix, a missing priority verdict or search record, a supported priority
claim on a source not read at full-text, not in the matrix or retracted, a number from a row read below page, a
retracted closest prior result or one not in the matrix, no coverage statement); comparability flags and completeness
marks are reported but never change the exit code. In --compare with -o, stdout holds one JSON summary line.

Usage:
    python3 build_lit_matrix.py notes.csv --compare --positioning positioning.json --draft draft.tex --draft refs.bib -o lit_matrix.md
    python3 build_lit_matrix.py notes.csv --require-provenance
    python3 build_lit_matrix.py notes.csv
    python3 build_lit_matrix.py notes.csv --sort-by year
    python3 build_lit_matrix.py notes.csv --sort-by year --descending -o lit_matrix.md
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
import hashlib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from contracts.communication_project import output_aliases_input  # noqa: E402
from core.evidence.citations import extract as extract_citations  # noqa: E402
from core.evidence.identifiers import keys_of, normalize_arxiv, normalize_doi  # noqa: E402


def read_rows(csv_path: Path) -> tuple[list[str], list[dict[str, str]]]:
    # utf-8-sig drops the byte-order mark Excel writes, which would otherwise
    # become part of the first column name.
    with csv_path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("no header row (empty file?)")
        fieldnames = list(reader.fieldnames)
        rows = []
        for lineno, row in enumerate(reader, start=2):
            extra = row.pop(None, None)  # cells beyond the header
            if extra:
                print(f"warning: {csv_path}: row {lineno} has {len(extra)} cell(s) more than the "
                      f"header; they are dropped", file=sys.stderr)
            # A short row gives None for the missing cells.
            rows.append({k: ("" if v is None else v) for k, v in row.items()})
    if len(fieldnames) == 1 and any(d in fieldnames[0] for d in ";\t"):
        print(f"warning: {csv_path} parsed as a single column '{fieldnames[0]}'; the file looks "
              f"semicolon- or tab-separated, but this script expects commas", file=sys.stderr)
    return fieldnames, rows


PLUGIN = Path(__file__).resolve().parents[3]
IDENTIFIER = re.compile(r"^(arxiv:(\d{4}\.\d{4,5}(v\d+)?|[a-z-]+(\.[A-Z]{2})?/\d{7}(v\d+)?)|doi:10\.\d{4,9}/\S+"
                        r"|inspire:\d+|isbn:[\d-]{10,17}X?)$", re.I)


def read_levels() -> list[str]:
    vocab = json.loads((PLUGIN / "contracts" / "vocab" / "core.json").read_text(encoding="utf-8"))
    return list(vocab["vocabularies"]["verification_levels"])


def provenance_problems(fieldnames: list[str], rows: list[dict[str, str]]) -> list[str]:
    """One line per row whose identifier or read level is missing or not recognized."""
    levels = read_levels()
    key = fieldnames[0]
    out = []
    for row in rows:
        problems = []
        ident = row.get("identifier", "").strip()
        if not IDENTIFIER.match(ident):
            problems.append(f"identifier {ident!r} is not arXiv:..., doi:..., inspire:... or isbn:...")
        level = row.get("read_level", "").strip()
        if level not in levels:
            problems.append(f"read_level {level!r} is not one of {levels}")
        if problems:
            out.append(f"row {row.get(key, '?')}: " + "; ".join(problems))
    return out


def sort_rows(rows: list[dict[str, str]], sort_by: str | None, descending: bool) -> list[dict[str, str]]:
    if not sort_by:
        return rows

    def sort_key(row: dict[str, str]):
        value = row.get(sort_by, "")
        # Sort numerically when possible (e.g. a "year" column), else as text.
        try:
            return (0, float(value))
        except (TypeError, ValueError):
            return (1, value)

    return sorted(rows, key=sort_key, reverse=descending)


def escape_cell(value: str) -> str:
    # Markdown table cells can't contain a literal, unescaped pipe or newline.
    return value.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def to_markdown_table(fieldnames: list[str], rows: list[dict[str, str]]) -> str:
    header = "| " + " | ".join(escape_cell(name) for name in fieldnames) + " |"
    separator = "| " + " | ".join("---" for _ in fieldnames) + " |"
    body_lines = [
        "| " + " | ".join(escape_cell(row.get(col, "")) for col in fieldnames) + " |"
        for row in rows
    ]
    return "\n".join([header, separator, *body_lines])


# --- comparison mode (paper-quality C1) -----------------------------------------------------------------------------
COMPARE_REQUIRED = ("identifier", "read_level", "quantity", "quantity_definition", "convention", "regime", "uncertainty",
                    "uncertainty_type", "status", "version")
COMPARE_OPTIONAL = ("phase_space", "unfolding_level", "energy_variable", "dataset", "oscillation_conventions",
                    "correlation_matrix")
STATUSES = ("published", "preliminary", "superseded", "erratum", "retracted")
GAP_TYPES = ("coverage", "precision", "consistency", "method")
VERDICTS = {"supported": "supported", "partially supported": "partially-supported",
            "partially-supported": "partially-supported", "unsupported": "unsupported", "unresolved": "unresolved"}
NUMBER_FLOOR = "page"
# a priority claim needs the source read in full: the minimum read level of claim type "priority" in
# assets/citation-claim-policy.json (tests/skills/hep_citations/test_build_lit_matrix.py keeps the two equal)
PRIORITY_FLOOR = "full-text"
POSITIONING_SCHEMA_VERSION = "1.1.0"
TOOL = "build_lit_matrix"
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
COMPARABILITY_STATEMENT = ("rows are flagged where their declared fields differ; equal declared fields do not prove "
                           "that two results are comparable, values are not converted (hep-theory) and compatibility "
                           "is not judged (hep-statistics); nothing is ranked")
COVERAGE_CAVEAT = "not found in the sources searched is never proof of absence"


def norm(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip()).casefold()


def pairs_of(cell: str) -> dict[str, str] | None:
    """{key: value} of a `key=value; key=value` cell, or None when the cell is free text."""
    parts = [p.strip() for p in (cell or "").split(";") if p.strip()]
    if not parts or not all("=" in p for p in parts):
        return None
    return {norm(k): v.strip() for k, v in (p.split("=", 1) for p in parts)}


def compare_problems(rows: list[dict[str, str]]) -> list[str]:
    """One line per row without a required comparison field or with a status outside the vocabulary."""
    out = []
    for row in rows:
        missing = [c for c in COMPARE_REQUIRED[2:] if not row.get(c, "").strip()]
        problems = [f"no {', '.join(missing)}"] if missing else []
        status = norm(row.get("status", ""))
        if status and status not in STATUSES:
            problems.append(f"status {row.get('status')!r} is not one of {list(STATUSES)}")
        if problems:
            out.append(f"row {row.get('identifier', '?')}: " + "; ".join(problems))
    return out


def _field_flags(a: dict, b: dict, field: str, kind: str, one_sided: bool = False) -> list[dict]:
    """The flags of one field of two rows; with one_sided (optional fields) a field only one row declares is flagged
    declared-in-one-row-only (T9 F-src-7), as a key of a key=value cell is."""
    va, vb = a.get(field, "").strip(), b.get(field, "").strip()
    if not va or not vb:
        if one_sided and (va or vb):
            return [{"field": field, "kind": "declared-in-one-row-only", "values": [va or None, vb or None]}]
        return []
    pa, pb = pairs_of(va), pairs_of(vb)
    if pa is not None and pb is not None:
        out = []
        for k in sorted(set(pa) | set(pb)):
            if k in pa and k in pb and norm(pa[k]) != norm(pb[k]):
                out.append({"field": f"{field}.{k}", "kind": kind, "values": [pa[k], pb[k]]})
            elif (k in pa) != (k in pb):
                out.append({"field": f"{field}.{k}", "kind": "declared-in-one-row-only",
                            "values": [pa.get(k), pb.get(k)]})
        return out
    return [] if norm(va) == norm(vb) else [{"field": field, "kind": kind, "values": [va, vb]}]


def comparability_flags(rows: list[dict[str, str]]) -> list[dict]:
    """For every pair of rows, the declared fields that differ (and possibly shared data); never a ranking."""
    out = []
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            flags = []
            for field in ("quantity", "quantity_definition", "convention", "uncertainty_type", "regime"):
                flags += _field_flags(a, b, field, f"{field}-differs")
            for field in COMPARE_OPTIONAL:
                if field != "dataset":
                    flags += _field_flags(a, b, field, f"{field}-differs", one_sided=True)
            da, db = a.get("dataset", "").strip(), b.get("dataset", "").strip()
            if da and db:
                ea, eb = (pairs_of(da) or {}).get("experiment"), (pairs_of(db) or {}).get("experiment")
                if norm(da) == norm(db) or (ea and norm(ea) == norm(eb or "")):
                    flags.append({"field": "dataset", "kind": "may-share-data", "values": [da, db]})
            if flags:
                out.append({"rows": [a["identifier"], b["identifier"]], "flags": flags})
    return out


def row_ids(identifier: str) -> dict:
    """{doi, arxiv, arxiv_version, inspire} of a matrix identifier (arXiv:..., doi:..., inspire:...)."""
    kind, _, value = identifier.strip().partition(":")
    kind = kind.lower()
    if kind == "arxiv":
        a = normalize_arxiv(value)
        return {"arxiv": a[0], "arxiv_version": a[1]} if a else {}
    if kind == "doi":
        return {"doi": normalize_doi(value)}
    if kind == "inspire":
        return {"inspire": value.strip()}
    return {}


def _experiment(row: dict) -> str | None:
    return (pairs_of(row.get("dataset", "")) or {}).get("experiment") or None


def completeness(rows: list[dict], flags: list[dict], drafts: list[Path], quantity: str | None,
                 regime: str | None) -> dict:
    """Prior results for the stated quantity with their status, and what the draft does not cite or cites superseded."""
    cites: list[dict] = []
    if drafts:
        cites, _ = extract_citations(drafts)
    prior = [r for r in rows if quantity is None or norm(r["quantity"]) == norm(quantity)]
    by_id = {r["identifier"]: r for r in rows}
    entries = []
    for r in prior:
        rid = row_ids(r["identifier"])
        hits = [c for c in cites if (keys_of(rid) & keys_of({k: v for k, v in (c.get("identifiers") or {}).items() if v}))
                or (c["kind"] == "key" and r.get("key") and c["value"] == r["key"].strip())]
        e = {"identifier": r["identifier"], "status": norm(r["status"]), "version": r["version"],
             "read_level": r["read_level"],
             "regime_declared_equal": (norm(r["regime"]) == norm(regime)) if regime else None,
             "cited": bool(hits) if drafts else None, "cited_at": list(dict.fromkeys(w for c in hits for w in c["locations"])),
             "marks": []}
        if drafts and not hits:
            e["marks"].append("not-cited")
        if hits and e["status"] == "retracted":
            e["marks"].append("cited-retracted")
        if hits and e["status"] == "erratum":
            e["marks"].append("cited-with-erratum")
        if hits and e["status"] == "superseded":
            newer = r.get("superseded_by", "").strip()
            newer_key = (by_id.get(newer) or {}).get("key", "").strip()
            newer_cited = bool(newer) and any(
                keys_of(row_ids(newer)) & keys_of({k: v for k, v in (c.get("identifiers") or {}).items() if v})
                or (newer_key and c["kind"] == "key" and c["value"] == newer_key) for c in cites)
            if not newer_cited:
                e["marks"].append("cited-only-in-superseded-version")
        cited_versions = {(c.get("identifiers") or {}).get("arxiv_version") for c in hits} - {None}
        if rid.get("arxiv_version") or re.fullmatch(r"v\d+", r["version"].strip()):
            want = rid.get("arxiv_version") or r["version"].strip()
            if cited_versions and want not in cited_versions:
                e["marks"].append("cited-in-another-arxiv-version")
        entries.append(e)
    cross = []
    in_scope = {r["identifier"] for r in prior}
    for pair in flags:
        if not set(pair["rows"]) <= in_scope:
            continue
        a, b = by_id[pair["rows"][0]], by_id[pair["rows"][1]]
        ea, eb = _experiment(a), _experiment(b)
        differing = [f for f in pair["flags"] if f["kind"] != "may-share-data"]
        if ea and eb and norm(ea) != norm(eb) and differing:
            cross.append({"rows": pair["rows"], "experiments": [ea, eb], "fields": sorted({f["field"] for f in differing})})
    return {"quantity": quantity, "regime": regime, "prior_results": entries,
            "not_cited": [e["identifier"] for e in entries if "not-cited" in e["marks"]],
            "cited_superseded": [e["identifier"] for e in entries if "cited-only-in-superseded-version" in e["marks"]],
            "cited_retracted": [e["identifier"] for e in entries if "cited-retracted" in e["marks"]],
            "cross_experiment_differences": cross,
            "drafts": [str(p) for p in drafts],
            "note": ("lists what the matrix holds for the stated quantity, for the author and the manuscript card; the "
                     "script does not judge whether a comparison is fair, and a result missing from the matrix is not "
                     "listed")}


def _rank(levels: list[str], level: str) -> int:
    return levels.index(level) if level in levels else 0


def _status_notice(r: dict, problems: list[str], notes: list[str], what: str) -> None:
    """A retracted source is a problem; a source with an erratum gets a note (T9 F-src-4)."""
    status = norm(r.get("status", ""))
    if status == "retracted":
        problems.append(f"{what} {r['identifier']} has status retracted")
    elif status == "erratum":
        notes.append(f"{what} {r['identifier']} has an erratum: check the erratum's effect on the value")


def positioning(inp: dict, rows: list[dict], levels: list[str], user_result: Path | None
                ) -> tuple[dict, list[str], list[str]]:
    """The positioning output assembled from a reader's recorded inputs, the problems that leave it incomplete and
    notes."""
    problems: list[str] = []
    notes: list[str] = []
    by_id = {r["identifier"]: r for r in rows}
    floor = _rank(levels, NUMBER_FLOOR)
    priority_floor = _rank(levels, PRIORITY_FLOOR)
    gap = inp.get("gap_type")
    closest = []
    for c in inp.get("closest_prior", []):
        r = by_id.get(c.get("identifier", ""))
        if r is None:
            problems.append(f"closest prior result {c.get('identifier')!r} is not a row of the matrix")
            closest.append({"identifier": c.get("identifier"), "in_matrix": False, "locator": c.get("locator"),
                            "read_level": None, "status": None, "version": None, "value": None, "read_needed": True})
            continue
        _status_notice(r, problems, notes, "closest prior result")
        below = _rank(levels, r["read_level"]) < floor
        value = c.get("value") or r.get("value") or None
        if value and below:
            problems.append(f"{r['identifier']} was read at {r['read_level']}, below {NUMBER_FLOOR}: its number is "
                            "withheld until it is read")
        closest.append({"identifier": r["identifier"], "in_matrix": True,
                        "locator": c.get("locator") or r.get("locator") or None, "read_level": r["read_level"],
                        "status": norm(r["status"]), "version": r["version"],
                        "value": None if below else value, "read_needed": below})
    axis = None
    if inp.get("advance_axis"):
        if user_result is None:
            problems.append("advance_axis is given without the user's result artifact (--user-result); it is omitted")
        else:
            axis = {"axis": inp["advance_axis"], "user_result_artifact": str(user_result),
                    "sha256": hashlib.sha256(user_result.read_bytes()).hexdigest(), "basis": "recorded by a reader"}
    cov = inp.get("coverage")
    if not isinstance(cov, dict) or not cov.get("statement") or not cov.get("sources_searched") or \
            not DAY.match(str(cov.get("date", ""))):
        problems.append("coverage needs a statement, the sources searched and the date (YYYY-MM-DD)")
    coverage = dict(cov or {}, caveat=COVERAGE_CAVEAT)
    claims = []
    for pc in inp.get("priority_claims", []):
        raw = norm(pc.get("verdict", ""))
        verdict = VERDICTS.get(raw)
        cp = []
        if not raw:
            cp.append("no verdict recorded")
        elif verdict is None:
            cp.append(f"verdict {pc.get('verdict')!r} is not supported, partially supported, unsupported or unresolved")
        if not pc.get("sources_searched") or not pc.get("query") or not DAY.match(str(pc.get("date", ""))):
            cp.append("the search record needs sources_searched, query and date (YYYY-MM-DD)")
        if verdict in ("supported", "partially-supported"):  # T9 F-src-3: the policy's full-text bar, every source
            if not pc.get("sources"):
                cp.append(f"a {verdict} priority claim names no source read")
            for ident in pc.get("sources", []):
                r = by_id.get(ident)
                if r is None:
                    cp.append(f"{ident} is not a row of the matrix (no read level)")
                    continue
                if _rank(levels, r["read_level"]) < priority_floor:
                    cp.append(f"{ident} was read at {r['read_level']}, below {PRIORITY_FLOOR}")
                sp: list[str] = []
                _status_notice(r, sp, notes, "source")
                cp += sp
        problems += [f"priority claim {pc.get('claim')!r}: {x}" for x in cp]
        claims.append({"claim": pc.get("claim"), "location": pc.get("location"),
                       "verdict": verdict if verdict and raw else "unresolved",
                       "verdict_basis": "recorded by a reader" if verdict and raw else "missing",
                       "recorded_by": pc.get("recorded_by"), "sources_searched": pc.get("sources_searched", []),
                       "query": pc.get("query"), "date": pc.get("date"), "sources": pc.get("sources", []),
                       "problems": cp})
    out = {"gap_type": {"value": gap, "basis": "recorded by a reader"} if gap else None,
           "closest_prior": closest, "advance_axis": axis, "coverage": coverage, "priority_claims": claims}
    if not gap:
        problems.append("no gap_type recorded (coverage, precision, consistency or method)")
    return out, problems, notes


def _type_problem(entry: dict, where: str, strings=(), lists=()) -> str | None:
    """The first field of entry that is neither absent/null nor of its type: strings, or lists of strings."""
    for key in strings:
        if entry.get(key) is not None and not isinstance(entry.get(key), str):
            return f"{where}{key} must be a string, not {type(entry.get(key)).__name__}"
    for key in lists:
        v = entry.get(key)
        if v is not None and (not isinstance(v, list) or not all(isinstance(x, str) for x in v)):
            return f"{where}{key} must be a list of strings"
    return None


def check_positioning_input(inp) -> str | None:
    """None when every field of the reader's positioning input has its type, else the first problem (T9 F-tools-9)."""
    if not isinstance(inp, dict):
        return "the positioning input is not a JSON object"
    if inp.get("gap_type") not in (None, *GAP_TYPES):
        return f"gap_type {inp.get('gap_type')!r} is not one of {list(GAP_TYPES)}"
    for key in ("closest_prior", "priority_claims"):
        if not isinstance(inp.get(key, []), list) or not all(isinstance(x, dict) for x in inp.get(key, [])):
            return f"{key} must be a list of objects"
    bad = _type_problem(inp, "", strings=("quantity", "regime", "advance_axis"))
    if bad:
        return bad
    if inp.get("coverage") is not None:
        if not isinstance(inp["coverage"], dict):
            return "coverage must be an object"
        bad = _type_problem(inp["coverage"], "coverage.", strings=("statement", "date"),
                            lists=("sources_searched", "queries"))
        if bad:
            return bad
    for i, c in enumerate(inp.get("closest_prior", [])):
        bad = _type_problem(c, f"closest_prior[{i}].", strings=("identifier", "locator", "value"))
        if bad:
            return bad
    for i, pc in enumerate(inp.get("priority_claims", [])):
        bad = _type_problem(pc, f"priority_claims[{i}].", strings=("claim", "location", "verdict", "query", "date",
                                                                  "recorded_by"),
                            lists=("sources", "sources_searched"))
        if bad:
            return bad
    return None


def build_positioning(rows: list[dict], levels: list[str], inp: dict | None, drafts: list[Path],
                      user_result: Path | None) -> dict:
    flags = comparability_flags(rows)
    below = [{"identifier": r["identifier"], "read_level": r["read_level"]} for r in rows
             if _rank(levels, r["read_level"]) < _rank(levels, NUMBER_FLOOR)]
    pos, problems, notes = (positioning(inp, rows, levels, user_result) if inp is not None else (None, [], []))
    if inp is None:  # T9 F-src-5: nothing positioned is never a pass
        problems.append("no --positioning input: nothing was positioned")
        notes.append("no --positioning input: gap type, closest prior results, coverage and priority verdicts were not assembled")
    if not rows:
        problems.append("the matrix has no rows")
    status, code = ("incomplete", 3) if problems else ("pass", 0)
    if not drafts:
        notes.append("no --draft: the completeness list does not say what the draft cites")
    return {"schema_version": POSITIONING_SCHEMA_VERSION, "report_type": "literature-positioning",
            "tool": TOOL, "status": status, "exit_code": code,
            "comparability": {"statement": COMPARABILITY_STATEMENT, "rows_compared": len(rows), "flags": flags},
            "positioning": pos, "read_needed": below,
            "read_needed_rule": f"a row read below {NUMBER_FLOOR} never supports a number here; read it first",
            "completeness": completeness(rows, flags, drafts, (inp or {}).get("quantity"), (inp or {}).get("regime")),
            "problems": problems, "notes": notes}


def fail(msg: str, hint: str = "") -> int:
    """Exit 2 (bad input): one JSON object with the status on stdout, the message on stderr (CLI contract, rule 9)."""
    print(json.dumps({"tool": TOOL, "status": "input-error", "exit_code": 2, "error": msg + hint}))
    print(f"error: {msg}{hint}", file=sys.stderr)
    return 2


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv_path", type=Path, help="Input CSV of reading notes, one row per paper")
    parser.add_argument("--sort-by", default=None, help="Column name to sort by (e.g. 'year')")
    parser.add_argument("--descending", action="store_true", help="Sort descending instead of ascending")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Write markdown to this file instead of stdout")
    parser.add_argument("--require-provenance", action="store_true",
                        help="require identifier and read_level columns with valid values in every row (exit 1 if not)")
    parser.add_argument("--compare", action="store_true",
                        help="comparison mode: required comparison fields, declared-field flags and a positioning JSON")
    parser.add_argument("--positioning", type=Path, default=None,
                        help="(--compare) the reader's recorded positioning inputs (JSON)")
    parser.add_argument("--positioning-out", type=Path, default=None,
                        help="(--compare) where the positioning JSON goes (default: <output>.positioning.json)")
    parser.add_argument("--draft", type=Path, action="append", default=[],
                        help="(--compare) draft file (.tex, .md, .bib) for the completeness list (repeatable)")
    parser.add_argument("--user-result", type=Path, default=None,
                        help="(--compare) the user's result artifact; the advance axis is reported only with it")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # --help exits 0; a usage error (argparse already printed it) is bad input
        if not exc.code:
            return 0
        return fail("invalid invocation (see the usage message above)")

    if not args.csv_path.is_file():
        return fail(f"{args.csv_path} is not a file")
    compare_inputs = [p for p in [args.positioning, args.user_result, *args.draft] if p is not None]
    if args.output is not None and output_aliases_input(args.output, [args.csv_path, *compare_inputs]):
        return fail(f"--output {args.output} names an input (the CSV or a --compare input); inputs are never overwritten")
    if not args.compare and (compare_inputs or args.positioning_out):
        return fail("--positioning, --positioning-out, --draft and --user-result need --compare")
    if args.compare:
        for p in compare_inputs:
            if not p.is_file():
                return fail(f"{p} is not a file")
        if args.positioning_out is None:
            if args.output is None:
                return fail("--compare needs --positioning-out (or -o, to write it beside the table)")
            args.positioning_out = args.output.with_name(args.output.stem + ".positioning.json")
        if output_aliases_input(args.positioning_out, [args.csv_path, *compare_inputs]) or \
                (args.output is not None and output_aliases_input(args.positioning_out, [args.output])):
            return fail(f"--positioning-out {args.positioning_out} names an input or the table")
        args.require_provenance = True

    try:
        fieldnames, rows = read_rows(args.csv_path)
    except ValueError as exc:  # includes UnicodeDecodeError
        hint = " (save the CSV as UTF-8)" if isinstance(exc, UnicodeDecodeError) else ""
        return fail(f"{args.csv_path}: {exc}", hint)

    if args.sort_by and args.sort_by not in fieldnames:
        return fail(f"--sort-by '{args.sort_by}' is not a column in {args.csv_path} (columns: {', '.join(fieldnames)})")

    if args.require_provenance:
        missing = [c for c in ("identifier", "read_level") if c not in fieldnames]
        if missing:
            return fail(f"--require-provenance needs the column(s) {', '.join(missing)} in {args.csv_path}")
        problems = provenance_problems(fieldnames, rows)
        if args.compare:
            missing = [c for c in COMPARE_REQUIRED if c not in fieldnames]
            if missing:
                return fail(f"--compare needs the column(s) {', '.join(missing)} in {args.csv_path}")
            problems += compare_problems(rows)
        if problems:
            for line in problems:
                print(f"error: {line}", file=sys.stderr)
            print(json.dumps({"tool": TOOL, "status": "fail", "exit_code": 1, "problems": problems}))
            return 1

    rows = sort_rows(rows, args.sort_by, args.descending)
    table = to_markdown_table(fieldnames, rows)

    report = None
    if args.compare:
        inp = None
        if args.positioning is not None:
            try:
                inp = json.loads(args.positioning.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                return fail(f"{args.positioning}: {exc}")
            bad = check_positioning_input(inp)
            if bad:
                return fail(f"{args.positioning}: {bad}")
        try:
            report = build_positioning(rows, read_levels(), inp, args.draft, args.user_result)
        except (OSError, ValueError) as exc:  # an unreadable or unsupported draft
            return fail(str(exc))
        # the positioning JSON is written before the table goes to stdout, so a refused output never follows the table
        try:
            args.positioning_out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        except OSError as exc:
            return fail(f"cannot write --positioning-out {args.positioning_out}: {exc}")

    if args.output:
        try:
            args.output.write_text(table + "\n", encoding="utf-8")
        except OSError as exc:
            return fail(f"cannot write --output {args.output}: {exc}")
        if report is None:
            print(f"Wrote {len(rows)} row(s) to {args.output}")
    else:
        print(table)
    if report is not None:
        n = sum(len(p["flags"]) for p in report["comparability"]["flags"])
        if args.output:  # stdout holds nothing else: one JSON summary line (CLI contract)
            print(json.dumps({"tool": TOOL, "status": report["status"], "exit_code": report["exit_code"],
                              "output": str(args.output), "positioning_out": str(args.positioning_out),
                              "rows": len(rows), "declared_field_differences": n,
                              "problems": len(report["problems"])}))
        print(f"positioning ({report['status']}): {n} declared-field difference(s), {len(report['problems'])} "
              f"problem(s); written to {args.positioning_out}", file=sys.stderr)
        return report["exit_code"]

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""List every (citing sentence, key) pair of a draft with the read level its claim type needs; never a support verdict.

Usage: python3 audit_citation_support.py DRAFT [DRAFT ...] [--record LITERATURE.json ...] [--ledger SOURCES.json ...]
                                         [--policy POLICY.json] [--depth quick|standard|audit]
                                         [--traceability COMMUNICATION.json] [--out REPORT.json]

DRAFT files are read as check_citations.py reads them, through the shared parser core/evidence/citations.py: `.tex`
(\\cite-family keys, % comments and the preamble skipped), `.md` (pandoc [@key] citations, bare arXiv: or DOI
identifiers) and `.bib` (resolves keys to identifiers); lines are counted at line endings only. Sentences end at . ! ?
followed by a space (with a citation right after the stop kept in its sentence), at 。！？ without a space, at a blank
line and at a structure command opening a line (a heading, \\begin/\\end of a non-math environment, \\item: blanked, so
its words never pre-fill a claim type); text from \\end{document} on is not read; the abbreviations of the policy never
end one. \\nocite cites no sentence: its keys get no row and are named in the notes. One row per (citing sentence,
key): a group citation \\cite{a,b,c} gives one row per key with a shared locator and group id; a citation that closes
the last sentence of a paragraph is marked paragraph_level (the reader may extend its scope to the paragraph). Each row
carries the resolved source and its read level, a claim type pre-filled from surface cues of the policy
(claim_type_basis "heuristic", or "policy-default" when no cue fires; when cues of several types fire, every one is
listed in claim_type_candidates and the type with the highest minimum read level is pre-filled; the reader confirms or
changes it), the minimum read level the policy requires for that type, read_gap ("read-needed" when the source was
read below that level, "source-not-found" when no record holds it), and verdict "unresolved": a reader records
supported, partially supported, unsupported or unresolved through the claim-evidence mapping; this script never writes
supported. Sentences with no citation and no artifact link that match an unsourced-statement cue are
listed as heuristic candidates (no recall or precision is claimed).

--depth quick: rows and read gaps only; standard (default): also verdict_needed on rows whose claim type the policy
marks (quoted numbers and priority claims by default) and the unsourced candidates; audit: verdict_needed on every row
and traceability_rows ready to merge into a hep-authoring `communication` traceability record (--traceability names an
existing one; rows whose sentence holds one of its occurrence passages get that claim id).

One JSON report (schema_version 1.1.0, assets/citation-support-report.schema.json) on stdout or --out (never an input
path). The default policy is assets/citation-claim-policy.json. Exit codes: 0 every cited source is recorded at or
above the level its row needs; 3 a row needs a read or its source is in no record, no citing sentence was found, or an
\\input/\\include/\\subfile target is not a DRAFT (incomplete: included files are not followed, so name each section
file; they are listed in not_followed); 2 invalid invocation, unreadable or malformed input, invalid policy or record,
or an unwritable --out. Read-only; no lookup; never decides whether a sentence is supported.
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
import bisect
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[2]
sys.dont_write_bytecode = True  # importing plugin packages leaves no __pycache__ (F-10)
if str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))

from contracts.communication_project import output_aliases_input  # noqa: E402
from contracts.schema import validate as schema_validate  # noqa: E402
from core.evidence.citations import (CITE_PATTERN, READ_LEVELS, citation_spans, load_sources, match,  # noqa: E402
                                     nocite_keys, parse_bib, strip_tex_comments)

TOOL = "audit_citation_support"
SCHEMA_VERSION = "1.1.0"
ASSETS = HERE.parent / "assets"
DEFAULT_POLICY = ASSETS / "citation-claim-policy.json"
POLICY_SCHEMA = ASSETS / "citation-claim-policy.schema.json"
DEPTHS = ("quick", "standard", "audit")
SENTENCE_MAX = 500
_CITE_TAIL = r"(?:\s*~?" + CITE_PATTERN + ")*"
SENTENCE_END_RE = re.compile(r"(?P<ascii>[.!?]+[\"'”’)\]]*" + _CITE_TAIL + r"(?=\s|$))"
                             r"|(?P<cjk>[。！？]+[」』）”’\"']*" + _CITE_TAIL + ")")
PARAGRAPH_RE = re.compile(r"\n[ \t]*\n")
NOCITE_RE = re.compile(r"\\nocite\s*\{[^{}]*\}")
# a structure command opening a line: a heading, \begin/\end of a non-math environment, \item. It is blanked (its words
# never pre-fill a claim type) and ends the paragraph before it (T9 F-src-10)
_MATH_ENVS = r"(?:equation|align|alignat|eqnarray|gather|multline|split|flalign|math|displaymath|subequations)\*?"
STRUCTURE_RE = re.compile(
    r"(?m)^[ \t]*\\(?:(?:(?:sub)*section|chapter|(?:sub)?paragraph|part)\*?(?:\[[^\]\n]*\])?"
    r"\{(?:[^{}\n]|\{[^{}\n]*\})*\}"
    r"|(?:begin|end)\{(?!" + _MATH_ENVS + r"\})[^{}\n]*\}(?:\[[^\]\n]*\])?"
    r"|item\b(?:\[[^\]\n]*\])?)")
# a file the draft reads in: \input{x}, \input x, \include{x}, \subfile{x}
INCLUDE_RE = re.compile(r"\\(?:input|include|subfile)(?:\s*\{([^{}\n]+)\}|\s+([^\s{}\\%]+))")
EMPTY_NOTE = ("no citing sentence found; \\input/\\include are not followed (name each section file as a DRAFT): an "
              "audit with no row is incomplete, never a pass")
NOT_FOLLOWED_NOTE = ("\\input/\\include/\\subfile targets that are not DRAFT files were not read (not_followed): name each "
                     "included file as a DRAFT; until then the audit is incomplete")
NOTE = ("rows list where a reader must check support; claim types and unsourced candidates are heuristic; verdicts are "
        "recorded by a reader through the claim-evidence mapping, never by this script")


class InputError(ValueError):
    pass


def read_levels() -> list[str]:
    vocab = json.loads((PLUGIN / "contracts" / "vocab" / "core.json").read_text(encoding="utf-8"))
    return list(vocab["vocabularies"]["verification_levels"])


def load_policy(path: Path) -> dict:
    """The claim-type policy, checked against its schema; every cue must compile."""
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"policy {path}: {exc}") from exc
    rep = schema_validate(policy, str(POLICY_SCHEMA))
    if not rep.ok:
        raise InputError(f"policy {path}: " + "; ".join(f"{f.path}: {f.message}" for f in rep.errors))
    types = policy["claim_types"]
    if policy["default_claim_type"] not in types:
        raise InputError(f"policy {path}: default_claim_type {policy['default_claim_type']!r} is not a claim type")
    unknown = [t for t in policy["cue_order"] if t not in types]
    if unknown:
        raise InputError(f"policy {path}: cue_order names unknown claim types {unknown}")
    compiled = {}
    try:
        for name in policy["cue_order"]:
            compiled[name] = [(c, re.compile(c, re.I)) for c in types[name]["cues"]]
        policy["_unsourced"] = [(c, re.compile(c, re.I)) for c in policy["unsourced_statement_cues"]]
        policy["_artifact"] = [re.compile(c) for c in policy["artifact_link_cues"]]
    except re.error as exc:
        raise InputError(f"policy {path}: a cue is not a valid regular expression: {exc}") from exc
    policy["_cues"] = compiled
    return policy


def _blank(text: str, start: int, end: int) -> str:
    """Text with [start, end) replaced by spaces, newlines kept, so offsets and line numbers stay valid."""
    return text[:start] + re.sub(r"[^\n]", " ", text[start:end]) + text[end:]


def body_text(path: Path) -> tuple[str, list[int]]:
    """(text, cuts): the draft text with, for .tex, comments stripped (lines split at line endings only), the preamble
    and everything from \\end{document} on blanked, and structure commands blanked except the citations inside them;
    cuts are the offsets where a structure command starts or ends (paragraph boundaries). Offsets and line numbers stay
    those of the file."""
    text = path.read_text(encoding="utf-8")
    cuts: list[int] = []
    if path.suffix.lower() == ".tex":
        text = strip_tex_comments(text)
        begin = text.find("\\begin{document}")
        if begin >= 0:
            text = _blank(text, 0, begin + len("\\begin{document}"))
        end = text.find("\\end{document}")
        if end >= 0:
            text = _blank(text, end, len(text))
            cuts.append(end)
        cites = citation_spans(text, ".tex", include_nocite=True)
        for m in list(STRUCTURE_RE.finditer(text)):
            pos = m.start()  # the command, its words and delimiters are blanked; a citation inside its argument is kept
            for sp in cites:  # and gets its own row (T9 N-rr-1)
                if m.start() <= sp["start"] and sp["end"] <= m.end():
                    text = _blank(text, pos, sp["start"])
                    pos = sp["end"]
            text = _blank(text, pos, m.end())
            cuts += [m.start(), m.end()]
    return text, cuts


def not_followed(path: Path, text: str, drafts: list[Path]) -> list[dict]:
    """The \\input/\\include/\\subfile targets of a .tex body that are not among the DRAFT files (resolved against the
    draft's folder, with and without .tex, or matching the end of a DRAFT path)."""
    named = {d.resolve() for d in drafts}
    posix = [d.as_posix() for d in drafts]
    newlines = [i for i, ch in enumerate(text) if ch == "\n"]
    out = []
    for m in INCLUDE_RE.finditer(text):
        target = (m.group(1) or m.group(2)).strip()
        cands = [path.parent / target, path.parent / (target + ".tex")]
        if any(c.resolve() in named for c in cands) or \
                any(d == t or d.endswith("/" + t) for d in posix for t in (target, target + ".tex")):
            continue
        out.append({"locator": {"file": path.name, "line": bisect.bisect_left(newlines, m.start()) + 1},
                    "target": target})
    return out


def _ends_with_abbreviation(text: str, stop: int, abbreviations: list[str]) -> bool:
    head = text[:stop + 1]
    low = head.lower()
    for a in abbreviations:
        if low.endswith(a.lower()) and (len(head) == len(a) or not head[-len(a) - 1].isalnum()):
            return True
    return bool(re.search(r"(?:^|[\s(~])[A-Z]\.$", head))  # an initial: "A. Author"


def sentences(text: str, abbreviations: list[str], breaks: list[int] | tuple = ()) -> list[dict]:
    """Sentence spans {start, end, paragraph, index_in_paragraph}; end punctuation is not assumed to be English. A blank
    line and every offset in breaks (structure commands) end a paragraph."""
    out: list[dict] = []
    bounds = sorted({0, len(text), *(m.end() for m in PARAGRAPH_RE.finditer(text)),
                     *(c for c in breaks if 0 < c < len(text))})
    for p, (ps, pe) in enumerate(zip(bounds, bounds[1:])):
        para = text[ps:pe]
        cuts, cur = [], 0
        for m in SENTENCE_END_RE.finditer(para):
            if m.group("ascii") and _ends_with_abbreviation(para, m.start(), abbreviations):
                continue
            cuts.append((cur, m.end()))
            cur = m.end()
        cuts.append((cur, len(para)))
        idx = 0
        for s, e in cuts:
            if para[s:e].strip():
                out.append({"start": ps + s, "end": ps + e, "paragraph": p, "index": idx})
                idx += 1
    for s in out:  # the number of sentences of its paragraph
        s["of"] = sum(1 for t in out if t["paragraph"] == s["paragraph"])
    return out


def clean(text: str) -> str:
    t = re.sub(r"\s+", " ", text).strip()
    return t if len(t) <= SENTENCE_MAX else t[:SENTENCE_MAX - 1] + "…"


def prefill_claim_type(sentence: str, policy: dict) -> tuple[str, str, str | None, list[str]]:
    """(claim type, basis, cue, candidates): every claim type whose cue matches is a candidate (in cue_order); the one
    with the highest minimum read level is pre-filled, ties going to the first in cue_order (T9 F-src-1: a number that
    is also interpreted gets the interpretation's bar). Heuristic, never a decision."""
    rank = {lv: i for i, lv in enumerate(READ_LEVELS)}
    hits: list[tuple[str, str]] = []
    for name in policy["cue_order"]:
        cue = next((c for c, rx in policy["_cues"][name] if rx.search(sentence)), None)
        if cue is not None:
            hits.append((name, cue))
    if not hits:
        return policy["default_claim_type"], "policy-default", None, []
    best = max(hits, key=lambda h: (rank[policy["claim_types"][h[0]]["min_read_level"]], -hits.index(h)))
    return best[0], "heuristic", best[1], [h[0] for h in hits]


def load_traceability(path: Path) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    ext = doc.get("extension") if isinstance(doc, dict) and doc.get("artifact_type") == "communication" else doc
    if not isinstance(ext, dict) or not isinstance(ext.get("occurrences", []), list) or "traceability_version" not in ext:
        raise InputError(f"{path} is not a communication traceability record (artifact or extension with traceability_version)")
    return [o for o in ext.get("occurrences", []) if isinstance(o, dict) and isinstance(o.get("passage"), str)
            and o["passage"].strip() and isinstance(o.get("claim_id"), str) and o["claim_id"]]


def audit(drafts: list[Path], records: list[Path], ledgers: list[Path], policy: dict, depth: str,
          traceability: Path | None = None) -> dict:
    levels = read_levels()
    rank = {lv: i for i, lv in enumerate(levels)}
    sources = load_sources(records, ledgers)
    bib: dict = {}
    for p in drafts:
        if p.suffix.lower() == ".bib":
            bib.update(parse_bib(p.read_text(encoding="utf-8")))
        elif p.suffix.lower() not in (".tex", ".md"):
            raise InputError(f"{p}: unsupported draft type {p.suffix!r} (use .tex, .md or .bib)")
    occurrences = load_traceability(traceability) if traceability else []
    abbreviations = policy["no_split_abbreviations"]
    rows, unsourced, skipped, nocited = [], [], [], []
    for p in drafts:
        suffix = p.suffix.lower()
        if suffix == ".bib":
            continue
        text, cuts = body_text(p)
        if suffix == ".tex":
            skipped += not_followed(p, text, drafts)
            nocited += [k for k in nocite_keys(text) if k not in nocited]
        newlines = [i for i, ch in enumerate(text) if ch == "\n"]
        spans = citation_spans(text, suffix)
        sents = sentences(text, abbreviations, cuts)
        starts = [s["start"] for s in sents]
        by_sentence: dict[int, list[dict]] = {}
        for sp in spans:
            i = bisect.bisect_right(starts, sp["start"]) - 1
            if i < 0:
                continue
            if text[sents[i]["start"]:sp["start"]].strip() == "" and i > 0 and \
                    sents[i - 1]["paragraph"] == sents[i]["paragraph"]:
                i -= 1  # a citation opening a sentence belongs to the one it follows ("... measured. \cite{x}")
            by_sentence.setdefault(i, []).append(sp)
        for i, s in enumerate(sents):
            raw = text[s["start"]:s["end"]]
            cited = by_sentence.get(i, [])
            plain = raw
            for sp in sorted(cited, key=lambda x: -x["start"]):  # cue matching never sees citation keys
                a, b = sp["start"] - s["start"], sp["end"] - s["start"]
                if 0 <= a <= len(plain):
                    plain = plain[:a] + " " + plain[b:]
            sentence = clean(NOCITE_RE.sub(" ", raw))  # a \\nocite cites no sentence and is not its text (F-src-8)
            if not cited:
                if depth != "quick" and not any(rx.search(raw) for rx in policy["_artifact"]):
                    cue = next((c for c, rx in policy["_unsourced"] if rx.search(plain)), None)
                    if cue:
                        line = bisect.bisect_left(newlines, s["start"] + len(raw) - len(raw.lstrip())) + 1
                        unsourced.append({"locator": {"file": p.name, "line": line}, "sentence": sentence,
                                          "cue": cue, "basis": "heuristic"})
                continue
            ctype, basis, cue, candidates = prefill_claim_type(plain, policy)
            needed = policy["claim_types"][ctype]["min_read_level"]
            tail_after = lambda sp: re.sub(r"[\s.,;:!?。！？~)\]]", "", text[sp["end"]:s["end"]])  # noqa: E731
            for g, sp in enumerate(cited):
                line = bisect.bisect_left(newlines, sp["start"]) + 1
                later = [o for o in cited if o["start"] > sp["start"]]
                tail = tail_after(sp)
                for o in later:
                    tail = tail.replace(re.sub(r"[\s.,;:!?~)\]]", "", text[o["start"]:o["end"]]), "")
                paragraph_level = s["of"] > 1 and s["index"] == s["of"] - 1 and tail == ""
                group_id = f"{p.name}:{line}:{sp['start']}"
                for value in sp["values"]:
                    ids = bib.get(value) if sp["kind"] == "key" else sp["identifiers"]
                    src, how = match({"kind": sp["kind"], "value": value, "identifiers": ids or {}}, sources)
                    level = src["level"] if src else None
                    if src is None:
                        gap = "source-not-found"
                    elif rank.get(level, 0) < rank[needed]:
                        gap = "read-needed"
                    else:
                        gap = None
                    row = {"row_id": f"{p.name}#s{i + 1}:{value}", "locator": {"file": p.name, "line": line},
                           "sentence": sentence, "key": value, "citation_kind": sp["kind"],
                           "group": {"id": group_id, "size": len(sp["values"])} if len(sp["values"]) > 1 else None,
                           "paragraph_level": paragraph_level,
                           "source": ({"source_id": src["id"], "origin": src["origin"], "matched_by": how,
                                       "verification_date": src["date"]} if src else None),
                           "read_level": level, "claim_type": ctype, "claim_type_basis": basis, "claim_type_cue": cue,
                           "claim_type_candidates": candidates,
                           "min_read_level": needed, "read_gap": gap, "verdict": "unresolved",
                           "verdict_needed": (depth == "audit" or
                                              (depth == "standard" and policy["claim_types"][ctype]["verdict_at_standard"]))}
                    if depth == "audit" and occurrences:
                        hits = sorted({o["claim_id"] for o in occurrences if clean(o["passage"]) in clean(raw)})
                        row["traceability_claim_ids"] = hits
                    rows.append(row)
    seen: dict[str, int] = {}
    for r in rows:  # the same key cited twice in one sentence: row ids stay unique
        seen[r["row_id"]] = seen.get(r["row_id"], 0) + 1
        if seen[r["row_id"]] > 1:
            r["row_id"] += f"@{seen[r['row_id']]}"
    read_needed = [r["row_id"] for r in rows if r["read_gap"] == "read-needed"]
    not_found = [r["row_id"] for r in rows if r["read_gap"] == "source-not-found"]
    status, code = ("incomplete", 3) if (read_needed or not_found or not rows or skipped) else ("pass", 0)
    notes = [NOTE]
    if not rows:
        notes.append(EMPTY_NOTE)
    if skipped:
        notes.append(NOT_FOLLOWED_NOTE)
    if nocited:
        notes.append("\\nocite keys cite no sentence and get no row: " + ", ".join(nocited))
    if depth == "quick":
        notes.append("depth quick: no verdict is asked for and unsourced statements were not listed")
    rep = {"schema_version": SCHEMA_VERSION, "report_type": "citation-support-audit", "tool": TOOL,
           "status": status, "exit_code": code, "depth": depth,
           "policy": {"policy_version": policy["policy_version"], "path": policy["_path"]},
           "inputs": {"drafts": [str(p) for p in drafts], "records": [str(p) for p in records],
                      "ledgers": [str(p) for p in ledgers], "traceability": str(traceability) if traceability else None},
           "rows": rows, "read_needed": read_needed, "source_not_found": not_found, "not_followed": skipped,
           "unsourced_statements": unsourced if depth != "quick" else None,
           "counts": {"rows": len(rows), "read_needed": len(read_needed), "source_not_found": len(not_found),
                      "not_followed": len(skipped),
                      "verdict_needed": sum(r["verdict_needed"] for r in rows),
                      "paragraph_level": sum(r["paragraph_level"] for r in rows),
                      "unsourced_candidates": len(unsourced) if depth != "quick" else None},
           "checks_not_run": [{"check": "claim-support", "reason": "whether a source supports a sentence is a reading "
                               "task; a reader records the verdict through the claim-evidence mapping"},
                              {"check": "online-lookup", "reason": "offline; lookups are hep-citations' own, through the host's tools"}],
           "notes": notes}
    if depth == "audit":
        rep["traceability_rows"] = [
            {"row_id": r["row_id"], "document": r["locator"]["file"], "locator": f"line:{r['locator']['line']}",
             "passage": r["sentence"], "evidence_edge_candidate": {
                 "target_kind": "source", "target": r["source"]["source_id"] if r["source"] else None,
                 "locator": None, "role": None},
             "policy_claim_type": r["claim_type"], "claim_type_basis": r["claim_type_basis"],
             "traceability_claim_ids": r.get("traceability_claim_ids", [])} for r in rows]
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="audit_citation_support.py", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("drafts", type=Path, nargs="*", help="draft files: .tex, .md, and .bib to resolve keys")
    ap.add_argument("--record", type=Path, action="append", default=[], help="literature-record artifact (repeatable)")
    ap.add_argument("--ledger", type=Path, action="append", default=[], help="evidence-ledger sources.json (repeatable)")
    ap.add_argument("--policy", type=Path, default=DEFAULT_POLICY, help="claim-type policy (default: assets/citation-claim-policy.json)")
    ap.add_argument("--depth", choices=DEPTHS, default="standard")
    ap.add_argument("--traceability", type=Path, help="existing communication traceability record (audit depth)")
    ap.add_argument("--out", type=Path, help="write the report here instead of stdout (never an input path)")
    try:
        args = ap.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        return 2 if exc.code else 0

    def fail(msg: str) -> int:
        print(json.dumps({"schema_version": SCHEMA_VERSION, "report_type": "citation-support-audit", "tool": TOOL,
                          "status": "input-error", "exit_code": 2, "error": msg}, indent=1))
        print(f"error: {msg}", file=sys.stderr)
        return 2
    if not any(p.suffix.lower() in (".tex", ".md") for p in args.drafts):
        return fail("name at least one draft file (.tex or .md)")
    inputs = args.drafts + args.record + args.ledger + [args.policy] + ([args.traceability] if args.traceability else [])
    for p in inputs:
        if not p.is_file():
            return fail(f"{p} is not a readable file")
    if args.out is not None and output_aliases_input(args.out, inputs):
        return fail(f"--out {args.out} names an input; inputs are never overwritten")
    try:
        policy = load_policy(args.policy)
        policy["_path"] = str(args.policy)
        rep = audit(args.drafts, args.record, args.ledger, policy, args.depth, args.traceability)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return fail(f"cannot read an input: {exc}")
    except ValueError as exc:
        return fail(str(exc))
    except (TypeError, AttributeError) as exc:  # a malformed input the checks above did not name (T9 F-tools-8)
        return fail(f"malformed input: {type(exc).__name__}: {exc}")
    text = json.dumps(rep, indent=1, ensure_ascii=False) + "\n"
    if args.out:
        try:
            args.out.write_text(text, encoding="utf-8")
        except OSError as exc:
            return fail(f"cannot write --out {args.out}: {exc}")
        print(json.dumps({"status": rep["status"], "exit_code": rep["exit_code"], "out": str(args.out),
                          "counts": rep["counts"]}))
    else:
        sys.stdout.write(text)
    return rep["exit_code"]


if __name__ == "__main__":
    sys.exit(main())

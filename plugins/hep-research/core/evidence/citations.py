"""Citation parsing of drafts and matching of citations to literature records and evidence ledgers.

Reads the citation syntax of `.tex` drafts (\\cite-family keys, % comments skipped), `.bib` files (entry keys with
their doi, eprint and INSPIRE fields) and `.md` drafts (pandoc `[@key]` citations and bare `arXiv:` or DOI
identifiers), and loads the sources of hep-citations `literature-record` artifacts and profile evidence ledgers.
Moved from skills/hep-authoring/scripts/check_citations.py (paper-quality C2), so the citation check and
hep-citations' citation-context audit read a draft the same way. `citation_spans` is new: the same syntax with
character offsets, for tools that need the text around a citation. Review fixes: every command whose name contains
"cite" or "Cite" is read (natbib, biblatex \\parencite, \\textcite, \\autocite, \\footcite, \\Cite...), with up to
two optional arguments, biblatex's (pre)(post) arguments and every group of a multicite (\\cites{a}{b}); `match`
returns the matching source with the highest read level, whatever the order of the inputs. Library module; standard
library only; never a lookup, never a judgement of what a source supports.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from core.evidence.identifiers import identifiers_of, keys_of, normalize_arxiv, normalize_doi

# a citation command: any name holding "cite"/"Cite" (\cite, \citep, \nocite, \parencite, \textcite, \autocite, \footcite,
# \Cite, \Citep, \supercite, \cites...), a star, biblatex's (pre)(post) multicite arguments, up to two [..] arguments and
# a {keys} group; group 1 holds the keys of the first group. CITE_GROUP_RE reads each further group of a multicite
# command (a name ending in "cites"), e.g. \cites[see]{a}[p.~2]{b}.
CITE_COMMAND = r"\\[A-Za-z]*[Cc]ite[A-Za-z]*\*?(?:\([^)]*\)){0,2}"
CITE_GROUP = r"(?:\[[^\]]*\]){0,2}\{([^}]*)\}"
CITE_RE = re.compile(CITE_COMMAND + CITE_GROUP)
CITE_GROUP_RE = re.compile(CITE_GROUP)
# a whole citation, every multicite group included, without capture groups: for patterns built around a citation
CITE_PATTERN = CITE_COMMAND + r"(?:(?:\[[^\]]*\]){0,2}\{[^}]*\})+"
PANDOC_RE = re.compile(r"\[[^\]]*@[^\]]*\]")
PANDOC_KEY_RE = re.compile(r"-?@([\w:.#$%&\-+?<>~/]+)")
ARXIV_TEXT_RE = re.compile(r"\barXiv:\s*((?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?)", re.I)
# a DOI may hold balanced parentheses (10.1016/S0168-9002(03)01368-8); an unbalanced ")" ends it, as in "(doi:10.x/y)"
DOI_TEXT_RE = re.compile(r"(?:\bdoi:\s*|https?://(?:dx\.)?doi\.org/)(10\.\d{4,9}/(?:[^\s\]\[()>,;\"'}]|\([^\s()]*\))+)",
                         re.I)
BIB_ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.S)
BIB_FIELD_RE = re.compile(r"(\w+)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|(\d+))", re.S)
DRAFT_SUFFIXES = (".tex", ".bib", ".md")
# contracts/vocab/core.json verification_levels, lowest first (tests/core/test_evidence_citations.py keeps the two
# equal; core does not read contracts)
READ_LEVELS = ("not-verified", "not-opened", "metadata-only", "abstract+metadata", "page", "full-text")


def tex_citations(text: str):
    """(start, end, keys) of each citation command of a comment-stripped .tex text; a multicite command (a name ending
    in "cites") gives one span holding the keys of all its groups."""
    for m in CITE_RE.finditer(text):
        keys = [k.strip() for k in m.group(1).split(",")]
        end = m.end()
        name = m.group(0)[1:].split("{", 1)[0].split("[", 1)[0].split("(", 1)[0].rstrip("*")
        if name.lower().endswith("cites"):
            while (g := CITE_GROUP_RE.match(text, end)) is not None:
                keys += [k.strip() for k in g.group(1).split(",")]
                end = g.end()
        yield m.start(), end, [k for k in keys if k]


def strip_tex_comments(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*$", "", line) for line in text.splitlines())


def parse_bib(text: str) -> dict:
    """{key: {doi, arxiv, arxiv_version, inspire}} of the entries of a .bib text (string, comment, preamble skipped)."""
    out = {}
    starts = list(BIB_ENTRY_RE.finditer(text))
    for i, m in enumerate(starts):
        if m.group(1).lower() in ("string", "comment", "preamble"):
            continue
        body = text[m.end():starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        fields = {f.group(1).lower(): (f.group(2) or f.group(3) or f.group(4) or "").strip() for f in BIB_FIELD_RE.finditer(body)}
        arx = normalize_arxiv(fields.get("eprint", "")) if fields.get("archiveprefix", "arxiv").lower() == "arxiv" else None
        out[m.group(2)] = {"doi": normalize_doi(fields.get("doi")), "arxiv": arx[0] if arx else None,
                           "arxiv_version": arx[1] if arx else None,
                           "inspire": fields.get("inspire") or None}
    return out


def extract(paths: list[Path]) -> tuple[list[dict], dict]:
    """(citations, bib) from the drafts: one citation per cited key or bare identifier, with every location."""
    texts = {p: p.read_text(encoding="utf-8") for p in paths}
    bib: dict = {}
    for p, t in texts.items():
        if p.suffix.lower() == ".bib":
            bib.update(parse_bib(t))
    found: dict[str, dict] = {}

    def add(kind: str, value: str, where: str, ids: dict | None = None):
        c = found.setdefault(f"{kind}:{value}", {"kind": kind, "value": value, "locations": [], "identifiers": ids or {}})
        if where not in c["locations"]:
            c["locations"].append(where)
    for p, t in texts.items():
        suffix = p.suffix.lower()
        if suffix == ".tex":
            for n, line in enumerate(strip_tex_comments(t).splitlines(), 1):
                for _start, _end, keys in tex_citations(line):
                    for key in keys:
                        add("key", key, f"{p.name}:{n}", bib.get(key))
        elif suffix == ".md":
            for n, line in enumerate(t.splitlines(), 1):
                for block in PANDOC_RE.findall(line):
                    for key in PANDOC_KEY_RE.findall(block):
                        add("key", key.rstrip(".,;"), f"{p.name}:{n}", bib.get(key.rstrip(".,;")))
                for m in ARXIV_TEXT_RE.finditer(line):
                    a = normalize_arxiv(m.group(1))
                    if a:
                        add("arxiv", m.group(1), f"{p.name}:{n}", {"arxiv": a[0], "arxiv_version": a[1]})
                for m in DOI_TEXT_RE.finditer(line):
                    add("doi", m.group(1).rstrip("."), f"{p.name}:{n}", {"doi": normalize_doi(m.group(1).rstrip("."))})
        elif suffix != ".bib":  # a .bib only resolves keys; an uncited entry is check_manuscript.py's finding

            raise ValueError(f"{p}: unsupported draft type {p.suffix!r} (use .tex, .bib or .md)")
    return list(found.values()), bib


def citation_spans(text: str, suffix: str) -> list[dict]:
    """Citations of one draft text with character offsets, in text order: {start, end, kind, values, identifiers}.

    The syntax is the one extract() reads: for `.tex` the text must already be comment-stripped by the caller
    (strip_tex_comments keeps the line structure); a group citation \\cite{a,b} is one span with several values; for
    `.md` a pandoc block [@a; @b] is one span, a bare arXiv or DOI identifier one span each. `identifiers` holds the
    normalized identifiers of a bare identifier (keys are resolved by the caller through parse_bib)."""
    suffix = suffix.lower()
    spans: list[dict] = []
    if suffix == ".tex":
        for start, end, keys in tex_citations(text):
            if keys:
                spans.append({"start": start, "end": end, "kind": "key", "values": keys, "identifiers": {}})
    elif suffix == ".md":
        for m in PANDOC_RE.finditer(text):
            keys = [k.rstrip(".,;") for k in PANDOC_KEY_RE.findall(m.group(0))]
            if keys:
                spans.append({"start": m.start(), "end": m.end(), "kind": "key", "values": keys, "identifiers": {}})
        for m in ARXIV_TEXT_RE.finditer(text):
            a = normalize_arxiv(m.group(1))
            if a:
                spans.append({"start": m.start(), "end": m.end(), "kind": "arxiv", "values": [m.group(1)],
                              "identifiers": {"arxiv": a[0], "arxiv_version": a[1]}})
        for m in DOI_TEXT_RE.finditer(text):
            v = m.group(1).rstrip(".")
            spans.append({"start": m.start(), "end": m.end() - (len(m.group(1)) - len(v)),
                          "kind": "doi", "values": [v], "identifiers": {"doi": normalize_doi(v)}})
    else:
        raise ValueError(f"unsupported draft type {suffix!r} for citation spans (use .tex or .md)")
    return sorted(spans, key=lambda s: s["start"])


def load_sources(records: list[Path], ledgers: list[Path]) -> list[dict]:
    """Every source of the records and ledgers with its origin, read level, date and identifiers."""
    out = []
    for path in records:
        doc = json.loads(path.read_text(encoding="utf-8"))
        rec = doc.get("extension") if isinstance(doc, dict) and doc.get("artifact_type") == "literature-record" else doc
        if not isinstance(rec, dict) or rec.get("record_version") != "1.0.0" or not isinstance(rec.get("sources"), dict):
            raise ValueError(f"{path} is not a literature record (a literature-record artifact or record_version 1.0.0)")
        for sid, s in rec["sources"].items():
            if not isinstance(s, dict):
                raise ValueError(f"{path}: source {sid!r} is not an object (a literature record maps ids to source objects)")
            ids = s.get("identifiers") if isinstance(s.get("identifiers"), dict) else {}
            if "dois" in ids or "arxiv_ids" in ids:  # still in ledger form
                ids = identifiers_of(s, top_level_inspire=True)
            out.append({"origin": str(path), "id": sid, "level": s.get("verification_level"),
                        "date": s.get("verification_date"), "key": s.get("citation_key"),
                        "ids": {k: ids.get(k) for k in ("doi", "arxiv", "arxiv_version", "inspire")}})
    for path in ledgers:
        doc = json.loads(path.read_text(encoding="utf-8"))
        rows = doc.get("sources") if isinstance(doc, dict) else doc
        if not isinstance(rows, list):
            raise ValueError(f"{path} is not an evidence ledger (a JSON array of sources, or an object with 'sources')")
        for s in rows:
            if isinstance(s, dict) and isinstance(s.get("id"), str):
                out.append({"origin": str(path), "id": s["id"], "level": s.get("verification_level"),
                            "date": s.get("verification_date") or s.get("access_date"), "key": s.get("citation_key"),
                            "ids": identifiers_of(s, top_level_inspire=True)})
    return out


def _best(candidates: list[dict]) -> dict | None:
    """The candidate with the highest read level (READ_LEVELS order; an unknown or missing level ranks lowest); ties
    keep the first in the given order, so the result never depends on which source is listed first otherwise."""
    rank = {lv: i for i, lv in enumerate(READ_LEVELS)}
    best = None
    for s in candidates:
        if best is None or rank.get(s.get("level"), -1) > rank.get(best.get("level"), -1):
            best = s
    return best


def match(citation: dict, sources: list[dict]) -> tuple[dict | None, str]:
    """(source, how) for a citation {kind, value, identifiers}: stable identifiers first, then a stored citation key;
    among several matching sources the one with the highest read level."""
    ids = {k: v for k, v in (citation.get("identifiers") or {}).items() if v}
    keys = keys_of(ids)
    s = _best([s for s in sources if keys & keys_of(s["ids"])])
    if s is not None:
        return s, "identifier"
    if citation["kind"] == "key":
        s = _best([s for s in sources if s.get("key") and s["key"] == citation["value"]])
        if s is not None:
            return s, "citation key"
    return None, ""

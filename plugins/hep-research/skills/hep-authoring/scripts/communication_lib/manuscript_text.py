"""Manuscript reader for the structure checks (check_manuscript.py --structure, check_paper_plan.py plan-structure).

read_manuscript(path) reads a LaTeX main file through its literal includes (\\input, \\include, \\subfile, \\import,
plain \\input name; names resolved against the build root as TeX does, nothing outside the project root opened) or a
Markdown file, and returns a Manuscript: the text in reading order (comments removed, verbatim and code blanked, line
count kept), a map from offsets back to file and line, the regions (document body, abstract, conclusions, title block,
bibliography), the headings, the floats with their labels and captions, and the cross-references.

Markdown conventions read: ATX headings (# ...); figures ![caption](file){#fig:label} and table captions
"Table: caption {#tbl:label}" or ": caption {#tbl:label}" (pandoc-crossref); references @fig:label, @tbl:label and
\\ref{...}; $...$ and $$...$$ math. A YAML front-matter abstract is not read (use an "Abstract" heading).
Standard library only; read-only."""
from __future__ import annotations

import bisect
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

PATTERNS_FILE = Path(__file__).resolve().parents[2] / "assets" / "paper" / "manuscript-definition-patterns.json"
MD_SUFFIXES = (".md", ".markdown")
TEX_SUFFIXES = (".tex", ".ltx", ".latex")

# a % after an even number of backslashes (none, or the line break \\) starts a comment; the pairs are kept
_COMMENT = re.compile(r"(?<!\\)((?:\\\\)*)%.*")
_VERBATIM = re.compile(r"\\begin\{(verbatim\*?|Verbatim|lstlisting|minted|alltt|comment)\}.*?\\end\{\1\}", re.S)
_INCLUDE = re.compile(r"\\(input|include|subfile)\s*\{([^}]*)\}|\\(input|include)(?![A-Za-z@])\s+([^\s\\{}%]+)"
                      r"|\\(?:sub)?import\s*\{([^}]*)\}\s*\{([^}]*)\}")
_HEADING_TEX = re.compile(r"\\(part|chapter|section|subsection|subsubsection)\*?\s*(?:\[[^\]]*\])?\s*\{")
_LEVEL = {"part": 0, "chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4}
_FLOAT_TEX = re.compile(r"\\begin\{(figure|table|sidewaysfigure|sidewaystable|wrapfigure|wraptable)(\*?)\}(.*?)\\end\{\1\2\}", re.S)
_LABEL = re.compile(r"\\label\s*\{([^}]+)\}")
_REF = re.compile(r"\\(?:ref|eqref|autoref|pageref|nameref|vref|Vref|cref|Cref|cpageref|Cpageref|labelcref|subref)\*?\s*\{([^}]+)\}")
_MD_REF = re.compile(r"(?<![\w@])@((?:fig|tbl|sec|eq):[A-Za-z0-9_:\-.]*[A-Za-z0-9_])")
_MD_FIG = re.compile(r"!\[((?:[^\[\]]|\[[^\]]*\])*)\]\([^)]*\)\s*\{[^}]*#(fig:[^\s}]+)[^}]*\}")
_MD_TBL = re.compile(r"^[ \t]*(?:Table)?:[ \t]*(.*?)\{[^}\n]*#(tbl:[^\s}]+)[^}\n]*\}[ \t]*$", re.M)
_MD_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$", re.M)
_MD_FENCE = re.compile(r"^(```|~~~).*?^\1[ \t]*$", re.M | re.S)
_MD_CODE = re.compile(r"`[^`\n]+`")
_MD_FRONT = re.compile(r"\A---\n.*?\n(?:---|\.\.\.)[ \t]*\n", re.S)
MATH = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|(?<![\\$])\$(?!\$)(.+?)(?<![\\$])\$|\\\((.+?)\\\)"
                  r"|\\begin\{(equation|align|gather|multline|eqnarray|displaymath|math|split)(\*?)\}(.*?)\\end\{\5\6\}", re.S)
_TITLE_CMDS = re.compile(r"\\(?:title|author|affiliation|address|institute|email|thanks|date|keywords|pacs|collaboration|"
                         r"altaffiliation|correspondingauthor|shorttitle|shortauthors)\s*(?:\[[^\]]*\])?\s*\{")
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]")
# A word: letters of any script (accents and combining marks included) and digits; CJK is removed before (one unit per
# character). Hyphen, en-dash (also LaTeX --) and apostrophe compounds count as one word; an em-dash separates.
_WORD = re.compile(r"(?:[^\W_]|[\u0300-\u036f])+(?:(?:['\u2019\u2010\u2011\u2013]|-{1,2})(?:[^\W_]|[\u0300-\u036f])+)*")

COUNTING_CONVENTION = ("units = words (runs of letters of any script, accented letters included, and digits; hyphen, "
                       "en-dash and apostrophe compounds as one) "
                       "+ one per CJK character (Han, kana, hangul) + one per inline formula; display equations, floats "
                       "(figures, tables and their captions), LaTeX commands, comments and headings are not counted")


def load_data(path: Path = PATTERNS_FILE) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def blank(text: str, start: int, end: int) -> str:
    """text with [start, end) replaced by spaces, newlines kept (offsets and line numbers stay valid)."""
    return text[:start] + re.sub(r"[^\n]", " ", text[start:end]) + text[end:]


def blank_many(text: str, spans) -> str:
    """blank() for many spans in one pass."""
    out = list(text)
    for a, z in spans:
        for i in range(max(a, 0), min(z, len(out))):
            if out[i] != "\n":
                out[i] = " "
    return "".join(out)


def balanced(text: str, i: int, open_ch: str = "{", close_ch: str = "}") -> int | None:
    """Offset just past the group that opens at text[i] (== open_ch), or None when unbalanced."""
    if i >= len(text) or text[i] != open_ch:
        return None
    depth = 0
    for j in range(i, len(text)):
        c = text[j]
        if c == "\\":
            continue
        if c == open_ch and (j == 0 or text[j - 1] != "\\"):
            depth += 1
        elif c == close_ch and (j == 0 or text[j - 1] != "\\"):
            depth -= 1
            if depth == 0:
                return j + 1
    return None


def strip_tex(text: str) -> str:
    """Comments removed and verbatim bodies blanked, line count kept."""
    text = "\n".join(_COMMENT.sub(r"\1", line) for line in text.split("\n"))
    return _VERBATIM.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


@dataclass
class Manuscript:
    path: Path
    format: str                     # "tex" or "md"
    text: str                       # reading order, comments removed, verbatim/code blanked
    segments: list = field(default_factory=list)   # [(offset, file, first_line)]
    unresolved: list = field(default_factory=list)  # includes not followed
    files: list = field(default_factory=list)
    body: tuple = (0, 0)            # document body span
    abstract: list = field(default_factory=list)    # [(start, end)]
    masked_blocks: list = field(default_factory=list)  # title block, bibliography: [(start, end)]
    bib_starts: list = field(default_factory=list)  # where a bibliography begins (ends the last section)
    headings: list = field(default_factory=list)    # dicts: title, level, start, content_start, end, appendix
    floats: list = field(default_factory=list)      # dicts: kind, labels, start, end, caption
    refs: list = field(default_factory=list)        # [(offset, key)]

    def loc(self, pos: int) -> str:
        if not self.segments:
            return f"{self.path.name}:{self.text.count(chr(10), 0, pos) + 1}"
        i = bisect.bisect_right([s[0] for s in self.segments], pos) - 1
        off, f, line = self.segments[max(i, 0)]
        return f"{Path(f).name}:{line + self.text.count(chr(10), off, pos)}"

    def conclusions(self, patterns: dict) -> list:
        pats = [re.compile(p, re.I) for p in patterns["section_titles"]["conclusions"]]
        return [(h["content_start"], h["end"]) for h in self.headings
                if any(p.search(normalize_title(h["title"])) for p in pats)]

    def in_spans(self, pos: int, spans) -> bool:
        return any(a <= pos < b for a, b in spans)


def normalize_title(title: str) -> str:
    t = re.sub(r"\\[A-Za-z]+\*?", " ", title)
    t = re.sub(r"[{}~]", " ", t)
    t = re.sub(r"^\s*(?:[0-9]+(?:\.[0-9]+)*|[IVX]+|[A-Z])[.)]?\s+", "", t.strip())
    return re.sub(r"\s+", " ", t).strip().lower()


# ------------------------------------------------------------------ LaTeX


def _tex_file(name: str, build_root: Path) -> Path:
    cand = build_root / name
    if name.endswith(".tex"):
        return cand
    with_tex = cand.with_name(cand.name + ".tex")
    return with_tex if with_tex.is_file() or not cand.is_file() else cand


def _flatten(path: Path, build_root: Path, project_root: Path) -> tuple[str, list, list, list]:
    parts, segments, unresolved, files = [], [], [], []
    length = [0]

    def emit(chunk: str, f: Path, line: int):
        if chunk:
            segments.append((length[0], str(f), line))
            parts.append(chunk)
            length[0] += len(chunk)

    def visit(f: Path, stack: tuple):
        files.append(f)
        try:
            text = strip_tex(f.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            unresolved.append({"file": str(f), "line": 0, "raw": str(f), "reason": str(exc)})
            return
        pos, line = 0, 1
        for m in _INCLUDE.finditer(text):
            if m.group(5) is not None:
                raw, directory = m.group(6), m.group(5)
            else:
                raw, directory = (m.group(2) if m.group(2) is not None else m.group(4)), ""
            name = (directory + raw).strip()
            at = line + text.count("\n", pos, m.start())
            emit(text[pos:m.start()], f, line)
            pos, line = m.end(), at + text.count("\n", m.start(), m.end())
            if "\\" in name or "#" in name:
                unresolved.append({"file": str(f), "line": at, "raw": raw, "reason": "file name produced by a macro"})
                continue
            child = _tex_file(name, build_root).resolve()
            if not (child == project_root or project_root in child.parents):
                unresolved.append({"file": str(f), "line": at, "raw": raw, "reason": "outside the project root; not opened"})
            elif not child.is_file():
                unresolved.append({"file": str(f), "line": at, "raw": raw, "reason": f"{child} does not exist"})
            elif child in stack:
                unresolved.append({"file": str(f), "line": at, "raw": raw, "reason": "include cycle"})
            else:
                emit("\n", f, at)
                visit(child, stack + (child,))
                emit("\n", f, at)
        emit(text[pos:], f, line)

    visit(path, (path,))
    return "".join(parts), segments, unresolved, files


def _group_after(text: str, m) -> tuple[int, int] | None:
    """The braced argument whose "{" ends match m: (content_start, end_after_close)."""
    end = balanced(text, m.end() - 1)
    return (m.end(), end) if end else None


def _read_tex(path: Path, build_root: Path, project_root: Path) -> Manuscript:
    text, segments, unresolved, files = _flatten(path, build_root, project_root)
    return tex_regions(Manuscript(path, "tex", text, segments, unresolved, files))


def tex_regions(ms: Manuscript) -> Manuscript:
    """Fill the regions, headings, floats and references of a LaTeX text."""
    text = ms.text
    b = re.search(r"\\begin\{document\}", text)
    e = re.search(r"\\end\{document\}", text)
    ms.body = (b.end() if b else 0, e.start() if e else len(text))
    for m in re.finditer(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", text, re.S):
        ms.abstract.append((m.start(1), m.end(1)))
    for m in re.finditer(r"\\abstract\s*\{", text):
        g = _group_after(text, m)
        if g:
            ms.abstract.append((g[0], g[1] - 1))
    for m in _TITLE_CMDS.finditer(text):
        g = _group_after(text, m)
        if g:
            ms.masked_blocks.append((m.start(), g[1]))
    for m in re.finditer(r"\\begin\{thebibliography\}.*?(?:\\end\{thebibliography\}|\Z)", text, re.S):
        ms.masked_blocks.append((m.start(), m.end()))
        ms.bib_starts.append(m.start())
    for m in re.finditer(r"\\(?:bibliography|bibliographystyle|addbibresource|printbibliography)\b[^\n]*", text):
        ms.masked_blocks.append((m.start(), m.end()))
        if "style" not in m.group(0)[:20] and "addbib" not in m.group(0)[:20]:
            ms.bib_starts.append(m.start())
    appendix = [m.start() for m in re.finditer(r"\\appendix(?![A-Za-z])|\\begin\{appendix|\\begin\{appendices\}", text)]
    heads = []
    for m in _HEADING_TEX.finditer(text):
        g = _group_after(text, m)
        if not g or not (ms.body[0] <= m.start() <= ms.body[1]):
            continue
        heads.append({"title": text[g[0]:g[1] - 1].strip(), "level": _LEVEL[m.group(1)], "start": m.start(),
                      "content_start": g[1], "appendix": bool(appendix and m.start() > appendix[0])})
    for a, z in ms.abstract:
        heads.append({"title": "Abstract", "level": min([h["level"] for h in heads] or [2]), "start": a, "content_start": a,
                      "appendix": False, "end": z, "abstract": True})
    ms.headings = _close_headings(sorted(heads, key=lambda h: h["start"]), ms.body[1], ms.bib_starts)
    for m in _FLOAT_TEX.finditer(text):
        inner = m.group(3)
        caps = []
        for c in re.finditer(r"\\caption\s*(?:\[[^\]]*\])?\s*\{", text[m.start():m.end()]):
            open_at = m.start() + c.end() - 1
            close = balanced(text, open_at)
            if close:
                caps.append(text[open_at + 1:close - 1])
        ms.floats.append({"kind": "figure" if "figure" in m.group(1) else "table",
                          "labels": [x.strip() for x in _LABEL.findall(inner)], "start": m.start(), "end": m.end(),
                          "caption": " ".join(caps)})
    for m in _REF.finditer(text):
        for key in m.group(1).split(","):
            if key.strip():
                ms.refs.append((m.start(), key.strip()))
    return ms


def _close_headings(heads: list, body_end: int, bib_starts) -> list:
    """Each heading ends at the next heading of the same or a higher level, a bibliography, or the body's end."""
    for i, h in enumerate(heads):
        if h.get("abstract"):
            continue
        end = next((x["start"] for x in heads[i + 1:] if x["level"] <= h["level"] and not x.get("abstract")), body_end)
        h["end"] = min([end] + [b for b in bib_starts if h["content_start"] < b < end])
    return heads


# ------------------------------------------------------------------ Markdown


def _read_md(path: Path) -> Manuscript:
    raw = path.read_text(encoding="utf-8", errors="replace")
    text = raw
    for rx in (_MD_FENCE, _MD_CODE):
        text = rx.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    text = re.sub(r"<!--.*?-->", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    return md_regions(Manuscript(path, "md", text, [(0, str(path), 1)], [], [path]))


def md_regions(ms: Manuscript) -> Manuscript:
    """Fill the regions, headings, floats and references of a Markdown text."""
    text = ms.text
    ms.body = (0, len(text))
    fm = _MD_FRONT.match(text)
    if fm:
        ms.masked_blocks.append((0, fm.end()))
    heads = [{"title": m.group(2).strip(), "level": len(m.group(1)), "start": m.start(), "content_start": m.end(),
              "appendix": False} for m in _MD_HEADING.finditer(text)]
    levels = sorted({h["level"] for h in heads})
    if levels and sum(1 for h in heads if h["level"] == levels[0]) == 1 and heads[0]["level"] == levels[0] and len(levels) > 1:
        title = heads.pop(0)  # a single top heading first is the title
        ms.masked_blocks.append((title["start"], title["content_start"]))
    in_app = False
    for h in heads:
        in_app = in_app or bool(re.match(r"^(?:appendix|appendices|附錄|附录)\b", normalize_title(h["title"])))
        h["appendix"] = in_app
    for i, h in enumerate(heads):
        h["end"] = next((x["start"] for x in heads[i + 1:] if x["level"] <= h["level"]), len(text))
    patterns = load_data()
    abstract_rx = [re.compile(p, re.I) for p in patterns["section_titles"]["abstract"]]
    for h in heads:
        if any(p.search(normalize_title(h["title"])) for p in abstract_rx):
            h["abstract"] = True
            ms.abstract.append((h["content_start"], h["end"]))
    ms.headings = heads
    for m in _MD_FIG.finditer(text):
        ms.floats.append({"kind": "figure", "labels": [m.group(2)], "start": m.start(), "end": m.end(), "caption": m.group(1)})
    for m in _MD_TBL.finditer(text):
        ms.floats.append({"kind": "table", "labels": [m.group(2)], "start": m.start(), "end": m.end(), "caption": m.group(1)})
    ms.floats.sort(key=lambda f: f["start"])
    for m in _MD_REF.finditer(text):
        ms.refs.append((m.start(), m.group(1)))
    for m in _REF.finditer(text):
        for key in m.group(1).split(","):
            if key.strip():
                ms.refs.append((m.start(), key.strip()))
    ms.refs.sort()
    return ms


def read_manuscript(path: Path, project_root: Path | None = None, build_root: Path | None = None) -> Manuscript:
    """A .md/.markdown file is read as Markdown; anything else as a LaTeX main file through its literal includes."""
    path = Path(path).resolve()
    if path.suffix.lower() in MD_SUFFIXES:
        return _read_md(path)
    build = Path(build_root).resolve() if build_root else path.parent
    proj = Path(project_root).resolve() if project_root else build
    return _read_tex(path, build, proj)


# ------------------------------------------------------------------ text views


def math_spans(text: str) -> list:
    """[(start, end, content_start, content_end, display)] of every formula."""
    out = []
    for m in MATH.finditer(text):
        g = next(i for i in (1, 2, 3, 4, 7) if m.group(i) is not None)
        out.append((m.start(), m.end(), m.start(g), m.end(g), g not in (3, 4)))
    return out


_ARG_CMDS = re.compile(r"\\(?:label|ref|eqref|autoref|pageref|nameref|cref|Cref|vref|cite[A-Za-z]*|[Cc]ite[A-Za-z]*|parencite|"
                       r"textcite|autocite|footcite|nocite|includegraphics|url|href|input|include|documentclass|"
                       r"usepackage|bibliography|bibliographystyle|newcommand|renewcommand|providecommand|"
                       r"DeclareRobustCommand|hypersetup|setlength|vspace|hspace)\*?\s*(?:\[[^\]]*\]\s*)*\{")
_ENV_TOKEN = re.compile(r"\\(?:begin|end)\s*\{(?!(?:equation|align|gather|multline|eqnarray|displaymath|math|split)\*?\})[^}]*\}"
                        r"(?:\s*\[[^\]]*\])?")
_DEF_TOKEN = re.compile(r"\\def\s*\\[A-Za-z@]+[^{]*\{")


def base_view(ms: Manuscript) -> str:
    """The text with the title block, the bibliography, reference, citation, label and include arguments, definitions
    and non-math environment names blanked; math and other commands kept. Offsets and lines unchanged."""
    text = ms.text
    text = blank_many(text, ms.masked_blocks)
    if ms.format == "tex":
        out = list(text)
        for rx in (_ARG_CMDS, _DEF_TOKEN):
            for m in rx.finditer(text):
                end = balanced(text, m.end() - 1) or m.end()
                if rx is _ARG_CMDS and re.match(r"\\(?:new|renew|provide)command|\\DeclareRobustCommand", m.group(0)):
                    nxt = re.match(r"\s*(?:\[[^\]]*\]\s*)*\{", text[end:])  # the body after {\name}[n]
                    if nxt:
                        end = balanced(text, end + nxt.end() - 1) or end
                for i in range(m.start(), end):
                    if out[i] != "\n":
                        out[i] = " "
        text = "".join(out)
        text = _ENV_TOKEN.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    else:
        text = re.sub(r"\{[^}\n]*#(?:fig|tbl|sec|eq):[^}\n]*\}", lambda m: " " * len(m.group(0)), text)
        text = _MD_REF.sub(lambda m: " " * len(m.group(0)), text)
        text = re.sub(r"\[@[^\]]*\]|(?<![\w@])@[A-Za-z][\w:.-]*", lambda m: " " * len(m.group(0)), text)
        text = re.sub(r"\]\([^)]*\)", lambda m: "]" + " " * (len(m.group(0)) - 1), text)
        text = _REF.sub(lambda m: " " * len(m.group(0)), text)
    return text


def prose_view(base: str, fmt: str) -> str:
    """base_view with every formula and (LaTeX) every command name blanked: the running text."""
    base = blank_many(base, [(a, z) for a, z, *_ in math_spans(base)])
    if fmt == "tex":
        base = re.sub(r"\\[A-Za-z@]+\*?|\\.", lambda m: " " * len(m.group(0)), base)
    return base


def count_units(ms: Manuscript, start: int, end: int) -> int:
    """Length of [start, end) under COUNTING_CONVENTION."""
    spans = [(f["start"], f["end"]) for f in ms.floats if f["end"] > start and f["start"] < end]
    spans += [(h["start"], h["content_start"]) for h in ms.headings if start <= h["start"] < end and not h.get("abstract")]
    spans += [(a, z) for a, z in ms.masked_blocks if z > start and a < end]
    seg = blank_many(ms.text[start:end], [(a - start, z - start) for a, z in spans])
    maths = math_spans(seg)
    inline = sum(1 for *_, display in maths if not display)
    seg = blank_many(seg, [(a, z) for a, z, *_ in maths])
    if ms.format == "tex":
        seg = re.sub(r"\\(?:label|ref|eqref|cref|Cref|cite[A-Za-z]*|includegraphics|begin|end)\*?\s*(?:\[[^\]]*\])?\{[^}]*\}", " ", seg)
        seg = re.sub(r"\\[A-Za-z@]+\*?", " ", seg)
    else:
        seg = re.sub(r"\[@[^\]]*\]|(?<![\w@])@[A-Za-z][\w:.-]*|\{#[^}]*\}", " ", seg)
    cjk = len(_CJK.findall(seg))
    words = len(_WORD.findall(_CJK.sub(" ", seg)))
    return words + cjk + inline

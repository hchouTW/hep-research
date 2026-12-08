"""A minimal LaTeX material reader: a plain-text view of a .tex file and its literal \\input/\\include files, with a line
map back to the source (experimental; support-matrix row "LaTeX source").

The raw bytes stay the material of record (materials.snapshot reads them under the controlled-read rules and stores
them by digest). The view produced here is derived: a pure function of those bytes and METHOD/METHOD_VERSION, so
anyone holding the blobs can reproduce it byte for byte (rerender). Every view line maps to one source file and line,
so a finding located in the view is cited by its source file and line. Nothing is silently dropped: a construct the
reader does not interpret stays in the view verbatim and is listed under `unsupported`; a result macro (\\newcommand,
\\def) or a siunitx number it cannot expand is listed under `unexpanded`. The reader never executes TeX, never follows
a non-literal include, and makes no judgement about the content.
"""
from __future__ import annotations

import posixpath
import re
from collections.abc import Callable

METHOD = "latex-plain-text"
METHOD_VERSION = "1"
MAX_INCLUDE_DEPTH = 16
MAX_EXPANSION_DEPTH = 10
MAX_LISTED = 200  # entries per list; the rest are counted, never silently dropped

INCLUDE_RE = re.compile(r"\\(input|include)\s*\{([^{}]*)\}")
DEFINE_RE = re.compile(r"\\(newcommand|renewcommand|providecommand)\*?\s*(?:\{\s*\\([A-Za-z@]+)\s*\}|\\([A-Za-z@]+))"
                       r"\s*(?:\[(\d)\])?\s*(\[[^\]]*\])?\s*\{")
DEF_RE = re.compile(r"\\def\s*\\([A-Za-z@]+)\s*((?:#\d)*)\s*\{")
COMMAND_RE = re.compile(r"\\([A-Za-z@]+)\*?")
BEGIN_END_RE = re.compile(r"\\(begin|end)\s*\{([^{}]+)\}")
SIUNITX = {"num": 1, "SI": 2, "qty": 2, "si": 1, "unit": 1, "SIrange": 3, "qtyrange": 3, "numrange": 2}
# Commands whose braced argument is the text to keep (wrapper removed).
TEXT_WRAPPERS = {"emph", "textbf", "textit", "textrm", "textsf", "texttt", "textsc", "mbox", "text", "mathrm",
                 "underline", "textup", "textnormal", "section", "subsection", "subsubsection", "paragraph",
                 "chapter", "title", "caption", "footnote"}
# Commands shown as a bracketed marker with their argument (the argument is kept, the command is visible).
MARKERS = {"cite": "cite", "citep": "cite", "citet": "cite", "ref": "ref", "eqref": "ref", "autoref": "ref",
           "cref": "ref", "Cref": "ref", "label": "label", "url": "url", "href": "href",
           "includegraphics": "graphic"}
# Layout commands that carry no reading content: removed (with their braced argument for the second set), listed
# nowhere. \item becomes a bullet.
QUIET = {"maketitle", "centering", "noindent", "newpage", "clearpage", "smallskip", "medskip", "bigskip", "par",
         "tableofcontents", "and", "today", "item", "hline", "toprule", "midrule", "bottomrule", "small",
         "footnotesize", "large", "normalsize", "linewidth", "textwidth"}
QUIET_WITH_ARG = {"documentclass", "usepackage", "RequirePackage", "bibliographystyle", "bibliography", "vspace",
                  "hspace", "sisetup", "graphicspath"}
# Commands that make the source unreadable by a line-based reader; listed as unsupported and kept verbatim.
TEX_PROGRAMMING = {"catcode", "csname", "endcsname", "expandafter", "makeatletter", "makeatother", "let", "edef",
                   "gdef", "xdef", "futurelet", "afterassignment", "ifx", "ifdefined", "ifthenelse", "newif",
                   "DeclareRobustCommand", "NewDocumentCommand", "RenewDocumentCommand", "DeclareSIUnit",
                   "input@path", "loop", "foreach"}
STRUCTURE_ENVS = {"document", "abstract", "itemize", "enumerate", "description", "center", "quote", "quotation"}
VERBATIM_ENVS = {"verbatim", "verbatim*", "lstlisting", "minted", "comment"}
MATH_ENVS = {"equation", "equation*", "align", "align*", "gather", "gather*", "multline", "multline*", "eqnarray",
             "eqnarray*", "math", "displaymath"}
UNITS = {"giga": "G", "mega": "M", "kilo": "k", "milli": "m", "micro": "µ", "nano": "n", "pico": "p", "femto": "f",
         "tera": "T", "peta": "P", "atto": "a", "electronvolt": "eV", "eV": "eV", "GeV": "GeV", "MeV": "MeV",
         "keV": "keV", "TeV": "TeV", "metre": "m", "meter": "m", "second": "s", "gram": "g", "kelvin": "K",
         "barn": "b", "pb": "pb", "fb": "fb", "nb": "nb", "percent": "%", "degree": "°", "radian": "rad",
         "steradian": "sr", "hertz": "Hz", "tesla": "T", "volt": "V", "ampere": "A", "joule": "J", "watt": "W",
         "year": "yr", "hour": "h", "minute": "min", "litre": "L", "liter": "L", "newton": "N", "pascal": "Pa",
         "cm": "cm", "mm": "mm", "km": "km", "ns": "ns", "ms": "ms", "us": "µs", "ps": "ps", "m": "m", "s": "s",
         "kg": "kg", "squared": "^2", "cubed": "^3", "c": "c"}


class _Lists:
    """The unsupported and unexpanded lists, de-duplicated by (kind, name, file, line) and capped with a count."""

    def __init__(self):
        self.unsupported: list[dict] = []
        self.unexpanded: list[dict] = []
        self.omitted = {"unsupported": 0, "unexpanded": 0}
        self._seen: set = set()

    def add(self, which: str, entry: dict) -> None:
        key = (which, entry.get("construct") or entry.get("macro"), entry.get("material_id"), entry.get("line"))
        if key in self._seen:
            return
        self._seen.add(key)
        target = getattr(self, which)
        if len(target) >= MAX_LISTED:
            self.omitted[which] += 1
        else:
            target.append(entry)


def strip_comment(line: str) -> str:
    """The line without its TeX comment (an unescaped %)."""
    i = 0
    while i < len(line):
        if line[i] == "\\":
            i += 2
            continue
        if line[i] == "%":
            return line[:i]
        i += 1
    return line


def _braced(text: str, start: int) -> tuple[str, int] | None:
    """The content of the brace group opening at text[start] == '{' and the index after it; None if unbalanced."""
    if start >= len(text) or text[start] != "{":
        return None
    depth, i = 0, start
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:i], i + 1
        i += 1
    return None


def _skip_space(text: str, i: int) -> int:
    while i < len(text) and text[i] in " \t":
        i += 1
    return i


def _skip_optional(text: str, i: int) -> tuple[str | None, int]:
    i = _skip_space(text, i)
    if i < len(text) and text[i] == "[":
        j = text.find("]", i)
        if j > 0:
            return text[i + 1:j], j + 1
    return None, i


def resolve_include(including: str, target: str) -> str | None:
    """The root-relative path of a literal include: relative to the including file's folder, '.tex' added when the
    name has no extension. None when the name is not literal (a macro, '#', an absolute path) or leaves the root."""
    target = target.strip()
    if not target or any(c in target for c in "\\#$") or target.startswith("/"):
        return None
    if not posixpath.splitext(target)[1]:
        target += ".tex"
    path = posixpath.normpath(posixpath.join(posixpath.dirname(including), target))
    if path.startswith("../") or path == ".." or path.startswith("/"):
        return None
    return path


def _number(value: str) -> str:
    """A siunitx number as plain text: '\\pm' and '+-' as '±', exponent letters as '× 10^n'."""
    v = value.strip().replace("\\pm", "±").replace("+-", "±")
    v = re.sub(r"\s+", " ", v)
    v = re.sub(r"(?<=[0-9.])\s*[eEdD]\s*([-+]?\d+)", lambda m: f" × 10^{m.group(1).lstrip('+')}", v)
    return v.replace("±", " ± ").replace("  ", " ").strip()


def _unit(value: str) -> tuple[str, list[str]]:
    """A siunitx unit as plain text; returns the text and the unit macros it could not map."""
    unknown: list[str] = []
    parts: list[str] = []
    per = False
    for tok in re.findall(r"\\[A-Za-z]+|[^\\\s]+", value):
        if tok.startswith("\\"):
            name = tok[1:]
            if name == "per":
                per = True
                continue
            if name in ("square",):
                parts.append("^2?")  # prefix power; marked
                continue
            mapped = UNITS.get(name)
            if mapped is None:
                unknown.append(tok)
                parts.append(tok)
                continue
            if mapped.startswith("^") and parts:
                parts[-1] += mapped
                continue
            if per:
                parts.append("/" + mapped)
                per = False
            elif parts and parts[-1] in {"G", "M", "k", "m", "µ", "n", "p", "f", "T", "P", "a"} and len(mapped) <= 3 \
                    and name not in ("giga", "mega", "kilo", "milli", "micro", "nano", "pico", "femto", "tera",
                                     "peta", "atto"):
                parts[-1] += mapped
            else:
                parts.append(mapped)
        else:
            parts.append(tok)
    text = " ".join(parts).replace(" /", "/")
    return text, unknown


class _Renderer:
    def __init__(self, load: Callable[[str], bytes | None], lists: _Lists):
        self.load = load
        self.lists = lists
        self.macros: dict[str, tuple[int, str, str, int]] = {}  # name -> (nargs, body, material_id, line)
        self.lines: list[str] = []
        self.map: list[tuple[str, int]] = []
        self.included: list[str] = []
        self.missing: list[dict] = []
        self.limitations: list[str] = []
        self.math = False  # inside $...$, \[...\] or a math environment: TeX kept as written, commands not listed

    # -- definitions -------------------------------------------------------------------------------------------
    def _definition(self, text: str, mid: str, line: int) -> str:
        """Record \\newcommand / \\def definitions on this line and return the line without them."""
        out = text
        for rx, kind in ((DEFINE_RE, "newcommand"), (DEF_RE, "def")):
            while True:
                m = rx.search(out)
                if not m:
                    break
                body = _braced(out, m.end() - 1)
                if kind == "newcommand":
                    name = m.group(2) or m.group(3)
                    nargs = int(m.group(4) or 0)
                    optional = m.group(5)
                else:
                    name = m.group(1)
                    nargs = len(m.group(2)) // 2
                    optional = None
                if body is None:  # left in the view as written
                    self.lists.add("unexpanded", {"macro": "\\" + name, "material_id": mid, "line": line,
                                                  "reason": "definition body spans lines or is unbalanced"})
                    self.macros.pop(name, None)
                    return out
                if optional is not None:
                    self.lists.add("unexpanded", {"macro": "\\" + name, "material_id": mid, "line": line,
                                                  "reason": "optional-argument default is not interpreted"})
                    self.macros.pop(name, None)
                else:
                    self.macros[name] = (nargs, body[0], mid, line)
                out = out[:m.start()] + out[body[1]:]
        return out

    # -- expansion ---------------------------------------------------------------------------------------------
    def _expand(self, text: str, mid: str, line: int, depth: int = 0) -> str:
        if depth > MAX_EXPANSION_DEPTH:
            self.lists.add("unexpanded", {"macro": "(expansion)", "material_id": mid, "line": line,
                                          "reason": f"expansion deeper than {MAX_EXPANSION_DEPTH} levels"})
            return text
        out, i = [], 0
        while i < len(text):
            ch = text[i]
            if ch == "$":
                self.math = not self.math
                n = 2 if text[i:i + 2] == "$$" else 1
                out.append(text[i:i + n])
                i += n
                continue
            if ch != "\\":
                out.append(" " if ch == "~" and not self.math else ch)
                i += 1
                continue
            if text[i:i + 2] in ("\\[", "\\]"):
                self.math = text[i + 1] == "["
                out.append(text[i:i + 2])
                i += 2
                continue
            m = COMMAND_RE.match(text, i)
            if not m:  # escaped character: \%, \$, \&, \\, \{ ...
                nxt = text[i + 1:i + 2]
                out.append({"%": "%", "&": "&", "$": "$", "#": "#", "_": "_", "{": "{", "}": "}", "\\": "\n",
                            ",": " ", ";": " ", " ": " ", "~": "~"}.get(nxt, "\\" + nxt))
                i += 2
                continue
            name, end = m.group(1), m.end()
            if name in self.macros:
                nargs, body, _, _ = self.macros[name]
                args, j, ok = [], end, True
                for _ in range(nargs):
                    j = _skip_space(text, j)
                    g = _braced(text, j)
                    if g is None:
                        ok = False
                        break
                    args.append(g[0])
                    j = g[1]
                if not ok:
                    self.lists.add("unexpanded", {"macro": "\\" + name, "material_id": mid, "line": line,
                                                  "reason": "arguments not given as brace groups on the line"})
                    out.append(text[i:end])
                    i = end
                    continue
                for k, a in enumerate(args, 1):
                    body = body.replace(f"#{k}", a)
                out.append(self._expand(body, mid, line, depth + 1))
                i = j
                if nargs == 0 and j < len(text) and text[j:j + 2] == "{}":
                    i = j + 2
                continue
            if name in SIUNITX:
                opt, j = _skip_optional(text, end)
                if opt is not None:
                    self.lists.add("unsupported", {"construct": f"\\{name}[options]", "material_id": mid,
                                                   "line": line, "rendered": "options ignored"})
                args, ok = [], True
                for _ in range(SIUNITX[name]):
                    j = _skip_space(text, j)
                    g = _braced(text, j)
                    if g is None:
                        ok = False
                        break
                    args.append(g[0])
                    j = g[1]
                if not ok:
                    self.lists.add("unexpanded", {"macro": "\\" + name, "material_id": mid, "line": line,
                                                  "reason": "siunitx arguments not given as brace groups on the line"})
                    out.append(text[i:end])
                    i = end
                    continue
                n_numbers = {"num": 1, "SI": 1, "qty": 1, "numrange": 2, "SIrange": 2, "qtyrange": 2}.get(name, 0)
                args = [self._expand(a, mid, line, depth + 1) if k < n_numbers else a for k, a in enumerate(args)]
                rendered, unknown = self._siunitx(name, args)
                for u in unknown:
                    self.lists.add("unexpanded", {"macro": u, "material_id": mid, "line": line,
                                                  "reason": f"unit macro in \\{name} not mapped; kept as written"})
                out.append(rendered)
                i = j
                continue
            if name in QUIET:
                out.append("• " if name == "item" else "")
                i = end
                continue
            if name in TEXT_WRAPPERS or name in MARKERS or name in QUIET_WITH_ARG:
                opt, j = _skip_optional(text, end)
                j2 = _skip_space(text, j)
                g = _braced(text, j2)
                if name in QUIET_WITH_ARG:
                    i = g[1] if g is not None else j
                    continue
                if g is None:
                    out.append("")
                    i = j
                    continue
                inner = self._expand(g[0], mid, line, depth + 1)
                if name in MARKERS:
                    out.append(f"[{MARKERS[name]}:{inner}]")
                elif name in ("section", "subsection", "subsubsection", "chapter", "paragraph"):
                    out.append(f"§ {inner}")
                elif name == "footnote":
                    out.append(f" [footnote: {inner}]")
                else:
                    out.append(inner)
                i = g[1]
                continue
            if self.math and name not in TEX_PROGRAMMING:
                pass  # math stays TeX source (a stated limitation of the method), not an unsupported construct
            elif name in TEX_PROGRAMMING:
                self.lists.add("unsupported", {"construct": "\\" + name, "material_id": mid, "line": line,
                                               "rendered": "verbatim; TeX programming is not interpreted"})
            elif name not in ("begin", "end"):
                self.lists.add("unsupported", {"construct": "\\" + name, "material_id": mid, "line": line,
                                               "rendered": "verbatim"})
            out.append(text[i:end])
            i = end
        return "".join(out)

    @staticmethod
    def _siunitx(name: str, args: list[str]) -> tuple[str, list[str]]:
        if name == "num":
            return _number(args[0]), []
        if name in ("si", "unit"):
            return _unit(args[0])
        if name in ("SI", "qty"):
            u, unknown = _unit(args[1])
            return f"{_number(args[0])} {u}".strip(), unknown
        if name == "numrange":
            return f"{_number(args[0])} to {_number(args[1])}", []
        u, unknown = _unit(args[2])
        return f"{_number(args[0])} to {_number(args[1])} {u}".strip(), unknown

    # -- files -------------------------------------------------------------------------------------------------
    def _emit(self, text: str, mid: str, line: int) -> None:
        for piece in text.split("\n"):
            self.lines.append(piece.rstrip())
            self.map.append((mid, line))

    def render_file(self, mid: str, content: bytes, stack: tuple[str, ...]) -> None:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            text = content.decode("utf-8", errors="replace")
            self.limitations.append(f"{mid}: not valid UTF-8; decoded with replacement characters")
        verbatim_env: str | None = None
        for n, raw_line in enumerate(text.splitlines(), 1):
            if verbatim_env is not None:
                if re.search(r"\\end\s*\{" + re.escape(verbatim_env) + r"\}", raw_line):
                    verbatim_env = None
                self._emit(raw_line, mid, n)
                continue
            line = strip_comment(raw_line)
            math_ends = raw_here = False
            for m in BEGIN_END_RE.finditer(line):
                env = m.group(2).strip()
                if verbatim_env is not None:  # a same-line \end closes it; the line itself stays raw
                    if m.group(1) == "end" and env == verbatim_env:
                        verbatim_env = None
                    continue
                if m.group(1) == "begin" and env in VERBATIM_ENVS:
                    self.lists.add("unsupported", {"construct": f"environment:{env}", "material_id": mid, "line": n,
                                                   "rendered": "verbatim, no expansion"})
                    verbatim_env, raw_here = env, True
                elif env in MATH_ENVS and m.group(1) == "begin":
                    self.math = True
                elif env in MATH_ENVS:
                    math_ends = True
                elif m.group(1) == "begin" and env not in STRUCTURE_ENVS:
                    self.lists.add("unsupported", {"construct": f"environment:{env}", "material_id": mid, "line": n,
                                                   "rendered": "verbatim"})
            if raw_here:
                self._emit(raw_line, mid, n)
                continue
            if "\\verb" in line:
                self.lists.add("unsupported", {"construct": "\\verb", "material_id": mid, "line": n,
                                               "rendered": "verbatim"})
            line = self._definition(line, mid, n)
            pos = 0
            for m in INCLUDE_RE.finditer(line):
                before = line[pos:m.start()]
                if before.strip():
                    self._emit(self._expand(before, mid, n), mid, n)
                pos = m.end()
                target = resolve_include(mid, m.group(2))
                if target is None:
                    self.lists.add("unsupported", {"construct": f"\\{m.group(1)}{{{m.group(2)}}}", "material_id": mid,
                                                   "line": n, "rendered": "not followed: not a literal path inside "
                                                                          "the root"})
                    self._emit(m.group(0), mid, n)
                    continue
                if target in stack or len(stack) >= MAX_INCLUDE_DEPTH:
                    self.lists.add("unsupported", {"construct": f"\\{m.group(1)}{{{m.group(2)}}}", "material_id": mid,
                                                   "line": n, "rendered": "not followed: include cycle or depth "
                                                                          f"over {MAX_INCLUDE_DEPTH}"})
                    self._emit(m.group(0), mid, n)
                    continue
                included_bytes = self.load(target)
                if included_bytes is None:
                    self.missing.append({"path": target, "material_id": mid, "line": n})
                    self._emit(f"[missing include: {target}]", mid, n)
                    continue
                if target not in self.included:
                    self.included.append(target)
                self.render_file(target, included_bytes, stack + (target,))
            rest = line[pos:]
            if pos == 0 or rest.strip():
                self._emit(self._expand(rest, mid, n), mid, n)
            if math_ends:
                self.math = False


def render(root_rel: str, content: bytes, load: Callable[[str], bytes | None]) -> dict:
    """The plain-text view of `root_rel` (its bytes `content`), following literal includes through `load(rel)`, which
    returns the included file's raw bytes or None when it is missing or refused. Returns the view text, a run-length
    line map, the included files in first-use order, missing includes and the unsupported / unexpanded lists."""
    lists = _Lists()
    r = _Renderer(load, lists)
    r.render_file(root_rel, content, (root_rel,))
    runs: list[dict] = []
    for view_line, (mid, src) in enumerate(r.map, 1):
        last = runs[-1] if runs else None
        if last and last["material_id"] == mid and last["source_line"] + last["count"] == src and \
                last["view_line"] + last["count"] == view_line:
            last["count"] += 1
        else:
            runs.append({"view_line": view_line, "material_id": mid, "source_line": src, "count": 1})
    limitations = ["math is kept as TeX source; only result macros and siunitx numbers inside it are expanded",
                   "layout, floats and tables are not laid out; table cells stay as written"] + r.limitations
    for which, n in lists.omitted.items():
        if n:
            limitations.append(f"{n} further {which} entries not listed (cap {MAX_LISTED})")
    text = "\n".join(r.lines) + "\n"
    return {"text": text, "line_map": runs, "included": r.included, "missing_includes": r.missing,
            "unsupported": lists.unsupported, "unexpanded": lists.unexpanded, "limitations": limitations}


def source_location(line_map: list[dict], view_line: int) -> tuple[str, int] | None:
    """The source file and line of a view line (a finding located in the view is cited this way)."""
    for run in line_map:
        if run["view_line"] <= view_line < run["view_line"] + run["count"]:
            return run["material_id"], run["source_line"] + (view_line - run["view_line"])
    return None


def is_latex(rel: str) -> bool:
    return rel.lower().endswith(".tex")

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
METHOD_VERSION = "2"
MAX_INCLUDE_DEPTH = 16
MAX_EXPANSION_DEPTH = 10
MAX_LISTED = 200  # entries per list; the rest are counted, never silently dropped

# \input{name} or \include{name}, and TeX's bare form \input name (ends at a space or the end of the line).
INCLUDE_RE = re.compile(r"\\(?:(input|include)\s*\{([^{}]*)\}|(input)[ \t]+([^\s{}\\%$#]+))")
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
# Commands that standard LaTeX/amsmath math defines; any other command inside math that no \newcommand/\def on the
# way defined is listed as unexpanded (it may be a result macro whose definition the reader did not see).
STANDARD_MATH = frozenset("""
alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi varpi rho varrho sigma
varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega
pm mp times cdot div ast star circ bullet oplus ominus otimes odot dagger ddagger wedge vee cap cup setminus
le leq ge geq ne neq lt gt ll gg approx sim simeq cong equiv propto doteq lesssim gtrsim ldots cdots vdots ddots dots
to rightarrow leftarrow Rightarrow Leftarrow leftrightarrow Leftrightarrow longrightarrow mapsto gets iff implies
infty partial nabla hbar ell Re Im forall exists in notin ni subset subseteq supset supseteq emptyset prime perp
parallel mid vert lvert rvert Vert langle rangle lceil rceil lfloor rfloor
sum prod int iint oint coprod bigcup bigcap bigoplus bigotimes lim limsup liminf sup inf min max det arg exp log ln lg
sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh coth deg dim ker gcd hom Pr mod bmod pmod
frac dfrac tfrac cfrac sqrt binom dbinom tbinom choose over atop left right big Big bigg Bigg bigl bigr Bigl Bigr
biggl biggr Biggl Biggr middle
mathrm mathit mathbf mathcal mathbb mathsf mathtt mathfrak mathscr boldsymbol bm operatorname rm it bf cal
hat bar tilde vec dot ddot breve check acute grave widehat widetilde overline underline overbrace underbrace
overrightarrow overleftarrow overset underset stackrel phantom hphantom vphantom
quad qquad displaystyle textstyle scriptstyle scriptscriptstyle limits nolimits nonumber notag tag intertext
substack cases pmatrix bmatrix matrix colon backslash setminus degree
""".split())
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


def verb_end(text: str, i: int) -> int | None:
    """When text[i:] starts a \\verb or \\verb* span, the index after its closing delimiter (len(text) when it is
    not closed on the line); otherwise None."""
    m = re.match(r"\\verb\*?", text[i:])
    if not m:
        return None
    j = i + m.end()
    if j >= len(text) or text[j].isalpha() or text[j].isspace():
        return None
    close = text.find(text[j], j + 1)
    return len(text) if close < 0 else close + 1


def strip_comment(line: str) -> str:
    """The line without its TeX comment (an unescaped % outside a \\verb span)."""
    i = 0
    while i < len(line):
        if line[i] == "\\":
            end = verb_end(line, i)
            i = end if end is not None else i + 2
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


def include_candidates(root_rel: str, target: str) -> list[str] | None:
    """The root-relative paths TeX would try for a literal include, in order: relative to the ROOT file's folder (TeX
    resolves every \\input against its working folder, not against the including file), `name.tex` first and then
    `name` as written when the name has an extension other than .tex. None when the name is not literal (a macro,
    '#', an absolute path) or leaves the root."""
    target = target.strip()
    if not target or any(c in target for c in "\\#$") or target.startswith("/"):
        return None
    names = [target] if target.lower().endswith(".tex") else [target + ".tex"]
    if posixpath.splitext(target)[1] and names[0] != target:
        names.append(target)
    out = []
    for name in names:
        path = posixpath.normpath(posixpath.join(posixpath.dirname(root_rel), name))
        if path.startswith("../") or path == ".." or path.startswith("/"):
            return None
        out.append(path)
    return out


def resolve_include(root_rel: str, target: str) -> str | None:
    """The first path TeX would try for a literal include (include_candidates), or None."""
    candidates = include_candidates(root_rel, target)
    return candidates[0] if candidates else None


def _number(value: str) -> str:
    """A siunitx number as plain text: '\\pm' and '+-' as '±', exponent letters as '× 10^n'."""
    v = value.strip().replace("\\pm", "±").replace("+-", "±")
    v = re.sub(r"\s+", " ", v)
    v = re.sub(r"(?<=[0-9.)])\s*[eEdD]\s*([-+]?\d+)", lambda m: f" × 10^{m.group(1).lstrip('+')}", v)
    return v.replace("±", " ± ").replace("  ", " ").strip()


PREFIXES = {"giga", "mega", "kilo", "milli", "micro", "nano", "pico", "femto", "tera", "peta", "atto"}
POWERS = {"square": "^2", "cubic": "^3"}  # siunitx prefix powers: apply to the next unit


def _unit(value: str) -> tuple[str, list[str]]:
    """A siunitx unit as plain text; returns the text and the unit macros it could not map (a prefix power with no
    unit after it included)."""
    unknown: list[str] = []
    parts: list[str] = []
    per = after_prefix = False
    power: str | None = None
    for tok in re.findall(r"\\[A-Za-z]+|[^\\\s]+", value):
        if not tok.startswith("\\"):
            parts.append(tok)
            after_prefix = False
            continue
        name = tok[1:]
        if name == "per":
            per = True
            continue
        if name in POWERS:
            power = name
            continue
        mapped = UNITS.get(name)
        if mapped is None:
            unknown.append(tok)
            parts.append(tok)
            after_prefix = False
            continue
        if mapped.startswith("^") and parts:
            parts[-1] += mapped
            continue
        if after_prefix and name not in PREFIXES and len(mapped) <= 3:
            parts[-1] += mapped
        elif per:
            parts.append("/" + mapped)
            per = False
        else:
            parts.append(mapped)
        after_prefix = name in PREFIXES
        if power is not None and not after_prefix:
            parts[-1] += POWERS[power]
            power = None
    if power is not None:
        unknown.append("\\" + power)
        parts.append("\\" + power)
    text = " ".join(parts).replace(" /", "/")
    return text, unknown


class _Renderer:
    def __init__(self, load: Callable[[str], bytes | None], lists: _Lists, root_rel: str = ""):
        self.load = load
        self.root_rel = root_rel  # includes resolve against the root file's folder, as TeX does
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
            if name == "verb":  # \verb|...| stays as written (listed as unsupported for its line)
                j = verb_end(text, i)
                if j is not None:
                    out.append(text[i:j])
                    i = j
                    continue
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
                # math stays TeX source (a stated limitation of the method), not an unsupported construct; a command
                # standard math does not define may be a result macro whose definition was not seen
                if name not in STANDARD_MATH and name not in ("begin", "end"):
                    self.lists.add("unexpanded", {"macro": "\\" + name, "material_id": mid, "line": line,
                                                  "reason": "undefined command in math; may be a result macro"})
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
        # Lines end only at \n, \r\n or \r (as editors, grep -n and git count them); form feed, vertical tab, U+0085,
        # U+2028/2029 stay inside their line.
        source_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if source_lines and source_lines[-1] == "":
            source_lines.pop()
        for n, raw_line in enumerate(source_lines, 1):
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
                kind, name = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
                construct = f"\\{kind}{{{name}}}" if m.group(1) else m.group(0)
                candidates = include_candidates(self.root_rel or mid, name)
                if candidates is None:
                    self.lists.add("unsupported", {"construct": construct, "material_id": mid,
                                                   "line": n, "rendered": "not followed: not a literal path inside "
                                                                          "the root"})
                    self._emit(m.group(0), mid, n)
                    continue
                if any(c in stack for c in candidates) or len(stack) >= MAX_INCLUDE_DEPTH:
                    self.lists.add("unsupported", {"construct": construct, "material_id": mid,
                                                   "line": n, "rendered": "not followed: include cycle or depth "
                                                                          f"over {MAX_INCLUDE_DEPTH}"})
                    self._emit(m.group(0), mid, n)
                    continue
                target, included_bytes = candidates[0], None
                for candidate in candidates:  # TeX's order: name.tex first, then the name as written
                    included_bytes = self.load(candidate)
                    if included_bytes is not None:
                        target = candidate
                        break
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
    r = _Renderer(load, lists, root_rel)
    r.render_file(root_rel, content, (root_rel,))
    runs: list[dict] = []
    for view_line, (mid, src) in enumerate(r.map, 1):
        last = runs[-1] if runs else None
        if last and last["material_id"] == mid and last["source_line"] + last["count"] == src and \
                last["view_line"] + last["count"] == view_line:
            last["count"] += 1
        else:
            runs.append({"view_line": view_line, "material_id": mid, "source_line": src, "count": 1})
    limitations = ["math is kept as TeX source; only result macros and siunitx numbers inside it are expanded, and "
                   "other commands that standard math does not define are listed as unexpanded",
                   "source lines are counted at \\n, \\r\\n and \\r only; includes resolve against the root file's "
                   "folder, name.tex first",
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

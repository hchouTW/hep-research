"""Manuscript structure checks for check_manuscript.py --structure (advisory; they read only the manuscript).

float_references(ms): every figure and table referenced from outside its own float; first references in float order
(per kind); a float referenced only from its own caption; a float without a label.
definitions(ms, patterns): abbreviations and symbols used before their definition, or never defined, in the abstract on
its own (it must stand alone) and in the rest of the document. Definition patterns, the conventionally undefined
symbols, units and abbreviations come from assets/paper/manuscript-definition-patterns.json (English and Chinese;
extendable as data). check_terminology.py is the glossary-driven check over a communication record's documents; this
one needs neither a glossary nor a record and does not replace it.
summary_numbers(ms, patterns): numbers in the abstract and the conclusions that occur nowhere in the body, within the
rounding of the number as written; a value equal to the quadrature sum of uncertainties quoted together in the body
(stat (+) syst) is recognised as derived. Argument-free macros (\\newcommand, \\def, such as render_results.py writes)
and siunitx (\\SI, \\num, \\qty and their range forms) are expanded first; a macro or siunitx argument that cannot be
expanded is listed, never ignored.

Every result is heuristic and labelled so: a pattern match is not a judgement that a definition is adequate, and claim
wording is never judged. Standard library only."""
from __future__ import annotations

import itertools
import math
import re
from decimal import Decimal, InvalidOperation

from communication_lib import manuscript_text as T

HEURISTIC = "heuristic"


# ------------------------------------------------------------------ item 1: floats and their references


def float_references(ms: T.Manuscript) -> dict:
    findings, rows = [], []
    by_kind: dict[str, list] = {}
    for idx, f in enumerate(ms.floats):
        own = [p for p, k in ms.refs if k in f["labels"] and f["start"] <= p < f["end"]]
        outside = [p for p, k in ms.refs if k in f["labels"] and not (f["start"] <= p < f["end"])]
        row = {"kind": f["kind"], "label": f["labels"][0] if f["labels"] else None, "location": ms.loc(f["start"]),
               "first_reference": ms.loc(min(outside)) if outside else None, "references": len(outside)}
        rows.append(row)
        if not f["labels"]:
            findings.append(_f("structure.float_unlabelled", ms.loc(f["start"]), f"a {f['kind']} without a label",
                               "label it so the text can refer to it"))
            continue
        if not outside:
            code = "structure.float_only_own_caption" if own else "structure.float_unreferenced"
            msg = (f"{row['label']} is referenced only from its own caption" if own
                   else f"{row['label']} is never referenced in the text")
            findings.append(_f(code, row["location"], msg, f"refer to the {f['kind']} where the text discusses it"))
            continue
        by_kind.setdefault(f["kind"], []).append((idx, min(outside), row["label"]))
    for kind, seq in by_kind.items():
        by_ref = sorted(seq, key=lambda x: x[1])
        for (idx, pos, label), (_, _, expected) in zip(seq, by_ref):
            if label != expected:
                findings.append(_f("structure.float_order", ms.loc(ms.floats[idx]["start"]),
                                   f"{kind} {label} is placed where {expected} is expected: first references in the text "
                                   f"run {', '.join(x[2] for x in by_ref)}",
                                   "place floats in the order of their first reference"))
                break
    return {"floats": rows, "findings": findings, "label": HEURISTIC,
            "note": "floats are figure and table environments (LaTeX) or pandoc-crossref figures and tables (Markdown); "
                    "a reference inside the float itself does not count as a reference from the text"}


# ------------------------------------------------------------------ item 2: definitions before use

_SUB = re.compile(r"_\s*\{((?:[^{}]|\{[^{}]*\})*)\}")
_SUP = re.compile(r"\^\s*(?:\{(?:[^{}]|\{[^{}]*\})*\}|\\[A-Za-z]+|.)")
_WRAP = re.compile(r"\\(?:mathrm|text|textrm|mbox|operatorname|mathsf|textit|mathit|rm|mathbf|boldsymbol|bm)\b\s*")
_TEXT_ARG = re.compile(r"\\(?:mathrm|text|textrm|mbox|operatorname|mathsf|textit|unit|si)\s*\{(?:[^{}]|\{[^{}]*\})*\}")
_TOKEN = re.compile(r"(\\[A-Za-z]+|[A-Za-z]+)(?:\s*_\s*(\{[^{}]*\}|\\[A-Za-z]+|[A-Za-z0-9]))?")


def _norm_sub(sub: str) -> str:
    sub = _WRAP.sub("", sub)
    return re.sub(r"[{}\s]", "", sub)


def _symbols(content: str, patterns: dict) -> list:
    """[(key, base, is_first, is_last, rest_after)] for the symbols of one formula."""
    s = _SUB.sub(lambda m: "_{" + _norm_sub(m.group(1)) + "}", content)
    s = _SUP.sub(" ", s)
    s = _TEXT_ARG.sub(" ", s)
    sym_cmds = set(patterns["symbol_commands"])
    out = []
    toks = list(_TOKEN.finditer(s))
    for i, m in enumerate(toks):
        base = m.group(1)
        if base.startswith("\\") and base[1:] not in sym_cmds:
            continue
        sub = m.group(2)
        key = base + ("_{" + _norm_sub(sub) + "}" if sub else "")
        out.append((key, base, i == 0, i == len(toks) - 1, s[m.end():]))
    return out


def _conventional(key: str, base: str, patterns: dict) -> bool:
    conv = patterns["conventionally_undefined"]
    plain = key.replace("_{", "_").rstrip("}")
    return any(x in conv["symbols"] or x in conv["units"] for x in (key, base, plain))


def _scopes(ms: T.Manuscript) -> list:
    body = [(ms.body[0], ms.body[1])]
    scopes = [("abstract", list(ms.abstract))] if ms.abstract else []
    rest = []
    for a, z in body:
        cuts = sorted(x for x in ms.abstract if a <= x[0] < z)
        cur = a
        for s0, s1 in cuts:
            rest.append((cur, s0))
            cur = s1
        rest.append((cur, z))
    scopes.append(("body", rest))
    return scopes


def definitions(ms: T.Manuscript, patterns: dict) -> dict:
    base = T.base_view(ms)
    prose = T.prose_view(base, ms.format)
    langs = patterns["definition_patterns"]
    before = [re.compile(p, re.I) for lang in langs.values() for p in lang["symbol_before"]]
    after = [re.compile(p, re.I) for lang in langs.values() for p in lang["symbol_after"]]
    acr_rx = re.compile(patterns["acronym_token"])
    ignore = [re.compile(p) for p in patterns["ignore_tokens"]]
    conv_acr = set(patterns["conventionally_undefined"]["acronyms"])
    full = ms.text  # global definitions (\newacronym and the like) count everywhere
    findings, terms = [], []
    maths = T.math_spans(base)
    for scope, spans in _scopes(ms):
        first_use, first_def = {}, {}

        def note(key, kind, pos, defined):
            k = (kind, key)
            first_use.setdefault(k, pos)
            if defined:
                first_def.setdefault(k, pos)
        for a, z in spans:
            for m in acr_rx.finditer(prose, a, z):
                tok, plural = m.group(1), m.group(2)
                if tok in conv_acr or tok + plural in conv_acr or any(p.search(tok) for p in ignore):
                    continue
                win0, win1 = max(a, m.start() - 160), min(z, m.end() + 160)
                window = prose[win0:win1]
                defined = False
                for lang in langs.values():
                    for pat in lang["acronym"]:
                        for d in re.finditer(pat.replace("{term}", re.escape(tok)), window):
                            if d.start() + win0 <= m.start() < d.end() + win0:
                                defined = True
                if not defined and any(re.search(p.replace("{term}", re.escape(tok)), full)
                                       for lang in langs.values() for p in lang["acronym"] if p.startswith("\\\\")):
                    defined = True
                note(tok, "abbreviation", m.start(), defined)
            for ma, mz, ca, cz, display in maths:
                if not (a <= ma < z):
                    continue
                for key, b, is_first, is_last, rest in _symbols(base[ca:cz], patterns):
                    if _conventional(key, b, patterns):
                        continue
                    ctx_b = prose[max(a, ma - 120):ma]
                    ctx_a = prose[mz:min(z, mz + 120)]
                    defined = ((is_first and (any(p.search(ctx_b) for p in before)
                                              or re.match(r"^\s*(?:=|\\equiv|:=|\\coloneqq)", rest) is not None))
                               or (is_last and any(p.search(ctx_a) for p in after)))
                    note(key, "symbol", ma, defined)
        for (kind, key), pos in sorted(first_use.items(), key=lambda x: x[1]):
            d = first_def.get((kind, key))
            if d is not None and d <= pos:
                continue
            status = "used-before-definition" if d is not None else "no-definition-found"
            terms.append({"scope": scope, "kind": kind, "term": key, "status": status, "first_use": ms.loc(pos),
                          "definition": ms.loc(d) if d is not None else None})
            msg = (f"{kind} {key} is used at {ms.loc(pos)} before its definition at {ms.loc(d)}" if d is not None
                   else f"{kind} {key}: no definition found by the patterns")
            findings.append(_f("structure.used_before_definition" if d is not None else "structure.no_definition_found",
                               ms.loc(pos), f"[{scope}] {msg}",
                               "define it at first use (the abstract on its own); extend the patterns or the "
                               "conventionally-undefined list in assets/paper/manuscript-definition-patterns.json "
                               "if the term needs no definition"))
    return {"terms": terms, "findings": findings, "label": HEURISTIC,
            "note": "pattern-based: a definition is a match of a definition pattern at the use, not a judgement of its "
                    "adequacy; the abstract is checked on its own; glossary-driven checks over a communication record "
                    "are check_terminology.py's"}


# ------------------------------------------------------------------ item 4: abstract and conclusion numbers

_DEFN = re.compile(r"\\(?:re|provide)?newcommand\*?\s*(?:\{\s*(\\[A-Za-z@]+)\s*\}|(\\[A-Za-z@]+))\s*(?:\[(\d)\])?\s*(?:\[[^\]]*\])?\s*\{"
                   r"|\\DeclareRobustCommand\*?\s*(?:\{\s*(\\[A-Za-z@]+)\s*\}|(\\[A-Za-z@]+))\s*(?:\[(\d)\])?\s*\{"
                   r"|\\def\s*(\\[A-Za-z@]+)\s*(#\d)?[^{]*\{")
_SIUNITX = re.compile(r"\\(SI|qty|num|SIrange|qtyrange|numrange|SIlist|numlist)\s*(?:\[[^\]]*\])?\s*\{")
_PM = r"(?:\\pm|\u00b1|\+/-|\+-)"
# thousands separators of numbers.py (a comma, LaTeX {,} or \, or a thin space), here only before groups of three
# digits; a list without spaces such as 100,200,300 is ambiguous and is read as one number, as there
_SEPARATOR = r"(?:,|\{,\}|\\,|[\u2009\u202f\u200a])"
_INTEGER = r"(?:\d{1,3}(?:" + _SEPARATOR + r"\d{3})+(?!\d)|\d+)"
_NUMBER = re.compile(r"(?<![A-Za-z0-9_^.\\])(?:(" + _INTEGER + r"(?:\.\d+)?)\s*(?:\\times|\u00d7|\\cdot)\s*10\s*\^\s*\{?\s*([-\u2212+]?\d+)\s*\}?"
                     r"|(" + _INTEGER + r"(?:\.\d+)?)(?:[eE]([-+]?\d+))?)(?![0-9])")
# a command directly before a number (\sim20) would hide its first digits; the sign of a power of ten stays,
# and so do \frac12 (one half) and \sqrt13, whose arguments are single digits
_COMMAND = re.compile(r"\\(?!(?:times|cdot)\s*10\s*\^|[cdt]?frac\d|sqrt\d)[A-Za-z]+(?=\d)")
_PM_VALUE = re.compile(_PM + r"\s*\{?\s*(" + _INTEGER + r"(?:\.\d+)?)")


def _macro_table(text: str):
    macros, removed = {}, []
    for m in _DEFN.finditer(text):
        name = m.group(1) or m.group(2) or m.group(4) or m.group(5) or m.group(7)
        nargs = int(m.group(3) or m.group(6) or 0) + (1 if m.group(8) else 0)
        end = T.balanced(text, m.end() - 1)
        if not end:
            continue
        macros[name] = (nargs, text[m.end():end - 1])
        removed.append((m.start(), end))
    return macros, removed


def expand(text: str, patterns: dict) -> tuple[str, dict]:
    """Argument-free macros expanded (up to five passes), transparent wrappers dropped, siunitx written out.
    Returns (text, macros) with macros {name: (nargs, body)}; definitions are blanked."""
    macros, removed = _macro_table(text)
    text = T.blank_many(text, removed)
    simple = {n: b for n, (k, b) in macros.items() if k == 0}
    names = sorted(simple, key=len, reverse=True)
    if names:
        rx = re.compile("(" + "|".join(re.escape(n) for n in names) + r")(?![A-Za-z@])(?:\s*\{\})?")
        for _ in range(5):
            expanded_text = rx.sub(lambda m: simple[m.group(1)], text)
            if expanded_text == text:
                break
            text = expanded_text
    for name in patterns["transparent_commands"]:
        text = re.sub(r"\\" + name + r"\s*\{", "{", text)
    return _siunitx(text), macros


def _si_number(arg: str) -> str | None:
    a = arg.strip().replace("\\pm", " +- ").replace("\u00b1", " +- ")
    m = re.fullmatch(r"([-+]?\d+(?:\.(\d+))?)\s*\((\d+)\)\s*(?:[eE]([-+]?\d+))?", a)
    if m:  # 1.02(5) -> 1.02 +- 0.05
        dec = len(m.group(2) or "")
        unc = Decimal(m.group(3)).scaleb(-dec)
        exp = f"e{m.group(4)}" if m.group(4) else ""
        return f"{m.group(1)}{exp} \\pm {unc}{exp}"
    parts = [p.strip() for p in a.split("+-")]
    if all(re.fullmatch(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", p) for p in parts if p) and parts[0]:
        return " \\pm ".join(parts)
    return None


def _siunitx(text: str) -> str:
    out, pos = [], 0
    for m in _SIUNITX.finditer(text):
        if m.start() < pos:
            continue
        groups, at = [], m.end() - 1
        need = {"SI": 2, "qty": 2, "num": 1, "SIrange": 3, "qtyrange": 3, "numrange": 2, "SIlist": 2, "numlist": 1}[m.group(1)]
        ok = True
        for i in range(need):
            if i:
                skip = re.match(r"\s*(?:\[[^\]]*\]\s*)?\{", text[at:])
                if not skip:
                    ok = False
                    break
                at += skip.end() - 1
            end = T.balanced(text, at)
            if not end:
                ok = False
                break
            groups.append(text[at + 1:end - 1])
            at = end
        if not ok:
            continue
        nums = groups[:2] if "range" in m.group(1) else (groups[0].split(";") if "list" in m.group(1) else groups[:1])
        conv = [_si_number(n) for n in nums]
        if any(c is None for c in conv):
            shown = "\\UNEXPANDED{" + m.group(1) + ":" + ";".join(nums) + "}"
        else:
            shown = " -- ".join(conv)
        unit = groups[-1] if m.group(1) in ("SI", "qty", "SIrange", "qtyrange", "SIlist") else ""
        unit = re.sub(r"\\([A-Za-z]+)", r" \1", unit).strip()
        out.append(text[pos:m.start()])
        out.append(shown + (" " + unit if unit else ""))
        pos = at
    out.append(text[pos:])
    return "".join(out)


def _plain(number: str) -> str:
    return re.sub(_SEPARATOR, "", number)


def _numbers(text: str) -> list:
    out = []
    text = _COMMAND.sub(lambda m: " " * len(m.group()), text)
    for m in _NUMBER.finditer(text):
        if m.group(1):
            mant, exp = _plain(m.group(1)), int(m.group(2).replace("\u2212", "-"))
        else:
            mant, exp = _plain(m.group(3)), int(m.group(4) or 0)
        try:
            val = Decimal(mant).scaleb(exp)
        except InvalidOperation:
            continue
        dec = (len(mant.split(".")[1]) if "." in mant else 0) - exp
        out.append({"text": m.group(0).strip(), "value": val, "decimals": dec, "pos": m.start()})
    return out


def _uncertainty_groups(text: str) -> list:
    """Uncertainties quoted together (one value with several +- parts), as Decimal lists."""
    groups, cur, last_end = [], [], None
    for m in _PM_VALUE.finditer(text):
        gap = text[last_end:m.start()] if last_end is not None else ""
        if cur and (len(gap) > 40 or re.search(r"\d", gap)):
            groups.append(cur)
            cur = []
        cur.append(Decimal(_plain(m.group(1))))
        last_end = m.end()
    if cur:
        groups.append(cur)
    return [g for g in groups if len(g) >= 2]


def _region_text(text: str, spans) -> str:
    return "\n".join(text[a:z] for a, z in spans)


def summary_numbers(ms: T.Manuscript, patterns: dict) -> dict:
    expanded, macros = expand(ms.text, patterns)
    # offsets differ after expansion: the regions are found again on the expanded text
    ems = T.Manuscript(ms.path, ms.format, expanded)
    ems_full = T.tex_regions(ems) if ms.format == "tex" else T.md_regions(ems)
    expanded = T.base_view(ems_full)
    abstract = ems_full.abstract
    concl = ems_full.conclusions(patterns)
    summary = [("abstract", s) for s in abstract] + [("conclusions", s) for s in concl]
    cut = sorted(abstract + concl)
    body_spans, cur = [], ems_full.body[0]
    for a, z in cut:
        if a > cur:
            body_spans.append((cur, a))
        cur = max(cur, z)
    body_spans.append((cur, ems_full.body[1]))
    body = _region_text(expanded, body_spans)
    body_vals = [n["value"] for n in _numbers(body)]
    groups = _uncertainty_groups(body)
    derived = []
    for g in groups:
        for r in range(2, len(g) + 1):
            for combo in itertools.combinations(g, r):
                derived.append((Decimal(str(math.sqrt(sum(float(x) ** 2 for x in combo)))), combo))
    rows, findings, unexpanded = [], [], []
    known = set(patterns["text_commands"]) | set(patterns["symbol_commands"]) | set(patterns["transparent_commands"])
    for region, (a, z) in summary:
        seg = expanded[a:z]
        for m in re.finditer(r"\\UNEXPANDED\{([^}]*)\}", seg):
            unexpanded.append({"region": region, "what": "siunitx " + m.group(1), "reason": "argument is not a number"})
        for m in re.finditer(r"\\([A-Za-z@]+)", seg):
            name = "\\" + m.group(1)
            if m.group(1) == "UNEXPANDED":
                continue
            if name in macros and macros[name][0] > 0:
                unexpanded.append({"region": region, "what": name, "reason": f"macro with {macros[name][0]} argument(s)"})
            elif name not in macros and m.group(1) not in known:
                unexpanded.append({"region": region, "what": name, "reason": "not defined in the manuscript sources "
                                   "(may come from a package or class, or hide a number)"})
        seg_clean = re.sub(r"\\UNEXPANDED\{[^}]*\}", " ", seg)
        for n in _numbers(seg_clean):
            if n["decimals"] <= 0 and n["value"] < 10:
                continue
            shown_tol = Decimal(5).scaleb(-n["decimals"] - 1)
            tol = shown_tol + Decimal("1e-12")
            hit = next((v for v in body_vals if abs(abs(v) - abs(n["value"])) <= tol), None)
            row = {"region": region, "number": n["text"], "status": "in-body" if hit is not None else None}
            if hit is None:
                d = next((c for q, c in derived if abs(q - n["value"]) <= tol), None)
                if d is not None:
                    row["status"] = "derived"
                    row["from"] = " (+) ".join(str(x) for x in d)
            if row["status"] is None:
                row["status"] = "not-in-body"
                findings.append(_f("structure.summary_number_not_in_body", region,
                                   f"[{region}] {n['text']} occurs nowhere in the body (rounding tolerance {shown_tol.normalize():f})",
                                   "state the number in the body, from its artifact (render_results.py), or remove it"))
            rows.append(row)
    seen = set()
    for u in unexpanded:
        k = (u["region"], u["what"])
        if k in seen:
            continue
        seen.add(k)
        findings.append(_f("structure.unexpanded_macro", u["region"], f"[{u['region']}] {u['what']} could not be expanded: "
                           f"{u['reason']}", "check by hand whether it prints a number"))
    return {"numbers": rows, "unexpanded": [u for u in unexpanded if (u["region"], u["what"]) in seen],
            "findings": findings, "label": HEURISTIC,
            "regions_found": {"abstract": bool(abstract), "conclusions": bool(concl)},
            "note": "numbers of the abstract and the conclusions compared with the body (everything else, tables and "
                    "captions included) within the rounding of the number as written; single-digit integers are "
                    "skipped; a value equal to the quadrature sum of uncertainties quoted together in the body is "
                    "derived; claim wording is not judged"}


def _f(code: str, location: str, message: str, action: str) -> dict:
    return {"code": code, "severity": "advisory", "location": location, "message": message, "suggested_action": action,
            "label": HEURISTIC}


def run(ms: T.Manuscript, patterns: dict | None = None) -> dict:
    patterns = patterns or T.load_data()
    parts = {"float_references": float_references(ms), "definitions": definitions(ms, patterns),
             "summary_numbers": summary_numbers(ms, patterns)}
    findings = [f for p in parts.values() for f in p["findings"]]
    return {"format": ms.format, "label": HEURISTIC, **parts, "findings": findings,
            "coverage": "incomplete" if ms.unresolved else "complete",
            "unresolved_includes": ms.unresolved,
            "note": "advisory: findings never change the exit code"}

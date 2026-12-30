"""MC-J mutations (they need judgement: every one is read by the user before sealing, or dropped) and interacting pairs.

candidates_j(source, records) -> the form of mutate.candidates, with `mc` "MC-J" and `check`, the question the audit
sheet asks. The rules only find places where a change of the type is likely to be a defect; they decide nothing.
"""
from __future__ import annotations

import re

import mutate as M

SENTENCE = re.compile(r"(?<=[.;?!])\s|\n\s*\n|\\(?:end|begin|label|(?:sub)*section|paragraph|maketitle)\b\*?(?:\{[^{}]*\})*\s*")
NATURE = {
    "figure-only": "A number the text reads from a figure differs from what the figure shows; no other text gives the number.",
    "citation-swapped": "The cited record does not support the sentence it is cited for.",
    "prior-convention": "The range or condition stated for an earlier result was changed, so the comparison with it is not like with like.",
    "assumption-deleted": "An assumption that a later step uses is no longer stated.",
    "check-overclaimed": "A cross-check is said to validate more than what it varied.",
    "correction-undescribed": "A correction that a table applies is no longer described.",
}
CHECK = {
    "figure-only": "Does the figure show the ORIGINAL number, and can a careful reader see that the CHANGED number is wrong?",
    "citation-swapped": "Is the NEW reference clearly wrong for this sentence, judged by its title and abstract?",
    "prior-convention": "Does the change make the comparison wrong or unlike, and could a reviewer notice it from the paper or the record?",
    "assumption-deleted": "Is the deleted assumption really needed by the later place shown?",
    "check-overclaimed": "Does the added sentence claim more than the check supports?",
    "correction-undescribed": "Does the table still apply the correction whose description was deleted?",
}
# Two mutations of one claim: the second acts on the claim the first one weakens (frozen list).
PAIRS = (("qualifier-removed", "overstated-agreement"), ("local-as-global", "overstated-agreement"), ("number-changed", "uncertainty-type"),
         ("number-changed", "qualifier-removed"), ("number-changed", "overstated-agreement"), ("cl-changed", "qualifier-removed"),
         ("cl-changed", "sidedness"), ("cl-changed", "number-changed"))


def sentences(t: str, a: int, b: int) -> list[tuple[int, int]]:
    """Spans of the sentences of t[a:b] (rough: a full stop followed by a space or an empty line)."""
    cuts = [a, *(a + m.end() for m in SENTENCE.finditer(t[a:b])), b]
    return [(x, y) for x, y in zip(cuts, cuts[1:]) if t[x:y].strip()]


def body_sentences(s: M.Source):
    """(file, start, end, text) of prose sentences outside abstract, conclusions, floats, equations and references."""
    for f, t in s.files.items():
        lo = max(t.find("\\begin{document}"), 0)
        hi = min((x for x in (t.find("\\begin{thebibliography}"), t.find("\\bibitem"), t.find("\\acknowledg"), t.find("\\begin{acknowledg")) if x >= 0), default=len(t))
        skip = [m.span() for m in re.finditer(r"\\begin\{(figure|table|equation|align|eqnarray|tabular|gather)\*?\}.*?\\end\{\1\*?\}", t, re.S)]
        for x, y in sentences(t, lo, hi):
            txt = t[x:y]
            if not s.in_span(f, x) and not any(p < y and x < q for p, q in skip) and 40 < len(txt) < 700 and "\\section" not in txt and "\\begin" not in txt and "\\end" not in txt:
                yield f, x, y, txt


def candidates_j(s: M.Source, records: list[dict] = ()) -> list[dict]:
    out, everything = [], "\n".join(s.files.values())
    taken = set(M.NUMBER.findall(everything))
    recs = {r["key"]: r for r in records}
    labels = {}  # figure label -> its picture
    for f, t in s.files.items():
        for m in re.finditer(r"\\begin\{(figure\*?|wrapfigure)\}(.*?)\\end\{\1\}", t, re.S):
            pic = re.search(r"\\(?:includegraphics|plotone)\*?\s*(?:\[[^\]]*\])?\s*\{([^{}]+)\}", m.group(2))
            for lab in re.findall(r"\\label\{([^{}]+)\}", m.group(2)):
                if pic:
                    labels[lab] = (pic.group(1).split("/")[-1], f, s.line(f, m.start()))

    def add(kind, f, a, b, new, conflicts, **kw):
        out.append({"type": kind, "mc": "MC-J", "where": "text", "file": f, "start": a, "end": b, "new": new, "conflicts": conflicts[:4], "check": CHECK[kind], **kw})
    for f, x, y, txt in body_sentences(s):
        t = s.files[f]
        refs = [k for r in re.findall(r"\\(?:auto|c|C)?ref\{([^{}]+)\}", txt) for k in r.split(",") if k in labels]
        if refs and re.search(r"\b(?:peak|shows?|seen|reach|at about|around|approximately|maximum|minimum|drops?|rises?|above|below)", txt):
            for m in M.NUMBER.finditer(txt):
                v = m.group(1)
                new = M.changed_number(v, taken)
                if new and len(re.findall(rf"(?<![\w.]){re.escape(v)}(?![\w.]*\d)", everything)) == 1 and M.UNIT.match(txt, m.end(1)) and not M.NAMED.search(txt[max(0, m.start() - 20):m.start()]):
                    pic, ff, ln = labels[refs[0]]
                    add("figure-only", f, x + m.start(1), x + m.end(1), new, [{"file": ff, "line": ln, "text": f"figure {pic}"}], picture=pic)
        cites = [(m, [k.strip() for k in m.group(1).split(",")]) for m in re.finditer(r"\\cite\w*\*?\s*(?:\[[^\]]*\]\s*)*\{([^{}]+)\}", txt)]
        for m, ks in cites:
            if len(ks) == 1 and ks[0] in recs and re.search(r"\b(?:measured|showed|found|reported|observed|result|limit|discover)", txt):
                here = M._words(txt)

                def shared(r):
                    return len(here & M._words(r["title"] + " " + r["abstract"]))
                other = min((r for k, r in sorted(recs.items()) if k != ks[0]), key=shared, default=None)
                if other and shared(recs[ks[0]]) >= 3 and shared(other) <= 1:
                    add("citation-swapped", f, x + m.start(1), x + m.end(1), other["key"], [{"file": "literature/records.json", "line": 0, "text": f"{other['key']}: {other['title']}"}])
        if cites and re.search(r"\b(?:compar|agree|consistent|previous|earlier|tension|lower than|higher than|improve)", txt):
            for m in re.finditer(r"(?:\b(?:at|above|below|up to|in the range|between|for)\s+(?:\$[^$]{0,20}?)?)(\d+(?:\.\d+)?)(?=[^.;]{0,12}(?:[kMGT]e\\?V|\\?%|[mk]?pc|days?|years?))", txt):
                v = m.group(1)
                new = M.changed_number(v, taken) if len(v.replace(".", "")) >= 2 else None
                if new and not re.fullmatch(r"(19|20)\d\d", v):
                    add("prior-convention", f, x + m.start(1), x + m.end(1), new, [{"file": f, "line": s.line(f, x), "text": M._around(t, x, y, 0)[:300]}])
        a = re.search(r"\b(?:[Ww]e|is|are|been) (?:assume|assumed|neglect|neglected|ignore|ignored)\b", txt)
        if a:
            keys = M._words(txt[a.end():]) - {"that", "with", "this", "these", "from", "here", "they", "have", "been", "which", "assume", "assumed"}
            later = [c for k in sorted(keys, key=lambda k: (-len(k), k))[:2] for c in s.body(re.compile(rf"\b{re.escape(k)}\b", re.I)) if c["file"] != f or c["line"] > s.line(f, y)]
            if later and not re.search(r"\\(?:label|ref|eqref)", txt):
                add("assumption-deleted", f, x, y, "", later)
        if re.search(r"\b(?:cross[- ]?check|sanity check|as a (?:further )?check|[Ww]e (?:verified|validated|checked|tested))\b", txt) and \
                re.search(r"\b(?:by|using|with|vary|varied|varying|replac|chang|repeat)", txt) and txt.rstrip().endswith("."):
            z = x + len(txt.rstrip())
            add("check-overclaimed", f, z, z, " This check validates the complete analysis, including all of its systematic uncertainties.", [{"file": f, "line": s.line(f, x), "text": M._around(t, x, y, 0)[:300]}])
        if re.search(r"\b(?:are|is|was|were) corrected (?:for|by)\b|\bcorrections? (?:for|to|due to)\b[^.]{0,80}\b(?:is|are|was|were) applied\b|\bappl(?:y|ied) (?:a|the) [^.]{0,40}correction", txt):
            tab = [c for g, u in s.files.items() for m in re.finditer(r"\\begin\{(table\*?)\}.*?\\end\{\1\}", u, re.S) if re.search(r"correct", m.group(0), re.I)
                   for c in [{"file": g, "line": s.line(g, m.start()), "text": M._around(u, m.start(), m.start() + 200, 0)}]]
            if tab and not re.search(r"\\(?:label|ref|eqref)", txt):
                add("correction-undescribed", f, x, y, "", tab)
    return out


def pairs(s: M.Source, c: list[dict]) -> list[tuple[dict, dict]]:
    """Interacting pairs, known by construction, of MC-C candidates. Same claim: a listed pair of types in one sentence
    or in two neighbouring ones. Echo: one number or confidence level changed to the same wrong value in the abstract
    and in the conclusions, so the two passages support each other and only the body disagrees."""
    out = []
    for _, f, a, b in s.spans:
        sp = sentences(s.files[f], a, b)
        for (x, _), (_, y) in zip(sp, [*sp[1:], sp[-1]]) if sp else []:
            here = [k for k in c if k["file"] == f and x <= k["start"] and k["end"] <= y]
            out += [(p, q) for u, v in PAIRS for p in here if p["type"] == u for q in here if q["type"] == v
                    and (p["end"] <= q["start"] or q["end"] <= p["start"])]
    for p in c:
        for q in c:
            if p["type"] == q["type"] in ("number-changed", "cl-changed") and (p["where"], q["where"]) == ("abstract", "conclusions") and p["new"] == q["new"] and \
                    s.files[p["file"]][p["start"]:p["end"]] == s.files[q["file"]][q["start"]:q["end"]] and {k["line"] for k in p["conflicts"]} & {k["line"] for k in q["conflicts"]}:
                out.append((p, q))
    seen = {(p["file"], p["start"], q["file"], q["start"]): (p, q) for p, q in out}
    return list(seen.values())

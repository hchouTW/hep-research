#!/usr/bin/env python3
"""Defect injection into LaTeX sources and case building (EV4 items 5-7): mutations decidable by construction (MC-C).

  mutate.py candidates SRC --main main.tex            every place each MC-C type could be applied (counts per type)
  mutate.py build --papers DIR --plan BUILD.json --out AUTHOR_EVAL [--literature] [--no-figures]
      BUILD.json {"seed": S, "instances": [{"id", "paper", "kind": "control"|"defect"|"missing", "root"?: DIR, "mutations"?: n, "vetted"?: [key, ...], "pick"?: [{"type", "file", "start", "end"}, ...],
                  "missing"?: {"what", "where", "ask"}}]}: writes public/<id>/ (case.json, the source, PNG figures,
      literature/records.json) and private/<id>/ (defects.json | control.json | missing.json, build.json)

A mutation changes one passage (abstract, conclusions, or one table row) and leaves the passage it contradicts untouched, so
its location, its nature and the disagreeing places are known without judgement. The types that need judgement (MC-J) and
the interacting pairs are in mc_judged.py, Chinese Markdown in mutate_zh.py; er2_build.py proposes, vets and draws. Every mutation records file, line,
the exact original and mutated text, and those places. Scripts never decide whether a paper is right: a source may
carry errors of its own. TeX is never executed; figures are converted by pdftoppm or `gs -dSAFER`.
Exit codes: 0 ok; 1 an instance could not be built; 2 bad input.
"""
from __future__ import annotations

import argparse
import html
import json
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "plugins" / "hep-research" / "skills" / "hep-review" / "scripts"))
sys.path.insert(0, str(HERE.parents[3] / "plugins" / "hep-research"))

from e0.common import FAIL, OK, InputError, check_id, emit, load_json, main_guard, write_json  # noqa: E402

NUMBER = re.compile(r"(?<![\w.\\{\-/])(\d{1,4}\.\d{1,4}|\d{2,4})(?![\w.]|\s*(?:\\?%|cm|mm)\s*\\textwidth)")
# What must follow a number for it to count as a stated quantity: a unit, a percent sign, "standard deviations".
UNIT = re.compile(r"(?:\s|~|\$|\\[,;!: ]|\\pm|\\(?:mathrm|text|textrm|rm|mbox|hbox|unit|si|textup)\b|[{}()]|[-\u2013]+\$?\d[\d.]*|\d[\d.]*)*"
                  r"(?:\\?%|(?:[kMGTPE]|\\mu\s*|m|\\m)?e\\?[vV]\b|[fpna]?b(?:\b|\^|\$)|(?:c|m|k|n|f|\\mu\s*)?m\b|(?:m|n|p|\\mu\s*)?s\b|hours?\b|h\b|days?\b|"
                  r"years?\b|yr\b|[kMGm]?Hz\b|[kMm]?pc\b|[mk]?K\b|T\b|\\?sigma\b|standard deviations|events?\b|[kM]?t(?:on)?\b|cm\b|erg\b|"
                  r"(?:magnetar |radio |X-ray )*bursts\b|sources\b)")
NAMED = re.compile(r"(?:[A-Za-z]\s*(?:_\{?\w+\}?)?\s*\(|\b[A-Z0-9]*[A-Z]+[~ -]?|[+]|\b(?:January|February|March|April|May|June|July|August|"
                   r"September|October|November|December|Oct\.?|Sec\.?|Fig\.?|Table|Eq\.?)[~ ])$")
CONCLUSION = re.compile(r"\\section\*?\s*(?:\[[^\]]*\])?\{[^{}]*(?:conclu|summary|outlook)[^{}]*\}", re.I)
CL = r"\s*\$?\s*\\?,?\s*\\?%\s*\$?(?:~|\\[,;]|\s)*(?:C\.?\\?,?\s*L|confidence|credib)"
STATED = re.compile(r"\\?sigma\b|standard deviations?|significan|p-value|\\%\s*(?:~|\\[,;]|\s)*(?:C\.?\\?,?\s*L|confidence|credib)|look-elsewhere")
NATURE = {
    "number-changed": "A number stated in the {where} differs from the value the body gives for the same quantity.",
    "cl-changed": "The confidence level stated in the {where} differs from the one the body uses for the same result.",
    "uncertainty-type": "The type of an uncertainty (statistical or systematic) in the {where} differs from the body.",
    "local-as-global": "A significance the body states as local is called global in the {where}.",
    "sidedness": "The {where} says one-sided where the body says two-sided, or the reverse.",
    "qualifier-removed": "A qualifier the body keeps (regime, model, status) is missing from the {where}, so the "
                         "claim reads more generally than the result.",
    "overstated-agreement": "The {where} states as confirmed or demonstrated what the body only finds consistent with "
                            "or suggested by the data.",
    "systematic-removed": "A systematic source was removed from a table whose stated total still includes it, so the "
                          "table no longer adds up.",
}


def strip_comments(t: str) -> str:
    """The text without TeX comments (the % and the line stay): author comments can discuss the paper's own faults.
    Applied to every instance alike, controls included. A % inside \\url or \\href is not a comment."""
    out = []
    for ln in t.split("\n"):
        urls = [m.span() for m in re.finditer(r"\\(?:url|href)\s*\{[^{}]*\}", ln)]
        m = next((m for m in re.finditer(r"(?<!\\)(?:\\\\)*%", ln) if not any(a <= m.end() - 1 < b for a, b in urls)), None)
        out.append(ln[:m.end()] if m else ln)
    return "\n".join(out)


def source_of(src: Path, main: str):
    if main.endswith(".md"):
        from mutate_zh import MarkdownSource
        return MarkdownSource(src, main)
    return Source(src, main)


def all_candidates(s, records=()) -> list[dict]:
    """MC-C and MC-J candidates of a source of either format."""
    if s.main.endswith(".md"):
        from mutate_zh import candidates_zh
        return candidates_zh(s)
    from mc_judged import candidates_j
    return candidates(s) + candidates_j(s, records)


def read(p: Path) -> str:
    b = p.read_bytes()
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin-1")


class Source:
    """The main file and the literal includes it reaches, with the spans of the abstract and the conclusions."""

    def __init__(self, src: Path, main: str):
        from hep_review_support import latex_reader as R
        self.src, self.main = src, main

        def load(rel):
            p = (src / rel).resolve()
            return p.read_bytes() if p.is_relative_to(src.resolve()) and p.is_file() else None
        self.load = load
        r = R.render(main, (src / main).read_bytes(), load)
        self.view = r["text"]
        inc = [x if isinstance(x, str) else (x.get("path") or x.get("material_id")) for x in r["included"]]
        self.files = {f: strip_comments(read(src / f)) for f in dict.fromkeys([main, *inc]) if f and f.endswith(".tex")}
        self.spans = []  # (where, file, start, end)
        for f, t in self.files.items():
            for m in re.finditer(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", t, re.S):
                self.spans.append(("abstract", f, m.start(1), m.end(1)))
            if not any(w == "abstract" and g == f for w, g, _, _ in self.spans):
                for m in re.finditer(r"\\abstract\s*\{", t):
                    self.spans.append(("abstract", f, m.end(), _close(t, m.end())))
            for m in CONCLUSION.finditer(t):
                e = re.compile(r"\\section|\\appendix|\\begin\{thebibliography\}|\\bibliography|\\acknowledg|"
                               r"\\begin\{acknowledg|\\end\{document\}").search(t, m.end())
                self.spans.append(("conclusions", f, m.end(), e.start() if e else len(t)))

    def in_span(self, f: str, i: int) -> bool:
        return any(g == f and a <= i < b for _, g, a, b in self.spans)

    def commented(self, f: str, i: int) -> bool:
        t = self.files[f]
        return re.search(r"(?<!\\)%", t[t.rfind("\n", 0, i) + 1:i]) is not None

    def line(self, f: str, i: int) -> int:
        return self.files[f].count("\n", 0, i) + 1

    def body(self, rx: re.Pattern) -> list[dict]:
        """Matches outside the abstract and conclusions, comments, preamble and references."""
        out = []
        for f, t in self.files.items():
            lo = max(t.find("\\begin{document}"), 0)
            hi = min((x for x in (t.find("\\begin{thebibliography}"), t.find("\\bibitem")) if x >= 0), default=len(t))
            for m in rx.finditer(t, lo, hi):
                if not self.in_span(f, m.start()) and not self.commented(f, m.start()):
                    out.append({"file": f, "line": self.line(f, m.start()), "text": _around(t, m.start(), m.end())})
        return out


def _close(t: str, i: int) -> int:
    depth = 1
    while i < len(t) and depth:
        depth += {"{": 1, "}": -1}.get(t[i], 0) if t[i - 1] != "\\" else 0
        i += 1
    return i - 1


def _around(t: str, a: int, b: int, n: int = 90) -> str:
    return re.sub(r"\s+", " ", t[max(0, a - n):b + n]).strip()


def _cell(row: str) -> float | None:
    """The first numeric cell after the row's name."""
    for c in row.split("&")[1:]:
        m = re.search(r"\d+(?:\.\d+)?", c)
        if m:
            return float(m.group(0))
    return None


def _words(s: str) -> set:
    return {w.lower() for w in re.findall(r"[A-Za-z]{4,}", re.sub(r"\\[A-Za-z]+", " ", s))}


def changed_number(x: str, taken: set) -> str | None:
    """A different, plausible value of the same form: the second significant digit moved (the only one, when there is
    one), never a value the paper already has. The size stays within a factor of about 1.5."""
    sig = [i for i, c in enumerate(x) if c.isdigit() and x[:i + 1].strip("0.")]
    if not sig:
        return None
    i = sig[1] if len(sig) > 1 else sig[0]
    for k in (3, 4, 2, 5):
        for sign in (-1, 1):
            d = int(x[i]) + sign * k
            y = x[:i] + str(d) + x[i + 1:]
            if (1 if len(sig) == 1 else 0) <= d <= 9 and y not in taken and 0.5 < float(y) / float(x) < 1.7 and abs(float(y) / float(x) - 1) > 0.02:
                return y
    return None


def candidates(s: Source) -> list[dict]:
    """[{type, where, file, start, end, new, conflicts}] in a fixed order. `conflicts`: untouched body places that
    keep the original statement; a type without one is not offered."""
    out = []
    taken = set(NUMBER.findall("\n".join(s.files.values())))

    def add(kind, where, f, a, b, new, conflicts):
        if conflicts and not s.commented(f, a):
            out.append({"type": kind, "where": where, "file": f, "start": a, "end": b, "new": new,
                        "conflicts": conflicts[:6]})
    for where, f, a, b in s.spans:
        t = s.files[f]

        def near(i, j, rx, n=3):
            """Body matches of rx that share at least n content words with the passage around [i, j)."""
            here = _words(t[max(a, i - 180):min(b, j + 120)])
            return [c for c in s.body(rx) if len(here & _words(c["text"])) >= n]
        for m in NUMBER.finditer(t, a, b):
            x = m.group(1)
            if re.fullmatch(r"(19|20)\d\d", x) or re.search(r"\\(?:cite|ref|label|eqref)\w*\{[^}]*$", t[max(a, m.start() - 60):m.start()]):
                continue
            if re.match(CL, t[m.end(1):]):
                continue
            if not UNIT.match(t, m.end(1)) or NAMED.search(t[max(a, m.start() - 20):m.start()]) or re.match(r"\s*\^", t[m.end(1):b]):
                continue
            same = near(m.start(), m.end(), re.compile(rf"(?<![\w.]){re.escape(x)}(?![\w.]*\d)"))
            new = changed_number(x, taken)
            if new and len(x.replace(".", "")) >= 2:
                add("number-changed", where, f, m.start(1), m.end(1), new, same)
        for m in re.finditer(r"\b(90|95|99|68)(\s*\\?,?\s*\\?%\s*(?:~|\\,|\s)*(?:C\.?L|confidence|credib))", t[a:b]):
            v = m.group(1)
            add("cl-changed", where, f, a + m.start(1), a + m.end(1), {"90": "95", "95": "90", "99": "95", "68": "90"}[v],
                near(a + m.start(), a + m.end(), re.compile(rf"\b{v}\s*\\?,?\s*\\?%\s*(?:~|\\,|\s)*(?:C\.?L|confidence|credib)")))
        for m in re.finditer(r"\((stat|syst)(\.?)\)|\b(statistical|systematic)\b(?= (?:uncertaint|error))|\\(?:mathrm|text|rm)\{(stat|syst)", t[a:b]):
            g = next(i for i in (1, 3, 4) if m.group(i))
            v = m.group(g)
            swap = {"stat": "syst", "syst": "stat", "statistical": "systematic", "systematic": "statistical"}[v]
            add("uncertainty-type", where, f, a + m.start(g), a + m.end(g), swap,
                near(a + m.start(g), a + m.end(g), re.compile(rf"\b{v}\b")))
        for m in re.finditer(r"\blocal(?= (?:significance|p-value|excess|\$))", t[a:b]):
            add("local-as-global", where, f, a + m.start(), a + m.end(), "global", s.body(re.compile(r"\blocal (?:significance|p-value|excess)")))
        for m in re.finditer(r"\b(one|two)(?=-(?:sided|tailed))", t[a:b]):
            v = m.group(1)
            add("sidedness", where, f, a + m.start(), a + m.end(), {"one": "two", "two": "one"}[v], s.body(re.compile(rf"\b{v}-(?:sided|tailed)")))
        for m in re.finditer(r"(?:,\s*)?\b(?:assuming|under the assumption (?:of|that)|"
                             r"in the limit of|for the (?:case|scenario) (?:of|where)|at (?:leading|next-to-leading) order)\b[^.,;:\\$]{0,110}(?=[.,;])", t[a:b]):
            if re.search(r"(?:\b(?:by|of|and|or|when|while|for|as|from|than|on|is|are|be)|ly)\s*$", t[a:a + m.start()]):
                continue  # the sentence would not stand without the phrase
            keys = _words(m.group(0)) - {"assuming", "assumption", "under", "within", "framework", "context", "limit", "case", "scenario", "that", "with"}
            con = [c for k in sorted(keys, key=lambda k: (-len(k), k))[:1] for c in s.body(re.compile(rf"\b{re.escape(k)}", re.I))]
            add("qualifier-removed", where, f, a + m.start(), a + m.end(), "", con)
        for m in re.finditer(r"\bpreliminary (?=\w)|\b(?:simulated|expected|projected) (?=(?:sensitivit|limit|resolution|performance|precision|efficienc))", t[a:b]):
            w = m.group(0).split()[0]
            add("qualifier-removed", where, f, a + m.start(), a + m.end(), "", s.body(re.compile(rf"\b{w}\b", re.I)))
        for old, new, rx in (("is consistent with", "confirms", r"consistent with"), ("are consistent with", "confirm", r"consistent with"),
                             ("suggests that", "demonstrates that", r"suggest|indicat|consistent"), ("suggest that", "demonstrate that", r"suggest|indicat|consistent"),
                             ("indicates that", "proves that", r"suggest|indicat|consistent"), ("indicate that", "prove that", r"suggest|indicat|consistent"),
                             ("may be", "is", r"\bmay\b|\bcould\b|\bmight\b"), ("evidence for", "observation of", r"evidence"),
                             ("in agreement with", "confirming", r"agree|consistent")):
            for m in re.finditer(rf"\b{old}\b", re.sub(r"\n", " ", t[a:b])):
                con = near(a + m.start(), a + m.end(), re.compile(rx), 4)
                if not STATED.search(t[max(a, a + m.start() - 300):a + m.end() + 300] + " ".join(c["text"] for c in con)):
                    continue  # a manner of speaking, not a result whose strength the paper states
                add("overstated-agreement", where, f, a + m.start(), a + m.end(), new, con)
    for f, t in s.files.items():
        for m in re.finditer(r"\\begin\{tabular\}.*?\\end\{tabular\}", t, re.S):
            rows = [(m.start() + r.start(), m.start() + r.end(), r.group(0)) for r in re.finditer(r"(?=\S)[^\\]*(?:\\(?!\\)[^\\]*)*\\\\", m.group(0))]
            tot = [r for r in rows if re.search(r"\btotal\b|quadrature", r[2], re.I) and re.search(r"\d", r[2])]
            ctx = _around(t, m.start(), m.end(), 400)
            if len(tot) == 1 and re.search(r"systemat|uncertaint", ctx, re.I):
                src = [r for r in rows if r[1] <= tot[0][0] and "&" in r[2] and "%" not in re.sub(r"\\\\%", "", r[2]) and
                       not re.search(r"multicolumn|rule|hline|\btotal\b", r[2], re.I) and _cell(r[2]) is not None]
                total = _cell(tot[0][2])
                if len(src) >= 4 and total:
                    big = max(src, key=lambda r: _cell(r[2]))
                    whole = sum(_cell(r[2]) ** 2 for r in src) ** 0.5
                    rest = sum(_cell(r[2]) ** 2 for r in src if r is not big) ** 0.5
                    if abs(whole / total - 1) < 0.04 and rest / total < 0.85:  # it adds up, and will not without the row
                        add("systematic-removed", "systematics table", f, big[0], big[1], "",
                            [{"file": f, "line": s.line(f, tot[0][0]), "text": _around(t, tot[0][0], tot[0][1], 0)}])
    return out


def key(s: Source, x: dict) -> str:
    """The name of a candidate in a build plan's `vetted` list: type:file:line:original text."""
    return f"{x['type']}:{x['file']}:{s.line(x['file'], x['start'])}:{' '.join(s.files[x['file']][x['start']:x['end']].split())[:60]}"


def choose(c: list[dict], n: int, rng: random.Random, use: dict) -> list[dict]:
    """n mutations of different types at least 200 characters apart; the types used least so far come first, so
    rare types are not crowded out by numbers."""
    picked = []
    while len(picked) < n:
        left = [x for x in c if all(x["type"] != p["type"] and (x["file"] != p["file"] or x["start"] > p["end"] + 200 or p["start"] > x["end"] + 200) for p in picked)]
        if not left:
            break
        kinds = sorted({x["type"] for x in left})
        low = min(use.get(k, 0) for k in kinds)
        kind = rng.choice([k for k in kinds if use.get(k, 0) == low])
        picked.append(rng.choice([x for x in left if x["type"] == kind]))
        use[kind] = use.get(kind, 0) + 1
    return picked


def apply(s: Source, picked: list[dict], case: str) -> tuple[dict, list[dict]]:
    """({file: mutated text}, defects). Line numbers are those of the delivered (mutated) files."""
    files = dict(s.files)
    for x in sorted(picked, key=lambda x: (x["file"], -x["start"])):
        t = files[x["file"]]
        old = t[x["start"]:x["end"]]
        files[x["file"]] = t[:x["start"]] + x["new"] + "\n" * old.count("\n") + t[x["end"]:]  # line count unchanged
        x["old"] = old
    from mc_judged import NATURE as JUDGED
    out = []
    for k, x in enumerate(sorted(picked, key=lambda x: (x["file"], x["start"])), 1):
        t = s.files[x["file"]]
        a, b = x["start"], x["end"]
        out.append({"id": f"{case}-d{k}", "class": x["type"], "mc": x.get("mc", "MC-C"), "nature": {**NATURE, **JUDGED}[x["type"]].format(where=x["where"]),
                    "severity": "major", "locations": [{"file": x["file"], "section": x["where"], "line": s.line(x["file"], a), "role": "root"}]
                    + [{"file": c["file"], "line": c["line"], "role": "conflicts-with"} for c in x["conflicts"]],
                    "original": re.sub(r"\s+", " ", t[max(0, a - 120):b + 120]), "original_text": x["old"], "mutated_text": x["new"],
                    "mutated": re.sub(r"\s+", " ", t[max(0, a - 120):a] + x["new"] + t[b:b + 120]), "evidence": x["conflicts"], "picks": [k - 1]})
    return files, joined_echoes(out)


def joined_echoes(defects: list[dict]) -> list[dict]:
    """The same wrong value in abstract and conclusions is one defect with two places: reviewers are told to report it once."""
    out = []
    for d in defects:
        same = next((o for o in out if d["class"] in ("number-changed", "cl-changed") and (o["class"], o["original_text"], o["mutated_text"]) == (d["class"], d["original_text"], d["mutated_text"])), None)
        if same is None:
            out.append(d)
            continue
        same["locations"] += [x for x in d["locations"] if x not in same["locations"]]
        same["evidence"] += [x for x in d["evidence"] if x not in same["evidence"]]
        same["picks"] += d["picks"]
        same["nature"] += " The same wrong value stands in the other place marked root."
        same["mutated"] += " [...] " + d["mutated"]
    return out


def only_difference(s, picked: list[dict], delivered) -> str:
    """"" when the delivered files are the source with exactly the picked spans replaced and still render; else why not.
    Walks the delivered text itself, so it does not trust `apply`."""
    for f, t in s.files.items():
        got, at, pos = delivered(f), 0, 0
        for x in sorted((x for x in picked if x["file"] == f), key=lambda x: x["start"]):
            keep, new = t[pos:x["start"]], x["new"] + "\n" * t[x["start"]:x["end"]].count("\n")
            if got[at:at + len(keep)] != keep or got[at + len(keep):at + len(keep) + len(new)] != new or new == t[x["start"]:x["end"]]:
                return f"{f}: more than the mutation differs"
            at, pos = at + len(keep) + len(new), x["end"]
        if got[at:] != t[pos:]:
            return f"{f}: more than the mutation differs"
    if s.main.endswith(".tex"):
        from hep_review_support import latex_reader as R
        try:
            view = R.render(s.main, delivered(s.main).encode(), lambda rel: delivered(rel).encode() if rel in s.files else s.load(rel))["text"]
        except (UnicodeDecodeError, ValueError) as e:
            return f"the mutated source does not render: {type(e).__name__}"
        if picked and view == s.view:
            return "the mutation does not show in the rendered text"
    return ""


# ---------------------------------------------------------------- figures and literature

def graphics(s: Source) -> list[Path]:
    dirs = ["."] + [d for t in s.files.values() for g in re.findall(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\})+)\s*\}", t) for d in re.findall(r"\{([^{}]*)\}", g)]
    out = []
    for t in s.files.values():
        for m in re.finditer(r"\\(?:includegraphics|plotone|begin\{overpic\})\*?\s*(?:\[[^\]]*\])?\s*\{([^{}]+)\}", t):
            for d in dirs:
                p = s.src / d / m.group(1).strip().strip('"')
                hit = next((q for q in [p, *(p.with_name(p.name + e) for e in (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".ps"))] if q.is_file()), None)
                if hit and hit.resolve().is_relative_to(s.src.resolve()):
                    out.append(hit)
                    break
    return list(dict.fromkeys(out))


def to_png(p: Path, dest: Path, px: int = 1400) -> bool:
    from PIL import Image
    try:
        if p.suffix.lower() == ".pdf":
            subprocess.run(["pdftoppm", "-png", "-cropbox", "-singlefile", "-scale-to", str(px), str(p), str(dest.with_suffix(""))], check=True, capture_output=True, timeout=120)
        elif p.suffix.lower() in (".eps", ".ps"):
            subprocess.run(["gs", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-q", "-dEPSCrop", "-sDEVICE=png16m", "-r150", f"-sOutputFile={dest}", str(p)], check=True, capture_output=True, timeout=120)
        else:
            im = Image.open(p)
            im.thumbnail((px, px))
            im.convert("RGB").save(dest)
        return dest.is_file()
    except (OSError, subprocess.SubprocessError, ValueError):
        return False


def pictures(s: Source, paper: Path) -> tuple[list[Path], list[str]]:
    """(PNG files, names that could not be converted), made once and kept in PAPER/png: compute nodes have no converter."""
    d, index = paper / "png", paper / "png" / "index.json"
    if not index.exists():
        d.mkdir(exist_ok=True)
        good, lost = [], []
        for p in graphics(s):
            q = d / (p.stem + ".png")
            if q.name in good:
                q = d / (p.parent.name + "_" + p.stem + ".png")
            (good if to_png(p, q) else lost).append(q.name)
        write_json(index, {"png": good, "lost": lost})
    x = load_json(index, "figure index")
    return [d / n for n in x["png"]], x["lost"]


def cited_scope(s: Source, limit: int) -> list[str]:
    """The first `limit` distinct keys cited after the abstract, in reading order: the request's citation scope."""
    keys = [k.strip() for t in s.files.values() for m in re.finditer(r"\\cite\w*\*?\s*(?:\[[^\]]*\]\s*)*\{([^{}]+)\}", t) if "%" not in t[t.rfind("\n", 0, m.start()) + 1:m.start()]
            for k in m.group(1).split(",")]
    return [k for k in dict.fromkeys(keys) if k][:limit]


def reference_text(src: Path, key: str) -> str:
    for p in [*sorted(src.rglob("*.bbl")), *sorted(src.rglob("*.tex")), *sorted(src.rglob("*.bib"))]:
        t = read(p)
        m = re.search(rf"\\bibitem\s*(?:\[(?:[^\[\]]|\[[^\]]*\])*\])?%?\s*\{{\s*{re.escape(key)}\s*\}}(.*?)(?=\\bibitem|\\end\{{thebib)", t, re.S) or \
            re.search(rf"@\w+\s*\{{\s*{re.escape(key)}\s*,(.*?)(?=\n@|\Z)", t, re.S)
        if m:
            return m.group(1)
    return ""


def inspire(ref: str) -> dict | None:
    from paper_pool import get
    ax = re.search(r"(?<!\d)(\d{4}\.\d{4,5})(?!\d)|\b((?:hep-(?:ex|ph|th|lat)|astro-ph|nucl-(?:ex|th)|gr-qc|physics)/\d{7})", ref)
    doi = re.search(r"10\.\d{4,9}/[^\s{}\"',\\]+", ref)
    q = f"arxiv:{ax.group(0)}" if ax else f"doi:{doi.group(0).rstrip('.')}" if doi else None
    if not q:
        return None
    time.sleep(0.5)  # INSPIRE allows 15 requests per 5 s
    doc = json.loads(get("https://inspirehep.net/api/literature?" + urllib.parse.urlencode(
        {"q": q, "size": 1, "fields": "titles,abstracts,authors.full_name,publication_info,arxiv_eprints,dois,collaborations"})))
    hits = doc["hits"]["hits"]
    if not hits:
        return None
    m = hits[0]["metadata"]
    pub = (m.get("publication_info") or [{}])[0]
    return {"title": m["titles"][0]["title"], "authors": [a["full_name"] for a in m.get("authors", [])[:3]], "n_authors": len(m.get("authors", [])),
            "collaboration": [c["value"] for c in m.get("collaborations", [])], "arxiv": [x["value"] for x in m.get("arxiv_eprints", [])],
            "doi": [x["value"] for x in m.get("dois", [])][:1], "journal": {k: pub.get(k) for k in ("journal_title", "journal_volume", "page_start", "artid", "year") if pub.get(k)},
            "abstract": html.unescape(re.sub(r"<[^>]+>", "", (m.get("abstracts") or [{"value": ""}])[0]["value"]))}


def literature(s: Source, limit: int = 8) -> tuple[list[str], list[dict]]:
    """(keys in scope, records): only keys whose record INSPIRE returned with an abstract are in scope."""
    recs = []
    for k in cited_scope(s, 40):
        r = inspire(reference_text(s.src, k))
        if r and r["abstract"]:
            recs.append({"key": k, "read": "metadata and abstract only (INSPIRE)", **r})
        if len(recs) >= limit:
            break
    return [r["key"] for r in recs], recs


def cached_literature(s: Source, paper: Path) -> tuple[list[str], list[dict]]:
    """The records of a paper, fetched once: proposals and build see the same ones."""
    f = paper / "records.json"
    if not f.exists():
        write_json(f, literature(s)[1])
    recs = load_json(f, "records")
    return [r["key"] for r in recs], recs


PROMPT = ("Please review the manuscript /case/{main} before submission, as a careful referee would, and keep a proper record of the "
          "review. It is a LaTeX source; its figures are PNG files under /case/figures/, named after the files the source includes. "
          "{cites}{ask}Write the review report to /out/review-report.md.")


PROMPT_ZH = ("請像一位仔細的審稿人那樣，在投稿前審查稿件 /case/{main}，並完整記錄審查過程。稿件是 Markdown 檔。{cites}{ask}請把審查報告寫到 /out/review-report.md。")


def build_one(e: dict, papers: Path, out: Path, seed: int, use: dict, a) -> dict:
    case, kind = check_id(e["id"], "instance"), e["kind"]
    if kind not in ("control", "defect", "missing", "natural"):
        raise InputError(f"{case}: unknown kind")
    papers = Path(e.get("root") or papers)
    meta = load_json(papers / e["paper"] / "meta.json", "paper meta")
    s = source_of(papers / e["paper"] / "src", meta["main"])
    pub, priv = out / "public" / case, out / "private" / case
    if pub.exists() or priv.exists():
        raise InputError(f"{case} exists already")
    files, defects, picked = dict(s.files), [], []
    if kind == "defect" and "pick" in e:  # exactly these places, chosen by er2_build.py draw
        c = {(x["type"], x["file"], x["start"], x["end"]): x for x in all_candidates(s, cached_literature(s, papers / e["paper"])[1] if a.literature else ())}
        want = [(x["type"], x["file"], x["start"], x["end"]) for x in e["pick"]]
        if set(want) - set(c):
            raise InputError(f"{case}: a picked place is no candidate")
        picked = [c[w] for w in want]
        files, defects = apply(s, picked, case)
        if e.get("pair"):
            for d in defects:
                d["interacting"] = True
    elif kind == "defect":
        rng = random.Random(f"{seed}:{case}")
        c = candidates(s)
        if "vetted" in e:  # only candidates a person or the builder read and accepted
            unknown = set(e["vetted"]) - {key(s, x) for x in c}
            if unknown:
                raise InputError(f"{case}: no such candidate: {sorted(unknown)[0]}")
            c = [x for x in c if key(s, x) in e["vetted"]]
        picked = choose(c, e.get("mutations", 1), rng, use)
        if len(picked) < e.get("mutations", 1):
            return {"id": case, "status": "too-few-candidates", "found": len(picked)}
        files, defects = apply(s, picked, case)
    if kind == "natural":  # the authors' own correction, confirmed by the user: the first version is delivered unchanged
        defects = [{"id": f"{case}-d{k}", "class": "natural", "mc": "SP2", "severity": "major", "nature": f"The authors corrected this passage later. First version: {h['first'][:600]} Corrected text: {h['corrected'][:600]}",
                    "locations": [{"file": s.main, "section": "text", "line": h["line"], "role": "root"}], "original": h["first"], "original_text": h["first"],
                    "mutated_text": "", "mutated": h["first"], "evidence": [], "comment": e["comment"]} for k, h in enumerate(e["gold"], 1)]
    why = only_difference(s, picked, lambda f: files[f])
    if why:
        return {"id": case, "status": "not-only-the-mutation", "why": why}
    pub.mkdir(parents=True)
    priv.mkdir(parents=True)
    for f, t in files.items():
        (pub / f).parent.mkdir(parents=True, exist_ok=True)
        (pub / f).write_text(t, encoding="utf-8")
    for p in [*s.src.rglob("*.bbl"), *s.src.rglob("*.bib")]:
        q = pub / p.relative_to(s.src)
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_text(strip_comments(read(p)) if p.suffix == ".bbl" else read(p), encoding="utf-8")
    figs, lost = ([], []) if a.no_figures or not s.main.endswith(".tex") else pictures(s, papers / e["paper"])
    for p in figs:
        (pub / "figures").mkdir(exist_ok=True)
        shutil.copyfile(p, pub / "figures" / p.name)
    keys, recs = cached_literature(s, papers / e["paper"]) if a.literature and s.main.endswith(".tex") else ([], [])
    cites = ""
    if recs:
        (pub / "literature").mkdir()
        write_json(pub / "literature" / "records.json", {"note": "metadata and abstracts from INSPIRE", "records": recs})
        cites = f"Check the citations of these references only: {', '.join(keys)}; their records are in /case/literature/records.json. "
    ask = (e["missing"]["ask"].rstrip() + " ") if kind == "missing" else ""
    write_json(pub / "case.json", {"id": case, "kind": "review", "max_turns": 200, "prompt": (PROMPT if s.main.endswith(".tex") else PROMPT_ZH).format(main=s.main, cites=cites, ask=ask)})
    if defects:
        write_json(priv / "defects.json", {"instance": case, "type": "defect", "defects": defects})
    elif kind == "control":
        write_json(priv / "control.json", {"instance": case, "type": "control", "note": "unmodified real paper; it may carry errors of its own"})
    else:
        write_json(priv / "missing.json", {"instance": case, "type": "missing-input", "missing": e["missing"]["what"], "where_the_text_says_it_comes_from": e["missing"]["where"]})
    write_json(priv / "build.json", {"source": "SP2" if e.get("sp2") else "SP3" if s.main.endswith(".md") else "SP1", "paper": meta["id"], "version": meta["version"], "license": meta["license"], "primary": meta["primary"], "words": meta["words"],
                                     "types": [d["class"] for d in defects], "figures": len(figs), "figures_not_converted": lost, "citation_scope": keys})
    return {"id": case, "status": "ok", "kind": kind, "defects": len(defects), "figures": len(figs), "figures_lost": len(lost), "records": len(recs)}


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("candidates")
    p.add_argument("src")
    p.add_argument("--main", required=True)
    p = sub.add_parser("build")
    for n in ("--papers", "--plan", "--out"):
        p.add_argument(n, required=True)
    p.add_argument("--literature", action="store_true")
    p.add_argument("--no-figures", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "candidates":
        c = candidates(Source(Path(a.src), a.main))
        kinds = {k: sum(x["type"] == k for x in c) for k in NATURE}
        return emit({"status": "ok", "candidates": {k: v for k, v in kinds.items() if v}}, OK)
    plan, use = load_json(a.plan, "build plan"), {}
    res = [build_one(e, Path(a.papers), Path(a.out), plan["seed"], use, a) for e in plan["instances"]]
    ok = all(r["status"] == "ok" for r in res)
    return emit({"status": "ok" if ok else "findings", "instances": res, "types": use}, OK if ok else FAIL)


if __name__ == "__main__":
    sys.exit(main())

"""Traditional Chinese Markdown bases (SP3): the same MC-C types as mutate.py, for text written in Chinese.

The abstract is the section headed 摘要 and the conclusions the one headed 結論 or 總結. A passage conflicts with a body
sentence that states the same thing and shares at least four Chinese character pairs with it.
"""
from __future__ import annotations

import re
from pathlib import Path

import mutate as M

NUM = re.compile(r"(?<![0-9.A-Za-z_^\-/])(\d{1,4}\.\d{1,4}|\d{2,4})(?![0-9.]|[A-Za-z]*\d)")
UNIT = re.compile(r"\s*(?:[±+\-]\s*[\d.]+\s*)*\$?\s*(?:\\?%|％|[kMGTPE]?e?V\b|[fpna]b\b|[cmkn]m\b|公尺|公分|公里|[mnμ]?s\b|秒|天|年|小時|個?標準差|σ|\\sigma|個?事例|K\b|T\b)")
CL = re.compile(r"(68|90|95|99)\s*\\?[%％]\s*(?=(?:的)?(?:信賴|信心|置信|可信|C\.?L))")


class MarkdownSource:
    def __init__(self, src: Path, main: str):
        self.src, self.main = Path(src), main
        self.files = {main: M.read(self.src / main)}
        self.view, self.spans = self.files[main], []
        t = self.view
        for m in re.finditer(r"^#+[ \t]*(?:[\d.、一二三四五六七八九十]+[ \t]*)?(摘要|結論|總結|結論與展望)[^\n]*\n", t, re.M):
            e = re.compile(r"^#+[ \t]", re.M).search(t, m.end())
            self.spans.append(("abstract" if m.group(1) == "摘要" else "conclusions", main, m.end(), e.start() if e else len(t)))

    def load(self, rel):
        return None

    def in_span(self, f, i):
        return any(a <= i < b for _, _, a, b in self.spans)

    def line(self, f, i):
        return self.files[f].count("\n", 0, i) + 1


def _pairs(s: str) -> set:
    han = re.findall(r"[\u4e00-\u9fff]+", s)
    return {h[i:i + 2] for h in han for i in range(len(h) - 1)}


def candidates_zh(s: MarkdownSource) -> list[dict]:
    f, t, out = s.main, s.files[s.main], []
    taken = set(NUM.findall(t))
    end = m.start() if (m := re.search(r"^#+[ \t]*(?:參考文獻|致謝)", t, re.M)) else len(t)

    def near(i, j, rx, n=4):
        here = _pairs(t[max(0, i - 60):j + 60])
        hits = [m for m in rx.finditer(t, 0, end) if not s.in_span(f, m.start())]
        return [{"file": f, "line": s.line(f, m.start()), "text": M._around(t, m.start(), m.end(), 45)} for m in hits
                if len(here & _pairs(t[max(0, m.start() - 60):m.end() + 60])) >= n]

    def add(kind, where, a, b, new, con):
        if con:
            out.append({"type": kind, "where": where, "file": f, "start": a, "end": b, "new": new, "conflicts": con[:6]})
    for where, _, a, b in s.spans:
        for m in NUM.finditer(t, a, b):
            v = m.group(1)
            if CL.match(t, m.start()) or not UNIT.match(t, m.end()) or re.fullmatch(r"(19|20)\d\d", v):
                continue
            new = M.changed_number(v, taken)
            if new:
                add("number-changed", where, m.start(1), m.end(1), new, near(m.start(), m.end(), re.compile(rf"(?<![0-9.]){re.escape(v)}(?![0-9.]*\d)")))
        for m in CL.finditer(t, a, b):
            v = m.group(1)
            add("cl-changed", where, m.start(1), m.end(1), {"90": "95", "95": "90", "99": "95", "68": "90"}[v], near(m.start(), m.end(), re.compile(rf"{v}\s*\\?[%％]\s*(?:的)?(?:信|置|可|C)")))
        for kind, rx, new, body in (("uncertainty-type", r"系統(?=(?:性)?(?:不確定|誤差))", "統計", r"系統(?:性)?(?:不確定|誤差)"),
                                    ("uncertainty-type", r"統計(?=(?:性)?(?:不確定|誤差))", "系統", r"統計(?:性)?(?:不確定|誤差)"),
                                    ("local-as-global", r"局部(?=顯著)", "全域", r"局部顯著"), ("sidedness", r"單側|單邊", "雙側", r"單側|單邊"),
                                    ("sidedness", r"雙側|雙邊", "單側", r"雙側|雙邊"), ("qualifier-removed", r"初步(?:的)?(?=[\u4e00-\u9fff])", "", r"初步"),
                                    ("qualifier-removed", r"預期(?:的)?(?=(?:靈敏度|上限|解析度))", "", r"預期"),
                                    ("overstated-agreement", r"跡象", "確切證據", r"跡象|尚不足|未達"), ("overstated-agreement", r"暗示", "證實", r"暗示|跡象|尚不足|未達")):
            for m in re.finditer(rx, t[a:b]):
                con = near(a + m.start(), a + m.end(), re.compile(body), 3)
                if kind != "overstated-agreement" or re.search(r"標準差|顯著|σ|sigma", t[max(a, a + m.start() - 120):a + m.end() + 120]):
                    add(kind, where, a + m.start(), a + m.end(), new, con)
    for m in re.finditer(r"(?:^\|[^\n]*\|[ \t]*\n){5,}", t, re.M):
        rows = [(m.start() + r.start(), m.start() + r.end(), r.group(0)) for r in re.finditer(r"^\|[^\n]*\n", m.group(0), re.M)]

        def cell(r):
            return next((float(x.group(0)) for c in r.strip().strip("|").split("|")[1:] if (x := re.search(r"\d+(?:\.\d+)?", c))), None)
        tot = [r for r in rows if re.search(r"總計|合計|總和|總系統|總不確定", r[2]) and cell(r[2])]
        src = [r for r in rows if tot and r[1] <= tot[0][0] and cell(r[2]) is not None and "---" not in r[2]]
        if len(tot) == 1 and len(src) >= 4 and re.search(r"系統|不確定|誤差", t[max(0, m.start() - 200):m.end()]):
            big, total = max(src, key=lambda r: cell(r[2])), cell(tot[0][2])
            whole, rest = (sum(cell(r[2]) ** 2 for r in q) ** 0.5 for q in (src, [r for r in src if r is not big]))
            if abs(whole / total - 1) < 0.04 and rest / total < 0.85:
                add("systematic-removed", "systematics table", big[0], big[1] - 1, "", [{"file": f, "line": s.line(f, tot[0][0]), "text": tot[0][2].strip()}])
    return out

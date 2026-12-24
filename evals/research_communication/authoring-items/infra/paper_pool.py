#!/usr/bin/env python3
"""Real-paper pool for manuscript-review instances (EV4 items 1-4): open-licence arXiv papers by registered rules.

  paper_pool.py list  --from YYYY-MM-DD --until YYYY-MM-DD --out POOL.json [--sets a,b] [--counts-only]
      arXiv OAI-PMH (arXivRaw): primary category in CATEGORIES, licence CC BY 4.0 or CC0, first version posted inside
      the window. --counts-only prints counts per category and writes no file (held-out pools: never titles or ids)
  paper_pool.py fetch --pool POOL.json --quota hep-ex=6,hep-ph=5 --seed S --dest DIR [--min-words 2000]
                      [--max-words 6000] [--max-tries 200]
      candidates of each category in an order shuffled by random.Random(seed); sources are fetched one at a time
      with a pause, and kept when they pass `inspect`; every refusal is counted with its reason in DIR/fetch.json

Kept papers: DIR/<arxiv id>/src/ (the source as posted) and meta.json. Nothing in a source is executed: archives are
unpacked with the tar data filter, TeX is only read (hep-review's latex_reader), never compiled.
Exit codes: 0 ok; 2 bad input; 3 quota not filled.
"""
from __future__ import annotations

import argparse
import collections
import gzip
import io
import json
import random
import re
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "plugins" / "hep-research" / "skills" / "hep-review" / "scripts"))
sys.path.insert(0, str(HERE.parents[3] / "plugins" / "hep-research"))

from e0.common import INCOMPLETE, OK, InputError, emit, load_json, main_guard, write_json  # noqa: E402

CATEGORIES = ("hep-ex", "hep-ph", "astro-ph.HE", "physics.ins-det")
SETS = "physics:hep-ex,physics:hep-ph,physics:astro-ph,physics:physics"
OAI, EPRINT = "https://oaipmh.arxiv.org/oai", "https://export.arxiv.org/e-print/"
PAUSE_S, MAX_SOURCE = 3.0, 30_000_000
AGENT = {"User-Agent": "paper-pool/1 (python-urllib)"}  # generic on purpose: no personal contact
SKIP = re.compile(r"proceedings|white ?paper|review article|thesis|lecture|erratum|withdrawn", re.I)


def get(url: str, tries: int = 3) -> bytes:
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=90) as r:
                return r.read(MAX_SOURCE + 1)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or k == tries - 1:
                raise
            time.sleep(min(int(e.headers.get("Retry-After") or 20), 120))
    raise InputError("unreachable")


def parse_records(xml: str) -> list[dict]:
    """The arXivRaw records of one OAI page (fields as posted; no interpretation)."""
    out = []
    for rec in xml.split("<record>")[1:]:
        f = {k: m.group(1).strip() for k in ("id", "categories", "license", "comments", "title")
             if (m := re.search(rf"<{k}>(.*?)</{k}>", rec, re.S))}
        dates = re.findall(r'<version version="v\d+">\s*<date>(.*?)</date>', rec)
        if "id" in f and "categories" in f and dates:
            d = time.strptime(dates[0].strip()[:25].strip(), "%a, %d %b %Y %H:%M:%S")
            out.append({**f, "primary": f["categories"].split()[0], "v1": time.strftime("%Y-%m-%d", d),
                        "versions": len(dates)})
    return out


def eligible(r: dict, first: str, last: str) -> bool:
    lic = r.get("license", "")
    return r["primary"] in CATEGORIES and first <= r["v1"] <= last and \
        ("licenses/by/4.0" in lic or "publicdomain/zero" in lic)


def cmd_list(a) -> int:
    pool = {}
    for s in a.sets.split(","):
        q = {"verb": "ListRecords", "metadataPrefix": "arXivRaw", "from": getattr(a, "from"), "until": a.until, "set": s}
        while True:
            xml = get(OAI + "?" + urllib.parse.urlencode(q)).decode("utf-8")
            pool.update({r["id"]: r for r in parse_records(xml) if eligible(r, getattr(a, "from"), a.until)})
            tok = re.search(r"<resumptionToken[^>]*>([^<]+)</resumptionToken>", xml)
            time.sleep(PAUSE_S)
            if not tok:
                break
            q = {"verb": "ListRecords", "resumptionToken": tok.group(1)}
    counts = dict(collections.Counter(r["primary"] for r in pool.values()))
    if not a.counts_only:
        write_json(a.out, {"window": [getattr(a, "from"), a.until], "sets": a.sets, "papers": sorted(pool.values(), key=lambda r: r["id"])})
    return emit({"status": "ok", "eligible": counts}, OK)


def unpack(raw: bytes, dest: Path) -> None:
    dest.mkdir(parents=True)
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    try:
        with tarfile.open(fileobj=io.BytesIO(raw)) as t:
            t.extractall(dest, filter="data")
    except tarfile.ReadError:
        if b"\\documentclass" not in raw:
            raise InputError("source is not LaTeX") from None
        (dest / "main.tex").write_bytes(raw)


def main_tex(src: Path) -> Path | None:
    """The one .tex with \\documentclass and \\begin{document}; None when there is none or more than one."""
    c = [p for p in sorted(src.rglob("*.tex")) if b"\\documentclass" in (b := p.read_bytes()) and b"\\begin{document}" in b]
    return c[0] if len(c) == 1 else None


def body_words(view: str) -> int:
    """Words of the abstract and body in the reader's view: author block before the abstract, bibliography and
    display-math lines excluded; a word has at least two letters."""
    i = max(view.lower().find("abstract"), 0)
    ends = [m.start() for m in re.finditer(r"\\?begin\{thebibliography\}|\\bibitem", view)]
    return len(re.findall(r"[A-Za-z]{2,}", re.sub(r"\$[^$]*\$", " ", view[i:min(ends or [len(view)])])))


def inspect(src: Path, lo: int, hi: int) -> dict:
    """{"ok": bool, "why": reason, ...facts}: one main file, readable by latex_reader, length, references present."""
    from hep_review_support import latex_reader as R
    m = main_tex(src)
    if m is None:
        return {"ok": False, "why": "not exactly one main .tex"}

    def load(rel: str):
        p = (src / rel).resolve()
        return p.read_bytes() if p.is_relative_to(src.resolve()) and p.is_file() else None
    rel = m.relative_to(src).as_posix()
    try:
        r = R.render(rel, m.read_bytes(), load)
    except (UnicodeDecodeError, ValueError) as e:
        return {"ok": False, "why": f"reader: {type(e).__name__}"}
    view = r["text"]
    n = body_words(view)
    facts = {"main": rel, "words": n, "figures": len(re.findall(r"graphic", view)),
             "bib": bool(list(src.rglob("*.bbl")) or list(src.rglob("*.bib")) or "bibitem" in view)}
    if not lo <= n <= hi:
        return {"ok": False, "why": "length", **facts}
    if not facts["bib"]:
        return {"ok": False, "why": "no references in the source", **facts}
    if not re.search(r"\\begin\{abstract\}|\\abstract\b", m.read_text(encoding="utf-8", errors="replace")):
        return {"ok": False, "why": "no abstract in the main file", **facts}
    return {"ok": True, "why": "", **facts}


def cmd_fetch(a) -> int:
    pool = load_json(a.pool, "pool")["papers"]
    dest = Path(a.dest)
    quota = {k: int(v) for k, v in (x.split("=") for x in a.quota.split(","))}
    if set(quota) - set(CATEGORIES):
        raise InputError("quota names an unknown category")
    kept, why, tries = collections.Counter(), collections.Counter(), 0
    rng = random.Random(a.seed)
    for cat, want in quota.items():
        order = sorted((r for r in pool if r["primary"] == cat and not SKIP.search(r.get("comments", "") + r["title"])),
                       key=lambda r: r["id"])
        rng.shuffle(order)
        for r in order:
            if kept[cat] >= want or tries >= a.max_tries:
                break
            d = dest / r["id"].replace("/", "_")
            if (d / "meta.json").exists():
                kept[cat] += 1
                continue
            tries += 1
            time.sleep(PAUSE_S)
            tmp = dest / f".tmp-{r['id'].replace('/', '_')}"
            try:
                raw = get(EPRINT + r["id"] + "v1")
                if len(raw) > MAX_SOURCE:
                    raise InputError("source too large")
                unpack(raw, tmp / "src")
                res = inspect(tmp / "src", a.min_words, a.max_words)
            except (InputError, OSError, tarfile.TarError, EOFError) as e:
                res = {"ok": False, "why": f"fetch or unpack: {type(e).__name__}"}
            if res["ok"]:
                write_json(tmp / "meta.json", {**r, "version": "v1", **res})
                tmp.rename(d)
                kept[cat] += 1
            else:
                why[re.sub(r"\d+", "N", res["why"])] += 1
                import shutil
                shutil.rmtree(tmp, ignore_errors=True)
    ok = all(kept[c] >= n for c, n in quota.items())
    write_json(dest / "fetch.json", {"seed": a.seed, "quota": quota, "kept": dict(kept), "tries": tries,
                                     "refused": dict(why), "words": [a.min_words, a.max_words]})
    return emit({"status": "ok" if ok else "incomplete", "kept": dict(kept), "tries": tries, "refused": dict(why)},
                OK if ok else INCOMPLETE)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list")
    p.add_argument("--from", required=True)
    p.add_argument("--until", required=True)
    p.add_argument("--sets", default=SETS)
    p.add_argument("--out", default="pool.json")
    p.add_argument("--counts-only", action="store_true")
    p = sub.add_parser("fetch")
    p.add_argument("--pool", required=True)
    p.add_argument("--quota", required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--dest", required=True)
    p.add_argument("--min-words", type=int, default=2000)
    p.add_argument("--max-words", type=int, default=6000)
    p.add_argument("--max-tries", type=int, default=200)
    a = ap.parse_args(argv)
    return cmd_list(a) if a.cmd == "list" else cmd_fetch(a)


if __name__ == "__main__":
    sys.exit(main())

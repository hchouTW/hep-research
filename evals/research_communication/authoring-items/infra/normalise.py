#!/usr/bin/env python3
"""Normaliser (E0 item 7, TASK §6.6); frozen with its sha256 at T4.

  normalise.py graders --outputs DIR --cases-root DIR --seed S --out DIR --key-dir DIR [--plan PLAN.json]
      for graders: per case, every run's deliverable files (text files under out/; plan files, see markers.json
      plan_file_globs, kept only when case.json has "keep_plan": true) under an opaque id, without version labels
      (snapshot commits and sandbox paths redacted), in a seeded random order (OUT/<case>/order.json); the label key
      to KEY-DIR/grader-key.json
  normalise.py pairs --outputs DIR --cases-root DIR --pairs PAIRS.json --seed S --out DIR --key-dir DIR
      blind pair files: PAIRS.json = {"pairs": [{"case", "round"}, ...]}; for each, the baseline and candidate runs of
      that round as Draft 1 / Draft 2 in seeded random order; final delivered text only (deliverable files joined,
      plan files, file names, tool logs and the markers of markers.json removed), same formatting, word counts, the
      case inputs alongside; OUT/pair-<k>.md; the label key and removal counts to KEY-DIR/pair-key.json; a draft
      losing more than max_removed_share of its words is listed for manual review (exit 1)
Discarded attempts (<run>.infra-<n>, <run>.stale-<hex>) and infrastructure-evidence records are never used; two
folders for one run stop the command (exit 3).
Run folders are those written by run_answers.py (record.json with case, version, round; out/; stream.jsonl).
Prints only status and counts. Exit codes: 0 ok; 1 manual review needed; 2 bad input; 3 a planned run is missing.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import random
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_case, load_json, main_guard, write_json  # noqa: E402

HERE = Path(__file__).resolve().parent
TEXT_EXT = {".md", ".txt", ".tex", ".rst", ".json", ".csv", ".bib", ""}
CJK_RE = re.compile(r"[㐀-鿿豈-﫿　-〿＀-￯]")


ATTEMPT_RE = re.compile(r"\.(?:infra-\d+|stale-[0-9a-f]+)$")


def load_markers(path) -> dict:
    m = load_json(path, "markers")
    return {"span": [re.compile(p, re.I) for p in m["span_patterns"]],
            "line": [re.compile(p, re.I) for p in m["line_only_patterns"]], "plan": m["plan_file_globs"],
            "max_share": float(m.get("max_removed_share", 0.02)),
            "count": [re.compile(p, re.I) for p in m.get("count_only_patterns", [])]}


def runs_by_key(outputs: Path) -> tuple[dict, list]:
    """{(case, version, round): (folder, record)} of the runs that count, and the keys found twice. Discarded
    attempts (<run>.infra-<n>, <run>.stale-<hex>) and records of infrastructure evidence never count; a run whose
    model session started counts as it is, whatever its status (TASK §6.6)."""
    out, dups = {}, []
    for rec in sorted(outputs.glob("*/record.json")):
        if ATTEMPT_RE.search(rec.parent.name):
            continue
        r = json.loads(rec.read_text(encoding="utf-8"))
        if r.get("infra_evidence") or "case" not in r:
            continue
        k = (r["case"], r["version"], r["round"])
        if k in out:
            dups.append("%s#%s#r%s" % k)
        out[k] = (rec.parent, r)
    return out, dups


def is_plan(name: str, markers: dict) -> bool:
    return any(fnmatch.fnmatch(name.lower(), g) for g in markers["plan"])


def deliverables(run: Path, markers: dict, keep_plan: bool) -> list:
    out = []
    for p in sorted((run / "out").rglob("*")):
        rel = p.relative_to(run / "out").as_posix()
        if not p.is_file() or p.is_symlink() or p.suffix.lower() not in TEXT_EXT or rel.startswith("."):
            continue
        if is_plan(p.name, markers) and not keep_plan:
            continue
        out.append(p)
    return out


def tidy(text: str) -> str:
    """Same formatting for every output: LF, no trailing blanks, no front matter, '-' bullets, <= 1 blank line."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    text = "\n".join(re.sub(r"^(\s*)[*+] ", r"\1- ", ln.rstrip()) for ln in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def redact_labels(text: str, commits: list) -> tuple[str, int]:
    n = 0
    for c in commits:
        for form in (c, c[:12], c[:7]):
            if form and form in text:
                n += text.count(form)
                text = text.replace(form, "[redacted]")
    text, k = re.subn(r"/plugin/hep-research\S*", "[path]", text)
    return text, n + k


def strip_markers(text: str, markers: dict) -> tuple[str, int]:
    """Remove marker spans (never their line), and lines that are wholly a shell command. Returns (text, matches)."""
    n, lines = 0, []
    for ln in text.split("\n"):
        if any(p.fullmatch(ln) for p in markers["line"]):
            n += 1
            continue
        lines.append(ln)
    text = "\n".join(lines)
    for p in markers["span"]:
        text, k = p.subn("", text)
        n += k
    text = re.sub(r"[ \t]{2,}", " ", text)
    return re.sub(r" +([,.;:)])", r"\1", text), n


def residual_cues(text: str, markers: dict) -> int:
    """Span markers left after stripping plus candidate terms that are counted, never removed (count_only_patterns)."""
    return sum(len(p.findall(text)) for p in markers["span"] + markers.get("count", []))


def word_count(text: str) -> int:
    """Words outside CJK script plus one per CJK character."""
    return len(CJK_RE.findall(text)) + len(re.findall(r"\S+", CJK_RE.sub(" ", text)))


def final_text(run: Path, markers: dict) -> str:
    parts = [p.read_text(encoding="utf-8", errors="replace") for p in deliverables(run, markers, False)
             if p.suffix.lower() in (".md", ".txt", ".tex", ".rst", "")]
    if parts:
        return "\n\n---\n\n".join(parts)
    for line in reversed((run / "stream.jsonl").read_text(encoding="utf-8").splitlines()):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "result":
            return str(ev.get("result") or "")
    return ""


def opaque(seed: int, run_id: str) -> str:
    return "o" + hashlib.sha256(f"{seed}:{run_id}".encode()).hexdigest()[:10]


def cmd_graders(a, runs, markers) -> int:
    out, key = Path(a.out), {}
    commits = sorted({r["commit"] for _, r in runs.values() if r.get("commit")})
    out.mkdir(parents=True, exist_ok=True)
    total = 0
    for case in sorted({k[0] for k in runs}):
        cfg = load_case(Path(a.cases_root) / case)
        group = [(k, v) for k, v in runs.items() if k[0] == case]
        ids = []
        for (c, ver, rnd), (run, rec) in group:
            oid = opaque(a.seed, rec["run_id"])
            d = out / case / oid
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
            red = 0
            for p in deliverables(run, markers, bool(cfg.get("keep_plan"))):
                text, n = redact_labels(tidy(p.read_text(encoding="utf-8", errors="replace")), commits)
                red += n
                t = d / p.relative_to(run / "out")
                t.parent.mkdir(parents=True, exist_ok=True)
                t.write_text(text, encoding="utf-8")
            cues = sum(residual_cues(t.read_text(encoding="utf-8"), markers) for t in d.rglob("*") if t.is_file())
            key.setdefault(case, {})[oid] = {"run_id": rec["run_id"], "version": ver, "round": rnd,
                                             "redactions": red, "residual_cues": cues, "status": rec.get("status")}
            ids.append(oid)
            total += 1
        random.Random(f"{a.seed}:{case}").shuffle(ids)
        write_json(out / case / "order.json", {"case": case, "outputs": ids})
    missing = []
    if a.plan:
        planned = {(e["case"], e["version"], e["round"]) for e in load_json(a.plan, "plan")["plan"]}
        missing = sorted("%s#%s#r%s" % k for k in planned - set(runs))
    Path(a.key_dir).mkdir(parents=True, exist_ok=True, mode=0o700)
    write_json(Path(a.key_dir) / "grader-key.json", {"seed": a.seed, "key": key, "missing": missing})
    return emit({"status": "incomplete" if missing else "ok", "outputs": total, "cases": len(key),
                 "missing": missing}, INCOMPLETE if missing else OK)


def case_inputs(case_dir: Path) -> str:
    cfg = load_case(case_dir)
    parts = ["## Case\n", cfg["prompt"].strip(), ""]
    for p in sorted(case_dir.rglob("*")):
        if p.is_file() and p.name != "case.json":
            rel = p.relative_to(case_dir).as_posix()
            try:
                body = p.read_text(encoding="utf-8")
                parts += [f"### Input: {rel}\n", body.strip(), ""]
            except UnicodeDecodeError:
                parts += [f"### Input: {rel} (binary, see the case folder)\n"]
    return "\n".join(parts)


def cmd_pairs(a, runs, markers) -> int:
    pairs = load_json(a.pairs, "pairs").get("pairs") or []
    out, key, missing, review = Path(a.out), {}, [], []
    out.mkdir(parents=True, exist_ok=True)
    for k, pr in enumerate(pairs, 1):
        b = runs.get((pr["case"], "baseline", pr["round"]))
        c = runs.get((pr["case"], "candidate", pr["round"]))
        if not b or not c:
            missing.append(f"{pr['case']}#r{pr['round']}")
            continue
        drafts = [("baseline", b), ("candidate", c)]
        random.Random(f"{a.seed}:pair:{k}:{pr['case']}:{pr['round']}").shuffle(drafts)
        body = [f"# Pair {k}\n", case_inputs(Path(a.cases_root) / pr["case"]),
                "Question: which draft needs fewer changes before submission? List those changes in one line, "
                "and guess which draft is the candidate.\n"]
        entry = {"case": pr["case"], "round": pr["round"]}
        for i, (ver, (run, rec)) in enumerate(drafts, 1):
            before = tidy(final_text(run, markers))
            text, n = strip_markers(before, markers)
            text = tidy(text)
            w0, w1 = word_count(before), word_count(text)
            share = (w0 - w1) / w0 if w0 else 0.0
            body += [f"## Draft {i} ({w1} words)\n", text]
            entry[f"draft{i}"] = {"run_id": rec["run_id"], "version": ver, "removed_markers": n,
                                  "removed_words": w0 - w1, "removed_chars": len(before) - len(text),
                                  "removed_share": round(share, 4)}
            if share > markers["max_share"]:
                review.append(f"pair-{k:02d}")
        entry["candidate_is"] = 1 if drafts[0][0] == "candidate" else 2
        (out / f"pair-{k:02d}.md").write_text("\n".join(body), encoding="utf-8")
        key[f"pair-{k:02d}"] = entry
    Path(a.key_dir).mkdir(parents=True, exist_ok=True, mode=0o700)
    write_json(Path(a.key_dir) / "pair-key.json", {"seed": a.seed, "key": key, "manual_review": review})
    code = FAIL if review else INCOMPLETE if missing else OK
    status = "findings" if review else "incomplete" if missing else "ok"
    return emit({"status": status, "pairs": len(key), "missing": missing, "manual_review": review}, code)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("graders", "pairs"):
        p = sub.add_parser(name)
        for n in ("--outputs", "--cases-root", "--out", "--key-dir"):
            p.add_argument(n, required=True)
        p.add_argument("--seed", type=int, required=True)
        p.add_argument("--markers", default=str(HERE / "markers.json"))
        if name == "pairs":
            p.add_argument("--pairs", required=True)
        else:
            p.add_argument("--plan", default=None, help="the run plan: report planned runs that are missing")
    a = ap.parse_args(argv)
    if Path(a.key_dir).resolve() == Path(a.out).resolve() or \
            Path(a.key_dir).resolve().is_relative_to(Path(a.out).resolve()):
        raise InputError("the key folder must be separate from the output folder")
    runs, dups = runs_by_key(Path(a.outputs))
    if dups:
        return emit({"status": "incomplete", "error": "two run folders for the same run", "duplicates": dups},
                    INCOMPLETE)
    if not runs:
        raise InputError("no run folders with record.json")
    markers = load_markers(a.markers)
    return cmd_graders(a, runs, markers) if a.cmd == "graders" else cmd_pairs(a, runs, markers)


if __name__ == "__main__":
    sys.exit(main())

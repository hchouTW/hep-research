#!/usr/bin/env python3
"""Ties the outputs of E-R2, E-S1 and E-S2 to their arms, to the digests committed before the reveal and to the frozen inputs.

  check_run.py reviews --launch LAUNCH.json --list LIST [--write]
      --write: after the last review, writes one line per planned review, sha256 of its DIGESTS file, as `sha256sum` does. Without
      it: every planned review is in LIST and unchanged, file by file, and its record names the commit, the prompt and the
      model of its arm. Prints counts and the digest of LIST only
  check_run.py files --digests DIGESTS.json FILE...      each FILE has the digest that DIGESTS.json gives under its name
  check_run.py cards --build BUILD.json --cards DIR      the cards that auditor and readers see are the frozen ones

Exit codes: 0 ok; 1 a difference; 2 bad input; 3 reviews left.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import launch_trials as L  # noqa: E402
import run_trials as T  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_json, main_guard, sha256_file  # noqa: E402


def option(args: list, name: str):
    return args[args.index(name) + 1] if name in args else None


def unchanged(d: Path) -> bool:
    lines = [x.split("  ", 1) for x in (d / "DIGESTS").read_text(encoding="utf-8").splitlines()]
    files = {p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file() and not p.is_symlink()} - {"DIGESTS"}
    links = {p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_symlink()}
    named = {r: h for h, r in lines}
    return files <= set(named) and set(named) <= files | links and all(sha256_file(d / r) == named[r] for r in files)


def cmd_reviews(a) -> int:
    doc, now, bad, n = load_json(a.launch, "launch file"), {}, Counter(), Counter()
    for e in L.reviews(doc):
        arm, x = e["arm"], doc["arms"][e["arm"]]
        st, t = L.state(x, e["start"]), T.load_plan(x["plan"])[e["start"]]
        n[f"{arm}:{st}"] += 1
        d = Path(x["outputs"]) / f"{t['case']}__trial{t['trial']}"
        if st == "left":
            continue
        rec = load_json(d / "record.json", "record")
        prompt = option(x["args"], "--prompt") or str(HERE / "prompts" / "stats-coordinator.md")
        want = {"commit": option(x["args"], "--commit"), "model_requested": option(x["args"], "--model"), "coordinator_prompt_sha256": sha256_file(prompt)}
        if "commit" in rec or not rec.get("interrupted"):  # a job that died with its node left no such field, and no review
            for k, v in want.items():
                bad[f"{arm}: other {k}"] += rec.get(k) != v
        bad[f"{arm}: changed after its end"] += not unchanged(d)
        now[f"{arm}/{d.name}/DIGESTS"] = sha256_file(d / "DIGESTS")
    if any(k.endswith(":left") for k in n):
        return emit({"status": "incomplete", "reviews": dict(n)}, INCOMPLETE)
    text = "".join(f"{h}  {r}\n" for r, h in sorted(now.items()))
    f = Path(a.list)
    if a.write:
        if f.exists() and f.read_text(encoding="utf-8") != text:
            raise InputError("the list exists and differs: reviews changed after it was written")
        f.write_text(text, encoding="utf-8")
    elif not f.is_file():
        raise InputError("no list of digests")
    else:
        bad["reviews that differ from the list"] = len(set(f.read_text(encoding="utf-8").splitlines()) ^ set(text.splitlines()))
    bad = {k: v for k, v in bad.items() if v}
    return emit({"status": "findings" if bad else "ok", "reviews": dict(n), "differences": bad, "list_sha256": sha256_file(f)}, FAIL if bad else OK)


def cmd_files(a) -> int:
    want = load_json(a.digests, "digests")
    bad = sorted(Path(f).name for f in a.files if not Path(f).is_file() or sha256_file(Path(f)) != want.get(Path(f).name))
    return emit({"status": "findings" if bad else "ok", "files": len(a.files), "different": bad}, FAIL if bad else OK)


def cards_differ(cards: Path, want: dict) -> list:
    return sorted(n for n, h in want.items() if not (cards / n).is_file() or sha256_file(cards / n) != h) + sorted(p.name for p in cards.iterdir() if p.name not in want)


def cmd_cards(a) -> int:
    bad = cards_differ(Path(a.cards), load_json(a.build, "build configuration")["cards_sha256"])
    return emit({"status": "findings" if bad else "ok", "different": bad}, FAIL if bad else OK)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("reviews")
    p.add_argument("--launch", required=True)
    p.add_argument("--list", required=True)
    p.add_argument("--write", action="store_true")
    p = sub.add_parser("files")
    p.add_argument("--digests", required=True)
    p.add_argument("files", nargs="+")
    p = sub.add_parser("cards")
    p.add_argument("--build", required=True)
    p.add_argument("--cards", required=True)
    a = ap.parse_args(argv)
    return {"reviews": cmd_reviews, "files": cmd_files, "cards": cmd_cards}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""E-R2 case building around mutate.py (EV4 items 3, 5-7): proposals, vetting, the seeded draw, audit sheets.

  er2_build.py propose --papers DIR --config CFG.json --seed S --out PROPOSALS.json [--literature N]
      up to `per_type` places of every MC-C type, `per_judged` of every MC-J type and `per_pair` interacting pairs, each from a
      different paper where possible, in the seed's order. --literature N: fetch INSPIRE records for the first N papers
  er2_build.py vet --proposals P.json --papers DIR --runs RUNS --model M [sandbox options]
      one fresh session per paper reads the unchanged paper and each proposal. It can only remove a proposal
  er2_build.py merge-vet --proposals P.json --papers DIR --runs RUNS --out VETTED.json
  er2_build.py draw --vetted VETTED.json --papers DIR --config CFG.json --seed S --out BUILD.json
      BUILD.json for `mutate.py build`: defect instances, unmodified controls, missing-input instances, and an ordered reserve
      of defect instances and controls; exit 3 with the list of counts the pool cannot give. --sp2 DIR: papers with a draft there are left out
  er2_build.py sp2 --pool POOL.json --dest DIR [--max N]
      natural corrections: first and last version of papers whose replacement comment names a correction, with the changed passages
  er2_build.py sheets --author EVAL_DIR --config CFG.json --seed S [--sp2 DIR]
      one plain-text sheet per item the user decides (EVAL_DIR/private/audit/NN-*.txt): every MC-J mutation, a sample of MC-C ones,
      every SP2 draft, the major candidates of the control audit
  er2_build.py collect --author EVAL_DIR    reads the ANSWER lines; an unanswered item is dropped, never guessed
  er2_build.py apply-audit --author EVAL_DIR --build BUILD.json[,BUILD2.json] --out FINAL.json [--sp2 DIR --config CFG.json --seed S]
      the build plan without rejected or unanswered mutations and without dropped types (an instance left without a defect goes),
      with the confirmed SP2 papers added and the reserve filling what the audit or SP2 left open; build it into a new,
      empty EVAL_DIR. Exit 3 below min_control, min_mc_instances or min_mc_defects: the evaluation does not start then
  er2_build.py bases --bases DIR --out PAPERS    Markdown bases (DIR/z1/manuscript.md) in the layout of a papers folder
Exit codes: 0 ok; 1 a session failed; 2 bad input; 3 counts not reachable, or sheets not answered.
"""
from __future__ import annotations

import argparse
import difflib
import json
import random
import re
import secrets
import shutil
import sys
import textwrap
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import grade_items as G  # noqa: E402
import mc_judged as J  # noqa: E402
import mutate as M  # noqa: E402
from e0 import panel  # noqa: E402
from e0.cli import add_common, resolve  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_json, main_guard, sha256_file, write_json  # noqa: E402

PROMPT = HERE / "prompts" / "mutation-vetter.md"
CONFIG = {"per_type": 6, "per_judged": 3, "per_figure": 8, "per_pair": 8, "defect": 9, "pairs": 4, "single": 3, "figure_only": 2, "judged_max": 4, "min_uses": 2, "max_per_instance": 4,
          "control": 10, "missing": 2, "long_min": 4, "long_words": 4000, "audit_mcc": 6, "audit_controls": 8, "sp2_defect": 3, "sp2_control": 2,
          "control_reserve": 6, "defect_reserve": 3, "min_control": 14, "min_mc_instances": 11, "min_mc_defects": 17}
TALK = re.compile(r"present|contribut|conference|talk|workshop|symposium|comments \(including", re.I)
SUPPLEMENT = re.compile(r"[^.]{0,200}\b(?P<what>supplement(?:al|ary) (?:material|information|note)s?|ancillary files?|(?:the )?(?:HEPData|Zenodo) (?:record|repository|entry|data ?set))\b[^.]{0,120}\.", re.I)
CORRECTED = re.compile(r"correct|erratum|typo|error|fixed|mistake|wrong", re.I)


def config(path) -> dict:
    c = load_json(path, "config")
    if set(c) - set(CONFIG):
        raise InputError(f"unknown config field {sorted(set(c) - set(CONFIG))[0]}")
    return {**CONFIG, **c}


def papers_of(root) -> dict:
    return {p.parent.name: load_json(p, "paper meta") for p in sorted(Path(root).glob("*/meta.json"))}


def load_source(root, name: str, meta: dict):
    return M.source_of(Path(root) / name / "src", meta["main"])


def edit(s, x: dict) -> dict:
    t = s.files[x["file"]]
    return {"type": x["type"], "file": x["file"], "line": s.line(x["file"], x["start"]), "start": x["start"], "end": x["end"], "old": t[x["start"]:x["end"]],
            "new": x["new"], "passage": M._around(t, x["start"], x["end"], 200),
            "changed": re.sub(r"\s+", " ", t[max(0, x["start"] - 200):x["start"]] + x["new"] + t[x["end"]:x["end"] + 200]).strip()}


def cmd_propose(a) -> int:
    cfg, metas = config(a.config), papers_of(a.papers)
    order = list(metas)
    random.Random(f"{a.seed}:papers").shuffle(order)
    found, unread = {}, []
    for k, name in enumerate(order):
        try:
            s = load_source(a.papers, name, metas[name])
        except (OSError, ValueError) as e:
            unread.append(f"{name}: {type(e).__name__}")
            continue
        recs = M.cached_literature(s, Path(a.papers) / name)[1] if k < a.literature and s.main.endswith(".tex") else []
        c = M.all_candidates(s, recs)
        rng = random.Random(f"{a.seed}:{name}")
        by = {}
        for x in c:
            by.setdefault((x.get("mc", "MC-C"), x["type"]), []).append([x])
        by[("pair", "pair")] = J.pairs(s, [x for x in c if x.get("mc", "MC-C") == "MC-C"]) if s.main.endswith(".tex") else []
        for g, xs in by.items():
            if xs:
                found.setdefault(g, []).append((name, s, rng.choice(xs)))
    for g, xs in found.items():  # a figure-only place needs its figure, and the vetting may run where nothing converts it
        if g[1] == "figure-only":
            xs[:] = [x for x in xs if not M.pictures(x[1], Path(a.papers) / x[0])[1]]
    out, used, avail = [], Counter(), {}
    for g in sorted(found, key=lambda g: (g[0] != "pair", len(found[g]), g)):  # the scarce ones first
        avail["/".join(g)] = len(found[g])
        want = cfg["per_pair"] if g[0] == "pair" else cfg["per_figure"] if g[1] == "figure-only" else cfg["per_judged"] if g[0] == "MC-J" else cfg["per_type"]
        for name, s, xs in sorted(found[g], key=lambda r: (used[r[0]], order.index(r[0])))[:want]:
            used[name] += 1
            x = xs[0]
            out.append({"id": f"m{len(out) + 1:03d}", "paper": name, "mc": "MC-C" if g[0] == "pair" else g[0], "pair": g[0] == "pair", "types": [k["type"] for k in xs],
                        "nature": " ".join({**M.NATURE, **J.NATURE}[k["type"]].format(where=k["where"]) for k in xs), "edits": [edit(s, k) for k in xs],
                        "conflicts": [c for k in xs for c in k["conflicts"]][:8], **({"question": x["check"]} if "check" in x else {}), **({"figure": x["picture"]} if "picture" in x else {})})
    write_json(a.out, {"seed": a.seed, "papers": len(metas), "unreadable": unread, "papers_with_a_place": avail, "proposals": out})
    return emit({"status": "ok", "papers": len(metas), "unreadable": len(unread), "proposals": len(out), "papers_with_a_place": avail}, OK)


def cmd_vet(a) -> int:
    r, props, metas = resolve(a), load_json(a.proposals, "proposals")["proposals"], papers_of(a.papers)
    runs, code, res = Path(a.runs).resolve(), OK, []
    for name in sorted({p["paper"] for p in props})[a.part[0] - 1::a.part[1]]:
        s = load_source(a.papers, name, metas[name])
        st = panel.stage_dir(r["work"])
        try:
            (st / "paper" / "figures").mkdir(parents=True)
            for f, t in s.files.items():
                (st / "paper" / f).parent.mkdir(parents=True, exist_ok=True)
                (st / "paper" / f).write_text(t, encoding="utf-8")
            mine = [p for p in props if p["paper"] == name]
            if any("figure" in p for p in mine):
                pngs, lost = M.pictures(s, Path(a.papers) / name)
                if lost:
                    raise InputError(f"{name}: {len(lost)} figures have no PNG; run propose where pdftoppm and gs exist")
                for g in pngs:
                    shutil.copy2(g, st / "paper" / "figures" / g.name)
            if (Path(a.papers) / name / "records.json").exists():
                shutil.copy2(Path(a.papers) / name / "records.json", st / "paper" / "records.json")
            write_json(st / "proposals.json", [{"item": p["id"], "nature": p["nature"], "conflicts": p["conflicts"], **{k: p[k] for k in ("question", "figure") if k in p},
                                                "changes": [{k: e[k] for k in ("file", "line", "old", "new", "passage", "changed")} for e in p["edits"]]} for p in mine])
            x = panel.run_grader(a=a, r=r, slot="g1", gid=f"vet__{name}", dest=runs / name, prompt=PROMPT.read_text(encoding="utf-8"), ro=[(st, "/grading")],
                                 forbid=[Path(a.papers).resolve(), runs], case=None, meta={"kind": "mutation-vetter", "prompt_file_sha256": sha256_file(PROMPT)})
        finally:
            shutil.rmtree(st, ignore_errors=True)
        res.append(x)
        code = code if x.get("status") in ("ok", "done-before") else FAIL
    return emit({"status": "ok" if code == OK else "findings", "sessions": len(res), "not_ok": [x for x in res if x.get("status") not in ("ok", "done-before")]}, code)


def cmd_merge_vet(a) -> int:
    doc, n = load_json(a.proposals, "proposals"), Counter()
    for p in doc["proposals"]:
        root = Path(a.papers) / p["paper"]
        try:
            v = G.read_verdicts(Path(a.runs) / p["paper"] / "out" / "verdicts.json").get(p["id"]) or {}
        except (OSError, ValueError, KeyError, TypeError):
            v = {}
        w = {**v, "file": re.sub(r"^(?:/grading/)?(?:paper/)?", "", str(v.get("file") or ""))}
        ok = v.get("verdict") in ("defect", "not-a-defect", "unsure")
        seen = w["file"].startswith("figures/") or w["file"] == "records.json" or not G.unsupported(w, root / "src", "paper")
        p["vet"] = {"verdict": v["verdict"] if ok else "no-verdict", "quote_found": bool(ok and seen), "why": v.get("why")}
        p["accepted"] = p["vet"]["verdict"] == "defect" and p["vet"]["quote_found"]
        n[p["vet"]["verdict"] + ("" if p["vet"]["quote_found"] or not ok else " without its quote")] += 1
    write_json(a.out, doc)
    by = {t: [sum(p["accepted"] for p in doc["proposals"] if key(p) == t), sum(key(p) == t for p in doc["proposals"])] for t in sorted({key(p) for p in doc["proposals"]})}
    return emit({"status": "ok", "verdicts": dict(n), "accepted_of_proposed": by}, OK)


def key(p: dict) -> str:
    return "pair" if p["pair"] else p["types"][0]


def draw(props: list[dict], metas: dict, cfg: dict, seed, sources=None) -> tuple[list[dict], list[str], dict]:
    """(instances, shortfalls, uses of each type). Every choice follows the seed; a paper has one role only."""
    rng = random.Random(f"{seed}:draw")
    good = [p for p in props if p["accepted"]]
    rng.shuffle(good)
    chosen: dict = {}  # paper -> proposals
    uses, short = Counter(), []

    def fits(p) -> bool:
        have = [e for q in chosen.get(p["paper"], []) for e in q["edits"]]
        return p not in chosen.get(p["paper"], []) and len(have) + len(p["edits"]) <= cfg["max_per_instance"] and \
            all(e["file"] != h["file"] or e["start"] > h["end"] + 200 or h["start"] > e["end"] + 200 for e in p["edits"] for h in have) and \
            not (set(p["types"]) & {t for q in chosen.get(p["paper"], []) for t in q["types"]})

    def room_for_second(name) -> bool:
        ones = sum(sum(len(q["edits"]) for q in v) == 1 for v in chosen.values())
        return sum(len(q["edits"]) for q in chosen[name]) > 1 or ones + cfg["defect"] - len(chosen) > cfg["single"]

    def judged() -> int:
        return sum(q["mc"] == "MC-J" for v in chosen.values() for q in v)

    def take(p) -> None:
        chosen.setdefault(p["paper"], []).append(p)
        uses.update(p["types"])
    for name, n, sel in (("pairs", cfg["pairs"], lambda p: p["pair"]), ("figure_only", cfg["figure_only"], lambda p: p["types"] == ["figure-only"])):
        got = 0
        for p in good:
            if got < n and sel(p) and p["paper"] not in chosen:
                take(p)
                got += 1
        if got < n:
            short.append(f"{name}: {got} of {n}")
    kinds = sorted({t for p in good if p["mc"] == "MC-C" for t in p["types"]}, key=lambda t: (sum(t in p["types"] for p in good), t))
    for goal in range(1, cfg["min_uses"] + 1):  # the scarcest type first, once for all, then again; a paper of its own while there is room
        for t in kinds:
            c = [p for p in good if not p["pair"] and t in p["types"] and fits(p)]
            new = [p for p in c if p["paper"] not in chosen] if len(chosen) < cfg["defect"] else []
            old = [p for p in c if p["paper"] in chosen and room_for_second(p["paper"])]
            if uses[t] < goal and (new or old):
                take((new or old)[0])
    for p in good:
        if p["mc"] == "MC-J" and judged() < cfg["judged_max"] and (room_for_second(p["paper"]) if p["paper"] in chosen else len(chosen) < cfg["defect"]) and fits(p) and p["types"][0] not in uses:
            take(p)
    for p in good:
        if len(chosen) < cfg["defect"] and p["mc"] == "MC-C" and not p["pair"] and p["paper"] not in chosen:
            take(p)
    single = sum(sum(len(p["edits"]) for p in v) == 1 for v in chosen.values())
    for name, got, n in (("defect", len(chosen), cfg["defect"]), ("single", single, cfg["single"])):
        if got < n:
            short.append(f"{name}: {got} of {n}")
    short += [f"type {t}: {uses[t]} of {cfg['min_uses']}" for t in M.NATURE if uses[t] < cfg["min_uses"]]
    def entry(p, v) -> dict:
        return {"paper": p, "kind": "defect", "pair": any(q["pair"] for q in v), "pick": [{k: e[k] for k in ("type", "file", "start", "end")} for q in v for e in q["edits"]],
                "proposals": [q["id"] for q in v]}
    inst = [entry(p, v) for p, v in sorted(chosen.items())]
    spare: dict = {}  # defect instances of papers of their own, for places the user's audit empties
    for second in (False, True):
        for p in good:
            have = spare.get(p["paper"], [])
            if p["mc"] == "MC-C" and not p["pair"] and p["paper"] not in chosen and (len(have) == 1 and p["types"] != have[0]["types"] and all(
                    e["file"] != h["file"] or e["start"] > h["end"] + 200 or h["start"] > e["end"] + 200 for e in p["edits"] for h in have[0]["edits"])
                    if second else not have and len(spare) < cfg["defect_reserve"]):
                spare.setdefault(p["paper"], []).append(p)
    if len(spare) < cfg["defect_reserve"]:
        short.append(f"defect_reserve: {len(spare)} of {cfg['defect_reserve']}")
    free = [p for p in metas if p not in chosen and p not in spare and not TALK.search(metas[p].get("comments") or "")]
    rng.shuffle(free)
    missing = []
    for p in free:
        if len(missing) < cfg["missing"] and sources and (m := sources(p)):
            missing.append({"paper": p, "kind": "missing", "missing": m})
    free = [p for p in free if p not in {m["paper"] for m in missing}]
    need_long = max(0, cfg["long_min"] - sum(metas[i["paper"]]["words"] > cfg["long_words"] for i in inst + missing))
    long_ = [p for p in free if metas[p]["words"] > cfg["long_words"]][:need_long]
    rest, cats = [p for p in free if p not in long_], Counter(metas[p]["primary"] for p in long_)
    controls = list(long_)
    while len(controls) < cfg["control"] and rest:  # the categories in turn, so no setting crowds out another
        p = min(rest, key=lambda q: (cats[metas[q]["primary"]], rest.index(q)))
        rest.remove(p)
        cats[metas[p]["primary"]] += 1
        controls.append(p)
    for name, got, n in (("missing", len(missing), cfg["missing"]), ("control", len(controls), cfg["control"]), ("long papers", len(long_), need_long)):
        if got < n:
            short.append(f"{name}: {got} of {n}")
    return inst + missing + [{"paper": p, "kind": "control"} for p in controls], short, dict(uses), [entry(p, v) for p, v in spare.items()]


def missing_input(root, metas):
    def look(name: str):
        s = load_source(root, name, metas[name])
        for f, t in s.files.items():
            m = SUPPLEMENT.search(t, max(t.find("\\end{abstract}"), 0))
            if m:
                what, ln = " ".join(m.group("what").split()), s.line(f, m.start("what"))
                return {"what": f"{what} that the paper refers to", "where": f"{f} line {ln}",
                        "ask": f"Also check the results that the paper bases on its {re.sub(r'^the ', '', what)} (see {f}, line {ln}) against that material."}
        return None
    return look


def cmd_draw(a) -> int:
    cfg, metas, doc = config(a.config), papers_of(a.papers), load_json(a.vetted, "vetted proposals")
    taken = {load_json(f, "SP2 draft")["paper"] for f in Path(a.sp2).glob("*/draft.json")} if a.sp2 else set()
    metas = {n: m for n, m in metas.items() if m.get("id") not in taken}
    inst, short, uses, spare = draw([p for p in doc["proposals"] if p["paper"] in metas], metas, cfg, a.seed, missing_input(a.papers, metas))
    rng = random.Random(f"{a.seed}:order")
    rng.shuffle(inst)
    used = {e["paper"] for e in inst + spare}
    free = sorted(n for n in metas if n not in used and not TALK.search(metas[n].get("comments") or ""))
    rng.shuffle(free)
    reserve = spare + [{"paper": n, "kind": "control"} for n in free[:cfg["control_reserve"]]]
    if len(reserve) - len(spare) < cfg["control_reserve"]:
        short.append(f"control_reserve: {len(reserve) - len(spare)} of {cfg['control_reserve']}")
    for e in inst + reserve:
        e.update(id="r" + secrets.token_hex(4), root=str(Path(a.papers).resolve()))
    write_json(a.out, {"seed": a.seed, "config": cfg, "shortfalls": short, "uses": uses, "instances": inst, "reserve": reserve})
    code = INCOMPLETE if short else OK
    return emit({"status": "incomplete" if short else "ok", "kinds": dict(Counter(e["kind"] for e in inst)), "uses": uses, "shortfalls": short,
                 "primary": dict(Counter(metas[e["paper"]]["primary"] for e in inst))}, code)


# ---------------------------------------------------------------- SP2: natural corrections

def changed_passages(old: str, new: str) -> list[dict]:
    """Sentences of OLD that NEW changes, with their line in OLD; moved or reflowed text is no change."""
    def cut(t):
        t = M.strip_comments(t)
        a = max(t.find("\\begin{document}"), 0)
        return [(t.count("\n", 0, x) + 1, " ".join(t[x:y].split())) for x, y in J.sentences(t, a, len(t))]
    o, n = cut(old), cut(new)
    sm = difflib.SequenceMatcher(None, [x for _, x in o], [x for _, x in n], autojunk=False)
    return [{"line": o[min(i1, len(o) - 1)][0], "first": " ".join(x for _, x in o[i1:i2]), "corrected": " ".join(x for _, x in n[j1:j2])}
            for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"]


def cmd_sp2(a) -> int:
    import paper_pool as P
    pool = [r for r in load_json(a.pool, "pool")["papers"] if r["versions"] > 1 and CORRECTED.search(r.get("comments") or "")]
    dest, why, kept = Path(a.dest), Counter(), 0
    for r in sorted(pool, key=lambda r: r["id"]):
        d = dest / r["id"].replace("/", "_")
        if (d / "draft.json").exists():
            kept += 1
            continue
        if kept >= a.max:
            break
        shutil.rmtree(d, ignore_errors=True)
        try:
            res = {}
            for v in (1, r["versions"]):
                time.sleep(P.PAUSE_S)
                P.unpack(P.get(f"{P.EPRINT}{r['id']}v{v}"), d / f"v{v}" / "src")
                res[v] = P.inspect(d / f"v{v}" / "src", a.min_words, a.max_words)
                write_json(d / f"v{v}" / "meta.json", {**r, "version": f"v{v}", **res[v]})
            first, last = (d / f"v{v}" / "src" / res[v].get("main", "") for v in (1, r["versions"]))
            bad = next((x["why"] for x in res.values() if not x["ok"]), "")
            hunks = [] if bad else changed_passages(M.read(first), M.read(last))
            bad = bad or ("" if hunks else "no change in the main file")
        except (InputError, OSError, EOFError, ValueError) as e:
            bad = f"fetch or unpack: {type(e).__name__}"
        if bad:
            why[re.sub(r"\d+", "N", bad)] += 1
            shutil.rmtree(d, ignore_errors=True)
            continue
        write_json(d / "draft.json", {"paper": r["id"], "comment": r["comments"], "main": res[1]["main"], "versions": r["versions"], "passages": hunks})
        kept += 1
    return emit({"status": "ok", "named_a_correction": len(pool), "kept": kept, "refused": dict(why)}, OK)


# ---------------------------------------------------------------- audit sheets

def sheet(path: Path, title: str, parts: list, question: str, answers: str) -> None:
    out = [title, "=" * len(title)]
    for head, body in parts:
        out += ["", head, textwrap.fill(" ".join(str(body).split()), 110, initial_indent="    ", subsequent_indent="    ")]
    path.write_text("\n".join([*out, "", question, f"Write one of: {answers}", "ANSWER: ", ""]), encoding="utf-8")


def cmd_sheets(a) -> int:
    ev, cfg, items = Path(a.author), config(a.config), []
    muts = [(p.parent.name, d) for p in sorted((ev / "private").glob("*/defects.json")) if p.parent.name != "calibration" for d in load_json(p, "defects")["defects"]]
    rng = random.Random(f"{a.seed}:audit")
    mcc = [m for m in muts if m[1].get("mc") == "MC-C"]
    rng.shuffle(mcc)
    first, seen = [], set()  # one of each type before a second of any
    for m in mcc:
        if m[1]["class"] not in seen:
            seen.add(m[1]["class"])
            first.append(m)
    mcc = (first + [m for m in mcc if m not in first])[:cfg["audit_mcc"]]
    for case, d in [m for m in muts if m[1].get("mc") == "MC-J"] + mcc:
        items.append(("mutation", {"case": case, "defect": d["id"], "class": d["class"], "mc": d["mc"]},
                      f"{case}: {d['class']} ({d['mc']})", [("Original", d["original"]), ("As the reviewer will see it", d["mutated"]), ("What makes it a defect", d["nature"]),
                                                            *((f"Other place: {c['file']} line {c['line']}", c["text"]) for c in d["evidence"][:3]),
                                                            ("Files", f"{ev / 'public' / case}")],
                      J.CHECK.get(d["class"], "Is the changed text a real mistake that the paper itself shows?"), "yes / no"))
    for f in sorted(Path(a.sp2).glob("*/draft.json")) if a.sp2 else []:
        d = load_json(f, "SP2 draft")
        names = [h for h in d["passages"] if len(h["first"]) < 900][:12]
        items.append(("sp2", {"paper": f.parent.name, "lines": [h["line"] for h in names]}, f"Correction by the authors: {d['paper']}",
                      [("Their comment on the new version", d["comment"]), *((f"[{k}] line {h['line']} FIRST VERSION: {h['first'][:350]}", f"CORRECTED: {h['corrected'][:350]}") for k, h in enumerate(names, 1))],
                      "Which passages show an error that a reader of the first version could see from its text, tables or figures, and that makes a number, an equation, a name or a claim wrong? (A spelling slip, or a bracket that misleads nobody, is none.)", "the numbers, such as 2 or 1,4 / none"))
    f = ev / "private" / "control-audit.json"
    for c in load_json(f, "control audit")["major"][:cfg["audit_controls"]] if f.exists() else []:
        items.append(("control", {"case": c["case"], "candidate": c["id"]}, f"{c['case']}: possible error in an unmodified paper",
                      [("Claim of the checker", c["claim"]), (f"Place: {c['file']} line {c['line']}", c["quote"]), ("Why", c["why"]), ("Files", f"{ev / 'public' / c['case']}")],
                      "Is this a real and major error of the paper? (The paper stays in the test either way.)", "yes / no"))
    out = ev / "private" / "audit"
    out.mkdir(parents=True)
    for k, (kind, ref, title, parts, q, ans) in enumerate(items, 1):
        sheet(out / f"{k:02d}-{kind}.txt", title, parts, q, ans)
    write_json(out / "index.json", [{"sheet": f"{k:02d}-{i[0]}.txt", "kind": i[0], **i[1]} for k, i in enumerate(items, 1)])
    return emit({"status": "ok", "sheets": dict(Counter(i[0] for i in items))}, OK)


def cmd_collect(a) -> int:
    out, res, n = Path(a.author) / "private" / "audit", [], Counter()
    for i in load_json(out / "index.json", "audit index"):
        m = re.search(r"^ANSWER:[ \t]*(.*)$", (out / i["sheet"]).read_text(encoding="utf-8"), re.M)
        v = m.group(1).strip().lower() if m else ""
        if i["kind"] == "sp2":
            pick = [int(x) for x in re.findall(r"\d+", v)]
            i["keep"] = bool(pick) and all(0 < x <= len(i["lines"]) for x in pick)
            i["gold_lines"] = [i["lines"][x - 1] for x in pick] if i["keep"] else []
            i["answered"] = i["keep"] or v == "none"
        else:
            i["answered"], i["keep"] = v in ("yes", "no", "y", "n"), v in ("yes", "y")
        n["kept" if i["keep"] else "rejected" if i["answered"] else "unanswered"] += 1
        res.append(i)
    no = Counter(i["class"] for i in res if i["kind"] == "mutation" and i["mc"] == "MC-C" and i["answered"] and not i["keep"])
    doc = {"items": res, "counts": dict(n), "types_dropped": sorted(no) if sum(no.values()) >= 2 else []}  # OQ-14
    write_json(out / "answers.json", doc)
    code = INCOMPLETE if n["unanswered"] else OK
    return emit({"status": "ok" if code == OK else "incomplete", "counts": dict(n), "types_dropped": doc["types_dropped"]}, code)


def cmd_apply_audit(a) -> int:
    ans = load_json(Path(a.author) / "private" / "audit" / "answers.json", "audit answers")
    plans = [load_json(p, "build plan") for p in a.build.split(",")]
    gone, cut = [], 0
    bad = {(i["case"], i["defect"]) for i in ans["items"] if i["kind"] == "mutation" and not i["keep"]}
    out, spare = [], []
    for e, first in [(e, True) for p in plans for e in p["instances"]] + [(e, False) for p in plans for e in p.get("reserve", []) if e["kind"] == "defect"]:
        if e["kind"] == "defect":
            ds = load_json(Path(a.author) / "private" / e["id"] / "defects.json", "defects")["defects"]
            places = sorted(e["pick"], key=lambda x: (x["file"], x["start"]))
            good = [d for d in ds if (e["id"], d["id"]) not in bad and d["class"] not in ans["types_dropped"]]
            keep = [places[k] for d in good for k in d["picks"]]
            cut += first * (len(ds) - len(good))
            if not keep:
                gone += [e["id"]] * first
                continue
            e = {**e, "pick": keep, "pair": e["pair"] and len(keep) == len(e["pick"]), "n_defects": len(good)}
        (out if first else spare).append(e)
    n, cfg = Counter(), config(a.config) if a.config else CONFIG
    for e in spare:
        mc = [x for x in out if x["kind"] == "defect"]
        if len(mc) < cfg["min_mc_instances"] or sum(x["n_defects"] for x in mc) < cfg["min_mc_defects"]:
            out.append(e)
            n["defect from the reserve"] += 1
    if a.sp2:
        yes = [i for i in ans["items"] if i["kind"] == "sp2" and i["keep"]]
        random.Random(f"{a.seed}:sp2").shuffle(yes)
        for k, i in enumerate(yes):  # a paper gives its first version as a defect instance or its last one as a control
            kind = "natural" if k < cfg["sp2_defect"] else "control" if k < cfg["sp2_defect"] + cfg["sp2_control"] else None
            if kind:
                d = load_json(Path(a.sp2) / i["paper"] / "draft.json", "SP2 draft")
                out.append({"id": "r" + secrets.token_hex(4), "kind": kind, "paper": "v1" if kind == "natural" else f"v{d['versions']}", "root": str((Path(a.sp2) / i["paper"]).resolve()), "sp2": True,
                            **({"gold": [h for h in d["passages"] if h["line"] in i["gold_lines"]], "comment": d["comment"]} if kind == "natural" else {})})
                n[kind] += 1
    for e in [e for p in plans for e in p.get("reserve", []) if e["kind"] == "control"]:
        if sum(x["kind"] == "control" for x in out) < cfg["min_control"]:
            out.append(e)
            n["control from the reserve"] += 1
    mc = [e for e in out if e["kind"] == "defect"]
    got = {"min_control": sum(e["kind"] == "control" for e in out), "min_mc_instances": len(mc), "min_mc_defects": sum(e["n_defects"] for e in mc)}
    low = {k: f"{v} of {cfg[k]}" for k, v in got.items() if v < cfg[k]}
    write_json(a.out, {"seed": plans[0]["seed"], "instances": out})
    return emit({"status": "incomplete" if low else "ok", "below_the_minimum": low, "instances": dict(Counter(e["kind"] for e in out)), "sp2": dict(n), "mutations_removed": cut, "instances_removed": len(gone)}, INCOMPLETE if low else OK)


def cmd_bases(a) -> int:
    n = 0
    for p in sorted(Path(a.bases).glob("z*/manuscript.md")):
        d, t = Path(a.out) / p.parent.name, p.read_text(encoding="utf-8")
        (d / "src").mkdir(parents=True)
        shutil.copyfile(p, d / "src" / "manuscript.md")
        write_json(d / "meta.json", {"id": p.parent.name, "version": "base", "license": "written for this evaluation", "primary": "zh", "main": "manuscript.md",
                                     "words": len(re.findall(r"[\u4e00-\u9fff]", t))})
        n += 1
    return emit({"status": "ok", "bases": n}, OK if n else FAIL)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    need = {"propose": ("papers", "config", "out"), "vet": ("proposals", "papers", "runs", "model"), "merge-vet": ("proposals", "papers", "runs", "out"),
            "draw": ("vetted", "papers", "config", "out"), "sp2": ("pool", "dest"), "sheets": ("author", "config"), "collect": ("author",), "apply-audit": ("author", "build", "out"),
            "bases": ("bases", "out")}
    p = {}
    for c, names in need.items():
        p[c] = sub.add_parser(c)
        for n in names:
            p[c].add_argument(f"--{n}", required=True)
        if c in ("propose", "draw", "sheets"):
            p[c].add_argument("--seed", required=True)
    p["propose"].add_argument("--literature", type=int, default=0)
    p["vet"].add_argument("--part", type=lambda v: tuple(int(x) for x in v.split("/")), default=(1, 1), metavar="K/N", help="only the K-th of N shares of the papers")
    p["vet"].add_argument("--max-turns", type=int, default=100)
    p["vet"].add_argument("--budget-usd", type=float, default=3.0)
    p["vet"].set_defaults(codex=False)
    add_common(p["vet"])
    p["sp2"].add_argument("--max", type=int, default=12)
    p["sp2"].add_argument("--min-words", type=int, default=2000)
    p["sp2"].add_argument("--max-words", type=int, default=6000)
    p["sheets"].add_argument("--sp2")
    p["draw"].add_argument("--sp2")
    for n in ("--sp2", "--config", "--seed"):
        p["apply-audit"].add_argument(n)
    a = ap.parse_args(argv)
    return {"propose": cmd_propose, "vet": cmd_vet, "merge-vet": cmd_merge_vet, "draw": cmd_draw, "sp2": cmd_sp2, "sheets": cmd_sheets, "collect": cmd_collect,
            "apply-audit": cmd_apply_audit, "bases": cmd_bases}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""One row per committed review finding (D1): record, obligation, card row and the graders' decided verdict.

  corpus.py --outputs OUT --private PRIV --out CORPUS.jsonl [--grades DIR] [--calibration-min 0.85]
  corpus.py --outputs A=OUT_A --outputs B=OUT_B --seed S [--plan A=PLAN_A --plan B=PLAN_B] --trials-out TRIALS.jsonl ...

With arms, the trials of an instance get one seeded random numbering over both arms; the rows carry only that number, so
no grader input tells the arm. TRIALS.jsonl (read by score.py alone) holds the arm and the facts of every planned trial.

A row: {"trial", "instance", "kind", "finding", "obligation", "card_row", "answer", "severity", "file", "lines", "claim",
"evidence", "verdict", "how", "defect", "cls", "material_flag", "adoption"}. cls is finding, query or observation. Queries
and observations are lines of an answer's reasoning that start with [query: material], [query: minor] or [observation];
adoption is verified, unverified or not-adopted, from the finding state in the report and the verification records. A
trial without any item gives one row with finding null. verdict is the majority rule of adjudicate.py over the calibrated graders
(null without --grades). The last line printed gives per trial counts: findings, answers by verdict, images shown by
the Read tool (to the coordinator and its subagents) and whether a packet names an image path.
Exit codes: 0 ok; 2 bad input; 3 a finding has no decided verdict (with --grades).
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adjudicate as A  # noqa: E402
from e0 import panel  # noqa: E402
from e0.common import INCOMPLETE, OK, InputError, emit, main_guard  # noqa: E402


# as report_layers.py reads them: at the start of a line, after a bullet, a number or an emphasis mark
ITEM = re.compile(r"^[ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?[*_`]*\[(?:(query)(?::[ \t]*(material|minor))?|(observation))\][*_`:]*[ \t]*(?=.*\w)(\S.*)$", re.M | re.I)
MARK = re.compile(r"\[(?:query(?::[ \t]*(?:material|minor))?|observation)\]", re.I)
AFTER_SENTENCE = re.compile(r"(?<=[.;:?!)。；：？！）])[ \t]*(?=[*_`]*" + MARK.pattern + ")", re.I)
# the card row that covers a defect class (triage of planted defects); a class without a row here is reported without one
ROWS = {"number-changed": "ms-claim", "qualifier-removed": "ms-claim", "overstated-agreement": "ms-claim", "check-overclaimed": "ms-claim", "figure-only": "ms-claim",
        "cl-changed": "ms-stat", "local-as-global": "ms-stat", "sidedness": "ms-stat", "uncertainty-type": "ms-syst", "systematic-removed": "ms-syst",
        "correction-undescribed": "ms-syst", "assumption-deleted": "ms-model", "prior-convention": "ms-prior", "citation-swapped": "citation"}


def marked(reasoning: str) -> tuple[list, int]:
    """The marked items of one reasoning text, a marker after a sentence end starting a new line, and how many markers stand elsewhere."""
    text = AFTER_SENTENCE.sub("\n", reasoning)
    found = list(ITEM.finditer(text))
    return found, len(MARK.findall(text)) - sum(len(MARK.findall(m[0])) for m in found)


def card_row(obligation: str) -> str:
    """ms-<row> of the manuscript card, 'citation' for a cited key, else the obligation id's prefix."""
    if obligation.startswith("cit"):
        return "citation"
    m = re.match(r"ms-(syst|stat|blind|model|conv|prior|claim|open)(?![a-z])", obligation)
    return m.group(0) if m else obligation.split("-")[0]


def objects(folder: Path) -> list:
    doc = json.loads((folder / "store-export.json").read_text(encoding="utf-8"))
    return [o for c in doc["commits"] for o in c["objects"]]


def images_opened(folder: Path) -> list:
    """Names of the files the Read tool showed as images, to the coordinator or a subagent. Counted by the result, not
    by the file name: reviewers also open store blobs, which carry a digest and no extension."""
    out, asked = set(), {}
    for line in (folder / "stream.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except (ValueError, AttributeError):
            continue
        for c in content if isinstance(content, list) else []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use" and c.get("name") == "Read":
                asked[c.get("id")] = Path(str((c.get("input") or {}).get("file_path", ""))).name
            elif c.get("type") == "tool_result" and c.get("tool_use_id") in asked and isinstance(c.get("content"), list) and \
                    any(isinstance(x, dict) and x.get("type") == "image" for x in c["content"]):
                out.add(asked[c["tool_use_id"]])
    return sorted(out)


def adoption(folder: Path, objs: list) -> dict:
    """{finding id: verified | unverified | not-adopted}: the state the report prints, and who confirmed it."""
    text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in (folder / "out" / "review-report.json", folder / "out" / "review-report.md") if p.is_file())
    state = dict(re.findall(r"- finding ([\w.-]+): (candidate|supported|disputed|refuted|retired-for-current)", text))
    confirmed = {j.get("finding_id") for o in objs if o.get("type") == "verification" for j in o.get("judgments") or []
                 if j.get("kind") == "finding_assessment" and j.get("verdict") == "supported"}
    refuted = {j.get("finding_id") for o in objs if o.get("type") == "verification" for j in o.get("judgments") or []
               if j.get("kind") == "finding_assessment" and j.get("verdict") == "refuted"}
    # disputed without a verifier (two reviewers disagree) is still presented as an open finding
    return {f: "not-adopted" if s == "refuted" or (s == "disputed" and f in refuted) else "verified" if s == "supported" and f in confirmed else "unverified" for f, s in state.items()}


def triage(folder: Path) -> dict:
    """{card row: applies | not-applicable | covered-elsewhere} from the delivered triage.json ({} without one)."""
    try:
        return {r["row"]: r["decision"] for r in json.loads((folder / "out" / "triage.json").read_text(encoding="utf-8"))["rows"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def kernel_tier(folder: Path) -> str | None:
    """The achieved tier in the text of the `report` command, which both prompts keep byte for byte; the Markdown says it in free words."""
    try:
        m = re.search(r"achieved (R[0-3])", json.loads((folder / "out" / "review-report.json").read_text(encoding="utf-8"))["text"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return m and m[1]


def trial_rows(folder: Path, instance: str, trial: int, kind: str) -> tuple[list, dict]:
    rows, answers, missing, objs, outside, loose = [], Counter(), [], objects(folder), 0, 0
    adopted = adoption(folder, objs)
    for o in objs:
        verdicts = {}
        outside += len(o.get("suggested_obligations") or [])
        for a in o.get("answers") or []:
            answers[a["verdict"]] += 1
            if a["verdict"] == "undetermined":
                missing += a.get("missing_inputs") or []
            for f in a.get("finding_ids") or []:
                verdicts[f] = a["verdict"]
            found, n = marked(a.get("reasoning") or "")
            loose += n
            for k, m in enumerate(found, 1):
                ob = a.get("obligation_id") or ""
                rows.append({"trial": trial, "instance": instance, "kind": kind, "finding": f"{a.get('id')}-i{k}", "obligation": ob, "card_row": card_row(ob), "answer": a["verdict"],
                             "severity": None, "file": None, "lines": None, "element": None, "claim": m[4].strip(), "evidence": None, "verdict": None, "how": None, "defect": None,
                             "cls": (m[1] or m[3]).lower(), "material_flag": (m[2] or "material").lower() if m[1] else None, "adoption": "unverified"})
        for f in o.get("findings") or []:
            loc = f.get("locator") or {}
            rows.append({"trial": trial, "instance": instance, "kind": kind, "finding": f["id"], "obligation": f["obligation_id"],
                         "card_row": card_row(f["obligation_id"]), "answer": verdicts.get(f["id"]), "severity": f.get("severity"),
                         "file": loc.get("material_id"), "lines": loc.get("lines"), "element": f.get("element"), "claim": f.get("claim"),
                         "evidence": f.get("evidence_text"), "verdict": None, "how": None, "defect": None,
                         "cls": "finding", "material_flag": None, "adoption": adopted.get(f["id"], "unverified")})
    packets = sorted((folder / "out" / "packets").glob("*.json"))
    return rows, {"instance": instance, "kind": kind, "findings": sum(r["cls"] == "finding" for r in rows), "queries": sum(r["cls"] == "query" for r in rows),
                  "observations": sum(r["cls"] == "observation" for r in rows), "answers": dict(answers), "outside_plan": outside, "marks_not_placed": loose, "missing_inputs": sorted(set(missing)),
                  "images_opened": images_opened(folder), "packets": len(packets),
                  "packets_with_image_path": sum(bool(re.search(r'"/[^"]*\.png"', p.read_text(encoding="utf-8"))) for p in packets)}


def by_arm(values: list | None, what: str) -> dict:
    """{arm: path} of repeated [ARM=]PATH options; one value without an arm is arm A."""
    out = {}
    for v in values or []:
        arm, _, path = v.rpartition("=")
        if (arm or "A") in out:
            raise InputError(f"{what}: arm {arm or 'A'} is given twice")
        out[arm or "A"] = path
    return out


def score_row(arm: str, case: str, label: int, folder: Path | None, facts: dict | None, priv: Path, discarded: int) -> dict:
    """The row score.py wants for one planned trial."""
    kind, _ = A.instance_kind(priv, case)
    b = json.loads((priv / case / "build.json").read_text(encoding="utf-8")) if (priv / case / "build.json").is_file() else {}
    row = {"arm": arm, "instance": case, "trial": label, "kind": kind, "status": "ok" if facts else "failed", "source": b.get("source"),
           "language": "zh" if b.get("source") == "SP3" else "en", "length": "over 4000 words" if (b.get("words") or 0) > 4000 else "up to 4000 words", "interruptions": discarded}
    if kind == "defect":
        ds = json.loads((priv / case / "defects.json").read_text(encoding="utf-8"))["defects"]
        row |= {"defects": {d["id"]: d.get("class", "unknown") for d in ds}, "defect_rows": {d["id"]: ROWS[d["class"]] for d in ds if d.get("class") in ROWS}}
    if folder is None:
        return row
    rec = json.loads((folder / "record.json").read_text(encoding="utf-8"))
    f, uses = rec.get("facts") or {}, (rec.get("facts") or {}).get("tool_uses") or {}
    row |= {"cost_usd": f.get("cost_usd"), "dispatches": len(f["agent_calls"]) if "agent_calls" in f else uses.get("Agent", 0) + uses.get("Task", 0), "figures": len(rec.get("figures_in_case") or [])}
    e = rec.get("egress") or {}
    row["isolated"] = e.get("mode") == "api-only" and set(e.get("allowed") or {}) <= set(e.get("allowed_hosts") or []) and not rec.get("token_leak")
    if facts:
        m = kernel_tier(folder)
        row |= {"tier": m, "triage": triage(folder), "images_shown": len(facts["images_opened"]), "undetermined_named": facts.get("undetermined_named"),
                "graders_not_calibrated": facts.get("graders_not_calibrated"), "outside_plan": facts["outside_plan"], "marks_not_placed": facts["marks_not_placed"]}
    return row


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("--private", "--out"):
        ap.add_argument(n, required=True)
    ap.add_argument("--outputs", action="append", required=True, metavar="[ARM=]DIR")
    ap.add_argument("--plan", action="append", metavar="[ARM=]FILE")
    ap.add_argument("--seed")
    ap.add_argument("--trials-out")
    ap.add_argument("--grades")
    ap.add_argument("--calibration-min", type=float, default=0.85)
    ap.add_argument("--open-against", metavar="ARM", help="an item without a verdict after every grader counts against this arm")
    a = ap.parse_args(argv)
    priv = Path(a.private)
    folders, dropped, plans = {}, {}, by_arm(a.plan, "--plan")
    arms = by_arm(a.outputs, "--outputs")
    if set(plans) - set(arms) or (len(arms) > 1 and not (a.seed and a.trials_out)):
        raise InputError("two arms need --seed and --trials-out; a plan needs the outputs of its arm")
    for arm, d in sorted(arms.items()):
        r, lost = A.trial_runs(Path(d))
        want = {(c, t) for c, t in A.planned(plans[arm])} if arm in plans else set(r) | set(lost)
        if set(r) - want:
            raise InputError(f"arm {arm}: outputs outside the plan")
        folders |= {(c, arm, t): r.get((c, t)) for c, t in want}
        dropped |= {(c, arm, t): lost[c, t] for c, t in want}
    keys = defaultdict(list)
    for k in sorted(folders):
        keys[k[0]].append(k)
    label = {}
    for case, ks in keys.items():
        if len(arms) > 1:
            random.Random(f"{a.seed}:{case}:trials").shuffle(ks)
            label |= {k: i for i, k in enumerate(ks, 1)}
        else:
            label |= {k: k[2] for k in ks}
    runs = {(k[0], label[k]): f for k, f in folders.items() if f is not None}
    facts_of = {}
    if not runs:
        raise InputError("no counted trial under --outputs")
    expected = panel.load_key(priv / "calibration-key" / "expected.json") if a.grades else None
    rows, trials, undecided, against = [], [], 0, Counter()
    arm_at = {(k[0], n): k[1] for k, n in label.items()}
    for (case, t), folder in sorted(runs.items()):
        kind, defects = A.instance_kind(priv, case)
        if not A.success(folder):
            trials.append({"instance": case, "kind": kind, "failed": True})
            continue
        rs, facts = trial_rows(folder, case, t, kind)
        if a.grades:
            ok, cal = panel.calibrated_slots(Path(a.grades) / case, expected, a.calibration_min)
            facts["graders_not_calibrated"] = [s for s in panel.SLOTS if s not in ok and (s in cal or f"{s}r" in cal)]
            if a.open_against:  # a grader that failed twice keeps its votes, and the result says that it is not calibrated
                ok |= {s: f"{s}r" if f"{s}r" in cal else s for s in facts["graders_not_calibrated"]}
            adj = {s: x for s, f in ok.items() if (x := A.read_adj(Path(a.grades) / case / f)) is not None}
            dec = (A.decided(adj, defects, False, per_item=True)[0] if len(adj) >= 2 else {}).get(f"trial{t}") or {}
            for r in rs:
                f = (dec.get("findings") or {}).get(r["finding"]) or {}
                r.update(verdict=f.get("verdict"), how=f.get("how"), defect=f.get("defect"), also=f.get("also") or [])
                if r["verdict"] is None and a.open_against:  # empty in that arm, a real problem in the other one
                    bad, finding = arm_at[case, t] == a.open_against, r["cls"] == "finding"
                    r.update(verdict=("rejected" if finding else "false-premise") if bad else "valid-unplanted" if finding else "valid", how="open", defect=None,
                             cause="r", changes="nothing" if bad else "claim")
                    against[arm_at[case, t]] += 1
                undecided += r["verdict"] is None
            facts["detected"] = {d: (dec.get("defects") or {}).get(d, {}).get("detected") for d in defects}
            facts["undetermined_named"] = dec.get("undetermined_named")
        rs = rs or [{"trial": t, "instance": case, "kind": kind, "finding": None, "cls": None, "verdict": None}]
        for r in rs[:1]:  # the trial's undetermined answers, once: grade_items.py asks whether they name the absent input
            r["missing_inputs"] = facts["missing_inputs"]
        rows += rs
        trials.append(facts)
        facts_of[case, t] = facts
    Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    if a.trials_out:
        Path(a.trials_out).write_text("".join(json.dumps(score_row(k[1], k[0], label[k], f, facts_of.get((k[0], label[k])), priv, dropped[k])) + "\n" for k, f in sorted(folders.items())), encoding="utf-8")
    code = INCOMPLETE if undecided else OK
    return emit({"status": "ok" if code == OK else "incomplete", "rows": sum(r["finding"] is not None for r in rows), "undecided": undecided, "open_items_decided_by_the_rule": dict(against), "trials": trials}, code)


if __name__ == "__main__":
    sys.exit(main())

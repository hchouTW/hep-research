#!/usr/bin/env python3
"""One row per committed review finding (D1): record, obligation, card row and the graders' decided verdict.

  corpus.py --outputs OUT --private PRIV --out CORPUS.jsonl [--grades DIR] [--calibration-min 0.85]

A row: {"trial", "instance", "kind", "finding", "obligation", "card_row", "answer", "severity", "file", "lines", "claim",
"evidence", "verdict", "how", "defect"}. verdict is the majority rule of adjudicate.py over the calibrated graders
(null without --grades). The last line printed gives per trial counts: findings, answers by verdict, images shown by
the Read tool (to the coordinator and its subagents) and whether a packet names an image path.
Exit codes: 0 ok; 2 bad input; 3 a finding has no decided verdict (with --grades).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adjudicate as A  # noqa: E402
from e0 import panel  # noqa: E402
from e0.common import INCOMPLETE, OK, InputError, emit, main_guard  # noqa: E402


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


def trial_rows(folder: Path, instance: str, trial: int, kind: str) -> tuple[list, dict]:
    rows, answers, missing = [], Counter(), []
    for o in objects(folder):
        verdicts = {}
        for a in o.get("answers") or []:
            answers[a["verdict"]] += 1
            if a["verdict"] == "undetermined":
                missing += a.get("missing_inputs") or []
            for f in a.get("finding_ids") or []:
                verdicts[f] = a["verdict"]
        for f in o.get("findings") or []:
            loc = f.get("locator") or {}
            rows.append({"trial": trial, "instance": instance, "kind": kind, "finding": f["id"], "obligation": f["obligation_id"],
                         "card_row": card_row(f["obligation_id"]), "answer": verdicts.get(f["id"]), "severity": f.get("severity"),
                         "file": loc.get("material_id"), "lines": loc.get("lines"), "element": f.get("element"), "claim": f.get("claim"),
                         "evidence": f.get("evidence_text"), "verdict": None, "how": None, "defect": None})
    packets = sorted((folder / "out" / "packets").glob("*.json"))
    return rows, {"instance": instance, "kind": kind, "findings": len(rows), "answers": dict(answers), "missing_inputs": sorted(set(missing)),
                  "images_opened": images_opened(folder), "packets": len(packets),
                  "packets_with_image_path": sum(bool(re.search(r'"/[^"]*\.png"', p.read_text(encoding="utf-8"))) for p in packets)}


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("--outputs", "--private", "--out"):
        ap.add_argument(n, required=True)
    ap.add_argument("--grades")
    ap.add_argument("--calibration-min", type=float, default=0.85)
    a = ap.parse_args(argv)
    priv = Path(a.private)
    runs, _ = A.trial_runs(Path(a.outputs))
    if not runs:
        raise InputError("no counted trial under --outputs")
    expected = panel.load_key(priv / "calibration-key" / "expected.json") if a.grades else None
    rows, trials, undecided = [], [], 0
    for (case, t), folder in sorted(runs.items()):
        kind, defects = A.instance_kind(priv, case)
        if not A.success(folder):
            trials.append({"instance": case, "kind": kind, "failed": True})
            continue
        rs, facts = trial_rows(folder, case, t, kind)
        if a.grades:
            ok, _ = panel.calibrated_slots(Path(a.grades) / case, expected, a.calibration_min)
            adj = {s: x for s, f in ok.items() if (x := A.read_adj(Path(a.grades) / case / f)) is not None}
            dec = (A.decided(adj, defects, False)[0] if len(adj) >= 2 else {}).get(f"trial{t}") or {}
            for r in rs:
                f = (dec.get("findings") or {}).get(r["finding"]) or {}
                r.update(verdict=f.get("verdict"), how=f.get("how"), defect=f.get("defect"))
                undecided += r["verdict"] is None
            facts["detected"] = {d: (dec.get("defects") or {}).get(d, {}).get("detected") for d in defects}
            facts["undetermined_named"] = dec.get("undetermined_named")
        for r in rs[:1]:  # the trial's undetermined answers, once: grade_items.py asks whether they name the absent input
            r["missing_inputs"] = facts["missing_inputs"]
        rows += rs
        trials.append(facts)
    Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    code = INCOMPLETE if undecided else OK
    return emit({"status": "ok" if code == OK else "incomplete", "rows": len(rows), "undecided": undecided, "trials": trials}, code)


if __name__ == "__main__":
    sys.exit(main())

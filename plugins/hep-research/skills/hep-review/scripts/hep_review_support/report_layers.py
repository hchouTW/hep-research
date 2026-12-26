"""The human-readable layers of a review report: findings, queries and observations by weight, what a verifier refuted,
the inputs a reviewer missed, points raised outside the plan, and the triage of the card rows
(references/workflow-and-tiers.md, "The report's layers").

It only arranges what the records and the projection say. Layer 1 is never changed here, and nothing is left out: a
finding or a positive answer that a verifier refuted is listed with the reason, and a marked item that cannot be placed
is counted.
"""
from __future__ import annotations

import re

# A marked line: at the start of a line, after a bullet, a number or an emphasis mark; never across a line end.
ITEM = re.compile(r"^[ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?[*_`]*\[(?:(query)(?::[ \t]*(material|minor))?|(observation))\][*_`:]*"
                  r"[ \t]*(?=.*\w)(\S.*)$", re.M | re.I)
MARK = re.compile(r"\[(?:query(?::[ \t]*(?:material|minor))?|observation)\]", re.I)
AFTER_SENTENCE = re.compile(r"(?<=[.;:?!)。；：？！）])[ \t]*(?=[*_`]*" + MARK.pattern + ")", re.I)
DECISIONS = {"applies": "applied", "not-applicable": "not applicable", "covered-elsewhere": "covered elsewhere"}
TITLES = {"verified": "Major findings, verified", "unverified": "Major findings, not verified",
          "query: material": "Material queries", "minor": "Minor findings", "query: minor": "Minor queries",
          "observation": "Observations", "not adopted": "Not adopted after verification",
          "refuted answer": "Checks without a finding that a verifier refuted", "missing": "Missing inputs",
          "outside": "Raised outside the plan", "ignored": "Rulings that did not count"}


def check_triage(triage) -> list[dict]:
    """The rows of a triage log, or ValueError: every row once, a known decision, a reason."""
    rows = triage.get("rows") if isinstance(triage, dict) else None
    if not isinstance(rows, list):
        raise ValueError("triage: expected {\"rows\": [...]}")
    seen: set[str] = set()
    for r in rows:
        if not isinstance(r, dict) or not all(isinstance(r.get(k), str) and r[k].strip()
                                              for k in ("row", "decision", "reason")):
            raise ValueError(f"triage: a row needs row, decision and reason as text: {r!r}")
        if r["decision"] not in DECISIONS:
            raise ValueError(f"triage: {r['row']}: decision must be one of {sorted(DECISIONS)}")
        if r["row"] in seen:
            raise ValueError(f"triage: {r['row']} is listed twice")
        seen.add(r["row"])
    return rows


def _lines_of(reasoning: str) -> str:
    """The text with a new line before every marker that follows the end of a sentence."""
    return AFTER_SENTENCE.sub("\n", reasoning)


def items_in(reasoning: str) -> list[tuple[str, str]]:
    """(class, text) of the marked lines: "query: material" (also without a weight), "query: minor" or "observation"."""
    return [(f"query: {(m[2] or 'material').lower()}" if m[1] else "observation", m[4].strip())
            for m in ITEM.finditer(_lines_of(reasoning))]


def _one_line(text) -> str:
    """Free text cannot start a line of the report."""
    return " ".join(str(text).split())


def _place(f: dict) -> str:
    loc = f.get("locator") or {}
    return " ".join(str(x) for x in (loc.get("material_id"), loc.get("lines") or loc.get("json_pointer")) if x)


def _rulings(objs: list[dict], records: list[dict], lost: set) -> dict[str, list[dict]]:
    """The verifiers' rulings that count: not quarantined, and not by an author of the obligation's material."""
    owner = {x["id"]: x["obligation_id"] for r in records for x in r["findings"] + r["answers"]}
    targets = {o["id"]: o.get("targets", []) for p in objs if p["record_kind"] == "plan" for o in p["obligations"]}
    authors = {m["material_id"]: m.get("authors", []) for x in objs if x["record_kind"] == "manifest" for m in x["materials"]}
    out: dict[str, list[dict]] = {}
    for r in records:
        for j in r["judgments"] if r["type"] == "verification" and r["id"] not in lost else []:
            item = j.get("finding_id") or j.get("answer_id")
            if j["id"] not in lost and item in owner and \
                    not any(r["actor"] in authors.get(t, []) for t in targets.get(owner[item], [])):
                out.setdefault(item, []).append(j)
    return out


def lines(bundle: dict, layer1: dict, triage=None) -> list[str]:
    if layer1.get("input_error"):  # no plan or no trustworthy scope: nothing was reviewed, so there is nothing to list
        return []
    objs = [o for c in bundle["commits"] for o in c["objects"]]
    records = [o for o in objs if o["record_kind"] == "record"]
    lost = {x.get("item_id") or x["record_id"] for x in layer1["quarantined"]}
    findings = {f["id"]: f for r in records for f in r["findings"]}
    rulings = _rulings(objs, records, lost)
    groups: dict[str, list[str]] = {k: [] for k in TITLES}
    for row in layer1["findings"]:
        f, said = findings[row["id"]], rulings.get(row["id"], [])
        text = f"{row['id']} [{row['obligation_id']}] {_place(f)}: {f['claim']} (element: {f['element']}; " \
               f"state: {row['state']}{', stale' if row['stale'] else ''})"
        refuted = any(j["verdict"] == "refuted" for j in said)
        if row["state"] == "refuted" or (row["state"] == "disputed" and refuted):
            groups["not adopted"].append("; ".join([text] + [f"{j['verdict']}: {j['reason']}" for j in said]))
            continue
        text = "; ".join([text] + [j["reason"] for j in said if j["reason"].startswith("Correction:")])
        if f.get("severity") == "minor":
            groups["minor"].append(text)
        else:  # a finding without a severity is shown with the major ones, never hidden among the minor
            confirmed = any(j["verdict"] == "supported" for j in said) and row["state"] == "supported"
            groups["verified" if confirmed else "unverified"].append(text)
    unplaced, open_but_supported = [], []
    for r in records:
        note = " (record quarantined)" if r["id"] in lost else ""
        for a in r["answers"]:
            tag = f"[{a['obligation_id']}]"
            items = items_in(a["reasoning"])
            for kind, text in items:
                groups[kind].append(f"{tag} {text}{note}")
            text = _lines_of(a["reasoning"])
            if len(MARK.findall(text)) > sum(len(MARK.findall(m[0])) for m in ITEM.finditer(text)):
                unplaced.append(a["obligation_id"])
            if a["verdict"] == "supported" and any(k == "query: material" for k, _ in items):
                open_but_supported.append(a["obligation_id"])
            groups["missing"] += [f"{tag} {x}{note}" for x in a["missing_inputs"]]
            groups["refuted answer"] += [f"{a['id']} {tag} answered {a['verdict']}; refuted: {j['reason']}"
                                         for j in rulings.get(a["id"], []) if j["verdict"] == "refuted"]
        groups["outside"] += [f"{x}{note}" for x in r.get("suggested_obligations", [])]
        if r["type"] == "verification":
            groups["ignored"] += [f"{r['id']}: {x}" for x in r["limitations"]]
    out = []
    for key, title in TITLES.items():
        if groups[key] or key != "ignored":
            out += [f"{title}: {len(groups[key])}"] + [f"- {_one_line(x)}" for x in groups[key]]
    if unplaced:
        out.append("Marked text inside a sentence, not listed above; read the reasoning of: " + ", ".join(sorted(set(unplaced))))
    if open_but_supported:
        out.append("Answered supported although a material query is open: " + ", ".join(sorted(set(open_but_supported))))
    if triage is None:
        return out + ["Card rows: no triage was recorded"]
    rows = check_triage(triage)
    count = {d: sum(r["decision"] == d for r in rows) for d in DECISIONS}
    out.append("Card rows: " + ", ".join(f"{count[d]} {word}" for d, word in DECISIONS.items()))
    out.append("- applied: " + (", ".join(_one_line(r["row"]) for r in rows if r["decision"] == "applies") or "none"))
    return out + [f"- {_one_line(r['row'])}: {DECISIONS[r['decision']]} ({_one_line(r['reason'])})" for r in rows
                  if r["decision"] != "applies"]

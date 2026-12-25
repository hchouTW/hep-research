"""The human-readable layers of a review report: findings, queries and observations by weight, findings not adopted
after verification, and the triage of the card rows (references/workflow-and-tiers.md, "The report's layers").

It only arranges what the records and the projection say. Layer 1 is never changed here, and nothing is left out:
a finding the verifier refuted is listed with the reason.
"""
from __future__ import annotations

import re

ITEM = re.compile(r"^\s*\[(?:(query):\s*(material|minor)|(observation))\]\s*(\S.*)$", re.M)
DECISIONS = {"applies": "applied", "not-applicable": "not applicable", "covered-elsewhere": "covered elsewhere"}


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


def items_in(reasoning: str) -> list[tuple[str, str]]:
    """(class, text) of the marked lines: "query: material", "query: minor" or "observation"."""
    return [(f"query: {m[2]}" if m[1] else "observation", m[4].strip()) for m in ITEM.finditer(reasoning)]


def _place(f: dict) -> str:
    loc = f.get("locator") or {}
    return " ".join(str(x) for x in (loc.get("material_id"), loc.get("lines") or loc.get("json_pointer")) if x)


def lines(bundle: dict, layer1: dict, triage=None) -> list[str]:
    if layer1.get("input_error"):  # no plan or no trustworthy scope: nothing was reviewed, so there is nothing to list
        return []
    records = [o for c in bundle["commits"] for o in c["objects"] if o["record_kind"] == "record"]
    findings = {f["id"]: f for r in records for f in r["findings"]}
    rulings: dict[str, list[dict]] = {}
    for r in records:
        for j in r["judgments"]:
            if j["kind"] == "finding_assessment" and r["type"] == "verification":
                rulings.setdefault(j["finding_id"], []).append(j)
    groups: dict[str, list[str]] = {k: [] for k in ("verified", "unverified", "query: material", "minor",
                                                   "query: minor", "observation", "not adopted")}
    for row in layer1["findings"]:
        f, said = findings[row["id"]], rulings.get(row["id"], [])
        text = f"{row['id']} [{row['obligation_id']}] {_place(f)}: {f['claim']} (element: {f['element']}; " \
               f"state: {row['state']}{', stale' if row['stale'] else ''})"
        if row["state"] in ("refuted", "disputed"):
            groups["not adopted"].append("; ".join([text] + [f"{j['verdict']}: {j['reason']}" for j in said]))
            continue
        text = "; ".join([text] + [j["reason"] for j in said if j["reason"].startswith("Correction:")])
        if f.get("severity") == "minor":
            groups["minor"].append(text)
        else:  # a finding without a severity is shown with the major ones, never hidden among the minor
            confirmed = any(j["verdict"] == "supported" for j in said) and row["state"] != "candidate"
            groups["verified" if confirmed else "unverified"].append(text)
    for r in records:
        for a in r["answers"]:
            for kind, text in items_in(a["reasoning"]):
                groups[kind].append(f"[{a['obligation_id']}] {text}")
    titles = {"verified": "Major findings, verified", "unverified": "Major findings, not verified",
              "query: material": "Material queries", "minor": "Minor findings", "query: minor": "Minor queries",
              "observation": "Observations", "not adopted": "Not adopted after verification"}
    out = []
    for key, title in titles.items():
        out += [f"{title}: {len(groups[key])}"] + [f"- {x}" for x in groups[key]]
    if triage is None:
        return out + ["Card rows: no triage was recorded"]
    rows = check_triage(triage)
    count = {d: sum(r["decision"] == d for r in rows) for d in DECISIONS}
    out.append("Card rows: " + ", ".join(f"{count[d]} {word}" for d, word in DECISIONS.items()))
    return out + [f"- {r['row']}: {DECISIONS[r['decision']]} ({r['reason']})" for r in rows
                  if r["decision"] != "applies"]

"""Paper plan file (assets/paper/paper-plan.schema.json) and its checks, for check_paper_plan.py.

validate_plan(plan): the shape, first; an invalid plan is refused before any mode runs. The plan refers to results,
citations and claims by id only and holds no number of a result (only layout parameters: the length budget and the
sections' budget shares).
plan_structure(plan, ms, data): sections present and in order, each section's length against its budget share (counting
convention in manuscript_text.COUNTING_CONVENTION), floats placed where the plan says.
content_coverage(...): per blueprint item, the artifacts, communication claims and fields that satisfy it by declared
kind or field (assets/paper-blueprints.json satisfied_by); the items with none and the owner skill to ask; the items
whose only evidence has a status the intended stage does not allow (assets/paper/stage-rules.json, encoded from
references/collaboration-results-lifecycle.md). Matching reads declared kinds and fields, never text.
argument_map(plan, record_claim_ids): the two structural checks of references/paper-argument-design.md ("Checking the
map") on the claims and assumptions parts: every abstract and conclusion claim (else every claim nothing else rests on,
else every claim) reaches evidence leaves (artifacts or citations) with no cycle, and a cycle outside that set is
reported too; each carries the qualifier ids, assumptions and non-observed statuses of the claims it rests
on, or a removed_qualifiers entry; with a communication record, every claim_id exists there.

Findings are advisory and labelled; nothing here judges whether a section, an artifact or a claim is adequate."""
from __future__ import annotations

import json
from pathlib import Path

from communication_lib import blueprints as B
from communication_lib import manuscript_text as T

ASSETS = Path(__file__).resolve().parents[2] / "assets"
SCHEMA = ASSETS / "paper" / "paper-plan.schema.json"
STAGE_RULES = ASSETS / "paper" / "stage-rules.json"
DEFAULT_TOLERANCE = 0.25
MODES = ("plan-structure", "content-coverage", "argument")


def _schema_validate(value, schema_path: Path) -> list:
    from contracts.schema import validate  # the plugin's JSON Schema subset validator
    return [f.as_dict() for f in validate(value, str(schema_path.resolve())).errors]


def validate_plan(plan) -> list:
    """Schema errors plus the checks the schema subset cannot state (unique ids, non-empty support entries)."""
    errors = _schema_validate(plan, SCHEMA)
    for e in errors:
        if e["code"] == "schema.not":
            e["message"] = ("free text carries a decimal number, a percentage, an uncertainty, an exponent form, "
                            "name = number or an integer with a unit (heuristic pattern; a title may name a run condition "
                            "such as 13 TeV): the plan holds no numbers of results; refer to the artifact by id")
    if errors or not isinstance(plan, dict):
        return errors
    for part in ("sections", "claims", "assumptions"):
        ids = [x.get("id") for x in plan.get(part, [])]
        for dup in sorted({i for i in ids if ids.count(i) > 1}):
            errors.append({"severity": "error", "path": f"$.{part}", "code": "plan.duplicate_id", "message": f"id {dup!r} repeats"})
    ids = [x.get("id") for x in plan.get("content", {}).get("items", [])]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        errors.append({"severity": "error", "path": "$.content.items", "code": "plan.duplicate_id", "message": f"id {dup!r} repeats"})
    labels = [f.get("label") for s in plan.get("sections", []) for f in s.get("floats", [])]
    for dup in sorted({lab for lab in labels if labels.count(lab) > 1}):
        errors.append({"severity": "error", "path": "$.sections[].floats", "code": "plan.duplicate_id",
                       "message": f"float label {dup!r} is planned more than once"})
    for i, c in enumerate(plan.get("claims", [])):
        for j, s in enumerate(c.get("support", [])):
            if not s:
                errors.append({"severity": "error", "path": f"$.claims[{i}].support[{j}]", "code": "plan.empty_support",
                               "message": "a support entry names an artifact_id, citation_key or claim"})
    return errors


def parts_present(plan: dict) -> list:
    return [p for p in ("content", "sections", "claims", "assumptions", "open_markers") if plan.get(p)]


def _f(code: str, location: str, message: str, action: str, label: str = "declared-fields") -> dict:
    return {"code": code, "severity": "advisory", "location": location, "message": message, "suggested_action": action,
            "label": label}


# ------------------------------------------------------------------ plan-structure


def _match(section: dict, headings: list) -> dict | None:
    names = {T.normalize_title(section["title"])} | {T.normalize_title(a) for a in section.get("aliases", [])}
    for h in headings:
        if section.get("kind") == "abstract" and h.get("abstract"):
            return h
        if T.normalize_title(h["title"]) in names:
            return h
    return None


def plan_structure(plan: dict, ms: T.Manuscript) -> dict:
    sections = plan["sections"]
    findings, rows = [], []
    matched = []
    for i, s in enumerate(sections):
        h = _match(s, ms.headings)
        rows.append({"id": s["id"], "title": s["title"], "status": s["status"], "found": ms.loc(h["start"]) if h else None})
        if h is None:
            findings.append(_f("plan.section_missing", "-", f"planned section {s['id']} ({s['title']}) not found in the "
                               "manuscript", "add it, or record the change in the plan (title or aliases)"))
        else:
            matched.append((i, s, h))
    last = None
    for i, s, h in matched:
        if last is not None and h["start"] < last[2]["start"]:
            findings.append(_f("plan.section_order", ms.loc(h["start"]), f"section {s['id']} appears before {last[1]['id']}, "
                               "which the plan puts first", "reorder the sections or the plan"))
        last = (i, s, h)
    levels = {h["level"] for _, _, h in matched if not h.get("abstract")}
    used = {id(h) for _, _, h in matched}
    for h in ms.headings:
        if h["level"] in levels and id(h) not in used and not h.get("abstract"):
            findings.append(_f("plan.section_unplanned", ms.loc(h["start"]), f"section '{h['title']}' is not in the plan",
                               "add it to the plan or merge it"))
    lengths = _lengths(plan, ms, matched, findings)
    floats = _floats(plan, ms, matched, findings)
    return {"sections": rows, "lengths": lengths, "floats": floats, "findings": findings,
            "coverage": "incomplete" if ms.unresolved else "complete", "unresolved_includes": ms.unresolved,
            "note": "sections are matched by title or alias (case, numbering and spacing ignored); lengths are counted, "
                    "not judged; float positions are source positions (LaTeX may move a float when typesetting)"}


def _lengths(plan: dict, ms: T.Manuscript, matched: list, findings: list) -> dict:
    budget = plan.get("length_budget", {})
    tol = budget.get("tolerance", DEFAULT_TOLERANCE)
    counted = [(s, T.count_units(ms, h["content_start"], h["end"])) for _, s, h in matched]
    total = sum(n for _, n in counted)
    shares = [(s, n) for s, n in counted if "budget_share" in s]
    planned_sum = sum(s["budget_share"] for s, _ in shares)
    budgeted_total = sum(n for _, n in shares)  # same denominator as the planned shares: the budgeted sections found
    rows = []
    for s, n in counted:
        row = {"id": s["id"], "units": n, "share": round(n / total, 3) if total else None}
        if "budget_share" in s and planned_sum > 0 and budgeted_total:
            planned = s["budget_share"] / planned_sum
            row["planned_share"] = round(planned, 3)
            actual = n / budgeted_total
            row["budgeted_share"] = round(actual, 3)
            if planned > 0 and abs(actual / planned - 1) > tol:
                findings.append(_f("plan.section_length", s["id"], f"section {s['id']} has {actual:.0%} of the counted "
                                   f"length of the budgeted sections; the plan gives it {planned:.0%} (tolerance {tol:.0%})",
                                   "cut or expand whole paragraphs against the brief, or revise the budget", "counted"))
            elif planned == 0 and n:
                findings.append(_f("plan.section_length", s["id"], f"section {s['id']} has text but a budget share of zero",
                                   "revise the budget or move the text", "counted"))
        rows.append(row)
    out = {"convention": T.COUNTING_CONVENTION, "plan_convention": budget.get("convention"), "tolerance": tol,
           "sections": rows, "counted_total": total, "budgeted_total": budgeted_total,
           "note": "share: of all planned sections found; planned_share and budgeted_share (compared): of the planned "
                   "sections found that have a budget_share, budget shares renormalised over them"}
    if budget.get("total"):
        whole = T.count_units(ms, ms.body[0], ms.body[1])
        out["document_units"] = whole
        if budget.get("unit", "words") in ("words", "units"):
            if whole > budget["total"]:
                findings.append(_f("plan.length_over_budget", "-", f"the document counts {whole} units against a budget "
                                   f"of {budget['total']} {budget.get('unit', 'words')}", "cut whole paragraphs that serve no "
                                   "brief element first; never shrink type or margins", "counted"))
        else:
            out["budget_compared"] = False
            out["budget_note"] = "a characters budget is not compared: this count is in units (see convention)"
    return out


def _floats(plan: dict, ms: T.Manuscript, matched: list, findings: list) -> list:
    where = {}
    for f in ms.floats:
        for lab in f["labels"]:
            where.setdefault(lab, f)
    rows = []
    span_of = {s["id"]: (h["start"], h["end"] if not h.get("abstract") else h["end"]) for _, s, h in matched}
    for s in plan["sections"]:
        for fl in s.get("floats", []):
            placement = fl.get("placement", "main")
            f = where.get(fl["label"])
            row = {"label": fl["label"], "planned_section": s["id"], "placement": placement,
                   "found": ms.loc(f["start"]) if f else None, "found_section": None}
            if f is not None:
                inside = [sid for sid, (a, z) in span_of.items() if a <= f["start"] < z]
                row["found_section"] = inside[-1] if inside else None
            rows.append(row)
            if placement == "supplement":
                if f is not None:
                    findings.append(_f("plan.float_placement", row["found"], f"{fl['label']} is planned for the supplement "
                                       "but is in the manuscript", "move it to the supplement or revise the plan"))
                continue
            if f is None:
                findings.append(_f("plan.float_missing", "-", f"planned float {fl['label']} (section {s['id']}) not found",
                                   "add it or revise the plan"))
            elif row["found_section"] != s["id"]:
                findings.append(_f("plan.float_placement", row["found"], f"{fl['label']} is planned in section {s['id']} but "
                                   f"is in {row['found_section'] or 'no planned section'}", "move it or revise the plan"))
    return rows


# ------------------------------------------------------------------ content-coverage


def _field(doc, dotted: str):
    cur = doc
    for k in dotted.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def _present(value) -> bool:
    if value is None:
        return False
    if isinstance(value, (list, dict, str)) and not value:
        return False
    return True


def _labels(status) -> tuple:
    """A status as declared (a label or a list of labels, contracts/schemas/ext_communication.json) -> (labels, the
    entries that are not labels). Never iterates the characters of a string."""
    if status is None:
        return [], []
    items = [status] if isinstance(status, str) else status if isinstance(status, list) else [status]
    return [x for x in items if isinstance(x, str)], [x for x in items if not isinstance(x, str)]


def _stage_check(statuses, stage_rule: dict | None) -> str:
    if not stage_rule:
        return "not-checked"
    st = set(_labels(statuses)[0])
    if not st:
        return "status-missing"
    if st & set(stage_rule["blocked_statuses"]):
        return "blocked"
    if st & set(stage_rule["caution_statuses"]):
        return "caution"
    return "allowed"


def _ext(doc) -> dict:
    """The extension of an artifact or record, {} when it is absent or not an object (nothing is read from it)."""
    ext = doc.get("extension") if isinstance(doc, dict) else None
    return ext if isinstance(ext, dict) else {}


def _evidence(row: dict, status, rule: dict | None, item_id: str, findings: list) -> dict:
    labels, other = _labels(status)
    row.update({"status": labels, "stage": _stage_check(labels, rule)})
    if row["stage"] == "status-missing":
        findings.append(_f("content.status_missing", item_id, f"{row.get('artifact_id') or row.get('claim_id')} declares "
                           "no status label, so the stage rules cannot show that it may appear; counted like caution",
                           "copy the status labels of its source (contracts/vocab/core.json artifact_statuses)"))
    if other:
        row["status_not_labels"] = other
        findings.append(_f("content.status_not_label", item_id, f"{row.get('artifact_id') or row.get('claim_id')} has "
                           f"status entries that are not labels ({len(other)}); they were not read",
                           "write each status as a label of contracts/vocab/core.json artifact_statuses"))
    return row


def content_coverage(blueprint_type: str, blueprints: dict, artifacts: list, records: list, plan: dict | None,
                     stage: str | None, stage_rules: dict, variant: str | None = None) -> dict:
    """artifacts: [(path, doc)] of envelopes (any artifact_type); records: [(path, doc)] of communication records;
    variant: one of the type's variants (blueprints.resolve applies its omit, replace and add)."""
    rule = stage_rules["stages"].get(stage) if stage else None
    bp = B.resolve(blueprints, blueprint_type, variant)
    claims = [(p, c) for p, r in records for c in record_claims(r)]
    plan_items = (plan or {}).get("content", {}).get("items", [])
    known_ids = {d.get("artifact_id") for _, d in artifacts if isinstance(d.get("artifact_id"), str)}
    rows, findings = [], []
    for item in bp["items"]:
        row = {"id": item["id"], "description": item["description"], "declared": "satisfied_by" in item,
               "owner_skill": item.get("owner_skill"), "artifacts": [], "claims": [], "communication_fields": [],
               "planned": [{"content_item": c["id"], "artifact_id": c.get("artifact_id"), "placement": c.get("placement")}
                           for c in plan_items if c.get("blueprint_item") == item["id"]]}
        if not row["declared"]:
            row["verdict"] = "not-declared"
            rows.append(row)
            continue
        for sat in item["satisfied_by"]:
            if "artifact_type" in sat:
                for p, d in artifacts:
                    if d.get("artifact_type") != sat["artifact_type"]:
                        continue
                    if "extension_field" in sat and not _present(_field(d.get("extension") or {}, sat["extension_field"])):
                        continue
                    via = sat["artifact_type"] + (f" with extension.{sat['extension_field']}" if "extension_field" in sat else "")
                    row["artifacts"].append(_evidence({"artifact_id": d.get("artifact_id"), "path": str(p), "via": via},
                                                      d.get("status"), rule, item["id"], findings))
            elif "claim_type" in sat:
                for p, c in claims:
                    if c.get("claim_type") == sat["claim_type"]:
                        row["claims"].append(_evidence({"claim_id": c.get("id"), "record": str(p),
                                                        "via": f"claim_type {sat['claim_type']}"},
                                                       c.get("status"), rule, item["id"], findings))
            else:
                for p, r in records:
                    v = _field(_ext(r), sat["communication_field"])
                    if isinstance(v, dict) and "state" in v:
                        ok = v.get("state") == "provided"
                    else:
                        ok = _present(v)
                    if ok:
                        row["communication_fields"].append({"field": sat["communication_field"], "record": str(p)})
        evidence = row["artifacts"] + row["claims"]
        if not evidence and not row["communication_fields"]:
            row["verdict"] = "none"
            findings.append(_f("content.item_unsatisfied", item["id"], f"no artifact, claim or record field of a declared "
                               f"kind satisfies '{item['id']}' ({item['description']})",
                               f"ask {item['owner_skill']} (request in unresolved_inputs); never fill it in prose"))
        elif evidence and not row["communication_fields"] and all(e["stage"] == "blocked" for e in evidence):
            row["verdict"] = "stage-blocked"
            labels = sorted({s for e in evidence for s in e["status"]} & set(rule["blocked_statuses"]))
            findings.append(_f("content.item_stage_blocked", item["id"], f"every artifact or claim that satisfies "
                               f"'{item['id']}' carries {', '.join(labels)}, which a {stage} document cannot show",
                               f"wait for the result's approval or validation, or ask {item['owner_skill']}"))
        else:
            row["verdict"] = "satisfied"
            if rule and evidence and all(e["stage"] in ("blocked", "caution", "status-missing") for e in evidence) \
                    and not row["communication_fields"]:
                row["verdict"] = "satisfied-with-caution"
        rows.append(row)
    for c in plan_items:
        loc = f"content.items[{c['id']}]"
        if c.get("artifact_id") and c["artifact_id"] not in known_ids:
            findings.append(_f("content.unknown_artifact", loc, f"content item {c['id']} names artifact {c['artifact_id']}, "
                               "which is not in artifacts_dir", "check the id or produce the artifact"))
        if rule and c.get("stage") and c.get("placement") not in ("omitted", "undecided") \
                and c["stage"] not in rule["allowed_item_stages"]:
            findings.append(_f("content.item_stage_not_allowed", loc, f"content item {c['id']} is at stage {c['stage']}, "
                               f"which a {stage} document cannot show", "place it in a document of an allowed stage or omit it"))
    return {"blueprint": blueprint_type, "variant": variant, "intended_stage": stage, "items": rows, "findings": findings,
            "counts": {"artifacts_read": len(artifacts), "records_read": len(records),
                       "satisfied": sum(r["verdict"].startswith("satisfied") for r in rows),
                       "none": sum(r["verdict"] == "none" for r in rows),
                       "stage_blocked": sum(r["verdict"] == "stage-blocked" for r in rows),
                       "not_declared": sum(r["verdict"] == "not-declared" for r in rows)},
            "stage_rules": {"source": stage_rules.get("source"), "applied": rule is not None},
            "note": "matching is by declared artifact_type, extension field, communication claim_type and record field "
                    "only (assets/paper-blueprints.json satisfied_by); no text is read, and a match says nothing about "
                    "whether the artifact is adequate. not-declared items are text items: check_manuscript.py --blueprint "
                    "looks for them in a draft"}


# ------------------------------------------------------------------ argument


SUMMARY_LOCATIONS = ("abstract", "conclusions")


def _claim_qualifiers(claim: dict, uses: dict) -> set:
    """Qualifier ids a claim declares itself: its qualifiers plus the assumptions whose used_by names it."""
    return set(claim.get("qualifiers", [])) | uses.get(claim["id"], set())


def argument_map(plan: dict, record_claim_ids: set | None) -> dict:
    """Structural checks only (rule 11): reachability from evidence leaves, qualifier and status transport, claim ids
    in the communication record. Nothing here reads text or judges whether a warrant holds."""
    claims = {c["id"]: c for c in plan.get("claims", [])}
    findings = []
    uses: dict = {}
    for a in plan.get("assumptions", []):
        for cid in a.get("used_by", []):
            uses.setdefault(cid, set()).add(a["id"])
            if cid not in claims:
                findings.append(_f("argument.unknown_claim", f"assumptions[{a['id']}]", f"assumption {a['id']} is used by "
                                   f"{cid}, which is not a claim of the map", "fix the id or add the claim"))
    for c in claims.values():
        for s in c.get("support", []):
            if "claim" in s and s["claim"] not in claims:
                findings.append(_f("argument.unknown_claim", f"claims[{c['id']}]", f"claim {c['id']} rests on {s['claim']}, "
                                   "which is not a claim of the map", "fix the id or add the claim"))

    # reachability: a claim is grounded when it has support and every chain from it ends in an artifact or a citation
    state: dict = {}  # id -> "visiting" | "grounded" | "open"
    cycles: list = []

    def visit(cid: str, path: list) -> str:
        if cid not in claims:
            return "open"
        st = state.get(cid)
        if st == "visiting":
            cyc = path[path.index(cid):] + [cid]
            if not any(set(cyc) == set(x) for x in cycles):
                cycles.append(cyc)
            return "open"
        if st is not None:
            return st
        state[cid] = "visiting"
        support = claims[cid].get("support", [])
        result = "grounded" if support else "open"
        for s in support:
            if "claim" in s and visit(s["claim"], path + [cid]) != "grounded":
                result = "open"
        state[cid] = result
        return result

    def below(cid: str) -> list:
        """Claims a claim rests on, directly or through other claims (each once; cycles cut)."""
        seen, stack = [], [cid]
        while stack:
            cur = stack.pop()
            for s in claims.get(cur, {}).get("support", []):
                nxt = s.get("claim")
                if nxt in claims and nxt not in seen and nxt != cid:
                    seen.append(nxt)
                    stack.append(nxt)
        return seen

    summary = [c for c in claims.values() if c.get("location") in SUMMARY_LOCATIONS]
    checked_set = "abstract and conclusion claims"
    if not summary:
        supported = {s["claim"] for c in claims.values() for s in c.get("support", []) if "claim" in s}
        summary = [c for c in claims.values() if c["id"] not in supported]
        checked_set = "top-level claims (no abstract or conclusion claim declared)"
        if not summary:  # every claim rests on another: the map is cycles only
            summary = list(claims.values())
            checked_set = ("every claim (no abstract or conclusion claim declared, and every claim rests on another: "
                           "the map has cycles)")
    rows = []
    for c in summary:
        cid = c["id"]
        grounded = visit(cid, []) == "grounded"
        under = below(cid)
        unsupported = [x for x in [cid] + under if not claims[x].get("support")]
        if not grounded:
            why = []
            if unsupported:
                why.append("no support: " + ", ".join(unsupported))
            unknown = sorted({s["claim"] for x in [cid] + under for s in claims[x].get("support", [])
                              if "claim" in s and s["claim"] not in claims})
            if unknown:
                why.append("unknown claim ids: " + ", ".join(unknown))
            in_cycle = [cyc for cyc in cycles if cid in cyc or set(cyc) & set(under)]
            if in_cycle:
                why.append("cycle: " + "; ".join(" -> ".join(cyc) for cyc in in_cycle))
            findings.append(_f("argument.not_grounded", f"claims[{cid}]", f"{c.get('location', 'top-level')} claim {cid} "
                               "does not reach artifacts or citations on every chain (" + "; ".join(why or ["open chain"]) + ")",
                               "add the missing support by artifact id or citation key, break the cycle, or mark the "
                               "claim [VALUE NEEDED] / [WARRANT NEEDED] and hand it to the owner skill"))
        have_q = _claim_qualifiers(c, uses)
        have_s = set(c.get("status", []))
        removed = {r["qualifier"] for r in c.get("removed_qualifiers", [])}
        need_q, need_s = set(), set()
        for x in under:
            need_q |= _claim_qualifiers(claims[x], uses)
            need_s |= {s for s in claims[x].get("status", []) if s != "observed"}
        missing_q = sorted(need_q - have_q - removed)
        missing_s = sorted(need_s - have_s - removed)
        for q in missing_q:
            findings.append(_f("argument.qualifier_dropped", f"claims[{cid}]", f"{c.get('location', 'top-level')} claim "
                               f"{cid} rests on claims qualified by {q} but does not carry it",
                               "add the qualifier to the claim and its sentence, or record it in removed_qualifiers with "
                               "the reason and say so in the text"))
        for s in missing_s:
            findings.append(_f("argument.status_dropped", f"claims[{cid}]", f"{c.get('location', 'top-level')} claim "
                               f"{cid} rests on claims with status {s} but does not carry it",
                               "carry the status in the claim and its sentence, or record it in removed_qualifiers with "
                               "the reason and say so in the text"))
        rows.append({"id": cid, "location": c.get("location"), "grounded": grounded, "rests_on": under,
                     "qualifiers_required": sorted(need_q), "statuses_required": sorted(need_s),
                     "missing_qualifiers": missing_q, "missing_statuses": missing_s,
                     "removed_qualifiers": sorted(removed)})
    reached = {x for r in rows for x in [r["id"]] + r["rests_on"]}
    for cid in claims:
        visit(cid, [])
    for cyc in cycles:
        if not set(cyc) & reached:
            findings.append(_f("argument.cycle", f"claims[{cyc[0]}]", "claims outside the checked set rest on each other "
                               "in a cycle: " + " -> ".join(cyc), "break the cycle: ground one claim in an artifact id or "
                               "citation key, or remove the circular support"))
    record = {"checked": record_claim_ids is not None}
    if record_claim_ids is not None:
        absent = sorted({c["claim_id"] for c in claims.values() if c.get("claim_id")} - record_claim_ids)
        record["absent"] = absent
        for a in absent:
            findings.append(_f("argument.claim_id_absent", "claims", f"claim_id {a} is not a claim of the communication "
                               "record", "fix the id, or add the claim to the record through its own workflow"))
    else:
        record["reason"] = "no communication record given (--record or the plan's communication_record)"
    return {"checked_claims": rows, "checked_set": checked_set, "cycles": cycles, "record": record, "findings": findings,
            "note": "structural checks of declared fields only: reachability from artifacts and citations, transport of "
                    "qualifier ids and statuses, claim ids in the record. A map checked by the writer who built it is "
                    "shown consistent, not sound; whether a warrant holds is the owner skill's"}


def record_claims(doc) -> list:
    """The claims of a communication record that are objects with a string id; nothing else is read (a claims value
    that is not a list gives none: check_paper_plan.py refuses such a --record before this runs)."""
    claims = _ext(doc).get("claims")
    if not isinstance(claims, list):
        return []
    return [c for c in claims if isinstance(c, dict) and isinstance(c.get("id"), str) and c["id"]]


def record_claim_ids(records: list) -> set:
    return {c["id"] for _, r in records for c in record_claims(r)}


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

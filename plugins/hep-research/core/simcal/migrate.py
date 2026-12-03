"""The simcal id migration (A40-A43; task card docs/dev/simulator-calibration/simcal-tasks/id-migration.md; owner
contracts/migrate_simcal_ids.py).

Files written by hep-research 0.69.0 and earlier carry the old schema ids (OLD_TO_NEW_ID below). Four kinds of them
(contract, plan, data release, result) carry a hash that covers the `schema` field, and other files cite those hashes,
so an id cannot be rewritten in place. A40 chose: attest now, rewrite later.

- `load_set(paths)`: the documents of the given files and folders (folders: every *.json below them, sorted), with the
  documents nested in a fixture (contract, plan, releases) and the version payloads of results (a JSON object with the
  keys of deps.update_digest, matched to its result by version id).
- `verify(docs)`: each document's own hashes recompute (a result's `result_sha256`, and its `version_id` from its payload
  when one is in the set; a release's `release_sha256` when declared; a T2 record's `registration_sha256`); every hash it
  cites is resolved inside the set or listed as open; an old-looking id outside the map is unknown. A ledger with a
  validation read records `validation_opened`, and so do the contracts and results it ties to that opening (A42).
- `attest(report)`: the `simcal-id-attestation/1` of the verified old-id documents: their canonical SHA-256 (what
  hep-research 0.73.x reads under its attested-only rule) and file SHA-256; nothing is rewritten.
- `rewrite(docs, report)`: the verifying core of option (a), unused until the author approves it (A40): refused on any
  refusal of `verify`, on an open citation or on a result without its payload; then bottom-up (releases, plans,
  contracts, payloads, results; citations through the hash map), event records (ledger, decisions, T2) left as written
  and resolved through the record (A43); a rewritten result tied to an opening gains `id-migrated` in `grade.flags`,
  and the record says its lock is attested only by the record (A42); grade and uses are kept (A43). The caller writes
  files only when REWRITE_APPROVED is True.

Standard library only (plus core.canonical, data_release and deps for the hash rules). Since 0.74.0 no reader accepts an
old id (A46, A51): this module holds the only copy of the id table and the attestation hash (A50), so the tool works
unchanged on files of hep-research 0.69.0 and earlier.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import cast

from core.canonical import canonical_sha256, load_json_strict
from core.simcal.data_release import DataError, release_hash
from core.simcal.deps import DependencyError, version_id

TOOL = "contracts/migrate_simcal_ids.py"
TOOL_VERSION = "1.0.0"
MIGRATION_SCHEMA = "simcal-id-migration/1"
REWRITE_APPROVED = False          # A40: the rewrite core ships unused; only the author's approval sets this
MIGRATED_FLAG = "id-migrated"     # A42
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_OLD_LOOKING = re.compile(r"^(calibration-[a-z0-9-]+|g4sim-calib-[a-z0-9-]+)/[0-9]+$")
PAYLOAD_KEYS = ("contract_sha256", "data_sha256", "plan_sha256", "engine_version", "parent_versions", "values")
EVENT_RECORDS = ("simcal-ledger/1", "simcal-decisions/1", "simcal-identity-equivalence/1")
ATTESTATION_SCHEMA = "simcal-id-attestation/1"

# old id -> new id (the 9 simcal schema ids written or read by code, and the g4sim evaluator's state); moved here from
# core/simcal/legacy.py when 0.74.0 removed it (A46, A50), unchanged
OLD_TO_NEW_ID = {
    "calibration-contract/1": "simcal-contract/1",
    "calibration-data-release/1": "simcal-data-release/1",
    "calibration-fixture/1": "simcal-fixture/1",
    "calibration-ledger/1": "simcal-ledger/1",
    "calibration-plan/1": "simcal-plan/1",
    "calibration-result/1": "simcal-result/1",
    "calibration-identity-equivalence/1": "simcal-identity-equivalence/1",
    "calibration-decisions/1": "simcal-decisions/1",
    "calibration-ask-tell/1": "simcal-ask-tell/1",
    "g4sim-calib-eval-state/1": "g4sim-simcal-eval-state/1",
}
NEW_TO_OLD_ID = {new_id: old_id for old_id, new_id in OLD_TO_NEW_ID.items()}


class MigrationError(ValueError):
    """Unusable input (exit 2): unreadable, not JSON, no document."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def doc_sha256(doc) -> str:
    """The canonical SHA-256 of a parsed document (json.dumps with sort_keys, compact separators, ensure_ascii=False,
    UTF-8), as the 0.73.x reader computes it for an attested document."""
    text = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def attestation_body_sha256(att: dict) -> str:
    """The self-hash of an attestation: its canonical SHA-256 without the `attestation_sha256` field."""
    return doc_sha256({k: v for k, v in att.items() if k != "attestation_sha256"})


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan_hash_forms(plan: dict) -> set:
    """The hashes a plan is cited by: canonical/1, and the kappa record's json.dumps (ASCII escapes; validate.py)."""
    return {canonical_sha256(plan),
            hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}


def _is_old(schema) -> bool:
    return isinstance(schema, str) and schema in OLD_TO_NEW_ID


def reads_as(schema) -> str | None:
    """The current id a document is read as (its own id, or the new id of an old one); None when not simcal."""
    if not isinstance(schema, str):
        return None
    if schema in OLD_TO_NEW_ID:
        return OLD_TO_NEW_ID[schema]
    if schema in NEW_TO_OLD_ID:
        return schema
    return None


def _is_payload(doc) -> bool:  # noqa: D401 (a JSON value that is not an object is neutral: never a simcal document)
    return isinstance(doc, dict) and "schema" not in doc and all(k in doc for k in PAYLOAD_KEYS)


def _entry(path: str, pointer: str, doc, fsha: str | None) -> dict:
    schema = doc.get("schema") if isinstance(doc, dict) else None
    return {"path": path, "pointer": pointer, "doc": doc, "schema": schema, "reads_as": reads_as(schema),
            "old": _is_old(schema), "payload": _is_payload(doc),
            "doc_sha256": canonical_sha256(doc), "file_sha256": fsha}


def _nested(path: str, doc: dict) -> list:
    """The documents a fixture nests (io.contract_and_plan: contract, plan; simcal_fixture.json's `release`; and a
    `releases` list or map if present)."""
    out = []
    for key in ("contract", "plan"):
        if isinstance(doc.get(key), dict):
            out.append(_entry(path, f"/{key}", doc[key], None))
    one = doc.get("release")                     # simcal_fixture.json: the design fixture's synthetic release
    if isinstance(one, dict) and reads_as(one.get("schema")) == "simcal-data-release/1":
        out.append(_entry(path, "/release", one, None))
    rel = doc.get("releases")
    items = rel.items() if isinstance(rel, dict) else enumerate(rel) if isinstance(rel, list) else []
    for k, r in items:
        if isinstance(r, dict) and reads_as(r.get("schema")) == "simcal-data-release/1":
            out.append(_entry(path, f"/releases/{k}", r, None))
    return out


def load_set(paths, base: Path | None = None) -> list:
    """Every document of the files and folders `paths` (folders: *.json below them, sorted), paths shown relative to
    `base` when inside it. A JSON value that is not an object (a list of points, say) is neutral: never attested."""
    files: list = []
    for p in map(Path, paths):
        if p.is_dir():
            files += sorted(q for q in p.rglob("*.json") if q.is_file())
        elif p.is_file():
            files.append(p)
        else:
            raise MigrationError("input.missing", f"{p} is neither a file nor a folder")
    if not files:
        raise MigrationError("input.empty", "no file to read")
    docs: list = []
    for f in files:
        shown = str(f)
        if base is not None:
            try:
                shown = str(f.resolve().relative_to(base.resolve()))
            except ValueError:
                shown = str(f)
        try:
            doc = load_json_strict(f.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise MigrationError("input.unreadable", f"{shown}: {exc}") from None
        e = _entry(shown, "", doc, file_sha256(f))
        docs.append(e)
        if e["reads_as"] == "simcal-fixture/1":
            docs += _nested(shown, doc)
    return docs


# ------------------------------------------------------------------ identities and citations
def identities(e: dict) -> set:
    """The hashes by which other documents cite this one."""
    doc, kind = e["doc"], e["reads_as"]
    if kind == "simcal-contract/1":
        return {canonical_sha256(doc)}                       # contract.lock_hash
    if kind == "simcal-plan/1":
        return plan_hash_forms(doc)
    if kind == "simcal-data-release/1":
        try:
            return {release_hash(doc)}
        except DataError:
            return set()
    if kind == "simcal-result/1":
        return {h for h in (doc.get("result_sha256"), doc.get("version_id")) if isinstance(h, str)}
    return set()


def _hashes(value, where: str):
    if isinstance(value, str) and _HEX64.match(value):
        yield where, value
    elif isinstance(value, list):
        for i, v in enumerate(value):
            if isinstance(v, str) and _HEX64.match(v):
                yield f"{where}[{i}]", v


def citations(e: dict) -> list:
    """(field, hash, kind cited) of every hash citation of a document (design study section 1)."""
    doc, kind, out = e["doc"], e["reads_as"], []

    def add(where, value, target):
        out.extend((w, h, target) for w, h in _hashes(value, where))
    if e["payload"]:
        add("contract_sha256", doc.get("contract_sha256"), "simcal-contract/1")
        add("data_sha256", doc.get("data_sha256"), "simcal-data-release/1")
        add("plan_sha256", doc.get("plan_sha256"), "simcal-plan/1")
        add("parent_versions", doc.get("parent_versions"), "simcal-result/1")
    elif kind == "simcal-contract/1":
        releases = doc.get("data") or {}
        add("data.calibration_releases", releases.get("calibration_releases"), "simcal-data-release/1")
        add("data.validation_releases", releases.get("validation_releases"), "simcal-data-release/1")
        add("previous_version_sha256", doc.get("previous_version_sha256"), "simcal-contract/1")
        for i, u in enumerate(doc.get("upstream") or []):
            if isinstance(u, dict):
                add(f"upstream[{i}].result_sha256", u.get("result_sha256"), "simcal-result/1")
    elif kind == "simcal-data-release/1":
        add("lineage.derived_from", (doc.get("lineage") or {}).get("derived_from"), "simcal-data-release/1")
    elif kind == "simcal-result/1":
        add("nuisance_versions", doc.get("nuisance_versions"), "simcal-result/1")
        add("contract_sha256", doc.get("contract_sha256"), "simcal-contract/1")
        add("contract_versions", doc.get("contract_versions"), "simcal-contract/1")
        add("data_sha256", doc.get("data_sha256"), "simcal-data-release/1")
        add("plan_sha256", doc.get("plan_sha256"), "simcal-plan/1")
        for i, u in enumerate(doc.get("upstream") or []):
            if isinstance(u, dict):
                add(f"upstream[{i}].result_sha256", u.get("result_sha256"), "simcal-result/1")
    elif kind == "simcal-ledger/1":
        for i, ev in enumerate(doc.get("events") or []):
            if isinstance(ev, dict):
                add(f"events[{i}].release_sha256", ev.get("release_sha256"), "simcal-data-release/1")
                add(f"events[{i}].channel.contract_sha256", (ev.get("channel") or {}).get("contract_sha256"),
                    "simcal-contract/1")
    elif kind == "simcal-identity-equivalence/1":
        add("registration.result_sha256", (doc.get("registration") or {}).get("result_sha256"), "simcal-result/1")
    return out


def _self_checks(e: dict, payloads: dict) -> tuple:
    """(checks passed, refusals) of a document's own hashes."""
    doc, kind, ok, bad = e["doc"], e["reads_as"], [], []
    where = e["path"] + (e["pointer"] or "")
    if kind == "simcal-result/1":
        declared = doc.get("result_sha256")
        if declared is not None:
            got = canonical_sha256({k: v for k, v in doc.items() if k != "result_sha256"})
            if got == declared:
                ok.append("result_sha256")
            else:
                bad.append({"code": "hash.result_sha256", "path": where,
                            "message": f"result_sha256 {str(declared)[:12]} does not recompute ({got[:12]})"})
        p = payloads.get(doc.get("version_id"))
        if p is not None:
            ok.append("version_id (payload)")
    elif kind == "simcal-data-release/1" and "release_sha256" in doc:
        try:
            release_hash(doc)
            ok.append("release_sha256")
        except DataError as exc:
            bad.append({"code": "hash.release_sha256", "path": where, "message": str(exc)})
    elif kind == "simcal-identity-equivalence/1":
        reg, outc = doc.get("registration"), doc.get("outcome") or {}
        if isinstance(reg, dict) and "registration_sha256" in outc:
            if outc["registration_sha256"] == canonical_sha256(reg):
                ok.append("registration_sha256")
            else:
                bad.append({"code": "hash.registration_sha256", "path": where,
                            "message": "the outcome's registration_sha256 does not recompute"})
    return ok, bad


def verify(docs: list) -> dict:
    """The verification report: per document its checks, citations (resolved or open) and refusals; unknown ids."""
    refusals, unknown, files, open_cit = [], [], [], []
    payloads = {}
    for e in docs:
        if e["payload"]:
            try:
                payloads[version_id(e["doc"])] = e
            except (DependencyError, KeyError, TypeError) as exc:
                refusals.append({"code": "hash.payload", "path": e["path"], "message": f"version payload: {exc}"})
    index: dict = {}
    for e in docs:
        for h in identities(e):
            index.setdefault(h, []).append(e)
    opened_contracts = set()
    for e in docs:
        if e["reads_as"] == "simcal-ledger/1":
            reads = [ev for ev in e["doc"].get("events") or [] if isinstance(ev, dict) and ev.get("kind") == "validation"]
            e["validation_opened"] = bool(reads)
            for ev in reads:
                opened_contracts.add((ev.get("channel") or {}).get("contract_sha256"))
    for e in docs:
        s = e["schema"]
        where = e["path"] + (e["pointer"] or "")
        if isinstance(s, str) and _OLD_LOOKING.match(s) and s not in OLD_TO_NEW_ID:
            unknown.append({"code": "id.unknown", "path": where,
                            "message": f"{s} looks like an old simcal id but is not one of {sorted(OLD_TO_NEW_ID)}"})
            continue
        if e["reads_as"] is None and not e["payload"]:
            continue                                         # not a simcal document: neutral, never attested
        ok, bad = _self_checks(e, payloads)
        refusals += bad
        cites = []
        for field, h, target in citations(e):
            hit = [t for t in index.get(h, []) if t["reads_as"] == target or (t["payload"] and target == "")]
            row = {"field": field, "sha256": h, "cites": target,
                   "resolved_to": (hit[0]["path"] + (hit[0]["pointer"] or "")) if hit else None}
            cites.append(row)
            if not hit:
                open_cit.append({"path": where, **row})
        if e["reads_as"] in ("simcal-contract/1",) and canonical_sha256(e["doc"]) in opened_contracts:
            e["validation_opened"] = True
        if e["reads_as"] == "simcal-result/1" and (
                (set(e["doc"].get("contract_versions") or []) | {e["doc"].get("contract_sha256")}) & opened_contracts):
            e["validation_opened"] = True
        e["checks"], e["citations"] = ok, cites
        files.append({"path": e["path"], "pointer": e["pointer"], "schema": s, "reads_as": e["reads_as"] or "payload",
                      "old_id": e["old"], "doc_sha256": e["doc_sha256"], "file_sha256": e["file_sha256"],
                      "checks": ok, "citations": cites, "validation_opened": bool(e.get("validation_opened")),
                      "refusals": bad})
    status = "rejected" if unknown else "refused" if refusals else "ok"
    return {"status": status, "files": files, "open_citations": open_cit, "refusals": unknown + refusals,
            "payloads": {v: p["path"] for v, p in payloads.items()}}


# ------------------------------------------------------------------ attestation (A40, option (c))
def attest(report: dict) -> dict:
    """The `simcal-id-attestation/1` of every verified old-id document of a report whose status is ok. Deterministic:
    no time, documents sorted by path and pointer."""
    if report["status"] != "ok":
        raise ValueError("only a verified set is attested")
    docs = sorted(({"path": f["path"], "pointer": f["pointer"], "schema": f["schema"], "reads_as": f["reads_as"],
                    "doc_sha256": f["doc_sha256"], **({"file_sha256": f["file_sha256"]} if f["file_sha256"] else {}),
                    "checks": f["checks"], "validation_opened": f["validation_opened"]}
                   for f in report["files"] if f["old_id"]), key=lambda d: (d["path"], d["pointer"]))
    att = {"schema": ATTESTATION_SCHEMA, "tool": TOOL, "tool_version": TOOL_VERSION,
           "id_map": dict(sorted(OLD_TO_NEW_ID.items())), "documents": docs,
           "open_citations": report["open_citations"],
           "note": "the documents are read as written: no id or hash is rewritten (A40); from 0.73.0 an old id is read "
                   "only for a document listed here (legacy.ATTESTED_ONLY)"}
    att["attestation_sha256"] = attestation_body_sha256(att)
    return att


# ------------------------------------------------------------------ the verifying rewrite core (A40, option (a))
def _renamed(value):
    """The value with every old schema id replaced by its new id, recursively (only `schema` fields)."""
    if isinstance(value, dict):
        out = {k: _renamed(v) for k, v in value.items()}
        if _is_old(out.get("schema")):
            out["schema"] = OLD_TO_NEW_ID[out["schema"]]
        return out
    if isinstance(value, list):
        return [_renamed(v) for v in value]
    return value


def _remap(value, hmap: dict):
    if isinstance(value, str):
        return hmap.get(value, value)
    if isinstance(value, list):
        return [hmap.get(v, v) if isinstance(v, str) else v for v in value]
    return value


def _remap_fields(doc: dict, kind: str, payload: bool, hmap: dict) -> dict:
    d = copy.deepcopy(doc)
    if payload:
        for k in ("contract_sha256", "data_sha256", "plan_sha256", "parent_versions"):
            if k in d:
                d[k] = _remap(d[k], hmap)
    elif kind == "simcal-contract/1":
        releases = d.get("data")
        if isinstance(releases, dict):
            for k in ("calibration_releases", "validation_releases"):
                if k in releases:
                    releases[k] = _remap(releases[k], hmap)
        if "previous_version_sha256" in d:
            d["previous_version_sha256"] = _remap(d["previous_version_sha256"], hmap)
        for u in d.get("upstream") or []:
            if isinstance(u, dict) and "result_sha256" in u:
                u["result_sha256"] = _remap(u["result_sha256"], hmap)
    elif kind == "simcal-data-release/1":
        lin = d.get("lineage")
        if isinstance(lin, dict) and "derived_from" in lin:
            lin["derived_from"] = _remap(lin["derived_from"], hmap)
    elif kind == "simcal-result/1":
        for k in ("contract_sha256", "contract_versions", "data_sha256", "plan_sha256", "nuisance_versions"):
            if k in d:
                d[k] = _remap(d[k], hmap)
        for u in d.get("upstream") or []:
            if isinstance(u, dict) and "result_sha256" in u:
                u["result_sha256"] = _remap(u["result_sha256"], hmap)
    return d


def rewrite(docs: list, report: dict) -> dict:
    """The rewritten documents and the `simcal-id-migration/1` record of a verified, closed set. Refusals (status
    refused, nothing rewritten): any refusal of verify, an open citation, a result to rewrite without its payload, a
    citation cycle. Top-level documents only (a fixture is rewritten as a whole, its nested documents with it)."""
    refusals = list(report["refusals"])
    refusals += [{"code": "closure.open", "path": c["path"], "message": f"{c['field']} cites {c['sha256'][:12]}, "
                  "which is not in the set: a rewrite needs every cited document"} for c in report["open_citations"]]
    top = [e for e in docs if not e["pointer"] and (e["reads_as"] or e["payload"])]
    nested_of: dict = {}
    for e in docs:
        if e["pointer"]:
            nested_of.setdefault(e["path"], []).append(e)

    def cites(e):           # a fixture cites what its nested contract, plan and release cite (review V10)
        return citations(e) + [c for n in nested_of.get(e["path"], []) if not e["pointer"] for c in citations(n)]
    payload_of = {}
    for e in top:
        if e["payload"]:
            try:
                payload_of[version_id(e["doc"])] = e
            except (DependencyError, KeyError, TypeError):
                pass
    # which documents change: old ids, and (transitively) everything citing a changing hash
    # a hash -> the document carrying it: a top-level carrier before a nested copy (a fixture nesting a plan, release or
    # contract identical to a top-level one), so that the order does not depend on file names (review V14)
    by_hash: dict = {}
    for e in sorted(docs, key=lambda x: bool(x["pointer"])):
        for h in identities(e):
            by_hash.setdefault(h, e)
    changing = {id(e) for e in top if e["old"] or (e["reads_as"] == "simcal-fixture/1" and _has_old(e["doc"]))}
    grew = True
    while grew:
        grew = False
        for e in top:
            if id(e) in changing or e["reads_as"] in EVENT_RECORDS:
                continue
            if any(id(by_hash.get(h)) in changing or id(_top_of(by_hash.get(h), top)) in changing
                   for _, h, _ in cites(e) if h in by_hash):
                changing.add(id(e))
                grew = True
    opened_paths = {f["path"] for f in report["files"] if f["pointer"] == "" and f["validation_opened"]}
    for e in top:
        doc = e["doc"]
        if e["reads_as"] == "simcal-result/1" and id(e) in changing and e["path"] not in opened_paths \
                and _reports_opening(doc):
            refusals.append({"code": "rewrite.opening_unproven", "path": e["path"],
                             "message": "the result shows a validation (a kappa, a validated grade or a V state passed "
                                        "or failed), but no ledger in the "
                                        "set records the opening through its contract: A42's id-migrated flag cannot "
                                        "be decided, so the result is not rewritten"})
        if e["reads_as"] == "simcal-result/1" and id(e) in changing and e["doc"].get("version_id") not in payload_of:
            refusals.append({"code": "rewrite.payload_missing", "path": e["path"],
                             "message": "a result's version_id is recomputed from its version payload, which is not "
                                        "in the set (deps.version_id)"})
    if refusals:
        return {"status": "refused", "refusals": refusals}
    plan_alias: dict = {}            # each plan hash form -> both forms of that plan (canonical/1, kappa ASCII)
    for e in docs:
        if e["reads_as"] == "simcal-plan/1":
            for f in sorted_forms(e["doc"]):
                plan_alias[f] = sorted_forms(e["doc"])
    order = {"simcal-data-release/1": 0, "simcal-plan/1": 0, "simcal-fixture/1": 1, "simcal-contract/1": 1}
    hmap: dict = {}
    new_docs: dict = {}
    pending = [e for e in top if id(e) in changing and e["reads_as"] not in EVENT_RECORDS]
    pending.sort(key=lambda e: (order.get(e["reads_as"], 2), e["path"]))
    done: set = set()
    for _ in range(len(pending) + 1):
        progressed = False
        for e in pending:
            if id(e) in done:
                continue
            # a citation whose new hash is already known (any carrier of it rewritten) no longer waits (review V14)
            deps_ = [by_hash[h] for _, h, _ in cites(e) if h in by_hash and h not in hmap]
            if any(id(_top_of(d, top)) in changing and id(_top_of(d, top)) not in done and _top_of(d, top) is not e
                   for d in deps_):
                continue
            if e["reads_as"] == "simcal-result/1":
                p = payload_of[e["doc"]["version_id"]]
                if id(p) in changing and id(p) not in done:
                    continue
            try:
                _rewrite_one(e, hmap, new_docs, payload_of, report, plan_alias)
            except MigrationError as exc:
                return {"status": "refused", "refusals": [{"code": exc.code, "path": e["path"], "message": str(exc)}]}
            done.add(id(e))
            progressed = True
        if len(done) == len(pending):
            break
        if not progressed:
            return {"status": "refused", "refusals": [{"code": "rewrite.cycle", "path": e["path"],
                                                       "message": "the citations form a cycle"} for e in pending
                                                      if id(e) not in done]}
    events = sorted(e["path"] for e in top if e["reads_as"] in EVENT_RECORDS)
    record = {"schema": MIGRATION_SCHEMA, "tool": TOOL, "tool_version": TOOL_VERSION,
              "id_map": dict(sorted(OLD_TO_NEW_ID.items())),
              "files": [{"path": p, **v["row"]} for p, v in sorted(new_docs.items())],
              "hash_map": dict(sorted(hmap.items())),
              "event_records_as_written": events,
              "note": "event records (ledger, decisions, T2) and exported g4sim records keep the old hashes and resolve "
                      "through hash_map (A43); a result tied to an opening gains id-migrated, its lock attested only by "
                      "this record (A42); grades and uses are kept (A43)"}
    record["record_sha256"] = canonical_sha256(record)
    return {"status": "ok", "documents": {p: v["doc"] for p, v in new_docs.items()}, "record": record,
            "hash_map": record["hash_map"], "refusals": []}


OPENED_V_STATES = ("passed", "failed")       # V states that follow a validation statistic, so an opening (section 9)


def _reports_opening(result: dict) -> bool:
    """Evidence in a result that its validation data were opened (review V11): a kappa (written before any validation
    statistic), an own or effective grade validated-in-scope, or a V state passed or failed. "not-applicable" and the
    other V states do not count."""
    grade = cast(dict, result.get("grade") if isinstance(result.get("grade"), dict) else {})
    v = (result.get("validation") or {}).get("V") if isinstance(result.get("validation"), dict) else None
    return isinstance(result.get("kappa"), str) or "validated-in-scope" in (grade.get("own_grade"),
                                                                             grade.get("effective_grade")) \
        or v in OPENED_V_STATES


def _has_old(doc) -> bool:
    found: list = []
    _walk_old(doc, found)
    return bool(found)


def _walk_old(v, out):
    if isinstance(v, dict):
        if _is_old(v.get("schema")):
            out.append(v["schema"])
        for x in v.values():
            _walk_old(x, out)
    elif isinstance(v, list):
        for x in v:
            _walk_old(x, out)


def _top_of(e, top):
    if e is None or not e["pointer"]:
        return e
    return next((t for t in top if t["path"] == e["path"]), e)


def _rewrite_one(e: dict, hmap: dict, new_docs: dict, payload_of: dict, report: dict, plan_alias: dict) -> None:
    kind, old_doc = e["reads_as"], e["doc"]
    opened = any(f["path"] == e["path"] and f["pointer"] == "" and f["validation_opened"] for f in report["files"])
    row = {"schema_old": e["schema"], "schema_new": OLD_TO_NEW_ID.get(e["schema"], e["schema"]),
           "file_sha256_old": e["file_sha256"], "doc_sha256_old": e["doc_sha256"]}
    if e["payload"]:
        rewritten = _remap_fields(old_doc, "", True, hmap)
        hmap[version_id(old_doc)] = version_id(rewritten)
    elif kind == "simcal-fixture/1":
        rewritten = _renamed(old_doc)
        if isinstance(old_doc.get("release"), dict):         # nested release first: the nested contract cites it
            rel = _renamed(_remap_fields(old_doc["release"], "simcal-data-release/1", False, hmap))
            if "release_sha256" in rel:
                rel["release_sha256"] = release_hash({k: v for k, v in rel.items() if k != "release_sha256"})
            hmap[release_hash(old_doc["release"])] = release_hash(rel)
            rewritten["release"] = rel
        if isinstance(old_doc.get("plan"), dict):
            for a, b in zip(sorted_forms(old_doc["plan"]), sorted_forms(rewritten["plan"])):
                hmap[a] = b
        if isinstance(old_doc.get("contract"), dict):
            rewritten["contract"] = _renamed(_remap_fields(old_doc["contract"], "simcal-contract/1", False, hmap))
            hmap[canonical_sha256(old_doc["contract"])] = canonical_sha256(rewritten["contract"])
    else:
        rewritten = _renamed(_remap_fields(old_doc, kind, False, hmap))
        if kind == "simcal-data-release/1":
            if "release_sha256" in rewritten:
                rewritten["release_sha256"] = release_hash({k: v for k, v in rewritten.items() if k != "release_sha256"})
            hmap[release_hash(old_doc)] = release_hash(rewritten)
        elif kind == "simcal-contract/1":
            hmap[canonical_sha256(old_doc)] = canonical_sha256(rewritten)
        elif kind == "simcal-plan/1":
            for a, b in zip(sorted_forms(old_doc), sorted_forms(rewritten)):
                hmap[a] = b
        elif kind == "simcal-result/1":
            payload = payload_of[old_doc["version_id"]]
            pnew = _remap_fields(payload["doc"], "", True, hmap)
            if opened:
                grade = rewritten.get("grade")
                if isinstance(grade, dict) and MIGRATED_FLAG not in (grade.get("flags") or []):
                    grade["flags"] = list(grade.get("flags") or []) + [MIGRATED_FLAG]
                row["lock_attested_only_by_record"] = True
            kappa = old_doc.get("kappa")
            if isinstance(kappa, str):
                rewritten["kappa"] = _new_kappa(kappa, old_doc, rewritten, hmap, plan_alias)
            rewritten.pop("result_sha256", None)
            rewritten["version_id"] = version_id(pnew)
            rewritten["result_sha256"] = canonical_sha256({k: v for k, v in rewritten.items() if k != "result_sha256"})
            hmap[old_doc["version_id"]] = rewritten["version_id"]
            hmap[old_doc["result_sha256"]] = rewritten["result_sha256"]
    row["doc_sha256_new"] = canonical_sha256(rewritten)
    row["validation_opened"] = opened
    new_docs[e["path"]] = {"doc": rewritten, "row": row}


def _new_kappa(kappa: str, old_doc: dict, rewritten: dict, hmap: dict, plan_alias: dict) -> str:
    """The result's kappa recomputed from the new contract and plan hashes, in the form it was written in:
    data_release.kappa_id (canonical, plan canonical/1) or validate.kappa_record (\"c|p|e\", plan in ASCII form).
    MigrationError when neither form reproduces the old kappa (it cannot be recomputed)."""
    from core.simcal.data_release import kappa_id
    eng = str(old_doc.get("engine_version"))
    c_old, c_new = old_doc.get("contract_sha256"), rewritten.get("contract_sha256")
    fresh = None
    for p_old in plan_alias.get(old_doc.get("plan_sha256"), [old_doc.get("plan_sha256")]):   # both plan forms (V12)
        p_new = hmap.get(p_old, p_old)
        if kappa == kappa_id(cast(str, c_old), cast(str, p_old), eng):
            fresh = kappa_id(cast(str, c_new), cast(str, p_new), eng)
        elif kappa == hashlib.sha256(f"{c_old}|{p_old}|{eng}".encode()).hexdigest():
            fresh = hashlib.sha256(f"{c_new}|{p_new}|{eng}".encode()).hexdigest()
        if fresh:
            break
    if fresh is None:
        raise MigrationError("rewrite.kappa_unknown", "the result's kappa is neither kappa_id nor the kappa record of "
                             "its contract and plan hashes, so it cannot be recomputed")
    hmap[kappa] = fresh
    return fresh


def sorted_forms(plan: dict) -> list:
    """The plan's two hash forms in a fixed order (canonical/1 first, then the kappa form)."""
    return [canonical_sha256(plan),
            hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()]

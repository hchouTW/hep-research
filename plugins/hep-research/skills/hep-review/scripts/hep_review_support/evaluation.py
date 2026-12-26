"""Salted gold commitments, held-out status (spec v9 section 15.4) and capability claims (15.6, T08).

The commitment SHA-256(nonce || gold) proves the gold was not altered afterwards and, while the nonce is undisclosed,
does not leak it; it does not prove a reviewer never read the gold original. On a shared-filesystem host only gold and
nonces held off the host by the user count as held out.

A capability claim binds what was measured (scope, suite, trial plan, results, limitations) to a fingerprint of what
the capability depends on. It moves up only with gate evidence, one state at a time, and falls to needs-reassessment
when its fingerprint changes or a new failure type appears; retired is final.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import secrets
from pathlib import Path

from contracts import hep_review as H
from hep_review_support import coordinator as K

HELD_OUT_LOCATIONS = {"user-held-off-host"}


def commit_gold(gold: bytes) -> dict:
    """A 256-bit random nonce and the salted commitment to write to the evaluation log before the first trial."""
    nonce = secrets.token_bytes(32)
    return {"nonce": nonce, "commitment": hashlib.sha256(nonce + gold).hexdigest(), "algorithm": "sha256(nonce||gold)"}


def verify_gold(gold: bytes, nonce: bytes, commitment: str) -> bool:
    return hmac.compare_digest(hashlib.sha256(nonce + gold).hexdigest(), commitment)


def held_out_status(location_kind: str) -> dict:
    """Whether gold and nonce stored at this kind of location can count as held out from reviewers on this host."""
    if location_kind in HELD_OUT_LOCATIONS:
        return {"status": "met", "basis": "declared", "location": location_kind}
    return {"status": "unmet", "basis": "observed", "location": location_kind,
            "reason": "reviewers share this host's filesystem (host profile H1); only gold held off the host counts"}


CLAIM_STATES = ("experimental", "pilot-checked-scope", "evaluated-scope", "needs-reassessment", "retired")
RANK = {"experimental": 0, "pilot-checked-scope": 1, "evaluated-scope": 2}
EVIDENCE_KINDS = {"pilot-checked-scope": ("pilot", "held-out-evaluation"), "evaluated-scope": ("held-out-evaluation",)}
REASSESSMENT_REASONS = ("fingerprint-changed", "new-failure-type")
# Per tier, the host capabilities the review path reads and the value and basis it needs. filesystem_isolation and
# reviewer_can_write_transcript may have either value (each only selects a stricter or weaker record), but must have been
# observed. Not an operating system and not a host id. A test compares this table with what the code reads.
_R2 = {"fresh_context_subagents": {"values": [True], "basis": "observed"},
       "filesystem_isolation": {"values": [True, False], "basis": "observed"},
       "reviewer_can_write_transcript": {"values": [True, False], "basis": "observed"}}
REQUIRED_CAPABILITIES: dict[str, dict] = {
    "R2": _R2, "R3": _R2 | {"runtime_restrictions_enforced": {"values": [True], "basis": "observed"}}}
DISCLOSURE_ONLY = ("store_persistence",)  # read for the report's disclosure; no result depends on it
SHOWN = ("scope", "binding", "results", "limitations", "measured_at")
EVIDENCE_FIELDS = ("results", "binding", "limitations", "measured_at", "measured_on")
READER_FILES = ("materials.py", "submissions.py", "latex_reader.py")  # how review material and submissions are read


class ClaimError(ValueError):
    pass


def host_capabilities_digest(host: dict) -> str:
    """The host profile as far as capability goes: measured capability values and their basis, and the settings;
    notes and evidence text are left out so rewording them does not invalidate a claim."""
    return H.metadata_digest({"id": host.get("id"), "settings": host.get("settings"),
                              "capabilities": {k: {"value": v.get("value"), "basis": v.get("basis")}
                                               for k, v in sorted(host.get("capabilities", {}).items())}})


def reader_digest(sources: dict[str, bytes] | None = None, *, names: tuple[str, ...] = READER_FILES) -> str:
    """Digest of the reader code; `names` lets a claim measured earlier pass the reader files of its commit."""
    here = Path(__file__).resolve().parent
    sources = sources or {name: (here / name).read_bytes() for name in names}
    return hashlib.sha256(b"".join(name.encode() + b"\0" + sources[name] for name in names)).hexdigest()


def requirements(tier: str) -> dict:
    """The host capabilities a claim at this tier needs: {capability: {"values": [...], "basis": ...}}."""
    if tier not in REQUIRED_CAPABILITIES:
        raise ClaimError(f"no capability requirements are declared for tier {tier!r}")
    return copy.deepcopy(REQUIRED_CAPABILITIES[tier])


def unmet(requires: dict, host: dict) -> list[str]:
    """The requirements this host profile does not meet, each named with what the profile says."""
    out = []
    for name, need in sorted(requires.items()):
        cap = host.get("capabilities", {}).get(name, {})
        if cap.get("basis") != need["basis"] or not any(cap.get("value") is v for v in need["values"]):
            out.append(f"{name} is {cap.get('value')} ({cap.get('basis', 'not recorded')}); needs "
                       f"{' or '.join(str(v) for v in need['values'])} ({need['basis']})")
    return out


def measured_on(host: dict) -> dict:
    """How evidence names a host it was measured on."""
    return {"profile_id": host["id"], "profile_digest": host_capabilities_digest(host)}


def fingerprint_parts(*, model_alias: str, model_pinned: bool, date: str, tier: str = "R2",
                      packet: str | None = None, validator_version: str | None = None,
                      reader: str | None = None) -> dict:
    """What a review capability depends on (spec 15.6): the host capabilities it requires (not a host), the packet
    texts, validator, the code that reads material and submissions, hash profiles, and the model. The defaults
    describe the code as it is now; a claim measured earlier passes the values of the commit it was measured at. An
    alias that cannot be pinned is recorded as such, with the date (never guessed)."""
    return {"host_requirements_digest": H.metadata_digest(requirements(tier)),
            "packet_template_digest": hashlib.sha256((packet or K.PACKET + K.VERIFIER_PACKET).encode("utf-8")).hexdigest(),
            "validator_version": validator_version or H.LATEST_VALIDATOR, "reader_digest": reader or reader_digest(),
            "hash_profile": [H.METADATA_PROFILE, H.RAW_PROFILE],
            "model": {"alias": model_alias, "pinned": True if model_pinned else "unknown", "date": date}}


def fingerprint(parts: dict) -> str:
    return H.metadata_digest(parts)


def _new_claim(claim_id: str, scope: dict, binding: dict, results: dict, limitations: list[str], parts: dict,
               measured_at: str) -> dict:
    shown = {"scope": scope, "binding": binding, "results": results, "limitations": list(limitations),
             "measured_at": measured_at}
    return {"id": claim_id, "state": "experimental", **copy.deepcopy(shown), "initial": copy.deepcopy(shown),
            "initial_fingerprint_parts": copy.deepcopy(parts), "fingerprint_parts": copy.deepcopy(parts),
            "fingerprint": fingerprint(parts), "history": []}


def make_claim(claim_id: str, scope: dict, binding: dict, *, results: dict, limitations: list[str], parts: dict,
               measured_at: str) -> dict:
    """A new claim is experimental; its scope and binding say exactly what was measured and how, and its fingerprint
    describes the code at `measured_at` (a commit), not at the time the claim file is written. The scope names the
    host capabilities the claim needs (`scope["requires"]`, from `requirements(tier)`), never a host: the hosts it was
    measured on belong to its evidence."""
    if not isinstance(scope.get("requires"), dict) or not scope["requires"] or "host" in scope:
        raise ClaimError("a claim's scope records the capabilities it requires (scope.requires), not a host")
    return _new_claim(claim_id, scope, binding, results, limitations, parts, measured_at)


def migrate_scope(claim: dict, hosts: list[dict], *, at: str) -> dict:
    """One-time change of a claim whose scope named a host: the host becomes the tier's requirements, and the hosts its
    evidence came from are kept in the event. State, fingerprint and earlier steps stay as they are."""
    if "host" not in claim["scope"]:
        raise ClaimError("only a claim whose scope names a host is migrated, once")
    if claim["scope"]["host"] not in {h["id"] for h in hosts}:
        raise ClaimError("the migration names the host the claim was measured on")
    out = copy.deepcopy(claim)
    out.setdefault("initial", {k: copy.deepcopy(claim[k]) for k in SHOWN})
    out["scope"] = {k: v for k, v in out["scope"].items() if k != "host"} | {"requires": requirements(out["scope"]["tier"])}
    out["history"].append({"event": "scope-migrated", "from_scope": copy.deepcopy(claim["scope"]),
                           "to_scope": copy.deepcopy(out["scope"]), "measured_on": [measured_on(h) for h in hosts],
                           "at": at})
    return out


def _apply_evidence(out: dict, evidence: dict) -> None:
    """The claim shows what its latest evidence measured. Evidence can add limits to the scope, never change it."""
    missing = [k for k in EVIDENCE_FIELDS if not evidence.get(k)]
    if missing:
        raise ClaimError(f"evidence carries its own {', '.join(missing)}")
    if "scope" in evidence:
        raise ClaimError("evidence cannot replace the scope; it can only add scope_limits")
    limits = evidence.get("scope_limits", [])
    if not isinstance(limits, list) or not all(isinstance(x, str) and x for x in limits) \
            or not all(isinstance(x, dict) and x.get("profile_id") and x.get("profile_digest")
                       for x in evidence["measured_on"]):
        raise ClaimError("scope_limits is a list of texts; measured_on a list of profile_id and profile_digest")
    for k in ("results", "binding", "limitations", "measured_at"):
        out[k] = copy.deepcopy(evidence[k])
    if limits:
        have = out["scope"].get("limits", [])
        out["scope"]["limits"] = have + [x for x in limits if x not in have]


def _current_evidence(claim: dict) -> list[dict]:
    """measured_on of the latest evidence, if no fingerprint change came after it; else nothing. For a migrated claim
    the migration event names the hosts of the evidence before it."""
    latest: list[dict] = []
    valid = False
    for step in claim["history"]:
        if step.get("event") == "scope-migrated":
            latest = step["measured_on"] if valid and not latest else latest
        elif step.get("evidence"):
            latest, valid = step["evidence"].get("measured_on", []), True
        elif step.get("reason") == "fingerprint-changed":
            latest, valid = [], False
    return latest


def applicability(claim: dict, host: dict) -> dict:
    """Whether a claim applies on a host: `measured` (its current evidence comes from this unchanged profile),
    `applies by capability` (every requirement observed there), or `does not apply`, with the requirements not met.
    It says nothing about the claim's state, which is always given beside it."""
    lacking = unmet(claim["scope"]["requires"], host)
    if lacking:
        return {"status": "does not apply", "reasons": lacking}
    return {"status": "measured" if measured_on(host) in _current_evidence(claim) else "applies by capability",
            "reasons": []}


def claims_on_host(host: dict, path: str | Path | None = None) -> str:
    """One line for a report: each shipped claim with its state and whether it applies on this host."""
    path = Path(path) if path else K.ASSETS / "claims.json"
    out = []
    for c in json.loads(path.read_text(encoding="utf-8"))["claims"]:
        if c["state"] == "retired":
            continue
        a = applicability(c, host)
        out.append(f"{c['id']} ({c['state']}): {a['status']}" + (f" ({'; '.join(a['reasons'])})" if a["reasons"] else ""))
    return "capability claims on this host: " + "; ".join(out)


def _held_before_reassessment(claim: dict) -> tuple[str, str | None]:
    step = next(s for s in reversed(claim["history"]) if s.get("to") == "needs-reassessment")
    return step["from"], step.get("reason")


def transition(claim: dict, to: str, *, evidence: dict | None = None, reason: str | None = None,
               parts: dict | None = None, at: str, requires: dict | None = None) -> dict:
    """The one way a claim changes state; returns a new claim with the step appended to its history.

    Upgrades need new gate evidence (engineering gate passed, graders calibrated, a report not used before by this
    claim) of a kind that fits: evaluated-scope only from a held-out evaluation, which may also lift an experimental
    claim directly. A live claim falls to needs-reassessment for a stated reason; it comes back no higher than it was,
    with new evidence and, after a fingerprint change, the new fingerprint parts and its tier's requirements of today
    (`requires` is for the replay of a recorded step)."""
    state = claim["state"]
    if to not in CLAIM_STATES:
        raise ClaimError(f"unknown claim state {to!r}")
    if state == "retired":
        raise ClaimError("a retired claim never changes state")
    step: dict = {"from": state, "to": to, "at": at}
    out = copy.deepcopy(claim)
    if to in EVIDENCE_KINDS:
        ceiling, why = (_held_before_reassessment(claim) if state == "needs-reassessment" else (to, None))
        if state != "needs-reassessment" and RANK.get(state, 9) >= RANK[to]:
            raise ClaimError(f"{state} -> {to} is not an upgrade")
        if RANK[to] > RANK.get(ceiling, 0):
            raise ClaimError(f"a reassessed claim comes back no higher than {ceiling}")
        if not evidence or evidence.get("engineering_gate") is not True or evidence.get("graders_calibrated") is not True \
                or not evidence.get("report"):
            raise ClaimError("an upgrade needs gate evidence: engineering gate passed, graders calibrated, a report")
        if evidence.get("kind") not in EVIDENCE_KINDS[to]:
            raise ClaimError(f"{to} needs evidence of kind {EVIDENCE_KINDS[to]}, not {evidence.get('kind')!r}")
        used = {s.get("evidence", {}).get("report") for s in claim["history"]}
        if evidence["report"] in used:
            raise ClaimError(f"evidence {evidence['report']!r} was already used by this claim")
        if why == "fingerprint-changed":
            if parts is None:
                raise ClaimError("after a fingerprint change, coming back needs the new fingerprint parts")
            step["parts"] = copy.deepcopy(parts)
            out["fingerprint_parts"], out["fingerprint"] = copy.deepcopy(parts), fingerprint(parts)
            if "requires" in out["scope"]:  # the claim asks of a host what its new evidence was measured under
                need = requirements(out["scope"]["tier"]) if requires is None else requires
                if need != out["scope"]["requires"]:
                    if parts.get("host_requirements_digest") != H.metadata_digest(need):
                        raise ClaimError("the new fingerprint parts were not made under the claim's new requirements")
                    step["requires"], out["scope"]["requires"] = copy.deepcopy(need), copy.deepcopy(need)
        if "requires" in claim["scope"]:  # a claim whose scope still names a host is history being replayed
            _apply_evidence(out, evidence)
        step["evidence"] = copy.deepcopy(evidence)
    elif to == "needs-reassessment":
        if state not in RANK or state == "experimental":
            raise ClaimError(f"only a live claim can need reassessment, not {state}")
        if reason not in REASSESSMENT_REASONS:
            raise ClaimError(f"reassessment needs one of {REASSESSMENT_REASONS}")
        step["reason"] = reason
    elif to == "retired":
        if not reason:
            raise ClaimError("retiring a claim needs a reason")
        step["reason"] = reason
    else:
        raise ClaimError(f"{state} -> {to} is not a claim transition")
    out["state"] = to
    out["history"].append(step)
    return out


def reassess_if_changed(claim: dict, current_parts: dict, *, at: str) -> dict:
    """A live claim whose fingerprint no longer matches what it depends on needs reassessment (spec 15.6)."""
    if claim["state"] not in ("pilot-checked-scope", "evaluated-scope") or \
            fingerprint(current_parts) == claim["fingerprint"]:
        return claim
    return transition(claim, "needs-reassessment", reason="fingerprint-changed", at=at)


def _replay(c: dict) -> dict:
    """Rebuild a claim from its initial parts and history through transition(); any refused step raises."""
    first = c["initial"]
    make = _new_claim if any(s.get("event") == "scope-migrated" for s in c["history"]) else \
        lambda i, scope, binding, results, limitations, parts, at: make_claim(
            i, scope, binding, results=results, limitations=limitations, parts=parts, measured_at=at)
    out = make(c["id"], *(first[k] for k in ("scope", "binding", "results", "limitations")),
               c["initial_fingerprint_parts"], first["measured_at"])
    for step in c["history"]:
        if step.get("event") == "scope-migrated":
            if step["from_scope"] != out["scope"] or "host" not in out["scope"]:
                raise ClaimError("the migration does not start from the claim's scope, or it is a second one")
            kept = {k: v for k, v in step["to_scope"].items() if k != "requires"}
            if kept != {k: v for k, v in out["scope"].items() if k != "host"} or not step["to_scope"].get("requires"):
                raise ClaimError("a migration replaces the host by requirements and changes nothing else")
            out["scope"] = copy.deepcopy(step["to_scope"])
            out["history"].append(copy.deepcopy(step))
            continue
        if "to" not in step:
            raise ClaimError(f"unknown history event {step.get('event')!r}")
        out = transition(out, step["to"], evidence=step.get("evidence"), reason=step.get("reason"),
                         parts=step.get("parts"), at=step["at"],
                         requires=step.get("requires", out["scope"].get("requires")))
    return out


def check_registry(path: str | Path, *, current: bool = False) -> list[str]:
    """Problems with a claims file. Every claim is replayed from its initial fingerprint parts through the state
    machine, so a skipped state, missing or reused evidence, a false gate or a fingerprint not reached by the history
    is a problem, and what the claim shows must be what its latest evidence measured. With current=True a live claim
    whose code or requirements differ from the present ones (the model part cannot be observed here and is compared as
    recorded) must have been marked needs-reassessment, and so must one whose measured hosts all fail its requirements
    now. A claims file is evidence about claims, not a proof: a consistent forgery of the whole history is not detectable here."""
    problems = []
    for c in json.loads(Path(path).read_text(encoding="utf-8")).get("claims", []):
        cid = c.get("id", "?") if isinstance(c, dict) else "?"
        try:
            again = _replay(c)
            if again["state"] != c["state"] or again["fingerprint"] != c["fingerprint"] \
                    or again["fingerprint_parts"] != c["fingerprint_parts"] or any(again[k] != c[k] for k in SHOWN):
                problems.append(f"{cid}: state, fingerprint, scope or results are not what its history reaches")
                continue
            if current and c["state"] in ("pilot-checked-scope", "evaluated-scope"):
                m = c["fingerprint_parts"]["model"]
                now = fingerprint_parts(model_alias=m["alias"], model_pinned=m["pinned"] is True, date=m["date"],
                                        tier=c["scope"]["tier"])
                if fingerprint(now) != c["fingerprint"]:
                    problems.append(f"{cid}: fingerprint changed since the claim was measured; mark it "
                                    "needs-reassessment")
                if c["scope"]["requires"] != requirements(c["scope"]["tier"]):
                    problems.append(f"{cid}: its requirements are not those of tier {c['scope']['tier']} today; mark it "
                                    "needs-reassessment")
                profiles = [K.load_host_profile(profile_id=x["profile_id"]) for x in _current_evidence(c)
                            if x["profile_id"] in K.host_profile_files()]
                if all(unmet(c["scope"]["requires"], h) for h in profiles):
                    problems.append(f"{cid}: no measured host meets its requirements any more; mark it "
                                    "needs-reassessment")
        except ClaimError as e:
            problems.append(f"{cid}: history refused by the state machine: {e}")
        except K.HostProfileUnknown as e:
            problems.append(f"{cid}: {e}")
        except (KeyError, TypeError, StopIteration) as e:
            problems.append(f"{cid}: malformed claim ({type(e).__name__}: {e})")
    return problems

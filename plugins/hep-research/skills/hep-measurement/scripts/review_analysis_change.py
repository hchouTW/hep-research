#!/usr/bin/env python3
"""Classify changes to calibrations, selections or corrections: legitimate update or outcome-driven tuning.

Purpose: analyses change while they run, and most changes are legitimate (a new calibration from a control sample,
a fixed bug). The failure mode is tuning toward a desired result after looking at the signal region or the outcome.
This script does not refuse changes; it accepts those with independent provenance, flags those that are outcome
driven, and asks for provenance when it is missing.

Input JSON: {"changes": [{"id", "parameter", "old", "new", "motivation",
              "evidence": {"control_sample": str|null, "evidence_ids": [...], "independent_of_signal_region": bool},
              "looked_at": ["control-region data", "simulation", "signal-region data", "unblinded result", ...],
              "data_exposure": {"state": "unexposed"|"exposed"|"unknown"|"incomplete",
                                "basis": "structured-record", "record_ref": str},       optional
              "after_unblinding": bool}]}
Data exposure (F05, K06): each row reports {"state", "basis"} as in the envelope's data_exposure. A structured record
(basis structured-record) is used as given; looked_at is legacy free text (basis legacy-text). A looked_at entry
that names signal-region data or a result makes the change exposed; a non-empty list whose every entry is one kind
of control-region, sideband, simulation, calibration or validation data, matching a closed grammar as a whole (for
example "control-region data", "simulation", "sideband (low mass)"), makes it unexposed; any other wording ("full
data", "search region", "simulation and data"), an empty list, a looked_at that is not a list, or none at all (basis
none) makes the exposure unknown, never unexposed. Give one entry per kind of data. With both, the more exposed wins.
--exposure-record FILE (the analysis's exposure record, contracts/schemas/exposure_record.json) adds the state that
contracts/lineage.py derives from it to every change, by the same rule: a missing, unreadable or invalid record is
unknown, never unexposed, and the more exposed source wins. The record holds every entry so far, so it can only raise
a change's exposure; the exposure at the time of a decision comes from its decision record (lineage.py decision).
Decision per change:
  accept            independent provenance (control sample or evidence ids, independent of the signal region) and
                    data exposure 'unexposed'
  flag              signal-region data, an unblinded result or the fitted outcome motivated or preceded the change:
                    keep it only as a documented, separately reported variation with its effect on the result
  needs-provenance  not exposed, but no independent evidence recorded yet
  exposure-unknown  not flagged, but what was looked at is unknown or incomplete: record it before accepting
  needs-human-review  the motivation or description names the signal region or unblinded data without a clear
                    statement of what was seen, or is written (in part) in a script other than Latin, which the
                    English-only patterns below cannot read (F-05); a person must read the change before it is accepted
The motivation and description are scanned for outcome words (excess, bump, peak or signal made more prominent or
significant, ...) and for signal-region or unblinded-data wording; "after seeing" a signal-region quantity makes the
change exposed whatever looked_at says. Booleans (independent_of_signal_region, after_unblinding) must be JSON true or
false: a string such as "no" is bad input. after_unblinding true together with an 'unexposed' record is flagged as a
contradiction.
This review is advisory: it reads what the caller records and cannot see what was actually looked at.
Output: JSON report with status (--status, default unvalidated; one of the core artifact_statuses). Exit codes:
0 every change accepted, 1 any other verdict (flag, needs-human-review, needs-provenance, exposure-unknown), 2 bad input (including a malformed data_exposure record, NaN or inf, or
malformed JSON; the error is also one line on stderr).
Run: python3 <plugin root>/skills/hep-measurement/scripts/review_analysis_change.py changes.json [--status S]
         [--exposure-record FILE]
Standard library only.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import json
import re
import sys
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from core.protected.guard import guard, protected_main  # noqa: E402

OUTCOME_SEEN = re.compile(r"signal[- ]region data|unblinded|observed result|fit result|outcome|significance|p-value", re.I)
OUTCOME_MOTIVE = re.compile(
    r"(to|so that|in order to).{0,40}(agree|match|improve|increase|reduce|remove|enhance|sharpen|boost).{0,40}"
    r"(excess|deficit|significance|signal(?![- ]to[- ]background)|result|limit|tension|bump|peak)"
    r"|(make|making|made|look|looks)\b.{0,40}\b(bump|peak|excess|deficit|signal)\b.{0,30}"
    r"(more|less|bigger|smaller|stronger|weaker|sharper)?\s*(prominent|visible|significant|pronounced|clear)"
    r"|(more|less) (prominent|pronounced|significant)|(excess|tension|significance)", re.I)
REGION_WORDS = re.compile(r"\b(SRs?|signal[- ]regions?|unblinded|blinded region|search region)\b", re.I)
SEEING = re.compile(r"\b(after (seeing|looking|inspecting)|saw|seen|looked at|noticed|observed|inspected)\b", re.I)
# A legacy looked_at entry is read as unexposed only if the whole entry (lower case, hyphens as spaces) matches this
# closed grammar: one kind of data a blinded analysis may see. Simulation entries never mention data; any other
# wording ("data-MC distributions", "test sample", "full data", "search region", "and", "vs") is unknown (K06).
_SHOWN = r"( (data|events|distributions|plots))?( only)?"
CONTROL_ONLY = re.compile(
    r"^(?:(control|validation) (region|regions|sample|samples)" + _SHOWN +
    r"|sidebands?( \((low|high) mass\))?" + _SHOWN +
    r"|(simulation|simulated (samples?|events)|monte carlo|mc)( (samples?|events|distributions|plots))?( only)?"
    r"|test beam( data)?"
    r"|(cosmic ray )?calibration( (data|samples?|runs?))?( only)?)$")
EXPOSURE_STATES = ("unexposed", "exposed", "unknown", "incomplete")
RANK = {"unexposed": 0, "unknown": 1, "incomplete": 1, "exposed": 2}
STATUSES = ('failed', 'unvalidated', 'preliminary', 'synthetic', 'asimov', 'observed', 'user-supplied',
            'validated-in-scope', 'projection', 'outside-validated-range',
            'optimization-biased', 'component-unclosed', 'illustrative', 'provisional')  # contracts/vocab/core.json artifact_statuses


def unreadable_text(text: str) -> bool:
    """True when the text has letters outside the Latin script: the patterns above are English-only (F-05)."""
    return any(ch.isalpha() and not unicodedata.name(ch, "").startswith("LATIN") for ch in text)


class BadExposure(ValueError):
    pass


def _strict_bool(change: dict, where: dict, key: str) -> bool:
    v = where.get(key)
    if v is None:
        return False
    if not isinstance(v, bool):
        raise BadExposure(f"change {change.get('id')!r}: {key} must be true or false, got {v!r}")
    return v


def _reject_constant(token):
    raise ValueError(f"non-finite number {token} in the input")


def _fail(message: str) -> int:
    print(json.dumps({"error": message}))
    print(f"review_analysis_change.py: error: {message}", file=sys.stderr)
    return 2


def control_only(entry) -> bool:
    """True only for a legacy entry the CONTROL_ONLY grammar matches whole, e.g. 'control-region data'."""
    if not isinstance(entry, str):
        return False
    return bool(CONTROL_ONLY.match(" ".join(entry.lower().replace("-", " ").split())))


def exposure(change: dict, derived: dict | None = None) -> tuple[dict, list]:
    """({"state", "basis"[, "record_ref"]}, outcome-revealing looked_at entries) for one change; `derived` is the state
    contracts.lineage.derive_exposure gave for the analysis's exposure record."""
    rec = change.get("data_exposure")
    structured = None
    if rec is not None:
        if (not isinstance(rec, dict) or rec.get("state") not in EXPOSURE_STATES or rec.get("basis") != "structured-record"
                or set(rec) - {"state", "basis", "record_ref"} or not isinstance(rec.get("record_ref", ""), str)):
            raise BadExposure(f"change {change.get('id')!r}: data_exposure must be {{'state': one of {list(EXPOSURE_STATES)}, "
                              "'basis': 'structured-record', optional 'record_ref'}")
        structured = dict(rec)
    raw = change.get("looked_at")
    seen: list = []
    if raw is None:
        legacy = None
    elif isinstance(raw, list):
        seen = [x for x in raw if OUTCOME_SEEN.search(str(x))]
        known = bool(raw) and all(control_only(x) for x in raw)
        legacy = {"state": "exposed" if seen else "unexposed" if known else "unknown", "basis": "legacy-text"}
    else:  # a string is never read character by character as an empty look
        seen = [raw] if OUTCOME_SEEN.search(str(raw)) else []
        legacy = {"state": "exposed" if seen else "unknown", "basis": "legacy-text"}
    if structured is None:
        result = legacy or {"state": "unknown", "basis": "none"}
    else:
        if legacy is not None and RANK[legacy["state"]] > RANK[structured["state"]]:
            structured["state"] = legacy["state"]
        result = structured
    if derived is not None and (RANK[derived["state"]] > RANK[result["state"]] or (
            RANK[derived["state"]] == RANK[result["state"]] and result["basis"] != "structured-record")):
        result = dict(derived)
    return result, seen


def review(change: dict, derived: dict | None = None) -> dict:
    guard("review_analysis_change.review")
    ev = change.get("evidence") or {}
    if not isinstance(ev, dict):
        raise BadExposure(f"change {change.get('id')!r}: evidence must be an object")
    data_exposure, seen = exposure(change, derived)
    text = " ".join(str(change.get(k, "")) for k in ("motivation", "description"))
    motive = bool(OUTCOME_MOTIVE.search(text))
    region = bool(REGION_WORDS.search(text))
    unreadable = unreadable_text(text)
    seen_in_text = region and bool(SEEING.search(text))
    after_unblinding = _strict_bool(change, change, "after_unblinding")
    independent = bool((ev.get("control_sample") or ev.get("evidence_ids"))
                       and _strict_bool(change, ev, "independent_of_signal_region"))
    reasons = []
    if seen_in_text:
        reasons.append("the motivation or description says signal-region or unblinded data were seen")
    if after_unblinding and data_exposure["state"] == "unexposed":
        reasons.append("after_unblinding is true but the data exposure record says unexposed: the records contradict")
    if seen:
        reasons.append(f"looked at {seen} before the change")
    elif data_exposure["state"] == "exposed":
        reasons.append("the data exposure record says data were seen before the change")
    if motive:
        reasons.append("motivation refers to the outcome")
    if after_unblinding and not independent:
        reasons.append("made after unblinding without independent evidence")
    if reasons:
        decision, action = "flag", ("report as a separate, documented variation with its effect on the result; keep the "
                                    "pre-change result as the reference unless independent evidence supports the change")
    elif region:
        decision, action = "needs-human-review", ("the text names the signal region or unblinded data without saying "
                                                  "what was seen: a person reads the change before it is accepted")
    elif unreadable:
        reasons.append("the patterns cannot read the motivation or description (letters outside the Latin script)")
        decision, action = "needs-human-review", ("the outcome and signal-region patterns are English-only: a person "
                                                  "reads the change before it is accepted")
    elif data_exposure["state"] != "unexposed":
        decision, action = "exposure-unknown", ("record what was looked at before the change (a looked_at list or a "
                                                "structured data_exposure record); unknown exposure is never treated as unexposed")
    elif independent:
        decision, action = "accept", "record provenance (control sample or evidence ids) with the change"
    else:
        decision, action = "needs-provenance", "record the control sample or evidence that motivated the change"
    return {"id": change.get("id"), "parameter": change.get("parameter"), "decision": decision, "reasons": reasons, "action": action,
            "data_exposure": data_exposure}


@protected_main("review_analysis_change")
def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    status = "unvalidated"
    if "--status" in args:
        k = args.index("--status")
        if k + 1 >= len(args) or args[k + 1] not in STATUSES:
            return _fail(f"--status needs one of {', '.join(STATUSES)}")
        status = args[k + 1]
        del args[k:k + 2]
    derived = None
    if "--exposure-record" in args:
        k = args.index("--exposure-record")
        if k + 1 >= len(args):
            return _fail("--exposure-record needs a file")
        from contracts.lineage import derive_exposure, load_exposure
        derived = derive_exposure(load_exposure(args[k + 1]), args[k + 1])
        del args[k:k + 2]
    if len(args) != 1:
        print(__doc__)
        return 2
    try:
        with open(args[0], encoding="utf-8") as fh:
            changes = json.load(fh, parse_constant=_reject_constant)["changes"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return _fail(str(exc))
    if not isinstance(changes, list) or not all(isinstance(c, dict) for c in changes):
        return _fail("'changes' must be a list of objects")
    try:
        rows = [review(c, derived) for c in changes]
    except BadExposure as exc:
        return _fail(str(exc))
    print(json.dumps({"status": status, "changes": rows, "flagged": sum(r["decision"] == "flag" for r in rows),
                      "needs_human_review": sum(r["decision"] == "needs-human-review" for r in rows),
                      "exposure_unknown": sum(r["decision"] == "exposure-unknown" for r in rows)}, indent=1))
    return 1 if any(r["decision"] != "accept" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())

"""Read aliases for the schema ids of hep-research 0.69.0 and earlier (simcal rename, 0.70.0; docs/dev/simcal-naming-map.md).

The simulator parameter calibration workflow (simcal) wrote its files under bare "calibration" ids until 0.69.0. Since
0.70.0 every writer emits the simcal ids; a reader accepts the old id of the same schema through `is_schema`, which
prints the notice `simcal.legacy_schema_id` once per old id on stderr. No reader rewrites an id: an old file is read and
hashed as written, so its hash citations still resolve. This is the only module that holds the old ids.

From 0.73.0 an old id is read only for an attested document (A40, as amended by A46): `contracts/migrate_simcal_ids.py --attest` verifies
old files and writes a `simcal-id-attestation/1` listing the canonical SHA-256 of each old-id document (and of the
documents nested in it). The rule is off in 0.72.x (`ATTESTED_ONLY = False`, so every reader behaves as before); the
0.73.0 release sets `ATTESTED_ONLY = True`, the one switch. When it is on, `is_schema` and `old_id_refusal` (called by
`core.simcal.io.load`) accept an old id only for a document whose own canonical SHA-256, or that of a document
enclosing it, is attested by a file named in the environment variable `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS` (paths
separated by `os.pathsep`) or added with `add_attestation`. An attestation whose `attestation_sha256` does not recompute
is ignored, with the notice `simcal.attestation_ignored`.

The environment variable `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY` (A46): `1` turns the rule on before 0.73.0; `0` is a
temporary opt-out once the rule is on (0.73.x): unattested old-id documents are read, each old id with the warning
`simcal.legacy_schema_id_opt_out` once; any other value keeps the default. 0.74.0 (`REMOVED_IN`) removes the opt-out and
the old ids (`CORE_VERSION` 2.0.0).
"""

from __future__ import annotations

import hashlib
import json
import os
import sys

RULE_ON_IN = "0.73.0"      # the attested-only rule on by default (A40, A46)
REMOVED_IN = "0.74.0"      # the opt-out and the old ids removed, CORE_VERSION 2.0.0 (A46)
# The 0.73.0 switch (A40): False in 0.72.x (old ids read with the notice, as since 0.70.0); the 0.73.0 release sets True.
ATTESTED_ONLY = False
ATTESTED_ONLY_ENV = "HEP_RESEARCH_SIMCAL_ATTESTED_ONLY"
ATTESTATION_ENV = "HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS"
ATTESTATION_SCHEMA = "simcal-id-attestation/1"

# old id -> new id (the 9 simcal schema ids written or read by code, and the g4sim evaluator's state)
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

_noticed: set = set()
_attested: set = set()          # canonical SHA-256 of attested old-id documents
_loaded_paths: set = set()      # attestation files already read (from the environment)


def notice(old_id: str) -> None:
    """Print the deprecation notice for an old id, once per id and process."""
    if old_id in _noticed:
        return
    _noticed.add(old_id)
    print(f"simcal.legacy_schema_id: {old_id} is read as {OLD_TO_NEW_ID[old_id]} (the id of hep-research 0.69.0 and earlier; "
          f"from {RULE_ON_IN} read only for attested documents, removed in {REMOVED_IN})", file=sys.stderr)


_opted_out_noticed: set = set()


def opt_out_warning(old_id: str) -> None:
    """The warning of the temporary opt-out (A46), once per old id and process."""
    if old_id in _opted_out_noticed:
        return
    _opted_out_noticed.add(old_id)
    print(f"simcal.legacy_schema_id_opt_out: {old_id} is read as {OLD_TO_NEW_ID[old_id]} without an attestation because "
          f"{ATTESTED_ONLY_ENV}=0; this temporary opt-out and the old ids are removed in {REMOVED_IN} (attest the file "
          "with contracts/migrate_simcal_ids.py --attest)", file=sys.stderr)


def opted_out() -> bool:
    """The temporary opt-out (A46): the rule is on by the switch and the environment variable is 0."""
    return ATTESTED_ONLY and os.environ.get(ATTESTED_ONLY_ENV, "") == "0"


def attested_only() -> bool:
    """Whether the attested-only rule is on: the variable set to 1, or the switch unless the variable is 0 (A46)."""
    env = os.environ.get(ATTESTED_ONLY_ENV, "")
    return env == "1" or (ATTESTED_ONLY and env != "0")


def doc_sha256(doc) -> str:
    """The canonical SHA-256 of a parsed document (core.canonical canonical/1 form; restated here to keep this module
    free of imports: json.dumps with sort_keys, compact separators, ensure_ascii=False, UTF-8)."""
    text = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def attestation_body_sha256(att: dict) -> str:
    """The self-hash of an attestation: its canonical SHA-256 without the `attestation_sha256` field."""
    return doc_sha256({k: v for k, v in att.items() if k != "attestation_sha256"})


def add_attestation(att) -> int:
    """Add the documents of a `simcal-id-attestation/1` (a parsed dict or a path); returns how many were added. An
    attestation that is not one, or whose self-hash does not recompute, adds nothing (notice on stderr)."""
    where = "the attestation"
    if not isinstance(att, dict):
        where = str(att)
        try:
            with open(att, encoding="utf-8") as fh:
                att = json.load(fh)
        except (OSError, ValueError) as exc:
            print(f"simcal.attestation_ignored: {where} cannot be read ({exc})", file=sys.stderr)
            return 0
    if not isinstance(att, dict) or att.get("schema") != ATTESTATION_SCHEMA \
            or att.get("attestation_sha256") != attestation_body_sha256(att) \
            or not isinstance(att.get("documents"), list):
        print(f"simcal.attestation_ignored: {where} is not a {ATTESTATION_SCHEMA} whose attestation_sha256 recomputes",
              file=sys.stderr)
        return 0
    hashes = {d.get("doc_sha256") for d in att["documents"] if isinstance(d, dict)
              and isinstance(d.get("doc_sha256"), str)}
    _attested.update(hashes)
    return len(hashes)


def _load_environment() -> None:
    for path in filter(None, os.environ.get(ATTESTATION_ENV, "").split(os.pathsep)):
        if path not in _loaded_paths:
            _loaded_paths.add(path)
            add_attestation(path)


def is_attested(doc) -> bool:
    _load_environment()
    return doc_sha256(doc) in _attested


def _old_ids(doc, enclosing_attested: bool, out: list, path: str = "$") -> None:
    """The (path, old id) of every old-id document inside `doc` that neither it nor an enclosing document attests."""
    if isinstance(doc, dict):
        got = doc.get("schema")
        old = isinstance(got, str) and got in OLD_TO_NEW_ID      # a list or object `schema` is not an id
        attested = enclosing_attested or (old and is_attested(doc))
        if old and not attested:
            out.append((path, got))
        for k, v in doc.items():
            if isinstance(v, (dict, list)):
                _old_ids(v, attested, out, f"{path}.{k}")
    elif isinstance(doc, list):
        for i, v in enumerate(doc):
            if isinstance(v, (dict, list)):
                _old_ids(v, enclosing_attested, out, f"{path}[{i}]")


def old_id_refusal(doc) -> str | None:
    """None when `doc` may be read; under the 0.73.0 rule, the refusal message when it holds an unattested old id.
    Off (0.72.x): always None, and nothing is computed. Under the opt-out (A46): None, with the warning for each
    unattested old id."""
    if opted_out():
        found: list = []
        _old_ids(doc, False, found)
        for _, old_id in found:
            opt_out_warning(old_id)
        return None
    if not attested_only():
        return None
    found: list = []
    _old_ids(doc, False, found)
    if not found:
        return None
    where, old_id = found[0]
    return (f"simcal.legacy_schema_id_unattested: {old_id} at {where} is the id of hep-research 0.69.0 and earlier; "
            f"from {RULE_ON_IN} it is read only for a document attested by contracts/migrate_simcal_ids.py --attest "
            f"(set {ATTESTATION_ENV}; until {REMOVED_IN}, {ATTESTED_ONLY_ENV}=0 reads it with a warning)")


def is_schema(doc, new_id: str) -> bool:
    """True when `doc` is a dict whose `schema` is `new_id`, or the old id of the same schema (with the notice); under
    the 0.73.0 rule the old id only for an attested document."""
    if not isinstance(doc, dict):
        return False
    got = doc.get("schema")
    if got == new_id:
        return True
    if got is not None and got == NEW_TO_OLD_ID.get(new_id):
        if opted_out() and not is_attested(doc):
            opt_out_warning(got)
            return True
        if attested_only() and not is_attested(doc):
            return False
        notice(got)
        return True
    return False

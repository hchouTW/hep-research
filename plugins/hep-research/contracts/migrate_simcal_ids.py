#!/usr/bin/env python3
"""Verify simcal files written under the old schema ids (hep-research 0.69.0 and earlier) and attest them (A40-A43).

The old ids (`calibration-*/1`, `g4sim-calib-eval-state/1`; the table in core/simcal/migrate.py) were read with a notice
until 0.72.x and only for attested documents in 0.73.x (HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0 a temporary opt-out); 0.74.0
no longer reads them (A46, A51), and this tool stays unchanged to verify such files and attest them for 0.73.x (A50).
This tool never rewrites a file in place:

  --check            verify only: every document's own hashes recompute (result_sha256, version_id from a version
                     payload in the set, a declared release_sha256, a T2 registration_sha256); every cited hash is
                     resolved in the set or listed as open; an old-looking id outside the map is refused
  --attest OUT       verify, then write the simcal-id-attestation/1 of the old-id documents to OUT (their canonical
                     SHA-256: what the 0.73.0 reader checks; name OUT in HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS)
  --rewrite OUTDIR --record OUT [--dry-run]
                     the verifying rewrite core (option (a)): refused on an open citation or a result without its
                     version payload; event records stay as written (A43). Unused until the author approves it (A40):
                     without --dry-run it refuses to write; --dry-run prints the hash map only

Usage: python3 contracts/migrate_simcal_ids.py PATH... (--check | --attest OUT | --rewrite OUTDIR --record OUT [--dry-run])
       [--base DIR]   (paths in the report and the attestation relative to DIR)
Folders are read recursively (*.json). Output: one JSON object {status, files, open_citations, refusals, ...}.
Exit codes: 0 ok, 1 refused (a hash that does not recompute; a rewrite over an open citation, without a payload, or
not approved), 2 bad input (unknown old-looking id, unreadable or non-JSON file, no file, bad arguments).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[1])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.simcal import migrate  # noqa: E402

EXIT = {"ok": 0, "written": 0, "refused": 1, "rejected": 2}


def _emit(out: dict) -> int:
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return EXIT.get(str(out.get("status")), 2)


def _write(path: Path, value) -> None:
    if not path.parent.is_dir():
        raise migrate.MigrationError("output.folder", f"output folder {path.parent} does not exist")
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


class _Parser(argparse.ArgumentParser):
    def error(self, message):                       # bad arguments: the JSON status, exit 2
        print(json.dumps({"status": "rejected", "error": message}))
        sys.exit(2)


def main(argv=None) -> int:
    ap = _Parser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="+")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--attest", metavar="OUT")
    mode.add_argument("--rewrite", metavar="OUTDIR")
    ap.add_argument("--record", metavar="OUT")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--base", metavar="DIR")
    a = ap.parse_args(argv)
    if a.rewrite and not a.record:
        ap.error("--rewrite needs --record")
    if (a.record or a.dry_run) and not a.rewrite:
        ap.error("--record and --dry-run go with --rewrite")
    try:
        docs = migrate.load_set(a.paths, Path(a.base) if a.base else None)
        report = migrate.verify(docs)
        if report["status"] != "ok" or a.check:
            return _emit(report)
        if a.attest:
            att = migrate.attest(report)
            _write(Path(a.attest), att)
            return _emit(dict(report, status="written", attestation=a.attest,
                              attestation_sha256=att["attestation_sha256"], attested=len(att["documents"])))
        res = migrate.rewrite(docs, report)
        if res["status"] != "ok":
            return _emit(dict(report, status="refused", refusals=res["refusals"]))
        out = dict(report, hash_map=res["hash_map"], rewritten=sorted(res["documents"]))
        if a.dry_run:
            return _emit(dict(out, status="ok", dry_run=True))
        if not migrate.REWRITE_APPROVED:
            return _emit(dict(out, status="refused", refusals=[{
                "code": "rewrite.not_approved", "path": a.rewrite,
                "message": "the rewrite ships unused until the author approves it (A40); --dry-run shows the hash map"}]))
        outdir = Path(a.rewrite)
        if not outdir.is_dir():
            raise migrate.MigrationError("output.folder", f"{outdir} is not a folder")
        for rel, doc in sorted(res["documents"].items()):
            target = (outdir / rel).resolve()
            if outdir.resolve() not in target.parents:
                raise migrate.MigrationError("output.path", f"{rel} would leave {outdir}")
            target.parent.mkdir(parents=True, exist_ok=True)
            _write(target, doc)
        _write(Path(a.record), res["record"])
        return _emit(dict(out, status="written", record=a.record))
    except migrate.MigrationError as exc:
        return _emit({"status": "rejected", "error": f"{exc.code}: {exc}"})


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Snapshot of the validation and review findings of every shipped measurement-spec, prediction and dataset-record.

record:  walk every JSON under the plugin root whose top-level artifact_type is one of the three, keep the strict
         validate_artifact findings and, for a measurement-spec, the full output of review_measurement_spec.py (draft).
         A JSON file that does not parse is recorded. One canonical JSON, without time stamps or absolute paths.
compare: files of the reference must have identical findings in the candidate; files only in the candidate are listed.
Exit codes: 0 same, 1 different, 2 bad input. A development tool, not shipped.
Usage: snapshot_reviews.py record --root PLUGIN_ROOT --out FILE;  snapshot_reviews.py compare REFERENCE CANDIDATE
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

TYPES = ("measurement-spec", "prediction", "dataset-record")


def record(root: Path) -> dict:
    root = root.resolve()
    sys.path.insert(0, str(root))
    from contracts.validate import Vocabulary, validate_artifact
    spec = importlib.util.spec_from_file_location("review", root / "skills/hep-measurement/scripts/review_measurement_spec.py")
    review = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(review)
    if Path(sys.modules["contracts"].__file__).resolve().parents[1] != root:
        raise ValueError("contracts was imported from another tree")
    files: dict[str, dict] = {}
    unparsed: dict[str, str] = {}
    for path in sorted(root.rglob("*.json")):
        name = path.relative_to(root).as_posix()
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            unparsed[name] = type(exc).__name__
            continue
        kind = doc.get("artifact_type") if isinstance(doc, dict) else None
        if not isinstance(kind, str) or kind not in TYPES:
            continue
        entry = {"artifact_type": kind,
                 "validate": [f.as_dict() for f in validate_artifact(doc, Vocabulary(), strict=True).findings]}
        if kind == "measurement-spec":
            entry["review"] = review.draft(doc)
        files[name] = entry
    counts = collections.Counter(e["artifact_type"] for e in files.values())
    return {"format": "hep-measurement-snapshot/1", "counts": dict(sorted(counts.items())), "files": files, "unparsed": unparsed}


def compare(reference: dict, candidate: dict) -> dict:
    a, b = reference["files"], candidate["files"]
    changed = [n for n in a if n in b and a[n] != b[n]]
    unparsed = sorted(set(reference["unparsed"].items()) ^ set(candidate["unparsed"].items()))
    missing, added = sorted(set(a) - set(b)), sorted(set(b) - set(a))
    return {"status": "different" if changed or missing or unparsed else "identical", "compared": len(set(a) & set(b)),
            "changed": changed, "missing": missing, "added": added, "unparsed_changes": unparsed}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("record")
    r.add_argument("--root", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("compare")
    c.add_argument("reference", type=Path)
    c.add_argument("candidate", type=Path)
    args = ap.parse_args()
    if args.command == "record":
        doc = record(args.root)
        text = json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
        args.out.write_text(text, encoding="utf-8")
        print(json.dumps({"counts": doc["counts"], "unparsed": len(doc["unparsed"]),
                          "sha256": hashlib.sha256(text.encode()).hexdigest()}))
        return 0
    result = compare(*(json.loads(p.read_text(encoding="utf-8")) for p in (args.reference, args.candidate)))
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0 if result["status"] == "identical" else 1


if __name__ == "__main__":
    sys.exit(main())

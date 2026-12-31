"""Runs of train_bdt.py without the new keys, parent against lane B2: byte-identical except for the added fields. SYNTHETIC data.

Usage: compare_with_parent.py PARENT CHANGED REPORT.json [JOBS] [ONLY]     (plugin roots)

The cases, faults and pairs of faults are those of step S2 (../../s2/compare_outputs.py). Before the comparison the additions
listed here, and nothing else, are taken out of the changed output after a check of their values.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "s2"))
import compare_outputs as cases  # noqa: E402

TYPES = {"text", "integer", "float64", "mixed"}
REASONS = (("Choose resample, abs-train-signed-eval or drop",
            "Choose abs-train-signed-eval or drop, or remove them locally first (hep_metrics.cell_resample)"),)
known, taken, warned = cases.differences, {}, []


def count(name):
    taken[name] = taken.get(name, 0) + 1


def without_additions(document):
    folds = document.get("folds")
    if isinstance(folds, dict) and "key_types" in folds:
        types, salts = folds.pop("key_types"), (folds.pop("salt"), folds.pop("validation_salt"))
        assert set(types) == set(folds["key_columns"]) and set(types.values()) <= TYPES and salts == (None, None), (types, salts)
        count("folds")
    if "fold_group_columns" in document:
        assert (document.pop("fold_group_columns"), document.pop("assignment")) == (None, None)
        count("summary")
    if isinstance(document.get("warnings"), list):
        extra = [w for w in document["warnings"] if w.startswith("event-number column")]
        document["warnings"] = [w for w in document["warnings"] if w not in extra]
        warned.extend(extra)
    if "reason" in document:
        for now, before in REASONS:
            document["reason"] = document["reason"].replace(now, before)


def cleaned(result):
    result = dict(result)
    for name in ("stdout", "file run_summary.json"):
        try:
            document = json.loads(result.get(name, b""))
        except ValueError:
            continue
        end = b"\n" if result[name].endswith(b"\n") else b""
        assert json.dumps(document, indent=1).encode() + end == result[name], "another layout"
        without_additions(document)
        result[name] = json.dumps(document, indent=1).encode() + end
    if "stderr" in result:  # the choices in the usage text of argparse
        result["stderr"] = b" ".join(result["stderr"].replace(b",resample", b"").replace(b", 'resample'", b"").replace(b", resample", b"").split())
    if "stdout" in result and b"invalid choice" in result["stdout"]:
        result["stdout"] = result["stdout"].replace(b", 'resample'", b"").replace(b", resample", b"")
    return result


def without_summary_hash(result):
    """The ml-artifact names the hash of run_summary.json, which the added fields change."""
    if "artifact" not in result or "file run_summary.json" not in result:
        return result
    digest = hashlib.sha256(result["file run_summary.json"]).hexdigest().encode()
    assert digest in result["artifact"]
    return {**result, "artifact": result["artifact"].replace(digest, b"<hash of the run summary>")}


def differences(first, second):
    first, second = without_summary_hash(first), without_summary_hash(second)
    if "stderr" in first:
        first = {**first, "stderr": b" ".join(first["stderr"].split())}
    return known(first, cleaned(second))


def main():
    parent, changed, report = (Path(a).resolve() for a in sys.argv[1:4])
    jobs, only = int(sys.argv[4]) if len(sys.argv) > 4 else 4, sys.argv[5] if len(sys.argv) > 5 else ""
    os.environ.update({k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")})
    cases.differences = differences
    runs = cases.compare(parent, changed, {k: v for k, v in cases.all_cases().items() if only in k}, jobs)
    pairs = {"different": []} if only else cases.compare_fault_pairs(parent, changed)
    different = {k: r["differences"] for k, r in runs.items() if r["differences"]}
    out = {"ok": not different and not pairs["different"], "runs": len(runs), "with_model": sum(r["exit_code"] == 0 for r in runs.values()),
           "different": different, "fault_pairs": pairs, "additions_taken_out": taken, "added_warnings": sorted(set(warned))}
    report.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1)[:8000])
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

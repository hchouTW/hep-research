"""Runs of train_bdt.py without working_point_bins, parent against lane B1: byte-identical except for the added fields. SYNTHETIC data.

Usage: compare_with_parent.py PARENT CHANGED REPORT.json [JOBS] [ONLY]     (plugin roots)

The cases, faults and pairs of faults are those of step S2 (../../s2/compare_outputs.py). Before the comparison the fields listed
here, and nothing else, are taken out of the output on stdout; every output file must be identical as it is.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "s2"))
import compare_outputs as cases  # noqa: E402

ADDED = ("signal_efficiency_status", "signal_efficiency_uncertainty_fixed_cut", "signal_fraction_at_cut",
         "background_efficiency_uncertainty_fixed_cut", "background_efficiency_uncertainty_chosen_cut", "background_rejection",
         "entries", "statistics", "limitations")
known, taken = cases.differences, {"rows": 0, "definitions": 0}


def cleaned(result):
    try:
        document = json.loads(result.get("stdout", b""))
    except ValueError:
        return result
    end = b"\n" if result["stdout"].endswith(b"\n") else b""
    assert json.dumps(document, indent=1).encode() + end == result["stdout"], "another layout"
    points = document.get("working_points") or []
    for one in points:
        assert tuple(one)[-len(ADDED):] == ADDED, tuple(one)
        for name in ADDED:
            del one[name]
        taken["rows"] += 1
    if points:
        del document["working_point_definition"]
        taken["definitions"] += 1
    return {**result, "stdout": json.dumps(document, indent=1).encode() + end}


def main():
    parent, changed, report = (Path(a).resolve() for a in sys.argv[1:4])
    jobs, only = int(sys.argv[4]) if len(sys.argv) > 4 else 4, sys.argv[5] if len(sys.argv) > 5 else ""
    os.environ.update({k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")})
    cases.differences = lambda first, second: known(first, cleaned(second))
    runs = cases.compare(parent, changed, {k: v for k, v in cases.all_cases().items() if only in k}, jobs)
    pairs = {"different": []} if only else cases.compare_fault_pairs(parent, changed)
    different = {k: r["differences"] for k, r in runs.items() if r["differences"]}
    out = {"ok": not different and not pairs["different"] and taken["rows"] > 0, "runs": len(runs),
           "with_model": sum(r["exit_code"] == 0 for r in runs.values()), "different": different, "fault_pairs": pairs, "additions_taken_out": taken}
    report.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1)[:8000])
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

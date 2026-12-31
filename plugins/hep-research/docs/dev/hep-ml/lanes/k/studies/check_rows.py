#!/usr/bin/env python3
"""Applies the conditions of card.md to the reports of acceptance_study.py and decision_study.py. Usage: check_rows.py FOLDER [--out FILE]; exit 1 when a row is not met."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from scipy import stats


def row(name, met, numbers):
    return {"row": name, "met": bool(met), "numbers": numbers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    reports = {p.stem: json.loads(p.read_text()) for p in sorted(args.folder.rglob("*-3*.json"))}

    def facts(r):
        return {"verdict": r["verdict"], "reason": r["reason"], "runs": r["series"]["null"]["runs"], "seconds": round(r["seconds"]),
                **{n: [round(s[k], 3) for k in ("mean_z", "standard_error", "spread")] for n, s in r["series"].items()}, "tests": r["tests"]}

    rows = []
    v1, v2, v3 = reports["valid-30101"], reports["pooled-30102"], reports["folds-30103"]
    rows.append(row("V1", v1["tests"] and v1["tests"]["p_uniform"] >= 0.01 and v1["verdict"] == "passed" and v1["series"]["reference"]["runs"] >= 500, facts(v1)))
    rows.append(row("V2", (v2["verdict"], v2["reason"]) == ("inconclusive", "fold-offset"), facts(v2)))
    rows.append(row("V3", v3["tests"] and v3["tests"]["p_uniform"] >= 0.01 and v3["verdict"] == "passed", facts(v3)))
    repeated = [r for name, r in reports.items() if name.startswith("valid-31")]
    outcomes = Counter(f"{r['verdict']}, {r['reason']}" for r in repeated)
    rows.append(row("V4", len(repeated) == 40 and sum(r["verdict"] == "failed" for r in repeated) <= 3, dict(outcomes)))
    fits = [json.loads(p.read_text()) for p in sorted(args.folder.rglob("decision*.json"))]
    outcomes = sum((Counter(f["outcomes"]) for f in fits), Counter())
    rows.append(row("V5", sum(outcomes.values()) == 400 and sum(n for name, n in outcomes.items() if name.startswith("failed")) <= 11, dict(outcomes)))
    turn_on = reports["turn-on-30104"]
    rows.append(row("F", (turn_on["verdict"], turn_on["reason"]) == ("inconclusive", "background-model"), facts(turn_on)))
    sculpted = reports["sculpting-30105"]
    small, runs = round(sculpted["tests"]["share_of_p_below_0.05"] * 100), sculpted["series"]["null"]["runs"]
    limit = float(stats.beta.ppf(0.01, small, runs - small + 1))
    rows.append(row("S", (sculpted["verdict"], sculpted["reason"]) == ("failed", "sculpting") and limit > 0.05, {**facts(sculpted), "lower_limit": limit}))
    found = reports["sensitivity-30106"]["injection"]
    medians = [(p["fraction"], p["z_before"]["median"], p["z_after"]["median"]) for p in found["points"]]
    useful = found["smallest_useful_fraction"]
    rows.append(row("N", all(a[2] < b[2] for a, b in zip(medians, medians[1:])) and useful in [m[0] for m in medians[1:]]
                    and all(m[2] > m[1] for m in medians if m[0] >= useful), {"fraction, before, after": medians, "smallest_useful_fraction": useful}))
    unfolded = reports["no-folds-30107"]
    rows.append(row("K", (unfolded["verdict"], unfolded["reason"]) == ("failed", "no-k-folding"), facts(unfolded)))
    points = {p["amount"]: p for p in reports["stress-30108"]["correlation_stress"]["points"]}
    rows.append(row("T", points[0.5]["found"] and points[1.0]["found"] and points[0.2]["mean_calibrated_z"] < points[0.5]["mean_calibrated_z"] < points[1.0]["mean_calibrated_z"],
                    {str(a): [round(p["mean_calibrated_z"], 3), p["found"]] for a, p in points.items()}))
    text = json.dumps({"not_met": [r["row"] for r in rows if not r["met"]], "rows": rows}, indent=1)
    if args.out:
        args.out.write_text(text + "\n")
    print(text)
    return 1 if any(not r["met"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())

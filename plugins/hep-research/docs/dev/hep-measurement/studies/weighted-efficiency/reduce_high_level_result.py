#!/usr/bin/env python3
"""Reduce the full result of max_weight_high_level_study.py to the size kept in the repository.

Sets A, B and C keep every point. Set D (2160 points) keeps, per number of events, weight power and population, the largest miss
over the twelve mean numbers of rare events. `at_0.95` compares both forms of the interval at the level 0.95 for a separate
decision; its widths are computed here, after the study, at the expected numbers of events of sets A and D.

Run: reduce_high_level_result.py FULL_RESULT.json OUTPUT.json
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import max_weight_high_level_study as study  # noqa: E402

ENDS = ("two_sided", "below", "above")


def label(miss):
    return f"{miss['level']} {'wider' if miss['wider'] else 'plain'}"


def rounded(values):
    return [float(f"{v:.4g}") for v in values]


def largest(rows):
    """Largest misses [two-sided, below, above] over the rows, for each level and form."""
    found = {}
    for row in rows:
        for miss in row["misses"]:
            old = found.get(label(miss), [0.0] * 3)
            found[label(miss)] = [max(a, miss[end]) for a, end in zip(old, ENDS)]
    return {key: rounded(values) for key, values in found.items()}


def width_ratio(point, level=0.95):
    top = point["top"]
    numbers = [(q * point["events"], w / top, passes) for q, w, passes in point["cells"]]
    sums = tuple((sum(m * u for m, u, p in numbers if p is side), sum(m * u * u for m, u, p in numbers if p is side))
                 for side in (True, False))
    plain, wider = (study.limits(sums, (1 - level) / 2, shifted) for shifted in (False, True))
    return (wider[1] - wider[0]) / (plain[1] - plain[0])


def compare_at_control(rows, points):
    """Both forms at the level 0.95 by number of events (exact sums of sets A and D)."""
    compared = []
    for events in study.DESIGN["events"] + study.DESIGN["large_events"]:
        chosen = [row for row in rows if row["events"] == events and row["set"] in "AD"]
        ratios = [width_ratio(points[row["index"]]) for row in chosen]
        both = {form: [m["two_sided"] for row in chosen for m in row["misses"] if label(m) == f"0.95 {form}"] for form in ("plain", "wider")}
        found = largest(chosen)
        compared.append({"events": events, "points": len(chosen), "plain": found["0.95 plain"], "wider": found["0.95 wider"],
                         "points_below_level": {form: sum(m > 1 - 0.95 for m in misses) for form, misses in both.items()},
                         "width_ratio": dict(zip(("median", "largest"), rounded([np.median(ratios), max(ratios)])))})
    return compared


def main():
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    record = json.loads(source.read_text(encoding="utf-8"))
    rows, points = record.pop("points"), study.points()
    record["reduced_from_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    record["order_of_misses"] = list(ENDS)
    record["at_0.95"] = compare_at_control(rows, points)
    record["points"] = [{**{key: row[key] for key in ("index", "set", "name", "events")}, "misses": largest([row])}
                        for row in rows if row["set"] != "D"]
    groups = {}
    for row in rows:
        if row["set"] == "D":
            groups.setdefault((row["events"], row["name"].rsplit(", mean", 1)[0]), []).append(row)
    record["groups"] = [{"set": "D", "name": name, "events": events, "points": len(chosen), "largest_misses": largest(chosen)}
                        for (events, name), chosen in groups.items()]
    text = json.dumps(record, indent=None, separators=(", ", ": "))
    for key in ('{"index"', '{"set": "D"', '{"level"', '{"events"'):
        text = text.replace(key, "\n " + key)
    target.write_text(text.replace(" \n", "\n") + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

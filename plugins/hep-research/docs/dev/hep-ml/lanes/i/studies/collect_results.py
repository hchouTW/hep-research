"""Adds the toys of acceptance_study.py and applies the conditions of the card. Usage: collect_results.py FOLDER OUT.json
The cases p-values, closed-forms and floors may be missing; they are then listed as not run."""
import json
import sys
from pathlib import Path

import numpy as np

NULLS = {"plain-A": (200, 19), "plain-B": (200, 19), "few-rows-B": (400, 33), "ten-to-one": (400, 33), "cauchy": (400, 33), "rare-and-discrete": (400, 33),
         "groups-A": (400, 33), "groups-B": (400, 33), "few-groups": (400, 33), "same-energies": (400, 33), "many-features": (400, 33),
         "other-spectrum": (200, 19), "trees": (100, 11)}
FAULTS = ("only-correlation", "only-tail", "only-width", "only-zeros")
POWERS = ("shift-A", "width-A", "decorrelate-A", "dropout-B", "tail-loss-A", "shift-B", "groups", "trees")
FAULT_BIN = "energy 4 to 8"


def main():
    toys, seconds = {}, 0.0
    for path in sorted(Path(sys.argv[1]).glob("*.json")):
        part = json.loads(path.read_text())
        toys.setdefault(part["case"], []).extend(part["toys"])
        seconds += part["seconds"]
    rows = []

    def add(name, value, condition, met):
        rows.append({"case": name, "result": value, "condition": condition, "met": bool(met)})

    for name, (number, limit) in NULLS.items():
        found = sum(t["found"] for t in toys[name])
        add(name, f"{found} of {len(toys[name])}", f"at most {limit} of {number}", found <= limit and len(toys[name]) == number)
    for table in toys.get("p-values", [{}])[0]:
        for level in ("0.01", "0.001"):
            draws = 2000 * len(toys["p-values"])
            rate, a = sum(t[table][level] for t in toys["p-values"]) / draws, float(level)
            limit = 1.5 * a + 3 * np.sqrt(1.5 * a / draws)
            add(f"p-values, {table}", round(rate, 6), f"at most {limit:.2g} at {level}", rate <= limit)
    for key in toys.get("closed-forms", [{}])[0]:
        pull = np.array([t[key] for t in toys["closed-forms"]])
        inside = float((abs(pull) <= 1).mean())
        add(f"closed form, {key}", f"{inside:.3f} inside one error, mean {pull.mean():.3f}", "0.60 to 0.76, below 0.2", 0.60 <= inside <= 0.76 and abs(pull.mean()) < 0.2)
    for key in toys.get("floors", [{}])[0]:
        above = np.mean([t[key]["above"] for t in toys["floors"]])
        ratio = np.mean([t[key]["mean"] for t in toys["floors"]]) / np.mean([t[key]["plain"] for t in toys["floors"]])
        add(f"floor, {key}", f"{above:.3f} above the 95% quantile, mean floor over mean distance {ratio:.3f}", "0.02 to 0.09, 0.85 to 1.15", 0.02 <= above <= 0.09 and 0.85 <= ratio <= 1.15)
    local = toys["local-fault"]
    seen, silent = sum(FAULT_BIN in t["cells"] for t in local), sum("all bins" not in t["cells"] for t in local)
    add("local-fault", f"found in the bin {seen}, all bins silent {silent} of {len(local)}", "at least 95 and 90 of 100", seen >= 95 and silent >= 90 and len(local) == 100)
    for name in FAULTS:
        seen = sum(FAULT_BIN in t["cells"] for t in toys[name])
        add(name, f"{seen} of {len(toys[name])}", "at least 90 of 100", seen >= 90 and len(toys[name]) == 100)
    for name in POWERS:
        stated, found = np.mean([t["power"] for t in toys["reported-" + name]]), np.mean([t["found"] for t in toys["detected-" + name]])
        one_sided = name == "trees"
        add(f"power, {name}", f"stated {stated:.3f}, found {found:.3f} of {len(toys['detected-' + name])}", "stated - found at most 0.10" if one_sided else "difference at most 0.10",
            stated - found <= 0.10 and (one_sided or abs(stated - found) <= 0.10))
    wrong = sum(t["verdict"] != "inconclusive" for t in toys["hundred-events"])
    add("hundred-events", f"{wrong} of {len(toys['hundred-events'])} not inconclusive", "0 of 51", wrong == 0 and len(toys["hundred-events"]) == 51)
    for name, number, wanted in (("copied-rows", 50, True), ("discrete-rows", 200, False)):
        right = sum(t["copies"] is wanted for t in toys[name])
        add(name, f"{right} of {len(toys[name])} right", f"{number} of {number}", right == number == len(toys[name]))
    failed = [r["case"] for r in rows if not r["met"]]
    Path(sys.argv[2]).write_text(json.dumps({"rows": rows, "not_met": failed, "not_run": [k for k in ("p-values", "closed-forms", "floors") if k not in toys], "core_hours": round(seconds / 3600, 3)}, indent=1))
    print(json.dumps({"rows": len(rows), "not_met": failed, "core_hours": round(seconds / 3600, 3)}))


if __name__ == "__main__":
    main()

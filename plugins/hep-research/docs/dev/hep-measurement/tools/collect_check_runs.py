"""Collect the run_all_checks records of one or more jobs: collect.py OUT_DIR... ; prints counts and failing ids."""
import collections, glob, json, sys
from pathlib import Path
total = collections.Counter(); failing = set(); bad = []
for out in sys.argv[1:]:
    for part in sorted(Path(out).iterdir()):
        code = (part / "exit_code").read_text().strip() if (part / "exit_code").exists() else "missing"
        runs = glob.glob(str(part / "run" / "*.json"))
        ends = (part / "record.txt").read_text().count("end ")
        if len(runs) != 1 or ends != 1: bad.append(f"{part.name}: {len(runs)} records, {ends} end lines")
        for r in runs:
            d = json.loads(Path(r).read_text())
            c = collections.Counter(x["status"] for x in d["checks"])
            t = collections.Counter()
            for x in d["checks"]:
                if isinstance(x.get("counts"), dict):
                    t.update({k: v for k, v in x["counts"].items() if isinstance(v, int)})
                if x["status"] not in ("pass", "skip"): failing.add(x["name"])
            print(part.name, "exit", code, dict(c), dict(t)); total.update({"checks_" + k: v for k, v in c.items()}); total.update(t)
print("total", dict(total)); print("problems", bad); print("failing", sorted(failing))

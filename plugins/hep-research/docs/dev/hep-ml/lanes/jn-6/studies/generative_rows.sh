#!/bin/bash
# Card row T4: the rows "Null", "Localized fault" and "Low power" of WP-I with the split test of the base. Run in plugins/hep-research:
#   PY=python3 generative_rows.sh FOLDER [PROCESSES]
# The toys, seeds and limits are those of the study of lane I (its card, rows Z1, L1, P2), fixed there before this run.
set -eu
studies=docs/dev/hep-ml/lanes/i/studies
mkdir -p "$1"
for part in "plain-A 200" "plain-B 200" "local-fault 100" "hundred-events 51"; do
  set -- "$1" "${2:-2}" $part
  for ((first = 0; first < $4; first += 20)); do
    echo "$studies/acceptance_study.py $3 $first $((first + 20 < $4 ? first + 20 : $4)) $1/$3.$first.json"
  done
  set -- "$1" "$2"
done | xargs -P "${2:-2}" -L 1 "${PY:-python3}" -B
"${PY:-python3}" -B - "$1" <<'P'
import json, pathlib, sys
toys = {}
for path in sorted(pathlib.Path(sys.argv[1]).glob("*.*.json")):
    part = json.loads(path.read_text())
    toys.setdefault(part["case"], []).extend(part["toys"])
null = {k: [sum(t["found"] for t in toys[k]), len(toys[k])] for k in ("plain-A", "plain-B")}
local = [sum("energy 4 to 8" in t["cells"] for t in toys["local-fault"]), sum("all bins" not in t["cells"] for t in toys["local-fault"]), len(toys["local-fault"])]
low = [sum(t["verdict"] == "inconclusive" for t in toys["hundred-events"]), len(toys["hundred-events"])]
ok = all(n <= 19 and size == 200 for n, size in null.values()) and local[0] >= 95 and local[1] >= 90 and local[2] == 100 and low == [51, 51]
out = {"null_found_of": null, "local_fault_found_silent_of": local, "low_power_inconclusive_of": low, "ok": ok}
pathlib.Path(sys.argv[1], "result.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out))
sys.exit(not ok)
P

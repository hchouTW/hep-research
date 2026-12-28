"""The maintainer's sign-off in the evidence ledger. Called by 1-sign.sh; signs nothing by default.
Usage: sign.py LEDGER --status                               the state of the eight entries
       sign.py LEDGER --need-release                         exit 1 when an S1 entry is not signed or the waiver is not decided
       sign.py LEDGER --only-signatures-since OTHER          exit 1 when more than signatures and the waiver differ
       sign.py LEDGER --sign LOGIN DATE ENTRY [ENTRY ...]    sign these entries; ALL: all eight
       sign.py LEDGER --waiver DATE                          decide that BDT-EVENT-KEY-FORM needs no advisory"""
import json
import os
import re
import sys
from pathlib import Path

P0 = ["BDT-WEIGHT-SCALE", "BDT-ASIMOV-TIED-SCORES", "BDT-EVENT-KEY-FORM", "BDT-KEY-COLUMN-LENGTH", "BDT-KEY-COLUMN-SCALAR", "DOMAIN-SHIFT-CORRELATION-BLIND",
      "DOMAIN-SHIFT-GROUPS-AS-ROWS", "MODEL-COMPARISON-TEST-SAMPLE"]
WAIVED = "BDT-EVENT-KEY-FORM"
DECIDED = "by the maintainer with the sign-off of the hep-ml P0 fixes"


def load(path):
    ledger = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = {e["id"]: e for e in ledger["fixes"]}
    if absent := [name for name in P0 if name not in entries]:
        sys.exit(f"{path} has no entry {absent}")
    return ledger, entries


def save(path, ledger):
    draft = Path(f"{path}.new")
    draft.write_text(json.dumps(ledger, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(draft, path)


def is_waived(entries):
    return entries[WAIVED]["advisory_waiver"]["decided"].endswith(DECIDED)


def unsigned_text(path):
    ledger, entries = load(path)
    for name in P0:
        entries[name].pop("review", None)
    entries[WAIVED]["advisory_waiver"]["decided"] = ""
    return ledger


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    path, mode, rest = argv[0], argv[1], argv[2:]
    if mode == "--only-signatures-since" and len(rest) == 1:
        return 0 if unsigned_text(path) == unsigned_text(rest[0]) else 1
    ledger, entries = load(path)
    if mode == "--status" and not rest:
        for name in P0:
            print(f"  {entries[name]['severity']}  {name}: {'signed ' + entries[name]['review']['date'] if entries[name].get('review') else 'not signed'}")
        print(f"  advisory waiver of {WAIVED}: {'decided' if is_waived(entries) else 'not decided'}")
    elif mode == "--need-release" and not rest:
        missing = [name for name in P0 if entries[name]["severity"] == "S1" and not entries[name].get("review")]
        if missing:
            print(f"Missing: the signature of the S1 entries {', '.join(missing)}. Command:  1-sign.sh CHECKOUT LOGIN {' '.join(missing)}")
        if not is_waived(entries):
            print(f"Missing: the decision that {WAIVED} needs no advisory. Command:  1-sign.sh CHECKOUT --waiver")
        return 1 if missing or not is_waived(entries) else 0
    elif mode == "--waiver" and len(rest) == 1:
        if not is_waived(entries):
            entries[WAIVED]["advisory_waiver"]["decided"] = f"{rest[0]}, {DECIDED}"
            save(path, ledger)
    elif mode == "--sign" and len(rest) >= 3:
        login, day, names = rest[0], rest[1], P0 if rest[2:] == ["ALL"] else rest[2:]
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", login):
            sys.exit(f"{login!r} is no GitHub login")
        if unknown := [name for name in names if name not in P0]:
            sys.exit(f"not one of the eight entries: {unknown}")
        for name in names:
            e = entries[name]
            if not e.get("review"):
                e["review"] = {"by": f"maintainer ({login})", "date": day,
                               "scope": f"whole entry; {e['severity']}, {e['correctness']} {e['discrimination']}, accepted as recorded with the stated gaps"}
        save(path, ledger)
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

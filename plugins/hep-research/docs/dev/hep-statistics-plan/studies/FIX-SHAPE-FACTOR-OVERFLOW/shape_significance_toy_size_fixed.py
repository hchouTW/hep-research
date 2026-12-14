"""FIX-SHAPE-FACTOR-OVERFLOW study shape_significance_toy_size_fixed: the T2-F3 study shape_significance_toy_size2
(size of the toy p-value of likelihood_limits.py shape-significance, end to end through the tool) rerun on the fixed
tool with new seeds; rules in shape_significance_toy_size_fixed.prereg.json. size_study_common.py is a byte copy of
the T2-F3 file at hepstats/t2-f3 c69e34ca4 (last changed in d392976cc, the per-run crash tally). Development record
(source repository only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (login node)

The verdict is the T2-F3 size verdict plus the preregistered defect check: no run of any configuration crashed
(<config>_crashed == 0). A crash still counts as a rejection in the size rows (ruling 2026-12-14 (a)).
All inputs SYNTHETIC.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import size_study_common as common  # noqa: E402

run = common.run_shape_toys


def verdict(prereg: dict, merged: dict) -> dict:
    """The size verdict of size_study_common, then the crash check: fail if any configuration has a crashed run."""
    res = common.verdict(prereg, merged)
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    crashes = {c["name"]: counts.get(f"{c['name']}_crashed", 0) for c in prereg["configurations"]}
    res["crash_check"] = {"crashed": crashes, "expected": 0, "pass": not any(crashes.values())}
    res["size_verdict"] = res["verdict"]
    if res["verdict"] == "pass" and any(crashes.values()):
        res["verdict"] = "fail"
    return res


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="FIX-SHAPE-FACTOR-OVERFLOW shape-significance size study")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    args = ap.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.cmd == "run":
        if not 0 <= args.start < args.stop <= prereg["items"]:
            print(f"range [{args.start}, {args.stop}) outside the {prereg['items']} items", file=sys.stderr)
            return 2
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    res = verdict(prereg, json.loads(Path(args.merged).read_text(encoding="utf-8")))
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

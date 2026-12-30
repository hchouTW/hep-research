#!/usr/bin/env python3
"""The run plan of E-R2 (protocol, section 4): which review runs when, in which arm.

  er2_plan.py --private EVAL_DIR/private --secret SECRET.json --out DIR [--both-arm-defects 8]

EVAL_DIR/private holds the built instances: the kind of each comes from its gold file, the source from its build.json. SECRET.json: {"seed": ...} of the author folder;
it is read from the file, never from the command line. Written: DIR/plan-A.json and DIR/plan-B.json for run_trials.py (both marked
`held_out`, so the runner refuses an open network), and DIR/order.json, the launch order of both arms with a round number.

Arm B runs every instance in each of three rounds. Arm A runs the controls, the missing-input instances and the drawn defect
instances (injected ones only) in two of the three; the round it sits out is spread evenly and drawn. Within a round
instances are shuffled, and an instance that both arms run gets its two reviews next to each other, in a drawn order.
plan-A.json shows which instances are left out of arm A, and those are all defects: it belongs to the author until the reveal
and is given to the launcher, not to the developer.
Exit codes: 0 ok; 2 bad input.
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from adjudicate import instance_kind  # noqa: E402
from e0.common import OK, InputError, check_id, emit, load_json, main_guard, sha256_file, write_json  # noqa: E402

ROUNDS = 3


def make(instances: list, seed: str, shared: int) -> list:
    rng = random.Random(f"{seed}:plan")
    inst = sorted(instances, key=lambda e: e["id"])
    injected = [e["id"] for e in inst if e["kind"] == "defect" and e["source"] == "SP1"]
    if len(injected) < shared:
        raise InputError(f"{len(injected)} injected defect instances, {shared} wanted in both arms")
    both = [e["id"] for e in inst if e["kind"] != "defect"] + rng.sample(injected, shared)
    rng.shuffle(both)
    idle = {i: k % ROUNDS + 1 for k, i in enumerate(both)}
    order, done = [], dict.fromkeys(both, 0)
    for r in range(1, ROUNDS + 1):
        ids = [e["id"] for e in inst]
        rng.shuffle(ids)
        for i in ids:
            now = [{"round": r, "arm": "B", "case": i, "trial": r}]
            if i in idle and idle[i] != r:
                done[i] += 1
                now.append({"round": r, "arm": "A", "case": i, "trial": done[i]})
                rng.shuffle(now)
            order += now
    return order


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("--private", "--secret", "--out"):
        ap.add_argument(n, required=True)
    ap.add_argument("--both-arm-defects", type=int, default=8)
    a = ap.parse_args(argv)
    inst = [{"id": check_id(f.parent.name, "instance"), "kind": instance_kind(Path(a.private), f.parent.name)[0], "source": load_json(f, "build record")["source"]}
            for f in sorted(Path(a.private).glob("*/build.json"))]
    seed = str(load_json(a.secret, "secret")["seed"])
    if len(seed) < 32:
        raise InputError("the seed is shorter than 128 bits")
    order, out = make(inst, seed, a.both_arm_defects), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "order.json", {"held_out": True, "order": order})
    for arm in "AB":
        write_json(out / f"plan-{arm}.json", {"held_out": True, "plan": [{"case": e["case"], "trial": e["trial"]} for e in order if e["arm"] == arm]})
    return emit({"status": "ok", "trials": {arm: sum(e["arm"] == arm for e in order) for arm in "AB"},
                 "sha256": {f: sha256_file(out / f) for f in ("order.json", "plan-A.json", "plan-B.json")}}, OK)


if __name__ == "__main__":
    sys.exit(main())

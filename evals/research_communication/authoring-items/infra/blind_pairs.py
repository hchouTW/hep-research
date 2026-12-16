#!/usr/bin/env python3
"""Blind-pair draw for the user's sanity check (round 3 item 4; frozen protocol pq-ew §9).

  blind_pairs.py draw --eligible ELIGIBLE.json --seed S --out PAIRS.json [--n 8] [--rounds 1,2,3]
                      [--remaining REMAINING.json]
                      [--outputs DIR --cases-root DIR --pairs-out DIR --key-dir DIR [--pair-seed S2]]

The draw, fixed by the protocol: rng = random.Random(S); E = sorted ids of ELIGIBLE.json {"cases": [ids]} (only those
also in REMAINING.json {"cases": [ids]} when given: the cases left after the ceiling check); cases = rng.sample(E, n);
then for each case in that order round = rng.choice(rounds). Written to PAIRS.json as {"pairs": [{"case", "round"}],
"seed", "n", "rounds", "eligible_sha256", "remaining_sha256", "eligible_count", "rule"}. With --outputs and the other
pair options, the normaliser's pair mode (normalise.py pairs, its seed --pair-seed, default S) then runs on those
pairs and its result is passed through. Prints status and counts only (never the drawn ids: PAIRS.json holds them).
Exit codes: 0 ok; 1 pairs need manual review (normaliser); 2 bad input (fewer eligible cases than n); 3 a run is
missing (normaliser).
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.common import OK, InputError, check_id, emit, load_json, main_guard, sha256_file, write_json  # noqa: E402

HERE = Path(__file__).resolve().parent


def ids_of(path, what: str) -> list:
    doc = load_json(path, what)
    if not isinstance(doc, dict) or not isinstance(doc.get("cases"), list):
        raise InputError(f"{what} must be {{\"cases\": [ids]}}")
    ids = [check_id(c, f"{what} case") for c in doc["cases"]]
    if len(set(ids)) != len(ids):
        raise InputError(f"{what} lists a case twice")
    return ids


def draw(eligible: list, n: int, rounds: list, seed: int) -> list:
    rng = random.Random(seed)
    pool = sorted(eligible)
    if len(pool) < n:
        raise InputError(f"{len(pool)} eligible cases, {n} needed")
    cases = rng.sample(pool, n)
    return [{"case": c, "round": rng.choice(rounds)} for c in cases]


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draw")
    d.add_argument("--eligible", required=True)
    d.add_argument("--remaining", default=None)
    d.add_argument("--seed", type=int, required=True)
    d.add_argument("--n", type=int, default=8)
    d.add_argument("--rounds", default="1,2,3")
    d.add_argument("--out", required=True)
    for n in ("--outputs", "--cases-root", "--pairs-out", "--key-dir"):
        d.add_argument(n, default=None)
    d.add_argument("--pair-seed", type=int, default=None)
    a = ap.parse_args(argv)
    if a.n < 1:
        raise InputError("--n must be at least 1")
    try:
        rounds = [int(x) for x in a.rounds.split(",") if x.strip()]
    except ValueError:
        raise InputError("--rounds must be integers") from None
    if not rounds or any(r < 1 for r in rounds) or len(set(rounds)) != len(rounds):
        raise InputError("--rounds must be distinct integers >= 1")
    eligible = ids_of(a.eligible, "eligible list")
    pool = eligible
    if a.remaining:
        remaining = set(ids_of(a.remaining, "remaining list"))
        pool = [c for c in eligible if c in remaining]
    pairs = draw(pool, a.n, rounds, a.seed)
    write_json(a.out, {"pairs": pairs, "seed": a.seed, "n": a.n, "rounds": rounds, "eligible_count": len(pool),
                       "eligible_sha256": sha256_file(a.eligible),
                       "remaining_sha256": sha256_file(a.remaining) if a.remaining else None,
                       "rule": "rng = random.Random(seed); cases = rng.sample(sorted(eligible & remaining), n); "
                               "for each case in order round = rng.choice(rounds)"})
    pair_opts = [a.outputs, a.cases_root, a.pairs_out, a.key_dir]
    if not any(pair_opts):
        return emit({"status": "ok", "pairs": len(pairs), "eligible": len(pool), "out": a.out}, OK)
    if not all(pair_opts):
        raise InputError("the pair step needs --outputs, --cases-root, --pairs-out and --key-dir")
    seed2 = a.seed if a.pair_seed is None else a.pair_seed
    p = subprocess.run([sys.executable, "-B", str(HERE / "normalise.py"), "pairs", "--outputs", a.outputs,
                        "--cases-root", a.cases_root, "--pairs", a.out, "--seed", str(seed2), "--out", a.pairs_out,
                        "--key-dir", a.key_dir], capture_output=True, text=True)
    try:
        res = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        res = {"status": "error", "stderr_tail": p.stderr[-500:]}
    return emit({"status": res.get("status"), "pairs": len(pairs), "eligible": len(pool), "out": a.out,
                 "pair_seed": seed2, "normaliser": res}, p.returncode)


if __name__ == "__main__":
    sys.exit(main())

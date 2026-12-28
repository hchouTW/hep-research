"""Stability of the search of examples/trigger-streaming-reduction: 24 repetitions with the seeds 7350000 + 2 i (optimization) and 7350001 + 2 i (evaluation).
No gate seed. SYNTHETIC. About a minute with 8 processes.
Usage: python3 trigger-streaming-reduction_search_stability.py > trigger-streaming-reduction_search_stability.json"""
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN / "tests" / "examples"))
from test_trigger_streaming_reduction import run  # noqa: E402

PRESCALE, REPETITIONS = 396, 24


def repeated_search(repetition: int) -> dict:
    run.SEEDS.update(optimization=7_350_000 + 2 * repetition, evaluation=7_350_001 + 2 * repetition)
    with tempfile.TemporaryDirectory() as folder:
        found = run.search(Path(folder), PRESCALE)
        chosen, holds, use = found["chosen"]["design"], True, []
        for name, (shift, must_hold) in {"nominal": ({}, True), **run.VARIATIONS}.items():
            if must_hold:
                judged = run.judge(Path(folder), name, chosen["threshold_gev"], chosen["content"], PRESCALE, **shift)
                use += [budget["used"] / budget["allowed"] for column in judged["report"]["columns"] for budget in column["stages"][0]["budget"].values()]
                holds = holds and judged["report"]["ok"] and judged["efficiency"] >= run.MINIMUM_EFFICIENCY
    return {**chosen, "feasible": found["feasible"], "optimism": found["optimism"]["value"], "optimism_uncertainty": found["optimism"]["uncertainty"],
            "variations_hold": holds, "largest_use_of_the_allowed_value": max(use)}


def main() -> None:
    with ProcessPoolExecutor(8) as pool:
        rows = list(pool.map(repeated_search, range(REPETITIONS)))
    optimism = np.array([row["optimism"] for row in rows])
    print(json.dumps({"optimism_mean": optimism.mean(), "optimism_spread": optimism.std(ddof=1),
                      "optimism_uncertainty_reported": np.mean([row["optimism_uncertainty"] for row in rows]), "repetitions": rows}, indent=1))


if __name__ == "__main__":
    main()

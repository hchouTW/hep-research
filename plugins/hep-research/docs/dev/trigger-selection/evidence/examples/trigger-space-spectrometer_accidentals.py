"""Accidental coincidences of simulated hits in examples/trigger-space-spectrometer against the expected rates and the estimate from delayed planes:
16 streams in each of three orbit bins, seeds [90210030, bin, i]. No gate seed. SYNTHETIC. About a minute with 8 processes; OMP_NUM_THREADS=1.
Usage: python3 trigger-space-spectrometer_accidentals.py > trigger-space-spectrometer_accidentals.json"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from tests.examples.test_trigger_space_spectrometer_closure import load_example  # noqa: E402

SECONDS = {0: 10.0, 3: 30.0, 9: 600.0}                            # of each stream, by orbit bin
STREAMS = 16


def measured(task: tuple) -> list:
    orbit_bin, i = task
    found = load_example().independence_test(np.random.default_rng([90210030, orbit_bin, i]), orbit_bin, SECONDS[orbit_bin])
    return [found["accidentals_observed_hz"], found["accidentals_from_delayed_planes_hz"]]


if __name__ == "__main__":
    report = {}
    with ProcessPoolExecutor(8) as pool:
        for c in SECONDS:
            values = np.array(list(pool.map(measured, [(c, i) for i in range(STREAMS)])))
            (observed, delayed), errors = values.mean(axis=0), values.std(axis=0, ddof=1) / np.sqrt(STREAMS)
            expected = load_example().expected_accidentals(c)
            report[load_example().BIN_IDS[c]] = {
                "observed_hz": observed, "observed_error_hz": errors[0], "from_delayed_planes_hz": delayed, "from_delayed_planes_error_hz": errors[1],
                "expected_hz": {**expected, "sum": sum(expected.values())}, "rate_in_the_event_samples_hz": load_example().ACCIDENTAL_HZ[c]}
    print(json.dumps(report, indent=1))

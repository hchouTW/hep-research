"""The gain of the joint design against sequential designs with other first steps, in examples/trigger-collider-two-level: 30 whole studies, seeds 650300 to
650329. They are the last column of the table of first steps in the README of the example. No gate seed is used.

Usage: python3 trigger-collider-two-level_first_steps.py     about 2 minutes with 2 processes; writes the .json file beside this script

The optimizer's search for events that two samples share is left out here, as in trigger-collider-two-level_design_ensemble.py."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest import mock

import numpy as np

PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN / "examples" / "trigger-collider-two-level"))
import run  # noqa: E402

SEEDS = range(650300, 650330)


def gain_with_the_rule_for_met_only(found):
    """First step for signal events above 30 and 168 GeV, with the plateau rule for met only: no lepton threshold of the list permits a cut of 30 GeV."""
    make_cuts = run.offline_cuts

    def cuts(turn_on, values, *, plateau=True):
        first_step = isinstance(values["lepton"], float)              # the second step has free cuts
        return [cut if cut["id"] == "met" or not first_step else free
                for cut, free in zip(make_cuts(turn_on, values, plateau=plateau), make_cuts(turn_on, values, plateau=False), strict=True)]
    with mock.patch.object(run, "offline_cuts", cuts):
        design = run.sequential_search(found["samples"], found["l1"], found["turn_on"], (30.0, 168.0), plateau=True)["design"]
    return run.compare(found["work"], found["joint"], design)["gain"]


def study(seed):
    """Gain of the joint design for every first step, by the names of the rows."""
    with mock.patch.object(run.optimizer, "identify_events", lambda samples: []):
        found = run.design_study(seed)
        gains = {"30, 100 GeV (this study), no": found["comparison"]["gain"]}
        for row, met in zip(run.other_acceptances(found), (*run.OTHER_MET_ACCEPTANCES, None, None), strict=True):
            name = "cuts of the joint design" if met is None else f"30, {met:g} GeV"
            gains[f"{name}, {'yes' if row['plateau_rule_in_first_step'] else 'no'}"] = row["gain"]
        gains["30, 168 GeV, for met only"] = gain_with_the_rule_for_met_only(found)
    return {"seed": seed, "gains": gains}


def summary(rows):
    out = {}
    for name in rows[0]["gains"]:
        gain = np.array([r["gains"][name] for r in rows])
        out[name] = {"mean": gain.mean(), "uncertainty_of_the_mean": gain.std(ddof=1) / np.sqrt(len(gain)),
                     "studies_with_gain_zero": int((np.abs(gain) < 1e-9).sum())}
    return out


def main() -> int:
    with ProcessPoolExecutor(2) as pool:
        rows = list(pool.map(study, SEEDS))
    record = {"status": ["synthetic"], "names": "acceptance of the first step (lepton, met), plateau rule there", "first_steps": summary(rows), "studies": rows}
    Path(__file__).with_suffix(".json").write_text(json.dumps(run.plain(record), indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

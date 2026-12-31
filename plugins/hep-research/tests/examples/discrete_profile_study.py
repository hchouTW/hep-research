"""The committed discrete-profiling study (examples/stats-benchmarks/discrete-profile), reproduced for one true background:
used by test_discrete_profile_study_*.py, one module per background (slow tier, one interval fit after the other in each
row, so a row cannot be divided)."""
import copy
import json
import os
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
REASON = "slow (four rows of the 300-toy study: about 12 minutes on two cores): set HEP_SLOW_TESTS=1"
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))
import discrete_profile as dp  # noqa: E402


def check_truth(case, truth):
    """The rows run in parallel (seeds depend on the row only). The fits are Nelder-Mead/BFGS, whose last digits
    differ between platforms and can flip a toy that sits on an interval edge, so the comparison is per row: coverage
    within 2 percentage points (6 of 300 toys), mean mu-hat within 0.01, bias within 0.05 of the spread, failures
    within 2, and every verdict identical. On the platform that wrote the output the numbers agree exactly. The coverage
    verdict depends on the number of envelope rows in the study, so it is taken with the committed rows of the other
    backgrounds beside the new ones."""
    committed = json.loads((PLUGIN / "examples" / "stats-benchmarks" / "discrete-profile" / "output"
                            / "results.json").read_text())
    rerun = dp.study(300, committed["seed"], workers=max(1, min(4, os.cpu_count() or 1)), truths=(truth,))["rows"]
    case.assertEqual(len(rerun), 4)
    fresh = {(r["truth"], r["mu_true"], r["procedure"]): r for r in rerun}
    case.assertEqual(len(fresh), 4)
    rows = [fresh.get((r["truth"], r["mu_true"], r["procedure"]), copy.deepcopy(r)) for r in committed["rows"]]
    dp.classify(rows)
    compared = 0
    for a, b in zip(rows, committed["rows"]):
        key = (b["truth"], b["mu_true"], b["procedure"])
        if b["truth"] != truth:
            continue
        compared += 1
        case.assertIs(a, fresh[key])
        case.assertLessEqual(abs(a["coverage_68"] - b["coverage_68"]), 0.02, key)
        case.assertLessEqual(abs(a["mean_mu_hat"] - b["mean_mu_hat"]), 0.01, key)
        case.assertLessEqual(abs(a["bias_over_spread"] - b["bias_over_spread"]), 0.05, key)
        case.assertLessEqual(abs(a["failed"] - b["failed"]), 2, key)
        case.assertEqual((a["bias_ok"], a["coverage_verdict"]), (b["bias_ok"], b["coverage_verdict"]), key)
    case.assertEqual(compared, 4)

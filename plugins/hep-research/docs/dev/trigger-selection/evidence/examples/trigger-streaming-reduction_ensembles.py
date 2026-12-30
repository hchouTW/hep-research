"""Truth ensembles of examples/trigger-streaming-reduction (registrations.md, section of the example): sigma, planted fault, bias check, false-fail.

Seeds 7310000 + block (nominal), 7320000 + block (weak loss), 7330000 + block (strong loss): 16 blocks of 250 replicas each; 7340000 + block: 16 blocks of
125 gates with binomial counts. No gate seed. SYNTHETIC. About 30 s with 8 processes.
Usage: python3 trigger-streaming-reduction_ensembles.py > trigger-streaming-reduction_ensembles.json"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.stats import norm

PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN / "tests" / "examples"))
import test_trigger_streaming_reduction as example  # noqa: E402
from trigger_closure import Z_BIAS, clopper_pearson, closure_gate  # noqa: E402

THRESHOLD, PRESCALE = 1.65, 396
BLOCKS, REPLICAS_PER_BLOCK, GATES_PER_BLOCK, GATE_REPLICAS = 16, 250, 125, 200
TRUTH, _ = example.run.true_efficiency(THRESHOLD)
SHARES = example.run.bin_shares()
BINS = len(TRUTH)


def replicas_of_block(seed: int, loss: float) -> dict:
    return example.reference_replicas(seed, REPLICAS_PER_BLOCK, THRESHOLD, PRESCALE, loss)


def judged(passed, total) -> dict:
    return closure_gate(passed / total, TRUTH, np.sqrt(TRUTH * (1 - TRUTH) / total), *clopper_pearson(passed, total))


def binomial_gates(seed: int) -> list:
    """For each gate [unreduced fails, injected fails], with counts drawn from the exact law of both estimators."""
    rng, failed = np.random.default_rng(seed), []
    for _ in range(GATES_PER_BLOCK):
        pair = []
        for total in (rng.poisson(example.expected_probes(PRESCALE), (GATE_REPLICAS, BINS)), np.full((GATE_REPLICAS, BINS), example.run.INJECTED_PER_BIN)):
            pair.append(not judged(rng.binomial(total, TRUTH), total)["passed"])
        failed.append(pair)
    return failed


def ensemble_report(pool, first_seed: int, loss: float) -> dict:
    blocks = list(pool.map(replicas_of_block, range(first_seed, first_seed + BLOCKS), [loss] * BLOCKS))
    shifted, left = example.run.true_efficiency(THRESHOLD, loss)
    probes = example.expected_probes(PRESCALE) * left
    shift = (shifted - TRUTH) / np.sqrt(TRUTH * (1 - TRUTH) / probes)
    sigma_check = np.sqrt(SHARES ** 2 @ (shifted * (1 - shifted) / probes + TRUTH * (1 - TRUTH) / example.run.INJECTED_PER_BIN))
    checks = [check for block in blocks for check in block["checks"]]
    report = {"loss_per_interaction": loss, "slices_left": left, "shift_by_bin_in_sigma": shift, "mean_shift": shift.mean(),
              "power_closed_form": norm.cdf(shift.mean() * np.sqrt(GATE_REPLICAS * BINS) - Z_BIAS), "check_difference_expected": SHARES @ (shifted - TRUTH),
              "check_sigma": sigma_check, "check_shift_in_sigma": SHARES @ (shifted - TRUTH) / sigma_check,
              "check_z_spread": np.std([check["z"] for check in checks]),
              "flagged": sum(check["flagged"] for check in checks), "replicas": len(checks)}
    for method in ("unreduced", "injected"):
        passed, total = (np.concatenate([block[method][i] for block in blocks]) for i in (0, 1))
        pulls = (passed / total - TRUTH) / np.sqrt(TRUTH * (1 - TRUTH) / total)
        low, high = clopper_pearson(passed, total)
        per_gate = [judged(passed[i:i + GATE_REPLICAS], total[i:i + GATE_REPLICAS])["passed"] for i in range(0, len(passed), GATE_REPLICAS)]
        spread = pulls.mean(axis=1).std(ddof=1) / np.sqrt(GATE_REPLICAS)
        report[method] = {"mean_pull": pulls.mean(), "mean_pull_error": pulls.mean(axis=1).std() / np.sqrt(len(pulls)), "width": pulls.std(),
                          "largest_correlation": np.abs(np.corrcoef(pulls.T) - np.eye(BINS)).max(), "coverage": ((low <= TRUTH) & (TRUTH <= high)).mean(),
                          "power_from_ensemble": norm.sf((Z_BIAS / np.sqrt(GATE_REPLICAS * BINS) - abs(pulls.mean())) / spread),
                          "gates_failed": per_gate.count(False), "gates": len(per_gate)}
    return report


def main() -> None:
    smallest = np.minimum(example.expected_probes(PRESCALE), example.run.INJECTED_PER_BIN) * np.minimum(TRUTH, 1 - TRUTH)
    with ProcessPoolExecutor(8) as pool:
        report = {"truth": TRUTH, "expected_probes": example.expected_probes(PRESCALE), "smallest_expected_count": smallest.min(),
                  "nominal": ensemble_report(pool, 7_310_000, 0.0), "weak": ensemble_report(pool, 7_320_000, example.WEAK_LOSS),
                  "strong": ensemble_report(pool, 7_330_000, example.STRONG_LOSS)}
        failed = np.array([pair for block in pool.map(binomial_gates, range(7_340_000, 7_340_000 + BLOCKS)) for pair in block])
    report["binomial_gates"] = {"gates": len(failed), "unreduced_failed": failed[:, 0].sum(), "injected_failed": failed[:, 1].sum(),
                                "either_failed": failed.any(axis=1).sum()}
    print(json.dumps(report, indent=1, default=lambda value: value.tolist()))


if __name__ == "__main__":
    main()

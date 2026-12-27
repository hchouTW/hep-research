"""Gate P1 (docs/dev/trigger-selection/registrations.md): time and memory of trigger_selection_optimize.py against the reference kernel, on the
registered 3 x 1e6 SYNTHETIC events. One job, one core, about 9 minutes on a compute node; not part of any test tier.

Usage, from the plugin root: OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 -m tests.skills.hep_detector.trigger_selection_speed_gate [--folder LOCAL_DISK] [--keep-all-events]
The tool leaves out events that no design can accept. With --keep-all-events it keeps them: the registration does not allow fewer events, so both runs must pass.
Prints one JSON object. Exit codes: 0 passed; 1 failed; 3 the node was disturbed (the kernel medians differ by more than 10 %): repeat."""
import argparse
import json
import os
import platform
import sys
import tempfile
from pathlib import Path

import numpy as np

from tests.skills.hep_detector import trigger_selection_gate_inputs as inputs

KERNEL_CALLS, MAX_EVALUATIONS, NEEDED_CANDIDATES, FRONT_CHECKS = 200, 11_000, 10_000, 20
CHECK_GENOMES = ([0.75, 1.0, 1.0, 1.25, 0.75, 1.5, 0, 1], [1.5, 1.25, 1.0, 1.75, 1.0, 1.5, 2, 0], [2.0, 1.5, 1.5, 2.0, 1.5, 1.5, 1, 1])
KEEP_ALL_EVENTS = "import runpy, sys; sys.path.insert(0, sys.argv[2]); from trigger_selection_lib import model; model.read_sample.__defaults__ = (False,); sys.argv = sys.argv[1:2] + sys.argv[3:]; runpy.run_path(sys.argv[0], run_name='__main__')"
GENES = [f"t{i}" for i in range(8)]


def write_problem(samples, folder, search):
    gate = inputs.gate
    names = ("rate", "signal", "background")
    entries = []
    for kind, (x, weight) in zip(names, samples, strict=True):
        extra = {"source_class": "zero-bias", "live_time_s": 1.0} if kind == "rate" else {"process": kind}
        entries.append(inputs.write_sample(folder, {"weight": weight, **{f"x{i}": row for i, row in enumerate(x)}}, id=kind, role="optimization", kind=kind, condition_bin="all", **extra))

    def both(i, j):
        return {"op": "and", "terms": [inputs.cut(f"x{i}", {"gene": f"t{i}"}), inputs.cut(f"x{j}", {"gene": f"t{j}"})]}
    logic = {"single_0": inputs.cut("x0", {"gene": "t0"}), "pair_1_2": both(1, 2), "single_3": inputs.cut("x3", {"gene": "t3"}), "pair_4_5": both(4, 5)}
    # yield = efficiency x rate x 1 s; the registered yield is a scale times the selected sum, so the rate is scale x sum of weights
    rates = {kind: scale * float(weight.sum()) for kind, scale, (_, weight) in zip(names[1:], gate.PERFORMANCE_YIELD_SCALES, samples[1:], strict=True)}
    document = {"problem_id": "speed_gate", "note": "SYNTHETIC gate problem", "condition_bins": [{"id": "all", "prescale_column": "all", "wall_clock_s": 1.0}],
                "prescale_columns": [{"id": "all", "prescales": dict.fromkeys(logic, 1), "budget": {"headroom": 0.0, "rate_hz": gate.PERFORMANCE_RATE_BUDGET}}],
                "prescale_model": "independent-random", "dead_time": {"model": "none"}, "streams": {"main": {"bytes": 1}}, "menu": list(logic),
                "paths": [{"id": p, "logic": tree, "streams": ["main"]} for p, tree in logic.items()],
                "offline": [{"id": f"offline_{i}", "logic": inputs.cut(f"x{i}", {"gene": f"t{i}"})} for i in (6, 7)],
                "search_space": [{"name": f"t{i}", "type": "real", "low": 0.5, "high": 2.0} for i in range(6)]
                + [{"name": f"t{i}", "type": "levels", "levels": list(gate.PERFORMANCE_CUTS)} for i in (6, 7)],
                "processes": [{"id": kind, "kind": kind, "rate_per_live_second": {"all": rate}} for kind, rate in rates.items()],
                "samples": entries, "objective": {"figure_of_merit": "asimov-significance"}, "selection_rule": {"rule": "best-figure-of-merit"}, "search": search}
    path = Path(folder) / f"{search['method']}.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def largest_difference(samples, blocks):
    """Reported OR sum and yields against the kernel sums, with thresholds in float32 or in double precision."""
    gate, worst = inputs.gate, 0.0
    for block in blocks:
        thresholds = [block["design"][name] for name in GENES]
        rounded = gate.evaluate_candidate(samples, thresholds)
        double = []
        for x, weight in samples:
            cut = [row.astype(float) > t for row, t in zip(x, thresholds, strict=True)]
            fired = cut[0] | cut[1] & cut[2] | cut[3] | cut[4] & cut[5]
            double.append({"or": weight[fired].sum(), "selected": weight[fired & cut[6] & cut[7]].sum()})
        reported = (block["columns"][0]["rate_hz"], *(block["yields"][k] / scale for k, scale in zip(("signal", "background"), gate.PERFORMANCE_YIELD_SCALES, strict=True)))
        for value, sample, key in zip(reported, range(3), ("or", "selected", "selected"), strict=True):
            worst = max(worst, min(abs(value / sums[sample][key] - 1.0) for sums in (rounded, double)))
    return worst


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", help="folder on a local disk for the samples (default: TMPDIR)")
    parser.add_argument("--keep-all-events", action="store_true", help="switch off the preselection of events")
    options = parser.parse_args()
    gate = inputs.gate
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    samples = gate.performance_problem()
    with tempfile.TemporaryDirectory(dir=options.folder) as folder:
        full = write_problem(samples, Path(folder), {"method": "nsga2", "seed": gate.GATE_SEEDS[0], "max_evaluations": MAX_EVALUATIONS, "population": inputs.POPULATION})
        points = [dict(zip(GENES, [*g[:6], gate.PERFORMANCE_CUTS[g[6]], gate.PERFORMANCE_CUTS[g[7]]], strict=True)) for g in CHECK_GENOMES]
        checks = write_problem(samples, Path(folder), {"method": "user-candidates", "candidates": points})
        before = gate.time_kernel(samples, KERNEL_CALLS)
        report_path = Path(folder) / "report.json"
        program = ["-c", KEEP_ALL_EVENTS, str(inputs.SCRIPT), str(inputs.SCRIPT.parent)] if options.keep_all_events else [str(inputs.SCRIPT)]
        run = gate.run_measured(["/bin/sh", "-c", 'out=$1; shift; exec "$@" > "$out"', "sh", str(report_path), sys.executable, *program, "--input", str(full)])
        after = gate.time_kernel(samples, KERNEL_CALLS)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        _, candidates = inputs.run_tool(json.loads(checks.read_text(encoding="utf-8")), folder)
    kernel = float(np.median(np.concatenate([before, after])))
    medians = float(np.median(before)), float(np.median(after))
    distinct = report["search"]["distinct_candidates"]
    front = report["front"]
    chosen_front = [front[i] for i in np.unique(np.linspace(0, len(front) - 1, FRONT_CHECKS).round().astype(int))]
    blocks = [*(c["optimization"] for c in candidates["candidates"]), report["chosen"]["optimization"], *chosen_front]
    ratio = run["wall_seconds"] / distinct / kernel
    verdicts = {"distinct_candidates": distinct >= NEEDED_CANDIDATES, "time_per_evaluation": ratio <= 2.0, "wall_time": run["wall_seconds"] < 600.0, "memory": run["peak_memory_bytes"] < 2e9,
                "one_core": run["cpu_seconds"] <= 1.05 * run["wall_seconds"], "values": (difference := largest_difference(samples, blocks)) <= gate.VALUE_TOLERANCE,
                "exit_code": run["exit_code"] == 0, "front_checked": len(chosen_front) == FRONT_CHECKS}
    disturbed = abs(medians[0] - medians[1]) > 0.1 * min(medians)
    model = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines() if line.startswith("model name")), "unknown")
    verdicts = {name: bool(value) for name, value in verdicts.items()}
    print(json.dumps({"passed": all(verdicts.values()) and not disturbed, "all_events_kept": options.keep_all_events, "disturbed": disturbed, "verdicts": verdicts, "kernel_ms": 1e3 * kernel, "kernel_before_ms": 1e3 * medians[0],
                      "kernel_after_ms": 1e3 * medians[1], "time_per_evaluation_over_kernel": ratio, "distinct_candidates": distinct, "evaluations": report["search"]["evaluations"], **run,
                      "largest_difference": float(difference), "cpu": model, "node": platform.node(), "numpy": np.__version__}, indent=1))
    return 3 if disturbed else 0 if all(verdicts.values()) else 1


if __name__ == "__main__":
    sys.exit(main())

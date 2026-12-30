"""Shared helpers of the evidence scripts: command line, JSON results, error bars, process pool."""
import argparse
import json
import math
import multiprocessing
import os
import resource
import time

import numpy as np

MAX_PROCESSES = 4


def binomial_error(successes, trials):
    """Standard error of a fraction; uses (k + 1/2)/(n + 1) so that it is never zero at k = 0 or n."""
    p = (successes + 0.5) / (trials + 1.0)
    return math.sqrt(p * (1.0 - p) / trials)


def fraction(successes, trials):
    return {"value": successes / trials, "error": binomial_error(successes, trials),
            "successes": int(successes), "trials": int(trials)}


def run_parallel(function, tasks, processes):
    """Map `function` over argument tuples, in order. Every task carries its own seed."""
    processes = max(1, min(processes, MAX_PROCESSES, len(tasks)))
    if processes == 1:
        return [function(*task) for task in tasks]
    with multiprocessing.get_context("fork").Pool(processes) as pool:
        return pool.starmap(function, tasks, chunksize=1)


def _plain(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(type(value).__name__)


def run_command_line(description, compute, default_seed):
    """`compute(seed, fast, processes)` returns a dict; it is printed and optionally written as JSON."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--seed", type=int, default=default_seed)
    parser.add_argument("--fast", action="store_true", help="small statistics, for a smoke test")
    parser.add_argument("--processes", type=int, default=1, help=f"at most {MAX_PROCESSES}")
    parser.add_argument("--results-file", help="write the JSON result here")
    args = parser.parse_args()
    start = time.perf_counter()
    result = {"seed": args.seed, "fast": args.fast, "numpy": np.__version__}
    result.update(compute(args.seed, args.fast, args.processes))
    result["wall_seconds"] = round(time.perf_counter() - start, 1)
    peak = max(resource.getrusage(who).ru_maxrss for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
    result["peak_process_memory_MB"] = round(peak / 1024)
    text = json.dumps(result, indent=1, default=_plain)
    print(text)
    if args.results_file:
        os.makedirs(os.path.dirname(os.path.abspath(args.results_file)), exist_ok=True)
        with open(args.results_file, "w", encoding="utf-8") as stream:
            stream.write(text + "\n")

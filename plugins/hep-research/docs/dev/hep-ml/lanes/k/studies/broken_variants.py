#!/usr/bin/env python3
"""Row B: every broken variant of weak_supervision_tests.py must fail the test module; the unchanged script must pass.
Usage: broken_variants.py --out FILE [--part K --parts N]. Works on a copy of the plugin folders that the tests need."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
SCRIPT = "skills/hep-ml/scripts/weak_supervision_tests.py"
MODULE = "tests.skills.hep_ml.test_weak_supervision_tests"
VARIANTS = [  # name, text of the script, its replacement
    ("one cut for all folds", "for k in [None] if fold is None else np.unique(fold):\n            rows = np.arange", "for k in [None]:\n            rows = np.arange"),
    ("ties by row order", "order = rows[np.lexsort((ties[rows], score[rows]))]", 'order = rows[np.argsort(score[rows], kind="stable")]'),
    ("sign of z lost", 'math.copysign(math.sqrt(max(0.0, 2.0 * (without["nll"] - free["nll"]))), free["mu"])', 'math.sqrt(max(0.0, 2.0 * (without["nll"] - free["nll"])))'),
    ("z without the factor 2", '2.0 * (without["nll"] - free["nll"])', '(without["nll"] - free["nll"])'),
    ("width of the chain itself", 'width, freedom = reference["spread"]', 'width, freedom = series["null"]["spread"]'),
    ("no width", 'width, freedom = reference["spread"]', "width, freedom = 1.0"),
    ("mean of the chain subtracted", "    count = independent * len(z)\n    p = ", "    count = independent * len(z)\n    z = z - z.mean()\n    p = "),
    ("no fit control", 'if abs(control["mean_z"]) > max(', 'if False and abs(control["mean_z"]) > max('),
    ("limit of the control not tightened", 'limit = min(cfg["max_control_mean"], noticed)', 'limit = cfg["max_control_mean"]'),
    ("control one-sided", 'if abs(control["mean_z"]) >', 'if control["mean_z"] >'),
    ("no test for k-folding", 'if reference["mean_z"] > STANDARD_ERRORS', 'if False and reference["mean_z"] > STANDARD_ERRORS'),
    ("fold offset ignored", 'elif not one_cut and reference["mean_z"] <', 'elif False and reference["mean_z"] <'),
    ("fold offset without the limit", '-max(cfg["max_offset"], below)', "-below"),
    ("fold offset called failed", 'return end("inconclusive", "fold-offset", f"{known}: the', 'return end("failed", "fold-offset", f"{known}: the'),
    ("one cut judged like a cut per fold", "bool(folds & {None, 1})", "False"),
    ("hole of one cut called sculpting", "if rejected or low or reference", "if (not rejected or upward) and low or reference"),
    ("one cut passes without a proof", 'reference["mean_z"] - below <= -cfg["max_offset"]:', 'reference["mean_z"] <= -cfg["max_offset"]:'),
    ("bump of one cut not looked for", "if one_cut and not (rejected and upward):", "if one_cut:"),
    ("power without the offset", '/ width) if one_cut else 0.0', "/ width) if False else 0.0"),
    ("hole that passes not named", '{hole}")', '")'),
    ("equal scores not seen", "if by_chance > 0.5:", "if False:"),
    ("equal scores never counted", "drawn += min(int(", "drawn += 0 * min(int("),
    ("equal runs not seen", "else different_runs)", "else (lambda hashes: float(len(hashes))))"),
    ("notes not in the artifact", '"power", "notes")', '"power")'),
    ("rows without a fold accepted", 'if "fold" in given and any(', "if False and any("),
    ("stress of size zero", "x[:, column] += amount *", "x[:, column] += 0 * amount *"),
    ("stress always found", 'point.update(tests, found=min(', 'point.update(tests, found=True or min('),
    ("injected z not calibrated", '("z_after", after, width)', '("z_after", after, 1.0)'),
    ("every wider spread called random sign", 'if wider and null["mean_z"] ** 2 <= null["spread"] ** 2 - width ** 2:', "if wider:"),
    ("equal scores hide a wider spread", "    if wider:\n", "    if wider and by_chance <= 0.5:\n"),
    ("spread not named with one cut", '"which the column fold will not remove. On the mean, no bump was seen" if wider else', '"which the column fold will not remove. On the mean, no bump was seen" if False else'),
    ("spread not tested", 'wider = tests["p_spread_above_reference"] < level', "wider = False"),
    ("spread compared with itself", 'spread_test(z["null"], z["reference"], share)', 'spread_test(z["null"], z["null"], share)'),
    ("spread test of normal z", "    rng, found, draws = np.random.default_rng(1), 0, 10_000\n", "    return float(stats.f.sf(np.divide(*pairs.var(axis=0, ddof=1)), len(pairs) - 1, len(pairs) - 1))\n    rng, found, draws = np.random.default_rng(1), 0, 10_000\n"),
    ("correlated runs in the spread test", "seen = math.sqrt(share) * more.sum()", "seen = more.sum()"),
    ("power for the spread not asked", 'ratio_power(cfg["spread_ratio"], count, level) < cfg["min_power"]', "False"),
    ("two tests at half the rate each", "TESTS = 3 ", "TESTS = 2 "),
    ("whole edge counted as chance", "drawn += min(int((at_edge & keep[rows]).sum()), int((at_edge & ~keep[rows]).sum()))", "drawn += int((at_edge & keep[rows]).sum()) if (at_edge & ~keep[rows]).any() else 0"),
    ("folds from the mass accepted", 'if fold is not None and fold_follows(', "if False and fold_follows("),
    ("copies make a fold follow the mass", "* len(np.unique(event)) / len(event)", "* 1"),
    ("kept background alone holds the signal", 'keep & ~sample["injected"]])[0]', "keep])[0]"),
    ("one training seed", 'random_of(self.cfg, "null", run).integers', 'random_of(self.cfg, "null", 0).integers'),
    ("only the mean decides", 'rejected, upward = min(tests["p_uniform"], tests["p_mean_above_zero"]) < level', 'rejected, upward = tests["p_mean_above_zero"] < level'),
    ("each test at the full rate", 'level = cfg["error_rate"] / TESTS\n    series', 'level = 2 * cfg["error_rate"]\n    series'),
    ("power not asked", 'if power["power"] < cfg["min_power"]:', "if False:"),
    ("power of a normal test at the wrong level", "return float(stats.nct.sf(stats.t.isf(level, freedom), freedom, shift * math.sqrt(count)))", "return float(stats.norm.sf(1.645 - shift * math.sqrt(count)))"),
    ("failed fits dropped in silence", "if s[\"without_result\"] > MAX_FAILED * s[\"runs\"]]:", "if False]:"),
    ("shared events ignored", "(independent_runs if cfg", "((lambda hashes: float(len(hashes))) if cfg"),
    ("copies accepted", "        if copies:\n            raise InputError", "        if False:\n            raise InputError"),
    ("split copies of a user command accepted", "if len(np.unique(np.column_stack([sample[\"event\"], fold]), axis=0)) > events_seen:", "if False:"),
    ("copies without a fold accepted", "            if fold is None:\n                raise InputError(f\"{name}: the sample holds copies", "            if False:\n                raise InputError(f\"{name}: the sample holds copies"),
    ("features permuted one by one", 'x[places] = sample["x"][places[rng.permutation(len(places))]]', 'x[places] = np.stack([sample["x"][places[rng.permutation(len(places))], j] for j in range(x.shape[1])], axis=-1)'),
    ("reference not permuted", 'x[places] = sample["x"][places[rng.permutation(len(places))]]', 'x[places] = sample["x"][places]'),
    ("permuted rows, copies torn apart", "for size in np.unique(sizes):\n            places = order[starts[sizes == size][:, None] + np.arange(size)]", "for size in [1]:\n            places = order[:, None]"),
    ("injected rows at the end", "order = rng.permutation(len(sample[\"mass\"]))", "order = np.arange(len(sample[\"mass\"]))"),
    ("event numbers show the injection", "rng.permutation(len(names))[index.reshape(-1)][order]", "index.reshape(-1)[order]"),
    ("command sees the injection", '"in_signal_region": region_of(cfg, sample["mass"]).astype(np.int64)}', '"in_signal_region": region_of(cfg, sample["mass"]).astype(np.int64), "injected": sample["injected"]}'),
    ("subsets overlap", "return [rows[order[bounds[i]:bounds[i + 1]]] for i in range(count)]", "return [rows[order[max(0, bounds[i] - 5):bounds[i + 1]]] for i in range(count)]"),
    ("subsets as blocks of the file", 'random_of(cfg, "subsets").permutation(len(names))', "np.arange(len(names))"),
    ("result depends on the processes", 'return np.random.default_rng([cfg["seed"], STREAMS[stream], *where])', "return np.random.default_rng()"),
    ("blinded region not checked", 'if cfg["blinded_region"] is not None and ((mass', 'if False and ((mass'),
    ("injection after a failed null test", 'usable = effective / runs, report["verdict"] == "passed" or', 'usable = effective / runs, True or'),
    ("any useful fraction", 'if not good or point["z_after"]["median"] < part["target_z"] or', "if not good or"),
    ("missing rows of a command accepted", 'or not np.array_equal(np.sort(given["row"]), columns["row"]):', "or False:"),
    ("scores in the order of the command's table", 'score[order], fold[order] = scored["score"]', 'score[::-1], fold[order] = scored["score"]'),
    ("written before the end", '    with tempfile.TemporaryDirectory(prefix="weak-supervision-") as folder:', '    write_results(out_dir, "{}", [])\n    with tempfile.TemporaryDirectory(prefix="weak-supervision-") as folder:'),
    ("workers not stopped", "child.terminate()  # its handler ends the command it runs", "child.kill()"),
    ("exit code of a command ignored", "        if done.returncode:\n", "        if False:\n"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--part", type=int, default=0)
    parser.add_argument("--parts", type=int, default=1)
    args = parser.parse_args()
    original = (ROOT / SCRIPT).read_text()
    results = []
    chosen = [("unchanged", "", ""), *VARIANTS][args.part::args.parts]
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "plugin"
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns("docs", "examples", "profiles", "release-manifests"))
        for name, old, changed in chosen:
            if name != "unchanged" and original.count(old) != 1:
                sys.exit(f"{name}: the text is {original.count(old)} times in the script")
            (copy / SCRIPT).write_text(original.replace(old, changed) if old else original)
            done = subprocess.run([sys.executable, "-B", "-m", "unittest", "-f", MODULE] if old else [sys.executable, "-B", "-m", "unittest", MODULE],
                                  cwd=copy, capture_output=True, text=True)
            tests = re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M)
            results.append({"variant": name, "failed": done.returncode != 0, "by": tests, "as_wanted": (done.returncode != 0) == bool(old)})
            print(results[-1], flush=True)
    args.out.write_text(json.dumps(results, indent=1) + "\n")
    return 0 if all(r["as_wanted"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())

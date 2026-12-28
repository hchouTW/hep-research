#!/usr/bin/env python3
"""Runs the test module of lane J on deliberately wrong versions of sbi_diagnostics.py, in a temporary copy; the files here are not changed.

Run: broken_variants.py [--share K/N]    JSON: the tests that caught each variant; exit 1 if one was not caught or the control fails
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
SCRIPT = "skills/hep-ml/scripts/sbi_diagnostics.py"
MODULE = "tests/skills/hep_ml/test_sbi_diagnostics.py"
VARIANTS = {  # name: [(text of the script, wrong text), ...]
    "control, unchanged": [],
    "strict ranks, equal values never counted": [("return below + rng.integers(0, equal + 1)", "return below")],
    "equal values counted in full": [("return below + rng.integers(0, equal + 1)", "return below + equal")],
    "nominal level k/L": [('"nominal": (draws + 1 - 2 * cut) / (draws + 1)', '"nominal": (draws + 1 - 2 * cut) / draws')],
    "distance curve against k/L": [("float(k / (draws + 1)), float((ranks < k).mean())", "float(k / draws), float((ranks < k).mean())")],
    "equal expected counts": [("return edges, np.diff(edges) / (draws + 1)", "return edges, np.full(groups, 1 / groups)")],
    "no correction for the number of tests": [('adjust([t["p_value"] for t in tests], "holm"), cells', '[t["p_value"] for t in tests], cells')],
    "correction without the data bins": [('adjust([t["p_value"] for t in tests], "holm"), cells', '[min(1.0, len(ranks) * t["p_value"]) for t in tests], cells')],
    "smaller of two p-values not calibrated": [("return (1 + np.searchsorted(self.smaller, smaller + 1e-12, side=\"right\")) / (self.toys + 1)", "return smaller")],
    "ranks against sample quantiles": [("return below + rng.integers(0, equal + 1)", "return np.minimum(below + 1, draws.shape[1])")],
    "box from the true values alone": [("np.concatenate([truth[::step, None, :], draws[::step]], axis=1).reshape(-1, truth.shape[1])", "truth[::step]")],
    "bins of the true value": [("groups = {name: equal_content_bins(values, bins) for name, values in data_columns.items()}",
                                "groups = {name: equal_content_bins(truth[:, 0], bins) for name in data_columns}")],
    "columns from draws or truth accepted": [("        used = problem is None and", "        problem = None\n        used = problem is None and")],
    "one draw equal to the true value ends the column check": [("        gap, draw_gaps = np.abs(t[first]", "        if (d == t[:, None]).any():\n            continue\n        gap, draw_gaps = np.abs(t[first]")],
    "one draw equal to the true value ends the search for copies": [("    if not (ordered[:, 1:] == ordered[:, :-1]).any():", "    if not (ordered[:, 1:] == ordered[:, :-1]).any() or (draws == truth[:, None]).any():")],
    "neighbours against the width of the whole sample": [("        place = closeness(gap, draw_gaps, rng)", "        place = gap / np.median(draw_gaps)")],
    "one order of the draws for each parameter": [("        mixed = np.take_along_axis(d, order, axis=1)", "        mixed = rng.permuted(d, axis=1)")],
    "equal rows of whole numbers reported": [("    if improbable / tried * extra > 0.01 * count:", "    if True:")],
    "rounded draws taken for copies": [("within > 3 * by_chance and more_equal_than_rounding(values, sizes, row), None", "True, None")],
    "checks that were not made left out": [('**({"not_checked": unchecked} if unchecked else {})', "**{}"), ('unseen.append(f"{name}: {reason}")\n        equal', 'pass\n        equal')],
    "column fixed by a wide posterior alone": [("fixed = near >= 0.2 and (place", "fixed = (place")],
    "weights without a word": [('if "weight" in str(c).lower() and c not in data_columns', "if False")],
    "few short chains accepted": [("    if largest > LARGEST_LIMIT:", "    if False:")],
    "width from standard deviations": [("        ratio = width_ratio(truth[:, k], draws[:, :, k], rng)", "        ratio = float(draws[:, :, k].std(axis=1).mean() / max(truth[:, k].std(), 1e-300))")],
    "power for 2,000 simulations": [("tables = rng.multinomial(simulations, shares / shares.sum()", "simulations = 2000\n        rank_law = rank_test(length - 1, 2000)\n        tables = rng.multinomial(simulations, shares / shares.sum()")],
    "power without equal values": [("if not (sorted_draws[:, 1:] == sorted_draws[:, :-1]).any():", "if True:")],
    "low power not in the verdict": [('weak = [p for p in power["injections"] if', 'weak = [p for p in [] if')],
    "shift of the power in the wrong place": [("special.ndtr(width * special.ndtri(u))", "special.ndtr(special.ndtri(u))")],
    "chains not thinned": [("draws = draws[:, ::lag]", "draws = draws[:, ::1]")],
    "dependence ignored": [("        if independence[\"found\"]:", "        if False:")],
    "expected autocorrelation taken as zero": [("mean() / length + 1 / length)  #", "mean() / length + 12 / length)  #")],
    "first draws instead of a random choice": [("np.sort(rng.permutation(n)[:keep])", "np.arange(keep)")],
    "shapes exchanged": [('"shifted-low" if mean > 0', '"shifted-low" if mean < 0')],
    "narrow and wide exchanged": [('"too-narrow" if spread > 1', '"too-narrow" if spread < 1')],
    "width of the prior ignored": [("math.tan(math.pi / 2 * share)", "math.tan(share)")],
    "average only without a word": [("if not data_columns and not args.average_only:", "if False:")],
    "identity tested in spite of the tail": [("tested=bool(skew <= TAIL_LIMIT)", "tested=True")],
    "tail from the own sample only": [("for x in (first, second))", "for x in (first,))")],
    "p0 and p1 exchanged": [("chance = special.expit(log_ratio + prior)", "chance = special.expit(-log_ratio + prior)")],
    "one-sided binomial": [("np.minimum(1.0, 2 * np.minimum(stats.binom.cdf(seen, n, chance), stats.binom.sf(seen - 1, n, chance)))", "np.minimum(stats.binom.cdf(seen, n, chance), stats.binom.sf(seen, n, chance))")],
    "zero ratio in p1 accepted": [("    if impossible:", "    if False:"), ("one = label == 1", "one = (label == 1) & np.isfinite(log_ratio)")],
    "missing values accepted": [("    if bad.any():", "    if False:")],
}


def caught_by(changes) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder)
        for name in ("core", "contracts"):
            (top / name).symlink_to(ROOT / name)
        (top / "skills/hep-ml/scripts").mkdir(parents=True)
        (top / "skills/hep-ml/assets").symlink_to(ROOT / "skills/hep-ml/assets")
        (top / "tests/skills/hep_ml").mkdir(parents=True)
        shutil.copy(ROOT / MODULE, top / MODULE)
        text = (ROOT / SCRIPT).read_text(encoding="utf-8")
        for original, wrong in changes:
            if text.count(original) != 1:
                raise SystemExit(f"text found {text.count(original)} times: {original}")
            text = text.replace(original, wrong)
        (top / SCRIPT).write_text(text, encoding="utf-8")
        compile(text, SCRIPT, "exec")
        done = subprocess.run([sys.executable, "-B", MODULE], cwd=top, capture_output=True, text=True, timeout=1500)
        return {"exit": done.returncode, "tests": sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M)))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--share", default="1/1")
    k, n = (int(v) for v in parser.parse_args().share.split("/"))
    results = {name: caught_by(changes) for name, changes in list(VARIANTS.items())[k - 1::n]}
    bad = [name for name, r in results.items() if (r["exit"] == 0) != name.startswith("control")]
    print(json.dumps({"variants": len(results), "not_as_expected": bad, "results": results}, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

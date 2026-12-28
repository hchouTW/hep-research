"""Deliberate faults in the code of lane B1: each one must make a test of the lane fail.

Usage: broken_variants.py PLUGIN_ROOT REPORT.json [JOBS]    (the tree is copied for every variant, never changed)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODULE = "tests.skills.hep_ml.test_bdt_evaluation"
FILE = "bdt_evaluation.py"
VARIANTS = {name: (FILE, *change) for name, change in {
    "objective with the training weights": ('y, w = state["y"][va], state["w"][va]', 'y, w = state["y"][va], state["fold_weights"][k][va]'),
    "objective with absolute weights": ('y, w = state["y"][va], state["w"][va]', 'y, w = state["y"][va], np.abs(state["w"][va])'),
    "passing part alone in the variance": ('(passed - efficiency) * w / total', 'passed * w / total'),
    "absolute weights in the uncertainty": ("    w = _scaled(np, w)\n    passed,", "    w = np.abs(_scaled(np, w))\n    passed,"),
    "no scaling of the weights": ("return w / largest if largest > 0 else w", "return w"),
    "every row an event": ('unit = event_units(np, state["event_keys"])', "unit = None"),
    "split groups as unit": ('unit = event_units(np, state["event_keys"])', 'unit = event_units(np, state["split_groups"])'),
    "n_eff over rows": ("return n_eff(np, _event_sums(np, unit, _scaled(np, w)))", "return n_eff(np, _scaled(np, w))"),
    "variance over rows": ("return values if unit is None or not len(values) else np.bincount(unit, weights=values)", "return values"),
    "chosen cut without the choice": ("-slope * math.sqrt(kept)", "0 * math.sqrt(kept)"),
    "chosen cut with the wrong sign": ("-slope * math.sqrt(kept)", "slope * math.sqrt(kept)"),
    "half the slope": ('{"slope": per_sigma / sigma,', '{"slope": per_sigma / sigma / 2,'),
    "no jumps between tied scores": ("** 2)) + kept * jumps)", "** 2)))"),
    "distance from the mean": ("float(np.mean(distance ** 2)) - per_sigma ** 2", "float(np.var(distance)) - per_sigma ** 2"),
    "roughness of the curves kept": ("/ distance, 0.0) if distance > 0 else 0.0", "* 0, 0.0) if distance > 0 else 0.0"),
    "roughness of the background alone": ("rough[0] + slope ** 2 * rough[1]", "rough[0]"),
    "roughness of the signal alone": ("rough[0] + slope ** 2 * rough[1]", "slope ** 2 * rough[1]"),
    "roughness without the other rows of the event": ("(w + 2 * before)", "w"),
    "roughness about the mean": ("np.where(passed, 1 - share, share)", "share * (1 - share)"),
    "tied scores accepted": ("SAME_CUT = 0.42", "SAME_CUT = 1.0"),
    "small steps refused": ("SAME_CUT = 0.42", "SAME_CUT = 0.1"),
    "limit of five entries": ("WORKING_POINT_NEFF = 10", "WORKING_POINT_NEFF = 5"),
    "limit on raw rows": ('if count["n_eff"] < WORKING_POINT_NEFF', 'if count["rows"] < WORKING_POINT_NEFF'),
    "limit includes ten": ('if count["n_eff"] < WORKING_POINT_NEFF', 'if count["n_eff"] <= WORKING_POINT_NEFF'),
    "failing part not looked at": ('for part, count in measured["parts"].items()', 'for part, count in list(measured["parts"].items())[:1]'),
    "rejection from a negative efficiency": ("if efficiency is not None and efficiency > 0 else None", "if efficiency else None"),
    "zero rows without the pointer": ('if passing["rows"] == 0:', "if False:"),
    "one cut for all bins": ("else working_points(np, s, label, weight, targets, in_unit))", "else working_points(np, score, y, w, targets, unit))"),
    "upper edge left out": ("| ((value == last) & (last == limits[-1]))", "| False"),
    "upper edge in two bins": ("| ((value == last) & (last == limits[-1]))", "| (value == last)"),
    "rows outside not counted": ("outside = ~inside_any", "outside = inside_any & False"),
    "negative class accepted": ('if not classes[name]["weight_sum"] > ROUNDING * float(np.abs(weight[own]).sum()):', 'if classes[name]["rows"] == 0:'),
    "sentinel in double precision only": ("(values == sentinel) | (values == float(np.float32(sentinel)))", "(values == sentinel)"),
    "sentinel ignored": ("if column in sentinels:", "if False:"),
    "no warning for few entries": ('if wp["statistics"] != "ok"]', "if False]"),
    "no warning for ties": ('> TIE_EXCESS\n', '> 9\n'),
    "no warning for rows outside": ('if n := block["rows_outside"]["signal"] + block["rows_outside"]["background"]:', "if n := 0:"),
    "bins not in the run summary": ('= state["summary_additions"]["working_points_per_bin"] = block', "= block"),
    "equal edges accepted": ("not float(low) < float(high)", "float(low) > float(high)"),
    "Boolean edges accepted": ("and not isinstance(value, bool) and math", "and math"),
    "huge integers not caught": ("except OverflowError:", "except KeyError:"),
    "more keys accepted": ('or set(bins) != {"column", "edges"}', 'or not set(bins) >= {"column", "edges"}'),
    "bins without targets accepted": ('if not cfg["working_point_efficiencies"]:', "if False:"),
    "bins for a regression accepted": ('if cfg["task"] != "classification":\n        raise InputError("working_point_bins', 'if False:\n        raise InputError("working_point_bins'),
    "bin column not read": ('+ ([bins["column"]] if bins else [])', "+ []"),
    "cancelled class not caught": ("    _check_weight_sums(state, test_metrics)\n", ""),
    "rounding accepted as the weight of a bin": ("> ROUNDING * float(np.abs(weight[own]).sum()):", "> 0:"),
    "rounding accepted as the weight of a class": ("<= ROUNDING * np.abs(w[rows & (y == number)]).sum()", "< 0"),
    "small net weight taken as rounding": ("ROUNDING = 1e-12", "ROUNDING = 1e-6"),
    "folds not looked at": ("    samples += [(f\" of fold", "    _ = [(f\" of fold"),
    "AUC of the sample kept": ("    if empty[0]:", "    if False:"),
    "AUC of the fold kept": ("    if any(empty[1:]):", "    if False:"),
    "edges in double precision": ("limits = _comparable_edges(np, value, edges)", "limits = edges"),
    "edges always in single precision": ("not len(finite) or not np.array_equal(single, finite)", "not len(finite)"),
    "integer edges rounded": ("e if e.is_integer() else float(np.float32(e))", "float(np.float32(e))"),
    "equal single-precision edges accepted": ("if any(not low < high for low, high in zip(rounded[:-1], rounded[1:])):", "if False:"),
    "no rows for an unusable bin": ("points = ([_no_working_point(float(t), unusable) for t in targets] if unusable", "points = ([] if unusable"),
    "whole class not looked at": ('few_s, few_b = _too_few("signal", s)',
                                  'few_s, few_b = _too_few("signal", {**s, "parts": {k: v for k, v in s["parts"].items() if k != "all"}})'),
    "fixed-cut formula for the chosen cut": ("            chosen = _chosen", "            chosen = fixed or _chosen"),
}.items()}


def main():
    root, report, jobs = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 4
    env = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}

    def failing(item):
        name, (file, text, other) = item
        with tempfile.TemporaryDirectory() as top:
            copy = Path(top, "plugin")
            shutil.copytree(root, copy, ignore=lambda d, names: [n for n in names if n in ("docs", "examples", "evals", "__pycache__", "profiles")])
            if file:
                path = copy / "skills/hep-ml/assets" / file
                source = path.read_text(encoding="utf-8")
                if source.count(text) != 1:
                    return name, [f"the text occurs {source.count(text)} times"], False
                path.write_text(source.replace(text, other), encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", "-m", "unittest", MODULE], cwd=copy, env=env, capture_output=True, text=True, timeout=1800)
        return name, sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M))), done.returncode != 0
    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(failing, [("unchanged", (None, None, None)), *VARIANTS.items()]))
    unchanged, *variants = rows
    missed = [name for name, tests, found in variants if not found or not tests]
    out = {"ok": not unchanged[2] and not missed, "unchanged_fails": unchanged[1], "variants": len(variants), "missed": missed,
           "found_by": {name: tests for name, tests, _ in variants}}
    report.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

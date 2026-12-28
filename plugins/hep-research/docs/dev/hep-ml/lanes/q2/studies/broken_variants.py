"""One defect at a time in a copy of calibration.py; every one must be caught by a test.
Usage: broken_variants.py PLUGIN_ROOT OUT.json [SHARE OF]"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root, report_file = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
share, of = (int(v) for v in sys.argv[3:5]) if len(sys.argv) > 4 else (0, 1)
script = "skills/hep-ml/assets/calibration.py"
DEFECTS = [
    ("no defect", "", ""),
    ("temperature multiplies", "return _class_nll(z / math.exp(log_t), y, w)", "return _class_nll(z * math.exp(log_t), y, w)"),
    ("map uses 1 / T twice", "log_softmax(z / float(params[\"temperature\"]))", "log_softmax(z / float(params[\"temperature\"]) ** 2)"),
    ("offset ignored in the map", "+ np.asarray(params[\"offset\"], dtype=float))", ")"),
    ("weights ignored in the vector gradient", "rest = w[:, None] * (p - hit)", "rest = p - hit"),
    ("weights by size in the class loss", "return float(-np.sum(w * log_softmax(u)", "w = np.abs(w)\n    return float(-np.sum(w * log_softmax(u)"),
    ("convergence not looked at", "\"converged\": bool(converged and values[0] >= -limit)", "\"converged\": True"),
    ("flat directions followed", "steep = curvature > FLAT * curvature.max()", "steep = curvature > 0"),
    ("logits not normalized", "return np.maximum(log_softmax(s), math.log(_EPS))", "return s"),
    ("class order by name", "    classes = found if chosen is None else chosen\n", "    classes = sorted(found if chosen is None else chosen)\n"),
    ("labels of the run not compared", "and summary[\"labels\"] != classes:", "and set(summary[\"labels\"]) != set(classes):"),
    ("prior change not folded into the map", "\"offset\": list((shift - shift[0]) / res[\"temperature\"])", "\"offset\": [0.0] * count"),
    ("prior change folded without the temperature", "(shift - shift[0]) / res[\"temperature\"]", "(shift - shift[0])"),
    ("prior change folded without the scale", "np.array(res[\"scale\"]) * shift", "shift"),
    ("precision lost against the rest", "return log_p[:, c] - top[:, 0] - np.log(np.sum(np.exp(rest - top), axis=1))",
     "p = np.exp(log_p[:, c])\n    return logit(p)"),
    ("sign of the bias", "bias=predicted - observed,", "bias=observed - predicted,"),
    ("sign of the offset", "return float(d), float(", "return -float(d), float("),
    ("variance without the signal term", "np.where(yb, 1 / w1, -1 / w0)", "np.where(yb, 0, -1 / w0)"),
    ("variance without the spread of p", "influence = wb * (p[sel] / p1 - q[sel] / p0 - ", "influence = wb * (np.mean(p[sel]) * 0 - "),
    ("effective entries as raw entries", "return total ** 2 / squares if total > 0 and squares > 0 else 0.0", "return float(np.size(w))"),
    ("bins not merged", "        if min(planned) >= PLANNED_ENTRIES and b < size - 1:", "        if b < size - 1:"),
    ("last bin not looked at", "    while edges:\n", "    while False:\n"),
    ("size of the evaluation sample ignored", "ratio = [n / max(effective_entries(w[c]), 1e-300)", "ratio = [1.0 for _ in (0, 1)] or [n / max(effective_entries(w[c]), 1e-300)"),
    ("bins by the background only", "balanced[chosen] = np.abs(w[chosen]) / max(np.abs(w[chosen]).sum(), 1e-300)", "balanced[chosen] = np.abs(w[chosen])"),
    ("small bins judged", "MIN_ENTRIES = 10 ", "MIN_ENTRIES = 1 "),
    ("shape not tested", "2 * min(p_offset, chi_square_tail(chi_square, len(used)))", "2 * p_offset"),
    ("compatible without sensitivity", "elif detectable <= math.log(TOLERATED_ODDS) and", "elif"),
    ("bins that are not judged forgotten", "math.log(TOLERATED_ODDS) and len(used) == len(rows):", "math.log(TOLERATED_ODDS):"),
    ("small sample gives no comment", "warnings.extend(c for c in map(log_odds_comment, after, names) if c)", "pass"),
    ("biased map called a no-op", "    if \"biased\" in verdicts[1]:\n        return \"biased\"\n", ""),
    ("inconclusive called a no-op", "return \"no-op-within-floor\" if verdicts[1] == {\"compatible\"} else \"inconclusive\"", "return \"no-op-within-floor\""),
    ("outcome always on ECE", "    if lowest < RARE_PRIOR:", "    if lowest < 0:"),
    ("prior without weights", "prior_fraction = float(uw[1][ey == 1].sum()) / net", "prior_fraction = float(np.mean(ey == 1)) if"
     " net > 0 else net"),
    ("density ratio not looked at", "    if semantics == \"density-ratio\":", "    if semantics == \"ratio\":"),
    ("metric not named", "validation.update(metric=\"mean-abs-log-odds-bias\", ", "validation.update("),
    ("one p-value limit for all classes", "ew, edges, ALPHA / count)", "ew, edges, ALPHA)"),
    ("cut one score too low", "lowest = float(values[reached[-1]])", "lowest = float(values[max(reached[-1] - 1, 0)])"),
    ("cut from the first score that reaches the target", "values[reached[-1]]", "values[reached[0]]"),
    ("cut on the score", "cut = (lowest + float(below.max())) / 2 if below.size else lowest * (1 - 1e-12)", "cut = lowest * (1 + 1e-12)"),
    ("efficiencies from the fit sample", "    log_p, y, w = evaluation\n", ""),
    ("ratio of the wrong classes", "[:, [i, j]]", "[:, [j, i]]"),
    ("efficiency without weights", "eff = float(w[passed].sum() / total)", "eff = float(np.mean(passed))"),
    ("sums of probabilities not looked at", " or off.max() > 0.01:", ":"),
    ("isotonic zeros set to a number", "(np.log(p) - np.log1p(-p) for p in", "(np.log(p) - np.log1p(-p) + math.nan for p in"),
    ("rounded scores not reported", "            if outside:", "            if False:"),
    ("errors of the libraries let through", "except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError, RecursionError, MemoryError,\n            csv.Error)",
     "except (OSError, KeyError)"),
    ("short id lists accepted", "or len(ids) != n or", "or"),
    ("an option that breaks a short form", "\"--working-point\", action=", "\"--ratio-working-point\", \"--working-point\", dest=\"working_point\", action="),
    ("changed class order not reported", "    if in_columns != classes and", "    if False and"),
    ("scope not recorded", "\"scope\": \"classwise\", ", ""),
]
rows = []
for name, correct, broken in DEFECTS[share::of]:
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder)
        for part in ("core", "contracts", "skills/hep-ml", "tests/skills/hep_ml"):
            shutil.copytree(root / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
        for part in ("tests/__init__.py", "tests/skills/__init__.py"):
            if (root / part).exists():
                shutil.copy(root / part, copy / part)
        text = (copy / script).read_text()
        if correct and text.count(correct) != 1:
            rows.append({"defect": name, "caught": False, "error": f"pattern found {text.count(correct)} times"})
            print(rows[-1], flush=True)
            continue
        (copy / script).write_text(text.replace(correct, broken) if correct else text)
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", "tests.skills.hep_ml.test_calibration_multiclass"], cwd=copy,
                              capture_output=True, text=True)
        failing = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\S+)", done.stderr, re.M)))
        rows.append({"defect": name, "caught": bool(failing) if correct else not failing, "failing": failing})
        print(rows[-1], flush=True)
report_file.write_text(json.dumps(rows, indent=1))
print("not caught:", [r for r in rows if not r["caught"]])
sys.exit(not all(r["caught"] for r in rows))

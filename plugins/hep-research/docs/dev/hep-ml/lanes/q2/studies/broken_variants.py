"""One defect at a time in a copy of calibration.py; every one must be caught by a test.
Usage: broken_variants.py PLUGIN_ROOT OUT.json [SHARE OF [NAME...]]   (NAME: only these defects)"""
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
    ("sign of the offset", "return {\"offset\": float(d), ", "return {\"offset\": -float(d), "),
    ("variance without the signal term", "return predicted, observed, (common - 1 / w1, common + 1 / w0)", "return predicted, observed, (common, common + 1 / w0)"),
    ("variance without the spread of p", "    common = p / p1 - q / p0\n", "    common = 0 * p\n"),
    ("missing events not inferred", "(missing if share or missing > 0 else 0.0)", "0.0"),
    ("inferred with the wrong sign", "carried = w[there] * np.exp(sign * z[there])", "carried = w[there] * np.exp(-sign * z[there])"),
    ("entries from the first power only", "return squares * (squares / cubes) ** 2 if squares > 0 and cubes > 1e-100 * squares else 0.0", "return 1e9"),
    ("entries leave the range of a float", "    size = [g / largest for g in size]", "    size = [g * 1.0 for g in size]"),
    ("offset judged with any sample", "    if entries < MIN_ENTRIES:\n        found = None\n", ""),
    ("offset without the terms of the slope", "for size in ((rest, q), (q * rest, q * rest)))", "for size in ((q * rest, q * rest),))"),
    ("small bins judged", "MIN_ENTRIES = 25 ", "MIN_ENTRIES = 1 "),
    ("bins not merged", "        if enough(start, end):\n", "        if True:\n"),
    ("last range not joined", "    for k in range(len(kept) - 1, 0, -1) if start < z.size else ():", "    for k in ():"),
    ("size of the evaluation sample ignored", "for n, c in zip(eval_entries, (y, ~y))]\n    if n_bins", "for n, c in zip((1e4, 1e4), (y, ~y))]\n    if n_bins"),
    ("bins by the background only", "balanced[chosen] = np.abs(w[chosen]) / max(np.abs(w[chosen]).sum(), 1e-300)", "balanced[chosen] = np.abs(w[chosen])"),
    ("equal scores split", "SAME_SCORE = 1e-9 ", "SAME_SCORE = 0.0 "),
    ("edge on a score", "[(z[k - 1] + z[k]) / 2 for k in kept if k < z.size]", "[z[k - 1] for k in kept if k < z.size]"),
    ("shape not tested", "        p_values += [len(used)", "        _ = [len(used)"),
    ("one look counted for three", "min(1.0, 3 * min(p_values))", "min(1.0, min(p_values))"),
    ("compatible without sensitivity", "          and out[\"detectable_offset\"] <= math.log(TOLERATED_ODDS) and", "          and"),
    ("compatible without power in the bins", " and worst[\"detectable\"] <= math.log(TOLERATED_BIN_ODDS)):", "):"),
    ("one bin is enough", "len(rows) > 1 and len(used) == len(rows)", "len(used) == len(rows)"),
    ("bins that are not judged forgotten", "len(rows) > 1 and len(used) == len(rows)", "len(rows) > 1 and used"),
    ("power without the loss of events", "(np.log(net) - math.log(other)) * (1 if n == 0 else -1)", "(np.log(net) - math.log(other)) * (1 if n == 0 else -1) * 1.5"),
    ("exponential without a guard", "if abs(d) < 700 else f\"exp({d:.3g})\"", "if True else \"\""),
    ("compatible does not say what could be missed", "with 90 % probability; {power}\")", "with 90 % probability\")"),
    ("small sample gives no comment", "    warnings.extend(log_odds_comment(t[\"after\"], name) for name, t in tests.items() if t[\"after\"][\"verdict\"] != \"compatible\")\n", ""),
    ("groups ignored in the variance", "uncertainty=float(math.sqrt(np.sum(_group_sums(influence, gb) ** 2)))", "uncertainty=float(math.sqrt(np.sum(influence ** 2)))"),
    ("groups ignored in the offset", "\"uncertainty\": float(math.sqrt(np.sum(_group_sums(influence, groups) ** 2)))", "\"uncertainty\": float(math.sqrt(np.sum(influence ** 2)))"),
    ("groups ignored in the change", "    spread = float(math.sqrt(np.sum(_group_sums(terms, groups) ** 2)))", "    spread = float(math.sqrt(np.sum(terms ** 2)))"),
    ("groups ignored at the working points", "    if groups is not None:\n        return eff,", "    if False:\n        return eff,"),
    ("repeated ids not reported", "            if found:\n                remarks", "            if False:\n                remarks"),
    ("shared groups accepted", "        if shared and not a.allow_same_sample:", "        if False:"),
    ("empty group names accepted", " or any(v is None or str(v).strip() == \"\" for v in values):", ":"),
    ("assumption not stated", "\"log_odds\": {\"assumption\": assumption, **{k: judged", "\"log_odds\": {\"assumption\": \"\", **{k: judged"),
    ("change not paired", "    terms = w * np.where(y, *gain)", "    terms = w * np.where(y, *loss[0])"),
    ("change tested at another limit", "    limit = two_sided_limit(alpha / 2)", "    limit = two_sided_limit(alpha)"),
    ("change judged with any sample", "if spread > 0 and entries >= MIN_ENTRIES:", "if spread > 0:"),
    ("offset that moves away not looked at", "        if moved > limit * unc and", "        if False and"),
    ("a class that gets worse is averaged away", "    if \"worse\" in found:\n        return \"worse\"\n    if \"better\"", "    if \"better\""),
    ("a worse class not seen beside the ECE", "    if worse:\n        outcome = \"worse\"", "    if worse:\n        outcome = outcome"),
    ("worse class not named", "        \"worse_in\": worse,\n", "        \"worse_in\": [],\n"),
    ("biased map called a no-op", "    if \"biased\" in verdicts:\n        return \"biased\"\n", ""),
    ("inconclusive called a no-op", "return \"no-op-within-floor\" if verdicts == {\"compatible\"} else \"inconclusive\"", "return \"no-op-within-floor\""),
    ("repair without a paired test forgotten", "        found.add(\"better\")\n", "        pass\n"),
    ("pairs not tested", "    if a.output_semantics == \"density-ratio\":\n        for i, j", "    if False:\n        for i, j"),
    ("pairs on all events", "chosen = [(s[0] == i) | (s[0] == j) for s in (fit, evaluation)]", "chosen = [s[0] >= 0 for s in (fit, evaluation)]"),
    ("pairs without their number", "ALPHA / (count * (count - 1) / 2))", "ALPHA)"),
    ("inconclusive new call reported as ok", "status = \"incomplete\" if a.new_mode and", "status = \"incomplete\" if False and"),
    ("old call ends with exit 3", "status = \"incomplete\" if a.new_mode and", "status = \"incomplete\" if"),
    ("undecided test beside a clear outcome", "asked = a.new_mode and undecided or outcome", "asked = outcome"),
    ("a new option not seen as new", "\n                      or a.group_col)", ")"),
    ("no warning on stderr", "file=sys.stderr)\n    return exit_code(status)", "file=sys.stdout if False else open(os.devnull, \"w\"))\n    return exit_code(status)"),
    ("outcome always on ECE", "    if lowest < RARE_PRIOR:", "    if lowest < 0:"),
    ("prior without weights", "prior_fraction = float(uw[1][ey == 1].sum()) / net", "prior_fraction = float(np.mean(ey == 1)) if"
     " net > 0 else net"),
    ("density ratio not looked at", "    if semantics == \"density-ratio\":", "    if semantics == \"ratio\":"),
    ("metric not named", "validation.update(metric=\"log-loss\", ", "validation.update("),
    ("one p-value limit for all classes", "a.bins, ALPHA / count) for c, name", "a.bins, ALPHA) for c, name"),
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
    ("labels as numbers in the offset", "    y = np.asarray(y) == 1                              # as numbers, y and ~y would pick wrong events\n    target = ", "    target = "),
    ("fit sample that does not determine the map not reported", "if method != \"temperature\" and terms < MIN_ENTRIES:", "if False:"),
    ("doubtful temperature not reported", "if method == \"temperature\" and most < MIN_ENTRIES:", "if False:"),
    ("temperature judged by the terms of an offset", "most = max(t[\"fit_terms\"][\"slope\"]", "most = max(t[\"fit_terms\"][\"offset\"]"),
    ("temperature judged by the rarest class", "most = max(", "most = min("),
    ("slope of a Platt map not looked at", "t[\"fit_terms\"][\"offset\"] if method == \"isotonic\" else min(t[\"fit_terms\"].values())", "t[\"fit_terms\"][\"offset\"]"),
    ("fit terms after the map only", "fit_sample_terms((before[0], after[0]), *fit)", "fit_sample_terms((after[0], after[0]), *fit)"),
    ("second equation of the slope forgotten", "((z * rest, z * q), (z * z * q * rest,) * 2)", "((z * rest, z * q),)"),
    ("larger count of the fit sample", "return {name: min(values) for", "return {name: max(values) for"),
    ("bias brought in by the map not reported", "if t[\"after\"][\"verdict\"] == \"biased\" and before != \"biased\" and", "if False and"),
    ("scores kept although the map is better", " and t[\"change\"][\"verdict\"] != \"better\":", ":"),
    ("biased scores recommended", "        if \"biased\" in verdicts:\n            return", "        if False:\n            return"),
    ("scores of the file named after a prior change", "scores = \"the uncorrected scores\" if how is None", "scores = \"the uncorrected scores\" if True"),
    ("way to apply the prior change not told", "(\"\" if how is None else f\", without the fitted map ({how})\")", "\"\""),
    ("prior change not passed on, two classes", "\"--prior-ratio-change\", None if prior is None else", "\"--prior-ratio-change\", None if True else"),
    ("prior change not passed on, classes", "\"--class-prior-change\", None if not change else", "\"--class-prior-change\", None if True else"),
    ("undecided scores not reported as such", " if \"inconclusive\" in verdicts else \"\")", " if False else \"\")"),
    ("given prior change recommended again", "if how is None else \"check that prior change\"", "if True else \"check that prior change\""),
    ("map warnings not on stderr", "    for text in out[\"map_warnings\"]:", "    for text in ():"),
    ("map warning in the block of an old call", "(warnings if basis == \"log-odds\" else remarks).extend(advice)", "warnings.extend(advice)"),
    ("map warning kept from the block", "(warnings if basis == \"log-odds\" else remarks).extend(advice)", "remarks.extend(advice)"),
    ("scope not recorded", "\"scope\": \"classwise\", ", ""),
]
rows = []
for name, correct, broken in [d for d in DEFECTS if d[0] in sys.argv[5:] or not sys.argv[5:]][share::of]:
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
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", "-f", "tests.skills.hep_ml.test_calibration_multiclass"], cwd=copy,
                              capture_output=True, text=True)
        failing = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\S+)", done.stderr, re.M)))
        rows.append({"defect": name, "caught": bool(failing) if correct else not failing, "failing": failing})
        print(rows[-1], flush=True)
report_file.write_text(json.dumps(rows, indent=1))
print("not caught:", [r for r in rows if not r["caught"]])
sys.exit(not all(r["caught"] for r in rows))

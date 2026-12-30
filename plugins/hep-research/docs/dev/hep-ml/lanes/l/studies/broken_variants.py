"""Broken variants of compare_quantized_scores.py on a copy of the needed files: which tests catch each one?
Usage: broken_variants.py PLUGIN_ROOT WORK_DIR; prints one line per variant, exit 1 when one survives."""
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

root, work = Path(sys.argv[1]), Path(sys.argv[2])
SCRIPT, MODULE = "skills/hep-ml/scripts/compare_quantized_scores.py", "tests.skills.hep_ml.test_compare_quantized_scores"
PAGE = "skills/hep-ml/references/ml-analysis-validation-and-deployment.md"  # its example is a test
VARIANTS = [
    ("unchanged", "", ""),
    ("relative change with the error of the accepted events", "extra = z * abs(value) * math.sqrt(common)", "extra = z * (1 if quantity.startswith('relative') else abs(value)) * math.sqrt(common)"),
    ("change with the error of the accepted events", "_, down, up = scaled_limits(self.moves[self.moves > 0], -self.moves[self.moves < 0], layers, level)", "down = up = z * math.sqrt(2 * self.common_squares)"),
    ("counts instead of weights", "self.rows, self.weight, unit = rows, events[\"weight\"][rows], ", "self.rows, self.weight, unit = rows, np.ones(len(rows)), "),
    ("absolute weights in the efficiency", "self.net, self.sum_of_sizes = float(self.weight.sum())", "self.weight = self.size; self.net, self.sum_of_sizes = float(self.weight.sum())"),
    ("signed weights in the migrated fraction", "self.moved_sizes = members.per_unit(size, moved)", "self.moved_sizes = np.abs(members.per_unit(weight, moved))"),
    ("groups ignored in the cells", "evaluation._part(events[\"unit\"], rows)\n", "None\n"),
    ("groups ignored in the quantile", "return len(rows) if events[\"unit\"] is None else", "return len(rows) if True else"),
    ("pass on the central value", "if low <= limits[0] and limits[1] <= high:", "if low <= value <= high:"),
    ("fail on the central value", "return \"fail\" if corrected[0] > high or corrected[1] < low else", "return \"fail\" if value > high or value < low else"),
    ("no limit without a migrated event", "high.append(size * float(gammaincinv(count + 1, level)) - total)", "high.append(size * float(gammaincinv(count + 1, level)) - total if count > 0 else 0.0)"),
    ("size of an entry from few entries", "size = np.where(sums < MIN_ENTRIES * size * (1 - ROUNDING), np.maximum(size, layers.size), size)", "size = size + 0.0"),
    ("an event on the cut fails", "covered & (self.events[side] >= table[side][self.stratum])", "covered & (self.events[side] > table[side][self.stratum])"),
    ("cut of the reference for the quantized target", "        for number, rows in enumerate(self.rows):\n            if self.passing", "        self.cuts[\"quantized\"] = self.cuts[\"reference\"]\n        for number, rows in enumerate(self.rows):\n            if self.passing"),
    ("cut at a score, not between two", "return middle if following < middle <= lowest else lowest", "return lowest"),
    ("tied events divided", "np.append(falling[1:] != falling[:-1], True)", "np.append(falling[1:] <= falling[:-1], True)"),
    ("at most: the last cut below the target", "return int(np.argmax(above)) if above.any() else len(efficiency)", "return int(np.flatnonzero(~above)[-1]) + 1 if (~above).any() else 0"),
    ("weights ignored by the chosen cut", "np.where(self.events[\"class\"] == self.class_number, weight, 0.0)", "np.where(self.events[\"class\"] == self.class_number, 1.0, 0.0)"),
    ("choice of the cut without an error", "for i, j in self.pairs(number, 1 - part * CHOICE_SHARE / 6):", "for i, j in [tuple(self.passing[s][number] for s in (\"reference\", \"quantized\"))]:"),
    ("one layer for all weights", "    COUNT = 64\n", "    COUNT = 1\n"),
    ("empty layers left out", "used = layers.present | (sides[0][0] > 0)", "used = (layers.present & False) | (sides[0][0] > 0)"),
    ("only what was seen", "not_seen(*sides), 0.0)", "0.0)"),
    ("only what was not seen", "max(seen(sides[0], sides[1], True) - value, ", "max("),
    ("layer of the whole group left out", "sizes, nets = self.per_unit(self.size),", "sizes, nets = self.size,"),
    ("a few heavy events judged", "        return entries < MIN_ENTRIES * (1 - 1e-9)", "        return entries < 0"),
    ("no paired tests, looser side", "                low, high = (low, middle) if too_loose(", "                low, high = (low, middle) if False and too_loose("),
    ("no paired tests, tighter side", "                low, high = (middle + 1, high) if too_tight(", "                low, high = (middle + 1, high) if False and too_tight("),
    ("no marginal tests", "        keep[chosen] = True\n", "        keep[:] = True\n"),
    ("groups ignored in the marginal tests", "        w = weight[self.order]\n        if unit is None:", "        w = weight[self.order]\n        if True:"),
    ("error not divided: choice", "1 - part * CHOICE_SHARE / 6", "1 - part"),
    ("error not divided: limits", "cell.limits(quantity, 1 - part * (1 - CHOICE_SHARE))", "cell.limits(quantity, level)"),
    ("condition on the events of the target left out", "elif rarer < MIN_ENTRIES", "elif rarer < 0 * MIN_ENTRIES"),
    ("groups ignored in the condition", "sizes = np.abs(self.own[rows]) if unit is None else", "sizes = np.abs(self.own[rows]) if True else"),
    ("cut at which nothing passes is judged", "            if empty:\n", "            if False:\n"),
    ("only events at the end judged as clipped", "flags[\"beyond_the_range\"][rows])", "flags[\"clipped\"][rows])"),
    ("a zero taken as wrapped", "(raw > middle + step)", "(raw > middle)"),
    ("no warning for other overflow", "            if flags[key].any():\n", "            if key == \"wrapped\" and flags[key].any():\n"),
    ("clipped: every event at an end", "beyond, clipped = below | above, (at_low & below) | (at_high & above)", "beyond, clipped = below | above, at_low | at_high"),
    ("clipped: one step is beyond the end", "slack = step * (1 + 1e-6)", "slack = step * 0.5"),
    ("ends from the data judged", "if quantity == \"clipped_fraction\" and config[\"number_format\"] is None:", "if False:"),
    ("wrapped events not found", "wrapped = ((below & (raw > middle + step)) | (above & (raw < middle - step))) & ~clipped", "wrapped = below & above"),
    ("long format in single precision refused", "stored = SINGLE * max(abs(low), abs(high))", "stored = 0.0"),
    ("scores outside the format accepted", "if wrong.any():", "if False:"),
    ("sign bit forgotten", "2.0 ** (integer - entry[\"signed\"])", "2.0 ** integer"),
    ("logit of 1 taken as beyond every end", "LOGIT_OF_ONE = 16.6", "LOGIT_OF_ONE = 1e9"),
    ("order of the rows trusted", "order = np.argsort(ids, kind=\"stable\")", "order = np.arange(len(ids))"),
    ("different events accepted", "if len(left) != len(right) or (left != right).any():", "if False:"),
    ("repeated ids accepted", "if len(repeated):", "if False:"),
    ("ids compared as numbers", "return form, np.array(keys, dtype=str)", "return form, np.array([str(float(k)) for k in keys])"),
    ("missing scores ignored", "if missing.any() and config[\"missing_score\"] == \"refuse\":", "if False:"),
    ("infinite scores accepted", "if np.isinf(score).any():", "if False:"),
    ("columns of both files not compared", "if other.any():", "if False:"),
    ("unknown label left out", "        if unknown:\n", "        if False:\n"),
    ("empty cell passes", "    if value is None or limits is None:\n        return \"inconclusive\"", "    if value is None or limits is None:\n        return \"pass\""),
    ("empty bins skipped without a word", "config[\"empty_bins\"] == \"leave-out\"", "True"),
    ("a cut that separates nothing is judged", "elif separates_nothing[name][key[1]]:", "elif False:"),
    ("ratio from few accepted events", "entries = min(entries, self.effective_entries[\"accepted_by_reference\"])", "pass"),
    ("no correction for many cells", "corrected = 1 - (1 - level) / max(len(judged), 1)", "corrected = level"),
    ("change of the rejection with the sign of the efficiency", "a / b - 1 if relative", "b / a - 1 if relative"),
    ("hash of the file not checked", "if side[\"scores_sha256\"] != file_hash(path):", "if False:"),
    ("fold rule not compared", "for key in (\"score_kind\", \"score_columns\", \"fold_rule\"):\n            if", "for key in (\"score_kind\", \"score_columns\"):\n            if"),
    ("data without a region accepted", "if side[\"sample_kind\"] == \"data\" and", "if False and"),
    ("lowest rank for the quantile limit", "high = int(binom.ppf(level, units, probability)) + 1", "high = int(units * probability)"),
    ("single precision at the cut", "evaluation._comparable_edges(np, events[side], [cut])[0]", "cut"),
    ("missing tolerance guessed", "if not given or (", "if (")]


def outcome(item):
    number, (title, old, changed) = item
    text = (root / SCRIPT).read_text()
    if old and text.count(old) != 1:
        return title, None, [f"the text to replace occurs {text.count(old)} times"]
    place = work / f"variant{number}"
    for part in ("core", "contracts", "tests/__init__.py", "tests/skills/__init__.py", "tests/skills/hep_ml", "skills/hep-ml"):
        source = root / part
        if source.is_dir():
            shutil.copytree(source, place / part, ignore=shutil.ignore_patterns("__pycache__", "*.md"))
        elif source.is_file():
            (place / part).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, place / part)
    shutil.copy(root / PAGE, place / PAGE)
    (place / SCRIPT).write_text(text.replace(old, changed) if old else text)
    res = subprocess.run([sys.executable, "-B", "-m", "unittest", MODULE], cwd=place, capture_output=True, text=True, timeout=900)
    caught = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", res.stderr, re.M)))
    shutil.rmtree(place)
    return title, res.returncode, caught


work.mkdir(parents=True, exist_ok=True)
good = True
with ThreadPoolExecutor(4) as pool:
    for title, code, caught in pool.map(outcome, enumerate(VARIANTS)):
        fits = (code == 0) if title == "unchanged" else bool(code) and bool(caught)
        good &= fits
        print(f"{'ok ' if fits else 'BAD'} {title}: {'passes' if code == 0 else 'caught by ' + ', '.join(caught)}", flush=True)
sys.exit(not good)

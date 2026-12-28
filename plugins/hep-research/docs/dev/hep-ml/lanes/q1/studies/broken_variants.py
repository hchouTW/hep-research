"""Broken variants of correct_inputs.py on a copy of the needed files: which tests catch each one?
Usage: broken_variants.py PLUGIN_ROOT WORK_DIR [TASK TASKS [NUMBERS]] (3,5,37-58: only these); one line per variant, exit 1 when one survives."""
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

root, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
task, tasks = (int(a) for a in sys.argv[3:5]) if len(sys.argv) > 3 else (0, 1)
SCRIPT, MODULE = "skills/hep-ml/scripts/correct_inputs.py", "tests.skills.hep_ml.test_correct_inputs"
JUDGED = 'domain, parts["events"][1], parts["target"][1], (events, target)'
LIMIT = 1000     # seconds for one variant; the unchanged script takes about 150
VARIANTS = [
    ("unchanged", "", ""),
    ("closure on the derivation rows", JUDGED, 'domain, events, target, (events, target)'),
    ("matching fitted on the judged rows", JUDGED, 'domain, parts["events"][1], parts["target"][1], (parts["events"][1], parts["target"][1])'),
    ("matching of the validation sample on itself", "other = tuple(take(s, p != side)", "other = tuple(take(s, p == side)"),
    ("simulation conditioned on corrected features", "np.column_stack([C[rows], Y[rows][:, :n]])", "np.column_stack([C[rows], done[:, :n]])"),
    ("data conditioned on uncorrected features", "np.column_stack([C[rows], done[:, :n]]),", "np.column_stack([C[rows], Y[rows][:, :n]]),"),
    ("simulation and data exchanged", "moved = move(simulated, real, feature,", "moved = move(real, simulated, feature,"),
    ("no chain", 'before = Y[:, :k] if config["chained"] else Y[:, :0]', "before = Y[:, :0] * 0 if k == 0 else Y[:, :k] * 0"),
    ("absolute weights in the closure", 'result = compare_samples(corrected, target,', 'result = compare_samples({**corrected, "w": abs(corrected["w"])}, target,'),
    ("absolute weights in training", "    if (w >= 0).all():\n        return w * counts", "    return abs(w) * counts"),
    ("negative weights of training set to zero", "    if (w >= 0).all():\n        return w * counts", "    return np.maximum(w, 0) * counts"),
    ("conditions not matched", '        events = {**events, "w": events["w"] * factor}', "        pass"),
    ("groups ignored in the errors", '    g = np.unique(sample["g"], return_inverse=True)[1]\n    n =', '    g = np.arange(len(sample["g"]))\n    n ='),
    ("groups split between the halves", 'codes, g = np.unique(sample["g"], return_inverse=True)', 'codes = g = np.arange(len(sample["g"]))'),
    ("inconclusive reported as closes", "        verdict = UNDECIDED\n        blocking = next(", "        verdict = CLOSES\n        blocking = next("),
    ("closes without the error", 'CLOSES if entry["upper"] < entry["tolerance"]', 'CLOSES if entry["value"] < entry["tolerance"]'),
    ("does-not-close without the error", 'OPEN if entry["lower"] > entry["tolerance"]', 'OPEN if entry["value"] > entry["tolerance"]'),
    ("validation sample ignored", 'verdicts = {closure["verdict"], validation["verdict"]}', 'verdicts = {closure["verdict"]}'),
    ("replicas without resampling", "tuple(group_counts(s, rng) for s in (events, target))))", "tuple(group_counts(s, rng) * 0 + 1 for s in (events, target))))"),
    ("random number from the row number", "[fold_rules.group_fraction(key, salt) for key in keys]", "[fold_rules.group_fraction(str(i), salt) for i in range(len(keys))]"),
    ("repeated ids accepted", "if len(set(keys)) != len(keys):", "if False:"),
    ("range of the conditions not checked", '(C < s["condition_low"]) | (C > s["condition_high"])', "C != C"),
    ("gaps of the conditions not checked", "far |= tree.query", "far &= tree.query"),
    ("features outside not flagged", 'beyond(Y, "feature")', 'beyond(Y, "feature") & False'),
    ("spike rows get the lower edge of their level", "np.log1p(-spike_s * uniform)", "np.log1p(-spike_s * 0)"),
    ("spike fraction of data ignored", "stays = -np.expm1(log_v) < spike_d", "stays = -np.expm1(log_v) < spike_s"),
    ("tails cut at the outermost quantile", "self.bounded(np.where(above, high, np.where(below, low, y)), s)", "self.bounded(y, s)"),
    ("bounds ignored", 'state.update(low=low, high=high)', 'state.update(low=None, high=None)'),
    ("background not added to the bound", "+ max(exact - float(difference.max()), 0.0) + bias", "+ max(exact - float(difference.max()), 0.0)"),
    ("few effective groups accepted", "if min(effective) < MIN_GROUPS:", "if min(effective) < 0:"),
    ("hashes of the trees not checked", "if digest(contents[name]) != wanted:", "if False:"),
    ("record not checked", 'if record.pop("content_sha256", None) != content_digest(record):', 'if record.pop("content_sha256", None) is None:'),
    ("stored verdict ignored", 'status, labels = record["status"], sorted({*record["status_labels"], args.status})', 'status, labels = "ok", [args.status]'),
    ("conditions that differ blamed on the correction", 'if OPEN in states["condition"]:', "if False:"),
    ("bins of the conditions ignored", "    for cut, masks in selections:", "    for cut, masks in selections[:1]:"),
    ("undeclared spike accepted", "if share > REPEATED_SHARE and counts.max() > 5:", "if False:"),
    ("shared rows accepted", "if share > SHARED_SHARE:", "if share > 1:"),
    # lines of review round 1
    ("declared bound beside a spike ignored", "low = spike_at * sign if low is None else max(low, spike_at * sign)", "low = spike_at * sign"),
    ("other values may equal the spike", '(s["high"], np.minimum), (s["least"], np.maximum))', '(s["high"], np.minimum))'),
    ("whole numbers not kept inside", 'np.minimum(moved, feature["upper"])', 'np.minimum(moved, feature["upper"] + 1)'),
    ("bounds of whole numbers not made whole", 'if full["kind"] == "integer":       #', "if False:  #"),
    ("spike counted in the ranges", 'bodies = [y[y != f["spike_at"]] if f["kind"] == "spike" else y for', "bodies = [y for"),
    ("spike flagged as outside", '~s[f"{side}_has_spike"], (values', "True, (values"),
    ("other side of the spike accepted", '* simulated.state["sign"] < 0).any():', '* simulated.state["sign"] < 0).all():'),
    ("cut not compared", '    for cut in config["cuts"]:\n', '    for cut in []:\n'),
    ("cut with few rows closes", "for side, reason in ((0, ", "for side, reason in ((1, "),
    ("cut that few rows fail closes", '(1, "too-few-rows-fail-the-cut")', '(0, "too-few-rows-fail-the-cut")'),
    ("few rows carry the error and close", " for w, _ in parts) < MIN_CARRIERS:", " for w, _ in parts) < 0:"),
    ("groups counted for the 25 rows", "min(effective_groups(w) for w, _ in parts)", "min(effective_groups(w, g) for w, g in parts)"),
    ("few groups carry the error and close", " for w, g in parts) < MIN_GROUPS else None", " for w, g in parts) < 0 else None"),
    ("rows of either column carry a correlation", "chosen &= code", "chosen = code"),
    ("columns of the reason not named", "where = blocking and {", "where = None and {"),
    ("one warning per repeated value", 'len(marks)} repeated', '1} repeated'),
    ("reason of a cut ignored", ' and not entry["reason"] else', " else"),
    ("background not added for cuts", 'if statistic != "correlation" else 0.0', 'if statistic == "ks" else 0.0'),
    ("tolerance of the cut ignored", 'cut["tolerance"] if statistic == "cut" else config', 'config["tolerances"]["ks"] if statistic == "cut" else config'),
    ("upper edge of the last bin lost", '| ((high == edges[-1]) & (s["C"][:, i] == high))', ""),
    ("data accepted for correction", "        if file_digest(existing_file(path)) in data_hashes:", "        if False:"),
    ("data of the validation sample accepted", 'for p in (args.target, base / config["validation"]["target"])}', "for p in (args.target,)}"),
    ("marks in --apply not named", '            notes += table["marks"]\n', "            pass\n"),
    ("marks in the samples not named", 'repeated_marks(body, feature["kind"] == "integer"))', "[])"),
    ("rows compared as stored", '.astype(np.float32) + np.float32(0)', " + 0.0"),
    ("equal ids not named", "            if same > SHARED_SHARE:", "            if same > 1:"),
    ("state of a stored correction not tried", "        for chain in chains:\n            corrected = chain.correct(C, Y,", "        for chain in []:\n            corrected = chain.correct(C, Y,"),
    ("unexpected error ends with 1", '    except Exception as exc:  # exit 1', '    except ArithmeticError if False else MemoryError as exc:  # exit 1'),
    ("large numbers accepted", "> LARGEST_VALUE).any():", "> 1e307).any():"),
]
if len(sys.argv) > 5:
    ends = [part.split("-") for part in sys.argv[5].split(",")]
    VARIANTS = [VARIANTS[i] for e in ends for i in range(int(e[0]), int(e[-1]) + 1)]


def outcome(number, title, old, changed):
    text = (root / SCRIPT).read_text()
    if old and text.count(old) != 1:
        return None, [f"the text to replace occurs {text.count(old)} times"]
    place = work / f"variant{number}"
    shutil.copytree(root, place, ignore=shutil.ignore_patterns("__pycache__", "*.md"))
    (place / SCRIPT).write_text(text.replace(old, changed) if old else text)
    run = subprocess.Popen([sys.executable, "-B", "-X", "faulthandler", "-m", "unittest", "-f", "--durations", "3", MODULE], cwd=place,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        text = run.communicate(timeout=LIMIT)[1]
    except subprocess.TimeoutExpired:
        run.send_signal(signal.SIGABRT)     # writes the stack; a run that is only long is not caught
        print(run.communicate()[1][-3000:], file=sys.stderr, flush=True)
        shutil.rmtree(place)
        return None, [f"no end after {LIMIT} s"]
    shutil.rmtree(place)
    print(title, re.findall(r"^([\d.]+s) +(\w+)", text, re.M), file=sys.stderr, flush=True)
    return run.returncode, sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", text, re.M)))


work.mkdir(parents=True, exist_ok=True)
good = True
for number in range(task, len(VARIANTS), tasks):
    title, old, changed = VARIANTS[number]
    code, caught = outcome(number, title, old, changed)
    fits = (code == 0) if title == "unchanged" else bool(code) and bool(caught)
    good &= fits
    print(f"{'ok ' if fits else 'BAD'} {title}: {'passes' if code == 0 else 'caught by ' + ', '.join(caught) if code else caught[0]}", flush=True)
sys.exit(not good)

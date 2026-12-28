"""Broken variants of correct_inputs.py on a copy of the needed files: which tests catch each one?
Usage: broken_variants.py PLUGIN_ROOT WORK_DIR [TASK TASKS]; one line per variant, exit 1 when one survives."""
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
    ("inconclusive reported as closes", "        verdict = UNDECIDED\n        reason = next(", "        verdict = CLOSES\n        reason = next("),
    ("closes without the error", 'CLOSES if entry["upper"] < entry["tolerance"]', 'CLOSES if entry["value"] < entry["tolerance"]'),
    ("does-not-close without the error", 'OPEN if entry["lower"] > entry["tolerance"]', 'OPEN if entry["value"] > entry["tolerance"]'),
    ("validation sample ignored", 'verdicts = {closure["verdict"], validation["verdict"]}', 'verdicts = {closure["verdict"]}'),
    ("replicas without resampling", "tuple(group_counts(s, rng) for s in (events, target))))", "tuple(group_counts(s, rng) * 0 + 1 for s in (events, target))))"),
    ("random number from the row number", "[fold_rules.group_fraction(key, salt) for key in keys]", "[fold_rules.group_fraction(str(i), salt) for i in range(len(keys))]"),
    ("repeated ids accepted", "if len(set(keys)) != len(keys):", "if False:"),
    ("range of the conditions not checked", '(C < s["condition_low"]) | (C > s["condition_high"])', "C != C"),
    ("gaps of the conditions not checked", "far |= tree.query", "far &= tree.query"),
    ("features outside not flagged", '(Y < s["feature_low"]) | (Y > s["feature_high"])', "Y != Y"),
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
]


def outcome(number, title, old, changed):
    text = (root / SCRIPT).read_text()
    if old and text.count(old) != 1:
        return None, [f"the text to replace occurs {text.count(old)} times"]
    place = work / f"variant{number}"
    shutil.copytree(root, place, ignore=shutil.ignore_patterns("__pycache__", "*.md"))
    (place / SCRIPT).write_text(text.replace(old, changed) if old else text)
    run = subprocess.Popen([sys.executable, "-B", "-X", "faulthandler", "-m", "unittest", "--durations", "3", MODULE], cwd=place,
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

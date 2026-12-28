"""One defect at a time in a copy of search_hyperparameters.py; every one must be caught by a test.
Usage: broken_variants.py PLUGIN_ROOT OUT.json [PART PARTS [BEGINNING OF A NAME]...]"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root, report_file = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
part, parts = (int(v) for v in sys.argv[3:5]) if len(sys.argv) > 3 else (0, 1)
script = "skills/hep-ml/scripts/search_hyperparameters.py"
STUB, FOLDS, BDT, NETWORK, BATCH = "SearchWithAStub", "NumbersAndFolds", "SearchOfABdt", "SearchOfANetwork", "BatchCampaign"
DEFECTS = [
    ("folds of rows, not of groups", 'fold = folds_of(sample["group"],', 'fold = folds_of(sample["id"],', [FOLDS]),
    ("one salt for outer and inner folds", 'f"{cfg[\'seed\']}:inner:{name}", cfg["folds"])\n            check', 'f"{cfg[\'seed\']}:outer", cfg["folds"])\n            check', [FOLDS]),
    ("absolute weights in the objective", 's, w[None, :])[0])', 's, abs(w)[None, :])[0])', [FOLDS]),
    ("absolute weights in the significance", 'background = np.where(y == 0, w, 0.0)', 'w = abs(w); background = np.where(y == 0, w, 0.0)', [FOLDS]),
    ("pooled AUC", 'math.fsum(per_fold) / folds if cfg["objective"] == "auc" else metric_value("rmse",', 'metric_value(cfg["objective"],', [FOLDS]),
    ("ties split into cuts", 'order = np.lexsort((w, y, -s))', 'order = np.argsort(-s, kind="stable"); np = type("N", (), {**vars(np), "append": staticmethod(lambda a, v: numpy().ones(len(a) + 1, bool))})', [FOLDS]),
    ("minimum and maximum exchanged", 'sign = -1.0 if cfg["direction"] == "maximize"', 'sign = -1.0 if cfg["direction"] == "minimize"', [STUB]),
    ("failed trial promoted", 'if r["search"] == search and r["status"] == "ok"), key=lambda r: (sign * r["objective"]', 'if r["search"] == search), key=lambda r: (sign * (r["objective"] or 9.0)', [STUB]),
    ("winner from all rounds", 'best = ranked(cfg, name, rounds[-1][0])[:1]', 'best = ranked(cfg, name, records)[:1]', [STUB]),
    ("missing trials ignored", 'and not missing\n', '\n', [STUB]),
    ("failures not counted", '**counts, "missing"', '"ok": counts["ok"], "missing"', [STUB]),
    ("record of a failed trial not written", 'record.update(status=exc.status, reason=str(exc))', 'raise InputError(str(exc))', [STUB]),
    ("timeout not applied", 'trainer_run.communicate(timeout=timeout)', 'trainer_run.communicate(timeout=None)', [STUB]),
    ("undefined objective accepted", 'if not is_number(value):', 'if False:', [STUB]),
    ("recorded trials trained again", 'again = set(missing) |', 'again = {t["id"] for t in trials} |', [STUB]),
    ("record of another trial accepted", 'elif any(record.get(k) != v for k, v in trial.items()):', 'elif False:', [STUB]),
    ("every round has the full budget", '"budget": b} for r, b in enumerate(budgets)', '"budget": budgets[-1]} for r, b in enumerate(budgets)', [STUB]),
    ("points move when trials are added", 'np.random.default_rng([cfg["seed"], i])', 'np.random.default_rng([cfg["seed"], i, cfg["trials"]])', [STUB]),
    ("log range drawn linearly", 'elif r["kind"] == "log":', 'elif r["kind"] == "logarithm":', [STUB]),
    ("upper end of an integer range never drawn", '(r["high"] - r["low"] + 1)', '(r["high"] - r["low"])', [STUB]),
    ("chunk records shifted", 'planned = trials[chunk["start"]:chunk.get("stop")]', 'planned = trials[:chunk.get("stop") - chunk["start"]]', [BATCH]),
    ("disagreeing chunk accepted", '!= without_time(record):', '!= without_time(record) and False:', [BATCH]),
    ("missing chunk not noticed", 'else:\n            missing.append(trial["id"])', 'else:\n            pass', [BATCH, STUB]),
    ("unused events in the search", '**{f"outer{k}": (outer != int(k), outer == int(k)) for k in names}', '**{f"outer{k}": (everything, outer == int(k)) for k in names}', [FOLDS]),
    ("confirmation model sees the unused events", 'fold = np.repeat([0, 1], [len(searched["y"]), len(unused["y"])])', 'fold = np.repeat([0, 1], [len(searched["y"]), len(unused["y"])]); fold[-len(unused["y"]) // 2:] = 0; fold[:len(unused["y"]) // 2] = 1', [BDT]),
    ("scores of the other fold model", 'hashes[-1]}', 'hashes[0]}', [BDT]),
    ("shared groups accepted", 'if shared := shared_groups(cfg, searched["group"], other["group"], case_counts):', 'if shared := []:', [BDT, FOLDS]),
    ("same model for every replica accepted", 'if len(set(hashes)) == len(hashes) and len(', 'if True or len(', [BDT]),
    ("groups never resampled", 'events["w"][:len(index)] *= copies', 'copies = copies * 0 + 1', [BDT]),
    ("inconclusive called no better", '    if high < smallest:', '    if True:', [FOLDS]),
    ("no better by the design alone", '    if high < smallest:', '    if detectable <= smallest:', [FOLDS]),
    ("effect seen at the level 0.95 only", '(1.0 - (1.0 - result["level"]) / 2.0, 0.80)', '(0.975, 0.80)', [FOLDS]),
    ("later confirmation at the first level", 'else 1.0 - (1.0 - level) / (number + lost)', 'else level', [BDT]),
    ("later confirmation without a label", 'repeated = [REPEATED] if others or lost else []', 'repeated = []', [BDT]),
    ("no label when only the scores of an earlier confirmation are left", 'repeated = [REPEATED] if others or lost else []', 'repeated = [REPEATED] if others else []', [BDT]),
    ("the winner left out of the key", 'if args.confirm_data else None, tested])', 'if args.confirm_data else None])', [BDT]),
    ("winner of the record left out", '"winners": winners,', '"winners": None,', [BDT]),
    ("verdict overwritten", '    if stored.get("verdict") is None:', '    if True:', [BDT]),
    ("another result of a recorded confirmation accepted", '    if stored["verdict"] != result["verdict"] or not', '    if False and not', [BDT]),
    ("confirmations without a record not noticed", 'return sorted(found - {', 'return sorted(set() - {', [BDT]),
    ("confirmations without a record do not count", 'len(without_record(document, folder, key))', '0', [BDT]),
    ("confirmations without a record only in confirm", '**({"warnings": lost} if lost else {})}', '}', [BDT]),
    ("confirmation registered at its end only", '    record = register_confirmation(document, folder, key, source, args.confirm_data, tested)\n', '    record = {"number": 1, "key": key, "level": 0.9}\n', [BDT]),
    ("names: groups compared as text", '(name if name in known else rounded(name))', '(name if name in known else None)', [FOLDS]),
    ("names: one neighbour only", 'max(place - 1, 0):place + 2]', 'max(place - 1, 0):place]', [FOLDS]),
    ("names: neighbours not compared at all", 'in written[max(place - 1, 0):place + 2]', 'in written[:0]', [FOLDS]),
    ("names: a neighbour need not be a rounded form", 'abs(value) and is_rounded(k, name)), None)', 'abs(value)), None)', [FOLDS]),
    ("names: no line when case counts", '    if case_counts:\n', '    if False:\n', [FOLDS]),
    ("names: numbers near each other taken as the same", 'if near is None or is_rounded(near, name):', 'if True:', [FOLDS]),
    ("rounding to single precision not recognized", 'float(np.float32(float(x)))', 'float(x)', [FOLDS]),
    ("rounding to the decimals not recognized", 'if abs(x - y) <= Decimal(1)', 'if False and Decimal(1)', [FOLDS]),
    ("names: case ignored though the known names differ in it", 'for names in (known, others) for n, count', 'for names in (others,) for n, count', [FOLDS]),
    ("names: case ignored though the other names differ in it", 'for names in (known, others) for n, count', 'for names in (known,) for n, count', [FOLDS]),
    ("ids not compared", '    if cfg["id"]:\n        if same', '    if False:\n        if same', [FOLDS]),
    ("copied rows accepted", 'if probability < COPIES_BY_CHANCE:', 'if False:', [FOLDS]),
    ("copied rows compared in double precision", '.astype(np.float32)\n    rows[rows == 0]', '.astype(np.float32 if False else float).view(np.float32)\n    rows[rows == 0]', [FOLDS]),
    ("repetition by chance refused", 'if probability < COPIES_BY_CHANCE:', 'if found:', [FOLDS]),
    ("chance: limit of places drawn with replacement", 'terms = ways_first + ways_second[::-1] + odds * np.arange(times + 1)', 'return 1.0 - 2.0 ** (1.0 - times)', [FOLDS]),
    ("chance: tables of equal odds only", 'odds = math.log(second / first) + np.linspace(-8.0, 8.0, 641)[:, None]', 'odds = np.zeros((1, 1))', [FOLDS]),
    ("chance: more places than a table has", 'if times > min(first, second, 59):', 'if times > 59:', [FOLDS]),
    ("chance: repetitions inside a group left out", 'found, again = int(shared[value[count:]].sum()), times > 1', 'found, again = int(shared[value[count:]].sum()), (times > 1) & (shared | (np.bincount(np.unique(value * (group.max() + 1) + group) // (group.max() + 1)) > 1))', [FOLDS]),
    ("chance: values of one group taken as independent", ' / np.minimum(alike[index.ravel()], 10).mean()', '', [FOLDS]),
    ("chance: a copied run counts once", 'np.minimum(alike[index.ravel()], 10).mean()', 'alike[index.ravel()].mean()', [FOLDS]),
    ("chance: repetitions inside one table ignored", 'int(shared[value[count:]].sum()), times > 1', 'int(shared[value[count:]].sum()), shared', [FOLDS]),
    ("chance: frequency of the values ignored", 'chance_of_both(int(t), count', 'chance_of_both(2, count', [FOLDS]),
    ("number of identical rows not reported", '    if found:\n        unknown.append(f"content', '    if False:\n        unknown.append(f"content', [FOLDS]),
    ("other model trained on the unused events alone", 'both = np.append(fold, np.ones(len(searched["y"]), int))', 'both = np.append(fold, np.zeros(len(searched["y"]), int))', [BDT]),
    ("training not ended by a signal", '    for program in list(STARTED):\n        end_program(program)\n', '', [STUB]),
    ("stopped training recorded as failed", '    if STOPPED:\n        raise Interrupted(STOPPED[0])\n    return subprocess', '    return subprocess', [STUB]),
    ("beginning of an option accepted", 'if o.startswith(key)):', 'if False):', [STUB]),
    ("stored failure kept against a success", 'elif record["status"] == "ok" and stored["status"] != "ok":', 'elif False:', [BATCH]),
    ("failure of a retried trial refused", 'elif record["status"] == stored["status"] == "ok" and', 'elif', [BATCH]),
    ("chunk size forgotten", 'max(campaign_files(out, args.round), key=chunk_size_of)', 'min(campaign_files(out, args.round), key=chunk_size_of)', [BATCH]),
    ("interval not widened", 'difference + widening * (end - difference)', 'difference + (end - difference)', [FOLDS]),
    ("sensitivity not widened", 'detectable = widening * seen', 'detectable = seen', [FOLDS]),
    ("widening left out for outer folds", 'math.sqrt(1.0 + len(samples) / (len(samples) - 1.0)) if pooled else 1.0', '1.0', [BDT]),
    ("validity from the number of groups", 'found.append(float(total.sum() ** 2 / (total ** 2).sum()) if total.sum() > 0 else 0.0)', 'found.append(float((total != 0).sum()))', [FOLDS]),
    ("validity from absolute weights", 'weights=w[rows], minlength=1)', 'weights=abs(w)[rows], minlength=1)', [FOLDS]),
    ("few groups accepted", '    if effective < MIN_EFFECTIVE_GROUPS:', '    if False:', [FOLDS]),
    ("label removed without unused events", 'raise Stop("incomplete", verdict="inconclusive", status_labels=list(dict.fromkeys([args.status, BIASED])), **head,\n                   reason="no events', 'raise Stop("incomplete", verdict="inconclusive", status_labels=[args.status], **head,\n                   reason="no events', [STUB]),
    ("missing backend recorded as a failed trial", 'if report.get("status") == "missing-dependency" or', 'if False and', [BDT]),
    ("cut chosen on the counted events", 'choose, count = half == k, half != k', 'choose, count = half == k, half == k', [FOLDS]),
    ("single-precision sentinels missed", 'float(np.float32(sentinels[name]))', 'float(sentinels[name])', [FOLDS]),
    ("single-precision groups accepted", 'if table[name].dtype.kind == "f" and (np.abs', 'if False and (np.abs', [FOLDS]),
    ("group in two splits accepted", '    if len(pairs) != len(set(events["group"].tolist())):', '    if False:', [FOLDS]),
    ("validation part by rows", 'fold_rules.group_fraction(str(g), f"{salt}:validation:{k}") < fraction for g in names])[index]', 'fold_rules.group_fraction(str(g), f"{salt}:validation:{k}") < fraction for g in range(len(index))])', [NETWORK]),
    ("budget not given to the trainer", 'if budget is not None and cfg["trainer"] != "none":', 'if False:', [NETWORK]),
    ("best fold instead of the mean", 'math.fsum(per_fold) / folds if', 'max(per_fold) if', [FOLDS]),
]

if sys.argv[5:]:
    DEFECTS = [d for d in DEFECTS if d[0].startswith(tuple(sys.argv[5:]))]

rows = []
source = (root / script).read_text()
with tempfile.TemporaryDirectory() as name:
    copy = Path(name) / "plugin"
    for folder in ("skills/hep-ml", "core", "contracts", "adapters", "tests/skills/hep_ml", "tests/adapters", ".claude-plugin"):
        if (root / folder).is_dir():
            shutil.copytree(root / folder, copy / folder)
    for path in [*root.glob("tests/*.py"), *root.glob("tests/skills/*.py")]:
        shutil.copy(path, copy / path.relative_to(root))
    module = "tests.skills.hep_ml.test_search_hyperparameters"

    def tests(classes):
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", *(f"{module}.{c}" for c in classes)], cwd=copy, capture_output=True, text=True)
        return done.returncode, re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M)
    code, failed = tests([STUB, FOLDS, BDT, NETWORK, BATCH] if part == 0 else [STUB])
    rows.append({"variant": "none (the script as it is)", "exit": code, "failed_tests": failed, "ok": code == 0})
    for name, correct, broken, classes in DEFECTS[part::parts]:
        if source.count(correct) != 1:
            rows.append({"variant": name, "ok": False, "problem": f"found {source.count(correct)} times"})
            continue
        (copy / script).write_text(source.replace(correct, broken))
        code, failed = tests(classes)
        rows.append({"variant": name, "exit": code, "failed_tests": sorted(set(failed)), "ok": code != 0 and bool(failed)})
report_file.write_text(json.dumps({"variants": len(rows) - 1, "killed": sum(r["ok"] for r in rows[1:]), "rows": rows}, indent=1))
print(json.dumps([r for r in rows if not r["ok"]], indent=1))
sys.exit(not all(r["ok"] for r in rows))

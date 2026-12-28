"""Broken variants on copies of the needed files: which tests of join JN-3 catch each one?
Usage: broken_variants.py PLUGIN_ROOT WORK_DIR [PROCESSES [TITLE_PART]]; prints one line per variant, exit 1 when one survives."""
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ONE_THREAD = dict.fromkeys(("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"), "1")
root, work = Path(sys.argv[1]), Path(sys.argv[2])
ML, TESTS = "skills/hep-ml/", "tests.skills.hep_ml."
TEMPLATES, CHECK, NETWORK, TRAINER, LOOP, EVENTS = (
    ML + "scripts/score_systematics.py", ML + "scripts/check_training_inputs.py", ML + "assets/inference.py",
    ML + "assets/train_classifier.py", ML + "assets/training_loop.py", ML + "assets/training_data.py")
CHAIN, HAND, SETS, TASKS, COLUMNS, INPUTS = (TESTS + name for name in (
    "test_join_network_chain", "test_score_systematics", "test_inference_set_models", "test_train_classifier_tasks", "test_training_data_columnar",
    "test_check_training_inputs"))
MAPS, ARRAYS, SPLIT, TRAINED = (f"{CHAIN}.NetworkChain.{name}" for name in (
    "test_calibration_and_templates", "test_set_models_on_arrays", "test_check_with_the_real_split_test", "test_training_events_in_templates"))
VARIANTS = [
    ("unchanged, chain", CHAIN, TEMPLATES, "", ""),
    ("unchanged, templates", HAND, TEMPLATES, "", ""),
    ("unchanged, inference", SETS, TEMPLATES, "", ""),
    ("unchanged, trainer", TASKS, TEMPLATES, "", ""),
    ("unchanged, columns", COLUMNS, TEMPLATES, "", ""),
    ("unchanged, input check", INPUTS, TEMPLATES, "", ""),
    # the chain
    ("map without its prior change", MAPS, NETWORK, "    if prior:\n        z = z + math.log(float(prior))\n", ""),
    ("vector map without offsets", MAPS, NETWORK, 'z * np.asarray(par["scale"]) + np.asarray(par["offset"])', 'z * np.asarray(par["scale"])'),
    ("temperature multiplies", MAPS, NETWORK, 'z = z / par["temperature"] if method', 'z = z * par["temperature"] if method'),
    ("particles not cut to max_particles", ARRAYS, NETWORK, 'first_particles(particles, mask, kind["max_particles"])', "(particles, mask)"),
    ("particles not standardized", ARRAYS, NETWORK, "apply_particle_preprocessing(cut, kept, steps, names)", "cut"),
    ("event features without preprocessing", ARRAYS, NETWORK, "event_inputs = apply_preprocessing(x, steps, features)",
     'event_inputs = apply_preprocessing(x, [s for s in steps if s["step"] == "missing-values"], features)'),
    ("ids go through a float", ARRAYS, NETWORK, "return [str(v) for v in cells[id_col].tolist()]", "return [str(int(float(v))) for v in cells[id_col].tolist()]"),
    ("the real split test is not found", SPLIT, CHECK, "from domain_shift_report import split_test as run_test", "from domain_shift_report import no_test as run_test"),
    # one rule for sentinels
    ("sentinel in double precision only", COLUMNS, EVENTS, "return np.isin(values, numbers + [", "return np.isin(values, numbers + 0 * ["),
    ("far sentinel becomes infinite", COLUMNS, EVENTS, "if abs(s) <= FLOAT32_ROUNDS_TO_FINITE", "if True"),
    ("the largest float32 counts as out of range", COLUMNS, EVENTS, "3.4028235677973366e38", "3.4028234e38"),
    ("far sentinel becomes infinite, inference", SETS, EVENTS, "if abs(s) <= FLOAT32_ROUNDS_TO_FINITE", "if True"),
    ("the check has no value for nan", INPUTS, CHECK, "    if math.isnan(declared):", "    if False:"),
    ("the check compares in double precision", INPUTS, CHECK, "return is_sentinel(values, [declared])", "return values == declared"),
    # training events in inference.py
    ("no warning for training events", SETS, NETWORK, 'if not record["train"]:', "if True:"),
    ("validation events warn too", SETS, NETWORK, 'if not record["train"]:', 'if not (record["train"] or record["val"]):'),
    ("declared data warn too", SETS, NETWORK, 'if not (args.sample_kind == "data" or args.status == "observed"):', "if True:"),
    ("rows of an undeclared kind do not warn", SETS, NETWORK, 'if not (args.sample_kind == "data" or args.status == "observed"):',
     'if declared["sample_kind"] != "data":'),
    ("the recorded manifest is not used", SETS, NETWORK, "named if recorded and isinstance(named, str) else None", "None"),
    ("the recorded manifest is used without a hash", SETS, NETWORK, "named if recorded and isinstance(named, str) else None", "named"),
    ("the given manifest is not used", SETS, NETWORK, "for path in (given, named", "for path in (None, named"),
    ("the hash is not compared", SETS, NETWORK, "if recorded and \"sha256:\" + hashlib.sha256(content).hexdigest() != recorded:", "if False:"),
    ("ids compared as text", SETS, NETWORK, "keys, listed = [canonical_key(i) for i in ids], {name: set(map(canonical_key, part))",
     "keys, listed = [str(i) for i in ids], {name: set(map(str, part))"),
    ("training and validation exchanged", SETS, NETWORK, 'parts = {"train": manifest["train"], "val": manifest.get("val", manifest.get("validation", []))}',
     'parts = {"val": manifest["train"], "train": manifest.get("val", manifest.get("validation", []))}'),
    ("distinct ids counted, not the listed ones", SETS, NETWORK, "sum(k in part for k in keys)", "len(part)"),
    ("rounded ids are compared", SETS, NETWORK, "    if not exact:", "    if False:"),
    ("rounded ids: limit of float64 for float32", SETS, NETWORK, "np.finfo(cells[args.id_col].dtype).nmant", "52"),
    ("rounded ids: every float column", SETS, NETWORK, "(np.abs(cells[args.id_col]) >= limit).any()", "True"),
    ("a manifest that is no JSON file ends the run", SETS, NETWORK, 'except ValueError as exc:\n            return None, f"{path} is no', 'except KeyError as exc:\n            return None, f"{path} is no'),
    ("a manifest without lists ends the run", SETS, NETWORK, "if not all(isinstance(part, list) for part in parts.values()):", "if False:"),
    ("a manifest without a training part ends the run", SETS, NETWORK, 'if not isinstance(manifest, dict) or "train" not in manifest:', "if False:"),
    ("ids that cannot be compared end the run", SETS, NETWORK, 'except ValueError as exc:\n        return unknown(', 'except KeyError as exc:\n        return unknown('),
    ("table without ids: row numbers are compared", SETS, NETWORK, 'training_events(scored["cells"].get(args.id_col),', 'training_events(ids,'),
    ("no record in the sidecar", SETS, NETWORK, '            "training_events": trained,\n', ""),
    ("no warning in the output", SETS, NETWORK, '        summary["warnings"] += training_event_warnings(trained, len(ids))\n', "        pass\n"),
    ("chain: no record in the sidecar", TRAINED, NETWORK, '            "training_events": trained,\n', ""),
    # warnings of a calibration
    ("calibration: nothing passed on", SETS, NETWORK, "    warnings += calibration_warnings(path, doc)\n", ""),
    ("calibration: warnings of the block only", SETS, NETWORK, '(doc.get("warnings"), doc["calibration"].get("warnings"), doc.get("map_warnings"))',
     '(doc["calibration"].get("warnings"),)'),
    ("calibration: map_warnings left out", SETS, NETWORK, 'doc["calibration"].get("warnings"), doc.get("map_warnings"))', 'doc["calibration"].get("warnings"))'),
    ("calibration: texts repeated", SETS, NETWORK, "return list(dict.fromkeys(found))", "return found"),
    ("calibration: a text of characters", SETS, NETWORK, "found += [texts] if isinstance(texts, str) else [t", "found += [t"),
    ("calibration: outcome not judged", SETS, NETWORK, '(block.get("outcome"), doc.get("verdict"))', '(doc.get("verdict"),)'),
    ("calibration: verdict not judged", SETS, NETWORK, '(block.get("outcome"), doc.get("verdict"))', '(block.get("outcome"),)'),
    ("calibration: own fit sample accepted", SETS, NETWORK, 'check.get("disjoint") is False', "False"),
    ("calibration: every sample check warns", SETS, NETWORK, 'check.get("disjoint") is False', "True"),
    ("calibration: outcome not recorded", SETS, NETWORK, '"outcome": doc["calibration"].get("outcome"),\n', '\n'),
    # training events in score_systematics.py
    ("templates: no warning for training events", HAND, TEMPLATES, "        if seen:\n", "        if False:\n"),
    ("templates: no warning for unchecked files", HAND, TEMPLATES, "        if reasons:\n", "        if False:\n"),
    ("templates: validation events ignored", HAND, TEMPLATES, 'if r["train"] or r["val"]}', 'if r["train"]}'),
    ("templates: cross-trained models warn too", HAND, TEMPLATES, 'isinstance(rule, dict) and rule.get("rule") == "single-model"', "True"),
    ("templates: odd counts are read", HAND, TEMPLATES, 'type(record.get(k)) is int for k', "True for k"),
    ("templates: a record that was not checked counts as clean", HAND, TEMPLATES, 'record.get("status") == "checked" and all(type(record.get(k)) is int for k in ("train", "val"))',
     '"status" in record'),
    ("templates: varied files ignored", HAND, TEMPLATES, "                reader.note_files(varied)\n", ""),
    ("templates: nominal files ignored", HAND, TEMPLATES, "    reader.note_files(nominal)\n", ""),
    ("templates: samples that do not act count", HAND, TEMPLATES, """                varied = select_samples(varied, variation["sample_numbers"])
                reader.note_files(varied)
""", """                reader.note_files(varied)
                varied = select_samples(varied, variation["sample_numbers"])
"""),
    ("templates: events outside the edges count", HAND, TEMPLATES, 'events["file"][events["bin"] >= 0]', 'events["file"]'),
    ("templates: no record in the summary", HAND, TEMPLATES, '"training_events": side.get("training_events")', '"training_events": None'),
    ("chain: no warning for training events", TRAINED, TEMPLATES, "        if seen:\n", "        if False:\n"),
    # samples of a shared id
    ("shared ids: all lost ids per pair", HAND, TEMPLATES, "ids = np.intersect1d(np.intersect1d(lost[lost % span == a] // span, gained[gained % span == b] // span), changed)",
     "ids = lost[lost % span == a]"),
    ("shared ids: from and to exchanged", HAND, TEMPLATES, 'f"{n} from {name(a)} to {name(b)}', 'f"{n} from {name(b)} to {name(a)}'),
    ("shared ids: left counts the pair", HAND, TEMPLATES, "{int((lost % span == a).sum())} left", "{n} left"),
    ("shared ids: entered counts the pair", HAND, TEMPLATES, "{int((gained % span == b).sum())} entered", "{n} entered"),
    # batches without the DisCo penalty
    ("penalty: never counted", TASKS, LOOP, "loss.batches_without_penalty += not enough_background(targets, weights, min_events)", "pass"),
    ("penalty: counted over all epochs", TASKS, TRAINER, "                loss.batches_without_penalty = 0\n", ""),
    ("penalty: another limit is counted", TASKS, LOOP, "loss.batches_without_penalty += not enough_background(targets, weights, min_events)",
     "loss.batches_without_penalty += not enough_background(targets, weights, min_events + 1)"),
    ("penalty: no warning", TASKS, TRAINER, "if count[1] > LARGE_SHARE_WITHOUT_PENALTY * count[0]:", "if False:"),
    ("penalty: always a warning", TASKS, TRAINER, "if count[1] > LARGE_SHARE_WITHOUT_PENALTY * count[0]:", "if True:"),
    ("penalty: share of the batches with it", TASKS, TRAINER, '"share_without_penalty": batches[1] / batches[0]', '"share_without_penalty": 1 - batches[1] / batches[0]'),
    ("penalty: not printed", TASKS, TRAINER, 'if strength else ""), flush=True)', 'if False else ""), flush=True)'),
    # files of an earlier run
    ("config.json written before the checks", TASKS, TRAINER, "    configuration = json.dumps(vars(args), indent=2)  # written when the training starts\n",
     '    configuration = json.dumps(vars(args), indent=2)\n    (output_dir / "config.json").write_text(configuration)\n'),
    ("config.json never written", TASKS, TRAINER, '    (output_dir / "config.json").write_text(configuration)\n', ""),
    ("old checkpoints stay", TASKS, TRAINER, '        old += ["best.pt", "last.pt"]\n', "        pass\n"),
    ("the resumed file is removed", TASKS, TRAINER, 'if not (resume and Path(args.resume).resolve() == (output_dir / "last.pt").resolve()):', "if True:"),
]
PARTS = ("core", "contracts", ".claude-plugin", "adapters/hepdata", "examples/analysis-to-paper", "tests/__init__.py", "tests/_outputs.py",
         "tests/skills/__init__.py", "tests/examples/__init__.py", "tests/examples/test_analysis_to_paper.py", "tests/skills/hep_ml",
         "skills/hep-ml", "skills/hep-statistics/scripts", "skills/hep-authoring", "skills/hep-computing/scripts", "release-manifests")


def outcome(item):
    number, (title, module, file, old, changed) = item
    text = (root / file).read_text()
    if old and text.count(old) != 1:
        return title, None, [f"the text to replace occurs {text.count(old)} times"]
    place = work / f"variant{number}"
    for part in PARTS:
        source = root / part
        (place / part).parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, place / part, ignore=shutil.ignore_patterns("__pycache__"))
        elif source.is_file():
            shutil.copy(source, place / part)
    (place / file).write_text(text.replace(old, changed) if old else text)
    res = subprocess.run([sys.executable, "-B", "-m", "unittest", module], cwd=place, capture_output=True, text=True,
                         env={**os.environ, **ONE_THREAD})
    caught = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", res.stderr, re.M)))
    shutil.rmtree(place)
    return title, res.returncode, caught or res.stderr[-300:].split("\n")


if len(sys.argv) > 4:  # only the variants whose title holds this text
    VARIANTS = [v for v in VARIANTS if sys.argv[4] in v[0]]
work.mkdir(parents=True)
bad = 0
with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 4) as pool:
    for title, code, caught in pool.map(outcome, enumerate(VARIANTS)):
        good = code == 0 if title.startswith("unchanged") else code == 1 and all(re.fullmatch(r"\w+", c) for c in caught)
        bad += not good
        print("ok  " if good else "BAD ", title, "->", "passes" if code == 0 else ", ".join(caught), flush=True)
sys.exit(bool(bad))

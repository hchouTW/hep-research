"""Broken variants on copies of the needed files: which tests of unit FIX-7 catch each one?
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
SHARED, EXPORT, APPLY, RECORDS, TEMPLATES, NETWORK, MAPS, TRAINER, WRITER = (ML + name for name in (
    "assets/hand_over.py", "scripts/export_bdt.py", "scripts/apply_bdt.py", "assets/bdt_records.py", "scripts/score_systematics.py",
    "assets/inference.py", "assets/calibration.py", "assets/train_classifier.py", "scripts/write_ml_artifact.py"))
ROUNDS = TESTS + "test_train_bdt_extensions.ExportedRounds"
HAND = TESTS + "test_join_templates_bdt.HandOvers."
WARNINGS, OLD, CUT, LABELS, DISAGREE, OF_MAP = (HAND + "test_" + name for name in (
    "every_warning_about_a_calibration_reaches_the_templates", "a_sidecar_without_a_judgement_is_named",
    "the_cut_of_the_training_run_on_calibrated_templates", "a_label_of_the_training_reaches_every_later_output",
    "a_label_that_disagrees_gives_a_warning_and_replaces_nothing", "labels_and_warnings_of_the_calibration"))
CHAIN = TESTS + "test_join_network_chain.NetworkChain.test_the_label_of_the_training_reaches_the_templates"
LEFT, RATE = (TESTS + "test_calibration_multiclass.CommandLine.test_" + name for name in (
    "bias_that_a_temperature_leaves", "calibrated_scores_are_rarely_called_biased"))
READER = ML + "assets/table_reader.py"
FORMULAS, COLON = (TESTS + "test_table_reader_columnar.RootTests.test_" + name for name in ("formulas_stored_in_a_tree_are_not_evaluated", "a_colon_in_the_path"))
TOOLS = TESTS + "test_join_bdt_chain_formats.ChainFormatsTests.test_the_tools_do_not_evaluate_formulas_stored_in_a_tree"
VARIANTS = [
    ("unchanged, root", " ".join((FORMULAS, COLON, TOOLS)), READER, "", ""),
    ("unchanged, export", ROUNDS, EXPORT, "", ""),
    ("unchanged, hand-overs", HAND[:-1], EXPORT, "", ""),
    ("unchanged, network", CHAIN, EXPORT, "", ""),
    # M3
    ("export: revert, all rounds", ROUNDS, EXPORT, 'shortened = rounds["exported"] < rounds["in_file"]', "shortened = False"),
    ("export: one round too few", ROUNDS, EXPORT, 'return {"exported": int(best) + 1,', 'return {"exported": max(int(best), 1),'),
    ("export: a bad best round is not refused", ROUNDS, EXPORT, "if not (best.isdecimal() and int(best) < total):", "if not best.isdecimal():"),
    ("export: TMVA gets the source file", ROUNDS, EXPORT, 'clf.load_model(booster.save_raw("json") if shortened else str(src))', "clf.load_model(str(src))"),
    ("export: a linear model is cut", ROUNDS, EXPORT, '["name"] == "gblinear":', '["name"] == "none":'),
    # M1
    ("map: only the outcome worse is passed on", WARNINGS, APPLY, "        warnings += hand_over.calibration_warnings(path, document)\n", ""),
    ("map: not in the sidecar", WARNINGS, APPLY, '**({"calibration_warnings": calibration.warnings} if calibration else {})', "**{}"),
    ("map: the fit sample is not looked at", WARNINGS, SHARED, 'if isinstance(check, dict) and check.get("disjoint") is False:', "if False:"),
    ("map: a bias in an older file is not named", TESTS + "test_inference_set_models", SHARED, "*bias_warnings(doc, texts), ", ""),
    ("map: warnings of the map fit are left out", TESTS + "test_inference_set_models", SHARED, ', doc.get("map_warnings")):', "):"),
    ("map: templates say nothing", WARNINGS, TEMPLATES, "            self.note_calibration(path, side)\n", "            pass\n"),
    ("map: templates on raw scores warn too", WARNINGS, TEMPLATES, 'if {score, cut} & set(side["calibrated_score_columns"]):', 'if side["calibrated_score_columns"]:'),
    ("map: an older sidecar passes in silence", OLD, TEMPLATES, "if isinstance(texts, list) else [\n", "if True else [\n"),
    # formulas stored in a ROOT file, and a colon in its path
    ("root: a TTree is read with arrays()", FORMULAS, READER, 'if found.classname == "ROOT::RNTuple" and set(name)', "if set(name)"),
    ("root: a TTree is read with arrays(), both tools", TOOLS, READER, "    return found[name].array(**place)", "    return found.arrays(filter_name=name, **place)[name]"),
    ("root: a colon ends the path of the file", COLON, READER, "uproot.open({str(Path(path).absolute()): None})", "uproot.open(str(path))"),
    ("root: a colon ends the path in train_bdt.py", COLON, ML + "assets/bdt_inputs.py", "uproot.open({str(path.absolute()): None})", "uproot.open(str(path.absolute()))"),
    # T8-3-M1
    ("bias: not in the calibration block", LEFT, MAPS, "    warnings.extend(text for text in found if text not in warnings)\n", ""),
    ("bias: not on stderr", LEFT, MAPS, '[*out["bias_warnings"], *out["map_warnings"]]', 'out["map_warnings"]'),
    ("bias: only two classes", LEFT, MAPS, "biased = _warn_of_bias(named, warnings)", "biased = []"),
    ("bias: undecided counts as biased", RATE, MAPS, 'if t["after"]["verdict"] == "biased"]\n    warnings', 'if t["after"]["verdict"] != "compatible"]\n    warnings'),
    ("bias: said twice for a new file", TESTS + "test_inference_set_models", SHARED, 'if any("the calibrated log-odds are biased" in text for text in texts):', "if False:"),
    # M4
    ("cut: applied to the calibrated score", CUT, TEMPLATES, 'raw.removeprefix("calibrated_") if raw.startswith("calibrated_score") else raw', "raw"),
    ("cut: the named column is ignored", CUT, TEMPLATES, 'return config["working_point_column"] or (', "return ("),
    ("cut: no warning", CUT, TEMPLATES, 'if config["working_point_column"] is None and (cut :=', "if False and (cut :="),
    ("cut: always a warning", CUT, TEMPLATES, 'if config["working_point_column"] is None and (cut := cut_column(config)) not in (None, config["score_column"]):',
     "if (cut := cut_column(config)):"),
    ("cut: a column without a cut is accepted", CUT, TEMPLATES, '        if config["working_point"] is None:\n            raise', '        if False:\n            raise'),
    ("cut: an unknown column is not refused", CUT, TEMPLATES, 'if cut is not None and cut not in side["score_columns"] + side["calibrated_score_columns"]:', "if False:"),
    # M2 and m4
    ("label: --status not in the run summary", LABELS, RECORDS, "*([named] if named else [])", ""),
    ("label: default written into the run summary", OF_MAP, RECORDS, 'getattr(args, "named_status", None)', "args.status"),
    ("label: training run left out by apply_bdt.py", LABELS, APPLY, "dict.fromkeys([*run_labels, ", "dict.fromkeys(["),
    ("label: calibration left out by apply_bdt.py", OF_MAP, APPLY, "*(calibration.labels if calibration else [])", ""),
    ("label: templates read only the sample's own", LABELS, TEMPLATES, ', *hand_over.label_list(side.get("input_status_labels"))])', "])"),
    ("label: disagreement is not named", DISAGREE, SHARED, "if named and labels and named not in labels:", "if False:"),
    ("label: failed is not named", DISAGREE, SHARED, """if "failed" in labels else []""", "if False else []"),
    ("label: --status replaces those of the run", DISAGREE, RECORDS, "[*given, *([named] if named else [])]", "[named] if named else given"),
    ("label: a forbidden pair is trained", HAND + "test_labels_that_no_artifact_can_carry_are_refused_before_the_training", ML + "scripts/train_bdt.py",
     "if conflict := hand_over.label_conflict([*(args.label or []), args.named_status]):", "if conflict := None:"),
    ("label: a forbidden pair is trained by the network trainer", TESTS + "test_train_classifier_tasks.RefusalTests.test_status_labels_that_no_artifact_can_carry", TRAINER,
     "if conflict := label_conflict(status_labels(args)):", "if conflict := None:"),
    ("label: the built-in sample is not looked at", TESTS + "test_train_classifier_tasks.RefusalTests.test_status_labels_that_no_artifact_can_carry", TRAINER,
     "if conflict := label_conflict(status_labels(args)):", "if conflict := label_conflict(args.status or []):"),
    ("label: a text in the configuration file is split into letters", TESTS + "test_train_classifier_tasks.RefusalTests.test_options_with_several_values_in_the_configuration_file",
     TRAINER, "(value if isinstance(value, list) else [value])]\n            except", "value]\n            except"),
    ("label: every pair with observed is refused", HAND + "test_labels_that_no_artifact_can_carry_are_refused_before_the_training", SHARED,
     'if "observed" in labels and simulated:', 'if "observed" in labels and len(labels) > 1:'),
    ("label: not in the export", LABELS, EXPORT, "labels = labels_of_the_run(src)", "labels = None"),
    ("label: export trusts any run summary beside it", LABELS, EXPORT, 'return hand_over.label_list(summary.get("status"))\n    except', 'return []\n    except'),
    ("label: writer drops those of the calibration", OF_MAP, WRITER, "*(x for x in more if x in ARTIFACT_LABELS and x not in (DEFAULT_LABEL, \"validated-in-scope\"))", ""),
    ("label: writer takes the default of calibration.py", OF_MAP, WRITER, " and x not in (DEFAULT_LABEL, \"validated-in-scope\")", ""),
    ("label: a validated calibration validates the model", OF_MAP, WRITER, "(DEFAULT_LABEL, \"validated-in-scope\")", "(DEFAULT_LABEL,)"),
    ("label: writer claims observed", OF_MAP, WRITER, 'return [x for x in labels if x != "observed"]', "return labels"),
    ("label: writer drops observed in silence", OF_MAP, WRITER, "    if notes:\n", "    if False:\n"),
    ("label: writer drops the warnings beside the block", OF_MAP, WRITER, '        block["warnings"] = texts\n', "        pass\n"),
    ("label: calibration.py forgets the training run", CHAIN, MAPS, 'a.run_labels = summary.get("status")', "a.run_labels = None"),
    ("label: not in the checkpoint", CHAIN, TRAINER, '"status": status_labels(args), "task"', '"task"'),
    ("label: older checkpoints are not read", CHAIN, NETWORK, 'else config.get("status") if isinstance(config, dict) else None)', "else None)"),
    ("label: inference.py forgets the calibration", CHAIN, NETWORK, "dict.fromkeys([*run_labels, *calibration_labels(calibration)])", "dict.fromkeys(run_labels)"),
    ("label: inference.py says nothing", CHAIN, NETWORK, '    warnings += label_warnings(args.named_status, run_labels, "the training run")\n', ""),
    ("label: scores of another tool, not in the run summary", OF_MAP, NETWORK, '              **({"status": [args.named_status]} if args.named_status else {}),\n', ""),
    ("label: not in the sidecar of inference.py", CHAIN, NETWORK, '"input_status_labels": summary["input_status_labels"], ', '"input_status_labels": [], '),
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
    res = subprocess.run([sys.executable, "-B", "-m", "unittest", *module.split()], cwd=place, capture_output=True, text=True,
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

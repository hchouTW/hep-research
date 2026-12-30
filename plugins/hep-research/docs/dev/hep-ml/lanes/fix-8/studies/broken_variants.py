"""Breaks each repair of FIX-8 on purpose, in a copy of the plugin, and runs the tests that must notice it.

python3 broken_variants.py PLUGIN_ROOT [--part K/N]    one line of JSON per variant; exit 1 when one is not noticed or a copy
without a change fails. All events are synthetic. Standard library only; the tests need PyTorch and pyarrow.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TRAINER, INFERENCE = "skills/hep-ml/assets/train_classifier.py", "skills/hep-ml/assets/inference.py"
READER, TEMPLATES = "skills/hep-ml/assets/training_data.py", "skills/hep-ml/scripts/score_systematics.py"
SPLITS = "skills/hep-ml/scripts/make_grouped_splits.py"
SHIFT, WEAK = "skills/hep-ml/scripts/domain_shift_report.py", "skills/hep-ml/scripts/weak_supervision_tests.py"
PRECISION = "test_training_pipeline.ScoringPrecisionTests"
SPELLING = "test_train_bdt_extensions.ExternalScores"
SETS, TASKS = "test_inference_set_models.SetModelTests", "test_train_classifier_tasks"
CHAIN = "test_join_network_chain.NetworkChain.test_padded_arrays_and_lists_exchanged_after_the_training"
# name, file, text, text of the variant, tests
VARIANTS = [
    ("revert: the trainer scores in the training precision", TRAINER, "precision=SCORING_PRECISION", "precision=args.precision", PRECISION),
    ("inference.py ignores the recorded precision", INFERENCE, 'recorded or "fp32"', '"fp32"', PRECISION),
    ("an older checkpoint counts as scored in fp32", INFERENCE, 'meta.get("scoring_precision", training)', 'meta.get("scoring_precision", "fp32")', PRECISION),
    ("no warning for another precision", INFERENCE, "elif used != recorded:", "elif False:", PRECISION),
    ("a run selected in bf16 is resumed", TRAINER, "if recorded != SCORING_PRECISION:", "if False:", PRECISION),
    ("revert: ids compared as stored", INFERENCE, "return canonical_key(value, with_case)", "return value", SPELLING),
    ("the case rule of the manifest is ignored", INFERENCE, "canonical_key(value, with_case)", "canonical_key(value)", SPELLING),
    ("ids of a manifest without a case rule are merged", INFERENCE, "with_case = len({", "with_case = False and len({", SPELLING),
    ("only hash manifests and extended ones hold the record", SPLITS, "    if old is not None:\n        manifest[", "    if mode != \"hash\" and old is None:\n        del manifest[\"assignment\"]\n    if old is not None:\n        manifest[",
     "test_make_grouped_splits_hash.UnchangedManifestTests"),
    ("folds compared as text", INFERENCE, "!= key(f):", "!= str(f).strip():", SPELLING),
    ("arrays accepted after a training on lists", INFERENCE, 'if trained.get("stored_as") == "lists":', "if False:", f"{SETS} {CHAIN}"),
    ("revert: the mask asked for beside lists", INFERENCE, '*(inputs["particle_features"] if sets else [])], args.tree)',
     '*(inputs["particle_features"] if sets else []), *([inputs["mask"]] if sets and inputs["mask"] else [])], args.tree)', CHAIN),
    ("arrays without the mask of the training accepted", INFERENCE, 'if trained.get("mask"):', "if False:", SETS),
    ("an unused mask is not named", READER, "and holds_flags(c)]", "and False]", f"{SETS} {TASKS}.RefusalTests"),
    ("every column with mask in its name is named", READER, "and holds_flags(c)]", "]", SETS),
    ("closure arrays beside training lists accepted", TRAINER, '== ("lists", "arrays"):', '== ("none", "none"):', TASKS),
    ("no note on unused weights, domain shift", SHIFT, "        if unused:", "        if False:", "test_domain_shift_report.DomainShiftReport"),
    ("a used column is called unused", SHIFT, " and c not in used]", "]", "test_domain_shift_report.DomainShiftReport"),
    ("no critical AUC in the artifact block", SHIFT, '"classifier_critical_auc": clf["critical_auc"]', '"classifier_critical_auc": None', "test_domain_shift_report.DomainShiftReport"),
    ("no note on unused weights, weak supervision", WEAK, "        if unused:", "        if False:", "test_weak_supervision_tests.SampleTests"),
    ("templates from two precisions", TEMPLATES, "if used_precision(side) != used_precision(wanted):", "if False:", "test_score_systematics.RefusalTests"),
]


def failed_tests(plugin: Path, change, tests: str) -> list[str]:
    """Names of the tests that fail in a copy with this change."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "plugins" / "hep-research"
        copy.mkdir(parents=True)
        for part in (".claude-plugin", "skills/hep-ml", "core", "contracts", "tests/skills/hep_ml"):
            shutil.copytree(plugin / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("tests/__init__.py", "tests/skills/__init__.py", "tests/skills/base.py"):
            if (plugin / name).exists():
                shutil.copy(plugin / name, copy / name)
        if change:
            path, old, broken = copy / change[0], change[1], change[2]
            text = path.read_text(encoding="utf-8")
            if old not in text:
                raise SystemExit(f"{change[0]} has no {old!r}")
            path.write_text(text.replace(old, broken), encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", *(f"tests.skills.hep_ml.{t}" for t in tests.split())], cwd=copy,
                              capture_output=True, text=True)
        names = sorted({line.split()[1] for line in done.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))})
        return names or (["(no result)"] if done.returncode else [])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plugin", type=Path)
    parser.add_argument("--part", default="0/1", help="K/N: every Nth variant from K on; part 0 also runs the copy without a change")
    args = parser.parse_args()
    part, parts = map(int, args.part.split("/"))
    good = True
    if part == 0:
        every = " ".join(dict.fromkeys(word for v in VARIANTS for word in v[4].split()))
        found = failed_tests(args.plugin, None, every)
        good &= not found
        print(json.dumps({"variant": "none", "failed": found}), flush=True)
    for name, path, old, broken, tests in VARIANTS[part::parts]:
        found = failed_tests(args.plugin, (path, old, broken), tests)
        good &= bool(found) and found != ["(no result)"]
        print(json.dumps({"variant": name, "file": path, "failed": found}), flush=True)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())

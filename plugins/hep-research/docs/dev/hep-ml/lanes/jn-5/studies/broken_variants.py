"""Broken variants of the merged code: which test of join JN-5 catches each one?

Usage: broken_variants.py PLUGIN_ROOT SOURCES PART PARTS OUT_DIR
Every variant is one replacement in a copy of the needed folders; the named test must pass on the unchanged copy and fail on the broken
one with an assertion or the refusal of a tool. Part 0 runs lanes/p1/studies/broken_variants.py too, for the page and its records
(SOURCES: texts of the publications). Writes OUT_DIR/variants-PART.json; exit 1 when a variant survives."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ASSETS, SCRIPTS = "skills/hep-ml/assets/", "skills/hep-ml/scripts/"
LOOP, WAVE, WEIGHTS, SCORES = (ASSETS + name for name in ("training_loop.py", "waveform_regressor.py", "bdt_weights.py", "bdt_evaluation.py"))
REGRESSION, CLASSES = "PulseRegression.test_", "PulseClasses.test_"
VARIANTS = [
    ("regression loss without the weights", LOOP, "weights = weights.to(outputs.dtype)", "weights = torch.ones_like(weights).to(outputs.dtype)",
     REGRESSION + "weights_replace_the_spectrum"),
    ("regression loss not divided by the sum of weights", LOOP, "return (weights * per_event).sum() / weights.abs().sum().clamp(min=torch.finfo(outputs.dtype).tiny)",
     "return (weights * per_event).mean()", REGRESSION + "a_factor_on_all_weights_changes_nothing"),
    ("classification loss without the weights", LOOP, 'return weighted_bce(logits, targets, weights, norm="abs")',
     'return weighted_bce(logits, targets, torch.ones_like(weights), norm="abs")', CLASSES + "network"),
    ("classification loss with the square root of the weights", LOOP, 'return weighted_bce(logits, targets, weights, norm="abs")',
     'return weighted_bce(logits, targets, weights.abs().sqrt(), norm="abs")', CLASSES + "network"),
    ("AUC of the network without the weights", LOOP, "return weighted_auc(score, y, w)", "return weighted_auc(score, y, np.ones_like(w))",
     CLASSES + "network"),
    ("RMS error without the weights", LOOP, "np.sum(w * residual ** 2)) / total", "np.mean(residual ** 2))", REGRESSION + "printed_errors_by_hand"),
    ("bias without the weights", LOOP, '"bias_weighted": float(np.sum(w * residual)) / total', '"bias_weighted": float(np.mean(residual))',
     REGRESSION + "printed_errors_by_hand"),
    ("trees trained without the normalization", WEIGHTS, 'if cfg["training_weight_scale"] == "mean-one":', "if False:",
     CLASSES + "trees_do_not_see_a_factor"),
    ("option none ignored", WEIGHTS, 'if cfg["training_weight_scale"] == "mean-one":', "if True:", CLASSES + "control_without_the_normalization"),
    ("trees trained without the weights", WEIGHTS, 'state["y"], state["training_weight"]', 'state["y"], state["np"].ones_like(state["training_weight"])', CLASSES + "trees_with_small_weights"),
    ("AUC of the trees without the weights", SCORES, "s, y, w = s[order], y[order], w[order]", "s, y, w = s[order], y[order], np.ones(len(w))",
     CLASSES + "trees_with_small_weights"),
    ("the truth is in a sample", WAVE, '    if config["saturation"] is not None:\n        waveforms = np.minimum',
     '    waveforms[:, 0] = truth["amplitude"]\n    if config["saturation"] is not None:\n        waveforms = np.minimum',
     REGRESSION + "resolution_is_that_of_the_filter"),
    ("the outputs do not fit the shrinkage: training stops after two epochs", LOOP, "for epoch in range(state[\"epoch\"] + 1, settings.epochs):",
     "for epoch in range(state[\"epoch\"] + 1, min(settings.epochs, 2)):", REGRESSION + "shrinkage_at_both_edges"),
    ("another pulse in the generator", WAVE, "return u ** n * np.exp(n * (1.0 - u))", "return u ** n * np.exp(n * (1.0 - u)) * (1 + 0.01 * (u > 1))",
     REGRESSION + "shape_and_filter_of_the_generator"),
    ("groups of single rows", SCRIPTS + "make_grouped_splits.py", "    keys = sorted(groups)\n",
     "    groups, group_of = {i: [i] for i in group_of}, {i: i for i in group_of}\n    keys = sorted(groups)\n", REGRESSION + "channels_and_runs_held_out"),
    ("a checkpoint without the trained weights", LOOP, '    model.load_state_dict(checkpoint["model_state_dict"])\n    return model.eval()',
     "    return model.eval()", REGRESSION + "checkpoint_of_the_pulse_asset"),
    ("the refusal of an unknown model without its name", ASSETS + "training_models.py", "unknown model type {", "unknown model type {'' and ",
     REGRESSION + "checkpoint_of_the_pulse_asset"),
]
FOLDERS = ("core", "contracts", "skills/hep-ml", "skills/hep-detector", "tests/skills/hep_ml")
MODULE = "tests.skills.hep_ml.test_join_pulses."


def run_test(root, name):
    res = subprocess.run([sys.executable, "-B", "-m", "unittest", MODULE + name], cwd=root, capture_output=True, text=True, timeout=1200,
                         env={**os.environ, "OMP_NUM_THREADS": "1"})
    ran = re.search(r"^Ran (\d+) test", res.stderr, re.M)
    reasons = [line[:200] for line in res.stderr.splitlines() if re.match(r"\w*Error\b", line)]
    return res.returncode, bool(ran and int(ran[1])) and "skipped" not in res.stderr, reasons


def main():
    root, sources, part, parts, out = Path(sys.argv[1]).resolve(), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), Path(sys.argv[5])
    report, good = {}, True
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "plugin"
        for name in FOLDERS:
            shutil.copytree(root / name, copy / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("tests/__init__.py", "tests/skills/__init__.py"):
            if (root / name).exists():
                shutil.copy(root / name, copy / name)
        mine = sorted(VARIANTS, key=lambda v: v[4])[part::parts]
        for wanted in sorted({v[4] for v in mine}):
            code, ran, reasons = run_test(copy, wanted)
            report[f"unchanged: {wanted}"] = {"passes": code == 0 and ran, "reasons": reasons}
            good = good and code == 0 and ran
        for title, file, before, after, wanted in mine:
            text = (copy / file).read_text(encoding="utf-8")
            if text.count(before) != 1:
                raise SystemExit(f"variant does not apply: {title} ({text.count(before)} places)")
            (copy / file).write_text(text.replace(before, after), encoding="utf-8")
            code, ran, reasons = run_test(copy, wanted)
            (copy / file).write_text(text, encoding="utf-8")
            caught = code == 1 and ran and all(r.startswith("AssertionError") for r in reasons) and bool(reasons)
            report[title] = {"caught": caught, "test": wanted, "reasons": reasons}
            good = good and caught
        if part == 0:
            page = subprocess.run([sys.executable, "-B", str(root / "docs/dev/hep-ml/lanes/p1/studies/broken_variants.py"), str(root), sources,
                                   "6cb09cb14", str(Path(folder) / "page")], capture_output=True, text=True, timeout=1800)
            report["page and records"] = json.loads(page.stdout) if page.stdout.strip() else page.stderr[-2000:]
            good = good and page.returncode == 0
    (out / f"variants-{part}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())

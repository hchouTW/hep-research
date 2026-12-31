"""Breaks each repair of FIX-11 on purpose, in a copy of the plugin, and runs the tests that must notice it.

python3 broken_variants.py PLUGIN_ROOT [K/N]    one line of JSON per variant (every Nth from K on; part 0 also runs the copy without a
change); exit 1 when one is not noticed or the unchanged copy fails. All events are synthetic. The copy and the test run are those of FIX-9; the tests need XGBoost, SciPy and PyTorch.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "fix-9" / "studies"))
from broken_variants import failed_tests  # noqa: E402

ASSETS = "skills/hep-ml/assets/"
EVALUATION, BACKENDS, METRICS = (ASSETS + f"{name}.py" for name in ("bdt_evaluation", "bdt_backends", "hep_metrics"))
SIGNED, REGRESSION = "test_bdt_evaluation.SignedRegressionMetrics", "test_bdt_evaluation.RegressionWithNegativeWeights"
CELLS = "test_hep_metrics_cell_resample test_training_data_columnar.PreprocessingTests.test_negative_weights_that_the_resampling_leaves"
OWN_FIRST, EQUAL = "        idx = np.concatenate(([seed], idx[idx != seed]))", "(equal := _equal_events(z)) is not None"  # both parts of the repair
VARIANTS = [
    ("the released cells", METRICS, (OWN_FIRST, EQUAL), ("        idx = idx + 0", "(equal := None) is not None"), CELLS),
    ("rmse with |w|", EVALUATION, "weighted_rmse(np, score, y, w),", "weighted_rmse(np, score, y, np.abs(w)),", REGRESSION),
    ("mean bias with |w|", EVALUATION, "signed if signed is None or (w < 0).any() else float(np.average(res, weights=w))",
     "float(np.average(res, weights=np.abs(w)))", REGRESSION),
    ("selection with |w|", EVALUATION, "rmse = weighted_rmse(np, predictions, y, w)", "rmse = weighted_rmse(np, predictions, y, np.abs(w))", SIGNED),
    ("response with |w|", EVALUATION, "ratio, w = pred[ok] / truth[ok], w[ok]", "ratio, w = pred[ok] / truth[ok], np.abs(w[ok])", SIGNED),
    ("quantiles of the unsigned rule", EVALUATION, "    if (w < 0).any():\n        from hep_metrics", "    if False:\n        from hep_metrics", f"{SIGNED} test_train_classifier_tasks.SignedReportTests"),
    ("signed rule without negative weights", EVALUATION, "    if (w < 0).any():\n        from hep_metrics", "    if True:\n        from hep_metrics", SIGNED),
    ("outliers with |w|", EVALUATION, "float(w[np.abs(ratio - med) > 5 * res].sum() / w.sum())",
     "float(np.abs(w)[np.abs(ratio - med) > 5 * res].sum() / np.abs(w).sum())", SIGNED),
    ("no check of the net weight", EVALUATION, "return bool(w.sum() > ROUNDING * np.abs(w).sum())", "return bool(w.sum() != 0)", SIGNED),
    ("a negative mean square is 0", EVALUATION, "return float(math.sqrt(square)) if square >= 0 else None", "return float(math.sqrt(max(square, 0)))", SIGNED),
    ("no warning for null numbers", EVALUATION, "if warning := undefined_metrics_warning(test_metrics, regression_validation):", "if warning := None:", SIGNED),
    ("one point without a validation RMSE is refused", BACKENDS, 'if state["regression"] and len(grid) == 1 and', "if False and", SIGNED),
    ("infinity in the output", BACKENDS, "[o if math.isfinite(o) else None for o in objective]", "objective", SIGNED),
    ("first crossing only", METRICS, "0.5 * (points[np.argmax(above)] + points[last])", "points[np.argmax(above)]", "test_train_classifier_tasks.SignedReportTests"),
    ("the seed has no fixed place", METRICS, "        idx = np.concatenate(([seed], idx[idx != seed]))", "        idx = idx + 0", CELLS),
    ("the seed comes last", METRICS, "np.concatenate(([seed], idx[idx != seed]))", "np.concatenate((idx[idx != seed], [seed]))", CELLS),
    ("the seed stands twice", METRICS, "np.concatenate(([seed], idx[idx != seed]))", "np.concatenate(([seed], idx))", CELLS),
    ("equal distances count as proven", METRICS, "np.all(np.diff(square) > 1e-12 * square[1:] + 1e-290)", "True", CELLS),
    ("open cells are not counted", METRICS, "unresolved += not resolved", "unresolved += 0", CELLS),
    ("weight 0 takes a place at a shared point", METRICS, "if weight or self.start[point + 1] - self.start[point] == 1:", "if True:", CELLS),
    ("the smallest weight first", METRICS, "queue = [(-v, i) for", "queue = [(v, i) for", CELLS),
    ("events of a cell do not come back", METRICS, "                shared.give_back(cell)", "                pass", CELLS),
    ("entries that are out of date count", METRICS, "if event in taken or -weight != self.w[event]:", "if event in taken:", CELLS),
    ("the blocks order points that tie", METRICS, "proven = apart[:-1] & apart[1:] & (", "proven = apart[:-1] | True & (", CELLS),
    ("equal events are not looked for", METRICS, "(equal := _equal_events(z)) is not None", "(equal := None) is not None", CELLS),
    ("no warning of a noisy choice", EVALUATION, "or effective >= CHOICE_NEFF", "or True", SIGNED),
    ("a signal error of 1e-18 is an error", EVALUATION, "if signal_sigma <= ROUNDING * math", "if signal_sigma <= 0 * math", "test_bdt_evaluation.Events"),
    ("a small signal error is rounding", EVALUATION, "if signal_sigma <= ROUNDING * math", "if signal_sigma <= 0.1 * math", "test_bdt_evaluation.Events"),
]


def main() -> int:
    plugin, good = Path(sys.argv[1]), True
    part, parts = map(int, (sys.argv[2] if len(sys.argv) > 2 else "0/1").split("/"))
    if part == 0:
        found = failed_tests(plugin, None, " ".join(dict.fromkeys(word for v in VARIANTS for word in v[4].split())))
        good = not found
        print(json.dumps({"variant": "none", "failed": found}), flush=True)
    for name, path, old, broken, tests in VARIANTS[part::parts]:
        if isinstance(old, tuple):  # several changes: the whole file is replaced
            pairs, old = list(zip(old, broken)), (plugin / path).read_text(encoding="utf-8")
            broken = old
            for before, after in pairs:
                assert broken.count(before) == 1, before
                broken = broken.replace(before, after)
        found = failed_tests(plugin, (path, old, broken), tests)
        good &= bool(found) and found != ["(no result)"]
        print(json.dumps({"variant": name, "file": path, "failed": found}), flush=True)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())

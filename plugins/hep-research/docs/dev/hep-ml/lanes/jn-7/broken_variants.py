"""Deliberate faults in the code of join JN-7: each one must make a test fail.

Usage: broken_variants.py PLUGIN_ROOT REPORT.json [JOBS]    (runs the variants with the program of lane F2)
"""
import importlib.util
import sys
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("variants_of_f2", Path(__file__).resolve().parents[1] / "f2/broken_variants.py")
program = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(program)
INPUTS, EVALUATION, RECORDS, SCRIPT = "assets/bdt_inputs.py", "assets/bdt_evaluation.py", "assets/bdt_records.py", "scripts/train_bdt.py"
MODULES = ("tests.skills.hep_ml.test_bdt_inputs_and_backends", "tests.skills.hep_ml.test_bdt_evaluation", "tests.skills.hep_ml.test_bdt_records")
VARIANTS = {
    "short decimal of a sentinel ignored": (INPUTS, "other = float(str(single))", "pass"),
    "short decimal of a whole number": (INPUTS, "if other == value and not value.is_integer():", "if other == value:"),
    "zero for a sentinel that is too small": (INPUTS, "if not abs(float(single) - value) <= 2.0 ** -24 * abs(value):", "if False:"),
    "rounded sentinels not counted": (INPUTS, 'rounded[f] = {"declared": declared, "stored": other, "rows": len(rows)}', "pass"),
    "rounded sentinels not announced": (RECORDS, "        state[\"warnings\"].append(text)\n        print(f\"WARNING: {text}\", file=sys.stderr)\n    return state", "    return state"),
    "rule not recorded": (RECORDS, '"single_precision": True', '"single_precision": False'),
    "bin column with the declared number only": (EVALUATION, "sentinel_forms(np, sentinels[column])", "[float(sentinels[column])]"),
    "edges of integers rounded": (EVALUATION, "    if np.array_equal(finite, np.rint(finite)):\n        return edges\n", ""),
    "edges of integers kept only without missing values": (EVALUATION, "if np.array_equal(finite, np.rint(finite)):", "if np.array_equal(value, np.rint(value)):"),
    "inputs not kept": (SCRIPT, '    bdt_inputs.keep_inputs(args, state["cfg"])\n', ""),
    "inputs compared by name": (INPUTS, "path.samefile(given)", "path == given"),
    "links followed": (INPUTS, "            if path.is_symlink():", "            if False:"),
    "links without a target followed": (INPUTS, "            if path.is_symlink():", "            if path.is_symlink() and path.exists():"),
    "manifest not kept": (INPUTS, 'if manifest is not None else {})}', "if False else {})}"),
    "configuration not kept": (INPUTS, '"--config": Path(args.config),', ""),
    "output among the parts": (INPUTS, "if parts.is_dir() and parts in", "if False and parts in"),
    "output below the parts": (INPUTS, "parts in (out_dir.resolve(), *out_dir.resolve().parents)", "parts in (out_dir.resolve(),)"),
    "other files of the folder refused": (INPUTS, "if RUN_FILES.fullmatch(path.name)]", "]"),
}

if __name__ == "__main__":
    sys.exit(program.main(VARIANTS, MODULES))

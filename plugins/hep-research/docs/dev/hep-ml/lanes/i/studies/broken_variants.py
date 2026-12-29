"""Runs the tests of lane I against deliberately broken copies of the script. Usage: broken_variants.py OUT.json [PARALLEL]
Each variant replaces one piece of text; a variant that no test catches, or text that is not there, is a failure of this study."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
SCRIPT, TESTS = "skills/hep-ml/scripts/generative_report.py", "tests/skills/hep_ml/test_generative_report.py"
VARIANTS = {
    "no defect (control)": ("", ""),
    "no correction for the number of tests": ('[1.0] * (count - len(tests))\n        for checked, adjusted in zip(tests, adjust(p_values, "holm")):',
                                              '[]\n        for checked, adjusted in zip(tests, p_values):'),
    "cells left out of the number of tests": ("cells * tests_per_cell(self.thresholds), cells\n", "tests_per_cell(self.thresholds), 1\n"),
    "row-level p-value with groups": ("            p = max(p, float(special.fdtrc(m, m * f, chi2 / mean)))\n", ""),
    "group p-value without the row-level one": ("p = max(p, float(special.fdtrc", "p = min(1.0, float(special.fdtrc"),
    "a rare value of few groups is tested": ("if is_grouped and 0 < marked < n and", "if False and"),
    "conditions not matched": ("keep[inside] = np.log(rng.random(len(inside))) < np.where(generated, -log_ratio, log_ratio)", "keep[inside] = True"),
    "only products in the fit of the spectra": ("terms = [(axis[d], d < 4)", "terms = [(axis[d], d < 0)"),
    "only the generated sample thinned": ("np.where(generated, -log_ratio, log_ratio)", "np.where(generated, -log_ratio, 0)"),
    "no check after the matching": ("different = [c for c, p in seen.items() if p <= condition_level]", "different = []"),
    "conditions that vary in groups accepted": ("        if not same_lists():\n", "        if False:\n"),
    "spectra that hardly overlap accepted": ("if 2 * min((keep[inside] & generated).sum(), (keep[inside] & ~generated).sum()) < needed:", "if False:"),
    "too few rows for the fit accepted": ("            if smaller < needed:\n", "            if False:\n"),
    "a bin that was not compared gives findings": ('entry["comparable"] = entry["tested"] = not refused', 'entry["comparable"], entry["tested"] = not refused, True'),
    "a value that the groups may miss ignored": ("if is_grouped and result[\"p\"] <= level else None", "if False else None"),
    "missing tail test without a reason": ("    if untested:\n        trouble[", "    if untested:\n        dict()["),
    "bins without power not named": ("        if (X_r[:, j] == X_r[0, j]).all() and", "        if False and"),
    "quantile of the floor from full simulation alone": ("        if dealt is not None:\n            both, (block",
                                                         "        floor = scaled_floor(apart, halves @ n_r, other @ n_r, len(X_r), len(X_g))\n        if False:\n            both, (block"),
    "dealt blocks cut groups": ("codes = np.concatenate([code_r, code_g + units_r])\n    total", "codes = np.arange(n_r + n_g)\n    total"),
    "huge values accepted": ("        if (np.abs(sample[\"X\"]) > LARGEST_VALUE).any():", "        if False:"),
    "conditions that one sample lacks ignored": ("                trouble.setdefault(f\"{lonely} are at", "                dict().setdefault(f\"{lonely} are at"),
    "floor without the size factor": ("scaled = values * (1 / n_r + 1 / n_g) / (1 / sizes_1 + 1 / sizes_2)", "scaled = values"),
    "plain distance instead of the jackknife": ("estimate -= (k - 1) * (float(left_out.mean()) - whole)", "pass"),
    "jackknife bias with the wrong sign": ("estimate -= (k - 1)", "estimate += (k - 1)"),
    "kernel sum with the pairs of a row with itself": ("- chosen ** 2 @ np.diag(sums)) / pairs", ") / (chosen @ n) ** 2"),
    "kernel of degree 3": ("KERNEL_DEGREE = 4", "KERNEL_DEGREE = 3"),
    "power for all rows in every bin": ("sample = MixedSamples(X_r, X_g,", "X_r, X_g = np.repeat(X_r, 8, axis=0), np.repeat(X_g, 8, axis=0)\n    sample = MixedSamples(X_r, X_g,"),
    "power without a distortion": ("            second = distorted(", "            distorted("),
    "power from rows drawn twice": ("        return self.X[first], groups[0], self.X[second], groups[1]\n",
                                    "        own = np.flatnonzero(np.arange(self.total) < self.units_r)\n"
                                    "        return self.X[rng.choice(own, self.units_r)], groups[0], self.X[rng.choice(own, self.units_g)], groups[1]\n"),
    "power at the level of one test": ('self.feature_level = config["error_rate"] / 2 / self.feature_tests', 'self.feature_level = config["error_rate"]'),
    "zeros moved by a shift": ('moved = np.where(np.isin(x, law["held"]), x, moved)', "pass"),
    "counts leave their values": ('moved = between(law["values"], moved, rng)', "pass"),
    "split test that did not run ignored": ('trouble.setdefault(f"split test not run, {result[\'reason\']}", []).append(cell)', "pass"),
    "empty bin ignored": ('trouble.setdefault(f"nothing to compare, fewer than 2 rows in {\' and \'.join(empty)}", []).append(cell)', "pass"),
    "low power ignored": ('result["power"] < config["minimum_power"]:', "False:"),
    "shared events ignored": ('if copies["shared"]:', "if False:"),
    "equal rows by chance called shared": ("special.bdtrc(both - 1, twice, 0.5)", "special.bdtrc(both - 1, twice, 0.05)"),
    "cuts from full simulation alone": ("    ordered = np.sort(np.concatenate([x_r, x_g]), kind=\"stable\")\n    n, smaller = len(ordered), min(units(",
                                        "    ordered = np.sort(np.concatenate([x_r, [max(x_r.max(), x_g.max())]]))\n    n, smaller = len(ordered), min(units("),
    "halves that cut groups": ("codes = np.arange(rows) if groups is None else np.unique(groups, return_inverse=True)[1].ravel()\n    count", "codes = np.arange(rows)\n    count"),
    "split test left out": ('if result["status"] == "ok" and entry["tested"]:', "if False:"),
    "Fisher one-sided": ("p[p <= p[a - k[0]] * (1 + 1e-7)].sum()", "p[: a - k[0] + 1].sum()"),
    "bin edges in double precision": ('edges = edges.astype("float32").astype("float64")', "pass"),
    "columns in two precisions": ("if any(single) and not all(single)", "if False"),
    "not finite accepted": ("        if bad.any():\n", "        if False:\n")}


def try_variant(item):
    name, (original, broken) = item
    source = (ROOT / SCRIPT).read_text()
    if original and source.count(original) != 1:
        return name, {"caught": False, "problem": f"text found {source.count(original)} times"}
    with tempfile.TemporaryDirectory() as folder:
        tree = Path(folder)
        for part in ("core", "contracts", "tests/__init__.py", "tests/skills/__init__.py"):
            if (ROOT / part).exists():
                (tree / part).parent.mkdir(parents=True, exist_ok=True)
                (tree / part).symlink_to(ROOT / part)
        # copied, not linked: fold_rules.py puts the scripts folder beside its resolved path first in sys.path
        for folder_name in ("skills/hep-ml/assets", "skills/hep-ml/scripts"):
            shutil.copytree(ROOT / folder_name, tree / folder_name, ignore=shutil.ignore_patterns("__pycache__"))
        (tree / SCRIPT).write_text(source.replace(original, broken) if original else source)
        (tree / TESTS).parent.mkdir(parents=True, exist_ok=True)
        for part in (TESTS, "tests/skills/hep_ml/interface_checks.py", "tests/skills/hep_ml/__init__.py"):
            if (ROOT / part).exists():
                shutil.copy(ROOT / part, tree / part)
        shutil.copytree(ROOT / "tests/skills/hep_ml/fixtures/interfaces", tree / "tests/skills/hep_ml/fixtures/interfaces")
        loaded = subprocess.run([sys.executable, "-B", "-c", "import tests.skills.hep_ml.test_generative_report as t; print(t.report.__file__)"],
                                cwd=tree, capture_output=True, text=True).stdout.strip()
        if not loaded or Path(loaded).resolve() != (tree / SCRIPT).resolve():
            return name, {"caught": False, "tests": [], "problem": "the tests did not load the changed script"}
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", "-f", "tests.skills.hep_ml.test_generative_report"], cwd=tree, capture_output=True, text=True)
    return name, {"caught": done.returncode != 0, "tests": sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M))),
                  "ran": (re.findall(r"^Ran (\d+)", done.stderr, re.M) or ["0"])[0]}


def main():
    with ThreadPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 2) as pool:
        found = dict(pool.map(try_variant, VARIANTS.items()))
    control = found.pop("no defect (control)")
    missed = [name for name, r in found.items() if not r["caught"] or not r["tests"]]
    Path(sys.argv[1]).write_text(json.dumps({"control_passes": not control["caught"] and "problem" not in control, "control": control, "variants": len(found), "missed": missed, "results": found}, indent=1))
    print(json.dumps({"control_passes": not control["caught"] and "problem" not in control, "variants": len(found), "missed": missed}))
    return 1 if missed or control["caught"] or "problem" in control else 0


if __name__ == "__main__":
    sys.exit(main())

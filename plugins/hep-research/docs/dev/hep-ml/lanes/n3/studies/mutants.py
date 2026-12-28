"""Mutants of compare_model_runs.py on a copy of the needed files. Usage: mutants.py PLUGIN_ROOT WORK_DIR"""
import re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root, work = Path(sys.argv[1]), Path(sys.argv[2])
S, T = "skills/hep-ml/scripts/compare_model_runs.py", "tests/skills/hep_ml/test_compare_model_runs_test_sample.py"
M = [("none", "", "", ""),
 ("verdict", "revert", 'lines.append(f"seed-difference-only: the {result[\'level\'] * 100:.0f}% interval over the seeds excludes zero, "', 'lines.append(f"Supported: the {result[\'level\'] * 100:.0f}% interval over the seeds excludes zero, "'),
 ("compare_events", "seed part dropped", "seed_variance = sum(v for v, _ in parts)", "parts = [(0.0, d) for _, d in parts]; seed_variance = 0.0"),
 ("compare_events", "test-sample part dropped", "* n_groups / (n_groups - 1)\n", "* 0.0\n"),
 ("compare_events", "no G/(G-1)", "* n_groups / (n_groups - 1)\n", "\n"),
 ("compare_events", "groups ignored", 'if baseline["group"] is None:\n        n_groups', 'if True:\n        n_groups'),
 ("_t_quantile", "normal quantile", "value = student_t_quantile(p, dof)", "value = statistics.NormalDist().inv_cdf(p)"),
 ("compare_events", "bootstrap not paired between the models", "- sum(f(weights) for f in functions_b) / len(functions_b)))", "- (sum(f(weights) for f in functions_b) / len(functions_b))[::-1]))"),
 ("compare_events", "sign of rmse", 'sign = -1.0 if metric == "rmse" else 1.0', "sign = 1.0"),
 ("compare_events", "dof from all groups, not the rare class", "n_effective = min(effective)", "n_effective = float(n_groups)"),
 ("_metric_function", "ties count nothing", "0.5 * (below[:, low] + below[:, high]) if ties else", ""),
 ("compare_events", "undefined resamples accepted", "if undefined > MAX_UNDEFINED_RESAMPLES * resamples:", "if False:")]
def run(i):
    name, kind, a, b = M[i]; d = work / f"m{i}"; text = (root / S).read_text()
    assert not a or text.count(a) == 1, (kind, text.count(a))
    for f in (S, T, "core"):
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(root / f, d / f) if f == "core" else shutil.copy(root / f, d / f)
    for p in ("tests", "tests/skills", "tests/skills/hep_ml"): (d / p / "__init__.py").touch()
    if a: (d / S).write_text(text.replace(a, b))
    p = subprocess.run([sys.executable, "-B", "-m", "unittest", T[:-3].replace("/", ".")], cwd=d, capture_output=True, text=True)
    return f"{name:18s} {kind:42s} rc {p.returncode} killed by: " + (", ".join(sorted({x + ' (' + w + ')' for w, x in re.findall(r"^(FAIL|ERROR): (\w+)", p.stderr, re.M)})) or "-")
with ThreadPoolExecutor(4) as pool: print("\n".join(pool.map(run, range(len(M)))))

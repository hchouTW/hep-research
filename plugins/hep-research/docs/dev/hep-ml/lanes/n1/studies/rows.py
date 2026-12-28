"""Rows of the acceptance table that need no toy study (lane N1). SYNTHETIC. Usage: rows.py PARENT_SCRIPT, in plugins/hep-research."""
import importlib.util, json, subprocess, sys
import numpy as np
sys.path[:0] = [".", "skills/hep-ml/scripts"]
import domain_shift_report as new
from scipy import stats
spec = importlib.util.spec_from_file_location("parent_report", sys.argv[1]); old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
rng, out = np.random.default_rng(20261228), {}
def whole(reference_rows, target_rows, **k):
    return new.compare_samples(reference_rows, np.ones(len(reference_rows)), None, target_rows, np.ones(len(target_rows)), None, [f"x{i}" for i in range(reference_rows.shape[1])], alpha=0.05, seed=int(rng.integers(2**31)), **k)
same = []
for n, m in ((100, 80), (1000, 1000), (5000, 700), (20000, 3000), (50000, 50000)):
    reference_rows, target_rows = rng.normal(size=(n, 2)), rng.normal(0.02, 1, (m, 2)).round(3)
    r = whole(reference_rows, target_rows)["features"]
    for i in range(2):
        a = (reference_rows[:, i], np.ones(n), target_rows[:, i], np.ones(m))
        same.append({k: v for k, v in r[f"x{i}"]["ks"].items() if k in ("d", "p", "n_eff")} == old.ks_test(*a) and r[f"x{i}"]["wasserstein"] == old.wasserstein(*a) and r[f"x{i}"]["binned_chi2"] == old.binned_chi2(*a, 20))
out["N2 unchanged: ks, wasserstein and binned_chi2 equal the parent"] = same
for f, n, s in ((10, 600, 1.0), (2, 600, 6.0), (2, 20000, 6.0)):
    reports = [whole(rng.normal(size=(n, f)), rng.normal(s, 1, (n, f))) for _ in range(5)]
    out[f"large shift {s} sigma, {f} features, {n} rows"] = [[r["shift_detected"], r["classifier_test"]["status"], r["classifier_test"]["reason"]] for r in reports]
for c in (0.5, 0.8):
    cov = [[1, c], [c, 1]]
    r, t = rng.normal(size=(200000, 2)), rng.multivariate_normal([0, 0], cov, 200000)
    log_ratio = [stats.multivariate_normal([0, 0], cov).logpdf(x) - stats.multivariate_normal([0, 0], np.eye(2)).logpdf(x) for x in (r, t)]
    exact = stats.mannwhitneyu(log_ratio[1], log_ratio[0]).statistic / 200000 ** 2
    got = [whole(rng.normal(size=(20000, 2)), rng.multivariate_normal([0, 0], cov, 20000))["classifier_test"]["auc"] for _ in range(4)]
    out[f"AUC at correlation {c}"] = {"likelihood ratio": exact, "split test": got, "difference of the mean": float(np.mean(got) - exact), "tolerance": 0.01}
ok = all(same) and all(x[0] is True for k, v in out.items() if k.startswith("large") for x in v) and all(abs(v["difference of the mean"]) <= 0.01 for k, v in out.items() if k.startswith("AUC"))
print(json.dumps({"all_passed": ok, **out}, indent=1)); sys.exit(0 if ok else 1)

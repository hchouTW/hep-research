"""False alarms of the row-level p-value of the parent for heavy weights without groups. SYNTHETIC. Usage: base_weighted_rows.py PARENT_SCRIPT, in plugins/hep-research."""
import importlib.util, sys
import numpy as np
sys.path[:0] = [".", "skills/hep-ml/scripts"]
import domain_shift_report as new
spec = importlib.util.spec_from_file_location("parent_report", sys.argv[1]); old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
for kind in ("60%", "30%", "20%", "ln2", "ln3", "ln4"):
    rng, alarms, enough, alarms_enough = np.random.default_rng(3), 0, 0, 0
    for _ in range(2000):
        w = np.ones(3000)
        if kind.startswith("ln"):
            w = rng.lognormal(0, float(kind[2:]), 3000)
        else:
            share = float(kind[:-1]) / 100
            w[0] = 2999 * share / (1 - share)
        low = old.ks_test(rng.normal(size=3000), w, rng.normal(size=2000), np.ones(2000))["p"] < 0.0125
        ok = new.effective_groups(w) >= 8
        alarms, enough, alarms_enough = alarms + low, enough + ok, alarms_enough + (ok and low)
    print(kind, f"base p<0.0125 in {alarms / 20:.2f}%; with 8 effective rows {alarms_enough} of {enough}", flush=True)

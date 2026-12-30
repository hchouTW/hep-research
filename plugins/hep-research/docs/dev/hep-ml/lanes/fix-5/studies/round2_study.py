"""After review 1 of FIX-5. SYNTHETIC. Run in plugins/hep-research.
  round2_study.py sizes OUT_FILE              parts whose runs differ in size, a flag shared by 10% of the runs, equal laws per run: false findings at 5%, seeds [20263001, case, toy]
  round2_study.py verdicts OUT_FILE EARLIER_SCRIPT   status, verdict and AUC of the cases of dealt_groups_study.py against the version with all draws, at four levels"""
import collections, importlib.util, json, sys, time
from pathlib import Path
import numpy as np

sys.path[:0] = [str(Path(__file__).parent)]
from dealt_groups_study import BASE, CASES, pair, shift  # noqa: E402

what, out_file = sys.argv[1], Path(sys.argv[2])
rows, began = [], time.time()
if what == "sizes":
    condition = shift.side_with_few_groups
    for number, (few, a, many, b) in enumerate(((12, 120, 60, 30), (12, 200, 60, 15), (12, 30, 60, 120), (12, 60, 60, 30))):
        toy, found = pair(few, many, dict(rows=a), dict(rows=b), flag=0.1, offset=0.0), collections.Counter()
        for j in range(2000):
            samples, options = toy(np.random.default_rng([20263001, number, j]))
            result = shift.split_test(*samples, seed=j, one_population=True, **options)
            found.update([result["status"]] + ["rejects"] * bool(result["rejects"]) + ["note"] * ("group_size_note" in result))
            shift.side_with_few_groups = lambda *_: None
            found["none: rejects"] += bool(shift.split_test(*samples, seed=j, **options)["rejects"])
            shift.side_with_few_groups = condition
        rows.append({"case": f"{few} runs of {a} rows beside {many} of {b}", "toys": 2000, **found})
        print(rows[-1], flush=True)
else:
    spec = importlib.util.spec_from_file_location("earlier_report", sys.argv[3])
    earlier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(earlier)
    for number, (name, (*_, make)) in enumerate(CASES.items()):
        if make is None:
            continue
        found = collections.Counter()
        for level, toys in ((None, 100), (0.01, 40), (0.001, 40), (0.0003, 10)):
            for j in range(toys):
                samples, options = make(np.random.default_rng([BASE, j, number]))
                options = {**options, **({} if level is None else {"alpha": level})}
                one, two = (m.split_test(*samples, seed=j, one_population=True, **options) for m in (shift, earlier))
                same = all(one[k] == two[k] for k in ("status", "reason", "rejects", "auc", "t", "condition_for_few_groups")) and (not one["rejects"] or one["p"] == two["p"])
                found.update(["same" if same else "different", "rejects" if one["rejects"] else one["status"]] + ["fewer draws"] * (one.get("permutation_draws") == 2000 and options["alpha"] < 0.025))
        rows.append({"case": name, **found})
        print(rows[-1], flush=True)
out_file.write_text(json.dumps({"synthetic": True, "seconds": round(time.time() - began), "rows": rows}, indent=1) + "\n")

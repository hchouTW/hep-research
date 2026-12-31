"""Two versions of domain_shift_report.py on the cases of toy_study.py and tied_study.py of lane N1 (unit FIX-2). SYNTHETIC. Run in plugins/hep-research.
  same_output.py compare EARLIER_SCRIPT STUDY_FOLDER OUT_FILE TASK TASKS [TOYS_PER_CASE]
      EARLIER_SCRIPT of 74ff85c29. The whole output has to be equal, byte by byte, when two grouped samples have one name of the group column;
      with two names (run too) the verdict may change from shift to inconclusive only. For the comparison of round 2 see the version in the history of the branch
  same_output.py absent EARLIER_SCRIPT STUDY_FOLDER OUT_FILE TASK TASKS [TOYS_PER_CASE]
      the cases of absent_value.py with groups in one sample: verdicts and remarks of the present script"""
import collections, importlib.util, json, sys
from pathlib import Path
import numpy as np
sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "skills/hep-ml/scripts")]
import domain_shift_report as present
what, script, folder, out_file = sys.argv[1], sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])
task, tasks, toys = int(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7]) if len(sys.argv) > 7 else 8
spec = importlib.util.spec_from_file_location("earlier_report", script); earlier = importlib.util.module_from_spec(spec); spec.loader.exec_module(earlier)
counts, wrong, table = collections.Counter(), [], collections.defaultdict(collections.Counter)


class Both:
    def compare_samples(*samples, **options):
        grouped = sum(samples[k] is not None for k in (2, 5))
        for same in (True, False) if grouped == 2 else (options.get("same_group_kind", True),):
            a, b = (m.compare_samples(*samples, **{**options, "same_group_kind": same}) for m in (present, earlier))
            equal = json.dumps(a, allow_nan=False) == json.dumps(b, allow_nan=False)
            kind = ("no groups", "one grouped", f"both grouped, {'one name' if same else 'two names'}")[grouped]
            change = f"{b['verdict']} -> {a['verdict']}"
            counts[f"{kind}: {'equal' if equal else change}"] += 1
            table[case][f"{kind}: {change}"] += 1
            if not equal and (grouped < 2 or same or (a["verdict"] != b["verdict"] and change != "shift -> inconclusive")):
                wrong.append(case)
        return a


def study(name, end):
    space = {"__name__": name}
    exec((folder / (name + ".py")).read_text().split(end)[0], space)
    return space


if what == "compare":
    toy, tied = study("toy_study", "\np = argparse"), study("tied_study", "\nparser = argparse")
    cases = [(toy, c, n) for c, n in enumerate(toy["CASES"])] + [(tied, c, n) for c, n in enumerate(tied["CASES"])]
    for space, c, case in cases[task::tasks]:
        rng = np.random.default_rng([space["BASE"] + 700000, c])
        for _ in range(toys):
            if space is toy:
                toy["toy"](Both, rng, **toy["CASES"][case][3])
                continue
            _, kind, layout, changed = tied["CASES"][case]
            before, after = tied["KINDS"].get(kind, (0.05, 0.05))
            pair = [tied["one_side"](rng, kind, p, **side) for p, side in zip((before, after if changed else before), tied["LAYOUTS"][layout])]
            Both.compare_samples(*pair[0], *pair[1], ["x0", "x1"], alpha=0.05, seed=int(rng.integers(2 ** 31)), same_group_kind=False)
        counts["cases"] += 1
else:
    absent = study("absent_value", "\nparser = argparse")
    for j in range(task, toys, tasks):
        for c, (case, sides) in enumerate(absent["CASES"].items()):
            if sum("runs" in side for side in sides) != 1:
                continue
            rng = np.random.default_rng([20261230 + j, c])
            pair = [absent["one_side"](rng, **side) for side in sides]
            out = present.compare_samples(*pair[0], *pair[1], ["x0", "x1"], alpha=0.05, seed=int(rng.integers(2 ** 31)), same_group_kind=False)
            table[case].update([out["verdict"]] + ["marked"] * ("remark" in out))
out_file.write_text(json.dumps({"counts": counts, "wrong": wrong, "table": table}, indent=1))
sys.exit(1 if wrong else 0)

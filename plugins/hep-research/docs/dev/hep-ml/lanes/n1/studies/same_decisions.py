"""Do two versions of domain_shift_report.py give the same output, new fields removed, over the cases of toy_study.py and tied_study.py? (lane N1, round 5)
SYNTHETIC. Usage: same_decisions.py EARLIER_SCRIPT OUT_FILE TASK TASKS [TOYS_PER_CASE], in plugins/hep-research. Seeds are those of the studies, first toys of a case."""
import collections, importlib.util, json, sys
from pathlib import Path
import numpy as np
sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "skills/hep-ml/scripts")]
import domain_shift_report as present
spec = importlib.util.spec_from_file_location("earlier_report", sys.argv[1]); earlier = importlib.util.module_from_spec(spec); spec.loader.exec_module(earlier)
task, tasks, toys = int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]) if len(sys.argv) > 5 else 10
counts, differences = collections.Counter(), []


def known(out):
    """The output without the fields of round 5: remark, ks.decided_by, and the limits in few_values, which follow another rule now."""
    out = json.loads(json.dumps(out, allow_nan=False))
    out.pop("remark", None)
    for v in out["features"].values():
        v["ks"].pop("decided_by", None)
        for k in ("change_of_fraction_found", "loss_not_found"):
            (v["few_values"] or {}).pop(k, None)
    return out


class Both:
    def compare_samples(*samples, **options):
        a, b = (m.compare_samples(*samples, **options) for m in (present, earlier))
        counts.update(["compared", f"verdict {b['verdict']}"] + ["with a remark"] * ("remark" in a))
        if known(a) != known(b):
            differences.append(case)
        return a


def study(name, end):
    space = {"__name__": name}
    exec(Path(__file__).with_name(name + ".py").read_text().split(end)[0], space)
    return space


toy, tied = study("toy_study", "\np = argparse"), study("tied_study", "\nparser = argparse")
cases = [(toy, c, n) for c, n in enumerate(toy["CASES"])] + [(tied, c, n) for c, n in enumerate(tied["CASES"])]
for space, c, case in cases[task::tasks]:
    rng = np.random.default_rng([space["BASE"], c])
    for _ in range(toys):
        if space is toy:
            toy["toy"](Both, rng, **toy["CASES"][case][3])
            continue
        _, kind, layout, changed = tied["CASES"][case]
        before, after = tied["KINDS"].get(kind, (0.05, 0.05))
        pair = [tied["one_side"](rng, kind, p, **side) for p, side in zip((before, after if changed else before), tied["LAYOUTS"][layout])]
        Both.compare_samples(*pair[0], *pair[1], ["x0", "x1"], alpha=0.05, seed=int(rng.integers(2 ** 31)), same_group_kind=False)
    counts["cases"] += 1
Path(sys.argv[2]).write_text(json.dumps({"counts": counts, "different": differences}, indent=1))
sys.exit(1 if differences else 0)

"""Does calibration.py decide as it did at COMMIT, where the coverage toys were judged? New fields and warnings are left out.
Usage: same_decisions.py PLUGIN_ROOT COMMIT FOLDER OUT.json SEED TOYS SHARE OF

Every case of coverage_toys.py with TOYS toys: all numbers, verdicts and outcomes of the tables before and after a Platt map and
of the paired test, and the counts of the study itself, must be equal. The same for the whole output of the command line, once per case
with two classes.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

root, commit, folder, report_file = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve(), Path(sys.argv[4])
seed, toys, share, of = map(int, sys.argv[5:9])
script = "skills/hep-ml/assets/calibration.py"
old = folder / "earlier" / script
old.parent.mkdir(parents=True, exist_ok=True)
old.write_text(subprocess.run(["git", "show", f"{commit}:./{script}"], cwd=root, capture_output=True, text=True, check=True).stdout)
if not (folder / "earlier" / "core").exists():
    (folder / "earlier" / "core").symlink_to(root / "core")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


study = load(Path(__file__).with_name("coverage_toys.py"), "coverage_toys")
modules = load(old, "earlier"), load(root / script, "present")
np.seterr(over="ignore")


def text(o):
    return json.dumps(o, sort_keys=True, default=lambda v: v.tolist())


def without_news(answer):
    """The output without the new fields, and without the new warnings among the old ones."""
    added = answer.pop("map_warnings", [])
    answer.pop("fit_sample_terms", None)
    for block in (answer, answer.get("calibration", {})):
        block["warnings"] = [t for t in block.get("warnings", []) if t not in added]
    return answer


rows = []
for number in range(share, len(study.CASES), of):
    case = study.CASES[number]
    run = {"calibrated": study.calibrated, "shape": study.shape, "repair": study.repair, "classes": study.classes}[case["study"]]
    counts = [text(run(m, case, lambda toy: np.random.default_rng([seed, number, toy]), toys)) for m in modules]
    row = {"case": number, "study": case["study"], "toys": toys, "same_counts": counts[0] == counts[1], "different_toys": 0}
    if case["study"] != "classes":
        shift = np.log(case.get("factor", 1.0))
        for toy in range(toys):
            rng = np.random.default_rng([seed + 1, number, toy])
            fit, evaluation = ((z + shift, y, w) for z, y, w in (study.sample(rng, **case), study.sample(rng, **case)))
            answers = []
            for m in modules:
                try:
                    outcome, tested = study.platt(m, fit, evaluation)
                    answers.append(text([outcome, *(tested[k] for k in ("before", "after", "change", "net", "losses"))]))
                except ValueError as exc:
                    answers.append(str(exc))
            row["different_toys"] += answers[0] != answers[1]
        files = []
        for name, (z, y, w), first in (("fit", fit, 0), ("eval", evaluation, 10 ** 6)):
            files.append(folder / f"{name}.json")
            files[-1].write_text(json.dumps({"id": [first + i for i in range(y.size)], "score": z.tolist(), "label": y.tolist(), "weight": w.tolist()}))
        options = ["--fit", files[0], "--eval", files[1], "--id-col", "id", "--score-kind", "logit", "--method",
                   ("platt", "temperature", "isotonic")[number % 3], *(["--isotonic-negative-weights", "merge"] if number % 3 == 2 else []),
                   *(["--output-semantics", "density-ratio"] if number % 2 else [])]
        done = [subprocess.run([sys.executable, "-B", str(tool), *map(str, options)], capture_output=True, text=True)
                for tool in (old, root / script)]
        row["exit"] = [d.returncode for d in done]
        row["same_output"] = text(without_news(json.loads(done[0].stdout))) == text(without_news(json.loads(done[1].stdout)))
    row["ok"] = row["same_counts"] and not row["different_toys"] and row.get("same_output", True) and len(set(row.get("exit", [0]))) == 1
    rows.append(row)
    print(row, flush=True)
report_file.write_text(json.dumps({"commit": commit, "seed": seed, "ok": all(r["ok"] for r in rows), "rows": rows}, indent=1))
sys.exit(not all(r["ok"] for r in rows))

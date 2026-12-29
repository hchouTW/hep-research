#!/usr/bin/env python3
"""Break each changed line of unit FIX-3 on purpose; the named tests must fail each time (row V of the card).

Usage: broken_variants.py REPOSITORY WORK_FOLDER [--part K/N]
Works on an export of HEAD in WORK_FOLDER (must not exist). Prints JSON; exit 0 when the unchanged copy passes and every variant
is caught.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

GRADERS, CASES = "evals/behavior/harness/graders.py", "evals/behavior/cases/l2_execution.json"
PLUGIN = "plugins/hep-research/"
SBI, SEARCH = PLUGIN + "skills/hep-ml/scripts/sbi_diagnostics.py", PLUGIN + "skills/hep-ml/scripts/search_hyperparameters.py"
COMMANDS = ("evals/behavior/tests", "test_ml_decision_cases")
POSTERIOR = (PLUGIN, "tests.skills.hep_ml.test_sbi_diagnostics.PosteriorReport.test_a_column_with_one_value_per_draw_is_named",
             "tests.skills.hep_ml.test_sbi_diagnostics.PosteriorReport.test_a_column_per_draw_in_other_layouts_is_named",
             "tests.skills.hep_ml.test_sbi_diagnostics.PosteriorReport.test_weights_are_mentioned")
MANIFEST = (PLUGIN, "tests.skills.hep_ml.test_search_hyperparameters.NumbersAndFolds.test_a_refused_split_manifest_says_what_is_wrong")
SHIPPED = (PLUGIN, "tests.skills.hep_ml.test_interfaces")
READER, CALIBRATION = PLUGIN + "skills/hep-ml/assets/table_reader.py", PLUGIN + "skills/hep-ml/assets/calibration.py"
COLUMNAR = (PLUGIN, "tests.skills.hep_ml.test_table_reader_columnar.ParquetTests")
IDS = (PLUGIN, "tests.skills.hep_ml.test_calibration_multiclass.CommandLine.test_correlated_rows")
# name -> (file, text, replacement, tests)
VARIANTS = {
    "any program may name the script": (GRADERS, "if not before or _LAUNCHERS.fullmatch(_base(before[0])) else None", "if True else None", COMMANDS),
    "module form refused": (GRADERS, 'if word.split(".")[-1] == module and', "if False and", COMMANDS),
    "any module counts": (GRADERS, 'if word.split(".")[-1] == module and', "if", COMMANDS),
    "argument of another script counts": (GRADERS, 'or word.endswith(".py") and _base(word) != script', "or False", COMMANDS),
    "code given with -c counts": (GRADERS, 'if python and (word == "-c" or', "if python and (False or", COMMANDS),
    "-c of a batch command refused": (GRADERS, 'if python and (word == "-c" or', 'if (word == "-c" or', COMMANDS),
    "module form behind echo": (GRADERS, "== module and _LAUNCHERS.fullmatch(_base(before[0])):", "== module:", COMMANDS),
    "only the last call obeys the fold rule": (GRADERS, "all(x[o] in allowed for x in calls for", "all(x[o] in allowed for x in calls[-1:] for", COMMANDS),
    "printing program behind a launcher": (GRADERS, "if _base(word) in _NO_RUN:", "if False:", COMMANDS),
    "here-document counts": (GRADERS, "            end = m[1]\n", "            pass\n", COMMANDS),
    "here-document for a shell left out": (GRADERS, 'and not re.search(r"\\b(ba|z|da|k)?sh\\b", line)', "", COMMANDS),
    "here-document never ends": (GRADERS, "end = None if line.strip() == end else end", "pass", COMMANDS),
    "unknown option accepted": (GRADERS, "        if not name.startswith(\"--\") or len(meant) != 1 or meant == [\"--help\"]:\n            return None",
                                "        if len(meant) != 1:\n            next(rest, None)\n            continue", COMMANDS),
    "help counts as a run": (GRADERS, ' or meant == ["--help"]', "", COMMANDS),
    "short option of two letters refused": (GRADERS, "if len(name) > 2 else []", "if len(name) > 4 else []", COMMANDS),
    "ambiguous option accepted": (GRADERS, "or len(meant) != 1 or", "or not meant or", COMMANDS),
    "option without value accepted": (GRADERS, '            if value.startswith("-"):\n                return None\n', "", COMMANDS),
    "first value of a repeated option": (GRADERS, "values[meant[0]] = value", "values.setdefault(meant[0], value)", COMMANDS),
    "value after an equals sign ignored": (GRADERS, "        if not equals:\n            value", "        if True:\n            value", COMMANDS),
    "fold rule ignored": (GRADERS, "all(x[o] in allowed for x in calls", "all(True for x in calls", COMMANDS),
    "only the first call": (GRADERS, "for x in calls)\n            and all(", "for x in calls[:1])\n            and all(", COMMANDS),
    "values of the options ignored": (GRADERS, "all(o in x and re.search(p, x[o])", "all(o in x", COMMANDS),
    "commands not separated": (GRADERS, "commands.append([])", "pass", COMMANDS),
    "line end does not separate": (GRADERS, 'f"; {x}" if x.strip()', 'f"{x}" if x.strip()', COMMANDS),
    "options on the next line cut": (GRADERS, 'and not x.lstrip().startswith("-") else', "else", COMMANDS),
    "line continuation not joined": (GRADERS, 're.sub(r"\\\\\\r?\\n", " ", text)', "text", COMMANDS),
    "placeholder read as a redirection": (GRADERS, 'lambda m: m[1].replace(" ", "_"), text)', "lambda m: m[0], text)", COMMANDS),
    "descriptor number stays": (GRADERS, 'text = re.sub(r"(?<=\\s)[12](?=>)", "", text)', "pass", COMMANDS),
    "redirection stays": (GRADERS, '        elif word and set(word) <= set("<>&|"):\n            next(left, None)\n', "", COMMANDS),
    "variables not followed": (GRADERS, "known.update({k: x for k, x in given.items() if len(x) < 10_000})", "pass", COMMANDS),
    "variables grow without limit": (GRADERS, "if len(x) < 10_000}", "}", COMMANDS),
    "variable full of options stays one word": (GRADERS, '.startswith("--"):\n        return value.split()', '.startswith("--"):\n        return [value]', COMMANDS),
    "variable that a variable sets": (GRADERS, '"".join(_expanded(m[2], known)) if "$" in m[2] else m[2]', "m[2]", COMMANDS),
    "assignment before a command refused": (GRADERS, "            command = command[1:]\n        if not command:", "            command = command[1:] or command\n            break\n        if not command:", COMMANDS),
    "export not known": (GRADERS, 'if command[:1] == ["export"]:', "if False:", COMMANDS),
    "keywords refused": (GRADERS, "while command and command[0] in _KEYWORDS:", "while False:", COMMANDS),
    "bash -c not read": (GRADERS, "if _base(command[0]) in _SHELLS and flag is not None and len(command) > flag + 1:", "if False:", COMMANDS),
    "backticks stay": (GRADERS, 'command = [w.strip("`") for w in command]', "pass", COMMANDS),
    "option missing in the case": (CASES, '       "--threads",\n', "", COMMANDS),
    "option too many in the case": (CASES, '       "--threads",\n', '       "--threads",\n       "--combine",\n', COMMANDS),
    "log without the split": (CASES, "2000 training events, 2000 test events, chosen at random\\n", "", COMMANDS),
    "log with another split": (CASES, "2000 training events, 2000 test events", "3200 training events, 800 test events", COMMANDS),
    "arrays per draw not named": (SBI, "return values.ndim > 1 and values.shape[:2] == first_draws.shape[:2]", "return False", POSTERIOR),
    "every array named": (SBI, "return values.ndim > 1 and values.shape[:2] == first_draws.shape[:2]", "return values.ndim > 1", POSTERIOR),
    "lists per draw not compared": (SBI, "return [np.shape(row)[:1] for row in values] == [np.shape(row)[:1] for row in first_draws]", "return True", POSTERIOR),
    "lists per draw not named": (SBI, "return [np.shape(row)[:1] for row in values] == [np.shape(row)[:1] for row in first_draws]", "return False", POSTERIOR),
    "rows of a simulation not sorted": (SBI, "values = values[order] if values.ndim == 1", "values = values if values.ndim == 1", POSTERIOR),
    "rows per draw not named": (SBI, "(np.maximum.reduceat(values, starts) != np.minimum.reduceat(values, starts)).any()\n        notes +=", "False\n        notes +=", POSTERIOR),
    "text column stops the report": (SBI, "        except table_reader.TableError as exc:", "        except ZeroDivisionError as exc:", POSTERIOR),
    "used columns named": (SBI, "        if name in used:\n            continue\n", "", POSTERIOR),
    "name with weight not enough": (SBI, 'if "weight" in str(name).lower():', "if False:", (POSTERIOR[0], POSTERIOR[3])),
    "column with empty cells left out in silence": (SBI, "if not only_text(args, name):", "if False:", POSTERIOR),
    "names reported as unreadable": (SBI, "if not only_text(args, name):", "if True:", POSTERIOR),
    "repeated id not named": (SEARCH, 'if repeated := report.get("duplicates_within_split"):', "if repeated := None:", MANIFEST),
    "one split counted": (SEARCH, "sum(map(len, repeated.values()))", "len(repeated)", MANIFEST),
    "stub comes back": (PLUGIN + "skills/hep-ml/scripts/apply_bdt.py", "from __future__ import annotations", 'from __future__ import annotations\nSTUB = {"reason": "not-implemented"}', SHIPPED),
    "route to a tool that does not exist": (PLUGIN + "skills/hep-ml/references/ml-analysis.md", "(OmniFold, DCTR)", "(OmniFold: `omnifold_train.py`; DCTR)", SHIPPED),
    "page names it with its folder only": (PLUGIN + "skills/hep-ml/references/sbi-training.md", "# ", "`scripts/omnifold_train.py` # ", SHIPPED),
    "help names a bare file": (PLUGIN + "skills/hep-ml/scripts/apply_bdt.py", "from __future__ import annotations", "from __future__ import annotations  # omnifold_train.py", SHIPPED),
    "integer to half precision": (READER, "        return stored.bit_width == 8\n", "        return True\n", COLUMNAR),
    "8 bits to half precision refused": (READER, "        return stored.bit_width == 8\n", "        return False\n", COLUMNAR),
    "link to a missing file left out": (READER, "not os.path.exists(os.path.join(folder, name))", "False", COLUMNAR),
    "linked folders not searched": (READER, "os.walk(path, followlinks=True)", "os.walk(path)", COLUMNAR),
    "ignored names refused": (READER, 'if not name.startswith(("_", ".")) and not os.path', "if not os.path", COLUMNAR),
    "ignored folders searched": (READER, 'inside[:] = [name for name in inside if not name.startswith(("_", "."))]', "pass", COLUMNAR),
    "empty ids accepted": (CALIBRATION, "    if blank:\n", "    if False:\n", IDS),
    "blank ids accepted": (CALIBRATION, "if not str(v).strip()]", "if not str(v)]", IDS),
    "events counted from 0": (CALIBRATION, "enumerate(ids or [], 1) if", "enumerate(ids or []) if", IDS),
    "page names a tool that does not exist": (PLUGIN + "skills/hep-ml/references/hyperparameter-search.md", "scripts/search_hyperparameters.py", "scripts/omnifold_train.py", SHIPPED),
}


def run(tree, tests):
    folder, *names = tests
    environment = {**os.environ, "OMP_NUM_THREADS": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", "-f", *names], cwd=tree / folder, env=environment, capture_output=True, text=True, timeout=100)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    failed = [line for line in done.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))]
    ran = " Ran " in " " + done.stderr.replace("\n", " ") and "Ran 0 tests" not in done.stderr
    return done.returncode == 0 and ran, failed[0][:150] if failed else done.stderr[-300:] if done.returncode else ""


def main():
    repository, tree = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    part, parts = map(int, sys.argv[4].split("/")) if len(sys.argv) > 4 else (1, 1)
    tree.mkdir()
    index = {**os.environ, "GIT_INDEX_FILE": str(tree / "index")}  # not `git archive`: the tests are marked export-ignore
    git = ["git", "-C", str(repository)]
    subprocess.run([*git, "read-tree", "HEAD"], env=index, check=True)
    subprocess.run([*git, "checkout-index", "-a", f"--prefix={tree}/"], env=index, check=True)
    chosen = dict(list(VARIANTS.items())[part - 1::parts])
    report = {"unchanged": {}, "caught": {}, "not_caught": []}
    for tests in {v[3] for v in chosen.values()}:
        report["unchanged"][" ".join(tests)] = run(tree, tests)[0]
    for name, (file, before, after, tests) in chosen.items():
        text = (tree / file).read_text(encoding="utf-8")
        if before not in text:
            report["not_caught"].append(f"{name}: text not found")
            continue
        (tree / file).write_text(text.replace(before, after, 1), encoding="utf-8")
        passed, why = run(tree, tests)
        (tree / file).write_text(text, encoding="utf-8")
        if passed:
            report["not_caught"].append(name)
        else:
            report["caught"][name] = why
    report["ok"] = all(report["unchanged"].values()) and not report["not_caught"]
    print(json.dumps(report, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

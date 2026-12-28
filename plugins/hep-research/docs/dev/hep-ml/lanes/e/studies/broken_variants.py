"""Broken variants of score_systematics.py on a copy of the needed files: which tests catch each one?
Usage: broken_variants.py PLUGIN_ROOT WORK_DIR; prints one line per variant, exit 1 when one survives."""
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

root, work = Path(sys.argv[1]), Path(sys.argv[2])
SCRIPT, MODULE = "skills/hep-ml/scripts/score_systematics.py", "tests.skills.hep_ml.test_score_systematics"
VARIANTS = [
    ("unchanged", "", ""),
    ("variance of two independent samples", 'if same_events:\n        alone', 'if False:\n        alone'),
    ("every pair of equal ids is shared", 'pairs = pair_events(nominal, varied, variation["events"] == "same-events", what)',
     'pairs = pair_events(nominal, varied, True, what)'),
    ("modifier name per sample", 'modifiers.append({"name": source, "type": "histosys"',
     'modifiers.append({"name": f"{source}_{name}", "type": "histosys"'),
    ("one-sided variation is mirrored", 'if "down" in sides else nominal["content"]\n',
     'if "down" in sides else 2 * nominal["content"] - sides["up"]["samples"][name]["content"]\n'),
    ("absolute weights", '"weight": chunk[config["weight_column"]]', '"weight": abs(chunk[config["weight_column"]])'),
    ("varied event stays in its nominal bin", 'b0, b1 = pairs["bin_nominal"][chosen], pairs["bin_varied"][chosen]',
     'b0 = b1 = pairs["bin_nominal"][chosen]'),
    ("groups ignored in the shift", 'if "group" in pairs:\n        cells', 'if False:\n        cells'),
    ("groups ignored in the nominal error", 'if "group" in events and len(weight):', 'if False:'),
    ("groups ignored in the yield and efficiency", 'if "group" in pairs:\n        _, code', 'if False:\n        _, code'),
    ("calibration not compared", '("model_hash", "calibration", "fold_rule")', '("model_hash", "fold_rule")'),
    ("fold rule not compared", '("model_hash", "calibration", "fold_rule")', '("model_hash", "calibration")'),
    ("model not compared", '("model_hash", "calibration", "fold_rule")', '("calibration", "fold_rule")'),
    ("observations rounded", '"data": base["total"].tolist()}]', '"data": base["total"].round().tolist()}]'),
    ("signal without staterror", '        modifiers.append({"name": staterror_name(config)',
     '        if entry["kind"] == "background":\n            modifiers.append({"name": staterror_name(config)'),
    ("matching by id alone", 'np.concatenate([nominal["sample"], varied["sample"]])\n', '0\n'),
    ("last edge open", 'place[values == edges[-1]] = len(edges) - 2', 'pass'),
    ("negative content clipped", 'content, _ = contents(varied, varied["sample"] == number, bins)',
     'content, _ = contents(varied, varied["sample"] == number, bins); content = content.clip(0)'),
    ("hash of the file not checked", 'if found != side["scores_sha256"]:', 'if False:'),
    ("lost events ignored", 'partner = np.concatenate([partner, alone])\n',
     'partner = np.concatenate([partner, alone]); pairs_lost = partner < 0; nominal = {**nominal, "weight": '
     'np.where(pairs_lost[:n], 0.0, nominal["weight"])}\n'),
    ("efficiency error from the numerator only", '(passed - values[side]) * weight', 'passed * weight'),
    ("groups of two samples always the same collision", 'if not config["groups_span_samples"]:', 'if False:'),
    ("groups of two samples never the same collision", 'if not config["groups_span_samples"]:', 'if True:'),
    ("zero contents: linear inside |theta| < 1", 'inside = theta * odd + even * theta ** 2 * (15 + theta ** 2 * (3 * theta ** 2 - 10))',
     'inside = np.where(theta > 0, theta * up, -theta * down)'),
    ("zero contents: best sign instead of the worst", 'lowest += np.minimum(plus, minus)', 'lowest += np.maximum(plus, minus)'),
    ("zero contents: sources not added", 'lowest += np.minimum(plus, minus)', 'lowest = np.minimum(plus, minus)'),
    ("varied total not checked", 'add("nothing-expected", total <= 0, variation', 'add("nothing-expected", total < -1e9, variation'),
    ("not checked counted as inside the domain", '(("flagged", "1"), ("not_flagged", "0"), ("not_checked", ""))',
     '(("flagged", "1"), ("not_flagged", "0"), ("not_checked", "none"))'),
    ("fold not compared", 'if same_events and (nominal["fold"]', 'if False and (nominal["fold"]'),
    ("unknown sample kind accepted", 'if side["sample_kind"] not in ("simulation", None) or', 'if side["sample_kind"] == "data" or'),
    ("region ignored", 'side.get("region") is not None', 'False'),
    ("changed label not found", 'if len(changed):', 'if False:'),
    ("lost ids of absent samples count", 'if len(np.unique(before // span)) < len(before):', 'if False:'),
    ("rounding counts as a change", 'np.where(np.abs(change) <= ROUNDING', 'np.where(np.abs(change) < 0 * ROUNDING'),
    ("kept values not compared", 'seen = "; ".join(', 'shares = {}; seen = "; ".join('),
    ("shared source written as a background nuisance", 'if len(moved) == 2:', 'if False:'),
]


def outcome(item):
    number, (title, old, changed) = item
    text = (root / SCRIPT).read_text()
    if text.count(old) != 1 and old:
        return title, None, [f"the text to replace occurs {text.count(old)} times"]
    place = work / f"variant{number}"
    for part in ("core", "contracts", "tests/__init__.py", "tests/skills/__init__.py", "tests/skills/hep_ml", "skills/hep-ml",
                 "skills/hep-statistics/scripts"):
        source = root / part
        if source.is_dir():
            shutil.copytree(source, place / part, ignore=shutil.ignore_patterns("__pycache__", "*.md"))
        elif source.is_file():
            (place / part).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, place / part)
    (place / SCRIPT).write_text(text.replace(old, changed) if old else text)
    res = subprocess.run([sys.executable, "-B", "-m", "unittest", MODULE], cwd=place, capture_output=True, text=True)
    caught = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", res.stderr, re.M)))
    shutil.rmtree(place)
    return title, res.returncode, caught


work.mkdir(parents=True, exist_ok=True)
good = True
with ThreadPoolExecutor(4) as pool:
    for title, code, caught in pool.map(outcome, enumerate(VARIANTS)):
        fits = (code == 0) if title == "unchanged" else bool(code) and bool(caught)
        good &= fits
        print(f"{'ok ' if fits else 'BAD'} {title}: {'passes' if code == 0 else 'caught by ' + ', '.join(caught)}", flush=True)
sys.exit(not good)

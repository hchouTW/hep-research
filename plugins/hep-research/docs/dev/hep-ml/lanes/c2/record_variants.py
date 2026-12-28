"""Broken variants of assets/bdt_records.py, each run against its own test module.

Usage: record_variants.py PLUGIN_ROOT REPORT.json [JOBS]      Exit 0 when the unchanged code passes and every variant is caught.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VARIANTS = {
    "fifth of a small sample held out": ("max(round(0.2 * n), min(n // 2, 1000))", "max(round(0.2 * n), 200)"),
    "lower minimum": ("MINIMUM_ROWS = 2 * HELD_OUT", "MINIMUM_ROWS = 100"),
    "axes in the units of the table": ("ROUNDING * size[active]", "np.ones(active.sum())"),
    "axes of the scaled features": ("center, step = sample[:, active].mean(axis=0), ROUNDING * size[active]",
                                    "center, step = sample[:, active].mean(axis=0), 1e-4 * sample[:, active].std(axis=0)"),
    "noise is whitened": ("resolved = sigma > RESOLVED * moved", "resolved = sigma > 0"),
    "everything in the residual": ("resolved = sigma > RESOLVED * moved", "resolved = sigma > 1e30"),
    "allowance of the noise in every threshold": ("((moved / unit)[resolved])", "(moved / unit)"),
    "noise in units of its spread": ("np.maximum(sigma, moved))", "np.maximum(sigma, 1e-3 * moved))"),
    "no allowance": ('value + allowance[name] if', 'value if'),
    "large allowance accepted": ("if largest > LARGEST_ALLOWANCE:", "if False:"),
    "allowance not recorded": ('"rounding_allowance": allowance}', '"rounding_allowance": 1.0}'),
    "constant tolerance of zero": ("tolerance[j] = ", "_ = "),
    "constant judged by the fitted rows": ("low, high = limits(j)", "low, high = lowest[j], highest[j]"),
    "constant only when exactly equal": ("constant = (highest - lowest <= 2 * ROUNDING * size) | (lowest.astype(np.float32) == highest.astype(np.float32))",
                                         "constant = highest == lowest"),
    "constants not in the bound": ("constant = 3 * int(model.white.constant.sum()) / (rows + 1)", "constant = 0"),
    "NaN found after the training": ("json.dumps(cfg[key], allow_nan=False)", "json.dumps(cfg[key])"),
    "groups ignored": ("groups if len(set(groups)) < len(groups) else None)", "None)"),
    "limit without groups in mind": ('if model.holdout != "random":', "if False:"),
    "one group held out": ("if len(taken) < 2:", "if False:"),
    "few rows left for the fit": ("if n - held.sum() < HELD_OUT:", "if False:"),
    "two statistics always": ("2 * bool(model.white.dim) + bool(model.white.dropped)", "2"),
    "limit of one statistic": ("1 - 0.05 / statistics))", "0.95))"),
    "patterns in another order": ("key=lambda p: (-len(p[1]), p[0])", "key=lambda p: (len(p[1]), p[0])"),
    "only 64 features": ("words = np.flatnonzero(~infinite), bits.view(np.uint64)", "words = np.flatnonzero(~infinite), bits.view(np.uint64)[:, :1]"),
    "infinite values kept": ("infinite |= np.isinf(x[:, j].astype(np.float32))", "pass"),
    "subsample of the first rows": ("rows[np.sort(np.random.default_rng(seed).choice(len(rows), cfg[\"domain_events\"], replace=False))]",
                                    "rows[:cfg[\"domain_events\"]]"),
    "negative seed": ("int(cfg[\"seed\"]) % 2 ** 32", "int(cfg[\"seed\"])"),
    "missing package stops the run": ("except ImportError as exc:", "except KeyError as exc:"),
    "failure of the fit stops the run": ("except (NumericalFailure, ValueError) as exc:", "except KeyError as exc:"),
    "reasons lost": ("\"rows\": sum(e[\"rows\"] for e in left_out)", "\"rows\": 0"),
    "ids guessed": ('{"name": None, "kind": "row-number"}', '{"name": None, "kind": "event-key"}'),
    "sample kind guessed": ('training_sample_kind=cfg.get("training_sample_kind")', 'training_sample_kind=cfg.get("training_sample_kind") or "simulation"'),
    "sample kind unchecked": ("if kind is not None and kind not in SAMPLE_KINDS:", "if False:"),
    "rounds of the first fold": ('[m["rounds"] for m in state["models"]],\n        training', '[state["models"][0]["rounds"]] * len(state["models"]),\n        training'),
    "present rates": ('int(state["n"] - np.isfinite(x[:, j]).sum())', 'int(np.isfinite(x[:, j]).sum())'),
    "rounded sentinel unnoticed": ("if stored != declared and", "if False and"),
    "no line on stderr": ('print(f"WARNING: {text}", file=sys.stderr)', "pass"),
    "wrong hash": ("hashlib.sha256(content).hexdigest(), \"rows\"", "hashlib.sha256(content + b' ').hexdigest(), \"rows\""),
    "Boolean number of events": ("isinstance(events, bool) or ", ""),
    "earlier files unnamed": (', "domain_model_*.json")', ")"),
}


def main():
    root, jobs = Path(sys.argv[1]).resolve(), int(sys.argv[3]) if len(sys.argv) > 3 else 4

    def run(item):
        name, change = item
        with tempfile.TemporaryDirectory() as top:
            copy = Path(top, "plugin")
            for folder in ("skills/hep-ml", "core", "contracts", ".claude-plugin", "tests/skills/hep_ml"):
                shutil.copytree(root / folder, copy / folder, ignore=shutil.ignore_patterns("__pycache__"))
            for file in ("tests/__init__.py", "tests/skills/__init__.py"):
                if (root / file).exists():
                    shutil.copy(root / file, copy / file)
            target = copy / "skills/hep-ml/assets/bdt_records.py"
            source = target.read_text(encoding="utf-8")
            if change:
                assert source.count(change[0]) == 1, (name, source.count(change[0]))
                target.write_text(source.replace(*change), encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", "-m", "unittest", "tests.skills.hep_ml.test_bdt_records"], cwd=copy,
                                  capture_output=True, text=True, timeout=1500)
        return name, {"exit_code": done.returncode, "failing": sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M))),
                      "ran": re.findall(r"^Ran (\d+)", done.stderr, re.M)}
    with ThreadPoolExecutor(jobs) as pool:
        report = dict(pool.map(run, [("unchanged", None), *VARIANTS.items()]))
    missed = [k for k, r in report.items() if (r["exit_code"] == 0) != (k == "unchanged")]
    Path(sys.argv[2]).write_text(json.dumps({"ok": not missed, "missed": missed, "runs": report}, indent=1))
    print(json.dumps({"variants": len(VARIANTS), "missed": missed}, indent=1))
    return int(bool(missed))


if __name__ == "__main__":
    sys.exit(main())

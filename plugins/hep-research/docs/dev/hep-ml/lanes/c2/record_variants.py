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
    "fifth of a small sample held out": ("max(round(0.2 * n), min(n // 2, 1000))", "round(0.2 * n)"),
    "lower minimum": ("MINIMUM_ROWS = 2 * HELD_OUT", "MINIMUM_ROWS = 100"),
    "no scaling": ("spread = np.where(constant, 1.0, spread * ((x - center) / spread).std(axis=0))", "spread = np.ones(x.shape[1])"),
    "axes not in the units of the table": ("white.basis = white.basis / spread[white.active, None]", "pass"),
    "null axes not in the units of the table": ("white.null = white.null / spread[white.active, None]", "pass"),
    "center not in the units of the table": ("white.mean = center + spread * white.mean", "white.mean = center"),
    "no allowance for single precision": ("SINGLE_PRECISION * (size / spread)[white.active]", "0 * (size / spread)[white.active]"),
    "constant tolerance of the domain model": ("white.constant_tol[j] = ", "_ = "),
    "constant judged by the subsample": ("low, high = limits(j)", "low, high = lowest[j], highest[j]"),
    "constant only when exactly equal": ("constant = (highest - lowest <= SINGLE_PRECISION * size) | (lowest.astype(np.float32) == highest.astype(np.float32))",
                                         "constant = highest == lowest"),
    "groups ignored": ("groups if len(set(groups)) < len(groups) else None)", "None)"),
    "limit without groups in mind": ('if model.holdout != "random":', "if False:"),
    "one group held out": ("except IndexError as exc:", "except KeyError as exc:"),
    "few rows left for the fit": ("if model.n_fit < HELD_OUT:", "if False:"),
    "two statistics always": ("3 if model.white.dropped else 2", "2"),
    "limit of one statistic": ("1 - 0.05 / statistics)", "0.95)"),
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

"""Metamorphic case of hep-statistics SEL-2 (Part B §7.3): the statistical part of the adjacent-cut swap, on
skills/hep-statistics/scripts/cutflow_stats.py; registered through tests/core/metamorphic.py and run by
tests/core/test_metamorphic.py (R10b registers the deterministic part).

From one event table with predicate flags, the chain root -> a -> b -> c -> d is read by cutflow_stats.efficiency_table,
then the same events with b and c swapped. When b and c are independent given a, their conditional efficiencies swap
within statistical errors: |eps_b(source) - eps_b(follow-up)| <= 3 (sigma_source + sigma_follow-up) (the two estimates
share events, so the sum of the errors bounds the error of the difference), likewise for c. A control with c equal to
b for most events (strongly dependent cuts) must break that bound, so the relation is not vacuous. All numbers
SYNTHETIC; fixed seeds.
"""
from __future__ import annotations

import importlib.util
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.core.metamorphic import Case  # noqa: E402

SCRIPT = ROOT / "skills" / "hep-statistics" / "scripts" / "cutflow_stats.py"


def _tool():
    spec = importlib.util.spec_from_file_location("cutflow_stats_metamorphic", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _events(rng: random.Random, n: int, dependent: bool) -> list:
    out = []
    for i in range(n):
        b = int(rng.random() < 0.6)
        c = (b if rng.random() < 0.9 else 1 - b) if dependent else int(rng.random() < 0.7)
        out.append({"key": i, "w": 1.0, "step_w": {},
                    "pred": {"a": int(rng.random() < 0.8), "b": b, "c": c, "d": int(rng.random() < 0.5)}})
    return out


def _swap_deltas(tc, dependent: bool) -> dict:
    from contracts import cutflow
    from tests.contracts import cutflow_fixtures as fx
    cs = _tool()
    events = _events(random.Random(20261211 + dependent), 4000, dependent)
    rows = {}
    with tempfile.TemporaryDirectory() as work_dir:
        for label, names in (("source", ["root", "a", "b", "c", "d"]), ("follow-up", ["root", "a", "c", "b", "d"])):
            st = fx.chain_steps(names)
            folder = Path(work_dir) / label
            folder.mkdir()
            sample = fx.mc_sample("mc", fx.aggregate(events, st, weights="unit"), weights="unit")
            sample["events"] = fx.write_events(folder, events, st)
            report, view = cutflow.read_cutflow(fx.document(st, [sample]), folder)
            tc.assertEqual(report["status"], "ok", (label, report["findings"]))
            table = cs.efficiency_table(cs.SampleModel(view, view.samples[0], folder))
            rows[label] = {r["step"]: r for r in table["conditional"]}
    out = {}
    for step in ("b", "c"):
        s, f = rows["source"][step], rows["follow-up"][step]
        out[step] = (abs(s["estimate"] - f["estimate"]), 3.0 * (s["sigma"] + f["sigma"]))
    for step in ("a", "d"):   # outside the swapped pair: exactly unchanged
        tc.assertEqual(rows["source"][step]["estimate"], rows["follow-up"][step]["estimate"])
    return out


def independent_cuts_swap_within_errors(tc):
    for step, (delta, bound) in _swap_deltas(tc, dependent=False).items():
        with tc.subTest(step=step):
            tc.assertLessEqual(delta, bound)
    dep = _swap_deltas(tc, dependent=True)
    tc.assertTrue(any(delta > bound for delta, bound in dep.values()), dep)


CASES = [
    Case("sel2-adjacent-cut-swap-statistical", "adjacent-cut-swap", independent_cuts_swap_within_errors,
         needs=("numpy", "scipy")),
]

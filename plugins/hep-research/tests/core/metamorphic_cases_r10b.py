"""Metamorphic case of hep-statistics R10b (Part B §7.3, R10a design §9): the deterministic part of the adjacent-cut
swap on contracts/cutflow.py, registered through tests/core/metamorphic.py and run by tests/core/test_metamorphic.py.

From one event table with predicate flags, the chain root -> a -> b -> c -> d is aggregated by the independent
reference of tests/contracts/cutflow_fixtures.py, then the same events with b and c swapped (their predicates commute:
survival is the AND along the path). Both documents validate ok with their event tables; the final n is bitwise equal,
the final sumw equal within the validator's tolerance, and the conditional efficiencies n_k / n_parent of every step
outside the swapped pair exactly equal. The statistical part (independent cuts swap their conditional efficiencies
within errors) needs SEL-2 / SEL-3 and stays pending (R10b record, Deferred metamorphic tests).
"""
from __future__ import annotations

import math
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.core.metamorphic import Case, Pending  # noqa: E402


def adjacent_cut_swap(tc):
    from contracts import cutflow
    from tests.contracts import cutflow_fixtures as fx
    rng = random.Random(20261210)
    order = ["root", "a", "b", "c", "d"]
    swapped = ["root", "a", "c", "b", "d"]
    steps = fx.chain_steps(order)
    events = fx.random_events(rng, steps, 500, signed=True)
    out = {}
    with tempfile.TemporaryDirectory() as work_dir:
        for label, names in (("source", order), ("follow-up", swapped)):
            st = fx.chain_steps(names)
            folder = Path(work_dir) / label
            folder.mkdir()
            sample = fx.mc_sample("mc", fx.aggregate(events, st))
            sample["events"] = fx.write_events(folder, events, st)
            report, _ = cutflow.read_cutflow(fx.document(st, [sample]), folder)
            tc.assertEqual(report["status"], "ok", (label, report["findings"]))
            out[label] = (sample["yields"], {s["name"]: s["parent"] for s in st})
    (y1, p1), (y2, p2) = out["source"], out["follow-up"]
    tc.assertEqual(y1["d"]["n"], y2["d"]["n"])
    delta = 4.0 * min(1.0, y1["d"]["n"] * 2.0 ** -53) * math.sqrt(y1["d"]["n"] * y1["d"]["sumw2"])
    tc.assertLessEqual(abs(y1["d"]["sumw"] - y2["d"]["sumw"]), delta)
    for step in ("a", "d"):
        with tc.subTest(step=step):
            e1 = (y1[step]["n"], y1[p1[step]]["n"])
            e2 = (y2[step]["n"], y2[p2[step]]["n"])
            tc.assertEqual(e1, e2)


CASES = [
    Case("r10b-adjacent-cut-swap", "adjacent-cut-swap", adjacent_cut_swap),
]

PENDING = [
    Pending("adjacent-cut-swap", "SEL-2 / SEL-3 (statistical part)",
            "independent cuts swap their conditional efficiencies within statistical errors: needs the cutflow "
            "efficiencies and their covariance (SEL-2) or N-1 factorization (SEL-3)"),
]

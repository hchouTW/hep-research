"""Metamorphic cases of hep-statistics T3 (build_covariance.py dataset brought to robust; Part B §7.3 and the STEP0
transformations of tests/core/metamorphic.py), registered through tests/core/metamorphic.py and run by
tests/core/test_metamorphic.py. Inputs are the SYNTHETIC records of tests/core/test_build_covariance_robust.py.

Bin reordering of §7.3 does not apply: the bins of a dataset record are ordered (increasing edges) and the kernel
depends on their distance in log x. Tolerances: REL 1e-12 relative to the largest |entry| (sums of the same products in
another order, a few ulps).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for _p in (str(ROOT), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tests.core.metamorphic import Case  # noqa: E402

REL = 1e-12


def _close(tc, a, b, what):
    import numpy as np
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    tc.assertLessEqual(float(np.abs(a - b).max()), REL * max(1.0, float(np.abs(a).max())), what)


def _component_order(tc):
    """input-order-permutation: the uncertainty columns listed in reverse order give the same C and the same verdict."""
    from tests.core.test_build_covariance_robust import dataset, default_uncs, record
    c1, o1, d1 = dataset(record(default_uncs()))
    c2, o2, d2 = dataset(record(list(reversed(default_uncs()))))
    tc.assertEqual((c1, o1["status"]), (c2, o2["status"]))
    _close(tc, d1["matrix"], d2["matrix"], "C under a reordering of the columns")


def _unit_rescaling(tc):
    """unit-rescaling: every uncertainty (and value) times c gives C times c^2; the bin axis times c (edges in other
    units) leaves C unchanged, since the kernel depends on x_i / x_j only. The verdict is unchanged."""
    from tests.core.test_build_covariance_robust import dataset, default_uncs, record, EDGES
    import numpy as np
    base_code, base, d0 = dataset(record(default_uncs()))
    for c in (1e-3, 7.0):
        scaled = default_uncs()
        for u in scaled:
            u["values"] = [c * v for v in u["values"]]
        code, out, d1 = dataset(record(scaled, values=[c * v for v in (100.0, 50.0, 20.0, 8.0, 3.0)]))
        tc.assertEqual((code, out["status"]), (base_code, base["status"]))
        _close(tc, np.asarray(d1["matrix"]) / c ** 2, d0["matrix"], f"C under values x {c}")
    code, out, d2 = dataset(record(default_uncs(), edges=[1000.0 * e for e in EDGES]))
    tc.assertEqual((code, out["status"]), (base_code, base["status"]))
    _close(tc, d2["matrix"], d0["matrix"], "C under the bin axis x 1000")


def _identifier_renaming(tc):
    """identifier-renaming: a source renamed consistently in the record and the lengths file gives the same C."""
    import json
    from tests.core.test_build_covariance_robust import LENGTHS, dataset, default_uncs, record
    _, _, d0 = dataset(record(default_uncs()))
    uncs = default_uncs()
    uncs[1]["name"] = "acceptance_renamed"
    lengths = json.loads(json.dumps(LENGTHS))
    lengths["components"]["acceptance_renamed"] = lengths["components"].pop("acceptance")
    code, out, d1 = dataset(record(uncs), lengths=lengths)
    tc.assertEqual((code, out["status"]), (0, "ok"))
    _close(tc, d1["matrix"], d0["matrix"], "C under a consistent renaming")


CASES = [
    Case("t3-build-covariance-component-order", "input-order-permutation", _component_order, needs=("numpy",)),
    Case("t3-build-covariance-unit-rescaling", "unit-rescaling", _unit_rescaling, needs=("numpy",)),
    Case("t3-build-covariance-renaming", "identifier-renaming", _identifier_renaming, needs=("numpy",)),
]

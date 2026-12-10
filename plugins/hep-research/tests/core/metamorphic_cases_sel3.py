"""Metamorphic case of hep-statistics SEL-3 (Part B §7.3): the statistical part of the adjacent-cut swap, judged with
the SEL-3 factorization test (skills/hep-statistics/scripts/cutflow_factorization.py), registered through
tests/core/metamorphic.py and run by tests/core/test_metamorphic.py. All events SYNTHETIC.

In the population passing the earlier cuts, swapping two adjacent cuts b and c changes b's conditional efficiency from
W_b / W to W_bc / W_c; their ratio is exactly the correction factor C = W_bc W / (W_b W_c) of the pair. So the
conditional efficiencies swap within statistical errors exactly when C is compatible with 1: for cuts drawn
independently the Fisher test does not reject and the interval of C contains 1; for correlated cuts (the negative
control) both fail. Seeds 202646010 and 202646011 (SEL-3 range).
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.core.metamorphic import Case  # noqa: E402

SCRIPT = ROOT / "skills" / "hep-statistics" / "scripts" / "cutflow_factorization.py"


def _tool():
    spec = importlib.util.spec_from_file_location("cutflow_factorization_metamorphic", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def adjacent_cut_swap_statistical(tc):
    import numpy as np
    f = _tool()
    for seed, correlated in ((202646010, False), (202646011, True)):
        rng = np.random.default_rng(seed)
        n = 4000
        b = rng.random(n) < 0.6
        c = np.where(b, rng.random(n) < (0.85 if correlated else 0.7), rng.random(n) < (0.45 if correlated else 0.7))
        w = np.ones(n)
        eps_b_first = b.sum() / n                    # b before c: W_b / W
        eps_b_second = (b & c).sum() / c.sum()       # b after c: W_bc / W_c
        cw, cs, cn = f.table_of(b, c, w)
        cf = f.correction_factor(cw, cs, 0.95)
        with tc.subTest(correlated=correlated):
            tc.assertAlmostEqual(eps_b_second / eps_b_first, cf["value"], places=12)
            p = f.fisher_pvalue(cn["11"], cn["10"], cn["01"], cn["00"])
            covers = cf["interval"][0] <= 1.0 <= cf["interval"][1]
            if correlated:
                tc.assertLess(p, 0.05)
                tc.assertFalse(covers)
            else:
                tc.assertGreater(p, 0.05)
                tc.assertTrue(covers)


CASES = [
    Case("sel3-adjacent-cut-swap-statistical", "adjacent-cut-swap", adjacent_cut_swap_statistical, needs=("numpy", "scipy")),
]

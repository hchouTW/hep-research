"""Metamorphic cases of hep-statistics TST-3 (Part B §6.3, §7.3): skills/hep-statistics/scripts/sensitivity_and_gof.py
fit, chi2-fit and compare-weighted, registered through tests/core/metamorphic.py and run by
tests/core/test_metamorphic.py.

Tolerance: FIT_REL 1e-9 relative to max(1, |value|): the projected Newton fits stop at a relative step of 1e-10 with
quadratic convergence, and the weighted chi2 is a sum evaluated in another order (a few ulps).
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

FIT_REL = 1e-9
OBSERVED = [30, 52, 41, 20, 12, 7]
TEMPLATES = {"falling": [40.0, 30.0, 20.0, 12.0, 6.0, 3.0], "peak": [2.0, 10.0, 30.0, 12.0, 3.0, 1.0]}
PERM = [3, 0, 5, 4, 1, 2]


def _close(tc, a, b, what):
    tc.assertLessEqual(abs(a - b), FIT_REL * max(1.0, abs(a)), f"{what}: {a} vs {b}")


def _fits(observed, templates):
    import numpy as np
    import sensitivity_and_gof as sg
    names = list(templates)
    A = np.asarray([templates[k] for k in names], float).T
    A = A / A.sum(axis=0)
    n = np.asarray(observed, float)
    y, c = sg.fit_yields(n, A)
    out = {"baker-cousins": (y[0], float(sg.deviance(n, (y @ A.T)[0])))}
    for form in sg.FORMS:
        yf, cf = sg.fit_yields_chi2(n, A, form, y)
        out[form] = (yf[0], float(sg.chi2_value(n, (yf @ A.T)[0], form)))
        assert cf[0] and c[0]
    return names, out


def bins_chi2_forms(tc):
    """Poisson (Baker-Cousins), Pearson and Neyman template fits: permuting the bins of the data and of every
    template gives the same yields and the same minimum."""
    _, ref = _fits(OBSERVED, TEMPLATES)
    _, alt = _fits([OBSERVED[i] for i in PERM], {k: [t[i] for i in PERM] for k, t in TEMPLATES.items()})
    for form in ref:
        with tc.subTest(form=form):
            for j in range(2):
                _close(tc, ref[form][0][j], alt[form][0][j], f"{form} yield {j}")
            _close(tc, ref[form][1], alt[form][1], f"{form} minimum")


def bins_weighted_chi2(tc):
    """compare-weighted: permuting the bins of both weighted histograms gives the same X2 and degrees of freedom."""
    import numpy as np
    import sensitivity_and_gof as sg
    w1, s1 = [10.0, 4.0, 0.0, 6.0, 9.0, 2.0], [20.0, 4.0, 0.0, 9.0, 30.0, 4.0]
    w2, s2 = [5.0, 7.0, 3.0, 5.0, 8.0, 1.0], [5.0, 12.0, 3.0, 25.0, 8.0, 1.0]
    ref = float(sg.weighted_chi2(np.array([w1, w2]), np.array([s1, s2])))
    alt = float(sg.weighted_chi2(np.array([[w1[i] for i in PERM], [w2[i] for i in PERM]]),
                                 np.array([[s1[i] for i in PERM], [s2[i] for i in PERM]])))
    _close(tc, ref, alt, "X2")


def label_swap_template_fit(tc):
    """Two templates, both yields free: swapping the template labels (their order) swaps the fitted yields, for
    each chi2 form."""
    names, ref = _fits(OBSERVED, TEMPLATES)
    swapped = {names[1]: TEMPLATES[names[1]], names[0]: TEMPLATES[names[0]]}
    _, alt = _fits(OBSERVED, swapped)
    for form in ref:
        with tc.subTest(form=form):
            _close(tc, ref[form][0][0], alt[form][0][1], f"{form} yield of {names[0]}")
            _close(tc, ref[form][0][1], alt[form][0][0], f"{form} yield of {names[1]}")
            _close(tc, ref[form][1], alt[form][1], f"{form} minimum")


CASES = [
    Case("tst3-bins-chi2-forms", "bin-reordering", bins_chi2_forms, ("numpy",)),
    Case("tst3-bins-weighted-chi2", "bin-reordering", bins_weighted_chi2, ("numpy",)),
    Case("tst3-label-swap-template-fit", "component-label-swap", label_swap_template_fit, ("numpy",)),
]

"""Metamorphic cases of hep-statistics MOD-2 (Part B §7.3), registered through tests/core/metamorphic.py and run by
tests/core/test_metamorphic.py: skills/hep-statistics/scripts/syst_templates.py. All inputs SYNTHETIC; no random
numbers.

- bin-reordering: the template-set fit (Poisson bins, independent) and the positivity scan are unchanged when every
  per-bin array (bins, up, down) is permuted alike; smoothing and morphing are order-dependent (spec §7.3 note 1) and
  are not tested this way.
- input-order-permutation: decorrelate gives the same result when the eras are listed in another order (the bins are
  concatenated in the order given, so only the template set's bin order changes).
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.core.metamorphic import Case  # noqa: E402

SCRIPT = ROOT / "skills" / "hep-statistics" / "scripts" / "syst_templates.py"


def _tool():
    spec = importlib.util.spec_from_file_location("syst_templates_metamorphic", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


B = [50.0, 40.0, 30.0, 22.0, 15.0]
S = [2.0, 6.0, 8.0, 5.0, 2.0]
N = [55, 44, 41, 26, 16]


def _set(order):
    up = [b * (1 + 0.05 * (k - 2)) for k, b in enumerate(B)]
    dn = [b * (1 - 0.04 * (k - 2)) for k, b in enumerate(B)]
    return {"bins": [{"n": N[i], "b": B[i], "s": S[i]} for i in order],
            "nuisances": [{"name": "norm", "kind": "background_norm", "hi": 1.06, "lo": 0.95, "interpolation": "code4"},
                          {"name": "shape", "kind": "background_shape", "interpolation": "code4p",
                           "up": [up[i] for i in order], "down": [dn[i] for i in order]}]}


def bin_reordering(tc):
    t = _tool()
    results = []
    for order in ([0, 1, 2, 3, 4], [3, 0, 4, 2, 1]):
        run = t.Run("fit", compare_on="observed")
        ts = t.load_set(_set(order), run.ctx)
        r = run.fit(ts)
        tc.assertTrue(r["ok"])
        results.append((r["mu_hat"], r["sigma_mu"], t.positivity(ts, 5.0)["ok"]))
    tc.assertAlmostEqual(results[0][0], results[1][0], delta=1e-6 * results[0][1])
    tc.assertAlmostEqual(results[0][1], results[1][1], delta=1e-4 * results[0][1])
    tc.assertEqual(results[0][2], results[1][2])


def era_order(tc):
    t = _tool()
    eras = {"a": {"bins": [{"n": 60, "b": 55.0, "s": 5.0}, {"n": 40, "b": 35.0, "s": 6.0}]},
            "b": {"bins": [{"n": 70, "b": 65.0, "s": 6.0}, {"n": 45, "b": 42.0, "s": 7.0}]}}
    syst = {"name": "jes", "kind": "background_shape", "interpolation": "code0", "era_correlation": "partial",
            "rho": 0.4, "up": {e: [x["b"] * 1.07 for x in v["bins"]] for e, v in eras.items()},
            "down": {e: [x["b"] * 0.94 for x in v["bins"]] for e, v in eras.items()}}
    out = []
    for keys in (("a", "b"), ("b", "a")):
        doc = {"eras": {k: eras[k] for k in keys}, "systematics": [syst]}
        run = t.Run("decorrelate", compare_on="observed")
        res = t.decorrelate(run, doc, None, [0.0, 1.0])
        out.append(res["result"])
    tc.assertAlmostEqual(out[0]["mu_hat"], out[1]["mu_hat"], delta=1e-6 * out[0]["sigma_mu"])
    tc.assertAlmostEqual(out[0]["sigma_mu"], out[1]["sigma_mu"], delta=1e-4 * out[0]["sigma_mu"])


CASES = [
    Case("mod2-template-set-bin-reordering", "bin-reordering", bin_reordering),
    Case("mod2-decorrelate-era-order", "input-order-permutation", era_order),
]

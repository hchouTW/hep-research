"""The MOD-5 injection-recovery study script (docs/dev/hep-statistics-plan/studies/MOD-5/injection_recovery2.py,
development record; source repository only): fast-tier test of A9.6 tier 1 (review r1 B1).

- run at small N writes every count key; two partial runs merged by addition equal the one-run result
  (determinism and partition independence of the toy_seed streams);
- verdict runs on the merged counts with every tolerance read from a machine-readable key, and a preregistration that
  lacks a key stops before any computation;
- the committed preregistration (when present) has every required key, its delta follows the section 7.1 formula, its
  toy count meets the section 7.1 and binomial-error minima for its m, and its seed bases plus offsets are disjoint
  from the superseded study's.
All inputs SYNTHETIC. Skipped when the development record is not shipped (thin upload) or NumPy/SciPy are missing.
"""
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "MOD-5"

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    HAVE_NP = True
except ImportError:
    HAVE_NP = False


def load():
    spec = importlib.util.spec_from_file_location("mod5_injection_recovery2", STUDY / "injection_recovery2.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def tiny_prereg(items=2):
    sp = {"lo": 100.0, "bin_width": 1.5, "bins": 40, "norm": 220.0, "z_scale": 300.0, "p1": 5, "p2": 3, "p3": 0.0,
          "signal": {"mass": 130.0, "width": 2.0}, "spurious_scan": {"start": 122.0, "stop": 138.0, "step": 4.0}}
    return {"study": "test", "items": items, "chunk_size": items, "chunks": 1, "seed": 11, "family_alpha": 0.05,
            "beta": 0.2, "coverage_level": 0.6827, "coverage_delta": 0.03, "binomial_error_max": 0.01,
            "power_tolerance_relative": 0.02, "max_failed_fraction": 0.02,
            "spurious_threshold": {"kind": "fraction-of-data-error", "value": 0.2}, "spectra": {"a": sp},
            "configurations": [{"name": "gp_a", "spectrum": "a", "method": "gp", "injected": 250},
                               {"name": "spline_a", "spectrum": "a", "method": "spline", "injected": 0}]}


@unittest.skipUnless((STUDY / "injection_recovery2.py").is_file() and HAVE_NP, "study record or NumPy/SciPy absent")
class RunAndVerdict(unittest.TestCase):
    def test_partial_runs_merge_to_the_full_run(self):
        st = load()
        pre = tiny_prereg()
        full = st.run(pre, 0, 2)
        a, b = st.run(pre, 0, 1), st.run(pre, 1, 2)
        self.assertEqual(set(full), set(a))
        self.assertEqual(set(a), set(b))
        for c in pre["configurations"]:
            for f in st.COUNT_FIELDS:
                self.assertIn(f"{c['name']}_{f}", full)
        for k, v in full.items():
            if k.endswith("_spurious_below"):
                self.assertEqual(a[k], v)                       # one per chunk
            else:
                self.assertAlmostEqual(a[k] + b[k], v, delta=1e-9 * (1 + abs(v)))
        self.assertEqual(st.run(pre, 0, 2), full)               # deterministic
        res = st.verdict(pre, full)
        self.assertIn(res["verdict"], ("pass", "fail", "inconclusive"))
        self.assertEqual((res["m_coverage"], res["m_recovery"]), (2, 1))
        row = [r for r in res["rows"] if r["configuration"] == "gp_a"][0]
        self.assertEqual(row["power_tolerance"], 0.02 * 250)
        self.assertEqual(res["verdict"], "inconclusive")       # 2 runs: binomial error and power fail

    def test_missing_key_stops(self):
        st = load()
        for key in ("power_tolerance_relative", "coverage_delta", "binomial_error_max"):
            pre = tiny_prereg()
            del pre[key]
            with self.assertRaises(SystemExit):
                st.verdict(pre, {})
            with self.assertRaises(SystemExit):
                st.run(pre, 0, 1)


@unittest.skipUnless((STUDY / "injection_recovery2.prereg.json").is_file() and HAVE_NP, "preregistration absent")
class CommittedPreregistration(unittest.TestCase):
    def test_keys_counts_and_seeds(self):
        st = load()
        pre = json.loads((STUDY / "injection_recovery2.prereg.json").read_text(encoding="utf-8"))
        st.check_prereg(pre)
        C, a = pre["coverage_level"], pre["family_alpha"]
        self.assertAlmostEqual(pre["coverage_delta"], min(0.03, 0.3 * (1 - C)), delta=1e-12)
        m = len(pre["configurations"])
        z = NormalDist().inv_cdf(1 - a / m)
        self.assertGreaterEqual(pre["items"], z * z * C * (1 - C) / pre["coverage_delta"] ** 2)
        self.assertLessEqual(math.sqrt(C * (1 - C) / pre["items"]), pre["binomial_error_max"])
        self.assertEqual(pre["m_coverage"], m)
        self.assertEqual(pre["m_recovery"], sum(1 for c in pre["configurations"] if c["injected"] > 0))
        old = json.loads((STUDY / "injection_recovery.prereg.json").read_text(encoding="utf-8"))
        new_bases = {pre["seed"] + c for c in range(m)}
        old_bases = {old["seed"] + c for c in range(len(old["configurations"]))}
        self.assertFalse(new_bases & old_bases)
        self.assertTrue(any(not c["seen_before_prereg"] for c in pre["configurations"]))
        for c in pre["configurations"]:
            sp = pre["spectra"][c["spectrum"]]
            masses = st.scan_masses(sp)
            self.assertIn(sp["signal"]["mass"], masses)
            lo, hi = sp["lo"], sp["lo"] + sp["bins"] * sp["bin_width"]
            self.assertGreaterEqual(min(masses) - lo, 2 * sp["signal"]["width"] - 1e-9)
            self.assertGreaterEqual(hi - max(masses), 2 * sp["signal"]["width"] - 1e-9)


if __name__ == "__main__":
    unittest.main()

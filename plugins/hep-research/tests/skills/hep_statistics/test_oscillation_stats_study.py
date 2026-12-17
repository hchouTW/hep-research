"""hep-statistics DOM-6: the study script docs/dev/hep-statistics-plan/studies/DOM-6/mo_gaussian.py at small N (A9.6
fast tier): runs on a copy of the preregistration with seed 999 (outside the study's streams), partition independence,
the verdict on synthetic counts, the required keys and the committed preregistration's derivations. These tests never
claim the acceptance criterion (the study does, as Slurm jobs)."""
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "DOM-6"
PREREG = json.loads((STUDY / "mo_gaussian.prereg.json").read_text(encoding="utf-8"))
_spec = importlib.util.spec_from_file_location("dom6_mo_gaussian", STUDY / "mo_gaussian.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def smoke_prereg():
    return dict(PREREG, seed=999)


def add(a, b):
    return {k: a[k] + b[k] for k in a}


@unittest.skipUnless(HAVE_NUMPY, "the study's three-flavour probabilities need NumPy")
class Runs(unittest.TestCase):
    def test_partition_independence_and_keys(self):
        p = smoke_prereg()
        whole = S.run(p, 0, 4)
        parts = add(S.run(p, 0, 2), S.run(p, 2, 4))
        self.assertEqual(set(whole), set(S.empty(p)))
        for k in whole:
            self.assertAlmostEqual(whole[k], parts[k], places=9)
        self.assertFalse([k for k in whole if any(w in k for w in ("seed", "mean", "median"))])
        n = sum(whole[f"{s['configuration']}/{s['ordering']}/n"] + whole[f"{s['configuration']}/{s['ordering']}/failed"]
                for s in p["streams"])
        self.assertEqual(n, 4 * len(p["streams"]))

    def test_streams_are_the_tools_toys(self):
        """Configuration A's normal stream at seed s is oscillation_stats.py mass-ordering's normal toy stream at
        --seed s (same generator, same toy_seed(seed, i))."""
        p = smoke_prereg()
        setup = S.Setup(p)
        st = setup.streams[0]
        self.assertEqual((st["configuration"], st["ordering"], st["seed"]), ("A", "normal", 999))
        import random
        from core.stats import toy_ensemble as te
        model = setup.models["A"]["normal"]
        gen = model.toy_generator("plug-in", model.init())
        toy = gen(random.Random(te.toy_seed(999, 0)), 0)
        res = te.run_model(te.EnsembleSpec(kind="plug-in", seed=999, n_toys=1), model, model.init(),
                           lambda t, i: list(t.main))
        self.assertEqual(res["rows"][0][2], list(toy.main))

    def test_thresholds_are_the_normal_quantiles(self):
        setup = S.Setup(smoke_prereg())
        for st in setup.streams:
            t0 = st["t0"]
            self.assertGreaterEqual(t0, 9.0)                       # the control's T0 >= 9 requirement
            for q, thr in zip(PREREG["levels"], st["thresholds"]):
                tail = S.tool().gaussian_tail(thr, t0, st["ordering"] == "normal",
                                              1.0 if st["ordering"] == "normal" else -1.0)
                self.assertAlmostEqual(tail, q, places=9)


class Verdicts(unittest.TestCase):
    def counts(self, frac, failed=0, control=None, n=5500):
        out = {}
        for s in PREREG["streams"]:
            key = f"{s['configuration']}/{s['ordering']}"
            out.update({f"{key}/n": n, f"{key}/failed": failed, f"{key}/sum_t": 0.0, f"{key}/sum_t2": float(n),
                        f"{key}/k_control": 0})
            for j, q in enumerate(PREREG["levels"]):
                out[f"{key}/k_{j}"] = int(round(frac(q) * (n + failed)))
        ck = PREREG["control"]["stream"]
        out[f"{ck}/k_control"] = int(round((PREREG["control"]["level"] if control is None else control) * (n + failed)))
        return out

    @unittest.skipUnless(HAVE_NUMPY, "the verdict recomputes T0 with three-flavour probabilities")
    def test_pass_fail_inconclusive(self):
        self.assertEqual(S.verdict(PREREG, self.counts(lambda q: q))["verdict"], "pass")
        self.assertEqual(S.verdict(PREREG, self.counts(lambda q: q * 1.5 if q < 0.5 else q))["verdict"], "fail")
        # the control accepted (toy tail equal to the chi2_1 tail): toothless, inconclusive
        thr = S.Setup(PREREG).control_threshold
        res = S.verdict(PREREG, self.counts(lambda q: q, control=S.chi2_1_tail(thr)))
        self.assertEqual(res["verdict"], "inconclusive")
        self.assertFalse(res["control"]["rejected"])
        res = S.verdict(PREREG, self.counts(lambda q: q, failed=200, n=5300))
        self.assertEqual(res["verdict"], "inconclusive")
        self.assertTrue(res["streams_over_failure_limit"])

    def test_tolerance_is_tau_q(self):
        """The preregistration's tau_basis is tau q (q the approximation's tail level): at q = 0.5 and a toy tail of
        0.578 with N = 1e8 (sigma negligible) the comparison disagrees, although it would agree under tau p."""
        self.assertEqual(S._agree(0.5, 57_800_000, 0, 100_000_000, 0.15, 2.865), "disagrees")
        self.assertEqual(S._agree(0.5, 57_400_000, 0, 100_000_000, 0.15, 2.865), "agrees")

    def test_required_keys(self):
        with self.assertRaises(SystemExit):
            S.check_prereg({k: v for k, v in PREREG.items() if k != "tau_rel"})
        with self.assertRaises(SystemExit):
            S.check_prereg(dict(PREREG, m=5))


class CommittedPreregistration(unittest.TestCase):
    def test_derivations(self):
        p = PREREG
        self.assertEqual(p["m"], len(p["streams"]) * len(p["levels"]))
        z = NormalDist().inv_cdf(1 - p["family_alpha"] / (2 * p["m"]))
        zb = NormalDist().inv_cdf(1 - p["beta"])
        q = min(p["levels"])
        need = ((z + zb) / p["tau_rel"]) ** 2 * (1 - q) / q
        self.assertGreaterEqual(p["items"], math.ceil(need))
        self.assertEqual(p["items"] % p["chunk_size"], 0)
        self.assertEqual(p["chunks"], p["items"] // p["chunk_size"])
        self.assertEqual(p["seed"], 202668601)
        self.assertEqual([s["offset"] for s in p["streams"]], [0, 1, 2, 3])
        # control power: |Delta_nc| >= tau p + (z + 3.1) sigma at the control level
        qc = p["control"]["level"]
        sigma = math.sqrt(qc * (1 - qc) / p["items"])
        self.assertGreaterEqual(qc - p["control"]["design_control_tail"], p["tau_rel"] * qc + (z + 3.1) * sigma)


if __name__ == "__main__":
    unittest.main()

"""Oracles for sci-fix ML-DOMAIN (one training-domain method) through interfaces that existed before it: the per-row
out_of_domain flag of assets/inference.py on a checkpoint written by assets/train_classifier.py, and
estimated_false_positive_rate of scripts/check_surrogate_domain.py. The function-level oracles of DomainModel, which the
correction added, stay in test_audit_domain_method.py.

Before the correction training stored a pinv-Mahalanobis threshold and a per-feature min/max box, and the surrogate check
ignored 'groups'. All data SYNTHETIC."""
import contextlib
import csv
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
ML = ROOT / "skills" / "hep-ml"
sys.path.insert(0, str(ML / "scripts"))
sys.path.insert(0, str(ML / "assets"))
import check_surrogate_domain as csd  # noqa: E402

TORCH = importlib.util.find_spec("torch") is not None


@unittest.skipUnless(TORCH, "PyTorch not installed")
class CheckpointDomainFlags(unittest.TestCase):
    def flags(self, train, queries, quantile):
        """out_of_domain of each query row: train_classifier.py on `train` (plus 60 of its rows again as validation, 60 as
        test; one epoch, labels at random), then inference.py on `queries`."""
        import inference
        import train_classifier

        n, names = len(train), [f"f{j}" for j in range(train.shape[1])]
        rows = np.r_[train, train[:120]]
        ids = [f"e{i}" for i in range(len(rows))]
        labels = np.random.default_rng(5).integers(0, 2, len(rows))
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name, values in (("train", rows), ("queries", queries)):
                with open(d / f"{name}.csv", "w", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(["id", *names, "label"])
                    w.writerows([ids[i] if name == "train" else f"q{i}", *map(repr, map(float, v)),
                                 int(labels[i]) if name == "train" else 0] for i, v in enumerate(values))
            (d / "split.json").write_text(json.dumps({"train": ids[:n], "val": ids[n:n + 60], "test": ids[n + 60:],
                                                      "groups": {i: i for i in ids}}))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = train_classifier.main([
                    "--device", "cpu", "--data", str(d / "train.csv"), "--split-manifest", str(d / "split.json"),
                    "--features", ",".join(names), "--epochs", "1", "--num-workers", "0", "--hidden-dim", "4",
                    "--ood-quantile", str(quantile), "--output-dir", str(d / "run")])
            self.assertEqual(code, 0, err.getvalue())
            out = io.StringIO()
            with mock.patch.object(sys, "argv", ["inference.py", str(d / "run" / "best.pt"), "--device", "cpu",
                                                 "--input", str(d / "queries.csv")]), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = inference.main()
            self.assertEqual(code, 0, err.getvalue())
        return np.array([int(r["out_of_domain"]) for r in json.loads(out.getvalue())["rows"]])

    def test_flags_are_the_points_off_the_exact_affine_hull(self):
        """Symbolic and exhaustive: the training rows are integer points that obey f2 = f0 + f1 and f4 = 2 f3 - f0.
        SymPy's exact null space of the rows (with a column of ones) gives every affine relation they obey; of all 243
        points of {-1, 0, 1}^5, all well inside every feature's range, exactly those that break a relation are out of
        domain. A pinv-Mahalanobis distance is blind to the null directions and flags none of them."""
        import sympy
        free = np.random.default_rng(21).integers(-5, 6, size=(600, 3))
        train = np.c_[free[:, 0], free[:, 1], free[:, 0] + free[:, 1], free[:, 2], 2 * free[:, 2] - free[:, 0]]
        relations = sympy.Matrix([[int(v) for v in row] + [1] for row in train[:60]]).nullspace()
        self.assertEqual(len(relations), 2)
        exact = np.array([[int(v) for v in r * sympy.ilcm(*[v.q for v in r])] for r in relations])
        self.assertFalse((np.c_[train, np.ones(600, int)] @ exact.T).any())  # all 600 rows obey them
        grid = np.array(np.meshgrid(*[(-1, 0, 1)] * 5)).reshape(5, -1).T
        off = (np.c_[grid, np.ones(len(grid), int)] @ exact.T).any(axis=1)
        self.assertGreater(min(off.sum(), (~off).sum()), 10)
        got = self.flags(train, grid, 0.999).astype(bool)
        self.assertEqual((int((off & ~got).sum()), int((got & ~off).sum())), (0, 0), "(missed, wrongly flagged)")

    def test_flag_rate_of_fresh_rows_is_the_split_conformal_rate(self):
        """Analytic: with thresholds at the r-th smallest of n held-out values, r = ceil((n + 1) l), l = 1 - (1 - q)/2, a
        fresh row exceeds each of the two statistics with probability a = 1 - r/(n + 1) (the rank formula enumerated in
        test_audit_domain_method.py), so the flag rate, averaged over training draws, lies in [a, 2 a]. 600 training rows
        in 32 dimensions, 120 held out, q = 0.9: a = 6/121. Bounds at 4 standard errors of 12 draws. The per-feature
        min/max box alone flags 1 - (1 - 2/601)^32 = 10% on top of the distance threshold."""
        rates = []
        for draw in range(12):
            rng = np.random.default_rng(300 + draw)
            rates.append(self.flags(rng.normal(size=(600, 32)), rng.normal(size=(500, 32)), 0.9).mean())
        n = 120
        a = 1.0 - math.ceil((n + 1) * 0.95) / (n + 1)
        mean, se = np.mean(rates), np.std(rates, ddof=1) / math.sqrt(len(rates))
        self.assertGreater(mean, a - 4 * se, (mean, a, se))
        self.assertLess(mean, 2 * a + 4 * se, (mean, a, se))


class GroupedFalsePositiveRate(unittest.TestCase):
    def test_reported_rate_is_compatible_with_the_rate_on_fresh_points(self):
        """Independent implementation: 300 design points with 10 replicas each, 'groups' naming the design point. The
        reported estimated_false_positive_rate, as k of the 60 held-out groups, has a Clopper-Pearson interval
        (scipy.stats.beta, 99.9%) that contains the flag rate of 1000 fresh design points, for three seeds. If replicas
        of a group sit on both sides of the split the reported rate is far too low."""
        from scipy.stats import beta
        for seed in range(3):
            rng = np.random.default_rng(60 + seed)
            train = np.repeat(rng.uniform(-1, 1, (300, 3)), 10, axis=0) + rng.normal(scale=1e-3, size=(3000, 3))
            report = csd.check({"features": ["a", "b", "c"], "training": train.tolist(),
                                "groups": np.repeat(np.arange(300), 10).tolist(),
                                "queries": rng.uniform(-1, 1, (1000, 3)).tolist()}, quantile=0.95)
            measured = np.mean([q["status"] != "inside" for q in report["queries"]])
            k = report["estimated_false_positive_rate"] * 60
            low = beta.ppf(0.0005, k, 61 - k) if k > 0 else 0.0
            high = beta.ppf(0.9995, k + 1, 60 - k)
            with self.subTest(seed=seed):
                self.assertTrue(low <= measured <= high, (low, measured, high))


if __name__ == "__main__":
    unittest.main()

"""compare_model_runs.py: a score direction given on the command line wins over "lower_is_better" in the runs file
(before the fix the file value silently overrode --lower-is-better)."""
import itertools
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "scripts" / "compare_model_runs.py"
sys.path.insert(0, str(SCRIPT.parent))
import compare_model_runs  # noqa: E402

RUNS = {"baseline": [0.50, 0.51, 0.49, 0.50, 0.52], "variant": [0.60, 0.61, 0.59, 0.62, 0.60]}


def run(payload, *flags):
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "runs.json"
        f.write_text(json.dumps(payload))
        res = subprocess.run([sys.executable, "-I", str(SCRIPT), str(f), "--json", "--resamples", "500", *flags],
                             capture_output=True, text=True, timeout=600)
    return res


class DirectionPrecedenceTests(unittest.TestCase):
    def test_command_line_overrides_file(self):
        out = json.loads(run({**RUNS, "lower_is_better": False}, "--lower-is-better").stdout)
        self.assertTrue(out["lower_is_better"])
        self.assertEqual(out["lower_is_better_source"], "command line")
        self.assertLess(out["mean_difference"], 0)
        out = json.loads(run({**RUNS, "lower_is_better": True}, "--no-lower-is-better").stdout)
        self.assertFalse(out["lower_is_better"])
        self.assertGreater(out["mean_difference"], 0)

    def test_file_value_used_when_no_flag(self):
        out = json.loads(run({**RUNS, "lower_is_better": True}).stdout)
        self.assertTrue(out["lower_is_better"])
        self.assertEqual(out["lower_is_better_source"], "runs file")

    def test_default_is_higher_is_better(self):
        out = json.loads(run(RUNS).stdout)
        self.assertFalse(out["lower_is_better"])
        self.assertTrue(out["lower_is_better_source"].startswith("default"))

    def test_non_boolean_file_value_is_rejected(self):
        res = run({**RUNS, "lower_is_better": "yes"})
        self.assertEqual(res.returncode, 2)
        out = json.loads(res.stdout)         # F-04: a refused input is a JSON status on stdout
        self.assertEqual(out["status"], "rejected")
        self.assertIn("true or false", out["error"])


class BestOfNTests(unittest.TestCase):
    """sci-fix BEST-OF-N-LOWER-IS-BETTER: with lower_is_better the best scores are the smallest; the largest were compared before."""

    def difference(self, baseline, variant, lower):
        return compare_model_runs.compare(list(baseline), list(variant), lower_is_better=lower, resamples=2)["best_of_n_difference"]

    def test_every_pair_of_short_score_lists(self):
        """Exhaustive: lists of 2 and 3 scores from 0 to 3. The best score is the one that no other score of its list beats."""
        lists = [scores for n in (2, 3) for scores in itertools.product(range(4), repeat=n)]
        for lower in (True, False):
            def beats(a, b):
                return a < b if lower else a > b
            best = {scores: next(a for a in scores if not any(beats(b, a) for b in scores)) for scores in lists}
            wrong = [(b, v) for b in lists for v in lists
                     if self.difference(b, v, lower) != (best[b] - best[v] if lower else best[v] - best[b])]
            self.assertEqual(wrong, [], f"lower_is_better={lower}")
            # negative control: the rule before the fix, the largest score in both directions
            earlier = sum((max(b) - max(v) if lower else max(v) - max(b)) != (best[b] - best[v] if lower else best[v] - best[b]) for b in lists for v in lists)
            self.assertEqual(earlier > 0, lower)

    def test_against_numpy(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("NumPy not installed")
        rng = np.random.default_rng(14)
        for _ in range(200):
            baseline, variant = rng.normal(size=rng.integers(2, 9)), rng.normal(size=rng.integers(2, 9))
            self.assertAlmostEqual(self.difference(baseline.tolist(), variant.tolist(), True), np.min(baseline) - np.min(variant), delta=1e-12)
            self.assertAlmostEqual(self.difference(baseline.tolist(), variant.tolist(), False), np.max(variant) - np.max(baseline), delta=1e-12)

    def test_a_score_and_its_negative_give_the_same_answer(self):
        for seed in range(20):
            draw = random.Random(seed)
            baseline, variant = ([draw.gauss(0, 1) for _ in range(5)] for _ in range(2))
            self.assertAlmostEqual(self.difference(baseline, variant, True), self.difference([-b for b in baseline], [-v for v in variant], False), delta=1e-12)

    def test_the_advice_of_the_script(self):
        """The best scores are equal, so a comparison of them would overstate nothing."""
        scores = ["--baseline", "1.0", "1.1", "5.0", "--variant", "1.0", "1.05", "1.2", "--resamples", "500"]
        shown = {flag: subprocess.run([sys.executable, "-I", str(SCRIPT), *scores, *flag.split()], capture_output=True, text=True, timeout=600).stdout
                 for flag in ("--lower-is-better", "--no-lower-is-better", "--lower-is-better --json")}
        self.assertEqual(json.loads(shown["--lower-is-better --json"])["best_of_n_difference"], 0)
        self.assertNotIn("best-of-N", shown["--lower-is-better"])
        self.assertIn("best-of-N", shown["--no-lower-is-better"])  # there the best scores are 5.0 and 1.2


if __name__ == "__main__":
    unittest.main()

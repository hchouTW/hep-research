"""hep-statistics FUP5-DOM8: `allowed_branches_outer` of resonance_search.py interference-interval, the next rejected
grid value beyond each branch (before: half a step out, where the true end can lie beyond it).

- oracles: the exact Feldman-Cousins p-value of a one-bin Poisson model (scipy.stats.poisson, summed over the
  counts); the tool's own decision at single values between the grid values (case J); a refined grid, whose   shared
  values have the same toys, on random models;
- behavior of the rule on synthetic rows: unresolved values, g_range, excluded intervals, neighbouring branches, a
  branch of one value, mirrored input.
A separate accepted region between two rejected grid values is not covered by the outer ends."""
import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import resonance_search as rs  # noqa: E402

S_K = [20.0 * math.exp(-0.5 * ((k - 4.5) / 1.5) ** 2) for k in range(10)]
CASE_J45 = {"background": [100.0] * 10, "observed": [102, 111, 126, 127, 86, 29, 18, 51, 83, 97], "signal": S_K,
            "interference": [-5.0 * s * (1.0 + 0.6 * (k - 4.5) / 4.5) for k, s in enumerate(S_K)],
            "g_range": [-2.0, 5.0]}


def interval(doc, how, toys, points, seed, ensemble="conditional-fixed-aux", level=0.95):
    with tempfile.TemporaryDirectory() as work:
        p = Path(work) / "in.json"
        p.write_text(json.dumps(doc))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rs.main(["interference-interval", "--input", str(p), "--construction", how, "--toys", str(toys),
                            "--seed", str(seed), "--points", str(points), "--ensemble", ensemble, "--cl", str(level)])
    return code, json.loads(buf.getvalue())


def rows(text, g=None):
    """Rows at g = 0, 1, 2, ... from a string of A (accepted), R (rejected) and ? (unresolved)."""
    return [{"g": float(k if g is None else g[k]), "accepted": {"A": True, "R": False, "?": None}[x]}
            for k, x in enumerate(text)]


def outer(text, excluded=(), lo=0.0, hi=None, g=None):
    r = rows(text, g)
    return rs._outer(rs._branches(r, list(excluded)), r, list(excluded), lo, r[-1]["g"] if hi is None else hi)


class OuterEnds(unittest.TestCase):
    def test_exact_poisson_ends(self):
        """One bin, nu = 100 + 100 g (S negligible), 100 observed. The exact FC set comes from SciPy; the grid puts both
        ends in the outer half of a step, where the old outer values excluded them."""
        from scipy.optimize import brentq
        from scipy.stats import poisson
        n = np.arange(0, 400)

        def p_value(g):
            nu = 100.0 * (1.0 + g)
            t = 2.0 * (poisson.logpmf(n, np.maximum(n, 1e-300)) - poisson.logpmf(n, nu))
            return float(poisson.pmf(n[t >= t[100] - 1e-9], nu).sum())
        inside = [min(x for x in np.linspace(-0.3, 0.0, 601) if p_value(x) >= 0.05),
                  max(x for x in np.linspace(0.0, 0.3, 601) if p_value(x) >= 0.05)]
        self.assertTrue(all(0.18 < abs(x) < 0.23 for x in inside), inside)
        self.assertAlmostEqual(brentq(lambda g: poisson.logpmf(100, 100.0 * (1.0 + g)) - poisson.logpmf(100, 100.0)
                                      + 1.9208, 0.05, 0.5), inside[1], delta=0.02)        # the asymptotic end
        step = max(abs(x) for x in inside) / 1.75
        doc = {"background": [100.0], "observed": [100], "signal": [1e-6], "interference": [100.0],
               "g_range": [-3.0 * step, 3.0 * step]}
        code, out = interval(doc, "fc", 400, 7, 11)
        self.assertEqual(code, 0, out)
        (a, c), = out["allowed_branches"]
        (a2, c2), = out["allowed_branches_outer"]
        self.assertTrue(a2 <= inside[0] < a and c < inside[1] <= c2, (a2, a, inside, c, c2))

    def test_ends_printed_by_feldman_and_cousins(self):
        """Oracle (published): the intervals for the mean of a Poisson count without background printed by Feldman and
        Cousins (arXiv:physics/9711021v2, Table IV, 90 % C.L., p. 37, and Table VI, 95 % C.L., p. 38, column b = 0).
        One bin, nu = n0 (1 + g) >= 0 (S negligible), n0 observed, so the printed mean mu is g = mu / n0 - 1. The step
        of the grid is chosen from the printed ends only, so that each lies in the outer half of a step (where the old
        outer value left it out) with the next values clear of the level. Both ends must lie inside the outer range and
        beyond the accepted values; negative control: they lie outside the range of half a step."""
        for n0, level, low, high, step, count in ((10, 0.90, 5.50, 16.50, 4.5, 4), (5, 0.95, 1.84, 11.26, 7.0, 3)):
            doc = {"background": [float(n0)], "observed": [n0], "signal": [1e-6], "interference": [float(n0)],
                   "g_range": [-1.0, count * step / n0 - 1.0]}
            code, out = interval(doc, "fc", 200, count + 1, 17, level=level)
            with self.subTest(n0=n0, level=level):
                self.assertEqual(code, 0, out)
                (a, c), = out["allowed_branches"]
                (a2, c2), = out["allowed_branches_outer"]
                ends = (low / n0 - 1.0, high / n0 - 1.0)
                grid = [r["g"] for r in out["rows"]]            # the tool adds g = 0 to the equal steps
                below, above = max(g for g in grid if g < a), min(g for g in grid if g > c)
                self.assertTrue(ends[0] < 0.5 * (below + a) and 0.5 * (c + above) < ends[1], (a, c, ends))
                self.assertTrue(a2 <= ends[0] and ends[1] <= c2, (a2, c2, ends))

    def test_case_j_beyond_the_excluded_interval(self):
        """Data at g = 4.5, on the values of the default grid from -0.075: 4.60 is accepted and 4.62 is
        not; the outer end was 4.5625. The full default run gives the same (VALIDATION HEPSTATS-FUP5-DOM8-OUTER)."""
        doc = dict(CASE_J45, g_range=[5.0 - 29 * 0.175, 5.0])
        code, out = interval(doc, "fc", 300, 30, 3)
        self.assertEqual(code, 0, out)
        spec = rs.load_interference(doc, False)
        prob = rs._bind(spec, spec["points"][0], "conditional-fixed-aux")[2]
        found = rs._intervals().neyman_grid(prob, "feldman-cousins", 0.95, [4.60, 4.62], 300, 3,
                                            "conditional-fixed-aux", plug=None)["rows"]
        self.assertEqual([r["accepted"] for r in found], [True, False])
        self.assertAlmostEqual(out["allowed_branches"][-1][1], 4.475, places=9)
        self.assertAlmostEqual(out["allowed_branches_outer"][-1][1], 4.65, places=9)

    def test_refined_grid_ends_lie_inside(self):
        """The toys of a grid value do not depend on the other values, so a grid with every step cut in three repeats
        the shared decisions. Every refined branch that holds a coarse accepted value ends inside its outer range."""
        rng = np.random.default_rng(20)
        outside_half = compared = 0
        for j in range(12):
            nb = int(rng.integers(1, 5))
            b = rng.uniform(5.0, 80.0, nb)
            s, i = b * rng.uniform(0.0, 0.3, nb), b * rng.normal(0.0, 0.6, nb)
            g = float(rng.uniform(-0.5, 0.8))
            doc = {"background": b.tolist(), "signal": s.tolist(), "interference": i.tolist(), "g_range": [-2.0, 2.0],
                   "observed": [int(v) for v in rng.poisson(np.maximum(b + g * g * s + g * i, 0.0))]}
            how = ("fc", "cls")[j % 2]
            coarse, fine = (interval(doc, how, 25, m, 100 + j)[1] for m in (9, 25))
            if "rows" not in coarse or "rows" not in fine:
                continue
            same = {r["g"]: r["accepted"] for r in fine["rows"]}
            self.assertTrue(all(same[r["g"]] == r["accepted"] for r in coarse["rows"]))
            for (a, c), (x0, x1) in zip(coarse["allowed_branches"], coarse["allowed_branches_outer"]):
                for u, v in fine["allowed_branches"]:
                    if u <= c and v >= a:
                        self.assertTrue(x0 <= u and v <= x1, (doc, how, (u, v), (x0, x1)))
                        compared += 1
                        outside_half += u < a - 0.25 or v > c + 0.25
        self.assertGreater(compared, 10)
        self.assertGreater(outside_half, 0)                 # half a step was too narrow in some of them

    def test_next_rejected_value(self):
        self.assertEqual(outer("RRAARR"), [[1.0, 4.0]])
        self.assertEqual(outer("RRARR"), [[1.0, 3.0]])                              # a branch of one value
        self.assertEqual(outer("RARAR"), [[0.0, 2.0], [2.0, 4.0]])                  # neighbours share the value
        self.assertEqual(outer("RRR"), [])
        self.assertEqual(outer("RAR", g=[0.0, 0.5, 4.0]), [[0.0, 4.0]])             # unequal steps

    def test_unresolved_values_are_passed_over(self):
        self.assertEqual(outer("R?A?R"), [[0.0, 4.0]])
        self.assertEqual(outer("??A??", lo=-1.0, hi=5.0), [[-1.0, 5.0]])            # no rejected value: g_range
        self.assertEqual(outer("RA?AR"), [[0.0, 4.0], [0.0, 4.0]])                  # both reach across the gap
        self.assertEqual(outer("RA??R", [[2.2, 2.8]]), [[0.0, 2.2]])                # the excluded interval comes first

    def test_g_range_and_excluded_intervals(self):
        self.assertEqual(outer("AAR"), [[0.0, 2.0]])
        self.assertEqual(outer("RAA"), [[0.0, 2.0]])
        self.assertEqual(outer("AAA"), [[0.0, 2.0]])
        cut = [[1.2, 3.4]]                                                          # values 2 and 3 are not tested
        self.assertEqual(outer("RAAR", cut, g=[0.0, 1.0, 4.0, 5.0]), [[0.0, 1.2], [3.4, 5.0]])
        self.assertEqual(outer("RARAR", cut, g=[0.0, 1.0, 3.5, 4.0, 5.0]), [[0.0, 1.2], [3.5, 5.0]])
        self.assertEqual(outer("AR", [[0.0, 0.5]], g=[0.6, 1.0]), [[0.5, 1.0]])     # g_range begins excluded

    def test_mirrored_input(self):
        """The partner branch of the exact symmetry g -> -g - r gets the mirrored outer ends."""
        for text in ("RAARRAAR", "?AR??RA?", "AARRRRAA"):
            got = outer(text)
            self.assertEqual(sorted([7.0 - v, 7.0 - u] for u, v in got), got, text)
        doc = {"background": [50.0, 80.0], "observed": [50, 80], "signal": [10.0, 20.0], "interference": [-30.0, -60.0],
               "g_range": [-1.0, 4.0]}
        code, out = interval(doc, "fc", 60, 21, 4)
        self.assertIn(code, (0, 3), out)
        found = out["allowed_branches_outer"]
        self.assertEqual(len(found), 2, out["allowed_branches"])
        for (u, v), (x, y) in zip(found, [[3.0 - q, 3.0 - p] for p, q in reversed(found)]):
            self.assertAlmostEqual(u, x, delta=0.2500001)                           # apart from the toys of the partner
            self.assertAlmostEqual(v, y, delta=0.2500001)


if __name__ == "__main__":
    unittest.main()

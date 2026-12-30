"""The search for other minima itself (core/stats/minima.py): its starts, its rounds and its descents, on functions whose minima are known
in closed form."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))

from core.stats import minima  # noqa: E402


def residuals(function, slopes):
    """x -> (|r|^2 / 2, rows, residuals), the form of ModelSpec.expansion."""
    def expand(x):
        r = function(x)
        return 0.5 * math.fsum(v * v for v in r), slopes(x), r
    return expand


def count(expand):
    calls = []

    def counted(x):
        calls.append(list(x))
        return expand(x)
    return counted, calls


class Starts(unittest.TestCase):
    SPREAD = {1: (0.5, 2.0), 2: (0.0, 1.0)}

    def test_the_documented_starts_are_all_there(self):
        """0.75, 1.5 and 3 widths to both sides, from the point and from the centres, and pairs by 1.5 widths."""
        x = [7.0, 0.6, 0.1]
        got = [tuple(z) for z in minima.displaced(x, self.SPREAD)]
        up, down = {1: 0.5 + 3.0, 2: 1.5}, {1: 0.5 - 3.0, 2: -1.5}
        wanted = set()
        for size in (1.0, 2.0):             # 1.5 and 3 widths
            for side in (1.0, -1.0):
                one, two = 0.5 + side * size * 3.0, side * size * 1.5
                wanted |= {(7.0, one, 0.1), (7.0, 0.6, two), (7.0, one, 0.0), (7.0, 0.5, two)}
        wanted |= {(7.0, a[1], b[2]) for a in (up, down) for b in (up, down)}
        self.assertEqual(set(got), wanted)
        self.assertEqual(len(got), 20)
        self.assertEqual({tuple(z) for z in minima.beside(x, self.SPREAD)},
                         {(7.0, 2.1, 0.1), (7.0, 0.6 - 1.5, 0.1), (7.0, 0.6, 0.85), (7.0, 0.6, 0.1 - 0.75)})

    def test_a_poor_fit_is_searched_as_far_as_a_pull_can_go(self):
        """-ln L of 200 allows a lower minimum with a pull of 20 widths, and none beyond."""
        sizes = {abs(z[0]) for z in minima.displaced([0.0], {0: (0.0, 1.0)}, 20.0)}
        self.assertEqual(sizes, {1.5, 3.0, 6.0, 12.0, 24.0})
        self.assertEqual({abs(z[0]) for z in minima.displaced([0.0], {0: (0.0, 1.0)}, 2.0)}, {1.5, 3.0})
        self.assertLessEqual(len(minima.displaced([0.0], {0: (0.0, 1.0)}, math.inf)), 2 * (1 + 2 * minima.MAX_LADDER + 1))


class Descents(unittest.TestCase):
    def test_the_step_of_a_line_is_exact_and_the_bounds_hold(self):
        """r = (x - 3, y - x): the minimum is (3, 3); with x at most 1 it is (1, 1), with y at least 5 the point (4, 5)."""
        expand = residuals(lambda x: [x[0] - 3.0, x[1] - x[0]], lambda x: [[1.0, 0.0], [-1.0, 1.0]])
        for lower, upper, wanted in (([None, None], [None, None], (3.0, 3.0)), ([None, None], [1.0, None], (1.0, 1.0)),
                                     ([None, 5.0], [None, None], (4.0, 5.0))):
            for start in ([0.0, 6.0], [1.0, 5.0], [-20.0, 30.0]):
                _, x, _, ok = minima.descend(minima.Analytic(expand, [0, 1]), start, [0, 1], lower, upper)
                self.assertTrue(ok)
                for i in (0, 1):
                    self.assertAlmostEqual(x[i], wanted[i], delta=1e-3, msg=f"{lower} {upper} {start}")

    def test_a_parameter_leaves_its_bound_when_the_others_have_moved(self):
        """At the start the slope holds y at its bound 0; at the minimum (2, 1) it is free. One descent finds it in two steps."""
        expand, calls = count(residuals(lambda x: [x[1] - x[0] + 1.0, 0.1 * (x[0] - 2.0)], lambda x: [[-1.0, 1.0], [0.1, 0.0]]))
        _, x, _, ok = minima.descend(minima.Analytic(expand, [0, 1]), [-1.0, 0.0], [0, 1], [None, 0.0], [None, None])
        self.assertTrue(ok)
        self.assertAlmostEqual(x[0], 2.0, places=4)
        self.assertAlmostEqual(x[1], 1.0, places=4)
        self.assertLessEqual(len(calls), 6)

    def test_a_curved_valley_is_followed_within_the_steps_of_a_look(self):
        """Rosenbrock's valley, y = x^2 with a floor falling towards x = 1. Straight steps alone need more than the steps of a look."""
        expand = residuals(lambda x: [10.0 * (x[1] - x[0] ** 2), 1.0 - x[0]], lambda x: [[-20.0 * x[0], 10.0], [-1.0, 0.0]])
        end = minima.descend(minima.Analytic(expand, [0, 1]), [-3.0, 9.0], [0, 1], [None] * 2, [None] * 2, (), minima.MAX_LOOKS)
        self.assertTrue(end[3])
        self.assertAlmostEqual(end[1][0], 1.0, places=3)

    def test_differences_give_the_gradient_and_learn_the_curvature(self):
        """f = 2 x^2 + 2 x y + 5 y^2 + x: the gradient is exact when the first matrix is, and a wrong one is corrected on the way."""
        def f(x):
            return 2.0 * x[0] ** 2 + 2.0 * x[0] * x[1] + 5.0 * x[1] ** 2 + x[0]
        exact = minima.Differences(f, [[4.0, 2.0], [2.0, 10.0]], [0, 1])
        _, rows, res = exact([1.0, -2.0])
        slope = [math.fsum(r[a] * q for r, q in zip(rows, res)) for a in (0, 1)]
        self.assertAlmostEqual(slope[0], 1.0, places=9)
        self.assertAlmostEqual(slope[1], -18.0, places=9)
        wrong = minima.Differences(f, [[400.0, 0.0], [0.0, 0.5]], [0, 1])
        end = minima.descend(wrong, [30.0, -20.0], [0, 1], [None] * 2, [None] * 2, (), 15)
        self.assertAlmostEqual(end[0], -5.0 / 36.0, places=5)

    def test_the_start_carried_to_other_held_values_is_the_minimum_there(self):
        """r = (x - z, x + y - 1, y): at z the minimum over x and y is ((2 z + 1) / 3, (1 - z) / 3), from the normal equations."""
        expand = residuals(lambda x: [x[0] - x[2], x[0] + x[1] - 1.0, x[1]], lambda x: [[1.0, 0.0, -1.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0]])
        x = minima.carried(minima.Analytic(expand, [0, 1]), [1.0 / 3.0, 1.0 / 3.0, 0.0], {2: 3.0}, [None] * 3, [None] * 3)
        # 2 x + y = z + 1 and x + 2 y = 1
        self.assertAlmostEqual(x[0], (2.0 * 4.0 - 1.0) / 3.0, places=9)
        self.assertAlmostEqual(x[1], (2.0 - 4.0) / 3.0, places=9)
        self.assertEqual(x[2], 3.0)

    def test_an_end_that_is_known_is_not_found_twice(self):
        expand = residuals(lambda x: [x[0] ** 2 - 4.0], lambda x: [[2.0 * x[0]]])
        ends = minima.search(minima.Analytic(expand, [0]), [[1.0], [3.0], [2.5], [-1.0], [-5.0]], [0], [None], [None])
        self.assertEqual(sorted(round(e[1][0], 3) for e in ends), [-2.0, 2.0])

    def test_ends_come_lowest_first_and_a_near_minimum_counts(self):
        """r = (x^2 - 0.09, 0.05 (x - 1)): two minima 0.6 apart (2 of the curvature's standard deviations or less), the right one lower."""
        def slopes(x):
            return [[20.0 * x[0]], [0.05]]
        expand = residuals(lambda x: [10.0 * (x[0] ** 2 - 0.09), 0.05 * (x[0] - 1.0)], slopes)
        ends = minima.search(minima.Analytic(expand, [0]), [[-0.4], [0.4]], [0], [None], [None])
        self.assertEqual([round(e[1][0], 1) for e in ends], [0.3, -0.3])


class Rounds(unittest.TestCase):
    @staticmethod
    def wells(spacing):
        """Wells at every multiple of spacing, each deeper than the one before it, down to the one at 8 widths."""
        def f(x):
            return 0.5 * (x[0] - 8.0) ** 2 / 4.0 + 3.0 * (1.0 - math.cos(2.0 * math.pi * x[0] / spacing))
        return f

    def test_the_search_goes_on_around_a_lower_minimum(self):
        """From the well near 0 a start reaches 3 widths; the wells below that one are found from there."""
        f = self.wells(1.0)
        expand = minima.Differences(f, [[118.0]], [0])
        first = minima.search(expand, [[0.0]], [0], [None], [None])
        self.assertLess(abs(first[0][1][0]), 0.2)
        ends = minima.explore(expand, first, {0: (0.0, 1.0)}, [0], [None], [None])
        self.assertGreater(ends[0][1][0], 3.5)
        self.assertEqual([e[0] for e in ends], sorted(e[0] for e in ends))
        far = minima.explore(expand, first, {0: (0.0, 1.0)}, [0], [None], [None], lambda v: math.sqrt(2.0 * v))
        self.assertAlmostEqual(far[0][1][0], 8.0, delta=0.6)


class OutOfRange(unittest.TestCase):
    def test_a_slope_near_the_largest_double_is_outside_the_domain(self):
        """The whitened slope overflows to inf and -inf, whose sum raised ValueError."""
        curvature = [[1e-20 if a == b else 5e-21 for b in range(3)] for a in range(3)]
        expand = minima.Differences(lambda x: 1e300 * math.fsum(x), curvature, [0, 1, 2])
        self.assertEqual(expand([1.0, 1.0, 1.0]), (math.inf, None, None))

    def test_products_that_overflow_with_finite_terms(self):
        """Steep and level parameters together: each whitened slope is finite, its product with the matrix is not."""
        curvature = [[1.0, 1e10, -1e10], [1e10, 4e20, 0.0], [-1e10, 0.0, 4e20]]
        slopes = (1e299, 1e308, 1e308)
        expand = minima.Differences(lambda x: math.fsum(s * v for s, v in zip(slopes, x)), curvature, [0, 1, 2])
        expand.h = curvature
        with mock.patch.object(expand, "_local", lambda x, fx: curvature):
            self.assertEqual(expand([0.1, 0.1, 0.1])[1:], (None, None))


if __name__ == "__main__":
    unittest.main()

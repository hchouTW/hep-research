"""The filter that keeps test_g4sim_digi_fuzz away from scipy's slow binomial quantiles (within_quantile_cap). Seeds 1599867225
and 3591816208 drew a bin of 1e18 MeV with a relative yield width of about 0.2: the largest possible yield lies above the
slow range, the typical one inside it. The job was kept and the test ran into its time limit."""
import random
import unittest

from tests.adapters import test_g4sim_digi_fuzz as F


def job(ly, small, width):
    case = F.base_case(random.Random(1), "off")
    case.job["stage"].update(light_yield_per_MeV=ly, resolution_scale=1.0, yield_relative_width=width)
    row = list(case.rows[0])
    row[3], row[4], row[5] = 25.6, small, 2
    case.rows = [tuple(row)]
    return case


class QuantileCap(unittest.TestCase):
    def test_a_yield_width_that_reaches_into_the_slow_range(self):
        self.assertFalse(F.within_quantile_cap(job(5.643714278249432, 1e18, 0.22644226693706726)))
        self.assertFalse(F.within_quantile_cap(job(6.74229340101815, 1e18, 0.185485607944123)))

    def test_no_width_as_before(self):
        for small, kept in ((1e3, True), (1e14, True), (1e18, False), (1e19, True)):
            with self.subTest(small=small):
                self.assertEqual(F.within_quantile_cap(job(5.6, small, 0.0)), kept)

    def test_a_width_of_zero_or_less_counts_as_no_width(self):
        for width in (-1, -10 ** 400, float("-inf")):  # response.yield_factor returns 1.0 for it
            with self.subTest(width=str(width)[:8]):
                self.assertFalse(F.within_quantile_cap(job(1e17, 5.0, width)))

    def test_jobs_far_above_the_range_are_kept_with_a_width(self):
        for small, width in ((1e300, 0.1), (1e100, 0.06), (1e25, 0.2)):
            with self.subTest(small=small, width=width):
                self.assertTrue(F.within_quantile_cap(job(5.6, small, width)))

    def test_far_above_the_range_for_every_yield(self):
        self.assertTrue(F.within_quantile_cap(job(5.6, 1e25, 0.01)))


if __name__ == "__main__":
    unittest.main()

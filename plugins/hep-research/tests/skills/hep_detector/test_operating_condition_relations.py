"""Relations O1 to O10 of operating-conditions-and-environmental-corrections.md against direct integration, simulation and the printed examples."""
import math
import unittest
from pathlib import Path

import numpy as np
from scipy import integrate, optimize

PAGE = Path(__file__).resolve().parents[3] / "skills" / "hep-detector" / "references" / "operating-conditions-and-environmental-corrections.md"


class Relations(unittest.TestCase):
    def printed(self, *texts):
        page = " ".join(PAGE.read_text(encoding="utf-8").split())
        for text in texts:
            self.assertIn(text, page)

    def test_response_to_a_cycle(self):
        """O2, O3: integrate the convolution; compare with the solution of tau y' = X - y"""
        for w, tau in ((2 * math.pi / 24, 3.0), (1.0, 0.5)):
            for t in (100.0, 107.3):
                folded = integrate.quad(lambda s: math.sin(w * (t - s)) * math.exp(-s / tau) / tau, 0, 40 * tau, limit=500)[0]
                late = math.atan(w * tau) / w
                self.assertAlmostEqual(folded, math.sin(w * (t - late)) / math.sqrt(1 + (w * tau) ** 2), places=8)
            time = np.arange(20000) * (2 * math.pi / w) / 1000
            response = np.sin(w * (time - late)) / math.sqrt(1 + (w * tau) ** 2)
            self.assertAlmostEqual(np.polyfit(np.sin(w * time), response, 1)[0], 1 / (1 + (w * tau) ** 2), places=6)
        w, tau = 2 * math.pi / 24, 3.0
        self.assertEqual((round(w * tau, 2), round(math.atan(w * tau) / w, 1), round(1 / (1 + (w * tau) ** 2), 2)), (0.79, 2.5, 0.62))
        self.printed("late by `arctan(w tau)/w`", "gives `b/(1 + w^2 tau^2)`", "the response is late by 2.5 h", "finds 62 % of the coefficient")

    def test_ramp(self):
        """O4"""
        b, r, lag, t = 1.5, 0.2, 3.0, 70.0
        folded = integrate.quad(lambda s: r * (t - s) * math.exp(-s / lag) / lag, 0, 40 * lag)[0]
        self.assertAlmostEqual(b * folded - b * r * t, -b * r * lag, places=8)
        self.assertAlmostEqual(b * r * (t - lag) - b * r * t, -b * r * lag, places=12)
        self.printed("changes `y` by the constant `-b r d`")

    def test_drift_left_out(self):
        """O5"""
        rng = np.random.default_rng(1)
        t = np.sort(rng.uniform(0, 10, 200))
        x = 0.3 * t + rng.normal(0, 1, 200)
        slope = np.polyfit(x, 2 * x + 0.7 * t, 1)[0]
        self.assertAlmostEqual(slope - 2, 0.7 * np.cov(x, t)[0, 1] / np.var(x, ddof=1), places=10)
        self.printed("bias of `b` is `c cov(X, t)/var(X)`")

    def test_noise_in_the_readings(self):
        """O6"""
        rng = np.random.default_rng(2)
        x = rng.normal(0, 2, 400000)
        self.assertAlmostEqual(np.polyfit(x + rng.normal(0, 1, x.size), 3 * x, 1)[0], 3 * 4 / (4 + 1), delta=0.015)
        self.printed("`var(X)/(var(X) + s^2)`")

    def test_correlated_residuals(self):
        """O7: exact variance of the slope, from the covariance r^|i-j|, for a slowly varying variable"""
        n, r = 2000, 0.6
        x = np.sin(2 * math.pi * np.arange(n) / n)
        weights = (x - x.mean()) / ((x - x.mean()) ** 2).sum()
        exact = weights @ (r ** np.abs(np.subtract.outer(np.arange(n), np.arange(n)))) @ weights
        self.assertAlmostEqual(exact / (weights @ weights), (1 + r) / (1 - r), delta=0.02)
        self.printed("the variance of `b` is larger by `(1 + r)/(1 - r)`")

    def test_interval_of_the_alignment(self):
        """O8: simulate tracks at random times; the best interval by numerical minimization"""
        rate, width, speed = 10.0, 50.0, 0.05

        def variance(length):
            return width ** 2 / (rate * length) + speed ** 2 * length ** 2 / 12
        best = optimize.minimize_scalar(variance, bounds=(1, 1000), method="bounded", options={"xatol": 1e-9}).x
        self.assertAlmostEqual(best, (6 * width ** 2 / (rate * speed ** 2)) ** (1 / 3), places=3)
        self.assertEqual((round(best), round(math.sqrt(variance(best)), 1), round(math.sqrt(variance(20)), 1)), (84, 2.1, 3.5))
        rng = np.random.default_rng(3)
        length, tracks, runs = 84.0, 840, 4000
        at = rng.uniform(0, length, (runs, tracks))
        shift = (speed * at + rng.normal(0, width, (runs, tracks))).mean(1)
        error = speed * rng.uniform(0, length, (runs, 50)) - shift[:, None]
        self.assertAlmostEqual(math.sqrt((error ** 2).mean()), math.sqrt(variance(length)), delta=0.06)
        self.printed("intervals of 84 minutes and 2.1 um", "with 20 minutes it would be 3.5 um", "`sigma^2 = s^2/(R T) + v^2 T^2/12`", "`T^3 = 6 s^2/(R v^2)`")

    def test_same_choice_for_events_and_exposure(self):
        """O9: ten periods of equal exposure, three of them removed from the events only"""
        rate, exposure = 7.0, np.ones(10)
        kept = np.arange(10) >= 3
        self.assertAlmostEqual((rate * exposure)[kept].sum() / exposure.sum() / rate, exposure[kept].sum() / exposure.sum(), places=14)
        self.assertAlmostEqual((rate * exposure)[kept].sum() / exposure[kept].sum(), rate, places=14)

    def test_few_readings(self):
        """O10: least-squares coefficient against a daily cycle joined by straight lines between readings every h hours"""
        time = np.linspace(0, 24 * 300, 200001)
        for hours, percent in ((3, 5), (6, 22)):
            for phase in (0.0, 0.7):
                def cycle(t):
                    return np.sin(2 * np.pi * t / 24 + phase)
                knots = np.arange(0, 24 * 300 + hours, hours)
                x = np.interp(time, knots, cycle(knots))
                b = np.polyfit(x, cycle(time), 1)[0]
                exact = 3 * np.sinc(hours / 24) ** 2 / (2 + math.cos(2 * math.pi * hours / 24))
                self.assertAlmostEqual(b, exact, delta=2e-4)
            self.assertEqual(round(100 * (exact - 1)), percent)
        self.assertAlmostEqual((math.pi / 24) ** 2 / 3 / (3 * np.sinc(1 / 24) ** 2 / (2 + math.cos(math.pi / 12)) - 1), 1, delta=0.01)
        self.printed("read every 3 h gives a coefficient 5 % too large, every 6 h 22 %", "`3 sinc^2(h/P)/(2 + cos(2 pi h/P))`", "`1 + (pi h/P)^2/3`")


if __name__ == "__main__":
    unittest.main()

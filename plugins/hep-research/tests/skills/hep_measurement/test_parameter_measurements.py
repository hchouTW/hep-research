"""Formulas and worked numbers of "Parameter measurements" (measurements-and-unfolding.md; hep-measurement
strengthening, WP-E). Every number is read from the page and recomputed by a calculation that does not use the formula
of the page."""
import math
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REFERENCES = ROOT / "skills" / "hep-measurement" / "references"
PAGE = (REFERENCES / "measurements-and-unfolding.md").read_text(encoding="utf-8")
SECTION = " ".join(PAGE.split("\n## Parameter measurements\n")[1].split("\n## ")[0].split())
NUMBER = r"(-?\d+(?:\.\d+)?)"


def printed(pattern):
    """The numbers of the one sentence that matches; the texts, so that the printed digits are known."""
    found = re.findall(pattern, SECTION)
    if len(found) != 1:
        raise AssertionError(f"{len(found)} matches of {pattern}")
    return found[0] if isinstance(found[0], tuple) else (found[0],)


def formula(name):
    """A formula in backticks on the page, as a Python expression."""
    return printed(r"`" + name + r"`")[0]


def digits(text):
    return len(text.partition(".")[2])


def invariant_mass(momenta, masses):
    energy = sum(math.sqrt(m * m + sum(c * c for c in p)) for p, m in zip(momenta, masses))
    total = [sum(p[i] for p in momenta) for i in range(3)]
    return math.sqrt(energy ** 2 - sum(c * c for c in total))


def mass_shift(momenta, masses, alpha):
    scaled = [[c * (1 + alpha) for c in p] for p in momenta]
    return invariant_mass(scaled, masses) - invariant_mass(momenta, masses)


def raw_asymmetry(asymmetry, detection, fraction, background, dilution):
    """From expected yields of the two classes, not from the linear formula."""
    plus = (1 - fraction) * (1 + dilution * asymmetry) + fraction * (1 + background)
    minus = (1 - fraction) * (1 - dilution * asymmetry) + fraction * (1 - background)
    plus, minus = plus * (1 + detection), minus * (1 - detection)
    return (plus - minus) / (plus + minus)


class Mass(unittest.TestCase):
    def test_shift_formula(self):
        text = formula(r"dm = (alpha \[m - \(1/m\) sum_i m_i\^2 E/E_i\])")
        self.assertEqual(text, "alpha [m - (1/m) sum_i m_i^2 E/E_i]")
        alpha = 1e-6
        for momenta, masses in (([[1, 2, 30], [-1, 0.5, 12]], [0.494, 3.097]), ([[0, 0, 2], [0, 0, -2]], [2.0, 2.0]),
                                ([[3, 1, 5], [0, -2, 7], [1, 1, 1]], [0.14, 0.94, 1.8])):
            mass = invariant_mass(momenta, masses)
            energies = [math.sqrt(m * m + sum(c * c for c in p)) for p, m in zip(momenta, masses)]
            page = alpha * (mass - sum(m * m * sum(energies) / e for m, e in zip(masses, energies)) / mass)
            with self.subTest(masses=masses):
                self.assertAlmostEqual(mass_shift(momenta, masses, alpha) / page, 1, delta=1e-3)

    def test_worked_example(self):
        percent, mass, light, share, heavy = printed(
            rf"A scale error of {NUMBER}% moves a mass of {NUMBER} GeV by {NUMBER} MeV if .*? carries {NUMBER}% of "
            rf"its mass, it moves by {NUMBER} MeV")
        alpha, mass = float(percent) / 100, float(mass)
        for shown, daughter in ((light, 0.0), (heavy, float(share) / 100 * mass)):
            momentum = math.sqrt(mass ** 2 / 4 - daughter ** 2)
            shift = 1000 * mass_shift([[0, 0, momentum], [0, 0, -momentum]], [daughter] * 2, alpha)
            self.assertEqual(f"{shift:.{digits(shown)}f}", shown)

    def test_decay_time(self):
        """t = L m / p with light products: the scale cancels with the reconstructed mass, not with the nominal one."""
        self.assertIn("With the nominal mass in its place it does not", SECTION)
        momenta, alpha = [[1, 2, 30], [-1, 0.5, 12]], 1e-3
        scaled = [[c * (1 + alpha) for c in p] for p in momenta]
        def total(ps):
            return math.sqrt(sum(sum(p[i] for p in ps) ** 2 for i in range(3)))
        nominal = invariant_mass(momenta, [0, 0])
        reconstructed_change = invariant_mass(scaled, [0, 0]) / total(scaled) / (nominal / total(momenta)) - 1
        self.assertAlmostEqual(reconstructed_change, 0, delta=1e-12)
        self.assertAlmostEqual(nominal / total(scaled) / (nominal / total(momenta)) - 1, -alpha, delta=2e-6)


class Lifetime(unittest.TestCase):
    @staticmethod
    def fitted_lifetime(slope, tau=1.0):
        """Maximum of the expected log-likelihood of exp(-t/T)/T for events that follow (1 + slope t) exp(-t/tau)."""
        step, upper = tau / 400, 40 * tau
        times = [i * step for i in range(int(upper / step) + 1)]
        weights = [(1 if i in (0, len(times) - 1) else 4 if i % 2 else 2) * (1 + slope * t) * math.exp(-t / tau)
                   for i, t in enumerate(times)]
        norm, moment = sum(weights), sum(w * t for w, t in zip(weights, times))
        low, high = 0.5 * tau, 2 * tau  # bisection on the derivative of -ln T - <t>/T
        for _ in range(60):
            middle = (low + high) / 2
            low, high = (middle, high) if -1 / middle + moment / norm / middle ** 2 > 0 else (low, middle)
        return low

    def test_bias_formula(self):
        text = formula(r"(b tau / \(1 \+ b tau\))")
        for slope in (-0.02, -0.01, 0.05):
            tau = 1.0
            page = eval(text.replace("b tau", "(slope * tau)"), {}, {"slope": slope, "tau": tau})
            self.assertAlmostEqual((self.fitted_lifetime(slope) - tau) / page, 1, delta=1e-6)
        self.assertAlmostEqual(self.fitted_lifetime(0.0), 1.0, delta=1e-9)

    def test_worked_example(self):
        slope, shown = printed(rf"\(b tau = {NUMBER}\) makes a fitted lifetime {NUMBER}% too short")
        self.assertEqual(f"{100 * (1 - self.fitted_lifetime(float(slope))):.{digits(shown)}f}", shown)

    def test_damping(self):
        self.assertIn("`exp(-(omega sigma)^2 / 2)` if Gaussian", SECTION)
        sigma, omega, amplitude = printed(
            rf"The resolution of {NUMBER} fs would damp an oscillation of {NUMBER} per ps to {NUMBER} of")
        width = float(sigma) / 1000
        step = width / 200
        offsets = [i * step for i in range(-1600, 1601)]
        gauss = [math.exp(-(t / width) ** 2 / 2) for t in offsets]
        damped = sum(g * math.cos(float(omega) * t) for g, t in zip(gauss, offsets)) / sum(gauss)
        self.assertEqual(f"{damped:.{digits(amplitude)}f}", amplitude)


class Asymmetry(unittest.TestCase):
    def solve(self, raw, detection, fraction, background, dilution):
        text = formula(r"A = (\(A_raw - A_det - f A_bkg\) / \(\(1 - f\) D\))")
        text = text.replace("f A_bkg", "f * A_bkg").replace(") D", ") * D")
        return eval(text, {}, {"A_raw": raw, "A_det": detection, "f": fraction, "A_bkg": background, "D": dilution})

    def test_formula(self):
        for truth in ((0.04, 0.01, 0.0, 0.0, 0.5), (-0.02, 0.005, 0.2, 0.01, 0.3), (0.0, 0.01, 0.1, -0.02, 1.0)):
            with self.subTest(truth=truth):
                self.assertAlmostEqual(self.solve(raw_asymmetry(*truth), *truth[1:]), truth[0], delta=2e-5)

    def test_worked_example(self):
        raw, det, det_error, dilution, dilution_error, value, offset, scale, zero_offset, zero_scale = printed(
            rf"A_raw = {NUMBER}, A_det = {NUMBER} \+- {NUMBER}, D = {NUMBER} \+- {NUMBER} and no background "
            rf"give A = {NUMBER}, with {NUMBER} from the offset and {NUMBER} from the scale\. For A = 0 the offset "
            rf"error would still be {NUMBER}, the scale error {NUMBER}\.")
        def errors(measured):
            def at(d, w):
                return self.solve(measured, d, 0.0, 0.0, w)
            d, w, dd, dw = map(float, (det, dilution, det_error, dilution_error))
            return at(d, w), abs(at(d + dd, w) - at(d - dd, w)) / 2, abs(at(d, w + dw) - at(d, w - dw)) / 2
        for measured, expected in ((float(raw), (value, offset, scale)), (float(det), (None, zero_offset, zero_scale))):
            for number, shown in zip(errors(measured), expected):
                if shown is not None:
                    self.assertEqual(f"{number:.{digits(shown)}f}", shown)


if __name__ == "__main__":
    unittest.main()

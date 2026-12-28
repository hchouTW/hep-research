"""Formulas and worked numbers of "Parameter measurements" (measurements-and-unfolding.md; hep-measurement
strengthening, WP-E). Every number is read from the page and recomputed by a calculation that does not use the formula
of the page."""
import json
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "skills" / "hep-measurement" / "scripts")]
import review_measurement_spec as rms  # noqa: E402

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


def raw_asymmetry(asymmetry, detection, fraction, background, wrong_plus, wrong_minus):
    """From expected yields of the recorded classes, not from the linear formula."""
    true_plus, true_minus = 1 + asymmetry, 1 - asymmetry
    plus = (1 - fraction) * (true_plus * (1 - wrong_plus) + true_minus * wrong_minus) + fraction * (1 + background)
    minus = (1 - fraction) * (true_minus * (1 - wrong_minus) + true_plus * wrong_plus) + fraction * (1 - background)
    plus, minus = plus * (1 + detection), minus * (1 - detection)
    return (plus - minus) / (plus + minus)


def python(text):
    """A formula of the page with the products written out."""
    for written, code in (("(1 - f) A_tag", "(1 - f) * A_tag"), ("f A_bkg", "f * A_bkg"), ("(1 - f) D", "(1 - f) * D"),
                     ("A D", "A * D"), ("w+", "wp"), ("w-", "wm"), ("2 w", "2 * w")):
        text = text.replace(written, code)
    return text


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


class Links(unittest.TestCase):
    """What an error of a link does, computed and compared with the words of the table."""

    def test_time_scale(self):
        scale, tau, omega = 0.03, 1.5, 4.0
        times = [0.01 * i for i in range(6000)]
        def mean(factor):
            weights = [math.exp(-t / tau) for t in times]
            return sum(w * t * factor for w, t in zip(weights, times)) / sum(weights)
        # cos(omega t) seen at t' = (1 + scale) t has its first zero at (1 + scale) pi / (2 omega)
        frequency = math.pi / 2 / ((1 + scale) * math.pi / (2 * omega))
        words = {round(1 + scale, 9): "multiplies", round(1 / (1 + scale), 9): "divides"}
        lifetime_word, frequency_word = words[round(mean(1 + scale) / mean(1), 9)], words[round(frequency / omega, 9)]
        self.assertIn(f"{lifetime_word.capitalize()} a lifetime by 1 + s, {frequency_word} a frequency by it", SECTION)

    def test_time_zero(self):
        phase = printed(r"Shifts the phase of an oscillation by (.+?);")[0]
        omega, delta, time = 17.0, 0.02, 0.3
        value = eval(phase.replace("omega delta", "omega * delta"), {}, {"omega": omega, "delta": delta})
        self.assertAlmostEqual(math.cos(omega * (time + delta)), math.cos(omega * time + value), delta=1e-12)

    def test_energy_loss_is_not_a_common_scale(self):
        """The same loss for both particles: the relative errors differ, so the formula does not hold."""
        self.assertIn("it is no common relative error of the momenta", SECTION)
        momenta, loss = ([0, 0.3, 1.0], [0, -0.3, 9.0]), 1e-4
        mass, sizes = invariant_mass(momenta, [0.0, 0.0]), [math.hypot(*p) for p in momenta]
        shifted = [[c * (1 - loss / size) for c in p] for p, size in zip(momenta, sizes)]
        average = -loss * 2 / sum(sizes)  # the common relative error with the same total loss
        self.assertGreater((invariant_mass(shifted, [0.0, 0.0]) - mass) / (average * mass), 1.5)


class Asymmetry(unittest.TestCase):
    TRUTHS = ((0.04, 0.01, 0.0, 0.0, 0.25, 0.25), (-0.02, 0.005, 0.2, 0.01, 0.34, 0.36),
              (0.0, 0.01, 0.1, -0.02, 0.0, 0.0), (0.0, 0.0, 0.2, 0.03, 0.24, 0.26))

    def solve(self, raw, detection, fraction, background, dilution, tag=0.0):
        text = formula(r"A = (\(A_raw - A_det - \(1 - f\) A_tag - f A_bkg\) / \(\(1 - f\) D\))")
        return eval(python(text), {}, {"A_raw": raw, "A_det": detection, "f": fraction, "A_bkg": background,
                                       "D": dilution, "A_tag": tag})

    def labels(self, wrong_plus, wrong_minus):
        """(D, A_tag) from the formulas of the page."""
        return tuple(eval(python(formula(text)), {}, {"wp": wrong_plus, "wm": wrong_minus})
                     for text in (r"D = (1 - w\+ - w-)", r"A_tag = (w- - w\+)"))

    def test_formula(self):
        for truth in self.TRUTHS:
            with self.subTest(truth=truth):
                solved = self.solve(raw_asymmetry(*truth), *truth[1:4], *self.labels(*truth[4:]))
                self.assertAlmostEqual(solved, truth[0], delta=1e-4)

    def test_definitions_of_the_wrong_labels(self):
        """The words that define w+ and w- fit the formulas: yields built from the words, solved with the formulas."""
        of_plus, of_minus = printed(r"a true \+ is labelled - with probability (w[+-]), and a true - is labelled \+ "
                                    r"with probability (w[+-]),")
        wrong = {"w+": 0.10, "w-": 0.30}
        raw = raw_asymmetry(0.04, 0, 0, 0, wrong[of_plus], wrong[of_minus])
        self.assertAlmostEqual(self.solve(raw, 0, 0, 0, *self.labels(wrong["w+"], wrong["w-"])), 0.04, delta=1e-9)

    def test_production_asymmetry(self):
        truth, production, wrong, raw, false, right = printed(
            rf"A = {NUMBER}, a production asymmetry A_prod = {NUMBER}, w\+ = w- = {NUMBER}: A_raw = {NUMBER}\. "
            rf"Subtracting A_prod from A_raw gives A = {NUMBER}, subtracting it from the result of "
            rf"the formula gives {NUMBER}\.")
        made, share = float(truth) + float(production), float(wrong)
        dilution = self.labels(share, share)[0]
        seen = raw_asymmetry(made, 0, 0, 0, share, share)
        self.assertEqual(f"{seen:.3f}", raw)
        self.assertEqual(f"{self.solve(seen, float(production), 0, 0, dilution):.3f}", false)
        self.assertEqual(f"{self.solve(seen, 0, 0, 0, dilution) - float(production):.3f}", right)
        self.assertAlmostEqual(float(right), float(truth))
        self.assertIn("subtract A_prod from its result and not from A_raw", SECTION)

    def test_equal_wrong_labels(self):
        found = re.findall(r"`D = (1 - 2 w)`", SECTION)
        self.assertEqual(len(found), 2)  # in the table and in the text
        for wrong in (0.1, 0.4):
            exact = raw_asymmetry(0.01, 0, 0, 0, wrong, wrong) / 0.01
            self.assertAlmostEqual(eval(python(found[0]), {}, {"w": wrong}), exact)

    def test_background_fraction(self):
        text = formula(r"dA/df = (\(A D \+ A_tag - A_bkg\) / \(\(1 - f\) D\))")
        for truth in self.TRUTHS:
            asymmetry, detection, fraction, background = truth[:4]
            dilution, tag = self.labels(*truth[4:])
            raw = detection + (1 - fraction) * (dilution * asymmetry + tag) + fraction * background
            step = 1e-5
            numerical = (self.solve(raw, detection, fraction + step, background, dilution, tag)
                         - self.solve(raw, detection, fraction - step, background, dilution, tag)) / (2 * step)
            page = eval(python(text), {}, {"A": asymmetry, "D": dilution, "A_tag": tag, "A_bkg": background,
                                           "f": fraction})
            with self.subTest(truth=truth):
                self.assertAlmostEqual(numerical, page, delta=1e-8)

    def test_scale_and_offset_at_zero(self):
        """At A = 0 an error of D has no effect and an error of A_det the same as at any other A."""
        self.assertIn("so it vanishes for A = 0", SECTION)
        self.assertIn("by an amount that does not depend on A", SECTION)
        changes = []
        for asymmetry in (0.0, 0.05):
            raw = 0.01 + 0.5 * asymmetry
            nominal = self.solve(raw, 0.01, 0, 0, 0.5)
            changes.append((self.solve(raw, 0.01, 0, 0, 0.52) - nominal, self.solve(raw, 0.012, 0, 0, 0.5) - nominal))
        self.assertEqual(changes[0][0], 0)
        self.assertNotEqual(changes[1][0], 0)
        self.assertAlmostEqual(changes[0][1], changes[1][1], delta=1e-12)

    def test_common_shift_needs_equal_dilution(self):
        self.assertIn("a common shift of A only if (1 - f) D is the same in all bins", SECTION)
        shift = [self.solve(0.011, 0, 0, 0, d) - self.solve(0.010, 0, 0, 0, d) for d in (0.3, 0.6)]
        self.assertAlmostEqual(shift[0] / shift[1], 2, delta=1e-9)

    def test_worked_example(self):
        raw, det, det_error, dilution, dilution_error, value, offset, scale, zero_offset, zero_scale = printed(
            rf"A_raw = {NUMBER}, A_det = {NUMBER} \+- {NUMBER}, D = {NUMBER} \+- {NUMBER}, equal wrong labels and no "
            rf"background give A = {NUMBER}, with {NUMBER} from the offset and {NUMBER} from the scale\. For A = 0 the "
            rf"offset error would still be {NUMBER}, the scale error {NUMBER}\.")
        def errors(measured):
            def at(d, w):
                return self.solve(measured, d, 0.0, 0.0, w)
            d, w, dd, dw = map(float, (det, dilution, det_error, dilution_error))
            return at(d, w), abs(at(d + dd, w) - at(d - dd, w)) / 2, abs(at(d, w + dw) - at(d, w - dw)) / 2
        for measured, expected in ((float(raw), (value, offset, scale)), (float(det), (None, zero_offset, zero_scale))):
            for number, shown in zip(errors(measured), expected):
                if shown is not None:
                    self.assertEqual(f"{number:.{digits(shown)}f}", shown)

    def test_false_asymmetries(self):
        dilution, fraction, background, assumed, shown = printed(
            rf"\(A = 0\), D = {NUMBER}, f = {NUMBER} and A_bkg = {NUMBER}: the analysis that assumes f = {NUMBER} "
            rf"finds A = {NUMBER}\.")
        wrong = (1 - float(dilution)) / 2
        raw = raw_asymmetry(0, 0, float(fraction), float(background), wrong, wrong)
        self.assertEqual(f"{self.solve(raw, 0, float(assumed), float(background), float(dilution)):.4f}", shown)
        plus, minus, dilution, shown = printed(
            rf"\(A = 0\), w\+ = {NUMBER} and w- = {NUMBER}: the analysis that uses D = {NUMBER} and leaves A_tag out "
            rf"finds A = {NUMBER}\.")
        self.assertAlmostEqual(1 - float(plus) - float(minus), float(dilution))
        raw = raw_asymmetry(0, 0, 0, 0, float(plus), float(minus))
        self.assertEqual(f"{self.solve(raw, 0, 0, 0, float(dilution)):.3f}", shown)


class InTheSpec(unittest.TestCase):
    """What the page and the field guide tell the reader to write passes the review. All specs are SYNTHETIC."""
    GUIDE = " ".join((ROOT / "skills/hep-measurement/assets/measurement_spec.template.md").read_text(
        encoding="utf-8").split("\n**A parameter or an asymmetry**")[1].split("\n## ")[0].split())

    @staticmethod
    def spec(quantity, observable, blinding, edges):
        doc = json.loads((ROOT / "skills/hep-measurement/assets/worked-spec.cosmic-ray.synthetic.json").read_text(
            encoding="utf-8"))
        extension = doc["extension"]
        extension["estimand"] = f"SYNTHETIC: a {quantity} of a decay, fitted in bins of the first variable, at rest"
        extension["observable"] = {
            "quantity": quantity, "variables": [{"name": "mass", "unit": "GeV", "edges": edges}], "unit": "GeV",
            "phase_space": {"definition": "synthetic: corrected for calibration and resolution, for any phase space",
                            "fiducial": False},
            "frame": "laboratory", **observable}
        extension["corrections"] = []
        extension["backgrounds"][0]["closure"] = "synthetic: sidebands"
        doc["unresolved_inputs"] = []
        extension["blinding"] = blinding
        return doc

    @staticmethod
    def fields(text):
        """The observable fields written in backticks as JSON."""
        out = {}
        for piece in re.findall(r'`("[a-z_]+": .*?)`', text):
            out.update(json.loads("{" + piece + "}"))
        return out

    def hidden_offset(self):
        text, = re.findall(r'`("blinding": \{.*?\})`', SECTION)
        return json.loads("{" + text + "}")["blinding"]

    def assert_passes(self, doc):
        review = rms.draft(doc)
        self.assertEqual((review["verdict"], review["defects"], review["warnings"], review["unresolved"]),
                         ("acceptable-with-open-inputs", [], [], []))

    def test_parameter_and_asymmetry(self):
        parameter, asymmetry = self.GUIDE.split(" - Asymmetry in bins")
        raw = json.loads("{" + re.findall(r'or `("level": "[a-z-]+")` for a raw', asymmetry)[0] + "}")
        asymmetry = asymmetry.split(", or `")[0]
        for quantity, observable, edges in (("parameter", self.fields(parameter), [5.15, 5.45]),
                                            ("asymmetry", self.fields(asymmetry), [1, 2, 3]),
                                            ("asymmetry", {**self.fields(asymmetry), **raw}, [1, 2, 3])):
            with self.subTest(quantity=quantity, level=observable.get("level")):
                self.assertEqual(set(observable), {"normalization", "bin_semantics", "level"})
                self.assert_passes(self.spec(quantity, observable, {"blinded": False}, edges))
                self.assert_passes(self.spec(quantity, observable, self.hidden_offset(), edges))

    def test_hidden_offset_without_its_name_or_its_mode_is_blocked(self):
        observable = self.fields(self.GUIDE.split(" - Asymmetry in bins")[0])
        self.assertIs(self.hidden_offset()["blinded"], True)
        for absent, code in (("hidden_parameter", "measurement.blinding_hidden_parameter_missing"),
                             ("mode", "measurement.blinding_mask_missing")):
            with self.subTest(absent=absent):
                blinding = {key: value for key, value in self.hidden_offset().items() if key != absent}
                review = rms.draft(self.spec("parameter", observable, blinding, [5.15, 5.45]))
                self.assertEqual((review["verdict"], [d["code"] for d in review["defects"]]), ("blocked", [code]))

    def test_the_older_form_with_a_region_still_passes(self):
        observable = self.fields(self.GUIDE.split(" - Asymmetry in bins")[0])
        self.assert_passes(self.spec("parameter", observable, {
            "blinded": True, "mask": {"regions": ["hidden constant offset on the fitted mass"]}}, [5.15, 5.45]))


class PublishedNumbers(unittest.TestCase):
    def test_transcription(self):
        """Compared by hand with the tables and sections named on the page."""
        for words in ("all within 0.02% (Sec. 1, Fig. 2)", "0.30 of 0.33 MeV for the B+ (Table 2)",
                      "it is at most 0.08 MeV", "0.10 MeV for the B+", "lowers the B+ mass by 0.14 MeV (Sec. 3)",
                      "The length scale adds 0.02%",
                      "0.004 of 0.006 per ps", "resolution of 44 fs", "oscillation of 17.768 per ps", "= 2.45 +- 0.18",
                      "systematic uncertainty, 0.018,", "tagging calibration adds 0.006 (p. 6)"):
            with self.subTest(words=words):
                self.assertIn(words, SECTION)


if __name__ == "__main__":
    unittest.main()

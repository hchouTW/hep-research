"""The points of the spot checks are compared relative to the parameters (follow-up of sci-fix EMULATOR-CONSTANT-OBSERVABLE-SCALE):
with the absolute tolerance 1e-12 two different values of a parameter below 1e-12 in its unit (a charge in coulomb) were the
same point, and a missing spot check was not reported."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    from core.simcal import emulator, kernel_check
except ImportError:
    emulator = None

RANGE = (1.0, 3.0)      # of the parameter, in its natural unit; the spot checks are its two ends


def points(unit, *values):
    return [{"q": v * unit, "t": 0.5} for v in values]


@unittest.skipIf(emulator is None, "needs numpy and scipy")
class SpotCheckUnits(unittest.TestCase):
    def test_a_missing_end_is_reported_in_every_unit(self):
        """Metamorphic: the verdict of the natural unit."""
        for unit in (1.0, 1e-3, 1.6e-19, 1e19):
            required = points(unit, *RANGE)
            with self.subTest(unit):
                emulator.check_spot_checks(points(unit, 1.0, 2.0, 3.0), required, ["q", "t"])
                with self.assertRaises(emulator.EmulatorError):
                    emulator.check_spot_checks(points(unit, 1.0, 2.0), required, ["q", "t"])
                rules = [{"gate": "P0", "points": required}]
                self.assertEqual(kernel_check.missing_spot_checks(points(unit, 1.0, 2.0), rules, "P0"), required[1:])

    def test_rounding_is_allowed(self):
        """A value rounded in its last digits is the same point; a value of 0 is compared in the range of the parameter."""
        for unit in (1.0, 1.6e-19):
            a, b = points(unit, 0.1 + 0.2), points(unit, 0.3)
            with self.subTest(unit):
                emulator.check_spot_checks(a, b, ["q"])
                emulator.check_spot_checks([{"q": 1e-17 * unit}], [{"q": 0.0}], ["q"], {"q": (-unit, unit)})
                with self.assertRaises(emulator.EmulatorError):
                    emulator.check_spot_checks([{"q": 1e-9 * unit}], [{"q": 0.0}], ["q"], {"q": (-unit, unit)})


if __name__ == "__main__":
    unittest.main()

"""Oracles for sci-fix BLINDING-SCANNER through scan_paths(), which is older than the fix. All values are synthetic."""
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.blinding import blinding as bl  # noqa: E402


class ScanPathsOracle(unittest.TestCase):
    def scan(self, contents, sealed):
        """The report of a scan of files {name: bytes} against the sealed numbers."""
        with tempfile.TemporaryDirectory() as td:
            for name, raw in contents.items():
                (Path(td) / name).write_bytes(raw)
            return bl.scan_paths([td], sealed)

    def test_a_printed_sealed_value_is_found_in_every_text_encoding(self):
        """Independent implementation: Python's own formatting prints 40 random 12-digit values (either sign, 1e-3 to
        1e6) with 4, 6, 8 and 12 significant digits, plain and in exponent form, and str.encode writes the log in UTF-8,
        UTF-16 (with and without byte-order mark), UTF-32 and Latin-1. Every line holds a sealed value, so every line
        must be a leak, in every encoding. A plain form without a decimal point is left out (reading its trailing
        zeros is another correction, BLINDING-ROUNDING-ZEROS)."""
        rng = random.Random(41)
        for number in range(40):
            value = rng.choice((-1, 1)) * rng.randrange(10 ** 11, 10 ** 12) * 10.0 ** rng.randint(-14, -6)
            forms = [f"{value:.{k}g}" for k in (4, 6, 8, 12)] + [f"{value:.{k}e}" for k in (3, 5, 7, 11)]
            forms = [f for f in forms if "." in f]
            text = "".join(f"résumé: {f} (synthetic)\n" for f in forms)
            for encoding in ("utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "utf-32", "latin-1"):
                report = self.scan({"job.log": text.encode(encoding)}, [value])
                with self.subTest(value=value, encoding=encoding):
                    self.assertEqual((report["status"], sorted({h["line"] for h in report["leaks"]})),
                                     ("fail", list(range(1, len(forms) + 1))))

    def test_a_low_count_is_reported_alone_and_not_inside_a_name(self):
        """Exhaustive over a stated domain: each sealed count 0 to 99 in 7 contexts where its digits are part of a
        file name, run name, version, date or path (no count is printed: the scan passes) and in 5 contexts that
        print it alone (the scan fails on exactly those lines)."""
        inside = ("run_{} ok", "h{}.root", "v{}.0.1", "2023-10-{}", "/data/{}/x", "item_{}", "x{} y")
        alone = ("count: {}", "{} events", "n = {},", "({})", "= {};")
        for count in range(100):
            lines = [form.format(count) for form in inside + alone]
            report = self.scan({"job.log": ("\n".join(lines) + "\n").encode()}, [float(count)])
            found = sorted({h["line"] for h in report["leaks"]})
            with self.subTest(count=count):
                self.assertEqual(found, [8, 9, 10, 11, 12])
                quiet = self.scan({"job.log": ("\n".join(lines[:7]) + "\n").encode()}, [float(count)])
                self.assertEqual(quiet["status"], "pass")


if __name__ == "__main__":
    unittest.main()

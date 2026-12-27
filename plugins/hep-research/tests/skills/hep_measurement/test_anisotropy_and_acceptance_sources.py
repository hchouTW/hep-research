"""WP-F: what the pages take from Billoir and Deligny (arXiv:0710.2290) on the maximum multipole order, and the
geometric factor of two coaxial discs in correction-chain.md, against calculations that do not use the statements."""
import json
import math
import random
import re
import sys
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:  # the sky checks need NumPy, the disc checks do not
    np = None

ROOT = Path(__file__).resolve().parents[3]
REFS = ROOT / 'skills' / 'hep-measurement' / 'references'
RECORD = ROOT / 'docs' / 'dev' / 'hep-measurement' / 'citations' / 'item-6.literature-record.json'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'skills' / 'hep-statistics' / 'scripts'))


def reference(name):
    return ' '.join((REFS / name).read_text(encoding='utf-8').split())


def bullet(page, title):
    """The text of one list item of a page, from its bold title to the next item."""
    found = re.findall(r'- \*\*' + re.escape(title) + r'\*\*(.*?)(?= - \*\*| ###? )', page)
    if len(found) != 1:
        raise AssertionError(f'{len(found)} items named {title}')
    return found[0]


def fitted_slope_of_a_quadrupole(steps=20000):
    """|d| from the fit of 1 + d z to the sky 1 + 0.1 sin^2 - 0.2 cos^2, weighted with the exposure omega(z) for
    z = sin(dec): a 2 x 2 system of integrals over z, without pixels and harmonics. The exposure is typed in from
    Sommers (astro-ph/0004016v1, pp. 6-7)."""
    latitude, zenith = math.radians(-35.0), math.radians(60.0)
    moments = [0.0] * 5
    for i in range(steps):
        z = (2 * i + 1) / steps - 1
        across = math.cos(latitude) * math.sqrt(1 - z * z)
        limit = (math.cos(zenith) - math.sin(latitude) * z) / across
        hour = 0.0 if limit > 1 else math.pi if limit < -1 else math.acos(limit)
        exposure = across * math.sin(hour) + hour * math.sin(latitude) * z
        for power in range(5):
            moments[power] += exposure * z ** power
    first = [1.1 * moments[k] - 0.3 * moments[k + 2] for k in (0, 1)]
    constant = first[0] * moments[2] - first[1] * moments[1]
    slope = first[1] * moments[0] - first[0] * moments[1]
    return abs(slope / constant)


@unittest.skipIf(np is None, 'NumPy is not installed')
class MaximumMultipoleOrder(unittest.TestCase):
    """The exposure of the paper's figures: latitude -35 deg, zenith angle up to 60 deg (its Fig. 1)."""

    @classmethod
    def setUpClass(cls):
        import sky_anisotropy
        cls.sky = sky_anisotropy
        cls.south = sky_anisotropy.sommers_ground_exposure(16, -35.0, 60.0)
        cls.north = sky_anisotropy.sommers_ground_exposure(16, 35.0, 60.0)

    def exposure(self, mirrored):
        mixed = [a + mirrored * b for a, b in zip(self.south['exposure'], self.north['exposure'])]
        return self.sky.read_exposure_map({**self.south, 'exposure': mixed})

    def error_of_a10(self, exposure, order):
        """Standard deviation of a_10 for one event of an isotropic sky, up to a factor common to all orders."""
        _, coupling = self.sky.coupling_matrix(exposure, order)
        return math.sqrt(np.linalg.inv(coupling)[2, 2])

    def test_errors_grow_exponentially_only_with_a_hole_in_the_exposure(self):
        item = bullet(reference('cosmic-ray-measurements.md'), 'Partial sky.')
        rule, reason = item.split('; fit all l <= L jointly. ')
        self.assertTrue(rule.endswith('Our rule: fix the maximum order L before looking'), rule)
        self.assertIn('If part of the sky is unseen, errors grow exponentially with L and the data give no maximum L '
                      '(Billoir & Deligny, JCAP 02 (2008) 009).', reason)
        self.assertNotIn('Sommers', item)  # the paper says that a partial sky measures no multipole
        claims = json.loads(RECORD.read_text(encoding='utf-8'))['extension']['claims']
        self.assertIn('exposure is zero somewhere, the variance of each fitted multipole coefficient grows '
                      'exponentially with L', claims['item6:C01']['claim'])
        hole, covered = self.exposure(0.0), self.exposure(0.1)
        self.assertEqual((min(hole.exposure) == 0, min(covered.exposure) > 0), (True, True))
        errors = [self.error_of_a10(hole, order) for order in range(1, 7)]
        for lower, higher in zip(errors, errors[1:]):
            self.assertGreater(higher / lower, 2.0)
        self.assertLess(self.error_of_a10(covered, 8) / self.error_of_a10(covered, 3), 1.05)

    def test_a_quadrupole_leaks_into_the_dipole_and_the_warning_sees_it(self):
        item = bullet(reference('cosmic-ray-measurements.md'), 'Partial sky.')
        self.assertIn('a quadrupole leaks into the dipole.', item)
        named = re.findall(r'warns \(`([\w-]+)`\) if the dipole moves too much at L \+ 1 '
                           r'\(L too low or exposure wrong\); a shift at L - 1 only means that L - 1 is too low; '
                           r'silence is no proof', item)
        self.assertEqual(len(named), 1)
        contract = json.loads((ROOT / 'contracts/tool_contracts/sky_anisotropy.json').read_text(encoding='utf-8'))
        conditions = [c for operation in contract['operations'] for c in operation['applicability']['conditions']
                      if c['id'] == named[0]]
        self.assertEqual([c['on_fail'] for c in conditions], ['warn'])
        threshold = conditions[0]['threshold']['value']
        hole = self.exposure(0.0)
        cosine = hole.vectors[0][:, 2]
        counts = hole.exposure * (1 + 0.1 * (1 - cosine ** 2) - 0.2 * cosine ** 2)
        fired, dipole = {}, {}
        for events in (1000, 100000):
            expected = counts * events / counts.sum()  # the expected counts, no fluctuation
            for order in (1, 2):
                fit = self.sky.multipole_fit(hole, expected, order)
                dipole[order] = fit['dipole']['amplitude']
                fired[events, order] = [row['lmax'] for row in self.sky._lmax_sensitivity(hole, expected, order, fit)
                                        if row['p_gaussian_limit'] < threshold]
        self.assertLess(abs(dipole[1] / fitted_slope_of_a_quadrupole() - 1), 0.01)
        self.assertLess(dipole[2], 1e-9)
        self.assertEqual(fired[100000, 1], [2])  # L = 1 is too low: the refit at L + 1 moves the dipole
        self.assertEqual(fired[100000, 2], [1])  # L = 2 is right: only the refit at L - 1 moves it
        self.assertEqual(fired[1000, 1], [])  # too few events: L = 1 is wrong and nothing is reported

    def test_a_wrong_exposure_moves_the_dipole_too(self):
        """An isotropic sky with L = 1, which is enough, seen with an exposure that the map gets wrong."""
        item = bullet(reference('cosmic-ray-measurements.md'), 'Partial sky.')
        self.assertIn('L + 1 (L too low or exposure wrong)', item)
        hole = self.exposure(0.0)
        for error, fires in ((0.0, False), (0.1, True)):
            counts = hole.exposure * (1 + error * hole.vectors[0][:, 2] ** 2)
            counts = counts * 100000 / counts.sum()
            fit = self.sky.multipole_fit(hole, counts, 1)
            row, = self.sky._lmax_sensitivity(hole, counts, 1, fit)
            self.assertEqual((row['lmax'], row['p_gaussian_limit'] < 0.01), (2, fires))


def printed_disc_formula():
    """The formula of the page as a function (R1, R2, L)."""
    page = reference('correction-chain.md')
    found = re.findall(r'two coaxial discs of radii R1, R2 a distance L apart have `G = ([^`]+)`', page)
    if len(found) != 1:
        raise AssertionError(f'{len(found)} formulas')
    source = found[0].replace('[', '(').replace(']', ')').replace('^', '**')
    source = re.sub(r'(?<=[\w)]) (?=[\w(])', ' * ', source)
    code = compile(source, 'correction-chain.md', 'eval')
    return lambda r1, r2, sep: eval(code, {'__builtins__': {}, 'pi': math.pi, 'sqrt': math.sqrt,
                                           'R1': r1, 'R2': r2, 'L': sep})


def overlap_integral(r1, r2, sep, steps=20000):
    """G = 2 pi int cos(theta) S(theta) sin(theta) dtheta, S the overlap of disc 1 with disc 2 shifted by L tan(theta).
    In the shift h = L tan(theta), sin cos dtheta = L^2 h dh / (L^2 + h^2)^2."""
    def shared_area(shift):
        if shift <= abs(r1 - r2):
            return math.pi * min(r1, r2) ** 2
        half1 = math.acos((r1 * r1 + shift * shift - r2 * r2) / (2 * shift * r1))
        half2 = math.acos((r2 * r2 + shift * shift - r1 * r1) / (2 * shift * r2))
        return (r1 * r1 * (2 * half1 - math.sin(2 * half1)) + r2 * r2 * (2 * half2 - math.sin(2 * half2))) / 2

    def part(low, high):
        total = 0.0
        for i in range(steps):  # midpoints in an angle: smooth at both ends, where the overlap has square roots
            angle = (i + 0.5) * math.pi / steps
            shift = low + (high - low) * (1 - math.cos(angle)) / 2
            total += shared_area(shift) * shift / (sep ** 2 + shift ** 2) ** 2 * math.sin(angle)
        return total * (high - low) / 2 * math.pi / steps
    inner, outer = abs(r1 - r2), r1 + r2
    return 2 * math.pi * sep ** 2 * ((part(0.0, inner) if inner else 0.0) + part(inner, outer))


def straight_track_estimate(rng, r1, r2, sep, tracks):
    """(G, standard error) from tracks through disc 1 with the cosine law of an isotropic flux from one side."""
    hits = 0
    for _ in range(tracks):
        start = r1 * math.sqrt(rng.random())  # the other coordinate is 0 by symmetry
        cos2, phi = rng.random(), 2 * math.pi * rng.random()
        shift = sep * math.sqrt((1 - cos2) / cos2) if cos2 > 0 else math.inf
        hits += (start + shift * math.cos(phi)) ** 2 + (shift * math.sin(phi)) ** 2 <= r2 * r2
    share, whole = hits / tracks, math.pi * math.pi * r1 * r1
    return whole * share, whole * math.sqrt(share * (1 - share) / tracks)


class TwoCoaxialDiscs(unittest.TestCase):
    def test_printed_formula_is_the_integral_over_the_overlap(self):
        formula = printed_disc_formula()
        for r1, r2, sep in ((0.2, 0.15, 0.3), (0.15, 0.2, 0.3), (1.0, 1.0, 0.5), (0.3, 1.0, 2.5)):
            with self.subTest(geometry=(r1, r2, sep)):
                self.assertLess(abs(formula(r1, r2, sep) / overlap_integral(r1, r2, sep) - 1), 1e-6)

    def test_printed_formula_agrees_with_straight_tracks(self):
        page = reference('correction-chain.md')
        self.assertIn('It holds for straight tracks of an isotropic flux from one side', page)
        formula, rng = printed_disc_formula(), random.Random(20261224)
        for r1, r2, sep in ((0.2, 0.15, 0.3), (1.0, 1.0, 0.5), (0.3, 1.0, 1.0)):
            with self.subTest(geometry=(r1, r2, sep)):
                estimate, error = straight_track_estimate(rng, r1, r2, sep, 200000)
                self.assertLess(abs(formula(r1, r2, sep) - estimate), 4 * error)

    def test_printed_formula_gives_a_published_number(self):
        """0.4367 cm^2 sr for r1 = r2 = 0.95 cm, d = 4.08 cm: Caltech SRL Internal Report 84 (1981), p. 8."""
        self.assertLess(abs(printed_disc_formula()(0.95, 0.95, 4.08) - 0.4367), 5e-5)

    def test_printed_limits(self):
        page, formula = reference('correction-chain.md'), printed_disc_formula()
        self.assertIn('tends to `pi^2 R^2` at L = 0 (R1 = R2 = R) and to `A1 A2 / L^2` far apart', page)
        self.assertAlmostEqual(formula(0.3, 0.3, 0.0), math.pi ** 2 * 0.09, places=12)
        far = math.pi * 0.2 ** 2 * math.pi * 0.3 ** 2 / 30.0 ** 2
        self.assertLess(abs(formula(0.2, 0.3, 30.0) / far - 1), 1e-3)


class SourceRecord(unittest.TestCase):
    """The five papers of Part B, item 6: a paper that was not read leaves its statement `to-verify`."""

    def test_unread_papers_are_marked_on_the_pages(self):
        sources = json.loads(RECORD.read_text(encoding='utf-8'))['extension']['sources']
        level = {s['identifiers']['doi']: s['verification_level'] for s in sources.values()}
        pages = {'10.1103/physrevlett.34.1530': ('cosmic-ray-measurements.md',
                                                r'Linsley, PRL 34 \(1975\) 1530([^)]*)\)'),
                 '10.1016/0029-554x(71)90033-4': ('correction-chain.md', r'attribution to Sullivan(.*?) Reweighting')}
        read = {'10.1016/s0927-6505(00)00130-4', '10.1088/1475-7516/2008/02/009', '10.1016/j.ppnp.2017.01.004'}
        self.assertLessEqual(read | set(pages), set(level))
        for identifier in read:
            self.assertIn(level[identifier], ('page', 'full-text'))
        for identifier, (name, pattern) in pages.items():
            with self.subTest(source=identifier):
                self.assertEqual(level[identifier], 'abstract+metadata')
                found = re.findall(pattern, reference(name))
                self.assertEqual(len(found), 1)
                self.assertIn('to-verify', found[0])

    def test_record_validates(self):
        from contracts.validate import Vocabulary, validate_artifact
        record = json.loads(RECORD.read_text(encoding='utf-8'))
        errors = [f.as_dict() for f in validate_artifact(record, Vocabulary(), strict=True).findings
                  if f.as_dict().get('severity') == 'error']
        self.assertEqual(errors, [])


if __name__ == '__main__':
    unittest.main()

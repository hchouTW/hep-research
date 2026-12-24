"""Signal efficiency without a control sample (hep-measurement strengthening, WP-E): the rule on
corrections[].proxy_species, and the worked example of rare-signal-efficiency.md, whose inputs are read from the page,
given to survival_feeddown.py and compared with the numbers printed there. All specs are SYNTHETIC."""
import glob
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "skills" / "hep-measurement" / "scripts")]
import review_measurement_spec as rms  # noqa: E402

SKILL = ROOT / "skills" / "hep-measurement"
SPEC = SKILL / "assets" / "worked-spec.cosmic-ray.synthetic.json"
PAGE = (SKILL / "references" / "rare-signal-efficiency.md").read_text(encoding="utf-8")
TOOL = ROOT / "skills" / "hep-detector" / "scripts" / "survival_feeddown.py"
CODE = "signal.efficiency_unvalidated"
AVOGADRO = 6.02214076e23
DEUTERON, PROTON, ELECTRON = 1.875613, 0.938272, 0.510999e-3  # masses in GeV


def spec(unresolved=(), **fields):
    doc = json.loads(SPEC.read_text(encoding="utf-8"))
    doc["extension"]["corrections"][-1].update(fields)
    doc["unresolved_inputs"] = list(doc.get("unresolved_inputs") or []) + list(unresolved)
    return doc


def codes(doc):
    review = rms.draft(doc)
    return sorted(f["code"] for part in ("defects", "warnings", "unresolved") for f in review[part])


class Rule(unittest.TestCase):
    def assert_adds(self, expected, **fields):
        base = codes(spec())
        self.assertEqual([c for c in base if c.startswith("schema.")], [])  # a shape error would silence the rules
        self.assertEqual(codes(spec(**fields)), sorted(base + expected))

    def test_fires_alone(self):
        for species in ("deuteron", ["deuteron", "antiproton"]):
            for fields in ({}, {"evidence_ids": []}, {"evidence_ids": [" "]}, {"evidence_ids": ["tbd", "-"]}):
                with self.subTest(species=species, fields=fields):
                    self.assert_adds([CODE], proxy_species=species, **fields)

    def test_is_a_warning_that_names_field_and_species(self):
        declared = {"effect_id": "track", "proxy_species": ["deuteron", "antiproton"]}
        found = rms.proxy_species_findings({"corrections": [{}, declared]})
        self.assertEqual([f[:3] for f in found], [("warning", CODE, "$.extension.corrections[1]")])
        for words in ("track", "deuteron, antiproton", "evidence_ids"):
            self.assertIn(words, found[0][3])

    def test_silent(self):
        self.assert_adds([])
        self.assert_adds([], evidence_ids=[])
        self.assert_adds([], proxy_species=["deuteron", "antiproton"], evidence_ids=["study-1"])
        for species in ("", " ", [], [" "], None, "none", " N/A ", "not-applicable", ["TBD", "-"]):
            with self.subTest(species=species):
                self.assertEqual(rms.proxy_species_findings({"corrections": [{"proxy_species": species}]}), [])

    def test_missing_markers_are_left_to_the_validator(self):
        for marker in rms.MISSING_MARKERS:
            for fields in ({"proxy_species": marker}, {"proxy_species": "deuteron", "evidence_ids": [marker]},
                           {"proxy_species": "deuteron", "evidence_ids": marker}):
                with self.subTest(fields=fields):
                    self.assertNotIn(CODE, codes(spec(**fields)))
                    self.assertIn("measurement.unresolved_not_listed", codes(spec(**fields)))
                    listed = [f"{key}: open" for key in fields]
                    self.assertNotIn("measurement.unresolved_not_listed", codes(spec(unresolved=listed, **fields)))

    def test_placeholders_and_markers_not_written_exactly(self):
        def found(**fields):
            return [f[1] for f in rms.proxy_species_findings({"corrections": [fields]})]
        for text in ("none", "tbd", "-", "n/a", "not-applicable", "Not-Applicable", " unknown ", "Unknown"):
            for evidence in (text, [text]):
                with self.subTest(evidence=evidence):
                    self.assertEqual(found(proxy_species="deuteron", evidence_ids=evidence), [CODE])
        self.assertEqual(found(proxy_species="deuteron", evidence_ids=["tbd", "study-1"]), [])
        self.assertEqual(found(proxy_species=" unknown "), [CODE])
        self.assertEqual(found(proxy_species=["none", "deuteron"]), [CODE])

    def test_malformed_input_does_not_crash(self):
        for corrections in (None, "text", 3, {}, [None, 1, "text", []], [{"proxy_species": {"a": 1}}],
                            [{"proxy_species": 5}], [{"proxy_species": [None, 3]}], [{"proxy_species": "d",
                            "evidence_ids": {"a": 1}}]):
            with self.subTest(corrections=corrections):
                doc = json.loads(SPEC.read_text(encoding="utf-8"))
                doc["extension"]["corrections"] = corrections
                self.assertIn("verdict", rms.draft(doc))
                rms.proxy_species_findings({"corrections": corrections})

    def test_existing_specs_unchanged(self):
        checked = 0
        for name in glob.glob(str(ROOT / "**" / "*.json"), recursive=True):
            try:
                doc = json.loads(Path(name).read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
            if isinstance(doc, dict) and doc.get("artifact_type") == "measurement-spec":
                checked += 1
                with self.subTest(spec=name):
                    self.assertEqual(rms.draft(doc), rms.draft(doc, proxy_species_checks=False))
        self.assertGreater(checked, 5)

    def test_documented(self):
        guide = (SKILL / "assets" / "measurement_spec.template.md").read_text(encoding="utf-8")
        self.assertIn("write `unknown` if it is still open", guide)
        for text in (rms.__doc__, PAGE, guide):
            self.assertIn(CODE, text)


def one(pattern):
    found = re.findall(pattern, " ".join(PAGE.split()))
    if len(found) != 1:
        raise AssertionError(f"{len(found)} matches of {pattern}")
    return found[0]


def row(first_cell):
    """The cells after the first one of the table row that starts with this text."""
    found = [line for line in PAGE.splitlines() if line.startswith(f"| {first_cell}")]
    if len(found) != 1:
        raise AssertionError(f"{len(found)} rows {first_cell}")
    return [c.strip() for c in found[0].strip("|").split("|")][1:]


def stopping_power(momentum, charge, mass_number):
    """Bethe formula for charge 1 and the deuteron mass (GeV, GeV cm2/g), without density and shell corrections."""
    energy = math.hypot(momentum, DEUTERON)
    beta2, gamma = (momentum / energy) ** 2, energy / DEUTERON
    ratio, excitation = ELECTRON / DEUTERON, 1e-8 * charge  # 10 eV times Z
    transfer = 2 * ELECTRON * beta2 * gamma ** 2 / (1 + 2 * gamma * ratio + ratio ** 2)
    logarithm = math.log(2 * ELECTRON * beta2 * gamma ** 2 * transfer / excitation ** 2) / 2
    return 0.307075e-3 * charge / mass_number / beta2 * (logarithm - beta2)


def slow_down(momentum, charge, mass_number, grammage=math.inf):
    """(path in g/cm2, momentum at its end): until the grammage is crossed or the particle stops."""
    kinetic, path = math.hypot(momentum, DEUTERON) - DEUTERON, 0.0
    def at(energy):
        return math.sqrt(energy * (energy + 2 * DEUTERON))
    while kinetic > 1e-3 and path < grammage:
        loss = kinetic * 1e-3
        path += loss / stopping_power(at(kinetic - loss / 2), charge, mass_number)
        kinetic -= loss
    return path, at(kinetic) if path >= grammage else 0.0


class WorkedExample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.section = PAGE.split("\n### Worked example: ")[1].split("\n## ")[0]
        layers = one(r"the two layers, ([\d.]+) g/cm2 of a material with Z = ([\d.]+) and A = ([\d.]+), and "
                     r"([\d.]+) g/cm2 of one with Z = ([\d.]+) and A = ([\d.]+)\.")
        cls.layers = {float(g): (float(z), float(a)) for g, z, a in (layers[:3], layers[3:])}
        cls.rows = [[c.strip() for c in line.strip("|").split("|")]
                    for line in cls.section.splitlines() if re.match(r"\| \d", line)]
        cls.results = [None] * len(cls.rows)
        for grammage in cls.layers:
            used = [i for i, r in enumerate(cls.rows) if float(r[1]) == grammage]
            for i, values in zip(used, cls.run_tool(grammage, [cls.rows[i] for i in used])):
                cls.results[i] = values

    @classmethod
    def run_tool(cls, grammage, rows):
        """Survival at each row for the simulated, lower and upper cross section."""
        momenta = [float(r[0]) for r in rows]
        columns = {"simulated": [float(r[4]) for r in rows], "lower": [float(r[5].split(" to ")[0]) for r in rows],
                   "upper": [float(r[5].split(" to ")[1]) for r in rows]}
        axis = {"variable": "momentum", "unit": "GeV/c", "basis": "total"}
        layer = {"name": "layer", "grammage_g_cm2": grammage,
                 "composition": [{"target": "average", "A": cls.layers[grammage][1], "mass_fraction": 1.0}]}
        files = {"layers": {"layers": [layer]}, "species": {"species": [{"name": name} for name in columns]},
                 "xs": {"source": "test", "unit": "b", "axis": axis, "interpolation": "linear", "inelastic": {
                     name: {"average": {"x": momenta, "sigma": sigma}} for name, sigma in columns.items()}},
                 "points": {"axis": axis, "x": momenta}}
        with tempfile.TemporaryDirectory() as folder:
            command = [sys.executable, str(TOOL), "compute"]
            for name, content in files.items():
                path = Path(folder) / f"{name}.json"
                path.write_text(json.dumps(content), encoding="utf-8")
                command += [f"--{name}", str(path)]
            run = subprocess.run(command, capture_output=True, text=True, check=True, timeout=120)
        found = {s["species"]: s["survival_probability"] for s in json.loads(run.stdout)["points"]["species"]}
        return list(zip(*(found[name] for name in columns)))

    def test_survival_columns(self):
        self.assertEqual(len(self.rows), 6)
        for cells, (simulated, lower, upper) in zip(self.rows, self.results):
            with self.subTest(momentum=cells[0]):
                self.assertEqual(cells[6:], [f"{simulated:.3f}", f"{upper:.3f} to {lower:.3f}"])

    def test_tool_against_the_definition(self):
        for cells, values in zip(self.rows, self.results):
            low, high = cells[5].split(" to ")
            for value, sigma in zip(values, (cells[4], low, high)):
                direct = math.exp(-float(cells[1]) * AVOGADRO * float(sigma) * 1e-24 / self.layers[float(cells[1])][1])
                self.assertAlmostEqual(value / direct, 1, delta=1e-9)

    def test_range_and_momentum_behind(self):
        """Every row crosses its layer with little change of momentum; the numbers are those of the Bethe formula."""
        for cells in self.rows:
            momentum, grammage = float(cells[0]), float(cells[1])
            material = self.layers[grammage]
            reach, behind = slow_down(momentum, *material)[0], slow_down(momentum, *material, grammage)[1]
            with self.subTest(momentum=momentum):
                self.assertAlmostEqual(reach / float(cells[2]), 1, delta=0.03)
                self.assertEqual(f"{behind:.2f}", cells[3])
                self.assertGreater(reach, 4 * grammage)
                self.assertGreater(behind, 0.9 * momentum)
        stopped = float(one(r"An antideuteron of ([\d.]+) GeV/c would stop in the 5 g/cm2 layer"))
        self.assertEqual(slow_down(stopped, *self.layers[5.0], 5.0)[1], 0.0)

    def test_stopping_power_against_a_known_range(self):
        """A 200 MeV deuteron has twice the range of a 100 MeV proton (7.7 g/cm2 in water, a tabulated value)."""
        kinetic = 0.2
        reach = slow_down(math.sqrt(kinetic * (kinetic + 2 * DEUTERON)), 7.5, 7.5 / 0.555)[0]
        self.assertAlmostEqual(reach / 15.4, 1, delta=0.03)

    def test_source_note(self):
        """Transcribed from arXiv:2005.11122v3, pp. 4 to 7."""
        note = " ".join(PAGE.split("<!-- example: antideuteron")[1].split())
        for words in ("mean A of 17.4 up to the middle of the TPC and of 31.8 up to the time-of-flight detector (p. 4)",
                      "on A = 17.4 for 0.3 to 0.9 GeV/c and on A = 31.8 for 0.9 to 4.0 GeV/c (p. 7)",
                      "with 0.5 GeV/c at the vertex has about 0.3 GeV/c there (p. 5)",
                      "agrees with Geant4 for 0.9 to 4.0 GeV/c", "not an upper bound",
                      "between 0.3 and 0.47 GeV/c the discrepancy reaches a factor of 2.1 (p. 6)"):
            self.assertIn(words, note)
        for cells in self.rows:  # each target only where it was measured
            low, high = {17.4: (0.3, 0.9), 31.8: (0.9, 4.0)}[self.layers[float(cells[1])][1]]
            self.assertTrue(low <= float(cells[0]) < high)
        first = self.rows[0]  # the readings agree with the factor in the text: 2.1 lies inside the band of its interval
        low, high = (float(v) / float(first[4]) for v in first[5].split(" to "))
        self.assertTrue(0.3 <= float(first[0]) < 0.47 and low < 2.1 < high)

    def test_sentences(self):
        shown = one(r"runs from ([\d.]+) to ([\d.]+) times the simulated cross section at ([\d.]+) GeV/c and "
                    r"from ([\d.]+) to ([\d.]+) times at ([\d.]+) GeV/c")
        for low, high, momentum in (shown[:3], shown[3:]):
            cells = next(r for r in self.rows if float(r[0]) == float(momentum))
            self.assertEqual([f"{float(v) / float(cells[4]):.1f}" for v in cells[5].split(" to ")], [low, high])
        simulated, worst, best, ratio = one(
            r"mean survival is ([\d.]+) in the simulation and ([\d.]+) to ([\d.]+) with the measured "
            r"band\. .*? is ([\d.]+) "
            r"times higher at the lower end of the survival than at the upper end")
        thick = [values for cells, values in zip(self.rows, self.results) if float(cells[1]) == 5]
        self.assertEqual(len(thick), 3)
        means = [sum(column) / 3 for column in zip(*thick)]
        self.assertEqual([f"{means[0]:.3f}", f"{means[2]:.3f}", f"{means[1]:.3f}"], [simulated, worst, best])
        self.assertEqual(f"{means[1] / means[2]:.2f}", ratio)

    def test_published_factor(self):
        factor, simulated, momentum, mass_number, sigma, survival, low, high = one(
            r"published factor ([\d.]+) applied to the simulated ([\d.]+) b at ([\d.]+) GeV/c on A = ([\d.]+) gives "
            r"([\d.]+) b and P = ([\d.]+)\. This factor is the ratio of the central values between ([\d.]+) and ([\d.]+) "
            r"GeV/c, not the range")
        self.assertEqual((factor, low, high), ("2.1", "0.3", "0.47"))  # arXiv:2005.11122v3, p. 6
        self.assertTrue(float(low) <= float(momentum) < float(high))
        cells = next(r for r in self.rows if r[0] == momentum)
        self.assertEqual((cells[4], float(mass_number)), (simulated, self.layers[float(cells[1])][1]))
        product = float(factor) * float(simulated)
        self.assertEqual(f"{product:.2f}", sigma)
        path = float(cells[1]) * AVOGADRO * 1e-24 / float(mass_number)
        self.assertEqual(f"{math.exp(-path * product):.3f}", survival)

    def test_band_is_asymmetric_and_correlation_is_asked_for(self):
        momentum, centre = one(r"asymmetric: at ([\d.]+) GeV/c it lies around about ([\d.]+) b")
        low, high = map(float, next(r for r in self.rows if r[0] == momentum)[5].split(" to "))
        self.assertGreater(high - float(centre), 1.2 * (float(centre) - low))
        self.assertGreater(float(centre), low)
        text = " ".join(PAGE.split())
        for words in ("two widths if the band is asymmetric", "as if their errors were fully correlated",
                      "the statistical errors of a cross section measured per interval are independent"):
            self.assertIn(words, text)

    def test_origin_of_the_numbers_is_marked(self):
        text = " ".join(self.section.split())
        self.assertIn("Synthetic: the two layers", text)
        self.assertIn("**The cross sections are approximate readings, made for this page, of the published "
                      "figure**", text)


class Neighbours(unittest.TestCase):
    """The statements of the table that follow from the kinematics."""

    @staticmethod
    def velocity(rigidity, mass):
        return rigidity / math.hypot(rigidity, mass)

    def test_equal_velocity(self):
        fraction = {"half": 0.5, "twice": 2.0}[re.search(r"At equal velocity, so at (\w+) the rigidity",
                                                        row("Energy loss, trigger")[1]).group(1)]
        for rigidity in (0.5, 1.0, 5.0):
            self.assertAlmostEqual(self.velocity(rigidity, DEUTERON),
                                   self.velocity(fraction * rigidity, PROTON), delta=2e-3)

    def test_which_species_supports_what(self):
        self.assertTrue(row("Track finding")[1].startswith("At equal rigidity"))
        self.assertEqual(row("Velocity resolution")[:2], ["Yes, at equal rigidity", "At equal velocity"])
        self.assertTrue(row("Mass resolution")[0].startswith("Yes") and row("Mass resolution")[1].startswith("No"))
        self.assertTrue(row("Survival without")[0].startswith("No"))
        self.assertEqual(row("Survival without")[2], "The antideuteron cross section")
        self.assertIn("after a nuclear interaction", row("Correct charge sign")[2])

    def test_limit_from_a_range(self):
        self.assertIn("Give the limit for both ends and quote the weaker one", " ".join(PAGE.split()))
        self.assertIn("does not cover the values beyond it", " ".join(PAGE.split()))
        self.assertIn("Compare the grammage with the range first", PAGE)


class Registration(unittest.TestCase):
    def test_links(self):
        for name in ("hep-measurement-guide.md", "cosmic-ray-measurements.md"):
            self.assertIn("](rare-signal-efficiency.md)", (SKILL / "references" / name).read_text(encoding="utf-8"))
        self.assertIn("rare-event-and-neutrino-measurements.md#presenting-the-result", PAGE)
        self.assertIn("correction-chain.md#survival-in-the-material", PAGE)


if __name__ == "__main__":
    unittest.main()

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
            for fields in ({}, {"evidence_ids": []}, {"evidence_ids": [" "]}):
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
        for species in ("", " ", [], [" "], None):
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
        for text in (rms.__doc__, PAGE, guide):
            self.assertIn(CODE, text)


def one(pattern):
    found = re.findall(pattern, " ".join(PAGE.split()))
    if len(found) != 1:
        raise AssertionError(f"{len(found)} matches of {pattern}")
    return found[0]


class WorkedExample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.section = PAGE.split("\n### Worked example: ")[1].split("\n## ")[0]
        cls.grammage = float(re.match(r"antideuterons in (\d+) g/cm2", cls.section).group(1))
        cls.mass_number = float(one(r"average material with A = ([\d.]+) of that measurement"))
        cls.rows = [[c.strip() for c in line.strip("|").split("|")]
                    for line in cls.section.splitlines() if re.match(r"\| \d", line)]
        cls.momenta = [float(r[0]) for r in cls.rows]
        axis = {"variable": "momentum", "unit": "GeV/c", "basis": "total"}
        files = {"layers": {"layers": [{"name": "above the first layer", "grammage_g_cm2": cls.grammage,
                     "composition": [
                     {"target": "average", "A": cls.mass_number, "mass_fraction": 1.0}]}]},
                 "species": {"species": [{"name": "simulated"}, {"name": "high"}]},
                 "xs": {"source": "synthetic", "unit": "b", "axis": axis, "interpolation": "linear", "inelastic": {
                     name: {"average": {"x": cls.momenta, "sigma": [float(r[column]) for r in cls.rows]}}
                     for name, column in (("simulated", 1), ("high", 2))}},
                 "points": {"axis": axis, "x": cls.momenta}}
        with tempfile.TemporaryDirectory() as folder:
            command = [sys.executable, str(TOOL), "compute", "--scale-nuisance", "0.1"]
            for name, content in files.items():
                path = Path(folder) / f"{name}.json"
                path.write_text(json.dumps(content), encoding="utf-8")
                command += [f"--{name}", str(path)]
            run = subprocess.run(command, capture_output=True, text=True, check=True, timeout=120)
        cls.output = {s["species"]: s for s in json.loads(run.stdout)["points"]["species"]}
        cls.survival = {name: s["survival_probability"] for name, s in cls.output.items()}

    def test_table(self):
        self.assertEqual(len(self.rows), 4)
        for i, row in enumerate(self.rows):
            low, high = self.survival["simulated"][i], self.survival["high"][i]
            with self.subTest(momentum=row[0]):
                self.assertEqual([f"{low:.3f}", f"{high:.3f}", f"{high / low:.3f}"], row[3:6])

    def test_tool_against_the_definition(self):
        for name, column in (("simulated", 1), ("high", 2)):
            for value, row in zip(self.survival[name], self.rows):
                direct = math.exp(-self.grammage * AVOGADRO * float(row[column]) * 1e-24 / self.mass_number)
                self.assertAlmostEqual(value / direct, 1, delta=1e-9)

    def test_published_factor_below_its_momentum(self):
        factor, edge = map(float, one(r"simulated cross section by ([\d.]+) below ([\d.]+) GeV/c"))
        source = " ".join(PAGE.split("<!-- example: antideuteron")[1].split())
        self.assertIn(f"up to a factor of {factor} between 0.3 and 0.47 GeV/c (p. 6)", source)
        self.assertIn(f"agrees with Geant4 for {edge} to 4.0 GeV/c", source)
        self.assertIn(f"mean A of {self.mass_number}", source)
        for row in self.rows:
            expected = float(row[1]) * (factor if float(row[0]) < edge else 1)
            self.assertAlmostEqual(float(row[2]), expected, places=9)
        self.assertTrue(any(p < edge for p in self.momenta) and any(p > edge for p in self.momenta))

    def test_sentences(self):
        small, large = one(r"changes P at 0\.4 GeV/c by about ([\d.]+)% in the simulated case, while the measured "
                           r"discrepancy changes it by (\d+)%")
        nominal = self.survival["simulated"][0]
        self.assertEqual(self.momenta[0], 0.4)
        variation = self.output["simulated"]["scale_variation"]
        self.assertEqual(f"{100 * (variation['down'][0] - variation['up'][0]) / 2 / nominal:.1f}", small)
        self.assertEqual(f"{100 * (1 - self.survival['high'][0] / nominal):.0f}", large)
        before, after, limit = one(
            r"the mean survival falls from ([\d.]+) to ([\d.]+)\. .*? is then ([\d.]+) times higher")
        means = [sum(self.survival[name]) / len(self.rows) for name in ("simulated", "high")]
        self.assertEqual([f"{m:.3f}" for m in means] + [f"{means[0] / means[1]:.2f}"], [before, after, limit])
        self.assertEqual(f"{nominal / self.survival['high'][0]:.2f}",
                         one(r"confined to 0\.4 GeV/c it is ([\d.]+) times higher"))

    def test_invented_numbers_are_marked(self):
        self.assertIn("**Everything else is synthetic**", self.section)


class Registration(unittest.TestCase):
    def test_links(self):
        for name in ("hep-measurement-guide.md", "cosmic-ray-measurements.md"):
            self.assertIn("](rare-signal-efficiency.md)", (SKILL / "references" / name).read_text(encoding="utf-8"))
        self.assertIn("rare-event-and-neutrino-measurements.md#presenting-the-result", PAGE)
        self.assertIn("correction-chain.md#survival-in-the-material", PAGE)


if __name__ == "__main__":
    unittest.main()

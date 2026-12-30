"""WP-G: the rule dis.radiative_level_invalid, one synthetic DIS spec through the review and the convention checker of
a profile, and the formulas and numbers of dis-measurements.md and of the QED section of event-generation.md, read from
the pages and recomputed. All specs and yields are SYNTHETIC."""
import copy
import itertools
import json
import math
import re
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "skills" / "hep-measurement" / "scripts"),
                str(ROOT / "skills" / "hep-theory" / "scripts")]
import review_measurement_spec as rms  # noqa: E402
import structure_functions_lo as sf_lo  # noqa: E402
from contracts.comparison import gate as comparison_gate  # noqa: E402
from core import constants  # noqa: E402

SKILL = ROOT / "skills" / "hep-measurement"
SPEC = SKILL / "assets" / "worked-spec.cosmic-ray.synthetic.json"
REVIEW = SKILL / "scripts" / "review_measurement_spec.py"
PROFILE = ROOT / "profiles" / "experiments" / "eic"
CHECKER = PROFILE / "scripts" / "check_eic_conventions.py"
FIXTURE = PROFILE / "tests" / "fixtures" / "measurement_spec_positive.json"
CODE = "dis.radiative_level_invalid"
INVALID = ("leptonic", "not-applicable", "Born", "", "  ", "born ", " with-radiation", "unknown ")
LEVELS = ("born", "non-radiative", "with-radiation")
RAW_PAGE = (SKILL / "references" / "dis-measurements.md").read_text(encoding="utf-8")
PAGE = " ".join(RAW_PAGE.split())
GENERATORS = ROOT / "skills" / "hep-theory" / "references" / "event-generation.md"
QED = " ".join(GENERATORS.read_text(encoding="utf-8").split())


def cosmic_ray_spec(**observable):
    doc = json.loads(SPEC.read_text(encoding="utf-8"))
    doc["extension"]["observable"].update(observable)
    return doc


def dis_spec(**observable):
    """A DIS spec with the conventions block of the profile's fixture and an observable in x and Q^2."""
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    doc.update(artifact_id="synthetic-dis-spec", objective="SYNTHETIC inclusive DIS cross section, placeholder values")
    ext = doc["extension"]
    ext["estimand"] = "SYNTHETIC: d2sigma/dx dQ2 of e p -> e X at Born level, bin-averaged"
    ext["observable"].update(variables=[{"name": "x", "unit": "1", "edges": [0.001, 0.01, 0.1]},
                                        {"name": "Q2", "unit": "GeV^2", "edges": [10, 100, 1000]}], **observable)
    ext["selections"] = [{"name": "scattered-electron", "definition": "synthetic: 0.05 < y < 0.9",
                          "conditional_denominator": "all events"}]
    ext["corrections"].append(json_examples()[0])
    ext["blinding"]["mask"]["intervals"] = [{"variable": "x", "low": 0.01, "high": 0.1}]
    return doc


def codes(doc, **switches):
    review = rms.draft(doc, **switches)
    return sorted(item["code"] for kind in ("defects", "warnings", "unresolved") for item in review[kind])


def json_examples():
    return [json.loads(text) for text in re.findall(r"```json\n(.*?)```", RAW_PAGE, re.S)]


def words(pattern, page=PAGE):
    """The groups of the one match of the pattern."""
    found = re.findall(pattern, page)
    if len(found) != 1:
        raise AssertionError(f"{len(found)} matches of {pattern}")
    return found[0] if isinstance(found[0], tuple) else (found[0],)


def printed(pattern, page=PAGE):
    """The groups of the one match of the pattern, as numbers."""
    return [float(v) for v in words(pattern, page)]


def evaluate(expression, **names):
    source = re.sub(r"(?<=[\w)]) +(?=[\w(])", "*", expression.replace("^", "**"))
    return eval(source, {"__builtins__": {}, "sqrt": math.sqrt, "pi": math.pi}, names)


def formula(left, page=PAGE):
    """The right-hand side of the one formula `left = ...` in backticks, as a Python function of keyword arguments."""
    found = re.findall("`" + re.escape(left) + " = ([^`]*)`", page)
    if len(found) != 1:
        raise AssertionError(f"{len(found)} formulas for {left}")
    source = found[0].replace("[", "(").replace("]", ")").replace("|Delta r/r|", "size")
    return lambda **names: evaluate(source.replace("Delta sigma", "difference"), **names)


def digits(value, expected, places):
    return round(value, places) == expected


class Rule(unittest.TestCase):
    def test_invalid_levels(self):
        base = codes(cosmic_ray_spec())
        self.assertEqual([c for c in base if c.startswith("schema.")], [])  # a shape error would silence the rule
        for level in INVALID:
            with self.subTest(level=level):
                doc = cosmic_ray_spec(radiative_level=level)
                review = rms.draft(doc)
                self.assertEqual(codes(doc), sorted(base + [CODE]))
                self.assertEqual(review["verdict"], "needs-work")
                (defect,) = [d for d in review["defects"] if d["code"] == CODE]
                self.assertIn("radiative_level", json.dumps(defect))
                self.assertEqual(codes(doc, radiative_level_checks=False), base)
        found = rms.radiative_level_findings({"observable": {"radiative_level": "x"}})
        self.assertEqual([f[0] for f in found], ["error"])

    def test_valid_and_absent_levels(self):
        base = codes(cosmic_ray_spec())
        for level in LEVELS:
            self.assertEqual(codes(cosmic_ray_spec(radiative_level=level)), base, level)
        self.assertEqual(rms.radiative_level_findings({"observable": {}}), [])

    def test_markers_are_left_to_the_validator(self):
        base = codes(cosmic_ray_spec())
        for marker in ("unknown", "not-provided"):
            doc = cosmic_ray_spec(radiative_level=marker)
            doc["unresolved_inputs"] = [*(doc.get("unresolved_inputs") or []), "extension.observable.radiative_level"]
            self.assertEqual(codes(doc), sorted(base + ["measurement.input_unresolved"]), marker)

    def test_malformed_input(self):
        for level in (None, 1, True, ["born"], {"value": "born"}):
            self.assertNotIn(CODE, codes(cosmic_ray_spec(radiative_level=level)), level)
        for observable in (None, 3, "born", [], ["radiative_level"]):
            doc = cosmic_ray_spec()
            doc["extension"]["observable"] = observable
            self.assertNotIn(CODE, codes(doc), observable)
            self.assertEqual(rms.radiative_level_findings({"observable": observable}), [])
        for extension in (None, [], "born"):
            doc = cosmic_ray_spec()
            doc["extension"] = extension
            self.assertNotIn(CODE, codes(doc), extension)

    def test_existing_specs_are_unchanged(self):
        count = 0
        for path in sorted(ROOT.rglob("*.json")):
            if ".claude" in path.relative_to(ROOT).parts:
                continue
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if isinstance(doc, dict) and doc.get("artifact_type") == "measurement-spec":
                count += 1
                self.assertEqual(rms.draft(copy.deepcopy(doc)), rms.draft(doc, radiative_level_checks=False), path)
        self.assertGreater(count, 10)

    def test_the_comparison_gate_reads_the_level(self):
        """Contracts 3.38.0; tests/contracts/test_comparison.py tests the rule itself."""
        self.assertIn("`contracts/comparison/gate.py` refuses two stated levels that differ", PAGE)
        self.assertEqual(comparison_gate.RADIATIVE_LEVELS, LEVELS)

    def test_the_page_and_the_code_name_the_same_levels(self):
        table = re.findall(r"^\| `([a-z-]+)` \|", RAW_PAGE, re.M)
        self.assertEqual(tuple(table), LEVELS)
        self.assertEqual(rms.RADIATIVE_LEVELS, LEVELS)
        template = (SKILL / "assets" / "measurement_spec.template.md").read_text(encoding="utf-8")
        (row,) = [line for line in template.splitlines() if line.startswith("| `observable.radiative_level`")]
        for word in (*LEVELS, CODE):
            self.assertIn(f"`{word}`", row)


class CrossCheck(unittest.TestCase):
    def run_script(self, script, doc):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "spec.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            return subprocess.run([sys.executable, str(script), str(path)], capture_output=True, text=True,
                                  timeout=120)

    def test_dis_spec_passes_both(self):
        for level in LEVELS:
            for script in (CHECKER, REVIEW):
                run = self.run_script(script, dis_spec(radiative_level=level))
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_dis_spec_with_an_invalid_level(self):
        for level in ("leptonic", ""):
            run = self.run_script(REVIEW, dis_spec(radiative_level=level))
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertEqual([d["code"] for d in json.loads(run.stdout)["defects"]], [CODE])

    def test_fixture_keeps_its_result(self):
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(rms.draft(fixture), rms.draft(fixture, radiative_level_checks=False))
        self.assertEqual(self.run_script(CHECKER, fixture).returncode, 0)

    def test_json_examples_validate(self):
        examples = json_examples()
        self.assertEqual(len(examples), 1)
        for entry in examples:
            self.assertEqual(entry["category"], "radiative_correction")
        doc = dis_spec(radiative_level="born")
        report = rms.validate_artifact(doc, None, strict=True)
        self.assertEqual([(f.code, f.path) for f in report.findings if f.severity == "error"], [])

    def test_the_detector_page_agrees(self):
        """Factors per bin are in use, and the procedure is on this page and not in hep-theory."""
        page = " ".join((ROOT / "skills/hep-detector/references/dis-kinematic-reconstruction.md").read_text(
            encoding="utf-8").split())
        self.assertNotIn("rather than post-hoc", page)
        self.assertNotIn("computed in hep-theory", page)
        self.assertIn("do apply correction factors per bin, computed with such a generator", page)
        self.assertIn("hep-measurement/references/dis-measurements.md#the-radiative-correction-in-the-chain", page)

    def test_the_effect_enters_once(self):
        listed, entries = words(r"List `(\w+)` in `observable.included_corrections` and give (\w+) chain entry")
        self.assertEqual((listed, entries), ("radiative_correction", "no"))     # with an entry: the error below
        doc = dis_spec(radiative_level="born", included_corrections=["radiative_correction"])
        self.assertIn("measurement.correction_in_observable_and_chain", codes(doc))
        doc["extension"]["corrections"].pop()
        self.assertEqual(codes(doc), codes(dis_spec(radiative_level="born")))


class CrossSection(unittest.TestCase):
    def test_correction_chain_example(self):
        events, background, luminosity, generated, reconstructed = printed(
            r"(\d+) events, (\d+) background, (\d+) pb\^-1, "
            r"(\d+) radiative events generated in D and (\d+) reconstructed")
        factor, at_d = printed(r"The detector correction ([\d.]+) gives ([\d.]+) pb at D")
        born, radiative, ratio, result = printed(
            r"gives ([\d.]+) pb at Born level and ([\d.]+) pb at D, "
            r"so C_rad = ([\d.]+) and the Born cross section is ([\d.]+) pb")
        other, wrong_ratio, wrong, loss = printed(
            r"With sigma_rad = ([\d.]+) pb .*?the factor is ([\d.]+) and the result ([\d.]+) pb, ([\d.]+)% too low")
        self.assertEqual(reconstructed / generated, factor)
        measured = (events - background) / luminosity / factor
        self.assertTrue(digits(measured, at_d, 1))
        self.assertTrue(digits(born / radiative, ratio, 3))
        self.assertTrue(digits(measured * born / radiative, result, 1))
        self.assertTrue(digits(born / other, wrong_ratio, 3))
        self.assertTrue(digits(measured * born / other, wrong, 1))
        self.assertTrue(digits(100 * (1 - radiative / other), loss, 1))
        self.assertIn("`C_rad = sigma_Born / sigma_rad(D)`", PAGE)
        # back to the level with radiation
        verb, = words(r"The result (divided|multiplied) by C_rad is then the cross section at D")
        published = measured * born / radiative
        back = published / (born / radiative) if verb == "divided" else published * (born / radiative)
        self.assertAlmostEqual(back, measured, places=12)
        for page_ratio in (words(r"c_QED = (\w+)/(\w+) from Djangoh"), words(r"C_rad = (\w+)/(\w+) from RAPGAP")):
            self.assertIn(page_ratio, (("sigma_norad", "sigma_rad"), ("sigma_Born", "sigma_rad")))
        self.assertIn("Dividing by c_QED gives the radiative level", PAGE)

    def test_model_dependence_outside_the_window(self):
        """Truth without a window in D: the extrapolation cancels at Born level and returns when C_rad is undone."""
        effect, = words(r"cancels against C_rad if both use one generator, and undoing C_rad (\w+) it back")
        self.assertEqual(effect, "brings")
        born, inside, seen = 63.0, 60.0, 50.0
        results = []
        for outside in (3.0, 9.0):                  # two models of the radiation beyond the window
            at_d = seen * (inside + outside) / inside
            results.append((at_d, at_d * born / (inside + outside)))
        self.assertAlmostEqual(results[0][1], results[1][1], places=12)
        self.assertGreater(abs(results[1][0] - results[0][0]), 1.0)

    def test_reduced_cross_section(self):
        y_plus, factor = formula("Y_+"), formula("K", PAGE.replace("Y_+)`", "Y_p)`"))
        partons = {"representation": "xf",
                   "values": {"u": 0.6, "d": 0.35, "s": 0.1, "c": 0.05, "b": 0.01,
                              "ubar": 0.2, "dbar": 0.25, "sbar": 0.1, "cbar": 0.05, "bbar": 0.01}}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "partons.json"
            path.write_text(json.dumps(partons), encoding="utf-8")
            for x, q2 in ((0.01, 10.0), (0.1, 500.0), (0.4, 4000.0)):
                names = dict.fromkeys(("Z", "A", "E_lepton", "E_hadron", "gf", "ew_scheme", "sin2w", "mz", "mw",
                                       "ckm", "q2_min", "w2_min"))
                out = sf_lo.compute(types.SimpleNamespace(
                    **names, x=x, Q2=q2, s=20000.0, M=0.0, alpha=0.0073, alpha_label="fixed", lepton="e-",
                    bosons="gamma", polarization=0.0, partons=str(path), target="p", target_normalization="per-nucleon",
                    allow_nuclear_x=False, heavy_quark_scheme="none"))["outputs"]
                scale = factor(x=x, Q=math.sqrt(q2), alpha=0.0073, Y_p=y_plus(y=q2 / (x * 20000.0)))
                reduced = scale * out["d2sigma_dx_dQ2_GeV4"]
                self.assertLess(abs(reduced / out["sigma_r_NC"] - 1), 1e-9)
                self.assertLess(abs(reduced / out["F2"] - 1), 1e-9)

    def test_beam_energy_dependence_and_units(self):
        """What of sigma_r changes with s at fixed x and Q^2, with the bracket of hep-theory's page."""
        self.assertIn("What depends on the beam energies at fixed x and Q^2, through y = Q^2/(x s), is", PAGE)
        long_term, weak_term = words(r"is (\(y\^2/Y_\+\)) F_L and, with Z exchange, (\(Y_-/Y_\+\)) x F_3")
        x, q2, f2, fl, xf3 = 0.02, 200.0, 0.9, 0.15, 0.05
        scale = formula("K", PAGE.replace("Y_+)`", "Y_p)`"))

        def reduced(s, fl, xf3):
            y = q2 / (x * s)
            y_plus, y_minus = 1 + (1 - y) ** 2, 1 - (1 - y) ** 2
            cross = 2 * math.pi * 0.0073 ** 2 / (x * q2 ** 2) * (y_plus * f2 + y_minus * xf3 - y * y * fl)
            names = {"y": y, "Y_p": y_plus, "Y_m": y_minus}
            terms = [evaluate(text.replace("Y_+", "Y_p").replace("Y_-", "Y_m"), **names)
                     for text in (long_term, weak_term)]
            return scale(x=x, Q=math.sqrt(q2), alpha=0.0073, Y_p=y_plus) * cross, terms
        self.assertAlmostEqual(reduced(12000.0, 0, 0)[0], reduced(90000.0, 0, 0)[0], places=12)
        for s in (12000.0, 90000.0):
            value, (long_factor, weak_factor) = reduced(s, fl, xf3)
            self.assertAlmostEqual(value, f2 - long_factor * fl + weak_factor * xf3, places=12)
        self.assertGreater(abs(reduced(12000.0, fl, 0)[0] - reduced(90000.0, fl, 0)[0]), 1e-3)
        verb, factor = words(r"K is for a cross section in GeV\^-4: (\w+) one in pb/GeV\^2 by \(hbar c\)\^2 = "
                             r"([\d.e]+) GeV\^2 pb")
        self.assertEqual(verb, "divide")
        self.assertEqual(float(f"{constants.hbar_c_squared('GeV^2 mb').value * 1e9:.3e}"), float(factor))

    def test_bin_average(self):
        low, high, centre, excess = printed(
            r"bin from (\d+) to (\d+) GeV\^2, evaluated at (\d+) GeV\^2, it is ([\d.]+)% too high")
        steps = 20000
        width = (high - low) / steps
        mean = sum((low + (i + 0.5) * width) ** -2 for i in range(steps)) / steps
        self.assertTrue(digits(100 * (mean * centre ** 2 - 1), excess, 1))

    def test_per_nucleus(self):
        self.assertIn("per nucleus = A times per nucleon for d2sigma/dx_N dQ^2, and the nucleon luminosity is A times "
                      "the nucleus luminosity", PAGE)
        self.assertIn("d2sigma/dx_A dQ^2 has one more factor A", PAGE)
        mass_number = 12.0

        def per_nucleon(x):
            return x ** 0.3 * (1 - x) ** 3
        steps = 20000
        low, high = 0.1 / mass_number, 0.3 / mass_number     # the same bin in x_A
        in_x_n = sum(per_nucleon(0.1 + (i + 0.5) * 0.2 / steps) for i in range(steps)) * 0.2 / steps
        in_x_a = sum(mass_number * mass_number * per_nucleon(mass_number * (low + (i + 0.5) * (high - low) / steps))
                     for i in range(steps)) * (high - low) / steps
        self.assertAlmostEqual(in_x_a / (mass_number * in_x_n), 1.0, places=9)  # events per nucleus luminosity agree

    def test_wrong_charge_estimate(self):
        true_leptons = formula("S")
        for leptons, fakes, ratio, flip in itertools.product((500.0, 9000.0), (0.0, 80.0), (0.9, 1.03), (0.0, 0.02)):
            right, wrong = leptons * (1 - flip) + ratio * fakes, leptons * flip + fakes
            self.assertAlmostEqual(true_leptons(N_R=right, N_W=wrong, k=ratio, w=flip), leptons, places=6)
        right, wrong, ratio, plain, flip = printed(
            r"For N_R = (\d+), N_W = (\d+), k = ([\d.]+): S = ([\d.]+) with w = 0, and [\d.]+ with w = (0\.\d+)")
        with_flip, = printed(r"with w = 0, and ([\d.]+) with w")
        self.assertTrue(digits(true_leptons(N_R=right, N_W=wrong, k=ratio, w=0), plain, 1))
        self.assertTrue(digits(true_leptons(N_R=right, N_W=wrong, k=ratio, w=flip), with_flip, 1))

    def test_energy_balance(self):
        self.assertIn("the rest of the event has E - p_z = 2 y E_e", PAGE)
        self.assertIn("photon of energy E_g gives 2 (E_e - E_g)", PAGE)
        lepton, proton = 18.0, 275.0            # lepton along -z, hadron along +z, both massless
        contained, = words(r"`Sigma \+ Sigma_e`: ([\w ]+) \(E_e: lepton beam energy\) for a fully contained event")
        self.assertAlmostEqual((lepton + proton) - (proton - lepton), evaluate(contained, E_e=lepton))
        removed, kept = words(r"A lower limit of a fraction c of 2 E_e then removes photoproduction with y ([<>]) c, "
                              r"not that (\w+)\.")
        self.assertLess(2 * 0.1 * lepton, 0.5 * 2 * lepton)      # y = 0.1 is below the limit c = 0.5: removed
        self.assertEqual((removed, kept), ("<", "above"))
        for y in (0.1, 0.5, 0.9):
            scattered = (1 - y) * lepton        # collinear lepton at Q^2 = 0: y = 1 - E'/E
            rest = (lepton + proton - scattered) - (-lepton + proton + scattered)
            self.assertAlmostEqual(rest, 2 * y * lepton)
            photon = 0.2 * lepton
            self.assertAlmostEqual((lepton + proton - photon) - (-lepton + proton + photon), 2 * (lepton - photon))

    def test_limits_of_the_momentum_transfer(self):
        minimum, maximum = formula("Q2_min", QED), formula("Q2_max", QED)
        self.assertIn("from Q^2 to (xi/zeta) Q^2", QED)
        for x, y in ((0.001, 0.9), (0.1, 0.5), (0.5, 0.95)):
            low, high = math.inf, 0.0
            for i in range(1, 2001):
                fraction = i / 2000
                # the hadronic final state of the hard scattering needs 2 P.q' >= Q'^2: xi zeta >= 1 - y + xi x y
                if fraction > x * y:                                       # zeta scanned, smallest xi
                    xi = (1 - y) / (fraction - x * y)
                    if xi <= 1:
                        low = min(low, xi / fraction)
                zeta = (1 - y) / fraction + x * y                          # xi scanned, smallest zeta
                if zeta <= 1:
                    high = max(high, fraction / zeta)
            self.assertLess(abs(low / minimum(Q=1.0, x=x, y=y) - 1), 1e-3)
            self.assertLess(abs(high / maximum(Q=1.0, x=x, y=y) - 1), 1e-3)

    def test_direction_of_the_change_from_four_vectors(self):
        first, first_effect, second, second_effect = words(
            r"(\w+)-state radiation \(xi < 1\) (\w+) it; (\w+)-state radiation that is not merged with the lepton "
            r"\(zeta < 1\) (\w+) it", QED)
        self.assertEqual((first, second), ("Initial", "final"))

        def momentum_transfer(incoming, outgoing):
            difference = [a - b for a, b in zip(incoming, outgoing)]
            return sum(v * v for v in difference[1:]) - difference[0] ** 2
        beam, energy, angle = 18.0, 15.0, 2.6                  # beam along -z
        incoming = (beam, 0.0, 0.0, -beam)
        scattered = (energy, energy * math.sin(angle), 0.0, energy * math.cos(angle))
        for kept, vectors, effect in (
                # the photon takes 20%: the measurement uses the beam energy and the lepton without the photon
                (0.8, ([0.8 * v for v in incoming], scattered, incoming, scattered), first_effect),
                (1 / 0.8, (incoming, scattered, incoming, [0.8 * v for v in scattered]), second_effect)):
            true, seen = momentum_transfer(*vectors[:2]), momentum_transfer(*vectors[2:])
            self.assertAlmostEqual(true / seen, kept, places=12)
            self.assertEqual(effect, "raises" if true > seen else "lowers")
        self.assertIn("outside the measured range too, in particular below it", PAGE)

    def test_charge_dependence(self):
        verb, = words(r"The interference and two-photon terms (\w+) (?:their )?sign with the lepton charge", QED)
        for charge in (1, -1):
            one_photon, two_photon = charge, charge ** 2       # powers of the lepton charge in the amplitudes
            lepton_side, hadron_side = charge * charge, charge
            self.assertEqual(one_photon * two_photon, charge)
            self.assertEqual(lepton_side * hadron_side, charge)
        self.assertEqual(verb, "change")


def state_yields(p1, p2, single1, single2, double, luminosities):
    """Expected yields of the helicity states ++, +-, -+, -- for unit unpolarized cross section."""
    return {(i, j): luminosities[i, j] * (1 + i * p1 * single1 + j * p2 * single2 + i * j * p1 * p2 * double)
            for i in (1, -1) for j in (1, -1)}


def summed(states):
    return states[1, 1] + states[-1, -1], states[1, -1] + states[-1, 1]


def two_state(states, ratio, p1, p2):
    same, opposite = summed(states)
    return formula("A_LL", PAGE.replace("`A_LL = (sigma_same", "`"))(
        N_same=same, N_opposite=opposite, r=ratio, P_1=p1, P_2=p2)


EQUAL = dict.fromkeys(itertools.product((1, -1), repeat=2), 1.0)


class Asymmetry(unittest.TestCase):
    def test_the_two_errors_have_two_models(self):
        self.assertIn("as two sources, with their own [correlation models](systematics.md#a-correlation-model-for-"
                      "each-source): a scale shift changes sign with A_LL", PAGE)

    def test_definition(self):
        luminosities = {(1, 1): 1.2, (-1, -1): 1.2, (1, -1): 0.8, (-1, 1): 0.8}
        states = state_yields(0.6, 0.5, 0.03, -0.02, 0.2, luminosities)
        self.assertAlmostEqual(two_state(states, 1.5, 0.6, 0.5), 0.2, places=12)
        definition = formula("A_LL", PAGE.replace("`A_LL = (1/(P_1", "`"))
        same, opposite = summed(state_yields(1, 1, 0.03, -0.02, 0.2, EQUAL))
        self.assertAlmostEqual(definition(sigma_same=same, sigma_opposite=opposite), 0.2, places=12)

    def test_helicity_and_spin(self):
        relation, = words(r"For head-on beams equal helicities mean (\w+) spins")
        first, second = words(r'so A_LL above is the "(\w+) minus (\w+)" asymmetry of DIS')
        spin = {(helicity, direction): helicity * direction for helicity in (1, -1) for direction in (1, -1)}
        names = {1: "parallel", -1: "antiparallel"}
        for helicity in (1, -1):
            same = names[spin[helicity, 1] * spin[helicity, -1]]
            opposite = names[spin[helicity, 1] * spin[-helicity, -1]]
            self.assertEqual((relation, first, second), (same, same, opposite))

    def test_weight_of_a_period(self):
        text, = words(r"combine them, each with weight (.*?) times its yield")
        products = []
        for p1, p2, events in ((0.7, 0.6, 1e6), (0.4, 0.5, 3e6)):
            variance = 0.0
            for index in range(2):                             # Poisson yields, first-order propagation
                yields = [events / 2, events / 2]
                step = math.sqrt(yields[index]) * 1e-3
                shifted = list(yields)
                shifted[index] += step

                def asymmetry(pair):
                    return (pair[0] - pair[1]) / (pair[0] + pair[1]) / (p1 * p2)
                variance += ((asymmetry(shifted) - asymmetry(yields)) * 1e3) ** 2
            products.append(evaluate(text, P_1=p1, P_2=p2) * events * variance)
        self.assertAlmostEqual(products[0] / products[1], 1.0, places=5)

    def test_fixed_target_yield_asymmetry(self):
        text, = words(r"The yield asymmetry is (.*?) when A_2 is neglected")
        theory = (ROOT / "skills" / "hep-theory" / "references" / "polarized-dis.md").read_text(encoding="utf-8")
        right_side, = words(r"A_par = (D \(A_1 \+ eta A_2\)),", " ".join(theory.split()))
        names = {"D": 0.4, "A_1": 0.3}
        lepton_nucleon = evaluate(right_side, eta=0.1, A_2=0.0, **names)
        share, beam, target = 0.15, 0.8, 0.85
        same = share * (1 + beam * target * lepton_nucleon) + (1 - share)
        opposite = share * (1 - beam * target * lepton_nucleon) + (1 - share)
        self.assertAlmostEqual(evaluate(text, f=share, P_b=beam, P_t=target, **names),
                               (same - opposite) / (same + opposite), places=12)

    def test_relative_luminosity_shift(self):
        exact = formula("Delta A_LL", PAGE.replace("`Delta A_LL = [d_s", "`"))
        approximate = formula("|Delta A_LL|")
        self.assertIn("e^2 and |d| are both small against 1", PAGE)
        self.assertIn("`e = P_1 P_2 A_LL`", PAGE)
        p1, p2 = 0.6, 0.5
        for raw in (-0.9, -0.5, -0.1, 0.0, 0.01, 0.3, 0.9):
            for shift in (-0.1, -1e-3, 1e-3, 0.02, 0.1):
                same, opposite = 1 + raw, 1 - raw            # yields for r = 1

                def direct(r):
                    return (same - r * opposite) / (same + r * opposite) / (p1 * p2)
                difference = direct(1 + shift) - direct(1)
                printed_shift = exact(e=raw, d=shift, P_1=p1, P_2=p2)
                self.assertLess(abs(printed_shift / difference - 1), 1e-9)
                size = approximate(size=abs(shift), P_1=p1, P_2=p2)
                self.assertLess(abs(abs(difference) / size - 1), raw ** 2 + abs(shift) + 1e-12)
                self.assertLess(difference * shift, 0)

    def test_relative_luminosity_is_correlated(self):
        kind, = words(r"All bins that use the same r share it: a fully (\w+) offset")
        shifts = []
        for raw in (-0.02, 0.0, 0.05):                          # bins with different asymmetries, one error of r
            same, opposite = 1 + raw, 1 - raw
            shifts.append((same - 1.001 * opposite) / (same + 1.001 * opposite) - raw)
        for shift in shifts:
            self.assertLess(abs(shift / shifts[1] - 1), 0.01)
        self.assertEqual(kind, "correlated")

    def test_relative_luminosity_numbers(self):
        excess, small, factor, large = printed(
            r"is ([\d.]+)% too large at \|e\| = ([\d.]+) and a factor ([\d.]+) too large at \|e\| = ([\d.]+)\.")
        self.assertTrue(digits(100 * (1 / (1 - small ** 2) - 1), excess, 1))
        self.assertTrue(digits(1 / (1 - large ** 2), factor, 2))
        approximate = formula("|Delta A_LL|")
        p1, p2, relative, shift = printed(
            r"P_Y = ([\d.]+), P_B = ([\d.]+) and Delta r/r = ([\d.e-]+) it is ([\d.e-]+),")
        self.assertEqual(float(f"{approximate(size=relative, P_1=p1, P_2=p2):.1e}"), shift)
        relative, polarization, shift = printed(
            r"need r to about ([\d.e-]+): with both polarizations at ([\d.]+), a shift of ([\d.]+e-\d+)\.")
        self.assertEqual(float(f"{approximate(size=relative, P_1=polarization, P_2=polarization):.1e}"), shift)

    def test_monitor_with_an_asymmetry(self):
        factor = re.findall(r"wrong by the factor (\(1 \+ P_1 P_2 a\)/\(1 - P_1 P_2 a\)),", PAGE)
        self.assertEqual(len(factor), 1)
        measured = formula("A_measured")
        p1, p2 = 0.7, 0.6
        for signal, monitor in itertools.product((-0.4, 0.0, 0.1, 0.8), (-0.3, 0.01)):
            luminosities = {(1, 1): 1.1, (-1, -1): 0.9, (1, -1): 0.7, (-1, 1): 0.6}
            ratio = 2.0 / 1.3
            same, opposite = summed(state_yields(p1, p2, 0, 0, monitor, luminosities))
            raw = p1 * p2 * monitor
            self.assertAlmostEqual(same / opposite / ratio, (1 + raw) / (1 - raw), places=12)
            result = two_state(state_yields(p1, p2, 0, 0, signal, luminosities), same / opposite, p1, p2)
            self.assertAlmostEqual(result, measured(A_LL=signal, a=monitor, P_1=p1, P_2=p2), places=12)

    def test_single_spin_bias(self):
        bias = formula("Delta A_LL", PAGE.replace("`Delta A_LL = -(1", "`"))
        self.assertIn("d_s = (L++ - L--)/(L++ + L--) and d_o = (L+- - L-+)/(L+- + L-+)", PAGE)
        p1, p2, single1, single2 = 0.7, 0.5, 0.02, -0.01
        for d_s, d_o in ((0.05, 0.0), (0.0, 0.05), (0.03, -0.04)):
            luminosities = {(1, 1): 1 + d_s, (-1, -1): 1 - d_s, (1, -1): 1 + d_o, (-1, 1): 1 - d_o}
            for double in (0.0, 0.05):
                shift = two_state(state_yields(p1, p2, single1, single2, double, luminosities), 1.0, p1, p2) - double
                first = bias(d_s=d_s, d_o=d_o, P_1=p1, P_2=p2, A_1L=single1, A_2L=single2)
                self.assertGreater(abs(first), 1e-4)
                self.assertLess(abs(shift / first - 1), 0.05)   # second order: raw asymmetries of a few per cent

    def test_single_spin_asymmetry(self):
        single = formula("A", PAGE.replace("`A = (A_measured", "`"))
        for p_a, p_b, truth in ((0.36, -0.26, 0.4), (0.7, -0.7, -0.1), (0.7, 0.0, 0.3)):
            value = single(sigma_a=5 * (1 + p_a * truth), sigma_b=5 * (1 + p_b * truth), P_a=p_a, P_b=p_b)
            self.assertAlmostEqual(value, truth, places=12)

    def test_polarization_is_a_scale(self):
        self.assertIn("by the relative amount -Delta(P_1 P_2)/(P_1 P_2)", PAGE)
        for double in (0.0, 0.1, -0.3):
            states = state_yields(0.6, 0.5, 0, 0, double, EQUAL)
            shifted = two_state(states, 1.0, 0.6 * 1.001, 0.5)
            self.assertAlmostEqual(shifted - double, -0.001 * double, places=6)

    def test_dilution_and_background(self):
        pure = formula("A", PAGE.replace("`A = (sigma_a", "`"))
        share, signal, background = 0.7, 0.2, 0.05
        mixed = share * signal + (1 - share) * background
        self.assertAlmostEqual(pure(A_measured=mixed, f=share, A_B=background), signal, places=12)
        shifted = pure(A_measured=mixed, f=share, A_B=background - 0.01)
        self.assertIn("gives an offset (1 - f)/f times that error", PAGE)
        self.assertAlmostEqual(shifted - signal, (1 - share) / share * 0.01, places=12)

    def test_dilution_factor_is_no_mass_fraction(self):
        self.assertIn("each weighted with its cross section. It depends on x and Q^2, and is not the mass "
                      "fraction", PAGE)
        protons, carbon, ratio = 2.0, 1.0, 0.8           # CH2; neutron over proton cross section
        share = protons / (protons + carbon * (6 + 6 * ratio))
        self.assertGreater(abs(share - protons / 14.0), 0.01)

    def test_two_cells(self):
        ratio = formula("R")
        (source,) = re.findall(r"the raw asymmetry is `([^`]+)`", PAGE)
        for raw in (-0.2, 0.0, 0.05):
            cell_u, cell_d, flux_1, flux_2, drift = 0.8, 1.1, 1.0, 1.7, 1.3
            yields = {"N_u1": cell_u * flux_1 * (1 + raw), "N_d1": cell_d * flux_1 * (1 - raw),
                      "N_u2": cell_u * drift * flux_2 * (1 - raw), "N_d2": cell_d * drift * flux_2 * (1 + raw)}
            value = evaluate(source, R=ratio(**yields))
            self.assertAlmostEqual(value, raw, places=12)

    def test_radiative_asymmetry_numbers(self):
        radiative = formula("A_rad")
        total, split, common, stays = printed(
            r"with sigma = (\d+), Delta sigma = (\d+) and d_u = d_p = ([\d.]+) it stays ([\d.]+)%")
        tail, falls = printed(r"With T_u = (\d+) and T_p = 0 in the example the asymmetry falls to ([\d.]+)%")
        names = {"difference": split, "sigma": total, "d_p": common, "d_u": common, "T_p": 0}
        self.assertTrue(digits(100 * radiative(**names, T_u=0), stays, 1))
        self.assertAlmostEqual(radiative(**names, T_u=0), split / total, places=12)
        self.assertTrue(digits(100 * radiative(**names, T_u=tail), falls, 1))
        dilution, offset = words(r"A tail does not cancel\. (T_\w) acts as a dilution, (T_\w) as an offset")
        plain = {"sigma": total, "d_p": 0, "d_u": 0, "T_p": 0, "T_u": 0}
        self.assertEqual(radiative(difference=0, **{**plain, dilution: 10}), 0)    # no effect on a zero asymmetry
        self.assertLess(radiative(difference=split, **{**plain, dilution: 10}), split / total)
        self.assertGreater(radiative(difference=0, **{**plain, offset: 10}), 0)
        # from the two states: Born (total +- split)/2, corrected each with its own part, plus a tail of each state
        tails = (17.0, 13.0)
        plus = total / 2 * 1.2 + split / 2 * 1.1 + tails[0]
        minus = total / 2 * 1.2 - split / 2 * 1.1 + tails[1]
        value = radiative(difference=split, sigma=total, d_p=0.1, d_u=0.2, T_p=tails[0] - tails[1], T_u=sum(tails))
        self.assertAlmostEqual(value, (plus - minus) / (plus + minus), places=12)


if __name__ == "__main__":
    unittest.main()

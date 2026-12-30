"""Review rules on corrections[].extrapolation and systematics[].proposed_scheme (hep-measurement strengthening, WP-B), and
the statements of the correction-chain and systematics pages that can be computed. All specs are SYNTHETIC."""
import copy
import glob
import json
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "skills" / "hep-measurement" / "scripts"),
                str(ROOT / "skills" / "hep-statistics" / "scripts")]
import build_covariance  # noqa: E402
import review_measurement_spec as rms  # noqa: E402
try:
    import numpy as np
except ImportError:
    np = None

SKILL = ROOT / "skills" / "hep-measurement"
SPEC = SKILL / "assets" / "worked-spec.cosmic-ray.synthetic.json"
PARAMETER_VALUES = {"length": 1.5, "tau": 30, "rho": 0.4, "pivot": 20, "correlation": [[1, 0], [0, 1]]}


def extrapolation(**changes):
    out = {"variable": "rigidity", "fit_families": ["constant", "log-linear"], "validation_region": [100, 200],
           "start": 150, "max_range": 400, "basis": "synthetic"}
    out.update(changes)
    return {k: v for k, v in out.items() if v is not None}


def block(model, **changes):
    key = build_covariance.PARAM.get(model)
    return {"model": model, "basis": "synthetic", **({key: PARAMETER_VALUES[key]} if key else {}), **changes}


def spec(plan=None, scheme=None, unresolved=()):
    doc = json.loads(SPEC.read_text(encoding="utf-8"))
    if plan is not None:
        doc["extension"]["corrections"][-1]["extrapolation"] = plan
    if scheme is not None:
        doc["extension"]["systematics"][-1]["proposed_scheme"] = scheme
    doc["unresolved_inputs"] = list(doc.get("unresolved_inputs") or []) + list(unresolved)
    return doc


def codes(doc):
    review = rms.draft(doc)
    return sorted([d["code"] for d in review["defects"]] + [w["code"] for w in review["warnings"]]
                  + [u["code"] for u in review["unresolved"]])


class Rules(unittest.TestCase):
    def assert_adds(self, doc, expected):
        base = codes(spec())
        self.assertEqual([c for c in base if c.startswith("schema.")], [])  # a shape error would silence the rules
        self.assertEqual(codes(doc), sorted(base + expected))

    def test_extrapolation_range(self):
        self.assert_adds(spec(extrapolation()), [])
        for missing in ({"start": None}, {"max_range": None}, {"start": None, "max_range": None}):
            with self.subTest(missing=missing):
                self.assert_adds(spec(extrapolation(**missing)), ["sfextrap.range_undeclared"])
        found = rms.extrapolation_findings({"corrections": [{}, {"extrapolation": extrapolation(start=" ")}]})
        self.assertEqual([(f[0], f[2]) for f in found], [("error", "$.extension.corrections[1].extrapolation")])
        self.assertIn("start", found[0][3])
        self.assertNotIn("max_range", found[0][3])
        self.assertEqual(rms.extrapolation_findings({"corrections": [{"extrapolation": extrapolation(start=0)}]}), [])

    def test_extrapolation_marker_is_left_to_the_validator(self):
        where = len(spec()["extension"]["corrections"]) - 1
        for marker in ("unknown", "not-provided"):
            with self.subTest(marker=marker):
                self.assert_adds(spec(extrapolation(max_range=marker),
                                      unresolved=[f"extension.corrections[{where}].extrapolation.max_range"]),
                                 ["measurement.input_unresolved"])

    def test_valid_schemes(self):
        for model in build_covariance.MODELS:
            with self.subTest(model=model):
                self.assert_adds(spec(scheme=[block(model)]), [])
        self.assert_adds(spec(scheme=[block("full", variance_fraction=0.7), block("length", variance_fraction=0.3)]), [])
        self.assert_adds(spec(scheme="fully correlated"), [])

    def test_invalid_schemes(self):
        cases = {"unknown model": [block("gauss")], "no model": [{"basis": "synthetic"}],
                 "missing parameter": [{"model": "length"}], "foreign parameter": [block("full", rho=0.4)],
                 "parameter of another model": [{"model": "ar1", "length": 1.5}], "empty list": [],
                 "sum of fractions": [block("full", variance_fraction=0.7), block("ar1", variance_fraction=0.4)],
                 "one fraction missing": [block("full", variance_fraction=1), block("ar1")],
                 "no fractions": [block("full"), block("ar1")],
                 "negative fraction": [block("full", variance_fraction=1.5), block("ar1", variance_fraction=-0.5)],
                 "zero fraction": [block("full", variance_fraction=1), block("ar1", variance_fraction=0)],
                 "blank parameter": [block("length", length=" ")],
                 "single block below 1": [block("full", variance_fraction=0.5)]}
        for case, scheme in cases.items():
            with self.subTest(case=case):
                self.assert_adds(spec(scheme=scheme), ["covscheme.model_invalid"])
        found = rms.covariance_scheme_findings({"systematics": [{}, {"proposed_scheme": [block("gauss")]}]})
        self.assertEqual([(f[0], f[2]) for f in found], [("warning", "$.extension.systematics[1].proposed_scheme")])

    def test_scheme_marker_is_left_to_the_validator(self):
        self.assertEqual(rms.covariance_scheme_findings({"systematics": [{"proposed_scheme": [{"model": "unknown"}]}]}), [])
        blocks = [block("full", variance_fraction="unknown"), block("ar1", variance_fraction=0.4)]
        self.assertEqual(rms.covariance_scheme_findings({"systematics": [{"proposed_scheme": blocks}]}), [])

    def test_malformed_fields_do_not_crash(self):
        for value in (None, "text", 3, {}, [], [None], ["text"], [{}], [{"model": ["full"]}], [{"model": {}}]):
            with self.subTest(value=value):
                rms.draft(spec(value, value))
                rms.extrapolation_findings({"corrections": value})
                rms.covariance_scheme_findings({"systematics": value})

    def test_models_are_those_of_build_covariance(self):
        self.assertEqual(rms.COVARIANCE_MODELS, {m: build_covariance.PARAM.get(m) for m in build_covariance.MODELS})

    def test_existing_specs_unchanged(self):
        checked = 0
        for path in sorted(glob.glob(str(ROOT / "**" / "*.json"), recursive=True)):
            try:
                doc = json.loads(Path(path).read_text(encoding="utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            if isinstance(doc, dict) and doc.get("artifact_type") == "measurement-spec":
                checked += 1
                with self.subTest(spec=path):
                    self.assertEqual(rms.draft(copy.deepcopy(doc)), rms.draft(
                        copy.deepcopy(doc), extrapolation_checks=False, covariance_scheme_checks=False))
        self.assertGreater(checked, 3)


class Pages(unittest.TestCase):
    def setUp(self):
        self.chain = (SKILL / "references" / "correction-chain.md").read_text(encoding="utf-8")
        self.systematics = (SKILL / "references" / "systematics.md").read_text(encoding="utf-8")

    def test_documented_models(self):
        rows = re.findall(r"^\| (`[a-z0-9-]+`(?:, `[a-z0-9-]+`)*) \| (none|`[a-z]+`)", self.systematics, re.M)
        documented = {m: None if key == "none" else key.strip("`") for cell, key in rows for m in re.findall(r"`([^`]+)`", cell)}
        self.assertEqual(documented, rms.COVARIANCE_MODELS)

    def test_survival_in_a_ratio(self):
        first, second = math.exp(-0.10), math.exp(-0.15)
        u_first, u_second = 0.10 * 0.05, 0.15 * 0.10
        self.assertEqual((round(first, 3), round(second, 3), round(second / first, 3)), (0.905, 0.861, 0.951))
        self.assertEqual((round(100 * math.hypot(u_first, u_second), 2), round(100 * (u_second - u_first), 2)), (1.58, 1.0))
        page = re.sub(r"\s+", " ", self.chain)
        self.assertIn("P = 0.905 and 0.861, so the ratio of survival probabilities is 0.951", page)
        self.assertIn("u = 0.5% and 1.5%: 1.58% on the ratio if independent, 1.0% if fully correlated", page)

    def test_survival_cancellation_entry_validates(self):
        doc = spec()
        doc["extension"]["ratio"] = {"numerator": "synthetic antiparticle flux", "denominator": "synthetic particle flux",
                                     "cancellations": [{"effect": "survival", "treatment": "partial",
                                                        "correlation_model": "synthetic: common material budget",
                                                        "verification": "synthetic"}]}
        found = [f for f in rms.validate_artifact(doc, None, strict=True).findings if "ratio" in f.path]
        self.assertEqual(found, [])

    @unittest.skipIf(np is None, "NumPy is missing")
    def test_scale_shift_models(self):
        """With sigma = |delta| the proposed model of a scale shift has the covariance delta delta^T."""
        x = [10.0, 20.0, 40.0, 80.0]
        cases = (("full", [0.01, 0.02, 0.03, 0.05]), ("antisymmetric", [0.03, 0.01, -0.02, -0.04]),
                 ("matrix", [0.03, -0.01, -0.02, 0.04]), ("matrix", [0.03, 0.0, -0.02, 0.04]))
        for model, shift in cases:
            shift = np.array(shift)
            sign = np.where(shift >= 0, 1.0, -1.0)
            parameter = {"antisymmetric": {"pivot": 30.0}, "matrix": {"correlation": np.outer(sign, sign).tolist()}}.get(model, {})
            with self.subTest(model=model, shift=shift):
                built = build_covariance.build({"x": x, "sources": [
                    {"name": "scale", "model": model, "sigma": np.abs(shift).tolist(), **parameter}]})
                np.testing.assert_allclose(built["total"], np.outer(shift, shift), rtol=1e-12, atol=1e-20)

    @unittest.skipIf(np is None, "NumPy is missing")
    def test_scale_error_of_an_asymmetry(self):
        """The example of the page from a shifted scale; `full` has the wrong sign, the others are right."""
        page = " ".join((SKILL / "references" / "systematics.md").read_text(encoding="utf-8").split())
        (first, second, third, percent, right, wrong), = re.findall(
            r"A = \((-?[\d.]+), ([\d.]+), ([\d.]+)\) with a scale error of ([\d.]+)% has a covariance of (-[\d.e-]+) "
            r"between the first two bins; `full` gives \+([\d.]+e-\d+)", page)
        self.assertIn("`full` only if A has one sign in all bins, `antisymmetric` if it changes sign once, "
                      "else `matrix`", page)
        asymmetry, relative = np.array([float(first), float(second), float(third)]), float(percent) / 100
        raw, polarization, step = asymmetry * 0.5, 0.5, 1e-6
        shift = (raw / (polarization * (1 - step)) - asymmetry) / step * relative
        sign = np.where(shift >= 0, 1.0, -1.0)
        built = {model: np.array(build_covariance.build({"x": [1.0, 2.0, 4.0], "sources": [
            {"name": "polarization", "model": model, "sigma": np.abs(shift).tolist(), **parameter}]})["total"])
            for model, parameter in (("full", {}), ("antisymmetric", {"pivot": 1.5}),
                                     ("matrix", {"correlation": np.outer(sign, sign).tolist()}))}
        for model in ("antisymmetric", "matrix"):
            np.testing.assert_allclose(built[model], np.outer(shift, shift), rtol=1e-12)
            self.assertEqual(f"{built[model][0, 1]:.2e}", f"{float(right):.2e}")
        self.assertEqual(f"{built['full'][0, 1]:.2e}", f"{float(wrong):.2e}")


if __name__ == "__main__":
    unittest.main()

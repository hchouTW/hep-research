"""model-spec/1 in the contract (hep-statistics R1b, contracts 3.33.0; design R1a-design.md sections 3-5 and 8.6).

- Old outcomes kept: a card missing any required field gets schema.required at the same path with the same message
  in every contract version, never schema.any_of, and keeps its other findings (the card form is unchanged);
- the spec form: parameters and nll required; ensemble only when the model generates toys; poi and channels when it
  has samples;
- version gating: a model-spec field in an artifact older than 3.33.0 is stats.model_spec_version (also strict); from
  3.33.0 the capability stats:model-spec is expected (warning without it);
- one positive and one negative case per new code of section 5, and the publication gate's data-hash rule;
- model_card.py refuses a spec-form document without channels (exit-2 convention, CardRefused) instead of a KeyError.
All inputs SYNTHETIC.
"""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from contracts import CONTRACTS_VERSION, KNOWN_CAPABILITIES  # noqa: E402
from contracts.schema import Report, validate  # noqa: E402
from contracts.validate import (MODEL_SPEC_FROM, check_model_form, check_model_spec, publication_gate,  # noqa: E402
                                validate_artifact)

BASE = json.loads((ROOT / "contracts/fixtures/artifacts/valid/statres_frequentist.json").read_text())
PATH = "$.extension.likelihood.model_card"


def card():
    return {"poi": "mu", "ensemble": "conditional-fluctuated-aux",
            "channels": [{"name": "SR", "role": "signal-region", "observed": [17.0]}],
            "samples": [{"name": "signal", "channel": "SR", "yields": [5.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "bkg", "channel": "SR", "yields": [10.0],
                         "modifiers": [{"type": "constrained-normalization", "parameter": "lumi", "hi": 1.02, "lo": 0.98}]}],
            "constraints": [{"parameter": "lumi", "kind": "auxiliary-measurement", "aux_id": "lumi-run2", "form": "gaussian"}]}


def spec():
    return {"schema": "model-spec/1",
            "parameters": [{"name": "a", "role": "poi", "init": 1.0}, {"name": "b", "role": "poi", "init": 0.0}],
            "nll": {"family": "gaussian-chi2", "implementation": {"kind": "builtin", "ref": "gaussian-chi2/line"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln det C"], "data_sha256": "a" * 64}}


def result(model_card, cv=CONTRACTS_VERSION, caps=("stats:result-semantics", "stats:model-spec"), pois=None):
    d = copy.deepcopy(BASE)
    d["contract_version"] = d["versions"]["contracts"] = cv
    d["required_capabilities"] = list(caps)
    d["extension"]["likelihood"]["model_card"] = model_card
    if pois is not None:
        d["extension"]["parameters_of_interest"] = pois
    return d


def findings(doc, strict=False):
    return {(f.severity, f.path, f.code) for f in validate_artifact(doc, strict=strict).findings}


def codes(doc, strict=False):
    return {f.code for f in validate_artifact(doc, strict=strict).findings}


def standalone(doc):
    rep = Report()
    validate(doc, "statistical_model.json", report=rep)
    check_model_form(doc, rep, "$")
    if rep.ok:
        check_model_spec(doc, "frequentist", rep, "$")
    return {(f.severity, f.path, f.code) for f in rep.findings}


class Versions(unittest.TestCase):
    def test_version_and_capability(self):
        self.assertEqual(MODEL_SPEC_FROM, "3.33.0")
        self.assertIn("stats:model-spec", KNOWN_CAPABILITIES)
        self.assertGreaterEqual(tuple(map(int, CONTRACTS_VERSION.split("."))), (3, 33, 0))


class OldOutcomes(unittest.TestCase):
    def test_missing_fields_keep_schema_required(self):
        for cv in ("2.2.0", "3.30.0", "3.31.0", CONTRACTS_VERSION):
            for key in ("poi", "channels", "samples", "constraints", "ensemble"):
                c = card()
                del c[key]
                rep = validate_artifact(result(c, cv, ("stats:result-semantics",)))
                req = [f for f in rep.findings if f.code == "schema.required"]
                with self.subTest(cv=cv, key=key):
                    self.assertEqual([(f.severity, f.path, f.message) for f in req],
                                     [("error", f"{PATH}.{key}", f"missing required field '{key}'")])
                    self.assertNotIn("schema.any_of", {f.code for f in rep.findings})

    def test_valid_card_unchanged(self):
        for cv in ("2.2.0", "3.31.0", CONTRACTS_VERSION):
            doc = result(card(), cv, ("stats:result-semantics",))
            self.assertTrue(validate_artifact(doc).ok)
            self.assertNotIn("stats.model_spec_capability_not_declared", codes(doc))

    def test_existing_rules_still_fire(self):
        c = card()
        c["constraints"].append(dict(c["constraints"][0], parameter="lumi_cr"))
        self.assertIn("stats.duplicate_auxiliary", codes(result(c)))

    def test_standalone_card_form(self):
        c = card()
        del c["ensemble"]
        self.assertEqual(standalone(c), {("error", "$.ensemble", "schema.required")})


class SpecForm(unittest.TestCase):
    def test_spec_form_requirements(self):
        self.assertEqual(standalone(spec()), set())
        for key in ("parameters", "nll"):
            d = spec()
            del d[key]
            self.assertIn(("error", f"$.{key}", "schema.required"), standalone(d))
        d = spec()
        d["generator"] = {"provides": True, "kinds": ["plug-in"]}
        self.assertIn(("error", "$.ensemble", "schema.required"), standalone(d))
        d["ensemble"] = "plug-in"
        self.assertEqual(standalone(d), set())
        d = spec()
        d["samples"] = card()["samples"]
        got = standalone(d)
        self.assertIn(("error", "$.poi", "schema.required"), got)
        self.assertIn(("error", "$.channels", "schema.required"), got)

    def test_spec_form_in_a_current_result(self):
        doc = result(spec(), pois=["a", "b"])
        self.assertTrue(validate_artifact(doc).ok, sorted(codes(doc)))

    def test_version_gate(self):
        for cv in ("3.30.0", "3.31.0"):
            for strict in (False, True):
                self.assertIn("stats.model_spec_version", codes(result(spec(), cv, pois=["a", "b"]), strict=strict))
            c = card()
            c["parameters"] = [{"name": "mu", "role": "poi", "init": 1.0}, {"name": "lumi", "role": "nuisance", "init": 0.0}]
            self.assertIn("stats.model_spec_version", codes(result(c, cv)))
        self.assertNotIn("stats.model_spec_version", codes(result(spec(), pois=["a", "b"])))

    def test_capability_warning(self):
        doc = result(spec(), caps=("stats:result-semantics",), pois=["a", "b"])
        self.assertIn(("warning", "$.required_capabilities", "stats.model_spec_capability_not_declared"), findings(doc))
        self.assertNotIn("stats.model_spec_capability_not_declared", codes(result(spec(), pois=["a", "b"])))


class NewCodes(unittest.TestCase):
    """One negative (the code fires) and one positive (it does not) case per code."""

    def check(self, mutate, code, severity="error"):
        bad = spec()
        mutate(bad)
        got = standalone(bad)
        self.assertIn(code, {c for _, _, c in got}, f"{code} not raised: {got}")
        self.assertIn(severity, {s for s, _, c in got if c == code})
        self.assertNotIn(code, {c for _, _, c in standalone(spec())})

    def test_codes(self):
        def dup(d):
            d["parameters"].append(dict(d["parameters"][0]))

        def bounds(d):
            d["parameters"][0].update(lower=2.0, upper=1.0)

        def init_out(d):
            d["parameters"][0].update(lower=2.0)

        def unknown(d):
            d["properties"] = {"symmetries": [{"kind": "label-swap", "parameters": ["a", "zz"]}]}

        def cons_unknown(d):
            d["parameters"][1]["constraint"] = "nowhere"

        def cons_mismatch(d):
            d["constraints"] = [{"parameter": "a", "kind": "auxiliary-measurement", "aux_id": "m", "form": "gaussian"}]
            d["parameters"][1]["constraint"] = "m"
            d["parameters"][1]["role"] = "nuisance"

        def fixed(d):
            d["constraints"] = [{"parameter": "b", "kind": "auxiliary-measurement", "aux_id": "m", "form": "gaussian"}]
            d["parameters"][1].update(role="fixed", constraint="m")

        def boundary(d):
            d["properties"] = {"boundary_parameters": ["a"]}

        def user_form(d):
            d["constraints"] = [{"parameter": "b", "kind": "auxiliary-measurement", "aux_id": "m", "form": "user-supplied"}]

        def opaque(d):
            d["mode"] = "opaque"

        def dropped(d):
            d["nll"].pop("dropped_terms")

        def quadrature(d):
            d["nll"]["normalization"] = {"method": "quadrature"}

        for fn, code, sev in ((dup, "stats.model_parameter_duplicate", "error"),
                              (bounds, "stats.model_parameter_bounds", "error"),
                              (init_out, "stats.model_parameter_bounds", "error"),
                              (unknown, "stats.model_unknown_parameter", "error"),
                              (cons_unknown, "stats.model_constraint_unknown", "error"),
                              (cons_mismatch, "stats.model_constraint_parameter_mismatch", "error"),
                              (fixed, "stats.model_fixed_constrained", "error"),
                              (boundary, "stats.model_boundary_unbounded", "error"),
                              (user_form, "stats.model_user_constraint_not_executable", "error"),
                              (opaque, "stats.model_opaque_kind", "error"),
                              (dropped, "stats.model_dropped_terms_missing", "unresolved"),
                              (quadrature, "stats.model_normalization_error_missing", "unresolved")):
            with self.subTest(code=code, case=fn.__name__):
                self.check(fn, code, sev)

    def test_boundary_with_a_bound_passes(self):
        d = spec()
        d["parameters"][0]["lower"] = 0.0
        d["properties"] = {"boundary_parameters": ["a"]}
        self.assertEqual(standalone(d), set())

    def test_poi_role(self):
        c = card()
        c["parameters"] = [{"name": "mu", "role": "nuisance", "init": 1.0}, {"name": "lumi", "role": "nuisance", "init": 0.0}]
        self.assertIn("stats.model_poi_role", codes(result(c)))
        c["parameters"][0]["role"] = "poi"
        self.assertNotIn("stats.model_poi_role", codes(result(c, pois=["mu"])))
        self.assertIn("stats.model_poi_role", codes(result(spec(), pois=["a"])))   # parameters_of_interest differs
        self.assertNotIn("stats.model_poi_role", codes(result(spec(), pois=["b", "a"])))

    def test_unknown_parameter_in_a_card(self):
        c = card()
        c["parameters"] = [{"name": "mu", "role": "poi", "init": 1.0}]
        self.assertIn("stats.model_unknown_parameter", codes(result(c, pois=["mu"])))


class Gate(unittest.TestCase):
    def reasons(self, doc):
        return {r["code"] for r in publication_gate(doc)["reasons"]}

    def test_data_hash_required_for_spec_form(self):
        d = spec()
        d["nll"].pop("data_sha256")
        self.assertIn("stats.model_data_hash_missing", self.reasons(result(d, pois=["a", "b"])))
        self.assertNotIn("stats.model_data_hash_missing", self.reasons(result(spec(), pois=["a", "b"])))
        self.assertNotIn("stats.model_data_hash_missing", self.reasons(result(card())))


class ModelCardConverter(unittest.TestCase):
    def test_spec_form_refused_cleanly(self):
        sys.path.insert(0, str(ROOT / "adapters" / "pyhf-combine" / "assets"))
        import model_card as mc
        with self.assertRaises(mc.CardRefused):
            mc.to_pyhf(spec())
        bad = card()
        del bad["ensemble"]
        with self.assertRaises(mc.CardRefused) as cm:
            mc.check(bad)
        self.assertIn("schema.required", str(cm.exception))
        mc.check(card())


if __name__ == "__main__":
    unittest.main()

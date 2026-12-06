"""core/provider, cr-flux-fits plan r15 work package G3 (the core minor on top of CORE_VERSION 2.0.0, CV-G3 planned as the contracts minor after 3.29.0; numbers set at CP1): observable
semantics and axes, the want item isotopic-lis, the period grammar of phi_<period>_gv and charge_sign.

G3-3: a fraction is the bin-integrated e+/(e+ + e-): the SYNTHETIC lepton toy (tests/adapters/fixtures/cr_propagation/
g3/lepton_toy_provider.py) through the runner, positive (bin integrals, and bin-averaged fluxes) and negative (a
fraction at a representative energy, the bin average of the pointwise fraction; declared point or bin-averaged).
G3-4: a declaration that uses a new field gives bin_semantics, and a prediction that differs from it is refused; an
old-style declaration validates as before. G3-5: isotopic-lis is refused with unsupported-want by a provider that does
not list it (DRAGON2's declaration in adapter.json) and served by one that does; the period grammar admits the labels
in use and the renamed test labels and refuses 2013_pos, 2013pos and 2013_plus on the provider path (core) - the fit
paths are in tests/skills/hep_statistics/test_propagation_fit_g3.py. Schema and core agree on the new fields."""
from __future__ import annotations

import copy
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contracts.schema import validate  # noqa: E402
from contracts.vocab import Vocabulary  # noqa: E402
from core.provider import periods, protocol  # noqa: E402
from core.provider.entrypoint import respond  # noqa: E402
from core.provider.registry import REGISTRY_FORMAT  # noqa: E402
from core.provider.runner import ProviderRunner  # noqa: E402

G3 = ROOT / "tests" / "adapters" / "fixtures" / "cr_propagation" / "g3"
LABELS = json.loads((G3 / "period-labels.json").read_text(encoding="utf-8"))
TOY = G3 / "lepton_toy_provider.py"
TOY_DECL = json.loads((G3 / "lepton-toy-declaration.json").read_text(encoding="utf-8"))
AMS_DATASETS = ROOT / "profiles" / "experiments" / "ams-02" / "datasets"   # absent in the AMS-optional copy
ADAPTER = json.loads((ROOT / "adapters" / "cr-propagation" / "adapter.json").read_text(encoding="utf-8"))
FRACTION = "e+/(e++e-)"
FRACTION_TOLERANCE = 1e-12   # frozen G3-3: the fraction equals Int e+ / (Int e+ + Int e-) within 1e-12
BINS = [[1.0, 2.0], [2.0, 5.0], [5.0, 20.0], [20.0, 100.0], [100.0, 500.0]]
OLD_STYLE = {"id": "toy-linear", "entrypoint": "toy_provider.py", "protocol": "cr-provider/1", "version": "1.0.0",
             "domain": {"D0_cm2_s": {"min": 1e27, "max": 1e30}, "L_kpc": {"min": 1.0, "max": 20.0}},
             "axis_ranges": {"rigidity": {"min": 1.0, "max": 1000.0}},
             "observables": ["B/C"], "axes": ["rigidity"], "decomposable": True, "deterministic": True,
             "output_units": {"ratio": "1", "energy": "GV"}}


def decl_of(provider_id: str) -> dict:
    d = dict(next(x for x in ADAPTER["provider"] if x["id"] == provider_id))
    d.setdefault("version", ADAPTER["version"])
    return d


def schema_ok(value, name: str) -> bool:
    return validate(value, {"$ref": f"cr_provider.json#/$defs/{name}"}, Vocabulary()).ok


def toy_request(observables=("e+", "e-", FRACTION), bins=BINS, want=("lis",), points=None) -> dict:
    return {"protocol": "cr-provider/1", "provider": TOY_DECL["id"], "provider_version": TOY_DECL["version"],
            "points": points or [{"norm": 1.0}],
            "observables": [{"id": o, "axis": "energy", "unit": "GeV", "bins": bins} for o in observables],
            "want": list(want), "seed": None}


def registry(decl: dict) -> dict:
    return {"format": REGISTRY_FORMAT, "providers": [{"declaration": decl, "version": decl["version"],
                                                       "entrypoint_path": str(TOY), "component": "tests",
                                                       "user_supplied": False}]}


def exact_fraction(bins) -> list:
    """Int e+ / (Int e+ + Int e-) of the toy's power laws, written out here (not taken from the toy)."""
    def integral(a, g, lo, hi):
        return a * (lo ** (1 - g) - hi ** (1 - g)) / (g - 1)
    return [integral(0.1, 3.0, lo, hi) / (integral(0.1, 3.0, lo, hi) + integral(1.0, 3.3, lo, hi)) for lo, hi in bins]


def changed(base: dict, path: str, value) -> dict:
    out = copy.deepcopy(base)
    *keys, last = path.split(".")
    node = out
    for k in keys:
        node = node[k]
    if value is None:
        node.pop(last)
    else:
        node[last] = value
    return out


class PeriodGrammar(unittest.TestCase):
    def test_admitted_and_refused_labels(self):
        for label in LABELS["admitted"]:
            with self.subTest(label=label):
                self.assertIsNone(periods.period_label_problem(label, synthetic=False))
        for label in LABELS["admitted_synthetic_only"]:
            with self.subTest(label=label):
                self.assertIsNone(periods.period_label_problem(label, synthetic=True))
                self.assertIn("synthetic", periods.period_label_problem(label, synthetic=False))
        for label in LABELS["refused"] + [None, 2013]:
            with self.subTest(label=label):
                self.assertIsNotNone(periods.period_label_problem(label))
        for label in ("2013_pos", "2013pos", "2013_plus"):   # G3-5's named negatives
            self.assertIn(label, LABELS["refused"])
            self.assertIn("charge sign", periods.period_label_problem(label))

    def test_labels_in_use_are_admitted(self):
        """The label of USINE's declared modulation (phi_2011_2016_gv) passes the grammar."""
        for name in decl_of("usine")["modulation"]["parameters"]:
            self.assertIsNone(periods.period_label_problem(periods.modulation_period(name), synthetic=False), name)

    @unittest.skipUnless(AMS_DATASETS.is_dir(), "the AMS-02 profile is not in this copy")   # escalation 29
    def test_ams02_dataset_periods_are_admitted(self):
        """Every Bartels-rotation period of the AMS-02 dataset records passes the grammar."""
        seen = set()
        for path in sorted(AMS_DATASETS.glob("*.json")):
            text = path.read_text(encoding="utf-8")
            seen |= {m for m in __import__("re").findall(r'"period": "(br\d+)"', text)}
        self.assertTrue(seen)
        for label in sorted(seen):
            self.assertIsNone(periods.period_label_problem(label, synthetic=False), label)

    def test_renamed_test_labels(self):
        for old, renamed in LABELS["renamed_in_g3"].items():
            with self.subTest(old=old):
                self.assertIsNotNone(periods.period_label_problem(periods.modulation_period(old)))
                self.assertIsNone(periods.period_label_problem(periods.modulation_period(renamed)))

    def test_charge_sign(self):
        self.assertIsNone(periods.check_charge_sign("pos", "flux"))
        self.assertIsNone(periods.check_charge_sign(["neg", "pos"], "ratio"))
        self.assertIsNone(periods.check_charge_sign(["pos", "neg"], "fraction", 2))
        for value, quantity, n in (("plus", "flux", None), (["pos"], "flux", None), ("pos", "ratio", None),
                                   (["pos", "pos", "neg"], "ratio", None), (["pos"], "fraction", 2),
                                   (["pos", "neg", "neg"], "fraction", 2), ("pos", "differential-cross-section", None)):
            with self.subTest(value=value, quantity=quantity):
                self.assertIsNotNone(periods.check_charge_sign(value, quantity, n))


class PeriodsOnTheProviderPath(unittest.TestCase):
    """G3-5 on the provider path: a declaration or a point whose phi_<period>_gv fails the grammar is refused."""

    def test_declaration_with_a_charge_sign_period(self):
        usine = decl_of("usine")
        for label in ("2013_pos", "2013pos", "2013_plus"):
            name = f"phi_{label}_gv"
            bad = changed(usine, f"domain.{name}", {"min": 0.2, "max": 1.2})
            bad["modulation"]["parameters"] = usine["modulation"]["parameters"] + [name]
            with self.subTest(label=label):
                problems = protocol.check_declaration(bad)
                self.assertTrue([p for p in problems if "charge sign" in p], problems)
                self.assertFalse(schema_ok(bad, "declaration"))
        self.assertEqual(protocol.check_declaration(usine), [])

    def test_point_with_a_charge_sign_period(self):
        usine = decl_of("usine")
        req = {"protocol": "cr-provider/1", "provider": "usine", "provider_version": usine["version"],
               "observables": [{"id": "B/C", "axis": "rigidity", "unit": "GV", "bins": [[2.0, 5.0]]}], "want": ["lis"],
               "points": [{"delta": 0.5, "phi_2013_pos_gv": 0.5}, {"delta": 0.5, "phi_2013pos_gv": 0.5},
                          {"delta": 0.5, "phi_2013_plus_gv": 0.5}]}

        def never(*_):
            raise AssertionError("evaluated")
        out = respond(req, usine, never)
        self.assertEqual([r["reason"] for r in out["results"]], ["invalid-request"] * 3)
        self.assertTrue(all("charge sign" in r["detail"] for r in out["results"]))


class IsotopicLisWant(unittest.TestCase):
    def test_a_provider_without_it_refuses(self):
        """The emulator does not list isotopic-lis: unsupported-want, nothing evaluated (DRAGON2 serves it since
        cr-flux-fits N2, dragon2 0.4.0)."""
        for pid, obs in (("emulator", {"id": "B/C", "axis": "rigidity", "unit": "GV", "bins": [[2.0, 5.0]]}),):
            decl = decl_of(pid)
            req = {"protocol": "cr-provider/1", "provider": pid, "provider_version": decl["version"],
                   "points": [{"delta": 0.5}], "observables": [obs], "want": ["lis", "isotopic-lis"]}
            with self.subTest(provider=pid):
                self.assertNotIn("isotopic-lis", protocol.served_wants(decl))
                out = respond(req, decl, lambda *_: (_ for _ in ()).throw(AssertionError("evaluated")))
                self.assertEqual((out["status"], out["reason"]), ("failed", "unsupported-want"))
                self.assertIn("isotopic-lis", out["detail"])
                self.assertTrue(schema_ok(out, "response"))

    def test_usine_lists_it_and_a_modulated_point_cannot_ask(self):
        usine = decl_of("usine")
        self.assertIn("isotopic-lis", protocol.served_wants(usine))
        self.assertTrue(protocol.uses_new_fields(usine))
        req = {"protocol": "cr-provider/1", "provider": "usine", "provider_version": usine["version"],
               "points": [{"delta": 0.5}], "observables": [{"id": "B/C", "axis": "rigidity", "unit": "GV",
                                                            "bins": [[2.0, 5.0]]}], "want": ["isotopic-lis"]}
        self.assertEqual(protocol.request_refusal(req, usine)[0], None)
        reason, detail, _ = protocol.point_refusal({"delta": 0.5, "phi_2011_2016_gv": 0.7}, usine, False,
                                                   ["isotopic-lis"])
        self.assertEqual(reason, "invalid-request")
        self.assertIn("unmodulated", detail)
        self.assertEqual(protocol.point_refusal({"delta": 0.5, "phi_2011_2016_gv": 0.7}, usine, False, ["lis"])[0], None)
        self.assertTrue(schema_ok(req, "request"))

    def test_isotopic_lis_block(self):
        req = {"protocol": "cr-provider/1", "provider": "x", "provider_version": "1", "points": [{"a": 1.0}],
               "observables": [{"id": "B/C", "axis": "ekn", "unit": "GeV/n", "bins": [[1.0, 2.0]]}],
               "want": ["isotopic-lis"]}
        table = {"charge": 5, "mass_number": 11, "ekn": [0.5, 1.0, 3.0], "flux": [3.0, 2.0, 1.0]}
        block = {"variable": "kinetic_energy_per_nucleon", "unit": "GeV/n", "flux_unit": "[GeV/n m^{2} s sr]^{-1}",
                 "isotopes": {"11B": table, "12C": dict(table, charge=6, mass_number=12)},
                 "observables": [{"id": "B/C", "numerator": ["11B"], "denominator": ["12C"]}]}
        self.assertEqual(protocol._isotopic_lis_problems("r", block, req["observables"]), [])
        self.assertTrue(validate(block, {"$ref": "cr_provider.json#/$defs/isotopic_lis"}, Vocabulary()).ok)
        for path, value in (("unit", "GV"), ("isotopes.11B.ekn", [1.0, 0.5, 3.0]), ("isotopes.11B.charge", 0),
                            ("observables", [{"id": "B/C", "numerator": ["10B"], "denominator": ["12C"]}]),
                            ("observables", []), ("flux_unit", None)):
            with self.subTest(path=path):
                self.assertTrue(protocol._isotopic_lis_problems("r", changed(block, path, value), req["observables"]))


class DeclaredSemantics(unittest.TestCase):
    """G3-4 and the declaration rules of observable_semantics and wants; the schema agrees where it can state them."""

    def test_old_style_declaration_validates_as_before(self):
        self.assertEqual(protocol.check_declaration(OLD_STYLE), [])
        self.assertTrue(schema_ok(OLD_STYLE, "declaration"))
        self.assertFalse(protocol.uses_new_fields(OLD_STYLE))
        self.assertEqual(protocol.served_wants(OLD_STYLE), ["lis", "components"])
        for name in ("emulator",):
            self.assertEqual(protocol.check_declaration(decl_of(name)), [], name)
            self.assertFalse(protocol.uses_new_fields(decl_of(name)))

    def test_new_fields_need_bin_semantics(self):
        self.assertEqual(protocol.check_declaration(TOY_DECL), [])
        self.assertTrue(schema_ok(TOY_DECL, "declaration"))
        for obs in ("e+", FRACTION):
            bad = changed(TOY_DECL, f"observable_semantics.{obs}.bin_semantics", None)
            with self.subTest(observable=obs):
                self.assertTrue([p for p in protocol.check_declaration(bad) if "bin_semantics for every" in p])
        only_wants = dict(OLD_STYLE, decomposable=False, wants=["lis", "isotopic-lis"])
        self.assertTrue([p for p in protocol.check_declaration(only_wants) if "bin_semantics for every" in p])
        with_species_only = dict(OLD_STYLE, observable_semantics={"B/C": {"species": [{"name": "boron"},
                                                                                        {"name": "carbon"}]}})
        self.assertEqual(protocol.check_declaration(with_species_only), [])   # no new field: no requirement

    def test_bad_entries(self):
        cases = {
            "fraction at a point": changed(TOY_DECL, f"observable_semantics.{FRACTION}.bin_semantics", "point"),
            "fraction bin-averaged": changed(TOY_DECL, f"observable_semantics.{FRACTION}.bin_semantics", "bin-averaged"),
            "undeclared axis": changed(TOY_DECL, "observable_semantics.e+.axis", ["rigidity"]),
            "toa without a block": changed(TOY_DECL, "observable_semantics.e+.level", ["lis", "top-of-atmosphere"]),
            "unknown observable": changed(TOY_DECL, "observable_semantics.p", {"quantity": "flux"}),
            "unknown key": changed(TOY_DECL, "observable_semantics.e+.unit", "GeV"),
            "quantity": changed(TOY_DECL, "observable_semantics.e+.quantity", "spectrum"),
            "flux with two species": changed(TOY_DECL, "observable_semantics.e+.species",
                                             [{"name": "e+"}, {"name": "e-"}]),
            "charge sign": changed(TOY_DECL, "observable_semantics.e+.species", [{"name": "e+", "charge_sign": "+"}]),
            "wants without lis": changed(TOY_DECL, "wants", ["isotopic-lis"]),
            "wants components, not decomposable": changed(TOY_DECL, "wants", ["lis", "components"]),
            "wants unknown item": changed(TOY_DECL, "wants", ["lis", "modulated"]),
            "ratio at a point": dict(OLD_STYLE, observable_semantics={"B/C": {"quantity": "ratio",
                                                                              "bin_semantics": "point"}}),
        }
        schema_refuses = {"unknown key", "quantity", "charge sign", "wants unknown item"}
        for name, bad in cases.items():
            with self.subTest(case=name):
                self.assertTrue(protocol.check_declaration(bad), name)
                if name in schema_refuses:
                    self.assertFalse(schema_ok(bad, "declaration"), name)

    def test_axis_of_an_observable(self):
        decl = changed(TOY_DECL, "axes", ["energy", "rigidity"])
        req = toy_request(observables=("e+",))
        req["observables"][0].update(axis="rigidity", unit="GV")
        reason, detail, _ = protocol.request_refusal(req, decl)
        self.assertEqual(reason, "unsupported-observable")
        self.assertIn("served on the axes", detail)
        self.assertEqual(protocol.AXIS_UNITS["energy"], "GeV")
        self.assertEqual(protocol.check_request(toy_request()), [])
        self.assertTrue(schema_ok(toy_request(), "request"))


class FractionOfBinIntegrals(unittest.TestCase):
    """G3-3 through the runner (the toy runs as a subprocess)."""

    def run_toy(self, mode: str, decl: dict = TOY_DECL, bins=BINS) -> dict:
        with mock.patch.dict(os.environ, {"G3_TOY_MODE": mode}), ProviderRunner(registry(decl)) as runner:
            return runner.evaluate(toy_request(bins=bins))

    def test_positive_fixture(self):
        out = self.run_toy("ok")
        self.assertEqual(out["status"], "ok", json.dumps(out)[:600])
        preds = {p["observable"]["quantity"] if p["observable"]["quantity"] == "fraction" else p["observable"][
            "species"][0]["name"]: p for p in out["results"][0]["predictions"]}
        got = preds["fraction"]["values"]["values"]
        plus, minus = preds["e+"]["values"]["values"], preds["e-"]["values"]["values"]
        for g, e, p, m in zip(got, exact_fraction(BINS), plus, minus):
            self.assertLessEqual(abs(g / e - 1.0), FRACTION_TOLERANCE)
            self.assertLessEqual(abs(g / (p / (p + m)) - 1.0), FRACTION_TOLERANCE)
        self.assertTrue(schema_ok(out, "response"))

    def test_bin_averaged_fluxes_are_not_a_negative_case(self):
        decl = copy.deepcopy(TOY_DECL)
        for obs in ("e+", "e-"):
            decl["observable_semantics"][obs]["bin_semantics"] = "bin-averaged"
        out = self.run_toy("averaged", decl)
        self.assertEqual(out["status"], "ok", json.dumps(out)[:600])

    def test_negative_fixtures(self):
        for mode in ("representative", "pointwise"):
            with self.subTest(mode=mode):
                out = self.run_toy(mode)
                res = out["results"][0]
                self.assertEqual((out["status"], res["reason"]), ("failed", "invalid-response"))
                self.assertIn("never formed at a representative energy", res["detail"])
                self.assertNotIn("predictions", res)

    def test_negative_declarations(self):
        for sem in ("point", "bin-averaged"):
            bad = changed(TOY_DECL, f"observable_semantics.{FRACTION}.bin_semantics", sem)
            with self.subTest(bin_semantics=sem):
                self.assertTrue([p for p in protocol.check_declaration(bad) if "a fraction is the bin-integrated" in p])

    def test_a_prediction_that_differs_from_the_declaration(self):
        """The fluxes returned bin-averaged while declared bin-integrated: an invalid response (G3-4 mismatch)."""
        out = self.run_toy("averaged")
        res = out["results"][0]
        self.assertEqual(res["reason"], "invalid-response")
        self.assertIn("bin_semantics 'bin-averaged', declared 'bin-integrated'", res["detail"])

    def test_fraction_alone_is_not_compared(self):
        """Without its terms in the result there is nothing to compare: the declared semantics still hold."""
        with mock.patch.dict(os.environ, {"G3_TOY_MODE": "representative"}), ProviderRunner(registry(TOY_DECL)) as r:
            out = r.evaluate(toy_request(observables=(FRACTION,)))
        self.assertEqual(out["status"], "ok")


if __name__ == "__main__":
    unittest.main()

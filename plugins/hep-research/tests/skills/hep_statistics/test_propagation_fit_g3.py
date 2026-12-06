"""propagation_fit.py, cr-flux-fits plan r15 work package G3: the period grammar on the provider-side and fit-side
modulation paths (G3-5), charge_sign per term in a dataset entry, bin_semantics required on both sides when the
provider's declaration uses the G3 fields (G3-4), the energy axis, and a fraction of bin integrals as the P2 quantity.

Every refusal here happens before any provider evaluation (the closed-form provider of theory:cr-secondary-ratio is
registered but never asked for a point), so the module runs in seconds. The datasets are SYNTHETIC."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "propagation_fit.py"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(SCRIPT.parent))

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

PROVIDER = "cr-secondary-ratio-closed-form"
LABELS = json.loads((PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "g3" / "period-labels.json")
                    .read_text(encoding="utf-8"))
EDGES = [3.0, 10.0, 30.0, 100.0]


def record(status=("synthetic",), quantity="ratio", bin_semantics="bin-integrated", variable=("kinetic_energy_per_nucleon",
                                                                                              "GeV/n"), species=None):
    from contracts import CONTRACTS_VERSION
    values = [0.08, 0.05, 0.03]
    obs = {"quantity": quantity, "process": "SYNTHETIC B/C",
           "species": species or [{"name": "boron"}, {"name": "carbon"}],
           "variables": [{"name": variable[0], "unit": variable[1], "edges": EDGES}],
           "phase_space": {"definition": "SYNTHETIC", "fiducial": False}, "level": "crsr:local-interstellar",
           "normalization": {"kind": "exposure", "value": "not-applicable"}, "unit": "1",
           "conventions": {"energy_variable": "the ratio of the bin-integrated fluxes (r3 P2)"}}
    if bin_semantics is not None:
        obs["bin_semantics"] = bin_semantics
    return {"contract_version": CONTRACTS_VERSION, "artifact_id": "g3-synthetic", "artifact_type": "dataset-record",
            "objective": "SYNTHETIC dataset of the G3 tests", "bindings": {"experiments": [], "theory": []},
            "versions": {"plugin": "", "contracts": CONTRACTS_VERSION, "profiles": {}},
            "provenance": {"producer_skill": "hep-statistics", "created": "2026-11-23", "evidence_ids": []},
            "inputs": [], "outputs": [], "status": list(status), "unresolved_inputs": [],
            "extension": {"dataset_id": "synthetic:g3", "source_evidence_ids": [], "observable": obs,
                          "data": {"edges": EDGES, "values": values, "unit": "1",
                                   "uncertainties": [{"name": "statistical", "kind": "statistical",
                                                      "correlation": "uncorrelated",
                                                      "values": [0.05 * v for v in values]}]},
                          "covariance": {"status": "present"}, "status": "synthetic"}}


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class PropagationFitG3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.tmp.name)
        path = cls.work / "registry.json"
        proc = subprocess.run([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--write", str(path)],
                              capture_output=True, text=True, timeout=300)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        cls.registry = json.loads(path.read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def config(self, period=None, rec=None, **entry):
        ds = {"name": "set", "measurement": rec or record(), "observable": "B/C", **entry}
        if period is not None:
            ds["period"] = period
        return {"provider": {"id": PROVIDER, "version": "0.1.0"}, "datasets": [ds],
                "parameters": {"delta": {"start": 0.5}}, "fixed": {"D0_cm2_s": 3e28, "L_kpc": 4.0}}

    def registry_with_block(self, phi: str) -> dict:
        """The registry with the closed form given a modulation block for phi (a test double of a provider that
        modulates: the provider path)."""
        reg = copy.deepcopy(self.registry)
        item = next(i for i in reg["providers"] if i["declaration"]["id"] == PROVIDER)
        decl = item["declaration"]
        decl["domain"][phi] = {"min": 0.0, "max": 2.0}
        decl["modulation"] = {"model": "force-field", "implementation": "SYNTHETIC force field per isotope",
                              "parameters": [phi],
                              "conformance": {"reference_point": {"delta": 0.5, phi: 0.5},
                                              "observables": [{"id": "B/C", "axis": "ekn", "unit": "GeV/n",
                                                               "bins": [[3.0, 10.0]]}], "tolerance": 1e-3,
                                              "result": {"status": "passed", "max_relative_deviation": 1e-5,
                                                         "nodes_compared": 10, "isotopes": ["11B", "12C"],
                                                         "tool": "SYNTHETIC", "provider_version": item["version"]}}}
        return reg

    def refused(self, cfg, reg=None):
        import propagation_fit as pf
        with self.assertRaises((pf.FitRefused, pf.FitInputError)) as ctx:
            pf.run(cfg, self.work, reg or self.registry, cache_dir=self.work / "cache", max_evaluations=0)
        return ctx.exception

    # ------------------------------------------------------------------ G3-5 period grammar, both fit paths
    def test_refused_labels_on_the_fit_side_path(self):
        """The closed form has no modulation block: a period goes to the fit-side path, after the grammar."""
        for label in LABELS["refused"][:-1]:   # the empty label is no period at all for a dataset entry
            with self.subTest(label=label):
                exc = self.refused(self.config(label))
                self.assertEqual(getattr(exc, "reason", None), "invalid-period", str(exc))

    def test_refused_labels_on_the_provider_path(self):
        reg = self.registry_with_block("phi_2013_gv")
        for label in ("2013_pos", "2013pos", "2013_plus", "2013_neg"):
            with self.subTest(label=label):
                exc = self.refused(self.config(label), reg)
                self.assertEqual(getattr(exc, "reason", None), "invalid-period", str(exc))

    def test_admitted_labels_pass_the_grammar(self):
        """Admitted labels reach the path's own checks: fit-side, modulation-needs-isotopic-lis (G1 implements the
        path); provider-side, the phi must be stated (FitInputError naming it)."""
        import propagation_fit as pf
        for label in LABELS["admitted"] + LABELS["admitted_synthetic_only"]:
            with self.subTest(label=label, path="fit-side"):
                exc = self.refused(self.config(label))
                self.assertEqual(getattr(exc, "reason", None), "modulation-needs-isotopic-lis", str(exc))
            with self.subTest(label=label, path="provider"):
                exc = self.refused(self.config(label), self.registry_with_block(f"phi_{label}_gv"))
                self.assertIsInstance(exc, pf.FitInputError)
                self.assertIn(f"phi_{label}_gv", str(exc))

    def test_synthetic_label_needs_a_synthetic_dataset(self):
        exc = self.refused(self.config("p1", rec=record(status=("preliminary",))))
        self.assertEqual(getattr(exc, "reason", None), "invalid-period")
        self.assertIn("synthetic", str(exc))

    def test_cli_reports_invalid_period(self):
        path = self.work / "cfg.json"
        path.write_text(json.dumps(self.config("2013_pos")))
        reg = self.work / "registry.json"
        proc = subprocess.run([sys.executable, str(SCRIPT), "fit", "--input", str(path), "--provider-registry",
                               str(reg), "--cache-dir", str(self.work / "cache")], capture_output=True, text=True,
                              timeout=300)
        out = json.loads(proc.stdout)
        self.assertEqual((proc.returncode, out["status"], out["reason"]), (1, "failed", "invalid-period"))

    # ------------------------------------------------------------------ charge_sign
    def test_charge_sign_per_term(self):
        import propagation_fit as pf
        ds = pf.Dataset("d", record(), "B/C", self.work, charge_sign=["pos", "pos"])
        self.assertEqual(ds.charge_sign, ["pos", "pos"])
        flux = record(quantity="flux", species=[{"name": "e+", "charge_sign": "pos"}])
        self.assertEqual(pf.Dataset("f", flux, "e+", self.work, charge_sign="pos").charge_sign, "pos")
        for bad, rec in ((["pos"], record()), ("pos", record()), (["pos", "plus"], record()), (["pos"], flux),
                         ("neg", record(quantity="differential-cross-section"))):
            with self.subTest(charge_sign=bad):
                with self.assertRaises(pf.FitInputError):
                    pf.Dataset("d", rec, "B/C", self.work, charge_sign=bad)
        exc = self.refused(self.config(charge_sign="pos"))
        self.assertIsInstance(exc, pf.FitInputError)
        self.assertIn("charge_sign", str(exc))

    # ------------------------------------------------------------------ G3-4 bin_semantics on both sides
    def test_bin_semantics_on_both_sides_with_new_fields(self):
        import propagation_fit as pf
        from core.provider.registry import parse_registry
        entry = parse_registry(self.registry)["usine"]
        pred = {"observable": dict(record()["extension"]["observable"], bin_semantics="bin-averaged")}
        ds = pf.Dataset("d", record(bin_semantics=None), "B/C", self.work)
        with self.assertRaises(pf.FitRefused) as ctx:
            pf._gate(ds, pred, ["synthetic"], {}, entry, [], (), True)
        self.assertEqual(ctx.exception.reason, "bin-semantics-missing")
        no_sem = {"observable": {k: v for k, v in pred["observable"].items() if k != "bin_semantics"}}
        with self.assertRaises(pf.FitRefused) as ctx:
            pf._gate(pf.Dataset("d", record(), "B/C", self.work), no_sem, ["synthetic"], {}, entry, [], (), True)
        self.assertEqual(ctx.exception.reason, "bin-semantics-missing")
        # without the new fields both missing compare equal, as before G3 (G3-4's old-style case)
        self.assertTrue(pf._gate(ds, no_sem, ["synthetic"], {}, entry, [], (), False)["comparable"])

    # ------------------------------------------------------------------ axes and fractions
    def test_energy_axis_and_fraction_meaning(self):
        import propagation_fit as pf
        rec = record(quantity="fraction", variable=("energy", "GeV"),
                     species=[{"name": "e+", "charge_sign": "pos"}, {"name": "e-", "charge_sign": "neg"}])
        ds = pf.Dataset("frac", rec, "e+/(e++e-)", self.work, charge_sign=["pos", "neg"])
        self.assertEqual((ds.axis, ds.unit), ("energy", "GeV"))
        obs = rec["extension"]["observable"]
        self.assertEqual(pf.binning_meaning(obs)[0], "fraction of bin integrals (P2, G3)")
        for sem in ("bin-averaged", "point"):
            self.assertEqual(pf.binning_meaning(dict(obs, bin_semantics=sem))[0], sem)


if __name__ == "__main__":
    unittest.main()

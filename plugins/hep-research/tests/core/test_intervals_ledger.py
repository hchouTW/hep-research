"""core/stats/intervals.py (hep-statistics INF-1), section 7.1 part 4: label and ledger propagation.

The CLI output of the engine goes through skills/hep-statistics/scripts/result_artifact.py (build) into a
statistical-result artifact and through contracts.validate.publication_gate; the tests check that the assumption ledger
arrives unchanged in extension.assumption_ledger, that the gate's ledger_summary lists the items that are not a plain
pass (a method switch, a calibrated obligation, a not-checked item), and that extension_components and
component_label (R8) take effect: builtin components (feldman-cousins ordering, q-tilde-mu statistic) leave no
component label; a user ordering without closure evidence carries component-unclosed into the artifact status and the
gate reason gate.component_unclosed. Paths: neyman (exact Feldman-Cousins, single count), cls (asymptotic, one
Gaussian-constrained nuisance), profile at a boundary routed to the exact Neyman construction, neyman with a user
ordering (--extension-registry --allow-plugin), whose exact-path calibration has no zero toy count. The CLI runs
in-process (main). All inputs SYNTHETIC.
Follow-up FIX-INF1-LEDGER (gate 2), docs/dev/hep-statistics-plan/INF-1.md.
"""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from contracts.validate import publication_gate, validate_artifact  # noqa: E402
from core.stats import intervals as iv  # noqa: E402

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
USER_DECL = ROOT / "tests" / "core" / "data" / "extension_points" / "components.json"
NLL = {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
       "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}


def count_card(n, b):
    return {"schema": "model-spec/1", "poi": "mu", "ensemble": "plug-in",
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "s", "channel": "c", "yields": [1.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": [b], "modifiers": []}],
            "constraints": [], "parameters": [{"name": "mu", "role": "poi", "init": 1.0, "lower": 0.0}], "nll": NLL}


def nuisance_card(n, s, b, width):
    return {"schema": "model-spec/1", "poi": "mu", "ensemble": "conditional-fluctuated-aux",
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "s", "channel": "c", "yields": [s], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": [b],
                         "modifiers": [{"type": "constrained-normalization", "parameter": "bn"}]}],
            "constraints": [{"parameter": "bn", "form": "gaussian", "width": width}],
            "parameters": [{"name": "mu", "role": "poi", "init": 1.0, "lower": 0.0},
                           {"name": "bn", "role": "nuisance", "init": 0.0}], "nll": NLL}


def load_result_artifact():
    spec = importlib.util.spec_from_file_location("inf1_result_artifact", SCRIPTS / "result_artifact.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class LabelAndLedgerPropagation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ra = load_result_artifact()

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)

    def cli(self, op, card, *extra):
        p = Path(self._td.name) / "m.json"
        p.write_text(json.dumps(card), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = iv.main([op, "--model", str(p), *extra])
        return code, json.loads(buf.getvalue())

    def artifact(self, out, construction, statistic):
        a = SimpleNamespace(paradigm="frequentist", construction=construction, test_statistic=statistic,
                            coverage_check="not-checked", coverage_method="not studied (INF-1 ledger probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="inf1-ledger",
                            objective="INF-1", created="2026-12-09")
        return self.ra.build(out, a, None)

    def carried(self, out, art):
        """The ledger arrives unchanged; the gate summary holds exactly the items that are not a plain pass (R6a-design
        8.2: a plain pass has no override, is not optional and does not ask for the summary)."""
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        gate = publication_gate(art)
        summary = {(i["source"], i["name"]): i for i in gate["ledger_summary"]}
        plain = {(i["source"], i["name"]) for i in out["assumption_ledger"]
                 if i["result"] == "pass" and i["action"] == "none" and not isinstance(i.get("override"), dict)
                 and not i.get("summary") and not i.get("optional")}
        self.assertEqual(set(summary), {(i["source"], i["name"]) for i in out["assumption_ledger"]} - plain)
        return gate, summary

    def test_feldman_cousins_exact_neyman(self):
        code, out = self.cli("neyman", count_card(4, 3.0), "--cl", "0.9")
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertEqual([(r["point"], r["id"], r["origin"], r["closure"]) for r in out["extension_components"]],
                         [("ordering", "feldman-cousins", "builtin", "builtin")])
        self.assertNotIn("component_label", out)
        art = self.artifact(out, "neyman", "feldman-cousins-ordering")
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        self.assertNotIn("component-unclosed", art["status"])
        gate, summary = self.carried(out, art)
        self.assertNotIn(("applicability:general-neyman", "exact-enumeration-range"), summary)   # a plain pass
        self.assertEqual(summary[("model-spec", "model-analytic-gradient")]["result"], "not-checked")
        self.assertNotIn("gate.component_unclosed", {r["code"] for r in gate["reasons"]})

    def test_asymptotic_cls_with_a_nuisance(self):
        code, out = self.cli("cls", nuisance_card(60, 20.0, 40.0, 0.1))
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertEqual([(r["point"], r["id"], r["closure"]) for r in out["extension_components"]],
                         [("test-statistic", "q-tilde-mu", "builtin")])
        art = self.artifact(out, "cls", "q_mu_tilde")
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        gate, summary = self.carried(out, art)
        self.assertEqual(summary[("shared:flip-flopping", "flip-flopping")]["result"], "not-checked")
        self.assertNotIn(("applicability:test-statistic_q-tilde-mu", "asymptotic-counts"), summary)

    def test_boundary_route_reaches_the_gate_summary(self):
        # mu-hat on the bound mu >= 0: the profile interval is routed to the exact Neyman construction
        code, out = self.cli("profile", count_card(1, 3.0))
        self.assertEqual((code, out["method_switched_from"]), (0, "profile"), out)
        art = self.artifact(out, "neyman", "feldman-cousins-ordering")
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        gate, summary = self.carried(out, art)
        self.assertEqual(summary[("applicability:general-profile", "regular-mle")]["action"], "method-switched")
        self.assertTrue(summary[("applicability:general-profile", "boundary-minimum")].get("summary"))  # asks for it
        self.assertEqual([r["id"] for r in out["extension_components"]], ["feldman-cousins"])

    def test_user_ordering_carries_component_unclosed(self):
        code, out = self.cli("neyman", count_card(4, 3.0), "--cl", "0.9", "--ordering", "probability",
                             "--extension-registry", str(USER_DECL), "--allow-plugin")
        self.assertEqual(code, 0, out)
        self.assertEqual([(r["point"], r["id"], r["origin"], r["closure"]) for r in out["extension_components"]],
                         [("ordering", "probability", "user", "missing")])
        self.assertEqual(out["component_label"], "component-unclosed")
        art = self.artifact(out, "neyman", "user-ordering")
        self.assertIn("component-unclosed", art["status"])
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        gate, summary = self.carried(out, art)
        self.assertEqual(summary[("applicability:ordering_probability", "coverage-toys")]["action"], "calibrated")
        self.assertIn("gate.component_unclosed", {r["code"] for r in gate["reasons"]})
        self.assertEqual(gate["status"], "unresolved", gate["reasons"])

    def test_exact_user_ordering_calibration_has_no_zero_toy_count(self):
        """The exact path runs no toys: coverage-toys carries no n_toys (the schema requires n_toys >= 1 when present;
        FIX-INF1-LEDGER, option (a)); the other calibration fields stay."""
        code, out = self.cli("neyman", count_card(4, 3.0), "--cl", "0.9", "--ordering", "probability",
                             "--extension-registry", str(USER_DECL), "--allow-plugin")
        self.assertEqual(code, 0, out)
        item = {i["name"]: i for i in out["assumption_ledger"]}["coverage-toys"]
        self.assertNotIn("n_toys", item["calibration"])
        self.assertEqual(item["calibration"]["method"], "exact acceptance probability")
        self.assertTrue(item["calibration"]["verdict"].startswith("min acceptance probability"))
        self.assertEqual(item["action"], "calibrated")


if __name__ == "__main__":
    unittest.main()

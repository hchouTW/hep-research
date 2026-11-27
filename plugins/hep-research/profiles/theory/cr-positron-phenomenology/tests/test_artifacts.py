"""theory:cr-positron-phenomenology artifacts: the theory-spec and the start-point prediction validate and are
current; the prediction is comparable with the positron flux record through the one declared level identification
(skipped without the experiment profile); the published point describes the published table to 15% (or two statistical errors) per bin."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT.parents[2]
SPEC = ROOT / "derivations" / "theory-spec.json"
PRED = ROOT / "predictions" / "start-point.prediction.json"
RECORD = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets" / "positron-flux-2019-v2.json"
PLAN = {"transformations": [{"kind": "level-identification", "from": "top-of-atmosphere",
                             "to": "crflux:top-of-instrument", "owner": "hep-theory",
                             "justification": "an instrument in orbit, outside the atmosphere"}],
        "mappings": [], "measurement_conditions": None}

try:
    import numpy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False


class Artifacts(unittest.TestCase):
    def test_artifacts_validate(self):
        for path in (SPEC, PRED):
            with self.subTest(path=path.name):
                cp = subprocess.run([sys.executable, str(PLUGIN / "contracts" / "validate.py"), str(path)],
                                    capture_output=True, text=True, timeout=120)
                self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
                self.assertEqual(json.loads(cp.stdout)["findings"], [])

    @unittest.skipUnless(HAVE, "NumPy needed")
    def test_artifacts_are_current(self):
        cp = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_artifacts.py"), "--check"],
                            capture_output=True, text=True, timeout=120)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)

    def test_labels_and_bindings(self):
        for path in (SPEC, PRED):
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(doc["bindings"]["experiments"], [])
            self.assertNotIn("observed", doc["status"])
        pred = json.loads(PRED.read_text(encoding="utf-8"))["extension"]
        self.assertEqual(pred["observable"]["level"], "top-of-atmosphere")
        self.assertEqual(pred["observable"]["bin_semantics"], "bin-averaged")
        self.assertEqual(list(pred["parameter_point"]), ["C_d", "gamma_d", "C_s", "gamma_s", "ehat_shift_gev",
                                                         "inv_E_s_per_gev"])

    @unittest.skipUnless(RECORD.is_file(), "the experiment profile's positron record is not installed")
    def test_gate_with_the_declared_level_identification(self):
        pred = json.loads(PRED.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            res = {}
            for name, plan in (("with", dict(PLAN, measurement_conditions=pred["extension"]["parameter_point"])),
                               ("without", {"transformations": [], "mappings": [],
                                            "measurement_conditions": pred["extension"]["parameter_point"]})):
                p = Path(td) / f"{name}.json"
                p.write_text(json.dumps(plan), encoding="utf-8")
                cp = subprocess.run([sys.executable, str(PLUGIN / "contracts" / "comparison" / "gate.py"), str(PRED),
                                     str(RECORD), "--plan", str(p)], capture_output=True, text=True, timeout=120)
                res[name] = (cp.returncode, json.loads(cp.stdout))
        self.assertEqual(res["with"][0], 0, res["with"][1].get("mismatches"))
        self.assertEqual(res["with"][1]["status"], "comparable")
        self.assertEqual(res["without"][0], 1)
        self.assertEqual([m["field"] for m in res["without"][1]["mismatches"]], ["level"])

    @unittest.skipUnless(RECORD.is_file(), "the experiment profile's positron record is not installed")
    def test_published_point_describes_the_published_table(self):
        pred = json.loads(PRED.read_text(encoding="utf-8"))["extension"]["values"]
        table = json.loads(RECORD.read_text(encoding="utf-8"))["extension"]["data"]
        self.assertEqual(pred["edges"], table["edges"])
        stat = table["uncertainties"][0]
        self.assertEqual(stat["name"], "statistical")
        for p, d, e in zip(pred["values"], table["values"], stat["values"]):
            self.assertLess(abs(p / d - 1), max(0.15, 2 * e / d))


if __name__ == "__main__":
    unittest.main()

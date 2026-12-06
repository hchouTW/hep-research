"""H-XPLAT: the hep-detector tools whose stdout evaluate_design.py stores (outputs/*.json, hashed in output_hashes)
round every float to 12 significant digits under HEP_RESEARCH_REPRODUCIBLE=1 and leave it at full precision
otherwise; evaluate_design.py's run records name no host under the switch (core/repro.py)."""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from core import repro  # noqa: E402

SCRIPTS = ROOT / "skills" / "hep-detector" / "scripts"
ASSETS = ROOT / "skills" / "hep-detector" / "assets"
SCALE_MODEL = {"variable": "rigidity", "unit": "GV", "edges": [1.0, 2.0, 5.0, 10.0, 50.0, 100.0],
               "components": [{"name": "positive", "charge_sign": 1,
                               "spectrum": {"kind": "power-law", "index": 2.7, "norm": 1.0}},
                              {"name": "negative", "charge_sign": -1,
                               "spectrum": {"kind": "power-law", "index": 2.9, "norm": 1e-4}}],
               "ratio": {"numerator": "negative", "denominator": "positive"}}


def floats(node):
    if isinstance(node, float):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from floats(v)
    elif isinstance(node, list):
        for v in node:
            yield from floats(v)


def run(script: str, args: list, switch: bool) -> dict:
    env = {k: v for k, v in os.environ.items() if k != repro.VARIABLE}
    if switch:
        env[repro.VARIABLE] = "1"
    p = subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True,
                       env=env, timeout=300)
    return json.loads(p.stdout)


class ToolsRoundUnderTheSwitch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        scratch = Path(cls.scratch.name)
        (scratch / "model.json").write_text(json.dumps(SCALE_MODEL), encoding="utf-8")
        cls.cases = {
            "tracker_resolution.py": ["momentum", "--positions-m", 0, 0.37, 1.1, 2.0, "--point-resolution-um", 10,
                                      "--field-tesla", 0.14, "--x-over-x0", 0.08, "--charge", 1, "--mass-gev",
                                      0.938272, "--pt", 7.3, 1000],
            "charge_confusion_rate.py": ["gaussian-core", "--edges", 1000.0, 2000.0, "--sigma-inv-r",
                                         0.00043942516868300004],
            "design_estimates.py": ["budget-sum", "--estimates", 1.1, 2.3, 0.7, "--uncertainties", 0.13, 0.21, 0.07,
                                    "--rule", "quadrature"],
            "calorimeter_resolution.py": ["--evaluate", "--stochastic", 0.103, "--noise", 0.031, "--constant", 0.0071,
                                          "--energy", 7.7],
            "multiple_scattering.py": [ASSETS / "detector-stack.example.json", "--rigidity", 100],
            "cherenkov_angle.py": ["--index", 1.05, "--species", "pi", "K", "--momentum", 10],
            "pid_separation_power.py": ["--mode", "tof", "--species", "pi", "K", "--momentum", 2.0, "--path", 1.2,
                                        "--time-resolution", 60],
            "propagate_scale_distortion.py": ["response", scratch / "model.json", "--mode", "inverse-offset", "--delta",
                                              3.7e-4],
            "toy_spectrometer.py": ["resolution", ASSETS / "toy-spectrometer.fictional.json", "--species", "p",
                                    "--rigidity", 3.3, 77, 1000],
        }
        cls.normal, cls.reproducible = {}, {}
        for script, args in cls.cases.items():
            cls.normal[script] = run(script, args, switch=False)
            cls.reproducible[script] = run(script, args, switch=True)

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    def test_every_case_runs(self):
        for script in self.cases:
            with self.subTest(script=script):
                self.assertNotIn(self.normal[script].get("status"), ("rejected", "failed"), self.normal[script])
                self.assertTrue(list(floats(self.normal[script])), script)

    def test_reproducible_floats_have_twelve_significant_digits(self):
        for script, doc in self.reproducible.items():
            with self.subTest(script=script):
                for x in floats(doc):
                    self.assertEqual(x, repro.round_float(x), (script, x))

    def test_normal_output_is_full_precision_and_otherwise_the_same(self):
        """Without the switch nothing is rounded: at least one float carries more than 12 digits, and the switch
        changes the output only by rounding."""
        long = [x for doc in self.normal.values() for x in floats(doc) if repro.round_float(x) != x]
        self.assertTrue(long)
        for script in self.cases:
            with self.subTest(script=script):
                self.assertEqual(repro.round_floats(self.normal[script]), self.reproducible[script])

    def test_toy_spectrometer_names_no_numpy_version(self):
        with tempfile.TemporaryDirectory() as scratch:
            args = ["generate", ASSETS / "toy-spectrometer.fictional.json", "--seed", 5, "--events-out",
                    Path(scratch) / "e.csv", "--periods-out", Path(scratch) / "p.csv"]
            normal, rep = run("toy_spectrometer.py", args, False), run("toy_spectrometer.py", args, True)
            import numpy as np
            self.assertEqual(normal["environment"]["numpy"], np.__version__)
            self.assertEqual(rep["environment"]["numpy"], repro.NOT_RECORDED)
            self.assertIn(f"numpy={repro.NOT_RECORDED};", (Path(scratch) / "e.csv").read_text(encoding="utf-8"))


class EvaluateDesignRunRecords(unittest.TestCase):
    def test_run_records_name_no_host_under_the_switch(self):
        sys.path.insert(0, str(ROOT / "tests" / "contracts"))
        from design_fixtures import copy_fixture
        for switch in (False, True):
            with self.subTest(switch=switch), tempfile.TemporaryDirectory() as scratch:
                b = copy_fixture(Path(scratch) / "p")
                env = {k: v for k, v in os.environ.items() if k != repro.VARIABLE}
                if switch:
                    env[repro.VARIABLE] = "1"
                p = subprocess.run([sys.executable, "-B", str(SCRIPTS / "evaluate_design.py"), "run", "--candidate",
                                    "spectrometer-demo:cand-A", "--requirement", "REQ-TRK-001", "--id", "CALC-X",
                                    "--artifacts", str(b.art)], capture_output=True, text=True, env=env, timeout=300)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                run_doc = json.loads((b.art / "runs" / "CALC-X.computational-run.json").read_text(encoding="utf-8"))
                envir = run_doc["extension"]["environment"]
                tool_doc = json.loads((b.art / "outputs" / "CALC-X.json").read_text(encoding="utf-8"))
                if switch:
                    self.assertEqual(envir, {"python": "3", "platform": repro.NOT_RECORDED})
                    self.assertTrue(all(x == repro.round_float(x) for x in floats(tool_doc)))
                else:
                    import platform
                    self.assertEqual(envir["platform"], platform.platform(terse=True))
                    self.assertTrue(any(x != repro.round_float(x) for x in floats(tool_doc)))
                value = json.loads((b.art / "evaluations" / "CALC-X.json").read_text(encoding="utf-8"))
                self.assertFalse(math.isnan(value["extension"]["value"]))


if __name__ == "__main__":
    unittest.main()

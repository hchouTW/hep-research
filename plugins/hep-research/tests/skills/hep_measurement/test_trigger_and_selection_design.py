"""The synthetic numbers of trigger-and-selection-design.md (hep-measurement) are recomputed with the commands that the
page gives, and the artifact fields that it names exist in the trigger-design schema."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PAGE = (ROOT / "skills/hep-measurement/references/trigger-and-selection-design.md").read_text(encoding="utf-8")
FLAT = " ".join(PAGE.split())
SCRIPTS = ROOT / "skills/hep-detector/scripts"


def run(script, *args):
    p = subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *args], capture_output=True, text=True, timeout=120)
    return p.returncode, json.loads(p.stdout)


def live_fractions(*rates):
    args = ["dead-time"]
    for item in ("dead_time_model=non-paralyzable", "dead_time_s=2e-5", f"input_rates_hz={json.dumps(rates)}"):
        args += ["--set", item]
    return [b["live_fraction"] for b in run("coincidence_logic.py", *args)[1]["bins"]]


class LiveFraction(unittest.TestCase):
    def test_table(self):
        for name, eff, quiet, busy in (("Loose", 0.95, 2000, 20000), ("Tight", 0.90, 1000, 10000)):
            with self.subTest(trigger=name):
                f = live_fractions(quiet, busy)
                mean = live_fractions((quiet + busy) // 2)[0]
                row = next(line for line in PAGE.splitlines() if line.startswith(f"| {name} |")).replace("*", "")
                self.assertEqual(row, f"| {name} | {f[0]:.3f}, {f[1]:.3f} | {eff * (0.75 * f[0] + 0.25 * f[1]):.3f} | "
                                      f"{eff * mean:.3f} |")


class Sizing(unittest.TestCase):
    def test_prescales(self):
        text = re.search(r'SIZING\.json is `(\{.*?\})`;', FLAT).group(1)
        found = []
        for efficiency in (0.98, 0.90):
            doc = json.loads(text)
            doc["bins"][0]["efficiency"] = efficiency
            with tempfile.TemporaryDirectory() as td:
                path = Path(td) / "sizing.json"
                path.write_text(json.dumps(doc), encoding="utf-8")
                code, out = run("reference_sizing.py", "--input", str(path))
            self.assertEqual(code, 0)
            found.append((out["largest_prescale"], round(out["bins"][0]["required_reference_events"])))
        self.assertEqual(found, [(127, 784), (27, 3600)])
        self.assertIn("127 at an efficiency of 0.98 but 27 at 0.90", FLAT)
        self.assertIn("4.6 times as many reference events (3600 against 784)", FLAT)


class ArtifactFields(unittest.TestCase):
    def test_named_fields_are_in_the_schema(self):
        schema = json.loads((ROOT / "contracts/schemas/ext_trigger_design.json").read_text(encoding="utf-8"))
        known = set()

        def walk(node):
            if isinstance(node, dict):
                known.update(node.get("properties", {}))
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        walk(schema)
        elsewhere = {"corrections", "trigger_plan_ref", "trigger_design_ref", "unresolved_inputs"}  # measurement-spec, envelope
        blocks = re.findall(r"- \*\*Artifact\*\*: (.*?)(?=\n- \*\*|\n\n)", PAGE, re.S)
        self.assertEqual(len(blocks), 9)
        for block in blocks:
            for name in re.findall(r"`([a-z_.\[\]]+)`", block):
                for part in name.replace("[]", "").split("."):
                    if part not in elsewhere | {"selection", "unresolved", "planned"}:
                        with self.subTest(name=name):
                            self.assertIn(part, known)


if __name__ == "__main__":
    unittest.main()

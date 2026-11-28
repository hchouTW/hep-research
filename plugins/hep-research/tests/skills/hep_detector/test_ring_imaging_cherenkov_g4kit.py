"""The ring-imaging-cherenkov g4kit (skills/hep-detector/assets/g4kits/ring_imaging_cherenkov.json) through the
unchanged g4kit.py: a proximity-focusing counter (radiator tile, expansion gap, a grid of pixel sensors with a
photocathode surface, all in optical_scope).

Oracles (expected values from the design written here, never from the tool's output):
- a valid design gives a detector-spec and a geometry-derivation/1 record that validate, with the hashes of the
  written files;
- the optical_scope requirement selects the optical tag, every volume carries it, and the photocathode surface
  skins the sensor with the given efficiency spectrum;
- the sensor grid has pixels_x by pixels_y copies at pixel_pitch_mm, and the plane is pixels_x * pitch wide;
- the radiator, gap and plane stack along z: centres 0, t/2 + g/2 and t/2 + g + s/2 (decimal arithmetic here);
- negative controls: a missing input or a spectrum given as a list exits 2; a pitch below the pixel size (sensors
  overlap their plane) is refused by contracts.geometry.check_spec, exit 1.
No Geant4 run: the kit is not built under g4sim here, so it is listed as unvalidated.
"""
import ast
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from contracts.schema import validate  # noqa: E402

SCRIPT = ROOT / "skills/hep-detector/scripts/g4kit.py"
KIT = ROOT / "skills/hep-detector/assets/g4kits/ring_imaging_cherenkov.json"
KIND = "ring-imaging-cherenkov"
TIMEOUT = 120
DESIGN = {"radiator_side_mm": 200.0, "radiator_thickness_mm": 20.0, "gap_mm": 150.0, "expansion_side_mm": 300.0,
          "pixels_x": 16, "pixels_y": 12, "pixel_size_mm": 7.0, "pixel_pitch_mm": 8.0, "sensor_thickness_mm": 2.0,
          "radiator_material": "aerogel_optical", "gap_material": "nitrogen_optical", "sensor_material": "G4_Si",
          "world_material": "G4_AIR", "sensor_efficiency": {"energy_eV": ["2.0", "4.0"], "value": ["0.2", "0.3"]},
          "materials": {"aerogel_optical": {"base": "G4_SILICON_DIOXIDE", "density_g_cm3": "0.2",
                                            "optical": {"rindex": {"energy_eV": ["2.0", "4.0"], "value": ["1.05", "1.05"]}}},
                        "nitrogen_optical": {"base": "G4_N",
                                             "optical": {"rindex": {"energy_eV": ["2.0", "4.0"], "value": ["1.0003", "1.0003"]}}}}}


def arithmetic(text):
    """Decimal value of an expression of numbers, + - * / and parentheses (parsed with ast, nothing executed)."""
    ops = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
           ast.Div: lambda a, b: a / b}

    def value(node):
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            return ops[type(node.op)](value(node.left), value(node.right))
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return Decimal(str(node.value))
        raise ValueError(f"not plain arithmetic: {text}")

    return value(ast.parse(text, mode="eval").body)


class RingKit(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.work = Path(self.scratch.name)

    def derive(self, fields):
        geometry = self.work / "design.geometry.json"
        geometry.write_text(json.dumps({"schema": "design-geometry/1", "geometry": KIND, "geometry_kind": KIND,
                                        "fields": fields}), encoding="utf-8")
        return subprocess.run([sys.executable, "-B", str(SCRIPT), "derive", "--geometry", str(geometry), "--out-detector",
                               str(self.work / "detector.json"), "--out-derivation", str(self.work / "derivation.json")],
                              capture_output=True, text=True, timeout=TIMEOUT, check=False)

    def test_a_valid_design_makes_a_specification_and_a_record(self):
        done = self.derive(DESIGN)
        self.assertEqual(done.returncode, 0, done.stdout)
        record = json.loads((self.work / "derivation.json").read_text(encoding="utf-8"))
        self.assertTrue(validate(record, "geometry_derivation.json").ok)
        self.assertEqual(record["detector_spec_sha256"], hashlib.sha256((self.work / "detector.json").read_bytes()).hexdigest())
        self.assertEqual(record["kit"]["name"], KIND)
        self.assertEqual(json.loads(done.stdout)["status_label"], "unvalidated")

    def test_optical_scope_and_the_photocathode(self):
        self.assertEqual(self.derive(DESIGN).returncode, 0)
        spec = json.loads((self.work / "detector.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["physics_requirements"], [{"need": "optical_scope", "select": {"tags": ["optical"]}}])
        for name, template in spec["templates"].items():
            self.assertIn("optical", template["tags"], name)
        cathode = spec["optical_surfaces"]["photocathode"]
        self.assertEqual(cathode["skin"], "sensor")
        self.assertEqual(cathode["efficiency"], DESIGN["sensor_efficiency"])
        self.assertIn("sensor", spec["templates"]["sensor"]["tags"])

    def test_the_pixel_grid_and_the_stack(self):
        self.assertEqual(self.derive(DESIGN).returncode, 0)
        spec = json.loads((self.work / "detector.json").read_text(encoding="utf-8"))
        grid = spec["templates"]["plane"]["children"][0]["placement"]["grid"]
        self.assertEqual(grid["n"][0] * grid["n"][1], DESIGN["pixels_x"] * DESIGN["pixels_y"])
        self.assertEqual(spec["templates"]["plane"]["children"][0]["template"], "sensor")
        params = spec["params"]
        t, g, s, pitch = (Decimal(str(DESIGN[k])) for k in ("radiator_thickness_mm", "gap_mm", "sensor_thickness_mm", "pixel_pitch_mm"))
        self.assertEqual(Decimal(params["pixel_pitch_mm"]), pitch)
        expressions = {"gap_z_mm": t / 2 + g / 2, "plane_z_mm": t / 2 + g + s / 2,
                       "plane_x_mm": DESIGN["pixels_x"] * pitch, "plane_y_mm": DESIGN["pixels_y"] * pitch}
        names = {"t": "radiator_thickness_mm", "g": "gap_mm", "s": "sensor_thickness_mm"}
        for key, want in expressions.items():
            expr = params[key]
            for short, long in names.items():
                expr = expr.replace(long, str(Decimal(str(DESIGN[long]))))
            expr = expr.replace("pixels_x", str(DESIGN["pixels_x"])).replace("pixels_y", str(DESIGN["pixels_y"]))
            expr = expr.replace("pixel_pitch_mm", str(pitch))
            self.assertEqual(arithmetic(expr), want, key)
        children = {c["template"]: c["placement"]["single"]["centre_mm"][2] for c in spec["world"]["children"]}
        self.assertEqual(children, {"radiator": "0", "gap": "gap_z_mm", "plane": "plane_z_mm"})

    def test_negative_controls(self):
        without = {k: v for k, v in DESIGN.items() if k != "gap_mm"}
        self.assertEqual(self.derive(without).returncode, 2)
        self.assertEqual(self.derive({**DESIGN, "sensor_efficiency": [0.2, 0.3]}).returncode, 2)
        overlapping = self.derive({**DESIGN, "pixel_pitch_mm": 6.0})
        self.assertEqual(overlapping.returncode, 1, overlapping.stdout)
        self.assertEqual(json.loads(overlapping.stdout)["error_kind"], "specification")

    def test_the_kit_states_its_limits(self):
        kit = json.loads(KIT.read_text(encoding="utf-8"))
        self.assertEqual(kit["geometric_defaults"], {})
        self.assertIn("Unvalidated", kit["purpose"])
        self.assertIn("cherenkov_ring_reconstruction.py", kit["purpose"])


if __name__ == "__main__":
    unittest.main()

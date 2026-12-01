"""CHK-AT-03-02 evidence: the scattering term of multiple_scattering.py counts only the material inside the
measured span, from the first to the last measuring layer (both included), when the layers give their positions.

Defect (parent): summarize() summed x/X0 over every listed layer, so passive material before the first or after the
last measuring layer (the shipped asset's upstream beam-pipe / entrance window, x/X0 = 0.0011) entered the
scattering term, the crossover rigidity and the MDR (on the asset's layers the scattering term is 1.6% high), and
nothing told the user. The fix takes the span from optional per-layer positions z_m (the list order of a stack is
not geometry: other tools list a lumped passive layer last whatever its position); without positions it keeps the
sum and warns when non-measuring material is listed outside the measuring layers.

Oracles (none imports the module under test; no expected value is copied from its output):
- general result, checked exhaustively here: a scattering kink deflects the track after it, y_i -> y_i + theta
  (x_i - x_k) for x_i > x_k. A kink before the first measured point adds a straight line to every point and one after
  the last changes no point, so neither changes the curvature of a parabola fit; a kink between measured points does.
  `kink_curvature_shift` fits a parabola (stdlib least squares, centred) to 8 equally spaced planes for a kink in
  every gap (before, between, after the planes); with a passive layer placed in that gap (and listed last, so list
  order cannot help), the tool must leave its scattering term, crossover and MDR unchanged exactly when that fit's
  curvature does not change (expected_from general-result, exhaustive over the gaps);
- the scattering term recomputed from the stated formula 0.0136 GeV sqrt(x/X0) / (0.299792458 B L) (the module's
  convention, the PDG RPP 2025 eq. (35.70), p. 112, form with the Highland constant; read 2026-11-17: L is the
  track length and X0 the radiation length of the medium along it) for the shipped asset's layers with positions,
  x/X0 summed from tracker layer 1 to tracker layer 8 only, 0.0346 (expected_from transcribed-formula);
- negative control: the same formula with every layer summed (0.0357, the pre-fix budget) differs from the in-span
  value by more than 1%, so the comparison discriminates.

Tolerances, fixed before the first run: relative 1e-12 for the recomputed scattering term (a few roundings of a
closed form) and for "unchanged" (adding a layer outside the span must leave the numbers equal up to summation
rounding); a kink fit counts as "no change" below 1e-9 of the in-span shift (the fit's rounding is about 1e-15 of
it); total_x_over_x0 stays the whole stack's sum within 1e-15 absolute (one rounding of sums of order 0.04); the
negative control needs a relative difference above 0.01 (the issue measured 1.6%). Inputs are SYNTHETIC.
"""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "multiple_scattering.py"
ASSET = PLUGIN / "skills" / "hep-detector" / "assets" / "detector-stack.example.json"

REL_TOL = 1e-12
KINK_ZERO = 1e-9
TOTAL_ABS_TOL = 1e-15
MIN_PRE_FIX_DIFFERENCE = 0.01
N_PLANES = 8


def kink_curvature_shift(planes, x_kink, theta=1e-3):
    """Change of the fitted curvature 2c of y = a + b x + c x^2 (equal weights) for a kink theta at x_kink."""
    ys = [theta * (x - x_kink) if x > x_kink else 0.0 for x in planes]
    n = len(planes)
    xm = sum(planes) / n
    u = [x - xm for x in planes]
    s = [[sum(ui ** (i + j) for ui in u) for j in range(3)] for i in range(3)]
    r = [sum(y * ui ** i for y, ui in zip(ys, u)) for i in range(3)]
    a = [row[:] + [ri] for row, ri in zip(s, r)]  # Gaussian elimination with partial pivoting
    for col in range(3):
        piv = max(range(col, 3), key=lambda k: abs(a[k][col]))
        a[col], a[piv] = a[piv], a[col]
        for k in range(col + 1, 3):
            f = a[k][col] / a[col][col]
            a[k] = [vk - f * vc for vk, vc in zip(a[k], a[col])]
    return 2.0 * a[2][3] / a[2][2]


def asset_with_positions():
    """The shipped asset's layers with positions: the window 5 cm upstream of tracker layer 1, the tracker layers
    over the 1 m lever arm (layer 1 at 0, layer 8 at 1 m), the support between layers 2 and 3."""
    stack = json.loads(ASSET.read_text(encoding="utf-8"))
    planes = iter([i / 7 for i in range(8)])
    for layer in stack["layers"]:
        if layer["measuring"]:
            layer["z_m"] = next(planes)
        elif layer["name"].startswith("beam-pipe"):
            layer["z_m"] = -0.05
        else:
            layer["z_m"] = 1.5 / 7
    return stack


def measuring_stack(planes):
    layers = [{"name": f"plane {i + 1}", "x_over_x0": 0.003, "measuring": True, "z_m": z} for i, z in enumerate(planes)]
    return {"field_tesla": 0.8, "lever_arm_m": 1.0, "point_resolution_um": 10.0, "layers": layers}


class ScatteringInsideTheMeasuredSpan(unittest.TestCase):
    def setUp(self):
        self._workdir = tempfile.TemporaryDirectory()
        self.workdir = self._workdir.name

    def tearDown(self):
        self._workdir.cleanup()

    def run_stack(self, stack, name):
        path = Path(self.workdir) / f"{name}.json"
        path.write_text(json.dumps(stack), encoding="utf-8")
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), str(path), "--rigidity", "100"],
                              capture_output=True, text=True, timeout=600)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def test_asset_layers_with_positions_use_the_in_span_budget(self):
        stack = asset_with_positions()
        span = math.fsum(layer["x_over_x0"] for layer in stack["layers"] if layer["z_m"] >= 0)
        expected = 0.0136 * math.sqrt(span) / (0.299792458 * stack["field_tesla"] * stack["lever_arm_m"])
        out = self.run_stack(stack, "asset")
        self.assertLessEqual(abs(out["scattering_term"] / expected - 1.0), REL_TOL, (out["scattering_term"], expected))
        self.assertLessEqual(abs(out["crossover_rigidity_gv"] * out["intrinsic_term"] / 100.0
                                 / out["scattering_term"] - 1.0), REL_TOL)  # crossover: k R = scattering term
        total = math.fsum(layer["x_over_x0"] for layer in stack["layers"])
        self.assertLessEqual(abs(out["total_x_over_x0"] - total), TOTAL_ABS_TOL)

    def test_material_outside_the_span_changes_nothing_exactly_when_a_kink_there_changes_no_curvature(self):
        planes = [i / (N_PLANES - 1) for i in range(N_PLANES)]
        inside_shift = abs(kink_curvature_shift(planes, 0.5 * (planes[3] + planes[4])))
        self.assertGreater(inside_shift, 0.0)
        ref = self.run_stack(measuring_stack(planes), "ref")
        for gap in range(N_PLANES + 1):  # gap 0: before plane 1; gap N: after plane N
            x_kink = -0.1 if gap == 0 else (1.1 if gap == N_PLANES else 0.5 * (planes[gap - 1] + planes[gap]))
            no_change = abs(kink_curvature_shift(planes, x_kink)) < KINK_ZERO * inside_shift
            stack = measuring_stack(planes)
            stack["layers"].append({"name": "passive", "x_over_x0": 0.02, "measuring": False, "z_m": x_kink})
            with self.subTest(gap=gap, oracle_no_change=no_change):
                self.assertEqual(no_change, gap in (0, N_PLANES))
                out = self.run_stack(stack, f"gap{gap}")
                for key in ("scattering_term", "crossover_rigidity_gv", "maximum_detectable_rigidity_gv"):
                    same = abs(out[key] / ref[key] - 1.0) <= REL_TOL
                    self.assertEqual(same, no_change, (key, out[key], ref[key]))
                self.assertLessEqual(abs(out["total_x_over_x0"] - (N_PLANES * 0.003 + 0.02)), TOTAL_ABS_TOL)

    def test_without_positions_material_listed_outside_the_measuring_layers_is_flagged(self):
        stack = json.loads(ASSET.read_text(encoding="utf-8"))  # the asset as shipped: no z_m
        out = self.run_stack(stack, "asset-no-positions")
        self.assertTrue(any("listed before the first or after the last measuring layer" in w for w in out["warnings"]),
                        out["warnings"])

    def test_negative_control_the_pre_fix_budget_differs(self):
        stack = asset_with_positions()
        span = math.fsum(layer["x_over_x0"] for layer in stack["layers"] if layer["z_m"] >= 0)
        everything = math.fsum(layer["x_over_x0"] for layer in stack["layers"])
        self.assertGreater(math.sqrt(everything / span) - 1.0, MIN_PRE_FIX_DIFFERENCE, (everything, span))


if __name__ == "__main__":
    unittest.main()

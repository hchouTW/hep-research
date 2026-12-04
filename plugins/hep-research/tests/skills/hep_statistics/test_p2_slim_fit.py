"""cr-flux-fits P2: the SLIM fit script's own pieces (examples/pbar-dm-search/p2_slim_fit.py; no provider run, no
campaign output read): the inverse of the emulator's coordinate whitening, the face test on the fit bounds, and the
fixed constants of the rule text of 2026-12-04 (box 2.5, phi and nu bounds, the nu constraint, the GOF threshold).
"""
import math
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
EXAMPLE = PLUGIN / "examples" / "pbar-dm-search"
if str(EXAMPLE) not in sys.path:
    sys.path.insert(0, str(EXAMPLE))

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE_DEPS = True
except ImportError:  # pragma: no cover
    HAVE_DEPS = False

if HAVE_DEPS:
    import p2_slim_fit as sf  # noqa: E402
    import emulator_pbar_model as epm  # noqa: E402  (path set by p2_slim_fit)


def spec():
    ws = [[2.0, 0.5], [0.0, 3.0]]
    wt = [[1.5]]
    return {"blocks": [{"kind": "source", "parameters": ["gamma_inj_H", "abund_H"], "transforms": ["linear", "log"],
                        "centre": [2.3, 50.0], "coordinates": ["zS_a", "zS_b"], "whitening": ws},
                       {"kind": "transport", "parameters": ["delta"], "transforms": ["linear"], "centre": [0.5],
                        "coordinates": ["zT_e0"], "whitening": wt}],
            "fixed": {"V_A_kms": 0}}


@unittest.skipUnless(HAVE_DEPS, "numpy and scipy are needed")
class SlimPieces(unittest.TestCase):
    def emulator(self):
        e = object.__new__(sf.SlimEmulator)
        e.m = {"coordinates": spec()}
        e.src, e.tr = ["zS_a", "zS_b"], ["zT_e0"]
        e.source_block, e.transport_block = spec()["blocks"]
        return e

    def test_physical_inverts_the_whitening(self):
        e = self.emulator()
        z = [0.7, -1.3]
        phys = e.physical(z)
        back = epm.to_coordinates(spec(), phys, kinds=("source",))
        self.assertAlmostEqual(back["zS_a"], 0.7, places=12)
        self.assertAlmostEqual(back["zS_b"], -1.3, places=12)
        self.assertAlmostEqual(phys["delta"], 0.5, places=15)
        self.assertEqual(phys["V_A_kms"], 0.0)
        self.assertTrue(math.isfinite(phys["abund_H"]) and phys["abund_H"] > 0)

    def test_face_test_on_bounds(self):
        f = object.__new__(sf.SlimFit)
        f.bounds = [(-2.5, 2.5)] * 5 + [(0.2, 1.2), (-10.0, 10.0)]
        self.assertEqual(f.on_face([0, 0, 0, -2.5, 0, 0.6, 0]), [3])
        self.assertEqual(f.on_face([0, 0, 0, -2.4999, 0, 0.6, 0]), [])
        self.assertEqual(f.on_face([0, 0, 0, 0, 0, 1.2, 10.0]), [5, 6])

    def test_rule_constants(self):
        self.assertEqual(sf.Z_S_BOX, 2.5)
        self.assertEqual(sf.GOF_THRESHOLD, 0.01)
        self.assertEqual(sf.SIGMAV_REF, 3e-26)
        import p2_likelihood as pl
        self.assertEqual(pl.JointDataModel.fit_side_bounds, [(0.2, 1.2), (-10.0, 10.0)])
        self.assertEqual(pl.GOF_RANGES["pbar/p"], ((1.0, 8.48), (8.48, 41.9), (41.9, 525.0)))


    def test_toy_rule_constants(self):
        self.assertEqual(sf.TOY_N, 7500)
        self.assertEqual(sf.TOY_SEEDS, {"xs1rc": 2026120511, "xs2rc": 2026120512})

    def test_toy_inputs_refused_before_any_fit(self):
        import hashlib
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            null = Path(d) / "null.json"
            scan = Path(d) / "scan.json"
            null.write_text(json.dumps({"kind": "null", "set": "xs1rc", "status": "data-fit-on-face"}))
            h = hashlib.sha256(null.read_bytes()).hexdigest()
            scan.write_text(json.dumps({"kind": "scan", "templates": "bb-nfw", "variant": "nominal", "set": "xs1rc",
                                        "status": "done", "null_record_sha256": h}))
            with self.assertRaisesRegex(ValueError, "pinned"):
                sf._toy_inputs(null, scan, "0" * 64, None)
            with self.assertRaisesRegex(ValueError, "no toys"):
                sf._toy_inputs(null, scan)
            null.write_text(json.dumps({"kind": "null", "set": "xs1", "status": "converged"}))
            with self.assertRaisesRegex(ValueError, "no global toys"):
                sf._toy_inputs(null, scan)
            null.write_text(json.dumps({"kind": "null", "set": "xs1rc", "status": "converged"}))
            with self.assertRaisesRegex(ValueError, "not this null"):
                sf._toy_inputs(null, scan)                       # the scan names another null record
            h = hashlib.sha256(null.read_bytes()).hexdigest()
            scan.write_text(json.dumps({"kind": "scan", "templates": "centre:bb-einasto", "variant": "nominal",
                                        "set": "xs1rc", "status": "done", "null_record_sha256": h}))
            with self.assertRaisesRegex(ValueError, "not this null"):
                sf._toy_inputs(null, scan)
            scan.write_text(json.dumps({"kind": "scan", "templates": "bb-nfw", "variant": "nominal", "set": "xs1rc",
                                        "status": "not-computed", "null_record_sha256": h}))
            with self.assertRaisesRegex(ValueError, "no global toys"):
                sf._toy_inputs(null, scan)

if __name__ == "__main__":
    unittest.main()

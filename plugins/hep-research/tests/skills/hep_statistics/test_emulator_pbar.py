"""emulator-pbar (cr-flux-fits P2, escalations 74 (3) and 76 (d)): the training module
adapters/cr-propagation/assets/emulator_pbar_model.py and the cr-provider/1 entrypoint emulator_pbar_provider.py.

SYNTHETIC data only: a BIG-like coordinates spec (tests/adapters/fixtures/cr_propagation/p2/emulator-pbar), a truth
whose ln is quadratic in the source coordinates plus linear in the transport coordinates (recovered exactly), the same
truth with an injected cubic or transport-curvature term (the declared accuracy must fail), and a dark-matter excess
linear in the transport coordinates. Checks: exact recovery; the accuracy rule as declared (passes and fails); the
held-out split is fixed by the design and the seed before any output, disjoint, and never used in training; asymmetric
stencil steps; the domain (|z| <= 3, the 2-sigma transport ball, V_A within 2 x 1.37 km/s, physical bounds) gives
check_surrogate_domain.py's verdicts and out-of-domain points are refused by the provider; exact linearity in
<sigma v>; the ml-artifact from write_ml_artifact.py; the provider refuses a failed or tampered model; the registry
builds with the new declaration."""
import copy
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
ASSETS = PLUGIN / "adapters" / "cr-propagation" / "assets"
FIX = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "p2" / "emulator-pbar"
PROVIDER = ASSETS / "emulator_pbar_provider.py"
MODEL_SCRIPT = ASSETS / "emulator_pbar_model.py"
WRITE_ML = PLUGIN / "skills" / "hep-ml" / "scripts" / "write_ml_artifact.py"
DOMAIN_SCRIPT_DIR = PLUGIN / "skills" / "hep-ml" / "scripts"
for _p in (str(PLUGIN), str(ASSETS), str(DOMAIN_SCRIPT_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    import numpy as np
    import scipy  # noqa: F401  (check_surrogate_domain needs it at import of DomainModel users)
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

import emulator_pbar_model as epm  # noqa: E402
import emulator_pbar_provider as epp  # noqa: E402
from core.provider.protocol import check_declaration, check_response, check_semantics  # noqa: E402

SPEC = json.loads((FIX / "coordinates-synthetic.json").read_text(encoding="utf-8"))
OBS = [  # synthetic data bins
    {"id": "pbar/p", "axis": "rigidity", "unit": "GV", "edges": [1.0, 2.0, 5.0, 10.0, 30.0, 100.0, 300.0]},
    {"id": "pbar", "axis": "rigidity", "unit": "GV", "edges": [1.0, 2.0, 5.0, 10.0, 30.0, 100.0, 300.0]},
    {"id": "p", "axis": "rigidity", "unit": "GV", "edges": [1.0, 3.0, 10.0, 100.0, 1000.0]},
    {"id": "He", "axis": "rigidity", "unit": "GV", "edges": [2.0, 5.0, 20.0, 200.0, 1800.0]},
]
for _o, _q in zip(OBS, ("ratio", "flux", "flux", "flux")):
    _o["observable"] = {"quantity": _q, "bin_semantics": "bin-averaged", "level": "crsr:local-interstellar",
                        "unit": "1" if _q == "ratio" else "m^-2 s^-1 sr^-1 GV^-1",
                        "variables": [{"name": "rigidity", "unit": "GV", "edges": _o["edges"]}],
                        "process": f"SYNTHETIC {_o['id']} for emulator-pbar tests"}
NB = {o["id"]: len(o["edges"]) - 1 for o in OBS}
S = epm.coordinate_names(SPEC, "source")
T = epm.coordinate_names(SPEC, "transport")
BALL = SPEC["domain"]["balls"][0]["coordinates"]


def to_params(z: dict) -> dict:
    """Physical parameters of coordinates z (inverse whitening), with the fixed parameters."""
    out = dict(SPEC["fixed"])
    for b in SPEC["blocks"]:
        inv = np.linalg.inv(np.array(b["whitening"], float))
        du = inv @ np.array([z.get(c, 0.0) for c in b["coordinates"]])
        for p, t, c, d in zip(b["parameters"], b["transforms"], b["centre"], du):
            out[p] = float(c * math.exp(d)) if t == "log" else float(c + d)
    return out


def inside(z: dict) -> bool:
    return epm.domain_status(SPEC, to_params(z))[0] == "inside"


def pull_in(z: dict) -> dict:
    """The design's rule: a point outside the domain is pulled toward the centre along its ray."""
    while not inside(z):
        z = {k: 0.95 * v for k, v in z.items()}
    return z


class Truth:
    """ln y = a + b.z_S + z_S^T C z_S + g.z_T (+ optional cubic in z_S[0], curvature in z_T[0], or a source-transport
    cross term z_S[0] z_T[0], which only the joint points see) per observable bin; dark matter: excess = (sigmav / ref)
    e0 (1 + h.z_T (+ optional curvature)), on top of a DM-off background."""

    def __init__(self, seed=1, cubic=0.0, t_curv=0.0, dm_curv=0.0, cross=0.0):
        rng = np.random.default_rng(seed)
        self.cubic, self.t_curv, self.dm_curv, self.cross = cubic, t_curv, dm_curv, cross
        self.p = {}
        for oid, n in NB.items():
            c = rng.normal(scale=0.01, size=(n, len(S), len(S)))
            self.p[oid] = dict(a=rng.uniform(-3, 3, n), b=rng.normal(scale=0.05, size=(n, len(S))),
                               c=0.5 * (c + c.transpose(0, 2, 1)), g=rng.normal(scale=0.03, size=(n, len(T))))
        self.dm = {oid: dict(e0=rng.uniform(0.02, 0.3, NB[oid]), h=rng.normal(scale=0.05, size=(NB[oid], len(T))))
                   for oid in ("pbar/p", "pbar")}

    def ln(self, z):
        zs, zt = np.array([z[c] for c in S]), np.array([z[c] for c in T])
        out = {}
        for oid, q in self.p.items():
            v = q["a"] + q["b"] @ zs + np.einsum("kij,i,j->k", q["c"], zs, zs) + q["g"] @ zt
            out[oid] = v + self.cubic * zs[0] ** 3 + self.t_curv * zt[0] ** 2 + self.cross * zs[0] * zt[0]
        return out

    def values(self, z):
        return {k: [float(x) for x in np.exp(v)] for k, v in self.ln(z).items()}

    def dm_off(self, z):
        return {k: v for k, v in self.values(z).items() if k in self.dm}

    def excess(self, z, scale=1.0):
        zt = np.array([z[c] for c in T])
        off = self.dm_off({c: 0.0 for c in S + T})        # a fixed scale: the excess is linear in z_T
        return {k: [float(x) for x in scale * np.array(off[k]) * q["e0"] * (1 + q["h"] @ zt + self.dm_curv * zt[0] ** 2)]
                for k, q in self.dm.items()}


ZERO = {c: 0.0 for c in S + T}


def stencil(prefix: str):
    """P2-R4's T points: the centre and +h_plus/-h_minus along every transport coordinate, a step shortened (x0.9)
    when it would leave the domain."""
    pts = [{"id": f"{prefix} T centre", "role": "train-transport", "centre": True, "z": dict(ZERO)}]
    steps = {}
    for c in T:
        for sign, side in ((1, "+"), (-1, "-")):
            h = 1.0
            while not inside({**ZERO, c: sign * h}):
                h *= 0.9
            steps[(c, side)] = h
            pts.append({"id": f"{prefix} T {c}{side} h={h:.4f}", "role": "train-transport", "z": {**ZERO, c: sign * h}})
    return pts, steps


def random_points(n: int, seed: int, prefix: str, role: str, sources: bool, transport: bool):
    rng = np.random.default_rng(seed)
    pts = []
    for i in range(n):
        z = dict(ZERO)
        if sources:
            z.update({c: float(rng.uniform(-3, 3)) for c in S})
        if transport:
            v = rng.normal(size=len(BALL))
            z.update(zip(BALL, (float(x) for x in v / np.linalg.norm(v) * 2.0 * rng.uniform() ** (1 / len(BALL)))))
            z["zT_V_A"] = float(rng.uniform(-2, 2))
        pts.append({"id": f"{prefix} {i}", "role": role, "z": pull_in(z)})
    return pts


def background_points():
    """A P2-R4-like design: T (15), TH 3, S 41, SH 11, J 2 = 72 points, 16 held out."""
    sten, _ = stencil("BG")
    return (sten + random_points(3, 31, "BG TH", "heldout-transport", False, True)
            + random_points(41, 32, "BG S", "train-source", True, False)
            + random_points(11, 33, "BG SH", "heldout-source", True, False)
            + random_points(2, 34, "BG J", "heldout-joint", True, True))


def to_design(pts):
    return {"points": [{"id": p["id"], "role": p["role"], "params": to_params(p["z"]),
                        **({"centre": True} if p.get("centre") else {})} for p in pts]}


def z_of(params):
    return epm.to_coordinates(SPEC, params)


TEMPLATES = {"observables": ["pbar/p", "pbar"],
             "templates": [{"key": "NFW|bb|100", "halo": "NFW", "channel": "bb", "mass_gev": 100.0,
                            "sigmav_ref_cm3_s": 3e-26},
                           {"key": "NFW|bb|1000", "halo": "NFW", "channel": "bb", "mass_gev": 1000.0,
                            "sigmav_ref_cm3_s": 3e-26}]}


def targets_for(truth):
    sig = {o["id"]: [0.02 * v for v in truth.values(ZERO)[o["id"]]] for o in OBS}
    sig["pbar"] = None                                    # P2-R5: the pbar flux is reported, not judged
    return {"observables": OBS, "sigma_data": sig}


def build(truth: Truth, dm=True, mutate_held=None, design=None, spec=None):
    spec = spec or SPEC
    bg_design = design or to_design(background_points())
    bg_split = epm.declare_split(bg_design, "background")
    runs = {}
    for p in bg_design["points"]:
        vals = truth.values(epm.to_coordinates(spec, p["params"]))
        if mutate_held and p["id"] in bg_split["held_out"]:
            vals = mutate_held(vals)
        runs[p["id"]] = {"observables": vals}
    targets = targets_for(truth)
    dm_args = None
    if dm:
        dsten, _ = stencil("DM")
        dm_design = to_design(dsten + random_points(4, 5, "DM TH", "heldout-transport", False, True))
        dm_split = epm.declare_split(dm_design, "dm")
        dm_runs = {}
        for p in dm_design["points"]:
            z = z_of(p["params"])
            off = truth.dm_off(z)
            dm_runs[p["id"]] = {"dm_off": off, "dm_on": {
                t["key"]: {k: [a + e for a, e in zip(off[k], truth.excess(z, 1.0 + 0.1 * j)[k])] for k in off}
                for j, t in enumerate(TEMPLATES["templates"])}}
        dm_args = (dm_design, dm_split, dm_runs, TEMPLATES)
    model = epm.train(spec, targets, bg_design, bg_split, runs, dm_args, transport={"family": "SYNTHETIC-BIG"})
    return model, bg_design, bg_split, runs, targets, dm_args


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class TrainingAndAccuracy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.truth = Truth()
        cls.model, cls.design, cls.split, cls.runs, cls.targets, cls.dm = build(cls.truth)

    def test_exact_recovery_of_quadratic_plus_linear_truth(self):
        rng = np.random.default_rng(99)
        for _ in range(20):
            z = pull_in({**{c: float(rng.uniform(-3, 3)) for c in S}, **{c: float(rng.uniform(-1, 1)) for c in T}})
            got, want = epm.background_ln(self.model, z), self.truth.ln(z)
            for oid in want:
                np.testing.assert_allclose(got[oid], want[oid], rtol=0, atol=1e-8)
        self.assertTrue(self.model["accuracy"]["passed"])
        self.assertLess(self.model["accuracy"]["background"]["worst"]["value"], 1e-6)

    def test_asymmetric_steps_are_used_and_recorded(self):
        steps = self.model["background"]["steps"]
        self.assertTrue(any(abs(s["h_plus"] - s["h_minus"]) > 1e-6 for s in steps.values()), steps)
        self.assertTrue(all(0 < s["h_plus"] <= 1 + 1e-6 and 0 < s["h_minus"] <= 1 + 1e-6 for s in steps.values()))
        self.assertIn("zT_V_A", steps)
        # curvature is a diagnostic only, zero for a linear truth
        self.assertLess(max(self.model["background"]["curvature_diagnostic"]["max_abs"].values()), 1e-6)

    def test_three_point_formula_exact_for_quadratic(self):
        f = lambda x: 1.0 + 2.0 * x + 3.0 * x * x  # noqa: E731
        d1, d2 = epm.three_point(f(0), f(0.7), f(-0.3), 0.7, 0.3)
        self.assertAlmostEqual(d1, 2.0, places=12)
        self.assertAlmostEqual(d2, 6.0, places=12)

    def test_injected_cubic_fails_the_declared_accuracy(self):
        model = build(Truth(cubic=0.02), dm=False)[0]
        bg = model["accuracy"]["background"]
        self.assertFalse(model["accuracy"]["passed"])
        self.assertGreater(bg["worst"]["value"], epm.BACKGROUND_MAX_SIGMA)

    def test_injected_transport_curvature_fails_and_shows_in_the_diagnostic(self):
        model = build(Truth(t_curv=0.03), dm=False)[0]
        self.assertFalse(model["accuracy"]["passed"])
        self.assertGreater(model["background"]["curvature_diagnostic"]["max_abs"][T[0]], 0.05)

    def test_rule_boundary(self):
        """0.1 sigma passes, just above fails (the rule as coded)."""
        model = copy.deepcopy(self.model)
        rec = copy.deepcopy(model["held_out"]["background"][0])
        pred = epm.background(model, z_of(rec["params"]))
        sig = model["sigma_data"]["p"][2]
        for dev, ok in ((0.099, True), (0.101, False)):
            r = copy.deepcopy(rec)
            r["observables"] = {k: list(v) for k, v in pred.items()}
            r["observables"]["p"][2] = pred["p"][2] + dev * sig
            self.assertEqual(epm.background_accuracy(model, SPEC, [r], model["sigma_data"])["passed"], ok)
        # the pbar flux has sigma_data null (P2-R5): reported in max_relative_error, not judged
        r = copy.deepcopy(rec)
        r["observables"] = {k: list(v) for k, v in pred.items()}
        r["observables"]["pbar"][0] *= 1.5
        res = epm.background_accuracy(model, SPEC, [r], model["sigma_data"])
        self.assertTrue(res["passed"])
        self.assertGreater(res["points"][0]["max_relative_error"], 0.3)

    def test_accuracy_rule_constants(self):
        self.assertEqual(epm.BACKGROUND_MAX_SIGMA, 0.1)
        self.assertEqual(epm.DM_MAX_RELATIVE, 0.05)
        self.assertEqual(epm.DM_EXCESS_MIN_FRACTION, 0.01)
        self.assertEqual(epm.HELD_OUT_MIN_FRACTION, 0.2)
        self.assertEqual(self.model["accuracy_rule_sha256"], epm.rule_sha256())


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class TransportCurvatureP2R6(unittest.TestCase):
    """Rule P2-R6: an optional diagonal transport curvature (spec transport_curvature), from the same three stencil
    points, in the background and the DM templates; a P2-R5 spec (no key) gives the linear model unchanged."""

    def spec_with(self, coords):
        spec = copy.deepcopy(SPEC)
        spec["transport_curvature"] = coords
        return spec

    def test_curvature_truth_recovered_when_declared(self):
        truth = Truth(t_curv=0.03, dm_curv=0.2)
        model = build(truth, spec=self.spec_with([T[0]]))[0]
        self.assertTrue(model["accuracy"]["passed"], model["accuracy"]["background"]["worst"])
        self.assertTrue(model["accuracy"]["dm"]["passed"])
        rng = np.random.default_rng(5)
        for _ in range(10):
            z = pull_in({**{c: float(rng.uniform(-3, 3)) for c in S}, **{c: float(rng.uniform(-1, 1)) for c in T}})
            got, want = epm.background_ln(model, z), truth.ln(z)
            for oid in want:
                np.testing.assert_allclose(got[oid], want[oid], rtol=0, atol=1e-8)

    def test_undeclared_curvature_still_fails(self):
        model = build(Truth(t_curv=0.03), dm=False, spec=self.spec_with([T[1]]))[0]
        self.assertFalse(model["accuracy"]["passed"])

    def test_no_key_is_the_p2r5_model(self):
        model = build(Truth(), dm=False)[0]
        self.assertNotIn("curvature", model["background"])
        spec = self.spec_with([])
        model2 = build(Truth(), dm=False, spec=spec)[0]
        self.assertNotIn("curvature", model2["background"])

    def test_bad_curvature_declarations_refused(self):
        for bad in ([S[0]], ["nope"], [T[0], T[0]], "zT_e0"):
            self.assertTrue(epm.check_coordinates(self.spec_with(bad)), bad)
        self.assertEqual(epm.check_coordinates(self.spec_with([T[0]])), [])

    def test_accuracy_rule_unchanged(self):
        self.assertEqual(epm.BACKGROUND_MAX_SIGMA, 0.1)
        self.assertEqual(epm.DM_MAX_RELATIVE, 0.05)
        self.assertEqual(epm.HELD_OUT_MIN_FRACTION, 0.2)


class CrossTruth(Truth):
    """Truth plus transport cross terms (and optional diagonal curvature, mixed third order) in ln y."""

    def __init__(self, pairs, curv=(), mixed3=0.0, seed=1):
        super().__init__(seed=seed)
        self.pairs, self.curv, self.mixed3 = pairs, curv, mixed3

    def ln(self, z):
        out = super().ln(z)
        extra = sum(c * z[a] * z[b] for a, b, c in self.pairs) + sum(c * z[a] ** 2 for a, c in self.curv)
        extra += self.mixed3 * z[T[0]] ** 2 * z[T[1]]
        return {k: v + extra for k, v in out.items()}


def cross_points(pairs, signs=((1, 1),), prefix="BG X"):
    """train-transport-cross points: +-1 along both coordinates of each pair (pulled in along the ray if needed)."""
    pts = []
    for a, b in pairs:
        for sa, sb in signs:
            pts.append({"id": f"{prefix} {a}|{b} {sa:+d}{sb:+d}", "role": "train-transport-cross",
                        "z": pull_in({**ZERO, a: float(sa), b: float(sb)})})
    return pts


ALL_PAIRS = [(a, b) for i, a in enumerate(T) for b in T[i + 1:]]


def cross_design(pairs=ALL_PAIRS, signs=((1, 1),), extra=(), n_th=8):
    sten, _ = stencil("BG")
    return to_design(sten + cross_points(pairs, signs) + list(extra)
                     + random_points(n_th, 31, "BG TH", "heldout-transport", False, True)
                     + random_points(41, 32, "BG S", "train-source", True, False)
                     + random_points(11, 33, "BG SH", "heldout-source", True, False)
                     + random_points(2, 34, "BG J", "heldout-joint", True, True))


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class TransportCrossP2R6Addendum(unittest.TestCase):
    """Rule P2-R6 addendum (escalation 81): spec transport_cross makes the background's transport part a full
    quadratic; c_ij from train-transport-cross points after the stencil's linear and diagonal terms."""

    def spec_full(self, cross=True):
        spec = copy.deepcopy(SPEC)
        spec["transport_curvature"] = list(T)
        spec["transport_cross"] = cross
        return spec

    TRUTH = dict(pairs=[(T[0], T[1], 0.02), (T[2], "zT_V_A", -0.015), (T[1], T[3], 0.01)], curv=[(T[0], 0.02)])

    def test_full_transport_quadratic_recovered(self):
        truth = CrossTruth(**self.TRUTH)
        model = build(truth, dm=False, design=cross_design(), spec=self.spec_full())[0]
        self.assertTrue(model["accuracy"]["passed"], model["accuracy"]["background"]["worst"])
        self.assertEqual(len(model["background"]["cross"]["pairs"]), len(ALL_PAIRS))
        rng = np.random.default_rng(8)
        for _ in range(10):
            v = rng.normal(size=len(BALL))
            zt = dict(zip(BALL, (float(x) for x in v / np.linalg.norm(v) * 1.9 * rng.uniform() ** 0.25)))
            z = pull_in({**{c: float(rng.uniform(-3, 3)) for c in S}, **zt, "zT_V_A": float(rng.uniform(-2, 2))})
            got, want = epm.background_ln(model, z), truth.ln(z)
            for oid in want:
                np.testing.assert_allclose(got[oid], want[oid], rtol=0, atol=1e-8)
        split = epm.declare_split(cross_design(), "background")
        self.assertEqual(split["roles"]["train-transport-cross"], len(ALL_PAIRS))
        self.assertTrue(all(i in model["background"]["training_ids"] for i in split["training"]))

    def test_cross_truth_fails_with_diagonal_curvature_only(self):
        truth = CrossTruth(**self.TRUTH)
        model = build(truth, dm=False, design=cross_design(pairs=[]), spec=self.spec_full(cross=False))[0]
        self.assertFalse(model["accuracy"]["passed"])

    def test_symmetric_pair_cancels_mixed_third_order(self):
        truth = CrossTruth(pairs=[], mixed3=0.01)
        model = build(truth, dm=False, design=cross_design(signs=((1, 1), (-1, -1)), n_th=16), spec=self.spec_full())[0]
        c01 = model["background"]["cross"]["pairs"].index([T[0], T[1]])
        vals = [row[c01] for row in model["background"]["cross"]["values"]["p"]]
        np.testing.assert_allclose(vals, 0.0, atol=1e-9)
        one = build(truth, dm=False, design=cross_design(), spec=self.spec_full())[0]
        self.assertGreater(abs(one["background"]["cross"]["values"]["p"][0][c01]), 1e-3)   # one-sided: contaminated

    def test_refusals(self):
        truth = CrossTruth(**self.TRUTH)
        with self.assertRaisesRegex(epm.InputError, "transport_cross: true"):
            build(truth, dm=False, design=cross_design(), spec=self.spec_full(cross=False))
        with self.assertRaisesRegex(epm.InputError, "no train-transport-cross point"):
            build(truth, dm=False, design=cross_design(pairs=ALL_PAIRS[1:]), spec=self.spec_full())
        three = {"id": "BG X three", "role": "train-transport-cross",
                 "z": pull_in({**ZERO, T[0]: 0.5, T[1]: 0.5, T[2]: 0.5})}
        with self.assertRaisesRegex(epm.InputError, "exactly two"):
            build(truth, dm=False, design=cross_design(extra=[three]), spec=self.spec_full())

    def test_spec_and_design_checks(self):
        bad = self.spec_full()
        bad["transport_curvature"] = [T[0]]
        self.assertTrue(epm.check_coordinates(bad))
        bad["transport_cross"] = "yes"
        self.assertTrue(epm.check_coordinates(bad))
        self.assertEqual(epm.check_coordinates(self.spec_full()), [])
        sten, _ = stencil("DM")
        dm = to_design(sten + cross_points(ALL_PAIRS[:1]))
        self.assertTrue(any("train-transport-cross" in x for x in epm.check_design(dm, "dm")))
        self.assertNotIn("train-transport-cross", epm.declare_split(to_design(background_points()),
                                                                      "background")["roles"])

    def test_convert_design_reads_the_record_declaration(self):
        rec = synthetic_record()
        fam = rec["families"]["BIGLIKE"]
        fam["transport_curvature"], fam["transport_cross"] = "all", True
        spec, _ = epm.convert_design_record(rec, "BIGLIKE", {"V_A_kms": 10.0, "L_kpc": 4.0})
        self.assertEqual(spec["transport_curvature"], epm.coordinate_names(spec, "transport"))
        self.assertIs(spec["transport_cross"], True)
        fam["transport_curvature"], fam["transport_cross"] = [3, 4], None
        spec, _ = epm.convert_design_record(rec, "BIGLIKE", {"V_A_kms": 10.0, "L_kpc": 4.0})
        self.assertEqual(spec["transport_curvature"], ["zT_e3", "zT_e4"])
        self.assertNotIn("transport_cross", spec)
        fam["transport_curvature"] = [9]
        with self.assertRaises(epm.InputError):
            epm.convert_design_record(rec, "BIGLIKE", {"V_A_kms": 10.0, "L_kpc": 4.0})


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class Split(unittest.TestCase):
    def setUp(self):
        self.design = to_design(background_points())

    def test_held_out_set_is_the_declared_roles(self):
        s = epm.declare_split(self.design, "background")
        roles = {p["id"]: p["role"] for p in self.design["points"]}
        self.assertEqual(set(s["held_out"]), {i for i, r in roles.items() if r.startswith("heldout")})
        self.assertEqual((s["n_total"], s["n_held_out"]), (72, 16))
        self.assertGreaterEqual(s["n_held_out"], 0.2 * s["n_total"])      # n_heldout >= 0.2 x n_total
        self.assertEqual(s["roles"], {"train-transport": 15, "train-source": 41, "heldout-transport": 3,
                                      "heldout-source": 11, "heldout-joint": 2})
        self.assertFalse(set(s["held_out"]) & set(s["training"]))
        self.assertEqual(set(s["held_out"]) | set(s["training"]), set(roles))
        self.assertEqual(s, epm.declare_split(copy.deepcopy(self.design), "background"))

    def test_fewer_than_20_percent_held_out_is_refused(self):
        thin = {"points": [p for p in self.design["points"] if p["role"] != "heldout-source"]}   # 5 of 61
        with self.assertRaisesRegex(epm.InputError, "n_heldout >= 0.2 x n_total"):
            epm.declare_split(thin, "background")

    def test_split_fixed_before_outputs(self):
        """The split is a function of the design's roles: it takes no outputs, and training with other held-out
        outputs gives the same split and the same fitted coefficients."""
        truth = Truth()
        m1, _, s1, *_ = build(truth, dm=False, design=self.design)
        m2, _, s2, *_ = build(truth, dm=False, design=self.design,
                              mutate_held=lambda v: {k: [3.0 * x for x in xs] for k, xs in v.items()})
        self.assertEqual(s1, s2)
        self.assertEqual(m1["background"], m2["background"])        # held-out runs never enter the fit
        self.assertTrue(m1["accuracy"]["passed"])
        self.assertFalse(m2["accuracy"]["passed"])

    def test_tampered_split_or_changed_roles_are_refused(self):
        truth = Truth()
        _, design, split, runs, targets, _ = build(truth, dm=False, design=self.design)
        bad = copy.deepcopy(split)
        moved = bad["held_out"].pop()
        bad["training"] = sorted(bad["training"] + [moved])
        with self.assertRaises(epm.InputError):
            epm.train(SPEC, targets, design, bad, runs)
        other = copy.deepcopy(design)
        next(p for p in other["points"] if p["role"] == "heldout-source")["role"] = "train-source"
        with self.assertRaisesRegex(epm.InputError, "another design"):
            epm.train(SPEC, targets, other, split, runs)

    def test_dm_design(self):
        dsten, _ = stencil("DM")
        d = to_design(dsten + random_points(4, 5, "DM TH", "heldout-transport", False, True))
        self.assertEqual(epm.declare_split(d, "dm")["n_held_out"], 4)              # 4 >= 0.2 x 19
        with self.assertRaises(epm.InputError):                                    # 3 < 0.2 x 18
            epm.declare_split(to_design(dsten + random_points(3, 5, "DM TH", "heldout-transport", False, True)), "dm")
        with self.assertRaisesRegex(epm.InputError, "no train-source"):
            epm.declare_split(to_design(dsten + random_points(4, 5, "DM S", "train-source", True, False)
                                        + random_points(5, 6, "DM TH", "heldout-transport", False, True)), "dm")


def synthetic_record():
    """A SYNTHETIC design record with the structure of P2-R4's p2-bg-design-1 for one family 'BIGLIKE': A_T, t0, A_S,
    s0 (Delta u = A z, A A^T = Sigma), the transport names with 'ln(...)' and the held V_A axis, and points with label,
    role, z_T, dV_A_kms and z_S (T with one shortened step, TH, S, SH, J)."""
    rng = np.random.default_rng(20)

    def factor(sig):
        a = rng.normal(size=(len(sig), len(sig)))
        c = np.eye(len(sig)) + 0.3 * (a @ a.T) / len(sig)
        d = np.sqrt(np.diag(c))
        w, v = np.linalg.eigh(c / np.outer(d, d) * np.outer(sig, sig))
        return (v * np.sqrt(w)).tolist(), (v @ np.diag(w) @ v.T).tolist()

    a_t, sig_t = factor([0.1, 0.02, 3.0, 0.5, 0.1])
    a_s, sig_s = factor([0.04, 0.04, 0.05, 0.06, 0.08])
    fam = {"record": "SYNTHETIC", "transport_coordinates": ["ln(D0_cm2_s)", "delta", "V_c_kms", "R_break_gv",
                                                            "delta_below", "V_A_kms (held, +-1.37)"],
           "Sigma_T": sig_t, "t0": [math.log(3e28), 0.5, 2.0, 3.6, -0.2], "A_T": a_t,
           "source_coordinates": ["gamma_inj_H", "gamma_inj_He", "delta_gamma_inj", "ln(abund_H)", "ln(abund_He)"],
           "Sigma_S": sig_s, "s0": [2.44, 2.36, 0.23, math.log(80.0), math.log(25.0)], "A_S": a_s, "points": []}
    pts = fam["points"]
    zero5 = [0.0] * 5

    def add(label, role, zt=zero5, dva=0.0, zs=zero5):
        pts.append({"label": f"BIGLIKE {label}", "role": role, "z_T": list(zt), "dV_A_kms": dva, "z_S": list(zs)})

    at, as_ = np.array(a_t), np.array(a_s)
    vc = lambda zt: fam["t0"][2] + (at @ np.array(zt))[2]                    # noqa: E731  V_c_kms
    dg = lambda zs: fam["s0"][2] + (as_ @ np.array(zs))[2]                   # noqa: E731  delta_gamma_inj

    def pulled(z, ok):                                                        # toward the centre along the ray
        f = 1.0
        while not ok([f * x for x in z]):
            f *= 0.98
        return [f * x for x in z]

    add("T centre", "train-transport")
    shortened = 0
    for k in range(5):
        for sign in (1, -1):
            h = 1.0
            if vc([sign if j == k else 0.0 for j in range(5)]) < 0:          # V_c >= 0, as BIG's direction 4
                h = 0.98 * fam["t0"][2] / abs(at[2][k])
                shortened += 1
            zt = list(zero5)
            zt[k] = sign * h
            add(f"T e{k}{'+' if sign > 0 else '-'} h={h:.4f}", "train-transport", zt)
    assert shortened >= 1
    add("T V_A+", "train-transport", dva=1.37)
    add("T V_A-", "train-transport", dva=-1.37)
    ball = lambda: (lambda v: v / np.linalg.norm(v) * 1.5 * rng.uniform())(rng.normal(size=5)).tolist()  # noqa: E731
    t_ok, s_ok = (lambda z: vc(z) >= 0), (lambda z: 0 <= dg(z) <= 1)
    for i in range(3):
        add(f"TH {i}", "heldout-transport", pulled(ball(), t_ok), float(rng.uniform(-2.7, 2.7)))
    for i in range(41):
        add(f"S {i}", "train-source", zs=pulled(rng.uniform(-2.5, 2.5, 5).tolist(), s_ok))
    for i in range(11):
        add(f"SH {i}", "heldout-source", zs=pulled(rng.uniform(-2.5, 2.5, 5).tolist(), s_ok))
    for i in range(2):
        add(f"J {i}", "heldout-joint", pulled(ball(), t_ok), float(rng.uniform(-2.7, 2.7)),
            pulled(rng.uniform(-2.5, 2.5, 5).tolist(), s_ok))
    return {"rule": "SYNTHETIC P2-R4-like", "families": {"BIGLIKE": fam}}


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class DesignRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = synthetic_record()
        cls.spec, cls.design = epm.convert_design_record(cls.record, "BIGLIKE", {"V_A_kms": 10.0, "L_kpc": 4.0})
        cls.s = epm.coordinate_names(cls.spec, "source")
        cls.t = epm.coordinate_names(cls.spec, "transport")

    def truth_ln(self, cross=0.0):
        rng = np.random.default_rng(3)
        a, b, g = rng.uniform(-2, 2, 4), rng.normal(scale=0.05, size=(4, 5)), rng.normal(scale=0.03, size=(4, 6))
        c = rng.normal(scale=0.01, size=(4, 5, 5))

        def ln(params):
            z = epm.to_coordinates(self.spec, params)
            zs, zt = np.array([z[k] for k in self.s]), np.array([z[k] for k in self.t])
            return a + b @ zs + np.einsum("kij,i,j->k", c, zs, zs) + g @ zt + cross * zs[0] * zt[0]
        return ln

    def train(self, cross=0.0):
        ln = self.truth_ln(cross)
        obs = [{"id": "pbar/p", "axis": "rigidity", "unit": "GV", "edges": [1.0, 3.0, 10.0, 30.0, 100.0]}]
        runs = {p["id"]: {"observables": {"pbar/p": [float(x) for x in np.exp(ln(p["params"]))]}}
                for p in self.design["points"]}
        centre = next(p for p in self.design["points"] if p.get("centre"))
        targets = {"observables": obs, "sigma_data": {"pbar/p": [0.02 * v for v in
                                                                runs[centre["id"]]["observables"]["pbar/p"]]}}
        split = epm.declare_split(self.design, "background")
        return epm.train(self.spec, targets, self.design, split, runs), split

    def test_converter_keeps_labels_roles_and_whitening(self):
        fam = self.record["families"]["BIGLIKE"]
        self.assertEqual([p["id"] for p in self.design["points"]], [p["label"] for p in fam["points"]])
        self.assertEqual([p["role"] for p in self.design["points"]], [p["role"] for p in fam["points"]])
        self.assertEqual([p["id"] for p in self.design["points"] if p.get("centre")], ["BIGLIKE T centre"])
        for p, r in zip(self.design["points"], fam["points"]):
            z = epm.to_coordinates(self.spec, p["params"])
            np.testing.assert_allclose([z[k] for k in self.t[:5]], r["z_T"], atol=1e-9)
            np.testing.assert_allclose([z[k] for k in self.s], r["z_S"], atol=1e-9)
            self.assertAlmostEqual(z["zT_V_A"] * 1.37, r["dV_A_kms"], places=9)
            self.assertEqual(epm.domain_status(self.spec, p["params"])[0], "inside", p["id"])
        self.assertEqual(self.spec["fixed"], {"L_kpc": 4.0})
        self.assertEqual(self.spec["domain"]["parameters"]["delta_gamma_inj"], [0.0, 1.0])

    def test_role_split_and_additive_model_on_joint_points(self):
        model, split = self.train()
        self.assertEqual(split["roles"]["heldout-joint"], 2)
        self.assertEqual((split["n_total"], split["n_held_out"]), (70, 16))
        acc = model["accuracy"]["background"]
        held = {r["id"] for r in acc["points"]}
        self.assertEqual(held, set(split["held_out"]))
        self.assertTrue({"BIGLIKE J 0", "BIGLIKE J 1"} <= held)
        self.assertTrue(acc["passed"], acc["worst"])
        steps = model["background"]["steps"]
        self.assertTrue(any(abs(v["h_plus"] - v["h_minus"]) > 0.01 for v in steps.values()), steps)   # shortened
        self.assertAlmostEqual(steps["zT_V_A"]["h_plus"], 1.0, places=9)
        # J points: transport and sources both off centre, evaluated as Q(z_S) + J.(z_T): exact for an additive truth
        ln = self.truth_ln()
        for p in self.design["points"]:
            if p["role"] == "heldout-joint":
                got = epm.background_ln(model, epm.to_coordinates(self.spec, p["params"]))["pbar/p"]
                np.testing.assert_allclose(got, ln(p["params"]), atol=1e-8)

    def test_a_source_transport_cross_term_fails_only_at_joint_points(self):
        model, _ = self.train(cross=0.05)
        rows = {r["id"]: r for r in model["accuracy"]["background"]["points"]}
        failed = sorted(i for i, r in rows.items() if not r["passed"])
        self.assertEqual(failed, ["BIGLIKE J 0", "BIGLIKE J 1"])
        self.assertFalse(model["accuracy"]["passed"])

    def test_declared_source_box_of_a_local_design(self):
        """P2-R6: a local design record declares its source box (2.5); transport keeps |z| <= 3 and the ball."""
        rec = copy.deepcopy(self.record)
        fam = rec["families"]["BIGLIKE"]
        fam["source_box"] = 2.5
        fam["points"] = [p for p in fam["points"] if max(abs(x) for x in p["z_S"]) <= 2.5]
        spec, design = epm.convert_design_record(rec, "BIGLIKE", {"V_A_kms": 10.0, "L_kpc": 4.0})
        for c in self.s:
            self.assertEqual(spec["domain"]["box"][c], [-2.5, 2.5])
        for c in self.t[:5]:
            self.assertEqual(spec["domain"]["box"][c], [-3.0, 3.0])
        centre = next(p for p in design["points"] if p.get("centre"))
        blk = spec["blocks"][0]
        a = np.linalg.inv(np.array(blk["whitening"]))[:, 0]          # du = a gives dz = e_0
        for f in (2.4, 2.6):
            p = dict(centre["params"])
            for k, (n, t) in enumerate(zip(blk["parameters"], blk["transforms"])):
                u = (math.log(p[n]) if t == "log" else p[n]) + f * a[k]
                p[n] = math.exp(u) if t == "log" else u
            self.assertAlmostEqual(epm.to_coordinates(spec, p)[self.s[0]], f, places=9)
            self.assertEqual(self.s[0] in epm.domain_status(spec, p)[1], f > 2.5)
        for bad in (0.0, 3.5, True, "2.5"):
            fam["source_box"] = bad
            with self.assertRaises(epm.InputError):
                epm.convert_design_record(rec, "BIGLIKE", {"V_A_kms": 10.0, "L_kpc": 4.0})

    def test_command_line_convert_design(self):
        with tempfile.TemporaryDirectory() as scratch:
            d = Path(scratch)
            (d / "rec.json").write_text(json.dumps(self.record), encoding="utf-8")
            (d / "fixed.json").write_text(json.dumps({"V_A_kms": 10.0, "L_kpc": 4.0}), encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", str(MODEL_SCRIPT), "convert-design", "--record", str(d / "rec.json"),
                                "--family", "BIGLIKE", "--fixed", str(d / "fixed.json"), "--out-coordinates",
                                str(d / "c.json"), "--out-design", str(d / "d.json")],
                               capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(json.loads((d / "d.json").read_text()), json.loads(json.dumps(self.design)))
            r = subprocess.run([sys.executable, "-I", str(MODEL_SCRIPT), "convert-design", "--record", str(d / "rec.json"),
                                "--family", "BIGLIKE", "--out-coordinates", str(d / "c2.json"), "--out-design",
                                str(d / "d2.json")], capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 2, r.stdout)                   # V_A axis without its centre


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class Domain(unittest.TestCase):
    def test_same_verdicts_as_check_surrogate_domain(self):
        import check_surrogate_domain as csd

        rng = np.random.default_rng(4)
        pts = [to_params({**{c: float(rng.uniform(-3.6, 3.6)) for c in S},
                          **{c: float(rng.uniform(-1.6, 1.6)) for c in T}}) for _ in range(200)]
        rep = csd.check(epm.domain_payload(SPEC, pts))
        self.assertEqual(rep["method"], "box-only")
        ours = [epm.domain_status(SPEC, p)[0] for p in pts]
        self.assertEqual([r["status"] for r in rep["queries"]], ours)
        self.assertGreater(ours.count("inside"), 5)
        self.assertGreater(ours.count("outside"), 5)

    def test_each_constraint(self):
        zero = {c: 0.0 for c in S + T}
        cases = {"inside": (zero, "inside"),
                 "|z_S| > 3": ({**zero, "zS_gamma_inj_H": 3.01}, "zS_gamma_inj_H"),
                 "outside the 2-sigma transport ball, every |z| < 3": (
                     {**zero, "zT_1": 1.5, "zT_2": 1.5}, "norm_transport"),
                 "V_A beyond 2 x 1.37 km/s": ({**zero, "zT_V_A": 2.05}, "zT_V_A")}
        for name, (z, feature) in cases.items():
            with self.subTest(name):
                status, feats = epm.domain_status(SPEC, to_params(z))
                self.assertEqual(status, "inside" if feature == "inside" else "outside")
                if feature != "inside":
                    self.assertIn(feature, feats)
        params = to_params(zero)
        params["delta_gamma_inj"] = -1e-6                       # the physical bound delta_gamma_inj >= 0
        self.assertIn("delta_gamma_inj", epm.domain_status(SPEC, params)[1])


def write_artifact(model: dict, folder: Path, name="model") -> Path:
    model_bytes = (json.dumps(model, indent=1, sort_keys=True) + "\n").encode()
    (folder / f"{name}.json").write_bytes(model_bytes)
    summary = epm.run_summary(model, f"{name}.json", model_bytes)
    (folder / f"{name}.summary.json").write_text(json.dumps(summary), encoding="utf-8")
    out = folder / f"{name}.ml-artifact.json"
    res = subprocess.run([sys.executable, str(WRITE_ML), "--run-summary", str(folder / f"{name}.summary.json"),
                          "--output-semantics", "regression-value", "--artifact-id", f"ml-emulator-pbar-{name}",
                          "--objective", "SYNTHETIC emulator-pbar test model", "--out", str(out)],
                         capture_output=True, text=True, cwd=folder, timeout=120)
    if res.returncode != 0:
        raise AssertionError(res.stdout + res.stderr)
    return out


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class Provider(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.truth = Truth()
        cls.model = build(cls.truth)[0]
        cls.artifact = write_artifact(cls.model, cls.dir)
        cls.emu = epp.PbarEmulator(cls.artifact)
        cls.decl = epp.declaration(cls.emu)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def request(self, points, observables=None):
        obs = observables or [{"id": o["id"], "axis": "rigidity", "unit": "GV",
                               "bins": [[a, b] for a, b in zip(o["edges"], o["edges"][1:])]} for o in OBS]
        return {"protocol": "cr-provider/1", "provider": "emulator-pbar", "provider_version": self.decl["version"],
                "transport": None, "points": points, "observables": obs, "want": ["lis"]}

    def answer(self, req, allow_outside=False):
        resp = epp.emulator_respond(req, self.decl, self.emu, allow_outside)
        self.assertEqual(check_response(resp, req), [])
        for res in resp["results"]:
            self.assertEqual(check_semantics(res, req, self.decl), [])
        return resp

    def test_declaration_is_valid_and_model_specific(self):
        self.assertEqual(check_declaration(self.decl), [])
        self.assertTrue(self.decl["version"].startswith("0.1.0+model."))
        self.assertEqual(self.decl["axes"], ["rigidity"])

    def test_values_inside_the_domain(self):
        p = to_params({c: 0.3 for c in S} | {c: 0.2 for c in T})
        resp = self.answer(self.request([p]))
        self.assertEqual(resp["status"], "ok")
        want = self.truth.values(z_of(p))
        for pred, o in zip(resp["results"][0]["predictions"], OBS):
            np.testing.assert_allclose(pred["values"]["values"], want[o["id"]], rtol=1e-8)
        self.assertIn("synthetic", resp["results"][0]["labels"])

    def test_out_of_domain_points_are_refused(self):
        zero = {c: 0.0 for c in S + T}
        bad = [to_params({**zero, "zS_ln_abund_He": 3.2}),            # |z| > 3
               to_params({**zero, "zT_3": 1.6, "zT_4": 1.6}),            # outside the 2-sigma transport ball
               to_params({**zero, "zT_V_A": -2.2})]                       # V_A beyond 2 x 1.37 km/s
        for p in bad:
            self.assertEqual(epm.domain_status(SPEC, p)[0], "outside")
        resp = self.answer(self.request(bad + [to_params(zero)]))
        self.assertEqual(resp["status"], "incomplete")
        self.assertEqual([r.get("reason") for r in resp["results"]], ["out-of-domain"] * 3 + [None])
        loose = self.answer(self.request(bad[1:2]), allow_outside=True)
        self.assertIn("outside-validated-range", loose["results"][0]["labels"])

    def test_dm_exactly_linear_in_sigmav(self):
        p = to_params({c: 0.1 for c in S} | {c: -0.2 for c in T})
        base = self.answer(self.request([p]))["results"][0]["predictions"]
        r1 = self.answer(self.request([dict(p, dm_mass_gev=100.0, dm_sigmav_cm3_s=2e-26)]))["results"][0]["predictions"]
        r2 = self.answer(self.request([dict(p, dm_mass_gev=100.0, dm_sigmav_cm3_s=6e-26)]))["results"][0]["predictions"]
        for b, x1, x2, o in zip(base, r1, r2, OBS):
            e1 = np.array(x1["values"]["values"]) - np.array(b["values"]["values"])
            e2 = np.array(x2["values"]["values"]) - np.array(b["values"]["values"])
            if o["id"] in TEMPLATES["observables"]:
                self.assertTrue(np.all(e1 > 0))
                np.testing.assert_allclose(e2, 3.0 * e1, rtol=1e-9)
            else:
                np.testing.assert_array_equal(e1, 0.0)
        # the excess itself, from the model functions, is exactly proportional
        t = epm.dm_template(self.model, 100.0)
        z = z_of(p)
        a, b = epm.dm_excess(self.model, t, z, 1e-26), epm.dm_excess(self.model, t, z, 7e-26)
        for k in a:
            np.testing.assert_allclose(b[k], [7.0 * x for x in a[k]], rtol=1e-14)
        # truth: excess at the reference sigmav recovered (linear truth)
        np.testing.assert_allclose(epm.dm_excess(self.model, t, z, 3e-26)["pbar"], self.truth.excess(z)["pbar"],
                                   rtol=1e-8)

    def test_dm_mass_without_template_is_refused(self):
        p = dict(to_params({c: 0.0 for c in S + T}), dm_mass_gev=200.0, dm_sigmav_cm3_s=3e-26)
        resp = self.answer(self.request([p]))
        self.assertEqual(resp["results"][0]["reason"], "out-of-domain")

    def test_dm_nonlinear_truth_fails_accuracy(self):
        model = build(Truth(dm_curv=0.2))[0]
        self.assertTrue(model["accuracy"]["background"]["passed"])
        self.assertFalse(model["accuracy"]["dm"]["passed"])
        self.assertFalse(model["accuracy"]["passed"])

    def test_failed_or_tampered_model_is_refused(self):
        failed = build(Truth(cubic=0.02), dm=False)[0]
        with self.assertRaisesRegex(epp.ModelError, "failed its declared accuracy"):
            epp.PbarEmulator(write_artifact(failed, self.dir, "failed"))
        lying = copy.deepcopy(failed)
        lying["accuracy"]["passed"] = True                                # a verdict its numbers contradict
        with self.assertRaisesRegex(epp.ModelError, "does not hold when re-evaluated"):
            epp.PbarEmulator(write_artifact(lying, self.dir, "lying"))
        looser = copy.deepcopy(self.model)
        looser["accuracy_rule"] = dict(looser["accuracy_rule"], background=dict(
            looser["accuracy_rule"]["background"], max=0.5))
        with self.assertRaisesRegex(epp.ModelError, "another accuracy rule"):
            epp.PbarEmulator(write_artifact(looser, self.dir, "looser"))
        art = self.dir / "model.ml-artifact.json"
        (self.dir / "model.json").write_bytes((self.dir / "model.json").read_bytes() + b" ")
        try:
            with self.assertRaisesRegex(epp.ModelError, "model_hash"):
                epp.PbarEmulator(art)
        finally:
            (self.dir / "model.json").write_bytes((self.dir / "model.json").read_bytes()[:-1])

    def test_unsupported_bins_and_transport(self):
        req = self.request([to_params({c: 0.0 for c in S + T})],
                           [{"id": "pbar", "axis": "rigidity", "unit": "GV", "bins": [[1.5, 2.0]]}])
        self.assertEqual(self.answer(req)["reason"], "unsupported-observable")
        sub = self.request([to_params({c: 0.0 for c in S + T})],
                           [{"id": "pbar", "axis": "rigidity", "unit": "GV", "bins": [[2.0, 5.0], [5.0, 10.0]]}])
        self.assertEqual(self.answer(sub)["status"], "ok")
        req = self.request([to_params({c: 0.0 for c in S + T})])
        req["transport"] = {"family": "other"}
        self.assertEqual(self.answer(req)["reason"], "out-of-domain")

    def test_command_line_with_the_artifact(self):
        env = dict(os.environ, **{epp.ARTIFACT_ENV: str(self.artifact)})
        req = self.request([to_params({c: 0.0 for c in S + T})])
        (self.dir / "req.json").write_text(json.dumps(req), encoding="utf-8")
        res = subprocess.run([sys.executable, "-I", str(PROVIDER), "--request", str(self.dir / "req.json"),
                              "--response", str(self.dir / "resp.json")], capture_output=True, text=True, env=env,
                             timeout=120)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        resp = json.loads((self.dir / "resp.json").read_text(encoding="utf-8"))
        self.assertEqual(check_response(resp, req), [])
        dec = subprocess.run([sys.executable, "-I", str(PROVIDER), "--declaration"], capture_output=True, text=True,
                             env=env, timeout=120)
        self.assertEqual(json.loads(dec.stdout)["declaration"], json.loads(json.dumps(self.decl)))
        no_model = {k: v for k, v in os.environ.items() if k != epp.ARTIFACT_ENV}
        res = subprocess.run([sys.executable, "-I", str(PROVIDER), "--request", str(self.dir / "req.json"),
                              "--response", str(self.dir / "resp2.json")], capture_output=True, text=True,
                             env=no_model, timeout=120)
        self.assertEqual(res.returncode, 1)
        self.assertEqual(json.loads((self.dir / "resp2.json").read_text())["reason"], "provider-error")


@unittest.skipUnless(HAVE, "numpy and scipy are needed")
class CommandLineTraining(unittest.TestCase):
    def test_declare_split_then_train(self):
        truth = Truth()
        _, design, split, runs, targets, dm = build(truth)
        with tempfile.TemporaryDirectory() as scratch:
            d = Path(scratch)
            files = {"coords.json": SPEC, "targets.json": targets, "design.json": design, "runs.json": runs,
                     "dm-design.json": dm[0], "dm-runs.json": dm[2], "templates.json": dm[3]}
            for name, doc in files.items():
                (d / name).write_text(json.dumps(doc), encoding="utf-8")
            for kind, des in (("background", "design.json"), ("dm", "dm-design.json")):
                r = subprocess.run([sys.executable, "-I", str(MODEL_SCRIPT), "declare-split", "--design",
                                    str(d / des), "--kind", kind, "--out", str(d / f"{kind}-split.json")],
                                   capture_output=True, text=True, timeout=120)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(json.loads((d / "background-split.json").read_text()), split)
            args = [sys.executable, "-I", str(MODEL_SCRIPT), "train", "--coordinates", str(d / "coords.json"),
                    "--targets", str(d / "targets.json"), "--background-design", str(d / "design.json"),
                    "--background-split", str(d / "background-split.json"), "--background-runs", str(d / "runs.json"),
                    "--dm-design", str(d / "dm-design.json"), "--dm-split", str(d / "dm-split.json"),
                    "--dm-runs", str(d / "dm-runs.json"), "--dm-templates", str(d / "templates.json"),
                    "--out-model", str(d / "m.json"), "--out-summary", str(d / "s.json")]
            r = subprocess.run(args, capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(json.loads(r.stdout)["status"], "passed")
            r = subprocess.run(args[:-4] + ["--background-split", str(d / "dm-split.json"), "--out-model",
                                             str(d / "m2.json"), "--out-summary", str(d / "s2.json")],
                               capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


class Registry(unittest.TestCase):
    def test_registry_builds_with_emulator_pbar(self):
        r = subprocess.run([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--check"],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        ids = {p["id"]: p["version"] for p in json.loads(r.stdout)["providers"]}
        self.assertEqual(ids.get("emulator-pbar"), "0.1.0")

    def test_static_declaration_without_model(self):
        decl = epp.declaration()
        self.assertEqual(check_declaration(decl), [])
        self.assertEqual(decl["entrypoint"], "assets/emulator_pbar_provider.py")
        self.assertNotIn("modulation", decl)


if __name__ == "__main__":
    unittest.main()

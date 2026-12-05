"""Task g4sim-digi WP2: HEAD's g4sim evaluator (adapters/geant4/assets/g4sim_simcal_eval.py) against the copy of the
base commit f744e72b0 (tests/core/simcal_g4sim_eval_base_f744e72b.py), bit for bit (float.hex equality), on synthetic
batches: timing on and off, couplings quantile and g4sim, PDE routes 2_1 and 3, moved theta (re-digitization, LY by
analytic reweighting, k_B with its bound shift, the source), through evaluate, resample and evaluate_from. Every field
the base returns is compared; HEAD may add only the `digitizer` field (WP5 item 6), left out here and from the hash.

The SHA-256 of the base outputs was computed at f744e72b0 in the baseline Slurm job and is asserted where the recorded
(Python, NumPy, SciPy, machine, CPU model, SIMD targets) match; elsewhere that one test skips with the reason (NumPy picks
float64 exp/log code by CPU feature, and the outputs pass through scipy). The base comparison runs everywhere.

  python tests/core/test_simcal_g4sim_eval_base.py --hash      prints the hash and its environment tuple (one JSON line)
Synthetic: no Geant4."""
from __future__ import annotations

import copy
import hashlib
import json
import platform
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "adapters" / "geant4" / "assets"))

import simcal_g4sim_eval_base_f744e72b as BASE  # noqa: E402
import simcal_g4sim_eval_fixtures as GE  # noqa: E402
import simcal_pde_fixtures as P  # noqa: E402
import g4sim_simcal_eval as HEAD  # noqa: E402

# The hash of the base outputs and the environment it was computed in (baseline Slurm job of task g4sim-digi; see the
# task card): Slurm job 8206273, 2026-12-05.
RECORDED = {
    "environment": {
        "cpu": "AMD EPYC 9654 96-Core Processor",
        "machine": "x86_64",
        "numpy": "2.2.2",
        "python": "3.13.2",
        "scipy": "1.16.1",
        "simd": {
            "baseline": [
                "SSE",
                "SSE2",
                "SSE3"
            ],
            "dispatch_found": [
                "AVX",
                "AVX2",
                "AVX512CD",
                "AVX512F",
                "AVX512_CLX",
                "AVX512_CNL",
                "AVX512_ICL",
                "AVX512_SKX",
                "F16C",
                "FMA3",
                "POPCNT",
                "SSE41",
                "SSE42",
                "SSSE3"
            ]
        }
    },
    "sha256": "8e493ee71ad44d3a6ff14b3679aeb51bcd7d06c62eb6f5e2b1581d11290e145d"
}

OBSERVABLES = GE.OBSERVABLES + [
    {"name": "q_mean", "quantity": "charge", "functional": "mean"},
    {"name": "code_frac", "quantity": "code", "functional": "fraction", "threshold": 3.0, "channels": [0]},
    {"name": "pe_v1", "quantity": "photoelectrons", "functional": "mean", "volumes": [1]},
    {"name": "vis_v2", "quantity": "edep_visible", "functional": "std", "volumes": [2]}]


def _plan(coupling="quantile", timing=False, pde=None, ly_reweight=False, events=48):
    batches = {"nominal": GE.batch(101, 0, events, use="fit"), "other": GE.batch(202, 0, events // 2, use="reference")}
    plan = GE.plan(batches, **({"methods": {"light_yield": "analytic-reweighting"}} if ly_reweight else {}))
    spec = plan["evaluator"]
    spec["coupling"] = coupling
    spec["observables"] = copy.deepcopy(OBSERVABLES)
    if ly_reweight:                            # the Poisson interval of Table 2: means below 10 photons per bin
        spec["documents"]["pipeline"]["stages"][0]["parameters"]["light_yield_per_MeV"]["value"] = 50.0
    if timing:
        pars = spec["documents"]["pipeline"]["stages"][0]["parameters"]
        pars["decay_ns"] = {"value": 20.0, "source_of_facts": "synthetic"}
        pars["transit_ns"] = {"value": 1.5, "source_of_facts": "synthetic"}
    if pde is not None:
        spec["pde"] = pde
    return plan


_RUN = {}


def _route3():
    if "run" not in _RUN:
        _RUN["run"] = P.run(4000, seed=9)
    ph, pr, emitted, detected = _RUN["run"]
    return ph, pr, P.build_map(emitted, detected)


def scenarios():
    """(name, plan, theta points) of the comparison; every plan is evaluated by both modules."""
    th = [{}, {"light_yield": 230.0}, {"gain": 1.3}, {"birks": 0.13}, {"beam_mean": "520"},
          {"light_yield": 180.0, "gain": 0.8, "birks": 0.09}]
    out = [("quantile", _plan("quantile"), th),
           ("g4sim", _plan("g4sim"), th),
           ("g4sim-timing", _plan("g4sim", timing=True), th[:4]),
           ("ly-reweighted", _plan("quantile", ly_reweight=True), [{}, {"light_yield": 55.0}, {"light_yield": 45.0, "beam_mean": "480"}]),
           ("pde-2_1", _plan("g4sim", pde={"parameter": "pde", "route": "2_1", "component": 1, "nominal": 1.0}),
            [{}, {"pde": 0.4}, {"pde": 0.7, "gain": 1.2}])]
    ph, pr, light = _route3()
    for coupling in ("quantile", "g4sim"):
        plan = _plan(coupling, pde={"route": "3", "photons": ph, "primaries": pr, "centre_mm": P.CENTRE,
                                    "table": P.pde_table(), "parameter": "pde", "pointer": "/pde/table/value/3"})
        plan["evaluator"]["documents"]["maps"]["light"] = light
        out.append((f"pde-3-{coupling}", plan, [{}, {"pde": 0.9}, {"pde": 0.3, "light_yield": 220.0}]))
    return out


def run_module(module) -> dict:
    """Every scenario through one module's G4simEvaluator: evaluate at each theta, the k_B bound shift, resample of a
    response stage on the other batch and evaluate_from its rows."""
    out = {}
    for name, plan, thetas in scenarios():
        plan = copy.deepcopy(plan)
        e = module.G4simEvaluator(plan["evaluator"], plan)
        res = []
        for theta in thetas:
            res.append(["evaluate", theta, e.evaluate(theta)])
            res.append(["evaluate-other", theta, e.evaluate(theta, seeds={"batch": "other"})])
        res.append(["bound+1", e.birks_bound_shift({"birks": 0.12}, 1)])
        res.append(["bound-1", e.birks_bound_shift({"birks": 0.12}, -1)])
        for theta in thetas[:3]:
            s = e.resample("response", theta, None, None, "nominal", None, {"batch": "other"})
            res.append(["resample", theta, s])
            res.append(["evaluate_from", theta, e.evaluate_from("response", s, theta, None, None, "nominal",
                                                                {"batch": "other"})])
        out[name] = res
    return out


def exact(x):
    """A structure whose equality is bit equality: floats as float.hex, arrays with their dtype, tuples marked."""
    if isinstance(x, dict):
        return {str(k): exact(v) for k, v in sorted(x.items(), key=lambda kv: str(kv[0])) if k != "digitizer"}
    if isinstance(x, np.ndarray):
        return {"ndarray": str(x.dtype), "shape": list(x.shape), "values": [exact(v) for v in x.ravel().tolist()]}
    if isinstance(x, tuple):
        return {"tuple": [exact(v) for v in x]}
    if isinstance(x, list):
        return [exact(v) for v in x]
    if isinstance(x, (bool, np.bool_)):
        return {"bool": bool(x)}
    if isinstance(x, (float, np.floating)):
        return {type(x).__name__: float(x).hex()}
    if isinstance(x, (int, np.integer)):
        return {type(x).__name__: int(x)}
    return x


def digest(outputs: dict) -> str:
    text = json.dumps(exact(outputs), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def environment() -> dict:
    import scipy
    cpu = ""
    try:
        cpu = next((ln.split(":", 1)[1].strip() for ln in Path("/proc/cpuinfo").read_text().splitlines()
                    if ln.startswith("model name")), "")
    except OSError:
        pass
    simd = {}
    try:
        from numpy._core._multiarray_umath import __cpu_baseline__, __cpu_dispatch__, __cpu_features__
        simd = {"baseline": list(__cpu_baseline__),
                "dispatch_found": sorted(f for f in __cpu_dispatch__ if __cpu_features__.get(f))}
    except ImportError:
        pass
    return {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
            "machine": platform.machine(), "cpu": cpu, "simd": simd}


class AgainstBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = run_module(BASE)
        cls.head = run_module(HEAD)

    def test_head_equals_base_bit_for_bit(self):
        self.assertEqual(sorted(self.base), sorted(self.head))
        for name in self.base:
            for i, (b, h) in enumerate(zip(self.base[name], self.head[name])):
                with self.subTest(scenario=name, call=i, what=b[0]):
                    self.assertEqual(exact(b), exact(h))
            self.assertEqual(len(self.base[name]), len(self.head[name]))

    def test_base_has_no_digitizer_field(self):
        for name, res in self.base.items():
            for item in res:
                if isinstance(item[-1], dict):
                    self.assertNotIn("digitizer", item[-1], name)

    def test_recorded_hash(self):
        if RECORDED is None:
            self.skipTest("the base hash is not recorded yet (baseline Slurm job of task g4sim-digi)")
        env = environment()
        if env != RECORDED["environment"]:
            self.skipTest(f"environment {env} differs from the recorded {RECORDED['environment']}")
        self.assertEqual(digest(self.base), RECORDED["sha256"])
        self.assertEqual(digest(self.head), RECORDED["sha256"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--hash"]:
        print(json.dumps({"sha256": digest(run_module(BASE)), "environment": environment()}, sort_keys=True))
        sys.exit(0)
    unittest.main()

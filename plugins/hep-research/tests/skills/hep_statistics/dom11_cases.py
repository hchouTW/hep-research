"""Fixed CLI cases of pdf_reweighting.py, hessian_profiling.py and eft_scan.py (hep-statistics DOM-11). SYNTHETIC.

DOM-11 connects the three tools to the shared model specification, applicability declarations and assumption ledger
"without rewriting the methods"; its acceptance is that the outputs are identical to those before the change apart from
the new ledger fields. The cases below were run at the package's fork point (49f2c40a0) to write
dom11_golden.json (python3 tests/skills/hep_statistics/dom11_cases.py write); test_dom11_engines.py reruns them and
compares. Each case is (tool, arguments, input document); the inputs are small constructed sets (replica sets with a
one-parameter truth, linear and non-linear Hessian toys, the T26 quadratic models) and the refusal and rejection inputs
of the tools' own tests.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
GOLDEN = Path(__file__).with_name("dom11_golden.json")
NEW_FIELDS = ("assumption_ledger",)  # the only top-level keys DOM-11 may add to an output


def _replicas(n_rep: int, seed: int, scale: float = 1.0) -> dict:
    import numpy as np
    rng = np.random.default_rng(seed)
    a = 1.0 + 0.2 * rng.standard_normal(n_rep)
    x = np.array([1.0, 2.0, 3.0])
    sig = np.array([0.15, 0.25, 0.35])
    return {"set": "toy", "kind": "replicas", "origin": "native-replicas", "predictions": (a[:, None] * x).tolist(),
            "data": (1.15 * x).tolist(), "covariance": (np.diag(sig ** 2) * scale).tolist(),
            "observables": {"a": a.tolist()}}


def _hessian(tol: float = 4.0, curvature: float = 0.0) -> dict:
    """y(z) = y0 + D z + curvature z^2 per point, members at z_k = +-1 (asymmetric pairs)."""
    import numpy as np
    rng = np.random.default_rng(5)
    n, k_ev = 6, 3
    y0 = rng.uniform(1, 2, n)
    d = rng.normal(0, 0.1, (n, k_ev))
    bend = curvature * np.abs(d)
    members = [y0]
    for k in range(k_ev):
        members += [y0 + d[:, k] + bend[:, k], y0 - d[:, k] + bend[:, k]]
    obs_d = rng.normal(0, 0.05, k_ev)
    obs = [1.0] + [v for k in range(k_ev) for v in (1.0 + obs_d[k], 1.0 - obs_d[k])]
    target = y0 + d @ np.array([0.8, -0.5, 0.2])
    cov = np.diag(rng.uniform(0.01, 0.02, n) ** 2)
    return {"set": "toy", "error_type": "hessian", "tolerance_delta_chi2": tol, "members": np.array(members).tolist(),
            "data": target.tolist(), "covariance": cov.tolist(), "observables": {"O": obs}}


M1 = {"b": [10.0], "n": [10], "I": [[-6.0]], "Q": [[[1.0]]], "grid": [[-3.0, 9.0, 121]]}
M2 = {"b": [10.0, 20.0], "n": [10, 20], "I": [[-6.0, 0.0], [0.0, 3.0]],
      "Q": [[[1.0, 0.0], [0.0, 0.0]], [[0.0, 0.0], [0.0, 0.0]]], "grid": [[-3.0, 9.0, 41], [-6.0, 6.0, 41]]}


def cases() -> dict:
    """{case id: (script, arguments with "{input}" for the input path, input document)}."""
    hand = {"set": "toy", "kind": "replicas", "origin": "native-replicas",
            "predictions": [[1.0, 2.0], [1.2, 1.9], [0.7, 2.4]], "data": [1.1, 2.1],
            "covariance": [[0.04, 0.0], [0.0, 0.09]]}
    rep = _replicas(60, 3)
    sharp = _replicas(60, 3, 1e-4)
    hes = _hessian()
    noinfo = dict(hes, covariance=[[v * 1e12 for v in row] for row in hes["covariance"]])
    dyn = dict(hes, dynamic_tolerance=[[1.0, 1.0], [5.0, 5.0], [3.0, 3.0]],
               covariance=[[v * 1e10 for v in row] for row in hes["covariance"]])
    notpd = [row[:] for row in hes["covariance"]]
    notpd[0][1] = notpd[1][0] = 10.0
    rw, hp, es = "pdf_reweighting.py", "hessian_profiling.py", "eft_scan.py"
    return {
        "rw-hand-nnpdf": (rw, ["{input}", "--weights", "nnpdf", "--min-replicas", "2"], hand),
        "rw-hand-gk": (rw, ["{input}", "--weights", "giele-keller", "--min-replicas", "2"], hand),
        "rw-synthetic": (rw, ["{input}", "--weights", "nnpdf", "--min-replicas", "20", "--unweight", "10"], rep),
        "rw-low-neff-user": (rw, ["{input}", "--weights", "nnpdf", "--min-replicas", "20", "--min-neff", "50"], sharp),
        "rw-low-neff-default": (rw, ["{input}", "--weights", "nnpdf", "--min-replicas", "20"], sharp),
        "rw-hessian-generated": (rw, ["{input}", "--weights", "giele-keller", "--min-replicas", "10",
                                      "--allow-hessian-replicas"],
                                 dict(rep, origin="hessian-generated", tolerance_delta_chi2=4.0)),
        "rw-refused-hessian-set": (rw, ["{input}", "--weights", "nnpdf", "--min-replicas", "10"],
                                   dict(rep, kind="hessian")),
        "rw-refused-few-replicas": (rw, ["{input}", "--weights", "nnpdf", "--min-replicas", "100"], rep),
        "rw-refused-not-pd": (rw, ["{input}", "--weights", "nnpdf", "--min-replicas", "10"],
                              dict(rep, covariance=[[1.0, 2.0, 0.0], [2.0, 1.0, 0.0], [0.0, 0.0, 1.0]])),
        "rw-rejected-shape": (rw, ["{input}", "--weights", "nnpdf", "--min-replicas", "10"], dict(rep, data=[1.0])),
        "hp-linear": (hp, ["{input}"], hes),
        "hp-tension": (hp, ["{input}"], _hessian(tol=0.01)),
        "hp-no-information": (hp, ["{input}"], noinfo),
        "hp-dynamic-tolerance": (hp, ["{input}"], dyn),
        "hp-non-linear": (hp, ["{input}"], _hessian(curvature=0.5)),
        "hp-symmhessian": (hp, ["{input}"], dict(hes, error_type="symmhessian",
                                                 members=[hes["members"][0]] + hes["members"][1::2],
                                                 observables={"O": [hes["observables"]["O"][0]]
                                                              + hes["observables"]["O"][1::2]})),
        "hp-refused-replicas": (hp, ["{input}"], dict(hes, error_type="replicas")),
        "hp-refused-odd": (hp, ["{input}"], dict(hes, members=hes["members"][:-1])),
        "hp-refused-not-pd": (hp, ["{input}"], dict(hes, covariance=notpd)),
        "hp-rejected-missing": (hp, ["{input}"], {k: v for k, v in hes.items() if k != "tolerance_delta_chi2"}),
        "eft-1d-two-intervals-toys": (es, ["scan", "--input", "{input}", "--toys", "50", "--seed", "3"], M1),
        "eft-1d-coarse": (es, ["scan", "--input", "{input}"], dict(M1, grid=[[-3.0, 9.0, 7]])),
        "eft-1d-regular": (es, ["scan", "--input", "{input}", "--cl", "0.68"],
                           {"b": [10.0], "n": [12], "I": [[2.0]], "Q": [[[0.1]]], "grid": [[-4.0, 4.0, 81]]}),
        "eft-1d-edge": (es, ["scan", "--input", "{input}"], dict(M1, grid=[[-1.0, 1.0, 21]])),
        "eft-1d-domain": (es, ["scan", "--input", "{input}"],
                          {"b": [1.0, 5.0], "n": [0, 5], "I": [[-1.0, 0.0]], "Q": [[[0.0, 0.0]]],
                           "grid": [[-1.0, 10.0, 111]]}),
        "eft-2d": (es, ["scan", "--input", "{input}"], M2),
        "eft-2d-edge": (es, ["scan", "--input", "{input}"], dict(M2, grid=[[-3.0, 9.0, 41], [-3.0, 3.0, 21]])),
        "eft-rejected-cl": (es, ["scan", "--input", "{input}", "--cl", "1.5"], M1),
        "eft-rejected-grid": (es, ["scan", "--input", "{input}"], dict(M1, grid=[[0, 1, 5], [0, 1, 5]])),
        "eft-rejected-domain": (es, ["scan", "--input", "{input}"],
                                {"b": [1.0], "n": [3], "I": [[-1.0]], "Q": [[[0.0]]], "grid": [[2.0, 3.0, 5]]}),
    }


def run_case(script: str, arguments: list, document: dict, workdir: Path) -> dict:
    path = workdir / "input.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    argv = [str(path) if a == "{input}" else a for a in arguments]
    proc = subprocess.run([sys.executable, str(SCRIPTS / script), *argv], capture_output=True, text=True,
                          timeout=300, cwd=str(workdir))
    return {"exit": proc.returncode, "stdout": json.loads(proc.stdout)}


def run_all() -> dict:
    out = {}
    with tempfile.TemporaryDirectory() as td:
        for case_id, (script, arguments, document) in cases().items():
            res = run_case(script, arguments, document, Path(td))
            # the input path is a temporary file: keep its name only
            inputs = res["stdout"].get("inputs")
            if isinstance(inputs, dict) and isinstance(inputs.get("input"), str):
                inputs["input"] = "input.json"
            out[case_id] = res
    return out


if __name__ == "__main__":
    if sys.argv[1:] != ["write"]:
        sys.exit("usage: dom11_cases.py write")
    GOLDEN.write_text(json.dumps(run_all(), indent=1, sort_keys=True) + "\n", encoding="utf-8")

"""T2-F5 study covfit_coverage: per-parameter and joint 68.27% coverage of `covariance_fit.py fit` with a known
covariance, end to end through the tool (task spec Part B section 7.1 item 2; T2 follow-up plan, section T2-F5;
rules in covfit_coverage.prereg.json, shared code in fit_coverage_common.py). Development record (source repository
only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (CMB-2 pattern; login node)

Configurations (built by setup() from the preregistered numbers):
- kind "plain": the plain fit (y, cov, x, model, start); model "line" or the plugin power law (power_law_plugin.py,
  --allow-plugin);
- kind "bounded": one dataset with "bounds" (the datasets mode: L-BFGS-B, the active-set polish and the first- and
  second-order Karush-Kuhn-Tucker checks). The abscissa is centred with the covariance weights,
  x = x_raw - (1' C^-1 x_raw) / (1' C^-1 1), so that the two estimates are uncorrelated; the slope's lower bound is
  truth - bound_distance x sigma_slope.
Toy j of configuration k: random.Random(toy_seed(seed + k, j)) draws n standard normals z, y = mu(theta_true) + L z
(L the Cholesky factor of C). Tests: parameter p covered when the run is ok and |theta_hat_p - theta_p| <=
theta_errors_p (a null error, as for a parameter at its bound, is not covering); joint covered when the run is ok and
chi2(theta_true) - chi2_reported <= -2 ln(1 - 0.6827) (two parameters), chi2(theta_true) = r' C^-1 r computed here.
All inputs SYNTHETIC.
"""
import json
import math
import os
import random
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fit_coverage_common import judge, load_tool, main_for, outcome, run_tool  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

HERE = Path(__file__).resolve().parent
TESTS = ("p0", "p1", "joint")


def _np():
    import numpy as np
    return np


def autoregressive_correlation(n: int, rho: float):
    np = _np()
    i = np.arange(n)
    return rho ** np.abs(i[:, None] - i[None, :])


def setup(c: dict) -> dict:
    """The fixed design of configuration c: x, truth prediction mu, covariance C, its Cholesky factor, the input
    template; for kind bounded also the centred x, sigma_slope and the bound."""
    np = _np()
    if c["model"] == "line":
        x = np.linspace(c["x_from"], c["x_to"], c["n"])
    else:
        x = 10.0 ** np.linspace(c["log10_x_from"], c["log10_x_to"], c["n"])
    theta = np.asarray(c["theta_true"], dtype=float)
    out = {"theta": theta}
    if c["model"] == "line":
        s = np.full(c["n"], c["sigma"])
        cov = np.outer(s, s) * autoregressive_correlation(c["n"], c["rho"]) + c["common_offset"] ** 2
        if c["kind"] == "bounded":
            w = np.linalg.solve(cov, np.ones(c["n"]))
            x = x - float(w @ x) / float(w.sum())
            fisher = np.array([[w.sum(), w @ x], [w @ x, x @ np.linalg.solve(cov, x)]])
            sig = np.sqrt(np.diag(np.linalg.inv(fisher)))
            out["sigma_slope"] = float(sig[1])
            out["bound"] = float(theta[1] - c["bound_distance"] * sig[1])
            out["fisher_offdiagonal"] = float(fisher[0, 1])
        mu = theta[0] + theta[1] * x
    else:
        mu = np.exp(theta[0] - theta[1] * np.log(x))
        s = c["relative_sigma"] * mu
        cov = np.outer(s, s) * autoregressive_correlation(c["n"], c["rho"]) + np.outer(c["normalization"] * mu, c["normalization"] * mu)
    out.update(x=x, mu=mu, cov=cov, chol=np.linalg.cholesky(cov), cinv=np.linalg.inv(cov))
    return out


def tool_input(c: dict, d: dict, y) -> dict:
    np = _np()
    doc = {"y": [float(v) for v in y], "cov": d["cov"].tolist(), "x": d["x"].tolist(), "model": c["model"]}
    if c["model"] == "plugin":
        doc["model_options"] = {"plugin": {"path": str(HERE / "power_law_plugin.py"), "function": "predict",
                                           "n_params": 2}}
        lx, ly = np.log(d["x"]), np.log(np.maximum(np.asarray(y, dtype=float), 1e-300))
        g = -(ly[-1] - ly[0]) / (lx[-1] - lx[0])   # the log-log line through the first and last points
        doc["start"] = [float(ly[0] + g * lx[0]), float(g)]
    if c["kind"] == "bounded":
        doc["bounds"] = [None, [d["bound"], None]]
        doc["start"] = [0.0, d["bound"] + d["sigma_slope"]]
    return doc


def keys_for(confs) -> list:
    base = ["toys", *(f"covered_{t}" for t in TESTS), "ok", "failed", "rejected", "incomplete", "at_bound",
            "error_missing_p0", "error_missing_p1", "warned"]
    return [f"{c['name']}_{b}" for c in confs for b in base]


def run(prereg: dict, start: int, stop: int) -> dict:
    np = _np()
    tool = load_tool("covariance_fit")
    confs, per = prereg["configurations"], prereg["toys_per_configuration"]
    out = dict.fromkeys(keys_for(confs), 0)
    designs = {}
    joint_cut = -2.0 * math.log(1.0 - prereg["cl"])
    workdir = Path(tempfile.mkdtemp(prefix="t2f5-covfit-", dir=os.environ.get("TMPDIR")))
    path = workdir / "in.json"
    try:
        for i in range(start, min(stop, per * len(confs))):
            k, j = divmod(i, per)
            c = confs[k]
            d = designs.setdefault(k, setup(c))
            rng = random.Random(toy_seed(prereg["seed"] + k, j))
            z = np.array([rng.gauss(0.0, 1.0) for _ in range(c["n"])])
            y = d["mu"] + d["chol"] @ z
            path.write_text(json.dumps(tool_input(c, d, y)), encoding="utf-8")
            argv = ["fit", "--input", path] + (["--allow-plugin"] if c["model"] == "plugin" else [])
            code, res = run_tool(tool, argv)
            name = c["name"]
            out[f"{name}_toys"] += 1
            out[f"{name}_{outcome(code)}"] += 1
            if code != 0 or not res:
                continue
            out[f"{name}_warned"] += int(bool(res.get("warnings")))
            out[f"{name}_at_bound"] += int(bool(res.get("at_bound")))
            th, err = res["theta"], res["theta_errors"]
            for p in (0, 1):
                if err[p] is None:
                    out[f"{name}_error_missing_p{p}"] += 1
                else:
                    out[f"{name}_covered_p{p}"] += int(abs(th[p] - d["theta"][p]) <= err[p])
            r = y - d["mu"]
            out[f"{name}_covered_joint"] += int(float(r @ d["cinv"] @ r) - res["chi2"] <= joint_cut)
    finally:
        for p in workdir.glob("*"):
            p.unlink()
        workdir.rmdir()
    return out


def verdict(prereg: dict, counts: dict) -> dict:
    per = prereg["toys_per_configuration"]
    rows = []
    for c in prereg["configurations"]:
        name = c["name"]
        n = counts.get(f"{name}_toys", 0)
        extra = {w: counts.get(f"{name}_{w}", 0) for w in
                 ("ok", "failed", "rejected", "incomplete", "at_bound", "error_missing_p0", "error_missing_p1",
                  "warned")}
        for t in TESTS:
            rows.append({"configuration": name, "test": t, "cl": prereg["cl"], "covered": counts.get(
                f"{name}_covered_{t}", 0), "denominator": n, "required": prereg["required_toys"],
                "complete": n == per, "outcomes": extra})
    return judge(prereg, rows)


main = main_for(run, verdict)

if __name__ == "__main__":
    sys.exit(main())

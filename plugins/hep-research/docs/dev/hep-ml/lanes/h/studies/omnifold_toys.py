"""Toys of lane H, their expected values, and a call of the tool in this process.

The expected values do not use the tool: gaussian_iterations is a closed form, density_iterations integrates the update rule of the
iterations on a grid for infinite statistics, and matrix_iterations calls the D'Agostini iterations of core/stats.
"""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[6]
sys.path[:0] = [str(PLUGIN), str(PLUGIN / "skills" / "hep-ml" / "scripts")]
import omnifold_train  # noqa: E402
from core.stats.statistical_toys import _unfold  # noqa: E402

SMEARING = 0.5
EDGES = [-3.0, -1.0, -0.4, 0.0, 0.4, 1.0, 3.0]


def configuration(**changes) -> dict:
    basis = {"particle_features": ["t"], "detector_features": ["r"], "iterations": 5, "fakes": "none", "inefficiency": "none", "background": "none",
             "negative_weights": "none", "simulation": {"id": "id", "group": "id"}, "measured": {"id": "id", "group": "id", "kind": "simulation"},
             "histograms": {"t": {"column": "t", "edges": EDGES}}, "closure": False, "members": 1}
    return {**basis, **changes}


def run_tool(simulation: dict, measured: dict, config: dict, *options, background: dict | None = None) -> dict:
    """Exit code, stdout object, and the three output files if they were written."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        for name, table in (("simulation", simulation), ("measured", measured), ("background", background)):
            if table is not None:
                np.savez(folder / f"{name}.npz", **table)
        (folder / "config.json").write_text(json.dumps(config))
        out, captured = folder / "unfolded", io.StringIO()
        with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(io.StringIO()):
            code = omnifold_train.main(["--simulation", str(folder / "simulation.npz"), "--measured", str(folder / "measured.npz"), "--config",
                                        str(folder / "config.json"), "--out-dir", str(out), "--status", "synthetic", *options])
        result = {"code": code, "stdout": json.loads(captured.getvalue()), "written": out.exists()}
        if result["written"]:
            with np.load(out / "weights.npz") as arrays:
                result["arrays"] = {k: arrays[k] for k in arrays.files}
            result["summary"] = json.loads((out / "run_summary.json").read_text())
            if (out / "histograms.json").exists():
                result["histograms"] = json.loads((out / "histograms.json").read_text())
        return result


def efficiency(t):
    return 0.5 + 0.4 / (1 + np.exp(-2 * t))


def fakes_per_matched(r):
    return 0.1 + 0.2 / (1 + np.exp(2 * r))


def fixed_fakes(r):
    """Density of the fakes that do not depend on the particle level, per event of the particle level."""
    return 0.15 * np.exp(-0.5 * ((r + 1) / 0.7) ** 2) / (0.7 * np.sqrt(2 * np.pi))


def gaussian_events(rng, events: int, mean: float, width: float, first_id: int) -> dict:
    t = rng.normal(mean, width, events)
    return {"id": np.arange(first_id, first_id + events), "t": t, "r": t + rng.normal(0, SMEARING, events)}


def unmatched_events(rng, events: int, mean: float, width: float, first_id: int, fakes: str) -> dict:
    """Events with lost and fake ones; pass_particle and pass_detector mark them. fakes: "learned" (a fixed number per matched event at
    equal r) or "prior" (a fixed density)."""
    seen = gaussian_events(rng, events, mean, width, first_id)
    kept = rng.random(events) < efficiency(seen["t"])
    if fakes == "learned":
        other = gaussian_events(rng, events, mean, width, first_id)
        r = other["r"][(rng.random(events) < efficiency(other["t"])) & (rng.random(events) < fakes_per_matched(other["r"]))]
    else:
        r = rng.normal(-1, 0.7, rng.poisson(0.15 * events))
    return {"id": np.arange(first_id, first_id + events + len(r)), "t": np.r_[seen["t"], np.full(len(r), np.nan)],
            "r": np.r_[np.where(kept, seen["r"], np.nan), r], "pass_particle": np.r_[np.ones(events), np.zeros(len(r))],
            "pass_detector": np.r_[kept.astype(float), np.ones(len(r))]}


def as_measured(events: dict) -> dict:
    seen = events["pass_detector"] == 1 if "pass_detector" in events else np.ones(len(events["id"]), dtype=bool)
    return {"id": events["id"][seen], "r": events["r"][seen]}


def gaussian_iterations(prior, truth, iterations: int) -> list:
    """Mean and width after every iteration for Gaussian prior, truth and smearing: with k = V / (V + s^2) the estimate stays
    Gaussian, mean -> mean + k (mean_data - mean), V -> k^2 V_data + k s^2."""
    (mean, width), (mean_truth, width_truth) = prior, truth
    V, found = width ** 2, []
    for _ in range(iterations):
        k = V / (V + SMEARING ** 2)
        mean, V = mean + k * (mean_truth - mean), k ** 2 * (width_truth ** 2 + SMEARING ** 2) + k * SMEARING ** 2
        found.append((mean, float(np.sqrt(V))))
    return found


def density_iterations(prior, truth, iterations: int, fakes: str, inefficiency: str, measured_fakes: str) -> list:
    """Yield and mean of the unfolded particle level per iteration, per event of the particle level, for infinite statistics.
    fakes and inefficiency: the treatment in the unfolding, or "none" if these events are left out of the simulation. measured_fakes: the
    fakes in the measured sample, "learned" or "prior" as in unmatched_events, or "none"."""
    t, r = np.linspace(-6, 6, 601), np.linspace(-8, 8, 801)
    dt, dr = t[1] - t[0], r[1] - r[0]

    def normal(x, mean, width):
        return np.exp(-0.5 * ((x - mean) / width) ** 2) / (width * np.sqrt(2 * np.pi))
    smear = normal(r[:, None], t[None, :], SMEARING)
    gen, real, eff = normal(t, *prior), normal(t, *truth), efficiency(t)
    matched_data = smear @ (real * eff) * dt
    all_measured = matched_data + {"none": 0.0, "learned": matched_data * fakes_per_matched(r), "prior": fixed_fakes(r)}[measured_fakes]
    matched_0 = smear @ (gen * eff) * dt
    fake_0 = matched_0 * fakes_per_matched(r) if fakes == "learned" else fixed_fakes(r)
    nu, found = np.ones_like(t), []
    kept = gen * eff if inefficiency == "none" else gen  # without the lost events the particle level holds the matched ones only
    for _ in range(iterations):
        matched = smear @ (gen * eff * nu) * dt
        fake = {"none": 0.0, "prior": fake_0, "learned": fake_0 * matched / matched_0}[fakes]
        pulled = smear.T @ (all_measured / (matched + fake)) * dr
        nu = nu * (pulled if inefficiency != "prior" else eff * pulled + 1 - eff)
        total = (kept * nu).sum() * dt
        found.append((float(total), float((kept * nu * t).sum() * dt / total)))
    return found


def matrix_iterations(simulation: dict, measured: dict, edges_t, edges_r, iterations: int) -> np.ndarray:
    """D'Agostini iterations of core/stats on the same histograms; contents per iteration."""
    migrations = np.histogram2d(simulation["r"], simulation["t"], (edges_r, edges_t))[0]
    generated = np.histogram(simulation["t"], edges_t)[0]
    counts = np.histogram(measured["r"], edges_r)[0]
    response = migrations / generated
    return np.array(_unfold(counts.tolist(), response.tolist(), response.sum(axis=0).tolist(), generated.astype(float).tolist(), iterations))


def one_hot(x, edges) -> np.ndarray:
    return np.eye(len(edges) - 1)[np.searchsorted(edges, x, side="right") - 1]


def one_hot_table(events: dict, edges, with_particle: bool) -> dict:
    """Bin features r0, r1, ... and t0, t1, ..., 1 in the bin of the event and 0 elsewhere."""
    levels = ("r", "t") if with_particle else ("r",)
    return {"id": events["id"], **({"t": events["t"]} if with_particle else {}),
            **{f"{level}{j}": column for level in levels for j, column in enumerate(one_hot(events[level], edges).T)}}

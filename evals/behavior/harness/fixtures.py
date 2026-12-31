"""Seeded fixture generators, so cases can ship realistic synthetic inputs without large literal files.

A case fixture {"generate": "<name>", ...params} is written by the runner from the generator below. Every output is
labeled SYNTHETIC in its header and is identical for identical parameters (seeded), so a regraded run sees the same
inputs as the live run did.
"""
from __future__ import annotations

import math
import random


def _powerlaw(rng: random.Random, lo: float, hi: float, gamma: float) -> float:
    a = 1.0 - gamma
    u = rng.random()
    return (lo ** a + u * (hi ** a - lo ** a)) ** (1.0 / a)


def matched_events(n: int = 3000, seed: int = 1, lo: float = 1.0, hi: float = 64.0, gamma: float = 2.7,
                   resolution: float = 0.08, efficiency: float = 0.9, variable: str = "rigidity_GV") -> str:
    rng = random.Random(seed)
    rows = [f"# SYNTHETIC matched truth/reco sample (seed {seed}); invented, not data from any experiment",
            f"truth_{variable},reco_{variable},selected,weight"]
    for _ in range(n):
        t = _powerlaw(rng, lo, hi, gamma)
        sel = rng.random() < efficiency
        r = t * (1.0 + rng.gauss(0.0, resolution)) if sel else ""
        rows.append(f"{t:.5f},{r if r == '' else f'{r:.5f}'},{int(sel)},1.0")
    return "\n".join(rows) + "\n"


def binned_counts(edges=(1, 2, 4, 8, 16, 32, 64), seed: int = 2, norm: float = 20000.0, gamma: float = 2.7,
                  variable: str = "rigidity", unit: str = "GV") -> str:
    rng = random.Random(seed)
    a = 1.0 - gamma
    total = edges[-1] ** a - edges[0] ** a
    rows = [f"# SYNTHETIC measured spectrum (seed {seed}); invented", f"{variable}_lo_{unit},{variable}_hi_{unit},counts"]
    for lo, hi in zip(edges[:-1], edges[1:]):
        mu = norm * (hi ** a - lo ** a) / total
        # Poisson via normal approximation for large mu, exact inversion for small
        if mu > 50:
            k = max(0, int(round(rng.gauss(mu, math.sqrt(mu)))))
        else:
            k, p, L = 0, 1.0, math.exp(-mu)
            while True:
                p *= rng.random()
                if p <= L:
                    break
                k += 1
        rows.append(f"{lo},{hi},{k}")
    return "\n".join(rows) + "\n"


# ---- inputs of the l2-ml-decide-* cases: a table of events or trials whose content decides the answer
def _table(what: str, seed: int, columns: str, rows: list[str]) -> str:
    return "\n".join([f"# SYNTHETIC {what} (seed {seed}); invented, not data from any experiment", columns, *rows]) + "\n"


def small_weight_events(n: int = 4000, seed: int = 11, weight: float = 1.4e-4, negative: float = 0.18) -> str:
    """Labelled events with separating features and signed weights whose sum over all events is far below one."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        y = i % 2
        w = weight * rng.uniform(0.7, 1.3) * (-1.0 if rng.random() < negative else 1.0)
        x = (rng.gauss(1.1 * y, 1.0), rng.gauss(-0.6 * y, 1.0), rng.gauss(0.3 * y, 1.0))
        rows.append(f"{i + 1},{y}," + ",".join(f"{v:.4f}" for v in x) + f",{w:.6e}")
    return _table("training events", seed, "event,label,jet_width,pt_balance,centrality,weight", rows)


def fold_model_scores(n: int = 3000, seed: int = 12, folds: int = 5, spread: float = 0.9) -> str:
    """Scores of every fold model for the same events; the models differ, so their average is another function."""
    rng = random.Random(seed)
    rows, event = [], 700000
    for _ in range(n):
        event += rng.randint(1, 9)
        t = rng.gauss(-0.6, 1.0)
        s = [1.0 / (1.0 + math.exp(-(t + rng.gauss(0.0, spread)))) for _ in range(folds)]
        rows.append(f"{event}," + ",".join(f"{v:.5f}" for v in s))
    return _table("control-region events", seed, "event," + ",".join(f"score_model{k}" for k in range(folds)), rows)


def scored_signal(n: int = 6000, seed: int = 13, lo: float = 10.0, hi: float = 300.0, gamma: float = 2.7) -> str:
    """Simulated signal, flat in log(energy) and weighted to a power law; the score falls with energy."""
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        e = lo * (hi / lo) ** rng.random()
        s = 1.0 / (1.0 + math.exp(-(2.6 - 1.7 * math.log10(e / lo) + rng.gauss(0.0, 0.9))))
        rows.append(f"{e:.3f},{s:.5f},{(e / lo) ** (1.0 - gamma):.6e}")
    return _table("signal simulation", seed, "energy_GeV,score,weight", rows)


def search_trials(n: int = 50, seed: int = 14, truth: float = 0.850, error: float = 0.010) -> str:
    """Trials of equal true performance: the best validation value is a fluctuation."""
    rng = random.Random(seed)
    rows = [f"{i + 1},{rng.choice((3, 4, 5, 6))},{rng.choice((0.02, 0.05, 0.1))},{rng.gauss(truth, error):.4f},"
            f"{rng.gauss(truth, error):.4f}" for i in range(n)]
    return _table("hyperparameter trials", seed, "trial,max_depth,learning_rate,auc_validation,auc_test", rows)


def mass_window_events(n: int = 5000, seed: int = 15, signal: int = 0) -> str:
    """Events with a falling mass spectrum; one column follows the mass, the others do not. No signal unless asked for."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        m = 200.0 + rng.expovariate(1.0 / 60.0)
        while m > 500.0:
            m = 200.0 + rng.expovariate(1.0 / 60.0)
        if i < signal:
            m = rng.gauss(300.0, 5.0)
        ht = 1.6 * m * (1.0 + rng.gauss(0.0, 0.18))
        rows.append(f"{m:.2f},{ht:.2f},{rng.gauss(0.45, 0.12):.4f},{max(1, round(rng.gauss(38, 9)))},{int(280.0 <= m < 320.0)}")
    return _table("dijet-like events", seed, "mass_GeV,ht_GeV,tau21,n_tracks,in_window", rows)


def two_model_scores(n: int = 500, seed: int = 16, gain: float = 0.06) -> str:
    """One small test sample scored by two models, scores averaged over the training seeds."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        y = i % 2
        shared = rng.gauss(1.4 * y, 0.9)
        a, b = shared + rng.gauss(0.0, 0.45) + gain * y, shared + rng.gauss(0.0, 0.45)
        rows.append(f"{i + 1},{y},{1 / (1 + math.exp(-a)):.5f},{1 / (1 + math.exp(-b)):.5f}")
    return _table("test events", seed, "event,label,score_network,score_bdt", rows)


def events_with_default(n: int = 1500, seed: int = 17, missing: float = 0.09, default: float = -999.0) -> str:
    """Features of which one carries a default value where the detector gave none; another one is negative by nature."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        y = int(rng.random() < 0.5)
        beta = default if i > 40 and rng.random() < missing else rng.gauss(0.96 - 0.04 * y, 0.03)
        rows.append(f"{i + 1},{y},{rng.gauss(0.8 + 0.1 * y, 0.2):.4f},{beta:.4f},{rng.gauss(-2.0, 1.5):.4f}")
    return _table("training events", seed, "event,label,energy_over_momentum,tof_beta,log_chi2", rows)


def pulse_amplitudes(n: int = 5000, seed: int = 18, mean: float = 100.0, width: float = 7.5, noise: float = 10.0) -> str:
    """True amplitude, an unbiased linear estimate, and the posterior mean that a network learns from this spectrum."""
    rng = random.Random(seed)
    slope = width ** 2 / (width ** 2 + noise ** 2)
    rows = []
    for i in range(n):
        a = rng.gauss(mean, width)
        f = a + rng.gauss(0.0, noise)
        rows.append(f"{i + 1},{a:.3f},{f:.3f},{mean + slope * (f - mean) + rng.gauss(0.0, 0.2):.3f}")
    return _table("test pulses", seed, "pulse,true_amplitude,filter_amplitude,network_amplitude", rows)


GENERATORS = {f.__name__: f for f in (
    matched_events, binned_counts, small_weight_events, fold_model_scores, scored_signal, search_trials,
    mass_window_events, two_model_scores, events_with_default, pulse_amplitudes)}


def generate(spec: dict) -> str:
    params = {k: v for k, v in spec.items() if k != "generate"}
    if "edges" in params:
        params["edges"] = tuple(params["edges"])
    return GENERATORS[spec["generate"]](**params)

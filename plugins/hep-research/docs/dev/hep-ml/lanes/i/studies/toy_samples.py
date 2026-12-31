"""Toy samples of the studies of lane I: both were used in development pilots. The toy that was not is in unseen_toy.py."""
import numpy as np

EDGES = [1.0, 2.0, 4.0, 8.0, 16.0, 32.0]


def energies(rng, rows_per_bin, index=0.0):
    """rows_per_bin rows in every bin, inside a bin with a spectrum energy^-index."""
    low, high = np.array(EDGES[:-1]), np.array(EDGES[1:])
    u = rng.random((len(low), rows_per_bin))
    if index == 1.0:
        return (low[:, None] * (high / low)[:, None] ** u).ravel()
    return (low[:, None] + (high - low)[:, None] * u).ravel()


def toy_a(rng, energy, offsets=0.0):
    """Four correlated features that follow the energy: a visible energy, a log-normal width, a depth, a second depth."""
    n = len(energy)
    z = rng.normal(size=(n, 4)) @ np.linalg.cholesky(np.array([[1, .5, .3, 0], [.5, 1, .2, .4], [.3, .2, 1, .3], [0, .4, .3, 1]])).T + offsets
    return np.column_stack([energy * (0.8 + 0.1 * z[:, 0] / np.sqrt(energy)), np.exp(0.5 * z[:, 1]), np.log(energy) + z[:, 2], z[:, 3]])


def toy_b(rng, energy, offsets=0.0):
    """Calorimeter-like: energies of three layers with zeros below 0.1, and a number of hits."""
    n = len(energy)
    common = np.exp(0.3 * (rng.normal(size=n) + (np.mean(offsets, axis=1) if np.ndim(offsets) else offsets)))
    layers = rng.gamma(np.array([0.5, 2.0, 0.8]), 1.0, size=(n, 3)) * np.array([0.05, 0.3, 0.1]) * (energy * common)[:, None]
    layers[layers < 0.1] = 0.0
    return np.column_stack([layers, rng.poisson(3 + 4 * layers.sum(axis=1))])


NAMES = {"A": ["visible", "width", "depth", "second_depth"], "B": ["layer_1", "layer_2", "layer_3", "hits"]}
TOYS = {"A": toy_a, "B": toy_b}


def sample(X, energy=None, groups=None):
    """A sample as the script reads it from a file."""
    return {"X": np.asarray(X, dtype=float), "conditions": {} if energy is None else {"energy": energy}, "groups": groups, "labels": groups}

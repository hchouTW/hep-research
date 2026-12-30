#!/usr/bin/env python3
"""Toy generator of lane K: a falling mass spectrum on [100, 200) and five features. Usage: toy_samples.py KIND SEED EVENTS OUT [AMOUNT]

KIND: flat      features independent of the mass
      follows   feature x0 follows the mass: x0 = N(0, 1) + AMOUNT * (mass - mean) / sd
      turn-on   as flat, but the spectrum has an efficiency 1 / (1 + exp(-(mass - 112) / 5))
      random-sign  x0 is raised by 0.3 in the signal region and by 0.67 below 120: region and sidebands have nearly the same mean, so the noise of a run decides the
                   sign of the weight that a linear classifier gives to x0 (sample of the second review)
      signal    mass N(150, 5); x0 and x1 are N(2, 0.5), the others N(0, 1)
"""
import sys

import numpy as np

FEATURES = [f"x{j}" for j in range(5)]


def draw(kind, seed, events, amount=0.0):
    rng = np.random.default_rng([20261229, int(seed)])
    x = rng.normal(size=(events, 5))
    if kind == "signal":
        mass = rng.normal(150, 5, events)
        x[:, :2] = 2 + 0.5 * x[:, :2]
    else:
        mass = np.empty(0)
        while len(mass) < events:
            more = 100 + rng.exponential(50, 4 * events)
            more = more[more < 200]
            if kind == "turn-on":
                more = more[rng.random(len(more)) < 1 / (1 + np.exp(-(more - 112) / 5))]
            mass = np.concatenate([mass, more])
        mass = mass[:events]
        if kind == "follows":
            x[:, 0] += amount * (mass - mass.mean()) / mass.std()
        if kind == "random-sign":
            x[:, 0] += 0.3 * ((mass >= 140) & (mass < 160)) + 0.67 * (mass < 120)
    return {"mass": mass, **{name: x[:, j] for j, name in enumerate(FEATURES)}}


if __name__ == "__main__":
    np.savez(sys.argv[4], **draw(sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[5]) if len(sys.argv) > 5 else 0.0))

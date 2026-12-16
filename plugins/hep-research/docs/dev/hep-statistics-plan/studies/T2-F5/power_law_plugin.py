"""Plugin model of the T2-F5 covfit_coverage study (configuration power_law): F(x) = exp(theta[0] - theta[1] ln x),
theta = [ln A, gamma]. Development record (source repository only); loaded by covariance_fit.py with --allow-plugin."""
import numpy as np


def predict(theta, x):
    return np.exp(theta[0] - theta[1] * np.log(np.asarray(x, dtype=float)))

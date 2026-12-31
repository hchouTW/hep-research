"""Derivation of the smallest degrees of freedom (lane N1, round 2). No simulation and no call of the script: a power calculation.
A test of the report has the form signal / standard error > quantile of Student's t with f degrees of freedom. Reference situation: a
shift of 1 sigma of one feature, 20 runs of equal size with 100 rows in each sample, run offsets of 0.3 sigma, alpha 0.05. The signal
and its standard error give the non-centrality; f is the smallest whole number that finds the shift with a power of 95%."""
import numpy as np
from scipy import integrate, stats

offset, rows, runs = 0.3, 100, 20
normal, spread = stats.norm, np.hypot(1, offset)


def over_offsets(f):
    return integrate.quad(lambda u: f(offset * u) * normal.pdf(u), -9, 9)[0]


# distance: fraction below the point between the samples, where the difference is largest
distance = 2 * normal.cdf(0.5 / spread) - 1
mean = over_offsets(lambda d: normal.cdf(0.5 - d))
between = over_offsets(lambda d: normal.cdf(0.5 - d) ** 2) - mean ** 2
within = over_offsets(lambda d: normal.cdf(0.5 - d) * (1 - normal.cdf(0.5 - d))) / rows
distance_ratio = distance / np.sqrt(2 * (between + within) / runs)
# AUC on half of the runs: placement of a run = fraction of the other sample below its rows, averaged over the rows
auc = normal.cdf(1 / (np.sqrt(2) * spread))
def placement(d):  # mean of Phi((x + 1) / spread) for x ~ N(d, 1)
    return normal.cdf((1 + d) / np.hypot(1, spread))
m1 = over_offsets(placement)
between = over_offsets(lambda d: placement(d) ** 2) - m1 ** 2
square = integrate.quad(lambda x: normal.cdf((x + 1) / spread) ** 2 * normal.pdf(x, scale=spread), -12, 12)[0]
within = (square - m1 ** 2 - between) / rows
auc_ratio = (auc - 0.5) / np.sqrt(2 * (between + within) / (runs / 2))
print(f"distance {distance:.3f}, non-centrality {distance_ratio:.2f}; AUC {auc:.3f}, non-centrality {auc_ratio:.2f}")


def smallest(level, ratio):
    return next(f for f in range(1, 1000) if stats.nct.sf(stats.t.isf(level, f), f, ratio) >= 0.95)


for f in range(1, 7):
    print(f, "power distances (2 features)", round(stats.nct.sf(stats.t.isf(0.025 / 2 / 2, f), f, distance_ratio), 4),
          "classifier", round(stats.nct.sf(stats.t.isf(0.025, f), f, auc_ratio), 4))
print("distances: smallest f", {n: smallest(0.025 / n / 2, distance_ratio) for n in (1, 2, 5, 10, 20, 50, 100)})
print("classifier: smallest f", smallest(0.025, auc_ratio))

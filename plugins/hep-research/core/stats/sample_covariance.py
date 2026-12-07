"""Corrections for covariances estimated from samples (hep-statistics UNC-1). Needs NumPy; SciPy for p-values.

A covariance S estimated from N replicas (simulations, a parametric bootstrap generated from the model) is itself
random: nu S follows a Wishart distribution with nu degrees of freedom, nu = N - 1 when S is computed about the sample
mean and nu = N when it is computed about a known mean (Wishart premise: replicas i.i.d. multivariate Gaussian). Its
inverse is biased, so a chi2 = r^T S^-1 r and the parameter errors of a fit with S are biased too. This module gives
the corrections; covariance_fit.py (--covariance-from-samples) applies them. All factors are for a data vector r
INDEPENDENT of the replicas (never the original data that the replicas were resampled from, nor their own mean) and
for a model linear in its parameters; a shrinkage estimate (ledoit_wolf) is not Wishart and takes none of them.

- Hartlap factor (Hartlap, Simon and Schneider 2007): E[S^-1] = Sigma^-1 nu / (nu - p - 1), so
  h = (nu - p - 1) / nu, i.e. (N - p - 2) / (N - 1) about the sample mean (the same function as the simulator
  calibration's bootstrap_report_factor in core/simcal/likelihood.py, which this module calls) and (N - p - 1) / N
  about a known mean. h S^-1 is unbiased; it needs nu > p + 1. The corrected chi2 has mean p (the model mean known);
  with the model mean estimated from the same replicas, r has covariance Sigma (1 + 1/N) and the mean is p (1 + 1/N).
  The corrected chi2 is still not chi2-distributed.
- Sellentin and Heavens (2016) likelihood: marginalizing Sigma (Jeffreys prior) gives
  -2 ln L = (nu + 1) ln(1 + chi2 / nu) + const, chi2 with the UNcorrected S; it needs only an invertible S
  (nu >= p) and replaces Hartlap (never both). The density of r is a multivariate t with nu - p + 1 degrees of freedom
  and scale nu S / (nu - p + 1) (sellentin_heavens_logpdf); its chi2 distribution is Hotelling's:
  chi2 (nu - p + 1) / (nu p) ~ F(p, nu - p + 1) (hotelling_sf), which is also the exact frequentist distribution of
  r^T S^-1 r. For a fit linear in n_theta seen parameters, chi2_min follows the same law with p replaced by
  p - n_theta (S^-1 - S^-1 X (X^T S^-1 X)^-1 X^T S^-1 = Z (Z^T S Z)^-1 Z^T for Z spanning the null space of X^T).
- Parameter errors of a linear Gaussian fit with S (independent data vector): the exact inflation of the parameter
  COVARIANCE (variance), relative to F^-1 with the true Sigma, is (nu - 1) / (nu - 1 - (p - n_theta))
  (exact_factor_vs_true; (N - 2) / (N - 2 - (p - n_theta)) about the sample mean); relative to the Hartlap-corrected
  estimated parameter covariance it is (nu - 1)(nu - p - 1) / [(nu - p + n_theta - 1)(nu - p + n_theta)]
  (exact_factor_vs_hartlap). Standard errors scale by the square roots. p = 20, n_theta = 2, N = 30: 2.80 and 2.036.
- Dodelson and Schneider (2013): 1 + B (p - n_theta), B = (N - p - 2) / [(N - p - 1)(N - p - 4)], a first-order
  variance factor relative to the TRUE Fisher matrix; needs N > p + 4; conservative when N - p is small (3.67 in the
  example above, against the exact 2.80). Percival et al. (2014) m1 = [1 + B (p - n_theta)] / [1 + A + B (n_theta + 1)],
  A = 2 / [(N - p - 1)(N - p - 4)], a variance factor on the HARTLAP-CORRECTED covariance (2.48 in the example, against
  the exact 2.036). N here is nu + 1 (the number of replicas when the mean is estimated from them).
- Ledoit and Wolf (2004) shrinkage: a separate estimator, biased by construction; no Hartlap or Sellentin-Heavens
  factor applies to it (never stacked).

Usage:
    from core.stats import sample_covariance as SC
    nu = SC.degrees_of_freedom(n_samples, "estimated")
    h = SC.hartlap_factor(n_samples, p, "estimated")
    m = SC.exact_factor_vs_hartlap(n_samples, p, n_theta, "estimated")
Helper module without a CLI; errors raise SampleCovarianceError (a ValueError).
"""
from __future__ import annotations

import math

MEANS = ("estimated", "known")


class SampleCovarianceError(ValueError):
    """A request outside the domain of a correction (for example nu <= p + 1 for Hartlap)."""


def _int(x, what: str) -> int:
    if isinstance(x, bool) or not isinstance(x, int):
        raise SampleCovarianceError(f"{what} must be an integer, got {x!r}")
    return x


def degrees_of_freedom(n_samples: int, mean: str) -> int:
    """nu: N - 1 for a covariance computed about the sample mean, N about a known mean."""
    n_samples = _int(n_samples, "n_samples")
    if mean not in MEANS:
        raise SampleCovarianceError(f"mean must be one of {', '.join(MEANS)}, got {mean!r}")
    if n_samples < 2:
        raise SampleCovarianceError("at least 2 samples are needed")
    return n_samples - 1 if mean == "estimated" else n_samples


def invertible(n_samples: int, p: int, mean: str) -> bool:
    """Whether a sample covariance of dimension p can be invertible: nu >= p (N > p about the sample mean, N >= p about a
    known mean)."""
    return degrees_of_freedom(n_samples, mean) >= _int(p, "p")


def hartlap_factor(n_samples: int, p: int, mean: str) -> float:
    """(nu - p - 1) / nu: multiplies S^-1 (or chi2) so that it is unbiased; needs nu > p + 1."""
    nu, p = degrees_of_freedom(n_samples, mean), _int(p, "p")
    if nu <= p + 1:
        raise SampleCovarianceError(f"the Hartlap factor needs nu > p + 1 (nu = {nu}, p = {p}); use Sellentin-Heavens")
    if mean == "estimated":
        from core.simcal.likelihood import bootstrap_report_factor  # the simulator-calibration implementation
        return float(bootstrap_report_factor(n_samples, p))
    return (nu - p - 1.0) / nu


def expected_corrected_chi2(n_samples: int, p: int, prediction_from_samples: bool = False) -> float:
    """Mean of the Hartlap-corrected chi2 for an independent data vector: p when the model mean is known, p (1 + 1/N)
    when the prediction is the mean of the same N replicas (r then has covariance Sigma (1 + 1/N))."""
    return p * (1.0 + 1.0 / n_samples) if prediction_from_samples else float(p)


def _nt(p: int, n_theta: int) -> tuple[int, int]:
    p, n_theta = _int(p, "p"), _int(n_theta, "n_theta")
    if not 0 <= n_theta <= p:
        raise SampleCovarianceError(f"n_theta must lie in [0, p] (n_theta = {n_theta}, p = {p})")
    return p, n_theta


def exact_factor_vs_true(n_samples: int, p: int, n_theta: int, mean: str) -> float:
    """Variance inflation of the GLS estimate with S relative to F^-1 with the true Sigma, linear Gaussian model:
    (nu - 1) / (nu - 1 - (p - n_theta)); needs nu - 1 > p - n_theta."""
    nu = degrees_of_freedom(n_samples, mean)
    p, n_theta = _nt(p, n_theta)
    if nu - 1 <= p - n_theta:
        raise SampleCovarianceError(f"needs nu - 1 > p - n_theta (nu = {nu}, p = {p}, n_theta = {n_theta})")
    return (nu - 1.0) / (nu - 1.0 - (p - n_theta))


def exact_factor_vs_hartlap(n_samples: int, p: int, n_theta: int, mean: str) -> float:
    """Variance inflation relative to the Hartlap-corrected estimated parameter covariance (X^T h S^-1 X)^-1, linear
    Gaussian model: (nu - 1)(nu - p - 1) / [(nu - p + n_theta - 1)(nu - p + n_theta)]; needs nu > p + 1."""
    nu = degrees_of_freedom(n_samples, mean)
    p, n_theta = _nt(p, n_theta)
    if nu <= p + 1:
        raise SampleCovarianceError(f"needs nu > p + 1 (nu = {nu}, p = {p})")
    return (nu - 1.0) * (nu - p - 1.0) / ((nu - p + n_theta - 1.0) * (nu - p + n_theta))


def unbiased_fisher_inverse_factor(n_samples: int, p: int, n_theta: int, mean: str) -> float:
    """(nu - p - 1) / (nu - p + n_theta): times the Hartlap-corrected parameter covariance, an unbiased estimate of F^-1
    (E[(X^T S^-1 X)^-1] = F^-1 (nu - p + n_theta) / nu)."""
    nu = degrees_of_freedom(n_samples, mean)
    p, n_theta = _nt(p, n_theta)
    if nu <= p + 1:
        raise SampleCovarianceError(f"needs nu > p + 1 (nu = {nu}, p = {p})")
    return (nu - p - 1.0) / (nu - p + n_theta)


def _ab(n_samples: int, p: int, mean: str) -> tuple[float, float]:
    n_eq = degrees_of_freedom(n_samples, mean) + 1  # replicas with the mean estimated from them
    if n_eq <= p + 4:
        raise SampleCovarianceError(f"Dodelson-Schneider and Percival need N > p + 4 (N = nu + 1 = {n_eq}, p = {p})")
    d = (n_eq - p - 1.0) * (n_eq - p - 4.0)
    return 2.0 / d, (n_eq - p - 2.0) / d


def dodelson_schneider_factor(n_samples: int, p: int, n_theta: int, mean: str) -> float:
    """1 + B (p - n_theta): first-order variance factor relative to the TRUE Fisher matrix; needs N > p + 4."""
    p, n_theta = _nt(p, n_theta)
    _, b = _ab(n_samples, p, mean)
    return 1.0 + b * (p - n_theta)


def percival_m1(n_samples: int, p: int, n_theta: int, mean: str) -> float:
    """[1 + B (p - n_theta)] / [1 + A + B (n_theta + 1)]: variance factor on the Hartlap-corrected covariance."""
    p, n_theta = _nt(p, n_theta)
    a, b = _ab(n_samples, p, mean)
    return (1.0 + b * (p - n_theta)) / (1.0 + a + b * (n_theta + 1))


def sellentin_heavens_deviance(chi2: float, nu: int) -> float:
    """-2 ln L of Sellentin-Heavens up to a constant: (nu + 1) ln(1 + chi2 / nu), chi2 with the uncorrected S."""
    return (nu + 1.0) * math.log1p(chi2 / nu)


def sellentin_heavens_logpdf(chi2: float, nu: int, p: int, logdet_s: float) -> float:
    """Normalized log density of the data vector: ln Gamma((nu+1)/2) - ln Gamma((nu-p+1)/2) - (p/2) ln(nu pi)
    - logdet_s / 2 - (nu + 1)/2 ln(1 + chi2/nu); needs nu >= p."""
    if nu < p:
        raise SampleCovarianceError(f"Sellentin-Heavens needs an invertible S: nu >= p (nu = {nu}, p = {p})")
    return (math.lgamma((nu + 1) / 2.0) - math.lgamma((nu - p + 1) / 2.0) - 0.5 * p * math.log(nu * math.pi)
            - 0.5 * logdet_s - 0.5 * sellentin_heavens_deviance(chi2, nu))


def hotelling_sf(t2: float, p: int, nu: int) -> float:
    """P(T^2 >= t2) for T^2 = r^T S^-1 r, r ~ N(0, Sigma) of dimension p independent of nu S ~ Wishart(Sigma, nu):
    T^2 (nu - p + 1) / (nu p) ~ F(p, nu - p + 1). Needs SciPy and nu >= p >= 1."""
    if p < 1 or nu < p:
        raise SampleCovarianceError(f"Hotelling's T^2 needs nu >= p >= 1 (nu = {nu}, p = {p})")
    from scipy.stats import f as f_dist
    return float(f_dist.sf(t2 * (nu - p + 1.0) / (nu * p), p, nu - p + 1))


def hotelling_cdf(t2: float, p: int, nu: int) -> float:
    if p < 1 or nu < p:
        raise SampleCovarianceError(f"Hotelling's T^2 needs nu >= p >= 1 (nu = {nu}, p = {p})")
    from scipy.stats import f as f_dist
    return float(f_dist.cdf(t2 * (nu - p + 1.0) / (nu * p), p, nu - p + 1))


# ------------------------------------------------------------------------------------------- estimates from samples
def _samples(samples):
    import numpy as np
    x = np.asarray(samples, dtype=float)
    if x.ndim != 2 or x.shape[0] < 2 or x.shape[1] < 1 or not np.all(np.isfinite(x)):
        raise SampleCovarianceError("samples must be a finite N x p array with N >= 2")
    return x


def sample_covariance(samples, known_mean=None):
    """S about the sample mean (divisor N - 1), or about known_mean (divisor N)."""
    import numpy as np
    x = _samples(samples)
    if known_mean is None:
        return np.atleast_2d(np.cov(x, rowvar=False, ddof=1))
    mu = np.asarray(known_mean, dtype=float)
    if mu.shape != (x.shape[1],) or not np.all(np.isfinite(mu)):
        raise SampleCovarianceError("the known mean must hold p finite values")
    d = x - mu
    return d.T @ d / x.shape[0]


def ledoit_wolf(samples):
    """Ledoit-Wolf (2004) shrinkage of the correlations toward zero: the samples are centred and standardized, the
    sample correlation C (divisor N) is shrunk toward the identity with the Ledoit-Wolf intensity
    lambda = min(beta2, delta2) / delta2, delta2 = |C - I|_F^2 / p, beta2 = sum_k |z_k z_k^T - C|_F^2 / (N^2 p), and
    rescaled with the unbiased sample standard deviations, so the variances are kept and the correlations multiplied
    by 1 - lambda (scale-equivariant: rescaling a coordinate rescales its row and column). Returns (covariance,
    lambda). Biased by construction; no Hartlap or Sellentin-Heavens factor applies."""
    import numpy as np
    x = _samples(samples)
    n, p = x.shape
    xc = x - x.mean(axis=0)
    sd_n = np.sqrt(np.mean(xc * xc, axis=0))
    if np.any(sd_n <= 0):
        raise SampleCovarianceError("a coordinate has zero sample variance")
    z = xc / sd_n
    corr = z.T @ z / n
    eye = np.eye(p)
    delta2 = float(np.sum((corr - eye) ** 2)) / p
    if p == 1 or delta2 <= 0.0:
        lam = 0.0
    else:
        beta2 = float(sum(np.sum((np.outer(zk, zk) - corr) ** 2) for zk in z)) / (n * n * p)
        lam = min(beta2, delta2) / delta2
    shrunk = lam * eye + (1.0 - lam) * corr
    sd = np.sqrt(np.diag(np.atleast_2d(np.cov(x, rowvar=False, ddof=1))))
    return shrunk * np.outer(sd, sd), float(lam)


def gaussianity(samples) -> dict:
    """Marginal skewness g1 and excess kurtosis g2 of each coordinate with their standard errors under normality
    (SE(g1) = sqrt(6 (N-2) / ((N+1)(N+3))), SE(g2) = sqrt(24 N (N-2)(N-3) / ((N+1)^2 (N+3)(N+5)))); bonferroni_p is
    the smallest two-sided normal p-value of the 2p z-scores times 2p (capped at 1). Needs SciPy."""
    import numpy as np
    from scipy.stats import norm
    x = _samples(samples)
    n, p = x.shape
    if n < 6:
        raise SampleCovarianceError("the moment check needs N >= 6")
    xc = x - x.mean(axis=0)
    m2 = np.mean(xc ** 2, axis=0)
    if np.any(m2 <= 0):
        raise SampleCovarianceError("a coordinate has zero sample variance")
    g1 = np.mean(xc ** 3, axis=0) / m2 ** 1.5
    g2 = np.mean(xc ** 4, axis=0) / m2 ** 2 - 3.0
    se1 = math.sqrt(6.0 * (n - 2) / ((n + 1) * (n + 3)))
    se2 = math.sqrt(24.0 * n * (n - 2) * (n - 3) / ((n + 1) ** 2 * (n + 3) * (n + 5)))
    z = np.concatenate([g1 / se1, (g2 + 6.0 / (n + 1)) / se2])  # E[g2] = -6/(N+1) under normality
    pmin = float(2.0 * norm.sf(np.max(np.abs(z))))
    return {"skewness": g1.tolist(), "excess_kurtosis": g2.tolist(), "max_abs_z": float(np.max(np.abs(z))),
            "bonferroni_p": min(1.0, pmin * 2 * p), "tests": 2 * p}


def data_is_a_replica(y, samples, rtol: float = 1e-12) -> str | None:
    """'replica k' when y equals a replica, 'replica mean' when it equals their mean, else None: such a data vector is
    not independent of the replicas, so neither Hartlap nor Sellentin-Heavens holds."""
    import numpy as np
    x = _samples(samples)
    y = np.asarray(y, dtype=float)
    if y.shape != (x.shape[1],):
        raise SampleCovarianceError("y and the samples must have the same dimension")
    scale = max(float(np.max(np.abs(x))), 1e-300)
    close = lambda a: bool(np.all(np.abs(a - y) <= rtol * scale))  # noqa: E731
    if close(x.mean(axis=0)):
        return "replica mean"
    for k, row in enumerate(x):
        if close(row):
            return f"replica {k}"
    return None

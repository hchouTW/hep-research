"""Corrections for covariances estimated from samples (hep-statistics UNC-1). Needs NumPy; SciPy for the Hotelling p-values.

A covariance S estimated from N replicas (simulations, a parametric bootstrap generated from the model) is itself
random: nu S follows a Wishart distribution with nu degrees of freedom, nu = N - 1 when S is computed about the sample
mean and nu = N when it is computed about a known mean (Wishart premise: replicas i.i.d. multivariate Gaussian). Its
inverse is biased, so a chi2 = r^T S^-1 r and the parameter errors of a fit with S are biased too. This module gives
the corrections; covariance_fit.py (--covariance-from-samples) applies them. All factors are for a data vector r
INDEPENDENT of the replicas (never one of them, nor their own mean) and for a model linear in its parameters; a
shrinkage estimate (ledoit_wolf) is not Wishart and takes none of them. For a bootstrap of the observed data the replicas
are independent draws given the data, so the factors hold with Sigma the bootstrap covariance of infinitely many
replicas; they do not correct the error of that covariance.

- Hartlap factor (Hartlap, Simon and Schneider 2007): E[S^-1] = Sigma^-1 nu / (nu - p - 1), so
  h = (nu - p - 1) / nu, i.e. (N - p - 2) / (N - 1) about the sample mean (the same function as the simulator
  calibration's bootstrap_report_factor in core/simulator_inference/likelihood.py, which this module calls) and (N - p - 1) / N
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
        from core.simulator_inference.likelihood import bootstrap_report_factor  # the simulator-calibration implementation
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


def exact_factor_vs_uncorrected(n_samples: int, p: int, n_theta: int, mean: str) -> float:
    """Variance inflation relative to the UNcorrected estimated parameter covariance (X^T S^-1 X)^-1, linear Gaussian
    model: (nu - 1) nu / [(nu - p + n_theta - 1)(nu - p + n_theta)] (exact_factor_vs_true divided by the mean
    (nu - p + n_theta) / nu of the uncorrected covariance in units of F^-1); the exact frequentist factor without a
    Hartlap factor, defined for nu - 1 > p - n_theta (so also for nu <= p + 1, where Hartlap is not)."""
    nu = degrees_of_freedom(n_samples, mean)
    return exact_factor_vs_true(n_samples, p, n_theta, mean) * nu / (nu - p + n_theta)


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
    by 1 - lambda (scale-equivariant: rescaling a coordinate rescales its row and column). The target is the diagonal
    of the sample variances (a correlation target, target "D" of Schafer and Strimmer 2005), not the scaled identity
    mu I of sklearn.covariance.LedoitWolf, so the intensity differs from sklearn's. Returns (covariance, lambda). Biased by construction; no Hartlap or Sellentin-Heavens factor applies."""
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


def _two_sided_normal_p(z):
    import numpy as np
    return np.array([math.erfc(abs(v) / math.sqrt(2.0)) for v in np.ravel(z)])


def skewness_test_z(g1, n: int):
    """D'Agostino (1970) skewness test: the sample skewness g1 = m3 / m2^1.5 of n Gaussian values mapped to a standard
    normal Z by the Johnson SU approximation (as scipy.stats.skewtest); valid for n >= 8."""
    import numpy as np
    if n < 8:
        raise SampleCovarianceError("the D'Agostino skewness test needs N >= 8")
    y = np.asarray(g1, dtype=float) * math.sqrt((n + 1.0) * (n + 3.0) / (6.0 * (n - 2.0)))
    beta2 = 3.0 * (n * n + 27.0 * n - 70.0) * (n + 1.0) * (n + 3.0) / ((n - 2.0) * (n + 5.0) * (n + 7.0) * (n + 9.0))
    w2 = -1.0 + math.sqrt(2.0 * (beta2 - 1.0))
    delta = 1.0 / math.sqrt(0.5 * math.log(w2))
    alpha = math.sqrt(2.0 / (w2 - 1.0))
    return delta * np.arcsinh(y / alpha)


def kurtosis_test_z(b2, n: int):
    """Anscombe and Glynn (1983) kurtosis test: the Pearson kurtosis b2 = m4 / m2^2 of n Gaussian values mapped to a
    standard normal Z (Wilson-Hilferty cube root, as scipy.stats.kurtosistest); used for n >= 5."""
    import numpy as np
    if n < 5:
        raise SampleCovarianceError("the Anscombe-Glynn kurtosis test needs N >= 5")
    e = 3.0 * (n - 1.0) / (n + 1.0)
    var = 24.0 * n * (n - 2.0) * (n - 3.0) / ((n + 1.0) ** 2 * (n + 3.0) * (n + 5.0))
    x = (np.asarray(b2, dtype=float) - e) / math.sqrt(var)
    sb1 = 6.0 * (n * n - 5.0 * n + 2.0) / ((n + 7.0) * (n + 9.0)) * math.sqrt(
        6.0 * (n + 3.0) * (n + 5.0) / (n * (n - 2.0) * (n - 3.0)))
    a = 6.0 + 8.0 / sb1 * (2.0 / sb1 + math.sqrt(1.0 + 4.0 / sb1 ** 2))
    denom = 1.0 + x * math.sqrt(2.0 / (a - 4.0))
    with np.errstate(divide="ignore"):
        term2 = np.sign(denom) * np.abs((1.0 - 2.0 / a) / denom) ** (1.0 / 3.0)
    z = (1.0 - 2.0 / (9.0 * a) - term2) / math.sqrt(2.0 / (9.0 * a))
    return np.where(denom == 0.0, np.inf, z)


def gaussianity(samples) -> dict:
    """Marginal Gaussianity of the replicas: for each coordinate the D'Agostino skewness test (N >= 8) and the
    Anscombe-Glynn kurtosis test (N >= 5), two-sided p-values from closed forms (NumPy only); bonferroni_p is the
    smallest p-value times the number of tests run (capped at 1), None when no test applies (N < 5); not_checked
    names the tests skipped for small N."""
    import numpy as np
    x = _samples(samples)
    n, p = x.shape
    xc = x - x.mean(axis=0)
    m2 = np.mean(xc ** 2, axis=0)
    if np.any(m2 <= 0):
        raise SampleCovarianceError("a coordinate has zero sample variance")
    g1 = np.mean(xc ** 3, axis=0) / m2 ** 1.5
    b2 = np.mean(xc ** 4, axis=0) / m2 ** 2
    out = {"skewness": g1.tolist(), "excess_kurtosis": (b2 - 3.0).tolist(), "not_checked": []}
    z_parts = []
    if n >= 8:
        z_parts.append(skewness_test_z(g1, n))
        out["skewness_test"] = "D'Agostino"
    else:
        out["not_checked"].append("skewness (D'Agostino test needs N >= 8)")
    if n >= 5:
        z_parts.append(kurtosis_test_z(b2, n))
        out["kurtosis_test"] = "Anscombe-Glynn"
    else:
        out["not_checked"].append("kurtosis (Anscombe-Glynn test needs N >= 5)")
    if not z_parts:
        out.update(tests=0, max_abs_z=None, bonferroni_p=None)
        return out
    z = np.concatenate(z_parts)
    pmin = float(np.min(_two_sided_normal_p(z)))
    out.update(tests=int(z.size), max_abs_z=float(np.max(np.abs(z))), bonferroni_p=min(1.0, pmin * z.size))
    return out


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

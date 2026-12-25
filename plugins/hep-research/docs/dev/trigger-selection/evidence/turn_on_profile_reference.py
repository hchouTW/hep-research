"""Independent reference fit of a binomial turn-on curve with profile-likelihood threshold intervals.

Model   eps(x) = A * G((x - mu)/sigma) at the bin centres, G one of
          erf       G(z) = Phi(z)
          logistic  G(z) = 1/(1 + exp(-z))
          gompertz  G(z) = exp(-exp(-z))
        optionally times a falling edge 1 - Phi((x - mu_high)/sigma_high).
Bounds  0 < A <= 1, sigma > 0. eps is clipped to [1e-12, 1 - 1e-12] in the likelihood.
Plateau the maximum of eps over the declared range; for a rising curve its value at the upper end `x_max`.
Threshold t: G((t - mu)/sigma) = fraction * G((x_max - mu)/sigma), with fraction = 0.99.
Interval  the two t with 2*[NLL_profile(t) - NLL_min] = 1, (A, sigma) minimized at each t.

All toys are fitted together (arrays with one row per toy). A root or fit that does not converge is counted and
its toy is marked, never treated as "not covered". `shape_spread` is the registered shape systematic.
`direct_search` and `endpoints_by_direct_search` repeats the interval for one toy
with a different parametrization and different optimizers (scipy), to test the reference against itself.
"""
import numpy as np
from scipy import optimize, special

CLIP = 1e-12
SHAPES = ("erf", "logistic", "gompertz")
DIRECT_OPTIONS = {"xatol": 1e-10, "fatol": 1e-11, "maxiter": 4000, "maxfev": 4000}
LOG_SQRT_2PI = 0.5 * np.log(2.0 * np.pi)


def log_shape(name, z):
    """log G(z)."""
    if name == "erf":
        return special.log_ndtr(z)
    if name == "logistic":
        return -np.logaddexp(0.0, -z)
    if name == "gompertz":
        return -np.exp(np.minimum(-z, 700.0))
    raise ValueError(name)


def log_slope(name, z):
    """d log G / dz."""
    if name == "erf":
        return np.exp(-0.5 * z * z - LOG_SQRT_2PI - special.log_ndtr(z))
    if name == "logistic":
        return special.expit(-z)
    if name == "gompertz":
        return np.exp(np.minimum(-z, 700.0))
    raise ValueError(name)


def inverse_log_shape(name, log_value):
    """z with log G(z) = log_value."""
    if name == "erf":
        return special.ndtri_exp(log_value)
    if name == "logistic":
        return -np.log(np.expm1(-log_value))
    if name == "gompertz":
        return -np.log(-log_value)
    raise ValueError(name)


def negative_log_likelihood(passed, trials, efficiency):
    p = np.clip(efficiency, CLIP, 1.0 - CLIP)
    return -np.sum(special.xlogy(passed, p) + special.xlog1py(trials - passed, -p), axis=-1)


def threshold(shape, mu, sigma, x_max, fraction=0.99):
    """Smallest x at which the rising curve reaches `fraction` of its plateau value."""
    return mu + sigma * inverse_log_shape(shape, np.log(fraction) + log_shape(shape, (x_max - mu) / sigma))


def _solve(matrix, vector):
    """Solve small symmetric systems, one per toy, with a tiny ridge against singular matrices."""
    scale = np.sqrt(np.maximum(np.einsum("...ii->...i", matrix), 1e-300))
    scaled = matrix / (scale[..., :, None] * scale[..., None, :])
    scaled += 1e-13 * np.eye(matrix.shape[-1])
    return np.linalg.solve(scaled, (vector / scale)[..., None])[..., 0] / scale


def fisher_scoring(model, parameters, passed, trials, upper=None, max_steps=200, tolerance=1e-10):
    """Batched binomial maximum likelihood.

    `model(parameters)` returns (efficiency, jacobian) of shapes (toys, bins) and (toys, bins, parameters).
    `upper` holds upper bounds: a parameter at its bound whose gradient pushes outwards is frozen. Only the first
    parameter (the amplitude) may have a finite bound that a step reaches from inside.
    Steps are halved until the NLL does not rise. Converged: the predicted gain in NLL is below `tolerance`.
    Returns (parameters, nll, information, converged).
    """
    theta = np.array(parameters, dtype=float)
    upper = np.full(theta.shape[1], np.inf) if upper is None else np.asarray(upper, float)

    def evaluate(values, rows):
        efficiency, jacobian = model(values, rows)
        p = np.clip(efficiency, CLIP, 1.0 - CLIP)
        jacobian = np.where((efficiency == p)[:, :, None], jacobian, 0.0)  # flat where clipped
        variance = p * (1.0 - p)
        nll = negative_log_likelihood(passed[rows], trials, p)
        gradient = np.einsum("tb,tbp->tp", (passed[rows] - trials * p) / variance, jacobian)
        information = np.einsum("tb,tbp,tbq->tpq", trials / variance, jacobian, jacobian)
        return nll, gradient, information

    everything = np.arange(theta.shape[0])
    nll, gradient, information = evaluate(theta, everything)
    converged = np.zeros(theta.shape[0], dtype=bool)
    active = everything
    for _ in range(max_steps):
        frozen = (theta[active] >= upper) & (gradient[active] > 0)
        reduced_gradient = np.where(frozen, 0.0, gradient[active])
        reduced_information = np.where(frozen[:, :, None] | frozen[:, None, :], 0.0, information[active])
        reduced_information += np.einsum("tp,pq->tpq", frozen.astype(float), np.eye(theta.shape[1]))
        step = _solve(reduced_information, reduced_gradient)
        over = np.flatnonzero(theta[active, 0] + step[:, 0] > upper[0])
        if over.size:  # best step of the quadratic model with the amplitude on its bound
            to_bound = upper[0] - theta[active[over], 0]
            rest = reduced_gradient[over, 1:] - reduced_information[over, 1:, 0] * to_bound[:, None]
            step[over, 0] = to_bound
            step[over, 1:] = _solve(reduced_information[over, 1:, 1:], rest)
        done = np.einsum("tp,tp->t", step, reduced_gradient) < tolerance
        converged[active[done]] = True
        active, step = active[~done], step[~done]
        if not active.size:
            break
        length = np.ones(active.size)
        pending = np.arange(active.size)
        for _ in range(40):
            rows = active[pending]
            trial = np.minimum(theta[rows] + length[pending, None] * step[pending], upper)
            new_nll, new_gradient, new_information = evaluate(trial, rows)
            better = new_nll <= nll[rows] + 1e-12 * np.abs(nll[rows])
            good = rows[better]
            theta[good], nll[good] = trial[better], new_nll[better]
            gradient[good], information[good] = new_gradient[better], new_information[better]
            pending = pending[~better]
            if not pending.size:
                break
            length[pending] *= 0.5
        if pending.size:  # no decrease possible: leave these toys unconverged
            active = np.delete(active, pending)
    return theta, nll, information, converged


def _rising(shape, x, amplitude, mu, sigma):
    z = (x - mu[:, None]) / sigma[:, None]
    efficiency = amplitude[:, None] * np.exp(log_shape(shape, z))
    return z, efficiency, efficiency * log_slope(shape, z)


def free_model(shape, x, falling=False):
    """Parameters (A, mu, log sigma) and, with a falling edge, (mu_high, log sigma_high)."""
    def model(theta, rows):
        sigma = np.exp(theta[:, 2])
        z, efficiency, slope = _rising(shape, x, theta[:, 0], theta[:, 1], sigma)
        columns = [efficiency / theta[:, :1], -slope / sigma[:, None], -slope * z]
        if falling:
            sigma_high = np.exp(theta[:, 4])
            z_high = (x - theta[:, 3:4]) / sigma_high[:, None]
            keep = special.ndtr(-z_high)
            density = np.exp(-0.5 * z_high ** 2 - LOG_SQRT_2PI)
            columns = [column * keep for column in columns]
            columns += [efficiency * density / sigma_high[:, None], efficiency * density * z_high]
            efficiency = efficiency * keep
        return efficiency, np.stack(columns, axis=-1)
    return model


def location_at_threshold(shape, t, sigma, x_max, fraction=0.99):
    """mu for which the threshold is t, and d mu / d sigma at fixed t. Newton iteration in u = (t - mu)/sigma."""
    log_fraction = np.log(fraction)
    span = (x_max - t) / sigma
    u = np.full(np.shape(t), inverse_log_shape(shape, log_fraction))
    for _ in range(60):
        value = log_shape(shape, u) - log_fraction - log_shape(shape, u + span)
        slope = log_slope(shape, u) - log_slope(shape, u + span)
        step = value / slope
        u = u - np.clip(step, -1.0, 1.0)
        if np.all(np.abs(step) < 1e-14 * (1 + np.abs(u))):
            break
    low, high = log_slope(shape, u), log_slope(shape, u + span)
    return t - sigma * u, (low * u - high * (u + span)) / (high - low)


def constrained_model(shape, x, t, x_max, fraction=0.99):
    """Parameters (A, log sigma) at a fixed threshold t per toy."""
    def model(theta, rows):
        sigma = np.exp(theta[:, 1])
        mu, dmu_dsigma = location_at_threshold(shape, t[rows], sigma, x_max, fraction)
        z, efficiency, slope = _rising(shape, x, theta[:, 0], mu, sigma)
        dz_dlog_sigma = -dmu_dsigma[:, None] - z
        return efficiency, np.stack([efficiency / theta[:, :1], slope * dz_dlog_sigma], axis=-1)
    return model


def starting_values(x, passed, trials):
    """Rough (A, mu, log sigma): plateau from the highest fifth of the bins, crossings by interpolation."""
    ratio = passed / trials
    plateau = np.clip(ratio[:, -max(3, x.size // 5):].mean(axis=1), 0.05, 0.999)
    smooth = np.maximum.accumulate(ratio, axis=1) / plateau[:, None]
    crossing = [x[np.argmax(smooth >= level, axis=1)] for level in (0.16, 0.5, 0.84)]
    sigma = np.maximum(0.5 * (crossing[2] - crossing[0]), 0.5 * (x[1] - x[0]))
    return np.stack([plateau, crossing[1], np.log(sigma)], axis=1)


def fit(x, passed, trials, shape="erf", x_max=None, fraction=0.99):
    """Free fit with the threshold and its inverse-Fisher (Hessian) standard error."""
    x_max = float(x[-1]) if x_max is None else x_max
    start = starting_values(x, passed, trials)
    if shape == "gompertz":
        start[:, 1] -= 0.4 * np.exp(start[:, 2])
    theta, nll, information, converged = fisher_scoring(free_model(shape, x), start, passed, trials,
                                                        upper=[1.0, np.inf, np.inf])
    mu, sigma = theta[:, 1], np.exp(theta[:, 2])
    t = threshold(shape, mu, sigma, x_max, fraction)
    u, w = (t - mu) / sigma, (x_max - mu) / sigma
    ratio = log_slope(shape, w) / log_slope(shape, u)
    # total differential of log G(u) - log G(w) = const, with d u = (dt - dmu)/sigma - u dlog(sigma)
    gradient = np.stack([np.zeros_like(t), 1.0 - ratio, sigma * (u - ratio * w)], axis=1)
    error = np.sqrt(np.einsum("tp,tp->t", gradient, _solve(information, gradient)))
    return {"amplitude": theta[:, 0], "mu": mu, "sigma": sigma, "nll": nll, "threshold": t,
            "hessian_error": error, "converged": converged, "shape": shape, "x_max": x_max, "fraction": fraction}


def shape_spread(x, passed, trials, x_max=None, fraction=0.99):
    """Largest |threshold - erf threshold| of the logistic and Gompertz fits; returns (spread, fits by shape)."""
    fits = {shape: fit(x, passed, trials, shape, x_max, fraction) for shape in SHAPES}
    centre = fits["erf"]["threshold"]
    return np.maximum(np.abs(fits["logistic"]["threshold"] - centre),
                      np.abs(fits["gompertz"]["threshold"] - centre)), fits


def fit_with_falling_edge(x, passed, trials, shape="erf"):
    """Free fit of the rising curve times the falling edge 1 - Phi((x - mu_high)/sigma_high)."""
    middle = x.size // 2
    plateau = np.clip((passed / trials)[:, middle - 2:middle + 3].mean(axis=1), 0.05, 0.999)
    edges = []
    for side, direction in ((slice(0, middle), 1), (slice(x.size - 1, middle - 1, -1), -1)):
        positions = x[side]
        ratio = np.maximum.accumulate((passed / trials)[:, side], axis=1) / plateau[:, None]
        crossing = [positions[np.argmax(ratio >= level, axis=1)] for level in (0.16, 0.5, 0.84)]
        edges += [crossing[1], np.log(np.maximum(0.5 * direction * (crossing[2] - crossing[0]), 0.5 * (x[1] - x[0])))]
    start = np.stack([plateau] + edges, axis=1)
    theta, nll, _, converged = fisher_scoring(free_model(shape, x, falling=True), start, passed, trials,
                                              upper=[1.0] + [np.inf] * 4)
    return {"amplitude": theta[:, 0], "mu": theta[:, 1], "sigma": np.exp(theta[:, 2]), "mu_high": theta[:, 3],
            "sigma_high": np.exp(theta[:, 4]), "nll": nll, "converged": converged}


def profile_delta(x, passed, trials, result, t, start=None):
    """2*[NLL_profile(t) - NLL_min], the minimizing (A, log sigma), and convergence flags."""
    if start is None:
        start = np.stack([result["amplitude"], np.log(result["sigma"])], axis=1)
    model = constrained_model(result["shape"], x, t, result["x_max"], result["fraction"])
    theta, nll, _, converged = fisher_scoring(model, start, passed, trials, upper=[1.0, np.inf])
    return 2.0 * (nll - result["nll"]), theta, converged


def profile_interval(x, passed, trials, result, delta=1.0, max_iterations=60, relative_tolerance=1e-9):
    """Lower and upper endpoints; `failed` marks toys with a missing bracket, root or minimization.

    The bracket starts at the Hessian endpoint and grows; the root is found by the Illinois false-position method
    in sqrt(2 Delta NLL), which is almost linear in t.
    """
    toys = result["threshold"].size
    failed = ~result["converged"]
    target = np.sqrt(delta)
    endpoints = []
    for sign in (-1.0, 1.0):
        inner = result["threshold"].copy()
        inner_value = np.full(toys, -target)
        outer = inner + sign * np.sqrt(delta) * result["hessian_error"]
        outer_value = np.full(toys, np.nan)
        pending = np.arange(toys)
        for _ in range(40):
            value, converged = _signed_root(x, passed, trials, result, outer, pending, target)
            outer_value[pending] = value
            failed[pending[~converged]] = True
            short = (value < 0) & converged
            inner[pending[short]], inner_value[pending[short]] = outer[pending[short]], value[short]
            pending = pending[short]
            if not pending.size:
                break
            growth = 0.25 * result["hessian_error"][pending]
            proposal = outer[pending] + sign * growth
            if sign > 0:  # the threshold cannot exceed the end of the range
                proposal = np.minimum(proposal, 0.5 * (outer[pending] + result["x_max"]))
            outer[pending] = proposal
        failed[pending] = True
        pending = np.flatnonzero(~failed)
        root = np.where(failed, np.nan, outer)
        side = np.zeros(toys)
        for _ in range(max_iterations):
            if not pending.size:
                break
            a, b = inner[pending], outer[pending]
            fa, fb = inner_value[pending], outer_value[pending]
            root[pending] = (a * fb - b * fa) / (fb - fa)
            value, converged = _signed_root(x, passed, trials, result, root, pending, target)
            failed[pending[~converged]] = True
            low = value < 0
            rows_low, rows_high = pending[low], pending[~low]
            outer_value[rows_low] *= np.where(side[rows_low] == -1, 0.5, 1.0)
            inner_value[rows_high] *= np.where(side[rows_high] == 1, 0.5, 1.0)
            inner[rows_low], inner_value[rows_low], side[rows_low] = root[rows_low], value[low], -1
            outer[rows_high], outer_value[rows_high], side[rows_high] = root[rows_high], value[~low], 1
            pending = pending[(np.abs(value) > relative_tolerance) & converged]
        failed[pending] = True
        endpoints.append(root)
    return {"low": endpoints[0], "high": endpoints[1], "failed": failed}


def _signed_root(x, passed, trials, result, t, rows, target):
    selected = {key: (value[rows] if isinstance(value, np.ndarray) else value) for key, value in result.items()}
    q, _, converged = profile_delta(x, passed[rows], trials, selected, t[rows])
    return np.sqrt(np.maximum(q, 0.0)) - target, converged


def _restarted_nelder_mead(function, start, restarts):
    best = optimize.minimize(function, start, method="Nelder-Mead", options=DIRECT_OPTIONS)
    for _ in range(restarts):
        best = optimize.minimize(function, best.x, method="Nelder-Mead", options=DIRECT_OPTIONS)
    return best


def direct_search(x, passed, trials, shape="erf", x_max=None, fraction=0.99):
    """Best fit of one toy by restarted Nelder-Mead in (sqrt(1 - A), log sigma, mu).

    Returns (threshold, minimum of the NLL, (sqrt(1 - A), log sigma)). A = 1 is an interior point here.
    """
    x_max = float(x[-1]) if x_max is None else x_max

    def nll(p):
        return negative_log_likelihood(passed, trials, (1.0 - p[0] ** 2)
                                       * np.exp(log_shape(shape, (x - p[2]) / np.exp(p[1]))))
    amplitude, mu, log_sigma = starting_values(x, passed[None, :], trials)[0]
    # a single start can stall short of the minimum, so the lowest of three starts counts
    best = min((_restarted_nelder_mead(nll, np.array([np.sqrt(1 - amplitude), log_sigma + shift, mu]), 3)
                for shift in (-0.3, 0.0, 0.3)), key=lambda result: result.fun)
    t = threshold(shape, best.x[2], np.exp(best.x[1]), x_max, fraction)
    return float(t), float(best.fun), best.x[:2]


def endpoints_by_direct_search(x, passed, trials, shape="erf", x_max=None, fraction=0.99, delta=1.0):
    """Interval endpoints of one toy: mu from the threshold by Brent, the profile by Nelder-Mead, roots by Brent."""
    x_max = float(x[-1]) if x_max is None else x_max
    centre, minimum, nuisance = direct_search(x, passed, trials, shape, x_max, fraction)

    def nll(p, t):
        sigma = np.exp(p[1])

        def mismatch(mu):
            return (log_shape(shape, (t - mu) / sigma) - np.log(fraction)
                    - log_shape(shape, (x_max - mu) / sigma))
        if t >= x_max or mismatch(t + 12 * sigma) >= 0:
            return np.inf  # no curve of this width has its threshold at t
        mu = optimize.brentq(mismatch, t - 12 * sigma, t + 12 * sigma, xtol=1e-13, rtol=1e-14)
        return negative_log_likelihood(passed, trials, (1.0 - p[0] ** 2)
                                       * np.exp(log_shape(shape, (x - mu) / sigma)))

    def excess(t):
        inner = _restarted_nelder_mead(lambda p: nll(p, t), nuisance, 1)
        return np.sqrt(max(2.0 * (inner.fun - minimum), 0.0)) - np.sqrt(delta)

    roots = []
    for sign in (-1, 1):
        step = 0.02 * np.exp(nuisance[1])
        while excess(centre + sign * step) < 0:
            step *= 1.5
        roots.append(optimize.brentq(excess, centre, centre + sign * step, xtol=1e-9))
    return roots[0], roots[1]

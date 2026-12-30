"""The analysis families of gen_stats.py (EV9): seeded inputs, the analysis with switchable mistakes, a second computation
of the correct answer by another route, and the write-up.

A family gives
  inputs(rng, u)      the inputs; u selects the unusual but correct variant
  run(d, m, u)        the stated results with the mistakes named in the set m (empty: correct)
  oracle(d, u)        the correct results again, computed differently (numerical minimum, explicit sums, other formula)
  shown(d, m)         what data.json shows (a mistake may change how an input is described)
  text(d, r, m, u)    [(heading, paragraphs)]: the write-up says what was done, mistakes included, without a hint
  MISTAKES            {name: (statement, tags)}; tags from "numerical", "convention"
  WITHHELD            (input, what is missing, where the text says it comes from, keywords)
"""
from __future__ import annotations

import math

import numpy as np
from scipy import linalg, optimize, stats

HBAR_EV_S, N_A = 6.582119569e-16, 6.02214076e23


def g(x, n=5) -> str:
    return f"{x:.{n}g}"


def lst(v, n=5) -> str:
    return ", ".join(g(x, n) for x in v)


class BinnedFit:
    title = "Signal yield and cross section from a binned mass spectrum"
    MISTAKES = {
        "ndf": ("The goodness of fit uses 19 degrees of freedom for 20 bins although two yields were fitted; it must be 18, which changes the p-value.", ()),
        "delta-one": ("The joint 68.27 % region of two parameters uses a rise of 1 in -2 ln L; that is the one-parameter value, two parameters need 2.30.", ()),
        "fixed-background": ("The signal uncertainty is taken from the curvature with the background yield held fixed, although the background is fitted; the correlation between the two yields is lost and the uncertainty is too small.", ("numerical",)),
        "luminosity-twice": ("The luminosity uncertainty is counted twice: it is already part of the quoted acceptance-times-efficiency uncertainty and is added again.", ()),
    }
    WITHHELD = ("acceptance_times_efficiency", "the acceptance times efficiency", "the signal-simulation note of the group", ["efficiency", "acceptance"])

    @staticmethod
    def inputs(rng, u):
        e = np.linspace(100, 160, 21)
        m0, w, k = rng.uniform(118, 135), rng.uniform(2.2, 3.2), rng.uniform(30, 50)
        fs = np.diff(stats.norm.cdf(e, m0, w))
        fb = -np.diff(np.exp(-(e - 100) / k))
        fs, fb = (np.round(f / f.sum(), 6) for f in (fs, fb))
        fs, fb = fs / fs.sum(), fb / fb.sum()
        n = rng.poisson(rng.uniform(110, 170) * fs + rng.uniform(1300, 1900) * fb)
        return {"bin_edges_GeV": e.tolist(), "counts": n.tolist(), "signal_template": fs.tolist(), "background_template": fb.tolist(),
                "acceptance_times_efficiency": round(rng.uniform(0.25, 0.45), 4), "acceptance_times_efficiency_relative_uncertainty": round(rng.uniform(0.02, 0.03), 4),
                "luminosity_fb-1": round(rng.uniform(30, 90), 1), "luminosity_relative_uncertainty": round(rng.uniform(0.035, 0.05), 4)}

    @staticmethod
    def _finish(d, s, b, var, var_fixed, m, u):
        n, fs, fb = (np.array(d[k], float) for k in ("counts", "signal_template", "background_template"))
        mu = s * fs + b * fb
        dev = 2 * float(np.sum(mu - n + np.where(n > 0, n * np.log(np.where(n > 0, n, 1) / mu), 0)))
        ndf = 19 if "ndf" in m else 18
        sig = math.sqrt(var_fixed if "fixed-background" in m else var)
        rise = 1.0 if u or "delta-one" in m else float(-2 * math.log(1 - stats.chi2.cdf(1, 1)))
        x = s / (d["acceptance_times_efficiency"] * d["luminosity_fb-1"])
        rel2 = d["acceptance_times_efficiency_relative_uncertainty"] ** 2 + d["luminosity_relative_uncertainty"] ** 2 * (2 if "luminosity-twice" in m else 1)
        return {"signal_yield": s, "signal_yield_uncertainty": sig, "background_yield": b, "deviance": dev, "ndf": ndf, "p_value": float(stats.chi2.sf(dev, ndf)),
                "joint_region_half_width_signal": math.sqrt(rise) * sig, "cross_section_fb": x, "cross_section_uncertainty_fb": x * math.sqrt((sig / s) ** 2 + rel2)}

    @classmethod
    def run(cls, d, m, u):
        n, fs, fb = (np.array(d[k], float) for k in ("counts", "signal_template", "background_template"))
        T, p = np.stack([fs, fb], 1), np.array([100.0, n.sum() - 100])
        for _ in range(60):
            mu = T @ p
            H = (T * (n / mu ** 2)[:, None]).T @ T
            p = p + np.linalg.solve(H, T.T @ (n / mu - 1))
        mu = T @ p
        H = (T * (n / mu ** 2)[:, None]).T @ T
        return cls._finish(d, float(p[0]), float(p[1]), float(np.linalg.inv(H)[0, 0]), float(1 / H[0, 0]), m, u)

    @classmethod
    def oracle(cls, d, u):
        n, fs, fb = (np.array(d[k], float) for k in ("counts", "signal_template", "background_template"))

        def nll(s, b):
            mu = s * fs + b * fb
            return float(np.sum(mu - n * np.log(mu)))

        def prof(s):
            r = optimize.minimize_scalar(lambda b: nll(s, b), bounds=(200, 6000), method="bounded", options={"xatol": 1e-9})
            return r.fun, r.x
        s = optimize.minimize_scalar(lambda s: prof(s)[0], bounds=(1, 600), method="bounded", options={"xatol": 1e-7}).x
        h = 4.0  # curvature of the profile likelihood: no matrix inverted; Richardson step

        def curv(h):
            return (prof(s + h)[0] - 2 * prof(s)[0] + prof(s - h)[0]) / h ** 2
        return cls._finish(d, s, prof(s)[1], 1 / ((4 * curv(h / 2) - curv(h)) / 3), 0.0, set(), u)

    @staticmethod
    def shown(d, m):
        if "luminosity-twice" in m:
            a, b = d["acceptance_times_efficiency_relative_uncertainty"], d["luminosity_relative_uncertainty"]
            d = {**d, "acceptance_times_efficiency_relative_uncertainty": math.hypot(a, b), "note_on_acceptance_uncertainty": "includes the luminosity calibration"}
        return d

    @staticmethod
    def text(d, r, m, u):
        eff = d["acceptance_times_efficiency"]
        a = d["acceptance_times_efficiency_relative_uncertainty"]
        a = math.hypot(a, d["luminosity_relative_uncertainty"]) if "luminosity-twice" in m else a
        return [
            ("Purpose", ["We extract the yield of a narrow resonance above a smooth background in a one-dimensional mass spectrum and convert it into a cross section times branching fraction. The spectrum, the two templates and all calibration constants are in data.json. "
                         "The analysis has a single signal hypothesis at a mass fixed before the data were opened, so no trial factor enters."]),
            ("Spectrum and templates", ["Selected candidates are counted in 20 bins of 3 GeV between 100 and 160 GeV. The candidates are independent, every event enters once, and the count in each bin is a Poisson variable. "
                                        f"The total number of candidates is {sum(d['counts'])}, and the least populated bin holds {min(d['counts'])}.",
                                        "The signal template is a Gaussian integrated over each bin, with the resolution measured on a calibration line. The background template is a falling exponential whose slope was fixed in a large control sample; "
                                        "the statistical uncertainty of that slope changes the signal yield by less than one percent of its uncertainty and is left out. Both templates are normalised to one over the fit range, so the two free parameters of the model are the signal yield S and the background yield B. "
                                        "The expected content of bin i is S times the signal fraction plus B times the background fraction."]),
            ("Fit", ["S and B are both free and are found by maximising the product of the 20 Poisson probabilities. The likelihood has one maximum, and the solution was reached from three different starting points with the same result to seven digits. "
                     f"The fit gives S = {g(r['signal_yield'])} and B = {g(r['background_yield'])}. As it must for templates normalised over the range, the sum of the two equals the number of candidates.",
                     ("The statistical uncertainty of S is the inverse square root of the second derivative of -ln L with respect to S at the maximum, evaluated with B at its fitted value: "
                      if "fixed-background" in m else
                      "The statistical uncertainty of S is the square root of the diagonal element of the inverse of the two-by-two matrix of second derivatives of -ln L at the maximum, so it contains the correlation with the fitted B: ")
                     + f"{g(r['signal_yield_uncertainty'])}. The likelihood is close to parabolic within two standard deviations of the maximum, so a symmetric uncertainty is adequate."]),
            ("Goodness of fit", [f"The agreement of the fitted model with the spectrum is judged by the likelihood ratio to the saturated model, twice the sum over bins of (mu - n + n ln(n/mu)). Its value is {g(r['deviance'])}. "
                                 + ("The normalisation of the model to the spectrum costs one degree of freedom, so the 20 bins leave 19. " if "ndf" in m else "Two yields were fitted to 20 bins, which leaves 18 degrees of freedom. ")
                                 + f"All expected bin contents are above ten, so the chi-square distribution describes this statistic well enough for the purpose, and the p-value is {g(r['p_value'], 4)}. No bin was merged or removed after looking at the residuals."]),
            ("Joint region for the two yields", [
                "For later combinations the region in the (S, B) plane is also given. " +
                ("We quote the contour on which -2 ln L exceeds its minimum by 1. This is a convention of the later combination, which needs the contour whose projections are the one-parameter uncertainties; as a joint region for two parameters the contour holds 39.3 % probability, not 68.3 %, and it must not be read as a 68.3 % region. "
                 if u else "It is meant to contain the true pair of yields with 68.27 % probability in the Gaussian approximation. " +
                 ("It is bounded by the contour on which -2 ln L exceeds its minimum by 1. " if "delta-one" in m else "It is bounded by the contour on which -2 ln L exceeds its minimum by 2.30, the 68.27 % point of the chi-square distribution for two degrees of freedom. "))
                + f"The largest excursion of this contour from the best fit along S is {g(r['joint_region_half_width_signal'])}, listed as the half width in data.json."]),
            ("Cross section", [f"The cross section times branching fraction is the signal yield divided by the acceptance times efficiency and by the integrated luminosity. The acceptance times efficiency is {'taken from the signal-simulation note of the group' if eff is None else g(eff)}, with a relative uncertainty of {100 * a:.2f} %"
                               + (", a number that already contains the luminosity calibration, since the efficiency was measured by counting a reference process of known cross section in the same data" if "luminosity-twice" in m else ", which does not contain the luminosity") + ". "
                               f"The integrated luminosity is {g(d['luminosity_fb-1'])} fb^-1 with a relative uncertainty of {100 * d['luminosity_relative_uncertainty']:.2f} %.",
                               f"The result is {g(r['cross_section_fb'])} fb. Its uncertainty is the sum in quadrature of three relative terms: the statistical uncertainty of S, the uncertainty of the acceptance times efficiency and the uncertainty of the luminosity. The total is {g(r['cross_section_uncertainty_fb'])} fb."]),
        ]


class LifetimeFit:
    title = "Lifetime from an unbinned fit in a finite decay-time window"
    MISTAKES = {
        "no-upper-edge": ("The likelihood ignores the upper edge of the decay-time window: the exponential is normalised to infinity, so the lifetime (mean minus lower edge) is biased low and its statistical uncertainty is too small.", ("numerical",)),
        "planck-h": ("The width is computed as h divided by the lifetime; it is hbar divided by the lifetime, so the quoted width is too large by a factor of 2 pi.", ("convention",)),
        "scale-twice": ("The time-scale uncertainty is counted twice, once inside the statistical uncertainty and once as a systematic uncertainty.", ()),
        "average-without-systematics": ("The average with the earlier result weights this measurement by its statistical uncertainty alone, leaving out its systematic uncertainty, so its weight is too large and the uncertainty of the average too small.", ()),
    }
    WITHHELD = ("window_ps", "the edges of the decay-time window", "the trigger configuration database", ["window", "edge", "decay-time range"])

    @staticmethod
    def inputs(rng, u):
        lo, hi, tau = round(rng.uniform(0.2, 0.5), 2), round(rng.uniform(4.0, 5.0), 2), rng.uniform(1.4, 1.9)
        q = rng.uniform(0, 1, 160)
        t = lo - tau * np.log(1 - q * (1 - math.exp(-(hi - lo) / tau)))
        return {"decay_times_ps": [round(float(x), 4) for x in t], "window_ps": [lo, hi], "time_scale_factor": round(rng.uniform(1.004, 1.012), 4), "time_scale_relative_uncertainty": round(rng.uniform(0.04, 0.06), 4),
                "acceptance_systematic_ps": round(rng.uniform(0.05, 0.09), 4), "earlier_result_ps": [round(tau * rng.uniform(0.94, 1.06), 3), round(rng.uniform(0.12, 0.2), 3)]}

    @staticmethod
    def _finish(d, tau, stat, m):
        k, rk = d["time_scale_factor"], d["time_scale_relative_uncertainty"]
        tc, st = k * tau, k * stat
        if "scale-twice" in m:
            st = math.hypot(st, rk * tc)
        sy = math.hypot(d["acceptance_systematic_ps"], rk * tc)
        tot = math.hypot(st, sy)
        x2, s2 = d["earlier_result_ps"]
        mine = st if "average-without-systematics" in m else tot
        w1, w2 = 1 / mine ** 2, 1 / s2 ** 2
        av = (w1 * tc + w2 * x2) / (w1 + w2)
        return {"tau_fit_ps": tau, "tau_ps": tc, "statistical_uncertainty_ps": st, "systematic_uncertainty_ps": sy, "total_uncertainty_ps": tot, "average_ps": av,
                "average_uncertainty_ps": 1 / math.sqrt(w1 + w2), "width_meV": HBAR_EV_S / (av * 1e-12) * 1e3 * (2 * math.pi if "planck-h" in m else 1)}

    @classmethod
    def run(cls, d, m, u):
        t, (lo, hi) = np.array(d["decay_times_ps"]), d["window_ps"]
        W, x = hi - lo, float(t.mean()) - lo
        tau = x
        if "no-upper-edge" not in m:
            for _ in range(500):
                tau = x + W / math.expm1(W / tau)
        e = math.exp(W / tau)
        var = tau ** 2 - W ** 2 * e / (e - 1) ** 2
        stat = tau / math.sqrt(len(t)) if "no-upper-edge" in m else tau ** 2 / math.sqrt(len(t) * var)
        return cls._finish(d, tau, stat, m)

    @classmethod
    def oracle(cls, d, u):
        t, (lo, hi) = np.array(d["decay_times_ps"]), d["window_ps"]

        def nll(lam):
            return float(lam * np.sum(t - lo) - len(t) * math.log(lam) + len(t) * math.log(-math.expm1(-lam * (hi - lo))))
        lam = optimize.minimize_scalar(nll, bounds=(0.05, 5), method="bounded", options={"xatol": 1e-10}).x

        def c(h):
            return (nll(lam + h) - 2 * nll(lam) + nll(lam - h)) / h ** 2
        s = 1 / math.sqrt((4 * c(0.01) - c(0.02)) / 3)
        return cls._finish(d, 1 / lam, s / lam ** 2, set())

    @staticmethod
    def shown(d, m):
        return d

    @staticmethod
    def text(d, r, m, u):
        w = d["window_ps"]
        edges = "with edges that are set in the trigger configuration database" if w is None else f"between {w[0]} ps and {w[1]} ps"
        lowhigh = "the lower edge" if w is None else f"{w[0]} ps"
        if "no-upper-edge" in m:
            fit = ["An exponential distribution has no memory, so the lower edge of the window only shifts the origin. The probability density of a decay time t is taken as exp(-(t - t_min)/tau)/tau for t above t_min. "
                   f"The maximum of the likelihood is then reached at the mean decay time minus the lower edge, which gives tau = {g(r['tau_fit_ps'])} ps. The upper edge of the window lies at more than two lifetimes and is not part of the density."]
        elif u:
            fit = ["The density is written with the decay constant lambda = 1/tau, because -ln L is closer to a parabola in lambda than in tau: f(t) = lambda exp(-lambda (t - t_min)) / (1 - exp(-lambda (t_max - t_min))). The denominator restricts the density to the window, both edges included. "
                   f"The maximum likelihood estimate is invariant under a change of parameter, so the fitted lambda is inverted and gives tau = {g(r['tau_fit_ps'])} ps without any correction for the transformation."]
        else:
            fit = ["The probability density of a decay time t inside the window is exp(-(t - t_min)/tau) / (tau (1 - exp(-(t_max - t_min)/tau))). The denominator restricts the density to the window, both edges included. "
                   f"The likelihood is maximised numerically over tau and gives tau = {g(r['tau_fit_ps'])} ps. The solution also satisfies the equation that sets the mean of the truncated exponential equal to the mean of the sample."]
        if "no-upper-edge" in m:
            err = f"The relative statistical uncertainty of a lifetime measured with N = {len(d['decay_times_ps'])} decays is one over the square root of N, so the fitted value has an uncertainty of {g(r['tau_fit_ps'] / math.sqrt(len(d['decay_times_ps'])))} ps before the scale correction. "
        elif u:
            err = "The uncertainty of lambda follows from the second derivative of -ln L at the maximum, and the uncertainty of tau is tau squared times that of lambda. "
        else:
            err = "The statistical uncertainty follows from the second derivative of -ln L at the maximum, with the window in the density. It is larger than tau over the square root of N, because the window hides part of the exponential. "
        return [
            ("Purpose", ["This note measures the mean lifetime of a weakly decaying hadron from the decay times of individual, fully reconstructed candidates, applies one calibration, and averages the result with an earlier independent measurement. The list of decay times and all constants are in data.json."]),
            ("Sample", [f"The sample holds {len(d['decay_times_ps'])} decays with a decay time {edges}. The selection keeps candidates only inside this window, and its efficiency inside the window is constant within the systematic uncertainty given below. "
                        "The background was reduced to a negligible level by a mass requirement and a vertex requirement; the sideband shows an expectation of less than half an event, which moves the lifetime by far less than any uncertainty quoted here. The decays are independent of each other.",
                        "The decay-time resolution is below two percent of the lifetime. For an exponential, a resolution this small changes the density inside the window by a negligible amount, so the resolution is not part of the model. No binning is used at any point."]),
            ("Likelihood fit", fit),
            ("Time scale and statistical uncertainty", [
                f"The decay time is computed from the flight length and the momentum. The absolute scale was calibrated with a reference decay, and all fitted times are multiplied by {g(d['time_scale_factor'])}, with a relative uncertainty of {100 * d['time_scale_relative_uncertainty']:.2f} %. The calibrated lifetime is {g(r['tau_ps'])} ps.",
                err + ("The time-scale uncertainty scales with every fitted time and is therefore folded into the statistical uncertainty in quadrature. " if "scale-twice" in m else "It is multiplied by the same scale factor as the lifetime. ")
                + f"The statistical uncertainty of the calibrated lifetime is {g(r['statistical_uncertainty_ps'])} ps."]),
            ("Systematic uncertainty", [f"Two sources are considered. The first is the variation of the efficiency with decay time inside the window, studied with simulated decays and worth {g(d['acceptance_systematic_ps'])} ps. The second is the uncertainty of the time scale, applied to the calibrated lifetime. "
                                        f"The two are independent and are added in quadrature, which gives {g(r['systematic_uncertainty_ps'])} ps. The statistical and the systematic uncertainty are independent as well, and their sum in quadrature is {g(r['total_uncertainty_ps'])} ps."]),
            ("Average with the earlier result", [
                f"An earlier experiment with different instruments and an independent calibration found {d['earlier_result_ps'][0]} ps with a total uncertainty of {d['earlier_result_ps'][1]} ps. The two results share no source of uncertainty. They are averaged with inverse-variance weights, "
                + ("where the variance of the present result is the square of its statistical uncertainty and that of the earlier one the square of its total uncertainty. " if "average-without-systematics" in m else "where each variance is the square of the total uncertainty of the result. ")
                + f"The average is {g(r['average_ps'])} ps with an uncertainty of {g(r['average_uncertainty_ps'])} ps. The two inputs agree well within their uncertainties, so no scale factor is applied.",
                f"For comparison with calculations the average is also expressed as a total width, " + ("the Planck constant divided by the lifetime, with h = 4.135668e-15 eV s. " if "planck-h" in m else "hbar divided by the lifetime, with hbar = 6.582120e-16 eV s. ") + f"The width is {g(r['width_meV'])} meV."]),
            ("Checks", [f"The mean decay time of the sample above {lowhigh} was recomputed by hand from the list. The sample was split by magnet polarity and by data-taking period; the lifetimes of the parts agree within their statistical uncertainties."]),
        ]


class CountingLimit:
    title = "Half-life limit from a counting search"
    MISTAKES = {
        "not-cls": ("The limit is called a CLs limit but is computed from P(N <= n | s + b) alone; CLs divides this by P(N <= n | b), which gives a larger limit on the signal.", ()),
        "two-sided-level": ("The 90 % CL upper limit is computed with a tail probability of 0.05, the level of the upper edge of a central 90 % interval; a one-sided 90 % limit needs 0.10.", ()),
        "no-abundance": ("The number of candidate nuclei uses the full detector mass and leaves out the isotopic abundance, so it is too large and the half-life limit too strong.", ("convention",)),
        "live-time-twice": ("The live-time fraction is applied twice: the exposure is already given in live time.", ("convention",)),
        "mean-for-median": ("The expected limit is described as the median over background-only experiments but is computed as their mean; for a discrete, skewed distribution the two differ.", ("numerical",)),
    }
    WITHHELD = ("expected_background", "the expected background", "the background model of the companion paper", ["background"])

    @staticmethod
    def inputs(rng, u):
        while True:
            b = round(rng.uniform(1.6, 4.4), 2)
            n = int(rng.poisson(b))
            if 1 <= n <= 5 and abs(n - b) < 1.6 and CountingLimit._median_n(b) != n:
                return {"observed_events": n, "expected_background": b, "confidence_level": 0.90, "exposure_kg_yr": round(rng.uniform(40, 160), 1), "live_time_fraction": round(rng.uniform(0.82, 0.93), 3),
                        "isotopic_abundance": round(rng.uniform(0.62, 0.9), 3), "molar_mass_g_mol": round(rng.uniform(75, 136), 2), "signal_efficiency": round(rng.uniform(0.3, 0.7), 3)}

    @staticmethod
    def _median_n(b):
        return int(stats.poisson.ppf(0.5, b))

    @staticmethod
    def _limit(n, b, a, cls):
        den = stats.poisson.cdf(n, b) if cls else 1.0
        f = (lambda s: stats.poisson.cdf(n, s + b) / den - a)
        return 0.0 if f(0) <= 0 else float(optimize.brentq(f, 0, 200, xtol=1e-12))

    @classmethod
    def _finish(cls, d, s, ex, m):
        nuclei = d["exposure_kg_yr"] * 1e3 / d["molar_mass_g_mol"] * N_A * (1 if "no-abundance" in m else d["isotopic_abundance"]) * (d["live_time_fraction"] if "live-time-twice" in m else 1)
        f = math.log(2) * d["signal_efficiency"] * nuclei
        return {"signal_upper_limit": s, "expected_signal_upper_limit": ex, "nuclei_times_years": nuclei, "half_life_lower_limit_yr": f / s, "expected_half_life_limit_yr": f / ex}

    @classmethod
    def run(cls, d, m, u):
        b, n, c = d["expected_background"], d["observed_events"], "not-cls" not in m
        a = 0.05 if "two-sided-level" in m else 0.10
        if "mean-for-median" in m:
            ex = sum(stats.poisson.pmf(k, b) * cls._limit(k, b, a, c) for k in range(40))
        else:
            ex = cls._limit(cls._median_n(b), b, a, c)
        return cls._finish(d, cls._limit(n, b, a, c), float(ex), m)

    @classmethod
    def oracle(cls, d, u):
        def bayes(n, b):  # posterior of s for a flat prior: the 90 % point of a Gamma distribution cut at b
            t = stats.gamma.sf(b, n + 1)
            return float(stats.gamma.isf(0.10 * t, n + 1)) - b
        b, c, k = d["expected_background"], 0.0, 0
        while True:
            c += math.exp(-b) * b ** k / math.factorial(k)
            if c >= 0.5:
                break
            k += 1
        return cls._finish(d, bayes(d["observed_events"], b), bayes(k, b), set())

    @staticmethod
    def shown(d, m):
        return d

    @staticmethod
    def text(d, r, m, u):
        b, lev = d["expected_background"], "0.05" if "two-sided-level" in m else "0.10"
        tail = (f"The probability content is chosen so that {lev} remains above the limit, as for the upper edge of a central 90 % interval. " if "two-sided-level" in m else f"The search looks for an excess only, so the whole {lev} is placed on one side. ")
        if u:
            how = ["The limit is Bayesian. The prior for the signal expectation s is flat for s >= 0, the background expectation is fixed, and the likelihood is the Poisson probability of the observed count. The posterior is integrated from zero until it holds 90 % of the probability. "
                   "For a single count with a known background, this integral is algebraically the same as the CLs construction, P(N <= n | s + b) / P(N <= n | b) = 0.10, so the number can be compared directly with CLs limits of other searches. The flat prior is a stated convention and not a claim of ignorance."]
        elif "not-cls" in m:
            how = [f"The upper limit on the signal expectation s is set with the CLs method at 90 % confidence level. It is the value of s for which the probability of observing {d['observed_events']} events or fewer, P(N <= n | s + b), falls to {lev}. " + tail +
                   "The CLs method protects against excluding signals to which the search is not sensitive."]
        else:
            how = [f"The upper limit on the signal expectation s is set with the CLs method at 90 % confidence level. It is the value of s for which the ratio P(N <= n | s + b) / P(N <= n | b) falls to {lev}. " + tail +
                   "The CLs method protects against excluding signals to which the search is not sensitive; the price is some over-coverage at small s."]
        exp = ("The expected limit is the median limit of many background-only experiments. It is computed by running the procedure for every possible count k and summing the limits, weighted with the Poisson probability of k for the expected background. " if "mean-for-median" in m else
               "The expected limit is the median limit of many background-only experiments. The limit rises with the count, so the median limit is the limit for the median count of a Poisson distribution with the expected background. ")
        return [
            ("Purpose", ["This note derives a lower limit on the half-life of a rare nuclear decay from the number of events in a fixed energy window. The window, the event selection and the statistical method were fixed before the events in the window were counted. All inputs are in data.json."]),
            ("Counting result", [f"The final selection leaves {d['observed_events']} events in the window. The expected background is " + ("given by the background model of the companion paper" if b is None else f"{b} events") +
                                 ", obtained from a fit to the wide energy range on both sides of the window. Its relative uncertainty is below two percent, which changes the limit by less than one percent of its value, and it is treated as known. "
                                 "The observed count is compatible with background alone, so the result is given as a limit."]),
            ("Limit on the signal", [*how, f"The limit is {g(r['signal_upper_limit'])} signal events. The equation is solved numerically, and the solution is stable at the level of one part in a million."]),
            ("Expected limit", [exp + f"The result is {g(r['expected_signal_upper_limit'])} signal events. The observed and the expected limit differ by an amount that is usual for a count this small, where one event more or less moves the limit visibly."]),
            ("Exposure and number of nuclei", [
                f"The exposure is {d['exposure_kg_yr']} kg yr. It is the detector mass, counted as the mass of the element, multiplied by the live time; periods with a calibration source, with high noise or with a dead data acquisition are already removed from it. " +
                (f"The live-time fraction of {d['live_time_fraction']} is then applied to obtain the time during which decays could be recorded. " if "live-time-twice" in m else f"The live-time fraction of the run, {d['live_time_fraction']}, is listed in data.json for information only and does not enter again. "),
                f"The number of nuclei observed for one year is the exposure in grams divided by the molar mass of {d['molar_mass_g_mol']} g/mol and multiplied by the Avogadro constant, 6.02214076e23 per mol" +
                (f". The material is enriched; its abundance of the decaying isotope is {d['isotopic_abundance']}. " if "no-abundance" in m else f", and by the abundance of the decaying isotope in the enriched material, {d['isotopic_abundance']}. ") +
                f"The product is {g(r['nuclei_times_years'])} nuclei times years."]),
            ("Half-life limit", [f"The decay is so slow that the number of nuclei does not change during the measurement. The half-life limit is ln 2 times the signal efficiency times the nuclei times years, divided by the limit on the number of signal events. The signal efficiency, which contains the containment of both electrons and the window, is {d['signal_efficiency']}; "
                                 "its relative uncertainty of two percent is not propagated, because its effect is far below the statistical spread of the limit.",
                                 f"The observed limit is a half-life above {g(r['half_life_lower_limit_yr'])} years at 90 % {'credibility' if u else 'confidence level'}, and the expected limit is {g(r['expected_half_life_limit_yr'])} years."]),
            ("Checks", ["The numbers of the limit computation were reproduced with an independent program that uses the relation between Poisson sums and the chi-square distribution. The window was shifted by half its width to either side in the background model; the expected background changed by the amount expected from the slope."]),
        ]


class CorrelatedSpectrum:
    title = "Integral and shape test of a flux spectrum with correlated systematic uncertainties"
    MISTAKES = {
        "diagonal-chi2": ("The chi-square comparison with the prediction uses only the diagonal of the covariance matrix, although the scale and the unfolding uncertainties are correlated between bins.", ("numerical",)),
        "scale-uncorrelated": ("In the integral the scale uncertainty, common to all bins, is added in quadrature bin by bin as if it were independent; it must be added linearly, so the uncertainty of the integral is too small.", ()),
        "scale-in-ratio": ("The scale uncertainty is propagated into the ratio of the two bands although it cancels there, because it moves both bands by the same factor.", ()),
        "scale-twice": ("The scale uncertainty is counted twice: the quoted unfolding uncertainty already contains it.", ()),
    }
    WITHHELD = ("neighbour_correlation", "the correlation coefficient of the unfolding uncertainty between neighbouring bins", "the technical note on the unfolding", ["correlation", "covariance"])

    @staticmethod
    def inputs(rng, u):
        e = [1.0, 1.6, 2.5, 4.0, 6.3, 10.0, 16.0]
        c = [math.sqrt(a * b) for a, b in zip(e, e[1:])]
        pred = [100 * x ** -1.7 for x in c]
        r, rho = round(rng.uniform(0.035, 0.05), 4), round(rng.uniform(0.55, 0.75), 2)
        un = [round(float(x), 4) for x in rng.uniform(0.02, 0.035, 6)]
        st = [round(float(0.012 * 1.35 ** i), 4) for i in range(6)]
        L = np.linalg.cholesky(np.array([[rho ** abs(i - j) for j in range(6)] for i in range(6)]))
        z = 1 + r * rng.normal() * 0.8 + np.array(un) * (L @ rng.normal(size=6)) + np.array(st) * rng.normal(size=6)
        return {"bin_edges_GeV": e, "flux": [float(g(p * k, 5)) for p, k in zip(pred, z)], "prediction": [float(g(p, 5)) for p in pred], "statistical_relative_uncertainty": st, "unfolding_relative_uncertainty": un,
                "neighbour_correlation": rho, "scale_relative_uncertainty": r}

    @staticmethod
    def _parts(d, m):
        un = np.array(d["unfolding_relative_uncertainty"])
        if "scale-twice" in m:
            un = np.hypot(un, d["scale_relative_uncertainty"])
        return np.array(d["statistical_relative_uncertainty"]), un, d["scale_relative_uncertainty"]

    @classmethod
    def run(cls, d, m, u):
        st, un, r = cls._parts(d, m)
        y, p, w = np.array(d["flux"]), np.array(d["prediction"]), np.diff(d["bin_edges_GeV"])
        K = np.array([[d["neighbour_correlation"] ** abs(i - j) for j in range(6)] for i in range(6)])

        def cov(v, scale=True):
            return np.diag((st * v) ** 2) + K * np.outer(un * v, un * v) + (r ** 2 * np.outer(v, v) if scale else 0)
        C = cov(p)
        dlt = y - p
        chi2 = float(np.sum(dlt ** 2 / np.diag(C))) if "diagonal-chi2" in m else float(dlt @ np.linalg.solve(C, dlt))
        I = float(w @ y)
        vi = float(w @ cov(y, False) @ w) + (float(np.sum((r * w * y) ** 2)) if "scale-uncorrelated" in m else (r * I) ** 2)
        lo, hi = w * np.array([1, 1, 1, 0, 0, 0]), w * np.array([0, 0, 0, 1, 1, 1])
        a, b = float(lo @ y), float(hi @ y)
        J = lo / b - a * hi / b ** 2
        vr = float(J @ cov(y, False) @ J) + ((r * a / b) ** 2 if "scale-in-ratio" in m else 0)
        return {"chi2": chi2, "ndf": 6, "p_value": float(stats.chi2.sf(chi2, 6)), "integral": I, "integral_uncertainty": math.sqrt(vi), "band_ratio": a / b, "band_ratio_uncertainty": math.sqrt(vr)}

    @classmethod
    def oracle(cls, d, u):
        st, un, r = cls._parts(d, set())
        y, p, w, rho = d["flux"], d["prediction"], np.diff(d["bin_edges_GeV"]), d["neighbour_correlation"]
        L = linalg.sqrtm(np.array([[rho ** abs(i - j) for j in range(6)] for i in range(6)])).real
        # chi-square with one nuisance parameter for the scale and six for the unfolding, minimised as linear least squares
        A = np.zeros((13, 7))
        A[:6, 0] = [r * p[i] / (st[i] * p[i]) for i in range(6)]
        A[:6, 1:] = [[un[i] * p[i] * L[i, k] / (st[i] * p[i]) for k in range(6)] for i in range(6)]
        A[6:, :] = np.eye(7)
        q = np.array([(y[i] - p[i]) / (st[i] * p[i]) for i in range(6)] + [0] * 7)
        res = q - A @ np.linalg.lstsq(A, q, rcond=None)[0]
        chi2 = float(res @ res)
        I = sum(w[i] * y[i] for i in range(6))
        low, high = sum(w[i] * y[i] for i in range(3)), sum(w[i] * y[i] for i in range(3, 6))

        def moved(f, h=1e-5):  # response of f to each independent source, summed in quadrature
            tot = 0.0
            for k in range(13):
                def shift(s):
                    v = [y[i] * (1 + s * (r if k == 0 else un[i] * L[i, k - 1] if k < 7 else st[i] * (i == k - 7))) for i in range(6)]
                    return f(v)
                tot += ((shift(h) - shift(-h)) / (2 * h)) ** 2
            return math.sqrt(tot)
        return {"chi2": chi2, "ndf": 6, "p_value": float(stats.gamma.sf(chi2 / 2, 3)), "integral": I, "integral_uncertainty": moved(lambda v: sum(w[i] * v[i] for i in range(6))), "band_ratio": low / high,
                "band_ratio_uncertainty": moved(lambda v: sum(w[i] * v[i] for i in range(3)) / sum(w[i] * v[i] for i in range(3, 6)))}

    @classmethod
    def shown(cls, d, m):
        if "scale-twice" in m:
            d = {**d, "unfolding_relative_uncertainty": cls._parts(d, m)[1].tolist(), "note_on_unfolding_uncertainty": "includes the scale uncertainty"}
        return d

    @staticmethod
    def text(d, r, m, u):
        rho, sc = d["neighbour_correlation"], f"{100 * d['scale_relative_uncertainty']:.2f} %"
        if "diagonal-chi2" in m:
            chi = "The squared difference in each bin is divided by the total variance of that bin, which contains the statistical, the unfolding and the scale uncertainty, and the six terms are summed. "
        elif u:
            chi = ("Instead of inverting a covariance matrix, we give the scale and the unfolding uncertainties nuisance parameters: one for the scale and six for the independent components of the unfolding uncertainty, each with a unit Gaussian constraint. The chi-square with statistical uncertainties only is minimised over all seven, with the constraint terms added. "
                   "For Gaussian uncertainties this gives exactly the same value as the full covariance matrix. The seven nuisance parameters come with seven constraints, so they do not change the number of degrees of freedom. ")
        else:
            chi = "The chi-square is the product of the vector of differences, the inverse of the full six-by-six covariance matrix and the vector of differences again. The covariance matrix is the sum of a diagonal statistical part, the unfolding part with its correlations, and the scale part, which is fully correlated. "
        return [
            ("Purpose", ["We summarise a measured flux spectrum in three numbers: a chi-square test against a prediction that was published before the measurement, the integral over the full energy range, and the ratio of the low-energy to the high-energy band. The spectrum, the prediction and the uncertainties are in data.json."]),
            ("Spectrum", [f"The flux is given in six bins between {d['bin_edges_GeV'][0]} and {d['bin_edges_GeV'][-1]} GeV as an average over each bin, in arbitrary but common units per GeV. The measured values are {lst(d['flux'])}, and the prediction, averaged over the same bins, is {lst(d['prediction'])}. "
                          "The prediction has no free parameter and its own uncertainty is negligible."]),
            ("Uncertainties", ["Three kinds of uncertainty are given relative to the flux. The statistical uncertainties are independent between bins; the correlations that the unfolding induces between them are below one percent and are neglected. "
                               "The unfolding uncertainty comes from the choice of the response model. It is correlated between bins: the correlation coefficient between bins i and j is c to the power |i - j|, with c " + ("given in the technical note on the unfolding. " if rho is None else f"= {rho}. ") +
                               f"Its size per bin is listed in data.json" + (f"; the listed values already contain the scale uncertainty of {sc}, because the response model was varied together with the energy scale. " if "scale-twice" in m else " and does not contain the scale uncertainty. ") +
                               f"The scale uncertainty of {sc} comes from the exposure and moves all bins up or down by the same factor."]),
            ("Test of the prediction", [chi + "The unfolding and scale uncertainties are multiplicative, so for this test they are scaled to the prediction, which avoids the known bias towards low values that arises when they are scaled to the fluctuating measurement. "
                                        f"The result is {g(r['chi2'])}. No parameter was fitted, so there are 6 degrees of freedom, and the p-value is {g(r['p_value'], 4)}."]),
            ("Integral flux", [f"The integral is the sum over bins of flux times bin width, {g(r['integral'])}. The statistical and unfolding contributions to its uncertainty follow from the covariance matrix, with the bin widths as weights. " +
                               ("The scale contribution of each bin, the scale uncertainty times the flux times the bin width, is added in quadrature over the six bins and then to the rest. " if "scale-uncorrelated" in m else
                                "The scale uncertainty moves all bins together, so its contribution is the scale uncertainty times the integral, added in quadrature to the rest. ") + f"The total uncertainty is {g(r['integral_uncertainty'])}."]),
            ("Ratio of the two bands", [f"The ratio divides the integral over the first three bins by the integral over the last three and is {g(r['band_ratio'])}. It describes the hardness of the spectrum in a single number. The statistical and unfolding uncertainties are propagated to first order with the derivatives of the ratio with respect to the six fluxes, correlations included. " +
                                       ("The scale uncertainty applies to the measured fluxes and is added in quadrature as a relative uncertainty of the ratio. " if "scale-in-ratio" in m else "The scale uncertainty changes numerator and denominator by the same factor and therefore drops out. ") +
                                       f"The uncertainty of the ratio is {g(r['band_ratio_uncertainty'])}."]),
            ("Checks", ["The covariance matrix is positive definite; its smallest eigenvalue is well above the rounding error. The first-order propagation to the ratio was compared with a direct shift of each source by one standard deviation, and the two agree to better than one percent of the uncertainty."]),
        ]


class Combination:
    title = "Combination of three channels with a shared systematic uncertainty"
    MISTAKES = {
        "no-correlation": ("The combination treats the three total uncertainties as independent although the calibration uncertainty is common to all channels; weights, central value and uncertainty are wrong.", ()),
        "ndf-three": ("The compatibility chi-square uses three degrees of freedom; one is lost to the fitted common value, so there are two.", ()),
        "shared-again": ("The common calibration uncertainty is added again to the uncertainty of the combined value, which already contains it.", ()),
        "one-sided": ("The p-value for a deviation from the reference in either direction is computed from one tail; the stated question is two-sided, so it is too small by a factor of two.", ()),
    }
    WITHHELD = ("calibration_uncertainty", "the calibration uncertainty of the third channel", "the calibration report of the third channel", ["calibration", "third channel", "channel 3"])

    @staticmethod
    def inputs(rng, u):
        for _ in range(4000):
            tr = rng.uniform(70, 90)
            st, own = np.round(rng.uniform(0.8, 2.2, 3), 2), np.round(rng.uniform(0.5, 1.4, 3), 2)
            c = np.round(rng.uniform(3.2, 4.2, 3) if not u else np.array([rng.uniform(1.0, 1.8), rng.uniform(2.0, 2.8), rng.uniform(4.2, 5.5)]), 2)
            x = np.round(tr + c * rng.normal() + np.hypot(st, own) * rng.normal(size=3), 2)
            d = {"channel_values": x.tolist(), "statistical_uncertainty": st.tolist(), "channel_systematic_uncertainty": own.tolist(), "calibration_uncertainty": c.tolist(),
                 "reference_value": [round(tr + rng.uniform(-1, 1) * 9, 2), round(rng.uniform(0.8, 1.5), 2)]}
            r = Combination.run(d, set(), u)
            if (min(r["weights"]) < -0.08 if u else min(r["weights"]) > 0.05) and r["compatibility_p_value"] > 0.05 and 1 < abs(r["deviation_sigma"]) < 2.6 and min(abs(w) for w in r["weights"]) > 0.03:
                return d
        raise RuntimeError("no combination inputs")

    @staticmethod
    def _tail(d, mean, sig, w, chi2, m):
        ref, sr = d["reference_value"]
        if "shared-again" in m:
            sig = math.hypot(sig, float(np.dot(w, d["calibration_uncertainty"])))
        z = (mean - ref) / math.hypot(sig, sr)
        return {"weights": [float(k) for k in w], "combined_value": mean, "combined_uncertainty": sig, "compatibility_chi2": chi2, "compatibility_ndf": 3 if "ndf-three" in m else 2,
                "compatibility_p_value": float(stats.chi2.sf(chi2, 3 if "ndf-three" in m else 2)), "deviation_sigma": z, "deviation_p_value": float(stats.norm.sf(abs(z)) * (1 if "one-sided" in m else 2))}

    @classmethod
    def run(cls, d, m, u):
        x, c = np.array(d["channel_values"]), np.array(d["calibration_uncertainty"])
        ind = np.array(d["statistical_uncertainty"]) ** 2 + np.array(d["channel_systematic_uncertainty"]) ** 2
        C = np.diag(ind + c ** 2) if "no-correlation" in m else np.diag(ind) + np.outer(c, c)
        k = np.linalg.solve(C, np.ones(3))
        w = k / k.sum()
        mean = float(w @ x)
        return cls._tail(d, mean, float(1 / math.sqrt(k.sum())), w, float((x - mean) @ np.linalg.solve(C, x - mean)), m)

    @classmethod
    def oracle(cls, d, u):
        x, c = d["channel_values"], d["calibration_uncertainty"]
        ind = [a * a + b * b for a, b in zip(d["statistical_uncertainty"], d["channel_systematic_uncertainty"])]

        def f(p):  # common value and one constrained calibration shift
            return sum((x[i] - p[0] - p[1] * c[i]) ** 2 / ind[i] for i in range(3)) + p[1] ** 2
        # normal equations of this quadratic form, solved by hand
        A = sum(1 / i for i in ind)
        B = sum(ci / i for ci, i in zip(c, ind))
        D = sum(ci * ci / i for ci, i in zip(c, ind)) + 1
        P, Q = sum(a / i for a, i in zip(x, ind)), sum(a * ci / i for a, ci, i in zip(x, c, ind))
        det = A * D - B * B
        mean, th = (D * P - B * Q) / det, (A * Q - B * P) / det
        w = [(D / i - B * ci / i) / det for ci, i in zip(c, ind)]
        return cls._tail(d, mean, math.sqrt(D / det), w, f((mean, th)), set())

    @staticmethod
    def shown(d, m):
        return d

    @staticmethod
    def text(d, r, m, u):
        c = d["calibration_uncertainty"]
        return [
            ("Purpose", ["Three channels measure the same quantity with different final states. This note combines them into one value, tests whether they are compatible, and compares the combination with a reference value that comes from an unrelated experiment. All numbers, in the same units, are in data.json."]),
            ("Inputs", [f"The three channel results are {lst(d['channel_values'])}. Their statistical uncertainties are {lst(d['statistical_uncertainty'])}; the event samples do not overlap, so these are independent. "
                        f"Each channel also has systematic uncertainties of its own, {lst(d['channel_systematic_uncertainty'])}, from its background model and its efficiency. They come from separate control samples and are independent as well.",
                        "The third component is the uncertainty of the common energy calibration. One calibration constant enters all three channels, so a shift of the constant moves all three results in the same direction. The channels react with different strength: " +
                        (f"the effect of one standard deviation of the constant is {lst([k for k in c if k is not None])} for the first two channels, and for the third channel it is given in its calibration report. " if None in c else f"the effect of one standard deviation of the constant is {lst(c)}. ") +
                        "All uncertainties are Gaussian to a good approximation and do not depend on the measured value."]),
            ("Combination", [("The total uncertainty of each channel is the sum in quadrature of its three components. The channels are averaged with weights proportional to the inverse square of the total uncertainty, and the uncertainty of the average is the inverse square root of the sum of the inverse squares. " if "no-correlation" in m else
                              "The combination is the best linear unbiased estimate. The covariance matrix has the squares of the statistical and of the channel uncertainties on its diagonal, and the product of the calibration effects of channels i and j is added to every element ij, the diagonal included. "
                              "The weights are the row sums of the inverse matrix divided by the sum of all its elements, and the variance of the combined value is one over that sum. ")
                             + f"The weights are {lst(r['weights'], 4)}; they add up to one. The combined value is {g(r['combined_value'])}.",
                             *(["One weight is negative. This is expected and not an error: the third channel is much more sensitive to the calibration than the others, so its difference from them measures the calibration constant, and the best use of that information is to subtract part of it. The combined value may then lie outside the range of the most precise inputs."] if u else []),
                             ("The calibration uncertainty of the combined value, the weighted sum of the three calibration effects, is added in quadrature to account for the common source. " if "shared-again" in m else "The calibration uncertainty is part of this procedure and nothing is added afterwards. " if "no-correlation" not in m else "") +
                             f"The uncertainty of the combined value is {g(r['combined_uncertainty'])}."]),
            ("Compatibility of the channels", [
                ("The chi-square for the hypothesis that the three channels measure one common value is the sum of the squared differences from the combined value, each divided by the squared total uncertainty of the channel. " if "no-correlation" in m else
                 "The chi-square for the hypothesis that the three channels measure one common value uses the differences from the combined value and the inverse of the same covariance matrix. ")
                + f"Its value is {g(r['compatibility_chi2'])}. " + ("With three channels there are 3 degrees of freedom" if "ndf-three" in m else "Three channels and one fitted value leave 2 degrees of freedom")
                + f", and the p-value is {g(r['compatibility_p_value'], 4)}. The channels are compatible, and no scale factor is applied to the uncertainty."]),
            ("Comparison with the reference", [f"The reference value is {d['reference_value'][0]} with an uncertainty of {d['reference_value'][1]}. It was obtained with another technique and shares no uncertainty with the present channels. The question asked before the combination was whether the two values differ, in either direction.",
                                              f"The difference divided by the quadratic sum of the two uncertainties is {g(r['deviation_sigma'])} standard deviations. " +
                                              ("The corresponding p-value is the probability of the Gaussian tail beyond this number, " if "one-sided" in m else "The corresponding p-value is the probability of a Gaussian deviation at least this large in either direction, ") + f"{g(r['deviation_p_value'], 4)}. We do not interpret a difference of this size as evidence for a disagreement."]),
            ("Checks", ["The combination was repeated with each channel left out in turn; the changes of the combined value are of the size expected from the change of its uncertainty. The inversion of the matrix was verified by multiplying it with its inverse."]),
        ]


class Unfolding:
    title = "Unfolded spectrum and total cross section by least squares"
    MISTAKES = {
        "diagonal-total": ("The uncertainty of the total uses only the variances of the unfolded bins; the bins are anticorrelated through the unfolding, so the covariances must be included.", ("numerical",)),
        "background-variance": ("The statistical uncertainty of the subtracted background estimate is left out of the variance of the subtracted counts.", ()),
        "efficiency-twice": ("The efficiency is applied twice: the columns of the response matrix already sum to the efficiency, and the unfolded yields are divided by it again.", ("convention",)),
        "ndf-eight": ("The refolding chi-square uses eight degrees of freedom; four yields were fitted to eight bins, so there are four.", ()),
    }
    WITHHELD = ("luminosity_pb-1", "the integrated luminosity", "the luminosity bulletin of the run period", ["luminosity"])

    @staticmethod
    def inputs(rng, u):
        true = np.array([5200, 3900, 2600, 1500]) * rng.uniform(0.85, 1.15, 4)
        eff = np.round(rng.uniform(0.45, 0.75, 4), 3)
        cen, wid = np.array([0.5, 2.5, 4.5, 6.5]), rng.uniform(1.3, 1.6)
        R = np.array([[stats.norm.cdf(i + 1, c + 0.5, wid) - stats.norm.cdf(i, c + 0.5, wid) for c in cen] for i in range(8)])
        R = np.round(R / R.sum(0) * eff, 5)
        b = np.array([260, 240, 215, 190, 170, 150, 130, 115]) * rng.uniform(0.8, 1.3) * 2.2
        k = round(rng.uniform(0.5, 0.8), 2)
        be = rng.poisson(b * k) / k
        n = rng.poisson(R @ true + b)
        return {"observed_counts": n.tolist(), "background_estimate": np.round(be, 2).tolist(), "background_sample_to_data_ratio": k, "response_matrix": R.tolist(), "efficiency": R.sum(0).round(5).tolist(), "luminosity_pb-1": round(rng.uniform(20, 60), 2)}

    @staticmethod
    def _finish(d, t, C, chi2, m):
        eff = R = np.array(d["response_matrix"]).sum(0)
        if "efficiency-twice" in m:
            t, C = t / eff, C / np.outer(eff, eff)
        del R
        tot = float(t.sum())
        st = math.sqrt(float(np.trace(C) if "diagonal-total" in m else C.sum()))
        ndf = 8 if "ndf-eight" in m else 4
        return {"unfolded_yields": t.tolist(), "unfolded_uncertainties": np.sqrt(np.diag(C)).tolist(), "refolding_chi2": chi2, "refolding_ndf": ndf, "refolding_p_value": float(stats.chi2.sf(chi2, ndf)),
                "total_yield": tot, "total_yield_uncertainty": st, "cross_section_pb": tot / d["luminosity_pb-1"], "cross_section_uncertainty_pb": st / d["luminosity_pb-1"]}

    @classmethod
    def run(cls, d, m, u):
        n, b, R = np.array(d["observed_counts"], float), np.array(d["background_estimate"]), np.array(d["response_matrix"])
        v = n + (0 if "background-variance" in m else b / d["background_sample_to_data_ratio"])
        C = np.linalg.inv((R / v[:, None]).T @ R)
        t = C @ (R / v[:, None]).T @ (n - b)
        res = n - b - R @ t
        return cls._finish(d, t, C, float(np.sum(res ** 2 / v)), m)

    @classmethod
    def oracle(cls, d, u):
        n, b, R = np.array(d["observed_counts"], float), np.array(d["background_estimate"]), np.array(d["response_matrix"])
        sb = np.sqrt(b / d["background_sample_to_data_ratio"])
        A = np.zeros((16, 12))  # four yields and eight constrained background shifts
        A[:8, :4] = R / np.sqrt(n)[:, None]
        A[:8, 4:] = np.diag(sb / np.sqrt(n))
        A[8:, 4:] = np.eye(8)
        q = np.concatenate([(n - b) / np.sqrt(n), np.zeros(8)])
        U, s, Vt = np.linalg.svd(A, full_matrices=False)
        x = Vt.T @ ((U.T @ q) / s)
        C = (Vt.T / s ** 2) @ Vt
        res = q - A @ x
        return cls._finish(d, x[:4], C[:4, :4], float(res @ res), set())

    @staticmethod
    def shown(d, m):
        return d

    @staticmethod
    def text(d, r, m, u):
        lum = d["luminosity_pb-1"]
        if u:
            var = ("The background is not subtracted beforehand. Each of the eight background contents is a nuisance parameter, constrained by a Gaussian term to its estimate within the statistical uncertainty of the simulated sample, the square root of the estimate divided by the ratio. The chi-square with the variances of the observed counts is minimised over the four yields and the eight nuisance parameters together. "
                   "For Gaussian uncertainties this equals a fit to the subtracted counts in which the variance of the background estimate is added to that of the counts. ")
        elif "background-variance" in m:
            var = "The background estimate is subtracted from the observed counts. The variance of each subtracted count is the observed count, as for any Poisson variable, and the bins are independent. The four yields minimise the chi-square between the subtracted counts and the folded yields. "
        else:
            var = "The background estimate is subtracted from the observed counts. The variance of each subtracted count is the observed count plus the variance of the background estimate, which is the estimate divided by the ratio of simulated to real luminosity, and the bins are independent. The four yields minimise the chi-square between the subtracted counts and the folded yields. "
        return [
            ("Purpose", ["A spectrum measured in eight detector-level bins is corrected for resolution and efficiency, and the total yield is converted into a fiducial cross section. The counts, the background, the response matrix and the luminosity are in data.json. The response was derived from simulation that describes the resolution in control data; its uncertainty is treated in a separate note and is not part of the numbers here."]),
            ("Counts and background", [f"The observed counts are {', '.join(map(str, d['observed_counts']))}. They are large enough for the Gaussian approximation, and weighting with observed instead of expected counts changes the result by much less than the statistical uncertainty.",
                                       f"The background comes from a simulated sample that corresponds to {d['background_sample_to_data_ratio']} times the luminosity of the data; its counts were divided by this ratio. The estimates per bin are {lst(d['background_estimate'])}. The normalisation of the simulation was checked in a sideband and agrees with the data."]),
            ("Response matrix", ["Element (i, j) of the response matrix is the probability that an event generated in particle-level bin j is selected and reconstructed in detector-level bin i. Events that fail the selection are not counted anywhere, so the sum over i of column j is the efficiency of particle-level bin j. "
                                 f"These sums are {lst(d['efficiency'])} and are listed separately in data.json. Migrations into the fiducial region from outside are part of the background."]),
            ("Unfolding", ["There are eight detector-level bins for four particle-level yields, so the problem is overdetermined and is solved by least squares without regularisation. The particle-level bins are wider than the resolution, which keeps the amplification of statistical fluctuations moderate. " + var,
                           ("The yields found in this way describe selected events, and each is divided by the efficiency of its bin to obtain the yield before selection. " if "efficiency-twice" in m else "Because the columns of the matrix contain the efficiency, the yields found in this way are the yields before selection, and no further correction is applied. ") +
                           f"The unfolded yields are {lst(r['unfolded_yields'])}, with uncertainties {lst(r['unfolded_uncertainties'], 4)} from the diagonal of the covariance matrix of the fit. Neighbouring bins are anticorrelated, as usual for an unfolding."]),
            ("Quality of the solution", [f"The unfolded yields are folded again and compared with the measurement. The minimum chi-square is {g(r['refolding_chi2'])}. " + ("The comparison is made in eight bins, so there are 8 degrees of freedom" if "ndf-eight" in m else "Eight bins and four fitted yields leave 4 degrees of freedom") +
                                         f", and the p-value is {g(r['refolding_p_value'], 4)}. The spectrum is well described."]),
            ("Total yield and cross section", [f"The sum of the four yields is {g(r['total_yield'], 6)}. " + ("Its uncertainty is the sum in quadrature of the uncertainties of the four bins, " if "diagonal-total" in m else "Its uncertainty is the square root of the sum of all sixteen elements of the covariance matrix, so the anticorrelations between bins are included; it is ") +
                                              f"{g(r['total_yield_uncertainty'])}. The integrated luminosity is " + ("taken from the luminosity bulletin of the run period" if lum is None else f"{lum} pb^-1") + ". The fiducial cross section is the total yield divided by the luminosity, " +
                                              f"{g(r['cross_section_pb'])} pb with a statistical uncertainty of {g(r['cross_section_uncertainty_pb'])} pb. The uncertainty of the luminosity is quoted separately in the final paper."]),
            ("Checks", ["The procedure was applied to simulated spectra with known yields. The mean of the unfolded yields agrees with the generated ones, and the spread agrees with the uncertainty from the fit. Changing the generated spectrum within reasonable limits does not change the result, as expected for an unregularised solution."]),
        ]


class LookElsewhere:
    title = "Global significance of a local excess in a mass scan"
    MISTAKES = {
        "two-tails": ("The local p-value counts both tails; the discovery test statistic is zero for deficits, so the local p-value is the upper tail only and is half as large.", ()),
        "no-reference-level": ("The extrapolation of the number of upcrossings uses exp(-c/2) and leaves out the reference level c0 at which they were counted; it must be exp(-(c - c0)/2), so the global p-value is too small.", ("numerical",)),
        "all-crossings": ("The toy experiments count all crossings of the reference level, upward and downward; the formula needs upcrossings only, so the mean number is about twice too large.", ("numerical",)),
        "local-as-global": ("The significance quoted as global in the conclusion is the local significance.", ("convention",)),
    }
    WITHHELD = ("toy_crossings", "the number of upcrossings in the background-only toy experiments", "the toy production log", ["upcrossing", "toy", "crossing"])

    @staticmethod
    def inputs(rng, u):
        x = np.arange(80)
        ker = np.exp(-0.5 * ((x[:, None] - x[None, :]) / 2.6) ** 2)
        z = ker @ rng.normal(size=80) / np.sqrt((ker ** 2).sum(1)) * 0.9
        peak = int(rng.integers(15, 65))
        z = z + (rng.uniform(3.9, 4.5) - z[peak]) * np.exp(-0.5 * ((x - peak) / 2.6) ** 2)
        q = np.round(np.where(z > 0, z, 0) ** 2, 4)
        lam = rng.uniform(2.3, 3.3)  # what the resolution of 26 GeV gives over 800 GeV (Rice formula: 2.7)
        N = 40000
        c = float(q.max())
        toys = rng.poisson(lam, 100)
        pg = stats.norm.sf(math.sqrt(c)) + float(toys.mean()) * math.exp(-(c - 0.5) / 2)
        k = int(rng.binomial(N, pg))
        while abs(k - N * pg) > math.sqrt(N * pg) or k < 10:  # the text says that the two methods agree
            k = int(rng.binomial(N, pg)) if N * pg > 12 else 12
            if N * pg <= 12:
                break
        return {"mass_points_GeV": (200 + 10 * x).tolist(), "q0": q.tolist(), "reference_level": 0.5, "toy_crossings": toys.tolist(), **({"toys_total": N, "toys_with_larger_maximum": k} if u else {})}

    @staticmethod
    def _finish(d, c, pl, nu, snu, pg, spg, m):
        zg = float(stats.norm.isf(pg))
        return {"q0_max": c, "local_significance": math.sqrt(c), "local_p_value": pl, "mean_upcrossings": nu, "mean_upcrossings_uncertainty": snu, "global_p_value": pg, "global_p_value_uncertainty": spg,
                "quoted_global_significance": math.sqrt(c) if "local-as-global" in m else zg}

    @classmethod
    def run(cls, d, m, u):
        c, c0 = float(max(d["q0"])), d["reference_level"]
        pl = float(stats.norm.sf(math.sqrt(c))) * (2 if "two-tails" in m else 1)
        k = np.array(cls.shown(d, m)["toy_crossings"], float)
        nu, snu = float(k.mean()), float(k.std(ddof=1) / math.sqrt(len(k)))
        f = math.exp(-(c if "no-reference-level" in m else c - c0) / 2)
        pg, spg = pl + nu * f, snu * f
        if u:
            pg = d["toys_with_larger_maximum"] / d["toys_total"]
            spg = math.sqrt(pg * (1 - pg) / d["toys_total"])
        return cls._finish(d, c, pl, nu, snu, pg, spg, m)

    @classmethod
    def oracle(cls, d, u):
        c = sorted(d["q0"])[-1]
        k, n = d["toy_crossings"], len(d["toy_crossings"])
        nu = sum(k) / n
        snu = math.sqrt((sum(i * i for i in k) - n * nu * nu) / (n - 1) / n)
        pl = 0.5 * math.erfc(math.sqrt(c / 2))
        f = float(stats.chi2.sf(c, 2) / stats.chi2.sf(d["reference_level"], 2))  # the chi-square tail for two degrees of freedom is exp(-x/2)
        pg, spg = pl + nu * f, snu * f
        if u:
            a, t = d["toys_with_larger_maximum"], d["toys_total"]
            pg, spg = a / t, math.sqrt(a * (t - a) / t ** 3)
        return cls._finish(d, c, pl, nu, snu, pg, spg, set())

    @staticmethod
    def shown(d, m):
        if "all-crossings" in m and d["toy_crossings"] is not None:
            d = {**d, "toy_crossings": [2 * k + (i % 3 == 0) for i, k in enumerate(d["toy_crossings"])]}
        return d

    @staticmethod
    def text(d, r, m, u):
        i = int(np.argmax(d["q0"]))
        lost = d["toy_crossings"] is None
        cross = "crossings of this level, in either direction, are" if "all-crossings" in m else "upcrossings of this level, places where the curve passes it from below to above with rising mass, are"
        conc = ("The excess has a global significance of " if "local-as-global" in m else "Expressed as a one-sided Gaussian significance, the global p-value corresponds to ") + f"{g(r['quoted_global_significance'], 4)} standard deviations"
        return [
            ("Purpose", ["A search for a narrow resonance scans the mass range from 200 to 990 GeV. This note quantifies the largest excess found in the scan, first at its own mass and then with the freedom of the scan taken into account. The scan and the results of the toy experiments are in data.json."]),
            ("Test statistic", ["At each of 80 mass points, 10 GeV apart, the data are fitted with a background and a signal of fixed width at that mass. The test statistic q0 is twice the logarithm of the ratio of the likelihood at the best signal strength to the likelihood without signal, and it is set to zero when the best signal strength is negative. "
                                "The spacing of the points is much smaller than the mass resolution of about 26 GeV, so the maximum of the curve is not missed between two points. The numbers of events are large enough for the asymptotic distribution of the test statistic, which was verified with toy experiments at three masses."]),
            ("Local significance", [f"The largest value of q0 is {g(r['q0_max'])}, at a mass of {d['mass_points_GeV'][i]} GeV. The local significance is the square root of this number, {g(r['local_significance'])}. " +
                                    ("The local p-value is the probability of a Gaussian fluctuation of at least this size, in either direction, " if "two-tails" in m else "Only an excess counts as a signal, so the local p-value is the upper tail of the Gaussian distribution beyond this number, ") + f"{g(r['local_p_value'], 4)}. It is the probability of an excess of at least this size at this mass if there is no signal."]),
            ("Crossings of a reference level", [f"The mass was not known in advance, and a large excess anywhere in the range would have been noticed. The effect is estimated from the number of times the curve of q0 crosses a low reference level c0 = {d['reference_level']} in background-only experiments. " +
                                                f"In 100 background-only toy experiments, each scanned like the data, the {cross} counted. " + ("The counts are kept in the toy production log. " if lost else "") + f"Their mean is {g(r['mean_upcrossings'], 4)}, with a statistical uncertainty of {g(r['mean_upcrossings_uncertainty'], 3)} from the spread of the toys. A low level is used because it is crossed often, so a small number of toys is enough."]),
            ("Global p-value", [
                *([f"The global p-value is taken directly from a second, larger set of {d['toys_total']} background-only toy experiments: {d['toys_with_larger_maximum']} of them have a maximum of q0 above the observed one. The ratio is {g(r['global_p_value'], 4)}, with a binomial uncertainty of {g(r['global_p_value_uncertainty'], 3)}. "
                   "This number needs no asymptotic formula and no extrapolation. The mean number of upcrossings, extrapolated from the reference level to the observed maximum with exp(-(c - c0)/2), is given only as a cross-check; it agrees within the uncertainties."] if u else
                  ["The mean number of crossings of the much higher observed maximum c follows from that of the reference level by the known dependence for one parameter of interest, a factor " + ("exp(-c/2)" if "no-reference-level" in m else "exp(-(c - c0)/2)") + ". The global p-value is bounded by the local p-value plus this extrapolated mean, and for small values the bound is close to the true value. "
                   f"The result is {g(r['global_p_value'], 4)}, with an uncertainty of {g(r['global_p_value_uncertainty'], 3)} from the limited number of toy experiments."])]),
            ("Conclusion", [conc + ". The mass range considered here is the full range of the search, which was fixed in the analysis plan. No second dimension, such as the width, was scanned, and the other final states of the experiment are not part of this statement. The excess will be followed up with new data at the same mass, where no trial factor will be needed."]),
            ("Checks", ["The scan was repeated with points shifted by 5 GeV; the maximum of q0 changed by less than two percent. The toy experiments use the same binning, the same background function and the same fit range as the data. The random seeds of the two sets of toys differ."]),
        ]


class EfficiencyCorrection:
    title = "Efficiency-corrected yield and cross section in five momentum bins"
    MISTAKES = {
        "inverse-scale-factor": ("The simulated efficiency is divided by the data-to-simulation scale factor; the efficiency in data is the simulated one multiplied by it.", ("convention",)),
        "mean-efficiency": ("The total observed yield is divided by the plain average of the bin efficiencies; the bins have very different yields, so each must be corrected with its own efficiency.", ()),
        "common-in-quadrature": ("The common tag-and-probe uncertainty, fully correlated between bins, is added in quadrature over the bins as if independent, so its contribution is too small.", ()),
        "one-flavour": ("The cross section divides by the branching fraction of one lepton flavour although the sample contains both electron and muon pairs.", ("convention",)),
    }
    WITHHELD = ("scale_factor", "the data-to-simulation scale factor of the third bin", "the tag-and-probe note of the lepton group", ["scale factor", "tag-and-probe", "third bin", "bin 3"])

    @staticmethod
    def inputs(rng, u):
        n = np.array([4200, 2900, 1500, 700, 260]) * rng.uniform(0.8, 1.2, 5)
        return {"observed_signal_yield": rng.poisson(n).tolist(), "simulated_efficiency": np.round(np.array([0.34, 0.45, 0.55, 0.62, 0.66]) + rng.uniform(-0.03, 0.03, 5), 4).tolist(),
                "scale_factor": np.round(np.array([0.93, 0.95, 0.96, 0.97, 0.96]) + rng.uniform(-0.012, 0.012, 5), 4).tolist(), "scale_factor_uncertainty": np.round(rng.uniform(0.006, 0.014, 5), 4).tolist(),
                "common_efficiency_relative_uncertainty": round(rng.uniform(0.018, 0.028), 4), "luminosity_pb-1": round(rng.uniform(150, 400), 1), "luminosity_relative_uncertainty": round(rng.uniform(0.008, 0.014), 4),
                "branching_fraction_ee": 0.03363, "branching_fraction_mumu": 0.03366}

    @staticmethod
    def _finish(d, y, st, sf, com, m):
        B = d["branching_fraction_mumu"] + (0 if "one-flavour" in m else d["branching_fraction_ee"])
        x = y / (d["luminosity_pb-1"] * B)
        sy = math.hypot(sf, com)
        return {"corrected_yield": y, "statistical_uncertainty": st, "scale_factor_uncertainty_on_yield": sf, "common_uncertainty_on_yield": com, "average_efficiency": sum(d["observed_signal_yield"]) / y, "cross_section_pb": x,
                "cross_section_statistical_uncertainty_pb": x * st / y, "cross_section_systematic_uncertainty_pb": x * math.hypot(sy / y, d["luminosity_relative_uncertainty"])}

    @classmethod
    def run(cls, d, m, u):
        n, e0, s, ds, r = (np.array(d[k], float) for k in ("observed_signal_yield", "simulated_efficiency", "scale_factor", "scale_factor_uncertainty", "common_efficiency_relative_uncertainty"))
        e = e0 / s if "inverse-scale-factor" in m else e0 * s
        if "mean-efficiency" in m:
            e = np.full(5, e.mean())
        c = n / e
        com = float(r * (np.sqrt(np.sum(c ** 2)) if "common-in-quadrature" in m else c.sum()))
        return cls._finish(d, float(c.sum()), float(np.sqrt(np.sum(n / e ** 2))), float(np.sqrt(np.sum((c * ds / s) ** 2))), com, m)

    @classmethod
    def oracle(cls, d, u):
        n, r = d["observed_signal_yield"], d["common_efficiency_relative_uncertainty"]
        w = [1 / (a * b) for a, b in zip(d["simulated_efficiency"], d["scale_factor"])]  # event weights: sums of w and w squared
        y = math.fsum(k * v for k, v in zip(n, w))
        st = math.sqrt(math.fsum(k * v * v for k, v in zip(n, w)))

        def total(sf, common=0.0):
            return sum(k / (a * b * (1 + common)) for k, a, b in zip(n, d["simulated_efficiency"], sf))
        sf, h = 0.0, 1e-5
        for i, ds in enumerate(d["scale_factor_uncertainty"]):
            up, dn = ([b + s * h * ds * (j == i) for j, b in enumerate(d["scale_factor"])] for s in (1, -1))
            sf += ((total(up) - total(dn)) / (2 * h)) ** 2
        com = abs(total(d["scale_factor"], h * r) - total(d["scale_factor"], -h * r)) / (2 * h)
        return cls._finish(d, y, st, math.sqrt(sf), com, set())

    @staticmethod
    def shown(d, m):
        return d

    @staticmethod
    def text(d, r, m, u):
        s = d["scale_factor"]
        eff = "divided by" if "inverse-scale-factor" in m else "multiplied by"
        if "mean-efficiency" in m:
            cor = "The efficiency of the sample is the average of the efficiencies of the five bins, and the corrected yield is the sum of the observed yields divided by this average. "
        elif u:
            cor = ("The correction is applied event by event: every selected event gets a weight equal to one over the efficiency of its bin, and the corrected yield is the sum of the weights. No average efficiency is needed; the average listed in data.json is the observed yield divided by the corrected yield, "
                   "which is a harmonic mean weighted with the observed yields and lies below the plain average of the bins. ")
        else:
            cor = "Each observed yield is divided by the efficiency of its own bin, and the corrected yield is the sum of the five results. The average efficiency listed in data.json is the observed yield divided by the corrected yield. "
        return [
            ("Purpose", ["This note corrects the number of observed Z boson decays to lepton pairs for the selection efficiency in five bins of transverse momentum and converts the result into a fiducial cross section for Z production. The two lepton channels, electron pairs and muon pairs, are selected with the same thresholds and are added before the correction. The inputs are in data.json."]),
            ("Observed yields", [f"After the subtraction of a very small background, whose uncertainty is negligible, the observed yields per bin are {', '.join(map(str, d['observed_signal_yield']))}, electron and muon pairs together. The yields are independent Poisson variables. Migration between the bins is far below one percent because the bins are wide compared with the momentum resolution."]),
            ("Efficiencies", [f"The efficiency for a decay inside the fiducial region to be selected was computed with simulated events, separately in each bin and averaged over the two channels: {lst(d['simulated_efficiency'])}. The statistical uncertainty of the simulation is negligible.",
                              "The simulation does not describe the trigger and the lepton identification perfectly. The difference was measured with the tag-and-probe method in data and in simulation. The scale factor is the efficiency found in data divided by the efficiency found in simulation: " +
                              (f"{lst([k for k in s if k is not None][:2])} for the first two bins and {lst([k for k in s if k is not None][2:])} for the last two; the value for the third bin is given in the tag-and-probe note of the lepton group. " if None in s else f"{lst(s)}. ") +
                              f"The efficiency used for the data is the simulated efficiency {eff} the scale factor. The statistical uncertainties of the scale factors, {lst(d['scale_factor_uncertainty'])}, are independent between bins, since each bin has its own probes. "
                              f"A further relative uncertainty of {100 * d['common_efficiency_relative_uncertainty']:.2f} % covers the choice of the model in the tag-and-probe fits. It is common to all bins."]),
            ("Corrected yield", [cor + f"The corrected yield is {g(r['corrected_yield'], 6)}. Its statistical uncertainty is " + ("the square root of the sum of the squared weights" if u else "the sum in quadrature of the square root of each observed yield divided by the efficiency") + f", {g(r['statistical_uncertainty'])}."]),
            ("Systematic uncertainty of the yield", [f"The uncertainties of the scale factors change the corrected yields of the bins independently; added in quadrature, they give {g(r['scale_factor_uncertainty_on_yield'])}. " +
                                                     ("The common uncertainty is multiplied with the corrected yield of each bin, and the five contributions are added in quadrature, which gives " if "common-in-quadrature" in m else "The common uncertainty changes the efficiencies of all bins by the same factor, so its contribution is the relative uncertainty times the total corrected yield, ") +
                                                     f"{g(r['common_uncertainty_on_yield'])}. The two contributions are independent of each other and are added in quadrature."]),
            ("Cross section", [f"The integrated luminosity is {d['luminosity_pb-1']} pb^-1 with a relative uncertainty of {100 * d['luminosity_relative_uncertainty']:.2f} %. The branching fractions of the Z boson are {d['branching_fraction_ee']} to an electron pair and {d['branching_fraction_mumu']} to a muon pair; their uncertainties are below 0.2 percent and are neglected. " +
                               ("To obtain the cross section for Z production, the corrected yield is divided by the luminosity and by the branching fraction to a lepton pair, " + f"{d['branching_fraction_mumu']}. " if "one-flavour" in m else "To obtain the cross section for Z production, the corrected yield is divided by the luminosity and by the sum of the two branching fractions, because both channels are in the sample. "),
                               f"The cross section is {g(r['cross_section_pb'])} pb, with a statistical uncertainty of {g(r['cross_section_statistical_uncertainty_pb'])} pb and a systematic uncertainty, luminosity included, of {g(r['cross_section_systematic_uncertainty_pb'])} pb. It refers to the fiducial region of the leptons, and no extrapolation to the full phase space is made."]),
            ("Checks", ["The electron and the muon channel were also analysed separately with their own efficiencies; the two cross sections agree within their uncertainties. The corrected spectrum shows no step at the bin boundaries."]),
        ]


class WeightedSimulation:
    title = "Acceptance and expected sensitivity from a simulation with signed weights"
    MISTAKES = {
        "absolute-weights": ("The acceptance uses the absolute values of the event weights; events with negative weight must be subtracted, and they are not equally frequent among accepted and rejected events.", ("numerical",)),
        "binomial-error": ("The uncertainty of the acceptance is the binomial one for the number of generated events; with negative weights the statistical power is lower and the squared weights must be used.", ("numerical",)),
        "no-filter": ("The expected yield leaves out the efficiency of the generator filter, although the cross section is given before the filter, so the yield is too large.", ("convention",)),
        "simple-significance": ("The median discovery significance is computed as s divided by the square root of b, an approximation for s much smaller than b, which does not hold here and gives too large a value.", ("numerical",)),
    }
    WITHHELD = ("filter_efficiency", "the efficiency of the generator filter", "the production database of the simulation", ["filter"])

    @staticmethod
    def inputs(rng, u):
        N = int(rng.integers(5000, 9000))
        a = rng.uniform(0.2, 0.35)
        npass = rng.binomial(N, a)
        pn, fn = rng.binomial(npass, rng.uniform(0.09, 0.13)), rng.binomial(N - npass, rng.uniform(0.2, 0.26))
        d = {"accepted_positive": int(npass - pn), "accepted_negative": int(pn), "rejected_positive": int(N - npass - fn), "rejected_negative": int(fn),
             "cross_section_before_filter_fb": round(rng.uniform(3, 6), 3), "cross_section_relative_uncertainty": round(rng.uniform(0.005, 0.01), 4), "filter_efficiency": round(rng.uniform(0.3, 0.45), 4), "luminosity_fb-1": round(rng.uniform(35, 70), 1)}
        s = d["cross_section_before_filter_fb"] * d["filter_efficiency"] * d["luminosity_fb-1"] * a
        d["expected_background"] = round(s * rng.uniform(0.25, 0.6), 2)
        return d

    @staticmethod
    def _finish(d, A, sA, m):
        s = d["cross_section_before_filter_fb"] * d["luminosity_fb-1"] * A * (1 if "no-filter" in m else d["filter_efficiency"])
        b = d["expected_background"]
        z = s / math.sqrt(b) if "simple-significance" in m else math.sqrt(2 * ((s + b) * math.log1p(s / b) - s))
        return {"acceptance": A, "acceptance_uncertainty": sA, "expected_signal": s, "expected_signal_uncertainty": s * math.hypot(sA / A, d["cross_section_relative_uncertainty"]), "median_significance": z}

    @classmethod
    def run(cls, d, m, u):
        pp, pn, fp, fn = (d[k] for k in ("accepted_positive", "accepted_negative", "rejected_positive", "rejected_negative"))
        q = 1 if "absolute-weights" in m else -1
        P, F = pp + q * pn, fp + q * fn
        A = P / (P + F)
        sA = math.sqrt(A * (1 - A) / (pp + pn + fp + fn)) if "binomial-error" in m else math.sqrt((1 - A) ** 2 * (pp + pn) + A ** 2 * (fp + fn)) / (pp - pn + fp - fn)
        return cls._finish(d, A, sA, m)

    @classmethod
    def oracle(cls, d, u):
        w = 0.37  # any size: it cancels
        k = {"accepted_positive": (w, 1), "accepted_negative": (-w, 1), "rejected_positive": (w, 0), "rejected_negative": (-w, 0)}

        def acc(n):
            return math.fsum(n[i] * v * a for i, (v, a) in k.items()) / math.fsum(n[i] * v for i, (v, a) in k.items())
        n = {i: float(d[i]) for i in k}
        var = 0.0
        for i in k:  # Poisson fluctuation of the four independent counts, by finite differences
            up, dn = {**n, i: n[i] + 0.5}, {**n, i: n[i] - 0.5}
            var += (acc(up) - acc(dn)) ** 2 * n[i]
        r = cls._finish(d, acc(n), math.sqrt(var), set())
        s, b = r["expected_signal"], d["expected_background"]
        nll = {h: (h * s + b) - (s + b) * math.log(h * s + b) for h in (0, 1)}  # q0 of the data set with s + b events
        return {**r, "median_significance": math.sqrt(2 * (nll[0] - nll[1]))}

    @staticmethod
    def shown(d, m):
        return d

    @staticmethod
    def text(d, r, m, u):
        n = sum(d[k] for k in ("accepted_positive", "accepted_negative", "rejected_positive", "rejected_negative"))
        fe = d["filter_efficiency"]
        if "absolute-weights" in m:
            acc = "The acceptance is the sum of the weights of the accepted events divided by the sum of the weights of all events. Since all weights have the same size, the sums are taken over their absolute values, which reduces the acceptance to a ratio of numbers of events. "
        elif u:
            acc = ("The acceptance is the sum of the weights of the accepted events divided by the sum of all weights, signs included. Seen this way, an accepted event with negative weight removes acceptance, and the ratio is not bounded to lie between zero and one for a small sample; for the size of this sample it does. "
                   "No event is dropped and no weight is set to its absolute value, since either step would change the predicted cross section. ")
        else:
            acc = "The acceptance is the sum of the weights of the accepted events divided by the sum of all weights, with the signs of the weights included in both sums. "
        err = (f"The uncertainty from the size of the simulated sample is the binomial one, the square root of A (1 - A) / N with N = {n} generated events, " if "binomial-error" in m else
               "The uncertainty from the size of the simulated sample uses the squared weights. With A the acceptance, the variance is (1 - A)^2 times the sum of squared weights of the accepted events plus A^2 times that of the rejected ones, divided by the square of the sum of all weights with their signs. Negative weights add to the squared sums but reduce the plain sum, so this uncertainty is larger than for unweighted events; it is ")
        return [
            ("Purpose", ["We compute the acceptance of a signal selection from simulated events and predict the number of signal events and the median discovery significance for a data set that has not been analysed yet. The counts of simulated events and all constants are in data.json."]),
            ("Simulated sample", [f"The signal was generated at next-to-leading order with a program that subtracts double counting between the matrix element and the parton shower. The subtraction gives some events a negative weight. All {n} generated events have the same absolute weight and differ only in sign. The common size of the weight cancels in every ratio below and is not needed.",
                                  f"Of the events that pass the selection, {d['accepted_positive']} have positive and {d['accepted_negative']} have negative weight. Of the events that fail, {d['rejected_positive']} have positive and {d['rejected_negative']} have negative weight. The negative fraction differs between the two groups because the subtraction acts mostly at low transverse momentum, where the selection is less efficient."]),
            ("Acceptance", [acc + f"The result is {g(r['acceptance'])}.", err + f"{g(r['acceptance_uncertainty'], 4)}. Systematic uncertainties of the simulation, from the scales and the parton distributions, are part of the uncertainty of the cross section below."]),
            ("Expected signal yield", [
                f"The cross section times branching fraction is {d['cross_section_before_filter_fb']} fb with a relative uncertainty of {100 * d['cross_section_relative_uncertainty']:.2f} %. It is the value for the full process, before any requirement on the generated particles. The simulated events were produced with a filter that keeps only events with a lepton above 15 GeV in the final state, " +
                ("with an efficiency that is recorded in the production database of the simulation" if fe is None else f"with an efficiency of {fe}") + ". Events that fail the filter cannot pass the selection. The acceptance above is relative to the events that pass the filter.",
                f"The expected yield for the planned data set of {d['luminosity_fb-1']} fb^-1 is the product of " + ("the cross section, the luminosity and the acceptance, " if "no-filter" in m else "the cross section, the filter efficiency, the luminosity and the acceptance, ") +
                f"{g(r['expected_signal'])} events. Its uncertainty, {g(r['expected_signal_uncertainty'], 4)}, combines the relative uncertainties of the acceptance and of the cross section in quadrature."]),
            ("Median significance", [f"The expected background is {d['expected_background']} events, estimated from control regions with an uncertainty that is small compared with its Poisson fluctuation; it is treated as known. The median significance for the discovery of the signal in a single counting experiment is " +
                                     ("the expected signal divided by the square root of the expected background, " if "simple-significance" in m else "the square root of 2 ((s + b) ln(1 + s/b) - s), the value of the likelihood-ratio test for a data set that contains exactly the expected number of events. The simpler s divided by the square root of b would overestimate it, since s is not small compared with b. The result is ") +
                                     f"{g(r['median_significance'])} standard deviations. The uncertainty of the predicted yield is not folded into this number."]),
            ("Checks", ["The fraction of events with negative weight agrees with the value that the authors of the generator give for this process. The acceptance was computed in two halves of the sample, and the halves agree within their uncertainties. The selection was frozen before the sensitivity was computed."]),
        ]


FAMILIES = {"binned-fit": BinnedFit, "unbinned-fit": LifetimeFit, "limit": CountingLimit, "correlated-systematics": CorrelatedSpectrum, "combination": Combination, "unfolding": Unfolding,
            "look-elsewhere": LookElsewhere, "efficiency": EfficiencyCorrection, "monte-carlo": WeightedSimulation}

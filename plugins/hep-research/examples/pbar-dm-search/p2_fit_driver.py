#!/usr/bin/env python3
"""The P2 fit driver of the p-bar/p dark-matter search (cr-flux-fits P2, card §P2 steps 1-4; committed binding of
VALIDATION.md CRFLUX-P2 "Binding (committed rule)").

The binding, enforced in this file:
  1. P2-1: `require_transport_prior` (transport_prior_check.py) is called on the family's transport input, against
     the family's F1C reference block when its record is given, in the constructor, before any likelihood exists.
     A refused prior raises TransportPriorRefused and no driver (so no likelihood) is created. Every likelihood the
     driver builds asserts that the check passed for the same prior object, and a route-M (covariance) likelihood is
     refused unless the prior was compared against the F1C block (f1c_fisher_full given; preverify S6). A driver
     built without it serves only the P2-1 gate and the run cap (stage A's use, see VALIDATION).
  2. P2-5: every provider or emulator call of the template scan goes through scan_limits.scan_transport_points with a
     RunBudget(cap=<the maintainer-approved cap of run-cap.json>, used=<runs used, P2 and R2 together>). The planned
     total is checked with require_derived_budget before any run (BLOCKED above the cap), and scan_transport_points
     preflights again. The driver never calls the provider itself.
  3. P2-4: the mass scan goes through scan_limits.scan_masses (at most 5 restarts per mass, reason restart-cap) and
     the toys through scan_limits.run_toys (stop when more than 2% of the planned toys fail; failed toys counted as
     exceeding the observed statistic, the p-value without them reported beside it).

Likelihood (route M, escalation 76 (b)): Gaussian in the data-level vector y (p-bar/p, p, He bins, as the fit's
records give them),
    chi2(theta, s) = r^T C^-1 r,   r = y - forward(theta, s),   C = C_data + J Sigma_T J^T,
with C_data the data covariance (fit-ready records), Sigma_T the accepted transport covariance (the prior checked in
step 1) and J the derivative of the data-level prediction with respect to the prior's transport coordinates at the
family's point (bins x d_T, in the prior's coordinate order). theta are the source and modulation parameters the
caller's forward model takes, s = <sigma v> / sigmav_ref >= 0 the dark-matter strength at one mass. The forward model
(templates, solar modulation, the mapping to data bins) is the caller's: this file holds the statistics and the
bindings, not the physics of the prediction.

Statistic and limits at one mass: q(s) = chi2_min(s) - chi2_min (profiled over theta, s_hat >= 0); the one-sided 95%
upper limit is the s where q(s) = 2.71 above s_hat (found by bracketing and bisection); the discovery statistic is
q0 = chi2_min(s = 0) - chi2_min. Toys draw y ~ N(forward(theta_hat_0, 0), C) and refit (q0 per toy).
Global significance (rule P2-R8, preverify S2): global_toys draws each toy once, refits it at every mass of the
grid and records max_m q0(m) (failed fits or box-face fits fail the toy); after the 2% stop, Gross-Vitells on the
observed scan (scan_limits.gross_vitells), stated as such.

Exit: a library (no CLI); P2's stage scripts import it. Requires numpy and scipy. No provider run in this file.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import scan_limits as sl  # noqa: E402
import transport_prior_check as tpc  # noqa: E402

DELTA_CHI2_95_ONE_SIDED = 2.705543454095404   # chi2_1 quantile at 0.90 (one-sided 95% limit)
DRIVER_VERSION = "1"


class DriverError(sl.ConfigurationError):
    """Inconsistent driver input (shapes, missing cap, ...): re-raised by the fit and toy loops, never counted as a
    failed fit (preverify S1)."""


def plan_runs(n_points: int, halos: list, masses: list, branch: str, n_basis: int | None = None) -> int:
    """Runs a template scan costs (scan_limits.runs_per_transport_point times the points)."""
    return n_points * sl.runs_per_transport_point(branch, len(halos), len(masses), n_basis)


class P2FitDriver:
    """One family's fit. Construct with the transport prior first: a refused prior raises before anything else."""

    def __init__(self, family: str, transport_prior: dict, runs_used: int, f1c_fisher_full: dict | None = None,
                 run_cap_record: dict | None = None):
        # 1. P2-1, before anything else
        reference = tpc.covariance_from_fisher_full(f1c_fisher_full, family) if f1c_fisher_full is not None else None
        self.prior = tpc.require_transport_prior(transport_prior, family, reference)
        self.family = family
        self._prior_checked = id(self.prior)
        self.prior_check = {"status": "passed", "family": family, "reference_compared": reference is not None,
                            "kind": self.prior.get("kind")}
        # 2. P2-5: the approved cap from run-cap.json
        self.run_cap_record = run_cap_record if run_cap_record is not None else sl.load_run_cap()
        cap = sl.approved_cap(self.run_cap_record)
        if cap is None:
            raise DriverError("no maintainer-approved run cap is recorded (run-cap.json): no provider run is allowed")
        self.budget = sl.RunBudget(cap=cap, used=runs_used)
        self.reports: list[dict] = []

    # ------------------------------------------------------------------------------------- templates (runs)
    def scan_templates(self, provider, points: list, halos: list, masses: list, branch: str) -> dict:
        """Every provider call of the template scan, through scan_limits within the budget. A projected total above
        the cap raises BudgetRefused (report BLOCKED before any request); the scan's own report is returned."""
        n_basis = getattr(provider, "n_basis", None) if branch == "basis" else None
        planned = plan_runs(len(points), halos, masses, branch, n_basis)
        sl.require_derived_budget(self.budget.used + planned, self.run_cap_record)
        rep = sl.scan_transport_points(provider, points, halos, masses, branch, self.budget, preflight=True)
        self.reports.append({"step": "templates", "status": rep["status"], "runs_used": rep.get("runs_used"),
                             "used_after": rep.get("used_after")})
        return rep

    # ------------------------------------------------------------------------------------- likelihood
    def likelihood(self, y, data_covariance, transport_jacobian, forward):
        """The route-M Gaussian likelihood (see the module docstring). Only from a driver whose prior passed."""
        if getattr(self, "_prior_checked", None) != id(self.prior):
            raise DriverError("the transport prior was not checked (P2-1): no likelihood")
        if self.prior.get("kind") == "covariance" and not self.prior_check["reference_compared"]:
            # preverify S6: route M's Sigma_T is the family's F1C-R16 block, compared, never only a valid matrix
            raise DriverError("route M needs the family's F1C reference block: construct the driver with "
                              "f1c_fisher_full so the prior is compared against it (P2-1, preverify S6)")
        return RouteMLikelihood(y, data_covariance, transport_jacobian, self.prior, forward)

    # ------------------------------------------------------------------------------------- mass scan and toys
    def mass_scan(self, lik_for_mass, masses, theta0, bounds=None, s_max: float = 1e4) -> dict:
        """scan_masses over the masses: per mass the best fit, q0 and the 95% upper limit on s, with at most 5
        restarts (scan_limits). lik_for_mass(mass) -> RouteMLikelihood."""
        def fit(mass, attempt):
            lik = lik_for_mass(mass)
            best = lik.fit(theta0, attempt=attempt, bounds=bounds)
            if not best["converged"]:
                return best
            null = lik.fit(theta0, attempt=attempt, bounds=bounds, s_fixed=0.0)
            if not null["converged"]:
                return {"converged": False}
            ul = lik.upper_limit(best, theta0, bounds=bounds, s_max=s_max, attempt=attempt)
            if ul is None:
                return {"converged": False}
            return {"converged": True, "best": best, "null": null,
                    "q0": max(0.0, null["chi2"] - best["chi2"]), "s_upper_95": ul}
        rep = sl.scan_masses(fit, masses)
        self.reports.append({"step": "mass-scan", "status": rep["status"], "restart_cap_hit": rep["restart_cap_hit"]})
        return rep

    def toys(self, lik, theta0, n_toys: int, q0_observed: float, seed: int, bounds=None) -> dict:
        """Background-only toys of q0 through scan_limits.run_toys (the 2% failed-toy stop)."""
        import numpy as np

        null = lik.fit(theta0, bounds=bounds, s_fixed=0.0)
        if not null["converged"]:
            raise sl.FitFailed("the background-only fit to the data did not converge: no toys")
        mu0 = lik.predict(null["theta"], 0.0)
        rng = np.random.default_rng(seed)
        draws = rng.standard_normal((n_toys, mu0.size))

        def stat(i):
            yt = mu0 + lik.chol @ draws[i]
            t = lik.with_data(yt)
            b = t.fit(null["theta"], bounds=bounds)
            n = t.fit(null["theta"], bounds=bounds, s_fixed=0.0)
            if not (b["converged"] and n["converged"]):
                return None
            return max(0.0, n["chi2"] - b["chi2"])
        rep = sl.run_toys(stat, n_toys, q0_observed)
        rep["seed"] = seed
        self.reports.append({"step": "toys", "status": rep["status"], "n_failed": rep["n_failed"]})
        return rep

    def global_toys(self, lik_for_mass, masses, theta0, n_toys: int, observed_scan: dict, seed: int,
                    bounds=None) -> dict:
        """Rule P2-R8: the global (look-elsewhere) significance of t_glob = max_m q0(m) over one template set's mass
        grid. Each background-only toy is drawn once and refitted at every mass (one null fit, then the s >= 0 fit
        per mass, each with the P2-4 restarts); a failed fit at any mass, or a fitted theta on a face of `bounds`
        (the emulator box), fails the toy. Through scan_limits.run_toys (2% stop); after the stop, Gross-Vitells on
        the observed scan, stated as such. observed_scan is mass_scan's report over the same masses."""
        import numpy as np
        from scipy.stats import norm

        masses = list(masses)
        obs_masses = [p["mass"] for p in observed_scan.get("points", [])]
        if obs_masses != masses:
            raise DriverError(f"the observed scan's masses {obs_masses} are not the grid {masses}")
        base = {"masses": masses, "seed": seed, "n_planned": n_toys, "rule": "P2-R8"}
        if observed_scan.get("restart_cap_hit"):
            rep = dict(base, status="blocked", reason="observed-scan-incomplete",
                       message=f"mass points {observed_scan['restart_cap_hit']} hit restart-cap in the observed scan: "
                               "no global significance (rule P2-R8)")
            self.reports.append({"step": "global-toys", "status": "blocked"})
            return rep
        q_obs = [float(p["result"]["q0"]) for p in observed_scan["points"]]
        t_obs = max(q_obs)
        liks = [lik_for_mass(m) for m in masses]
        ref = liks[0]
        null = sl.fit_mass_point(lambda _m, a: ref.fit(theta0, attempt=a, bounds=bounds, s_fixed=0.0), masses[0])
        if null["status"] != "ok":
            raise sl.FitFailed("the background-only fit to the data did not converge: no toys")
        theta_null = null["result"]["theta"]
        mu0 = ref.predict(theta_null, 0.0)
        for m, lik in zip(masses[1:], liks[1:]):
            if not (np.array_equal(lik.y, ref.y) and np.allclose(lik.cov, ref.cov, rtol=1e-12, atol=0.0)
                    and np.allclose(lik.predict(theta_null, 0.0), mu0, rtol=1e-12, atol=0.0)):
                raise DriverError(f"mass {m}: the likelihoods of the grid must share the data, the covariance and the "
                                  "s = 0 prediction (rule P2-R8)")
        lo_hi = None
        if bounds is not None:
            lo_hi = [(b[0], b[1]) for b in bounds]

        def on_face(theta) -> bool:
            if lo_hi is None:
                return False
            for x, (lo, hi) in zip(theta, lo_hi):
                if lo is None or hi is None:
                    tol = 1e-6 * max(abs(x), 1.0)
                else:
                    tol = 1e-6 * (hi - lo)
                if (lo is not None and x - lo <= tol) or (hi is not None and hi - x <= tol):
                    return True
            return False

        rng = np.random.default_rng(seed)
        draws = rng.standard_normal((n_toys, mu0.size))
        toy_max, toy_argmax = [], []

        def stat(i):
            yt = mu0 + ref.chol @ draws[i]
            toy_liks = [lik.with_data(yt) for lik in liks]
            n = sl.fit_mass_point(lambda _m, a: toy_liks[0].fit(theta_null, attempt=a, bounds=bounds, s_fixed=0.0),
                                  masses[0])
            if n["status"] != "ok" or on_face(n["result"]["theta"]):
                return None
            chi2_null, start = n["result"]["chi2"], n["result"]["theta"]
            qs = []
            for m, t in zip(masses, toy_liks):
                b = sl.fit_mass_point(lambda _m, a, t=t: t.fit(start, attempt=a, bounds=bounds), m)
                if b["status"] != "ok" or on_face(b["result"]["theta"]):
                    return None
                qs.append(max(0.0, chi2_null - b["result"]["chi2"]))
            k = int(np.argmax(qs))
            toy_max.append(qs[k])
            toy_argmax.append(masses[k])
            return qs[k]
        rep = sl.run_toys(stat, n_toys, t_obs)
        rep.update(base, t_observed=t_obs, q0_observed=q_obs, best_mass=masses[int(np.argmax(q_obs))],
                   z_local_best=math.sqrt(t_obs), toy_t_glob=toy_max, toy_best_mass=toy_argmax)
        if rep["status"] == "completed":
            p = rep["p_conservative"]
            bound = rep["n_exceeding"] == 0 and rep["n_failed"] == 0
            rep.update(method="toys", p_global=p if not bound else 1.0 / rep["n_run"], p_global_is_bound=bound,
                       z_global=float(norm.isf(p if not bound else 1.0 / rep["n_run"])))
        else:
            gv = sl.gross_vitells(q_obs)
            rep.update(method="gross-vitells", gross_vitells=gv, p_global=gv["p_global"], p_global_is_bound=False,
                       z_global=float(norm.isf(gv["p_global"])) if gv["p_global"] < 1 else 0.0)
        self.reports.append({"step": "global-toys", "status": rep["status"], "method": rep["method"],
                             "n_failed": rep["n_failed"]})
        return rep


class RouteMLikelihood:
    """chi2(theta, s) with C = C_data + J Sigma_T J^T (Sigma_T the checked prior's matrix)."""

    def __init__(self, y, data_covariance, transport_jacobian, prior: dict, forward):
        import numpy as np

        self.y = np.asarray(y, dtype=float)
        n = self.y.size
        cd = np.asarray(data_covariance, dtype=float)
        j = np.asarray(transport_jacobian, dtype=float)
        if prior.get("kind") != "covariance":
            raise DriverError("route M needs a covariance prior; a joint-fit prior has its transport in theta")
        st = np.asarray(prior["matrix"], dtype=float)
        if cd.shape != (n, n):
            raise DriverError(f"data covariance {cd.shape} for {n} bins")
        if j.shape != (n, st.shape[0]):
            raise DriverError(f"transport Jacobian {j.shape}: {n} bins x {st.shape[0]} prior coordinates "
                              f"{prior['coordinates']}")
        if not (np.all(np.isfinite(self.y)) and np.all(np.isfinite(cd)) and np.all(np.isfinite(j))):
            raise DriverError("non-finite data, covariance or Jacobian")
        self.data_covariance, self.jacobian, self.prior, self.forward = cd, j, prior, forward
        self.cov = cd + j @ st @ j.T
        self.chol = np.linalg.cholesky(self.cov)

    def with_data(self, y):
        likelihood_copy = object.__new__(RouteMLikelihood)
        likelihood_copy.__dict__.update(self.__dict__)
        import numpy as np
        likelihood_copy.y = np.asarray(y, dtype=float)
        return likelihood_copy

    def predict(self, theta, s):
        import numpy as np
        mu = np.asarray(self.forward(theta, s), dtype=float)
        if mu.shape != self.y.shape:
            raise DriverError(f"forward returned {mu.shape}, the data have {self.y.shape}")
        return mu

    def chi2(self, theta, s) -> float:
        w = self.whitened(theta, s)
        return float(w @ w)

    def whitened(self, theta, s):
        from scipy.linalg import solve_triangular
        return solve_triangular(self.chol, self.y - self.predict(theta, s), lower=True)

    def fit(self, theta0, attempt: int = 0, bounds=None, s_fixed: float | None = None, s0: float = 0.1) -> dict:
        """Minimise chi2 over theta (and s >= 0 unless fixed) by scipy least_squares (trust-region reflective) on the
        whitened residuals. attempt > 0 restarts from a deterministic perturbation of the start (scan_limits counts
        the attempts)."""
        import numpy as np
        from scipy.optimize import least_squares

        t0 = np.asarray(theta0, dtype=float)
        rng = np.random.default_rng(20261202 + attempt)
        if attempt:
            t0 = t0 + 0.1 * attempt * rng.standard_normal(t0.size) * np.maximum(np.abs(t0), 1e-3)
        lo = np.full(t0.size, -np.inf) if bounds is None else np.array([-np.inf if b[0] is None else b[0] for b in bounds])
        hi = np.full(t0.size, np.inf) if bounds is None else np.array([np.inf if b[1] is None else b[1] for b in bounds])
        t0 = np.clip(t0, lo, hi)
        if s_fixed is None:
            x0, lo, hi = np.append(t0, s0 * (1 + attempt)), np.append(lo, 0.0), np.append(hi, np.inf)
            fun = lambda x: self.whitened(x[:-1], x[-1])  # noqa: E731
        else:
            x0 = t0
            fun = lambda x: self.whitened(x, s_fixed)  # noqa: E731
        try:
            res = least_squares(fun, x0, bounds=(lo, hi), method="trf", x_scale="jac", xtol=1e-12, ftol=1e-12,
                                gtol=1e-12, max_nfev=2000 * x0.size)
        except sl.ConfigurationError:
            raise
        except (ArithmeticError, ValueError, np.linalg.LinAlgError) as exc:
            return {"converged": False, "error": f"{type(exc).__name__}: {exc}"}
        chi2 = float(2.0 * res.cost)
        ok = res.status > 0 and math.isfinite(chi2)
        theta = res.x[:-1] if s_fixed is None else res.x
        s = float(res.x[-1]) if s_fixed is None else float(s_fixed)
        return {"converged": bool(ok), "chi2": chi2, "theta": theta.tolist(), "s": s, "ndof": self.y.size,
                "message": str(res.message)}

    def upper_limit(self, best: dict, theta0, bounds=None, s_max: float = 1e4, attempt: int = 0,
                    tol: float = 1e-4) -> float | None:
        """The s > s_hat with chi2_min(s) - chi2_min = 2.71 (bracket by doubling, then bisection); None if a
        profile fit fails or no crossing below s_max."""
        def q(s):
            f = self.fit(best["theta"], attempt=attempt, bounds=bounds, s_fixed=s)
            return None if not f["converged"] else f["chi2"] - best["chi2"] - DELTA_CHI2_95_ONE_SIDED
        lo = best["s"]
        hi = max(2 * lo, 1e-3)
        qh = q(hi)
        while qh is not None and qh < 0:
            lo, hi = hi, 2 * hi
            if hi > s_max:
                return None
            qh = q(hi)
        if qh is None:
            return None
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            qm = q(mid)
            if qm is None:
                return None
            lo, hi = (mid, hi) if qm < 0 else (lo, mid)
            if hi - lo <= tol * max(hi, 1e-12):
                break
        return 0.5 * (lo + hi)

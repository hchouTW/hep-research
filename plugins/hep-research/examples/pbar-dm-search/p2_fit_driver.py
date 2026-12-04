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
    chi2(theta, s) = r^T C^-1 r,   r = y - forward(theta, s),   C = C_data + J Sigma_T J^T [+ C_extra],
with C_extra an optional fixed member (rule P2-R9: C_xs, the p-bar production cross-section covariance on the p-bar/p
block, p2_likelihood.cross_section_member), C_data the data covariance (fit-ready records), Sigma_T the accepted transport covariance (the prior checked in
step 1) and J the derivative of the data-level prediction with respect to the prior's transport coordinates at the
family's point (bins x d_T, in the prior's coordinate order). theta are the source and modulation parameters the
caller's forward model takes, s = <sigma v> / sigmav_ref >= 0 the dark-matter strength at one mass. The forward model
(templates, solar modulation, the mapping to data bins) is the caller's: this file holds the statistics and the
bindings, not the physics of the prediction.

Statistic and limits at one mass: q(s) = chi2_min(s) - chi2_min (profiled over theta, s_hat >= 0); the one-sided 95%
upper limit is the s where q(s) = 2.71 above s_hat (found by bracketing and bisection); the discovery statistic is
q0 = chi2_min(s = 0) - chi2_min. The family statistic of rule P2-R9 (P25 axis, review S2) is
RouteMLikelihood.minus_two_log_likelihood = chi2 + ln det C. Toys draw y ~ N(forward(theta_hat_0, 0), C) and refit (q0 per toy).
Global significance (rule P2-R8, preverify S2; face clause amended by rule P2-R9, review S1): global_toys draws each
toy once, refits it at every mass of the grid and records max_m q0(m). A failed fit fails the toy; a toy fit on a
face of the box is kept with its bounded statistic and counted (n_face). A data fit on a face (the null or the best
fit at any mass) means no significance for that template set (status not-computed). After the 2% stop of failed
toys, Gross-Vitells on the observed scan (scan_limits.gross_vitells), stated as such.

Gaussian constraints (DRIVER_VERSION 3; rule P2-R9 as made concrete on 2026-12-04): likelihood(...,
constraints=[{"index", "centre", "sigma", "name"}]) adds one pseudo-row (theta[index] - centre) / sigma per entry to the
whitened residual (the rigidity scale nu, centre a = 0 for the data). In toys and global toys each auxiliary centre is
drawn as a_t ~ N(theta_hat_0[index], sigma) (the auxiliary pdf at the generating point) from a second generator
seeded with (seed, 1); the y draws are P2-R8's, unchanged.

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
DRIVER_VERSION = "3"   # 2: rule P2-R9 (face fits kept, C_extra, ln det C); 3: Gaussian constraints on theta
#                         (the rigidity scale, P2-R9 as made concrete 2026-12-04) with their auxiliaries drawn in toys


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
    def likelihood(self, y, data_covariance, transport_jacobian, forward, extra_covariance=None, constraints=None):
        """The route-M Gaussian likelihood (see the module docstring). Only from a driver whose prior passed.
        extra_covariance: a fixed member added to C (rule P2-R9: C_xs embedded in the joint vector); constraints:
        Gaussian pseudo-rows on theta (the rigidity scale)."""
        if getattr(self, "_prior_checked", None) != id(self.prior):
            raise DriverError("the transport prior was not checked (P2-1): no likelihood")
        if self.prior.get("kind") == "covariance" and not self.prior_check["reference_compared"]:
            # preverify S6: route M's Sigma_T is the family's F1C-R16 block, compared, never only a valid matrix
            raise DriverError("route M needs the family's F1C reference block: construct the driver with "
                              "f1c_fisher_full so the prior is compared against it (P2-1, preverify S6)")
        return RouteMLikelihood(y, data_covariance, transport_jacobian, self.prior, forward, extra_covariance,
                                constraints)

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
        aux = lik.toy_constraint_centres(null["theta"], n_toys, seed)

        def stat(i):
            yt = mu0 + lik.chol @ draws[i]
            t = lik.with_data(yt) if aux[i] is None else lik.with_data(yt, aux[i])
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
        """Rule P2-R8 as amended by P2-R9 (review S1): the global (look-elsewhere) significance of t_glob = max_m q0(m)
        over one template set's mass grid. Each background-only toy is drawn once and refitted at every mass (one null
        fit, then the s >= 0 fit per mass, each with the P2-4 restarts). A failed fit at any mass fails the toy. A
        fitted theta on a face of `bounds` (the emulator box) does NOT fail it: the bounded statistic is kept, the
        same bounded-fit statistic as the data's, and the toy is counted in n_face (face_fraction reported). If a
        DATA fit (the background-only fit or the best fit of the observed scan at any mass) lies on a face, the
        significance of the set is not computed (status not-computed, reason data-fit-on-face; a re-centred design
        is a new request, P2-R6). Through scan_limits.run_toys (2% stop of failed toys); after the stop,
        Gross-Vitells on the observed scan, stated as such. observed_scan is mass_scan's report over the same
        masses. global_toy_block + merge_global_toys split this loop into batch chunks with the same toys and the
        same report (VALIDATION, lane dm, escalation 97)."""
        ctx = self._global_prepare(lik_for_mass, masses, theta0, n_toys, observed_scan, seed, bounds)
        if "report" in ctx:
            return ctx["report"]
        draws, aux = self._global_draws(ctx, n_toys, seed)
        toy_max, toy_argmax, toy_face = [], [], []

        def stat(i):
            r = self._global_toy_stat(ctx, draws[i], aux[i], bounds)
            if r is None:
                return None
            toy_max.append(r[0])
            toy_argmax.append(r[1])
            toy_face.append(r[2])
            return r[0]
        rep = sl.run_toys(stat, n_toys, ctx["t_obs"])
        return self._global_report(rep, ctx["base"], ctx["masses"], ctx["q_obs"], toy_max, toy_argmax, toy_face)

    def _global_prepare(self, lik_for_mass, masses, theta0, n_toys, observed_scan, seed, bounds) -> dict:
        """The preconditions of P2-R8/P2-R9 on the data: {'report': ...} when blocked or not computed, else the
        context of the toys (likelihoods, the background-only data fit, mu0)."""
        import numpy as np

        masses = list(masses)
        obs_masses = [p["mass"] for p in observed_scan.get("points", [])]
        if obs_masses != masses:
            raise DriverError(f"the observed scan's masses {obs_masses} are not the grid {masses}")
        base = {"masses": masses, "seed": seed, "n_planned": n_toys, "rule": "P2-R8 (face clause: P2-R9)"}
        if observed_scan.get("restart_cap_hit"):
            rep = dict(base, status="blocked", reason="observed-scan-incomplete",
                       message=f"mass points {observed_scan['restart_cap_hit']} hit restart-cap in the observed scan: "
                               "no global significance (rule P2-R8)")
            self.reports.append({"step": "global-toys", "status": "blocked"})
            return {"report": rep}
        on_face = _face_test(bounds)
        q_obs = [float(p["result"]["q0"]) for p in observed_scan["points"]]
        t_obs = max(q_obs)
        liks = [lik_for_mass(m) for m in masses]
        ref = liks[0]
        null = sl.fit_mass_point(lambda _m, a: ref.fit(theta0, attempt=a, bounds=bounds, s_fixed=0.0), masses[0])
        if null["status"] != "ok":
            raise sl.FitFailed("the background-only fit to the data did not converge: no toys")
        theta_null = null["result"]["theta"]
        data_face = [m for m, p in zip(masses, observed_scan["points"])
                     if on_face(p["result"]["best"]["theta"]) or on_face(p["result"]["null"]["theta"])]
        if on_face(theta_null) or data_face:
            rep = dict(base, status="not-computed", reason="data-fit-on-face", data_face_masses=data_face,
                       null_on_face=on_face(theta_null),
                       message="a fit to the data lies on a face of the box: no significance or limits for this "
                               "template set; a re-centred design is a new request (rules P2-R9, P2-R6)")
            self.reports.append({"step": "global-toys", "status": "not-computed"})
            return {"report": rep}
        mu0 = ref.predict(theta_null, 0.0)
        for m, lik in zip(masses[1:], liks[1:]):
            if not (np.array_equal(lik.y, ref.y) and np.allclose(lik.cov, ref.cov, rtol=1e-12, atol=0.0)
                    and lik.constraints == ref.constraints
                    and np.allclose(lik.predict(theta_null, 0.0), mu0, rtol=1e-12, atol=0.0)):
                raise DriverError(f"mass {m}: the likelihoods of the grid must share the data, the covariance and the "
                                  "s = 0 prediction (rule P2-R8)")
        return {"base": base, "masses": masses, "liks": liks, "ref": ref, "theta_null": theta_null, "mu0": mu0,
                "on_face": on_face, "q_obs": q_obs, "t_obs": t_obs}

    @staticmethod
    def _global_draws(ctx, n_toys: int, seed: int):
        """Row t of the single P2-R8 draw is toy t (and its auxiliary centres): independent of any chunking."""
        import numpy as np
        rng = np.random.default_rng(seed)
        draws = rng.standard_normal((n_toys, ctx["mu0"].size))
        aux = ctx["ref"].toy_constraint_centres(ctx["theta_null"], n_toys, seed)
        return draws, aux

    @staticmethod
    def _global_toy_stat(ctx, draw, aux_i, bounds):
        """(t_glob, best mass, on a face) of one toy, or None when a fit failed."""
        import numpy as np
        ref, masses, on_face, theta_null = ctx["ref"], ctx["masses"], ctx["on_face"], ctx["theta_null"]
        yt = ctx["mu0"] + ref.chol @ draw
        toy_liks = [lik.with_data(yt) if aux_i is None else lik.with_data(yt, aux_i) for lik in ctx["liks"]]
        n = sl.fit_mass_point(lambda _m, a: toy_liks[0].fit(theta_null, attempt=a, bounds=bounds, s_fixed=0.0),
                              masses[0])
        if n["status"] != "ok":
            return None
        face = on_face(n["result"]["theta"])
        chi2_null, start = n["result"]["chi2"], n["result"]["theta"]
        qs = []
        for m, t in zip(masses, toy_liks):
            b = sl.fit_mass_point(lambda _m, a, t=t: t.fit(start, attempt=a, bounds=bounds), m)
            if b["status"] != "ok":
                return None
            face = face or on_face(b["result"]["theta"])
            qs.append(max(0.0, chi2_null - b["result"]["chi2"]))
        k = int(np.argmax(qs))
        return qs[k], masses[k], bool(face)

    def _global_report(self, rep, base, masses, q_obs, toy_max, toy_argmax, toy_face) -> dict:
        from scipy.stats import norm
        import numpy as np
        t_obs = max(q_obs)
        rep.update(base, t_observed=t_obs, q0_observed=q_obs, best_mass=masses[int(np.argmax(q_obs))],
                   z_local_best=math.sqrt(t_obs), toy_t_glob=toy_max, toy_best_mass=toy_argmax, toy_on_face=toy_face,
                   n_face=sum(toy_face), face_fraction=(sum(toy_face) / rep["n_run"]) if rep["n_run"] else None,
                   face_rule="a toy fit on a face of the box is kept with its bounded statistic (rule P2-R9)")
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
                             "n_failed": rep["n_failed"], "n_face": rep["n_face"]})
        return rep

    def global_toy_block(self, lik_for_mass, masses, theta0, n_toys: int, observed_scan: dict, seed: int,
                         start: int, stop: int, bounds=None) -> dict:
        """Toys [start, stop) of global_toys(n_toys, seed) as one batch chunk (VALIDATION, lane dm, escalation 97):
        the same preconditions on the data, the same rows of the one draw; every toy of the block is run and its
        failure recorded (the 2% stop is applied by merge_global_toys in toy order). A configuration error raises."""
        import hashlib
        import numpy as np
        if not (isinstance(start, int) and isinstance(stop, int) and 0 <= start < stop <= n_toys):
            raise DriverError(f"toy block [{start}, {stop}) is not inside [0, {n_toys})")
        ctx = self._global_prepare(lik_for_mass, masses, theta0, n_toys, observed_scan, seed, bounds)
        if "report" in ctx:
            return dict(ctx["report"], kind="global-toy-block", start=start, stop=stop)
        draws, aux = self._global_draws(ctx, n_toys, seed)
        toys = []
        for i in range(start, stop):
            try:
                r = self._global_toy_stat(ctx, draws[i], aux[i], bounds)
            except sl.ConfigurationError:
                raise
            except (sl.FitFailed, ArithmeticError, ValueError):
                r = None
            if r is None or not math.isfinite(r[0]):
                toys.append({"i": i, "t_glob": None, "best_mass": None, "face": None})
            else:
                toys.append({"i": i, "t_glob": float(r[0]), "best_mass": r[1], "face": r[2]})
        digest = lambda a: hashlib.sha256(np.ascontiguousarray(np.asarray(a, dtype=float)).tobytes()).hexdigest()
        return dict(ctx["base"], kind="global-toy-block", status="done", start=start, stop=stop,
                    theta_null=[float(x) for x in ctx["theta_null"]], mu0_sha256=digest(ctx["mu0"]),
                    covariance_sha256=digest(ctx["ref"].cov), q0_observed=ctx["q_obs"], toys=toys)

    def merge_global_toys(self, blocks: list, observed_scan: dict) -> dict:
        """The global_toys report from the blocks of one toy set: every toy 0..N-1 exactly once, the same seed, N,
        masses, observed q0, data fit, mu0 and covariance in every block; the per-toy statistics pass through
        scan_limits.run_toys in toy order (2% stop on the planned N)."""
        if not blocks:
            raise DriverError("no toy blocks")
        keys = ("masses", "seed", "n_planned", "theta_null", "mu0_sha256", "covariance_sha256", "q0_observed")
        b0 = blocks[0]
        for b in blocks:
            if b.get("kind") != "global-toy-block" or b.get("status") != "done":
                raise DriverError(f"block [{b.get('start')}, {b.get('stop')}) has status {b.get('status')!r}")
            for k in keys:
                if b[k] != b0[k]:
                    raise DriverError(f"blocks differ in {k}")
        masses, n_toys = list(b0["masses"]), int(b0["n_planned"])
        q_obs = [float(p["result"]["q0"]) for p in observed_scan["points"]]
        if [p["mass"] for p in observed_scan["points"]] != masses or q_obs != b0["q0_observed"]:
            raise DriverError("the observed scan is not the one the blocks were run against")
        by_index = {}
        for b in blocks:
            for t in b["toys"]:
                if t["i"] in by_index:
                    raise DriverError(f"toy {t['i']} appears twice")
                if not b["start"] <= t["i"] < b["stop"]:
                    raise DriverError(f"toy {t['i']} outside its block")
                by_index[t["i"]] = t
        missing = [i for i in range(n_toys) if i not in by_index]
        if missing or len(by_index) != n_toys:
            raise DriverError(f"{len(missing)} toys missing (first {missing[:5]}): no merge")
        toy_max, toy_argmax, toy_face = [], [], []

        def stat(i):
            t = by_index[i]
            if t["t_glob"] is None:
                return None
            toy_max.append(t["t_glob"])
            toy_argmax.append(t["best_mass"])
            toy_face.append(bool(t["face"]))
            return t["t_glob"]
        rep = sl.run_toys(stat, n_toys, max(q_obs))
        base = {"masses": masses, "seed": b0["seed"], "n_planned": n_toys, "rule": "P2-R8 (face clause: P2-R9)"}
        rep = self._global_report(rep, base, masses, q_obs, toy_max, toy_argmax, toy_face)
        rep.update(merged_from_blocks=len(blocks), theta_null=b0["theta_null"], mu0_sha256=b0["mu0_sha256"],
                   covariance_sha256=b0["covariance_sha256"])
        return rep


def _face_test(bounds):
    lo_hi = None if bounds is None else [(b[0], b[1]) for b in bounds]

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
    return on_face


class RouteMLikelihood:
    """chi2(theta, s) with C = C_data + J Sigma_T J^T [+ C_extra] (Sigma_T the checked prior's matrix), plus one
    Gaussian pseudo-row per constraint."""

    def __init__(self, y, data_covariance, transport_jacobian, prior: dict, forward, extra_covariance=None,
                 constraints=None):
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
        self.extra_covariance = None
        if extra_covariance is not None:
            ce = np.asarray(extra_covariance, dtype=float)
            if ce.shape != (n, n) or not np.all(np.isfinite(ce)) or not np.allclose(ce, ce.T, rtol=1e-12, atol=0.0):
                raise DriverError(f"extra covariance {ce.shape}: a finite symmetric {n} x {n} matrix is needed")
            self.extra_covariance = ce
            self.cov = self.cov + ce
        try:
            self.chol = np.linalg.cholesky(self.cov)
        except np.linalg.LinAlgError:
            raise DriverError("the covariance C is not positive definite") from None
        self.log_det = float(2.0 * np.sum(np.log(np.diag(self.chol))))
        self.constraints = []
        for k, c in enumerate(constraints or []):
            idx, centre, sigma = c.get("index"), c.get("centre"), c.get("sigma")
            if (not isinstance(idx, int) or isinstance(idx, bool) or idx < 0 or not isinstance(centre, (int, float))
                    or not isinstance(sigma, (int, float)) or not (math.isfinite(centre) and math.isfinite(sigma))
                    or sigma <= 0):
                raise DriverError(f"constraint {k}: an integer index >= 0, a finite centre and a sigma > 0 are needed")
            self.constraints.append({"index": idx, "centre": float(centre), "sigma": float(sigma),
                                     "name": str(c.get("name", f"constraint{k}"))})

    def with_data(self, y, constraint_centres=None):
        """A copy with data y and, if given, new constraint centres (one per constraint, the toys' auxiliaries)."""
        likelihood_copy = object.__new__(RouteMLikelihood)
        likelihood_copy.__dict__.update(self.__dict__)
        import numpy as np
        likelihood_copy.y = np.asarray(y, dtype=float)
        if constraint_centres is not None:
            cc = [float(x) for x in np.atleast_1d(constraint_centres)]
            if len(cc) != len(self.constraints):
                raise DriverError(f"{len(cc)} constraint centres for {len(self.constraints)} constraints")
            likelihood_copy.constraints = [dict(c, centre=x) for c, x in zip(self.constraints, cc)]
        return likelihood_copy

    def toy_constraint_centres(self, theta_true, n_toys: int, seed: int):
        """(n_toys, n_constraints) auxiliary centres a_t ~ N(theta_true[index], sigma), generator seeded (seed, 1);
        a list of None when there is no constraint."""
        import numpy as np
        if not self.constraints:
            return [None] * n_toys
        rng = np.random.default_rng([int(seed), 1])
        mean = np.array([float(theta_true[c["index"]]) for c in self.constraints])
        sig = np.array([c["sigma"] for c in self.constraints])
        return mean + sig * rng.standard_normal((n_toys, len(self.constraints)))

    def predict(self, theta, s):
        import numpy as np
        mu = np.asarray(self.forward(theta, s), dtype=float)
        if mu.shape != self.y.shape:
            raise DriverError(f"forward returned {mu.shape}, the data have {self.y.shape}")
        return mu

    def chi2(self, theta, s) -> float:
        w = self.whitened(theta, s)
        return float(w @ w)

    def minus_two_log_likelihood(self, theta, s) -> float:
        """-2 ln L up to a family-independent constant: chi2 + ln det C (rule P2-R9 family comparison)."""
        return self.chi2(theta, s) + self.log_det

    def whitened(self, theta, s):
        import numpy as np
        from scipy.linalg import solve_triangular
        r = solve_triangular(self.chol, self.y - self.predict(theta, s), lower=True)
        if not self.constraints:
            return r
        return np.concatenate([r, [(float(theta[c["index"]]) - c["centre"]) / c["sigma"] for c in self.constraints]])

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
                "rows": self.y.size + len(self.constraints), "nfev": int(res.nfev), "message": str(res.message)}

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

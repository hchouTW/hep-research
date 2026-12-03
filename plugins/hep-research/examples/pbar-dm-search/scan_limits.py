#!/usr/bin/env python3
"""Loop limits and the run cap of the p-bar/p dark-matter search (cr-flux-fits P2, card §P2 step 4; P2-4 and P2-5).

Loop limits (card step 4, P2-4):
  - at most MAX_RESTARTS_PER_MASS = 5 restarts per mass point (6 attempts): fit_mass_point stops there and reports the
    mass point as failed with reason restart-cap;
  - stop when more than MAX_FAILED_TOY_FRACTION = 2% of the toys fail: run_toys stops as soon as the failed count
    exceeds 2% of the planned toys (reason toy-failure-limit) and reports it;
  - a toy whose fit fails counts as exceeding the observed statistic (conservative), and the result is also reported
    with the failed toys excluded (both p-values are in every toy report).

Run cap (card step 4, plan D7, P2-5): the unit is one provider run, P2 and R2 together.
  - The provisional ceiling is PROVISIONAL_RUN_CAP = 5000. check_derived_budget refuses a derived budget above it
    unless a maintainer-approved cap is recorded that covers it, and refuses any budget above the approved cap. The
    approved cap is read from run-cap.json beside this file, which cites the maintainer's answer to escalation 76
    (decisions.md: cap 5000, option B).
  - RunBudget charges runs before each provider call and refuses a call whose runs would take the total past the cap
    (RunCapReached); scan_transport_points then stops and returns a report (status stopped, reason run-cap) with what
    was done and what was not. With preflight (default) a scan whose planned runs would already take the projected
    total past the cap is reported blocked before any run.
  - Both branches of card step 4 are handled. Basis branch: at each transport point one background run plus, per halo
    profile, the provider's energy basis (n_basis runs); every mass is a linear combination of the basis (no run).
    Fallback branch (no basis from P1): per transport point one background run and, per halo profile, one DM-off run
    plus one DM-on run per mass.

The provider is any object with the methods the branch uses (a mock in the tests; the usine provider or emulator-pbar
behind an adapter in P2's driver): background(point) and, in the basis branch, n_basis and basis(point, halo) and
combine(basis, mass) (no run); in the fallback branch, dm_off(point, halo) and dm_on(point, halo, mass). Each method
that runs returns its value; the runs it costs are fixed by the branch above and charged before the call.
No provider run in this module itself. Standard library only.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

MAX_RESTARTS_PER_MASS = 5
MAX_FAILED_TOY_FRACTION = 0.02
PROVISIONAL_RUN_CAP = 5000
BRANCHES = ("basis", "fallback")
RUN_CAP_FILE = Path(__file__).resolve().parent / "run-cap.json"


class FitFailed(RuntimeError):
    """A fit that did not converge (a mock or a real fit raises it, or returns {'converged': False})."""


class RunCapReached(RuntimeError):
    """A provider call whose runs would take the total past the approved cap."""

    def __init__(self, cap, used, wanted, what):
        self.cap, self.used, self.wanted, self.what = cap, used, wanted, what
        super().__init__(f"run cap {cap} reached: {used} used, {what} needs {wanted} more")


class ConfigurationError(ValueError):
    """Inconsistent input or configuration (wrong shapes, a missing or refused cap): a programming or setup error, never
    a failed fit. The fit and toy loops re-raise it instead of counting it as a restart or a failed toy (preverify S1).
    A ValueError subclass, so callers that already catch ValueError at the top level are unchanged."""


class BudgetRefused(ConfigurationError):
    """A derived budget that the recorded cap does not allow."""


# --------------------------------------------------------------------------------------------- run cap
def load_run_cap(path: Path | str = RUN_CAP_FILE) -> dict:
    """The run-cap record (pbar-dm-run-cap/1); a malformed record is a ValueError."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("format") != "pbar-dm-run-cap/1":
        raise ValueError("not a pbar-dm-run-cap/1 record")
    if doc.get("provisional_cap") != PROVISIONAL_RUN_CAP:
        raise ValueError(f"the provisional cap is {PROVISIONAL_RUN_CAP} (plan D7), not {doc.get('provisional_cap')}")
    return doc


def approved_cap(record: dict) -> int | None:
    """The maintainer-approved cap, or None when none is recorded. Only a cap whose approved_by is 'maintainer' and
    whose source cites an escalation answer counts: an orchestrator or worker value is not an approval."""
    cap = record.get("approved_cap")
    if not isinstance(cap, dict):
        return None
    runs = cap.get("runs")
    if (cap.get("approved_by") != "maintainer" or not isinstance(cap.get("source"), str)
            or "escalation" not in cap["source"] or isinstance(runs, bool) or not isinstance(runs, int) or runs <= 0):
        return None
    return runs


def check_derived_budget(derived_total: int, record: dict) -> dict:
    """{'status': 'accepted'|'refused', 'derived', 'provisional_cap', 'approved_cap', 'reason'} for a derived P2+R2
    budget (expected or worst-case total, runs). Above 5000 it needs a maintainer-approved cap that covers it; any
    budget above the approved cap is refused (reported BLOCKED before a request, decisions.md escalation 76)."""
    if isinstance(derived_total, bool) or not isinstance(derived_total, int) or derived_total < 0:
        raise ValueError("the derived budget is a non-negative number of runs")
    cap = approved_cap(record)
    out = {"derived": derived_total, "provisional_cap": PROVISIONAL_RUN_CAP, "approved_cap": cap,
           "approval_source": (record.get("approved_cap") or {}).get("source") if cap is not None else None}
    if derived_total > PROVISIONAL_RUN_CAP and cap is None:
        return dict(out, status="refused", reason=f"derived budget {derived_total} is above the provisional "
                    f"{PROVISIONAL_RUN_CAP} and no maintainer-approved cap is recorded: escalate (kind budget)")
    if cap is not None and derived_total > cap:
        return dict(out, status="refused", reason=f"derived budget {derived_total} is above the maintainer-approved "
                    f"cap {cap}: report BLOCKED and escalate (kind budget)")
    return dict(out, status="accepted", reason=None)


def require_derived_budget(derived_total: int, record: dict) -> dict:
    rep = check_derived_budget(derived_total, record)
    if rep["status"] != "accepted":
        raise BudgetRefused(rep["reason"])
    return rep


class RunBudget:
    """Runs charged against a cap; used starts at the runs already spent (P2 and R2 together)."""

    def __init__(self, cap: int, used: int = 0):
        if not isinstance(cap, int) or cap <= 0 or not isinstance(used, int) or used < 0:
            raise ValueError("cap is a positive and used a non-negative number of runs")
        self.cap, self.used, self.charges = cap, used, []

    def reserve(self, runs: int, what: str) -> None:
        if self.used + runs > self.cap:
            raise RunCapReached(self.cap, self.used, runs, what)
        self.used += runs
        self.charges.append((what, runs))

    @property
    def remaining(self) -> int:
        return self.cap - self.used


def runs_per_transport_point(branch: str, n_halos: int, n_masses: int, n_basis: int | None = None) -> int:
    """Runs one transport point costs in a branch (see the module docstring)."""
    if branch == "basis":
        if not n_basis:
            raise ValueError("the basis branch needs the provider's n_basis")
        return 1 + n_halos * n_basis
    if branch == "fallback":
        return 1 + n_halos * (1 + n_masses)
    raise ValueError(f"branch must be one of {BRANCHES}")


def scan_transport_points(provider, points: list, halos: list, masses: list, branch: str, budget: RunBudget,
                          preflight: bool = True) -> dict:
    """Background and DM templates at every transport point, every halo and every mass, within the budget.
    Returns a report: status completed, stopped (reason run-cap: the next call would pass the cap) or blocked
    (preflight: the planned runs would take the projected total past the cap; no run made)."""
    n_basis = getattr(provider, "n_basis", None) if branch == "basis" else None
    per_point = runs_per_transport_point(branch, len(halos), len(masses), n_basis)
    planned = per_point * len(points)
    start_used = budget.used
    report = {"branch": branch, "cap": budget.cap, "used_before": start_used, "planned_runs": planned,
              "projected_total": start_used + planned, "runs_per_transport_point": per_point,
              "completed": [], "templates": {}}
    if preflight and start_used + planned > budget.cap:
        return dict(report, status="blocked", reason=f"planned {planned} runs take the projected total to "
                    f"{start_used + planned}, past the cap {budget.cap}: report BLOCKED before any request",
                    runs_used=0, used_after=budget.used, not_done=[f"point {k}" for k in range(len(points))])
    try:
        for k, point in enumerate(points):
            budget.reserve(1, f"point {k} background")
            provider.background(point)
            report["completed"].append(f"point {k} background")
            for halo in halos:
                if branch == "basis":
                    budget.reserve(n_basis, f"point {k} {halo} basis")
                    basis = provider.basis(point, halo)
                    for m in masses:
                        report["templates"][f"{k}|{halo}|{m}"] = provider.combine(basis, m)
                    report["completed"].append(f"point {k} {halo} basis")
                else:
                    budget.reserve(1, f"point {k} {halo} dm-off")
                    off = provider.dm_off(point, halo)
                    report["completed"].append(f"point {k} {halo} dm-off")
                    for m in masses:
                        budget.reserve(1, f"point {k} {halo} dm-on {m}")
                        report["templates"][f"{k}|{halo}|{m}"] = (provider.dm_on(point, halo, m), off)
                        report["completed"].append(f"point {k} {halo} dm-on {m}")
    except RunCapReached as stop:
        done = budget.used - start_used
        return dict(report, status="stopped", reason=f"run-cap: {stop}", refused_call=stop.what,
                    runs_used=done, used_after=budget.used, not_done_runs=planned - done)
    return dict(report, status="completed", reason=None, runs_used=budget.used - start_used, used_after=budget.used)


# --------------------------------------------------------------------------------------------- loop limits
def _converged(result) -> bool:
    if isinstance(result, dict):
        return bool(result.get("converged"))
    return result is not None


def fit_mass_point(fit, mass, max_restarts: int = MAX_RESTARTS_PER_MASS) -> dict:
    """fit(mass, attempt) for attempt 0 (the start) and at most max_restarts restarts. A fit fails when it raises
    FitFailed (or ArithmeticError/ValueError) or returns {'converged': False} or None."""
    errors = []
    for attempt in range(max_restarts + 1):
        try:
            result = fit(mass, attempt)
        except ConfigurationError:
            raise
        except (FitFailed, ArithmeticError, ValueError) as exc:
            errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
            continue
        if _converged(result):
            return {"mass": mass, "status": "ok", "attempts": attempt + 1, "restarts": attempt, "result": result,
                    "errors": errors}
        errors.append(f"attempt {attempt}: not converged")
    return {"mass": mass, "status": "failed", "reason": "restart-cap", "attempts": max_restarts + 1,
            "restarts": max_restarts, "result": None, "errors": errors,
            "message": f"mass point {mass}: no converged fit after {max_restarts} restarts (loop limit, card §P2 "
                       "step 4); reported, not retried further"}


def scan_masses(fit, masses, max_restarts: int = MAX_RESTARTS_PER_MASS) -> dict:
    points = [fit_mass_point(fit, m, max_restarts) for m in masses]
    capped = [p["mass"] for p in points if p["status"] == "failed"]
    return {"status": "completed" if not capped else "limit-reached", "max_restarts_per_mass": max_restarts,
            "restart_cap_hit": capped, "points": points}


def run_toys(toy_statistic, n_toys: int, t_observed: float,
             max_failed_fraction: float = MAX_FAILED_TOY_FRACTION) -> dict:
    """toy_statistic(i) -> the test statistic of toy i (larger is more signal-like), or FitFailed/None/non-finite for
    a failed toy. A failed toy counts as exceeding t_observed. The loop stops as soon as the failed toys exceed
    max_failed_fraction of n_toys (reason toy-failure-limit). Both p-values are reported: conservative (failed toys
    counted as exceeding) and with the failed toys excluded."""
    if not isinstance(n_toys, int) or n_toys <= 0:
        raise ValueError("n_toys must be a positive integer")
    limit = max_failed_fraction * n_toys
    n_run = n_failed = n_exceed = 0
    stopped = False
    for i in range(n_toys):
        try:
            t = toy_statistic(i)
        except ConfigurationError:
            raise
        except (FitFailed, ArithmeticError, ValueError):
            t = None
        n_run += 1
        if t is None or not isinstance(t, (int, float)) or not math.isfinite(t):
            n_failed += 1
            if n_failed > limit:
                stopped = True
                break
        elif t >= t_observed:
            n_exceed += 1
    n_ok = n_run - n_failed
    report = {"n_planned": n_toys, "n_run": n_run, "n_failed": n_failed, "n_exceeding": n_exceed,
              "t_observed": t_observed, "max_failed_fraction": max_failed_fraction,
              "failed_fraction_of_planned": n_failed / n_toys, "failed_fraction_of_run": n_failed / n_run,
              "p_conservative": (n_exceed + n_failed) / n_run,
              "p_failed_excluded": (n_exceed / n_ok) if n_ok else None,
              "failed_toy_rule": "a failed toy counts as exceeding the observed statistic (conservative); the result "
                                 "with failed toys excluded is reported beside it"}
    if stopped:
        report.update(status="stopped", reason="toy-failure-limit",
                      message=f"{n_failed} of {n_toys} planned toys failed (more than {100 * max_failed_fraction:g}%) "
                              f"after {n_run} toys: the toy loop stopped (loop limit, card §P2 step 4)")
    else:
        report.update(status="completed", reason=None)
    return report


# --------------------------------------------------------------------------------------------- look-elsewhere fallback
GV_REFERENCE_LEVEL = 0.5


def upcrossings(values, level: float) -> int:
    """Number of upcrossings of level by the sequence (values[i] <= level < values[i+1])."""
    return sum(1 for a, b in zip(values, values[1:]) if a <= level < b)


def gross_vitells(q_scan, u0: float = GV_REFERENCE_LEVEL) -> dict:
    """Rule P2-R8 fallback (only after the 2% toy stop): the Gross-Vitells global p-value of t = max q0(m) from the
    observed scan q_scan (q0 at each mass, in increasing mass order), for one degree of freedom with the s >= 0
    boundary halving the local term (Gross and Vitells, Eur. Phys. J. C 70 (2010) 525, arXiv:1005.1891):
        p_global ~= 1/2 P(chi2_1 > u) + N(u0) exp(-(u - u0)/2),   u = max q0,
    N(u0) the upcrossings of u0 counted on this one scan (a single realisation: a stated limit). Capped at 1."""
    q = [float(v) for v in q_scan]
    if not q or not all(math.isfinite(v) and v >= 0 for v in q):
        raise ConfigurationError("q_scan must be a non-empty list of finite q0 >= 0")
    u = max(q)
    n_u0 = upcrossings(q, u0)
    p_local = 0.5 * math.erfc(math.sqrt(u / 2.0))
    p = p_local + n_u0 * math.exp(-(u - u0) / 2.0)
    return {"method": "gross-vitells", "t_observed": u, "u0": u0, "upcrossings_u0": n_u0, "p_local": p_local,
            "p_global": min(1.0, p), "note": "Gross-Vitells on the observed q0(m) scan, used only after the 2% toy "
            "stop (rule P2-R8, escalation 79); N(u0) from a single realisation"}

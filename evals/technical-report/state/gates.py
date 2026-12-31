"""Conditions under which a gate may open without the maintainer (execution.md, sections 6 and 9). No files, no clock."""
from __future__ import annotations

import datetime as dt
import math

AUTOMATIC_GATES = ("G1", "G2", "G3", "G4")  # G0 and G5 are always answered in person
LEVELS = ("full", "development", "none")
FIELDS = {  # the charter of section 9; None: a plain value
    "mode": None, "auto_gates": None, "evaluation_level": None, "base_commit": None,
    "models": ("writer", "reader", "grader", "judge", "confirmer", "routing"),
    "credential_mode": None, "pilot_cap_usd": None, "total_cap_usd": None, "agents_phase_a": None,
    "parallel_agents": None, "parallel_sessions": None,
    "slurm": ("partition", "account", "max_jobs", "max_core_hours", "max_hours_per_job", "jobs_may_submit"),
    "push_task_branch": None, "open_draft_pull_request": None, "pass_conditions": None,
    "routing": ("cases", "repeats", "reference", "margin"), "end_date": None,
}
# What the lead states as met, with the evidence in its gate report. The cost conditions are computed in unmet().
CONDITIONS = {
    "G1": ("phase-a-acceptance-met", "dry-run-passed", "development-keys-confirmed", "no-blocker-or-major-open",
           "no-unanswered-comment-on-first-look"),
    "G2": (),
    "G3": ("decision-run-passed", "graders-agreed"),
    "G4": ("packages-integrated", "checks-and-tests-passed", "no-blocker-or-major-open"),
}


def is_amount(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0


def charter_gaps(charter: dict) -> list:
    """Fields that are missing, null or unusable: with one of them no gate opens by itself."""
    gaps = []
    for key, parts in FIELDS.items():
        value = charter.get(key)
        if parts is None:
            gaps += [key] if value in (None, "") else []
        else:
            value = value if isinstance(value, dict) else {}
            gaps += [f"{key}.{p}" for p in parts if value.get(p) in (None, "")]
    return gaps


def bad_caps(charter: dict) -> list:
    """Limits that are neither null nor an amount."""
    slurm = charter["slurm"] if isinstance(charter.get("slurm"), dict) else {}
    limits = {k: charter.get(k) for k in ("pilot_cap_usd", "total_cap_usd")} | {
        f"slurm.{k}": slurm.get(k) for k in ("max_jobs", "max_core_hours", "max_hours_per_job")}
    return [k for k, v in limits.items() if v is not None and not is_amount(v)]


def end_date(charter: dict) -> dt.date | None:
    return dt.date.fromisoformat(charter["end_date"]) if charter.get("end_date") else None


def only_human(gate: str, charter: dict, level: str) -> str | None:
    """Why this gate can be opened by the maintainer only; None if the charter lets it open by itself."""
    if gate not in AUTOMATIC_GATES:
        return f"{gate} is always answered in person"
    if charter["mode"] != "automatic":
        return "the charter says stepwise"
    if level != "full":
        return f"automatic gates need the level full, this is {level}"
    if gate not in charter["auto_gates"]:
        return f"{gate} is not in auto_gates"
    return None


def unmet(gate: str, evidence: dict, total_cap: float, recorded_cost: float) -> list:
    """Conditions of an automatic GATE that do not hold. EVIDENCE = {"conditions": {id: true}, "spent_usd",
    "reserved_usd", "projected_usd"}: G2 projects all remaining Phase A runs, G4 the live routing run."""
    given = evidence.get("conditions")
    given = given if isinstance(given, dict) else {}
    missed = [f"not met: {c}" for c in CONDITIONS[gate] if given.get(c) is not True]
    if gate in ("G2", "G4"):
        numbers = [evidence.get(k) for k in ("spent_usd", "reserved_usd", "projected_usd")]
        if not all(is_amount(x) for x in numbers):
            return missed + ["spent_usd, reserved_usd and projected_usd must be amounts"]
        spent, reserved, projected = numbers
        if spent < recorded_cost:
            return missed + [f"spent_usd {spent:g} is below the cost in the state file, {recorded_cost:g}"]
        needed = spent + reserved + (1.5 if gate == "G2" else 1) * projected
        if needed > total_cap:
            missed.append(f"needs USD {needed:.2f}, the total cap is {total_cap:g}")
    return missed

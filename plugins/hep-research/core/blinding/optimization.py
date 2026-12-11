"""Advisory check of the inputs of a selection optimization (core module, steward hep-computing; added for
hep-statistics SEL-4, cutflow_optimize.py). Standard library only. Not enforcement.

A selection may be optimized on simulation or on data from regions the blinding policy does not blind (control
regions, sidebands); optimizing on blinded signal-region data is a policy violation. The policy itself belongs to the
collaboration (recorded through hep-measurement and the project config); this check only compares what an
optimization read with what the policy and the cutflow say is blinded, and reports it. Enforcement stays input
blinding (the agent reads only released, blinded derivatives) plus access control outside the agent.

- check_optimization_inputs(samples, blinded_steps=(), policy=None) -> report
    samples        [{"name", "kind": "mc" | "published" | "data", "steps": [step names whose numbers were read],
                     "masked_steps": [steps whose entry for this sample is masked (reason blinded)]}]
    blinded_steps  steps the caller knows to be blinded (for example a step masked as blinded in any data sample of
                   the cutflow, and the steps below it); a non-empty list is a step-level blinding declaration: the
                   steps it does not contain are judged not blinded (control)
    policy         the project's blinding block (core.blinding.blinding.load_project_blinding, or the validated
                   contracts.project.load_blinding) or None. Its "blinded" list holds IDs of blinded observables; each
                   is matched against the step names read, and a step whose name it holds is blinded. The policy
                   judges only the steps it names: an observable ID that names no step, and the variable windows of
                   "regions", cannot be mapped onto cutflow steps here (they are reported in policy_unmatched and
                   regions_not_evaluated) and make no other step "not blinded".
  report = {"status": "pass" | "fail" | "incomplete", "advisory": True, "data_used": [{"sample", "steps"}],
            "findings": [{"code", "sample", "step", "message"}], "policy_known": bool, "not_checked": [...]}
  status:
    fail        a data sample was read in a blinded step, or a data entry the cutflow masks as blinded was asked for
                (code blinding.optimization_data_blinded)
    incomplete  data were read in a step that neither the blinded-step list nor the policy judges (no step-level
                list was given, and the policy does not name the step), so whether it is a signal region cannot be
                judged (blinding.optimization_data_unjudged)
    pass        only simulation (mc, published) was read, or data only in steps that a non-empty blinded-step list
                judges not blinded (each such step is listed: blinding.optimization_data_control, info)
Only "pass" means nothing was found; it is not an authorization to unblind, and it cannot see data used outside the
listed steps (for example a figure looked at before the optimization). NOT_CHECKED says what the check does not see.
"""
from __future__ import annotations

SAMPLE_KINDS = ("mc", "published", "data")
NOT_CHECKED = ("data looked at outside the listed steps (figures, logs, earlier sessions)",
               "whether a step that is not blinded under the policy is in fact a signal region",
               "events of a simulated sample that are copies of data events",
               "the policy's observable IDs and regions that name no cutflow step (not mapped onto steps)")


def _names(x, what: str) -> list[str]:
    if x is None:
        return []
    if not isinstance(x, (list, tuple)) or not all(isinstance(v, str) and v for v in x):
        raise ValueError(f"{what} must be a list of non-empty step names")
    return list(x)


def check_optimization_inputs(samples, blinded_steps=(), policy=None) -> dict:
    """See the module docstring. A malformed argument is a ValueError (the caller's input error, never a pass)."""
    if not isinstance(samples, (list, tuple)) or not samples:
        raise ValueError("samples must be a non-empty list")
    blinded = set(_names(blinded_steps, "blinded_steps"))
    step_level = bool(blinded)              # a step-level declaration judges every step it does not list
    policy_names: set = set()
    regions = 0
    if policy is not None:
        if not isinstance(policy, dict):
            raise ValueError("policy must be the blinding block of a project config (a JSON object)")
        policy_names = set(_names(policy.get("blinded", []), "policy blinded"))
        regions = len(policy.get("regions") or [])
    policy_known = policy is not None or step_level
    read_steps: set = set()
    findings, data_used = [], []
    for s in samples:
        if not isinstance(s, dict) or not isinstance(s.get("name"), str) or s.get("kind") not in SAMPLE_KINDS:
            raise ValueError(f"each sample needs a name and a kind in {SAMPLE_KINDS}")
        steps = _names(s.get("steps"), f"steps of {s['name']}")
        masked = set(_names(s.get("masked_steps"), f"masked_steps of {s['name']}"))
        if s["kind"] != "data":
            continue
        data_used.append({"sample": s["name"], "steps": steps})
        read_steps |= set(steps)
        for st in steps:
            if st in masked or st in blinded or st in policy_names:
                why = ("its entry is masked as blinded" if st in masked else
                       "the cutflow blinds this step" if st in blinded else "the blinding policy names this step")
                findings.append({"code": "blinding.optimization_data_blinded", "sample": s["name"], "step": st,
                                 "message": f"data sample {s['name']!r} read at step {st!r}: {why}; optimize on "
                                            "simulation or control regions only"})
            elif step_level:
                findings.append({"code": "blinding.optimization_data_control", "sample": s["name"], "step": st,
                                 "message": f"data sample {s['name']!r} read at step {st!r}, which the step-level "
                                            "blinding declaration does not blind (recorded)"})
            else:
                findings.append({"code": "blinding.optimization_data_unjudged", "sample": s["name"], "step": st,
                                 "message": f"data sample {s['name']!r} read at step {st!r}: no step-level blinding "
                                            "declaration, and the blinding policy does not name this step (its "
                                            "observable IDs and regions are not cutflow steps), so whether it is a "
                                            "signal region cannot be judged"})
    codes = {f["code"] for f in findings}
    if "blinding.optimization_data_blinded" in codes:
        status = "fail"
    elif "blinding.optimization_data_unjudged" in codes:
        status = "incomplete"
    else:
        status = "pass"
    return {"status": status, "advisory": True, "policy_known": policy_known, "data_used": data_used,
            "findings": findings, "policy_unmatched": sorted(policy_names - read_steps) if data_used else [],
            "regions_not_evaluated": regions, "not_checked": list(NOT_CHECKED)}

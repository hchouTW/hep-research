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
                   the cutflow, and the steps below it)
    policy         the project's blinding block (core.blinding.blinding.load_project_blinding, or the validated
                   contracts.project.load_blinding) or None; a step whose name is in its "blinded" list is blinded
  report = {"status": "pass" | "fail" | "incomplete", "advisory": True, "data_used": [{"sample", "steps"}],
            "findings": [{"code", "sample", "step", "message"}], "policy_known": bool, "not_checked": [...]}
  status:
    fail        a data sample was read in a blinded step, or a data entry the cutflow masks as blinded was asked for
                (code blinding.optimization_data_blinded)
    incomplete  data were read, no step read is known to be blinded, but neither a policy nor a blinded-step list was
                given, so whether the steps are signal regions cannot be judged (blinding.optimization_data_unjudged)
    pass        only simulation (mc, published) was read, or data only in steps that are not blinded under the given
                policy or blinded-step list (each such step is listed: blinding.optimization_data_control, info)
Only "pass" means nothing was found; it is not an authorization to unblind, and it cannot see data used outside the
listed steps (for example a figure looked at before the optimization). NOT_CHECKED says what the check does not see.
"""
from __future__ import annotations

SAMPLE_KINDS = ("mc", "published", "data")
NOT_CHECKED = ("data looked at outside the listed steps (figures, logs, earlier sessions)",
               "whether a step that is not blinded under the policy is in fact a signal region",
               "events of a simulated sample that are copies of data events")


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
    policy_known = policy is not None or bool(blinded)
    if policy is not None:
        if not isinstance(policy, dict):
            raise ValueError("policy must be the blinding block of a project config (a JSON object)")
        blinded |= set(_names(policy.get("blinded", []), "policy blinded"))
    findings, data_used = [], []
    for s in samples:
        if not isinstance(s, dict) or not isinstance(s.get("name"), str) or s.get("kind") not in SAMPLE_KINDS:
            raise ValueError(f"each sample needs a name and a kind in {SAMPLE_KINDS}")
        steps = _names(s.get("steps"), f"steps of {s['name']}")
        masked = set(_names(s.get("masked_steps"), f"masked_steps of {s['name']}"))
        if s["kind"] != "data":
            continue
        data_used.append({"sample": s["name"], "steps": steps})
        for st in steps:
            if st in masked or st in blinded:
                why = "its entry is masked as blinded" if st in masked else "the blinding policy blinds this step"
                findings.append({"code": "blinding.optimization_data_blinded", "sample": s["name"], "step": st,
                                 "message": f"data sample {s['name']!r} read at step {st!r}: {why}; optimize on "
                                            "simulation or control regions only"})
            elif policy_known:
                findings.append({"code": "blinding.optimization_data_control", "sample": s["name"], "step": st,
                                 "message": f"data sample {s['name']!r} read at step {st!r}, which is not blinded "
                                            "under the given policy (recorded)"})
            else:
                findings.append({"code": "blinding.optimization_data_unjudged", "sample": s["name"], "step": st,
                                 "message": f"data sample {s['name']!r} read at step {st!r} with no blinding policy "
                                            "or blinded-step list: whether it is a signal region cannot be judged"})
    codes = {f["code"] for f in findings}
    if "blinding.optimization_data_blinded" in codes:
        status = "fail"
    elif "blinding.optimization_data_unjudged" in codes:
        status = "incomplete"
    else:
        status = "pass"
    return {"status": status, "advisory": True, "policy_known": policy_known, "data_used": data_used,
            "findings": findings, "not_checked": list(NOT_CHECKED)}

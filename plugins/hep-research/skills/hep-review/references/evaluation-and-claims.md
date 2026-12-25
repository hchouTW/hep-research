# Evaluation, gold commitments and capability claims

Spec v9 section 15. Code: `scripts/hep_review_support/evaluation.py`. Pilot design draft:
`docs/dev/hep-review/pilot/protocol-draft.md` (development record; source repository only).

## Four activities, never mixed

The exploratory spike (field needs, failure modes, cost, host behaviour) gives no capability claim and its instances
are exposed forever. Engineering regression tests the contracts. Review capability is measured on frozen, held-out
cases. Repeated trials measure variance; they are not new cases.

## Salted gold commitments

Before the first trial, for each gold or rubric: a random nonce of 32 bytes (`secrets.token_bytes(32)`) and the
commitment `SHA-256(nonce ‖ gold bytes)` written to the evaluation log. The gold and nonce are kept where reviewers
cannot read them (on the measured hosts that means off the host, held by the user); otherwise held-out isolation is
recorded unmet and the scores' use is limited. Scoring is private; the nonce is published only after every planned trial using
that gold has finished; a nonce published early makes later trials no longer held-out. A mismatch between gold and
commitment makes that batch unscorable (outputs kept). An unsalted digest of low-entropy gold is binding but not
hiding: candidate answers can be hashed one by one.

## Scoring rules

Report task-level, known-defect-level and predicted-finding-level denominators; keep every planned trial (timeouts and
invalid runs are not successes); report first-attempt, at-least-once and all-scheduled success separately. Author
self-assessment or an unverified model answer is not ground truth. A grader must pass calibration (a defect, a correct
control, insufficient information, a correct but different solution) before its scores count.

## Capability claims

States: experimental, pilot-checked-scope, evaluated-scope, needs-reassessment, retired. The state of every claim,
with its scope, requirements and evidence, is listed in the [support matrix](support-matrix.md), which follows
`assets/claims.json`; this file does not repeat it. 0.x records stay experimental. R3 needs a committed claim-binding object with the evaluation chain
segment from the checkpoint the plan states, and the plan's capability fingerprint; layer 2 re-checks that the claim's
current state equals the bound state.

Claims are written and checked only through the lifecycle in `scripts/hep_review_support/evaluation.py`
(`make_claim`, `transition`, `reassess_if_changed`, `check_registry`):
- **Upgrades need new evidence of the right kind.** The engineering gate passed, the graders calibrated, and a
  report this claim has not used before. evaluated-scope needs a held-out evaluation, which may also lift an
  experimental claim directly.
- **Reassessment.** A changed fingerprint or a new failure type moves a claim to needs-reassessment. It comes back
  no higher than it was, with new evidence and, after a fingerprint change, the new fingerprint. The fingerprint is
  taken at the commit the claim was measured on. It covers the host capabilities the claim requires (not a host), the
  packet texts, the validator, the code that reads material and submissions, the hash profiles, and the model
  alias with its date. The registry check replays every history through the state machine; it cannot observe a
  model change, which has to be declared.
- **A claim is scoped by the capabilities it needs, never by a host or an operating system.** `REQUIRED_CAPABILITIES`
  names them per tier with the value and basis needed; a test fails when the code reads a capability that is neither
  there nor marked as disclosure only. Rewording a profile, or changing a capability no claim needs, never stales a
  claim; a changed requirement does.
- **Each evidence step carries its own results**, binding, limitations, commit and the hosts it was measured on. The
  claim shows those of its latest step. A step can add limits to the scope and never widen it.
- **On a host** a claim is `measured` (its current evidence comes from this unchanged profile), `applies by capability`
  (every requirement is observed there) or `does not apply` (the unmet requirement is named). `applicability` computes
  it and every report states it beside the claim's state. Evidence from before a fingerprint change is not `measured`.
- **A live claim keeps at least one measured host that meets its requirements**; otherwise it needs reassessment.
- **R3 binding does not check applicability**: the fingerprint no longer names a host, so a bound claim matches on any
  host. No measured host reaches R3.
- **Retired** is final.

The shipped claims are in `assets/claims.json`. What each scope supports, on what evidence, is in the
[support matrix](support-matrix.md).

**Done when** `check_registry` with `current=True` lists nothing, and each claim is quoted with its state and whether it
applies on the host in use.

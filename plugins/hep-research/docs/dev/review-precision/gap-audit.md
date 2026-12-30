# review-precision: gap audit (T2)

Base `0a581a062` (plugin 0.87.0), the commit Appendix A of the task was re-checked at, so no cited path changed.
"Record" means the gap rests on the committed paper-quality result and was not measured again here.

| Gap | Verdict | Evidence on the base |
|---|---|---|
| G1 | confirmed (record) | `docs/dev/paper-quality/t10-results/er-result.json`: `false_alarm.primary` 21/21, `major_rejected` 11/21 |
| G2 | confirmed (record) | same file: `precision.findings` 1649, `valid_unplanted_controls` 199 findings in 18 trials |
| G3 | confirmed (record) | the result does not separate missed real defects from over-reporting; the outputs that could tell them apart no longer exist (V-04) |
| G4 | confirmed | `evals/research_communication/authoring-items/manuscript-review/coordinator-prompt.md`, "Domain cards": every question and applicable row is an obligation |
| G5 | confirmed | `submissions.py` keeps `severity` only for `major` or `minor`; the packet offers no other class |
| G6 | confirmed (record) | `er-result.json` `figures`: 18 trials, 0 opened |
| G7 | confirmed (record) | `success`: 74 of 78; every grader calibrated at 1.0 |
| G8 | confirmed (record) | `detection.high` 1.0037; `by_sub_brief` low equals the point estimate, high 1.0051 and 1.0153 |
| G9 | confirmed (record) | the E-R plan has one version only |
| G10 | confirmed | `assets/claims.json`: both claims `needs-reassessment`, `scope.host` `claude-code-cli-macos` |
| G11 | confirmed | `evaluation.py`: `make_claim` requires `scope.host`; `host_for_claim`; `host_capabilities_digest` covers id, settings and all capabilities; `transition` never changes the scope |
| G12 | confirmed | `docs/dev/hep-review/pilot/`, `g3/`; G2 regenerated from the published seed (V-10) |

## To-verify items resolved at T2

- **V-03, yes.** `answers[].reasoning` is a free string in `contracts/schemas/hep_review_record.json` and
  `submissions.parse` stores it unchanged. `coordinator.report` has the bundle when it writes layer 2, so it can read a
  structured prefix from there. No contract change.
- **V-04, no outputs.** The trial outputs, grades and adjudications were deleted on 2026-12-09. The user decided on
  2026-12-24: rerun 18 instances (8 controls, 2 missing input, 8 defect) once each with the base's review path, grade
  them, and run D2-D4 on those. D1's reproduction of the recorded numbers is impossible. The scorer check of T4 is
  reduced to what `er-result.json` still allows: D from its per-instance values, the Clopper-Pearson intervals from
  its counts, and synthetic data for the rest.
- **V-09.** Today's tests pin the host (`RECORDED_MACOS_DIGEST`, `test_a_claim_must_record_its_host`,
  `test_a_claim_naming_an_unknown_host_is_a_problem`, `test_shipped_claims_record_their_host_and_its_unchanged_digest`).
  S0 rewrites them; nothing found so far prevents that.
- **V-10.** G2: 16 instances regenerated from the recorded seed; `oracle.json` and all 16 `expected/` files are
  identical to the committed ones. g2h and g2x need the seed and the archive from the user (H1(a1)).
- **V-11.** Code readers: `evaluation.py` (`make_claim`, `_replay`, `host_for_claim`, `fingerprint_parts`,
  `check_registry`) and `docs/dev/hep-review/g3/make_claims.py`; tests: `test_claims.py`,
  `test_host_profile_selection.py`. `_claim_binding_ok` (`contracts/hep_review.py`) reads the plan's opaque
  `capability_fingerprint`, not the host. No contract field has to change.
- **V-12, confirmed.** Capability reads: `fresh_context_subagents` (`coordinator.py`, `store.py`),
  `filesystem_isolation` (`coordinator.py`, `store.py`), `reviewer_can_write_transcript` (`coordinator.py`),
  `store_persistence` (`coordinator.report`, disclosure only). The contracts kernel reads none.
  `materials.platform_capabilities` probes the running platform, not a profile.

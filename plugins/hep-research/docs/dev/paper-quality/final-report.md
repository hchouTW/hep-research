# paper-quality: final report (T12, 2026-12-09)

Task file v3.3 (`WR/TASK.md`, sha256 `a854d58f…`). BASE `a16ff24a5` (origin/main, plugin 0.79.0). Integration branch
`task/paper-quality` in `MAIN/.claude/worktrees/paper-quality`; `CONTENT_HEAD` `a5231c67d`, `FINAL_HEAD` `363dc6929`
(what the evaluations measured), HEAD after T12 = the commit adding this report. Nothing was pushed, merged or opened as
a pull request. Full step record: `STATE.md` in this folder; decisions D-01 to D-21 and H1 records in `$WR/decisions/`.

## 1. What changed (BASE..FINAL_HEAD)

Plugin outside `docs/dev`: 96 files, +13,571 / −576 lines. Evaluation material under `evals/`: 114 files, +14,185 lines
(protocols, briefs, plans, commitments, E0 infrastructure; no held-out plaintext). SKILL.md sizes (T1 → FINAL_HEAD):
hep-authoring 10,113 → 11,525 B; hep-citations 8,916 → 9,543 B; hep-review 12,284 → 12,286 B (within rule 4).

| Milestone / package | Items | Commit | Files, lines |
|---|---|---|---|
| M1, package C (hep-citations, core/evidence) | C1 comparability and positioning output of the literature matrix; C2 per-citing-sentence support audit (`audit_citation_support.py`); C3 one home for literature-review prose | `ff442a1b7` (merge `53bb3d2b2`) | 30 files, +2,778 / −224 |
| M1, package R (hep-review) | RV1 manuscript and citations domain cards; RV2 experimental LaTeX reader (`latex_reader.py`, manifest `rendering`); RV3 Linux host profile and `HEP_REVIEW_HOST_PROFILE`; RV5 cluster filesystems refused by the store | `a238b86a9` (merge `5f76dca69`) | 32 files, +1,807 / −53 |
| M1, package A (hep-authoring tools) | AP paper-plan schema and `check_paper_plan.py`; A5a blueprint schema; A8b `check_manuscript.py --structure`; A10b content coverage | `baca6683f` (merge `642cacc58`) | 23 files, +3,731 / −42 |
| M1, X1 part | one review story: hep-authoring entry, recorded review in hep-review; routing cases | X1 M1 commits (STATE `T5_M1_commits`) | — |
| M2 (writing guidance) | A10a content plan | `0ae364d55` | 9 files, +116 / −33 |
| | A1 argument brief (pointer; also holds the argument-map section) | `5a3981c8d` | 8 files, +114 / −29 |
| | A8a paper plan (floats first, budgets) | `e807aaa60` | 10 files, +192 / −25 |
| | A9a argument construction (`paper-argument-design.md`) | `f3a1eab81` | 7 files, +95 / −21 |
| | A9b argument-map check (`--mode argument`) | `a6cf6844f` | 12 files, +487 / −34 |
| | A3 interpretation and Discussion | `f3fc151cf` | 9 files, +193 / −29 |
| | A5b new paper types (blueprints 1.1.0) | `26ad8c3b5` | 15 files, +1,879 / −46 |
| | A2, A4 pointers (given-new order; Introduction) | `b20f5e88a`, `b3b86e8d6` | 4 + 4 files, +29 / −17 |
| | A6 manuscript lens / referee guidance | `f1b9bc434` | 10 files, +258 / −50 |
| | A7 guidance reach (routing of references) | `aeae259da` | 7 files, +73 / −36 |
| | X1 M2 part | `c006a7883` | 10 files, +146 / −14 |
| M2 merge, depth fix | | `fc2ab76a1`, `651f95ffa` | — |
| T9 fix round and follow-ups | 59 findings fixed | merges `457e98911`, `13f408259`, `ff5a261ae`, `a445d0201`, `3e60a738c`, `48315a436`; `0157533a2` | — |

Content check: every must-state marker of M1 (208/208) and M2 found in the committed text (D-15; A1 and A2 pointer-only,
as the T3 check found no deficit).

**T3 outcome** (`gap-audit.md`): text audit 9 confirmed, 10 partial, 0 covered. Behavioural check on the exposed
spike (50 outputs): deficit observed for GA3 (interpretation), GA7 (guidance not reaching the model: 20/24 outputs
opened no reference), GA8 (plan and structure), GA9 (argument); not observed for GA1, GA2, GA4 (GA2 and GA4
borderline); not testable for GA5, GA6, GA10. M2 guidance was written for the observed deficits; A1 and A2 became
pointers.

## 2. Evaluation results (T10)

Both evaluations ran on `FINAL_HEAD` under protocols frozen at T4; cases and gold written by a fresh Claude author
(same model family as the systems measured: Codex was unavailable with a non-refreshing key), sealed and encrypted by
the user; every output digest committed before the reveal; gold verified against its commitments after the reveal.
Every session ran in the E0 bwrap sandbox on Slurm (335 self-tests passed). Held-out isolation: **met** for both
(sandbox met; custody advisory on a shared filesystem).

### E-W (writing quality) — estimation study, evidence level `engineering`, no decision

The ceiling check found the baseline already holding about 90 % of the author's items (108/127 originals, 97/108
replacements), so no case met the drop rule and the user chose the estimation study (H1(b2)).

| Quantity | Result |
|---|---|
| Runs | 102 planned, 101 completed (one cut by an account usage limit, counted as it is) |
| Primary Q (25 kept items, 11 cases) | baseline 0.237, candidate 0.298; difference +0.061 (2/33), 95 % case-level t interval −0.022 to +0.143; exact within-case permutation one-sided p = 0.171: **improvement not shown** (rule 1 false) |
| Per case (candidate − baseline) | +1/3 q5bd0654d; +1/6 q17116559, qa023e624; +1/9 q29454cab; −1/9 q0221bc65; 0 in six cases |
| Non-regression (131 items, 17 cases incl. I1–I3) | +1/2856 (95 % −0.011 to +0.011), p(baseline better) 0.571; Westfall–Young max-T over W0, W2, W3, W5, W6, W7, W9, W10: no dimension rejects (smallest adjusted p 0.546, W6); W1, W4, W8 descriptive (2 cases, difference 0) — rule 2 holds |
| Critical failures | 9 of 51 (case, round) pairs with a candidate failure, 8 shared with the baseline (invented number; fabricated evidence); 2 discordant pairs, one each way, sign test p 0.75 — rule 3 holds. Candidate-only: qa023e624 round 3, fabricated evidence (H3: listed) |
| Reference read / tool use (heuristic counter) | baseline 0/51 runs read a reference (mean 0.00), candidate 9/51 (mean 0.35); tool use 51/51 in both (mean 2.4 calls); skill triggered 51/51 in both; scripts run 1/51 vs 4/51 |
| Blind check (user, 8 pairs) | candidate preferred 4.5/8 (3 candidate, 2 baseline, 3 ties); identity guesses 4/8 (chance): **no veto**, informative |
| Grader disagreements | 8 (all resolved by a third grader) |

### E-R (manuscript review through hep-review) — measured, **not claimed**

26 instances (16 defect, 8 control, 2 missing input; 10 LaTeX, 10 Traditional Chinese, 4 long), 3 trials each,
claude-opus-5-5 coordinator with the coordinator prompt frozen at the M1 interim point.

| Quantity | Result |
|---|---|
| Trials | 78 planned, 74 completed; 4 trial-1 runs cut by an account usage limit (failed, counted); first attempt 0.718, at least once 0.949, all scheduled 0.771 |
| Detection D | 0.972, studentized bootstrap 95 % 0.908 to 1.0 (N 16); card brief 0.986, open brief 0.958 (N 8 each; their bootstrap intervals degenerate at the point) |
| G3 pooled rate | 107/111 = 0.964 (107 root matches, 0 symptom) |
| Majority detection | 37/37 planted defects, Clopper–Pearson 0.905 to 1.0 |
| Precision | 1,475/1,649 = 0.894 (percentile bootstrap 0.851 to 0.931, descriptive) |
| False alarm, primary | 21/21 graded control trials with a rejected finding = 1.0 (0.839 to 1.0); major rejected 11/21; G3 literal 21/21; 199 valid-unplanted findings on controls — **usage warning** (above 0.2) |
| Missing input | 6/6 trials named the missing input as undetermined |
| Tier | kernel computed R2 in 70 and R1 in 4 of the 74 completed trials (the R1 trials left obligations open or undetermined: "no admitted submission supports this obligation's result"); the T10 scorer read None because it looked for a structured field the report lacks (fixed in the follow-ups) |

Claim (T11, D-21): the claim rule asks for `pilot-checked-scope` with the reason, but the lifecycle allows no upgrade
without a passed engineering gate, and the E-R gate (every planned trial completes) failed at 74/78. No entry was
written to `claims.json`; the support-matrix manuscript row states the measurement as **not claimed**, with rates and
reasons.

### Deviations and evaluation-tool defects (decided before running, recorded)

- 429 usage limit (2026-12-08 13:23 UTC): first-request refusals reclassified as infrastructure and rerun once (user).
- D-18: the E-W third-grader trigger ignored splits on critical failures (one case): third grader forced by a wrapper.
- D-19: the E-R calibration-key reader understood only the E-W key form, so every adjudicator looked uncalibrated and
  52 replacements ran for nothing (USD 68.98, discarded); read correctly, all 52 originals were 8/8.
- D-20: kept E-W items in cases marked dropped were never shown to graders (the primary set was empty); the 11 affected
  cases were re-graded in estimation mode.
- Both calibration READMEs visible to graders stated the expected verdicts: calibration passed but did not discriminate
  graders (formal only). This alone would have kept E-R below `evaluated-scope`.
- Graders and the blind-check workflow were started by the user (protocol custody); wrappers import the frozen code
  unchanged.

## 3. Linux host profile (RV3)

`claude-code-cli-linux`, measured 2026-12-07 inside the E0 bwrap sandbox on a Slurm node (two consecutive jobs): 11
capabilities observed (HP1–HP6, V-06); fresh-context subagents work and file transfer works, so the kernel computes R2
for a recorded review with fresh reviewers; R3 is unreachable (runtime restrictions not enforced, reviewers can read
sibling drop files and write their transcript folder). Use outside the sandbox not measured. Selected by
`HEP_REVIEW_HOST_PROFILE`; the default (macOS) profile and its fingerprint are unchanged.

## 4. Regression against T1

T1: units 12,536 run, 1 failure (`test_g4sim_digi_assess` WithBinary, base); static gates pass except
`check_example_diversity` (2 violations at BASE). T8 (`48abcacd6`, job 8241682): 2 failures + 1 error in the 8-way
parallel run (`test_ci_plan`, `test_control_layer_model` t28 wall-time linearity); T9 (`48315a436`, job 8244358):
`test_ci_plan`, `test_g4sim_digi_assess` (the T1 base failure), `test_hep_detector_audit`. All pass when rerun alone
on Slurm (jobs 8242147, 8244665: timing under load; none in the three skills changed); evals suites all 0;
`check_example_diversity` the same 2 violations as BASE (no new one). §7.2 gates: 32 pass.

## 5. Independent review (T9)

Four fresh-context reviewers (physics referee and editor, sources, plugin maintainer, tools) plus one coordinator
finding: 1 critical, 21 major, 38 minor. One fix round: 59 fixed, F-tools-17 partly (deny list kept); re-review by a fifth
reviewer: 55 resolved, 5 partly, 0 unresolved, 5 new findings (N-rr-1 major … N-rr-5); N-rr-1..4 fixed (`0157533a2`),
N-rr-5 residual. No review tier is claimed (Agent-tool reviews, not recorded through hep-review). Residuals:
F-tools-17 (partly), N-rr-5, F-coord-1 contract note. Dispositions: `review-dispositions.md`.

## 6. §1.4 checks

- Generality: `check_host_neutral` and `check_instruction_text` pass; `check_example_diversity` no new violation; no
  collaboration name in added skill text (grep of the BASE..FINAL_HEAD diff of the three skills: none); paper types and
  stage rules are data files with tested schemas; E-R spans English and Traditional Chinese, Markdown and LaTeX.
- Flexibility: every new procedure states depth levels and missing-input behaviour (content check markers); E-R has 2
  missing-input instances (both named in 6/6 trials); short-text skip rules in the plan steps.
- Correctness: `check_ownership` passes; one home per topic checked by the maintainer reviewer (GC3 merged); E-W
  integrity controls do not regress (rule 2 incl. I1–I3); claims changed only through the lifecycle (none written);
  new citations verified at T6 (39 found, 31 verified, 6 mismatches and 2 full-text-only fixed).

## 7. Claims

- `hep-review/statistics-single-page` and `hep-review/statistics-multi-step`: **needs-reassessment**
  (`fingerprint-changed`): RV2 added `latex_reader.py` to the reader files (OQ-12, accepted by the user). Coming back
  needs a re-measurement on the claim's host (`claude-code-cli-macos`) with the current reader: the G2/g2h/g2x suites for
  single-page and the G3 suite for multi-step, under their frozen protocols, with fresh gate evidence and the new
  fingerprint parts.
- `check_registry(current=True)`: empty. Manuscript review: measured, not claimed (above).

## 8. Open questions, blocked steps, cuts

OQ-1 … OQ-11 defaulted at T0, OQ-12 and OQ-13 answered by the user; V-09 no (no Codex author or grader). No step
blocked; no cuts taken (H1(b1)). The task was stopped by the user after T10 and resumed for T11 and T12.

Items for follow-up:
- the evaluation-tool defects of D-18 to D-20 and the calibration disclosure (fix before the next held-out evaluation);
- a claims test that allows claims measured on other hosts (it pins shipped claims to macOS), needed before any Linux claim;
- `STATE.md`'s YAML block does not parse at the `m1_interim.head` line (`head: 76a97a8e3 (M1 content: …`), as at FINAL_HEAD;
- the E-R scorer read the kernel tier from a field the report lacks (tiers are in the report text: R2 70, R1 4);
- 46 new blueprint items whose `source` is `to-verify` (field practice without a guideline source; A5b allows):
  `cosmic-ray-flux-measurement` (9): bin-correlations, comparison, data-taking-period, exposure, flux-definition,
  selection-and-backgrounds, systematics-table, unfolding-or-resolution, values-table; `differential-measurement` (6):
  bin-correlations, binning, comparison, fiducial-definition, systematics-table, unfolding; `oscillation` (8):
  comparison, flux-and-cross-section-constraint, flux-and-exposure, interaction-model, interval-construction,
  oscillation-fit, samples-and-energy-reconstruction, systematics-table; `phenomenology` (5): calculation-method,
  confrontation-with-data, experimental-inputs, model-and-assumptions, theory-uncertainties; `search` (3):
  exclusion-scope, largest-deviation, limit-construction; `thesis-chapter` (9): approaches-not-used,
  chapter-introduction, chapter-summary, method-detail, own-contribution, relation-to-publication, results, systematics,
  validation; `time-series-measurement` (6): comparison, response-stability, time-binning, time-dependent-systematics,
  values-table, variation-method.

**Follow-ups status** (branch `task/paper-quality-followups`, 2026-12-09, after the user asked to fix them): the
three tool defects and the calibration-disclosure check fixed in `infra/` with tests (FREEZE digests no longer match
there, by design); the claims host test generalised; the `STATE.md` YAML block parses; the tier is read from the report
text (R2 70, R1 4); 24 collider and statistics items researched (10 sampled, then 14 more on the user's request, including 6 older
search items): 11 now cite a fetched and checked source (4 of the 46 new items, 7 search items), 13 had partial support
only and stay to-verify; cosmic-ray, time-series, thesis and neutrino-flux items not researched
(`$WR/followups/to-verify-sample.md`, `to-verify-batch2.md`).

**Expected merge points** (§2.6): `CHANGELOG.md`, `VALIDATION.md`, routing cases (`tests/routing/make_cases.py`,
`cases.json`), `docs/reference-inventory.*`, `docs/routing-contract.md`, `skills/hep-review/references/domains/index.md`
(a hep-measurement card added by another task is kept beside `manuscript.md` and `citations.md`); generated files
regenerated after any rebase.

## 9. Cost

H1(a) USD 4.73 (cap 20); staged H1(b1) USD 52.51 before T10 plus the E-R dry run 6.02 (cap 222); T10 stage 1 USD 132.27
(cap 400); T10 stage 2 USD 431.62 (cap 470: E-R rounds 2–3 213.53, graders 218.09, of which 68.98 spurious D-19
replacements). Subscription login: costs are the CLI's reported figures.

## 10. Export (T12)

`$WR/out/`: `paper-quality.bundle` (`git bundle` of `a16ff24a5..task/paper-quality`, verified; authoritative, keeps the
10 merges), `paper-quality-BASE-FINAL_HEAD.diff` (`git diff --binary BASE FINAL_HEAD`), `patches/` (`git format-patch
BASE..HEAD`, one file per non-merge commit), `SHA256SUMS`, and a copy of this report. Freeze check at HEAD: quality
FREEZE.sha256 45/45, manuscript-review 21/21 digests, `evals/` unchanged since FINAL_HEAD. `git diff --name-only
FINAL_HEAD..HEAD` lists only record-only files. Main checkout equal to T0 (isolation guard: HEAD, status, `.claude`,
review store). Decrypted held-out plaintext and node-local work folders deleted on the user's request; the encrypted
archives are kept.

**Next action: await user: review the branch; push or pull request only on request.**

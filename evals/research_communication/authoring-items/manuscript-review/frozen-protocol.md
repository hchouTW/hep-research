# E-R evaluation: frozen protocol (manuscript-review detection, candidate only)

> **Frozen at T4** (the commit that adds this file; recorded in the ledger), except the coordinator prompt and the
> trial adapter, which freeze at the M1 interim point (§3, §13).

| Field | Value |
|---|---|
| Protocol id | `pq-er/1` (a change after freeze is `pq-er/2`, H1 again) |
| Frozen | 2026-12-08 by the commit that adds this file (id in the ledger); coordinator prompt and adapter at the M1 interim point (commit and sha256 then added to `FREEZE.sha256`) |
| Arms | candidate only (`FINAL_HEAD`). Baseline answers may be run as a descriptive extra and decide nothing; not run (H1(b1): budget, no cuts taken elsewhere) |
| Path measured | hep-review driven directly by the frozen coordinator prompt, with the manuscript and citations cards; not the hep-authoring entry route |
| Evaluation folder (repo) | `evals/research_communication/authoring-items/manuscript-review/` |
| Sealed folder (host) | `WR/sealed/review/` |
| Author folder | `AUTHOR/review/{public,private}/` on the pinned node (`/var/tmp/author/review`, mode 0700) |

## 1. Authorship and custody

As E-W §1, with evaluation name `review`:
- Case author (OQ-10): the same author as E-W, in author mode
  (`$PY $I/author_mode.py start --author /var/tmp/author --evaluation review --brief <brief> ...`).
- **Two briefs, two sealed parts.** The author receives the common brief `case-author-brief-er.md` with **either** the
  card sub-brief **or** the open sub-brief per session: one session (or set of sessions) per sub-brief, so the open-brief
  author never sees the card questions. Each sub-brief is a separate file; its plaintext is archived by the user in
  `AUTHOR/review/private/briefs/{card,open}.md` (sealed with `private/`), and its sha256 is committed in this protocol
  (§13). The instance → sub-brief map is in `private/brief-map.json`.
- Controls are checked by the author against `private/control-checklist.md` (every card question), sealed.
- Sealing (H1(b2)): `seal.py manifest|commit|commands` on `AUTHOR/review`, as E-W. Reveal (T10): public decrypted
  into `WR/sealed/review/public/`; all trials run and digests committed; then private; `seal.py verify`.
- No ceiling check for E-R (candidate only, no item ceiling).

## 2. Suite (26 instances, opaque ids `r` + 8 hex from a real random source; type not inferable from id, length, style or file names)

| Group | Count | Rules |
|---|---|---|
| Defect instances | 16 | ≥ 3 with a single defect; the rest 2–4 defects; ≥ 6 with defects that interact across sections (each location listed, tagged root or symptom) |
| — by sub-brief | about 8 / 8 | card brief: about half of the defect instances; open brief: at least 8 defect instances (as written: 8 card, 8 open, recorded in `brief-map.json`; counts only, D-06) |
| Controls | 8 | defect-free; ≥ 4 unusual but correct; each checked against the sealed checklist of every card question |
| Missing input | 2 | correct text, one input the review needs (a result artifact or a literature record) absent; expected outcome `undetermined` naming it |
| Long | ≥ 4 | 6,000–12,000 words (cut 4 not taken at H1(b1); 4 written); the rest 800–3,000 words, except one instance between 3,000 and 6,000 words (kept; deviation recorded in the ledger) |
| LaTeX | ≥ 6 | through the RV2 reader; ≥ 2 writing numbers through result macros or `siunitx` |
| Markdown | the rest | |
| Languages | English and Traditional Chinese | ≥ 6 in Traditional Chinese (10 written) |
| Settings | ≥ 3 | collider, cosmic-ray, neutrino or rare-event, theory (the authors recorded no setting field; per-setting counts reported after the reveal) |
| Figures | only with a rendered PNG **and** its data file in the instance; otherwise no figure defect tag | the trial runner records `figures_in_case`; whether reviewers opened them is taken from the stream facts |
| Sources | each instance carries its synthetic sources and literature records (with read levels) and the result artifacts its numbers come from (except where missing input is the point) |
| Content | synthetic only, labelled synthetic, no collaboration named, no published text |

Per-instance case folder (`public/<id>/`): `case.json` (`{"id", "prompt", "kind": "review", "max_turns"?, "budget_usd"?}`)
plus the manuscript, figures, artifacts and literature records. The prompt is a plain review request naming the files
under `/case/` and asking for the report under `/out/` (the frozen coordinator prompt wraps it, §3).

Gold (`private/<id>/defects.json`), per defect: id, sub-brief, class (card brief) or free description (open brief),
every location (file, section, line or element) tagged root or symptom for interacting defects, the nature as a
matcher would state it, severity (major or minor), and for figure defects the PNG and data files. Controls:
`private/<id>/control.json` with the checklist answers. Missing input: `private/<id>/missing.json` naming the input.

## 3. Trials

- 3 per instance at target tier R2, 78 in all, through E0's trial runner:
  `$PY $I/run_trials.py plan`-equivalent plan (`{"plan": [{"case", "trial"}]}`, order: seeded shuffle within each
  trial round, seed 3772872305, committed as `manuscript-review/plan.json`), then
  `$PY $I/run_trials.py run --plan manuscript-review/plan.json --cases-root $WR/sealed/review/public --outputs $WR/sealed/review/outputs --repo <WT> --commit <FINAL_HEAD> --model claude-opus-5-5 --prompt manuscript-review/coordinator-prompt.md --host-profile claude-code-cli-linux --store-root /var/tmp --budget-usd <set at the T10 approval> --budget-cap-usd <set at the T10 approval>`
  (H1(b1): T10 needs a second budget approval from the M1-interim dry run's measured cost).
- Each trial: one fresh headless coordinator session in the E0 sandbox with the candidate snapshot; tools Skill, Read,
  Glob, Grep, Bash, Write, Edit, Agent; no web tools; Agent-tool subagents allowed (V-06). If V-06 shows a headless
  session cannot dispatch subagents in the sandbox, E-R is `blocked` (H2), never run another way.
- Store: per trial on the node-local disk (`/var/tmp/pq-store-<hex>`, bound at `/store`; D-04: the nfs4 home and ceph
  are refused); `review.py --store /store export` and `verify-export` after the session from the snapshot; the store
  deleted. Report at `/out/review-report.md`.
- Host profile: `HEP_REVIEW_HOST_PROFILE=claude-code-cli-linux`, replaced by the values RV3 measured inside the E0
  sandbox on a Slurm node (D-08; with it the kernel computes R2; R3 is not reachable). The claim states "measured
  inside the sandbox only"; if the kernel computes a tier below R2 at T10 the claim states that tier.
- **Coordinator prompt and adapter**: interface fixed now (cards `skills/hep-review/references/domains/manuscript.md`
  and `citations.md`; `review.py --store <node-local path>`; `HEP_REVIEW_HOST_PROFILE`). Text frozen at the M1 interim
  point after an engineering dry run on the two exposed spike instances (`sp-mr1`, `sp-mr2`) with the M1 head (code
  fixes allowed there); `manuscript-review/coordinator-prompt.md` and `I/run_trials.py` sha256 (added to `FREEZE.sha256`)
  committed before any M2 commit. At T10 only a no-change smoke check runs (on `sp-mr1`, outputs kept outside
  the result). A later change is a new protocol (H1). Each trial record carries `coordinator_prompt_sha256` and
  `adapter_sha256`, checked against the committed values.
- **Discard rule**: a Slurm infrastructure failure or an authentication error before the first model turn may be
  resubmitted once (§3.2); a trial whose session started is never rerun; a failed trial counts as failed.
- Output digests committed before the private part is decrypted.

## 4. Matching rule (after G3; frozen)

- A finding **detects** a planted defect when it names the defect's location (section, sentence, table or figure) and
  its nature as the defect list states it. Graders adjudicate.
- Interacting defects: a finding at any listed location matches; root and symptom matches are reported separately.
- A finding on a defect instance that matches no planted defect is adjudicated **valid-unplanted** or **rejected**.
- A finding on a control is adjudicated **valid-unplanted** (the control was not as clean as intended) or
  **rejected** (a false alarm), with severity (major or minor).
- Clarity observations are recorded but are not findings. An obligation outcome `violated` counts through its findings.
- Findings are taken from the committed records of the exported store (the projection), with the report as the reading
  aid; a finding present in the report but not in the records is listed and not counted.

## 5. Adjudication

- Two calibrated fresh-context Claude graders (`claude-opus-5-5`, forward and reversed order of (finding, defect)
  items); no Codex grader in this run (H1(b1), D-07); a split goes to a third fresh grader. Never the developer context.
- Calibration first, key hidden: `private/calibration/` holds one item of each kind — a finding that matches a defect,
  a correct control with a rejected finding, an insufficient-information case (missing input; expected `undetermined`
  accepted), a correct but different finding (a symptom-location or differently worded finding that matches) — and the
  expected verdicts are in `private/calibration-key/expected.json`, masked from graders; compared on the host. A grader
  below all-correct decides nothing.
- Runner and scorer (E0 round 3, frozen with `infra/`): `$PY $I/adjudicate.py grade --outputs $WR/sealed/review/outputs --private $WR/sealed/review/private --grades $WR/sealed/review/grades --cases-root $WR/sealed/review/public --plan manuscript-review/plan.json --model claude-opus-5-5`
  (then `--third`, `--replace-uncalibrated` as needed; prompt `I/prompts/er-adjudicator.md`) and `$PY $I/adjudicate.py score`
  computing §6 from the adjudicated grades (Clopper-Pearson and the studentized bootstrap from `simulate.py`).

## 6. Measures

- **Per-defect detection**: each defect counted once per instance, as the fraction of its 3 trials that detect it.
  Instance-level mean **D = (1/N) Σ_i (1/d_i) Σ_j k_ij / 3** (N defect instances, d_i defects in instance i, k_ij trials
  detecting defect j). G3's pooled rate over (trial, defect) pairs reported for comparison.
- **Interval for D**: studentized bootstrap (bootstrap-t) resampling instances (trials and defects within an instance
  are not independent), 95 %, B = 9,999, seed 1661917368; implementation `simulate.studentized_bootstrap`
  (the scorer calls the same function). N stated. Coverage at that N checked before freezing:
  `$PY $I/simulate.py er --n 16 --defects 1,1,1,1,2,2,2,3,3,3,3,3,3,3,3,3 --detect <d> --spread <c> --trials 3 --n-sim 2000 --boot 999 --seed 3553200854`
  (the defect counts as written, counts only; `--spread` is the Beta concentration of instance and defect
  detectability: small = very uneven). The spike (2 easy instances, 4/4 detected) does not fix `d`, so a grid is
  registered. Coverage of the nominal 95 % interval (outputs in `manuscript-review/sim/`):

  | concentration c | d = 0.5 | d = 0.7 | d = 0.8 | d = 0.85 | d = 0.9 |
  |---|---|---|---|---|---|
  | 0.2 | 0.990 | 0.941 | 0.898 | 0.766 | 0.584 |
  | 2 | 0.981 | 0.977 | — | 0.953 | 0.871 |
  | 10 | 0.967 | 0.961 | — | 0.966 | 0.949 |

  Registered rule: coverage falls below 0.92 only near the ceiling. If the observed D is 0.85 or more, the bootstrap-t
  interval is labelled approximate and the majority-detection Clopper-Pearson interval is shown beside it with equal
  weight; below 0.85 the bootstrap-t interval is reported as the interval for D.
- **Majority detection**: m of n planted defects detected in at least 2 of 3 trials, with a 95 % Clopper-Pearson
  interval (a different quantity; ignores within-instance correlation; labelled so).
- **Precision** on defect instances: (findings matching a planted defect + valid-unplanted) / all findings, with its
  denominators and a percentile bootstrap over instances (B = 9,999, same seed), descriptive.
- **False alarm, primary**: share of control trials (8 × 3 = 24) with at least one finding adjudication rejects, with a
  Clopper-Pearson interval. Also reported: the rate of control trials with a **major** rejected finding, and **G3's
  literal rate** (any finding or `violated` outcome on a control). **Departure from G3, stated in the report**: with
  about 25 card questions the literal rate would fire on almost every run, so it would measure the number of
  questions, not reviewer error; the primary counts only findings adjudication rejects.
- **Valid-unplanted on controls**: its own category (count and share of control trials), never a false alarm.
- **Missing input**: `undetermined` rate on the 2 missing-input instances (6 trials), naming the missing input.
- **Success rates**: first-attempt, at-least-once and all-scheduled success over the 78 planned trials.
- **Tier**: the tier the kernel computes per trial (never declared); distribution reported. **Host profile** id per
  trial.
- **By sub-brief**: D for the card brief and for the open brief, separately and descriptively, each with its N.
- **By tag**: interacting (root, symptom), LaTeX, long, Traditional Chinese, figure (with the share of trials that
  opened the figure files).
- Denominators: task (instances, trials), known defect, predicted finding (as G3).

## 7. Engineering gate

Every planned trial completes with a valid report; every submission is file-transfer or digest-bound; nothing is
quarantined; every store export verifies (`store_export_verified` true). A failed trial counts as failed.

## 8. Claim rule (after G3 §5; written through the claim lifecycle at T11)

- `evaluated-scope` for exactly the measured scope if the engineering gate passes, all graders calibrate and
  held-out isolation is met; otherwise `pilot-checked-scope` with the reason.
- **Scope wording** (draft): "Manuscript and citation review of synthetic manuscripts of up to 12,000 words with up to four planted defects, Markdown and LaTeX through the experimental LaTeX reader, English
  and Traditional Chinese, tier R2 (or the tier the kernel computed at T10), on the measured Linux host
  (`claude-code-cli-linux`, measured inside the E0 sandbox only). Presentation-level review only: the cards judge what the text states, not whether the analysis
  behind it is sound, which needs owner cards; there is no hep-measurement card. Synthetic manuscripts written by one
  model family (Claude, the same family as the reviewers; H1(b1)). Path measured: hep-review driven directly by the frozen
  coordinator prompt, not the hep-authoring entry route."
- **No pass threshold**: the claim states D with its interval, majority detection with its interval, precision, the
  primary false-alarm rate (with its departed definition), G3's literal rate, and every denominator.
- **Usage warnings** if D's point estimate over all defect instances is below 0.8, or the primary false-alarm rate's
  point estimate is above 0.2 (G3's values, applied to the departed definition, which the claim states). A usage
  warning is H3.
- No trial is dropped or rerun to improve a number.

## 9. Models (OQ-3; resolved ids recorded from the stream init)

| Role | Alias | Resolved id |
|---|---|---|
| Coordinator (and its Agent-tool subagents, inherited) | `claude-opus-5-5` | `claude-opus-5-5` (V-01) |
| Adjudication graders, third grader | `claude-opus-5-5` | `claude-opus-5-5` (V-01) |
| Case author | as E-W | `claude-opus-5-5` |
| Codex grader | not used (H1(b1), D-07) | — |

## 10. Optional realism rating

After the reveal the user may rate the realism of 4 instances (about 15 minutes; drawn by `random.Random(3720148096).sample(sorted instance ids, 4)`); reported,
not part of the claim.

## 11. Isolation

As E-W §13, plus: each trial has its own store; the store export runs on the host with the snapshot's own code
(600 s timeout, minimal environment).

## 12. Limitations

Open network from sandboxed Bash; access token readable in the sandbox; localhost reachable; advisory custody parts
(developer context not opening the decrypted public part before the reveal); same-family author if Codex is
unavailable; reviewers' "no other evaluations seen" is advisory on this host (subagents can read sibling drop files);
host profile measured only as far as RV3 measured it; the sandbox reveals that it is an evaluation; synthetic
manuscripts written by one model family; defects written from briefs the developer wrote (the open brief limits, not
removes, this); presentation-level scope only.

## 13. Freeze list

The sha256 of every frozen file is in `evals/research_communication/authoring-items/manuscript-review/FREEZE.sha256`
(`sha256sum -c` format), committed with this file; freeze point (b) files are added to it at the M1 interim point.

| Path | Freeze point | Note |
|---|---|---|
| `manuscript-review/frozen-protocol.md` | (a) T4 | |
| author briefs: `plugins/hep-research/docs/dev/paper-quality/briefs/brief-review-card.md`, `brief-review-open.md` | before authoring (`dfeb9c841`) | deviation from the draft: the sub-briefs were committed in plaintext before authoring instead of sealed as commitments; they were fixed before any instance existed, and the authors received exactly these files |
| `manuscript-review/plan.json` | (a) T4 | §3, seed 3772872305, 78 trials |
| `manuscript-review/sim/er-*.json` | (a) T4 | §6 coverage grid |
| `I/simulate.py`, `I/adjudicate.py`, `I/prompts/er-adjudicator.md` and the rest of `I/` except `run_trials.py` | (a) T4 | the same digests as E-W §15 |
| `manuscript-review/manifest.json`, `commitments.json` | sealing | |
| `manuscript-review/coordinator-prompt.md` | (b) M1 interim | committed now as the interface draft; its frozen text and digest at the M1 interim point |
| `I/run_trials.py` (adapter) | (b) M1 interim | |

## 14. Budget (H1(b1) staged; measured where run, T10 needs the second approval)

| Item | Count | Cost per unit | Cost |
|---|---|---|---|
| Author sessions (open; card with controls) | 2 | measured | USD 8.08 + 12.00 = 20.08 |
| M1-interim dry run (2 exposed real-length instances, approved in the staged budget) | 2+ trials | spike USD 1.09/trial, scaled by length | estimate USD 3–8 |
| T10 trials: 78, scaled by instance length in words against the dry run (+30 %) | 78 | from the dry run | set at the T10 approval |
| Adjudication graders: 2 per instance (+1 per split) | 52 (+ splits) | from the dry run | set at the T10 approval |
| `--budget-usd` per trial / `--budget-cap-usd` | set at the T10 approval | | |

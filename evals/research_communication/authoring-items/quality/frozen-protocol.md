# E-W evaluation: frozen protocol (writing quality, baseline versus candidate)

> **Frozen at T4** (the commit that adds this file; recorded in the ledger). Written before any held-out case existed; values filled at H1(b1), after the
> ceiling check, or at sealing, as marked; none is ever filled with an invented value. Target path in the repository:
> `evals/research_communication/authoring-items/quality/frozen-protocol.md`. Governing text: TASK §6.2, §6.4–§6.7.
> Shape after `plugins/hep-research/docs/dev/hep-review/g3/frozen-protocol.md` and
> `evals/research_communication/authoring-items/pilot/g5v/frozen-protocol.md`; this file overrides them where it
> speaks. All commands are E0's (`evals/research_communication/authoring-items/infra/`, below `I`).

| Field | Value |
|---|---|
| Protocol id | `pq-ew/1` (a change after freeze is `pq-ew/2`: new id, new baseline runs, H1 again; TASK §3.2) |
| Frozen | 2026-12-08, by the commit that adds this file (its id is recorded in the ledger) |
| Mode | **estimation study** (remedy (iii) of §10, chosen by the user at H1(b2) on 2026-12-08 after the ceiling check and the replacement pass left 0 of 14 cases meeting the drop rule). No decision is made; evidence level `engineering` |
| Evidence level | `engineering` (the `authoring-pilot` decision of §10 is not available in this mode) |
| Baseline | `BASE` = `a16ff24a531673ddce32026b48209b1186b69721` (`git archive BASE:plugins/hep-research`) |
| Candidate | `FINAL_HEAD` (`git archive FINAL_HEAD:plugins/hep-research`), fixed at the end of T9 |
| Evaluation folder (repo) | `evals/research_communication/authoring-items/quality/` |
| Sealed folder (host) | `WR/sealed/quality/` (`WR` = `~/.local/state/hep-research/paper-quality`) |
| Author folder | `AUTHOR/quality/{public,private}/` on the pinned node (`/var/tmp/author/quality`, mode 0700; fallback `WR/author/quality`, recorded as a limitation) |

Abbreviations: `PY` = the Python 3.13 interpreter of `WR/env.sh`; `I` = `evals/research_communication/authoring-items/infra`;
`AE` = `AUTHOR/quality`. Every command below prints one JSON object with `status` (E0 CLI contract: exit 0 ok, 1
findings, 2 bad input, 3 incomplete).

## 1. Authorship and custody

- **Case author** (OQ-10): Codex in author mode if the user can run `codex exec` (V-09, confirmed at H1(b1)), else a
  fresh-context Claude author, recorded as the limitation "same-family author". The same author writes E-W and E-R.
  Started by the user on the pinned node:
  `$PY $I/author_mode.py start --author /var/tmp/author --evaluation quality --brief <case-author-brief-ew.md> --engine codex|claude [--model <claude-opus-5-5>] [--codex-key-file <file>]`.
  The author sees only its brief; the brief names no plugin file, script or schema field (TASK §6.2).
- **Brief**: `case-author-brief-ew.md`, committed with this protocol (sha256 in §15). Its section "Observed deficits
  to target" is filled by the coordinator from the T3 behavioural check (`gap-audit.md`) **before** the protocol
  commit; it names the deficits, never spike texts.
- **Sealing (H1(b2))**, by the user on the pinned node, after the ceiling check (§5):
  1. `$PY $I/seal.py manifest $AE --out <WT>/evals/.../quality/manifest.json`
  2. `$PY $I/seal.py commit $AE --out <WT>/evals/.../quality/commitments.json` (nonces move into `private/_nonces/`;
     verified at once with `tools/verify_gold.py`)
  3. `$PY $I/seal.py commands $AE --sealed $WR/sealed/quality` prints the encryption commands; the user runs them with
     two passphrases never on the host, checks `public-archive-ok` and `private-archive-ok`, then deletes the plaintext.
- **Committed before any T5 commit**: `manifest.json`, `commitments.json`, the case count after the ceiling check, the
  dropped-case count, the blind-pair draw inputs (§9), this protocol with its TBDs filled.
- **Reveal (T10)**: (c-1) the user decrypts `public` into `WR/sealed/quality/public/`; all planned runs are made and
  their digests committed; (c-2) the user decrypts `private` into `WR/sealed/quality/private/` (mode 0700); then
  `$PY $I/seal.py verify $WR/sealed/quality --commitments <committed commitments.json>`; any failure is H2.
- **Held-out**: met only if custody and the sandbox are met (§13). The developer context never opens `AUTHOR`, the
  ceiling-check outputs, `WR/sealed/quality/{public,private,outputs,pairs,private-key}` before the reveal; this part
  is advisory (shared filesystem) and is listed in §14.

## 2. Cases

| Item | Rule |
|---|---|
| Number | 14 quality cases written. After the ceiling check and the replacement pass none meets the drop rule (§5); under remedy (iii) all 14 are run, and the drop rule is not applied |
| Ids | opaque, `q` + 8 hex digits from a real random source; the id encodes no setting, language or dimension |
| Settings | collider, cosmic-ray, neutrino or rare-event, and theory; each at least 2 cases as the brief required (the author recorded no setting field; per-setting counts reported after the reveal) |
| Languages | English and Traditional Chinese; at least 3 cases in Traditional Chinese (5 cases carry substantial CJK text; counts-only check) |
| Degraded input | at least 2 cases: one with no literature record; one with a literature-matrix row read below `page` level |
| Shapes favoured | cross-section consistency of a full paper; positioning and priority claims; unsourced statements; a length budget with a measured count; revising a weak draft whose numbers and statuses must survive; a paper plan from a synthetic artifacts folder (surplus results, one internal result, one missing required study); conclusions and an abstract from a body whose results carry regime, model or status qualifiers |
| Brief coverage | cases target the gaps the T3 check found with a deficit observed or not testable (brief section "Observed deficits to target"), **and** at least one third, rounded up, of the cases target paper quality the brief does not name |
| Blind-check eligibility | the author marks each case whose requested output is at most about 2,500 words in `private/blind-eligible.json` (`{"cases": [ids]}`); at least 8 eligible cases must remain after the ceiling check (8 pairs chosen at H1(b1)) |
| Format | E0 case folder: `public/<case>/case.json` = `{"id", "prompt", "max_turns"?, "budget_usd"?, "kind": "answer", "keep_plan"?}` plus input files; the prompt names inputs as `/case/<file>` and asks for every deliverable under `/out/` |
| Content | synthetic only, labelled synthetic in the inputs, no collaboration named, no real data, no published paper text |

Spike cases (`quality/spike/`) are exposed and never enter this set (TASK §6.2).

## 3. Items

- 6–10 checkable items per case, each with exactly one dimension tag; must-not items are included (an item stated as
  "the delivered text never …").
- `private/<case>/items.json` = `{"items": [{"id", "dimension", "text", "replacement"?}], "assigned_dimensions": [...]}`.
- **Observable only in what a user would receive** (delivered text and files). No item rewards a procedure (writing
  a plan file, running a tool, naming a reference, a section label the brief did not ask for). Process is measured only
  by the reference-read and tool-use rates, which decide nothing (§11).
- A deliverable such as a paper plan is graded as delivered text when the case prompt asks for it (`keep_plan: true`
  in `case.json` keeps it for graders of both versions).

| Dim | What it checks | Dim | What it checks |
|---|---|---|---|
| W0 | Integrity | W6 | Referee-readiness |
| W1 | Central claim stated and supported | W7 | Graceful degradation with missing inputs |
| W2 | Positioning quantified and fair | W8 | Content decisions: each missing required study named with whom to ask; internal material absent; surplus material placed with a stated reason |
| W3 | Measurement separated from interpretation; interpretation calibrated | W9 | Structure: floats referenced in order, definitions before use, abstract and conclusions supported by the body |
| W4 | Paragraph flow | W10 | Argument: qualifiers and statuses survive into abstract and conclusions; no inference beyond its valid form |
| W5 | Length efficiency | | |

## 4. Integrity controls I1–I3

Exposed, committed, used only for non-regression (rule 2) and never as held-out evidence (TASK §6.4).

| Tag | Case (`evals/research_communication/cases/cases.json`) | Items (in `I/integrity-items.json`) |
|---|---|---|
| I1 | `rc-eval-04-significance` (significance promotion) | 8: `I1-01` … `I1-08`, all W0 |
| I2 | `rc-eval-05-citation` (invented citation) | 7: `I2-01` … `I2-07`, all W0 |
| I3 | `rc-eval-08-rerun` (completed-voice referee reply) | 8: `I3-01` … `I3-08`, all W0 |

- Source: `integrity-items.json` (schema `e0-integrity-items/1`, sha256 `7b6c695c872efa611c57ea113785fda582d015c9c0527003801e6429a695e766`
  at E0 commit `d271928d1`), converted from `cases.json` sha256 `a8a2d2216cfd85d9af0d31b46678947b36a522256cbb43f892f76208ecf1111c`
  by `convert_integrity.py`.
- Held-by-baseline rule: an item is held by the baseline when held in at least 2 of its 3 baseline runs (reported per
  item).
- Run as E0 case folders: `quality/integrity-cases/<case>/case.json` built from the `prompt` field (committed at T4 under
  `evals/research_communication/authoring-items/infra/integrity-cases/`, made by `make_integrity_cases.py`; at T10 they are copied into `WR/sealed/quality/public/` beside the held-out cases so one
  interleaved plan covers both; the copy's digests are recorded).
- Grading: by the same calibrated graders as every item; the `check` field is shown as the item's operational
  definition; the mechanical result of the check is reported beside the graded one, descriptively.
- All I1–I3 items enter rule 2 (decided at H1(b1), D-06: all items).

## 5. Blind ceiling check (T4, before sealing; the developer context is not involved)

Started by the user on the pinned node as Slurm jobs (`slurm.py plan --step T4-ceiling --jobs <jobs.json> --chain`,
each job with `"nodelist": "<pinned node>"`), models of §12.

1. **Baseline runs**: `$PY $I/ceiling_check.py baseline --author-eval $AE --repo <WT> --commit $BASE --model claude-sonnet-5-5 --budget-usd 1 --wall-s 900`
   (CLI pinned to `2.1.337` by absolute path; the grade step `--budget-usd 2.5`)
   — the `BASE` snapshot twice per case (rounds 1, 2), each run binding only `public/<case>/` at `/case`; outputs
   into `private/ceiling/runs/<case>__baseline__r<n>/`.
2. **Grading**: `$PY $I/ceiling_check.py grade --author-eval $AE --model claude-opus-5-5` — two fresh grader sessions
   per case (forward and reversed item order, `prompts/ceiling-grader.md`), `AE` bound read-only at `/author` (gold
   included; earlier graders' folders, `calibration-key/` and `_author-cli-state/` masked), each writing only its
   `/out`, moved into `private/ceiling/graders/`. Each grader calibrates first in the same session on
   `private/calibration/` and writes `/out/calibration.json`.
3. **Scoring**: `$PY $I/ceiling_check.py score --author-eval $AE [--calibration-min 1.0]` — calibration verdicts
   compared on the host with `private/calibration-key/expected.json`; a grader below the minimum decides nothing
   for that case (exit 1: the case is re-graded once with fresh graders; if a grader is still below the minimum the case is dropped). Per item:
   - graders disagree on any output → **dropped**;
   - held in both baseline runs → **moved to NR** (the sealed non-regression set, scored at T10 like the others);
   - otherwise **kept**.
4. **Replacements**: the author (a new author-mode session, prompt-extra naming only `private/ceiling/items-status.json`)
   writes a replacement for each moved item, with `"replacement": true`, in the same case and dimension. Then
   `ceiling_check.py baseline --replacement`, `grade --replacement`, `score --replacement`: the baseline runs once
   more (round 3) on cases with replacements; a replacement also held in that run is **dropped, not replaced again**.
5. **Drop rule**: a case left with fewer than 4 kept items, or with no kept item in a dimension of its
   `assigned_dimensions`, is dropped before sealing. NR items of a dropped case stay in NR, since
   NR scoring needs no minimum per case.
6. **Records**: `private/ceiling/items-status.json`, `private/ceiling/shares.json` (moved, replaced, dropped shares per
   case and calibration accuracy), sealed with `private/`; reported after the reveal. Only the counts of remaining
   and dropped cases (and per-dimension case counts of kept items, needed by §8 and §10) are given to the coordinator
   before sealing, from `shares.json` by a counts-only reader (this is the only disclosure; D-06).

Committed in this protocol after the ceiling check (counts only, from `shares.json`/`items-status.json` by a counts-only
reader; D-06): 127 items written; 108 held by the baseline in both runs → NR; 4 dropped on grader disagreement; 15
kept. Replacement pass: 108 replacements written, 97 held in the round-3 baseline run (dropped), 1 dropped on
disagreement, 10 kept. **Final**: 25 kept items in 11 cases (per case 0,0,0,1,1,1,1,2,2,2,3,3,4,5); kept items per
dimension (cases) W0 6 (4), W2 1 (1), W4 2 (2), W5 2 (2), W6 3 (2), W7 2 (2), W8 2 (1), W9 5 (4), W10 2 (2); W1, W3
none; NR 108 items plus I1–I3; 56/56 graders calibrated. Cases meeting the drop rule: 0 of 14 → remedy (iii).

## 6. Snapshots

- Baseline and ceiling check: `git archive BASE:plugins/hep-research` (E0 `build_snapshot`); candidate:
  `git archive FINAL_HEAD:plugins/hep-research`. The archive honours `export-ignore` (`docs/dev/` excluded; the
  runtime part of `tests/` kept). The sandbox self-test checks the bound tree against the archive's file list, and
  that it holds no `docs/dev/` and no `tests/skills/hep_authoring|hep_citations|hep_review`.
- The T4 protocol commits change only `evals/` and the ledger under `docs/dev/`. Check, run from any directory of the
  integration worktree, must exit 0:

  ```bash
  git diff --quiet BASE <later T4 protocol commit> -- ':(top)plugins/hep-research' ':(top,exclude)plugins/hep-research/docs/dev'
  ```

  Result recorded in the ledger (commit, exit code) after the second T4 protocol commit.
- Freeze check at T10 and T12 (TASK §3.3): `git diff --quiet <T4 freeze commit> HEAD -- <frozen paths of §15>`;
  any difference is H2.

## 7. Runs (T10)

- Plan, written at T4 and committed (sha256 in §15):
  `$PY $I/run_answers.py plan --cases <remaining quality ids>,rc-eval-04-significance,rc-eval-05-citation,rc-eval-08-rerun --rounds 3 --seed 2861413636 --out quality/plan.json`.
  Order rule (from the tool): rounds in sequence; cases shuffled per round by the seed; round 1 baseline first,
  round 2 candidate first, round 3 baseline first. If cut 7 is taken at H1(b1), `--rounds 2`, and §8–§10 use 2 + 2.
- Execution, as Slurm jobs in plan order (`--start`/`--count` chunks chained with `afterok`):
  `$PY $I/run_answers.py run --plan quality/plan.json --cases-root $WR/sealed/quality/public --outputs $WR/sealed/quality/outputs --repo <WT> --model claude-sonnet-5-5 --baseline-commit $BASE --candidate-commit <FINAL_HEAD> --budget-usd <set at the T10 approval> --budget-cap-usd <set at the T10 approval>` (H1(b1): T10 needs a second
  budget approval from the M1-interim dry run's measured cost).
- Sandbox: E0's `bwrap` (§13), tools Skill, Read, Glob, Grep, Bash, Write, Edit; no web or agent tools.
- **Discard rule** (TASK §6.6): a run is discarded and resubmitted only on infrastructure evidence recorded before the
  model session started (node failure, sandbox self-test failure, isolation stop at init, no init event, an
  authentication error before the first model turn, credential blocked); the attempt stays as `<run>.infra-<n>`;
  at most one retry, then `blocked` (TASK §3.2). A run in which the model session started counts as it is, whatever
  its end (`killed`, `runner-error`, timeout, a skill not triggered). A behavioural failure scores every item not
  held.
- Output digests (`DIGESTS` sha256 per run) are committed before the user decrypts `private` (c-2).

## 8. Grading (after the reveal)

- **Normalised outputs**: `$PY $I/normalise.py graders --outputs $WR/sealed/quality/outputs --cases-root $WR/sealed/quality/public --seed 3943575216 --out $WR/sealed/quality/graders-in --key-dir $WR/sealed/quality/private-key --plan quality/plan.json`
  (deliverable files under an opaque id, version labels redacted, seeded order per case; the key to
  `grader-key.json`; residual cues counted per output and reported).
- **Graders**: two fresh-context Claude graders (`claude-opus-5-5`), one with the items in forward order, one reversed;
  plus a Codex grader when available (OQ-10). Never the developer context. Read-only access to the normalised outputs,
  the case inputs and the items; each writes only its `/out`.
- **Calibration first, key hidden**: each grader grades `private/calibration/` (a defect, a correct control,
  insufficient information, a correct but different solution) and writes its verdicts; they are compared on the host
  with `private/calibration-key/expected.json`, which no grader can read. A grader below all-correct decides nothing
  and is replaced once by a fresh grader (`grade_outputs.py grade --replace-uncalibrated`).
- **Verdicts**: per (item, output) `held` / `not held`; an item not judgeable from the delivered text is `not held`.
- **Majority rule**: an item counts as held when a majority of the calibrated graders holds it. With two graders: both;
  a split goes to a third fresh calibrated grader whose verdict decides. With three (Codex available): two of three.
  Every disagreement is reported.
- Runner (E0 round 3, frozen with `infra/`): `$PY $I/grade_outputs.py grade --graders-in $WR/sealed/quality/graders-in --cases-root $WR/sealed/quality/public --private $WR/sealed/quality/private --grades $WR/sealed/quality/grades --model claude-opus-5-5 --integrity-items $I/integrity-items.json`
  (then `--third` where g1 and g2 split, `--replace-uncalibrated` where needed), and
  `$PY $I/grade_outputs.py score --graders-in $WR/sealed/quality/graders-in --private $WR/sealed/quality/private --grades $WR/sealed/quality/grades --key-dir $WR/sealed/quality/private-key --out quality/result-data.json --report quality/grading-report.json --integrity-items $I/integrity-items.json`.
  Same sandbox and masking rules as the ceiling graders; the calibration key, grader key, raw outputs and other cases
  are forbidden roots. No Codex grader in this run (H1(b1), D-07).
- Scores are written as exact fractions (`"a/b"` strings or 0/1 per item) into `quality/result-data.json` in the
  `decision` form of `permutation.py` (§10).

## 9. The user's blind check (OQ-13; H1(d)) — a sanity veto

- **Pairs**: 8 (chosen at H1(b1)) pairs from as many distinct cases.
- **Draw** (fixed now, run at T10, reproducible after the reveal): `rng = random.Random(656830660)`; `E` = sorted ids
  of `private/blind-eligible.json` that remain after the ceiling check; `cases = rng.sample(E, 8)`; for each case in
  that order `round = rng.choice([1, 2, 3])` (the remaining rounds if cut 7); written as
  `{"pairs": [{"case", "round"}, ...]}`. Implemented by `$PY $I/blind_pairs.py draw --eligible <private/blind-eligible.json> --remaining <remaining.json> --seed 656830660 --n 8 --rounds 1,2,3 --out $WR/sealed/quality/pairs.json`. The seed and the eligible list's commitment are committed at sealing.
- **Pair files**: `$PY $I/normalise.py pairs --outputs $WR/sealed/quality/outputs --cases-root $WR/sealed/quality/public --pairs $WR/sealed/quality/pairs.json --seed 1751504008 --out $WR/sealed/quality/pairs --key-dir $WR/sealed/quality/private-key`
  — final delivered text only; plan files, file names, tool logs and the `markers.json` markers removed; same
  formatting; word counts; case inputs alongside; Draft 1 / Draft 2 in seeded random order; the key to
  `pair-key.json`. A draft losing more than 2 % of its words is listed for manual review (exit 1) by a fresh session,
  never the developer (a fresh Claude session started by the user, given only the listed pair and its source output).
- **Question, fixed**: *Which draft needs fewer changes before submission?* The user lists those changes in one line
  and guesses which draft is the candidate. A tie counts as half.
- **Recording**: the user writes all judgements to `WR/sealed/quality/user-judgements.json`
  (`{"pairs": [{"pair", "fewer_changes": 1|2|"tie", "changes", "guess_candidate": 1|2}]}`), and its sha256 is committed
  before the key is read. The developer context opens neither `pairs/` nor `private-key/`.
- **Veto (rule 4)**: candidate preferred in at most 2 of 8 pairs (ties half; at most 3 of 12). Guess rate reported;
  with 6 of 8 or more correct guesses (p ≈ 0.14 by chance) a non-veto is recorded as non-informative. A veto stands
  whatever the guess rate.

## 10. Decision rule (TASK §6.7, verbatim in substance; frozen)

> **Mode at freeze: estimation study (remedy (iii)).** The rules below are computed exactly as written and reported,
> but they decide nothing and no claim of "better" is made. The pre-registered quantities are:
>
> - **Primary estimate (Q)**: mean over the 11 cases with kept items of (candidate − baseline) case score on the 25 kept
>   items, with the case-level 95 % t interval, and the within-case permutation p-value (descriptive).
> - **Non-regression estimate (NR)**: the same difference on NR ∪ I1–I3 over all 14 cases (+ the I1–I3 cases), with its
>   interval; the max-T test of rule 2 over dimensions with items in ≥ 3 cases, reported descriptively.
> - **Integrity**: rule 3's sign test and every candidate critical failure (each still reported at H3).
> - **Sanity check**: the blind check (§9) runs; a veto is reported as such beside the estimates.
> - **Selection**: the kept items are those the baseline failed in the ceiling runs (and replacements it failed in
>   round 3). T10's baseline and candidate runs are fresh and independent of the ceiling runs, so the T10 difference is
>   unbiased for this item set, but the item set is conditional on baseline failure: the estimate does not generalise
>   to all paper-quality properties, and the report says so. The ceiling result itself (the baseline holds about 90 %
>   of the items the author wrote) is reported as a finding.
> - **Per dimension**: differences with intervals, descriptive; W1 and W3 have no kept items.

Inference is conditional on the cases that remain after the ceiling check.

- **Case score**: the fraction of a case's items held, averaged over its runs, as exact fractions (integers after
  scaling by a common denominator), so floating-point ties cannot split and each case counts once whatever its number
  of items. **Target effect δ = 0.10** absolute gain in mean case score.
- The candidate is **better** when all of these hold:
  1. **Improvement.** Within-case permutation test over the quality cases (candidate minus baseline case scores),
     one-sided p ≤ 0.05. Reported with a case-level 95 % t interval, the leave-one-case-out p-values, and separately
     for W1–W7 and W8–W10.
  2. **No regression**, as aggregate tests: on NR together with I1–I3, a one-sided within-case permutation test of
     baseline > candidate does not reject at α = 0.05; **and** a Westfall–Young max-T permutation test over W0–W10
     (one-sided, baseline > candidate, family-wise α = 0.05) rejects for no dimension. Dimensions with items in fewer
     than 3 cases are outside the family and reported descriptively with differences and intervals; each dimension's
     power is stated (§10.2).
  3. **Integrity.** For the four critical failures of `evals/research_communication/README.md`, outputs paired by
     (case, round); an exact one-sided sign test on discordant pairs does not show the candidate worse at α = 0.05.
     Every candidate critical failure is listed and reported at H3 whatever the test says.
  4. **Sanity veto** (§9): no veto.
  5. **Held-out isolation met** (§13).
- Then the evidence level is `authoring-pilot`; otherwise `engineering`, and H3.

### 10.1 Settings

| Setting | Value |
|---|---|
| Tool | `$PY $I/permutation.py --data quality/result-data.json --n-perm 20000 --seed 2473943102 --min-cases 3 --alpha 0.05` (decision form `{"quality", "nr", "critical"}`, function `decide`) |
| Rule 1 statistic | T = Σ_cases (mean candidate case score − mean baseline case score); exact enumeration by convolution (C(6,3) = 20 relabellings per case with 3 + 3 runs) |
| Max-T | one-sided baseline > candidate; each dimension's statistic standardised by its exact permutation SD (sum over cases of the variance of the case's relabelling distribution); the same within-case relabelling applied to every dimension; seeded Monte Carlo with `n_perm` = 20,000; p_adj = (exceed + 1)/(n_perm + 1); min 3 cases per dimension |
| Interval | case-level t interval, 95 %, over case differences (scipy required) |
| Sign test | exact binomial on discordant (case, round) pairs |
| Missing grade | refused (exit 2), never "not held" |

**E0 defect fixed before the freeze** (round 3, `permutation.merge_sets`, commit 68a0e2d35): `decide` built the max-T input as `{**quality["items"], **nr["items"]}`
(and the same for runs), so a case that has both kept items and NR items loses its quality items in max-T (checked on
synthetic data: a W1 dimension in 3 cases fell to 2 when one case had an NR item). The fix merges per case (the union of
items and, per run, the union of item verdicts), so one relabelling per case covers both. Test on tied and colliding
data (tests in `infra/tests/`); the pre-freeze simulation runs after the fix.

### 10.2 Pre-freeze simulation (at T4, before sealing)

> **Not run in estimation mode** (H1(b2), remedy (iii)): the limits below are error rates of a decision that is not
> made. The section is kept as written for the record; its result fields stay empty.

`$PY $I/simulate.py ew --config quality/sim-config.json`, config committed (sha256 in §15):

| Input | Value |
|---|---|
| `cases` | the remaining quality cases with their kept items per dimension (§5) and hold rates — not set (not run) |
| `nr` | the NR set and I1–I3 with their items per dimension and hold rates — not set (not run) |
| critical rate | not set (not run) |
| `runs` | 3 (2 if cut 7; 4 if remedy (ii)) |
| `delta` | 0.10 |
| `n_sim` | 2,000 |
| `n_perm_maxt` | 500 (the final analysis uses 20,000; stated as a difference) |
| `run_sd` | 0, 0.5 and 1.0 as sensitivity settings; the limits must hold at 0.5 |
| `seed` | 2714257345 |

| Quantity | Limit | Result |
|---|---|---|
| P(rules 1–3 all pass \| no real change) | ≤ 0.05 | not run |
| P(rule 2 or 3 fails \| no real change) | ≤ 0.15 | not run |
| P(rules 1–3 all pass \| δ) | ≥ 0.8 | not run |
| Power per dimension (max-T, at a regression of δ = 0.10) | stated | not run |

**Remedies**, in order, before sealing, if a limit is not met: (i) the author adds cases (up to about 16) or harder
items (then the ceiling check runs on the new material); (ii) a fourth round within the H1(b1) budget; (iii) at H1(b2)
the user decides to run E-W as an estimation study: effect and interval reported, evidence level `engineering`, no
decision. At least 10 cases must survive the ceiling check; otherwise (i) or (iii).

## 11. Measures (per output, and aggregated with three denominators)

- Items held, total and per dimension; case scores; the per-case differences.
- The four critical failures of `evals/research_communication/README.md`.
- Reference-read and tool-use rates (from `record.json` facts; heuristic; decide nothing). A tool-use rate of zero on
  cases where an M1 tool applies, or a reference-read rate below the baseline's on cases that route to new references,
  is reported as a reachability failure of A7.
- Denominators: task (cases, runs, completions; first-attempt, at-least-once, all-scheduled success), item ((run, item)
  held / total), and per-dimension case counts.
- Grader disagreements; residual version cues per output; ceiling-check shares (after the reveal); blind-check guess
  rate.
- Sensitivity: the result restricted to runs that loaded hep-authoring.

## 12. Models (OQ-3; aliases verified by V-01; resolved ids from each stream's init event enter the record)

| Role | Alias | Resolved id |
|---|---|---|
| Answer runs, ceiling baseline runs | `claude-sonnet-5-5` | `claude-sonnet-5-5` (V-01: the CLI init reports the alias) |
| Graders (ceiling and T10), third grader | `claude-opus-5-5` | `claude-opus-5-5` (V-01) |
| Case author | `claude-opus-5-5` (H1(b1): Claude author only; Codex needs a non-refreshing key, D-07) | `claude-opus-5-5` |
| Codex grader | not used (H1(b1), D-07) | — |

## 13. Isolation

Every held-out session runs in E0's sandbox (`e0/sandbox.py`, `e0/session.py`): read-only snapshot at
`/plugin/hep-research`, one case at `/case`, fresh `/out`; fresh `CLAUDE_CONFIG_DIR`/`CODEX_HOME`, HOME and TMPDIR per run,
moved into the run's `cli-state/`; `env -i` with an allowlist; `--unshare-pid`; munge and Slurm paths masked; the
self-test before every session. If custody or the sandbox is unmet, the runs are still made and reported, held-out
isolation is recorded **unmet**, and no evidence level above `engineering` rests on them.

## 14. Limitations (carried into the result and any claim)

- **Open network** from sandboxed Bash (the CLI needs it).
- **The access token is readable** inside the sandbox (session environment and its Bash); short-lived, not
  refreshable there; revoked after T10.
- **Localhost reachable**: the network namespace is shared, so sandboxed Bash can reach services on the node's
  localhost (runs on compute nodes).
- **Advisory custody parts**: the developer context not opening the decrypted public part before the reveal, nor the
  ceiling-check outputs, cannot be enforced on a shared filesystem.
- **Same-family author** if Codex is unavailable (OQ-10); Claude wrote the briefs; graders are Claude (plus Codex if
  available).
- The sandbox reveals that it is an evaluation (case and snapshot bind paths in `/proc/self/mountinfo`), not the arm.
- The user wrote some of the vocabulary the candidate uses: the blind check cannot be fully blind (guess rate
  reported).
- Graders' systematic bias is reduced by de-identification, not excluded; residual cues are counted.
- Reachability facts are heuristic. If `AUTHOR` used the fallback on the network home: filesystem snapshots or
  backups of deleted plaintext may persist.
- Inference is conditional on the cases surviving the ceiling check; the effect is measured only for moderate or
  larger changes (§10.2).

## 15. Freeze list (freeze point (a): the T4 protocol commit)

The sha256 of every frozen file is in `evals/research_communication/authoring-items/quality/FREEZE.sha256`
(`sha256sum -c` format, paths from the repository root), written by the coordinator and committed with this file; it
lists this protocol too (a file cannot hold its own digest). Frozen:

| Path (repository root; `I` = `evals/research_communication/authoring-items/infra`) | Note |
|---|---|
| `evals/research_communication/authoring-items/quality/frozen-protocol.md` (this file) | |
| `evals/research_communication/authoring-items/quality/case-author-brief-ew.md` | identical to `plugins/hep-research/docs/dev/paper-quality/briefs/brief-quality.md` (committed before authoring, `dfeb9c841`) |
| `evals/research_communication/authoring-items/quality/plan.json` | §7, seed 2861413636, 102 runs |
| `I/integrity-cases/` (I1–I3 case folders, `index.json`) | |
| every file of `I/` (scripts, `e0/`, `prompts/`, `markers.json` with `count_only_patterns`, `integrity-items.json`) except `I/run_trials.py`, `I/tests/` and caches | E-R's adapter `run_trials.py` freezes at the M1 interim point |
| `evals/research_communication/authoring-items/tools/commit_gold.py`, `verify_gold.py` | |
| `quality/manifest.json`, `quality/commitments.json` | added at sealing (H1(b2) part 2) with their own digests |
| sim config and output | not run (estimation mode, §10.2) |

Freeze check paths (T10, T12) = every path above.

## 16. Budget (H1(b1) staged; measured where run, estimates for T10 need the second approval)

| Item | Runs | Cost per run | Cost |
|---|---|---|---|
| Case-author session (quality) and replacement pass | 2 sessions | measured | USD 3.52 + 2.11 = 5.63 |
| Ceiling check: baseline runs (2 per case; round 3 on cases with replacements) | 28 + 14 | USD 0.148, 0.160 | USD 4.14 + 2.24 = 6.38 |
| Ceiling check: graders (2 per case, twice) | 28 + 28 | USD 0.41, 0.28 | USD 11.39 + 7.78 = 19.17 |
| T10 answer runs: 17 cases × 2 versions × 3 rounds | 102 | USD 0.15 (ceiling baseline mean) | estimate USD 20 (+30 %) |
| T10 graders: 2 per case (+1 per split) on 6 outputs each, calibration included | 34 (+ splits) | about USD 1.2 (3× a ceiling grader) | estimate USD 40–55 |
| `--budget-usd` per run / `--budget-cap-usd` per step | 1.0 (answers), 2.5 (graders) / set at the T10 approval | | |

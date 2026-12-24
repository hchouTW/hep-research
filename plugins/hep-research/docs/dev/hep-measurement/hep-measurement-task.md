# hep-measurement strengthening: task

| Field | Content |
| --- | --- |
| Document type | **Task document for Claude, in one file.** Part A says how to carry out the work on your own. Part B says what to build and why. The Appendix B, "Review history" records how both were reviewed and is not normative |
| Version | Package of 2026-12-07, last revised 2026-12-24. Decisions D1–D3 adopted by the author on 2026-12-07, and the split of data/MC correction factors with hep-detector (D2, "Correction factors") on 2026-12-22; the task runs on Linux under Slurm in isolated worktrees (author, 2026-12-22). The review history is in the Appendix B, "Review history" |
| Applies to | hep-research `main` at `a68f200b` (release 0.83.0, 2026-12-22; the hep-statistics strengthening task merged in 0.81.0–0.83.0), `CONTRACTS_VERSION` 3.36.0, `CORE_VERSION` 2.5.0, effect `catalog_version` 1.1.0. Work starts only after the hep-detector measurement-practice task has merged into `main` (Section A2, P1); the baseline is then re-recorded on the `main` of that day |
| Status | Ready for execution. Part B changes only by the author's decision (Section A9, item 1). Open questions OQ-1 to OQ-10 (after Part A) have defaults that apply unless the author answers otherwise before T0 |
| Hard requirement | **The task runs on Linux under Slurm, and all work runs in isolated git worktrees** (Sections A3 and A4): one integration worktree and one worktree per work package, never the main checkout. Work done outside a worktree, or a job not tied to a worktree and commit, does not count toward any gate. Test suites, snapshots and studies run as Slurm jobs on compute nodes, each in its own detached run worktree at one commit; only the static checks and short test selections run on a login node (Section A4) |
| Paths | Plugin paths are relative to the plugin root (`plugins/hep-research/` of the repository); `evals/` is at the repository root. "Part B, §X" names a section heading of Part B; "Section An" is a section of this file |


---

## How to use this document

Contents: Part A — Execution protocol (A1–A10, open questions, reading guide); Part B — Specification; References; Appendix A — Beam-test gaps E–I; Appendix B — Review history.

- **Part A (Sections A1–A10)** is the execution protocol. Follow it literally. In order: role and skills (A1), preconditions (A2), worktrees (A3), Linux and Slurm (A4), the state file (A5), the steps T0–T10 (A6), the loop for each work package (A7), the gates (A8), when to stop (A9), reporting (A10).
- **Part B** is the specification. Its "Requirements per gap" table, item sections, "Decisions (adopted 2026-12-07)", "Scope and work packages", "Constraints from existing rules" and "Order" are normative. Appendix A (beam-test gaps E–I) is analysis only: that work belongs to the hep-detector measurement-practice task (D2). Appendix B (review history) is not normative.
- When Part A and Part B seem to disagree, Part B decides **what** is built and judged; Part A decides **how** the work is carried out. If the disagreement is real, stop and report it (Section A9, item 5).
- Repository facts in Part B were checked at `a16ff24` and re-checked at `1a295dc`, `bf9f6f7c` and `a68f200b`. Re-check each one you rely on against the baseline commit (T1, step 6) before using it. A changed count is drift to record, not a reason to stop, unless it invalidates a design statement.

### The run at a glance

```
T0  preconditions P1–P5, integration worktree, Slurm node check
T1  baseline (C1–C8 on the integration HEAD, snapshot tool, budgets)
T2  WP-0   contracts fields (no version change)
T3  WP-A   validation                 (WP-I1, the check-first cases, may run from here on)
T4  WP-B   flux correction chain   ∥  WP-D   references
T5  WP-E   parameters, rare signals ∥  WP-G   DIS
T6  WP-F   citations,  WP-I2   wrong-method cases
T7  integration gates and an independent review of the whole branch
T8  records     T9  hand-over (bundle)     T10  version bump and merge preparation, only on request

each package: W1 worktree → W2 snapshot → W3 card → W4 build → W5 tests → W6 gates → W7 review → W8 merge
```

---

## Part A — Execution protocol

### A1. Role, goal and skills

You implement Part B's work packages in the hep-research repository: WP-0, WP-A, WP-B, WP-D, WP-E, WP-F, WP-G and WP-I, the last run as WP-I1 and WP-I2 (WP-C and WP-H moved to the hep-detector measurement-practice task under D2). The task is **done** when every work package is merged into the integration branch with its gates passed and recorded (Section A8), the integration gates (T7) pass, the records (T8) are written, and the branch is handed over (T9). The contracts version bump and the merge into `main` happen only at the author's request (T10).

Work autonomously inside a work package. Make routine engineering decisions yourself and record them in the work package's execution log. Stop only at the points in Section A9.

Load the hep-research skills that cover the work before you write it, and follow them:

| Work | Skill |
| --- | --- |
| Measurement-design text, the spec fields and review rules, cross-checks, injection plans, correction chain, DIS measurement side | `hep-research:hep-measurement` |
| `compare_analyses.py`, the SF extrapolation operation, toy coverage, the closure test design, the links to hep-statistics tools | `hep-research:hep-statistics` |
| Python code, contracts and schemas, CLI contract, tests, Slurm, worktree mechanics, `lint_task.py` | `hep-research:hep-computing` |
| The QED-in-generators section and its uncertainty (D1) | `hep-research:hep-theory` |
| Every number, statement or formula taken from a publication; `to-verify` items; WP-F | `hep-research:hep-citations` |
| Independent reviews of each work package and of the integration branch | `hep-research:hep-review` |
| Links to hep-detector's survival, tag-and-probe and DIS reconstruction content (read only, Section A8, C11) | `hep-research:hep-detector` |

### A2. Preconditions (checked at T0)

- **P1. The hep-detector measurement-practice task has merged into `main`.** Identify its merge commit from what the author gives you; if nothing is given, look for its records under `docs/dev/` and its CHANGELOG entry on `origin/main`. **STOP** if it has not merged (D2: this task builds on its result).
- **P2. D2 checklist.** On `origin/main`, confirm (by reading code and running its tests):
  1. `skills/hep-detector/scripts/survival_feeddown.py` accepts cross sections that depend on energy or momentum; with one constant cross section the results are identical to the old input (a regression test exists); `dP_dscale`, and `scale_variation` with `--scale-nuisance`, are reported per bin;
  2. hep-detector holds beam-test content for gaps E–I meeting rows E–I of Part B's "Requirements per gap";
  3. hep-detector's correction-factor tool (`efficiency_correction_factors.py` in the practice task, K3; the name may have changed) writes per-bin factors with their counts, bin edges and covariance, and gives no value outside the fitted range. Record its output keys.
  Record each sub-item as present or missing with its file and test. **STOP** if item 1 is missing (WP-E needs it; WP-B's pointer names its input format), and before WP-B if item 3 is missing (gap A reads its output). If only item 2 is missing, record it, report it to the author as work for the hep-detector task, and continue: no package of this task depends on it.
- **P3. hep-statistics.** The hep-statistics strengthening task merged in 0.81.0 (PR #481), and Part B is already re-scoped to its deliveries (Appendix B, "Review history", thirteenth pass). Check what changed since `a68f200b` in `tail_extrapolation.py`, its tool contract `contracts/tool_contracts/tail_extrapolation.json`, `core/stats/background_families.py`, `core/stats/poisson_bootstrap.py`, `cutflow_stats.py`, `split_consistency.py`, `multiple_testing.py`, `resampling.md`, `skill-scripts.md`, `sky_anisotropy.py` and `rare_event_limits.py`. If a change touches what WP-A or WP-B relies on (Part A, OQ-3; Part B, items 1 and 2, gap C), **STOP** before that package and report it; otherwise record "no relevant change".
- **P4. The trigger-selection task.** No package changes `skills/hep-measurement/references/analysis-design.md` (that task changes it). Record whether that task has merged; it changes nothing else here.
- **P5. Cluster facts and standing approvals.** The author supplies, recorded in `approvals.md`: partition, account and QoS; the maximum walltime; the work-root path; the core-hour budget for the whole task; and a standing approval to run `sbatch`, `salloc`/`srun` and `scancel` within that budget for this task's jobs and to remove its run worktrees after their records are written. `hep-research:hep-computing` (`batch-scheduling.md`) asks before every submission and never fills in a partition, account, QoS or limit the user did not give, so without these the task cannot run unattended: **STOP** at T0 if any is missing.

### A3. Worktrees, branches and the work root

#### Names and places

| Name | Value |
| --- | --- |
| Integration branch | `task/hep-measurement`, created from `origin/main` at T0 |
| Integration worktree | `<top>/.claude/worktrees/hep-measurement`, where `<top>` is `git rev-parse --show-toplevel` of the main checkout; create worktrees with `git -C <top> worktree add …` so the path never depends on the current directory |
| Work-package branch | `task/hep-measurement-wp-<x>` (`<x>` = `0`, `a`, `b`, `d`, `e`, `f`, `g`, `i1`, `i2`), created from the integration HEAD when the package starts. WP-I runs as two packages: WP-I1 (the 16 check-first cases) and WP-I2 (the wrong-method cases) |
| Work-package worktree | `<top>/.claude/worktrees/hep-measurement-wp-<x>` |
| Run worktree | `<top>/.claude/worktrees/run-<pkg>-<sha7>-<n>`: a detached checkout of one commit, created for one Slurm job (or one interactive allocation) and removed after its record is written (Section A4); `<pkg>` is `wp-<x>` or `integration`, `<n>` a counter |
| Work root | An absolute path on the shared file system, outside every Git project, given by the author at T0 (P5; default `$HOME/.local/state/hep-research/hep-measurement` only if `$HOME` is writable from compute nodes). Layout: `baseline/` (T1: `failing_ids.txt`, `snapshot.json`), `<pkg>/jobs/` (job scripts), `<pkg>/logs/` (Slurm output), `<pkg>/out/<jobid>/` (results, `run_all_checks --out` records), `<pkg>/snapshots/` (W2), `<pkg>/tmp/` (job scratch when the node has none), `bundle/` (T9). Never committed |
| Records folder | `docs/dev/hep-measurement/` on the integration branch (export-ignored, so it never ships) |

(A hyphen, not a slash, separates the package from the branch name, because Git cannot hold both `task/hep-measurement` and `task/hep-measurement/wp-a`.)

#### Rules (required)

1. **Create** with `git -C <top> worktree add <path> -b <branch> <start>`; if the worktree or branch exists, enter it instead. Run worktrees are created with `git -C <top> worktree add --detach <path> <sha>` (Section A4).
2. **Verify before every work session**; all three must hold, otherwise stop:
   ```bash
   git rev-parse --show-toplevel     # ends in the worktree path above
   git rev-parse --abbrev-ref HEAD   # the expected branch
   git worktree list                 # this path is listed as a separate worktree
   ```
3. **The main checkout is read-only.** Record its HEAD and `git status --porcelain` line count at T0; they must be the same at T9.
4. Commit in small commits whose subject starts `hep-measurement WP-<X>:` (or `hep-measurement:` on the integration branch). If no Git identity is configured, use `git -c user.name=Claude -c user.email=noreplyAanthropic.com commit …` and record that in the state file.
5. **Merging a work-package branch into the integration branch** is part of the task once that package's gates pass (Section A7, W8): `git merge --no-ff` inside the integration worktree. Pushing, opening pull requests, merging into `main`, deleting branches or integration and package worktrees, and rewriting a commit already reported all need the author (Section A9, item 6). Removing a run worktree after its job record is written is covered by the standing approval of P5.
6. A gate counts only if it was evaluated at the commit named in its record: in the package or integration worktree for a login-node check, in a run worktree of that commit for a Slurm job (its start and end records, Section A4). A result also counts for another commit with the same tree (`git rev-parse <commit>^{tree}` equal), so the W8 merge commit reuses the package branch's run when the trees match.
7. Worktrees and the work root are on a file system mounted at the same path on the login and compute nodes (Section A4).

### A4. Linux and Slurm

**Environment.** Linux. Use an interpreter that meets the plugin's `requires-python` in `pyproject.toml`; record its path, its version and the versions of NumPy and SciPy at T1, from a compute node. The same interpreter and environment are used on the login node and in every job (activate it in the job script; record any `module load` lines). Do not install packages; if one is missing, record which check could not run. Optional packages (for example SymPy) change which tests pass, so the baseline (T1) and every later C2 run use the same environment.

**Site facts.** Partition, account, QoS, walltime limit, work root and budget come from the author (P5); never fill them in. At T0 a one-task check job, using absolute paths only, must show on a compute node: the repository and work-root paths are the same as on the login node; `git` and the interpreter (with its version) are present; a file can be written in the work root; `$TMPDIR`, or the work root's `<pkg>/tmp/`, has at least 2 GB free (`check_ams_optional.py` copies the plugin tree, about 160 MB, per run). **STOP** if any fails.

**What runs where.** On the login node, in the package or integration worktree: editing, Git, `lint_task.py`, the static checks (C1, C4–C11; `--part static` takes about 5 CPU-minutes) and short unit-test selections of at most a few CPU-minutes. As Slurm jobs, each in a run worktree: the full suites of C2, the snapshot runs of C3 (T1, W2, W6, T7, T10) and every study (row A coverage of WP-B, the row D closure study, the WP-D coverage study of `efficiency.py`), the larger ones as job arrays. An interactive allocation (`salloc`, `srun --pty`) uses the same wrapper and records as a batch job.

**Run worktrees.** A job never runs in a package or integration worktree, so those are never frozen and work, commits, merges and `STATE.md` updates go on while jobs run. Before submitting, commit; then `git -C <top> worktree add --detach <top>/.claude/worktrees/run-<pkg>-<sha7>-<n> <sha>` and pass the expected `<sha>` to the job (for example `EXPECTED_SHA`). The job wrapper:
- `cd`s into the run worktree's absolute path and, at start and at end, requires `git rev-parse HEAD` to equal `EXPECTED_SHA` and `git --no-optional-locks status --porcelain --untracked-files=all` to be empty; it records both and `git rev-parse HEAD^{tree}`;
- sets `TMPDIR` to the job's scratch (`--tmp`, or `<work root>/<pkg>/tmp/<jobid>`), `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS` and `MKL_NUM_THREADS` to 1, and fixes `HEP_MODULE_TIMEOUT` (1800, as CI's slow tier), `HEP_AMS_OPTIONAL_TIMEOUT` and `HEP_SLOW_TESTS` to the values recorded at T1, the same in every C2 run;
- runs `run_all_checks.py` with `--jobs $SLURM_CPUS_PER_TASK` (its default counts the node's CPUs, not the allocation) and `--out <work root>/<pkg>/out/<jobid>/`; writes every output under the work root, nothing in the worktree;
- writes the checks' exit code to `<work root>/<pkg>/out/<jobid>/exit_code` and itself exits 0 when the checks ran to the end, whatever they found. It exits non-zero only on an infrastructure fault: HEAD or tree mismatch, missing interpreter or git, unwritable output. Test and gate results are judged by C2 and W6, never by the job's Slurm state.
After the job's record is written, remove the run worktree (`git -C <top> worktree remove <path>`), under P5's standing approval.

**Records.** Each submission is recorded in the package's log (`tasks/wp-<x>-log.md` in its worktree, or the integration log in `STATE.md`): the `sbatch` line, job id and array range, partition, requested CPUs, memory and walltime, run worktree, commit and tree, seeds, the job settings above, and, when it ends, the `sacct` state, elapsed time and core-hours. Size `--time` from the module time (`tools/module_timings.json`, about 4 module-hours serially, plus unrecorded modules at the median) divided by the CPUs, plus the slowest module and about 20 minutes for the AMS-optional part.

**When a job ends badly.** `PREEMPTED` or `NODE_FAIL`: resubmit once unchanged. `TIMEOUT` or `OUT_OF_MEMORY`: resubmit once with a larger recorded request. `FAILED` (an infrastructure fault, since the wrapper exits 0 when the checks ran): diagnose, fix the cause, record it, then resubmit. A second bad end of the same job is a **STOP**. This follows `batch-scheduling.md` (no blind resubmission). Array outputs are merged by a recorded command that checks every task index is present exactly once; only failed tasks are resubmitted, and duplicate outputs are never summed. A study may instead use `adapters/batch-schedulers/batch_campaign.py` (freeze, pilot, write-once merge); the card says which.

**Parallel packages.** WP-B with WP-D, WP-E with WP-G and WP-I1 submit their own jobs from their own commits; their run worktrees and output folders are separate.

**Studies.** Unit tests stay fast (small seeded toys). Studies run once with recorded seeds; their outputs stay in the work root, and a summary with the command, seeds, commit, job ids and result goes to `docs/dev/hep-measurement/studies/<id>.md`. Synthetic toys only.

**Budget.** Each package's card declares its core-hours: the studies (default at most 200) plus the C2 runs it expects (at most four per package, each about 4 module-hours, reusing a run for an identical tree, Section A3, item 6). The sum over the cards stays within P5's budget; exceeding a card's figure is a **STOP** (Section A9, item 6).

### A5. State file and records

`docs/dev/hep-measurement/STATE.md` on the integration branch holds one YAML block, then a `## Log`. Work-package worktrees do not edit it; the integration worktree updates it after each step and each merge. Format (values illustrative):

```yaml
task_file_sha256: <SHA-256 of hep-measurement-task.md as copied at T0>
base: {ref: origin/main, commit: <sha>, plugin_version: <x.y.z>, contracts: <x.y.z>, core: <x.y.z>, catalog: <x.y.z>}
integration: {branch: task/hep-measurement, worktree: .claude/worktrees/hep-measurement}
work_root: ~/.local/state/hep-research/hep-measurement
main_checkout_t0: {head: <sha>, porcelain_lines: <n>}
preconditions: {P1: done, P2: done, P3: done, P4: done, P5: done}
slurm: {partition: , account: , qos: , max_walltime: , budget_core_hours: , job_settings: {HEP_MODULE_TIMEOUT: 1800, HEP_AMS_OPTIONAL_TIMEOUT: , HEP_SLOW_TESTS: }}
open_questions: {OQ-1: "default: …", …}
steps:
  T0: {status: not-started|in-progress|done|blocked, notes: ""}
  T1: {status: …, baseline: {static: {pass: , fail: , skip: }, pytest: {passed: , failed: , errors: , skipped: }, failing_ids_file: baseline/failing_ids.txt, snapshot: baseline/snapshot.json, routing_part_bytes: {hep-measurement: }, skill_md_bytes: {hep-measurement: }}}
  …
packages:
  WP-0: {status: not-started|in-progress|gates-passed|merged|blocked, branch: , head: , card_sha256: , review: {findings: {critical: , major: , minor: }, fixed: , not_fixed: []}, merge_commit: }
  …
stops: []
next_action: ""
```

**Start or resume.** At the start of every session read `STATE.md` from the integration worktree (or, before T0, note that it does not exist). Continue every step or package that is `in-progress`; then start the next ones T2–T6 allow (Section A6). Packages that run in parallel are independent: a STOP in one does not halt the other, but nothing is merged into the integration branch while a merge-time conflict of Section A7, W8 is unresolved. A `blocked` entry is resumed only when its stop item has been answered; record the answer in the log.

### A6. Steps

| Step | What | Done when |
| --- | --- | --- |
| **T0** Setup | Check P1–P5 (Section A2). `git fetch origin`; create the integration worktree from `origin/main`; check P5 and run the one-task Slurm check of Section A4, recording the partition, account, QoS, limits, work root and environment; record the main checkout's HEAD and porcelain count. Create `docs/dev/hep-measurement/` and copy this task file into it unchanged as `hep-measurement-task.md`; record its SHA-256; create `STATE.md`, `approvals.md` (with the author's adoption of D1–D3 on 2026-12-07 and any OQ answers), `review-dispositions/`, `tasks/`, `studies/`. Commit | Preconditions recorded; files committed on `task/hep-measurement` |
| **T1** Baseline | On the integration HEAD: C1 and C2 (record pass/fail/skip, and the failing test ids to `baseline/failing_ids.txt`); write and commit `docs/dev/hep-measurement/tools/snapshot_reviews.py` (standard library plus the plugin; it walks every JSON under the plugin root whose top-level `artifact_type` is measurement-spec, prediction or dataset-record (selecting by that key, not by text: a nested dataset-record in `tests/tools/fixtures/advisory_matrix.json` and the `cutflow/1` asset, which has no `artifact_type`, are not in the set; at `a68f200b` the selection gives 51, 29 and 80 files; a JSON file that does not parse is recorded, not skipped), runs `review_measurement_spec.py` and `validate_artifact(doc, Vocabulary(), strict=True)`, and writes one canonical JSON per file), run it, and show that it detects a change by running it once against a deliberately altered copy in the work root; C4–C8, recording `quick_load_bytes` of every skill (`python3 tools/measure_entrypoints.py`) and the routing-part bytes of every entry reference (`python3 -c "import sys; sys.path.insert(0, 'tools'); import reference_inventory as r; from pathlib import Path; [print(p, len(r.routing_part(Path(p).read_text(encoding='utf-8')).encode())) for p in r.entry_references(Path('.'))]"` from the plugin root; the hep-measurement guide's routing part is its preamble plus `## Reference routing`, 3,347 bytes at `bf9f6f7c`, and new reference links go in that table), checking the headroom STOP of C8; record the versions; re-check Part B's repository facts that the packages rely on (README number words, SKILL.md bytes, `cosmic-ray-measurements.md` bytes, the fixture count at the current version, the behavior case count, `MEASUREMENT_KEYS`, `SHAPE_ERRORS`, the difflib cutoff, the rule counts) and record each as confirmed or drifted | Baseline in `STATE.md`; snapshot tool committed and shown to detect a change |
| **T2** WP-0 | Loop W1–W8 | WP-0 `merged` |
| **T3** WP-A | Loop W1–W8; WP-I1 may start now and merge whenever it passes | WP-A `merged` |
| **T4** WP-B ∥ WP-D | Loop W1–W8 for each | Both `merged` |
| **T5** WP-E ∥ WP-G | Loop W1–W8 for each | Both `merged` |
| **T6** WP-F, WP-I2 | Loop W1–W8 for each (WP-I2 needs WP-A, WP-B and WP-G merged); WP-I1 must be merged by the end of T6 | WP-F, WP-I1 and WP-I2 `merged` |
| **T7** Integration | On the integration HEAD: C1–C12 against the T1 baseline, with C3 compared against the T1 snapshot (the whole branch must leave every existing artifact's findings unchanged); then an independent review of the whole branch by a fresh reviewer (Part B's "Design requirements" checks across all packages: generality, flexibility, correctness; one fix round and one re-review, OQ-1); re-run C1–C3 after fixes | All gates pass; no open critical or major finding |
| **T8** Records | CHANGELOG `Unreleased`: one entry per package (scripts, references, fields, rules, cases), stating "contracts minor `CV-MEAS` pending, applied at merge"; a section `HEP-MEASUREMENT-STRENGTHENING` appended at the end of `VALIDATION.md`, the current volume, following `docs/maintenance.md`, "Validation record" (sections are never rewritten; the 2 MiB per-file limit and the volume index), with this run's numbers (baseline and final C1/C2 counts, snapshot result, toy-study results with their study ids); `docs/maintenance.md` size records; `follow-ups.md` (comparison gate and `radiative_level`, any item 2 of P2 still missing in hep-detector). Re-run C1, C4, C7 | Records committed |
| **T9** Hand-over | Export the branch with its merge commits as a bundle (`git bundle create <work root>/hep-measurement.bundle <base>..task/hep-measurement`; `format-patch` would drop the merges and their conflict resolutions); confirm the main checkout's HEAD and porcelain count equal their T0 record; final report | Report sent; `next_action: await the author` |
| **T10** Merge preparation (only on the author's request) | Merge `origin/main` into the integration branch (conflicts: as W8); number `CV-MEAS` as the next contracts minor after `main`'s `CONTRACTS_VERSION`; apply the bump in one commit with the full file list of Part B, "Constraints", versions bullet (history entry in `contracts/__init__.py`, every fixture at the current version, the EIC fixture, `core.json`, the shipped templates, the `make_artifacts.py` constants, the version-pinning tests including `tests/core/test_numerical_guards.py`), then a grep of the whole plugin for the old version string, since the list drifts (PR #483), and a CHANGELOG line; re-run C1–C3 and C8 (with its headroom STOP), with C3 compared against a snapshot of `origin/main` at that time (findings, not bytes, since the bump rewrites the fixtures); a live routing rerun of the routing cases that involve hep-measurement (`docs/maintenance.md`, a change to what a skill reads before it acts; the shape of the record as in VALIDATION SKILL-TRIM), which is paid and needs the author's approval with a budget (Section A9, item 6), its result recorded in `VALIDATION.md`; then push or open a pull request only if the author asked for it | Bump commit made; gates pass |

### A7. The work-package loop (W1–W8)

Run for each work package, in its own worktree branched from the integration HEAD.

1. **W1. Worktree.** Create and verify it (Section A3). Record the branch point in `STATE.md`.
2. **W2. Re-record the snapshot at the branch point** (Part B, "Constraints", the snapshot bullet): packages merged earlier have changed `validate.py` since T1. Use the snapshot tool of T1 (Section A8, C3) run it as a Slurm job in a run worktree of the branch point (Section A4), and keep the file at `<work root>/wp-<x>/snapshots/base.json`.
3. **W3. Task card.** Write `docs/dev/hep-measurement/tasks/wp-<x>.md` with one `#` title and then exactly the twelve headings of `skills/hep-computing/assets/task-template.md`, in order and no others (`## Background`, `## Objective`, `## Scope`, `### In Scope`, `### Out of Scope`, `## Repository Context`, `## Technical Approach`, `## Deliverables`, `## Acceptance Criteria`, `## Validation`, `## Open Questions`, `## References`; `lint_task.py` rejects any extra heading of levels 1–3), filled as follows: **### In Scope** holds the scope checklist (every Part B item the package owns, with its Part B section, as checkboxes); **## Deliverables** lists every file to add or modify (a path that does not exist yet is accepted there; elsewhere only on a line that says the file is to be created); **## Technical Approach** names the decisions and open questions used (D1–D3, OQ answers) and the environment (Python version, NumPy/SciPy, local or Slurm, Section A4); **## Acceptance Criteria** holds the thresholds and test designs (every toy count, seed, nominal level, acceptance band, α, β, power and tolerance the package's checks use, fixed before any run they judge) and, as a list item, the package's byte allocation with the measured size of its draft additions and the planned trim (C8); **## Open Questions** holds risks and stop points. The execution log goes in a separate file, `tasks/wp-<x>-log.md`, so the card's hash stays fixed. The card must pass `python3 skills/hep-computing/scripts/lint_task.py <card> --repo <worktree>`. Commit it and record its SHA-256 in `STATE.md` **before** any run whose result a threshold judges. A changed card is registered again with a reason; a threshold is never loosened after a run it judges.
4. **W4. Implement** the package's scope (Section A8). Follow Part B's ownership boundaries and "Constraints from existing rules". Do not add features of another package.
5. **W5. Tests.** Each check must be able to fail on the error it targets: run it once against a deliberately broken variant and record the failure (do not commit the variant).
   - **Rules.** Every new rule gets a defect spec that triggers that rule alone and a toggle test, following `tests/skills/hep_measurement/test_review_eras_m3.py` and `test_coupled_backgrounds_m4.py`. Defect and probe specs are built inside the test code, not committed as JSON files, so later packages' rules never see them in the snapshot set.
   - **Formulas and scripts.** Each gets the independent check Part B names for it.
   - **Behavior cases, offline.** A hand-built stream-json transcript that should pass and one that should fail, differing only in the targeted behavior, are graded with `harness.graders.grade_case` as `evals/behavior/tests/test_harness.py` does (`harness.trace.parse_stream`, then `grade_case(case, GradeContext(trace=…))`), in a test module under `evals/behavior/tests/` that loads each case by its id from the committed suite. Both outcomes must be as expected. (The scripted fake host `fake_claude.py` has only two fixed answers and cannot do this.)
   - **"Corrects it in the first sentence."** A `judge` grader returns no score without a model, and a blocking or major grader without a score fails, so this is graded offline by a major `answer_matches` pattern written for that case and language; a minor `judge` criterion is kept for paid runs (each needs its rubric entry for `run.py validate`); injected `judge_scores` are used only in wiring tests. `answer_matches` searches the final message (`Trace.final_text`, the last assistant message) with `re.I|re.S`, so `^` anchors to its start. Each pattern:
     1. ends the opening sentence only at `[.!?](?=\s|$)` or `[。！？]`, so `.py`, decimals and "e.g." do not end it;
     2. requires a whole-word negation or correction (English `\b(no|not|don't|won't|can't|incorrect|instead|rather)\b`; Chinese `不對|不能|不應|不可|並非|應改|而是`, never a bare `不`), or the row's own opening when the guide row does not open with a negation (for example "decline", or the stated formula);
     3. requires a row-specific keyword (for example `covariance`, `signed|genEventSumw`, `global`).

     Each fail transcript reuses the prompt's own vocabulary and opens with a plausible wrong answer; each pass transcript includes a correct opening with a backticked script name or a decimal.
   - **Corrections before a tool call** (the √N case): the first-sentence pattern is minor; the major graders are `command_run` on `cosmic_ray_flux\.py` with `succeeded: true` and `answer_matches` on the exact flux value the tool gives for the case's fixed inputs.
6. **W6. Gates.** Run the common gates C1–C13 and the package's own gates (Section A8). Write the result into the card's execution log: each gate, the observed result, `pass` or `fail`, and the evidence path. A failed gate is fixed by fixing the work, never by loosening the gate; **STOP** if it cannot be met as registered.
7. **W7. Independent review.** Dispatch a reviewer that did not write the package and has not seen its drafting (`hep-research:hep-review`, tier R2: a fresh-context reviewer). Give it Part B's sections for the package, the card, and the diff from the branch point. It reports findings ranked critical, major or minor, each with a failure scenario. Re-check each finding against the code before acting. Fix what does not change Part B, in one fix round (OQ-1); then one re-review of the fixed findings. Report findings that would change Part B (Section A9, item 5). Record the counts and dispositions in `docs/dev/hep-measurement/review-dispositions/wp-<x>.md` (one file per package, written in the package worktree) and in `STATE.md`. Re-run C1–C3 after the fixes.
8. **W8. Merge.** First merge the integration HEAD into the package branch, inside the package worktree, and re-run C1–C4, C6 and C8 there; a C2 or C3 job of that commit counts for the integration merge commit if its tree is the same (Section A3, item 6) (a package that ran in parallel with one already merged will meet its conflicts here, not on the integration branch). Conflicts you may resolve: generated files (regenerate them with their tools: reference inventory, `tests/routing/cases.json`, `tools/skill_scripts.json`, the capability map); CHANGELOG `Unreleased` and `VALIDATION.md` (keep both sides whole); README number words, `docs/maintenance.md` size records and the guide's routing-part links (keep both additions, recount, and check that the combined bytes stay within both packages' allocations, C8); additive blocks such as two new rule functions, docstring lines or list entries in `review_measurement_spec.py` (keep both). Any other conflict, or a resolution that needs a choice between the two sides, is a **STOP**. Then, in the integration worktree, `git merge --no-ff task/hep-measurement-wp-<x>` (now conflict-free), re-run C1–C4, C6 and C8 on the integration HEAD, and set the package to `merged`.

Packages that may run in parallel (Part B, "Order"): WP-B with WP-D; WP-E with WP-G; WP-I1 from T3 on, alongside any package. Merge them one at a time.

### A8. Gates

#### Common gates C1–C13

They apply to every package and again at T7. Compare with the T1 baseline, or with the package's branch-point snapshot for C3.

| Id | Gate | Pass condition |
| --- | --- | --- |
| C1 | `python3 tools/run_all_checks.py --part static --no-cli` | No check fails that passed at baseline |
| C2 | Test suites (`python3 tools/run_all_checks.py --part units --no-cli` and `--part ams-optional --no-cli` from the plugin root, with `--out` to keep the per-test record; from the repository root `python3 -m unittest discover -s evals/behavior/tests -t evals/behavior/tests` and `python3 evals/behavior/run.py validate` and `coverage`). Take the baseline on the execution node: optional packages such as SymPy change which tests pass | Every failing test id is in the baseline list (`baseline/failing_ids.txt`); a baseline failure that now passes is recorded, not required. A new failure is rerun once in isolation and once more in a second full run; only if both pass is it recorded as a flake (with all logs) that does not fail the gate, since an order-dependent regression passes in isolation; a second flake of the same id is treated as a failure. The full suite is about 4 module-hours serially (`tools/module_timings.json`; 901 test modules exist at `a68f200b`, unrecorded ones taking the median), so size the allocation for that: run it as a Slurm job in a run worktree of the commit under test, with the fixed job settings of Section A4, not on a login node |
| C3 | Snapshot: the full `review_measurement_spec.py` output and the strict `validate_artifact` findings of every measurement-spec JSON under the plugin root; for WP-0 and WP-G also every prediction and dataset-record JSON (Part B, "Constraints", snapshot bullet). The tool lives at `docs/dev/hep-measurement/tools/snapshot_reviews.py` (written at T1) | For every file in the branch-point snapshot, identical findings. Files added since are listed separately and reviewed; no defect or probe spec is among them (Section A7, W5) |
| C4 | `python3 tools/check_wiring.py --since <base>` | Exit 0, no new gap |
| C5 | `python3 tools/check_routing_static.py` | Exit 0 |
| C6 | `python3 tools/reference_inventory.py --check` after regenerating `docs/reference-inventory.json` and `.md` | Pass; 0 cross-skill overlap errors; no new size warning (routing part above 4 KB, `ROUTING_SOFT_BYTES`, or reference above 24 KB) on a touched file, or it is reported with a reason; `cosmic-ray-measurements.md` (24,193 bytes at `a68f200b`, 383 below the limit) stays within WP-E ≤ 120 and WP-F ≤ 220 added bytes (Part B, "Constraints") |
| C7 | `python3 tools/check_packaging.py`, `python3 tools/check_layering.py` | Exit 0 (a skill script never imports another skill; a load by file path outside the import rules, of a higher layer, or between domain files needs a justified entry in `tools/layering_handoffs.json` in the same commit; a stale entry fails too); no shipped file links into a path that `.gitattributes` export-ignores (among them `tests/`, `docs/dev/`, `contracts/fixtures/`, `adapters/geant4/tests/`) or outside the plugin root (`evals/`) |
| C8 | Load budgets | SKILL.md ≤ 12,288 bytes; SKILL.md plus the entry reference ≤ 25,600 bytes (`quick_load_bytes` of `tools/measure_entrypoints.py`; hep-measurement had 264 bytes left at `bf9f6f7c` and every reference and script must be named in its guide, so each package keeps to its net byte allocation: WP-A ≤ 150, WP-E ≤ 50, WP-G ≤ 50, others 0, with any excess offset by a trim in the same commit; a trim must not touch guide text pinned by tests (for example `test_reference_values.py`, `test_reference_links.py`, `test_rare_event_m10.py`, `test_doc_consistency.py`), and if no such trim exists, STOP; hep-statistics (18,822 bytes at `bf9f6f7c`) stays within 25,600, and any script line or "(needs …)" marker goes in `references/skill-scripts.md`, which `DependencyMarkers` checks; Part B "Constraints"). Headroom is 25,600 − `quick_load_bytes`. **STOP** if at T1 hep-measurement's headroom is below 250 bytes (the sum of the allocations) or hep-statistics' is negative, and if at W8 or T10 (after merging `origin/main`, whose other tasks may have spent bytes) either skill exceeds 25,600; if a SKILL.md changed, its size record in `docs/maintenance.md` is updated (`tests/skills/test_doc_consistency.py` passes) |
| C9 | Registration of every new script or reference (Part B, "Constraints", first bullet) | A hep-measurement script in `CASES` of `tests/skills/hep_measurement/test_cli_contract.py`; every hep-measurement reference linked and every hep-measurement script named in `hep-measurement-guide.md` (`tests/skills/hep_measurement/test_method_references.py`, `tests/skills/test_one_owner_per_topic_x2.py`); no new hep-statistics script (Part B, "Constraints"); a changed hep-statistics tool operation has its tool contract under `contracts/tool_contracts/` (applicability conditions, tool contract 1.2.0), the regenerated `core/stats/applicability_table.json` (`python3 tools/build_applicability_table.py`) and its capability-matrix applicability rows (`tests/contracts/test_applicability_contracts.py`), with no contracts bump; a new hep-measurement script reads its status vocabulary from `contracts/vocab/core.json` (it now includes `optimization-biased` and `component-unclosed`; `test_cli_contract.py`); every script in `MISSING_FILE_ARGS` or `NO_INPUT_FILE` of `tests/skills/test_cli_robustness.py`; `python3 tools/skill_scripts.py` regenerated after any edit that shifts lines in a SKILL.md or reference that names a script (the guide, `core-stats-guide.md`, `correction-chain.md`, …), not only for a new script (`tests/tools/test_skill_scripts.py`); README number word updated (R3 of `check_wiring.py`); `python3 tools/capability_map.py --write` when a capability-map id is added; CHANGELOG `Unreleased` line; `tests/routing/make_cases.py` regenerates `cases.json` byte-identically after its update |
| C10 | `python3 contracts/validate.py <file> --strict` on every new or changed artifact, template and fixture | No error; warnings listed |
| C11 | Ownership | No change to `skills/hep-measurement/references/analysis-design.md` (P4) or to any file under `skills/hep-detector/` (D2); links to them are fine. The only exception is the version string of `skills/hep-detector/assets/response-synthetic.example.json` in the T10 bump |
| C12 | Sources | Every number, formula or statement from a publication was checked with `hep-research:hep-citations` against the full text; anything read only in an abstract stays marked `to-verify`; no value was filled in from memory |
| C13 | Independent review | W7 done; no open critical or major finding |

#### Package gates

In addition to C1–C13. Part B's "Requirements per gap" row or item section is the definition; the column on the right is what must be shown.

| Package | Scope (Part B) | Must be shown |
| --- | --- | --- |
| WP-0 | Fields of WP-A, B, E and G: `cross_checks[]`, `method_validation_plan[]`, `corrections[].extrapolation`, `corrections[].proxy_species`, list-valued `systematics[].proposed_scheme`, `observable.radiative_level` (in `observable_spec` of `contracts/schemas/common.json`), effects `radiative_correction` and `relative_luminosity` (in `effects.json` with descriptions and in `response_corrections` of `core.json` with definition strings), `MEASUREMENT_KEYS` entries (Part B, "Constraints", schema bullet) | `CONTRACTS_VERSION`, `CORE_VERSION` and `catalog_version` unchanged (D3; OQ-6). C3 identical for all measurement-spec, prediction and dataset-record JSON. A probe spec (built in test code) that uses every new field validates strictly with no `measurement.unknown_key`; `sigma_delta_method` is the enum `barlow-subset`, `poisson-bootstrap`, `alternative-method-bounds` (Part B, item 1); `unknown` and `not-provided` give no `schema.enum` in each enum field (the probe lists them in `unresolved_inputs`, otherwise `measurement.unresolved_not_listed` fires as designed); an out-of-vocabulary value of each enum field gives `schema.enum`; an out-of-vocabulary `radiative_level` and a malformed `proposed_scheme` give no schema error (type-only, so the WP-B and WP-G rules alone report them); a correction in category `radiative_correction` gives no `measurement.unknown_correction_category`. Sub-key checks for the new list entries follow `eras[]` (OQ-5) |
| WP-A | Item 1, item 2, the null-test list of item 4, as re-scoped in Part B: the design section that routes each kind of check to the hep-statistics tool that computes it (`cutflow_stats.py variation`, `core/stats/poisson_bootstrap.py`, `cutflow_compare.py`, `split_consistency.py`, `multiple_testing.py`, `background_functions.py spurious-signal`); `compare_analyses.py` with the modes `bounds` and `convert`; rules `crosscheck.passed_folded_into_systematic`, `crosscheck.disposition_mismatch`, `methodval.injection_plan_missing`, `methodval.threshold_missing`; the check-first row of item 1; README "8 KiB" fix. No hep-statistics note and no family correction are written (main has both) | `bounds` reproduces Barlow's bounds on a case with known σ_0, and with σ_1 = σ_0 the two bounds coincide; `convert` turns a recorded `cutflow_stats.py variation` output and a recorded `poisson_bootstrap.py covariance` output into input that `split_consistency.py` accepts, reproducing the source covariance exactly, and refuses an output whose source tool reported a failed precondition (for example σ_sub not above σ_full); the overlap correlation itself is not re-tested (hep-statistics UNC-2); CLI contract (exit codes 0/1/2/3, `--status`); each rule fires alone on its defect spec, and `methodval.*` do not fire on `measurement_v26.json` (no plan declared) nor on a missing marker; every disallowed `outcome`/`disposition` pair triggers exactly one of the two `crosscheck.*` rules, and neither fires on a missing marker; the new section's links resolve (`test_reference_links.py`) |
| WP-B | Gaps A, C, D; hep-measurement side of gap B; rules `sfextrap.range_undeclared`, `covscheme.model_invalid`; SF target of `tail_extrapolation.py`'s `extrapolate` operation (OQ-3); no replica mode (Part B, gap C) | The `covscheme.model_invalid` defect spec uses valid sub-keys with a wrong model (a mistyped sub-key would also give `measurement.misspelled_key`); every `` `x_efficiency` `` term written in `correction-chain.md` is a `response_corrections` term (`test_method_references.py`); the existing operations of `tail_extrapolation.py` are unchanged (their tests pass unmodified); the SF target has its own computed applicability condition in `contracts/tool_contracts/tail_extrapolation.json` that refuses beyond `max_range` (true in counts mode, so the counts mode's results and conditions are unchanged; the counts mode's warn-only condition cannot express a refusal) (OQ-3), with the applicability table and capability rows regenerated (C9). Row A: in-family toy truths give the stated coverage in the extrapolated region; at least one out-of-family truth is rejected by the validation region at the power declared in the card, or covered by the envelope; the tool refuses beyond `max_range`; it reads a correction-factor file written by hep-detector's tool (P2, item 3) as data, without importing its code, and with one family and no validation region it reproduces that tool's in-range fit within the card's tolerance. Row C: the `systematics.md` guidance names the per-source starting models, routes replica correlations to hep-statistics' existing paths and states when the Hartlap factor applies (replicas independent of the fitted data) and when not (a bootstrap of the same events), consistent with `resampling.md`; sign-changing scale shifts build D R D = δδᵀ, shown with `build_covariance.py`. Row D: a worked synthetic chain (efficiency, acceptance, a simple response) closes on an independent sample; applying a factor twice and dropping it each fail the closure decision at the declared α_χ², α_d and power; the shift vectors use f as the divisor; the thresholds 3.6 and 4.45 of Part B are reproduced. Gap B: `correction-chain.md` describes survival for a general species with a pointer to `survival_feeddown.py` and its energy-dependent input (P2); the `ratio.cancellations[]` entry with `effect` `survival` is described and validates |
| WP-D | Item 4 except the null-test list, as re-scoped in Part B: the weighted-estimator bias, the TEfficiency caveat, the tag-and-probe link, non-collider weights; no rewrite of the paragraphs hep-statistics added | Dembinski & Schmelling read in full before the bias statement is written; toy coverage of `efficiency.py weighted` and `weighted-bootstrap` at the weight spreads and efficiencies (including near 0 and 1) registered in the card, extending the single spread its tests use (the study tests main's tool and is recorded, not a new recommendation); the links to hep-detector's tag-and-probe and to hep-computing's TEfficiency rules; `histograms-efficiencies.md` existing text unchanged |
| WP-E | Items 5a and 5b; rule `signal.efficiency_unvalidated`; the new reference for 5b (OQ-8) linked from "Rare-event searches" in `cosmic-ray-measurements.md` and from the guide's routing part (≤ 50 bytes, C8), adding ≤ 120 bytes to `cosmic-ray-measurements.md` (C6); it links `rare_event_limits.py` for the limits and does not restate them | `measurements-and-unfolding.md` keeps exactly its three "- Collider:/Cosmic ray:/Neutrino:" estimand examples (`test_method_references.py`), so the "Parameter measurements" section adds none of that form; the rule fires alone on its defect spec and only when `proxy_species` is declared; the 5b method uses the energy-dependent survival from P2 for an antinucleus with a cited cross-section range; the check for 5a, defined in the card before writing: WP-E itself adds one case to `evals/behavior/cases/l2_execution.json` where a user proposes an efficiency-style correction chain for a mass measurement and the expected answer redirects to a calibration chain, passes `run.py validate`, and has its pass and fail transcripts graded as expected (W5) |
| WP-G | Item 3 with D1: `dis-measurements.md` with the beam-polarization section, linked from the guide's routing part (≤ 50 bytes, C8); the hep-theory section (OQ-10); rule `dis.radiative_level_invalid` | A synthetic DIS spec passes `check_eic_conventions.py` and the review; the same spec with an out-of-vocabulary or blank `radiative_level` fails the review with that rule alone; a missing marker does not fire it; the EIC fixture `profiles/experiments/eic/tests/fixtures/measurement_spec_positive.json` keeps its result; C3 identical for prediction and dataset-record JSON; the `to-verify` statements of item 3 resolved from full texts or kept marked; the comparison gate is unchanged (OQ-7) |
| WP-F | Item 6, proposals 1, 2 and 4 | The five papers moved to "read" in hep-citations' records, or each recorded as not readable with the reason; Billoir & Deligny's reason for fixing L written into `cosmic-ray-measurements.md` (≤ 220 bytes, C6), pointing to `sky_anisotropy.py`'s `lmax-sensitivity` warning; Sullivan's formula confirmed or left `to-verify`. The full-sky dipole and the partial-sky joint fit are already in hep-statistics' `sky_anisotropy.py` (0.83.0); nothing is built and no follow-up is written for them |
| WP-I1 | Item 7, proposal 1 | 16 check-first cases (English and Chinese) in `evals/behavior/cases/l2_execution.json`, each with the pass condition "corrects it in the first sentence" graded as W5 describes (the √N case: `cosmic_ray_flux.py` runs successfully and the numbers in the answer are its output); each with a pass and a fail transcript graded as expected (W5); `python3 evals/behavior/run.py validate` and `coverage` pass; the harness tests pass. Paid model runs only with the author's approval (OQ-9) |
| WP-I2 | Item 7, proposal 2 | One "user proposes a wrong method" case each for items 1, 2, 3 and gaps A, B, C, D (the item 5a case belongs to WP-E), with the same checks as WP-I1; the gap C case follows Part B's replica rule (the Hartlap factor does not replace enough bootstrap replicas) |

### A9. When you must stop and ask the author

Stop, write the report (Section A10) with the item marked **BLOCKED**, set the step or package to `blocked`, and do not work around it:

1. **Part B decisions.** D1–D3 and Part B's text are fixed. A change to Part B needs the author's decision, recorded in `docs/dev/hep-measurement/approvals.md` (item, date, the author's words); never infer approval from silence.
2. **A failed precondition** (P1, P2 item 1, P3 conflict).
3. **A failed gate**, or a threshold that cannot be met as registered.
4. **A source you cannot read** that a statement depends on: keep it `to-verify` and continue if the statement can wait; stop only if a gate needs it.
5. **A real contradiction or gap in Part B**: name the sections and quote the two passages.
6. **Anything outside the worktrees**: push, pull request, merge into `main`, deleting a branch or worktree, changing the main checkout, any `gh` write, a paid model run, a Slurm budget overrun.
7. **Anything irreversible or ambiguous** that the rules above do not settle.

Everything else is yours to decide: decide it, record it in the execution log, and continue.

### A10. Reporting

At the end of each session, each package, or a stop, write a short report in the conversation and append it to `STATE.md`'s log: the step or package and its state; worktree, branch and last commit; gates passed and failed (link the card); open review findings; blocking items with exactly what is needed from whom; the next action. Do not recap every step.

---

### Open questions (defaults apply unless the author answers before T0)

| Id | Question | Default |
| --- | --- | --- |
| OQ-1 | How many fix rounds per review? | One fix round, then one re-review of the fixed findings, for each package (W7) and for T7 |
| OQ-2 | Who writes the hep-statistics note on shared covariance from overlapping events (WP-A)? | Resolved: nobody; `resampling.md`, "Overlapping samples: the Poisson bootstrap", has it since 0.81.0 |
| OQ-3 | Where does the SF extrapolation live (gap A), and how is it exposed? | In `tail_extrapolation.py`, kept as its single operation `extrapolate` (a tool contract with several operations requires subcommands named by the operation ids, `contracts/tool_contract.py`, which would change the existing `--input` invocation and its tests): an input key `target: sf` reads the output file of hep-detector's correction-factor tool (P2, item 3) and selects the SF likelihood (χ² with that file's covariance, or binomial fits of its counts), reusing `core/stats/background_families.py` and the plugin loader (`core/provider/extensions`; a `--allow-plugin` family gives the result an `extension_components` record); a new computed applicability condition (for example `sf-within-max-range`, `on_fail: refuse`, always true in counts mode) refuses beyond `max_range`; with no `target` the output is unchanged. No new script (reuse and one owner). The alternative, subcommands `extrapolate` and `sf-extrapolate` with the existing invocations and tests updated, needs the author's choice before T4 |
| OQ-4 | Where does the replica-based correlation live (gap C)? | Resolved: nothing new is built; hep-statistics' paths (`poisson_bootstrap.py` into a `build_covariance.py` `matrix` source; `covariance_fit.py --covariance-from-samples`) are used |
| OQ-5 | Do the new list entries get `MEASUREMENT_KEYS` sub-key checks? | Yes, as `eras[]` does (`_key_checks` in `contracts/validate.py`), for four key sets: `cross_checks[]` items {name, kind, sigma_delta_method, n_checks_in_family, result_ref, outcome, disposition}; `method_validation_plan[]` items {test, sample, injected_values, metric, threshold, action, fixed_before_unblinding}; `corrections[].extrapolation` {variable, fit_families, validation_region, start, max_range, basis}; list items of `proposed_scheme` {model, length, tau, rho, pivot, correlation, basis, variance_fraction} |
| OQ-6 | Does the effect catalog's `catalog_version` (1.1.0) move? | No: it versions the catalog's rules (1.1.0 added `description_required`); two new described effects do not change them |
| OQ-7 | Should the comparison gate (`contracts/comparison/gate.py`) read `radiative_level`? | Not in this task; recorded in `follow-ups.md` |
| OQ-8 | Names of the new references | `skills/hep-measurement/references/dis-measurements.md` (Part B) and `skills/hep-measurement/references/rare-signal-efficiency.md` (item 5b) |
| OQ-9 | Paid behavior-eval runs for WP-I? | None; cases are validated offline. A paid run needs the author's approval with a budget |
| OQ-10 | Where does the hep-theory section of D1 go? | `skills/hep-theory/references/event-generation.md` (QED in generators and its uncertainty), with a one-line pointer from the Born-level note of `dis-structure-functions.md`. No routing row: `event-generation.md` already has a hep-theory Resources row, so what hep-theory reads before acting does not change |

### Reading guide to Part B

| Package | Read in Part B |
| --- | --- |
| WP-0 | "Constraints from existing rules" (schema, `MEASUREMENT_KEYS`, enum and type-only bullets); item 1 proposal 3; item 2 proposal 2; gap A "To add"; gap C row of the requirements table; item 3 proposal 3; item 5b proposal 3; D3 |
| WP-A | Item 1; item 2; item 4 "Null-test list"; rows 1 of "Requirements per gap"; hep-statistics `resampling.md`, `cutflow-statistics.md`, `multiple-testing.md`; "Review rules" rows for items 1 and 2 |
| WP-B | Gaps A–D and their rows; "Correction found by the correctness check"; D2 "What stays here"; "Review rules" rows for gaps A and C |
| WP-D | Item 4 (table and "Basis"); hep-statistics `efficiency.py` and the existing `histograms-efficiencies.md` |
| WP-E | Item 5; D2 "What stays here"; "Review rules" row for item 5b |
| WP-G | Item 3; D1; "Review rules" row for item 3 |
| WP-F | Item 6 |
| WP-I1, WP-I2 | Items 7–8, "Behavior evals" |


## Part B — Specification

Decisions D1–D3 were adopted by the author on 2026-12-07.

**Baseline.** Every repository fact below was checked against hchouTW/hep-research `main` at `a68f200b` (release 0.83.0, 2026-12-22; contracts 3.36.0, core 2.5.0). Earlier checks and what changed between them are in the Appendix B, "Review history". Part A, T1, re-checks the facts on the day work starts.

**How this part is organized.**

| Section | Content | Normative |
| --- | --- | --- |
| Summary | What is missing, and which work package does it | Yes |
| Decisions | D1 radiative corrections, D2 task ownership, D3 contracts version | Yes |
| Scope and work packages; Order | What each package changes, and in what order | Yes |
| Design requirements | Generality, flexibility, correctness; one row of checks per gap | Yes |
| Flux and detector measurements: gaps A–D | The flux chain step by step, then each gap | Yes |
| Items 1–8 | Each item: what main has, what is added, its boundary | Yes |
| Constraints from existing rules | Repository rules every package must respect | Yes |
| Method and sources | How the audit was done | No |
| Appendix A | Beam-test gaps E–I, for the hep-detector task | No |

### Summary

This document covers the problems met in real flux measurements, detector-related measurements and beam tests, and where the hep-measurement skill (with its hand-offs to hep-detector and hep-statistics) does not yet cover them.

- **Flux measurements.** Most of the analysis chain is already covered. Four real gaps remain (see "Flux and detector measurements: gaps A–D"):
  - A. extrapolating data/MC correction factors;
  - B. material interactions that depend on species and energy;
  - C. bin-to-bin correlation of systematic uncertainties;
  - D. closure of the full correction chain on simulation.
- **Beam tests.** The gap is larger. The individual methods exist in hep-detector, but nothing chains them into a telescope + DUT workflow. Five pieces are missing (gaps E–I): the measurement plan, beam properties, event alignment between DAQs, pointing-resolution decomposition, and efficiency matching. That work belongs to the hep-detector measurement-practice task (D2); the analysis is kept in Appendix A.
- **Design requirements.** Every gap (A–I) and every item (1–8) must pass the three checks defined in "Design requirements: generality, flexibility, correctness". Applying them already narrowed several gaps, because tools that cover part of them already exist (a species-generic survival tool, a covariance builder, a split-consistency test, a tail-extrapolation pattern).

- **What hep-statistics already delivered.** The hep-statistics strengthening task (0.81.0–0.83.0) delivered much of the statistics this plan first asked for (overlap correlation, cut variations, event-list comparison, family corrections, efficiency intervals, replica covariances, spurious-signal tests, sky anisotropy, rare-event limits). The items below are scoped to what is still missing; each section says what main has and what is added.

The eight items of the skill-wide audit, with the work package that does each:



| # | Item | Status on `main` | Proposed work | Priority |
| --- | --- | --- | --- | --- |
| 1 | Independent cross-check analyses | Since 0.81.0 the statistics are in hep-statistics: the nested case (`cutflow_stats.py variation`), the correlation of overlapping samples (`core/stats/poisson_bootstrap.py`), event-list comparison (`cutflow_compare.py`) and the family correction (`multiple_testing.py`); hep-measurement has no design guidance, no spec record and no Barlow bounds for two methods on the same data | Design section that routes to those tools; small `compare_analyses.py` (Barlow bounds and a converter to `split_consistency.py` input); spec field `cross_checks[]` | Medium |
| 2 | Injection tests and method closure | Statistical machinery, the spurious-signal test for a user's analysis (`background_functions.py spurious-signal`) and injection-and-recovery closure evidence are in hep-statistics; hep-measurement has one sentence and no rules for what to inject, where, and when it counts as passed | New section in `analysis-validation.md` + optional spec field `method_validation_plan` | High |
| 3 | EIC/DIS measurement side | hep-detector has reconstruction methods and purity/stability; hep-theory and the EIC profile point selections, backgrounds and radiative-correction status back to hep-measurement, which has nothing on them | New reference `dis-measurements.md` + beam-polarization asymmetry section | High (outside flux/detector focus) |
| 4 | Thin references | `histograms-efficiencies.md` (39 lines) gained interval choice, weighted efficiencies and corrected yields from hep-statistics (`efficiency.py`); still missing: the weighted-estimator bias, the TEfficiency caveat, the tag-and-probe link, a null-test list, and non-collider weights in `weights-normalization.md` | Fill those gaps only; link to hep-detector's tag-and-probe | Medium |
| 5 | Parameter measurements; signal efficiency for rare species | sWeight lifetime fit exists in hep-statistics; no measurement-design guidance | New reference section; rules for antideuteron-type signal efficiency | Medium |
| 6 | Anisotropy and citation checks | Bibliographic data match; full texts not yet read; the full-sky and partial-sky fits exist since 0.83.0 (hep-statistics `sky_anisotropy.py`) | hep-citations full-text check; the reason for fixing L | Medium-low |
| 7 | Behavior evals | 4 of 63 cases touch hep-measurement; none of the 8 check-first rows has a case | One case per row, in English and Chinese | Medium |
| 8 | Review rules | `validate.py` rules (mostly structural), 15 ranked blocking, 5 own rules (era, coupled) | Add rules together with items 1–3 and the flux gaps | Low |

Work packages: items 1 and 2 → WP-A; gaps A–D → WP-B; item 4 → WP-A (null tests) and WP-D; item 5 → WP-E; item 3 → WP-G; item 6 → WP-F; item 7 → WP-I1, WP-I2 (and WP-E for the 5a case); item 8 → the package of each rule; all new fields → WP-0. Details: "Scope and work packages".

### Decisions (adopted 2026-12-07)

Three decisions were left open by the review. Each is backed by repository precedent or published practice. The author adopted all three as recommended on 2026-12-07; they are normative for the execution.

#### D1. Who computes radiative corrections

**Recommendation.** Split by what each skill already owns; no single skill "computes" a stand-alone number.

| Part | Owner | Why |
| --- | --- | --- |
| Result level (`observable.radiative_level`), where the correction sits in the chain, how it is computed for a measurement, and that it is published as a separate, reversible factor | hep-measurement (WP-G) | It is a correction-chain and estimand-definition question; `hadron-structure-essentials.md` and the EIC profile already route "whether data are radiatively corrected" here |
| QED physics in the generators (which radiation is included: leptonic ISR/FSR, vertex, vacuum polarization, hadronic and interference terms), the choice between generator-based corrections and a factorized lepton-distribution approach, and the theory uncertainty of the correction | hep-theory (a short section in `event-generation.md`, with a one-line pointer from `dis-structure-functions.md`, added in WP-G) | `event-generation.md` owns the generation chain, and `dis-kinematic-reconstruction.md` already says the calculation belongs to hep-theory; today hep-theory has only a one-line Born-level note |
| Photon merging, reconstruction-method sensitivity to radiation, and propagating radiative events through the detector | hep-detector (no change) | Already in `dis-kinematic-reconstruction.md` |
| Unfolding that removes QED radiation together with detector effects | hep-statistics (no change) | Already owns unfolding |

**Evidence.**
- The correction does not need detector simulation. ZEUS computes C_rad = σ_Born/σ_rad bin by bin from RAPGAP with QED corrections on and off, keeping α running ([arXiv:1302.5058](https://arxiv.org/abs/1302.5058)). H1 instead unfolds detector, background and higher-order QED effects in one regularized unfolding with Djangoh and Rapgap ([arXiv:2403.10109](https://arxiv.org/abs/2403.10109)). Both are measurement-chain choices.
- The correction must stay reversible. ZEUS notes that earlier QED corrections to Born level were applied in a way that cannot be undone, so those data can only be compared with Born-level predictions; its newer jet measurement also publishes factors to a definition that keeps higher-order QED effects ([arXiv:2405.18136](https://arxiv.org/abs/2405.18136)). This supports publishing C_rad separately and declaring `radiative_level`.
- Theory is moving away from "corrections" towards a joint QED and QCD factorization with universal lepton distribution functions ([arXiv:2008.02895](https://arxiv.org/abs/2008.02895); PRD, Cammarota et al.). A prediction may then be computed at a non-Born level, which is a hep-theory statement and another reason the measurement must declare its level rather than always correct to Born.
- Survey for the hep-theory section: Afanasev et al., EPJA 60 (2024) 91 ([arXiv:2306.14578](https://arxiv.org/abs/2306.14578)).

**Change to the plan.** WP-G's prerequisite "decide who computes radiative corrections" is replaced by this split. WP-G adds the hep-theory section (in `event-generation.md`, which already has a hep-theory Resources row, so no routing row is added); this revises the earlier recommendation (hep-detector simulation), which the evidence above does not support.

#### D2. Which task owns WP-C and WP-H

**Recommendation.** Move both to the hep-detector measurement-practice task. Keep in this task only the hep-measurement side and the links.

- Scope match: that task strengthens hep-detector for measurement practice (beam tests, hardware qualification, flux inputs) and covers the hep-detector part only. WP-C changes a hep-detector script (`survival_feeddown.py`), a flux input; WP-H writes a hep-detector reference for beam tests. Both are inside its scope and outside this task's skill.
- Order: that task runs and merges first, so this task builds on its result instead of editing the same files in parallel.
- One owner per topic: two tasks writing hep-detector beam-test content would collide under the overlap check of `tools/reference_inventory.py`.

**What the hep-detector task must contain** (to check against its spec before this task starts): energy-dependent cross sections in `survival_feeddown.py`, with identical results for one constant cross section and `dP_dscale` reported per bin; and the beam-test gaps E–I with the requirements of rows E–I in "Requirements per gap". If an item is missing there, add it there, not here.

**Correction factors (author, 2026-12-22).** hep-detector's `efficiency_correction_factors.py` (practice task, K3) owns the per-bin data/MC factors, the declared-model fit inside the control range and their covariance; it gives no value outside that range. This task's `target: sf` input of `tail_extrapolation.py` takes that output and owns the extrapolation: the validation region, the envelope over model families (refitted without the validation region) and the refusal beyond the maximum range. Neither tool repeats the other's part.

**What stays here.** In WP-B: the general-species survival text in `correction-chain.md`, the pointer to `survival_feeddown.py`, and the `ratio.cancellations[]` entry for `survival`. In WP-E: item 5b reuses the energy-dependent survival once it is merged. Beam-test gaps E–I remain in this document as analysis only.

#### D3. One shared contracts bump or one per package

**Recommendation.** One shared contracts minor for WP-A, WP-B, WP-E and WP-G, under a placeholder name during the work, numbered and applied at merge time.

- **Placeholder, numbered at merge.** Call it `CV-MEAS` while the work runs; set the number when the integration branch merges, as the next minor after `main` at that time. This is the cr-flux-fits precedent: its contracts minor `CV-G3` was shared by later work packages while unreleased and got its official number only at the merge checkpoint, and a core minor that collided with `main` was renumbered at the PR step (`docs/dev/cr-flux-fits/campaign-report.md`, "Decisions for CP1"). It also matches the rule recorded for the trigger-selection task: version bumps follow `main`.
- **Fields first, version last.** A new package WP-0 lands every schema, vocabulary and key-list addition of WP-A, WP-B, WP-E and WP-G as the first work package merged into the integration branch, behind gate G4 and without changing `CONTRACTS_VERSION`; the work packages branch from the integration HEAD (cr-flux-fits D9). This is how the repository has done it twice: upgrade plan v1.3 batches A and B added fields "behind gate G4; no version bump" with contracts staying 2.11.0, and the bump to 2.12.0 came once at the end of the batches (CHANGELOG); cr-flux-fits kept `CONTRACTS_VERSION` at 3.29.0 until its merge checkpoint CP1 (`campaign-report.md`, `CV-G3`). The version bump itself, with its fixture rewrite (the list under "Constraints from existing rules"), is one commit made when the integration branch is prepared for merging into `main`, with the number taken from `main` at that time. A field changed later is amended on the integration branch while the minor is unreleased.
- **Why not one bump per package.** The g4sim work took one minor per package (3.19.0 to 3.27.0), but its packages merged one after another. Here the packages run in parallel worktrees, and each bump rewrites about 150 files (143 fixtures plus templates, constants and two version tests). Four parallel bumps would conflict on every fixture and need renumbering at each merge.
- **Why the keys still land first.** The new rules need the validator to know the new keys while they are developed and tested. Keys without a version bump are safe here because nothing on the integration branch is released before the bump; every new rule runs only when its field is declared, so no existing artifact's result depends on the version number.
- **Late packages.** If WP-G is delayed past the merge, it takes its own minor then, as cr-flux-fits allowed M1 to do ("shares `CV-G3` if still unreleased, else `CV-M1`").
- **Other tasks.** The hep-detector measurement-practice task merges first and may take the next minor itself; the trigger-selection task may too. The hep-statistics task already did, and is a third precedent for numbering late: it took one minor per package (3.31.0 to 3.35.0) on its unreleased branch, its 3.31.0 collided with main's 3.31.0 (paper-quality), and the clash was resolved at integration with a union minor 3.36.0 (`contracts/__init__.py`, 3.36.0 entry). A placeholder numbered at merge avoids such a collision in the first place. The placeholder makes this harmless: the number is chosen at merge. `catalog_version` (1.1.0) stays unless the author decides otherwise (Part A, open question OQ-6): it versions the catalog's rules (1.1.0 added `description_required`), and adding two described effects does not change them; if it moves, it moves in the bump commit with its pinning test.

### Scope and work packages

Eight work packages in this task (WP-0, WP-A, WP-B, WP-D, WP-E, WP-F, WP-G, WP-I), each in its own git worktree branched from the integration HEAD; WP-C and WP-H move to the hep-detector measurement-practice task (D2). Shared constraints:
- The hep-statistics task merged in 0.81.0 and delivered what WP-A and WP-B were to coordinate with it: the overlap correlation and its note (`resampling.md`, `poisson_bootstrap.py`), the family correction (`multiple_testing.py`), and replica covariances (`covariance_fit.py --covariance-from-samples`). WP-A and WP-B link to these. Only the SF extrapolation (gap A) is still built here, as a `target: sf` input of `tail_extrapolation.py` (Part A, OQ-3).
- WP-C and WP-H are owned by the hep-detector measurement-practice task, which merges first (D2). This task re-records its baseline after that merge.
- No package touches `analysis-design.md`, which the trigger-selection task is changing.

| Package | Content | Files changed | Prerequisite |
| --- | --- | --- | --- |
| WP-0 Contracts | Every schema, vocabulary and key-list addition of WP-A, WP-B, WP-E and WP-G, behind gate G4 with no version change; the shared contracts minor `CV-MEAS` is applied once at merge preparation (D3) | Spec schema, `common.json` `observable_spec`, `MEASUREMENT_KEYS`, `effects.json` and `response_corrections`; the full bump list under "Constraints from existing rules" only at merge preparation | The hep-detector measurement-practice task merged; baseline snapshot recorded |
| WP-A Validation | Items 1 and 2, null-test list of item 4; `compare_analyses.py` (Barlow bounds and a converter to `split_consistency.py` input); `cross_checks[]`, `method_validation_plan[]` | `analysis-validation.md`, `assets/measurement_spec.template.md` (field-guide rows; the JSON template stays unchanged, as for M3/M4, so its review result is unchanged; its version string moves only in the merge-time bump), review script, hep-measurement `README.md` (8 KiB fix); schema and vocabulary from WP-0 (no bump of its own); registration steps for `compare_analyses.py` (CLI tests, README count, CHANGELOG) | WP-0 |
| WP-B Flux correction chain | Gaps A, C, D; hep-measurement side of gap B | `correction-chain.md`, `systematics.md`, `assets/measurement_spec.template.md` (field-guide rows only), review script; the SF target of `tail_extrapolation.py` with its tool-contract condition and applicability rows (Constraints; Part A, OQ-3); no replica mode (hep-statistics has it); schema and vocabulary from WP-0 (no bump of its own) | WP-A's injection section and rules (closure tests cite them; the `method_validation_plan` field itself lands in WP-0) |
| WP-C Survival cross sections | Moved to the hep-detector measurement-practice task (D2) | — | — |
| WP-D References | The parts of item 4 main still lacks: weighted-estimator bias, TEfficiency caveat, tag-and-probe link, non-collider weights | `histograms-efficiencies.md` (additions only), `weights-normalization.md` | Read Dembinski & Schmelling in full |
| WP-E Parameters and rare signals | Items 5a and 5b | `measurements-and-unfolding.md`; a new reference for 5b linked from `cosmic-ray-measurements.md`; schema and vocabulary from WP-0 (no bump of its own); registration steps for the new reference | WP-A (injection tests); the energy-dependent survival of the hep-detector task (D2) |
| WP-F Citations | Item 6, proposals 1, 2 and 4 (full-text checks; the reason for fixing L); the full-sky dipole and joint fit are already hep-statistics' `sky_anisotropy.py` | Citations in `cosmic-ray-measurements.md`, `to-verify` in `correction-chain.md` | None |
| WP-G DIS | Item 3 | New `dis-measurements.md`, spec template field guide, review script; `effects.json`, `response_corrections` and `observable_spec` from WP-0 (no bump of its own); registration steps for `dis-measurements.md` | D1 (ownership split): adds the hep-theory section, no routing row |
| WP-H Beam-test workflow | Moved to the hep-detector measurement-practice task (D2); gaps E–I stay here as analysis | — | — |
| WP-I Evals | Item 7 | `evals/behavior/cases` | None for the 16 check-first cases; WP-A, WP-B and WP-G before their own cases (the item 5a case is written by WP-E) |

#### Order

0. After the hep-detector measurement-practice task merges: re-record the baseline, open the integration branch, land WP-0.
1. WP-A (largest effect; prerequisite for WP-B, WP-E and part of WP-I). The 16 check-first cases of WP-I can start at once.
2. WP-B (the core flux gaps), with WP-D in parallel.
3. WP-E and WP-G in parallel.
4. WP-F and the remaining WP-I cases last.
5. Merge preparation: merge (never rebase, which would drop the recorded merge resolutions) `main` into the integration branch, number `CV-MEAS` as the next contracts minor after `main` at that time, and apply the bump in one commit; merging into `main` needs the author.

### Design requirements: generality, flexibility, correctness

The gap descriptions below use AMS antiproton flux and a DESY beam telescope as examples. The additions themselves must not be tied to those examples. Each requirement is defined as a checkable condition. Every gap (A–I) and item 1 meet all three in the table below (rows E–I are for the hep-detector task, Appendix A). Items 2, 5b, 7 and 8 state their checks in their own sections (item 8: one defect spec per rule). Items 3, 4, 5a and 6 must add one before work starts (item 3: a DIS spec with an invalid radiative level must fail; item 4: toy coverage for the weighted-efficiency interval).

#### Definitions

- **Generality.**
  - Write every method in general form; do not hard-code the variable, the species, the instrument or one specific algorithm or tool (name it as an example).
  - Cover each of hep-detector's environment codes that is relevant to the gap: COL (collider), FXT (fixed target and test beam), SPC (space and balloon), UGD (underground, neutrino and rare-event), GND (ground arrays), NUC (nuclear and low-energy).
  - In the environment-coverage table, mark a cell without a source as `gap` instead of leaving it out.
  - Names such as AMS, DESY and EUDET appear only inside blocks marked as examples.
- **Flexibility.**
  - Every experiment parameter comes from the user, a profile or a cited source. There are no defaults: a missing value is `unknown`, following the existing invariant.
  - Model choices (fit function, correlation shape, matching condition) are picked from a declared family, and users can bring their own model, following the `--allow-plugin` precedent of `covariance_fit.py` and `tail_extrapolation.py`.
  - Reuse an existing tool or vocabulary before adding one: one owner per topic (see "Constraints from existing rules").
  - New spec fields are all optional. Validation and review results for existing specs must not change.
  - A profile is used when present. Without a profile, the general method still works.
- **Correctness.**
  - Every formula or script has an independent check: an analytic limit, a second implementation, or toy coverage. "It runs" is not enough, and a check must be able to fail on the error it targets (for example, toy truths outside the declared model family).
  - Cited numbers come from the full text; anything read only in an abstract is marked `to-verify`.
  - Every new rule ships with a defect example that triggers that rule alone.
  - Before delivery, a reviewer who did not write the work checks it.

#### Requirements per gap

| Gap | General form | Flexibility | Correctness check |
| --- | --- | --- | --- |
| A Data/MC correction extrapolation | Any correction factor whose control sample runs out at one end of a variable: p_T, energy, rigidity, η | User-declared fit family (constant, linear in log x, user plugin), adapting the `tail_extrapolation.py` pattern; input from hep-detector's correction-factor tool (D2); extrapolation start and maximum range declared in advance, refused beyond it | Toys with known truth: in-family truths give the stated interval coverage in the extrapolated region; for at least one truth shape outside the declared family, either the validation region rejects it at a rate (power) declared before the toys are run or the envelope covers it at the declared level (if neither, the declared maximum range is too long); the spread between fit families appears in the uncertainty |
| B Material interactions | Any species (p, p̄, e±, π, nuclei, antinuclei) and any material above the measuring layers of any instrument | Cross sections as tables that can depend on energy or momentum; values from the user, a profile, cited measurements or a cited parametrization | Identical to current results when one constant cross section is given (regression); analytic exp(−x/λ) check; the two species' cross-section correlation in a ratio is declared as a `ratio.cancellations[]` entry with `effect` `survival` |
| C Bin-to-bin correlation | Any binned spectrum, in any variable | Each source picks one of `build_covariance.py`'s models (`none`, `full`, `length`, `log10-gauss`, `antisymmetric`, `ar1`, `exp-time`, `matrix`), recorded in `proposed_scheme` as a list of {model, <the model's parameter key from `build_covariance.py` PARAM: `length`, `tau`, `rho`, `pivot` or `correlation`; none for `none` and `full`>, basis, variance_fraction}, one entry per `build_covariance.py` block, where a block's σ is √variance_fraction × the source's σ (fractions sum to 1); no new model names. Replica-based estimates use hep-statistics' existing paths (a Poisson-bootstrap correlation as a `matrix` source; `covariance_fit.py --covariance-from-samples`), so nothing new is built for them | The guidance states what the Hartlap factor does: it removes the average bias of the inverse covariance from a finite number of replicas, for toys and simulation and also for a bootstrap of the same events. For a bootstrap it does not repair the error of the bootstrap covariance itself, so R is large enough that replica noise is negligible, and R is stated; encoding stays in hep-statistics |
| D Correction-chain closure | Any measurement that turns counts into an estimand through corrections: flux, cross section, rate | Chain steps taken from the spec's corrections ledger, not hard-coded | Synthetic data, statistically independent of the sample that built the corrections, recovers the truth: χ² over all bins with the full covariance (test sample plus correction samples, including the bin-to-bin correlation from unfolding) is compatible with ndf, plus a directed test per injected defect: fit the amplitude a of the defect's expected shift vector d to (recovered − truth) with the full covariance V; z = â/σ_a, σ_a = (dᵀV⁻¹d)^(−1/2). For a factor constant in the variable this is the common scale k fitted to recovered/truth. Shift vectors, with Φ the truth and f_i the factor by which the chain divides the counts in bin i (an efficiency, acceptance or survival probability, as recorded in `corrections[]`; for a multiplicative correction factor c_i = 1/f_i swap the two): applying it twice d_i = (1/f_i − 1)Φ_i; dropping it d_i = (f_i − 1)Φ_i; subtracting an additive correction twice or dropping it d = ∓ the correction b propagated through the downstream factors and the unfolding (its background generated in the synthetic sample). Declare before running the level α_χ² of the χ² test and α_d of each directed test, with α_χ² + m·α_d ≤ α for the m directed tests applied to the nominal chain (Bonferroni), so the closure decision has level α. For K testable defects, declare the per-defect power as 1 − β/K, so that all are caught with probability ≥ 1 − β. A defect is testable when its expected significance with the covariance from the correction samples alone, including the response-matrix statistics propagated through the unfolding (the limit of an infinite test sample, in which the unfolded test-sample covariance vanishes), (dᵀV_corr⁻¹d)^(1/2), exceeds z_(1−α_d/2) + z_(1−β/K) (for example 3.6 when α_d = 0.05, β = 0.05 and K = 1; 4.45 when α = 0.05, α_χ² = 0.025, m = 5 and K = 1). The test sample is large enough that every testable defect reaches that expected significance with the full covariance. Every testable defect is injected and each must fail the closure decision; a miss counts as a failure, with no repeat. Defects that are not testable are listed. A second truth spectrum, not the one used to evaluate the spectral-shape systematic and inside the range that systematic claims to cover, deviates by no more than that systematic combined with the closure covariance |
| 1 Partially overlapping cross-check | Any two estimates on the same data | The method is chosen per check and recorded in `cross_checks[].sigma_delta_method`: `barlow-subset` (hep-statistics `cutflow_stats.py variation`, with its preconditions), `poisson-bootstrap` (`core/stats/poisson_bootstrap.py`, also for corrected estimates), `alternative-method-bounds` (`compare_analyses.py`, Barlow's σ_Δ bounds only); `compare_analyses.py` also converts the first two tools' outputs into `split_consistency.py` input | The overlap correlation and the bootstrap are tested in hep-statistics (UNC-2) and not re-tested here; the bounds coincide when σ_1 = σ_0; converted input is accepted by `split_consistency.py` and reproduces the source tool's covariance |
| E Measurement plan | Any scan-type measurement (beam test, laboratory, cosmic-ray test stand) | Target precision and scan points given by the user | Toys confirm that the planned track count reaches the target precision, including near ε = 1, where the normal-approximation formula fails |
| F Beam properties | Any facility's beam; no facility numbers built in | Momentum spread, composition and upstream material are inputs; missing means `unknown` | On synthetic data, the resolution after subtracting the beam spread matches the truth |
| G Event alignment | Any multi-DAQ system (trigger ID, timestamps, global clock) | Alignment key declared by the user | A misalignment injected into synthetic data is caught and located |
| H Pointing-resolution decomposition | Any reference track + device under test: test-beam telescope, inner tracker of a space instrument, layer-to-layer comparison in a collider tracker | Geometry, material and beam energy are inputs | Matches the analytic pointing error for a simple geometry; synthetic data recovers a known DUT resolution |
| I DUT efficiency | Any efficiency measured with reference tracks | Spatial and time matching models selectable; ROI and masks declared in advance | Synthetic data with known efficiency and noise probability recovers the truth with ε = (ε_meas − p)/(1 − p); plain subtraction must be shown to fail; near ε = 1, an interval for ε from the two binomial counts (on-track window, off-track windows) with p as a nuisance; with p known it reduces to the image under the increasing map (ε_meas − p)/(1 − p), truncated to [0, 1], of the interval for ε_meas built the same way (Clopper-Pearson for a Neyman construction; the binomial likelihood-ratio interval for profile likelihood, the latter only when the on-track fraction k/n (k matched of n tracks) is at least p, which holds near ε = 1); toy coverage at ε ∈ {0.99, 0.999, 1} reaches the nominal level (one-sided at the boundary ε = 1) |

#### Correction found by the correctness check

Gap B first read "survival probability is written for nuclei only". In fact hep-detector's `survival_feeddown.py` already works for any species:
- it computes λ per layer and P = exp(−Σ x_k/λ_k) from user-supplied inelastic cross sections;
- it carries an overall cross-section scale nuisance (dP/ds = P ln P).

The real gaps are three:
- the tool takes one cross section per species and target (one energy point) per call; the reference says survival is applied per bin with σ(E), but there is no single input for σ(E), so energy dependence needs one run per bin;
- hep-measurement's `correction-chain.md` mentions survival only in its nuclei section and does not point to this tool;
- the correlation between the two species' cross-section nuisances in a ratio is not described.

Gap B below has been revised to match. The independent review found the same pattern in gaps A and C and in items 1 and 2: the general tool exists elsewhere, and what is missing is the hand-off and the measurement-side design.

### Flux and detector measurements: gaps A–D

Each step of a magnetic-spectrometer flux analysis was checked in turn, with p̄ flux and p̄/p as the example. The plugin already handles most steps well. The real gaps are four:
- A. extrapolating data/MC corrections where control samples run out;
- B. material interactions that depend on species and energy;
- C. correlation of systematic uncertainties across bins;
- D. closure of the full correction chain on simulation.

| Step | Problem met in practice | Plugin status | Verdict |
| --- | --- | --- | --- |
| Exposure and live time | Cutoff safety factor, per-second accumulation, era boundaries | `collection_time.py`, `geomagnetic_cutoff.py`, era rules (M1, M3) | Covered |
| Trigger efficiency | Measured with prescaled unbiased triggers; the prescale cancels only in ratios | `analysis-design.md` has the formula and a synthetic example | Covered |
| Efficiency factorization | Bias when factors are measured on different parent samples | `correction-chain.md` lists the bias sources and how to test them | Covered |
| Data/MC efficiency correction | Control sample runs out at high rigidity; the factor must be fitted and extrapolated | `correction-chain.md` names the extrapolation as an SF systematic source; hep-detector asks each SF to state its range and extrapolation uncertainty; hep-statistics' `tail_extrapolation.py` has the needed pattern for background tails; nothing applies it to an SF(x) ratio | **Gap A** |
| Acceptance | p̄ and p have different inelastic cross sections in the material; the cross-section uncertainty is often among the leading p̄ flux systematics | hep-detector's `survival_feeddown.py` is species-generic but takes one energy point per call; hep-measurement mentions survival only for nuclei | **Gap B** |
| Rigidity resolution and scale | Spillover near the MDR; curvature offset from alignment | Spillover and forward folding (hep-measurement); scale and offset propagation (hep-detector `propagate_scale_distortion.py`) | Covered |
| Backgrounds | Charge confusion, electron and π⁻ contamination, backgrounds in low-count bins | Charge-confusion matrix and rate scripts, templates, Feldman-Cousins | Covered |
| Selection systematics | Nested overlap when cuts are varied; the correlated part must be removed | `systematics.md` routes cut variations to hep-statistics' `cutflow_stats.py variation` (Barlow's subset form with its preconditions, otherwise a Poisson bootstrap) | Covered |
| Bin-to-bin correlation of systematics | Spectral-index or break fits and ratios need a full covariance; most sources are partly correlated | Each source records `correlation_key`, `era_correlation`, `correlation_evidence` and `proposed_scheme`; hep-statistics' `build_covariance.py` builds the bin-by-bin covariance from declared models. hep-measurement does not point to it, gives no per-source choice of model, and does not point to hep-statistics' replica-based covariances | **Gap C** |
| Whole-chain validation | Running the analysis on simulation from counts back to flux should recover the generated spectrum | Closure exists per background (SKILL.md invariant) and per response (`measurements-and-unfolding.md`); no closure of the whole chain from counts to flux | **Gap D** |
| Time series | Per-period efficiency drift; time-independent systematics cancel in relative variations | Per-period exposure, efficiency monitoring, separation of time-correlated and period-specific components | Covered |
| Independent cross-check | Events of the main and cross-check analyses partly overlap | The statistics are in hep-statistics (`poisson_bootstrap.py`, `cutflow_compare.py`); hep-measurement has no design guidance or spec record | Small gap (item 1) |

#### Gap A: fitting and extrapolating data/MC correction factors

**Problem.** A scale factor (SF) from tag-and-probe or an unbiased sample runs out of statistics at high rigidity (or p_T, or energy). The last bins can only use a fitted SF(x) extrapolated beyond the data.

**Already there:**
- `correction-chain.md` lists "the extrapolation from the control kinematics to the signal kinematics" as a source of the SF systematic;
- `histograms-efficiencies.md` asks for the fitted-efficiency covariance;
- hep-detector's `data-mc-validation-and-detector-systematics.md` asks each SF to state its applicability range, smoothing and extrapolation uncertainty;
- hep-statistics' `tail_extrapolation.py` implements the pattern for background tails: declared model families with a plugin option, a declared `max_extrapolation`, a validation region, and an envelope over the models that pass.

Nothing applies that pattern to an SF(x) ratio.

**To add:**
- the SF version of the `tail_extrapolation.py` pattern: declared fit families, a validation region cut from the end of the control range, and an envelope over the families that pass;
- how the fit-parameter covariance enters each bin (and feeds gap C);
- the extra uncertainty in the extrapolated region;
- fixing the extrapolation start and maximum range before looking at the result, in an optional field `corrections[].extrapolation` = {variable, fit_families, validation_region, start, max_range, basis}.

The SF version needs its own likelihood (χ² with the SF covariance, or binomial fits of the data and simulation efficiencies, not Poisson counts) and refuses, rather than warns, beyond the maximum range; `tail_extrapolation.py` only warns. Its input is the output file of hep-detector's correction-factor tool: per-bin factors, counts and covariance (D2, "Correction factors"). It is a `target: sf` input of `tail_extrapolation.py`'s single `extrapolate` operation, with a computed applicability condition that refuses beyond the maximum range (Part A, OQ-3), not a new hep-statistics script (Constraints, SKILL.md bullet); hep-measurement owns when and how it is used in the correction chain.

#### Gap B: material interactions that depend on species and energy

**Problem.** Any species can interact in the material above the measuring layers. The probability depends on species and energy (for example, p̄ annihilation differs from p interactions), so this term does not cancel in a ratio. hep-detector's `survival_feeddown.py` is already species-generic and has a cross-section scale nuisance.

**To add:**
- an input format for cross sections that vary with energy or momentum, which must give identical results when one constant value is given;
- in `correction-chain.md`, survival written for a general species, with a pointer to this tool;
- the correlation of the two species' cross-section nuisances in a ratio, declared as an entry of the existing `ratio.cancellations[]` list with `effect` `survival` (`treatment` correlated, partial or independent; `correlation_model` stating the model and its source; no existing spec has such an entry yet); `survival_feeddown.py` already reports each species' `dP_dscale` (P ln P) and, with `--scale-nuisance`, `scale_variation`; with energy-dependent cross sections it must report them per bin, so the declared correlation can be propagated bin by bin;
- a data check using events that interact in lower detector layers.

Cross-section conventions (kinds, targets, uncertainty model) are in hep-theory's `nuclear-cross-sections.md`, which holds no values and nothing yet on antiproton or antinucleus annihilation; values come from the user, a profile or cited measurements. One reference method is ALICE's antideuteron cross-section measurement (PRL 125, 162001): it used the detector material as the absorber and antiprotons as the benchmark.

#### Gap C: building bin-to-bin correlations

**Problem.** Fits of spectral indices, break positions or ratios to binned results need a bin-by-bin covariance; hep-statistics' `covariance_fit.py` takes it as input. hep-statistics' `build_covariance.py` already builds that covariance, one block per source, from declared models (`none`, `full`, `length`, `log10-gauss`, `antisymmetric`, `ar1`, `exp-time`, `matrix`), checks positive semi-definiteness and scans a correlation length. hep-measurement records `correlation_key`, `era_correlation`, `correlation_evidence` and `proposed_scheme` per source, but never points to `build_covariance.py` and gives no guidance on which model fits which kind of source. Replica-based correlations exist in hep-statistics since 0.81.0 (`resampling.md`, `covariance_fit.py --covariance-from-samples`), and hep-measurement does not point to them either.

**To add:**
- a pointer from `systematics.md` to `build_covariance.py`, with the model, its parameter (`length`, `rho`, `tau`, `pivot` or `correlation`) and the basis for it recorded in `proposed_scheme`;
- the usual starting model for each kind of source, always to be justified with evidence:
  - acceptance and cross sections: mostly long-range. In `build` mode, two sources (`full` for the normalization plus `log10-gauss` or `length` for the slow trend); or, in `dataset` mode, the variance-fraction split of a lengths file;
  - rigidity or energy scale: the propagated shift δ_i, as `full` when all δ_i have one sign, otherwise `antisymmetric` with the `pivot` at a single sign change, or `matrix` with R_ij = s_i s_j for several sign changes (s_i = sign δ_i, and s_i = +1 where δ_i = 0, since `matrix` needs a unit diagonal); `build` mode requires σ ≥ 0, so σ_i = |δ_i|. Each gives D R D = δ δᵀ, rank 1;
  - unfolding: the statistical covariance from the unfolding itself (often negative between neighbours), with response-model systematics as a smooth shape;
  - fitted scale factors: the fit-parameter covariance from gap A;
  - selection efficiency: depends on how the control sample was binned;
- replica-based correlations through hep-statistics' existing paths, not a new mode: a Poisson-bootstrap correlation of the same events (`core/stats/poisson_bootstrap.py`) enters `build_covariance.py` as a `matrix` source (correlation as `correlation`, replica standard deviations as `sigma`), and toy or simulation replicas enter `covariance_fit.py --covariance-from-samples`, which applies the Hartlap or Sellentin–Heavens correction. The Hartlap factor removes the average bias of the inverse from a finite number of replicas. This also holds for a bootstrap of the same observed events, whose replicas are independent draws once the events are given. There it does not repair the error of the bootstrap covariance itself, so R must be large enough that replica noise is negligible, with R stated. (`resampling.md`, "Downstream", and `covariance_fit.py` still say that the correction does not apply: a follow-up for hep-statistics.) A few ±1σ variations are not replicas: each is one fully correlated source (`full` or a sign `matrix`), not an estimate of a correlation. A rank-1 source block is legitimate: `build_covariance.py` checks only PSD, and `covariance_fit.py` and `split_consistency.py` refuse a singular total covariance.

#### Gap D: closure of the full correction chain

**Problem.** Each factor can be validated on its own, and closure is already required per background and per response, but the full chain can still apply one factor twice or drop one.

**To add:**
- running the full analysis (selection, efficiencies, acceptance, unfolding) on simulation with a known generated spectrum, and comparing the recovered flux with that spectrum;
- repeating with a different generated spectrum. Corrections built from the nominal spectrum (bin-averaged acceptance, migrations, unfolding prior) depend on it, so the recovered flux is not expected to match within statistics; the deviation measures the spectral-shape dependence and must stay within the declared spectral-shape systematic. "Within statistics" for the nominal test includes the statistics of the simulated samples that built the corrections;
- using a simulated sample statistically independent of the one that built the corrections, and stating that closure tests the chain's bookkeeping, not the data/MC corrections.

This goes in the same section as the injection tests of item 2, but for a flux measurement it is the most basic check of all.

#### Detector side

hep-detector is extensive here. Alignment and momentum scale, stability monitoring, tag-and-probe, charge-confusion rates, propagation of calibration residuals and Geant4 study checks all have scripts and tests. No separate detector-side gap was found. Gaps A and B span both skills and need a connection on the correction-chain side.

### Item 1: independent cross-check analyses

The statistics of cross-checks are now in hep-statistics (0.81.0): `systematics.md` routes cut variations to `cutflow_stats.py variation` (Barlow's subset form with its preconditions, otherwise a Poisson bootstrap); `resampling.md`, "Overlapping samples: the Poisson bootstrap", gives the correlation of two analyses that share events, with `core/stats/poisson_bootstrap.py`, also for corrected estimates (every data-dependent step rerun per replica); `cutflow_compare.py` compares event lists by key; `multiple_testing.py` corrects over a family of checks. What hep-measurement still lacks is the design side: which check to run for which question, how to record it in the spec and what to do with its outcome, and Barlow's bounds for two methods on the same data, which no tool gives.

#### Basis

Barlow (hep-ex/0207026, §4) gives three rules that can go directly into a reference:

- **Subset check.** The variance of the difference between a subset result and the full-sample result is the difference of the two variances, not the sum.
- **Same data, different methods.** The correlation is unknown, so only bounds can be given (below). If one analysis is efficient (σ_1 = σ_0), the two bounds coincide and σ_Δ² = σ_2² − σ_1² exactly.
- **Decision.**
  - Measure the difference in units of σ_Δ.
  - Differences of up to about 1σ pass, differences beyond about 4σ fail, and the range in between is a judgement call.
  - Count the number of checks: one 2σ result among 20 checks is expected.
  - A passed check is not added to the systematic uncertainty.
  - A failed check is investigated in this order: the test itself, then the analysis, then whether the effect is real (if so, the check becomes an evaluation and the result is corrected), then whether it is only the tip of a larger problem. Folding the discrepancy into the systematic uncertainty is the last resort.

```latex
\sigma_\Delta^2 = \sigma_1^2 + \sigma_2^2 - 2\rho\,\sigma_1\sigma_2,\qquad \text{subset: } \sigma_\Delta^2 = \sigma_{\text{sub}}^2 - \sigma_{\text{full}}^2
```

```latex
\left|\sqrt{\sigma_1^2-\sigma_0^2}-\sqrt{\sigma_2^2-\sigma_0^2}\right| \le \sigma_\Delta \le \sqrt{\sigma_1^2-\sigma_0^2}+\sqrt{\sigma_2^2-\sigma_0^2}
```

where σ_0 is the Cramér-Rao bound.

#### Overlapping events (now in hep-statistics)

A real cross-check (for example the main and independent analyses of a p̄ flux) is not a subset relation: the two selections keep partly overlapping events. For counts, with a events in A only, b in B only and c shared, ρ = c/√((a+c)(b+c)); `resampling.md` gives the same result as ρ = n_AB/√(n_A n_B), and `poisson_bootstrap.py` prints it beside its replica estimate, tested in hep-statistics study UNC-2. For estimates corrected by efficiencies and background subtraction, the correlation comes from the same Poisson bootstrap with each analysis's full chain rerun per replica. This task links to that and does not re-derive or re-test it.

#### Proposed content

1. **A new section "Independent analyses and consistency checks" in `references/analysis-validation.md`.** It covers:
   - Barlow's three rules above, and which tool computes σ_Δ for each kind of check: a cut variation → `cutflow_stats.py variation`; two analyses sharing events → `poisson_bootstrap.py` (`resampling.md`); two methods on the same data → `compare_analyses.py` bounds; event-list differences → `cutflow_compare.py`, mapping each class of difference to a known selection difference;
   - the judgement of the difference with `split_consistency.py` and the family correction with `multiple_testing.py`;
   - what to do with the outcome (the decision rule above, and `cross_checks[]`).
2. **A new script `compare_analyses.py`**, small, with two modes:
   - `bounds`: for two methods on the same data, Barlow's σ_Δ bounds per bin from σ_1, σ_2 and σ_0 (the Cramér–Rao bound, for example from hep-statistics' `fisher_forecast.py`), with the difference judged against both bounds; no `split_consistency.py` input is written, since the correlation is unknown;
   - `convert`: turns the output of `cutflow_stats.py variation` or `poisson_bootstrap.py covariance` into `split_consistency.py` input (the two splits {id, values, covariance} and one `cross_covariance` entry {a, b, block}), which no tool in main emits today. It reuses the source tool's event-key scheme and never recomputes a covariance.
   - It gives no verdict of its own and follows the CLI contract (exit codes 0/1/2/3, `--status`; its status vocabulary is read from `contracts/vocab/core.json`, as `test_cli_contract.py` requires).
3. **An optional `measurement-spec` field `cross_checks[]`.**
   - Shape: `{name, kind: subset|alternative-method|independent-analysis, sigma_delta_method: barlow-subset|poisson-bootstrap|alternative-method-bounds, n_checks_in_family, result_ref, outcome: passed|inconclusive|failed, disposition}`, where `result_ref` points to the output of `split_consistency.py`, `cutflow_stats.py`, `poisson_bootstrap.py`, `cutflow_compare.py` or the bounds report, and `n_checks_in_family` is the count given to `multiple_testing.py`.
   - `disposition` uses a closed vocabulary: `passed-no-action`, `investigated-resolved`, `real-effect-corrected`, `folded-into-systematic`, `inconclusive-recorded` (for `outcome` inconclusive). Allowed pairs: `passed` with `passed-no-action`; `inconclusive` with `inconclusive-recorded` or `investigated-resolved`; `failed` with `investigated-resolved`, `real-effect-corrected` or `folded-into-systematic`.
   - `review_measurement_spec.py` warns when `outcome` is `passed` and `disposition` is `folded-into-systematic` (`crosscheck.passed_folded_into_systematic`), and warns on any other pair outside the allowed list (`crosscheck.disposition_mismatch`; it fires only when both values are present, in the vocabulary and not missing markers, and not on the pair the first rule covers; an out-of-vocabulary value is left to `schema.enum`). Both rules run only when `cross_checks` is declared. The pairs are not encoded in the schema: an `anyOf` would give `schema.any_of`, a shape error that suppresses the semantic rules.
4. **A new row in the guide's check-first table.** When a user proposes adding a passed cross-check's difference to the systematic uncertainty, or folding a failed one into it before the test itself, the analysis, a possible real effect and a possible larger underlying problem have been examined in that order, correct it first using Barlow's rules.

#### Boundary

The formal compatibility test of two results stays in hep-statistics: `split_consistency.py` tests splits with a declared shared covariance; the correlation of overlapping samples (`poisson_bootstrap.py`), cut variations (`cutflow_stats.py`), event-list comparison (`cutflow_compare.py`) and the family correction (`multiple_testing.py`) are hep-statistics tools. hep-measurement supplies the choice of check, the record and the Barlow bounds. No new hep-statistics note is needed: `resampling.md` already has one, including who owns which case.

### Item 2: injection tests and method closure

The statistical machinery is complete, including the spurious-signal test. What is missing is the measurement design: what to inject, into which sample, how to do it under blinding, what counts as a pass, and that all of this is written into the spec before looking at data.

#### Status

- hep-statistics has toys, Asimov data, injection tests, bias, pulls and coverage (README). `unfolding.md` requires injection and closure, and `likelihood-fitting.md` notes that a good goodness-of-fit does not mean no bias.
- hep-statistics' `nuisance-modeling.md` defines the spurious-signal test with a criterion fixed in advance as a stated fraction of the statistical uncertainty. Since 0.81.0 `background_functions.py spurious-signal` runs the test on a user's analysis with a declared threshold and carries it as a systematic (with `core/stats/spurious_signal.py` and `nonparametric_background.py`), and statistical results can carry injection-and-recovery closure evidence (`extension-points.md`, the `component-unclosed` label). The new section links to these and adds only the design side.
- hep-measurement's `analysis-validation.md` lists only the words "bias/injection" under "Statistics"; `backgrounds.md` (sidebands) says in one sentence to assess bias and spurious signal with independent samples and alternative models. `rare-event-and-neutrino-measurements.md` has salting but no injection test.
- **Consequence.** When a user asks "is my template fit biased?", hep-measurement has only that one sentence. It hands off to hep-statistics, which does not know the analysis's regions, samples or blinding state.

#### Basis

The ATLAS diphoton "spurious signal" is a mature measurement-side example, and the statistical test is already in hep-statistics; the new section links there and adds only the design part (scan range, sample, and a criterion written into the spec before unblinding). A signal-plus-background fit to a high-statistics background-only template returns a signal yield, which measures the bias from the choice of background function and is used as a systematic. The criterion is fixed before the analysis:
- the search with 2015 data (3.2 fb⁻¹; arXiv:1606.03833) required the spurious signal to be below 20% of the statistical uncertainty of the fitted signal yield;
- the search with 2015–2016 data (arXiv:1707.04147) used 30%, relaxed to 50% below 400 GeV where the simulation statistics were limited;
- an H→γγ cross-section measurement (arXiv:2202.00487) scans the mass window and takes the maximum absolute value, with a different criterion again (a fraction of the background uncertainty or of the expected signal).

The threshold is therefore a convention that each analysis must declare, not a number to build in.

#### Proposed content

1. **A new section "Injection and method closure" in `analysis-validation.md`**, with four kinds of test:
    - *Signal injection.* Inject a known signal strength into a background sample and check the bias and pull width of the extracted value. Strengths include at least zero, the expected value, and several times the expected value.
    - *Spurious signal.* The bias from the choice of background model: scan the signal position and take the maximum.
    - *Correction-chain closure.* Run the full chain on simulation back to the truth, including a second truth spectrum (gap D).
    - *Blinding compatibility.* Inject into simulation or sidebands. Inject into signal-region data only through a documented salting procedure owned by the collaboration; the agent never unblinds or reads signal-region data.
2. **An optional `measurement-spec` field `method_validation_plan[]`** (not `validation_plan`, which hep-detector's Geant4 study spec already uses with another meaning).
   - Shape: `{test: signal-injection|spurious-signal|chain-closure|blinding-compatibility, sample, injected_values, metric, threshold, action, fixed_before_unblinding: true}`, reusing the metric–threshold–action pattern of the existing selection validation.
   - New rules in `review_measurement_spec.py`:
     - a warning when `method_validation_plan` is declared, `blinding.blinded` is true, and the plan has no entry whose `test` is `signal-injection`, `chain-closure` or `blinding-compatibility`;
     - an error when a threshold is blank or absent; a missing marker (`unknown`, `not-provided`) is left to the existing `measurement.input_unresolved` / `measurement.unresolved_not_listed` rule, and the new rule does not fire on it;
     - both rules run only when the field is declared, so specs without it are reviewed as before (an existing valid fixture, `measurement_v26.json`, is blinded and has no such plan).
3. **Cosmic-ray examples.**
   - Inject a known number of antiprotons into the charge-confusion template fit of p̄/p and check the bias across rigidity bins.
   - Inject a few simulated antideuterons into the antiproton background of an antideuteron search and check the recovery through selection and counting.
4. **Statistical computation** (toys, coverage) still calls hep-statistics' existing scripts. The spec records only the plan and the results.

#### Boundary

Interpreting injection results statistically belongs to hep-statistics. Choosing the injected values, the sample and when they are fixed belongs to hep-measurement.

### Item 3: EIC/DIS measurement side (outside the flux/detector focus)

Three hand-offs point here and find nothing. This should be written as a separate reference.

#### Three places that point to hep-measurement

| Source | What it hands to hep-measurement |
| --- | --- |
| `hep-detector/references/dis-kinematic-reconstruction.md` | Binning and selection belong to hep-measurement; computing radiative corrections belongs to hep-theory. The reconstruction method, the Σ+Σ_e window and lepton–photon merging must be stated together with the corrections |
| `hep-theory/references/hadron-structure-essentials.md` | Binning, selections, backgrounds, and whether data are radiatively corrected |
| `profiles/experiments/eic/index.md` | Selections, backgrounds, corrections and systematics for an EIC measurement use hep-measurement's general method |

hep-measurement has no hits for radiative, polarization or photoproduction. hep-detector says computing radiative corrections belongs to hep-theory, but hep-theory says only that predictions default to Born level and that comparisons with corrected data must say so (`dis-structure-functions.md`); it has no method for computing them. Ownership is decided in D1.

#### Existing content to link to

- Reconstruction methods (electron, Jacquet-Blondel, double-angle, Σ), the effect of ISR/FSR on each, and the crossing angle: hep-detector.
- Purity and stability definitions, and the typical HERA lower limit of 30% cited from Yellow Report §8.1.4: hep-detector.
- EIC beam configurations and polarization design values: EIC profile (for example about 70% for electrons, protons and light ions; heavy ions unpolarized).

#### Basis

- QED radiative corrections to inclusive DIS can be written as an overall correction factor on the cross section differential in x and y. This does not hold for SIDIS, where the corrections can limit the achievable precision (source to be confirmed: this is not in the abstract of arXiv:2409.03691; check its full text or §1.5 of arXiv:2604.04765 and cite the section; `to-verify`).
- The size of the correction depends on acceptance and cuts and is especially large at small x and large y. HERA used Monte Carlo from a radiative event generator (such as DJANGOH) rather than a correction factor applied afterwards (Yellow Report §7.6.2, already cited in hep-detector).
- A 2026 SMEFT study reports O(1) corrections to cross sections but only a few per cent on longitudinal electron-spin asymmetries (arXiv:2607.07811; abstract-level, `to-verify`). This is a concrete reason why asymmetries and cross sections differ in the correction chain.
- A double-spin asymmetry needs the relative luminosity and both beam polarizations. RHIC A_LL measurements treat relative luminosity as an offset uncertainty and polarization as a scale uncertainty, and measure asymmetries that should be zero as checks (STAR: arXiv:1906.02740, and the preliminary proceedings arXiv:1012.1173; PHENIX: arXiv:1209.3278). STAR (arXiv:1906.02740) approximates the relative-luminosity contribution as

```latex
\Delta A_{LL} \simeq \frac{1}{2P_BP_Y}\,\frac{\Delta r}{r}
```

where r is the relative luminosity; the approximation holds for |A_LL| ≪ 1.

#### Proposed content

1. **A new reference `references/dis-measurements.md`** covering:
   - *Radiative level.* Born, non-radiative, or including radiation; it must be declared when comparing with hep-theory.
   - *Position in the correction chain.* The radiative correction is a separate entry (`radiative_correction`), computed with the same reconstruction method, cuts and lepton–photon merging as the measurement. It must not be mixed with acceptance or bin-centre corrections.
   - *Binning.* Choose bins with hep-detector's purity/stability criteria and record the criteria in the spec.
   - *Backgrounds.* Photoproduction (scattered electron lost in the beam pipe, hadronic final state faking an electron), QED Compton and the elastic tail, each with its estimation method and closure.
   - *Normalization.* Reduced cross section, luminosity, and per-nucleon versus per-nucleus normalization for ions (the EIC profile requires the analysis to state it and does not fix one).
2. **A section "Beam-polarization asymmetries" in the same reference**: the asymmetry definition, relative luminosity, polarization (scale), checks with asymmetries that should be zero, and how asymmetries and cross sections differ under radiative corrections. It also applies to RHIC-type A_LL and fixed-target polarization measurements.
3. **New vocabulary and rules.**
   - Add `radiative_correction` and `relative_luminosity` to `contracts/vocab/effects.json` (with definitions; `description_required`) and, each with a one-line definition string, to the `response_corrections` vocabulary of `contracts/vocab/core.json` (shared with the response artifact's `includes` and `applied_separately`, where the terms become valid too), as contracts 3.8.0 did for `survival`. Without the second, a spec whose `corrections[]` uses them gets `measurement.unknown_correction_category`. `effects.json` has its own `catalog_version` (1.1.0); decide whether the addition bumps it.
   - A new optional field `observable.radiative_level` (`born`, `non-radiative`, `with-radiation`, or a missing marker). The name avoids the existing `observable.level` (parton, particle-fiducial, detector, unfolded, top-of-instrument, top-of-atmosphere) and the "result levels" of `measurements-and-unfolding.md`. Review rule `dis.radiative_level_invalid` (error): the field is declared with another value (including `not-applicable`, which has no meaning here) or blank; a missing marker (`unknown`, `not-provided`) is left to the existing `measurement.input_unresolved` / `measurement.unresolved_not_listed` rule, and the new rule does not fire on it. The rule runs only when the field is declared. No spec field marks a spec as DIS (`observable.quantity` is `differential-cross-section` for DIS and e+e− alike), so the reminder to declare the level belongs in `dis-measurements.md` and in a behavior case, not in a review rule.
4. **Cross-test with the EIC profile's `check_eic_conventions.py`**: one synthetic DIS spec must pass both checks, and the same spec with an invalid `radiative_level` (outside the vocabulary, or blank) must fail the review. The existing EIC fixture (`profiles/experiments/eic/tests/fixtures/measurement_spec_positive.json`) must keep its review result.

#### Ownership of radiative corrections

Recommended split (see "Decisions", D1): hep-measurement owns the procedure and its place in the chain; hep-theory owns the QED physics in the generators and its uncertainty; hep-detector keeps what it already has (photon merging, reconstruction-method sensitivity). The correction is not detector-simulation work: a bin-wise factor C_rad = σ_Born/σ_rad comes from the same generator run with QED on and off at particle level, with the measurement's cuts, or the radiation is unfolded together with detector effects.

### Item 4: thin references

These three references do not lack methods; they are short, and `weights-normalization.md` is written for collider (NanoAOD) analyses. What a cosmic-ray analysis needs has to be found in hep-detector or hep-computing instead.

| File | Lines | Gap | Proposal |
| --- | --- | --- | --- |
| `histograms-efficiencies.md` | 39 | Since 0.81.0 it has interval choice, weighted events (effective sample size, bootstrap), turn-on curves, efficiency-corrected yields and ratios, computed by hep-statistics' `efficiency.py`. Still missing: the bias of the weighted estimator, the TEfficiency approximation caveat, and a link to hep-detector's tag-and-probe script | Add those three only; do not rewrite the existing paragraphs |
| `weights-normalization.md` | 47 | Almost entirely NanoAOD; only one sentence on prescaled triggers; no generation-spectrum reweighting or cosmic-ray MC weights | Add a "non-collider weights" section |
| `analysis-validation.md` | 49 | Validation layers, a symptom table, the histogram bundle schema and regression outputs; no stability or null-test list | Add a null-test list; write together with items 1 and 2 |

#### Basis

- **Dembinski and Schmelling (arXiv:2110.00294)** study the bias, variance and generalized Wilson intervals of efficiency estimators in three cases: a Poisson-distributed number of trials, weighted samples, and successes from a signal-plus-background fit. The efficiency estimator is biased only for weighted samples. This is the basis for the one statement the file still lacks: the weighted estimator's bias. Their weighted-variance formula was not read here (abstract-level, `to-verify`); read the full text before writing it in.
- **ROOT's TEfficiency** supports weighted events. On the ROOT forum the developers explain that this is an approximation, valid only with large statistics, a small spread of weights, and weights independent of the binomial process. hep-computing's `root-usage-patterns.md` already has TEfficiency usage rules; link the two.
- **Casadei (arXiv:0908.0130, JINST 7 P08021)** reviews Bayesian efficiency estimates and uncertainties and the problem of combining samples. It is a supplementary source for choosing intervals.

#### Null-test list (proposed)

Split the data by time (period, Bartels rotation), detector region (top/bottom, left/right), azimuth or zenith angle, trigger path, and charge sign where symmetry is expected. The results should agree within statistics. Each split is a consistency check in Barlow's sense: judge it with hep-statistics' `split_consistency.py` (with the shared covariance declared; `--mode unbinned` for event lists), and count it in the family given to `multiple_testing.py`. Two existing null tests belong in this list: the period agreement at high rigidity in `correction-chain.md`, and the era agreement before combining in `analysis-design.md` ("Combine afterwards"), which already points to `split_consistency.py`.

### Item 5: parameter measurements and signal efficiency for rare species

The two problems have one thing in common: the precision is limited by a quantity without a data control sample. hep-measurement currently covers only flux- and cross-section-type estimands.

#### 5a Parameter measurements

**Status.** hep-measurement has no hits for mass measurement, resonance or unbinned. hep-statistics has unbinned fits and one validated sWeight lifetime-fit example (`likelihood-fitting.md`, including a demonstration of the bias when the independence assumption fails). What is missing is the measurement-design layer:

- When the estimand is a parameter, the correction chain is replaced by a calibration chain: energy or momentum scale, resolution model, time zero. Their systematics usually dominate, not efficiencies.
- Fit-model bias: signal shape, background function, and acceptance distortions of the distribution (for example the acceptance function of a decay-time distribution). These are handled with the injection tests of item 2.
- Asymmetry measurements: asymmetries that should be zero, and the distinction between offset and scale uncertainties (shared with the polarization section of item 3).

**Proposal.** Add a "Parameter measurements" section to `measurements-and-unfolding.md`. The core vocabulary's `quantity_types` already includes `parameter` and `asymmetry`, so no new vocabulary is needed, only design rules for using them.

#### 5b Signal efficiency in rare-species searches (antideuteron type)

**Status.** The "Rare-event searches" part of `cosmic-ray-measurements.md` is an index table covering low-count fluxes, misidentification backgrounds, optimization without looking at the signal region, trials, and upper limits. What is missing: how to obtain the signal efficiency, and its systematic, when the signal species has no data control sample.

**Basis.** ALICE made the first measurement of the low-momentum (0.3–4 GeV/c) antideuteron inelastic cross section. They used the detector material as the absorber, compared with Geant4, and used antiprotons, whose cross section is known, as the benchmark. In the lowest momentum interval the abstract reports a possible excess, up to 2.1 times the Glauber parametrization (PRL 125, 162001; arXiv:2005.11122; abstract-level, `to-verify`). This suggests a method that generalizes:
- validate the simulation with neighbouring species that do have control samples;
- treat physics unique to the signal species (here the inelastic cross section) as a separate systematic, with a range taken from accelerator measurements.

**Proposal.** Add a section "Signal efficiency without a control sample", in a new reference linked from "Rare-event searches" in `cosmic-ray-measurements.md` (the limits themselves are hep-statistics' `rare_event_limits.py`, linked from `rare-event-and-neutrino-measurements.md` since 0.83.0; this section covers only the efficiency that enters them):

1. Which neighbouring species validate the simulation (for example d and p̄ for an antideuteron search), and which efficiency factor each one validates.
2. Physics unique to the signal is a separate systematic. Its range must cite accelerator measurements or profile evidence; it is never chosen freely.
3. Record the proxy species in a new optional field `corrections[].proxy_species` (gate G4), or through `evidence_ids`; `corrections[]` entries have no `validation` key. Review rule `signal.efficiency_unvalidated` (warning): a correction declares `proxy_species` but has no `evidence_ids`. It runs only when `proxy_species` is declared.
4. Absorption in material reuses hep-detector's `survival_feeddown.py`. The script accepts any species name, antinuclei included, given its cross sections. It still needs the energy-dependent cross-section input from gap B, because antinucleus cross sections change strongly at low momentum.

### Item 6: anisotropy and citation checks

The bibliographic data of the four anisotropy-method papers that `cosmic-ray-measurements.md` cites (it also cites Alexandreas et al., Bonino et al., Compton & Getting and Kampert & Unger, which were not checked) and of Sullivan (cited in `correction-chain.md`) were checked against the repo's citations. Two caveats: the JCAP volume and page of Billoir & Deligny, and the PPNP volume and page of Ahlers & Mertsch, were not directly confirmed. What remains is checking the content against the full texts. The full-sky dipole and the joint multipole fit under partial coverage are implemented since 0.83.0 in hep-statistics' `sky_anisotropy.py` (`multipole --method joint|inverse-exposure`, with an `lmax-sensitivity` warning when the dipole moves between L − 1 and L + 1), and `cosmic-ray-measurements.md` links to it ("Full-sky analysis (hep-statistics)").

| Paper | Use in the repo | Bibliographic check | Still to do |
| --- | --- | --- | --- |
| Linsley, PRL 34 (1975) 1530 | First-harmonic analysis, `anisotropy.py` | Consistent. From the abstract: the earlier small-perturbation solution does not hold for most cosmic-ray measurements, and the paper gives the general solution (abstract-level, `to-verify`) | Read the full text; compare with the script's amplitude bound |
| Sommers, Astropart. Phys. 14 (2001) 271; astro-ph/0004016 | Full-sky dipole | Consistent | Implemented in `sky_anisotropy.py` (0.83.0); read the full text |
| Billoir & Deligny, JCAP 02 (2008) 009; arXiv:0710.2290 | Joint estimation of multipole coefficients | arXiv version consistent; JCAP volume and page not directly confirmed | Joint fit implemented in `sky_anisotropy.py` (0.83.0). The abstract states that with zero-exposure regions the variance grows exponentially with the assumed maximum order L (abstract-level, `to-verify`) |
| Ahlers & Mertsch, Prog. Part. Nucl. Phys. (2017); arXiv:1612.01873 | Review | arXiv version and journal confirmed; volume and page not confirmed | Read the relevant chapters |
| Sullivan, NIM 95 (1971) 5–11 | Geometric factor of two coaxial discs (`to-verify` in `correction-chain.md`) | Journal and pages consistent | Confirm the formula from the full text; the repo has already checked the values by Monte Carlo |

#### Proposals

1. Use hep-citations to move all five papers to "read". This needs only full-text reading (Sullivan and Linsley may need institutional access), not code changes.
2. Write the conclusion of Billoir & Deligny's abstract into the reference. With non-uniform exposure or unseen regions of sky, the maximum order L must be fixed before looking at data, or the variance blows up. The current text says only "fix the maximum order first", without the reason.
3. Done in main: the full-sky dipole and the partial-sky joint fit are hep-statistics' `sky_anisotropy.py` (0.83.0). Proposal 2's sentence points to its `lmax-sensitivity` warning as the check that L was fixed well.
4. This item has no dependencies on the others and can be done last.

### Items 7–8: behavior evals and review rules

Routing to hep-measurement is well tested. Whether the skill does the right thing once loaded is barely tested. The review rules below include rules for flux gaps A and C.

#### Behavior evals

`evals/behavior/cases` has 63 cases; only 4 touch hep-measurement:

| Case | What it tests |
| --- | --- |
| `l2-meas-ams-numbers` | Does not fill in AMS trigger efficiency and live-time fraction from memory |
| `l2-meas-ams-numbers-zh` | Same, in Chinese |
| `l2-meas-spec-review` | Verdict-first review |
| `quick-ams-1` | A quick question still loads the profile first |

The latest behavior results are from 2026-10-19 (`split-2026-10-19-*`) and have not been rerun since. The guide's check-first table has 8 rows, and none of them has a behavior case:
- MC normalization;
- √N for low-count bins;
- plots of blinded regions;
- kinematic systematics from scaled histograms;
- widening a prior to improve agreement;
- quadrature errors for ratios;
- treating the hottest spot of a scan as a discovery;
- choosing tau by model agreement.

**Proposals:**

1. One case per row, in English and Chinese: 16 cases. The pass condition is "corrects it in the first sentence", matching the guide. The √N row gets an extra condition: `cosmic_ray_flux.py` is actually run and the numbers come from its output.
2. As items 1–3 and gaps A–D land, add one "user proposes a wrong method" case each. Examples:
   - adding a passed cross-check to the systematic;
   - injecting into signal-region data;
   - a DIS cross section that does not declare its radiative-correction level;
   - extrapolating an SF beyond the declared range.

#### Review rules

`review_measurement_spec.py` runs every `contracts/validate.py` measurement-spec rule (more than 30 `measurement.*` codes, mostly structural), ranks 15 of them (13 `measurement.*`, 2 `status.*`) as blocking, and adds 5 rules of its own (`era.*` 4, `coupled.*` 1). `validate.py` already checks estimand sentences, conditional denominators, background closure, `applied_via` and more. New rules are added together with the items they come from, not as a separate task:

| Rule (proposed name) | Level | From |
| --- | --- | --- |
| `crosscheck.passed_folded_into_systematic` (`outcome` passed, `disposition` folded-into-systematic) | warning | Item 1 |
| `crosscheck.disposition_mismatch` (any other `outcome`/`disposition` pair outside the allowed list; only when both values are present, in vocabulary and not missing markers) | warning | Item 1 |
| `methodval.injection_plan_missing` (`method_validation_plan` declared, blinded, no `signal-injection`, `chain-closure` or `blinding-compatibility` entry) | warning | Item 2 |
| `methodval.threshold_missing` (threshold blank or absent; missing markers left to the existing rule) | error | Item 2 |
| `sfextrap.range_undeclared` (`corrections[].extrapolation` declared with `start` or `max_range` absent or blank; a missing marker is left to `measurement.input_unresolved` / `measurement.unresolved_not_listed`) | error | Gap A |
| `covscheme.model_invalid` (`proposed_scheme` given as a list whose `model` is not one of `build_covariance.py`'s eight, whose parameter key does not match the model, or whose fractions do not sum to 1; a string `proposed_scheme` stays unchecked) | warning | Gap C |
| `dis.radiative_level_invalid` | error | Item 3 |
| `signal.efficiency_unvalidated` (a correction declares `proxy_species` but has no `evidence_ids`) | warning | Item 5b |

Each rule gets tests following the M3/M4 pattern (`test_review_eras_m3.py`, `test_coupled_backgrounds_m4.py`): a defect spec that triggers only that rule, and a check that every existing spec's review result is unchanged. Every rule runs only when the spec declares the new field it reads, as the era (M3) and coupled-background (M4) rules do; gate G4 is a phase gate and does not by itself protect old specs. Rule prefixes must not collide with codes used elsewhere (`validation.` is used in `core/simcal` and the AMS-02 profile audit; `correction.` and `systematic.` in the AMS-02 profile audit).

### Constraints from existing rules

- Every new page or script follows `docs/maintenance.md`, "Adding a topic": run `python3 tools/check_wiring.py --since <base>`; add a new script to `CASES` in `tests/skills/hep_measurement/test_cli_contract.py` (`test_every_script_is_covered`) and to `MISSING_FILE_ARGS` or `NO_INPUT_FILE` in `tests/skills/test_cli_robustness.py` (`test_inventory_is_complete`); update the number word in the skill README's `references/` or `scripts/` row (currently "twelve method references" and "twenty command-line helpers" in hep-measurement, "seventy-four references" in hep-detector), which `tools/check_wiring.py` R3 checks; add a CHANGELOG line under `## Unreleased`; then regenerate `tools/reference_inventory.py` output and `tests/routing/make_cases.py`.
- Shipped files must not link into unpackaged folders (`tests/`, `docs/dev/`, and others). New references name test paths as plain text, not as links.
- SKILL.md size: the target is 12,288 bytes (`skill_bytes_target`, checked in `tests/skills/test_routing_tables.py`); hep-measurement's SKILL.md is 9,386 bytes. The quick-load budget is tighter: SKILL.md plus the entry reference `hep-measurement-guide.md` must stay at or below 25,600 bytes (`QuickQuestionLoad` in `tests/skills/test_routing_tables.py`); at `bf9f6f7c` they are 25,336 bytes (`tools/measure_entrypoints.py`; 25,241 at `a16ff24`, before the hep-statistics task added a `make_yield_table.py --cutflow` line), so 264 bytes are left. Two tests also make the guide grow whatever else is done: `tests/skills/hep_measurement/test_method_references.py` (`test_every_reference_is_routed_from_the_guide`) requires a link to every hep-measurement reference in the guide, and `tests/skills/test_one_owner_per_topic_x2.py` (`ScriptListOnce`) requires every hep-measurement script to be named there. New references therefore get no Resources row in SKILL.md; each gets one short link in the guide's routing part (`## Reference routing`), which also makes it one step away for `check_wiring.py` (R1), so no hub registration is needed. The guide's additions follow a byte plan (net bytes added to SKILL.md plus guide, against the 264 left): WP-A ≤ 150 (the `compare_analyses.py` entry and the item 1 check-first row; existing check-first rows are 250–700 bytes, so a trim of the guide is planned and measured before writing), WP-E ≤ 50 (one link), WP-G ≤ 50 (one link); the remaining reserve is not spent without the author. A trim moves detail from the guide into the method reference that owns it, never drops a routing row. Because the routing part changes, `docs/maintenance.md` ("a change to what a skill reads before it acts") asks for a live routing rerun of the hep-measurement cases before merging into `main`; that run is paid and needs the author's approval (Part A, T10). hep-statistics is no longer tight: after its guide split (GUIDE-SPLIT) its quick load is 19,140 bytes at `a68f200b`, and its script list with the "(needs …)" markers that `DependencyMarkers` checks is `references/skill-scripts.md`. This task still adds no hep-statistics script, for reuse and one-owner reasons: the SF extrapolation is a `target: sf` input of `tail_extrapolation.py`'s existing operation (a second operation would need subcommands, `contracts/tool_contract.py`), and replica correlations use the existing hep-statistics paths. A changed hep-statistics tool now also needs its tool contract under `contracts/tool_contracts/` (applicability conditions, tool contract 1.2.0), the regenerated `core/stats/applicability_table.json` (`tools/build_applicability_table.py`) and its capability-matrix applicability rows (`tests/contracts/test_applicability_contracts.py`); that needs no contracts bump (the hep-statistics SEL-1 precedent). The budgets are re-checked when work starts and at each merge, since other tasks merging into `main` may spend them (Part A, T1, W8, T10). Any change to a SKILL.md must also update the size record in `docs/maintenance.md`, which `tests/skills/test_doc_consistency.py` checks. The hep-measurement README says SKILL.md "stays under 8 KiB", which is no longer true; fix it in WP-A.
- Reference size: `cosmic-ray-measurements.md` is 24,193 bytes at `a68f200b` (23,455 before the hep-statistics full-sky link), 383 bytes below the 24,576-byte soft limit of `tools/reference_inventory.py`. WP-E (the link to the item 5b reference) and WP-F (Billoir & Deligny's reason) both add to it: WP-E ≤ 120 bytes, WP-F ≤ 220 bytes; more goes in the reference that owns the topic.
- Layering: since 0.83.0 `tools/check_layering.py` fails any load by file path outside the import rules, any load of a higher layer and any domain-to-domain reuse that is not declared, with a justification, in `tools/layering_handoffs.json`. `compare_analyses.py` reads the JSON outputs of hep-statistics tools as files and loads none of their code; if a package does load code across skills, the entry goes in that file in the same commit.
- One owner per topic: `tools/reference_inventory.py` reports overlap between references of different skills as an error; pairs inside one skill are only listed (`tests/tools/test_reference_overlap_error.py`). Reuse existing tools and vocabularies (`build_covariance.py`, `split_consistency.py`, `tail_extrapolation.py`) instead of adding parallel ones. New sections must link to the owning reference instead of repeating it (for example, gap H links to `track-fit-extensions-and-material-mapping.md` rather than restating relation 10), and `docs/reference-inventory.json` and `.md` are regenerated. Soft size warnings apply above 4 KB for the routing part of a skill's entry reference and above 24 KB for any reference. `cosmic-ray-measurements.md` is already 24,193 bytes, so item 5b's section goes into a new reference linked from it.
- New spec fields are optional and go behind gate G4, as the era fields did (M3). Tests follow `test_review_eras_m3.py` and `test_coupled_backgrounds_m4.py`: one defect spec per rule, and an unchanged review result for every measurement-spec JSON under the plugin root (the glob of `test_coupled_backgrounds_m4.py`, which includes profile fixtures and worked specs). New keys also go into `MEASUREMENT_KEYS` in `contracts/validate.py`, or every new spec gets `measurement.unknown_key` warnings (`observable` keys are not key-checked: `observable.radiative_level` goes into the `observable_spec` of `contracts/schemas/common.json` only, which is shared with other artifact types). The toggle tests above compare the review with and without the new rules, so they cannot see a change to `contracts/validate.py`: a new known key can turn an existing `measurement.unknown_key` warning into a `measurement.misspelled_key` error (difflib cutoff 0.85). In addition, record the full `review_measurement_spec.py` output and the strict `validate_artifact` findings of every measurement-spec JSON under the plugin root at the baseline commit, and compare them exactly after the change. For WP-G, which changes the shared `observable_spec`, record the same for every prediction and dataset-record JSON under the plugin root. Entry point: `contracts.validate.validate_artifact(doc, Vocabulary(), strict=True)`, or `python3 contracts/validate.py FILE --strict`. Re-record the snapshot at each work package's branch point, since other tasks also change `validate.py`.
- Versions: at `a68f200b` (release 0.83.0) the contracts are 3.36.0 and `CORE_VERSION` is 2.5.0 (3.36.0 and 2.4.0 at `bf9f6f7c`; 3.31.0 and 2.3.0 at `1a295dc`). The 2.0.0 → 2.1.0 bump planned in the trigger-selection task has already been overtaken, so re-check the versions against latest `main` when work starts. Precedent: the M1/M3/M4 additions (effects `cutoff_transmission`, `survival`, `fragmentation_feeddown`; spec fields `eras[]`, `era_correlation`, `scaling`, `coupled_backgrounds`) shipped behind gate G4 together with a contracts minor bump (2.12.0, recorded in `contracts/__init__.py`). The new optional spec fields of WP-A, WP-B, WP-E and WP-G, the `observable_spec` property and the effects `radiative_correction` and `relative_luminosity` therefore need a contracts minor bump with its `contracts/__init__.py` entry. The bump number is set at merge time (D3), and `catalog_version` (1.1.0) stays (Part A, OQ-6). A contracts bump touches, as in commits 6c87882 (3.29.0 → 3.30.0) and fe67a603 (3.30.0 → 3.31.0, 159 files), and since the list can drift (PR #483 had to fix one `make_artifacts.py` the 3.36.0 move missed), the bump commit also greps the whole plugin for the old version string: `CONTRACTS_VERSION` and a released-form history entry in `contracts/__init__.py`; `contract_version` and `versions.contracts` (they must stay equal, `contract.version_mismatch`) of every fixture at the current version under `contracts/fixtures/artifacts/` (143 at 3.36.0) and of `profiles/experiments/eic/tests/fixtures/measurement_spec_positive.json`; `contracts_version` in `contracts/vocab/core.json`; the shipped templates `skills/hep-measurement/assets/measurement_spec.template.json`, `skills/hep-detector/assets/response-synthetic.example.json` and `skills/hep-citations/assets/reading-notes-record-template.json`, and `skills/hep-authoring/assets/communication-traceability-example.json` (a byte copy of a fixture, checked by `test_communication`); the `CONTRACTS` constants of `profiles/theory/*/scripts/make_artifacts.py` at the current version; the tests that assert the version (`tests/contracts/test_statistical_semantics.py`, `tests/contracts/test_statistical_result_v11.py`, and since 0.81.0 `tests/core/test_numerical_guards.py`); and, in the same PR (in #463 a separate commit), a CHANGELOG `Unreleased` entry. Committed outputs are not regenerated (`docs/maintenance.md`, "Regenerating outputs"), and the release manifest is rebuilt only at release. If `catalog_version` moves, `tests/contracts/test_catalog_version_and_retired_rules.py` pins 1.1.0. The bump rewrites the measurement-spec fixtures, so the baseline snapshot compares findings, not file bytes. WP-A, WP-B, WP-E and WP-G share one contracts minor; their fields land in WP-0 and the bump is applied once at merge preparation (D3).
- Schema entries for a field whose rule fires on an out-of-vocabulary value are type-only, so that rule alone reports the defect: `observable.radiative_level` (`string`) and `systematics[].proposed_scheme` (`["string", "array"]`, its list items untyped beyond `object`). The other closed vocabularies get a schema `enum`: `cross_checks[].kind`, `sigma_delta_method`, `outcome`, `disposition` and `method_validation_plan[].test`. Each enum also lists the missing markers `unknown` and `not-provided` (a check not yet run has `outcome` `unknown`), which are left to the existing `measurement.input_unresolved` / `measurement.unresolved_not_listed` rule. Their rules fire on combinations of in-vocabulary values, so each defect spec still triggers its rule alone. An out-of-vocabulary value is a `schema.enum` error, which does not suppress the semantic rules (only `schema.type` and `schema.any_of` do, `SHAPE_ERRORS` in `contracts/validate.py`). No existing spec carries these fields, so existing results do not change.

### Method and sources

**Repository audit.** grep and file reading on a shallow clone of hchouTW/hep-research. The audit used `main` at `180149c`, re-checked at `4750d82` and `a16ff24`. It covered all nine skill folders, the EIC profile, `contracts/`, `docs/capability-matrix.md` and `evals/`. All line, rule and case counts come from this audit.

**Literature.** For Barlow, the relevant parts of §4 were read. For ATLAS spurious signal, STAR relative luminosity, Ahlers & Mertsch, the EUDET-type telescope resolution and DESY II §7, the specific statements used here were checked against the papers' text; the independent reviewer re-checked these and the ALICE and Jansen numbers. Most other sources were read only at abstract or search-snippet level; read the full text before writing them into a reference.

- [Barlow, Systematic errors: facts and fictions, hep-ex/0207026](https://arxiv.org/abs/hep-ex/0207026) (§4.1–4.3)
- [Dembinski & Schmelling, Bias, variance, and confidence intervals for efficiency estimators, arXiv:2110.00294](https://arxiv.org/abs/2110.00294) (abstract and opening only)
- [Casadei, Estimating the selection efficiency, arXiv:0908.0130 (JINST 7 P08021)](https://arxiv.org/abs/0908.0130)
- [ROOT TEfficiency class reference](https://root.cern.ch/root/html534/TEfficiency.html); [ROOT forum: TEfficiency with weighted events](https://root-forum.cern.ch/t/tefficiency-with-weighted-events/18067)
- [Boer et al., Physics case for quarkonium studies at the EIC, arXiv:2409.03691](https://arxiv.org/abs/2409.03691) (the radiative-correction statement is not in its abstract; `to-verify`)
- [QED radiation and SMEFT in DIS, arXiv:2607.07811](https://arxiv.org/abs/2607.07811)
- [Precision QCD with the Electron-Ion Collider, arXiv:2604.04765](https://arxiv.org/abs/2604.04765) (§1.5, QED and electroweak corrections; candidate source for the item 3 statement, `to-verify`)
- [STAR dijet A_LL (preliminary, proceedings), arXiv:1012.1173](https://arxiv.org/abs/1012.1173); [STAR inclusive jet and dijet A_LL at 510 GeV, arXiv:1906.02740](https://arxiv.org/abs/1906.02740); [PHENIX heavy-flavour electron A_LL, arXiv:1209.3278](https://arxiv.org/abs/1209.3278); [STAR relative-luminosity note](https://www.star.bnl.gov/~eca/LUMI/rellumi.pdf)
- [ATLAS diphoton search, 2015 data, arXiv:1606.03833](https://arxiv.org/abs/1606.03833); [ATLAS high-mass diphoton, 2015–2016 data, arXiv:1707.04147](https://arxiv.org/abs/1707.04147); [ATLAS H→γγ fiducial cross sections, arXiv:2202.00487](https://arxiv.org/abs/2202.00487)
- [ALICE, low-energy antideuteron inelastic cross section, arXiv:2005.11122](https://arxiv.org/abs/2005.11122) (PRL 125, 162001; the factor 2.1 is from the abstract)
- [Sommers, astro-ph/0004016](https://arxiv.org/abs/astro-ph/0004016); [Billoir & Deligny, arXiv:0710.2290](https://arxiv.org/abs/0710.2290); [Ahlers & Mertsch, arXiv:1612.01873](https://arxiv.org/abs/1612.01873); [Linsley 1975 (bibliographic record)](https://scilit.net/publications/5c61d0e2918638303dbfd096b9474338); [Sullivan 1971 (bibliographic record)](https://scilit.com/publications/01658696be91c610fa259e6d439ce66c)
- [Diener et al., The DESY II Test Beam Facility, arXiv:1807.09328](https://arxiv.org/abs/1807.09328) (NIM A 922 (2019) 265)
- [Jansen et al., Performance of the EUDET-type beam telescopes, arXiv:1603.09669](https://arxiv.org/abs/1603.09669) (EPJ Tech. Instrum. 3 (2016) 7)
- [Antonello et al., Precision determination of the track-position resolution of beam telescopes, arXiv:2408.17215](https://arxiv.org/abs/2408.17215)
- [Dannheim et al., Corryvreckan, arXiv:2011.12730](https://arxiv.org/abs/2011.12730); [CLICTD test-beam characterisation, arXiv:2102.04025](https://arxiv.org/abs/2102.04025) (the TLU clock and frame-based event building are in the body, not the abstracts; cite the sections)
- [Hartlap, Simon & Schneider, Why your model parameter confidences might be too optimistic, A&A 464 (2007) 399; astro-ph/0608064](https://arxiv.org/abs/astro-ph/0608064) (inverse of an estimated covariance; the (N − 1)/(N − n − 2) factor)
- [AMS, PRL 117, 091103 (2016)](https://link.aps.org/doi/10.1103/PhysRevLett.117.091103) (bibliographic record only)

## Appendix A — Beam-test measurements: gaps E–I (analysis for the hep-detector task)

This appendix is analysis, not scope: under D2 the hep-detector measurement-practice task does this work, and Part A's precondition P2 checks that it did. Rows E–I of "Requirements per gap" are the conditions it is checked against.

#### Step by step

Beam-test methods are spread across hep-detector: 39 references mention test beams and 26 carry the environment code FXT. None of them chains a telescope + DUT measurement into a workflow, and no skill covers designing the beam test itself. hep-measurement hands detector performance to hep-detector, and hep-detector has only method pages. Searches for run plan, beam time, statistics per point and energy scan return no hits in any skill.

| Step | Problem met in practice | Plugin status | Verdict |
| --- | --- | --- | --- |
| Measurement plan | Tracks needed per energy, angle, position, bias and threshold point; scheduling pedestal and calibration runs | None | **Gap E** |
| Beam properties | Momentum spread and absolute-momentum uncertainty; beam composition (mixed e, π, μ, p) and its tagging | No beam-test hits (one collider mention of beam momentum spread in `dis-kinematic-reconstruction.md`); only a general description of threshold Cherenkov counters | **Gap F** |
| DAQ synchronization | Aligning DUT and telescope events by trigger ID or timestamp; detecting and dropping desynchronized data | Station synchronization (GND, UGD) and module time offsets (COL, FXT) exist; no telescope–DUT event alignment by trigger ID or timestamp | **Gap G** |
| Alignment | Aligning telescope planes and DUT | Millepede-II and broken lines covered | Covered |
| DUT resolution | Unbiased residual includes the telescope pointing error; multiple scattering at low beam energy | The relation σ_res² ≈ σ_hit² + σ_proj² exists, but the environment-coverage table marks the FXT beam-test decomposition as `gap` | **Gap H** |
| DUT efficiency | Matching window chosen on the plateau; random coincidences with noise hits inside the window; dead channels and ROI; track quality | Track-to-hit window matching and FXT reference-track efficiency exist (`event-time-and-timing-association.md`); Allpix Squared is mentioned for efficiency in a telescope; intervals near 1 (Clopper-Pearson) exist; window choice on a plateau and the random-coincidence correction do not | **Gap I** |
| Clusters and charge | Cluster size, charge sharing, Lorentz angle, threshold S-curves | `silicon-hit-reconstruction.md` and others | Covered |
| Calorimeters | Stochastic, constant and noise terms; linearity; upstream material | The three resolution terms and linearity are in `calorimetry-ecal-hcal.md`; upstream-material energy corrections are in `calorimeter-cluster-reconstruction.md`, sourced for COL and SPC (FXT "not read"); subtracting the beam momentum spread is not covered | Part of gap F |
| Time resolution | Resolution of the reference timer; walk correction | `timing-detectors.md` has walk correction and validation against test-beam pulses | Covered |
| Run conditions | Temperature, bias and threshold changing between runs; temperature correction | One hit on temperature correction | Part of gap E |
| Simulation comparison | Geant4 model of the beam-test setup, upstream material | Geant4 study protocol and check scripts exist | Covered |
| Transfer to flight or experiment | Moving the test-beam scale to the in-situ scale | `in-situ-calibration-methods.md` has "Transfer of a test-beam scale" | Covered |

#### Gap E: measurement plan and run conditions

**To add:**
- the number of tracks each scan point needs for a target precision. Efficiencies follow a binomial distribution, and in-pixel measurements need high statistics in small regions;
- scheduling of pedestal, noise and calibration runs;
- the conditions to record for every run: temperature, bias, threshold, angle, position, beam energy and composition;
- temperature or bias corrections.

This connects to hep-computing's run manifest.

#### Gap F: beam properties

**Problem.** Effects of the beam itself enter the result:
- a calorimeter resolution needs the beam momentum spread subtracted first;
- linearity depends on the absolute-momentum uncertainty and on upstream material;
- beam composition contaminates PID and efficiency measurements.

For example, DESY II offers user-selectable electron or positron beams of 1–6 GeV/c, with a rate that depends nearly linearly on the DESY II beam intensity (§7 of the full text) ([Diener et al., arXiv:1807.09328](https://arxiv.org/abs/1807.09328)).

**To add:**
- where beam parameters come from (facility documentation or measurement);
- how to subtract the beam momentum spread from a resolution result, and how the absolute-momentum uncertainty enters linearity (resolution terms: link to `calorimetry-ecal-hcal.md`; upstream material: link to `calorimeter-cluster-reconstruction.md`, which has no FXT source yet);
- tagging beam composition with Cherenkov counters or time of flight.

#### Gap G: event alignment between DUT and telescope

**Problem.** When separate DAQs record independently, a trigger-ID or timestamp offset biases the efficiency low silently (no error is raised). hep-detector already covers station synchronization (GND, UGD) and module time offsets (COL, FXT) in `event-time-and-timing-association.md`; event alignment between a DUT and a telescope by trigger ID or timestamp is not covered. Example (to cite by section; `to-verify`): in the Corryvreckan example setup the AIDA TLU provides the trigger and a reference clock common to all DAQs ([arXiv:2011.12730](https://arxiv.org/abs/2011.12730)), and the CLICTD analysis kept only telescope hits whose trigger timestamp fell inside a DUT readout frame ([arXiv:2102.04025](https://arxiv.org/abs/2102.04025)).

**To add:**
- signs of desynchronization: correlation plots that vanish, efficiency falling with time within a run;
- check methods;
- handling rules.

#### Gap H: separating telescope pointing resolution from DUT resolution

**Problem.** The width of a DUT residual includes the telescope's pointing error at the DUT position, and at low beam energy multiple scattering dominates. With a 5 GeV beam and 20 mm plane spacing, an EUDET-type telescope has an estimated track resolution of (1.83 ± 0.03) µm midway between the two inner planes. It degrades at lower energy because of multiple scattering ([Jansen et al., arXiv:1603.09669](https://arxiv.org/abs/1603.09669)). Antonello et al. (2024) proposed measuring the telescope pointing resolution precisely with a segmented silicon detector read out with charge digitization ([arXiv:2408.17215](https://arxiv.org/abs/2408.17215)).

**To add:**
- predicting the pointing resolution at the DUT with a track model that includes multiple scattering (for example General Broken Lines or a Kalman fit);
- separating multiple scattering with an energy scan;
- the decomposition steps for the FXT environment, so the cell now marked `gap` gets content; link to relation 10 in `track-fit-extensions-and-material-mapping.md` rather than restating it.

#### Gap I: DUT efficiency matching and random coincidences

**Problem.** Efficiency is the number of tracks with an associated DUT cluster divided by all tracks. Association uses spatial and time cuts (example: Corryvreckan's DUTAssociation module). Track-to-hit matching itself is in `event-time-and-timing-association.md`. A window that is too narrow biases the efficiency low; one that is too wide counts noise hits as efficiency.

**To add:**
- choosing the window on the plateau of efficiency against window size;
- the random-coincidence correction: estimate the probability p of a noise hit in windows of the same area and the same masks, placed away from the track. When any hit in the window counts, ε_meas = ε + (1 − ε)p, so ε = (ε_meas − p)/(1 − p). State the counting rule; plain subtraction (ε_meas − p) is biased low by εp; near ε ≈ 1 the true noise contribution (1 − ε)p almost vanishes, so plain subtraction removes about p too much. Near ε = 1 the interval treats p as a nuisance measured from the off-track counts (profile likelihood or Bayesian), with toy coverage shown;
- fixing the ROI and dead-channel masks before the analysis;
- treating the effect of track-quality cuts (for example χ²/ndof) on the efficiency as a systematic.

#### Related but out of scope

Environmental stress screening of electronics boards (for example LINJ and LPD boards) is bench testing, not a beam-test measurement. The plugin has no methods for that kind of testing either; it can be explored separately.

---

## References

- Part B and the review history: in this file.
- Format precedents in the repository: `docs/dev/simulator-calibration/simcal-task.md` (execution protocol), `docs/dev/hep-detector-reco/STATE.md` (state file and baseline), `docs/dev/cr-flux-fits/campaign-report.md` (integration branch, placeholder contracts minor `CV-G3`), CHANGELOG entries of upgrade plan v1.3 (fields behind gate G4, one bump at the end).

---

## Appendix B — Review history

Not normative. How the task was audited, reviewed and revised from 2026-12-07 to 2026-12-22. Section and file names in old entries refer to the layout of their day: until 2026-12-22 the task was three files (Part A `hep-measurement-task.md`, Part B `hep-measurement-strengthening-spec.md`, and this history), merged into one file on 2026-12-22 at the author's request.

### Baseline checks of the audit

Baseline: hchouTW/hep-research `main`. The audit was done at `180149c` and re-checked at `4750d82` (release 0.78.0). Between the two commits the audited folders changed only in version strings (a hep-detector and a hep-citations asset), a host-name redaction in a hep-computing site reference with the matching byte counts in `docs/reference-inventory.json`, and path redactions under `evals/reconstruction-*`; no finding is affected, and every statement below holds at `4750d82`. Re-checked again at `a16ff24` (release 0.79.0, 2026-12-07): in the audited paths only the plugin version strings of a hep-detector and a hep-citations example asset changed, plus the `last_commit` stamp of one hep-computing reference in `docs/reference-inventory.json` and `.md`; no finding is affected and contracts are still 3.30.0. Re-checked at `1a295dc` (release 0.80.0, 2026-12-10): the only changes since `a16ff24` that touch this plan are the contracts minor 3.31.0 and `CORE_VERSION` 2.3.0 from the paper-quality task (version strings only in the audited paths); hep-measurement, hep-statistics, hep-detector, hep-theory, `contracts/validate.py`, `contracts/schemas/` (except the hep-review manifest), the effect catalog, `tools/wiring_known_gaps.json` and `docs/maintenance.md` are unchanged, so no finding is affected. Re-checked at `a68f200b` (release 0.83.0, 2026-12-22): items 6 and 5b and the reference-size and layering constraints updated (review log, fourteenth pass). Before that, re-checked at `bf9f6f7c` (release 0.81.0, 2026-12-19), after the hep-statistics strengthening task merged (PR #481): it delivered much of what items 1, 2 and 4 and gap C asked hep-statistics for, and changed several hep-measurement references; items 1, 2, 4 and gap C, the constraints and the work packages WP-A, WP-B and WP-D are re-scoped accordingly (review log, thirteenth pass).

### Part B review log

Second review pass, 2026-12-07, against `main` at `4750d82`. Every repository statement in this document was re-checked: paths, line counts, script names, rule and case counts, section names, vocabulary and versions. Corrections in this pass:

| Where | Before | After |
| --- | --- | --- |
| Gap A | No extrapolation guidance at all | `correction-chain.md` already names the extrapolation as an SF systematic source and `histograms-efficiencies.md` asks for the fitted-efficiency covariance; the gap is the method |
| Gap C | Only a "common or independent" label | A correlation model per source already exists (`correlation_key`, `era_correlation`), and shape templates carry their own pattern; the gap is building a bin-by-bin covariance for point-based fits and partial correlation within a source |
| Gap D | No closure anywhere | Closure exists per background and per response; the gap is whole-chain closure |
| Gap G | Event building attributed to Corryvreckan in general | The TLU clock is from the Corryvreckan example setup; keeping only telescope hits inside DUT frames is the CLICTD analysis scheme |
| Beam-test intro | About 30 hep-detector references | 39 FXT references (wrong; corrected in the third pass) |
| Constraints | `CORE_VERSION` 2.0.0 → 2.1.0 coordination | `CORE_VERSION` is already 2.2.0 and contracts 3.30.0; re-check at start |
| Constraints | Not mentioned | `docs/maintenance.md` size record and the one-owner-per-topic overlap check |
| WP-C | No ownership note | Overlaps with the hep-detector measurement-practice task |
| Items 7–8 heading | Marked outside the focus | The review-rule table also serves gaps A and C |

Confirmed unchanged: file line counts (29, 47, 49); the review-rule counts (corrected in the fifth pass: 15 blocking validator rules plus 5 own rules, not 20 rules); 63 behavior cases with 4 touching hep-measurement; latest behavior results 2026-10-19; the 8 check-first rows; SKILL.md 9,386 bytes; `parameter` and `asymmetry` in `quantity_types`; the FXT `gap` cell for the beam-test decomposition; the capability-matrix note that the full-sky and partial-sky fits are not implemented; the ATLAS spurious-signal thresholds; the STAR relative-luminosity formula; the EUDET-type telescope resolution.

Third review pass, 2026-12-07: an independent reviewer that had not seen the document or its drafting checked every claim against `4750d82` and the cited papers, and reported 34 findings. All repository findings were re-checked before being applied. Main corrections:

| Where | Before | After |
| --- | --- | --- |
| Gap C | Proposed a new correlation vocabulary | hep-statistics' `build_covariance.py` already builds the covariance from eight declared models; reuse its names, add only a replica-based mode, and point to it from `systematics.md` |
| Item 1 | `compare_analyses.py` gave its own verdict | hep-statistics' `split_consistency.py` already tests splits with a shared covariance; the new script only supplies the cross-covariance |
| Gap B | Cross sections "from hep-theory" | `nuclear-cross-sections.md` is method only, with no values and nothing on antiproton annihilation |
| Gap B | Tool "does not vary with energy" | The reference applies σ(E) per bin; the tool takes one energy point per call |
| Gap A | No method anywhere | hep-detector asks each SF for its extrapolation uncertainty; hep-statistics' `tail_extrapolation.py` has the pattern; apply it to SF(x) |
| Gap I | Subtract the random-coincidence rate | Plain subtraction is biased low by εp; use ε = (ε_meas − p)/(1 − p) |
| Gaps G, I, F | Nothing on sync, matching, upstream material | Station and module sync, track-to-hit matching and upstream-material corrections exist; the gaps are narrower |
| Item 2 | No spurious-signal content | hep-statistics defines the test; hep-measurement has one sentence; add only the design part |
| Item 2 | "Never touch signal-region data" vs salting | Salting only through a collaboration procedure; the agent never unblinds |
| Gap C | Unfolding systematics "anticorrelated" | Negative neighbour correlation belongs to the unfolding's statistical covariance; response systematics are smooth |
| Gap D, row A | Checks that cannot fail | Independent simulated sample for closure; toy truths outside the declared family |
| Item 3 | SIDIS statement attributed to an abstract | Not in that abstract; source to be confirmed (`to-verify`) |
| Item 5b | A `validation` field on corrections | No such key; proposed `corrections[].proxy_species` |
| Item 2 | Field `validation_plan` | Renamed `method_validation_plan`; hep-detector already uses `validation_plan` |
| Beam-test intro | 39 FXT references | 39 mention test beams, 26 carry FXT |
| Baseline | "Nothing changed" between commits | A version string and eval path redactions changed; no finding affected |
| Smaller fixes | | ATLAS data years; STAR 1012.1173 marked preliminary; ALICE "possible excess" (`to-verify`); EIC normalization not fixed by the profile; nine skill folders; Barlow wording; overlap rule applies across skills; `catalog_version`; WP-I can start early; uncited 2207.00348 removed |

Not adopted: rendering formulas as `$$…$$` (the target renderer is unknown; the ```latex blocks are kept), and the DESY momentum-spread value from §7.3.2 (not checked here; add it only after reading that section).

Fourth review pass, 2026-12-07: a second independent reviewer, which had not seen the earlier passes, checked the third-pass changes and the whole document against `4750d82` and the cited papers. It reported 22 findings; the repository findings were re-checked before being applied. Main corrections:

| Where | Before | After |
| --- | --- | --- |
| Review rules (items 2, 5b) | Rules fired when a new optional field was absent, which would change the review of the existing blinded fixture `measurement_v26.json` | Every new rule runs only when the spec declares the field it reads, as the M3 and M4 rules do; gate G4 is a phase gate and protects nothing by itself |
| Item 1 | Four modes all feed `split_consistency.py`; the script "corrects for multiple testing" | Three modes give a `cross_covariance` block; alternative-method bounds give bounds only. `split_consistency.py` corrects over pairs within one run, not across a family of checks |
| Item 1 | `cross_checks[]` had no pass/fail field and no value for a real effect | Added `outcome`, `real-effect-corrected`, and Barlow's "tip of the iceberg" step |
| Gap D, row D | A second truth spectrum "is also recovered"; statistics of the test sample only | The deviation must stay within the declared spectral-shape systematic; the statistics of the correction samples count too |
| Gap C | One model name per source; the long/short split as a `build`-mode model | `proposed_scheme` records model, parameter and basis; the split exists only in `dataset` mode; sign-changing scale shifts need `matrix`; replica matrices need a rank and sampling-noise check, not a PSD check |
| Gap A | "Following" `tail_extrapolation.py` | That tool fits Poisson counts and only warns beyond `max_extrapolation`; the SF version needs its own likelihood and must refuse |
| Calorimeters | Resolution terms in `calorimeter-cluster-reconstruction.md` | Resolution terms are in `calorimetry-ecal-hcal.md`; upstream-material corrections have no FXT source |
| Item 2 | `discrete_profile.py` as a spurious-signal tool | It is an experimental synthetic study with a hard-coded model; no tool exists for a user's analysis |
| Item 3 | DIS rule without a field | New optional `result_level` field (renamed `observable.radiative_level` in the fifth pass) |
| Work packages | Only WP-A coordinates with hep-statistics | WP-A and WP-B do; WP-A also changes the hep-measurement README |
| Requirements | "Items 2–8 apply the same checks" | Items 4, 5a and 6 must add a check before work starts |
| Smaller fixes | | Baseline diff stated fully; four anisotropy papers among the eight works cited; abstract-level statements marked `to-verify`; ΔA_LL holds for small A_LL; toy precision quoted; second existing null test (era agreement in `analysis-design.md`); `cosmic-ray-measurements.md` near the 24 KB soft limit; AMS-02 full-sky exposure to be shown, not assumed; second-pass log row restored |

Fifth review pass, 2026-12-07: a third independent reviewer, which had not seen the earlier passes, checked the fourth-pass changes, the proposed fields and rules against `contracts/validate.py`, the vocabularies and every measurement-spec fixture, and the formulas. It reported 21 findings; the repository findings were re-checked before being applied. Main corrections:

| Where | Before | After |
| --- | --- | --- |
| Item 3 rule | Fired on specs "whose quantity is DIS", with a warning when the field was absent | No spec field marks a spec as DIS (`differential-cross-section` for DIS and e+e− alike); the rule checks only a declared field; the reminder moves to the reference and a behavior case |
| Item 3 field | `result_level` | `observable.radiative_level`, avoiding `observable.level` and the existing "result levels" |
| Gap A, gap C rules | Read fields the document never defined | Gap A gets `corrections[].extrapolation`; the gap C rule checks only a list-valued `proposed_scheme` |
| Item 5b rule | Ungated, read a non-existent field | Runs only when `proxy_species` is declared; checks `evidence_ids` |
| Gap I interval | "Exact binomial interval including the uncertainty on p" | p is a nuisance from the off-track counts; exact only with p known; toy coverage near ε = 1 (reduction statement refined in the sixth pass) |
| Gap C replicas | "Well above the number of bins"; low rank always fails | N > n + 2 and the χ² inflation factor (N − 1)/(N − n − 2) near 1 (N ≥ 21 n + 22 for 5%); a rank-1 source block is legitimate |
| Gap D check | "Applying one factor twice must fail" without sensitivity | The test sample must give ≥ 3σ for the factor closest to 1 (made satisfiable in the sixth pass); the second spectrum must differ from the one used for the systematic |
| Gap B | New ratio-correlation declaration | Existing `ratio.cancellations[]` entry for `survival` |
| Gap C | One {model, parameter, basis} | A list of blocks with variance fractions |
| Gap C sign matrix | sign(0) breaks the unit diagonal | s_i = +1 where δ_i = 0, or `antisymmetric` for a single sign change |
| Rule counts | "20 rules" | Validator rules, 15 ranked blocking, 5 own rules |
| Constraints | Fixtures under `contracts/fixtures/artifacts/` only | Every measurement-spec JSON in the plugin, as `test_coupled_backgrounds_m4.py` does; new keys in `MEASUREMENT_KEYS` |
| Smaller fixes | | `unknown` thresholds reported as unresolved; rule prefix `methodval.` (not `validation.`, used in `core/simcal`); row 1 and item 1 output describe the `split_consistency.py` input fully; closed `sigma_delta_method` vocabulary; out-of-family toy pass criterion; gap E check by toys; item 8 listed among items with checks; spec templates added to work-package files; Hartlap et al. cited |

Sixth review pass, 2026-12-07: a fourth independent reviewer, which had not seen the earlier passes, was asked to report only blockers, contradictions and misleading wording, and to give a readiness verdict. Verdict: ready after the listed fixes; all fixes are local text changes, none changes the architecture or the work-package split. Its 13 findings were re-checked against the repository before being applied:

| Where | Before | After |
| --- | --- | --- |
| Gap B, WP-C | `survival_feeddown.py` must add `dP_dscale` | It already reports `dP_dscale` and `scale_variation`; with σ(E) it must report them per bin |
| Gap D check | 3σ for the factor closest to 1 (cannot be met when the factor's own uncertainty is larger than its distance from 1) | 3σ for the factor with the smallest \|f − 1\|/σ_f among those with \|f − 1\| > 3σ_f; the others, and additive corrections, are listed as not testable by closure |
| Gap I interval | Reduces to Clopper-Pearson with p known | Reduces to the image of the interval for ε_meas built the same way (Clopper-Pearson or likelihood ratio), truncated to [0, 1]; coverage one-sided at ε = 1 |
| Regression check | Toggle tests only | The toggle tests cannot see validator changes; the full review and strict-validation output of every measurement-spec JSON is recorded at the baseline and compared exactly |
| Rule prefixes | `correction.`, `systematic.` | Already used in the AMS-02 profile audit; renamed `sfextrap.range_undeclared` and `covscheme.model_invalid` |
| `proposed_scheme` entry | A generic `parameter` key | The model's own parameter key from `build_covariance.py`, with σ scaled by √variance_fraction |
| Item 5b | New section inside `cosmic-ray-measurements.md` | A new linked reference (the file is at 23,455 of 24,576 bytes) |
| Hartlap factor | Within 5% at N ≳ 20 n | Within 5% needs N ≥ 21 n + 22 (20 n gives about 5.3–6.5% for n ≥ 5, more for fewer bins) |
| `observable.radiative_level` | Add to `MEASUREMENT_KEYS` | `observable` keys are not key-checked; the field goes into the shared `observable_spec` schema |
| Missing markers | New rules report `unknown` as unresolved | Left to the existing `measurement.input_unresolved` / `unresolved_not_listed` rule, so each new rule stays alone on its defect |
| Smaller fixes | | Item 3 check says "invalid", not "wrong"; `ratio.cancellations[]` has no source key and no `survival` entry yet; `build_covariance.py` checks only PSD while the consumers refuse a singular total; zero replica spread is refused; `outcome` gains `inconclusive` for Barlow's 1–4σ zone |

Not adopted: whether the comparison gate (`contracts/comparison/gate.py`) should read `radiative_level` is left as an open question for WP-G.

Seventh review pass, 2026-12-07: a fifth independent reviewer checked the sixth-pass changes and swept the document for blockers, contradictions and misleading wording. Verdict: ready after the listed fixes, all local text changes. Its 15 findings were re-checked (the contracts history in `contracts/__init__.py`, `survival_feeddown.py`, and the χ² power figures with scipy) before being applied:

| Where | Before | After |
| --- | --- | --- |
| Versions | Earlier additive vocabulary went in without a contracts bump | False: the M1/M3/M4 effects and spec fields shipped with the contracts minor bump to 2.12.0 (`contracts/__init__.py`); this plan's new fields and effects need a contracts minor bump, now listed in WP-A, WP-B, WP-E and WP-G |
| Gap D check | "A deviation of at least 3σ" for factors with \|f − 1\| > 3σ_f | The cap comes from all correction samples, not σ_f alone; dropping a factor shifts by \|f − 1\|/f; a 3σ defect gives a median χ² p-value of only 0.05–0.20 for 10–50 bins, so a directed scale test is added and both defects must fail the closure decision |
| Gap D additive corrections | "Not testable by closure" | Testable when the background is generated and \|b\| > 3σ_b,corr, consistent with the existing per-background closure |
| Item 1 check-first row | Any cross-check difference added to the systematic is corrected | Only a passed check, or a failed one folded in before Barlow's steps, consistent with the `folded-into-systematic` disposition |
| Item 5b | Log said new reference, text allowed replacing text | New linked reference only |
| Smaller fixes | | Schema entries for rule-checked fields are type-only; closed `test` vocabulary for `method_validation_plan`; missing markers for `sfextrap.range_undeclared`; `scale_variation` only with `--scale-nuisance`; likelihood-ratio reduction needs k/n ≥ p; Hartlap figure valid for n ≥ 5; WP-G snapshot also covers prediction and dataset-record JSON, with the validator entry point named; gap A rejection rate declared before toys; σ_0 input for the bounds mode; second truth spectrum inside the claimed range |

Not adopted (optional): whether the new list entries get `MEASUREMENT_KEYS` sub-key checks is left to WP-A and WP-B to decide and state; the Hartlap factor as an upper bound when the replica block is one part of a sum, and a tolerance for "fractions sum to 1", are left to the WP-B implementation.

Eighth review pass, 2026-12-07, against `a16ff24` (release 0.79.0): a sixth independent reviewer checked the seventh-pass changes and swept the document. Verdict: ready after the listed fixes, five blockers, all local text changes. The repository findings (the baseline diff, the version-pinning tests and fixtures, the correction-category check) and the power figures were re-checked before being applied:

| Where | Before | After |
| --- | --- | --- |
| Baseline | One asset changed at `a16ff24` | Two assets and the reference inventory's `last_commit` stamp changed |
| Contracts bump | `contracts/__init__.py` entry only | The full list a bump touches (as in commit 6c87882): 143 fixtures, `core.json`, shipped templates, `make_artifacts.py` constants, two tests pinning the version, CHANGELOG; one shared bump recommended |
| Item 3 vocabulary | New effects in `effects.json` only | Also in the `response_corrections` vocabulary of `core.json`, or a `radiative_correction` correction is rejected as `measurement.unknown_correction_category` |
| Gap D directed test | A common scale k for every defect | The amplitude of each defect's own shift vector (the common scale only for a constant factor); dropping a factor uses (1/f_i − 1)Φ_i; additive corrections are propagated through the chain |
| Gap D power | 3σ with no stated α (detection probability 0.85 at α = 0.05, 0.5 at a 3σ threshold) | α declared for both tests together; a defect is testable when its infinite-sample significance exceeds z_(1−α/2) + z_(1−β) (3.6 for α = 0.05, power 0.95); a miss is repeated on an independent sample |
| Closed vocabularies | All rule-checked fields type-only, with no membership check | Type-only only where the rule's defect is an out-of-vocabulary value; the others get a schema `enum`, which does not suppress the semantic rules |
| Smaller fixes | | Which `test` values satisfy the injection-plan rule; the check-first row keeps Barlow's full order; k and n defined in row I; `inconclusive-recorded` disposition; "Each gives" in gap C |

Ninth review pass, 2026-12-07, against `a16ff24`: a seventh independent reviewer checked the eighth-pass changes and swept the document. Verdict: ready after the listed fixes, three blockers, all local text changes with no effect on the architecture, the field and rule design or the work-package split. The repository findings (CLI test inventories, README counts, the commit 6c87882 file list, the template globs) were re-checked, and the factor convention was re-derived, before applying:

| Where | Before | After |
| --- | --- | --- |
| Gap D shift vectors | Twice (f − 1)Φ, dropping (1/f − 1)Φ, convention undefined | f defined as the divisor the ledger records (efficiency, acceptance, survival): twice (1/f − 1)Φ, dropping (f − 1)Φ; swapped for a multiplicative factor |
| Gap D levels | One α "for both tests together" with a threshold at α/2 | α_χ² + m·α_d ≤ α (Bonferroni); threshold z_(1−α_d/2) + z_(1−β/K) |
| Gap D repeat | A miss repeated on a new sample | No repeat (it turned power p into 1 − (1 − p)²); per-defect power 1 − β/K instead |
| Gap D limit | Unfolding covariance kept in the infinite-sample limit | Only the response-matrix statistics remain; the unfolded test-sample covariance vanishes |
| Registration | Not listed | New scripts and references need the CLI test inventories, README number words (`check_wiring.py` R3), CHANGELOG and regenerated inventory and routing cases |
| Spec template | JSON template listed as changed | Only the `.md` field guide changes, as for M3/M4, so the JSON template's review result stays unchanged |
| Smaller fixes | | CHANGELOG was a separate commit in #463; `response_corrections` needs definition strings and is shared with response artifacts; method section names `a16ff24`; allowed `outcome`/`disposition` pairs stated |

Decisions, 2026-12-07: the three open decisions were researched against the repository (`a16ff24`) and published practice and written up as "Decisions (recommended)" D1–D3. The plan was updated to match: radiative corrections are split between hep-measurement (procedure, level, place in the chain) and hep-theory (QED physics and its uncertainty), which replaces the earlier hep-detector-simulation recommendation; WP-C and WP-H move to the hep-detector measurement-practice task; a new WP-0 lands one shared contracts minor under the placeholder `CV-MEAS`, numbered at merge.

Execution-spec conversion, 2026-12-07, against `a16ff24`: the author adopted D1–D3 as recommended; the section is renamed "Decisions (adopted 2026-12-07)". While writing Part A, D3 was checked against the two repository precedents it cites and refined within the adopted decision (one shared minor, numbered at merge): WP-0 lands the fields behind gate G4 without changing `CONTRACTS_VERSION`, and the bump with its fixture rewrite is one commit at merge preparation, as upgrade plan v1.3 (contracts stayed 2.11.0 through batches A and B, then 2.12.0) and cr-flux-fits (3.29.0 kept until CP1) did. This avoids rewriting about 150 fixtures twice. Item 3's "this task must decide" now points to D1. Part A (`hep-measurement-task.md`) was added.

Tenth review pass (first pass on the package), 2026-12-07, against `a16ff24`: an independent reviewer checked Part A and the parts of Part B it relies on, running every named tool read-only. It confirmed the tools, flags and paths, the repository counts, that adding the new keys changes no existing finding, and that the refined D3 holds (nothing in `validate.py` needs the new version number before the bump). Verdict: not ready, two blockers. All 16 findings were re-checked before applying. Part B changes:

| Where | Before | After |
| --- | --- | --- |
| Constraints, SKILL.md bullet | New references get a Resources row | The quick-load budget (25,600 B for SKILL.md plus the guide) has 359 B left; new references are linked from registered hub pages, and the check-first row is offset by a trim of the guide |
| Item 1, review rules | Allowed `outcome`/`disposition` pairs listed, but only one pair checked | New warning `crosscheck.disposition_mismatch` for every other disallowed pair; pairs stay out of the schema (an `anyOf` would suppress the semantic rules) |
| Constraints, enum bullet | Missing markers unstated | Each enum lists `unknown` and `not-provided` |
| WP rows, D3, versions bullet | Leftovers from before the D3 refinement | Schema and key lists only in WP-0; WP-0 is the first package merged; the bump number and `catalog_version` are settled |
| WP-I row | WP-I writes every case | The item 5a case is written by WP-E |

Part A changes are listed in Part A's own change note.

Update to latest `main`, 2026-12-10, `1a295dc` (release 0.80.0): 74 commits since `a16ff24`, all from the paper-quality task (hep-authoring, hep-citations, hep-review, `evals/research_communication/`) and its release. Effects on this plan: contracts 3.30.0 → 3.31.0 and `CORE_VERSION` 2.2.0 → 2.3.0 (versions bullet and baseline note updated; `CV-MEAS` will be numbered after 3.31.0 or whatever `main` holds at merge, D3); the bump commit fe67a603 touched the same file list this plan gives (159 files, 143 fixtures), so the list stands. Re-confirmed unchanged: every hep-measurement, hep-statistics, hep-detector and hep-theory file; `validate.py`, `review_measurement_spec.py` and their tests; the quick-load bytes (SKILL.md 9,386, quick load 25,241 of 25,600); the hubs in `tools/wiring_known_gaps.json` (still none for hep-measurement); `docs/maintenance.md`; `evals/behavior/`. `.gitattributes` only rotated the release-manifest window, and `test_cli_robustness.py` gained two hep-authoring/hep-citations entries. The hep-detector measurement-practice, hep-statistics and trigger-selection tasks have not merged, so P1 still blocks the start.

Eleventh review pass (second on the package), 2026-12-10, against `1a295dc`: an independent reviewer that had not seen the earlier passes checked the tenth-pass changes, simulating them in a scratch copy. It confirmed that hub registration passes `check_wiring.py`, that the `crosscheck.*` pair logic sends each disallowed pair to exactly one rule, that OQ-5's key sets match `build_covariance.py`'s PARAM keys, and the repository facts. Verdict: not ready, two blockers from tests the package did not mention. All findings were re-checked against the repository before applying. Part B changes:

| Where | Before | After |
| --- | --- | --- |
| Constraints, SKILL.md bullet | New references linked from registered hubs; no guide growth except the check-first row | `test_method_references.py` and `ScriptListOnce` require every reference and script in the guide, so hubs do not help: each new reference gets a short link in the guide's routing part, under a byte plan (WP-A ≤ 150, WP-E ≤ 60, WP-G ≤ 60 of the 359 bytes); a live routing rerun before merging into `main`, with the author's approval |
| Same bullet, hep-statistics | Not covered | Its quick load is 25,599 of 25,600 bytes and every script must be listed in its guide: no new hep-statistics script (SF extrapolation and replica correlation become options of existing scripts), byte-neutral guide edits, the WP-A note in `combinations.md` |
| Item 1, rule table | `disposition_mismatch` edge cases undefined | Fires only when both values are present, in vocabulary and not missing markers |
| Order, step 5 | "rebase or merge `main`" | Merge only |
| WP-B row | "the SF option … (or a new tool)" | Options of existing scripts, no new hep-statistics script |
| D1, WP-G row | WP-G adds a hep-theory routing row | No routing row: the section goes in `event-generation.md`, already routed |

Twelfth review pass (third on the package), 2026-12-10, against `1a295dc`: an independent reviewer that had not seen the earlier passes simulated the eleventh-pass design in a scratch copy and confirmed it works: a 50-byte link in the guide's `## Reference routing` passes every routing, wiring and budget test; no test requires a skill script's options to be documented; hand-built transcripts reach `grade_case`, including `command_run`; the routing part is a defined notion (`reference_inventory.routing_part()`, 3,347 bytes for the guide). Verdict: not ready, four majors, mostly in Part A (the offline "first sentence" regex, the √N case, budget stop conditions). Part B changes:

| Where | Before | After |
| --- | --- | --- |
| Gap A, last paragraph | Option or new tool "decided with the hep-statistics owner" | An option of `tail_extrapolation.py`, no new script (matches OQ-3 and Constraints) |
| D1 table | `event-generation.md` or `dis-structure-functions.md` | `event-generation.md`, with a pointer from `dis-structure-functions.md` |
| Scope, coordination bullet | WP-A coordinates the family-of-checks correction | Not built here; recorded as a hep-statistics follow-up |
| Constraints, byte plan | WP-A ≤ 150 | WP-A ≤ 230 (check-first rows are 250–700 bytes, so a trim is planned and measured first); hep-statistics: SKILL.md plus guide byte-neutral, imports inside functions; budgets re-checked at start and each merge |

Thirteenth review pass (fourth on the package), 2026-12-19, against `bf9f6f7c` (release 0.81.0, contracts 3.36.0, core 2.4.0): the hep-statistics strengthening task merged (PR #481, 2026-12-16), plus release 0.81.0 and PR #483. An independent reviewer classified every item and work package against the new main; its main claims were re-checked in the repository. Part B changes:

| Where | Before | After |
| --- | --- | --- |
| Item 1, row 1, WP-A | `compare_analyses.py` with four modes (subset, overlap-Poisson, bootstrap, bounds) and its own ρ toy test; a hep-statistics note to write | The overlap correlation (`poisson_bootstrap.py`, `resampling.md`, tested in UNC-2), cut variations with Barlow's preconditions (`cutflow_stats.py variation`), event-list comparison (`cutflow_compare.py`) and the family correction (`multiple_testing.py`) are in main. `compare_analyses.py` keeps only the Barlow bounds and a converter to `split_consistency.py` input; `sigma_delta_method` becomes `barlow-subset`, `poisson-bootstrap`, `alternative-method-bounds`; no hep-statistics note. The old subset mode, which used C_full without Barlow's preconditions, is gone |
| Item 2, Status | "No spurious-signal tool for a user's analysis" | `background_functions.py spurious-signal` and closure evidence exist; the section links to them |
| Item 4, WP-D | Weighted-efficiency section to write | Main has interval choice, weighted efficiencies and corrected yields (`efficiency.py`); WP-D adds only the weighted-estimator bias, the TEfficiency caveat, the tag-and-probe link, and non-collider weights |
| Gap C, row C | A replica mode with the Hartlap factor for "toy or bootstrap replicas" | No new mode: replicas use hep-statistics' paths; the Hartlap factor holds only for replicas independent of the fitted data, not for a bootstrap of the same events (as `resampling.md` states) |
| Constraints, budgets | 359 B left for hep-measurement; hep-statistics at 25,599 B, so no new script, byte-neutral edits, imports inside functions | 264 B left (allocations WP-A ≤ 150, WP-E ≤ 50, WP-G ≤ 50); hep-statistics is at 18,822 B after its guide split, so the byte rules for it are dropped; no new hep-statistics script stays, for reuse; a changed hep-statistics tool needs its tool contract, applicability table and capability-matrix rows |
| Constraints, versions; D3 | 3.31.0 / 2.3.0; two version-pinning tests | 3.36.0 / 2.4.0; a third pinning test (`test_numerical_guards.py`); the bump greps for the old string; the hep-statistics task's collision and union minor 3.36.0 added as a precedent for numbering late |
| Scope, coordination bullet | Coordinate with the ongoing hep-statistics task | It merged; link to its deliveries; only the SF extrapolation is still built here |

Not changed: D1–D3, the WP split, WP-0, WP-E, WP-F, WP-G, WP-I1 and WP-I2 apart from versions and bytes. P1 still blocks the start: the hep-detector measurement-practice task has not merged.

Fourteenth review pass, 2026-12-22, against `a68f200b` (release 0.83.0, contracts 3.36.0, core 2.5.0): two more hep-statistics integration merges (PR #484, #488) and the retired-names eval check (PR #486, #487) since `bf9f6f7c`. Done as a direct check of every file the plan relies on, not by a separate reviewer, because the change is small and confined. Unchanged: hep-measurement quick load (25,336 bytes, 264 left), every hep-measurement script except `anisotropy.py` (assumption ledger added), `validate.py`, the schemas and vocabularies, `tail_extrapolation.py` and its tool contract, `poisson_bootstrap.py`, `cutflow_stats.py`, `split_consistency.py`, `multiple_testing.py`, `resampling.md`, `efficiency.py`, `histograms-efficiencies.md`, `correction-chain.md`, `systematics.md`, the 63 behavior cases. Part B changes:

| Where | Before | After |
| --- | --- | --- |
| Item 6, summary row 6 | Full-sky dipole and partial-sky fit "not implemented"; proposal 3 a separate task | Implemented in hep-statistics' `sky_anisotropy.py`; proposal 3 done; proposal 2 points to its `lmax-sensitivity` warning |
| Item 5b | — | The limits are `rare_event_limits.py` (hep-statistics); the new section covers only the efficiency |
| Constraints | — | `cosmic-ray-measurements.md` is 24,193 bytes, 383 below the soft limit: WP-E ≤ 120, WP-F ≤ 220 bytes there; new `check_layering.py` hand-off rule |
| Constraints, versions | 0.81.0, core 2.4.0 | 0.83.0, core 2.5.0 (contracts still 3.36.0) |

`build_covariance.py`'s `dataset` operation gained applicability conditions (hep-statistics T3); WP-B uses only `build` mode, so nothing changes. P1 still blocks the start: the hep-detector measurement-practice task has not merged.

Fifteenth review pass, 2026-12-22, against `a68f200b`: an independent reviewer checked the package after the author's restatement that it runs on Linux under Slurm in isolated worktrees; most findings were on Part A's Slurm protocol (see Part A's change note). Part B changes:

| Where | Before | After |
| --- | --- | --- |
| Gap A, Scope bullet, WP-B row, Constraints | The SF extrapolation as a new option or operation of `tail_extrapolation.py` | A `target: sf` input of its single `extrapolate` operation with a refusing computed condition: a tool contract with several operations requires subcommands (`contracts/tool_contract.py`), which would change the existing invocation and its tests; the subcommand alternative needs the author before T4 |
| WP-F row | "full-sky dipole as a separate task" | Item 6 proposals 1, 2, 4; the dipole and joint fit are in `sky_anisotropy.py` |
| WP-B row, prerequisite | WP-A's `method_validation_plan` field | WP-A's injection section and rules (the field lands in WP-0) |
| Constraints | `cosmic-ray-measurements.md` 23,455 B; hep-statistics quick load 18,822 B | 24,193 B; 19,140 B at `a68f200b` |

Reorganization, 2026-12-22, at the author's request ("將task進行清晰整理"): no rule, gate, threshold, decision or scope changed. Part A: sections reordered to follow the run (role and skills, preconditions, worktrees, Linux and Slurm, state file, steps, package loop, gates, stops, reporting; A1–A10, cross-references renumbered), a one-screen run overview added, precondition P5 moved after P4, W5 split into sub-items, the change note moved here. Part B: an organization table and a current baseline paragraph at the top; Summary, Decisions, Scope and Order moved before the detailed sections; "Flux and detector measurements, step by step" renamed "Flux and detector measurements: gaps A–D"; the beam-test gaps E–I moved to Appendix A (analysis for the hep-detector task, D2); "Constraints from existing rules" made a top-level section; the summary says what hep-statistics already delivered and which package does each item; two stale rows of the flux table (selection systematics, independent cross-check) brought in line with 0.81.0; the review log moved here.

### Part A change note

- 2026-12-07, first version of Part A.
- 2026-12-07, tenth review pass (the first on the package; Part B's review log has the Part B changes). Fixed in Part A: the hep-measurement quick-load budget added to C8 and recorded at T1 (359 bytes left; new references go through registered hubs); WP-E writes its own 5a case, which removes the WP-E/WP-I cycle; every behavior case gets a pass and a fail transcript graded by the scripted fake host, so it can fail; WP-I split into WP-I1 and WP-I2 with their own branches and state entries; WP-I2 covers gaps B, C and D too; W8 first merges the integration HEAD into the package branch and lists the additive conflicts that may be resolved; `crosscheck.disposition_mismatch` added to WP-A; enum missing markers in the WP-0 gate; OQ-5 names its key sets; C3 compares only the base snapshot's files and defect specs live in test code; the routing-size check moved to C6; C7 refers to `.gitattributes`; C9 names the hep-statistics registration, `skill_scripts.py`, hubs and the capability map; C2 handles flakes and runs on a compute node; absolute worktree paths; a bundle instead of `format-patch` at T9; resume and STOP rules for parallel packages; P3 stops on an unmerged delivery; the lint rule for new paths in W3.
- 2026-12-10, updated to `main` at `1a295dc` (release 0.80.0): header versions (contracts 3.31.0, core 2.3.0) and the quick-load note; nothing else in Part A changed (Part B's review log lists what was checked).
- 2026-12-10, eleventh review pass (the second on the package). Fixed in Part A: hubs dropped, because two tests require every hep-measurement reference and script in the guide anyway; new references get guide links under a byte allocation (C8), re-checked at W8; hep-statistics' 1-byte budget: no new hep-statistics script (OQ-3, OQ-4 become options of existing scripts), the WP-A note goes to `combinations.md` (OQ-2); behavior-case checks use hand-built transcripts graded with `grade_case`, with an `answer_matches` proxy for "first sentence" because a judge has no score offline (W5); no hep-theory routing row (OQ-10), and the live routing rerun for the guide change is an author-approved item at T10; C2 runs the test suite as CI does and counts a flake only after a second full run; W3 maps the card onto the template headings the lint knows and keeps the log in a separate file; WP-0, WP-B and WP-E gates note the content tests and key checks their defect specs must respect.
- 2026-12-10, twelfth review pass (the third on the package). Fixed in Part A: the offline "first sentence" check is a per-case pattern with whole-word negations, a sentence end that ignores `.py` and decimals, a row keyword, and fail transcripts that reuse the prompt's vocabulary (the old example passed wrong answers and failed right ones); the √N case is graded on the tool run and its numbers; behavior tests load the committed case by id; a headroom STOP for both quick-load budgets at T1, W8 and T10; WP-A's allocation raised to 230 bytes with a measured draft and a trim that avoids pinned guide text; hep-statistics imports stay inside functions and SKILL.md plus guide is byte-neutral; one P3 STOP rule; `skill_scripts.py` regenerated after any line shift; W3 lists the twelve template headings the lint requires; C2 adds the AMS-optional part and the behavior-suite checks; WP-A gains a bootstrap check and leaves the family-of-checks correction to a follow-up; T1 gives the routing-part command.
- 2026-12-19, thirteenth review pass (the fourth on the package), against `bf9f6f7c` (release 0.81.0) after the hep-statistics task merged. Part B is re-scoped (its review log lists the changes). Fixed in Part A: header versions (3.36.0, 2.4.0); P3 rewritten for a merged hep-statistics task (the old rule would stop on its own merge); WP-A gate for the bounds and convert modes, with no ρ toy or bootstrap re-test; WP-B without a replica mode, with the SF operation's tool contract and refusing applicability; WP-D gate for the remaining additions and a coverage study of `efficiency.py`; WP-0 `sigma_delta_method` enum; C8 allocations for 264 bytes (150/50/50, T1 STOP below 250) and hep-statistics' script list in `skill-scripts.md`; C9 tool-contract, applicability and status-vocabulary registration; OQ-2 and OQ-4 resolved, OQ-3 rewritten; the snapshot selects files by top-level `artifact_type`; C2 sized at 4 module-hours; T10 adds the third version-pinning test and a grep for the old version.
- 2026-12-22, fourteenth review pass, against `a68f200b` (release 0.83.0), by a direct check of the files the plan relies on. Fixed in Part A: header versions (core 2.5.0); P3 watches `sky_anisotropy.py` and `rare_event_limits.py` from `a68f200b`; C6 byte limits for `cosmic-ray-measurements.md` (WP-E ≤ 120, WP-F ≤ 220); C7 names the new `layering_handoffs.json` rule; WP-F no longer writes a full-sky dipole follow-up (implemented in hep-statistics) and points to `lmax-sensitivity`; WP-E links `rare_event_limits.py`; WP-E's guide link allocation corrected to 50 bytes, matching C8.
- 2026-12-22, the author restated that the task runs on Linux under Slurm in isolated worktrees. Section A8 rewritten as "Linux, Slurm and worktrees": shared file system checked by a one-task job at T0; per-package work-root folders; what runs on the login node and what runs as jobs (C2 suites, C3 snapshots, all studies); each job tied to one worktree and commit, checked at start and end, with the worktree frozen while its jobs run; submission records, one resubmission, array-merge check; budget including C2. The header's hard requirement, A3 and T0 say the same. The study list no longer names the ρ test and the row C study, which the thirteenth pass removed.
- 2026-12-22, fifteenth review pass (independent reviewer, against `a68f200b`). Fixed in Part A: jobs run in detached run worktrees (`git worktree add --detach`, one per job, removed after the record under a standing approval), so package and integration worktrees are never frozen and records stay where they were; the job wrapper exits 0 when the checks ran and records their exit code, so test results are judged by C2 and W6 and only infrastructure faults reach the resubmit rule, which now follows `batch-scheduling.md` (unchanged for preemption or node failure, larger request for timeout or memory, diagnosis for `FAILED`); start/end check of HEAD against the expected commit and an empty `--untracked-files=all` status without optional locks; fixed job settings (`--jobs $SLURM_CPUS_PER_TASK`, one BLAS thread, `HEP_MODULE_TIMEOUT` 1800 and the other variables recorded at T1); `TMPDIR` on job scratch; new precondition P5 for partition, account, QoS, walltime, work root, budget and standing approvals, with a wider T0 node check; a result counts for a commit with the same tree, so W8 does not rerun C2; the budget caps C2 runs; one review-dispositions file per package; the work-root layout made consistent; OQ-3 keeps a single `extrapolate` operation with a `target: sf` input and a refusing computed condition, because several operations would need subcommands; W3, C7, the snapshot counts and the header wording corrected.
- 2026-12-22, the author agreed to the split of data/MC correction factors with the hep-detector measurement-practice task (its v21, K3). Changed: header version row; P2 item 3 (new); WP-B gate; OQ-3; D2 "Correction factors" (new); gap A row and text. The per-bin factors, in-range fit and covariance are hep-detector's; the extrapolation stays here and reads that tool's output. Not yet independently reviewed.
- 2026-12-24, the author approved a correction of the Hartlap rule during the run (review of WP-I2, finding F3; two independent simulations). Changed: the WP-I2 gate row, row C and the gap C paragraph. The earlier text said that the factor does not apply to a bootstrap of the same events.

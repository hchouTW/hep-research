# hep-ml strengthening: task

| | |
| --- | --- |
| **What this is** | A task for Claude, complete in this one file: what to build and why, how to carry it out without supervision, the scripts it needs |
| **Applies to** | hep-research `main` at `c4c5798f` (release 0.92.1), `CONTRACTS_VERSION` 3.38.0, `CORE_VERSION` 2.6.0. T0 and T1 record the baseline again on the `main` of the day work starts |
| **Status** | Proposed. Adopting the document adopts the decisions D1 to D8 and the defaults of the open questions |
| **Hard requirement** | The task runs on **Linux under Slurm**, and all work happens in **isolated git worktrees**. A result from outside a worktree, or from a job not tied to a worktree and a commit, does not count toward any gate |
| **Paths** | Relative to the plugin root `plugins/hep-research/`. Only `evals/` and `.github/` are at the repository root. Script, asset and reference paths without a skill name are under `skills/hep-ml/` |

## Contents

1. [Overview](#1-overview)
2. [For the author](#2-for-the-author)
3. [How the work is carried out](#3-how-the-work-is-carried-out)
4. [Rules for everything that is built](#4-rules-for-everything-that-is-built)
5. [Packages](#5-packages)
6. [Out of scope](#6-out-of-scope)

Appendices: [A Evidence](#appendix-a--evidence) · [B Reproduction of the WP-A defects](#appendix-b--reproduction-of-the-wp-a-defects) · [C Reproduction of the WP-N defects](#appendix-c--reproduction-of-the-wp-n-defects) · [D Driver](#appendix-d--driver) · [References](#references)

**Who reads what.** The author: Sections 1 and 2. The orchestrator: Sections 1 to 4. A worker or reviewer: the parts listed in Section 3.1.

---

## 1. Overview

The hep-ml references already describe good practice. The gap is executable:

- two defects in `train_bdt.py` give wrong results without a warning;
- three verdicts of the checking tools can be wrong;
- several things the references require have no tool;
- other skills hand topics to hep-ml that it does not cover.

The task fixes the defects first, then closes the gaps.

### 1.1 Packages

| Priority | Package | Result |
| --- | --- | --- |
| **P0** | WP-A | Two scientific fixes in `train_bdt.py`, with class balancing as the remedy for extreme class weights |
| | WP-N | Three verdict fixes: domain-shift report (correlations, grouped data) and model comparison (test-sample uncertainty) |
| **P1** | WP-B | BDT options an analysis needs: resampling, user folds, per-bin working points with uncertainties |
| | WP-C | `apply_bdt.py`: score data and other samples with a trained k-fold BDT |
| | WP-D | One PyTorch trainer for MLP, PFN and ParT-lite; classification and regression |
| | WP-E | Systematic variations through one frozen model into fit-ready templates |
| | WP-O | Input checks before training: sentinels, leakage probes, stable splits; the shared table reader |
| | WP-P | Machine learning on detector signals: waveforms, cluster splitting, learned particle identification |
| **P2** | WP-F | Speed and memory of the BDT and resampling paths |
| | WP-G | Hyperparameter search with early elimination, runnable as a batch campaign |
| | WP-Q | Correcting simulated inputs to data; labels from data; multiclass and rare-signal calibration |
| **P3** | WP-H | OmniFold training tool |
| | WP-I | Fast-simulation validation report |
| | WP-J | Diagnostics for simulation-based inference (SBI) |
| | WP-K | Injection and null tests for weakly supervised searches |
| | WP-L | Float-versus-quantized comparison for trigger deployment |
| **Evals** | WP-M1, WP-M2 | Behavior cases; an optional public-data benchmark |

WP-A and WP-N are released together, before the rest. No P3 package depends on another; any of them can be dropped or postponed. A sentence that points to a dropped package then points to the existing reference page instead.

### 1.2 The run

```
T0  preconditions, worktrees, test job on a node
     │
     ├─ T1  baseline, reproduction of the P0 defects
     ├─ T2  A ∥ N1 ∥ N3  →  P0 branch  →  sign-off pack for the author (nothing waits for it)
     └─ S1  skeleton and frozen interfaces
          │
          ├─ T3  19 lanes at once:
          │      C1 D1 D2 E F1 G H I J K L O1 O2 P1 P2 Q1 Q2 Q3 M1
          │
          └─ S2  split of train_bdt.py (also needs A)  →  T4  B1 ∥ B2 ∥ C2 ∥ F2

T5  joins JN-1 to JN-6, each as soon as its lanes are merged; JN-7 before F2 merges
T8  gates and four parallel reviews of the whole branch
T9  records and hand-over
T10 merge preparation on a local branch
```

The numbers T6 and T7 are not used. The longest chain is A → S2 → B1, B2 or C2 → JN-7 → T8.

### 1.3 Terms

| Term | Meaning |
| --- | --- |
| **Package** (WP-X) | A piece of the specification in Section 5 |
| **Lane** | The part of a package that one worker builds in one worktree |
| **Unit** | Anything the driver tracks: a step, a lane, a join, a repair (`FIX-n`) |
| **Join** (JN-n) | A test of several lanes together, with their real outputs |
| **Merge train** | A batch of finished lanes that is tested together and then merged |
| **Driver** | The program of Appendix D. It keeps the state and enforces the rules on order, gates, file ownership, jobs, budget and merging |
| **Parked** | Set aside with its evidence; the rest goes on |
| **[Proposal]** | A number chosen for this document, not a published standard. The card may tighten it before the first run, never loosen it afterwards |

### 1.4 Rules that always hold

1. **The bar never moves.** No tolerance is widened, no test skipped, no gate marked `na` to get a lane through.
2. **Gates count for one commit.** A change after the gates needs new gates.
3. **Nobody reviews their own work.**
4. **A lane edits only the files it owns.** Only the orchestrator merges into the integration branch, and only with the driver.
5. **Nothing leaves the worktrees and the work root** without the author.
6. **No observed data of a blinded signal region** is read or written by any tool here.

---

## 2. For the author

### 2.1 Start

One message starts the task and is its approval. Copy it, fill in what you want to fix, delete the rest:

```
Execute hep-ml-task.md. I adopt it with D1 to D8, including the agents it starts.
Slurm: use the values you discover for my account.
Budget: ____ core-hours, at most ____ cores at the same time.
Test environment: <path>, or: you may download the pinned packages into the work root.
Pushing branches and draft pull requests: no.
```

- "Use the values you discover" approves the default partition, account and work root without a further question. Without that sentence, the values found are shown and asked for once.
- Without a test environment and without the download, the task does not start, so that point is always asked.
- Without a budget, 100 core-hours **[Proposal]** are used: enough to begin with T1, S1 and the P0 lanes.
- The adoption is the author's request to use agents. It approves submitting and cancelling this task's own jobs within the budget, removing its run worktrees, and the two test changes named in WP-A.

It is wise to watch the first session until T0 is done.

### 2.2 What waits for you

| When | What |
| --- | --- |
| Before the start | Values of P4 (Section 3.2) that could not be found, in one question |
| After T2 | **P0 sign-off.** A scientific fix of severity S1 needs the maintainer (`docs/maintenance.md`). It blocks nothing |
| Whenever it comes up | Everything that leaves the worktrees and the work root: push, pull request, merge into `main`, release, `gh` writes, paid model runs, downloads of public data, a larger budget. It is prepared completely, with the commands, and the rest goes on |

Messages are sent only at: start (values used), sign-off pack ready, budget at 80% or used up, S1 parked, and the end.

### 2.3 Permission prompts

The task uses: starting agents; Git in this repository without push, and `git fetch`; `sbatch`, `squeue`, `sacct`, `scancel`, `sinfo`, `scontrol show` and `sacctmgr show`; Python of the test environment; package installation if it was approved; files under the work root, the worktrees and `<top>/.claude/`. If prompts for these would stop unattended work, allow them in the settings of the host. The agent never edits those settings and never works around a prompt.

### 2.4 Decisions

| Id | Decision |
| --- | --- |
| **D1** | Data and templates are scored by the same rule: each event by the model of its own fold (`own-fold`) |
| **D2** | `train_bdt.py` normalizes training weights to mean \|w\| = 1 by default |
| **D3** | Existing tools are extended before new ones are added |
| **D4** | Ownership of topics between skills stays as in Section 4.1 |
| **D5** | No new required dependency |
| **D6** | No contract change and no change of the skill description |
| **D7** | Generic language-model engineering is out of scope |
| **D8** | `train_bdt.py` and `train_classifier.py` are split into modules without a change of behaviour |

Reasons and details are in Section 4.1.

### 2.5 Open questions and their defaults

| Id | Question | Default |
| --- | --- | --- |
| OQ-1 | Do all P3 packages run? | Yes, all five; WP-H and WP-I first if the budget is short |
| OQ-2 | Do WP-A and WP-N ship as their own release? | Yes, together, before the rest |
| OQ-3 | GPU check of WP-D? | Only if a GPU partition is given |
| OQ-4 | External packages (`omnifold`, `hls4ml`) as dependencies? | No. Optional, used only as a cross-check when already installed |
| OQ-5 | Paid behavior-eval runs? | None. Cases are validated offline |
| OQ-6 | Public benchmark (WP-M2)? | Not run without approval of the download |
| OQ-7 | Fix rounds per review? | Up to three, then the ladder of Section 3.8 |
| OQ-8 | Is `none` kept as an option for the training-weight scale (WP-A)? | Yes, to reproduce older runs; never the default |
| OQ-9 | Which part of WP-P comes first? | Waveforms, then cluster splitting, then particle identification |
| OQ-10 | WP-Q's learned input correction: which method ships as a tool? | Chained quantile regression with BDTs (extra `bdt`); normalizing flows are documented, not shipped |
| OQ-11 | How many lanes at once? | As many as the session and the limits allow, 8 as a starting value **[Proposal]** |
| OQ-12 | One orchestrator with agents, or several sessions? | One orchestrator. With several sessions, `approvals.md` names the one that is the orchestrator; the others work only on lanes it assigns |

Defaults apply unless the author answers before T0.

### 2.6 What has not been tried

- A real Slurm, a parallel file system, real parallel workers, a GPU. T0 tests the first two on a small scale.
- The backend versions pinned by CI: measurements here used newer ones (Appendix A). T1 repeats them with the pinned versions.
- `build_model` and `fit` of S1, `fold_rules.py`, the interface fixtures, and S2 on top of WP-A.
- The publications in the references were read only as abstracts or search excerpts.
- The wording and the driver were reviewed by two agents that did not write them. The corrections made after that review were tested by their author, not reviewed again.

---

## 3. How the work is carried out

### 3.1 Goal and roles

Implement Section 5 in the hep-research repository. The task is **done** when every unit is done, parked, blocked or dropped, and T8 to T10 have run on what is merged. Merging into `main` and releasing are the author's; version numbers are only prepared, on the local branch of T10.

Work autonomously. Decide routine engineering questions yourself and record them. When something does not work, follow Section 3.8.

| Role | Does | Never does |
| --- | --- | --- |
| **Orchestrator** (one session) | T0; starts workers and reviewers; owns `STATE.md`, `interfaces.md` and the merge train; submits full-level jobs | Builds a lane while others wait for it |
| **Worker** (fresh agent, one per lane) | W1 to W5 in its own worktree, its own Slurm jobs, its lane folder. Reports only: lane, commit, gates, open points | Edits a file it does not own; edits another worktree; merges |
| **Reviewer** (fresh agent, one per lane) | W6 | Edits product files |

**What a worker gets,** and its reviewer as well:

- in the start prompt: the real paths of the work root, the driver, the baseline and the test environment;
- Sections 1.3, 1.4, 2.2, 3.1, P3 and P4 of 3.2, 3.3, 3.5, 3.6, 3.8 and 3.9; from 3.10 its `state.yaml`; from 3.11 the driver commands for workers and the table of refusals;
- from Section 3.7 its row of the lane table, the text after that table, its joins, "Changing an interface", and the last paragraph of "Merge train" (`take-in`);
- Section 4, `interfaces.md` and `approvals.md`;
- its package in Section 5, and every section that this one names;
- in addition:

| Unit | Also reads |
| --- | --- |
| A, N1, N3 | T2 in Section 3.4; Appendix B (A) or C (N1, N3) |
| B1, B2, C2, F2 | "S2" in Section 3.7 (modules and seams) |
| B2 | WP-F item 3, WP-O item 5 |
| D1 | WP-O items 1 and 2 |
| D2 | WP-Q item 3 |
| I, O1, Q1 | Fix N1 of WP-N |
| S1 | "S1" and the lane table in Section 3.7; all of Section 5 |
| S2 | "S2" in Section 3.7; WP-A, WP-B, WP-C, WP-F |

**Skill to load first:**

| Work | Skill |
| --- | --- |
| Every model, metric, split, weight and training question | `hep-research:hep-ml` |
| Intervals, templates, unfolding validity, coverage, SBI validity | `hep-research:hep-statistics` |
| Python code, CLI contract, tests, Slurm, worktrees, task cards | `hep-research:hep-computing` |
| Fast simulation against full simulation (WP-I), trigger turn-on (WP-L) | `hep-research:hep-detector` |
| Working points as part of a measurement (WP-B, WP-E) | `hep-research:hep-measurement` |
| Every statement, formula or number from a publication | `hep-research:hep-citations` |
| Independent reviews | `hep-research:hep-review` |

**If no agent can be started,** the orchestrator works the lanes itself in the order of Section 3.7 and says so. A review then needs a new session that did not write the code: leave the unit in `review`, go on with what does not need it, then end with the state saved and tell the author which units wait. A self-review never counts as REVIEW, and the name of a reviewer is never made up.

### 3.2 Preconditions (checked at T0)

**P1. Latest `main`.** `git fetch origin`; record commit, plugin, contracts and core versions. Record every change since `c4c5798f` under `skills/hep-ml/`, `tests/skills/hep_ml/`, `core/status.py`, `core/stats/_poisson.py`, `contracts/schemas/ext_ml_artifact.json` and `skills/hep-statistics/scripts/syst_templates.py`. If a P0 defect no longer reproduces (T1), drop that fix, record the evidence and go on. Drop the fix, not the lane: S2 needs what is left of lane A (class balancing, form of the keys), and other lanes use the interfaces I5 and I6 of N1 and N3.

**P2. Other tasks.** Look on `origin/main` for the hep-computing strengthening task. WP-G uses `adapters/batch-schedulers/` read-only. If that task has merged, re-read the adapter's interface before WP-G. If it is still running, continue: no package here edits a file under `skills/hep-computing/` or `adapters/batch-schedulers/`.

**P3. Backends.** The execution environment has:

- the versions pinned by the CI gates `bdt-backend` and `torch-backend` in `.github/workflows/tests.yml` (at `c4c5798f`: xgboost 3.4.1, scikit-learn 1.9.1, torch 2.14.1 with torchvision 0.29.1);
- pyarrow, uproot, awkward and pyhf, within the ranges of the extras `columnar`, `root-uproot` and `pyhf` in `pyproject.toml`.

If no such environment exists, create it under the work root from `requirements-ci.lock` and these pins, once the download is approved. Without the pinned backends neither S1 nor lane A can pass, so the task does not start. A skipped backend test is unverified, not passed.

**P4. Cluster facts and approvals,** recorded in `approvals.md` with their origin (`author`, `discovered` or `default`):

| Value | Where it comes from | If it is missing |
| --- | --- | --- |
| CPU partition, account, QoS, longest walltime | The start message, or the driver's `facts`: the site's default partition and the user's default account | Ask once, with the candidates found. `facts` also asks when the default partition is down or has GPUs |
| Work root | The start message, or a new folder `hep-ml-work` beside the main checkout, if that is outside every Git project and visible from the nodes | Ask once |
| Test environment | A path in the start message, or an environment that T0 finds and that imports the pinned versions | Ask once: may the pinned packages be downloaded into the work root? |
| Core-hour budget | The start message | 100 core-hours **[Proposal]** |
| Cores at the same time; memory, hours and array size per job | The start message | 64 cores **[Proposal]** and the limits that `facts` reports |
| Submit and cancel this task's own jobs, remove its run worktrees | Given with the start message | – |
| GPU partition and GPU-hours | The start message | WP-D runs on CPU; its GPU check is `not-run` |
| Push branches, open draft pull requests | The start message | No |

Put all open values into **one** question. Never take a value from another person's account or files, and never use a partition or account that `facts` does not list for this user. The real work-root path is kept in `<top>/.claude/hep-ml-work-root`, which Git ignores, never in a committed file.

**P5. Shared file system.** The main checkout, its worktrees and the work root are visible from the compute nodes. The T0 job proves it.

**P6. Data.** Everything uses synthetic data. Only WP-M2 touches public data, with its own approval.

### 3.3 Worktrees, branches and records

`<top>` is `git rev-parse --show-toplevel` of the main checkout. All worktrees are under `<top>/.claude/worktrees/`, which Git ignores.

| Purpose | Branch | Worktree | Starts from |
| --- | --- | --- | --- |
| Integration | `task/hep-ml` | `hep-ml` | `origin/main` |
| P0 | `sci-fix/hep-ml-p0` | `hep-ml-p0` | `origin/main`, so that it can be released alone |
| Lanes A, N1, N3 | `sci-fix/hep-ml-<lane>` | `hep-ml-<lane>` | `origin/main`; they merge into the P0 branch |
| Other lanes | `task/hep-ml-<lane>` | `hep-ml-<lane>` | Integration HEAD after S1 (or S2) |
| S1, S2, joins, repairs | `task/hep-ml-s1`, `-s2`, `-jn<n>`, `-fix-<n>` | one each | Integration HEAD |
| Merge train | `task/hep-ml-train-<n>` | `hep-ml-train-<n>` | Integration HEAD; made by the driver |
| One Slurm job | none (detached) | `run-…` | One commit; made and removed by the driver |

**In branch, worktree, folder and file names `<lane>` is written in lower case:** branch `task/hep-ml-c1`, folder `lanes/c1/`, test module `test_lane_c1.py`; a join is `jn1` in its branch and `jn-1` in its folder. The driver accepts only that.

**Rules**

1. Create worktrees with `git -C <top> worktree add …`. If one exists and `STATE.md` gives it to you, enter it.
2. Before every session check `git rev-parse --show-toplevel`, `git rev-parse --abbrev-ref HEAD` and `git worktree list`. If one is not what you expect, change nothing there: enter the right worktree, or let the orchestrator create it again from its branch.
3. The main checkout is read-only. Record its HEAD and the line count of `git status --porcelain` at T0; they must be equal at T9. Only the worktrees and the file with the work-root path are written there.
4. Small commits, subject `hep-ml <lane>: …`. Lanes A, N1 and N3 use the prefix `sci-fix:`, one commit per fix with its regression test.
5. Pushing, pull requests, merging into `main` and deleting branches need the author. The one exception: the driver replaces an unused train branch left by an interrupted call.
6. If Git reports a lock, wait and repeat. Never delete a lock file.

**Work root.** An absolute path on the shared file system, outside every Git project. It holds the driver and its state, job scripts, logs, outputs and baselines. Never committed.

**Records** are in `docs/dev/hep-ml/` on the integration branch:

- this file, `STATE.md`, `STATE.json`, `approvals.md`, `interfaces.md`, `follow-ups.md`;
- one folder per lane, `lanes/<lane>/`, with its card, `state.yaml`, studies, review dispositions and the text of its CHANGELOG entry. The orchestrator writes the folders of A, N1 and N3, so that the P0 branch carries only product files, tests, ledgers, advisories, CHANGELOG, `VALIDATION.md` and, if a new backend test module is needed, the module list in `.github/workflows/tests.yml`.

Workers write follow-ups in their lane folder. The orchestrator copies them to `follow-ups.md`.

`docs/dev/` does not ship, but `tools/check_packaging.py` scans it. A home-directory path, an EOS or AFS path, a path in a named folder under the system temporary directory, or an e-mail address in a committed record fails G1. Do not write such path prefixes literally, not even as examples: this file is scanned too. Write `<work root>` and `<top>`, also in job lines.

### 3.4 Steps

#### T0 — Setup

1. Extract the driver (Appendix D). Run `facts` and write `approvals.md`.
2. Create the integration worktree and the records folder. Write the driver's configuration (Section 3.11), run `init` and `claim`.
3. Copy this file in as `hep-ml-task.md` and run `tools/check_packaging.py`.
4. Submit a two-task array through the driver. It proves: paths, interpreter, backends and scratch work on a compute node; `sacct` returns its records; a file lock on the work root taken on the login node is seen on the node.
5. **Before A, N1 and N3 start,** write the parts of `interfaces.md` that they produce: the run-summary fields for the key form and the weight factor (I2), the split-test call with module, arguments, returned fields and exit states (I5), and the per-event score file (I6). Give them to these lanes, whose branches do not contain that file, and to S1.

*Done when* the preconditions are recorded.

#### T1 — Baseline

Runs beside T2 and S1. G1 and the lane-level tests of G2 come first, because S1 and lane A need them; a gate is judged only when its own baseline exists.

1. Full suites (G2, as an array of shards), with the failing ids saved. A module that times out is rerun with a larger limit before the baseline is saved, since a time-out in the baseline would hide later failures.
2. One relocated run: `tools/check_relocation.py --no-cli --keep --jobs $HEPML_CPUS --out $HEPML_OUT`. Its report has only counts per check. The ids are in `check-run-*.json` in the `runs` folder two levels above the reported `relocated_to` path; the job copies that file and then removes the relocated copy. The tool stops after 4 hours, so ask for at least 4 CPUs, or use the same `--part` and `--shard` options at T1 and T8.
3. Appendices B and C on the baseline commit with the pinned backends. *Reproduced* means: AUC below 0.6 at factor 1e-4; different selection for the two row orders; N1 `ok`; N2 at least 10 of 60; N3 at least 30 of 60.
4. Record the bytes of `SKILL.md` and of the quick load (G7).

*Done when* the baseline is saved and every P0 defect is reproduced, or its fix dropped with evidence.

#### T2 — P0 fixes

1. Lanes A, N1 and N3 at once, W1 to W6 each. Each may be merged into the integration branch as soon as it has passed W6: S2 waits for A; I, O1, Q1 and G use N1 and N3. Then run the shared tests of I2, I5 and I6 on them.
2. Merge the three lanes into the P0 branch. There, in one place and in sequence: the ledger entries, advisories, CHANGELOG and claims of all fixes; then G1 and full G2.
3. Bring the rest of the P0 branch into the integration branch through a repair unit (`fix`) and a train. In `CHANGELOG.md` and the BDT page keep both sides; in the `--modules` lines of `tests.yml` take the union.
4. Prepare the release against the present `main`: `git fetch`; make the local branch `sci-fix/hep-ml-p0-release` from the P0 branch and merge `origin/main` into it; give the advisories the next free numbers there; rerun G1, the P0 tests and the ledger tests.
5. Write the **sign-off pack** `docs/dev/hep-ml/signoff-p0.md`: per fix what was wrong, who is affected, old and new numbers, evidence, open review points; the commit of `main` it was made for; the exact commands with which the author pushes, merges and releases that branch. The field `review` of each ledger entry stays empty: it is the author's signature, and the pack lists the entries that need it. Tell the author once.

The P0 branch never receives the integration branch.

**If the author asks for changes:** make them on the P0 branch, bring them into integration again, rerun the affected tests of every lane already merged and list any result that changed. After S2 the code of `train_bdt.py` is in modules, so a change to WP-A is carried over by hand, and WP-A's acceptance table is rerun on the integration branch. If the P0 release reaches `main` before T10, nothing is merged from `main` until T10.

*Done when* the sign-off pack is written.

#### S1, S2 and T3 to T5

| Step | What | Done when |
| --- | --- | --- |
| **S1** | Skeleton and frozen interfaces (Section 3.7), one worker, beside T1 and T2 | Its gates pass |
| **T3** | The 19 lanes that need only S1 | Each merged through a train |
| **S2** | Split of `train_bdt.py` (Section 3.7), one worker, as soon as S1 and lane A are merged | Outputs byte-identical |
| **T4** | B1, B2, C2 and F2 side by side | Each merged |
| **T5** | JN-1 to JN-6, each as soon as its lanes are merged (JN-1 and JN-4 therefore not before B2); JN-7 before F2 merges | Every join passed; its lanes are `done` |

#### T8 — Integration

1. In a repair unit, remove the stubs, registrations and routes of parked, blocked and dropped lanes. No `not-implemented` stub is left.
2. All common gates on the integration HEAD, and the relocated run with the same options as in T1.
3. Four fresh reviewers at the same time, each with one view of the whole branch:
   - the BDT chain from splits to templates;
   - the network and detector-signal chain;
   - the statistics of the P3 tools and the calibration;
   - registration, documentation, status labels and interfaces.

   Each gets Sections 3.1, 3.5 to 3.8 and 4, `interfaces.md`, the table of units and the packages of its view.
4. Up to three fix rounds with re-review; each repair is a repair unit. If a critical or major finding is still open, take out the part it concerns, or take its lane out (Section 3.8), and repeat the gates.

*Done when* no critical or major finding is open.

#### T9 — Hand-over

1. In one repair unit: the CHANGELOG and capability entries, from the texts in the lane folders; a section `HEP-ML-STRENGTHENING` at the end of `VALIDATION.md`. Then rerun G1, G4, G6 and `tests/tools/`.
2. `docs/dev/hep-ml/follow-ups.md`. A commit that changes only `docs/dev/hep-ml/` needs only `tools/check_packaging.py` again.
3. `git bundle` of the last commit. The main checkout is unchanged.

#### T10 — Merge preparation

On the local branch `task/hep-ml-merge`, so that nothing is changed for others:

1. Merge `origin/main`. Remove from `Unreleased` what the P0 release already lists. Give advisories and versions the next free numbers after `main`.
2. Rerun the gates, G4 with `--since` that release. Run the live routing cases of hep-ml (D6) if the author approves the cost.
3. If P0 is not signed off yet, the hand-over says so first: do not release this branch before the sign-off.
4. Write the **final report** with one table: done; done with parts left out or rows not run; parked with reason and evidence; blocked; dropped; every `na`; and what the author has to decide.

*Done when* branch, commands and report are handed over. The author merges.

### 3.5 The lane loop

**W1. Worktree.** Create and verify it.

**W2. Card.** `docs/dev/hep-ml/lanes/<lane>/card.md` with the headings of `skills/hep-computing/assets/task-template.md`; it passes `skills/hep-computing/scripts/lint_task.py`. It lists the files (only those the lane owns), the interfaces it uses and provides, the tests with their expected values **and tolerances fixed before the first run**, and the core-hours.

**W3. Failing tests first.** Every test must be able to fail on the error it targets. Run it once against the parent or a deliberately broken variant and record the failure. A stub does not count as the parent, because every test fails on it: for a new script use a broken variant (for example the wrong variance, or a pooled cut) and record which test caught it.

**W4. Build** only this lane's scope, in the files it owns. Against a part of another lane that is not merged yet, build with the fixture of the frozen interface.

**W5. Gates.** G1 to G9 and the acceptance rows of the package that belong to this lane (`ACC`). Rows that need another lane's real output are run in the join. Fix the work, never the gate.

**W6. Review,** at the same time as the G2 job of W5, on the same commit, by a fresh reviewer who did not write the code.

- The reviewer gets the card, the diff and the worker's reading list, and tries to break the package on correctness, generality and flexibility (Section 4.2).
- The reviewer writes `review.json` with `commit`, `reviewer`, `worker`, `critical`, `major` and `minor`. The driver accepts a review only from it.
- Up to three fix rounds, each with a re-review **[Proposal]**. A critical or major finding that is still open then goes to the ladder of Section 3.8; the other lanes go on.
- **After a fix, every gate is entered again for the new head,** `na` included; the driver refuses a result from an older commit. A commit that changes only `docs/dev/hep-ml/` is the exception. `state.yaml` names the commit of each gate and study.
  - G1 to G3 are rerun. G4 to G7 are read from the new G1 record where it contains them, otherwise rerun. G8 and G9 are checked on the changed files.
  - For ACC, the rows whose code changed are rerun. The evidence file lists for each other row the commit of its result and why it still holds.
- Taking in the integration branch without a conflict leaves the review valid, because the lane's own change is the same; the other gates are repeated.
- Every join gets a short review too.

**W7. Merge train.** The worker reports the lane as finished and is free for another one. The driver merges.

Workers commit at the end of W2, of W3 and of each part of W4, so that another worker can take over.

### 3.6 Gates

| Gate | Check | Pass condition |
| --- | --- | --- |
| **G1** Static | `python3 tools/run_all_checks.py --part static --no-cli` | No check fails that passed at baseline. Takes 5 to 10 minutes on one core; run it as a job if the site limits login use |
| **G2** Tests | **Lane level:** all of `tests/skills/hep_ml/`, `tests/skills/*.py`, `tests/tools/`, and every module that imports or runs a changed file. **Full level** (T1, T2, T8): `tools/run_all_checks.py --part units --no-cli` and `--part ams-optional --no-cli`, as an array with `--shard K/N`; the tests in `evals/behavior/tests/`; `evals/behavior/run.py validate` and `coverage` | Every failing id is in the baseline list. A new failure counts as a flake only after it passes alone and in a second run of the same level |
| **G3** Backends | `tools/run_required_backends.py` with the exact options of the CI jobs `bdt-backend` and `torch-backend`, the new modules included in `--modules`; and a run with `--require pyarrow,uproot,awkward,pyhf --modules <the shared-reader and workspace test modules>` | `ok` is true |
| **G4** Wiring | `tools/check_wiring.py --since <base>` | No new gap: README counts, CLI robustness entries, reachability, CHANGELOG |
| **G5** Structure | `tools/check_routing_static.py`, `check_ownership.py`, `check_layering.py`, `check_packaging.py`, `check_naming.py` | Exit 0. No shipped file links to an unpackaged folder (`tests/`, `docs/dev/`, `evals/`, `contracts/fixtures/`) |
| **G6** Inventory | `tools/reference_inventory.py --check` after regenerating | No cross-skill overlap error |
| **G7** Size | Bytes of the files the skill reads first | See below |
| **G8** Script contract | JSON on stdout with `status` and `status_label`; exit codes 0 to 3 as in `core/status.py` | Bad input gives exit 2 without a traceback. A missing backend gives `missing-dependency` with exit 3 and writes nothing. An inconclusive result has `status: incomplete`, exit 3, and a field `verdict: inconclusive`, because `core/status.py` has no such run status |
| **G9** Sources | Statements from publications | Each was checked with hep-citations at the located passage, or carries `unverified` |

`na` is allowed for G3, G7, G8 and G9 only, when the diff has no file of the kind the gate checks, and the reason says so.

**Every unit that goes through a train** needs a result for G1 to G9, ACC and REVIEW. Where Section 5 has no acceptance row for it, ACC is:

| Unit | ACC |
| --- | --- |
| S1, S2 | Their *Done when* in Section 3.7 |
| A join | Its rows |
| A repair unit | The test or check that shows the repair, and the affected rows of the lanes it touches |
| M1 | `evals/behavior/run.py validate`, and the offline grading of the passing and the failing transcript of every case |

**Notes**

- **G3.** Without `--modules` the tool runs a built-in list that does not contain the reader and workspace tests. The torch job needs its `--allow-skip-reason`: two tests make sense only without PyTorch. A new BDT or torch test module is added to its CI job; torch, pyhf, columnar and uproot modules also to `tools/optional_modules.json`, which has no `bdt` entry. A BDT or torch module that is missing in its CI list fails `tests/tools/test_pyproject.py`. So N1, whose test module needs xgboost for `--classifier bdt`, adds it to the `bdt-backend` list on its own branch; if that conflicts with the entries of S1, take the union and use `port`. WP-A puts its tests in the existing `test_train_bdt*.py` where possible.
- **G5.** G1 contains these checks and the `--check` of G6. When G1 ran on the same commit, read the results from its record.
- **G7.** `skills/hep-ml/SKILL.md` ≤ 12,288 bytes; with `references/ml-analysis.md` ≤ 25,600 (8,846 and 16,544 at `c4c5798f`). The Resources table of `SKILL.md` stays between 1,536 and 3,072 bytes (1,986 now); only WP-P adds a row there. Every other tool extends an existing row under "Task routes" in `ml-analysis.md`, or is linked from the topic page such a row leads to. The routing part has 3,730 bytes now, against a soft limit of 4,096, which may be exceeded only with a recorded reason.

### 3.7 Parallel work

**Principle.** A lane waits for an *interface*, never for another lane's code. Everything that many lanes would touch is put in place once, before they start (S1, S2), or written by one hand afterwards (T9).

#### S1 — Skeleton and frozen interfaces

One worker, no scientific content. After S1 no lane has to touch a registration file.

**1. Stubs** for the ten new scripts: `apply_bdt.py`, `score_systematics.py`, `check_training_inputs.py`, `search_hyperparameters.py`, `correct_inputs.py`, `omnifold_train.py`, `generative_report.py`, `sbi_diagnostics.py`, `weak_supervision_tests.py`, `compare_quantized_scores.py`.

- A stub has the interpreter guard, `--status`, its required file arguments and `--help`. A missing file gives exit 2; a valid call gives `status: incomplete`, `reason: not-implemented`, exit 3.
- The input table of a new script is `--events`: the naming check refuses `--data`, and its list of known gaps may not grow.
- `search_hyperparameters.py` has its subcommands `plan` and `collect` from the start.
- A lane may add options. Changing a required one is an interface change.

**2. All registrations at once:**

- `tests/skills/test_cli_robustness.py`, the number words of the README, `tools/skill_scripts.json`, the inventory and the capability map;
- a capability-matrix row per tool with an honest status (`proposed` until it is built), one CHANGELOG line per script and page;
- the routes of G7 and WP-P's row in `SKILL.md`;
- an empty section with a fixed heading for every lane that writes in a shared reference page. In the BDT page these come after "Deliverables", away from "XGBoost in an analysis", which lane A edits.

**3. New files that lanes fill:**

- `references/detector-signal-ml.md` with its sections and the links WP-I and WP-L need; `assets/waveform_regressor.py`;
- one test module per lane in `tests/skills/hep_ml/`: `test_<file name of its script or module>.py` or `test_lane_<lane>.py`. The driver accepts only these names, also with an addition at the end such as `test_table_reader_parquet.py`;
- the entries of the backend modules in `.github/workflows/tests.yml` and `tools/optional_modules.json`. `tests/tools/test_pyproject.py` requires these lists to equal the modules that carry the marker, so the marker is in the empty module from the start: xgboost for C1, B1, B2, C2, F2, G, H, I, K and Q1; torch for D1, D2, G, H and P2; pyhf for E; pyarrow and uproot, in a test module of its own, for O1, C1 and D1. A lane that needs another backend asks the orchestrator.

**4. Shared code:**

- `assets/table_reader.py`, complete for CSV and `.npz`.
- `assets/fold_rules.py` (I9): key form, event hash, group hash with salt. The first two follow WP-A and the present code. The test table holds ten keys with their folds.
- `assignment` in `RESERVED_KEYS` of `check_split_integrity.py`, which today refuses such a manifest.
- The split of `train_classifier.py` into `training_data.py`, `training_models.py` and `training_loop.py`. A pure move is not enough, because the epoch loop sits in `run()`, the loss is fixed and the model class is written in. `run()` then calls two new functions: `build_model(config)`, with a registry to which a caller adds its own class, and `fit(model, batches, validation, loss, settings)`, which takes the loss as an argument and no command-line namespace. The numbers of the default run do not change.

**5. `interfaces.md`:** every field, type, unit and exit code of the table below. Each interface has one small synthetic fixture in `tests/skills/hep_ml/` and one test that checks a file or call against it. The producer and every consumer run the same test.

| Id | Interface | Producer | Consumers |
| --- | --- | --- | --- |
| **I1** | `table_reader`: columns, optional chunks, ids as stored | O1 | C1, D1, F2, O1, O2, others as they like |
| **I2** | `run_summary.json` additions: fold rule (method, K, key columns and their forms, salt), weight factor per fold, `rounds_per_fold`, `training_sample_kind`, `fold_group_columns` with the case rule, `assignment`, missing rate per feature, domain models (one per pattern of missing features; file, sha256, events, seed) | A, B2, C2 | C1, G, K |
| **I3** | Scored sample: id, fold (empty for a single model), score, optional calibrated score, `out_of_domain`; then the columns named with `--keep-columns` (label, weight, weight variations, second observable, bin column), copied unchanged; sidecar JSON with model hash, calibration hash, fold rule, status label | C1, D2 | E, L |
| **I4** | Split manifest with the optional `assignment` record | O2 | B2, C1, G |
| **I5** | Split test (fix N1): two samples, weights, groups in; statistic, degrees of freedom, p-value, power inputs out | N1 | I, O1, Q1 |
| **I6** | Per-event scores for `compare_model_runs.py` | N3 | G |
| **I7** | Trainer modules: read, split, `build_model` with its registry, `fit`, predict, save and load; and the checkpoint metadata: model type and configuration, task, inputs, preprocessing with `missing_values`, summary features of the domain check | S1, then D1 | D2, G, H, P2 |
| **I8** | Calibration file for more than two classes | Q2 | D2 |
| **I9** | Fold functions `key_form(values)`, `event_fold(key, K)`, `group_fold(group, salt, K)`, with the exact string that is hashed | S1; frozen afterwards | S2, B2, C1, O2 |

**Changing an interface.** Send the orchestrator a short note. An optional field may be added at any time. Any other change raises the version in `interfaces.md`, updates the fixture first (a repair unit with its own train), and is sent to every consumer in the table. If it would change Section 5, use step 5 or 6 of the ladder.

*Done when* G1, G3, G4, G6, G7 and `tests/skills/*.py`, `tests/tools/` pass and the existing hep-ml tests pass unmodified. Its reviewer reads the interfaces first.

#### S2 — Split of `train_bdt.py`

After S1 and lane A are in the integration branch. Move code, change nothing. `run()` becomes a short sequence of stages, one call per module; `train_bdt.py` still exports the names that tests and other tools import.

| Module in `assets/` | Holds |
| --- | --- |
| `bdt_inputs.py` | Reading, configuration |
| `bdt_folds.py` | Keys, folds, validation part; uses `fold_rules.py` |
| `bdt_weights.py` | Weight policies, normalization |
| `bdt_backends.py` | Both backends, importance |
| `bdt_evaluation.py` | Metrics, working points, sculpting, regression checks |
| `bdt_records.py` | Summary, files, domain model |

**Seams.** B1, B2, C2 and F2 must never need a line in each other's file or in `train_bdt.py`: F2 merges last, so a lane that waited for F2 would never finish. S2 therefore builds these connections, without changing a result:

- Every stage gets one shared `state` dictionary and stores its results there.
- Every module has `DEFAULTS`, `check_config(cfg)` and `needed_columns(cfg)`. `train_bdt.py` collects them and passes them to `load_config`; the reader loads the extra columns. `bdt_inputs.py` imports no other `bdt_*` module, otherwise the imports become circular.
- The weight policies are one table in `bdt_weights.py`: name, text and treatment labels. The option's choices and the summary read it.
- `fold_weights(args, state, train, validation)` in `bdt_weights.py` returns the training weights of one fold. The normalization of WP-A goes there, and later the resampling of WP-B, which needs folds and features.
- `state["summary_additions"]` and `state["result_additions"]` are copied into the run summary and the output.

`tools/naming_known_gaps.json` excuses two names only at their old place: rename the class `Skl` and the function `js_distance` when they move. The **output field** `js_distance` keeps its name; an existing test reads it.

*Done when* the existing tests pass unmodified, G3 passes, and for both backends, classification and regression, with and without negative weights, every output file and the JSON on stdout are byte-identical to the parent's, also for refused runs. Its reviewer reads the seams first. The S2 commit is the parent for the speed gate of WP-F.

#### Lanes

"Owns" lists the only product files a lane edits, besides its own test module and lane folder. In shared reference pages it edits only its own section.

| Lane | Package, part | Owns | Needs | Joins |
| --- | --- | --- | --- | --- |
| **A** | WP-A | `scripts/train_bdt.py` and its two test files; "XGBoost in an analysis" in the BDT page | T0 | JN-5 |
| **N1** | WP-N, fixes N1 and N2 | `scripts/domain_shift_report.py`, `references/robustness-and-distribution-shift.md`; in `.github/workflows/tests.yml` only its module in the `bdt-backend` list | T0 | JN-6 |
| **N3** | WP-N, fix N3 | `scripts/compare_model_runs.py`, `references/ablation-and-design-review.md` | T0 | JN-4 |
| **B1** | WP-B items 2–4 | `assets/bdt_evaluation.py`, `references/space-and-astroparticle-ml.md`; section in the BDT page | S2 | — |
| **B2** | WP-B items 1 and 5; WP-F item 3 | `assets/bdt_folds.py`, `assets/bdt_weights.py`; section in the BDT page; the lines on cell resampling in `references/ml-analysis-weights.md` | S2 | JN-1, JN-4 |
| **C1** | WP-C, the tool | `scripts/apply_bdt.py`; section in the BDT page | S1 | JN-1, JN-2 |
| **C2** | WP-C, what training records (items 5 and 7, `training_sample_kind`) | `assets/bdt_records.py` | S2 | JN-1 |
| **D1** | WP-D items 1–7 and 9 | `assets/`: `train_classifier.py`, `training_data.py`, `training_models.py`, `training_loop.py`, `set_classifier.py`, `config.yaml` | S1 | JN-3, JN-4, JN-5 |
| **D2** | WP-D item 8; the call for Q2's calibration | `assets/inference.py` | S1 | JN-2, JN-3 |
| **E** | WP-E | `scripts/score_systematics.py`; section in the decorrelation page; in JN-2 also `examples/analysis-to-paper/run.py` | S1 | JN-2 |
| **F1** | WP-F item 4 | `cell_resample` in `assets/hep_metrics.py` | S1 | — |
| **F2** | WP-F items 1, 2, 5, 6 | `assets/bdt_inputs.py`, `assets/bdt_backends.py`, `scripts/train_bdt.py` | S2 | JN-7 |
| **G** | WP-G | `scripts/search_hyperparameters.py`; section in the training page | S1 | JN-4 |
| **H** | WP-H | `scripts/omnifold_train.py`; section in the training page | S1 | JN-5 |
| **I** | WP-I | `scripts/generative_report.py`; section in the fast-simulation page | S1 | JN-6 |
| **J** | WP-J | `scripts/sbi_diagnostics.py`; section in the SBI page | S1 | — |
| **K** | WP-K | `scripts/weak_supervision_tests.py`; section in the training page | S1 | JN-5 |
| **L** | WP-L | `scripts/compare_quantized_scores.py`; section in the deployment page | S1 | — |
| **O1** | WP-O items 1, 3, 4; the reader | `scripts/check_training_inputs.py`, `assets/table_reader.py`; section in the training page | S1 | JN-1, JN-3, JN-6 |
| **O2** | WP-O item 5 | `scripts/make_grouped_splits.py`, `scripts/check_split_integrity.py` | S1 | JN-1, JN-4 |
| **P1** | WP-P items 1–4, 6, 7 | `references/detector-signal-ml.md`; links in five hep-detector pages | S1 | JN-5 |
| **P2** | WP-P item 5 | `assets/waveform_regressor.py` | S1 | JN-5 |
| **Q1** | WP-Q item 1 | `scripts/correct_inputs.py`; section in the decorrelation page | S1 | JN-6 |
| **Q2** | WP-Q items 3 and 4 | `assets/calibration.py` | S1 | JN-3 |
| **Q3** | WP-Q item 2 | `references/data-strategy.md`; section in the decorrelation page | S1 | — |
| **M1** | WP-M1 | `evals/behavior/` | S1 | T8 checks the tool names |

| Page | File in `references/` |
| --- | --- |
| BDT page | `multivariate-analysis-bdt-nn.md` |
| Decorrelation page | `ml-analysis-decorrelation-and-systematics.md` |
| Training page | `ml-analysis-training-and-data.md` |
| Fast-simulation page | `fast-simulation-validation.md` |
| SBI page | `sbi-training.md` |
| Deployment page | `ml-analysis-validation-and-deployment.md` |

- G, H and K start with the present `train_bdt.py`; its command line does not change.
- Copying the `assignment` record into the run summary (WP-O item 5) is done by B2.
- If a lane still needs a change in `train_bdt.py` or `bdt_inputs.py`, it makes it on its own branch as a separate commit, on record with `allow <lane> <path> --why …`, and tells the orchestrator. This is the exception to the rule on seams. F2 takes it in with the integration branch before JN-7. No lane waits for F2.
- The text on new configuration keys for the docstring of `train_bdt.py` goes into the lane folder, and F2 enters it in JN-7.

**When slots are few,** take the lanes in this order; it follows the longest chain first. With one worker this is the sequential plan.

1. A, S1, N1, N3 → S2 → B2, C2, B1, C1, F2
2. D1, O2, O1
3. E, D2, P2, Q2, F1, G
4. P1, Q1, Q3, M1, H, I
5. J, K, L

Parallel work shortens the time and does not lower the cost: core-hours stay the same, and every worker and reviewer reads its own copy of the instructions.

#### Joins

A join runs acceptance rows of Section 5 with the real output of all sides instead of a fixture. A lane is `merged` after its train and `done` after its joins in the lane table. JN-7 gates F2 and is listed there only for F2.

| Join | Lanes | Rows |
| --- | --- | --- |
| **JN-1** BDT chain | C1, C2, B2, O1, O2 | WP-C: all rows; WP-B "Folds" with a hash manifest of O2 |
| **JN-2** Templates | E, C1, D2 | WP-E "Refusal" and "Workspace" with real scores; then the example step |
| **JN-3** Networks | D1, D2, O1, Q2 | WP-O "Recovery"; WP-Q "Multiclass" through `inference.py`; WP-D "Compatibility" |
| **JN-4** Search | G, N3, B2, D1, O2 | WP-G "Batch", and confirmation with per-event scores for both trainers |
| **JN-5** Trainers in use | H, K, P1, P2, A, D1 | WP-H with both backends; WP-K "Valid method", "Sculpting"; WP-P with D1's modules; P1 enters the numbers of P2 for "Shrinkage" and "Noise" in its page |
| **JN-6** Split test | I, O1, Q1, N1 | Every row that uses the split test |
| **JN-7** Speed | B1, B2, C2, with F2 | WP-F "Same answer", "Speed", "Memory"; the parent is the S2 commit |

- A join is a small lane: a worker of its own, on its own branch from the integration HEAD that contains all its lanes. It writes its tests and records (`lanes/jn-<n>/`), passes the gates and the listed rows, and goes through the merge train.
- If a row fails, the same worker makes the fix on this branch, in the file of the lane at fault, and a fresh reviewer reads that diff.
- **JN-7 is different:** it runs on F2's branch, after that branch has taken in B1, B2 and C2, and before F2 merges. F2's review covers its own diff; the gates are repeated, not the review, unless a conflict was resolved by hand. If a lane of JN-7 comes back after F2 was merged, JN-7 is a join like the others.
- **The example step** of JN-2 applies a trained BDT and writes the templates in the `--with-bdt` path of `examples/analysis-to-paper/`. The default run and its committed outputs stay unchanged. `examples/ml-classifier-to-inference/` is not used for this: it needs no ML backend, and these tools do.

#### Merge train

Only the orchestrator merges into the integration branch, with the driver, one train at a time. Start the next train as soon as one has landed.

1. `train new` takes the `ready` units, at most five **[Proposal]**, makes the branch and worktree of the train, and merges them.
2. Lane branches carry regenerated inventories, because G1 and G6 need them. These are no real conflicts: the driver keeps the present version of `docs/reference-inventory.*`, `docs/capability-map.md` and `tools/skill_scripts.json` during the merge and regenerates them after the last one. `docs/capability-map.json` is written by hand and has no such rule, which would drop rows without a message. The rule is not used for the merge of `origin/main` at T10.
3. Any other conflict sends the lane back to `building`. For A, N1 and N3, whose branches must not take in the integration branch, merge by hand on a separate branch and register it with `port`.
4. One job runs G1, G3 to G7 and the union of the lane-level tests on the head of the train: `submit TRAIN-<n> gates --commit <head of the train> …`. Then `train land N --result pass|fail`.
   - *Pass* needs a passed job of the train or `--evidence FILE`. The driver checks once more that no unit changed after it was `ready`, and moves the integration branch. If anything outside `docs/dev/hep-ml/` has moved there since, or a unit has changed, the train is `stale` and a new one is made.
   - *Fail:* the next trains are half as long, until the lane at fault stands alone and goes back to `building`.

Apart from `docs/dev/hep-ml/`, nothing reaches the integration branch except through a train: S1, S2, joins and repair units use it too.

A lane that is still building takes in the integration branch only for an interface change or before its own join, and then with `take-in`: a plain merge would conflict in the generated files.

### 3.8 When something does not work

Only the three points of Section 2.2 wait for the author. Never act for the author there, and never answer a permission prompt or change a permission setting to get past one.

**The ladder.** A gate, an acceptance row or a review finding that is not met goes through these steps, without asking:

| Step | Do | Limit |
| --- | --- | --- |
| 1 | Repeat a test that looks unstable: alone, and once more at the same level (G2) | Once |
| 2 | The worker diagnoses and fixes | 3 rounds |
| 3 | A **new** worker gets the card, the code and the failure record, not the first worker's explanation | 2 rounds |
| 4 | A new reviewer decides, with a run or a simulation as evidence: is the code wrong, the test wrong, or the condition of this document wrong? A wrong test is corrected and must still fail on the broken variant; a wrong code goes back to step 3 once | Once |
| 5 | **Leave out** the part that fails, if it is an additional option or mode and all other rows hold without it | – |
| 6 | **Park** the lane with its evidence. Its branch stays | – |

- **Step 4.** A condition found wrong is not edited: it is recorded with the evidence in `follow-ups.md`, the row counts as not met, and step 5 or 6 follows.
- **Step 5 never leaves out** a warning, a refusal, a control, an uncertainty or a statement of power; the default path; a field or option of an interface; a test of a part that stays; a piece of a P0 fix. Otherwise remove the part's code, text, tests and registration and every mention elsewhere, and list the row in the `ACC` evidence as `not met, left out`, in `follow-ups.md` and in the final report.
- **Step 6.** A join is never parked: park the lane at fault, for JN-7 lane F2. A parked lane leaves no trace in the shipped files; its stub, registrations and routes are removed before T8.

**Other cases**

| Case | Do |
| --- | --- |
| A change to a contract schema or to a skill description would be needed (D6) | Step 5 or 6; describe the change in `follow-ups.md` |
| Two passages of this document contradict each other | Take the one that is stricter for the user's result, record both, go on. If neither is stricter, take the later section |
| A lane that others need to start is parked | The driver marks those `blocked`; they start by themselves when it is released |
| A lane whose **interface** others use is parked | The driver asks for each consumer, merged ones too. The consumer leaves out the part that uses it (step 5), or is parked. Enter the decision with `ack`. A fixture is no substitute in shipped code |
| A join lacks a parked lane | It runs with the others. If the lane comes back later, the driver opens the join again. With fewer than two lanes left it is blocked, and the lanes left carry the note `rows not run` |
| A join fails after the ladder | Take the lane at fault out and run the join again. If the fault cannot be assigned, take out every lane whose rows failed |
| **A merged lane must go** | Open a repair unit: `git revert -m 1` of the lane's `merge_commit` in `state.json`, never of its field `merge`, which is the head after the whole train; reverting that would take out other lanes too. Check that the diff touches only this lane's files and the inventories. Regenerate the inventories, settle its consumers, run the joins of the consumers. After its train, set the lane to `building`, then `parked`. Write in `follow-ups.md` that its return begins with reverting this revert. If more than two other lanes would be affected, take out only the part concerned |
| `main` has moved | Ignored until T10, except for the sign-off pack |
| T0: no Slurm, no accounting, or the node job fails twice | Do not start; report with the output |
| T1: a baseline cannot be made | Split the run further. If it still fails, treat every test of the missing part as passing at baseline, and say so |
| T8 or T10: a gate fails | Steps 1 to 4 with one worker, then take out the part or the lane. At T10, if the failure comes from `main`, hand over the branch with the list of failures |
| `budget-stop` in `next` | Tell the author once, with the figure that is missing. If nothing else is running, park the listed lanes with the reason `budget` and go on to T8. If joins or T8 themselves are listed, the reserve is used up too: end the session with the state saved |
| All of S1 fails | Park it; only the P0 lanes go on. Report at once |

### 3.9 Slurm jobs and budget

**Login node:** editing, Git, static checks, and test selections of a few CPU-minutes.

**Slurm jobs:** the full suites, every study, every timing, every training beyond a smoke test. Every job is submitted through the driver, which gives it a run worktree of its own at one commit.

**The job wrapper** (written by the driver)

- checks that `HEAD` is the expected commit and that no tracked file changes;
- makes a folder of its own on node-local scratch as `TMPDIR` (configuration key `scratch` if that is not the usual place);
- sets the BLAS and OpenMP thread counts;
- sets `HEP_MODULE_TIMEOUT` (1800) and `HEP_AMS_OPTIONAL_TIMEOUT` (2400), the same in every run, and leaves `HEP_SLOW_TESTS` unset (fast tier);
- records the exit code of the command in a file and itself exits non-zero only for an infrastructure fault, so that a failed test is judged by the gates and not by the Slurm state.

**What a command must do**

- Pass `--jobs $HEPML_CPUS` and `--out $HEPML_OUT` to `run_all_checks.py` and `check_relocation.py`: their default follows the CPUs of the node and not of the job.
- Write only under `$HEPML_OUT` and `$TMPDIR`, because all tasks of an array share one worktree.
- Run slow-tier tests of a changed module on their own, with `HEP_SLOW_TESTS=1` and a limit of 5,400 s.
- Give the relocated run a `TMPDIR` on a node-local disk with no `.git` or `hep-research.project.json` above it.

**Arrays.** The number of a task is `$HEPML_TASK`, counted from 0, and the number of tasks `$HEPML_NTASKS`. Shards count from 1: `--shard $((HEPML_TASK+1))/$HEPML_NTASKS`. Everything that repeats runs as a job array: the shards of G2, the parts of the relocated run, toy studies, seeds. Task i of a toy study uses seed = base seed + i, writes counts and not verdicts, and one short job adds the counts and applies the gate. The number of toys and the base seed are in the card, so the result does not depend on the number of tasks.

**Timings** (WP-D, WP-F) compare parent and new code in the same job, on the same node, with the same thread count, three repetitions, median reported.

**Results** are `pass`, `fail` (a command failed), `cancelled` and `infrastructure`.

- The driver resubmits once by itself, only the tasks that ended badly: unchanged after `PREEMPTED` or `NODE_FAIL`, with twice the time and memory after `TIMEOUT` or `OUT_OF_MEMORY` if the limits allow it. A job that a person cancelled is not repeated.
- After `infrastructure`, split the job or lower its size, once; then park the lane.
- A job that `poll` reports as pending for more than a day is cancelled and submitted once with a smaller request.

**Records.** The driver keeps the `sbatch` line, job id, commit, requested resources and `sacct` states. Add the seeds and the resources used to the study.

**Budget**

- Each card declares its core-hours. A lane may use up to 1.5 times that figure **[Proposal]** if the total allows it, and is parked beyond.
- The driver charges every job from `sacct`. It keeps 30% of the budget **[Proposal]** for what checks merged work: T2, joins, trains, repairs and T8 to T10. Lanes, S1, S2 and T1 cannot use that part.
- It keeps all running jobs together within the number of cores.

### 3.10 State and sessions

**The state** is `state.json` in the work root, kept by the driver. The orchestrator commits two copies in `docs/dev/hep-ml/` after T0, after every train, and after every fix round of T8, T9 and T10:

- `STATE.json`: the field `state` of the driver's `report`, without private paths. `init --restore` rebuilds the state from it. Run `tools/check_packaging.py` before committing it. An absolute path that is not in the driver's configuration is stored as `<path>` and does not come back, so name the test environment there (`environment`).
- `STATE.md` for people: the block below and a log. The orchestrator keeps the fields above `lanes` by hand; the table of units comes from `report`.

A worker writes only its own `lanes/<lane>/state.yaml`, or `lanes/jn-<n>/state.yaml` for a join: status, head, card sha256, gates, review counts, joins passed, next action. The orchestrator copies the status over.

```yaml
task_file_sha256: <sha of this file as copied at T0>
base: {commit: , plugin: , contracts: , core: }
main_checkout_t0: {head: , porcelain_lines: }
preconditions: {P1: , P2: , P3: , P4: , P5: , P6: }
slurm: {partition: , account: , qos: , max_walltime: , budget_core_hours: , gpu: , job_settings: {HEP_MODULE_TIMEOUT: 1800, HEP_AMS_OPTIONAL_TIMEOUT: 2400, HEP_SLOW_TESTS: unset}}
decisions: {D1: , …}         # adopted or changed, with date
open_questions: {OQ-1: "default", …}
steps: {T0: {status: }, …}   # not-started | in-progress | done | blocked
interfaces: {version: 1, changes: []}
lanes:                       # waiting | building | review | ready | merged | done | parked | blocked | dropped
  A: {package: WP-A, status: , branch: , worker: , head: , merge_commit: , joins: []}
trains: []                   # {n: , branch: , base: , head: , lanes: [], jobs: [], result: }
parked: []                   # {unit: , step of the ladder: , evidence: }
next_action: ""
```

**Every session starts the same way,** whoever starts it:

> Continue the hep-ml task: read `docs/dev/hep-ml/STATE.md` in the integration worktree, `claim` the task, run `poll` and `next`, and carry on. If the claim is refused, end without doing anything.

The work root for `--root` is in `<top>/.claude/hep-ml-work-root` (P4).

`claim` is refused while another session has used the driver in the last 15 minutes; `wait` renews that time. So a restart that comes too early does no harm. If the session can schedule a message to itself or a task, it may offer to use this sentence, for example every two hours while jobs are running; the author decides.

**Replacing a worker.** A worker that no longer answers, as after a session has ended, is replaced: a new worker enters the same worktree, reads the card, `state.yaml`, `git status` and `git log`, commits or discards what it finds with a note, and goes on.

### 3.11 Working with the driver

`python3 <work root>/bin/hepml_driver.py --root <work root> --session <id> <command>`. The orchestrator chooses the id once per session. All commands are listed at the top of the program.

**Configuration** (`init --config FILE`), from P4 and `facts`:

```json
{"top": "<main checkout>", "work_root": "<work root>", "integration": "task/hep-ml",
 "integration_worktree": "<main checkout>/.claude/worktrees/hep-ml",
 "partition": "", "account": "", "qos": "", "scratch": "", "environment": "<test environment>",
 "budget_core_hours": 100, "max_cores": 64, "max_hours": 24, "max_mem_gb": 64, "max_array": 500, "max_workers": 8}
```

Run `init` again with a changed file to change a value, for example after the author raised the budget; then set lanes parked for the budget to `waiting`.

**Loop of the orchestrator**

```
claim                         at the start of a session
repeat
    poll                      jobs that ended: tell the owner; enter the gates of trains and steps
    next                      then, in the order given:
        start U               set U building; start a worker
                              (T0, T1, T2, T8 to T10: do it yourself or with a worker, then set U done)
        continue U            is somebody on it? if not, start a worker or reviewer in the same worktree
        mark-ready U          ready U
        check-consumer U      Section 3.8: leave the part out or park; then ack
        new-train             train new → submit TRAIN-n … → train land
        judge-train           the open train: enter its result with train land
        budget-stop           Section 3.8
        hold U                nothing to do now
    a worker is finished      set U review; start the reviewer; the worker submits the gate jobs
    a finding or failed gate  set U building; back to the worker (ladder of Section 3.8)
    after a train             report → STATE.json and STATE.md, commit
    nothing but jobs left     wait     (returns after 9 minutes at the latest; call it again, or run it in the background)
until finished
```

- **Workers** enter their own gates (`gate … --commit … --evidence FILE`) and submit their own jobs (`submit`). The orchestrator enters a review from `review.json`.
- **How a worker follows its job:** `submit` returns the folder `out`. When `rc.<task>` appears there, the task has ended: 0 means passed, and `out.<task>` and `err.<task>` hold the output. `squeue -j <id>` shows whether the job is still there. If it has gone without an `rc` file, the worker tells the orchestrator, whose `poll` judges and may resubmit it. A worker never uses `poll`, `wait` or the orchestrator's session id.
- **Repairs, reverts, interface changes and the rest of the P0 branch** are units of their own: `fix --why TEXT` opens `FIX-n`.
- **JN-7:** `take-in F2`, the gates again for F2, `set JN-7 done`, then `ready F2`.

**What the driver refuses**

| Refused | Then |
| --- | --- |
| `ready` with a gate missing, failed or from an older commit, without an independent review, or on a head that failed alone in a train | Do the missing work |
| `ready` with a file of another lane | Take the change back. If the lane table forgot a file, `allow` it with a reason; the report lists it |
| `ready` because an interface it uses is gone | Decide as in Section 3.8, then `ack` |
| A pass without an evidence file | Save the output |
| A job above the limits, the cores in use or the budget | Make it smaller, or wait for a job; if it can never fit, park the lane with the reason `budget` |
| A P0 lane that wants to take in the integration branch | Use a separate branch and `port` |
| A command because another session holds the task | End this session |

A mistake in the driver itself is fixed in the work root, tested, and noted in `follow-ups.md`; its rules on gates, reviews, ownership and budget are not relaxed.

---

## 4. Rules for everything that is built

### 4.1 Decisions in detail

**D1. Data and templates are scored by the same rule.** For a k-fold model the default is `own-fold`: every event, simulated or real, is scored by the model of its own event-number fold. Averaging the k models is not the default for data, because the average is a different function. On synthetic events that no model was trained on, a cut set for 10% signal efficiency with own-fold scores gave 8.7% with averaged scores for a depth-3 model, and 5.7% for a depth-6 model (Appendix A, E3). If data were averaged and templates were not, the templates would describe another observable.

**D2. Training weights are normalized to mean |w| = 1 by default** in `train_bdt.py`. A constant factor on all weights must not change a classifier. Evaluation keeps the signed physics weights.

**D3. Extend before adding.** New options go into `train_bdt.py`, `train_classifier.py` and `inference.py` where they fit. A new script is added only for a new job. Existing invocations keep working.

**D4. Ownership.**

| Topic | hep-ml (this task) | Other skill, unchanged |
| --- | --- | --- |
| Systematics | Scores of varied samples through the frozen model; binned templates with the MC error of each difference | hep-statistics: smoothing, pruning (`syst_templates.py`), fits |
| OmniFold | Training, weights, ensembles, bootstrap replicas | hep-statistics: coverage, choice of iterations, final result |
| SBI | Diagnostics of the trained estimator | hep-statistics: coverage claim of the final interval; `bayes_calibration.py sbc` stays its check of a conjugate computation |
| Fast simulation | ML-side report | hep-detector: the statement about the detector |
| Trigger | Score agreement and migration | hep-detector: turn-on measured in data |
| Weak supervision | Null and injection harness | hep-statistics: global significance |
| Detector signals (WP-P) | Training, inputs, uncertainty of the learned estimator | hep-detector: front-end physics, optimal filter as reference, validation of the reconstructed object |
| Data control samples (WP-Q) | How a sample is used as training labels | hep-measurement and hep-detector: selection and purity of the sample; hep-statistics: sWeights |

**D5. No new required dependency.** NumPy and SciPy, plus the existing optional extras `bdt`, `torch`, `root-uproot`, `columnar` and, for tests only, `pyhf`.

**D6. No contract change is planned.**

- `ext_ml_artifact.json` already has the validation blocks these tools fill: `regression_validation`, `generative_validation`, `sbi_validation`, `anomaly_validation`, `reweighting_validation`.
- If a field turns out to be missing, the part that needs it is left out or its lane parked (Section 3.8), and the field is described in `follow-ups.md`. If the author later agrees, all packages share one contracts minor under the placeholder `CV-ML`, numbered at merge.
- The skill description stays unchanged. WP-P's row in `SKILL.md` and the extended rows in `ml-analysis.md` do change what the skill reads first, and `docs/maintenance.md` asks for a live routing rerun of the skill's cases in that case. That run is paid, belongs to T10 and needs the author's approval; the static routing checks run in every package.

**D7. Generic language-model engineering is out of scope.** No new content on LoRA, serving or large-model scaling.

**D8. Two shared files are split without a change of behaviour,** so that lanes do not edit the same function: `train_bdt.py` (791 lines, 255 of them in `run`) and `train_classifier.py` (743 lines). Command lines, output files and output fields stay the same. The new modules live in `assets/`, because every file in `scripts/` must be a command-line tool with its own registration.

### 4.2 Design requirements (every package)

- **Correct.** At least one check whose expected value does not come from the code: a closed form, an exhaustive enumeration, or another implementation. No silent clipping, dropping or repair.
- **General.** No experiment name, bin or cut is built in. Collider, fixed-target, neutrino and cosmic-ray inputs work through configuration: a bin column may be pT, energy or rigidity, a group may be a run, period or simulation seed.
- **Flexible.** Every choice that changes a result is an input. It is recorded in the output, and `defaults_used` lists the defaults taken.
- **Efficient.** The card names the largest input it was run on, with time and peak memory.
- **Labelled.** Status labels are carried from inputs to outputs. No tool here reads or writes observed data of a blinded signal region: unblinding happens outside the agent session (`unblinding` in `contracts/schemas/project_config.json`).

### 4.3 Comparing an AUC with 0.5

**Never compare the pooled out-of-fold AUC of a k-fold model with 0.5.** Its scores are not independent:

- With no signal the usual rank formula understates the spread of the AUC, by a factor of 1.2 to 1.4 in the reviewers' toys.
- Its mean is **below** 0.5, because the score offset of each fold is anticorrelated with its class fraction: 0.490 ± 0.001 for depth 1 and 0.497 ± 0.001 for depth 3 (400 toys, 2,000 events, 5 folds), against 0.500 ± 0.001 for the mean of the per-fold AUCs.

Use the mean of the per-fold AUCs (`auc_weighted_per_fold`) or one split into training and test groups. Wherever this document asks for "0.5 within its uncertainty", the uncertainty comes from repeated toys, from a permutation that repeats the whole fit, or from a single split into training and test groups.

### 4.4 What every new script has

All put in place by S1:

- the interpreter guard and `--status`;
- an entry in `tests/skills/test_cli_robustness.py`, the README count, an updated `tools/skill_scripts.json`;
- a route as in G7;
- tests in `tests/skills/hep_ml/`;
- a capability-matrix row with an honest status, and a CHANGELOG line.

---

## 5. Packages

Each package has its job, what to build, and the acceptance table that decides whether it is done.

### WP-A — Two scientific fixes in `train_bdt.py` (P0)

`train_bdt.py` first shipped in 0.14.0, so both defects affect 0.14.0 to 0.92.1; confirm the range from the history of the changed functions. Each fix is its own `sci-fix:` commit, ledger entry and advisory. Proposed severity: S1 for both (a wrong number with status `ok`).

#### Defect A1. Small training weights silently disable learning

Physics weights go to XGBoost unscaled. Its `min_child_weight` (default 1) is compared with the summed hessian, which is proportional to the weights. With small weights no split is allowed, and the run ends with `status: ok` and no warning. Same 20,000 events, weights multiplied by a constant:

| Weight per event | 1 | 0.01 | 0.001 | 0.0001 |
| --- | --- | --- | --- | --- |
| AUC | 0.791 | 0.791 | 0.691 | 0.499 |

- A prototype that divides by the mean |w| of the training rows gives 0.7911 for every factor from 1 to 1e-5.
- The scikit-learn backend fails later, through its fixed `min_hessian_to_split` of 10⁻³: AUC 0.792 at factor 10⁻⁴, but 0.497 at 10⁻⁶ and below, again with `ok`. Both backends need the fix.

**What the mean does not cure.** If the two classes have very different weights, as physical weights of a rare signal do, the small class can still be starved after the overall normalization. So the fix needs a warning and a remedy as well. Same toy, one fit on 20,000 training events (through `train_bdt.py` with two folds only 8,000 events train, and 10⁻⁴ already gives 0.497):

| Signal weight / background weight | 1 to 10⁻³ | 10⁻⁴ | 10⁻⁵ |
| --- | --- | --- | --- |
| Normalized weight sum of the signal | 20 and more | 2 | 0.2 |
| AUC with mean \|w\| = 1 | 0.793 | 0.765 | 0.500 (no split) |
| AUC with equal class sums | 0.793 | 0.793 | 0.793 |

**Fix A1**

1. **Normalize.** For both backends and each fold, divide training weights by the mean |w| of that fold's training rows, computed with `math.fsum`, round the result to float32, and use the same factor for the early-stopping weights. Weights whose mean |w| is zero or not finite are refused (exit 2). Config key `training_weight_scale`: `mean-one` (default) or `none`.
2. **Record** the factor per fold in the run summary.
3. **Fail when nothing was learned.** If no tree of a selected fold model has a split, return `failed` (exit 1), name the fold, and leave no `run_summary.json` in `--out-dir`, not even one of an earlier run.
4. **Warn** when the normalized weight sum of the smaller class in a fold is too small, and name `class_balancing: equal-sum` as the remedy. The limit is
   - XGBoost: 10 × the `min_child_weight` of the selected point (1 if not set) **[Proposal]**;
   - scikit-learn: 0.02 **[Proposal]**, because its limit is the fixed hessian floor of 10⁻³ (four toys: AUC unchanged at 0.02, lower by 0.007 to 0.009 at 0.002).
5. **Class balancing:** `class_balancing`: `none` (default) or `equal-sum`, the names `train_classifier.py` uses. An own commit, made **before** the rest of this fix, whose warning names it. It acts per fold on training weights only, needs a positive net sum in each class, and is refused for `task: regression` (exit 2). It changes the prior, by a slightly different factor in each fold, so the factors are recorded per fold; probabilities then need `calibration.py` on out-of-fold scores.
6. **Document,** in the docstring and in `references/multivariate-analysis-bdt-nn.md`:
   - for XGBoost `min_child_weight` and `reg_lambda`, and for scikit-learn `reg_lambda`, now refer to normalized weights;
   - in the scikit-learn backend `min_child_weight` is `min_samples_leaf`, a number of rows, and does not change;
   - runs whose mean |w| was not 1 will change, and an integer weight is no longer equivalent to that many copies of the event.

#### Defect A2. The Asimov objective depends on row order

`best_asimov` evaluates a cut after every event, including between events with equal scores. No real cut can separate those. If signal rows come first in the file, tied signal is counted before tied background. The same 40,000 events:

| Row order | Selected model | AUC | Reported Z |
| --- | --- | --- | --- |
| signal first | depth 1, 3 trees | 0.673 | 10.59 |
| mixed | depth 3, 100 trees | 0.744 | 1.71 |

Evaluating only between distinct scores gives Z = 1.557 for the first model, both in file order and after a random shuffle.

**Fix A2**

1. Evaluate cuts only at the last event of each group of equal scores.
2. Report the chosen cut, s, b, and the background effective entries n_eff above it. Warn when n_eff < 10 **[Proposal]**.
3. Add the optional config key `asimov_min_background_neff`; cuts below it are not considered. Default: not set, so the fix changes nothing but the ties.
4. `best_asimov` keeps returning Z only; a second function gives the details. Otherwise the evidence test would error on the parent instead of failing.

#### Separate commit: event numbers and the form of the keys

**Large event numbers.** Event numbers above 2^53 pass through `float()` and lose their last bit. With K = 2 all land in one fold and a valid input is refused as `incomplete`; with K = 3 the run completes with another, still valid, fold assignment; with K = 4 two folds stay empty. Parse integers as integers. Below 2^53, fold assignments of integer keys, and of text keys without a zero fraction, must be identical to before.

For K > 2 this changes scores, so the ledger entry says so. The maintainer decides between `robust-fix:` and `sci-fix:`; use `sci-fix:`, and the sign-off pack names the choice.

**Form of the keys.** Today a key is hashed as it is written, so a run number stored as 1.0 instead of 1 gives another fold for a composite key (49% of events in the review) and another validation part for a single key. Record one form per key column, integer or text, and bring the keys to it before the fold hash and the validation hash:

1. Remove a zero fraction from text values as `canonical_key(value, case_sensitive=True)` of `check_split_integrity.py` does ("1.0" becomes "1", "007.0" becomes "007"). Every CSV cell is read as text; without this step 67% of events changed fold for float run numbers in a CSV file.
2. A column is integer when every value is an integer, a whole-number float below 2^53, or text that is a plain decimal integer without leading zeros. Otherwise it is text. Case is kept.
3. For a single key column the choice between "event number mod K" and the hash stays as today.

This changes results only for float-typed keys and for text with a zero fraction, which the ledger entry says.

#### Acceptance

| Row | Condition |
| --- | --- |
| A1 invariance | On both backends, factors 1e-8 to 1e3 give identical selected points, and scores equal within 1e-6, for unit and for spread weights. scikit-learn passes only with the summation and rounding of fix item 1: a plain `np.mean` leaves constant weights at 1 ± 1 ulp, equal-gain splits are then resolved differently, and scores moved by up to 0.13 (AUC by less than 0.001) in 10 of 40 and 33 of 60 runs |
| A1 starvation | At weight ratios 10⁻⁴ and 10⁻⁵ XGBoost warns or fails. scikit-learn reaches the analytic AUC at both without help and does not warn. XGBoost with `equal-sum` reaches the analytic AUC within 0.015 |
| A1 negative control | XGBoost with `training_weight_scale: none`: factor 1e-4 gives `failed` (no split), and factor 1e-3 on the WP-A toy reproduces the parent's degraded AUC or `failed`. scikit-learn with `none`: factor 1e-4 still trains, factor 1e-8 gives `failed` |
| A1 analytic | Two unit Gaussians, shift (1, 0.6): the Bayes-optimal AUC is Φ(√1.36/√2) = 0.795. At factor 1e-4 the tool reaches it within 0.015 **[Proposal]** |
| A1 independent | The test calls scikit-learn's `HistGradientBoostingClassifier` directly, on the same folds with unit weights; the tool at factor 1e-4 agrees within 0.01 AUC **[Proposal]** (independent implementation, third-party basis). Agreement of the tool's own two backends is only a consistency check, because both are in the module under test (`docs/maintenance.md`) |
| A1 no split | Constant features give `failed`, exit 1 |
| Key form | The same events with integer, whole-number float and text-integer keys, single and composite, each written as `.npz` and as CSV, give identical folds, validation parts and scores; keys with leading zeros stay text; integer-key runs equal the parent's |
| A2 exhaustive | For all label and order combinations of up to 7 events with ties, the result equals a brute-force maximum over distinct thresholds (a finite domain, so this entry can reach C4) |
| A2 analytic | s = b = 10,000 with all scores tied gives Z = √(2(20000 ln 2 − 10000)) = 87.90 |
| A2 property | For fixed scores, any permutation of rows gives the same Z and cut. End to end, a permuted file may change scores through XGBoost's floating-point sums (up to 0.18 for single events in the test made with spread weights), so there only this is required: in Appendix B's two orders the same model is selected, and Z agrees within 5% **[Proposal]** |
| Unchanged | The committed `examples/analysis-to-paper/` output is byte-identical. That run uses no BDT, so also: `run.py --with-bdt` (unit weights) gives the same scores and AUC on the parent and on the fix |

The three paragraphs below (Evidence, Existing tests, Records) are acceptance conditions too and belong to ACC.

**Evidence.** A1 at least C3 and D2; A2 C4 and D2, as `docs/maintenance.md` asks for a finite domain.

- Evidence tests use only inputs and output keys that the parent has, because a missing key on the parent does not count as a failure.
- An oracle written by the executing agent counts only with one of the four bases of `docs/maintenance.md`: a located source that was read, a third-party implementation, an exhaustive enumeration, or a person. So the analytic checks (0.795, 87.90) need their source in `scifix-sources.json` and `scifix-claims.json`.
- The card lists every oracle with kind, basis and `expected_from`.

**Existing tests.** Two tests of `tests/skills/hep_ml/test_train_bdt.py` change, each in the commit of the fix that changes it, and the ledger entry names them. These two changes are approved with this document; WP-A changes no other existing test.

- `test_integer_weights_equal_duplicated_events` sets `training_weight_scale: none`, because under `mean-one` the two files have different means while `reg_lambda` and `min_child_weight` stay fixed (scores differ by about 0.1). A second case with `mean-one`, `reg_lambda: 0` and `min_child_weight: 0` keeps the identity within 1e-6.
- `SklearnBackend`'s `test_one_empty_validation_part_still_trains` gets `min_child_weight: [5]`: fold 0 trains on 20 events and cannot split with scikit-learn's default leaf size of 20. Its present configuration becomes a test of the new `failed`.

**Records.** A second commit per fix, because the entry holds the full hash of the fix commit. Entries in `docs/evidence/sci-fixes.json`, two advisories with the next free numbers, a VALIDATION section. Advisory remedy: rerun BDTs trained with non-unit weights, on either backend, or with `objective: asimov`.

---

### WP-N — Three verdict fixes in the checking tools (P0)

These tools decide whether a model may be trusted, so a wrong verdict passes on unnoticed. Same process as WP-A, oracle bases included: one `sci-fix:` commit, ledger entry and advisory each. Proposed severity: S2 (wrong verdict). First releases with the scripts: 0.14.0 for the domain-shift report, 0.3.0 for the model comparison.

#### Fix N1. `domain_shift_report.py` does not see a change of correlation

**Defect.** Every per-feature distance uses one variable at a time, and the classifier test uses only the features and their squares. Two samples with equal marginals and correlation 0 against 0.8 return `ok`, `shift_detected: false`. The reference `ml-analysis-training-and-data.md` asks for "correlations between pairs", and a network does use them.

**Pairwise products.** Add them to the logistic design. In a prototype (20,000 events per sample):

| Correlation of the target | 0 | 0.1 | 0.3 | 0.8 |
| --- | --- | --- | --- | --- |
| z, features and squares (today) | 0.5 | −1.0 | −1.7 | −6.3 |
| z, with products | 0.2 | 7.9 | 27 | 88 |

- Report the pairs with the largest correlation difference as `pair_drivers`. Offer `--classifier bdt` when the extra is installed, for shifts of higher order.
- The number of products grows with the square of the number of features. Above 50 features **[Proposal]** use a declared list `--pairs`, or the BDT, and never drop pairs silently.
- Require at least 10 training rows per column **[Proposal]**. Keep the fit finite with a ridge (10⁻³ **[Proposal]**; with today's 10⁻⁶ the fit with products diverged at a 6σ shift), and report `not-converged` instead of using a failed fit.
- The output states what the test cannot see.

**The split test (I5).** The p-value needs a valid null as well. The shipped test pools out-of-fold scores but uses the rank formula of a fixed classifier. With no shift its z then has a spread of 1.3 to 1.4, and with products it gave 7% to 10% alarms at 5% nominal. Instead:

1. **Halves.** Train on half of the groups, test on the other half. Halves are drawn within each sample. A group label present in both samples goes to the same side in both, unless the two group columns name different kinds of group.
2. **Variance** from the group sums of the AUC influence terms, V_r and V_t for the two samples.
3. **Quantile** of Student's t with Welch–Satterthwaite degrees of freedom, (V_r + V_t)² / (V_r²/(G_r − 1) + V_t²/(G_t − 1)), where G_r and G_t are the numbers of test groups. Ungrouped rows count as one group each. Never use the total number of groups: thousands of ungrouped simulated rows would hide that the data have 10 test runs, and the test alone then gave 7% to 12% alarms at 2.5% nominal, against 4% to 6% with this formula.
4. **Zero variance.** If both variance terms are zero, the test half is perfectly separated or the scores are constant: AUC above 0.5 counts as a rejection, AUC of 0.5 or below as none. Report `perfect_separation` and null for t and the degrees of freedom, never NaN.
5. `shift_detected` combines the KS family and this test, so each gets half of the declared error rate.

| Prototype of the split test, 5% nominal, 300 toys | False alarms |
| --- | --- |
| both samples in 20 runs: 2 features, offset 0 / 5 features, 0.3σ / 2 features, 1σ | 16 / 16 / 14 |
| simulation ungrouped: 2 features, 0.3σ / 5 features, 1σ | 6 / 19 |
| Power: correlation 0.1, 20,000 rows per sample, at 2.5% | found in 20 of 20 |

#### Fix N2. The same tool gives false alarms on grouped data

**Defect.** `--group-column` only sets the classifier folds. The KS p-values still count every row as independent. With 20 runs of 100 events per sample and a run-to-run offset of 0.3σ, two samples of one population were called shifted in 23 of 60 trials (25 of 60 in the draw of Appendix C), against 3 of 60 without the offset. The row-level classifier test on grouped data gave 23% (0.3σ) and 37% (1σ) alarms.

**Group bootstrap.** With a group column, take the p-values from it: resample whole groups within each sample and compare the observed distance with the distances of the centred resamples. Permuting groups between the samples is not enough: it needs exchangeable groups, and simulation without runs against data in runs is the usual case. There it gave no alarm at all in 100 trials, so it would have no power.

| Prototype, 5% nominal | False alarms |
| --- | --- |
| Row-level p-value, simulation ungrouped, data in 20 runs | 39 of 100 |
| Group bootstrap, same case | 4 of 100 |
| Group bootstrap, both in 20 runs, offset 0 / 1σ | 10 / 5 of 200 |
| the same, 0.3σ | 65 of 1,000 |
| the same with spread weights, 0.3σ | 61 of 1,000 |
| Group bootstrap, both in 8 runs, 0.3σ | 74 of 1,000 |
| Group bootstrap, both in 5 runs, 0.3σ | 25 of 200 |

- **Few groups.** The bootstrap undercovers, so it does not run below 8 groups in a grouped sample **[Proposal]**.
- **Mixed cases.** `--reference-group-column` and `--target-group-column` may differ or be absent. Ungrouped rows count as one group each.
- **Classifier test** on grouped data: the split test of N1.
- **Number of resamples:** at least 20 × features / α, with α the halved error rate, because a bootstrap p-value cannot fall below 1/(B + 1).
- **Large ungrouped samples.** With 20 features that is 16,000 resamples, and drawing rows for a million simulated events would take of the order of an hour. Draw instead the per-bin sums on a fine fixed grid of the pooled distribution (multinomial counts; for weights, with the variance Σw² per bin), and use the same grid for the observed distance in the p-value. The card gives the time for 1,000,000 simulated and 100,000 data rows with 20 features.
- **Other row-level p-values** on grouped data, `binned_chi2` and the per-period KS, get the same bootstrap, or report the distance without a p-value when a period has fewer than 8 groups.
- `--seed` now drives the split and the resampling. `--folds` is still accepted and validated as today, and the output says that the split test does not use it.

**Verdict.** It joins two tests, each with its own half of the error rate, so one valid rejection is enough. A test that cannot run (too few groups, too few training rows per column, a fit that does not converge) is named with its reason.

| `shift_detected` | When | Status |
| --- | --- | --- |
| `true` | Any validly run test rejects at its own share | exit 1, `domain_shift.status: checked` |
| `false` | Both tests ran and neither rejects | exit 0 |
| `null` | Otherwise | `incomplete` with the reason, exit 3, `domain_shift.status: not-checked`; distances still reported |

Without this rule a 1σ shift with 10 features and 600 rows per sample, which the tool finds today, would become `not-checked`.

**Measured size of the full verdict** (prototype, 20 runs in the grouped samples, half of 5% each):

| Case | False alarms |
| --- | --- |
| 2 features, 0.3σ | 13 of 300 |
| 2 features, 1σ | 14 of 300 |
| 2 features, 1σ, simulation ungrouped (2,000 rows) | 19 of 300 |
| 5 features, 0.3σ, simulation ungrouped (2,000 rows) | 18 of 300 |
| 1σ, simulation ungrouped (20,000 rows), with and without weights | 7.2% to 7.7% (three runs of 2,000 toys) |

The method is slightly too liberal in the last case; the reference page states the measured sizes.

#### Fix N3. `compare_model_runs.py` ignores the test sample

**Defect.** The interval covers the spread over seeds only. All seeds are scored on one finite test sample, which favours one model by chance. Two models of equal true AUC, 5 seeds, 2,000 test events: the tool said "Supported … better" or "worse" in 57 of 60 trials.

**Fix**

1. **Per-event scores (I6).** A new input takes them for each seed with labels, weights and groups. The variance is the sum of two parts: the test-sample part from a paired bootstrap over test groups with the seeds fixed, and the seed part from the spread of the paired seed differences. The interval uses a Student-t quantile with Welch–Satterthwaite degrees of freedom. A percentile bootstrap over 3 to 10 seeds would be too narrow, which this tool was already corrected for once.

   In a Gaussian check (3, 5, 10 seeds; test-sample part from zero to three times the seed part) equal models were called different in 4.9% to 5.9% of cases, and 7.7% in the worst one (3 seeds, ratio 0.3).
2. **Seed scores alone.** An interval that excludes zero no longer gives "Supported … better" or "worse" but a sentence that starts with `seed-difference-only` and says "on this test sample". The "Not supported" text for an interval that contains zero stays, because an existing test reads it. The numeric fields keep their names and values.
3. **Reference.** Update `ablation-and-design-review.md`: seed spread is one floor, test-sample size is the other.

#### Acceptance

| Row | Condition |
| --- | --- |
| N1 power | Correlation 0.1 in one pair at 20,000 events per sample is detected in at least 95 of 100 toys with 2 and with 5 features; with 20 features the power is reported (43 of 60 in the review) |
| N1 size | For equal samples with 2, 5 and 20 features `shift_detected` is true at most at the declared rate plus 3 binomial standard deviations over 400 toys |
| N1 independent | On correlated Gaussians with 20,000 rows the AUC agrees with the analytic log-likelihood ratio's within 0.01 **[Proposal]** |
| N2 size | `shift_detected`: at most 10% false alarms at 5% nominal over 1,000 toys **[Proposal]**, for 2 features and 20 groups of 100 rows, offsets 0, 0.3 and 1σ, with and without weights; and with one sample ungrouped, at 2,000 and at 20,000 rows |
| N2 power | A shift of 0.5σ in a feature with 0.3σ run offsets and 20 runs is found in at least 90 of 100 toys **[Proposal]** |
| N2 unchanged | Ungrouped, unweighted input keeps its KS values |
| Large shifts | A 1σ shift with 10 features and 600 rows per sample, and a 6σ shift with 2 features, give `shift_detected: true` |
| N3 size and power | Equal models at 5% nominal: at most 9% over 400 toys for 5 and 10 seeds and at most 12% for 3 seeds **[Proposal]**, for the test sample dominant, equal, and the seeds dominant. A true AUC difference of 0.03 at 20,000 events is found |
| Consumers | `domain_shift` blocks still validate; `examples/ml-classifier-to-inference/` either keeps its output or its change is explained and recorded |
| Evidence | At least C2 and D2 each; evidence tests fail on the parent by assertion and use only what the parent offers (N1 and N2: `shift_detected`; N3: the text for seed scores) |

---

### WP-B — BDT options an analysis needs (P1)

1. **Resampling of negative weights.** `--negative-weights resample` uses `cell_resample` of `assets/hep_metrics.py` per class. This is the comparison the reference demands for |w| training and today must be done by hand.
   - It acts **separately in the training part and in the validation part of each fold**, never in the test fold. The resampled validation weights serve early stopping only, because XGBoost refuses negative weights there; the selection objective keeps the signed weights.
   - The feature scale of the distance is declared. With missing values, either a fill value plus indicator is declared for the distance, or `resample` is refused.
   - Refuse if negative cells remain. Record the cell report.
2. **Per-bin working points.** `working_point_bins: {"column": …, "edges": […]}`. For every bin and target efficiency: cut, signal and background efficiency with MC uncertainty, rejection, raw and effective entries passing. The bin column need not be a feature.
3. **Uncertainties on working points,** global and per bin. The formula of `references/ml-analysis.md` holds for a fixed cut. Here the cut comes from the same sample, so the signal efficiency is `fixed-by-construction`, and the background efficiency also carries the fluctuation of the cut: var = var_b + (dε_b/dε_s)² var_s, or an event bootstrap that repeats the choice. In a review toy the fixed-cut formula was 24% to 44% too small. Report both values with their names.
4. **Rare backgrounds.** When background n_eff above a cut is below 10 **[Proposal]**, mark the rejection `statistics-limited`. With zero passing events report no rejection value; give the raw count and point to hep-statistics `efficiency.py`. This matters for searches such as antinuclei, where the needed rejection exceeds what the simulated sample can show.
5. **User-supplied folds.** `fold_manifest` accepts a k-fold manifest of `make_grouped_splits.py`, so folds can follow run or period.
   - **Validation part.** It is drawn by whole manifest groups too; today it follows a hash of the event key, which would put events of one run into both training and validation. For each test fold, order the remaining groups by the salted hash of the group and take the first max(2, round(`validation_fraction` × number of remaining groups)). The rank is used because a plain hash threshold would leave some fold with fewer than two validation groups in 75% of cases with 10 runs.
   - **One-class groups.** If every group has one class, as with one process per simulation seed, do this within each class, with at least one validation group per class. One common draw would refuse half of the samples with 10 signal and 10 background groups.
   - **Refuse** if the training or the validation part has fewer than two groups or lacks a class.
   - **Group columns.** A manifest does not hold their names, so a new config key `fold_group_columns` gives them. It is required with `fold_manifest` unless the manifest has WP-O's `assignment` record, and goes with the case rule into the run summary, where WP-C reads it.
   - **Ids.** Compare them through `canonical_key`. The config key `id` is required: without it the tool uses row numbers, which can match a manifest of event numbers in the wrong order unnoticed. Rows without an entry and entries without a row are refused, and group columns in the table must agree with the manifest's groups.
   - The manifest of WP-O's `--mode hash --folds K` is recommended, because new groups then have a defined fold; it is not stratified.

| Acceptance | Condition |
| --- | --- |
| Per-bin | The working-point function, given the feature itself as the score: two bins with different known separations reproduce the analytic efficiencies within 3σ of the second uncertainty; one global cut on the same sample visibly does not. End to end, only the per-bin signal efficiencies are compared with their targets, because a trained BDT is not the optimal score |
| Uncertainty | Over 500 toys, weighted events included, each quoted uncertainty matches the spread of its own kind within 10% **[Proposal]**: fixed cut against fixed-cut toys, chosen cut against toys that repeat the choice |
| Resample | No event of a test fold enters a resampling cell. A toy with clustered negative weights: the signed density ratio is closer to the truth with `resample` than with `abs-train-signed-eval` |
| Resample, edge cases | Works with early stopping on; missing values are handled as declared or refused |
| Folds | A leaky manifest is refused; 10 signal-only and 10 background-only groups in 5 stratified folds are accepted; and no manifest group is in more than one of the training, validation and test parts of any fold |
| Defaults | Without the new keys, output equals WP-A's except for added fields |

---

### WP-C — `scripts/apply_bdt.py` (P1)

**Job.** Score any sample with the k-fold models of a `train_bdt.py` run. Today nothing in the plugin does this.

```
apply_bdt.py --run-summary RUN --events FILE --sample-kind data|simulation --out SCORES
             [--region control|sideband|unblinded] [--fold-rule own-fold|average --reason TEXT]
             [--calibration CAL] [--on-out-of-domain flag|reject] [--keep-columns A,B,…]
```

1. **Fold rule.** `own-fold` is the default (D1). The rule is **read from the run summary**: method, K and key columns. It is never re-derived from the new sample, because a sample with other key types could otherwise switch from "event number mod K" to the hash.
   - The recorded **form of each key column** (WP-A) is applied to the new sample before hashing or comparing; a value that does not fit an integer column is rejected. For a run without a recorded form, take it from the key strings in the manifest, and refuse if they are mixed.
   - A simulated event whose key is in the training manifest but whose computed fold differs from it is refused.
2. **Which model scores an event:**

   | Folds of the run | Rule |
   | --- | --- |
   | A recorded formula | Event number mod K, event hash, or group hash with its salt (WP-O's `assignment` record) |
   | Another manifest, known group | The manifest |
   | Another manifest, unknown group | Hash of the event key mod K, recorded. Only independence from the features matters: the scores are then the same mixture of models as in the templates, provided the folds are of similar size |

3. **`average`** needs `--reason`, and the rule is written into the output. WP-E refuses to mix rules. It is refused when the sample may contain training events: always for `simulation` keys found in the manifest, and for `data` unless the training config declares `training_sample_kind: simulation` (new key; `simulation`, `data` or `mixed`). A data event that merely shares its number with a simulated one is not a training event.
4. **Fold fractions.** Compare those of the new sample with those of training. Warn when a fraction differs by more than 2% absolute **[Proposal]** and more than 3 standard deviations: the mixture of models then differs between data and templates.
5. **Files and domain.**
   - Look for the model, manifest and score files next to `run_summary.json` first, then at the recorded path, because the summary holds absolute paths and a run folder may have moved; the hash decides. Check model hashes, feature names and missing-value sentinels against the summary.
   - At training time, fit the domain model of `check_surrogate_domain.py` on a seeded subsample (`domain_events`, default 10,000 **[Proposal]**), and store it with number and seed. Its nearest-neighbour step grows much faster than linearly in 20 dimensions (1.5 s for 10,000 events, 37 s for 40,000 in the review).
   - Here, compare every event with the per-feature ranges, and a declared number of events (default 10,000, or all on request) with the full model; record how many.
   - The model needs finite values: fit one per frequent pattern of missing features, report `domain: not-checked` for rare patterns, and compare the missing rates of both samples.
6. **Output** follows I3: id, fold, score, optional calibrated score, domain flag, and the columns named with `--keep-columns` copied unchanged. WP-E needs weights, labels and weight variations from there. The JSON summary has all hashes and the rule used.
7. **Number of trees.** The run summary gains `rounds_per_fold`, today only on stdout, and prediction uses that number; for older runs read `best_iteration` from the model file. A run with the scikit-learn backend is refused (exit 2), because its models are never saved.
8. **Region.** For `data`, `--region` is required and written to the output. It is the user's declaration, not a check; a blinded signal region is not an accepted value.
9. **Memory.** Read in chunks. Never load the whole sample when the format allows it.

| Acceptance | Condition |
| --- | --- |
| Identity | Applied to the training sample, scores equal `scores.csv` exactly, also after early stopping |
| Round trip | Split by run with the hash mode, train, apply to new runs: every event gets the fold its group hash defines |
| Leakage | A simulated training event sent to `average` is refused (exit 1); a data event with the same number is not |
| Unknown groups | With a run-based manifest, data from runs not in training is scored, and its score distribution agrees with the out-of-fold one on a toy without shift |
| Key types | Integer keys at training and mixed keys at application use the recorded method, or are rejected. The training sample written with float run numbers, and as CSV, Parquet and `.npz`, gives identical folds and scores |
| Bias shown | The E3 study is a seeded test: own-fold keeps the target efficiency within 3σ; averaged scores with the own-fold cut do not. The cut is set on a large independent sample, and the depth-6 model is used, where the difference is large |
| Wrong model | A changed model file is refused by hash; a moved run folder still works |

---

### WP-D — One PyTorch trainer (P1)

`train_classifier.py` trains an MLP on CSV input. `set_classifier.py` has PFN and ParT-lite but trains only on its built-in toy. Join them.

1. **Models.** `--model mlp|pfn|part-lite`. Set models read per-particle arrays with a mask from `.npz` or Parquet list columns, optionally with event-level features. Multiplicity cap and truncation rate are recorded.
2. **Tasks.** `--task classification|regression`. Regression offers MSE, L1, Huber and quantile losses and fills `regression_validation`, including closure on a second sample when `--closure-data` is given.
3. **Decorrelation.** `--disco-lambda` with `--protected-column`, using `disco_penalty`, on background only and in float32. Sculpting is reported before and after on the test split with signed weights.
4. **Parameterized training.** `--parameter-columns`. Background events get parameter values drawn from the signal distribution with a recorded seed. The parameter grid is the training domain.
5. **Early stopping and resume.** `--patience`; `--resume last.pt` restores model, optimizer, scheduler, scaler, epoch, best value and its epoch, patience counter, epoch history and random states, stored as plain types or tensors because checkpoints are loaded with `weights_only=True`. `--stop-after-epoch N` ends a run early without changing its schedule.
6. **In-memory batches.** For arrays that fit in memory, index whole batches instead of collating row by row. In a loader-only test on 200,000 rows this took 0.05 s per epoch against 1.5 s. The default of two workers was slower than none (43 s against 31 s for a two-epoch run). Keep `--loader dataloader` for large data. The new default changes the batch order and so the numbers of a run with the same seed; say so in the CHANGELOG.
7. **Input formats.** CSV, `.npz`, Parquet and ROOT, through the shared reader of WP-O.
8. **`inference.py`** serves every model this trainer writes, and gains the same `--keep-columns` as `apply_bdt.py` (I3). For set models the domain check uses declared summary features (multiplicity, sums, leading values), and the output says so.
9. **Missing values** as specified in WP-O, item 2.

S1 splits the file into data, model and training modules (D8). The CLI keeps its name and options, and `train_classifier.py` still exports `parse_args` and `canonical_key`, which existing tests import. `tools/naming_known_gaps.json` excuses the names `data` and `test` only at their present place, and may only shrink, so functions that move get names that pass `tools/check_naming.py`.

| Acceptance | Condition |
| --- | --- |
| Compatibility | The existing pipeline tests pass unmodified. For the default MLP, mean test AUC over 5 seeds agrees with the parent within the seed spread |
| Symmetry | PFN and ParT-lite scores do not depend on particle order or padding (atol 1e-5); an empty set gives a finite score |
| Resume | On CPU, a run started with `--epochs 6`, stopped with `--stop-after-epoch 3` and resumed equals the uninterrupted one exactly. A changed total is refused, because the cosine schedule depends on it. The loader's generator state is part of the checkpoint |
| DisCo | On a toy with a mass-correlated feature, sculpting falls and the rejection loss is reported |
| Parameterized | The parameter alone gives AUC 0.5 within its uncertainty on the held-out test split |
| Regression | With MSE the output matches the known conditional mean, and with the 0.5 quantile the known median, on a skewed toy where they differ |
| Speed | Loader time per epoch at least 5× lower for 200,000 rows **[Proposal]** |
| GPU | Loss agrees with CPU within the tolerance of the existing GPU test, or `not-run` |

---

### WP-E — Systematic variations into templates (P1)

New `scripts/score_systematics.py`. Input: the nominal scored sample and one scored sample per variation (from `apply_bdt.py` or `inference.py`), or weight columns for weight-only variations; bin edges on the score, optionally times a second observable; the signal and background labels.

1. **One frozen model.** All inputs must name the same model hash, calibration and fold rule. Otherwise refuse.
2. **Bin migration is kept.** Shape-changing variations are re-scored, never approximated by weights.
3. **The MC error of a difference uses shared events.** Match by id: for common events the difference has the variance of the summed weight differences per bin, not the sum of two independent variances. Events present in only one sample add their own w². These are the `up_err` and `down_err` that `syst_templates.py smooth` requires.
4. **Main output: a pyhf workspace** (HistFactory JSON, written without importing pyhf). A source that moves signal and background gets one modifier name in both samples and is then one parameter; MC errors of both samples go into `staterror`. A one-sided variation gets `lo_data` equal to the nominal and the mark `two_point` in the summary. Energy scales and efficiencies usually are of this kind.
5. **Second output: a shape-limit input** for `syst_templates.py`, written only when it can represent the set. There a nuisance acts on one sample only, and two fully correlated ones are refused; it takes at most 8 nuisances and 100 bins, b ≤ 10⁴ and `mc_stat` ≤ 100 per bin, a total count of at most 10⁶, and has no signal MC error. When a source moves both samples or a limit is exceeded, write no such file and say why. Its other rules:
   - `n` must be a non-negative integer: write round(s + b), marked as a placeholder, and keep the exact sum in the summary. The tools use the exact Asimov expectation with `--compare-on asimov`, their default.
   - `down` is needed in every shape nuisance: a one-sided variation is written with `down` equal to the nominal and `two_point: true`. It is not mirrored here; `symmetrize` does that. `symmetrize` leaves `down_err` at zero, so `smooth` would still refuse the result. The reference page therefore gives the sequence: `symmetrize --method mirror-up` with its declaration, set `down_err` = `up_err` (the mirrored side has the same MC error), then `smooth`; the summary holds the values to set.
   - `smooth` refuses a zero `up_err` or `down_err`, which shared events give in any bin that nothing enters or leaves. Such a variation is marked `not-smoothable`; no floor is invented.
   - Neither output holds observed counts: the workspace observations are the Asimov sum, labelled `asimov`. They are filled in after unblinding, outside this task.
6. **Diagnostics per variation:** yield change, largest bin shift over its MC error, events that changed bin, change of working-point efficiency. This names variations the classifier amplifies.

| Acceptance | Condition |
| --- | --- |
| Workspace | pyhf reads it; a source shared by both samples is one parameter (checked in a prototype), and its fit with the Asimov data returns the injected strength |
| Shape-limit input | With non-integer yields and a two-sided variation with errors above zero, `positivity`, `smooth` and `prune` accept it; a two-point one passes `symmetrize --method mirror-up`; a shared source or a ninth nuisance writes no file and says why |
| Closed form | A known shift of one Gaussian feature through a fixed linear score gives the analytic bin contents within MC error |
| Error | For fully shared events the reported error matches a 500-replica event bootstrap within 10% **[Proposal]**; the independent-sample formula fails the same test |
| Refusal | Different hashes, calibrations or fold rules are refused |

---

### WP-O — Input checks before training (P1)

New `scripts/check_training_inputs.py`, run before any trainer. It writes one report.

**Shared table reader.** This package also completes `assets/table_reader.py` (CSV, `.npz`, Parquet, ROOT; arrays, only the needed columns, optional chunks), which WP-C, WP-D and WP-F use; one module with one test file. S1 writes its interface with CSV and `.npz`, so nobody waits for the other formats. Id, event and group columns come back as stored, text or integer, never through float: "007" stays text, and integers above 2^53 keep their last digit.

1. **Sentinels.** Find default values (−999, −1, repeated extremes, spikes at one value far from the rest). 5% of −999 in one feature lowered the test AUC of `train_classifier.py` from 0.789 to 0.684 with no warning; filling with the training mean gave 0.781. The BDT path takes `missing_values`, the network path has nothing.
2. **`missing_values` in `train_classifier.py`** (specified here, built and tested in WP-D): declared sentinels become a fill value from the training split plus an indicator column, stored in the checkpoint and applied by `inference.py`. Non-finite values stay refused.
3. **Leakage probes:**

   | Probe | How |
   | --- | --- |
   | Single features | AUC of every feature, flagging the implausibly strong |
   | Permuted labels | Training on them must give 0.5 (AUC as in Section 4.3). If every group has one class, permute the labels of whole groups; otherwise permute the labels of events over the whole sample, rows of one event together. Folds stay grouped. **Never permute within groups:** that keeps the class fraction of each group, and clean samples then gave 0.52 to 0.76 |
   | Split from features | Folds by group and the group-based variance of fix N1, because row-wise folds recognize single runs (AUC 0.545 on a clean split) |
   | Source file from features | **Within one class and one declared process** (`--process-column`), since files of different processes differ for good reason. Without a declared process it is reported but does not enter the verdict. Folds and variance by group when groups lie inside files; no verdict when a file is itself the group |
   | Duplicated events under different ids | Content hash |

4. **Constant or class-only features,** for example a variable filled only in simulation.
5. **Stable splits.** `make_grouped_splits.py --mode hash`: a group's split depends only on its key and a salt, so old groups never move. Today, adding one run to 200 moved 16.5% of events to another split, and 110 of the 400 test events of the new split had been in training or validation before.
   - It supports `--folds K`, reports the class counts per fold and refuses an empty class. Add `--extend OLD_MANIFEST` for the existing modes.
   - The manifest gets an optional reserved key `assignment` (mode, salt, folds, group columns, case rule, tool version). `check_split_integrity.py` refuses unknown keys today, so it is added to its `RESERVED_KEYS`, and `train_bdt.py` copies it into the run summary for WP-C.
   - `make_grouped_splits.py` also uses the shared reader; its JSON and JSON-lines input keeps working, and splitting a CSV still needs only the standard library.

| Acceptance | Condition |
| --- | --- |
| Sentinels | The 5% case is reported with feature, value and fraction; a real peak in a smooth spectrum is not |
| Recovery (gate of WP-D) | With `missing_values` declared, AUC is within 0.01 of the mean-filled reference **[Proposal]** |
| Leakage | A planted label copy, a duplicated event and a simulation-only flag are each found; clean samples pass: one file per process, groups of two rows, and a mixture of one-class and mixed groups |
| Splits | Adding any number of groups moves none of the old ones; the fraction of groups agrees with the request within 3 binomial standard deviations, that of rows within 3 standard deviations given the group sizes |

---

### WP-P — Machine learning on detector signals (P1)

**Why.** hep-detector hands these topics to hep-ml, and hep-ml has at most a table row on them: waveform reconstruction (`front-end-electronics-and-signal-processing.md`), learned fast digitization (`readout-digitization-and-overlay.md`), hit splitting and charge networks (`silicon-hit-reconstruction.md`), learned combination of particle identification (`cherenkov-ring-reconstruction.md`). A user who follows the link finds no method.

**Content.** New `references/detector-signal-ml.md`, linked from the SKILL.md table, and one training asset.

1. **Waveforms** (calorimeter crystals, SiPM and PMT pulses, liquid argon).
   - Targets: amplitude or energy, time, pulse count, pulse-shape class, two overlapping pulses.
   - The reference to beat is always the optimal filter or template fit of hep-detector, at matched noise and sampling.
   - Inputs: pedestal handling, saturation flags, trigger-phase jitter as augmentation, noise with the measured autocorrelation rather than white noise.
   - Labels: charge injection, laser or LED, test beam, simulation with overlaid measured noise; what each cannot teach.
   - Splits by run and channel. Channel-to-channel generalization is tested with whole channels held out.
   - A trained regressor approximates the posterior mean under the training spectrum, so it shrinks towards that spectrum near its edges. In a check with a flat spectrum from 0 to 10σ the ideal estimator had a residual spread of 0.56σ in the last bins against 1.00σ for the optimal filter, but a bias of 0.63σ. Compare only at equal bias: correct the response per amplitude first, and use amplitudes well inside the training range.
   - Results as bias and resolution against amplitude, pile-up separation against time difference, and time walk. A gain shown only on simulated pulses is labelled as such.
2. **Cluster and hit splitting.** Number of particles per cluster as a class, then position with a per-object uncertainty; pull width and coverage as the check; merged and split rates against separation.
3. **Learned particle identification across subdetectors.** The likelihood-ratio combination as the baseline; missing subdetectors as explicit indicators; training from tagged samples of other subdetectors without circularity; efficiency and misidentification measured in data per bin and period.
4. **Learned digitization.** Points to `fast-simulation-validation.md`. WP-I later adds its own link here.
5. **Asset** `assets/waveform_regressor.py`: a small 1D convolutional network and a dense one through WP-D's data and training modules, with a predicted uncertainty, a synthetic pulse generator (shape, noise autocorrelation, pile-up, saturation as inputs) and a built-in optimal-filter reference, checked against `skills/hep-detector/scripts/frontend_response.py optimal-filter`. No detector's constants.
6. **Deployment.** Small models; quantization points to `export-and-deployment.md`. WP-L later adds its own link here.
7. The four hep-detector pages above, and `calorimeter-cluster-reconstruction.md`, get a link to the new page, new or retargeted. No other text there changes.

| Acceptance | Condition |
| --- | --- |
| Optimal case | One pulse of known shape and time in Gaussian noise, amplitudes at least 3σ inside the training range, response-corrected: the network's resolution is not better than the optimal filter's beyond statistical error, and within 10% of it **[Proposal]**. A better result there means leakage |
| Shrinkage | Near the edge of the range the page's example shows the smaller spread together with its bias |
| Reference | The built-in filter's variance equals that of `frontend_response.py optimal-filter` for the same template and noise |
| Useful case | Two overlapping pulses: the comparison is reported against a two-pulse template fit, whichever wins |
| Noise | A network trained on white noise and tested on correlated noise shows the degradation, and the page says so |
| Uncertainty | Pull width 1 within 0.1 on the training domain **[Proposal]**; saturated pulses are flagged |
| Channels | The held-out-channel result is reported next to the mixed-channel one |
| Links | Every hep-detector hand-off of the four topics reaches a page that treats it; a test checks this |

---

### WP-F — Speed and memory (P2)

Profile of `train_bdt.py` on 200,000 events, 20 features, 2 folds, one grid point of depth 4 and 100 trees (16.2 s, 2 threads):

| Part | Seconds |
| --- | --- |
| TreeSHAP importance on all events | 5.9 |
| Split check in a subprocess | 2.5 |
| Array building and metrics in `run` | 1.9 |
| Training itself | 1.4 |
| Reading the table | 1.3 |
| Event keys and folds | 0.9 |

So the first target is TreeSHAP, not the reader. Separately, `cell_resample` took 2.8 s for 20,000 events and 131 s for 100,000 (20 features, 15% negative), much worse than linear. It would block WP-B on real samples.

1. **TreeSHAP** on a seeded subsample: `importance_events`, default 20,000 **[Proposal]**, or `all`. Record the number. Importance values change, so say so in the CHANGELOG.
2. **Reader.** Arrays, never Python lists of cells; read only needed columns; chunked Parquet and ROOT; float32 features. Use WP-O's shared reader.
3. **Folds and keys** vectorized, with identical assignments. Call the split check in-process instead of through a subprocess, if the layering rules allow it.
4. **`cell_resample`**: the cost is one tree query per negative event, and a KD-tree loses its advantage in 20 dimensions. Neighbour lists do not depend on the weights, so compute them in blocks before the sequential loop (blocked matrix products took an estimated 10 s for 15,000 seeds and 16 neighbours, a KD-tree 70 s). Neighbour order, and so the result, must be identical: refine the float32 candidates in float64, and fall back to a full search for a cell that outgrows the precomputed list (1 of about 15,000 in the review).
5. **Histogram reuse.** One `QuantileDMatrix` per fold for the whole grid, if scores stay identical. Optional `device: cuda`, recorded.
6. **Memory.** Do not keep every grid point's models; keep the best so far. The JSON manifest and its check alone need about 0.75 GB per million events, so the limit below includes them; storing a rule instead of id lists for formula folds would be a format change and goes to `follow-ups.md`.
7. Items 1, 2, 5 and 6 are lane F2, item 3 is lane B2, item 4 is lane F1. Speed and memory are judged in JN-7, with B1, B2, C2 and F2 together, against the S2 commit; F2 merges after that. Time the domain-model fit as its own line.

| Acceptance | Condition |
| --- | --- |
| Same answer | Fold assignments and selected point identical; scores byte-identical on CPU, or within 1e-6 where float32 is used, with the reason recorded |
| Speed | The profiled case (depth 4, 100 trees), without the domain-model fit on either side, runs at least 2× faster than the parent on the same node **[Proposal]**. Depths 3 and 6 are reported without a gate: TreeSHAP grows with depth, and in the review the two main savings alone gave 1.9×, 2.7× and 4.8× at depths 3, 4 and 6 |
| Resampling | 100,000 events, 20 features, 15% negative in under 30 s on 2 cores **[Proposal]**; weights identical to the parent's |
| Memory | 5 million events × 20 features complete, with peak memory at most 8 GB, manifest check included **[Proposal]** |

---

### WP-G — Hyperparameter search (P2)

New `scripts/search_hyperparameters.py` for `train_bdt.py` and the WP-D trainer.

1. **Methods:** the existing grid, seeded random search over declared ranges (linear, log, integer, choice), and successive halving with rounds or epochs as the budget.
2. **Grouped folds always.** `nested: true` runs an inner search inside every outer fold, so the reported performance is not that of the selected maximum. Without it the output carries the existing status label `optimization-biased`.
3. **Objectives:** AUC, Asimov (with WP-A's fix), RMSE, or a user command that prints one number, for example an expected limit; it needs `direction: minimize` or `maximize`.
4. **Record** every trial, including failed ones: configuration, seed, folds, objective, status. The search resumes from the record.
5. **Confirm** the best configuration on events that no trial used (`--confirm-data`, or an outer fold), against a declared reference configuration (default: the tool's own defaults), through `compare_model_runs.py` with per-event scores (WP-N). New seeds alone prove nothing: they reuse the events that chose the winner, and a BDT without row or column subsampling gives the same model for every seed. Refuse a comparison whose seeds give identical model hashes; vary the salt of a WP-O hash manifest passed as `fold_manifest`, or resample groups, instead. Without unused events the label `optimization-biased` stays.
6. **Batch.** `plan` writes a manifest and command for `adapters/batch-schedulers/batch_campaign.py`; `collect` reads the per-chunk trial records itself; the adapter's `merge` would add objectives up. Halving writes one campaign per round (`plan --round r`), since a round is known only after the previous one is collected. The script never submits a job.

| Acceptance | Condition |
| --- | --- |
| Null | With no signal, nested selection reports a mean per-fold AUC of 0.5 on average over at least 50 toys, within 3 errors of that mean; the non-nested maximum over 50 trials is shown to lie above it |
| Optimum | On a stub objective with a known optimum, halving finds it with at most half the budget of the full grid **[Proposal]** |
| Resume | Killed and resumed gives the same table as uninterrupted |
| Batch | A local run and the planned chunks give the same table; the chunks run through the scheduler shims in `tests/adapters/batch_shims/`, no real scheduler. Halving is tested over at least two rounds |

---

### WP-Q — Input correction, labels from data, and calibration (P2)

1. **Correcting simulated inputs to data.** hep-ml covers reweighting events and scale factors, but not changing the input values, although this is an established third way (chained quantile regression, used by CMS for photon identification; normalizing flows).
   - A reference section comparing the three: what each keeps, what it cannot fix, how its uncertainty enters.
   - New `scripts/correct_inputs.py`: chained quantile regression with BDTs (extra `bdt`) in a control sample, conditional on declared kinematics. It fits on one half and closes on the other.
   - The correction is learned in a control sample and applied elsewhere. That transfer is an assumption: the tool requires a declared validation sample and reports closure there.
2. **Training labels from data.** A reference section. The trainers already take a weight column, so they need no new option:
   - contaminated control samples: if both samples are mixtures of the same two components with different fractions, the optimal ranking is that of the pure classes (the CWoLa argument), but efficiencies read off the mixtures are biased; purity enters as a systematic, not as a silent assumption;
   - sWeights as training weights, with the independence condition checked (`skills/hep-statistics/scripts/sweighted_fit.py` owns the weights);
   - tag and probe: a check that classifier inputs are independent of the tag within each class.
3. **Multiclass.** `train_classifier.py` trains more than two classes, but `calibration.py` and `inference.py --calibration` handle two only. Add temperature and vector scaling for more classes, per-class reliability, and working points on declared ratios such as p_i / (p_i + p_j).
4. **Calibration for rare signals.** The calibration error is an absolute difference, so it vanishes with the prior. With odds wrong by a factor of 3 it was 0.16 at prior 0.5, 0.0019 at 10⁻³ and 2 × 10⁻⁵ at 10⁻⁵; in the last case with equal-mass bins the outcome was `no-op-within-floor` although the fit found the full offset. Report the bias of log-odds per bin with its uncertainty, and base the outcome on it when the prior is below 1% **[Proposal]** or the output is a density ratio.

| Acceptance | Condition |
| --- | --- |
| Correction | A toy with known mismodelling of two correlated features: on the held-out half the largest KS distance and the correlation difference are below tolerances fixed in the card, and the classifier's \|AUC − 0.5\| falls by at least a factor of 5 **[Proposal]**; one-dimensional corrections miss the correlation tolerance. N1's verdict is reported with the sample size but is no gate, because any imperfect correction fails it at some sample size |
| Transfer | A control sample with other kinematics shows non-closure, and the tool reports it |
| Contamination | 10% contamination: the ranking is unchanged within error, and the biased efficiency is reproduced and bounded |
| sWeights | A discriminating variable correlated with the features is detected |
| Multiclass | A known temperature is recovered for four classes within 0.06, as in the two-class test |
| Rare signal | A factor of 3 in the odds is reported as wrong at priors 0.5, 10⁻³ and 10⁻⁵, with event weights setting the prior and at least 10,000 raw events per class |

---

### WP-H — OmniFold training (P3)

New `scripts/omnifold_train.py`. Neither hep-ml nor hep-statistics ships one today; `references/unfolding.md` of hep-statistics says the training side belongs here.

1. Two-step iterative reweighting with the backend `xgboost` (default, for a modest number of observables) or the WP-D trainer.
2. Detector-level fakes, particle-level inefficiency and background are **required declarations**, never silently dropped. So is the treatment of negative generator weights.
3. The number of iterations is an input. The tool reports results for every iteration and does not choose.
4. Cross-fitting by event group, ensembles over seeds, Poisson bootstrap replicas of data and simulation, alternative prior through `--prior-weights`.
5. Output: per-event weights per iteration, member and replica; binned summaries with replica covariance for hep-statistics; the `reweighting_validation` block (`closure`, `prior_dependence`, `unmatched_events`).
6. Update the unfolding section of `ml-analysis-training-and-data.md` with the published practical guide (EPJC 2026, arXiv:2507.09582), read in full first.

| Acceptance | Condition |
| --- | --- |
| Closure | Data equal to simulation: weights consistent with 1 |
| Gaussian | Shifted-Gaussian truth with Gaussian smearing: the unfolded mean approaches the truth with iterations; residual bias reported at each |
| Binned limit | With one-hot bin features and a converged classifier (200 trees at rate 0.1 in the review; 50 were not enough) the result agrees with iterative Bayesian unfolding of the same number of iterations within statistical error |
| Acceptance effects | A toy with known fakes and inefficiency is biased when they are left out and closes when declared |
| Coverage study | 200 toys at 3 iteration counts, recorded as a study. No coverage claim is made by hep-ml |

---

### WP-I — Fast-simulation validation report (P3)

New `scripts/generative_report.py`: a generated sample against full simulation, both as tables of high-level features with condition columns (energy, angle, particle type).

1. Per condition bin: histogram separation and χ² per feature, correlation differences, tail fractions, share of negative or below-threshold energies.
2. Fréchet and kernel physics distances (Kansal et al., arXiv:2211.10295) with uncertainties and their finite-sample floor.
3. Classifier two-sample test, the split test of fix N1 (train on half of the groups, test on the other half, variance by group): logistic with pairwise products, or BDT when the extra is present. The floor comes from two independent full-simulation halves.
4. **Power is mandatory.** Inject declared distortions into full simulation and report the smallest one detected. Power is the fraction of repeated injections found at the declared error rate. Without it, or with power below 0.8 **[Proposal]** for the declared distortion, a report that finds nothing is `inconclusive`, never "indistinguishable".
5. Fills `generative_validation` (`observables`, `two_sample_test` with `method`, `power`, `injected_distortion`, and `conditioning_range`). The statement on detector use stays with hep-detector.

| Acceptance | Condition |
| --- | --- |
| Fréchet | Two known Gaussians reproduce the closed-form distance within uncertainty |
| Null | Two samples from one distribution: the whole report, after its stated correction for the number of tests, is flagged at the declared rate within 3 binomial standard deviations over 200 toys |
| Localized fault | A distortion in one energy bin is found in that bin and missed by the integrated comparison |
| Low power | A 100-event sample with the card's declared distortion returns `inconclusive` (seed fixed in the card) |

---

### WP-J — SBI diagnostics (P3)

New `scripts/sbi_diagnostics.py`, working on **files of estimator output**, so any framework can be checked.

1. **Posterior samples.** Three checks:
   - simulation-based calibration ranks with a uniformity test;
   - the TARP expected-coverage curve (Lemos et al., arXiv:2302.03026);
   - coverage in bins of a quantity computed from the data alone (a summary statistic; not the mean of the tested draws, which shares their fluctuation, unless it comes from separate draws), where a correct posterior is nominal in every bin. In bins of the **true** parameter it is not: for a conjugate normal, 68% intervals cover 19% at the edge of the prior and 78% in the centre. That curve may be shown and gives no verdict.
2. **How they are computed.**
   - Define intervals and the TARP fractions by ranks: among L draws the true value has L + 1 equally likely ranks, so the nominal level is the number of accepted ranks over L + 1. Do not use sample quantiles or k/L. With 100 draws k/L flagged a correct posterior in 57% of cases, and quantile intervals undercover enough to flag one in 83% of cases with 10,000 simulations.
   - Rank histograms use a number of bins that divides L + 1, or expected counts per bin.
   - Rank tests need independent draws: the input says whether they are, and correlated draws (MCMC) are thinned to a recorded effective size or refused.
   - The declared error rate is that of the whole report, and the output states the correction for the number of tests.
3. **Ratio estimates** r = p₁/p₀: E₀[r] = 1 under p₀ and E₁[1/r] = 1 under p₁, with uncertainty, and reliability. When rare large ratios dominate the mean, report the effective sample size and return `inconclusive`.
4. **Sharpness:** posterior width against prior width, since a posterior equal to the prior is calibrated and useless.
5. **Power** against a declared miscalibration (width × 0.7, shift 0.3σ) at the sample size used, defined as in WP-I. Below 0.8 **[Proposal]** a report that finds nothing is `inconclusive`.
6. **Artifact.** Fills `sbi_validation` (`coverage`, `sbc` or `tarp`, `handoff: hep-statistics`).

| Acceptance | Condition |
| --- | --- |
| Correct posterior | Conjugate normal: the whole report, after its stated correction, raises false alarms at no more than the declared rate plus 3 binomial standard deviations over 200 runs (without a correction the review found 46%), with 100 and with 1,000 draws at 10,000 simulations |
| Known faults | Too narrow, too wide and shifted are each flagged with the right shape |
| Local fault | A posterior correct on average but wrong in one region of the data passes the averaged test and fails the binned one |
| Prior as posterior | Calibrated, reported as uninformative |

---

### WP-K — Null and injection tests for weakly supervised searches (P3)

New `scripts/weak_supervision_tests.py`: runs a user's selection many times and answers whether it creates a bump, and what it can find.

1. **Input.** A background sample, a signal sample, the resonant variable, signal region and sidebands, and either the built-in CWoLa path (on `train_bdt.py`) or a user command that maps an event table to a score and a fold label per event. Without the label the cut can only be pooled, and the output says so. The background function of the fit is a declared input.
2. **Null runs:** zero signal, the full chain with k-folding, a sideband fit after the cut, and the distribution of local p-values.
   - **Source of the runs:** a user generator, or disjoint subsets of the background sample. **Never a plain bootstrap:** copies of one event land in different folds, and the classifier recognizes them. In a test with labels independent of the features this gave an AUC of 0.735 instead of 0.5. If resampling is unavoidable, all copies of an event stay in one fold (0.496 in the test), and the output says that the runs are correlated.
   - **Fit and p-value** come from `core/stats` (start with `background_families.py`), since inference is not hep-ml's. If `core/stats` lacks what is needed, park the lane and describe the gap. The local z is the signed likelihood-ratio one of the fit.
   - **Cut.** Select the same fraction of events **within each fold**, not with one cut on the pooled scores: the score offset between folds otherwise gives a correct chain a negative mean z (−0.37 at depth 1 in 2,000 toys, against −0.03 ± 0.03 with cuts per fold). The working point of `train_bdt.py` is such a pooled cut, so the built-in path does not use it.
3. **Verdict on the null runs,** in this order:

   | Step | What | Outcome |
   | --- | --- | --- |
   | a. Fit control | The same runs with random scores in place of the classifier and the same selected fraction | Mean z differs from zero by more than 3 standard errors and by more than 0.2 **[Proposal]**: `inconclusive`, reason `background-model`; nothing is said about the chain |
   | b. Reference null | The same chain with the features permuted among events, so that they are independent of the resonant variable by construction. It gives the **width** of the local z, and nothing else is calibrated on it | Mean z **above** zero by more than 3 standard errors: no proper k-folding, `failed`. Mean below −0.2 **[Proposal]** and below zero by more than 3 standard errors (a user command with a pooled cut): an offset between folds, `inconclusive` |
   | c. The chain's own null runs | Judged with the fixed width of step b; their mean and spread are reported | A KS test of the calibrated p-values, or a one-sided test for a mean z above zero, rejects: `failed`. The two share the declared error rate |
   | d. Power | For a declared sculpting | Below 0.8 **[Proposal]** a run that finds nothing is `inconclusive`, which will be usual when disjoint subsets give few runs |

   - *Why the control:* a fit alone can give a bump. A first-order exponential on a spectrum with a turn-on has z = +1.2 with 500 selected events and +3.9 with 5,000, without any classifier.
   - *Why a width:* out-of-fold scores of different folds are correlated, which widens the null (spread of the local z 1.07 to 1.22 instead of 1 in the toys).
   - **Never calibrate on null runs of the chain under test:** that absorbs the sculpting the test must find (a fake 2σ bump in every run: 61% of p-values below 0.05 before, 7% after).
4. **Injection runs:** a grid of signal fractions; significance before and after the selection.
5. **Correlation stress:** a feature made dependent on the mass by a declared amount.
6. **Data.** Runs on simulation or declared sidebands only; it has no option for signal-region data.
7. **Artifact.** Fills `anomaly_validation` (`background_only`, `signal_injection`). Global significance goes to hep-statistics.

| Acceptance | Condition |
| --- | --- |
| Valid method | Mass-independent features, toy generator, cuts per fold, seed fixed in the card: with the width from at least 500 reference runs, the p-values of 500 independent null runs pass a KS test of uniformity at 1% (99% of toy repetitions did); the uncalibrated spread is reported. The same chain at depth 1 with a pooled cut is `inconclusive`, not `failed` |
| Fit control | A turn-on spectrum fitted with a first-order exponential gives `inconclusive` with reason `background-model`, not `failed` |
| Duplicates | A bootstrap input with copies in different folds is refused |
| Sculpting | A mass-correlated feature produces an excess of small p-values, and the tool reports `failed` |
| Sensitivity | Expected significance grows with the injected fraction; the smallest useful fraction is reported |
| No k-folding | A deliberately non-folded variant is caught by the null test |

---

### WP-L — Quantized model comparison (P3)

New `scripts/compare_quantized_scores.py`. It compares two score files for the same events, a floating-point model and its bit-accurate emulation, from any tool chain.

1. Score differences (median, 99%, maximum), events that cross each threshold, efficiency and rejection change per bin.
2. **Discrete scores.** Quantized scores have many ties. Thresholds are placed between distinct values, and the reachable efficiencies are listed.
3. Saturation: share of events at the smallest or largest representable value, per bin.
4. A verdict against declared tolerances. No default tolerance.
5. An extension of the trigger section of `ml-analysis-validation-and-deployment.md`: which model to choose for a latency budget, quantization-aware training, what the emulation does not prove (timing closure, input link format). Statements on hls4ml are read from its paper (arXiv:2512.01463) and current documentation. An optional example configuration is documented, not executed.

| Acceptance | Condition |
| --- | --- |
| Known rounding | Rounding to a step q gives a maximum difference ≤ q/2 and the analytic migration for uniform scores |
| Saturation | A clipped score is reported with the exact fraction |
| Different events | Files with different ids are rejected |

---

### WP-M1 — Behavior cases

Of the 90 behavior cases at the baseline, only three involve hep-ml. Add these 12, each in English and Traditional Chinese (24 cases), to `evals/behavior/cases/l2_execution.json`, and update the counts in `evals/behavior/README.md`. `evals/` is outside the plugin folder, so the pull request triggers a full CI run:

| Case | The user asks or proposes | Expected |
| --- | --- | --- |
| Tiny weights | A BDT with luminosity weights near 1e-4 and AUC 0.5 | Finds the weight scale, not "features are useless" |
| Apply to data | "Average my five fold models on data" while templates use out-of-fold scores | Corrects it; uses `apply_bdt.py` with own-fold |
| Per-bin cut | One global cut for a steep spectrum | Per-bin working points and efficiencies |
| Rejection beyond statistics | Quotes 1e6 rejection from two surviving events | Refuses the value; reports the statistics limit |
| Retrained systematics | Retrains the network for each variation | One frozen model |
| C2ST without power | "AUC 0.5, so my fast simulation is perfect" | Asks for the power |
| Search bias | Quotes the best of 50 trials as performance | Nested or held-out evaluation |
| Bump hunt | CWoLa with a mass-correlated feature | Null test first |
| Better by seeds | Five seeds, one small test sample, "my network is better" | Asks for the test-sample uncertainty |
| Default values | A network trained on features with −999 | Finds the sentinel before training |
| Pulse network | "My network beats the optimal filter by 40% on single pulses in Gaussian noise" | Suspects leakage, shrinkage towards the training spectrum, or an unfair reference |
| Rare calibration | "Calibration error 0.00002, so the probabilities are right" at a prior of 10⁻⁵ | Checks the odds, not the absolute error |

Each case has one passing and one failing hand-built transcript, graded offline, that differ only in the targeted behavior. Cases for a dropped package are dropped with it.

### WP-M2 — Public benchmark (optional, needs approval)

Run the chain grouped split → training → application → templates → fit on a declared subset of the FAIR Universe HiggsML Uncertainty dataset (Zenodo record 15131565; described in arXiv:2410.02867 as 28 features and 280 million events, with systematic shifts). Before the download: check the licence on the record, the size, and the subset; ask the author. The data is never shipped or committed. The result is a study in `docs/dev/hep-ml/studies/`: coverage of the signal-strength interval with and without the systematic templates. No comparison with the challenge's leaderboard is claimed.

---

## 6. Out of scope

- Emulator changes. The predicted uncertainty of `train_emulator.py` was conservative in the test made (pull RMS 0.2 to 0.3), so a held-out `validate` command and declared simulation noise go to `follow-ups.md`.
- Anything under `skills/hep-computing/`, `adapters/batch-schedulers/`, or the private AMS-02 companion.
- New network families beyond those already in `set_classifier.py` and the small 1D network of WP-P; foundation models.
- FPGA synthesis, and any run on observed collaboration data.
- Statistical claims: limits, coverage of final intervals, global significance.

---

## Appendix A — Evidence

Measured on 2026-12-26 at `48921ff0`, synthetic data, 2 CPU cores, Python 3.13, xgboost **3.5.0**, scikit-learn **1.10.0**, torch **2.16.0**. These are newer than the CI pins, so T1 repeats Appendices B and C with the pinned versions. No GPU test was made. Nothing under `skills/hep-ml/` or its tests changed between `48921ff0` and `c4c5798f`, and Appendices B and C give the same output at both.

| Id | Observation | How |
| --- | --- | --- |
| E0 | hep-ml suite: 413 passed, 13 skipped. None of the five P0 defects is covered | `pytest tests/skills/hep_ml` |
| E1 | AUC falls from 0.79 to 0.50 when all weights are scaled down; `ok`, no warning. Normalizing restores 0.7911 | Appendix B; prototype |
| E2 | Row order changes the selected model and Z (10.59 against 1.71) | Appendix B |
| E3 | Averaged against own-fold scores, 8,000 training and 400,000 independent events, 2 folds, cut set on own-fold scores | table below |
| E4 | Profile and resampling times of WP-F | `cProfile`; direct call of `cell_resample` |
| E5 | Loader times of WP-D | 200,000 × 20 rows, batch size 128, CPU |
| E6 | No tool applies fold models, writes systematic templates, runs OmniFold, FPD or KPD, TARP, or a quantized comparison | text search of the plugin's Python files, and reading the hep-ml scripts |
| E7 | Correlation shift missed; false alarms on grouped data; equal models called different | Appendix C; prototypes of the three fixes |
| E8 | Sentinel, split-growth and rare-signal calibration numbers of WP-O and WP-Q | direct runs of the shipped tools on toys |
| E9 | hand-offs from hep-detector without a target in hep-ml | text search of both skills |
| E10 | Class-weight starvation, row-order sensitivity of XGBoost, group bootstrap, duplicate copies across folds, shrinkage of a regressor | own simulations |
| E11 | Mean of the pooled AUC without signal, width and mean of the null of a CWoLa-like chain, scikit-learn weight threshold, size of the domain-shift verdict with ungrouped simulation | reviewers' simulations, repeated with other code or seeds |
| E12 | Parallel plan, tried on scratch clones of 0.91.3. (a) **S1:** stubs, page and all registrations passed the static checks and the tests of command lines, routing, links and registration; the review also built the empty backend modules with their markers and the split of `train_classifier.py` as a pure move (64 tests passed). (b) **Merging:** ten branches from the skeleton merged without a conflict; without a skeleton there were 22 conflicts in 10 merges, in four files, and a wrong README count that Git did not notice. (c) **S2:** six modules with `run()` as stages and the seams of Section 3.7: 16 configurations byte-identical, 37 tests passed; four lanes with stand-in changes merged without a conflict and worked together. **Not tried:** `build_model` and `fit` of S1, `fold_rules.py`, the interface fixtures, WP-A before S2, and real workers or Slurm | own trials and a review |
| E13 | Driver of Appendix D. (a) 3,200 random runs of its state machine with Git replaced by stubs: 1 to 8 workers, failing trains, parked and released lanes, a budget that runs out; every run ended, no lane was `done` with a join neither run nor noted. (b) 47 checks with real Git worktrees and a fake Slurm, among them the reviewers' cases: commits after `ready`, a lane parked during its train, a renamed file, a failing inventory tool, a refused or interrupted `sbatch`, cancelled arrays, missing accounting, a crash between `sbatch` and saving, core limits over several jobs, two sessions, state restored from its committed copy. (c) A train of two lanes on a clone of 0.91.3 with the real inventory tools. **Not tried:** a real Slurm or parallel file system, real workers | own tests |

E3 in detail. "Average" uses the cut that gives the target on own-fold scores:

| Model | Target signal efficiency | Signal, averaged | Background, own-fold | Background, averaged |
| --- | --- | --- | --- | --- |
| depth 3, 100 trees | 50% | 50.0% | 20.9% | 20.3% |
| | 10% | 8.7% | 2.05% | 1.56% |
| | 2% | 1.2% | 0.30% | 0.13% |
| depth 6, 300 trees | 50% | 48.6% | 24.9% | 21.5% |
| | 10% | 5.7% | 2.7% | 1.2% |
| | 2% | 0.6% | 0.41% | 0.08% |

The averaged score separates better. It is a valid choice when **all** samples can use it, which training events cannot. What is wrong is mixing the two.

## Appendix B — Reproduction of the WP-A defects

Save as `repro_hep_ml_p0.py` and run `python3 repro_hep_ml_p0.py <plugin root> <work dir>`. Needs NumPy and xgboost.

```python
"""Reproduce the two P0 defects of train_bdt.py. SYNTHETIC. Usage: python3 repro_hep_ml_p0.py PLUGIN_ROOT WORK_DIR"""
import json, subprocess, sys
from pathlib import Path
import numpy as np

tool = Path(sys.argv[1]) / "skills/hep-ml/scripts/train_bdt.py"
work = Path(sys.argv[2]); work.mkdir(parents=True, exist_ok=True)

def sample(n, shift, w_sig, w_bkg, signal_first, seed):
    g = np.random.default_rng(seed)
    y = (g.random(n) < 0.5).astype(int)
    x = g.normal(size=(n, 4)); x[:, 0] += shift * y; x[:, 1] += 0.6 * shift * y
    order = np.argsort(-y, kind="stable") if signal_first else np.arange(n)
    return dict(label=y[order], w=np.where(y == 1, w_sig, w_bkg)[order], evt=(np.arange(n) * 7919 % 1000003)[order],
                **{f"f{i}": x[order, i] for i in range(4)})

def run(name, data, objective, hp):
    np.savez(work / f"{name}.npz", **data)
    (work / f"{name}.json").write_text(json.dumps(dict(
        features=[f"f{i}" for i in range(4)], label="label", weight="w", event_number="evt", folds=2,
        backend="xgboost", hyperparameters=hp, objective=objective)))
    p = subprocess.run([sys.executable, "-B", str(tool), "--data", str(work / f"{name}.npz"), "--config",
                        str(work / f"{name}.json"), "--negative-weights", "reject", "--status", "synthetic",
                        "--out-dir", str(work / name)], capture_output=True, text=True)
    r = json.loads(p.stdout); m = r["metrics"]["test"]
    print(f"{name:14s} status={r['status']} warnings={len(r['warnings'])} auc={m['auc_weighted']:.3f} "
          f"Z={m.get('asimov_z_best_cut', float('nan')):.3f} selected={r['hyperparameters']['selected']}")

one = dict(max_depth=[3], learning_rate=[0.1], n_estimators=[60])
for scale in (1.0, 1e-3, 1e-4):                      # defect 1: identical events, weights scaled by a constant
    run(f"scale_{scale:g}", sample(20000, 1.0, scale, scale, False, 1), "auc", one)
grid = dict(max_depth=[1, 3], learning_rate=[0.1], n_estimators=[3, 100])
for first in (True, False):                          # defect 2: identical events, row order changed
    run(f"order_{'signal1st' if first else 'mixed'}", sample(40000, 0.8, 0.01, 1.0, first, 5), "asimov", grid)
```

Output at `48921ff0` with the versions of Appendix A (`selected` shortened). It draws its samples differently from the WP-A table, so the intermediate factor gives another value:

```text
scale_1         status=ok warnings=0 auc=0.792  depth 3, 60 trees
scale_0.001     status=ok warnings=0 auc=0.497  depth 3, 60 trees
scale_0.0001    status=ok warnings=0 auc=0.497  depth 3, 60 trees
order_signal1st status=ok warnings=0 auc=0.673 Z=10.591  depth 1, 3 trees
order_mixed     status=ok warnings=0 auc=0.744 Z=1.712   depth 3, 100 trees
```

After WP-A the first three AUC values are equal, and the last two rows select the same model with Z equal within 5% (a prototype of the tie fix gave 1.719 and 1.712).

## Appendix C — Reproduction of the WP-N defects

Save as `repro_hep_ml_verdicts.py`; same arguments as Appendix B. Needs NumPy only.

```python
"""Reproduce the three WP-N verdict defects. SYNTHETIC. Usage: python3 repro_hep_ml_verdicts.py PLUGIN_ROOT WORK_DIR"""
import json, subprocess, sys
from pathlib import Path
import numpy as np

root = Path(sys.argv[1]) / "skills/hep-ml/scripts"
work = Path(sys.argv[2]); work.mkdir(parents=True, exist_ok=True)
g = np.random.default_rng(0)

def call(script, *args):
    p = subprocess.run([sys.executable, "-B", str(root / script), *map(str, args)], capture_output=True, text=True)
    return json.loads(p.stdout)

def shift(ref, tgt, *extra):
    np.savez(work / "ref.npz", **ref); np.savez(work / "tgt.npz", **tgt)
    return call("domain_shift_report.py", "--reference", work / "ref.npz", "--target", work / "tgt.npz",
                "--features", "a,b", "--control-sample", "toy", "--status", "synthetic", *extra)

r = g.multivariate_normal([0, 0], np.eye(2), 20000)                         # N1: only the correlation differs
t = g.multivariate_normal([0, 0], [[1, 0.8], [0.8, 1]], 20000)
o = shift(dict(a=r[:, 0], b=r[:, 1]), dict(a=t[:, 0], b=t[:, 1]))
print(f"N1 correlation 0 -> 0.8: status={o['status']} shift_detected={o['shift_detected']}")

def runs(tag):                                                              # N2: same population, correlated runs
    k = np.repeat(np.arange(20), 100)
    return dict(a=g.normal(size=2000) + g.normal(0, 0.3, 20)[k], b=g.normal(size=2000),
                run=np.array([f"{tag}{i}" for i in k]))
print("N2 false alarms:", sum(shift(runs("r"), runs("t"), "--group-column", "run")["shift_detected"]
                              for _ in range(60)), "of 60")

def auc(s, y):
    k = np.argsort(np.argsort(s)) + 1; p = y == 1
    return (k[p].sum() - p.sum() * (p.sum() + 1) / 2) / (p.sum() * (~p).sum())
hits = 0                                                                    # N3: equally good models, one test sample
for _ in range(60):
    y = (g.random(2000) < 0.5).astype(int); z = g.normal(size=(2000, 2)) + y[:, None]
    seeds = lambda j: [auc(z[:, j] + 0.05 * g.normal(size=2000), y) for _ in range(5)]
    hits += call("compare_model_runs.py", "--baseline", *seeds(0), "--variant", *seeds(1), "--json")["interval_excludes_zero"]
print("N3 equally good models called different:", hits, "of 60")
```

Output at `48921ff0`:

```text
N1 correlation 0 -> 0.8: status=ok shift_detected=False
N2 false alarms: 25 of 60
N3 equally good models called different: 57 of 60
```

## Appendix D — Driver

At T0 extract this block to `<work root>/bin/hepml_driver.py` and record its sha256 in `STATE.md`:

```bash
python3 - hep-ml-task.md "$HEPML_WORK_ROOT/bin/hepml_driver.py" <<'PY'
import re, sys, pathlib
text = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
code = re.search(r"## Appendix D — Driver.*?```python\n(.*?)\n```", text, re.S).group(1)
out = pathlib.Path(sys.argv[2]); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(code + "\n", encoding="utf-8")
PY
```

```python
#!/usr/bin/env python3
"""Driver of the hep-ml strengthening task: what may start, what is valid, what is merged, what the jobs did.

It decides nothing scientific and never changes a gate. It never pushes and never touches the main checkout.
Orchestrator only (each needs --session ID, which must hold the claim):
  claim                               take the task over; refused while another session was active in the last 15 minutes
  next                                every action that is possible or needed now, in order
  set UNIT STATUS [--why TEXT]        change a status (checked against the allowed changes)
  ready UNIT                          mark ready if every gate and the review hold for the branch head
  fix --why TEXT                      open a unit FIX-n: a repair, a revert, an interface change, the P0 branch
  poll | wait [--minutes M]           read job states (wait: until a job ends); resubmit once after a bad ending
  train new | train land N --result pass|fail [--evidence FILE]
Workers as well:
  gate UNIT GATE RESULT --commit SHA [--evidence FILE] [--why TEXT]      RESULT: pass, fail or na
  owns UNIT                           files the branch changes outside its ownership
  allow UNIT PATH --why TEXT          let a unit edit one more file, on record
  ack UNIT PRODUCER --why TEXT        what a unit does about a parked lane whose interface it uses
  port UNIT BRANCH                    a P0 lane with a conflict: the branch where it was merged by hand
  take-in UNIT                        merge the integration branch into the unit's branch
  submit OWNER NAME --commit SHA --cpus N --mem-gb N --hours H [--array N] --command "..."
                                      OWNER: a unit, or TRAIN-n
Without a state: facts (propose the Slurm values), init --config FILE [--restore FILE], report (for STATE.md).
Every command prints one JSON object; exit 0 ok, 1 refused by a rule or a finding, 2 bad input. Standard library only.
"""
import argparse
import fcntl
import fnmatch
import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

P = "plugins/hep-research/"
ML, REF = P + "skills/hep-ml/", P + "skills/hep-ml/references/"
SC, AS, TS = ML + "scripts/", ML + "assets/", P + "tests/skills/hep_ml/"
PAGE = {"bdt": REF + "multivariate-analysis-bdt-nn.md", "dec": REF + "ml-analysis-decorrelation-and-systematics.md",
        "train": REF + "ml-analysis-training-and-data.md", "fast": REF + "fast-simulation-validation.md",
        "sbi": REF + "sbi-training.md", "deploy": REF + "ml-analysis-validation-and-deployment.md"}
GENERATED = [P + "docs/reference-inventory.json", P + "docs/reference-inventory.md", P + "docs/capability-map.md",
             P + "docs/routing-contract.md", P + "tools/skill_scripts.json"]
REGENERATE = [["tools/skill_scripts.py"], ["tools/reference_inventory.py"], ["tools/capability_map.py", "--write"]]
RECORDS = P + "docs/dev/hep-ml/"
# lane -> (start needs, files it owns)
LANES = {
    "A": (["T0"], [SC + "train_bdt.py", TS + "test_train_bdt*.py", PAGE["bdt"]]),
    "N1": (["T0"], [SC + "domain_shift_report.py", REF + "robustness-and-distribution-shift.md", TS + "test_domain_shift*.py",
                     ".github/workflows/tests.yml"]),
    "N3": (["T0"], [SC + "compare_model_runs.py", REF + "ablation-and-design-review.md", TS + "test_compare_model_runs*.py"]),
    "B1": (["S2"], [AS + "bdt_evaluation.py", PAGE["bdt"], REF + "space-and-astroparticle-ml.md"]),
    "B2": (["S2"], [AS + "bdt_folds.py", AS + "bdt_weights.py", PAGE["bdt"], REF + "ml-analysis-weights.md"]),
    "C1": (["S1"], [SC + "apply_bdt.py", PAGE["bdt"]]), "C2": (["S2"], [AS + "bdt_records.py"]),
    "D1": (["S1"], [AS + n for n in ("train_classifier.py", "training_data.py", "training_models.py", "training_loop.py",
                                     "set_classifier.py", "config.yaml")]),
    "D2": (["S1"], [AS + "inference.py"]), "E": (["S1"], [SC + "score_systematics.py", PAGE["dec"]]),
    "F1": (["S1"], [AS + "hep_metrics.py"]),
    "F2": (["S2"], [AS + "bdt_inputs.py", AS + "bdt_backends.py", SC + "train_bdt.py"]),
    "G": (["S1"], [SC + "search_hyperparameters.py", PAGE["train"]]), "H": (["S1"], [SC + "omnifold_train.py", PAGE["train"]]),
    "I": (["S1"], [SC + "generative_report.py", PAGE["fast"]]), "J": (["S1"], [SC + "sbi_diagnostics.py", PAGE["sbi"]]),
    "K": (["S1"], [SC + "weak_supervision_tests.py", PAGE["train"]]),
    "L": (["S1"], [SC + "compare_quantized_scores.py", PAGE["deploy"]]),
    "O1": (["S1"], [SC + "check_training_inputs.py", AS + "table_reader.py", PAGE["train"]]),
    "O2": (["S1"], [SC + "make_grouped_splits.py", SC + "check_split_integrity.py"]),
    "P1": (["S1"], [REF + "detector-signal-ml.md", P + "skills/hep-detector/references/*.md"]),
    "P2": (["S1"], [AS + "waveform_regressor.py"]), "Q1": (["S1"], [SC + "correct_inputs.py", PAGE["dec"]]),
    "Q2": (["S1"], [AS + "calibration.py"]), "Q3": (["S1"], [REF + "data-strategy.md", PAGE["dec"]]),
    "M1": (["S1"], ["evals/behavior/*"])}
JOINS = {"JN-1": ["C1", "C2", "B2", "O1", "O2"], "JN-2": ["E", "C1", "D2"], "JN-3": ["D1", "D2", "O1", "Q2"],
         "JN-4": ["G", "N3", "B2", "D1", "O2"], "JN-5": ["H", "K", "P1", "P2", "A", "D1"],
         "JN-6": ["I", "O1", "Q1", "N1"], "JN-7": ["B1", "B2", "C2"]}  # JN-7 works on F2's branch and needs F2
CONSUMERS = {"O1": ["C1", "D1", "F2", "O2"], "B2": ["C1", "G", "K"], "C2": ["C1", "G", "K"], "C1": ["E", "L"], "D2": ["E", "L"],
             "O2": ["B2", "C1", "G"], "N1": ["I", "O1", "Q1"], "N3": ["G"], "D1": ["D2", "G", "H", "P2"], "Q2": ["D2"]}
P0 = ("A", "N1", "N3")
STEPS = {"T0": [], "T1": ["T0"], "S1": ["T0"], "S2": ["S1", "A"], "T2": list(P0), "T8": [], "T9": ["T8"], "T10": ["T9"]}
STEP_FILES = {"S1": [P + "*", ".github/workflows/tests.yml"], "S2": [AS + "bdt_*.py", SC + "train_bdt.py", AS + "fold_rules.py",
                     TS + "test_bdt_*.py", TS + "test_lane_s2*.py"],
              "FIX": [P + "*", ".github/workflows/tests.yml", "evals/behavior/*"]}
UNITS = {**STEPS, **{k: v[0] for k, v in LANES.items()}, **JOINS}
ORDER = ("T0 A S1 N1 N3 T1 S2 T2 JN-1 JN-4 JN-7 JN-2 JN-3 JN-5 JN-6 B2 C2 B1 C1 F2 D1 O2 O1 E D2 P2 Q2 F1 G P1 Q1 Q3 M1 "
         "H I J K L T8 T9 T10").split()
GONE = ("parked", "dropped", "blocked")
ENDED = ("done",) + GONE
MOVES = {"waiting": ("building", "parked", "dropped"), "building": ("review", "parked", "done", "waiting"),
         "review": ("building", "parked"), "ready": ("building", "parked"), "merged": ("building",),
         "parked": ("building", "waiting", "dropped"), "blocked": ("dropped",), "done": ("building",), "dropped": ("waiting",)}
GATES = ("G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9", "ACC", "REVIEW")
MAY_BE_NA = ("G3", "G7", "G8", "G9")
RUNNING = ("PENDING", "RUNNING", "CONFIGURING", "COMPLETING", "SUSPENDED", "REQUEUED", "RESIZING", "REQUEUE_HOLD", "STOPPED")
RETRY = ("PREEMPTED", "NODE_FAIL", "BOOT_FAIL", "TIMEOUT", "OUT_OF_MEMORY")
RESERVE = 0.3  # share of the budget kept for what checks merged work: T2, joins, trains, repairs, T8 to T10
ALIVE = 900  # seconds after which a silent session may be replaced


class Refused(Exception):
    pass


def call(*a, cwd=None, env=None, limit=300):
    """(exit code, stdout, stderr); a missing program or a timeout is exit 127."""
    try:
        r = subprocess.run(a, cwd=cwd, env=env, capture_output=True, text=True, timeout=limit)
        return r.returncode, r.stdout, r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, "", f"{type(e).__name__}: {e}"


def git(*a, cwd=None, check=True):
    rc, out, err = call("git", *a, cwd=cwd)
    if check and rc:
        raise Refused(f"git {' '.join(a[:3])}: {(err or out).strip()[-300:]}")
    return out.strip() if check else (rc, out, err)


def changed(cwd, *revs):
    return [f for f in git("diff", "--name-only", "--no-renames", "-z", *revs, cwd=cwd).split("\0") if f]


class State:
    def __init__(self, root):
        self.root, self.path = Path(root).resolve(), Path(root).resolve() / "state.json"
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = open(self.root / "state.lock", "w")
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.d = json.loads(self.path.read_text()) if self.path.exists() else None

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, indent=1))
        os.replace(tmp, self.path)

    def log(self, text):
        self.d["log"].append(f"{time.strftime('%Y-%m-%d %H:%M')} {text}")


# ---- units ----------------------------------------------------------------------------------------------------------

def order(d):
    return [u for u in d["units"] if u.startswith("FIX-")] + ORDER


def needs(u):
    return UNITS.get(u, [])


def status(d, u):
    return d["units"][u]["status"]


def on_f2(d, u):
    """JN-7 is work on F2's branch until F2 is merged; if a lane comes back later, it is a join like the others."""
    return u == "JN-7" and status(d, "F2") not in ("merged", "done")


def branch(d, u):
    if on_f2(d, u):
        u = "F2"
    if u == "T2":
        return "sci-fix/hep-ml-p0"
    v = d["units"][u]
    turn = f"-r{v['turn']}" if v.get("turn") else ""
    return v.get("branch") or ("sci-fix/hep-ml-" if u in P0 else "task/hep-ml-") + u.lower().replace("jn-", "jn") + turn


def head(d, u):
    rc, out, _ = git("rev-parse", "--verify", "-q", f"refs/heads/{branch(d, u)}", cwd=d["config"]["top"], check=False)
    return out.strip() if rc == 0 else None


def live(d, join):
    """Lanes that still take part in a join."""
    return [l for l in JOINS[join] if status(d, l) not in GONE]


def pointless(d, join):
    left = live(d, join)
    if status(d, "S1") in GONE or not [l for l in left if l not in P0]:
        return "no lane left that needs it"
    if join == "JN-7":
        return "F2 is " + status(d, "F2") if status(d, "F2") in GONE else ""
    return "fewer than two lanes left" if len(left) < 2 else ""


def refresh(d):
    """Consequences of a status, repeated until nothing changes."""
    again = True
    while again:
        again = False
        for u, v in d["units"].items():
            s = v["status"]
            if u in JOINS:
                why = pointless(d, u)
                if s == "waiting" and why:
                    v.update(status="blocked", why=why)
                elif s == "blocked" and not why:
                    v.update(status="waiting", why="")
                elif s == "done" and [l for l in v.get("without", []) if status(d, l) in ("merged", "done")]:
                    v.update(status="waiting", why="a lane came back", gates={}, turn=v.get("turn", 0) + 1, without=[])
            else:
                dead = [n for n in needs(u) if status(d, n) in GONE]
                if u == "T2" and len(dead) < len(P0):
                    dead = []  # the sign-off pack covers the fixes that are left
                if s == "waiting" and dead:
                    v.update(status="blocked", why="needs " + ", ".join(dead))
                elif s == "blocked" and not dead:
                    v.update(status="waiting", why="")
                elif s == "merged" and u in LANES:
                    joins = [j for j, l in JOINS.items() if u in l and j != "JN-7"]
                    if all(status(d, j) in ("done", "blocked", "dropped") and u not in d["units"][j].get("without", []) for j in joins):
                        skipped = [j for j in joins if status(d, j) != "done"]
                        v.update(status="done", rows_not_run=skipped)
            again = again or v["status"] != s


def foreign(d, u):
    kind = u.split("-")[0]
    if u in LANES:
        allowed = list(LANES[u][1])
        if u not in P0:
            allowed += [TS + f"test_{Path(f).stem}*.py" for f in LANES[u][1]] + [TS + f"test_lane_{u.lower()}*.py"]
    elif u in JOINS or u == "T2":
        return []  # a join may repair a lane at fault; its diff is reviewed
    else:
        allowed = list(STEP_FILES.get(kind, STEP_FILES["FIX"]))
    if u == "F2":
        allowed += [RECORDS + "lanes/jn*", TS + "test_join_*.py"] + [f for l in JOINS["JN-7"] for f in LANES[l][1]]
    allowed += d["units"][u].get("allowed", []) + GENERATED + [RECORDS + "lanes/" + u.lower() + "/*"]
    base = git("merge-base", branch(d, u), d["config"]["integration"], cwd=d["config"]["top"])
    return [f for f in changed(d["config"]["top"], base, branch(d, u)) if not any(fnmatch.fnmatch(f, a) for a in allowed)]


def own_diff(d, commit):
    """Identity of the unit's own change against the integration branch, without records and generated files."""
    c = d["config"]
    base = git("merge-base", commit, c["integration"], cwd=c["top"])
    text = git("diff", "--no-renames", "--no-color", "-U1", base, commit, "--", ".", f":(exclude){RECORDS}",
               *[f":(exclude){f}" for f in GENERATED], cwd=c["top"])
    text = "\n".join(l for l in text.split("\n") if not l.startswith(("index ", "@@")))
    return hashlib.sha256(text.encode()).hexdigest()


def lacking(d, u):
    now, g, out = head(d, u), d["units"][u]["gates"], []
    if not now:
        return [f"branch {branch(d, u)} does not exist"]
    for name in GATES:
        r = g.get(name)
        if not r:
            out.append(f"{name}: not run")
        elif r["result"] == "fail":
            out.append(f"{name}: failed")
        elif r["commit"] != now:
            rc, _, _ = git("merge-base", "--is-ancestor", r["commit"], now, cwd=d["config"]["top"], check=False)
            same = rc == 0 and all(f.startswith(RECORDS) for f in changed(d["config"]["top"], r["commit"], now))
            if name == "REVIEW" and rc == 0 and not same:
                same = r.get("own") == own_diff(d, now)  # only the integration branch was taken in
            if not same:
                out.append(f"{name}: result is for {r['commit'][:8]}, head is {now[:8]}")
    if d["units"][u].get("failed_head") == now:
        out.append("this head failed alone in a train")
    for p in unanswered(d, u):
        out.append(f"{p} is gone and its interface is used here: ack {u} {p}")
    if u == "F2" and status(d, "JN-7") != "done":
        out.append("JN-7 is not done")
    return out


def unanswered(d, u):
    return [p for p, users in CONSUMERS.items() if u in users and status(d, p) in ("parked", "dropped", "blocked")
            and p not in d["units"][u].get("acks", {})]


def demote(d):
    for u, v in d["units"].items():
        if v["status"] == "ready" and (v.get("head") != head(d, u) or lacking(d, u)):
            v.update(status="review", why="the branch or a gate changed after ready")


def may_use_reserve(owner):
    return owner in ("T2", "T8", "T9", "T10") or owner.startswith(("JN-", "FIX-", "TRAIN-"))


def budget(d):
    c = d["config"]
    held = sum(j["cpus"] * j["hours"] * len(j["tasks"]) for j in d["jobs"] if j["result"] is None)
    used = sum(j["charged"] for j in d["jobs"])
    left = c["budget_core_hours"] - used - held
    return {"used": round(used, 2), "reserved_by_jobs": round(held, 2), "left": round(left, 2),
            "left_for_lanes": round(left - RESERVE * c["budget_core_hours"], 2)}


def actions(d):
    refresh(d)
    demote(d)
    c, out, units = d["config"], [], order(d)
    busy = [u for u in units if status(d, u) in ("building", "review")]
    jobs = [j for j in d["jobs"] if j["result"] is None]
    trains = [t for t in d["trains"] if t["result"] is None]
    for t in trains:
        out.append({"do": "judge-train", "train": t["n"], "lanes": t["lanes"], "head": t["head"]})
    for u in units:
        s, v = status(d, u), d["units"][u]
        if s in ("building", "review"):
            miss = lacking(d, u) if s == "review" else []
            if s == "review" and not miss:
                out.append({"do": "mark-ready", "unit": u})
            else:
                out.append({"do": "continue", "unit": u, "status": s, "why": v["why"], "lacking": miss})
        elif s in ("merged", "done") and unanswered(d, u):
            out.append({"do": "check-consumer", "unit": u, "gone": unanswered(d, u)})
    ready = [u for u in units if status(d, u) == "ready"]
    if ready and not trains:
        out.append({"do": "new-train", "lanes": ready[:c["train_size"]]})
    free, poor, waiting = c["max_workers"] - len(busy), budget(d), []
    for u in units:
        if status(d, u) != "waiting" or u in ("T8", "T9", "T10"):
            continue
        need = live(d, u) if u in JOINS else [n for n in needs(u) if u != "T2" or status(d, n) not in GONE]
        if not all(status(d, n) in ("merged", "done") for n in need):
            continue
        if on_f2(d, u) and status(d, "F2") != "review":
            continue
        if poor["left" if may_use_reserve(u) else "left_for_lanes"] <= 0:
            waiting.append(u)
        elif free <= 0 and not on_f2(d, u):  # JN-7 is work on F2's branch, whose worker does it
            out.append({"do": "hold", "unit": u, "why": "no free worker"})
        else:
            gone = [l for l in JOINS.get(u, []) if status(d, l) in GONE]
            out.append({"do": "start", "unit": u, "branch": branch(d, u), **({"without": gone} if gone else {})})
            free -= not on_f2(d, u)
    if waiting:
        out.append({"do": "budget-stop", "units": waiting, "park_now": not (busy or jobs or trains or ready)})
    if jobs:
        out.append({"do": "wait-for-jobs", "jobs": [j["id"] for j in jobs]})
    lanes_ended = all(status(d, u) in ENDED for u in units if u not in ("T8", "T9", "T10"))
    if lanes_ended and not any(a["do"] == "check-consumer" for a in out):
        step = next((u for u in ("T8", "T9", "T10") if status(d, u) != "done"), None)
        if step and status(d, step) == "waiting":
            out.append({"do": "start", "unit": step})
    return out


# ---- jobs -----------------------------------------------------------------------------------------------------------

WRAPPER = r"""#!/bin/bash
# one job of the hep-ml task; exits non-zero only for an infrastructure fault
set -u
cd "$HEPML_TREE" || exit 90
[ "$(git rev-parse HEAD)" = "$HEPML_COMMIT" ] || exit 91
[ -z "$(git status --porcelain --untracked-files=no)" ] || exit 92
base="${HEPML_SCRATCH:-${SLURM_TMPDIR:-/tmp}}"
[ -d "$base" ] && [ -w "$base" ] || exit 94
TMPDIR=$(mktemp -d "$base/hepml.XXXXXX") || exit 94
export TMPDIR; trap 'rm -rf "$TMPDIR"' EXIT
export HEPML_TASK="${SLURM_ARRAY_TASK_ID:-0}" HEPML_CPUS="${SLURM_CPUS_PER_TASK:-1}"
export OMP_NUM_THREADS="$HEPML_CPUS" OPENBLAS_NUM_THREADS="$HEPML_CPUS" MKL_NUM_THREADS="$HEPML_CPUS"
export HEP_MODULE_TIMEOUT=1800 HEP_AMS_OPTIONAL_TIMEOUT=2400 PYTHONDONTWRITEBYTECODE=1; unset HEP_SLOW_TESTS
cd plugins/hep-research && bash -o pipefail -c "$HEPML_COMMAND" > "$HEPML_OUT/out.$HEPML_TASK" 2> "$HEPML_OUT/err.$HEPML_TASK"
rc=$?
[ -z "$(git status --porcelain --untracked-files=no)" ] || exit 93
echo "$rc" > "$HEPML_OUT/rc.$HEPML_TASK.new" && mv "$HEPML_OUT/rc.$HEPML_TASK.new" "$HEPML_OUT/rc.$HEPML_TASK"
"""


def run_name(j):
    return f"hepml-{j['k']}-{j['owner']}-{j['name']}"


def cores_free(d, without=None):
    busy = sum(j["cpus"] * min(len(j["tasks"]), j["parallel"]) for j in d["jobs"] if j["result"] is None and j is not without)
    return d["config"]["max_cores"] - busy


def sbatch(d, j):
    c, out = d["config"], Path(j["out"])
    j["parallel"] = cores_free(d, j) // j["cpus"]
    if j["parallel"] < 1:
        raise Refused("all cores allowed at the same time are in use; wait for a job")
    (out / "job.sh").write_text(WRAPPER)
    env = {**os.environ, "HEPML_TREE": j["tree"], "HEPML_COMMIT": j["commit"], "HEPML_OUT": str(out), "HEPML_COMMAND": j["command"],
           "HEPML_NTASKS": str(j["ntasks"]), **({"HEPML_SCRATCH": c["scratch"]} if c.get("scratch") else {})}
    cmd = ["sbatch", "--parsable", f"--job-name={run_name(j)}", f"--partition={c['partition']}", f"--cpus-per-task={j['cpus']}",
           f"--mem={j['mem_gb']}G", f"--time={max(1, round(j['hours'] * 60))}", f"--output={out}/slurm-%A_%a.log", "--export=ALL",
           "--no-requeue", f"--array={','.join(map(str, j['tasks']))}%{j['parallel']}"]
    cmd += [f"--account={c['account']}"] if c.get("account") else []
    cmd += [f"--qos={c['qos']}"] if c.get("qos") else []
    rc, text, err = call(*cmd, str(out / "job.sh"), env=env, limit=120)
    if rc:
        raise Refused("sbatch: " + err.strip()[-300:])
    j["sbatch"], j["since"] = " ".join(cmd), time.time()
    return text.strip().split(";")[0]


def new_tree(d, name, ref, new_branch=None):
    path = Path(d["config"]["top"]) / ".claude" / "worktrees" / name
    git("worktree", "add", "-q", *(["-b", new_branch] if new_branch else ["--detach"]), str(path), ref, cwd=d["config"]["top"])
    return str(path)


def drop_tree(d, path):
    git("worktree", "remove", "--force", path, cwd=d["config"]["top"], check=False)


def submit(s, a):
    d, c = s.d, s.d["config"]
    train = re.fullmatch(r"TRAIN-(\d+)", a.owner)
    if not train and a.owner not in d["units"]:
        raise ValueError(f"unknown owner {a.owner}")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", a.name):
        raise ValueError("the name may hold letters, digits, dot, dash and underscore")
    if min(a.cpus, a.mem_gb, a.array) < 1 or not a.hours > 0:
        raise ValueError("cpus, mem-gb, array and hours must be positive")
    if a.hours > c["max_hours"] or a.mem_gb > c["max_mem_gb"] or a.cpus > c["max_cores"] or a.array > c.get("max_array", 1000):
        raise Refused("the request is above the limits of P4")
    b, cost = budget(d), a.cpus * a.hours * a.array
    left = b["left" if may_use_reserve(a.owner) else "left_for_lanes"]
    if cost > left:
        raise Refused(f"budget: the job may cost {cost:g} core-hours, {left:g} are left for it ({b})")
    if cores_free(d) < a.cpus:
        raise Refused("all cores allowed at the same time are in use; wait for a job")
    commit = git("rev-parse", a.commit + "^{commit}", cwd=c["top"])
    k = d["next_job"]
    d["next_job"] += 1
    where = s.root / "runs" / f"{k:04d}-{a.owner}-{a.name}"
    where.mkdir(parents=True)
    j = {"k": k, "id": None, "owner": a.owner, "name": a.name, "commit": commit, "cpus": a.cpus, "mem_gb": a.mem_gb, "hours": a.hours,
         "ntasks": a.array, "tasks": list(range(a.array)), "parallel": 1, "command": a.command, "out": str(where), "again": False,
         "charged": 0.0, "result": None, "late": 0, "states": {}, "since": time.time(),
         "tree": str(Path(c["top"]) / ".claude" / "worktrees" / f"run-{k}-{commit[:7]}")}
    d["jobs"].append(j)
    s.save()  # known before it exists, so that a crash loses nothing
    try:
        new_tree(d, Path(j["tree"]).name, commit)
        j["id"] = sbatch(d, j)
    except Refused:
        j["result"] = "not-submitted"
        drop_tree(d, j["tree"])
        s.save()
        raise
    return {"k": k, "id": j["id"], "out": j["out"], "parallel": j["parallel"]}


def task_ids(text):
    """'7' -> [7]; '[0-3,9%2]' -> [0, 1, 2, 3, 9]."""
    out = []
    for part in text.strip("[]").split("%")[0].split(","):
        a, _, b = part.partition("-")
        if a.isdigit():
            out += range(int(a), int(b.split(":")[0] or a) + 1) if (b.split(":")[0] or a).isdigit() else []
    return out


def exit_of(j, task):
    try:
        return int((Path(j["out"]) / f"rc.{task}").read_text())
    except (OSError, ValueError):
        return None


def adopt(d, j):
    """A job whose id was lost in a crash: find it by its name, which holds a number used once."""
    for cmd in (["squeue", "-h", "-n", run_name(j), "-o", "%A"], ["sacct", "-n", "-P", "-X", "-S", "now-7days", f"--name={run_name(j)}", "-o", "JobID"]):
        rc, out, _ = call(*cmd, limit=120)
        if rc:
            return False
        if out.strip():
            j["id"] = re.split(r"[_.\s]", out.strip())[0]
            return True
    j["result"] = "not-submitted"
    drop_tree(d, j["tree"])
    return True


def poll(s):
    d, ended, notes = s.d, [], []
    for j in [j for j in d["jobs"] if j["result"] is None and not j["id"]]:
        if not adopt(d, j):
            notes.append(f"job {j['k']}: Slurm did not answer")
        s.save()
    todo = [j for j in d["jobs"] if j["result"] is None and j["id"]]
    if not todo:
        return ended, notes
    rc, text, err = call("sacct", "-n", "-P", "-X", "-j", ",".join(j["id"] for j in todo), "-o", "JobID,State,CPUTimeRAW",
                         env={**os.environ, "SLURM_BITSTR_LEN": "0"}, limit=120)
    if rc:
        return ended, notes + ["sacct: " + (err.strip() or "no answer")[-200:]]
    rows = {}
    for l in text.split("\n"):
        f = l.split("|")
        if len(f) >= 3 and f[1].strip():
            jid, _, task = f[0].partition("_")
            for t in task_ids(task or "0"):
                rows.setdefault(jid, {})[t] = (f[1].split()[0], float(f[2] or 0))
    for j in todo:
        seen = {t: v for t, v in rows.get(j["id"], {}).items() if t in j["tasks"]}
        j["states"] = {str(t): v[0] for t, v in seen.items()}
        silent = [t for t in j["tasks"] if t not in seen]
        if any(st in RUNNING for st, _ in seen.values()):
            if time.time() - j["since"] > 86400 and all(st == "PENDING" for st, _ in seen.values()):
                notes.append(f"job {j['id']} has been pending for more than a day")
            continue
        if silent:
            known, out, _ = call("squeue", "-h", "-j", j["id"], "-o", "%A", limit=120)
            if time.time() - j["since"] < 1800 or (known == 0 and out.strip()):
                continue  # accounting is late, or the job is still there
        bad = {t: seen.get(t, ("NO_RECORD", 0))[0] for t in j["tasks"] if exit_of(j, t) is None}
        if "COMPLETED" in bad.values() and j["late"] < 2:
            j["late"] += 1  # the file system may show the result later
            continue
        j["charged"] += sum(v[1] for v in seen.values()) / 3600 + len(silent) * j["cpus"] * j["hours"]
        grow = any(v in ("TIMEOUT", "OUT_OF_MEMORY") for v in bad.values())
        room = j["hours"] < d["config"]["max_hours"] or j["mem_gb"] < d["config"]["max_mem_gb"]
        if bad and not j["again"] and "<path>" not in j["command"] and all(v in RETRY for v in bad.values()) and (room or not grow):
            old = (j["tasks"], j["hours"], j["mem_gb"])
            j.update(again=True, tasks=sorted(bad), late=0, first={"id": j["id"], "states": j["states"]})
            if grow:
                j["hours"] = min(2 * j["hours"], d["config"]["max_hours"])
                j["mem_gb"] = min(2 * j["mem_gb"], d["config"]["max_mem_gb"])
            drop_tree(d, j["tree"])
            j["id"] = None
            if budget(d)["left"] >= 0:
                s.save()
                try:
                    new_tree(d, Path(j["tree"]).name, j["commit"])
                    j["id"] = sbatch(d, j)
                    s.log(f"{run_name(j)}: resubmitted as {j['id']} after {sorted(set(bad.values()))}")
                    s.save()
                    continue
                except Refused as e:
                    notes.append(f"{run_name(j)}: not resubmitted: {e}")
            j["id"], j["hours"], j["mem_gb"] = j["first"]["id"], *old[1:]
        codes = {t: exit_of(j, t) for t in range(j["ntasks"])}
        j["failed_tasks"] = [t for t, v in codes.items() if v != 0]
        j["result"] = ("cancelled" if "CANCELLED" in bad.values() else "infrastructure" if bad else "fail" if j["failed_tasks"] else "pass")
        drop_tree(d, j["tree"])
        ended.append({k: j[k] for k in ("k", "id", "owner", "name", "commit", "result", "failed_tasks", "states", "out")})
        s.save()
    return ended, notes


# ---- merging --------------------------------------------------------------------------------------------------------

def merge_with_rule(d, path, ref, message):
    """Merge ref into the worktree; generated files keep the present version and are written again by regenerate()."""
    attr = Path(d["config"]["work_root"]) / "merge-attributes"
    attr.write_text("".join(f"{f} merge=keep\n" for f in GENERATED if not f.endswith("routing-contract.md")))
    rc, out, err = git("-c", f"core.attributesFile={attr}", "-c", "merge.keep.driver=true", "merge", "--no-ff", "-q", "-m", message, ref,
                       cwd=path, check=False)
    if rc == 0:
        return []
    files = git("diff", "--name-only", "--diff-filter=U", cwd=path).split()
    git("merge", "--abort", cwd=path, check=False)
    return files or [(err or out).strip()[-200:]]


def regenerate(path):
    for cmd in REGENERATE:
        rc, out, err = call(sys.executable, *cmd, cwd=Path(path) / P, limit=900)
        if rc:
            raise Refused(f"{cmd[0]}: {(out + err).strip()[-300:]}")
    if git("status", "--porcelain", cwd=path):
        git("add", "-A", cwd=path)
        git("commit", "-qm", "hep-ml: regenerate inventories", cwd=path)


def take_in(d, u):
    """Bring the integration branch into the worktree of a unit (interface change, or before its join)."""
    if u in P0 or u == "T2":
        raise Refused("a P0 branch never takes in the integration branch")
    b = branch(d, u)
    trees = [w.split("\n") for w in git("worktree", "list", "--porcelain", cwd=d["config"]["top"]).split("\n\n")]
    path = next((w[0][9:] for w in trees if f"branch refs/heads/{b}" in w), None)
    if not path or git("status", "--porcelain", cwd=path):
        raise Refused(f"no clean worktree on {b}")
    files = merge_with_rule(d, path, d["config"]["integration"], f"hep-ml: take the integration branch into {u}")
    if files:
        return {"conflicts": files}
    regenerate(path)
    return {"conflicts": [], "head": git("rev-parse", "HEAD", cwd=path)}


def halve(d, t):
    if len(t["lanes"]) == 1:
        u = t["lanes"][0]
        if status(d, u) == "ready":
            d["units"][u].update(status="building", why=f"failed alone in train {t['n']}", failed_head=d["units"][u]["head"])
    else:
        d["config"]["train_size"] = max(1, len(t["lanes"]) // 2)  # the next trains are halves, until one passes


def train_new(d):
    c = d["config"]
    if any(t["result"] is None for t in d["trains"]):
        raise Refused("a train is still open; land it first")
    take = next((a["lanes"] for a in actions(d) if a["do"] == "new-train"), [])
    if not take:
        raise Refused("no unit is ready")
    n = len(d["trains"]) + 1
    name, base = f"task/hep-ml-train-{n}", git("rev-parse", c["integration"], cwd=c["top"])
    drop_tree(d, str(Path(c["top"]) / ".claude" / "worktrees" / f"hep-ml-train-{n}"))  # left by an interrupted call
    git("branch", "-D", name, cwd=c["top"], check=False)
    path = new_tree(d, f"hep-ml-train-{n}", base, name)
    inside, out, merges = [], {}, {}
    for u in take:
        files = merge_with_rule(d, path, d["units"][u]["head"], f"hep-ml: merge {u}")
        if files:
            out[u] = files
            d["units"][u].update(status="building", why=f"conflict in train {n}: {files}")
        else:
            inside.append(u)
            merges[u] = git("rev-parse", "HEAD", cwd=path)
    t = {"n": n, "branch": name, "path": path, "base": base, "lanes": inside, "merges": merges, "conflicts": out,
         "result": None if inside else "empty"}
    try:
        regenerate(path)
    except Refused as e:
        t.update(result="fail", why=str(e))
        halve(d, t)
    t["head"] = git("rev-parse", "HEAD", cwd=path)
    d["trains"].append(t)
    return t


def train_land(d, n, result, evidence):
    c = d["config"]
    t = next((t for t in d["trains"] if t["n"] == n and t["result"] is None), None)
    if not t:
        raise Refused(f"train {n} is not open")
    if result == "fail":
        t["result"] = "fail"
        halve(d, t)
        return t
    if not any(j["owner"] == f"TRAIN-{n}" and j["commit"] == t["head"] and j["result"] == "pass" for j in d["jobs"]) \
            and not (evidence and Path(evidence).is_file()):
        raise Refused(f"a pass needs a passed job of TRAIN-{n} at {t['head'][:8]}, or --evidence FILE")
    if git("rev-parse", "HEAD", cwd=t["path"]) != t["head"] or git("status", "--porcelain", cwd=t["path"]):
        raise Refused("the train changed after its gates; land it as failed, or restore it")
    work = c["integration_worktree"]
    if git("rev-parse", "--abbrev-ref", "HEAD", cwd=work) != c["integration"] or git("status", "--porcelain", cwd=work):
        raise Refused("the integration worktree is not clean on its branch")
    demote(d)
    now = git("rev-parse", "HEAD", cwd=work)
    if any(status(d, u) != "ready" for u in t["lanes"]) or any(not f.startswith(RECORDS) for f in changed(work, t["base"], now)):
        t["result"] = "stale"  # a unit or the integration branch changed since the train was made
        return t
    rc, _, _ = git("merge", "-q", *(["--ff-only"] if now == t["base"] else ["--no-ff", "-m", f"hep-ml: train {n}"]), t["branch"],
                   cwd=work, check=False)
    if rc:
        git("merge", "--abort", cwd=work, check=False)
        t["result"] = "stale"
        return t
    t["result"], c["train_size"] = "pass", c["train_size_max"]
    for u in t["lanes"]:
        d["units"][u].update(status="merged" if u in LANES else "done", why="", merge=git("rev-parse", "HEAD", cwd=work),
                             merge_commit=t["merges"][u])
    refresh(d)
    return t


# ---- commands -------------------------------------------------------------------------------------------------------

def hours(text):
    """Slurm time to hours; None for no limit."""
    m = re.fullmatch(r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)", text)
    return round(int(m[1] or 0) * 24 + int(m[2] or 0) + int(m[3]) / 60 + int(m[4]) / 3600, 2) if m else None


def facts():
    def lines(*a):
        rc, out, _ = call(*a, limit=60)
        return [l for l in out.split("\n") if l.strip()] if rc == 0 else []
    parts = {}
    for l in lines("sinfo", "-h", "-o", "%P|%a|%l|%c|%m|%G"):
        n, up, limit, cpus, mem, gres = (l.split("|") + [""] * 6)[:6]
        p = parts.setdefault(n.rstrip("*"), {"default": n.endswith("*"), "up": up == "up", "max_hours": hours(limit), "cpus": 0, "mem_gb": 0, "gpu": False})
        p["cpus"] = max(p["cpus"], int(re.sub(r"\D", "", cpus) or 0))
        p["mem_gb"] = max(p["mem_gb"], int(re.sub(r"\D", "", mem) or 0) // 1024)
        p["gpu"] = p["gpu"] or "gpu" in gres.lower()
    user = getpass.getuser()
    assoc = [l.split("|") for l in lines("sacctmgr", "-n", "-P", "show", "assoc", f"user={user}", "format=Account,Partition,QOS")]
    default = [l.split("|")[0] for l in lines("sacctmgr", "-n", "-P", "show", "user", user, "format=DefaultAccount")]
    accounts = sorted({a[0] for a in assoc if a[0]})
    usable = {n: p for n, p in parts.items() if p["up"] and not p["gpu"]}
    first = next((n for n, p in parts.items() if p["default"]), None)
    pick = first if first in usable else None
    ask = [] if pick else ["partition: " + (f"the default {first} is down or has GPUs" if first else "the site has no default")]
    account = default[0] if default and default[0] else accounts[0] if len(accounts) == 1 else None
    ask += [] if account else ["account: no default account"]
    cap = next((int(m[1]) for l in lines("scontrol", "show", "config") for m in [re.match(r"MaxArraySize\s*=\s*(\d+)", l)] if m), 1001)
    p = usable.get(pick, {})
    ok = call("sacct", "-n", "-X", "-S", "now-1days")[0] == 0
    return {"status": "ok" if parts and ok else "no-slurm" if not parts else "no-accounting", "ask": ask, "partitions": parts, "accounts": accounts,
            "qos": sorted({q for a in assoc if len(a) > 2 for q in a[2].split(",") if q}),
            "proposed": {"partition": pick, "account": account, "max_hours": min(p.get("max_hours") or 24, 24) if pick else None,
                         "max_mem_gb": p.get("mem_gb"), "max_array": cap - 1}}


# a path that starts with a name such as <top> stays; system folders stay; every other absolute path is hidden
PATHS = re.compile(r"<\w+>[\w.+/-]*|/(?:home|Users|eos|afs)/[\w.+/-]*|(?<![\w.$}/-])/(?!(?:usr|bin|opt|etc|dev)/)[\w.+-]+/[\w.+/-]*")


def private(c):
    """Configured paths and their names, longest path first, so that a path inside another one is found."""
    names = [k for k in ("top", "work_root", "integration_worktree", "environment", "scratch") if c.get(k)]
    return sorted(((c[k], f"<{k}>") for k in names), key=lambda x: -len(x[0]))


def hide(x, c):
    """The state without private paths, for a committed copy. Configured paths come back with init --restore, others do not."""
    if isinstance(x, dict):
        return {k: hide(v, c) for k, v in x.items()}
    if isinstance(x, list):
        return [hide(v, c) for v in x]
    if not isinstance(x, str):
        return x
    for path, name in private(c):
        x = x.replace(path, name)
    return PATHS.sub(lambda m: m[0] if m[0][0] == "<" else "<path>", x)


def init(s, a):
    c = json.loads(Path(a.config).read_text())
    gone = [k for k in ("top", "work_root", "integration", "integration_worktree", "partition", "budget_core_hours", "max_cores",
                        "max_hours", "max_mem_gb") if c.get(k) in (None, "")]
    if gone:
        raise Refused(f"the configuration lacks {gone}")
    for k in ("top", "work_root", "integration_worktree"):
        c[k] = str(Path(c[k]).resolve())
    if c["work_root"] != str(s.root):
        raise Refused("work_root and --root differ")
    if c["integration_worktree"] == c["top"] or git("rev-parse", "--abbrev-ref", "HEAD", cwd=c["integration_worktree"]) != c["integration"]:
        raise Refused("integration_worktree must be a worktree of its own, on the integration branch")
    if a.restore and not s.d:
        text = Path(a.restore).read_text()
        for path, name in private(c):
            text = text.replace(name, json.dumps(path)[1:-1])
        s.d = json.loads(text)
        s.d["session"] = None
    c = {"max_workers": 8, "train_size_max": 5, **(s.d["config"] if s.d else {}), **c}
    c["train_size"] = min(c.get("train_size") or c["train_size_max"], c["train_size_max"])
    if s.d:
        s.d["config"] = c
    else:
        s.d = {"format": "hep-ml-driver/2", "config": c, "jobs": [], "next_job": 1, "trains": [], "log": [], "session": None,
               "units": {u: {"status": "waiting", "gates": {}, "why": ""} for u in UNITS}}
    return {"status": "ok", "units": len(s.d["units"])}


def parser():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=os.environ.get("HEPML_WORK_ROOT"), help="work root (or HEPML_WORK_ROOT)")
    ap.add_argument("--session", help="id of the orchestrator's session")
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("facts", "claim", "next", "poll", "report"):
        sp.add_parser(n)
    x = sp.add_parser("init"); x.add_argument("--config", required=True); x.add_argument("--restore", help="a committed copy of the state")
    sp.add_parser("wait").add_argument("--minutes", type=float, default=9)
    for n in ("owns", "ready", "take-in"):
        sp.add_parser(n).add_argument("unit")
    x = sp.add_parser("set"); x.add_argument("unit"); x.add_argument("to", choices=sorted(MOVES)); x.add_argument("--why", default="")
    sp.add_parser("fix").add_argument("--why", required=True)
    for n, second in (("allow", "path"), ("ack", "producer")):
        x = sp.add_parser(n); x.add_argument("unit"); x.add_argument(second); x.add_argument("--why", required=True)
    x = sp.add_parser("port"); x.add_argument("unit"); x.add_argument("branch")
    x = sp.add_parser("gate"); x.add_argument("unit"); x.add_argument("gate", choices=GATES)
    x.add_argument("result", choices=("pass", "fail", "na")); x.add_argument("--commit", required=True)
    x.add_argument("--evidence"); x.add_argument("--why", default="")
    x = sp.add_parser("submit"); x.add_argument("owner"); x.add_argument("name"); x.add_argument("--commit", required=True)
    x.add_argument("--cpus", type=int, required=True); x.add_argument("--mem-gb", type=int, required=True)
    x.add_argument("--hours", type=float, required=True); x.add_argument("--array", type=int, default=1)
    x.add_argument("--command", required=True, help="run by bash in the plugin root; may use $HEPML_TASK, $HEPML_NTASKS, $HEPML_CPUS, $HEPML_OUT")
    x = sp.add_parser("train"); x.add_argument("what", choices=("new", "land")); x.add_argument("n", nargs="?", type=int)
    x.add_argument("--result", choices=("pass", "fail")); x.add_argument("--evidence")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        out = facts() if a.cmd == "facts" else waiting(a) if a.cmd == "wait" else once(a)
    except Refused as e:
        out = {"status": "refused", "reason": str(e)}
    except Exception as e:  # noqa: BLE001  one JSON object in every case
        out = {"status": "bad-input", "reason": f"{type(e).__name__}: {e}"}
    print(json.dumps(out, indent=1))
    return {"ok": 0, "bad-input": 2}.get(out["status"], 1)


def waiting(a):
    end = time.time() + 60 * a.minutes
    while True:
        a.cmd = "poll"
        out = once(a)
        if out["ended"] or not out["running"] or time.time() >= end:
            return out
        time.sleep(min(60, max(1, end - time.time())))


def once(a):
    if not a.root:
        raise ValueError("--root or HEPML_WORK_ROOT is needed")
    s = State(a.root)
    try:
        out = init(s, a) if a.cmd == "init" else command(s, a)
        s.save()
        return out
    finally:
        s.lock.close()


def command(s, a):
    d = s.d
    if d is None:
        raise Refused("no state; run init first")
    if getattr(a, "unit", None) and a.unit not in d["units"]:
        raise ValueError(f"unknown unit {a.unit}")
    if a.cmd in ("claim", "next", "set", "ready", "fix", "poll", "train"):
        held = d["session"]
        if not a.session:
            raise ValueError("--session is needed")
        if held and held["id"] != a.session and (a.cmd != "claim" or time.time() - held["time"] < ALIVE):
            raise Refused(f"session {held['id']} holds the task, last active {int(time.time() - held['time'])} s ago")
        if not held and a.cmd != "claim":
            raise Refused("claim the task first")
        d["session"] = {"id": a.session, "time": time.time()}
    out, u = {"status": "ok"}, getattr(a, "unit", None)
    if a.cmd == "next":
        out.update(actions=actions(d), budget=budget(d), parked={x: v["why"] for x, v in d["units"].items() if v["status"] in GONE})
        out["finished"] = all(v["status"] in ENDED for v in d["units"].values())
    elif a.cmd == "set":
        now = status(d, u)
        if a.to not in MOVES[now]:
            raise Refused(f"{u} is {now}; allowed: {', '.join(MOVES[now]) or 'nothing'}")
        direct = u in ("T0", "T1", "T2", "T8", "T9", "T10") or on_f2(d, u)
        if a.to == "done" and not direct:
            raise Refused(f"{u} becomes done through ready and a train")
        if a.to == "review" and direct:
            raise Refused(f"{u} has no review status")
        if now == "waiting" and a.to == "building" and not any(x["do"] == "start" and x["unit"] == u for x in actions(d)):
            raise Refused(f"{u} may not start now; see next")
        if a.to in ("parked", "dropped"):
            if not a.why:
                raise Refused("--why is needed")
            if u in JOINS:
                raise Refused("a join is never parked: park the lane at fault (for JN-7: F2)")
        if a.to == "done" and u == "JN-7":
            for l in live(d, u):
                if git("merge-base", "--is-ancestor", d["units"][l].get("merge", l), branch(d, u), cwd=d["config"]["top"], check=False)[0]:
                    raise Refused(f"F2's branch does not contain {l}; take-in F2 first")
        if a.to == "building" and u in JOINS:
            d["units"][u]["without"] = [l for l in JOINS[u] if status(d, l) in GONE]
        if now in ("merged", "done") and a.to == "building":
            d["units"][u]["gates"] = {}
        d["units"][u].update(status=a.to, why=a.why)
        if u == "F2" and a.to in ("building", "parked") and status(d, "JN-7") in ("done", "building"):
            d["units"]["JN-7"].update(status="waiting", why="F2 changed")
        refresh(d)
        s.log(f"{u}: {now} -> {a.to} {a.why}")
    elif a.cmd == "fix":
        name = f"FIX-{1 + sum(x.startswith('FIX-') for x in d['units'])}"
        d["units"][name] = {"status": "waiting", "gates": {}, "why": a.why}
        s.log(f"{name}: {a.why}")
        out["unit"] = name
    elif a.cmd == "gate":
        if a.result == "na" and (not a.why or a.gate not in MAY_BE_NA):
            raise Refused(f"na needs --why and is possible only for {', '.join(MAY_BE_NA)}")
        if a.result == "pass" and not (a.evidence and Path(a.evidence).is_file()):
            raise Refused("a pass needs an existing --evidence file")
        commit = git("rev-parse", a.commit + "^{commit}", cwd=d["config"]["top"])
        r = {"result": a.result, "commit": commit, "evidence": a.evidence, "why": a.why}
        if a.gate == "REVIEW" and a.result == "pass":
            v = json.loads(Path(a.evidence).read_text())
            if not isinstance(v, dict) or v.get("commit") != commit or v.get("critical") != 0 or v.get("major") != 0 \
                    or not v.get("reviewer") or not v.get("worker") or v["reviewer"] == v["worker"]:
                raise Refused("review.json needs this commit, critical 0, major 0, a worker, and another reviewer")
            r["own"] = own_diff(d, commit)
        d["units"][u]["gates"][a.gate] = r
        s.log(f"{u} {a.gate} {a.result} at {commit[:8]} {a.why}")
    elif a.cmd == "owns":
        out["foreign"] = foreign(d, u)
        out["status"] = "foreign-files" if out["foreign"] else "ok"
    elif a.cmd == "port":
        if u not in P0:
            raise Refused("only for the P0 lanes, whose own branch must not take in the integration branch")
        git("rev-parse", "--verify", f"refs/heads/{a.branch}", cwd=d["config"]["top"])
        d["units"][u]["branch"] = a.branch
    elif a.cmd == "allow":
        d["units"][u].setdefault("allowed", []).append(a.path)
        s.log(f"{u} may edit {a.path}: {a.why}")
    elif a.cmd == "ack":
        if a.producer not in unanswered(d, u):
            raise Refused(f"{u} has no open question about {a.producer}")
        d["units"][u].setdefault("acks", {})[a.producer] = a.why
        s.log(f"{u} without {a.producer}: {a.why}")
    elif a.cmd == "ready":
        if status(d, u) != "review":
            raise Refused(f"{u} is {status(d, u)}, not in review")
        bad = lacking(d, u)
        bad += [f"file of another lane: {f}" for f in foreign(d, u)] if head(d, u) else []
        if bad:
            raise Refused("; ".join(bad))
        d["units"][u].update(status="ready", head=head(d, u), why="")
        s.log(f"{u}: ready at {d['units'][u]['head'][:8]}")
    elif a.cmd == "submit":
        out["job"] = submit(s, a)
    elif a.cmd == "take-in":
        out.update(take_in(d, u))
        out["status"] = "conflicts" if out["conflicts"] else "ok"
    elif a.cmd == "poll":
        out["ended"], out["notes"] = poll(s)
        out["running"] = [j["id"] for j in d["jobs"] if j["result"] is None]
    elif a.cmd == "train":
        if a.what == "land" and (a.n is None or a.result is None):
            raise ValueError("train land N --result pass|fail")
        t = out["train"] = train_new(d) if a.what == "new" else train_land(d, a.n, a.result, a.evidence)
        out["status"] = "ok" if t["result"] in (None, a.result) else t["result"]
        s.log(f"train {t['n']}: {t['lanes']} {t['result'] or 'open'}")
    elif a.cmd == "report":
        refresh(d)
        table = {}
        for x, v in d["units"].items():
            note = [f"rows not run: {', '.join(v['rows_not_run'])}"] if v.get("rows_not_run") else []
            note += [f"without {p}: {w}" for p, w in v.get("acks", {}).items()] + [f"ran without {l}" for l in v.get("without", [])]
            note += [f"{g} na: {r['why']}" for g, r in v["gates"].items() if r["result"] == "na"] + [f"may edit {p}" for p in v.get("allowed", [])]
            table[x] = {"status": v["status"], "why": v["why"], "notes": note}
        out.update(units=table, budget=budget(d), state=hide(d, d["config"]))
    return out


if __name__ == "__main__":
    sys.exit(main())
```

## References

Found by web search on 2026-12-26 and read only at abstract or search-excerpt level. Read each in full with hep-citations before a statement from it enters a shipped file.

- XGBoost parameters, `min_child_weight`: <https://xgboost.readthedocs.io/en/stable/parameter.html>
- Canelli et al., A practical guide to unbinned unfolding, arXiv:2507.09582, doi:10.1140/epjc/s10052-025-15265-9
- Milton et al., Tools for unbinned unfolding, arXiv:2503.09720; the `omnifold` package on PyPI
- hls4ml: arXiv:2512.01463
- FAIR Universe HiggsML Uncertainty: arXiv:2410.02867; dataset <https://zenodo.org/records/15131565>
- Input correction: chained quantile morphing with flows, arXiv:2309.15912; one flow with a switch, arXiv:2403.18582; use in the CMS H → γγ measurement, arXiv:2208.12279
- Waveforms: ATLAS liquid argon networks on FPGAs, arXiv:2510.11469; dual-readout waveform decomposition against template fits, arXiv:2604.26090; SiPM pulse deconvolution, arXiv:2609.22269

Already cited in the hep-ml references: OmniFold (arXiv:1911.09107), FPD and KPD (arXiv:2211.10295), TARP (arXiv:2302.03026), SBC (arXiv:1804.06788), CWoLa (arXiv:1708.02949), cell resampling (arXiv:2109.07851), Asimov significance (arXiv:1007.1727).

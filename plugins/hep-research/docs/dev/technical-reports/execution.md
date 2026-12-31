# Execution

How to run this task on a Linux cluster with Slurm, with parallel agents, over several sessions. The goal, the gates and the rules that always hold are in `TASK.md`.

## 1. Start

#### First session

The maintainer starts it on a login node with the prompt in `README.md`. That prompt fixes what you may do before G0.

#### Baseline check (stage 0)

1. `git ls-remote origin main`. If `main` moved from the base commit, list which of the files named in `TASK.md`, `phase-b.md` and section 3 below have changed. Measure the size limits again, and look for merged work on symbolic computation or on the evaluation tools you reuse.
2. As jobs on a clone of the base: `python3 tools/run_all_checks.py --part static` (6 minutes on one core where this was prepared) and the bibliography test named in `TASK.md`. The full suite needs about 5.6 core hours; run it on the base right after G0, before anything is merged, and record the result.
3. Confirm the cluster values below and write them to `site.json`.
4. Check: XeLaTeX with `ctex`; Python 3.13 or newer with NumPy, SciPy, SymPy and pytest; `bwrap` on a compute node; one allowed and one refused host in `api-only` mode, without a model call; free space; whether a job may call `sbatch`.
5. Send the **G0 request**: differences to the base, missing parts, the commands and folders you need, and the charter (section 9) with your recommendations.

The approved commit becomes the base and stays fixed. Only live routing uses another reference (`phase-b.md`, section 1). After G0 copy these files to `docs/dev/technical-reports/` on the task branch, except `development-cases.md`, which contains a key. Keep that one in the work folder, outside every worktree, and add it at the integration of Phase A.

#### Later sessions

You fill in the paths and give this prompt to the maintainer with your first message after G0:

> Continue the technical-reports task. In the integration worktree read `docs/dev/technical-reports/TASK.md` completely, then `execution.md`. Work folder: `<path>`. Integration worktree: `<path>`. The earlier session has ended; you may replace its lock. Follow the state file and the charter in the approval file.

## 2. State

Work from the state file, not from memory.

- **Work folder**, outside every checkout, on shared storage: state file, lock, cost record, `site.json`, job lists, run folders, held-out cases.
- **In the repository**, `docs/dev/technical-reports/`: these files, `STATE.md` (readable summary, generated), `approvals.md` (gate, date, scope, quoted answer), `lanes/<lane>.md` (hand-over files).
- The state file holds for every task: status, attempt, commit or digest, start, end, cost. Write a new file and rename it. Only the lead writes it.
- **At every start**: check finished tasks by their digests. For a task marked as running, first settle its Slurm jobs by section 5, rule 6; restart only lane agents. Then start everything whose predecessors are done. A lane goes on from its last commit. Never repeat finished work or a paid run that has a result.
- **One lead at a time.** Create a lock folder with `mkdir`; remove it at the end of the session. If one exists, stop and ask. Only the maintainer's word, for example in the start prompt, lets you replace it.
- Every task has a time limit; a task that passes it has failed.
- Success of a task is decided by an exit code or a schema, not by an agent's statement. An unpaid task has three attempts, then it is blocked; independent tasks go on.
- After each gate and at the end of each session add a short progress entry: done, running, blocked, spent, next.

Until the lane `state` has built the tool for this, keep the same JSON by hand.

## 3. Lanes and agents

In this file "you" means the lead, not a lane. Every file has one writer. In a trial, lanes that shared index files always conflicted; the lanes below did not.

| Lane | Starts after | Writes only | Gets to read |
|---|---|---|---|
| `rules` | G0 | `skills/hep-authoring/references/technical-reports.md` | `TASK.md`, `report-requirements.md` |
| `skeleton` | G0 | `skills/hep-authoring/assets/paper/technical-report-skeleton.tex` and its new test | same |
| `example` | G0 | `skills/hep-authoring/examples/technical-report/` | same |
| `notes` | G0 | `skills/hep-computing/references/work-notes.md` | same |
| `state` | G0 | `evals/technical-report/state/` and its tests | `TASK.md`, `evaluation.md`, this file |
| `runner` | interfaces | `evals/technical-report/run/` and its tests | `TASK.md`, `evaluation.md`, this file |
| `scorer` | interfaces | `evals/technical-report/score/`, `evals/technical-report/prompts/` and their tests | `TASK.md`, `evaluation.md`, `report-requirements.md` section 6, this file |
| `dev-cases` | interfaces | `evals/technical-report/dev/` | `evaluation.md`, `development-cases.md`; sections 3 to 5 and 11 of this file |
| `heldout-cases` | G2 | the sealed folder (section 7) | `evaluation.md`, `development-cases.md`; sections 3 to 5, 7 and 11 of this file |

`state` builds: state file, resume, skipping of tasks by level, gate conditions, lock, `STATE.md`. `runner` builds: sandboxed sessions, job arrays, attempts, cost reservation, submission lock, collector, and works on a dummy case. `scorer` builds: neutral copies, scoring, simulation of the pass conditions, and works on dummy scores.

#### Rules for lanes

1. Except for the two case lanes (rule 3), a lane works in its own worktree on the branch `technical-reports/<lane>`. Every lane writes only its paths and its hand-over file, and never merges, rebases or edits another branch.
2. Every lane also gets sections 3, 5 and 11 of this file and the path of `site.json`. The two case lanes also get the prompt line and the kinds of failure to include, as decided from stage 2. A reviewer gets what the reviewed lane got, plus the acceptance criteria. For `dev-cases` and `heldout-cases` the key check is the review: the key checkers get what the authors got, and `evaluation.md`, section 6, holds their criteria.
3. Nobody except the held-out authors and their key checker sees held-out material before it is opened. Those authors learn nothing about the development runs. Case authors and key checkers must not see `TASK.md`, `report-requirements.md` or the work of the text lanes. They get no worktree of the task branch but a `git archive` of the base commit, the schemas and the validator. `dev-cases` writes in a folder that you name, `heldout-cases` in the sealed folder. You copy the development cases into the task branch at the integration of Phase A, not earlier. `heldout-cases` also does not see the work of `dev-cases`, and has different authors.
4. **Shared files are yours, the lead's.** No lane edits: `SKILL.md` and `README.md` of any skill, `skills/hep-authoring/references/academic-papers-guide.md`, `skills/hep-authoring/references/paper-planning.md`, `skills/hep-computing/references/analysis-workflows.md`, `CHANGELOG.md`, `VALIDATION.md`, `docs/reference-inventory.md` and its JSON, `docs/routing-contract.md`, `docs/capability-matrix.md`, `tools/*.json`, `tests/skills/test_cli_robustness.py`, `tests/routing/`, `.github/`, `.gitignore`. A lane writes the lines it needs there into its hand-over file.
5. The hand-over file names files, commit, tests with results, lines for shared files and open points.
6. `check_wiring.py` fails on a lane alone, because links and index entries come from you. This is expected.
7. A lane is reviewed when it is ready and merged when it passes. Only gates and integration checks wait for all lanes.
8. A lane that needs a change to an interface reports it. Only you change interfaces, for all lanes at once.
9. The agents of stage 2 and of the first look work in a folder outside every worktree with only their material and, where they need the plugin, an unchanged `git archive` copy of it. You point them to its `SKILL.md` files.
10. You write the text revisions of stage 4.
11. A lane stops and reports after three failures of one task, or when it needs a file it does not own.

**Integration of Phase A.** Merge the lanes; add the Resources row, links, README counts, reference inventory and CHANGELOG entry; add the new evaluation tests to `.github/workflows/tests.yml`, which lists them one by one; add `evals/technical-report/runs/` to `.gitignore`; check that skeleton and example follow the rules text; run all checks once; have the result reviewed.

**Number of agents.** The 40 agents of Phase A (`TASK.md`, rule 5) are 7 builders, 4 case authors, 2 key checkers, 6 for stage 2, 2 for the first look, 8 first reviews, 6 further reviews of code, 2 reviews of revised text and 3 replacements. In Phase B: one builder and at most three reviewers per package lane (one reviewer for text), one integration reviewer, 3 replacements.

**Without parallel agents** the lanes run one after the other. Fresh sessions are then still needed for four roles: writer of the rules, author of the held-out cases, key checker, reviewer.

## 4. Paid runs

- **Order.** Writers, then readers, then graders and judges, each as soon as its inputs are complete. In the decision run graders and judges also wait until the digests of all reports and reader answers are committed.
- **Cost reservation.** Before a session is submitted, reserve its full maximum plus 10 % *(default)*. Spent cost plus all reservations of submitted and unfinished sessions never passes the cap. One program computes this from the records on disk each time. The existing runner counts only finished sessions, which is not enough for parallel ones.
- **Submission lock.** Whoever submits holds one lock from computing the free budget until the job id is written. It names the owner: a job id, or host and process id. Clear it only when that job has ended by `squeue` and `sacct`, or that process is gone on its host, or the maintainer has said that the earlier session ended. Before you submit again, look up the last job name (section 5, rule 5).
- **Second attempt.** At most one, counted in the cap, and only if the session failed before its first model turn or was cut from outside: usage limit, node loss, kill, no answer from the API. A session that ran and failed, or reached its own limit, counts as it is.
- **Lost session.** If its cost is unknown, book its full maximum as spent.
- **Rate limits.** On an overload answer halve the array throttle with `scontrol update ArrayTaskThrottle` and go on. Start nothing while the account's usage window is above its limit.
- **First run of a new launch goes alone.** Before the first paid run the dry run of section 8 must have passed.
- Every run has its own folder, home, temporary folder and session state.

## 5. Slurm

Values from earlier tasks in this repository and from `skills/hep-computing/references/batch-site-nstccore-slurm.md`. Confirm each at the baseline check.

| What | Last recorded | Use |
|---|---|---|
| Partition, account | those in `launch_trials.py` of the existing evaluation tools; limit 4 h; never `--qos` | all jobs |
| Login nodes | heavy processes may be killed without notice | lead session, editing, git, submitting; nothing that computes for more than a minute |
| Compute nodes | no login; `bwrap` works; the model API answers | tests, LaTeX, simulations, all evaluation sessions |
| Shared storage | the group space, not home | work folder, worktrees, results; no folder with thousands of files |
| Node-local disk | `/var/tmp` | running sessions; results are moved to shared storage at the end |
| Memory | a job above its request swaps and becomes very slow | take the request from a pilot, with a margin |

#### Rules for jobs

1. The repository asks for the maintainer's approval of every submission. The charter gives it in advance within its bounds: partition, account, jobs, core hours, time. A job outside needs a new answer.
2. Every evaluation session uses the template of section 11; array indices start at 0. Test and LaTeX jobs keep its `#SBATCH` lines, `umask` and `PATH`, without `RUNNER`. Time limit of a session job: the session's own limit plus 15 minutes, never above the partition's limit.
3. **Held.** A job first checks usage window, credential and sandbox. If one fails, it writes a "held" record, starts no session and uses up no attempt. After a hold because of the usage window submit again with `--begin` at the reset time. After three other holds of one run, ask.
4. **One start per attempt.** The job creates the attempt's folder with `mkdir`, which succeeds once. A job that was requeued or submitted twice therefore ends without a second session. Create the folders for runs and logs before `sbatch`.
5. **Leave a trace before submitting.** Write the list of runs and a unique job name, call `sbatch`, then add the job id. If the answer is missing, look the name up with `squeue` and `sacct` before you submit again.
6. **When is a job finished?** When its end record exists and `sacct` agrees, or when a complete `record.json` with a result exists. An attempt folder without an end record and without a job is a lost session. Without an attempt folder and without a queued or running job nothing was started: release the reservation.
7. A test job runs on its own clone of a named commit, never in a worktree in use. Do not use `git archive` for tests: it leaves out most of `tests/`. Only you add or remove worktrees; switch automatic `git gc` off meanwhile.
8. The token is read inside the job from a file with mode 600. It never appears in a script, in `sbatch` arguments or in a log.
9. Some tests with time limits fail on full nodes. Run the suite as an array of the parts that `docs/maintenance.md` describes; run a failed part once more, alone, on the same commit; report both results.
10. Do not use `--dependency=afterok`: on this cluster a job whose condition can no longer be met stays pending.

**Going on without a session.** Only if the charter sets `jobs_may_submit`, `runner` also builds a collector: a small job after each array (`--dependency=afterany`) that checks results, scores what is complete and submits what is ready and allowed by the open gate. It is a program, not a model, and never writes the state file. Otherwise the next lead session does this. Work that needs a model to decide always waits for a session.

## 6. Automatic mode

`automatic` needs the level `full` and a complete charter. A gate opens by itself only if all conditions hold. If a condition of G1 fails, fix the cause within the loop limits; ask only if it still fails. If a condition of G2, G3 or G4 fails, ask at once with the results. After a failed G3 never relax a condition, repeat the decision run or start Phase B on your own.

| Gate | Conditions |
|---|---|
| G1 | the Phase A acceptance items that need no paid run are met; dry run passed; development keys confirmed by the key checker; no blocker or major review finding open; no unanswered comment of the maintainer on the first look. A later comment enters the next text revision; after the freeze it changes nothing and goes into the next gate request |
| G2 | pilot finished; spent cost plus 1.5 times the projected cost of all remaining Phase A runs is within the total cap |
| G3 | the decision run passed by section 5 of `evaluation.md`, and the graders agreed enough |
| G4 | packages integrated; all checks and tests passed; no blocker or major finding open; projected routing cost within the rest of the cap |

- **Packages.** Build a package if its failure was confirmed in at least two reports (`evaluation.md`, section 9). `argument` and `derivation` are built only if the maintainer names them. The fix of the thousands separator in `numbers` is always built. List all others with their counts as not built.
- **Merging main** (this rule holds in both modes) at the two allowed points needs no question if none of the files this task writes changed there and all limits and checks still pass. `CHANGELOG.md`, `VALIDATION.md` (keep both sides, this task's entries under `## Unreleased`), `docs/reference-inventory.md` and its JSON (regenerate) do not count. In every other case ask.
- **Reading.** The blind pair of whole-work reports goes into the G5 request. If the maintainer finds the new version worse, nothing of Phase A is merged, whatever the scores say; the fix of the thousands separator is offered alone.
- The list "Always stop and ask" in `TASK.md` holds in automatic mode too.

## 7. Held-out cases

They live in `<work folder>/author/technical-report/`, with nothing else under `author/`; otherwise `seal.py` refuses. Two parts:

- `public/`: what a writer gets, and in separate case folders `reader.json`;
- `private/`: the keys.

Order of events:

1. The key checker confirms the cases. Corrections go to the author through the private part.
2. Before the freeze, `seal.py commit` makes commitments of the private part and `seal.py manifest` digests of the public part. Both files list file names, so keep them in the work folder unread and commit only their SHA-256 values.
3. After the freeze commit the public part is opened. Compare the manifest with its committed SHA-256 value and the public files with the manifest; if anything differs, stop and ask. Then writers and readers run.
4. After the digests of all reports and reader answers are committed, the private part is opened. First compare the commitments with their committed SHA-256 value and run `seal.py verify` on the private part; if anything differs, stop and ask. Then the graders run. Nobody can then change a text, repeat a run or drop one knowing the answers.
5. Commit the cases locally together with the results.

- `stepwise`: the maintainer encrypts both parts with the commands that `seal.py commands` prints, one passphrase each, and opens each at its time. Without a pinentry program `gpg` needs `--pinentry-mode loopback`.
- `automatic`: the set stays unencrypted, readable by its owner only, and must be on the list of paths that the sandbox self-test finds unreadable. Do not open either part early; log time and commit of the first access. This protects against change, not against reading by the lead; the report says so.
- **You must learn nothing about the content before the freeze.** Hand-over files of the authors and the key checker contain only counts, digests and pass or fail. File names in held-out cases are neutral and do not name the topic.

## 8. Dry run

Before G1, with a stand-in for the model, show that:

- [ ] a network test reaches the model API's host and is refused at another; no role can read this task's files or the held-out folder;
- [ ] the neutral copy of a report full of labels holds no label, note or plan; the grader gets script, figure and the output of a check that was only printed;
- [ ] an interrupted and repeated session is counted once;
- [ ] with at least 8 overlapping sessions and a small cap, spent plus reserved cost never passes the cap, also when sessions fail and when two submitters act at the same time;
- [ ] a job submitted twice starts one session; a held job uses up no attempt; a job at its time limit saves its output and an end record; a cancelled job is booked and repeated once where section 4 allows it;
- [ ] a session lost without a cost record is booked with its full maximum;
- [ ] where `jobs_may_submit` is true, the collector submits the next array;
- [ ] a second lead that finds the lock changes nothing and asks;
- [ ] after the lead is killed in a lane, in an evaluation run and between two gates, a new session finishes without repeated paid runs or lost work;
- [ ] at each evaluation level the graph runs to its end in the right order and starts no task it leaves out;
- [ ] in automatic mode a missing cap, a cap that is too small, a missed condition and a denied command each stop at the right place with a question.

## 9. Charter

You prepare it with the G0 request. The maintainer fills it in and confirms it. Copy the answer with its date into `approvals.md` and never change it. `null` means not granted.

```json
{
  "mode": "stepwise",
  "auto_gates": [],
  "evaluation_level": "full",
  "base_commit": null,
  "models": {"writer": null, "reader": null, "grader": null, "judge": null, "confirmer": null, "routing": null},
  "credential_mode": null,
  "pilot_cap_usd": 20,
  "total_cap_usd": null,
  "agents_phase_a": 40,
  "parallel_agents": 8,
  "parallel_sessions": 8,
  "slurm": {"partition": null, "account": null, "max_jobs": 16, "max_core_hours": null, "max_hours_per_job": 4, "jobs_may_submit": false},
  "push_task_branch": false,
  "open_draft_pull_request": false,
  "pass_conditions": "as written in evaluation.md, section 5",
  "routing": {"cases": "all hep-authoring cases; all nine skills if the package reminder is built", "repeats": 3, "reference": "main as merged at merge-main-1, run in the same launch", "margin": null},
  "end_date": null
}
```

For automatic execution set `mode` to `"automatic"` and `auto_gates` to `["G1", "G2", "G3", "G4"]` or a part of it, and leave no field `null`. The total cap covers pilot, all runs, second attempts and live routing. After `end_date` nothing new starts.

## 10. Task graph

A task starts when all tasks in its `after` list are done or skipped. A skipped task counts as done only when its own predecessors are. `paid` marks tasks with model runs that count in the cost cap.

```json
{
  "baseline": {"after": []},
  "G0": {"after": ["baseline"], "gate": "human"},
  "rules": {"after": ["G0"]},
  "skeleton": {"after": ["G0"]},
  "example": {"after": ["G0"]},
  "notes": {"after": ["G0"]},
  "state": {"after": ["G0"]},
  "show-problem": {"after": ["G0"]},
  "first-look": {"after": ["rules", "skeleton", "notes"]},
  "interfaces": {"after": ["show-problem"]},
  "runner": {"after": ["interfaces"]},
  "scorer": {"after": ["interfaces"]},
  "dev-cases-1-2": {"after": ["interfaces"]},
  "check-dev-1-2": {"after": ["dev-cases-1-2"]},
  "dev-case-3": {"after": ["check-dev-1-2"]},
  "check-dev-3": {"after": ["dev-case-3"]},
  "integrate-phase-a": {"after": ["example", "state", "first-look", "runner", "scorer", "check-dev-3"]},
  "dry-run": {"after": ["integrate-phase-a"]},
  "G1": {"after": ["dry-run"], "gate": "human or automatic"},
  "pilot": {"after": ["G1"], "paid": true},
  "G2": {"after": ["pilot"], "gate": "human or automatic"},
  "heldout-cases-1-2": {"after": ["G2"]},
  "check-heldout-1-2": {"after": ["heldout-cases-1-2"]},
  "heldout-case-3": {"after": ["check-heldout-1-2"]},
  "check-heldout-3": {"after": ["heldout-case-3"]},
  "commit-heldout": {"after": ["check-heldout-3"]},
  "development": {"after": ["G2"], "paid": true},
  "freeze": {"after": ["development", "commit-heldout"]},
  "open-public": {"after": ["freeze"]},
  "decision": {"after": ["open-public"], "paid": true},
  "commit-digests": {"after": ["decision"]},
  "open-private": {"after": ["commit-digests"]},
  "grading": {"after": ["open-private"], "paid": true},
  "G3": {"after": ["integrate-phase-a", "development", "grading"], "gate": "human or automatic"},
  "merge-main-1": {"after": ["G3"]},
  "prepare-packages": {"after": ["merge-main-1"]},
  "packages": {"after": ["prepare-packages"]},
  "integrate-phase-b": {"after": ["packages"]},
  "G4": {"after": ["integrate-phase-b"], "gate": "human or automatic"},
  "live-routing": {"after": ["G4"], "paid": true},
  "merge-main-2": {"after": ["live-routing"]},
  "final-package": {"after": ["merge-main-2"]},
  "G5": {"after": ["final-package"], "gate": "human"},
  "merge": {"after": ["G5"]}
}
```

- `dev-cases-1-2` and `heldout-cases-1-2` make two cases in parallel. `packages` stands for all chosen packages in parallel.
- `decision` is writing and reading; `grading` is grading and pair judgement.
- In `stepwise` mode the maintainer takes part in `commit-heldout`, `open-public` and `open-private` (section 7), and all gates are human.
- Reviews belong to each lane and to both integration tasks; these are done only after their review.

**Tasks left out by evaluation level**

| Level | Left out |
|---|---|
| `development` | `heldout-cases-1-2`, `check-heldout-1-2`, `heldout-case-3`, `check-heldout-3`, `commit-heldout`, `freeze`, `open-public`, `decision`, `commit-digests`, `open-private`, `grading` |
| `none` | the same, and `interfaces`, `runner`, `scorer`, `dev-cases-1-2`, `check-dev-1-2`, `dev-case-3`, `check-dev-3`, `dry-run`, `G1`, `pilot`, `G2`, `development` |

`G4` and `live-routing` are left out only if the maintainer waives the run.

## 11. Job template

Tested with a stand-in for `RUNNER`, but not yet on a real Slurm system: normal end, held, no local disk, second start, eight starts at once, missing folder, a stray child process, and the warning signal. Replace the values in angle brackets when you write the script. An attempt name contains its number, for example `H1__new__r2__try1`.

`RUNNER check` tests usage window, credential and sandbox and prints the reason and the time to try again as JSON. `RUNNER run` moves its results to shared storage and empties the local folder.

```bash
#!/bin/bash
#SBATCH --partition=<site.json> --account=<site.json>
#SBATCH --time=<session limit + 15 min> --cpus-per-task=<n> --mem=<from pilot>
#SBATCH --array=<first>-<last>%<throttle> --output=<work folder>/logs/%A_%a.log
#SBATCH --export=NONE
#SBATCH --no-requeue
#SBATCH --signal=B:TERM@300
set -uo pipefail; umask 077
export HOME=<home> PATH=<python folder>:/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1
WORK=<work folder> WAVE=<file with one attempt per line> LOCAL_ROOT=/var/tmp RUNNER=<program>
NAME=$(sed -n "$((SLURM_ARRAY_TASK_ID+1))p" "$WAVE"); [ -n "$NAME" ] || exit 2
RUN="$WORK/runs/$NAME"; [ -d "$WORK/runs" ] || { echo "no folder for runs"; exit 4; }
"$RUNNER" check "$RUN" > "$RUN.held-$SLURM_JOB_ID.json" || { echo "held: no session started, no attempt used"; exit 5; }
rm -f -- "$RUN.held-$SLURM_JOB_ID.json"
LOCAL=$(mktemp -d "$LOCAL_ROOT/tr-$SLURM_JOB_ID-XXXXXX") || { echo '{"reason": "no local disk"}' > "$RUN.held-$SLURM_JOB_ID.json"; exit 5; }
if ! err=$(mkdir "$RUN.started" 2>&1); then
  rmdir -- "$LOCAL"
  [ -d "$RUN.started" ] && { echo "this attempt was started before: nothing done"; exit 3; }
  echo "$err"; exit 4
fi
echo "$SLURM_JOB_ID $(hostname) $(date -u +%FT%TZ)" > "$RUN.started/job"
setsid "$RUNNER" run "$RUN" "$LOCAL" & pid=$!
trap 'kill -TERM -- -$pid 2>/dev/null' TERM INT
wait $pid; rc=$?
while kill -0 $pid 2>/dev/null; do wait $pid; rc=$?; done
for i in $(seq 60); do kill -0 -- -$pid 2>/dev/null || break; sleep 1; done; kill -KILL -- -$pid 2>/dev/null
rmdir -- "$LOCAL" 2>/dev/null || echo "local folder kept: $LOCAL"
printf '{"exit": %d, "end": "%s"}\n' "$rc" "$(date -u +%FT%TZ)" > "$RUN.started/end.new"
mv "$RUN.started/end.new" "$RUN.started/end.json"
exit $rc
```

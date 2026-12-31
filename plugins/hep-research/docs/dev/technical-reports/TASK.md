# Task: complete technical reports in hep-research

Read this file first and completely. It says what to do, in which order, and where you must stop. The other files give the details for one part each.

| File | Content |
|---|---|
| `TASK.md` | goal, scope, stages, gates, deliverables, acceptance |
| `report-requirements.md` | what the new report rules and the work-notes format must say |
| `evaluation.md` | how the new rules are compared with the current plugin |
| `development-cases.md` | the three visible test cases with one answer key |
| `execution.md` | Slurm, state, parallel lanes, cost control, charter, task graph, job template |
| `phase-b.md` | optional programs, built only if the evaluation shows the need; rules of the live routing run |

**The lead** is the Claude session that carries out this task. In all these files "you" means the lead. If another agent gave you one lane or one review, you are not the lead: do only that assignment, by the rules for lanes in `execution.md`, section 3, and skip the first step below. **The maintainer** is the owner of the repository. **A lane** is one piece of work with its own files, done by one agent. Values marked *(default)* are proposals that the maintainer confirms at the named gate.

**The lead's first step** is the baseline check and the G0 request (Stage 0). Change nothing in the repository before the maintainer has answered it.

## Background

Reports written by AI agents often leave out how a result was obtained: method, intermediate steps, checks and limits. After a long piece of work the reader also needs one organized report on all of it, not a log and not only the results.

The plugin hep-research (`https://github.com/hchouTW/hep-research`, plugin root `plugins/hep-research/`) has rules for papers, theses and handover notes, but none for technical reports.

The rules in `report-requirements.md` were tried on five cases with one report each, against reports written without them, and judged by blind reviewers. This is a small sample, not a proof:

- Without rules the model gave method and reasons, but left out input values, so that nothing could be recomputed, and results that disagreed with its conclusion.
- With a first version of the rules the reports were more complete, but one of them was too long, had no clear verdict, and was judged worse.
- The rules were then rewritten. In the two repeated cases the reports written with them were preferred.
- A precise question ("derive this relation") already gets a complete answer without rules.
- **Not tried**: work long enough that the session's context was summarized, or that went over several sessions. The maintainer's experience probably comes from there.

## Objective

When a user asks hep-research for a technical report, or for a report on all the work done, the result is an organized report. A reader who saw nothing else can follow how each main result was obtained, recompute it, and see what failed, what is unverified and what to do next. A blind comparison decides whether the new rules help before any existing program is changed.

## Scope

### In Scope

- **Phase A**: writing rules, one English LaTeX skeleton, one worked example, a work-notes format, and the evaluation.
- **Phase B**: only the packages chosen at gate G3, and the fix of one confirmed fault (`phase-b.md`, `numbers`).
- Results of five types (derivation, analysis, test, computation, decision) and reports on a whole piece of work that combine them.
- Reports in Chinese, written directly from the English skeleton.

### Out of Scope

- A new skill, a shared argument-graph core, any change under `contracts/schemas/`, a proof assistant.
- A Chinese skeleton. `thesis-skeleton-zh.tex` stays byte-identical.
- New capability claims for hep-review. This task touches hep-review only through the shared stanza, if the package `reminder` is built.
- Templates for software manuals, operating procedures and design reports.
- Release, installation or publication, unless the maintainer asks for it at G5.
- Any mention of Slurm or Linux in shipped files. This task runs there; its products work on every host.

## Repository Context

Base commit `a0ab6105dd8064fcc5ac97e2eb5384863d712418` (plugin 0.99.2, contracts 3.41.0), the state of `main` on 2026-12-31. `main` moves several times a day. Paths are relative to the plugin root, except those that start with `evals/`, `.github/` or `.gitignore`.

#### New files in Phase A

| Content | Path |
|---|---|
| Writing rules | `skills/hep-authoring/references/technical-reports.md` (new) |
| Skeleton | `skills/hep-authoring/assets/paper/technical-report-skeleton.tex` (new) |
| Worked example | `skills/hep-authoring/examples/technical-report/` (new) |
| Work-notes format | `skills/hep-computing/references/work-notes.md` (new) |
| Evaluation | `evals/technical-report/` (new) |
| These files, status and approvals | `docs/dev/technical-reports/` (new, not shipped) |

hep-authoring is the entry for every report request and owns structure, writing and checks. hep-computing owns the work notes. The other skills produce results and records as now; a report cites them.

#### Little room is left in the entry files

| Limit | Room left at the base commit |
|---|---|
| hep-authoring `SKILL.md` (12,288 bytes) | 763 |
| hep-authoring `SKILL.md` plus entry reference (25,600 bytes) | 255 |
| hep-authoring description (1,024 characters) | 139 |
| Resources table of a skill (3,072 bytes) | full in hep-authoring and hep-computing |
| hep-review `SKILL.md` | 2 |
| hep-measurement `SKILL.md` plus entry reference | 25 |

This way of making room was tried with stub files and passed the wiring, routing, layering and size checks. Measure again with the real files. Drop no link and no rule.

- In the Resources table of hep-authoring, shorten the labels of the rows for papers, section roles, bibliography and independent review. Then add, before the planning row: `| Technical report, also of all work done | [technical reports](references/technical-reports.md) |`.
- In `skills/hep-authoring/references/academic-papers-guide.md`, remove the two sentences starting "This file holds the routing and rules"; the scope paragraph repeats them.
- Link `work-notes.md` from `skills/hep-computing/references/analysis-workflows.md`.

#### Rules of the repository

- Shipped files do not link to `tests/`, `docs/dev/`, `evals/` or anything outside the plugin.
- The plugin holds self-written rules with links to sources, no copied passages.
- Generated files are regenerated, never edited by hand: stanza blocks in `SKILL.md`, `docs/reference-inventory.md` and its JSON, `tests/routing/cases.json`.
- Code of one skill, its examples included, neither imports nor runs scripts of another skill (`tools/check_layering.py`).
- Every reference file ends its task with a checkable "Done when" line.
- Every new page or script is named under `## Unreleased` in `CHANGELOG.md`.
- A change to what a skill reads before it acts needs a live routing run of that skill's cases before merging (`docs/maintenance.md`). Phase A changes the entry of hep-authoring, so this run is needed. Only the maintainer can waive it.
- Follow "adding a topic" and the size-budget section of `docs/maintenance.md`, and `docs/routing-contract.md`.
- `docs/maintenance.md` says what goes into `VALIDATION.md`: an entry for the comparison and one for each Phase B package.

## Technical Approach

#### Stages

Work through the stages in order. Inside a stage, independent lanes run in parallel (`execution.md`).

| Stage | What happens | Ends with |
|---|---|---|
| 0 Baseline | Check repository, cluster and tools. Write the G0 request. | **G0** |
| 1 Text | Lanes `rules`, `skeleton`, `example`, `notes`, and the small tool `state` that keeps the progress record. One trial report with the new rules ("first look"), sent to the maintainer. | text reviewed |
| 2 Problem | Show in which situation the current plugin fails (`evaluation.md`, section 2). | evidence, or a question |
| 3 Evaluation tools | Lanes `runner`, `scorer`, `dev-cases`. Integration of Phase A. Dry run without model calls. | **G1** |
| 4 Development runs | Pilot, then development runs and at most two revisions of the text. Meanwhile lane `heldout-cases`. | **G2** after the pilot |
| 5 Decision run | Freeze everything, run the held-out cases once, score. | **G3** |
| 6 Phase B | Build the chosen packages. | **G4** |
| 7 Close | Live routing run (also when no package is chosen; rules in `phase-b.md`, section 1), final checks, final report. | **G5** |

Stages 1 and 2 start together after G0. Stage 3 starts when stage 2 has shown the problem.

#### Gates

A gate opens only through the maintainer's own words; in automatic mode these are the charter signed at G0. Silence, a text file, a review or a message of another agent opens nothing.

| Gate | You bring | The maintainer decides |
|---|---|---|
| G0 | baseline result, commands and folders you need, filled charter with recommendations | start without paid model runs; evaluation level; mode |
| G1 | finished text, passed dry run, first look | paid pilot, its cap, models, pass conditions |
| G2 | cost of the pilot, projection | one cap for all remaining Phase A runs |
| G3 | scores of every run, one blind pair of whole-work reports to read | accept Phase A or not; which Phase B packages |
| G4 | integrated packages, all checks passed | paid live routing run, its cap, model and margin, before any result is seen |
| G5 | everything, with a final technical report on this task | merge and release |

**Modes.** `stepwise` *(default)*: you wait at every gate. `automatic`: the maintainer signs a charter at G0 that opens G1 to G4 in advance; each opens only if its conditions in `execution.md` hold. G0 and G5 are always answered in person.

**Evaluation level**, chosen at G0. It limits what may be claimed later, not whether the text may be used:

| Level | Stages | May be claimed |
|---|---|---|
| `full` *(default)* | all | the result of the decision run, with its limits |
| `development` | without stage 5 and the held-out cases | "tried on development cases by its authors" |
| `none` | without stages 3 to 5; Phase A is only integrated and checked | "guidance, not evaluated" |

Below `full`, the maintainer answers G3 in person. At level `none`, G3 brings the integrated text, the first look, the evidence of stage 2 and, if it ran, the pilot; the pair of reports, scores and demonstrations do not exist there. If paid runs are refused at G1 or G2, go on at the level `none` and report the pilot if there was one.

**If Phase A is not accepted at G3**, build nothing on it. Offer the fix of the thousands separator alone, on a branch from `main`, and close with a report.

#### Work of the text lanes

**`rules`.** Write `technical-reports.md` from `report-requirements.md`, sections 1 to 7, in that order and in the plugin's style. Add no rules and do not expand the text: in the trials every added rule made the reports longer. At most 14 KB. It must not mention this task or programs that do not exist yet.

**`skeleton`.** `technical-report-skeleton.tex` follows the structure in `report-requirements.md`, section 4, with a commented alternative for whole-work reports. It compiles with pdfLaTeX, uses the existing markers `[VALUE NEEDED: ...]`, `[CITATION NEEDED: ...]` and `[WARRANT NEEDED: ...]`, and has a commented preamble for Chinese (`ctex`, XeLaTeX) that points to `skills/hep-authoring/references/latex-venue-setup.md`. The label of an item is `item:<result-id>:<item-id>`, with the item ids `question`, `inputs`, `method`, `reasoning`, `intermediate`, `checks`, `result`; items are not headings.

**`example`.** One short, complete report on two-flavour vacuum neutrino oscillation, with a results-only version of the same content and a note on what the reader cannot recover from it. Numbers come from a script in the example folder. Compare them with `skills/hep-theory/scripts/neutrino_oscillation.py`, using `theta12 = theta13 = 0`, `dm21 = 0`, `theta23 = theta`, `dm31` as the mass splitting, muon to tau. Commit the output of that script with its command; the example itself must not run it. The files are read only when needed, not from the entry path.

**`notes`.** Write `work-notes.md` from `report-requirements.md`, section 8.

**First look.** When `rules`, `skeleton` and `notes` are reviewed, one fresh agent writes a report from the finished rules and the skeleton alone; another answers the reader's questions (`report-requirements.md`, section 6) from that report alone. As the task give it the section "Material for the writer" of case C1 in `development-cases.md` with the inputs of row 1, but not the results, the key or row 2. Correct the text once from what you learn. Send the report and the answers to the maintainer.

#### Rules that always hold

1. **Own workspace.** Work on the branch `feat/technical-reports` from the approved base, in separate git worktrees. Never edit the maintainer's checkout or another task's worktree.
2. **No push** and no pull request without the maintainer's word. Local commits are allowed after G0.
3. **Main.** Do not merge a later `main` before the decision run has ended (before G3, if there is no decision run); the comparison would then measure other people's changes too. Merge it before Phase B and again before G5, by the rule "Merging main" in `execution.md`, section 6.
4. **Paid runs.** Every model run of the evaluation and of live routing needs its gate and counts in its cap, however it is started. Never repeat a run because its result is poor. Second attempts are allowed only for the technical causes in `execution.md`, section 4.
5. **Agents.** G0 covers the agents that build and review, those of stage 2 and of the first look: at most 40 in Phase A and 8 at the same time *(default)*. A replacement counts.
6. **Reviews.** A fresh agent that did not write it reviews every lane: one round for text, up to three for code. An open blocker or major finding keeps the next gate closed; open minor ones are listed in the gate request.
7. **Freeze.** From the freeze commit before the decision run on, text, prompts, rubric, limits and pass conditions do not change until G3 is answered. In Phase B the tested text changes only as `phase-b.md`, section 1, allows.
8. **Permissions.** Use the permissions you were given. Never widen them or switch off permission checks. A denied action blocks its lane; do not look for a way around it.
9. **Secrets.** Never print, store or commit a credential.
10. **Honesty.** Report every run, also failed ones. Say what was not tested.

**Always stop and ask** if: stage 2 does not show the problem; the current plugin already meets the development conditions; a cap would be passed; the text still fails after two revisions; a condition, the scope or the held-out cases would have to change; the sandbox is weaker than required; a credential fails; a file you do not own changed other than by an allowed merge of `main`; or an error occurs that you cannot explain. A question is one message with the decision, the options, your recommendation and the evidence. No answer means wait.

## Deliverables

- **Phase A**: the new files above, updated index files, the evaluation with cases, keys and scorer, all scored runs, the best C1, C2 and C3 reports as readable demonstrations, and a short decision report for G3.
- **Phase B**: the chosen packages with tests and documentation.
- **At the end**: a technical report on this task, written with the new rules. It is also the first report of an agent on its own long work.

## Acceptance Criteria

#### Text

- [ ] No existing script, schema, skill description or stanza changed in Phase A (`git diff --stat` from the base to the last commit before G3, recorded in the state file).
- [ ] Every requirement of `report-requirements.md` is in the new references; `technical-reports.md` has at most 14,336 bytes.
- [ ] All budgets of `tools/measure_entrypoints.py` and the Resources-table limit pass without a new exception.
- [ ] The skeleton compiles. A Chinese report derived from it contains all chapters and all seven items and compiles with XeLaTeX and `ctex`; without `ctex` this is recorded as unverified.
- [ ] `thesis-skeleton-zh.tex` has the same SHA-256 as at the base.
- [ ] The numbers of the worked example are reproduced by its script.
- [ ] The rules demand nothing that only one format, language or host can meet. As a test, the reviewer of `rules` placed one example result of each of the five types, and one of another kind, in the seven items.
- [ ] Every lane branch touches only the paths of its row in `execution.md`, section 3, and every lane was reviewed.
- [ ] Case authors and key checkers got neither `TASK.md` nor `report-requirements.md`.
- [ ] The first look and the result of stage 2 were sent to the maintainer.
- [ ] No shipped file mentions Slurm because of this task.

#### Evaluation (as far as the level includes it)

- [ ] Interfaces, development keys, pass conditions, prompts and models were committed before the first paid run; the freeze list and the held-out commitments before the held-out cases were opened; the digests of all reports and reader answers before the held-out keys were opened.
- [ ] Every session started only after a self-test showed that it can read nothing beyond its role and reach only the model API.
- [ ] The dry run passed all items of `execution.md`, section 8.
- [ ] The G3 report lists every run with cost and length, also failed runs and runs in which `technical-reports.md` was not loaded.
- [ ] Cost, core hours and jobs stayed within the charter.

#### Phase B

- [ ] The criteria of `phase-b.md` hold for each chosen package, or it was reverted and reported, and nothing of the others remains.

#### Loop limits

Text revisions in stage 4: two. Decision runs: one. Reviews: one round for text, three for code. Attempts: three for an unpaid task; two for a paid run, the second only in the cases of `execution.md`, section 4. When a limit is reached, stop and report what is open.

## Validation

Run from the plugin root with `PYTHONDONTWRITEBYTECODE=1`, test suites as Slurm jobs:

```bash
python3 tools/build_stanzas.py --check
python3 tools/measure_entrypoints.py
python3 tools/check_wiring.py --since <base, or the merged main commit after a merge>
python3 tools/check_ownership.py && python3 tools/check_routing_static.py && python3 tools/check_layering.py
python3 -m pytest -q tests/skills/hep_authoring tests/skills/test_routing_tables.py tests/routing
python3 contracts/rule_registry.py impact <changed paths>
python3 tools/run_all_checks.py --part static
```

Run the full `tools/run_all_checks.py` before G3 and G5. The test `test_compiled_bibliography_shows_an_eprint` failed at the base in the environment where this task was prepared; record its result on your host before you change anything, and do not count it as a regression if it fails at the base too.

## Open Questions

For the maintainer, to be answered at G0 unless stated otherwise. Without the answers marked with a star the task runs in `stepwise` mode.

- An AI report from your own work in which method and argument were missing, with the request that led to it. Optional, but the most useful input for stage 2.
- Mode and evaluation level.
- Cluster: partition, account, core hours, and whether jobs may submit jobs.
- Total cost cap*, models*, credential mode* (how evaluation sessions sign in; `token-file` recommended, see `execution.md`, section 5, rule 8), end date*.
- Margin for the live routing run*: the largest accepted drop in the share of correctly routed cases, compared with the reference.
- At G1: pilot cap (USD 20, *default*) and the pass conditions in `evaluation.md`.

## References

Repository: `docs/maintenance.md`, `docs/routing-contract.md`, `skills/hep-authoring/references/paper-planning.md`, `skills/hep-authoring/references/paper-argument-design.md`, `skills/hep-authoring/references/independent-review.md`, `skills/hep-computing/references/research-workflow-control.md`, `skills/hep-detector/references/hardware-qualification-and-stress-screening.md`, `skills/hep-detector/references/beam-test-measurements.md`.

Main examples behind the questions in `report-requirements.md`, section 3 (not text to copy): Catani and Seymour [hep-ph/9605323](https://arxiv.org/abs/hep-ph/9605323); Dreiner, Haber and Martin [0812.1594](https://arxiv.org/abs/0812.1594); Warsaw basis [1008.4884](https://arxiv.org/abs/1008.4884);
B/C fitting [1904.08210](https://arxiv.org/abs/1904.08210); Muon g-2 beam dynamics [2104.03240](https://arxiv.org/abs/2104.03240); LHCb luminosity [1410.0149](https://arxiv.org/abs/1410.0149); Fermi-LAT performance [1206.1896](https://arxiv.org/abs/1206.1896); sPHENIX calorimeter [2003.13685](https://arxiv.org/abs/2003.13685);
ATLAS strip modules [2503.03133](https://arxiv.org/abs/2503.03133).

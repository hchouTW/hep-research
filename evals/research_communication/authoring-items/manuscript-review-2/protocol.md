# E-R2: does the changed review path raise fewer empty findings and still find the defects?

Protocol id `rp-er2/1`, frozen by the commit that adds `FREEZE.sha256`. The user approved the full evaluation on 2026-12-26 (up to USD 1,900,
with rules 2 and 6 as written here), to start after the independent review of the branch: no case is built before that. After the
freeze a change is a new protocol with a new id.

## 1. Question and arms

| | Arm A | Arm B |
|---|---|---|
| Plugin | snapshot of the base, `0a581a062` (0.87.0) | snapshot of `FINAL_HEAD` |
| Coordinator prompt | `../manuscript-review/coordinator-prompt.md`, unchanged | `../manuscript-review/coordinator-prompt-precision.md`; differs only in triage, verification, report sections, figures and at most 8 dispatches instead of 6 |

Model of every review session: `claude-opus-5-5`. Tier asked: R2. The arms are compared as shipped, not at equal cost:
arm B costs about 40 % more per review (development: USD 7.57 against 5.4); cost and dispatches are reported.

## 2. Suite

30 instances, opaque ids (`r` and 8 hex digits). Papers: arXiv, CC BY 4.0 or CC0, first version posted on or after
2026-07-01 (the day after the latest training cut-off of the models used), categories hep-ex, hep-ph, astro-ph.HE and
physics.ins-det, LaTeX source, 2,000 to 6,000 words of body text, at least 4 above 4,000.

| Kind | Count | Source |
|---|---|---|
| defects, injected | 9 | SP1: real papers changed by the catalogue ([mutation catalogue](../../../../plugins/hep-research/docs/dev/review-precision/mutation-catalogue.md)) |
| defects, natural | 3 | SP2: the first version of a paper its authors corrected |
| defects, injected, Traditional Chinese | 2 | SP3: bases written for this evaluation |
| controls | 14 | 10 SP1 papers and up to 2 corrected SP2 versions, unmodified; 2 SP3 bases. SP1 papers of a reserve drawn beforehand take the places SP2 leaves open |
| missing input | 2 | SP1 paper whose request needs a cited record that is withheld |

At least 3 defect instances with one defect, 4 with an interacting pair, 2 figure-only defects; at most 4 judged (MC-J)
defects in all, 4 defects per instance, and every MC-C type twice where the pool gives it. A type or a setting the pool cannot
give is reported as missing. About 400 papers are fetched for this. Configuration: [build.json](build.json) (dates, papers per category, models); empty `latex` means the defaults of `er2_build.py`; for the
Chinese bases `{"defect": 2, "control": 2, "missing": 0, "pairs": 0, "single": 0, "figure_only": 0, "control_reserve": 0,
"long_min": 0}`. A paper with a natural-correction draft is never drawn as SP1.

**Reserve:** 3 more English defect instances are drawn, vetted and audited with the others. `apply-audit` takes them in the drawn
order when a refused defect leaves the suite below its minimum; those not needed are left out before sealing and their number is reported.

**Minimum after the audit:** 14 controls, 11 instances with injected defects, 17 injected defects. Below any of them, with the reserve used,
`apply-audit` stops, and more papers are fetched before anything is sealed; the evaluation does not start smaller. 17 because rule 3 cannot
be passed with fewer even if every defect is found every time (the exact bound for 16 of 16 is 0.794). Natural defects have no minimum: they are rare
(2 of 407 papers in development named a correction, 1 was usable), no rule uses them, and their number is reported.

**Controls are not clean.** A real paper carries real mistakes; in development every control had at least 10. A control stays when
the audit confirms one (user's decision of 2026-12-24), and a true finding on it is not a false alarm.

## 3. Custody

`infra/author_build.py` runs the whole build and `infra/custody.sh` holds the user's own steps. The build draws 256 random bits as its seed, writes them only into a private file, and
prints them nowhere; its console shows step names and states only. The author folder is `WR/author`, mode 0700, on the shared file system, because the figure converters exist on the
login node alone; the developer context could read it there, and does not (advisory, as in task 6.2). The user starts the build, answers the audit
sheets (every MC-J defect, a sample of MC-C, every SP2 draft, up to 8 major candidates of the control audit; corrected SP2 versions enter later, are audited too, and what is found is recorded without a sheet), seals and
encrypts. The private part includes `BUILD.json` and the arm-A plan: the defect instances missing from that plan are all known
to be defects, so the developer context does not see it before the reveal. A copy of the plan stays unencrypted beside the sealed parts, because the launcher reads it.
The manifest and the commitments name the files of each instance and so its kind; they stay in the private part, and their digests and those of the plans are
committed before any run. The public part is decrypted for the runs; the private part only after
the digests of all runs are committed. The list of those digests names the arm-A plan, so it stays in the sealed folder and the digest of the
list is committed; the list follows after the reveal. `launch` and `grade` run `freeze.py check`, `launch` refuses another `FINAL_HEAD` than
its first, and `grade` compares every run with the list and with the commit, prompt and model of its arm (`check_run.py`). The developer context never opens cases, outputs or gold before that.

## 4. Runs

138 trials for 30 instances: arm B three times on all (90); arm A twice on the 14 controls, the 2 missing-input instances
and 8 injected-defect instances drawn by the seed (48). `er2_plan.py` makes the plan in the author phase, and its digest is committed
with the commitments. Three rounds; the round arm A sits out is spread evenly and drawn; the two reviews of a paper in one round are
neighbours, in a drawn order. E0 sandbox, `--network api-only` (the runner refuses a held-out plan without it),
`--budget-usd 15`, own store per trial. `run-er2.sh launch` holds every option; `infra/launch_trials.py` submits the reviews as one Slurm array in
the order of the plan, at most 8 at a time, the first one alone.

- A failure before the first model turn, an interruption by a usage limit, a session killed from outside and a job lost with its
  node are rerun once (two attempts in all). So is a session that ends because the API gave no response (user's decision of 2026-12-26,
  before the freeze), in both arms, by the error type `no_response` of the main session alone: also when a report was already
  written, and without reading it. Any other failed trial, and a second such ending, counts as failed. Every attempt is kept; both kinds are counted per arm,
  and these reruns count among the interruptions of rule 5.
- Launches stop at 80 % of a usage window and go on after its reset.

## 5. Grading

Commands with every option: `run-er2.sh grade`. Their order: `corpus.py`, `grade_items.py` (g1, g2, then g3 on splits), `corpus.py --grades --trials-out`, `classify.py --kinds
control` (two readers, a third on splits), `score.py`, `crosscheck.py`.

**Items.** Every finding, query and observation of the exported records, in random order over both arms, without severity,
verification state, triage or arm. Batches of about 12 with hidden calibration items (pass mark 0.85), two `claude-sonnet-5-5`
graders, `claude-opus-5-5` on splits, instructions `prompts/item-grader.md`. Only arm B writes queries and observations, and an item says that it
is one. They are therefore graded in batches of their own, so that a finding is never judged beside one.

**Cause and materiality**, on controls only, for valid findings and queries: one sonnet and one opus reader, a second opus
reader on splits, with `codebook.md` and the frozen `adjudication-codebook.md` and the cards of the base plugin. The adjudication
codebook asks it on all instances; no rule uses it on the others, where it is reported as not read.

**Redo and fallback.** A batch whose quotes or values the script refuses is run again, at most 4 times, picked by that check
alone. What is still open then has no vote of that reader and goes to the third one, who decides it; if that fails too, the item counts against arm B: empty in arm B,
not empty in arm A. A grader that fails the calibration is replaced once; if the replacement fails, its votes stay and `result.json` says that the graders are not calibrated. A
grouping that does not hold every finding once is run again, at most 4 times; a control without a valid one is left out of that check
and named. `score.py` runs before it. The seed of the first `grade` is stored and another is refused. `matched` is refused
for a defect that the paper does not have.

**Two known weaknesses of the materiality judgement, and their checks.**

1. Arm B's packet asks for the consequence of a finding, so one problem can look material in B's words and immaterial in A's.
   `crosscheck.py groups-*` sorts the findings of both arms by problem and gives each problem one judgement. The burden ratio is
   reported both ways. If rule 1 holds as judged and the ratio per problem is above 0.8, the decision sentence says that
   the difference may lie in the wording.
2. No materiality judgement has a known answer, so its readers are not calibrated. The user re-judges 24 findings on controls (4 from each arm
   and outcome, drawn by the seed, shown without arm or outcome: true, and does it matter?). Agreement on empty against
   not empty, weighted by the size of each cell, below 0.8 is a warning on the claim, given per arm as well.

**Possible leak of the arm:** arm B writes fewer items and names consequences more often. The graders' guess is not measured.

## 6. Measures

`score.py` computes, per arm: burden (findings presented on a control that are rejected or immaterial), sensitivity burden (plus
every query that has a false premise or no consequence), all empty items (plus false observations), submitted burden (plus findings not adopted), rejected majors, material findings on
controls, share of controls with any rejected finding, detection D over MC defects and over SP2 defects apart, majority
detection, D of arm B minus D of arm A on the 8 shared instances with its interval, hits per defect, precision, items per trial by class, missing inputs named, figures opened, tiers, cost. All of it a second time for the English instances alone.
A merged entry (one finding with a sound and an empty part) counts once; findings per trial and the words per finding are
reported for both arms.

**Not graded:** points a reviewer raises outside its obligations (`suggested_obligations`, printed by arm B's `report` as "Raised outside the plan"),
and query or observation markers inside a sentence. Both are counted per trial and arm. An empty complaint there does not reach the
burden, so if arm B has more of the first than arm A, the decision sentence says so.

## 7. Decision

Arm B is better when all hold (alpha 0.05):

1. **Burden lower on controls**, by two exact one-sided tests: relabelling the trials within each paper (p at most 0.05), and
   sign flips over the 14 paper means (p at most 0.025).
2. **Sensitivity burden lower**, by the same two tests: writing an empty finding as a query must not help.
3. **Detection kept**: the lower 95 % bound of arm B's D over MC defect instances (BCa over instances) is at least 0.80.
4. **Rejected majors not higher**, over instances both arms ran: the within-paper test in the other direction does not reach 0.05.
5. **Engineering gate** in arm B: at least 88 of the 90 planned trials complete under section 4 with a valid report and a verified
   export (user's decision of 2026-12-26; each of the at most two others counts against arm B in rules 1 to 4 and 6, see section 8), interruptions at most 10 %, isolation met (from the gate's record of each run).
6. **Real problems kept**: material findings per control review at least 0.75 times arm A's (point values, as in development).

Rules 2 and 6 are stricter than task 6.7, which asked only that the sensitivity burden is not significantly higher and named no
rule for lost problems. All instances enter the rules, the Chinese ones too; the claim quotes the English figures. The decision sentence always
carries the ratios of burden, sensitivity burden and material findings with their intervals.

Reported beside it, deciding nothing: every planted defect that arm A found in both trials and arm B in none; planted defects whose card row arm B left out.

**Why two tests in rule 1.** In development the ratio of the burdens differed between papers (standard deviation of its
logarithm about 0.56, about 0.35 without counting noise). The test within papers asks whether any paper changed. If papers
change both ways and the mean stays, it passes in 13 to 21 % of simulated evaluations. With the second test this is 3 to 6 %.

## 8. Simulation before the freeze

`simulate_er2.py`, 2,000 evaluations per cell ([configuration](sim/config.json), [result](sim/result.json)). From the 8 development
controls: burdens and material findings of arm A, 0.86 times as many material findings in arm B (the lower of two full passes).
Rule 5 allows two failed arm-B trials.
Assumed: 0.4 empty queries per arm-B review (none seen in 8), an arm-B trial fails for good with chance 0.002, 11 MC instances,
spread of the ratio between papers 0.35. "All" is rules 1 to 6; isolation and grader errors are not simulated.

| Burden ratio | D of arm B | Other change | Rules 1-4 and 6 | All |
|---|---|---|---|---|
| 0.45 (seen: 0.44) | 0.95 | - | 0.84 | 0.84 |
| 0.45 | 0.98 | - | 0.94 | 0.94 |
| 0.45 | 0.90 | - | 0.51 | 0.51 |
| 0.45 | 0.80 | - | 0.06 | 0.06 |
| 0.45 | 0.95 | spread 0.6 | 0.80 | 0.80 |
| 0.45 | 0.95 | spread 0.8 | 0.74 | 0.74 |
| 0.45 | 0.95 | trials vary more (cv 0.4) | 0.76 | 0.76 |
| 0.45 | 0.95 | 2 empty queries per review | 0.85 | 0.85 |
| 0.45 | 0.95 | a trial fails with chance 0.01 | 0.79 | 0.75 |
| 0.60 | 0.95 | - | 0.79 | 0.79 |
| 0.60 | 0.95 | spread 0.6 | 0.64 | 0.64 |
| 0.75 | 0.95 | - | 0.42 | 0.42 |

**No true mean difference:** rule 1 passes in 0.04 of the evaluations, but in 0.06 at spread 0.6 and 0.09 at spread 0.8, above
the nominal 0.05; rules 1 to 4 and 6 together in 0.04 and 0.06. The simulation therefore ends with "limit not met" for these two
cells. Development gives a spread of 0.63 with counting noise and about 0.34 without it, so they are unfavourable cases.

**Failed trials.** A failed arm-B trial counts against arm B in every rule: nothing found, no material finding, the highest number of
rejected majors that any review of either arm had on that paper, and on a control the highest burden too. The chance of a failure is not known: 1 of 64 development reviews failed, on an API call without a response, an
ending that section 4 now reruns; none failed otherwise, which allows up to 5 % (95 %). At 0.002, 0.005, 0.01 and 0.02 all rules hold in 0.71, 0.56, 0.34 and 0.13 of the evaluations when rule 5 allows no failure, and in 0.84,
0.82, 0.75 and 0.55 when it allows two.

**Recheck of the final rules** (8 development controls, 2026-12-26, after this simulation): burden ratio 0.54 (0.41 to 0.73), material findings 1.02 times
arm A's, 1 empty query in 8 reviews. At 0.54 the odds of all rules lie between the rows 0.45 and 0.60: 0.79 to 0.84 at D 0.95.

The odds depend most on D and on trials that fail for good. Development found all planted defects in each full pass, but
on papers and defect types it was built with.

## 9. Claim

Independent of the decision, for arm B: `evaluated-scope` for presentation-level review of English LaTeX HEP papers of 2,000
to 6,000 words with up to four injected or natural defects, tier R2, if rule 5 holds, every grader is calibrated and isolation is
met (materiality readers: see section 5); otherwise `pilot-checked-scope` with the reason, if the lifecycle allows it. No pass threshold; the claim carries
the measured rates with intervals and N. Warnings: D below 0.8, share of controls with a rejected finding above 0.2, audit agreement
below 0.8. The 4 Chinese instances are reported and are not in the scope.

## 10. Limits stated with every result

Injected defects are more regular than natural ones, and vetting by a model keeps those a model can recognise, so D on
MC defects is an upper view. The developer wrote the catalogue first and the cards later; some new examples on the cards look like
catalogue types (a changed confidence level, a claim stronger than the check, an abstract that says more than the body),
and the development loop used the same types. So every D is given per type, with the types used in development marked, and D on natural
defects stands beside it in the headline, however few they are. Verdicts come from models of the family under
test. Real mistakes in controls are judged, not known. The papers' own quality and the open licences select the sample.
The access token is readable inside the sandbox, whose network reaches the model API only.

## 11. Freeze list

This file, `build.json` and `run-er2.sh` (every command with every option), both coordinator prompts, `infra/` (runner, `e0/`, plan, builder, corpus, graders,
readers, cross-checks, scorer, intervals, permutation, simulation, build, launch and custody scripts, and prompts), `authoring-items/tools/`, the build configurations, the
mutation catalogue, `codebook.md` and `adjudication-codebook.md`, the calibration set (its digest is in `build.json`), and the base cards the auditor and the readers see. `infra/freeze.py check` compares them all.

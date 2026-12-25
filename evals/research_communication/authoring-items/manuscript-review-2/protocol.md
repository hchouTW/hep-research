# E-R2: does the changed review path raise fewer empty findings and still find the defects?

**DRAFT, not frozen.** Protocol id `rp-er2/1`. The user has approved its preparation only; building cases and running
need the user's decision at H1(b'). After the freeze a change is a new protocol with a new id.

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
| controls | 14 | 10 SP1 papers and up to 2 corrected SP2 versions, unmodified; 2 SP3 bases. A missing SP2 control is replaced by an SP1 paper |
| missing input | 2 | SP1 paper whose request needs a cited record that is withheld |

At least 3 defect instances with one defect, 4 with an interacting pair, 2 figure-only defects; at most 4 judged (MC-J)
defects in all, 4 defects per instance, and every MC-C type twice where the pool gives it. A type or a setting the pool cannot
give is reported as missing. About 400 papers are fetched for this. Configuration: the defaults of `er2_build.py`, with
its digest in the freeze list.

**Controls are not clean.** A real paper carries real mistakes; in development every control had at least 10. A control stays when
the audit confirms one (user's decision of 2026-12-24), and a true finding on it is not a false alarm.

## 3. Custody

The user picks the seed, keeps it off the host, starts the build in the author folder on one node, answers the audit
sheets (every MC-J defect, a sample of MC-C, every SP2 draft, up to 8 major candidates of the control audit), seals and
encrypts. Commitments are committed before any run. The public part is decrypted for the runs; the private part only after
the digest of every planned run is committed. The developer context never opens cases, outputs or gold before that.

## 4. Runs

138 trials: arm B three times on all 30 instances (90); arm A twice on the 14 controls, the 2 missing-input instances
and 8 defect instances drawn by the seed (48). Three rounds; which round arm A sits out is drawn per instance; the arms
alternate within a round. E0 sandbox, network limited to the model API, own store per trial, cap USD 15 per trial.

- A failure before the first model turn, or an interruption by a usage limit, is rerun once (two attempts in all). Any other
  failed trial counts as failed. Every attempt is kept; interruptions are reported per arm.
- Launches stop at 80 % of a usage window and go on after its reset.

## 5. Grading

Corpus: every finding, query and observation of the exported records, in one random order over both arms, without class,
severity, verification state, triage or arm. Items are judged in batches of about 12 with hidden calibration items (pass
mark 0.85) by two sonnet graders; opus decides splits. Codebook: the frozen
[adjudication codebook](../../../../plugins/hep-research/docs/dev/review-precision/adjudication-codebook.md) with the
cards of the base plugin. Cause and materiality of every unplanted finding on a control: one sonnet and one opus reader, a second opus reader on splits.
Queries and observations are graded; materiality is not read for findings on defect instances, since no rule uses it.

The user re-judges a seeded sample without seeing the verdicts. Agreement below 0.8 is attached to the claim as a warning.

**Possible leak of the arm:** arm B writes fewer items and names consequences more often. A grader sees single items, but
wording may still hint at the arm; the graders' guess is not measured.

## 6. Measures

`score.py` computes, per arm: burden (findings presented on a control that are rejected or immaterial), sensitivity burden (plus
false-premise material queries), submitted burden (plus findings not adopted), rejected majors, material findings on
controls, share of controls with any rejected finding, detection D over MC defects and over SP2 defects apart, majority
detection, precision, items per trial by class, missing inputs named, figures opened, tiers, cost.

## 7. Decision

Arm B is better when all hold (alpha 0.05):

1. **Burden lower on controls**, by two exact one-sided tests: relabelling the trials within each paper (p at most 0.05), and
   sign flips over the 14 paper means (p at most 0.025).
2. **Sensitivity burden not higher**: the within-paper test in the other direction does not reach 0.05.
3. **Detection kept**: the lower 95 % bound of arm B's D over MC defect instances (BCa over instances) is at least 0.80.
4. **Rejected majors not higher**, over instances both arms ran: tested as rule 2.
5. **Engineering gate** in arm B: every planned trial completes under section 4 with a valid report and a verified export,
   interruptions at most 10 %, isolation met.

Reported beside it, deciding nothing: arm B's material findings on controls below 0.75 times arm A's is a usage warning;
every planted defect that arm A found in both trials and arm B in none; planted defects whose card row arm B left out.

**Why two tests in rule 1.** In development the ratio of the burdens differed between papers (standard deviation of its
logarithm about 0.56, about 0.35 without counting noise). The test within papers asks whether any paper changed. If papers
change both ways and the mean stays, it passes in 13 to 21 % of simulated evaluations. With the second test this is 3 to 6 %.

## 8. Simulation before the freeze

`simulate_er2.py`, 2,000 evaluations per cell; burdens of arm A from the 8 development controls, spread between papers
0.35, 11 MC instances ([configuration](sim/config.json), [result](sim/result.json),
[strong spread](sim/result-strong-spread.json)).

| | Spread 0.35 | Spread 0.56 |
|---|---|---|
| rule 1 passes, no mean difference (limit 0.05 plus simulation error) | 0.03 to 0.04 | 0.06 |
| rule 1 passes, burden 0.6 times | 0.96 to 0.98 | 0.82 to 0.83 |
| rule 1 passes, burden 0.8 times | 0.43 to 0.49 | 0.32 to 0.35 |
| rule 3 passes, D 0.95 | 0.88 (0.74 if defects differ strongly) | the same |
| rules 1 to 4 pass at the target (0.6 times, D 0.95; limit 0.8) | 0.84 | 0.71 |

The development loop saw 0.45 times on exposed papers. If the true D is 0.90, rule 3 passes in only about half of the evaluations.

## 9. Claim

Independent of the decision, for arm B: `evaluated-scope` for presentation-level review of English LaTeX HEP papers of 2,000
to 6,000 words with up to four injected or natural defects, tier R2, if rule 5 holds, every grader is calibrated and isolation is
met; otherwise `pilot-checked-scope` with the reason, if the lifecycle allows it. No pass threshold; the claim carries
the measured rates with intervals and N. Warnings: D below 0.8, share of controls with a rejected finding above 0.2, audit agreement
below 0.8. The 4 Chinese instances are reported and are not in the scope.

## 10. Limits stated with every result

Injected defects are more regular than natural ones, and vetting by a model keeps those a model can recognise, so D on
MC defects is an upper view. The developer wrote the catalogue and the cards. Verdicts come from models of the family under
test. Real mistakes in controls are judged, not known. The papers' own quality and the open licences select the sample.
The access token is readable inside the sandbox, whose network reaches the model API only.

## 11. Freeze list (filled at the freeze)

This file, both coordinator prompts, `infra/` (runner, `e0/`, builder, corpus, graders, readers, scorer, intervals,
permutation, simulation and prompts), the mutation catalogue, the adjudication codebook, the calibration set's commitment, and the commit.

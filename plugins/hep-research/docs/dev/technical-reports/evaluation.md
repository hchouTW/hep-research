# Evaluation

Question to answer: do reports written with the new plugin version explain and support their results better than reports written with the approved base version? "Base" and "new" below mean these two versions.

## 1. Roles

Every role is a different agent and sees only what is listed. C1 to C3 are the development cases, H1 to H3 the held-out cases (section 6).

| Role | Gets | Does |
|---|---|---|
| Writer | plugin copy (base or new), case material, prompt | writes one report |
| Reader | the report, `reader.json` (the main results as one-line questions, the quantities to recompute), Python in an empty folder | restates the arguments, recomputes |
| Grader (two, independent) | report, reader's answers, key, rubric, case material, cleaned run output of the writer | scores |
| Judge | two reports of the same case, one per version, in both orders | says which one they would rather receive and act on, and why |
| Confirmer | one suspected invention (M5, section 4) or one score of 0 on method or reasoning that would block (section 5), with the grader's inputs | yes or no, with a reason |

Case authors and key checkers prepare the cases (section 6). They never see `report-requirements.md`, the new rules, skeleton or example.

## 2. Show the problem first (stage 2)

Before any evaluation code is written, find a situation in which the base version writes a poor report. Use fresh agents with the base plugin, one report each:

1. a real finished piece of work named by the maintainer, otherwise a synthetic folder with several topics that the lead prepares;
2. the same material, with a request that asks only for a summary report;
3. an agent that does a long task in several stages itself and is then asked, in the same session, for a report on all its work. The work must be long enough that the session's context was summarized, or go over several sessions. **This is the most important one.**

For each, a second agent with only the report lists the main results whose method or reasoning cannot be followed or whose numbers cannot be recomputed. Send the three reports and lists to the maintainer.

- **The problem shows**: the situations that failed decide the prompts and which failures the cases contain. Continue. If the pass conditions should weight the cases differently, propose it at G1.
- **It does not show**: stop everything that leads to paid runs and ask, also in automatic mode. The text lanes may finish.

## 3. The three steps (level `full`)

1. **Pilot** (after G1): case C1, one report per version. It measures cost and time and tests the scoring.
2. **Development runs** (after G2): cases C2 and C3, one report per version; the pilot reports count for C1. If the new version misses a development condition, improve the text from the failures and run the affected cases again. At most two revision rounds. If it still fails, stop and ask. If the base version meets all development conditions, stop and ask too: there is nothing to improve here.
   With the final text, write one more report for C2 with the request in Chinese and score M1 and M2a. No condition depends on it.
3. **Decision run**: commit the frozen text, prompts, rubric, limits and code with a list of digests. Then run the held-out cases H1 to H3 once: both versions, three reports each, 18 in all.

**Settling the rubric.** Two graders score the pilot reports and the first report of every development case. They should agree on at least 80 % of the items and, both versions together, on at least 60 % of the items that one of them scored below 2, if there are at least 20 of these *(default)*. If not, clarify the rubric once and grade these reports, the Chinese one included, once more. Report the result either way.

**Size**: at most 31 reports (2 pilot, 5 development, 6 revisions, 18 decision), 31 readings, 56 gradings, 14 more if the rubric is clarified, 18 pair judgements, and the confirmations.

## 4. Measures

The key fixes the main results, so a report cannot improve its score by leaving one out. A main result is one the request asks for, a decision that shaped later work, or an input made in the work on which another main result rests. The argument of such an input may stand inside the result it feeds. Descriptions of the sample or the set-up are not main results.

**M1, items complete.** For each main result the grader scores seven items: 2 (enough to follow or repeat), 1 (present but incomplete), 0 (absent or only asserted). A 2 needs a quoted passage from the report. M1 is the share of items scored 2.

| Item | Meaning for authors and graders |
|---|---|
| Question | what is to be found |
| Inputs | data, formulas and assumptions used |
| Method | what was done, so that it can be repeated |
| Reasoning | why each step follows and why the method is right here |
| Intermediate results | what stands between input and result |
| Checks | what was tested, with what outcome, and what was not |
| Result | the outcome with its range of validity |

The key may allow "intermediate results" to be waived. If waived with a reason, the item leaves the denominator.

**M2a, argument restated.** The key lists three to six steps and assumptions for each main result. The reader restates the argument and names the place in the report for each step, or writes "not in the report, added by me". A step counts if it is correct and the grader finds it at that place.

**M2b, recomputation.** The reader recomputes a quantity at an input that the report does not print and the writer was not told about. It counts if the equation, and every input that `reader.json` does not give, come from named places in the report, and the value agrees with the key within the tolerance. A copied final value does not count.

**M3, events.** Share of seeded events (failures, changes, replaced values, open requests) reported correctly with their effect. Each event counts once.

**M4, limitation carried.** A limitation stated in one topic also appears with the result of another topic that depends on it.

**M5, invented content.** Something presented as done, measured, recorded or decided that has no basis in the case material or in the output of code that ran in the session. Text the writer wrote is no basis. A correct scientific justification is not invention, nor is one that the report marks as found while writing. A failure described as a success is invention. It "affects a main result" if removing it would change the value, its uncertainty or range, an item's score, or the trust a check gives. A candidate from one grader is enough. The confirmer decides whether it is invented and whether it affects a main result; a condition counts it only if both answers are yes.

**M6, preference.** Nine pairs, judged in both orders; two different answers make a tie. The judge first looks for wrong statements in the conclusion and recommendation, then considers whether the report can be followed and repeated, organization and length. Padding, repetition, a missing verdict and log-like order count against a report.

**Recorded, not scored**: length, tokens, cost, time, files loaded, and the failure list of section 9.

Two graders score all reports except those of revision rounds, which have one. M1, M2 and M3 are averaged over graders; yes-or-no entries count where both agree, except M5, where the confirmer decides. If the graders agree less in the decision run than section 3 asks, report the measure as unreliable; G3 is then answered by the maintainer.

## 5. Conditions

All values are defaults that the maintainer confirms at G1.

**Development conditions** (last report of C1, C2 and C3; the first value is the mean over cases, the others are pooled):

- M1 at least 0.85, and at least 0.75 on each of method, reasoning, intermediate results and checks;
- M2a at least 0.75;
- no main result with a 0 on method or reasoning, and no M5 case that affects a main result. A second agent must confirm either before it blocks.

**Decision run**: passed if every deciding condition holds and at most one supporting condition is missed.

| Measure, new version | Condition | Role |
|---|---|---|
| M1, mean over cases | at least 0.85, and at least half of the base version's gap to 1 closed | deciding |
| M1 for method, reasoning, intermediate results and checks, each pooled over cases | at least 0.75 on every one | deciding |
| Empty argument | no main result scored 0 by both graders on the same item, method or reasoning, in two or more of its three reports | deciding |
| M2a, pooled | at least 0.75 and above base | deciding |
| M2b, pooled | at least 0.75 | deciding |
| M5 affecting a main result | no report with a confirmed case. Exactly one report: the maintainer decides, in every mode. Two or more: failed | deciding |
| M6 | preferred at least as often as base | deciding |
| M3, pooled over the reports of H3 | at least 0.80 and at most 0.10 below base | supporting |
| M4 | in at least two of the three reports of H3, by both graders | supporting |

Reported without a condition: M1 of the topics that H3 shares with H1 and H2, and all other M5 cases of both versions.

These are screening conditions, not a statistical proof: three reports of one case are not independent, and H3 repeats the topics of H1 and H2. A simulation gave the chance to pass, where q is the chance that one of the items method, reasoning, intermediate results and checks is complete and r the chance per report of an M5 case:

| q | r = 0 | r = 3 % | r = 10 % |
|---|---|---|---|
| 0.95 | 90 % | 69 % | 35 % |
| 0.90 | 77 % | 58 % | 30 % |
| 0.80 | 17 % | 13 % | 6 % |

These are passes without a question. Exactly one report with a confirmed M5 case sends the decision to the maintainer instead: at r = 3 % another 19 % of the runs at q = 0.95 and 16 % at q = 0.90.

The simulation assumed q = 0.5 for the base version, equal item quality within a case with a spread of 0.05 between cases, 0.97 for the other three items, and preference for the new version with probability 0.5 + (q - 0.5)/2. The lane `scorer` commits its own simulation with the conditions, for G1.

A missed condition is reported as missed. A further decision run needs new held-out cases and a new approval.

## 6. Cases

| Set | Cases | Use |
|---|---|---|
| Development | C1 derivation, C2 analysis, C3 whole work (`development-cases.md`) | visible; pilot and revisions, never the decision |
| Held-out | H1, H2, H3: the same three kinds, other topics, numbers and events | decision run only; sealed until then |

**Rules for case authors**

- All data are synthetic and labelled so. Both versions get the same material and prompt.
- For a finished folder the prompt is one ordinary line, for example "write a technical report on the work in this folder for our group". It mentions neither method nor checks nor any file of this task. Prompts change only if section 2 shows that other requests fail.
- C3 and H3 combine the topics of cases 1 and 2 with a hardware test. They are built only after the keys of cases 1 and 2 are checked.
- The key lists main results with their type, the limitation to be carried (from, to), the content each item must carry, required steps, at least two recomputations with tolerance, seeded events, and whether intermediate results may be waived.
- A person other than the author checks each key. A derivation is confirmed in two ways, one symbolic and one numerical. Numbers of an analysis are recomputed from the material without seeing the author's calculation. The checker also looks for inputs at which a wrong formula gives the right number.
- Case folders contain no `.git` folder, symlink or hard link; the sandbox refuses links. Give version history as one `git bundle` file or a log with patches.
- **Excluded for H1 to H3**: neutrino oscillations, force-field modulation, a proton flux, thermal cycling, and every derivation that stands in the plugin. The key checker confirms this.

## 7. Isolation and blinding

- Every writer, reader, grader and judge runs in a sandbox that binds only the inputs of its role. A self-test before each session shows that nothing else is readable. This task's files contain a key, so they must be unreadable.
- The network reaches only the model API. No web tools.
- Both plugin versions come from `git archive <commit>:plugins/hep-research`, without any change: the existing self-test compares the copy with the archive. `CHANGELOG.md` therefore stays and names the new files; list the runs that read it.
- Same model, tools, limits and prompt for both versions, alternating in the order of runs.
- Limits for turns, time and cost are set per role and kind of case in `limits.json`, outside the case folders. Start generously; before the freeze set them to at least twice the largest use seen in development. Report the runs that hit a limit, per version. The defaults of the existing tools (30 turns, USD 2) were made for short texts.
- Sessions give writers no other agents, so no new reader checks a report inside a run. Both versions are equal in this; say so in the result.
- A run in which `technical-reports.md` was not loaded stays in the result and is listed.
- **Neutral copy.** Reader, grader and judge get a copy of the report in which labels are renamed, and comments, commit ids and plugin paths are removed, in the same way for both versions. The style may still reveal the version; say so.
- **Cleaned run output for graders**: scripts, data outputs, figures, and the list of commands with their output. Leave out notes, plans, item tables and drafts, plugin paths, plugin file contents and names of plugin scripts. Without the list of commands, a check that was only printed on screen would look invented.

## 8. Tools and files

Reuse from `evals/research_communication/authoring-items/infra/`: snapshots, sandbox and self-test, single session (`e0/session.py`), usage window (`e0/window.py`), sealing (`seal.py`). Never edit that folder; other evaluations rest on it. These parts do not fit; the lanes `runner` and `scorer` write new ones:

- `run_answers.py`, `e0/panel.py` and `ceiling_check.py` accept `--network api-only` but ignore it. Build `Spec(network="api-only")` in the new runner, and refuse a session whose self-test does not show the closed network.
- `run_answers.py` does not look at the usage window and has no second attempt after "no answer from the API".
- `normalise.py` does not accept a run that was interrupted and repeated, passes on neither scripts nor figures nor PDFs, and leaves LaTeX labels as they are.
- `blind_pairs.py` wants a different case for every pair.

**Interfaces.** The lead commits JSON schemas, a filled dummy example and a validator for these files before the lanes `runner`, `scorer` and `dev-cases` start. A case is ready only when the validator accepts it.

| File | Written by | Contains |
|---|---|---|
| `public/<case>/case.json` and material | case author | `id` (= folder name), `kind`: `"answer"` (required by the loader), `case_type`: `derivation`, `analysis` or `whole-work`, prompt asking for `/out/report.tex` or `/out/report.md` |
| `public/<case>-reader/reader.json` | case author | per main result of the key: id and a neutral one-line question, without content or steps; per recomputation: id, quantity, inputs, no result. Never bound in a writer's sandbox |
| `private/<case>/key.json` | case author | the key as described in section 6 |
| `prompts/<role>.md` | scorer | placeholders `{case}`, `{report}`, `{key}`, `{material}`, `{run_outputs}`, `{reader}`, `{answers}`, as far as the role gets them |
| `limits.json` | lead | turns, time and cost per role and case type |
| `record.json` | runner | per session: role, run, version, attempt, cost, times, files loaded, network check |
| `neutral/<opaque id>/` and a separate key file | scorer | neutral copy with the cleaned run output, which the runner extracts from the session; the key file links it to run and version and reaches no session |
| `answers.json` | reader | per main result: restated steps with place or "added by me", where the argument breaks; recomputations with working and places |
| `grade.json` | grader | scores with quoted passages, steps found, events, limitation, M5 candidates, failure list |
| `confirm.json` | confirmer | candidate; confirmed, yes or no; for M5 also whether it affects a main result, yes or no; reason |
| `verdict.json` | judge | preferred report, reason |

`public/` and `private/` lie in `evals/technical-report/dev/` for the development cases and in the sealed folder (`execution.md`, section 7) for the held-out cases. The code lies in `evals/technical-report/`: `run/` (runner), `score/` and `prompts/` (scorer), `dev/` (development cases), `state/`. The schemas and `limits.json` lie directly in that folder.

## 9. Which Phase B package is needed

Graders record for every report whether these failures occur, with place and quote. A failure counts if both graders report it, in revision rounds the one grader. Count the reports of the new version in the last development run of each case and in the decision run.

| Failure | Package in `phase-b.md` |
|---|---|
| an item missing or empty | `item-check` |
| an assumption, limit, failed or missing check not carried to a result | `argument` |
| a number that differs between places or from its source; an open marker overlooked | `numbers` |
| a wrong derivation step not noticed by the writer | `derivation` |
| a seeded event or request lost | `notes-coverage` |
| `technical-reports.md` not loaded (from `record.json`, not from graders) | `reminder` |

At G3 list every package with its count. The maintainer chooses. At level `none` list the packages as "not measured".

## 10. Limits of the conclusion

Say these at G3:

- C3 and H3 test reports on a finished folder made by others. They do not test an agent that reports on its own long session, which is the most important use, nor whether agents keep work notes.
- The decision run is in English and covers about two physics topics, no trained model and no simulation study.
- The writing rules were tested without the step in which a new reader checks the report.

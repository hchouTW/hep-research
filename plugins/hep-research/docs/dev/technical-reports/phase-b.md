# Phase B: optional programs

Build a package only if the maintainer chooses it at G3, or by the rule for automatic mode (`execution.md`, section 6). `argument` and `derivation` are the largest and are built only when the maintainer names them. If nothing is chosen, Phase B consists of the thousands-separator fix in `numbers`, which is a confirmed fault.

| Package | Purpose |
|---|---|
| `item-check` | check that every main result has its items at real places in the text |
| `argument` | carry assumptions, limits and failed checks through the argument |
| `numbers` | find hand-typed key numbers and open markers |
| `derivation` | test derivation steps by computation |
| `notes-coverage` | compare work notes with the report |
| `reminder` | make all skills point to the work notes; route report requests |

## 1. Rules for all packages

- Existing plans stay valid and existing output unchanged. `schema_version` in `paper-plan.schema.json` stays `1.0.0`; new fields are optional.
- Findings are advisory. Reports of the programs say that presence is not adequacy.
- No file under `contracts/schemas/` changes.
- One commit per package, so that it can be reverted alone.
- `technical-reports.md` was tested as it is. The lead only names the new checks and fields in it and changes nothing else.
- **Live routing run** (after G4, also when no package is chosen). Reference: the `main` commit merged at `merge-main-1`, or the base commit if nothing was merged. Cases: all of hep-authoring, or of all nine skills if `reminder` is built. At least three repeats per case. There is no second run.
- **If it misses the margin** (the largest accepted drop in the share of correctly routed cases): if `reminder` was built, revert that commit and say that the remaining version has no routing run of its own. In every case the G5 request says "not mergeable without your decision".
- **If a later merge of `main`** changes a skill description or what hep-authoring reads at entry, the G5 request says that the routing result is older than that change.
- Update the user documentation and add a `VALIDATION.md` entry for each package.

#### Order

1. **Preparation by the lead**, one commit: add all plan fields of the chosen packages to `paper-plan.schema.json`; register the modes `explanation` and `notes-coverage` in `paper_plan.py` and `check_paper_plan.py`, each with a stub module of fixed signature; extend the table `owners` in `check_paper_plan.py` (`--manuscript` for both modes, new `--notes`), because it refuses options of unknown modes; add the needed lines to `tests/skills/test_cli_robustness.py`. Leave nothing for packages that were not chosen.
2. **Package lanes in parallel.** Each writes only its files and a new test file.
3. **Integration**, `reminder` last because it regenerates all nine `SKILL.md` files.
4. **Blind cases** (section 8), full checks, then G4 and the live routing run.

| Lane | Files |
|---|---|
| `item-check` (program) | `skills/hep-authoring/scripts/communication_lib/explanation.py` (new) |
| `item-check` (blueprint) | `skills/hep-authoring/assets/paper-blueprints.json`, `skills/hep-authoring/references/paper-genre-variants.md`, `tests/skills/hep_authoring/test_paper_blueprints.py` |
| `argument` | `skills/hep-authoring/scripts/communication_lib/paper_plan.py` |
| `numbers` | `skills/hep-authoring/scripts/check_manuscript.py`, `skills/hep-authoring/scripts/communication_lib/structure.py` |
| `derivation` | `skills/hep-theory/scripts/check_derivation.py` (new), `skills/hep-theory/references/mathematical-reasoning-and-proof.md` |
| `notes-coverage` (format) | `skills/hep-computing/scripts/check_work_notes.py` (new) |
| `notes-coverage` (comparison) | `skills/hep-authoring/scripts/communication_lib/notes_coverage.py` (new) |
| `reminder` | a draft in its hand-over file; the lead applies it |

Every lane reads `TASK.md`, this file and sections 3, 5 and 11 of `execution.md`; `item-check` and `notes-coverage` also `report-requirements.md`.

## 2. `item-check`

Existing: `check_paper_plan.py --mode argument` checks that claims reach evidence. It does not check whether the text explains them.

New optional fields on a claim: `result_type` (`derivation`, `analysis`, `test`, `computation`, `decision`, or `other` with one line of description); `explained_at`, which gives for each item a LaTeX label or Markdown anchor, or for `intermediate` a reason why it does not apply; `covered_by`. The item ids are `question`, `inputs`, `method`, `reasoning`, `intermediate`, `checks`, `result`.

The new mode `explanation` reads plan and manuscript:

- Every claim in the abstract or conclusions is a main result or names the one it follows from. Report a covered claim that has evidence, a method or a check of its own, or a number that differs from the main result after rounding to the printed digits.
- Each item points to a place that exists: an equation, table, figure or paragraph, not a chapter. Checks have a place of their own. In a derivation, method, reasoning and intermediate results may share a passage; elsewhere a shared place is a hint, not an error.
- Only `intermediate` may be waived. Every waiver is listed. A check that was not made is written as not made, never waived.
- New blueprint type `technical-report` with the variants `single-topic` and `whole-work`. The blueprint schema already supports variants.

**Accept when**

- [ ] tests catch the four ways to cheat: one section named for everything, all items waived, no main result declared, one main result said to cover the rest;
- [ ] places that do not exist are reported, and a complete text gives no finding.

## 3. `argument`

New optional fields: `discharges` on a support edge; `checks` on a claim (id, kind, outcome `pass`, `fail` or `not-run`, `uses`, `explained_by`); `iterates`; `replaced_by`; `refuted`.

- **Discharge.** It names the artifact, citation or claim that establishes the assumption. That basis must not depend on the assumption or on the supported claim, and must be neither failed nor replaced. Its own open assumptions move to the edge. The assumption is removed on that edge only.
- **Cycle.** Accepted only if every claim in it is marked as iterating, has a passed convergence check, and has type `measured` or status `numerical-evidence`, and if the cycle rests on at least one artifact or citation outside it.
- **Checks.** A failed or missing check on anything a summary claim rests on is reported, unless it is explained at a named place. `uses` names the independent evidence of a check. It is an error if that evidence rests on the checked claim, except in a convergence check.
- **Replaced or refuted claims** may not be used as true. A decision taken because something was refuted, and a proof by contradiction, may cite them.
- "Measured", "computed" and "cited" are not weaknesses. Each derivation status in `contracts/vocab/core.json` has an explicit rule for how it is carried; a test fails when a new term has none.
- One piece of work has one plan file, even when topics become separate reports.

**Accept when**

- [ ] plans without the new fields give byte-identical JSON output of `--mode argument`;
- [ ] these are reported: a circular derivation labelled as an iteration, a closed cycle without outside evidence, a discharge without basis or with a circular one, an indirectly circular check;
- [ ] a low-energy limitation on a formula is reported when a flux claim that uses the formula omits it;
- [ ] a second, independently written algorithm for carrying assumptions agrees on all graphs with up to four claims.

## 4. `numbers`

- Fix `_NUMBER` in `structure.py`, which reads 20,062 as 20 and 062. Use the handling in `skills/hep-authoring/scripts/communication_lib/numbers.py`.
- Report a quantity that has a macro from `render_results.py` but is typed by hand at a place the plan names for it. What the plan does not name is "not checked".
- Compute percentages from a recorded numerator and denominator.
- Report an open `[WARRANT NEEDED: ...]` like the VALUE and CITATION markers.
- Add no free-text scans for percentages, counts or repeated values.

If only the confirmed fault is built, do the first point alone.

**Accept when**

- [ ] "20,062" is read as one number, and equal values of different quantities give no finding.

## 5. `derivation`

`check_derivation.py` reads a JSON list of steps: id, left side, right side, symbols with assumptions and domain, `given` (relations inserted before the test, each with its basis), `from` (earlier steps used), optional limit. Version 1 handles equalities and limits. It uses symbolic simplification and exact or high-precision evaluation at several points inside the domain.

| Result | When |
|---|---|
| `agrees` | symbolic agreement |
| `differs` | a point where both sides are finite and disagree beyond the stated precision, or a computed limit that disagrees |
| `inconclusive` | numerical agreement only (show the numbers), conflict between both tests, time-out, undefined point |
| `assumed` | the step is trivial once `given` is inserted |

- Contradictory relations in `given` are an error. Every `from` is printed as declared, not verified. A step without `from` is reported as "connection not checked".
- Parse with an allow-list of functions and names. Never use `eval` or an unrestricted `sympify` on input text.
- A pass never raises a derivation status and never becomes `formal-proof`.
- The user finds an interpreter with `skills/hep-computing/scripts/find_python.py`.

**Accept when**

- [ ] a sign error and a factor-of-two error give `differs`, their corrected forms `agrees`, an undecidable step `inconclusive`;
- [ ] a step that holds only under a nontrivial `given` relation gives `agrees`; an unconnected true identity is named as unconnected;
- [ ] malicious input text is refused.

## 6. `notes-coverage`

`check_work_notes.py` validates the notes format. The mode `notes-coverage` of `check_paper_plan.py` lists requests that no entry closes, checks that failed or were not run, and failures, changes of direction and replaced results that the report does not mention. "Mentioned" means that the id of the note stands in the report; this shows presence, not correct reporting. hep-authoring reads the documented format and does not import the hep-computing script.

**Accept when**

- [ ] notes with one unanswered request, one failure and one replaced result give exactly these three findings when the report omits them, and none for a request closed by a later entry.

## 7. `reminder`

- Put one sentence with the path of `work-notes.md` into `contracts/stanzas/context-resolution.md` and regenerate. All nine skills carry this text, and hep-review has only 2 bytes left. In a trial the sentence fitted after three existing sentences were shortened. Keep the meaning of every existing rule.
- Add "technical reports" to the hep-authoring description, its Owns line, the ownership table and the README.
- Add routing cases for requests that stay elsewhere: a methodology manual from source code, short handover notes, a journal paper, a review of a derivation or an analysis.

The live routing run then covers all nine skills (section 1).

**Accept when**

- [ ] routing results are within the margin, and no skill exceeds its size limits.

## 8. Blind cases

For `item-check`, `argument` and `derivation`, the reviewer writes defect cases and correct controls before seeing the code. After integration the lead runs them once. A repair afterwards is allowed, but its cases are then listed as no longer blind. Report missed defects, false alarms and undecided cases separately.

Include, as far as they apply: omitted premises, a cycle without outside evidence, a correct step that needs an earlier relation, a wrong sign, circular lemmas, an assumption dropped in the abstract, a proof by contradiction, a converged iteration, a limitation dropped between topics.

## 9. All packages

- [ ] Existing tests pass unchanged, except the hard-coded blueprint type list and generated files.
- [ ] `git log` of every lane touches only its files.
- [ ] No unused field, mode or stub remains.
- [ ] Results of the first blind run are reported, and later repairs are named.

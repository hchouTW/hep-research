# Closing texts of the hep-ml strengthening task (repair unit FIX-4, step 1 of T9)

## Background
The lanes and joins wrote their texts for shared files into their own folders. The CHANGELOG, the README of the skill and the capability matrix still call seven built tools "in preparation" or "registered only". Three lanes (H, K, L) are parked.

## Objective
The shared files say what was built, what a user of 0.93.0 will notice, what was checked and what was not, and every statement agrees with the code and with the records of the lanes.

## Scope

### In Scope
- `CHANGELOG.md` (Unreleased), `skills/hep-ml/README.md`, `docs/capability-matrix.md`, `docs/capability-map.json` with the lists generated from it.
- Section `HEP-ML-STRENGTHENING` at the end of `VALIDATION.md`; `docs/dev/hep-ml/follow-ups.md`.
- `.github/workflows/tests.yml`: table packages in the job of PyTorch, time limits of the two hep-ml jobs. The condition for cell resampling on two reference pages.

### Out of Scope
- Code and tests of the tools. The text of the P0 entries (BDT fixes, domain shift, model comparison): marked, not rewritten; T10 removes what the P0 release lists.
- `interfaces.md`, `STATE.json`, the task file: changes are proposed in the report.
- What JN-6 and FIX-2 change, until they have landed: the marks `OPEN-JN-6` and `OPEN-FIX-2` stand at these places. `OPEN-Q3` stands for texts of lane Q3, which is not on the base.

## Repository Context
- Base 3528b915f (integration branch after train 25, with FIX-3). Texts: `lanes/*/changelog.md`, `elsewhere.md`, `texts-for-other-files.md`; results: `state.yaml`, `follow-ups.md`, `studies/`.

## Technical Approach
1. Compare each text with `--help`, the code and the results; run small examples with 0.93.0 and with the branch where a text says that behaviour changed.
2. Write one entry for each new tool, then the changes of older tools, then a separate list of what a user of 0.93.0 gets differently.
3. State each condition that was not met in the validation section and, where a user must know it, in the CHANGELOG.

## Deliverables
- The changed files, `studies/check_texts.py`, `studies/numbers.json`, `state.yaml`.

## Acceptance Criteria
Fixed before the first run.

| Id | Check | Expected |
| --- | --- | --- |
| T1 | Search in `CHANGELOG.md` (Unreleased), README, matrix and map for "in preparation", "registered only", "not-implemented", "headings only", and for the three names of the parked tools | nothing about hep-ml, except the sentence that names the parked parts in `VALIDATION.md` and `follow-ups.md` |
| T2 | Every script, asset, page, test module and option (`--name`) that the new CHANGELOG entries, README lines and matrix rows name | exists in the tree; an option exists in a file that the same entry names |
| T3 | P0 entries between their marks against the base | byte-identical |
| T4 | Numbers of the validation section listed in `studies/numbers.json` | each stands in the named record of the lane; the list covers every subsection |
| T5 | Every condition that a lane or `follow-ups.md` reports as not met or not run | stands in the validation section |
| T6 | Each lane folder with a `follow-ups.md` | each open point is in `docs/dev/hep-ml/follow-ups.md` once, or the point is closed or a limit stated on a page |
| T7 | CI change: `tests/tools/test_pyproject.py`; job permissions, secrets and module lists | passes; unchanged |
| T8 | `capability_map.py`, `reference_inventory.py`, `check_wiring.py`, `check_packaging.py`, `check_routing_static.py`, `check_naming.py` | no failure that the base does not have |
| T9 | Search for `OPEN-JN-6`, `OPEN-FIX-2`, `OPEN-Q3` outside this folder | in the draft: each place is listed in `state.yaml`; at the end: none |
| T10 | Private paths, user names and node names in the changed files | none |
| V | Broken variants of the checker: a wrong option, a wrong script, a changed P0 entry, a changed number | each one found |

- Largest input: none, texts only. Core-hours: 3 as a hard limit. At most three fix rounds.

## Validation
- The checker, `tests/tools/`, `test_interfaces` and `test_lane_p1` in single processes on the login node; G1, G4 and G6 as jobs after the last take-in.

## Open Questions
- None that blocks the draft.

## References
- Task file: T8, T9, T10, Sections 3.6 and 3.8, Section 4.

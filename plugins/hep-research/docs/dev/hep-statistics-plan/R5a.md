# R5a Verify that the 0.69.0 simcal names are gone

- Spec: Part B §4 R5 (first bullet and Acceptance, R5a part); A5 order 2.1; A6.1 point 2 (R5a)
- Branch / FORK: hepstats/r5a / 6c25a9488
- Status: already exists

## Current state check

Checked on 2026-12-07 in the worktree at FORK 6c25a9488 (no change to any file but this record).

- Search commands (all over git-tracked files of the plugin, `git grep -nIE`):
  - `P='calibration-(contract|data-release|fixture|ledger|plan|result|identity-equivalence|decisions|ask-tell)/1|g4sim-calib-eval|core\.calibration|core/calibration|simcal/legacy|simcal\.legacy|calib_[a-z0-9_]+\.py|g4sim_calib_eval|calib_[a-z_]+'`
    (the 10 old ids of `OLD_TO_NEW_ID`, the shim, `legacy.py`, the `calib_*.py` stubs, `g4sim_calib_eval.py`, and any
    `calib_` identifier); 1,212 matching lines.
  - `git grep -nIE '"calibration-[a-z-]+'` outside the historical paths (old ids without the `/1` suffix).
  - `git ls-files | grep -iE 'calibration-|calib_|calib-eval|legacy'` (old files still tracked).
  - `git grep -nE 'HEP_RESEARCH_SIMCAL_(ATTESTED_ONLY|ID_ATTESTATIONS)'` (the 0.73.x environment variables of the
    attested-only rule, removed with `core/simcal/legacy.py` in 0.74.0; added after the step-8 review).
  - `git grep -nE 'calibration-[a-z-]+/1|g4sim-calib' -- contracts/schemas contracts/vocab skills/*/SKILL.md docs/capability-map.json tests/routing/cases.json` (routing and contracts): no match; `ls contracts/schemas | grep -i calib`: nothing.
- Files gone: `core/calibration*` (no such path), `core/simcal/legacy.py` (no such file), no `calib_*.py` and no
  `g4sim_calib_eval.py` anywhere except `docs/dev/simulator-calibration/reference/calib_use_decision_table.py`
  (development reference implementation, historical, allowed by the R5 Acceptance).
- Matches by place (1,212 lines): CHANGELOG.md 33, VALIDATION.md 10, `docs/dev/` 587 (`simulator-calibration/`,
  `cr-flux-fits/`, `simcal-naming-map.md`), `release-manifests/` 327, `tests/` 216, other 39. All of the first five are
  historical records or tests/fixtures, allowed by the Acceptance. In `tests/`: the `legacy-0.69` fixtures and their
  attestation, `simcal_p5_identity*` attestations, `test_simcal_compat.py`/`test_simcal_migrate.py` and other simcal
  tests naming old ids as inputs to refusal tests, test method names `test_calib_*` in `tests/skills/test_simcal_scripts.py`,
  a history comment in `tests/adapters/test_geant4.py:238`, and an unrelated `calib_v3` conditions tag in
  `tests/skills/hep_detector/test_extract_names.py`.
- The 39 "other" lines, each judged:
  - `core/simcal/migrate.py:53-65`: `OLD_TO_NEW_ID`, the migration table (allowed); it holds exactly the 10 old ids
    (checked by importing it: `len(OLD_TO_NEW_ID) == 10`).
  - `contracts/migrate_simcal_ids.py:4`: docstring of the migration tool (allowed).
  - `core/simcal/io.py:28,59`: `REMOVED_ID` pattern and `removed_id_refusal` message; the reader refuses old ids with
    `simcal.legacy_schema_id_removed` and points to the migration tool. This is the removal itself (no reader reads or
    writes an old id), not a remaining reference.
  - `core/simcal/use.py:12`, `core/OWNERS.json:368`: provenance notes naming `calib_use_decision_table.py` (allowed by
    name in the Acceptance).
  - `core/simcal/likelihood.py:689,713,719`: local parameter `calib_rows` (a variable, not an old name).
  - `adapters/geant4/assets/g4sim_simcal_eval.py` (21 lines): `from core.simcal import io as calib_io` and its uses;
    a local import alias of the current `core.simcal.io` module, not the removed `core.calibration` shim.
  - `skills/hep-detector/references/calibration-and-alignment.md:318`: `calib_new` as a bad-naming example (unrelated).
  - `tools/module_timings.json:2`: note naming the `_calib_a`/`_calib_b` test shards (unrelated; file not edited by
    packages).
- 0.73.x environment variables outside historical paths: `core/simcal/io.py:61` (the refusal message tells the user to
  read an old file with hep-research 0.73.x, attested or with `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0`) and
  `contracts/migrate_simcal_ids.py:5,13` (docstring: the 0.73.x rule, and `--attest` output to be named in
  `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS` for a 0.73.x reader). Both are migration guidance pointing to the old release;
  no current code reads either variable (allowed: the migration tool and the refusal exist to name them). The other
  hits are tests (`tests/core/test_simcal_compat.py:7,39,56-57`, `tests/core/test_simcal_migrate.py:121`, which check
  that setting them changes nothing since 0.74.0, and a history comment in `tests/core/simcal_phase5_gates.py:576`).
- `tests/core/data/legacy-0.69/` holds 8 JSON files; the migration tool lists 7 of them (plus 6 nested documents).
  The eighth, `snapshot_template.json`, has schema `condition-snapshot/1` (a hep-detector conditions snapshot, input
  `s.json` of the golden case in `test_simcal_compat.py:14,172`), not an old id: `load_set` reads it, but the report
  skips documents that are neither simcal documents nor payloads (`core/simcal/migrate.py:304-305`, "neutral, never
  attested"); `test_simcal_migrate.py:130` skips it for the same reason.
- Old ids without `/1` outside historical paths: only `calibration-non-uniformity` (simreco tail source) and
  `calibration-source` (g4sim physics-check finding id); current names, unrelated to the 0.69 ids.
- Tracked files named like old names: `adapters/geant4/assets/g4sim_run/legacy_*` (Geant4 geometry variants),
  `skills/hep-detector/assets/geant4-columns-legacy.json`, and hep-detector/AMS-02 `calibration-*.md` references;
  none is a 0.69 simcal name.
- Current names confirmed not to be 0.69 ids: `calibration_result` and `calibration-result:` in
  `core/simcal/propagate.py` and `core/simcal/use.py` (not matched by the pattern, which requires `/1`).
- Differences from the spec's "Current state": none. Everything §4 R5 says was removed in 0.74.0 is removed; the
  migration tool and its table exist as described.

Other alias references found while searching (outside R5a's narrow list; reported for the phase-2 gate condition "no
references to aliases remain outside historical records", which in §9.1 refers to the simcal alias). None is a simcal
alias and none was changed:
- `skills/hep-measurement/scripts/geomagnetic_cutoff.py:30,155,170` and
  `skills/hep-measurement/scripts/orbit_averaged_geomagnetic_cutoff.py:215,237`: `--altitude-re` is a live deprecated
  alias of `--radius-re` (hep-measurement owned).
- `core/stats/likelihood_limits.py:68,860-864`, documented in `skills/hep-statistics/references/nuisance-modeling.md:65`:
  `"prior"` is a live legacy alias of the `"constraint"` key of a normalization nuisance (hep-statistics owned; both
  given and different is an error). Added after the step-8 review.
- `contracts/vocab.py:10`: `ALIASES = {"conventions": "convention_keys"}`, a live vocabulary-key alias (shared
  contract code). Added after the step-8 review.
- `core/stats/_linalg.py:2`: the `core/stats` modules keep thin aliases for their old private helper names (private,
  hep-statistics owned; not a user-facing name).
- `contracts/__init__.py:50,78`, `contracts/skill_names.py:4`: retired skill-name aliases (retired in contracts 3.0.0,
  kept only as hashes to give the migration message); history.
- `core/naming/engine.py:426`, `docs/maintenance.md:428,432`, `skills/hep-computing/references/engineering-playbook.md:179`,
  `skills/hep-computing/references/semantic-naming.md:20`: the general rename policy text (keep a deprecated alias for
  one minor version), not aliases.

Conclusion on the phase-2 gate condition: §9.1 ("no references to the alias outside historical records") and §4 R5
scope it to the simcal alias removed in 0.74.0; under that reading it is met. A wider reading (any deprecated alias)
would need a decision on the live aliases `--altitude-re` (hep-measurement) and `"prior"` (hep-statistics); the
orchestrator raises this at the gate.

## Scope

Already exists (A3 step 4 (c)): the whole R5a item was done upstream in 0.74.0. No code, test or documentation change;
this record is the only change.

## Design

None (verification only).

## Verification

- Baseline: `lrun python3 tools/run_all_checks.py --part static --no-cli --jobs 2 --out "$HUB/.hepstats/R5a/baseline"`
  on the login node, in a detached scratch worktree of FORK 6c25a9488 (removed afterwards): 30 pass, 2 skip (`--no-cli`: the two CLI plugin-load checks), 0 fail (`check-run-2026-12-07T061436Z.json`).
  (The first version of this record skipped this run with an exemption A3 does not give; corrected after step 8.)
- Tests (run on the login node with `lrun`, `PYTHONDONTWRITEBYTECODE=1`, output outside the worktree under
  `$HUB/.hepstats/R5a/baseline/`):
  - `python3 contracts/migrate_simcal_ids.py tests/core/data/legacy-0.69 --check`: exit 0, `status: ok`, 13 documents
    (7 files plus 6 nested fixture documents), every one `old_id: true`, no refusals; 7 open citations (hashes cited by
    `result.json` and `result_contract.json` whose documents are not in the set; reported, not refusals, as the tool
    is designed). Output: `migrate_check.json`.
  - `python3 -m unittest tests.core.test_simcal_migrate tests.core.test_simcal_compat`: 39 tests, OK (skipped=1), 32 s.
    The skip is A52's capture-environment check (judged only in Python 3.13.2 / NumPy 2.2.2 / SciPy 1.16.1, here
    3.13.18 / 2.4.6 / 1.17.1). Output: `units.txt`.
  - `OLD_TO_NEW_ID` holds the 10 old ids (listed in `core/simcal/migrate.py:54-65`).
- Full checks: the step-8 reviewer's static run at d18ca7603 (`/var/tmp/hepstats-59527/r5a-review/static`): 30 pass,
  2 skip, 0 fail. Step 10, same command with `--out "$HUB/.hepstats/R5a/final"` at 49f4e5989: 30 pass, 2 skip, 0 fail (`check-run-2026-12-07T062226Z.json`), the same as the baseline; the next commit changes only this line.
  Append-only check of CHANGELOG/VALIDATION: unchanged since FORK.

## Independent review

Step 8 (2026-12-07, by the orchestrator's reviewer without this package's context; scratch
`/var/tmp/hepstats-59527/r5a-review/`): status `already exists` accepted; record-only findings, all fixed:
1. The baseline exemption for a verification-only package is not in A3 (static checks also scan `docs/dev`, for
   example `check_host_neutral`). Fixed: exemption removed; static baseline run at FORK and step-10 run at the final
   commit (Verification).
2. The 0.73.x variables `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY` and `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS` were missing from
   the search. Fixed: added; hits listed and justified (Current state check).
3. `tests/core/data/legacy-0.69` holds 8 files, the tool lists 7. Fixed: `snapshot_template.json` explained.
4. The alias survey missed the live hep-statistics alias `"prior"` and `contracts/vocab.py` `ALIASES`. Fixed: added,
   with the conclusion on the gate condition's scope.
5. This section filled.

## Step 0 default tools

## Test timings and optional modules

No new test modules.

## Deferred metamorphic tests

None.

## Batch runs

None.

## Open issues

None for R5a. For the phase-2 gate: the live non-simcal aliases `--altitude-re` (hep-measurement) and `"prior"`
(hep-statistics), and the vocabulary alias in `contracts/vocab.py`, are outside R5's scope; the orchestrator raises the
wider reading of the gate condition at the gate.

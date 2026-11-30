# simcal naming map (hep-research 0.70.0)

The simulator parameter calibration workflow, **simcal**, shipped in 0.67.0 and 0.69.0 under names that use the bare
word "calibration". In HEP that word means detector constants (hep-detector), and hep-ml owns the calibration of model
outputs, so 0.70.0 renames the workflow's public names. The author approved the rename (a C3 rename of public names)
on 2026-11-16, record A34 in `simulator-calibration/simcal-approvals.md`. The naming extractors list no entity of these
kinds (module paths, script file names, schema ids), so this file is the naming record of the rename.

## Name map

| Old (0.69.0) | New (0.70.0) |
|---|---|
| `core/calibration/`, module `core.calibration` | `core/simcal/`, `core.simcal` |
| `contracts/schemas/calibration_<x>.json` (13 files) | `contracts/schemas/simcal_<x>.json` |
| `calibration-{contract,data-release,fixture,ledger,plan,result}/1` | `simcal-<x>/1` |
| `calibration-identity-equivalence/1`, `calibration-ask-tell/1`, `calibration-decisions/1` | `simcal-<x>/1` |
| `calibration-{control-variable,degeneracy-mode,functional,mechanism,parameter-index,reference,stage-graph}/1` (ids of the abstract schemas) | `simcal-<x>/1` |
| `g4sim-calib-eval-state/1` | `g4sim-simcal-eval-state/1` |
| `skills/hep-statistics/scripts/calib_<x>.py` (18 scripts) | `simcal_<x>.py` |
| `adapters/geant4/assets/g4sim_calib_eval.py` | `g4sim_simcal_eval.py` |
| `tests/core/test_calibration_<x>.py`, `tests/core/calibration_<x>.py` | `test_simcal_<x>.py`, `simcal_<x>.py` |
| `tests/contracts/test_calibration_schemas.py`, `tests/skills/test_calib_scripts.py` | `test_simcal_schemas.py`, `test_simcal_scripts.py` |
| `tests/skills/hep_statistics/test_cli_input_fuzz_calib_{a,b}.py` | `test_cli_input_fuzz_simcal_{a,b}.py` |
| `core/OWNERS.json` `modules.calibration` | `modules.simcal` |
| the schema name `calibration-result` in prose | `simcal-result` |

Class names inside the renamed modules are unchanged. The folders `skills/hep-detector/references/simulation-calibration/`
and `skills/hep-detector/assets/simulation-calibration/` keep their names.

## Names that do not change, and why

| Name | Why it stays |
|---|---|
| `calib-map-joint/1`, `calib-map-pde/1` | random-number keys shared with g4sim |
| `calib-map-basis/1`, `calib-masked/1` | inside identity hashes |
| the export key `calibration_result` and the prefix `calibration-result:` | written into `condition-snapshot/1` and `alignment-overlay/1` records |
| the data role `"calibration"` (`role="calibration"`), `calibration_releases`, `calibration_units`, `calibration_rows`, `calibration_fraction`, `calibration_slopes`, `--calibration`, `--calibration-units` | the role of data used to calibrate, as opposed to validation data; not the workflow's name |
| `extension.calibration`, `ml.calibration_*`, `skills/hep-ml/assets/calibration.py` | hep-ml's calibration of model outputs |
| the design role `"calibration"`, `calorimeter-calibration-plan`, `GEANT4_EVIDENCE_ROLES` | detector-side vocabulary |
| `skills/hep-statistics/scripts/bayes_calibration.py` | a statistics tool unrelated to simcal |
| the `"calibration"` topic of `docs/reference-inventory.json` | a reference topic, not the workflow |
| `REFERENCE_SHA256` (`c5279adf…`) and the frozen reference `calib_use_decision_table.py` | frozen evidence of phase 0 |
| the shared vocabulary `core/naming/data/hep-abbreviations.json` | shared by every skill |

The existing files of the frozen package `docs/dev/simulator-calibration/` and the history (`CHANGELOG.md`,
`VALIDATION.md`, release manifests) keep the old names.

## Alias window: 0.70.0 to 0.72.x; old ids attested-only from 0.73.0, removed in 0.74.0 (A46)

- **Schema ids.** The six schema files accept the new id and the old id (`enum`). `core/simcal/legacy.py` holds the old
  → new table; readers accept an old id through `legacy.is_schema`, which prints `simcal.legacy_schema_id: <old> is
  read as <new> …` once per id on stderr. Writers emit only new ids. No reader rewrites an id, so a 0.69.0 file is read
  and hashed as written: its hash citations still resolve, and its lock and result hashes are those of the file as
  written (they cover the `schema` field).
- **Attestation (0.73.0 rule; A40-A43).** From 0.73.0 an old id is read only for an attested document. `python3
  contracts/migrate_simcal_ids.py PATH... --attest OUT` verifies old files (a result's `result_sha256`, its `version_id`
  from a version payload in the set, a declared `release_sha256`, a T2 `registration_sha256`; every cited hash
  resolved in the set or listed as open; an old-looking id outside the map refused) and writes a
  `simcal-id-attestation/1` with each old-id document's canonical SHA-256; nothing is rewritten. Name the attestation
  in `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS` (paths separated by `os.pathsep`). The rule is off in 0.72.x
  (`core/simcal/legacy.py` `ATTESTED_ONLY = False`); `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=1` turns it on early; the
  0.73.0 release sets `ATTESTED_ONLY = True` (one switch), and then `legacy.is_schema` and `core.simcal.io.load` refuse an
  unattested old id (`simcal.legacy_schema_id_unattested`, exit 2). In 0.73.x `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0` is a
  temporary opt-out (A46): unattested old-id files are read, with the warning `simcal.legacy_schema_id_opt_out` once
  per id; any other value keeps the default. 0.74.0 removes the opt-out and the old ids (`CORE_VERSION` 2.0.0; A46). A file written again after its attestation (an
  appended ledger, an ask/tell state) needs a fresh `--attest`. The phase-5 identity gate's 23 old-id inputs are attested
  beside its golden (`tests/core/data/simcal_p5_identity.attestation.json`, A41). `--rewrite OUTDIR --record OUT` is the
  verifying rewrite core (`simcal-id-migration/1`): it ships unused until the author approves it (A40), refuses to write
  files, and `--dry-run` prints its hash map. An attestation is not authenticated (no signature, by design): its
  `attestation_sha256` detects accidental damage only. It is an acknowledgement by whoever names it in the environment
  variable, not proof that the tool verified the files.
- **Module.** `core/calibration/__init__.py` warns once (`DeprecationWarning`) and makes `core.calibration.<m>` the same
  module object as `core.simcal.<m>`; `core/OWNERS.json` lists it as `deprecated-alias`.
- **Scripts.** `skills/hep-statistics/scripts/calib_<x>.py` and `adapters/geant4/assets/g4sim_calib_eval.py` print one
  notice (`simcal.deprecated_script`) and run the new script with the same arguments, so output and exit code are the
  new script's. They are not skill scripts (`tools/skill_scripts.json` lists none of them); the CLI fuzz and the guide's
  dependency-marker test (`tests/skills/hep_statistics/test_core_stats_guide.py`, approval A35) skip them, so those two
  tests keep the old prefix in their filters. Imported, `g4sim_calib_eval` (how 0.69.0 code registered the g4sim
  evaluator kind) warns once and is replaced by the `g4sim_simcal_eval` module (approval A37).
- **Schema files.** There are no alias files for `contracts/schemas/calibration_*.json`: code that validates against a
  schema file by its old name fails; use the `simcal_*.json` names, which accept the old ids.
- **Removal.**
  - Schema ids (A46, amending A39 and A40): 0.73.0 reads an old id only for an attested document, with the opt-out
    above; 0.74.0 removes the opt-out and the old ids, with `CORE_VERSION` 2.0.0.
  - The shim (`core/calibration`) and the stubs (`calib_*.py`, `g4sim_calib_eval.py`): A39 set 0.73.0, together with
    `CORE_VERSION` 2.0.0. A46 moves `CORE_VERSION` 2.0.0 to 0.74.0 but does not name them, so their date is open
    for the author; their notices still say 0.73.0.
  - 0.72.0 keeps everything and raises only the minor version of `CORE_VERSION` (A39 moved the removal from 0.72.0).
  - The attestation tool (`contracts/migrate_simcal_ids.py`, A40-A43) attests old files without rewriting them; its
    rewrite core ships unused until approved.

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

## Alias window: 0.70.0 to 0.73.x; removed in 0.74.0 (A46, A47)

- **Schema ids.** From 0.70.0 to 0.72.x the six schema files accepted the new id and the old id (`enum`), and
  `core/simcal/legacy.py` read an old id as its new id with the notice `simcal.legacy_schema_id`. Writers have emitted
  only new ids since 0.70.0. No reader rewrote an id, so a 0.69.0 file was read and hashed as written.
- **Attestation (0.73.x; A40-A43, A46).** In 0.73.x an old id was read only for a document attested by `python3
  contracts/migrate_simcal_ids.py PATH... --attest OUT` and named in `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS`;
  `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0` was a temporary opt-out that read unattested files with a warning. The phase-5
  identity gate's 23 old-id inputs are attested beside its golden
  (`tests/core/data/simcal_p5_identity.attestation.json`, A41), and the legacy-0.69 test data beside them
  (`tests/core/data/legacy-0.69.attestation.json`, A48). An attestation is not authenticated (no signature, by
  design): its `attestation_sha256` detects accidental damage only.
- **Module and scripts (0.70.0 to 0.73.x).** `core/calibration/__init__.py` made `core.calibration.<m>` the same module
  object as `core.simcal.<m>` (with a `DeprecationWarning`); `skills/hep-statistics/scripts/calib_<x>.py` and
  `adapters/geant4/assets/g4sim_calib_eval.py` printed `simcal.deprecated_script` and ran the new script; imported,
  `g4sim_calib_eval` was replaced by the `g4sim_simcal_eval` module (A37). They were never skill scripts.
- **Schema files.** There were never alias files for `contracts/schemas/calibration_*.json`.
- **Removal (0.74.0; A46, A47, A50-A57; task card `simulator-calibration/simcal-tasks/id-removal.md`).**
  - The old ids are no longer read, attested or not: `core.simcal.io.load` refuses a document holding one at any depth,
    matched by pattern (`calibration-*/<n>`, `g4sim-calib-*/<n>`), with exit 2 and `simcal.legacy_schema_id_removed`
    naming 0.73.x and `contracts/migrate_simcal_ids.py --check` (A51); the six schema files accept only the new id.
    `core/simcal/legacy.py`, the attested-only rule and the opt-out are gone; the two environment variables have no
    effect. To read such a file, use hep-research 0.73.x. A 0.69-era ledger or ask/tell state cannot be continued.
  - The shim `core/calibration`, the 18 `calib_*.py` stubs and `g4sim_calib_eval.py` are removed (A47); the geant4
    adapter is 0.19.0 (A56).
  - The attestation tool `contracts/migrate_simcal_ids.py` stays unchanged (A50): `--check` verifies old files,
    `--attest` writes the attestation 0.73.x reads, and its rewrite core (`--rewrite OUTDIR --record OUT`,
    `simcal-id-migration/1`) still refuses to write files until the author approves it (A40). The id table it needs
    lives in `core/simcal/migrate.py`, the only place in the engine that still spells the old ids.
  - `CORE_VERSION` 2.0.0 is set at the 0.74.0 release (A55); the shipped profiles accept core `>=1.0,<3.0` (A54).
  - The phase-5 identity gate (item 4) is judged from 0.74.0 with its 32 new-id cases byte-identical and each of the 23
    old-id cases refused with the removal message; the golden, its attestation and the harness are unchanged (A52).
  - This file is the record of the removed names; no checker lists them (A57).

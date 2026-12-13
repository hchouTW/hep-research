# FIX-GEANT4-ASYM Geant4 table: keep the coverage-0.90 interval asymmetric (R9 follow-up F1)

- Spec: hep-statistics R9 record, section "Q-R9-2" and its answer (user, 2026-12-10): F1 goes to its owner as a
  separate fix package (`docs/dev/hep-statistics-plan/R9.md`, development record; source repository only)
- Branch / FORK: hepstats/fix-geant4-asym / e7fcb957a (integration head)
- Status: done

## Current state check

- Search commands: `grep -rn 'replica spread' .` (all file types); `grep -rn 'table\(-notails\)\?\.dataset-record'`;
  `grep -rln 'dataset-record\.json' tests adapters skills core contracts tools examples`; `grep -rln geant4_run tests
  adapters examples`; `git log -S'replica spread, coverage 0.90' -- adapters/geant4/assets/geant4_run.py`; the sha256
  of every affected record grepped over the tree (no artifact names one; only the release manifests list them).
- Existing implementation: `adapters/geant4/assets/geant4_run.py` `cmd_table` (FORK lines 1406, 1422-1423):
  `half = (res["uncertainty"]["minus"] + res["uncertainty"]["plus"]) / 2`, written as the one component
  "statistical (+) replica spread, coverage 0.90" (`gaussian: false`). The "(+)" in that name means "combined in
  quadrature with", but the name does not end in " (+)", so no "(+)"/"(-)" pair reader sees it as a side, and
  `hep_statistics.formats` lists it under `one_sided`. Introduced by 2d86c2f84 (Geant4 stage B2, adapter 0.4.0), first
  released in 0.39.0.
- The f4-results file of the same call (`--f4-results`) keeps `uncertainty.minus` and `uncertainty.plus`
  (coverage 0.9, central). The design evaluations (`contracts/design.py` f4, `evaluate_design.py f4`, the examples'
  `run.py`) read that file and the study record, never the table.
- Committed records: 19 `examples/**/*.dataset-record.json` carry the component (design-minimal-spectrometer
  recorded/ and output/ for 9 studies, `N6-TRK1` with and without tails; design-search-j16 F937-TRK1000). Each has
  its f4-results file next to it, with the value equal to the table's and with (minus + plus) / 2 equal to the stored
  value exactly. Only N6-CC500 (charge-confusion-rate at 500 GV) has unequal sides: minus 0.03360996112879524
  (clipped at zero: the lower side equals the value) and plus 0.042569710480881685. The record stores
  0.03808983580483846, so read as a symmetric error the interval reaches below zero. The other 18 have minus == plus.
- Differences from the R9 record: none in the defect. The fix proposal names the sides "statistical (+)" /
  "statistical (-)". This package keeps the interval's description in the base name (Design); `build_covariance.py`
  F3 refuses a pair or a lone side whose name ends in " (+)"/" (-)", so at FORK the old component was not refused as
  a side (its name does not end in a side marker). The committed tables carry no time class, so `build_covariance.py
  dataset` refused them for that reason ("time class None"). Only a record given a time class put the half-sum into C
  as a symmetric source (review r1 C2).

## Scope

As specified (R9 Q-R9-2 F1, approved by the user on 2026-12-10). The table writes the pair, the 19 committed records
are rewritten, and the fix is registered as a sci-fix. Coordination (A4 #2): the owner is the Geant4 adapter. The user's
Q-R9-2 decision gives the fix to the owner as a separate package, which this is. The output format of `geant4_run.py
table` changes (one component becomes two, renamed); the user approved that change in the same decision. No Geant4
run is needed: the pair is derived from the committed f4-results files. No consumer needs a decision outside scope (list
below).

## Design

- `adapters/geant4/assets/geant4_run.py`: new constant `TABLE_UNCERTAINTY = "statistical and replica spread
  (coverage 0.90)"`. `cmd_table` writes two components `f"{TABLE_UNCERTAINTY} (+)"` = `uncertainty.plus` and `"... (-)"` =
  `uncertainty.minus`, kind statistical, correlation uncorrelated, `gaussian: false`, plus first. That is the order
  and sign convention (positive magnitudes) of `import_published_table.py` and `hepdata_record.py`. Nothing else in
  the record, the f4-results file or the printed JSON changes.
- Name: the base keeps "replica spread" and "coverage 0.90" and drops the "(+)" meaning "combined with", which
  `formats.ONE_SIDE` would otherwise flag and readers would confuse with a side. The R9 proposal's bare "statistical"
  would lose the coverage. hepdata_export.py would then label a 90 % interval "statistical" and it would read as 1
  sigma. The base holds no comma: `build_covariance.py dataset --exclude` splits its value on commas, so a base
  with a comma (round 1: "statistical and replica spread, coverage 0.90") could never be excluded, and the remedy
  the F3 refusal names could not be carried out from the CLI (review r1 C1; orchestrator ruling under the standing
  "auto continue with your recommendation": "statistical and replica spread (coverage 0.90)").
- **Wording deviation from the user-approved R9 proposal (for the user):** R9 Q-R9-2 proposed the sides "statistical
  (+)" / "statistical (-)". This package writes "statistical and replica spread (coverage 0.90) (+)" / "... (-)".
  The convention is the same: a "<name> (+)"/"<name> (-)" pair, plus = upper and minus = lower half-width, gaussian
  false. Only the base name differs, and it keeps the coverage. The orchestrator reports it to the user.
- Geant4 adapter version 0.21.0 -> 0.22.0 (`adapters/geant4/adapter.json`; `tests/adapters/test_geant4.py` asserts it,
  with a comment line), following the adapter convention that every behaviour change of an asset takes a new version.
- Committed records: rewritten by `$HUB/.hepstats/tmp/FIX-GEANT4-ASYM/derive_pairs.py` (outside the tree; output in
  `$HUB/.hepstats/FIX-GEANT4-ASYM/derive.txt`). For each record it checks that the file is in `g4common.write_json`
  form, that the f4-results file has one figure of merit with the table's value, that (minus + plus) / 2 equals the
  stored value exactly, and that coverage is 0.9 and the interval central. It then replaces the one component by the
  pair and writes with `write_json`'s serialization. A check afterwards: the 19 files differ from FORK only in
  `extension.data.uncertainties`, all validate (`contracts/validate.py`), and the output/ copies equal the
  recorded/ ones (run.py copies recorded/ into output/). Provenance (`created`, `versions.plugin` 0.38.0, code paths)
  is kept as written. A rerun would rewrite them, but needs Geant4. The ledger entry lists this as a gap.
- Docstring of `skills/hep-statistics/scripts/hep_statistics/formats.py`: its `one_sided` example (the Geant4 table)
  now says the tables wrote it until this fix. No code change there.
- Applicability conditions: none (adapter output format). Ledger: sci-fix entry below. No contract or schema change:
  `uncertainty_component` already allows any name; `gaussian` is an existing field.

### Consumers of the records and of the component name, and what happens to each

| Consumer | FORK | HEAD | Action |
|---|---|---|---|
| `hep_statistics.formats.read_dataset_record` / `asymmetric_pairs` / `require_symmetric` | one `one_sided` component; refused for symmetric use | one pair in `asymmetric`, `one_sided` empty; still refused for symmetric use | `test_format_readers.DatasetRecordRoundTrip.test_committed_example_records` now expects the pair (hep-statistics test); `asymmetric_record()` docstring updated (it uses `uncertainties[0].values`, which still exist) |
| `skills/hep-statistics/scripts/build_covariance.py dataset`/`series` (R9 F3) | committed tables refused (no time class: "time class None", exit 2); with a time class added, accepted: the half-sum entered C as a symmetric source (name has no side suffix) | refused (exit 2, rejected) unless both sides are `--exclude`d (`--exclude "<base> (+),<base> (-)"`); with both excluded it builds from the other components | new CLI test `test_format_readers.DatasetRecordRoundTrip.test_geant4_pair_is_refused_in_c_and_excludable_from_the_cli` (N6-CC500 with a time class and a symmetric `scale` component added: exit 2 unexcluded and with one side, exit 0 with both). No example or workflow runs build_covariance on these records |
| `adapters/hepdata/assets/hepdata_export.py` | `symerror` of the half-sum, label "statistical (+) replica spread, coverage 0.90" (exit 0) | `asymerror` {plus, minus: -minus}, label the base name (exit 0) | none; checked on N6-CC500 old/new. The sibling FIX-HEPDATA-EXPORT-LONE (lone-side refusal) does not fire: both sides present |
| `contracts/validate.py`, `tests/contracts/gate_verdicts.json` (`test_gate_verdict_snapshot`) | ok/strict_ok | ok/strict_ok (19 of 19 validate) | none |
| `contracts/dependencies.py` (simulated dataset chain, `test_simreco`, `test_simulated_dataset`) | as before | as before (no field it reads changed) | none |
| `contracts/design.py` f4, `evaluate_design.py f4`, examples `run.py` replay | read f4-results and the study record | unchanged (f4-results byte-identical) | none |
| examples `live.py` (design-minimal-spectrometer, design-search-j16), `adapters/geant4/tests/g4proto/s5_gates/f4_study.py` | call `table`; never read the component | a new run writes the pair | none |
| `tests.examples.test_design_minimal_spectrometer`, `test_design_search_j16` | pass | pass (run on the login node; see Verification) | none |
| `tools/scifix_advisories.py` scan | no advisory for it | SFA-2026-082 matches the old component name in a dataset-record | new advisory and matrix row |
| Docs: `skills/hep-detector/references/geant4-study-protocol.md`, `system-design-workflow.md`, `contracts/design.py` docstring, `adapters/geant4/assets/simreco/f4_results.schema.json` description, examples README | describe the f4-results uncertainty object ("statistical (+) replica spread", the quadrature sum), not the table component | still true | none |
| `CHANGELOG.md`, `VALIDATION.md`, `docs/validation/VALIDATION-vol1.md`, docs/dev records | historical mentions | append-only | new entries appended |
| release manifests | list the files' sha256 of past releases | historical | none |

### Sci-fix registration (mirrors R9's BUILD-COVARIANCE-ASYMMETRIC-PAIR-INDEPENDENT)

- Ledger id GEANT4-TABLE-ASYMMETRIC-INTERVAL-HALF-SUM, severity S2, correctness C1, discrimination D2, oracle kind
  behavioral, evidence test
  `tests/adapters/test_simreco.py::RecoTablePlumbing::test_table_keeps_the_interval_asymmetric`, parent e7fcb957a fail
  (assertion), fix f96276983 pass, env E6. C1 stays below the S2 minimum C2 (listed by `scifix_ledger.py report` under
  `below_minimum`): the oracle is the f4-results interval of the same call, no independent kind. No `review`.
- Advisory SFA-2026-082 (id allocated by the orchestrator): format /2, artifact type `dataset-record`, match
  `extension.data.uncertainties[*].name` eq "statistical (+) replica spread, coverage 0.90" (only `geant4_run.py
  table` writes that name), `no_trace` possibly-affected. Affected from 0.39.0 (introduced 2d86c2f84), fixed_commit
  f96276983. Acceptance-matrix row: in range 0.40.0, out of range 0.30.0, positive/negative by name.
- Merge with FIX-HEPDATA-EXPORT-LONE (SFA-2026-081): this package's matrix row is inserted after SFA-2026-078, two
  entries away from the lines the sibling changes. Because the advisory has an artifact type and no `outputs`,
  `test_scifix_advisories.StricterCheck.test_scripts_without_artifacts_are_listed_apart` needs no edit: this package
  does not touch `tests/tools/test_scifix_advisories.py`. Both packages append a ledger entry at the end of `fixes`
  and a CHANGELOG and VALIDATION entry (append targets).

## Verification

- Baseline (FORK e7fcb957a): static `$HUB/.hepstats/FIX-GEANT4-ASYM/baseline/check-run-2026-12-13T134817Z.json`
  (login node, lrun): 30 pass, 2 skip (--no-cli), 0 fail. Units `baseline/units.txt`: test_simreco,
  test_format_readers, test_hepdata_export, test_scifix_advisories, test_scifix_ledger, test_simulated_dataset,
  test_gate_verdict_snapshot: 107 tests OK (5 skipped).
- Tests:
  - new `RecoTablePlumbing.test_table_keeps_the_interval_asymmetric`. It runs `geant4_run.main(["table", ...])` in
    process on the fake element_sim fixture, with `RS.fom_result` wrapped to make the interval asymmetric (minus /2,
    plus x1.5). It asserts that the table's components are exactly the pair of the f4-results interval (plus first,
    `gaussian: false`), that the printed result equals f4-results, that the table validates, and that `formats` lists
    one pair and nothing one-sided.
  - Parent: the test file copied into a full checkout of e7fcb957a (temporary index + checkout-index,
    `$HUB/.hepstats/tmp/FIX-GEANT4-ASYM/parent`) fails by assertion: one component 5.80381957652554e-05 = (2.90190978826277e-05
    + 8.70572936478831e-05) / 2. It passes at f96276983.
  - Other outputs identical: `table_outputs.py` / `compare_outputs.py` (`$HUB/.hepstats/tmp/FIX-GEANT4-ASYM/`) run the
    same fixture chain at FORK and HEAD in the same work directory: the momentum-resolution-core table call with
    f4-results, geometry and a variation, and the refused charge-confusion-rate call. The printed JSON of both calls
    is byte-identical. The f4-results file and every table field other than `extension.data.uncertainties` are
    identical up to the sha256 of the input reco record. The run and reco records differ between the two checkouts
    in geant4_run.py's path and sha256 (which the fix changes), and in the sha256 and version of the test's fake
    element_sim binary (`a5c5e6ef...` vs `000b67b8...`; built per checkout, not from the fix). The FORK component equals
    (minus + plus) / 2 of the HEAD pair.
  - Targeted at HEAD (login node, lrun): test_simreco, test_format_readers, test_hepdata_export, test_geant4,
    test_simulated_dataset, test_gate_verdict_snapshot: 108 tests OK (11 skipped; the 6 test_geant4 skips need a
    Geant4 installation). test_scifix_advisories, test_scifix_ledger, test_scifix_schemas,
    test_f_s12_misc_tof_tail_sensitive, test_simulation_s1_evidence, test_g4sim_digi_scifix_oracles: 78 OK.
    test_run_required_backends, test_statistics_evidence, test_shipped_links: 13 OK.
    tests.examples.test_design_minimal_spectrometer: 9 OK (98.5 s).
- Step-7 checks at HEAD abe37f7f3: append-only CHANGELOG/VALIDATION ok; signed-off sci-fix entries changed: none;
  path join into left-out folders: none; `check_wiring.py --since FORK`, `skill_scripts.py --check`,
  `reference_inventory.py --check`, `capability_map.py --check`, `insert_interpreter_guard.py --check`: exit 0;
  `contracts/validate.py` on the 19 records: ok; `scifix_advisories.py check`: passed (75 advisories);
  `scifix_ledger.py report`: passed (new entry only under below_minimum, C1D2); `check_naming.py --base
  BASE_COMMIT`: passed.
- Round r2 (after review r1, working tree before its commit): the 19 records re-derived from FORK with the new base
  (differ from FORK only in `extension.data.uncertainties`, names as expected, output/ == recorded/, 19 of 19
  validate). Targeted (lrun): test_simreco, test_format_readers (with the new CLI test), test_hepdata_export,
  test_geant4, test_simulated_dataset, test_gate_verdict_snapshot, test_scifix_advisories, test_scifix_ledger,
  test_scifix_schemas, test_run_required_backends, test_statistics_evidence, test_shipped_links,
  test_build_covariance: 203 tests OK (12 skipped). FORK-vs-HEAD table comparison rerun at HEAD: same result.
  Step-7 checks: append-only ok; scifix_advisories check passed; scifix_ledger report passed; check_wiring,
  skill_scripts, reference_inventory, capability_map, interpreter guard: exit 0; check_naming --base: passed.
- Full checks (step 7/10 campaigns at FORK e7fcb957a and HEAD d3f1e97e0; Batch runs):
  - static-head: 30 pass, 2 skip, 0 fail, the same as the FORK baseline (30/2/0).
  - test_batch_privacy: ok at FORK (privacy-fork) and at HEAD (privacy-head).
  - Units, per module, FORK vs HEAD (742 modules, pilots included; `$HUB/.hepstats/FIX-GEANT4-ASYM/units-compare.json`):
    no HEAD-only failure.
    - skills.hep-computing.assets.event-display.test_page: "NO TESTS RAN" on both sides (the known hyphenated folder
      module).
    - tests.contracts.test_tool_contract: FORK only, `ShippedScopeTests.test_shipped_scopes_pass` (scope
      fixed-execution) failed in chunk c0023 on the FORK side. It passes at HEAD in the campaign. Rerun of the same
      command (`contracts/tool_contract.py --scope contracts/tool_scopes/fixed-execution.json`) in the FORK run
      worktree on the login node: exit 0, status pass. Transient, not touched by this package.
    - Test counts differ only where this package adds a test: test_simreco 17 -> 18, test_format_readers 20 -> 21.
  - Scan of all 66 chunks: no NUL bytes, every JSON parses, every module log ends with OK or FAILED (except the
    event-display test_page, "NO TESTS RAN" on both sides), no timeout, font or kill message.
  - Drains: see Batch runs; no evidence was used before its 2-h window closed.
- Earlier plan (step 7/10 campaigns, after review): units at FORK and HEAD over the module list below, static at HEAD,
  batch-privacy (FORK and HEAD).
- Module list (brief-common rule; `$HUB/.hepstats/FIX-GEANT4-ASYM/modlist2.py`, the SEL-5 copy of the R10b/INF-3 v2
  script, run on `git diff --name-only e7fcb957a abe37f7f3` with T2-F1's `fixed.list`): 743 modules in
  `modlist2.tsv` (55 class 1, 633 class 2, 41 class-3 globs, 9 --help runners, 5 fixed). It holds the glob and
  tree-walk readers test_extract_names (all skills), test_skill_scripts, test_theory_routing, test_cosmic_ray_flux and
  test_coupled_backgrounds_m4, as well as test_batch_privacy and both examples tests. Excluded, 182
  (`modlist2.excluded.tsv`): 66 profile tests of registered profiles (static profile-tests check, ruling 2026-12-07)
  and 116 with no edge. A hand trace of the excluded modules for import_module/run_module/run_path/
  spec_from_file_location found only tests.adapters.test_calo_scenarios. It loads t08_scenarios
  (adapters/calo-cluster), which imports calo_recipe and reaches none of the changed files. Timing: the units campaigns
  run 742 modules (the 743 without tests.adapters.test_batch_privacy, run as its own single-chunk campaigns
  privacy-fork/privacy-head). The per-module MAX table (`$HUB/.hepstats/FIX-GEANT4-ASYM/tmax.json`, built by
  `tmax_build.py`, a copy of the FIX-GATE3 approver's script) takes every tmax*.json under .hepstats/tmp and every
  .summ outside tmp, with the 12 copies of the three killed:600 placeholders dropped, and module_timings.json as
  fallback. Every module has an entry. Pessimistic total about 45,853 s per side. 31 modules are over 300 s; the
  largest is tests.skills.hep_statistics.test_propagation_fit_m1, 924 s. `order_max.py` places them one per chunk,
  in 33 chunks of 23 (`units.ch23.list`); the largest chunk estimate is 1,408 s (c0000). The pilots ran c0000 in
  393 s (FORK) and 318 s (HEAD), max RSS 134 MB, all 23 modules ok.

## Independent review

- r1 (fresh context, 2026-12-13, `$HUB/.hepstats/tmp/review-FIX-GEANT4-ASYM-r1/review-r1.md`): ACCEPT-CONDITIONAL.
  - C1 (the base name had a comma; `--exclude` cannot name it): fixed. The base is "statistical and replica spread
    (coverage 0.90)"; the 19 records are re-derived from FORK with the same script. test_simreco,
    test_format_readers, the advisory_matrix negative, the ledger title, CHANGELOG and VALIDATION use the new name.
    New CLI test of the exclusion. The advisory remedy names the `--exclude` form.
  - C2: corrected. The FORK build_covariance behaviour (refused for no time class; half-sum in C only with one added)
    is stated in the record, CHANGELOG, VALIDATION and advisory. The advisory bias is stated per figure of merit
    (the shorter side overstated: the lower side for charge-confusion-rate, the upper side for
    tracking-selection-efficiency). "Other outputs identical" names the fixture-binary sha256/version difference
    (record, VALIDATION, ledger note).
  - N1 (no upper clip at 1 for counting efficiencies), N2 (kind statistical for a component with the replica spread):
    pre-existing, adapter owner, outside scope; not changed. N3 (merge with FIX-HEPDATA-EXPORT-LONE): noted for block 3.
- r2 (fresh context, `$HUB/.hepstats/tmp/review-FIX-GEANT4-ASYM-r2/review-r2.md`): ACCEPT. Handled in step 9 with no
  further review (orchestrator): C3, 0f701a761 added to the ledger entry's `commits.follow_up` and the note says the
  shipped name comes from it; N4, the second test method named under Test timings; N5, the advisory remedy says that
  the exclusion builds only when the record has other components.

## Test timings and optional modules

- No new test module. Two test methods added: tests.adapters.test_simreco.RecoTablePlumbing.test_table_keeps_the_interval_asymmetric
  (about 8 s) and tests.skills.hep_statistics.test_format_readers.DatasetRecordRoundTrip.test_geant4_pair_is_refused_in_c_and_excludable_from_the_cli
  (three build_covariance.py subprocess calls; both together 10.9 s in review r2's run). No module needs pyhf or ROOT.

## Batch runs

| request | kind | commit | campaign | Slurm job ids | states | merged | verdict |
|---|---|---|---|---|---|---|---|
| FIX-GEANT4-ASYM-static-head-2 | full (check) | d3f1e97e0 | static-head | 8373470 (wn11, 450 s) | done | complete, closed | 30 pass, 2 skip, 0 fail (baseline at FORK: 30 pass, 2 skip) |
| FIX-GEANT4-ASYM-privacy-fork-4 | single chunk | e7fcb957a | privacy-fork | 8373652 (wn11, 227 s) | done | complete, closed | test_batch_privacy ok |
| FIX-GEANT4-ASYM-privacy-head-6 | single chunk | d3f1e97e0 | privacy-head | 8373758 (wn11, 212 s) | done | complete, closed | test_batch_privacy ok (same as FORK) |
| FIX-GEANT4-ASYM-units-fork-8 | pilot c0000 | e7fcb957a | units-fork | 8373795 (wn11, 393 s) | done, 23/23 ok | merged with the full | below |
| FIX-GEANT4-ASYM-units-head-10 | pilot c0000 | d3f1e97e0 | units-head | 8373945 (wn19, 318 s) | done, 23/23 ok | merged with the full | below |
| FIX-GEANT4-ASYM-units-fork-12 | full c0001-c0032 (1 CPU, 2000 MB, 1 h; same config hash 8ee22c9a75df) | e7fcb957a | units-fork | 8374249 (wn11, wn19, wn20; chunk max 416 s) | 33/33 done (pilot included), 7,907 s, about 2.2 core-hours | complete, 33 of 33, closed 18:12:49Z | 742 modules: 740 ok, 2 failed (event-display test_page, tool_contract), 0 timed out |
| FIX-GEANT4-ASYM-units-head-14 | full c0001-c0032 (1 CPU, 2000 MB, 1 h; same config hash 68a3c5ed0307) | d3f1e97e0 | units-head | 8374366 (wn11, wn19, wn20; chunk max 556 s) | 33/33 done (pilot included), 8,942 s, about 2.5 core-hours | complete, 33 of 33, closed 18:44:01Z | 742 modules: 741 ok, 1 failed (event-display test_page), 0 timed out |

Scan of the collected chunks (2026-12-13 17:13Z): no NUL bytes, every JSON parses, every module log ends with OK or
FAILED, no timeout, font or kill message. The 2-h drain windows end at 18:00:43Z, 18:15:34Z, 18:27:21Z, 18:38:24Z
(wn11) and 18:48:35Z (wn19); no drain event on either node at the scan.
Units fulls (pilots included): last chunk ends units-fork wn19 18:09:52Z, wn20 18:11:37Z, wn11 18:11:44Z; units-head
wn19 18:40:26Z, wn11 18:41:34Z, wn20 18:42:44Z. The last 2-h window closed at 20:42:44Z. Drain check at 20:43:10Z:
`sacctmgr show event start=2026-12-13T16:00` lists no event for wn11, wn19 or wn20; `sinfo -R` lists none of them
(states mixed, mixed, idle). No chunk is suspect; every campaign's evidence is used only after its window closed. The runs are at d3f1e97e0; later commits
change only this record (docs/dev, development record).

## Open issues

- None needing the user. Noted: the regenerated example records keep their original provenance (created
  2026-10-24, plugin 0.38.0); a Geant4 rerun would refresh it.

# FIX-VALIDATION-VOLUMES Split VALIDATION.md into volumes under the 2 MiB per-file limit

- Spec: orchestrator fix package (no Part B section); implements the user decision of 2026-12-07, "Split into volumes
  (Recommended)", a one-time A4 #9 exception to A2 point 6 for VALIDATION.md; procedure per A3
- Branch / FORK: hepstats/fix-validation-volumes / fa7345440
- Status: done (ready for review); step-8 review ACCEPT (2026-12-08), record notes N1-N9 handled below

## Current state check
- `tools/check_packaging.py` `MAX_BYTES = 2 * 1024 * 1024` (2,097,152); `VALIDATION.md` at FORK: 2,143,662 bytes,
  19,051 lines, 407 `## ` sections, SHA-256 `2664f99c408ca3a4aa2095710d92e749ec9ee23676de8d2d851efba66569ec9f`.
  `packaging_scan` fails with `large-file` at FORK (also recorded by FIX-AUDIT-TIMEOUT's static campaigns).
- VALIDATION.md at BASE_COMMIT f687d6425 (17,962 lines, 2,053,012 bytes) is a byte prefix of the FORK file; the task's
  sections start at FORK line 17964 (`HEPSTATS-R4-ROUTING`), after a blank line 17963.
- Header (lines 1-31): title `# VALIDATION — hep-research 0.3.0`, Scope, Environments table (E1, E2, E3, E4, E-crprop,
  E6; "Each entry names one of these unless it says otherwise"), aggregate command. No relative Markdown link and no
  reference definition anywhere in the file (`grep -noE "\]\([^)]+\)"` minus `http`: 0).
- Search commands: `grep -rn "VALIDATION" --include=*.py .` outside docs/dev (236 lines), the same for `.json` and
  `.md`; `grep -rnE "[\"'/]VALIDATION(\.md)?[\"']|VALIDATION\.md\"|validation\.md" --include=*.py`;
  `grep -rnoE "\]\([^)]*VALIDATION[^)]*\)" --include=*.md` (links); `grep -rn "VALIDATION\.md#"` (anchored links: 0
  anywhere, CHANGELOG and docs/dev included); scans of `docs/` by tools (`check_instruction_text`,
  `reference_inventory`, `check_retired_names`, `check_layering`, `check_host_neutral`).
- Reader inventory and classification (what each needs):

| Reader | Needs | Action |
|---|---|---|
| `tests/adapters/test_photon_likelihood_records.py` `validation_section()` | section text `PHOTON-LIKELIHOOD-T09` (now vol2) | read `validation_volumes.text()` |
| `tests/adapters/test_calo_records.py` `validation_section()` | section text `CALO-CLUSTER-T08` (vol2) | same |
| `tests/adapters/test_acts_tracking.py` (job-of-record test) | section text `ACTS-TRACKING-T07` (vol2) | same |
| `tests/tools/test_scifix_ledger.py` `StructuredDiscrimination` | the set of `## ` section names (records' `validation` keys; vol1/vol2) | same |
| `tests/skills/test_doc_consistency.py` `CommunicationEvalRow` | every `` `live-…` `` run id in the record (latest in vol1) | same |
| `tests/skills/test_reference_links.py` | `VALIDATION.md` as an always-known name; anchors of linked files | anchors into VALIDATION.md resolve across volumes (`record_anchors`) |
| `docs/dev/cr-propagation/workflow_check.py`, `docs/dev/cr-flux-fits/workflow_check.py` `check_acceptance` | section text `CRPROP-ACCEPTANCE` (vol1), `CRFLUX-ACCEPTANCE` (vol2) | read every volume (inline: standard library only, runs against another plugin root) |
| `tools/check_retired_names.py` `HISTORY` | path prefix of history files not scanned | add `docs/validation/` |
| `tools/reference_inventory.py` `RECORDS` | exclusion of records from mention counts | none: `docs/` is excluded as a whole |
| `tools/check_instruction_text.py` `SCOPE` | scanned paths | none: `docs/` is in scope, so the moved text stays scanned (passes) |
| `tools/check_packaging.py` | per-file limit, README size statement, links | none (limit unchanged; no drift) |
| `README.md` line 402 (link + "sections `ACTS-TRACKING-T07` to `RECO-SIX-CRITERIA`") | pointer into moved sections | link vol2 |
| `docs/capability-matrix.md` line 18 (E1 evidence link) | pointer into moved header/acceptance | link vol1 |
| `README.md` lines 6, 413; `CHANGELOG.md` line 3; root `README.md` line 49 | the record as a whole | none (VALIDATION.md is the index and current volume; CHANGELOG is append-only) |
| about 215 Python comment/docstring/string mentions (examples, adapters, skills, tests, fixtures, e.g. `"rule": "VALIDATION.md CRFLUX-F1C F1C-R10"`), JSON notes (adapter.json, capability-map.json, sci-fix ledgers, fixtures, release manifests), shipped docs ("`VALIDATION.md` section CRPROP-K1") | a section name of the record (pointer string) | none: the index lists every section name per volume, and `validation_volumes.py --section NAME` prints its file |
| `release-manifests/*.json` | released trees' file lists | none (regenerated at release; volumes are listed then) |

- Differences from the task message: there are no `VALIDATION.md#anchor` links today, so no shipped link needed an
  anchor update; the link checker change is preventive (with a planted test). Two docs/dev development scripts
  (`workflow_check.py`) are readers; they are code that has been edited after creation (not records), so they were
  changed minimally.

## Scope
(a) As specified. One shared helper (`tools/validation_volumes.py`); every reader that searches content uses it,
except the two docs/dev `workflow_check.py` scripts, which inline the same three-line read because they are
standard-library-only checkers run from the integration copy against another branch's plugin root (which may predate
the helper). No append-only record is rewritten: CHANGELOG gains an entry (0 lines removed); VALIDATION.md loses only
the moved lines; no pre-existing docs/dev record changes.

## Design
- Split points (at `## ` boundaries, in order): vol1 = FORK lines 1-9324 (header + `Acceptance criteria` …
  `0.58.0 release check`, 289 sections, 1,017,563 B); vol2 = 9325-17963 (`ACTS-TRACKING-T07` … `SIMCAL-P3-PRODUCTS`,
  78 sections, 1,035,450 B); VALIDATION.md = preamble + 17964-19051 (`HEPSTATS-R4-ROUTING` …
  `HEPSTATS-FIX-AUDIT-TIMEOUT`, 40 sections, 90,649 B), then this package's section. Margin: about 1.06 MB per volume.
  vol2 starts at `ACTS-TRACKING-T07`, near the byte midpoint, so the README's "sections `ACTS-TRACKING-T07` to
  `RECO-SIX-CRITERIA`" lie in one volume.
- Why this task's sections stay in VALIDATION.md: packages in flight append at the end of the FORK file, and that
  end is still the end of VALIDATION.md, not inside vol1 or vol2. Procedure when a later branch is merged after this
  one: its appended section and this branch's sections conflict at the end of VALIDATION.md. Resolve by union into
  the current volume (keep both appended sections, in merge order). Nothing from vol1 or vol2 is duplicated, because
  the other branch never touches the moved lines. Block 3 compares against the merge base, so after this branch is in
  the integration branch, a later branch's own diff to VALIDATION.md is append-only again.
- Header in vol1 (choice asked for): the header moves with lines 1-31 into vol1, so the verbatim proof is a plain
  `cat vol1 vol2 <body>`, and the preamble of VALIDATION.md points to vol1's Environments table ("Each entry in every
  volume, this one included, names one of these environments unless it says otherwise"). Keeping the header in
  VALIDATION.md instead would put it out of order (header, then vol1, vol2), so the cat proof would need a reorder, and
  vol1 would need an inserted pointer line, which is not a verbatim move.
- Preamble (new lines, between `<!-- validation-volumes:begin -->` and `<!-- validation-volumes:end -->`, then one blank
  line): title `# VALIDATION — hep-research (current volume)`, table of volumes (links, contents, section counts),
  Environments pointer, section names per volume (`vol1: …`, `vol2: …`), dated decision with the pre-split SHA-256 and
  the rule for the next volume. 9,434 B (corrected from 9,412 B, review N2). `body()` strips exactly this.
- Helper `tools/validation_volumes.py`: `volumes()`, `record_files()`, `body()`, `preamble()`, `text()`,
  `section_name()`, `section_names()`, `file_with_section()`; CLI (`--root`, `--section`), exit 0/1/2.
- Shipping: `docs/validation/` is under the shipped `docs/` (not export-ignored); VALIDATION.md was shipped, so the
  volumes are too. Net change: +3 files, about +19 KB; README size statement unchanged (check_packaging no drift).
- Byte-for-byte check, choice: a recorded SHA-256 and length of the FORK file in the test (prefix of the combined
  record), rather than a one-off step-7 check. Reasons: it runs without git history (shallow CI clones), it keeps
  guarding the frozen volumes against edits after this package, and as a prefix check it holds while sections are
  appended and after a later verbatim split. The one-off proof is also recorded (Verification).

## Verification
- Verbatim proof (split commit 951f9d61f, plugin folder):
  `F=fa7345440; cat docs/validation/VALIDATION-vol1.md docs/validation/VALIDATION-vol2.md <(sed '1,/validation-volumes:end/d' VALIDATION.md | sed '1d') | cmp - <(git show $F:plugins/hep-research/VALIDATION.md) && echo IDENTICAL`
  prints IDENTICAL; both sides SHA-256 `2664f99c408ca3a4aa2095710d92e749ec9ee23676de8d2d851efba66569ec9f`.
  At HEAD the same concatenation begins with these 2,143,662 bytes and continues with this package's section only.
- Append-only check (A3.1) on the branch: `git diff --numstat fa7345440 HEAD -- CHANGELOG.md VALIDATION.md`:
  CHANGELOG 18 added / 0 removed; VALIDATION.md 17,962 removed, all of them in the volumes (17,963 moved lines; git
  pairs the moved blank line 17963 with the preamble's last line). Block 3 refuses this as planned; merge under the
  recorded A4 #9 exception.
- Baseline: the FORK static result is known from FIX-AUDIT-TIMEOUT's static campaigns (29 pass / 1 fail
  `packaging_scan` VALIDATION.md large-file / 2 skip); this package's own FORK and HEAD campaigns are prepared (Batch
  runs).
- Tests (login node, quick feedback, at 951f9d61f): 24 modules OK — test_validation_volumes (12, new),
  test_reference_links (6, one new), test_doc_consistency, test_scifix_ledger, test_calo_records,
  test_photon_likelihood_records, test_acts_tracking (142, 35 skips), test_check_retired_names, test_shipped_links,
  test_check_packaging_size, test_check_packaging_rules, test_reference_inventory, test_check_instruction_text,
  test_check_wiring, test_check_ownership, test_adapter_declarations, test_calo_stated_text,
  test_photon_likelihood_stated_text, test_pyproject, test_applicability_contracts, test_python_compat,
  test_g4sim_digi_packaging_scan, test_contracts, test_ci_plan.
- Static tools (login node): check_packaging ok (5,899 files, 0 findings); check_wiring `--since 9f95ea549` and
  `--since fa7345440` pass; reference_inventory regenerated (no change) and `--check` pass; check_instruction_text,
  check_retired_names, check_layering, check_host_neutral, capability_map `--check`, skill_scripts `--check`,
  insert_interpreter_guard `--check` pass; check_naming `--base f687d6425` pass after renaming a test class `Helper`
  (forbidden whole name) to `ReaderFunctions`. `workflow_check.py acceptance` (cr-propagation, cr-flux-fits): ok,
  frozen sha256 found in the moved sections.
- Path-join check: the only new path literal in shipped Python is `docs/validation` (shipped).

- What guards the volumes (review N6): block 3, the A3.1 step-7 append-only check and the merge resolver look only at
  `CHANGELOG.md` and `VALIDATION.md`. An edit to `docs/validation/VALIDATION-vol*.md` is caught only by
  `tests/tools/test_validation_volumes.py` (the recorded SHA-256 of the pre-split record as a prefix of the
  combined text).
- Rerun logs (review N9): the login-node FORK rerun of test_no_bytecode and test_check_packaging_size, through
  `hepstats_job.py modules` from `run-FIX-VALIDATION-VOLUMES-units3-fork`, is kept at
  `$HUB/.hepstats/FIX-VALIDATION-VOLUMES/rerun-fork/` (both module logs and `out.json`: 2/2 modules OK, 1 + 28
  tests). The step-8 reviewer reran both modules on their own from the same run worktree (29 tests OK in 248.9 s;
  the worktree stayed clean; `$HUB/.hepstats/reviews/FIX-VALIDATION-VOLUMES-step8.md`, section 4).

## Independent review
2026-12-08, run by the orchestrator (step 8): ACCEPT, no blocking findings
(`$HUB/.hepstats/reviews/FIX-VALIDATION-VOLUMES-step8.md`). Record notes, all handled in this record-only commit:
- N1: FORK's VALIDATION.md has 19,051 lines, not 19,052; the current body is FORK lines 17964-19051. Corrected
  above. The VALIDATION section's line count is corrected by an appended line, not an edit.
- N2: preamble 9,434 B. Corrected above.
- N3: Status line updated.
- N6: what guards the volumes is now stated (Verification).
- N7: "merge cleanly" replaced with the merge procedure (Design).
- N9: rerun log path added (Verification).
- N4, N5: follow-ups under Open issues.

## Test timings and optional modules
- New module `tests.tools.test_validation_volumes`: about 0.2 s (login node). No pyhf or ROOT.

## Deferred metamorphic tests
None (no executable statistical behaviour changed).

## Batch runs
Prepared 2026-12-07 with block 5, not submitted. Module list `$HUB/.hepstats/FIX-VALIDATION-VOLUMES/units.list`
(24 modules; every module touched or reading validation text, README, the capability matrix, CHANGELOG or packaging).
FORK fa7345440, HEAD ca2aa7320.

| request | kind | commit | campaign | resources | max core-hours |
|---|---|---|---|---|---|
| FIX-VALIDATION-VOLUMES-static-fork-1 | full (check) | fa7345440 | static-fork | 8 CPU, 16000 MB, 2 h; `--layout static --shards 1 --jobs 2` | 48 |
| FIX-VALIDATION-VOLUMES-static-head-2 | full (check) | ca2aa7320 | static-head | same | 48 |
| FIX-VALIDATION-VOLUMES-units-fork-3 | pilot (c0000) | fa7345440 | units-fork | 1 CPU, 2000 MB, 1 h | 17 |
| FIX-VALIDATION-VOLUMES-units-head-4 | pilot (c0000) | ca2aa7320 | units-head | same | 17 |

Pilot chunk c0000 = test_validation_volumes (absent at FORK), test_reference_links, test_acts_tracking (about 15 s,
long enough for one MaxRSS sample). No completed pilot of this module set existed. Full requests for c0001-c0007
follow the pilots.
Results of the first four (collected by the orchestrator, 2026-12-07):
- static-fork-1 (job 8228536, 7:40) vs static-head-2 (job 8228583, 6:58): FORK 29 pass / 1 fail / 2 skip, HEAD
  30 / 0 / 2. Check by check the only difference is `packaging_scan`: fail at FORK (VALIDATION.md large-file,
  2,143,662 bytes; 5,896 files scanned), pass at HEAD (no finding; 5,901 files). The skips are
  `claude-plugin-validate` and `codex-plugin-load` at both.
- units pilots, chunk c0000 (FORK job 8228637, 32 s, max RSS 186 MB; HEAD job 8228710, 26 s, max RSS 226 MB):
  test_acts_tracking 142 tests OK (35 skips) at both (20.4 s / 15.1 s); test_reference_links 5 OK at FORK, 6 OK at
  HEAD (the new planted volume test); test_validation_volumes absent at FORK (ModuleNotFoundError, expected), 12 OK at
  HEAD.

Module-list coverage rule (approvers' rule, 2026-12-07). The list contains: (1) named readers of every changed file,
joined-path forms included (`ROOT / "docs" / "capability-matrix.md"`, `"docs/maintenance.md"`, `ROOT / "README.md"`,
CHANGELOG, VALIDATION); (2) modules whose static import closure reaches a changed .py (changed tests, the new
`tools/validation_volumes.py`, `tools/check_retired_names.py`); (3) whole-tree scanners and copiers. The first list
(24 modules, campaigns units-fork/units-head) missed: test_acts_fake_rate (imports test_acts_tracking),
test_companion_independence (reads the plugin README), test_documented_output_claims (reads the capability matrix),
and the whole-tree scanners test_batch_privacy, test_check_layering, test_reference_soft_budget,
test_subprocess_timeouts, test_constant_literals, test_no_bytecode, test_handoffs (`PLUGIN.rglob` over .md/.py/.json)
and test_identity_and_versions (bundle listing of the whole tree). So no full runs of the first list; both pilots
were re-prepared with the corrected list `$HUB/.hepstats/FIX-VALIDATION-VOLUMES/units2.list` (35 modules, 12 chunks
of 3; chunk c0000 = test_validation_volumes, test_batch_privacy, test_acts_tracking, about 130 s recorded, so the
pilot runs well over the 15 s MaxRSS sampling interval):

| request | kind | commit | campaign | resources | max core-hours |
|---|---|---|---|---|---|
| FIX-VALIDATION-VOLUMES-units2-fork-5 | pilot (c0000) | fa7345440 | units2-fork | 1 CPU, 2000 MB, 1 h | 25 |
| FIX-VALIDATION-VOLUMES-units2-head-6 | pilot (c0000) | ca2aa7320 | units2-head | same | 25 |

Exclusions, with reasons: modules that only mention VALIDATION or CHANGELOG in comments or docstrings (about 25,
e.g. test_cr_propagation, test_propagation_fit, test_p2_slim_fit; none opens the files); readers of other READMEs
(skill, example, core/blinding READMEs: test_worked_example, test_summary_uproot_c4, test_diagrams,
test_blinding_residual) or tests that write a README into a temporary tree (test_extract_names); modules that name
maintenance.md only in comments (test_anisotropy_weighted_covariance, test_simcal_vmodel_infer; test_release_manifest
matches a git config key); test_skill_names and hep_detector/test_reference_links (name the files in text, no import);
tree scanners limited to their own adapter folders (test_photon_likelihood*, test_calo_cluster, test_destriper),
to .csv/.json under fixed tops (test_input_inspector), to named files (test_e6_harness_carried, test_g4sim_inventory),
or to copies of example and profile folders (test_geant4_a1, test_outputs_keep_their_version), none of which this
branch changes.

Correction (2026-12-07, after the approver's REJECT of units2-fork-5 and units2-head-6 on item 7; both rejected at
approval, not run): the units2 list said the changed `docs/dev/*/workflow_check.py` had no unittest module, which was
wrong. `docs/dev/cr-propagation/test_workflow_check.py` exists at FORK and HEAD and runs the changed
`docs/dev/cr-propagation/workflow_check.py` (`CHECKER = Path(__file__).resolve().parent / "workflow_check.py"`).
Search of every test module outside `tests/` (`git ls-files | grep -E '(^|/)test_[^/]*\.py$' | grep -v '^tests/'`:
docs/dev, 75 profile test modules under `profiles/*/*/tests/`, `skills/hep-computing/assets/event-display/test_page.py`)
for readers of the changed files (workflow_check, VALIDATION, CHANGELOG, README.md, capability-matrix, maintenance.md,
check_retired_names, validation_volumes, the changed test modules): one reader, test_workflow_check; the only other
hit, `profiles/theory/dis-parton-model/tests/test_prediction.py`, reads its own profile's README.md and index.md (not
changed). `docs/dev/cr-flux-fits/` has no test module; its `workflow_check.py acceptance` was run on the login node
(ok). Job-entry form: the module is listed as the dotted name `docs.dev.cr-propagation.test_workflow_check` (written
`docs:dev:cr-propagation:test_workflow_check` in `--list`). A path form does not work with this job entry: on a
login-node run from the detached run worktrees it raised FileNotFoundError, because the module name becomes the
log-file name (`records/<chunk>/<name>.log`) and the slashes name missing folders. The dotted form, run by
`hepstats_job.py modules` from `run-FIX-VALIDATION-VOLUMES-units2-fork` and `-head` with the output in a scratch
folder: 2/2 modules OK at both commits (test_workflow_check 3 tests OK, test_check_retired_names 3 OK); both run
worktrees stayed clean (`git status --porcelain --untracked-files=all` empty). Corrected list
`$HUB/.hepstats/FIX-VALIDATION-VOLUMES/units3.list` = units2 plus test_workflow_check (36 modules, 12 chunks of 3,
same list at FORK and HEAD; c0000 unchanged), throttle 12:

| request | kind | commit | campaign | resources | max core-hours |
|---|---|---|---|---|---|
| FIX-VALIDATION-VOLUMES-units2-fork-5 | pilot | fa7345440 | units2-fork | rejected at approval (item 7), not run | - |
| FIX-VALIDATION-VOLUMES-units2-head-6 | pilot | ca2aa7320 | units2-head | rejected at approval (item 7), not run | - |
| FIX-VALIDATION-VOLUMES-units3-fork-7 | pilot (c0000) | fa7345440 | units3-fork | 1 CPU, 2000 MB, 1 h; throttle 12 | 25 |
| FIX-VALIDATION-VOLUMES-units3-head-8 | pilot (c0000) | ca2aa7320 | units3-head | same | 25 |
| FIX-VALIDATION-VOLUMES-units3-fork-9 | full c0001-c0011 | fa7345440 | units3-fork | 1 CPU, 1000 MB, 30 min | 13 |
| FIX-VALIDATION-VOLUMES-units3-head-10 | full c0001-c0011 | ca2aa7320 | units3-head | same | 13 |

units3 pilots, chunk c0000 (collected by the orchestrator, 2026-12-07; the superseded units-fork/units-head campaigns
were closed in the ledger by the orchestrator):

| module | FORK job 8237723 | HEAD job 8237804 |
|---|---|---|
| test_validation_volumes | absent (ModuleNotFoundError), expected | 12 OK, 0.3 s |
| test_batch_privacy | FAILED 1/4, 181.2 s: `test_planted_account_fails_the_packaging_check` (its clean copy of the tree fails `check_packaging.py` on VALIDATION.md large-file, 2,143,662 bytes; the defect this package fixes) | 4 OK, 236.1 s |
| test_acts_tracking | 142 OK (35 skips), 19.9 s | 142 OK (35 skips), 18.6 s |
| chunk | 214 s elapsed, max RSS 351 MB | 280 s elapsed, max RSS 376 MB |

Sizing of the full requests (c0001-c0011, the same at FORK and HEAD):
- Memory 1000 MB: the pilots ran 214 s and 280 s, well above the 15 s MaxRSS sampling interval, so the peaks (351 and
  376 MB) are reliable. They come from test_batch_privacy, which copies the tracked tree and runs check_packaging.
  Correction (approver's note, 2026-12-08): remaining chunks do copy part of the tree. test_no_bytecode (c0003)
  copies skills/, core/, contracts/, adapters/ and profiles/, and packaging scans run in c0003, c0004 and c0010. That
  is the same kind of work that produced the pilot peak, so 1000 MB (about 2.7x the larger peak) is still adequate.
- Time 30 min: c0000 has 132.5 s of recorded CI module time and took 214-280 s, about 1.6-2.1x. The largest
  remaining chunk is c0003 (test_no_bytecode 110.0 s, test_check_retired_names 4.5 s, test_shipped_links 2.0 s =
  116.5 s recorded), so about 245 s at 2.1x. Cold-cache tree walks can add more: test_check_retired_names took about
  132 s on a cold run worktree on the login node, compared with 4.5 s recorded. That gives at most about 6.5 min, so
  30 min is about 4.6x headroom. Every other chunk has 25 s or less recorded.
- Throttle 12 (at most 11 chunks run), max 25 jobs, 13 core-hours per campaign.
- Comparison notes (approver, 2026-12-08), to apply when the full runs come back:
  - test_g4sim_digi_packaging_scan (c0010) briefly writes two probe files into the run worktree. A packaging or tree
    scanner that fails in c0003 or c0004 is checked against that before it is counted as a FORK/HEAD difference.
  - Known condition at FORK: tests.examples.test_geant4_thin_silicon fails with tool-digest drift (from FIX-STATUSES;
    a fix package is in progress). It is not in units3.list, so it does not affect this comparison.

Expected: static `packaging_scan` fails at FORK (VALIDATION.md large-file) and passes at HEAD, every other check
identical; modules identical except `test_validation_volumes` (absent at FORK) and the new
`test_validation_anchor_resolves_in_a_volume` in test_reference_links.

Results of the full runs (collected by the orchestrator, 2026-12-08): units3-fork-9 job 8238970 and units3-head-10 job
8239100, all 11 chunks COMPLETED in one attempt at both commits (nodes hpa-wn19/20/23/24).

A9.6 evidence (partition `edr1-al9_short_serial`, Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1):

| request | commit | Slurm job ids | nodes | config / bundle | merged | verdict |
|---|---|---|---|---|---|---|
| static-fork-1 (check) | fa7345440 | 8228536 | hpa-wn06 | 1ce67ed61cea / c185e7fdf7c6 | 29/1/2 | baseline: packaging_scan fails (large-file) |
| static-head-2 (check) | ca2aa7320 | 8228583 | hpa-wn06 | e59964e1bb46 / af06672ff9fd | 30/0/2 | only packaging_scan differs: pass |
| units3-fork-7, -9 | fa7345440 | 8237723, 8238970 | hpa-wn20/23/24 | e42ab11ff39a, d5d40b5cbe0e / fc3b05ee9bb4 | 32/36 OK | 2 expected failures, 2 probe-file races |
| units3-head-8, -10 | ca2aa7320 | 8237804, 8239100 | hpa-wn19/23/24 | 91acf611e2fe, 689a49002d4d / ed36ac5ffdb0 | 36/36 OK | fixed |

Module comparison (test counts and status are the same at FORK and HEAD for the other 30 modules):
- test_validation_volumes: absent at FORK, 12 OK at HEAD.
- test_reference_links: 5 OK at FORK, 6 OK at HEAD.
- test_batch_privacy: FORK 1 of 4 fails on the large-file finding; HEAD 4 OK.
- test_no_bytecode and test_check_packaging_size fail at FORK only because
  `adapters/geant4/assets/g4sim_digi/_probe_scan.cc` went missing during the run. test_g4sim_digi_packaging_scan
  (c0010) writes that probe file and removes it while it runs, and its run (00:18:16 to 00:18:30) overlaps both
  failures (each ended at 00:18:31). These are the approver's note 2 case. Rerun alone from the same FORK run
  worktree through the job entry on the login node: test_no_bytecode 1 OK (216 s), test_check_packaging_size 28 OK
  (39 s); the worktree stayed clean.
  So they are not FORK/HEAD differences.
- Timing differences are load-driven, for example test_ci_plan 130.6 s to 82.9 s and test_handoffs 27.2 s to
  54.2 s.

Chunk peaks: up to 415 MB at FORK and 376 MB at HEAD, against the 1000 MB requested. Longest full chunk 2:27 at FORK
and 3:25 at HEAD, against the 30 min limit. Run worktrees `run-FIX-VALIDATION-VOLUMES-{static-fork,static-head,
units-fork,units-head,units2-fork,units2-head,units3-fork,units3-head}` can be removed; the units2 worktrees were
created but never run. VALIDATION section: HEPSTATS-FIX-VALIDATION-VOLUMES-CAMPAIGNS.

## Open issues
- Follow-up N4 (step-8 review, non-blocking): `contracts/rules/registry.json` has no mapping for
  `docs/validation/**` (VALIDATION.md is mapped). Not changed here; it is a contract file (A4 #3), for a follow-up.
- Follow-up N5 (step-8 review, non-blocking): `evals/routing/make_name_variant.py` (repository root, outside the
  plugin) does not know about `docs/validation/`. Not changed here; for a follow-up.
- 2026-12-07 user decision (relayed by the orchestrator): "Split into volumes (Recommended)", 2026-12-07; a one-time
  A4 #9 exception: move the text verbatim into `docs/validation/VALIDATION-vol1.md` and `VALIDATION-vol2.md`, each
  under 2 MiB with margin; VALIDATION.md becomes the current volume with an index and a dated note; the 2 MiB limit and
  the append-only rule stay.
- Merging: block 3's append-only check refuses this branch because VALIDATION.md loses lines; the orchestrator merges
  it under the recorded A4 #9 exception. The branch's only removals from CHANGELOG.md and VALIDATION.md are the moved
  VALIDATION lines (CHANGELOG 0 removed).

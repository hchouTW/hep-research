# GUIDE-SPLIT Move the guide's Skill scripts list out of the quick load

- Spec: orchestrator-created package (not Part B); implements the user decision of 2026-12-07 ("Move script list");
  procedure per A3 and A2.1 (load budget)
- Branch / FORK: hepstats/guide-split / 9f95ea549
- Status: done (ready for review)

## Current state check
- Search commands: `grep -rn -i 'skill scripts\|skill-scripts'`, `grep -rn -i 'core-stats-guide\|core/stats guide'`,
  `grep -rn 'markers_match_imports\|Marked scripts\|Inference scripts elsewhere'` over the plugin (docs/dev,
  CHANGELOG, VALIDATION and generated inventories excluded from the reading, not from the search).
- Section at FORK: `core-stats-guide.md` lines 47-68 (`## Skill scripts`, two intro lines, 16 bullets ending with
  `- Inference scripts elsewhere …`), up to `## Failure modes`. Guide 10,034 B, SKILL.md 11,368 B, quick load 21,402 B
  (`tools/measure_entrypoints.py --no-cli`; the tool's own `QUICK_LOAD_BYTES` is 25,600, the 21,500 B figure is
  the task's R4 acceptance target; neither was changed).
- Consumers of the section found:
  - `tests/skills/hep_statistics/test_core_stats_guide.py` `DependencyMarkers.test_markers_match_imports` (reads the
    guide from `## Skill scripts` to the next `## `).
  - `tests/skills/test_documented_output_claims.py`: 4 CLAIMS quote the section's intro ("Marked scripts exit 2 …",
    "all print `--help` without them" x3) against `GUIDE`. Not named in the task message; found by the grep.
  - Links to `core-stats-guide.md#skill-scripts`: hep-statistics `simcal.md`; hep-detector pages
    `simulation-calibration/{index,tof,muon-detector,ecal,tracker,dirc,trd,hcal,rich}.md`,
    `gaseous-tracker-distortions.md`, `in-situ-calibration-methods.md` (other skill; anchor kept, so untouched).
  - `core-stats-commands.md` lines 3 and 602 mention the guide's "skill scripts".
  - `docs/maintenance.md` line ~119 (history of the script lists in index sections).
  - `tools/check_wiring.py` R1 (reachability), R3 (README count "sixteen references"), R4 (CHANGELOG);
    `tools/wiring_known_gaps.json` hubs: hep-statistics `references/core-stats-commands.md` is a registered hub.
  - `tools/reference_inventory.py` (generated inventory); `routing_part()` keeps headings matching
    routing/index/contents/…, so a link in the guide's Skill scripts section is not in the routing part.
  - Not consumers: `tools/skill_scripts.py` (scans files, not the guide), `tests/routing/cases.json`, routing tables,
    soft-budget test (reads entry references' routing part and sizes only), `check_naming.py` (no rule for reference
    file names; `skill-scripts.md` follows the kebab-case of its siblings).
- Differences from the task message: none material; the documented-output claims are an extra consumer.

## Scope
As specified. Narrowings/notes: the `## Skill scripts` heading is kept in the guide (A2.1 "Fixed parts": hep-detector
links its anchor; editing those pages is A4 #2), so the hep-detector links now land on the pointer; no other-skill file
changed. The only non-verbatim change in the moved text: the intro "Helpers in `sc/` call the modules above" became
"… call the `core/stats` modules of the [core/stats guide](core-stats-guide.md) …" ("above" would dangle in the new
page). All other links are same-directory or `../../hep-detector/…` and stay valid unchanged.

## Design
- New `skills/hep-statistics/references/skill-scripts.md`: title, a one-paragraph purpose header (what `sc/` is, why
  the list lives here, "a new script gets its line here, before the last bullet"), then `## Skill scripts` with the
  moved intro and the 16 bullets in identical order; `- Inference scripts elsewhere …` stays the last bullet.
- `core-stats-guide.md`: section body replaced by a pointer line (heading kept); after review fix 1:
  ``Scripts and their (needs NumPy/SciPy/PyROOT) markers: [skill scripts](skill-scripts.md); marked scripts exit 2 without them, all print `--help`.``
- Reachability (check_wiring R1): linked from the hub `core-stats-commands.md` (line 3 "[skill scripts](skill-scripts.md)",
  line 602 likewise) and from `simcal.md` (its "simcal bullet of Skill scripts" link re-pointed).
- Tests: `SCRIPTS_REF` in `test_core_stats_guide.py`; `test_markers_match_imports` reads it with the same extraction
  and assertions; new `DependencyMarkers.test_guide_points_to_the_list` (guide section links `skill-scripts.md`).
  `test_documented_output_claims.py`: new `SCRIPTS` path; the 4 claims re-pointed.
- `skills/hep-statistics/README.md`: tree line, "seventeen references", list text. `docs/maintenance.md`: one
  sentence (new scripts add their line to the new page, before the last bullet). Inventory regenerated.
- No contract, schema, vocabulary, executable behaviour, applicability condition or ledger item changes; §7.1 test
  set does not apply (documentation and test change).

### Merge recipe for siblings that append to the old guide section (hepstats/tst-2, sel-1, possibly inf-2, unc-1)
Each such branch adds one bullet to the guide just before `- Inference scripts elsewhere`. At integration (A1.2):
1. In `core-stats-guide.md` take this branch's side (the pointer section) for the whole conflict hunk: drop the
   sibling's bullet and the old list context from the guide.
2. In `skills/hep-statistics/references/skill-scripts.md` insert the sibling's bullet, byte-for-byte, as the new line
   immediately before `- Inference scripts elsewhere (hep-measurement, pyhf/Combine, unbinned fit): [command`
   (the last bullet; it spans two lines). With several siblings, keep their bullets in A5 merge order.
3. Links in the bullet need no change (same directory). Commit as the merge resolution; then
   `python3 -m unittest tests.skills.hep_statistics.test_core_stats_guide` (DependencyMarkers) must pass, and
   `tools/measure_entrypoints.py --no-cli` shows the guide unchanged by the sibling.
If the sibling also edited the guide intro lines (not expected), apply that edit to the same lines of the new page.
4. hepstats/tst-2 also changes the hep-statistics README "sixteen" -> "seventeen references" (and adds its tree line);
   with GUIDE-SPLIT the resolution is "eighteen references", keeping both tree lines (and both list additions in the
   references row), then regenerate the reference inventory (`python3 tools/reference_inventory.py`) and rerun
   `tools/check_wiring.py` (rule R3).

## Verification
- Baseline (FORK 9f95ea549, login node, lrun): `$HUB/.hepstats/GUIDE-SPLIT/baseline/units.txt`: 18 targeted modules,
  Ran 141 tests, OK (skipped=2); tools all exit 0: check_wiring --since FORK, check_naming --base BASE_COMMIT,
  check_instruction_text, reference_inventory --check, skill_scripts --check, check_layering, check_routing_static,
  capability_map --check, measure_entrypoints --no-cli, insert_interpreter_guard --check, check_packaging;
  append-only ok (`baseline/summary.txt`). Measurement: `measure-before.txt` (quick load 21,402 B).
- Tests: DependencyMarkers mutation check against the new page (scratch copies): unchanged page 0 failures; a dropped
  `(needs NumPy)` marker, a script name removed from its line, and an extra marker each give 1 failure, so the
  strength is unchanged. New `test_guide_points_to_the_list` passes.
- Full checks (at 574169fa5, `$HUB/.hepstats/GUIDE-SPLIT/after/`, `after-summary.txt`): 18 modules, Ran 142 tests,
  OK (skipped=2) (baseline 141; +1 new test); every tool listed under Baseline exits 0; append-only ok. No new
  failures. Signed-off sci-fix and shipped-Python path-join checks: not applicable (no sci-fix or shipped `.py` change).
- Measurement after: `measure-after.txt`: SKILL.md 11,368 B, guide 6,347 B, quick load 17,715 B (-3,687 B); new page
  4,181 B (not loaded). After review fix 1 (pointer names all markers and keeps the rule), `measure-after2.txt`: guide
  6,414 B, quick load 17,782 B (-3,620 B); headroom to the 21,500 B task target 3,718 B (was 98 B).
- Static campaign (`run_all_checks --part static`) not run: the targeted set ran under lrun (task message allowed
  this for a small docs+test change); the orchestrator may add static-fork/static-head campaigns if wanted.

## Independent review
- Reviewer: fresh-context step-8 subagent (orchestrator-run), 2026-12-07. Verdict: ACCEPT, nothing blocking.
- Findings confirmed: verbatim move (one justified wording change, "modules above"); test strength unchanged (deleting
  bullets fails DependencyMarkers); reachability via SKILL.md -> guide pointer and the `core-stats-commands.md` hub;
  measurement 21,402 -> 17,715 B with no limit changed; CHANGELOG/VALIDATION append-only; merge recipe verified on
  tst-2 + sel-1 in a scratch clone (15 tests OK).
- Fixes applied: (1) pointer names all markers (NumPy/SciPy/PyROOT) and keeps the exit-2/`--help` rule in the
  always-loaded text (quick load 17,782 B; `test_core_stats_guide` + `test_documented_output_claims` 20 tests OK,
  `measure_entrypoints --no-cli` exit 0); CHANGELOG/VALIDATION entries of this branch updated to the new numbers;
  (2) reference inventory regenerated after committing, so `skill-scripts.md` is tracked and `last_commit` current;
  (3) merge recipe step 4 (tst-2 README count -> "eighteen references").

## Test timings and optional modules
No new test module (one test method added to `test_core_stats_guide`). No pyhf/ROOT modules.

## Deferred metamorphic tests
None (no executable behaviour).

## Batch runs
None.

## Open issues
- None blocking. Siblings appending to the old guide section need the merge recipe above at integration.
- The hep-detector `#skill-scripts` links (other skill) now land on the guide's pointer; re-pointing them to
  `skill-scripts.md` is optional and would be an A5.1 Q4 link edit (not done here).

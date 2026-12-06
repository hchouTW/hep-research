# crflux: AMS-02 cosmic-ray flux fits campaign (plan r15) — merge `worktree-crflux-integration` into `main` (CP1)

## Summary

This PR merges the integration branch of the cr-flux-fits campaign (`docs/dev/cr-flux-fits/cr-flux-fits-plan.md`, r15). The campaign started from `main` 3eda9d2a8 (0.70.0). RC3 merged `origin/main` f744e72b0 (0.75.0) into the branch at 575e7af64, and CP1 merged `origin/main` c13704dd1 (0.76.0, `CORE_VERSION` 2.1.0, `CONTRACTS_VERSION` 3.29.0) at the PR step; the conflicts were only version lines and generated files, and the crflux CHANGELOG entries stay under Unreleased. At CP1 the branch also took the maintainer's decisions: contracts **3.30.0** (bumped here, as `main` bumps contracts), the escalation-29 fix, and the two V1 rows in v1.

All 24 work packages are terminal, and every one except RC is merged:
- **Before rc2 (15):** P0, ENV, G2, G3, H1, G1, H2, P1, M1, N1, E1, T1, T2, F1C, F1Cb. F1C merged under D10, "Gate F on BIG+SLIM" (escalation 51).
- **Reopened by the maintainer on 2026-11-29 and merged since (8):** N2, R1, R3, R4, E2, P2, R2, V1.
- Also merged: the batch-tool `exclude_nodes` change (escalation 92).

Every merged WP has a verifier PASS, several after a rework round. The D14 physics reviews passed: R1, R3 and R4 PASS; P2 and R2 **PASS with stated limits** (escalations 112, 117). N2 also had a physics review, PASS on recheck.

Compute ran as Slurm job arrays on NSTCCore (mode B). Each of the 240 submissions was approved by an independent approver. External-code runs, from `docs/dev/cr-flux-fits/status.json` `totals`:
- F1C+F1Cb: 2896 of 3000 USINE runs;
- P2+R2: 2918 of 5000 (P2 1988, R2 930);
- N2: 1937 of its 2700 cap; E2: 39 DRAGON2 runs.
- In all, 6065 jobs and **550.33 core-hours** (the CP1 sacct recount added N2, E2, P2 and R2: 221.12).

The full campaign report is `docs/dev/cr-flux-fits/campaign-report.md`.

## What the campaign adds (CHANGELOG `crflux` entries, Unreleased)

**Fit tools (hep-statistics)**
- `modulation_series_fit.py` (T1, T2, R4): per-period solar-modulation fits on one shared LIS, polarity families, the C90 ratio fit (joint form by default; opt-in `stage1: "per-bin"`, known to be biased).
- `build_covariance.py` (H2) and a committed covariance set of 369 members; `covariance_fit.py` datasets mode (E1).
- `propagation_fit.py`: campaign tooling for provider fits (F1C whitened verdict, response surface, record mode); fit-side isotopic modulation (G1); period grammar and `energy` axis (G3); M1 modulation; spline LIS with the Voyager 1 anchor (N1); p̄/p (P1); `rigidity-scale` nuisance, break toys, an opt-in C¹ force field and a modulation cache (N2); antinucleus modulation (P2).
- New examples: `examples/pbar-dm-search/` (P2 DM search and its companion VALIDATION detail) and `examples/pbar-r2-setup1/` (R2).

**Models and profiles**
- `solar_modulation_models.py` (M1): force field, energy-dependent force field, Cholis 2016.
- Profiles: `experiment:ams-02` (31 dataset records, Voyager 1 LIS records, ledger entries), `theory:cr-secondary-antiprotons` (two p̄ cross-section sets), `theory:heliospheric-modulation` (derivation record), and the new `theory:cr-positron-phenomenology` 0.1.0 (not yet registered).

**Adapters and providers** (`adapters/cr-propagation` 0.5.0)
- `usine` 0.8.1: isotopic LIS, p̄ and p̄/p, numerics in the cache key (F1C), normalisation rows (F1Cb), primary fluxes and injection breaks (N2), a dark-matter block and per-set production tables (P2). Each version passed its conformance gate.
- `dragon2` 0.4.0 (isotopic LIS; N2), `dragon2-leptons` 0.1.1 (E2, **unvalidated**), `emulator-pbar` 0.1.0 (P2).
- `tools/crflux_job.py` (Slurm entry for USINE and DRAGON2); the batch tool's `exclude_nodes`.

**Capability map (V1)**
- Two rows, `positron-flux-source-term-fits` (R3) and `lepton-charge-sign-transition-fits` (R4), owner hep-statistics, **in v1 since CP1** (each with the stated limits of its VALIDATION section), with English and Traditional Chinese direct routing cases.

## Acceptance outcome

The frozen list has 103 entries (sha256 0f368a3f…3381, unchanged; none added).
- **Passed:** 67 of the 74 non-R per-WP entries, ENV-1 to ENV-3, and ALL-1 to ALL-7 for every merged WP.
- **R tracks:** R3 and R4 pass every row (R4 on the joint C90 form, escalation 55). **R1 fails R-1**: a partial reproduction with attribution (error model and solar modulation). **R2 is partial under escalation 113**: R-1 is not met by construction, because the AMS/PAMELA ratio and the source covariances are unavailable. R2's within-window DM rows hold only for φ0 on its 0.60 GV bound with φ1 free. R1 and R2 give no V1 credit.
- **Failed under a decision (5):** F1C-4 for QUAINT-Vc0 (D10), N1-2 (escalation 36), T1-1's KS clause (45), T2-2 on observed data (46), and **N2-4**: the joint fit did not converge (escalations 70, 72).
- **Partial (2):** **P2-3**, because the covariance and modulation axes are single-model, and **P2-6**, because BIG and the re-centred SLIM emulators fail and no P2 result uses `emulator-pbar`.
- **Conditional:** F1C-7 is met only under the as-written reading (A), and V1-1 and both V1 rows depend on that reading. P1-1 rests on a non-blind fourth benchmark entry. E2 is partial, because card step 4 is out of reach (escalation 56).
- **Workflow:** WF-7 is not met (the maintainer was asked during the run). WF-8 (resumption tests) and WF-6's forced-failure test were not run. WF-4 has gaps in the post-merge record (N2, R1, R3). WF-10: escalation 29 is fixed at CP1 (below).

## Checks (RC3)

- `run_all_checks.py` (full) at fd89b54aa: 31 pass, 3 fail; unittest 12,355 run, 3 failures. Two were stale generated files, fixed at 50f5e33aa. The third was the P2 no-DM record digest.
- `check_relocation.py` at 50f5e33aa: 31 pass, 2 fail, 1 skip. The failures were the P2 record digest and `ams_optional`.
- `check_naming.py`, `reference_inventory.py --check` and `check_packaging.py`: pass. `workflow_check.py dag` and `acceptance`: ok.
- **The P2 record digest** failed because `main`'s plugin version is embedded in the usine run record. The maintainer's escalation 119 (B), at fc083fbdf, excludes `versions.plugin` from that digest. Every translation and rendered-file digest stayed identical. After the fix, `test_pbar_dm_search` passes 35 OK, the adapter tests 187 OK, and `--part static` 32 pass, 0 fail.
- **Final full run at 4a029a8e0** (branch head before the report commit): `check_relocation.py` 32 pass, 1 fail (escalation 29), 1 skip; relocated unittest 0 failures. `run_all_checks.py` 31 pass, 3 fail: escalation 29, plus three modules and `check_layering` that failed on a stale, git-ignored `core/calibration/__pycache__/` in the local worktree and one known test race; all pass when rerun after deleting the stale bytecode (66 tests OK, layering ok).
- **Escalation 29, fixed at CP1** (16b33653a): the AMS-02 dataset half of `test_provider_g3` is its own test, skipped when the AMS-02 profile is absent (20 OK with it; 19 OK and 1 skipped without).
- **Final checks at the PR head:** `run_all_checks.py` (full) at c2c9ef02c: **34 pass, 0 fail**; unittest 12,356 run, 0 failures, 0 errors, 593 skipped, 753 modules, none failed to finish. `check_relocation.py` at c2c9ef02c: **33 pass, 0 fail, 1 skip** (`codex-plugin-load`, as in rc2); relocated unittest 12,356 run, 0 failures (path with spaces, outside the repository). Records: `$CRFLUX_OUT/rc3/cp1-final/`.
- **After merging `main` c13704dd1 (0.76.0), at 873bbcb60:** `run_all_checks.py` (full) **34 pass, 0 fail**; unittest 12,534 run, 0 failures, 0 errors, 600 skipped, 768 modules, none failed to finish. `check_relocation.py` 32 pass, 1 fail, 1 skip (`codex-plugin-load`): the one failure is one error in the relocated unittest, `test_ci_plan` (`RunnerRecord.test_check_ams_optional_shard_runs_its_part_of_the_planned_modules_and_every_fixed_step`), whose `shutil.copytree` met a temporary `profiles/.pyc-test-*` folder that a concurrent test was removing (the known race); the module passes alone in a relocated copy with spaces in its path (26 tests OK). Static checks (naming, routing, packaging, capability map, reference inventory) pass. Records: `$CRFLUX_OUT/rc3/cp1-pr/`.
- **First CI run on PR #463, and its fixes** (none changes a fit result): mypy annotations in `core/provider/protocol.py` and `contracts/comparison/gate.py`; the ROOT wrapper of `tools/crflux_job.py` quotes the install path (`shlex.quote`; paths with spaces) and counts CPUs with `usable_cpus()` (`os.sched_getaffinity` exists only on Linux); `tests/tools/test_crflux_job.py` resolves its temporary root (symlinked `TMPDIR`); the N2 break-toy tests check the break position only, since at a given break the +s and −s templates are identical after the fitted normalisation and slope are projected out, so the reported slope sign of the best break is a rounding tie; R4's golden test (`test_modulation_series_fit_t2.py`) keeps 1e-12 on Linux and Windows and allows 1e-6 relative plus 1e-3 absolute on macOS, where the closure toys' fits (stopping rule: profiled EDM ≤ 1e-5) stop at a slightly different point. `main` b665ab15d (PR #462, `g4sim_digi` only on Linux x86_64) was merged in at 2bd59ebcd without conflicts. CI at the final head 06b7727a7: 38 pass, 3 skipped.
- **Merged** into `main` at 53d72b746 (merge commit, 2026-12-06); released as 0.77.0 (PR #465).
- Records: `$CRFLUX_OUT/rc3/` (`merge-report.md`, `checks/`, `reloc/`, `static-esc119/`, `final/`).

## Decided at CP1 (maintainer, 2026-12-06)

Recorded in `docs/dev/cr-flux-fits/decisions.md` ("CP1") and the campaign report §6.0.
1. **v1 entry:** R3 and R4 rows enter v1; the F1C-7 reading (A) stands.
2. **Versions:** contracts **3.30.0** (in this PR); at the release: `CORE_VERSION` **2.2.0**, `experiment:ams-02` **2.3.0**, `theory:heliospheric-modulation` **0.2.0**, `theory:cr-secondary-antiprotons` **0.2.0**, plugin **0.77.0** (renumbered from 0.76.0 and core 2.1.0, which main's 0.76.0 release took; maintainer, 2026-12-06).
3. **Escalation 29:** fixed before the merge.
4. **Escalation 119 (B):** ratified (release metadata, not physics; every translation and rendered-file digest unchanged).
5. **R2 and P2 stated limits:** accepted. R2 is a partial reproduction with stated limits, never plain agreement; a refit with the φ0 bound widened and the primaries varied is a follow-up.
6. **Module timings:** refreshed from the first CI run after the merge.
7. **`main`'s private paths** under `docs/dev/`: a separate small PR to `main`, no history rewrite.
8. **Records:** the cheap mismatches fixed (core-hours recount, P2/R2 counters and agent ids, N2 approvers, E2 crash count, C90 bias wording); the rest stay as recorded notes in the campaign report.

## Still open after this PR

- Registering `theory:cr-positron-phenomenology` (escalation 27; its `profile.json` declares `core` `>=1.0,<2.0`, so it needs its own fix and bump first) and the closed-form provider version (escalation 17): not in 0.77.0, follow-ups.
- The other limits, notices and process exceptions of the campaign report §6.1 items 9–10 (unchanged by this PR).
- New notice from the CP1 recount: one P2 worker resumption spawned three sub-agents, against the campaign rule that workers spawn none.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

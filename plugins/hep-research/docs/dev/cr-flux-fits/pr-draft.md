# crflux: AMS-02 cosmic-ray flux fits campaign (plan r15) — merge `worktree-crflux-integration` into `main` (CP1)

## Summary

This PR merges the integration branch of the cr-flux-fits campaign (`docs/dev/cr-flux-fits/cr-flux-fits-plan.md`, r15). The campaign started from `main` 3eda9d2a8 (0.70.0). RC3 merged `origin/main` f744e72b0 (0.75.0, `CORE_VERSION` 2.0.0, `CONTRACTS_VERSION` 3.29.0) into the branch at 575e7af64, so the branch is up to date with `main` as of that commit.

All 24 work packages are terminal, and every one except RC is merged:
- **Before rc2 (15):** P0, ENV, G2, G3, H1, G1, H2, P1, M1, N1, E1, T1, T2, F1C, F1Cb. F1C merged under D10, "Gate F on BIG+SLIM" (escalation 51).
- **Reopened by the maintainer on 2026-11-29 and merged since (8):** N2, R1, R3, R4, E2, P2, R2, V1.
- Also merged: the batch-tool `exclude_nodes` change (escalation 92).

Every merged WP has a verifier PASS, several after a rework round. The D14 physics reviews passed: R1, R3 and R4 PASS; P2 and R2 **PASS with stated limits** (escalations 112, 117). N2 also had a physics review, PASS on recheck.

Compute ran as Slurm job arrays on NSTCCore (mode B). Each of the 240 submissions was approved by an independent approver. External-code runs, from `docs/dev/cr-flux-fits/status.json` `totals`:
- F1C+F1Cb: 2896 of 3000 USINE runs;
- P2+R2: 2918 of 5000 (P2 1988, R2 930);
- N2: 1937 of its 2700 cap; E2: 39 DRAGON2 runs.
- In all, 6065 jobs. The recorded 329.21 core-hours leave out N2, E2, P2 and R2 (not yet recounted).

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
- Two rows, `positron-flux-source-term-fits` (R3) and `lepton-charge-sign-transition-fits` (R4), owner hep-statistics, **`v1: false` until CP1**, with English and Traditional Chinese routing cases.

## Acceptance outcome

The frozen list has 103 entries (sha256 0f368a3f…3381, unchanged; none added).
- **Passed:** 67 of the 74 non-R per-WP entries, ENV-1 to ENV-3, and ALL-1 to ALL-7 for every merged WP.
- **R tracks:** R3 and R4 pass every row (R4 on the joint C90 form, escalation 55). **R1 fails R-1**: a partial reproduction with attribution (error model and solar modulation). **R2 is partial under escalation 113**: R-1 is not met by construction, because the AMS/PAMELA ratio and the source covariances are unavailable. R2's within-window DM rows hold only for φ0 on its 0.60 GV bound with φ1 free. R1 and R2 give no V1 credit.
- **Failed under a decision (5):** F1C-4 for QUAINT-Vc0 (D10), N1-2 (escalation 36), T1-1's KS clause (45), T2-2 on observed data (46), and **N2-4**: the joint fit did not converge (escalations 70, 72).
- **Partial (2):** **P2-3**, because the covariance and modulation axes are single-model, and **P2-6**, because BIG and the re-centred SLIM emulators fail and no P2 result uses `emulator-pbar`.
- **Conditional:** F1C-7 is met only under the as-written reading (A), and V1-1 and both V1 rows depend on that reading. P1-1 rests on a non-blind fourth benchmark entry. E2 is partial, because card step 4 is out of reach (escalation 56).
- **Workflow:** WF-7 is not met (the maintainer was asked during the run). WF-8 (resumption tests) and WF-6's forced-failure test were not run. WF-4 has gaps in the post-merge record (N2, R1, R3). WF-10 has one exception, escalation 29 (below).

## Checks (RC3)

- `run_all_checks.py` (full) at fd89b54aa: 31 pass, 3 fail; unittest 12,355 run, 3 failures. Two were stale generated files, fixed at 50f5e33aa. The third was the P2 no-DM record digest.
- `check_relocation.py` at 50f5e33aa: 31 pass, 2 fail, 1 skip. The failures were the P2 record digest and `ams_optional`.
- `check_naming.py`, `reference_inventory.py --check` and `check_packaging.py`: pass. `workflow_check.py dag` and `acceptance`: ok.
- **The P2 record digest** failed because `main`'s plugin version is embedded in the usine run record. The maintainer's escalation 119 (B), at fc083fbdf, excludes `versions.plugin` from that digest. Every translation and rendered-file digest stayed identical. After the fix, `test_pbar_dm_search` passes 35 OK, the adapter tests 187 OK, and `--part static` 32 pass, 0 fail.
- **Final full run at 4a029a8e0** (branch head before the report commit): `check_relocation.py` 32 pass, 1 fail (escalation 29), 1 skip; relocated unittest 0 failures. `run_all_checks.py` 31 pass, 3 fail: escalation 29, plus three modules and `check_layering` that failed on a stale, git-ignored `core/calibration/__pycache__/` in the local worktree and one known test race; all pass when rerun after deleting the stale bytecode (66 tests OK, layering ok).
- **Remaining failure: escalation 29.** `test_provider_g3` fails without the AMS profile. It is a campaign test, absent from `main`, and fails identically on the integration base.
- Records: `$CRFLUX_OUT/rc3/` (`merge-report.md`, `checks/`, `reloc/`, `static-esc119/`, `final/`).

## What the maintainer decides at CP1

1. **v1 entry** for the two V1 rows (D12, Q9).
2. **F1C-7 reading (A).** If it is overruled, V1 reverts to skipped and both rows are withdrawn.
3. **Version numbers** of the campaign's unreleased minors on top of `main`'s:
   - CV-G3, after contracts 3.29.0;
   - the G3 core minor, after `CORE_VERSION` 2.0.0;
   - the profile minors of `experiment:ams-02` (2.2.1), `theory:heliospheric-modulation` (0.1.1) and `theory:cr-secondary-antiprotons` (0.1.1);
   - registering `theory:cr-positron-phenomenology` (escalation 27), and the closed-form provider version (escalation 17).
4. **Escalation 29** (still open): skip the dataset half of `test_provider_g3` when the AMS profile is absent.
5. **Refresh `tools/module_timings.json` from CI.** It holds 26 local campaign timings.
6. **Escalation 119**, a rule change after a result: ratify or reverse.
7. **R2's stated limits** (escalations 113–117 and the φ1 decision):
   - partial reproduction; global row not evaluable;
   - at φ0 = 0.72, Δχ²(without) is 7.74 and the correlation effect ≈ 6.73, both outside their windows;
   - with the primaries rescaled, Δχ²(with) is 2.68 and the correlation effect −1.30;
   - in the φ1-fixed variant the correlation effect (2.02) is outside its window.
8. **P2's stated limits** (escalations 100–112):
   - every Z is conditional on a background that fails goodness of fit;
   - the global significance is Gross–Vitells and not toy-calibrated;
   - P2-3 and P2-6 are partial;
   - six rules were changed after results by the maintainer (100, 101, 104, 105, 106, 108);
   - append-only was relaxed for P2's VALIDATION section (111).
9. **Other limits and notices:**
   - N2's hardening-only break test and its Gaussian, non-converged intervals;
   - E2's intermittent DRAGON2 crash and unvalidated provider (escalations 56, 59);
   - the default-grid notice (escalation 49);
   - the open F1C and F1Cb items: conformance at the raised numerics, USINE's normalisation warning, the cap guard;
   - the criterion questions of escalations 36, 45 and 46, and P1-1;
   - the approver dry-run routes;
   - the file widenings under the standing instruction;
   - the open notices (escalations 2, 9–11, 14–18, 20, 39–41, 43, 44). Among them, no Gate F declaration file exists (escalation 43).
10. **Process exceptions** to ratify or reverse: the D15 mode-B exception, WF-7, and the limits raised by maintainer decisions (P1 and F1C dispatches; the N2, F1C+F1Cb and P2+R2 caps).
11. **A note on main's content, not the campaign's:** some of main's own validation records under `docs/dev/simulator-calibration/` carry private absolute worktree paths (export-ignored).
12. **Merge, push, and resolve the remaining open escalations** (§0.11).

🤖 Generated with [Claude Code](https://claude.com/claude-code)

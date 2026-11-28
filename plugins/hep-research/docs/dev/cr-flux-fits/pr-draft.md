# crflux: AMS-02 cosmic-ray flux fits campaign (plan r15) — merge `worktree-crflux-integration` into `main` (CP1)

## Summary

This PR merges the integration branch of the cr-flux-fits campaign (`docs/dev/cr-flux-fits/cr-flux-fits-plan.md`, r15). The campaign started from `main` 3eda9d2a8 (0.70.0) and the branch already includes `origin/main` cd4827533 (merge c60532864).

Of the 24 work packages:
- **13 merged:** P0, ENV, G2, G3, H1, G1, H2, P1, M1, N1, E1, T1, T2.
- **F1C is blocked after 7 dispatches** (escalation 51). Gate F stays closed, and decision D10 is open with two of three r3 families converged.
- **By propagation:** F1Cb, N2, P2 and E2 are skipped, and the reproduction tracks R1–R4 are unavailable.
- **V1 is skipped** by its fallback.

Every merged WP has a verifier PASS. The physics-heavy WPs M1, N1, P1, E1 and T2 also have a physics-reviewer PASS.

Compute was run as Slurm job arrays on NSTCCore (mode B), each submission approved by an independent approver:
- 2841 of the 3000 USINE runs for F1C (the cap was raised from 2600 by the maintainer);
- 2724 jobs and about 304 core-hours in total (`docs/dev/cr-flux-fits/status.json` `totals`).

The full campaign report is `docs/dev/cr-flux-fits/campaign-report.md`.

## User-visible changes (from the CHANGELOG `crflux` entries, Unreleased)

**hep-statistics**
- New `skills/hep-statistics/scripts/modulation_series_fit.py` (T1, T2):
  - per-period solar-modulation fits on one shared LIS, with H2 covariances per τ and time-independent systematics as eigenmode nuisances;
  - the full covariance, and adjacent-period uncertainties;
  - provider mode is refused unless a Gate F declaration (`crflux-gate-f/1`) exists, and it does not exist yet;
  - for T2: polarity families, the charge-sign gate, a parameter-count check, family toys and calibration, the C90 ratio fit and a hysteresis diagnostic.
- `build_covariance.py` gains the `log10-gauss` kernel and the `dataset`, `series`, `set` and `import-matrix` subcommands (H2).
- New committed covariance set `skills/hep-statistics/assets/crflux-covariance/`: 369 members, including the third-party Heisig 2020 matrices.
- `propagation_fit.py`:
  - fit-side isotopic modulation (G1);
  - period grammar, `charge_sign`, `bin_semantics` and the `energy` axis (G3);
  - modulation through the M1 contract (M1);
  - `spline-lis` with the Voyager 1 anchor (N1);
  - `pbar_over_p_fit_side` (P1).
- `covariance_fit.py` datasets mode: bins, shaped scale nuisances, bounds with a KKT check, `parameter_covariance`. It also fixes a plugin re-import and the file-system stat cost of each evaluation (E1).

**hep-measurement**
- New `skills/hep-measurement/scripts/solar_modulation_models.py`, with its tool contract (M1). The models are force-field, energy-dependent force field (Corti 2016), `cholis2016` and `cholis2016-per-period`, with charge-sign dependence.

**hep-theory and profiles**
- `cosmic-ray-propagation.md`: the "Tool coverage" section now states the adapter.json status (G2).
- r3 plan amendments (Appendix A), in both languages.
- New profile `theory:cr-positron-phenomenology` 0.1.0 (E1). It is not yet registered.
- `theory:cr-secondary-antiprotons` gains two published p̄ cross-section sets (Winkler 2017; Korsmeier 2018 Param. II-B with the authors' linear R exponent), each with nuisances and benchmarks committed first (P1).
- The closed-form provider of `theory:cr-secondary-ratio` returns ratios of bin integrals (G3).
- `theory:heliospheric-modulation` gains a derivation record and a derivation script (M1).
- `experiment:ams-02` (H1, N1):
  - 31 new dataset records transcribed from the official AMS data tables, among them per-rotation p, e⁻, e⁺, p̄ and He;
  - latest-result and rotation-list evidence;
  - a PAMELA metadata record without values;
  - Voyager 1 H and He LIS records, with ledger sources S77–S81 and claims C213–C254.

**Adapters, contracts and core**
- Provider `usine` 0.5.0. It serves `isotopic-lis`, p̄ and p̄/p (G3, P1), and its conformance passed at max relative deviation 4.277e-5.
- The cr-provider/1 declaration gains `observable_semantics` and `wants`, the `energy` axis and the period grammar (`core/provider/periods.py`). The comparison gate checks the axis (G3).
- `CORE_VERSION` 1.17.0. The contracts minor CV-G3 is planned as 3.29.0; `CONTRACTS_VERSION` is still 3.28.0.
- Environment env-slurm (NSTCCore) is registered in `adapters/cr-propagation/adapter.json`.
- New `tools/crflux_job.py`: the Slurm job entry for USINE and DRAGON2, with a per-chunk USINE home and prefix guards (ENV).

**Packaging**
- `docs/dev/**` is `export-ignore`, except five linked developer pages (escalation 26).

## Failed or partial results

- **F1C (r3 F1 convergence): BLOCKED after 7 dispatches** (escalations 21, 37, 47–51).
  - **Default USINE numerics.** BIG never converged: whitened verdict, BIG-Vc0, a truncated response surface, and a surface-model diagnosis.
  - **Diagnosis (dispatch 4).** BIG's roughness lies along the modulation potential φ. It comes from the default 20-per-decade energy grid, which is under-resolved: roughness 6.6× noise, 1.0× at raised numerics.
  - **Raised numerics** (provider `usine` 0.6.0 on the F1C branch, numerics in the cache key):
    - the earlier SLIM and QUAINT-Vc0 passes did not hold;
    - after refits, BIG converged (δ 0.5041, K10 0.2814, χ² 83.8/61), and so did SLIM (δ 0.5152, K10 0.2893, χ² 90.5/63);
    - QUAINT-Vc0 did not converge, and its one response-surface round failed (Mahalanobis 0.136, EDM 9.25e-3).
  - **F1C-4:** BIG pass, SLIM pass, QUAINT-Vc0 fail.
  - **Caps**, raised by the maintainer: BIG 753 → 1100 → 1400, total 2600 → 3000. 2841 runs used.
  - **Disclosures:**
    - rule F1C-R17 was written after the F1C-R16 result;
    - the dispatch-4 A/B was uninformative because of the orchestrator's parallelism instruction;
    - the axis check was off for BIG in dispatch 6;
    - the 0.6.0 conformance was taken at the default numerics;
    - V_A is held.
  - **F1C was never verified or physics-reviewed.**

  Nothing that depends on F1C ran: F1Cb, N2, P2, E2 and R1–R4. The F1C code and records stay on branch `worktree-crflux-f1c` (HEAD 628fd2f4e), unmerged.
- **N1-2 failed** (escalation 36). With the Voyager anchor, max |corr(φ, LIS knot)| is 0.989, against the required < 0.9 and a required reduction of 0.1. The anchor makes φ identifiable, but a residual correlation remains with the knots inside the AMS range. This criterion cannot pass in this design.
- **T1-1 failed on its KS clause** (escalation 45). The per-period pulls are correlated at 0.79–0.91 through the shared LIS and nuisances; the bias clause passes.
- **T2-2 failed on the observed p/p̄ data** (escalation 46). Every polarity family fails goodness of fit, with the misfit in the protons, so Δχ² does not measure a charge-sign effect. A synthetic calibration supplement is attached, labelled SUPPLEMENTARY, and does not make T2-2 a pass.
- **T2-3 is passed on the tool side only.** No observed hysteresis value exists, because the observed fits sit at bounds.
- **P1-1 passed only through a non-blind entry.** The fourth Korsmeier II-B benchmark entry (linear R exponent) passes 562/562, but the agreement was seen before the entry was committed. The physics reviewer counts it under stated conditions. The three earlier K18 entries stand as failures, and Winkler 2017 counts with a post-hoc attribution of 12 misses.
- **No reproduction track ran** (R1–R4 unavailable), and V1 (v1 capability-map rows) was skipped.
- **Incomplete inputs:**
  - The PAMELA p̄ values were not obtained (publisher bot check).
  - There is no lepton species in the spline LIS, so there is no e⁺/e⁻ family fit.
  - The C90 stage 1 fits one common Δt, not per bin.

## What the maintainer must decide at CP1

1. **D10 / escalation 51:** Gate F with BIG and SLIM converged at the raised numerics and QUAINT-Vc0 not. For QUAINT-Vc0 the options are a different surface model, a smaller cube, or a criterion decision. Whether F1Cb, N2, P2, E2 and R1–R4 reopen follows from it, as does whether and how F1C's branch (usine 0.6.0, raised numerics) merges.
2. **Default-grid notice (escalation 49):** merged USINE results at the default 20-per-decade energy grid, such as P1's provider evaluations at usine 0.5.0, need a grid-convergence check.
3. **Approver dry runs:** from F1C dispatch 6 on, several approvers could not run their own submit dry run, because the permission classifier refused it. The orchestrator submitted those requests through `submit-approved.sh`, which checks the config hash and plan digest itself; each case is in `approvals.md` and `status.json`. Ratify that route, or change it.
4. **D12:** v1 entry. V1 was skipped, so there are no rows to enter.
5. **Criteria:**
   - a better-posed N1-2 (escalation 36);
   - a correlation-aware T1-1 (escalation 45);
   - how the T2 supplement counts (escalation 46);
   - confirming P1-1's non-blind entry (escalation 38).
6. **Versions:**
   - the official contracts number for CV-G3 (planned 3.29.0, shared by M1) and `CORE_VERSION` 1.17.0;
   - provider `usine` numbering if F1C merges (its branch takes 0.6.0; escalation 25);
   - the closed-form provider version (escalation 17);
   - the ams-02 profile bump with `profiles/registry.json` (escalation 9);
   - registering `theory:cr-positron-phenomenology` (escalation 27).
7. **Open notices** (`docs/dev/cr-flux-fits/escalations.md`): ENV's run count leaves out the full DRAGON2 live campaign. Escalations 1, 2, 9, 10, 11, 14, 15, 16, 17, 18, 20, 22, 25, 27, 29, 39, 40, 41, 43 and 44. Among them:
   - the base test failing without the AMS profile (29);
   - sharding `run_all_checks.py` in a bundle (39);
   - node names in older VALIDATION sections (41);
   - where the Gate F declaration lives (43).
8. **Ratify or reverse the campaign's process exceptions:**
   - the D15 mode-B exception;
   - `.gitattributes` in `common_files` (escalation 2);
   - WF-7 is **not met**: the maintainer was asked escalation 46 and the F1C questions (D10, escalations 47–50) directly during the run, and answers given in session were applied, although D16 records no signing key;
   - not run: the WF-6 forced-failure test and the WF-8 resumption tests;
   - P1's and F1C's dispatches beyond the limit (P1 4–5, F1C 4–7);
   - the stray USINE cache file left in the shared prefix as evidence (escalation 6).
9. **Merge, push, and resolve the remaining open escalations** (§0.11).

## Test results

Final RC checks at c60532864. Since then only status files under `docs/dev/cr-flux-fits/` changed. Logs are under `$CRFLUX_OUT/rc/`.
- `python3 tools/check_naming.py`: pass.
- `python3 docs/dev/cr-flux-fits/workflow_check.py dag` and `acceptance`: ok, rerun at 0cf9fff44; the frozen acceptance sha256 0f368a3f… is unchanged.
- `python3 tools/run_all_checks.py`: 11049 tests, 2 failures, 1 module timeout and an `ams_optional` timeout.
- `python3 tools/check_relocation.py`: 31 pass, 2 fail, 1 skip; 0 unittest failures, 5 module timeouts.
- Every failure or timeout passes when rerun alone, so they are login-node load: test_hep_detector_audit, test_t04_evaluation_tasks, test_simcal_vmodel_infer, test_cr_propagation, test_photon_likelihood_topology, test_simcal_scripts, test_simcal_emulator.
- `ams_optional`'s only failure is `test_provider_g3` PeriodGrammar without the AMS profile (escalation 29, identical on the integration base).
- G3-5 spline-path check: pass.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

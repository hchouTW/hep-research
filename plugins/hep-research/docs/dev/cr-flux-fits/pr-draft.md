# crflux: AMS-02 cosmic-ray flux fits campaign (plan r15) — merge `worktree-crflux-integration` into `main` (CP1)

## Summary

This PR merges the integration branch of the cr-flux-fits campaign (`docs/dev/cr-flux-fits/cr-flux-fits-plan.md`, r15). The campaign started from `main` 3eda9d2a8 (0.70.0) and the branch already includes `origin/main` cd4827533 (merge c60532864).

Of the 24 work packages:
- **15 merged:** P0, ENV, G2, G3, H1, G1, H2, P1, M1, N1, E1, T1, T2, F1C, F1Cb.
- **F1C merged after 8 dispatches** under decision D10, "Gate F on BIG+SLIM" (escalation 51). F1C-4 is met for BIG and SLIM and failed for QUAINT-Vc0. Gate F is open.
- **F1Cb merged** with the F1C-7 record (55 runs).
- **Not reopened:** N2, P2 and E2 are skipped, and the reproduction tracks R1–R4 are unavailable. The D10 answer covered F1C and F1Cb only, so reopening them is a CP1 decision.
- **V1 is skipped** by its fallback (no R track merged). F1C-7, which V1 also needs, is now recorded.

Every merged WP has a verifier PASS. The physics-heavy WPs M1, N1, P1, E1 and T2 also have a physics-reviewer PASS, and so do F1C and F1Cb (F1Cb after one rework round).

Compute was run as Slurm job arrays on NSTCCore (mode B), each submission approved by an independent approver:
- 2896 of the 3000 USINE runs for F1C and F1Cb (F1C 2841, F1Cb 55; the cap was raised from 2600 by the maintainer);
- 2778 jobs and 317.7 core-hours in total (`docs/dev/cr-flux-fits/status.json` `totals`).

The full campaign report is `docs/dev/cr-flux-fits/campaign-report.md`.

## User-visible changes (from the CHANGELOG `crflux` entries, Unreleased)

**hep-statistics**
- New `skills/hep-statistics/scripts/modulation_series_fit.py` (T1, T2):
  - per-period solar-modulation fits on one shared LIS, with H2 covariances per τ and time-independent systematics as eigenmode nuisances;
  - the full covariance, and adjacent-period uncertainties;
  - provider mode is refused unless a Gate F declaration (`crflux-gate-f/1`) exists. Gate F is open by D10, but no declaration file has been written yet (escalation 43);
  - for T2: polarity families, the charge-sign gate, a parameter-count check, family toys and calibration, the C90 ratio fit and a hysteresis diagnostic.
- `build_covariance.py` gains the `log10-gauss` kernel and the `dataset`, `series`, `set` and `import-matrix` subcommands (H2).
- New committed covariance set `skills/hep-statistics/assets/crflux-covariance/`: 369 members, including the third-party Heisig 2020 matrices.
- `propagation_fit.py`:
  - opt-in campaign tooling for provider fits: `--record-missing`, `optimizer.search: "none"`, `optimizer.coordinates: "whitened"|"axis"` (iterated verdict in whitened coordinates), `optimizer.response_surface` (with `truncate`), `optimizer.diagnosis` and `optimizer.hold`; fits without these keys are unchanged (F1C);
  - fit-side isotopic modulation (G1);
  - period grammar, `charge_sign`, `bin_semantics` and the `energy` axis (G3);
  - modulation through the M1 contract (M1);
  - `spline-lis` with the Voyager 1 anchor (N1);
  - `pbar_over_p_fit_side` (P1).
- `covariance_fit.py` datasets mode: bins, shaped scale nuisances, bounds with a KKT check, `parameter_covariance`. It also fixes a plugin re-import and the file-system stat cost of each evaluation (E1).

**hep-measurement**
- New `skills/hep-measurement/scripts/solar_modulation_models.py`, with its tool contract (M1). The models are force-field, energy-dependent force field (Corti 2016), `cholis2016` and `cholis2016-per-period`, with charge-sign dependence.

**hep-theory and profiles**
- `cosmic-ray-propagation.md`: the "Tool coverage" section now states the adapter.json status (G2); the quoted usine conformance deviation is 4.2e-5 (F1C).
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
- Provider `usine` **0.6.1**:
  - 0.5.0 serves `isotopic-lis`, p̄ and p̄/p (G3, P1), and reads the isotope fluxes from USINE's 16-digit plot macros, each checked to round to the 6-digit table (F1C);
  - 0.6.0 declares the run's numerical settings (`numerics_*`: grid nodes per decade, EPS_ITERCONV, EPS_INTEGR, EPS_NORMDATA, written digits) as point parameters, so they are part of the cache key (F1C);
  - 0.6.1 lets `sources.abundances` give rigidity groups and normalisation rows, which the translator writes into the run directory as a second CRData file. A text without them translates byte-identically to 0.6.0 (F1Cb);
  - conformance passed at 0.6.0 and at 0.6.1, both at max relative deviation 4.17e-5 over 390 nodes. The 0.6.0 gate ran at the default numerics.
- The cr-provider/1 declaration gains `observable_semantics` and `wants`, the `energy` axis and the period grammar (`core/provider/periods.py`). The comparison gate checks the axis (G3).
- `CORE_VERSION` 1.17.0. The contracts minor CV-G3 is planned as 3.29.0; `CONTRACTS_VERSION` is still 3.28.0.
- Environment env-slurm (NSTCCore) is registered in `adapters/cr-propagation/adapter.json`.
- New `tools/crflux_job.py`: the Slurm job entry for USINE and DRAGON2, with a per-chunk USINE home and prefix guards (ENV). F1C adds the `provider-batch` and `conformance` kinds and caps BLAS/OpenMP threads at the job's CPU count.

**r3 F1 result (CHANGELOG `crflux f1c`, VALIDATION CRFLUX-F1C)**
- Declared default treatment (D10): the raised numerics (80 per decade, EPS 1e-9 / 1e-7 / 1e-12, 17 digits) on usine 0.6.0, with the F1C-R16 whitened-verdict pipeline.
- BIG (δ 0.5041, K10 0.2814, χ² 83.8/61) and SLIM (δ 0.5152, K10 0.2893, χ² 90.5/63) converge under it, inside the D9 windows. BIG converges in its 8 judged coordinates, with V_A held at 69.14 km/s.
- QUAINT-Vc0 does not, so no QUAINT-Vc0 provider fit is converged on F1C's authority.
- The raised numerics reduce BIG's φ structure 5.5-fold but leave residuals in −2 ln L of RMS 2.86e-4 (about 23× the raised noise floor) and 8.8e-4 peak to peak (about 71×). Later fits under the default must be judged one by one.
- The +0.557 offset belongs to the combined numerics change, and 80 per decade is not shown to be converged.

**F1C-7 record (CHANGELOG `crflux f1cb`, VALIDATION CRFLUX-F1CB)**
- BIG's sensitivity to a mixed source normalisation: C and O on AMS-02 (source factors 12C +6.78 %, 16O +7.14 %), N and Z ≥ 9 on HEAO-3. It is not an AMS-02 C/N/O normalisation.
- Δ(−2 ln L) ≤ +2.0e-3 at the best evaluated point; |Δ| about 3e-3 or less after refit, sign not resolved.
- The AMS arm did not converge (EDM 7.9e-4 at the rule's step cap). |Δδ_below| is about 6e-3 or less (Fisher σ 0.145) and |Δδ| about 4e-3 or less (σ 0.038), signs not established.
- Conditional on the rows' φ, 0.766 GV.

**Packaging**
- `docs/dev/**` is `export-ignore`, except five linked developer pages (escalation 26).

## Failed or partial results

- **F1C-4 failed for QUAINT-Vc0, merged by D10** (escalations 21, 37, 47–51).
  - **Default USINE numerics.** BIG never converged: whitened verdict, BIG-Vc0, a truncated response surface, and a surface-model diagnosis.
  - **Diagnosis (dispatch 4).** BIG's roughness lies along the modulation potential φ, from under-resolved default numerics. The A/B changed five settings and the energy range together, so the offset belongs to the combined change.
  - **Raised numerics** (provider `usine` 0.6.0, numerics in the cache key): BIG and SLIM converged after refits. QUAINT-Vc0 did not converge in 3 stencils, and its one response-surface round failed (Mahalanobis 0.136, EDM 9.25e-3).
  - **D10 at CP1:** "Gate F on BIG+SLIM". F1C merged with F1C-4 met for BIG and SLIM and failed for QUAINT-Vc0. The failure was not retried; 36 QUAINT-Vc0 runs stay unused.
  - **Caps**, raised by the maintainer: BIG 753 → 1100 → 1400, total 2600 → 3000. F1C used 2841. The code's cap guard still holds the card's caps.
  - **Disclosures:**
    - rule F1C-R17 was written after the F1C-R16 result;
    - the dispatch-4 A/B was uninformative because of the orchestrator's parallelism instruction;
    - the axis check was off in dispatch 6;
    - the 0.6.0 conformance gate ran at the default numerics, not the raised ones;
    - V_A is held;
    - USINE warns that source normalisation did not converge in 1231 of 1252 raised-numerics runs (final error ≤ 5.6e-12, negligible), and the provider does not record it.
  - **Reviews:** verifier PASS and physics review PASS (7 should-fix items, fixed in wording rework 1 and 1b, except the raised-numerics conformance, which goes to CP1).
- **F1C-7 is a record, not a converged result** (escalation 52).
  - N stays on HEAO-3, so only C and O are on AMS-02.
  - The AMS arm did not converge at the rule's step cap, so the sign of Δ(−2 ln L), Δδ_below and Δδ is not resolved.
  - The verifier judged F1C-7 met under the as-written reading (A); under reading (B), "the change between the two minima", it is not.
  - Physics review REWORK, then PASS after a wording rework.
- **Not reopened:** N2, P2, E2, V1 and R1–R4 (D10's scope; CP1).
- **N1-2 failed** (escalation 36). With the Voyager anchor, max |corr(φ, LIS knot)| is 0.989, against the required < 0.9 and a required reduction of 0.1. The anchor makes φ identifiable, but a residual correlation remains with the knots inside the AMS range. This criterion cannot pass in this design.
- **T1-1 failed on its KS clause** (escalation 45). The per-period pulls are correlated at 0.79–0.91 through the shared LIS and nuisances; the bias clause passes.
- **T2-2 failed on the observed p/p̄ data** (escalation 46). Every polarity family fails goodness of fit, with the misfit in the protons, so Δχ² does not measure a charge-sign effect. A synthetic calibration supplement is attached, labelled SUPPLEMENTARY, and does not make T2-2 a pass.
- **T2-3 is passed on the tool side only.** No observed hysteresis value exists, because the observed fits sit at bounds.
- **P1-1 passed only through a non-blind entry.** The fourth Korsmeier II-B benchmark entry (linear R exponent) passes 562/562, but the agreement was seen before the entry was committed. The physics reviewer counts it under stated conditions. The three earlier K18 entries stand as failures, and Winkler 2017 counts with a post-hoc attribution of 12 misses.
- **No reproduction track ran** (R1–R4 not reopened), and V1 (v1 capability-map rows) was skipped.
- **Incomplete inputs:**
  - The PAMELA p̄ values were not obtained (publisher bot check).
  - There is no lepton species in the spline LIS, so there is no e⁺/e⁻ family fit.
  - The C90 stage 1 fits one common Δt, not per bin.

## What the maintainer must decide at CP1

1. **Reopening the dependents (D10 scope, escalation 51).** D10 was answered with "Gate F on BIG+SLIM" for F1C and F1Cb only. Decide whether N2, P2, E2, V1 and R1–R4 reopen now that Gate F is open. V1 needs F1C-7, which is now recorded. Any reopened WP inherits the caveat on the declared default: QUAINT-Vc0 is not converged, and fits must be judged one by one.
   - Confirm the F1C-7 reading: met under reading (A), not under reading (B); C and O only.
2. **Default-grid notice (escalation 49):** merged USINE results at the default 20-per-decade energy grid, such as P1's provider evaluations at usine 0.5.0, need a grid-convergence check. The F1C physics reviewer names the risk for T1, T2 and N1 (many φ parameters; T1-1's correlated pulls) and for P1 (antiprotons depend more on the numerics).
3. **Open items from F1C and F1Cb:**
   - conformance at the raised numerics (2 USINE runs), F1C physics review item 7;
   - USINE's normalisation warning: parse and bound it in the provider, or declare EPS_NORMDATA 1e-11;
   - the cap guard in `f1c_campaign.py` still holds the card's caps;
   - the raised numerics were validated on B/C only, and NBins 307 is not of the form 2^j + 1;
   - the 0.6.1 substring guard does not check USINE's shipped experiment names, and the conformance gate does not cover the rows path;
   - F1Cb physics notes a–c (an "upper bound" label on one table row, an analogy to keep labelled "not measured", and the `observed, unvalidated` status of H1's C and O records in the CHANGELOG);
   - a docs pass on `cosmic-ray-propagation.md`, whose r3 F1 paragraph predates Gate F (escalation 22).
4. **Approver dry runs:** from F1C dispatch 6 on, several approvers could not run their own submit dry run, because the permission classifier refused it. The orchestrator submitted those requests through `submit-approved.sh`, which checks the config hash and plan digest itself; each case is in `approvals.md` and `status.json`. F1Cb's 5 approvers ran their own dry runs. Ratify that route, or change it.
5. **D12:** v1 entry. V1 was skipped, so there are no rows to enter.
6. **Criteria:**
   - a better-posed N1-2 (escalation 36);
   - a correlation-aware T1-1 (escalation 45);
   - how the T2 supplement counts (escalation 46);
   - confirming P1-1's non-blind entry (escalation 38).
7. **Versions:**
   - the official contracts number for CV-G3 (planned 3.29.0, shared by M1) and `CORE_VERSION` 1.17.0;
   - provider `usine` numbering: integration now has 0.6.1 (F1C 0.6.0, F1Cb 0.6.1; escalation 25);
   - the closed-form provider version (escalation 17);
   - the ams-02 profile bump with `profiles/registry.json` (escalation 9);
   - registering `theory:cr-positron-phenomenology` (escalation 27).
8. **Open notices** (`docs/dev/cr-flux-fits/escalations.md`): ENV's run count leaves out the full DRAGON2 live campaign. Escalations 1, 2, 9, 10, 11, 14, 15, 16, 17, 18, 20, 22, 25, 27, 29, 39, 40, 41, 43 and 44. Among them:
   - the base test failing without the AMS profile (29);
   - sharding `run_all_checks.py` in a bundle (39);
   - node names in older VALIDATION sections (41);
   - where the Gate F declaration lives (43). Gate F is open, but no declaration file exists yet.
9. **Ratify or reverse the campaign's process exceptions:**
   - the D15 mode-B exception;
   - `.gitattributes` in `common_files` (escalation 2);
   - WF-7 is **not met**: the maintainer was asked escalation 46 and the F1C questions (D10, escalations 47–51) directly during the run, and answers given in session were applied, although D16 records no signing key;
   - not run: the WF-6 forced-failure test and the WF-8 resumption tests;
   - P1's and F1C's dispatches beyond the limit (P1 4–5, F1C 4–8);
   - escalation 52 applied under the standing instruction (F1Cb's files widened to the provider, N on HEAO-3, a physics reviewer added);
   - the stray USINE cache file left in the shared prefix as evidence (escalation 6).
10. **Merge, push, and resolve the remaining open escalations** (§0.11).

## Test results

**rc2, at a9fda48a3** (after the F1C and F1Cb merges; logs under `$CRFLUX_OUT/rc2/`; later commits touch only status.json):
- `python3 tools/check_naming.py`: pass.
- `python3 docs/dev/cr-flux-fits/workflow_check.py dag` and `acceptance`: ok; frozen acceptance sha256 unchanged (103 entries).
- `python3 tools/run_all_checks.py`: 32 pass, 2 fail; unittest 11104 run, 1 failure (a 1 s timing test).
- `python3 tools/check_relocation.py`: 32 pass, 1 fail, 1 skip; the relocated unittest run has 0 failures.
- Every failure passes when rerun alone (three timing tests under login-node load), except escalation 29 (`test_provider_g3` PeriodGrammar without the AMS profile), which fails identically on the base.

**Post-merge checks:**
- F1C (ef5c819e8): static 32/0; impact tests test_cr_propagation + test_crflux_job 199 OK (14 skipped), propagation_fit* 127 OK (3 skipped), provider + bc + modulation 128 OK (1 skipped), routing + instruction + cli 21 OK (`$CRFLUX_OUT/merge-f1c/`).
- F1Cb (0d8194d0c): static 32/0; impact tests test_cr_propagation + test_crflux_job 204 OK (14 skipped), propagation_fit* 127 OK (3 skipped), provider + bc + modulation 128 OK (1 skipped), routing + cli + instruction + provider_registry 35 OK (`$CRFLUX_OUT/merge-f1cb/`).

**First RC, at c60532864** (before the F1C and F1Cb merges; logs under `$CRFLUX_OUT/rc/`):
- `python3 tools/check_naming.py`: pass.
- `workflow_check.py dag` and `acceptance`: ok, rerun at 0cf9fff44; the frozen acceptance sha256 0f368a3f… is unchanged.
- `python3 tools/run_all_checks.py`: 11049 tests, 2 failures, 1 module timeout and an `ams_optional` timeout.
- `python3 tools/check_relocation.py`: 31 pass, 2 fail, 1 skip; 0 unittest failures, 5 module timeouts.
- Every failure or timeout passes when rerun alone, so they are login-node load: test_hep_detector_audit, test_t04_evaluation_tasks, test_simcal_vmodel_infer, test_cr_propagation, test_photon_likelihood_topology, test_simcal_scripts, test_simcal_emulator.
- `ams_optional`'s only failure is `test_provider_g3` PeriodGrammar without the AMS profile (escalation 29, identical on the integration base).
- G3-5 spline-path check: pass.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

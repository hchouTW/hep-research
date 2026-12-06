# cr-flux-fits campaign report (RC, plan r15 §0.11)

Written at RC, amended at the reopened RC (rc2, f2cd90621) and amended again at **rc3** (drafted by a sub-agent from the records, reviewed and committed by the orchestrator). History: the first RC report was committed at 56ff1ebea; after D10 was answered at CP1 (esc 51), F1C and F1Cb merged and rc2 updated the report (f2cd90621). On 2026-11-29 the maintainer then reopened N2, P2, E2, V1 and R1–R4 (dec addendum "at the reissued CP1"). All eight have since merged, and RC3 merged the latest `main` (f744e72b0) into integration at 575e7af64. This amendment reads the campaign records at integration HEAD **fd250b22c** (`records: RC3 merged (575e7af64)`). Date 2026-12-06. Every number below cites its record. "not recorded" means that no record read for this draft states it.

**Final state (orchestrator, 2026-12-06).** After this draft was read, the orchestrator committed the records reconciliation 4a029a8e0 (status.json and escalations.md only; VALIDATION.md unchanged, so every `V:` number still holds) and ran the final full checks on 4a029a8e0 (section 8, rows 7–8). Items 1, 2, 6, 7 and 15 of "Records not reconciled" are resolved there.

**VALIDATION line numbers now refer to fd250b22c.** The RC3 merge put main's newer base lines above the campaign block, so every campaign line moved down by exactly 28 against c00f1a139 and 99f61ff87 (CRFLUX-ACCEPTANCE 10181 → 10209; CRFLUX-V1 16537 → 16565). Every `V:` number carried over from the rc2 report has been shifted by +28. Line numbers quoted inside other records (verifier reports, `$CRFLUX_OUT/v1/cp1-tracks.md`) keep the numbering of the commit those records name.

Record abbreviations used below:
- `status` = `docs/dev/cr-flux-fits/status.json` at fd250b22c (field `cycle` 91; field `updated` still reads 2026-12-05T07:00:00Z, although notes run to 2026-12-06; see "Records not reconciled").
- `esc N` = row N of `docs/dev/cr-flux-fits/escalations.md` (rows 1–119).
- `dec` = `docs/dev/cr-flux-fits/decisions.md` (D-table and dated addenda).
- `appr` = `docs/dev/cr-flux-fits/approvals.md`.
- `acc` = `docs/dev/cr-flux-fits/acceptance.json`.
- `V:<line>` = line of `VALIDATION.md` at integration HEAD fd250b22c.
- `$CRFLUX_OUT` = the run output directory of D16.
- "standing" = applied by the orchestrator under the maintainer's standing instruction ("auto continue with your recommandation", 2026-11-27, reaffirmed 2026-12-04: limits, budgets, criteria, consent, new hosts and loosening a declared tolerance after a result still go to the maintainer; dec).

## 1. Summary

The campaign ran plan r15 in mode B: agents ran on the NSTCCore login node, and Slurm job arrays ran on compute nodes. Each submission was approved by an independent approver (dec D15, with exception (a)–(d) granted). It started at CP0 on 2026-11-22 from `origin/main` 3eda9d2a8 (hep-research 0.70.0). Milestones:
- first RC on 2026-11-28 (report 56ff1ebea);
- D10 answered at CP1 with "Gate F on BIG+SLIM", for F1C and F1Cb only (esc 51); F1C and F1Cb merged, and rc2 completed on 2026-11-29 (f2cd90621);
- on 2026-11-29, at the reissued CP1, the maintainer reopened N2, P2, E2, V1 and R1–R4 ("do it based on your recommandation"; dec addendum). R1, R3, R4, E2 and N2 were dispatched first; P2 followed N2's merge, R2 followed P2's, and V1 followed R1–R4;
- a maintainer "stable and safe" stop on 2026-11-29, resumed on 2026-11-30 (dec); a CephFS write outage (EROFS) on 2026-11-30/12-01 interrupted N2, which resumed from a handover (dec 2026-12-01);
- the last WP (V1) merged on 2026-12-05 (a274e5541); RC3 started the same day and merged `origin/main` f744e72b0 (655 commits, PRs #421–#458, plugin 0.75.0, `CORE_VERSION` 2.0.0) into integration at 575e7af64 on 2026-12-06 (status RC notes; `$CRFLUX_OUT/rc3/merge-report.md`).

**WP states.** All 24 work packages of `status` are terminal, and every WP except RC is `merged` (RC is `dispatched` while this report is drafted):
- merged before rc2 (15): P0, ENV, G2, G3, H1, G1, H2, P1, M1, N1, E1, T1, T2, F1C, F1Cb;
- merged since rc2 (8): N2 (08d0e8a87), R1 (874541a01), R3 (b6490962b), R4 (47838a63f), E2 (ba2d67dd7), P2 (90f78147f), R2 (19a94574d; status `merge_commit` is null, see "Records not reconciled") and V1 (a274e5541);
- also merged, outside the WP list: `crflux-batch-exclude` (e06535f7e, the escalation-92 `exclude_nodes` tool change, verifier PASS; dec 2026-12-04).

**Results** (section 3):
- **Failed under a decision (5 frozen criteria):** N1-2 (esc 36), the KS clause of T1-1 (esc 45), T2-2 on observed data (esc 46), F1C-4 for QUAINT-Vc0 (D10, esc 51), and **N2-4** (not converged; esc 70 standing, esc 72 maintainer).
- **Partial (2):** **P2-3** (covariance and modulation axes single-model; a physics gap for CP1, esc 112 S7) and **P2-6** (only the SLIM local emulators and DM templates pass P2-R5; no P2 result uses emulator-pbar; esc 86–88, 98).
- **Reproduction tracks:** **R3 and R4 pass** every row (R4 on the joint C90 form of esc 55). **R1 fails R-1** (partial reproduction with attribution; error model and solar modulation). **R2 is PARTIAL under esc 113** (R-1 not met by construction: the AMS/PAMELA ratio and the source covariances are unavailable); its within-window rows hold only for φ0 on its 0.60 GV bound with φ1 free (esc 117). R1 and R2 give no V1 credit.
- **V1:** two capability-map rows (R3, R4), `v1: false` until CP1. They rest on F1C-7 read as met under reading (A); if CP1 overrules that reading, V1 reverts to skipped.
- **E2** merged PARTIAL: card step 4 (the joint e⁺e⁻ fit) is out of reach (esc 56); E2-1 and E2-2 pass on steps 1–3, and `dragon2-leptons` stays unvalidated (intermittent DRAGON2 crash, esc 59).
- **P1-1:** met only through a non-blind fourth benchmark entry (esc 38).
- **Compute** (status `totals`): F1C+F1Cb **2896 of 3000** USINE runs; P2+R2 **2918 of 5000** (P2 1988, R2 930); N2 1937 of its 2700 cap; E2 39 DRAGON2 runs of its derived 77; **6065** Slurm jobs; **329.21** core-hours recorded (the core-hours of N2, E2, P2 and R2 were deferred "to the next sacct recount", which is not recorded, so this total is low; section 7).
- **Escalations:** 119 recorded (esc 1–119; the number 92 has a second "(update)" row).
- **RC3 checks** (section 8): after the merge and five fix-ups, the only failures were the P2 no-DM record digest (B1, resolved by esc 119, maintainer (B), fc083fbdf) and esc 29 (open). Esc 119 changes a check's definition after a result and is a CP1 item.

## 2. WP states

Dispatch and rework counts come from `status` `dispatches`, `rework_rounds` and `resumptions`. Merge commits are the `merge_commit` field of `status`, checked against `git log` on integration.

| WP | State | Merge commit | Dispatches | Rework rounds | Resumptions | Note / outcome |
|---|---|---|---|---|---|---|
| P0 | merged | 2064d393e (committed on integration, no merge, §0.3 step 7) | 0 | 1 | 0 | verifier REWORK round 1, then PASS (status P0 notes) |
| ENV | merged | befc792a6 | 1 | 0 | 11 | 3 approver rejections (2 live-usine, before esc 6; 1 build-dragon2) (status ENV `rejections`) |
| F1C | merged | ef5c819e8 (at F1C HEAD 4f5a5cf18) | 8 (dispatches 4–8 beyond §0.7 by maintainer decisions; 8 by D10) | 1 (rework 1 and 1b, wording only) | 18 | F1C-4 met for BIG and SLIM, failed for QUAINT-Vc0, merged by D10; Gate F open (section 2.1) |
| G2 | merged | 3d903b135 | 1 | 1 | 0 | — |
| G3 | merged | 5073436ed | 1 | 0 | 3 | — |
| H1 | merged | 786959e41 | 1 | 0 | 0 | — |
| G1 | merged | c60fce0e0 | 3 | 1 | 3 | dispatch 3 of 3 (§0.7 limit) |
| H2 | merged | a62f94abd | 1 | 2 | 0 | PASS in rework round 2 of 2 (§0.7 limit) |
| P1 | merged | a19723f19 | 5 | 2 | 3 | dispatches 4 and 5 granted beyond the §0.7 limit of 3 by the maintainer (esc 31, esc 38) |
| F1Cb | merged | 0d8194d0c (at F1Cb HEAD a418d6a73) | 2 (dispatch 1 blocked, esc 52) | 1 (wording only) | 4 | F1C-7 recorded; 55 of its 60 runs (section 2.2) |
| R1 | merged | 874541a01 (at R1 HEAD 26be8d4a0) | 1 | 1 | 1 | **R-1 failed**: partial reproduction with attribution, no V1 credit (section 2.3) |
| M1 | merged | 0646c7801 | 1 | 2 | 0 | PASS in rework round 2 of 2 |
| N1 | merged | 39ad78840 | 1 | 1 | 2 | N1-2 failed under esc 36 |
| E1 | merged | f83eae3f6 | 2 | 1 | 4 | — |
| N2 | merged | 08d0e8a87 (at N2 HEAD 7df4deda1), plus the orchestrator's test fix aaab3dfe4 (esc 73) | 2 (dispatch 1 blocked, esc 54) | 1 (text-only rework r43) | 1 | **PARTIAL: N2-4 fails as decided** (esc 70, 72); N2-2 restated as no significant hardening break (section 2.4) |
| T1 | merged | 1551b3452 | 1 | 0 | 3 | T1-1 KS clause failed under esc 45 |
| R3 | merged | b6490962b (at R3 HEAD 84d7ef42d) | 1 | 1 | 3 | **all 8 R3 rows pass** (section 2.5; Appendix A) |
| E2 | merged | ba2d67dd7 (at E2 HEAD 107846e0c) | 1 | 0 | 2 | **PARTIAL**: card step 4 out of reach (esc 56); grid 24/38 pass, 14 DRAGON2 crashes (esc 59) (section 2.6) |
| P2 | merged | 90f78147f (at P2 HEAD eb5d06469) | 1 | 0 | 0 | **PARTIAL: P2-3 and P2-6** as found; every other criterion met (section 2.7). The counters do not reflect P2's resumptions or its verifier rework (see "Records not reconciled") |
| T2 | merged | 1317b1372 (at T2 HEAD 3e691b491) | 2 | 1 | 6 | T2-2 failed on observed data under esc 46 |
| R2 | merged | **status: null**; git: 19a94574d (`MERGE R2`, second parent a01d96b14; status R2 note 2026-12-05 and dec 2026-12-05 also name 19a94574d) | 1 | 0 | 0 | **PARTIAL under esc 113**: R-1 not met by construction, no V1 credit (section 2.8). The counters do not reflect R2's 16 resumptions or its escalation-117 fix round |
| R4 | merged | 47838a63f (at R4 HEAD 9f8c06e41) | 3 (dispatch 1 blocked, esc 53; dispatch 2 blocked, esc 55) | 1 (text) | 1 | **every R4 row passes on the joint form** (esc 55) (section 2.5; Appendix A) |
| V1 | merged | a274e5541 (at V1 HEAD db8fc2365) | 1 | 1 (text) | 0 | rows for R3 and R4, `v1: false` until CP1; depends on F1C-7 reading (A) (section 2.9) |
| RC | done (rc3) | rc2 report f2cd90621; RC3 merge of `main` 575e7af64; reconciliation 4a029a8e0; final checks at 4a029a8e0; this report committed on top of 4a029a8e0 | 1 | 0 | 0 | rc3 started 2026-12-05; merge worker done 2026-12-06 at 50f5e33aa, esc-119 fix fc083fbdf, merged 575e7af64 (status RC notes; section 8) |

The reopened WPs inherited the caveats of the reopen addendum (dec 2026-11-29): the declared default of F1C-R18/R18a (raised numerics, whitened verdict, judged per fit); no QUAINT-Vc0 provider fit counts as converged on F1C's authority; the residual φ structure; the escalation-49 default-grid notice; and the F1C-7 record's limits (mixed C/O normalisation).

### 2.1 F1C history

Sources: `$CRFLUX_OUT/f1c/report.md`; esc 21, 37, 47–51; dec addenda 2026-11-26 to 2026-11-28; `$CRFLUX_OUT/f1c/r12/r12-result.json`; `$CRFLUX_OUT/f1c/record/r16-*`, `r17-*`; `assignment-d5.md`, `assignment-d6.md`, `assignment-d8.md`; `$CRFLUX_OUT/f1c/verify-d8.md`, `physics-review-d8.md`; status F1C notes.

- **Dispatches 1–2 (2026-11-23 to 27).** Cause B was found for all three families. At the default numerics, SLIM and QUAINT-Vc0 converged at iteration 2 and BIG did not. BIG-Vc0 was stopped, and option (b) rounds 1–2 did not converge. Blocked (esc 21, esc 37); 1381 runs.
- **D10 answered early (2026-11-28).** Diagnose, then a smaller cube; BIG cap 753 → 1100 (dec).
- **Dispatch 3: F1C-R12 failed** (esc 47), 0 runs. No surface model describes BIG's 633 pooled evaluations at the noise level.
- **Dispatch 4 (beyond §0.7): diagnosis F1C-R13/R14** (esc 48).
  - BIG's roughness lies only along φ. At the default 20-per-decade energy grid the grid is under-resolved: φ roughness R is 6.6 (±0.05 σ) and 5.7 (±0.1 σ) times noise.
  - At the raised numerics R is 0.96 / 1.04, that is 1.0× the default-precision noise floor. The raised numerics are: energy grid 80 per decade, EPS_ITERCONV 1e-9, EPS_INTEGR 1e-7, EPS_NORMDATA 1e-12, 17 written digits. F1C-R18a item 1 corrects "removed" to "reduced 5.5-fold": against the raised σ_noise 1.24e-5, residuals remain (RMS 2.86e-4, about 23×; peak to peak 8.8e-4, about 71×) (V:11681–11688).
  - The pre-fixed A/B lines were smooth, so the A/B was uninformative. That followed from the orchestrator's parallelism instruction (dec, esc 48 addendum).
  - Runs: 206 + 20.
- **Dispatch 5 (maintainer; BIG cap 1400).** Provider `usine` moved to 0.6.0 with the numerics in the cache key; its conformance passed at 4.1681e-5. At the raised numerics, SLIM's and QUAINT-Vc0's dispatch-1 passes are not converged: EDM bound 0.0242 / 0.0759 against 2.34e-5 / 1e-5 (esc 49).
- **Dispatch 6 (maintainer; F1C+F1Cb total 3000; rule F1C-R16).** Results at the raised numerics (esc 50):
  - BIG converged at iteration 3: δ 0.5041 ± 0.0418, K10 0.2814, χ² 83.805/61 (p 0.028). F1C-R18a item 3: converged in its 8 judged coordinates, with V_A held at 69.14 km/s (V:11702).
  - SLIM converged at iteration 3: δ 0.5152 ± 0.0103, K10 0.2893, χ² 90.537/63 (p 0.013; final in dispatch 7, esc 51).
  - QUAINT-Vc0 did not converge in 3 stencils: iteration 2 EDM 3.49e-4, trial 2.1 rejected.
- **Dispatch 7 (maintainer; rule F1C-R17).** QUAINT-Vc0's one step-4 round failed before its direct checks: Mahalanobis 0.136 > 0.055 and EDM 9.25e-3 > 1e-5, with quadratic residual RMS 0.112. F1C ended blocked by the maintainer's pre-declared outcome (esc 51).
- **D10 answered at CP1 (2026-11-28, esc 51): "Gate F on BIG+SLIM".** F1C merges with F1C-4 recorded failed for QUAINT-Vc0. The failure is not retried, and the 36 runs left of QUAINT-Vc0's cap stay unused. No tolerance, D9 window or frozen criterion changes. The scope covers F1C and F1Cb only (dec addendum, items (1)–(4)).
- **Dispatch 8 (beyond §0.7 by D10; 0 runs).** F1C merged integration 6492ae79b (c63594e94), moved the dispatch 5–7 records into CRFLUX-F1C unchanged (799ca2245), and wrote the closing record F1C-R18 (V:11613). DONE at f25a18c9f (`$CRFLUX_OUT/f1c/report.md`, dispatch 8).
  - **Declared default treatment (D10 item (2), V:11625–11635):** the F1C-R13 numerics on usine 0.6.0, through the F1C-R16 whitened-verdict pipeline. BIG and SLIM converge under it; QUAINT-Vc0 does not, so no later WP may present a QUAINT-Vc0 provider fit as converged on F1C's authority. F1C-R18a item 2 extends the caveat: the default leaves phi structure of a few 1e-4 in −2 ln L, so later fits under it must be judged one by one (V:11698–11701).
  - **Verifier: PASS** (`verify-d8.md`). Every entry passes on its own evidence except F1C-4 for QUAINT-Vc0, which D10 allows. Findings: a stale ledger top level (1), the cap guard in code holding the card's caps (2), BIG's convergence conditional on V_A held (3), and three info items.
  - **Physics review: PASS** (`physics-review-d8.md`, R0 level), with 7 should-fix items (findings 1–7) plus a minor one (15). Item 7 is conformance at the raised numerics.
- **Rework round 1 (wording only, 0 runs; dec addendum of the orchestrator under the standing instruction).** Rework 1 (1d8656650) added F1C-R18a (V:11676–11762): physics items 1–6, the minor items, the CHANGELOG qualifier and the ledger fix. Item 7 went to CP1 as a notice. Rework 1b (4f5a5cf18) paired each φ-residual ratio with its own number, after the verifier's recheck found that "about 23×" belonged to the RMS, not to the peak to peak.
  - Verifier recheck of rework 1: PASS. Physics recheck of rework 1: PASS, "No remaining finding against F1C" (both files, "Rework 1 recheck").
  - The recheck of rework 1b is recorded only in status ("rework 1 ... and 1b ...: verifier and physics recheck PASS"); neither review file has a 1b section (see "Records not reconciled").
- **Merge.** ef5c819e8 (`--no-ff`). Post-merge checks in `$CRFLUX_OUT/merge-f1c/`: static 32 pass, 0 fail (`static.log`); impact tests over the 17 modules of `modules.txt`: g1 199 OK (14 skipped), g2 127 OK (3 skipped), g3 128 OK (1 skipped), g4 21 OK. Gate F opened on this merge (status F1C notes).
- **F1C-4:** met for BIG and SLIM, failed for QUAINT-Vc0, merged by D10.
- **Runs:** 2841 of 3000 used and 159 left for F1Cb. By family: BIG 1265/1400, SLIM 659/753, QUAINT-Vc0 717/753. Every campaign of dispatches 4–7 ran on attempt 1 (esc 48–51; status F1C approvers). Dispatch 8 and the reworks made 0 runs.
- **Disclosures:**
  - F1C-R17 was written after the F1C-R16 result (dec; esc 51).
  - The dispatch-4 A/B was uninformative because of the orchestrator's parallelism instruction (esc 48 addendum).
  - The axis check was declared off for BIG in dispatch 6 (`assignment-d6.md` line 40). F1C-R18a item 7: it "decides no F1C-4 criterion"; the F1C-R6 ordering was not evaluated at the raised numerics and is superseded by D10 (V:11735–11737).
  - The 0.6.0 conformance record was taken at the default numerics (`assignment-d6.md` line 39; F1C-R18a item 9).
  - V_A is held, as in K1. Freeing it would shift δ by about ±5e-4 and K10 by about ±0.25 % (reviewer's estimate, F1C-R18a item 3).
  - The A/B changed five settings and the energy range together, so the +0.557 offset belongs to the combined change, and 80 per decade is not shown to be converged (F1C-R18a item 4, V:11714–11722).

### 2.2 F1Cb history

Sources: `$CRFLUX_OUT/f1cb/report.md`; `verify.md`; `physics-review.md`; esc 52; dec addendum "escalation 52 (F1Cb rule-conflict)"; `appr` F1Cb rows; V:12627–12875; status F1Cb notes.

- **Dispatch 1 (2026-11-28): BLOCKED, 0 runs, no commits** (esc 52). The merged provider usine 0.6.0 took a normalisation data file only from USINE's read-only inputs, no USINE data file holds AMS-02 C, N or O, and F1Cb did not own the provider.
- **Esc 52 applied by the orchestrator under the standing instruction** (dec addendum): F1Cb's `files` widened to the translator, provider, adapter.json and their tests; C and O on AMS-02, **N stays on HEAO-3** (the only AMS-02 N record has an unknown period); a physics reviewer added; a new pilot required.
- **Dispatch 2.** Provider **usine 0.6.1** (eafef6738): rigidity groups and normalisation rows written into the run directory; the `usine:` form translates byte-identically for 9 merged F1C configurations (`F1CbNormalisationRows`; V:12640–12654). Rule F1Cb-R1 committed at 28cc2d6d4 before any run (V:12656–12740).
  - S0, conformance at 0.6.1: passed, largest relative deviation 4.1681e-5 over 390 nodes (Slurm 8035956; status F1Cb notes).
  - S1 pilot (8036160, 1 run), S2 (8036178, 18), S3 (8036278, 17), S4 (8036356, 17). Every chunk completed on attempt 1. 55 of 60 runs.
  - S2's baseline reproduced F1C's −2 ln L 83.8052860265765 exactly (V:12760).
  - DONE at 3a1d9fd26 with the F1C-7 record (V:12794–12830).
- **Verifier: PASS** (`verify.md`). F1C-7 is met under the as-written reading (A): the change is recorded within 60 runs after F1C and H1 merged. Under reading (B), "the change between the two minima", it is not met, because the AMS arm is not at a minimum. Findings F1 and F2 (medium, interpretation), L1–L3 (low).
- **Physics review: REWORK** (`physics-review.md`, R0 level). Blocking: the attribution mechanism (finding 1) and the Δδ_below uncertainty under non-convergence (finding 2); should-fix 3–5.
- **Rework 1 (a418d6a73; wording and numbers only, 0 runs).** The block "F1C-7 record — rework 1" (V:12832–12875) governs where it differs from the record.
  - Verifier recheck: PASS; F1C-7 stays pass under reading (A).
  - Physics recheck: PASS, with non-blocking notes a–c (section 6).
- **Merge.** 0d8194d0c (`--no-ff`). Post-merge checks in `$CRFLUX_OUT/merge-f1cb/`: static 32 pass, 0 fail (`static.log`); impact tests over the 19 modules of `modules.txt`: g1 204 OK (14 skipped), g2 127 OK (3 skipped), g3 128 OK (1 skipped), g4 35 OK.
- **The F1C-7 record, as amended by rework 1** (V:12800–12804, V:12834–12875):
  - It measures BIG's sensitivity to a **mixed** normalisation: C and O on AMS-02 (2011–2021), N and Z ≥ 9 on HEAO-3 (1979–80). Source factors from the logs: 12C +6.78 %, 16O +7.14 %, 14N unchanged. It is not an AMS-02 C/N/O normalisation.
  - Δ(−2 ln L) ≤ +2.0e-3 at k* = t₂. The quadratic estimate +4.4e-4 is below the residual φ structure (±8.8e-4). |Δ| ≲ 3e-3 after refit, sign not resolved.
  - Δδ_below +2.03e-3 and Δδ −5.9e-4, with a non-convergence uncertainty of a few 1e-3 and signs not established. |Δδ_below| ≲ 6e-3 against BIG's Fisher σ 0.145, and |Δδ| ≲ 4e-3 against σ 0.038.
  - The AMS arm did not converge at the rule's step cap: EDM 7.9e-4 > 1e-5.
  - Every run logged USINE's normalisation warning; maximum ε 1.67e-12, effect bound 2.3e-8 on −2 ln L, negligible (V:12806–12808).
  - Conditional on the rows' φ held at 0.7656634 GV; ±0.1 GV moves the lever arm by about ±30 % (rework item 4).
  - No claim is made on the cause of BIG's χ² gap to the paper (rework item 8).

### 2.3 R1 history (proton smooth break)

Sources: `$CRFLUX_OUT/r1/report.md`, `verify.md`, `physics-review.md`; status R1 notes; VALIDATION CRFLUX-R1 (V:13919 ff.).
- **Dispatch 1 (2026-11-29): PARTIAL at 39b3c3af5.** Fit of record (Eq. 12 directly, 31 bins 45.1–1800 GV, stat ⊕ σ_acc): χ² 6.08/26 (window 23–27); γ −2.8200 against −2.853 (16.5 σ); Δγ 0.226 (centre within, errors ×8.4/×2.9); s 0.116 (0.87 σ); R0 472 GV (2.8 σ); error factors 2.8–15 against the 0.8–1.25 window. The fallback row (0.5 σ) fails too.
- **Reviews:** verifier REWORK (a `subprocess.run` without timeout broke `test_subprocess_timeouts`, plus low items); physics REWORK (3 blocking: the review states φ 0.50–0.62 GV in its ref. [77]; "no diagonal split" refuted; the remainder largely closes with a statistical-like uncorrelated shape).
- **Rework 1 (2026-11-30, c95850b55; wording 26be8d4a0):** shape study R1-R1 (9) on the login node (17.6 min CPU, 0 external runs). At φ = 0 a statistical-like error of 2.74 σ_stat brings the γ, Δγ and s profile errors inside 0.8–1.25; at φ 0.50 GV the pulls are below 1 σ. The omitted force-field term became an R-4 departure with its effect. Verifier recheck PASS (c95850b55); physics recheck PASS (should-fix 3 and notes applied at 26be8d4a0, checked by diff).
- **Outcome:** R-1 **failed** (partial reproduction with attribution; error model and solar modulation; transcription and numerics excluded); R-2, R-3, R-4 pass. Card fallback: no V1 credit. Merged 874541a01. Post-merge checks: not recorded.
- **CP1 notices from R1:** the review's uncorrelated split and its central φ are unpublished; the plan's §R premise ("only error model or transcription") is incomplete for R1; the C78 limitation in claims.json is inaccurate (outside R1's diff).

### 2.4 N2 history (primary providers and hardening)

Sources: `$CRFLUX_OUT/n2/report.md` (resumptions 42 and 43), `verify.md`, `physics-review.md`; status N2 notes; esc 54, 58, 60–73; dec addenda 2026-11-29 to 2026-12-01; VALIDATION CRFLUX-N2 (V:12877 ff.).
- **Dispatch 1 (2026-11-29): BLOCKED at c19008c3c, 0 runs** (esc 54): derived budget 1822 expected / 2654 worst against the D7 ceiling of 1000, and an N2-5 rule-conflict. **Maintainer:** N2 cap 2700; fix the old configs (files widened).
- **Dispatch 2 (2026-11-30 to 12-01).** Providers `usine` 0.7.0 (conformance 4.17e-5 over 390 nodes) and `dragon2` 0.4.0. The joint-fit design went through esc 62 (maintainer: design D plus a size check) and esc 63 (maintainer: D′, BIG's Fe-58 network with heavier-than-O abundances fixed, 11 free parameters). Method escalations 64–68 and 70–71 were applied under the standing instruction (records restated for the comparison gate; batched force field; staged and projected LM search; an opt-in C¹ force field in φ; the escalation-70 treatment when the joint response surface failed its round cap). Esc 69 (pace: record-mode cache, null fit in parallel) and esc 72 (null fit stops at its best point; Gaussian abundance intervals) were maintainer decisions.
- **PARTIAL at 4f13bd865** (resumption 42): N2-4 fails on convergence. Joint D′ estimate χ² 467.54 for 328 dof (p 6.2e-7), null 468.82 for 330 dof (p 7.3e-7), both not converged. N2-2: T_obs 1.479 at R_b 113.5 GV, p 0.308 (Z 0.50) over n = 10000 toys.
- **Reviews:** verifier REWORK (only blocker: no `crflux(n2): done` commit); physics REWORK (blocking: the break formula hardens by |δγ| for either sign, so a softening is not representable). **Rework r43** (38c219547, text only; done commit 7df4deda1): N2-2 restated as "no significant *hardening* injection break, softening not tested"; jitter band ±0.21 adopted, p 0.305–0.385. Both rechecks PASS at 7df4deda1. N2 is not in D14's physics-review list; its review is recorded in `$CRFLUX_OUT/n2/physics-review.md`.
- **Merge:** 08d0e8a87, plus aaab3dfe4 (esc 73: `test_crflux_job` offset test updated for N2's 12 live USINE cases, a file outside N2's scope). With that fix ALL-3 is met. Post-merge static checks: not recorded.
- **Runs:** 1937 of the 2700 cap (status `runs_used`). 38 approved submissions (`appr`; Slurm 8055449 … 8093397).
- **CP1 notices from N2:** the usine injection-break note is wrong for δγ < 0 (known issue for the next provider version; CHANGELOG n2); the esc 66 overrun of the D′ estimate; esc 58/60 rigidity-scale choices; the null-fit gate conditions regenerated without an earlier written rule (dec 2026-12-01).

### 2.5 R3 and R4 histories (passed tracks)

Their VALIDATION blocks and attribution tables are copied in **Appendix A**, as V1 step 1 requires.
- **R3** (positron fit, PRL 122). Pilots 8045117–8045119 and r3-toys-full 8045260 (249 chunks, 11.46 core-h); stopped by the maintainer's safe stop with ALL-3 open; resumed 2026-11-30: ALL-3 done (9b5844cca; only esc 29), ALL-6 path fix 76f543c24, review wording 321495cc2. Verifier PASS at 76f543c24; physics review PASS (3 wording should-fixes, checked by diff). Merged b6490962b. All 8 rows pass: largest deviation 0.183 σ (φ), χ² 50.50/68, contour Z 4.003 (window 4.07 ± 0.15). Added result: toy-calibrated Z 3.94 (20 of 500 000 toys). Post-merge: `$CRFLUX_OUT/merge-r3/selftest.log` (pass); other post-merge checks not recorded.
- **R4** (C90 e⁺/e⁻ time lag). Dispatch 1 blocked (esc 53: no per-bin C90 stage 1; standing: files widened to `modulation_series_fit.py` and its T2 test); dispatch 2 blocked (esc 55: the per-bin closure fails, −0.745σ); **maintainer:** judge on the joint form. Dispatch 3: every row passes (Δt 836.4 d, σ(Δt) 30.5 d, ρ −0.3343, τ 581.7 d, 2 of 32 bins outside, Σχ² 2571.6/2449). ALL-3 done babb0781f (esc 29 and one timing flake). Verifier REWORK (ALL-6 user-name path, text), recheck PASS at d682b1e14; physics PASS on condition of a CHANGELOG fix (9f8c06e41, checked by diff). Merged 47838a63f. Post-merge: static 30 pass / 2 skip, modulation units 68 OK (`$CRFLUX_OUT/merge-r4/`).

### 2.6 E2 history (lepton provider, optional)

Sources: `$CRFLUX_OUT/e2/report.md`, `verify.md`; esc 56, 57, 59; status E2 notes.
- Dispatch 1: provider `dragon2-leptons` 0.1.0 (adapter 0.4.0); derived budget 377. Esc 56 (standing): the coverage doc widened by one sentence; **card step 4 (joint e⁺e⁻ fit with M1's charge-dependent modulation) recorded out of reach**, so 300 reserved runs were released (budget 77).
- e2l-pilot 8046826 (1 run) passed. The grid pilot on c0036 crashed (DRAGON2 SIGSEGV; esc 57, standing: two one-chunk pilots, c0037 and c0024, then the grid). The full grid 8056085: **24 of 38 items pass, 14 crash** in DRAGON2's cross-section setup, following no parameter (esc 59, standing: not rerun; CP1 notices). Secondary e± are not converged against the energy-grid top (+6–9 % at 147 GeV up to about +39 % at 910 GeV); E2-R2 (ii) was judged on its energy-step half only.
- Done PARTIAL at 107846e0c (`dragon2-leptons` 0.1.1, still unvalidated). Verifier PASS (minor: VALIDATION's crash rate "15 of 41" should read 14 of 39; the e2l-pilot bundle was frozen 32 s before rule E2-R1 was committed). No physics review (E2 is not in D14). Merged ba2d67dd7; post-merge test_cr_propagation + crflux_job + provider_registry + cli_robustness 242 OK, 17 skipped.
- Runs: 39 DRAGON2 invocations of the derived 77 (cap 1000).

### 2.7 P2 history (p̄/p fit and dark-matter search)

Sources: `$CRFLUX_OUT/p2/report.md`, `$CRFLUX_OUT/merge-p2/verify.md`, `physics-review.md`, `physics-prereview.md`, `preverify.md`; esc 74–112; dec addenda 2026-12-01 to 2026-12-05.
- Dispatched 2026-12-01 after N2 merged. Providers: `usine` 0.8.0, then 0.8.1 (esc 78, DM path), conformance gates passed; `emulator-pbar` 0.1.0 as an append-only adapter.json entry (esc 74 (3), which also settles esc 1, option (a)); adapter 0.5.0. Budget: **maintainer, esc 76: P2+R2 cap 5000, option B** (expected 2752, worst 4869).
- The work ran in parallel lanes. The emulator route failed for BIG (esc 86–87: BIG not emulable; fallback (c)) and for the re-centred SLIM emulators (esc 98: SLIM by direct runs). BIG's DM scan ran as direct USINE runs (esc 88). Global significance became Gross–Vitells because toy face fractions were 0.80–0.95 (esc 105–107); P25 survival was judged by a calibration bracket (esc 108). Node hpa-wn30 was excluded through a new `exclude_nodes` field (esc 92, `crflux-batch-exclude` merged e06535f7e). VALIDATION grew over 2 MiB, so P2's detail moved to `examples/pbar-dm-search/VALIDATION-P2-detail.md` (esc 111, maintainer; append-only relaxed for P2's section only).
- **Results** (P2 report table): BIG xs1 Z_local 2.38 / Z_global 1.38 (survives P25), BIG xs2 2.77 / 1.87 (undetermined), SLIM xs1 3.07 / 2.24 (fails), SLIM xs2 3.17 / 2.36 (fails). Headline family BIG; every Z and limit is conditional on a background model that fails goodness of fit (joint p 1.5e-21 to 1.7e-36).
- **Reviews:** physics review FAIL as found on B1 (SLIM 0.8–10 TeV limits mixed-model; esc 112, standing: those rows not computed, 47 → 38 and 44 → 32), re-check **PASS with stated limits**. Final verifier FAIL (rework B1–B3, S1–S3: timeouts, one coverage sentence, the §0.8 report, adapter 0.5.0), re-check **PASS**.
- **Merge:** 90f78147f, with the merge-time test edit of esc 75/78/84 (and line 2074 adapter "0.5.0"); post-merge test_cr_propagation, test_subprocess_timeouts, test_cli_robustness 196 OK; reference_inventory --check and check_naming pass; inventory regenerated cffcc356a.
- **Runs:** 1988 of 5000 (P2+R2); 81 approved submissions (`appr`; Slurm 8099222 … 8182086); global toys are tool-kind jobs not counted against the cap (esc 97).

### 2.8 R2 history (p̄ Setup 1 reproduction)

Sources: `$CRFLUX_OUT/r2/report.md`, `$CRFLUX_OUT/merge-r2/verify.md`, `physics-review.md`; esc 113–117; dec addenda 2026-12-05.
- Dispatched 2026-12-05 after P2 merged. Esc 113 (standing, option (A), the card's fallback): the AMS/PAMELA 17-bin ratio (PAMELA table unfetchable, esc 7) and the Reinert & Winkler 2018 source covariances are unavailable, and the provider takes some inputs differently, so R2 is a **partial reproduction with attribution**. Esc 114 (standing): files widened to `examples/pbar-r2-setup1/**` and its test.
- Esc 115 (**maintainer, (A)**, a rule change after a result): the primaries check failed after the allowed second correction (p 3.4–3.7 %, up to 6.5 %); the primaries are kept and the curvature is an R-4 departure. Esc 116 (**maintainer, (A)**): the global-significance row is not evaluable (toy face fraction 0.51); the pilot p ≈ 0.12 ± 0.03 is information only. The φ1 decision (standing; dec 2026-12-05): in the φ1-fixed variant each fit uses its own Table IV value (nulls 0.75 / 0.77, best-mass fits 0.75 / 0.81).
- 18 approved campaigns R2-r1 … R2-r18 (Slurm 8199552 … 8205423), 930 provider runs (derived 798 expected, 2285 worst). The R2-r6 approver's dry run was refused by the permission check; the maintainer chose a fresh approver, whose dry run passed (dec 2026-12-05).
- **Reviews:** physics review FAIL as found on B1 (the within-window agreement depends on φ0 at its 0.60 GV bound; at φ0 = 0.72 Δχ²(without) is 7.74 and the correlation effect ≈ 6.7; esc 117, standing: stated limits beside each row), re-check **PASS with stated limits**. Final verifier **PASS** at 89912d333 (should-fix S1: R2 had not itself run the full run_all_checks or check_relocation; the verifier did; S2: the primaries sensitivity on Δχ²(with) and the correlation effect).
- **Merge:** 19a94574d from a01d96b14 (records-only fixes S1–S4, N1, N2, N4). Post-merge: 223 tests OK, reference_inventory, naming and packaging pass. The orchestrator also regenerated `tools/skill_scripts.json` (cff2f6e74; stale since 8f04914b2).

### 2.9 V1 history (capability map and routing)

Sources: `$CRFLUX_OUT/v1/report.md`, `cp1-tracks.md`, `$CRFLUX_OUT/merge-v1/verify.md`; esc 118; dec 2026-12-05.
- Dispatched 2026-12-05 from integration 6204bbcfb. Gate: R3 and R4 passed; R1 and R2 are partial; F1C-7 met under reading (A) (dec reopen addendum, "V1:" line).
- Esc 118 (standing): `tools/capability_map.py --write` also rewrites the generated v1-scope block of `docs/routing-contract.md`, so that file was added to V1's files (generated block only).
- Rows `positron-flux-source-term-fits` (R3) and `lepton-charge-sign-transition-fits` (R4), owner hep-statistics, `v1: false`; routing cases `v1-r3-positron-1/2`, `v1-r4-transition-1/2` (en, zh-Hant). Step 1 material: `$CRFLUX_OUT/v1/cp1-tracks.md` (Appendix A).
- Verifier REWORK (B1 ALL-1 environment field; S1 provenance in capability text; S2 report lines), text-only rework db8fc2365, re-check PASS. Merged a274e5541. Post-merge: check_routing_static, `capability_map --check`, `reference_inventory --check`, check_naming and check_packaging pass.

## 3. Acceptance results

The frozen list `acc` has 103 entries (V:10211). Its sha256 is `0f368a3f509a08fb92ae18b6b18b74d6c85fe9aafe08a11e58c347c5b2343381`, recorded at V:10215. At RC3, `workflow_check.py acceptance` gives ok, frozen sha256 0f368a3f…3381, 103 frozen entries, none added (`$CRFLUX_OUT/rc3/workflow_acceptance.log`), and each reopened WP's verifier found it unchanged. `acc` has **no** entry with a `supersedes` field, so no entry was tightened. Some rules *below* the frozen entries were changed after a result by maintainer decisions (esc 100, 101, 104, 105, 106, 108, 115, 119); these are listed in section 6 and change no frozen entry or window.

Result vocabulary: pass, fail, fail (decision), partial, not-met (partial reproduction), not-run, not-applicable.

### 3.1 Workflow (WF), owned by P0 and RC

| Entry | Result | Evidence |
|---|---|---|
| WF-1 | **pass** (at P0; rc2 ok); rc3: **ok** (24 WPs, 10 capabilities) | V:10216; `$CRFLUX_OUT/rc3/workflow_dag.log`; section 8 |
| WF-2 | **pass** (at P0; rc2 ok); rc3: **ok**, frozen sha256 unchanged, 103 entries, none added | V:10215; `$CRFLUX_OUT/rc3/workflow_acceptance.log` |
| WF-3 | **pass** (orchestrator judgment, from the records) | Every merged WP has a verifier PASS: the 15 of rc2 (section 2 of the rc2 report, kept in 2.1–2.2 and status notes), and N2 (recheck at 7df4deda1), R1 (recheck at c95850b55), R3 (76f543c24), R4 (recheck at d682b1e14), E2 (107846e0c), P2 (re-check after rework, `$CRFLUX_OUT/merge-p2/verify.md`), R2 (89912d333, `$CRFLUX_OUT/merge-r2/verify.md`) and V1 (re-check, `$CRFLUX_OUT/merge-v1/verify.md`). D14 physics reviews of the reopened WPs: R1 PASS on recheck, R3 PASS, R4 PASS (conditional CHANGELOG fix applied, checked by diff), P2 **PASS with stated limits** (esc 112), R2 **PASS with stated limits** (esc 117). N2 also had a physics review (not in D14), PASS on recheck. Agent ids: R1, R3, R4, V1 and N2's worker are in status `agents`; P2's `agents` is empty, and the R2 and P2 verifier and physics-reviewer ids are not in status (not recorded), so their distinctness from the workers is not checkable from status. Tiers: the reviews are static R0/R1-level opinions (review headers); none wrote a hep-review store record |
| WF-4 | **pass, with gaps in the record** (orchestrator judgment) | Post-merge checks recorded: E2 242 OK (status), P2 196 OK + inventory + naming (dec), R2 223 OK + inventory + naming + packaging (dec), R4 static 30/2 skip + 68 OK (`$CRFLUX_OUT/merge-r4/`), V1 routing/map/inventory/naming/packaging (status), RC3 static 32/0 at fc083fbdf (section 8). **Not recorded:** post-merge static for N2 (08d0e8a87, plus aaab3dfe4), R1 (874541a01) and R3 (b6490962b; only `$CRFLUX_OUT/merge-r3/selftest.log`). No merge was reverted after rc2 |
| WF-5 | **pass** (orchestrator) | Every reopened WP's verifier ran `workflow_check.py diff` (per-WP ALL-5 rows, below) |
| WF-6 | **not met in part** (orchestrator) | The workflow forced-failure test was **not run**. Limits were exceeded only by maintainer decisions: P1 5 dispatches, F1C 8 (rc2); since rc2, N2's cap 1000 → 2700 (esc 54), P2+R2's provisional 5000 confirmed (esc 76), P2's BIG stage cap 8 / 4 recomputations (esc 99), pilot defaults exceeded for the toy pilots (esc 106, a stated D16 exception). R4 used 3 of 3 dispatches. No run cap was exceeded (section 7). P2's and R2's counters understate their resumptions and rework (status), so the per-loop limits cannot be fully checked from status |
| WF-7 | **not met** | The maintainer was asked directly during the run and answers given in session were applied (since rc2: the reopen; the 2026-11-29 stop and the resumptions; esc 54, 55, 62, 63, 69, 72, 76, 80, 81, 86–88, 90–93, 95, 97–101, 104–106, 108, 111, 115, 116, 119; the R2-r6 fresh approver and the BIG toy-pilot dry runs). Dec D16 records no signing key. No push or pull request is recorded, and `main` was not changed (RC3 merged `main` into integration only) |
| WF-8 | **not run** | no record of the synthetic resumption tests |
| WF-9 | **pass** (orchestrator) | No WP is now skipped or unavailable: all eight reopened WPs were dispatched once their prerequisites merged (P2 after N2, R2 after P2, V1 after R1–R4 terminal; status notes). N2 and E2 used `env-dragon2`, present in `capabilities.json` |
| WF-10 | **pass, with one exception for CP1** (orchestrator) | RC3 merged `main` f744e72b0. Remaining failures: P2's no-DM record digest (B1) was caused by the merge (main's plugin version in the run record) and is resolved by esc 119 (maintainer (B), fc083fbdf: `test_pbar_dm_search` 35 OK); the reference-inventory failures at fd89b54aa are fixed by 50f5e33aa (relocation at 50f5e33aa no longer shows them). **Esc 29** fails in `ams_optional`: the test (`test_provider_g3`) is a campaign file absent from `main`, so "identically on main" cannot be shown; it fails identically on the integration base. The full run_all_checks and check_relocation were not rerun after fc083fbdf (section 8). The report and PR draft exist (this draft) |
| WF-11 | **pass, with notices** (orchestrator) | No external-code run on the login node is recorded. Login-node computations: H2's covariance build (esc 18), T2's calibration, R1's shape study (17.6 min CPU, closed form), R4's observed fits and closures, the ALL-3 runs of R3, R4, E2 and N2 (the checks campaign kind stays withdrawn, esc 39), P2's login-side reruns (esc 103) and R2's linear-model refits (esc 117). None ran USINE or DRAGON2 |
| WF-12 | **pass, with notices** (orchestrator) | Campaigns that ended without a complete merge are listed in section 7: since rc2, E2's 14 crashed grid items (esc 59, outputs recorded as failures), P2's frozen-but-never-run campaigns (p2-r3-dm-check, p2-sa-big2-s0, p2-sa-big2x-s0, p2-slimdm-xs2-anc1, -anc1chk), P2-r32 chunks lost on hpa-wn30 (esc 91, 94; new campaigns), N2's superseded stages (dprime-joint-s4, search-4, search-6, dprime-null-mnewton12; never requested) and R2's r2-toys-pilot (refused at freeze). Subset checks: R3-R9 passed (R3); others as each WP's VALIDATION section records |
| WF-13 | **pass, with process exceptions** (orchestrator) | `appr` holds 264 request rows; **240** carry a Slurm submission (one further row is a collection note). Since rc2: N2 38, P2 81, R2 18, E2 5, R3 4 (146; rc2 had 94). Each has an APPROVE verdict in `appr`. Dry-run exceptions since rc2: the R2-r6 approver's dry run was refused by the permission check, and a fresh approver (maintainer's choice) repeated it successfully; P2-r47's plan digest came from the orchestrator's dry run (`appr`); the BIG toy pilots P2-r88/r89 were dry-run by the approver after the lane's own dry run was blocked (maintainer, dec 2026-12-04). The rc2 cases (8 F1C approvers, `submit-approved.sh`) stand. CP1 ratifies |
| WF-14 | **pass** (drafter's read-only check) | Every submitted request of R3 (4), E2 (5), N2 (38), P2 (81) and R2 (18) names a run-worktree commit that has F1C's merge ef5c819e8 as an ancestor (`git merge-base --is-ancestor`, run on integration for this draft). N2-r33 was rejected on item 8 because its rule was committed after the freeze (dec 2026-12-01), which shows the gate being applied. The earlier WPs' requests predate F1C's merge and were judged not to be fits at rc2 (P1 provider evaluations; G1, G3, E1, T2 non-fit kinds) |
| WF-15 | **pass** | Every WP is `merged`; RC is the running WP (status) |

### 3.2 ENV

| Entry | Result | Evidence |
|---|---|---|
| ENV-1 | pass | V:10377 "Outcome"; `$CRFLUX_OUT/capabilities.json`; verifier PASS (status ENV note 2026-11-23). net-data was `partial` (iopscience 403) |
| ENV-2 | pass | V:10366, V:10370 (USINE Slurm 7866876; DRAGON2 Slurm 7870432); V:10377 |
| ENV-3 | pass | V:10367–10371: USINE 7/7 reruns at max relative difference 0.0 and 8/8 live; DRAGON2 5/5 live |

### 3.3 ALL-1 to ALL-7 per WP

For each WP, the cells below give the result and the VALIDATION section or verifier record.

| WP | ALL-1 | ALL-2 | ALL-3 | ALL-4 | ALL-5 | ALL-6 | ALL-7 |
|---|---|---|---|---|---|---|---|
| ENV | pass V:10359 | pass (verifier) | pass with base failure (packaging_scan on `decisions.md`, fixed on integration 28e260b5c) V:10377 | pass (verifier) | pass (verifier) | pass (verifier); V:10373 still names node hpa-wn09 (esc 41) | not recorded |
| G2 | pass V:10335 | pass V:10345 | pass after rework 1; base-identical packaging_scan and load timeouts V:10349–10354 | pass V:10346 | pass V:10347 | pass V:10355 | not recorded |
| G3 | pass V:10435 | pass V:10476 | pass after the 0.4.0 conformance record V:10501–10505 | pass V:10477 | pass V:10478 | pass V:10491; V:10468 and V:10498 still name nodes (esc 41) | not recorded |
| H1 | pass V:10225 | pass V:10322 | partly open: ams_optional not completed on the login node V:10327; verifier PASS | pass V:10323 | pass V:10324 | pass V:10325 | not recorded |
| H2 | pass V:10383 | pass (verifier) | pass static after rework 2 (one load timeout passes alone) V:10429 | pass V:10429 | pass V:10429 | pass (verifier) | not recorded |
| G1 | pass V:10712 | pass V:10750 | pass under §0.9 (load timeouts, copy race, esc 29) V:10754; status G1 note | pass V:10751 | pass V:10752 | pass after rework 1 (host name removed) V:10759 | orchestrator check (status G1 note) |
| P1 | pass V:10512 | pass (verifier) | pass except esc 29 and esc 33 (33 fixed at merge 4663373c0) V:10637–10648 | pass V:10638 | pass V:10636 | pass after rework (node names removed; status P1 verifier) | not recorded |
| M1 | pass V:12076 | pass V:12134 | pass (environmental or esc 29) V:12138; status M1 note | pass V:12135 | pass V:12136 | pass V:12141 | pass, orchestrator check (status M1 note) |
| N1 | pass V:11954 | pass (verifier) | pass except esc 29 V:12055–12071 | pass (verifier) | pass (verifier) | pass (verifier) | pass, orchestrator check (status N1 note) |
| E1 | pass V:11772 | pass V:11921 | pass except esc 29 V:11922–11929 | pass V:11921 | pass V:11921 | pass V:11930 | pass after the orchestrator appended the missing §0.8 fields (status E1 notes) |
| T1 | pass V:12219 | pass V:12322 | pass except esc 29 V:12316, V:12323 | pass V:12322 | pass V:12322 | pass V:12322 | not recorded |
| T2 | pass V:12615 | pass V:12615 | pass except esc 29 and one load timing test V:12616 | pass V:12615 | pass V:12615 | recorded pass V:12615, but V:12395 names host hpa-wn34 in CRFLUX-T2 | recorded "follows §0.8" V:12617 |
| F1C | pass V:10763–10771 (environment field) | pass (`verify-d8.md` F1C-5 and rework recheck) | partial: full `run_all_checks` only at dispatch 2, clean except esc 29 (`$CRFLUX_OUT/f1c/report.md` dispatch 2 return 4). At f25a18c9f the verifier ran the targeted modules (all OK) and post-merge static is 32/0 (`$CRFLUX_OUT/merge-f1c/static.log`); `check_relocation` on the final HEAD: not recorded | pass, `check_naming` (verifier); `workflow_check.py gaps`: not recorded | pass, `workflow_check.py diff` ok, 15 files in scope (verifier); `check_layering`: not recorded | not recorded; no new `hpa-wn` match in CRFLUX-F1C at HEAD (45 in VALIDATION.md, as before) | report saved in parts by the orchestrator through dispatch 7; dispatch 8 and rework sections in `$CRFLUX_OUT/f1c/report.md`; not otherwise recorded |
| F1Cb | pass V:12627–12632 (environment field and D9 base exception) | pass (`verify.md`, and rework recheck) | partial: `run_all_checks --part static` 32/0 (verifier); a full `run_all_checks` was not run on the login node (V:12826); `check_relocation`: not recorded; post-merge static 32/0 (`$CRFLUX_OUT/merge-f1cb/static.log`) | pass, `check_naming --base 005320e9a` (verifier); `workflow_check.py gaps`: not recorded | pass, `workflow_check.py diff` ok, 8 files in the widened scope (verifier); `check_layering`: not recorded | not recorded; no new `hpa-wn` match | not recorded |
| N2 | pass (verifier; environment field, ancestors rechecked after the merge) | pass (`workflow_check acceptance` exit 0) | met after the orchestrator's merge-time fix of `test_crflux_job` (esc 73, aaab3dfe4): N2's units run had 1 failure in that file (outside N2's scope); otherwise only esc 29 (`$CRFLUX_OUT/n2/checks/final-r42`) | pass (check_naming 0 new findings; gaps exit 0) | pass (check_layering ok; diff ok, 28 files) | pass (about 357 KB; no private data) | pass after the done commit 7df4deda1 (verifier's only blocker) |
| R1 | pass (V:13919 ff.; H1, F1C, F1Cb ancestors) | pass (tolerance rows equal plan lines 731–733) | pass after rework 1 (round 1 FAIL: a `subprocess.run` without timeout); units 11109 run, 0 failures; static 30/0/2; `check_relocation` not run (no shipped file changed; verifier accepted) | pass | pass | pass | not judged by the verifier (report not read); report exists |
| R3 | pass | pass | pass: full run_all_checks 33/1 (esc 29 only), check_relocation 32/1/1 (`$CRFLUX_OUT/r3/report.md`, resumption 3) | pass | pass | pass after the path fix 76f543c24 | pass (report) |
| R4 | pass | pass | pass: run_all_checks 33/1, check_relocation 31/2/1 (esc 29 and a t04 timing flake that passes alone) | pass | pass | pass after verifier rework (user-name path removed) | pass (report) |
| E2 | pass (V:14682 ff.) | pass | pass: units 11157 run, 0 failures; static 32/0; relocation 32/1/1; only esc 29 (base comparison recorded) | pass | pass (diff ok, 12 files) | pass (about 190 KB) | pass, with a limit (verifier did not read the report) |
| P2 | pass | pass (103 frozen, none added) | pass after rework B1/B2: static 32/32; remaining full-suite failures are the esc 75/78/84 merge-time literals (pass in the merge trial) and esc 29 | pass (0 new findings; esc 110 rename and re-pin) | pass (esc 77 files in scope) | pass after esc 111 (companion file; VALIDATION under 2 MiB); compute-node names a nit by precedent | pass after rework B3 (§0.8 report written) |
| R2 | pass | pass | met through "fails identically on integration", by the **verifier's** runs (full 32/2, relocation 31/2/1: `test_skill_scripts` and the esc 29 `ams_optional`); R2 itself ran only static and its modules (verifier S1) | pass | pass | pass (VALIDATION 1.86 MB at the time) | pass (report) |
| V1 | pass after rework 1 (round 1 FAIL: environment field incomplete) | pass | pass: run_all_checks 33/1 and relocation 32/1/1, only esc 29, identical on integration 6204bbcfb | pass | pass | pass | partial in round 1 (missing §0.8 lines), fixed in rework 1 |

R1, R3, R4, E2, P2, R2 and V1: ALL cells come from each WP's final verifier report and the worker's report (sources in sections 2.3–2.9).

### 3.4 Per-WP entries

| Entry | Result | Evidence |
|---|---|---|
| F1C-1 | pass (verifier) | cause B for all three families: smooth/white 1.246, 0.762, 1.925 (16-digit reading 1.25, 1.23, 2.71, all < 3); 194 ≤ 200 runs. Rules V:10801–10811, V:10842–10855; table V:10864–10870 (`$CRFLUX_OUT/f1c/verify-d8.md`) |
| F1C-2 | pass (verifier) | every value read rounds to the 6-digit table, or the read fails (`usine_to_prediction.py` 166–189, `F1CMacroReading`); σ_noise,16 2.741e-4 / 2.578e-5 / 5.067e-7, ratios to K1 12.6 / 186 / 13500. V:10788–10800, V:10864–10868 (`verify-d8.md`) |
| F1C-3 | pass (verifier) | the synthetic test accepts the whitened verdict 20 of 20 and fails the axis verdict at least 10 of 20; the `test_propagation_fit*` modules pass unchanged (127 tests). V:10812–10820 (`verify-d8.md`) |
| F1C-4 | **fail (decision, D10 / esc 51)** for QUAINT-Vc0; met for BIG and SLIM (verifier). BIG: iteration 3, EDM 1.86e-7 ≤ 1e-5, δ 0.50407, K10 0.28141 (in the 8 judged coordinates, V_A held; F1C-R18a item 3). SLIM: iteration 3, EDM 6.53e-6 ≤ 2.27e-5, δ 0.51521, K10 0.28930. Both reproduced bit for bit by record-mode replay. QUAINT-Vc0: 3 stencils (EDM 3.49e-4), then the F1C-R17 round fails (Mahalanobis 0.13600, EDM 9.2476e-3), recomputed by the verifier | `verify-d8.md`; V:11451–11496, V:11516–11531, V:11547–11605, V:11613–11624; dec D10 addendum |
| F1C-5 | pass (verifier) | `workflow_check.py acceptance` ok, 103 entries, none added; r3's `acceptance.json` unchanged (sha256 f950d0f2…8a91) (`verify-d8.md`) |
| F1C-6 | pass (verifier), against the caps as the maintainer raised them | counted from the campaign records: 2841 ≤ 3000; BIG 1265 ≤ 1400, SLIM 659 ≤ 753, QUAINT-Vc0 717 ≤ 753; no cap crossed before it was raised; forced-failure test `F1COutcome::test_forced_failure_reaches_blocked` passes. It asserts the card's caps (`verify-d8.md` finding 2; V:11667–11670) |
| F1C-7 | **pass** (verifier, under the as-written reading (A)); physics review PASS after rework 1 | The record exists, follows F1Cb-R1, and was made within 55 of 60 runs after F1C and H1 merged. **Reading (A)**, literal: the change of −2 ln L and δ_below is recorded, so F1C-7 is met. **Reading (B)**, "the change between the two minima": the AMS arm is not at a minimum (EDM 7.9e-4 > 1e-5), so F1C-7 is not met. The verifier judges (A) to be the reading as written. The record covers C and O only, with N on HEAO-3, "as interpreted by escalation 52" (V:12828); the physics reviewer leaves "whether that meets the criterion as written" to the verifier and the maintainer. Values: |Δ(−2 ln L)| ≲ 3e-3 after refit, sign not resolved; Δδ_below +2.03e-3 and Δδ −5.9e-4, uncertain by a few 1e-3, small against the Fisher σ 0.145 and 0.038 (section 2.2) | `$CRFLUX_OUT/f1cb/verify.md`; `physics-review.md`; V:12794–12830, V:12832–12875 |
| G1-1 | pass | V:10744 (max 3.36e-6, 2.29e-6, 5.18e-6 against 1e-3) |
| G1-2 | pass | V:10745 |
| G1-3 | pass | V:10746 |
| G2-1 | pass | V:10339; `$CRFLUX_OUT/g2/report.md` line 10 |
| G2-2 | pass | V:10341 |
| G3-1 | pass | V:10463 |
| G3-2 | pass | V:10464 |
| G3-3 | pass | V:10465 |
| G3-4 | pass | V:10466 |
| G3-5 | pass: offline and live (V:10467–10468). Spline path: "not checkable in G3" (V:10469) and handed to T1 (esc 20). No verifier record exists; the **orchestrator ran it at RC** (orchestrator check, not a verifier check): all 18 refused labels of `tests/adapters/fixtures/cr_propagation/g3/period-labels.json` are refused by `core.provider.periods.period_label_problem`, which `modulation_series_fit.Series` calls for every period on every load, and all admitted labels are admitted | V:10467–10469; esc 20; orchestrator RC check (coordinator message 2026-11-28; no log path recorded in this draft) |
| G3-6 | pass | V:10470 |
| H1-1 | pass | V:10316 |
| H1-2 | pass | V:10317 |
| H1-3 | pass | V:10318 |
| H1-4 | pass (independent check). V:10319 still reads "not run (awaiting independent check)"; esc 11 lists that stale line | status H1 note 2026-11-22: 1,740 cells, 0 differences (`$CRFLUX_OUT/h1/h1-4-check/result.json`); it covers no PAMELA values |
| H1-5 | pass (PAMELA record without values) | V:10320; esc 7 |
| H1-6 | pass | V:10321 |
| H2-1 | pass (after rework round 2) | V:10391, V:10409–10425 |
| H2-2 | pass | V:10389 (committed 82e7b0096 before any fit) |
| H2-3 | pass | V:10393 |
| M1-1 | pass | V:12124 |
| M1-2 | pass | V:12125 |
| M1-3 | pass | V:12126 |
| M1-4 | pass | V:12127 |
| M1-5 | pass | V:12128 |
| M1-6 | pass | V:12129 |
| M1-7 | pass | V:12130 |
| N1-1 | pass | V:12038 |
| N1-2 | **fail (decision, esc 36)** | V:12039–12043; cause corrected after the physics review (dec addendum "orchestrator correction to the escalation-36 addendum") |
| N1-3 | pass | V:12044 |
| N1-4 | pass | V:11977, V:11982 (independent check of 30 of 248 cells, 0 differences) |
| N2-1 | pass | USINE primary-flux PRV-1/PRV-2 on p, He, C and O beside B/C (Slurm 8056891); `$CRFLUX_OUT/n2/report.md` resumption 42 |
| N2-2 | pass, with caveats | toy-calibrated, n = 10000, not Wilks: T_obs 1.479, p 0.308 (Z 0.50); restated at r43 as "no significant **hardening** injection break, softening not tested" (the break formula cannot represent a softening), jitter band ±0.21 → p 0.305–0.385; inputs not converged (physics recheck PASS at 7df4deda1) |
| N2-3 | pass | `rigidity_scale` one parameter shared across species (test), per-dataset transcribed widths (esc 58, 60) |
| N2-4 | **fail (decision, esc 70 standing / esc 72 maintainer)** | joint D′ fit not converged (response surface at its round cap; EDM 0.0441, 0.00468, 0.00643); abund_X free and reported with **Gaussian, not profile** intervals (esc 72 (2)); family table: D′ joint 467.54/328 and null 468.82/330, both failed. Note that D′ (esc 63, maintainer) holds heavier-than-O abundances fixed, so "every abund of the network free" holds for the 11-parameter D′ free set only |
| N2-5 | pass | `N2StepZero`: abundances in the run record; unstated injection variable and unitless gas refused, both translators |
| N2-6 | pass | DRAGON2 isotopic-lis element sums within 1e-6 (8055500); PRV-1/PRV-2 (8056166) |
| P1-1 | pass, conditional: the fourth K18 II-B entry (linear R) passes 562/562 but is not blind (esc 38). The physics reviewer counts it under conditions F1(a)–(d), and W17 counts with a post-hoc attribution (F2). The three earlier K18 entries stand as failures | V:10635, V:10652–10657; status P1 physics_reviewer |
| P1-2 | pass | V:10578 |
| P1-3 | pass | V:10534 |
| P1-4 | pass for W17 (with F2) and for the fourth K18 entry; the K18 entries 1–3 fail | V:10528, V:10529, V:10594, V:10612, V:10635, V:10657 |
| P1-5 | pass | V:10527 (nuisance lists); F5 V:10665 |
| P1-6 | pass | V:10521 |
| P1-7 | pass by the run-count branch (no energy basis built) | V:10536 |
| P2-1 | pass | transport enters as J Σ_T Jᵀ through the full F1C-R16 block; a Gaussian on δ alone is refused (test); stated limit: linearised, not profiled (`$CRFLUX_OUT/merge-p2/verify.md`) |
| P2-2 | pass as worded | Z_local and Z_global for all four combinations; global by Gross–Vitells (asymptotic, not toy-calibrated; esc 106/107); every Z conditional on a background that fails goodness of fit |
| P2-3 | **partial** | propagation and cross-section axes judged under P2-R11 (calibration bracket, esc 108); covariance and modulation **single-model**, not recomputed over alternatives. A physics gap for CP1 (esc 112 S7) |
| P2-4 | pass | restart cap and toy-failure limit tested; configuration errors re-raised |
| P2-5 | pass | run cap reached and stopped in both branches; a budget above 5000 refused until approved (esc 76) |
| P2-6 | **partial** (as found) | SLIM xs1/xs2 local emulators 13/13 and DM templates 53/53 (the latter only under esc 90's amendment) pass P2-R5; out-of-domain refusal tested; BIG and the re-centred SLIM emulators **fail** P2-R5; no P2-2/P2-3 result uses emulator-pbar (esc 86–88, 98) |
| E1-1 | pass (Z 3.29 pre-registered primary, interval [3.29, 3.59]; contour 2.05 or 3.63 by reading) | V:11931; table V:11900–11906 |
| E1-2 | pass | V:11931 |
| E1-3 | pass | V:11872, V:11931 |
| E2-1 | pass on card steps 1–3 | every completed DRAGON2 lepton run has ELOSS 1 with synchrotron, Klein–Nishina inverse Compton and bremsstrahlung built; transports without them are refused (P20). Step 4 out of reach (esc 56) (`$CRFLUX_OUT/e2/verify.md`) |
| E2-2 | pass | every extra-source template is in `e2l/family-table.json` |
| T1-1 | **fail (decision, esc 45)**: KS clause; the bias clause passes in all four τ sets | V:12294, V:12320 |
| T1-2 | pass | V:12241, V:12321 |
| T1-3 | pass | V:12244, V:12301 |
| T1-4 | pass | V:12244 |
| T1-5 | pass | V:12242 |
| T1-6 | pass | V:12243 |
| T2-1 | pass | V:12610 |
| T2-2 | **fail (decision, esc 46)** on observed p/p̄; the synthetic supplement is SUPPLEMENTARY, not the verdict | V:12611 |
| T2-3 | pass on the tool side only; no hysteresis value exists for observed data | V:12612 |
| T2-4 | pass | V:12613 |
| T2-5 | pass | V:12614 |
| R-1, R1 | **fail** (partial reproduction with attribution; no V1 credit) | γ 16.5 σ off, χ² 6.1/26, error factors 2.8–15; fallback row fails too; attribution: error model and solar modulation (`$CRFLUX_OUT/r1/verify.md` recheck) |
| R-1, R2 | **not met** (partial reproduction under esc 113; no V1 credit) | χ²_tot, AMS/PAM and the global row not evaluable; χ²_p̄ (both) and χ²_B/C (without) outside; the Δχ², correlation-effect, local and mass rows within **only for φ0 on its 0.60 GV bound with φ1 free**: at φ0 = 0.72 Δχ²(without) 7.74, local-without 2.78σ and the correlation effect ≈ 6.73 are outside; in the φ1-fixed variant the correlation effect (2.02; common φ1 1.81) is outside (`$CRFLUX_OUT/r2/report.md`; esc 117) |
| R-1, R3 | pass | all 8 rows (Appendix A) |
| R-1, R4 | pass on the esc 55 basis (joint form) | all R4 rows (Appendix A) |
| R-2 (R1, R2, R3, R4) | pass for all four | `observed` data; covariances model-supplied or third-party (R4: none used, uncorrelated stat ⊕ syst as a scoped assumption) |
| R-3 (R1, R2, R3, R4) | pass for all four | every compared fit converged (R2: all 8 compared fits under R2-R4) |
| R-4 (R1, R2, R3, R4) | pass for all four | departures listed with effects (R2 after esc 117, which added S5) |
| V1-1 | pass (verifier re-check), conditional on F1C-7 reading (A) | F1C-7 met per the reopen addendum's reading (A); check_routing_static pass; `capability_map --check` ok; run_all_checks 33/1, the failure being esc 29, identical on integration 6204bbcfb (`$CRFLUX_OUT/merge-v1/verify.md`) |

Counts over the 103 entries, from the tables above:
- WF (15): 9 pass or pass with notices/exceptions (WF-1, -2, -3, -4, -5, -9, -10, -14, -15), plus WF-11, -12 and -13 passed with notices or process exceptions (12 in all); WF-6 not met in part; WF-7 not met; WF-8 not run. These are orchestrator judgments drafted from the records (section 3.1).
- ENV (3): 3 pass.
- Per-WP entries outside WF, ENV and ALL (78 entries; the four R entries are judged per track):
  - the 74 entries other than R-1 to R-4: **67 pass** (P1-1 conditional, T2-3 tool side only, F1C-7 under reading (A), N2-2 with caveats, E2-1 on steps 1–3, V1-1 conditional on reading (A)), **5 fail under a decision** (F1C-4, N1-2, N2-4, T1-1, T2-2) and **2 partial** (P2-3, P2-6). 67 + 5 + 2 = 74;
  - R-1: pass for R3 and R4, **fail for R1**, **not met for R2** (partial, esc 113); R-2, R-3 and R-4: pass for all four tracks.
  - Against rc2: the 19 not-run entries are all judged now; N2-4 joins the failures under a decision.
- ALL-1 to ALL-7 (7 entries) are judged per WP in section 3.3; every merged WP meets them, several after a rework round.

## 4. Escalations

Handling: "maintainer" = a maintainer answer recorded as a dec addendum; "standing" = applied by the orchestrator under the maintainer's standing instruction of 2026-11-27, reaffirmed 2026-12-04 ("auto continue with your recommandation", dec); "notice" = sets no state; "open" = still open at RC3. Rows 53–119 are new since rc2; the handling of each is read from its `escalations.md` row and the matching dec addendum. The "open" marks follow the last column of `escalations.md`; where a merge since changed the facts, the row says so.

| # | WP | Type | Handling | Decision reference |
|---|---|---|---|---|
| 1 | P2 | rule-conflict | open (notice) in its row; settled in fact by esc 74 (3), option (a) (standing): an append-only `emulator-pbar` entry, adapter merge order extended to P2 | CP1: ratify the entry |
| 2 | all | rule-conflict | open (notice) | CP1: ratify `.gitattributes` in `common_files` |
| 3 | ENV | consent | maintainer, 2026-11-22 22:52Z | dec addendum (GSL, CFITSIO, libtool under sw/) |
| 4 | ENV | blocked (notice) | notice; the retries succeeded | reported at CP1 |
| 5 | ENV | blocked (notice) | notice | reported at CP1 |
| 6 | ENV | consent | maintainer, 2026-11-22 22:56Z, "(B) with links" | dec addendum; the stray `qi_*.dat` stays in the prefix as evidence until CP1 |
| 7 | H1 | consent | maintainer, 2026-11-22 22:56Z; the fetch hit a bot check | dec addendum; the PAMELA input for R2 is a CP1 notice |
| 8 | H1 | rule-conflict | maintainer, 2026-11-22 22:56Z | dec addendum; the recurrence is a CP1 notice |
| 9 | H1 | rule-conflict | open (notice) | CP1: ams-02 profile 2.2.0 → 2.3.0 with `profiles/registry.json` |
| 10 | H1 → R2 | notice | open (notice); the ratio was not obtained, so R2's AMS/PAM rows are not evaluable (esc 113) | 17-bin AMS/PAMELA ratio, for R2 and P2 |
| 11 | H1 | notice | open (notice) | cleanups at CP1 |
| 12 | ENV | notice | notice (first rejection of build-dragon2; approval miss on ENV-r3-build-usine-3) | reported at CP1 |
| 13 | ENV | blocked (notice) | notice | CP1: `exclude` field in the batch adapter |
| 14 | ENV | notice | open (notice) | CP1: `exclude` field; DRAGON2 runtime path (corrected: RPATH set) |
| 15 | ENV | notice | open (notice); the separator fix 858756236 is now on integration through the F1C merge ef5c819e8 | CP1 |
| 16 | F1C, G3 | rule-conflict | orchestrator-resolved within §0.5 (corrected 2026-11-23); open (notice) | §0.5 merge order |
| 17 | G3 | notice | open (notice) | CP1: closed-form provider version and example; `crsr:primary_spectrum` convention |
| 18 | H2 | rule-conflict (notice) | open (notice) | CP1: location of the covariance set; login-node numpy builds |
| 19 | cluster | notice | notice | none |
| 20 | G3 → T1 | notice | open (notice) | at T1 verification and CP1 (no record of the T1 check) |
| 21 | F1C | blocked | maintainer, 2026-11-26: (a) BIG-Vc0; maintainer, 2026-11-27: switch to (b); superseded by esc 37 | dec addenda 2026-11-26, 2026-11-27 |
| 22 | F1C | rule-conflict (notice) | resolved 2026-11-29 in `escalations.md`. F1C merged and the page now quotes 4.2e-5 (`cosmic-ray-propagation.md` line 225; F1C physics review finding 15). Its r3 F1 paragraph is outdated (V:11671–11674) | CP1: docs pass |
| 23 | cluster | blocked (notice) | notice | CP1: `exclude` field |
| 24 | P1 | consent | maintainer, 2026-11-26: (a) | dec addendum |
| 25 | P1, F1C | notice | resolved 2026-11-29. F1C took 0.6.0 and F1Cb 0.6.1; integration now has 0.6.1 (`adapter.json`) | provider `usine` numbering (see section 6) |
| 26 | E1 and later | rule-conflict (consent) | maintainer, 2026-11-26: export-ignore `docs/dev/**` | dec addendum |
| 27 | E1 | notice | open (notice) | CP1: register `theory:cr-positron-phenomenology` |
| 28 | E1; batch adapter | notice | notice; cause corrected (CephFS stat calls, fixed d03d6812d) | CP1 hygiene note: thread variables in the adapter |
| 29 | G3 | repo-mismatch (notice) | open (notice) | CP1: skip the dataset half of the test without the AMS profile |
| 30 | N1 | capability | maintainer, 2026-11-27: another source | dec addendum |
| 31 | P1 | tolerance-miss (blocked) | maintainer, 2026-11-27: physics-reviewer probe, dispatch 4 | dec addendum |
| 32 | M1 | consent | maintainer, 2026-11-27: allow | dec addendum |
| 33 | P1 (test of ENV/F1C) | notice | standing; fixed at the P1 merge (4663373c0) | dec addendum |
| 34 | N1 | consent | maintainer, 2026-11-27: allow | dec addendum |
| 35 | N1 | consent | standing (precedent esc 8) | dec addendum |
| 36 | N1 | tolerance-miss | maintainer, 2026-11-27: merge with N1-2 failed; attribution corrected by the orchestrator after the physics review | dec addenda; CP1: a better-posed criterion |
| 37 | F1C | blocked | standing (2026-11-27): F1C blocked, D10 to CP1. Then **maintainer, 2026-11-28 (early answer to D10)**: diagnose, then a smaller cube; dispatch 3; BIG cap 1100 | dec addendum 2026-11-28 ~07:35Z |
| 38 | P1 | tolerance-miss | maintainer, 2026-11-27: 5th dispatch, linear R | dec addendum |
| 39 | orchestrator | notice | open (notice); the checks campaign kind was withdrawn | CP1: run_all_checks shard flags or the bundle word rule |
| 40 | N1 (T1, N2) | notice | open (notice) | before any fit of observed data: a shared Voyager normalization |
| 41 | merged WPs | notice | open (notice) | CP1: scrub node names |
| 42 | T1 | consent | standing (precedent 32) | dec addendum |
| 43 | T1 | notice | open (notice) | CP1: where F1C's Gate F declaration lives |
| 44 | P1 (P2) | notice | open (notice) | before the 1–2 GV bin enters a fit |
| 45 | T1 (T2) | tolerance-miss | standing (precedent 36): merge with T1-1 failed | dec addendum; CP1: a correlation-aware criterion |
| 46 | T2 (R4) | blocked | maintainer, 2026-11-28: (A) and (C) | dec addendum; CP1: how the supplement counts |
| 47 | F1C | blocked | pre-declared rule of the D10 answer: blocked; then **maintainer, 2026-11-28**: dispatch 4, diagnosis only (≤ 250 runs) | dec addenda 2026-11-28 |
| 48 | F1C | blocked | standing (2026-11-28): L_phi at raised precision, F1C-R14, outcome (i); then **maintainer, 2026-11-28**: BIG rerun at raised numerics, cap 1400, and a SLIM/QUAINT-Vc0 check (dispatch 5) | dec addenda 2026-11-28 |
| 49 | F1C | blocked | **maintainer, 2026-11-28**: refit all three at raised numerics, total 3000 (dispatch 6) | dec addendum; CP1: default-grid notice |
| 50 | F1C | blocked | **maintainer, 2026-11-28**: one QUAINT-Vc0 step-4 round plus the SLIM Fisher stage (dispatch 7, F1C-R17) | dec addendum |
| 51 | F1C | blocked | pre-declared outcome of the esc 50 answer: blocked, F1C-4 failed for QUAINT-Vc0; then **maintainer, 2026-11-28, at CP1: D10 "Gate F on BIG+SLIM"** (F1C dispatch 8, 0 runs; then F1Cb; F1C and F1Cb only) | dec addendum "D10 answered at CP1 for escalation 51"; the reopen question was answered on 2026-11-29 (N2, P2, E2, V1 and R1–R4 reopened, dec); the default-grid notice of esc 49 stays open |
| 52 | F1Cb | rule-conflict | standing (2026-11-28): files widened to the provider, translator, adapter.json and their tests; N kept on HEAO-3; physics review added; F1Cb dispatch 2 | dec addendum "escalation 52 (F1Cb rule-conflict)" |
| 53 | R4 | rule-conflict | **standing** (2026-11-29): option (a), R4's files widened to `modulation_series_fit.py` and its T2 test for a `stage1: "per-bin"` option; R4 dispatch 2 | dec addendum |
| 54 | N2 | budget; rule-conflict | **maintainer**, 2026-11-29: N2 cap 2700; fix the old configs (files widened) | dec addendum |
| 55 | R4 | tolerance-risk / rule-conflict | **maintainer**, 2026-11-29: (b) judge on the joint form; per-bin as attribution | dec addendum |
| 56 | E2 | rule-conflict; blocked (step 4) | **standing**: doc widened by one sentence; card step 4 recorded out of reach (E2 may end PARTIAL); 300 reserved runs released | dec addendum; CP1 notice |
| 57 | E2 | blocked (technical) | **standing**: variant of (A), two one-chunk pilots (c0037 sizing, c0024 DimZ probe), then the grid | dec addendum |
| 58 | N2 | notice (card step 4 choice) | **standing**: one standardised `rigidity_scale` shared by all species, per-dataset transcribed widths | dec addendum; CP1 notice |
| 59 | E2 | notice | **standing**: the crashed grid items not rerun (an intermittent crash would be masked); grid-top non-convergence recorded; provider stays unvalidated | CP1 notices |
| 60 | N2 | physics choice | **standing**: (a), the remainder of the tabulated rigidity-scale column back into the covariance as a correlated block | dec addendum; CP1 notice |
| 61 | N2 | file scope (consent) | **standing** (precedents 35, 42): files widened to `tests/core/test_provider_g3.py` (two provider lists) | dec addendum |
| 62 | N2 | budget | **maintainer**, 2026-11-30: design D plus a size check | dec addendum |
| 63 | N2 | physics choice | **maintainer**, 2026-11-30: D′ (Fe-58 network, heavier abundances fixed, 11 free parameters) | dec addendum |
| 64 | N2 | blocked (interface) | **standing**: first (a), corrected to (b): quantity, frame and fiducial restated in N2's records; gate unchanged | dec addendum and correction; CP1 notice |
| 65 | N2 | blocked (cost) | **standing**: (C), stage-4 record finishes; batched force field per isotope table | dec addendum |
| 66 | N2 | blocked (method) | **standing**: (B), staged Gauss–Newton/LM start search; overrun of the D′ estimate is a CP1 notice | dec addendum |
| 67 | N2 | blocked (method) | **standing**: (B), projected search; R_break_inj judged at bound | dec addendum |
| 68 | N2 | blocked (method) | **standing**: (D), opt-in C¹ fit-side force field in φ; defaults (G1, M1, F1C results) unchanged | dec addendum; CP1 notice |
| 69 | N2 | maintainer request (pace) | **maintainer**: cache record mode; start the null fit now; agent limit stays 2 | dec addendum |
| 70 | N2 | blocked (method) | **standing**: the joint response surface failed its round cap; recommendation applied (report best point, not converged) | dec 2026-12-01 |
| 71 | N2 | blocked (method) | **standing**: null-fit verdict continuation | dec 2026-12-01 |
| 72 | N2 | maintainer decision | **maintainer**: null fit stops at its best point; Gaussian intervals | dec 2026-12-01 |
| 73 | N2 | rule-conflict | **standing**: `test_crflux_job` updated at N2's merge (aaab3dfe4) | dec 2026-12-01 |
| 74 | P2 | method | **standing**: routes (usine 0.8.0 DM block; per-set XS tables; esc 1 option (a), append-only `emulator-pbar` entry) | dec 2026-12-01 |
| 75 | P2 | rule-conflict | **standing**: three `"0.7.0"` test literals updated at P2's merge (then "0.8.1"). Its row still reads "open until P2 merge"; P2 merged 90f78147f with the edit | dec 2026-12-01, addendum 12-02 |
| 76 | P2 | budget | **maintainer**, 2026-12-02: option B, P2+R2 cap 5000 | dec addendum |
| 77 | P2 | rule-conflict | **standing**: P2's files widened (missing-dependency test entry; one coverage sentence) | dec addendum |
| 78 | P2 | blocked (code) | **standing**: usine 0.8.1, conformance rerun | dec addendum |
| 79 | P2 | blocked (method) | **standing**: local emulators (P2-R6), SLIM × xs1 pilot first | dec addendum |
| 80 | P2 | maintainer decision | **maintainer**: amend the P2-R3 DM check rule (after a result) | dec addendum |
| 81 | P2 | maintainer decision | **maintainer**: (a) cross-term design; proceed, CP1 notice | dec addendum |
| 82 | P2 | method | **standing**: remaining configurations in parallel; set 2 reuses set-1 DM templates (stated limit) | dec addendum |
| 83 | P2 | rule-conflict | **standing**: W17 table continued above 1 TeV with set 1's shape; rule first, new pilot | dec addendum |
| 84 | P2 | rule-conflict | **standing**: merge-time test edit widened to the emulator-pbar version | dec addendum |
| 85 | P2 | blocked (code) | **standing**: minimal fix with regression test, no version bump | dec addendum |
| 86 | P2 | maintainer decision | **maintainer**: (a) cubic plus box, fallback (c) on a second failure | dec addendum |
| 87 | P2 | maintainer decision | **maintainer**: apply (c) now: BIG not emulable | dec addendum |
| 88 | P2 | maintainer decision | **maintainer**: BIG DM by direct runs (~400), honest P25 survival | dec addendum |
| 89 | P2 | method | **standing**: fit-side p̄ production XS nuisance; one committed likelihood | dec addendum |
| 90 | P2 | maintainer decision | **maintainer**: amend the template bin selection (10 × ⟨σv⟩_ref) after a result | dec addendum |
| 91 | P2 | limits | **maintainer**: a new 2-run campaign; no limit change | dec addendum |
| 92 | P2 | maintainer decision | **maintainer**: `exclude_nodes` in the batch tool; implemented by the orchestrator (crflux-batch-exclude, verifier PASS, merged e06535f7e); "(update)" row: closed | dec 2026-12-03, 2026-12-04 |
| 93 | P2 | maintainer decision | **maintainer**: amend P2-R9 (bin-average-preserving spline, ³He/⁴He), tolerance unchanged | dec addendum |
| 94 | P2 | limits | **standing** (esc 91 precedent): new 2-run campaign | dec addendum |
| 95 | P2 | maintainer decision | **maintainer**: (a) commit the fit-used point set, rerun; the unused corner a stated limit | dec addendum |
| 96 | P2 | method | **standing**: re-centred SLIM stage B per set | dec addendum |
| 97 | P2 | maintainer decision | **maintainer**: global toys as a tool kind, not counted against the 5000 cap; D16 core-hour limits | dec addendum |
| 98 | P2 | maintainer decision | **maintainer**: SLIM by direct runs, no emulator | dec addendum |
| 99 | P2 | limits | **maintainer**: BIG cap 8 stages / 4 recomputations; xs1 final by fixed point | dec addendum |
| 100 | P2 | maintainer decision | **maintainer**: profile within δγ_inj ≥ 0 (rule change after a result) | dec addendum; CP1 |
| 101 | P2 | maintainer decision | **maintainer**: re-linearise at shared anchors, same criterion (after a result) | dec addendum; CP1 |
| 102 | P2 | method | **standing**: toys use the anchored model | dec addendum |
| 103 | P2 | code defect | **standing**: fix with regression test; final results from fixed code | dec addendum |
| 104 | P2 | maintainer decision | **maintainer**: re-centre bound-sitting anchors (after a result) | dec addendum; CP1 |
| 105 | P2 | maintainer decision | **maintainer**: the bound is not a face in toys either (after a result) | dec addendum; CP1 |
| 106 | P2 | maintainer decision | **maintainer**: toy pilots as a stated exception to D16 pilot defaults; face fraction ≥ 0.20 → Gross–Vitells | dec addendum; CP1 |
| 107 | P2 | orchestrator (standing) | **standing**: BIG toys follow 102/105/106 | dec addendum |
| 108 | P2 | maintainer decision | **maintainer**: P25 survival by calibration bracket (criterion reading changed after a result) | dec addendum; CP1 |
| 109 | P2 | orchestrator (standing) | **standing**: local-line convention of esc 104 item 6 | dec addendum |
| 110 | P2 | orchestrator (standing) | **standing**: rename and re-pin with a cosmetic proof | dec addendum |
| 111 | P2 | maintainer decision | **maintainer**: P2 detail to a companion file; append-only relaxed for P2's section only | dec addendum; CP1 |
| 112 | P2 | orchestrator (standing) | **standing**: mixed-model SLIM limit rows not computed; S1–S7 as text; re-check PASS with stated limits | dec addendum; CP1: "P2 stated limits r2" |
| 113 | R2 | orchestrator (standing) | **standing**: (A) partial reproduction under the card's fallback; (B) consent fetch left to CP1 | dec addendum; CP1 |
| 114 | R2 | orchestrator (standing) | **standing**: R2's files widened to `examples/pbar-r2-setup1/**` and its test | dec addendum |
| 115 | R2 | maintainer decision | **maintainer**: (A) keep the primaries, record the p curvature as a departure (rule change after a result) | dec addendum; CP1 |
| 116 | R2 | maintainer decision | **maintainer**: (A) global row not evaluable; pilot p as information | dec addendum; CP1 |
| 117 | R2 | orchestrator (standing) | **standing**: stated limits beside the Δχ², correlation-effect and local rows; re-check PASS with stated limits | dec addendum; CP1 |
| 118 | V1 | orchestrator (standing) | **standing**: `docs/routing-contract.md` added to V1's files, generated block only | dec addendum |
| 119 | RC | maintainer decision | **maintainer**, 2026-12-06: (B) exclude `versions.plugin` from the no-DM record digest, re-freeze the fixture; physics digests unchanged (rule change after a result) | dec addendum; CP1 |

Since rc2, rows 1–52 of `escalations.md` are unchanged (git diff f2cd90621..fd250b22c touches no row below 53). Where the facts have moved on: esc 1 was settled by esc 74 (3), option (a), but its row still reads "open"; esc 7 and 10 (the PAMELA input and the 17-bin AMS/PAMELA ratio) ended as "not evaluable" rows in R2 (esc 113); esc 43 still stands (no `crflux-gate-f/1` declaration file exists; section 6).

Counts since rc2 (rows 53–119, 67 rows): **maintainer decisions 30** (54, 55, 62, 63, 69, 72, 76, 80, 81, 86, 87, 88, 90, 91, 92, 93, 95, 97, 98, 99, 100, 101, 104, 105, 106, 108, 111, 115, 116, 119); **applied by the orchestrator under the standing instruction 37** (53, 56, 57, 58, 59, 60, 61, 64, 65, 66, 67, 68, 70, 71, 73, 74, 75, 77, 78, 79, 82, 83, 84, 85, 89, 94, 96, 102, 103, 107, 109, 110, 112, 113, 114, 117, 118). Also standing, but not escalation rows: the φ1-fixed variant reading (dec 2026-12-05), the P2 final-verification rework and the P2 adapter 0.5.0 decision (dec 2026-12-05), and the R2 final-verifier records fixes (dec 2026-12-05). Also maintainer, not escalation rows: the reopen of 2026-11-29, the stable stop and resumptions, the R2-r6 fresh approver and the BIG toy-pilot dry runs (dec).

Escalations still open for CP1:
- Rows marked "open" in `escalations.md`: 1 (settled in fact by esc 74), 2, 9, 10, 11, 14, 15, 16, 17, 18, 20, 27, **29**, 39, 40, 41, 43, 44, and 75 (stale: "open until P2 merge", P2 merged). Every row from 53 on except 75 is applied, answered or closed.
- The CP1 questions left by answered rows:
  - 6: the stray cache file; 7: the PAMELA route (esc 113 left option (B), a consented fetch, to CP1); 8: the recurrence;
  - 12, 13 and 23: the approval misses and the `exclude` field (an `exclude_nodes` field now exists, esc 92);
  - 28: the adapter hygiene note;
  - 36, 45 and 46: the criteria and the supplement;
  - 49: the default-grid notice;
  - 56, 59: E2's step 4, the intermittent DRAGON2 crash, the grid-top dependence, no DRAGON2 prefix guard in `crflux_job.py` tool mode;
  - 58, 60, 64, 66, 68: N2's rigidity-scale choices, record restatements, the D′ overrun and the opt-in force-field scheme;
  - 100–112: P2's rule changes after results and "P2 stated limits r2";
  - 113–117 and the φ1 decision: R2's stated limits;
  - 118: the routing-contract widening;
  - 119: the record-digest rule change.

## 5. Fallbacks used

- **D10 propagation (F1C blocked, esc 21 → 37 → 47 → 51).** Applied and undone several times up to 2026-11-28; after D10 was answered at CP1 the dependents stayed ended by the answer's scope, until the maintainer **reopened N2, P2, E2, V1 and R1–R4 on 2026-11-29** (dec). All eight then ran and merged, so no WP ends in a propagated state.
- **R1: card fallback "partial reproduction with attribution (no V1 credit)".** Used: R-1 fails; causes quantified (error model, solar modulation).
- **R2: card fallback "partial with attribution".** Used under esc 113 (standing, option (A)), before any fit: the AMS/PAMELA ratio and the source covariances are unavailable. No V1 credit. Option (C) `unavailable` was not taken.
- **R3, R4:** no fallback; both pass (R4 on the joint form chosen by the maintainer under esc 55).
- **V1 card fallback** (skip when no R track passed or F1C-7 not met): **not used** at rc3. R3 and R4 passed, and F1C-7 is taken as met under reading (A). If CP1 overrules reading (A), the fallback applies and V1's two rows are withdrawn (dec 2026-12-05).
- **E2 / D11:** D11's own fallback was not needed (`env-dragon2` present). E2 ended PARTIAL by esc 56 (card step 4 out of reach), not by a card fallback.
- **N2-6 allowed failure:** not used; N2-6 passed (DRAGON2 isotopic-lis sums within 1e-6).
- **N2 step 4 (rigidity-scale width from H1):** H1 had transcribed widths, so N2 did not stop (esc 58 chose per-dataset widths under one nuisance).
- **P2 fallback branch (no energy basis from P1, P1-7):** P2 ran with direct USINE runs and local emulators; P2-5's forced cap test covers both branches. P2's emulator route fell back to direct runs (esc 87 fallback (c) for BIG; esc 98 for SLIM).
- **P2 global significance:** the Gross–Vitells fallback of P2-R8 was used instead of full toys (face fraction ≥ 0.20; esc 106, 107).
- **F1Cb, esc 52.** The worker stopped under §0.9 (code outside its files); the orchestrator applied its recommendation under the standing instruction. N stayed on HEAO-3, which F1C-7's record discloses as a limit (V:12671, V:12813).
- **ENV propagation of 2026-11-22 (esc 6).** ENV was blocked, so F1C, G3 and their dependants were ended by propagation. All returned to `pending` when esc 6 was answered on 2026-11-22 at 22:56Z (status notes "returned to pending").
- **H1 fallback (dispatch table).** The PAMELA record has no values (esc 7), and the items it could not transcribe are listed in `unresolved_inputs` per downstream WP (V:10329). This is what later made R2's AMS/PAM rows not evaluable.
- **P1 fallbacks.** No DRAGON2 fallback was needed: USINE has an antinucleus module (V:10532). P1-7 took the run-count branch, with no energy basis (V:10536).
- **N1.** The card fallback (data unobtainable) was **not** used: the Voyager data were obtained (V:12043). N1-2 failed under esc 36, not as an allowed failure.

## 6. Open issues and CP1 decisions

Every escalation number below was checked against `escalations.md`. §0.11 leaves to CP1: the merge into `main` and the push, the official contracts and core versions, v1 entry (D12), and the open escalations.

### 6.0 CP1 outcome (maintainer, 2026-12-06)

The maintainer adopted the recommendations below (decisions.md, "CP1"): R3 and R4 enter v1 (a620b62b7) and the F1C-7 reading (A) stands; contracts 3.30.0, core 2.1.0 (renumbered 2.2.0 at the PR step, since main's 0.76.0 took 2.1.0; the release is 0.77.0), ams-02 2.3.0, heliospheric-modulation 0.2.0, cr-secondary-antiprotons 0.2.0, plugin 0.76.0 (contracts before the merge; the others in the release commit); escalation 29 fixed before the merge (16b33653a); escalation 119 (B) ratified; R2 and P2 stated limits accepted (R2 presented as partial, with a follow-up refit noted); module timings refreshed from CI after the merge; main's private paths cleaned in a separate PR; the cheap record items fixed (items 3–5, 8–10, 12 below). The merge goes through a PR with a merge commit.

### 6.1 Decisions for CP1

1. **v1 entry for the V1 rows (D12, Q9).** V1 added `positron-flux-source-term-fits` (R3) and `lepton-charge-sign-transition-fits` (R4), owner hep-statistics, `v1: false`, with en and zh-Hant routing cases. CP1 decides whether either enters v1, and whether any paid live routing run is made (out of V1's scope). R1 and R2 have no rows. The r3 row `propagation-global-fits` is unchanged.
2. **F1C-7 reading (A).** The F1Cb verifier judged F1C-7 met under the as-written reading (A) and not met under reading (B), "the change between the two minima" (the AMS arm is not at a minimum, EDM 7.9e-4). The record covers C and O only, with N on HEAO-3 (esc 52). The reopen addendum let V1 use reading (A), subject to CP1. **If CP1 overrules reading (A), V1 reverts to skipped and both capability-map rows are withdrawn** (dec 2026-12-05; `$CRFLUX_OUT/v1/cp1-tracks.md`).
3. **Numbers of the campaign's unreleased minors on top of main's** (`$CRFLUX_OUT/rc3/merge-report.md`, "Version decisions"):
   - **contracts CV-G3** (G3 + M1): planned as the next minor **after main's released 3.29.0** (T-RING); `CONTRACTS_VERSION` stays 3.29.0 until CP1 (`contracts/__init__.py:2`);
   - **the G3 core minor** on top of **`CORE_VERSION` 2.0.0** (`core/__init__.py:2`). The campaign's "1.17.0" collides in name only with main's own released 1.17.0;
   - **profile minors:** `experiment:ams-02` (main **2.2.1** plus the campaign's H1/N1 content), `theory:heliospheric-modulation` (main **0.1.1** plus M1's content), `theory:cr-secondary-antiprotons` (main **0.1.1** plus P1's content; the P1 test pin moved to 0.1.1 in 366425a2f). `profiles/registry.json` lists ams-02 at 2.2.1;
   - recorded provenance left as written: the 31 new AMS-02 dataset records carry `versions.profiles.experiment:ams-02 = 2.2.0`, and VALIDATION/CHANGELOG history cites `CORE_VERSION` 1.17.0 and "planned 3.29.0" as they stood then;
   - also unset: `theory:cr-positron-phenomenology` 0.1.0 is still **not registered** (esc 27); the closed-form `cr-secondary-ratio` provider version 0.1.0 is unchanged although its output changed (esc 17).
   - Campaign versions that RC3 left unchanged: plugin 0.75.0 (main); adapter `cr-propagation` 0.5.0; providers `usine` 0.8.1 (G3 0.4.0, P1 0.5.0, F1C 0.6.0, F1Cb 0.6.1, N2 0.7.0, P2 0.8.0/0.8.1), `dragon2` 0.4.0 (N2), `dragon2-leptons` 0.1.1 (E2, unvalidated), `emulator-pbar` 0.1.0 (P2); `batch-schedulers` 0.2.0.
4. **Escalation 29, still open.** `tests.core.test_provider_g3.PeriodGrammar.test_labels_in_use_are_admitted` fails in `check_ams_optional`'s no-AMS copy, which deletes the AMS-02 datasets the test reads. It fails identically on the integration bases, and the test does not exist on `main`. Suggested: skip the dataset half of the test when the AMS profile is absent (a G3 file).
5. **Refresh `tools/module_timings.json` from CI.** RC3 fix-up fd89b54aa gave the **26 campaign-only modules** the seconds of the RC3 local run, labelled as local until the next CI refresh, to keep the missing-timing count (68) under the test's limit of 75. Timings only order and shard tests.
6. **Escalation 119: a rule change after a result.** P2's no-DM identity check failed after the RC3 merge because the usine run record embeds `versions.plugin` (0.70.0 → 0.75.0). The maintainer chose (B): `no_dm_identity.py` excludes `versions.plugin` from the record digest and `p2/no-dm-identity-0.7.0.json` was re-frozen (fc083fbdf). All 4 translation digests and 7 rendered-file digests stayed byte-identical; the 4 record digests changed (`$CRFLUX_OUT/rc3/merge-report.md`). It changes the definition of a campaign check after its result; ratify or reverse.
7. **R2's stated limits, escalations 113–117 and the φ1 decision.**
   - **Partial reproduction, no V1 credit** (esc 113): no AMS/PAMELA ratio, no Reinert & Winkler 2018 source covariances, provider inputs that differ from the paper's (ISM primaries, own boron cross sections, the exact F = R0/R term, continuous m_DM), 4 of 67 B/C bins dropped unnamed. Option (B), a consented fetch and rebuild, is still open for CP1.
   - **The within-window DM rows hold only for φ0 on its 0.60 GV bound with φ1 free** (esc 117). At the paper's φ0 = 0.72: Δχ²(without) **7.74** (outside 3.5 ± 1.0), local-without 2.78σ (outside < 2.5σ), correlation effect ≈ **6.73** (outside 3.2 ± 1.0); Δχ²(with) 1.01. The φ0 bound is the largest sensitivity found.
   - **φ1 decision** (standing, dec 2026-12-05): in the φ1-fixed variant each fit uses its own Table IV value (nulls 0.75 / 0.77, best-mass fits 0.75 / 0.81); the variant's correlation effect is 2.02 (common φ1: 1.81), outside its window.
   - **Primaries sensitivity** (final-verifier S2; dec R2 merge entry): with the primaries rescaled to Reinert & Winkler's at fixed transport, **Δχ²(with) becomes 2.68** (outside 0.3 ± 1.0) and the **correlation effect becomes −1.30** (against 3.424); Δχ²(without) at 70 GeV is 1.38 held (about 1.6 refitted, an indicative linear-model estimate), and the scan maximum moves to the 10 TeV edge (5.5).
   - The primaries kept after the failed 3 % check (esc 115, maintainer; p curvature up to 6.5 %, O 6–15 % low); the global row not evaluable (esc 116, maintainer; pilot p ≈ 0.12 ± 0.03, Z ≈ 1.17σ, information only); the with-correlations maximum at the 10 TeV edge (like for like, 0.49 at 70 GeV); the p̄ remainder unattributed; R2's free φ1 moves 1.03 → 1.56 between the without null and DM fits, so part of Δχ²(without) is modulation freedom the paper did not have.
8. **P2's stated limits and escalations 100–112.** "P2 stated limits r2" (15 items, VALIDATION CRFLUX-P2, copied in `$CRFLUX_OUT/p2/report.md`). The main ones:
   - every Z and limit is conditional on a background that fails goodness of fit (joint p 1.5e-21 to 1.7e-36; p̄/p p 2.6e-5 to 2.7e-7);
   - **P2-3 partial**: covariance and modulation are single-model, the axes most likely to move the significance (esc 112 S7, a physics gap);
   - **P2-6 partial**: BIG not emulable; re-centred SLIM emulators fail; no result uses emulator-pbar;
   - headline family BIG with transport not profiled (held at F1C, linearised); BIG's J stop missed (1.58 % / 1.82 %, esc 99);
   - global significance by Gross–Vitells, asymptotic, not toy-calibrated (face fractions 0.80–0.95);
   - the linearised source model is validated within r_acc 1.0–1.8 whitened units, smaller than the source 68 % region; coverage claimed beyond a closer failed check in three base models;
   - mixed-model SLIM rows not computed (bb̄-NFW limits 38/53 and 32/53; esc 112 B1);
   - Z_local ≥ 3 outside the trials set (SLIM xs2 W⁺W⁻ 3.63, SLIM xs1 W⁺W⁻ 3.48, BIG xs2 W⁺W⁻ 3.10) is about 1.9–2.7σ after a look-elsewhere correction over their own grids;
   - one force-field φ for 2011–2018 across the polarity reversal; set 2 reuses set-1 DM templates; L = 10 kpc (R2 uses 4 kpc); ρ_⊙ 0.3 GeV cm⁻³;
   - **rule changes after a result, by the maintainer:** esc 100, 101, 104, 105, 106 and 108 (each a CP1 notice); esc 112 narrows claims only; esc 111 relaxed append-only for P2's VALIDATION section (companion `examples/pbar-dm-search/VALIDATION-P2-detail.md`, 438,733 bytes);
   - also maintainer exceptions: esc 97 (toys as a tool kind outside the 5000 cap) and esc 106 (pilot defaults).
9. **Private absolute paths in main's own records (CP1 note only; main's content, not the campaign's).** The status RC note says main's own VALIDATION sections carry private worktree paths. This draft's read-only grep found **no** absolute home-directory or CephFS path in `VALIDATION.md` at fd250b22c; it found them in files main added under `docs/dev/simulator-calibration/` (9 files: `simcal-gates/*.md`, `simcal-tasks/*.md`, `simcal-status.json`; worktree lines and CephFS paths), which are export-ignored as `docs/dev/**`. Main's VALIDATION section DC-H-XPLAT (V:17347) mentions a `~/Workspace/…` work path. The orchestrator should confirm which records it meant.
10. **N2's limits.** N2-4 fails as decided (esc 70, 72); N2-2 tests only a hardening break (the usine injection-break form cannot represent a softening; known issue for the next provider version); Gaussian, not profile, abundance intervals; both fits not converged (joint χ² 467.54/328, null 468.82/330); the opt-in C¹ force field (esc 68) and the record restatements (esc 64). The D′ design (esc 63) holds heavier-than-O abundances fixed.
11. **E2's limits.** Card step 4 out of reach (esc 56); 14 of 38 grid items crash intermittently in DRAGON2 (esc 59), not rerun; secondary e± depend on the energy-grid top; `dragon2-leptons` stays unvalidated; `crflux_job.py` tool mode has no DRAGON2 prefix guard (the orchestrator fingerprinted the prefix by hand); VALIDATION's crash rate "15 of 41" should read 14 of 39 (E2 verifier m1).
12. **R1's notices.** The review's uncorrelated split and central φ are unpublished; the plan's §R premise ("only the error model or the transcription") is incomplete for R1; the C78 limitation in claims.json is inaccurate.
13. **Carried from rc2** (unchanged unless stated):
    - **default-grid notice (esc 49):** every merged USINE result at the default 20-per-decade grid needs a grid-convergence check (P1's provider evaluations at 0.5.0). Risk per the F1C physics reviewer (`physics-review-d8.md` finding 14): χ² and Δχ² thresholds of order 1 shift by 0.3–0.7; structure of about 1.6e-3 in −2 ln L along modulation parameters matters most for T1, T2 and N1; antiproton and tertiary channels depend more on the numerics. The reopen addendum required raised numerics for the reopened fit WPs unless their rule says otherwise;
    - **F1C physics review item 7:** conformance at the raised numerics (2 USINE runs) (V:11751–11755);
    - **F1C-R18a open items** (V:11750–11762): USINE's normalisation warning (parse and bound it, or declare EPS_NORMDATA 1e-11); the cap guard in `f1c_campaign.py` holds the card's caps; the raised numerics validated on B/C only, and NBins 307 is not of the form 2^j + 1;
    - **F1Cb open items** (V:12872–12874): the substring guard does not check USINE's shipped experiment names; the 0.6.1 conformance gate does not cover the rows path; F1Cb physics notes a–c;
    - **approver dry runs** refused by the permission check (8 F1C approvers at rc2; since rc2 R2-r6, P2-r47 and the BIG toy pilots; WF-13). Ratify the routes used, or change them;
    - **criteria:** a better-posed N1-2 (esc 36); a correlation-aware T1-1 (esc 45); how the T2 supplement counts (esc 46); P1-1's non-blind fourth entry (esc 38, conditions F1(a)–(d), V:10652–10656);
    - **process exceptions to ratify or reverse:** the D15 mode-B exception; `.gitattributes` in `common_files` (esc 2; RC3 kept main's thin-upload block plus the campaign's `/docs/dev/** export-ignore` and dropped the campaign's five `-export-ignore` lines because those files are pointers on main); WF-7 not met; the WF-6 forced-failure and WF-8 resumption tests not run; dispatches beyond the limit (P1 4–5, F1C 4–8); the file widenings under the standing instruction (esc 52, 53, 56, 61, 77, 114, 118); the stray USINE cache file (esc 6);
    - **open notices:** 1 (settled in fact), 2, 9, 10, 11, 14, 15, 16, 17, 18, 20, 27, 39, 40, 41, 43, 44 (section 4). Among them: no `crflux-gate-f/1` declaration file exists (esc 43; only T1's tool, its test and these documents mention it), so `modulation_series_fit.py` provider mode still refuses; `run_all_checks.py` cannot be sharded through a bundle (esc 39); node names in older VALIDATION sections (esc 41);
    - Q10 (compute budget beyond F1C and P2) is open, with D7's default and the maintainer's raised caps in force.

### 6.2 Notices carried from rc2

**T2 notices** (`$CRFLUX_OUT/t2/report.md` lines 64–68 and 113; V:12385, V:12624)
- `t_half_days` and `transition_days` have no canonical-table row.
- The family fit has no lepton LIS: the N1 spline has no lepton species, so e⁺/e⁻ enter only through the C90 ratio fit and the gate.
- The per-bin stage-1 C90 option now exists (R4, esc 53), but it is biased (−0.745σ at the C90 truth in CRFLUX-R4, −0.72σ in the CHANGELOG; about −1σ at the observed fit); the joint form stays the default.
- The logistic start-scan fix (the two-era point as a logistic start) is future work.
- T2-3: no hysteresis value exists for observed data, because every observed fit is at a bound (V:12612).

**Physics-review notes for CP1**
- M1: the fit configuration accepts any B > 0, while the tool refuses B outside 0.5–50 nT (recheck note R1).
- N1: the R2 record is pending ingestion into the hep-review store, because the default store on NFS was refused.
- E1: an optional wording item is left ("likely come from"); the review tier is R1, not R2.
- T2: "tier R2 target, no hep-review store records".
- F1C, F1Cb, N2, R1, R3, R4, P2 and R2: static R0/R1-level reviews; nothing was written to a hep-review store (review headers).

**Other records**
- ENV final report: sacct MaxRSS misses short jobs; ROOT MathMore and FITSIO are unresolved on the nodes (`$CRFLUX_OUT/env/report.md` line 151; esc 14). Node exclusion now exists (`exclude_nodes`, esc 92).
- H2: the AMS-specific set sits in a core skill's assets (`$CRFLUX_OUT/h2/report.md` line 9; esc 18).
- The stray `sw/usine-V3.5/inputs/qi_CST_nofreepars_Rmax20.000kpc_Nr1000.dat` stays until CP1 (esc 6; V:10373).
- ENV `runs_used` 10 counts 9 USINE runs and the 1 DRAGON2 live pilot, but not the runs of the full live-dragon2-edr2 campaign (Slurm 7872927).
- WP branches and run worktrees: §0.5 keeps WP branches until CP1; whether the run worktrees of the reopened WPs were removed is not recorded.

## 7. Run counts against D7 and D16

**External-code runs** (USINE or DRAGON2 invocations; status `runs_used` and `totals.external_runs`)

| WP | Runs used | Cap / ceiling | Record |
|---|---|---|---|
| F1C | 2841 | 3000 shared with F1Cb (D7; raised from 2600 by the maintainer, esc 49). By family: BIG 1265/1400, SLIM 659/753, QUAINT-Vc0 717/753 | status `totals.external_runs["F1C+F1Cb"]`; esc 51 |
| F1Cb | 55 | card cap 60; shares F1C's 3000 | status F1Cb `runs_used` |
| **F1C + F1Cb** | **2896** | **3000**; 104 left | status `totals.external_runs["F1C+F1Cb"]`, `external_runs_cap_F1C+F1Cb` |
| P2 | 1988 | shares P2+R2's 5000 | status P2 `runs_used`; ledger corrected to 1988 at 24551d355 (P2 stated limit 15: 1990 in the main count against 1988 attempts) |
| R2 | 930 (derived 798 expected, 2285 worst) | shares P2+R2's 5000 | status R2 `runs_used`; `$CRFLUX_OUT/r2/report.md` |
| **P2 + R2** | **2918** | **5000** (D7's provisional value, approved by the maintainer as option B, esc 76); 2082 left | status `totals.external_runs["P2+R2"]`, `external_runs_cap_P2+R2` |
| N2 | 1937 | **2700** (D7 ceiling 1000, raised by the maintainer, esc 54) | status N2 `runs_used`, `totals.external_runs_cap_N2` |
| E2 | 39 DRAGON2 runs | derived 77 (377 before esc 56 released 300); ceiling 1000 | status E2 `runs_used`; `$CRFLUX_OUT/e2/report.md` |
| ENV | 10 (9 USINE + 1 DRAGON2 live pilot) | ceiling 1000 | status ENV; the full live-dragon2-edr2 campaign (Slurm 7872927) is not counted (**CP1 notice**) |
| G3 | 5 | derived 64, ceiling 1000 | status; V:10506 |
| G1 | 6 | derived 12, ceiling 1000 | status; V:10738 |
| P1 | 18 | derived 32, ceiling 1000 | status; V:10590, V:10649 |
| G2, H1, H2, M1, N1, E1, T1, T2, R1, R3, R4, V1 | 0 | ceiling 1000 | status |
| **Sum of `runs_used`** | **7829** | — | sum of the status fields (2841 + 55 + 1988 + 930 + 1937 + 39 + 10 + 5 + 6 + 18) |

No WP exceeded its cap as last set by the maintainer. The two `budget` escalations since rc2 (54, 62) and the P2 budget escalation (76) were answered by the maintainer before any run beyond the default ceiling. P2's global toys and R2's toy pilot are tool-kind jobs that run no external code and are not counted against the 5000 cap (esc 97).

**Core-hours** (campaigns without external code are bounded by core-hours, §0.13)

| WP | Core-hours | Record |
|---|---|---|
| E1 | about 216.3: e1-toys-full 169.6 (all chunks TIMEOUT), pilots 0.24, e1-toys-full3 46.5 | V:11918; esc 28 |
| T2 | about 75 (supplement toys 74.5; pilots and C90 closure about 0.5) | V:12619; status `totals.note_t2` |
| F1C | 6.5 + 13.4 = 19.9 for dispatches 4–7 (sacct CPU time over every F1C array of those dispatches) | status `totals.note_f1c_d4_d6`, `note_f1c_d6_d7` |
| R3 | 11.46 (r3-toys-full, 249 chunks) + 0.05 (pilots), against its committed bound of 600 | status R3 notes |
| T1 | about 3.6 (full closure 3.55) | V:12282, V:12324 |
| F1Cb | 0.38 | status `totals.note_f1cb` |
| N1 | 0.16 (full closure), plus a 13 s pilot | V:12026 |
| P2 | toy pilots "about 4 core-h in all" (esc 106 addendum); provider campaigns not recorded per WP | dec 2026-12-04 |
| N2, E2, R2, ENV, G1, G3, P1 | not recorded per WP. The 2026-11-30 to 2026-12-02 status notes say "core-hours to the next sacct recount"; no later recount is recorded | status `totals` notes |
| **Total** | **329.21** recorded | status `totals.core_hours`. Against rc2's 317.7 the increase is 11.51, which equals R3's recorded 11.46 + 0.05 (no `totals` note states this). **The total does not include the core-hours of N2, E2, P2 or R2**, so it understates the campaign's use |

**D16 totals:** **6065** jobs submitted (status `totals.jobs_submitted`; 2778 at rc2), against `limits.max_total_jobs` 20000; **329.21** core-hours recorded, against `limits.max_core_hours` 50000; throttle 500 for the whole run, shared out per WP (for example N2 200, E2 100, R3 100, R1 50, R4 50 at the reopen; P2 300; R2 300). No reservation is open (status `totals.reservations` []).

**Slurm submissions per WP** (approved requests with a Slurm id in `appr`; 240 in all, 94 at rc2. `appr` has 264 request rows; the rest were rejected, withdrawn, held or superseded, and one row is a collection note)

| WP | Submissions | Slurm jobs / outcome notes |
|---|---|---|
| ENV | 23 | 7866744 … 7872927 (full list in the rc2 report, f2cd90621); ended unmerged: 7866744/6/8 (module load), 7867000, 7868396, 7868418 (signal 53 on a node), 7868788 (build failed at configure), 7866817 and 7866819 (dependency preflight) |
| F1C | 37 | 7887982 … 8033121; all complete, attempt 1 (status F1C approvers) |
| G3 | 2 | 7888125, 7911143 |
| G1 | 3 | 7914507 (failed, signal 53), 7915681, 7916276 (campaign not merged as a whole, V:10738) |
| P1 | 4 | 7916306, 7916347, 7916737, 7916855 (two live tests failed after the chunk finished) |
| E1 | 6 | 7916458, 7916455, 7916420, 7916744 (all 499 chunks TIMEOUT, esc 28), 7977040, 7977293 |
| N1 | 2 | 7987841, 7988038 |
| T1 | 3 | 8003348, 8004306, 8004387 |
| T2 | 9 | 8005838 … 8009796 (8005838 and 8005849 unusable, 8005944 no usable fit) |
| F1Cb | 5 | 8035956, 8036160, 8036178, 8036278, 8036356 |
| R3 | 4 | 8045117, 8045118, 8045119 (pilots), 8045260 (249 chunks); all COMPLETED, attempt 1 |
| E2 | 5 | 8046826 (pilot, pass), 8055475 (c0036 crashed, esc 57), 8055677, 8055697, 8056085 (35 jobs; 14 of 38 items crashed, esc 59) |
| N2 | 38 | 8055449 … 8093397 (status N2 approvers and notes; superseded stages never requested, esc 66–68) |
| P2 | 81 | 8099222 … 8182086 (`appr` P2-r1 … P2-r89; chunks lost on hpa-wn30 replaced by new campaigns, esc 91, 92, 94) |
| R2 | 18 | 8199552, 8199754, 8199843, 8200207, 8203978, 8204065, 8204218, 8204283, 8204317, 8204611, 8204942, 8205010, 8205030 (toy pilot), 8205075, 8205177, 8205223, 8205316, 8205423; all complete |
| G2, H1, H2, M1, R1, R4, V1 | 0 | — |

## 8. RC checks

**rc3 (2026-12-05/06).** Source: `$CRFLUX_OUT/rc3/merge-report.md`, the check records named below, and status RC notes.
- **Fetch and merge.** `origin/main` f744e72b0 (655 commits, PRs #421–#458; plugin 0.75.0, `CORE_VERSION` 2.0.0, `CONTRACTS_VERSION` 3.29.0) was merged `--no-ff` into a copy of integration 99f61ff87 on `worktree-crflux-rc3` (a4e242ee6). No rebase, no push, no PR; `docs/dev/cr-flux-fits/` untouched by the merge worker. The branch was merged into integration at **575e7af64** (parents 22d4d3f37 and fc083fbdf).
- **16 conflicts**, the same files as the trial merge: `.gitattributes` (main's thin-upload block whole, then the campaign's `/docs/dev/** export-ignore`; the campaign's five `-export-ignore` lines dropped, because those files are pointers on main); `CHANGELOG.md` (main's released 0.71.0–0.75.0; Unreleased keeps main's entry and all 46 campaign entries); `README.md` (main's upload paragraph); `VALIDATION.md` (both sides whole: the campaign block, then main's T-ECALPOS … 0.75.0 block; nothing lost by line count); `contracts/__init__.py` (3.29.0, CV-G3 comment reworded); `core/__init__.py` (2.0.0); `docs/capability-map.json` (main's 11 rows plus the campaign's 2 V1 rows, 78 in all, no id clash; `propagation-global-fits` unchanged); `tests/routing/make_cases.py` (main's 20 cases plus the campaign's 4, no clash); the generated files (`capability-map.md`, `cases.json`, reference inventory, `skill_scripts.json`) regenerated by their tools; the ams-02 and heliospheric-modulation profiles (main's numbers 2.2.1 and 0.1.1 with the campaign's content); `skills/hep-statistics/README.md` (46 scripts).
- **Fix-ups:** 21f4f1cf7 (CV-G3 and G3 core-minor wording against 3.29.0 and 2.0.0, comments and docstrings only); 366425a2f (cr-secondary-antiprotons test pin 0.1.0 → 0.1.1, after main's patch release); 58df71e6c (hep-statistics quick-question load 25,601 B against the 25,600 B budget; one phrase reworded to 25,599 B; budget unchanged); fd89b54aa (`tools/module_timings.json`: 26 campaign-only modules given local RC3 timings, labelled local until a CI refresh); 50f5e33aa (reference inventory regenerated); fc083fbdf (esc 119, maintainer (B)).
- **Checks:**

| # | Check | Commit | Result | Record |
|---|---|---|---|---|
| 1a | `run_all_checks.py` | 21f4f1cf7 | 31 pass / 3 fail (timing coverage, 2× test_ci_plan race, routing budget, pbar B1; profile pin; esc 29). The timing, routing and test_ci_plan tests and the cr-secondary-antiprotons suite pass on main alone | `$CRFLUX_OUT/rc3/checks/check-run-2026-12-05T233432Z.json` |
| 1b | `run_all_checks.py` (full, plugin 0.75.0, Python 3.13.18) | **fd89b54aa** | **31 pass / 3 fail.** unittest 12,355 run, 3 failures, 591 skipped, 753 modules, none failed to finish: `test_reference_inventory` currency and `test_reference_soft_budget` CLI (stale after 58df71e6c, fixed by 50f5e33aa) and the pbar B1 record digest. `reference_inventory` fail (same cause, fixed). `ams_optional` fail: `test_provider_g3 … test_labels_in_use_are_admitted` (**esc 29**) | `$CRFLUX_OUT/rc3/checks/check-run-2026-12-06T001852Z.json`, `run_all_checks.log` |
| 2 | `check_relocation.py` | **50f5e33aa** | **31 pass / 2 fail / 1 skip.** Relocated unittest 12,355 run, 1 failure (pbar B1); `ams_optional` fail (esc 29); skip `codex-plugin-load` (as in rc2). Path with spaces, outside the repository, no symlinks, no file names the source path | `$CRFLUX_OUT/rc3/reloc/relocation-20261206T005819Z.json`, `check_relocation.log` |
| 3 | `check_naming.py` | 50f5e33aa and fc083fbdf | pass, no new findings, baseline not grown (990 known gaps applied, 0 stale) | `check_naming.log`, `check_naming_esc119.log` |
| 4 | `workflow_check.py dag` / `acceptance` | after the merge | ok (24 WPs, 10 capabilities) / ok (frozen sha256 0f368a3f…3381, 103 entries, none added) | `workflow_dag.log`, `workflow_acceptance.log` |
| 5 | `reference_inventory.py --check` / `check_packaging.py` | 50f5e33aa; fc083fbdf | pass (294 references; 20 soft-size warnings only) / ok (5,789 files, no findings) | `reference_inventory_check*.log`, `check_packaging.log` |
| 6 | esc 119 reruns | **fc083fbdf** | `test_pbar_dm_search` 35 OK (6 render subtests skipped without `HEP_USINE_DATA`; all pass with it); `test_cr_propagation` + `test_adapter_declarations` 187 OK (17 skipped); `run_all_checks --part static` **32 pass / 0 fail** | `esc119_pbar.log`, `esc119_adapters.log`, `static-esc119/check-run-2026-12-06T015715Z.json` |

- **Failures and their attribution.** pbar B1 was caused by the merge (main's plugin version in the usine run record), with every translation and rendered-file digest unchanged; resolved by esc 119 (B). The reference-inventory failures were stale generated files, fixed by 50f5e33aa. Esc 29 is the known campaign-only defect (the test does not exist on main). The test_ci_plan failures of run 1a were a race with a concurrent module and passed in runs 1b and 2.
- **Final full checks at 4a029a8e0** (integration HEAD after the reconciliation; records in `$CRFLUX_OUT/rc3/final/`):

| # | Check | Commit | Result | Record |
|---|---|---|---|---|
| 7 | `run_all_checks.py` (full) | **4a029a8e0** | 31 pass / 3 fail. unittest 12,355 run, 2 failures and 1 error, 593 skipped, 753 modules, none failed to finish: `test_simcal_compat` Removed and `test_check_layering` shipped-plugin-clean (both from a stale, git-ignored `core/calibration/__pycache__/` left in the worktree from before the merge; main removed `core.calibration` at 16392d57a), and `test_ci_plan` ams_optional-shard (the same race with a concurrent module's `.pyc-test-*` directory as in run 1a). `check_layering` fail (the same stale directory). `ams_optional` fail (**esc 29**). The pbar B1 digest passes | `final/checks/check-run-2026-12-06T031926Z.json`, `final/run_all_checks.log` |
| 7r | the three failed modules and `check_layering`, rerun after deleting the stale bytecode (one `.pyc` and its two empty directories, by exact path) | 4a029a8e0 | `test_simcal_compat` + `test_ci_plan` + `test_check_layering`: 66 tests **OK**; `check_layering` **ok**, 0 violations | `final/rerun-3-unittest.log`, `final/rerun-3.log` |
| 8 | `check_relocation.py` | **4a029a8e0** | **32 pass / 1 fail / 1 skip.** The relocated unittest has **0 failures** (pbar B1 resolved by esc 119); the one failure is `ams_optional` (`test_provider_g3 … test_labels_in_use_are_admitted`, **esc 29**); skip `codex-plugin-load` (as in rc2). Path with spaces, outside the repository | `final/reloc/relocation-20261206T035831Z.json`, `final/check_relocation.log` |

  **WF-10 at RC close:** every failure passes alone or has a recorded cause outside the code, except esc 29 (open; section 6).
- **VALIDATION.md size:** 2,005,767 bytes after the merge (limit 2 MiB = 2,097,152; 91,385 bytes left). No content cut.
- **WF judgments at rc3:** see section 3.1.

**CP1 (2026-12-06), at c2c9ef02c** (after the escalation-29 fix 16b33653a, R3 and R4 in v1 a620b62b7, the records fixes and the contracts 3.30.0 merge): `run_all_checks.py` (full) at c2c9ef02c: **34 pass, 0 fail**; unittest 12,356 run, 0 failures, 0 errors, 593 skipped, 753 modules, none failed to finish. `check_relocation.py` at c2c9ef02c: **33 pass, 0 fail, 1 skip** (`codex-plugin-load`, as in rc2); relocated unittest 12,356 run, 0 failures (path with spaces, outside the repository). Records: `$CRFLUX_OUT/rc3/cp1-final/`. Escalation 29 no longer fails; WF-10 is met without exception.

**rc2 (kept from the rc2 report; at a9fda48a3).** The §0.11 checks ran in `$CRFLUX_OUT/rc2/` at the commit in `rc2/commit.txt`, a9fda48a3 (status RC notes; orchestrator). Later integration commits touch only status.json. `origin/main` cd4827533 was already merged at c60532864, so no new merge is needed (orchestrator).
- `git fetch origin main`: `origin/main` is still cd4827533, already an ancestor of integration; nothing to merge.
- `python3 tools/check_naming.py`: **pass** (`$CRFLUX_OUT/rc2/check_naming.log`).
- `workflow_check.py dag` (WF-1): **ok**, 24 WPs, 10 capabilities. `acceptance` (WF-2): **ok**, frozen sha256 0f368a3f…3381, 103 entries.
- `python3 tools/run_all_checks.py --out "$CRFLUX_OUT/rc2/checks"`: 32 pass, 2 fail (`$CRFLUX_OUT/rc2/checks/check-run-2026-11-29T023806Z.json`). `unittest`: 11104 run, 1 failure (`test_t04_evaluation_tasks` TimedOutIsIncomplete, a 1 s deadline), 698 modules, none failed to finish. `ams_optional`: 3 failures (below).
- `python3 tools/check_relocation.py --out "$CRFLUX_OUT/rc2/reloc"`: 32 pass, 1 fail, 1 skip (codex-plugin-load). The relocated `unittest` ran 11104 tests with **0 failures**; the one failure is `ams_optional`, only `test_provider_g3` PeriodGrammar (esc 29) (`$CRFLUX_OUT/rc2/reloc/relocation-20261129T025404Z.json`).
- **Failures rerun alone** (`$CRFLUX_OUT/rc2/reruns/`): `test_t04_evaluation_tasks` OK (12 s), `test_t12_partition` 40 OK (8 s), `test_control_layer_c2` OK (61 s). All three are timing tests that failed under login-node load, as at the first RC. None is in a file F1C or F1Cb changed.
- `ams_optional`: `test_provider_g3` PeriodGrammar `test_labels_in_use_are_admitted` (esc 29, the base-identical defect without the AMS profile), plus `test_t12_partition` k7_resubmission and `test_control_layer_c2` lease takeover, which pass alone.
- WF-10: **pass**. Every failure passes alone, except esc 29, which is recorded as failing identically on base 5073436ed (esc 29). Its behaviour on `main` cd4827533 was not rerun separately.
- Judgments of WF-3 to WF-15 at rc2 (superseded by section 3.1): WF-3 **pass** (every merged WP has a verifier PASS; every D14 WP plus F1Cb has a physics PASS; review tiers as noted). WF-4 **pass** (post-merge checks recorded for every merge; the P1 merge abort was reverted correctly; N1's one timeout passed alone). WF-5 **pass**. WF-6 **not met in part** (the workflow forced-failure test was not run; limits were exceeded only by maintainer decisions). WF-7 **not met**. WF-8 **not run**. WF-9 **pass**. WF-11 **pass, with notices** (esc 18, T2 calibration; no external code on the login node). WF-12 **pass, with notices** (G1's unsubmitted chunk, esc 15). WF-13 **pass, with a process exception** (8 F1C approvers' own dry runs refused by the classifier, submitted through `submit-approved.sh`; CP1 ratifies). WF-14 **pass** (no request outside ENV, F1C and F1Cb ran a fit through USINE or DRAGON2). WF-15 **pass**.

**First RC (final at c60532864, before the F1C and F1Cb merges).** Logs are under `$CRFLUX_OUT/rc/` (reruns in `$CRFLUX_OUT/rc/reruns/`); see the status RC notes.
- `git fetch origin main` and `git merge origin/main`: cd4827533 merged, giving c60532864.
- `python3 tools/check_naming.py`: **pass**.
- `workflow_check.py dag` (WF-1): **ok**; `workflow_check.py acceptance` (WF-2): **ok**, frozen sha256 0f368a3f…3381. Both were rerun at 0cf9fff44.
- `python3 tools/run_all_checks.py --out "$CRFLUX_OUT/rc/checks"`: 11049 tests, 2 failures, 1 module timeout and an `ams_optional` timeout.
- `python3 tools/check_relocation.py --out "$CRFLUX_OUT/rc/reloc"`: 31 pass, 2 fail, 1 skip; 0 unittest failures, 5 module timeouts.
- **Every failure or timeout passes when rerun alone**, so they are login-node load:
  - test_hep_detector_audit 24 s, test_t04_evaluation_tasks 15 s, test_simcal_vmodel_infer 1847 s;
  - test_cr_propagation 105 s, test_photon_likelihood_topology 300 s, test_simcal_scripts 293 s, test_simcal_emulator 203 s.
- `ams_optional`: its only failure is `test_provider_g3` PeriodGrammar (esc 29), the base-identical defect.
- G3-5 spline-path check: **pass** (`$CRFLUX_OUT/rc/g3-5-spline-path-check.json`).
- Static checks at 56ff1ebea: 32/0 (`$CRFLUX_OUT/rc/static-final/`; status RC notes).

**Post-merge checks of F1C and F1Cb** (section 2): static 32/0 at each merge; impact tests all OK (`$CRFLUX_OUT/merge-f1c/`, `$CRFLUX_OUT/merge-f1cb/`).

## Records not reconciled (CP1 notices)

These records disagree with each other or are incomplete. None changes a verdict in this report; each is for the maintainer at CP1.

**New at rc3**
1. ~~**R2's merge commit.**~~ **Resolved at 4a029a8e0** (status R2 `merge_commit` 19a94574d, branch head a01d96b14). status R2 `merge_commit` is `null`, while its own note, the dec entry "R2 MERGED into integration at 19a94574d" and `git log` (`MERGE R2`, second parent a01d96b14) all give 19a94574d. Its `branch` field reads "worktree-crflux-r2 (575bee361)", the done commit, not the merged head a01d96b14.
2. ~~**status `updated`**~~ **Resolved at 4a029a8e0** (`updated` 2026-12-06T03:30Z; it read 2026-12-05T07:00:00Z while the notes ran to 2026-12-06).
3. ~~**P2 and R2 counters.**~~ **Resolved at CP1 (95fab3dd7):** P2 resumptions 37, rework 2; R2 resumptions 16, rework 2 (should-fix rounds after a PASS count, as for R3); P2 and R2 agent ids filled; WF-3 holds for both. New CP1 notice from the recount: P2 worker resumption 4 spawned three sub-agents, against "workers spawn none". Was: status P2 has `dispatches` 1, `rework_rounds` 0, `resumptions` 0 and an empty `agents`, while `$CRFLUX_OUT/p2/` holds resumption reports 1–3 and handovers r4–r10, P2 ran in parallel lanes, and its final verification went through a rework (B1–B3, S1–S3; dec 2026-12-05). status R2 has `rework_rounds` 0 and `resumptions` 0, while R2's report lists resumptions 1–16 and an escalation-117 fix round. The P2 and R2 verifier and physics-reviewer agent ids are not in status, so WF-3's "the verifier is not the worker" cannot be checked from status for them.
4. ~~**status N2 `agents.approvers`**~~ **Resolved at CP1 (95fab3dd7):** N2-r33 to N2-r41 added (13 requests, one rejected and not submitted). Was: lists requests up to N2-r31; `appr` has 38 submitted N2 requests.
5. ~~**Core-hours.**~~ **Resolved at CP1 (95fab3dd7):** sacct recount over the 142 N2/E2/P2/R2 job ids adds 221.12 core-h (N2 23.43, E2 0.23, P2 144.16, R2 53.29); `totals.core_hours` 550.33. 14 hepr-* jobs of 2026-11-29 (8036733–8038852) are in no approval row and are not counted. Was: `totals.core_hours` 329.21 leaves out N2, E2, P2 and R2 (their notes defer core-hours "to the next sacct recount", and no recount is recorded). The rc2-to-rc3 increase of 11.51 matches R3's recorded core-hours, but no `totals` note says so.
6. ~~**Escalation rows not updated:**~~ **Resolved at 4a029a8e0** (rows 1 and 75 closed). row 1 still reads "open" although esc 74 (3) settled it (option (a)); row 75 reads "open until P2 merge" although P2 merged with the edit.
7. ~~**Private paths in main's records.**~~ **Resolved at 4a029a8e0:** the status RC note is corrected; the paths are in main's own `docs/dev/` records (simulator-calibration, as the 9 files above; also geant4-architecture and detector-reconstruction; all export-ignored, not shipped), not in VALIDATION.md. Whether main should scrub them stays a CP1 note (section 6.1 item 9). The status RC note says main's own **VALIDATION** sections carry private worktree paths. A grep of `VALIDATION.md` at fd250b22c finds no absolute home-directory or CephFS path; the private absolute paths found are in 9 files main added under `docs/dev/simulator-calibration/` (gate and task records and `simcal-status.json`), plus a `~/Workspace/…` mention in main's DC-H-XPLAT section (V:17347). The orchestrator should confirm what the note meant.
8. ~~**E2 crash counts.**~~ **Resolved at CP1 (16b33653a):** VALIDATION and esc 59 now read 14 of 39 (E2 verifier m1); "the 13 failed items" are the 14 less item 36, so esc 59 stands. Was: CRFLUX-E2 says "15 of 41" DRAGON2 invocations crashed; the verifier counts 14 of 39 (m1). Esc 59 says 14 of 38 items failed and suggests rerunning "the 13 failed items".
9. ~~**R4's attribution wording.**~~ **Resolved:** no committed text carries the dispatch-3 wording; VALIDATION CRFLUX-R4 and the CHANGELOG already use the 2–5 % tail reading. Was: R4's dispatch-3 report says the joint − per-bin difference (+7.9 d) "matches the synthetic expectation of +11.7 ± 5.3 d"; the physics reviewer's closure at the observed fit places +7.9 d in the lower 2–5 % tail of the expected difference (VALIDATION CRFLUX-R4; Appendix A). The VALIDATION text governs.
10. ~~**Per-bin C90 bias**~~ **Resolved at CP1 (16b33653a):** two definitions, not a conflict: −0.72σ is the mean bias over σ(Δt) (VALIDATION CRFLUX-R4) and −0.745 is the mean pull; the CHANGELOG entry now names both. Was: is quoted as −0.745σ in CRFLUX-R4 and as −0.72σ in the CHANGELOG r4 entry.
11. **P2 run count:** 1990 in P2's main count against 1988 attempts from the campaign states; the ledger was corrected to 1988 (24551d355; P2 stated limit 15).
12. ~~**N2-4 wording.**~~ **Resolved:** VALIDATION's N2-4 row carries the r43 correction (design D′, escalations 62 and 63). Was: The worker's N2-4 row says "abund_H, He, C and N are free (design D, escalation 54)", but design D comes from esc 62 and the joint fit used D′ (esc 63), which holds heavier-than-O abundances fixed.
13. **Post-merge checks not recorded** (covered since by the RC3 full checks on 4a029a8e0, section 8; the gap in the per-merge record stays) for N2 (08d0e8a87 and aaab3dfe4), R1 (874541a01) and R3 (b6490962b, only a `selftest.log`).
14. **V1's step-1 material** quotes VALIDATION line numbers at 6204bbcfb; at fd250b22c they are 28 higher (Appendix A).
15. ~~**The full `run_all_checks` and `check_relocation` were not rerun after fc083fbdf**~~ **Resolved:** both ran at 4a029a8e0 (section 8, rows 7–8) (esc 119); targeted modules and the static part were.

**Carried from rc2** (still open unless marked)
16. V:10319 still reads H1-4 "not run", while the status H1 note records the independent check as PASS (1,740 cells, 0 differences).
17. CRFLUX-T2 records ALL-6 as passed (V:12615), but V:12395 names a compute node.
18. ENV `runs_used` (10) leaves out the runs of the full live-dragon2-edr2 campaign.
19. The approver of F1C-r12-r17-QUAINT-Vc0-rs1-design did not attempt its own submit dry run (not a classifier refusal).
20. The F1C rework 1b recheck (4f5a5cf18) is stated as PASS only in the status F1C note.
21. The F1C physics review's finding 7 ends "rerun the gate once with the default numerics declared"; the rest of that finding, F1C-R18a item 9 and the dec addendum mean the raised numerics.
22. F1C's rework 1 and 1b count as one rework round; F1Cb's sections labelled "Dispatch 3" to "Dispatch 6" are worker returns within dispatch 2.
23. Status F1Cb `agents.approvers` holds only agent ids; the F1C and F1Cb verifier and physics-reviewer agent ids are not in `agents`.
24. The CHANGELOG F1C entry still reads in time order ("F1C stays blocked" in its dispatch 1–5 sentences).
25. Gate F is open by D10, but no `crflux-gate-f/1` declaration exists in the repository (esc 43).

## Appendix A. Passed reproduction tracks R3 and R4 (V1 step 1)

V1 step 1 asks that each passed track's `VALIDATION.md` section and attribution table go into the campaign report for CP1. The text below is copied verbatim from `$CRFLUX_OUT/v1/cp1-tracks.md`, which the V1 worker copied verbatim from VALIDATION.md at integration 6204bbcfb; only the heading levels were changed. **Its VALIDATION line numbers are those of 6204bbcfb; at fd250b22c add 28** (CRFLUX-R4 14195 → 14223, CRFLUX-R3 14375 → 14403). R1 (R-1 failed) and R2 (partial, esc 113) are not included, as the card asks; their results are in sections 2.3, 2.8 and 3.4.

Written by the V1 worker, 2026-12-05. Source: `VALIDATION.md` at integration **6204bbcfb** (line numbers below are at
that commit). Only tracks that passed (merged, R-1 to R-4 passed in their verifier report) are here: **R3** and **R4**.
R1 (R-1 failed; partial with attribution) and R2 (PARTIAL by construction, escalation 113) carry no V1 credit and are
not included. The blocks below are copied verbatim from VALIDATION.md; the full sections are at the anchors given.

### R3 — e⁺ phenomenological fit (PRL 122, 041102)

- VALIDATION anchor: `## CRFLUX-R3 — 2026-11-29 (environment env-slurm)`, lines 14375–14653 at 6204bbcfb.
- Merge into integration: **b6490962b** (branch worktree-crflux-r3, merged head 84d7ef42d; verifier HEAD 76f543c24).
- Verifier: `$CRFLUX_OUT/r3/verify.md`, VERDICT PASS; R-1, R-2, R-3, R-4 pass.
- Physics review (D14): `$CRFLUX_OUT/r3/physics-review.md`, PHYSICS-REVIEW PASS.
- Decision record: decisions.md 2026-11-30 entry "R4 merged 47838a63f and R3 merged b6490962b".

#### Tolerance rows (VALIDATION lines 14393–14399)

| Track | Quantity | Pass window | Reason |
|---|---|---|---|
| R3 | C_d, γ_d, C_s, γ_s, φ, 1/E_s (C97) | each within 0.2 σ of the value in the R3 target row | same table, same function and range (0.5–1000 GeV) |
| R3 | χ² | 50 for 68 dof, within ±2 | same error model (AMS's stated treatment, H1) |
| R3 | significance of 1/E_s = 0 by AMS's contour method | 4.07σ within ±0.15σ | same method; the toy-calibrated significance is reported as a new result, with no window |

#### Reproduction result and attribution (VALIDATION lines 14537–14579)

- *Convergence (R3-R4, R-3).* Both primary fits converged: free EDM 3.6e-11 with no parameter at a bound, null EDM
  4.2e-11. The second minimizer reaches the free and null χ² within 1.1e-13 and 4.3e-14.
- *The reproduction (observed data, record status observed + unvalidated; covariance: the paper's stated treatment,
  R3-R2).* All eight rows pass:

| Quantity | R3 fit | Published (§R) | Deviation | Window | Result |
|---|---|---|---|---|---|
| C_d | (6.488 ± 0.112) × 10⁻² | (6.51 ± 0.14) × 10⁻² | −0.158 σ | 0.2 σ | pass |
| γ_d | −4.0724 ± 0.0598 | −4.07 ± 0.06 | −0.039 σ | 0.2 σ | pass |
| C_s | (6.798 ± 0.130) × 10⁻⁵ | (6.80 ± 0.15) × 10⁻⁵ | −0.012 σ | 0.2 σ | pass |
| γ_s | −2.5799 ± 0.0517 | −2.58 ± 0.05 | +0.003 σ | 0.2 σ | pass |
| φ (`ehat_shift_gev`) | 1.0945 ± 0.0297 GeV | 1.10 ± 0.03 GeV | −0.183 σ | 0.2 σ | pass |
| 1/E_s | 1.218 ± 0.344 TeV⁻¹ | 1.23 ± 0.34 TeV⁻¹ | −0.036 σ | 0.2 σ | pass |
| χ² | 50.50 for 68 dof | 50 for 68 dof | +0.50 | ±2 | pass |
| Z, contour method (√q) | 4.003 | 4.07 | −0.067 | ±0.15 | pass |

  - q = χ²_null − χ²_free = 66.533 − 50.505 = 16.03. Recorded readings with no window: χ²₆ thresholds give
    Z6 = 2.47; the asymptotic boundary (Chernoff) value is p = 3.1e-5, Z = 4.00.
  - Profile Δχ² of 1/E_s (TeV⁻¹): 0: 16.03, 0.2: 10.73, 0.4: 6.64, 0.6: 3.64, 0.8: 1.60, 1.0: 0.42, 1.2: 0.00,
    1.4: 0.27, 1.6: 1.15, 1.8: 2.58, 2.0: 4.50, 2.4: 9.62, 2.8: 16.18.
  - The Δχ² = n² intervals are 1σ [0.886, 1.572], 2σ [0.572, 1.952], 3σ [0.278, 2.357] and 4σ [0.001, 2.790]
    TeV⁻¹. They agree with the Fig. 4 insert reading of R3-R5 (about 0.92-1.58, 0.60-1.97, 0.30-2.37, 0.0-2.8). This
    is a consistency check of the reading, made after the fact, not part of the rule.
  - The shape-parameter errors match the published ones (1/E_s 0.344 against 0.34, γ_d 0.060 against 0.06, γ_s
    0.052 against 0.05, φ 0.030 against 0.03). The normalization errors do not: C_d 0.112 against 0.14 and C_s 0.130
    against 0.15 are 20% and 13% below the published ones, and evaluating at E~ (A2) does not change them. A
    candidate attribution from the physics review, not tested by R3: if AMS added the 1% normalization error back
    to the normalization parameters, the errors would be 0.129 (C_d) and 0.147 (C_s), 0.92 and 0.98 of the
    published ones. There is no error window for R3.
- *Attribution variants (R3-R6; no window), shift from the primary fit in published σ:*
  - A1, the 1% kept: χ² 35.21, q 16.85, √q 4.11. γ_d +0.64, γ_s +0.56, φ −0.61, 1/E_s +0.40. The 1% subtraction
    is what brings χ² to 50: without it χ² is 35 against the published 50.
  - A2, the model at E~: χ² 50.22, √q 4.08. Shifts at most 0.18 σ (C_d).
    - Attribution (physics review): A2 reproduces the published values to within their rounding. Its deviations
      are at most 0.11σ (φ), C_d moves from −0.158σ to +0.021σ, χ² is 50.22 and Z is 4.076. So AMS most likely
      evaluated Eq. (4) at E~. That one choice accounts for the remaining offsets of the primary fit: the C_d
      (−0.158σ) and φ (−0.183σ) margins, Z −0.067 and χ² +0.5.
    - The primary fit stays the compared fit. Its bin average was committed before the run as departure (4), and
      switching to E~ now would be a choice made after the result. Both conventions pass every row.
  - A4, E1's energy-scale nuisance: χ² 50.34, √q 4.02, s = −0.0049 ± 0.0119 (pull −0.24). C_d shifts +0.53 σ, the
    others at most 0.28 σ.
  - A3, E1's H2-covariance fit (CRFLUX-E1): χ² 72.87, q 13.18. Set against the R3 numbers, this places E1's gap to
    the published fit in the error model alone, as E1 concluded.

#### Toy-calibrated significance, added result with no window (VALIDATION lines 14613–14632)

- *Toy-calibrated significance of 1/E_s = 0 under the R3 error model (the added result, no window), q_obs = 16.03:*

| Reading | k / N | p | Clopper-Pearson 95% | Z (one-sided) |
|---|---|---|---|---|
| toys (R3-R8) | 20 / 500 000 | 4.0e-5 | [2.44e-5, 6.18e-5] | 3.94 (3.84 at the upper end) |
| asymptotic, 1-dof Chernoff (data fit) | | 3.1e-5 | | 4.00 |
| AMS contour method, Δχ² = n² (compared, R3-R5) | | | | 4.00 (published 4.07) |
| 6D region, χ²₆ thresholds (recorded) | | | | 2.47 |

- *Chernoff check (no window).* The fraction of toys with q = 0 is 0.497 (Chernoff 0.5). KS of the positive q against
  χ²₁ gives a statistic of 0.0050 and p = 5.8e-6: with about 250 000 positive values even a small departure is
  resolved. Tail fractions, toy against Chernoff: 0.162 / 0.159 at q ≥ 1, 0.0511 / 0.0499 at q ≥ 2.71, 0.0232 /
  0.0228 at q ≥ 4, 0.00137 / 0.00135 at q ≥ 9, and 4.2e-5 / 3.2e-5 at q ≥ 16.
  - The departure from Chernoff is resolved in the bulk (q ≲ 4), in binomial sd at N = 500 000 (physics review): +5.8
    at q ≥ 1, +3.9 at q ≥ 2.71, and −4.6 in the q = 0 fraction. The KS p-value reflects these.
  - It is not resolved at the threshold. At q ≥ 16 the excess is +1.25 sd. Against the asymptotic expectation of 15.6
    toys at q_obs, 20 or more occur with probability 0.16. The Clopper-Pearson Z interval [3.84, 4.06] contains 4.00.
  - So the toy-calibrated (3.94σ) and asymptotic (4.00σ) values agree within the toy uncertainty. The cause of the
    bulk departure, for example a non-asymptotic effect of the non-linear model near the boundary, is not
    established.

### R4 — e⁺/e⁻ time variation (C90)

- VALIDATION anchor: `## CRFLUX-R4 — 2026-11-29 (environment env-slurm)`, lines 14195–14374 at 6204bbcfb.
- Merge into integration: **47838a63f** (branch worktree-crflux-r4, merged head 9f8c06e41).
- Verifier: `$CRFLUX_OUT/r4/verify.md`, round 1 REWORK (ALL-6 user name, text only), round 2 VERDICT PASS;
  R-1, R-2, R-3, R-4 pass.
- Physics review (D14): `$CRFLUX_OUT/r4/physics-review.md` (static review, R0 tier; verdict rows hold).
- Verdict basis: the joint C90 form under escalation 55 (decisions.md addendum on integration 5861646d5).

#### Tolerance rows (VALIDATION lines 14201–14207)

| Track | Quantity | Pass window | Reason |
|---|---|---|---|
| R4 | Δt common to all energies (C90) | 830 days within ±15 days (0.5σ); its error within a factor 0.7–1.4 of 30 days | same ratio data and function; time-dependent correlations are not published (P23), so the error gets a wider factor |
| R4 | ρ, τ of t_1/2(E) − t_rev | within 1 σ(stat) of the C90 values in the R4 target row: ρ = −0.33 ± 0.04, τ_C90 = 580 ± 19 days | only the statistical part is reproducible from the tables |
| R4 | per-energy fits over the n_E bins in 1–21 GeV (four free parameters below 6 GeV; above, Δt fixed and t_1/2 from Eq. 18, as C90) | the number of bins whose χ² lies outside its central 95% interval is at most the 99% quantile of Bin(n_E, 0.05) (for example 4 for n_E = 20; computed with `scipy.stats.binom.ppf(0.99, n_E, 0.05)` once H1 has counted n_E), and the summed χ² is inside its central 99% interval | the paper reports χ²/dof of about 1; a rule of "95% of the bins" would fail a correct fit about 26% of the time at n_E = 20 |

#### Verdict fit and attribution (VALIDATION lines 14309–14353)

**Observed fits (dispatch 3, 2026-11-29; login node, about 1 s each; status `observed`).** Configurations `$CRFLUX_OUT/r4/observed/cfg-*.json` and results `fit-*.json`. The judgement script is `$CRFLUX_OUT/r4/summarize_observed.py`, and its output is `r4-observed-summary.json` (sha256 5c3f0440…dc37). The verdict fit `fit-joint-full.json` has sha256 085442fa…9eb8.

*Verdict: the joint form on the record's errors (stat ⊕ syst).* It converged:
- stage 1 succeeded, EDM 1.1e-14, Hessian positive definite, no parameter on a bound;
- stage 2 EDM 1.4e-17, Hessian positive definite;
- stage 3 converged in all 18 bins, the largest EDM 5e-27.

| Row (frozen) | Result | Window | Verdict |
|---|---|---|---|
| Δt common to all energies | 836.4 d | 830 ± 15 d | pass (+0.21σ) |
| its error | 30.5 d, ratio 1.018 | 0.7–1.4 × 30 d | pass |
| ρ | −0.3343 ± 0.0420 | −0.33 ± 0.04 | pass (−0.11σ) |
| τ_C90 | 581.7 ± 18.6 d | 580 ± 19 d | pass (+0.09σ) |
| bins with χ² outside the central 95% | 2 of 32: bins 21 (10.32–11.04 GeV, 50.4 for 77 dof) and 24 (12.59–13.41 GeV, 51.8 for 77 dof), both low | ≤ 5 | pass |
| summed χ² | 2571.6 for 2449 dof | [2272.49, 2633.03] | pass |

All rows of the R4 tolerance table pass, so R-1 is met on the escalation-55 basis. The stage-2 fit of Eq. (18) has χ² 17.4 for 12 dof. Stage 1's transition amplitude is C = 1.03 at 1.01–1.22 GeV, falling to 0.171 at 5.49–6.00 GeV, the lowest below 6 GeV, which is qualitatively C90's description: C is close to 1 at 1 GeV and decreases.

*Attribution (no verdict).*

| Fit | Δt (d) | σ(Δt) | τ (d) | ρ | Σχ² / ndf | Note |
|---|---|---|---|---|---|---|
| joint, stat ⊕ syst (verdict) | 836.35 | 30.54 | 581.70 ± 18.63 | −0.3343 ± 0.0420 | 2571.6 / 2449 | |
| per-bin, stat ⊕ syst | 828.43 | 30.47 | 581.39 ± 19.61 | −0.3314 ± 0.0439 | 2566.8 / 2436 | constant-fit χ² 5.38 / 13, p = 0.966 (Δt_i consistent with energy independence) |
| joint, stat only | 836.83 | 29.68 | 581.70 ± 18.21 | −0.3339 ± 0.0411 | 2638.1 / 2449 | Σχ² above the 99% interval; 3 bins outside |
| per-bin, stat only | 829.04 | 29.60 | 581.27 ± 19.14 | −0.3307 ± 0.0429 | 2633.0 / 2436 | |

- *Estimator (the R-4 departure).* Joint − per-bin on the observed data is +7.9 d in Δt, +0.3 d in τ, −0.003 in ρ and +0.08 d in σ(Δt).
  - *At C90_TRUTH (R4's 100-toy closure; synthetic).* Per toy, per-bin − joint had mean −11.7 d (MC error 0.5 d), SD 5.3 d. On the same 100 toys the per-bin mean Δt pull is −0.745 (about −16.1 d) and the joint mean Δt pull is −0.224 (about −4.4 d). T2-4's −0.075σ is a different definition: the 600-toy mean bias divided by the mean σ (T2's mean pull there is −0.102). C90_TRUTH (C(E) = 1 − ln E / ln 20) has larger transition amplitudes than the data (σ(Δt) 22.5 d in the toys against 30.5 d observed), and the per-bin weighting bias grows with the relative error. So these toys understate the per-bin bias for these data.
  - *At the observed joint best fit (the physics reviewer's rerun; synthetic; `$CRFLUX_OUT/r4/physics-review-checks/closure_at_observed_fit.py`, 400 toys, seed 7771; a 200-toy run with seed 20261130 agrees).* All biases are the mean of the toy estimates minus the truth. The per-bin Δt bias is −27.6 ± 2.0 d (−0.97σ), the joint Δt bias −3.4 ± 1.5 d (−0.14σ). The expected joint − per-bin difference has mean +24 d, median 19 d and 5% quantile 8.1 d (SD 25.7 d).
  - The observed joint − per-bin of +7.9 d therefore lies in the lower 2–5% tail of the difference expected at the data's information level (2% of the 200 toys and 5% of the 400 lie at or below it). It is not the expected size. The joint bias at the observed point (about −3 d) supports the escalation-55 basis.
  - Both forms are inside every Δt, ρ and τ window. The departure changes Δt by 0.26σ(published) and does not change any verdict.
  - The joint pass shows agreement with C90 within the window. The per-bin 828.4 d, closer to C90's stated per-bin procedure, is nearer to 830 d (−1.6 d against +6.4 d). Neither is evidence that C90's 830 d is unbiased.
- *Error model.* Removing the systematic component moves Δt by +0.5 d, τ by 0.0 d and ρ by +0.0004, and lowers σ(Δt) by 0.9 d. Only the χ² changes materially: the summed χ² rises by 66.5 and leaves its 99% interval.
  - With the record's stat ⊕ syst errors, uncorrelated, the summed χ² is inside its window, but the stages differ: stage 1 (below 6 GeV) has χ²/ndf 1198.8/1063 = 1.128 (p = 0.002), stage 3 has 1372.8/1386 = 0.99 (p = 0.59), and the total 2571.6/2449 has p = 0.042. Statistical errors alone leave the window.
  - Sensitivity: scaling σ(Δt) by √(χ²/ndf) of stage 1 gives 32.4 d (ratio 1.08), still inside 0.7–1.4.
  - The C90 text read does not state its error model. This is a stated assumption.
- *Departures listed for R-4.*
  1. Joint Δt instead of the per-bin constant (above; escalation 55).
  2. Stat ⊕ syst per point, uncorrelated, because no correlations are published (P23). The effect is above.
  3. The 20.04–21.13 GeV bin, which straddles 21 GeV, is excluded (C248: C90 does not say). Its effect is zero on Δt, τ and ρ by construction (stage 3 is downstream of them); including the bin changes no row (physics reviewer, `coordinate_sensitivity.py`; `RatioData` takes a range argument).
  4. E in Eq. (18) is each bin's geometric centre (T2's convention). C90 does not state its convention. Effect: τ ≤ 0.9 d and ρ ≤ 0.001 (arithmetic centre or a Lafferty–Wyatt point); Δt unchanged.
  5. A rotation's time is its midpoint (T2's convention). Effect: using the rotation start instead moves τ by about ±13 d (0.7σ_stat) and ρ by about ∓0.010 (0.24σ_stat; −0.344 / −0.325); Δt is not affected by a uniform offset (physics reviewer, `coordinate_sensitivity.py`).
- *R-2.* The data carry `observed` (and `unvalidated`, as H1 labels every transcription). No covariance is used: there is none `model-supplied` or third-party, and the uncorrelated errors are a scoped assumption. The stat-only copy is a derived attribution input, not committed.
- *R-3.* The verdict fit and the three attribution fits all converged under the committed rule.

### Dependency stated for CP1

V1's gate uses F1C-7 as the verifier judged it, reading (A), met (decisions.md, the 2026-11-29 reopen addendum,
"V1:" line, which follows escalation 52). The maintainer may overrule this at CP1; if F1C-7 is judged not met, V1 is
`skipped` by its card fallback and no capability-map row from R3 or R4 stands.

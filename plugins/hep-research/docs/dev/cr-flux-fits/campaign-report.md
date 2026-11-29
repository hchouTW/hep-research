# cr-flux-fits campaign report (RC, plan r15 §0.11)

Written at RC and amended at the reopened RC (drafted by a sub-agent from the records, reviewed and committed by the orchestrator). The first RC report was committed at 56ff1ebea. After it, the maintainer answered D10 at CP1 (esc 51), and F1C (merge ef5c819e8) and F1Cb (merge 0d8194d0c) were merged. This amendment reads the campaign records at integration HEAD c00f1a139 (`crflux(status): dependents' reasons updated ...`). **The VALIDATION line numbers now refer to that HEAD**, not to c60532864 as in the first report. VALIDATION.md is the same at a9fda48a3, the commit of the rc2 checks (`$CRFLUX_OUT/rc2/commit.txt`); later commits touch only status.json (orchestrator). The line numbers of the first report were moved by the F1C merge: every line from 10733 on shifted by 1003, and the CRFLUX-F1CB section was appended at the end. Date 2026-11-29. Every number below cites its record. "not recorded" means that no record read for this draft states it.

Record abbreviations used below:
- `status` = `docs/dev/cr-flux-fits/status.json` (cycle 78, updated 2026-11-29).
- `esc N` = row N of `docs/dev/cr-flux-fits/escalations.md`.
- `dec` = `docs/dev/cr-flux-fits/decisions.md` (D-table and dated addenda).
- `appr` = `docs/dev/cr-flux-fits/approvals.md`.
- `acc` = `docs/dev/cr-flux-fits/acceptance.json`.
- `V:<line>` = line of `VALIDATION.md` at integration HEAD c00f1a139.
- `$CRFLUX_OUT` = the run output directory of D16.

## 1. Summary

The campaign ran plan r15 in mode B: agents ran on the NSTCCore login node, and Slurm job arrays ran on compute nodes. Each submission was approved by an independent approver (dec D15, with exception (a)–(d) granted). It started at CP0 on 2026-11-22 from `origin/main` 3eda9d2a8 (hep-research 0.70.0) and first reached RC on 2026-11-28 (report 56ff1ebea). At CP1 the maintainer answered D10 with "Gate F on BIG+SLIM", for F1C and F1Cb only (dec addendum "D10 answered at CP1 for escalation 51"). F1C then got dispatch 8 and F1Cb ran. Both merged, and RC was reopened on 2026-11-29 (status RC notes).

Of the 24 work packages in `status`:
- 15 are merged: P0, ENV, G2, G3, H1, G1, H2, P1, M1, N1, E1, T1, T2, F1C, F1Cb.
- F1C merged at ef5c819e8 after 8 dispatches. F1C-4 is met for BIG and SLIM and **failed for QUAINT-Vc0**, and D10 lets F1C merge with that failure. Gate F is open (history in section 2.1).
- F1Cb merged at 0d8194d0c. It wrote the F1C-7 record in 55 runs (section 2.2).
- N2, P2, E2 and V1 are `skipped`, and R1–R4 are `unavailable`. They were not reopened, because the D10 answer covered F1C and F1Cb only. Whether they reopen now that Gate F is open is a CP1 decision (status `reason` fields).
- RC is complete (reopened and rerun). Its §0.11 checks ran again in `$CRFLUX_OUT/rc2/` at a9fda48a3; every failure passes alone except esc 29 (section 8).

Results:
- **Failed under a decision:** four frozen criteria failed and were merged by a decision: N1-2 (esc 36), the KS clause of T1-1 (esc 45), T2-2 on observed data (esc 46), and F1C-4 for QUAINT-Vc0 (D10, esc 51).
- **F1C-7:** recorded. The verifier judged it met under the as-written reading (A). The record shows BIG's sensitivity to a mixed C/O normalisation: |Δ(−2 ln L)| ≲ 3e-3 after refit with the sign not resolved, and the AMS arm not converged at the rule's step cap (section 3.4).
- **P1-1:** met only through a non-blind fourth benchmark entry, accepted by the physics reviewer under stated conditions (esc 38).
- **Compute:** 2896 of the 3000 F1C+F1Cb USINE runs were used (F1C 2841, F1Cb 55; the cap was raised from 2600 by the maintainer), 0 P2+R2 runs, 2778 Slurm jobs and 317.7 core-hours (status `totals`; F1Cb's 0.38 core-h added 2026-11-29, `totals.note_f1cb`).
- **Escalations:** 52 recorded (esc 1–52).

## 2. WP states

Dispatch and rework counts come from `status` `dispatches`, `rework_rounds` and `resumptions`. Merge commits are the `merge_commit` field of `status`.

| WP | State | Merge commit | Dispatches | Rework rounds | Resumptions | Note / propagation reason |
|---|---|---|---|---|---|---|
| P0 | merged | 2064d393e (committed on integration, no merge, §0.3 step 7) | 0 | 1 | 0 | verifier REWORK round 1, then PASS (status P0 notes) |
| ENV | merged | befc792a6 | 1 | 0 | 11 | 3 approver rejections (2 live-usine, before esc 6; 1 build-dragon2) (status ENV `rejections`) |
| F1C | merged | ef5c819e8 (at F1C HEAD 4f5a5cf18) | 8 (dispatches 4–8 beyond §0.7 by maintainer decisions; 8 by D10) | 1 (rework 1 and 1b, wording only) | 18 | F1C-4 met for BIG and SLIM, failed for QUAINT-Vc0, merged by D10; Gate F open (status F1C notes) |
| G2 | merged | 3d903b135 | 1 | 1 | 0 | — |
| G3 | merged | 5073436ed | 1 | 0 | 3 | — |
| H1 | merged | 786959e41 | 1 | 0 | 0 | — |
| G1 | merged | c60fce0e0 | 3 | 1 | 3 | dispatch 3 of 3 (§0.7 limit) |
| H2 | merged | a62f94abd | 1 | 2 | 0 | PASS in rework round 2 of 2 (§0.7 limit) |
| P1 | merged | a19723f19 | 5 | 2 | 3 | dispatches 4 and 5 granted beyond the §0.7 limit of 3 by the maintainer (esc 31, esc 38; dec addenda 2026-11-27) |
| F1Cb | merged | 0d8194d0c (at F1Cb HEAD a418d6a73) | 2 (dispatch 1 blocked, esc 52) | 1 (wording only) | 4 | F1C-7 recorded; 55 of its 60 runs (status F1Cb notes) |
| R1 | unavailable | — | 0 | 0 | 0 | `reason`: "not reopened: F1C merged (ef5c819e8), but P2 and the other prerequisites stay ended under the scope of the D10 answer (escalation 51); reopening is a CP1 decision" |
| M1 | merged | 0646c7801 | 1 | 2 | 0 | PASS in rework round 2 of 2 |
| N1 | merged | 39ad78840 | 1 | 1 | 2 | N1-2 failed under esc 36 |
| E1 | merged | f83eae3f6 | 2 | 1 | 4 | — |
| N2 | skipped | — | 0 | 0 | 0 | `reason`: "not reopened: F1C merged (ef5c819e8, Gate F open on BIG+SLIM by D10), but the maintainer's D10 answer scoped the fix to F1C and F1Cb (decisions.md addendum, escalation 51); reopening is a CP1 decision" |
| T1 | merged | 1551b3452 | 1 | 0 | 3 | T1-1 KS clause failed under esc 45 |
| R3 | unavailable | — | 0 | 0 | 0 | `reason`: "not reopened: F1C merged (ef5c819e8), but P2 and the other prerequisites stay ended under the scope of the D10 answer (escalation 51); reopening is a CP1 decision" |
| E2 | skipped | — | 0 | 0 | 0 | `reason`: "not reopened: F1C merged (ef5c819e8, Gate F open on BIG+SLIM by D10), but the maintainer's D10 answer scoped the fix to F1C and F1Cb (decisions.md addendum, escalation 51); reopening is a CP1 decision". `env-dragon2` is present, so D11's own fallback did not apply |
| P2 | skipped | — | 0 | 0 | 0 | `reason`: "not reopened: F1C merged (ef5c819e8, Gate F open on BIG+SLIM by D10), but the maintainer's D10 answer scoped the fix to F1C and F1Cb (decisions.md addendum, escalation 51); reopening is a CP1 decision" |
| T2 | merged | 1317b1372 (at T2 HEAD 3e691b491, status T2 note 2026-11-28) | 2 | 1 | 6 | T2-2 failed on observed data under esc 46 |
| R2 | unavailable | — | 0 | 0 | 0 | `reason`: "not reopened: F1C merged (ef5c819e8), but P2 and the other prerequisites stay ended under the scope of the D10 answer (escalation 51); reopening is a CP1 decision" |
| R4 | unavailable | — | 0 | 0 | 0 | `reason`: "not reopened: F1C merged (ef5c819e8), but P2 and the other prerequisites stay ended under the scope of the D10 answer (escalation 51); reopening is a CP1 decision" |
| V1 | skipped | — | 0 | 0 | 0 | `reason`: "card fallback: no R track merged with a pass (R1-R4 not reopened under the scope of the D10 answer); F1C-7 is now recorded (F1Cb merged 0d8194d0c); reopening is a CP1 decision" |
| RC | merged (rc2) | this report commit (first RC report 56ff1ebea) | 0 | 0 | 0 | "RC reopened: F1C (ef5c819e8) and F1Cb (0d8194d0c) merged after RC 56ff1ebea; §0.11 steps rerun" (status RC notes). origin/main cd4827533 was merged at c60532864, so there is nothing new to merge. The rc2 checks run at a9fda48a3 |

Record note: the dependents' `reason` fields were updated at c00f1a139 to "not reopened ... reopening is a CP1 decision". They cite esc 51 as the D10 answer that set the scope, not as a block. Earlier they returned to `pending` each time F1C reopened and were ended again (status notes).

### 2.1 F1C history

Sources: `$CRFLUX_OUT/f1c/report.md`; esc 21, 37, 47–51; dec addenda 2026-11-26 to 2026-11-28; `$CRFLUX_OUT/f1c/r12/r12-result.json`; `$CRFLUX_OUT/f1c/record/r16-*`, `r17-*`; `assignment-d5.md`, `assignment-d6.md`, `assignment-d8.md`; `$CRFLUX_OUT/f1c/verify-d8.md`, `physics-review-d8.md`; status F1C notes.

- **Dispatches 1–2 (2026-11-23 to 27).** Cause B was found for all three families. At the default numerics, SLIM and QUAINT-Vc0 converged at iteration 2 and BIG did not. BIG-Vc0 was stopped, and option (b) rounds 1–2 did not converge. Blocked (esc 21, esc 37); 1381 runs.
- **D10 answered early (2026-11-28).** Diagnose, then a smaller cube; BIG cap 753 → 1100 (dec).
- **Dispatch 3: F1C-R12 failed** (esc 47), 0 runs. No surface model describes BIG's 633 pooled evaluations at the noise level.
- **Dispatch 4 (beyond §0.7): diagnosis F1C-R13/R14** (esc 48).
  - BIG's roughness lies only along φ. At the default 20-per-decade energy grid the grid is under-resolved: φ roughness R is 6.6 (±0.05 σ) and 5.7 (±0.1 σ) times noise.
  - At the raised numerics R is 0.96 / 1.04, that is 1.0× the default-precision noise floor. The raised numerics are: energy grid 80 per decade, EPS_ITERCONV 1e-9, EPS_INTEGR 1e-7, EPS_NORMDATA 1e-12, 17 written digits. F1C-R18a item 1 corrects "removed" to "reduced 5.5-fold": against the raised σ_noise 1.24e-5, residuals remain (RMS 2.86e-4, about 23×; peak to peak 8.8e-4, about 71×) (V:11653–11660).
  - The pre-fixed A/B lines were smooth, so the A/B was uninformative. That followed from the orchestrator's parallelism instruction (dec, esc 48 addendum).
  - Runs: 206 + 20.
- **Dispatch 5 (maintainer; BIG cap 1400).** Provider `usine` moved to 0.6.0 with the numerics in the cache key; its conformance passed at 4.1681e-5. At the raised numerics, SLIM's and QUAINT-Vc0's dispatch-1 passes are not converged: EDM bound 0.0242 / 0.0759 against 2.34e-5 / 1e-5 (esc 49).
- **Dispatch 6 (maintainer; F1C+F1Cb total 3000; rule F1C-R16).** Results at the raised numerics (esc 50):
  - BIG converged at iteration 3: δ 0.5041 ± 0.0418, K10 0.2814, χ² 83.805/61 (p 0.028). F1C-R18a item 3: converged in its 8 judged coordinates, with V_A held at 69.14 km/s (V:11674).
  - SLIM converged at iteration 3: δ 0.5152 ± 0.0103, K10 0.2893, χ² 90.537/63 (p 0.013; final in dispatch 7, esc 51).
  - QUAINT-Vc0 did not converge in 3 stencils: iteration 2 EDM 3.49e-4, trial 2.1 rejected.
- **Dispatch 7 (maintainer; rule F1C-R17).** QUAINT-Vc0's one step-4 round failed before its direct checks: Mahalanobis 0.136 > 0.055 and EDM 9.25e-3 > 1e-5, with quadratic residual RMS 0.112. F1C ended blocked by the maintainer's pre-declared outcome (esc 51).
- **D10 answered at CP1 (2026-11-28, esc 51): "Gate F on BIG+SLIM".** F1C merges with F1C-4 recorded failed for QUAINT-Vc0. The failure is not retried, and the 36 runs left of QUAINT-Vc0's cap stay unused. No tolerance, D9 window or frozen criterion changes. The scope covers F1C and F1Cb only (dec addendum, items (1)–(4)).
- **Dispatch 8 (beyond §0.7 by D10; 0 runs).** F1C merged integration 6492ae79b (c63594e94), moved the dispatch 5–7 records into CRFLUX-F1C unchanged (799ca2245), and wrote the closing record F1C-R18 (V:11585). DONE at f25a18c9f (`$CRFLUX_OUT/f1c/report.md`, dispatch 8).
  - **Declared default treatment (D10 item (2), V:11597–11607):** the F1C-R13 numerics on usine 0.6.0, through the F1C-R16 whitened-verdict pipeline. BIG and SLIM converge under it; QUAINT-Vc0 does not, so no later WP may present a QUAINT-Vc0 provider fit as converged on F1C's authority. F1C-R18a item 2 extends the caveat: the default leaves phi structure of a few 1e-4 in −2 ln L, so later fits under it must be judged one by one (V:11670–11673).
  - **Verifier: PASS** (`verify-d8.md`). Every entry passes on its own evidence except F1C-4 for QUAINT-Vc0, which D10 allows. Findings: a stale ledger top level (1), the cap guard in code holding the card's caps (2), BIG's convergence conditional on V_A held (3), and three info items.
  - **Physics review: PASS** (`physics-review-d8.md`, R0 level), with 7 should-fix items (findings 1–7) plus a minor one (15). Item 7 is conformance at the raised numerics.
- **Rework round 1 (wording only, 0 runs; dec addendum of the orchestrator under the standing instruction).** Rework 1 (1d8656650) added F1C-R18a (V:11648–11734): physics items 1–6, the minor items, the CHANGELOG qualifier and the ledger fix. Item 7 went to CP1 as a notice. Rework 1b (4f5a5cf18) paired each φ-residual ratio with its own number, after the verifier's recheck found that "about 23×" belonged to the RMS, not to the peak to peak.
  - Verifier recheck of rework 1: PASS. Physics recheck of rework 1: PASS, "No remaining finding against F1C" (both files, "Rework 1 recheck").
  - The recheck of rework 1b is recorded only in status ("rework 1 ... and 1b ...: verifier and physics recheck PASS"); neither review file has a 1b section (see "Records not reconciled").
- **Merge.** ef5c819e8 (`--no-ff`). Post-merge checks in `$CRFLUX_OUT/merge-f1c/`: static 32 pass, 0 fail (`static.log`); impact tests over the 17 modules of `modules.txt`: g1 199 OK (14 skipped), g2 127 OK (3 skipped), g3 128 OK (1 skipped), g4 21 OK. Gate F opened on this merge (status F1C notes).
- **F1C-4:** met for BIG and SLIM, failed for QUAINT-Vc0, merged by D10.
- **Runs:** 2841 of 3000 used and 159 left for F1Cb. By family: BIG 1265/1400, SLIM 659/753, QUAINT-Vc0 717/753. Every campaign of dispatches 4–7 ran on attempt 1 (esc 48–51; status F1C approvers). Dispatch 8 and the reworks made 0 runs.
- **Disclosures:**
  - F1C-R17 was written after the F1C-R16 result (dec; esc 51).
  - The dispatch-4 A/B was uninformative because of the orchestrator's parallelism instruction (esc 48 addendum).
  - The axis check was declared off for BIG in dispatch 6 (`assignment-d6.md` line 40). F1C-R18a item 7: it "decides no F1C-4 criterion"; the F1C-R6 ordering was not evaluated at the raised numerics and is superseded by D10 (V:11707–11709).
  - The 0.6.0 conformance record was taken at the default numerics (`assignment-d6.md` line 39; F1C-R18a item 9).
  - V_A is held, as in K1. Freeing it would shift δ by about ±5e-4 and K10 by about ±0.25 % (reviewer's estimate, F1C-R18a item 3).
  - The A/B changed five settings and the energy range together, so the +0.557 offset belongs to the combined change, and 80 per decade is not shown to be converged (F1C-R18a item 4, V:11686–11694).

### 2.2 F1Cb history

Sources: `$CRFLUX_OUT/f1cb/report.md`; `verify.md`; `physics-review.md`; esc 52; dec addendum "escalation 52 (F1Cb rule-conflict)"; `appr` F1Cb rows; V:12599–12847; status F1Cb notes.

- **Dispatch 1 (2026-11-28): BLOCKED, 0 runs, no commits** (esc 52). The merged provider usine 0.6.0 took a normalisation data file only from USINE's read-only inputs, no USINE data file holds AMS-02 C, N or O, and F1Cb did not own the provider.
- **Esc 52 applied by the orchestrator under the standing instruction** (dec addendum): F1Cb's `files` widened to the translator, provider, adapter.json and their tests; C and O on AMS-02, **N stays on HEAO-3** (the only AMS-02 N record has an unknown period); a physics reviewer added; a new pilot required.
- **Dispatch 2.** Provider **usine 0.6.1** (eafef6738): rigidity groups and normalisation rows written into the run directory; the `usine:` form translates byte-identically for 9 merged F1C configurations (`F1CbNormalisationRows`; V:12612–12626). Rule F1Cb-R1 committed at 28cc2d6d4 before any run (V:12628–12712).
  - S0, conformance at 0.6.1: passed, largest relative deviation 4.1681e-5 over 390 nodes (Slurm 8035956; status F1Cb notes).
  - S1 pilot (8036160, 1 run), S2 (8036178, 18), S3 (8036278, 17), S4 (8036356, 17). Every chunk completed on attempt 1. 55 of 60 runs.
  - S2's baseline reproduced F1C's −2 ln L 83.8052860265765 exactly (V:12732).
  - DONE at 3a1d9fd26 with the F1C-7 record (V:12766–12802).
- **Verifier: PASS** (`verify.md`). F1C-7 is met under the as-written reading (A): the change is recorded within 60 runs after F1C and H1 merged. Under reading (B), "the change between the two minima", it is not met, because the AMS arm is not at a minimum. Findings F1 and F2 (medium, interpretation), L1–L3 (low).
- **Physics review: REWORK** (`physics-review.md`, R0 level). Blocking: the attribution mechanism (finding 1) and the Δδ_below uncertainty under non-convergence (finding 2); should-fix 3–5.
- **Rework 1 (a418d6a73; wording and numbers only, 0 runs).** The block "F1C-7 record — rework 1" (V:12804–12847) governs where it differs from the record.
  - Verifier recheck: PASS; F1C-7 stays pass under reading (A).
  - Physics recheck: PASS, with non-blocking notes a–c (section 6).
- **Merge.** 0d8194d0c (`--no-ff`). Post-merge checks in `$CRFLUX_OUT/merge-f1cb/`: static 32 pass, 0 fail (`static.log`); impact tests over the 19 modules of `modules.txt`: g1 204 OK (14 skipped), g2 127 OK (3 skipped), g3 128 OK (1 skipped), g4 35 OK.
- **The F1C-7 record, as amended by rework 1** (V:12772–12776, V:12806–12847):
  - It measures BIG's sensitivity to a **mixed** normalisation: C and O on AMS-02 (2011–2021), N and Z ≥ 9 on HEAO-3 (1979–80). Source factors from the logs: 12C +6.78 %, 16O +7.14 %, 14N unchanged. It is not an AMS-02 C/N/O normalisation.
  - Δ(−2 ln L) ≤ +2.0e-3 at k* = t₂. The quadratic estimate +4.4e-4 is below the residual φ structure (±8.8e-4). |Δ| ≲ 3e-3 after refit, sign not resolved.
  - Δδ_below +2.03e-3 and Δδ −5.9e-4, with a non-convergence uncertainty of a few 1e-3 and signs not established. |Δδ_below| ≲ 6e-3 against BIG's Fisher σ 0.145, and |Δδ| ≲ 4e-3 against σ 0.038.
  - The AMS arm did not converge at the rule's step cap: EDM 7.9e-4 > 1e-5.
  - Every run logged USINE's normalisation warning; maximum ε 1.67e-12, effect bound 2.3e-8 on −2 ln L, negligible (V:12778–12780).
  - Conditional on the rows' φ held at 0.7656634 GV; ±0.1 GV moves the lever arm by about ±30 % (rework item 4).
  - No claim is made on the cause of BIG's χ² gap to the paper (rework item 8).

## 3. Acceptance results

The frozen list `acc` has 103 entries (V:10183). Its sha256 is `0f368a3f509a08fb92ae18b6b18b74d6c85fe9aafe08a11e58c347c5b2343381`, recorded at V:10187. A read-only `sha256sum` of `acc` at c60532864 gave the same value, and the F1C and F1Cb verifiers found it unchanged (`workflow_check.py acceptance`: 103 entries, none added; `$CRFLUX_OUT/f1c/verify-d8.md`, `$CRFLUX_OUT/f1cb/verify.md`). `acc` has **no** entry with a `supersedes` field, so no entry was tightened. The 12 "superseded" items of H2 rework round 2 are members of the H2 covariance manifest, not acceptance entries (V:10394–10396).

Result vocabulary: pass, fail, fail (decision), not-run, not-applicable, RC: pending.

### 3.1 Workflow (WF), owned by P0 and RC

| Entry | Result | Evidence |
|---|---|---|
| WF-1 | **pass** (at P0, and rerun at 0cf9fff44); rc2 rerun: **ok** (24 WPs, 10 capabilities) | V:10188; section 8 |
| WF-2 | **pass** (at P0, and `workflow_check.py acceptance` rerun at 0cf9fff44, frozen sha256 0f368a3f…3381); rc2 rerun: **ok**, frozen sha256 unchanged, 103 entries | V:10187; section 8 |
| WF-3 | **pass** (orchestrator, section 8) | The 15 merged WPs each have a verifier PASS in their `status` notes and agents, with verifier agent ids distinct from the workers'. The merged D14 WPs (M1, N1, P1, E1, T2) have physics-reviewer PASS records: `status` agents.physics_reviewer and `$CRFLUX_OUT/<wp>/review/`. E1's review reached tier R1, not R2, because its brief carried verifier notes (status E1 physics_reviewer). The N1 and T2 reviews have no hep-review store records (status notes). **F1C:** verifier PASS and physics-review PASS at f25a18c9f, each with a "Rework 1 recheck" PASS at 1d8656650 (`$CRFLUX_OUT/f1c/verify-d8.md`, `physics-review-d8.md`, static R0 level, no hep-review store). The recheck of rework 1b (4f5a5cf18) is stated only in status. **F1Cb:** verifier PASS; physics review REWORK, then PASS on the rework 1 recheck at a418d6a73 (`$CRFLUX_OUT/f1cb/verify.md`, `physics-review.md`, R0 level). F1Cb's reviewer was added by the esc 52 decision; workflow.json `physics_review` stays false (dec). The F1C and F1Cb reviews were run "in parallel" with the verifiers (status notes); their agent ids are not in status `agents` (not recorded) |
| WF-4 | **pass** (orchestrator, section 8) | Post-merge static checks are recorded as passing for G1, E1, M1, P1, T1, T2, F1C and F1Cb (status notes; `$CRFLUX_OUT/merge-*/static.log`). F1C and F1Cb: static 32/0, and their impact tests all OK (`$CRFLUX_OUT/merge-f1c/`, `merge-f1cb/`; section 2). N1: static 31/32, with tmd-gaussian-lo timing out at 600 s and passing alone (status N1 note). The P1 merge was aborted on a code conflict, integration was left unchanged, and P1 went back as rework round 2 (status P1 note). For ENV, G2, G3, H1 and H2 the logs `$CRFLUX_OUT/merge-<wp>/static.log` exist; their outcome is not restated in `status` |
| WF-5 | **pass** (orchestrator, section 8) | Every verifier ran `workflow_check.py diff` (per-WP ALL-5 rows, below) |
| WF-6 | **not met in part**: the forced-failure test of the Validation section is **not run**. Judgment of the rest: limits exceeded only by maintainer decisions (orchestrator, section 8) | Limits exceeded by maintainer decision: P1 has 5 dispatches (esc 31, 38) and F1C 8 (dispatches 4–7: dec 2026-11-28, esc 47–50; dispatch 8: D10, esc 51). F1C's caps were raised by the maintainer: BIG 753 → 1100 → 1400, and F1C+F1Cb 2600 → 3000. No cap was exceeded (2896/3000; F1Cb 55/60). The code's cap guard still holds the card's caps; the raised caps were applied by hand (`verify-d8.md` finding 2). H2, M1 and P1 used 2 of 2 rework rounds; G1 used 3 of 3 dispatches; approver rejections were at most 2 per campaign |
| WF-7 | **not met** | The orchestrator asked the maintainer about esc 46 and the F1C questions (D10, esc 47–51) directly during the run. Maintainer answers given in the session were applied as dated addenda (esc 3, 6, 7, 8, 21, 24, 26, 30, 31, 32, 34, 36, 37, 38, 46, 47, 48, 49, 50, 51), and so was the standing instruction of 2026-11-27 (used for esc 52 and the F1C rework round). Yet dec D16 records no SSH key. No push or pull request is recorded |
| WF-8 | **not run** (no record of the synthetic resumption tests in `status`, `dec`, `esc` or VALIDATION) | — |
| WF-9 | **pass** (orchestrator, section 8) | N1 waited `waiting-capability` for net-data until esc 30 was answered (status N1 notes). The skipped and unavailable WPs now give "not reopened ... reopening is a CP1 decision", citing the scope of the D10 answer (esc 51; section 2). F1Cb was `blocked` on esc 52 and resumed after the decision (status F1Cb notes) |
| WF-10 | **pass** (orchestrator, section 8) | section 8 |
| WF-14 | **pass** (orchestrator, section 8) | No approved request of a WP other than ENV, F1C and F1Cb is recorded as a fit through USINE or DRAGON2: P1's runs are provider evaluations (V:10486); N1, T1 and T2 recorded 0 external-code runs (V:11928, V:12193, V:12304); E1 recorded 0 external-code runs (V:11890) |
| WF-15 | **pass** (orchestrator, section 8) | status |
| WF-11 | **pass, with notices** (orchestrator, section 8) | Login-node computations recorded as notices: the H2 4.0 GB covariance set was built with numpy on the login node (esc 18); T2 regenerated its calibration on the login node (V:12594). Neither ran external code |
| WF-12 | **pass, with notices** (orchestrator, section 8) | Campaigns that ended without a complete merge are listed in section 7. G1's full campaign manifest also holds c0000, which was never submitted, so its `merge` "cannot complete and was not run" (V:10710). ENV verifier: "no explicit per-kind subset-vs-single-process record" (esc 15). Subset-check files exist for E1 (`$CRFLUX_OUT/e1/e1-r9-merge-check.json`), N1, T1 and T2 (`<wp>/*subset-check.json`) |
| WF-13 | **pass, with a process exception** (orchestrator, section 8) | 94 submitted requests carry APPROVE: the 89 of the first report, each with a Slurm id in `status` agents.approvers, and F1Cb's 5 (F1Cb-r1-conformance-0.6.1-pilot, -r2-s1-pilot, -r2-s2-full, -r3-s3, -r4-s4; Slurm 8035956, 8036160, 8036178, 8036278, 8036356). For F1Cb, status agents.approvers holds only the agent ids; the Slurm ids are in `appr` and the status notes. F1Cb's approvers ran their own dry runs, which were not refused ("rerun after my dry run: still identical", `$CRFLUX_OUT/approvals/F1Cb-*.json`). F1Cb-r2-s2-full was a conditional approval, submitted after the S1 pilot met its condition (status F1Cb notes; `verify.md` item 6). Approval misses recorded: ENV-r4-usine-rerun-pilot (esc 6) and ENV-r3-build-usine-3 (esc 12). **From F1C dispatch 6 on**, 8 approvers could not run their own submit dry run, because the permission classifier refused it: F1C-r12-r16-QUAINT-Vc0-noise, -SLIM-it1, -QUAINT-Vc0-it1, -SLIM-trial11, -QUAINT-Vc0-trial11, -BIG-fisher, -SLIM-trial21 and -SLIM-fisher (status advisories). For F1C-r12-r17-QUAINT-Vc0-rs1-design the status advisory mentions a dry run but not the classifier. The orchestrator submitted these through `submit-approved.sh`, which checks the config hash and plan digest. The D15 exception is recorded in dec |

### 3.2 ENV

| Entry | Result | Evidence |
|---|---|---|
| ENV-1 | pass | V:10349 "Outcome"; `$CRFLUX_OUT/capabilities.json`; verifier PASS (status ENV note 2026-11-23). net-data was `partial` (iopscience 403) |
| ENV-2 | pass | V:10338, V:10342 (USINE Slurm 7866876; DRAGON2 Slurm 7870432); V:10349 |
| ENV-3 | pass | V:10339–10343: USINE 7/7 reruns at max relative difference 0.0 and 8/8 live; DRAGON2 5/5 live |

### 3.3 ALL-1 to ALL-7 per WP

For each WP, the cells below give the result and the VALIDATION section or verifier record.

| WP | ALL-1 | ALL-2 | ALL-3 | ALL-4 | ALL-5 | ALL-6 | ALL-7 |
|---|---|---|---|---|---|---|---|
| ENV | pass V:10331 | pass (verifier) | pass with base failure (packaging_scan on `decisions.md`, fixed on integration 28e260b5c) V:10349 | pass (verifier) | pass (verifier) | pass (verifier); V:10345 still names node hpa-wn09 (esc 41) | not recorded |
| G2 | pass V:10307 | pass V:10317 | pass after rework 1; base-identical packaging_scan and load timeouts V:10321–10326 | pass V:10318 | pass V:10319 | pass V:10327 | not recorded |
| G3 | pass V:10407 | pass V:10448 | pass after the 0.4.0 conformance record V:10473–10477 | pass V:10449 | pass V:10450 | pass V:10463; V:10440 and V:10470 still name nodes (esc 41) | not recorded |
| H1 | pass V:10197 | pass V:10294 | partly open: ams_optional not completed on the login node V:10299; verifier PASS | pass V:10295 | pass V:10296 | pass V:10297 | not recorded |
| H2 | pass V:10355 | pass (verifier) | pass static after rework 2 (one load timeout passes alone) V:10401 | pass V:10401 | pass V:10401 | pass (verifier) | not recorded |
| G1 | pass V:10684 | pass V:10722 | pass under §0.9 (load timeouts, copy race, esc 29) V:10726; status G1 note | pass V:10723 | pass V:10724 | pass after rework 1 (host name removed) V:10731 | orchestrator check (status G1 note) |
| P1 | pass V:10484 | pass (verifier) | pass except esc 29 and esc 33 (33 fixed at merge 4663373c0) V:10609–10620 | pass V:10610 | pass V:10608 | pass after rework (node names removed; status P1 verifier) | not recorded |
| M1 | pass V:12048 | pass V:12106 | pass (environmental or esc 29) V:12110; status M1 note | pass V:12107 | pass V:12108 | pass V:12113 | pass, orchestrator check (status M1 note) |
| N1 | pass V:11926 | pass (verifier) | pass except esc 29 V:12027–12043 | pass (verifier) | pass (verifier) | pass (verifier) | pass, orchestrator check (status N1 note) |
| E1 | pass V:11744 | pass V:11893 | pass except esc 29 V:11894–11901 | pass V:11893 | pass V:11893 | pass V:11902 | pass after the orchestrator appended the missing §0.8 fields (status E1 notes) |
| T1 | pass V:12191 | pass V:12294 | pass except esc 29 V:12288, V:12295 | pass V:12294 | pass V:12294 | pass V:12294 | not recorded |
| T2 | pass V:12587 | pass V:12587 | pass except esc 29 and one load timing test V:12588 | pass V:12587 | pass V:12587 | recorded pass V:12587, but V:12367 names host hpa-wn34 in CRFLUX-T2 | recorded "follows §0.8" V:12589 |
| F1C | pass V:10735–10743 (environment field) | pass (`verify-d8.md` F1C-5 and rework recheck) | partial: full `run_all_checks` only at dispatch 2, clean except esc 29 (`$CRFLUX_OUT/f1c/report.md` dispatch 2 return 4). At f25a18c9f the verifier ran the targeted modules (all OK) and post-merge static is 32/0 (`$CRFLUX_OUT/merge-f1c/static.log`); `check_relocation` on the final HEAD: not recorded | pass, `check_naming` (verifier); `workflow_check.py gaps`: not recorded | pass, `workflow_check.py diff` ok, 15 files in scope (verifier); `check_layering`: not recorded | not recorded; no new `hpa-wn` match in CRFLUX-F1C at HEAD (45 in VALIDATION.md, as before) | report saved in parts by the orchestrator through dispatch 7; dispatch 8 and rework sections in `$CRFLUX_OUT/f1c/report.md`; not otherwise recorded |
| F1Cb | pass V:12599–12604 (environment field and D9 base exception) | pass (`verify.md`, and rework recheck) | partial: `run_all_checks --part static` 32/0 (verifier); a full `run_all_checks` was not run on the login node (V:12798); `check_relocation`: not recorded; post-merge static 32/0 (`$CRFLUX_OUT/merge-f1cb/static.log`) | pass, `check_naming --base 005320e9a` (verifier); `workflow_check.py gaps`: not recorded | pass, `workflow_check.py diff` ok, 8 files in the widened scope (verifier); `check_layering`: not recorded | not recorded; no new `hpa-wn` match | not recorded |

For N2, P2, E2, V1 and R1–R4, the ALL entries are not-run: the WPs were skipped or unavailable.

### 3.4 Per-WP entries

| Entry | Result | Evidence |
|---|---|---|
| F1C-1 | pass (verifier) | cause B for all three families: smooth/white 1.246, 0.762, 1.925 (16-digit reading 1.25, 1.23, 2.71, all < 3); 194 ≤ 200 runs. Rules V:10773–10783, V:10814–10827; table V:10836–10842 (`$CRFLUX_OUT/f1c/verify-d8.md`) |
| F1C-2 | pass (verifier) | every value read rounds to the 6-digit table, or the read fails (`usine_to_prediction.py` 166–189, `F1CMacroReading`); σ_noise,16 2.741e-4 / 2.578e-5 / 5.067e-7, ratios to K1 12.6 / 186 / 13500. V:10760–10772, V:10836–10840 (`verify-d8.md`) |
| F1C-3 | pass (verifier) | the synthetic test accepts the whitened verdict 20 of 20 and fails the axis verdict at least 10 of 20; the `test_propagation_fit*` modules pass unchanged (127 tests). V:10784–10792 (`verify-d8.md`) |
| F1C-4 | **fail (decision, D10 / esc 51)** for QUAINT-Vc0; met for BIG and SLIM (verifier). BIG: iteration 3, EDM 1.86e-7 ≤ 1e-5, δ 0.50407, K10 0.28141 (in the 8 judged coordinates, V_A held; F1C-R18a item 3). SLIM: iteration 3, EDM 6.53e-6 ≤ 2.27e-5, δ 0.51521, K10 0.28930. Both reproduced bit for bit by record-mode replay. QUAINT-Vc0: 3 stencils (EDM 3.49e-4), then the F1C-R17 round fails (Mahalanobis 0.13600, EDM 9.2476e-3), recomputed by the verifier | `verify-d8.md`; V:11423–11468, V:11488–11503, V:11519–11577, V:11585–11596; dec D10 addendum |
| F1C-5 | pass (verifier) | `workflow_check.py acceptance` ok, 103 entries, none added; r3's `acceptance.json` unchanged (sha256 f950d0f2…8a91) (`verify-d8.md`) |
| F1C-6 | pass (verifier), against the caps as the maintainer raised them | counted from the campaign records: 2841 ≤ 3000; BIG 1265 ≤ 1400, SLIM 659 ≤ 753, QUAINT-Vc0 717 ≤ 753; no cap crossed before it was raised; forced-failure test `F1COutcome::test_forced_failure_reaches_blocked` passes. It asserts the card's caps (`verify-d8.md` finding 2; V:11639–11642) |
| F1C-7 | **pass** (verifier, under the as-written reading (A)); physics review PASS after rework 1 | The record exists, follows F1Cb-R1, and was made within 55 of 60 runs after F1C and H1 merged. **Reading (A)**, literal: the change of −2 ln L and δ_below is recorded, so F1C-7 is met. **Reading (B)**, "the change between the two minima": the AMS arm is not at a minimum (EDM 7.9e-4 > 1e-5), so F1C-7 is not met. The verifier judges (A) to be the reading as written. The record covers C and O only, with N on HEAO-3, "as interpreted by escalation 52" (V:12800); the physics reviewer leaves "whether that meets the criterion as written" to the verifier and the maintainer. Values: |Δ(−2 ln L)| ≲ 3e-3 after refit, sign not resolved; Δδ_below +2.03e-3 and Δδ −5.9e-4, uncertain by a few 1e-3, small against the Fisher σ 0.145 and 0.038 (section 2.2) | `$CRFLUX_OUT/f1cb/verify.md`; `physics-review.md`; V:12766–12802, V:12804–12847 |
| G1-1 | pass | V:10716 (max 3.36e-6, 2.29e-6, 5.18e-6 against 1e-3) |
| G1-2 | pass | V:10717 |
| G1-3 | pass | V:10718 |
| G2-1 | pass | V:10311; `$CRFLUX_OUT/g2/report.md` line 10 |
| G2-2 | pass | V:10313 |
| G3-1 | pass | V:10435 |
| G3-2 | pass | V:10436 |
| G3-3 | pass | V:10437 |
| G3-4 | pass | V:10438 |
| G3-5 | pass: offline and live (V:10439–10440). Spline path: "not checkable in G3" (V:10441) and handed to T1 (esc 20). No verifier record exists; the **orchestrator ran it at RC** (orchestrator check, not a verifier check): all 18 refused labels of `tests/adapters/fixtures/cr_propagation/g3/period-labels.json` are refused by `core.provider.periods.period_label_problem`, which `modulation_series_fit.Series` calls for every period on every load, and all admitted labels are admitted | V:10439–10441; esc 20; orchestrator RC check (coordinator message 2026-11-28; no log path recorded in this draft) |
| G3-6 | pass | V:10442 |
| H1-1 | pass | V:10288 |
| H1-2 | pass | V:10289 |
| H1-3 | pass | V:10290 |
| H1-4 | pass (independent check). V:10291 still reads "not run (awaiting independent check)"; esc 11 lists that stale line | status H1 note 2026-11-22: 1,740 cells, 0 differences (`$CRFLUX_OUT/h1/h1-4-check/result.json`); it covers no PAMELA values |
| H1-5 | pass (PAMELA record without values) | V:10292; esc 7 |
| H1-6 | pass | V:10293 |
| H2-1 | pass (after rework round 2) | V:10363, V:10381–10397 |
| H2-2 | pass | V:10361 (committed 82e7b0096 before any fit) |
| H2-3 | pass | V:10365 |
| M1-1 | pass | V:12096 |
| M1-2 | pass | V:12097 |
| M1-3 | pass | V:12098 |
| M1-4 | pass | V:12099 |
| M1-5 | pass | V:12100 |
| M1-6 | pass | V:12101 |
| M1-7 | pass | V:12102 |
| N1-1 | pass | V:12010 |
| N1-2 | **fail (decision, esc 36)** | V:12011–12015; cause corrected after the physics review (dec addendum "orchestrator correction to the escalation-36 addendum") |
| N1-3 | pass | V:12016 |
| N1-4 | pass | V:11949, V:11954 (independent check of 30 of 248 cells, 0 differences) |
| N2-1 to N2-6 | not-run (N2 skipped) | status N2 |
| P1-1 | pass, conditional: the fourth K18 II-B entry (linear R) passes 562/562 but is not blind (esc 38). The physics reviewer counts it under conditions F1(a)–(d), and W17 counts with a post-hoc attribution (F2). The three earlier K18 entries stand as failures | V:10607, V:10624–10629; status P1 physics_reviewer |
| P1-2 | pass | V:10550 |
| P1-3 | pass | V:10506 |
| P1-4 | pass for W17 (with F2) and for the fourth K18 entry; the K18 entries 1–3 fail | V:10500, V:10501, V:10566, V:10584, V:10607, V:10629 |
| P1-5 | pass | V:10499 (nuisance lists); F5 V:10637 |
| P1-6 | pass | V:10493 |
| P1-7 | pass by the run-count branch (no energy basis built) | V:10508 |
| P2-1 to P2-6 | not-run (P2 skipped) | status P2 |
| E1-1 | pass (Z 3.29 pre-registered primary, interval [3.29, 3.59]; contour 2.05 or 3.63 by reading) | V:11903; table V:11872–11878 |
| E1-2 | pass | V:11903 |
| E1-3 | pass | V:11844, V:11903 |
| E2-1, E2-2 | not-run (E2 skipped) | status E2 |
| T1-1 | **fail (decision, esc 45)**: KS clause; the bias clause passes in all four τ sets | V:12266, V:12292 |
| T1-2 | pass | V:12213, V:12293 |
| T1-3 | pass | V:12216, V:12273 |
| T1-4 | pass | V:12216 |
| T1-5 | pass | V:12214 |
| T1-6 | pass | V:12215 |
| T2-1 | pass | V:12582 |
| T2-2 | **fail (decision, esc 46)** on observed p/p̄; the synthetic supplement is SUPPLEMENTARY, not the verdict | V:12583 |
| T2-3 | pass on the tool side only; no hysteresis value exists for observed data | V:12584 |
| T2-4 | pass | V:12585 |
| T2-5 | pass | V:12586 |
| R-1 to R-4 (R1, R2, R3, R4) | not-run (tracks unavailable) | status R1–R4 |
| V1-1 | not-run (V1 skipped). F1C-7, its prerequisite, is now recorded; V1 was not reopened (CP1) | status V1 |

Counts over the 103 entries, from the tables above. The 15 WF entries are left out of these counts because RC's results are pending:
- ENV: 3 pass.
- Per-WP entries outside WF, ENV and ALL (78 entries): 55 pass (P1-1 conditional, T2-3 tool side only, F1C-7 under reading (A)), 0 fail, 4 fail under a decision (N1-2, T1-1, T2-2, F1C-4), and 19 not-run because their WP was skipped or unavailable (N2 ×6, P2 ×6, E2 ×2, R ×4, V1-1). 55 + 4 + 19 = 78. Against the first report, F1C-4 moved from fail to fail under a decision (D10), and F1C-7 moved from not-run to pass. F1C-1, -2, -3, -5 and -6 are now verifier-confirmed.
- ALL-1 to ALL-7 (7 entries) are judged per WP, as in the matrix in section 3.3: not-run for the 8 skipped or unavailable WPs. In all: 15 WF + 3 ENV + 7 ALL + 78 = 103.

## 4. Escalations

Handling: "maintainer" = a maintainer answer recorded as a dec addendum; "standing" = applied by the orchestrator under the maintainer's standing instruction of 2026-11-27 ("auto continue with your recommandation", dec); "notice" = sets no state; "open" = still open at RC. The "open" marks follow the last column of `escalations.md`; where a merge since changed the facts, the row says so.

| # | WP | Type | Handling | Decision reference |
|---|---|---|---|---|
| 1 | P2 | rule-conflict | open (notice) | CP1: `emulator-pbar` entry in adapter.json or outside it |
| 2 | all | rule-conflict | open (notice) | CP1: ratify `.gitattributes` in `common_files` |
| 3 | ENV | consent | maintainer, 2026-11-22 22:52Z | dec addendum (GSL, CFITSIO, libtool under sw/) |
| 4 | ENV | blocked (notice) | notice; the retries succeeded | reported at CP1 |
| 5 | ENV | blocked (notice) | notice | reported at CP1 |
| 6 | ENV | consent | maintainer, 2026-11-22 22:56Z, "(B) with links" | dec addendum; the stray `qi_*.dat` stays in the prefix as evidence until CP1 |
| 7 | H1 | consent | maintainer, 2026-11-22 22:56Z; the fetch hit a bot check | dec addendum; the PAMELA input for R2 is a CP1 notice |
| 8 | H1 | rule-conflict | maintainer, 2026-11-22 22:56Z | dec addendum; the recurrence is a CP1 notice |
| 9 | H1 | rule-conflict | open (notice) | CP1: ams-02 profile 2.2.0 → 2.3.0 with `profiles/registry.json` |
| 10 | H1 → R2 | notice | open (notice) | 17-bin AMS/PAMELA ratio, for R2 and P2 |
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
| 22 | F1C | rule-conflict (notice) | resolved 2026-11-29 in `escalations.md`. F1C merged and the page now quotes 4.2e-5 (`cosmic-ray-propagation.md` line 225; F1C physics review finding 15). Its r3 F1 paragraph is outdated (V:11643–11646) | CP1: docs pass |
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
| 51 | F1C | blocked | pre-declared outcome of the esc 50 answer: blocked, F1C-4 failed for QUAINT-Vc0; then **maintainer, 2026-11-28, at CP1: D10 "Gate F on BIG+SLIM"** (F1C dispatch 8, 0 runs; then F1Cb; F1C and F1Cb only) | dec addendum "D10 answered at CP1 for escalation 51"; CP1: whether N2, P2, E2, V1 and R1–R4 reopen; the default-grid notice of esc 49 stays open |
| 52 | F1Cb | rule-conflict | standing (2026-11-28): files widened to the provider, translator, adapter.json and their tests; N kept on HEAO-3; physics review added; F1Cb dispatch 2 | dec addendum "escalation 52 (F1Cb rule-conflict)" |

Escalations still open for CP1:
- **D10 / esc 51 is answered** (Gate F on BIG+SLIM). What remains for CP1 is the scope: N2, P2, E2, V1 and R1–R4 stay ended because the answer covered F1C and F1Cb only (dec D10 item (4)). The default-grid notice of esc 49 is also open.
- The rows marked "open": 1, 2, 9, 10, 11, 14, 15, 16, 17, 18, 20, 27, 29, 39, 40, 41, 43, 44.
- The CP1 questions left by answered rows:
  - 6: the stray cache file;
  - 7: the PAMELA route;
  - 8: the recurrence;
  - 12, 13 and 23: the approval misses and the `exclude` field;
  - 28: the adapter hygiene note;
  - 36, 45 and 46: the criteria and the supplement.

## 5. Fallbacks used

- **D10 propagation (F1C blocked, esc 21 → 37 → 47 → 51).** History:
  - first applied on 2026-11-23 after esc 21, and undone on 2026-11-26 when esc 21 was answered;
  - applied again on 2026-11-27 (esc 37), and undone on 2026-11-28 when the maintainer answered D10;
  - applied again after esc 47, and held through dispatches 4–7;
  - applied again after esc 51;
  - undone for F1Cb only when D10 was answered at CP1 (status F1Cb notes, "returned to pending: D10 answered").

  N2, P2 and E2 stay `skipped`, and R1–R4 `unavailable`. Their reasons no longer cite a block: they were "not reopened" under the scope of the D10 answer (status). During dispatch 4 the dependents stayed ended (dec). Provider-mode runs stay refused by approval item 8 and by T1's closed-gate fixture (V:12215).
- **V1 card fallback.** V1 is `skipped` because no R track merged with a pass. F1C-7, which V1 also needs, is now recorded (status V1).
- **F1Cb, esc 52.** The worker stopped under §0.9 (code outside its files); the orchestrator applied its recommendation under the standing instruction. N stayed on HEAO-3, which F1C-7's record discloses as a limit (V:12643, V:12785).
- **ENV propagation of 2026-11-22 (esc 6).** ENV was blocked, so F1C, G3 and their dependants were ended by propagation. All returned to `pending` when esc 6 was answered on 2026-11-22 at 22:56Z (status notes "returned to pending").
- **H1 fallback (dispatch table).** The PAMELA record has no values (esc 7), and the items it could not transcribe are listed in `unresolved_inputs` per downstream WP (V:10301).
- **P1 fallbacks.** No DRAGON2 fallback was needed: USINE has an antinucleus module (V:10504). P1-7 took the run-count branch, with no energy basis (V:10508), so P2 would take its fallback branch if reopened.
- **N1.** The card fallback (data unobtainable) was **not** used: the Voyager data were obtained (V:12015). N1-2 failed under esc 36, not as an allowed failure.
- **N2-6 allowed failure:** not applicable (N2 skipped).
- **E2 / D11:** not used. `env-dragon2` is present (V:10349), and E2 was skipped by D10 propagation instead; it was not reopened under the D10 answer's scope.

## 6. Open issues and CP1 notices

Every escalation number below was checked against `escalations.md`.

**Decisions for CP1**
- **Reopening the dependents.** D10 was answered (Gate F on BIG+SLIM), and F1C and F1Cb are merged. N2, P2, E2, V1 and R1–R4 stay ended because the maintainer asked only for "F1C+F1Cb" (dec D10 item (4)). Whether they reopen now that Gate F is open is for CP1. V1 needs F1C-7, which is now recorded (pass under reading (A), section 3.4). Any dependent that uses the declared default inherits its caveat: QUAINT-Vc0 is not converged on F1C's authority, and later fits must be judged one by one because of the residual φ structure (F1C-R18, F1C-R18a item 2).
- **F1C-7 reading.** The verifier judged F1C-7 met under the as-written reading (A); under reading (B) it is not met. The record covers C and O only, with N on HEAO-3 (esc 52). Confirm the reading before V1 relies on it.
- **Default-grid notice (esc 49).** The default 20-per-decade energy grid is under-resolved at the verdict's level. Every merged result from USINE at the default grid needs a grid-convergence check, for example P1's provider evaluations at usine 0.5.0.
- **Approver dry runs refused by the permission classifier** (from F1C dispatch 6 on; section 3.1, WF-13). Ratify the orchestrator's `submit-approved.sh` route, or require approver dry runs. F1Cb's 5 approvers ran their own dry runs, and none was refused (`$CRFLUX_OUT/approvals/F1Cb-*.json`).
- F1C's disclosures (section 2.1). F1C is now verified and physics-reviewed (PASS, with rework 1 and 1b).
- **F1C physics review, item 7: conformance at the raised numerics.** The 0.6.0 gate ran at the default numerics. The 0.6.1 gate used the same conformance kind and gave the same 4.1681e-5; its numerics are not recorded. The gate does not exercise NBins 307, the 17-digit ParVals and XS table, the tighter EPS values or the moved range, and at 1e-3 they cannot see φ structure of about 1e-5 in flux. A rerun with the raised numerics declared costs 2 USINE runs (`physics-review-d8.md` finding 7; F1C-R18a item 9, V:11723–11727). (The review's text says "with the default numerics declared" in its last sentence; R18a and the dec addendum read it as the raised numerics.)
- **F1C-R18a open items** (V:11722–11734):
  - the source-normalisation warning: USINE warns in 1231 of 1252 raised-numerics runs (final error ≤ 5.6e-12) and the provider counts such a run as ok without a record. Parse and bound it in the provider, or declare EPS_NORMDATA 1e-11, before a later WP relies on the default. F1Cb saw the warning in every one of its 53 fit runs (ε ≤ 1.67e-12, negligible; V:12778–12780);
  - the cap guard: `f1c_campaign.py` `CAPS` holds the card's caps (2600, 753, 200, 3); the raised caps were applied by hand;
  - validation on B/C only: antiproton and tertiary channels depend more on the EPS values and the grid, and USINE's doc asks for NBins = 2^j + 1 for its antinuclear doubling-step check, which 307 is not.
- **F1Cb open items** (rework item 7, V:12844–12846):
  - the substring guard checks rows against other groups' experiments, not against the experiment names in USINE's shipped data file ("AMS02", for example, would match shipped AMS02 entries);
  - the 0.6.1 conformance gate does not cover the rows path.
- **F1Cb physics notes a–c** (`physics-review.md`, rework 1 recheck):
  - a. the Δ(−2 ln L) table row still shows "+2.017e-3 ± 1.8e-5 ± 8.8e-4" and the narrow quadratic interval; add "(upper bound; see rework 1 item 3)" when the record is next touched;
  - b. "after a refit the effect is expected to be much smaller than 0.9" rests on one analogy and is labelled "not measured"; do not quote it without that label;
  - c. the CHANGELOG line does not carry the `observed, unvalidated` status of H1's C and O records (optional).
- **Esc 49 risk, per the F1C physics reviewer** (`physics-review-d8.md` finding 14). On merged default-grid USINE results:
  - absolute χ², p-values and family or model Δχ² with thresholds of order 1 shift by 0.3–0.7;
  - gradients, Hessians, Fisher σ's and verdicts along modulation parameters carry piecewise-smooth structure of about 1.6e-3 in −2 ln L. This matters most for fits with many φ parameters: per-period or per-rotation φ in **T1, T2 and N1**. T1-1's correlated per-period pulls should be rechecked for a numerical component before they are attributed to physics alone;
  - fitted values are biased at the sub-σ level;
  - antiproton (**P1**) and tertiary channels depend more on the EPS values and the grid.
- D12: v1 entry. V1 was skipped, so no capability-map rows or routing cases were prepared.
- The criterion questions:
  - N1-2: a better-posed criterion (esc 36 and its corrected addendum).
  - T1-1: a correlation-aware criterion, the KS of the mean pulls whitened by their toy covariance, or per-period pull widths plus a test of the common offset (esc 45; `$CRFLUX_OUT/t1/report.md` line 159).
  - T2-2: how the synthetic supplement counts (esc 46).
- P1-1 (esc 38): confirm that the non-blind fourth K18 entry counts as the second benchmarked set, under the reviewer's conditions F1(a)–(d) (V:10624–10628).

**Versions to set at CP1**
- Contracts `CV-G3`, planned 3.29.0, shared by M1. `CONTRACTS_VERSION` is still 3.28.0 at c00f1a139 (`contracts/__init__.py:2`; V:10421; CHANGELOG g3 and m1 entries).
- `CORE_VERSION` is 1.17.0 on integration (`core/__init__.py:2`, G3 minor; V:10416). `origin/main` cd4827533 has 1.16.0.
- Plugin version 0.70.0 (`.claude-plugin/plugin.json`), unchanged from main.
- Provider `usine` is **0.6.1** on integration (`adapters/cr-propagation/adapter.json`): G3 0.4.0, P1 0.5.0, F1C 0.6.0 (raised numerics in the cache key), F1Cb 0.6.1 (normalisation rows). Conformance passed at 0.6.0 and at 0.6.1, both 4.1681e-5 over 390 nodes (Slurm 8024494, 8035956; adapter.json). The 0.6.0 gate ran at the default numerics (F1C-R18a item 9); for 0.6.1 this is not recorded. Esc 25 is still marked open.
- Closed-form `cr-secondary-ratio` provider version 0.1.0 is unchanged although its output changed (esc 17).
- ams-02 profile 2.2.0 → 2.3.0 needs `profiles/registry.json` (esc 9).
- `theory:cr-positron-phenomenology` 0.1.0 is not registered (esc 27).

**Escalation notices**
- 22: `cosmic-ray-propagation.md` now quotes 4.2e-5, which matches the 0.6.0 and 0.6.1 gates. Its "Fit to real data: partial reproduction only" paragraph still describes r3 F1 before Gate F; F1C-R18 left it "for a later docs pass" (V:11643–11646). The docs pass is a CP1 item.
- 25: provider `usine` numbering (now 0.6.1).
- 27: profile registry.
- 29: `test_provider_g3` fails without the AMS profile, identically on the base.
- 39: `run_all_checks.py` cannot be sharded through a bundle.
- 40: the Voyager normalization correlation across segments and elements.
- 41: node names in VALIDATION. The escalation counts 44. At c00f1a139 VALIDATION.md still has 45 `hpa-wn` matches, 4 of them inside CRFLUX sections: V:10345 (ENV), V:10440 and V:10470 (G3), and V:12367 (T2, merged after esc 41). CRFLUX-F1C and CRFLUX-F1CB add none.
- 43: no machine-readable Gate F declaration; T1 defines `crflux-gate-f/1`. Gate F is now open by D10, but neither F1C nor F1Cb wrote such a declaration: outside T1's test fixture, the repository mentions `crflux-gate-f/1` only in T1's tool, CHANGELOG, VALIDATION and these documents. So `modulation_series_fit.py` provider mode, which needs one, still refuses.
- 44: the p̄ grid starts at 0.05 GeV, below the XS_ANTINUC tables.
- Also open: 1, 2, 9, 10, 11, 14, 15, 16, 17, 18, 20 (section 4).

**T2 notices** (`$CRFLUX_OUT/t2/report.md` lines 64–68 and 113; V:12357, V:12596)
- `t_half_days` and `transition_days` have no canonical-table row.
- The family fit has no lepton LIS: the N1 spline has no lepton species, so e⁺/e⁻ enter only through the C90 ratio fit and the gate.
- How the supplement counts (esc 46).
- The per-bin stage-1 C90 option is still needed before R4. The current stage 1 fits one common Δt jointly, a recorded departure from C90 (V:12333).
- The logistic start-scan fix (the two-era point as a logistic start) is future work.
- The C90 closure is synthetic, and R4 is unavailable.
- T2-3: no hysteresis value exists for observed data, because every observed fit is at a bound (V:12584).

**Physics-review notes for CP1, from status**
- M1: the fit configuration accepts any B > 0, while the tool refuses B outside 0.5–50 nT (recheck note R1).
- N1: the R2 record is pending ingestion into the hep-review store, because the default store on NFS was refused.
- E1: an optional wording item is left ("likely come from"); the review tier is R1, not R2.
- T2: "tier R2 target, no hep-review store records".
- F1C and F1Cb: static R0-level reviews; nothing was written to a hep-review store (`physics-review-d8.md`, `physics-review.md` headers).

**P1 items for P2 if it reopens**
- F4: the Winkler 2017 set and the K18 nuisance shifts cannot be propagated through USINE without USINE-format tables (V:10643).
- F7: the live test is not a physics check of the propagated p̄ (V:10658).
- F10: the approximations to carry into P2 (V:10652–10656).
- Esc 44.

**Other records**
- ENV final report: no node exclusion in the batch adapter; sacct MaxRSS misses short jobs; ROOT MathMore and FITSIO are unresolved on the nodes (`$CRFLUX_OUT/env/report.md` line 151; esc 14).
- H2: the AMS-specific set sits in a core skill's assets (`$CRFLUX_OUT/h2/report.md` line 9; esc 18).
- G3: the CV-G3 number is set at CP1, and the closed-form version and example are unchanged (`$CRFLUX_OUT/g3/report.md` lines 14 and 17; esc 17).
- H1: the profile bump needs `profiles/registry.json` (`$CRFLUX_OUT/h1/report.md` line 14; esc 9).
- The stray `sw/usine-V3.5/inputs/qi_CST_nofreepars_Rmax20.000kpc_Nr1000.dat` stays until CP1 (esc 6; V:10345).
- ENV `runs_used` 10 counts 9 USINE runs and the 1 DRAGON2 live pilot (status commit 1cc964924), but not the runs of the full live-dragon2-edr2 campaign (Slurm 7872927). This is a CP1 notice.
- F1C merged at ef5c819e8 (branch HEAD 4f5a5cf18) and F1Cb at 0d8194d0c (branch HEAD a418d6a73). F1Cb's run worktrees crflux-f1cb-run1 to run4 "can be removed after merge" (`$CRFLUX_OUT/f1cb/report.md`, dispatch 6); whether they were removed is not recorded.
- Q10 (compute budget beyond F1C and P2) is open, with D7's default in force (plan, Open Questions).

## 7. Run counts against D7 and D16

**External-code runs** (USINE or DRAGON2 invocations; status `runs_used`, `totals.external_runs`)

| WP | Runs used | Cap / ceiling | Record |
|---|---|---|---|
| F1C | 2841 | 3000 shared with F1Cb (D7; raised from 2600 by the maintainer, esc 49). By family: BIG 1265/1400 (cap 753 → 1100 → 1400), SLIM 659/753, QUAINT-Vc0 717/753 | status `totals.external_runs["F1C+F1Cb"]` and `external_runs_cap_F1C+F1Cb`; esc 51 |
| F1Cb | 55 (S0 2, S1 1, S2 18, S3 17, S4 17; all on attempt 1) | card cap 60; shares F1C's 3000 | status F1Cb `runs_used`; V:12759; `verify.md` item 5 |
| **F1C + F1Cb** | **2896** | 3000; 104 left | status `totals.external_runs["F1C+F1Cb"]` |
| P2 + R2 | 0 | 5000 provisional (D7) | status `totals.external_runs["P2+R2"]` |
| ENV | 10 (9 USINE runs plus 1 DRAGON2 live pilot, status commit 1cc964924) | ceiling 1000 | status ENV `runs_used`. The full live-dragon2-edr2 campaign's runs (Slurm 7872927, 4 chunks) are not counted: **CP1 notice** |
| G3 | 5 | derived 64, ceiling 1000 | status; V:10478 |
| G1 | 6 | derived 12, ceiling 1000 | status; V:10710 |
| P1 | 18 | derived 32, ceiling 1000 | status; V:10562, V:10621 |
| G2, H1, H2, M1, N1, E1, T1, T2 | 0 | ceiling 1000 | status; V:10353 (H2), V:12050 (M1), V:11928 (N1), V:11890 (E1), V:12193 (T1), V:12304 (T2) |
| **Sum of `runs_used`** | **2935** | — | sum of the status fields (2841 + 55 + 10 + 5 + 6 + 18) |

No WP exceeded its D7 ceiling, and no `budget` escalation was raised (esc 1–52 contain none).

**Core-hours** (campaigns without external code are bounded by core-hours, §0.13)

| WP | Core-hours | Record |
|---|---|---|
| E1 | about 216.3: e1-toys-full 169.6 (all chunks TIMEOUT), pilots 0.24, e1-toys-full3 46.5. The bound E1 used is 1000 core-hours | V:11890; esc 28 |
| T2 | about 75 (supplement toys 74.5; pilots and C90 closure about 0.5) | V:12591; status `totals.note_t2` |
| T1 | about 3.6 (full closure 3.55) | V:12254, V:12296 |
| N1 | 0.16 (full closure), plus a 13 s pilot | V:11998; status N1 approvers |
| F1C | dispatches 4–6: 6.5 core-hours (sacct CPUTimeRAW over 17 arrays through 8029063); others not recorded per WP | status `totals.note_f1c_d4_d6` |
| F1Cb | 0.38 (sacct CPUTimeRAW 1354 s over its 5 arrays, 54 jobs) | status `totals.note_f1cb` |
| ENV, G1, G3, P1 | not recorded per WP | — |
| **Total** | **317.7** | status `totals.core_hours`. It includes F1Cb's 0.38 (`totals.note_f1cb`), T2's 74.5 and F1C's 6.5 + 13.4 = 19.9 for dispatches 4–7 (sacct CPU time over every F1C array of those dispatches; status `totals.note_f1c_d4_d6`, `note_f1c_d6_d7`) |

**D16 totals:** 2778 jobs submitted (2724 at the first report, plus F1Cb's 54 chunks: 1 + 1 + 18 + 17 + 17), against `limits.max_total_jobs` 20000 (status `totals.jobs_submitted`; dec D16); 317.7 core-hours, against `limits.max_core_hours` 50000; throttle 500 for the whole run (dec D16 addendum). No reservation is open (status `totals.reservations` []).

**Slurm jobs per WP** (submitted requests in status agents.approvers and, for F1Cb, `appr`; 94 submissions; `appr` holds more request rows, the rest rejected, withdrawn or held)

| WP | Slurm jobs | Outcome notes (status) |
|---|---|---|
| ENV (23) | 7866744, 7866746, 7866748, 7866815, 7866817, 7866819, 7866876, 7866917, 7867000, 7868197, 7868210, 7868216, 7868211, 7868396, 7868408, 7868418, 7868439, 7868780, 7868784, 7868788, 7870432, 7871971, 7872927 | ended unmerged: 7866744/6/8 (module load), 7867000, 7868396, 7868418 (signal 53 on hpa-wn09). 7868788: the chunk finished but the build failed at configure. 7866817 and 7866819: dependency preflight |
| F1C (37) | 7887982, 7887807, 7892419, 7894818, 7895895, 7901321, 7977662, 7977609, 7987470, 7988250, 8023057, 8023058, 8023182, 8023346, 8023544, 8024494, 8024598, 8024652, 8024612, 8024664, 8027935, 8027980, 8027969, 8028119, 8028248, 8028100, 8029063, 8029301, 8029201, 8029767, 8029648, 8029527, 8030029, 8030161, 8030049, 8033137, 8033121 | all complete, attempt 1 (status F1C approvers) |
| G3 (2) | 7888125, 7911143 | complete |
| G1 (3) | 7914507, 7915681, 7916276 | 7914507 failed (signal 53 on hpa-wn05, not reset). The 7916276 campaign was not merged as a whole (V:10710) |
| P1 (4) | 7916306, 7916347, 7916737, 7916855 | 7916347 and 7916737: the chunk finished but the live test failed |
| E1 (6) | 7916458, 7916455, 7916420, 7916744, 7977040, 7977293 | 7916744: all 499 chunks TIMEOUT, no outputs, not reset (esc 28) |
| N1 (2) | 7987841, 7988038 | complete |
| T1 (3) | 8003348, 8004306, 8004387 | complete |
| T2 (9) | 8005838, 8005849, 8005936, 8005956, 8005944, 8006161, 8007088, 8008557, 8009796 | 8005838 and 8005849: output unusable (stdout truncation). 8005944: no usable fit (bound handling) |
| F1Cb (5) | 8035956, 8036160, 8036178, 8036278, 8036356 | all complete, attempt 1 (status F1Cb notes; `appr`) |
| G2, H1, H2, M1 | none | — |

## 8. RC checks

**rc2 (reopened RC, at a9fda48a3).** The §0.11 checks ran in `$CRFLUX_OUT/rc2/` at the commit in `rc2/commit.txt`, a9fda48a3 (status RC notes; orchestrator). Later integration commits touch only status.json. `origin/main` cd4827533 was already merged at c60532864, so no new merge is needed (orchestrator).
- `git fetch origin main`: `origin/main` is still cd4827533, already an ancestor of integration; nothing to merge.
- `python3 tools/check_naming.py`: **pass** (`$CRFLUX_OUT/rc2/check_naming.log`).
- `workflow_check.py dag` (WF-1): **ok**, 24 WPs, 10 capabilities. `acceptance` (WF-2): **ok**, frozen sha256 0f368a3f…3381, 103 entries.
- `python3 tools/run_all_checks.py --out "$CRFLUX_OUT/rc2/checks"`: 32 pass, 2 fail (`$CRFLUX_OUT/rc2/checks/check-run-2026-11-29T023806Z.json`). `unittest`: 11104 run, 1 failure (`test_t04_evaluation_tasks` TimedOutIsIncomplete, a 1 s deadline), 698 modules, none failed to finish. `ams_optional`: 3 failures (below).
- `python3 tools/check_relocation.py --out "$CRFLUX_OUT/rc2/reloc"`: 32 pass, 1 fail, 1 skip (codex-plugin-load). The relocated `unittest` ran 11104 tests with **0 failures**; the one failure is `ams_optional`, only `test_provider_g3` PeriodGrammar (esc 29) (`$CRFLUX_OUT/rc2/reloc/relocation-20261129T025404Z.json`).
- **Failures rerun alone** (`$CRFLUX_OUT/rc2/reruns/`): `test_t04_evaluation_tasks` OK (12 s), `test_t12_partition` 40 OK (8 s), `test_control_layer_c2` OK (61 s). All three are timing tests that failed under login-node load, as at the first RC. None is in a file F1C or F1Cb changed.
- `ams_optional`: `test_provider_g3` PeriodGrammar `test_labels_in_use_are_admitted` (esc 29, the base-identical defect without the AMS profile), plus `test_t12_partition` k7_resubmission and `test_control_layer_c2` lease takeover, which pass alone.
- WF-10: **pass**. Every failure passes alone, except esc 29, which is recorded as failing identically on base 5073436ed (esc 29). Its behaviour on `main` cd4827533 was not rerun separately.
- Judgments of WF-3 to WF-15 (orchestrator, from the records in section 3.1): WF-3 **pass** (every merged WP has a verifier PASS; every D14 WP plus F1Cb has a physics PASS; review tiers as noted). WF-4 **pass** (post-merge checks recorded for every merge; the P1 merge abort was reverted correctly; N1's one timeout passed alone). WF-5 **pass**. WF-6 **not met in part** (the workflow forced-failure test was not run; limits were exceeded only by maintainer decisions). WF-7 **not met**. WF-8 **not run**. WF-9 **pass**. WF-11 **pass, with notices** (esc 18, T2 calibration; no external code on the login node). WF-12 **pass, with notices** (G1's unsubmitted chunk, esc 15). WF-13 **pass, with a process exception** (8 F1C approvers' own dry runs refused by the classifier, submitted through `submit-approved.sh`; CP1 ratifies). WF-14 **pass** (no request outside ENV, F1C and F1Cb ran a fit through USINE or DRAGON2). WF-15 **pass**.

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

1. V:10291 still reads H1-4 "not run", while the status H1 note records the independent check as PASS (1,740 cells, 0 differences). VALIDATION is a WP file; it was not edited at RC.
2. CRFLUX-T2 records ALL-6 as passed (V:12587), but V:12367 names compute node hpa-wn34. T2's verifier judged node names in run records allowed (WF-11; 44 such entries on the base).
3. ENV `runs_used` (10 = 9 USINE + 1 DRAGON2 live pilot) leaves out the runs of the full live-dragon2-edr2 campaign.
4. Resolved: `totals.core_hours` 317.3 counts every F1C array of dispatches 4–7 (6.5 + 13.4 core-h, sacct CPU time).
5. The approver of F1C-r12-r17-QUAINT-Vc0-rs1-design did not attempt its own submit dry run (not a classifier refusal); the 8 classifier cases are listed in WF-13.
6. Resolved: F1C returned DONE at f25a18c9f and was verified there (targeted modules all OK, `workflow_check.py diff` ok), and its merge passed static 32/0 and the impact tests. A full `run_all_checks` of the merged code is part of rc2 (section 8). F1C's last full branch run is still the one of dispatch 2 (3a37bb2f6).
7. Resolved: `totals.core_hours` now includes F1Cb's 0.38 core-h (317.7; `totals.note_f1cb`).
8. The F1C rework 1b recheck (4f5a5cf18) is stated as PASS only in the status F1C note. `verify-d8.md` and `physics-review-d8.md` each have a "Rework 1 recheck" at 1d8656650 and no 1b section.
9. The F1C physics review's finding 7 ends "rerun the gate once with the default numerics declared". The rest of that finding, F1C-R18a item 9 and the dec addendum all mean the raised numerics.
10. In status, F1C's rework 1 and 1b count as one rework round (`rework_rounds` 1), and F1Cb has `dispatches` 2. CRFLUX-F1CB and `$CRFLUX_OUT/f1cb/report.md` label their sections "Dispatch 3" to "Dispatch 6"; these are worker returns within dispatch 2.
11. Resolved: esc 22 and esc 25 are marked resolved in `escalations.md` (2026-11-29); the out-of-date r3 F1 wording of the page stays a docs-pass notice.
12. Status F1Cb `agents.approvers` holds only agent ids, without the `submission` and `outcome` fields that other WPs' approver records carry. The Slurm ids are in `appr` and the status notes. The F1C and F1Cb verifier and physics-reviewer agent ids are not in `agents` (not recorded).
13. The CHANGELOG F1C entry still says "BIG does not (F1C blocked)" and "F1C stays blocked" in its dispatch 1–5 sentences. Later sentences of the same entry give the final state. The entry reads in time order.
14. Gate F is open by D10 (dec), but no `crflux-gate-f/1` declaration exists in the repository (esc 43). Where it lives and who writes it is still a CP1 item.

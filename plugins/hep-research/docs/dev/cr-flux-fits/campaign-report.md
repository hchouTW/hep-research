# cr-flux-fits campaign report (RC, plan r15 §0.11)

Written at RC (drafted by a sub-agent from the records, reviewed and committed by the orchestrator). The campaign records are read at integration HEAD 0cf9fff44 (`crflux(status): F1C BLOCKED after dispatch 7 (escalation 51 ...); RC resumes`). The VALIDATION line numbers and code are those of c60532864 (`crflux(rc): merge origin/main cd4827533 into integration`), where the RC checks ran. Since then only status files under `docs/dev/cr-flux-fits/` changed (4 files, per the orchestrator). Date 2026-11-28. Every number below cites its record. "not recorded" means that no record read for this draft states it.

Record abbreviations used below:
- `status` = `docs/dev/cr-flux-fits/status.json` (cycle 78, updated 2026-11-28).
- `esc N` = row N of `docs/dev/cr-flux-fits/escalations.md`.
- `dec` = `docs/dev/cr-flux-fits/decisions.md` (D-table and dated addenda).
- `appr` = `docs/dev/cr-flux-fits/approvals.md`.
- `acc` = `docs/dev/cr-flux-fits/acceptance.json`.
- `V:<line>` = line of `VALIDATION.md` at c60532864.
- `$CRFLUX_OUT` = the run output directory of D16.

## 1. Summary

The campaign ran plan r15 in mode B: agents ran on the NSTCCore login node, and Slurm job arrays ran on compute nodes. Each submission was approved by an independent approver (dec D15, with exception (a)–(d) granted). It started at CP0 on 2026-11-22 from `origin/main` 3eda9d2a8 (hep-research 0.70.0) and first reached RC on 2026-11-28. RC was paused while F1C ran dispatches 3–7 after the maintainer answered D10 early. It resumed when F1C ended blocked (status RC notes).

Of the 24 work packages in `status`:
- 13 are merged: P0, ENV, G2, G3, H1, G1, H2, P1, M1, N1, E1, T1, T2.
- F1C is **`blocked` after 7 dispatches** (esc 51). At the raised USINE numerics, F1C-4 passes for BIG and SLIM and fails for QUAINT-Vc0. Gate F stays closed, and D10 is open for CP1 with two of three families converged (history in section 2.1).
- F1Cb, N2, P2 and E2 are `skipped`, and R1–R4 are `unavailable`. Their reasons cite esc 51.
- V1 is `skipped` by its card fallback.
- RC is `pending` (resumed). Its checks at c60532864 are final (section 8).

Results:
- **Failed under a decision:** three frozen criteria failed and were merged by a decision: N1-2 (esc 36), the KS clause of T1-1 (esc 45), and T2-2 on observed data (esc 46).
- **F1C-4:** fails, for QUAINT-Vc0 at the raised numerics (BIG and SLIM pass there). At the default numerics it had failed for BIG.
- **P1-1:** met only through a non-blind fourth benchmark entry, accepted by the physics reviewer under stated conditions (esc 38).
- **Compute:** 2841 of the 3000 F1C+F1Cb USINE runs were used (the cap was raised from 2600 by the maintainer), 0 P2+R2 runs, 2724 Slurm jobs and 317.3 core-hours (status `totals`).
- **Escalations:** 51 recorded (esc 1–51).

## 2. WP states

Dispatch and rework counts come from `status` `dispatches`, `rework_rounds` and `resumptions`. Merge commits are the `merge_commit` field of `status`.

| WP | State | Merge commit | Dispatches | Rework rounds | Resumptions | Note / propagation reason |
|---|---|---|---|---|---|---|
| P0 | merged | 2064d393e (committed on integration, no merge, §0.3 step 7) | 0 | 1 | 0 | verifier REWORK round 1, then PASS (status P0 notes) |
| ENV | merged | befc792a6 | 1 | 0 | 11 | 3 approver rejections (2 live-usine, before esc 6; 1 build-dragon2) (status ENV `rejections`) |
| F1C | **blocked** | — (branch `worktree-crflux-f1c`, HEAD 628fd2f4e; `diff_base` 8c0b1c9d6) | 7 (dispatches 4–7 beyond §0.7 by maintainer decisions) | 0 | 18 | `reason`: "F1C-4 fails for QUAINT-Vc0 at the raised numerics (step-4 round failed, escalation 51); BIG and SLIM pass; 7 dispatches used; D10 open until CP1" |
| G2 | merged | 3d903b135 | 1 | 1 | 0 | — |
| G3 | merged | 5073436ed | 1 | 0 | 3 | — |
| H1 | merged | 786959e41 | 1 | 0 | 0 | — |
| G1 | merged | c60fce0e0 | 3 | 1 | 3 | dispatch 3 of 3 (§0.7 limit) |
| H2 | merged | a62f94abd | 1 | 2 | 0 | PASS in rework round 2 of 2 (§0.7 limit) |
| P1 | merged | a19723f19 | 5 | 2 | 3 | dispatches 4 and 5 granted beyond the §0.7 limit of 3 by the maintainer (esc 31, esc 38; dec addenda 2026-11-27) |
| F1Cb | skipped | — | 0 | 0 | 0 | `reason`: "prerequisite F1C blocked (Gate F closed; escalation 51; propagation §0.6)" |
| R1 | unavailable | — | 0 | 0 | 0 | `reason`: "prerequisite F1C blocked (directly or via P2; escalation 51)" |
| M1 | merged | 0646c7801 | 1 | 2 | 0 | PASS in rework round 2 of 2 |
| N1 | merged | 39ad78840 | 1 | 1 | 2 | N1-2 failed under esc 36 |
| E1 | merged | f83eae3f6 | 2 | 1 | 4 | — |
| N2 | skipped | — | 0 | 0 | 0 | `reason`: "prerequisite F1C blocked (Gate F closed; escalation 51; propagation §0.6)" |
| T1 | merged | 1551b3452 | 1 | 0 | 3 | T1-1 KS clause failed under esc 45 |
| R3 | unavailable | — | 0 | 0 | 0 | `reason`: "prerequisite F1C blocked (directly or via P2; escalation 51)" |
| E2 | skipped | — | 0 | 0 | 0 | `reason`: "prerequisite F1C blocked (Gate F closed; escalation 51; propagation §0.6)". `env-dragon2` is present, so D11's own fallback did not apply |
| P2 | skipped | — | 0 | 0 | 0 | `reason`: "prerequisite F1C blocked (Gate F closed; escalation 51; propagation §0.6)" |
| T2 | merged | 1317b1372 (at T2 HEAD 3e691b491, status T2 note 2026-11-28) | 2 | 1 | 6 | T2-2 failed on observed data under esc 46 |
| R2 | unavailable | — | 0 | 0 | 0 | `reason`: "prerequisite F1C blocked (directly or via P2; escalation 51)" |
| R4 | unavailable | — | 0 | 0 | 0 | `reason`: "prerequisite F1C blocked (directly or via P2; escalation 51)" |
| V1 | skipped | — | 0 | 0 | 0 | `reason`: "card fallback: no R track merged with a pass and F1Cb skipped (F1C blocked, escalation 51)" |
| RC | pending (resumed) | — | 0 | 0 | 0 | origin/main cd4827533 merged at c60532864. Checks there are final; only status files changed since. Resumed: "every WP terminal (F1C blocked, escalation 51)" (status RC notes) |

Record note: the dependents' `reason` fields cite esc 51 (status at 0cf9fff44). They returned to `pending` each time F1C reopened and were ended again (status notes).

### 2.1 F1C history

Sources: `$CRFLUX_OUT/f1c/report.md`; esc 21, 37, 47–51; dec addenda 2026-11-26 to 2026-11-28; `$CRFLUX_OUT/f1c/r12/r12-result.json`; `$CRFLUX_OUT/f1c/record/r16-*`, `r17-*`; `assignment-d5.md`, `assignment-d6.md`.

- **Dispatches 1–2 (2026-11-23 to 27).** Cause B was found for all three families. At the default numerics, SLIM and QUAINT-Vc0 converged at iteration 2 and BIG did not. BIG-Vc0 was stopped, and option (b) rounds 1–2 did not converge. Blocked (esc 21, esc 37); 1381 runs.
- **D10 answered early (2026-11-28).** Diagnose, then a smaller cube; BIG cap 753 → 1100 (dec).
- **Dispatch 3: F1C-R12 failed** (esc 47), 0 runs. No surface model describes BIG's 633 pooled evaluations at the noise level.
- **Dispatch 4 (beyond §0.7): diagnosis F1C-R13/R14** (esc 48).
  - BIG's roughness lies only along φ. At the default 20-per-decade energy grid the grid is under-resolved: φ roughness R is 6.6 (±0.05 σ) and 5.7 (±0.1 σ) times noise.
  - At the raised numerics R is 0.96 / 1.04, that is 1.0× noise. The raised numerics are: energy grid 80 per decade, EPS_ITERCONV 1e-9, EPS_INTEGR 1e-7, EPS_NORMDATA 1e-12, 17 written digits.
  - The pre-fixed A/B lines were smooth, so the A/B was uninformative. That followed from the orchestrator's parallelism instruction (dec, esc 48 addendum).
  - Runs: 206 + 20.
- **Dispatch 5 (maintainer; BIG cap 1400).** Provider `usine` moved to 0.6.0 with the numerics in the cache key; its conformance passed at 4.1681e-5. At the raised numerics, SLIM's and QUAINT-Vc0's dispatch-1 passes are not converged: EDM bound 0.0242 / 0.0759 against 2.34e-5 / 1e-5 (esc 49).
- **Dispatch 6 (maintainer; F1C+F1Cb total 3000; rule F1C-R16).** Results at the raised numerics (esc 50):
  - BIG converged at iteration 3: δ 0.5041 ± 0.0418, K10 0.2814, χ² 83.805/61 (p 0.028).
  - SLIM converged at iteration 3: δ 0.5152 ± 0.0103, K10 0.2893, χ² 90.537/63 (p 0.013; final in dispatch 7, esc 51).
  - QUAINT-Vc0 did not converge in 3 stencils: iteration 2 EDM 3.49e-4, trial 2.1 rejected.
- **Dispatch 7 (maintainer; rule F1C-R17).** QUAINT-Vc0's one step-4 round failed before its direct checks: Mahalanobis 0.136 > 0.055 and EDM 9.25e-3 > 1e-5, with quadratic residual RMS 0.112. F1C ended blocked by the maintainer's pre-declared outcome (esc 51).
- **F1C-4 at the raised numerics:** BIG pass, SLIM pass, QUAINT-Vc0 fail.
- **Runs:** 2841 of 3000 used and 159 left for F1Cb. By family: BIG 1265/1400, SLIM 659/753, QUAINT-Vc0 717/753. Every campaign of dispatches 4–7 ran on attempt 1 (esc 48–51; status F1C approvers).
- **Disclosures:**
  - F1C-R17 was written after the F1C-R16 result (dec; esc 51).
  - The dispatch-4 A/B was uninformative because of the orchestrator's parallelism instruction (esc 48 addendum).
  - The axis check was declared off for BIG in dispatch 6 (`assignment-d6.md` line 40).
  - The 0.6.0 conformance record was taken at the default numerics (`assignment-d6.md` line 39).
  - V_A is held, as in K1 (`assignment-d5.md` line 42, `assignment-d6.md` line 38; its curvature is about 1.05 per (km/s)², esc 48).
  - **F1C was never verified or physics-reviewed**, because it never returned DONE.

## 3. Acceptance results

The frozen list `acc` has 103 entries (V:10183). Its sha256 is `0f368a3f509a08fb92ae18b6b18b74d6c85fe9aafe08a11e58c347c5b2343381`, recorded at V:10187. A read-only `sha256sum` of `acc` at c60532864 gives the same value. `acc` has **no** entry with a `supersedes` field, so no entry was tightened. The 12 "superseded" items of H2 rework round 2 are members of the H2 covariance manifest, not acceptance entries (V:10394–10396).

Result vocabulary: pass, fail, fail (decision), not-run, not-applicable, RC: pending.

### 3.1 Workflow (WF), owned by P0 and RC

| Entry | Result | Evidence |
|---|---|---|
| WF-1 | **pass** (at P0, and rerun at 0cf9fff44) | V:10188; section 8 |
| WF-2 | **pass** (at P0, and `workflow_check.py acceptance` rerun at 0cf9fff44, frozen sha256 0f368a3f…3381) | V:10187; section 8 |
| WF-3 | pass by the records, with notes; **RC: pending** (orchestrator confirms) | The 13 merged WPs each have a verifier PASS in their `status` notes and agents, with verifier agent ids distinct from the workers'. The merged D14 WPs (M1, N1, P1, E1, T2) have physics-reviewer PASS records: `status` agents.physics_reviewer and `$CRFLUX_OUT/<wp>/review/`. E1's review reached tier R1, not R2, because its brief carried verifier notes (status E1 physics_reviewer). The N1 and T2 reviews have no hep-review store records (status notes) |
| WF-4 | **RC: pending** (judgment) | Post-merge static checks are recorded as passing for G1, E1, M1, P1, T1 and T2 (status notes; `$CRFLUX_OUT/merge-*/static.log`). N1: static 31/32, with tmd-gaussian-lo timing out at 600 s and passing alone (status N1 note). The P1 merge was aborted on a code conflict, integration was left unchanged, and P1 went back as rework round 2 (status P1 note). For ENV, G2, G3, H1 and H2 the logs `$CRFLUX_OUT/merge-<wp>/static.log` exist; their outcome is not restated in `status` |
| WF-5 | **RC: pending** | Every verifier ran `workflow_check.py diff` (per-WP ALL-5 rows, below) |
| WF-6 | **not met in part**: the forced-failure test of the Validation section is **not run**. Judgment of the rest: **RC: pending** | Limits exceeded by maintainer decision: P1 has 5 dispatches (esc 31, 38) and F1C 7 (dispatches 4–7: dec 2026-11-28, esc 47–50). F1C's caps were raised by the maintainer: BIG 753 → 1100 → 1400, and F1C+F1Cb 2600 → 3000. No cap was exceeded (2841/3000). H2, M1 and P1 used 2 of 2 rework rounds; G1 used 3 of 3 dispatches; approver rejections were at most 2 per campaign |
| WF-7 | **not met** | The orchestrator asked the maintainer about esc 46 and the F1C questions (D10, esc 47–50) directly during the run. Maintainer answers given in the session were applied as dated addenda (esc 3, 6, 7, 8, 21, 24, 26, 30, 31, 32, 34, 36, 37, 38, 46, 47, 48, 49, 50), and so was the standing instruction of 2026-11-27. Yet dec D16 records no SSH key. No push or pull request is recorded |
| WF-8 | **not run** (no record of the synthetic resumption tests in `status`, `dec`, `esc` or VALIDATION) | — |
| WF-9 | **RC: pending** (judgment) | N1 waited `waiting-capability` for net-data until esc 30 was answered (status N1 notes). The skipped and unavailable WPs name F1C (section 2), and their `reason` fields cite esc 51 |
| WF-10 | pass by the RC checks, with failures attributed to load or to esc 29; **RC: pending** for the "identical on `main`" statement for esc 29 | section 8 |
| WF-14 | **RC: pending** | No approved request of a WP other than ENV, F1C and F1Cb is recorded as a fit through USINE or DRAGON2: P1's runs are provider evaluations (V:10486); N1, T1 and T2 recorded 0 external-code runs (V:10925, V:11190, V:11301); E1 recorded 0 external-code runs (V:10887) |
| WF-15 | pass by the records: every WP except RC is terminal at 0cf9fff44, and each skipped or unavailable WP names F1C and esc 51; **RC: pending** (confirm) | status |
| WF-11 | **RC: pending** | Login-node computations recorded as notices: the H2 4.0 GB covariance set was built with numpy on the login node (esc 18); T2 regenerated its calibration on the login node (V:11591). Neither ran external code |
| WF-12 | **RC: pending** | Campaigns that ended without a complete merge are listed in section 7. G1's full campaign manifest also holds c0000, which was never submitted, so its `merge` "cannot complete and was not run" (V:10710). ENV verifier: "no explicit per-kind subset-vs-single-process record" (esc 15). Subset-check files exist for E1 (`$CRFLUX_OUT/e1/e1-r9-merge-check.json`), N1, T1 and T2 (`<wp>/*subset-check.json`) |
| WF-13 | **RC: pending** | 89 submitted requests each carry APPROVE and a Slurm id in `status` agents.approvers. Approval misses recorded: ENV-r4-usine-rerun-pilot (esc 6) and ENV-r3-build-usine-3 (esc 12). **From F1C dispatch 6 on**, 8 approvers could not run their own submit dry run, because the permission classifier refused it: F1C-r12-r16-QUAINT-Vc0-noise, -SLIM-it1, -QUAINT-Vc0-it1, -SLIM-trial11, -QUAINT-Vc0-trial11, -BIG-fisher, -SLIM-trial21 and -SLIM-fisher (status advisories). For F1C-r12-r17-QUAINT-Vc0-rs1-design the status advisory mentions a dry run but not the classifier. The orchestrator submitted these through `submit-approved.sh`, which checks the config hash and plan digest. The D15 exception is recorded in dec |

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
| M1 | pass V:11045 | pass V:11103 | pass (environmental or esc 29) V:11107; status M1 note | pass V:11104 | pass V:11105 | pass V:11110 | pass, orchestrator check (status M1 note) |
| N1 | pass V:10923 | pass (verifier) | pass except esc 29 V:11024–11040 | pass (verifier) | pass (verifier) | pass (verifier) | pass, orchestrator check (status N1 note) |
| E1 | pass V:10741 | pass V:10890 | pass except esc 29 V:10891–10898 | pass V:10890 | pass V:10890 | pass V:10899 | pass after the orchestrator appended the missing §0.8 fields (status E1 notes) |
| T1 | pass V:11188 | pass V:11291 | pass except esc 29 V:11285, V:11292 | pass V:11291 | pass V:11291 | pass V:11291 | not recorded |
| T2 | pass V:11584 | pass V:11584 | pass except esc 29 and one load timing test V:11585 | pass V:11584 | pass V:11584 | recorded pass V:11584, but V:11364 names host hpa-wn34 in CRFLUX-T2 | recorded "follows §0.8" V:11586 |
| F1C (blocked) | no verifier; the CRFLUX-F1C section is on `worktree-crflux-f1c` only | worker-reported | worker-reported: clean except esc 29 (`$CRFLUX_OUT/f1c/report.md`, dispatch 2 return 4; not rerun after dispatches 3–7 in the records read) | worker-reported pass | not recorded | not recorded | the report was partly saved by the orchestrator (`$CRFLUX_OUT/f1c/report.md` header); never DONE, so never verified |

For F1Cb, N2, P2, E2, V1 and R1–R4, the ALL entries are not-run: the WPs were skipped or unavailable.

### 3.4 Per-WP entries

| Entry | Result | Evidence |
|---|---|---|
| F1C-1 | pass (worker; no verifier) | cause B for all three families; `$CRFLUX_OUT/f1c/report.md` resumption 2; branch VALIDATION line 10642 |
| F1C-2 | pass (worker; no verifier) | 16-digit consistency at 194/194 points, σ_noise ratios 12.6 / 186 / 13500 (`$CRFLUX_OUT/f1c/report.md` resumption 2) |
| F1C-3 | pass (worker; no verifier) | `$CRFLUX_OUT/f1c/report.md` final report, resumption 5 |
| F1C-4 | **fail**, for QUAINT-Vc0. At the raised numerics BIG passes (δ 0.5041, K10 0.2814) and SLIM passes (δ 0.5152, K10 0.2893); QUAINT-Vc0 fails (step-4 round, esc 51). At the default numerics BIG failed (esc 37), and the SLIM and QUAINT-Vc0 passes did not hold (esc 49). Worker-judged; no verifier | esc 49–51; `$CRFLUX_OUT/f1c/report.md` dispatches 6–7; `$CRFLUX_OUT/f1c/record/r16-*`, `r17-*` |
| F1C-5 | pass (worker; no verifier) | `$CRFLUX_OUT/f1c/report.md` final report, resumption 5 |
| F1C-6 | pass (worker; no verifier) | caps kept: 2841/3000; BIG 1265/1400, SLIM 659/753, QUAINT-Vc0 717/753, all caps as raised by the maintainer; forced-failure test passes (report, dispatch 1) |
| F1C-7 | not-run (F1Cb skipped) | status F1Cb |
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
| M1-1 | pass | V:11093 |
| M1-2 | pass | V:11094 |
| M1-3 | pass | V:11095 |
| M1-4 | pass | V:11096 |
| M1-5 | pass | V:11097 |
| M1-6 | pass | V:11098 |
| M1-7 | pass | V:11099 |
| N1-1 | pass | V:11007 |
| N1-2 | **fail (decision, esc 36)** | V:11008–11012; cause corrected after the physics review (dec addendum "orchestrator correction to the escalation-36 addendum") |
| N1-3 | pass | V:11013 |
| N1-4 | pass | V:10946, V:10951 (independent check of 30 of 248 cells, 0 differences) |
| N2-1 to N2-6 | not-run (N2 skipped) | status N2 |
| P1-1 | pass, conditional: the fourth K18 II-B entry (linear R) passes 562/562 but is not blind (esc 38). The physics reviewer counts it under conditions F1(a)–(d), and W17 counts with a post-hoc attribution (F2). The three earlier K18 entries stand as failures | V:10607, V:10624–10629; status P1 physics_reviewer |
| P1-2 | pass | V:10550 |
| P1-3 | pass | V:10506 |
| P1-4 | pass for W17 (with F2) and for the fourth K18 entry; the K18 entries 1–3 fail | V:10500, V:10501, V:10566, V:10584, V:10607, V:10629 |
| P1-5 | pass | V:10499 (nuisance lists); F5 V:10637 |
| P1-6 | pass | V:10493 |
| P1-7 | pass by the run-count branch (no energy basis built) | V:10508 |
| P2-1 to P2-6 | not-run (P2 skipped) | status P2 |
| E1-1 | pass (Z 3.29 pre-registered primary, interval [3.29, 3.59]; contour 2.05 or 3.63 by reading) | V:10900; table V:10869–10875 |
| E1-2 | pass | V:10900 |
| E1-3 | pass | V:10841, V:10900 |
| E2-1, E2-2 | not-run (E2 skipped) | status E2 |
| T1-1 | **fail (decision, esc 45)**: KS clause; the bias clause passes in all four τ sets | V:11263, V:11289 |
| T1-2 | pass | V:11210, V:11290 |
| T1-3 | pass | V:11213, V:11270 |
| T1-4 | pass | V:11213 |
| T1-5 | pass | V:11211 |
| T1-6 | pass | V:11212 |
| T2-1 | pass | V:11579 |
| T2-2 | **fail (decision, esc 46)** on observed p/p̄; the synthetic supplement is SUPPLEMENTARY, not the verdict | V:11580 |
| T2-3 | pass on the tool side only; no hysteresis value exists for observed data | V:11581 |
| T2-4 | pass | V:11582 |
| T2-5 | pass | V:11583 |
| R-1 to R-4 (R1, R2, R3, R4) | not-run (tracks unavailable) | status R1–R4 |
| V1-1 | not-run (V1 skipped; F1C-7 not met) | status V1 |

Counts over the 103 entries, from the tables above. The 15 WF entries are left out of these counts because RC's results are pending:
- ENV: 3 pass.
- Per-WP entries outside WF, ENV and ALL (78 entries): 54 pass (P1-1 conditional, T2-3 tool side only), 1 fail (F1C-4), 3 fail under a decision (N1-2, T1-1, T2-2), and 20 not-run because their WP was skipped or unavailable (F1C-7, N2 ×6, P2 ×6, E2 ×2, R ×4, V1-1). F1C-1, -2, -3, -5 and -6 count as pass on the worker's report only, without a verifier.
- ALL-1 to ALL-7 (7 entries) are judged per WP, as in the matrix in section 3.3: not-run for the 9 skipped or unavailable WPs. In all: 15 WF + 3 ENV + 7 ALL + 78 = 103.

## 4. Escalations

Handling: "maintainer" = a maintainer answer recorded as a dec addendum; "standing" = applied by the orchestrator under the maintainer's standing instruction of 2026-11-27 ("auto continue with your recommandation", dec); "notice" = sets no state; "open" = still open at RC.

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
| 15 | ENV | notice | open (notice); the separator was fixed only on the F1C branch (858756236, unmerged) | CP1 / F1C |
| 16 | F1C, G3 | rule-conflict | orchestrator-resolved within §0.5 (corrected 2026-11-23); open (notice) | §0.5 merge order |
| 17 | G3 | notice | open (notice) | CP1: closed-form provider version and example; `crsr:primary_spectrum` convention |
| 18 | H2 | rule-conflict (notice) | open (notice) | CP1: location of the covariance set; login-node numpy builds |
| 19 | cluster | notice | notice | none |
| 20 | G3 → T1 | notice | open (notice) | at T1 verification and CP1 (no record of the T1 check) |
| 21 | F1C | blocked | maintainer, 2026-11-26: (a) BIG-Vc0; maintainer, 2026-11-27: switch to (b); superseded by esc 37 | dec addenda 2026-11-26, 2026-11-27 |
| 22 | F1C | rule-conflict (notice) | open (notice); workflow.json gave F1C the page (status F1C note 2026-11-26), but F1C is unmerged | CP1 if F1C merges |
| 23 | cluster | blocked (notice) | notice | CP1: `exclude` field |
| 24 | P1 | consent | maintainer, 2026-11-26: (a) | dec addendum |
| 25 | P1, F1C | notice | open (notice) | provider `usine` numbering (see section 6) |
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
| 51 | F1C | blocked | pre-declared outcome of the esc 50 answer: blocked, F1C-4 failed for QUAINT-Vc0 | **open for CP1 (D10)** |

Escalations still open for CP1:
- **D10 / esc 51 (F1C, Gate F).** Two of three families converged at the raised numerics. QUAINT-Vc0 "needs a different surface model, a smaller cube, or a criterion decision" (esc 51). The default-grid notice of esc 49 is also open.
- The rows marked "open": 1, 2, 9, 10, 11, 14, 15, 16, 17, 18, 20, 22, 25, 27, 29, 39, 40, 41, 43, 44.
- The CP1 questions left by answered rows:
  - 6: the stray cache file;
  - 7: the PAMELA route;
  - 8: the recurrence;
  - 12, 13 and 23: the approval misses and the `exclude` field;
  - 28: the adapter hygiene note;
  - 36, 45 and 46: the criteria and the supplement.

## 5. Fallbacks used

- **D10 propagation (F1C blocked, esc 21 → 37 → 47 → 51).** F1Cb, N2, P2 and E2 are `skipped`, and R1–R4 are `unavailable`; the reasons cite esc 51. History:
  - first applied on 2026-11-23 after esc 21, and undone on 2026-11-26 when esc 21 was answered;
  - applied again on 2026-11-27 (esc 37), and undone on 2026-11-28 when the maintainer answered D10;
  - applied again after esc 47, and held through dispatches 4–7;
  - applied again after esc 51.

  During dispatch 4 the dependents stay ended (dec). Provider-mode runs stay refused by approval item 8 and by T1's closed-gate fixture (V:11212).
- **V1 card fallback.** V1 is `skipped` because no R track merged with a pass and F1C-7 is not met (status V1).
- **ENV propagation of 2026-11-22 (esc 6).** ENV was blocked, so F1C, G3 and their dependants were ended by propagation. All returned to `pending` when esc 6 was answered on 2026-11-22 at 22:56Z (status notes "returned to pending").
- **H1 fallback (dispatch table).** The PAMELA record has no values (esc 7), and the items it could not transcribe are listed in `unresolved_inputs` per downstream WP (V:10301).
- **P1 fallbacks.** No DRAGON2 fallback was needed: USINE has an antinucleus module (V:10504). P1-7 took the run-count branch, with no energy basis (V:10508), so P2 would take its fallback branch if reopened.
- **N1.** The card fallback (data unobtainable) was **not** used: the Voyager data were obtained (V:11012). N1-2 failed under esc 36, not as an allowed failure.
- **N2-6 allowed failure:** not applicable (N2 skipped).
- **E2 / D11:** not used. `env-dragon2` is present (V:10349), and E2 was skipped by D10 propagation instead.

## 6. Open issues and CP1 notices

Every escalation number below was checked against `escalations.md`.

**Decisions for CP1**
- D10 (esc 51): Gate F with BIG and SLIM converged at the raised numerics and QUAINT-Vc0 not. It decides whether F1Cb, N2, P2, E2 and R1–R4 reopen.
- **Default-grid notice (esc 49).** The default 20-per-decade energy grid is under-resolved at the verdict's level. Every merged result from USINE at the default grid needs a grid-convergence check, for example P1's provider evaluations at usine 0.5.0.
- **Approver dry runs refused by the permission classifier** (from F1C dispatch 6 on; section 3.1, WF-13). Ratify the orchestrator's `submit-approved.sh` route, or require approver dry runs.
- F1C's disclosures (section 2.1), for the reviewer at CP1: F1C was never verified or physics-reviewed.
- D12: v1 entry. V1 was skipped, so no capability-map rows or routing cases were prepared.
- The criterion questions:
  - N1-2: a better-posed criterion (esc 36 and its corrected addendum).
  - T1-1: a correlation-aware criterion, the KS of the mean pulls whitened by their toy covariance, or per-period pull widths plus a test of the common offset (esc 45; `$CRFLUX_OUT/t1/report.md` line 159).
  - T2-2: how the synthetic supplement counts (esc 46).
- P1-1 (esc 38): confirm that the non-blind fourth K18 entry counts as the second benchmarked set, under the reviewer's conditions F1(a)–(d) (V:10624–10628).

**Versions to set at CP1**
- Contracts `CV-G3`, planned 3.29.0, shared by M1. `CONTRACTS_VERSION` is still 3.28.0 at c60532864 (`contracts/__init__.py:2`; V:10421; CHANGELOG g3 and m1 entries).
- `CORE_VERSION` is 1.17.0 on integration (`core/__init__.py:2`, G3 minor; V:10416). `origin/main` cd4827533 has 1.16.0.
- Plugin version 0.70.0 (`.claude-plugin/plugin.json`), unchanged from main.
- Provider `usine` is 0.5.0 on integration (P1). F1C's branch takes 0.6.0, with the raised numerics in the cache key; its conformance of 4.1681e-5 was taken at the default numerics (esc 25, resolved on the branch; F1C report dispatch 5).
- Closed-form `cr-secondary-ratio` provider version 0.1.0 is unchanged although its output changed (esc 17).
- ams-02 profile 2.2.0 → 2.3.0 needs `profiles/registry.json` (esc 9).
- `theory:cr-positron-phenomenology` 0.1.0 is not registered (esc 27).

**Escalation notices**
- 22: the conformance number quoted in `cosmic-ray-propagation.md` must follow F1C's merge.
- 25: provider `usine` numbering.
- 27: profile registry.
- 29: `test_provider_g3` fails without the AMS profile, identically on the base.
- 39: `run_all_checks.py` cannot be sharded through a bundle.
- 40: the Voyager normalization correlation across segments and elements.
- 41: node names in VALIDATION. The escalation counts 44. At c60532864 VALIDATION.md has 45 `hpa-wn` matches, 4 of them inside CRFLUX sections: V:10345 (ENV), V:10440 and V:10470 (G3), and V:11364 (T2, merged after esc 41).
- 43: no machine-readable Gate F declaration; T1 defines `crflux-gate-f/1`.
- 44: the p̄ grid starts at 0.05 GeV, below the XS_ANTINUC tables.
- Also open: 1, 2, 9, 10, 11, 14, 15, 16, 17, 18, 20 (section 4).

**T2 notices** (`$CRFLUX_OUT/t2/report.md` lines 64–68 and 113; V:11354, V:11593)
- `t_half_days` and `transition_days` have no canonical-table row.
- The family fit has no lepton LIS: the N1 spline has no lepton species, so e⁺/e⁻ enter only through the C90 ratio fit and the gate.
- How the supplement counts (esc 46).
- The per-bin stage-1 C90 option is still needed before R4. The current stage 1 fits one common Δt jointly, a recorded departure from C90 (V:11330).
- The logistic start-scan fix (the two-era point as a logistic start) is future work.
- The C90 closure is synthetic, and R4 is unavailable.
- T2-3: no hysteresis value exists for observed data, because every observed fit is at a bound (V:11581).

**Physics-review notes for CP1, from status**
- M1: the fit configuration accepts any B > 0, while the tool refuses B outside 0.5–50 nT (recheck note R1).
- N1: the R2 record is pending ingestion into the hep-review store, because the default store on NFS was refused.
- E1: an optional wording item is left ("likely come from"); the review tier is R1, not R2.
- T2: "tier R2 target, no hep-review store records".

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
- F1C ended blocked after dispatch 7. Its records stay on branch `worktree-crflux-f1c` (HEAD 628fd2f4e).
- Q10 (compute budget beyond F1C and P2) is open, with D7's default in force (plan, Open Questions).

## 7. Run counts against D7 and D16

**External-code runs** (USINE or DRAGON2 invocations; status `runs_used`, `totals.external_runs`)

| WP | Runs used | Cap / ceiling | Record |
|---|---|---|---|
| F1C (+F1Cb) | 2841 | 3000 (D7; raised from 2600 by the maintainer, esc 49). By family: BIG 1265/1400 (cap 753 → 1100 → 1400), SLIM 659/753, QUAINT-Vc0 717/753; 159 left for F1Cb | status `totals.external_runs["F1C+F1Cb"]` and `external_runs_cap_F1C+F1Cb`; esc 51 |
| F1Cb | 0 | shares F1C's 3000 | status |
| P2 + R2 | 0 | 5000 provisional (D7) | status `totals.external_runs["P2+R2"]` |
| ENV | 10 (9 USINE runs plus 1 DRAGON2 live pilot, status commit 1cc964924) | ceiling 1000 | status ENV `runs_used`. The full live-dragon2-edr2 campaign's runs (Slurm 7872927, 4 chunks) are not counted: **CP1 notice** |
| G3 | 5 | derived 64, ceiling 1000 | status; V:10478 |
| G1 | 6 | derived 12, ceiling 1000 | status; V:10710 |
| P1 | 18 | derived 32, ceiling 1000 | status; V:10562, V:10621 |
| G2, H1, H2, M1, N1, E1, T1, T2 | 0 | ceiling 1000 | status; V:10353 (H2), V:11047 (M1), V:10925 (N1), V:10887 (E1), V:11190 (T1), V:11301 (T2) |
| **Sum of `runs_used`** | **2880** | — | sum of the status fields (2841 + 10 + 5 + 6 + 18) |

No WP exceeded its D7 ceiling, and no `budget` escalation was raised (esc 1–51 contain none).

**Core-hours** (campaigns without external code are bounded by core-hours, §0.13)

| WP | Core-hours | Record |
|---|---|---|
| E1 | about 216.3: e1-toys-full 169.6 (all chunks TIMEOUT), pilots 0.24, e1-toys-full3 46.5. The bound E1 used is 1000 core-hours | V:10887; esc 28 |
| T2 | about 75 (supplement toys 74.5; pilots and C90 closure about 0.5) | V:11588; status `totals.note_t2` |
| T1 | about 3.6 (full closure 3.55) | V:11251, V:11293 |
| N1 | 0.16 (full closure), plus a 13 s pilot | V:10995; status N1 approvers |
| F1C | dispatches 4–6: 6.5 core-hours (sacct CPUTimeRAW over 17 arrays through 8029063); others not recorded per WP | status `totals.note_f1c_d4_d6` |
| ENV, G1, G3, P1 | not recorded per WP | — |
| **Total** | **317.3** | status `totals.core_hours`. It includes T2's 74.5 and F1C's 6.5 + 13.4 = 19.9 for dispatches 4–7 (sacct CPU time over every F1C array of those dispatches; status `totals.note_f1c_d4_d6`, `note_f1c_d6_d7`) |

**D16 totals:** 2724 jobs submitted, against `limits.max_total_jobs` 20000 (status `totals.jobs_submitted`; dec D16); 317.3 core-hours, against `limits.max_core_hours` 50000; throttle 500 for the whole run (dec D16 addendum). No reservation is open (status `totals.reservations` []).

**Slurm jobs per WP** (submitted requests in status agents.approvers; 89 submissions; `appr` holds more request rows, the rest rejected, withdrawn or held)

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
| G2, H1, H2, M1 | none | — |

## 8. RC checks (final, at c60532864)

Code is unchanged since c60532864: only status files under `docs/dev/cr-flux-fits/` changed (4 files). Logs are under `$CRFLUX_OUT/rc/` (reruns in `$CRFLUX_OUT/rc/reruns/`); see the status RC notes.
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
- WF-10: `run_all_checks.py` and `check_relocation.py` fail only by load timeouts that pass alone, and by esc 29. Whether esc 29 fails identically on `main`: _orchestrator_ (esc 29 records it identical on base 5073436ed).
- Judgments of WF-3 to WF-15 still marked pending above: _orchestrator_

## Records not reconciled (CP1 notices)

These records disagree with each other or are incomplete. None changes a verdict in this report; each is for the maintainer at CP1.

1. V:10291 still reads H1-4 "not run", while the status H1 note records the independent check as PASS (1,740 cells, 0 differences). VALIDATION is a WP file; it was not edited at RC.
2. CRFLUX-T2 records ALL-6 as passed (V:11584), but V:11364 names compute node hpa-wn34. T2's verifier judged node names in run records allowed (WF-11; 44 such entries on the base).
3. ENV `runs_used` (10 = 9 USINE + 1 DRAGON2 live pilot) leaves out the runs of the full live-dragon2-edr2 campaign.
4. Resolved: `totals.core_hours` 317.3 counts every F1C array of dispatches 4–7 (6.5 + 13.4 core-h, sacct CPU time).
5. The approver of F1C-r12-r17-QUAINT-Vc0-rs1-design did not attempt its own submit dry run (not a classifier refusal); the 8 classifier cases are listed in WF-13.
6. F1C's full ALL-3 record is from dispatch 2 (HEAD 3a37bb2f6). F1C ended BLOCKED, so no DONE-time full check of its final HEAD 628fd2f4e was run; its targeted tests at 628fd2f4e passed (test_cr_propagation, test_crflux_job: 199 OK, 14 skipped; check_naming pass; workflow_check diff ok).

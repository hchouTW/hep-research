# CRFLUX-P2 VALIDATION detail (moved from VALIDATION.md, escalation 111)

This file holds, verbatim and in their original order, lines 14996–19806 of `VALIDATION.md` at commit 8711b17c5
(the `## CRFLUX-P2` section of work package P2, cr-flux-fits plan r15), moved here under escalation 111 (maintainer,
choice A: append-only relaxed for P2's own section only). Every line keeps the commit that wrote it in git history
(`git blame` of VALIDATION.md at 8711b17c5); the summary in VALIDATION.md CRFLUX-P2 lists those commits with the
line ranges below. The text from the next line on is byte-identical to the moved lines.

---

**Inputs read before any design.**
- *P1 (VALIDATION CRFLUX-P1, "Step 5 and P1-7").* No `usine-pbar-basis` declaration was built; P1-7 took its
  run-count branch: one basis component per E_k/n node of the p̄ range per halo profile at 20 nodes per decade over
  0.1–1e4 GeV/n, i.e. 100 runs per halo per transport point plus 1 background run; the direct (fallback) branch needs
  1 run per dark-matter mass per transport point. Escalation 44 (open notice): the p̄ grid starts at 0.05 GeV below the
  XS_ANTINUC tables (0.1 GeV), about 0.5% on the 1–2 GV bin. Rework 1 F5 ("not done, for P2, R2 and P25"): the
  provider accepts only `usine:` production files, so the Winkler 2017 set and the K18 nuisance shifts cannot be
  propagated through USINE without per-set USINE-format XS_ANTINUC tables. F7: no physics check of the propagated p̄.
- *N2 (VALIDATION CRFLUX-N2; `$CRFLUX_OUT/n2/fit-records/dprime-joint.estimate.json`).* D′ joint estimate at Newton
  trial 2.1, **not converged** (escalation 70 A): −2 ln L 467.5433 for 328 dof (p 6.2e-7), misfit localised to the
  proton flux (χ² 247.0 for 72 bins); φ_2011_2018 0.943 GV is an effective parameter; R_break_inj_gv at the 2000 GV
  bound (boundary_kkt, a local optimum); jitter systematic σ_eff ≈ 0.15 in −2 ln L; Fisher and pooled
  response-surface uncertainties for gamma_inj, gamma_inj_H, gamma_inj_He, delta_gamma_inj, ln abund_H/He/C/N and the
  two φ. Transport held at BIG's F1C-R16 point (r16-BIG-6) through its Fisher covariance. The point is item 0 of
  `$CRFLUX_OUT/n2/campaigns/dprime-joint-mnewton21/requests.json` (asserted by gamma_inj and abund_H).

**Branch decision (card step 4): neither branch can run through P2's files today.**
- *Basis branch:* not available. P1 built no `usine-pbar-basis`, and `adapter.json` and `assets/usine_*` are not in
  P2's `files` (workflow.json). The card then names the fallback branch.
- *Fallback branch (direct runs per dark-matter mass):* also not available. Provider usine 0.7.0 has no dark-matter
  (exotic) source: `usine_translate.py` sets `IsPrimExotic` false (line 763) and records "exotic primaries off"
  (lines 1077, 1122). P2 cannot add one (`assets/usine_*` is not its file).
- *USINE V3.5 itself (source read at the D16 prefix, commit fb53006d):* halo (exotic, `DM_xxx`) sources enter the
  solution only in `Model2DKisoVc` (`src/TUModel2DKisoVc.cc` CalculateChargedCRs line 128 "(2b) Primary exotic
  contributions (in halo)", lines 272–285, and Niz_WithoutParentBETA lines 1119–1133). `TUModel1DKisoVc.cc`
  CalculateChargedCRs (lines 99–303) has no exotic term (only A(2) primary and A(3) β-radioactive parent). BIG and SLIM
  (F1C, Gate F) are `slab-1d` → Model1DKisoVc. USINE's own notes list "Dark matter contributions for anti-nuclei and
  positrons (in the 2D model)" on the V4.0 wish list (`doc/general_release4.0.rst` line 14), so even the 2D path is
  not documented as complete for antinuclei in V3.5.
- Consequence: the dark-matter part of P2 needs a decision outside P2's files (escalated; options in
  `$CRFLUX_OUT/p2/report.md`). The background part (p̄, p̄/p, p, He from one USINE run per transport point and
  cross-section set) is available now and is what the benchmark below measures.

**Rule P2-R1: run-per-transport-point benchmark (r3 A4 style), committed before its campaign is frozen.**
- *Purpose.* Measure, at N2's D′ point, what one background transport point costs: whether one USINE run returns
  p̄/p, p̄, p and He together with the isotopic LIS at the F1C-R13 raised numerics (with antiprotons NBins is 553,
  which is not of USINE's recommended 2^j + 1 form, F1C-R18a item 9), its wall time and peak memory, and three
  differences that bear on the budget and on the dark-matter route.
- *Campaign* `p2-bench-pbar` (kind provider-batch, chunk size 1, one USINE run per chunk; request list written by
  `$CRFLUX_OUT/p2/scratch-tools/make_bench_requests.py`, sha256 3593d6e0…c636; requests.json sha256 2004526…e321):
  - c0000 `bench-1d-raised`: BIG slab-1d transport and the D′ point, `species.antiprotons` true, raised numerics;
  - c0001 `bench-1d-raised-rep`: as c0000 with D0_cm2_s × (1 + 1e-6), a distinct run (no kept-run reuse);
  - c0002 `bench-1d-default`: as c0000 without `numerics_*` (translator defaults, 20 per decade, NBins 139);
  - c0003 `bench-2d-raised`: as c0000 with geometry `cylinder-2d` (L 10 kpc, R 20 kpc, h 100 pc), the model USINE
    V3.5 has halo sources in.
  Observables: p̄/p and p̄ on the 2021-review p̄/p rigidity bins (1–525 GV), p and He on N2's bins; want `lis`,
  `isotopic-lis`. Every item passes `protocol.check_request` and `request_refusal` offline, and translates offline.
- *Recorded, no threshold (as A4):* per run, success, wall time (provider-batch `wall_s`), Slurm elapsed and MaxRSS,
  NBins and grid; the largest and median |Δ|/value of p̄/p and p̄ over the bins for c0001 vs c0000 (small-step
  reproducibility, cf. N2's provider-side jitter), c0002 vs c0000 (numerics), c0003 vs c0000 (1D vs 2D secondary p̄ at
  the same transport). These are measurements for the budget and the route decision, not tests.
- *Not a fit* (§0.13 item 8): nothing is minimised; the run worktree still descends from ef5c819e8.
- *Runs (D7):* 4 runs, at most 8 with `max_attempts` 2, counted against the 5000 P2+R2 ceiling (approval item 6).
  The one-chunk pilot c0000 is requested first; c0001–c0003 follow with resources from the pilot.
- *Budget derivation.* The P2+R2 run budget is derived from this benchmark in a later commit and escalated as kind
  `budget` before any production campaign; the counting formula and preliminary ranges per route are in
  `$CRFLUX_OUT/p2/report.md`.

**Resumption 1 (2026-12-01): pilot, usine 0.8.0 and the 0.8.0 gate rule.**
- *Pilot c0000 (request P2-r1, Slurm 8099222_0, hpa-wn26).* COMPLETED 0:0; Slurm elapsed 12 s, provider wall 7.9 s,
  MaxRSS 34 MB (batch step); 1 point, ok; NBins 553. USINE's normalisation reached its sought precision at the 4th
  attempt (Max(Delta q)/q = 2.2e-16, sought 1e-12): no "convergence not reached" warning, so the F1Cb-style log bound
  is 0 for this run. Outputs: `$CRFLUX_OUT/p2/campaigns/p2-bench-pbar/` (collected with `batch_campaign.py status`).
- *Resources for c0001–c0003 (from the pilot, P2-R1).* c0001 and c0002 (1D): `edr2-al9_moderate_serial`, 1 CPU,
  2000 MB, 00:15:00. c0003 (2D): no 2D antiproton run has been measured; the 2D B/C cost row (1.49 s, 299 MB at 20 nodes
  per decade, 100 Bessel terms) scaled by the grid (553 against about 61 nodes) and the antiproton network gives a few
  GB at most, so 6000 MB and 04:00:00 on `edr2-al9_moderate_serial` (the short partition stops at 4 h). Same bundle
  (frozen from the same run worktree); configs `$CRFLUX_OUT/p2/configs/p2-bench-pbar-full-{1d,2d}.json`.
- *Provider usine 0.8.0 (decisions.md escalation 74 (1)+(2); commit 593afa2c1).* What it adds and how:
  - a transport `dark_matter` block: USINE's halo source `DM_HALO` of antiprotons with `IsPrimExotic` on, in
    Model2DKisoVc only (refused in Model1DKisoVc, which has no exotic term);
  - source term q = f ⟨σv⟩ (ρ_sun/m)² (ρ(R)/ρ_sun)² dN/dE_k. f (`annihilation_factor`) has no default. NFW and
    Einasto shapes with a core radius R ≥ r_core. Point parameters `dm_mass_gev` (a mass of the table, no
    interpolation in mass) and `dm_sigmav_cm3_s`;
  - USINE V3.5 cannot read a template from a file (`TUValsTXYZEGrid::SetClass` is not written). The declared
    `dm-channel-spectrum/1` table (dN/dlog10 x, x = E_k/m) is therefore written as a log-log interpolation formula;
  - USINE's halo Fourier-Bessel expansion (`TUBesselQiSrc::CalculateAndStoreQiz`, src lines 292–296) puts r in the
    coordinate slot t and z in y, while the disc sources put r in x. The halo formula uses sqrt(t²+x²+y²+z²), correct
    for either slot assignment. Also noted in the source: `Ni_PrimContribInHalo_Yiz` makes the z-integration count odd
    with `if (!n_z % 2)`, which never fires. The DM path of V3.5 is unvalidated (USINE lists DM for antinuclei on its
    V4.0 wish list), so a DM physics check precedes any DM fit (proposed rule below);
  - declared per-set antiproton tables (`declared:<sha256>:<absolute path>` in `antiproton_*_set`). Each digest is
    checked at translation and at run, and listed in the run record (`input_manifest`, `declared: true`).
- *Escalation 74 condition, tested:* without a dark-matter block or a declared table, a request translates, renders
  and records bit-identically to 0.7.0. `tests/examples/test_pbar_dm_search.py` checks this against digests written
  from the 0.7.0 tree (run worktree crflux-p2-run1 at 0b8d141f4, adapter tree equal to 27e791cb2) for four cases:
  the three P2-R1 transports (1D raised, 1D default, 2D raised; with HEP_USINE_DATA) and the provider's default B/C
  transport. The same module tests the DM refusal in 1D, the formulas (evaluated independently) and the declared
  digests. 13 tests OK.
- *Regression set at 593afa2c1 (login node, threads pinned):*
  - test_crflux_job OK; its live-case count is unchanged;
  - propagation_fit m1, n1, n2, n2_breaktoys and p1 OK;
  - check_packaging ok.
  - Failing, all expected until the 0.8.0 gate result is recorded:
    - the registry refuses usine because `modulation.conformance.result.provider_version` is 0.7.0. This affects
      propagation_fit, g1 and g3, test_provider_g3, and three EmulatorProviderConformance and two declaration tests
      of test_cr_propagation. It is the interim state N2 had at 0.7.0;
    - three literal assertions `"0.7.0"` in `tests/adapters/test_cr_propagation.py` (lines 2079, 3474, 3674). That
      file is not P2's, so they are escalated, not edited.
- *Literature (hep-citations, D4 reads, 2026-12-01).* Read:
  - https://inspirehep.net/api/literature?q=arxiv:1012.4515;
  - https://arxiv.org/abs/1012.4515 and https://arxiv.org/e-print/1012.4515v4 (PPPC 4 DM ID, Cirelli et al.,
    JCAP 03 (2011) 051, erratum JCAP 10 (2012) E01);
  - https://inspirehep.net/api/literature?q=t%20CosmiXs;
  - https://arxiv.org/abs/2312.01153 and https://arxiv.org/e-print/2312.01153v1 (CosmiXs, Arina et al.,
    JCAP 03 (2024) 035).

  What they give:
  - PPPC eq. (1) gives the NFW and Einasto forms the translator writes. Its profile table: NFW r_s 24.42 kpc;
    Einasto α 0.17, r_s 28.44 kpc; r_sun 8.33 kpc, ρ_sun 0.3 GeV/cm³;
  - PPPC eq. (11): Q = ½ (ρ/M)² Σ_f ⟨σv⟩_f dN^f/dK for self-conjugate DM, dN per annihilation. This is f = ½;
    Dirac DM takes a further factor ½ (Sec. 5);
  - neither paper has arXiv ancillary files. The PPPC tables are distributed at www.marcocirelli.net/PPPC4DMID.html
    and the CosmiXs tables at github.com/ajueid/CosmiXs. Both hosts are outside D4, so the download is a consent
    request (NEEDS_CONSENT), and no table has been fetched;
  - not verified: whether x in the PPPC antiproton table is K/M or E/M. It is labelled d ln N/d ln x and must be
    checked on the table itself before conversion.
- **Rule P2-R2: the usine 0.8.0 conformance gate (committed before its freeze).**
  - What: `tools/crflux_job.py conformance usine` (`tools/provider_registry.py --conformance` on the usine
    declaration), as N2 ran it at 0.7.0 (Slurm 8055449). The reference point and observables are those of
    `modulation.conformance`, and the tolerance is the declared 1e-3.
  - Campaign: `conformance-0.8.0`, 1 chunk, `edr2-al9_short_serial`, 1 CPU, 2000 MB, 01:00:00, max_attempts 1. It is
    frozen from a run worktree at this commit (descending from ef5c819e8) and requested as P2's first request after
    the change, before any fit.
  - On a pass, the result (max relative deviation, nodes, provider_version 0.8.0) is written into the usine
    `modulation.conformance.result` and the description, as 2468a09bb did. On a fail, P2 stops and reports.
  - Runs: 2 USINE runs, counted against the P2+R2 ceiling.
- *Proposed, not frozen (needs the spectrum table and a committed rule): P2-R3, a DM-source physics check.* At the
  P2-R1 2D point, run DM on and off at two ⟨σv⟩ values. Pass means all of: linearity of the p̄ excess in ⟨σv⟩ to
  1e-6; a zero-⟨σv⟩ run equal to the background; and the excess compared with an independent semi-analytic thin-disc
  2D calculation (`Ni_PrimContribInHalo` formulae) within a tolerance committed first.

**Resumption 2 (2026-12-02): gate result, 1D bench, DM tables and rule P2-R3.**
- *Gate P2-r4 (Slurm 8099635_0, hpa-wn29, short_serial).* COMPLETED 0:0, 45 s, MaxRSS 90 MB (batch step). `crflux_job.py
  conformance usine` at the declared reference point: passed, largest relative deviation 4.1681e-5 over 390 nodes
  (tolerance 1e-3), provider_version 0.8.0; collected with `batch_campaign.py status`. Recorded in the usine
  `modulation.conformance.result` and description (21f356f2a), as 2468a09bb did at 0.7.0.
- *Regression after the record (login node, threads pinned, TMPDIR private):* `tools/provider_registry.py --check` ok;
  test_provider_g3 OK (19); propagation_fit, g1, g3, m1, n1, n2, n2_breaktoys, p1 OK; test_crflux_job OK (37);
  test_pbar_dm_search OK; test_cr_propagation 179 tests, 3 failures, exactly the three `"0.7.0"` literals of
  escalation 75 (test_numerics_change_the_cache_key, test_versions, test_declaration_serves_pbar_and_pbar_over_p),
  which the orchestrator updates at P2's merge. check_naming pass; check_packaging ok; workflow_check diff ok.
- *Code-safety notes of the P2-r4 approver, fixed (3026b3d80) before any run uses these paths.* The DM table is read
  once and converted from the bytes whose digest is checked; a declared antiproton table is read once before the run,
  checked, and those bytes are written into the run directory (`declared/<role>/<name>`), which `usine.init.par`
  names, so USINE reads exactly the bytes the record lists. The same commit lets the DM spectrum support ignore zeros
  outside the run's antiproton energies (`antinuc_min` to the grid top; recorded as `support_range_gev`, re-checked at
  render), because the published tables have isolated zeros there (below). No version bump: no 0.8.0 run has used a
  dark-matter block or a declared table, so no cached or kept output differs; requests without them are unchanged
  (bit-identity test) and the gate does not use these paths. Tests: 20 in test_pbar_dm_search.
- *1D bench c0001 and c0002 (request P2-r2, Slurm 8099650_0/_1, hpa-wn26, moderate_serial).* Both COMPLETED 0:0, 11 s
  and 10 s; provider wall 7.3 s and 6.4 s (c0000: 7.7 s). Slurm MaxRSS 4.7 MB and 3.1 MB is not a measurement (the
  accounting samples every 30 s; c0000's 34 MB is the usable figure). Normalisation: all three runs reach the sought
  precision at the 4th attempt (final Max(Delta q)/q 2.2e-16, 2.2e-16 and 2.5e-14), no "convergence not reached"
  warning, so the F1Cb-style log bound is 0. Comparison (`$CRFLUX_OUT/p2/bench/bench-1d.json`, scratch analyser
  `$CRFLUX_OUT/p2/scratch-tools/analyse_bench.py`):
  - c0001 vs c0000 (D0 × (1 + 1e-6)): d ln y / d ln D0 is −1.22 to −0.54 for p̄/p, −1.51 to −1.00 for p̄, −0.60 to
    −0.29 for p and −0.40 to −0.15 for He, smooth over bins (largest second difference 0.044). Run-to-run noise at a
    1e-6 step is therefore far below 1e-6 relative at this point (N2's jitter is at design-scale moves, not here);
  - c0002 vs c0000 (default against raised numerics): largest |Δ|/value 2.6e-3 for p̄/p (RMS 1.1e-3), 2.3e-3 for p̄,
    1.4e-3 for p and 9.4e-4 for He. The default grid is not used for fits (escalation 49).
  c0003 (2D) is re-requested as a one-chunk pilot (below).
- *Literature (hep-citations; D4 read, 2026-12-02T00:04:21Z).* `https://arxiv.org/e-print/1012.4515v4` (source,
  sha256 0f1e8eff…8700), read at the page level:
  - Sec. 3 (art.tex lines 709–714) defines x = K/M_DM, K the kinetic energy of the final-state particle; the Summary
    item 1 (line 2174) writes "x = E/M_DM". The two disagree, so the table decides (below);
  - halo parameters (lines 282–283, 298): NFW r_s 24.42 kpc; Einasto α 0.17, r_s 28.44 kpc; r_sun 8.33 kpc,
    ρ_sun 0.3 GeV/cm³ (as recorded in resumption 1). Central smoothing (line 1196): PPPC replaces a divergent
    profile below r_crit = 0.5 kpc keeping the number of annihilations, and cuts Einasto at r_crit/10.
- *Downloads (maintainer consent 2026-12-01, read-only, no other host).* Kept unmodified and read-only in
  `$CRFLUX_OUT/p2/dm-tables/raw/`:

  | URL | accessed (UTC) | sha256 of the download |
  |---|---|---|
  | http://www.marcocirelli.net/PPPC4DMID.html | 2026-12-02T00:04:37Z | 1476c7a37a7409cdc37c31a12ec45e077c6acd4eccee33c39372f85e76640698 |
  | http://www.marcocirelli.net/PPPC4DMID/AtProduction_antiprotons.dat.zip | 2026-12-02T00:04:54Z | d5ee5955fc0623e678d11356a26aa0407fd14094086284e3fc6cbf75459f1e4f |
  | http://www.marcocirelli.net/PPPC4DMID/AtProductionNoEW_antiprotons.dat.zip | 2026-12-02T00:04:57Z | 6bdaafb0305f36f516f195d96936d9c0015d3e5af1866e142a6317063a909786 |
  | https://github.com/ajueid/CosmiXs.git (shallow blobless clone, commit d865f6b31c87455bbc2a2b11fdd7b358868bf90d), `README.md` | 2026-12-02T00:05:31Z | 4fe31ebba86e1db7bfe3b96e46f39841c1989f8cbf35719312c304f39e6b7f88 |
  | same clone, `Data/AtProduction-AntiP.dat` (git blob 4731d9c5f6c6…) | 2026-12-02T00:05:31Z | 891f3154870270ae0e82bd9245dc480b7b10ed1d57852da1d6483a6e3acf5c72 |

  Extracted: `AtProduction_antiprotons.dat` sha256 b48afca4259ee05b293460e1bd85a545e419ef5f340b4056fd66d9bfce7c1624
  (62 masses 5 GeV–100 TeV, 179 log10 x points, 28 channels); the NoEW table was downloaded but is not used. No code
  from either source was run.
- *x is K/M_DM (settled).* The PPPC website describes the tables as dN/dLog10 x per annihilation without defining x.
  On the table: for M_DM = 100 GeV the bb̄ column is positive down to log10 x = −7.65, and for 1 TeV down to −8.4,
  while x = E/M_DM ≥ m_p/M_DM would end at −2.03 and −3.03. So x = K/M_DM, as Sec. 3 defines it; the Summary's
  "E/M_DM" is loose wording. CosmiXs README (line 79): "the fraction x -- defined as the kinetic energy divided by the
  DM mass", spectrum dN/dlog10(x). Both match the provider's `x_definition` "E_k/m".
- *Converted tables (`examples/pbar-dm-search/convert_dm_channel_table.py`, 917165ac3; values unchanged).* In
  `$CRFLUX_OUT/p2/dm-tables/`, read-only:

  | file | channel | masses | sha256 |
  |---|---|---|---|
  | pppc-pbar-b.json | PPPC b (bb̄) | 62 | 8ef31cca41663b38d6797555a83bf2a15008f8fecd978e9039fc5d1835918653 |
  | pppc-pbar-W.json | PPPC W (W⁺W⁻) | 62 | 3ae66a0aff918210c4e597325b325e44cc371975fe2d8a17c98476e1641a368b |
  | cosmixs-pbar-b.json | CosmiXs b | 64 | beeea17161e905a02174fc980fbbfd2010bd229f8108ea16acba8b3fbda1eefc |
  | cosmixs-pbar-W.json | CosmiXs W | 64 | 0615da8df74c0ae10779f8363478cdc8d2d73808d785181b50e32702025be981 |

  Every non-zero row of the four translates offline in a 2D request (P2-R1 2D point, support range 0.05–2512 GeV).
  Isolated zeros sit at K < 1e-3 GeV (8-decimal rounding in PPPC, Monte Carlo statistics in CosmiXs) and in one
  CosmiXs bb̄ row at K = 6.7 TeV (M 8 TeV); they are outside the run's antiproton energies and are cut, not
  interpolated over. Multiplicity per annihilation (PPPC): bb̄ 10 GeV 0.30, 10 TeV 8.6; W⁺W⁻ 100 GeV 1.40, 1 TeV 1.95.
  The PPPC grid's top point x = 1 is non-zero although K ≤ M_DM − m_p; it is kept as published (its value is below 3e-6 of
  the row sum at 10, 100 and 1000 GeV) and named as a limit.
- *Dark-matter template families (P2's choice, from PPPC Sec. 2).* Halo: NFW (r_s 24.42 kpc) and Einasto (α 0.17,
  r_s 28.44 kpc), ρ_sun 0.3 GeV/cm³ at r_sun 8.33 kpc; annihilation_factor 1/2 (self-conjugate DM, PPPC eq. 11).
  Channels: bb̄ and W⁺W⁻. Masses: the table's own grid (no interpolation in mass). Spectrum model: PPPC primary,
  CosmiXs as the model alternative (a stated spectrum systematic).
- *Core radius (P2's choice).* NFW r_core = 0.1 kpc; Einasto r_core = 0.05 kpc (PPPC's r_crit/10; Einasto is finite at
  R = 0, so the cut changes little). Reason for 0.1 kpc: the translator's core is flat (ρ(R < r_c) = ρ(r_c)) and does
  not keep the number of annihilations, as PPPC's smoothing does. For NFW it removes a fraction 0.0098 of the
  annihilations inside 20 kpc at r_c = 0.1 kpc (0.0049 at 0.05, 0.048 at 0.5; numerical integral of ρ², scipy quad),
  an upper bound on the effect at the Sun because propagation weights the Galactic centre down. 0.1 kpc is 5 steps of
  USINE's radial integration grid (Rmax 20 kpc, Nr 1000, `qi_..._Rmax20.000kpc_Nr1000.dat`), so the core is resolved.
  r_core 0.5 kpc (PPPC's r_crit) is run once as a stated systematic (P2-R3 run F).
- **Rule P2-R3: dark-matter source physics check (committed before its campaign; no DM fit before it passes).**
  - *Why:* the V3.5 halo path for antinuclei is unvalidated (resumption 1), and 0.8.0 adds its inputs.
  - *Point:* the P2-R1 2D transport (c0003: cylinder-2d, L 10 kpc, R 20 kpc, h 0.1 kpc, BIG transport and N2's D′
    point, raised numerics). DM block: PPPC bb̄, M 100 GeV, NFW r_s 24.42 kpc, r_core 0.1 kpc, ρ_sun 0.3 at 8.33 kpc,
    annihilation_factor 0.5, the declared `pppc-pbar-b.json` (sha256 8ef31cca…8653).
  - *Runs (one USINE run each; 8 runs, at most 16 with 2 attempts):* A ⟨σv⟩ 0; B 3e-26 cm³/s; C 6e-26; D and E the
    comparison point (V_A = 0 and `species.pbar_tertiaries` false, all else as above) with DM at 3e-26 (D) and without
    the DM block (E); F as B with r_core 0.5 kpc; G as B with `cosmixs-pbar-b.json`; H as B with Einasto (α 0.17,
    r_s 28.44 kpc, r_core 0.05 kpc). The no-DM reference for A–C is c0003.
  - *Pass means all of:*
    (a) zero source: |A/c0003 − 1| ≤ 1e-6 in every p̄ and p̄/p bin;
    (b) linearity: |(C − c0003)/(B − c0003)/2 − 1| ≤ 1e-5 in every p̄ bin where (B − c0003)/c0003 ≥ 1e-4;
    (c) independent solution: the excess D − E of the p̄ LIS agrees with a semi-analytic steady-state 2D thin-disc
    Bessel–Fourier solution (diffusion with the run's K(R) as written in translation.json, constant V_c away from the
    disc, annihilation on H and He in the disc with USINE's Donato01 annihilating cross sections, no energy losses, no
    reacceleration, no tertiaries; same ρ² with the same core, same channel spectrum, same normalisation q) to
    |ratio − 1| ≤ 0.05 in every p̄ bin with 10 ≤ K ≤ 100 GeV. Below 10 GeV the energy losses USINE requires for
    antiprotons make the two differ; that range is reported, not judged. The solution's formula is taken from a cited
    source checked with hep-citations, and its code (in `examples/pbar-dm-search/`, with tests of its known limits) is
    committed before the verdict.
  - *Reported, not judged:* F/B (core), G/B (spectrum model), H/B (halo family) excess ratios per bin; B − c0003 against
    the 1D background (the 1D-to-2D systematic of escalation 74 (1) uses c0003 vs c0000).
  - *On a fail:* stop and report; no DM fit, R2 is told.
  - *Not a fit* (§0.13 item 8). The campaign is frozen from a run worktree at a commit containing this rule, after the
    c0003 pilot gives the 2D resources; it is new code (usine 0.8.0 DM path), so its first request is a one-chunk
    pilot.
- *c0003 as a pilot (P2-r3 was rejected on approval item 5).* Re-requested as `P2-r5-p2-bench-pbar-2d-pilot`: the
  campaign's own pilot config `$CRFLUX_OUT/p2/batch/p2-bench-pbar.json` (config_sha256 b1f580eb…9734, D16 pilot defaults:
  edr2-al9_short_serial, 1 CPU, 2000 MB, 01:00:00, max_attempts 2), bundle 0a771449…9cb2 (verify-bundle identical),
  `submit --pilot --chunks c0003`, dry run after s002: s003, plan_digest
  19dc524d1b4cae292df29f9e33548b51fc848a8930940316b50a5e0c25fe2dc0. If it times out or runs out of memory, a resubmit
  request raises the resources from that recorded failure. Campaign limits 8 jobs / 8 core-h: used 3 jobs and
  0.009 core-h, so a second 1 h attempt still fits.
- *Runs so far (D7, P2+R2 ceiling 5000):* 5 used (bench 3, gate 2). Requested now: at most 2 (c0003 pilot).

**Resumption 3 (2026-12-02): the 2D bench, the integration merge and the P2+R2 run budget.**
- *2D bench c0003 (request P2-r5, Slurm 8099779_0, hpa-wn33, edr2-al9_short_serial).* COMPLETED 0:0 at the first
  attempt; Slurm elapsed 343 s, provider wall 338 s (44 times the 1D run's 7.7 s); MaxRSS 382 MB (batch step; a real
  reading, the job outlived the 30 s accounting sample). Collected with `batch_campaign.py status`
  (`$CRFLUX_OUT/p2/batch/p2-bench-pbar-status-3.json`); the campaign is complete (4 of 4 chunks).
  - Normalisation log: sought precision reached at the 4th attempt, final Max(Delta q)/q 4.4e-16, no "convergence not
    reached" warning; the F1Cb-style bound is 0, as for c0000–c0002.
  - Caveat, 2D only: the log has 200 warnings "Precision eps=0.000000 (for tertiary numerical integration) not reached
    for 1H-BAR for all Ekn in range [2.512e+03,3.162e-01]" (`TUModel2DKisoVc.cc` line 929 prints it per Bessel
    order with eps in `%f`, so the printed 0.000000 is the 1e-9 tertiary precision; the message names
    TUModel1DKisoVc but comes from the 2D code). Each tertiary iteration itself converges ("reached after 4
    iterations"). The 1D runs have no such warning. Its effect is not bounded by this run; it bears only on the 2D
    runs (the dark-matter component and R2), below a few GeV where tertiaries matter, and is carried as a stated
    limit of the 2D runs.
  - Resources for 2D runs from this pilot: 1 CPU, 2000 MB, 00:30:00 (five times the measured time).
- *1D-to-2D difference at the same transport (c0003 / c0000 − 1; the stated systematic of escalation 74 (1)).*
  Scratch analyser `$CRFLUX_OUT/p2/scratch-tools/analyse_bench_2d.py` (sha256 5586833a…3e5b), output
  `$CRFLUX_OUT/p2/bench/bench-2d.json` (sha256 51036892…4e94). The 2D model is lower in every bin:

  | observable | bins | range of 2D/1D − 1 | at 10 GV | at 100 GV | largest |
  |---|---|---|---|---|---|
  | p̄/p | 58 (1–525 GV) | −0.195 to −0.323 | −0.227 | −0.247 | −0.323 at 1 GV |
  | p̄ | 58 | −0.261 to −0.364 | −0.301 | −0.320 | −0.364 at 1 GV |
  | p | 72 | −0.061 to −0.104 | −0.096 | −0.097 | −0.104 at 1130 GV |
  | He | 68 | −0.024 to −0.102 | −0.062 | −0.088 | −0.102 at 1800 GV |

  Reading: at fixed K0, δ and L the 2D model's radial boundary (R 20 kpc) and radial source distribution remove
  10% of p and 30% of p̄ (abundances are point parameters here, so nothing is renormalised). Above 2 GV the p̄/p shift
  is nearly flat (−0.205 to −0.248, a 4% tilt); below 2 GV it reaches −0.32. This is large compared with the p̄/p data
  errors (a few %), so a 1D transport point is not the 2D-equivalent point. Consequences for P2:
  - the background (p̄/p, p̄, p, He) stays 1D (BIG, SLIM), consistent with B/C (F1C) and N2;
  - the DM component is the 2D excess (DM on − DM off, both 2D at the 1D transport point), nominal as decided;
  - stated systematic: the ratio-scaled template (2D excess × p̄_1D / p̄_2D, bin by bin), which treats the geometry
    loss as common to secondary and DM p̄. It costs no run (the 2D DM-off run exists at every DM design point). On the
    present bench it changes the DM normalisation by 26–36% (about 4% in shape above 2 GV): mostly a rescaling of
    ⟨σv⟩, little effect on local significance. Both are reported; the ⟨σv⟩ values carry it.
- *Integration merge (2b681038c).* Integration 9fbb50002 (E2 merged at ba2d67dd7) merged into the branch, never a
  rebase. adapter.json merged without conflict: adapter 0.4.0 and `dragon2-leptons` 0.1.1 from integration, usine
  0.8.0 from P2. `tests/adapters/test_cr_propagation.py` is integration's (usine literal "0.7.0", escalation 75).
  CHANGELOG and VALIDATION: both sides kept. Regression after the merge (login node, threads pinned, TMPDIR private,
  HEP_USINE_DATA set): `provider_registry.py --check` ok (usine 0.8.0, dragon2 0.4.0, dragon2-leptons 0.1.1,
  emulator 1.0.0); all eight propagation_fit modules OK; test_provider_g3 OK (19); test_crflux_job OK (37);
  test_pbar_dm_search OK (20, none skipped); test_cr_propagation 184 tests, 3 failures, exactly the escalation-75
  literals (test_versions, test_declaration_serves_pbar_and_pbar_over_p, test_numerics_change_the_cache_key).

**Run budget for P2 and R2 (card step 4, D7), derived from the benchmark. Escalated as kind `budget`; no production
campaign before the maintainer's answer.**
- *Arithmetic:* `$CRFLUX_OUT/p2/scratch-tools/budget_p2r2.py` (sha256 1c3d841c…f84a), output
  `$CRFLUX_OUT/p2/bench/budget-p2r2.json` (sha256 3aa2bf19…aa09). Unit: one USINE run (D7).
- *Facts from the benchmark used:* one 1D run returns p̄/p, p̄, p and He (c0000); a DM template needs 2D runs, and
  the DM excess at a transport point is a DM-on run minus one DM-off 2D run (linearity in ⟨σv⟩ to be shown by P2-R3);
  small-step noise is far below 1e-6 (c0001), so central differences at 1σ are usable; 1D run 7–8 s, 2D run 340 s and
  0.4 GB, so core-hours (at most about 400 for any option below) and memory do not bind; runs do.
- *Transport route for P2-1 (route M).* Transport held at each family's F1C-R16 point (BIG r16-BIG-6, SLIM
  r17-SLIM-final), its full Fisher covariance block of the provider transport coordinates (as N2's design D′ uses
  for BIG) propagated to every prediction through the Jacobian (central differences at ±1σ of each whitened
  coordinate, 2 d_T + 1 runs, at the start and again at the best point). This is the card's "prior with the full
  covariance of the C2 posterior", marginalised in its linear form; it is never a Gaussian on δ alone, and a test in
  propagation_fit refuses a transport covariance that does not cover every constrained transport coordinate of the
  family with its off-diagonal terms (P2-1). The linear form is checked by held-out direct runs at random points of
  the ±2σ transport ball. BIG's V_A has no Fisher σ (unconstrained in F1C); as in N2's 8×8 block it is held at its
  point and not marginalised, and its Jacobian column (step: the F1C reviewer's conditional σ, 1.37 km/s) is computed
  and reported; it is counted in d_T. Route J (transport free with that prior, joint fit) costs about 22 000 runs
  (below): not proposed.
- *Source coordinates (step 1).* Five free: gamma_inj_H, gamma_inj_He, delta_gamma_inj, ln abund_H, ln abund_He,
  starting at N2's D′ point (trial 2.1), N2's Fisher matrix as the design scale; R_break_inj fixed at its 2000 GV
  bound (stated); p and He data in P2's likelihood through N2's fit-ready records (escalation 64 (b)), gate conditions
  generated at P2's own start point.
- *Counting (per family f, d_T = 6 for BIG and 4 for SLIM, d_S = 5):*
  - background design per cross-section set: 2(2 d_T + 1) Jacobian runs + (d_S + 1)(d_S + 2) = 42 quadratic-design
    runs + 9 held out (at least 20%); X = 2 cross-section sets with runs (the shipped set and one declared per-set
    table, escalation 74 (2));
  - verdicts (nominal combination): the committed whitened stencil 2n² + 1 = 51 for the background-only fit and for
    the best-mass DM fit; worst case 3 verdict iterations each plus the F1C-R11 response-surface fallback (3 rounds of
    42);
  - DM design: (2 d_T + 1) points plus 20% held out (BIG 16, SLIM 11), each with 1 DM-off 2D run plus one DM-on 2D
    run per (halo, channel, mass) in the design; centre-only templates at the best transport point;
  - P25 combinations: 8 per family (2 cross-section sets × 2 covariance models × 2 modulation models), each best point
    checked by direct runs (1 background, 3 DM);
  - P2-R3: 8 runs (at most 16); used so far: 6 (bench 4, gate 2);
  - toys, restarts and the P2-4 and P2-5 forced tests: through the emulator or a mock provider, no runs;
  - worst case: verdicts at the cap and 10% of runs retried once. The hard bound with every run retried (max_attempts
    2) is listed too; approval item 6 reserves it per campaign, not for the whole budget.
- *R2's share (Setup 1, all 2D):* d = 4 free transport coordinates (K0, δ, η, V_a; L 4 kpc and V_c 0 fixed; φ0, φ1
  fit-side): 30 + 6 held-out design runs; verdicts for the two no-DM fits (with and without correlations) and the two
  best-mass DM fits (DM on and off), 198 expected (954 at the cap); bb̄ DM design 11 points × (1 + masses). With the
  13-mass grid plus the 8 PPPC masses in 60–150 GeV (21 masses, dense where Setup 1's m_DM lies): 476 expected,
  1232 worst. With all 53 PPPC masses: 828 and 1584.
- *Options (totals include the 6 used, P2-R3 and R2 at 21 masses):*

  | option | DM templates | P2 expected / worst | total expected | total worst | hard bound |
  |---|---|---|---|---|---|
  | A full | bb̄ (53 masses) and W⁺W⁻ (43, M ≥ 90 GeV), NFW and Einasto over the design | 6155 / 7067 | 6645 | 9151 | 16620 |
  | B bb̄ over the design | bb̄ 53 masses, NFW over the design; Einasto bb̄ and NFW W⁺W⁻ (full grids) at the best transport point only; CosmiXs and r_core 0.5 kpc on the 13-mass grid at that point | 2262 / 3174 | 2752 | 4869 | 8834 |
  | C reduced grid | bb̄ 13 and W⁺W⁻ 9 masses, NFW and Einasto over the design | 1863 / 2775 | 2353 | 4430 | 8036 |
  | J joint route | as A with transport free (quadratic designs in 11 and 9 dimensions) | 21972 / 25192 | 22462 | 29089 | 52870 |

  The 13-mass grid is 10, 20, 30, 50, 100, 200, 300, 500, 1000, 2000, 3000, 5000 and 10000 GeV (W⁺W⁻ from 100 GeV).
  Each further cross-section set adds 77 (BIG) + 69 (SLIM) = 146 runs.

**Resumption 4 (2026-12-02): the approved cap, the P2-r6 fix, and rules P2-R4 and P2-R5.**
- *Approved run cap (decisions.md, maintainer answer to escalation 76).* P2+R2 cap **5000** runs, scope **option B**
  of the derivation above (expected 2752, worst 4869; R2's share 476 expected, 1232 worst). bb̄ at all 53 PPPC masses
  with NFW over the transport design; Einasto bb̄ and NFW W⁺W⁻ on their full grids at the best transport point only;
  CosmiXs and r_core 0.5 kpc on the 13-mass grid at that point. Routes (a) N2 p/He by the same fit (N2's limits and
  a p-covariance ×1.85 systematic), (b) P2-1 by route M with a refusal test, (c) the DM families, (d) the emulator-pbar
  plan with its declared accuracy committed before training (rule P2-R5 below), the 1D background with the 2D DM
  excess, the ratio-scaled template systematic and the 2D tertiary-precision warnings: accepted as proposed (CP1
  notices). Limit (CP1): the W⁺W⁻ and Einasto templates carry no transport covariance. P2 reports BLOCKED before any
  request whose projected P2+R2 total exceeds 5000; P2-5's forced test stops at this cap. Used so far: 6 runs.
- *P2-r6 rejected (approval item 3).* The P2-R3 request generator copied the bench base item, so all 8 items named
  provider_version 0.7.0 while the run tree registers usine 0.8.0 (`core/provider/runner.py` evaluate() refuses with
  provider-version-mismatch before any run). Fixed in the scratch generator
  `$CRFLUX_OUT/p2/scratch-tools/make_p2r3_requests.py` (sha256 da24df96…e6b): provider_version 0.8.0, and an assertion
  that every item's provider_version equals the version in the registry written by the run worktree's own
  `tools/provider_registry.py --write` (a registry with usine 0.7.0 makes it fail; checked). Regenerated as a new
  campaign `p2-r3-dm-check-r2` (the rejected `p2-r3-dm-check` is left as it is, never requested): requests sha256
  2efad51c…3d, items equal to the rejected list except provider_version; frozen from run worktree crflux-p2-run3
  (d202ce60e, unchanged): bundle 36a78d4c…906, config a22ad10e…b35, verify-bundle identical, check-config ok,
  check-site ok. Offline (no USINE) with `$CRFLUX_OUT/p2/scratch-tools/offline_check_requests.py` (sha256
  7f4ca519…45b) at run3: check_request, request_refusal, point_refusal and the usine translation pass for all 8 items.
  Rule P2-R3 is unchanged.
- **Rule P2-R4: first background design campaign `p2-bg-design-1` (1D, no DM; committed before its freeze).**
  - *Why:* route M needs the transport Jacobian at the start point of each family, and the emulator-pbar background
    needs a source design (escalation 76 (b), (d)). It does not depend on P2-R3 (no DM block).
  - *Generator:* `$CRFLUX_OUT/p2/scratch-tools/make_p2_bg_design.py` (sha256 b0b3256d…e21c) writes the request list
    (sha256 e183201b…69f5, 135 items, one USINE run each) and the design record
    `$CRFLUX_OUT/p2/designs/p2-bg-design-1.design.json` (sha256 f4f4ec43…3631: Σ_T, Σ_S, whitening matrices, every
    point's z and role).
  - *Start point:* sources at N2's D′ estimate (Newton trial 2.1; R_break_inj 2000 GV fixed, the heavier abundances
    and gamma_inj at N2's values); transport at BIG's F1C-R16 point (r16-BIG-6) and SLIM's (r17-SLIM-final, its
    transport block with V_A = V_c = 0); shipped cross-section set; raised numerics; base item 0 of the P2-R1 bench
    (which is BIG at exactly these values). The 12C→11B nuisances keep each family's F1C values (no effect on p̄, p, He).
  - *Transport (T, route M):* Σ_T is the block of inv(fisher_full) of the family's F1C record over its constrained
    provider coordinates (BIG: ln D0, δ, V_c, R_break, δ_below; SLIM: ln D0, δ, R_break, δ_below), marginal over V_A,
    φ and the 12C→11B nuisances, as N2's design D′; it reproduces the recorded σ's (checked in the generator). Points:
    the centre and ±h along each eigen-direction of Σ_T, h = 1 unless the step leaves the provider's declared domain,
    then 0.98 × the feasible fraction (BIG direction 4, the V_c-dominated one: h₊ = 0.333, because V_c ≥ 0 and V_c
    is 0.34 σ above 0). BIG adds V_A ±1.37 km/s (held; its column reported). Runs: BIG 13, SLIM 9 (2 d_T + 1).
  - *Transport held out (TH):* ceil(0.2 (2 d_T + 1)) points (BIG 3, SLIM 2), uniform in the ‖z_T‖ ≤ 2 ball inside the
    declared domain (BIG ΔV_A uniform in ±2.74 km/s), sources at the centre. They check route M's linear form.
  - *Sources (S):* z_S whitens Σ_S = 4 × the block of inv(fisher_full) of N2's D′ result (stages/mrs-7) over
    gamma_inj_H, gamma_inj_He, delta_gamma_inj, ln abund_H, ln abund_He (twice N2's marginal Fisher σ, so that the
    ×1.85 p-covariance systematic and the SLIM family's shift stay inside |z_S| ≤ 3; if a fit leaves it the emulator
    refuses, and a re-centred design is a new rule and request). Domain: |z_S,i| ≤ 3, delta_gamma_inj in [0, 1] (the
    usine injection break only hardens, context-after-n2: δγ < 0 is not a softening, so P2 bounds δγ ≥ 0, 1.4 σ below
    N2's value), and the declared domain. Training: the 16 corners of the 2^(5−1) fraction (E = ABCD) and the 10 axial
    points at |z| = 3, pulled toward the centre along their ray to 0.98 × the feasible fraction when outside (recorded
    in each label; 18 of 26 are pulled, by δγ ≥ 0), plus 15 scrambled-Sobol points (seed 2026120211) in the domain.
    Held out (SH): 11 scrambled-Sobol points (seed 2026120212). Transport at the centre.
  - *Joint held out (J):* 2 per family, sources as SH (seed 2026120213) and transport as TH: they check the additive
    form of the emulator.
  - *Totals:* BIG 70 runs (13 T, 3 TH, 41 S, 11 SH, 2 J), SLIM 65 (9, 2, 41, 11, 2); held out 16/70 and 15/65 (≥ 20%).
    The roles are fixed in the design record before any output exists.
  - *Campaign:* `p2-bg-design-1`, provider-batch, chunk size 1, edr2-al9_moderate_serial, 1 CPU, 2000 MB, 00:15:00
    (bench: 1D run 7–11 s, 34 MB), max_attempts 2, at most 270 runs. Not a new kind (the 1D provider-batch runs of
    P2-R1 at 0.7.0; usine 0.8.0 without a DM block is bit-identical to 0.7.0 and its gate passed), so no pilot is
    proposed; the approver may ask for c0000 as one. Offline at the freeze tree, all 135 items pass check_request,
    request_refusal, point_refusal and the usine translation.
  - *Budget:* used 6 + P2-R3 at most 16 + this at most 270 = 292 worst, far below 5000; inside option B's background
    design line (expected 77 BIG + 69 SLIM per cross-section set, Jacobians at start and best point).
  - *Not a fit* (§0.13 item 8): no minimisation; the outputs feed rule P2-R5 and the route-M covariance J Σ_T Jᵀ.
- **Rule P2-R5: declared accuracy of `emulator-pbar` (committed before any training; escalation 76 (d)).**
  - *Model (background, per family and cross-section set):* in the logarithm of each bin's prediction (p̄/p, p̄, p, He
    on the data bins), a full quadratic in z_S (21 coefficients, least squares on the S points and the centre) plus a
    linear term in z_T (and ΔV_A for BIG) whose coefficients are the three-point derivatives at the centre from the T
    points (unequal steps allowed); the diagonal curvature along each transport direction is reported as a diagnostic
    and not used. *DM template:* the DM excess is linear in ⟨σv⟩ (shown by P2-R3) and linear in z_T; its design comes
    with the DM campaigns' own rule.
  - *Held out:* the TH, SH and J points of P2-R4 (and ≥ 20% of any later design), chosen before outputs, never used
    in training or in choosing the model.
  - *Accuracy (pass needs every bin of every held-out point):* background |emulator − direct| ≤ 0.1 σ_data, σ_data the
    square root of the diagonal of the fit-ready record's total covariance in that bin (p̄/p, p, He; the p̄ flux is
    reported); DM |emulator − direct| / direct ≤ 5% in every bin where the direct excess is ≥ 1% of the background.
  - *Domain:* |z_S,i| ≤ 3, δγ in [0, 1], ‖z_T‖ ≤ 2 (BIG |ΔV_A| ≤ 2.74 km/s), inside the declared provider domain; any
    other point is refused (`check_surrogate_domain.py`, P2-6), never extrapolated.
  - *On a fail:* the emulator is not used for that family and set; it is reported with the failing bins; no
    retraining on the held-out points; a new design is a new rule and a new request within the cap. Route M's linear
    form (TH points) failing is reported as a limit of P2-1's transport marginalisation.
- *P2-R3 (c): the independent semi-analytic solution (committed before the verdict).*
  `examples/pbar-dm-search/semi_analytic_2d.py` (no USINE call, no provider import), tests in class
  `SemiAnalyticThinDiscSolution` of `tests/examples/test_pbar_dm_search.py` (28 tests OK with HEP_USINE_DATA set).
  - *Source (hep-citations, INSPIRE looked up 2026-12-02; arXiv LaTeX source read for these sections):* Barrau,
    Boudoul, Donato, Maurin, Salati, Taillet, A&A 388 (2002) 676, arXiv:astro-ph/0112486 (Barrau:2001ev), Sec. 4.2 and
    App. A: eq. (4) the diffusion equation, eq. (6) S_i and A_i, eqs. (7)–(8) N_i(0), eq. (A.3) the Bessel coefficients
    of the source, eq. (A.7) N_i(0) (equation numbers counted in the arXiv LaTeX). Cross-check: Donato, Fornengo,
    Maurin, Salati, Taillet, PRD 69 (2004) 063501, arXiv:astro-ph/0306207 (Donato:2003xg), eqs. (10), (14)–(17), which
    give the same N_i(0). Barrau's eq. (A.5) has a misprint (also noted in USINE's source) that does not affect (A.7).
  - *Formula:* N(r_⊙, 0, E) = Σ_i N_i(0) J0(ζ_i r_⊙/R), N_i(0) = (2/A_i) ∫₀^L e^{−V_c z/2K} sinh(S_i(L−z)/2) /
    sinh(S_i L/2) q_i(z) dz, S_i = √(V_c²/K² + 4ζ_i²/R²), A_i = 2hΓ + V_c + K S_i coth(S_i L/2), Γ = v(n_H σ_ann,H +
    n_He σ_ann,He); q_i the Fourier–Bessel coefficients of q = f⟨σv⟩(ρ/M)² dN/dE_k with the translator's flat core;
    Φ = βc N/4π. K(E), geometry, gas and the DM block are read from the run's translation.json; σ_ann from the
    Donato01 annihilating table USINE uses (not re-derived; the table's own reference is Donato et al. ApJ 563 (2001)
    172). No energy losses, reacceleration or tertiaries, so the comparison runs D and E have V_A = 0 and no tertiaries.
  - *Tests of known limits:* the 1D slab limit (R/L = 100) against the exact slab solution (1e-5); one Bessel mode
    against a numerical boundary-value solution with the disc jump (1e-6); Hankel projection of ρ² at r_⊙ (1e-4);
    100 vs 200 Bessel orders (≤ 2e-3); exact linearity in ⟨σv⟩ and 1/M²; units end to end (1e-4); the `compare`
    command's verdict and preconditions on synthetic tables.
  - *Stated limit:* USINE writes the LIS with 6 significant digits; for D − E this alone bounds the error at about
    0.05% at 10–30 GeV and up to 2.4% near 99 GeV (estimated with c0003 as a stand-in for E); `compare` reports the
    bound per bin. Minor numerical differences (USINE's Simpson end intervals, its 1000-point radial grid, the year
    definition) are below 1e-4 where estimated; the radial-grid effect of the 0.1 kpc core is not quantified.

**CRFLUX-P2 aux: P2-1/P2-4/P2-5 tests and emulator-pbar** (helper worker, branch `worktree-crflux-p2-aux` from
5a48f990d, 2026-12-02, environment env-slurm, login node, unit tests only; no provider run, no campaign). The
emulator-pbar part was withdrawn by the orchestrator (the main P2 worker owns it); this block covers P2-1, P2-4 and
P2-5 only. Nothing here touches `propagation_fit.py`; P2's driver calls these modules.
- *P2-1, transport-prior refusal (route M, escalation 76 (b)).* `examples/pbar-dm-search/transport_prior_check.py`:
  `transport_prior_problems(prior, family, reference=None)` and `require_transport_prior` (raises
  `TransportPriorRefused`), plus a CLI (exit 0 accepted, 1 refused, 2 unreadable). Families as in rule P2-R4: BIG
  constrained ln(D0_cm2_s), delta, V_c_kms, R_break_gv, delta_below with V_A_kms held (d_T 6); SLIM ln(D0_cm2_s),
  delta, R_break_gv, delta_below (d_T 4). Accepted: kind `covariance` over exactly the constrained coordinates, square,
  finite, symmetric (relative 1e-6), positive definite, every off-diagonal term present and non-zero, and, when the
  F1C reference block is given (`covariance_from_fisher_full`: inv(fisher_full) restricted, the Σ_T of
  p2-bg-design-1), equal to it within 1e-6 √(C_ii C_jj); or kind `joint-fit` with every constrained coordinate free.
  Refused: a covariance lacking any constrained coordinate (each one tested for both families), one lacking its
  off-diagonal terms (all zero, null, one pair zero, a sigma-only form, or an element altered against the reference),
  a held (V_A) or unknown coordinate, and a Gaussian on δ alone in any form (kind gaussian, a `sigmas` map, a 1×1
  covariance on delta). Zero is the "lacks" test because an inverse Fisher block has no exact zeros; the smallest F1C
  correlation is SLIM δ×R_break, 0.01, which a correlation threshold would wrongly refuse.
- *P2-4, loop limits.* `examples/pbar-dm-search/scan_limits.py`: `fit_mass_point`/`scan_masses` stop after 5 restarts
  (6 attempts) and report the mass with reason `restart-cap`; `run_toys` stops as soon as the failed toys exceed 2% of
  the planned toys (reason `toy-failure-limit`), counts a failed toy as exceeding the observed statistic
  (`p_conservative`) and reports `p_failed_excluded` beside it. Forced-failure test with a mock whose fits always fail:
  3 masses × exactly 6 attempts, all `restart-cap`; 1000 planned toys stop at the 21st failure (p_conservative 1, none
  left when excluded). A 200-toy case with 4 failures (= 2%, not more) completes with both p-values checked; a 5th
  failure stops it.
- *P2-5, run cap.* `run-cap.json` (format pbar-dm-run-cap/1) records the provisional 5000 and the approved cap 5000,
  approved_by maintainer, source decisions.md answer to escalation 76 (option B). `check_derived_budget` refuses a
  derived budget above 5000 without a maintainer cap that covers it, and any budget above the approved cap; a cap not
  approved by the maintainer or citing no escalation answer is not an approval. `RunBudget` charges runs before each
  provider call; `scan_transport_points` stops with a report (status stopped, reason run-cap, the refused call, runs
  used, runs not done) and, with preflight (default), reports a plan whose projected total passes the cap as blocked
  before any run. Runs per transport point: basis branch 1 + n_halo × n_basis (masses from the basis, no run);
  fallback 1 + n_halo × (1 + n_mass) (DM-off plus one DM-on run per mass). Forced tests with a counting mock provider
  in both branches: a cap of 6 used + 1.5 transport points stops at point 1, never passes the cap, and every run made
  was charged; preflight blocks with 0 runs; inside 5000 both branches complete. Derived 4869 (option B worst)
  accepted, 9151 (option A worst) refused against the recorded cap, 5001 refused with no cap.
- *Checks (TMPDIR private, threads pinned, Python 3.13):* `tests/skills/hep_statistics/test_pbar_dm_controls.py` 23
  tests OK; the other checks are listed in the hand-back report.
- *emulator-pbar (50d5fc377) and escalation 77 (1745eaf3d).* `assets/emulator_pbar_model.py` implements rule P2-R5
  as written: the held-out set is the design's declared roles, with n_heldout ≥ 0.2 × n_total; a model that fails is
  refused by the provider. `convert_design_record` applied to `$CRFLUX_OUT/p2/designs/p2-bg-design-1.design.json`
  (with V_A centre 69.138 km/s for BIG; V_A = V_c = 0 fixed for SLIM) reproduces every request point of p2-bg-design-1
  exactly. Held out: BIG 16 of 70, SLIM 15 of 65. Every point is inside the training domain. One interpretation was
  added and is stated in the code: a DM template with no bin where the excess is ≥ 1% of the background is untested,
  and it fails. Escalation 77 widened P2's files to the missing-dependency ARGS entry and one Tool-coverage sentence;
  test_cli_robustness is a common file. Tests: test_emulator_pbar 30, test_cli_robustness and
  test_adapter_missing_dependency 12, all OK. check_naming passes after 2130cb258.
- *Helper branch merged (eda43e435, worktree-crflux-p2-aux at 485ee75be; no rebase).* It brings
  `examples/pbar-dm-search/transport_prior_check.py` (P2-1), `scan_limits.py` and `run-cap.json` (P2-4, P2-5) and 23
  tests (test_pbar_dm_controls, OK after the merge).
  - *P2-1 on the real inputs:* Σ_T of both families in the p2-bg-design-1 design record passes
    `require_transport_prior` against the F1C records (r16-BIG-6, r17-SLIM-final): status passed, no problems.
  - *Reading of "stop when more than 2% of toys fail":* the denominator is the planned number of toys. `run_toys`
    stops as soon as the failed count exceeds 0.02 × n_planned. A fixed denominator keeps the rule from firing on the
    first few toys, and the stop can come no later than under a reading based on the toys run so far. Failed toys count
    as exceeding T_obs; the p-value with them excluded is reported too.
  - *Binding (committed rule):* the P2 fit driver, written before the first P2 fit and after p2-bg-design-1, calls
    `require_transport_prior` on each family's transport input before any likelihood is built. It also routes every
    provider or emulator call of the mass scan and the toys through `scan_limits` (`RunBudget(cap=5000,
    used=<runs used>)`, `scan_transport_points`, `run_toys`, `scan_masses`). Until then, only their tests exercise
    them.
- *p2-bg-design-1 (request P2-r8, Slurm 8100040; collected).* 135 of 135 chunks done at the first attempt, 135 USINE
  runs, every one passed. Wall time 8–23 s (median 12 s) on hpa-wn26. Normalisation: every run reached the sought
  precision at the 4th attempt (largest final Max(Delta q)/q 6.7e-16), with no "convergence not reached", so the
  F1Cb-style bound is 0. Collected with `batch_campaign.py status`
  (`$CRFLUX_OUT/p2/batch/p2-bg-design-1-status-1.json`).
- *P2-R3 pilot (request P2-r7, Slurm 8100049, c0001 = run B): ran, and FAILS the pilot judgement; no full request.*
  COMPLETED 0:0, 376 s, MaxRSS 356 MB, status passed (1 USINE run). Normalisation reached at the 4th attempt
  (4.4e-16), bound 0. The 200 2D tertiary-precision warnings of c0003 appear again. But the p̄ LIS equals the no-DM
  c0003 run exactly in all 553 nodes. USINE logged "SrcSteadyState sources => 1 (ASTRO=1, DM=0)" and set ASTRO_STD
  only: USINE V3.5 collects a subgroup's source names from the first value of each multi-valued parameter
  (`TUModelBase::SetClass_ModelBaseDepMembers`; `TUInitParEntry::GetVal()` returns `fVal[0]`), and usine 0.8.0
  wrote every DM_HALO line after ASTRO_STD's. Fixed in 5d84d939f (dark-matter path only): the DM_HALO Species line
  is written first. A test emulates USINE's discovery and finds both sources; requests without a DM block render
  unchanged (bit-identity test OK). The c0001 result is wrong and is not used; campaign p2-r3-dm-check-r2 is
  closed. How the version is handled (keep 0.8.0 under the 2026-12-02 conditions, or 0.8.1 with a re-gate) is
  asked of the orchestrator. Runs used: 6 + 135 + 1 = 142 of 5000.
- **Rule P2-R2 addendum: usine 0.8.1 and its conformance gate (orchestrator decision B, 2026-12-02; committed before
  the freeze).** The DM-path fix 5d84d939f changes what a dark-matter request computes. A wrong DM result already
  exists under provider version 0.8.0: c0001 of p2-r3-dm-check-r2 (Slurm 8100049), where USINE dropped the DM
  source. It is invalid and never used (CP1 note). To keep run records and cache keys apart, the provider becomes
  **0.8.1**. Requests without a DM block or a declared table render unchanged (bit-identity test). 0.8.0 is not in
  REUSABLE_RUN_VERSIONS, so no 0.8.0 kept run is reused. The gate is rule P2-R2 at 0.8.1 (`crflux_job.py
  conformance usine`, reference point, observables and the declared 1e-3 tolerance; 1 chunk, edr2-al9_short_serial,
  1 CPU, 2000 MB, 01:00:00, max_attempts 1; 2 runs). Until its result is recorded in adapter.json, the registry
  rejects usine 0.8.1 (`modulation.conformance.result.provider_version` 0.8.0 ≠ 0.8.1), so no 0.8.1 provider run
  can execute. P2-R3 is therefore refrozen (as `p2-r3-dm-check-r3`, provider_version 0.8.1 asserted against the
  registry) only from a commit that holds the recorded 0.8.1 result. Until then, the three test_cr_propagation
  literals of escalation 75 read "0.8.1" at P2's merge, and registry-dependent tests fail.
- *Gate P2-r9 (Slurm 8100274, hpa-wn28, short_serial).* COMPLETED 0:0, 31 s, MaxRSS 57 MB. `crflux_job.py conformance
  usine` at 0.8.1: passed, largest relative deviation 4.1681e-5 over 390 nodes (tolerance 1e-3), provider_version
  0.8.1. Collected with `batch_campaign.py status` and recorded in the usine `modulation.conformance.result` and the
  description. `provider_registry.py --check` ok; test_pbar_dm_search and test_emulator_pbar 58 OK. Runs used: 144
  of 5000.
- *P2-R3 refrozen at 0.8.1 as `p2-r3-dm-check-r3` (rule P2-R3 unchanged).* Run worktree crflux-p2-run6 at 3e00811ed.
  Generator `$CRFLUX_OUT/p2/scratch-tools/make_p2r3_requests.py` (sha256 039bb0d4…d6d7): provider_version 0.8.1,
  asserted against the registry written by run6's own `provider_registry.py --write`. The generator then runs
  `offline_check_requests.py` (sha256 1e24673a…42dd) at run6 and requires no problem. That check renders each DM
  item's usine.init.par and requires that USINE's first-value source discovery finds both ASTRO_STD and DM_HALO.
  The check flags all 7 DM items against the 0.8.0 code of run3 and passes at 3e00811ed. Requests sha256
  b362a520…1f9a; bundle 849e77a2…34cc; config a2791cfc…8b47; verify-bundle identical, check-config ok, check-site
  ok. The pilot (c0001) is requested; a pass needs a non-zero, positive, finite DM excess and "ASTRO=1, DM=1" in
  USINE's log.

**Resumption 5 (2026-12-02): emulator-pbar training on p2-bg-design-1 (rule P2-R5).**
- *Inputs.* The runs are the 135 collected p2-bg-design-1 responses (usine 0.8.0, 1D, no DM block). 0.8.1 changes
  only the DM path, and the no-DM translation is bit-identical (bit-identity test), so the runs are valid for the
  background at 0.8.1.
  - Built by `$CRFLUX_OUT/p2/scratch-tools/make_emulator_inputs.py` (sha256 d9c1d1ce…eb76). Chunk cNNNN is request
    item NNNN, and its label is the design id. The script checks: every chunk passed; the provider is usine; the
    edges equal the request bins; the values are finite and positive; the quantity and species match.
  - Targets (`targets.json`, 47c216a0…4177): the request bins of p̄/p, p̄, p and He.
  - σ_data is the square root of the diagonal of the data covariance:
    - p̄/p from `build_covariance.py dataset` on `antiproton-to-proton-2021-review.json`, with no component excluded
      (the record has statistical and systematic_total only): `$CRFLUX_OUT/p2/fit-records/antiproton-to-proton-2021-review.cov.json`
      (3f4640f8…a10f, validator pass);
    - p and He from N2's fit-ready `@no-rigidity-scale` members;
    - p̄: null, reported only.
  - N2's held-transport member (J Σ Jᵀ of D′) is not added: P2 replaces it with its own route-M transport. Leaving it
    out makes σ_data smaller, so the reading is the stricter one.
  - Designs come from `convert-design` (BIG fixed V_A 69.13808760138936; SLIM fixed V_A = V_c = 0). Splits come from
    `declare-split` (BIG 16/70, SLIM 15/65 held out). `train --status unvalidated`.
- *Result: FAIL for both families. The emulator is not used (rule P2-R5, "on a fail"). There was no retraining on
  held-out points, and the rule is unchanged.*
  - BIG: 0 of 16 held-out points pass. The worst deviation is 132 σ_data (p, bin 0, point J 0). By role:
    - TH 3.2–40 σ;
    - SH 0.29–4.1 σ;
    - J 5.2 and 132 σ;
    - largest relative errors: TH 6.8%, J 21% (p̄).
  - SLIM: 0 of 15 pass. The worst deviation is 4.0 σ_data (p, bin 0, TH 0). By role:
    - TH 0.73 and 4.0 σ;
    - SH 0.19–2.6 σ;
    - J 0.27 and 0.50 σ.
  - Each judged bin needs ≤ 0.1 σ_data. σ_data/LIS is 0.11–3.6% for p, 0.33–5.2% for He and 3.5–133% for p̄/p.
  - Model files: `$CRFLUX_OUT/p2/emulator/bg-1/model-{BIG,SLIM}.json` (c22fe6c1…fc33, 9672abfb…c944), with
    accuracy.passed false, so the provider refuses them. Run summaries: bc79dfbb…c463, 1c7e3cf2…4bf0.
  - Per-point, per-role and per-observable record with the domain record (training_domain of every feature):
    `accuracy-summary.json` (c94d5655…983f).
- *Cause (diagnosed on the training points, not used to change anything).* The training points themselves keep ln
  residuals of about 2% (p, He, p̄/p), and these residuals are smooth in rigidity. In the whitened source basis
  (Σ_S = 4 × N2's Fisher block, |z_S| ≤ 3), the coordinates move δγ_inj from 0.23 up to about 1 (for example SLIM
  axial24: z on ln abund_He only, δγ 0.98). At R_break_inj 2000 GV this makes ln y non-quadratic in the top bins (p
  −1.9% at 1130–1800 GV) and through the whole spectrum by mixing.
  - For BIG, transport is also strongly nonlinear along the V_c-dominated directions e3 and e4. The ln-curvature from
    the stencil reaches 0.082 and 0.146; for e0–e2 and V_A it is below 0.006.
  - Route M's linear form therefore fails for BIG (TH points). Rule P2-R5 records this as a limit of P2-1's transport
    marginalisation. For SLIM, TH fails at the 4 σ level, and only on p at low rigidity.
- *Consequence.* P2-6 (emulator) has no accepted model, and P2-2/P2-3 cannot use one. Two ways forward, each needing
  its own committed rule and requests within the cap: a narrower or re-centred source design, or a model with higher
  order in δγ and transport; or direct-run fits. The choice is reported to the orchestrator; nothing is decided here.
- **Rule P2-R6: local emulators at each configuration's best point (escalation 79, orchestrator decision (d),
  2026-12-02; committed before any run of this route).**
  - *Why:* the global emulator failed P2-R5 (above). P2-R5's declared accuracy, held-out rule and on-failure rule are
    unchanged, and each local emulator is judged against them on its own held-out set.
  - *Configuration:* a propagation family (BIG, SLIM) × a P1 cross-section set: the P25 axes that change USINE runs.
    The H2-covariance and modulation axes refit through the configuration's local emulator.
  - *Stage A, the direct-run null fit:*
    - Method: a staged Levenberg–Marquardt search with direct USINE runs, in the manner of N2 (propagation_fit.py
      record-mode staged search, escalations 66/67).
    - Stages: each stage is one provider-batch request with the centre and forward steps along the 5 whitened source
      coordinates (6 runs), and the step is computed offline between stages.
    - Data: p̄/p (2021 review), p and He (N2's fit-ready records), with N2's modulation and rigidity-scale treatment.
    - Transport: held at the family's F1C point. Its route-M covariance J Σ_T Jᵀ enters the total covariance, J being
      the family's stencil at the best point. `require_transport_prior` passes on Σ_T before any likelihood
      (p2_fit_driver.py).
    - Start point: N2's D′ point.
    - Stop: the step-size and Δχ² tests of the staged search. Expected 8 stages, at most 15.
  - *Stage B, the local design at the point stage A finds* (one request):
    - Sources: z_S whitens Σ_loc, the stage-A fit's own covariance over the 5 sources (inverse Fisher from its last
      Jacobian), with box |z_S,i| ≤ 2.5. Training: the centre, the 10 axial points at |z| = 2.5 and the 16 corners of
      the 2^(5−1) fraction (E = ABCD) at |z_i| = 1.25. That is 27 points for the 21 coefficients, each pulled toward
      the centre along its ray if it leaves the declared domain (δγ_inj ∈ [0, 1] and the provider's domain).
      Held out (SH): 7 scrambled-Sobol points in the box (seed fixed in the generator before any output).
    - Transport: the family stencil at the best point (centre and ±h along each eigen-direction of Σ_T, h = 1 unless
      the step leaves the domain, as P2-R4; BIG adds V_A ±1.37 km/s). TH: 2 points (SLIM) or 4 (BIG) in the
      ‖z_T‖ ≤ 2 ball. BIG adds e3 and e4 at ±2h as held-out transport points, and the model declares
      `transport_curvature: [zT_e3, zT_e4]`: the diagonal second derivative from the same three stencil points, added
      as ½ c Δz² (code and tests in this commit). SLIM declares none: its stencil curvature is ≤ 0.0032.
    - J: 2 points.
    - Totals: SLIM 46 runs (11 held out, 24%); BIG 56 (17 held out, 30%).
  - *Accuracy and domain:* P2-R5 unchanged, with σ_data as in the resumption-5 targets (data covariance only). The
    domain is the box above plus ‖z_T‖ ≤ 2, BIG |ΔV_A| ≤ 2.74 km/s and the declared parameter bounds. Points outside
    are refused (`check_surrogate_domain.py`), never extrapolated.
  - *Recentring:* a refit on the H2 or modulation axes whose best point leaves the box is refused. A new local design
    centred there is a new request; one per configuration is counted in the worst case. A second leaves that refit
    unreported and is reported.
  - *Toys (P2-2):*
    - Background-only toys run through the local emulator (`run_toys`).
    - A toy whose fit leaves the box counts as failed, and so as exceeding the observed statistic.
    - If the 2% stop fires, the global significance comes from Gross–Vitells on the observed q(m) scan, stated as such.
  - *Dark matter:* the DM transport design of option B. For BIG, e3 and e4 add 4 transport points (4 × 54 = 216 runs)
    and the templates carry the same declared curvature. The DM accuracy is unchanged (5% where the excess is ≥ 1% of
    the background).
  - *Option B's verdict stencils are dropped:* the local quadratic gives the source Hessian at the best point.
  - *Staging:* the feasibility pilot is SLIM × cross-section set 1 (stage A, then stage B; 94 runs expected). If its
    local emulator passes P2-R5, the other configurations follow without a further decision. If it fails, P2 stops
    and reports. The remaining routes either exceed the cap or need the maintainer's decision on the accuracy.
  - *Budget* (`$CRFLUX_OUT/p2/scratch-tools/budget_emulator_options.py`, bench/budget-emulator-options.json): the
    projected P2+R2 total is 3005 expected and 4141 worst, against the cap 5000. Every request is checked against the
    cap first (BLOCKED above it).
  - *R2 inherits this route and its accuracy risk.* R2's share (476 expected, 1232 worst) is unchanged. A failure of
    the local accuracy for R2's configurations is R2's to report.
  - *Not a fit result by itself:* stage A is P2's null fit (§0.13 item 8 applies to the stages, not to the fit).

**Rule P2-R6, stage A details for the feasibility pilot SLIM × cross-section set 1 (committed before its first
freeze; 2026-12-02).**
- *Fit-side antiproton fix (code, this commit).* `propagation_fit.py` FitSideModulation read the isotope's signed
  charge for its mass and bin edges, so the provider's 1H-bar (charge −1) was refused by `nuclear_mass_gev` (nuclide
  "1Og"): no fit-side p̄/p fit could run. It now uses |Z| in `toa_table` and for the bin edges: an antiproton has the
  proton's mass and the force field depends on |Z|; a charge-dependent model still gets the sign through charge_sign.
  Nuclei (Z > 0) are unchanged. Test `tests/skills/hep_statistics/test_propagation_fit_p2.py` (3 tests: equal 1H and
  1H-bar tables give p̄/p = 1 and equal fluxes in both node schemes; modulation lowers the flux).
- *Inputs* (`$CRFLUX_OUT/p2/scratch-tools/make_stage_a_inputs.py`, sha256 24fbad40…f954; output folder
  `$CRFLUX_OUT/p2/fit-records/stage-a-SLIM-xs1/`, file digests in its `inputs-log.json`):
  - *p̄/p fit-ready record* (comparison-gate route, escalation 64 (b), as N2): from H1's
    `antiproton-to-proton-2021-review` (unchanged), restating: no frame; level `top-of-instrument`; fiducial false
    (acceptance- and cutoff-corrected); `conventions.energy_variable` states the ratio of bin-integrated fluxes (Table
    6 gives Φ_p̄/Φ_p of two fluxes averaged over the same bin, so the ratio equals the ratio of the bin integrals);
    quantity `ratio` and unit `1` unchanged. Each justification is in `extension.p2_fit_ready.restated`.
    Uncertainties: the data covariance (`build_covariance.py dataset`, statistical + systematic_total, 3f4640f8…a10f)
    plus the route-M member below.
  - *Period:* `2011_2018` for p̄/p, the label and φ of N2's p and He from the same review. Primary source read
    2026-12-02T02:42Z (D4, read-only): `https://inspirehep.net/files/802ee4f4581685d87d14465ee2315992` (Phys. Rept.
    894, ams02:S01; PDF sha256 a269dffc…c1d1), p. 45 and Table 6: the p̄ and p̄/p tables are based on 5.6 × 10⁵
    antiprotons and Table 6 gives no data period; the review is "Results from the first seven years" (title). The
    period is therefore the review's, as N2 took it for p and He: a stated limit. p̄/p shares φ_2011_2018 with p and
    He.
  - *p and He:* N2's fit-ready records, with N2's held-transport member (BIG, design D′) replaced by P2's SLIM
    route-M member; the @no-rigidity-scale members and the tabulated `.h1.json` records copied byte for byte. The
    rigidity-scale nuisance is N2's (p and He, 0.034 TV⁻¹); p̄/p is not in it, because its record has no
    rigidity_scale column (only systematic_total, which already holds that part).
  - *Route-M member (P2-1)* per dataset: J Σ_T Jᵀ = J_z J_zᵀ, J_z the central difference of the fit-side modulated
    prediction (force field, moving nodes, φ_2011_2018 = 0.942680660556828 GV, the start value) between the
    p2-bg-design-1 SLIM points ±e_k (h = 1 for all k, Slurm 8100040; usine 0.8.0 without a DM block, bit-identical to
    0.8.1). That is J at the design centre, which is this fit's start point. Size (√diag / prediction): p̄/p 4.5%
    median, 5.6% max; p 2.1%, 5.0%; He 1.6%, 3.3%. At the stage-A best point the stage-B stencil gives J again
    (P2-R6); stage A keeps this J (stated).
  - *Configuration* `stage-a.json` (sha256 d1e03d14…0d0a): usine 0.8.1; datasets p̄/p, p, He (2011_2018); free
    gamma_inj_H, gamma_inj_He, delta_gamma_inj (linear), abund_H, abund_He (log) and phi_2011_2018_gv (fit-side, no
    runs; bounds [0.2, 1.2] GV), with N2's stated steps (0.002, 0.002, 0.005, 0.002 in ln, 0.002 in ln, 0.001 GV);
    start at N2's D′ point (trial 2.1) and SLIM's F1C transport point, i.e. exactly the SLIM `T centre` point of
    p2-bg-design-1; fixed: gamma_inj, R_break_inj 2000 GV, abund_C, abund_N, the SLIM transport, the 12C→11B nuisances
    and the raised numerics; shipped p̄ cross sections (set 1). optimizer.search `staged-lm`, search_stages 15.
  - *Gate conditions* generated from usine 0.8.1's translator at this start point (29 transport_substitutes; equal
    to those of the 0.8.0 run at the same point), never copied. Gate mappings for p̄/p and the fluxes as N2's.
  - *Offline record-mode dry runs* (`$CRFLUX_OUT/p2/configs/stage-a/`): with an empty cache the record stops at
    `search-0` with 6 points (the start and its 5 forward source steps); with a scratch cache holding only the start
    point (from the 0.8.0 run, scratch folder `dry-gate`, never merged), p̄/p, p and He pass the comparison gate and
    the record asks for the 5 forward points.
- *Steps along fit coordinates.* `propagation_fit`'s staged search takes its forward differences along the fit
  coordinates with the stated steps; it has no whitened-step option. The rule's "forward steps along the 5 whitened
  source coordinates" is read as the 5 source coordinates; the run count per stage is unchanged (6: the trial and
  its 5 forward points; φ costs no run).
- *Stage script* `$CRFLUX_OUT/p2/scratch-tools/stage_a.py` (sha256 851db738…c7e): `P2FitDriver("SLIM", Σ_T prior,
  runs_used)` first (require_transport_prior on the design record's Σ_T and the approved cap of run-cap.json; refused
  means no request), then the record pass on the merged stage-A cache with `--modulation-cache`; it writes a request
  only while the record stops in a `search-k` stage with k ≤ 15 and runs used + the stage's points ≤ 5000 (BLOCKED
  otherwise).
- *Stop and end of stage A.* The staged search's own stop rule (Gauss–Newton predicted decrease ≤ 0.1 in −2 ln L;
  failed after 6 rejections in a row or at the 15-stage cap). No verdict stencil, noise or response-surface stage is
  requested: once the record asks for anything other than a `search-k` stage, stage A ends at the search's point
  (option B's verdicts are dropped, P2-R6). Its covariance Σ_loc for stage B is the inverse Fisher of the last
  Jacobian over the 5 sources, φ and the rigidity shift profiled. If the search ends with δγ_inj < 0 (the provider
  domain allows [−1, 1], but δγ < 0 is not a softening), P2 stops and reports before stage B.
- *Campaigns* `p2-sa-slim1-s<k>`: provider-batch, chunk size 1, from run worktree crflux-p2-run7 (this commit),
  edr2-al9_moderate_serial, 1 CPU, 2000 MB, 00:15:00 (1D run 7–23 s, 34 MB), max_attempts 2, seed 20261203000 + 100 k.
  Not a new kind (the 1D no-DM provider-batch of p2-bg-design-1; usine 0.8.1 is bit-identical without a DM block),
  so no pilot is proposed; the approver may take c0000 as one. Each stage's 6 runs are counted against the cap:
  stage A expected 48, at most 90.

**Rule P2-R3, amended by escalation 80 (maintainer, decisions.md 2026-12-02; CP1 notice).** The full P2-R3 runs
(Slurm 8100422; pilot 8100328) failed the rule as written: (b) in 10 of 51 p̄ bins, (c) in 1 of 117 bins (below).
The maintainer amended the rule. Committed here before the re-judgement; no new runs.
- *(b), amended:* in every p̄ bin with (B − R)/R ≥ 1e-4 (R = c0003), |(C − R)/(B − R)/2 − 1| ≤ max(1e-5, b_i), with
  the output-precision bound of USINE's 6-significant-digit tables
  b_i = u (C_i + R_i)/(C_i − R_i) + u (B_i + R_i)/(B_i − R_i), u = 5e-6
  (half a unit in the 6th significant digit, relative; propagated to first order through both differences; a bin
  integral of rounded node values keeps the nodes' relative bound).
- *(c), amended:* bins with x = K/M > 0.95 are excluded (the kinematic endpoint of the channel spectrum; M = 100 GeV,
  so K > 95 GeV). Everything else in (c) is unchanged (|ratio − 1| ≤ 0.05 for 10 ≤ K ≤ 100 GeV).
- *(a) and all other tolerances unchanged.*
- *Limit (CP1 notice):* the linearity deviation in (b) is smooth and one-sided (−1e-5 to −2.15e-5 at 28.8–60.3 GV,
  where B's excess is 1–14% of the background). It lies inside b_i, but it is not explained by rounding, which would
  scatter in sign. It is stated as a limit of the DM templates' linearity in ⟨σv⟩ at the 2e-5 level.

**Rule P2-R6, stage A covariance and stage B design generator (committed before any stage-B freeze; 2026-12-02).**
- *Σ_loc* (`$CRFLUX_OUT/p2/scratch-tools/sigma_loc.py`, sha256 e6593078…3775). It runs the stage-A configuration in
  record mode on the merged stage-A cache, with `propagation_fit._staged_lm` wrapped. When the search returns at
  its stop rule, the wrapper takes the point t and its last Jacobian J. J is made of forward differences with the
  stated steps, all of them cached by the stages, so no point is ever sent. The wrapper then stops the fit before
  any verdict point.
  - F = JᵀJ over the 6 free coordinates. The rigidity-scale nuisance is already profiled inside the residuals.
  - Σ_loc is the 5×5 source block of F⁻¹, so φ is profiled. Its coordinates are γ_inj_H, γ_inj_He, δγ_inj,
    ln abund_H and ln abund_He.
  - A failed search writes its record and gives no Σ_loc. δγ_inj < 0 is flagged; P2 then stops and reports.
- *Stage-B generator* (`$CRFLUX_OUT/p2/scratch-tools/make_stage_b_design.py`, sha256 4d068b6e…c4f;
  usage `<FAMILY> <sigma_loc.json> <registry> <out requests> <out design>`).
  - Base request: the item labelled `<FAMILY> T centre` of p2-bg-design-1. It has observables p̄/p, p̄, p and He,
    the family's transport, the raised numerics and the shipped cross sections (set 1). provider_version is set
    from the run worktree's registry (asserted).
  - For SLIM, every non-source parameter of the base point must equal the stage-A s0 request point (asserted).
  - Transport: P2-R4's t0, Σ_T and A_T for the family. Stage A held transport exactly there.
  - Sources: θ_S = s0 + A_S z_S around the stage-A point s0, with A_S = V √w from eigh(Σ_loc).
  - The points and their roles are as P2-R6 states:
    - centre;
    - transport stencil ±h e_k, with h = 1 unless the domain shortens it (0.98 × the feasible fraction);
    - BIG only: V_A ±1.37 km/s;
    - TH (SLIM 2, BIG 4), in the ball ‖z_T‖ ≤ 2;
    - BIG only: e3 and e4 at ±2h, held out;
    - 10 axial points at |z_S| = 2.5;
    - 16 corners (E = ABCD) at 1.25;
    - 7 scrambled-Sobol SH points in the box |z_S| ≤ 2.5;
    - 2 J points.
  - An axial or corner point outside δγ_inj ∈ [0, 1] or the provider domain is pulled along its ray to 0.98 × its
    feasible fraction, and the fraction is recorded in its label. A random point outside is skipped.
  - Seeds, fixed here before any stage-B output:
    - SLIM: SH 2026120331, TH 2026120332, J 2026120333;
    - BIG: SH 2026120341, TH 2026120342, J 2026120343.
  - Asserted totals: SLIM 46 (11 held out), BIG 56 (17 held out).
- *Source box in the model (code, this commit).* The design record declares `source_box: 2.5`. `convert-design`
  (emulator_pbar_model.py) then sets the source coordinates' box to |z_S| ≤ 2.5 (default 3, as before; values in
  (0, 3]). Transport keeps |z_T| ≤ 3 and the ball ‖z_T‖ ≤ 2, so points outside the local box are refused (test
  `test_declared_source_box_of_a_local_design`).
- *Offline dry run* with a stand-in Σ_loc (N2's Fisher block at the design centre):
  - 46 items, 11 held out;
  - one axial point pulled (δγ_inj ≥ 0);
  - convert-design, declare-split and the domain check pass;
  - offline_check_requests finds no problem.
  - Not a request.
- *Training and judgement:* `train --status unvalidated` on targets.json of resumption 5 (σ_data unchanged), and
  the held-out points are judged against P2-R5 unchanged. If the model fails, P2 stops and reports to the
  maintainer.
- *Stage-B collection, training and judgement* (`$CRFLUX_OUT/p2/scratch-tools/stage_b.py`, sha256 ae8381a3…4b7e;
  tests `test_stage_b.py`, 3 OK on a synthetic 46-point campaign: an exact quadratic passes, a cubic term fails at
  the SH/J points while TH passes, a missing chunk output is refused).
  - `runs`: one run per design label from every chunk. Each chunk must have passed, with provider usine at the
    item's version, edges equal to the request bins, values finite and positive, quantity and species as requested,
    and labels equal to the design record's points.
  - `train`: convert-design (fixed from resumption 5's fixed-<FAMILY>.json), declare-split and `train --status
    unvalidated`, all from the P2 worktree. The targets are resumption 5's targets.json, unchanged.
  - `judge`: recomputes P2-R5 independently of the model's own accuracy block. At every held-out point and every
    judged bin, |emulator − direct| ≤ 0.1 σ_data; the points must be inside the declared domain and at least 20% held
    out. If the verdict disagrees with the model's block, the result is an error. Exit 0 PASS, 1 FAIL.
  - The stage-B campaign is frozen from run worktree crflux-p2-run8 at b5dc8970c (`freeze_stage_b.sh`, as
    freeze_stage_a.sh but run8 and its registry).

**Resumption 7 (2026-12-02): P2-R6 stage A for SLIM × cross-section set 1 (record).**
- *Stages:* s0–s5 (Slurm 8100861, 8103458, 8103626, 8103871, 8104091, 8104330). Each stage had 6 runs. All 36 runs
  finished on the 1st attempt in 11–37 s, used at most 233 MB, and returned ok. Normalisation completed in every
  run, with no "convergence not reached" warnings and max eps 4.4e-16. The results were merged into the stage-A
  cache. Runs used: 188 of 5000; stage A used 36 of its 90 runs.
- *Search:* converged after 5 stages, all trials accepted. −2 ln L went 2001.61 → 909.06 → 871.27 → 870.45 →
  870.12 → 869.98, and the predicted decrease at the end was 0.0035, below the stop value of 0.1. No coordinate
  was held at a bound.
- *Best point:* γ_inj_H 2.35047, γ_inj_He 2.29067, δγ_inj 0.44772 (≥ 0, so stage B proceeds), abund_H 51.783,
  abund_He 19.008, φ_2011_2018 0.56995 GV (start 0.94268).
- *Σ_loc* (`sigma_loc.py`; `$CRFLUX_OUT/p2/stages-a/sigma-loc-SLIM-xs1.json`, sha256 c5435796…5edc):
  - σ = 0.0081, 0.0073, 0.083, 0.037 and 0.031 in the fit coordinates; σ_φ 0.011 GV;
  - Fisher condition number 787;
  - corr(γ_H, ln abund_H) = corr(γ_He, ln abund_He) = 0.90.
- *Fit quality* (`$CRFLUX_OUT/p2/scratch-tools/fit_quality.py`, sha256 bc326da7…2d6d; output
  fit-quality-SLIM-xs1.json, 81297a65…8cfc): χ² 869.98 over 199 rows.

  | dataset | χ² | bins |
  |---|---|---|
  | p̄/p | 142.7 | 58 |
  | p | 643.6 | 72 |
  | He | 81.8 | 68 |
  | rigidity-scale prior | 1.8 | 1 |

  The p flux dominates: N2's BIG fit had 247/72 for p. With SLIM transport held at its F1C point, the fit-side φ
  moves to 0.57 GV.
  - P2-R6 has no fit-quality stop rule, so stage B proceeds.
  - Stated as a limit (CP1 notice): the SLIM × set-1 null fit describes p poorly, and the local emulator is valid
    only around this point.
- *After convergence* the record-mode pass `stages-a/s6` stops at verdict-iteration-1 with 72 missing points: the
  option-B verdict stencils. P2-R6 drops them; they are never requested (no campaign p2-sa-slim1-s6).
- *Stage B frozen:* p2-sb-slim1, 46 runs, from run worktree crflux-p2-run8 at b5dc8970c.
  - Design record sha256 84142dfb…13fb; requests ff69ad97…4141. No point was pulled toward the centre, and all
    points are inside the declared domain.
  - Config 3a64d0ac…1973; bundle 47c48147…9aed (verify-bundle identical).

**Resumption 7: P2-R6 stage B for SLIM × cross-section set 1. FAIL under P2-R5 (unchanged); P2 stops and reports
(escalation 79: the decision goes to the maintainer).**
- *Runs:* p2-sb-slim1, Slurm 8104846. All 46 chunks were done on the 1st attempt, in ≤ 24 s and ≤ 216 MB, and
  returned ok. Normalisation completed in all 46, with no warnings and max eps 4.4e-16. Runs used: 234 of 5000.
- *Training:* `stage_b.py` runs/train/judge (`$CRFLUX_OUT/p2/emulator/sb-slim1/`).
  - runs.json f25798a4…4804; model.json 536b1361…ac27 (accuracy.passed false, so the provider refuses it);
    judgement.json 83970f87…ff00.
  - The independent judgement agrees with the model's own accuracy block.
  - 8 of 11 held-out points pass (24% held out).
- *By role* (max |emulator − direct| / σ_data; each judged bin needs ≤ 0.1):

  | role | points passing | worst deviation | where |
  |---|---|---|---|
  | SH (sources) | 7 of 7 | 0.022 σ | – |
  | TH (transport) | 0 of 2 | 0.174 and 0.190 σ | p, bins 0–1 |
  | J (joint) | 1 of 2 | 0.216 σ | J 0, p, bin 0 |

  - The worst bin is the lowest-rigidity p bin: emulator 3912.98 against direct 3910.35, σ_data 12.19 (0.067%
    relative).
  - TH 0 fails in 9 p bins and 1 He bin; TH 1 in 6 p bins and 2 He bins. The largest relative error at any held-out
    point is 0.16%.
  - p̄/p passes everywhere (≤ 0.013 σ).
- *Cause:* the local source quadratic is accurate. The failure is the linear transport part of route M at
  ‖z_T‖ ≤ 2, for p and He at low rigidity, where σ_data/y is about 0.3%.
  - As a diagnostic only (not used, nothing retrained), adding the stencil's diagonal transport curvature does not
    fix it. TH 0 goes 0.174 → 0.126, TH 1 0.190 → 0.503, J 0 0.216 → 0.205. The non-linearity is in the
    transport cross terms.
- *Consequence (P2-R6 staging):* the feasibility pilot fails, so P2 stops and reports. No other configuration is
  frozen. The source design and accuracy are unchanged.

**Rule P2-R6 addendum: transport cross terms in the local design (escalation 81, maintainer decision (a),
decisions.md 2026-12-02; committed before any freeze that relies on it).**
- *Why:* the SLIM × set-1 local emulator failed P2-R5 at its transport held-out points (above). Route M's linear
  transport misses the transport cross terms, and the diagonal curvature alone does not supply them.
- *Accuracy unchanged:* P2-R5 as declared (0.1 σ_data per judged background bin at every held-out point, 5% for DM
  where the excess is ≥ 1% of the background, ≥ 20% held out, no retraining on held-out points). The ball
  (‖z_T‖ ≤ 2), the source box (|z_S| ≤ 2.5), σ_data (resumption-5 targets.json) and the domain rule are unchanged,
  and no systematic is added.
- *Model (code, this commit; `emulator_pbar_model.py`):* the background's transport part becomes a full quadratic
  in z_T:
  ln y = Q(z_S) + J·Δz_T + ½ Σ_k c_kk Δz_k² + Σ_{i<j} c_ij Δz_i Δz_j.
  - J and c_kk come from the existing stencil (three-point formula; `transport_curvature` on every transport
    coordinate, including V_A for BIG).
  - c_ij comes from new points of role `train-transport-cross`, each moving exactly two transport coordinates.
    Their residual after the stencil terms gives c_ij by least squares per pair. With the symmetric pair
    ±(h_i e_i + h_j e_j), the mixed third-order terms cancel in c_ij.
  - The spec key `transport_cross: true` requires curvature on every transport coordinate. A design record declares
    `transport_curvature` ('all' or eigen-direction indices) and `transport_cross` for convert-design.
  - Refused: cross points without the key; a pair without a point; a cross point moving other than two transport
    coordinates; cross points in a DM design.
  - Background only: the DM templates keep P2-R6's linear transport (plus BIG's e3/e4 curvature). Adding cross terms
    to them for BIG would cost 2 × 15 × 54 = 1620 runs, which does not fit the cap. They are judged on their own
    held-out set at 5%.
  - A model without the key is unchanged (P2-R5/P2-R6 behaviour; the existing tests pass). The accuracy rule and
    its sha256 are unchanged.
  - Tests: `test_emulator_pbar.py` class TransportCrossP2R6Addendum, 6 tests. They cover exact recovery of a full
    transport quadratic, failure with the diagonal curvature only, cancellation of the mixed third-order term by
    the symmetric pair, the refusals, the spec and design checks, and convert-design reading the record.
- *SLIM × set 1, the addendum design* (`$CRFLUX_OUT/p2/scratch-tools/make_stage_b_cross.py`, sha256
  84242bff…94c7; usage `<registry> <out requests> <out design>`):
  - It has the same centre and whitening as p2-sb-slim1 (record 84142dfb…13fb: s0, A_S, t0, A_T). The generator
    asserts that it regenerates every one of the 46 frozen request points exactly.
  - *Kept as before (runs of p2-sb-slim1 reused, roles unchanged; 42):* the centre, the 8 stencil points, the 26
    source points (training) and the 7 SH points (held out). This is declared here before any new output.
  - *Excluded (4):* TH 0, TH 1, J 0 and J 1. They are listed in the record's `excluded_labels` and are neither
    training nor held out. `stage_b.py runs` never reads their outputs. There is no selection on them and no reuse.
  - *New (18 runs):*
    - 12 `train-transport-cross` points: ±(h_i e_i + h_j e_j) for the 6 pairs of the 4 eigen-directions, sources
      at the centre (h = 1 for SLIM, so ‖z_T‖ = √2). A point outside the provider domain would be pulled along its
      ray to 0.98 × its feasible fraction (recorded in its label); none is.
    - Fresh held-out points with new seeds:
      - THx: 3 points uniform in the ball, `default_rng(2026120452)`;
      - Jx: 3 points, sources scrambled-Sobol in the box (seed 2026120453, infeasible ones skipped) and transport
        uniform in the ball (`default_rng(2026120454)`).
  - *Totals:* the design has 60 points with 13 held out (21.7%). The request has 18 runs: 12 more than one point per
    pair would need, which buys the third-order cancellation; 4 more than the maintainer's 10–14 estimate.
  - *Worst case:* 36 jobs, if every chunk takes its 2nd attempt (max_attempts 2).
- *Collection and judgement* (`stage_b.py`, sha256 8c187c91…8e7c; tests `test_stage_b.py` sha256 31b8de3e…ef19, 7
  OK, 4 of them new):
  - `runs` takes the campaigns p2-sb-slim1 and p2-sb-slim1x. Every design point needs exactly one run; any other
    label must be in `excluded_labels` and is not read.
  - `train` and `judge` are as P2-R6 states, with the record's `transport_curvature: all` and
    `transport_cross: true`.
  - PASS means P2 proceeds per escalation 79. FAIL means P2 stops and reports BLOCKED to the maintainer (no
    retraining, no new design).
- *Later configurations* (SLIM × set 2, BIG × sets 1 and 2): their stage-B designs carry cross terms from the start.
  - Points: the P2-R6 points plus ±(h_i e_i + h_j e_j) for every pair of transport coordinates. For BIG, V_A is a
    transport coordinate here, at h = 1.37 km/s.
  - Held-out points:
    - SLIM: TH 3 and J 3;
    - BIG: TH 4, TC 4 and J 3.
  - Seeds (SH, TH, J-sources, J-transport):
    - SLIM × set 2: 2026120461–2026120464;
    - BIG × set 1: 2026120471–2026120474;
    - BIG × set 2: 2026120481–2026120484.
  - Sizes: SLIM 60 runs (13 held out, 21.7%); BIG 87 runs (18 held out, 20.7%). P2-R6 had SLIM 46 and BIG 56.
- *Budget* (`$CRFLUX_OUT/p2/scratch-tools/budget_cross_terms.py`, sha256 34eb2009…879f; bench/budget-cross-terms.json):
  - Basis: 234 runs used of the P2+R2 cap 5000. The DM lines, BIG's DM curvature runs and R2's share are unchanged.
  - Projected P2+R2 total: 3088 expected and 4282 worst. P2-R6's projection was 3005 and 4141.
  - The worst case takes stage A at 15 stages, one re-centred local design per configuration and this request at 2
    attempts per chunk.
  - Both are inside the cap. Every request is still checked against the cap first (BLOCKED above it).
- *Campaign:* p2-sb-slim1x is provider-batch with chunk size 1, from run worktree crflux-p2-run9 at this commit.
  - Resources as p2-sb-slim1: edr2 moderate serial, 1 CPU, 2000 MB, 00:15:00, max_attempts 2.
  - Frozen with `freeze_stage_b.sh` (sha256 4fc480a5…a07a; run worktree and registry are now arguments).
  - It is not a new kind (the same no-DM 1D provider-batch), so no pilot is proposed.

**Resumption 8: P2-R6 addendum, SLIM × cross-section set 1. PASS under P2-R5 (unchanged).**
- *Runs:* p2-sb-slim1x, Slurm 8116662, from run worktree crflux-p2-run9 at 9eea3db17.
  - All 18 chunks were done on the 1st attempt, in 40–41 s and ≤ 227 MB, and returned ok.
  - Normalisation completed in all 18, with no warnings and max eps 4.4e-16.
  - Runs used: 252 of 5000.
- *Training:* `stage_b.py` runs over p2-sb-slim1 and p2-sb-slim1x, then train and judge, all from
  `$CRFLUX_OUT/p2/emulator/sb-slim1x/`.
  - 60 runs; TH 0/1 and J 0/1 excluded and not read.
  - runs.json 762155c1…bc46; model.json d7c954c2…f223 (accuracy.passed true; accuracy-rule sha256 unchanged);
    judgement.json b4c25be7…a7b6.
  - The independent judgement agrees with the model's own block.
- *Result:* 13 of 13 held-out points pass (21.7% held out). Each value is the worst |emulator − direct| / σ_data;
  each judged bin needs ≤ 0.1.

  | role | points passing | worst deviation |
  |---|---|---|
  | SH | 7 of 7 | 0.022 σ (unchanged) |
  | THx | 3 of 3 | 0.0084, 0.081 and 0.0068 σ |
  | Jx | 3 of 3 | 0.058, 0.023 and 0.026 σ |

  - The worst bin is THx 1, p bin 0: emulator 3930.75 against direct 3931.73, with σ_data 12.19.
  - Margin: the worst point sits at 0.81 of the limit (stated).
- *Consequence (escalation 79, 81):* the SLIM × set-1 local emulator is usable inside its box (CP1 notice: valid only
  locally; null-fit quality as recorded). P2 proceeds to the next configurations.

**Rule P2-R6 addendum, later configurations: generator and held-out curvature points (committed before any of
their freezes).**
- *Generator:* `$CRFLUX_OUT/p2/scratch-tools/make_stage_b_design.py`, sha256 0a8b9054…16ca.
  - It takes an optional 6th argument CONFIG: BIG-xs1, SLIM-xs2 or BIG-xs2.
  - With CONFIG, it writes the addendum's later-configuration design: cross points for every transport pair (BIG
    includes V_A at 1.37 km/s), TH (SLIM 3, BIG 4), J 3, the seeds stated above, and `transport_curvature: all` and
    `transport_cross: true`.
  - Without CONFIG, it reproduces the frozen p2-sb-slim1 requests and record byte for byte (ff69ad97…, 84142dfb…).
  - Cross-section set 2 is refused until its base request is defined; that comes with its stage A.
- *BIG TC points:* at BIG's t0, e4+ at 2h leaves the provider domain; only about 0.51 of the way to 2h is feasible
  (found in an offline dry run with a stand-in Σ_loc). P2-R6 as written would stop there.
  - A TC point outside the domain is pulled toward the centre along its ray, to 0.98 × its feasible fraction. This
    is the P2-R4 rule for every other design point, and the fraction is recorded in the label.
  - TC points stay held out.
  - Stated limit: e4+ then lies at about 1.02 h, next to its stencil point (f = 0.500 in the dry run), so it barely
    tests the curvature on that side. The other three TC points stay at 2h.
  - The dry run then gives 87 points, 18 held out, all inside the declared domain; convert-design and
    declare-split pass.

**Rule P2-R6, stage A details for the later configurations SLIM × set 2, BIG × set 1 and BIG × set 2 (escalation 82;
committed before their first freeze; 2026-12-02).** The three pipelines run in parallel. Everything not stated here is
as in the stage-A details of the SLIM × set-1 pilot above (data, modulation, rigidity scale, free coordinates and
steps, start at N2's D′ point, optimizer, stop rule, Σ_loc, the δγ_inj < 0 stop, at most 15 stages).
- *Cross-section set 2 (P25 axis; escalation 74 (2)).* Set 1 is USINE's shipped production table
  (`XS_ANTINUC/dSdEProd_pbar_1Hto30Si+HHe_Boudaud19.dat`, the K18 II-B tabulation). Set 2 is Winkler 2017
  (arXiv:1701.04866; profile set `winkler2017`, crpb:S03; Setup 1's set), the second set P2 named in its first
  reports.
  - *Table* (`$CRFLUX_OUT/p2/scratch-tools/make_xs2_table.py`, sha256 0c589c9c…9470; output
    `$CRFLUX_OUT/p2/xs-tables/dSdEProd_pbar_1H4He+HHe_Winkler17.dat`, sha256 156c7092…d7d; summary
    `xs2-table-summary.json` beside it). Values: the profile's own reading, `published_sets.read_w17_tables` (the four
    ancillary files' sha256 checked) and `w17_dsigma` (bilinear in (ln T′, ln T) of ln dσ/dT, zero outside the table
    or at a zero corner), evaluated at the nodes of the shipped table (projectile 1–1e7 GeV/n, 211 log nodes; fragment
    0.1–1e4 GeV, 151; loop order 2; columns H, He; mb/GeV). Channels: `1H -> 1H-bar` (H: pp, He: pHe) and
    `4He -> 1H-bar` (H: Hep, He: HeHe), the only parents of 1H-bar the provider declares. Read back with
    `published_sets.read_usine_table` (loop order and T ≤ T′ checked); every node equals `w17_dsigma` to the printed
    6 digits (asserted).
  - *Use:* `cross_sections.antiproton_production_set = 'declared:<sha256>:<absolute path>'` (usine ≥ 0.8.0; the
    digest is checked at translation and at run and listed in the run record). The annihilating, non-annihilating
    and tertiary tables stay USINE's (Donato01, Duperray05): the set axis varies the production cross sections only.
  - *Comparison with set 1 at the same nodes* (antiproton 1–450 GeV; median, 5–95%): pp 0.97 (0.95–0.98) at
    T′ = 100–1e4 GeV/n and 0.96 above; pHe 0.98; Hep 0.98; HeHe 0.75 (0.71–0.76); at T′ = 10–100 GeV/n the ratio
    spreads 0.33–1.45 (near threshold, where the two parametrisations differ most). Recorded, not a criterion.
  - *Limits (stated):* zero outside the published table (T′ < 5.495 or > 9.55e5 GeV/n; T < 0.01 or > 1000 GeV),
    so production by projectiles above 9.55e5 GeV/n and antiprotons above 1 TeV are missing (both far outside the
    fitted range's weight); the nuclear tables are read per nucleon (approximation F10 of xs-winkler2017.json); the
    set's flux-level covariance (57 AMS-02 2016 bins) is not propagated.
  - *Base request of set 2:* the family's `T centre` item of p2-bg-design-1 with that one key added to the transport's
    cross_sections; nothing else changes. Stage A of set 2 holds this transport block (`transport-<FAMILY>-block.json`
    of its inputs), and stage B's base is the same item with the same key.
  - *New kind:* no declared production table has run yet. P2 proposes chunk c0000 of p2-sa-slim2-s0 as the pilot
    (pass: chunk ok, the run record lists the declared table with its sha256, the USINE log reads it, the p̄/p
    prediction is finite and positive). BIG × set 2 s0 follows the pilot's pass.
- *BIG × set 1 and set 2: route-M member over the 5 BIG eigen-directions.*
  - J_z along the 5 whitened directions of p2-bg-design-1 (Σ_T over ln D0, δ, V_c, R_break, δ_below of F1C
    r16-BIG-6), from the design's BIG T points (Slurm 8100040). The steps are unequal (e4+ h = 0.3332, the others 1),
    so J is the three-point first derivative at the centre, J = [h₋² (y₊ − y₀) + h₊² (y₀ − y₋)] / (h₊ h₋ (h₊ + h₋)),
    second-order accurate; for equal steps it is (y₊ − y₋)/2h (SLIM's formula, reproduced exactly). The member is
    J_z J_zᵀ = J Σ_T Jᵀ.
  - *V_A:* held at its F1C point (69.138 km/s) and **not** in Σ_T. F1C gives it no Fisher σ; P2-R4,
    `transport_prior_check.py` (which refuses V_A in the prior) and N2's 8×8 block treat it the same way. Its
    Jacobian column from the V_A ±1.37 km/s points is reported, not added: 1.37 km/s moves p̄/p by at most 0.98%
    (median 0.03%), p by 0.86% (0.11%) and He by 0.84% (0.11%). Stage B still carries V_A as an emulator
    coordinate (±1.37 km/s, |ΔV_A| ≤ 2.74 km/s), as P2-R6 states.
  - Member size (√diag / prediction, median and max): p̄/p 6.7%, 17.3%; p 3.8%, 22.9%; He 3.1%, 9.3% (SLIM: 4.5/5.6,
    2.1/5.0, 1.6/3.3%).
  - p and He: N2's held-transport member (BIG, design D′) is replaced by P2's BIG route-M member, so all three
    datasets carry the same construction (as for SLIM). Start: N2's D′ point, which is exactly the BIG `T centre`
    point of p2-bg-design-1.
- *Set 2 uses set 1's transport Jacobian in stage A* (no set-2 stencil exists before stage B; stated). Stage B
  computes J again from the set-2 stencil at the stage-A point, as P2-R6 states.
- *Inputs* (`$CRFLUX_OUT/p2/scratch-tools/make_stage_a_inputs_cfg.py`, sha256 5320dfbe…31be; usage
  `<plugin root> <registry> <CONFIG> [<dest>]`; folders `fit-records/stage-a-<CONFIG>/`): with CONFIG SLIM-xs1 it
  reproduces the 14 files of the pilot's folder byte for byte (only inputs-log.json's script digest differs).
  Gate conditions are generated at each start point: BIG × set 1 has 29 substitutes, equal to the 0.8.0 run's; set 2
  differs only in the two antiproton-production lines (the declared table). Configurations (sha256 at this commit,
  against usine 0.8.1): SLIM-xs2 a1e52116…eb32, BIG-xs1 18ff6cec…c85c, BIG-xs2 aa9e9b11…77d9. They are
  regenerated from the run worktree's registry before the freeze and must be identical.
- *Dry runs (offline):* each configuration in record mode on an empty cache stops at `search-0` with 6 points (the
  start and its 5 forward source steps); set-2 points carry the declared table; BIG points V_A 69.138 km/s. The BIG
  prior passes `transport_prior_check.py`.
- *Stage tooling:* `stage_a.py` (sha256 927ce099…6726) takes an optional 5th argument CONFIG (default SLIM-xs1,
  unchanged): inputs `fit-records/stage-a-<CONFIG>`, caches `fit-cache-stage-a-<CONFIG>` and
  `modulation-cache-stage-a-<CONFIG>` (one per configuration), the registry `configs/stage-a/registry-<CONFIG>.json`,
  and P2FitDriver(<FAMILY>, its prior) first. `freeze_stage_a.sh` (sha256 15504a3a…75eb) takes the run worktree and
  registry as optional arguments (default run7, unchanged).
- *Campaigns:* p2-sa-slim2-s<k>, p2-sa-big1-s<k>, p2-sa-big2-s<k>; seeds 20261204000, 20261205000 and 20261206000
  + 100 k. Provider-batch, chunk size 1, from run worktree crflux-p2-run10 (this commit), resources as the pilot's
  (edr2 moderate serial, 1 CPU, 2000 MB, 00:15:00, max_attempts 2). 6 runs per stage, inside the escalation-82
  projection (stage A per configuration expected 48, at most 90). Each request is checked against the cap first.
- *Stops (per pipeline; the others continue, escalation 82):* δγ_inj < 0 at the end of stage A, the 15-stage cap, or
  a P2-R5 failure stops that configuration and is reported at once. Each null fit's quality is reported as a CP1
  notice and stops nothing.

**Rule P2-R6 addendum, later configurations: stage-B tooling for set 2 and per configuration (committed before any of
their stage-B freezes; 2026-12-02).**
- *Generator* `make_stage_b_design.py`, sha256 5cff4855…7f13 (was 0a8b9054…16ca).
  - CONFIG SLIM-xs2 and BIG-xs2 are accepted: the base item gains `antiproton_production_set` of set 2, the same
    declared Winkler 2017 table as stage A (sha256 156c7092…d7d), and its transport must equal the stage-A s0
    request's (asserted).
  - With CONFIG, every non-source parameter of the base point must equal the configuration's own stage-A s0 point
    (campaign p2-sa-<slim|big><1|2>-s0; asserted). Before, only SLIM was checked.
  - The rest is unchanged. Without CONFIG it still reproduces p2-sb-slim1 byte for byte (ff69ad97…, 84142dfb…).
    BIG-xs1 output is identical to the 0a8b9054 generator's on the same inputs (checked with a stand-in Σ_loc).
  - Dry runs with a stand-in Σ_loc: SLIM-xs2 60 points (13 held out); BIG-xs1 and BIG-xs2 87 (18 held out), each
    with TC e4+ pulled to f = 0.500.
- *Σ_loc* `sigma_loc.py`, sha256 ed31f527…23e1: an optional CONFIG argument. It uses stage_a.py's inputs, registry
  and caches for that configuration; the default (SLIM-xs1) is unchanged.
- *Freeze* `freeze_stage_b.sh`, sha256 96cbcaa6…1bb4 (1a01ca33…6f09 at 279899f47, which refused the DM base config
  whose campaign folder name differs from the config name; never used to freeze): two optional arguments, the base
  batch config and the throttle cap. The campaign folder is the base config's parent folder plus the campaign name.
  The defaults are unchanged (p2-bg-design-1, 50).

**Rule P2-R7: the dark-matter template design (option B of escalation 76, P2-R6 "Dark matter"; escalation 82;
committed before any DM-design freeze; 2026-12-02).**
- *When:* a family's design is frozen only after two conditions hold:
  - the background local emulator of its cross-section set-1 configuration has passed P2-R5 (SLIM × set 1 passed,
    fe5a649ac; BIG × set 1 is pending);
  - P2-R3 has passed (amended, escalation 80).
- *One design per family, at set 1:*
  - Its points are the stage-B transport points of the family's set-1 configuration.
  - **Cross-section set 2 reuses set 1's DM templates** (escalation 82, P2-R7 item 2). This is a stated limit and a
    CP1 notice. The DM source does not depend on the p̄ production table; the propagation losses and the
    annihilating and tertiary tables are the same in both sets. Set 2's background comes from its own local
    emulator.
- *Model:* the dark-matter block of `emulator_pbar_model.py`, unchanged:
  excess(z_T, ⟨σv⟩) = (⟨σv⟩/⟨σv⟩_ref)(E0 + J_DM·(z_T − z_T0)).
  - The excess is the 2D DM-on run minus the 2D DM-off run at the same point.
  - Transport enters linearly. BIG adds the declared e3/e4 diagonal curvature (`transport_curvature: [3, 4]`).
  - There are no cross terms: escalation 82 noted them for BIG (+1620 runs) but did not apply them, and the P2-R6
    addendum covers the background only.
  - The 1D background with the 2D excess and the ratio-scaled template systematic are as approved (CP1 notices).
- *Points:* sources at the stage-A point s0 (z_S = 0). Every point of role train-transport or heldout-transport in
  the stage-B record is used, except its excluded_labels.
  - SLIM (record p2-sb-slim1x): the centre, the 8 stencil points and THx 0–2. That is 12 points, 3 held out (25%);
    the superseded TH 0/1 are not used.
  - BIG (record of p2-sb-big1): the centre, 10 stencil points, V_A ±1.37 km/s, TH 0–3 and TC e3±/e4± (e4+ pulled,
    see above). That is 21 points, 8 held out (38%).
- *Runs per point:* 1 DM-off 2D run plus 53 DM-on 2D runs. The DM-on runs use bb̄, NFW (r_s 24.42 kpc, r_core
  0.1 kpc, ρ_⊙ 0.3 GeV/cm³ at 8.33 kpc), annihilation factor ½, the PPPC table pppc-pbar-b.json (sha256
  8ef31cca…8653) at its 53 masses in 10 GeV–10 TeV, and ⟨σv⟩_ref 3e-26 cm³/s (P2-R3's block B).
  - Templates: one per mass, keyed `bb-nfw-M<m>`.
  - 2D geometry: P2-R3 c0003 (cylinder-2d, L 10 kpc, R 20 kpc, h 100 pc). Only the geometry and the DM block change
    from the stage-B 1D item.
- *Centre only* (at `T centre`, no transport derivative; CP1 limit already accepted). These are not emulated and are
  used at the best transport point:
  - Einasto bb̄ (α 0.17, r_s 28.44 kpc, r_core 0.05 kpc), 53 masses;
  - NFW W⁺W⁻ (pppc-pbar-W.json), 43 masses (M ≥ 90 GeV);
  - CosmiXs bb̄ and NFW with r_core 0.5 kpc, each on the 13-mass grid (10, 20, 30, 50, 100, 200, 300, 500, 1e3, 2e3,
    3e3, 5e3, 1e4 GeV).
  - That is 122 DM-on runs per family.
- *Accuracy:* unchanged (ACCURACY_RULE dm): |emulator − direct|/direct ≤ 0.05 in every bin where the direct excess is
  ≥ 1% of the DM-off background at that point. A template never tested at any held-out point fails. It is judged on
  the held-out transport points; a failure stops that family's DM search and is reported (no retraining).
- *Mass scan:* the 53 template masses only (the provider refuses other masses).
- *Generator* `$CRFLUX_OUT/p2/scratch-tools/make_dm_design.py`, sha256 5bbd3f63…d5a5, usage
  `<FAMILY> <stage-B design> <registry> <run worktree plugin root> <out requests> <out design> <stage-B
  requests…>`.
  - Asserted: the totals (SLIM 770 = 12 × 54 + 122; BIG 1256 = 21 × 54 + 122), no duplicate run, provider_version
    equal to the registry's, and offline_check_requests on the run worktree with no problem and every DM item checked
    (DM_HALO registered).
  - SLIM dry run against run10's registry: 770 items, 758 with DM, all checked, no problem. The record passes
    `convert-design` and `declare-split --kind dm` (12 points, 3 held out).
- *Campaigns:* p2-dm-slim1 and p2-dm-big1.
  - Provider-batch with chunk size 1, frozen with `freeze_stage_b.sh <campaign> <seed> <run worktree> <registry>
    p2-r3-dm-check-r3-full 100`: edr2-al9_moderate_serial, 1 CPU, 2000 MB, 00:30:00 (P2-R3 full runs took 371–521 s
    and ≤ 367 MB), max_attempts 2, throttle 100.
  - Seeds: SLIM 20261207000, BIG 20261208000.
  - No pilot is proposed: this is the kind of P2-R3's full runs (2D DM provider-batch at usine 0.8.1). The approver
    may take c0000 as one.
- *Budget:* inside option B's dm_design and centre_only lines. SLIM is 648 + 122; BIG is 864 + 216 + 122 + 54 (its 4th
  TH). The projection is 3142 expected and 4336 worst, inside 5000. Each request is checked against the cap first
  (BLOCKED above it).
- *Code (check_naming):* `p2_fit_driver.py` RouteMLikelihood.with_data names its copy `likelihood_copy` (was
  `new`), and the test is renamed `test_covariance_is_data_plus_j_sigma_j_transpose` (was `…_jt`). Behaviour is
  unchanged; test_p2_fit_driver passes 16 OK.

**P2-R7 budget correction (2026-12-02; the P2-r23 approver's finding).** P2-R7's *Budget* line stated 3142 expected and
4336 worst. It added only BIG's 4th TH point (+54) to the escalation-82 projection (3088/4282). SLIM's DM design has 12
points (centre, 8 stencil, THx 0–2), and option B's DM line counted 11 (594 runs, not 648), so another +54 is due.
- Corrected projection: **3196 expected, 4390 worst**, inside 5000. The per-request cap check is unchanged.
- Derivation: `$CRFLUX_OUT/p2/scratch-tools/budget_p2r7.py` (sha256 f9f1d35e…3be7). Output
  `$CRFLUX_OUT/p2/bench/budget-p2r7.json` (sha256 4f391573…f8cd).
  - Base: budget-cross-terms.json, whose DM line is 1766 = Σ(dm_design + centre_only + combo_checks) of option B.
  - It asserts that this line equals 1766, that SLIM 648 + 122 = 770 (= P2-r23), and that BIG 1134 + 122 = 1256.
  - DM runs have no stage-cap term, so E and W move together (+108).

**Rule amendment to c27a4b1d4 (cross-section set 2 above 1 TeV; escalation 83 (a), 2026-12-02).**
- *Why:* the set-2 pilot P2-r24 (Slurm 8117295, p2-sa-slim2-s0 c0000) failed its pass condition.
  - The Winkler 2017 table is zero above antiproton T = 1000 GeV, the end of the published table.
  - So the p̄ source is zero above 1 TeV/n. USINE's LIS there is a round-off tail, negative at 22 of 553 nodes (first
    1080.9 GeV/n, −2.2e−13), and the response reader refused it (provider-error).
  - The run read the declared table as designed. Its run is counted (1).
- *Table:* `$CRFLUX_OUT/p2/scratch-tools/make_xs2_table_ext.py`, sha256 c2ddc401…43b1. Output
  `$CRFLUX_OUT/p2/xs-tables/dSdEProd_pbar_1H4He+HHe_Winkler17ext.dat`, sha256 be8c6c1e…2a4f. Summary
  xs2ext-table-summary.json.
  - Inputs: the c27a4b1d4 table (sha256 156c7092…d7d, checked) and set 1's shipped
    `XS_ANTINUC/dSdEProd_pbar_1Hto30Si+HHe_Boudaud19.dat` (sha256 d6ec66b0…e96a, checked).
  - The nodes T ≤ 1000 GeV are copied unchanged.
  - Above that, for each block, target and projectile node: value = r · set1, with r = W17/set1 at the node
    T = 1000 GeV. Rows with W17 = 0 at the edge (T′ outside 5.495–9.55e5 GeV/n) stay 0.
  - r has median 0.981 (1H → p̄) and 0.773 (4He → p̄), and range 0.23–1.03. 178 rows are extended per block and
    column, over 30 fragment nodes.
- *Check (asserted in the generator on the written file):*
  - the T ≤ 1000 GeV part is identical to the c27a4b1d4 table;
  - all values are finite and ≥ 0;
  - continuity: W/set1 is constant along every extended row (worst 4.9e−6 relative, the written precision);
  - every fragment node up to the top of the grid (1e4 GeV, which covers USINE's p̄ node grid, top 1e4 GeV/n) is
    non-zero in each block and column, and every extended row is non-zero wherever set 1 is;
  - it reads back with published_sets.read_usine_table (loop order, T ≤ T′).
- *Limit (CP1 notice):* above T = 1 TeV, set 2's shape is set 1's, scaled continuously at the edge. This is outside
  the fitted p̄/p range (≤ 450 GV). It enters the fit only through the tertiary and propagation feed-down from above
  1 TeV.
- *Tools that embed the table:*
  - make_stage_a_inputs_cfg.py is now cc0bd2e2…8605 (was 5320dfbe…31be; that copy is kept as
    make_stage_a_inputs_cfg-c27a4b1d4.py).
  - make_stage_b_design.py is now 20934ec1…8d74 (was 5cff4855…7f13; kept as make_stage_b_design-279899f47.py).
  - Only XS2_TABLE and XS2_SHA256 change, so set 1 is unaffected.
  - The regenerated stage-A records differ from the superseded ones (moved to fit-records/stage-a-<CONFIG>-w17cut)
    only in stage-a.json, transport-<FAM>-block.json and inputs-log.json: the declared table's name and sha256.
  - New stage-a.json: SLIM-xs2 9f758847…7617, BIG-xs2 e726c684…d9d1.
- *Campaigns:* new names, because the old campaign folders hold the used pilot state.
  - p2-sa-slim2x-s<k> uses seed 20261209000 + 100 k, and p2-sa-big2x-s<k> uses 20261210000 + 100 k.
  - The run worktree is crflux-p2-run10. The job code is unchanged.
- *Pilot:* p2-sa-slim2x-s0 c0000 at the D16 pilot defaults (edr2-al9_short_serial, 01:00:00, 2000 MB, 1 CPU).
  - The pass condition is unchanged from c27a4b1d4.
  - The rest of s0 (moderate, 00:15:00) and BIG × set 2 s0 follow only after the pilot passes.

**Escalation 85 (2026-12-02): declared table with source abundances; xs2 campaigns re-frozen at run12.**
- *Wording fix to the escalation-83 amendment above:* 178 rows are extended per block, i.e. **89 per target
  column**, not 178 per block and column.
- *Pilot P2-r27* (Slurm 8117692, p2-sa-slim2x-s0 c0000) failed after USINE had run. USINE read the extended table,
  and the run reached the record step.
  - The failure was a SpecError in record(): run_usine filled source_q only on its staged copy of the spec.
  - The fix is 1472bb6e6. There is no usine version bump, and runs without declared inputs are bit-identical.
  - Regression test: test_declared_table_with_source_abundances_records_after_run.
  - Runs used: 1.
- *Campaigns:*
  - Run worktree crflux-p2-run12 at this commit; its registry is written by tools/provider_registry.py.
  - SLIM × set 2 continues as p2-sa-slim2y-s<k>, seed 20261212000 + 100 k. BIG × set 2 continues as
    p2-sa-big2y-s<k>, seed 20261213000 + 100 k.
  - The requests are recorded again from the escalation-83 records (stage-a.json 9f758847… and e726c684…).
  - The pilot is p2-sa-slim2y-s0 c0000 at the D16 pilot defaults, with the pass condition unchanged.
  - The rest of s0 and BIG × set 2 s0 are frozen from run12 only after that pilot passes.
  - The p2-sa-slim2x-s0 and p2-sa-big2x-s0 folders are left as they are. The latter was never requested.

**Stage tooling archive (preverify S5, 2026-12-02).** The P2-R3 to P2-R7 judgements use scripts kept in
`$CRFLUX_OUT/p2/scratch-tools`, not in the branch.
- That folder is archived with the run outputs at CP1, together with `$CRFLUX_OUT/p2/{stages-a,emulator,designs,
  fit-records,bench,xs-tables}`.
- Its contents at this commit, by sha256 (first 8 and last 4 hex digits; a later change is recorded with its new
  digest before any freeze that uses it):
  - `analyse_bench.py` d6ee6287…910d
  - `analyse_bench_2d.py` 5586833a…3e3b
  - `budget_cross_terms.py` 34eb2009…879f
  - `budget_emulator_options.py` 1b860098…68db
  - `budget_p2r2.py` 1c3d841c…f84a
  - `budget_p2r7.py` f9f1d35e…3be7
  - `fit_quality.py` bc326da7…2d6d
  - `judge_p2r3_amended.py` 879dec37…4ca5
  - `judge_p2r3_full.py` ce5667d3…3004
  - `judge_p2r3_pilot.py` 23f0f20c…2234
  - `make_bench_requests.py` 3593d6e0…c636
  - `make_dm_design.py` 5bbd3f63…d5a5
  - `make_emulator_inputs.py` d9c1d1ce…eb76
  - `make_p2_bg_design.py` b0b3256d…e21c
  - `make_p2r3_requests.py` 039bb0d4…b6d7
  - `make_stage_a_inputs.py` 24fbad40…f954
  - `make_stage_a_inputs_cfg-c27a4b1d4.py` 5320dfbe…31be
  - `make_stage_a_inputs_cfg.py` cc0bd2e2…8605
  - `make_stage_b_cross.py` 84242bff…94c7
  - `make_stage_b_design-279899f47.py` 5cff4855…7f13
  - `make_stage_b_design.py` 20934ec1…8d74
  - `make_xs2_table.py` 0c589c9c…9470
  - `make_xs2_table_ext.py` c2ddc401…43b1
  - `offline_check_requests.py` 1e24673a…42dd
  - `sigma_loc.py` ed31f527…23e1
  - `stage_a.py` 927ce099…6726
  - `stage_b.py` 8c187c91…8e7c
  - `test_stage_b.py` 31b8de3e…ef19
  - `collect_stage_a.sh` 19ef59ff…70ab
  - `freeze_stage_a.sh` 15504a3a…75eb
  - `freeze_stage_b.sh` 96cbcaa6…1bb4

**Lane big: rule P2-BIG-C, BIG is a stated limit, not emulable under P2-R5 (escalation 86 fallback (c), applied under
escalation 87, maintainer 2026-12-03; committed before any P2-2/P2-3 fit relies on it).**
- *Scope:* the BIG propagation family, both cross-section sets. No BIG local emulator is trained or used, there is no
  BIG DM design, and the BIG × xs1 stage-B addendum of escalation 86 (a) is neither generated nor run. BIG × xs2
  stage A still runs, but only for its null fit (lane xs2). P2-R5 and its accuracy are unchanged.
- *Evidence 1, the judgement:* p2-sb-big1 (P2-r28, Slurm 8117837, 87/87 ok) fails P2-R5. 0 of 18 held-out points
  pass. The worst is 37.9 σ_data (TC e3+ 2h, p bin 3); `$CRFLUX_OUT/p2/emulator/sb-big1/judgement.json` sha256
  4d1d5a8d…4e39, model e7f60bfb…e379, runs 1ae73011…b1fc.
- *Evidence 2, a source diagnostic* (lane big, read-only on those outputs; no training, judgement or run):
  `$CRFLUX_OUT/p2/lanes/big/diag_sb_big1_source.py` (sha256 838e120e…b714) and its output
  `diag_sb_big1_source.json` (a11a2268…b22b190). BIG's source response is not quadratic over its |z_S| ≤ 2.5 box.
  - All 7 SH points fail, at 0.25–8.1 σ_data. Transport sits at the centre there, so the transport terms are zero.
  - The committed model misses its own centre training run by 3.68 σ_data (p bin 0, +0.47 %). It misses He bin 1 by
    1.17 σ_data and p̄/p by 0.16 σ_data.
  - A quadratic refit on the 26 train-source points alone fits them within 0.67 σ_data. It misses the centre and the
    SH points by up to 15.1 σ_data (p), 4.6 (He) and 0.46 (p̄/p).
  - BIG's Σ_loc is 1.3–1.8× SLIM's (√diag 0.0105, 0.0127, 0.121, 0.047, 0.055 against 0.0081, 0.0073, 0.083,
    0.037, 0.031). The δγ_inj edge of the box reaches 0.
- *Why (a) was not run:* (a) changed only the transport part (cubic and e3·e4 terms, the |z| ≤ 1 e3/e4 box). It kept
  the 26 source points and the source box, so Q(z_S) would have been identical.
  - Every fresh TH/TC point (z_S = 0) would carry the 3.7 σ_data centre miss.
  - Fresh SH points would fail as before.
  - Its failure was **predicted, not judged**.
  - A source box small enough to pass, |z_S| ≲ 0.5 (an estimate from cubic scaling), would make the emulator
    useless for the fits and toys.
- *P2-2 and P2-3 DM results come from SLIM*, per cross-section set: SLIM's local background emulator (xs1 passed
  P2-R5, fe5a649ac; xs2 under its own judgement) and the SLIM DM templates of P2-R7 (set 2 reuses set 1's,
  escalation 82). CP1 notice: the DM results are for SLIM transport only; BIG enters only as the systematic below.
- *BIG family systematic (how P2-2/P2-3 apply it).* For cross-section set k:
  - *Inputs:* two existing direct runs on the data bins (p̄/p, p, He; the p̄ flux is reported).
    - y_B: BIG at its own stage-A best point. For xs1 this is `BIG T centre` of p2-sb-big1 (stage-A s2 point,
      −2lnL 457.79). For xs2 it is the centre run of the converged BIG × xs2 stage A.
    - y_S: SLIM at its own stage-A best point (xs1: `SLIM T centre` of p2-sb-slim1; xs2: the SLIM × xs2 stage-B
      centre).
    - The offset is δ_k = ln y_B − ln y_S, per observable and bin.
  - *Shifted background:* ln b(θ) = ln b_SLIM(θ) + δ_k on all three observables, with θ the SLIM emulator
    coordinates as in the nominal fit. The DM templates, data, covariance (including SLIM's route-M member), mass
    grid, halo/channel set and statistic are all unchanged.
  - *Procedure:* repeat the complete nominal P2-2 and P2-3 fits with the shifted background (the null fit, the q(m)
    scan, the upper limits; the toys only if the P2-2 global significance is quoted). The SLIM domain rule
    applies: a refit that leaves the box is refused and reported, never extrapolated.
  - *Quoted result:* per set, halo, channel and mass, the signed shift Δ = shifted − nominal of the 95 % CL ⟨σv⟩
    upper limit (P2-3). P2-2 also gets the shifts of the local significance at the best mass, of the best mass
    itself, and of the global significance if quoted. The shifted fit's null −2lnL is reported beside the
    nominal one.
  - These shifts are quoted separately as "propagation family (BIG)". They are not added to the statistical
    interval and not profiled (one alternative family, no prior on it).
  - If BIG × xs2 stage A does not converge, the xs2 systematic is quoted from δ_1 and stated as such.
  - *Stated limits:* δ is the difference of the two families' best fits at fixed points. It does not include BIG's
    own source or transport freedom, or BIG's DM propagation. BIG's null-fit quality is carried as a CP1 notice
    (xs1: p̄/p 118.8/58, p 282.9/72, He 55.2/68).
- *CP1 (escalation 86): BIG's transport profiling* is not done at all, since no BIG emulator exists. This replaces
  the "±1 σ along e3/e4" limit that (a) would have stated.
- *Budget* (`$CRFLUX_OUT/p2/scratch-tools/budget_big_c.py`, sha256 d2d5c3e8…2013; bench/budget-big-c.json,
  e23d7ec0…1771). Base: budget-p2r7.json, 3196 expected and 4390 worst. Dropped lines:
  - BIG-xs2 stage-B local design: 87 E, 174 W;
  - BIG-xs1 re-centred local design: 87 W (p2-sb-big1's 87 are spent and stay counted);
  - BIG DM (21 × 54 = 1134 templates, plus 122 centre_only and 32 combo checks): 1288;
  - BIG × xs2 DM and the (a) addendum were never in the projection.
  - Added: 2 W, for the xs2 best-point runs if they are missing.
  - New projected P2+R2 total: **1821 expected and 2843 worst** against the cap 5000. The run basis is unchanged;
    BIG-xs2 stage A and R2's share (476/1232) are unchanged.

**Lane xs2: SLIM × xs2 pilot passes; stage-B generator hash for set 2 (2026-12-03; committed before any xs2 stage-B
freeze).**
- *P2-r29 pilot* (p2-sa-slim2y-s0 c0000, Slurm 8153244, run12 f2f97fa31) **passes** its committed pass condition.
  The chunk ran on its first attempt (40 s, 702 MB) and its result is ok. The run record names the declared table
  `dSdEProd_pbar_1H4He+HHe_Winkler17ext.dat`, sha256 be8c6c1e…2a4f, and the staged copy has the same digest. The USINE
  log reads that file, normalisation is done (Max(Δq)/q 2.2e-16) with no convergence warning, and p̄/p is finite and
  positive in all 58 bins. Requested next: P2-r30 (c0001–c0005, config 64f1cc8e…) and P2-r31 (p2-sa-big2y-s0, seed
  20261213000, run12, config e9ee3460…, requests f12bb639…).
- *`make_stage_b_design.py` is now 5ead11a1…e0d7* (was 20934ec1…8d74, which is kept as
  `make_stage_b_design-873b8fe45.py`). The only change is which stage-A s0 campaign the set-2 base is asserted against:
  BIG-xs1 → p2-sa-big1-s0 (unchanged), SLIM-xs2 → p2-sa-slim2y-s0, BIG-xs2 → p2-sa-big2y-s0. The old code read
  p2-sa-slim2-s0, a dead campaign whose items declare the cut table 156c7092. Its transport therefore differs from the
  extended-table base, and the generator's own assertion would have refused every set-2 design. Points, seeds, roles
  and totals are unchanged.
  - Offline dry run with a stand-in Σ_loc (SLIM × xs1's), registry run12: 60 items (13 held out), roles 9/12/3/26/7/3,
    all items declaring be8c6c1e. Not a request.

**Lane dm: rule P2-R8, the global (look-elsewhere) significance of P2-2 (preverify S2; committed before any P2-2 fit
or toy; 2026-12-03).**
- *Local significance* at each scanned mass m: q0(m) = χ²_min(s = 0) − χ²_min(s ≥ 0), profiled over θ, from
  `P2FitDriver.mass_scan`. Z_local(m) = √q0(m) (half-χ²₁ under the s = 0 boundary, Chernoff, P24). The best mass m̂
  is the argmax. Background-only toys at m̂ (`P2FitDriver.toys`) give its toy-calibrated local p beside Z_local.
- *Look-elsewhere set:* the full mass grid of one template set (one halo × channel: the 53 masses of `bb-nfw`, or
  the grid of a centre-only set). Halo, channel and the P25 axes are not scanned. They are model choices,
  tabulated per P2-3, each with its own global significance. Under P25, a preference needs a global significance
  of at least 3σ in every surviving combination.
- *Global statistic:* t_glob = max_m q0(m) over that grid. The observed t_glob needs every mass point converged: a
  mass at restart-cap in the observed scan blocks the global result, which is reported, not computed.
- *Global toys* (`P2FitDriver.global_toys`, through `scan_limits.run_toys`):
  - Each toy is drawn once: y_t = μ0 + L z_t, with μ0 = forward(θ̂0, 0) from the background-only fit to the data,
    L the Cholesky factor of C = C_data + J Σ_T J^T, and z_t ~ N(0, 1) from one seeded generator.
  - The same y_t is refitted at every mass of the grid: one null fit (s = 0, which does not depend on m), then the
    s ≥ 0 fit at each mass, each with at most 5 restarts (`fit_mass_point`, P2-4). t_glob,toy = max_m q0,t(m).
  - The likelihoods of the grid must share the data, the covariance and the s = 0 prediction. The driver checks
    this before any toy and refuses otherwise (ConfigurationError, not a failed toy).
  - A toy fails when any of its fits fails at any mass. It also fails when, with `bounds` given (the emulator box),
    any fitted θ lies within 1e-6 of the box width of a box face, i.e. the fit would have left the box (P2-R6). The
    s ≥ 0 bound is physical, not a box face. A failed toy counts as exceeding t_glob (conservative); the p-value
    with failed toys excluded is reported beside it.
  - The 2 % failed-toy stop of P2-4 applies to the planned count.
  - p_global = (n_exceeding + n_failed)/n_run and Z_global = Φ⁻¹(1 − p_global), one-sided. With no exceeding and
    no failed toy, p_global < 1/n_run is reported as a bound.
  - The planned toy count is fixed in the fit record before the toys run. It is at least 10/p for the p it must
    resolve: 7500 for 3σ.
- *Fallback, only after the 2 % stop (escalation 79, P2-R6):* Gross–Vitells on the observed q0(m) scan, stated as
  such (Gross and Vitells, Eur. Phys. J. C 70 (2010) 525, arXiv:1005.1891; INSPIRE checked 2026-12-03):
  - p_global ≈ ½ P(χ²₁ > u) + N(u0) exp(−(u − u0)/2), with u = t_glob. Their bound uses s = 1 degree of freedom,
    and the s ≥ 0 boundary halves the local term.
  - N(u0) is the number of upcrossings of the level u0 = 0.5 by q0(m) along the mass grid in increasing mass
    order. It is counted on the observed scan, a single realisation: this is stated as a limit.
- *What is reported for P2-2:* per template set, Z_local(m) on the whole grid, m̂, Z_local(m̂) and its toy p, t_glob,
  p_global and Z_global, the method (toys, or Gross–Vitells after the stop), n_planned, n_run, n_failed and both
  p-values. These are repeated with the BIG-shifted background (P2-BIG-C) when the global significance is quoted.
- *Code and tests:* `p2_fit_driver.py` `global_toys` and `scan_limits.gross_vitells`. They are tested on a linear
  closed-form model: one mass gives the local result exactly; the global p is ≥ the local p and ≤ the Bonferroni
  bound; the shared toys come from one draw; a box-face fit, a failed mass and the 2 % stop are each tested; and
  Gross–Vitells is checked against hand values.

**Lane dm: DM SLIM collection, preverify S3, S6, N3–N5, and the DM template training procedure (2026-12-03).**
- *p2-dm-slim1 (P2-r23, Slurm 8117299; run11 at 279899f47):* batch status gives 718 done, 29 timeout and 23 lost.
  The 22 lost outputs that were unreadable were quarantined by the batch tool.
  - *Done chunks:* all 718 pass `$CRFLUX_OUT/p2/lanes/dm/check_dm_chunks.py` (sha256 c732ce2e…7d58): response
    ok/ok, p̄ LIS finite and > 0, USINE normalisation done, 0 "convergence not reached", max Max(Δq)/q 2.2e-16, and
    USINE source count DM = 1 in all 706 DM items and DM = 0 in all 12 DM-off items.
  - *Cause of the 52:* a filesystem-client stall on one compute node, about 11:37–11:46Z. Every failed chunk ran
    there. The 29 timeouts stopped after USINE wrote its source files. The 23 lost chunks ended in 74–137 s with
    NUL-filled outputs. It was not item-dependent: elapsed time is flat by mass, channel and transport point (median
    440 s, max 548 s; max RSS 447 MB). Evidence: `$CRFLUX_OUT/p2/lanes/dm/p2-dm-slim1-collect1.json` (467d76f8…42d1).
  - *Retry:* P2-r32, a `resubmit` of the 52 chunks (s002, attempt a02, 01:00:00). The bundle is unchanged
    (5feebf9c…fa2d), re-frozen with the retry configuration.
  - *What is complete:* all 52 are centre-only chunks. The emulated `bb-nfw` design (12 points × 54 runs) is complete
    and is trained now. The centre-only sets wait for P2-r32.
- *S3 (job-side; commit 19703c78b):*
  - `_dm_lines` raises SpecError unless each of its six ASTRO_STD anchors matched exactly once and the
    DMSPEC/DMHALO templates were inserted once.
  - `run_usine` marks a dark-matter run not ok unless USINE's `out/usine.last_run.log` reports a source count with
    DM ≥ 1. The P2-r7 pilot logged "ASTRO=1, DM=0" there. The count is not in the stdout log.
  - *No version bump, by my reading (the orchestrator decides under the escalation-78 rule):* only refusals are
    added. The outputs and records of every valid run are unchanged: the no-DM bit identity passes, and
    test_cr_propagation shows the same 3 escalation-75 literals.
  - Later DM campaigns run from the new run worktree `crflux-p2-run-dm-1` at 19703c78b (site from run11, check-site
    ok) and need a pilot. Campaigns already frozen keep their run worktrees.
- *N4:* `declared_hashes` refuses two declared files (or a declared table and the DM spectrum file) with one file
  name. I chose this over re-keying, which would change the records of valid runs.
- *N5:* `r_core_kpc ≥ r_sun_kpc` is refused. The values in use are 0.05, 0.1 and 0.5 kpc.
- *S6 (approach: mandatory where the route-M likelihood is built):* `P2FitDriver.likelihood()` refuses a covariance
  prior unless the constructor compared it against the family's F1C block (`f1c_fisher_full` given;
  `prior_check.reference_compared` true). The module API of transport_prior_check is unchanged. Every P2-2/P2-3 fit
  builds its likelihood through the driver, so the comparison is now mandatory there.
  - *Why stage A is exempt:* `stage_a.py` (unchanged, sha256 as in the S5 table) uses the driver only as the P2-1
    gate and the run cap. Its likelihood is propagation_fit's, from the stage-A configuration, and it never calls
    `likelihood()`.
  - *Stage-A evidence:* its six prior files (`fit-records/stage-a-{SLIM,BIG}-*/transport-prior-*.json`) were checked
    on 2026-12-03 against `inv(fisher_full)` of F1C r17-SLIM-final and r16-BIG-6 with
    `transport_prior_problems(prior, family, reference)`. Coordinates are equal, the matrices bit-identical (max
    relative difference 0) and there are no problems.
- *N3:* the second edit to `cosmic-ray-propagation.md` (the modulation paragraph) is reverted to the integration
  text. Only the escalation-77 Tool-coverage sentence remains. docs/reference-inventory is regenerated and
  `--check` passes.
- *DM template training and judgement procedure (P2-R7; committed before the training):*
  `$CRFLUX_OUT/p2/lanes/dm/dm_stage.py`, sha256 8ef202a7…bbcd.
  - `runs` reads every point's DM-off chunk and its 53 `bb-nfw` DM-on chunks with the stage-B checks. It also checks
    that the DM-on request carries the template's mass and ⟨σv⟩_ref, and that it equals the DM-off request apart
    from the dark_matter block.
  - Output: `emulator/dm-slim1/dm-runs.json`, 12 points and 648 chunks, sha256 97c03af3…69ab.
  - `train` runs convert-design of the DM record, whose coordinates must equal sb-slim1x's, then declare-split
    `--kind dm` (THx 0–2 held out, 25 %).
  - It then calls `emulator_pbar_model.py train` with the sb-slim1x background inputs and the DM inputs. The
    observables with an excess are p̄/p and p̄, and the 53 templates come from the record. The background block must
    equal sb-slim1x's model.
  - `judge` recomputes the unchanged DM accuracy independently: ≤ 5 % where the direct excess is ≥ 1 % of DM-off,
    and an untested template fails. It must agree with the model's own block. A FAIL stops SLIM's DM search and goes
    to the maintainer; there is no retraining.
- *Amendment before the training (2026-12-03): DM transport curvature.* The trained model has one coordinate spec,
  sb-slim1x's, which declares `transport_curvature` on all four SLIM directions and `transport_cross` (the
  escalation-81 addendum; background only). `train_dm` therefore gives each DM template the diagonal second
  derivative of the same three stencil points. That is quadratic interpolation through the same training runs:
  no new run, and no held-out information.
  - P2-R7's "transport enters linearly" was written before the addendum applied to SLIM.
  - **The P2-R5 DM verdict is the one of the model as trained**, which is what the provider evaluates. A linear-only
    variant (curvature removed) is reported beside it and never replaces the verdict.
  - The DM and background coordinate specs are compared without `source_record`, `transport_curvature` and
    `transport_cross`. Their blocks are identical.
  - `dm_stage.py` is now sha256 6d7c4339…ab2b. Only that comparison changed.

**Lane dm: rule P2-R9, the one likelihood of P2-2 and P2-3 (escalation 89 B1, B2 and review S1, S2; escalation 88;
committed before any DM fit or toy; 2026-12-03). It applies to SLIM (emulator) and BIG (direct runs, lane bigdm)
alike, and amends P2-R8 where stated.**
- *Data vector:* y = (p̄/p 58 bins, p 72, He 68), the stage-A datasets and their fit-ready covariances, fitted
  jointly.
  - The p̄ flux is predicted and reported, never fitted, so it is not double counted with p̄/p.
  - The rigidity-scale nuisance is profiled as in stage A.
- *Covariance (one matrix per family and cross-section set; fixed for all fits and toys of that family and set):*
  C = C_data + J Σ_T Jᵀ + C_xs.
  - *C_data:* block-diagonal, each dataset's own fit-ready covariance.
  - *J Σ_T Jᵀ:* the route-M transport member over the WHOLE vector. Its cross-dataset blocks are kept, so p̄/p, p
    and He share one transport uncertainty (review B2 (i); stage A's per-dataset members are not reused).
  - *Σ_T:* the family's F1C block. It is compared through `f1c_fisher_full` (S6), so the driver refuses it
    otherwise.
  - *J:* the derivative of the modulated data-level prediction with respect to the Σ_T coordinates, at the
    family's null best point of THIS likelihood.
    - SLIM: central differences of the emulator ± 1 in each whitened transport direction (inside its training
      stencil).
    - BIG: direct-run central differences at BIG's stage-A point (lane bigdm).
    - J is iterated: start at the stage-A point and fit the null; recompute J at the new θ̂0 (φ included) and refit.
      Stop when no element of J changes by more than 1 % of its column's maximum, at most 3 times; otherwise stop
      and report.
  - *Transport is held at the best point; it is not profiled as a coordinate.* There is no truncated transport box
    or ball (review B4, escalation 88), and transport is not counted twice. Stated limit: the transport response is
    linearised at the best point.
  - *C_xs, the p̄ production cross-section uncertainty (B1; P21 hep-theory prescription):* W17's published
    flux-level relative covariance (the profile's `xs-winkler2017.json` `flux_cross_section_covariance`, files
    sha256 4f455663…5040 and a7dc4841…2353). The member is C_xs,ij = s_i s_j ρ_ij b_i b_j on the p̄/p block only;
    b is the background (secondary, DM-off) p̄/p of the null best fit. The DM term is not scaled by it.
    - *Why the covariance and not the norm/tilt nuisances:* the profile states that the five parameter
      nuisances (norm 6 %, c8, c9, c10, hyperon) are listed for reference only and have no implementation on the
      table set. Its `nuisance_note` makes the flux-level covariance the complete published form of this set's
      uncertainty. A norm-plus-tilt pair would be an invented, under-correlated stand-in.
    - *Mapping and stated limits:*
      - s(R) is interpolated linearly in ln R at our bin centres, and ρ bilinearly in (ln R_i, ln R_j), from W17's
        57 PRL-117 bin centres. Above W17's last centre the edge values are held (our 330–525 GV bin).
      - The relative covariance is taken as independent of propagation and modulation, as the paper states. p is a
        primary, so p̄/p carries the relative p̄ uncertainty.
      - The same C_xs is used for cross-section set 1 (Boudaud19, K18 II-B), whose own parameter shifts cannot be
        propagated through USINE (P1 F5). The two sets' 3–4 % central difference stays the P25 set axis.
      - The mapping script and the mapped matrix are committed with their sha256 before the first fit.
- *Forward model and modulation (B2 (iii)):* emulated (or direct-run) LIS bins are modulated fit-side, per species,
  in the force field with one φ (profiled) and |Z|.
  - p and p̄ use A/Z = 1. He is a single 4He-like species (A/Z = 2); stated limit: 3He is not separate.
  - The LIS is the log-log interpolant in rigidity of the bin values. The modulated bin value is its bin average by
    16-point Gauss–Legendre in ln R. Above the top bin the last two bins' log-log slope is continued.
  - p̄/p = M[p̄_bg + p̄_DM] / M[p], where M[p] is evaluated on the p̄/p bins from the p LIS interpolant. **A ratio is
    never modulated (P17).**
  - The DM term enters on the p̄ flux only (the `pbar` excess templates). The `pbar/p` excess templates are not used
    in fits (review S11).
  - *Validation before any fit:* check this bin-level modulation against `propagation_fit`'s node-level force field
    on the same runs' 553-node isotopic LIS.
    - Points: the stage-B centre, THx 0–2 and the 12 DM design points (DM-off and bb-nfw M100 DM-on).
    - φ values: 0.4, 0.6 and 0.9 GV.
    - Tolerance: |bin − node| ≤ 0.05 σ_data in every judged bin (half of P2-R5's 0.1).
    - A failure stops the fits and is reported; there is no change of tolerance.
- *Parameters:*
  - θ: the source coordinates (γ_H, γ_He, δγ_inj, abund_H, abund_He), φ and the rigidity scale.
  - s = ⟨σv⟩/⟨σv⟩_ref ≥ 0 at one mass.
  - SLIM's θ fits are bounded by the emulator box |z_S| ≤ 2.5, so the emulator is never evaluated outside its
    domain.
- *Statistics:* χ² = rᵀC⁻¹r, r = y − forward(θ, s), the `P2FitDriver` route-M likelihood.
  - **The null fit (s = 0) in this likelihood is the reported null and its goodness of fit**, per dataset and per
    rigidity range (1–8.5, 8.5–42, 42–525 GV for p̄/p). Stage A's 870.0 and 457.8 stay provenance only (review S3).
  - q0(m) and the 95 % CL upper limit (Δχ² = 2.71 above ŝ, one-sided profile likelihood, no CLs) follow P2-R8 and
    the driver. Chernoff ½χ²₁ applies locally.
- *Toys (amends P2-R8; review S1):* each toy is y_t ~ N(μ0, C), with μ0 the null best fit.
  - Because C contains the transport and cross-section members, the toys are unconditional in those auxiliaries:
    marginal, so randomised. The rigidity-scale auxiliary is randomised by drawing its centre from its prior.
  - **A toy fit on a face of the source box is not a failed toy.** Its bounded statistic is kept. The statistic of
    the data and of every toy is the same bounded-fit q0 (or max_m q0), so the toy calibration of that statistic is
    exact and exits no longer cap the global p. The fraction of toys with a face fit is reported.
  - If the DATA fit (null or best DM fit at any scanned mass) lies on a face, the significance and the limits of
    that template set are not computed and are reported, and a re-centred design is a new request (P2-R6).
  - Failed toys (a non-converged fit after the P2-4 restarts) still count as exceeding, and the 2 % stop and the
    Gross–Vitells fallback of P2-R8 still apply to them.
- *Trials set (B2 (vi)):* the global significance is over the 53 bb̄-NFW masses only. Einasto, W⁺W⁻, CosmiXs and the
  0.5 kpc core are reported with local significance and limits, outside the global claim.
- *Templates (B2 (vii)):* the nominal is the raw 2D excess. The ratio-scaled variant (× p̄_1D/p̄_2D) is reported
  beside it.
  - Direction (review S5): a 2D refit to B/C would lower K0 and raise the DM flux. So the nominal most likely
    underestimates the DM flux: its limits are conservative and its significance understated.
- *Family comparison on the P25 propagation axis (review S2):* each family's −2 ln L = χ² + ln det C is evaluated in
  its own P2-R9 likelihood, with the same C_data and C_xs and its own J Σ_T Jᵀ. Δ(−2 ln L) is toy-calibrated (P25,
  p > 0.05 to survive). χ² alone is not compared across families.
- *Interpretation (escalation 88; review B3):*
  - P25 survival is judged in this likelihood. If SLIM does not survive, BIG's direct-run result is the headline,
    with "transport not profiled" stated, and SLIM's emulator result is shown alongside.
  - No excess is called a preference unless all three of these hold:
    - its global significance is ≥ 3σ in every surviving combination (P25);
    - the DM fit's p̄/p goodness of fit has p ≥ 0.01, a threshold fixed here;
    - the excess persists with C_xs included.
  - Every limit from a family whose null p̄/p fit has p < 0.01 is labelled "conditional on a background model that
    fails goodness of fit (p = …)".
- *Stated conventions and limits (review S4–S7, N5):*
  - ⟨σv⟩ is conditional on L = 10 kpc (R2 uses 4 kpc).
  - ρ_⊙ = 0.3 GeV/cm³ at r_⊙ = 8.33 kpc (PPPC); limits scale as ρ_⊙⁻².
  - One force-field φ covers 2011–2018 across the 2012–2014 polarity reversal (an approximation, P1 step 4). DM
    masses whose expected excess lies mostly below 10 GV (bb̄ M ≲ 50 GeV) are modulation-dominated.
  - The 2D tertiary-precision warnings (about 200 per 2D run) are unbounded until a two-run check (tertiary eps
    1e-9 against 1e-7 on one DM-on/DM-off pair) is requested and judged. Until then this is a stated limit.

**Lane dm: VALIDATION catch-up (review S9, S10; 2026-12-03).**
- *P2-R3 re-judged under the escalation-80 amendment: PASS.* Record `$CRFLUX_OUT/p2/bench/p2-r3-amended-judgement.json`,
  sha256 eb24761a…f14bda44.
  - (b) 51/51 bins within max(1e-5, the 6-digit bound); worst −2.15e-5 against a bound of 3.8e-5.
  - (c) 114/114 bins within 0.992–1.044, with the endpoint bins x > 0.95 excluded.
  - The one-sided deviation of about 2e-5 is a stated limit.
- *BIG × xs1 stage A converged at s2* (P2-r21, r25 and r26; Slurm 8117263, 8117289 and 8117581).
  - Fit quality, record `stages-a/fit-quality-BIG-xs1.json` 2e0b7f29…6f73e07b: χ² 457.79/199 (p̄/p 118.8/58, p
    282.9/72, He 55.2/68).
  - φ 0.827 ± 0.029 GV; δγ_inj 0.175.
  - These are provenance only: P2-R9 refits the null in its own likelihood.
- *BIG × xs1 stage B fails P2-R5* (P2-r28, Slurm 8117837, 87/87 ok). Held out 0/18; SH 0.25–8.1 σ_data; TC up to
  37.9 σ_data. Judgement `emulator/sb-big1/judgement.json` 4d1d5a8d…39b14e39. The source diagnosis is
  `lanes/big/diag_sb_big1_source.json` a11a2268…5a22b190 (lane big, P2-BIG-C).
- *Escalations 86–89 as applied here:*
  - 86 (a) was superseded by 87 (c): there is no BIG emulator.
  - 88: BIG's DM scan uses direct runs (lane bigdm), with transport held at BIG's best point and no truncated box.
    This supersedes P2-BIG-C's background-shift systematic as the way BIG enters DM results.
  - 89: rules P2-R9 (this lane) and the S items above.
- *P2-R7 is amended to SLIM only (escalations 87 and 88):* there is no BIG emulator DM design (p2-dm-big1). BIG's
  points, its 1256-run total and its budget lines in P2-R7 no longer apply. Set-2 reuse of set-1 templates stands.
  The review (N3) notes that the reuse is exact for the excess.

**Lane bigdm: rule P2-R10, BIG's dark-matter scan by direct USINE runs (escalation 88, maintainer 2026-12-03; review
B3.2, B4 and S8; committed before any BIG DM freeze or fit; 2026-12-03).**
- *Supersession:* this rule replaces P2-BIG-C's background-shift systematic (417c5e44b) as the way BIG enters the
  P2-2 and P2-3 dark-matter results. The offset δ_k and the "propagation family (BIG)" shifts of P2-BIG-C are no
  longer computed for DM results. BIG gets its own DM fit, from direct runs, in the P2-R9 likelihood. The rest of
  P2-BIG-C stands: there is no BIG emulator, BIG fails P2-R5, and there is no BIG stage B.
- *Likelihood:* P2-R9 (lane dm, f8414c434), unchanged, with BIG's own covariance C = C_data + J Σ_T Jᵀ + C_xs.
  - C_xs is P2-R9's W17 flux-level member (escalation 89 B1). b is BIG's null DM-off p̄/p, and the DM term is not
    scaled by it.
  - The forward model is P2-R9's fit-side bin-level modulation: p̄_bg + s·E and p are modulated separately, and a
    ratio is never modulated. The DM term enters on the p̄ flux only.
  - Statistic, Δχ² = 2.71 limits, Chernoff, toys, the trials set (53 bb̄-NFW masses), the interpretation rules and
    the stated conventions are all P2-R9's.
- *Transport (review B4):* held at BIG's F1C point, V_A 69.138 km/s (the p2-sb-big1 `BIG T centre` transport).
  - There is no transport coordinate and no truncated box or ball.
  - The route-M member J Σ_T Jᵀ is built over the whole data vector, so p̄/p, p and He share one transport
    uncertainty.
  - Σ_T is F1C r16-BIG-6's block over ln D0, δ, V_c, R_break and δ_below, compared through `f1c_fisher_full` (S6).
    V_A is not in Σ_T (as stage A).
  - J is the derivative of the modulated data-level DM-off prediction along the 5 whitened directions. It uses the
    three-point formula of the BIG stage-A rule (unequal steps, e4+ h = 0.3332, the others h = 1).
  - *Starting J:* for xs1, J comes at no cost from the p2-sb-big1 stencil, which sits at the stage-A s2 point
    (`BIG T e0± … e4±` and `BIG T centre`). For xs2 there is no BIG stage B, so a new 10-run stencil is needed: the
    same directions and steps, at BIG × xs2's converged stage-A point.
  - *Iteration (P2-R9):*
    - J is re-modulated at each refit's φ, which costs no run.
    - A new 10-run stencil at the current null θ̂0 is requested only when θ̂0's sources lie more than 0.25 from the
      stencil's sources, in Σ_loc-whitened units (‖z_S‖).
    - P2-R9's 1 % stop and its limit of 3 recomputations apply. Any recomputation that needs runs counts toward the
      3.
- *DM templates (exact construction):* 2D DM-on minus 2D DM-off at one point: the `BIG T centre` item of
  p2-sb-big1, which has the stage-A s2 sources and the 2D geometry of P2-R3 c0003. P2-R7's DM blocks are used
  unchanged.
  - *Linearity in ⟨σv⟩:* at fixed transport, p̄ transport is linear and the DM source is ∝ ⟨σv⟩. P2-R3 (b),
    amended, confirms this to 2e-5, which is a stated limit (the review's N2 agrees). So one DM-on run per channel,
    halo and mass, plus one DM-off run, gives the template at any s.
  - *No dependence on the cosmic-ray sources or on the production table:* the DM source term ρ²⟨σv⟩ dN/dE/2m² and
    the p̄ losses and tertiaries do not involve the p or He injection, nor the p̄ production table. So E does not
    depend on θ_S or on the cross-section set. The DM-off run cancels the secondary exactly.
    - The xs1 templates therefore serve every source point and BIG × xs2. This is P2-R7's set-2 reuse, which the
      review's N3 calls exact.
  - *Run set, P2-R7's full set at BIG's centre:*
    - 1 DM-off;
    - bb̄-NFW at the 53 PPPC masses (the P2-R9 trials set);
    - Einasto bb̄ at 53 masses;
    - NFW W⁺W⁻ at 43 masses (M ≥ 90 GeV);
    - CosmiXs bb̄-NFW and NFW with r_core 0.5 kpc, each at the 13 masses.
    - That makes 176 2D runs. No subset is taken, because BIG may become the headline (below) and then needs the
      same trials set and the same reported sets as SLIM.
  - The ratio-scaled variant (× p̄_1D/p̄_2D) uses `BIG T centre` (1D, existing) and the DM-off run.
- *Source profiling: linear source Jacobians from direct runs, checked by direct runs.* θ is (γ_H, γ_He, δγ_inj,
  ln abund_H, ln abund_He), plus φ and the rigidity scale fit-side. There is no source box.
  - *Null refit in the P2-R9 likelihood:* a staged Levenberg–Marquardt search with direct 1D runs, started at the
    stage-A best point.
    - Every 1D run of this rule uses the p2-sb-big1 base item, whose observables are p̄/p, p̄, p and He. For xs2 it adds the set-2 production key, as make_stage_b_design.py does for BIG-xs2. The
      stage-A cache has no p̄ bins, so stage 1 re-runs the 5 forward steps at the stage-A point. Its centre is the
      existing `BIG T centre`.
    - Each stage is one request: the trial point and its 5 forward source steps (stage A's steps), 6 runs. φ and the
      rigidity scale cost no run.
    - Stop rule: stage A's (predicted decrease ≤ 0.1 in −2 ln L). The cap is 6 stages per cross-section set, J
      recomputations included; beyond that, stop and report.
    - The null's last Jacobian J_S at θ̂0 is the source Jacobian of every DM hypothesis.
  - *DM hypotheses h* (template set × mass): ln y(θ) = ln y(θ̂0) + J_S (θ − θ̂0) for the p̄, p and He LIS bins of
    the 1D runs. The p̄ flux adds s·E_h, and the result is modulated per P2-R9. ŝ, q0(m) and the upper limit s_up
    are profiled over θ and the fit-side parameters. No USINE run is needed per hypothesis.
  - *Checks: 23 direct 1D runs per cross-section set,* each at a profiled source point of the linear model:
    - s_up at the 13-grid masses of bb̄-NFW (13 runs);
    - ŝ and s_up at the best mass m̂ of each of the 5 template sets (10 runs; a point equal to θ̂0 is not re-run).
    - A check passes when two conditions hold:
      - the direct and the linear prediction, modulated at that fit's φ, agree within P2-R5's accuracy (≤ 0.1
        σ_data in every judged p̄/p, p and He bin);
      - and |χ²_direct − χ²_linear| ≤ 0.1 at that (θ, s).
  - *Domain of the linear model:* r_acc is the largest ‖z_S‖ (Σ_loc-whitened distance from θ̂0) among the passed
    checks. A hypothesis must be refined if a check of it failed, or if its profiled point at ŝ or at s_up lies
    beyond r_acc.
  - *Refinement:* the same staged search with direct runs, for that hypothesis at its s. The source model is then
    re-linearised at the direct point, and ŝ, q0 and s_up are recomputed and checked.
    - At most 3 stages (18 runs) per hypothesis and at most 8 hypotheses per cross-section set.
    - If more is needed: stop, report to the maintainer, and send no further runs for that set.
    - No hypothesis is extrapolated, and none is bounded.
  - *Toys (P2-R9, P2-R8):* toys use the linear source model at θ̂0, with no bound and no USINE run. The fraction of
    toy fits beyond r_acc is reported; their statistic is kept, as P2-R9 keeps face fits.
- *P25 survival (escalation 89 S2):* judged on the family axis with P2-R9's comparison. Each family's
  −2 ln L = χ² + ln det C is taken in its own P2-R9 likelihood, with the same C_data and C_xs; Δ(−2 ln L) is
  toy-calibrated and the family survives at p > 0.05.
  - BIG's value comes from its direct-run null.
  - If SLIM does not survive, BIG's direct-run result is the P2-2/P2-3 headline, with "transport not profiled"
    stated, and SLIM's emulator result is shown alongside.
  - If both survive, both are tabulated per P25.
- *Cross-section sets:*
  - xs1 now.
  - xs2 when BIG × xs2 stage A has converged (lane xs2, p2-sa-big2y-s<k>). Its null refit, J stencil and checks
    are its own, and its templates are xs1's.
  - If that stage A does not converge, there is no BIG × xs2 DM result, and this is stated.
- *Stated limits:*
  - Transport is not profiled (held at F1C; route-M linearised at the best point; e3/e4 ln-curvature 0.08 and
    0.15 per unit z², P2-R5).
  - The DM template's own transport dependence is not in J (J is the DM-off derivative, as in P2-R9 for SLIM).
  - The background is 1D and the excess 2D (CP1, as P2-R7).
  - L is 10 kpc.
  - Linearity in ⟨σv⟩ holds to 2e-5.
  - BIG's source response is linear only inside r_acc (P2-BIG-C found it not quadratic over |z_S| ≤ 2.5).
- *Run count (exact), xs1 / xs2:*

| item | xs1 E / W | xs2 E / W |
|---|---|---|
| 2D templates | 176 / 176 | 0 / 0 (reuse) |
| starting J stencil | 0 / 0 | 10 / 10 |
| J recomputations | 10 / 30 | 10 / 30 |
| null refit stages | 12 / 36 | 12 / 36 |
| checks | 23 / 23 | 23 / 23 |
| refinements | 0 / 144 | 0 / 144 |
| **total** | **221 / 409** | **55 / 243** |

  - The lane's total is **276 expected and 652 worst** in runs.
  - The worst counts every stage and recomputation cap reached and 8 refinements per set. Slurm retries are
    counted per request in `lanes/reserved.json` (chunks × max_attempts).
  - Projection: 1821/2843 (P2-BIG-C) + 276/652 = **2097 expected and 3495 worst**, against the cap 5000. Each
    request is checked against the cap first.
- *Campaign 1, p2-dm-big1d (BIG × xs1 templates):*
  - Generator `$CRFLUX_OUT/p2/lanes/bigdm/make_bigdm_design.py`, sha256 9ff88cc8…57da. Usage: `<p2-sb-big1
    requests.json> <registry> <run worktree plugin root> <out requests.json>`.
  - It asserts:
    - 176 items, 175 with DM;
    - the base sources equal to sigma-loc-BIG-xs1's best point;
    - no duplicate;
    - provider_version equal to the registry's;
    - offline_check_requests with no problem, every DM item checked.
  - Chunk c0000 is bb̄-NFW M100 (DM-on), and c0001 is DM-off.
  - It runs from run worktree `crflux-p2-run-bigdm-1` at this commit, which holds the S3 guard (19703c78b) in its
    job code. So a pilot is needed:
    - c0000 at edr2-al9_short_serial, 01:00:00, 2000 MB, 1 CPU, throttle 1.
    - Pass: chunk ok, response ok, USINE's last_run log with a DM source count ≥ 1, p̄ LIS finite and > 0,
      normalisation done, and no "convergence not reached".
  - Then c0001–c0175: edr2-al9_moderate_serial, 1 CPU, 2000 MB, 00:30:00, max_attempts 2, throttle 100.
  - Provider-batch, chunk size 1, seed 20261214000, frozen with `freeze_stage_b.sh` and the base config
    p2-r3-dm-check-r3-full.
  - The later requests of this rule (null stages, stencils, checks, refinements) are 1D no-DM runs of the stage-A
    kind. They need no pilot, and each is frozen with its points recorded before it is sent.
- *Collection and template checks:* lane dm's `check_dm_chunks.py` checks apply (response ok, LIS finite and > 0,
  normalisation done, USINE DM count 1 on DM-on and 0 on DM-off). Each DM-on request must equal the DM-off request
  apart from the dark_matter block. E must be ≥ 0 in every p̄ bin, up to the 6-digit output precision, and a
  negative bin beyond that is reported.

**Lane dm: escalation 90, the maintainer's amendment of the DM bin selection (CP1 notice; committed as rule text
before the re-judgement; 2026-12-03).**
- *Amendment (P2-R5 DM rule as applied to P2-R7's templates; like escalation 80):* a template is *untested* when, at
  ⟨σv⟩_ref, no held-out bin of p̄/p or p̄ has a direct excess ≥ 1 % of DM-off. An untested template is judged on the
  bins where its direct excess at 10 × ⟨σv⟩_ref is ≥ 1 % of DM-off, i.e. where the excess at ⟨σv⟩_ref is ≥ 0.1 % of
  DM-off. In those bins it needs |emulator − direct| / direct ≤ 5 %, with both evaluated at 10 × ⟨σv⟩_ref.
  - Emulator and direct excess are both exactly linear in ⟨σv⟩ (P2-R3 (b), amended), so the relative error does not
    change. Only the bin selection does.
  - A template that has at least one bin at ⟨σv⟩_ref keeps the original selection. A template still without a bin at
    10 × ⟨σv⟩_ref fails.
  - Unchanged: the 5 % tolerance, the held-out points (THx 0–2, ≥ 20 %), the observables (p̄/p and p̄), and the
    trained model (`emulator/dm-slim1/model.json`, sha256 86b0218c…3112). No retraining and no new runs.
- *What is recorded:*
  - the original judgement, recomputed, which must equal `dm-judgement.json` (29dfa38e…7ff9) and the model's own
    accuracy block;
  - the amended judgement;
  - for both, the linear-only variant (template curvature removed) reported beside it. Per the curvature amendment
    (dd29fb34c), the verdict is that of the model as trained, which carries the shared SLIM spec's diagonal
    transport curvature rather than P2-R7's "transport enters linearly".
- *Tool:* a new `judge-esc90` command of `$CRFLUX_OUT/p2/lanes/dm/dm_stage.py` writes
  `emulator/dm-slim1/dm-judgement-esc90.json`. `dm-judgement.json` is not rewritten. The tool's new sha256 and the
  result follow in the next entry.

**Lane dm: escalation 90 re-judgement of the SLIM DM templates: PASS 53/53 under the amendment (CP1 notice;
2026-12-03).**
- *Tool:* `$CRFLUX_OUT/p2/lanes/dm/dm_stage.py` `judge-esc90`, sha256 9f94ca2e…569e. Its `runs`, `train` and `judge`
  are unchanged from 6d7c4339…ab2b. The model is unchanged (86b0218c…3112); there was no retraining.
- *Record:* `emulator/dm-slim1/dm-judgement-esc90.json`, sha256 3391692f…5763. `dm-judgement.json` (29dfa38e…7ff9)
  is kept as is.
- *Original judgement (P2-R5 as written), recomputed:* FAIL, 48/53. It equals `dm-judgement.json` template by
  template and agrees with the model's own accuracy block. M6000–M10000 fail only as untested. The worst tested error
  is 0.84 % (M1500, THx 1, p̄ bin 0).
- *Amended judgement (escalation 90):* **PASS, 53/53.** Only M6000–M10000 are judged at 10 × ⟨σv⟩_ref. Their bins and
  worst errors are:

  | template | bins | worst error |
  |---|---|---|
  | M6000 | 142 | 0.082 % |
  | M7000 | 124 | 0.077 % |
  | M8000 | 108 | 0.072 % |
  | M9000 | 96 | 0.069 % |
  | M10000 | 84 | 0.065 % |

  The other 48 templates keep their original bins. The worst over all 53 is 0.84 %, against the 5 % tolerance.
- *Linear-only variant (template curvature removed; reported, not the verdict, per dd29fb34c):* also 48/53 under the
  original rule and 53/53 under the amendment. The worst error is 2.35 %. For M6000–M10000 it is 0.13–0.18 %.
- *Note carried with the result:* the DM templates carry the shared SLIM spec's diagonal transport curvature, not
  P2-R7's "transport enters linearly". This was fixed before training (dd29fb34c). The verdict is that of the model
  as trained, which is what the provider evaluates.
- *Consequence:* the SLIM DM emulator `emulator/dm-slim1/model.json` is validated for P2-2/P2-3 on all 53 bb̄-NFW
  masses, the P2-R8/P2-R9 trials set. Its status flag in the model file stays `unvalidated`, as written by `train`.
  This record is the validation.

**Lane dm: P2-r32 collected (p2-dm-slim1 resubmit, Slurm 8154733) and escalation 91 (2026-12-03).**
- *Outcome:* 50 of the 52 a02 chunks are done. The campaign stands at 768 done and 2 failed. Status record:
  `batch/p2-dm-slim1-status-2.json`, from `batch_campaign status` with the retry configuration, run from run11.
- *Checks:* all 768 done chunks pass (718 a01 and 50 a02), with the same criteria as the first collection: 0
  "convergence not reached", max Max(Δq)/q 2.2e-16, USINE DM count 1 in all 756 DM items and 0 in all 12 DM-off
  items.
  - The checker is `lanes/dm/check_dm_chunks.py`, now sha256 e7c27206…5750. It reads the response named by the
    chunk's latest attempt record, because a retried chunk keeps its a01 folder. The check criteria are otherwise
    unchanged.
  - Record: `lanes/dm/p2-dm-slim1-collect2.json` (ee9ec393…731b).
- *Elapsed time of the a02 chunks (median / max):* W⁺W⁻-NFW 472/476 s, bb̄-CosmiXs-NFW 457/462 s, bb̄-Einasto 469/484 s,
  and bb̄-NFW core 0.5 kpc 461/483 s. The core-0.5 set had never been measured before.
- *The 2 failures:* c0690 and c0691 (centre-only bb̄-Einasto M1700 and M2000) failed on hpa-wn30 again.
  - In the runner's protected-mode probe, a stat of the campaign's absent `hep-research.project.json` returned
    EACCES on that node. Elsewhere it is ENOENT. Exit 1 after 2 s and 13 s; USINE never started.
  - Attempts were exhausted (max_attempts 2, max_resets 0).
  - *Escalation 91 (maintainer):* a new 2-run campaign, `p2-dm-slim1-r2` (request P2-r39).
    - Its two items are byte-identical to items 690 and 691 of p2-dm-slim1, item seeds included. The requests file
      is sha256 5ed90c5b…000b.
    - New campaign seed 20261207100. Run11 at 279899f47, 01:00:00, 2000 MB, max_attempts 2. Bundle 3ab381f1…80b9,
      verify-bundle identical.
    - The limits of p2-dm-slim1 are unchanged and there is no node exclusion.
- *What the 52 feed:* all are centre-only chunks at SLIM T centre.
  - They give the P2-3 local-significance and limit lines of bb̄-Einasto, W⁺W⁻-NFW, bb̄-CosmiXs-NFW and bb̄-NFW core
    0.5. These sit outside the 53-mass bb̄-NFW global claim (P2-R9 trials set), so their P2-2 centre lines are local
    only.
  - Under P2-R9, transport is held at the best point. A centre-only template is read at T centre, which is a stated
    limit if SLIM's null best point leaves the centre.
  - The bb̄-Einasto line lacks M1700 and M2000 until P2-r39 is collected.
- The P2-r32 reservation is removed from `lanes/reserved.json`, and P2-r39's (2 runs, worst 4) is added.

**Lane bigdm: P2-R10 null refit stage 1 collected (P2-r38, p2-bigdm-null1-s1, Slurm 8155215), generator hashes, the
BIG × xs1 direct-run store and the source Jacobian at the stage-A point (2026-12-03).**
- *Generator of record of P2-r38 (approver note):* `$CRFLUX_OUT/p2/lanes/bigdm/make_bigdm_1d.py` mode `null-s1`,
  sha256 797b2018e332be78e78f8f9fdfe397e516a9a8981d50ced691bc00edf6b34278. Its requests.json is b2aed77f…ff6e3.
  Any later mode of this script gets a new hash, which is committed here before the first freeze that uses it.
- *Collection:* 5/5 chunks done in one attempt, exit 0. Each chunk was checked by `$CRFLUX_OUT/p2/lanes/bigdm/bigdm_runs.py`
  (sha256 ec8ffd0d…f5af2a) `merge`, and passed every check:
  - the attempt passed, with one usine 0.8.1 response of status ok;
  - edges equal the request bins, and values are finite and > 0 for p̄/p, p̄, p and He;
  - quantity and species are as requested;
  - the response's parameter point equals the requested point in every key;
  - USINE's last_run log has NORMALISATION DONE and no "convergence not reached".
- Each run differs from p2-sb-big1's `BIG T centre` only in its own source coordinate, by stage A's step: γ_H and γ_He
  +0.002, δγ_inj +0.005, abund_H and abund_He ×1.002 (ln step 0.002). The reservation is removed.
- *Store:* `$CRFLUX_OUT/p2/emulator/bigdm-xs1/runs.json`, sha256 dfb4d687…2109d, 16 runs.
  - 11 come from p2-sb-big1 (`BIG T centre` and `BIG T e0±…e4±`). Values are from runs.json 1ae73011…1fc, points from
    its requests.json, and each response hash was re-checked against its chunk.
  - The other 5 are the stage-1 runs.
- *Source Jacobian J_S at the stage-A s2 point:* `bigdm_runs.py source-jacobian`, giving
  `emulator/bigdm-xs1/source-jacobian-s1.json`, sha256 ddec2925…7505a.
  - It is d ln y_LIS / dθ_S on the p̄/p, p̄, p and He LIS bins, by forward differences, with
    θ_S = (γ_H, γ_He, δγ_inj, ln abund_H, ln abund_He).
  - Sanity: ∂ ln p/∂ ln abund_H = 1 and ∂ ln He/∂ ln abund_H = 0 exactly. ∂ ln He/∂ ln abund_He is 0.96–0.99, the rest
    being secondary ³He.
  - This is the LIS-level J_S. Modulation and the data-level J follow P2-R9's fit-side forward model.
- *Next (P2-R10):* stage 2, the LM trial point of the null in the P2-R9 likelihood plus its 5 forward steps. It waits
  for lane dm's P2-R9 code to be committed: the bin-level modulation with its validation, and the C_xs mapping with its
  sha256. No BIG fit is run before then.

**Lane xs2: SLIM × xs2 stage A converged; stage-B design p2-sb-slim2y (2026-12-04; committed before its freeze).**
- *Stage A* (P2-R6; p2-sa-slim2y-s0…s3, Slurm 8153244/8154305, 8154651, 8155166, 8155376; 24 runs, all ok on the first
  attempt, normalisation done, no convergence warning). The staged LM search **converged** after 3 stages: −2lnL
  2094.40 → 949.23 → 903.78 → 903.56, last predicted decrease 0.020 < 0.1, no coordinate at a bound. Record mode at s4
  stops at verdict-iteration-1 (72 verdict-stencil points, dropped by P2-R6 as for SLIM × xs1 s6; never requested).
  - Best point: γ_inj,H 2.32842, γ_inj,He 2.27460, δγ_inj 0.42310 (≥ 0), abund_H 46.102, abund_He 17.501,
    φ_2011–2018 0.52613 GV. √diag Σ_loc: 0.00807, 0.00734, 0.0820, 0.0373, 0.0317.
  - `$CRFLUX_OUT/p2/stages-a/sigma-loc-SLIM-xs2.json` sha256 b3c43138…dd7b19 (sigma_loc.py ed31f527…).
  - *Fit quality (CP1 notice):* p̄/p 157.6/58, p 664.7/72, He 77.0/68, other rows 4.3/1; total 903.6/199
    (`stages-a/fit-quality-SLIM-xs2.json` d537e64b…8152). Set 1 for comparison: 142.7/58, 643.6/72, 81.8/68, total
    870.0. The p misfit is the N2 inheritance already carried as a stated limit; set 2 is 33.6 worse in total, 14.9 of
    it in p̄/p.
- *Stage B, cross terms from the start* (P2-R6 addendum, escalation 81): `make_stage_b_design.py` 5ead11a1…e0d7
  (6014cc7ef), `SLIM <sigma-loc-SLIM-xs2.json> registry-run12.json … SLIM-xs2`: 60 items, 13 held out, roles
  train-transport 9, train-transport-cross 12, heldout-transport 3, train-source 26, heldout-source 7, heldout-joint
  3; no point pulled; every item declares the extended table be8c6c1e; addendum seeds 2026120461–64.
  - Campaign **p2-sb-slim2y**, requests sha256 753671fd…4054, design record `designs/p2-sb-slim2y.design.json`
    8241abd8…fc0b. Provider-batch, chunk size 1, plan seed **20261215000**, frozen with `freeze_stage_b.sh` from
    run worktree crflux-p2-run12 (f2f97fa31, escalation-85 fix; same job kind as the passed P2-r29 pilot) with the
    base config p2-bg-design-1 (moderate, 2000 MB, 00:15:00, max_attempts 2).
  - Then `stage_b.py` train and judge under the **unchanged** P2-R5. Fail: the pipeline stops and goes to the
    maintainer. Pass: SLIM × xs2's DM reuses the set-1 templates (escalation 82, P2-R7 item 2).

**Lane dm: escalation 93, the P2-R9 forward model amended (maintainer, variant (c); decisions.md ca0481ab8;
committed as rule text before the code and the check; 2026-12-03).**
- *Why:* the modulation check of P2-R9 as written failed. 27 runs × φ 0.4/0.6/0.9 against propagation_fit's
  node-level force field gave worst He 0.78σ, p 0.49σ and p̄/p 0.11σ (`lanes/dm/p2r9-modcheck-as-written.json`,
  8d780093…). There were two causes:
  - The bin values placed at the bin centres miss the in-bin curvature: up to 1e-3 relative at φ = 0, and 1.4 % in
    the top p bin.
  - Single-species He, where 3He (1–10 % of He, A/Z = 1.5) gives −0.8 % at low R.
- *Amended forward model (replaces P2-R9's interpolant and its He clause; everything else in P2-R9 stands):*
  - The LIS of each species is a **natural cubic spline in (ln R, ln J)** with knots at the geometric bin centres.
    The knot values are solved so that the **16-point Gauss–Legendre bin average (in ln R) of the spline equals each
    LIS bin value**: bin-average preserving, by fixed-point iteration to |Δ ln| ≤ 1e-12 or 200 steps, else refused.
    Outside the first and last knot the spline's natural (linear in ln–ln) continuation is used.
  - **He = 3He + 4He.** Each part is a bin-average-preserving spline of f₃·He and (1 − f₃)·He. Each is modulated with
    its own A and |Z| = 2 (3He: A = 3; 4He: A = 4; masses from core.constants.physical), and the two are summed per bin.
    f₃ is the 3He fraction of the He LIS bin averages, from an isotopic_lis.
    - *SLIM (option (i)):* f₃ per He bin from the SLIM T-centre DM-off run, as a fixed input. No retraining.
      **Before any fit**, f₃ is checked on the source-varied stage-B points, and the check is recorded. The
      criterion is that the fixed f₃ changes no modulated He bin by more than 0.05 σ_data at φ 0.4/0.6/0.9 against
      the point's own f₃.
    - *BIG (lane bigdm):* each direct run uses its own isotopic_lis.
  - p and p̄ (A = 1) and the ratio formed after modulation are as before.
- *Check (unchanged tolerance 0.05 σ_data):* the full check on the 27 runs × 3 φ is recorded with the amended code.
  For the method check, each run uses its own f₃. A failure stops the fits and is reported.
- The variant was previewed on the same runs before this text (lanes/dm/p2r9-modcheck-candidate-spline.json: worst
  p 0.041σ, He 0.015σ, p̄/p 0.009σ). The recorded check is the one with the committed code.

**Lane xs2: BIG × xs2 stage A converged (2026-12-04).**
- *Stage A* (P2-R6; p2-sa-big2y-s0…s3, Slurm 8154306, 8154621, 8155096, 8155325; s3's c0002/c0003 were lost on
  hpa-wn30 (signal 53, the payload never started) and were rerun unchanged as p2-sa-big2y-s3-r2, Slurm 8155684,
  under escalation 94; the merge by point hash added exactly those 2). 24 good runs, all ok, normalisation done, no
  convergence warning. The staged LM search **converged** after 3 stages: −2lnL 489.59 → 469.82 → 469.52 → 469.28,
  last predicted decrease 0.085 < 0.1, no coordinate at a bound. Record mode at s4 stops at verdict-iteration-1
  (verdict stencils, dropped by P2-R6; never requested).
  - Best point (transport held at BIG's P2-R4 t0): γ_inj,H 2.40331, γ_inj,He 2.35375, δγ_inj 0.15783 (≥ 0),
    abund_H 66.964, abund_He 24.600, φ_2011–2018 0.81878 GV (σ 0.029). √diag Σ_loc: 0.0107, 0.0129, 0.117, 0.0472,
    0.0557. `$CRFLUX_OUT/p2/stages-a/sigma-loc-BIG-xs2.json` sha256 f534dffc…fc1e.
  - *Fit quality (CP1 notice):* p̄/p 128.6/58, p 284.8/72, He 55.0/68, other rows 0.85/1; total 469.3/199
    (`stages-a/fit-quality-BIG-xs2.json` d7e03a75…a9f8). BIG × xs1 for comparison: 118.8/58, 282.9/72, 55.2/68,
    total 457.8.
  - No BIG × xs2 stage B (P2-BIG-C, P2-R10). The best point and Σ_loc go to lane bigdm for the BIG × xs2 null refit.

**Lane bigdm: BIG × xs2 null refit started under P2-R10 (BIG × xs2 stage A converged, lane xs2 ca6546209), generator
hash before the freeze, and P2-r36's pilot (2026-12-03).**
- *Generator:* `$CRFLUX_OUT/p2/lanes/bigdm/make_bigdm_1d.py`, sha256
  e79092e2e0336d73670b5dca34266f2b9969c33324b7d6b444df2114e508111f. It has three modes:
  - `null-s1`, unchanged: it regenerates P2-r38's requests b2aed77f… byte for byte.
  - `stage`: one later stage, the trial point and its 5 forward source steps; optional `xs2`.
  - `xs2-start`: below.
- *Correction to the previous entry:* stage A's abundance step is ×e^0.002 (ln step 0.002), not ×1.002.
- *BIG × xs2 first request (`xs2-start`, 16 runs):* the rule's xs2 starting stencil (10) plus null stage 1 (6).
  - *Base:* p2-sb-big1 `BIG T centre` plus the set-2 production key `declared:be8c6c1e…:dSdEProd_pbar_1H4He+HHe_Winkler17ext.dat`.
    This is make_stage_b_design.py's key, and the table's sha256 is re-checked.
  - *Centre:* p2-sa-big2y-s3 point 0, the converged point (−2lnL 469.28; γ_H 2.40331, γ_He 2.35375, δγ_inj 0.15783,
    abund_H 66.9638, abund_He 24.6000).
  - *What the generator asserts:*
    - stage A's transport block, including the set-2 key, equals the base;
    - every non-source parameter equals P2-R4's BIG t0, which is the transport of p2-sb-big1's stencil;
    - s3 points 1–5 equal the centre plus stage A's steps.
  - The centre is re-run because the stage-A cache has no p̄ flux bins.
  - *Stencil:* p2-sb-big1's 10 `BIG T e<k>± h=…` transport points (e4+ h = 0.3332, the others h = 1) with the xs2
    sources. These are the same directions and steps, at the same transport point.
  - The templates are xs1's (P2-R10).
- *Fit-side tool (not yet run on data):* `bigdm_fit.py`, sha256 e628dc42…b171. It holds:
  - the linear source LIS model;
  - the route-M unequal-step three-point J, with the W Σ_T Wᵀ = 1 check;
  - a record-mode staged LM with stage A's constants and P2-R10's 6-stage cap;
  - ‖z_S‖.
  Its self-test passes. Its data-model hook refuses until lane dm's P2-R9 likelihood, as amended by escalation 93, is
  committed.
- *P2-r36 pilot (Slurm 8155375, c0000 bb̄-NFW M100):* PASS on every committed condition.
  - Done in 1 attempt, 453 s, MaxRSS 362 MB, on hpa-wn25.
  - USINE log "(ASTRO=1, DM=1)", NORMALISATION DONE, converged.
  - The 553-node 1H-bar LIS and all 256 bins are finite and > 0.
  - The full run c0001–c0175 was sent as P2-r45 (dry run s002, plan_digest a6f713b7…).

**Lane xs2: p2-sb-slim2y collected 59/60; c0007 rerun; `stage_b.py` reads a rerun campaign (2026-12-04; committed
before training).**
- P2-r43 (p2-sb-slim2y, Slurm 8155771): 59/60 done on the first attempt, ok, normalisation done, no convergence
  warning. c0007 (`SLIM T e3+ h=1.0000`) FAILED on hpa-wn30 (signal 53, 3 s, no logs, empty output): the payload
  never started. As in escalation 94, item 7 is copied unchanged (canonical JSON identical) into the 1-run campaign
  **p2-sb-slim2y-r2** (requests 0def843b…da6d, seed 20261215010, run12, freeze_stage_b.sh; config c600e3eb…).
- *`stage_b.py` is now c9b0bb60…4a1e* (was 8c187c91…8e7c, kept as `stage_b-250f0594d.py`). The only change: a
  label may appear in two campaigns when the items are identical, and exactly one of them must have an output
  (otherwise it refuses). Training and judgement are unchanged. `test_stage_b.py` still passes, 7/7.
  - Stage B is then read as `stage_b.py runs campaigns/p2-sb-slim2y,campaigns/p2-sb-slim2y-r2 …`.

**Lane dm: P2-R9 code (885d06438), the escalation 93 modulation check (PASS), the SLIM 3He-fraction check (PASS,
reference corrected to the 1D T-centre run), C_xs mapped, and P2-r39 collected (2026-12-03).**
- *Code (examples/pbar-dm-search; tests in test_p2_likelihood.py and test_p2_fit_driver.py; check_naming and
  reference_inventory --check pass):*
  - `p2_likelihood.py` (sha256 4a9d833a…7656), shared by SLIM and BIG and family-agnostic:
    - the escalation 93 forward model: `SplineLIS`, `modulate_helium`, `helium3_fraction`, `modulated_observables`;
    - `node_level_reference`, propagation_fit's node-level path;
    - the W17 mapping (`read_w17`, `map_cross_section_covariance`, `cross_section_member`, CLI `map-cxs`);
    - `iterate_jacobian` (at most 3 recomputations, 1 % of a column's maximum) and `jacobian_central`;
    - `family_minus_two_log_likelihood` and `family_comparison` (χ² + ln det C).
  - `p2_fit_driver.py` (sha256 9dc0da2a…6d09, DRIVER_VERSION 2):
    - `likelihood(..., extra_covariance=C_xs)`;
    - `RouteMLikelihood.log_det` and `.minus_two_log_likelihood`;
    - `global_toys` keeps face fits, as P2-R9 amends P2-R8 (review S1). A toy fit on a box face keeps its bounded
      statistic and is counted in `n_face` and `face_fraction`. A data fit on a face (the null, or the best fit at
      any mass) gives status `not-computed`, reason `data-fit-on-face`. `test_box_face_fails_the_toy` is replaced
      by `test_box_face_toy_is_kept` and `test_data_fit_on_face_is_not_computed`.
- *Modulation check, forward model of escalation 93 (27 runs × φ 0.4/0.6/0.9, each run's own f₃; tolerance
  0.05 σ_data): PASS.*
  - Worst: p 0.041σ (bin 1, THx 2, φ 0.4), He 0.015σ, p̄/p 0.009σ. No bin is over the tolerance; the largest
    relative difference is 4.7e-4.
  - Record `lanes/dm/p2r9-modcheck-esc93.json` (ba890d89…3e04), from `lanes/dm/check_modulation.py`
    (04bcac49…13ad).
  - The failing check of P2-R9 as written (`p2r9-modcheck-as-written.json`, 8d780093…) was made with a pre-amendment
    version of p2_likelihood.py (sha256 in the record), which was not committed. That version is superseded.
- *SLIM 3He fraction (escalation 93 option (i)): reference corrected, then PASS.*
  - The escalation-93 rule text above named the T-centre *DM-off* run. That run is 2D, from the DM campaign's P2-R3
    geometry. The SLIM background emulator (sb-slim1x), whose He LIS bins the fits use, is trained on 1D runs.
  - At T centre, the 1D and 2D runs differ in f₃ by about 33 %. Against the 2D reference, every 1D stage-B point
    fails, including the 1D T-centre run itself: 0.11σ, record `p2r9-he3-fraction-check-2d-ref.json`
    (658f696d…54f).
  - **Correction (the maintainer's "SLIM T-centre runs", made concrete before any fit):** f₃ is taken from the 1D
    T-centre run of the background geometry, p2-sb-slim1 c0000 'SLIM T centre'.
  - Check on the 34 runs (the T centre and the 33 source-varied stage-B points: S axial0–9, S corner10–25, SH 0–6)
    at φ 0.4/0.6/0.9: **PASS**, worst 0.0056σ. f₃ varies by at most 5.6 % relative across the source points.
    Record `lanes/dm/p2r9-he3-fraction-check.json` (3c0697e2…48e5), from `check_he3_fraction.py` (453b90b5…d610).
  - BIG's direct runs use their own isotopic_lis (lane bigdm).
- *C_xs mapped onto the 58 p̄/p bins (P2-R9; committed by sha256 before any fit):*
  - Record `$CRFLUX_OUT/p2/fit-records/cxs-w17/cxs-w17-pbar-p-2021.json`, sha256 a370a625…0bd7, written by
    `p2_likelihood.py map-cxs` from W17's ancillary files. Their sha256 match the profile (4f455663…5040 and
    a7dc4841…2353).
  - Our bins 1–250 GV coincide with W17's PRL-117 bins. Only the top bin (330–525 GV) holds W17's last value
    (s = 0.0717).
  - The mapped ρ has min eigenvalue −4.3e-15, PSD to rounding; C stays positive definite through C_data. SLIM and
    BIG share the p̄/p edges, so one map serves both.
- *J at the null best point:* `iterate_jacobian` is in place. Its first use is the P2-2/P2-3 SLIM fit preparation
  (null fit in the P2-R9 likelihood), which records J, the iterations and θ̂0.
- *P2-r39 collected (p2-dm-slim1-r2, Slurm 8155438):* 2/2 done at a01 (461 s and 447 s, hpa-wn27), and both pass
  check_dm_chunks.
  - Record `lanes/dm/p2-dm-slim1-r2-collect1.json` (6396aa21…c15b).
  - Following the approver, items 690 and 691 are taken only from p2-dm-slim1-r2. p2-dm-slim1 c0690 and c0691 stay
    counted as failed.
  - The bb̄-Einasto centre line is now complete. The reservation is removed.

**Lane xs2: SLIM × xs2 local emulator PASSES P2-R5 (2026-12-04).**
- Runs: P2-r43 p2-sb-slim2y (Slurm 8155771, 59/60) plus P2-r47 p2-sb-slim2y-r2 (Slurm 8156505, c0007 rerun
  unchanged, ok, normalisation done, the extended table read). `stage_b.py` c9b0bb60 `runs` gives 60 runs, each label
  read from exactly one campaign: `emulator/sb-slim2y/runs.json` cc22c09f…12bf.
- `stage_b.py train` (emulator_pbar_model.py of crflux-p2, transport_cross true; targets bg-1 47c216a0…, fixed
  fixed-SLIM.json): model db3a136e…f750. The judgement under the **unchanged** P2-R5 is a **PASS**: 13/13 held out
  (21.7 %), TH 3/3 (worst 0.0093 σ_data), SH 7/7 (0.037), J 3/3 (0.021); the worst is SH 3, He bin 64, 0.37 of the
  0.1 σ_data limit, and it agrees with the model's own accuracy block. `emulator/sb-slim2y/judgement.json`
  da0d8761…d3d1.
- *Consequence (escalation 82, P2-R7 item 2):* SLIM × xs2's DM uses the set-1 SLIM DM templates (emulator/dm-slim1,
  judged 53/53 under the escalation-90 amendment) with this background emulator; CP1 notice: set 2 reuses set 1's
  DM templates.

**Lane dm: P2-R9 made concrete for the SLIM fits, rule text before the code, the fits and any toy (2026-12-04).
Nothing in P2-R8, P2-R9, escalation 93 or P2-R10 is relaxed; the items below fix what those rules leave open.**
- *Correction to the P2-R9 code (885d06438) before any fit:* `SplineLIS` continued the end cubic pieces of scipy's
  natural spline outside the first and last knot. Escalation 93's text says the natural *linear* (ln–ln)
  continuation. The code is brought to the text: outside the end knots the spline is continued linearly with its
  end slopes. The escalation-93 modulation check and the SLIM f₃ check are rerun with the corrected code, tolerance
  unchanged; a failure stops the fits and is reported. The fixed-point solve is unchanged (same steps and stop);
  it is only evaluated through a cached spline basis, which gives the same numbers to rounding (tested).
- *Rigidity scale, "profiled as in stage A" (P2-R9 Data vector):*
  - One standardised shift ν, prior N(0, 1), shared by p and He with widths w = 0.034 TV⁻¹ each (the records'
    `ams02:scale_uncertainty`; stage A's `widths_tv`). p̄/p is not shifted (as stage A).
  - Forward model: μ_d(ν) = μ_d + ν · [−(g + 2) w R̃ μ_d] for d = p, He, with g = d ln μ_d / d ln R̃ by
    `numpy.gradient` of the prediction at the bin geometric centres R̃ (propagation_fit `rigidity_shift`, first order,
    stage A's form).
  - C_data for p and He: the H2 `@no-rigidity-scale` member plus the escalation-60 remainder r rᵀ,
    r = √max(tab² − shift², 0), tab the `.h1.json` record's rigidity_scale column and shift
    `propagation_fit.rigidity_shift_at_data` at the data. p̄/p: its `.cov.json`. Block-diagonal across datasets.
  - The likelihood gets one pseudo-row (ν − a)/1, a = 0 for the data. ν is bounded to [−10, 10]
    (propagation_fit RIGIDITY_SHIFT_BOUNDS).
  - *Toys:* y_t ~ N(μ0, C) as before, and the auxiliary a_t ~ N(ν̂0, 1), the auxiliary measurement's pdf at the
    generating point θ̂0 (this is what P2-R9's "centre drawn from its prior" means for a toy generated at θ̂0). The
    y draws keep P2-R8's seeded generator; a_t comes from a second generator seeded with (seed, 1).
- *Parameters and bounds (SLIM):* θ = (z_S, φ, ν), z_S the emulator's whitened source coordinates. Bounds:
  |z_S,i| ≤ 2.5 (P2-R9), φ in [0.2, 1.2] GV (stage A), ν in [−10, 10]. A fitted value on any of these bounds is a
  face in the sense of P2-R9. s ≥ 0 is physical, not a face. Transport is held at the emulator's transport centre,
  the F1C SLIM point (z_T = 0); it is never a fit coordinate.
- *J and C_xs at the null best point (P2-R9):* J_z is the central difference ±1 along each whitened transport
  direction of the emulator, of the full modulated data-level DM-off prediction (ν included) at θ; J = J_z W with W
  the emulator's transport whitening (z_T = W (x − x0)). The script checks |W Σ_T Wᵀ − 1| < 1e-6, so J Σ_T Jᵀ =
  J_z J_zᵀ. C_xs is recomputed with J, with b the modulated background p̄/p at the same θ.
  - Start: z_S = 0 (the emulator source centre, which is stage A's best point), stage A's φ̂, ν = 0. Then
    `iterate_jacobian`: at most 3 recomputations, stop at 1 % of a column's maximum. Otherwise stop and report;
    no fit result is used.
  - C is then fixed for every fit and toy of that family × set (null, every mass and channel, limits).
- *Goodness of fit reported for the null (and for each DM best fit):*
  - Joint: χ² = rᵀC⁻¹r + (ν − a)², over 199 rows (58 + 72 + 68 + 1). Free parameters: 7 for the null (5 z_S, φ, ν),
    8 with s. ndof = 199 − 7 = 192 (null) and 191 (DM). p from χ²_ndof.
  - Per dataset and per p̄/p range: the marginal χ²_d = r_dᵀ (C_dd)⁻¹ r_d, with C_dd the dataset's (or range's)
    diagonal block of the full C (C_data + J Σ_T Jᵀ + C_xs), over its n_d bins and with p from χ²_(n_d). This is
    exact for the block's own marginal and does not depend on the ordering of a Cholesky factor. p̄/p ranges by bin
    edges: 1–8.48 GV (20 bins), 8.48–41.9 GV (20), 41.9–525 GV (18).
  - *The p̄/p goodness-of-fit threshold of P2-R9's interpretation rule (p ≥ 0.01)* is judged on the marginal p̄/p
    χ² over 58 bins of the DM best fit. The "conditional on a background model that fails goodness of fit" label
    uses the same statistic of the null.
  - Stage A's χ² stay provenance only.
- *Templates (P2-R9 Templates):* E is the p̄ LIS excess at ⟨σv⟩_ref = 3e-26 cm³/s, added as s·E to the p̄ LIS
  before modulation; s = ⟨σv⟩/⟨σv⟩_ref.
  - bb̄-NFW (53 masses, the global set): the dm-slim1 emulator template at z_T = 0 (its E0 `pbar`), model 86b0218c…,
    judged under escalation 90 (dm-judgement-esc90.json 3391692f…).
  - Centre-only sets (bb̄-Einasto 53, W⁺W⁻-NFW 43, bb̄-CosmiXs-NFW 13, bb̄-NFW core 0.5 kpc 13; local only): the
    direct 2D runs of p2-dm-slim1 (and p2-dm-slim1-r2 for items 690, 691), E = p̄(DM-on) − p̄(DM-off), both at
    'SLIM T centre'. The script checks that this construction reproduces the emulator's E0 for the bb̄-NFW masses
    to 1e-6 relative where E ≥ 1e-3 of the DM-off p̄ (else it stops and reports).
  - Ratio-scaled variant beside the nominal: E × p̄_1D/p̄_2D per bin, p̄_1D the p2-sb-slim1 'SLIM T centre' run,
    p̄_2D the p2-dm-slim1 DM-off run (one fixed factor, used for xs1 and xs2).
- *Mass scan and limits:* `P2FitDriver.mass_scan` per template set, from θ̂0, s_max = 1e4. Local q0(m), Z = √q0,
  m̂ = argmax; the 95 % CL upper limit s_95 × 3e-26 cm³/s. All P2-R9 interpretation labels are attached in the
  record. A data fit on a face: that set's significance and limits are not computed (P2-R9).
- *SLIM × xs2:* background `emulator/sb-slim2y/model.json` (db3a136e…, PASS 13/13), set-1 DM templates
  (escalation 82). f₃ from the 1D T-centre run of that emulator's design, p2-sb-slim2y 'SLIM T centre', checked
  before its fit on that design's source-varied points with escalation 93's criterion (0.05 σ_data at φ
  0.4/0.6/0.9); a failure stops the xs2 fits. C_data, Σ_T and the C_xs map are the same files as xs1's (sha256
  equal).
- *Global toys:* the count is fixed in the fit record before any toy runs, at least 7500 (P2-R8). Toys use the
  driver unchanged otherwise (face clause of P2-R9, 2 % stop, Gross–Vitells fallback).
- *P25 family table:* −2 ln L = χ² (joint, with the pseudo-row) + ln det C at each family × set's null best fit in
  its own P2-R9 likelihood. No survival statement is made until Δ(−2 ln L) is toy-calibrated (P25, P2-R9); the toy
  calibration rule is written before those toys.

**Lane bigdm: BIG's direct-run DM templates built (P2-r45, Slurm 8156170, with pilot P2-r36), BIG × xs2 start
collected (P2-r46, Slurm 8156507), and the stores updated for escalation 93 (2026-12-03).**
- *p2-dm-big1d:* 176/176 done, each in one attempt (s001 pilot c0000, s002 c0001–c0175).
  - Elapsed: median 499 s, max 552 s. MaxRSS ≤ 367 MB.
  - 69 chunks ran on hpa-wn30, and none of them failed. The status record is `lanes/bigdm/p2-dm-big1d-status.json`
    (5573e4f5…).
- *Templates:* `lanes/bigdm/bigdm_templates.py` (sha256 45057056…018d) wrote `emulator/dm-big1d/templates.json`
  (sha256 95b29a07…af215). It exited 0 with 0 problems.
  - Every chunk passed every P2-R10 collection check:
    - response ok, edges, finite > 0;
    - NORMALISATION DONE, converged;
    - the S3 guard's DM source count: 1 on DM-on, 0 on DM-off;
    - each DM-on request equals DM-off apart from dark_matter, at ⟨σv⟩_ref 3e-26;
    - E ≥ −1e-5 (on + off) in every p̄ bin.
  - The 175 templates are P2-R7's full set at `BIG T centre`: bb̄-NFW 53, Einasto bb̄ 53, W⁺W⁻-NFW 43, CosmiXs 13,
    core 0.5 13. They serve xs1 and xs2 (P2-R10).
  - The ratio scale p̄_1D/p̄_2D is 1.35–1.57. This is P2-R9's direction: the raw 2D excess is the conservative nominal.
  - E = 0 in the p̄ bins above the DM mass.
  - The tool's per-chunk reading was tested on the pilot and on 49 real chunks mid-run before it was relied on.
- *p2-bigdm-xs2-start:* 16/16 done, each in one attempt (hpa-wn27, hpa-wn31). Status record b793462c….
  - `bigdm_runs.py` (sha256 41122dd0…ab31) runs with sb-big1 seeding skipped for xs2, and passed every check.
  - Store: `emulator/bigdm-xs2/runs.json`, e1938c5e…7013.
  - J_S at BIG × xs2's stage-A point: `emulator/bigdm-xs2/source-jacobian-s1.json`, 7417ec79…c50e.
  - Sanity checks, comparing BIG × xs2 with BIG × xs1:
    - centre: p and He agree within 1.5 %, and p̄/p differs by −7 % to +4 % (the cross-section set);
    - the transport response ln(e±/centre) agrees within 0.4 %;
    - J_S is close.
- *Escalation 93 (lane dm, b3965ce12; BIG He = ³He + ⁴He with each run's own ³He fraction):* both stores now keep each
  run's isotopic_lis (1H, 1H-bar, ³He, ⁴He; 553 E_k/n nodes, finite and > 0, checked).
  - The xs1 store `emulator/bigdm-xs1/runs.json` moves from dfb4d687… to afe35c4c…7dd7, with its observables unchanged.
  - Its J_S was re-written with the new store hash as 4de82b66…ede6, with identical values.
- *Reservations:* P2-r45's and P2-r46's are removed. Lane bigdm now holds no reservation.
- *Next:* the null LM stage 2 for both sets is computed in the amended P2-R9 likelihood. It waits for lane dm's code
  and its recorded modulation check.

**Lane bigdm: escalation 95 (a), the point set of BIG's own P2-R9 modulation check, committed before the recorded
check (maintainer 2026-12-04; tolerance unchanged at 0.05 σ_data; CP1 notice).**
- *Point set: the runs a BIG fit can use (34 runs now).* Labels as in each campaign's requests.json; the script asserts
  each label before it runs.
  - xs1 centre and route-M stencil, p2-sb-big1: c0000 `BIG T centre`; c0001–c0010 `BIG T e0+ h=1.0000`,
    `BIG T e0- h=1.0000`, … , `BIG T e3- h=1.0000`, `BIG T e4+ h=0.3332`, `BIG T e4- h=1.0000` (P2-R10's three-point
    stencil, h = 1 except e4+).
  - xs1 null stage 1, p2-bigdm-null1-s1: c0000–c0004 `BIG null-s1 forward gamma_inj_H`, `… gamma_inj_He`,
    `… delta_gamma_inj`, `… abund_H`, `… abund_He`.
  - xs2 centre, stage 1 and stencil, p2-bigdm-xs2-start: c0000 `BIG2 null-s1 centre`; c0001–c0005
    `BIG2 null-s1 forward <the same 5>`; c0006–c0015 `BIG2 T e0+ h=1.0000` … `BIG2 T e4+ h=0.3332`,
    `BIG2 T e4- h=1.0000`.
  - The 2D DM pair, p2-dm-big1d: c0000 `BIG T centre | bb-nfw M100` (DM-on) and c0001 `BIG T centre | DM-off`.
  - *Later runs:* every chunk of each later P2-R10 1D campaign (null stages, J stencils, the 23 linear-model checks
    per set, refinements) joins the set when it is collected (`--add <campaign>`), and is checked before any fit
    uses it. A failure on a fit-used run stops the BIG fits and is reported.
  - *Not in the set:* p2-sb-big1 `BIG T V_A+`, `BIG T V_A-` (V_A is not in Σ_T), `BIG TH 0`–`3` and `BIG TC …`
    (stage-B emulator runs, abandoned under P2-BIG-C). No BIG fit uses them.
- *Script:* `lanes/bigdm/check_modulation_big.py`, sha256 f771af9d…9f57: lane dm's method unchanged (bin-level
  `modulated_observables` with each run's own `helium3_fraction` against `node_level_reference` on the run's 553-node
  isotopic_lis), φ 0.4/0.6/0.9 GV, σ_data from `fit-records/stage-a-BIG-xs1`, pass ≤ 0.05 σ_data in every bin.
- *Stated limit (CP1), from the preview:* `lanes/bigdm/modcheck-big-preview.json` (44 runs, lane dm's uncommitted
  working copy p2_likelihood 71adcca6…; script c9983ed4…; kept as the record) fails at 0.066 σ_data at
  `BIG TC e3+ 2h f=1.000`, p bin 1, φ 0.4; next `BIG TH 3` 0.0485 σ. The bin-level model's accuracy degrades at strong
  low-R break curvature at φ = 0.4, below BIG's fitted φ ≈ 0.82. In the same preview every run of the set above is
  ≤ 0.038 σ_data (`BIG T e3+ h=1.0000`, p, φ 0.4).
- *Next:* the recorded check on lane dm's committed P2-R9 code, in a fresh run worktree at HEAD; result recorded
  here before any BIG fit.

**Lane bigdm: escalation 95 (a), BIG's recorded P2-R9 modulation check: PASS on the committed point set (2026-12-04).**
- *Code:* lane dm's committed P2-R9 code 11c1f6cc7 (with the SplineLIS linear continuation of c2a57d3bb):
  `p2_likelihood.py` b0ed74ce…6f70, run from the fresh run worktree `crflux-p2-run-bigdm-2` at 11c1f6cc7.
  Script `lanes/bigdm/check_modulation_big.py` f771af9d…9f57 (as committed in cf036e04e), tolerance 0.05 σ_data.
- *Result:* `lanes/bigdm/modcheck-big-recorded.json` (sha256 0cea6705…7f2a): **PASS**, 34 runs × φ 0.4/0.6/0.9.
  - Worst p 0.0377 σ_data (`BIG T e3+ h=1.0000`, bin 1, φ 0.4); He 0.0149 σ (same run, bin 2, φ 0.4); p̄/p 0.0014 σ.
  - Every row equals the preview's for the same run to the printed precision (the preview's working copy and the
    committed code give the same numbers on these runs).
- *Stated limit (CP1, cf036e04e):* `BIG TC e3+ 2h` 0.066 σ and `BIG TH 3` 0.0485 σ in the preview (not fit-used).
- Later P2-R10 1D campaigns are added with `--add <campaign>` when collected, before a fit uses them.

**Lane dm: P2-R9 code completed (11c1f6cc7, 8ba7b5271), checks rerun, and the SLIM null fits: STOP, the null lies on a
face of the source box in both sets (2026-12-04; rule text c2a57d3bb first).**
- *Code (examples/pbar-dm-search; tests test_p2_likelihood, test_p2_fit_driver, test_p2_slim_fit and
  test_pbar_dm_controls pass; check_naming and reference_inventory --check pass):*
  - `p2_likelihood.py` b0ed74ce…47f78f70: `SplineLIS` now uses the linear continuation outside its end knots, as
    escalation 93 states, through a cached spline basis. Also new: `rigidity_shift_derivative`, `load_joint_data`,
    `JointDataModel`, `transport_jacobian_from_whitened` and `marginal_gof`. `JointDataModel` is the API that lane
    bigdm's `DataModel` hook expects.
  - `p2_fit_driver.py` cb0d010d…712623ea, DRIVER_VERSION 3: Gaussian constraints, with a_t ~ N(θ̂0, σ) drawn in
    `toys` and `global_toys` from a second generator; the y draws are unchanged.
  - `p2_slim_fit.py` d8deedd5…e1618ca4: `null`, `scan` and `he3-check`.
- *Checks rerun with the corrected spline (tolerance unchanged): both PASS.*
  - Modulation: worst p 0.041σ (as before). Record `lanes/dm/p2r9-modcheck-esc93-linext.json` d7caeb57…21432c63.
  - SLIM xs1 f₃: worst 0.0056σ. Record `p2r9-he3-fraction-check-linext.json` 82524f68…1fcb6cd1.
  - SLIM xs2 f₃ (reference p2-sb-slim2y 'SLIM T centre', the set's 34 points): worst 0.0057σ. Record
    `p2r9-he3-fraction-check-xs2.json` eef461f8…0c22f87e.
- *SLIM null fits in the P2-R9 likelihood:* records `lanes/dm/p2-slim-null-xs1.json` e64ed1de…79b2aab1 and
  `p2-slim-null-xs2.json` 08bb4eb1…a3cceece. The J iteration converged after 3 recomputations: changes
  0.187/0.018/0.0006 (xs1) and 0.217/0.022/0.0001 (xs2).
  - **Both best fits lie on the face z_S,ln abund_H = −2.5.** By P2-R9, the significance and limits of SLIM (xs1 and
    xs2, every template set) are **not computed**, and a re-centred design is a new request (P2-R6). No mass scan was
    run.
  - Values at the face, shown for diagnosis only. They are not reported results.

    | set | joint χ²/192 | p̄/p (58) | p (72) | He (68) | p̄/p 8.48–41.9 GV (20) | φ (GV) | ν |
    |---|---|---|---|---|---|---|---|
    | xs1 | 540.7 | 116.6 (p 8e-6) | 380.3 | 89.4 | 58.0 | 0.655 | −0.52 |
    | xs2 | 553.8 | 119.4 (p 4e-6) | 390.8 | 92.4 | 55.0 | 0.627 | −0.80 |

    In both sets ln det C = −3417.7.
  - *Diagnosis* (`lanes/dm/diag_null_face.py` 52739be3…b999cbf6; records `diag-null-face-xs1.json` 7901b657…18229e88,
    `-xs2.json` 8baec57e…8e9cd895):
    - At the stage-A point, the P2-R9 χ² is 679.5 (xs1) and 743.1 (xs2). The fit gains about 140–190 by moving the
      sources about 2.5 σ_loc and φ by about +0.09 GV.
    - The profile along z_ln abund_H is shallow and still falling at the face. Profiled χ² at z = 0 / −1 / −2 / −2.5:
      553.9/547.8/542.8/540.7 (xs1).
    - Dropping C_xs, using a block-diagonal transport member, or using C_data alone still puts the fit on a face.
    - So the cause is the box: |z_S| ≤ 2.5 in stage A's Σ_loc is too narrow for the P2-R9 likelihood. It is not one
      covariance member.
  - The decision is with the orchestrator (escalation). Lane bigdm's API is unaffected.

**Lane bigdm: P2-R10 null refit stage 2 (xs1 and xs2) in the committed P2-R9 likelihood; bigdm_fit wired to lane dm's
code; committed before the two freezes (2026-12-04).**
- *Likelihood code:* lane dm 11c1f6cc7, `p2_likelihood.py` b0ed74ce…, `p2_fit_driver.py` cb0d010d… (pinned by sha256
  in each data-model spec; anything else is refused). Recorded BIG modulation check PASS (b890676b3).
- *`lanes/bigdm/bigdm_fit.py` (sha256 a416d589…626d), data-model builder `p2-r9-joint-big`:*
  - `pl.load_joint_data(fit-records/stage-a-BIG-<set>)` (C_data, rigidity-scale widths and remainder; the xs1 and xs2
    record files used are byte-identical) → `pl.JointDataModel`, fit side (φ, ν) with the ν pseudo-row, bounds
    φ ∈ [0.2, 1.2] GV, ν ∈ [−10, 10]; start φ = stage A's φ̂ (0.8271 xs1, 0.8188 xs2), ν = 0.
  - f₃: each direct run's own `pl.helium3_fraction(isotopic_lis, He edges)` (escalation 93). Inside the staged search
    the source columns move f₃ with the run Jacobian like a LIS bin (ln-linear, from the forward-step runs' own f₃);
    the trial run of each stage uses its own f₃. The same holds for the linear source model of the DM hypotheses.
  - C = C_data + J Σ_T Jᵀ + C_xs, fixed for one search. J: the route-M three-point J of the stencil runs (xs1:
    p2-sb-big1 `BIG T centre`, `BIG T e<k>±`; xs2: p2-bigdm-xs2-start `BIG2 null-s1 centre`, `BIG2 T e<k>±`), each
    stencil run with its own f₃, modulated at (φ̂_A, ν = 0), J = J_z W by `pl.transport_jacobian_from_whitened` with
    sb-big1's transport whitening (W Σ_T Wᵀ = 1 checked); Σ_T from `P2FitDriver("BIG", transport-prior-BIG.json,
    f1c_fisher_full = F1C r16-BIG-6)` (S6). C_xs = `cross_section_member(cxs-w17 map a370a625…, b)` with b the
    modulated DM-off p̄/p of the stencil centre at the same (φ, ν).
  - Later J recomputations (P2-R9 ≤ 3, P2-R10: a new 10-run stencil when ‖z_S‖ of θ̂0 from the stencil > 0.25) are a
    new spec and a new search state; each counts toward the 6-stage cap.
- *Specs and states (`lanes/bigdm/null/`, spec generator `make_bigdm_spec.py` 0fbcd64b…):* xs1 spec-xs1-c0.json
  03ef5fb8…, xs2 spec-xs2-c0.json 91750a59….
  - Stage 0 (−2 ln L at the stage-A point, joint, with the ν row): xs1 443.93, xs2 447.72.
  - lm-next (λ 1e-3): predicted decrease xs1 12.43, xs2 8.44 (> 0.1: a stage is needed); no coordinate on a bound.
    Trials: xs1 points-xs1-s2.json 1df1600a…, xs2 points-xs2-s2.json 96f4393e…; ‖z_S‖ of each trial from the stencil
    1.59 (xs1) and 1.53 (xs2), so an accepted trial triggers P2-R10's stencil recomputation.
- *Requests (generator make_bigdm_1d.py e79092e2…, unchanged, mode `stage`):*
  - p2-bigdm-null1-s2 (xs1): 6 items `BIG s2 trial`, `BIG s2 forward <5 source params>`; requests 0c52a978…81d2.
  - p2-bigdm-xs2-s2 (xs2, set-2 key Winkler17ext be8c6c1e): 6 items `BIG xs2-s2 trial`, `… forward <5>`; requests
    be948255…116d.
  - Seeds 20261214300 (k = 3) and 20261214400 (k = 4); run worktree crflux-p2-run-bigdm-1 (23663342b, job code as
    P2-r38/P2-r46).
- *Escalation 92:* both configs carry `slurm.exclude_nodes: ["hpa-wn30"]`, checked with the integration batch tool
  (e06535f7e) and `--partition-nodes $CRFLUX_OUT/site/partition-nodes.json`; freeze wrapper `lanes/bigdm/freeze_bigdm.sh`
  (9c7ab044…edc2). The first of the two (p2-bigdm-null1-s2) carries a 1-chunk pilot (c0000, throttle 1); its pass
  condition: chunk ok, response ok, and the job's scheduler record shows ExcNodeList=hpa-wn30. The xs2 request is
  submitted only after that pilot passes.
- *Budget:* 6 chunks × 2 attempts = 12 worst each (24), within P2-R10's 12/36 null-stage line per set.

**Lane dm: escalation 96 (a), the re-centred SLIM stage B per cross-section set (rule text before any design output or
freeze; 2026-12-04).**
- *Why:* the SLIM null fits in the P2-R9 likelihood end on the source-box face z_S(ln abund_H) = −2.5 in both sets
  (cd9ac0f98). Escalation 96 applies (a): a new local design per set, centred at the P2-R9 null, its box sized by the
  P2-R9 likelihood's source covariance, judged under the unchanged P2-R5. The DM templates (dm-slim1, PASS 53/53
  under escalation 90) stay valid: they are source-independent and not retrained.
- *Face-limited values (recorded, not a centre):* xs1 γ_inj_H 2.3549, γ_inj_He 2.3120, δγ_inj 0.3975, abund_H 54.92,
  abund_He 20.75, φ 0.655 GV, χ² 540.7/192; xs2 2.3337, 2.2937, 0.4336, 49.65, 19.00, φ 0.627 GV, χ² 553.8/192
  (`lanes/dm/p2-slim-null-xs{1,2}.json`).
- *Re-centring procedure* (`lanes/dm/recentre_slim.py`, sha256 7214d510…6cb2): the P2-R9 null of
  `p2_slim_fit.run_null` (committed 11c1f6cc7 + 8ba7b5271: same data, emulator, start, J/C_xs iteration, restarts)
  with one change, the z_S bound widened from 2.5 to 12. The emulator's source quadratic is then extrapolated. It
  only places the centre; it is never used for inference.
  - Stop and report if the J iteration does not converge, the fit is on a widened face, δγ_inj ∉ [0, 1], or a source
    parameter is outside the usine 0.8.1 domain (registry-run12.json).
  - Results (`lanes/dm/recentre/centre-xs1.json` 5118aab2…6b12, `centre-xs2.json` 7ff23bad…2ff2): J iteration
    converged in 3, off every face, inside the domain.

    | set | γ_inj_H | γ_inj_He | δγ_inj | abund_H | abund_He | φ (GV) | ν | χ² (own C) |
    |---|---|---|---|---|---|---|---|---|
    | xs1 | 2.3814 | 2.3349 | 0.2466 | 61.95 | 23.04 | 0.687 | −0.22 | 545.1 |
    | xs2 | 2.3758 | 2.3305 | 0.2376 | 60.15 | 22.50 | 0.679 | −0.31 | 550.0 |

  - χ² values at different J points are not comparable (C moves with J). The face fit's χ² + ln det C is lower than
    the re-centred point's by 4.4 in xs1 and higher by 3.9 in xs2. P2-R9's null is the J-iterated minimum of χ² at its
    own C, so this is recorded, not used.
  - Sensitivity (diagnostic, `lanes/dm/diag_recentre_linear.py` 24d5aaa8…14d4): with the emulator's source quadratic
    terms scaled by 0, 0.5 or 1.5, the re-centred point moves by at most 0.61 (xs1) and 0.48 (xs2) in the new box's
    whitened units. The extrapolation does not decide the centre to within the box.
- *Box:* Σ_R9 is the 5 × 5 source block of F⁻¹ at the re-centred point. F = GᵀG + e_ν e_νᵀ, with G = ∂(L⁻¹μ)/∂θ by
  central differences (step 10⁻³), θ = (z_S, φ, ν), and C = LLᵀ the P2-R9 covariance of the converged iteration. So φ
  and ν are profiled, and ν keeps its unit constraint. Σ_R9 is mapped to the fit coordinates (γ_inj_H, γ_inj_He,
  δγ_inj, ln abund_H, ln abund_He) by the emulator's source whitening. The design box is |z_S| ≤ 2.5 in Σ_R9's
  eigen-coordinates (A_S = V√w), as P2-R6.
  - σ (xs1): 0.0091, 0.0084, 0.134, 0.040, 0.035 (stage A: 0.0081, 0.0073, 0.083, 0.037, 0.031). xs2 is within 0.003
    of these.
  - **Not wider in every direction.** √(generalised eigenvalues of Σ_R9 against stage A's Σ_loc): xs1 0.37, 0.50,
    1.12, 1.26, 1.84; xs2 0.37, 0.51, 1.10, 1.26, 1.82. Two directions are narrower, which a local emulator tolerates.
  - In the new whitened units, the face point lies 2.93 (xs1) and 4.78 (xs2) from the new centre along one
    eigen-direction, and stage A's point lies further out. Neither is inside the new box.
- *Design* (`lanes/dm/make_stage_b_recentred.py`, sha256 f5a85257…70b8): a copy of make_stage_b_design.py
  (5ead11a1…e0d7) with CONFIG SLIM-xs1-rc or SLIM-xs2-rc, the centre record above as its Σ input (format and set
  asserted), and fresh seeds.
  - Layout as the P2-R6 addendum's later configurations: centre, 8 transport stencil points, 12
    `train-transport-cross` points ±(h_i e_i + h_j e_j), 10 axial points at 2.5, 16 corners at 1.25, 7 SH, 3 TH and 3 J.
    That is 60 points, 13 held out (21.7%).
  - Transport block: P2-R4's t0, Σ_T and A_T, unchanged. Base item 'SLIM T centre' of p2-bg-design-1, plus the set-2
    declared table be8c6c1e for xs2. Its non-source parameters must equal the stage-A s0 request
    (p2-sa-slim1-s0 or p2-sa-slim2y-s0; asserted).
  - Seeds (SH, TH, J sources, J transport), committed here before any output: SLIM-xs1-rc 2026120491–2026120494,
    SLIM-xs2-rc 2026120495–2026120498. All 60 points of each set are new runs; nothing is reused from earlier
    campaigns.
  - No selection on any result. The held-out points are fixed by these seeds, the centre record and the transport
    block alone, and none is dropped or replaced after any output. A chunk lost before its payload is rerun as the
    identical item (escalation 94 precedent), not redrawn. Points outside δγ_inj ∈ [0, 1] or the domain are pulled
    along their ray (P2-R4 rule; recorded in the label).
  - Offline dry run (not a request): 60 points and 13 held out per set. One axial point is pulled, f = 0.720 (xs1) and
    0.706 (xs2), on δγ_inj ≥ 0. convert-design and declare-split pass; offline_check_requests reports no problem.
- *Accuracy:* P2-R5, unchanged. `stage_b.py` (c9b0bb60…) runs, train and judge are used with emulator/bg-1
  targets.json and fixed-SLIM.json, from `$CRFLUX_OUT/p2/emulator/sb-slim{1,2}rc/`. PASS: the set's model replaces
  its SLIM background. FAIL: stop and report (no retraining, no new design).
- *Before any fit, after PASS:*
  - escalation 93's f₃ check on the new design's source-varied points, with f₃ taken from its own 'SLIM T centre' 1D
    run (≤ 0.05 σ_data at φ 0.4/0.6/0.9);
  - the P2-R9 modulation check (same method and tolerance, 0.05 σ_data) on the new centre, SH, TH and J runs.
  - Then `p2_slim_fit.py` SETS points at the new model and f₃ campaign (a commit), and the null is refit in P2-R9
    unchanged (box 2.5 of the new model).
- *If the re-centred null again ends on a face:* stop and report as a new escalation. There is no second re-centring
  and no scan.
- *Otherwise:* the 53-mass bb̄-NFW scan with limits per P2-R7, P2-R8 and P2-R9, and the P2-3 local lines (centre-only
  templates). The global toys are a written proposal only (no freeze).
- *Runs:* one campaign per set, p2-sb-slim1rc and p2-sb-slim2rc, each 60 chunks of 1 item.
  - Job: no-DM 1D provider-batch, the same kind and job code as p2-sb-slim2y (P2-r43). Run worktree crflux-p2-run12
    at f2f97fa31, registry-run12.json.
  - Resources: edr2-al9_moderate_serial, 1 CPU, 2000 MB, 00:15:00, max_attempts 2, with `slurm.exclude_nodes:
    ["hpa-wn30"]` (escalation 92; `--partition-nodes $CRFLUX_OUT/site/partition-nodes.json`). Freeze wrapper
    `lanes/dm/freeze_dm_rc.sh` (df2f7377…675d).
  - exclude_nodes had not run in any campaign at this commit (lane bigdm's P2-r48 pilot is frozen, not run). So
    p2-sb-slim1rc carries a 1-chunk pilot at the D16 pilot defaults (c0000; edr2-al9_short_serial, 01:00:00, 2000 MB,
    1 CPU, throttle 1).
    - The pilot passes when the chunk and response are ok, scontrol/sacct show ExcNodeList=hpa-wn30, and no task ran
      on hpa-wn30.
    - Its full part (c0001–c0059) and p2-sb-slim2rc are submitted only after a passing exclude_nodes pilot.
  - Manifest seeds 20261216000 (xs1) and 20261216100 (xs2).
  - Runs: 120 expected and 240 worst, at 2 attempts per chunk. The budget_cross_terms worst-case projection already
    counted one re-centred local design per configuration.

**Lane bigdm: exclude_nodes pilot pass condition completed and stage-2 thread count recorded (P2-r48 item 5; written
before the pilot re-freeze, 2026-12-04).** This completes the pass condition in 39e4f06b2.
- *Pilot pass condition (p2-bigdm-null1-s2, c0000, the first campaign with `slurm.exclude_nodes`; escalation 92
  addendum).* The pilot passes only when all three parts hold:
  - (i) `scontrol show job <id>` shows `ExcNodeList=hpa-wn30`. It is captured while the job is queued or running, or
    within MinJobAge (300 s) after it ends. This site's sacct (24.05) has no ExcNodeList field, so a watcher started
    at submission records the scontrol output to the lane dir.
  - (ii) `sacct -j <id> -o JobID,NodeList` shows no step (batch, extern or job) on hpa-wn30.
  - (iii) the chunk is ok in the batch tool's status (integration tool, `--partition-nodes`), and its response is ok.
  - If any part fails, the pilot fails. The full part (c0001–c0005) and P2-r49 (p2-bigdm-xs2-s2) are not requested.
- *Pilot resources (D16 pilot defaults, approval item 5):* edr2-al9_short_serial, time_limit 01:00:00, 2000 MB,
  1 CPU, throttle 1, max_attempts 2, limits 12 jobs / 6 core-h (still ≥ 2 × 1 h + 10 × 0.25 h = 4.5 core-h), and
  `exclude_nodes ["hpa-wn30"]`. Only the pilot config changes. The requests (0c52a978…81d2), manifest (4debbe49…),
  seed 20261214300, bundle content and the full config (5d72026e…) are unchanged.
- *Thread count of the stage-2 points:* `bigdm_fit.py lm-start` / `lm-next` (and `make_bigdm_spec.py`) run with
  `OMP_NUM_THREADS=OPENBLAS_NUM_THREADS=2`. With 2 threads, the P2-r48 approver's clean-checkout regeneration
  reproduces null/points-xs1-s2.json (1df1600a…a626) and null/state-xs1.json (08831c72…) byte for byte. With 1 thread
  or ≥ 3 threads, the results differ at ~1e-10 relative (OpenBLAS reduction order). This is physically irrelevant, but
  it is not byte-identical. Every later bigdm_fit stage (lm-next, stencil specs, DM scan) is run and recorded with
  2 threads.

**Lane bigdm: P2-R10 stencil generator mode for J recomputations (committed before any freeze that uses it,
2026-12-04).** `lanes/bigdm/make_bigdm_1d.py` sha256 6257f6559ca9f4c125f118e06cb3fdb2b1446a3b1d60c2fe7df6fabd642cc65d
replaces e79092e2… and adds mode `stencil <tag> <points.json> <p2-sb-big1 requests> <registry> <root> <out> [xs2]`.
- *What it builds:* the 10-run route-M stencil at an arbitrary source point (P2-R10: requested when the accepted null
  θ̂0 lies more than 0.25 in ‖z_S‖ from the current stencil). The point is the `trial` of the lm-next points file
  whose trial was accepted. Its centre is that stage's `BIG <stage> trial` run, so it is not re-run.
- *Construction:* each item is p2-sb-big1's `BIG T e<k>± h=…` item (same directions and steps, transport at the P2-R4
  BIG t0, the same transport block and observables) with only its 5 source parameters set to the point. The optional
  `xs2` adds the set-2 key as xs2-start does. Labels are `BIG <tag> T e<k>± h=…`. The offline check is run with 10
  items.
- *Checks:* mode `stage` on points-xs1-s2.json reproduces P2-r48's requests (0c52a978…81d2) and generate stdout byte
  for byte. Mode `stencil … xs2`, at the sources of p2-bigdm-xs2-start's centre, gives items equal to that request's
  10 committed `BIG2 T e<k>±` items. The other modes are unchanged.

**Lane dm: exclude_nodes pilot pass condition for p2-sb-slim1rc (P2-r50 item 5; written before the pilot is judged, 2026-12-04).** Pilot c0000 of p2-sb-slim1rc passes only when all three parts of lane bigdm's 7ec5cd18b condition hold, applied unchanged to this campaign: (i) `scontrol show job <id>` shows `ExcNodeList=hpa-wn30`, captured while the job is queued or running, or within MinJobAge (300 s) after it ends; (ii) `sacct -j <id> -o JobID,NodeList` shows no step (batch, extern or job) on hpa-wn30; (iii) c0000 is ok in the integration batch tool's status (`--partition-nodes`) and its provider response is ok. If any part fails or (i) was not captured, the pilot fails and neither c0001–c0059 nor P2-r51 is requested.

**Lane dm: the SLIM global-toy campaigns of P2-R8 as batch jobs (escalation 97; rule text before any toy code,
freeze or toy; 2026-12-04).** Nothing in P2-R8, P2-R9 or the 2026-12-04 SLIM rule (c2a57d3bb) is relaxed; this fixes
how the one P2-R8 toy loop is split into Slurm chunks and merged.
- *Scope.* One toy set per re-centred SLIM set (xs1rc, xs2rc), on the 53-mass bb̄-NFW nominal grid (the
  look-elsewhere set of P2-R8). A set's toys are frozen only after its null record is `converged` (off every face) and
  its observed bb̄-NFW nominal scan is `done` (no data fit on a face, no restart-cap mass). Centre-only sets and the
  ratio-scaled variant get no global toys (local only, P2-R8).
- *Planned count and seeds, fixed now:* N = 7500 toys per set (P2-R8 minimum for 3σ). Toy seed 2026120511 (xs1rc) and
  2026120512 (xs2rc). These seeds feed the toy draws; the batch manifests get their own seeds at the freeze.
- *Same toys as one loop.* Toy t is row t of the single P2-R8 draw: z = default_rng(seed).standard_normal((N, n_y))
  and the auxiliaries a = toy_constraint_centres(θ̂0, N, seed) (generator (seed, 1)). A chunk covering toys
  [start, stop) regenerates the full arrays and uses rows start…stop−1, so the chunking cannot change any toy. Each
  chunk repeats the P2-R8/P2-R9 preconditions of `global_toys` on the data before any toy (observed scan complete, grid
  shares data, covariance and s = 0 prediction, background-only data fit converged and off every face) and records
  θ̂0, μ0's sha256 and the covariance's sha256. Every toy of a chunk is run; a toy's fit failure is recorded per toy
  (counted, not raised), a configuration error stops the chunk.
- *Inputs pinned.* The job is given the null record and the observed scan record by path and sha256, the set, the
  seed, N and [start, stop). It refuses (exit 2) if a hash differs, the scan is not this null's bb̄-NFW nominal scan,
  or the rebuilt covariance differs from the null record's `covariance_sha256`.
- *Merge.* Only when every toy 0…N−1 is present exactly once, and θ̂0, μ0 and the covariance hashes are equal across
  chunks and to the null record. The per-toy statistics are then passed in increasing toy index through
  `scan_limits.run_toys` (2 % stop on the planned N, failed toys counted as exceeding), and the report is built as
  `global_toys` builds it (p_global, Z_global, the bound when nothing exceeds, n_face and face fraction, toy t_glob and
  best mass; Gross–Vitells after the stop). The merge of chunks must equal `global_toys(N)` run in one process; this is
  tested on the linear closed-form models of the P2-R8 tests (several chunkings, with a failing and a face toy). A
  chunk that fails as a job is rerun under the batch tool's attempts; a missing toy blocks the merge (no partial
  result is reported as the global p).
- *Job kind and resources (escalation 97).* The existing non-USINE `crflux_job.py tool` kind running
  `examples/pbar-dm-search/p2_slim_fit.py toys` from a clean run worktree (Gate-F ancestor, offline, threads pinned to
  1). 75 chunks × 100 toys per set, edr2-al9_moderate_serial, 1 CPU, 2000 MB, max_attempts 2,
  `slurm.exclude_nodes ["hpa-wn30"]`, `--partition-nodes` on every batch-tool command. Before the freeze, 3 toys are
  timed on the login node with the frozen inputs; the time limit is 2 × (100 × the slowest timed toy), rounded up to
  the hour, at least 01:00:00 and at most 48:00:00 (D16); the core-hour limit is 2 × 75 × the time limit.
- *Pilot.* The first chunk c0000 (toys 0–99) of each set's campaign is a 1-chunk pilot (throttle 1), on
  edr2-al9_short_serial at 01:00:00 if the time limit above is ≤ 01:00:00, otherwise on edr2-al9_moderate_serial at that
  limit. It passes when the chunk and its tool output are ok (status `done`, 100 toy records, preconditions met) and
  the exclude check of c04475bc3 holds (scontrol ExcNodeList=hpa-wn30 captured, no sacct step on hpa-wn30). Its toys
  are the first 100 toys of the set; the full part is c0001–c0074.
- *Counting.* Toy jobs are not provider runs and do not count against the 5000-run cap; their core-hours count
  against the D16 per-campaign limits (escalation 97).

**Lane bigdm: make_bigdm_spec.py takes the labels of a recomputed stencil (recorded before any spec or freeze uses
it, 2026-12-04).** `lanes/bigdm/make_bigdm_spec.py` sha256
10440f6d648c6bff1d3c2248f40f3f024d0d4e29f5cf470da21efbbdc5cab7de replaces 0fbcd64b….
- *New optional 5th argument:* `{"centre": "<accepted stage trial label>", "prefix": "BIG <tag>"}` names the centre
  run and the `<prefix> T e<k>± h=…` stencil written by `make_bigdm_1d.py stencil <tag>` (b8ea1d334). This is P2-R10's
  J recomputation at the accepted null θ̂0.
- *Without the argument:* the output is unchanged. Regenerated with OMP/OPENBLAS 2 threads, spec-xs1-c0.json
  (03ef5fb8…) and spec-xs2-c0.json (91750a59…) are byte-identical.

**Lane dm: escalation 96 (a), the re-centred SLIM stage B: both sets FAIL P2-R5 (2026-12-04). STOP.**
- *Runs.* p2-sb-slim1rc (pilot P2-r50 Slurm 8158075 PASS under c04475bc3; full P2-r54 Slurm 8158897) and
  p2-sb-slim2rc (P2-r51 Slurm 8158740). Each: 60/60 done in the integration batch tool's status (`--partition-nodes`),
  no sacct step on hpa-wn30. `stage_b.py runs`: 60 runs each (xs1rc 498b4138…, xs2rc cd71acf0…).
- *P2-R5 judgement* (unchanged rule; `stage_b.py train` with crflux-p2-run12's plugin, emulator code identical to
  HEAD): **FAIL in both sets, 0/13 held-out points pass.**
  - xs1rc: worst 3.72 σ_data (SLIM SH 4, p bin 0); transport-held-out 0.59, joint 0.82. Model c150b585…,
    judgement b5224943….
  - xs2rc: worst 1.24 σ_data (SLIM SH 3, He bin 63); transport-held-out 0.61, joint 1.14. Model 0510e04e…,
    judgement d353ec64….
  - For comparison, sb-slim2y (stage-A box) had a worst of 0.037.
- *Diagnosis (xs2rc, diagnostic only):* the 21-term source quadratic does not fit its own 27 training points. The
  misfit is 0.13–0.21 σ at the axial and corner points, 0.49 at axial9 and 0.92 at the pulled point axial8. The
  least-squares misfit shifts the intercept, so the centre and TH points are off by about 0.6 σ. The worst bins are
  the edge bins (p bin 0, He bins 63–65). Retraining without axial8 still fails (worst 1.38). The cause is that ln-flux
  is not quadratic over the Σ_R9 box: √(generalised eigenvalues) up to 1.84 × stage A's.
- Under 511fe22c2 and P2-R9, neither emulator is used. There is no SLIM null, scan, limit, global toy or P25 entry
  from these designs. Reported to the orchestrator as a new escalation; no second design is made without a decision.

**Lane bigdm: P2-R10 null stage 2 collected and ingested (xs1 and xs2); J recomputation stencils at the accepted
points (written before their freezes, 2026-12-04).**
- *Runs:*
  - p2-bigdm-null1-s2 (P2-r52 pilot, Slurm 8158079; P2-r53, 8158881) and p2-bigdm-xs2-s2 (P2-r49, 8158891): 12/12
    done at the first attempt, 13–22 s each, all nodes hpa-wn26/28/29.
  - scontrol showed ExcNodeList=hpa-wn30 on all three jobs (`lanes/bigdm/pilot-r52/`, `watch-8158881/`,
    `watch-8158891/`).
  - The pilot passed the condition of 7ec5cd18b.
- *Stores (`bigdm_runs.py` 41122dd0…, every check passed, old entries unchanged):*
  - emulator/bigdm-xs1/runs.json c273f07eb555… (22 runs; was afe35c4c…).
  - emulator/bigdm-xs2/runs.json beffd4ea086d… (22 runs; was e1938c5e…).
- *Modulation check (escalation 95, `check_modulation_big.py` f771af9d… on 11c1f6cc7):* `--add p2-bigdm-null1-s2
  --add p2-bigdm-xs2-s2` gives PASS on 46 runs, worst unchanged (0.0377 σ, BIG T e3+, p bin 1, φ 0.4). The record
  is lanes/bigdm/modcheck-big-add-s2.json 1b2fdb62….
- *lm-next (OMP/OPENBLAS 2 threads; states before ingestion kept as null/state-<x>-pre-s2.json):*
  - xs1: trial accepted. −2 ln L went 443.93 → 431.15 (12.78; 12.43 predicted). (φ, ν) = (0.874, 0.405), and no
    coordinate is held at a bound. The next predicted decrease is 0.355, so the null has not converged. Stages
    used: 1 of 6.
  - xs2: trial accepted. −2 ln L went 447.72 → 438.84 (8.88; 8.44 predicted). (φ, ν) = (0.874, 0.391). The next
    predicted decrease is 0.533. Stages used: 1 of 6.
  - θ̂0 now lies 1.59 (xs1) and 1.53 (xs2) in ‖z_S‖ from its stencil, which is above 0.25. So, under P2-R10, a new
    10-run stencil is run at θ̂0 before the search goes on. The `pending` s3 proposals in the states (points-<x>-s3.json)
    are not run.
- *Stencil requests (`make_bigdm_1d.py` 6257f655…, mode `stencil`, b8ea1d334):*
  - p2-bigdm-null1-st1: 10 items `BIG st1 T e<k>± h=…` at the sources of `BIG s2 trial`. Requests
    0dd3567d…29d0, seed 20261214500 (k = 5).
  - p2-bigdm-xs2-st1: 10 items `BIG xs2-st1 T e<k>± h=…` at the sources of `BIG xs2-s2 trial`, set-2 key. Requests
    be6c5cc6…38aa, seed 20261214600 (k = 6).
  - The sources of every item equal the trial run's point (checked), and the offline check finds no problems.
  - Run worktree crflux-p2-run-bigdm-1 (23663342b). The configs are as for the stage-2 campaigns
    (`freeze_bigdm.sh`, exclude_nodes [hpa-wn30], already piloted), with no pilot.
- *After collection:*
  - New specs from `make_bigdm_spec.py` 10440f6d… (b75978fa5): centre `BIG s2 trial` / `BIG xs2-s2 trial`, prefix
    `BIG st1` / `BIG xs2-st1`, j_fit_side at the accepted (φ, ν).
  - Then `check_modulation_big.py --add`, and a new search state by lm-start at the accepted point. Its source
    steps are that stage's forward runs.
  - This is the first of P2-R9's 3 recomputations per set. It counts toward the 6-stage cap.
- *Budget:* 10 runs per set, 20 worst each (40), within P2-R10's 10/30 J-recomputation line per set.

**Lane dm: escalation 98, SLIM by direct runs: a P2-R10 addendum for SLIM, both cross-section sets (maintainer
2026-12-04; rule text before any request, fit or toy; CP1 notice).** P2-R10 (23663342b) and its addenda apply to SLIM
unchanged except where this text says otherwise. P2-R9 (with escalation 93 and the 2026-12-04 SLIM text c2a57d3bb) is
the likelihood, unchanged. Nothing is relaxed: P2-R5's accuracy (≤ 0.1 σ_data), |Δχ²| ≤ 0.1, the 0.25 stencil test,
the 1 % J stop, the stage, recomputation and refinement caps, the modulation tolerance 0.05 σ_data and N ≥ 7500 toys
are P2-R10's and P2-R9's. The re-centred emulators (sb-slim1rc, sb-slim2rc) and their FAIL judgements (c1892e8d6)
stay recorded; no SLIM stage-B emulator is used for any DM result.
- *Transport:* held at SLIM's F1C point, P2-R4's SLIM t0 (D0 2.66527e28 cm²/s, δ 0.51521, R_break 4.38568 GV,
  δ_below −0.43211, V_A = V_c = 0, slab-1d, L 10 kpc). This is the transport of every `SLIM T centre` run (p2-sb-slim1,
  sb-slim2y, sb-slim1rc, sb-slim2rc; the four coords.json transport blocks are equal). No transport coordinate, no
  box. Σ_T is the SLIM prior over ln D0, δ, R_break, δ_below compared through F1C r17-SLIM-final's fisher_full (S6),
  as in p2_slim_fit.py.
- *Start point: the P2-R9 centres of escalation 96 (a), not stage A's points.* Each set starts at the `SLIM T centre`
  run of its re-centred stage B (xs1: p2-sb-slim1rc c0000, γ_H 2.38138, γ_He 2.33487, δγ_inj 0.24657, abund_H 61.948,
  abund_He 23.039; xs2: p2-sb-slim2rc c0000, 2.37579, 2.33049, 0.23757, 60.151, 22.504), with fit-side start (φ, ν)
  from `lanes/dm/recentre/centre-<set>.json`. Why:
  - These are direct 1D runs, at the held transport, from the job code (run12, f2f97fa31) the new runs will use, and
    each has its 8-run route-M stencil (`SLIM T e0±…e3± h=1.0000`) at the same sources, so the starting J costs no
    run. Stage A's points have the same (p2-sb-slim1, p2-sb-slim2y), so J is free at either start.
  - The rc centres are much closer to the P2-R9 minimum. Diagnostic (`lanes/dm/diag_slimdm_start.py` b0b66d96…,
    record `lanes/dm/slimdm/diag-start.json`; no run): the P2-R9 −2 ln L of the direct run at fixed sources,
    profiled over (φ, ν), with C from the rc stencil, is 546.5 (rc) vs 597.4 (stage A) for xs1, and 551.7 vs 626.9
    for xs2. Stage A's point lies ≈ 2.5 σ_loc from the minimum (cd9ac0f98), which would cost at least one more stage
    and a stencil recomputation.
  - The rc centre came from the stage-A emulator extrapolated to |z_S| ≤ 12 (511fe22c2). It is used only as a start:
    every value of the fit comes from direct runs.
- *Null refit (P2-R10 staged LM, constants unchanged):* stage 1 is the 5 forward source steps (stage A's steps:
  +0.002 γ_H, +0.002 γ_He, +0.005 δγ_inj, ×e^0.002 abund_H and abund_He) at the rc centre (5 runs; the centre is not
  re-run). Each later stage is the trial point and its 5 forward steps (6 runs). φ and ν cost no run. Stop at a
  predicted decrease ≤ 0.1; cap 6 stages per set after stage 1, J recomputations included; 6 rejections in a row fail; beyond the
  cap, stop and report. The null's last J_S at θ̂0 is the source Jacobian of every DM hypothesis.
- *Route-M J (P2-R9, P2-R10):* the three-point J of SLIM's 4 whitened directions, h = 1 both sides, of the modulated
  data-level DM-off prediction (ν included), J = J_z W with sb-slim1rc's transport whitening (W Σ_T Wᵀ = 1 checked).
  The starting stencil is the rc stencil, modulated at the centre record's (φ, ν); C = C_data + J Σ_T Jᵀ + C_xs
  (C_xs with b the modulated DM-off p̄/p of the stencil centre at the same (φ, ν)) is fixed for one search. When the
  accepted θ̂0's sources lie more than 0.25 in ‖z_S‖ (the set's stage-A Σ_loc whitening: sb-slim1 coords for xs1,
  sb-slim2y for xs2) from the stencil's, a new 8-run stencil is run at θ̂0 (its centre is the accepted trial run).
  P2-R9's 1 % stop and ≤ 3 recomputations apply; a recomputation that needs runs counts toward the 6 stages.
- *3He fraction:* each direct run uses its own f₃ from its isotopic_lis (P2-R10's BIG clause of escalation 93), and
  the source columns carry f₃ ln-linearly from the forward-step runs, as bigdm_fit.py. This replaces the fixed SLIM f₃
  (option (i)) for these fits, so the escalation-93 f₃ check is not needed for them.
- *DM templates: p2-dm-slim1's centre runs, both sets (escalation 82 reuse).* 176 2D runs at `SLIM T centre`: DM-off
  (c0000), 53 bb̄-NFW and 122 centre-only (bb̄-Einasto 53, W⁺W⁻-NFW 43, bb̄-CosmiXs-NFW 13, bb̄-NFW core 0.5 kpc 13);
  items 690/691 (bb̄-Einasto M1700, M2000) from p2-dm-slim1-r2. E = p̄(DM-on) − p̄(DM-off), exactly linear in ⟨σv⟩
  (P2-R3 (b), 2e-5). The bb̄-NFW set now comes from the direct runs too, not from the dm-slim1 emulator's E0 (which
  matched them to 1e-6, c2a57d3bb). Tool `lanes/dm/slimdm_templates.py` (an adapted copy of bigdm_templates.py) runs
  P2-R10's collection and template checks, and one more: **the held transport, by exact equality.** Apart from
  transport.geometry (cylinder-2d, P2-R7) and transport.dark_matter, each of the 176 items' transport block must equal
  that of p2-sb-slim1rc's `SLIM T centre` (xs1) and of p2-sb-slim2rc's without its set-2 production key (xs2), and
  every non-source parameter of its point must equal theirs. Any failure stops the SLIM DM fits. The ratio-scaled
  variant keeps its factor p̄_1D/p̄_2D from p2-sb-slim1's `SLIM T centre` (the 2D runs' own sources). No new 2D run.
- *DM hypotheses, checks, r_acc, refinements: P2-R10 unchanged.* Linear source model at θ̂0; p̄ flux + s·E_h, then
  modulation per P2-R9; ŝ, q0, s_up profiled over θ_S, φ, ν, with no source bound. 23 direct check runs per set (s_up at
  the 13-grid bb̄-NFW masses; ŝ and s_up at the best mass of each of the 5 template sets; a point equal to θ̂0 is not
  re-run), each passing when the direct and linear predictions agree within P2-R5's 0.1 σ_data in every judged p̄/p,
  p and He bin and |χ²_direct − χ²_linear| ≤ 0.1. r_acc = the largest ‖z_S‖ from θ̂0 among the passed checks.
  Refinement (a failed check, or ŝ or s_up beyond r_acc): the staged search with direct runs at that s, ≤ 3 stages
  (18 runs) per hypothesis, ≤ 8 hypotheses per set; more: stop and report, no further runs for that set. No
  hypothesis is extrapolated or bounded. A fit with φ or ν on its bound is a face (P2-R9); there is no source face.
- *Global toys (P2-R8, escalation 97, rule 913d728c8 re-pointed):* the toys run on the linear source model at θ̂0 of
  the set's converged direct-run null, with no bound and no USINE run; the fraction of toy fits beyond r_acc is
  reported and their statistic kept. Everything else of 913d728c8 holds (N 7500 per set, toy t = row t of one draw,
  per-chunk preconditions, pinned inputs, ordered merge = global_toys, the tool kind, 75 × 100, exclude_nodes, the
  timing rule, a 1-chunk pilot, not counted as runs), with the sets renamed xs1d/xs2d and **new toy seeds 2026120521
  (xs1d) and 2026120522 (xs2d)** (913d728c8's seeds belonged to the abandoned rc sets and drew nothing). The fit side
  of the direct-run model (the linear model as a `p2_slim_fit.py` background, with its scan, limits and toys through
  the committed driver global_toy_block/merge_global_toys, 82dc560ad) is plugin code, committed with tests before any
  toy freeze, in a new run worktree at that commit.
- *Results and P25:* the 53-mass bb̄-NFW scan with limits (global claim), the P2-3 local lines (centre-only sets,
  nominal and ratio-scaled), the global toys, and the P25 row −2 ln L = χ² + ln det C of each set's direct-run null in
  its own P2-R9 likelihood, tabulated with lane bigdm's BIG direct-run nulls; survival is stated only after
  toy-calibration (its rule is written before those toys).
- *Modulation check (as escalation 95 (a); point set committed here, before the recorded run; tolerance 0.05 σ_data
  unchanged):* `lanes/dm/check_modulation_slimdm.py` (adapted copy of check_modulation_big.py, method unchanged; σ_data
  from stage-a-SLIM-xs1). Points, the runs a SLIM direct-run fit can use: p2-sb-slim1rc c0000–c0008 and p2-sb-slim2rc
  c0000–c0008 (`SLIM T centre`, `SLIM T e0±…e3± h=1.0000`), and the 2D DM pair p2-dm-slim1 c0000 `SLIM T centre |
  DM-off` and c0012 `SLIM T centre | bb-nfw M100` (20 runs). Every later direct-run 1D campaign of this addendum
  joins with `--add` when collected, before a fit uses it. A failure on a fit-used run stops the SLIM fits.
- *Runs (exact), per set (xs1 = xs2):*

  | item | expected | worst |
  |---|---|---|
  | 2D templates | 0 | 0 (p2-dm-slim1 reuse) |
  | start point and starting J stencil | 0 | 0 (rc runs) |
  | null stage 1 (5 forward steps) | 5 | 5 |
  | later null stages (6 each) and J recomputations (8 each): ≤ 6 in all after stage 1 (counted as bigdm_fit counts them), ≤ 3 recomputations | 6 + 8 | 3 × 8 + 3 × 6 = 42 |
  | checks | 23 | 23 |
  | refinements (≤ 8 × 3 × 6) | 0 | 144 |
  | **total** | **42** | **214** |

  Both sets: **84 expected, 428 worst** runs. Each request reserves chunks × 2 attempts in `lanes/reserved.json` and is
  checked against the cap first.
- *Requests:* campaigns `p2-slimdm-<set>-<stage>` (first: p2-slimdm-xs1-s1, p2-slimdm-xs2-s1, 5 items each), from
  `lanes/dm/make_slimdm_1d.py` (adapted copy of make_bigdm_1d.py: modes start, stage, stencil; base the rc campaign's
  `SLIM T centre`, labels `SLIMD1 …` / `SLIMD2 …`; asserts transport, observables, every non-source parameter and the
  set's production key equal to the base, provider_version the registry's, offline check clean). 1D no-DM
  provider-batch of P2-r51/P2-r54's kind, run worktree crflux-p2-run12 (f2f97fa31), registry-run12.json, frozen with
  `lanes/dm/freeze_dm_rc.sh` (df2f7377…, base p2-bg-design-1: moderate, 1 CPU, 2000 MB, 00:15:00, max_attempts 2;
  `slurm.exclude_nodes ["hpa-wn30"]`, `--partition-nodes` on every batch-tool command). No pilot: same job kind and
  code as P2-r51/r54, and exclude_nodes is proven (decisions 2026-12-04). Manifest seeds 20261217000 + 100 k
  (k = 0 xs1-s1, 1 xs2-s1, then in freeze order). Each later request's points and generator hash are recorded here
  before its freeze.
- *Tools (lane dm, adapted copies; lane bigdm's files unchanged):* make_slimdm_1d.py 57cbd888…, slimdm_runs.py
  c2829bcc… (from bigdm_runs 41122dd0; store seeded from the rc campaign's 9 chunks with the 1D checks),
  slimdm_fit.py 56c7b19d… (from bigdm_fit a416d589; builder p2-r9-joint-slim, SLIM prior and stencil, label prefix;
  self-test ok), make_slimdm_spec.py 44ff1000… (from make_bigdm_spec 10440f6d), check_modulation_slimdm.py 0798dacd…
  (from check_modulation_big f771af9d), slimdm_templates.py (hash recorded with its run). Fits run with
  OMP/OPENBLAS 2 threads (7ec5cd18b) on committed p2_likelihood b0ed74ce… and p2_fit_driver 483a7f4f… (run worktree
  crflux-p2-run-dm-2 at c0ab67c90).
- *Stated limits (as P2-R10):* transport not profiled (held at F1C; route-M linearised); the DM template's own
  transport dependence is not in J; background 1D, excess 2D (CP1); L 10 kpc; linearity in ⟨σv⟩ to 2e-5; SLIM's
  source response is linear only inside r_acc (the source quadratic failed over the Σ_R9 box, c1892e8d6).

**Lane bigdm: make_bigdm_spec.py 400c0d60 — a recomputed-stencil spec starts the fit side at the accepted point
(recorded before use, 2026-12-04).** `lanes/bigdm/make_bigdm_spec.py` sha256
400c0d60d8fccc824b7b1d000517c299180f63b530a5236cf746b7ba441d9bd7 replaces 10440f6d… (b75978fa5).
- *Change:* with the 5th argument (a recomputed stencil), `phi_start` and `nu_start` now equal j_fit_side, the
  accepted (φ, ν), and j_fit_side becomes required. The 10440f6d version restarted the fit side at stage A's φ̂ with
  ν = 0. That is wrong for a search that continues from θ̂0.
- *Specs not used:* the two c1 specs and states first built with 10440f6d were not used for any proposal. They are
  kept in `null/superseded/`.
- *Default path:* unchanged. spec-xs1-c0/xs2-c0 regenerate identically, apart from the pinned store hash (the
  stores have grown).

**Lane bigdm: stencil recomputation 1 collected; new searches c1; null stage 3 requests (written before their
freezes, 2026-12-04).**
- *Runs:* p2-bigdm-null1-st1 (P2-r55, Slurm 8159291) and p2-bigdm-xs2-st1 (P2-r56, 8159302): 20/20 done at the first
  attempt, ≤ 22 s each. Nodes hpa-wn25–29, never hpa-wn30. The watchers' scontrol captures are in
  `lanes/bigdm/watch-<id>/`. Reservations removed.
- *Stores:* xs1 840a4dec… and xs2 29b32572…, 32 runs each. Old entries are unchanged, and the previous stores are
  kept as runs-c273f07e.json and runs-beffd4ea.json.
- *Modulation check:* `--add` on the s2 and st1 campaigns gives PASS on 66 runs. The worst is 0.0389 σ (`BIG st1 T
  e3+`, p bin 1, φ 0.4). Record modcheck-big-add-st1.json 8dc15c96….
- *New specs (make_bigdm_spec.py 400c0d60…, e5738d12e; 2 threads):*
  - spec-xs1-c1.json 98fe8316…: centre `BIG s2 trial`, stencil `BIG st1 T …`.
  - spec-xs2-c1.json 740e76d7…: centre `BIG xs2-s2 trial`, stencil `BIG xs2-st1 T …`.
  - In both, J, C_xs and the fit-side start are at the accepted (φ, ν).
- *New search states (lm-start at the accepted point; its source steps are the stage-2 forward runs):*
  state-xs1-c1.json and state-xs2-c1.json.
  - With the new C, −2 ln L at the same point is 438.55 (xs1) and 448.09 (xs2). Values from different specs are not
    compared, because C = C_data + J Σ_T Jᵀ + C_xs changed with J.
- *lm-next:*
  - Predicted decrease 0.458 (xs1) and 0.690 (xs2), so a stage is needed. Nothing is held at a bound.
  - Trials: points-xs1-s3.json a0bf4646… and points-xs2-xs2-s3.json b3cce770….
  - (φ, ν) = (0.890, 0.474) for xs1 and (0.894, 0.474) for xs2.
  - ‖z_S‖ from the new stencil is 0.62 (xs1) and 0.79 (xs2); from stage A it is 2.11 and 2.16.
  - Note: points-xs1-s3.json now holds this c1 proposal. The superseded c0 proposal of c0ab67c90 is still in
    state-xs1.json `pending`.
- *Stage count (P2-R10 cap 6 per set, recomputations included):* 2 used so far (stage 2 and stencil 1); stage 3
  will be the third. Recomputations used: 1 of 3.
- *Requests (make_bigdm_1d.py 6257f655…, mode `stage`):*
  - p2-bigdm-null1-s3: requests c932eeb8…368c, seed 20261214700 (k = 7).
  - p2-bigdm-xs2-s3 (with the xs2 key): requests 46a4d563…4fc1, seed 20261214800 (k = 8).
  - 6 items each; the offline check finds no problems.
- *Budget:* 6 runs, 12 worst per set (24 in all), within the null-stage line of 12/36.

**Lane dm: escalation 98, SLIM direct runs: the templates and the modulation check, both recorded, and the stage-1 requests (2026-12-04; rule c0ee9bdd0).**
- *Templates:* `lanes/dm/slimdm_templates.py` sha256 8bebe1a034048d6ebb86fce826efe34488df675edd2cac4a5c12785aaec9334a, run on p2-dm-slim1, p2-dm-slim1-r2, p2-sb-slim1rc, p2-sb-slim2rc and p2-sb-slim1.
  - Output `$CRFLUX_OUT/p2/emulator/slimdm-templates/templates.json`, sha256 541a9901b274f9235719b537b4a2acfaea692af3443bf200b1c4e4526e2153c7.
  - **PASS:** 175 templates, 0 problems, every P2-R10 collection check passed.
  - The held transport is exactly equal on all 176 items (xs1; xs2 apart from its set-2 key), as are the non-source parameters.
- *Modulation check (point set c0ee9bdd0, tolerance 0.05 σ_data unchanged):* `check_modulation_slimdm.py` sha256 0798dacd…, on p2_likelihood b0ed74ce… (run worktree crflux-p2-run-dm-2 at c0ab67c90).
  - Record `lanes/dm/slimdm/modcheck-slimdm-recorded.json`, sha256 a0df8022b1e5509486e8cce9b3e4a7c58e712daaf4ff2495b7052a101bc36612.
  - **PASS** on 20 runs × φ 0.4/0.6/0.9. The worst is p bin 1 at φ 0.4, on `SLIM T e1+ h=1.0000`: 0.0492 σ in p2-sb-slim1rc and 0.0479 σ in p2-sb-slim2rc.
  - The margin is small. It is the stated low-R break-curvature effect at φ 0.4 (cf036e04e), well below SLIM's fitted φ ≈ 0.69.
- *Requests (stage 1, `make_slimdm_1d.py start`, 57cbd888…):*

  | request | campaign | requests | manifest seed | config | bundle |
  |---|---|---|---|---|---|
  | P2-r57 | p2-slimdm-xs1-s1 | 096ad5a6… | 20261217000 | c0977bbf… | d6e74662… |
  | P2-r58 | p2-slimdm-xs2-s1 | 35d51cde… | 20261217100 | 1e96e06e… | 5358aed5… |

  - Each request is 5 items `SLIMD<n> s1 forward <param>`, run worktree crflux-p2-run12 f2f97fa31.
  - Each item differs from the rc `SLIM T centre` only in its own source coordinate, by stage A's step (checked).
  - Reserved 10 worst each.

**Lane dm: escalation 98, SLIM direct runs: stage 1 collected (P2-r57, Slurm 8159406; P2-r58, Slurm 8159419) and the stage-2 requests (written before their freezes, 2026-12-04).**
- *Runs:* 10/10 done at the first attempt, all on hpa-wn26.
  - scontrol showed ExcNodeList=hpa-wn30 on both jobs, and sacct shows no step on hpa-wn30 (`lanes/dm/slimdm/watch/`).
  - `slimdm_runs.py merge` (c2829bcc…) passed every check, giving 14 runs per store: emulator/slimdm-xs1/runs.json a670a1f2… and slimdm-xs2/runs.json 6e078699….
  - Reservations removed.
- *Modulation check (`--add p2-slimdm-xs1-s1 --add p2-slimdm-xs2-s1`):* PASS on 30 runs (`slimdm/modcheck-slimdm-add-s1.json` dd7b8b81…).
  - The worst run is unchanged at 0.0492 σ (rc e1+).
  - The worst new run is at 0.0442 σ.
- *Null search (slimdm_fit.py lm-start and lm-next, OMP/OPENBLAS 2 threads; tool hash below):*
  - Specs: spec-xs1-c0.json 2209fbf2…, spec-xs2-c0.json a305fb0b…. The stencil is the rc stencil, and j_fit_side is the centre record's (φ, ν).
  - Stage 0: −2 ln L 546.52 for xs1 and 551.75 for xs2.
  - The predicted decreases are 0.20 and 0.19, both above 0.1, so a stage is needed. No coordinate is at a bound.
  - The trials move mainly in δγ_inj (+0.052 for xs1, +0.049 for xs2). Their ‖z_S‖ from the stencil is 0.68 and 0.64, so if a trial is accepted, the J recomputation (an 8-run stencil at θ̂0) follows.
  - Points: slimdm/points-xs1-s2.json e695729c…, points-xs2-s2.json cad4d959….
- *Requests (`make_slimdm_1d.py` 739acaa5…, mode `stage`):*
  - The added `check` mode leaves `start` byte-identical to the 57cbd888 output.
  - p2-slimdm-xs1-s2: requests 89cf04c2…, manifest seed 20261217200 (k = 2).
  - p2-slimdm-xs2-s2: requests e7a329ff…, seed 20261217300 (k = 3).
  - Each request has 6 items (`SLIMD<n> s2 trial` plus 5 forward steps), from run12 with freeze_dm_rc.sh, as for stage 1. There is no pilot.
- *Tool hashes:* slimdm_fit.py is 930883ba… (adds `linear-record`; the search code is unchanged from 56c7b19d…, and the self-test passes).
- *Budget:* 12 worst for each request.

**Lane bigdm: null stage 3 collected and ingested (xs1 converged in c1, xs2 accepted); J recomputation 2 (st2)
requests at the accepted points; explicit per-set cap ledger (written before their freezes, 2026-12-04).**
- *Runs:* p2-bigdm-null1-s3 (P2-r59, Slurm 8159460) and p2-bigdm-xs2-s3 (P2-r60, 8159466): 12/12 done at the first
  attempt, 19–22 s each, all on hpa-wn26. ExcNodeList=hpa-wn30 was captured by scontrol (`lanes/bigdm/watch-<id>/`).
  Reservations removed.
- *Stores:* xs1 d1877a75… and xs2 40ff9f20…, 38 runs each. Old entries are unchanged, and the previous stores are
  kept as runs-840a4dec.json and runs-29b32572.json.
- *Modulation check:* `--add` on the s2, st1 and s3 campaigns of both sets gives PASS on 78 runs. The worst is
  0.0389 σ (`BIG st1 T e3+`, p bin 1, φ 0.4). Record modcheck-big-add-s3.json af95fa41….
- *lm-next (spec c1, 2 threads):*
  - xs1: trial accepted, −2 ln L 438.55 → 438.04 (predicted 0.458). The next predicted decrease is 0.054 ≤ 0.1, so
    the search state is `converged` in c1 (state-xs1-c1.json 6c2129be…).
  - xs2: trial accepted, 448.09 → 447.36 (predicted 0.690). The next predicted decrease is 0.115, so a stage is
    proposed (points-xs2-xs2-s4.json b6bfad19…, not requested; state-xs2-c1.json 1f46957d…).
  - Nothing is held at a bound. δγ_inj is 0.167 (xs1) and 0.149 (xs2), both > 0. (φ, ν) = (0.890, 0.474) and
    (0.894, 0.474).
  - ‖z_S‖ of the accepted θ̂0 from the st1 centre is 0.617 (xs1) and 0.787 (xs2), > 0.25, so P2-R10 requires J
    recomputation 2 at θ̂0 before the null can be final. From stage A it is 2.11 and 2.16 (escalation 96 watch, no
    bound).
- *Diagnostic for the 1 % J stop (no record of judgement; the stop itself is judged after st2):* between stencil 0 and
  st1, the largest J_x element change relative to its column's maximum was 0.117 (xs1) and 0.156 (xs2). Most of it
  comes from the (φ, ν) change (0.150 / 0.179 with the stencil fixed), which costs no run. The stencil part alone was
  0.030 / 0.021 for a source move of about 2 in ‖z_S‖. Scaled linearly to 0.62 / 0.79, the st2 stencil change is
  expected near 1 % (borderline).
- *Cap ledger (P2-R10: 6 stages per set, J recomputations included; P2-R9: ≤ 3 recomputations with runs):*
  - bigdm_fit's stage counter restarts in each new search state, so the per-set total is kept explicitly in
    `lanes/bigdm/resume.json` `cap_ledger` and checked before every freeze.
  - Strict count, applied from now on: every null run request of a set is one stage, stage 1 included. Before st2:
    xs1 s1, s2, st1, s3 = 4; xs2 xs2-start (stage 1 and starting stencil), s2, st1, s3 = 4. With st2: 5 of 6.
    Recomputations: 2 of 3 with st2.
  - The count recorded in ef2a585a2 left stage 1 out (3 used after stage 3). The strict count is 1 tighter and is
    the one used for stopping.
  - Consequence: after st2, one request per set remains. If the c2 search needs s4 and also a third stencil, or if st2
    fails the 1 % stop and the c2 search also needs a stage, the cap is exceeded: stop and report before freezing.
- *Requests (make_bigdm_1d.py 6257f655…, mode `stencil`, at the trial of the accepted stage-3 points):*
  - p2-bigdm-null1-st2: from points-xs1-s3.json, labels `BIG st2 T e<k>±`, requests f65b7ae1…2b89, seed 20261214900.
  - p2-bigdm-xs2-st2: from points-xs2-xs2-s3.json with the xs2 key, labels `BIG xs2-st2 T e<k>±`, requests
    d2b239c2…18d5, seed 20261214950 (20261215000 is lane xs2's).
  - 10 items each. They differ from st1's items only in the 5 source parameters, and the offline check finds no
    problems. No pilot (exclude_nodes is proven, escalation 92).
- *Next (no runs):* make_bigdm_spec.py 400c0d60 → spec-<x>-c2.json (centre `BIG s3 trial` / `BIG xs2-s3 trial`,
  prefix `BIG st2` / `BIG xs2-st2`, fit side at the state's (φ, ν)); lm-start state-<x>-c2.json with the s3 forward
  runs; then the 1 % J stop between st1 and st2 at the same (φ, ν).
- *Budget:* 10 runs, 20 worst per set (40 in all), within the J-recomputation line of 10/30 per set.

**Lane dm: escalation 98, SLIM direct runs: the plugin's direct-run fit path committed, and a timing slip recorded (2026-12-04).**
- *Code:* commit ed5b5cac8. `examples/pbar-dm-search/p2_slim_fit.py` is sha256 859b0712…98a2, and `test_p2_slim_fit.py` is 11021a07…5e5e.
  - Sets xs1d and xs2d read `lanes/dm/slimdm/linear-<set>.json` (format p2-slimdm-linear/1, written by `slimdm_fit.py linear-record`). The record holds lis0, J_S per species including f₃, θ0, the fit side, the search's fixed route-M J and the C_xs background ratio, and the r_acc whitening.
  - `LinearBackground` is ln-linear in θ_S. It has no source bound and no transport coordinate (transport is held).
  - `direct_templates` reads emulator/slimdm-templates/templates.json for bb-nfw and centre:*, nominal and ratio-scaled.
  - `run_null_direct` refits the linear model from θ0 with J and C fixed.
  - Toy seeds are 2026120521 and 2026120522. `on_face` skips unbounded coordinates.
  - The other sets are unchanged.
- *Checks:*
  - Unit tests pass: test_p2_slim_fit, test_p2_fit_driver and test_p2_likelihood.
  - reference_inventory --check passes.
  - End-to-end on a provisional record of the stage-0 point (`slimdm/linear-xs1-provisional-s0.json` 6759b563…; diagnostic only, not a result):
    - the linear null gives 546.32, against the direct 546.52, consistent with the predicted decrease 0.20;
    - ‖z_S‖ moves 0.675, as the LM trial does;
    - a 2-mass bb-nfw scan runs, at about 13 s per mass.
- *Timing slip (approver of P2-r61/P2-r62):* `slimdm_fit.py` 930883ba… (which adds `linear-record`) was run for lm-start/lm-next at 01:20:30Z. Its hash was recorded in 906e7f908 at 01:21:07Z. The hash of record before that was 56c7b19d….
  - The search functions are unchanged.
  - The outputs reproduce byte-identically.
  - From now on, lane dm commits a tool's hash before running it for anything that feeds a request or a result.

**Lane dm: escalation 98, SLIM direct runs: stage 2 collected (P2-r61, Slurm 8159545; P2-r62, Slurm 8159551). Both searches converged under the starting J; the J recomputation stencils are written before their freezes (2026-12-04).**
- *Runs:* 12/12 done, all on hpa-wn32. scontrol showed ExcNodeList=hpa-wn30 on both jobs.
  - Stores: emulator/slimdm-xs1/runs.json 69a158e0… and slimdm-xs2/runs.json 2ac115d6…, 20 runs each. Every check passed.
  - Reservations removed.
- *Modulation check, with all 4 direct campaigns added:* PASS on 42 runs (`slimdm/modcheck-slimdm-add-s2.json` ec0b892e…).
  - The overall worst is unchanged: 0.0492 σ, at rc e1+.
  - The worst of the s2 runs is 0.0441 σ.
- *lm-next (`slimdm_fit.py` 930883ba…, OMP/OPENBLAS 2 threads):* both trials were accepted.

  | set | −2 ln L before | −2 ln L after | next predicted decrease | (φ, ν) |
  |---|---|---|---|---|
  | xs1 | 546.52 | 546.35 | 0.004 | (0.687, −0.155) |
  | xs2 | 551.75 | 551.61 | 0.016 | (0.679, −0.231) |

  - Both searches are **converged** for this J. One stage was used of 6.
  - θ̂0 lies 0.68 (xs1) and 0.64 (xs2) in ‖z_S‖ from the stencil, which is above 0.25. So, per P2-R10, an 8-run stencil is run at θ̂0 before the null is final.
  - This is the first of P2-R9's ≤ 3 recomputations, and it counts toward the 6 stages.
- *Requests (`make_slimdm_1d.py` 739acaa5…, mode `stencil`, at the `SLIMD<n> s2 trial` sources; each item's sources are checked equal to that run's):*
  - p2-slimdm-xs1-st1: requests 112f88fa…, seed 20261217400 (k = 4).
  - p2-slimdm-xs2-st1: requests 824a2cc2…, seed 20261217500 (k = 5).
  - Each is 8 items `SLIMD<n> st1 T e<k>± h=1.0000`, from run12 with freeze_dm_rc.sh, no pilot, 16 worst each.
- *After collection:*
  - A new spec from `make_slimdm_spec.py` with stencil `{"centre": "SLIMD<n> s2 trial", "prefix": "SLIMD<n> st1"}` and j_fit_side at θ̂0's (φ, ν).
  - lm-start at θ̂0, with steps `SLIMD<n> s2 forward <param>`, then lm-next.
  - J change < 1 % of each column's maximum ends the J iteration (P2-R9).

**Lane dm: escalation 98, SLIM direct runs: the 1 % J stop tool, hash recorded before any use for a result (2026-12-04).**
- `lanes/dm/jtest_slimdm.py` 4b9218e1… implements P2-R9's 1 % J stop for the SLIM direct-run searches (rule c0ee9bdd0).
  - Both route-M J_x = J_z W come from `slimdm_fit.load_data_model` (930883ba…) on the same store, at the NEW spec's j_fit_side (φ, ν). The old spec is loaded through a temporary copy with j_fit_side overridden, so only the stencil differs (lane bigdm's r5 recipe).
  - Per column k (4 whitened transport directions): max_i |J_new − J_old| / max_i |J_new|. The J iteration ends when every column is < 0.01.
  - Self-test (no result): spec-xs1-c0 against itself gives 0 in all 4 columns.
- It will compare spec-xs<n>-c0 (rc stencil) with spec-xs<n>-c1 (st1 stencil at `SLIMD<n> s2 trial`) once P2-r65/r66 are collected.

**Lane dm: escalation 98, SLIM direct runs: J recomputation 1 collected (P2-r65, Slurm 8159582; P2-r66, Slurm 8159591), the explicit per-set cap ledger, and make_slimdm_spec.py a1a45a3e recorded before use (2026-12-04).**
- *Runs:* 16/16 done at the first attempt (12–19 s), all on hpa-wn32. scontrol shows ExcNodeList=hpa-wn30 on both jobs, and sacct shows no step on hpa-wn30 (`lanes/dm/slimdm/watch/scontrol-8159582.txt`, `scontrol-8159591.txt`). Status from the integration adapter (d233067f6): complete, 8 ingested each, no duplicate or quarantine.
  - Stores (slimdm_runs.py c2829bcc…, merge rc + s1 + s2 + st1): emulator/slimdm-xs1/runs.json 2a0e3578… and slimdm-xs2/runs.json 59397e55…, 28 runs each, problems []. The previous stores are kept as runs-pre-st1.json (69a158e0…, 2ac115d6…).
  - Reservations removed.
- *Modulation check, all 6 direct campaigns added* (check_modulation_slimdm.py 0798dacd…, run-dm-2 c0ab67c90, 2 threads): PASS on 58 runs (`slimdm/modcheck-slimdm-add-st1.json` 52fce81c…). The overall worst is unchanged, 0.0492 σ at rc `SLIM T e1+` (p bin 1, φ 0.4). The worst st1 run is `SLIMD1 st1 T e1+` at 0.0491 σ, same bin and φ. The margin stays thin; it is watched with every `--add`.
- *Cap ledger (P2-R10, the strict reading the P2-r65 approver applied and the orchestrator's note of 2026-12-04 adopts: every null run request of a set is one stage, stage 1 and J recomputations included).* This corrects 4ff8b5628's "One stage was used of 6", which was the per-search counter of slimdm_fit.py (it restarts with each search state).

  | set | stage requests so far | stages used of 6 | J recomputations used of 3 | refinements |
  |---|---|---|---|---|
  | xs1 | s1 P2-r57, s2 P2-r61, st1 P2-r65 | 3 | 1 | 0 of 8 × 3 |
  | xs2 | s1 P2-r58, s2 P2-r62, st1 P2-r66 | 3 | 1 | 0 of 8 × 3 |

  3 null requests remain per set. A set whose next request would exceed the cap stops and reports before any freeze.
- *make_slimdm_spec.py a1a45a3e0c8e1b86ed55b5e6592ad84dad3f32b9736a752a7d0d0a9c96102659 replaces 44ff1000…, recorded before any use.* The change is the one lane bigdm made in 400c0d60: with the stencil argument (a J recomputation), j_fit_side is required and `phi_start`, `nu_start` equal it, so the continued search starts the fit side at θ̂0's (φ, ν). 44ff1000 would have restarted it at the centre record's (φ, ν). The default path is unchanged: spec-xs1-c0 regenerates identically apart from the pinned store hash.
- *Next, per set:* spec-xs<n>-c1 with stencil `{"centre": "SLIMD<n> s2 trial", "prefix": "SLIMD<n> st1"}` and j_fit_side θ̂0's (φ, ν); lm-start at θ̂0 with steps `SLIMD<n> s2 forward <param>`; lm-next; the 1 % J test with jtest_slimdm.py 4b9218e1….

**Lane bigdm: J recomputation 2 (st2) collected; c2 searches started; 1 % J stop tool recorded before use
(2026-12-04).**
- *Runs:* p2-bigdm-null1-st2 (P2-r63, Slurm 8160557) and p2-bigdm-xs2-st2 (P2-r64, 8160567): 20/20 done at the first
  attempt, 10–15 s each, all on hpa-wn25, no step on hpa-wn30 (sacct). scontrol captured ExcNodeList=hpa-wn30 while
  the jobs were known (`lanes/bigdm/watch-8160557/`, `watch-8160567/`). Each chunk made 1 USINE run (cache hits 0).
  sacct MaxRSS of 4–6 MB is a sampling artefact of the short jobs (st1 on the same node also ran 10 s). Reservations
  removed.
- *Stores (bigdm_runs.py 41122dd0…):* xs1 cf6a05c7… and xs2 d99a8449…, 48 runs each. The 38 old entries are unchanged,
  and the 10 new ones are exactly the st2 stencil (`BIG st2 T e<k>±`, `BIG xs2-st2 T e<k>±`). The previous stores are
  kept as runs-d1877a75.json and runs-40ff9f20.json.
- *Modulation check (check_modulation_big.py f771af9d…, p2_likelihood b0ed74ce…):* `--add` on the s2, st1, s3 and st2
  campaigns of both sets gives PASS on 98 runs. The worst is 0.0396 σ (`BIG st2 T e3+`, p bin 1, φ 0.4), tolerance
  0.05 unchanged. Record modcheck-big-add-st2.json.
- *Searches c2 (make_bigdm_spec.py 400c0d60…, bigdm_fit.py a416d589…, 2 threads):* spec-xs1-c2.json ee98c88a… (centre
  `BIG s3 trial`, prefix `BIG st2`) and spec-xs2-c2.json 9fdb83df… (`BIG xs2-s3 trial`, `BIG xs2-st2`), fit side at
  the c1 state's (φ, ν). lm-start at the accepted s3 point with its 5 forward runs:
  - xs1: −2 ln L 440.536 (with c1's J: 438.041). lm-next: predicted decrease 0.050 ≤ 0.1, so `converged` in c2 with
    no further stage.
  - xs2: −2 ln L 450.713 (c1: 447.362). lm-next: predicted decrease 0.141 > 0.1, so `stage-needed`; trial xs2-s4
    proposed in points-xs2-xs2-s4.json (not requested). The c1 proposal b6bfad19… is kept as
    null/superseded/points-xs2-xs2-s4-c1.json.
- *1 % J stop tool:* `lanes/bigdm/jstop_bigdm.py` sha256 ab2470d5432c8cad019a85d914c375d7d1122b646339a79d182073f318d476be,
  recorded before use. P2-R9: "Stop when no element of J changes by more than 1 % of its column's maximum".
  - Both J come from bigdm_fit.load_data_model on the same store: the old spec (c1, st1 stencil) and the new spec
    (c2, st2 stencil).
  - Case (A), the verdict: both stencils are modulated at c2's j_fit_side (lane bigdm's r5 recipe, as lane dm's
    jtest_slimdm.py). It is judged on J_z and J_x, each against both the old and the new column maximum; PASS when
    every ratio is < 0.01. This is stricter than jtest_slimdm.py's J_x / new-max-only reading.
  - Case (B) is information only: old J at c1's (φ, ν) against new J at c2's.

**Lane bigdm: 1 % J stop between st1 and st2: FAIL in both sets; xs2 exceeds the stage cap; stop and report
(cap escalation, nothing frozen, 2026-12-04).**
- *Records (jstop_bigdm.py ab2470d5…):* null/jstop-xs1-st1-st2.json 9552ed50… and null/jstop-xs2-st1-st2.json bf3e5286….
  - Case (A), the stencil part, both stencils at c2's (φ, ν): the worst column ratio is 0.0153 (J_z) and 0.0158 (J_x)
    for xs1, and 0.0176 (J_z) and 0.0182 (J_x) for xs2. Every column except one is above 0.01, so the verdict is FAIL.
    Lane dm's reading (J_x against the new column max) gives 0.0155 and 0.0179, also > 0.01.
  - Case (B), information only, adds the (φ, ν) change: 0.046 (xs1) and 0.060 (xs2).
  - The stencil part has fallen from 0.030 / 0.021 (stencil 0 → st1, ‖Δz_S‖ about 2) to 0.016 / 0.018 (st1 → st2,
    ‖Δz_S‖ 0.617 / 0.787).
- *xs1:* the c2 search converged with no stage (predicted 0.050), so θ̂0 is the st2 centre (‖z_S‖ = 0) at the (φ, ν)
  where c2's J is built. A P2-R9 recomputation at this θ̂0 needs no run under P2-R10 (‖z_S‖ = 0 ≤ 0.25) and would
  rebuild J(st2) unchanged, a change of 0. Whether that settles the 1 % stop, so that the null is final, is a reading
  of P2-R9 and P2-R10 left to the orchestrator. Until then the xs1 null is not treated as final, and no check is
  requested.
- *xs2:* c2 needs stage xs2-s4 (predicted 0.141 > 0.1). Its trial lies 0.313 > 0.25 from the st2 centre, so if
  accepted P2-R10 also requires stencil st3; if rejected, another stage is needed. Either way at least 2 requests are
  needed, and 1 remains (5 of 6 used, strict count). This exceeds the P2-R10 cap: stop and report before any freeze.
  points-xs2-xs2-s4.json acdf48b7… is proposed, not frozen.

**Lane dm: escalation 98, SLIM direct runs: J iteration ended (1 % stop), both direct-run nulls final, and two lane tools recorded before use (2026-12-04).**
- *Specs c1* (make_slimdm_spec.py a1a45a3e…, run-dm-2 c0ab67c90): spec-xs1-c1.json 8039a671…, spec-xs2-c1.json 2c42fbc4…; stencil centre `SLIMD<n> s2 trial`, prefix `SLIMD<n> st1`; j_fit_side = phi_start/nu_start = θ̂0's (φ, ν): (0.68650, −0.15545) xs1, (0.67909, −0.23115) xs2.
- *Searches c1* (slimdm_fit.py 930883ba…, 2 threads; lm-start at θ̂0 with steps `SLIMD<n> s2 forward <param>`, then lm-next): state-xs1-c1.json b1acb3b7…, state-xs2-c1.json c6ff8076… (start copies 69057099…, 3921c4c0…).

  | set | −2 ln L at θ̂0 (c1 C) | next predicted decrease | status | held at bound |
  |---|---|---|---|---|
  | xs1 | 546.128 | 0.018 | converged | none |
  | xs2 | 551.661 | 0.037 | converged | none |

  No stage was needed. Values from c0 and c1 specs are not compared (C changed with J).
- *1 % J stop (jtest_slimdm.py 4b9218e1…):* max over columns of max|ΔJ|/max|J_new| = 0.0029 (xs1, `slimdm/jtest-xs1-c1.json` 8c5eb116…) and 0.0027 (xs2, 919795bb…), all 4 columns < 0.01: PASS. The J iteration ends after 1 recomputation. θ̂0 is the c1 stencil centre (‖z_S‖ 0), so no further stencil is due.
- *Cap ledger unchanged:* 3 of 6 stages, 1 of 3 recomputations per set (7cc2ee09f).
- *Linear records* (slimdm_fit.py linear-record): `slimdm/linear-xs1.json` 5bc4a682…, `linear-xs2.json` f29b48be….
- *Nulls* (new run worktree crflux-p2-run-dm-3 at 7cc2ee09f, git status clean: p2_slim_fit.py 859b0712…, p2_likelihood b0ed74ce…, p2_fit_driver 483a7f4f…; `p2_slim_fit.py null --set xs<n>d`, 2 threads): both converged, no face, no bound.

  | set | χ² (joint, ndof 192) | p̄/p /58 | p /72 | He /68 | ln det C | −2 ln L = χ² + ln det C | (φ, ν) | δγ_inj | ‖z_S‖ from θ̂0 |
  |---|---|---|---|---|---|---|---|---|---|
  | xs1d | 546.11 | 122.1 | 380.0 | 93.1 | −3417.71 | −2871.60 | (0.6865, −0.1727) | 0.2828 | 0.197 |
  | xs2d | 551.62 | 128.9 | 379.3 | 92.0 | −3417.84 | −2866.21 | (0.6792, −0.2521) | 0.2636 | 0.297 |

  Records `slimdm/null-xs1d.json` 48680d6b…, `null-xs2d.json` ccde20b6…. The linear refit lowers the direct value by 0.018 / 0.036, as predicted. p̄/p p = 1.8e-6 (xs1d) and 2.7e-7 (xs2d): every SLIM limit carries P2-R9's conditional label. The null points lie 0.20 / 0.30 from θ̂0 inside the linear model; the check runs and r_acc judge that region.
- *Tools recorded before use:*
  - `lanes/dm/slimdm/run_scans.sh` 9d6418a3…: the scan chain on run-dm-3, sequential, 2 threads: bb-nfw nominal (both sets), bb-nfw ratio-scaled, then the 4 centre-only sets, nominal and ratio-scaled. Outputs `slimdm/scans/scan-<set>-<templates>-<variant>.json`.
  - `lanes/dm/slimdm_checkpoints.py` c940144a56d64b2f64cf4d63cbaa450f964db7caecd18625890893bd1acb4bee: the 23 check points per set (P2-R10 'Checks'). run_scan does not record θ at s_up, so the tool refits the profile at s_up the way RouteMLikelihood.upper_limit evaluates it: start at the scan row's theta_best, the row's successful attempt, the record's bounds, s_fixed = s_95, on the likelihood rebuilt by p2_slim_fit.rebuild (covariance hash checked). Each s_up point must converge with |χ²(s_up) − χ²_best − 2.71| ≤ 0.01. A point equal to θ̂0 is not re-run, and a repeated source point is listed once. The output's `points` is make_slimdm_1d.py check input.

**Lane dm: escalation 98, SLIM direct runs: scans done, check points computed, STOP before any check request: profiled δγ_inj < 0 at s_up for heavy bb̄-NFW masses in both sets (2026-12-04).**
- *Scans* (run_scans.sh 9d6418a3…, p2_slim_fit.py 859b0712… on run-dm-3 7cc2ee09f, 2 threads): every scan `done`, no data fit on a face, no restart-cap mass.

  | scan (nominal) | xs1d: best M (GeV), q0 | xs2d: best M, q0 | records xs1d / xs2d |
  |---|---|---|---|
  | bb̄-NFW (53, global set) | 240, 9.43 (Z_local 3.07) | 240, 10.04 (Z_local 3.17) | e552d96f… / 025b8847… |
  | bb̄-Einasto (53) | 240, 9.44 | 240, 10.05 | b7235220… / f1ba0035… |
  | W⁺W⁻-NFW (43) | 280, 12.11 | 240, 13.18 | f8952844… / d956d4c4… |
  | bb̄-CosmiXs-NFW (13) | 200, 8.11 | 200, 9.23 | 35efe8a2… / 6ad5b355… |
  | bb̄-NFW core 0.5 kpc (13) | 300, 8.30 | 200, 8.87 | 7d564739… / dc7e46a7… |

  bb̄-NFW ratio-scaled: 99b76be8… / cffcfbc6…. The centre-only ratio-scaled scans are still running in the same chain. All values are local and provisional: no check run, r_acc or refinement exists yet, and the null p̄/p GOF p (1.8e-6, 2.7e-7) makes every limit conditional (P2-R9). At m̂ the DM fit's p̄/p GOF also fails p ≥ 0.01.
- *Check points* (slimdm_checkpoints.py c940144a…): `slimdm/checks-xs1d.json` 6943c457…, `checks-xs2d.json` f288c4e5…. 23 points per set, problems [] (every s_up refit within 0.01 of Δχ² 2.71), none equal to θ̂0.
- **Stop (the lane's stop condition δγ_inj < 0; also P2-R5's provider domain δγ ∈ [0, 1]):** the profiled source point at s_up has δγ_inj < 0 at the bb̄-NFW masses 2, 3, 5 and 10 TeV, in both sets: xs1d −0.065, −0.065, −0.061, −0.053; xs2d −0.027, −0.025, −0.020, −0.014. At 1 TeV it is 0.004 (xs1d) and 0.026 (xs2d). These points lie ‖z_S‖ 4.3–4.5 (xs1d) and 3.7–3.9 (xs2d) from θ̂0. Every ŝ point has δγ_inj ≥ 0.083, and the null has 0.283 / 0.264.
  - The linear model has no source bound (c0ee9bdd0, P2-R10: "no hypothesis is extrapolated or bounded"), so the profile at large s walks δγ_inj below 0. A direct check run there is outside the declared domain.
  - Not frozen, not requested: the check requests p2-slimdm-xs{1,2}-chk1. No request id taken, nothing reserved.
  - A second issue for the same decision: the s_up points for M ≥ 1 TeV lie 3.3–4.5 in ‖z_S‖ from θ̂0 (the J stencil step is h = 1). If those checks fail, or r_acc stays below them, the refinement cap (8 hypotheses × 3 stages per set) is likely to be reached: the heavy bb̄-NFW masses alone exceed 8 per set.
- *Tool recorded, not run for any result:* `lanes/dm/slimdm_checkjudge.py` 6e065f38156bd138db073d0476af2caec860600545dc3a5f9422c567f3701a19, the check judgement. Per hypothesis it compares the direct run against the linear prediction at the same (θ, s, E): ≤ 0.1 σ_data per bin and |Δχ²| ≤ 0.1, with the chi2 cross-checked against the driver's. It then gives r_acc and the refinement list (s_hat and s_up ‖z_S‖ of every scan row). Self-test on aliases of store runs: θ̂0 passes exactly (0 σ), and a transport-stepped run fails (1.18 σ, Δχ² 4.1).

**Lane bigdm: escalations 99 and 100 applied; new cap ledger; BIG × xs2 stage xs2-s4 request before its freeze
(2026-12-04).**
- *Escalation 99 (maintainer, decisions 47b8fc9c1):*
  - BIG's null-refit cap is now 8 stages and 4 J recomputations per set, counted strictly (every null run request
    counts as one stage; the starting xs2 stencil inside xs2-start is not a recomputation). Other rules unchanged.
    If BIG × xs2 has not converged at 8 stages, there is no BIG × xs2 DM result, stated as such.
  - BIG × xs1's null is final by the fixed point: θ̂0 equals the st2 centre (‖z_S‖ = 0), so a further recomputation
    rebuilds J(st2) unchanged. Stated limit (CP1): the literal 1 % J stop between st1 and st2 was not met; the
    stencil part changed by 1.58 % (J_x; 1.53 % J_z) (null/jstop-xs1-st1-st2.json 9552ed50…). Final null: spec
    null/spec-xs1-c2.json ee98c88a…, state null/state-xs1-c2.json 0ee28295…, −2 ln L 440.536.
- *Escalation 100 (maintainer, decisions a0236cb2b, CP1 notice):* P2-R10 profiles every hypothesis within the
  provider's declared domain δγ_inj ≥ 0 (rest of the box as declared); a limit reached with δγ_inj at the bound is
  flagged. Lane dm writes the shared rule text; lane bigdm applies the same bound in bigdm_fit.py, with the new hash
  recorded here before any BIG scan. The null fits are unaffected (δγ_inj 0.167 xs1, 0.149 xs2; xs2-s4 trial 0.175).
- *Cap ledger (strict, from 6/3 to 8/4):*
  - xs1: 5 of 8 stages, 2 of 4 recomputations (s1, s2, st1, s3, st2). Null final; no further null request.
  - xs2: 5 of 8 stages, 2 of 4 recomputations (xs2-start, xs2-s2, xs2-st1, xs2-s3, xs2-st2). With xs2-s4: 6 of 8.
    If accepted with ‖z_S‖ > 0.25 from the st2 centre (the trial lies 0.313 away), st3 makes 7 of 8 (3 of 4); then
    spec c3, lm-next and the 1 % J stop st2 → st3. One request would remain; if not converged at 8, no BIG × xs2 DM
    result.
- *Request P2-r67 `p2-bigdm-xs2-s4` (6 runs, worst 12, seed 20261215000):* make_bigdm_1d.py 6257f655… `stage xs2-s4
  null/points-xs2-xs2-s4.json … xs2` from the c2 lm-next proposal (points acdf48b7…, predicted decrease 0.141,
  δγ_inj 0.1748); requests_sha256 2a862424…, offline check 0 problems; freeze_bigdm.sh 9c7ab044… on
  crflux-p2-run-bigdm-1 at 23663342b (exclude_nodes hpa-wn30, --partition-nodes). Reserved 12.

**Lane dm: escalation 100, rule text: P2-R10 profiles every hypothesis inside the provider's declared domain δγ_inj ≥ 0
(SLIM and BIG alike; maintainer 2026-12-04, "Enforce provider domain δγ≥0"; rule text before any code, scan or
request; CP1 notice: a rule change after a result, by the maintainer).**
- *What changes.* P2-R10's "No hypothesis is extrapolated, and none is bounded" (23663342b) and the SLIM addendum's "with
  no source bound" / "No hypothesis is extrapolated or bounded" (c0ee9bdd0) now read, for δγ_inj only: **every P2-R10
  profile fit is constrained to δγ_inj ≥ 0**, the lower end of the provider's declared domain (δγ_inj ∈ [0, 1], P2-R5).
  This covers the null, the ŝ and s = 0 fits of q0, every profile fit of the upper-limit search (s_up), the 23 check
  points, the refinements' staged searches, and the toys. The rest of the declared box stays as declared: the other
  four source coordinates of the linear model have no bound, and φ and ν keep P2-R9's bounds.
- *Not a face.* A fit with δγ_inj on 0 is kept, with its bounded statistic; it does not make a scan `not-computed`.
  A fit with φ or ν on its bound is still a face (P2-R9). A profiled point with δγ_inj > 1 (the declared domain's upper
  end, not imposed as a bound) is a stop and report.
- *Flag.* "At the bound" means δγ_inj ≤ 1e-6. Each scan row records δγ_inj, and whether it is at the bound, for the
  ŝ fit, the s = 0 fit and the profiled point at s_up. run_scan now refits the s_up profile itself, as upper_limit
  evaluates it: start θ_best, the row's attempt, s_fixed = s_95, and |χ²(s_up) − χ²_best − 2.71| ≤ 0.01 required. A
  limit reached with δγ_inj at the bound is flagged `limit_at_domain_bound` and carries that flag into every table
  and the P25 inputs.
- *Toys.* The committed driver's face test counts a one-sided bound as a face, so a toy fit with δγ_inj on 0 is counted
  in `n_face` / `face_fraction`. It is kept with its bounded statistic, as P2-R9 keeps face fits, and reported as
  "face or δγ_inj domain bound". A data fit with δγ_inj on 0 (the null, or a bb̄-NFW ŝ or s = 0 fit) would make the
  driver's global toys `not-computed`. If that happens, it is a stop and report.
- *Superseded for any result (kept recorded):* the scans of aee807cea and the check points checks-xs1d.json 6943c457…
  and checks-xs2d.json f288c4e5…. The nulls are refit under the bound. θ̂0 has δγ_inj 0.283 (xs1d) and 0.264 (xs2d),
  inside the domain, so the fit is expected to be unchanged. Then the scans (run_scans chain), then the 23 check
  points per set. No check point may have δγ_inj < 0 (stop otherwise).
- *Unchanged:* checks, r_acc, refinement (≤ 3 stages × ≤ 8 hypotheses per set), the stop and report beyond the cap,
  and the toy rule (913d728c8 as re-pointed by c0ee9bdd0). A mass that still needs a refinement beyond the cap is
  reported as **not computed** (a stated limit, escalation 100). The caps are not raised.
- *BIG (lane bigdm):* the same bound applies in BIG's P2-R10 fit path, for every hypothesis. Lane dm passes it on
  through resume.json `rules_for_other_lanes`.
- *Code (committed with tests, and its hash recorded here before any use):* `examples/pbar-dm-search/p2_slim_fit.py`.
  For the direct sets xs1d/xs2d the bound on delta_gamma_inj is (0, None). `on_face` ignores the domain bound, and a
  new `at_domain_bound` reports it. The null and scan records carry the flags and the s_up θ. The work runs in a new
  run worktree, crflux-p2-run-dm-4, at that commit. The lane tools slimdm_checkpoints.py (c940144a…) and
  slimdm_checkjudge.py (6e065f38…) take the bounds from `SlimFit.bounds` and are unchanged.

**Lane dm: escalation 100 code committed and recorded before any use (2026-12-04).**
- `examples/pbar-dm-search/p2_slim_fit.py` aa15a7007eb70505334db982ad57406b69702c558994b1a908c078a4dbae85c4 and
  `tests/skills/hep_statistics/test_p2_slim_fit.py` 5303d83f4cae2fe530dd3fa0d836329a6299a8f0cd943848e4e66e0d720280d0
  (commit 11559ecfe). It implements the rule of 61b0574de:
  - xs1d/xs2d bounds (0, None) on delta_gamma_inj; the other sources keep (None, None).
  - `on_face` skips the domain bound; `at_domain_bound` (≤ 1e-6), `outside_domain` (< 0 or > 1) and `domain_flags`.
  - The null records `domain`. Status is `outside-domain` → exit 1.
  - The scan row records `domain_s_hat`, `domain_s0`, `theta_s_up`, `chi2_s_up`, `domain_s_up` and
    `limit_at_domain_bound`.
  - The scan is `not-computed` on a profiled point outside the domain or an s_up refit off 2.71 by > 0.01.
  - 11/11 tests pass, 3 of them new. One new test runs a bounded driver fit: a χ² that pulls δγ_inj to −0.06 ends at
    0 and is flagged. A χ² minimum inside the domain is unchanged by the bound.
  - Driver (483a7f4f…) and p2_likelihood (b0ed74ce…) are unchanged.
- Run worktree `crflux-p2-run-dm-4` at 11559ecfe.
- Run chain `lanes/dm/slimdm/run_esc100.sh` 43ccd2efdde03a713aa628a0488a225a5056f999d6d8d8b758cc7f07c7818ed7:
  - the nulls first, stopping if either is not converged;
  - then the run_scans.sh chain: bb̄-NFW nominal; the 4 centre-only sets nominal; then the ratio-scaled scans;
  - outputs under `slimdm/esc100/`, 2 threads, sequential.
- The lane tools are unchanged and take the new bounds from `SlimFit.bounds`: slimdm_checkpoints.py c940144a… and
  slimdm_checkjudge.py 6e065f38…

**Lane bigdm: BIG scan path under escalation 100; tool hashes before use (2026-12-04).**
- *bigdm_fit.py 7ce4df9b… (was a416d589…):* (i) escalation 99: MAX_STAGES 8 per search (the per-set strict count stays
  in resume.json cap_ledger); (ii) escalation 100: δγ_inj ≥ 0 is a lower bound of the staged LM (new searches start
  with lo = 0; lm-next applies it to a state started before the rule and stops if the current point is below 0);
  (iii) new mode `linear-record`: the linear source model of the converged null (port of lane dm's slimdm_fit.py
  linear_record, the same p2-slimdm-linear/1 format, family BIG, r_acc whitening = sb-big1 coords.json's source
  block as in BIG's ‖z_S‖ test). Self-test ok. The c2 searches are unaffected (δγ_inj 0.167 / 0.149 / trial 0.175).
- *bigdm_scan.py a89ca68a… (new):* BIG's null record, scans and check points through lane dm's committed direct-set code
  p2_slim_fit.py (aa15a700…, 11559ecfe: the δγ_inj ≥ 0 bound, domain flags, s_up refit, limit_at_domain_bound), with
  nothing of it edited. It registers sets xs1b/xs2b (BIG linear record + fit-records/stage-a-BIG-<xs>), swaps in the
  BIG prior and F1C r16-BIG-6 block (driver family "BIG"), and the P2-R10 templates emulator/dm-big1d/templates.json
  (95b29a07…; ratio-scaled with its own 1D/2D factor). Lane dm's slimdm_checkpoints.py c940144a… and
  slimdm_checkjudge.py 6e065f38… run on the patched module (labels 'BIG <tag> check <name>'). So BIG and SLIM share
  one implementation of escalation 100, as the rule asks.
- *Run worktree:* crflux-p2-run-bigdm-3 at 11559ecfe (p2_slim_fit aa15a700…, p2_likelihood b0ed74ce… = the bigdm
  spec pin, p2_fit_driver 483a7f4f…).
- *Plan (xs1, null final):* linear-record from null/state-xs1-c2.json → bigdm_scan null --set xs1b (must reproduce
  the staged search's −2 ln L 440.536 at θ̂0) → scans as lane dm's chain (bb-nfw nominal and ratio-scaled, the 4
  centre sets both variants) → the 23 check points (none with δγ_inj < 0) → the check request.
- *bigdm_scan.py e9d885a7… (supersedes a89ca68a…, before any fit):* the first null call stopped at p2_slim_fit's
  SLIM-only check "a set's data files equal SLIM xs1's" (BIG's stage-A records differ from SLIM's only in the family
  fit-result files *.fit.json). The wrapper now sets that reference to BIG xs1 (so xs2b must equal BIG xs1 file by
  file; it does) and checks that BIG xs1's joint data equal SLIM xs1's in every numeric field (names, y, edges, sizes,
  C_data, widths, quantity, rigidity remainder: all identical). linear/linear-xs1.json a32cd64a… is written
  (bigdm_fit.py 7ce4df9b… linear-record on null/state-xs1-c2.json).

**Lane bigdm: approver notes on P2-r67 (Slurm 8165959, approved 8/8); seed uniqueness; tool hashes (2026-12-04).**
- *Note 1, seeds:* seed 20261215000 and its chunk seeds 2026182283645000–5 were already used by p2-sb-slim2y (P2-r43)
  (confirmed by the new check below). Provider-batch takes no seed, so P2-r67 is unaffected. From now on:
  - seed_check.py dc40f048… (lane dir): `free <seed>` and `manifest <manifest.json>`. It scans every manifest under
    out/*/campaigns and out/*/*/campaigns for top-level and chunk seeds. On p2-bigdm-xs2-st2 it reports unique; on
    p2-bigdm-xs2-s4 it reports the 7 collisions above.
  - freeze_bigdm.sh 7b9a1fe2… (was 9c7ab044…): after `plan` and before `freeze`, it runs `seed_check.py manifest`
    on the new manifest and stops on any collision. Nothing else changes.
  - Next lane seeds: 20261215117 + 100k (k = 1…9), each free as a top-level seed today. Chunk seeds are checked at
    each freeze.
- *Note 2, bigdm_fit.py 7ce4df9b…:* its hash was recorded in a37946b6b, before its first use (linear-record for
  xs1, after that commit). The P2-r67 freeze did not use bigdm_fit.py. The lane tools live in the lane directory
  under out/, not in git. Their hashes of record are the ones in this file, as for every earlier lane tool.
- *make_bigdm_1d.py b8154251… (was 6257f655…):* new mode `check <tag> <checks.json> … [xs2]`. It writes one run
  per check point on the p2-sb-big1 'BIG T centre' base (with the set-2 key for xs2). Labels are 'BIG <tag> check
  <name>' or 'BIG2 …'. It stops if a point has δγ_inj < 0 (escalation 100). The other modes are unchanged. It was
  dry-tested with output to TMPDIR only. This hash is recorded before any request is made with it.

**Lane bigdm: BIG × xs2 stage xs2-s4 collected and accepted, the c2 search converged; J recomputation 3 (st3)
request before its freeze (2026-12-04).**
- *P2-r67 (Slurm 8165959):* 6 of 6 ok at the first attempt, on hpa-wn26/31/33/34. ExcNodeList=hpa-wn30 was
  captured, and no step ran on hpa-wn30. Store emulator/bigdm-xs2/runs.json 1a352757… (54 runs). The old entries are
  unchanged, and the old store is kept as runs-d99a8449.json. Modulation check with `--add` (9 campaigns): PASS on 104
  runs, worst 0.0396 σ (modcheck-big-add-s4.json). Reservation removed.
- *lm-next (bigdm_fit.py 7ce4df9b…, δγ_inj ≥ 0 applied to the state):* xs2-s4 is accepted, 450.713 → 450.594
  (predicted 0.141). The next predicted decrease is 0.030 ≤ 0.1, so the c2 search has converged. θ̂0 has δγ_inj
  0.1748 and (φ, ν) = (0.8995, 0.5079).
- *‖z_S‖ of θ̂0 from the st2 centre ('BIG xs2-s3 trial'): 0.313 > 0.25.* P2-R10 therefore requires a J
  recomputation at θ̂0.
- *Cap ledger (escalation 99, strict):* with st3, xs2 uses 7 of 8 stages and 3 of 4 recomputations, which leaves one
  request. After st3 come spec c3 and the c3 search (no run if it converges with no stage), then the 1 % J stop
  st2 → st3. If the stop fails, or c3 needs a stage that needs another stencil, the 8-stage cap cannot be met: there
  is then no BIG × xs2 DM result, stated as such.
- *Request P2-r68 `p2-bigdm-xs2-st3` (10 runs, 20 worst, seed 20261215117, free by seed_check.py):*
  make_bigdm_1d.py b8154251… `stencil xs2-st3 null/points-xs2-xs2-s4.json … xs2` (the accepted trial). It is the
  p2-sb-big1 'BIG T e<k>±' route-M stencil at θ̂0 with the set-2 key. requests_sha256 6f1c38d5…, offline check 0
  problems. freeze_bigdm.sh 7b9a1fe2… (with seed check) on crflux-p2-run-bigdm-1 at 23663342b, exclude_nodes
  hpa-wn30, --partition-nodes. Reserved 20.

**Lane bigdm: BIG × xs2 J recomputation 3 (st3) collected; the 1 % J stop between st2 and st3 PASSES; BIG × xs2 null
final (2026-12-04).**
- *P2-r68 (Slurm 8166893):* 10 of 10 ok at the first attempt, on hpa-wn25/26/32/33/34. ExcNodeList=hpa-wn30 was
  captured, and no step ran on hpa-wn30. Store emulator/bigdm-xs2/runs.json 540d3507… (64 runs). The old entries are
  unchanged, and the old store is kept as runs-1a352757.json. Modulation check with `--add` (10 campaigns): PASS on
  114 runs, worst 0.0396 σ (modcheck-big-add-st3.json). Reservation removed.
- *Spec c3:* null/spec-xs2-c3.json 49ae8342… (make_bigdm_spec.py 400c0d60…). The stencil is 'BIG xs2-st3', centred
  on 'BIG xs2-s4 trial', with j_fit_side (0.8995, 0.5079).
  - lm-start and lm-next (bigdm_fit.py 7ce4df9b…) converged with no stage: −2 ln L 451.606 with st3's J (450.594
    with st2's), predicted decrease 0.045.
  - θ̂0 is therefore the st3 centre (‖z_S‖ = 0), with δγ_inj 0.1748, inside the domain.
  - State null/state-xs2-c3.json 118b69bc….
- *1 % J stop between st2 and st3 (jstop_bigdm.py ab2470d5…, null/jstop-xs2-st2-st3.json 5c2f4586…):* PASS.
  - Case (A), the stencil part with both stencils at c3's (φ, ν), worst column: 0.0051 (J_x) and 0.0050 (J_z).
    Every column is below 0.01.
  - Case (B), information only, adds the (φ, ν) change: 0.011 (J_x) and 0.016 (J_z).
  - The stencil part has fallen from 0.018 (st1 → st2) to 0.005 (st2 → st3).
- *Result:* the BIG × xs2 null is final. Cap ledger (escalation 99, strict): 7 of 8 stages and 3 of 4 recomputations
  were used, so no further null request is needed. BIG × xs2 goes on to its scans and 23 checks, as xs1 does.
- *Linear model and the null in the shared code (bigdm_scan.py e9d885a7…):*
  - linear/linear-xs2.json a0e96c00… (bigdm_fit.py linear-record on c3).
  - linear/null-xs2b.json: converged, χ² 451.559 (the staged search had 451.606), ‖z_S‖ 0.250 from θ̂0,
    δγ_inj 0.149, no face.
  - p̄/p GOF p = 5.1e-6, so the result carries the "conditional" label (P2-R9).
- *BIG × xs1 null in the shared code (bigdm_scan.py e9d885a7…, linear/linear-xs1.json a32cd64a…):*
  - linear/null-xs1b.json 34e974dd…: χ² 440.475 (the staged search had 440.536), ‖z_S‖ 0.263 from θ̂0,
    δγ_inj 0.171.
  - p̄/p GOF p = 2.7e-5, "conditional".
  - bb̄-NFW nominal scan: done. Best mass 200 GeV, local Z 2.45. No limit at the δγ_inj bound (lowest s_up
    δγ_inj 0.021 at 2 TeV). No face, no s_up refit problem.

**Lane bigdm: BIG × xs1 scans (nominal, δγ_inj ≥ 0) and the 23 check points; check request P2-r69 before its freeze
(2026-12-04).**
- *Scans (bigdm_scan.py e9d885a7…, scans/run_scans_xs1b.sh 7fae9f00…, null linear/null-xs1b.json):* all 5
  nominal sets are done.
  - bb̄-NFW and bb̄-Einasto: best mass 200 GeV, local Z 2.45.
  - W⁺W⁻-NFW: 160 GeV, Z 2.55.
  - CosmiXs bb̄-NFW: 200 GeV, Z 2.38.
  - bb̄-NFW r_core 0.5: 200 GeV, Z 2.45.
  - No face, no mass outside the domain, no s_up refit problem.
  - No limit is at the δγ_inj bound: the lowest δγ_inj at s_up is 0.021 (bb̄-NFW 2 TeV).
  - All carry the "conditional" label (null p̄/p GOF p = 2.7e-5).
  - The ratio-scaled variants are running.
- *Check points (lane dm slimdm_checkpoints.py c940144a… through bigdm_scan.py):* checks/checks-xs1b.json
  2fe68459…, with 0 problems.
  - 23 hypotheses: s_up at the 13 bb̄-NFW masses, plus ŝ and s_up at m̂ for each of the 5 sets.
  - They give 22 distinct points: bb̄-NFW and bb̄-Einasto s_up at 200 GeV coincide, and the shared point is listed
    once.
  - No point equals θ̂0.
  - Every point has δγ_inj ≥ 0.021, inside the domain. ‖z_S‖ from θ̂0 ranges from 0.29 to 2.55 (W⁺W⁻ s_up).
- *Request P2-r69 `p2-bigdm-xs1-chk1` (22 runs, 44 worst, seed 20261215217, free):*
  - Generated by make_bigdm_1d.py b8154251… `check chk1 checks/checks-xs1b.json …`.
  - The runs sit on the p2-sb-big1 'BIG T centre' base, labelled 'BIG chk1 check <name>'.
  - requests_sha256 92747ad5…, offline check 0 problems.
  - Frozen with freeze_bigdm.sh 7b9a1fe2… on crflux-p2-run-bigdm-1 at 23663342b (exclude_nodes hpa-wn30,
    --partition-nodes). Reserved 44.
  - Not counted in the null cap. P2-R10's run count for checks is 23 per set, and this request is 22.

**Lane dm: escalation 100, SLIM direct-run nulls, scans and check points rerun under δγ_inj ≥ 0; check requests
P2-r70 / P2-r71 before their freeze (2026-12-04).**
- *Run:* run_esc100.sh 43ccd2ef… on run-dm-4 (11559ecfe), 2 threads. Records are under `lanes/dm/slimdm/esc100/`.
- *Nulls:* null-xs1d.json 4ca5f766…, null-xs2d.json 18821697…: converged, the same covariance hash as be3e1cc1a, and
  χ² 546.110 / 551.625, within 2e-7 of the unbounded nulls. Max |Δθ| is 5e-4, a flat direction. δγ_inj is 0.283 /
  0.264, not at the bound.
- *Scans (nominal):* every scan is `done`: no data fit on a face, no point outside the domain, no s_up refit off
  2.71, no restart cap. Best mass and q0 are unchanged: bb̄-NFW 240 GeV with q0 9.43 / 10.04; bb̄-Einasto 240, 9.44 /
  10.05; W⁺W⁻ 280 / 240, 12.11 / 13.18; CosmiXs 200, 8.11 / 9.23; core 0.5 300 / 200, 8.30 / 8.87.
  - **Limits flagged `limit_at_domain_bound`:** bb̄-NFW 15/53 (xs1d, 1.1–10 TeV) and 14/53 (xs2d, 1.2–10 TeV);
    Einasto 15 / 14; W⁺W⁻ 17 / 3; CosmiXs 5 / 4; core 4 / 4.
  - The bb̄-NFW s_95 moves by −1.9 %…0 (xs1d) and −0.4 %…+0.01 % (xs2d).
  - Every ŝ and s = 0 fit has δγ_inj ≥ 0.083. No data fit is at the bound, so the toys' data precondition holds.
  - Records: xs1d bb-nfw 1d51e45a…, einasto b10b96d1…, WW 1f7eb293…, cosmixs 37522b37…, core 4a58a4e9…; xs2d
    4527d46c…, 31bccf8e…, 822a01ab…, f16a7d63…, ff433f40…. The ratio-scaled scans follow in the same chain.
- *Check points* (slimdm_checkpoints.py c940144a…): `esc100/checks-xs1d.json` cd651a5b…, `checks-xs2d.json` e5376e90….
  - Each set has 23 distinct points, problems [].
  - Every point has δγ_inj ≥ 0: 4 per set are on the bound, at s_up of bb̄-NFW 2, 3, 5 and 10 TeV (≤ 1e-7). None is
    outside the domain and none is on a φ/ν face.
  - Max ‖z_S‖ from θ̂0 is 3.71 (xs1d) and 3.58 (xs2d). They supersede 6943c457 / f288c4e5.
- *Requests (make_slimdm_1d.py 739acaa5… check, run12 registry, offline check 0 problems):*
  - **P2-r70-dm-p2-slimdm-xs1-chk1:** 23 items, requests_sha256 c44b715b…, seed 20261217600 (k = 6).
  - **P2-r71-dm-p2-slimdm-xs2-chk1:** 23 items, requests_sha256 6592f6fc…, seed 20261217700 (k = 7).
  - Freeze with freeze_dm_rc.sh df2f7377… on crflux-p2-run12: base p2-bg-design-1, exclude_nodes ["hpa-wn30"],
    `--partition-nodes`, no pilot (exclude_nodes proven by P2-r50/r52).
  - Labels are `SLIMD<n> chk1 check <name>`. Judgement: slimdm_checkjudge.py 6e065f38…, then r_acc, then the
    refinement list (≤ 8 hypotheses × 3 stages per set; beyond that, not computed, as escalation 100 states).
- *Budget:* reserved 23 expected / 46 worst per set (reserved.json). Inside escalation 98's line of 42 expected /
  214 worst per set: the lane has used 38 runs across both sets.

**Lane dm: P2-r70 / P2-r71 frozen; a seed slip in the first xs2 freeze, caught before sending (2026-12-04).**
- The freeze loop used the shell substitution `${n/1/6}`, which gave xs2 the seed 20261217200 instead of the
  20261217700 that dff26e260 fixes. 20261217200 is P2-r61's (p2-slimdm-xs1-s2) seed.
- Found by comparing the manifest seeds before anything was sent. That freeze was never sent, approved or submitted.
- After inspection I deleted its files by exact path: the campaign's bundle e18d4df1…, manifest, spec, runner and
  state, the empty dirs, and batch/p2-slimdm-xs2-chk1{,-check,-freeze,-offline,-plan,-verify}.json plus the .err files.
  requests.json was kept. Then I refroze it with seed 20261217700.
- P2-r70 (xs1): config 92caa1f6…, bundle 04dbcd44…, manifest 07738b9d…, seed 20261217600.
- P2-r71 (xs2): config 0b48571d…, bundle e8d26a0d…, manifest 937f37b9…, seed 20261217700.
- Both: verify identical, check-config ok, crflux-p2-run12 f2f97fa31, exclude_nodes ["hpa-wn30"], --partition-nodes.
  Sent to main.
- *Budget (orchestrator: status.json runs_used 1729):* 1729 + all reservations (136 worst, including these 92) = 1865,
  inside the 5000 cap with the remaining projection.

**Lane dm: global toys xs1d/xs2d (escalation 97; 913d728c8 as re-pointed by c0ee9bdd0; δγ_inj ≥ 0 bound of
61b0574de): timing, limits and freeze tool, recorded before any freeze (2026-12-04).**
- *Inputs:* the nulls esc100/null-xs1d.json 4ca5f766… and null-xs2d.json 18821697…, and the bb̄-NFW nominal scans
  esc100/scans/scan-xs1d-bb-nfw-nominal.json 1d51e45a… and scan-xs2d-… 4527d46c…. All are `converged` / `done`; no
  data fit is on a face or at the δγ_inj bound, so the precondition holds. Toy seeds 2026120521 / 2026120522, N 7500.
- *Timing (login node, 1 thread, loaded, run-dm-4 11559ecfe; each toy a separate 1-toy block, setup included):*
  - xs1d: 44.0, 39.4, 43.3 s; xs2d: 39.8, 39.9, 47.6 s.
  - Time limit 2 × 100 × slowest: 8800 s (xs1d) and 9520 s (xs2d), so **03:00:00** for both.
  - Core-hour limit 2 × 75 × 3 = **450 per set**. The expected use is about 75 × 70 min ≈ 90 core-h per set,
    within escalation 97's estimate of about 230 for both.
  - Pilot c0000 on edr2-al9_moderate_serial at 03:00:00 (the limit is above 01:00:00), throttle 1.
  - A 3-toy block (toys 0–2, xs1d) ran end to end: status done, no failure, no face.
- *Run worktree:* crflux-p2-run-dm-4 at 11559ecfe (Gate-F ancestor). Site file copied from run12 (8e42eb7b…),
  check-site ok.
- *Freeze tool* `lanes/dm/freeze_dm_toys.sh` 5db017ffebb87e01687db1f534b94caa4bb5261fa2dca1287df0f6fe8d67c832:
  - tool kind `crflux_job.py tool examples/pbar-dm-search/p2_slim_fit.py toys`, with the null and scan by absolute
    path and sha256, the set's toy seed, N 7500, --start/--stop of the chunk, `--block-out CRFLUX_WORK/block.json`;
  - 7500 items, chunk 100 (75 chunks); base p2-bg-design-1 with 1 CPU / 2000 MB / the time limit, moderate_serial,
    max_attempts 2, exclude_nodes ["hpa-wn30"], throttle 75, limits 150 jobs / 450 core-h / 0 resets;
  - a pilot config at throttle 1;
  - the integration batch tool, every command with `--partition-nodes`;
  - it checks the preconditions above before the plan.
- *Campaigns:* p2-slimdm-xs1-toys (manifest seed 20261217800, k = 8) and p2-slimdm-xs2-toys (20261217900, k = 9).
  The pilot is c0000 (toys 0–99) of each; the full part c0001–c0074 follows after the pilot passes the 913d728c8
  condition (ok/done, 100 toy records, preconditions met, ExcNodeList=hpa-wn30 and no sacct step on hpa-wn30). Toy
  jobs are not provider runs (escalation 97), so no run reservation.
- *Escalation 100 in the toys:* a toy fit with δγ_inj on 0 counts in `n_face`, kept with its bounded statistic, and is
  reported as "face or δγ_inj domain bound".

**Lane dm: the global-toy freeze is refused by the bundle check; the tool command needs a code change (2026-12-04).**
- `freeze_dm_toys.sh` 5db017ff… stopped at the pilot freeze. The preconditions passed and the plan was written
  (75 chunks), but freeze returned `bundle.path_outside`. The bundle admits as command words only flags, numbers,
  placeholders, bare words (no `/` or `.`) and absolute paths to bundled worker files. The toy command's
  `--null`/`--scan` (lane paths), `--crflux-out` and `--block-out CRFLUX_WORK/block.json` cannot be named, and the job
  environment has no CRFLUX_OUT (base env plus the site variables).
- Nothing was frozen, sent or submitted. I deleted the plan-only campaign dirs `campaigns/p2-slimdm-xs{1,2}-toys`
  and their batch/*.json and .err files by exact path, after inspection: no bundle, empty state. Request ids P2-r72
  and P2-r73 stay with these toy campaigns.
- *Next (code before any toy freeze):* `p2_slim_fit.py toys` reads its pinned inputs from the campaign folder, the way
  provider-batch finds requests.json:
  - `<campaign>/toy-inputs/null.json` and `scan.json`, by --null-sha256/--scan-sha256;
  - CRFLUX_OUT is the campaign's parents[2];
  - the block goes only to stdout (the tool kind keeps it).
  It is committed with tests, its hash recorded here, a new run worktree is made at that commit, and the freeze tool
  is revised and its hash recorded.
- *Correction to 2acc17cc8 (approver, P2-r69 approved, Slurm 8168806):*
  - **Shared check point.** The point shared by two of the 23 hypotheses is bb̄-NFW s_up at 200 GeV. It enters
    once from the 13-mass grid and once as the bb̄-NFW best-mass s_up. checks-xs1b.json lists it as
    'bb-nfw-M200-sup' with two bb-nfw s_up entries. Einasto s_up at 200 GeV ('bb-einasto-M200-sup') is its own
    point. The text above and the request message to the orchestrator wrongly said that bb̄-NFW and Einasto
    coincide. The count stays 23 hypotheses on 22 runs.
  - **Wrapper hash.** scans/run_scans_xs1b.sh 7fae9f00… was recorded after its use: for xs1b from 04:32Z, and for
    xs2b, the same script with the argument xs2b, from 05:09Z. It calls only bigdm_scan.py e9d885a7… (recorded
    before use) with p2_slim_fit's scan sub-command. From now on every wrapper script's hash is recorded here before
    it is run.

**Lane dm: seed check added to the lane's freeze tools (approver note on P2-r70/r71, after the xs2 seed slip of
2d40e9944), recorded before any further freeze (2026-12-04).** P2-r70/P2-r71 are approved (8/8) and submitted; the
Slurm ids are in approvals.md and in submit-p2-slimdm-xs{1,2}-chk1.json. P2+R2 used: 1797.
- Both lane-dm freeze tools now call lane bigdm's `seed_check.py`
  dc40f0483aefd0b4707b4e06cd908a8d8947fff60e0c4a757bd6b873f83d726a, unchanged and run in place:
  - `free <seed>` before the plan, so a used campaign seed stops the freeze before any campaign files are written;
  - `manifest <manifest>` after the plan and before any freeze: neither the top-level seed nor any chunk seed may
    occur in another manifest under $CRFLUX_OUT. On a collision nothing is frozen.
- `lanes/dm/freeze_dm_rc.sh` 37d420988cb4ab8da25b4943c700b6d98592f171af13f6b6a6f2524cce249f76 (replaces df2f7377).
- `lanes/dm/freeze_dm_toys.sh` 50917216685bf72bb9409c5aacdf771e27c1bfd53a078bdab84294b26f266051 (replaces 5db017ff).
  Its toy command still needs the code change of 6b52c51f5 before any toy freeze.
- *Check of the check:*
  - `free 20261217200` gives a collision with p2-slimdm-xs1-s2, so the slip would have stopped.
  - `free 20261217800` and `free 20261217900` (the toy seeds of P2-r72/73) are unique.
  - The `manifest` check on P2-r70's and P2-r71's manifests is unique (24 seeds each).

**Lane bigdm: BIG × xs1 checks judged: 5 of 23 pass, r_acc 1.04, 163 refinements needed against the cap of 8 per set.
STOP and report for xs1 (P2-R10, escalation 100). BIG × xs2 scans and check request P2-r74 before its freeze
(2026-12-04).**
- *P2-r69 (Slurm 8168806):* 22 of 22 ok at the first attempt, on hpa-wn25/26/28/29/31/32/34. ExcNodeList=hpa-wn30
  was captured, and no step ran on hpa-wn30. Store emulator/bigdm-xs1/runs.json fe0f5454… (70 runs). The old
  entries are unchanged, and the old store is kept as runs-cf6a05c7.json. Modulation check with `--add` (11
  campaigns): PASS on 136 runs, worst 0.0396 σ. Reservation removed.
- *Check judge (lane dm slimdm_checkjudge.py 6e065f38… through bigdm_scan.py e9d885a7…):* checks/checkjudge-xs1b.json
  b9cf08db…. Verdict NEEDS-ACTION: 5 of 23 pass, r_acc = 1.044.
  - Passing checks (‖z_S‖ ≤ 1.04): bb̄-NFW s_up at 10, 20, 30, 50 and 500 GeV, with |Δχ²| ≤ 0.011 and ≤ 0.012 σ.
  - Best-mass ŝ (‖z_S‖ 1.09–1.56): |Δχ²| 0.11–0.13 and up to 0.32 σ (He, p), just outside the 0.1 / 0.1 σ
    criteria.
  - Best-mass s_up (‖z_S‖ 1.87–2.55): Δχ² 0.12–0.18 and up to 0.66 σ.
  - bb̄-NFW s_up at 1–10 TeV (‖z_S‖ 1.27–1.43, δγ_inj 0.021–0.055 at s_up): Δχ² 2.9–4.0 and up to 0.91 σ (p).
    The linear model fails badly where the profile drives δγ_inj toward the domain bound.
  - bb̄-NFW s_up at 100 and 300 GeV: Δχ² 0.04 and 0.16, up to 0.19 σ.
- *Consequence under P2-R10:* 163 hypothesis entries need refinement: 22 because a check failed, the rest because
  the profiled point lies beyond r_acc. The cap is 8 hypotheses × 3 stages per set. Without refinement, the usable
  masses are:
  - bb̄-NFW: 11 of 53 (10–50 and 450–600 GeV);
  - Einasto: 10 of 53;
  - W⁺W⁻: 0 of 43;
  - CosmiXs: 4 of 13;
  - r_core 0.5: 5 of 13.
  Under the caps, at least 155 entries would be "not computed" (escalation 100), and the P2-R8 global significance
  over the 53 bb̄-NFW masses cannot be formed for BIG × xs1. Which 8 hypotheses to refine, or whether to change the
  refinement method, is a choice with physics consequences. P2-R10: "If more is needed: stop, report to the
  maintainer, and send no further runs for that set." **STOP for xs1:** no refinement is requested, and the case
  goes to the orchestrator.
- *BIG × xs2 nominal scans (bigdm_scan.py e9d885a7…, null linear/null-xs2b.json):* all 5 sets done.
  - bb̄-NFW and Einasto: best mass 160 GeV, local Z 2.82.
  - W⁺W⁻: 150 GeV, Z 3.16 (local only; not part of the global trials set).
  - CosmiXs: 200 GeV, Z 2.66.
  - r_core 0.5: 200 GeV, Z 2.75.
  - No face, no limit at the bound (lowest s_up δγ_inj 0.023), no s_up refit problem.
  - "Conditional" label (null p̄/p GOF p = 5.1e-6).
- *Check points:* checks/checks-xs2b.json 117e71fe…, 23 distinct points, all with δγ_inj ≥ 0.023, ‖z_S‖ up to 2.90.
- *Request P2-r74 `p2-bigdm-xs2-chk1` (23 runs, 46 worst, seed 20261215317, free):*
  - Generated by make_bigdm_1d.py b8154251… `check chk1 checks/checks-xs2b.json … xs2`, labelled 'BIG2 chk1
    check <name>'.
  - requests_sha256 8860227d…, offline check 0 problems.
  - Frozen with freeze_bigdm.sh 7b9a1fe2…. Reserved 46.
  - Why now: xs2's r_acc is needed under every option for the xs1 stop (P2-R10 budgets 23 checks per set), and it
    sends no refinement.

**Lane bigdm: rule P2-R10 addendum "anchors" (escalation 101, maintainer 2026-12-04: "Re-linearise at anchors"). The
common anchor rule for BIG and SLIM; lane dm writes SLIM's application. Committed before any anchor tool, anchor
choice or anchor run (CP1 notice: a method change after a result, by the maintainer).**
- *Why:* BIG × xs1's checks (P2-r69, checkjudge-xs1b.json b9cf08db…, eea4107cd) pass 5 of 23, r_acc 1.04, and
  163 hypothesis entries would need refinement against the cap of 8 × 3. Escalation 101 replaces per-hypothesis
  refinement, for the hypotheses the base linear model does not cover, by a few shared re-linearisations ("anchors").
- *Unchanged:* everything in P2-R10 and its addenda (escalations 98–100) not named here. That includes the P2-R9
  likelihood with the null's C (C_data + J Σ_T Jᵀ + C_xs, route-M J and the C_xs background b of the null record,
  held), the ν pseudo-row, the bounds and δγ_inj ≥ 0 (escalation 100), the templates, the 2.71 limits, the
  interpretation rules and the check pass criterion.
- *Terms:*
  - *Base model (anchor 0):* the null's linear source model (linear/linear-<xs>.json), centre θ_0 = its theta0, and
    r_acc_0 from the set's base checks (P2-R10 'Checks').
  - *z_S:* the base record's source_whitening applied to (θ_S − θ_0). Every distance below is ‖Δz_S‖ in this one
    whitening, for every anchor.
  - *Hypothesis point:* the profiled source point of a hypothesis (template set × variant × mass) at ŝ (the scan's
    theta_best) or at s_up (the scan's theta_s_up). Both variants and all 5 template sets count.
- *1. Points that need an anchor (U), per set:* the hypothesis points of the base-model scans (5 template sets ×
  {nominal, ratio-scaled}) with ‖z_S‖ > r_acc_0 (relative tolerance 1e-6), plus the points whose own base check
  failed. Only the base checks enter, and only through this set.
- *2. Anchor choice (geometry only, fixed before any anchor run):* greedy clustering of U in z_S with the planning
  radius ρ = 0.75.
  - Each step takes the remaining U point with the most remaining U points within ρ (ties: smaller ‖z_S‖, then the
    order of (templates, variant, mass, kind)).
  - Its cluster is those points. The anchor is the cluster's centroid in z_S, mapped back to θ_S. As a convex
    combination of profiled points, it satisfies δγ_inj ≥ 0 (asserted).
  - The steps stop when U is empty or the next cluster has fewer than N_min = 10 points. Points left over are
    residual (item 7).
  - **K_max = 6 anchors per set.** If the procedure returns more than 6 clusters of ≥ 10 points: stop and report
    before any anchor run.
  - The tool, its input hashes and its output (anchors-<set>.json) are recorded here before the stencil request is
    frozen. No anchor is moved, added or dropped after a run.
  - Basis of ρ (stated): the base checks reached 0.22–0.32 σ at the best-mass ŝ points (‖z_S‖ 1.1–1.6) and 0.9 σ at
    the 1–10 TeV s_up points (1.3). A quadratic error growth puts 0.1 σ at about 0.4–0.9 from a centre. ρ = 0.75 is
    the smallest of {0.5, 0.6, 0.75, 1.0} for which BIG × xs1's U needs ≤ 6 anchors. These radii were scanned on the
    geometry of U, with no anchor check outcome. The anchors' actual reach is set by their checks (item 4), not by ρ.
- *3. Anchor source stencil (one request per set, all its anchors):* per anchor, the centre run and its 5 forward
  source steps (stage A's steps, as a P2-R10 stage), 6 runs. BIG uses the p2-sb-big1 'BIG T centre' base item (plus
  the set-2 key for xs2). The anchor model is ln y(θ) = ln y(θ_a) + J_S,a (θ − θ_a), with each run's own f₃. Every
  other piece of the likelihood is the null record's (held, as above).
- *4. Anchor checks (one request per set, after the anchored profiles):*
  - Every hypothesis is profiled under each anchor model a: its ŝ fit and its s_up profile, with P2-R10's own
    procedure.
  - a's candidates: for each point of U, its version profiled under model a, if its nearest anchor centre (anchors
    0…K, measured at that version) is a.
  - a's checks are the candidates at the distance ranks 0, 1/3, 2/3 and 1 (nearest rank, distinct points); with
    fewer than 4 candidates, all of them. At most 4 per anchor.
  - Each check is one direct 1D run, judged by P2-R10's unchanged criterion: ≤ 0.1 σ_data in every judged p̄/p, p and
    He bin, and |χ²_direct − χ²_a| ≤ 0.1, both with the null's C. The same tool code as the base checks is used,
    with model a in place of the base.
  - r_acc_a is the largest distance from θ_a among a's passed checks (P2-R10's definition).
  - **Stop and report** if a's rank-0 check (its nearest, its own centre's) fails.
- *5. Use (per hypothesis point, nearest covering anchor):*
  - Anchor a covers a point p if ‖z_S(p_a) − z_S(θ_a)‖ ≤ r_acc_a, where p_a is the point as profiled under model a,
    and p's own check under a did not fail. Anchor 0 covers per P2-R10.
  - The ŝ point and the s_up point each use the nearest covering anchor, by distance to the anchor centre.
  - q0 = χ²_null (the null record, at θ̂0) − χ²(ŝ) under the ŝ point's anchor.
  - s_up solves χ²_a(s) − χ²(ŝ) = 2.71, s > ŝ, on the profile of the s_up point's anchor a. Each covering
    model is within 0.1 of the direct χ² at its point, so q0 and the 2.71 level carry at most 0.2 from this mixing
    (stated).
  - A hypothesis is computed only if both its points are covered. Otherwise it is **not computed** (a stated limit,
    as escalation 100). Nothing is extrapolated or bounded.
- *6. Global significance (P2-R8):* formed only if every one of the 53 bb̄-NFW nominal ŝ points is covered. Otherwise
  there is none, and this is stated. The toys are P2-R10's (linear model at θ̂0, the fraction of toy fits beyond
  r_acc_0 reported). Applying anchors inside the toys is not part of this rule (stated; see escalation 97 for the
  toy design).
- *7. Residual hypotheses* (uncovered after item 5, and those only in item 2's residual) fall under P2-R10's
  refinement cap, unchanged (8 hypotheses × 3 stages per set):
  - if there are ≤ 8, each is refined;
  - if there are more than 8, none is refined, and all are reported as not computed (no choice among them).
- *8. Run counts per set:* K anchors × 6 stencil runs + ≤ 4 checks per anchor.
  - Expected: K = 4–6, so 40–60 runs.
  - **Worst case: 60 runs** (K_max = 6), 120 attempts reserved at max_attempts 2.
  - The residual refinements stay within P2-R10's existing 8 × 18.
  - If a request would exceed 60 runs for a set: stop and report.
- *9. Order per set:*
  1. anchor choice (record);
  2. stencil request;
  3. anchor linear records and anchored profiles;
  4. check choice (record);
  5. check request;
  6. judgement;
  7. final scans and limits.
  For xs2, P2-r74 is judged with the base model first. Its U then comes from that judgement.
- *SLIM (lane dm):* the same items 1–2 and 4–8 with the same ρ, N_min, K_max, the check ranks and the stop conditions;
  item 3 per SLIM's own stage definition (escalation 98). Lane dm writes SLIM's application before any SLIM anchor run.
- *Process record (this commit, before use):* scans/run_scans_xs2b_rest.sh 3d27b97d… re-runs only the 4 BIG × xs2
  ratio-scaled scans that the r7 chain did not finish (einasto, W⁺W⁻, CosmiXs, r_core 0.5; bigdm_scan.py e9d885a7…
  on run-bigdm-3 11559ecfe). The r7 chain stopped when its session ended. bb̄-NFW ratio-scaled had finished (rc 0)
  and is not re-run. The xs1 chain is complete (ALLDONE).

**Lane bigdm: anchor tools recorded before use (P2-R10 addendum 'anchors', b9a342cca; 2026-12-04).**
- bigdm_anchor.py 964f8913… `choose`: items 1–2 of the rule, exactly. The inputs are the base linear record, the base
  checkjudge and the set's 10 base scans. It writes anchors-<set>.json (U with reasons, the greedy clusters, the anchor
  points, the residual, the input hashes) and exits 4 (STOP) if K > 6.
- make_bigdm_1d.py de5b8845… (was b8154251…): adds the `anchor` mode only (item 3). It builds 6 items per anchor,
  centre plus the 5 forward source steps, exactly as `stage` does; labels '<P> <tag> <anchor> centre|forward
  <param>'. The other modes are byte-identical.

**Lane bigdm: BIG × xs1 anchor choice (P2-R10 addendum 'anchors', items 1–2), recorded before the stencil request is
frozen; request P2-r75 `p2-bigdm-xs1-anc1` (2026-12-04).**
- *Choice:* bigdm_anchor.py 964f8913… `choose` gives anchors/anchors-xs1b.json d9ae309c…, verdict ok.
  - Inputs: linear/linear-xs1.json, checks/checkjudge-xs1b.json b9cf08db… (r_acc_0 1.0436) and the 10 BIG × xs1
    scans (5 template sets × nominal/ratio-scaled, all done, all on null-xs1b 34e974dd…).
  - Of 700 hypothesis points, U has 348. All 348 lie beyond r_acc_0. The 17 points with a failed base check are
    among them.
  - **K = 6 anchors (K_max 6).** n = points in the cluster; maxd = largest member distance from the centroid.

    | anchor | n | ‖z_S‖ | maxd | δγ_inj | what it holds |
    |---|---|---|---|---|---|
    | a1 | 152 | 1.24 | 0.83 | 0.044 | heavy-mass s_up of all 5 sets |
    | a2 | 90 | 1.56 | 0.82 | 0.269 | best-mass ŝ and mid-mass s_up |
    | a3 | 50 | 1.34 | 0.78 | 0.250 | 200–500 GeV s_up |
    | a4 | 21 | 2.05 | 0.77 | 0.334 | best-mass s_up |
    | a5 | 14 | 1.17 | 0.19 | 0.197 | 50–70 GeV s_up |
    | a6 | 10 | 2.52 | 0.62 | 0.328 | W⁺W⁻ 120–140 GeV s_up |

  - Residual (item 7): 11 points, 9 W⁺W⁻ s_up (150–450 GeV) and the CosmiXs 200 GeV ŝ (both variants). They stay
    "not computed" unless an anchor's r_acc covers them (item 5).
  - Nothing of the choice depends on an anchor run. No anchor will be moved, added or dropped.
- *P2-r75 `p2-bigdm-xs1-anc1`:* make_bigdm_1d.py de5b8845… `anchor anc1 anchors/anchors-xs1b.json …`.
  - 36 items ('BIG anc1 a<k> centre|forward <param>'), requests_sha256 94a1eae7…, offline check 0 problems.
  - Seed 20261215417; seed_check runs inside freeze_bigdm.sh 7b9a1fe2….
  - Reserved 72 worst (36 expected). Item 8's worst case for xs1 is 60 runs: 36 here, ≤ 24 for the checks.

**Lane dm: toy code for the bundle path rule, run worktree crflux-p2-run-dm-5, revised toy freeze tool; check runs
P2-r70/P2-r71 collected (2026-12-04, dm-r10).**
- *Code* ead40fba4: `p2_slim_fit.py toys --from-campaign` (examples/pbar-dm-search/p2_slim_fit.py
  defc60ef870fc88046d43d39b148c8ffd1bdc954841d827c7e989ceee5bf15e2; test_p2_slim_fit.py 824e48a7…, 13/13; driver
  tests unchanged and passing). The campaign folder is the ancestor of the job's working directory that holds
  outputs/ and manifest.json, and must be <out>/p2/campaigns/<name>. The inputs are <campaign>/toy-inputs/null.json
  and scan.json, each checked against --null-sha256/--scan-sha256. CRFLUX_OUT is set to the campaign's parents[2].
  The block goes to stdout only; --null, --scan, --crflux-out and --block-out are refused with --from-campaign. The
  path mode is unchanged.
- *Equivalence (scratch tree, not a campaign):* toys 0–1 of xs1d (esc100 null 4ca5f766…, scan 1d51e45a…, seed
  2026120521, N 7500) give the same block in both modes, apart from wall_s and provenance.
- *Run worktree* crflux-p2-run-dm-5 at ead40fba4 (Gate-F ancestor, clean). Site file copied from run-dm-4
  (8e42eb7b…), check-site ok.
- *Freeze tool* `lanes/dm/freeze_dm_toys.sh` 938884f9354dafc2c73476929fafdf08494faddc4d17c1330c788be585780a09
  replaces 50917216. Changes: the command is `… p2_slim_fit.py toys --from-campaign --null-sha256 H --scan-sha256 H
  --seed S --n-planned 7500 --start {start} --stop {stop} --out {out}` (no data path); the run worktree must contain
  ead40fba4; after the plan and seed check, and before any freeze, the null and scan are copied read-only into
  <campaign>/toy-inputs and their sha256 checked. The bundle does not cover toy-inputs, and the job reads them only
  after the sha256 check. Everything else is as 50917216 (seed_check, limits, pilot, exclude_nodes,
  --partition-nodes).
- *P2-r70 (Slurm 8168875) and P2-r71 (Slurm 8168900):* 23/23 + 23/23 COMPLETED at the first attempt, on hpa-wn27/28/
  29/31/33/34. The jobs carry `--exclude=hpa-wn30` (job.sbatch), and sacct shows no step on hpa-wn30. ExcNodeList was
  not captured, because the jobs had left the queue before this resumption. Batch status (integration tool,
  --partition-nodes) complete, all chunks done.
  - Stores (slimdm_runs.py merge, s1/s2/st1/chk1): emulator/slimdm-xs1/runs.json fc3ff4d8… and slimdm-xs2 e9917ef7…,
    51 runs each, no problems. The pre-chk1 copies runs-pre-chk1.json are 2a0e3578… / 59397e55….
  - Modulation check (check_modulation_slimdm.py 0798dacd…, run-dm-4, `--add` with all 8 campaigns):
    slimdm/modcheck-slimdm-add-chk1.json 10c855a9… **PASS**, 104 runs, worst 0.0492 σ unchanged; worst chk1 run
    0.0454 σ.
  - Reservations removed (46 + 46).

**Lane bigdm: P2-r75 frozen; P2-r74 submitted; null-xs2b hash recorded explicitly (2026-12-04).**
- *P2-r75 `p2-bigdm-xs1-anc1` frozen* (freeze_bigdm.sh 7b9a1fe2…, run worktree crflux-p2-run-bigdm-1 23663342b):
  - config batch/p2-bigdm-xs1-anc1.json, config hash 2bb7a05a…, bundle 28f4b588…, manifest 7a71e718…;
  - requests_sha256 94a1eae7…, 36 chunks, edr2-al9_moderate_serial, 1 CPU, 2000 MB, 00:15:00;
  - exclude_nodes ["hpa-wn30"] (in the dry-run job.sbatch), limits 72 jobs / 36 core-h;
  - seed check: 37 seeds, unique; verify-bundle identical; dry run s001, plan_digest 2b4906ab….
- *P2-r74 `p2-bigdm-xs2-chk1`:* approved, Slurm 8169979. Watcher watch-8169979/.
- *Approver note on P2-r74 (missing hash):* linear/null-xs2b.json sha256 8d95a4fc5ca6e425d30e3ea6b3b1fe0e8c43720cdb4735dae502538d889349b5.
  It is the BIG × xs2 null record (χ² 451.559) that checks/checks-xs2b.json 117e71fe… pins, and every BIG × xs2
  scan rests on it. It was recorded before only through that pin; it is now recorded here explicitly, as was done
  for null-xs1b 34e974dd….
- *Approver note (per-set stop):* the xs1 stop applied to xs1 only. xs2 goes on: judge P2-r74 with the base model,
  then apply the anchor rule.

**Lane bigdm: P2-R10 addendum 'anchors', amendment A1 to items 4–5 (cost), committed before any anchor run (P2-r75
is frozen, not yet approved or run); BIG and SLIM alike (2026-12-04).**
- *Why:* item 4's "every hypothesis under each anchor model" means about 350 × 6 profiles of about 19 s each per BIG
  set (≈ 11 h on the shared login node), mostly for hypotheses far from the anchor.
- *A1 (a), scope of the anchored profiles:* hypothesis h is profiled under anchor a only if one of h's U points
  (base version) lies within 2ρ = 1.5 of a's centre. Its points can use only those anchors and the base. For BIG
  × xs1 (anchors-xs1b.json d9ae309c…) this makes 629 profiles (≈ 3.3 h), against 2100.
- *A1 (b), points outside U:* points not in U keep the base model (anchor 0, P2-R10 coverage). Anchors serve only
  the points of U. Item 5's "nearest covering anchor" is read over anchors 1…K for U points, with the base as a
  candidate only where it covers.
- Nothing else changes. The anchor choice, the check ranks (candidates now also within A1 (a)'s scope), the stop
  conditions and the run counts stay as in b9a342cca. Like the rule itself, A1 uses no anchor run and no anchor check.

**Lane dm: SLIM × xs1d base-model check judgement (P2-r70), and rule P2-R10 addendum "anchors", SLIM application
(escalation 101; common rule b9a342cca). The SLIM text is committed before any SLIM anchor choice or anchor run
(2026-12-04, dm-r10).**
- *xs1d base judgement* (slimdm_checkjudge.py 6e065f38…, run-dm-4 example dir; null esc100/null-xs1d.json
  4ca5f766…, checks esc100/checks-xs1d.json cd651a5b…, store fc3ff4d8…, tag chk1, all 10 esc100 xs1d scans):
  esc100/checkjudge-xs1d.json 554c9c1d…, verdict NEEDS-ACTION. **12 of 23 pass, r_acc_0 = 1.763.**
  - Pass: the bb̄-NFW s_up points at 10–100 GeV (‖z_S‖ 0.19–0.44, |Δχ²| ≤ 0.005); the ŝ points of r_core 0.5
    300 GeV, W⁺W⁻ 280 GeV, Einasto 240 GeV and bb̄-NFW 240 GeV (0.91–1.35, |Δχ²| ≤ 0.048, ≤ 0.054 σ); s_up at
    bb̄-NFW 300 GeV, r_core 0.5 300 GeV and W⁺W⁻ 280 GeV (1.62–1.76, |Δχ²| ≤ 0.028).
  - Fail: CosmiXs 200 GeV ŝ (1.41, Δχ² −0.104, 0.064 σ, just outside); bb̄-NFW 500 GeV s_up (1.58, Δχ² 0.54);
    the best-mass s_up points of bb̄-NFW 200/240 GeV, Einasto 240 GeV and CosmiXs 200 GeV (2.23–2.38, Δχ²
    −0.26…−0.54, ≤ 0.155 σ); bb̄-NFW s_up at 1–10 TeV (3.67–3.71, at the δγ_inj domain bound, Δχ² 5.4–6.3,
    up to 1.39 σ in p).
  - Refinement list (P2-R10 as written): 227 entries, 11 for a failed check and 216 hypotheses with a profiled
    point beyond r_acc_0, against the cap of 8 × 3. So escalation 101's anchors apply to SLIM × xs1d. bb̄-NFW
    nominal: 31 of 53 masses have a point beyond r_acc_0.
- *SLIM application of the anchor rule (items as in b9a342cca; everything not named here as written there):*
  - *Sets:* the direct-run sets xs1d and xs2d (escalation 98). The nulls are esc100/null-xs1d.json 4ca5f766… and
    null-xs2d.json 18821697…. The base model (anchor 0) is linear-xs1.json 5bc4a682… / linear-xs2.json f29b48be…
    (theta0, source_whitening). r_acc_0 and the failed base checks come from checkjudge-xs{1,2}d.json (P2-r70 /
    P2-r71, judged with all 10 esc100 scans of the set).
  - *Items 1–2 (U, anchor choice):* lane bigdm's `bigdm_anchor.py choose` 964f8913… is used in place, unchanged
    (ρ 0.75, N_min 10, K_max 6, the tie order, centroid mapped back, δγ_inj ≥ 0 asserted). Inputs are the set's base
    linear record, its base checkjudge and its 10 esc100 scans (5 template sets × nominal/ratio-scaled). The output
    is slimdm/anchors/anchors-xs{1,2}d.json, recorded here with all input hashes before the stencil request is
    frozen. More than 6 clusters: stop before any anchor run. Only U's geometry enters; no anchor is moved, added or
    dropped after a run.
  - *Item 3 (SLIM's stage definition, escalation 98):* per anchor, the centre run and its 5 forward source steps
    (stage A's steps: +0.002 in γ_inj H/He, +0.005 in δγ_inj, ×e^0.002 in abund H/He). They are built on the rc
    campaign's 'SLIM T centre' item (transport held at P2-R4's SLIM t0, slab-1d, the set's production key) by
    `make_slimdm_1d.py anchor` e4eeff839a9dbd94b4de23ff62a61b1068be16ba69fc47ecd42931814fd8224f (lane dm; adds the
    anchor mode, whose items are built exactly as the stage mode's trial and forward items; the other modes are
    unchanged). Labels are '<P> anc1 <anchor> centre' and '<P> anc1 <anchor> forward <param>'. There is one request
    per set, p2-slimdm-xs{1,2}-anc1, with 6K runs. The anchor model is the base linear model with (θ_0, ln y(θ_0),
    J_S) replaced by the anchor's centre, its run's LIS bins and f₃, and the forward-difference J_S,a from the
    store (slimdm_runs.py source-jacobian). Everything else is the null record's, held: C (C_data + J Σ_T Jᵀ +
    C_xs), route-M transport J, the C_xs background b, the ν pseudo-row, the φ/ν bounds and δγ_inj ≥ 0.
  - *Item 4 (checks):* the candidates and ranks are as in the common rule, at most 4 per anchor. Each check is one
    direct run built by `make_slimdm_1d.py check` (construction unchanged), labelled '<P> anc1chk check <name>',
    and judged by slimdm_checkjudge's criterion (≤ 0.1 σ_data per judged bin and |Δχ²| ≤ 0.1, null's C) with
    model a in place of the base. Stop and report if a rank-0 check fails.
  - *Items 5–7:* as the common rule. Uncovered hypotheses are not computed; the residual cap is P2-R10's 8 × 3.
  - *Tools still to write* (the anchored linear records, the anchored profiles, the check choice, and the judge
    under model a): each is committed or hash-recorded here before its first use.
  - *Toys (item 6):* P2-R10's global toys (escalation 97; base linear model at θ̂0, P2-r72 / P2-r73), unchanged by
    this addendum. The toy blocks pin the base bb̄-NFW nominal scan. The global p-value uses the observed max q0
    over the 53 bb̄-NFW nominal masses from the final scan under item 5, and only if all 53 ŝ points are covered.
    Where those q0 differ from the base scan's, toys-merge takes the final observed scan as a separate, sha-pinned
    input. That is a code change, committed and recorded before the merge; the toy statistic is unchanged. The
    fraction of toy fits beyond r_acc_0 is reported.
  - *Cap ledger:* the anchor stencil and anchor check requests belong to this addendum. They are neither null stages
    (the strict P2-R10 count stays at 3 of 6 per set) nor refinements.
  - *Runs and budget (worst case, stated before any freeze):* per set 6 × 6 stencil + 6 × 4 check = 60 runs, so
    120 runs and 240 attempt slots (max_attempts 2) for SLIM. Residual refinements stay within P2-R10's existing
    8 × 18 per set. Toy jobs are not provider runs (about 90 core-h expected, 450 limit, per set).
  - *Order per set:* base judgement (xs2d: P2-r71 with all 10 xs2d scans first), anchor choice record, stencil
    request, anchored records and profiles, check choice record, check request, judgement, final scans and limits.

**Lane dm: SLIM × xs1d anchor choice (P2-R10 anchors, SLIM application 18f749ea8), recorded before the freeze of
P2-r76 p2-slimdm-xs1-anc1 (2026-12-04, dm-r10).**
- *Choice:* `bigdm_anchor.py choose` 964f8913… (lane bigdm, in place) on linear-xs1.json 5bc4a682…,
  esc100/checkjudge-xs1d.json 554c9c1d… and the 10 esc100 xs1d scans. Output slimdm/anchors/anchors-xs1d.json
  7524d795146f4f83566adad3b4b8c3e270b9a308a0e9010320ffe6cda9e0e86f, verdict ok.
  - 700 hypothesis points; U = 344 (342 beyond r_acc_0 1.763, 11 with a failed own base check). 18 of the 53 bb̄-NFW
    nominal ŝ points are in U.
  - **K = 3 anchors** (≤ K_max 6):
    - a1: 148 points, ‖z_S‖ 2.31, δγ_inj 0.112, largest member distance 0.99;
    - a2: 134 points, ‖z_S‖ 3.64, δγ_inj 0.0045 (the heavy-mass s_up cluster near the domain bound), 0.73;
    - a3: 44 points, ‖z_S‖ 2.26, δγ_inj 0.459, 0.67.
  - Residual (item 2): 18 points. These are s_up of bb̄-NFW 280/500 GeV and of W⁺W⁻ 240–600 GeV (nominal and
    ratio-scaled), s_up of Einasto 280 GeV, and CosmiXs 200 GeV ŝ (its base check failed). Under item 7, they are
    covered by an anchor after its checks, or else counted with the other uncovered points.
- *Request P2-r76 `p2-slimdm-xs1-anc1`:* `make_slimdm_1d.py anchor xs1 anc1` e4eeff83… on p2-sb-slim1rc
  'SLIM T centre', registry-run12.json; 18 items (3 × centre + 5 forward), requests_sha256 8edc972a…, offline
  check 0 problems. 1D no-DM provider-batch as P2-r70, run worktree crflux-p2-run12 (f2f97fa31), freeze_dm_rc.sh
  37d42098…, seed 20261218000 (seed_check free). Reserved 18 expected / 36 worst. The xs1d anchor worst case is
  18 + 3 × 4 = 30 runs, inside the stated 60.

**Lane bigdm: P2-r74 (BIG × xs2 checks) collected; base-model judgement wrapper recorded before use (2026-12-04).**
- *Slurm 8169979:* 23 of 23 COMPLETED, exit 0, at the first attempt, 15–17 s each, on hpa-wn25/26/28/31/34.
  ExcNodeList=hpa-wn30 was captured (watch-8169979/), and no step ran on hpa-wn30. batch_campaign status: complete,
  not_done [].
- *Store:* bigdm_runs.py `merge - - …` (the 7 xs2 null campaigns plus xs2-chk1) passed every collection check.
  emulator/bigdm-xs2/runs.json is now 9593c3b2… with 87 runs. The old 64 entries are unchanged, and the old store is
  kept as runs-540d3507.json.
- *Modulation check:* check_modulation_big.py f771af9d… with `--add` (14 campaigns, xs2-chk1 added): PASS. It covers
  159 runs (the record's `points` field reads 180); worst 0.0396 σ, unchanged.
  modcheck-big-add-xs2chk1.json.
- Reservation removed.
- *Judgement wrapper (before use):* checks/run_checkjudge_xs2b.sh 96ae755d… runs bigdm_scan.py e9d885a7… `checkjudge`
  (lane dm slimdm_checkjudge.py 6e065f38…). Inputs: null-xs2b 8d95a4fc…, checks-xs2b 117e71fe…, store 9593c3b2…, the
  5 nominal xs2b scans. Output: checks/checkjudge-xs2b.json.

**Lane bigdm: BIG × xs2 checks judged with the base model: 5 of 23 pass, r_acc 1.35, 130 refinements needed. The
anchor rule applies to xs2 (P2-R10 addendum 'anchors', item 9; 2026-12-04).**
- *checks/checkjudge-xs2b.json 2c9945c5…* (run_checkjudge_xs2b.sh 96ae755d…): verdict NEEDS-ACTION, no problems.
  - Pass: bb̄-NFW s_up at 10, 20, 30 and 50 GeV (‖z_S‖ ≤ 1.14) and at 300 GeV (1.35, Δχ² 0.082, 0.090 σ).
    r_acc_0 = 1.353.
  - bb̄-NFW s_up at 1–10 TeV (‖z_S‖ 1.37–1.50): Δχ² 3.6–4.1, up to 0.90 σ, as in xs1.
  - Best-mass ŝ: 0.13–0.30 σ, failing on the σ criterion.
  - 500 GeV s_up (1.10): Δχ² 0.140, failing inside r_acc_0.
  - Under P2-R10's definition, r_acc_0 is the largest passed distance, so it is not monotone in distance here. The
    failed points inside it enter U through "own base check failed" (item 1).
- *Next for xs2:* the anchor choice once the 4 ratio-scaled scans finish (scans/run_scans_xs2b_rest.log). Then the
  stencil request.

**Lane dm: escalation 102 (orchestrator, standing instruction), SLIM global toys under the anchors. Rule text
committed before any toy freeze; it replaces the "Toys (item 6)" clause of 18f749ea8 (2026-12-04, dm-r10).**
- *Rule:* the P2-R8 global toys of xs1d and xs2d use the same source model as the observed statistic. In each toy,
  each bb̄-NFW nominal hypothesis is profiled (ŝ fit, and the s = 0 fit for q0) with the nearest anchor 1…K whose
  r_acc_a covers the toy's profiled point, considering only the anchors within A1 (a)'s 2ρ = 1.5 scope of that
  hypothesis (8d1d07aef). If no anchor covers it, the base model is used inside r_acc_0. A toy hypothesis that
  neither covers counts as a face fit (`n_face`, P2-R8/R9 S1 rule). The global significance is reported with that
  count. Seeds (2026120521/22), N 7500, the toy distribution N(μ0, C) at θ̂0 and the null's C are unchanged.
- *Observed statistic:* the max q0 over the 53 masses of the final anchored bb̄-NFW nominal scan (item 5). The
  global significance is formed only if all 53 ŝ points are covered (item 6).
- *Toy inputs (sha256-pinned, in <campaign>/toy-inputs, read by `toys --from-campaign`):* null.json, the final
  anchored observed scan, and per anchor its linear record and its judged r_acc_a (the anchor check judgement),
  plus a manifest of these files and their sha256. The toy code builds one likelihood per (mass, model) from these
  files only. The code, its tests and its hash are committed and recorded before the toy freeze. Then comes a new
  run worktree, a revised freeze tool (hash recorded) and the toy timing redone for the anchored model.
- *Order:* the toy freeze (P2-r72 / P2-r73 pilots) waits until the set's anchors are judged and its final anchored
  scan is done. The toy code written at ead40fba4 (inputs from toy-inputs, stdout only) stays as the base for this
  change. Its base-model timing (03:00:00, 450 core-h per set, 9cb264e44) is superseded.

**Lane bigdm: escalation 102 (orchestrator, standing instruction), BIG global toys under the anchors. Rule text
committed before any BIG toy freeze; it replaces the toy sentence of item 6 of the P2-R10 addendum 'anchors'
(b9a342cca) and the "Toys (P2-R9, P2-R8)" clause of P2-R10 for the anchored sets; same wording as lane dm's SLIM
text (829ba642d) (2026-12-04, bigdm-r9).**
- *Rule:* the P2-R8 global toys of BIG × xs1 and BIG × xs2 use the same source model as the observed statistic. In
  each toy, each bb̄-NFW nominal hypothesis is profiled (ŝ fit, and the s = 0 fit for q0) with the nearest anchor
  1…K whose judged r_acc_a covers the toy's profiled point, considering only the anchors within A1 (a)'s 2ρ = 1.5
  scope of that hypothesis (8d1d07aef). If no anchor covers it, the base linear model is used inside r_acc_0. A toy
  hypothesis that neither covers counts as a face fit (`n_face`, P2-R8/R9 S1 rule); the global significance is
  reported with that count. Distances use the base record's source whitening, as in the observed scan.
- *Unchanged:* N, seeds, the toy distribution N(μ0, C) at θ̂0, the null's C (C_data + route-M + C_xs, b held), the
  trials set (53 bb̄-NFW nominal masses), the δγ_inj ≥ 0 domain of escalation 100, and escalation 97's tool-kind
  campaign design (1-chunk pilot, exclude_nodes ["hpa-wn30"], not counted against the 5000-run cap).
- *Observed statistic:* the max q0 over the 53 masses of the final anchored bb̄-NFW nominal scan (item 5); formed
  only if all 53 ŝ points are covered (item 6). If a set has no anchors (base checks suffice), toys and scan both
  use the base model, as before.
- *Toy inputs (sha256-pinned, read only from the campaign's toy-inputs):* the null record (null-xs{1,2}b.json), the
  final anchored observed scan, per anchor its linear record and its judged r_acc_a, and a manifest of these files
  with their sha256. BIG reuses lane dm's toy code (`toys --from-campaign`, base ead40fba4) once it carries the
  anchored model; its hash, a new run worktree, the freeze tool hash and the toy timing redone for the anchored
  model are recorded before any BIG toy freeze.
- *Order:* a set's toy freeze waits until its anchors are judged and its final anchored scan is done. No limit,
  budget, criterion or check changes. This closes the open point of HANDOVER-bigdm-r9 (toy/observed mismatch).

**Lane bigdm: P2-r75 p2-bigdm-xs1-anc1 collected; approver CP1 notes on A1; f3 override key (2026-12-04, bigdm-r9).**
- *Collected:* Slurm 8170239, 36/36 done, 1 attempt each (status lanes/bigdm/p2-bigdm-xs1-anc1-status.json).
  `bigdm_runs.py merge` 41122dd0… (sb-big1 seeding plus the 7 xs1 1D campaigns and anc1): no problems. Store
  emulator/bigdm-xs1/runs.json 2a841427… (106 runs). The old store is kept as runs-fe0f5454.json, and its 70 runs
  are unchanged in the new store. Modulation check `check_modulation_big.py` f771af9d… --add p2-bigdm-xs1-anc1:
  PASS, 70 runs, worst 0.0377 σ (modcheck-big-add-anc1.json 4168dadb…). Reservation removed.
- *Approver CP1 limits (P2-r75 approval, stated):* (1) A1 (b) keeps the base model for points outside U, even where
  an anchor centre is nearer; every such point lies within r_acc_0 and passed its base check. (2) The anchor is
  chosen separately for the ŝ point and the s_up point of a hypothesis. The stated error from this mixing is at most
  0.2 in q0 and in the 2.71 level. (3) The 11 residual xs1 hypotheses (9 W⁺W⁻ s_up, 2 CosmiXs 200 GeV ŝ) exceed the
  cap of 8. None of them is refined. Each is computed only if an anchor's own checks cover it; otherwise it is not computed.
- *f3 override key (stated limit; reported to main):* p2_likelihood.py b0ed74ce… JointDataModel.observables reads the
  per-run 3He fraction from the key "helium3_binstion". The linear records and the check tools pass "he3_fraction".
  So every BIG (and SLIM direct-set) prediction uses the f3 the model was built with (the base record's lis0), not
  the run's or the anchor's own. Measured on BIG × xs1 at the null's fit side: own f3 vs base f3 shifts the
  prediction by ≤ 0.0048 σ_data for the 6 anchor centres (0.0072 σ at 'BIG T centre'). That is below 5 % of the
  0.1 σ check criterion. The anchor tools use the committed code as it stands, and the anchor records carry their
  own he3_fraction lis0/J_S, as escalation 93 intends.

**Lane dm: escalation 103 (orchestrator, standing instruction): p2_likelihood.py per-call 3He key fixed; login-node
reruns, recorded before they run (2026-12-04, dm-r10).**
- *Defect (found by lane bigdm):* in p2_likelihood.py b0ed74ce, JointDataModel.observables read the per-call f₃
  override from the misspelt key "helium3_binstion", while the callers pass "he3_fraction" (p2_slim_fit.py's
  linear model, slimdm_checkjudge.py's direct prediction, lane bigdm's tools). So every direct-run fit and check so
  far used the model's base f₃ instead of each run's own f₃ (escalation 93's clause). Lane bigdm puts the effect at
  ≤ 0.007 σ on BIG.
- *Fix* 53fdc080c: the key is "he3_fraction". p2_likelihood.py
  a14b1b51d23a117b132b6b144fb187061f79859cb41cc801de7fbad07fa1934b; test_p2_likelihood.py 478c848f…, whose new
  test_data_model_per_call_helium3_fraction failed before the fix and passes after it. The likelihood (32),
  slim-fit (13) and driver suites pass.
- *From now on:* SLIM's anchored records and fits, anchor-check judgements, final scans and limits, and toys use
  the fixed code (run worktree crflux-p2-run-dm-6 at 53fdc080c, site file 8e42eb7b…). The anchor choices already
  made stand (anchors-xs1d.json 7524d795…, P2-r76). xs2d's base judgement and anchor choice are made with the fixed
  code.
- *Reruns, no USINE run:* slimdm/run_esc103.sh
  27b3ff5717bfd57960a0094f9b73d149cd7f4fd18296d74473f6bfb5ec2073b5 (2 threads, after run_esc100's ALLDONE). It
  runs `p2_slim_fit.py null --set xs{1,2}d` → slimdm/esc103/null-xs{1,2}d.json, then slimdm_checkjudge.py
  6e065f38… on the esc100 null, checks, store and 10 scans of each set → slimdm/esc103/checkjudge-xs{1,2}d.json.
  The changes against esc100 are recorded when it finishes.

**Lane bigdm: escalation 103 (f3 key fix 53fdc080c, p2_likelihood a14b1b51…), BIG re-run plan and tool hashes,
recorded before use (2026-12-04, bigdm-r9).**
- *Run worktree:* crflux-p2-run-bigdm-4, detached at 53fdc080c. p2_likelihood a14b1b51d23a117b…934b. p2_fit_driver
  483a7f4f… and scan_limits 90123ba1… are unchanged. p2_slim_fit is defc60ef870fc880…: ead40fba4 added only `toys
  --from-campaign`, and the fit code is identical to aa15a700.
- *Tools:*
  - bigdm_scan.py d4a99687…: the pin moves to p2_slim_fit defc60ef.
  - bigdm_fit.py d821bf52…: `linear-record … --respec-of <spec>` rebuilds a null's linear record from the same
    search state. The new spec may differ from the state's spec only in plugin_root and p2_likelihood_sha256
    (asserted).
  - Specs null/spec-xs1-c2-e103.json 81e73963… and null/spec-xs2-c3-e103.json f9f87545… are ee98c88a / 49ae8342 with
    run-bigdm-4 and a14b1b51.
  - bigdm_anchor.py 21fda57c… adds the modes linear, profile, checkpoints, checkjudge and final (P2-R10 addendum
    items 3–7 with A1). Self-test: an anchor equal to the base reproduces the base scan rows to ≤ 1e-6 in χ², with
    about 19 s per hypothesis.
- *Re-run (login node, no new runs):* e103/run_e103.sh 43a2431b…. It waits for the r8 xs2 ratio-scaled chain. The
  old linear/null/checkjudge files are kept in linear/pre-e103 and checks/pre-e103. Per set it re-records linear-xs{1,2}
  (--respec-of) and re-fits null-xs{1,2}b with the fixed code. It then re-judges the same base check runs
  (P2-r69/P2-r74) with lane dm's checkjudge 6e065f38. The checks file is a data copy re-pointed to the new null
  (e103/checks-<set>-e103.json, with the old sha256 recorded inside). Last, the 10 base scans per set go to e103/scans/.
  Changes in χ²_null, θ̂0, r_acc_0 and the pass count are recorded after the run.
- *Unchanged:* the xs1 anchor choice anchors-xs1b.json d9ae309c… stands (orchestrator), and so do the P2-r75 stencil
  runs. The xs2 anchor choice uses the pre-e103 base scans and judgement, as the orchestrator allows. Every final
  result (anchored profiles, anchor checks, final scans, limits, toys) uses run-bigdm-4.
- *Correction before use (same day):* bigdm_scan.py is 2339f480… (not d4a99687). It accepts both p2_slim_fit pins,
  aa15a700 (run-bigdm-3, used by the r8 xs2 ratio-scaled chain still running) and defc60ef (run-bigdm-4). d4a99687 was
  never run. Every escalation-103 result is computed on run-bigdm-4.
- *bigdm_anchor.py before any use (bigdm-r10):* c64e985f736ed8227b7fbfa20f540b8a78746e9414695ec7a0f6ebba127463e5
  (replaces 21fda57c…, which was never used for a recorded result). The only change: `linear` also accepts a base
  linear record that carries `respec_of` (the escalation-103 re-spec'd record from `bigdm_fit.py linear-record
  --respec-of`), as long as its theta0 equals the anchor choice's base_theta0 to 1e-14; otherwise the base record's
  sha256 must still equal the one the choice used. `choose`, `profile`, `checkpoints`, `checkjudge` and `final` are
  unchanged.

**Lane dm: escalation 103 reruns recorded; SLIM × xs2d base judgement (P2-r71, fixed code) and anchor choice,
recorded before the freeze of P2-r77 p2-slimdm-xs2-anc1 (2026-12-04, dm-r10).**
- *Nulls with the fixed code* (run_esc103.sh 27b3ff57…, run-dm-6): esc103/null-xs1d.json and null-xs2d.json, both
  converged, no face, not at the domain bound. χ² is unchanged to 3 decimals (546.110 / 551.625), and so is −2lnL
  (−2871.601 / −2866.211). θ moves by ≤ 2e-4 in the sources and ≤ 9e-4 in ν; δγ_inj is 0.283 / 0.264. The esc100
  records stay the records in use: the anchors, checks and scans reference them. Final scans are rerun with the
  fixed code.
- *xs1d base judgement with the fixed code* (esc103/checkjudge-xs1d.json 2030e529…, on the esc100 records): the
  same 12 of 23 pass, r_acc_0 = 1.763 unchanged. |Δχ²| changes by ≤ 0.0015 per check, the σ deviations by
  ≤ 1e-8, and no pass/fail changes. The refinement list has 228 entries (227 before). The extra entry is a
  "problems" artefact: the s_up refits of 5 W⁺W⁻ nominal masses (1.1–2 TeV) land at Δχ² 2.6993–2.6999, just
  outside 2.71 ± 0.01, because the esc100 scans' s_95 come from the old code. The final scans with the fixed code
  remove this. The xs1d anchor choice stands (escalation 103).
- *xs2d base judgement (fixed code; slimdm_checkjudge.py 6e065f38…, esc100 null 18821697…, checks e5376e90…, store
  e9917ef7…, the 10 esc100 xs2d scans):* esc103/checkjudge-xs2d.json
  f1041e7dbb4aff665cc7e11522e6d3325230124d2bfcc024ac090a48a3cf2a19. **11 of 23 pass, r_acc_0 = 1.573.**
  - Pass: bb̄-NFW s_up at 10–100 GeV (0.29–0.67); the ŝ points of Einasto/bb̄-NFW 240 GeV, CosmiXs/r_core 0.5
    200 GeV and W⁺W⁻ 240 GeV (1.33–1.45, |Δχ²| ≤ 0.056); bb̄-NFW 300 GeV s_up (1.57, 0.075).
  - Fail: bb̄-NFW 500 GeV s_up (1.53, Δχ² 0.61); the best-mass s_up points (2.22–2.43, |Δχ²| 0.09–0.37, up to
    0.17 σ); bb̄-NFW s_up at 1–10 TeV (3.29–3.58, Δχ² 5.1–6.4, up to 1.42 σ).
  - Refinement list: 248 entries (12 failed checks, 236 beyond r_acc_0), against the cap of 8 × 3. Anchors apply.
- *xs2d anchor choice:* bigdm_anchor.py choose 964f8913… on linear-xs2.json f29b48be…, the esc103 checkjudge above
  and the 10 esc100 xs2d scans. Output slimdm/anchors/anchors-xs2d.json
  94dcd8e9f96cf44e4ae5fcfa36bebeb27a3c265e53d43a80480a7e4d6c3edbc8, verdict ok. 700 points, U = 366 (365 beyond
  r_acc_0, 12 with a failed base check); 18 of 53 bb̄-NFW nominal ŝ points are in U.
  - **K = 3:**
    - a1: 143 points, ‖z_S‖ 1.94, δγ_inj 0.132, largest member distance 0.79;
    - a2: 136 points, 3.42, δγ_inj 0.012, 0.95;
    - a3: 56 points, 2.02, δγ_inj 0.427, 0.81.
  - Residual: 31 points (30 W⁺W⁻ s_up and 1 bb̄-NFW s_up).
- *Request P2-r77 `p2-slimdm-xs2-anc1`:* make_slimdm_1d.py anchor xs2 anc1 e4eeff83… on p2-sb-slim2rc 'SLIM T
  centre' (set-2 key), registry-run12.json; 18 items, requests_sha256 171e0c99…, offline check 0 problems.
  Run worktree crflux-p2-run12 (f2f97fa31), freeze_dm_rc.sh 37d42098…, seed 20261218100 (free). Reserved 18 / 36.
  Worst case for xs2d: 30 runs.
- *A1 (8d1d07aef)* applies to SLIM's anchored profiles and check candidates as written (2ρ scope; points outside U
  keep the base model).

**Lane bigdm: BIG × xs2 anchor choice (P2-R10 addendum 'anchors', items 1–2), on the pre-escalation-103 inputs as the
orchestrator allows, recorded before the stencil request is frozen (2026-12-04, bigdm-r10).**
- *Inputs:* the r8 ratio-scaled chain ended ALLDONE with all 4 rc 0 (07:12Z). All 10 BIG × xs2 base scans (5
  template sets × nominal/ratio-scaled) are on null-xs2b 8d95a4fc…. Copies kept before e103 can replace them:
  linear/pre-e103/linear-xs2.json a0e96c00… and checks/pre-e103/checkjudge-xs2b.json 2c9945c5… (r_acc_0 1.3528).
- *Choice:* bigdm_anchor.py c64e985f… `choose` gives anchors/anchors-xs2b.json
  24c9ea7a20977650a235e2143cf398e24692a9dfd691bba951afbf10af151368, verdict ok, rc 0.
  - Of 700 hypothesis points, U has 256: 253 lie beyond r_acc_0, 18 have a failed own base check (overlapping).
  - **K = 5 anchors (K_max 6).** n = points in the cluster; maxd = largest member distance from the centre; seed =
    the cluster's seed point.

    | anchor | n | ‖z_S‖ | maxd | δγ_inj | seed |
    |---|---|---|---|---|---|
    | a1 | 108 | 1.40 | 1.06 | 0.039 | W⁺W⁻ ratio-scaled 700 GeV s_up |
    | a2 | 72 | 1.93 | 0.72 | 0.274 | W⁺W⁻ nominal 120 GeV ŝ |
    | a3 | 35 | 1.70 | 0.72 | 0.290 | bb̄-NFW nominal 240 GeV s_up |
    | a4 | 12 | 2.52 | 0.71 | 0.357 | W⁺W⁻ ratio-scaled 160 GeV s_up |
    | a5 | 10 | 1.68 | 0.51 | 0.189 | W⁺W⁻ ratio-scaled 300 GeV s_up |

  - Residual (item 7): 19 points. They are the bb̄-NFW and bb̄-Einasto 60–70 GeV s_up points (both variants), W⁺W⁻
    100–130 GeV s_up and 160 GeV ŝ (both variants), and CosmiXs 200 GeV ŝ (nominal). They stay "not computed" unless an
    anchor's r_acc covers them (item 5).
  - All δγ_inj ≥ 0 (escalation 100). Nothing of the choice depends on an anchor run. No anchor will be moved, added
    or dropped.
- *e103 note:* e103/run_e103.sh (PID 66630) stopped right after the chain ended, before writing anything:
  `bigdm_fit.py linear-record … --respec-of` refused spec-xs1-c2-e103.json because the spec names p2_fit_driver
  cb0d010d… while run-bigdm-4 has 483a7f4f… ("committed code only"). linear-xs1/2.json and null-xs1/2b.json are unchanged.
  The fix and rerun are recorded separately before they run.

**Lane dm: P2-r76 collected; correction to 37e5ca056 (2026-12-04, dm-r10).**
- *Correction (approver):* 37e5ca056 described the xs1d residual as covering "W⁺W⁻ 240–600 GeV". It covers only
  W⁺W⁻ s_up at 240, 260, 400, 450, 550 and 600 GeV, in both variants. The full residual of anchors-xs1d.json is
  18 points:
  - bb̄-NFW s_up at 280 GeV (nominal and ratio-scaled) and at 500 GeV (nominal);
  - W⁺W⁻ s_up at 240, 260, 400, 450, 550 and 600 GeV (nominal and ratio-scaled);
  - Einasto 280 GeV s_up (nominal and ratio-scaled);
  - CosmiXs 200 GeV ŝ (nominal; its base check failed).
  With 18 > 8, item 7 refines none of them, unless an anchor covers them after its checks. CosmiXs 200 GeV is
  CosmiXs's best mass, so its result is at risk. No bb̄-NFW nominal ŝ point is in the residual, so the global
  significance is not blocked by it.
- *P2-r76 (Slurm 8170945):* 18/18 COMPLETED at the first attempt on hpa-wn31/32. ExcNodeList=hpa-wn30 on all 18
  tasks (scontrol, slimdm/watch/scontrol-8170945.txt), and no step ran on hpa-wn30. Batch status complete.
  - Store emulator/slimdm-xs1/runs.json ab9aa80a… (69 runs); runs-pre-anc1.json kept (fc3ff4d8…).
  - Modulation check (0798dacd…, run-dm-6 at 53fdc080c, `--add` with 9 campaigns):
    slimdm/modcheck-slimdm-add-anc1x1.json eb300097… **PASS**, 122 runs, worst 0.0492 σ unchanged; anc1 runs worst
    0.0455 σ.
  - Reservation removed.
- *P2-r78 `p2-bigdm-xs2-anc1`:* make_bigdm_1d.py de5b8845… `anchor anc1 anchors/anchors-xs2b.json … xs2`.
  - 30 items ('BIG2 anc1 a<k> centre|forward <param>', a1–a5), requests_sha256 9addff88…, offline check 0 problems.
  - Seed 20261215517; seed_check (freeze_bigdm.sh 7b9a1fe2…) finds 31 seeds, all unique. Config f8ec59be…, bundle
    1576c2b2…, manifest 4f00e709…, verify identical, run worktree crflux-p2-run-bigdm-1 (23663342b). Dry run s001
    plan aadaebae….
  - Reserved 60 worst (30 expected). Item 8's worst case for xs2 is then 30 here plus ≤ 20 checks (4 per anchor).

**Lane bigdm: escalation-103 rerun, spec pin correction recorded before the restart (2026-12-04, bigdm-r10).**
- *Failure:* the first run_e103.sh run (PID 66630) stopped at its first step, 07:12:36Z, before writing anything:
  `bigdm_fit.py linear-record … --respec-of` refused null/spec-xs1-c2-e103.json 81e73963…. That spec (like the
  original ee98c88a, from run-bigdm-2 at 11c1f6cc7) pins p2_fit_driver cb0d010d…, but run-bigdm-4 has 483a7f4f…. The r9
  note "p2_fit_driver unchanged" compared run-bigdm-3 with run-bigdm-4, not with the run-bigdm-2 spec. The files in
  linear/ and checks/ are unchanged. The pre-e103 copies are linear/pre-e103/{linear-xs1 a32cd64a…, null-xs1b
  34e974dd…, linear-xs2 a0e96c00…, null-xs2b 8d95a4fc…} and checks/pre-e103/{checkjudge-xs1b b9cf08db…,
  checkjudge-xs2b 2c9945c5…}.
- *Driver change between the pins:* only 82dc560ad (escalation 97 global-toy blocks: global_toy_block,
  merge_global_toys and a refactor of global_toys into _global_prepare/_global_draws/_global_toy_stat/_global_report/
  _face_test). The P2FitDriver construction and prior check that the BIG data-model build uses are unchanged.
- *Correction:*
  - bigdm_fit.py 39b8167d873784b48afb70c637f4669fa953658e938693e8130813e4b0e6c995 (was d821bf52…): RESPEC_KEYS adds
    p2_fit_driver_sha256 to plugin_root and p2_likelihood_sha256. Nothing else changes.
  - Specs null/spec-xs1-c2-e103.json d17e9bfa5a7621ee7a10c162588c0e8dfa6eda0500f3b66c5943cb4e4de1607d and
    null/spec-xs2-c3-e103.json dd462abb57419e63a65aa11424232053227228994aed36658ba94225c3be04c0 (were 81e73963 /
    f9f87545): p2_fit_driver_sha256 is now 483a7f4f…, and nothing else changes.
  - Scratch test (not a result): both re-spec'd linear records build.
- *Restart:* e103/run_e103.sh 43a2431b… is unchanged and is restarted once. Its existing pre-e103 copies are not
  overwritten.
- *Restart, first results (07:19Z):* the re-spec'd linear records are linear-xs1.json 99502a24… and linear-xs2.json
  c1bac6b5…. The fixed-code nulls are null-xs1b e9cf356e… and null-xs2b (see its log). Changes from pre-e103:

  | | χ²_null (192 dof) | ‖z_S‖ of θ̂0 from θ0 | φ (GV) | rigidity scale | base checks passed | r_acc_0 |
  |---|---|---|---|---|---|---|
  | xs1b | 440.475 → 440.345 | 0.263 → 0.293 | 0.8978 → 0.9029 | 0.5053 → 0.5030 | 5/23 → 5/23 (the same 5) | 1.0436 → 1.0436 |
  | xs2b | 451.559 → 451.253 | 0.250 → 0.283 | 0.9031 → 0.9084 | 0.5331 → 0.5313 | 5/23 → 5/23 (the same 5) | 1.3528 → 1.3528 |

  The source parameters of θ̂0 move by ≤ 0.0023 (ln abund_H); the largest moves are in φ (+0.005 GV) and the rigidity
  scale. Every base check gives the same pass/fail as before. The no-scan judgements are
  e103/checkjudge-xs1b-e103-noscan.json 6293fc86… and e103/checkjudge-xs2b-e103-noscan.json f2b9e3b1…; their 18
  refinements count only the failed checks. The 20 base scans are running (e103/scans/), and the scan-level changes
  are recorded when they finish.
- *BIG × xs1 anchor linear records (item 3, fixed code):* bigdm_anchor.py c64e985f… `linear xs1b
  anchors/anchors-xs1b.json emulator/bigdm-xs1/runs.json (P2-r75 store) linear/linear-xs1.json (re-spec'd)
  <run-bigdm-4> anchors/linear-xs1b`, rc 0. a1 98ddc71d…, a2 7494cf64…, a3 d18041f4…, a4 59399a14…, a5 13daca63…,
  a6 1753d683…; centre_dev 0.0 for all 6.
- *Profiles and check choice (items 4–5), before they run:* anchors/run_profiles_xs1b.sh
  b253a800ff4d2796902f1f436cc01b023932adc964380b42ccdd44944ef794bc waits for the 10 xs1b e103 base scans. It then runs
  `profile` for a1…a6 one at a time (2 threads, run-bigdm-4, the fixed-code null-xs1b and the e103 scans), and then
  `checkpoints` → checks/checks-xs1b-anck1.json, the anck1 request input (≤ 24 runs).

**Lane dm: correction to ad1c511e5 (P2-r77 rejected on approval item 2), and P2-r79 `p2-slimdm-xs2-anc1-r2` recorded
before its freeze (2026-12-04, dm-r11).**
- *Correction:* ad1c511e5 and the P2-r77 request named `bigdm_anchor.py choose` 964f8913… as the tool behind
  slimdm/anchors/anchors-xs2d.json 94dcd8e9…. The tool actually used was bigdm_anchor.py
  c64e985f736ed8227b7fbfa20f540b8a78746e9414695ec7a0f6ebba127463e5 (VALIDATION 2923b4b27), as the record's own
  script_sha256 states. `choose` is unchanged between the two versions: the functions choose, sha and physical are
  identical in source (AST segment comparison), and the module text before choose differs only by `import math`,
  which the later modes use. Rerun of c64e985f `choose` on the recorded inputs (linear-xs2.json f29b48be…,
  esc103/checkjudge-xs2d.json f1041e7d…, the 10 esc100 xs2d scans) gives a file byte-identical to 94dcd8e9…. (The
  approver found the same, and found that 964f8913 gives a file that differs only in its script_sha256 line.)
  anchors-xs1d.json 7524d795… was made by 964f8913… (its script_sha256), as 37e5ca056 states.
- *Unchanged:* the anchors (K = 3, a1/a2/a3 as ad1c511e5), the residual (31 points: bb̄-NFW nominal 500 GeV s_up and
  W⁺W⁻ s_up at 15 masses from 150 to 550 GeV, nominal and ratio-scaled), the requests, and everything else.
- *Re-request (precedent P2-r6 → p2-r3-dm-check-r2):* the rejected campaign p2-slimdm-xs2-anc1 (P2-r77) is left
  as it is and is never submitted. P2-r79 is campaign `p2-slimdm-xs2-anc1-r2` with campaigns/<N>/requests.json a
  byte copy of P2-r77's (requests_sha256 171e0c99…, 18 items, labels 'SLIMD2 anc1 a<k> centre|forward <param>'
  unchanged). freeze_dm_rc.sh 37d42098…, run worktree crflux-p2-run12 (f2f97fa31), registry-run12.json, new seed
  20261218110 (seed_check free). The bundle changes with the campaign dir. Reservation moved from P2-r77 to P2-r79
  (18 expected / 36 worst; nothing added).

**Lane dm: SLIM anchored tools (P2-R10 addendum 'anchors' items 3–7; SLIM 18f749ea8, A1 8d1d07aef), hashes
recorded before first use, and the record plan under escalation 103 (2026-12-04, dm-r11).**
- *Reuse, not a parallel version:* lane bigdm's bigdm_anchor.py c64e985f… (2923b4b27) is copied byte for byte to
  lanes/dm/anchortools/bigdm_anchor_c64e985f.py (c64e985f736ed8227b7fbfa20f540b8a78746e9414695ec7a0f6ebba127463e5).
  Its modes linear, profile, checkpoints, checkjudge and final are the tools.
- *SLIM adapter* anchortools/slimdm_anchor.py
  807607ee8f04c9c994a4da8219562680f7ea82e4ee7a52066b184186f094ca89 loads that copy (sha256-pinned) and swaps only the
  BIG family pieces:
  - `_scan_module` is p2_slim_fit.py defc60ef… itself, at run-dm-6 53fdc080c with p2_likelihood a14b1b51…, both
    pinned; xs1d/xs2d are native sets there, so no bigdm_scan.patch is needed;
  - PREFIX is SLIMD1 / SLIMD2;
  - `linear` is bigdm_anchor's linear line for line, except that it accepts SLIM's base record (no "family" key,
    set "xs1"/"xs2"), requires the base record to be the anchor choice's input exactly, and uses slimdm_fit.py
    930883ba…'s f3 and Jacobian helpers (the base record's own).
  Every output gets a "slimdm_wrapper" block with these hashes. The tool roles are:
  - (a) anchored linear records: `linear`;
  - (b) anchored profiles: `profile`;
  - (c) check choice: `checkpoints`, ranks 0, 1/3, 2/3, 1, at most 4 per anchor, A1 scope;
  - (d) judge under model a: `checkjudge`, with slimdm_checkjudge's criterion and model a in place of the base;
  - `final`: items 5–7.
- *Scratch tests (not results):*
  - xs1d `linear` on store ab9aa80a… gives centre_dev 0.0 for a1–a3.
  - `profile` with the base record standing in as anchor a1 (scope cut to 0.12, 14 hypotheses) reproduces the
    esc100 base scan rows: Δχ²_best −0.0027…−0.0033 (the size of the escalation 103 f3 effect, since the esc100
    scans used the old code), s_hat and s_95 within 5e-4 relative. rc 0, no problems.
- *Records in use (ad1c511e5: the esc100 records stay in use):*
  - Null: esc100/null-xs{1,2}d.json. It rebuilds under the fixed code (files and C unchanged), and the esc103
    null's χ² agrees to 1e-3.
  - Anchored profiles: start points and the A1 geometry come from the 10 esc100 scans of the set, the anchor
    choice's inputs.
  - Base judgement for `final`: esc103/checkjudge-xs{1,2}d.json (fixed code, esc100 null; xs1d 2030e529…, xs2d
    f1041e7d…).
  - Base scans for `final` (the points outside U, A1 (b)): rerun with the fixed code on the esc100 null by
    slimdm/run_esc103_scans.sh 1eeb7d329b639985992cb95c51672d2cbd1703b6fc67249591bd3419b94e0153 →
    slimdm/esc103/scans/. These are the final scans with the fixed code. No USINE run.
- *Profile chain:* slimdm/run_anchor_profiles.sh 41998457c773108ac2ba865e1eca73f6f180835491f258c975f7c0b25b6d30fb,
  1 thread per process, one process per anchor side by side. → slimdm/anchors/profiles-<set>-a<k>.json. A1 scope:
  xs1d a1 165, a2 152, a3 52 hypotheses; xs2d a1 162, a2 152, a3 62.
- *Linear records:* slimdm/anchors/linear-<set>/linear-<set>-a<k>.json. xs1d is made from store ab9aa80a…
  (P2-r76). xs2d is made after P2-r79 is collected.

**Lane dm: escalation 102 toy code (anchored global toys, SLIM), its tests and hash, run worktree dm-7 and the revised
freeze tool, recorded before any toy timing or freeze (2026-12-04, dm-r11).**
- *Code* f6013b00b: p2_slim_fit.py 13cc15387457ca1183792e2c7bf6b204a2eceb15422b1cd39361ed677d3f83f3, adding
  `anchored-toys` and `anchored-toys-merge`. The fit code and the unanchored `toys` path are unchanged.
  - *Inputs:* `<campaign>/toy-inputs` via --from-campaign, or `--inputs DIR` for login-node use. `manifest.json`
    (format p2-anchored-toy-inputs/1) is pinned by --manifest-sha256 and lists every other file there with its
    sha256: null.json, final.json (the anchored final record = the observed statistic), checkjudge.json (r_acc_a),
    and per anchor linear-<set>-a<k>.json and profiles-<set>-a<k>.json.
  - *Reader checks:* an extra or missing file is refused. final.json must name this checkjudge, these profiles
    and this null, have global_significance_possible true, and have all 53 bb̄-NFW nominal rows computed. r_acc in
    final.json and checkjudge.json must agree. Each anchor record must keep the base's J, C_xs b, whitening, fit
    side and edges.
  - *Each toy:* the draw, seed (2026120521/22), N 7500, μ0 and C are those of the unanchored toys (driver
    _global_prepare / _global_draws). Its block has the driver's block format, merged by merge_global_toys.
    - The s = 0 fit uses the base model. This reads 829ba642d's "the s = 0 fit for q0" as the observed q0 has it:
      item 5's χ²_null is the null record's, which is a base-model fit. The fit is checked inside r_acc_0.
    - Each mass's ŝ fit is made under every anchor of its A1 (a) scope that has an r_acc_a (the scope is the
      hypotheses in that anchor's profiles record). The nearest anchor whose r_acc_a covers its fitted point is
      used. If none covers, the base fit is used, if inside r_acc_0.
    - A hypothesis or s = 0 fit that neither covers keeps its base-model statistic and sets the toy's face flag
      (n_face, P2-R8/R9 S1: "kept with its bounded statistic").
    - Per toy: n_uncovered and n_anchor_used. The merge reports uncovered_fraction and anchor_used_fraction.
- *Tests:* test_p2_slim_fit.py 5fd9b1d6f05ba6b1e172b985bb4a3f312d35a7b0fbb8a1a88eb622f5bfeab669, 16/16 pass, 3 of
  them new:
  - nearest covering anchor chosen; uncovered → base statistic kept + face; s = 0 fit beyond r_acc_0 → face;
  - input refusals before any fit (missing, pin, manifest sha, extra file);
  - CLI: --inputs with --from-campaign refused, CRFLUX_OUT set from the campaign, nothing written.
- *Run worktree* crflux-p2-run-dm-7, detached at f6013b00b, site file 8e42eb7b… (as dm-6). Fits, profiles and
  judgements stay on dm-6 (fit code identical).
- *Tools:*
  - anchortools/make_toy_inputs.py 365691ec74f01dd0cb8cbd8d3b372b116a8de1a1b89961294ab1daf3303d18a9 stages
    toy-inputs (byte copies + manifest) and checks them with the job's own reader.
  - freeze_dm_toys_anchored.sh f0b3a4f3e54670d9566b29667bd7c42a49e16b2433bceaad871b1fd976660e3a is
    freeze_dm_toys.sh 938884f9… with the anchored command (`anchored-toys --from-campaign --manifest-sha256`),
    gate f6013b00b, the staged folder copied after the plan and before any freeze, and the reader run on the
    staged folder and on the copies.
- *Next, in this order per set:* the anchored final record, then staging, then the timing redone for the
  anchored model (login node, sample toys), then the P2-r72 / P2-r73 freeze. Manifest seeds stay
  20261217800 / 20261217900.

**Lane bigdm: P2-r78 p2-bigdm-xs2-anc1 collected; BIG × xs2 anchor linear records; xs2 profile chain recorded before
use (2026-12-04, bigdm-r10).**
- *Collected:* Slurm 8171579, 30/30 done at 1 attempt each (status lanes/bigdm/p2-bigdm-xs2-anc1-status.json; sacct
  60 COMPLETED lines, watch-8171579). `bigdm_runs.py merge` 41122dd0… (`- -`, the 8 earlier xs2 1D campaigns and
  anc1) reports no problems. The store emulator/bigdm-xs2/runs.json is now
  542da1ab0a14074df9691d8811715247e82c730128932bc0c43beaebafa5b594 (117 runs). The old store is kept as
  runs-9593c3b2.json, and its 87 runs are byte-identical in the new store. The modulation check
  `check_modulation_big.py` f771af9d… --add p2-bigdm-xs2-anc1 (plugin root run-bigdm-4, p2_likelihood a14b1b51)
  passes: 64 runs, worst 0.0377 σ (modcheck-big-add-xs2anc1.json 0e2ca40b…). Reservation removed.
- *Anchor linear records (item 3, fixed code):* bigdm_anchor.py c64e985f… `linear xs2b anchors/anchors-xs2b.json
  emulator/bigdm-xs2/runs.json linear/linear-xs2.json (re-spec'd c1bac6b5…) <run-bigdm-4> anchors/linear-xs2b`
  gives rc 0. Records a1 5cafa568…, a2 8d108dd2…, a3 0949167a…, a4 0d0b54e3…, a5 1c35e4fa…; centre_dev 0.0 for all.
- *Profiles and check choice (items 4–5), before they run:* anchors/run_profiles_xs2b.sh
  c78520264d898674fbbbdcf5a7d50fa28b89259c9cc0aad5bddf6d72840dba7e is run_profiles_xs1b.sh with the set changed to xs2b and
  the anchors to a1–a5. It also waits for the xs1b chain's ALLDONE, so only one heavy job runs at a time. Its output
  is checks/checks-xs2b-anck1.json, the input to the xs2 anck1 request (≤ 20 runs).

**Lane dm: P2-r79 collected; xs2d anchor linear records; anchored profiles started (2026-12-04, dm-r11).**
- *P2-r79 `p2-slimdm-xs2-anc1-r2` (Slurm 8171802):* 18/18 COMPLETED at the first attempt, on hpa-wn25/31/33.
  - ExcNodeList=hpa-wn30 on all 18 tasks, captured while they ran (slimdm/watch/8171802/scontrol-8171802-first.txt).
    sacct shows no step on hpa-wn30.
  - Batch status complete (integration tool, --partition-nodes; slimdm/p2-slimdm-xs2-anc1-r2-status.json).
  - Store emulator/slimdm-xs2/runs.json 3e6c3b108498692837700e8a49cce18684f01438c4ff7beaf5e11a02cfa791f6
    (69 runs; slimdm_runs.py merge with s1, s2, st1, chk1, anc1-r2; 0 problems). runs-pre-anc1.json e9917ef7… kept.
  - Modulation check (check_modulation_slimdm.py 0798dacd…, run-dm-6, `--add` with all 10 campaigns):
    slimdm/modcheck-slimdm-add-anc1x2.json 4514c8a29c0b3aa615f22b209136752ff73a44fd7cc3f641682acfe598b6eae9
    **PASS**, 140 runs. Worst 0.0492 σ, unchanged (SLIM T e1+, p bin 1, φ 0.4). Worst anc1-r2 run 0.0444 σ
    (SLIMD2 anc1 a3 forward abund_H, p, φ 0.4).
  - Reservation removed.
- *xs2d anchor linear records* (slimdm_anchor.py 807607ee…, `linear xs2d`, store 3e6c3b10…, base linear-xs2.json
  f29b48be…): slimdm/anchors/linear-xs2d/
  - linear-xs2d-a1.json f05234ee94cd63eab54cde96d720eaee2492ddd026fa7b5020f4a93642a3c792
  - linear-xs2d-a2.json ec3ce3345bee5de889be58329ddd6f6f526b9f5408514970711ad6134ea7103a
  - linear-xs2d-a3.json adeb752257bd3fd61d22d0e2e24fdded1b43442846f60092682f3d6683d2abed
  centre_dev 0.0 for all three.
- *xs1d anchor linear records* (store ab9aa80a…, base linear-xs1.json 5bc4a682…): slimdm/anchors/linear-xs1d/
  - linear-xs1d-a1.json 0a398ae3c5eb9f5c22f361c8b76b3c487089c6f467ee5386384f1ef65a8bcca4
  - linear-xs1d-a2.json 0571104f08d49ea840bc53d057b3b06669b95decdcbd2db01f0348046bc0d691
  - linear-xs1d-a3.json 5ba83cc2ecce6a37f26a6d59af4ea8c3eac61f6dde18030fc85e621767f5a3b0
  centre_dev 0.0 for all three.
- *Profiles:* run_anchor_profiles.sh 41998457…, both sets running.
  - xs1d a3 done: profiles-xs1d-a3.json, 52 hypotheses, 0 problems, 9.5 min.
  - The fixed-code rescans run for xs1d; xs2d follows them.

**Lane dm: SLIM × xs1d anchored profiles and anchor check choice (items 4–5, A1), recorded before the freeze of
P2-r80 p2-slimdm-xs1-anc1chk (2026-12-04, dm-r11).**
- *Profiles* (slimdm_anchor.py 807607ee…, run-dm-6, esc100 null 4ca5f766…, the 10 esc100 xs1d scans; 0 problems in
  all three; no outside-domain point, no fit-side face, every s_up at Δχ² 2.71 ± 0.01):
  - profiles-xs1d-a1.json e589ff4eb50e9cf0b45847556616f575be94134964593849c829427a1b57b89d (165 hypotheses);
  - profiles-xs1d-a2.json 6a00876d571c32701ff7f2e71e807269848380ac415078af8bfc24894f502109 (152);
  - profiles-xs1d-a3.json cda8437eeeb88d732377bc3ca8863df4dc284a1751d78c9f6e180280801ffc3e (52).
- *Check choice* (`checkpoints`): slimdm/checks/checks-xs1d-anck1.json
  9571ab98a59e5e048d0545daf3f959c36368687ddf151f49d238f7c7a481410b. **8 checks.**
  - a2: 278 candidates, ranks 0, 1/3, 2/3, 1 at distances 0.190 / 0.281 / 0.633 / 1.059:
    - CosmiXs rs 1 TeV s_up (rank 0);
    - bb̄-NFW nom 7 TeV s_up;
    - W⁺W⁻ nom 550 GeV ŝ;
    - W⁺W⁻ rs 4 TeV ŝ.
  - a3: 53 candidates, at distances 0.473 / 0.615 / 0.719 / 1.294:
    - Einasto rs 150 GeV s_up (rank 0);
    - bb̄-NFW rs 260 GeV s_up;
    - W⁺W⁻ rs 220 GeV s_up;
    - W⁺W⁻ rs 260 GeV s_up.
  - **a1: 0 candidates, so no check (item 4: "fewer than 4: all of them").** Under model a1, every one of its 291
    in-scope U points lands nearer θ_0 than any anchor centre: 1.92–3.0 from a1's centre (median 2.71), median
    1.83 from θ_0. So a1 has no r_acc and covers nothing (item 5), as the rule is written; it is not moved or
    replaced. This is stated, not a stop condition.
  - All 18 bb̄-NFW nominal ŝ points in U (800 GeV–10 TeV, all from a1's cluster) lie 0.60–0.98 from a2's centre
    under model a2, inside a2's farthest check (1.059). So whether they are covered depends on the a2 checks, and
    the global significance stays possible. Under model a2, 140 of a1's cluster points lie within 1.059 of a2's
    centre.
- *Request P2-r80 `p2-slimdm-xs1-anc1chk`:*
  - built by make_slimdm_1d.py e4eeff83… `check xs1 anc1chk` on p2-sb-slim1rc's requests and registry-run12.json;
  - 8 items, labels 'SLIMD1 anc1chk check <name>', requests_sha256
    e29dcf54d7b25414c87c26c6deec770ac57beb3ca9d3d48015baa1980ddff65d, offline check 0 problems;
  - frozen with freeze_dm_rc.sh 37d42098… on crflux-p2-run12 (f2f97fa31), seed 20261218200 (free);
  - reserved 8 expected / 16 worst.
  - SLIM anchor runs so far: xs1d 18 + 8 = 26, xs2d 18, against the stated worst case of 60 per set.

**Lane dm: SLIM × xs2d anchored profiles and anchor check choice, recorded before the freeze of P2-r81
p2-slimdm-xs2-anc1chk (2026-12-04, dm-r11).**
- *Profiles* (slimdm_anchor.py 807607ee…, run-dm-6, esc100 null 18821697…, the 10 esc100 xs2d scans, linear-xs2d
  records of 323b4a210; 0 problems in all three):
  - profiles-xs2d-a1.json 1ce7e731ded3e03119e15fd6ab471d84c8b955b080296f09ace6a6d4ccbee1e6 (162);
  - profiles-xs2d-a2.json 06cc46dc3084bfd627bc0bb017f6476bc646caf2703ddd1e597527786bfb3dd8 (152);
  - profiles-xs2d-a3.json cbaf2a2e59402c6fd22cb0b911f6a2dee039ba9466f0d7341641c0073da27490 (62).
- *Check choice:* slimdm/checks/checks-xs2d-anck1.json
  6ec913726e717f980565d95055bae9f17a2259c69f481b0ff1dcf32515292dd9. **8 checks.**
  - a2: 275 candidates, at distances 0.185 / 0.385 / 0.820 / 1.195:
    - W⁺W⁻ nom 1 TeV s_up (rank 0);
    - r_core 0.5 nom 5 TeV s_up;
    - Einasto nom 1.5 TeV ŝ;
    - CosmiXs nom 10 TeV ŝ.
  - a3: 70 candidates, at distances 0.211 / 0.582 / 0.774 / 1.407:
    - W⁺W⁻ rs 180 GeV ŝ (rank 0);
    - Einasto nom 240 GeV s_up;
    - CosmiXs nom 200 GeV s_up;
    - W⁺W⁻ nom 160 GeV s_up.
  - **a1: 0 candidates (as in xs1d), so no check and no coverage.** Under model a1 its in-scope U points land
    nearer θ_0 than any anchor centre.
  - The 18 bb̄-NFW nominal ŝ points in U (800 GeV–10 TeV, from a1's cluster) lie 0.80–1.15 from a2's centre under
    model a2, inside a2's farthest check (1.195).
- *Request P2-r81 `p2-slimdm-xs2-anc1chk`:*
  - built by make_slimdm_1d.py e4eeff83… `check xs2 anc1chk` on p2-sb-slim2rc's requests (set-2 key) and
    registry-run12.json;
  - 8 items, requests_sha256 2c0fd3bd7db31de65ebf66f817b2309f24eaf70723bf3acbb592ea71d4f3f59e, offline check 0
    problems;
  - frozen with freeze_dm_rc.sh 37d42098… on crflux-p2-run12, seed 20261218300 (free);
  - reserved 8 / 16.
  - xs2d anchor runs: 18 + 8 = 26 of the 60 stated.

**Lane dm: P2-r80 collected; SLIM × xs1d anchor check judgement: STOP, a2's rank-0 check fails (2026-12-04, dm-r11).**
- *Wording correction to 4aa7805a4 (approver):* under model a1, a1's 291 in-scope U points lie 1.92–3.957 from
  a1's centre, not "1.92–3.0"; 37 of them are beyond 3.0. The approver also notes:
  - U points never fall back to the base model;
  - 140 of a1's cluster points fall in a2's scope;
  - 8 are in no usable scope (bb̄-NFW and Einasto s_up at 550/600 GeV, nominal and ratio-scaled); they join the
    residual.
- *P2-r80 `p2-slimdm-xs1-anc1chk` (Slurm 8174316):* 8/8 COMPLETED at the first attempt on hpa-wn25/27/28.
  - ExcNodeList=hpa-wn30 on all 8 tasks, captured while they ran (slimdm/watch/8174316/). No step on hpa-wn30.
  - Batch status complete.
  - Store emulator/slimdm-xs1/runs.json fc32d312ad25c91ada1d845e194654812192b68499a61c7f9a3302364d928186 (77 runs);
    runs-pre-anc1chk.json ab9aa80a… kept.
  - Modcheck (0798dacd…, `--add` with 11 campaigns): slimdm/modcheck-slimdm-add-anck1x1.json
    3c7b871f37e430f18df0ab7045ee71db083678a19973095ba902507b9e123715 **PASS**, 148 runs. Worst 0.0492 σ unchanged;
    worst anc1chk run 0.0454 σ.
  - Reservation removed.
- *Judgement* (slimdm_anchor.py 807607ee… `checkjudge`, run-dm-6, esc100 null, linear-xs1d records, checks
  9571ab98…, store fc32d312…, tag anc1chk): slimdm/anchors/checkjudge-xs1d-anck1.json
  62ca76065c450b030c9d388d7dbfe4cd08ad2fa65754a55d864e72fe07427cac (exit 4).
  **Verdict: STOP, rank-0 check failed. 7 of 8 pass.**
  - a3: all 4 pass (max deviation ≤ 0.037 σ, |Δχ²| ≤ 0.065); r_acc_a3 = 1.294.
  - a2: 3 of 4 pass (r_acc_a2 = 1.059 by the definition), but its rank-0 check fails: CosmiXs rs 1 TeV s_up,
    distance 0.190, max deviation 0.091 σ (p, bin 67; within 0.1), **Δχ² +0.110 > 0.1**.
  - All four a2 checks show almost the same deviation, whatever their distance (0.19 to 1.06): p 0.091–0.092 σ in
    the same bin 67, He 0.071 σ, p̄/p 0.031–0.032 σ, and Δχ² +0.056…+0.110. All four have δγ_inj = 0 (the escalation 100
    domain bound), while a2's centre has δγ_inj = 0.0045, and its stencil steps δγ_inj forward (+0.005). The other
    four sources move very little. So the error comes from the 0.0045 → 0 move in δγ_inj, across the side the
    forward step does not sample (a non-linear response near δγ_inj = 0), not from distance.
- *Consequences if a2 cannot be used:*
  - The 18 bb̄-NFW nominal ŝ points in U (800 GeV–10 TeV) are covered by no anchor (a1 has no check; under model a1
    they lie 2.1–3.0 from its centre), so xs1d has no global significance (item 6).
  - The scratch run below estimates what needs a2: roughly a2's 278 candidate points and the 140 a1-cluster points
    in its reach.
- *Scratch (not a result):* a final with an assumed r_acc (all checks passing) was run in a scratch folder only to
  time the anchored toys. It is not used.
- *Per the rule (b9a342cca item 4), I stop and report.* No final scan, limit or toy freeze is made for xs1d.
  P2-r81 (xs2d checks) is with an approver. Its a2 centre is at δγ_inj 0.012, and its a2 check points are not all
  at the bound.
- *Correction to the line above (c22fd99ab):* the statement "its a2 check points are not all at the bound" for
  xs2d is wrong. All four xs2d a2 checks of checks-xs2d-anck1.json have δγ_inj = 0, and xs2d's a2 centre is at
  δγ_inj 0.012, further from the bound than xs1d's 0.0045. The same failure mode is likely for P2-r81.

**Lane bigdm: escalation 104 `final()` correction, bigdm_anchor.py 19a3bf3a…, recorded before use (2026-12-04,
bigdm-r10).**
- *Defect (orchestrator, escalation 104):* in c64e985f…, `final()` set global_significance_possible only if every
  bb̄-NFW nominal row was "ok", that is, with both ŝ and s_up covered. Rule item 6 needs only the 53 ŝ points. A row
  whose ŝ was covered but whose s_up was not also lost its q0.
- *Fix:* bigdm_anchor.py 19a3bf3ac85979ab598549892d0b131a99edeaeae762cb16b07a9cf272465a10. As soon as a row's ŝ point
  is covered, the row records q0, z_local, s_hat, chi2_best, anchor_s_hat, d_s_hat and theta_best, even if the row then
  stays "not computed" for its limit (s_up uncovered or the mixed-anchor s_up fails). The new
  `global_possible(rows)` is True iff all 53 bb̄-NFW nominal rows carry a q0. The output adds
  q0_max_bb_nfw_nominal_s_hat, the maximum over those rows. The modes `choose`, `linear`, `profile`, `checkpoints` and
  `checkjudge` are unchanged in behaviour.
- *Test:* `bigdm_anchor.py selftest` passes. One of its cases, 52 ok rows plus one row with ŝ covered and s_up
  uncovered, must give (True, q0). The c64e985f rule (`n_not_computed == 0`) gives False there, so the test fails
  before the fix. Lane dm's copy (lanes/dm/anchortools/bigdm_anchor_c64e985f.py) has the same defect at its line 585.
- *Use:* from now on every bigdm_anchor call uses 19a3bf3a, including the profile and checkpoints calls of
  run_profiles_xs1b/xs2b.sh, which have not yet started a profile.

**Lane dm: rule P2-R10 addendum 'anchors', amendment A2 (escalation 104, maintainer 2026-12-04: "Re-centre a2 on the
bound"): re-centring of a bound-sitting anchor. Common to BIG and SLIM (shared with lane bigdm through
rules_for_other_lanes). Committed before any re-centred anchor tool, choice or run (CP1 notice: a method change after
a result, by the maintainer).**
- *Why:* SLIM × xs1d anchor a2 fails its rank-0 check (P2-r80, checkjudge-xs1d-anck1.json 62ca7606…, c22fd99ab:
  Δχ² +0.110). a2's centre has δγ_inj 0.0045, but all four of its checks sit on the δγ_inj = 0 bound (escalation 100),
  on the side its forward stencil does not sample. The offset does not depend on distance. xs2d's a2 is the same case
  (centre δγ_inj 0.0120, all four checks of checks-xs2d-anck1.json 6ec91372… at the bound; ac2cca125).
- *A2.1, which anchors are bound-sitting (decided on the check choice record only, never on a check outcome):* anchor a
  is bound-sitting if its item-4 check choice has at least one check point and **every** chosen check point has
  δγ_inj ≤ 1e-6. This is the threshold of escalation 100's limit_at_domain_bound flag. An anchor with no check point
  (SLIM a1 in both sets) is not bound-sitting. Applied to the existing records:
  - SLIM xs1d (checks 9571ab98…): a2 is bound-sitting (4 of 4, δγ_inj ≤ 2.9e-13). a3 is not (0.37–0.48), and a1 has
    no check point.
  - SLIM xs2d (checks 6ec91372…): a2 is bound-sitting (4 of 4, ≤ 6.5e-14). a3 is not (0.44–0.54), and a1 has no
    check point.
  - Lane bigdm applies A2.1 to BIG's check choices with this same test.
- *A2.2, the re-centred anchor:* a bound-sitting anchor a<k> is replaced by a<k>b. Its centre θ_S has δγ_inj = 0
  exactly. Its other four source coordinates are those of its cluster centroid. Since the z_S map is affine, these are
  a<k>'s own other four coordinates. Its z_centre is W_S (θ_S − θ_0) with the base whitening. The members (cluster) of
  a<k>b are a<k>'s. No other anchor is moved, added or dropped. The re-centred anchors file
  anchors-<set>-rc.json lists the anchors in their original order, with a<k>b in a<k>'s place. Its tool and hash
  are recorded here before the stencil request is frozen.
- *A2.3, the fresh stencil:* 6 runs per re-centred anchor: the centre and the 5 forward source steps of the set's own
  stage definition (item 3). The δγ_inj step is taken upward from the bound (SLIM: δγ_inj 0 → 0.005; the other
  steps are unchanged). Labels are '<P> anc1 a<k>b centre' and '<P> anc1 a<k>b forward <param>'. There is one request
  per set. The anchor linear record, built by item 3's procedure from these runs, and the anchored profiles under
  a<k>b, under A1 (a) scope around a<k>b's centre, follow the original rule.
- *A2.4, fresh checks:* only the re-centred anchor's check choice is re-made, by item 4 unchanged: the candidates are
  U points, as profiled under a<k>b, whose nearest centre among a0, the unchanged anchors and a<k>b is a<k>b; they
  are taken at ranks 0, 1/3, 2/3 and 1, at most 4. The criterion is unchanged (≤ 0.1 σ_data per bin and |Δχ²| ≤ 0.1,
  null's C). r_acc_a<k>b follows item 4. The other anchors' check choices stand as recorded:
  - SLIM xs1d a3: run in P2-r80 and judged 4/4, r_acc 1.294. It stands.
  - SLIM xs2d a3: its 4 points of ef76c1d23 go into the one fresh xs2d check request with a2b's checks. That request
    replaces P2-r81, which is never submitted.
  - a1: no check point, as recorded.
  **Stop and report** if a<k>b's rank-0 check fails. There is no second re-centring.
- *A2.5, records kept and not used:* a<k>'s stencil runs, linear record, profiles, check choice and check runs and its
  judgement stay on record (SLIM xs1d: P2-r76's a2 runs, linear-xs1d-a2.json 0571104f…, profiles-xs1d-a2.json
  6a00876d…, the a2 checks of P2-r80 and their judgement in 62ca7606…). Items 5–7 (final), the global significance
  and the escalation-102 toys use a<k>b in place of a<k>, never a<k>.
- *A2.6, the anchor judgement for items 5–7:* one record per set, holding each anchor's judgement:
  - SLIM xs1d: a3's from 62ca7606… and a2b's from the fresh judgement, merged by a tool whose hash is recorded before
    use. a2's entries are excluded.
  - SLIM xs2d: the fresh request's judgement (a2b and a3) as it stands.
- *A2.7, runs added:* at most 10 per re-centred anchor (6 stencil + ≤ 4 checks). Item 8's per-set worst case of 60
  runs (120 attempts) still applies to all anchor runs of a set, including the failed ones:
  - SLIM xs1d: 18 (P2-r76) + 8 (P2-r80) + 6 + ≤ 4 = ≤ 36;
  - SLIM xs2d: 18 (P2-r79) + 6 + (≤ 4 a2b + 4 a3) = ≤ 32 (P2-r81 never ran, 0 runs).
  If a request would take a set past 60: stop and report.
- *A2.8, rule item 6 restated (escalation 104, orchestrator):* the global significance is possible iff each of the 53
  bb̄-NFW nominal ŝ points is covered. s_up coverage is not needed. A row whose ŝ is covered keeps its q0 even when its
  limit is not computed. SLIM uses bigdm_anchor.py 19a3bf3a… (lane bigdm, dc681deaf) for this, as a byte copy. The
  SLIM adapter hash is recorded before use.
- *Unchanged:* everything else in b9a342cca, A1 8d1d07aef, the SLIM application 18f749ea8, and escalations 100, 102 and
  103.

**Lane dm: escalation 104 tools (A2 and the item-6 `final()` fix), hashes recorded before first use (2026-12-04,
dm-r12).**
- *Item-6 fix by reuse:* lane bigdm's bigdm_anchor.py 19a3bf3a… (dc681deaf) is copied byte for byte to
  lanes/dm/anchortools/bigdm_anchor_19a3bf3a.py (19a3bf3ac85979ab598549892d0b131a99edeaeae762cb16b07a9cf272465a10,
  cmp-identical). Its `final()` keeps q0 on every row whose ŝ is covered. global_significance_possible is True iff all
  53 bb̄-NFW nominal rows carry a q0; s_up coverage is not needed.
- *New SLIM adapter* anchortools/slimdm_anchor_a2.py
  bfe14359f112142b4a098b2f483df624e77c2e05b40157ce866e7159d0be7ff2. It is slimdm_anchor.py 807607ee… with two
  changes, and 807607ee… stays unchanged on disk for the records it made:
  - it loads (sha256-pinned) the 19a3bf3a copy in place of c64e985f;
  - it adds three modes:
    - `selftest`: bigdm's item-6 cases.
    - `recentre`: A2.1 and A2.2. Bound-sitting means ≥ 1 check point and every check point at δγ_inj ≤ 1e-6. The
      anchor a<k> becomes a<k>b, with δγ_inj := 0 and the other four coordinates asserted equal. z_centre is
      W_S (θ_S − θ_0) from the base record the choice used. The check file must be of this anchors file. It writes
      anchors-<set>-rc.json (all anchors) and anchors-<set>-rc-stencil.json (the re-centred anchors only, the input of
      make_slimdm_1d.py e4eeff83… `anchor`, unchanged).
    - `mergejudge`: A2.6. It merges each named anchor's entries from its judgement into one record. It refuses a
      re-centred-from anchor, a duplicate, or different null records. Exit 4 if a rank-0 check failed.
  - Profile, checkpoints, checkjudge and linear are bigdm's code paths, as before. The check choice for a<k>b reruns
    `checkpoints` on the rc anchors file with all three anchors' profiles (a1/a3 profiles unchanged). Only a<k>b's
    checks are taken (A2.4); the others stand as recorded.
- *Test* anchortools/test_slimdm_anchor_a2.py 8870b64c44c92eddb9025aab3d32201566c93d164f66bb04234c5c354cba0bd2 (plain
  runner; the lane env has no pytest): **4/4 pass**.
  - (1) selftest, plus a check that `final()` uses global_possible and no longer uses `n_not_computed == 0`. Against
    c64e985f this fails, because global_possible does not exist there.
  - (2) recentre: on synthetic anchors, only an anchor with every check at ≤ 1e-6 is re-centred. An anchor with no
    check, an anchor with one check at 2e-6, and a3 are not.
  - (3) recentre refuses a check file of another anchors file.
  - (4) mergejudge: excludes a2, refuses a2 by name, returns exit 4 on a rank-0 failure, and refuses mixed null
    records.

**Lane dm: SLIM re-centred anchors a2b (A2.1–A2.3, escalation 104), recorded before the freezes of P2-r82
`p2-slimdm-xs1-a2b` and P2-r83 `p2-slimdm-xs2-a2b` (2026-12-04, dm-r12).**
- *recentre* (slimdm_anchor_a2.py bfe14359…, base records linear-xs1.json 5bc4a682… and linear-xs2.json f29b48be…,
  the choice's inputs):
  - xs1d (anchors-xs1d.json 7524d795…, checks 9571ab98…): bound-sitting {a2} (its 4 checks at δγ_inj 2e-18…2.8e-13).
    a2 → a2b with δγ_inj 0.004529 → 0, a shift of 0.0564 in z_S. slimdm/anchors/anchors-xs1d-rc.json
    47c56f86213f9a8f52fb9f24956896f836a4ee77885cab377569e1adf17bd921 (a1, a2b, a3) and anchors-xs1d-rc-stencil.json
    56a5af81d70f4088edcd0fb20296338533776f2b3bec3b34b94fb89128eb3605.
  - xs2d (anchors-xs2d.json 94dcd8e9…, checks 6ec91372…): bound-sitting {a2} (6e-18…6.5e-14). a2 → a2b with δγ_inj
    0.011972 → 0, a shift of 0.1498. anchors-xs2d-rc.json
    f0ea9cba32ae5514d705fb09e18354a2533d796d4a1ba4299b00ede371c7ed48 and anchors-xs2d-rc-stencil.json
    42dee92a13f0a94ae75af88fab22deb9390ae5529e0af1f3f4bb555ce708c870.
  - a1 (no check point) and a3 (checks at δγ_inj 0.37–0.54) are unchanged in both sets.
- *Stencil requests* (make_slimdm_1d.py e4eeff83… `anchor xs<n> anc1`, on the stencil file, p2-sb-slim<n>rc
  requests, registry-run12.json, root crflux-p2-run12):
  - 6 items each: '<P> anc1 a2b centre' and 5 forward items. The δγ_inj step goes 0 → 0.005; the other steps are
    stage A's. Offline check: 0 problems.
  - P2-r82 `p2-slimdm-xs1-a2b`: requests_sha256 39bc70ee672e2fc0b6b7e6323944930940469e7c68178ea21e9c562e4920488d,
    seed 20261218400 (seed_check free).
  - P2-r83 `p2-slimdm-xs2-a2b`: requests_sha256 4ffe1c0a1a7bab842962e3da4c20d43f213c11976b3d2400e25d61594b57ffee
    (set-2 key), seed 20261218500 (free).
  - Both are 1D no-DM provider-batch runs as P2-r76/r79, freeze_dm_rc.sh 37d42098…, run worktree crflux-p2-run12
    (f2f97fa31), exclude_nodes hpa-wn30. Reserved 6 expected / 12 worst each.
  - P2-r81's reservation is removed. It is held and replaced, never submitted.
- *Anchor runs per set after these:* xs1d 26 + 6 = 32 (≤ 36 with the a2b checks); xs2d 18 + 6 = 24 (≤ 32 with the
  fresh check request). Both are within 60.

**Lane dm: escalation 104 consequence in the anchored-toy reader: code 91318d9e2, run worktree crflux-p2-run-dm-8,
recorded before use (2026-12-04, dm-r12).**
- *Defect, same as `final()`'s:* p2_slim_fit.py 13cc1538… (f6013b00b) `anchored_toy_inputs` refused final.json unless
  every bb̄-NFW nominal row had status "ok", which needs both ŝ and s_up covered. Under rule item 6 as corrected
  (A2.8, bigdm_anchor 19a3bf3a…), only the ŝ points must be covered. 19a3bf3a's final keeps q0 and theta_best on a row
  whose s_up is uncovered. That case is expected here: bb̄-NFW nominal 500–600 GeV s_up lie in no anchor's scope.
- *Fix:* the new `observed_bbnfw_rows(rows, masses)` requires the mass grid and q0 plus theta_best on every row. The
  observed statistic is built from those, unchanged otherwise. The toy statistic, seeds and inputs manifest are
  unchanged. p2_slim_fit.py is now afb632c838293b05f6316f5da7138bba28b44f2f1d3bf3aad651723a630adea3. The new test
  test_observed_rows_need_only_s_hat_covered is in test_p2_slim_fit.py
  7d2268bba63383e2c9ba9098ce1c910e207c77c6754709dc14e0443086bbc8ec. All 17 tests pass. The function does not exist
  before the fix, so the test fails there.
- *Run worktree* crflux-p2-run-dm-8 at 91318d9e2 (crflux-site.json 8e42eb7b…, otherwise clean). It is used for the
  toy inputs staging, the toy timing and the P2-r72/r73 toy freezes (freeze_dm_toys_anchored.sh f0b3a4f3…,
  unchanged; its ancestry gates include f6013b00b). The fits (profile, checkjudge, final) stay on run-dm-6, which
  slimdm_anchor_a2 pins (p2_slim_fit defc60ef…). The two files differ only in the toy code.

**Lane dm: P2-r82 / P2-r83 (a2b stencils) collected; a2b linear records; a2b profile chain recorded before use
(2026-12-04, dm-r12).**
- *P2-r82 `p2-slimdm-xs1-a2b` (Slurm 8176719) and P2-r83 `p2-slimdm-xs2-a2b` (Slurm 8176726):* 6/6 and 6/6
  COMPLETED at the first attempt, exit 0, on hpa-wn26–29.
  - ExcNodeList=hpa-wn30 on all 12 tasks, captured while they ran (slimdm/watch/8176719/, 8176726/). sacct shows
    no step on hpa-wn30.
  - Batch status complete (integration tool, --partition-nodes; slimdm/p2-slimdm-xs{1,2}-a2b-status.json).
  - Reservations removed.
- *Stores* (slimdm_runs.py c2829bcc… merge with all earlier campaigns plus a2b):
  - emulator/slimdm-xs1/runs.json a8c1964ca123d824ad306383b8f3eaddac9a584e289b2eb285265bc2bf3e310e (83 runs);
  - emulator/slimdm-xs2/runs.json 062a40ee70610fd9a32442f50b80365c6cecc726c8e9e2265f118848307c4cd5 (75 runs);
  - 0 problems. Copies runs-pre-a2b.json kept (fc32d312…, 3e6c3b10…).
- *Modcheck* (check_modulation_slimdm.py 0798dacd…, run-dm-6, `--add` with 13 campaigns):
  slimdm/modcheck-slimdm-add-a2b.json f3ba0d351c14bb9da8e4850c51eff524bcce646d2b7ff02f6076ed56d7228053 **PASS**,
  160 runs. Worst 0.0492 σ, unchanged (SLIM T e1+, p bin 1, φ 0.4). Worst a2b run 0.0434 σ (SLIMD1 anc1 a2b forward
  abund_H, p, φ 0.4).
- *Linear records* (slimdm_anchor_a2.py bfe14359… `linear`, rc anchors files, the stores above, base linear-xs{1,2}):
  - xs1d, slimdm/anchors/linear-xs1d-rc/:
    - a1 2f8b26d4d408aaa844e47169ce8b2d7339d88bf56557b2afd17830bcd7134eb8
    - a2b 4e5d1e96f6bd8b7e25b5dd65722fc18ce2e34002f9d59c6e8fc42d7ef5e26ca4
    - a3 c945fb186a081d49e4d0be5149a4e82b48ad45fa54f4517f5f308c68cc0bd07b
  - xs2d, slimdm/anchors/linear-xs2d-rc/:
    - a1 d215d08e99e0390b0e353f04d7781c7084d99773b134edcec0f080ed70f1232e
    - a2b 166eb829a6ec840ee7fbe6ab966f68466a0884e10b4ecd35d23d2cbc9f17d35c
    - a3 caa98b23a99f254ff8ad4d6becce3c600340dfaa746aa776afe96ae1339ec1c6
  - centre_dev is 0.0 for all. The rc a1/a3 records equal the linear-<set>/ ones in every model field. Only
    anchor.anchors_sha256, store_sha256, script_sha256 and the wrapper block differ. So the a1/a3 profiles and
    xs1d a3's judgement stand on them.
- *a2b profile chain:* slimdm/run_a2b_profiles.sh
  28b4ae4c5e91534bf172dcd89a2cf880a13009c9aa0dba5e0124ab36e04b8bdc. It is run_anchor_profiles.sh 41998457… with
  slimdm_anchor_a2, anchors-<set>-rc.json and linear-<set>-rc/. Inputs are the esc100 null and the 10 esc100 scans,
  1 thread. Output: slimdm/anchors/profiles-<set>-a2b.json.

**Lane bigdm: amendment A2 (escalation 104, lane dm 709e145fb) applied to BIG: tool recorded before use; e103 xs1
scan changes (2026-12-04, bigdm-r10).**
- *Tool:* bigdm_a2.py e007907e1d951efe2d264c0a9d9ba042c1998a01d97ced71b474faa5b9ec7ebf.
  - `test <checks-anck1.json>` (A2.1): an anchor is bound-sitting iff it has ≥ 1 chosen check point and every chosen
    point has δγ_inj ≤ 1e-6. The test reads the check-choice record only.
  - `recentre` (A2.2): writes anchors-<set>-rc.json, with a<k>b in a<k>'s place. a<k>b has δγ_inj = 0 exactly and
    a<k>'s other four coordinates, with z_centre = W_S(θ_S − θ_0); stored z_centres reproduce this to 5e-14. It also
    writes anchors-<set>-rc-stencil.json, which holds only the a<k>b and is the input of make_bigdm_1d.py `anchor
    anc1`. Its labels are '<P> anc1 a<k>b centre|forward <param>', and its δγ_inj step goes upward from 0.
  - `merge-checks` (A2.4): takes a<k>b's choice from checkpoints run on the rc file (profiles of a<k>b in place of
    a<k>), and every other anchor's choice as originally recorded.
  - Scratch test on synthetic check records: test, recentre and merge-checks behave as stated. A point at 1e-9
    counts as on the bound, and an anchor with no point does not qualify.
- *Procedure per set:* checkpoints → `bigdm_a2.py test`. If no anchor qualifies, the anck1 check request is frozen
  as chosen. Otherwise: recentre, then the a<k>b stencil request (6 per anchor), then `linear` on the rc file
  (separate dir anchors/linear-<set>-rc), then `profile` a<k>b, then `checkpoints` on rc, then merge-checks, then the
  check request. Item 8 / A2.7 cap: 60 runs per set over all anchor runs. A rank-0 failure of an a<k>b means stop.
- *e103 xs1 base scans (fixed code, all 10 rc 0, 07:19–09:15Z):* the best masses are unchanged (bb̄ 200 GeV, W⁺W⁻
  160 GeV, CosmiXs 200 GeV). q0_max drops by 0.22–0.28 in every set: bb̄-NFW nominal 5.982 → 5.751, W⁺W⁻ nominal
  6.524 → 6.247. Per mass, |Δq0| ≤ 0.294 and |Δs_95|/s_95 ≤ 2.6 %. The ok-row counts are unchanged. xs2 scans
  are running.

**Lane dm: A2.4 check selection tool, recorded before use (2026-12-04, dm-r12).** anchortools/select_checks.py
a7578a35c4350baa00da7e86abc19c6318983a7d25f7062d31d8eeae3ab8ebd7 builds a check request's point file. From each
check-choice record it takes only the named anchors: a2b's from `checkpoints` on the rc anchors file, and xs2d a3's
standing four from checks-xs2d-anck1.json 6ec91372…. It refuses a re-centred-from anchor (a2), duplicates, and mixed
null records. Scratch test (not a result): taking a3 from 6ec91372 gives its four points (70 candidates, 0.211–1.407),
and naming a2 is refused.

**Lane dm: SLIM a2b anchored profiles and the A2.4 check choice, recorded before the freezes of P2-r84
`p2-slimdm-xs1-anc2chk` and P2-r85 `p2-slimdm-xs2-anc2chk`. P2-r85 replaces P2-r81 (2026-12-04, dm-r12).**
- *a2b profiles* (run_a2b_profiles.sh 28b4ae4c…, slimdm_anchor_a2 bfe14359…, run-dm-6, esc100 null, 10 esc100 scans,
  rc linear records; rc 0, no problems in either set):
  - profiles-xs1d-a2b.json bef785a67374c7772a6f73d291ec26155cd9d9b80256019f2e506c396241e202 (150 hypotheses);
  - profiles-xs2d-a2b.json c0d736f22358c7987f911e0f63a31dad7582ae13ecddb648a70ba9662276fd1c (146).
- *checkpoints* on the rc anchors file with profiles a1, a2b and a3:
  - slimdm/checks/checkpoints-xs1d-rc-all.json 1a5bf6e96b0b1459c9722a5c5708bd2708df1196cc13ecc35e74270cd015c60b;
  - checkpoints-xs2d-rc-all.json 9756c66e877341199b1ece64dff959af0f9b4fee740e83b18539f0c6c4579746.
  - With a2b in place of a2, a1's choice is unchanged (0 candidates) and so is a3's: the same candidate counts,
    distances and points as 4aa7805a4 / ef76c1d23. So A2.4's "other choices stand" changes nothing.
  - xs1d a2b: 276 candidates, checks at 0.213 / 0.284 / 0.555 / 0.979:
    - W⁺W⁻ nom 550 GeV ŝ (rank 0);
    - W⁺W⁻ rs 4 TeV ŝ;
    - Einasto rs 1.5 TeV s_up;
    - bb̄-NFW nom 4 TeV s_up.
  - xs2d a2b: 267 candidates, at 0.220 / 0.303 / 0.483 / 0.850:
    - W⁺W⁻ nom 1.1 TeV ŝ (rank 0);
    - CosmiXs nom 10 TeV ŝ;
    - Einasto nom 5 TeV s_up;
    - bb̄-NFW nom 700 GeV s_up.
  - All a2b check points sit at δγ_inj ≤ 3e-8, now the anchor's own δγ_inj.
  - The 18 bb̄-NFW nominal ŝ points in U (800 GeV–10 TeV) lie at ≤ 0.895 (xs1d) and ≤ 0.809 (xs2d) from a2b under
    model a2b. Both are inside a2b's farthest check (0.979 / 0.850).
- *Selected checks* (select_checks.py a7578a35…):
  - slimdm/checks/checks-xs1d-anck2.json 814b36b186709b4d9d62423dd584470d1f8b3a759062fd86c7859994d906e7f2: a2b's 4.
    xs1d a3 stands, judged 4/4 in 62ca7606….
  - checks-xs2d-anck2.json d30b92273f56d8d14cad9050e82650f024060d8adaa34e074132fd1c1fcdd4e3: a2b's 4 and a3's 4 of
    6ec91372…, byte-equal points.
- *Requests* (make_slimdm_1d.py e4eeff83… `check xs<n> anc2chk`; labels '<P> anc2chk check <name>'; offline check 0
  problems):
  - P2-r84 `p2-slimdm-xs1-anc2chk`: 4 items, requests_sha256
    408c679209d8415e149c565f3320cd9a0694e501855488e2847df000d76a6534, seed 20261218600 (free), reserved 4 / 8.
  - P2-r85 `p2-slimdm-xs2-anc2chk`: 8 items (set-2 key), requests_sha256
    ca061b50372a8fc2929c6601c8e4fe5d2d84ce64f947c28e7bc6c1d1d6dce1ba, seed 20261218700 (free), reserved 8 / 16.
  - Both: freeze_dm_rc.sh 37d42098…, crflux-p2-run12 f2f97fa31, exclude_nodes hpa-wn30.
- *Anchor runs per set (A2.7):* xs1d 32 + 4 = 36; xs2d 24 + 8 = 32. Both are ≤ 60.

**Lane dm: correction to 259955fbe (orchestrator), before any judgement (2026-12-04, dm-r12).**
- *Rank order:* 259955fbe listed each anchor's four checks alphabetically by name, not in rank order. The rank0 flags
  and rank indices in the check files are correct and unchanged. In rank order (rank index, distance from the
  anchor):
  - xs1d a2b: bb̄-NFW nom 4 TeV s_up (0, 0.213, **rank 0**); Einasto rs 1.5 TeV s_up (92, 0.284); W⁺W⁻ nom 550 GeV ŝ
    (183, 0.555); W⁺W⁻ rs 4 TeV ŝ (275, 0.979).
  - xs2d a2b: Einasto nom 5 TeV s_up (0, 0.220, **rank 0**); bb̄-NFW nom 700 GeV s_up (89, 0.303); W⁺W⁻ nom 1.1 TeV ŝ
    (177, 0.483); CosmiXs nom 10 TeV ŝ (266, 0.850).
  - xs2d a3 (as ef76c1d23): W⁺W⁻ rs 180 GeV ŝ (0, 0.211, rank 0); Einasto nom 240 GeV s_up (23, 0.582); CosmiXs nom
    200 GeV s_up (46, 0.774); W⁺W⁻ nom 160 GeV s_up (69, 1.407).
- *checkpoints hashes:* 259955fbe gave the sha256 printed before the adapter added its wrapper block. The files on
  disk are:
  - checkpoints-xs1d-rc-all.json a5648b7e886ec8f9fcff00d3630c2d3d2807d0eea831034059cb0cdf6ceb4c43 (not 1a5bf6e9…);
  - checkpoints-xs2d-rc-all.json 922644e9d04b4de33083443080ef8bef078a2948abc9167a0a271e26bf97f609 (not 9756c66e…).
  - select_checks read these on-disk files, so the checks-<set>-anck2.json hashes stand (814b36b1…, d30b9227…).

**Lane dm: P2-r84 / P2-r85 collected; anchor check judgements under A2: a2b passes in both sets; xs2d a3 3 of 4
(not rank 0) (2026-12-04, dm-r12).**
- *P2-r84 (Slurm 8178762) and P2-r85 (8178772):* 4/4 and 8/8 COMPLETED at the first attempt, exit 0, on
  hpa-wn25/28/29.
  - ExcNodeList=hpa-wn30 on all 12 tasks (slimdm/watch/8178762/, 8178772/). No step on hpa-wn30.
  - Batch status complete. Reservations removed.
- *Stores:* slimdm-xs1 9bae40fd0cc94b76d6e4e659b964ec8da7a08056eb797a711b71821bccf5ee1c (87 runs) and slimdm-xs2
  14955d11e98a18716639825a45b7203cba824a3fc59e09b11100ffd348420b3d (83). 0 problems. runs-pre-anc2chk.json kept.
- *Modcheck* (`--add`, 15 campaigns): slimdm/modcheck-slimdm-add-anc2chk.json
  b0cfa1861939c0c8f47d008468a13a0593da21db5a9f9af30da265d587136063 **PASS**, 172 runs. Worst 0.0492 σ unchanged.
  Worst anc2chk run 0.0451 σ.
- *checkjudge* (slimdm_anchor_a2 bfe14359…, run-dm-6, esc100 null, linear-<set>-rc, tag anc2chk):
  - **xs1d** slimdm/anchors/checkjudge-xs1d-anck2.json
    f70fd18203cd331432e40c5cb66fddd6e118abf81deb29601ffe15ae42115197: **PASS 4/4**. The a2b rank-0 check (bb̄-NFW nom
    4 TeV s_up, 0.213) has Δχ² −0.0004 and 0.0004 σ. The worst check has |Δχ²| 0.0056 and 0.0017 σ. **r_acc_a2b =
    0.979.** Re-centring removed the bound error: P2-r80's a2 checks had Δχ² +0.056…+0.110 and 0.09 σ.
  - **xs2d** checkjudge-xs2d-anck2.json e5c8873989d98406e2267892ab10d6fdd10c81af241c62b0ab85c84ada3e1d47:
    **7/8, SOME-FAILED, no rank-0 failure.**
    - a2b passes 4/4: rank 0 (Einasto nom 5 TeV s_up, 0.220) has Δχ² −0.0006; worst |Δχ²| 0.0048 and 0.0014 σ.
      **r_acc_a2b = 0.850.**
    - a3 passes 3/4. Its farthest check (W⁺W⁻ nom 160 GeV s_up, 1.407) fails with Δχ² −0.3125 (0.053 σ). **r_acc_a3
      = 0.774**, the largest passed distance; the rank-0 check passes (Δχ² −0.0035). This is not a stop (item 4).
- *xs1d merged judgement (A2.6)* (`mergejudge`): a3 from checkjudge-xs1d-anck1.json 62ca7606… and a2b from f70fd182….
  The output is slimdm/anchors/checkjudge-xs1d-merged.json
  c80c10bc606e0f0462d648cf2d8ad36f15b050f7cdfdfd46096c54ceedb6e0aa: PASS 8/8, r_acc {a3 1.294, a2b 0.979}, a2
  excluded.
- *Anchor runs, final per set:* xs1d 36 and xs2d 32 of 60. The kept, not used a2 runs are xs1d 10 (P2-r76 a2 6,
  P2-r80 a2 4) and xs2d 6 (P2-r79 a2).

**Lane dm: SLIM × xs1d final scans and limits under the anchors with A2 (items 5–7; fixed code): global significance
possible (2026-12-04, dm-r12).**
- *final* (slimdm_anchor_a2 bfe14359… over bigdm_anchor 19a3bf3a…, run-dm-6; inputs:
  - esc100 null-xs1d 4ca5f766…;
  - anchors-xs1d-rc.json 47c56f86…;
  - base judgement esc103/checkjudge-xs1d.json 2030e529…;
  - anchor judgement checkjudge-xs1d-merged.json c80c10bc…;
  - linear-xs1d-rc/;
  - profiles a1 e589ff4e…, a2b bef785a6…, a3 cda8437e…;
  - the 10 fixed-code rescans slimdm/esc103/scans/scan-xs1d-*.json).
  Output: slimdm/anchors/final-xs1d.json ca428d691d559b1b8573fee6e1c70193b2ea8b13a717b4ebdaa091bc61532bf9, rc 0, no
  problems.
- *Coverage:* r_acc_0 1.763, a2b 0.979, a3 1.294 (a1 none).
  - **All 53 bb̄-NFW nominal ŝ points are covered**: 21 by the base model, 8 with an a3 s_up, and 18 by a2b. So
    **global_significance_possible = true** (item 6, A2.8).
  - Max observed q0 over the 53: **9.43 at 240 GeV (Z_local 3.07)**, local only, unchanged from the base scan.
- *Not computed (stated limit, item 5):*
  - 40 hypotheses in total, more than 8, so none is refined (item 7).
  - bb̄-NFW nominal 500/550/600 GeV: s_up uncovered (in no scope). 650/700/750 GeV: the mixed-anchor s_up point
    leaves its anchor's r_acc. Their q0 values are kept for the global statistic.
  - bb̄-NFW rs 550–750 GeV; Einasto nom/rs 550–750 GeV, 5 each.
  - W⁺W⁻ nom 280 and 400–500 GeV (s_up), and 5–10 TeV (mixed s_up); W⁺W⁻ rs 400–500 GeV and 5–10 TeV.
  - CosmiXs and r_core 0.5: all 13 computed.
- *Limits at the δγ_inj bound (flagged, escalation 100):* 18 per bb̄-NFW and Einasto variant, 17 per W⁺W⁻ variant,
  5 per CosmiXs / r_core 0.5 variant. These are the a2b-covered heavy masses.
- *Best masses (Z_local):* bb̄-NFW nom 240 GeV 3.07; rs 240 GeV 3.08; W⁺W⁻ 260 GeV 3.48 / 3.47; CosmiXs 200 GeV
  2.87; Einasto 240 GeV 3.07 / 3.09; r_core 0.5 300 GeV 2.88 / 2.88. Conditional labels as in the null record (null
  p̄/p p 1.8e-6).

**Lane dm: SLIM × xs2d final scans and limits under the anchors with A2 (fixed code): global significance possible
(2026-12-04, dm-r12).**
- *final* (slimdm_anchor_a2 bfe14359…, run-dm-6; inputs:
  - esc100 null-xs2d 18821697…;
  - anchors-xs2d-rc.json f0ea9cba…;
  - base judgement esc103/checkjudge-xs2d.json f1041e7d…;
  - anchor judgement checkjudge-xs2d-anck2.json e5c88739…;
  - linear-xs2d-rc/;
  - profiles a1 1ce7e731…, a2b c0d736f2…, a3 cbaf2a2e…;
  - the 10 fixed-code rescans slimdm/esc103/scans/scan-xs2d-*.json, run_esc103_scans.sh 1eeb7d32…, ALLDONE 10:06Z,
    all rc 0.)
  Output: slimdm/anchors/final-xs2d.json f84ba98c893418439819120ae27e908b68f1a6b106bbaaa0856c5a6a6f3d6ccc, no problems.
- r_acc_0 1.573, a2b 0.850, a3 0.774 (a1 none).
- **All 53 bb̄-NFW nominal ŝ points are covered** (every row has a q0), so **global_significance_possible = true**.
  Max q0 is **10.04 at 240 GeV (Z_local 3.17)**, local only. The 18 heavy-mass ŝ fits (800 GeV–10 TeV, a2b) lie on
  the δγ_inj = 0 bound. For the toys, see escalation 105.
- *Not computed:* 79 hypotheses in total, more than 8, so none is refined.
  - bb̄-NFW nom 180/200/300 and 500–750 GeV (q0 kept); bb̄-NFW rs 280 and 550–750 GeV.
  - W⁺W⁻ nom and rs 140–500 GeV and 3–10 TeV (a3's r_acc shrank to 0.774).
  - Einasto nom 180/200/300 and 550–750; Einasto rs 280 and 550–750.
  - CosmiXs nom 200 GeV, rs 10 TeV; r_core 0.5 nom 200/300.
  - The per-set "best mass" in final-xs2d.json is over computed rows only. For W⁺W⁻ it reads 550 GeV, Z 1.81, because
    the 140–500 GeV rows are not computed. It is not a best-fit mass over the grid (stated).
- *Limits at the δγ_inj bound (flagged):* 18 per bb̄-NFW and Einasto variant, 15 per W⁺W⁻ variant, 4–5 for CosmiXs and
  r_core 0.5.

**Lane dm: rule P2-R10 / P2-R8 toys, escalation 105 (maintainer, option (A)): the δγ_inj ≥ 0 domain bound is not a face
in the global toys either. BIG and SLIM alike, shared through rules_for_other_lanes. Committed before any code change
or toy freeze (CP1 notice).**
- *Why:* the xs1d anchored toy job (inputs manifest 763171c2…) stopped with "data-fit-on-face" at bb̄-NFW nominal
  800 GeV–10 TeV. Those are the a2b ŝ fits at δγ_inj ≤ 4e-10. xs2d has the same 18. p2_fit_driver._face_test counts a
  one-sided bound as a face, and escalation 100's driver note made that a stop for the toys.
- *Rule:* in the global toys (P2-R8/R9 S1 with escalations 97, 100 and 102), a fit at the escalation-100 domain bound
  δγ_inj = 0 (δγ_inj ≤ 1e-6, the escalation-100 flag threshold) is **not a face**, for data fits (null, ŝ, s = 0) and
  toy fits alike. This matches escalation 100's treatment of every other fit: the fit is kept.
  - φ and ν bounds stay faces, and any other declared box bound keeps its present face status.
  - A data fit on a φ/ν face still makes the global toys not computed (stop).
  - A toy fit at the δγ_inj bound is kept, is not counted in n_face, and is reported as a separate count
    (`n_domain_bound`: toys with at least one fit at the bound, and the total number of such fits).
  - Uncovered toy hypotheses stay n_face (escalation 102).
  - The toy statistic, N, the seeds, the draw, the anchors, the limits and the budget are unchanged.
- *Code (next, before any toy freeze):* the anchored-toy path's face test skips the δγ_inj slot (index 2 of θ_S) and
  counts bound fits separately. Tests come first. The new hash and run worktree are recorded here before use, and the
  toy inputs are restaged and the toys re-timed on that code. BIG applies the same rule to its toy code.

**Lane dm: escalation 105 code 1f699fb09, run worktree crflux-p2-run-dm-9, toy inputs restaged (2026-12-04, dm-r13).**
- *Code:* p2_slim_fit.py's anchored-toy path is now b591192e54850a215cd65c2562fede320108a30568f00d1a58a1e9d79bab3ff3
  (was afb632c8…).
  - The new `_anchored_prepare` repeats P2FitDriver._global_prepare's steps. Its face test is
    `p2_fit_driver._face_test(anchored_face_bounds(f.bounds, 2))`: the fit bounds with δγ_inj's lower bound set to
    None. That copy is for the face test only. Every fit (data null and toys) still uses f.bounds with (0, None).
  - A data null or ŝ fit at δγ_inj ≤ 1e-6 no longer blocks the toys. Such fits are reported as
    `null_at_domain_bound` and `data_domain_bound_masses` in the block.
  - A data fit on a φ/ν face still stops the toys (not-computed, data-fit-on-face).
  - Per toy, the s = 0 fit and each mass's chosen ŝ fit at δγ_inj ≤ 1e-6 are counted in `n_domain_bound` and do not
    set face.
  - The merge reports `n_domain_bound_toys` (toys with ≥ 1 such fit) and `n_domain_bound_fits` (all such fits). It
    refuses blocks that lack the count.
  - p2_fit_driver.py is unchanged (483a7f4f…). Other callers' face semantics are unchanged.
  - Tests: test_p2_slim_fit.py is 3f43b153f76f8b040b8e363f6d505748c43235735e73324580d951e5ffc9a250. The 6 new tests
    cover: the face bounds skip only slot 2; a data fit at the bound is accepted; a data fit on a φ face still blocks;
    a toy at the bound gives n_domain_bound and no face; a toy on a φ face is still a face; the merge counts. 23/23
    pass with the env python.
- *Run worktree* crflux-p2-run-dm-9 is at 1f699fb09 (crflux-site.json 8e42eb7b…, otherwise clean). Files: p2_slim_fit
  b591192e, p2_fit_driver 483a7f4f, p2_likelihood a14b1b51, scan_limits 90123ba1, tools/crflux_job.py a7531a5f. It is
  used for the toy staging, the timing and the P2-r72/r73 freezes (freeze_dm_toys_anchored.sh f0b3a4f3…, unchanged).
  *Order slip (stated):* the staging and the 3-toy timing were started on dm-9 a few minutes before this entry was
  committed. No request was frozen before it.
- *Restaged inputs* (make_toy_inputs.py 365691ec…, dm-9 code; checkjudge for xs1d: checkjudge-xs1d-merged c80c10bc;
  for xs2d: checkjudge-xs2d-anck2 e5c88739; null esc100; final A2):
  - slimdm/toys/inputs-xs1d-r2: manifest 763171c2358f7a4053ad4f26d8f56b30ce05439d10999f92f808b315a80cb0a2. This is
    byte-identical to the dm-8 staging inputs-xs1d. The manifest holds only the input files' sha256, the script hash and
    the sources. None of them changed, and the code is not in the manifest. What r12 superseded was the dm-8 reader,
    not these bytes. The bundle pins the dm-9 code through the run worktree. Whether to use this manifest was put to
    the orchestrator before the freeze.
  - slimdm/toys/inputs-xs2d-r2: manifest a9b3b7ed216599f11b8fb387b2a4ec21393284a6dea38b88645f0d7ba4127fe2 (first
    staging).
  - Both pass the job's reader. r_acc: xs1d a0 1.763, a2b 0.979, a3 1.294. xs2d a0 1.573, a2b 0.850, a3 0.774.

**Lane dm: anchored global toys xs1d/xs2d under escalation 105: timing, limits, campaign names, recorded before the
P2-r72/r73 freezes (2026-12-04, dm-r13).**
- *Manifest 763171c2 (orchestrator, answer A):* the xs1d inputs manifest repeats 763171c2… byte for byte because it
  records only the inputs (null, final, checkjudge, anchors' linear and profiles records) and the staging script, and
  none of these changed. What r12 superseded is the dm-8 reader code (p2_slim_fit afb632c8…), not the inputs. The code
  is pinned by run worktree dm-9 (1f699fb09, p2_slim_fit b591192e…) through the bundle. P2-r72 uses
  slimdm/toys/inputs-xs1d-r2 (763171c2…). P2-r73 uses inputs-xs2d-r2 (a9b3b7ed…).
- *Timing* (login node, 1 thread, load about 2.5–3, run-dm-9, each toy a separate 1-toy block, setup included, as
  9cb264e44; logs slimdm/toys/timing1-r2.log and timing1-<set>-t<i>.json; process wall from date stamps / job wall_s):
  - xs1d toys 0, 1, 2: about 66 / 48 / 70 s (wall_s 65.1 / 46.9 / 70.2).
  - xs2d toys 0, 1, 2: 64 / 76 / 76 s (wall_s 63.5 / 64.3 / 73.5).
  - A 3-toy block per set (toys 0–2) also ran end to end: 174.8 s and 183.9 s. Status done, no failure. The data
    precondition holds: no data fit is on a φ/ν face. 18 data ŝ fits sit at the δγ_inj bound (bb̄-NFW 0.8–10 TeV,
    both sets), as escalation 105 expects.
  - *Time limit* 2 × 100 × slowest: 14000 s for xs1d, so **04:00:00**; 15200 s for xs2d, so **05:00:00**.
  - *Core-hour limit* 2 × 75 × h: **600** for xs1d and **750** for xs2d.
  - Expected use is about 7500 × 60–65 s, about 125–135 core-h per set and about 260 for both. That is slightly above
    escalation 97's estimate of about 230, and far below D16's whole-run 50000. Toy jobs are not provider runs, so
    there is no run reservation.
  - *Pilot:* c0000 (toys 0–99), throttle 1, on edr2-al9_moderate_serial at the campaign limit, 1 CPU, 2000 MB, as
    9cb264e44's tool does when the limit is above 01:00:00. D16's pilot default of 01:00:00 on short_serial cannot
    hold a 100-toy chunk (about 1.7 h expected).
- *Uncovered toys (stated before any pilot):* in 4 of the 6 timed toys (xs1d toys 0 and 2, xs2d toys 1 and 2), the
  toy's s = 0 fit lies beyond r_acc_0 (xs1d 1.763, xs2d 1.573). Then all 54 fits are uncovered and the toy is a face
  toy (escalation 102). If the toy's z_S scatter is about N(0, 1_5), the expected fraction is P(χ²₅ > r_acc_0²):
  about 0.68 for xs1d and 0.78 for xs2d. The pilots measure it. The face fraction is reported with the global
  significance; no rule stops on it.
  - In 1 toy (xs1d toy 1), the anchor fits gave 21 fits at the δγ_inj bound. These are counted in n_domain_bound,
    not in face.
- *Campaigns:* p2-slimdm-xs1d-toys (P2-r72, manifest seed 20261217800) and p2-slimdm-xs2d-toys (P2-r73, 20261217900).
  The names are new: the refused dm-r10 attempt left freeze summaries under p2-slimdm-xs{1,2}-toys, though no campaign
  folder. Freeze tool freeze_dm_toys_anchored.sh f0b3a4f3… is unchanged. One plan per set: 7500 items, chunk 100,
  75 chunks. The pilot config and the full config are frozen together. The pilot request submits c0000 only. The full
  part (c0001–c0074) is a separate request after the pilot passes 913d728c8's condition, with the escalation-105
  fields in place of "no face" (ok/done, 100 toy records, preconditions met, ExcNodeList=hpa-wn30, no sacct step on
  hpa-wn30).

**Lane bigdm: BIG × xs1 anchored profiles, check choice anck1, A2 test; request P2-r86 `p2-bigdm-xs1-anck1`, recorded
before the freeze (2026-12-04, bigdm-r10).**
- *Profiles (items 4–5, bigdm_anchor 19a3bf3a, run-bigdm-4, null-xs1b e9cf356e, e103 scans):* a1 166 hypotheses
  (1f2bd242…), a2 104 (bb49ca6b…), a3 104 (fa86643f…), a4 86 (a40baf56…), a5 92 (2d032898…), a6 70 (92584347…). All
  rows are ok and no problems were raised (09:15–12:20Z).
- *Check choice:* checks/checks-xs1b-anck1.json 7bc30856519b2dd287b82bb433a033d9cacf79b01521d032f0b9f70c218c23bd has
  20 points, 4 each for a2–a6 at ranks 0, 1/3, 2/3, 1. Candidates: a2 55, a3 43, a4 26, a5 35, a6 34.
  - **a1 has 0 candidates.** Profiled under a1's model, its 166 hypotheses' U points move away from a1's centre
    (distance from a1 1.24–1.62; δγ_inj 0.18–0.22 against a1's 0.044). Each is nearest to a0 (94) or a3 (72), so by
    item 4 a1 has no check and no r_acc_a1, and covers no point (as for SLIM a1, A2.4).
- *A2.1 test (bigdm_a2 e007907e `test`):* no BIG × xs1 anchor is bound-sitting. a1 has no point. The smallest
  δγ_inj among the points of a2–a6 is 0.152, and the per-anchor maxima are 0.24–0.41. No re-centring.
- *P2-r86 `p2-bigdm-xs1-anck1`:* make_bigdm_1d.py de5b8845… `check anck1 checks/checks-xs1b-anck1.json …` gives 20
  items ('BIG anck1 check <a>-<hyp>'), requests_sha256 dd4b04a2…, offline check 0 problems. Seed 20261215617.
  Reserved 40 worst (20 expected). The xs1 anchor-run total is 36 (P2-r75) + 20 = 56 ≤ 60 (item 8 / A2.7).
- *P2-r86 frozen:* config 9f6f8ff8…, bundle 192ffebb…, manifest df322cd4…, verify identical, 21 seeds unique, run
  worktree crflux-p2-run-bigdm-1 (23663342b). Dry run s001 plan 68bc08d8….
- *e103 xs2 base scans (all 10 rc 0, ALLDONE 11:09Z):* the best masses are unchanged (bb̄ 160 GeV, W⁺W⁻ 150 GeV,
  CosmiXs 200 GeV). q0_max drops by 0.23–0.32: bb̄-NFW nominal 7.945 → 7.717, W⁺W⁻ nominal 10.004 → 9.685. Per mass,
  |Δq0| ≤ 0.345 and |Δs_95|/s_95 ≤ 3.4 %. The ok-row counts are unchanged. This completes the e103 rerun record.

**Lane bigdm: BIG × xs2 anchored profiles, check choice anck1, A2 test; request P2-r87 `p2-bigdm-xs2-anck1`, recorded
before the freeze (2026-12-04, bigdm-r10).**
- *Profiles (bigdm_anchor 19a3bf3a, run-bigdm-4, fixed-code null-xs2b, e103 scans, 12:21–14:11Z):* a1 112
  (6dec4d56…), a2 82 (bb77182d…), a3 68 (a2d3f5f4…), a4 61 (723be303…), a5 51 (ac7c06ce…). All rows are ok and no
  problems were raised.
- *Check choice:* checks/checks-xs2b-anck1.json ace8e4699426b70d24b43d8cb7f032c2d69d4bf79cdf18b8c945ae62afbe60e1, 16
  points, 4 each for a2–a5. Candidates: a2 86, a3 27, a4 24, a5 14. **a1 has 0 candidates**, as in xs1: under a1's
  model its points move nearer a0 or other anchors. So a1 has no check and no r_acc, and covers nothing.
- *A2.1 test (bigdm_a2 e007907e):* no BIG × xs2 anchor is bound-sitting. The smallest check-point δγ_inj is 0.111,
  and the per-anchor maxima are 0.18–0.43. No re-centring.
- *P2-r87 `p2-bigdm-xs2-anck1`:* make_bigdm_1d.py de5b8845… `check anck1 checks/checks-xs2b-anck1.json … xs2` gives 16
  items ('BIG2 anck1 check <a>-<hyp>'), requests_sha256 e70275a9…, offline check 0 problems. Seed 20261215717.
  Reserved 32 worst. The xs2 anchor-run total is 30 (P2-r78) + 16 = 46 ≤ 60.
- *P2-r87 frozen:* config 9dfcfee1…, bundle 89d5b61c…, manifest 55a1c37b…, verify identical, 17 seeds unique, run
  worktree crflux-p2-run-bigdm-1 (23663342b). Dry run s001 plan 057f8e85….
- *P25 inputs (main's question):* lanes/bigdm/linear/null-xs1b.json e9cf356e62a5… and null-xs2b.json 06c2908f4eed…
  are the fixed-code (escalation 103) nulls: their provenance names p2_likelihood a14b1b51. The pre-fix nulls are
  linear/pre-e103/null-xs1b 34e974dd… and null-xs2b 8d95a4fc…. BIG −2 ln L = χ² + ln det C: xs1b −2970.9426
  (χ² 440.3454, ln det C −3411.2880) and xs2b −2960.2975 (χ² 451.2527, ln det C −3411.5502).

**Lane bigdm: P2-r86/P2-r87 (anck1) collected and judged with the fixed code; finals recorded before they run
(2026-12-04, bigdm-r10).**
- *Collected:* P2-r86 (Slurm 8180798) 20/20 and P2-r87 (Slurm 8180831) 16/16, all done at 1 attempt (sacct 40 / 32
  COMPLETED). `bigdm_runs.py merge` 41122dd0… reports no problems for both stores.
  - Store xs1: emulator/bigdm-xs1/runs.json ae41e90727f56730e651662f9bb9d711159a0bbea0a1fc1ac86c1e7475f23a8a (126); the
    old store is runs-2a841427.json.
  - Store xs2: emulator/bigdm-xs2/runs.json 7a0454b2330f8afce272dc5583744ceb1106b8b31d0f2081c583184b9220d95c (133);
    the old store is runs-542da1ab.json.
  - The old runs are byte-identical in the new stores.
  - Modulation check f771af9d (run-bigdm-4): xs1 54 runs and xs2 50 runs both PASS, worst 0.0377 σ
    (modcheck-big-add-xs1anck1.json 598a03ef…, …xs2anck1.json c09318f7…). Both reservations are removed.
- *Anchor-check judgement (item 4, bigdm_anchor 19a3bf3a `checkjudge`, run-bigdm-4, p2_likelihood a14b1b51):*
  - **xs1b** 18/20 (checks/checkjudge-xs1b-anck1.json 773ab81a…). There are no rank-0 failures. r_acc: a2 0.804, a3 0.598,
    a4 0.761, a5 0.778, a6 0.636; a1 has none. The failures are a3 W⁺W⁻ rs 330 GeV s_up (rank 1, Δχ² +0.209, 0.195 σ)
    and a6 W⁺W⁻ rs 160 GeV s_up (rank 1, Δχ² −0.112, 0.038 σ).
  - **xs2b** 14/16 (checkjudge-xs2b-anck1.json 6caf96b3…). There are no rank-0 failures. r_acc: a2 1.392, a3 0.915,
    a4 1.420, a5 0.361; a1 has none. The failures are a5 W⁺W⁻ rs 360 GeV s_up (rank 2/3, Δχ² +0.220) and 400 GeV s_up
    (rank 1, Δχ² +0.597, 0.249 σ).
- *Correction (approver note on 7187a53b5):* under a1's model, the U points of xs1 a1 lie **1.236–1.877** from a1,
  not 1.24–1.62; 8 of the 166 are beyond 1.62. Their δγ_inj is 0.181–0.226. For xs2 a1 (50c34602d), the distances are
  0.925–1.228 and δγ_inj is 0.145–0.168. In both sets each point is nearer another centre than a1, so a1 has no
  candidates.
- *Process note (approver on 50c34602d):* from now on, records are committed before the files they describe are
  written.
- *Finals (items 5–7), before they run:* `bigdm_anchor.py final <run-bigdm-4> linear/null-<set>.json
  anchors/anchors-<set>.json e103/checkjudge-<set>-e103-noscan.json checks/checkjudge-<set>-anck1.json
  anchors/linear-<set> checks/final-<set>.json --profiles anchors/profile-<set>-a*.json --scans
  e103/scans/scan-<set>-*.json`, for xs1b then xs2b, at 2 threads. The base judgement used is the escalation-103 one
  (fixed-code null, same check runs).

**Lane dm: P2-r72 / P2-r73 toy pilots collected and judged; escalation 106 branch; Gross–Vitells tool recorded before
use (2026-12-04, dm-r14).**
- *Pilots:*
  - P2-r72 xs1d: Slurm 8180828. P2-r73 xs2d: Slurm 8180829.
  - Both COMPLETED 0:0 on hpa-wn29, in 27:09 and 26:35 (TotalCPU 26:41 / 26:10, one core).
  - scontrol showed ExcNodeList=hpa-wn30 while running (lanes/dm/pilot-r72r73-scontrol.txt 887e9f12…). sacct shows
    no step on hpa-wn30.
- *Judge tool:* lanes/dm/judge_toy_pilot.py d22ed8e3ba923da748be0334a907a92ccf5e1ec53f92b5ca500f7e4abc9957af. It
  reads the latest attempt and checks exit 0, block status done, anchored, the toy-inputs manifest pin, the chunk's
  toy indices and n_domain_bound on every record. It reports face fraction = face toys / toys (escalation 106,
  threshold 0.20).
- *Judgements:* both PASS as blocks, 100/100 toy records, 0 failed. No data fit is on a φ/ν face. 18 data ŝ fits sit
  at the δγ_inj bound, as expected.
  - xs1d (judge-xs1d.json 991843ec…):
    - face 80/100, **face fraction 0.80**;
    - n_domain_bound_toys 25, n_domain_bound_fits 540;
    - 55 toys fully uncovered, 25 partly uncovered, 0 face toys without an uncovered fit;
    - 14 toys used an anchor;
    - max toy t_glob 8.89, below t_obs 9.43.
  - xs2d (judge-xs2d.json 9e512ac1…):
    - face 87/100, **face fraction 0.87**;
    - n_domain_bound_toys 17, n_domain_bound_fits 368;
    - 65 fully uncovered, 22 partly uncovered;
    - 10 toys used an anchor;
    - max toy t_glob 9.18, below t_obs 10.04.
  - Every face toy has at least one uncovered hypothesis. No φ/ν face toy occurred.
- *Wall time against the estimate* (27 min against about 1.7 h): the cause is per-core speed, not skipped work.
  - Face toys do not skip fits: `_anchored_toy_stat` still fits every mass for an uncovered toy.
  - Toys 0–2 of each pilot are bit-identical to the login-node 1-toy runs (t_glob and all counts).
  - Login-node setup is about 2 s: import 0.2, inputs 1.3, prepare 0.8. The per-toy times there are unchanged at
    load 1.2: 63.5 / 46.7 / 69.6 s for xs1d.
  - The pilots ran about 16 s per toy. So hpa-wn29's core is about 4× faster on this code than a login-node vCPU
    (Intel Xeon "Cascadelake" VM, 32 vCPU). The 9cb264e44-style limits overestimate by about that factor
    (stated; no limit is changed).
- *Escalation 106 branch:* both sets are ≥ 0.20. Neither full toy campaign (c0001–c0074) is frozen; the full configs
  stay frozen and unsubmitted.
  - Each set's global significance uses P2-R8's committed Gross–Vitells fallback (scan_limits.gross_vitells, unchanged,
    u0 = 0.5, scan_limits.py 90123ba1… in run-dm-9).
  - The input is the observed local q0(m) of the fixed-code anchored final records: final-xs1d.json ca428d69… and
    final-xs2d.json f84ba98c…, bb̄-NFW nominal, 53 masses, all with q0. These equal the pilots' q0_observed exactly.
  - It is stated as a fallback taken under escalation 106, not after the 2 % toy stop, and N(u0) comes from a single
    realisation. The pilot face fraction is reported with it.
  - Tool: lanes/dm/gv_fallback.py 19e0060e4ac8905bef2374487bd6caecdbc979cfb5ed974dac2af9b7a55cc8f9. It refuses unless
    the pilot judgement is PASS with face fraction ≥ 0.20 for the same set. Z = Φ⁻¹(1 − p).

**Lane dm: SLIM global significance by P2-R8's Gross–Vitells fallback (escalation 106), xs1d and xs2d (2026-12-04,
dm-r14).** Tool gv_fallback.py 19e0060e… (recorded in 0b8178dbc), scan_limits.py 90123ba1… (run-dm-9), u0 = 0.5.
- *xs1d* (slimdm/anchors/global-gv-xs1d.json 26ca2deb…; final-xs1d ca428d69…):
  - t_obs = max q0 = 9.43 at 240 GeV; p_local 1.07e-3 (Z_local 3.07);
  - N(0.5) = 1 upcrossing (130 GeV);
  - **p_global 0.0126, Z_global 2.24.**
- *xs2d* (global-gv-xs2d.json 76968e19…; final-xs2d f84ba98c…):
  - t_obs = 10.04 at 240 GeV; p_local 7.66e-4 (Z_local 3.17);
  - N(0.5) = 1;
  - **p_global 0.0093, Z_global 2.36.**
- *Stated with the result:*
  - These are the P2-R8 Gross–Vitells fallback applied under escalation 106 (pilot face fraction 0.80 xs1d, 0.87 xs2d,
    ≥ 0.20), not toy-calibrated, and not after the 2 % stop.
  - N(u0) comes from the single observed scan.
  - The observed q0(m) mixes source models by anchor scope. Base, a3 and a2b are switched by coverage, so the scan
    steps between neighbouring masses, e.g. 5.32 at 750 GeV and 0.89 at 800 GeV for xs1d. The upcrossing count is
    taken on that scan as is.
  - Informational only, not a result: 0 of the 100 pilot toys per set exceed t_obs (80 / 87 of them face toys).
- *P25 draft:* slimdm/p25-family-table-draft.json is now 21ff3874…. It records lane bigdm's confirmation of the BIG
  null rows (null-xs1b e9cf356e…, null-xs2b 06c2908f…, fixed-code a14b1b51, VALIDATION b9a537532). BIG final rows
  follow after bigdm's anchor-check judgement. There is no survival statement before the toy-calibration rule.
- *Finals (bigdm_anchor 19a3bf3a `final`, rc 0, no problems, 14:36–15:25Z):*
  - **xs1b** checks/final-xs1b.json cef442704e68b56f1f4d7e95462c3d1c24ce15d49eaae1110836e9e546bd8e17:
    - χ²_null 440.345. The global significance is possible: all 53 bb̄-NFW nominal ŝ are covered.
    - Max q0 over the bb̄-NFW nominal ŝ is 5.662 at 200 GeV (local Z 2.38).
    - bb̄-NFW nominal limits are computed at 31 masses. 22 are not computed (uncovered s_up): 400 GeV and 650 GeV–10
      TeV. Of the computed s_up points, 11 are on the base model, the rest on a2–a6. None is at the δγ_inj bound.
    - Residual 182 hypotheses, > 8, so none is refined.
    - Local Z max per set: W⁺W⁻ 2.43 (180 GeV), CosmiXs 2.31, Einasto 2.38, r_core 0.5 2.38.
  - **xs2b** final-xs2b.json 87e08e3f072c8594c19b16528bf5b78d3738ce9ad4dc3cbac20de4ec1eb3cdfe:
    - χ²_null 451.253. The global significance is possible.
    - Max q0 over the bb̄-NFW nominal ŝ is 7.660 at 160 GeV (Z 2.77).
    - bb̄-NFW nominal limits are computed at 35 masses. 18 are not computed (uncovered s_up): 500 GeV and 900 GeV–10
      TeV. Of the computed s_up points, 18 are on the base model, the rest on a2–a4. None is at the bound.
    - Residual 113, none refined.
    - Local Z max: W⁺W⁻ 3.11 (150 GeV), CosmiXs 2.60, Einasto 2.77, r_core 0.5 2.69.
  - *Stated limit:* the heavy-mass s_up points (≳ 0.65–1 TeV) are the a1 clusters. a1 has no check point in either
    set, so it has no r_acc, and those limits are reported as not computed (rule items 4–5 as written, main's
    instruction). The ŝ points, and hence q0 and the global statistic, are covered at every bb̄-NFW nominal mass.

**Lane bigdm: BIG global toys (escalation 107): rule application, toy seeds, adapter code ee803cf5c and tool hashes,
recorded before any use (2026-12-04, bigdm-r12).**
- *Rule (escalation 107, orchestrator):* BIG's global toys are P2-R8's anchored toys under escalations 102, 104 and
  105, exactly as SLIM's (lane dm 829ba642d, A2.8, 709701d8d), on BIG's model:
  - the fixed-code nulls null-xs1b e9cf356e… and null-xs2b 06c2908f… (p2_likelihood a14b1b51, escalation 103);
  - the anchors and r_acc of final-xs1b.json cef44270… and final-xs2b.json 87e08e3f…, with the anchor judgements
    checkjudge-xs1b-anck1.json 773ab81a… and checkjudge-xs2b-anck1.json 6caf96b3…;
  - the e103 scans those finals read.
  - Each toy: the s = 0 fit uses the base model. Each bb̄-NFW nominal mass's ŝ fit uses the nearest covering anchor of
    its A1 scope, else the base model inside r_acc_0.
  - An uncovered hypothesis, or an uncovered s = 0 fit, makes the toy a face toy (escalation 102).
  - The δγ_inj ≥ 0 bound is not a face; φ/ν bounds are. n_domain_bound is recorded per toy, and the merge refuses a
    block without it (escalation 105).
  - The observed statistic needs only every ŝ point covered (escalation 104).
  - a1 has no r_acc, so it serves no toy fit, as in the finals.
- *Toy seeds (new, fixed now):* xs1b 2026120531, xs2b 2026120532; N 7500.
  - Neither occurs in VALIDATION or the code. seed_check `free` passes for both.
  - Manifest seeds for the freezes (seed ledger): 20261215817 (xs1b) and 20261215917 (xs2b); `free` passes for both.
- *Code ee803cf5c:* examples/pbar-dm-search/p2_big_toys.py
  cfeba2a3c70761ad2af6c282a010f56aa4aa0189118612920a23874cb533000c, and
  tests/skills/hep_statistics/test_p2_big_toys.py 4cc59c049597fbcf8f7aa3d387ff70ef952a2b612b82315f690eeb9e98832904.
  - No shared file is edited. p2_slim_fit.py stays b591192e… (1f699fb09). It is loaded as a private module instance
    (_p2_slim_fit_big) after the sha256 pins of p2_slim_fit b591192e…, p2_likelihood a14b1b51… and p2_fit_driver
    483a7f4f….
  - The BIG patch is bigdm_scan.py 2339f480's patch: the BIG sets, prior, F1C block and templates, the driver family
    "BIG", and the BIG-vs-SLIM xs1 data equality check. It adds the BIG toy seeds.
  - The nulls were made with p2_slim_fit defc60ef (53fdc080c). The 53fdc080c..1f699fb09 diff of p2_slim_fit.py adds
    lines only, in the usage text, the anchored-toy section and the CLI. So the fit code is the same.
  - Blocks and merged reports carry family "BIG" and a big_adapter block (script and pinned hashes, seeds, the
    face_rule_check results).
  - `face_rule_check` runs the loaded module on stub inputs with BIG's bounds before every toy block, merge and
    check-inputs. It has 14 checks (escalations 102, 104, 105) and refuses on any failure.
  - Tests: 13 new ones. Six of them must refuse a wrong rule: the δγ_inj bound as a face, every bound dropped, φ/ν
    bounds not faces, no n_domain_bound, uncovered hypotheses not faces, and the s_up coverage rule. 36/36 pass
    together with test_p2_slim_fit (env python).
- *Run worktree* crflux-p2-run-bigdm-5 at ee803cf5c. The site file 8e42eb7b… is copied from run-dm-9; check-site
  passes; the tree is otherwise clean. Tests pass there, 36/36.
- *Tools* (lanes/bigdm/toys/, copies of lane dm's; each header states its changes):
  - make_toy_inputs_big.py 3b7c341d64c268de4a086d9d14dce3bb3c9b72fdf21d75b4ec78b3d4fd03bb26 (from 365691ec; the
    reader is the adapter's);
  - freeze_bigdm_toys.sh bb4e3183126d894913aaefea5beff8ac370af2a845642076d8859301fc3bf480 (from f0b3a4f3; BIG sets
    and seeds, the adapter command, gates ee803cf5c/1f699fb09, `check-inputs` as the reader, TMPDIR);
  - judge_toy_pilot_big.py 92f5c462a1e248f4a1aef18c4e32f5155587121ab06eb0bbec33b9c680191dc1 (from d22ed8e3; it also
    needs family BIG and every face_rule_check entry true);
  - gv_fallback_big.py 0f381df0bbf0920e40ddfd0fc8468523b6759fe7d3324326a2017b98ac733cf3 (from 19e0060e; BIG sets only,
    format p2-big-gv-fallback/1; the computation is unchanged).
- *Development check (scratch, discarded; not a use):* before the commit, one scratch staging of xs1b and toy 0 ran
  on the uncommitted adapter, whose bytes were already cfeba2a3…. The toy took 79 s on the login node; it was a face
  toy with all 54 fits uncovered.

**Lane bigdm: BIG toy inputs staged, login-node timing, pilot sizing (escalation 107), campaigns and request ids,
recorded before the P2-r88/P2-r89 freezes (2026-12-04, bigdm-r12).**
- *Staged inputs* (make_toy_inputs_big.py 3b7c341d…, run worktree bigdm-5 code; each passes the adapter's reader with
  face_rule_check all true):
  - lanes/bigdm/toys/inputs-xs1b: manifest 4cfde5437b4194be49a53ae3f817a37b17923d139968a2ddf2b0d99db25500f8. It holds
    null-xs1b e9cf356e…, final-xs1b cef44270…, checkjudge-xs1b-anck1 773ab81a…, and the a1–a6 linear and profiles
    records. r_acc: a0 1.044, a2 0.804, a3 0.598, a4 0.761, a5 0.778, a6 0.636. There are 72 (anchor, mass) fits in
    scope over the 53 masses.
  - lanes/bigdm/toys/inputs-xs2b: manifest 1907c7ee0ea5bd42f224c49a8efb7de600264f2809859aa35a8a1234cb4e6497. It holds
    null-xs2b 06c2908f…, final-xs2b 87e08e3f…, checkjudge-xs2b-anck1 6caf96b3…, and a1–a5. r_acc: a0 1.353, a2
    1.392, a3 0.915, a4 1.420, a5 0.361. There are 39 fits in scope.
  - The xs1b manifest equals the scratch staging's byte for byte. The manifest records only the inputs, the staging
    script and the source paths.
- *Timing* (login node, 1 thread, load 0.5–1.5; toys 0, 1 and 2 of each set as separate 1-toy blocks, setup
  included; timing1.sh f9276a6e…, log toys/timing1.log, blocks toys/timing1-<set>-t<i>.json; all status done):
  - xs1b: wall_s 80.9 / 93.9 / 89.8 s. All three are face toys with 54/54 fits uncovered (the s = 0 fit is beyond
    r_acc_0 1.044). n_domain_bound is 0.
  - xs2b: wall_s 59.2 / 61.4 / 68.6 s. All three are face toys, with 54 / 44 / 22 uncovered fits; toy 1 used an
    anchor at 10 masses. n_domain_bound is 54 / 0 / 5. These fits are counted, not faces.
  - Data precondition: no data fit is on a φ/ν face, and none is at the δγ_inj bound (null_at_domain_bound false,
    data_domain_bound_masses [] in both sets).
  - *Reproduction:* xs1b toy 0 gives t_glob 1.2455326923243604 both in the timing run and in the earlier scratch run.
- *Pilot sizing rule (escalation 107: the compute-node rate, about 4× the login node, measured on lane dm's pilots,
  0b8178dbc):*
  - per-toy compute time t_c = slowest login toy / 4;
  - campaign time limit TL = 2 × 100 × t_c, rounded up to whole hours (the 2× margin of 913d728c8/9cb264e44);
  - if TL ≤ 01:00:00, the pilot uses D16's pilot defaults (edr2-al9_short_serial, 01:00:00, 1 CPU, 2000 MB);
  - otherwise it uses escalation 106's exception: edr2-al9_moderate_serial at TL, which is the campaign limit (not
    more), 1 CPU, 2000 MB.
  - freeze_bigdm_toys.sh bb4e3183… applies the branch from TL.
  - **xs1b:** t_c = 93.9/4 = 23.5 s, so 2 × 100 × t_c = 4695 s and **TL 02:00:00**. That is above 01:00:00, so the
    pilot runs on **moderate_serial at 02:00:00** (escalation 106 exception). Reason: an expected 39 min chunk has no
    2× margin under 1 h.
  - **xs2b:** t_c = 68.6/4 = 17.2 s, so 3430 s and **TL 01:00:00**. The pilot uses the **D16 pilot defaults
    (short_serial 01:00:00)**. The expected chunk takes about 29 min.
  - Core-hour limits: 2 × 75 × h, that is 300 (xs1b) and 150 (xs2b), with max_total_jobs 150. Expected full use
    would be about 49 and 36 core-h. The pilot's worst case is 2 attempts × TL = 4 and 2 core-h.
  - These are tool-kind jobs (escalation 97): not provider runs, so no run reservation.
- *Requests and campaigns* (reqid.lock, next free: 88, 89):
  - **P2-r88-bigdm-p2-bigdm-xs1b-toys**: campaign p2-bigdm-xs1b-toys, manifest seed 20261215817, toy seed 2026120531.
  - **P2-r89-bigdm-p2-bigdm-xs2b-toys**: campaign p2-bigdm-xs2b-toys, manifest seed 20261215917, toy seed 2026120532.
  - Each has one plan of 7500 items, chunk 100, 75 chunks. The pilot and full configs are frozen together. The pilot
    request is c0000 at throttle 1, with exclude_nodes ["hpa-wn30"] and --partition-nodes on every command.
  - The full part (c0001–c0074) is a separate request, made only if the face fraction is < 0.20.
- *Escalation 106 threshold (fixed before any pilot result; expected high: every timed toy is a face toy):* if a
  set's pilot face fraction is ≥ 0.20, its global significance is the Gross–Vitells fallback of P2-R8
  (gv_fallback_big.py 0f381df0…) on the observed fixed-code local-q0 scan (bb̄-NFW nominal, final-xs{1,2}b.json),
  stated as such. If it is < 0.20, the full campaign is frozen as a new request.

**Lane bigdm: P2-r88 / P2-r89 (BIG toy pilots) frozen (2026-12-04, bigdm-r12).** freeze_bigdm_toys.sh bb4e3183…
(integration batch tool e115c2051, --partition-nodes on every command), run worktree crflux-p2-run-bigdm-5 at
ee803cf5c. Summaries: lanes/bigdm/toys/p2-bigdm-<set>-toys-freeze-summary.json.
- **P2-r88-bigdm-p2-bigdm-xs1b-toys** (campaign p2-bigdm-xs1b-toys):
  - bundle 8f8b5711addd34d189bc57176b23b9069a81266c6dac531ea7bf7211774062f7 (verify-bundle identical for both
    configs); manifest 1b83f3f1164af83cd73ce2c54cb04b8d2ecc9add762d32a246416bc99af33246, 75 chunks × 100 toys;
  - pilot config batch/p2-bigdm-xs1b-toys-pilot.json, config hash
    72a5f9f6a08f62a2783c6aff0fb2e529ed3ed17a7fb99ec9d7bc39867a68a5fe: edr2-al9_moderate_serial, 02:00:00, 1 CPU,
    2000 MB, throttle 1, max_attempts 2, exclude_nodes ["hpa-wn30"] (escalation 106 exception, sizing 3a09928fa);
  - full config batch/p2-bigdm-xs1b-toys.json, config hash
    5fdd947f69d6d5881201a0699b8517291e3bac5cdbc86315357ddff905cf7e12: the same, with throttle 75; frozen, not
    requested;
  - limits: 150 jobs, 300 core-h; manifest seed 20261215817, chunk seeds 2026182365347451–525; seed_check
    `manifest` passes (76 seeds, no collision); toy seed 2026120531;
  - toy-inputs: campaign copy of inputs-xs1b, manifest 4cfde543…. The copies pass `p2_big_toys.py check-inputs`.
- **P2-r89-bigdm-p2-bigdm-xs2b-toys** (campaign p2-bigdm-xs2b-toys):
  - bundle dcdcb752b6dbef20e8f311ec520fa597794c9595365bb51213bc6a534b3ea2f9 (identical for both configs); manifest
    af5f5dc73f799b72c97886a77bcd16a8bdad6a0239bd1dad82cb25729e18a867, 75 chunks;
  - pilot config hash f903f3471192a8d35459a40d524787f274b8326c9a718f3086c6ab61c5782fca: edr2-al9_short_serial,
    01:00:00, 1 CPU, 2000 MB, throttle 1, max_attempts 2, exclude_nodes ["hpa-wn30"] (the D16 pilot defaults);
  - full config hash 195c31dc123769500039211aa5e91eca8bddd540f12f684cc829d4d21b12a06f: moderate_serial 01:00:00,
    throttle 75; not requested;
  - limits: 150 jobs, 150 core-h; manifest seed 20261215917, chunk seeds 2026182375347751–825; seed check passes;
    toy seed 2026120532; toy-inputs manifest 1907c7ee….
- Both state.json files show no submissions. Tool kind, so no run reservation.
- *Dry run:* not run by this worker. The integration tool's `submit` without `--submit` is a dry run (batch_campaign
  line 185), but this session's permission classifier refused the command, so the plan digests are left to main and
  the approver.

**Lane bigdm: correction to 509975651 (the dry-run record) (2026-12-04, bigdm-r13).** 509975651 said the worker's
dry run was refused by the permission classifier. That was incomplete, and the files on disk show a different error.
What actually happened, in order:
1. The first attempt passed `--dry-run`. The integration tool has no such flag: dry run is its default, and
   `--submit` makes a real submission. argparse rejected it ("unrecognized arguments: --dry-run"), and that is the
   content of lanes/bigdm/toys/p2-bigdm-{xs1b,xs2b}-toys-pilot-dry.err (the .json files are empty). This was my
   command error.
2. The second attempt was the correct command without `--submit`. The session's permission classifier refused to
   run it, so it never ran and wrote nothing.
So no dry run was made by this worker. The approver's correct dry run (no `--submit`) passed without any block.

**Lane bigdm: P2-r88 / P2-r89 BIG toy pilots judged; escalation 106 branch (2026-12-04, bigdm-r13).**
- *Runs:* P2-r88 xs1b, Slurm 8182084: COMPLETED in 40:36 on hpa-wn26, MaxRSS 256 MB. P2-r89 xs2b, Slurm 8182086:
  COMPLETED in 30:17 on hpa-wn26, MaxRSS 308 MB.
  - scontrol showed ExcNodeList=hpa-wn30 for both (lanes/bigdm/pilot-r88r89-scontrol.txt).
  - sacct shows the array task and its batch step only on hpa-wn26, no step on hpa-wn30.
- *Judgement* (judge_toy_pilot_big.py 92f5c462…, recorded in a99811ee0; both PASS (block), no problems):
  - Both: exit 0, block done, family BIG, every face_rule_check true, adapter cfeba2a3, manifest pins as frozen,
    100/100 toy records with n_domain_bound, 0 failed. No data fit on a face or at the bound.
  - **xs1b** (toys/pilot-judge-xs1b.json):
    - **face fraction 0.95** (95/100);
    - 74 face toys are fully uncovered and 21 partly uncovered; no face toy lacks an uncovered hypothesis;
    - 9 toys used an anchor;
    - **n_domain_bound_toys 13, n_domain_bound_fits 399**;
    - max toy t_glob 9.66 (toy 73, a face toy) against t_obs 5.66. 4 of 100 toys have t_glob ≥ t_obs, all face toys
      (informational only).
  - **xs2b** (pilot-judge-xs2b.json):
    - **face fraction 0.81** (81/100);
    - 51 face toys are fully uncovered and 30 partly uncovered; none without one;
    - 21 toys used an anchor;
    - **n_domain_bound_toys 21, n_domain_bound_fits 737**;
    - max t_glob 26.99 (toy 18, a face toy, 54/54 uncovered, 45 fits at the δγ_inj bound) against t_obs 7.66. 4 of
      100 toys have t_glob ≥ t_obs.
  - Face cause: anchor coverage in every face toy. In xs1b, r_acc_0 is 1.044, so most toys' s = 0 fit already falls
    outside it. Whether any toy is also on a φ/ν face cannot be separated in the record, because face is a single flag;
    but no face toy is face for that reason alone.
  - *Reproduction:* the pilots' toys 0, 1 and 2 are identical to the login-node 1-toy blocks (toys/timing1-<set>-t<i>.json:
    t_glob and every count).
  - *Rate:* about 24 s per toy (xs1b) and 18 s per toy (xs2b) on hpa-wn26, against the sizing estimate of 23.5 and
    17.2. Neither job hit its limit (02:00:00 and 01:00:00).
- *Escalation 106:* both sets are ≥ 0.20, so neither full campaign (c0001–c0074) is frozen or requested. Each set's
  global significance is P2-R8's Gross–Vitells fallback by gv_fallback_big.py 0f381df0… (recorded in a99811ee0, used
  next, unchanged), with scan_limits.py from run-bigdm-5. The input is the observed fixed-code local q0(m) of
  final-xs1b.json cef44270… / final-xs2b.json 87e08e3f…, bb̄-NFW nominal.

**Lane bigdm: BIG global significance by P2-R8's Gross–Vitells fallback (escalations 106/107), xs1b and xs2b; P25
BIG rows (2026-12-04, bigdm-r13).**
- *Inputs:* tool gv_fallback_big.py 0f381df0… (recorded in a99811ee0), scan_limits.py 90123ba1… (run-bigdm-5),
  u0 = 0.5. The pilot judgements are 75feacb02.
- *xs1b* (toys/global-gv-xs1b.json f25e1b7db9cb4d14293bd1c46cef61f2cf7375470c90b789793a3127a8fdc132; final-xs1b
  cef44270…):
  - t_obs = max q0 = 5.66 at 200 GeV; p_local 8.67e-3 (Z_local 2.38);
  - N(0.5) = 1 upcrossing (90 GeV);
  - **p_global 0.084, Z_global 1.38.**
- *xs2b* (toys/global-gv-xs2b.json c69a49798b49621fc85105535ed0fe6ed0e00d21cae7e83a17c3f99cacc57841; final-xs2b
  87e08e3f…):
  - t_obs = 7.66 at 160 GeV; p_local 2.82e-3 (Z_local 2.77);
  - N(0.5) = 1 (70 GeV);
  - **p_global 0.031, Z_global 1.87.**
- *Stated with the result:*
  - This is P2-R8's Gross–Vitells fallback applied under escalations 106/107, because the pilot face fractions are
    0.95 (xs1b) and 0.81 (xs2b), both ≥ 0.20. It is asymptotic, not toy-calibrated, and not taken after the 2 % stop.
    scan_limits' built-in note ("used only after the 2% toy stop") is the unchanged code's text; the record's rule
    field states escalation 106.
  - N(u0) comes from the single observed scan.
  - The observed q0(m) mixes source models by anchor scope (base, a2–a6 for xs1b; base, a2–a5 for xs2b). Its
    largest step between neighbouring masses is 0.86 (xs1b) and 1.15 (xs2b), both at 260 GeV. The upcrossings are
    counted on the scan as it is.
  - Informational only, not a result: 4 of the 100 pilot toys per set reach t_obs, all of them face toys.
- *P25:* lanes/bigdm/p25-big-rows.json 8684b2fc5a8e7cae758f4c87d7909cd2dc301993b947fcaece9cf6169fc6e352 holds the BIG
  final rows with these global significances, for lane dm or main to merge into slimdm/p25-family-table-draft.json.
  There is no survival statement before the P25 toy-calibration rule.

## Escalation 112 detail (P2 review fix, 2026-12-05)

Appended after the escalation-111 move; everything above this heading is unchanged (its first 428,113 bytes keep
sha256 6a447b111bb9be0b17f9f1a853ae8d66e6468c93d5951e05184c32b609ce7f55). Every number below comes from
`lanes/dm/slimdm/review-fix/review-fix-sidecar.json` sha256 151d8721a4b6d5dec54dc5d803b6a7f7259fa1b05c813d70575e232d30fb2206,
written by p2_review_fix.py 89fb4f32 (recorded in c41f48773). The summary and the verdicts are in VALIDATION.md.

### B1: rows marked not computed (χ²(ŝ) − χ²_null > 0.01; all use anchor a2b for ŝ and s_up, all at δγ_inj = 0)

| combination | template set | limits before → after | B1 rows (mass GeV: χ²(ŝ) − χ²_null) | a2b rows kept, labelled mixed-model |
|---|---|---|---|---|
| SLIM xs1 | bb-nfw nominal | 47 → 38 of 53 | 2500: +0.18, 3000: +0.71, 4000: +1.35, 5000: +1.74, 6000: +2.02, 7000: +2.24, 8000: +2.44, 9000: +2.59, 10000: +2.73 | 9 |
| SLIM xs1 | bb-nfw ratio-scaled | 48 → 39 of 53 | 2500: +0.26, 3000: +0.78, 4000: +1.41, 5000: +1.80, 6000: +2.07, 7000: +2.29, 8000: +2.49, 9000: +2.64, 10000: +2.78 | 9 |
| SLIM xs1 | WW-nfw nominal | 33 → 27 of 43 | 1500: +0.08, 1700: +0.57, 2000: +1.25, 2500: +2.12, 3000: +2.76, 4000: +3.63 | 11 |
| SLIM xs1 | WW-nfw ratio-scaled | 34 → 28 of 43 | 1500: +0.16, 1700: +0.65, 2000: +1.32, 2500: +2.18, 3000: +2.81, 4000: +3.67 | 11 |
| SLIM xs1 | bb-cosmixs-nfw nominal | 13 → 10 of 13 | 3000: +1.15, 5000: +2.13, 10000: +3.15 | 2 |
| SLIM xs1 | bb-cosmixs-nfw ratio-scaled | 13 → 10 of 13 | 3000: +1.21, 5000: +2.19, 10000: +3.20 | 2 |
| SLIM xs1 | bb-einasto nominal | 48 → 39 of 53 | 2500: +0.19, 3000: +0.71, 4000: +1.35, 5000: +1.74, 6000: +2.02, 7000: +2.24, 8000: +2.44, 9000: +2.59, 10000: +2.74 | 9 |
| SLIM xs1 | bb-einasto ratio-scaled | 48 → 39 of 53 | 2500: +0.26, 3000: +0.78, 4000: +1.41, 5000: +1.80, 6000: +2.08, 7000: +2.29, 8000: +2.49, 9000: +2.64, 10000: +2.79 | 9 |
| SLIM xs1 | bb-nfw-core0.5 nominal | 13 → 10 of 13 | 3000: +0.71, 5000: +1.74, 10000: +2.73 | 2 |
| SLIM xs1 | bb-nfw-core0.5 ratio-scaled | 13 → 10 of 13 | 3000: +0.78, 5000: +1.80, 10000: +2.78 | 2 |
| SLIM xs2 | bb-nfw nominal | 44 → 32 of 53 | 800: +0.09, 1700: +0.32, 2000: +0.77, 2500: +1.34, 3000: +1.79, 4000: +2.33, 5000: +2.64, 6000: +2.86, 7000: +3.03, 8000: +3.18, 9000: +3.30, 10000: +3.41 | 6 |
| SLIM xs2 | bb-nfw ratio-scaled | 47 → 34 of 53 | 800: +0.18, 1500: +0.07, 1700: +0.40, 2000: +0.85, 2500: +1.42, 3000: +1.86, 4000: +2.38, 5000: +2.70, 6000: +2.91, 7000: +3.08, 8000: +3.23, 9000: +3.35, 10000: +3.46 | 5 |
| SLIM xs2 | WW-nfw nominal | 20 → 13 of 43 | 1100: +0.24, 1200: +0.62, 1300: +0.94, 1500: +1.48, 1700: +1.90, 2000: +2.46, 2500: +3.15 | 8 |
| SLIM xs2 | WW-nfw ratio-scaled | 20 → 13 of 43 | 1100: +0.34, 1200: +0.71, 1300: +1.02, 1500: +1.55, 1700: +1.97, 2000: +2.52, 2500: +3.20 | 8 |
| SLIM xs2 | bb-cosmixs-nfw nominal | 12 → 8 of 13 | 2000: +1.12, 3000: +2.19, 5000: +2.97, 10000: +3.75 | 1 |
| SLIM xs2 | bb-cosmixs-nfw ratio-scaled | 12 → 9 of 13 | 2000: +1.20, 3000: +2.25, 5000: +3.02 | 1 |
| SLIM xs2 | bb-einasto nominal | 45 → 33 of 53 | 800: +0.09, 1700: +0.32, 2000: +0.77, 2500: +1.35, 3000: +1.80, 4000: +2.33, 5000: +2.64, 6000: +2.86, 7000: +3.03, 8000: +3.19, 9000: +3.30, 10000: +3.42 | 6 |
| SLIM xs2 | bb-einasto ratio-scaled | 47 → 34 of 53 | 800: +0.19, 1500: +0.08, 1700: +0.41, 2000: +0.85, 2500: +1.42, 3000: +1.86, 4000: +2.39, 5000: +2.70, 6000: +2.91, 7000: +3.08, 8000: +3.23, 9000: +3.35, 10000: +3.46 | 5 |
| SLIM xs2 | bb-nfw-core0.5 nominal | 11 → 7 of 13 | 2000: +0.77, 3000: +1.79, 5000: +2.64, 10000: +3.41 | 1 |
| SLIM xs2 | bb-nfw-core0.5 ratio-scaled | 13 → 9 of 13 | 2000: +0.85, 3000: +1.86, 5000: +2.70, 10000: +3.46 | 1 |

- SLIM xs1: 60 of 310 computed rows; largest excess 3.67; bb̄-NFW nominal limits 47 → 38 of 53; q0 at 750 / 800 GeV 5.32 / 0.89; Z_global recomputed with the B1 masses dropped 2.2388 (recorded 2.2388, N(0.5) = 1).
- SLIM xs2: 79 of 271 computed rows; largest excess 3.75; bb̄-NFW nominal limits 44 → 32 of 53; q0 at 750 / 800 GeV 4.07 / 0.00; Z_global recomputed with the B1 masses dropped 2.3554 (recorded 2.3554, N(0.5) = 1).
- BIG xs1: no row with χ²(ŝ) − χ²_null > 0.01 (168 computed rows); no computed row at δγ_inj = 0; Z_global recomputed 1.3762 (recorded 1.3762).
- BIG xs2: no row with χ²(ŝ) − χ²_null > 0.01 (237 computed rows); no computed row at δγ_inj = 0; Z_global recomputed 1.8706 (recorded 1.8706).

### S2: coverage claimed beyond a closer failed base check

| combination | r_acc_0 | failed base checks inside r_acc_0 (d: Δχ²) | q0 rows / limits on base points beyond the innermost failure (before B1, of computed) | same after B1 |
|---|---|---|---|---|
| BIG xs1 | 1.044 | none | 0 / 0 of 168 | 0 / 0 of 168 |
| BIG xs2 | 1.353 | 1.060: +0.073, 1.103: +0.140, 1.151: +0.080 | 24 / 103 of 237 | 24 / 103 of 237 |
| SLIM xs1 | 1.763 | 1.411: -0.104, 1.576: +0.540 | 40 / 40 of 310 | 40 / 40 of 250 |
| SLIM xs2 | 1.573 | 1.527: +0.611 | 7 / 11 of 271 | 7 / 11 of 192 |

Sensitivity (information only, no rule change): r_acc of the base model cut at the innermost failed check; base-model points beyond it become not computed unless that exact point has a passed direct check; no anchor re-selection (an upper bound on the loss).

| combination | template set | local values lost | limits lost | limits after cut | governing maximum after cut |
|---|---|---|---|---|---|
| BIG xs2 | bb-nfw nominal | 4 | 14 | 21 | 160 GeV, 2.77 |
| BIG xs2 | bb-nfw ratio-scaled | 4 | 15 | 22 | 150 GeV, 2.75 (moves) |
| BIG xs2 | WW-nfw nominal | 2 | 16 | 13 | 150 GeV, 3.10 |
| BIG xs2 | WW-nfw ratio-scaled | 2 | 17 | 12 | 150 GeV, 3.11 |
| BIG xs2 | bb-cosmixs-nfw nominal | 1 | 4 | 5 | 200 GeV, 2.60 |
| BIG xs2 | bb-cosmixs-nfw ratio-scaled | 1 | 4 | 5 | 200 GeV, 2.60 |
| BIG xs2 | bb-einasto nominal | 4 | 13 | 23 | 160 GeV, 2.77 |
| BIG xs2 | bb-einasto ratio-scaled | 4 | 15 | 22 | 150 GeV, 2.75 (moves) |
| BIG xs2 | bb-nfw-core0.5 nominal | 1 | 2 | 6 | 200 GeV, 2.69 |
| BIG xs2 | bb-nfw-core0.5 ratio-scaled | 1 | 3 | 5 | 200 GeV, 2.70 |
| SLIM xs1 | bb-nfw nominal | 4 | 3 | 35 | 240 GeV, 3.07 |
| SLIM xs1 | bb-nfw ratio-scaled | 4 | 4 | 35 | 240 GeV, 3.08 |
| SLIM xs1 | WW-nfw nominal | 12 | 8 | 19 | 280 GeV, 3.48 |
| SLIM xs1 | WW-nfw ratio-scaled | 12 | 9 | 19 | 260 GeV, 3.47 |
| SLIM xs1 | bb-cosmixs-nfw nominal | 0 | 2 | 8 | 200 GeV, 2.87 |
| SLIM xs1 | bb-cosmixs-nfw ratio-scaled | 0 | 2 | 8 | 200 GeV, 2.87 |
| SLIM xs1 | bb-einasto nominal | 4 | 4 | 35 | 240 GeV, 3.07 |
| SLIM xs1 | bb-einasto ratio-scaled | 4 | 4 | 35 | 240 GeV, 3.09 |
| SLIM xs1 | bb-nfw-core0.5 nominal | 0 | 2 | 8 | 300 GeV, 2.88 |
| SLIM xs1 | bb-nfw-core0.5 ratio-scaled | 0 | 2 | 8 | 300 GeV, 2.88 |
| SLIM xs2 | bb-nfw nominal | 1 | 0 | 32 | 240 GeV, 3.17 |
| SLIM xs2 | bb-nfw ratio-scaled | 1 | 2 | 32 | 240 GeV, 3.17 |
| SLIM xs2 | WW-nfw nominal | 1 | 0 | 13 | 240 GeV, 3.63 |
| SLIM xs2 | WW-nfw ratio-scaled | 1 | 1 | 12 | 240 GeV, 3.61 |
| SLIM xs2 | bb-cosmixs-nfw nominal | 0 | 1 | 7 | 200 GeV, 3.04 |
| SLIM xs2 | bb-cosmixs-nfw ratio-scaled | 1 | 1 | 8 | 200 GeV, 3.05 |
| SLIM xs2 | bb-einasto nominal | 1 | 1 | 32 | 240 GeV, 3.17 |
| SLIM xs2 | bb-einasto ratio-scaled | 1 | 2 | 32 | 240 GeV, 3.17 |
| SLIM xs2 | bb-nfw-core0.5 nominal | 0 | 1 | 6 | 200 GeV, 2.98 |
| SLIM xs2 | bb-nfw-core0.5 ratio-scaled | 0 | 2 | 7 | 200 GeV, 3.00 |

BIG xs1: no failed base check inside r_acc_0; nothing changes.

### S3: face fractions against the χ²₅ tail beyond r_acc_0

| combination | r_acc_0 | predicted P(χ²₅ > r_acc_0²) | measured pilot face fraction (100 toys) |
|---|---|---|---|
| BIG xs1 | 1.044 | 0.955 | 0.95 |
| BIG xs2 | 1.353 | 0.872 | 0.81 |
| SLIM xs1 | 1.763 | 0.683 | 0.80 |
| SLIM xs2 | 1.573 | 0.780 | 0.87 |

### S4: local lines with Z_local ≥ 3 outside the 53-mass bb̄-NFW nominal trials set

Own-grid value: the Gross–Vitells form of scan_limits.gross_vitells over the line's own ŝ-covered q0 sequence in mass order, u0 = 0.5, N = upcrossings of 0.5 (+1 if the scan starts above 0.5, at least 1). Before B1 the B1 masses (q0 = 0) sit in the sequence; after B1 they are dropped. The caution quotes the smaller value. Information only: no correction over channel or halo.

| combination | template set | best mass | Z_local | limit at that mass | N before / after B1 | own-grid Z before / after B1 |
|---|---|---|---|---|---|---|
| BIG xs2 | WW-nfw nominal | 150 GeV | 3.10 | yes | 1 / 1 | 2.28 / 2.28 |
| BIG xs2 | WW-nfw ratio-scaled | 150 GeV | 3.11 | yes | 1 / 1 | 2.28 / 2.28 |
| SLIM xs1 | bb-nfw ratio-scaled | 240 GeV | 3.08 | yes | 1 / 1 | 2.26 / 2.26 |
| SLIM xs1 | WW-nfw nominal | 280 GeV | 3.48 | no | 2 / 1 | 2.50 / 2.72 |
| SLIM xs1 | WW-nfw ratio-scaled | 260 GeV | 3.47 | yes | 2 / 2 | 2.48 / 2.48 |
| SLIM xs1 | bb-einasto nominal | 240 GeV | 3.07 | yes | 1 / 1 | 2.24 / 2.24 |
| SLIM xs1 | bb-einasto ratio-scaled | 240 GeV | 3.09 | yes | 1 / 1 | 2.26 / 2.26 |
| SLIM xs2 | bb-nfw ratio-scaled | 240 GeV | 3.17 | yes | 1 / 1 | 2.36 / 2.36 |
| SLIM xs2 | WW-nfw nominal | 240 GeV | 3.63 | no | 2 / 2 | 2.68 / 2.68 |
| SLIM xs2 | WW-nfw ratio-scaled | 240 GeV | 3.61 | no | 2 / 2 | 2.65 / 2.65 |
| SLIM xs2 | bb-cosmixs-nfw nominal | 200 GeV | 3.04 | no | 1 / 1 | 2.20 / 2.20 |
| SLIM xs2 | bb-cosmixs-nfw ratio-scaled | 200 GeV | 3.05 | yes | 2 / 2 | 1.95 / 1.95 |
| SLIM xs2 | bb-einasto nominal | 240 GeV | 3.17 | yes | 1 / 1 | 2.36 / 2.36 |
| SLIM xs2 | bb-einasto ratio-scaled | 240 GeV | 3.17 | yes | 1 / 1 | 2.36 / 2.36 |
| SLIM xs2 | bb-nfw-core0.5 ratio-scaled | 200 GeV | 3.00 | yes | 1 / 1 | 2.15 / 2.15 |

### S1: goodness of fit per null (from each null record's `gof`)

| combination | joint χ²/192 (p) | p flux χ²/72 (p) | p̄/p χ²/58 (p) | p̄/p 8.48–41.9 GV χ²/20 (p) | p̄/p p after DM, all of q0 credited (bound) |
|---|---|---|---|---|---|
| BIG xs1 | 440.3 (1.5e-21) | 268.3 (2.1e-24) | 112.2 (2.6e-05) | 57.5 (1.7e-05) | ≤ 8e-05 |
| BIG xs2 | 451.3 (6.4e-23) | 273.3 (3.2e-25) | 118.5 (4.8e-06) | 61.5 (4.1e-06) | ≤ 3e-05 |
| SLIM xs1 | 546.1 (1.1e-35) | 380.0 (2.1e-43) | 122.1 (1.8e-06) | 61.5 (4.2e-06) | ≤ 2e-05 |
| SLIM xs2 | 551.6 (1.7e-36) | 379.3 (2.8e-43) | 128.9 (2.7e-07) | 61.4 (4.3e-06) | ≤ 3e-06 |

### S5: computed limits at δγ_inj = 0

- BIG xs1: 0 before B1, 0 after.
- BIG xs2: 0 before B1, 0 after.
- SLIM xs1: 126 before B1, 66 after (all remaining ones are a2b mixed-model rows).
- SLIM xs2: 121 before B1, 42 after (all remaining ones are a2b mixed-model rows).

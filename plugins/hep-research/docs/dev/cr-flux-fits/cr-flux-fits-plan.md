# AMS-02 Cosmic-Ray Flux Fits for hep-research: Nuclei, Antiprotons, Positrons and Time Variation

| Item | Content |
|---|---|
| Version | r15 (final), 2026-11-14 (checked against hep-research 0.66.1) |
| Baseline | hep-research 0.66.1, contracts 3.27.0, `CORE_VERSION` 1.13.1, adapter `cr-propagation` 0.3.0 (providers usine and dragon2 0.3.0, emulator 1.0.0) |
| Relation to the existing plan | Companion to `docs/dev/cr-propagation/cr-propagation-plan.md` (r3). r3 covers secondary-nucleus ratios and radioactive clocks only; this plan extends the same providers, likelihood and degeneracy tools to primary nuclei, antiprotons, positrons and time series. Execution is self-contained: Technical Approach §0 is this plan's autonomous-execution protocol, adapted from r3 §0 and from the r4 workflow `docs/dev/cr-propagation/workflow-r4.md` that ran the r3 campaign, and lists at its start the r3 and r4 files it uses; Appendix A amends r3's text |
| Execution mode | Autonomous between two checkpoints: CP0 (the maintainer answers the decision record once, §0.2) and CP1 (the maintainer reviews and merges, §0.11). Roles: orchestrator (main session), workers and independent verifiers (subagents). Runs on a Linux cluster with Slurm (D2): WPs in parallel by wave, each in its own git worktree, and the runs inside each WP in parallel as partitioned campaigns (D15, §0.13) |
| Campaign files | Written by P0 to `docs/dev/cr-flux-fits/` (new): `workflow.json`, `decisions.md`, `acceptance.json`, `status.json`, `escalations.md`, `approvals.md`, `workflow_check.py`; at RC `campaign-report.md` and `pr-draft.md` |
| Language | English, translated from the Traditional Chinese original `cr-flux-fits-plan.zh.md`; the two are edited together; if they differ, report it instead of choosing one |
| Readers | The orchestrator (Claude main session) and its worker and verifier subagents; the researchers who review it |

All paths are relative to the plugin root `plugins/hep-research/`.

**Contents**

- [Background](#background)
  - [How to execute this document (read first)](#how-to-execute-this-document-read-first)
  - [Glossary](#glossary)
  - [What exists today [C]](#what-exists-today-c)
  - [r3 F1 convergence: the prerequisite of this plan [C]](#r3-f1-convergence-the-prerequisite-of-this-plan-c)
  - [Why a separate plan](#why-a-separate-plan)
- [Objective](#objective)
  - [Stage map](#stage-map)
- [Scope](#scope)
  - [In Scope](#in-scope)
  - [Out of Scope](#out-of-scope)
- [Repository Context](#repository-context)
  - [Rules enforced by checks [C]](#rules-enforced-by-checks-c)
  - [Physics and numerical rules (new; numbering continues r3)](#physics-and-numerical-rules-new-numbering-continues-r3)
  - [Canonical parameter names (N13; new, must pass the naming gate)](#canonical-parameter-names-n13-new-must-pass-the-naming-gate)
  - [File ownership of new components](#file-ownership-of-new-components)
- [Technical Approach](#technical-approach)
  - [§0 Autonomous execution protocol](#0-autonomous-execution-protocol)
    - §0.1 Preconditions · §0.2 CP0 decision record · §0.3 P0 bootstrap · §0.4 ENV · §0.5 Branches, worktrees, merges · §0.6 Main loop · §0.7 Limits · §0.8 Messages · §0.9 Stops and escalations · §0.10 Resumption · §0.11 RC and CP1 · §0.12 Conventions · §0.13 Parallel execution on Slurm
  - [§1 Architecture](#1-architecture)
    - WP cards: [§F1C](#f1c-r3-f1-convergence-first-wp-gate-f) · [§G1](#g1-fit-side-isotopic-modulation) · [§G2](#g2-text-fixes-and-r3-amendments) · [§G3](#g3-observables-and-axes) · [§H1](#h1-data-transcription-and-latest-results) · [§H2](#h2-model-supplied-covariances) · [§M1](#m1-modulation-model-library) · [§N1](#n1-shared-lis-and-voyager-anchor) · [§N2](#n2-primary-providers-and-hardening) · [§P1](#p1-p̄-source-term-and-propagation) · [§P2](#p2-p̄p-fit-and-dark-matter-search) · [§E1](#e1-e-phenomenological-fit) · [§E2](#e2-lepton-provider-and-extra-sources-optional) · [§T1](#t1-time-series-fit-tool) · [§T2](#t2-charge-sign-and-polarity-reversal) · [§R](#r-reproduction-targets-and-tolerances-q6-answered) · [§V1](#v1-capability-map-and-routing)
- [Deliverables](#deliverables)
- [Acceptance Criteria](#acceptance-criteria)
  - [Workflow (WF) and ENV](#workflow-wf-and-env)
  - [All WPs (ALL)](#all-wps-all)
  - [F1C](#f1c)
  - [G](#g)
  - [H](#h)
  - [M, N, P, E, T (suggested defaults)](#m-n-p-e-t-suggested-defaults)
  - [R, V](#r-v)
- [Validation](#validation)
- [Open Questions](#open-questions)
- [References](#references)
  - [Repository (read at 0.66.1)](#repository-read-at-0661)
  - [External (consulted 2026-11-13; recheck [V] items with hep-citations when a WP starts)](#external-consulted-2026-11-13-recheck-v-items-with-hep-citations-when-a-wp-starts)
  - [Appendix A: amendments to r3 (written by G2)](#appendix-a-amendments-to-r3-written-by-g2)
  - [Version history](#version-history)

## Background

#### How to execute this document (read first)

This document is written to be executed by agents without a person in the loop between two checkpoints: **CP0**, where the maintainer answers the decision record once (Technical Approach §0.2), and **CP1**, where the maintainer reviews the result and merges it (§0.11). Everything in between follows §0. The design follows the r4 workflow that ran the r3 campaign (`docs/dev/cr-propagation/workflow-r4.md` [C]); this document repeats every rule it needs, so it does not depend on reading r4.

If you are the **main session (orchestrator)**:

1. Check the preconditions of §0.1 (git repo, plugin root, host). If one fails, stop and ask for D1 or D2.
2. Read the CP0 decision record (§0.2). D1 (repo path), D15's exception and D16 (Slurm site parameters and shared paths) have no default, and D2's cluster has a default (NSTCCore) that the maintainer confirms: ask for these four once, together, if they are not given, then never ask anything else until CP1. D10 and Q10 are open but have defined defaults, so they are not asked. At CP0 the maintainer also reviews the whole record, including D7's 2600-run cap. A new question that arises goes to the escalation queue (§0.9), not to the user.
3. Run P0 (§0.3): create the integration worktree, write the campaign files, freeze the acceptance list.
4. Dispatch ENV (§0.4) to build USINE and DRAGON2 on the cluster and probe the host's capabilities.
5. Run the main loop of §0.6, in parallel by wave and with the runs inside each WP parallelized on Slurm (§0.13), until every work package is in a terminal state or a limit of §0.7 is reached.
6. Run RC (§0.11), write the campaign report and the pull-request draft, notify the maintainer (D13) and stop.

If you are a **worker**: you receive an assignment message (§0.8). Read Background to learn what exists; do not redo it. Do the steps of your WP card in Technical Approach, meet its acceptance criteria and the `ALL-` criteria, run Validation, and return the report of §0.8. The orchestrator has already created your worktree; edit code only there. Besides it you may create your run worktrees `<toplevel>/.claude/worktrees/crflux-<wp>-run<k>`, write under `$CRFLUX_OUT/<wp>/` (never `$CRFLUX_OUT/approvals/` or `answers.md`), and, for ENV and for F1C's patched USINE only, build into its prefix of D16. Never submit Slurm jobs and never wait for them: freeze your campaigns, write the resume note and return WAITING_JOBS (§0.13); you are resumed with the outcomes. Take conventions, formulas and units only from the physics rules in Repository Context and their cited sources, never from memory; check every literature number with hep-citations first.

If you are a **verifier**: you receive the WP card, its frozen acceptance entries and the branch name only (§0.8). Work in the detached worktree the orchestrator created for you at the worker's HEAD, run the checks yourself on the worker's recorded outputs and return PASS or REWORK with evidence; never change code and never run compute. If a check needs a run the worker did not record, return REWORK naming that run; the worker records it at its next dispatch, and the verifier never runs it.

If you are a **submission approver**: you receive one submission request (request id, bundle digest, config hash, kind `pilot`, `full` or `resubmit`, chunk ids, run-worktree commit, campaign kind, runs per chunk), its campaign config and the WP id, and you may read the integration branch (`workflow.json`, `decisions.md`, `approvals.md`, the dispatch table), the run totals in `status.json` and the WP's run worktree. Check every item of the approval policy (§0.13), write the verdict file `$CRFLUX_OUT/approvals/<request id>.json` (APPROVE or REJECT, each item's result) and stop; never submit, never edit the bundle, never judge physics.

**Before starting:** if `origin/main` is beyond 0.66.1, read the new CHANGELOG entries, recheck every [C] item here, and report any difference; if an item a WP relies on differs, that WP becomes an escalation of type `repo-mismatch` (§0.9) before any change; a release that changes none of them needs no stop.

#### Glossary

| Term | Meaning |
|---|---|
| [C] Confirmed | Read directly in the 0.66.1 repository or a source that was read |
| [I] Inferred | Drawn from [C] items; verify before acting |
| [V] To verify | A literature fact; check it with hep-citations when the WP starts |
| LIS | Local interstellar spectrum, shared across all periods and charge signs |
| Period | One data-taking interval (for example one Bartels rotation, 27 days) |
| Reproduction target | A published result reproduced from public data, within a tolerance the user confirmed beforehand (as r3 F1) |
| WP | Work package: one card in Technical Approach, one worktree, one branch, one verifier verdict |
| CP0, CP1 | The two human checkpoints: the decision record answered before the run (§0.2), and the review and merge after RC (§0.11) |
| Orchestrator, worker, verifier | The main session that dispatches and merges; the subagent that implements one WP; the independent subagent that checks it (§0.2, Roles) |
| Gate F | Opened by F1C-1 to F1C-6: outside ENV, F1C and F1Cb, no campaign that fits through an external-code provider (USINE, DRAGON2) is approved before F1C merges; its run worktree must descend from F1C's merge commit (approval item 8; in mode A the worker's own check before the run, rechecked by the orchestrator; checked by WF-14) |
| Wave | A WP's depth in the prerequisite graph (dispatch table, §0.4); WPs of one wave can run in parallel |
| Integration branch | `worktree-crflux-integration`: every verified WP is merged here; `main` is changed only at CP1 |

#### What exists today [C]

| Topic | Exists | Gap |
|---|---|---|
| Secondary-nucleus propagation fits | r3 campaign merged 20 of 24 WPs: `cr-provider/1`; closed-form, USINE, DRAGON2 and emulator providers; `propagation_fit.py` (shared LIS, `phi_<period>_gv` per period, cross-section nuisances, covariance alternatives, object-form degeneracies); `degeneracy.py` | No F1 fit (Génolini 2019 reproduction) reaches the convergence verdict, so F1-1 is not met and F3 (v1 entry) is not done; GALPROP `unavailable`. Solved first by F1C |
| Provider observables | The observables declared in `adapter.json` are only `B/C`, `Be/B`, `10Be/9Be` | No primary fluxes (p, He, C, O, ...), no p̄, p̄/p, e⁺ or e⁺/(e⁺+e⁻) |
| AMS data | Seven dataset-records in `profiles/experiments/ams-02/datasets/` (p 2015, B/C 2016, p̄/p 2016, e⁺ 2019, e⁺ fraction 2013/2014, He isotopes 2019) | All metadata only: `unresolved_inputs` says "data values, uncertainties and covariance: transcribe … before use"; the p̄ record is the 2016 result (1–450 GV, C06); newer ones exist: the review's time-integrated p̄ flux over 1–525 GV (C74) and PRL 134, 051002 (2025) with p̄, p, e⁻, e⁺ tables per Bartels rotation (C07) |
| Primary spectral shape | `skills/hep-measurement/scripts/cr_spectrum_powerlaw_fit.py` (single, broken, smooth-broken; closed form in log-log; index only); `covariance_fit.py break-scan` (toy-calibrated, non-Wilks) | No primary fit together with modulation, LIS and covariance |
| Antiprotons | `profiles/theory/cr-secondary-antiprotons`: source term q(T), TOY cross sections; external benchmark against di Mauro 2014 pp, 12 of 15 reproduced | A source term only, cannot drive a propagation fit (its index.md says so); no p̄ propagation, tertiaries or losses; no dark-matter search workflow |
| Positrons | `skills/hep-theory/scripts/lepton_energy_losses.py`; `cosmic-ray-new-physics.md` (rules for DM and pulsar interpretation); `anthropic-skills:charge-confusion-analysis` | No e⁺ fit tool; no lepton provider with energy losses; r3 Out of Scope lists leptons |
| Solar modulation | `solar_modulation_force_field.py` (with `--lis-table`, tool contract); provider-side isotopic modulation (USINE, K2, a declared exception); `bartels_rotation.py`; `solar-modulation-models.md` (energy-dependent FF, Cholis 2016, Kuhlen–Mertsch 2019, numerical models, as text only) | **The fit-side isotopic modulation path is "documented but not implemented"** (0.45.0 known issue); no modulation model other than the force field exists as code; no charge-sign-dependent model |
| Time series | `time-series-inference.md` (time-bin covariance, Peelle, joint fits, multi-era); `periodicity_scan.py` (with red-noise surrogates); `time_structure.py`; AMS profile `time-dependent-analysis.md` | Joint multi-period fits only through a hand-written plug-in for `covariance_fit.py --allow-plugin`; no dedicated tool for hundreds of periods with a shared LIS; the cross-period correlation of AMS systematics is [Unknown] in the ledger |
| Text | "Tool coverage" in `skills/hep-theory/references/cosmic-ray-propagation.md` | Stale: still says USINE is `proposed` and "No propagation code is used in a fit to real data", which no longer matches USINE and F1 since 0.43.0 |

#### r3 F1 convergence: the prerequisite of this plan [C]

The maintainer decided on 2026-11-13 that r3 F1 must converge before this plan's fits run (Q4). State of record (VALIDATION.md CRPROP-F1, CRPROP-K1): USINE V3.5 prints 6-significant-digit tables, so -2 ln L carries numerical noise. Under K1's noise-aware rule (EDM ≤ max(1e-5, σ_f), with steps of up to one conditional σ), none of BIG, SLIM or QUAINT-Vc0 converges: the EDMs are 0.0103, 0.0147 and 0.0113 against thresholds 0.00172, 0.00240 and 0.00342. δ and K10 lie inside the D9 windows for all three. K1's attribution: the observed EDMs are about 9–58 times the noise contribution to EDM that the white-noise floor of its ±0.04σ stencil predicts (σ_f²V/4, with V the sum of the variance inflation factors of the judged coordinates: 1.17e-3, 2.5e-4, 9.7e-4 for BIG, SLIM and QUAINT-Vc0; VALIDATION.md CRPROP-K1 prints 1.1e-4 for BIG, an arithmetic slip of a factor 10), and 3–6 times the acceptance thresholds, so either a numerical error smooth on that scale (absorbed by the stencil's quadratic) or the truncation of central differences in these strongly correlated fits (variance inflation 176–1575) dominates, or both. SLIM's full Newton step raised -2 ln L by 0.019, which the EDM had predicted as a fall of 0.029. K1's budget (548 of 600 runs) left nothing to separate the two causes. Separately, -2 ln L is 83–90 against about 62 in the paper (data file not shipped, USINE V3.4 vs V3.5, C/N/O normalisation; CRPROP-F1); this is not part of D9, but it is attributed.

#### Why a separate plan

The r3 design (provider protocol, decomposed evaluation, P1–P15) is sound, but each new topic has physics and statistics problems r3 does not handle:

- **Primary nuclei:** the LIS and the modulation potential φ are strongly degenerate at low rigidity (`solar-modulation-models.md`: φ has no absolute meaning, it is defined only for a given LIS). This needs an anchor outside the heliosphere (Voyager 1) or a fixed LIS convention. Testing for the hardening near 200 GV is a Davies problem.
- **Antiprotons:** production cross-section uncertainties and the correlation of the data systematics drive the conclusion. Heisig, Korsmeier and Winkler 2020 show that once the correlations of the AMS systematics (absorption cross sections in the detector) are included, the dark-matter preference at 10–20 GV is no longer significant; its abstract puts the global significance below 1σ once all systematics are included (read 2026-11-13; numbers in §R). The covariance model is therefore a first-class model alternative, not a footnote.
- **Positrons:** energy losses limit propagation to a few kpc, so results depend on the local source distribution. In AMS's "diffuse + source term with cutoff" parametrization, the cutoff test sits on the 1/E_s = 0 boundary, and E_s is not identifiable when the source amplitude is 0 (Davies). AMS reports E_s = 810 (+310/−180) GeV over 0.5–1000 GeV, with 1/E_s = 0 at 4.07σ obtained by mapping Δχ² contours, a Wilks-type reading (AMS profile C97 [C]); a toy calibration on the boundary may give a different number.
- **Time variation:** below about 10 GV modulation depends on charge sign (AMS profile C07, C41). Hundreds of periods make the parameter count grow linearly, so the propagation code cannot run once per period. The cross-period correlation of systematics is [Unknown] in the AMS ledger (not in the text read).

## Objective

The plugin can fit public AMS-02 data on primary nuclei, antiprotons, positrons and their time variation within one likelihood framework: a shared LIS, exchangeable modulation models (including charge-sign-dependent ones), per-period parameters, cross-section and data-covariance model alternatives, and toy calibration of non-standard tests (boundaries, Davies, look-elsewhere).

**Definition of done (per track; the plan is done when every track is done or recorded `unavailable` with its reason, and V1 lists only passed tracks):**

1. Fit-side isotopic modulation is implemented and agrees with provider-side modulation at the same test point. At least three modulation models exist (force field, energy-dependent FF, one charge-sign-dependent model), all called through one tool contract.
2. Primary nuclei (p, He, then C, O), p̄/p and e⁺ each have a provider or profile prediction that enters `propagation_fit.py` (or its time-series extension), or, for E1's top-of-atmosphere parametrization, `covariance_fit.py`, and passes the comparison gate.
3. The time-series fit tool fits at least 100 periods with a shared LIS, solves the per-period parameters by profiling, and its cost does not scale as periods × propagation calls.
4. Each of the four tracks has a reproduction target that passes the §R tolerance table; a partial reproduction with full attribution is recorded but does not count.
5. With the user's consent, the capability map records the new capabilities in their own rows; v1 entry is decided per track and not tied to r3 F3.
6. r3 F1 is closed first: BIG, SLIM and QUAINT-Vc0 converge under a rule fixed before the refits, with the D9 windows unchanged (F1C).

#### Stage map

| WP | Content | Prerequisites (merged) | Weeks | Track | Version effect |
|---|---|---|---|---|---|
| P0 | Bootstrap: integration worktree, campaign files, frozen acceptance list (§0.3) | — | 0 | campaign | — |
| ENV | Builds of USINE and DRAGON2 on the cluster, cross-host check, capability probe (§0.4) | P0 | 0 | campaign | adapter `environment` field |
| F1C | r3 F1 convergence: diagnosis, noise removed at source, whitened verdict, refits (steps 1–5) | P0, ENV | 1–3 | prerequisite | provider `usine` 0.4.0 if its output changes |
| F1Cb | F1C step 6: χ² gap attribution (F1C-7) | F1C, H1 | 5 | prerequisite | — |
| G1 | Fit-side isotopic modulation | G3 | 4–5 | shared | — |
| G2 | Fix stale text; r3 amendment appendix | P0 | 1 | shared | — |
| G3 | Extended observable and axis declarations | P0, ENV | 1–3 | shared | contracts `CV-G3` (minor), `CORE_VERSION` minor (consent D3), provider `usine` minor (`isotopic-lis`) |
| H1 | AMS data transcription and latest-result check | P0 (D4) | 1–4 | data | profile minor |
| H2 | Model-supplied covariances | H1 | 5–6 | data | — |
| M1 | Modulation model library and tool contract | G1 | 6–8 | time | new tool contract: contracts `CV-G3` if still unreleased when M1 merges, else its own minor `CV-M1` |
| N1 | Shared LIS parametrization and Voyager anchor | G1, G3, H1 | 6–8 | nuclei | profile minor (Voyager records) |
| N2 | Primary provider outputs and hardening break | N1, H2, F1C | 9–11 | nuclei | adapter minor |
| P1 | p̄ source-term upgrade and propagation provider | G3, H1 | 5–8 | antiprotons | profile minor, adapter minor |
| P2 | p̄/p fit and dark-matter template search | P1, H2, N2, F1C, M1 | 12–14 | antiprotons | — |
| E1 | e⁺ phenomenological fit (AMS parametrization) | G3, H1, H2 | 7–8 | positrons | — |
| E2 | Lepton provider with losses, extra-source templates | E1, F1C (D11) | 9–13 | positrons | adapter minor |
| T1 | Time-series fit tool | G1, M1, H2, N1 (provider mode is refused while Gate F is closed, T1-6, and is not run in T1) | 9–12 | time | — |
| T2 | Charge sign and polarity reversal | T1, M1 | 13–14 | time | — |
| R1 | Proton smooth break (C78) | H1, F1C | 5–6 | nuclei | — |
| R2 | Heisig et al. 2020, Setup 1 | P2 (else `unavailable`, §0.6) | 15–17 | antiprotons | — |
| R3 | Positron cutoff (C97) | E1, F1C | 9–10 | positrons | — |
| R4 | e⁺/e⁻ polarity transition (C90) | T2, F1C | 15–16 | time | — |
| V1 | Capability map and routing | terminal: R1–R4 and F1Cb (V1 runs if at least one R track passed and F1C-7 is met, otherwise it is skipped; consent D12) | 18 | shared | — |

Gate F = F1C: it blocks every WP that fits through an external-code provider (N2, P2, E2, and any provider-mode run of N1's or T1's code; N1 and T1 themselves merge in spline mode and run no provider mode) and every R WP (each R row lists F1C directly or through P2); data, contract, modulation-library and closed-form work (G, H, M1, N1, E1 without R3) proceed alongside. Gate G = G1–G3; Gate H = H1, H2; Gate N = N1, N2; Gate P = P1, P2; Gate E = E1 (E2 optional); Gate T = M1, T1, T2. After Gates G and H (and Gate F for the provider fits) the four tracks can run in parallel. The weeks are the earliest start and finish after every prerequisite has merged (recomputed from this table). Weeks count from the end of ENV (week 0, whose length depends on the cluster builds). The critical path is G3 → G1 → N1 → N2 → P2 → R2 (H1 in parallel): about 17 weeks, V1 in week 18, week 19 buffer; E2 and the other R WPs run alongside.

## Scope

### In Scope

- Public AMS-02 primary nuclear fluxes (p, He, C, O; optionally Ne, Mg, Si, Fe), p̄ flux and p̄/p, e⁺ flux and positron fraction, time-integrated and per Bartels rotation; and the public non-AMS data that an anchor or a reproduction target needs (Voyager 1 p and He for N1; the AMS/PAMELA p̄ ratio for R2), each labelled with its source.
- Fit-side modulation, a modulation model library, time-series fits, charge-sign comparison.
- A shared LIS (with Voyager 1 data from outside the heliosphere as an anchor), break tests, and dark-matter and pulsar extra-source templates as declared model families.
- Model-supplied covariances (from the systematic breakdown and correlation lengths), and third-party covariances (labelled `user-supplied` or with their third-party source) as model alternatives.
- Amendments to the r3 text (Appendix A).

### Out of Scope

- Non-public AMS data (only through `ams02-research:profile`); no WP in this plan reads access-controlled data.
- Installing or running a numerical heliospheric transport code (HelMod or others); only a place in the provider interface is kept for one.
- Diffuse gamma rays, radio, anisotropy, antideuterons and antihelium.
- Interpretive conclusions ("the p̄ excess is dark matter", "e⁺ come from pulsars"): the tools produce statistical results with model families and calibrated tests only, and interpretation follows "Before stating an interpretation" in `cosmic-ray-new-physics.md`.
- The plugin version, host manifests and release manifests (set by the user at release).

## Repository Context

#### Rules enforced by checks [C]

All of r3 R1–R15 apply (layering, core admission, adapter status, a missing tool gives `failed`, validation and the comparison gate, status labels, exit 3 without a covariance, cross-section sets as model alternatives, criteria first, generated files, schema changes, CLI, packaging, naming, entry budgets). Added after 0.42.0 and binding here [C]:

- From contracts 3.16.0, a `cr-provider/1` declaration's modulation conformance result must carry `provider_version` (`validate.CONFORMANCE_VERSION_FROM`); rerun the gate when the modulation implementation changes.
- core/provider refuses a point with two modulation parameters (`invalid-request`) and an undeclared top-of-atmosphere prediction (invalid response); `propagation_fit.py` refuses a top-of-atmosphere prediction it did not ask for (`double-modulation`).
- `propagation_fit.py` reports an unconverged fit as `not-converged` and writes no statistical-result; `enters_squared` is used only for retries of toy and family-calibration fits.

#### Physics and numerical rules (new; numbering continues r3)

- **P16 LIS and φ.** φ has meaning only for a given LIS; φ values from different LIS are never mixed or averaged. The primary LIS is constrained jointly by an anchor outside the heliosphere (Voyager 1, low energy) and high-energy AMS data; without an anchor, fix one LIS convention and record it.
- **P17 Isotopic modulation (extends r3 P4).** Modulation is applied either fit-side or provider-side, never both. Fit-side modulation acts on each isotope with its Z and A before the sum into elements; a ratio is never modulated directly.
- **P18 Charge sign.** Within one period, particles of opposite charge may have different modulation parameters, segmented by the sign of qA (polarity epoch). The reversal interval (about 2012–2014) is a model alternative, not an interpolation of one model.
- **P19 Energy variable.** Time-integrated e⁺ and e⁻ fluxes are binned in energy (AMS profile C24, C25); daily e± fluxes in rigidity, 1.00–41.9 GV (C40, C41); the 79-rotation lepton fluxes (May 2011–May 2017) in energy, 1–50 GeV (C39, C48, C89); p̄ in rigidity (C06, C07). Fits run on the data's axis; conversions go only through the shared kinematics module. The tables' representative abscissae (Ẽ for an E⁻³ spectrum for leptons, C95; R̃ for R⁻²·⁷ for protons, C79) are for plotting only: fits use bin integrals (r3 P2).
- **P20 Lepton energy losses.** e± propagation must include synchrotron and inverse-Compton (Klein–Nishina) losses. Where the loss time is shorter than the diffusion time, results depend on local sources and the local magnetic field and need model alternatives.
- **P21 p̄ source term.** Production includes pp, pHe, Hep, HeHe, antineutrons and hyperons, following the conventions of profile `theory:cr-secondary-antiprotons`. Cross-section parametrizations (di Mauro 2014, Winkler 2017, Korsmeier 2018, AAfrag) are model alternatives, and their parameter uncertainties enter as nuisances under a hep-theory prescription (r3 R8) [V]. Tertiary p̄ and p̄ energy losses are on, or stated as an approximation.
- **P22 Data covariance.** AMS does not publish full covariance matrices [I, per Heisig 2020 and the F1 experience]. They are modelled from the systematic breakdown, with correlation lengths following the Derome 2019 prescription, a B/C study, so an assumption for other species [V: its abstract describes a covariance matrix of the AMS-02 systematics with an energy correlation length; whether the lengths are per source or one common length is checked in H2 with hep-citations, and H2 (1) uses one common length until then]; correlation lengths are model alternatives and are scanned; absorption-cross-section systematics are strongly correlated across rigidity. A third-party covariance (for example the Heisig 2020 ancillary files) is used only as a model alternative, labelled with its source, except in a reproduction (R2), where it is the reproduced paper's own input (Q3).
- **P23 Period systematics.** Systematics split into time-independent ones (correlated across all periods; entered as explicit nuisances, never put into the covariance, to avoid the Peelle bias of `time-series-inference.md`) and time-dependent ones, whose cross-period correlation length τ is [Unknown] in the AMS ledger (not in the text read) and is a model alternative.
- **P24 Non-standard inference (extends r3 P8).** Toy calibration is needed for two distinct kinds of problem. A null on a boundary (Chernoff: the e⁺ cutoff, testing 1/E_s = 0 with 1/E_s ≥ 0; a dark-matter amplitude ≥ 0) and a parameter not identifiable under the null (Davies: break position when testing for a break; E_s and γ_s when testing for the source term itself, C_s = 0; the dark-matter mass in a mass scan, i.e. look-elsewhere, Gross–Vitells or full toys). T2's families are not nested (the Δt → 0 limit of the logistic is the two-era step model, not the reference with a transition segment, and t_1/2 stays identifiable there), so their comparison is a non-nested test: calibrate the likelihood ratio by toys generated under each family in turn. The pair "two eras, no transition segment" against the logistic is nested at the Δt = 0 boundary (Chernoff), and is calibrated as such. Periodicity searches follow `time-series-inference.md`.
- **P25 Interpretation threshold.** Any excess is recomputed over every surviving cross-section set × covariance model × propagation family × modulation model. A cross-section set, propagation family or modulation model survives when it passes the comparison gate and its toy-calibrated Δχ² against the best model on that axis has p > 0.05. A covariance model is not judged by Δχ² (the data are the same and the χ² scale is what differs, so Δχ² would always remove the correlated model, for example 137.6 against 81.7 in R2); it survives when it passes H2's validation over the covariance set committed in H2-2. Both rules are committed before the run (R9). Every one of the four axes must offer at least two models (propagation: at least BIG and SLIM; modulation: the force field and one M1 alternative), and at least two must survive on each axis; otherwise the result is labelled single-model on that axis and no preference is stated. An excess may be called a preference with respect to that model set only if its global (look-elsewhere-corrected) significance is at least 3σ in every surviving combination, or a higher threshold committed before the run, and the table of combinations is reported.

#### Canonical parameter names (N13; new, must pass the naming gate)

| Quantity | Name | Unit |
|---|---|---|
| LIS spline knot value (species s, knot k) | `lis_<s>_knot_<k>` | — (ln flux) |
| Modulation potential (period p) | `phi_<period>_gv` (existing). The period slot holds a time label only; charge sign is never encoded in it (`propagation_fit.py` builds the name from the dataset's period, and a label such as `2013_pos` would read as a different period; core/provider only matches a pattern that would accept it, so G3 adds a whitelist grammar for the slot, implemented once as a function in `core/provider/` and called wherever a period label enters: `propagation_fit.py` (provider- and fit-side paths) and `modulation_series_fit.py` (spline mode, which calls no provider). Admitted forms: a Bartels rotation `br<NNNN>`; a year `YYYY`; a year range `YYYY_YYYY` (as USINE's declared `phi_2011_2016_gv` uses); a date range `YYYY_MM[_DD]_to_YYYY_MM[_DD]`; and `p<N>` for synthetic configurations only (status `synthetic`). Anything else is refused; test fixtures using other labels are renamed in G3. Charge sign is carried per term by `charge_sign`, see G3). Charge dependence enters through the modulation model's own parameters and the dataset field `charge_sign` (G3); their names are fixed in M1 under the naming gate | GV |
| Cholis 2016 parameters | `phi0_gv`, `phi1_gv`, `R0_mod_gv` | GV |
| Lag of heliospheric inputs | `helio_lag_days` | day |
| e⁺ diffuse term | `C_d`, `gamma_d` | m⁻² sr⁻¹ s⁻¹ GeV⁻¹ (the flux unit, since E₁ and Ê are in GeV); — |
| e⁺ source term | `C_s`, `gamma_s`, `inv_E_s_per_gev` (fit coordinate 1/E_s, 0 allowed) | m⁻² sr⁻¹ s⁻¹ GeV⁻¹; —; GeV⁻¹ |
| Energy-scale nuisance; rigidity-scale nuisance | `energy_scale`; `rigidity_scale` (one parameter shared by all species, Gaussian prior with the width H1 transcribes) | —; — |
| E1's built-in energy shift (Ê = E + shift) | `ehat_shift_gev`: part of the parametrization, not a modulation parameter for core/provider or `propagation_fit.py` | GeV |
| Cross-period correlation length of time-dependent systematics | `tau_corr_days` | day (not C90's delay amplitude, written τ_C90 in §R) |
| Source abundance of element X relative to the reference element | `abund_<X>` | — |
| Charge-sign-dependent modulation term of model m (period p, sign s) | `<m>_<param>_<period>_<s>_gv`, s ∈ {`pos`, `neg`}; the prefix `<m>_` keeps it out of the `phi_<period>_gv` pattern; exact names fixed in M1 and checked by M1-7 | GV |
| Dark-matter mass, cross section | `dm_mass_gev`, `sigma_v_cm3_s` | GeV; cm³/s |

If the naming gate rejects any of these, stop and report; do not choose another name silently.

#### File ownership of new components

| New component | Location | Owner |
|---|---|---|
| Fit-side modulation | `skills/hep-statistics/scripts/propagation_fit.py` (calls the modulation tool contract as a subprocess) | hep-statistics (G1) |
| Modulation model library | new `skills/hep-measurement/scripts/solar_modulation_models.py`; the force-field script stays unchanged | hep-measurement, physics endorsed by hep-theory (M1) |
| Modulation tool contract | new `contracts/tool_contracts/solar_modulation_models.json` | contracts (M1) |
| Observable and axis declarations | new optional fields in `contracts/schemas/cr_provider.json` and `ext_prediction.json`; the new requirements apply only to declarations that use a new field | contracts (G3) |
| Period grammar and `isotopic-lis` checks; USINE `isotopic-lis` | `core/provider/`; `adapters/cr-propagation/assets/usine_provider.py`; the closed-form provider of `cr-secondary-ratio` | hep-computing (G3; `CORE_VERSION` minor needs consent, r3 §0.6) |
| Data transcription | `profiles/experiments/ams-02/datasets/*.json` (new versions; old ones kept) | ams-02 profile (H1) |
| Covariance modelling | new subcommand or configuration of `skills/hep-statistics/scripts/build_covariance.py` | hep-statistics (H2) |
| Primary, p̄ and lepton provider outputs | `adapters/cr-propagation/assets/usine_*`, `dragon2_*` | hep-computing (N2, P1, E2) |
| Non-AMS dataset records (Voyager 1 p and He; AMS/PAMELA p̄ ratio) | new records under `profiles/experiments/ams-02/datasets/`, labelled with their source; Voyager transcribed by N1, PAMELA by H1 | ams-02 profile (N1, H1) |
| p̄ source-term upgrade | `profiles/theory/cr-secondary-antiprotons/` | hep-theory (P1) |
| e⁺ phenomenological model | new profile `profiles/theory/cr-positron-phenomenology/` (closed-form model function for `covariance_fit.py`; no provider declaration) | hep-theory (E1) |
| Time-series fit | new `skills/hep-statistics/scripts/modulation_series_fit.py` | hep-statistics (T1) |

## Technical Approach

#### §0 Autonomous execution protocol

Files of r3 and r4 that this protocol uses (all [C], under `docs/dev/cr-propagation/` unless stated): `workflow_check.py` (copied by P0), the field names of `workflow.json`, `decisions.md` A1.1 (USINE source), and the build records and fixtures under `tests/adapters/fixtures/cr_propagation/`; the physics rules R1–R15 and P1–P15 come from r3's plan. All campaign files live in `docs/dev/cr-flux-fits/` (new) on the integration branch; run outputs live in `$CRFLUX_OUT/<wp>/` on the shared file system of D16, never in the repo and never in a node-local `$TMPDIR`, which compute nodes do not share.

**§0.1 Preconditions (main session).** The cwd is inside the source git repo: `git rev-parse --show-toplevel` succeeds and `<toplevel>/plugins/hep-research/.claude-plugin/plugin.json` exists. The installed plugin copy (for example under `/mnt/skills/plugin-files/` or `~/.claude/plugins/`) is not a git repo and is read-only; from there, ask for D1 and stop. Repo paths in this document are relative to the plugin root `<toplevel>/plugins/hep-research/`, where commands run; worktrees live in `<toplevel>/.claude/worktrees/`, each holding the whole repo, so a file in a worktree is `<worktree>/plugins/hep-research/<path>`. In mode B the session runs on the login node of D2's cluster named in D16; in mode A it runs inside the Slurm allocation of D16, which the maintainer starts before the session (D15); either way under `tmux` or `screen`; a WP whose `requires` names a capability the host lacks waits (`waiting-capability`).

**§0.2 CP0 decision record.** P0 writes the answers (D1–D16) into `docs/dev/cr-flux-fits/decisions.md` (new), each with its date and basis; afterwards every agent acts only on that record.

| # | Decision | Answer or default | Basis |
|---|---|---|---|
| D1 | Location of the source repo (Q1) | **Requires Confirmation**: a checkout of `hchouTW/hep-research` (the `repository` field of `.claude-plugin/plugin.json`); no default path, so the run does not start without it | — |
| D2 | Execution host | A Linux cluster with Slurm, through Claude Code; environment label env-slurm. **Requires Confirmation:** which cluster. Default: the site where `adapters/batch-schedulers` was qualified, NSTCCore (ASGC/TWGrid): Slurm 24.05.1, AlmaLinux 9 login and worker nodes, campaign directories in Ceph group space (`adapters/batch-schedulers/adapter.json` [C]). The repo checkout, every worktree, `CRFLUX_OUT` and the USINE and DRAGON2 installations lie on a file system the compute nodes mount (D16). r3's builds on env-E2 (macOS arm64) are not reused: ENV builds both codes on this cluster (§0.4). The cloud workspace cannot build USINE or reach the data hosts (r4 measurements) | default; cluster Requires Confirmation |
| D3 | Standing grant | Granted, limited to: loading the site's environment modules (a build dependency the modules lack is an escalation, `consent`, not an install); cloning, building and running USINE and DRAGON2 outside the repo, in the shared prefix of D16; parallel runs as D15 allows; cancelling this campaign's own Slurm jobs (`cancel --approve-cancel`) at a D16 deadline or at the cycle limit; commits and merges on the integration branch and on `worktree-crflux-*` branches; the unreleased contracts minor `CV-G3` (and `CV-M1` if `CV-G3` is released before M1 merges), the `CORE_VERSION` minor of G3, the provider, adapter and profile minors of the stage map; the network reads of D4. **Not granted:** push, pull requests, any `gh` write, any change to `main`, `--force` or rewriting a reported commit, deleting a worktree or branch that holds unmerged changes, changing the v1 scope outside D12, a paid live routing run | default |
| D4 | Network reads (Q2) | Granted, read-only, each logged with URL and access date in the WP's `VALIDATION.md` section: the AMS data tables (ams02.space), HEPData, CRDB (cross-check only, labelled secondary), arXiv full texts and ancillary files (Heisig 2020 covariances), INSPIRE and ADS through hep-citations, the Voyager 1 tables of Cummings et al. 2016 (ApJ 831, 18) and its erratum (ApJ 992, 218, 2025, doi 10.3847/1538-4357/ae0c98), N1 recording whether the values it uses are affected; and, at RC, a read-only `git fetch` of the source repo D1; and, for ENV, cloning USINE from `https://gitlab.com/dmaurin/USINE.git` and DRAGON2 from `https://github.com/cosmicrays/DRAGON2-Beta_version`. Source order: official AMS data tables > Supplemental Material > HEPData > CRDB | default |
| D5 | USINE | V3.5 from `https://gitlab.com/dmaurin/USINE.git`, tag `V3.5` (commit fb53006d), the source r3 used (`docs/dev/cr-propagation/decisions.md` A1.1 [C]), built by ENV on the D2 cluster against the site's ROOT 6; F1C's output-format patch is installed in a separate prefix, so the unpatched build stays in use by the other WPs until F1C merges. Consented: build and patch USINE V3.5 (output format only, no physics change), F1C, 2026-11-13 (maintainer). The consent does not cover pushing, merging, a contracts or core version bump, or any USINE change beyond the output format | maintainer, 2026-11-13 |
| D6 | DRAGON2 | `cosmicrays/DRAGON2-Beta_version` commit cd588707, built by ENV on the D2 cluster with the steps r3 recorded (`tests/adapters/fixtures/cr_propagation/dragon2-build.computational-run.json` [C]), without any patch (r3's `dragon2-gas-fixed-r.patch` is a diagnostic patch used only for a separate binary, `VALIDATION.md` lines 1484–1489 [C]), using the site's GCC, GSL and CFITSIO, serial | default |
| D7 | Compute budget | F1C and F1Cb together: at most 2600 USINE runs, run in parallel as D15 and D16 allow (Q4; taken as confirmed on 2026-11-13; if the maintainer objects, at most 1600 until settled). P2 and R2: the budget P2's first commit derives (after a benchmark campaign checked against the 5000 ceiling alone) from its benchmark; 5000 provider runs is the provisional ceiling. Every other WP that runs an external code: its first commit records its derived run count, before its first external-code campaign is frozen, with 1000 runs as its ceiling; benchmark runs count against the ceiling. A derived budget above its ceiling is an escalation (`budget`): the WP is `blocked` unless the maintainer answers in `$CRFLUX_OUT/answers.md` (§0.6, early answer), and the other WPs continue | maintainer (F1C cap); default (rest) |
| D8 | Tolerances | The §R tables (maintainer, 2026-11-13) and the "suggested defaults" in Acceptance Criteria are adopted as the frozen values; before CP1 they may be tightened only by adding a stricter entry (an existing entry is never changed), and never loosened | maintainer (§R); default (rest) |
| D9 | Base exception | Work packages branch from the integration HEAD instead of `main`; each records this in the environment field of its `VALIDATION.md` section; RC fetches and merges the latest `main` into the integration branch (§0.11; never a rebase, which would rewrite reported commits) and reruns every check before CP1 | default |
| D10 | F1C ends BLOCKED | F1C is `blocked` and Gate F stays closed; the WPs that need F1C are ended by propagation (§0.6): F1Cb, N2, P2 and E2 `skipped`, the R tracks `unavailable`; every other WP continues, and RC reports the item; the maintainer decides at CP1, or earlier by an early answer after the notification (D13). **Open:** the decision itself | default behaviour; decision open |
| D11 | E2 (optional) and its code (Q5) | Included with DRAGON2 when `env-dragon2` is present; otherwise E2 is `unavailable` and the E track completes with E1 | default |
| D12 | V1 | Conditional consent: when at least one R track passes and F1C-7 is met, V1 prepares the capability-map rows and routing cases on integration; the v1 entry itself and any paid live routing run are decided at CP1 (Q9) | default |
| D13 | Notification | Notify the maintainer on each escalation of a critical WP, on each approver rejection that reaches its limit, and when RC completes; report the rest at CP1 | default |
| D14 | Reviews | Revision r11 passed independent review R7d384d906f (closed 2026-11-13, Q8); the parts added or rewritten in r12–r14 (this §0, the dispatch table, the card field lists, the WF, ENV and ALL criteria) were checked by independent review R2a113559d8 (three rounds, closed 2026-11-14; its report lists the rounds and the reviewer records the maintainer accepted as missing); r15 applies its round-3 findings, which were not reviewed again (maintainer's decision at the round limit). Code is checked by the verifier role (Roles, below); physics-heavy WPs (F1C, M1, N1, P1, P2, E1, T2, R1–R4) must also get a read-only physics reviewer | default |
| D15 | How compute runs (Q11) | **Mode B, job arrays from the login node (default, chosen by the maintainer 2026-11-13):** every agent (orchestrator, workers, verifiers, approver) runs in the Claude Code session on the login node and does only light work there; every build, external-code run, toy batch and live test runs on compute nodes as a Slurm job array through `adapters/batch-schedulers/batch_campaign.py`, so the campaign runs on as many nodes as D16 allows. Each submission is approved by the submission approver, an independent subagent (Roles, §0.13), instead of by the maintainer in person. **Requires Confirmation (maintainer, as plugin owner), at CP0:** the plugin's batch rule allows submission only in a disposable test environment with synthetic data and with each submission approved by the user, until a trusted submitter is qualified (`skills/hep-computing/SKILL.md`, `skills/hep-computing/references/batch-scheduling.md` lines 19–22, `adapters/batch-schedulers/batch_campaign.py` [C]); mode B needs a recorded exception for this campaign that (a) allows public non-synthetic data, (b) delegates the per-submission approval to the approver role under the fixed policy of §0.13, (c) accepts each WP's own committed code running on compute nodes before a verifier has seen it, within approval item 3's limits, and (d) accepts the shared production cluster of D2 instead of a disposable test environment. It is asked once at CP0 with D1, D2 and D16; if the maintainer does not grant it, the campaign runs in mode A, so no bundle ever waits for a person during the run. **(A) Fallback, allocation mode:** the session runs inside a Slurm allocation and `skills/hep-computing/scripts/local_partition.py` runs one manifest's chunks one after another and locks its state directory, so parallelism comes from up to (allocation cores − 2) separate `local_partition.py run` processes at once, each with its own manifest and state directory (one per chunk group); no agent calls `sbatch` or `salloc`; the maintainer starts the allocation at CP0 (size and wall time in D16), and when it ends the run stops and resumes (§0.10) in a new allocation the maintainer starts, a recorded checkpoint rather than a question | default B (maintainer); exception Requires Confirmation |
| D16 | Slurm site parameters and shared paths (Q12) | **Requires Confirmation:** the login node that hosts the session; per-job time and memory defaults (for pilots) and maxima; a deadline per campaign (wall time after submission); whether compute nodes have outbound network (mode A needs it for D4 and is unavailable without it; no agent moves the session between hosts); partition, account, QoS, `throttle` (most jobs running at once), `limits.max_total_jobs`, `limits.max_core_hours` as totals for the whole run (fields of `adapters/batch-schedulers/assets/batch-config.example.json` [C]); in mode A, the allocation size and wall time; the shared paths of the repo checkout, `CRFLUX_OUT`, the USINE and DRAGON2 prefixes and F1C's patched-USINE prefix; the maintainer's SSH public key for signed early answers (§0.6). `resources.time_limit` and `memory_mb` come from each campaign's pilot (`submit --pilot`) | Requires Confirmation |

**Roles.**

| Role | Played by | Does | Never |
|---|---|---|---|
| orchestrator | the main session (login node) | reads the status file, polls the running campaigns, keeps the approval queue, submits approved bundles, dispatches by the dispatch table and capabilities, merges into integration, updates status and escalations, schedules the heartbeat, writes the report | writes WP code; judges acceptance |
| worker | a plain subagent (Agent tool, a non-fork general-purpose type, without `isolation`) started in the worktree the orchestrator created | implements one WP in its worktree `.claude/worktrees/crflux-<wp>`, runs its own checks and fixes, freezes its campaigns, returns the branch and the report | merges, pushes, submits Slurm jobs, edits the frozen acceptance list or the campaign files |
| verifier | another plain subagent that has not seen the worker's conversation, in the detached worktree `.claude/worktrees/crflux-<wp>-verify` the orchestrator created at the worker's HEAD | runs the WP's frozen acceptance checks, the `ALL-` checks and the diff-scope check; returns PASS or REWORK with evidence | changes code; loosens a criterion |
| physics reviewer | a read-only subagent the orchestrator dispatches with the verifier for each WP D14 lists; the WP merges only when both report PASS (WF-3) | checks derivations, units, conventions and attributions of physics-heavy WPs (D14) | changes code |
| submission approver | a fresh-context subagent for each submission request, never the worker or verifier of that WP or the orchestrator, its agent id recorded in `status.json` at dispatch | checks one frozen bundle against the approval policy of §0.13 and writes its verdict (APPROVE or REJECT, with each item's result and its own agent id) to `$CRFLUX_OUT/approvals/<request id>.json`; the orchestrator accepts only a verdict for a request it dispatched to that agent, written after the dispatch, and copies it into `approvals.md` | submits, edits the bundle or its WP, approves anything outside the policy |
| env worker | the worker of ENV, in `.claude/worktrees/crflux-env` | clones USINE and DRAGON2, freezes their build campaigns, adds `tools/crflux_job.py`, probes capabilities, writes the capability file, environment manifests and the env-slurm registration | changes plugin code outside ENV's files |

**§0.3 P0 bootstrap (orchestrator).** On D1's repo:

1. Create the integration worktree `.claude/worktrees/crflux-integration`, branch `worktree-crflux-integration`, from `origin/main`.
2. Commit this document and its Chinese original as `docs/dev/cr-flux-fits/cr-flux-fits-plan.md` and `cr-flux-fits-plan.zh.md` (new).
3. Write `workflow.json` (new) from the dispatch table below, with the field names of `docs/dev/cr-propagation/workflow.json` [C] (per WP: `id`, `title`, `role` (P0 and RC `orchestrator`, ENV `env-worker`, otherwise absent), `wave`, `card`, `deps` (must be merged), `soft_deps` (must be terminal: V1's R1–R4 and F1Cb; RC's every WP), `requires`, `conditional_requires` (capability and condition, from the dispatch table's "Capabilities" notes: P1's, P2's and R2's `env-dragon2` when P1 uses its DRAGON2 fallback; the orchestrator adds it to `requires` when P1's report records that fallback; N2's `env-dragon2` is never required, only N2-6 uses it), `optional`, `critical`, `files`, `acceptance`, `merge_after`, `merge_before`, `fallback`, `source`; top level: `capabilities`, `common_files`, `shared_files` with `append_only`, `generated` and `orchestrator_only`, `adapter_merge_order`), the capability list of §0.4, the limits of §0.7 and `adapter_merge_order` ENV → F1C → G3 → P1 → N2 → E2. A WP's `files` are the paths its card names plus the shared files §0.5 assigns to that WP alone (the AMS-02 dataset records to WP H1, only the Voyager record files its card names to N1, `contracts/*` to G3 and M1, `core/provider/**` and `core/__init__.py` (which defines `CORE_VERSION`) to G3 (folders are written as `<dir>/**` globs, as in r3, since the checker matches patterns), `adapters/cr-propagation/adapter.json` to ENV, F1C, G3, P1, N2 and E2); `common_files` holds what every WP may change: r3's `common_files` list copied from `docs/dev/cr-propagation/workflow.json` (`CHANGELOG.md`, `README.md`, `VALIDATION.md`, `skills/*/README.md`, `skills/*/SKILL.md`, `adapters/*/README.md`, `tests/skills/test_cli_robustness.py`, `docs/reference-inventory.json`, `docs/reference-inventory.md` and `docs/capability-matrix.md`, the last one added because `tools/check_wiring.py` checks it against new scripts); `orchestrator_only` holds the campaign files of §0.3, `approvals.md` included; a value this document does not state is marked `derived` in `source`.
4. Write `decisions.md` (D1–D16 with answers), `escalations.md` (empty queue with the columns of §0.9), `approvals.md` (empty approval queue of §0.13) and `status.json` (every WP `pending`, cycle 0) (all new), and `$CRFLUX_OUT/capabilities.json` with `repo` present (the §0.1 check) and every other capability `unknown`.
5. Generate `acceptance.json` (new) from Acceptance Criteria: one entry per criterion, with `id`, `wp`, `kind` (`command`: run and compare output; `artifact`: check a file or field; `judgment`: the verifier reads evidence and decides, citing files and lines), `criterion` (the text, verbatim), `command`, `expect`, `tolerance`, `evidence_path`. Record its sha256 in a new `VALIDATION.md` section `## CRFLUX-ACCEPTANCE — <date> (environment env-slurm)`. This is R9's "criteria first" for every WP. From here on entries may only be added (the copied checker rejects any change to an existing entry, so tightening is a new, stricter entry that carries `supersedes: <id>`; assignment and verifier messages carry the WP's entries as they stand at dispatch, superseded ones marked); changing or deleting one waits for CP1.
6. Copy, with exactly three edits, `docs/dev/cr-propagation/workflow_check.py` to `docs/dev/cr-flux-fits/workflow_check.py` (new), changing only `BRANCH_DOCS`, every `CRPROP-ACCEPTANCE` string (to `CRFLUX-ACCEPTANCE`) and the message text "before H1" (to "before CP1"), and run `python3 docs/dev/cr-flux-fits/workflow_check.py dag` (WF-1). (Its `TERMINAL_STATES` is unused, so the WP states of §0.6 live only in `status.json`.)
7. Commit with message `crflux(p0): bootstrap`, then run `python3 docs/dev/cr-flux-fits/workflow_check.py acceptance` (WF-2), which reads the first commit of `acceptance.json`; P0 commits directly on the integration branch, so a verifier checks that commit (WF-1, WF-2) and, on PASS, the orchestrator records P0 `merged` without a merge.

**§0.4 ENV: builds and capability probe (env worker).** On the D2 cluster, in this order:

0. P0 writes `capabilities.json` with `repo` present, so the WPs that need only `repo` (ENV, G2, H1) are dispatched before ENV records the rest.
1. Probe and record `shared-fs` (a file written by a job on a compute node is visible on the login node and the reverse, under D16's paths) and `compute`: mode A, the session runs inside an allocation (`SLURM_JOB_ID` set, `SLURM_CPUS_ON_NODE` recorded); mode B, `sbatch` and `squeue` work from the login node, `batch_campaign.py check-config` accepts a campaign config built from `adapters/batch-schedulers/assets/batch-config.example.json` with D16's values, and a one-chunk synthetic pilot (`submit --pilot`) completes on a compute node. Also record `sinfo`, and `sacctmgr show qos` where allowed.
2. Add the job entry `tools/crflux_job.py` (new): a bundled worker that reads the site file `crflux-site.json` (written by the worker into each run worktree, never committed: the D16 paths of the USINE and DRAGON2 installations with the sha256 of each binary, the `HEP_*` variables and the live-test switches), checks each binary's sha256, loads the site modules (or sources a hashed environment script) the site file lists, which ENV records as the campaign's env-lock, sets those variables and runs the plugin tool named in its words; `tools/crflux_job.py build usine|dragon2|usine-patched` runs the recorded build steps of D5 or D6 on the source and prefix the site file names. A job reaches the external codes only this way, because jobs start with a minimal environment and the bundle refuses absolute paths outside it. Then build USINE V3.5 (D5) and DRAGON2 cd588707 (D6) into the shared prefix of D16, following r3's recorded build steps (`tests/adapters/fixtures/cr_propagation/env/usine-build.computational-run.json` and `tests/adapters/fixtures/cr_propagation/dragon2-build.computational-run.json` [C]) with the site's compilers and ROOT 6 instead of Homebrew; record the module list, compiler and ROOT versions, and every command. The clones are made on the login node (D4); the builds then run as jobs on compute nodes without network, never on the login node.
3. Post-build pilot and cross-host check: first a one-chunk pilot in which `tools/crflux_job.py` runs the installed USINE on r3's first recorded run; then rerun r3's recorded runs with `HEP_USINE_LIVE_TEST=1` and `HEP_DRAGON2_LIVE_TEST=1` (`tests.adapters.test_cr_propagation`, through `tools/crflux_job.py`) and record every difference from the env-E2 fixtures under `tests/adapters/fixtures/cr_propagation/`; the live tests' own tolerances are not loosened, and a miss is escalated (`tolerance-miss`) with its size, and `env-usine` (or `env-dragon2`) is then `partial`, so F1C, G3 and the provider WPs stay in `waiting-capability` until the maintainer decides in `$CRFLUX_OUT/answers.md`, or the deadlock rule of §0.6 marks them `blocked`.
4. Register the environment in a new `VALIDATION.md` section `## CRFLUX-ENV — <date> (environment env-slurm)` and add it to the `environment` field of `adapters/cr-propagation/adapter.json` (merged first in the adapter merge order).
5. Write `$CRFLUX_OUT/capabilities.json` with each capability `present`, `absent` or `partial`, and the command and output that show it: `repo` (the source git repo of §0.1); `net-code` (gitlab.com and github.com reachable for the two clones); `shared-fs`; `compute`; `env-root` (ROOT 6 for the USINE build and F1C's ROOT-output route); `env-usine` (USINE V3.5 runs: `HEP_USINE_BIN` and `HEP_USINE_DATA` set, one conformance run of `tools/provider_registry.py` passes, and the cross-host check of step 3 passed or its miss was decided by the maintainer; otherwise `partial`); `env-dragon2` (likewise for DRAGON2; a failed DRAGON2 build makes it `absent` and does not fail ENV); `net-data` (the AMS data tables, HEPData and the Voyager tables); `net-arxiv` (arXiv full text and ancillary files); `net-literature` (INSPIRE or ADS through hep-citations). Each built program gets a `computational-run` record and an environment manifest (`skills/hep-computing/scripts/environment_manifest.py`).

**Dispatch table** (waves computed from both kinds of prerequisite; "Prerequisites (merged)" must be merged, "terminal" ones only finished in any terminal state; "critical" means R2 cannot finish without the WP merging, computed as R2 and its merged-prerequisite ancestors, and is independent of the Fallback column; WP cards repeat these fields).

| WP | Wave | Prerequisites (merged; terminal) | Capabilities | Critical | Fallback | Card | Acceptance |
|---|---|---|---|---|---|---|---|
| P0 | 0 | — | `repo` | yes | none: stop and report | §0.3 | WF-1, WF-2 |
| ENV | 1 | P0 | `repo` | yes | none: if USINE cannot be built or the probe fails after the limit of §0.7, ENV is `blocked` and F1C, G3 and every WP that needs them end by propagation (§0.6); a failed DRAGON2 build only makes `env-dragon2` `absent`; ENV is dispatched at once, since P0 recorded `repo` present | §0.4 | ENV-1 to ENV-3 |
| F1C | 2 | P0, ENV | `repo`, `env-usine`, `compute` | yes | none: F1C `blocked` keeps Gate F closed, the WPs that need F1C are ended by propagation (§0.6: F1Cb, N2, P2, E2 `skipped`, the R tracks `unavailable`), and RC reports D10 for CP1 | §F1C | F1C-1 to F1C-6 |
| G2 | 1 | P0 | `repo` | no | none: G2 `blocked` is reported at CP1; RC still runs, since its prerequisites need only be terminal | §G2 | G2-1, G2-2 |
| G3 | 2 | P0, ENV | `repo`, `env-usine`, `compute` | yes | none (critical) | §G3 | G3-1 to G3-6 |
| H1 | 1 | P0 | `repo`, `net-data`, `net-literature` | yes | an item that cannot be transcribed goes to `unresolved_inputs`, listed per downstream WP; a WP whose card needs such an item stops at that step and is escalated (`blocked`; an R track `unavailable`) | §H1 | H1-1 to H1-6 |
| G1 | 3 | G3 | `repo`, `env-usine`, `compute` | yes | none (critical) | §G1 | G1-1 to G1-3 |
| H2 | 2 | H1 | `repo`, `net-arxiv`, `net-literature` | yes | Heisig 2020 covariances unobtainable: H2 merges without them, and R2 becomes `unavailable` at the step that needs them | §H2 | H2-1 to H2-3 |
| P1 | 3 | G3, H1 | `repo`, `env-usine`, `net-arxiv`, `net-literature`, `compute`; `env-dragon2` for its DRAGON2 fallback | yes | no antinucleus module in USINE V3.5: DRAGON2 (P2 and R2 then also need `env-dragon2`), else P1 `unavailable` and P2, R2 follow by propagation; no energy basis: P1 merges and P2 takes its fallback branch | §P1 | P1-1 to P1-7 |
| F1Cb | 3 | F1C, H1 | `repo`, `env-usine`, `compute` | no | none: escalated (`blocked`); V1 is then skipped, since it needs F1C-7 | §F1C step 6 | F1C-7 |
| R1 | 3 | H1, F1C | `repo` | no | partial reproduction with attribution (no V1 credit) | §R | R-1 to R-4 |
| M1 | 4 | G1 | `repo`, `net-literature` | yes | none (Kuhlen–Mertsch is optional) | §M1 | M1-1 to M1-7 |
| N1 | 4 | G1, G3, H1 | `repo`, `net-data`, `compute` | yes | Voyager data unobtainable: fix one LIS convention and record it (P16); N1-2 then fails as an allowed failure (§0.6), with the verifier citing the evidence that the data are unobtainable, and is reported | §N1 | N1-1 to N1-4 |
| E1 | 3 | G3, H1, H2 | `repo`, `compute` | no | none | §E1 | E1-1 to E1-3 |
| N2 | 5 | N1, H2, F1C | `repo`, `env-usine`, `compute`; `env-dragon2` for N2-6 only (optional) | yes | DRAGON2 absent or partial, or its `isotopic-lis` failing for a cause the verifier attributes to DRAGON2 with evidence: N2-6 is an allowed failure (§0.6), reported; the USINE fits continue and N2 merges | §N2 | N2-1 to N2-6 |
| T1 | 5 | G1, M1, H2, N1 | `repo`, `compute` | no | none (provider mode is implemented and refused before Gate F, T1-6, but not run here) | §T1 | T1-1 to T1-6 |
| R3 | 4 | E1, F1C | `repo`, `compute` | no | partial reproduction with attribution | §R | R-1 to R-4 |
| E2 | 4 | E1, F1C | `repo`, `env-dragon2`, `compute` | no (optional) | optional: `unavailable` when DRAGON2 lepton propagation is absent (D11) | §E2 | E2-1, E2-2 |
| P2 | 6 | P1, H2, N2, F1C, M1 | `repo`, `env-usine`, `compute`; `env-dragon2` if P1 fell back to DRAGON2 (`conditional_requires`) | yes | no energy basis from P1: the fallback branch of direct runs; a derived budget above 5000 runs (P2 and R2 together) is an escalation (`budget`): P2 `blocked` unless an early answer sets its cap (§0.6), which also returns R2 to `pending` | §P2 | P2-1 to P2-6 |
| T2 | 6 | T1, M1 | `repo`, `compute` | no | none | §T2 | T2-1 to T2-5 |
| R2 | 7 | P2 | `repo`, `env-usine`, `compute`; `env-dragon2` if P1 fell back to DRAGON2 | yes | `unavailable` or partial with attribution | §R | R-1 to R-4 |
| R4 | 7 | T2, F1C | `repo` | no | partial reproduction with attribution | §R | R-1 to R-4 |
| V1 | 8 | —; terminal: R1, R2, R3, R4, F1Cb | `repo` | no | no R track merged with a pass, or F1C-7 not met (F1Cb not merged): V1 `skipped` and reported at CP1, without waiting for answers | §V1 | V1-1 |
| RC | 9 | —; terminal: every other WP | `repo` | no | none: stop and report | §0.11 | WF-3 to WF-15 |

**§0.5 Branches, worktrees, merges and shared files.**

- Integration: `.claude/worktrees/crflux-integration`, branch `worktree-crflux-integration`; only the orchestrator writes to it.
- A WP: the orchestrator creates the worktree when the WP is `ready`, `git -C <toplevel>/.claude/worktrees/crflux-integration worktree add <toplevel>/.claude/worktrees/crflux-<wp> -b worktree-crflux-<wp>` from the integration HEAD (D9), and starts the worker there; the Agent tool's own `isolation` is not used, because it would branch from the main checkout under its own names. Never `git stash`; commit only to the WP branch.
- Merge: after a verifier PASS (and, for a WP D14 lists, a physics-reviewer PASS), the orchestrator runs `git merge --no-ff worktree-crflux-<wp>` in the integration worktree, then `PYTHONDONTWRITEBYTECODE=1 python3 tools/run_all_checks.py --part static` and the tests named by `python3 contracts/rule_registry.py impact <changed paths>`; on failure it aborts or reverts the merge and the WP returns to REWORK.
- Merge order: WPs that pass at the same time are merged one at a time in wave order, except that among WPs changing `adapters/cr-propagation/adapter.json` the adapter order below wins; `adapters/cr-propagation/adapter.json` changes follow ENV → F1C → G3 → P1 → N2 → E2 among WPs ready at the same time (this order overrides wave order; F1C before G3 when both are ready; the later one merges the integration HEAD into its branch, reruns the conformance gate and returns to `verifying`), keeping earlier provider entries. The order applies only among WPs ready to merge at the same time; a WP that is not ready, or ended without merging, never holds back a later one.
- Conflicts the orchestrator resolves mechanically: appended sections of `CHANGELOG.md` and `VALIDATION.md` (keep both, in merge order) and generated files (rerun the generating tool). Any other conflict sends the WP back to its worker to merge the integration HEAD into its branch (never a rebase), as a rework round. After such a merge the WP's base for `workflow_check.py diff` becomes that integration commit, so other WPs' files are not counted, and the WP is verified again.
- Shared files: `CHANGELOG.md` (append under Unreleased, entries start `crflux <wp>:`) and `VALIDATION.md` (append one section `## CRFLUX-<WP> — <date> (environment <label>)`) for every WP; `profiles/experiments/ams-02/datasets/*` only by WP H1, except the Voyager record files N1's card names, which only N1 changes (listed by name in N1's `files`, never as a glob); `contracts/*` only by G3 and M1; `core/provider/` and `core/__init__.py` (where `CORE_VERSION` is defined, for its minor) only by G3; the campaign files of `docs/dev/cr-flux-fits/`, `approvals.md` included, only by the orchestrator (approvers write their verdict files outside the repo). A WP changes no file outside its card and these rules (`workflow_check.py diff`).
- Contract versions: G3 sets the unreleased contracts minor `CV-G3`; M1 shares it if still unreleased, else takes `CV-M1`; the official numbers are set at CP1.
- Work rules inside a worktree: edit, build, test and run only there, with explicit paths in git commands; never `cd` into the main checkout or another worktree; make a WIP commit instead of a bare `git stash`. Run outputs (check `--out` directories, `hep-research-artifacts/`, provider caches, external run directories, emulator training sets) go to `$CRFLUX_OUT/<wp>/` on the shared file system of D16, never into the repo, and no `.gitignore` entry is added to hide them (R13). External installations are shared read-only and located only through `HEP_USINE_BIN`, `HEP_USINE_DATA`, `HEP_DRAGON2_BIN`, `HEP_DRAGON2_DATA`, which, with the site modules or hashed environment script ENV recorded, reach a Slurm job only through the run worktree's site file and `tools/crflux_job.py` (§0.13). Every commit does one thing, message `crflux(<wp>): <verb> <object>`; never `--amend` a reported commit or use `--no-verify`. Fixtures go to `tests/adapters/fixtures/cr_propagation/<tool>/` with absolute paths replaced by `<TOOL_HOME>` or `<RUN_DIR>` and host and user names removed; each file ≤ 2 MiB and at most 2 MiB added in total per WP, otherwise stop and report.
- A verifier: the orchestrator creates a detached worktree `.claude/worktrees/crflux-<wp>-verify` at the worker's HEAD and removes it after the report. A run worktree: `.claude/worktrees/crflux-<wp>-run<k>` (§0.13). No two agents share a worktree.
- After a merge the orchestrator removes the WP's worktree and its run and verifier worktrees; WP branches and the integration worktree are kept until CP1, so merge commits stay reachable.

**§0.6 Orchestrator main loop** (pattern: Plan-and-Solve over a fixed DAG, with ReAct-style handling of each worker or verifier result). Each cycle:

1. Read `status.json`, `escalations.md`, `approvals.md` and `decisions.md` on the integration branch and `$CRFLUX_OUT/capabilities.json` and `$CRFLUX_OUT/answers.md`, and poll every running campaign once (`batch_campaign.py status --config <C>` in mode B; `local_partition.py status --manifest <M> --state <D>` in mode A).
2. Collect finished worker and verifier reports; update each WP's state.
3. Merge PASS WPs per §0.5; recompute which WPs have all prerequisites merged.
4. Resume every `waiting-jobs` WP whose bundles all have an outcome (each submitted campaign ended: complete, stopped at its attempt limit, past its D16 deadline (its remaining chunks cancelled), or, in mode A, its background run no longer alive (`kill -0` fails for every process id in the resume note); or a request rejected; or a submission refused (including a config whose hash no longer equals the approved one) or still unconfirmed after `reconcile`; or a request whose approver ended without a verdict file twice, which counts as rejected) by dispatching a worker with its resume note and those outcomes (§0.13). A `waiting-jobs` WP whose resume note lists no request and, in mode A, no run, is not resumed: it becomes `blocked` (reason "waiting without work") and propagation applies. Dispatch every `ready` WP whose capabilities are `present`, up to 6 concurrent workers (the widest wave has 5 WPs), with the assignment message of §0.8; dispatch a verifier for each finished worker (a different agent from the worker), and for a WP D14 lists also a physics reviewer.
5. Apply fallbacks and escalations per §0.9, then the propagation and deadlock rules below. For every new submission request listed in a resume note, dispatch a submission approver and record the dispatch; copy each verdict into `approvals.md`; for every approved request, check that the config hash still matches, then submit with the command of its kind (`batch_campaign.py submit --config <C> --submit --pilot --bundle <digest>` for a pilot, `submit --config <C> --submit --chunks <approved ids> --bundle <digest>` for a full campaign, `resubmit --config <C> --submit --bundle <digest>` for failed chunks, after its dry run lists exactly the approved chunk ids) and record the submission id in `approvals.md` and in the WP's status entry.
6. Commit the status change to integration (`crflux(status): <summary>`); only the orchestrator writes the status file.
7. If work is in progress (a worker, verifier or approver running, a WP in `waiting-jobs`, or a campaign with a queued or running chunk), schedule the heartbeat (a scheduled wakeup in 30 minutes; an approver counts as running only until it ends, and step 4 ends requests whose approver ended twice without a verdict) and end the cycle. Otherwise every WP is terminal (the deadlock rule guarantees it), so run RC.

Worker report statuses map to WP states: DONE → `verifying`; WAITING_JOBS → `waiting-jobs`; PARTIAL, BLOCKED and NEEDS_CONSENT → `blocked` with an escalation (`blocked` or `consent`). WP states: `pending` → `waiting-capability` or `ready` → `dispatched` → (`waiting-jobs` → `dispatched`)* → `verifying` → `merged`. A WP is `ready` when every prerequisite in "Prerequisites (merged)" is `merged` and every "terminal" prerequisite is in a terminal state. A worker that returns WAITING_JOBS puts its WP in `waiting-jobs`; its resumption does not count against the dispatch limit, and resumptions are bounded by the WP's run budget (D7) and its card's loop caps. REWORK returns `verifying` to `dispatched`; a limit of §0.7, or an escalation that needs a human decision (not an allowed-failure notice, and not ENV's `tolerance-miss`, which is a notice: ENV merges and the capability stays `partial` until answered), gives `blocked`; a fallback gives `skipped` (with the fallback recorded) or `unavailable` (a track result, with its reason). `merged`, `skipped`, `unavailable` and `blocked` are terminal, and the propagation and deadlock rules below bring every WP to one of them.

- **Propagation.** When a WP ends `blocked`, `skipped` or `unavailable`, every WP that needs it in "Prerequisites (merged)" becomes `skipped` with the reason "prerequisite <id> <state>" (an R track `unavailable`), recursively, unless the prerequisite's fallback says how the dependant continues (P1 without an energy basis is still `merged`, and P2 takes its fallback branch). "Terminal" prerequisites never propagate: V1 and RC run on whatever states their prerequisites reached.
- **Optional WPs.** An optional WP whose capability is `absent` becomes `unavailable` at once (E2 without DRAGON2, D11); a `partial` capability waits like any other (`waiting-capability`).
- **Allowed failures.** An acceptance entry that a WP's fallback names as allowed to fail (N2-6 and N1-2) does not block a PASS when the verifier cites evidence (files and lines) that the fallback's trigger holds, otherwise it is a fail: the verifier reports it `failed (allowed)` (or `not run (allowed)` when the capability it needs is `absent` or `partial`), the WP merges, and the failure is escalated as a notice that sets no state.
- **Deadlock rule** (applied last in step 5, after approvers are dispatched and approved requests submitted). When no worker, verifier or approver is running, no WP is in `waiting-jobs`, no campaign has a queued or running chunk and no WP is `ready`, every WP still in `pending` or `waiting-capability` becomes `blocked` with the missing merge or capability as its reason, and propagation applies. So the loop always reaches RC, and CP1 receives every open decision, D10 among them.
- **Early answer.** The maintainer may write an answer to an open escalation into `$CRFLUX_OUT/answers.md` (outside the repo; `decisions.md` stays orchestrator-only). An answer counts only if it is signed with the maintainer's SSH key (`ssh-keygen -Y sign -n crflux-answer`) and verifies against the public key recorded at CP0 in `decisions.md` (D16); unsigned or failing answers are logged and left to CP1. At step 1 of every cycle the orchestrator reads it and checks each signature; for each new answer it records the answer in `decisions.md` and applies it: a capability decision is written into `capabilities.json` (`present` or `absent`), a budget answer becomes the WP's cap, and the WP is reopened (`blocked` → `ready`, or `unavailable` if the answer makes a capability it requires `absent`, and propagation applies) with the WPs ended by propagation from it (`skipped` or `unavailable`, R2 included) returned to `pending`. RC does not wait for answers; unanswered escalations are decided at CP1, and no agent asks for an answer.

**§0.7 Limits (maximum-iteration caps).**

| Loop | Limit | When reached |
|---|---|---|
| A worker's fixes of the same failing check | 3 attempts (the same error after 2 identical attempts also stops) | the worker returns PARTIAL with the reason |
| Rework after a verifier REWORK | 2 rounds | the WP becomes `blocked` and is escalated |
| Dispatches of one WP | 3 | `blocked` |
| Orchestrator cycles that change a state | 200 (heartbeat wakeups that change nothing are not counted; waiting is bounded by the campaign deadlines of D16) | stop dispatching, cancel running chunks (`cancel --approve-cancel`), mark every non-terminal WP `blocked` (reason: cycle limit), wait until `status` shows no queued or running chunk (cancelled jobs past their D16 deadline are recorded as left running), and run RC |
| Concurrent workers | 6 (the widest wave has 5 WPs; verifiers and approvers are not counted) | the rest wait |
| Attempts per chunk of a campaign | 2 (`max_attempts`; a chunk whose two attempts fail the same way stops) | the chunk is `failed`; the worker reports it and the WP is escalated |
| Concurrent runs | mode A: at most (allocation cores − 2) `local_partition.py run` processes, shared equally by the WPs running campaigns; mode B: the sum of the campaigns' `throttle` at most D16's `throttle` | further chunks wait |
| Heartbeat | 30 minutes (each wakeup also polls the campaigns) | — |
| Approver rejections of one campaign | 2 | the WP is `blocked` and escalated (`consent`); the maintainer decides at CP1 or by an early answer |
| Compute | D7 (F1C and F1Cb together 2600 USINE runs; P2 and R2 together P2's approved cap; other WPs 1000 before escalation) | stop the WP and escalate (`budget`) |
| Per-WP loops | as each card states (F1C step 4: 3 rounds; P2: 5 restarts per mass point, stop above 2% failed toys; T1: 50 outer iterations, 20 sweeps) | as the card states |

**§0.8 Messages.**

*Assignment message (orchestrator → worker)*: the absolute path of this document (read-only); the WP id, title, worktree and branch; the integration commit it starts from and the merge commits of its prerequisites; the frozen acceptance entries of the WP (ids and text); the consented actions, written "Consented: <action>, <scope>, <date>" from D3–D5 and D7; `CRFLUX_OUT`, `HEP_USINE_BIN`, `HEP_USINE_DATA`, `HEP_DRAGON2_BIN`, `HEP_DRAGON2_DATA` as recorded in `capabilities.json`; the compute mode (D15), D16's Slurm parameters and the WP's share of concurrent runs; for a resumption, the path of the resume note; the Open Question answers and defaults adopted (D-items); the report format below. A worker does only the listed actions; anything else is returned as `NEEDS_CONSENT`.

*Verifier brief*: the WP card, its frozen acceptance entries, the branch, HEAD and base commit, the path of the verifier's worktree, the worker's run outputs under `$CRFLUX_OUT/<wp>/campaigns/` and its run records (not `report.md` or `resume.json`), and the instruction to run `python3 <toplevel>/.claude/worktrees/crflux-integration/plugins/hep-research/docs/dev/cr-flux-fits/workflow_check.py diff --work-package <WP> --base <base> --plugin-root <verifier worktree>/plugins/hep-research`. Not the worker's conversation or report conclusions.

*Worker report (final message, also written to `$CRFLUX_OUT/<wp>/report.md`; a DONE or PARTIAL report follows the final commit `crflux(<wp>): done`)*:

```
WP: <id>   Status: DONE | PARTIAL | BLOCKED | NEEDS_CONSENT | WAITING_JOBS
Worktree: .claude/worktrees/crflux-<wp>   Branch: worktree-crflux-<wp>   HEAD: <sha>   base: <integration sha>
Files changed: <paths, marked added/modified>
Acceptance criteria: one line each (<ID> passed / failed / not run), with evidence
Checks: run_all_checks (passed/failed, --out path), check_relocation, check_wiring, check_naming
Run records: computational-run references, environment label, external-code runs used / cap (D7), nodes and Slurm job ids
Campaigns: config or manifest path, submission ids, chunk states; for WAITING_JOBS the resume note path and the next step
Decisions used: D-items and defaults applied; new open issues
Deviations from the card, with reasons
Escalate: none | type, evidence, suggested decision
Consent needed: (for NEEDS_CONSENT) action, scope, reason
Not done, and why
```

*Verifier report*: `VERDICT: PASS | REWORK`, one line per acceptance entry with `pass`, `fail` or `not-run` and its evidence (files and line numbers for `judgment` entries), and the `diff` check result.

**§0.9 Stops, fallbacks and the escalation queue.** A worker stops and reports, without guessing, when: a needed action lacks consent; an acceptance number has no value in this document or in D8; a file outside its card and §0.5 would change; the repository differs from Repository Context; the same error persists after the limit of §0.7; a check already fails on the integration base (report it, do not fix unrelated failures); a result misses its tolerance and cannot be attributed; a tolerance in `VALIDATION.md` would need loosening; the step needs the D2 cluster or a compute capability the session lacks (`BLOCKED: environment env-slurm required`); a run would have to execute on the login node; the naming gate rejects a new name. The orchestrator then writes an item to `escalations.md`: WP; type (`capability`, `tolerance-miss`, `rule-conflict`, `repo-mismatch`, `budget`, `blocked`, `consent`); evidence; handling already attempted; affected downstream WPs; suggested human decision. It applies the WP's fallback from the dispatch table and keeps advancing every unaffected WP; the critical path stops only when a critical WP has no fallback. A tolerance is never loosened and a criterion never rewritten to make a result pass; a miss is recorded and attributed.

**§0.10 Resumption.** After a session ends, a new main session first polls every campaign (Slurm jobs outlive the session), then checks that the integration worktree exists, `status.json` is readable and the branches of in-progress WPs exist, and reconciles each WP by its state. `dispatched` with the completion marker of its current dispatch (the worker's report at `$CRFLUX_OUT/<wp>/report.md` and a final commit `crflux(<wp>): done`, both newer than the dispatch recorded in `status.json`) goes to a verifier if the report is DONE, and becomes `blocked` with its escalation if it is PARTIAL (§0.6); `dispatched` with a resume note newer than its last commit is `waiting-jobs` (a worker deletes its resume note when it returns DONE or PARTIAL); `dispatched` with neither is dispatched again from its last commit (work-in-progress commits are kept; counted against the dispatch limit); `verifying` without a verifier report gets a new verifier (not counted as a rework round); a WP whose branch is already merged into the integration HEAD while the status says otherwise gets the post-merge checks of §0.5 rerun and is then recorded `merged`, or the merge is reverted (a crash between `git merge` and the status commit). The dispatch, rework and resumption counters are kept in `status.json`. A mode B submission whose outcome is unknown is checked with `batch_campaign.py reconcile` and never resubmitted or reset by an agent; because `confirm` is a person's action, the WP is resumed with the outcome `unconfirmed`, its partial outputs are not merged, and it is escalated (`consent`) and `blocked` unless the maintainer runs `batch_campaign.py confirm` and says so in `answers.md`; the orchestrator reads that at step 1 and resumes the WP with the confirmed outcome. Background agents notify on completion; the heartbeat is only a safety net.

**§0.11 RC and CP1.** RC (orchestrator, once every WP is terminal, §0.6 step 7, and no campaign has a queued or running chunk): fetch the source repo read-only (`git fetch origin main`, a D4 read) and merge the latest `main` into the integration branch (`git merge origin/main`, never a rebase); run `python3 tools/run_all_checks.py --out "$CRFLUX_OUT/rc/checks"`, `python3 tools/check_relocation.py --out "$CRFLUX_OUT/rc/reloc"` and `python3 tools/check_naming.py`; write `docs/dev/cr-flux-fits/campaign-report.md` (new: each WP's state, per-entry acceptance results with evidence, every escalation and how it was handled, fallbacks used, open issues, run counts against D7) and a pull-request draft `docs/dev/cr-flux-fits/pr-draft.md` (new); notify the maintainer (D13). At CP1 the maintainer merges into `main`, pushes, sets the official contracts and core versions, decides v1 entry (D12) and resolves the open escalations.

**§0.12 Conventions.**

- This campaign runs on env-slurm (the D2 cluster); `VALIDATION.md` headings write "(environment env-slurm)". "Environment E2" is r3's host label (the macOS arm64 host of `VALIDATION.md`, where the K1 numbers of Background were measured), written env-E2 here and never as bare E2. Neither label is this plan's WP E2 or r3's WP E2 (cited as "r3 E2 tooling").
- Every network access is one of D4's and is recorded with URL and access date.
- Each WP card below has the same layout: a field list (prerequisites, capabilities, critical, fallback, consent, acceptance), then its steps in order. Steps are executed in the order written; a step marked "first" runs before the others.

**§0.13 Parallel execution on Slurm.**

- **Two levels.** WPs run in parallel by wave (dispatch table), each in its own worktree; inside a WP, every set of independent external-code runs or toys runs in parallel as one partitioned campaign. Sequential parts stay sequential: successive verdict iterations and Newton polishes of F1C, the outer LIS iterations of T1, a step that needs the previous step's result.
- **Worktrees.** Every WP worktree (`.claude/worktrees/crflux-<wp>`) lies under the repo checkout on D16's shared file system, so jobs on compute nodes see it; one agent per worktree. A campaign never runs from the worktree the worker is editing: the worker commits, then creates a detached run worktree at that commit, `git worktree add --detach <toplevel>/.claude/worktrees/crflux-<wp>-run<k> <sha>`, writes the site file `crflux-site.json` into it, and freezes the campaign with that run worktree as `--worker-root`; each job starts the bundled `tools/crflux_job.py` by its absolute path in the run worktree (the adapter sets no working directory), and the commit is recorded in `approvals.md` and in every run record. Run worktrees are removed after the WP merges.
- **Campaigns.** Every campaign has a manifest of chunks with per-chunk seeds: mode A `local_partition.py plan`, then `run`; mode B `batch_campaign.py plan`, `freeze`, a pilot (`submit --pilot`) to size `time_limit` and `memory_mb`, then the full submission. Outputs go to `$CRFLUX_OUT/<wp>/campaigns/<name>/`; a merge (`merge`) requires every chunk exactly once; the merged result of a small subset equals a single-process run of the same subset within the WP's declared tolerance (checked once per campaign kind). Every attempt, including pilots and resubmissions, counts against D7, which counts external-code runs (one USINE or DRAGON2 invocation); campaigns without external-code runs (toys and scans of closed-form or spline fits) are bounded by core-hours (CPUs per job × wall time, summed over attempts). Each campaign's `limits` are set from its pilot (chunks × attempts × time per chunk × CPUs per job, as `core/partition/limits.py` counts core-hours), and the orchestrator keeps in `status.json` the running totals over all campaigns, which never exceed D16's run totals.
- **Parallel units in this plan.** ENV: the two build jobs, the synthetic pilot and the live-test jobs. F1C: the diagnosis runs of step 1 (112 line points, at most 200 runs), the 20 consistency points of step 2, each verdict iteration's 2n² + 2n = 144 stencil runs, each response-surface round's 90 design points and 17 direct checks. P1 and P2: the energy-basis runs per transport point, the direct runs of the fallback branch, the per-mass-point fits and the background-only toys. N1 (two sets of n ≥ 1000 toys), N2 (break-scan toys, n ≥ 1000), E1 (boundary toys), T1 (n ≥ 500 toys; with τ = 0 the per-period minimizations are independent), T2 (family calibrations, T2-4 toys), R2 and R3 (their toys and scans).
- **Failed fits inside a chunk.** A toy or fit that does not converge is an output of a successful chunk (its status recorded per toy), not a failed chunk, so the campaign still merges complete; stop rules such as P2's "above 2% failed toys" count those statuses. A chunk fails only when its job fails. A chunk that timed out or ran out of memory (with changed resources), or that was preempted, hit a node failure or was lost, may be resubmitted (the worker's `resubmit` request) up to `max_attempts`; a failed, held, cancelled or unknown chunk needs a person's `reset`, so it stays failed and its campaign ends at its attempt limit.
- **Placement.** No external-code run, toy batch or build runs on the login node; unit tests and static checks may.
- **Waiting and submission.** A worker never submits and never waits for jobs. In mode B it builds and freezes its campaigns (`plan`, `freeze`), writes the resume note `$CRFLUX_OUT/<wp>/resume.json` (steps done, campaign configs, submission requests: request id, bundle digest, config hash, kind, chunks, run-worktree commit, campaign kind and runs per chunk; next step) and returns WAITING_JOBS; for failed chunks it freezes a `resubmit` request, up to `max_attempts`; the orchestrator has each bundle approved and submits it (§0.6). In mode A, where no approver runs, the worker checks approval item 8 itself before a fit campaign (and starts none while F1C is unmerged), starts its `local_partition.py run` processes in the background (one per manifest and state directory), writes the resume note with each manifest and state path, the run-worktree commit, each process id and the start time, and returns WAITING_JOBS; the orchestrator rechecks item 8 from the resume note at that return and, if it fails, stops the run and escalates the WP. D16's per-campaign deadline counts from that start time. A resumed worker receives each campaign's outcome: complete, stopped at its attempt limit, past its deadline, run lost (mode A), rejected (with the failed policy items), refused at submission, or unconfirmed.
- **Approval queue.** `docs/dev/cr-flux-fits/approvals.md` (new; orchestrator only) has one entry per submission request: request id, bundle digest, config hash, kind (`pilot`, `full`, `resubmit`), chunk ids, WP, run-worktree commit (checked against the resume note), campaign, campaign kind, runs per chunk, attempts, resources, estimated core-hours, the approver dispatched, the approver's verdict copied from its verdict file, and the submission id once submitted. A campaign kind is one command template with its chunk size; its first campaign starts with a one-chunk pilot. The bundle digest does not cover the config or the kind, so approval is per request, never per digest: a pilot, the full campaign and a resubmission are separate requests, each approved on its own, and a full submission passes `--chunks` with exactly the approved ids. When the pilot ends, the worker is resumed, sets the resources from it, and requests the full campaign.
- **Approval policy** (the approver checks every item and approves only if all hold; it never weighs physics):
  1. `batch_campaign.py verify-bundle --config <C> --bundle <digest>` reports the bundle identical, and the config's hash equals the request's.
  2. The campaign is a parallel unit this document names for that WP (list above, or a run its card describes); the WP is `dispatched` or `waiting-jobs`; and the approver is neither the WP's worker, its verifier nor the orchestrator.
  3. The command runs `tools/crflux_job.py` from the WP's run worktree at the recorded commit, whose tree differs from the integration base only in the WP's `files` and the `common_files` (`workflow_check.py diff --plugin-root <run worktree>/plugins/hep-research`), and whose site file `crflux-site.json` holds only the D16 prefixes, the binary hashes ENV recorded (D5, D6), the `HEP_*` variables and the live-test switches of §0.4 (after F1C merges, also the patched-USINE prefix and hash recorded by F1C's build campaign, D5, for the WPs F1C's merge names); the worker's own new code does run here before any verifier has seen it, which the D15 exception (c) accepts within these limits; or, for ENV, its step-1 probe pilot (the synthetic example campaign of `adapters/batch-schedulers/`, no external code) and its step-3 live tests (`python3 -m unittest tests.adapters.test_cr_propagation` run through `tools/crflux_job.py`); or, for a build campaign (ENV's two builds, F1C's patched USINE), the recorded build steps of D5 or D6 (configure, `cmake`, `make`, with the site's modules) through `tools/crflux_job.py build` on the source already cloned to the shared prefix; it uses no network.
  4. `campaign_dir` and every output lie under `$CRFLUX_OUT/<wp>/campaigns/`; a build campaign also writes to its install prefix of D16 and nowhere else (F1C's patched build to its own prefix, D5).
  5. The kind matches the command (a `pilot` request is submitted with `--pilot`, one chunk). Partition, account and QoS equal D16's, and the config sets `resources.time_limit` and `memory_mb` explicitly (the Slurm adapter refuses a config without `time_limit`); `time_limit` and `memory_mb` come from this campaign kind's completed pilot, or are raised after a recorded timeout or memory failure of the same kind, never beyond the per-job maxima D16 states, and a raise is always a new `resubmit` request; a pilot uses D16's per-job defaults (one chunk, `submit --pilot`).
  6. Chunks × runs per chunk × `max_attempts` fit the remaining external-code run budget of the WP's budget owner (D7: F1C for F1Cb, P2 for R2; P2's budget is the derivation in its first commit, checked here against the 5000 ceiling; P2's benchmark campaign, which comes before that derivation, is checked against the 5000 ceiling alone and counts against it); the campaign's `limits` fit what remains of D16's run totals; both remainders are taken less the reservations that `status.json` keeps for requests approved but not yet ended or under approval; the `throttle` fits the WP's share of D16's.
  7. Seeds are per chunk from the manifest, and no chunk duplicates one already merged.
  8. Gate F: for a WP other than ENV, F1C and F1Cb whose command runs a fit (a likelihood minimisation that calls USINE or DRAGON2; the fit tools include `propagation_fit.py`, `covariance_fit.py` and `modulation_series_fit.py`, and any other tool doing this counts), F1C is merged and `git merge-base --is-ancestor <F1C merge commit> <run-worktree commit>` succeeds. Conformance, build, diagnosis and ENV runs that minimise nothing are not fits; a run labelled diagnosis that minimises a likelihood is a fit.
- **Rejection.** A rejected bundle goes back to its worker, at its resumption, with the failed items; after 2 rejections of the same campaign the WP is escalated. The approver approves nothing outside the policy, and the policy is not loosened during the run.
- **Login node.** The session runs under `tmux` or `screen` so that it survives a disconnect, within the site's login-node policy (D16); if the session is ended, the jobs continue and §0.10 resumes.

#### §1 Architecture

```mermaid
flowchart TB
  D[H1 dataset records + H2 covariance models] --> L
  subgraph PR[Predictions: cr-provider/1]
    U[USINE / DRAGON2: nuclear and p̄ LIS]
    PB[p̄ source-term profile]
    EP[lepton provider E2]
  end
  E1P["e⁺ phenomenology profile E1 (top of atmosphere)"] --> L2["covariance_fit.py"]
  D --> L2
  L2 --> INF
  PR --> MOD["Modulation: fit-side, per isotope, M1 library"]
  MOD --> L["Likelihood: propagation_fit.py (time-integrated) or modulation_series_fit.py (time series)"]
  L --> INF[Inference: profiles, toy calibration, degeneracies, model-family table]
```

Design points:
- **Propagate once, modulate many times.** The LIS depends only on transport and source parameters. In a time series, the LIS is computed once per outer iteration and every period's modulation acts on that same LIS in the inner loop.
- **Profile per period.** Given the LIS and the shared nuisances, each period's φ is coupled only through that period's data (plus the neighbour correlation of time-dependent systematics). With τ = 0 each period's parameters are a small independent minimization (one-dimensional for a one-parameter model such as the force field); with τ > 0, block-coordinate descent on a banded covariance, then a global Newton step to confirm and to output the full covariance.
- **Product of model families.** Every result carries a family table: propagation family × cross-section set × covariance model × modulation model, each with its toy-calibrated Δχ², except covariance models, which carry their H2 validation status (P25) (extending r3 C2-3).

#### §F1C r3 F1 convergence (first WP; Gate F)

- **Prerequisites (merged):** P0, ENV
- **Capabilities:** `repo`, `env-usine`, `compute` · **Wave:** 2 · **Critical:** yes
- **Fallback:** none: F1C `blocked` keeps Gate F closed, the WPs that need F1C are ended by propagation (§0.6: F1Cb, N2, P2, E2 `skipped`, the R tracks `unavailable`), and RC reports D10 for CP1
- **Consent:** D5 (USINE output-format build and patch, given 2026-11-13)
- **Acceptance:** F1C-1 to F1C-6
- **F1Cb (step 6):** prerequisites F1C, H1; acceptance F1C-7; worktree `crflux-f1cb`

Worktree `crflux-f1c`; no prerequisite beyond P0 and ENV; on the D2 cluster (env-slurm) with the USINE V3.5 that ENV built. K1's numbers in Background were measured on env-E2, so step 1 measures σ_f again on this cluster before any rule uses it, and every σ_f-dependent threshold takes the value measured here. Plan-and-solve with a fixed order; every rule and threshold below is committed to `VALIDATION.md` before the first USINE run (R9). D9 (the δ and K10 windows), the 1e-5 base and K1's acceptance EDM ≤ max(1e-5, σ_f) are not loosened.

1. **Diagnosis (cap 200 USINE runs).** At BIG's reported point (and, with the two flattest eigenvectors only, at SLIM's and QUAINT-Vc0's: 8 + 2 lines for BIG, 2 each for the others, 8 points per line, 112 runs), evaluate -2 ln L along every judged coordinate and along the two flattest eigenvectors of F, at ±{0.04, 0.25, 0.5, 1} conditional σ. Fit each line with a cubic. Split the residual scatter by scale into a white part (the ±0.04 points) and a smooth part (the larger scales). Compare K1's central-difference gradient at 1σ with the regression gradient. The record names the dominant cause per family by a rule committed before the runs: (A) smooth numerical error when the RMS of the cubic-fit residuals at ±{0.25, 0.5, 1}σ exceeds 3 times the RMS at ±0.04σ; (B) truncation from correlation when, along a flat eigenvector, the 1σ central-difference gradient differs from the regression gradient by more than 3 times its noise-predicted standard error; (C) both; neither: recorded per family (F1C-1), and only steps 2–3 apply.
2. **Remove the noise at its source.** Whichever route is used, an option or a patch, any change of USINE's output bumps provider `usine` to 0.4.0 and reruns the conformance gate; reading a ROOT output needs only plugin code (ROOT 6 is on the cluster, `env-root`). Step 2 counts as impossible only with two records: the search of the V3.5 sources and documentation for an output-precision option or a double-precision output, and a patch attempt that failed (build error, licence, or a change of any physics output). First look for a USINE option that writes more digits or a double-precision output (ROOT file, read by plugin code; the same version bump and conformance rerun apply) [I: check the V3.5 sources]. Otherwise, apply a local patch to USINE's output format only, with no physics change: at most a few lines, the patch hash recorded, provider `usine` 0.4.0, the conformance gate rerun (contracts 3.16.0 rule). Consistency test: at 20 recorded points, rounding the new output to 6 digits reproduces the tables of the unpatched build on the same cluster exactly. Then measure σ_noise again with K1's stencil; the expected fall is at least 100 times. Consented: build and patch USINE V3.5 (output format only, no physics change), F1C, 2026-11-13 (maintainer); the orchestrator copies this line into the F1C assignment message (§0.8, D5). The consent does not cover pushing, merging, a contracts or core version bump, or any USINE change beyond the output format.
3. **Whitened verdict coordinates.** New opt-in `optimizer.coordinates: "whitened"` in `propagation_fit.py`: the convergence verdict, its differences and the polish work in u = Lᵀ(t − t₀), with L from the Cholesky factor of F = JᵀJ at the start point (the least-squares Jacobian with priors, as in K1). Every whitened coordinate then has variance inflation 1, which removes cause (B). Parameters are reported back in their own coordinates, and EDM is invariant. A synthetic test: a quadratic with variance inflation 1000, plus a cubic term along its flat eigenvectors and white noise at K1's σ_f; the axis-aligned verdict fails and the whitened one passes (on a pure quadratic central differences are exact in both, so that test proves nothing).
4. **Response-surface verdict, only when steps 2–3 do not give convergence and the diagnosis of that family, by the committed rule of step 1, is B or C**: step 2 was impossible (both records above), or more digits plus whitened coordinates still leave a family unconverged. A quadratic regression absorbs a smooth numerical error just as K1's stencil did, so with cause A alone (by step 1's committed rule) and no step 2 the WP ends BLOCKED instead; with cause C, step 4 is admitted only if step 2 was done; cause C with step 2 impossible ends BLOCKED. A quadratic regression of -2 ln L over a design of 2·(n+1)(n+2)/2 points within ±1 whitened σ, with its EDM evaluated on -ln L (below). Accept when the regression minimum lies within 0.055 Mahalanobis σ of t̂ (the figure K1 states; deliberately stricter than sqrt(2σ_f) = 0.059, 0.069, 0.083 at the K1 floors of BIG, SLIM and QUAINT-Vc0); the regression EDM, computed on -ln L (half the fitted -2 ln L quadratic, the scale of K1's σ_f), is at most max(1e-5, σ_f), with its standard error below half that threshold; and direct USINE evaluations at the regression minimum and at ±0.5 whitened σ along each axis (2n + 1 = 17 points at n = 8) agree with the regression: the χ² of their residuals over σ_noise² plus the regression's prediction variance is below its 99% quantile (a per-point 2σ rule would fail a correct regression about 55% of the time). Otherwise move to the regression minimum and repeat; iteration cap: maximum 3 rounds. This is a new method fixed before any refit, whose guarantee is no weaker than K1's; it is not a loosening.
5. **Refit** BIG, SLIM and QUAINT-Vc0 from their F1 points with steps 2–3 (or 3–4), judging them as declared. A verdict iteration is one evaluation of the gradient and Hessian at the current point plus one damped Newton polish; at most 3 per family. No new least-squares search is run (`max_restarts` 0, as in K1), so the refit's runs are exactly the verdict iterations counted in the budget. A family passes D9 when it converges and δ and K10 lie in their windows.
6. **χ² gap (attribution only, but required before V1 through F1C-7).** Run in its own worktree `crflux-f1cb` after F1C and H1 have merged (stage-map row F1Cb). With H1's AMS C and O fluxes, rerun BIG with the C/N/O source normalised to AMS-02 instead of HEAO-3, and record the change of -2 ln L and of δ_below. This is not part of D9; criterion F1C-7 (no escape clause), cap 60 runs within the 2600 total.

Budget cap: 2600 USINE runs in total (this plan first proposed 1600, and r3 K1 capped at 600 and spent 548; recorded as confirmed in Q4; it covers F1C and F1Cb together); the runs of each step, iteration or design are one campaign each and run in parallel (§0.13). Worst case, counted step by step at n = 8: diagnosis 200; step 2 about 62 (20 consistency points, the K1 stencil of 40, 2 conformance runs); per family 753 (3 verdict iterations of 2n² + 2n = 144, plus 3 response-surface rounds of (n+1)(n+2) = 90 design points and 17 direct checks), three families 2259; step 6 (F1Cb) at most 60. Total 2581, under the 2600 cap. Stop and report (BLOCKED) if any family is still unconverged after the steps that apply to it (2–3, and 4 when allowed; this includes cause A with step 2 done); Gate F then stays closed and the maintainer decides. Closing F1-1 makes r3 F3 possible but does not do it (r3 consent). Outcome rule for the new tracks: treatments are ordered more digits, then more digits plus whitened verdict, then the response surface; the declared default is the first in that order under which all three families converge, and it applies to every USINE or DRAGON2 fit in N2, P2, E2, and N1 and T1 in provider mode. Acceptance: F1C-1 to F1C-7.

#### §G1 Fit-side isotopic modulation

- **Prerequisites (merged):** G3
- **Capabilities:** `repo`, `env-usine`, `compute` · **Wave:** 3 · **Critical:** yes
- **Fallback:** none (critical)
- **Consent:** none beyond D3
- **Acceptance:** G1-1 to G1-3

Worktree `crflux-g1`. Needs G3, which adds the isotope-resolved `want` item `isotopic-lis` to `cr-provider/1` (today `components` are additive pieces for a decomposable provider only, the three providers of `adapter.json` (USINE, DRAGON2, emulator) declare `decomposable: false`, while the closed-form provider of `cr-secondary-ratio` is decomposable, and isotopic tables exist only through the `isotope_tables` hook that `adapters/cr-propagation/assets/usine_provider.py` defines and `tools/provider_registry.py` calls in its conformance gate; DRAGON2 has no such hook, so it refuses `isotopic-lis` with `unsupported-want` until N2).

**Steps:**

- **(1)** Add the fit-side modulation path to `propagation_fit.py`: the provider returns isotopic LIS through `want: ["isotopic-lis"]` (G3 implements it for USINE through its hook; DRAGON2 needs new isotopic output, added in N2, and until then serves only datasets without a period (unmodulated), since it declares no modulation block, or is not used), and the fit modulates each isotope through the existing force-field tool contract `contracts/tool_contracts/solar_modulation_force_field.json` (M1's library replaces it later behind the same call), then sums.
- **(2)** With fit-side modulation on, the fit sends no modulation parameter, so a provider with a declared modulation block (USINE) returns its unmodulated isotopic LIS; a top-of-atmosphere prediction returned anyway is refused by `propagation_fit.py` as `double-modulation` (core/provider itself refuses a point with two modulation parameters as `invalid-request`).
- **(3)** A consistency test: the same USINE point, fit-side against provider-side (K2).

**Stop rule:** stop if the provider gives no isotopic LIS (report; never fall back to provider-side).

#### §G2 Text fixes and r3 amendments

- **Prerequisites (merged):** P0
- **Capabilities:** `repo` · **Wave:** 1 · **Critical:** no
- **Fallback:** none: G2 `blocked` is reported at CP1; RC still runs, since its prerequisites need only be terminal
- **Consent:** none beyond D3
- **Acceptance:** G2-1, G2-2

Worktree `crflux-g2`.

**Steps:**

- **(1)** Update "Tool coverage" in `cosmic-ray-propagation.md` to the 0.66.1 state (USINE V3.5 and DRAGON2 `tested-in-declared-environment`, F1 partial reproduction, the state of fit-side modulation), and rerun `tools/reference_inventory.py`.
- **(2)** Apply Appendix A's amendments to r3's text and add an r4 row to its Version history, both language versions together.

#### §G3 Observables and axes

- **Prerequisites (merged):** P0, ENV
- **Capabilities:** `repo`, `env-usine`, `compute` · **Wave:** 2 · **Critical:** yes
- **Fallback:** none (critical)
- **Consent:** D3 (contracts minor `CV-G3`, `CORE_VERSION` minor)
- **Acceptance:** G3-1 to G3-6

Worktree `crflux-g3`. Add optional fields to provider declarations and predictions: `quantity` (`flux`, `ratio`, `fraction`), `species` (with charge sign), `axis` (`rigidity`, `ekn`, `energy`), `level` (`lis`, `top-of-atmosphere`); `bin_semantics` (`propagation_fit.py` already compares the two values when both are given; G3-4 adds that both must be given); the `want` item `isotopic-lis`; to dataset entries an optional `charge_sign` given per charged term of the observable (one value for a flux, one per term for a ratio or a fraction), so that time stays the only content of `period`; and the period whitelist grammar (Canonical names). The requirement that a dataset used by a charge-dependent model carries `charge_sign` belongs to M1, where such models first exist (M1-6). A fraction is the bin-integrated e⁺/(e⁺+e⁻) (extending r3 P2). The gate refuses mismatched axes. Declarations carry no `contract_version` (`contracts/validate.py` lines 1741-1743), so no gating constant can separate old from new ones. G3 follows the precedent of contracts 3.16.0 instead: the new requirements (`bin_semantics` on both sides, the axis checks) apply only to declarations that use one of the new optional fields (`quantity`, `axis`, `level` or the `want` item `isotopic-lis`), so a declaration without them validates as before and the change stays a contracts minor (r3 R11). The core/provider checks (period grammar, `isotopic-lis`) are a `CORE_VERSION` minor, in the shared-file table with G3 as the only writer. If `CV-G3` is released before M1 merges, M1 takes its own contracts minor `CV-M1`. G3 also fixes Appendix A item 5: the closed-form provider of `cr-secondary-ratio` returns ratios of bin integrals (r3 P2), not bin averages. Contracts minor (`CV-G3`).

#### §H1 Data transcription and latest results

- **Prerequisites (merged):** P0
- **Capabilities:** `repo`, `net-data`, `net-literature` · **Wave:** 1 · **Critical:** yes
- **Fallback:** an item that cannot be transcribed goes to `unresolved_inputs`, listed per downstream WP; a WP whose card needs such an item stops at that step and is escalated (`blocked`; an R track `unavailable`)
- **Consent:** D4 (network reads)
- **Acceptance:** H1-1 to H1-6

Worktree `crflux-h1`; needs Q2.

**Steps:**

- **(1)** For every species, run a hep-citations "latest result" check and record what is superseded (for example p̄/p 2016 → the 2025 per-rotation result).
- **(2)** Transcribe values from the official AMS data tables (preferred) or the paper's Supplemental Material; CRDB only as a cross-check, labelled secondary.
- **(3)** Every record states `bin_semantics`, the axis, the definition of Ẽ, the systematic breakdown per source and its time-dependent/time-independent class, and the absolute rigidity-scale (or energy-scale) uncertainty that N2's `rigidity_scale` prior and E1's `energy_scale` need.
- **(4)** Write new artifact versions and keep the old records.
- **(5)** Every value has a claim id.
- **(6)** Transcribe the AMS/PAMELA p̄ ratio for R2 (Adriani et al. 2013 [V]) as a non-AMS record labelled with its source.
- **(7)** For every per-rotation series, record the rotations present and missing per species, and the exposure per period where published (P1 step 4).
- **(8)** For every reproduction target, transcribe the dataset version the paper used (the 2016 p̄/p, the PRL 122 e⁺ table, the review's proton table, the S42 lepton tables) beside the latest one, and for R4 count n_E below and above 6 GeV inside 1–21 GeV.

**Stop rule:** stop when a table has no per-source systematics: record it in `unresolved_inputs`; never split it yourself.

#### §H2 Model-supplied covariances

- **Prerequisites (merged):** H1
- **Capabilities:** `repo`, `net-arxiv`, `net-literature` · **Wave:** 2 · **Critical:** yes
- **Fallback:** Heisig 2020 covariances unobtainable: H2 merges without them, and R2 becomes `unavailable` at the step that needs them
- **Consent:** D4 (arXiv ancillary files)
- **Acceptance:** H2-1 to H2-3

Worktree `crflux-h2`.

**Steps:**

- **(1)** Per P22, build C for each dataset with `build_covariance.py` from the systematic breakdown: one correlation length per source if the H2 hep-citations check confirms that Derome 2019 uses per-source lengths, otherwise one common length; Derome 2019 is a B/C study, so applying its defaults to other species is stated in each record as an assumption.
- **(2)** For time series, per P23, split out the time-independent nuisances and the time-dependent C_tdep(τ).
- **(3)** Label every covariance `model-supplied`.
- **(4)** The list of scanned correlation lengths is a set of model alternatives.
- **(5)** Obtain the Heisig 2020 ancillary covariances (consent: arXiv download) and add them as another alternative, labelled third-party (Q3); R2 needs them, so if they cannot be obtained R2 is `unavailable` with the reason.

#### §M1 Modulation model library

- **Prerequisites (merged):** G1
- **Capabilities:** `repo`, `net-literature` · **Wave:** 4 · **Critical:** yes
- **Fallback:** none (Kuhlen–Mertsch is optional)
- **Consent:** D3 (contracts minor, if `CV-G3` is released)
- **Acceptance:** M1-1 to M1-7

Worktree `crflux-m1`. A new script `solar_modulation_models.py` implements: the force field (calling the existing script, not rewriting it); the energy-dependent FF (Corti 2016 Eq. 7, T_L and T_H fixed); the charge-sign- and rigidity-dependent form of Cholis 2016 (Eq. 12); Kuhlen–Mertsch 2019 optional. Every model has a derivation record, unit checks and a limit test (the charge-dependent term → 0 reduces to the force field). Heliospheric inputs (WSO tilt L/R, field strength) are aligned through `bartels_rotation.py average`, with the lag as a parameter. Tool-contract input: isotope Z and A, its `charge_sign`, LIS table, model id and parameters; each model declares whether it is `charge_dependent`; output: the TOA flux. Last step: switch `propagation_fit.py` from the force-field contract to this contract behind the same call, with the force-field results unchanged (`modulation_series_fit.py` does not exist yet; T1 builds it on this contract from the start).

#### §N1 Shared LIS and Voyager anchor

- **Prerequisites (merged):** G1, G3, H1
- **Capabilities:** `repo`, `net-data`, `compute` · **Wave:** 4 · **Critical:** yes
- **Fallback:** Voyager data unobtainable: fix one LIS convention and record it (P16); N1-2 then fails as an allowed failure (§0.6), with the verifier citing the evidence that the data are unobtainable, and is reported
- **Consent:** D4 (Voyager tables)
- **Acceptance:** N1-1 to N1-4

Worktree `crflux-n1`.

**Steps:**

- **(1)** The LIS is either a cubic spline in ln R (the number of knots is a model alternative) or the provider's propagated LIS (provider mode only after Gate F, with F1C's declared noise treatment).
- **(2)** Voyager 1 p and He data from outside the heliosphere enter as unmodulated datasets (transcribed by N1 into non-AMS records labelled with their source, as in H1, with consent; source: the Voyager 1 interstellar spectra of Cummings et al. 2016 [V]).
- **(3)** Synthetic closure: known LIS and φ series → fit → bias and pulls.
- **(4)** Report the correlation matrix of LIS knots and φ, showing that the anchor breaks the φ–LIS degeneracy.

#### §N2 Primary providers and hardening

- **Prerequisites (merged):** N1, H2, F1C
- **Capabilities:** `repo`, `env-usine`, `compute`; `env-dragon2` for N2-6 only (optional) · **Wave:** 5 · **Critical:** yes
- **Fallback:** DRAGON2 absent or partial, or its `isotopic-lis` failing for a cause the verifier attributes to DRAGON2 with evidence: N2-6 is an allowed failure (§0.6), reported; the USINE fits continue and N2 merges
- **Consent:** D3 (adapter minor)
- **Acceptance:** N2-1 to N2-6

Worktree `crflux-n2`.

**Steps:**

- **(0)** First the r3 known-issue-2 check (Appendix A item 4): the translators pass `sources.abundances` through as fit parameters `abund_<X>` and write them into the run record, and refuse an unstated injection variable or a gas term without units; a silent drop fails.
- **(1)** The USINE (and DRAGON2) provider declares and outputs primary p, He, C, O fluxes (r3 P11 unit checks); DRAGON2 also gains the isotopic output `isotopic-lis` needs (G1).
- **(2)** The injection spectrum takes breaks (the `R_break_gv` family exists), and the presence of a break is tested with `break-scan` toy calibration (P24).
- **(3)** Joint primary plus secondary fit (r3 P14: free source abundances `abund_<X>`, each a fit parameter with bounds; criterion N2-4).
- **(4)** A rigidity-scale nuisance `rigidity_scale` fully correlated across species; if H1 left the scale uncertainty in `unresolved_inputs`, N2 stops and reports (the executing agent never supplies a width); E1 does the same for `energy_scale`.

#### §P1 p̄ source term and propagation

- **Prerequisites (merged):** G3, H1
- **Capabilities:** `repo`, `env-usine`, `net-arxiv`, `net-literature`, `compute`; `env-dragon2` for its DRAGON2 fallback · **Wave:** 3 · **Critical:** yes
- **Fallback:** no antinucleus module in USINE V3.5: DRAGON2 (P2 and R2 then also need `env-dragon2`), else P1 `unavailable` and P2, R2 follow by propagation; no energy basis: P1 merges and P2 takes its fallback branch
- **Consent:** D4 (Setup 1 full text)
- **Acceptance:** P1-1 to P1-7

Worktree `crflux-p1`.

**Steps:**

- **(0, first)** Read Setup 1's full text for its p̄ cross-section set, fit rigidity range and parameter count (Q6), before the sets are chosen.
- **(1)** Add published cross-section sets (at least two [V]) to profile `cr-secondary-antiprotons`, keeping TOY for tests.
- **(2)** Providers serve the p̄ LIS: USINE's antinucleus module ([I]: confirm V3.5's capability; otherwise DRAGON2, or label `unavailable`, which also makes R2 `unavailable` because Setup 1 needs a two-zone p̄ prediction), with tertiaries and losses per P21.
- **(3)** Cross-section sets are model alternatives and their parameter uncertainties nuisances (hep-theory prescription).
- **(4)** P̄/p is the ratio of the bin integrals of the separately modulated differential fluxes of numerator and denominator, each modulated fit-side with its own `charge_sign` (P17, P18): provider-side modulation allows only the force field and one potential per point, so it cannot give two signs. For a dataset whose period spans more than one polarity epoch (the 2016 p̄/p covers 2011-05 to 2015-05, across the reversal), each term is the exposure-weighted average of per-period modulated predictions, with the weights H1 records; where no weights are published, the period is fitted as one era and the prediction is flagged as an approximation.
- **(5)** `decomposable` is one flag per provider declaration, so the energy basis comes from a second USINE declaration `usine-pbar-basis` (same entrypoint, `decomposable: true`, observables the p̄ basis only, components per source-energy bin and per halo profile), leaving the existing `usine` declaration unchanged; owner P1. If USINE cannot give the basis, P2 takes its fallback branch.

#### §P2 p̄/p fit and dark-matter search

- **Prerequisites (merged):** P1, H2, N2, F1C, M1
- **Capabilities:** `repo`, `env-usine`, `compute`; `env-dragon2` if P1 fell back to DRAGON2 (`conditional_requires`) · **Wave:** 6 · **Critical:** yes
- **Fallback:** no energy basis from P1: the fallback branch of direct runs; a derived budget above 5000 runs (P2 and R2 together) is an escalation (`budget`): P2 `blocked` unless an early answer sets its cap (§0.6), which also returns R2 to `pending`
- **Consent:** D7 (final run cap, after the benchmark)
- **Acceptance:** P2-1 to P2-6

Worktree `crflux-p2`.

**Steps:**

- **(1)** Transport parameters come from B/C, either fitted jointly in one likelihood or as a prior with the full covariance of the C2 posterior; never a Gaussian on δ alone. The p and He LIS that feed the p̄ source term are the ones N2 fits to the p and He data (in the same fit or with their covariance), never the provider's defaults.
- **(2)** Dark-matter templates (injection spectra and halo profiles supplied by hep-theory, as model families).
- **(3)** The amplitude ≥ 0 boundary and the mass scan are calibrated with toys, and local and global significance are both reported.
- **(4)** The result is recomputed over all four P25 axes (H2 covariance models, P1 cross-section sets, propagation families, modulation models), with survival per P25. Cost: the dark-matter p̄ flux is linear in ⟨σv⟩, but its propagated spectrum depends on the transport parameters, which P2 and Setup 1 fit, so it must be propagated again at every transport point. Strategy: at each transport point the declaration `usine-pbar-basis` returns a fixed energy basis of p̄ injection components (P1 step 5; without it, the fallback branch below), one basis per halo profile; any dark-matter spectrum at any mass is then a linear combination of them, so the mass scan costs no extra run at that point. Background-only toys for the global significance run through an emulator of the background and the basis, which P2 trains first (hep-ml; an `ml-artifact` with `training_domain`; declared as provider `emulator-pbar`; the existing emulator serves B/C only), with its valid domain checked (r3 E2 tooling, `check_surrogate_domain.py`), never at out-of-domain points. Fallback branch, when P1 gives no basis: each dark-matter mass needs its own runs at each transport point, the emulator is trained on those direct runs, and the budget counts them. Budget, in either branch: P2's first commit measures the runs per transport point (an r3 A4-style benchmark) and derives the run budget for P2 and R2 from it; 5000 provider runs is the provisional ceiling, and only the maintainer approves the final cap (tested by P2-5). A toy whose fit fails counts as exceeding the observed statistic (conservative), and the result is also reported with failed toys excluded. Loop limits: at most 5 restarts per mass point; stop when more than 2% of toys fail (failed toys are counted as described above).

#### §E1 e⁺ phenomenological fit

- **Prerequisites (merged):** G3, H1, H2
- **Capabilities:** `repo`, `compute` · **Wave:** 3 · **Critical:** no
- **Fallback:** none
- **Consent:** none beyond D3
- **Acceptance:** E1-1 to E1-3

Worktree `crflux-e1`.

**Steps:**

- **(1)** New profile `cr-positron-phenomenology` with the AMS parametrization Φ(E) = (E²/Ê²) [C_d (Ê/E₁)^γd + C_s (Ê/E₂)^γs exp(−Ê/E_s)], Ê = E + φ, E₁ = 7.0 GeV, E₂ = 60.0 GeV, fitted over 0.5–1000 GeV with six free parameters (AMS profile C97 [C]). The φ here (`ehat_shift_gev`) is part of the parametrization: the model is top-of-atmosphere by construction, is fitted through `covariance_fit.py` and never through fit-side modulation (P17).
- **(2)** A closed-form model function, fitted through `covariance_fit.py fit --allow-plugin` on the energy axis, not through `cr-provider/1` (core/provider's `check_modulation` rejects a top-of-atmosphere prediction from a provider without a modulation block, and this φ is not a modulation parameter).
- **(3)** Fit in `inv_E_s_per_gev` to handle the 1/E_s = 0 boundary. Report the cutoff significance two ways: first with AMS's own method (Δχ² contour mapping, C97), which is what R3 compares; then toy-calibrated on the boundary (P24), as an added result. Testing for the source term itself (C_s = 0) is a Davies problem.
- **(4)** The comparison gate (`contracts/comparison/gate.py`, r3 R5) runs on the start point before the fit; an energy-scale nuisance; charge confusion (charge-confusion-analysis skill) enters as a nuisance only if the dataset record does not already include it.

#### §E2 Lepton provider and extra sources (optional)

- **Prerequisites (merged):** E1, F1C
- **Capabilities:** `repo`, `env-dragon2`, `compute` · **Wave:** 4 · **Critical:** no (optional WP)
- **Fallback:** optional: `unavailable` when DRAGON2 lepton propagation is absent (D11)
- **Consent:** D3 (adapter minor)
- **Acceptance:** E2-1, E2-2

Worktree `crflux-e2`; needs Q5.

**Steps:**

- **(1)** DRAGON2 lepton propagation (with P20 losses), or label `unavailable`.
- **(2)** The secondary e⁺ source term from p and He fluxes and cross sections.
- **(3)** Extra-source templates as model families: pulsars (injection index, cutoff, distance and age) and dark matter.
- **(4)** E⁺ and e⁻ fitted together with charge-dependent modulation (M1).

#### §T1 Time-series fit tool

- **Prerequisites (merged):** G1, M1, H2, N1
- **Capabilities:** `repo`, `compute` · **Wave:** 5 · **Critical:** no
- **Fallback:** none (provider mode is implemented and refused before Gate F, T1-6, but not run here)
- **Consent:** none beyond D3
- **Acceptance:** T1-1 to T1-6

Worktree `crflux-t1`. A new `modulation_series_fit.py` takes multi-species, multi-period dataset-records on a common period grid (the union of rotations, with a per-species mask for missing rotations; H1 records the missing rotations per species), one LIS source (the N1 spline, or a provider only after Gate F has opened) and one M1 modulation model; outer loop over the LIS, inner per-period profiling as in §1; time-independent systematics as explicit nuisances (P23); a τ scan as model alternatives. Output: the per-period parameter series, its full covariance, and autocorrelation diagnostics of the residuals. Synthetic closure: at least 100 periods. Performance: provider calls per outer iteration do not depend on the number of periods (tested by counting). Loop limits (iteration cap): maximum-iteration count 50 for the outer loop and 20 block-coordinate sweeps per iteration; on reaching either limit, stop, write the fit as `not-converged` and report.

#### §T2 Charge sign and polarity reversal

- **Prerequisites (merged):** T1, M1
- **Capabilities:** `repo`, `compute` · **Wave:** 6 · **Critical:** no
- **Fallback:** none
- **Consent:** none beyond D3
- **Acceptance:** T2-1 to T2-5

Worktree `crflux-t2`.

**Steps:**

- **(1)** P with p̄, and e⁺ with e⁻, in the same periods, on the same axis, with the same exposure treatment (AMS profile, "Charge-sign-dependent modulation").
- **(2)** Per-period modulation parameters for each charge sign (from T1), with the charge-sign-dependent term set by the polarity epoch of each period, never one parameter set for a whole epoch (`cosmic-ray-propagation.md`: one φ per period). Three families: "segmented with a transition segment" (era A, the reversal interval, era B: the reference, as the plugin's rule asks), "logistic parameter transition" and "two eras, no transition segment". The epoch edges and the switch dates are named with their source and committed before fitting (R9). Δχ² = χ²(reference) − χ²(alternative), calibrated by toys generated under each family in turn (P24: non-nested families); the two alternatives are also compared with each other, as the nested Chernoff pair of P24.
- **(2b)** The C90 ratio fit, a separate function. The R4 target follows C90 [C]: R_e = Φ(e⁺)/Φ(e⁻) fitted per energy bin with four free parameters (R0, C, t_1/2, Δt) in the bins below 6 GeV, where C is large; Δ_80 = 4.39 so that Δt is the 10%–90% time; the common Δt comes from those bins; in the bins from 6 to 21 GeV, Δt is fixed to the common value and t_1/2 follows t_1/2(E) − t_rev = τ_C90 (E/GeV)^ρ (C90's procedure, Eq. 18); t_rev = 1 July 2013 is a stated choice.
- **(3)** Hysteresis is diagnosed from the same T1 output; no separate fit.

#### §R Reproduction targets and tolerances (Q6 answered)

Each R track is its own WP (worktree `crflux-r<n>`), with acceptance R-1 to R-4; its first commit copies its tolerance rows into its `VALIDATION.md` section unchanged.

| WP | Prerequisites (merged) | Capabilities | Wave | Critical | Fallback |
|---|---|---|---|---|---|
| R1 | H1, F1C | `repo` | 3 | no | partial reproduction with attribution (no V1 credit) |
| R2 | P2 | `repo`, `env-usine`, `compute`; `env-dragon2` if P1 fell back to DRAGON2 | 7 | yes | `unavailable` or partial with attribution |
| R3 | E1, F1C | `repo`, `compute` | 4 | no | partial reproduction with attribution |
| R4 | T2, F1C | `repo` | 7 | no | partial reproduction with attribution |

| Track | Target | Compared quantity |
|---|---|---|
| R1 nuclei | The review's smooth-break fit of the proton flux over 45 GV–1.8 TV: γ = −2.853 (+0.002/−0.003)(fit) ± 0.003(sys) ± 0.007(sol), Δγ = 0.22 (+0.03/−0.02)(fit), s = 0.09 (+0.03/−0.02)(fit), R0 = 331 (+51/−37)(fit) (+111/−96)(sys) ± 2(sol) GV, χ²/dof = 25/26, with the (fit)/(sys)/(sol) split of C79 (AMS profile C78 [C]) | γ, Δγ, s, R0 |
| R2 p̄ | Heisig, Korsmeier, Winkler 2020 (Phys. Rev. Research 2, 043017; arXiv:2005.04237), **Setup 1** (read 2026-11-13, Tables 2 and 4): a semi-analytic two-zone diffusion model with L fixed at 4 kpc, free K0, δ, η, V_a and V_c (best fit V_c = 0; 7 parameters without dark matter, Table 2), and the Cholis et al. 2016 modulation (φ0, φ1); data AMS-02 B/C (2016, 63 bins), AMS-02 p̄ flux (2016, 57 bins), and the AMS/PAMELA p̄ ratio (17 bins); dark matter χχ → b̄b scanned over 10–10⁴ GeV; with the paper's AMS-02 covariance (ancillary files) and without it. Published, with correlations: χ²_tot 137.6 without dark matter and 137.3 with it, Δχ² = 0.3, m_DM = 88 GeV, local 0.5σ, no global value. Without correlations: 81.7 and 78.2, Δχ² = 3.5, m_DM = 76 GeV, local 1.9σ, global 0.8σ. Setup 2 needs GALPROP (`unavailable`, r3 D2) and is not a target | χ² per dataset and total, Δχ², the effect of the correlations, significances |
| R3 e⁺ | PRL 122, 041102 and the review (C97 [C]): C_d = (6.51 ± 0.14) × 10⁻², γ_d = −4.07 ± 0.06, C_s = (6.80 ± 0.15) × 10⁻⁵, γ_s = −2.58 ± 0.05, φ = 1.10 ± 0.03 GeV, 1/E_s = 1.23 ± 0.34 TeV⁻¹; 1/E_s = 0 at 4.07σ; χ²/dof = 50/68 | the six parameters, the significance by AMS's method |
| R4 time | e⁺/e⁻ transition Δt = 830 ± 30 days, energy independent; t_1/2(E) − t_rev = τ_C90 (E/GeV)^ρ with ρ = −0.33 ± 0.04 (stat) (+0.08/−0.15)(syst) and τ_C90 = 580 ± 19 (stat) ± 136 (syst) days (C90 [C]); data: the 79-rotation lepton fluxes in energy (S42; C39, C89), not the 2025 rigidity tables; the full table has 49 × 79 = 3871 ratios, and the fits use the n_E bins inside 1–21 GeV (n_E counted by H1, split at 6 GeV) | Δt, ρ, τ_C90 |

A reproduction uses the dataset version the original paper used (for example the 2016 p̄/p for R2, the data through November 2017 for R3), never a later one, with the paper's own functional form and fit range. Every reproduction fit must converge under the Gate F rule. A pass needs every row of its track. A reproduction follows the paper's own modelling choices even where this plan's rules differ (for example the p and He inputs of R2's Setup 1, which do not come from an N2 fit), and lists each departure (R-4).

Notes per target: **R1** fits the review's own form Φ = C (R/45 GV)^γ [1 + (R/R0)^(Δγ/s)]^s to the review's proton table (not PRL 114). The plugin's smooth form in `core/stats/broken_power_law.py` has exponent 1/s instead of Δγ/s, positive indices, and the normalization at the break with a factor 1/2. Its s is therefore s_review / Δγ (0.09 / 0.22 ≈ 0.41), not the review's s. Fit the review's form directly, or convert and record the mapping. **R2** runs in P2's Setup 1 configuration (L = 4 kpc fixed, V_c = 0, η free, Cholis 2016 modulation from M1). **R3** fits E1's profile to the PRL 122 table (data through 12 November 2017, C24). **R4** uses T2's per-energy logistic fit (step 2b), C90's procedure, on the n_E energy bins inside 1–21 GeV of the 49 × 79 S42 table (3871 ratios in all, C90): four free parameters below 6 GeV, Δt fixed and t_1/2 from Eq. 18 above.

**Tolerances (set at the maintainer's request on 2026-11-13).** Each R WP's first commit copies its rows into `VALIDATION.md` unchanged (R9); they may be tightened, never loosened. σ is the published uncertainty of the compared quantity; for an asymmetric error, use the side toward the deviation. A partial reproduction, in any track, is recorded with the quantified contribution of each attributed cause, does not pass the table, does not count for DoD item 4 and gives no V1 credit. R1, R3 and R4 refit AMS's own tables with AMS's own function, so a large miss can only come from the error model or the transcription, and the windows are tight. R2 crosses propagation codes, so its windows are wider and partly qualitative.

| Track | Quantity | Pass window | Reason |
|---|---|---|---|
| R1 | γ, Δγ, s, R0 (C78; published values in the R1 target row) | central values within 0.3 σ(fit); fit errors within a factor 0.8–1.25 of the published (fit) errors | same table, same function; the (fit) errors use statistics plus uncorrelated systematics (C79), so H1 must separate the uncorrelated part |
| R1 | χ² | 25 for 26 dof, within ±2 | same data and error model |
| R1 | fallback when H1 cannot separate the uncorrelated systematics | central values within 0.5 σ(fit), with the assumed split recorded; counts as a partial reproduction (no V1 credit) | the error model is then assumed, not reproduced |
| R2 | χ²_tot without dark matter, with correlations / without them | 137.6 / 81.7, each within ±max(3, 3%), i.e. ±4.1 / ±3.0; every per-dataset χ² (B/C, p̄, AMS/PAMELA) within ±max(2, 5%) of Table 2 | a different two-zone implementation (USINE) and the cross-section inputs |
| R2 | Δχ² from dark matter, with correlations / without them | 0.3 / 3.5, each within ±1.0 | Δχ² cancels most common-mode code differences |
| R2 | effect of the correlations: Δχ²(without) − Δχ²(with) | 3.2 within ±1.0 | this is the paper's main finding |
| R2 | verdicts | with correlations, local significance below 2σ (paper 0.5σ); without, local below 2.5σ (paper 1.9σ) and global below 1σ (paper 0.8σ), with the global value from background-only toys of the scan; without correlations, best m_DM in 50–115 GeV (paper 76). With correlations there is no mass window: Δχ² = 0.3 does not localize the mass | the paper's conclusion is the reproducible content |
| R2 | Table 4 transport parameters (K0 39.8 kpc²/Gyr, δ 0.464, η −0.86, V_a 45.1 km/s, φ0 0.72 GV, φ1 0.75 GV, with correlations and no dark matter) | attribution only, no pass window (the table gives no errors) | reported beside the fit with each difference attributed |
| R3 | C_d, γ_d, C_s, γ_s, φ, 1/E_s (C97) | each within 0.2 σ of the value in the R3 target row | same table, same function and range (0.5–1000 GeV) |
| R3 | χ² | 50 for 68 dof, within ±2 | same error model (AMS's stated treatment, H1) |
| R3 | significance of 1/E_s = 0 by AMS's contour method | 4.07σ within ±0.15σ | same method; the toy-calibrated significance is reported as a new result, with no window |
| R4 | Δt common to all energies (C90) | 830 days within ±15 days (0.5σ); its error within a factor 0.7–1.4 of 30 days | same ratio data and function; time-dependent correlations are not published (P23), so the error gets a wider factor |
| R4 | ρ, τ of t_1/2(E) − t_rev | within 1 σ(stat) of the C90 values in the R4 target row: ρ = −0.33 ± 0.04, τ_C90 = 580 ± 19 days | only the statistical part is reproducible from the tables |
| R4 | per-energy fits over the n_E bins in 1–21 GeV (four free parameters below 6 GeV; above, Δt fixed and t_1/2 from Eq. 18, as C90) | the number of bins whose χ² lies outside its central 95% interval is at most the 99% quantile of Bin(n_E, 0.05) (for example 4 for n_E = 20; computed with `scipy.stats.binom.ppf(0.99, n_E, 0.05)` once H1 has counted n_E), and the summed χ² is inside its central 99% interval | the paper reports χ²/dof of about 1; a rule of "95% of the bins" would fail a correct fit about 26% of the time at n_E = 20 |
| r3 F1 (F1C) | δ, K10 for BIG, SLIM and QUAINT-Vc0 | the D9 windows of CRPROP-F1, unchanged, plus convergence | already frozen in r3 |

#### §V1 Capability map and routing

- **Prerequisites (merged):** —; terminal: R1, R2, R3, R4, F1Cb
- **Capabilities:** `repo` · **Wave:** 8 · **Critical:** no
- **Fallback:** no R track merged with a pass, or F1C-7 not met (F1Cb not merged): V1 `skipped` and reported at CP1, without waiting for answers
- **Consent:** D12 (conditional)
- **Acceptance:** V1-1

**Steps:**

- **(1)** Put each passed track's `VALIDATION.md` section and attribution table into the campaign report for CP1.
- **(2)** Only if at least one R track passed (merged, with R-1 to R-4 passed in its verifier report) and F1C-7 is met (otherwise V1 is `skipped`), and under D12, add one row per passed track to `docs/capability-map.json` (owner hep-statistics), each in its own row and outside v1 until CP1; r3's `propagation-global-fits` row is not changed (Q9). Stop if an item id clashes.
- **(3)** Add English and Traditional Chinese routing cases for each new row, then run `tests/routing/make_cases.py` and `tools/capability_map.py --write`.
- **(4)** Run the checks of V1-1.

Out of scope for V1: `SKILL.md` descriptions, the v1 flag and any paid live routing run (all at CP1).

## Deliverables

- **D-PLAN**: `docs/dev/cr-flux-fits/cr-flux-fits-plan.zh.md` (original) and `.md` (English), each passing `lint_task.py`; committed by P0.
- **F1C**: diagnosis record, USINE output change (option or patch with hash) or a response-surface verdict, `optimizer.coordinates: "whitened"` in `propagation_fit.py` with tests, refit records of BIG, SLIM and QUAINT-Vc0, a `VALIDATION.md` CRFLUX-F1C section.
- **G1**: fit-side modulation path of `propagation_fit.py` with tests; **G2**: updated `cosmic-ray-propagation.md`, an r4 row in r3's Version history; **G3**: schema fields and fixtures; the conditional-requirement rule (new fields only); the comparison-gate refusal of mismatched axes; the core/provider period-grammar and `isotopic-lis` checks; USINE's `isotopic-lis` implementation; the closed-form ratio fix; `CV-G3` and the `CORE_VERSION` minor.
- **H1**: new AMS dataset-record versions and claims; **H2**: covariance configurations and records.
- **M1**: `solar_modulation_models.py`, tool contract, derivation records, tests.
- **N1, N2**: LIS modes, Voyager dataset records, primary provider outputs, break toy-calibration records.
- **P1, P2**: p̄ cross-section sets, p̄ provider outputs, a dark-matter search example and its family table.
- **E1, E2**: `cr-positron-phenomenology` profile; lepton provider (optional).
- **T1, T2**: `modulation_series_fit.py`, synthetic example `examples/modulation-series-fit/`, a new section of `time-series-inference.md`.
- **R1–R4**: `VALIDATION.md` sections and attribution tables; **V1**: capability map and routing cases.
- **P0**: the campaign files of §0.3 and the `CRFLUX-ACCEPTANCE` section of `VALIDATION.md`; **ENV**: `capabilities.json`, run records and environment manifests; **RC**: `campaign-report.md` and `pr-draft.md`.
- Every WP: a `VALIDATION.md` section, a CHANGELOG Unreleased entry, a report in the §0.8 format.

## Acceptance Criteria

#### Workflow (WF) and ENV

- [ ] WF-1 The new `docs/dev/cr-flux-fits/workflow.json` (written by P0) passes `workflow_check.py dag`: every prerequisite and capability is defined, the DAG is acyclic, and no prerequisite's wave is later than its dependant's (the checker's rule; in this plan every prerequisite's wave is strictly earlier).
- [ ] WF-2 After P0 the sha256 of `acceptance.json` is recorded in `VALIDATION.md` `CRFLUX-ACCEPTANCE`; up to RC no entry has been changed or deleted, only new ones added (`workflow_check.py acceptance`).
- [ ] WF-3 Every `merged` WP has a verifier PASS report, and the verifier is not the agent that wrote the WP; every merged WP that D14 lists also has a physics-reviewer PASS report from another agent.
- [ ] WF-4 After every merge into integration the static checks pass; failed merges have been reverted.
- [ ] WF-5 The campaign files of `docs/dev/cr-flux-fits/` are changed only by the orchestrator (`workflow_check.py diff` on every WP branch).
- [ ] WF-6 No loop exceeds the limits of §0.7; every WP that reached a limit is in the escalation queue.
- [ ] WF-7 From CP0 to RC nobody was asked anything outside the decision record; nothing was pushed, `main` was not changed and no pull request was opened.
- [ ] WF-8 Resumption tests on a synthetic test campaign, one per state, each simulated by starting a fresh orchestrator subagent on the test integration copy instead of a person ending the session: with a WP `dispatched` (with and without the completion marker), `waiting-jobs` or `verifying`, and between `git merge` and the status commit; each resumption per §0.10 leads to that WP being merged exactly once, with the dispatch, rework and resumption counters preserved.
- [ ] WF-9 No WP was dispatched without its capabilities; every `skipped` or `unavailable` WP took the fallback of the dispatch table and is in the report.
- [ ] WF-10 After RC merges the latest `main` into the integration branch, `run_all_checks.py` and `check_relocation.py` pass, or every failure is shown to occur identically on `main`; the campaign report and the pull-request draft exist.
- [ ] WF-14 Gate F held: every approved request of a WP other than ENV, F1C and F1Cb whose campaign runs a fit as approval item 8 defines it (in mode A, every campaign in a resume note whose card step is a fit) has a run-worktree commit in `approvals.md` (in mode A, in the resume note) that has F1C's merge commit as an ancestor.
- [ ] WF-15 Every WP is terminal at RC: none is left `pending`, `waiting-capability`, `dispatched`, `waiting-jobs` or `verifying`, and every `skipped` or `unavailable` WP names the prerequisite or capability it propagated from, or the fallback it took (a judgment entry: the copied checker has no state check).
- [ ] ENV-1 `capabilities.json` lists every capability of §0.4 with the command and output that show its state.
- [ ] ENV-2 USINE is built on the D2 cluster from the source of D5 (V3.5 commit fb53006d), and DRAGON2 from D6 (cd588707) or its failed build recorded with `env-dragon2` `absent` (which does not stop ENV from merging); `tools/crflux_job.py` runs the installed USINE from a frozen bundle in the post-build pilot of §0.4 step 3; each with a `computational-run` record and an environment manifest, and the environment is registered as env-slurm in `VALIDATION.md` and `adapters/cr-propagation/adapter.json`.
- [ ] ENV-3 The live tests of `tests.adapters.test_cr_propagation` (`HEP_USINE_LIVE_TEST=1`, `HEP_DRAGON2_LIVE_TEST=1`) pass on the cluster with their own tolerances, or every difference from the env-E2 fixtures is recorded with its size and escalated, with no tolerance loosened.
- [ ] WF-11 No external-code run, toy batch or build ran on the login node: every run record names its node, and in mode B its Slurm job id; every campaign run from a run worktree at a recorded commit.
- [ ] WF-12 Every campaign that completed merged complete (each chunk exactly once), every campaign that ended otherwise (attempt limit, deadline, lost run, rejected, refused, unconfirmed) is listed in the report with its outputs unmerged, the subset check against a single-process run passed once per campaign kind, and the concurrency limits of §0.7 held (from the campaign status records).
- [ ] WF-13 Every submission's bundle digest has, before its `submit --submit`, an APPROVE in `approvals.md` for that exact request (digest, config hash, kind, chunks), copied from a verdict file carrying the agent id recorded at its dispatch in `status.json` and written after that dispatch, by the approver the orchestrator dispatched, which is neither the WP's worker, its verifier nor the orchestrator, with each policy item checked; mode B ran only with D15's exception recorded in `decisions.md`; in mode A no agent called `sbatch` or `salloc`.

#### All WPs (ALL)

- [ ] ALL-1 The WP's `VALIDATION.md` section records, in its environment field: the worktree (`git rev-parse --show-toplevel`), the branch (`git branch --show-current`), a clean `git status` at start, each prerequisite's merge commit as an ancestor of HEAD (`git merge-base --is-ancestor`), the D9 base exception, and the line numbers this document cites rechecked on the new base.
- [ ] ALL-2 The WP's frozen acceptance entries were not changed and no tolerance was loosened (`workflow_check.py acceptance`).
- [ ] ALL-3 `tools/run_all_checks.py` and `tools/check_relocation.py` pass on the WP branch, or every failure is shown to fail identically on the integration base.
- [ ] ALL-4 `tools/check_naming.py` passes with `tools/naming_known_gaps.json` not grown (`workflow_check.py gaps`); new parameter names match the canonical table.
- [ ] ALL-5 `tools/check_layering.py` passes; no file outside the card and §0.5 changed (`workflow_check.py diff`).
- [ ] ALL-6 No run output, home path, host or user name, file over 2 MiB, or more than 2 MiB added in total by the WP is committed.
- [ ] ALL-7 The final report follows §0.8.

#### F1C

- [ ] F1C-1 The diagnosis record names, for each family, cause A, B, C or "neither" with its numbers (white and smooth parts of the scatter, gradient comparison), within 200 runs.
- [ ] F1C-2 After step 2, rounding to 6 digits reproduces the old tables at all 20 points, and the new σ_noise is measured and reported with its ratio to K1's (100 times lower is the expectation, not the pass condition; convergence is judged in F1C-4); or step 2 is recorded as impossible with its two records (the option search and the failed patch attempt).
- [ ] F1C-3 The whitened-verdict test passes on the synthetic quadratic-plus-cubic with noise of step 3 (axis-aligned verdict fails, whitened verdict passes), and existing fits without the option give unchanged numbers.
- [ ] F1C-4 BIG, SLIM and QUAINT-Vc0 converge under the declared rule, with δ and K10 inside the unchanged D9 windows (F1-1 met).
- [ ] F1C-5 Nothing frozen in r3's `acceptance.json` is loosened (`workflow_check.py acceptance` passes with the same frozen sha256).
- [ ] F1C-6 The 2600-run cap, the per-family cap of 753 and the 3-round cap of step 4 are respected, and a forced-failure test reaches the BLOCKED report.
- [ ] F1C-7 Step 6 (row F1Cb) records the change of -2 ln L and δ_below with the AMS-02 C/N/O normalisation, within 60 runs, once F1C and H1 have merged. Gate F opens on F1C-1 to F1C-6 alone (row F1C); F1C-7 must be met before V1 (V1 prerequisites and V1-1).

#### G

- [ ] G1-1 Fit-side and provider-side modulation at the same USINE point differ by at most 1e-3 relative in every bin (the K2 conformance tolerance).
- [ ] G1-2 A top-of-atmosphere prediction returned while fit-side modulation is on is refused with reason `double-modulation`, and USINE, which declares a modulation block, still serves fit-side modulation unmodulated (positive test).
- [ ] G1-3 A ratio dataset is never modulated directly (negative test).
- [ ] G2-1 Every statement in "Tool coverage" matches the `adapter.json` status (a test reads adapter.json and compares key terms).
- [ ] G2-2 Both r3 language versions carry the Appendix A amendments in their text and the r4 Version-history row, changed together.
- [ ] G3-1 Existing fixtures and examples validate with the same result.
- [ ] G3-2 A mismatched axis (energy vs rigidity) is refused by the gate.
- [ ] G3-3 A fraction prediction equals ∫e⁺ / (∫e⁺ + ∫e⁻) of the same provider's bin-integrated fluxes within 1e-12 (synthetic positive fixture); a fraction formed from fluxes at a representative energy, or as the bin average of the pointwise fraction, is refused (negative fixtures). Bin-averaged fluxes give the same fraction as bin integrals, so they are not a negative case.
- [ ] G3-4 A declaration that uses a new field must give `bin_semantics`, and a mismatch is refused (negative fixture); a declaration without the new fields validates as before (positive old-style fixture).
- [ ] G3-5 `want: ["isotopic-lis"]` returns USINE's per-isotope LIS equal to its `isotope_tables` output; a provider without it (DRAGON2 until N2) refuses with `unsupported-want`; the period grammar admits every label in use at 0.66.1 (`2011_2016` and the renamed test labels; positive fixtures) and refuses `2013_pos`, `2013pos` and `2013_plus` on the provider path, the fit-side path and the spline path (negative fixtures).
- [ ] G3-6 The closed-form provider's ratios equal the ratios of its bin-integrated fluxes within 1e-12 (Appendix A item 5 closed).

#### H

- [ ] H1-1 Every transcribed value has a claim id, source URL and access date.
- [ ] H1-2 Every species has a latest-result record (superseded versions listed).
- [ ] H1-3 Per-source systematics and their time class, and the rigidity- or energy-scale uncertainty, are filled in, or listed in `unresolved_inputs`.
- [ ] H1-4 A random 10% of values checked against the table by a second, independent agent: no difference.
- [ ] H1-5 The PAMELA record and every per-species rotation list exist, each with claim ids and its source label.
- [ ] H1-6 Each reproduction target's own dataset version is transcribed with claim ids, and n_E for R4 is recorded on both sides of 6 GeV.
- [ ] H2-1 Every covariance passes `core/stats/validate_covariance.py` (symmetric, positive semi-definite, no rank or condition warning) and a Cholesky factorization (positive definite, as C⁻¹ needs), with the validator's default tolerances, never loosened in its input.
- [ ] H2-2 The covariance set is committed before any fit (R9) and contains at least: the nominal lengths, all lengths scaled by 0.5 and by 2, and the third-party covariance where one exists; the scanned object is that common scale factor of the lengths.
- [ ] H2-3 Time-independent systematics appear as nuisances, not in C (a test reads the component tags and finds no time-independent component in the assembled C).

#### M, N, P, E, T (suggested defaults)

- [ ] M1-1 Every model's force-field limit agrees with the existing script within 1e-6 relative.
- [ ] M1-2 The Corti 2016 and Cholis 2016 formulas are checked against the original equation numbers in a derivation record.
- [ ] M1-3 Unit and dimension checks are recorded.
- [ ] M1-4 The tool contract passes `contracts/tool_contract.py`.
- [ ] M1-5 After the switch, existing `propagation_fit.py` force-field results are unchanged (regression test), and a fit with the Cholis 2016 model runs end to end.
- [ ] M1-6 A dataset used with a `charge_dependent` model and lacking `charge_sign` for any of its terms is refused (negative fixture).
- [ ] M1-7 Every M1 parameter name passes the naming gate (`tools/check_naming.py`, N13), including the charge-sign terms.
- [ ] N1-1 Synthetic closure with free LIS knots and the Voyager anchor in the fit, n ≥ 1000 toys: the parameter-averaged bias ≤ 0.1σ, the per-parameter mean pulls consistent with N(0, 1/n) and the pull widths with 1 (Kolmogorov–Smirnov p > 0.01 each); a per-parameter 0.1σ rule fails one parameter with probability 0.0016 at n = 1000, so an unbiased fit with 50–200 parameters would fail it 7–27% of the time.
- [ ] N1-2 The largest |correlation| between φ and any LIS knot is below 0.9 with the Voyager anchor (from the N1-1 toys) and at least 0.1 lower than without it (from a second toy set of n ≥ 1000 fitted without the anchor), each with its toy spread reported; thresholds committed before the fit.
- [ ] N1-3 At least two knot-count alternatives, listed in the family table.
- [ ] N1-4 The Voyager records carry claim ids, the source label and the access date (as H1-1), and a random 10% of their values is checked against the source by a second, independent agent with no difference (as H1-4).
- [ ] N2-1 Primary-flux provider outputs pass PRV-1 and PRV-2 (r3).
- [ ] N2-2 The break-presence test is toy-calibrated (n ≥ 1000), not Wilks.
- [ ] N2-3 The rigidity-scale nuisance `rigidity_scale` is shared across species (the test checks it is one parameter) and carries the prior width H1 transcribed (H1-3); if H1 left it in `unresolved_inputs`, N2 stops (N2 step 4).
- [ ] N2-4 The joint primary plus secondary fit converges under the Gate F rule; every `abund_<X>` of the network is a free parameter of the fit (a test reads the fit's parameter list) and is reported with its interval; the family table is attached.
- [ ] N2-5 Step 0: abundances reach the run record (positive test); an unstated injection variable and a unitless gas term are refused (negative tests); no case is dropped silently.
- [ ] N2-6 DRAGON2 serves `want: ["isotopic-lis"]`; its per-isotope LIS summed into elements equals its existing element output within 1e-6, and DRAGON2 passes PRV-1 and PRV-2 with it.
- [ ] P1-1 At least two published cross-section sets from different publications, each covering all P21 channels (a channel flagged as an approximation is allowed only if the flagged channels together give under 10% of the source term in every fit bin over the fit range, computed with the set's own channel fractions), each the nominal set of at least one prediction, each with an external benchmark record (the three di Mauro 2014 pp parametrizations count as one publication).
- [ ] P1-2 Tertiaries and losses are on; a prediction may flag them as an approximation only if their effect, estimated with them switched on once, is below 5% in every fit bin (bound committed first, R9).
- [ ] P1-3 Numerator and denominator of p̄/p modulated separately (test).
- [ ] P1-4 Each set's benchmark has its tolerance committed first (R9); a set counts for P1-1 only if at least 80% of its benchmark points pass and every miss is attributed with a bound.
- [ ] P1-5 Each set's parameter uncertainties enter as nuisances (a test reads the nuisance list).
- [ ] P1-6 Setup 1's cross-section set, read in step 0, is included; if it is not published in a usable form, R2 is recorded as partial for R-4.
- [ ] P1-7 The energy-basis output (step 5) reproduces a direct run with a dark-matter source within 1e-3 at two masses, or the per-element run count is recorded for P2's budget.
- [ ] P2-1 Transport parameters enter through the full covariance or the joint fit (a test refuses a Gaussian on δ alone).
- [ ] P2-2 Local and global significance both reported; the global one calibrated by toys or Gross–Vitells, stated.
- [ ] P2-3 The result is recomputed over all four P25 axes and tabulated, with survival per P25; fewer than two survivors on an axis gives the single-model label.
- [ ] P2-4 A forced-failure test hits the loop limits and reports it.
- [ ] P2-5 A forced test reaches the approved run cap and stops with a report, in the basis branch and in the fallback branch; a derived budget above the provisional 5000 is refused until the maintainer approves it.
- [ ] P2-6 The `emulator-pbar` reproduces held-out direct runs within its declared accuracy, and out-of-domain points are refused (`check_surrogate_domain.py`).
- [ ] E1-1 1/E_s = 0 is reachable and tested; the cutoff significance is reported both by AMS's contour method and toy-calibrated on the boundary.
- [ ] E1-2 The fit runs on the energy axis, and Ẽ does not enter the likelihood (test).
- [ ] E1-3 An energy-scale nuisance exists and its posterior or profile is reported.
- [ ] E2-1 Losses on (P20), or the provider labelled `unavailable`.
- [ ] E2-2 Every extra-source template is in the family table.
- [ ] T1-1 Synthetic closure with at least 100 periods and n ≥ 500 toys: the period-averaged φ bias ≤ 0.1σ, and the per-period mean pulls are consistent with N(0, 1/n) (Kolmogorov–Smirnov p > 0.01). A per-period 0.1σ rule over 100 periods would fail an unbiased tool most of the time.
- [ ] T1-2 Provider calls per outer iteration do not depend on the number of periods (counting test).
- [ ] T1-3 At least three alternative τ; time-independent systematics as nuisances.
- [ ] T1-4 The full covariance of the per-period parameters is output, with the uncertainty of adjacent-period differences shown beside the single-period one.
- [ ] T1-5 A forced-failure test reaches the 50-iteration or 20-sweep cap and writes `not-converged`.
- [ ] T1-6 A provider-mode run without the noise treatment F1C declared as the default (recorded in the run configuration) is refused, and so is every provider-mode run while F1C has declared none (F1C open or BLOCKED; closed-gate fixture); spline mode needs none (tests for all three).
- [ ] T2-1 Opposite charges share the period, axis and exposure definitions (gate check).
- [ ] T2-2 The two alternatives each have Δχ² against the reference, calibrated by toys under each family in turn (non-nested), and against each other as the nested pair (boundary Δt = 0); the edges and switch dates were committed before the fit.
- [ ] T2-3 Hysteresis diagnostics use T1 output only.
- [ ] T2-4 The C90 ratio fit (four free parameters per bin below 6 GeV, Δ_80 = 4.39, a common Δt; above 6 GeV Δt fixed and t_1/2 from τ_C90 and ρ) closes on synthetic ratios with n ≥ 500 toys: the bias of the common Δt ≤ 0.1σ, and the per-bin mean pulls are consistent with N(0, 1/n) (Kolmogorov–Smirnov p > 0.01).
- [ ] T2-5 The number of modulation parameters equals periods × signs plus the time-independent shared parameters the model lists before the fit; a shared parameter may not depend on time or epoch, and a fit with one set per epoch is refused, also when the per-epoch parameters are declared as shared (negative fixture).

#### R, V

- [ ] R-1 Every row of the §R tolerance table for the track passes. A partial reproduction is recorded with the quantified contribution of each cause (cross sections, modulation, covariance, numerics, code version, transcription) and does not meet R-1.
- [ ] R-2 Data carry `observed`; covariances carry `model-supplied` or their third-party source.
- [ ] R-3 Every reproduction fit converged under the Gate F rule; an unconverged fit is not compared.
- [ ] R-4 Every departure from this plan's own rules made to follow the paper (for example the source of the p and He LIS in R2, or R1's smoothness convention) is listed with its effect.
- [ ] V1-1 F1C-7 is met, and `tools/check_routing_static.py`, `tools/capability_map.py --check` and `tools/run_all_checks.py` pass.

## Validation

Run from `<worktree>/plugins/hep-research/` with the commands of r3 Validation, plus:

- F1C: `python3 -m unittest tests.skills.hep_statistics.test_propagation_fit tests.adapters.test_cr_propagation`; live with `HEP_USINE_LIVE_TEST=1` on the cluster (in an allocation or a job, never on the login node); `python3 docs/dev/cr-propagation/workflow_check.py acceptance` (r3's frozen list, F1C-5).
- G1, T1: `python3 -m unittest tests.skills.hep_statistics.test_propagation_fit` and the new tests; the live fit-side modulation comparison needs `HEP_USINE_LIVE_TEST=1` on the cluster.
- M1: `python3 contracts/tool_contract.py`; profile derivations: `python3 profiles/theory/<id>/scripts/derive.py`.
- H1: `for f in profiles/experiments/ams-02/datasets/*.json; do python3 contracts/validate.py "$f" --profiles-from <project config binding ams-02> || exit 1; done` (`validate.py` reads only its first file argument).
- This document: `python3 skills/hep-computing/scripts/lint_task.py --repo <repo root>/plugins/hep-research <file>` for both language versions.
- Slurm and parallel runs: `python3 adapters/batch-schedulers/batch_campaign.py check-config --config <C>` for every campaign config (mode B), a pilot per campaign kind (`submit --pilot`), `status` until complete, then `merge` and `report`; mode A: `python3 skills/hep-computing/scripts/local_partition.py plan`, `run`, `status`, `merge`; the subset check of WF-12; ENV's live tests (ENV-3).
- Loop termination: the forced-failure tests of F1C-6, P2-4 and T1-5.
- Workflow: `python3 docs/dev/cr-flux-fits/workflow_check.py dag` (WF-1) and `acceptance` (WF-2) after P0 and at RC; `workflow_check.py diff --work-package <WP> --base <base>` and `gaps --base <base>` for every verifier (ALL-4, ALL-5, WF-5); a forced-failure WP (a check that always fails) to confirm that the worker stops after 3 attempts, the verifier after 2 rounds, and that the item reaches the escalation queue (WF-6); the resumption test of WF-8.

## Open Questions

Every question has an answer or an adopted default in the CP0 decision record (§0.2); only the items marked **Requires Confirmation** or **Open** need the maintainer.

- Q1 — Location of the source repo: D1, **Requires Confirmation** (no default; the run does not start without it).
- Q2 — Order of data sources and network access: answered by D4.
- Q3 — Third-party covariances (Heisig 2020 ancillary files): default adopted, a model alternative labelled third-party, never the main result of this plan's own fits; in R2 it is the reproduced paper's own input.
- Q4 — r3 F1 convergence. **Answered (maintainer, 2026-11-13): it is solved first** (F1C, Gate F); USINE output-format consent (D5); run cap 2600, taken as confirmed from the maintainer's "按建議進行" (proceed as recommended), at most 1600 if the maintainer objects (D7). **Open:** the maintainer's decision if F1C ends BLOCKED (D10); Gate F then stays closed, so F1Cb, N2, P2 and E2 are skipped and every R track becomes unavailable by propagation (§0.6) and provider-mode runs of N1's and T1's code are refused by approval item 8 (in mode A by the worker's own check); V1 and RC still run on what remains.
- Q5 — Lepton propagation code for E2: default DRAGON2 (D11).
- Q6 — Reproduction targets and tolerances. **Answered (maintainer, 2026-11-13):** the §R tables; the R2 reference numbers were checked against the paper (Tables 2 and 4). Facts still to read, by P1 step 0 and not by asking: Setup 1's p̄ production cross-section set and whether its uncertainties are fitted, the fit rigidity range, and Table 2's "No. of fit param." row, which the HTML rendering prints as 7 (9) against the expectation that the dark-matter fit has two more parameters. P1 may not choose its cross-section sets before step 0 is done. Setup 1 also needs M1's Cholis 2016 model and the PAMELA ratio data (H1, non-AMS, labelled with its source).
- Q7 — First species and span for time series. Default: p, e⁺, e⁻, p̄ per Bartels rotation in rigidity, 1.00–41.9 GV, May 2011–June 2022 (PRL 134, 051002: p̄ tables C07/C180; p, e⁻ and e⁺ per-rotation extra tables of the AMS data page, claims to be added by H1; p̄ covers 139 rotations (C120 [C]); p 143 and e⁻ and e⁺ 144 each [V: counted by a reviewer from the downloaded tables, confirmed by H1]), with He from its own per-rotation paper (H1 latest-result check). R4 uses the energy-binned 79-rotation lepton data instead (§R).
- Q8 — Independent review of this document: done (r11: R7d384d906f, three rounds, closed 2026-11-13; r12–r14 parts: R2a113559d8, three rounds, closed 2026-11-14, round-3 fixes in r15 not re-reviewed; D14).
- Q9 — v1 scope: D12 (each track on its own, after its reproduction passes and with the maintainer's decision at CP1; r3's `propagation-global-fits` row is not changed by this plan).
- Q11 — Compute mode: D15, mode B chosen (agents on the login node, compute as Slurm job arrays, each submission approved by an independent approver subagent). **Requires Confirmation** at CP0: the exception to the plugin's batch rule ((a) public non-synthetic data; (b) approval delegated to the approver; (c) unverified worker code on compute nodes within approval item 3; (d) the production cluster instead of a disposable environment); if it is not granted, the campaign runs in mode A, inside an allocation the maintainer starts at CP0.
- Q12 — Slurm site parameters and shared paths: D16, **Requires Confirmation**; also which cluster (D2).
- Q10 — Compute budget beyond F1C and P2: **Open, with a default**, not asked at CP0; until the maintainer sets it, D7's rule applies (a WP whose derived need exceeds 1000 external-code runs is escalated, `budget`, and `blocked` unless a signed early answer sets its cap).

## References

#### Repository (read at 0.66.1)

- `docs/dev/cr-propagation/cr-propagation-plan.md`, `campaign-report.md` (§8 known issues), `decisions.md`
- `adapters/cr-propagation/adapter.json`, `skills/hep-statistics/scripts/propagation_fit.py`, `covariance_fit.py`, `build_covariance.py`, `periodicity_scan.py`
- `skills/hep-measurement/scripts/solar_modulation_force_field.py`, `cr_spectrum_powerlaw_fit.py`; `skills/hep-theory/scripts/bartels_rotation.py`, `lepton_energy_losses.py`
- `skills/hep-theory/references/cosmic-ray-propagation.md`, `solar-modulation-models.md`, `cosmic-ray-new-physics.md`; `skills/hep-statistics/references/time-series-inference.md`, `astroparticle-statistics.md`
- `profiles/experiments/ams-02/modules/periods/time-dependent-analysis.md`, `modules/species/antimatter-and-leptons.md`, `nuclei-and-isotopes.md`, `datasets/*.json`
- `profiles/theory/cr-secondary-antiprotons/`, `profiles/theory/heliospheric-modulation/`, `profiles/theory/cr-secondary-ratio/`
- `CHANGELOG.md` 0.43.0–0.45.0 known issues

#### External (consulted 2026-11-13; recheck [V] items with hep-citations when a WP starts)

- AMS Collaboration, *The Alpha Magnetic Spectrometer (AMS) on the International Space Station: Part II — Results from the first seven years*, Phys. Rept. 894 (2021) (the review; AMS profile S01, claims C78, C79, C90, C97)
- AMS Collaboration, *Towards Understanding the Origin of Cosmic-Ray Positrons*, PRL 122, 041102 (2019)
- AMS Collaboration, *Antiprotons and Elementary Particles over a Solar Cycle*, PRL 134, 051002 (2025); per-Bartels-rotation tables: https://ams02.space/de/node/768
- J. Heisig, M. Korsmeier, M. W. Winkler, *Dark matter or correlated errors: Systematics of the AMS-02 antiproton excess*, Phys. Rev. Research 2, 043017 (2020), arXiv:2005.04237 (ancillary files with p̄, p̄/p, p, He and B/C covariances)
- L. Derome et al. 2019, arXiv:1904.08210 (covariance prescription)
- A. C. Cummings et al. 2016, ApJ 831, 18 (Voyager 1 interstellar spectra; N1) [V]
- O. Adriani et al. 2013 (PAMELA antiproton results used as the AMS/PAMELA ratio of Heisig et al. 2020 Setup 1; H1) [V]
- C. Corti et al. 2016; I. Cholis, D. Hooper, T. Linden 2016; M. Kuhlen, P. Mertsch 2019 (modulation models, in the versions read for `solar-modulation-models.md`)

#### Appendix A: amendments to r3 (written by G2)

1. r3 P1's "about √(L/h)" becomes the first-order √(L/(3h)) with bound (1+λ)/5 (A1R, escalation 10).
2. §5.2 "providers never modulate" becomes "by default providers do not modulate; a declared `modulation` block that passed the conformance gate is the exception (K2), exclusive with fit-side modulation".
3. Out of Scope "leptons, antinuclei" becomes "see `cr-flux-fits-plan`".
4. Known issue 2 (`sources.abundances`, injection variable, `_gas` unit) becomes a prerequisite check of N2: the translators refuse or record these.
5. The C1 closed-form provider returns bin-averaged ratios, not r3 P2 bin integrals (verifier advisory): G3 fixes it to ratios of bin integrals (criterion G3-6); declaring `bin_semantics` alone is not enough.

#### Version history

| Version | Date | Change |
|---|---|---|
| r15 | 2026-11-14 | Fixes from round 3 of independent review R2a113559d8 (closed at the round limit by the maintainer's decision; these fixes were not reviewed again): approval item 3 admits F1C's patched USINE, ENV's probe pilot and live tests, builds through `tools/crflux_job.py build`; item 8 defines Gate F's fits by behaviour, checked by the worker itself in mode A; D15's exception is (a)–(d); mode A runs in an allocation the maintainer starts at CP0, parallel through several `local_partition.py` processes; path convention (plugin root, `<toplevel>/.claude/worktrees/`); main-loop step 4 ends requests without a verdict and waits without work; signed early answers that can reopen `unavailable` WPs; `conditional_requires`; allowed failures need trigger evidence; the physics reviewer is dispatched, gates the merge and is checked by WF-3; budget reservations, `--chunks` binding, re-verification after merging the integration HEAD; `common_files` copied from r3; table of contents added |
| r14 | 2026-11-13 | Independent review R2a113559d8 of the execution protocol: completion rules (propagation of `blocked`, `skipped`, `unavailable` to dependants, a deadlock rule, so RC is always reached; early answers reopen a WP); V1 and RC wait for terminal, not merged, prerequisites; critical computed as R2's ancestors; N1 and T1 no longer wait for F1C (provider mode not run there); N2 runs without DRAGON2 (N2-6 only); P2 and R2 need DRAGON2 only after P1's DRAGON2 fallback; env-usine `partial` after a cross-host miss; submission flow (workers freeze, the orchestrator submits, approvers write verdict files), build campaigns, pilots, budget counted in runs, verifier reruns; failed toys counted inside chunks; resumption by completion marker, all states and merge crashes; cycle cap counts state changes; checker field names and `unavailable`; acceptance entries only added; D15 exception asked at CP0, else mode A; DRAGON2 built without r3's diagnostic patch; checkpoints renamed CP0 and CP1 (WP H1 unchanged); P0 and ENV in the stage map; WF-14 (Gate F) and WF-15 (all terminal) |
| r13 | 2026-11-13 | Linux and Slurm execution: D2 is a Linux Slurm cluster (env-slurm), ENV builds USINE and DRAGON2 there and checks them against r3's env-E2 fixtures (ENV-2, ENV-3); D15 compute mode B (agents on the login node, job arrays through `batch_campaign.py`, each submission approved by an independent approver subagent under a fixed policy, which needs the maintainer's recorded exception to the plugin's batch rule; mode A as fallback) and D16 site parameters; §0.13 parallel execution (shared file system, one worktree per WP plus detached run worktrees per campaign, manifests with per-chunk seeds, pilots, merge checks, no compute on the login node, WAITING_JOBS and resumption, approval queue); up to 6 concurrent workers; capabilities `net-code`, `shared-fs`, `compute`, `env-root`; WF-11 to WF-13. No physics, tolerance or acceptance value changed |
| r12 | 2026-11-13 | Final version for autonomous execution: Technical Approach §0 rewritten as a self-contained protocol (CP0 decision record D1–D14, P0 bootstrap, ENV capability probe, dispatch table with waves, capabilities and fallbacks, orchestrator loop and state machine, limits, assignment, verifier and report formats, escalation queue, resumption, RC and CP1); WP P0, ENV, RC and a V1 card added; every WP card given the same field list and its steps split into a list; WF and ENV criteria added and ALL criteria written out; Open Questions mapped to D-items; review-process notes removed. No physics, tolerance or acceptance value changed |
| r1–r11 | 2026-11-13 | Drafting and checks against hep-research 0.66.1 and the AMS ledger; maintainer decisions (Q4: F1 convergence first, F1C and Gate F; Q6: §R targets and tolerances; USINE output-format consent; R2 numbers checked against Heisig et al. 2020); self-reviews; independent review R7d384d906f (three rounds, 67 + 79 + 58 findings, closed 2026-11-13) |

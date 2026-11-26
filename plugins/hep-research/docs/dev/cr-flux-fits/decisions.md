# cr-flux-fits decision record (CP0)

Written by the orchestrator at P0 on 2026-11-22 from the CP0 answers of the maintainer, given in the Claude Code session on 2026-11-22. Every agent acts only on this record (§0.2). The plan is r15 (2026-11-14, checked against 0.66.1); the run starts at `origin/main` 3eda9d2a8 (hep-research 0.70.0). The 0.66.1 → 0.70.0 recheck of the [C] items ("Before starting") is recorded in VALIDATION.md CRFLUX-ACCEPTANCE (no repo-mismatch; no escalation).

| # | Decision | Answer | Date | Basis |
|---|---|---|---|---|
| D1 | Source repo | `/ceph/sharedfs/work/AMS/hsinyichou/cr-flux-fits/hep-research`, a fresh clone of `hchouTW/hep-research` (remote `https://github.com/hchouTW/hep-research`, cloned over SSH); worktrees under its `.claude/worktrees/` | 2026-11-22 | maintainer, CP0 |
| D2 | Execution host | NSTCCore (ASGC/TWGrid), environment label env-slurm; login node `slurm-ui-asiop.twgrid.org`; AlmaLinux 9; Ceph `/ceph/sharedfs`; site modules `gcc/13.1.0`, `root/v6.40.02` (module list probed by ENV) | 2026-11-22 | maintainer confirmed the default, CP0 |
| D3 | Standing grant | As written in the plan §0.2 D3 | 2026-11-22 | default, reviewed at CP0 |
| D4 | Network reads | As written in the plan §0.2 D4 | 2026-11-22 | default, reviewed at CP0 |
| D5 | USINE | V3.5, `https://gitlab.com/dmaurin/USINE.git`, tag `V3.5` (commit fb53006d). Consented: build and patch USINE V3.5 (output format only, no physics change), F1C, 2026-11-13 (maintainer) | 2026-11-13 | maintainer |
| D6 | DRAGON2 | `cosmicrays/DRAGON2-Beta_version` commit cd588707, unpatched, site GCC/GSL/CFITSIO, serial | 2026-11-22 | default, reviewed at CP0 |
| D7 | Compute budget | F1C + F1Cb at most 2600 USINE runs (confirmed by the maintainer at CP0, 2026-11-22); P2 + R2 derived by P2, provisional ceiling 5000; every other external-code WP derives its count, ceiling 1000 | 2026-11-22 | maintainer, CP0 |
| D8 | Tolerances | §R tables and the Acceptance "suggested defaults", frozen; tighten only by new entries | 2026-11-22 | maintainer (§R); default |
| D9 | Base exception | WPs branch from integration HEAD; RC merges latest `main` (never rebase) | 2026-11-22 | default |
| D10 | F1C ends BLOCKED | Default behaviour of the plan; the decision itself open until CP1 | 2026-11-22 | default; open |
| D11 | E2 | Included with DRAGON2 when `env-dragon2` is present, else `unavailable` | 2026-11-22 | default |
| D12 | V1 | Conditional consent as written | 2026-11-22 | default |
| D13 | Notification | As written. The maintainer also said "allow auto continue" (2026-11-22): the run proceeds through every cycle without asking, up to CP1 | 2026-11-22 | default + maintainer |
| D14 | Reviews | As written (R7d384d906f, R2a113559d8; r15's round-3 fixes not reviewed again); physics reviewer for F1C, M1, N1, P1, P2, E1, T2, R1–R4 | 2026-11-22 | default |
| D15 | Compute mode | **Mode B** (job arrays from the login node through `adapters/batch-schedulers/batch_campaign.py`). **Exception granted, items (a)–(d)**: (a) public non-synthetic data allowed; (b) per-submission approval delegated to the submission-approver role under the fixed policy of §0.13; (c) each WP's own committed code may run on compute nodes before a verifier has seen it, within approval item 3's limits; (d) the shared production cluster of D2 is accepted instead of a disposable test environment. The maintainer also said "allow auto submission" (2026-11-22): approved requests are submitted by the orchestrator without asking the maintainer; the approver policy still applies to every request | 2026-11-22 | maintainer (plugin owner), CP0 |
| D16 | Slurm site parameters and shared paths | See below | 2026-11-22 | maintainer accepted the proposal, CP0 |

## D16 values

| Field | Value |
|---|---|
| Login node | `slurm-ui-asiop.twgrid.org` (session runs under tmux) |
| Partition | `edr1-al9_moderate_serial` or `edr2-al9_moderate_serial` (both 2 d max, 192 CPUs per node; edr2 added 2026-11-22 by the maintainer); pilots on `edr1-al9_short_serial` or `edr2-al9_short_serial` (4 h max). Each campaign config names exactly one of them (`batch_config.py` NAME pattern admits no comma list); a large run set may be split into one campaign per partition, each its own request. Approval item 5 checks the partition is one of these |
| Account / QoS | `ams` / `normal` |
| Per-job defaults (pilots) | `time_limit` 01:00:00, `memory_mb` 2000, 1 CPU |
| Per-job maxima | `time_limit` 48:00:00, `memory_mb` 8000 |
| Deadline per campaign | 72 h wall time after submission |
| Compute-node outbound network | probed by ENV (mode B does not need it; clones are made on the login node) |
| `throttle` (whole run) | 500 jobs running at once across both partitions (100 at CP0; 300, then 500 on 2026-11-22 by the maintainer) |
| `limits.max_total_jobs` (whole run) | 20000 |
| `limits.max_core_hours` (whole run) | 50000 |
| Mode A allocation | not applicable (mode B) |
| Repo checkout | `/ceph/sharedfs/work/AMS/hsinyichou/cr-flux-fits/hep-research` |
| `CRFLUX_OUT` | `/ceph/sharedfs/work/AMS/hsinyichou/cr-flux-fits/out` |
| USINE prefix | `/ceph/sharedfs/work/AMS/hsinyichou/cr-flux-fits/sw/usine-V3.5` |
| F1C patched-USINE prefix | `/ceph/sharedfs/work/AMS/hsinyichou/cr-flux-fits/sw/usine-V3.5-f1c` |
| DRAGON2 prefix | `/ceph/sharedfs/work/AMS/hsinyichou/cr-flux-fits/sw/dragon2-cd588707` |
| SSH public key for signed early answers | none given: no early answer can verify, so every open escalation waits for CP1 (§0.6) |

## Addenda after CP0

- 2026-11-22, maintainer: "make high parallel process in this task". Applied within the plan's fixed limits (§0.7): up to 6 concurrent workers, every independent run set chunked as one campaign (§0.13), D16 `throttle` raised to 300, per-WP shares sized to their campaigns; `max_total_jobs`, `max_core_hours`, D7 budgets and per-job maxima unchanged.
- 2026-11-22, maintainer: "add edr2-al9_moderate_serial partition too". D16 partition is now either `edr1-al9_moderate_serial` or `edr2-al9_moderate_serial` (pilots on the matching `_short_serial`); one partition per campaign config; `throttle` 300 stays the whole-run total across both.
- 2026-11-22, maintainer: "raise throttle to 500". D16 `throttle` is now 500 (whole run, both partitions); `max_total_jobs` 20000 and `max_core_hours` 50000 unchanged.
- 2026-11-22 (22:52Z), maintainer, answering escalation 3: "allow installing GSL, CFITSIO and libtool under sw/". Consented: build or install GSL, CFITSIO and libtool into a private prefix under `$BASE/sw/` (as Slurm build jobs, prefix writes only for builds, §0.13 item 4), for ENV's DRAGON2 build, 2026-11-22. Takes effect when ENV is reopened (ENV stays `blocked` on escalation 6).
- 2026-11-22 (22:56Z), maintainer, answering escalation 6: "6: B with links". ENV reopens. `tools/crflux_job.py` gives every USINE chunk its own USINE home under the chunk's campaign output dir: a real `inputs/` directory holding symbolic links to the shared prefix's input files, **excluding every `qi_*.dat`**, so USINE's `qi_*.dat` caches are written as real files in the chunk's own `inputs/`; the shared prefix stays read-only for every non-build job (§0.13 item 4 unchanged). The live-usine and usine-rerun runs start as new campaigns under new names with a fresh rejection count. The approver checks item 4 by confirming the per-chunk home, the `qi_*.dat` exclusion and that no link resolves to a `qi_*.dat` in the prefix. The stray `sw/usine-V3.5/inputs/qi_CST_nofreepars_Rmax20.000kpc_Nr1000.dat` stays as evidence until CP1.
- 2026-11-22 (22:56Z), maintainer, answering escalation 7: "7: yes". Consented: one read-only fetch of the PAMELA antiproton table, Adriani et al., JETP Lett. 96, 621 (2013), DOI 10.1134/S002136401222002X (publisher page, or Pisma ZhETF 96, 693), for H1's PAMELA record only, logged with URL and access date, raw file kept under `$CRFLUX_OUT/h1/raw/` only, 2026-11-22. The new values get an independent 10% check as H1-4.
- 2026-11-22 (22:56Z), maintainer, answering escalation 8: "8: yes". `tests/core/test_evidence_query.py` is added to H1's `files` in workflow.json, for one change only: line 21 `TODAY` to `date(2026, 11, 22)` (the latest verification in the public ledgers, as the test's comment says). The recurrence for later WPs adding newer sources is a CP1 notice.
- 2026-11-26 (~15:10Z), maintainer, answering escalation 21: "open decisions #21 use your suggestion" = option (a). F1C reopens (`blocked` → dispatched, dispatch 2). BIG is refit as the declared variant **BIG-Vc0**: V_c fixed at its bound 0, judged by `boundary_kkt` (the KKT sign of the V_c gradient at the bound plus convergence of the free parameters under F1C's declared whitened rule), as r3 F1 dispatch 2 did for QUAINT-Vc0. F1C-4 is judged for BIG-Vc0, SLIM and QUAINT-Vc0, with the D9 windows of δ and K10 unchanged; the BIG non-convergence record stays as evidence. Budget: BIG-Vc0 uses BIG's remaining per-family cap (367 of 753); F1C+F1Cb total 2600 (1172 used). The WPs ended by propagation from F1C (F1Cb, N2, E2, P2 `skipped`; R1–R4 `unavailable`) return to `pending`.
- 2026-11-26 (~15:10Z), maintainer, answering escalation 24: "open decisions #24 use your suggestion" = option (a). Consented: one read-only fetch of the Korsmeier–Donato–Di Mauro 2018 Supplemental Material tables (Phys. Rev. D 97, 103019, APS host), for P1-1's second benchmarked p̄ cross-section set only, logged with URL and access date, raw files under `$CRFLUX_OUT/p1/raw/` only, 2026-11-26. A new benchmark entry against the authors' tables, its tolerance committed before comparison; the failing Boudaud19.dat benchmark (47fa022a8) is kept unchanged. Sent to the running P1 worker (redispatch 3).
- 2026-11-26 (~15:40Z), maintainer, answering escalation 26 (selection "Export-ignore docs/dev/** (Recommended)"): `/docs/dev/** export-ignore` in the plugin's `.gitattributes`, keeping the developer pages that shipped files link to (`docs/dev/engineering/product-framing.md`, `docs/dev/engineering/web-and-delivery-practices.md`, `docs/dev/example-authoring.md`, `docs/dev/cross-artifact-check/README.md`, `docs/dev/detector-reconstruction/final-report.md`); README size statement updated. Applied by the orchestrator on integration; `tools/check_packaging.py` ok (upload zip 3,729 files, 4,418 entries, 88.3 MB). Work packages pick it up when they merge integration.

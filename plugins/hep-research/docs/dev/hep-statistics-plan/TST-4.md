# TST-4 Combination of p-values

- Spec: Part B §6.3 TST-4 (phase 4, order 4.1; depends on TST-2)
- Branch / FORK: hepstats/tst-4 / bf9f6f7c68d79d196e0c4d833dc76b6482bf5e96 (main after the 0.81.0 release plus PR #483)
- Status: in progress (waiting for the A4 #5 approval of the `hmp_size` preregistration and for the check campaigns)

## Current state check
- Search commands (plugin root, docs/dev excluded): `rg -n -il "fisher'?s? method|stouffer|tippett|harmonic.mean|combine_pvalues|combined p|brown'?s method|wilson"`;
  `rg -n -i "fisher'?s? (method|combin)|stouffer|tippett|harmonic.mean|combine_pvalues|combined p.value|brown'?s method|product of p|landau" --glob '!*.json'`;
  `rg -n -i inference-recipes skills/hep-detector/references/multimessenger-analysis.md`; `grep -n '^#' skills/hep-statistics/references/inference-recipes.md`.
- Existing implementations found:
  - No p-value combination tool. `skills/hep-statistics/references/multiple-testing.md` (TST-2), section "Related checks
    elsewhere": one sentence that combining p-values (Fisher, Stouffer) is not a multiplicity correction.
  - `skills/hep-detector/references/multimessenger-analysis.md:18-26`: the product of p-values is not a p-value;
    Fisher's combined-probability test for independent analyses; link to `inference-recipes.md` "for the general
    combination and look-elsewhere machinery". `inference-recipes.md` has no combination section (headings checked).
  - Shared code reused: `core/stats/multiplicity.py` `adjust(p, "sidak")` and `adjust(p, "bonferroni")` (TST-2, with the
    PR #481 Sidak clamps) give Tippett's 1 - (1 - p_min)^L and L p_min; `multiple_testing.py` `load` (input format,
    positive-semidefinite correlation check without repair), `supports_sidak`, `dependence_evidence` and
    `_no_duplicate_keys` (loaded as a sibling module).
  - Landau distribution: `scipy.stats.landau` (SciPy 1.17.1 here; 1.15 or later), and hep-detector's own
    `frontend_response.py` Landau (not reused: another skill's script). `core/stats/background_families.py` uses
    `scipy.stats.landau` as a background shape (unrelated).
  - `combine_likelihoods.py` (CMB-1): the likelihood-level combination that takes precedence.
  - The many "Wilson" hits are Wilson score intervals (unrelated).
- Differences from the spec's "Current state": none. The dangling link is as described.

## Scope
As specified. Deliverables: `skills/hep-statistics/scripts/combine_pvalues.py` (Fisher, Stouffer with the weighted
form, Tippett; Brown's method and the correlated Stouffer Z under dependence; toy calibration; the harmonic mean
p-value with Wilson's Landau correction), its tool contract, the "Combining p-values" section of
`references/multiple-testing.md`, and the fix of the dangling link (hep-detector reference: a link edit, pre-approved
coordination Q4). No contract schema, vocabulary or version change (a new 1.2.0 tool-contract instance only). No new
`core/stats` module (the script reuses `multiplicity.py`). Added beyond the list: `bonferroni` (L p_min, valid under
any dependence) as the route target when no dependence model is declared.

## Design
Files:
- `skills/hep-statistics/scripts/combine_pvalues.py` (new). Operations = subcommands = tool-contract operations:
  `fisher` (stdlib: chi2 with 2L degrees of freedom, survival function summed in log space), `brown` (NumPy and
  SciPy: E = 2L, Var = 4L + 2 sum_{i<j} C(rho_ij), c = Var/(4L), f = 8L^2/Var; C(rho) = sum_n a_n^2 rho^n, a_n the
  normalized Hermite coefficients of -2 ln p(Z), one-sided p = 1 - Phi(Z) or two-sided 2(1 - Phi(|Z|)), 160 terms by
  Gauss-Legendre quadrature on [-30, 0] and [0, 30]; remainder 4 - sum a_n^2 reported: 5e-13 one-sided, 2.1e-4
  two-sided), `stouffer` (stdlib; Z = sum w z / sqrt(w^T R w); weights positive; zero variance rejected), `tippett`
  and `bonferroni` (stdlib, `multiplicity.adjust`), `hmp` (SciPy: p = landau.sf((y - ln L - 1 + gamma - ln(pi/2)) /
  (pi/2)), y = (1/L) sum 1/p; the location constant 0.87437 is Wilson's 0.874), `toys` (NumPy and SciPy: B in [99,
  1e6] families z ~ N(0, R) by the eigen-factorization of the declared matrix, statistic fisher, stouffer, tippett or
  hmp, p = (1 + #{T_b >= T_obs})/(B + 1), `numpy.random.default_rng(--seed)`). NumPy and SciPy are imported lazily
  (`--help` and the stdlib operations run without them; missing: exit 3). Unweighted HMP only: for unequal weights
  Wilson keeps the location ln L, which is not the generalized-CLT location (-sum w ln w), so a weighted form would be
  an unvalidated claim. Input: the `multiple_testing.py` format plus `weights`; p-values in (0, 1]. Output: status,
  method_requested, method, route, m, dependence, sidedness, statistic, combined_p, combined_z (null when combined_p
  underflows), tests, method details, approximation, assumption_ledger, warnings; strict JSON (non-finite numbers as
  null). Each operation visited along a route evaluates its own declared conditions (its own Context); the ledger is
  the concatenation, the status the worst.
- `contracts/tool_contracts/combine_pvalues.json` (new, 1.2.0, seven operations); `core/stats/applicability_table.json`
  regenerated.
- Docs: `references/multiple-testing.md` (new section 7 "Combining p-values", Contents, sources), section 42 of
  `references/core-stats-commands.md` (Contents entry appended as 42), `references/skill-scripts.md` line,
  `skills/hep-statistics/README.md` (script line; sixty-seven helpers), hep-detector `multimessenger-analysis.md` (link
  re-pointed to `multiple-testing.md#combining-p-values`; the look-elsewhere link to `inference-recipes.md` kept).
- Registries: `MISSING_FILE_ARGS` of `test_cli_robustness.py` (+combine_pvalues.py), `LATER_CONTRACTS` of
  `tests/contracts/test_reconstruction_old_recipes.py` (+combine_pvalues.json, new line), `docs/capability-matrix.md`
  (one Capabilities row at the end, seven Applicability declarations rows at the end), `docs/capability-map.json`
  (TST-4 in the items of `covariance-and-combinations`; .md and routing-contract regenerated), `tools/skill_scripts.json`,
  reference inventory, CHANGELOG Unreleased, VALIDATION.md HEPSTATS-TST-4 (appended).

Applicability conditions (tool contract; ledger items with these names):
- every operation: `p-values-in-unit-interval` (computed, reject, exit 2: p in (0, 1]; a p of 0 from k = 0 toys is
  rejected with the hint (1 + k)/(B + 1)); `likelihood-combination-unavailable` (declared, warn: CMB-1 takes
  precedence; declaring it records result not-checked, action declared).
- `fisher`: `fisher-independence` (route to `brown`, overridable). `brown`: `brown-dependence-model` (independent or
  gaussian; route to `bonferroni`). `stouffer`: `stouffer-one-sided` (route to `fisher`), `stouffer-dependence` (route
  to `bonferroni`). `tippett`: `tippett-dependence` (the Sidak rule of multiple_testing.py; route to `bonferroni`).
  `hmp`: `hmp-independence` (route to `bonferroni`; Goeman et al. 2019), `hmp-number-of-tests` (L >= 10, threshold
  [Proposal], overridable; route to `tippett`). `toys`: `toys-dependence-model` (route to `bonferroni`).
  `bonferroni`: none beyond the two common ones. Route graph acyclic (checked by `tool_contract.py`).
- shared: davies, ensemble-consistency, flip-flopping `applies: false` with reasons.
- `prds` is accepted as input (the format of multiple_testing.py) but gives no combination rule: treated as undeclared.

Test plan (`tests/skills/hep_statistics/test_combine_pvalues.py`, fast tier, about 4 s; toy design fixed in the module
docstring before the first run):
- Oracle: SciPy `combine_pvalues` (fisher, weighted stouffer, tippett) on 100 random families; closed forms; Brown's
  covariance against the Kost-McDermott polynomial (one-sided, within 3e-4), Monte Carlo (400,000 pairs, 5 sigma,
  one- and two-sided) and the identities C(0) = 0, C(1) = 4, two-sided symmetric in rho; Brown = Fisher when
  independent; Landau law against `scipy.stats.levy_stable` (1e-6 relative); corrected HMP tends to HMP for tiny HMP.
- Metamorphic: permutation invariance (all methods), weight scaling (Stouffer), one test repeated L times under full
  correlation returns its p (Stouffer exactly, Brown one- and two-sided).
- Coverage (sizes in toys, seeds 20261216 to 20261218, N = 20000): exact methods under independence (12 comparisons);
  dependence (equicorrelated 0.5, L = 10): negative tests for Fisher and Stouffer without correction, exact correlated
  Stouffer, Brown within 0.2 alpha + z sigma (declared approximation tolerance), Tippett and Bonferroni conservative;
  HMP at L = 100 (fast check only; the acceptance is the study).
- Negative benchmarks: 17 malformed inputs x 3 operations, p outside (0, 1] for all seven operations, zero-variance
  Stouffer, toy options, 21 route cases with each hop a method-switched item, missing declaration (exit 3), missing
  NumPy/SciPy (exit 3), `--help` and fisher without NumPy.
- Ledger: route reaches `result_artifact.py` output and the publication gate summary; `holds` override recorded and
  held by the gate; threshold override of hmp-number-of-tests; p-range override refused; contract equals table.

Study (A9.6, tier: study; preregistration A4 #5, see Open issues): `docs/dev/hep-statistics-plan/studies/TST-4/`
`hmp_size.py` and `hmp_size.prereg.json` (committed in 896265966 before any run on its seeds): corrected HMP size at L
= 10, 100, 1000 and alpha = 0.05, 0.01, 0.001 (R1 rule, tau = 10% relative plus z_{1-0.05/22} sigma), negative
controls uncorrected HMP at alpha 0.05, L = 100 and 1000 (one-sided excess); m = 11; N = 2,100,000 from the alpha =
0.001 comparison with beta = 0.05; seed 202667401 (disjoint: see the preregistration); 7 chunks of 300,000 (login-node
timing on 3,000 toys with seed 1: 1.3 s, so about 75 s per chunk; about 0.15 core-hours in all).

## Verification
- Baseline (Slurm, static-fork job 8455649 at bf9f6f7c6): `run_all_checks --part static`: 31 pass, 0 fail, 2 skip
  (`claude-plugin-validate`, `codex-plugin-load`). batch-privacy-fork (job 8457156): `tests.adapters.test_batch_privacy`
  4 tests OK. units-fork (jobs 8458266 pilot, 8470751 c0001-c0033): 768 modules, 767 OK; the one not OK is
  `skills.hep-computing.assets.event-display.test_page` ("NO TESTS RAN", the same at HEAD).
- Tests (login node, S3 Python 3.13, NumPy 2.4.6, SciPy 1.17.1): `tests.skills.hep_statistics.test_combine_pvalues`
  30 tests OK, 4.1 s. Measured (asserted bounds in the module docstring): dependence toys at alpha 0.05: Fisher
  without correction 0.1787, Stouffer unit variance 0.2398, Stouffer with the correlation 0.0495, Brown 0.0495
  (two-sided 0.0553), Tippett 0.0369, Bonferroni 0.0364; HMP fast check (L = 100, seed 20261218, run after the
  preregistration commit): uncorrected 0.0762 (ratio 1.52), corrected 0.0493.
- Local checks after the docs and registries: `test_core_stats_guide` (after the Contents fix, below),
  `test_reconstruction_old_recipes`, `test_applicability_contracts`, `test_capability_map`, `test_reference_links`,
  `test_shipped_links`, `test_doc_consistency`, `test_skill_resources`, `test_routing_tables`,
  `test_documented_output_claims`, `test_check_layering`, `test_reference_soft_budget`, `test_skill_scripts`,
  `test_python_compat`, `test_check_wiring`, `test_check_instruction_text`: 154 tests, one failure
  (`CommandsContentsNumbering`: I had inserted the Contents entry as 35 after the 2D look-elsewhere entry; the list
  ends at 41, so it is now appended as 42); `test_core_stats_guide` rerun: 15 tests OK.
  `contracts/tool_contract.py` (with the help check), `tools/build_applicability_table.py --check`,
  `tools/capability_map.py --check`, `tools/check_wiring.py --since FORK`, `tools/check_layering.py`,
  `tools/check_routing_static.py`, `tools/measure_entrypoints.py --no-cli`, `tools/reference_inventory.py --check`,
  `tools/insert_interpreter_guard.py --check`, `tools/skill_scripts.py`: pass. `tools/check_naming.py --base
  BASE_COMMIT`: one new finding (`hmp` in a function name, then in a test name), fixed by renaming
  (`harmonic_mean_pvalue`, `landau_location`, `landau_tail`); rerun at 96efe8ed3: pass, no new findings. ruff (`core contracts` and the new
  files) and mypy: clean.
- Readers run once on the login node (lrun) before freezing: `tests.skills.test_cli_robustness`,
  `tests.core.test_applicability_tools`, `tests.skills.hep_statistics.test_multiple_testing`,
  `tests.skills.hep_statistics.test_combine_pvalues`: 100 tests OK, 178 s.
- Targeted modules (approver item 7, brief rule): `$HUB/.hepstats/T2/modlist2.py` copied unchanged to
  `$HUB/.hepstats/TST-4/` (byte-identical to DOM-2's copy), run FORK..96efe8ed3 with an empty extra list, an empty
  earlier list and the fixed list `$HUB/.hepstats/T2/fixed.list`: 770 modules (`modlist2.tsv`: class1 47, class2 673
  (it includes every module whose closure reaches the regenerated `core/stats/applicability_table.json` through
  `applicability.py`, e.g. `tests.core.test_intervals_studies`, and the readers of `multiple_testing.py`,
  `tool_contract.py` and the docs), class3 glob 33, iterates-skills 4, fixed 4, help-runner 9).
  `tests.adapters.test_batch_privacy` (about 600 s) runs alone as the batch-privacy campaigns; the units lists hold the
  other 769 (HEAD) and 768 (FORK: without the new `test_combine_pvalues`). Chunking `order_max.py` (DOM-2's) with
  the per-module maximum table `tmax.json` (copied from DOM-2): 34 chunks of 23, at most one module above 300 s per
  chunk, worst estimated chunk 1435 s, total about 48,300 s per side.
  Excluded (`modlist2.excluded.tsv`, 177): 68 test modules of registered profiles (covered by the static campaigns'
  profile-tests checks, ruling 2026-12-07) and 109 "no edge". The no-edge set equals DOM-2's no-edge set except
  `test_build_covariance` and `test_time_series_covariance`, which DOM-2 listed only because it changed
  `time-series-inference.md`; traced by hand: they run `build_covariance.py` and `validate_covariance.py`
  (imports: `core.trace`, `core.stats._linalg`; `sys.path.insert` only of their own folders) and read
  `time-series-inference.md`, none of them changed or reaching a changed file.
- Full checks (Slurm, static-head job 8456409 at 96efe8ed3): 31 pass, 0 fail, 2 skip, the same skips; per-check
  status and counts identical to static-fork (no check differs). batch-privacy-head (job 8457753): 4 tests OK, as at
  FORK. units-head (jobs 8458843 pilot, 8472454 c0001-c0033): 769 modules, 767 OK. Per-module comparison over all
  34 chunks of both sides (unittest status line and test count): the only module present on one side is the new
  `tests.skills.hep_statistics.test_combine_pvalues` (HEAD, 30 tests OK); the only status difference is
  `tests.skills.hep_statistics.test_cli_input_fuzz_scripts_a` (FORK OK, HEAD FAILED (failures=3)): a real
  regression of this package. The fuzz fills a required `--statistic` with the shared value `mean`, which is not a
  choice of `combine_pvalues.py toys` (fisher, stouffer, tippett, hmp), so argparse exits 2 without JSON (cases
  json_list, empty_object, nan_inside). Fix: `FILL_BY_SCRIPT["combine_pvalues.py"] = {"--statistic": "fisher"}` in
  `tests/skills/hep_statistics/test_cli_input_fuzz.py`, as for `two_sample.py` and `robust_fit.py` (no check relaxed;
  the script now receives the malformed inputs and must refuse them with JSON). Rerun on the login node (lrun):
  `test_cli_input_fuzz_scripts_a` and `test_cli_input_fuzz` (the latter includes the every-script coverage test):
  8 tests OK, 321 s. `test_reconstruction_old_recipes` at HEAD: 4 tests OK (as at FORK). The known flakes
  `tests.core.test_constant_literals` and `test_executor_b2` passed on both sides (no difference to explain). Every
  other module has the same status and test count on both sides.
  Collection checks: content scan of every record and output (NUL bytes, `Failed to find font`, bad JSON, empty test
  logs): clean (only the empty `stderr.log` of the static runs, which is their normal state). Every chunk ran on
  hpa-wn19; `sinfo -R` at 2026-12-16 23:18Z lists wn05, wn17 and wn10 (17:14Z) drained, wn19 not, and `sacctmgr show
  event` has no wn19 event since 12-16 00:00, so no chunk is suspect under the 2-h rule.
  Full chunks (collected 2026-12-17): content scan of all 72 chunk records and outputs clean (same scan). Hosts:
  hpa-wn19, and hpa-wn18 for units-fork c0015 and units-head c0028, c0029. `sinfo -R` and `sacctmgr show event`
  (since 12-16 18:00) at 01:06Z: wn05, wn10, wn17 drained (ceph_write_problem), no event on wn18 or wn19. The last
  chunk ended about 00:42Z (hmp-size), so the 2-h window of the last chunks closes at about 02:42Z on 2026-12-17;
  rechecked at 01:47Z: unchanged (no wn18 or wn19 drain); the window is still open until about 02:42Z, so a
  final `sinfo -R` / `sacctmgr show event` look after that time is left to the orchestrator.
- After the verdict (2026-12-17, login node, lrun): `tools/reference_inventory.py` regenerated (multiple-testing.md
  changed); `test_reference_inventory`, `test_reference_soft_budget`, `test_doc_consistency`, `test_core_stats_guide`,
  `test_capability_map`, `test_reference_links`: 55 tests OK; `reference_inventory.py --check`, `capability_map.py
  --check`: pass; ruff (`core contracts` and the fuzz module): clean. CHANGELOG and VALIDATION: additions only
  against FORK; the study files are unchanged since 896265966.
- Study `hmp_size` (preregistration sha256 90ac5233b22c5cc2..., byte-identical in the run worktree; script sha256
  9406af5295660f92... equal in the run worktree and on the branch): 7 chunks merged (complete, 7 of 7), 2,100,000
  toys at each L, `no_estimate` 0 at each L (2026-12-14 denominator ruling (a): every toy counted, none refused).
  `hmp_size.py verdict --prereg ... --merged hmp-size.merged.json` on the login node: **pass**, m = 11, z = 2.8376
  (two-sided), 2.6086 (one-sided). Corrected HMP rate/alpha at alpha = 0.05, 0.01, 0.001: L = 10: 0.971, 0.985,
  0.979; L = 100: 0.989, 0.987, 0.997; L = 1000: 1.000, 1.006, 0.987 (all within the bounds 5.43e-3, 1.19e-3,
  1.62e-4 absolute; largest |rate - alpha| 1.47e-3 at L = 10, alpha 0.05). Negative controls (uncorrected, alpha
  0.05): L = 100 0.0761 (ratio 1.52), L = 1000 0.0914 (ratio 1.83), both above alpha + 3.9e-4: met. Every row in
  VALIDATION HEPSTATS-TST-4-STUDY. Recorded rule applied: pass, so the claim covers L = 10, 100, 1000 and the default
  threshold of `hmp-number-of-tests` stays 10; the capability row stays "tested" (the study removes "pending"; no
  higher grade is claimed). Verdict output: `$HUB/.hepstats/TST-4/hmp-size.verdict.json`.
  Study pilot hmp-size c0000 (job 8459412, 22 s, 18 MB): failed and run counts only, as the 12-10 rule requires:
  300,000 toys at each of L = 10, 100, 1000, `no_estimate` 0 at each; no rate was read.

## Independent review
Step 8 (fresh-context reviewer, 2026-12-17; findings saved by the orchestrator at
`$HUB/.hepstats/tmp/review-tst4/findings.md`): 1 blocking, 3 should-fix, 9 notes; code and study correct, every
recomputed number matches. Step 9 dispositions:
1. Blocking, citation condition: decided by the user (progress note 2026-12-17): metadata-level verification
   accepted for Fisher 1932, Stouffer et al. 1949, Tippett 1931, Brown 1975, Kost and McDermott 2002 (their
   text-level `[Unverified]` marks stay; recorded in the claim ledger as `user_decision`); the user supplies Wilson's
   correction and Goeman et al. 2019 in `$HUB/.hepstats/tmp/TST-4/sources/user-supplied/` (not fetched). Fixed the
   minor gap: inline `[Unverified]` markers on the table rows citing Fisher, Brown, Stouffer and Tippett. Later
   (bcbea4074): the user accepted S04 and S05 at metadata level too; the texts will not come; item closed.
2. Should-fix, "checked against levy_stable": fixed. The reference and claim C11 now say the `levy_stable` test checks
   the parametrization at the tool's location; new oracle `Oracle.test_tail_equals_wilsons_printed_density`
   integrates Wilson's printed density (location ln L + 0.874, scale pi/2; L = 10, 1000; y = 20, 100, 1000; 1e-3
   relative asserted, below 1e-4 observed; about 1 s). VALIDATION: correction appended (HEPSTATS-TST-4-STEP9), the
   old row unchanged.
3. Should-fix, step-10 scope: HEAD-side campaigns prepared at the final HEAD (Batch runs, step 10).
4. Should-fix, dense identity: fixed. `_correlation` returns None for independent input; `stouffer` uses w^T w,
   `brown` has no covariance terms, `toys` draws N(0, I) directly. New test `Scaling` (L = 20000: stouffer, fisher,
   brown, toys each about 0.2 s; stouffer equals sum z / sqrt(L)); `Oracle.test_brown_equals_fisher_when_independent`
   also checks the None path.
Step-9 checks (login node, lrun): `test_combine_pvalues` 34 tests OK (about 8 s), and together with
   `test_cli_input_fuzz_scripts_a`, `test_cli_robustness`, `test_applicability_tools`, `test_applicability_contracts`,
   `test_reconstruction_old_recipes`, `test_reference_inventory`, `test_reference_soft_budget`, `test_doc_consistency`,
   `test_core_stats_guide`, `test_capability_map`, `test_reference_links`: OK; `build_applicability_table.py --check`,
   `tool_contract.py`, `reference_inventory.py --check` (inventory regenerated), `capability_map.py --check`,
   `check_wiring.py --since bf9f6f7c6`, `check_naming.py --base bf9f6f7c6` (no new findings), the claim ledger, ruff
   and mypy: pass. The study `hmp_size` does not rerun: step 9 changed `_correlation`, `stouffer`, `brown`, `toys`
   and the `hmp-independence` reason text, none of them on the study's path (`harmonic_mean_pvalue`,
   `landau_tail`, `landau_location` and the constants are unchanged).
5-7, 12, 13. Notes confirming correctness, the verdict, the numerics, the docs and scope: no action.
8. Note, toys tests: added `Toys.test_toys_agree_with_brown_under_dependence` (one- and two-sided, 6 statistics,
   equicorrelated 0.6, 19999 toys) and `Toys.test_two_sided_toys` (independent two-sided Fisher toys against the
   exact p).
9. Note, Brown validated only at rho = 0.5, L = 10, alpha = 0.05: recorded as an open issue (Open issues).
10. Note, toys with stouffer and two-sided p-values: documented (help text, reference, an output note); the
    operation keeps the request because the toy calibration is valid; tested in `test_two_sided_toys`.
11. Note, Wilson's robustness claim: the reference and the `hmp-independence` reason quote Wilson's "is robust to
    positive dependency between the p-values" (Discussion, PMC6347718) and label the Bonferroni routing as this
    tool's choice.

## Step 0 default tools

## Test timings and optional modules
- `tests.skills.hep_statistics.test_combine_pvalues`: 4.1 s (login node). Needs NumPy and SciPy for most classes
  (skips cleanly without them); no pyhf or ROOT.

## Deferred metamorphic tests
None (T1 is integrated; the module has its own metamorphic tests).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| TST-4-static-fork-2 | full | bf9f6f7c6 | static-fork (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config a26641e4f700, bundle 140f9450a528; cap 48 core-hours | submitted | 8455649 | done, exit 0 (hpa-wn19, 424 s, 2522 MB) | about 0.9 | complete 1/1 | baseline: 31 pass, 2 skip |
| TST-4-static-head-8 | full | 96efe8ed3 | static-head (same); config 31c115dee062, bundle 952e0fe40027; cap 48 | submitted | 8456409 | done, exit 0 (hpa-wn19, 437 s, 2306 MB) | about 1.0 | complete 1/1 | identical to static-fork |
| TST-4-batch-privacy-fork-4 | pilot (single chunk, own pilot) | bf9f6f7c6 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); config 83bc183865e2, bundle 4cd79dda7350; cap 3 | submitted | 8457156 | done, exit 0 (hpa-wn19, 201 s, 384 MB) | 0.06 | complete 1/1 | 4 tests OK |
| TST-4-batch-privacy-head-10 | pilot (single chunk, own pilot) | 96efe8ed3 | batch-privacy-head (same); config 0fd02e0c1f6a, bundle c7f717c7576b; cap 3 | submitted | 8457753 | done, exit 0 (hpa-wn19, 216 s, 386 MB) | 0.06 | complete 1/1 | 4 tests OK, as FORK |
| TST-4-units-fork-6 | pilot (c0000 of 34) | bf9f6f7c6 | units-fork (768 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1435 s; 1 CPU, 2000 MB, 1 h); config a2412503bb5e, bundle 4324e42c7b26; cap 69 | submitted | 8458266 | c0000 done, exit 0 (hpa-wn19, 267 s, 134 MB) | 0.07 | pilot only | 23/23 modules OK |
| TST-4-units-head-12 | pilot (c0000 of 34) | 96efe8ed3 | units-head (769 modules, same chunking); config 0af9bcd71d95, bundle 69f38c365ee1; cap 69 | submitted | 8458843 | c0000 done, exit 0 (hpa-wn19, 299 s, 136 MB) | 0.08 | pilot only | 23/23 modules OK |
| TST-4-hmp-size-14 | pilot (c0000 of 7; needs the preregistration approved first, A4 #5) | 96efe8ed3 | hmp-size (study hmp_size, 2,100,000 items, 7 chunks of 300,000 (about 75 s each), seed 202667401, 1 CPU, 2000 MB, 1 h, throttle 7); config 3a745fe4fefb, bundle d487539acba5; cap 15 | submitted (prereg approved 2026-12-16, option (a)) | 8459412 | c0000 done, exit 0 (hpa-wn19, 22 s, 18 MB) | 0.01 | pilot only | ran cleanly: 3 x 300,000 toys, 0 no_estimate; no outcome read |
| TST-4-units-fork-16 | full (c0001-c0033) | bf9f6f7c6 | units-fork, 1 CPU, 2000 MB, 1:30:00 (worst estimated chunk 1435 s, about 3000 s with the 2.1x node factor; DOM-2 and DOM-6 used 1:30:00), throttle 12; config 2e8850d4f268, bundle 4324e42c7b26; cap 104 | submitted | 8470751 | 33 done, exit 0 (hpa-wn19, c0015 hpa-wn18; longest chunk 472 s, 1105 MB) | 2.04 (with the pilot) | complete 34/34 | 767/768 OK; event-display test_page no tests (both sides) |
| TST-4-units-head-18 | full (c0001-c0033) | 96efe8ed3 | units-head (same resources); config 471323fe0c7e, bundle 69f38c365ee1; cap 104 | submitted | 8472454 | 33 done, exit 0 (hpa-wn19, c0028 and c0029 hpa-wn18; longest 482 s, 638 MB) | 2.09 (with the pilot) | complete 34/34 | 767/769 OK: test_page as FORK, test_cli_input_fuzz_scripts_a failed (fixed, rerun OK) |
| TST-4-hmp-size-20 | full (c0001-c0006) | 96efe8ed3 | hmp-size, 1 CPU, 1000 MB, 0:10:00 (pilot 22 s; 2.1x node factor gives 46 s, the limit leaves 13x headroom; memory: the chunk holds three arrays of 300,000 floats (7 MB) plus Python, NumPy and SciPy, about 150 MB, the 18 MB sacct sample misses short peaks, so 1000 MB), throttle 7; config 9fda5f30ed0f, bundle d487539acba5; cap 3 | submitted | 8473843 | 6 done, exit 0 (hpa-wn19, at most 23 s, 21 MB) | 0.03 (with the pilot) | complete 7/7 | pass (VALIDATION HEPSTATS-TST-4-STUDY) |
| TST-4-static-head-final-22 | full (step 10) | c89b2fafd | static-head-final (check, static layout; 8 CPU, 16000 MB, 2 h); config 04f9cee03018, bundle 58a45383bfb2; cap 48 | submitted | 8487679 | done, exit 0 (hpa-wn05, 505 s, 2382 MB) | about 1.1 | complete 1/1 | 31 pass, 2 skip; every check identical to static-fork |
| TST-4-batch-privacy-head-final-24 | pilot (single chunk, own pilot; step 10) | c89b2fafd | batch-privacy-head-final (1 CPU, 2000 MB, 1 h); config 2d35dfd8e994, bundle 09103a528381; cap 3 | submitted | 8488677 | done, exit 0 (hpa-wn19, 257 s, 377 MB) | 0.07 | complete 1/1 | 4 tests OK, as FORK |
| TST-4-units-head-final-26 | pilot (c0000 of 34; step 10) | c89b2fafd | units-head-final (the same 769-module list and order as units-head, 34 chunks of 23, throttle 12; 1 CPU, 2000 MB, 1 h); config c645fb06092f, bundle 95a98d08eea3; cap 69 | submitted | 8487378 | c0000 done, exit 0 (hpa-wn19, 459 s, 150 MB) | 0.13 | pilot only | 23/23 OK; status and test count equal to units-fork for each |
| TST-4-units-head-final-28 | full (c0001-c0033; step 10; the last request of the campaign) | c89b2fafd | units-head-final, 1 CPU, 2000 MB, 1:30:00 (sizing rule: worst chunk 1559 s x 2.1 = 3273 s), throttle 12, 8-node exclusion; config 43df091188cf, bundle 95a98d08eea3 unchanged; cap 104 | submitted | 8495235 | 33 done, exit 0 (hpa-wn05 27, hpa-wn18 4, hpa-wn22 2; longest chunk 526 s, 549 MB) | 2.34 | complete 34/34 with the pilot | 768/769 OK; only test_page (no tests, as FORK) |

- Every request carries the 8-node exclusion of `add_exclude_wn11.sh` (wn06-09, wn23, wn24, wn10, wn11). Superseded
  before submission: the plain block-5 requests TST-4-static-fork-1, -batch-privacy-fork-3, -units-fork-5,
  -static-head-7, -batch-privacy-head-9, -units-head-11, -hmp-size-13.
- Full requests (2026-12-16 23:2xZ, after the pilots and the coordinator's note) carry the same 8-node exclusion;
  superseded before submission: the plain block-5 requests TST-4-units-fork-15, -units-head-17, -hmp-size-19.
  Campaign evidence compared and ready to close: static-fork, static-head, batch-privacy-fork, batch-privacy-head.
- Step 10 (2026-12-17 04:0xZ, `sinfo -R`: no hpa node drained; wn05 and wn17 back in service and not excluded,
  ruling cfd1c5ea8): HEAD-side campaigns at the final HEAD c89b2fafd, because 9021d51c9 and c89b2fafd changed
  `combine_pvalues.py`, its contract and the regenerated `core/stats/applicability_table.json` (read by every
  `applicability.py` importer) after 96efe8ed3. Pilots and the full-from-start check campaign only; no full units
  request before its pilot ends. No new test module (the new tests are in `test_combine_pvalues`), so the list and
  chunking are units-head's. The FORK side and the study do not rerun (the study's code path is unchanged, Independent
  review). Superseded plain block-5 requests: TST-4-static-head-final-21, -batch-privacy-head-final-23,
  -units-head-final-25. Later full units request (c0001-c0033): 1:00:00 suffices, because the longest units-head
  chunk took 482 s, about 1000 s at the 2.1x node factor (the fuzz modules' 181 s and 132 s included); 1:30:00 only if
  the pilot shows otherwise.
- Step-10 collection (2026-12-17 09:36Z): content scan of the three campaigns clean (NUL, `Failed to find font`, bad
  JSON, empty logs); `sinfo -R` lists no hpa node; `sacctmgr show event` since 03:00Z shows only the old wn05 drain
  (ended 2026-12-17 03:10:59Z, before the static job ran 04:57-05:06Z; wn05 back in service, ruling cfd1c5ea8). static-head-final against static-fork: same counts,
  no check differs. batch-privacy-head-final: 4 tests OK, as at FORK. units-head-final pilot c0000: each of its 23
  modules has the status and test count of units-fork.
- Units full request sizing (brief rule 2026-12-17): per-module time = max(tmax.json, every measured "Ran ... in"
  time in units-fork, units-head and the units-head-final pilot, 181 s and 132 s for the two fuzz modules), summed
  per chunk of the units-head order: worst chunk c0016 1559 s, times 2.1 = 3273 s, within 1.2x of 1:00:00, so
  1:30:00 (next: c0017 1498 s, c0009/c0010/c0013 1430 s). The pilot chunk c0000 took 459 s against 1380 s estimated.
  Superseded before submission: the plain block-5 request TST-4-units-head-final-27.
  Ready to close: static-head-final, batch-privacy-head-final (compared).
- Step-10 units collection (2026-12-17 13:01Z): units-head-final merged complete (34 of 34: pilot c0000 of request
  -26 and c0001-c0033 of request -28), 769 modules, 768 OK. Scan of every record and output: no NUL bytes, no
  `Failed to find font`, every test log has its "Ran" line, `runner_error` null in every chunk's meta. Per-module
  comparison with units-fork (status line and test count): the only module on one side is the HEAD-only
  `test_combine_pvalues` (34 tests OK); no status or count differs; the one module not OK,
  `skills.hep-computing.assets.event-display.test_page` ("NO TESTS RAN"), is the same at FORK. None of the known
  items occurred (test_constant_literals race, t04 deadline, test_g4sim_digi_fuzz seed failure): nothing to
  attribute. `test_cli_input_fuzz_scripts_a` 3 OK, `test_reconstruction_old_recipes` 4 OK,
  `test_coupled_backgrounds_m4` 5 OK. Nodes and 2-h windows (last chunk end + 2 h): hpa-wn05 10:06Z -> 12:06Z,
  hpa-wn22 10:04Z -> 12:04Z, hpa-wn18 09:58Z -> 11:58Z, hpa-wn19 (pilot) 04:43Z -> 06:43Z; at 13:01Z every
  window is closed, `sinfo -R` lists no hpa node and `sacctmgr show event` since 05:00Z has no event on these
  nodes: no chunk is suspect. units-head-final can be closed.
- After the final campaign HEAD c89b2fafd only documentation changed: the record, `resume.json` (outside the repo),
  the claim ledger (`user_decision` fields), one Sources sentence of `multiple-testing.md` (the list of sources
  accepted at metadata level) and the regenerated reference inventory. Checked on the login node (lrun):
  `reference_inventory.py --check`, claim ledger (`core/evidence/ledger.py --strict`), `check_naming.py --base
  bf9f6f7c6` (no new findings): pass; `test_combine_pvalues`, `test_reference_inventory`, `test_doc_consistency`,
  `test_reference_links`, `test_core_stats_guide`: 67 tests OK.
- HEAD for every HEAD-side campaign is 96efe8ed3 (code, tests, docs, inventory, CHANGELOG, VALIDATION); later commits
  change only this record. The study's run worktree holds the preregistration byte-identical to commit 896265966.
- Nodes: `sinfo -R` 2026-12-16 shows hpa-wn05, -wn10 and -wn17 drained (ceph_write_problem); wn10 is excluded, wn05
  and wn17 are unschedulable.
- Expected use: static about 1 core-hour each, units about 13.4 core-hours each side, batch-privacy about 0.2 each,
  study about 0.15: about 29 core-hours in all, within the 2000 per package. Resume file:
  `$HUB/.hepstats/jobs/TST-4/resume.json`.

## Open issues
- A4 #5 (preregistration, never pre-approvable): approve `docs/dev/hep-statistics-plan/studies/TST-4/hmp_size.prereg.json`
  (commit 896265966) before its pilot. Question: run the preregistered size study of the corrected harmonic mean
  p-value as written? Options: (a) approve as written (N = 2,100,000, tau = 10% relative, L = 10/100/1000, alpha =
  0.05/0.01/0.001, negative controls at alpha 0.05 and L = 100/1000, seed 202667401, the recorded rule including the
  threshold change to L >= 100 if only L = 10 fails); (b) approve with a different tolerance or grid (a new study file);
  (c) do not run it: the fast-tier checks stay and the capability row keeps "size study pending". Recommendation: (a).
  Disclosure: before the preregistration I simulated the tail of the mean of 1/U at L = 200 and 1000 (seeds 12345 and
  999, not toy_seed) to pin scipy.stats.landau's parametrization (listed in the preregistration's disclosure field);
  after the commit, the fast-tier test computed the L = 100, alpha = 0.05 rates with seed 20261218 (above).
- Citations in the new reference section (Fisher 1932, Stouffer et al. 1949, Tippett 1931, Brown 1975, Kost and
  McDermott 2002, Wilson 2019, Goeman et al. 2019) are given from my knowledge, not verified against the sources in
  this package; the step-8 reviewer or a hep-citations pass should check them. Step-8 condition (coordinator,
  2026-12-16): they must be verified before merge; left for step 8/9.
- A4 #5 answered: the orchestrator approved `hmp_size.prereg.json` on 2026-12-16 under the user's standing rule as
  option (a) (progress Notes 18037a0ba, sha256 90ac5233...); the file is unchanged.
- Merge note: DOM-2, DOM-6, TST-4, DOM-1, MOD-8 and DOM-3 all add a `core-stats-commands.md` section 42 and change the
  README counts; the final numbers are set at merge.
- Brown's approximation is validated only at rho = 0.5, L = 10, alpha = 0.05 (size toys) plus the new toys
  comparison at rho = 0.6, L = 6; its far tail and negative or near-singular correlations are not tested (step-8
  note 9). Not a blocker: Brown is documented as an approximation; a study would be a later package.
- Citation condition closed (user, progress note bcbea4074, 2026-12-17: "accept metadata-level check and merge
  TST-4"): Wilson's correction (S04) and Goeman et al. 2019 (S05) are accepted at metadata level like the five older
  sources; the user-supplied texts will not come; text-level `[Unverified]` marks stay. Recorded as `user_decision` in
  sources.json (S04, S05) and claims.json (C08, C10; C06, C07, C09 for the correction's unassessed effect).
- All campaigns (static-fork, static-head, batch-privacy-fork, batch-privacy-head, units-fork, units-head, hmp-size)
  are compared and can be closed in the ledger.
- A4 #10 (network use) for the citation condition: no source of the seven added citations exists in the repository
  (searched `git grep` at FORK for the journal references, titles and author names; the hep-citations literature
  library holds none of them), and INSPIRE does not index these statistics journals, so verification needs
  downloads. Exactly what: (1) Crossref metadata (`api.crossref.org/works/<doi>`, or a bibliographic query when a DOI
  does not match) for Brown, Biometrics 31 (1975) 987 (expected DOI 10.2307/2529826); Kost and McDermott, Stat.
  Probab. Lett. 60 (2002) 183 (10.1016/S0167-7152(02)00310-3); Wilson, PNAS 116 (2019) 1195
  (10.1073/pnas.1814092116); Goeman, Rosenblatt and Nichols, PNAS 116 (2019) 23382 (10.1073/pnas.1902157116),
  plus the Crossref "updates" of each for corrections or errata; (2) the full texts needed for claim support: Wilson
  2019 (open access: the Landau location ln L + 0.874, scale pi/2, and the stated range of validity) and Goeman et
  al. 2019 (the dependence caveat), Kost and McDermott 2002 (the coefficients 3.263, 0.710, 0.027) and Brown 1975 (the
  scaled chi-square c chi2_f, c = Var/(2 E), f = 2 E^2/Var), the last two only if a licensed copy is reachable;
  (3) library catalog records (Open Library or WorldCat) for the books Fisher, Statistical Methods for Research
  Workers, 4th ed., Oliver and Boyd 1932 (and the scan of section 21.1, archive.org), Stouffer et al., The American
  Soldier vol. 1, Princeton University Press 1949, and Tippett, The Methods of Statistics, Williams and Norgate 1931.
  Options: (a) allow these fetches through the hep-citations route at step 8/9 and record each source (claim ledger);
  (b) the user supplies the sources (PDF or catalog records) into the repository or a local path; (c) keep the
  citations and mark them unverified in the reference (`[Unverified]`), which does not meet the approval condition.
  Recommendation: (a). Not fetched.
- A4 #10 answered (user, option (a), progress e57228e5a): fetched only the listed items on 2026-12-17 through the
  hep-citations route (Crossref works and `updates` filter, PMC id converter and E-utilities full text, Open Library,
  archive.org metadata), generic client name, downloads under `$HUB/.hepstats/tmp/TST-4/sources/` (one folder each,
  read as text with `python3 -I`). Claim ledger: `docs/dev/hep-statistics-plan/citations/TST-4/sources.json` and
  `claims.json` (8 sources, 11 claims; `core/evidence/ledger.py`: pass). Not used: the PNAS PDFs (HTTP 403 bot
  challenge), the PMC PDFs (proof-of-work challenge), the Europe PMC render (403), the archive.org Fisher text
  (lending-only, 403); Europe PMC search answered 503. Per citation:
  - Wilson 2019 (doi:10.1073/pnas.1814092116, full text PMC6347718, CC BY): supported: Eq. 4, location log L + 0.874,
    scale pi/2, "becomes exact as the number of p-values L increases"; the uncorrected HMP "is in fact
    anticonservative". Partially supported: "derived for independent p-values" (Eq. 2: equal weights, i.i.d.; Wilson
    says simulations show the assumptions can be relaxed): sentence rewritten to say both. A correction exists
    (doi:10.1073/pnas.1914128116, PNAS 116 (2019) 21948), text unreachable: added to Sources, `[Unverified]`, effect
    on the claims unassessed. The constant 0.874367 is not in Wilson's main text (0.874 only; SI not reached): the
    reference now says the tool's value agrees to three decimals (step 9 corrected the rest of this sentence: the
    `levy_stable` test checks the parametrization at the tool's own location, not the constant; see Independent
    review, item 2).
  - Goeman et al. 2019: the planned DOI 10.1073/pnas.1902157116 was wrong (it is Wilson's "Reply to Held"); correct
    doi:10.1073/pnas.1909339116, PNAS 116 (2019) 23382-23383, title "... Strong versus weak control, and the
    assumption of independence". Text unreachable: the caveat is now attributed at title level with `[Unverified]`;
    the `hmp-independence` reason in the contract (and the regenerated applicability table) cites Wilson Eq. 2-4
    instead of Goeman et al.
  - Brown 1975 (doi:10.2307/2529826, Biometrics 31(4) 987): metadata verified; title "A method for combining
    non-independent, one-sided tests of significance": the table now says Brown is for one-sided tests and the
    two-sided covariance is the tool's extension; c and f not checked against the text (JSTOR, not open):
    `[Unverified]`.
  - Kost and McDermott 2002 (doi:10.1016/S0167-7152(02)00310-3, Stat. Probab. Lett. 60(2) 183-190): metadata
    verified; the coefficients 3.263, 0.710, 0.027 not checked against the paper (Elsevier, not open):
    `[Unverified]`; they agree with the tool's own series within 3e-4 (consistency only).
  - Fisher 1932: catalog verified (Open Library OL17638309M, "Fourth ed. revised and enlarged", Oliver and Boyd,
    Edinburgh); section 21.1 not read (archive.org lending-only): `[Unverified]`.
  - Stouffer et al. 1949: catalog verified (Open Library, The American Soldier Volume I, Princeton University Press,
    five authors, now listed); text `[Unverified]`.
  - Tippett 1931: catalog verified (Williams and Norgate, London, 1931); text `[Unverified]`.
  No Crossref notice for Brown, Kost-McDermott, Goeman. Remaining for step 8/9: the `[Unverified]` items (texts not
  openly reachable); the reviewer decides whether they meet the approval condition or need user-supplied copies.
- Test-only change after the campaign HEAD 96efe8ed3: the one-entry `FILL_BY_SCRIPT` addition in the shared
  `tests/skills/hep_statistics/test_cli_input_fuzz.py` (d44bd4977) is checked by the login-node rerun only (8 tests
  OK); the step-8 reviewer judges whether a batch rerun is needed.
- Checks after the citation edits (login node, lrun): reference inventory regenerated; `build_applicability_table.py
  --check` (table regenerated for the changed reason), `contracts/tool_contract.py combine_pvalues.json`,
  `reference_inventory.py --check`, `check_naming.py --base bf9f6f7c6` (0 new findings): pass;
  `test_reference_inventory`, `test_reference_soft_budget`, `test_doc_consistency`, `test_core_stats_guide`,
  `test_capability_map`, `test_reference_links`, `test_combine_pvalues`, `test_applicability_contracts`: 106 tests
  OK; claim ledger `core/evidence/ledger.py`: pass.
- The location constant: the tool uses 1 - Euler gamma + ln(pi/2) = 0.874367 (the generalized-CLT location); Wilson's
  harmonicmeanp uses the rounded 0.874 (difference in p below 1e-4 relative at the levels used).

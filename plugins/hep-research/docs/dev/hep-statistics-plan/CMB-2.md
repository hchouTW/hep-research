# CMB-2 Unfolding coverage gate

- Spec: Part B §6.7 CMB-2 (phase 3; depends on S10 outer-coverage, R6b applicability, R8 extension points)
- Branch / FORK: hepstats/cmb-2 / 28999792dc5df4f97b38dd55b1db6009009a9dab
- Status: waiting for jobs (code and prereg commit 37f884249; review r1 ACCEPT-CONDITIONAL, C1 done in 6686eb265; study
  gate_family passed, grade tested; static, targeted-modules and readers-final3 campaigns below)

## Current state check
- Search commands (plugin root, docs/dev excluded): `git grep -n -i -l 'outer.coverage\|bias.corrected\|undersmooth'`;
  `git grep -n 'add_parser(' core/stats/unfolding_diagnostics.py`; `ls examples | grep -i unfold`;
  `grep -n coverage-report core/stats/extension_points.py`.
- Existing implementations found:
  - `core/stats/unfolding_diagnostics.py outer-coverage` (S10): outer-toy bias and marginal/simultaneous coverage of
    Tikhonov/TSVD with the regularization chosen per toy (GCV, LOO-CV, L-curve corner), response MC statistics and
    efficiency redraws, at ONE truth; no pass/fail rule, no toy-count rule, no joint Delta chi^2 rule choice, no
    bias-corrected interval, no undersmoothing.
  - `examples/unfolding-coverage/` (10-bin problem used by S10's example).
  - `core/stats/extension_points.py`: point `regularization` with the obligation `coverage-report` (fulfilled today by
    the outer-coverage report; "CMB-2's coverage gate replaces it once available" in extension-points.md).
  - `references/unfolding.md` "Regularized intervals undercover" (Kuusela-Panaretos cited, no tool).
- Missing (confirmed): a gate over a declared family of truths, its toy count, the choice of the strength by coverage,
  bias-corrected intervals and undersmoothing as procedure options.
- Differences from the spec's "Current state": none.

## Scope
As specified: one new skill script with a new tool-contract instance (1.2.0); no contract schema, vocabulary,
CONTRACTS_VERSION or CORE_VERSION change; `unfolding_diagnostics.py` and `extension_points.py` are NOT edited (the gate
imports their helpers); no change of existing behaviour; no new dependency (standard library only). The
unfold-scan diagnostic's own oracle is follow-up T2-F1 (orchestrator note), not taken on here.

## Design
Files: `skills/hep-statistics/scripts/unfolding_coverage_gate.py` (stdlib; imports `core/stats/unfolding_diagnostics`,
`toy_ensemble.toy_seed`, `tail_estimation.one_sided_upper`, `applicability`); `contracts/tool_contracts/
unfolding_coverage_gate.json` (1.2.0, operations `plan`, `gate`, `choose`, applicability on all three); generated
`core/stats/applicability_table.json`; `tests/skills/hep_statistics/test_unfolding_coverage_gate.py`; study
`docs/dev/hep-statistics-plan/studies/CMB-2/gate_family.{py,prereg.json}`; registrations below.

Why a new skill script and not a new `unfolding_diagnostics.py` subcommand: existing behaviour and that module's
contract stay unchanged, and the gate is a decision tool (status, exit codes, ledger), not a diagnostic.

Gate rule (Part B CMB-2, instantiated):
- m = (n_bins + 1) x n_truths tests: every bin and the joint test, at every truth of a family declared in the input
  (at least 3 `[Proposal]`: the model truth and two alternatives).
- Pass of one test: coverage point estimate >= C - delta, delta = min(0.03, 0.3 (1 - C)) `[Proposal]` (spec's form;
  0.03 at C = 0.6827). Any test below: status `failed`, exit 1 (`on_fail: fail`).
- Toy count: N >= max(ceil(z^2_{1-alpha/m} C(1-C)/delta^2), ceil(C(1-C)/0.01^2)), so that a procedure with exactly
  nominal coverage passes all m tests with probability >= 1 - alpha (Bonferroni over m one-sided tests) and every
  binomial error is <= 0.01. m = 60, C = 0.683: 2378; C = 0.6827: 2380 (the spec's "about 2,400"); m = 55: 2341.
  Every test passing with fewer toys: `incomplete`, exit 3 (`toy-count-sufficient`, calibrate, input `toys`).
- The one-sided Clopper-Pearson upper bound at 1 - alpha/m is reported per test as information only (gating on it
  would loosen the tolerance to about 0.06 at N = 2400).
- Joint test: Delta chi^2 = d^T V^+ d of the toy's own covariance against the chi^2_k quantile at C; rule declared
  before the toys: `inverse` (k = bins; eigenvalue below rcond x largest fails the toy) or `pseudo-inverse` with a
  declared rank r (k = r; fewer than r eigenvalues above rcond fails the toy). Default `inverse`, rcond 1e-12
  `[Proposal]`.
- Failed toys (singular covariance, rank unavailable, empty redrawn response column, no L-curve corner) count as not
  covering; `toy-failure-rate` warns above one binomial standard error at nominal (R7b convention) `[Proposal]`.

Procedure (input `procedure`): `method` tikhonov | tsvd; `values` (strength grid or kept values); `criterion` gcv |
loo_cv | l_curve_corner | fixed (fixed needs exactly one value, a criterion at least three); `undersmooth_steps`
(default 0 `[Proposal]`: the criterion's pick moved k grid steps toward weaker regularization; not with fixed);
`interval` standard | bias-corrected; `bias_correction_iterations` K (default 1 `[Proposal]`, 1..10): iterated plug-in
bias correction (Kuusela-Panaretos), x_bc = P A n with P = sum_{i=0..K} (I - A R)^i, covariance P C P^T. Toys: the
`outer-coverage` draw order (Poisson data at the truth through the true response, MC response and efficiency redrawn
when declared), so at one truth the gate's counts equal `outer-coverage` exactly (oracle). Truth t uses
`toy_seed(seed + t, i)`; all procedures of one run share the toys.

`choose`: every fixed setting of `procedure.values` gated on the same toys; the strongest setting whose gate does not
fail is picked and re-gated on independent toys (seed + 1000 + t, `[Proposal]`), which decides (picking the strongest
pass on the same toys favours an upward fluctuation). Conditions `setting-passes` and `verification-passes` (fail).

Conditions (methods `unfolding-coverage-toy-count`, `unfolding-coverage-gate`, `unfolding-coverage-choice`):

| Condition | on_fail | Check |
|---|---|---|
| `response-probabilities` | reject | response entries in [0, 1], column sums <= 1 (gate, choose) |
| `truth-efficiency` | reject | every truth bin has efficiency > 0 |
| `truth-family-size` | reject | >= 3 truths (`[Proposal]`, not overridable) |
| `coverage-per-bin` / `coverage-joint` (gate) | fail | every point estimate >= C - delta |
| `setting-passes` / `verification-passes` (choose) | fail | a setting passes; its verification passes |
| `toy-count-sufficient` | calibrate | toys >= required; else incomplete |
| `delta-default` | warn | delta above min(0.03, 0.3 (1 - C)) (also `plan`) |
| `toy-failure-rate` | warn | failed fraction <= sqrt(C(1-C)/N) |

Shared conditions (davies, ensemble-consistency, flip-flopping) do not apply (reasons in the contract).
`coverage_report(out)` returns the calibration record that `Selection.fulfil("coverage-report", ...)` takes (R8):
pass is `holds`, fail `fails`, too few toys `undecided`.

Fully Bayesian unfolding and OmniFold: evaluated, not included `[Proposal]`: no new dependency; OmniFold's training is
hep-ml's and it is not a fully Bayesian method; unbinned output has no bins for the per-bin gate (the gate applies to
binned summaries with the training repeated per toy); FBU can use the core sampler later and its credible intervals
then go through this gate. Documented in unfolding.md.

Tests (four-part, §7.1; 24 tests):
- Oracle: toy-count closed form (2378 / 2380 / 2341); single-truth counts equal `outer-coverage` exactly (fixed
  Tikhonov, GCV, redrawn response and efficiency); bias-correction matrix identity (K = 0 and the series); joint
  statistic inverse and pseudo-inverse against direct algebra; verdict counting on constructed counts.
- Coverage: smoke (full-rank TSVD within 4 binomial errors); study script reproduces the gate and merges partial
  ranges; the study configuration equals the example.
- Negative: strongly regularized Tikhonov fails; an efficiency uncertainty left out of the covariance fails;
  rank-deficient TSVD fails under `inverse` and passes with the declared rank; `choose` fails when nothing passes and
  picks and verifies otherwise; too few toys incomplete; a large delta warns; about 20 rejected inputs (exit 2).
- Label and ledger: the ledger reaches `result_artifact.py` and the publication gate; declarations equal the
  contract; every declared condition recorded; `coverage_report` fulfils the R8 obligation.
- Metamorphic: family result equals single-truth runs; partial index ranges merge to the full run; transposed
  response orientation gives the same output.

Coverage study (A9.6 tier 3): `gate_family.prereg.json` instantiates §7.1 part 2 with the CMB-2 rule itself: the
examples/unfolding-coverage problem (10 bins), 5 truths fixed in advance (model, test, steep, bump, broken; total
12000), m = 55 tests per arm, C = 0.6827, delta = 0.03, alpha = 0.05: N >= 2341, so 2400 per truth. Tested arm:
full-rank inversion (TSVD keep 10, fixed). Negative control: Tikhonov 0.1 fixed (must fail). Recorded: fixed Tikhonov
1e-2, 1e-3, 1e-4; GCV over 1e-6..1e-1 with and without undersmoothing 1 step and bias correction K = 1. Seed
202644000 (bases 202644000-202644004 inside the reserved 202644xxx; checked against every `studies/*prereg.json` on
all 50 `hepstats/*` branches and main: largest base in use 202642001, nothing in 202644xxx; rescanned by review r1 on
all 51 branches, `studies/**/*.json|py`: UNC-5 202643001/202643002 appeared since, still nothing in 202644xxx); 12000 items, one chunk
(counts as its own pilot). Verdict: inconclusive if any (arm, truth) lacks 2400 toys or the negative control does not
fail (an instance of the CMB-1 precedent, not a new A4 #5 rule: orchestrator ruling 2026-12-10, reported to the user
at gate 3);
otherwise pass iff the tested arm passes.

Registrations (A3.1): capability-matrix Capabilities row (names `unfolding_coverage_gate.json`; grade
demonstrated-on-synthetic-data until the study passes) and three Applicability-declarations rows; capability map item
CMB-2 on `unfolding` (md regenerated); `skill-scripts.md` line (stdlib, no marker); `core-stats-commands.md` section
25 and Contents entry; `unfolding.md` section "Coverage gate over a family of truths"; `applicability.md`;
`extension-points.md` (R8 note); README fifty-one -> fifty-two and a list line; `MISSING_FILE_ARGS`; `LATER_CONTRACTS`
(own line); CHANGELOG; VALIDATION (HEPSTATS-CMB-2-GATE); `tools/skill_scripts.json`, `docs/reference-inventory.*`
regenerated; interpreter guard inserted. SKILL.md and `core-stats-guide.md` untouched, so no ROUTES entry.

## Step 0 default tools
n/a (no SKILL.md Step 0 row; not an R4 item).

## Verification
- Baseline: not run on the login node (brief-common "Parallelism"): FORK-side static and targeted-modules campaigns
  are prepared together with the HEAD-side ones (Batch runs).
- Tests: `tests.skills.hep_statistics.test_unfolding_coverage_gate` 24 tests OK (about 20 s, login node, lrun).
- Step 6 tool checks (login node, 2026-12-10): `check_routing_static`, `reference_inventory --check`, `capability_map
  --check`, `skill_scripts --check`, `check_wiring --since FORK`, `measure_entrypoints --no-cli`, `check_layering`,
  `check_instruction_text`, `build_applicability_table --check`, `insert_interpreter_guard --check`,
  `contracts/tool_contract.py unfolding_coverage_gate.json`: exit 0. `check_naming --base BASE_COMMIT`: five new
  findings (`_test`, `BC_ITERATIONS_DEFAULT`, `bc_iterations`, two `data`), renamed; rerun: no new findings.
- Login-node targeted run (lrun): 21 modules, 252 tests, 361 s: test_unfolding_coverage_gate,
  test_core_stats_guide, test_cli_robustness, test_applicability_contracts, test_reconstruction_old_recipes,
  test_capability_map, test_skill_scripts, test_python_compat, test_reference_links, test_doc_consistency,
  test_shipped_links, test_check_wiring, test_routing_tables, test_reference_inventory, test_documented_output_claims,
  test_reference_soft_budget, tests.core.test_applicability_tools, test_stats_unfolding_outer, test_extension_points,
  test_intervals_studies, tests.examples.test_unfolding_coverage: one failure,
  `T3Migration.test_validated_by_paths_exist_and_are_never_opened_at_run_time` (the gate's `validated_by` named
  "VALIDATION HEPSTATS-CMB-2-GATE", not a file); fixed to `VALIDATION.md`, table regenerated; rerun of
  test_unfolding_coverage_gate, test_applicability_tools, test_reference_inventory, test_applicability_contracts: 83
  tests OK (171 s).
- `tests.core.test_intervals_studies` (modlist2 importlib rule; the diff regenerates `applicability_table.json`):
  FORK (run-CMB-2-static-fork at 28999792d) 11 tests OK, 1 skipped; HEAD (37f884249) 11 tests OK, 1 skipped (lrun).
  Study `config` check in the run worktree run-CMB-2-gate-family: match (no toys).
- Development exploration (A9.3, disclosed in the prereg): 6-bin problem, seed 7, 300 toys; seeds 1-99 in tests on
  the 6-bin problem, seeds 1 and 2 on the study configuration; micro-benchmark with seed 1 (items 0-20 and
  11980-12000, 845 ms and 787 ms, outputs not read). The study's seed stream was not run before the prereg commit.
- Study `gate_family` (Slurm job 8342563, hpa-wn13, 185 s, ended about 17:02:42Z, collected and merged by the
  orchestrator; output scan clean): verdict pass. Tested arm full-rank inversion: 0 of 55 tests below 0.6527,
  smallest per-bin coverage 0.661, joint 0.667 to 0.688; negative control Tikhonov 0.1: 33 of 55 below (joint 0.000
  to 0.010). Recorded: Tikhonov 1e-2 fail, 1e-3 and 1e-4 pass; GCV fail (joint 0.343 to 0.451), GCV + bias
  correction fail, GCV + one undersmoothing step fail (3 tests), both pass. The study draws its toys from the prereg
  seed 202644000; the manifest's per-chunk seed is not used by `gate_family.py`. Capability-matrix grade set to
  tested, VALIDATION and CHANGELOG appended (commit after 6686eb265).
- Full checks: pending (static, units, batch-privacy and readers-final3 campaigns).

## Review r1 response (2026-12-10; step-8 review ACCEPT-CONDITIONAL, C1 and N1-N7)
- C1: `unfolding.md` (fully Bayesian and unbinned unfolding) now says to apply the same gate rule with their own outer
  toys, and that `unfolding_coverage_gate.py` does not support them (Tikhonov and TSVD only).
- N1: the spec's toy count uses the normal approximation; at its minimum the exact binomial family-wise pass
  probability is slightly below 1 - alpha (0.9456 at m = 60, N = 2380; 0.9498 at m = 55, N = 2341); the study's 2400
  gives 0.9526. Left as the spec's rule; a user wanting the exact 1 - alpha should add a margin.
- N2: the oracle equality with `outer-coverage` is scoped to "no toy's covariance near singular" in the test docstring,
  the capability-matrix row and a VALIDATION line (appended).
- N3: seed-scan line under Design refreshed (UNC-5 202643001/2; no collision); the prereg is unchanged.
- N4: test docstring now says 2,378 at C = 0.683 (2,380 at 0.6827).
- N5: TSVD with a selection criterion under the `inverse` rule fails every truncated toy (conservative; the failure's
  cause is the joint rule). A warn condition for that combination would be a contract change; left for later.
- N6: a delta above the default only warns (ledger item `delta-default`), by design; a label on the output is left for
  later.
- N7: the no-op `0.05 / 55 / 2 * 2` in the test is now `0.05 / 55`.
- Script code paths and `studies/` unchanged (orchestrator instruction). The HEAD campaigns stay at 37f884249; a
  readers-final campaign at the post-review commit covers the readers of the changed files (Batch runs).

## Independent review

## Test timings and optional modules
- `tests.skills.hep_statistics.test_unfolding_coverage_gate`: 24 tests, about 20 s (login node, lrun). No NumPy needed
  except the one example-equality test (skipped without NumPy).

## Deferred metamorphic tests
None: the module has its own metamorphic tests (family split, index ranges, orientation).

## Batch runs
Module-list rule (A3.1 / brief-common, the INF-3/INF-4 `modlist2.py` rule, T2 copy with the FOLDER rule for every
changed tool contract, taken from MOD-6): `$HUB/.hepstats/CMB-2/modlist2.py PLUGIN FORK 37f884249 extra(empty)
old(empty) fixed.list` (fixed list = CMB-1's, i.e. INF-4's `fixed.list`: brief-common class 3, step-10 readers, UNC-4
`valreaders.list`). Result `$HUB/.hepstats/CMB-2/modlist2.tsv`: 697 modules (class 1: names a changed file; class 2:
closure reaches a changed .py or a reader, which with the regenerated `applicability_table.json` includes every module
reaching `core/stats/applicability.py`, and `tests.core.test_intervals_studies` (modlist2 importlib rule); class 3:
scanners, globs, skill-folder iteration, `--help` runners, fixed list); exclusions with reasons in
`modlist2.excluded.tsv` (185). Against CMB-1's list: + test_unfolding_coverage_gate (new), test_intervals_studies,
test_cutflow, test_end_to_end_sample, test_table_escaping, test_yield_table; - test_combine_likelihoods (CMB-1's own),
test_review_question_tables.
`tests.adapters.test_batch_privacy` runs alone in single-chunk campaigns on both sides; the other 696 modules run in
`units-fork`/`units-head`, 25 chunks of 28, throttle 12 (orchestrator ruling 2026-12-10), ordered with `order.py`
(slowest first to the lightest chunk; R9 `timing.summ`, 30 s for an unknown module): estimated largest chunk 1225 s,
total 30,156 s. Same list (`$HUB/.hepstats/CMB-2/units.list`), layout, starts, stops and seeds at FORK and HEAD. Only
`test_unfolding_coverage_gate` is absent at FORK (expected failure there).
Study `gate-family`: `hepstats_job.py study --script=<run worktree>/.../studies/CMB-2/gate_family.py
--prereg=<...>/gate_family.prereg.json`, 12000 items, one chunk of 12000, seed 202644000, throttle 1 (<= 10), at the
default job resources (1 CPU, 2000 MB, 1 h; login micro-benchmark 30 to 40 ms per item, about 8 min): a single-chunk
study at the S6 pilot resources, so its own pilot. The prereg is committed in 37f884249, the commit the campaign runs,
before any request.

Every config was frozen with block 5, then `add_exclude_wn10.sh` (8-node exclusion, check-config, refreeze, request);
each plain block-5 request is superseded by the next one.

| Request | Kind | Campaign (mode) | Commit | Resources | Max core-h | Config hash | Bundle | State |
|---|---|---|---|---|---|---|---|---|
| CMB-2-static-fork-1 | full | static-fork (check) | 28999792d | 8 CPU, 16000 MB, 02:00:00 | 48 | 1ce67ed61cea | f686f36c6c76 | superseded (plain block-5 request) |
| CMB-2-static-fork-2 | full | static-fork (check) | 28999792d | 8 CPU, 16000 MB, 02:00:00 | 48 | cce849fcad50 | f686f36c6c76 | requested (8 excluded); collected (8342820 wn11), closed |
| CMB-2-static-head-3 | full | static-head (check) | 37f884249 | 8 CPU, 16000 MB, 02:00:00 | 48 | e59964e1bb46 | 9e20ab9085f2 | superseded (plain block-5 request) |
| CMB-2-static-head-4 | full | static-head (check) | 37f884249 | 8 CPU, 16000 MB, 02:00:00 | 48 | 2d01268f8932 | 9e20ab9085f2 | requested (8 excluded); collected (8342592 wn13), closed |
| CMB-2-units-fork-5 | pilot | units-fork (modules) | 28999792d | 1 CPU, 2000 MB, 01:00:00 | 51 | b67f9bbc0bb7 | 6d11ecd8a748 | superseded (plain block-5 request) |
| CMB-2-units-fork-6 | pilot | units-fork (modules) | 28999792d | 1 CPU, 2000 MB, 01:00:00 | 51 | e6efc8bc7ca7 | 6d11ecd8a748 | requested (8 excluded); collected (pilot 8343251 wn13), closed with the full run |
| CMB-2-batch-privacy-fork-7 | pilot | batch-privacy-fork (modules) | 28999792d | 1 CPU, 2000 MB, 01:00:00 | 3 | f7d920f8d923 | 238cf45ba43c | superseded (plain block-5 request) |
| CMB-2-batch-privacy-fork-8 | pilot | batch-privacy-fork (modules) | 28999792d | 1 CPU, 2000 MB, 01:00:00 | 3 | af5d9cc016f4 | 238cf45ba43c | requested (8 excluded); collected (8343119 wn13), closed |
| CMB-2-units-head-9 | pilot | units-head (modules) | 37f884249 | 1 CPU, 2000 MB, 01:00:00 | 51 | d2caec98e389 | 7156b65a9f5b | superseded (plain block-5 request) |
| CMB-2-units-head-10 | pilot | units-head (modules) | 37f884249 | 1 CPU, 2000 MB, 01:00:00 | 51 | 5fb058370305 | 7156b65a9f5b | requested (8 excluded); collected (pilot 8343104 wn17), closed with the full run |
| CMB-2-batch-privacy-head-11 | pilot | batch-privacy-head (modules) | 37f884249 | 1 CPU, 2000 MB, 01:00:00 | 3 | 403c18da0529 | c73f88bb56f7 | superseded (plain block-5 request) |
| CMB-2-batch-privacy-head-12 | pilot | batch-privacy-head (modules) | 37f884249 | 1 CPU, 2000 MB, 01:00:00 | 3 | 521da2316ab0 | c73f88bb56f7 | requested (8 excluded); collected (8342853 wn11), closed |
| CMB-2-gate-family-13 | pilot | gate-family (study) | 37f884249 | 1 CPU, 2000 MB, 01:00:00 | 3 | 0f64829e10c4 | 4ef3fcafb09f | superseded (plain block-5 request) |
| CMB-2-gate-family-14 | pilot | gate-family (study) | 37f884249 | 1 CPU, 2000 MB, 01:00:00 | 3 | f147001200cb | 4ef3fcafb09f | requested (8 excluded); collected (8342563 wn13), verdict pass, closed |
| CMB-2-readers-final-15 | pilot | readers-final (modules) | 6686eb265 | 1 CPU, 2000 MB, 01:00:00 | 9 | 5f5f10ed1e3b | b420c547c849 | superseded (plain block-5 request) |
| CMB-2-readers-final-16 | pilot | readers-final (modules) | 6686eb265 | 1 CPU, 2000 MB, 01:00:00 | 9 | 736911c20fd5 | b420c547c849 | rejected (broken `--list` token; two readers missing); closed |
| CMB-2-readers-final2-17 | pilot | readers-final2 (modules) | 6686eb265 | 1 CPU, 2000 MB, 01:00:00 | 11 | b465e19b9d7d | 09fcf55ebdbf | superseded (plain block-5 request) |
| CMB-2-readers-final2-18 | pilot | readers-final2 (modules) | 6686eb265 | 1 CPU, 2000 MB, 01:00:00 | 11 | 57189d428b2b | 09fcf55ebdbf | approved, stopped by the orchestrator before submission; closed |
| CMB-2-readers-final3-19 | pilot | readers-final3 (modules) | 325a333c9 | 1 CPU, 2000 MB, 01:00:00 | 11 | 4aecad15fc24 | cdf20de7cb01 | superseded (plain block-5 request) |
| CMB-2-readers-final3-20 | pilot | readers-final3 (modules) | 325a333c9 | 1 CPU, 2000 MB, 01:00:00 | 11 | b06ed16b0aaa | cdf20de7cb01 | requested (8 excluded); collected (pilot 8343140 wn13) |
| CMB-2-units-fork-21 | full | units-fork (modules) | 28999792d | 1 CPU, 2000 MB, 01:00:00 | 51 | b67f9bbc0bb7 | 6d11ecd8a748 | superseded (plain block-5 request) |
| CMB-2-units-fork-22 | full | units-fork (modules) | 28999792d | 1 CPU, 2000 MB, 01:00:00 | 51 | e6efc8bc7ca7 | 6d11ecd8a748 | requested (8 excluded); collected (c0001-c0024, array 8349065), closed |
| CMB-2-units-head-23 | full | units-head (modules) | 37f884249 | 1 CPU, 2000 MB, 01:00:00 | 51 | d2caec98e389 | 7156b65a9f5b | superseded (plain block-5 request) |
| CMB-2-units-head-24 | full | units-head (modules) | 37f884249 | 1 CPU, 2000 MB, 01:00:00 | 51 | 5fb058370305 | 7156b65a9f5b | requested (8 excluded); collected (c0001-c0024, array 8349676), closed |
| CMB-2-readers-final3-25 | full | readers-final3 (modules) | 325a333c9 | 1 CPU, 2000 MB, 01:00:00 | 11 | 4aecad15fc24 | cdf20de7cb01 | superseded (plain block-5 request) |
| CMB-2-readers-final3-26 | full | readers-final3 (modules) | 325a333c9 | 1 CPU, 2000 MB, 01:00:00 | 11 | b06ed16b0aaa | cdf20de7cb01 | requested (8 excluded); collected (c0001-c0004, array 8349854), closed |

Post-review readers (step-10 style, the post-review commits 6686eb265 and the verdict commit change only docs, records
and the test module): CMB-2-readers-final-16 REJECTED by the approver (the `--list` value held one module per line, so
shlex split it; two readers of unfolding.md missing: test_skill_scripts, test_cosmic_ray_flux). readers-final2
(request -18, at 6686eb265, 180 modules) approved but stopped by the orchestrator before submission, no ledger row:
superseded by readers-final3, because the verdict commit came after it. readers-final3 (request
CMB-2-readers-final3-20, at the verdict commit, pilot c0000, 8-node exclude list): the readers-final2 rule, applied to
37f884249..HEAD: modlist2 without class 2 (class 1 readers of every changed file, class-3 globs, help-runners), R3a
readers-final2 (VALIDATION, capability-matrix and hep-statistics-plan readers; minus test_simcal_engine, absent here),
test_unfolding_coverage_gate, every test module that globs .md over skills, references or docs, and every test module
that names a whole-tree .md scanner tool, plus any new reader of CHANGELOG.md; one `+`-joined token, parsed by the run
worktree's `hepstats_job.py` argparse before the request. Exclusion reasons: test_coupled_backgrounds_m4 opens every
`**/*.json` (docs/reference-inventory.json included) but skips any document whose `artifact_type` is not
measurement-spec; the inventory has no `artifact_type` before or after the change, so its result cannot change.
test_outputs_keep_their_version (copies only contracts, core, .claude-plugin, profiles); test_run_required_backends
(sci-fixes.json unchanged); test_input_inspector (JSON under profiles and examples only); test_cli_robustness and
test_cli_contract (no script changed after 37f884249); test_run_all_checks* (checks mocked).


Results (collected 2026-12-11; every campaign merged by block 7, status complete; all 55 attempts COMPLETED with exit 0,
no exit-120 failure; content scan of every output and log: no NUL byte, no "Failed to find font", every JSON parses,
every log ends with its unittest summary):
- 2-h ceph rule against the drains of 12-10/12-11 (wn13 22:37:33Z and 02:26:13Z, wn29 03:36:22Z, wn32 03:59:55Z,
  wn17 04:38:50Z, wn16 05:03:10Z, wn22 hardware, wn12): no suspect chunk. Hosts: units-fork wn14 x22, wn16 x2 (ended
  00:38-00:39Z), wn13 x1 (pilot, 18:41Z on 12-10); units-head wn14 x22, wn11 x2 (wn11 not drained), wn17 x1 (pilot,
  18:24Z on 12-10); readers-final3 wn14 x2, wn16 x2 (ended 01:19-01:21Z), wn13 x1 (pilot, 18:28Z on 12-10). Latest
  chunk end 2026-12-11T01:20:43Z. No redo campaign.
- static (32 checks): FORK and HEAD identical, 30 pass, 2 skip (claude-plugin-validate, codex-plugin-load), 0 fail.
- batch-privacy: OK at FORK and HEAD.
- units (696 modules per side): 694 OK each side; per-module differences FORK vs HEAD are exactly two:
  `test_unfolding_coverage_gate` FAILED at FORK (module absent there, expected) and OK at HEAD;
  `test_multiple_testing` OK at FORK and FAILED at HEAD, the known Hypothesis Sidak tie flake
  (`test_adjusted_bounds_and_nesting`, falsifying example `('bonferroni', 'sidak', [0.25], 0.25)`, the same example
  recorded in INF-1 and R10b); CMB-2 changes no file that module imports or reads. `event-display.test_page` runs no
  tests on both sides (same status).
- readers-final3 (180 modules at the verdict commit): 179 OK; `test_g4sim_digi_assess` FAILED in
  `test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes` (`saving_core_minutes` -0.028, expected > 0),
  the timing-projection assertion recorded as load-dependent in MOD-6 and TST-1, not a text reader; the same module is OK
  at FORK and at 37f884249 (units c0005 on both sides), and 37f884249..325a333c9 changes only docs, records and the CMB-2
  test module. Chunk c0002 (8349854_1, wn16, ended 01:19:12Z) is not suspect under the 2-h rule.
- Ledger: every CMB-2 campaign is closed (static-fork, static-head, batch-privacy-fork, batch-privacy-head,
  gate-family, readers-final, readers-final2, units-fork, units-head, readers-final3).

Full checks: units FORK vs HEAD differ only by the new module and one known flake; readers of the final commit 179/180
OK with one known timing flake; study gate_family pass. This results paragraph is a record-only commit after the
verdict commit 325a333c9; it changes only this record, which no readers-final3 module asserts on beyond the
hep-statistics-plan readers already run.
## Open issues
- USER ITEM FOR GATE 3 (not settled by this package): the study verdict reading of the negative control (the run is
  inconclusive when Tikhonov 0.1 does not fail). The orchestrator ruled on 2026-12-10 that it is an instance of the
  CMB-1 precedent, not a new A4 #5 rule; the user has not confirmed that ruling. It must be put to the user at gate 3.
  In this run the control did fail (33 of 55 tests), so the inconclusive branch was not reached.
- Known flakes seen in the full runs (not CMB-2 regressions): `test_multiple_testing` (Hypothesis Sidak tie) at HEAD,
  `test_g4sim_digi_assess` (timing projection) in readers-final3.

## Resume
- No CMB-2 job pending; every campaign collected and closed in the ledger. No redo needed (no suspect chunk, no
  exit-120 failure).
- Next: DONE_READY at the record commit; the gate-3 user item above stays open for the user.
- State file: `$HUB/.hepstats/jobs/CMB-2/resume.json`.

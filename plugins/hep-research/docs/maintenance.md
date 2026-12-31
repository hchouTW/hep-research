# Maintenance

Run everything from the plugin root. The aggregate check is the gate for any change:

```bash
python3 tools/run_all_checks.py --out <dir>      # layering, stanzas, registry, ledger, AMS-optional, routing (static),
                                                 # packaging, budgets, host validator, unit and profile tests
python3 tools/check_relocation.py --out <dir>    # the same from a copy at a path with spaces and another cwd
```

For a subset of the unit tests name the modules (`python3 -m unittest tests.tools.test_check_packaging_size`) or
use `python3 -m unittest discover -s tests/tools -t .`; naming only the package (`python3 -m unittest tests.tools`)
runs 0 tests, because the test packages have empty `__init__.py` files.

Tests come in two tiers. The fast tier is the default. `HEP_SLOW_TESTS=1` adds the slow tier (for example the full
Feldman-Cousins tables, the 10,000-mutation contract fuzz and the full theory-comparison example). `run_all_checks.py`
runs each test module in its own process with a time limit (`--module-timeout`, default 600 s, or the
`HEP_MODULE_TIMEOUT` environment variable) and records every module's duration. The slow tier needs more:
the four modules `tests/examples/test_discrete_profile_study_*.py` take about 12 minutes each on two cores, so the
weekly `latest` CI job, which runs the slow tier, sets `HEP_MODULE_TIMEOUT=5400` (beside other modules on 4 cores some need more than 1800 s) and runs in twenty parallel jobs; the AMS-optional rerun has its own limit, 1200 s or `HEP_AMS_OPTIONAL_TIMEOUT` (2400 s in the checks legs and in the hostile-paths relocated run, 5400 s in `latest`); do the same for a local slow-tier
run (`HEP_SLOW_TESTS=1 HEP_MODULE_TIMEOUT=5400 python3 tools/run_all_checks.py`) rather than reducing toys, seeds or
tolerances. A fast-tier module listed under `slow_modules` (over 60 s) belongs in the slow tier. Modules start
slowest first, using the durations recorded in `tools/module_timings.json`. CI splits the run into parallel jobs:
`--part units --shard K/N` runs one of N shards of the test modules, balanced by those durations, `--part static`
runs the profile suites and the static and host checks, and `--part ams-optional` runs `tools/check_ams_optional.py`
(the generic suites again in a copy without the AMS-02 profile; the slowest check, so it has its own jobs).
`--part ams-optional --shard K/N` passes the shard to `check_ams_optional.py --shard K/N`, which splits its test modules
with the units' planner (`shard_modules`: slowest first by the same durations, deterministic) and runs its few-second
fixed steps (AMS-02 profile absent, registry, Paths B and C, the two profile suites) in every shard, so each shard
reports the same checks; CI runs it as three shards, in the checks matrix and in the relocated hostile-paths legs.
Without `--shard` it runs whole, as locally. `--part checks` is `static` plus `ams-optional`. Refresh the durations from the CI
check-runs when the balance drifts: the median per module over several runs, after each job's seconds are divided by the
speed of its runner (the median ratio of its modules to their medians), because one run alone puts the speed of one
runner into every module of a shard. `slow_seconds` holds the durations with the slow tier, `backend_seconds` those with
the optional packages installed, and `ledger_seconds` those of the ledger's oracle nodes; modules listed under
`not_from_ci` were measured on another machine and scaled, so replace them first, from the first full run on main. A
module with no record gets the median and still runs. Every check records its seconds; failed test ids with their traceback tails are printed and, with
`--summary FILE` (CI: `$GITHUB_STEP_SUMMARY`), written as Markdown. Each units run records its plan (the full module
list, its SHA-256 and the shard's modules), and the `checks-complete` job runs `tools/reconcile_check_runs.py` over
every checks record of the run: each expected run present once, of the tested commit, passing, with only the host CLI
checks skipped, every planned check reported, and the shards partitioning the module list of this tree. With
`--ams-optional-shards 3` (CI) it expects one AMS-optionality record per shard instead of one record: each carries its
shard plan (its modules, the pool split and its digest, the timings digest) and ran exactly those modules, and the
shards must partition the AMS-optionality module list (the plan's, or this tree's): none missing, none in two shards,
no shard record missing. The default (1) expects the unsharded record. A missing
record fails the gate; equal test counts are never taken as evidence. Every subprocess call in the tests and tools
has a timeout (`tests/tools/test_subprocess_timeouts.py`).

**How many shards.** No job of the workflows should need more than 30 minutes, set-up and upload included, even on a slow
runner; the time limits of the jobs are wider. The speed of the runners varies: a units shard took from about 0.7 to
1.6 times its expected time (152 of them in 19 runs, 2026-12-29 and 30), so judge a split by the slowest runs and not by
the median. `tests/tools/test_ci_time_budget.py` computes the expected worst time of every part of every job from
`tools/module_timings.json` and fails when one passes 30 minutes; `python3 -m tests.tools.test_ci_time_budget` prints
the table. Then add a shard; do not raise a limit. Aim at 25 minutes, so that new tests have room.
- What that test cannot see: the static jobs, `stats-backends`, `old-python`, `published`, `combine`, `macos-g4sim-digi`
  and `guard` stand in it as measured minutes, so new or slower tests there do not count; read their times on GitHub now
  and then, and correct the minutes. A new module without a recorded time counts as the median, however slow it is, until
  the timings are refreshed.
- The number of shards stands in the matrix, in the command, in the job that reconciles the shards and in the comments
  of the workflow; `tests/tools/test_ci_plan.py` checks that they agree.
- `run_all_checks.py --shard` splits the test modules and `reconcile_check_runs.py` checks the records.
  `optional_selection.py` accepts the shards of the required jobs and of an optional run only when together they are the
  full run, and wants a run of every extra (on a push the short runs: see below). `run_required_backends.py --shard` splits the modules of a gate, the ledger's
  nodes or a folder, and its `--reconcile` accepts only the complete, passing parts of one gate (`backends-complete`,
  `evidence-complete`, `windows-complete`).
- More shards do not make one module faster. The units jobs stop a module after 600 s, and the same test warns when one is
  expected above 70% of that on a slow runner; split such a module or make it faster.
- At most 20 jobs of the repository ran at once in those runs, so more shards help only while the jobs of one run about
  fill that number; `max-parallel` keeps the optional shards from taking the places of the required jobs.

**Selective CI on pull requests.** A `plan` job runs `tools/ci_plan.py` first.
- **How the plan is made.** The pull request's changed files (its merge commit against `HEAD^1`) go through the impact
  map in `contracts/rules/registry.json` (`impact` groups; `contracts/rule_registry.py impact`). The plan is the test
  modules and parts (`static`, `ams-optional`) those groups name, plus any changed test module, plus every test module
  that imports a changed test helper (a non-test `.py` under `tests/`; a helper nothing imports by name is the full
  run).
- **When it is the full run.** Any change the map cannot bound runs everything:
  - a file outside `plugins/hep-research/` (workflows, root `evals/`);
  - CI tooling (the runner, the reconciler, `ci_plan.py`, `check_ams_optional.py`, module timings, the lock,
    `pyproject.toml`);
  - a path no impact group covers, or a group marked `full`;
  - an unreadable diff.

  Pushes to main, the weekly and manual runs are always full, so a gap in the map is caught on main within the day. The
  optional jobs are the exception, below.
- **What each job does with it.** Each checks job runs `run_all_checks.py --plan`:
  - the units shards split only the selected modules;
  - the AMS-optionality job runs only the selected modules that are in its suites (`ams_optional_modules` in the
    plan; the part is selected when there is at least one), plus its few-second fixed steps (registry without the
    AMS-02 profile, Paths B and C, two profile suites); when an impact group names `part:ams-optional` (profile
    changes) or the plan is full, it runs all of its suites;
  - a part the plan does not select skips installing the pinned set and writes a record that says so (`selection`).
- **What the gate checks.** `checks-complete` recomputes the plan itself and passes it to
  `reconcile_check_runs.py --plan`. Every record must name that plan's digest, the shards must cover exactly the
  selected modules, the AMS-optionality runs must together have run exactly its planned modules (each once, across
  its three shards), and every part, selected or not, must have its record (an unselected AMS-optionality part: one
  empty record per shard).
- **The optional jobs.** On pull requests and on pushes to main each extra runs every module listed for it in
  `tools/optional_modules.json`; the full suite with each extra runs weekly and by hand (since 2026-12-31: six more full
  suites were half of the runner minutes of a push).
  - The price: a break of a module that is not listed, by an extra that is merely installed, shows up to a week later.
  - `optional-selection` checks the form. A push wants one run of every extra with exactly its listed modules; a weekly
    run wants the full suites and refuses the short form.
  - A module that skips a test in the required runs and names a package of an extra in the reason (`PACKAGES` in
    `tools/optional_selection.py`) must be listed for that extra, also when the extra alone does not unlock the test. So
    write the missing package into every skip reason: a new module is then found on the push that brings it. A reason
    that names no package is found only by the weekly run.
- **Making selection work for more changes.** Extend the impact groups. A path they do not cover keeps the full run,
  which is the safe default.

`check_ams_optional.py` has its own limit (`AMS_OPTIONAL_TIMEOUT`, 1200 s). It took about 190 s locally and 7–10 min
on CI runners when it got its limit, about 15–20 min on the full plan of PR #411 and main; CI sets 2400 s for each of
its shards, relocated or not (16-35 min as two shards in 19 runs up to 0.99.1; three since 2026-12-30).

Software checks show contract consistency only, not physical validity. Report pass, fail, skip and unverified
separately; a skipped test (missing tool) is unverified, never passing.

## Real-hardware checks

CI has no GPU and no batch scheduler, so three test modules are gated and run only where a maintainer turns them on,
on hardware the maintainer may use:

| Variable | Test | Needs |
|---|---|---|
| `HEP_TORCH_GPU_TEST=1` | `tests/skills/hep_ml/test_gpu_real.py` | a CUDA GPU; two visible GPUs for the NCCL test |
| `HEP_SLURM_TEST=1` + `HEP_SLURM_CONFIG` | `RealSlurmTests` in `tests/adapters/test_batch_slurm.py` | `sbatch`, a reviewed batch configuration |
| `HEP_HTCONDOR_TEST=1` + `HEP_HTCONDOR_CONFIG` | `RealHTCondorTests` in `tests/adapters/test_batch_htcondor.py` | `condor_submit`, a reviewed batch configuration |

Setting a variable is the approval to use that hardware or account. Without it the tests skip, and a skip is
unverified, never passing.

- **Before a release that changes `hep-ml` GPU paths** (assets, `scripts/check_pytorch_env.py`,
  `test_gpu_real.py`): run `check_pytorch_env.py` and the hep-ml test modules with `HEP_TORCH_GPU_TEST=1` on
  every GPU type claimed in the capability matrix (each with a torch build compiled for it; the script exits 3 when
  the build cannot use the GPU), one job with two GPUs. Before a release that changes the batch adapter, run the
  matching scheduler test. Record the result in `VALIDATION.md`; a type not rerun stays at its last recorded date.
- **On a pull request**, report the GPU run as a commit status with context `gpu-tests` on the PR's head commit
  (`gh api repos/<owner>/<repo>/statuses/<sha> -f state=... -f context=gpu-tests -f description=...`), with a
  comment giving the GPUs, torch builds and test counts; a new commit needs a new run. Run it only for
  same-repository pull requests by maintainers: code from a fork never runs on a maintainer's cluster account.
  Keep the tooling that submits the jobs outside the plugin, since it holds site facts (partitions, environments).

## SKILL.md size budget

`tools/measure_entrypoints.py` (run by `run_all_checks.py`) sets the budget (upgrade plan B-01, 2026-10-17): a
`SKILL.md` above 12,288 bytes gives a warning, which an entry `"<skill>:bytes": "<reason>"` in
`tools/budget_exceptions.json` may waive; above 16,384 bytes or 500 lines it fails, with no exception.
`tests/skills/test_routing_tables.py` applies the same 12,288-byte limit as a failure (it reads `BUDGET`; a waived
skill is held to 16,384) and keeps each Resources table at 1.5-3 KB (B-02); decisions D2 and D1, 2026-10-23, which
replaced the separate 11,264-byte and 2.5 KB test limits. SKILL.md plus its entry reference stays within 25,600 bytes
(B-03), the budget that binds. A description
stays at or under 1,024 characters, the limit of the [Agent Skills specification](https://agentskills.io/specification),
and the profile registry at or under 3,072 bytes (`REGISTRY_BUDGET` in `contracts/registry.py`). Until 2026-10-17
the budget was 8,192 bytes per `SKILL.md`. On 2026-10-13 the three files that sat at the limit were trimmed by moving their reference and script lists into index
sections of their primary reference (`hep-detector`: section 11 of the principles summary; `hep-statistics`:
"Skill scripts" in the core/stats guide; `hep-computing`: "Scripts" in the engineering playbook); they now measure
6,566, 7,545 and 7,598 bytes. On 2026-12-07 (hep-statistics GUIDE-SPLIT) the hep-statistics list moved again, out of
the quick load into `skills/hep-statistics/references/skill-scripts.md` (the guide keeps the heading and a pointer):
a new hep-statistics script gets its line there, before the last bullet, with its NumPy or SciPy marker
(`DependencyMarkers` in `tests/skills/hep_statistics/test_core_stats_guide.py`). On 2026-10-17 (upgrade batch 0b) the communication skill measured 9,322 bytes before it
was split; on 2026-10-19 (the split) hep-computing measured 9,366 and hep-authoring 8,347 bytes. Measured on
2026-10-29 (hep-review added, `wc -c`): hep-computing 9,912, hep-detector 9,758, hep-citations 8,916,
hep-measurement 9,386, hep-ml 8,846, hep-statistics 10,797, hep-theory 9,622, hep-authoring 9,171,
hep-review 12,272 bytes. On 2026-12-24 (hep-measurement strengthening) hep-measurement's `SKILL.md` is still 9,386
bytes and its quick load 25,567 of 25,600: a new reference or script there needs a trim of the guide first. Keep new
material in those index sections, not in `SKILL.md`. A change to what a skill
reads before it acts needs the routing checks (`check_routing_static.py`, `check_ownership.py`) and a live routing
rerun of the cases that involve the skill before it is merged (VALIDATION SKILL-TRIM shows the shape of that record).

## Porting a fix

1. Reproduce the defect with a failing test first.
2. Fix in the owning location: the general method in its owner skill or `core/` module (`core/OWNERS.json`);
   experiment or domain specifics in the profile. Never fix the same method in two places.
3. Commit scientific corrections separately with the `sci-fix:` prefix and the regression test; pure moves use
   `move:`. Never silently clip negative bins, repair covariance or response matrices, invent correlations, or change
   cuts, weights, binning, bounds or constants.

### Scientific corrections: scope and evidence

`sci-fix:` is for changes that alter a number, a verdict or status, or method guidance for a valid input
(severities S1 silently wrong number, S2 wrong verdict or status, S3 wrong guidance only). A change that turns a crash
or hang into a finding, or makes concurrent or interrupted runs safe without changing any result, is S4 and uses
`robust-fix:`; it still needs its regression test and parent record.

Evidence is graded on two axes, reported separately and never combined (vocabulary in
`docs/evidence/sci-fixes.json`):

- **Correctness (C):** is the new behavior right? C1 pinned values or behavioral assertions only; C2 one independent
  oracle kind; C3 two or more independent oracle kinds plus an invariant (property) test and a negative control;
  C4 exhaustive or symbolic over a stated finite domain. Independent kinds: exhaustive, symbolic, analytic, published
  (with a page, table or equation locator, pinned to the edition including errata), independent implementation.
- **Discrimination (D):** would the evidence have caught the defect? D1 a combined count or before/after values;
  D2 a per-test record that each evidence test failed on the parent commit and passes on the fix; D3 D2 plus local
  mutants of the changed function killed (at least the revert of the fix).
- **D scope (maintainer decision, 2026-10-22).** "Each evidence test" means each oracle node named by the entry's
  `independence` records: D2 needs, for every one of them, a parent record that fails on the parent and passes on
  the fix. When only other regression tests have parent records, the grade is at most D1 and `gaps` says so; an
  entry without independence records (C1) needs such a record for a regression test. A parent failure counts when
  the test reached the parent's code and failed by assertion, or by an exception that is the defect itself (a
  traceback on malformed input, a missing verdict); an import error, or a function, argument, input form or output
  key new in the fix, is a parent `error` and does not count. D3 additionally needs at least one killed `revert`
  mutant (one that restores the parent's code or behavior of a function the fix changed).

Minimum: S1 C3 and D2 (C4 where the domain is finite or a closed form exists); S2 C2 and D2; S3 a located source
and a second source; S4 C1 and D2.

The ledger and the advisories have JSON schemas in `docs/evidence/schemas/` (structure only, the keywords
`contracts/schema.py` implements, no `$ref`; `tests/tools/test_scifix_schemas.py`); cross-file rules stay in the
ledger test and `tools/scifix_advisories.py check`. They are not artifact contracts and do not move `CONTRACTS_VERSION`.

Transcription rule (maintainer decision 2026-10-22; reported by `tools/scifix_ledger.py report`, not yet enforced):
a C3 grade needs at least one independence record whose expected value is not computed from a formula transcribed
into the repository. Each record states `expected_from`: `printed` (a value printed in a source), `third-party-definition`
(another implementation's own algorithm or definition, not a library evaluating our formula), `exhaustive`,
`general-result` (a property any correct method has, such as a calibrated p-value's size), `person`, or
`transcribed-formula`. An entry with transcribed formulas only says so in `gaps`; the maintainer then decides between
more evidence and a lower grade.

A documentation fix lists its `sources` (`kind` external or internal, `citation`, `locator`, `read`); an S3 entry
below the minimum says what is missing in `gaps` (internal sources only are a gap, maintainer decision 2026-10-22).
An entry may carry a per-entry human sign-off, `review` `{by, date, scope}`: a person looked at the whole entry, unlike
an independence record's `basis: person` (a person checked one oracle's expected values). An agent review record is
not a sign-off. The report lists the S1 entries without one; every S1 entry is to be signed off before the next minor
release.

Oracle rules:

- An expected value is never copied from the code's output. Compute it in the test from a closed form, read it from
  a fixture transcribed from the source, or freeze an external tool's value with the tool and version stated.
- The oracle does not import the module under test or its private helpers. Two modules under test compared with each
  other, or a closure through the module's own helpers, is a consistency check, not an oracle.
- Independence means a different algorithm, specification source or author, and preferably two of them. When the fix
  was written with an AI assistant, an oracle the same assistant wrote counts as an independent kind only with one of
  four bases (maintainer decision, 2026-10-20): **locator**, its formula or rule cites a located source (paper,
  equation, table or page; a review section alone is not enough) that was read and is recorded in the repository;
  **third-party**, its expected values come from another implementation's own algorithm (scipy.stats, SymPy, ArviZ,
  pyhf, pathlib, Python's decimal rounding), not from a library evaluating a formula the assistant wrote;
  **exhaustive**, an enumeration over a stated finite domain; **person**, a person checked it and the record says so.
  Each counted kind is recorded in its entry's `independence` list (kind, test, basis, detail);
  `tests/tools/test_scifix_ledger.py` checks it. A `locator` record also names its source and located claim
  (`source_id`, `locator_id`: a string, or a list when it rests on several) in `docs/evidence/scifix-sources.json` and
  `scifix-claims.json`, the core/evidence format (index `scifix-index.md`); the source must be read at `page` or
  `full-text`. Every record states what its oracle test imports, `requires: {"core": [...], "backend": [...]}` (core:
  `requirements-core.txt` and sympy's mpmath; backend: pyhf, arviz, pdg, torch, xgboost, sklearn,
  uproot, awkward, pyarrow), and each backend
  must be locked by a required CI gate and installed and required by `ledger-evidence`.
  `tests/tools/test_run_required_backends.py` checks this in every pull request, and that `requires` names every such
  package that the oracle test imports, looks for or names in a skip reason. `python3 tools/run_required_backends.py --from-ledger --no-skips` runs every
  oracle node and classifies each one that does not pass: a missing core dependency is an environment error, a
  missing backend leaves the evidence unverified, any other failure means the evidence does not hold. The weekly
  `ledger-evidence` jobs of `statistics-validation` run it in parts with every backend installed.
- Kinds: **analytic**, an expected value derived in closed form; **independent implementation**, a different algorithm
  computing the same quantity; **symbolic**, a computer-algebra derivation; **published**, a value printed in a source;
  **exhaustive**, every case of a stated finite domain. Invariants, closures and behavioral checks are evidence, not
  independent kinds.
- A parent record from an adapted parent tree is D2 when the adaptation only adds modules the test imports (new in the
  fix) or guards an import, never the code under test, and the record says so. Copying the evidence test files
  (with their fixtures and test helpers) into the parent tree is the method, not an adaptation.
- Tolerances are fixed before the first run and justified (precision, grid step, Monte Carlo error); a failing
  check is never repaired by widening its tolerance.
- A negative control that emulates the pre-fix behavior inside the test is correctness evidence; it is not a parent
  record.
- Evidence that skips (an optional backend, the slow tier) is unverified, not passed: list such modules in the gate
  that requires the backend (`tools/run_required_backends.py`), or run them in the release gate.
  The required CI gates: `stats-backends` (pyhf, ArviZ, NumPy, hypothesis), `pdg-cross-check` (pdg),
  `torch-backend` (the hep-ml modules with PyTorch tests and those that only need the table packages; torch, pyarrow
  27.0.0, uproot 5.7.9, awkward 2.16.0 and PyYAML 6.0.5 pinned; `tests/tools/test_pyproject.py` checks that
  every such module is listed) and `bdt-backend` (the modules with xgboost or scikit-learn tests: `train_bdt.py`,
  `export_bdt.py` and the analysis-to-paper BDT path, with the `bdt` extra pinned, xgboost 3.4.1 and scikit-learn
  1.9.1 plus scikit-learn's joblib, narwhals and threadpoolctl, and with the same table packages and pyhf 0.7.6;
  `tests/tools/test_pyproject.py` checks that every such module is listed and that the pins lie in the extra's ranges;
  a scikit-learn skip reason names `sklearn`, the import name the gate matches). The unpinned `optional (torch-cpu)`
  job is an early warning for new PyTorch releases: when it passes on a newer one, bump the `torch-backend` pins.

Record each correction in `docs/evidence/sci-fixes.json` and in `VALIDATION.md` with one row per evidence test.
The ledger is written without indentation (`json.dumps(ledger, indent=0, ensure_ascii=False)` and a line end), so that it stays below the
2 MiB that `tools/check_packaging.py` allows for a file; `git diff -w` shows the changed records.
The ledger entry carries the D axis as data: `commits` (`parent`, `fix`, `follow_up`: full 40-character hashes),
`parent_records` (`test` as file::Class::method; `parent` fail, pass, error or skip; `fix`; `failure` assertion,
error or null; `env`; `adapted_parent`, with `adaptation` only when true, `adds new modules` or `guards an import`;
`validation`, the VALIDATION.md section that holds the row; `requires` as for independence records) and `mutants`
as VALIDATION records them (`function`, a path or path::name; `mutation` revert or other; `killed_by`, the tests;
`detail`); `evidence_tests` lists the nodes of both. `tests/tools/test_scifix_ledger.py` recomputes D2 and D3 from
these records. One entry is one fix: an entry that bundled several is split, and its id stays as a tombstone in
`superseded` (`id`, `superseded_by`, `note`); advisories name the new entries.
The ledger's `changelog` names where the fix shipped: `{"kind": "release", "release": "X.Y.Z"}`, `{"kind": "audit",
"name": ..., "release": ...}` (a release section's audit subsection), or `{"kind": "unreleased"}` until the release
(an optional `detail` gives the item label); the release is a CHANGELOG section and, when an advisory names the entry,
the advisory's `fixed` release; an unreleased entry's advisory range is still open. An S1 or S2 entry is named by an
advisory or carries `advisory_waiver` `{reason, decided}` (for example: only the status of input that produced no
result changed). `regression_of` lists the entries whose fix introduced this defect; `scifix_advisories.py check`
warns when an advisory's `introduced_commit` is another advisory's `fixed_commit` until a person confirms the link
there (merge and squash commits can make it misleading; an over-correction inside one entry is a follow-up commit,
not a regression). A sci-fix that changes input normalisation (separators, signs, leading zeros, fractional parts,
path segments) comes with a property or exhaustive test, and its PR description lists the other callers of the
changed function and whether their input range changes (maintainer decision 2026-10-22, after SFA-2026-002 and
-003).

| Evidence test (file::Class::method) | Oracle kind | Parent commit result | Fix commit result | Skipped? | Environment |
|---|---|---|---|---|---|

A combined count ("8 of 20 fail") or before/after values without the tests is D1. Evidence files live inside the
plugin; an artifact outside it cannot be rerun.

Older records (VALIDATION.md, commit messages) name test folders as they were then; the history is not rewritten.
Under `tests/skills/`: `physics_ml/` is now `hep_ml/`, `detector_response/` is `hep_detector/`, `hep_analysis/` is
`hep_measurement/`, and `research_communication/` and `hep_communication/` are `hep_authoring/` (literature tests:
`hep_citations/`). A parent record names the path at the fix commit, where its test ran.

**Advisories (shadow mode).** A sci-fix that changed a released number or verdict gets an advisory,
`docs/evidence/advisories/SFA-YYYY-NNN.json` (numbers never reused; `README.md` there lists the gaps; OSV
`published` and `modified` UTC timestamps; format `hep-research-scifix-advisory/2`, provisional; the scan reads `/1` for one more release), for people who
hold results made before the fix. It names the ledger entries instead of repeating the evidence, gives the affected
plugin files and an OSV `SEMVER` range (`introduced`, then `fixed` or `last_affected`; no closing event while the fix
is unreleased, with `database_specific.fixed_commit`), the scientific impact apart from the range (`observables`,
`bias`, `trigger`), which artifacts it touches (`applies_to`, below) and a `remedy`. At the release that ships a fix, add its `fixed` event. `tools/scifix_advisories.py`:
`check` validates every advisory against the ledger, the plugin tree and the release manifests
(`tests/tools/test_scifix_advisories.py` runs it): X.Y.Z versions, no two events at one version, each `fixed` above
its `introduced`; a `fixed` release changes an affected file against the release before it; an `introduced` release
that already held an affected file states `database_specific.introduced_basis`; artifact types from the contracts'
vocabulary; and match conditions that discriminate. `applies_to.match` is OR over groups, AND within a group, of
conditions `{path, op, value | values, unknown_before}`: `path` joins envelope keys with `.` and `[*]` expands a list
(`extension.tools[*].name`); `op` is `exists` (present, not null and not a missing marker), `eq`, `in` or `regex`. A
condition is undecided when the artifact cannot show it: a trace path (`provenance.code_paths`, `code_tags`) on an
artifact without that field (written before contracts 3.5.0), or a `contract_version` below `unknown_before` (the field
did not exist yet). A group that holds makes the artifact affected; when none holds and one is undecided, or when
`match` is `[]` (no field can show that the affected code ran; `match_basis` says why), it is possibly affected (no
trace), named by `no_trace`. Every group needs a discriminating condition: anything but `exists` on a top-level
extension key that every artifact of a listed type carries. Write conditions from what the affected code writes into
the artifact; the trace holds the code the writer's process loaded, plus a core/stats CLI's own trace when
`result_artifact.py` wraps its output (a training asset runs elsewhere and is not traced). When the affected code writes output that is no artifact, give `applies_to.outputs` (`producer` files and
`how_to_recognize`); the scan lists it apart, and `artifact_types` may be `[]` when no artifact can show the code ran.
`affected` lists the releases in range that hold an affected file,
from `release-manifests/` (a file moved between skill folders is found by its path below the folder); `scan
PROJECT_DIR` reports, read-only, which of a project's artifacts an advisory touches, with the release that made each
(`digest-consistent`, formerly `verified`, when the `versions.plugin_release` digest equals that release's manifest;
claimed; or unknown; a build between releases claims the last release, so it is only possibly affected). Per
advisory the scan decides in order: `outputs` are listed apart (`outputs_not_artifacts`); then the artifact type,
the match (affected, or possibly affected (no trace)), the release range, and
whether that release's manifest holds an affected file; a missing marker (`unknown`, `not-applicable`, `not-provided`) in
a key is absent, not a sign that the code ran. Shadow mode: the scan exits 0 whatever it finds and blocks nothing.

**Execution trace (contracts 3.5.0; maintainer decision 2026-10-22, revising "no `provenance.producer` field").**
Its premise, that the artifact type and extension keys show which code path ran, did not hold: eleven advisories keyed
on fields every artifact of the type carries, and eight affected scripts write no artifact at all (sci-fix improvement
plan F-01, F-02, F-27). An envelope writer adds `**trace.provenance()` (`contracts.trace`, implemented in `core/trace.py`) to `provenance`:
`code_paths`, the plugin `.py` files loaded when the envelope was written (loaded, not executed; the test suite left
out), and `code_tags`, the tags that shared functions named by an advisory set with `trace.tag()`, cleared per envelope.
Code that runs in another process is not in the writer's own trace. The core/stats CLIs print theirs as `trace`
(`{code_paths, code_tags}`) in their JSON output, and `result_artifact.py` joins it to the statistical-result it
writes; a training asset or another subprocess is not traced, so an advisory about such code matches on fields
that code writes, or says that no field can show it. Artifacts older than 3.5.0 carry no trace.

## Rerunning comparisons and examples

Each example writes reproducible output with its seed and tolerances; run `python3 examples/<name>/run.py`
from the plugin root (each takes `--help`; where an example draws random numbers, the seeds are in its `run.py` or in the specifications or records that it reads, and some reports repeat them). The researcher journey each one exercises:

| Example | Journey |
|---|---|
| `examples/ams-flux-ratio/` | J1 |
| `examples/detector-resolution/` | J2 |
| `examples/collider-angular/` | J3 |
| `examples/qed-prediction/` | J4 |
| `examples/theory-comparison/` (run after B and C) | J5 |
| `examples/published-comparison/` (run after `qed-prediction`: it copies that output's plugin version) | J6 |
| `examples/recasting/` | J7 |
| `examples/local-partition/` | - |
| `examples/zdc-synthetic-ecal/` | - |
| `examples/batch-partition/` (fake Slurm and HTCondor schedulers) | - |
| `examples/end-to-end-sample/` | - |
| `examples/unfolding-coverage/` | J3 |
| `examples/analysis-to-paper/` (E-4: score, cut, template fit, result artifact, rendered macros, draft, HEPData; `--with-bdt`, `--root-python` optional) | - |
| `examples/bc-fragmentation/` (E-1: coupled feed-down, survival in material, species-migration blocks, joint fit) | - |
| `examples/multi-era-fit/` (E-3: two eras, collection time, era responses, split consistency, joint fit, S2 projection) | - |
| `examples/pbar-p-curvature-offset/` (E-2: a curvature offset in one era, its ratio shift, its ledger entry and its fit) | - |
| `examples/stats-benchmarks/<name>/` (hep-statistics audit benchmarks: `coverage-grid`, ...; `--toys` sets the budget) | - |
| `examples/geant4-thin-silicon/` (offline replay of recorded Geant4 11.4.3 runs; `--live` reruns them) | J14 |
| `examples/design-minimal-spectrometer/` (offline replay of the recorded J15 campaign; `live.py` reruns it; exit 2, refused, when `recorded/` lacks F4 study records) | J15 |
| `examples/design-search-j16/` (searches on Examples A and B; offline replay of the recorded Example A confirmation; `live.py` reruns it) | J16 |
| `examples/trigger-space-spectrometer/` (3-of-4 coincidence with a veto, live time per orbit bin, two wrong objectives as mutations; `--with-samples` also writes the event samples) | J17 |
| `examples/trigger-collider-two-level/` (joint against sequential design of a two-level menu and the offline cuts, incremental path) | J17 |
| `examples/trigger-streaming-reduction/` (software reduction of a self-triggered readout, efficiency from unreduced slices and from injection, burst monitor) | J17 |
| `examples/reconstruction-tracking/` (T07: generate, find and refit through the ACTS wrapper; offline replay of a recording made by the T07 build job on its Slurm node, not on E2, where ACTS is not installed; `--live` with the built programs reruns it) | - |
| `examples/reconstruction-calorimetry/` (T08: generate a few t08-grid/1 events, reconstruct with the calo-cluster development binding, check the product; offline replay of a recording made by the T08 job, since the frozen generator is outside the repository; `--live --generator` reruns it; its expected readings are stated in `run.py`'s module text) | - |
| `examples/reconstruction-photon-likelihood/` (T09: generate a few t09-sphere/1 events, fit them with the photon-likelihood development binding (multistart, then topology), check the product; offline replay of a recording made by the T09 job, since the frozen generator is outside the repository; `--live --generator` reruns it; its expected readings are stated in `run.py`'s module text) | - |

`tests/examples/` compares a fresh run with the
committed output. When a change alters a committed number, explain why in the commit, regenerate the output, and
record the old and new values; a change beyond the declared tolerance is a breaking change.

**Regenerating outputs.** Neither a release nor a contracts bump regenerates committed outputs: a committed output keeps the
plugin and contracts versions that wrote it, as provenance, and the comparisons ignore them (`tests/_outputs.py`,
`make_artifacts.py --check`) while still comparing everything else, numbers within each test's tolerance. An output may be
older than the contracts within the same major version, never newer. A contracts bump updates fixtures and templates, which
state the current contract. So a version bump needs no reference machine, and the tests pass on macOS and Linux. Regenerate only when a change alters a committed result: rerun the seven
`profiles/theory/*/scripts/make_artifacts.py` and the affected examples, in the order of the table above
(`qed-prediction` before `published-comparison`).
- Run them on any machine with `HEP_RESEARCH_REPRODUCIBLE=1` (`core/repro.py`; author decision 2026-12-02, H-XPLAT).
  Under the switch the hep-detector design tools (the nine whose stdout `evaluate_design.py` stores), the example
  writers that recorded a host or full-precision floats (`bc-propagation-fit`, `ml-classifier-to-inference`), the
  theory `make_artifacts.py` and the `derive.py` that record an environment, and `tests/contracts/design_fixtures.py`
  round floats to 12 significant digits before they are used, written or hashed, and record no host (python `"3"`,
  platform and package versions `"reproducible run (not recorded)"`). The example `run.py` scripts that depend on it
  turn it on themselves (`repro.on()`); for the theory scripts set it on the command line. A normal run (switch
  unset) keeps full precision and the real platform: nothing changes for users.
- Rounding gives the same bytes on most hosts, not on every one: two C libraries whose last bits straddle a rounding
  boundary write neighbouring 12-digit values. So `tests/examples/` compares numerically (`tests/_outputs.py`
  `numeric_differences`: structure, words and integers exact, floats within 1e-12 relative, plus one step in the
  12th digit only when both are 12-digit values (unrounded outputs keep a true 1e-12), printed floats inside strings
  token by token; a test keeps its own looser tolerance where it states one), and the
  same-host determinism tests (the sha256 of two fresh runs) stay byte for byte.
- Exceptions, kept as they are: the job-of-record examples `reconstruction-tracking`, `reconstruction-calorimetry`
  and `reconstruction-photon-likelihood` (their `run.py`, tests, the adapter assets their record tests pin and the
  `%.17g` T07 writers) replay what their jobs wrote and keep their byte pins; `recorded/` folders are replayed, never
  re-recorded, and keep the host strings they were recorded with (the J16 sources' run records, the Geant4 build
  record, work paths); `theory:cr-secondary-ratio`'s `make_artifacts.py` writes full precision even under the
  switch, because its provider test pins `bc-benchmark.prediction.json` at rel 1e-12 against a full-precision
  recomputation (author decision 2026-12-02). Regenerated on another host, that file moves in the last digits: do
  not commit it for that alone.
- Do not export `HEP_RESEARCH_REPRODUCIBLE` for test runs: set it only for the command that regenerates. The test
  package clears it on import (`tests/__init__.py`) and the tests that need it turn it on themselves, but scripts run
  outside that package (profile suites, ad hoc checks) would see it.
- The (1 +- 1e-12) margins of `contracts/design.py` are smaller than one rounding step (up to 5e-12 relative); why
  none is crossed by the committed examples, and which check a future tool could flip, is in `core/repro.py`.
- Accept the diff only if every changed line is explained by the change, and no PNG changed without a reason.
- The same applies between releases to a script whose code hash is recorded in committed outputs (for example
  `check_geant4_study.py` in the `geant4-thin-silicon`, `design-minimal-spectrometer` and `design-search-j16` study
  records, or a design tool in the design examples and the design fixture): regenerate those examples with the
  change, under the switch.
- Run `tools/check_relocation.py` with `TMPDIR` on a local disk with no `.git` or `hep-research.project.json` above
  it: on a network home, temporary-folder cleanup and the sticky-directory test fail, and the name extractors refuse a
  folder inside a project.
- Upload package. The zip is `git archive HEAD:plugins/hep-research`, thinned by the plugin's `.gitattributes`:
  `tests/` is `export-ignore` except the files shipped code reads at run time, each listed with `-export-ignore` and
  its folders (maintainer decision 2026-11-14); `docs/dev/`, `contracts/fixtures/` and `adapters/geant4/tests/` are
  left out whole, and only the newest 30 release manifests ship (author decisions 2026-12-01). Measured on 2026-12-05
  at the upload-package change (base 0.74.0) the zip held 3,592 entries (3,111 files) and 62.3 MB, so about 1,400
  entries and 137 MB of room were left; before it, 4,980 entries and 101.2 MB. Each release manifest is about 0.9 MB,
  but the window keeps the shipped manifests near 28 MB. Keep the README's "(about N files, X MB uncompressed)"
  statement within `tools/check_packaging.py`'s 10 % of the measured zip; the check also fails above the documented
  upload limits (5,000 files, counted with their folders, or 200 MB), when a shipped reference into a left-out tree
  (`tests/`, `docs/dev/`, `contracts/fixtures/`, `release-manifests/`, `adapters/geant4/tests/`) does not resolve in
  the zip, and when the release-manifest lines of `.gitattributes` are not the window (`manifest-window`).
  `tests/tools/test_shipped_links.py` checks that every relative Markdown link in a kept file resolves in the zip.
- A file under a left-out tree that shipped content needs moves out of it, with `git mv` and a one-line pointer at
  its old place when records cite it (a fixture that tests read by path is copied out instead, with a test that the
  copy equals it; a registered record is extracted with its hash, as the S6 and S7 card extracts are). When shipped
  code starts reading a new file under `tests/`, add it to the kept list. A shipped file never links to a left-out
  path; it may name one as plain code text, marked as a development record in the source repository, or as
  provenance.
- Release step for the manifest window: before generating the new manifest, add the new version's
  `/release-manifests/X.Y.Z.json -export-ignore` line at the end of the block and drop the oldest;
  `tools/check_packaging.py` prints the expected lines (the window counts the version in `plugin.json`, so it is
  right before the manifest exists). Generate `release-manifests/X.Y.Z.json` last, after the VALIDATION release
  check and any README change, and verify it on a `git archive` export.

## Validation record

Append each evidence section at the end of `VALIDATION.md`, the current volume, in the existing format. Older sections
are in `docs/validation/VALIDATION-vol<N>.md`, oldest first; the index at the top of `VALIDATION.md` links each volume
and lists its section names (maintainer decision 2026-12-07, "Split into volumes"). Sections are never rewritten.
Every file of the record stays under the 2 MiB per-file limit of `tools/check_packaging.py`: when `VALIDATION.md`
nears it, move its sections, whole, in order and verbatim, into the next volume, add that volume and its section names
to the index, and keep the preamble between the `validation-volumes` markers. Code that searches the record reads it
through `tools/validation_volumes.py` (`text()` for the whole record in order, `file_with_section()`), not through
`VALIDATION.md` alone; `tests/tools/test_validation_volumes.py` checks the sizes, the index, and that the volumes
followed by `VALIDATION.md` begin with the record as it was before the split.

## Evidence ledgers

Update sources and claims through the ledger files, keep ids stable (renaming an id is breaking), set the
verification date to the day the source was read, then run `core/evidence/ledger.py` and regenerate the index with
`core/evidence/render_index.py`.

## Schema migration

Contracts carry `CONTRACTS_VERSION` (`contracts/__init__.py`) and each artifact records the plugin, contract and
profile versions it was written with. Adding an optional field or vocabulary term is a minor change. Removing or
renaming a field, changing a default convention, or tightening a rule so old artifacts fail is a major change and
needs: a converter that rewrites old artifacts with explicit refusal codes for what it cannot convert, valid and invalid
fixtures in `contracts/fixtures/`, and an entry in the changelog of the release.

Readers apply a version policy (`contracts/validate.py`, since 2.1.0): a newer major is an error; a newer minor is a
warning, or an error with `--strict-versions` or in protected mode (`--protected`, or a project with
`agent_policy`); `versions.contracts` must equal `contract_version`; an unknown entry in
`required_capabilities` is an error (add new capabilities to `contracts.KNOWN_CAPABILITIES` when a reader implements
them). `contracts/dependencies.py` validates every source the same way. Skill names (contracts 3.0.0): only the names in
`contracts/skill_names.py` (`SKILLS`) and `contracts/schemas/skill_names.json` are valid. A name retired in 0.17.0 (the
deprecated aliases of the 0.11.0 rename and the 0.16.0 split) in `provenance.producer_skill`, `handoff.to_skill`, an
extension `handoff` or a profile's `related_skills` is an error, `skill.unknown_name`, whose message says to migrate the
file with hep-research 0.16.x (its `contracts/migrate_skill_names.py`); any other unknown `handoff.to_skill` is the same
error. The retired names are kept only as SHA-256 hashes; `tools/check_retired_names.py` fails on any maintained file
that spells one (history files excepted), in the plugin and in the repository's `evals/` folder (its dated run records
excepted). When a skill is renamed, keep the old name as a deprecated alias for at least
one release, with a migration tool, before retiring it in a major contract version. Artifacts record the code identity in
`versions.plugin_release` through `contracts/identity.py`; older artifacts lack it and their identity is unknown.

Moved core modules (user decision 2026-12-20, FUP4-R3B). When a module under `core/` moves to another package, its old
path stays for at least one release as a `sys.modules` alias: importing the old path gives the new module itself (the
same object, so attributes, patches and state are shared) and issues one `DeprecationWarning` that names the new path.
Every in-tree caller is re-pointed to the new path in the same change, so normal runs give no warning; only files that
may not be edited without their owner's approval (for example the protected simcal gate harnesses) keep the old path,
listed in the moving package's tests. The CHANGELOG entry names the old and new paths; removing an alias is a separate,
announced change. First use: `core/simcal/{likelihood,fit,closure}.py` -> `core/simulator_inference/`
(`core/simcal/engine.py`, moved in R3b, is an alias of the same kind without the warning).

Communication records come in two formats. A legacy record (claims with `result_ref` and a status) stays valid and
readable; project resolution (`contracts/communication_project.py`) reports it as *limited traceability*: only the
envelope inputs resolve, no claim is linked to an evidence edge, an occurrence or an assessment, and the record is
never called fully traced. The traceability format is selected by `required_capabilities:
["communication:traceability-v1"]` with `traceability_version: "1.0.0"` in the extension; there is no automatic
migration, because the ids, evidence locators, read events and verdicts it needs are facts a reader supplies, not
values a converter may invent. A legacy record is migrated by writing a new record in the traceability format next to
it, with deterministic local claim ids and every unknown mapping left in `unresolved_inputs`.

## Versioning

SemVer for the plugin (`.claude-plugin/plugin.json`), contracts, core (`core/__init__.py`), each profile and each
ledger. A profile states the core and contract ranges it supports (`compatible`); the registry check rejects an
incompatible pair. Projects pin a plugin range in `hep-research.project.json`.

## Adapter changes

Follow `docs/adapter-authoring.md`: bump the adapter version, rerun its tests in the declared environment, update
`adapter.json`, `VALIDATION.md` and the capability matrix.

## Adding a topic

A topic is a reference page, a script, or both, in a skill. `tools/check_wiring.py` (run by `run_all_checks.py`
without `--since`) checks the hand-kept lists it must enter: every page one step from the `SKILL.md` Resources table
or the entry reference's routing part, or two steps through a hub registered in `tools/wiring_known_gaps.json` (R1);
the CLI dictionaries of `tests/skills/test_cli_robustness.py` (R2); the counts in each skill README (R3); and, with
`--since`, the CHANGELOG and the capability-matrix row of each new capability id (R4). It exits 1 only on a gap that file does not list; the file only shrinks.

1. Add the page or script.
2. Run `python3 tools/check_wiring.py --since <base>` (the commit you started from).
3. Following its report, add a Resources row or a link in a registered hub page (prefer the hub: the entry
   reference counts towards the 25,600-byte quick-load budget, and its routing part towards the 4 KB soft limit;
   never change the first row of a Resources table), the README count, the script's entry in `MISSING_FILE_ARGS` or
   `NO_INPUT_FILE`, and a CHANGELOG line under `## Unreleased` (a capability-matrix row only for a new id in
   `docs/capability-map.json`; the row names the id in back-ticks). A page that routes one topic may be registered as a hub when it is itself one step
   away. A moved page leaves a pointer titled "... (moved)" for one minor release; record the release that removes it
   under `pointers`.
4. Regenerate: `python3 tools/reference_inventory.py`, `python3 tests/routing/make_cases.py`, and
   `python3 tools/capability_map.py --write` when the capability map changed.
5. Run `PYTHONDONTWRITEBYTECODE=1 python3 tools/run_all_checks.py --part static` (about 50 s) and the affected unit
   tests; `python3 contracts/rule_registry.py impact <path> ...` shows what CI will run for the changed paths.

When a fix clears a known gap, delete its entry (`tests/tools/test_check_wiring.py` fails on a stale one).

## Routing

`tests/routing/cases.json` is generated by `tests/routing/make_cases.py`; `tools/check_routing_static.py` checks it
against the descriptions. A change to a skill description should be followed by a live routing run (paid model
calls, run only with approval); the G5 record in the source repository shows how it was done.

The [capability map](capability-map.md) is edited in `docs/capability-map.json`; regenerate its table with
`python3 tools/capability_map.py --write`. A domain outside v1 on the map needs a limited-support routing case routed to
its owner, which `check_routing_static.py` checks.

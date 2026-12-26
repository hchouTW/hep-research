# hep-research Architecture

Status: M1, 2026-10-02. Responsibilities here are fixed; file names may still move before G1 approval.

## 1. Components (v1)

| Component | v1 | Why |
|---|---|---|
| Skills | Eight core skills under `skills/` (the former communication skill was split into hep-citations and hep-authoring in 0.16.0) | Description-routed entry points; plugin namespace `hep-research:<skill>` `[Confirmed]` (host fact 3) |
| Shared resources | `core/`, `contracts/`, `profiles/`, `adapters/` read on demand via `${CLAUDE_PLUGIN_ROOT}/...` | The whole plugin root is installed as one cached directory `[Confirmed]` (host fact 4), so no per-skill copies are needed |
| Commands | None | Skills supersede commands `[Confirmed]` (host fact 8); D10 |
| Hooks, MCP servers, background processes, required subagents | None | No implicit activity; handoffs are files. The independent review (hep-authoring, docs/dev/decision-independent-review.md) keeps this: the plugin dispatches and requires no subagent; the author agent passes a fixed message to agents through the host's own mechanism |

## 2. Ownership

Core skill ownership and contested-topic resolution are restated per skill in each `SKILL.md` ("Owns", "Never", handoff table). Implementation stewards for shared code are in `core/OWNERS.json`:

| core module | Steward | Status |
|---|---|---|
| kinematics | hep-theory | implemented |
| stats | hep-statistics | implemented |
| blinding | hep-computing | implemented |
| evidence | hep-citations | implemented |
| interpreter_guard | hep-computing | implemented |
| hostcaps | hep-computing | implemented |

Admission rule: code enters `core/` only when more than one top-level component uses it; experiment and theory-domain specifics never do.

## 3. Layers and directions

```text
core/                 -> core (+ stdlib, numpy, scipy, matplotlib, sympy)
contracts/            -> contracts, core (+ same environment)
skills/<s>/scripts    -> core, contracts           (never another skill)
profiles/<p>          -> core, contracts, declared depends_on profiles
adapters/<a>          -> core, contracts
examples/ tests/ tools/ -> anything
```

`[Proposal]` refinement: `contracts/` may import `core/` (the registry checks `core.CORE_VERSION`), while `core/` never imports `contracts/`, so `core/` stays the lowest layer.
Enforced by `tools/check_layering.py` (AST imports + text scan + schema scan + steward check); negative fixtures in `tests/tools/test_check_layering.py` (T23). Experiment and theory selection are independent axes (0/1/many each) in the project config; there is no global experiment or model field.

## 4. Contracts (single canonical location: `contracts/`)

| Piece | File | Notes |
|---|---|---|
| Vocabularies | `contracts/vocab/core.json`, `contracts/vocab.py` | levels, normalization kinds (no collider-only default), quantity types, bin semantics, statuses, derivation statuses, uncertainty kinds, missing markers (`unknown` / `not-applicable` / `not-provided`), convention keys, evidence statuses, verification levels, capability statuses. Profiles extend only with namespaced terms. |
| Observable spec, binned data, conventions block | `contracts/schemas/common.json` | Shared by measurements, predictions and dataset records |
| Envelope | `contracts/schemas/envelope.json` | Versions, bindings, provenance, status labels, inputs (with their statuses), handoff, unresolved inputs |
| Typed extensions | `contracts/schemas/ext_*.json` | measurement-spec, response, theory-spec, prediction, dataset-record, comparison-spec, statistical-result, ml-artifact, computational-run, communication, literature-record (contracts 2.13.0), design-spec, design-candidate, design-evaluation (contracts 3.11.0), trigger-design (contracts 3.38.0) |
| Validator | `contracts/validate.py` | Schema subset engine (`contracts/schema.py`) + semantic rules (status propagation, double-counted corrections, auto-Gaussianized envelopes, paradigm completeness, synthetic labelling, theory independence) |
| Registry and profiles | `contracts/registry.py`, `schemas/registry.json`, `schemas/profile.json` | Two-tier registry, templates, compatibility, escape and cycle checks |
| Project config | `contracts/project.py`, `schemas/project_config.json` | Resolution order, local profiles, pins, overrides with provenance |
| Data release manifest | `contracts/release_manifest.py`, `schemas/release_manifest.json` | Sidecar (own `manifest_version`); custodian-side checks of content bytes, approval binding, release-ID reuse, revocation freshness and destinations, key-like parameters and destination wildcards, plus custodian options (code digest, destination sets, release history, sealed-value scan); passing releases nothing. Architecture and deployment: `docs/protected-data-architecture.md`, `docs/deployment-model.md` |
| Attestation | `contracts/attestation.py`, `schemas/attestation.json` | Sidecar (T4.5); capability, review and lifecycle axes reported separately; reviews bind the bundle, scope and evidence digests; no combined verdict, nothing authorized |
| Recipe semantics | `contracts/recipe_semantics.py`, `schemas/operator_semantics.json`, `schemas/recipe.json`, `semantics/` | Operator-semantics tables for bounded recipes (T4.6); kind chaining, ordering, repeated corrections across steps and upstream artifacts, keyed by the R4 correction key (target scope, calibration, variation, stage) when given, completeness, table digest binding |
| Tool contracts | `contracts/tool_contract.py`, `schemas/tool_contract.json`, `tool_contracts/` | Machine-readable inputs, outputs, units, failure states, capabilities and purposes per tool operation (T4.7), compared with the tool's command line; scope coverage. Contract 1.1.0 (contracts 3.11.0) adds positional arguments, config-file fields and the per-operation `design` block: `fidelity`, `figures_of_merit[]` with `id`, `better` (smaller or larger), `unit`, `bound` (optimistic, conservative or estimate, or pieces with `when` conditions), `denominator` (field: number or string), `value` (`path`, or `by_denominator` with `paths`), `uncertainty` (`path` or `relative`, with `coverage`, `interval`, `distribution`), `inputs[]` (`input`, `from`: a `parameter` by subsystem role, a `budget` quantity and field, `denominator`, `species` (with `of`), `upstream`, `const`, `sum`/`product`/`quotient`/`list`/`span`, `object`/`zip`, or `config` for a generated config file; `direction` for upstream-fed inputs), `free_inputs`, `operation_args`, `validity[]` (conditions on an `input`, a `denominator` field, `output_ge`, `upstream_bound`), `required_upstreams`, `assumptions` (key names fixed, OQ-06) |
| Design verdicts | `contracts/design.py`, `rules/design_adequacy.json` | Detector system design (contracts 3.11.0): compliance verdicts, aggregation, maturity, staleness, screening, comparison basis and gate flags derived from design-spec, design-candidate and design-evaluation artifacts, their computational-runs and the tool contracts (18-row verdict table, bound combination, contract recomputation of every input); the adequacy table holds per figure of merit the screening and compliance fidelity, minimum uncertainty and coverage CL (initial default until physics review; passes reported provisional). Evaluation uncertainty fields (OQ-06): `uncertainty` {`minus`, `plus`, `coverage`, `interval` central or one-sided, `distribution` gaussian, non-gaussian or exact}. Decision records outside artifacts_dir with `--decisions` (OQ-13). From M2 an evaluation binds its candidate with `inputs[].binding: "parameters"` and `parameter_digest` (stale only when a parameter it read changes); F4 evaluations are checked against the study record and the geometry mapping `rules/design_geometry.json` (schema `schemas/design_geometry.json`); the ranking on expected precision follows CHN-06. From M3 the review axis is set only by a valid human design-baseline (H4) record whose report equals the recomputed one (MAT-04, MAT-05 exclusions in the adequacy table), and F5 evaluations decide only after a human measurement-acceptance record (DEC-06) |
| Trigger design | `contracts/trigger_design.py`, `schemas/ext_trigger_design.json`, `schemas/trigger_rate_table.json` | Rules TD0 to TD13 of a trigger-design (budget verdicts are derived, never read from the file); `check` adds the project-level parts (rate-table file, registration before the search, evidence ids, exposure and blinding); `rate-table` validates a `trigger-rate-table/1` file (contracts 3.38.0) |
| Evidence | `contracts/evidence.py`, `schemas/evidence_*.json` | Profile-qualified IDs; verification date distinct from publication and current dates |
| Comparison gate | `contracts/comparison/` | `gate.py` (observable, level, unit, convention and transformation checks), `conventions.py`, `composition.py`, `combination.py`, `model_set.py` |
| Context stanza | `contracts/stanzas/context-resolution.md` | Inserted into each SKILL.md by `tools/build_stanzas.py`; drift fails the checks |

Serialization (D6): JSON, stdlib-parseable. The strict-YAML subset reader is used only by the AMS-02 profile (`profiles/experiments/ams-02/scripts/yaml_subset.py`).

## 5. Versioning

SemVer for plugin (`.claude-plugin/plugin.json`), contracts (`contracts.CONTRACTS_VERSION`, one version for every schema family; `contracts/vocab/core.json` repeats it), core (`core.CORE_VERSION`), the project config (its own `schema_version`), each profile, and each evidence ledger. Breaking (major): removing or renaming fields, changing a convention default, changing numerical results beyond declared tolerance, renaming evidence IDs. Every artifact envelope records plugin, contract and profile versions.

## 6. Runtime mechanics

- Skills reference shared files as `${CLAUDE_PLUGIN_ROOT}/...` (resolved inline in skill content, host fact 4).
- Scripts locate the plugin root from `__file__` (`Path(__file__).resolve().parents[N]`), never from cwd; outputs go to an explicit directory outside the plugin.
- Interpreter guard: every skill script (`tools/skill_scripts.json`, generated by `tools/skill_scripts.py` from the
  skills' text) starts, after its docstring and any `from __future__` import, with a fixed block inserted by
  `tools/insert_interpreter_guard.py`. Under `__main__` only, it sets `sys.dont_write_bytecode`, puts the plugin root
  (`parents[N]`) on `sys.path` and calls `core.interpreter_guard.guard()`; a copy outside the plugin skips it on
  `ImportError`. Rules: below `MIN_PYTHON` (3.13, equal to `requires-python`) exit 2 with one stderr line, or one
  `os.execv` to `HEP_RESEARCH_PYTHON` when it is an absolute path to an executable whose file and folder the account
  cannot write, not as root and without `--protected` (marker `HEP_RESEARCH_GUARD_REEXEC`: a second old interpreter
  exits 2, never loops); on Windows, exit 2 without UTF-8 mode; the marker is removed before the script runs, and
  nothing goes to stdout. Batch jobs never receive the two variables (`core/partition/executors.py`
  `passthrough_problems`, `bundle.freeze`). `tests/tools/test_python_compat.py` checks that every listed script carries
  the block in its place with the right `N` and parses as Python 3.9; on a merge conflict in a listed script, rerun the
  insertion script rather than editing the block. Exempt: `find_python.py` (must run on an old `python3`) and the
  self-contained templates users copy out. Removal condition: drop the block (and the insertion script) when the
  default `python3` on every supported macOS release is at least `MIN_PYTHON`.
- Project state lives in the researcher's project (`hep-research.project.json`, `artifacts_dir`); `contracts/project.py` rejects local profiles or artifacts inside the plugin.

## 7. Loading budget (measured)

Budget since the upgrade plan v1.3 (B-01, 2026-10-17): each SKILL.md has a 12,288-byte target (a warning, which
`tools/budget_exceptions.json` may waive) and a 16,384-byte and 500-line hard limit (never waived); a description is
at most 1,024 characters ([Agent Skills specification](https://agentskills.io/specification)); the registry is at
most 3,072 bytes. Earlier measurements against the former 8,192-byte budget:

`tools/measure_entrypoints.py` on 2026-10-08 (0.3.0): seven SKILL.md files 5,602–8,185 bytes each (budget 8,192), descriptions 765–990 characters (working budget 1,024), registry 1,240 B, host estimate **~2,205 always-on tokens** for all seven descriptions (`claude --plugin-dir ... plugin details hep-research`, CLI 2.1.292). SKILL.md line counts (52–65) are below the 100–180 guide because paragraphs are unwrapped; bytes are the binding budget. At M1 (2026-10-02) the files were 4.4–6.0 KiB with descriptions of 773–919 characters and ~2,005 always-on tokens.

## 8. Risk register

| ID | Risk | Mitigation and check | M1 state |
|---|---|---|---|
| R1 | Misrouting by description | Deliverable-first descriptions with exclusions; routing cases M5 | Descriptions written; static check M5 |
| R2 | AMS profile becomes a monolith | Template + 4 KiB index budget + load traces | Template enforced by validator |
| R3 | `core/` dumping ground | Admission rule; stewards; layering check | Steward check active |
| R4 | Vocabulary too rigid | Namespaced extensions; "not comparable" default | T25 tests pass |
| R5 | Standalone skills with similar names and the plugin both trigger | Namespacing confirmed in docs; G5 live test | Partly mitigated |
| R6 | Host format drift | Verified facts dated; `claude plugin validate --strict` in checks | Active |
| R7 | Theory capability perceived broader than v1 | Capability statuses; limited-support stanza | Active |
| R8 | Collider/AMS terms leak into core | Vocabulary + schema-term scan + experiment-name scan | Active, found and fixed 2 leaks in M1 |
| R9 | Private data leaks into the package | Local profiles rejected inside plugin; packaging scan M5 | Partly |
| R10 | Always-on cost grows | Host estimate recorded each run | ~2,005 tok |
| R11 (new) | A profile adds vocabulary under a namespace shared by several profiles (e.g. a cosmic-ray namespace) | `vocabulary_namespaces` must be declared; validator rejects undeclared namespaces; each namespace has exactly one owner across the registry and local profiles (`profile.namespace_collision`, v6.3 D03a), with `compose.namespace_collision` as a second check; every profile loading path refuses a profile that did not load cleanly | Active |
| R12 (new) | Fixtures inside the package look like real profiles or private data | Fixture IDs prefixed `fixture-`, objectives marked SYNTHETIC; project fixtures are copied to a temp dir before loading | Active |
| R13 (new) | Headless traces may not expose skill loads (host fact 7) | Fall back to tool-use events in stream-json at M5 | Open |

## Verified Claude Code plugin facts (task Section 5.1)

Source for "verified locally": Claude Code CLI **2.1.287**, `claude plugin --help` and subcommand help, plus
`claude plugin validate --json` run on a throwaway probe plugin in a scratch directory, 2026-10-02.
Network documentation was read after G0 approval (sources below the table).

| # | Question | Status | Finding and source |
|---|---|---|---|
| 1 | Manifest location / required fields | `[Confirmed]` CLI | `.claude-plugin/plugin.json`. Only `name` is required (missing `name` = error; missing `version`, `description`, `author` = warnings); kebab-case. `--strict` turns warnings into errors, so we include `author`. |
| 2 | Skill discovery, description limit, always-loaded cost | `[Confirmed]` layout and cost model; limit not documented | One `skills/<name>/SKILL.md` per skill (docs: plugins/manifest-reference; CLI validator scans it). Always-on cost = each component's name + `description` + `when_to_use` (docs: skills, "The always-on figure counts each component's name plus its `description` and `when_to_use` frontmatter"). No maximum description length is documented, and a 1,100-character description raised no validator warning. **Budget decision:** measure with `claude plugin details` and keep each description under 1,024 characters `[Proposal]` (the common Agent Skills limit; not a verified Claude Code limit). |
| 3 | Namespacing | `[Confirmed]` docs | "Command name: `/<plugin>:<directory>`, so `skills/review/SKILL.md` in `my-plugin` is `/my-plugin:review`" (plugins/components). Plugin skills therefore appear as `hep-research:hep-measurement`, distinct from a personal `hep-measurement` skill. Live coexistence is still tested at G5. |
| 4 | Install cache, plugin root, base directory | `[Confirmed]` cache + variable; base directory not documented | Installed marketplace plugins live in `cache/<marketplace>/<plugin>/<version>/` and `${CLAUDE_PLUGIN_ROOT}` points there (plugins/loading). `${CLAUDE_PLUGIN_ROOT}` resolves inline in skill/command/agent content (plugins/manifest-reference, environment variables table). Whether the model is told a skill's base directory is not documented. **Consequence:** the whole plugin root is copied, so skills can read shared `core/`, `contracts/`, `profiles/` via `${CLAUDE_PLUGIN_ROOT}/...` paths in SKILL.md; the per-skill-copy fallback is not needed. Nothing outside the plugin root may be referenced. Scripts still resolve the root from `__file__` (works with or without the variable). |
| 5 | Local marketplace + install/remove | `[Confirmed]` CLI + docs | `.claude-plugin/marketplace.json` at the marketplace root; relative `source` resolves from the root, not from `.claude-plugin/` (plugins/marketplace-reference). Commands: `claude plugin marketplace add <path>`, `claude plugin install <plugin>@<marketplace> [-s user|project|local]`, `claude plugin uninstall <plugin> [--scope]`. Executed only at G5. |
| 6 | Non-interactive validator | `[Confirmed]` CLI | `claude plugin validate <path> [--json] [--strict]` on a plugin dir, marketplace root, or skills dir; exit 0/1. |
| 7 | Headless traces | `[Unresolved]` | `claude -p --output-format stream-json` exists; the docs do not say whether loaded skills are reported. Must be observed in a live run (paid; needs approval at M5). If skills are not visible, load traces come from tool-use events (Read of plugin files) in the stream. |
| 8 | Commands vs skills | `[Confirmed]` docs | "Commands are the older format, and skills supersede them for new work" (plugins/components). Frontmatter `disable-model-invocation: true` / `user-invocable: false` control invocation (skills). **Decision:** no `commands/` in v1 (D10). |

Docs read 2026-10-02 (network approved at G0): code.claude.com/docs/en/plugins/{manifest-reference,components,loading,marketplace-reference,cli-reference,plugin-evals}, code.claude.com/docs/en/skills. Quotes are from those pages as fetched that day.

## Additional host facts found

- `claude --plugin-dir <path>` loads a plugin from a directory or .zip for one session, without installing. `[Confirmed]` from help. This gives a low-risk first step for G5 (no change to the user's installed plugins).
- `claude plugin eval [target]` runs `evals/**/prompt.md + graders/*.md` cases against a plugin with a no-plugin baseline arm. `[Confirmed]` from help. This matches the existing `hep-measurement/evals/` layout and is a candidate mechanism for the M5 live routing check (paid; needs approval).
- `claude plugin tag` creates `{name}--v{version}` git tags after checking plugin.json and marketplace agree. Relevant to versioning (7.13), not used in v1.

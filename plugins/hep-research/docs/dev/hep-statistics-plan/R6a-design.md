# R6a design: applicability declarations, assumption ledger and labels

- Package: R6a (phase 1, order 1.1); implemented by R6b (phase 2). Spec: task edition v10.16, Part B §3.5, §3.6, §3.8,
  §4 R6 and §8.
- Status of this document: design proposal, revision 2 (after the step-8 independent review; the 15 findings and
  their handling are in the record R6a.md, "Independent review"). Nothing here is implemented, and no file under
  `contracts/` or `core/` was changed. Every schema, vocabulary and code change below is a proposal that needs the
  approvals listed in §10 before R6b may commit it (A4 #2, #3, #8).
- Development record (source repository only); shipped files never link it.
- Base: integration commit `1e951bbe3` (plugin 0.77.0, contracts 3.30.0, `CORE_VERSION` 2.2.0; the Unreleased section
  of `CHANGELOG.md` is empty).
- Version names: "3.31.0" and `_v3_31` below stand for the contracts minor version R6b releases with. If another
  package (for example R1b or R10b) bumps contracts first, R6b uses the next free minor version and renames the
  overlay and `LEDGER_FROM` accordingly; the same holds for `CORE_VERSION` 2.3.0.

## 1. Decisions in one table

| # | Question left to R6a by the spec | Decision (proposal) | Section |
|---|---|---|---|
| D1 | Where applicability declarations live | A new optional per-operation block `applicability` in `tool_contract.json`, contract version 1.2.0; no parallel schema | §3 |
| D2 | How it aligns with `fom_design.validity`, `fom_design.assumptions` and theory `validity_domain` | Static input-range conditions reuse `$defs/condition` unchanged; `$defs/condition` itself is not widened, so `contracts/design.py` is untouched; an empty declaration is an error, as `theory.validity_empty` | §3.3 |
| D3 | `validated_by`: provenance strings or kept-list tests | Provenance strings only; never resolved at run time; a development-time test resolves them in the source tree. No `.gitattributes` change | §3.5 |
| D4 | Ledger placement | New version-gated overlay `ext_statistical_result_v3_31.json` (`LEDGER_FROM`), applied by `contract_version` like `_v2_2` and `_v2_6` | §5 |
| D5 | `action` vocabulary | New core vocabulary `ledger_actions` with five values (`none`, `warned`, `method-switched`, `calibrated`, `declared`); a user override is an attribute (`override` object), not an action, so an item can record both the override and what followed (deviation from the spec's six values: Q12) | §2, §5 |
| D6 | `component-unclosed` versus `user-supplied` plus a gate rule | Add `component-unclosed`: `user-supplied` is about data provenance, never upgraded, and the gate does not block it today; reusing it would change the gate for every existing `user-supplied` artifact | §6 |
| D7 | Stickiness of the two new labels | Both sticky (added to `STICKY_STATUSES`); only the producer that attaches a resolvable evidence artifact writes an artifact without them, and the gate verifies that evidence | §6 |
| D8 | `robust`, `benchmarked` | Added to `capability_statuses` in `core.json` as two grades above `tested-in-declared-environment`; the R6 condition for `tested-in-declared-environment` is a hep-statistics rule, not a change of the global definition (deviation from §8's "registered in core.json": Q11) | §7 |
| D9 | Where the run-time checker lives | Logic in `core/stats/applicability.py` (steward hep-statistics); it reads only a generated core-side table `core/stats/applicability_table.json`, built from the contracts by `tools/build_applicability_table.py` and kept equal by a `--check` test. `core/` never reads or imports `contracts/` (layering) | §4 |
| D10 | How the gate reports `warned` items without blocking | A new additive key `ledger_summary` in the gate output; the reasons list and the status rule stay as they are | §8 |
| D11 | Behavior change of existing tools | Only where the current behavior is a wrong `ok` without warning (§7.4 of the spec); every such change is listed per tool in R6b step 5 and approved (A4 #8) | §9 |
| D12 | Shared conditions "for all methods" | Every operation addresses each of the three shared conditions: applies (evaluated centrally by the checker) or does not apply with a reason; an unaddressed one is a contract error | §3.1, §4 |

## 2. Vocabularies: what is reused, what is new

Step 3 found more vocabularies than §3.8 lists. All of them stay separate; no value is reused with a new meaning.

| Vocabulary | Location (verified) | Values | Use in R6 |
|---|---|---|---|
| Run status | `core/status.py` `RUN_STATUSES` (steward hep-computing) | preferred `ok`, `failed`, `refused`, `rejected`, `incomplete`, `not-run`; also in use `passed`, `pass`, `written`, `converged`, `fail`, `not-converged`, `invalid`, `rerun-required`, `error`, `missing-dependency` | `on_fail` maps onto `rejected`, `refused`, `failed`, `incomplete`, `ok` (§3.2). No new run status |
| Artifact labels | `contracts/vocab/core.json` `artifact_statuses` = `core/status.py` `ARTIFACT_LABELS` (kept equal by `tests/core/test_status.py`) | 10 values | Two new: `optimization-biased`, `component-unclosed` (§6) |
| Sticky labels | `contracts/validate.py` `STICKY_STATUSES`, `UPGRADED` (not `core/status.py`, as §3.8 implies); imported by hep-detector scripts (§6) | `failed`, `unvalidated`, `preliminary`, `synthetic`, `asimov`, `user-supplied`; upgraded `observed`, `validated-in-scope` | Add both new labels (D7) |
| Check results | `core.json` `check_results` | `pass`, `fail`, `inconclusive` | Ledger `result`, plus `not-checked` |
| Coverage check kinds | `ext_statistical_result` `coverage.check`; default of `result_artifact.py` | `not-checked`, `toys`, `exact-construction`, `analytic` | Source of the ledger value `not-checked` only |
| Check results of `check_definitions.py` (hep-computing) | `RESULTS` | `pass`, `fail`, `inconclusive`, `not-applicable` | Not used: the ledger omits assumptions that do not apply instead of writing `not-applicable` |
| Tool-contract failure states | `tool_contract.json` `failure_states[].status` | `invalid-input`, `unsupported-range`, `failed`, `incomplete`, `unreadable` | Not used as `on_fail` values; §3.4 states how each `on_fail` must be backed by a failure state with the right exit code |
| Rule-registry obligation states | `core/status.py` docstring, rule registry | `satisfied`, `violated`, `not_applicable`, `unverified`, `unsupported` | Not used |
| Validator finding severities | `contracts/schema.py` `Report` | `error`, `warning`, `unresolved`, ... | Not used |
| Gate outcomes | `publication_gate` | `passed`, `unresolved`, `failed` | New gate reasons use the levels `failed`, `unresolved` only |
| hep-review outcomes | `hep_review_definitions.json` `$defs/outcome` | `supported`, `violated`, `undetermined`, `not-examined`, `not-applicable` | The gate reads `supported` for a reviewed declaration or override (§8.3) |
| Study decisions | `core/stats/decisions.py` `REASONS` | `within-tolerance`, ... `interval-straddles` | Not used |
| Capability statuses | `core.json` `capability_statuses` (descriptions empty today) | `proposed`, `documented`, `demonstrated-on-synthetic-data`, `tested-in-declared-environment`, `unavailable` | Two new: `robust`, `benchmarked` (§7) |
| Capability-matrix markings | `docs/capability-matrix.md` | `tested`, `unverified`, `proposed`, `not in v1`, `documented`, `demonstrated-on-synthetic-data`, and `experimental` (one row, line 162) | `robust`, `benchmarked` added as status words; `experimental` placed in §7 |

New values and their collision check (R6b test T8 asserts it):

| New value | Vocabulary | Collides with? |
|---|---|---|
| `reject`, `refuse`, `fail`, `route`, `calibrate`, `warn` | `on_fail` (schema enum of `tool_contract.json` 1.2.0, not a core vocabulary: a field of the contract, like `failure_states.status`) | `fail` is also a `check_results` value and an old run status in `RUN_STATUSES`; it is only ever read in the `on_fail` field, and §3.2 maps it to the run status `failed`. The spec fixed these six names; kept as a stated exception |
| `none`, `warned`, `method-switched`, `calibrated`, `declared` | `ledger_actions` (new core vocabulary) | None. `routed`, `warning`, `unverified` are not used |
| `optimization-biased`, `component-unclosed` | `artifact_statuses` | None |
| `robust`, `benchmarked` | `capability_statuses` | None |

The ledger `result` values `pass`, `fail` are shared with `check_results` and with old run statuses by design (they
are the check-result vocabulary); disjointness is required only of the genuinely new values (`ledger_actions`, the two
labels, the two capability statuses).

`[Proposal]` stays a marker of overridable default thresholds (`build_covariance.py` usage); it is not a vocabulary value.
In declarations it is the boolean `threshold.proposal` (§3.1).

## 3. Applicability declarations: `tool_contract.json` 1.2.0

### 3.1 Schema diff (proposal)

Additive. A 1.0.0 or 1.1.0 contract is unchanged and keeps validating; a contract that uses `applicability` must say
`1.2.0` (new checker finding `tool.needs_1_2_0`, mirroring `tool.needs_1_1_0`). The diff uses only keywords in
`SUPPORTED_KEYWORDS` of `contracts/schema.py` (no `allOf`, `if`/`then` or `uniqueItems`;
`tests/contracts/test_schema_keywords.py` checks this); cross-field rules are consistency checks of
`contracts/tool_contract.py` (§3.4).

```diff
   "contract_version": {
    "type": "string",
    "enum": [
     "1.0.0",
-    "1.1.0"
+    "1.1.0",
+    "1.2.0"
    ]
   },
@@ "$defs/operation/properties"
+    "applicability": {
+     "$comment": "1.2.0 (hep-statistics R6): the statistical applicability conditions of this operation, checked at run time by core/stats/applicability.py from the generated table core/stats/applicability_table.json; each condition names one on_fail; outcomes are written to the assumption ledger of the output",
+     "$ref": "#/$defs/applicability"
+    },
@@ "$defs"
+  "applicability": {
+   "type": "object",
+   "required": ["method", "conditions", "shared", "validated_range", "validated_by"],
+   "additionalProperties": false,
+   "properties": {
+    "method": {"$ref": "#/$defs/id"},
+    "conditions": {"type": "array", "items": {"$ref": "#/$defs/applicability_condition"}},
+    "shared": {
+     "$comment": "the shared conditions of spec 3.5, which apply to all methods: every operation addresses each of them, as applying (evaluated centrally) or not applying (with the reason)",
+     "type": "object",
+     "required": ["davies", "ensemble-consistency", "flip-flopping"],
+     "additionalProperties": false,
+     "properties": {
+      "davies": {"$ref": "#/$defs/shared_condition"},
+      "ensemble-consistency": {"$ref": "#/$defs/shared_condition"},
+      "flip-flopping": {"$ref": "#/$defs/shared_condition"}
+     }
+    },
+    "validated_range": {
+     "$comment": "the _caps.py caps this operation can hit, under the resolved names the operation's _caps.exceed calls produce; the limit here is the one the code uses (read from the generated table); overridable caps go beyond the range with --allow-outside-validated-range (label outside-validated-range), the others are reject",
+     "type": "array",
+     "items": {
+      "type": "object",
+      "required": ["cap", "limit", "overridable"],
+      "additionalProperties": false,
+      "properties": {
+       "cap": {"type": "string", "minLength": 1},
+       "limit": {"type": "number"},
+       "unit": {"$ref": "#/$defs/unit"},
+       "overridable": {"type": "boolean"},
+       "note": {"type": "string"}
+      }
+     }
+    },
+    "validated_by": {
+     "$comment": "provenance only: source-repository test paths or VALIDATION.md section ids; never resolved at run time (the upload package leaves tests/ out)",
+     "type": "array", "items": {"type": "string", "minLength": 1}
+    },
+    "note": {"type": "string"}
+   }
+  },
+  "shared_condition": {
+   "type": "object",
+   "required": ["applies"],
+   "additionalProperties": false,
+   "properties": {
+    "applies": {"type": "boolean"},
+    "reason": {"$comment": "required when applies is false", "type": "string", "minLength": 1},
+    "route_to": {"$comment": "davies only, required when it applies: the toy, scrambling or LEE operation of the same entry", "type": "string", "pattern": "^[a-z0-9][a-z0-9_-]{0,63}$"}
+   }
+  },
+  "applicability_condition": {
+   "type": "object",
+   "required": ["id", "check", "on_fail", "reason"],
+   "additionalProperties": false,
+   "properties": {
+    "id": {"$ref": "#/$defs/id"},
+    "check": {"$ref": "#/$defs/applicability_check"},
+    "on_fail": {"type": "string", "enum": ["reject", "refuse", "fail", "route", "calibrate", "warn"]},
+    "threshold": {
+     "$comment": "the default threshold of a computed check; proposal true marks a [Proposal] default; overridable false forbids a user override (numerical-accuracy limits)",
+     "type": "object",
+     "required": ["value", "proposal", "overridable"],
+     "additionalProperties": false,
+     "properties": {
+      "value": {"type": "number"},
+      "proposal": {"type": "boolean"},
+      "overridable": {"type": "boolean"}
+     }
+    },
+    "assumption_overridable": {"$comment": "a computed or declared check whose outcome the user may override with a justification (default false)", "type": "boolean"},
+    "route_to": {
+     "$comment": "required with on_fail route: an operation of the same entry (executed in-process by the tool); routing to another script is not executed (3.4 tool.route_not_executable)",
+     "type": "string", "pattern": "^[a-z0-9][a-z0-9_-]{0,63}$"
+    },
+    "calibration_input": {
+     "$comment": "required with on_fail calibrate: the input of this operation that, when given, does the calibration (for example toys)",
+     "$ref": "#/$defs/id"
+    },
+    "summary": {"$comment": "list the ledger item in the summary even when it passes (for example boundary-minimum)", "type": "boolean"},
+    "reason": {"type": "string", "minLength": 1}
+   }
+  },
+  "applicability_check": {
+   "$comment": "what is checked: a static input range (the condition shape of fom_design.validity, reused unchanged), a value the tool computes at run time compared with the threshold, or an assumption that only the user can declare",
+   "anyOf": [
+    {"type": "object", "required": ["static"], "additionalProperties": false,
+     "properties": {"static": {"$ref": "#/$defs/condition"}}},
+    {"type": "object", "required": ["computed", "op"], "additionalProperties": false,
+     "properties": {"computed": {"$ref": "#/$defs/id"},
+                    "op": {"type": "string", "enum": [">=", ">", "<=", "<", "true", "false"]}}},
+    {"type": "object", "required": ["declared"], "additionalProperties": false,
+     "properties": {"declared": {"$ref": "#/$defs/id"}}}
+   ]
+  }
```

The spec's example becomes (operation `profile-interval` of a hypothetical contract file
`contracts/tool_contracts/likelihood_limits.json`, `tool_id` `likelihood-limits`):

```json
"applicability": {
  "method": "wilks-profile-interval",
  "conditions": [
    {"id": "regular-mle", "check": {"computed": "poi_on_boundary", "op": "false"}, "on_fail": "route",
     "route_to": "fc-interval", "reason": "Wilks needs an interior MLE"},
    {"id": "asymptotic-counts", "check": {"computed": "min_expected_count", "op": ">="},
     "threshold": {"value": 10, "proposal": true, "overridable": true}, "on_fail": "calibrate",
     "calibration_input": "toys", "reason": "asymptotic distribution of the test statistic"},
    {"id": "nested-hypotheses", "check": {"declared": "nested-hypotheses"}, "on_fail": "route",
     "route_to": "neyman-limit", "reason": "Wilks needs nested hypotheses"}
  ],
  "shared": {
    "davies": {"applies": false, "reason": "no parameter is undefined under H0 in a single-POI interval"},
    "ensemble-consistency": {"applies": true},
    "flip-flopping": {"applies": true}
  },
  "validated_range": [{"cap": "multibin-limit bins", "limit": 50, "unit": "1", "overridable": true}],
  "validated_by": ["tests/core/test_wilks_coverage.py"]
}
```

Identifiers: a contract file is named after its entry's stem (`likelihood_limits.json` for
`core/stats/likelihood_limits.py`), while `tool_id` follows the existing contracts (mostly hyphenated, for example
`charge-confusion-rate` in `charge_confusion_rate.json`; `acts_tracking` is underscored). The generated table (§4)
is keyed by entry path and `operation_id`, never by `tool_id`, so the two spellings cannot be confused at run time.

### 3.2 `on_fail` mapping (verified against `core/status.py`)

| `on_fail` | Run status | Exit | Ledger item | Artifact |
|---|---|---|---|---|
| `reject` | `rejected` | 2 | none (no output document beyond the error JSON) | none (`artifact_labels` returns None) |
| `refuse` | `refused` | 1 | in the stdout JSON | none (`refused` is in `_NO_ARTIFACT`) |
| `fail` | `failed` | 1 | `result: fail`, `action: none`, in the stdout JSON and the artifact | label `failed` added |
| `route` | that of the target | that of the target | `result: fail`, `action: method-switched`, `method_switched_to` | that of the target |
| `calibrate` (not done) | `incomplete` | 3 | `result: fail`, `action: none` | see §5.4 |
| `calibrate` (done) | that of the calibrated run | 0/1 | `result: fail`, `action: calibrated` (approximation holds) or `method-switched` (calibrated value used) (§3.6 of the spec) | as the run |
| `warn` | `ok` | 0 | `result: fail` or `inconclusive`, `action: warned`; also in the stdout `warnings` list (§5.4) | as the run |

The policy exceptions stay outside applicability: blinding (`core/blinding`, advisory) and the protected-use guard and
permit check (`refused`, exit 3) are not `on_fail` values.

### 3.3 Alignment with the existing validity mechanisms

- `fom_design.validity` (FID-10; evaluated by `contracts/design.py` `condition_holds`, verdict `domain.mismatch`): a
  `static` check embeds exactly a `$defs/condition` object. `$defs/condition` is not widened, so `design.py` and the 3
  contracts that use `validity` today (`charge_confusion_rate`, `design_estimates`, `tracker_resolution`) are not
  affected. R6b's checker evaluates a `static` check with the same semantics as `condition_holds` (min/max over every
  element; None when it cannot be evaluated, which the checker records as `result: not-checked`). The `output_ge` and
  `upstream_bound` kinds are design-only; using them in a `static` check is `tool.applicability_kind`.
- `fom_design.assumptions` (string array, 8 of 21 contracts): untouched. An operation that has both a design block and
  an applicability block keeps the strings for the design report; the applicability `declared` checks are the
  structured, ledger-producing form. No migration of the 8 contracts.
- `ext_theory_spec.json` `validity_domain` (required, `{}` rejected as `theory.validity_empty`): it states where a
  model is valid, a different subject from where a tool was validated. Alignment is by rule, not by reuse: an
  `applicability` block with no conditions, no shared condition that applies and no `validated_range` is
  `tool.applicability_empty`, as an empty validity domain is `theory.validity_empty`. A prediction's
  `validity_domain` is not read by the R6 checker in phase 2 (Q9).

### 3.4 New consistency checks of `contracts/tool_contract.py` (R6b)

| Code | Rule |
|---|---|
| `tool.needs_1_2_0` | `applicability` in a 1.0.0 or 1.1.0 contract |
| `tool.applicability_empty` | no conditions, no shared condition with `applies: true` and no `validated_range` |
| `tool.shared_unaddressed` | a shared condition with `applies: false` and no `reason`, or `davies` applying without `route_to` |
| `tool.on_fail_unbacked` | an `on_fail` of `reject`, `refuse`/`fail`, `calibrate` without a `failure_states` entry with exit 2, 1, 3. Because one exit code means one failure state (`tool.ambiguous_exit`), `refuse` and `fail` share the exit-1 entry; its `meaning` text names both |
| `tool.route_target_missing` | `on_fail: route` without `route_to` |
| `tool.route_not_executable` | `route_to` (in a condition or in `davies`) names no operation of the same contract; cross-script routing is not executed, so such a condition must be `refuse` with the alternative named in `reason` |
| `tool.route_cycle` | the route graph within the contract has a cycle |
| `tool.calibration_input_missing` | `on_fail: calibrate` without `calibration_input` |
| `tool.calibration_input_unknown` | `calibration_input` is not an input of the operation |
| `tool.threshold_missing` | a `computed` check with a comparison `op` but no `threshold` |
| `tool.applicability_kind` | a `static` check uses `output_ge` or `upstream_bound` |
| `tool.condition_duplicate` | a condition id repeats within the operation, or equals a shared-condition name |
| `tool.applicability_table_stale` | `core/stats/applicability_table.json` differs from what `tools/build_applicability_table.py` builds from the contracts (§4) |

The earlier `tool.cap_mismatch` (an AST comparison of `_caps.exceed` names) is dropped: cap names are built with
f-strings (for example `f"{path} bins"` in `core/stats/likelihood_limits.py` around line 780), caps are raised in
`core/stats` helpers rather than in the entry module, and one module serves several operations. Cap agreement is
instead established by moving the limits into the declaration and testing per operation (§4, T13).

### 3.5 `validated_by` (D3)

Provenance strings only. The run-time checker never opens them, so it works in the upload package, where `tests/` is
left out. A development-time test (in `tests/`, R6b) asserts that every `validated_by` entry is an existing path of the
source tree or an existing `VALIDATION.md` section id. Rejected alternative: adding the cited tests and their imports to
the `.gitattributes` kept list (as profile capabilities do through `contracts/registry.py`): it grows the upload package
with every migrated tool and needs the user's approval each time; nothing at run time would read the tests anyway.

### 3.6 Overrides and declarations

One shared option on every migrated operation, added by the checker like `_caps.add_argument`:
`--applicability FILE`, a JSON object

```json
{"overrides": [{"condition": "asymptotic-counts", "value": 5, "justification": "..."},
               {"condition": "regular-mle", "holds": true, "justification": "..."}],
 "declarations": [{"name": "nested-hypotheses", "justification": "..."}],
 "decision_records": [{"ref": "decisions/sidedness.json", "sha256": "..."}],
 "evidence": [{"for": "component-closure", "ref": "closure/result.json", "sha256": "..."}]}
```

- Two override kinds (spec §3.6: "the user changed a threshold or assumption"): `value` replaces a threshold
  (`threshold.overridable` must be true); `holds` overrides the outcome of a check (`assumption_overridable` must be
  true). Anything else is `reject` (exit 2), as for the non-overridable caps of `_caps.py`.
- The overridden condition is then evaluated and handled as usual (it may still fire its `on_fail`, which the ledger
  item's `action` records); the override itself is the item's `override` object. An override without `justification`
  runs and is held `unresolved` by the gate (§8).
- A `declared` check is satisfied only through `declarations`; the ledger item is `result: not-checked`,
  `action: declared`.
- `validated_range` overrides stay on the existing `--allow-outside-validated-range`; nothing changes there.
- The option is a new input of each migrated operation, so each contract lists it (`--help` check). It changes no
  default: without the option every run behaves as declared.

## 4. Run-time checker (R6b): `core/stats/applicability.py`

- Layering: `core/` is the lowest layer and never reads or imports `contracts/` (`docs/architecture.md`, enforced by
  `tools/check_layering.py`; no `core` module joins a path into `contracts/` today). The declarations are therefore
  carried into core as a generated table:
  - `tools/build_applicability_table.py` reads every 1.2.0 contract whose entry is under `core/stats/` or
    `skills/hep-statistics/scripts/` and writes `core/stats/applicability_table.json`: `{entry: {operation_id:
    applicability block}}`. `--check` compares (the `tool.applicability_table_stale` check and a unit test), like the
    generated stanzas and `tools/skill_scripts.json`.
  - The contracts stay the single edited source; the table is never edited by hand.
  - Rejected alternative: a layering exception letting `core/stats` read `contracts/tool_contracts/` by path (simpler,
    but the first core→contracts dependency; it would need its own approval, Q0).
- Steward hep-statistics; `applicability.py` and the table are listed in `modules.stats.files` of `core/OWNERS.json`.
  Standard library only. A missing table entry for a migrated operation is a programming error: exit 3,
  `incomplete`, never exit 0.
- Interface (proposal):

```python
decl = applicability.load("core/stats/likelihood_limits.py", "profile-interval")   # from the generated table
applicability.add_argument(subparser)                                              # --applicability FILE
ctx = applicability.Context(decl, args.applicability)                              # overrides, declarations, evidence
item = ctx.check("asymptotic-counts", computed=min_expected)                        # LedgerItem; raises on reject/refuse
if item.fired == "calibrate" and not args.toys: status = "incomplete"
limit = ctx.cap("multibin-limit bins")                                              # the declared limit used by _caps.exceed
out["assumption_ledger"] = ctx.ledger()                                             # list of dicts (§5.1)
```

- Caps: the limits move into the declaration (spec §3.5 "moves the caps of `_caps.py` into the same declaration").
  Each migrated operation passes `ctx.cap(name)` as the `cap` argument of `_caps.exceed`, so the declaration is the
  only place the number lives; non-migrated call sites keep their constants until migrated. T13 tests, per operation
  and per declared cap, that an input at the limit runs and at limit + 1 is rejected (non-overridable) or labeled
  `outside-validated-range` (overridable with the option).
- Routing: `route` is executed in-process by the tool, calling the target operation's function of the same entry
  (§3.4 `tool.route_not_executable`). The target runs its own applicability checks; its ledger items are appended.
- Shared conditions (D12): the checker evaluates each one that the operation declares as applying; the contract
  states why the others do not apply, and T12 checks the reasons are present for every migrated operation.
  - `davies`: the operation reports which parameters are undefined under H0 (scan parameters). A global p-value or an
    extremum over them with an asymptotic reference distribution fires `route` to `davies.route_to` (the operation's
    toy, scrambling or LEE method). The local p-value may stay asymptotic when `asymptotic-counts` passes.
    `covariance_fit.py break-scan` is the existing pattern.
  - `ensemble-consistency`: `EnsembleSpec.record()` writes only the caller's label `kind`
    (`core/stats/toy_ensemble.py` around lines 107 and 143), so comparing it with the model card's `ensemble` would be
    circular. The check inspects the generated toys instead: R6b extends the `generate` callback of
    `toy_ensemble.run` to return, per toy, the auxiliary observables and the generation-point parameters it used, and
    the checker tests the signature of the declared kind: `conditional-fixed-aux` (auxiliary observables identical
    across toys, generation point fixed), `conditional-fluctuated-aux` (auxiliary observables vary, generation point
    fixed), `unconditional-prior` (generation point varies across toys), `plug-in` (all parameters fixed at the
    plug-in point; auxiliary observables as the plug-in model declares). A mismatch is `fail`. When the generator does
    not return them (a user generator), the item is `result: not-checked`, `action: none` (gate `unresolved`).
    Limitation stated: the check detects a wrong generation scheme, not a wrong distribution within the right scheme.
    A metamorphic test runs one model under each of the four kinds and asserts the check tells them apart and
    accepts each with its own declaration.
  - `flip-flopping`: see Q4. Proposal for existing tools: with a decision record given (`decision_records`), the item
    is `result: pass` with the record's ref and SHA-256 as `evidence`, and the gate re-verifies the binding through
    `contracts/lineage.py` (the core checker cannot import it); without one, `result: not-checked`, `action: none`,
    which holds the gate `unresolved`. No numerical output changes. New tools may instead `route` to a unified
    construction.
- Hard-coded thresholds (Li–Ma `LOW_COUNT = 10`, a `[Proposal]`; the Poisson mean cap `MAX_MEAN = 1e5` of
  `core/stats/_poisson.py`, which is the "1e5 of ratio-cov" and is a numerical-accuracy cap, so `overridable: false`,
  `reject`) move into declarations as their tools are migrated, read through `ctx`; a test asserts that the declared
  value equals the former constant.
- Opaque models (R1 model-spec, opaque mode): checks that an opaque model cannot support (for example an analytic
  gradient) are not applicability conditions of the method; they are recorded as items with `source: model-spec`,
  `result: not-checked`, `action: none` and `optional: true` (§5.1). The gate lists them in `ledger_summary` and does
  not hold on them. Which model-spec checks are optional is decided with R1a/R1b (Q14); an applicability condition of
  the method itself is never `optional`.
- Domain packages (L5): their tools get tool contracts and declarations like any other tool. Pitfalls documented only
  in guidance, with no tool, have no ledger (nothing runs); they stay in the references.

## 5. Assumption ledger

### 5.1 Overlay `contracts/schemas/ext_statistical_result_v3_31.json` (proposal)

```json
{
 "$comment": "Owner: hep-statistics. Typed fields of a statistical-result since contracts 3.31.0 (hep-statistics R6), applied by contracts.validate on top of ext_statistical_result.json, _v2_2 and _v2_6 only to artifacts of contract 3.31.0 or later, or to older ones with --strict. Semantic rules: contracts.validate._ledger_rules.",
 "type": "object",
 "properties": {
  "assumption_ledger": {"type": "array", "items": {"$ref": "#/$defs/ledger_item"}}
 },
 "$defs": {
  "file_ref": {
   "type": "object", "required": ["ref", "sha256"], "additionalProperties": false,
   "properties": {"ref": {"type": "string", "minLength": 1}, "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}}
  },
  "ledger_item": {
   "type": "object",
   "required": ["name", "source", "result", "action"],
   "additionalProperties": false,
   "properties": {
    "name": {"type": "string", "pattern": "^[a-z0-9][a-z0-9_-]{0,63}$"},
    "source": {"type": "string", "pattern": "^(applicability:[a-z0-9][a-z0-9_-]{0,63}|shared:(davies|ensemble-consistency|flip-flopping)|numerical-guard|user-declaration|model-spec)$"},
    "result": {"type": "string", "enum": ["pass", "fail", "inconclusive", "not-checked"]},
    "action": {"type": "string", "enum": ["none", "warned", "method-switched", "calibrated", "declared"]},
    "evidence": {"type": ["string", "number", "object"]},
    "evidence_ref": {"$comment": "a resolvable evidence artifact (closure, held-out calibration, decision record), verified by the gate", "$ref": "#/$defs/file_ref"},
    "note": {"type": "string"},
    "justification": {"type": "string", "minLength": 1},
    "method_switched_to": {"type": "string", "minLength": 1},
    "calibration": {
     "type": "object", "required": ["method"], "additionalProperties": false,
     "properties": {"method": {"type": "string", "minLength": 1}, "n_toys": {"type": "integer", "minimum": 1},
                    "tolerance": {"type": ["string", "number"]}, "quantile": {"type": ["string", "number"]},
                    "tail_method": {"type": "string"}}
    },
    "override": {
     "$comment": "a user override of a threshold (default, value) or of a check's outcome (holds); its justification is required for the gate",
     "type": "object", "required": ["kind"], "additionalProperties": false,
     "properties": {"kind": {"type": "string", "enum": ["threshold", "assumption"]},
                    "default": {"type": "number"}, "value": {"type": "number"}, "holds": {"type": "boolean"},
                    "justification": {"type": "string", "minLength": 1}}
    },
    "review": {
     "$comment": "the hep-review answer that approved a declared assumption or an override (8.3)",
     "type": "object", "required": ["record", "plan", "answer_id"], "additionalProperties": false,
     "properties": {"record": {"$ref": "#/$defs/file_ref"}, "plan": {"$ref": "#/$defs/file_ref"},
                    "answer_id": {"type": "string", "minLength": 1}}
    },
    "optional": {"$comment": "source model-spec only: a check the model cannot support (opaque mode); listed, never blocking", "type": "boolean"},
    "summary": {"type": "boolean"}
   }
  }
 }
}
```

- `validate.py`: `LEDGER_FROM` (the contracts version R6b releases with); in the statistical-result branch, after the
  `_v2_6` overlay, `if strict or _at_least(doc.get("contract_version"), LEDGER_FROM): validate(ext,
  "ext_statistical_result_v3_31.json", ...)`. The base schema `ext_statistical_result.json` has no
  `additionalProperties: false`, so it already accepts the field untyped; the base is not edited.
- `action` enum equals the new `core.json` vocabulary `ledger_actions` (test T8 keeps them equal, the
  `ARTIFACT_LABELS` pattern); no profile may extend it (an `x-vocab` would allow namespaced terms the gate cannot
  interpret). The `result` enum is `check_results` plus `not-checked`; `check_results` itself is not extended.
- Only statistical-result artifacts carry the ledger in the artifact. Tools that write other artifact types, or no
  artifact, carry it only in their stdout JSON; when their output becomes a statistical-result through
  `result_artifact.py`, the ledger travels with it.

### 5.2 Semantic rules `_ledger_rules` (errors at validation)

| Code | Rule |
|---|---|
| `stats.ledger_duplicate` | (`source`, `name`) repeats |
| `stats.ledger_declared` | `action: declared` needs `result: not-checked` and a `justification` |
| `stats.ledger_switch` | `action: method-switched` needs `method_switched_to` and `result` `fail` or `inconclusive` |
| `stats.ledger_calibrated` | `action: calibrated` needs `calibration` and `result` `fail` or `inconclusive` |
| `stats.ledger_warned` | `action: warned` needs `result` `fail` or `inconclusive` |
| `stats.ledger_override` | `override.kind: threshold` needs `default` and `value`; `override.kind: assumption` needs `holds` |
| `stats.ledger_optional` | `optional: true` only with `source: model-spec` and `result: not-checked` |

An override without `justification` is valid (the gate holds it, §8), so a run is never refused for a missing text.

### 5.3 Common combinations (spec §3.6, restated as the R6b test table)

| Situation | `result` | `action` | other fields | Run status | Gate |
|---|---|---|---|---|---|
| condition holds | `pass` | `none` | | as the run | no effect |
| `warn` fired | `fail`/`inconclusive` | `warned` | | `ok` | listed in `ledger_summary`, not blocking (`inconclusive` + `warned`: Q7) |
| `calibrate` not done | `fail` | `none` | | `incomplete` | `unresolved` |
| calibrated, approximation holds | `fail` | `calibrated` | `calibration` | as the run | not blocking |
| calibrated, approximation fails, calibrated value used | `fail` | `method-switched` | `calibration`, `method_switched_to` | as the run | not blocking |
| calibration itself failed (for example toy failure rate) | `fail` | `none` | | `failed` | `failed` (label `failed`) and `unresolved` (ledger) |
| `on_fail: fail` fired (for example MCMC diagnostics fail) | `fail` | `none` | | `failed` | `failed` (label) |
| `route` fired | `fail` | `method-switched` | `method_switched_to` | of the target | not blocking |
| user declaration | `not-checked` | `declared` | `justification` | as the run | `unresolved` until justified and reviewed |
| user override, then the condition still fires `route` | `fail` | `method-switched` | `override` | of the target | `unresolved` without `override.justification` |
| user override, condition holds at the new threshold | `pass` | `none` | `override` | as the run | `unresolved` without `override.justification` |
| user override of an outcome (`holds: true`) | `fail` | `none` | `override` | as the run | `unresolved` (override not reviewed) — Q12 |
| valid boundary minimum (§3.7) | `pass` | `none` | `summary: true` | `ok` | listed in `ledger_summary` |
| opaque model: check unavailable | `not-checked` | `none` | `optional: true` | as the run | listed, not blocking |

### 5.4 Writing the ledger

- CLIs print `assumption_ledger` (the list) in their stdout JSON. `result_artifact.py` copies `cli["assumption_ledger"]`
  into `extension.assumption_ledger` unchanged and writes the artifact at the new contracts version.
- Finding (step 3): `result_artifact.py` maps the CLI status `incomplete` to `fit_status: converged-with-warnings`
  (meant for "only toy fits failed") and does not use `core.status.artifact_labels`, so it adds no `unvalidated`. A
  `calibrate`-not-done run is `incomplete` and would therefore be written as `converged-with-warnings`, which §3.8 keeps
  for optimizer warnings. Proposal: when every reason of an `incomplete` CLI status is a ledger item with
  `result: fail, action: none`, `result_artifact.py` writes the fit status the CLI's own fit reported (`converged`) and
  lets the ledger rule hold the gate `unresolved`; the CLI says so with `incomplete_reasons: ["calibration-not-done"]`.
  The gate outcome is `unresolved` either way; only the reason changes. Changing `result_artifact.py` output is an
  output-format change of an existing tool (A4 #8, Q6).
- The stdout `warnings` list exists in only about a dozen of the `core/stats` and hep-statistics script files (12 files
  mention a `"warnings"` key). A migrated tool without one gains it when a `warn` fires (an additive output key,
  listed in Q6).

## 6. Artifact labels

| Label | Meaning (core.json text, proposal) | Sticky | Gate | Set by |
|---|---|---|---|---|
| `optimization-biased` | "A result whose selection or binning was optimized on the same data it is evaluated on, without held-out or full-procedure calibration; unresolved at the publication gate until the calibration is attached" | yes | `unresolved` (`gate.optimization_biased`) | SEL-4 tools |
| `component-unclosed` | "Produced with a user-defined model, prior, statistic or other registered component whose injection-and-recovery closure is not attached; unresolved at the publication gate" | yes | `unresolved` (`gate.component_unclosed`) | R8 registry |

- D6: `user-supplied` is "supplied by the user without independent verification", a property of data or declarations;
  it is sticky and never upgraded, and today the gate does not look at it at all (verified: `publication_gate` has no
  rule for it). Covering "no closure" with it would need a new gate rule for `user-supplied`, which would change the
  gate outcome of every existing `user-supplied` artifact (for example outputs of `--user-provider`), and closure could
  never lift it. `component-unclosed` is upgradeable by evidence, so it is a different label.
- D7, removal: a consumer of a sticky label must carry it (`status.not_propagated`). The label may be dropped only by
  an artifact whose ledger has the matching evidence item — `component-closure` or `optimization-bias` — with
  `result: pass`, `action: none` and an `evidence_ref` (`ref` and `sha256`) to the closure or held-out calibration
  artifact. Validation (`_rules`) accepts the omission only when such an item is present (the single, tested
  exemption of `status.not_propagated`); the publication gate resolves the `evidence_ref` relative to the artifact
  folder and checks its SHA-256 and that it is a validating artifact: a hash mismatch is `failed`
  (`gate.ledger_evidence_hash_mismatch`, as `gate.ml_input_hash_mismatch`); a reference that cannot be resolved is
  `unresolved` (`gate.ledger_evidence_unchecked`). A self-declared item without a resolvable reference never lifts
  the label. Alternative (Q3): non-sticky labels with the gate rule only.
- Side effects to handle in R6b:
  - `add_status_argument` builds `--status` choices from `ARTIFACT_LABELS`, so every script's `--status` accepts the
    new labels (help texts change; the `tool_contract.py` help check compares flags, not choices).
  - `result_artifact.py` `LABELS` is a separate tuple and gets the two labels; `tests/core/test_status.py` keeps
    `core.json` and `ARTIFACT_LABELS` equal.
  - hep-detector imports `STICKY_STATUSES`: `skills/hep-detector/scripts/calibration_solver.py` (line 114, carries
    sticky input labels, line 387) and `skills/hep-detector/scripts/calorimeter_resolution.py` (around line 1875,
    `_label_vocabularies`, which builds the `status_label` precedence from `STICKY_STATUSES` order). Adding two
    sticky labels changes what these scripts carry and their precedence order (the new labels would sort before
    `unvalidated`), and they do not apply the D7 exemption. Also `alignment_solver.py` and
    `calorimeter_cluster_shapes.py` import `STICKY_STATUSES` and `UPGRADED`. R6b must run their tests, and any change
    to these files is a hep-detector change (A4 #2, Q13). Proposal: append the new labels at the end of
    `STICKY_STATUSES` so the existing order is unchanged, and leave the hep-detector scripts unedited (they then carry
    the new labels as sticky without the exemption, which is conservative).
- `--allow-plugin` is not labeled in phase 2. Inside hep-statistics it is used by `covariance_fit.py` and
  `tail_extrapolation.py`; outside, by hep-detector's `propagate_scale_distortion.py` and hep-measurement's
  `spectrum_transform.py`. A default `component-unclosed` on the in-v1 capability `positron-flux-source-term-fits`
  would change its output (A4 #8) unless the VALIDATION CRFLUX-R3 closure is attached; that decision belongs to R8
  together with hep-detector and hep-measurement (Q5).

## 7. Capability statuses (§8 of the spec)

Proposed `core.json` `capability_statuses` (descriptions are empty strings today; R6b fills all of them):

| Value | Description (proposal) | Order |
|---|---|---|
| `proposed` | "Proposed or designed; not executed" | 1 |
| `documented` | "Guidance exists; no executed tool" | 2 |
| `demonstrated-on-synthetic-data` | "The tool ran and its checks passed on synthetic inputs only" | 3 |
| `tested-in-declared-environment` | "Checks passed in a declared environment, against references stated with the evidence" | 4 |
| `robust` (new) | "tested-in-declared-environment, and property, metamorphic and fault-injection tests pass" | 5 |
| `benchmarked` (new) | "robust, and at least one comparison with a real published record passes at tolerances registered in advance" | 6 |
| `unavailable` | "Unavailable in this environment" | outside the order |

- The order is stated in the vocabulary note; the adapters' `status_rule` ("the lowest of its tools' statuses") relies
  on such an order already.
- The new values are registered in `core.json` as §8 requires. What is kept out of `core.json` is the hep-statistics
  extra condition on `tested-in-declared-environment`, in the spec's words: "all four parts of the four-part test set
  pass (§7.1: oracle, coverage, negative benchmarks, label and ledger propagation); applicability declarations and
  ledger exist (R6)". It goes into the status words of `docs/capability-matrix.md` for hep-statistics rows and is
  checked by a hep-statistics test (each hep-statistics row claiming `tested`, `robust` or `benchmarked` names a
  contract with an `applicability` block and the four test parts). Writing it into the global `core.json` description
  would make every profile and adapter capability that claims `tested-in-declared-environment` today non-compliant,
  which is outside this plan. This narrows §8 and is asked as Q11.
- `experimental`: a marking of `docs/capability-matrix.md` (EXPERIMENTAL tools validated only on controlled examples;
  Appendix D "present (experimental)"), not a `capability_statuses` value. It sits at or below
  `demonstrated-on-synthetic-data`: a row marked experimental cannot claim `tested-in-declared-environment`, `robust`
  or `benchmarked`; dropping the EXPERIMENTAL marking is a precondition of grade 4 and above (checked by the same
  hep-statistics test).
- `contracts/registry.py` `DEMONSTRATED` gets `robust` and `benchmarked`, so a profile claiming them must cite tests
  like the two lower grades.
- `docs/capability-matrix.md` adds `robust` and `benchmarked` to its status words. Capability ids in
  `docs/capability-map.json` are not renamed.

## 8. Publication gate

### 8.1 New reasons (status rule unchanged: any reason makes the gate `unresolved` or `failed`)

| Code | Level | Condition |
|---|---|---|
| `gate.ledger_missing` | unresolved | `extension.assumption_ledger` absent (an empty list is allowed: nothing applied) |
| `gate.ledger_fail_open` | unresolved | an item `result: fail` with `action` other than `calibrated`, `method-switched` or `warned` (covers `calibrate` not done, a failed calibration and an override that left a failing condition standing); the message names the case |
| `gate.ledger_not_checked` | unresolved | an item `result: not-checked` with `action` other than `declared`, unless `optional: true` |
| `gate.ledger_inconclusive` | unresolved | `result: inconclusive` with `action` not `calibrated` or `method-switched` (`warned` too: Q7) |
| `gate.ledger_override_unjustified` | unresolved | an item with `override` but no `override.justification` |
| `gate.ledger_override_unreviewed` | unresolved | an `override.kind: assumption` without a `review` that resolves (8.3) (Q12) |
| `gate.ledger_declared_unreviewed` | unresolved | `action: declared` without `justification`, or without a `review` that resolves (8.3) |
| `gate.ledger_review_unchecked` | unresolved | a `review`, `evidence_ref` or decision record that cannot be resolved (no `base_dir`, file missing), as `gate.ml_input_unchecked` |
| `gate.ledger_review_hash_mismatch` | failed | a review record or plan whose SHA-256 differs, as `gate.ml_input_hash_mismatch` |
| `gate.ledger_evidence_hash_mismatch` | failed | an `evidence_ref` whose SHA-256 differs (§6) |
| `gate.ledger_decision_unbound` | failed if the hash differs, else unresolved | a flip-flopping item whose decision record does not verify through `contracts/lineage.py` |
| `gate.optimization_biased` | unresolved | label `optimization-biased` |
| `gate.component_unclosed` | unresolved | label `component-unclosed` |

Not blocking: `result: fail` with `action` `calibrated`, `method-switched` or `warned`; `optional` items.

### 8.2 `ledger_summary` (D10)

The gate output gains `"ledger_summary": [...]`: every item whose `result` is not `pass`, whose `action` is not `none`,
with an `override`, or with `summary: true` or `optional: true`. The existing levels are `failed` and `unresolved`,
and the status is `passed` only when no reason exists, so a non-blocking `warned` cannot be a reason; the summary key
carries it. hep-authoring reads the summary into the report. An additive key of the gate output (Q6).

### 8.3 hep-review correspondence

- A ledger item is named in hep-review as `ledger:<source>#<name>` in the `assumptions` string array of an obligation
  (`hep_review_definitions.json` `$defs/obligation`; no schema change).
- Obligations live in the review plan (`hep_review_plan.json` `obligations`, with the plan's `target_tier`); a review
  record's answers carry only `obligation_id` and `verdict` (`hep_review_record.json` `$defs/answer`). The ledger
  item's `review` therefore binds both files: `record` (ref, SHA-256), `plan` (ref, SHA-256) and `answer_id`.
- The gate accepts the approval when all hold: both hashes match (else `failed`); the record's `context_id` and
  `plan_revision` match the plan; the answer `answer_id` exists in the record and its `obligation_id` is an obligation
  of the plan whose `assumptions` contain the item's `ledger:` key; the answer's `verdict` is `supported`; the record
  `type` is `submission`, `verification` or `adjudication` (an author's `response` record is not an approval); the
  plan's `target_tier` is `R1` or higher (a recorded review; `R0` quick consultation does not count). When
  `contracts/hep_review.py` offers a record-against-plan check, the gate calls it instead of re-implementing these
  rules (coordination with hep-review, Q15).
- hep-review planners can generate one obligation per ledger item that the gate holds; that is a hep-review feature,
  not part of R6b.

### 8.4 Gate rollout (Q1)

The gate is strict and already applies every overlay to every artifact. Applying `gate.ledger_missing` to all
statistical-results is a user-visible change: every statistical-result that passes the publication gate today — in
users' projects as well as in the repository (`test_statistical_semantics`, `test_gate_adversarial` and
`test_ml_provenance_gate` assert `passed` on artifacts without a ledger) — becomes `unresolved` until it is
regenerated by a migrated tool or given a ledger. Options: (a) all artifacts (spec text "requires the ledger to
exist"); (b) only artifacts of the new contracts version or later, older ones unchanged. Recommendation: (a), with a
CHANGELOG entry that names the change and how to lift it, because an older `contract_version` is self-declared and
(b) would let any artifact avoid the rule by stating an old version.

## 9. Behavior changes in R6b (A4 #8)

Migrating a tool means: a contract with an `applicability` block; the `--applicability` option; the
`assumption_ledger` key in stdout; and, for each condition, the declared `on_fail`. For conditions whose current
behavior already matches (the tool already refuses, warns or needs toys), nothing changes but the ledger. Where a
condition adds a new `route`, `refuse`, `fail` or `calibrate`, the tool's output or exit code changes for inputs outside
its conditions. R6b lists these per tool in its step 5 (tool, operation, condition, input class, old status/exit,
new status/exit) and asks once (Q2). Recommendation: approve in advance the changes that turn a §7.4 "wrong `ok`
without warning" into `failed`, `incomplete` or a warning, and nothing else.

## 10. Files, owners and approvals

Owners confirmed from `core/OWNERS.json`, the `Owns` lines of the nine `SKILL.md` files and the `Owner:` notes in the
schema `$comment`s. `contracts/vocab/core.json`, `contracts/schemas/tool_contract.json`, `contracts/validate.py` and
`contracts/registry.py` have no named owner in any of these: no `Owns` line names them, `core/OWNERS.json` covers only
`core/`, and the two schemas carry no `Owner:` note. The spec names hep-computing for `core.json`.

| File (R6b) | Change | Owner found | Approval needed |
|---|---|---|---|
| `contracts/vocab/core.json` | `ledger_actions` (new, 5 values), `artifact_statuses` +2, `capability_statuses` +2 with descriptions, `contracts_version` | none named (spec: hep-computing) | yes: A4 #2, #3 |
| `core/status.py` | `ARTIFACT_LABELS` +2 | hep-computing (`modules.status`) | yes: A4 #2 |
| `core/__init__.py` | `CORE_VERSION` minor bump (2.3.0 if first) | core | yes: A4 #3 |
| `contracts/__init__.py` | `CONTRACTS_VERSION` minor bump (3.31.0 if first) | contracts | yes: A4 #3 |
| `contracts/schemas/tool_contract.json` | 1.2.0, `applicability` (§3.1) | none named | yes: A4 #3 |
| `contracts/tool_contract.py` | checks of §3.4 | none named | yes (same approval) |
| `tools/build_applicability_table.py`, `core/stats/applicability_table.json` | generator and generated table (§4) | hep-statistics (table in `core/stats`) | no (new files) |
| `contracts/schemas/ext_statistical_result_v3_31.json` | new overlay (§5.1) | hep-statistics (`Owner:` convention) | yes: A4 #3 (schema) |
| `contracts/validate.py` | `LEDGER_FROM`, overlay dispatch, `_ledger_rules`, gate reasons, `ledger_summary`, `STICKY_STATUSES` +2 (appended), the D7 exemption | none named | yes: A4 #3, #8 (gate output) |
| `contracts/registry.py` | `DEMONSTRATED` +2 | none named | yes |
| hep-detector scripts importing `STICKY_STATUSES` (`calibration_solver.py`, `calorimeter_resolution.py`, `alignment_solver.py`, `calorimeter_cluster_shapes.py`) | no edit proposed; behavior changes through the import (§6) | hep-detector | yes: A4 #2 (Q13) |
| `core/stats/applicability.py`, `core/OWNERS.json` `modules.stats.files` | new module | hep-statistics | no |
| `core/stats/toy_ensemble.py` | `generate` returns auxiliary observables and generation point (ensemble check) | hep-statistics | no; additive |
| `contracts/tool_contracts/<entry stem>.json` for the 10 tools | new contracts | hep-statistics (its tools) | no (shared folder; new files only) |
| the 10 tools, `result_artifact.py` | ledger, option, `on_fail` behavior, caps read from declarations | hep-statistics | A4 #8 for behavior and output changes (§9, Q2, Q6) |
| `skills/hep-statistics/references/applicability.md` | new reference | hep-statistics | no (after R4 is integrated; append-only rules of A2.1) |
| `docs/capability-matrix.md` | status words, `experimental` placement | shared document | no new owner; R6b appends |
| hep-review convention and approval rules (§8.3) | strings only; the gate reads hep-review files | hep-review | yes for the rules (Q15); no hep-review file change in R6b |

## 11. R6b acceptance, made testable

R6b's spec acceptance is "migrated methods behave as their declared `on_fail` when given inputs outside their
applicability conditions; every `on_fail` value has a test". The tests below make that and this design checkable
whatever 10 tools R4 freezes. "The 10 tools" means the first 10 of the list in the R4 record's "Step 0 default tools"
section; R6b reads it there at step 3 and copies it into its own record (tests never read the development record).

| Id | Test | Pass condition |
|---|---|---|
| T1 | Schema | every existing contract validates unchanged; a 1.2.0 contract with `applicability` validates; the same block in a 1.1.0 contract gives `tool.needs_1_2_0` |
| T2 | Contract checks | one negative fixture per code of §3.4 gives exactly that code |
| T3 | Coverage of the migration | each of the 10 tools has a contract with an `applicability` block on every operation the Step 0 table routes to; `tool_contract.py` passes on all of them, including the `--help` check; the generated table is current (`--check`) |
| T4 | `on_fail` per condition | for every declared condition of the 10 tools, a synthetic input outside the condition gives the run status and exit of §3.2 and the ledger item of §5.3 (one parametrized table; a condition without a negative input fails the test) |
| T5 | Every `on_fail` value | across T4 and dedicated fixtures, each of the six values is exercised at least once; the test fails if any value has zero cases |
| T6 | Ledger schema and rules | the overlay validates good items; one negative per code of §5.2; overlay applied from the new version and with `--strict`, not to a 3.30.0 artifact without `--strict` |
| T7 | Ledger propagation | CLI stdout `assumption_ledger` → `result_artifact.py` → `extension.assumption_ledger`, byte-identical items; `calibrate` not done ends `unresolved` at the gate |
| T8 | Vocabularies | `ledger_actions` in `core.json` equals the overlay `action` enum; `artifact_statuses` equals `ARTIFACT_LABELS`; no new value is `warning`, `unverified` or `routed`; `ledger_actions`, the two labels and the two capability statuses are disjoint from `RUN_STATUSES`, the obligation states, the hep-review outcomes and the `failure_states.status` enum. Stated exception: the `on_fail` value `fail` and the `result` values `pass`, `fail` are in `RUN_STATUSES` and `check_results` by design |
| T9 | Gate | one passing and one holding (or failing) case per reason of §8.1; `ledger_summary` lists `warned`, `override`, `optional` and `summary: true` items; an artifact with only passing items and no other reason still `passed`; hash mismatches are `failed` |
| T10 | Labels | `--status` accepts both new labels; sticky propagation; the D7 exemption accepted only with an `evidence_ref` item with `result: pass`, and refused for a self-declared item; gate `unresolved` for each label; hep-detector label tests (`tests/skills/hep_detector/test_t_lbl_pdf_labels.py`, the alignment and calorimeter label tests) still pass with the appended sticky labels |
| T11 | Upload package | the checker runs from an archive without `tests/` (or: no `validated_by` path is opened, asserted by patching `open`); `tools/check_packaging.py` passes; `tools/check_layering.py` passes (no core→contracts read) |
| T12 | Shared conditions | every migrated operation addresses all three; `davies`, `ensemble-consistency`, `flip-flopping` each tested on a tool that declares it applying, or on a test-only contract if none of the 10 does; the ensemble metamorphic test of §4 |
| T13 | Thresholds and caps | each migrated hard-coded threshold equals its declared default; a non-overridable override is `reject`; per operation and declared cap, an input at the limit runs and at limit + 1 is rejected or labeled `outside-validated-range` with the option |
| T14 | Capability statuses | `robust`, `benchmarked` in `core.json` with descriptions; `registry.DEMONSTRATED` contains them; a profile claiming `robust` without tests is `profile.unbacked_capability`; a hep-statistics matrix row claiming grade 4+ without a declaration, or marked experimental, fails the hep-statistics test |

T4 and T5 are the spec's acceptance; the rest guard this design. All are unit tests on synthetic inputs (no toy
campaign); toy-calibration cases use small toy counts that only check the wiring, not coverage.

## 12. Open questions for the user

All decided by recommendation on 2026-12-07 (user: "auto continue with your recommendation"); the chosen option
is the Recommendation column. The decision list is in the record R6a.md, Open issues.

| Id | Question | Options | Recommendation |
|---|---|---|---|
| Q0 | Approve the contract and cross-owner changes of §10 (`core.json`, `core/status.py`, `tool_contract.json` 1.2.0, the overlay, `validate.py`, `registry.py`, contracts and core minor bumps)? Who owns `core.json`, `tool_contract.json`, `validate.py` and `registry.py`? | approve as designed / approve with changes / hold | approve; hep-computing for `core.json` and `core/status.py`, the maintainer for the `contracts/` files with no named owner |
| Q1 | Gate rollout of `gate.ledger_missing` (§8.4): every statistical-result that passes today, in users' projects too, becomes `unresolved` until it has a ledger | (a) all artifacts / (b) new contracts version only | (a), announced in the CHANGELOG |
| Q2 | Pre-approve behavior changes of the 10 tools (§9) | none (ask per tool) / only §7.4 wrong-`ok` fixes / all declared `on_fail` | only §7.4 wrong-`ok` fixes; ask for the rest |
| Q3 | Stickiness of the two labels (§6) | sticky with the evidence-verified producer exemption / not sticky | sticky with the exemption |
| Q4 | Flip-flopping on existing tools (§4) | route to FC without a decision record (output change) / record `not-checked` and hold the gate | record and hold the gate |
| Q5 | `--allow-plugin` and `component-unclosed` (users in hep-statistics, hep-detector, hep-measurement) | label in R6b / leave to R8 | leave to R8 (CRFLUX-R3 closure first) |
| Q6 | Additive output changes: `assumption_ledger` and `warnings` keys in tool stdout, `ledger_summary` in the gate output, `result_artifact.py` fit-status rule for `calibrate`-not-done (§5.4) | approve / ask per change | approve as additive |
| Q7 | `result: inconclusive` with `action: warned` | hold the gate (spec text) / not blocking like other `warned` | hold the gate: the spec lets only `calibrated`/`method-switched` lift `inconclusive` |
| Q8 | `validated_by` (D3) | provenance strings / kept-list tests | provenance strings |
| Q9 | Read a prediction's `validity_domain` in the R6 checker | phase 2 / later (no tool consumes it yet) | later |
| Q10 | `decision_record.json` has no category for the interval-sidedness decision | use `other` / add a category (schema change) | use `other`; the binding is by ref and SHA-256 in `--applicability`, not by category |
| Q11 | §8 deviation: `robust`/`benchmarked` go into `core.json`, but the extra R6 condition on `tested-in-declared-environment` (four-part test set, declarations and ledger) is a hep-statistics rule in `docs/capability-matrix.md`, not the global `core.json` definition | hep-statistics rule / change the global definition (affects profiles and adapters) | hep-statistics rule |
| Q12 | §3.6 deviation: `user-override` becomes an attribute (`override`) instead of a sixth `action` value, so an item records the override and what followed; an outcome override (`holds`) also needs a hep-review approval to pass the gate | attribute (5 actions) / keep `user-override` as an action (spec) | attribute |
| Q13 | Appending the two sticky labels changes what hep-detector's label-carrying scripts (`calibration_solver.py`, `calorimeter_resolution.py`, `alignment_solver.py`, `calorimeter_cluster_shapes.py`) carry, without the D7 exemption (A4 #2) | approve with no hep-detector edit (conservative) / ask hep-detector to adopt the exemption / labels not sticky | approve with no hep-detector edit |
| Q14 | Which R1 model-spec checks are `optional` in opaque mode (listed, never blocking) | decide with R1a/R1b / every model-spec check blocks | decide with R1a/R1b; only checks the method does not need (for example an analytic gradient) |
| Q15 | The gate reads hep-review plans and records to accept a declared assumption or override (§8.3: types `submission`, `verification`, `adjudication`; tier R1 or higher; verdict `supported`) | approve these rules / let hep-review define them | approve, and use `contracts/hep_review.py` checks where they exist |

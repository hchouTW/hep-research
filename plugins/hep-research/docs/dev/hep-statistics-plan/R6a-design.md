# R6a design: applicability declarations, assumption ledger and labels

- Package: R6a (phase 1, order 1.1); implemented by R6b (phase 2). Spec: task edition v10.16, Part B §3.5, §3.6, §3.8,
  §4 R6 and §8.
- Status of this document: design proposal. Nothing here is implemented, and no file under `contracts/` or `core/`
  was changed. Every schema, vocabulary and code change below is a proposal that needs the approvals listed in §10
  before R6b may commit it (A4 #2, #3, #8).
- Development record (source repository only); shipped files never link it.
- Base: integration commit `1e951bbe3` (plugin 0.77.0, contracts 3.30.0, `CORE_VERSION` 2.2.0; the Unreleased section
  of `CHANGELOG.md` is empty).

## 1. Decisions in one table

| # | Question left to R6a by the spec | Decision (proposal) | Section |
|---|---|---|---|
| D1 | Where applicability declarations live | A new optional per-operation block `applicability` in `tool_contract.json`, contract version 1.2.0; no parallel schema | §3 |
| D2 | How it aligns with `fom_design.validity`, `fom_design.assumptions` and theory `validity_domain` | Static input-range conditions reuse `$defs/condition` unchanged; `$defs/condition` itself is not widened, so `contracts/design.py` is untouched; an empty declaration is an error, as `theory.validity_empty` | §3.3 |
| D3 | `validated_by`: provenance strings or kept-list tests | Provenance strings only; never resolved at run time; a development-time test resolves them in the source tree. No `.gitattributes` change | §3.5 |
| D4 | Ledger placement | New version-gated overlay `ext_statistical_result_v3_31.json` (`LEDGER_FROM = "3.31.0"`), applied by `contract_version` like `_v2_2` and `_v2_6` | §5 |
| D5 | `action` vocabulary | New core vocabulary `ledger_actions` (6 values); `result` reuses `check_results` plus `not-checked` | §2, §5 |
| D6 | `component-unclosed` versus `user-supplied` plus a gate rule | Add `component-unclosed`: `user-supplied` is about data provenance, never upgraded, and the gate does not block it today; reusing it would change the gate for every existing `user-supplied` artifact | §6 |
| D7 | Stickiness of the two new labels | Both sticky (added to `STICKY_STATUSES`); only the producer that attaches the evidence writes an artifact without them | §6 |
| D8 | `robust`, `benchmarked` | Added to `capability_statuses` as two grades above `tested-in-declared-environment`; the R6 condition (declarations and ledger exist) is a hep-statistics rule stated in `docs/capability-matrix.md`, not a change of the global definition | §7 |
| D9 | Where the run-time checker lives | `core/stats/applicability.py` (steward hep-statistics), standard library only, never imports `contracts` (layering), reads the shipped contract file by path | §4 |
| D10 | How the gate reports `warned` items without blocking | A new additive key `ledger_summary` in the gate output; the reasons list and the status rule stay as they are | §8 |
| D11 | Behavior change of existing tools | Only where the current behavior is a wrong `ok` without warning (§7.4 of the spec); every such change is listed per tool in R6b step 5 and approved (A4 #8) | §9 |

## 2. Vocabularies: what is reused, what is new

Step 3 found more vocabularies than §3.8 lists. All of them stay separate; no value is reused with a new meaning.

| Vocabulary | Location (verified) | Values | Use in R6 |
|---|---|---|---|
| Run status | `core/status.py` `RUN_STATUSES` (steward hep-computing) | preferred `ok`, `failed`, `refused`, `rejected`, `incomplete`, `not-run`; also in use `passed`, `pass`, `written`, `converged`, `fail`, `not-converged`, `invalid`, `rerun-required`, `error`, `missing-dependency` | `on_fail` maps onto `rejected`, `refused`, `failed`, `incomplete`, `ok` (§3.2). No new run status |
| Artifact labels | `contracts/vocab/core.json` `artifact_statuses` = `core/status.py` `ARTIFACT_LABELS` (kept equal by `tests/core/test_status.py`) | 10 values | Two new: `optimization-biased`, `component-unclosed` (§6) |
| Sticky labels | `contracts/validate.py` `STICKY_STATUSES`, `UPGRADED` (not `core/status.py`, as §3.8 implies) | `failed`, `unvalidated`, `preliminary`, `synthetic`, `asimov`, `user-supplied`; upgraded `observed`, `validated-in-scope` | Add both new labels (D7) |
| Check results | `core.json` `check_results` | `pass`, `fail`, `inconclusive` | Ledger `result`, plus `not-checked` |
| Coverage check kinds | `ext_statistical_result` `coverage.check`; default of `result_artifact.py` | `not-checked`, `toys`, `exact-construction`, `analytic` | Source of the ledger value `not-checked` only |
| Check results of `check_definitions.py` (hep-computing) | `RESULTS` | `pass`, `fail`, `inconclusive`, `not-applicable` | Not used: the ledger omits assumptions that do not apply instead of writing `not-applicable` |
| Tool-contract failure states | `tool_contract.json` `failure_states[].status` | `invalid-input`, `unsupported-range`, `failed`, `incomplete`, `unreadable` | Not used as `on_fail` values; §3.4 states how each `on_fail` must be backed by a failure state with the right exit code |
| Rule-registry obligation states | `core/status.py` docstring, rule registry | `satisfied`, `violated`, `not_applicable`, `unverified`, `unsupported` | Not used |
| Validator finding severities | `contracts/schema.py` `Report` | `error`, `warning`, `unresolved`, ... | Not used |
| Gate outcomes | `publication_gate` | `passed`, `unresolved`, `failed` | New gate reasons use the levels `failed`, `unresolved` only |
| hep-review outcomes | `hep_review_definitions.json` `$defs/outcome` | `supported`, `violated`, `undetermined`, `not-examined`, `not-applicable` | The gate reads `supported` for a reviewed declaration (§8.3) |
| Study decisions | `core/stats/decisions.py` `REASONS` | `within-tolerance`, ... `interval-straddles` | Not used |
| Capability statuses | `core.json` `capability_statuses` (descriptions empty today) | `proposed`, `documented`, `demonstrated-on-synthetic-data`, `tested-in-declared-environment`, `unavailable` | Two new: `robust`, `benchmarked` (§7) |

New values and their collision check (R6b test T8 asserts it):

| New value | Vocabulary | Collides with? |
|---|---|---|
| `reject`, `refuse`, `fail`, `route`, `calibrate`, `warn` | `on_fail` (schema enum of `tool_contract.json` 1.2.0, not a core vocabulary: it is a field of the contract, like `failure_states.status`) | `fail` equals a `check_results` value and an old run status; it is only ever read in the `on_fail` field, and §3.2 maps it to the run status `failed`. The spec fixed these six names; kept |
| `none`, `warned`, `method-switched`, `calibrated`, `declared`, `user-override` | `ledger_actions` (new core vocabulary) | None. `routed`, `warning`, `unverified` are not used |
| `optimization-biased`, `component-unclosed` | `artifact_statuses` | None |
| `robust`, `benchmarked` | `capability_statuses` | None (`docs/capability-matrix.md` status words are `tested`, `unverified`, `proposed`, `not in v1`, `documented`, `demonstrated-on-synthetic-data`) |

`[Proposal]` stays a marker of overridable default thresholds (`build_covariance.py` usage); it is not a vocabulary value.
In declarations it is the boolean `threshold.proposal` (§3.1).

## 3. Applicability declarations: `tool_contract.json` 1.2.0

### 3.1 Schema diff (proposal)

Additive. A 1.0.0 or 1.1.0 contract is unchanged and keeps validating; a contract that uses `applicability` must say
`1.2.0` (new checker finding `tool.needs_1_2_0`, mirroring `tool.needs_1_1_0`).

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
+     "$comment": "1.2.0 (hep-statistics R6): the statistical applicability conditions of this operation, checked at run time by core/stats/applicability.py; each condition names one on_fail; outcomes are written to the assumption ledger of the output",
+     "$ref": "#/$defs/applicability"
+    },
@@ "$defs"
+  "applicability": {
+   "type": "object",
+   "required": ["method", "conditions", "validated_range", "validated_by"],
+   "additionalProperties": false,
+   "properties": {
+    "method": {"$ref": "#/$defs/id"},
+    "conditions": {"type": "array", "items": {"$ref": "#/$defs/applicability_condition"}},
+    "shared": {
+     "$comment": "shared conditions provided centrally by the checker (spec 3.5); each is evaluated only when the operation declares it",
+     "type": "array",
+     "items": {"type": "string", "enum": ["davies", "ensemble-consistency", "flip-flopping"]}
+    },
+    "validated_range": {
+     "$comment": "the _caps.py caps of this operation, each by the name its _caps.exceed call uses; overridable caps go beyond the range with --allow-outside-validated-range (label outside-validated-range), the others are reject",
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
+    "route_to": {
+     "$comment": "required with on_fail route: the operation switched to (tool_id:operation_id, or operation_id of this contract)",
+     "type": "string", "pattern": "^([a-z0-9][a-z0-9_-]{0,63}:)?[a-z0-9][a-z0-9_-]{0,63}$"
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

Notes on the diff:
- The diff uses only keywords in `SUPPORTED_KEYWORDS` of `contracts/schema.py` (no `allOf`, `if`/`then` or
  `uniqueItems`; `tests/contracts/test_schema_keywords.py` checks this). The cross-field rules (`route_to` with
  `route`, `calibration_input` with `calibrate`, unique shared names) are therefore consistency checks of
  `contracts/tool_contract.py` (§3.4).
- The spec's example becomes (operation `profile-interval` of a hypothetical `likelihood_limits` contract):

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
  "shared": ["davies"],
  "validated_range": [{"cap": "multibin-limit bins", "limit": 50, "unit": "1", "overridable": true}],
  "validated_by": ["tests/core/test_wilks_coverage.py"]
}
```

### 3.2 `on_fail` mapping (unchanged from the spec, verified against `core/status.py`)

| `on_fail` | Run status | Exit | Ledger item | Artifact |
|---|---|---|---|---|
| `reject` | `rejected` | 2 | none (no output document beyond the error JSON) | none (`artifact_labels` returns None) |
| `refuse` | `refused` | 1 | in the stdout JSON | none (`refused` is in `_NO_ARTIFACT`) |
| `fail` | `failed` | 1 | in the stdout JSON and the artifact | label `failed` added |
| `route` | that of the target | that of the target | `result: fail`, `action: method-switched`, `method_switched_to` | that of the target |
| `calibrate` (not done) | `incomplete` | 3 | `result: fail`, `action: none` | see §5.4 |
| `calibrate` (done) | that of the calibrated run | 0/1 | `result: fail` (or `pass`), `action: calibrated` or `method-switched` (§3.6 of the spec) | as the run |
| `warn` | `ok` | 0 | `result: fail` or `inconclusive`, `action: warned`; also in the stdout `warnings` list where the tool has one | as the run |

The policy exceptions stay outside applicability: blinding (`core/blinding`, advisory) and the protected-use guard and
permit check (`refused`, exit 3) are not `on_fail` values.

### 3.3 Alignment with the existing validity mechanisms

- `fom_design.validity` (FID-10; evaluated by `contracts/design.py` `condition_holds`, verdict `domain.mismatch`): a
  `static` check embeds exactly a `$defs/condition` object. `$defs/condition` is not widened, so `design.py` and the 3
  contracts that use `validity` today (`charge_confusion_rate`, `design_estimates`, `tracker_resolution`) are not
  affected. R6b's checker evaluates a `static` check with the same semantics as `condition_holds` (min/max over every
  element; None when it cannot be evaluated, which the checker records as `result: not-checked`). The `output_ge` and
  `upstream_bound` kinds are design-only; the checker treats them as not supported (`tool.applicability_kind`, error at
  contract-check time).
- `fom_design.assumptions` (string array, 8 of 21 contracts): untouched. An operation that has both a design block and
  an applicability block keeps the strings for the design report; the applicability `declared` checks are the
  structured, ledger-producing form. No migration of the 8 contracts.
- `ext_theory_spec.json` `validity_domain` (required, `{}` rejected as `theory.validity_empty`): it states where a
  model is valid, a different subject from where a tool was validated. Alignment is by rule, not by reuse: an
  `applicability` block with no conditions and no `validated_range` is `tool.applicability_empty`, as an empty
  validity domain is `theory.validity_empty`. A prediction's `validity_domain` is not read by the R6 checker in phase 2
  (open question Q9).

### 3.4 New consistency checks of `contracts/tool_contract.py` (R6b)

| Code | Rule |
|---|---|
| `tool.needs_1_2_0` | `applicability` in a 1.0.0 or 1.1.0 contract |
| `tool.applicability_empty` | no conditions, no shared conditions and no `validated_range` |
| `tool.on_fail_unbacked` | an `on_fail` of `reject`, `refuse`/`fail`, `calibrate` without a `failure_states` entry with exit 2, 1, 3. Because one exit code means one failure state (`tool.ambiguous_exit`), `refuse` and `fail` share the exit-1 entry; its `meaning` text names both |
| `tool.route_unknown` | `route_to` names no operation of a known contract |
| `tool.route_cycle` | the route graph over all contracts has a cycle |
| `tool.calibration_input_unknown` | `calibration_input` is not an input of the operation |
| `tool.threshold_missing` | a `computed` check with a comparison `op` but no `threshold` |
| `tool.cap_mismatch` | the `validated_range` cap names differ from the `_caps.exceed(...)` names in the entry module (AST scan of string literals), in either direction |
| `tool.applicability_kind` | a `static` check uses `output_ge` or `upstream_bound` |
| `tool.condition_duplicate` | a condition id, or a shared condition name, repeats within the operation |
| `tool.route_target_missing` | `on_fail: route` without `route_to` |
| `tool.calibration_input_missing` | `on_fail: calibrate` without `calibration_input` |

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
{"overrides": [{"condition": "asymptotic-counts", "value": 5, "justification": "..."}],
 "declarations": [{"name": "nested-hypotheses", "justification": "..."}],
 "decision_records": [{"ref": "decisions/sidedness.json", "sha256": "..."}]}
```

- An override of a threshold with `overridable: false` is `reject` (exit 2), as for the non-overridable caps of
  `_caps.py`. An override without `justification` runs, and its ledger item is `action: user-override` without a
  justification, which the gate holds `unresolved` (§8).
- A `declared` check is satisfied only through `declarations`; the ledger item is `result: not-checked`,
  `action: declared`.
- `validated_range` overrides stay on the existing `--allow-outside-validated-range`; nothing changes there.
- The option is a new input of each migrated operation, so each contract lists it (`--help` check). It changes no
  default: without the option every run behaves as declared.

## 4. Run-time checker (R6b): `core/stats/applicability.py`

- Steward hep-statistics; listed in `modules.stats.files` of `core/OWNERS.json`. Standard library only; does not
  import `contracts` (layering: `core/` imports only `core`); reads `contracts/tool_contracts/<tool_id>.json` by path
  (a join into the shipped `contracts/` folder is allowed, A3.1). The contract's schema validity is established at
  development time by `contracts/tool_contract.py`; at run time the checker refuses a file that lacks the block it
  needs (exit 3, `incomplete`: the run cannot classify itself; never exit 0).
- Interface (proposal):

```python
decl = applicability.load("likelihood_limits", "profile-interval")          # the operation's block
applicability.add_argument(subparser)                                        # --applicability FILE
ctx = applicability.Context(decl, args.applicability)                        # overrides, declarations
item = ctx.check("asymptotic-counts", computed=min_expected)                  # -> LedgerItem, raises on reject/refuse
if item.on_fail_fired == "calibrate" and not args.toys: status = "incomplete"
out["assumption_ledger"] = ctx.ledger()                                       # list of dicts (§5.1)
```

- Shared conditions:
  - `davies`: the operation reports which parameters are undefined under H0 (scan parameters). A global p-value or an
    extremum over them with an asymptotic reference distribution fires `route` to the operation's toy, scrambling or
    LEE method (the contract names the target in a condition `davies` with `on_fail: route`). The local p-value may stay
    asymptotic when `asymptotic-counts` passes. `covariance_fit.py break-scan` is the existing pattern.
  - `ensemble-consistency`: compares the declared `likelihood.model_card.ensemble` (or the `EnsembleSpec.kind` given)
    with the kind recorded in the toy output (`toy_ensemble.run` writes `ensemble.kind`); a mismatch is `fail`.
  - `flip-flopping`: see Q4. Proposal for existing tools: with a decision record given (`decision_records`), the item
    is `result: pass` with the record's ref and SHA-256 as `evidence`, and the gate re-verifies the binding through
    `contracts/lineage.py` (the core checker cannot import it); without one, `result: not-checked`, `action: none`,
    which holds the gate `unresolved`. No numerical output changes. New tools may instead `route` to a unified
    construction.
- Hard-coded thresholds (Li–Ma `LOW_COUNT = 10`, a `[Proposal]`; the Poisson mean cap `MAX_MEAN = 1e5` of
  `core/stats/_poisson.py`, which is the "1e5 of ratio-cov" and is a numerical-accuracy cap, so `overridable: false`,
  `reject`) move into declarations as their tools are migrated. During migration the tool reads the value from the
  declaration; a test asserts that the declared value equals the former constant.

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
  "ledger_item": {
   "type": "object",
   "required": ["name", "source", "result", "action"],
   "additionalProperties": false,
   "properties": {
    "name": {"type": "string", "pattern": "^[a-z0-9][a-z0-9_-]{0,63}$"},
    "source": {"type": "string", "pattern": "^(applicability:[a-z0-9][a-z0-9_-]{0,63}|shared:(davies|ensemble-consistency|flip-flopping)|numerical-guard|user-declaration|model-spec)$"},
    "result": {"type": "string", "enum": ["pass", "fail", "inconclusive", "not-checked"]},
    "action": {"type": "string", "enum": ["none", "warned", "method-switched", "calibrated", "declared", "user-override"]},
    "evidence": {"type": ["string", "number", "object"]},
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
     "type": "object", "required": ["default", "value"], "additionalProperties": false,
     "properties": {"default": {"type": "number"}, "value": {"type": "number"}}
    },
    "review": {
     "$comment": "the hep-review answer that approved a declared assumption or an override (8.3)",
     "type": "object", "required": ["record_ref", "sha256", "answer_id"], "additionalProperties": false,
     "properties": {"record_ref": {"type": "string", "minLength": 1}, "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                    "answer_id": {"type": "string", "minLength": 1}}
    },
    "summary": {"type": "boolean"}
   }
  }
 }
}
```

- `validate.py`: `LEDGER_FROM = "3.31.0"`; in the statistical-result branch, after the `_v2_6` overlay,
  `if strict or _at_least(doc.get("contract_version"), LEDGER_FROM): validate(ext, "ext_statistical_result_v3_31.json", ...)`.
  The base schema `ext_statistical_result.json` has no `additionalProperties: false`, so it already accepts the field
  untyped; the base is not edited.
- `action` enum equals the new `core.json` vocabulary `ledger_actions` (test T8 keeps them equal, the
  `ARTIFACT_LABELS` pattern); no profile may extend it (an `x-vocab` would allow namespaced terms the gate cannot
  interpret). The `result` enum is `check_results` plus `not-checked`; `check_results` itself is not extended.

### 5.2 Semantic rules `_ledger_rules` (errors at validation)

| Code | Rule |
|---|---|
| `stats.ledger_duplicate` | (`source`, `name`) repeats |
| `stats.ledger_declared` | `action: declared` needs `result: not-checked` and a `justification` |
| `stats.ledger_switch` | `action: method-switched` needs `method_switched_to` and `result` `fail` or `inconclusive` |
| `stats.ledger_calibrated` | `action: calibrated` needs `calibration` |
| `stats.ledger_override` | `action: user-override` needs `override` |
| `stats.ledger_warned` | `action: warned` needs `result` `fail` or `inconclusive` |

An override without `justification` is valid (the gate holds it, §8), so a run is never refused for a missing text.

### 5.3 Common combinations (spec §3.6, restated as the R6b test table)

| Situation | `result` | `action` | Run status | Gate |
|---|---|---|---|---|
| condition holds | `pass` | `none` | as the run | no effect |
| `warn` fired | `fail`/`inconclusive` | `warned` | `ok` | listed in `ledger_summary`, not blocking |
| `calibrate` not done | `fail` | `none` | `incomplete` | `unresolved` |
| calibrated, approximation holds | `fail` | `calibrated` | as the run | not blocking |
| calibrated, approximation fails, calibrated value used | `fail` | `method-switched` | as the run | not blocking |
| calibration itself failed (for example toy failure rate) | `fail` | `none` | `failed` (`on_fail` of the calibration step) | `failed` via label |
| `route` fired | `fail` | `method-switched` | of the target | not blocking |
| user declaration | `not-checked` | `declared` | as the run | `unresolved` until justified and reviewed |
| user override of a threshold | as evaluated at the overridden value | `user-override` | as the run | `unresolved` without justification |
| valid boundary minimum (§3.7) | `pass` | `none`, `summary: true` | `ok` | listed in `ledger_summary` |

### 5.4 Writing the ledger

- CLIs print `assumption_ledger` (the list) in their stdout JSON. `result_artifact.py` copies `cli["assumption_ledger"]`
  into `extension.assumption_ledger` unchanged and writes the artifact at contract 3.31.0.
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
| `optimization-biased` | "A result whose selection or binning was optimized on the same data it is evaluated on, without held-out or full-procedure calibration; fails nothing, unresolved at the publication gate until the calibration is attached" | yes | `unresolved` (`gate.optimization_biased`) | SEL-4 tools |
| `component-unclosed` | "Produced with a user-defined model, prior, statistic or other registered component whose injection-and-recovery closure is not attached; unresolved at the publication gate" | yes | `unresolved` (`gate.component_unclosed`) | R8 registry |

- D6: `user-supplied` is "supplied by the user without independent verification", a property of data or declarations;
  it is sticky and never upgraded, and today the gate does not look at it at all (verified: `publication_gate` has no
  rule for it). Covering "no closure" with it would need a new gate rule for `user-supplied`, which would change the
  gate outcome of every existing `user-supplied` artifact (for example outputs of `--user-provider`), and closure could
  never lift it. `component-unclosed` is upgradeable by evidence, so it is a different label.
- D7, removal: a consumer of a sticky label must carry it (`status.not_propagated`). The label is dropped only by the
  producer that attaches the evidence in the same artifact: a ledger item `component-closure` or `optimization-bias`
  with `action: calibrated` and `calibration.method` naming the closure or held-out calibration. R6b adds a validation
  rule: an artifact whose ledger has such an item may omit the label even if an input carries it (an explicit,
  tested exemption of `status.not_propagated`, the only one). Alternative (Q3): non-sticky labels with the gate rule
  only, simpler but a downstream result could silently lose the warning.
- Side effects to handle in R6b: `add_status_argument` builds `--status` choices from `ARTIFACT_LABELS`, so every
  script's `--status` accepts the new labels (help texts change; the `tool_contract.py` help check compares flags, not
  choices, so contracts are unaffected); `result_artifact.py` `LABELS` is a separate tuple and gets the two labels;
  `tests/core/test_status.py` keeps `core.json` and `ARTIFACT_LABELS` equal.
- `--allow-plugin` (`covariance_fit.py`, `tail_extrapolation.py`) is not labeled in phase 2: a default
  `component-unclosed` on the in-v1 capability `positron-flux-source-term-fits` would change its output (A4 #8) unless
  the VALIDATION CRFLUX-R3 closure is attached; that decision belongs to R8 (Q5).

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
- The R6 requirement for `tested-in-declared-environment` (applicability declarations and a ledger exist) is a
  hep-statistics rule: it goes into the status words of `docs/capability-matrix.md` for hep-statistics rows and is
  checked by a hep-statistics test (each row claiming `tested`/`robust`/`benchmarked` for a hep-statistics tool names a
  contract with an `applicability` block). Writing it into the global `core.json` text would make every profile and
  adapter capability that claims `tested-in-declared-environment` today non-compliant (profiles under `profiles/`,
  `adapters/*/adapter.json`), which is outside this plan.
- `contracts/registry.py` `DEMONSTRATED` gets `robust` and `benchmarked`, so a profile claiming them must cite tests
  like the two lower grades.
- `docs/capability-matrix.md` adds `robust` and `benchmarked` to its status words. Capability ids in
  `docs/capability-map.json` are not renamed.

## 8. Publication gate

### 8.1 New reasons (all level `unresolved`; status rule unchanged: any reason makes the gate `unresolved` or `failed`)

| Code | Condition |
|---|---|
| `gate.ledger_missing` | `extension.assumption_ledger` absent (an empty list is allowed: nothing applied) |
| `gate.ledger_calibration_missing` | an item `result: fail`, `action: none` |
| `gate.ledger_not_checked` | an item `result: not-checked` with `action` other than `declared` |
| `gate.ledger_override_unjustified` | `action: user-override` without `justification` |
| `gate.ledger_declared_unreviewed` | `action: declared` without `justification`, or without a `review` that resolves (8.3) |
| `gate.ledger_review_unchecked` | a `review` that cannot be resolved (no `base_dir`, file missing): as `gate.ml_input_unchecked` |
| `gate.ledger_inconclusive` | `result: inconclusive` with `action` not `calibrated` or `method-switched` (and not `warned`, see Q7) |
| `gate.ledger_decision_unbound` | a flip-flopping item whose decision record does not verify through `contracts/lineage.py` |
| `gate.optimization_biased` | label `optimization-biased` |
| `gate.component_unclosed` | label `component-unclosed` |

Not blocking: `result: fail` with `action` `calibrated` or `method-switched`; `action: warned`.

### 8.2 `ledger_summary` (D10)

The gate output gains `"ledger_summary": [...]`: every item whose `result` is not `pass`, whose `action` is not `none`,
or with `summary: true`. The existing levels are `failed` and `unresolved`, and the status is `passed` only when no
reason exists, so a non-blocking `warned` cannot be a reason; the summary key carries it. hep-authoring reads the
summary into the report. An additive key of the gate output (Q6).

### 8.3 hep-review correspondence

- A ledger item is named in hep-review as `ledger:<source>#<name>` in the `assumptions` string array of an obligation
  (`hep_review_definitions.json`; no schema change).
- A declared assumption or an override is approved by a review answer to such an obligation with
  `verdict: supported`. The ledger item carries `review: {record_ref, sha256, answer_id}`; the gate resolves the record
  relative to the artifact folder (as `_gate_ml_inputs` does), checks the SHA-256, finds the answer, its obligation and
  the `ledger:` key in that obligation's `assumptions`, and accepts only `supported`.
- hep-review planners can generate one obligation per ledger item that the gate holds; that is a hep-review feature,
  not part of R6b.

### 8.4 Gate rollout (Q1)

The gate is strict and already applies every overlay to every artifact. Applying `gate.ledger_missing` to all
statistical-results turns every artifact that passes today into `unresolved` (verified: `test_statistical_semantics`,
`test_gate_adversarial` and `test_ml_provenance_gate` assert `passed` on artifacts without a ledger). Options:
(a) all artifacts (spec text "requires the ledger to exist"); those tests get a ledger in their fixtures;
(b) only artifacts of contract ≥ 3.31.0, older ones unchanged. Recommendation: (a), because an older
`contract_version` is self-declared and (b) would let any artifact avoid the rule by stating an old version.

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
| `contracts/vocab/core.json` | `ledger_actions` (new), `artifact_statuses` +2, `capability_statuses` +2 with descriptions, `contracts_version` 3.31.0 | none named (spec: hep-computing) | yes: A4 #2, #3 |
| `core/status.py` | `ARTIFACT_LABELS` +2 | hep-computing (`modules.status`) | yes: A4 #2 |
| `core/__init__.py` | `CORE_VERSION` 2.2.0 → 2.3.0 (minor: new labels, new `core/stats` module) | core | yes: A4 #3 |
| `contracts/__init__.py` | `CONTRACTS_VERSION` 3.30.0 → 3.31.0 (minor, additive) | contracts | yes: A4 #3 |
| `contracts/schemas/tool_contract.json` | 1.2.0, `applicability` (§3.1) | none named | yes: A4 #3 |
| `contracts/tool_contract.py` | checks of §3.4 | none named | yes (same approval) |
| `contracts/schemas/ext_statistical_result_v3_31.json` | new overlay (§5.1) | hep-statistics (`Owner:` convention) | yes: A4 #3 (schema) |
| `contracts/validate.py` | `LEDGER_FROM`, overlay dispatch, `_ledger_rules`, gate reasons, `ledger_summary`, `STICKY_STATUSES` +2, the D7 exemption | none named | yes: A4 #3, #8 (gate output) |
| `contracts/registry.py` | `DEMONSTRATED` +2 | none named | yes |
| `core/stats/applicability.py`, `core/OWNERS.json` `modules.stats.files` | new module | hep-statistics | no |
| `contracts/tool_contracts/<tool>.json` for the 10 tools | new contracts | hep-statistics (its tools) | no (shared folder; new files only) |
| the 10 tools, `result_artifact.py` | ledger, option, `on_fail` behavior | hep-statistics | A4 #8 for behavior and output changes (§9, Q2, Q6) |
| `skills/hep-statistics/references/applicability.md` | new reference | hep-statistics | no (after R4 is integrated; append-only rules of A2.1) |
| `docs/capability-matrix.md` | status words | shared document | no new owner; R6b appends |
| hep-review convention (§8.3) | strings only | hep-review | notify; no file change in R6b |

## 11. R6b acceptance, made testable

R6b's spec acceptance is "migrated methods behave as their declared `on_fail` when given inputs outside their
applicability conditions; every `on_fail` value has a test". The tests below make that and this design checkable
whatever 10 tools R4 freezes. "The 10 tools" means the first 10 of the list in the R4 record's "Step 0 default tools"
section; R6b reads it there at step 3 and copies it into its own record (tests never read the development record).

| Id | Test | Pass condition |
|---|---|---|
| T1 | Schema | every existing contract validates unchanged; a 1.2.0 contract with `applicability` validates; the same block in a 1.1.0 contract gives `tool.needs_1_2_0` |
| T2 | Contract checks | one negative fixture per code of §3.4 gives exactly that code |
| T3 | Coverage of the migration | each of the 10 tools has a contract with an `applicability` block on every operation the Step 0 table routes to; `tool_contract.py` passes on all of them, including the `--help` check |
| T4 | `on_fail` per condition | for every declared condition of the 10 tools, a synthetic input outside the condition gives the run status and exit of §3.2 and the ledger item of §5.3 (one parametrized table; a condition without a negative input fails the test) |
| T5 | Every `on_fail` value | across T4 and dedicated fixtures, each of the six values is exercised at least once; the test fails if any value has zero cases |
| T6 | Ledger schema and rules | the overlay validates good items; one negative per code of §5.2; overlay applied from 3.31.0 and with `--strict`, not to a 3.30.0 artifact without `--strict` |
| T7 | Ledger propagation | CLI stdout `assumption_ledger` → `result_artifact.py` → `extension.assumption_ledger`, byte-identical items; `calibrate` not done ends `unresolved` at the gate |
| T8 | Vocabularies | `ledger_actions` in `core.json` equals the overlay `action` enum; `artifact_statuses` equals `ARTIFACT_LABELS`; no new value is `warning`, `unverified` or `routed`; the new values are disjoint from `RUN_STATUSES`, the obligation states and the `failure_states.status` enum |
| T9 | Gate | one passing and one holding case per reason of §8.1; `ledger_summary` lists `warned` and `summary: true` items; an artifact with only passing items and no other reason still `passed` |
| T10 | Labels | `--status` accepts both new labels; sticky propagation and the single D7 exemption; gate `unresolved` for each label |
| T11 | Upload package | the checker runs from an archive without `tests/` (or: no `validated_by` path is opened, asserted by patching `open`); `tools/check_packaging.py` passes |
| T12 | Shared conditions | `davies`, `ensemble-consistency`, `flip-flopping` each tested on a tool that declares it, or on a test-only contract if none of the 10 does |
| T13 | Thresholds | each migrated hard-coded threshold equals its declared default; a non-overridable override is `reject` |
| T14 | Capability statuses | `robust`, `benchmarked` in `core.json` with descriptions; `registry.DEMONSTRATED` contains them; a profile claiming `robust` without tests is `profile.unbacked_capability` |

T4 and T5 are the spec's acceptance; the rest guard this design. All are unit tests on synthetic inputs (no toy
campaign); toy-calibration cases use small toy counts that only check the wiring, not coverage.

## 12. Open questions for the user

| Id | Question | Options | Recommendation |
|---|---|---|---|
| Q0 | Approve the contract and cross-owner changes of §10 (core.json, `core/status.py`, `tool_contract.json` 1.2.0, the overlay, `validate.py`, `registry.py`, contracts 3.31.0, core 2.3.0)? Who owns `core.json`, `tool_contract.json` and `validate.py`? | approve as designed / approve with changes / hold | approve; record hep-computing as the owner to consult for `core.json` and `core/status.py`, and the maintainer for the `contracts/` files with no named owner |
| Q1 | Gate rollout of `gate.ledger_missing` (§8.4) | (a) all artifacts / (b) contract ≥ 3.31.0 only | (a) |
| Q2 | Pre-approve behavior changes of the 10 tools (§9) | none (ask per tool) / only §7.4 wrong-`ok` fixes / all declared `on_fail` | only §7.4 wrong-`ok` fixes; ask for the rest |
| Q3 | Stickiness of the two labels (§6) | sticky with the producer exemption / not sticky | sticky with the exemption |
| Q4 | Flip-flopping on existing tools (§4) | route to FC without a decision record (output change) / record `not-checked` and hold the gate | record and hold the gate |
| Q5 | `--allow-plugin` and `component-unclosed` | label in R6b / leave to R8 | leave to R8 (CRFLUX-R3 closure first) |
| Q6 | Additive output changes: `assumption_ledger` and `warnings` keys in tool stdout, `ledger_summary` in the gate output, `result_artifact.py` fit-status rule for `calibrate`-not-done (§5.4) | approve / ask per change | approve as additive |
| Q7 | `result: inconclusive` with `action: warned` | hold the gate (spec text) / not blocking like other `warned` | hold the gate: the spec lets only `calibrated`/`method-switched` lift `inconclusive` |
| Q8 | `validated_by` (D3) | provenance strings / kept-list tests | provenance strings |
| Q9 | Read a prediction's `validity_domain` in the R6 checker | phase 2 / later (no tool consumes it yet) | later |
| Q10 | `decision_record.json` has no category for the interval-sidedness decision | use `other` / add a category (schema change) | use `other`; the binding is by ref and SHA-256 in `--applicability`, not by category |

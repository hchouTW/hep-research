# R10a design: the shared cutflow format `cutflow/1`

- Spec: task specification Part B §3.4, §4 R10; consumers §6.6 SEL-1 to SEL-6, §7.2 (cutflow property), §7.3 (cut-swap
  metamorphic test)
- Status of this document: **proposal**, for the user's confirmation (A6.1: a design-only package is done when the user
  has confirmed it). Nothing here is implemented; R10b implements the schema, the validator and the reading in
  `make_yield_table.py` after confirmation and after the coordination points of §9 are answered.
- Development record (source repository only); shipped files never link it.

## 1. Purpose and division of work

`cutflow/1` fixes, as one machine-readable document, what the plugin's existing practice already asks a cutflow to
report: per selection step and per sample the unweighted count n, Σw and Σw² (hep-measurement
`references/weights-normalization.md`, section "Cutflows" and "Negative weights"). It is the L0 input of the
cutflow inference of SEL-2 to SEL-6 and an alternative input of `make_yield_table.py`.

| Concern | Owner | What `cutflow/1` does about it |
|---|---|---|
| Step names, step definitions, order, regions, yield tables | hep-measurement (`analysis-design.md` N8, `weights-normalization.md`, `make_yield_table.py`) | Carries the names and definitions; never decides them. Step names are N8 entities (`selection`, `region`) |
| Producing counts, weight sums and event-level pass flags | hep-computing (`analysis-data-pipelines.md`, `adapters/root-uproot`) | Fixes the shape the producer writes; the format does not compute anything |
| Inference on cutflows (efficiencies, correlations, optimization bias, variations, comparisons) | hep-statistics (SEL-2 to SEL-6) | Supplies exactly the inputs those items need (§7); the validator only checks internal consistency |
| The schema file and the contracts version | shared contract (`contracts/schemas/`, coordinated, A4 #3) | New schema `contracts/schemas/cutflow.json`; contracts minor bump in R10b |

## 2. Existing practice the design keeps (verified 2026-12-07 at FORK 1e951bbe3)

- `weights-normalization.md` "Cutflows": each step reports name, N, sumw and sqrt(sumw2), by data and process;
  unweighted counts of nested cuts do not increase, signed yields can. "Negative weights": store N, positive and
  negative counts, sumw, sumw2 and sumabsw by sample, region and bin; `N_eff = sumw^2/sumw2` is not a Poisson count.
- `examples/end-to-end-sample/run.py` writes `cutflow.csv` with columns `sample, cut, entries, sumw, sumw2`. Its five
  steps are **not a linear chain**: `CR: njet == 3` and `SR: njet >= 4` both hang off `njet >= 3`
  (`tests/examples/test_end_to_end_sample.py` checks CR + SR = `njet >= 3`). The format must therefore allow a tree of
  steps, not only a chain.
- RDataFrame `Report()` (`adapters/root-uproot/assets/rdf_cutflow_analysis.cpp`, `pyroot_rdf_cutflow_analysis.py`)
  prints unweighted pass counts and efficiencies only; `analysis-data-pipelines.md` says to add Σw and Σw² per node for
  a weighted cutflow and to merge them across chunks.
- Field names in use: `sumw`, `sumw2` (end-to-end sample, `skills/hep-computing/assets/histograms.example.json`,
  `coffea_dijet_processor.py`, `make_synthetic_nanoaod.py`, the `sumw2` kind of `ext_response_v2_8.json`). The format
  reuses them.
- measurement-spec `selections[]` carry `name`, `definition` and `conditional_denominator`
  (`contracts/schemas/ext_measurement_spec.json`); the conditional denominator of a cutflow step is its parent step.
- Profile cut-flow ledgers (for example the cosmic-ray profile's "Cut-flow ledger" YAML) describe each cut
  qualitatively (failure mode, efficiency source, correlations). `cutflow/1` holds numbers; it links to such ledgers
  and to measurement-spec selections by name and never duplicates them.
- Standalone versioned documents with a `"schema": "<name>/1"` constant, validated by `contracts/schema.py` plus a
  semantic module, are the established form for non-artifact formats (`efficiency-map/1`, `selection-record/1`,
  `input-signature/1`, ...); the reconstruction sidecars also carry `required_extensions`, and a reader stops at an
  unknown required one (`contracts/sidecar_reader.py`).

## 3. Form of the document

**Proposal A (recommended): a standalone document `cutflow/1`**, schema `contracts/schemas/cutflow.json`, semantic
rules and reader in a new `contracts/cutflow.py`. It is not an envelope artifact type: no change to
`envelope.json`'s `artifact_type` enum, to `contracts/validate.py`'s artifact path or to any capability, so every
existing artifact keeps its outcome (contracts minor bump, the precedent of 3.18.0-3.28.0).

Proposal B: a new artifact type `cutflow` with an `ext_cutflow.json` extension inside the envelope (provenance,
`status` array, `data_exposure` for free). Cost: envelope enum change, new `artifact_type` handling in
`validate.py`, gate behaviour to define. Not recommended for /1: provenance needs are covered by `producer` and the
per-sample `status_label`; an envelope can still wrap a `cutflow/1` document later through an `outputs` reference.

**Why the reader lives in `contracts/`**: `tools/check_layering.py` forbids `core/` from importing `contracts`, and
`contracts.schema.validate` is the only schema validator. So the rules go into `contracts/cutflow.py`, and every
consumer must be able to import `contracts`: `make_yield_table.py` (skills may import core and contracts) and
`cutflow_stats.py`. **Consequence for SEL-2 to SEL-6**: `cutflow_stats.py` must be a skill script
(`skills/hep-statistics/scripts/cutflow_stats.py`), not a `core/stats` module, or it must take a view object from a
skill-level caller. Recorded as open question Q2.

## 4. Data model

### 4.1 Steps: a rooted tree

- `steps` is an array of step objects in topological order: exactly one root (`parent: null`, `kind: "initial"`, the
  population every efficiency is ultimately conditional on, for example all generated events, or all triggered
  events); every other step names an earlier step as `parent`.
- A linear cutflow is the special case where each step's parent is the step before it. Branches express regions that
  split off a common selection (the end-to-end sample's CR and SR). Sibling steps may overlap; the format says nothing
  about sibling overlap except through event-level flags (§4.5).
- The events passing a step are a subset of those passing its parent. This is the "nested" relation of R10's
  correctness conditions: every count rule below is checked along parent-to-child edges.
- `kind` is `initial`, `selection` or `region` (the N8 kinds are `selection` and `region`); `definition` is the
  human-readable predicate; optional `measurement_selection` names the measurement-spec selection this step
  implements, whose `conditional_denominator` should describe the parent step (not checked by the validator; see Q15).
- Step names are unique within a document and are N8 names (level floor C2, judged by the naming engine of
  hep-computing, not by this validator).

### 4.2 Samples

Each sample has one entry per step, keyed by step name in `yields`.

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | unique; an N7 sample name |
| `kind` | yes | `data`, `mc` or `published` (a cutflow copied from a publication, for recasting validation, SEL-6; Q7) |
| `status_label` | yes | an artifact label (`x-vocab: artifact_statuses`): `synthetic`, `observed`, `user-supplied`, ... |
| `weights` | yes | `unit`, `non-negative` or `signed`: a declaration the validator uses (§5) |
| `generator` | for `mc` | generator and version, free text |
| `normalization` | for `mc` | `{"applied": bool, "kind": <normalization_kinds term, required when applied>, "description": "..."}`, for example the full-production signed generator-weight denominator of `weights-normalization.md` |
| `source` | for `published` | citation or record identifier and table |
| `initial_count` | no | `fixed` (for example a generated sample of fixed size) or `poisson`: the counting model of the root step, needed by SEL-2 for yield covariances and for the correlation of per-bin yields |
| `process_role` | no | `signal`, `background` or `other`, for SEL-4 figures of merit |
| `yields` | yes | object: step name to entry (§4.3) |
| `weight_products` | no | cross-step weight products C_ab (§4.4) |
| `events` | no | reference to an event-level table (§4.5) |

### 4.3 Entries

An entry is exactly one of three forms:

1. **Counts**: `n` (integer ≥ 0), `sumw`, `sumw2` (≥ 0), and the optional sign components `n_pos`, `n_neg`,
   `sumw_pos`, `sumw_neg` (both magnitudes ≥ 0, so Σw⁺ − Σw⁻ = Σw) and `sumabsw`; optional `weight_change`
   (`{"description": "...", "kind": "scale-factor" | "reweight" | "other"}`) declares that the weights of this
   sample differ at this step from those at the parent step; optional `bins` (§4.6). A `published` sample gives
   `sumw` (the published yield) and optionally `uncertainty` as published; `n` is optional there.
   With `weights: "unit"`, `sumw` and `sumw2` may be omitted: they equal `n` by declaration, which is not an
   assumption (R10: "when unit weights are declared, Σw² = n").
2. **Missing**: `{"missing": <missing_markers term>}`: `not-applicable` (the step does not apply to this sample, for
   example a truth-matching step for data; count rules then compare a child with its nearest applicable ancestor),
   `not-provided` or `unknown` (run status `incomplete`).
3. **Masked**: `{"masked": {"reason": "blinded", "policy_ref": "..."}}`: a value withheld by the collaboration's
   blinding policy (Q8). Neither incomplete nor wrong; consumers print it as masked and never infer it.

A step key absent from `yields` is read as `not-provided` (Q5).

### 4.4 Weight changes and cross-step products

R10 asks for the cross-step products Σ w⁽ʲ⁾w⁽ᵏ⁾ when weights change at a step. With wᵢ⁽ᵃ⁾ the weight of event i at
step a and b a descendant of a, C_ab = Σ_{i∈b} wᵢ⁽ᵃ⁾wᵢ⁽ᵇ⁾ (SEL-2's definition; C_aa = Σw²_a).

- When no step on the path from a to b declares a weight change, C_ab = Σw²_b, so it is derived and never stored.
- When one does, the producer either lists `weight_products: [{"ancestor": a, "descendant": b, "value": C_ab}]` for
  every affected ancestor-descendant pair on the paths through the changed step, or supplies the event table (§4.5),
  from which every C_ab is computed. Pairs not on one root-to-leaf path (siblings) have no C_ab.
- If neither is supplied the document is still valid; the reader reports `covariance_inputs: "insufficient"` for that
  sample, and SEL-2 returns `incomplete` for the weighted covariance (Q14: SEL-2's text says "otherwise route to the
  bootstrap", but a bootstrap needs the same event-level weights).

### 4.5 Event-level table (optional)

`events` references a separate file, because event lists do not belong inside a JSON document:

```json
"events": {"path": "ttbar_events.csv", "sha256": "<hex of the file bytes>", "format": "csv",
           "key_columns": ["run", "event"], "weight_column": "w",
           "flag_semantics": "predicate",
           "flag_columns": {"mass_window_100_300": "pass_mass", "njet_ge3": "pass_njet3", "...": "..."},
           "step_weight_columns": {"sr_njet_ge4": "w_sr"}, "bin_column": null}
```

- One row per event of the root step. `path` is relative to the cutflow file; the sha256 binds it.
- `flag_semantics: "predicate"`: the column of step s holds the step's **own** predicate evaluated for every event,
  `1`, `0`, or empty where it cannot be evaluated (for example a leading-muon cut on an event without muons). Survival
  at s is the AND of the predicates along the path from the root. This is what N−1 efficiencies and factorization
  tests (SEL-3) and the cut-swap metamorphic test (§7.3) need.
- `flag_semantics: "cumulative"`: the column holds survival at s (what a `Filter` chain gives for free). N−1 and
  factorization are then not computable, and SEL-3 must say so (route or incomplete), never approximate.
- `step_weight_columns` gives the weight at each step that declares a weight change; other steps inherit the parent's
  weight. Without `weight_column` the sample has unit weights.
- `key_columns` identify events across documents, for synchronization (SEL-6: discordant events b + c are listed by
  key).
- CSV (optionally gzip-compressed) keeps the reader standard-library only (§2.2 F5 of the spec). A bit-mask column or
  a columnar binary format are alternatives (Q6).

### 4.6 Binned cutflows (optional)

A top-level `binning` (`{"variable", "unit", "edges", "assignment": "fixed", "outside": "explicit" | "dropped"}`) makes
every counts entry carry `bins`, an array of counts objects (one per bin) plus an optional `outside` counts object.
`assignment: "fixed"` declares that each event stays in one bin for all steps (a truth variable, or a reconstructed
variable defined before the root step), so every count rule holds bin by bin. Cutflows whose binning variable changes
between steps (bin migration) are not covered by /1 (Q9). When top-level totals are given beside `bins`, the validator
checks that the bins (plus `outside`, when explicit) add up to them.

### 4.7 Identity, provenance, extensions

`cutflow_id` (required), `description`, `measurement_spec_ref` (an `artifact_id`), `producer`
(`{"tool", "version", "code_ref"}`), and the sidecar extension mechanism: `required_extensions` (namespaced ids; a
reader stops at an unknown one) and `extensions` (an object of optional blocks, ignored and reported by readers that do
not know them). SEL items that need more (for example variant groups for SEL-4/SEL-5, or sample splits for held-out
optimization) add namespaced extension blocks without a `cutflow/2` (Q13).

## 5. Validator rules (`contracts/cutflow.py`)

Statuses follow §3.5 of the spec and `core/status.py`: `rejected` exit 2 for unusable input (schema or consistency
violation), `incomplete` exit 3 for missing required information, `ok` exit 0. No `refused`: the validator gives no
verdict on the physics. All findings are collected and reported together (as `contracts.schema` does).

Tolerance: equalities and inequalities between floating sums use a relative tolerance τ = 1e-9 `[Proposal]` of the
larger magnitude involved (sums accumulated in a different order differ by rounding). A user override
(`--rel-tol`) is echoed in the report (Q11). Integer counts are compared exactly.

| Id | Rule | Outcome |
|---|---|---|
| CF-01 | Schema (`contracts/schemas/cutflow.json`); booleans are not numbers; every number finite (no NaN or infinity) | rejected |
| CF-02 | Step tree: unique names, one root of kind `initial`, every parent named earlier, no unknown step key in `yields` | rejected |
| CF-03 | **Unweighted counts never rise**: n_child ≤ n_parent on every edge (nearest applicable ancestor across `not-applicable`), also bin by bin; also n_pos and n_neg when no weight change is declared | rejected |
| CF-04 | **Missing Σw²**: a `non-negative` or `signed` sample with a counts entry without `sumw2` (never assumed equal to Σw) | incomplete |
| CF-05 | Missing data: an entry `not-provided` or `unknown`, an absent step key, a missing `sumw` for a weighted sample, a referenced event file that does not exist | incomplete |
| CF-06 | Unit weights: `sumw` = n and `sumw2` = n when given; `n_neg` = 0 and `sumw_neg` = 0 when given | rejected |
| CF-07 | Cauchy-Schwarz: n = 0 ⇒ sumw = sumw2 = 0; n > 0 ⇒ sumw2 ≥ sumw²/n (holds for signed weights). Non-negative weights also: sumw ≥ 0 and sumw2 ≤ sumw² | rejected |
| CF-08 | Components: sumw_pos − sumw_neg = sumw; sumabsw = sumw_pos + sumw_neg; n_pos + n_neg ≤ n (zero weights allowed); `non-negative` ⇒ sumw_neg = 0 | rejected |
| CF-09 | **Undeclared weight change**: with no `weight_change` at the child, the weights are those of the parent restricted to a subset, so sumw2, sumw_pos, sumw_neg and sumabsw cannot rise, and for `non-negative` weights sumw cannot rise; any rise beyond τ | rejected |
| CF-10 | Weight products: each pair is ancestor-descendant on one path; C_aa = sumw2_a; \|C_ab\| ≤ sqrt(C_aa C_bb); a pair given where no weight change lies on the path must equal sumw2_b | rejected |
| CF-11 | Event table: sha256 matches; columns exist; flags in {1, 0, empty}; recomputed n, sumw, sumw2 (and components) per step equal the aggregates (n exactly, sums within τ); with `predicate` flags, survival is the AND along the path | rejected |
| CF-12 | Bins: `bins` length = number of bins; bins (+ `outside`) add up to the totals when both are given; CF-03 to CF-09 per bin | rejected |
| CF-13 | Published samples: no CF-04 (their uncertainty is as published, or absent and reported `uncertainty: not-given`); CF-03 applies only if `n` is given | — |
| CF-14 | Masked entries: never incomplete; a warning (finding only, status unchanged) when a masked value equals the parent minus the unmasked siblings because the siblings partition the parent (the leak `core/blinding/residual.py` lists for event removal: totals elsewhere) | warning |

What the rules cannot catch, stated in the reference R10b writes:

- CF-09 sees a weight change only when it raises a non-increasing quantity. A scale factor below one at a step with no
  declaration leaves no signature in the aggregates; only the event table (CF-11) exposes it.
- CF-07 catches √Σw² stored as Σw² only when w̄ > (w_rms/w̄)/√n (about 1/√n for near-uniform weights); small normalized
  MC weights pass it (R10's correctness conditions).
- Σw² is not required to be monotone when a weight change is declared; Σw can rise for signed weights or declared
  changes.

Reader output (a JSON report; the proposed CLI is the `validate` subcommand of the new contracts module, with `FILE` and `--rel-tol X`):
`status`, `findings[{severity, path, code, message}]`, and a `derived` block per sample: the resolved step path, the
effective Σw/Σw² for unit weights, and `covariance_inputs` (`aggregate` when no weight change is declared,
`weight-products`, `events`, or `insufficient`). Library API for consumers: `read_cutflow(document, base_dir) ->
(report, view)`; consumers act only on a document whose status is `ok`, or, explicitly, on the complete parts of an
`incomplete` one.

## 6. Schema proposal (`contracts/schemas/cutflow.json`)

Written in the JSON-Schema subset of `contracts/schema.py` (`x-vocab` for core vocabularies). Rules the subset cannot
state (requiredness by sample kind, finiteness, booleans) are CF-01/CF-04/CF-05/CF-13 in code.

```json
{
 "$comment": "cutflow/1 (hep-statistics plan R10, Part B 3.4): per-step counts and weight sums of a tree of selection steps, per sample. Read through contracts/cutflow.py, not an artifact type.",
 "type": "object",
 "required": ["schema", "cutflow_id", "steps", "samples"],
 "additionalProperties": false,
 "properties": {
  "schema": {"const": "cutflow/1"},
  "cutflow_id": {"type": "string", "minLength": 1},
  "description": {"type": "string"},
  "measurement_spec_ref": {"type": "string", "minLength": 1},
  "producer": {"type": "object", "additionalProperties": false,
   "properties": {"tool": {"type": "string"}, "version": {"type": "string"}, "code_ref": {"type": "string"}}},
  "binning": {"$ref": "#/$defs/binning"},
  "steps": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/step"}},
  "samples": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/sample"}},
  "required_extensions": {"type": "array", "items": {"type": "string", "pattern": "^[a-z0-9-]+:[a-z0-9-]+$"}},
  "extensions": {"type": "object"}
 },
 "$defs": {
  "name": {"type": "string", "minLength": 1},
  "nonneg": {"type": "number", "minimum": 0},
  "count": {"type": "integer", "minimum": 0},
  "step": {"type": "object", "required": ["name", "kind", "parent", "definition"], "additionalProperties": false,
   "properties": {"name": {"$ref": "#/$defs/name"}, "kind": {"enum": ["initial", "selection", "region"]},
                  "parent": {"anyOf": [{"type": "null"}, {"$ref": "#/$defs/name"}]},
                  "definition": {"$ref": "#/$defs/name"}, "measurement_selection": {"$ref": "#/$defs/name"}}},
  "sample": {"type": "object", "required": ["name", "kind", "status_label", "weights", "yields"], "additionalProperties": false,
   "properties": {"name": {"$ref": "#/$defs/name"}, "kind": {"enum": ["data", "mc", "published"]},
                  "status_label": {"type": "string", "x-vocab": "artifact_statuses"},
                  "weights": {"enum": ["unit", "non-negative", "signed"]},
                  "generator": {"$ref": "#/$defs/name"}, "source": {"$ref": "#/$defs/name"},
                  "normalization": {"type": "object", "required": ["applied"], "additionalProperties": false,
                   "properties": {"applied": {"type": "boolean"}, "kind": {"type": "string", "x-vocab": "normalization_kinds"},
                                  "description": {"type": "string"}}},
                  "initial_count": {"enum": ["fixed", "poisson"]},
                  "process_role": {"enum": ["signal", "background", "other"]},
                  "yields": {"type": "object", "additionalProperties": {"$ref": "#/$defs/entry"}},
                  "weight_products": {"type": "array", "items": {"type": "object", "required": ["ancestor", "descendant", "value"],
                   "additionalProperties": false, "properties": {"ancestor": {"$ref": "#/$defs/name"},
                   "descendant": {"$ref": "#/$defs/name"}, "value": {"type": "number"}}}},
                  "events": {"$ref": "#/$defs/events"}}},
  "entry": {"oneOf": [{"$ref": "#/$defs/counts_entry"},
                      {"type": "object", "required": ["missing"], "additionalProperties": false,
                       "properties": {"missing": {"type": "string", "x-vocab": "missing_markers"}}},
                      {"type": "object", "required": ["masked"], "additionalProperties": false,
                       "properties": {"masked": {"type": "object", "required": ["reason"], "additionalProperties": false,
                        "properties": {"reason": {"enum": ["blinded"]}, "policy_ref": {"type": "string"}}}}}]},
  "counts": {"type": "object", "additionalProperties": false,
   "anyOf": [{"required": ["n"]}, {"required": ["sumw"]}],
   "properties": {"n": {"$ref": "#/$defs/count"}, "sumw": {"type": "number"}, "sumw2": {"$ref": "#/$defs/nonneg"},
                  "n_pos": {"$ref": "#/$defs/count"}, "n_neg": {"$ref": "#/$defs/count"},
                  "sumw_pos": {"$ref": "#/$defs/nonneg"}, "sumw_neg": {"$ref": "#/$defs/nonneg"},
                  "sumabsw": {"$ref": "#/$defs/nonneg"}, "uncertainty": {"$ref": "#/$defs/nonneg"}}},
  "counts_entry": {"type": "object", "additionalProperties": false,
   "anyOf": [{"required": ["n"]}, {"required": ["sumw"]}, {"required": ["bins"]}],
   "properties": {"n": {"$ref": "#/$defs/count"}, "sumw": {"type": "number"}, "sumw2": {"$ref": "#/$defs/nonneg"},
                  "n_pos": {"$ref": "#/$defs/count"}, "n_neg": {"$ref": "#/$defs/count"},
                  "sumw_pos": {"$ref": "#/$defs/nonneg"}, "sumw_neg": {"$ref": "#/$defs/nonneg"},
                  "sumabsw": {"$ref": "#/$defs/nonneg"}, "uncertainty": {"$ref": "#/$defs/nonneg"},
                  "weight_change": {"type": "object", "required": ["description"], "additionalProperties": false,
                   "properties": {"description": {"$ref": "#/$defs/name"}, "kind": {"enum": ["scale-factor", "reweight", "other"]}}},
                  "bins": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/counts"}},
                  "outside": {"$ref": "#/$defs/counts"}}},
  "binning": {"type": "object", "required": ["variable", "unit", "edges", "assignment", "outside"], "additionalProperties": false,
   "properties": {"variable": {"$ref": "#/$defs/name"}, "unit": {"type": "string"},
                  "edges": {"type": "array", "minItems": 2, "items": {"type": "number"}},
                  "assignment": {"const": "fixed"}, "outside": {"enum": ["explicit", "dropped"]}}},
  "events": {"type": "object", "required": ["path", "sha256", "format", "key_columns", "flag_semantics", "flag_columns"],
   "additionalProperties": false,
   "properties": {"path": {"$ref": "#/$defs/name"}, "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                  "format": {"const": "csv"}, "key_columns": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/name"}},
                  "weight_column": {"$ref": "#/$defs/name"}, "flag_semantics": {"enum": ["predicate", "cumulative"]},
                  "flag_columns": {"type": "object", "additionalProperties": {"$ref": "#/$defs/name"}},
                  "step_weight_columns": {"type": "object", "additionalProperties": {"$ref": "#/$defs/name"}},
                  "bin_column": {"$ref": "#/$defs/name"}}}
 }
}
```

No required field names an experiment-specific quantity (`check_layering.py` schema scan); normalization uses the core
`normalization_kinds` vocabulary, so luminosity, exposure and live time are all expressible.

## 7. What each consumer needs, and where it is

| Consumer | Needs | Provided by |
|---|---|---|
| SEL-1 efficiencies (two-step use) | k, n; weighted: Σw and Σw² of pass and total, Σ w_pass w_total | a two-step cutflow; with unchanged weights Σ w_pass w_total = Σw²_pass (§4.4) |
| SEL-2 conditional and cumulative efficiencies | n per step and the parent relation; Σw, Σw²; C_ab when weights change; sign components; per-bin values; root counting model | §4.1, §4.3, §4.4, §4.6, `initial_count`; zero-count steps are valid input (§7.2 property: following conditional efficiencies `null` with a reason) |
| SEL-3 N−1, factorization, region overlap | per-event predicate flags, region steps, event keys | §4.5 with `flag_semantics: "predicate"`; `cumulative` flags make SEL-3 say it cannot compute N−1 |
| SEL-4 optimization statistics | signal and background yields per candidate cut, which data were used | `process_role`; candidate cuts as steps (nested candidates as a chain); variant groups and sample splits as an extension block (Q13) |
| SEL-5 cut variations (Barlow subset) | nested variants (subset relation), per-variant yields; partial overlaps need events | parent links give the subset relation; §4.5 for partial overlaps (UNC-2 owns the cases without event flags) |
| SEL-6 data/MC, sync, published | conditional efficiencies of both sides with the same step names; event keys for sync; published yields with their stated uncertainties | one document with data and MC samples; two documents with the same steps and `events.key_columns`; `kind: "published"` (Q7) |
| §7.3 cut-swap metamorphic test | re-evaluating a swapped pair of adjacent predicates | §4.5 predicate flags |
| `make_yield_table.py` | region, sample, yield, uncertainty | §8 |

## 8. Reading in `make_yield_table.py` (R10b, hep-measurement's file)

- New input `--cutflow FILE`, exclusive with `--input CSV`; the CSV path and its output stay unchanged (Part B §10
  risk row: "`make_yield_table.py` keeps the old CSV input"). `--status` stays required.
- The file is read through `contracts.cutflow.read_cutflow`. `rejected` → exit 2 with the script's one-line text error
  (its existing convention); `incomplete` → exit 3 with a one-line reason (Q10: a new exit code for this script, or
  print the table without the missing uncertainties and exit 0).
- Rows: by default the steps of kind `region` (else the leaves of the tree); `--step NAME` (repeatable) selects others.
  Region = step name, sample = sample name, yield = Σw (n for unit weights), uncertainty = √Σw²; published samples show
  their stated uncertainty; masked entries print `masked (blinded)`; `not-applicable` entries are left out. A label
  column shows each sample's `status_label`.
- `--totals` in cutflow mode adds only `mc` samples (data and published samples are not expected yields), with the
  same "uncertainties added in quadrature (assumes independent samples)" line. This differs from the CSV mode, which
  sums every row; stated in the help text.
- No efficiencies are printed: point efficiencies without uncertainties are exactly the gap SEL-2 fills.

## 9. R10b deliverables and coordination

| Deliverable | Path | Coordination |
|---|---|---|
| Schema | `contracts/schemas/cutflow.json` | A4 #3 (schema, contracts minor bump with a comment block in `contracts/__init__.py`) |
| Reader, rules, CLI | `contracts/cutflow.py` | contract module; rules agreed with hep-measurement |
| `--cutflow` input | `skills/hep-measurement/scripts/make_yield_table.py` | A4 #2 hep-measurement; adds exit 3 if Q10 is answered that way |
| Example file | `skills/hep-measurement/assets/cutflow.synthetic.json` (+ its events CSV), derived from the end-to-end sample's synthetic generator | A4 #2 hep-measurement (the spec also allows `examples/`) |
| Link from the convention | one sentence in `weights-normalization.md` "Cutflows" naming `cutflow/1` | A4 #2 hep-measurement |
| Tests | `tests/contracts/test_cutflow.py` (rules, the three acceptance errors, property and metamorphic tests), additions to `tests/skills/hep_measurement/test_yield_table.py` | none |
| Optional | `examples/end-to-end-sample/run.py` also writes `cutflow.json`; `extract_names.py --surface N8` reads `cutflow/1` step names | hep-measurement; may be deferred (Q15) |

R10b's test plan (four-part set of §7.1 adapted to a validator):

- Oracle: hand-computed fixtures, including the example of §10.
- Negative benchmarks, one per acceptance error of R10: a step whose n rises (CF-03), a weighted sample without Σw²
  (CF-04, exit 3), an undeclared weight change (the SR scaled by 1.4 with n = 2000 ≤ 3000: Σw² = 141,120 > 108,000,
  CF-09); plus CF-07, CF-08, CF-10, CF-11 (hash mismatch, flags inconsistent with counts), a boolean as a count and a
  NaN (CF-01).
- Property (Hypothesis): any random event set with weights and predicates, aggregated by an independent reference,
  validates `ok`; storing √Σw² in place of Σw² is caught whenever w̄ > (w_rms/w̄)/√n.
- Metamorphic: swapping two adjacent steps whose predicates commute leaves the final n bitwise unchanged and the
  document valid (spec §7.3).
- Label propagation: `make_yield_table.py --cutflow` prints each sample's label; a masked entry is never printed as a
  number.

## 10. Example (illustrative, synthetic numbers; checked against CF-03, CF-07, CF-09 and CF-10)

```json
{"schema": "cutflow/1", "cutflow_id": "dimuon_demo_cutflow_v1",
 "steps": [
  {"name": "all_generated", "kind": "initial", "parent": null, "definition": "all events of the production"},
  {"name": "mass_window_100_300", "kind": "selection", "parent": "all_generated", "definition": "100 <= m < 300 GeV"},
  {"name": "njet_ge3", "kind": "selection", "parent": "mass_window_100_300", "definition": "njet >= 3"},
  {"name": "cr_ttbar_njet_eq3", "kind": "region", "parent": "njet_ge3", "definition": "njet == 3"},
  {"name": "sr_njet_ge4", "kind": "region", "parent": "njet_ge3", "definition": "njet >= 4"}],
 "samples": [
  {"name": "ttbar_synthetic", "kind": "mc", "status_label": "synthetic", "weights": "signed",
   "generator": "synthetic NLO-like generator, 10% negative weights",
   "normalization": {"applied": true, "kind": "integrated-luminosity", "description": "L x sigma / full signed generator-weight sum"},
   "initial_count": "fixed", "process_role": "background",
   "yields": {
    "all_generated":       {"n": 10000, "n_neg": 1000, "sumw": 48000.0, "sumw2": 360000.0, "sumw_pos": 54000.0, "sumw_neg": 6000.0},
    "mass_window_100_300": {"n": 8000,  "n_neg": 800,  "sumw": 38400.0, "sumw2": 288000.0, "sumw_pos": 43200.0, "sumw_neg": 4800.0},
    "njet_ge3":            {"n": 3000,  "n_neg": 300,  "sumw": 14400.0, "sumw2": 108000.0, "sumw_pos": 16200.0, "sumw_neg": 1800.0},
    "cr_ttbar_njet_eq3":   {"n": 1800,  "n_neg": 180,  "sumw": 8640.0,  "sumw2": 64800.0,  "sumw_pos": 9720.0,  "sumw_neg": 1080.0},
    "sr_njet_ge4":         {"n": 1200,  "n_neg": 120,  "sumw": 5472.0,  "sumw2": 38988.0,  "sumw_pos": 6156.0,  "sumw_neg": 684.0,
                            "weight_change": {"kind": "scale-factor", "description": "b-tag scale factor 0.95 applied in the SR only"}}},
   "weight_products": [
    {"ancestor": "all_generated", "descendant": "sr_njet_ge4", "value": 41040.0},
    {"ancestor": "mass_window_100_300", "descendant": "sr_njet_ge4", "value": 41040.0},
    {"ancestor": "njet_ge3", "descendant": "sr_njet_ge4", "value": 41040.0}]},
  {"name": "pseudo_data", "kind": "data", "status_label": "synthetic", "weights": "unit", "initial_count": "poisson",
   "yields": {
    "all_generated": {"missing": "not-applicable"},
    "mass_window_100_300": {"n": 41000}, "njet_ge3": {"n": 15100}, "cr_ttbar_njet_eq3": {"n": 9050},
    "sr_njet_ge4": {"masked": {"reason": "blinded", "policy_ref": "synthetic blinding policy"}}}}]}
```

Checks of the numbers: |w| = 6 for every event before the SR, so Σw² = 36 n; the SR weights are 0.95 w, so Σw² =
0.95² × 36 × 1200 = 38,988 (lower than the parent's 108,000, as CF-09 requires even with the declared change) and
C_ab = 0.95 × 36 × 1200 = 41,040 for each ancestor, below sqrt(108,000 × 38,988) ≈ 64,890 (CF-10). Cauchy-Schwarz
holds at every step (for example 5472²/1200 ≈ 24,952 ≤ 38,988). Here CF-14 warns: the masked SR count equals
15,100 − 9,050 because CR and SR partition `njet_ge3`, so the masked value can be recovered by subtraction.

## 11. Open questions for the user (also in R10a.md, Open issues)

| # | Question | Options | Recommendation |
|---|---|---|---|
| Q1 | Form of `cutflow/1` | A standalone document `"schema": "cutflow/1"`; B new envelope artifact type | A (no envelope or artifact-type change; precedent of the sidecar schemas) |
| Q2 | Where the rules and reader live, and what follows for `cutflow_stats.py` | `contracts/cutflow.py` (core may not import contracts); `cutflow_stats.py` then a skill script | `contracts/cutflow.py`; record the constraint for SEL-2 to SEL-6 |
| Q3 | Step structure | tree with `parent` links; linear chains only (regions as separate documents) | tree (the existing end-to-end cutflow branches) |
| Q4 | Weight-change declaration and detection | per (sample, step) `weight_change` with CF-09 detection; or per step for all samples | per (sample, step): scale factors usually apply to simulation only |
| Q5 | An absent step key, or `not-provided` | incomplete (exit 3); rejected (exit 2) | incomplete, consistent with missing Σw² |
| Q6 | Event-level table encoding | CSV with one predicate column per step (stdlib); one bit-mask integer column; a NumPy or columnar binary file | CSV with predicate columns and declared `flag_semantics`; others as later extensions |
| Q7 | Published cutflows (SEL-6 recasting) | in /1 as `kind: "published"` (n optional, uncertainty as published); defer to a later version | in /1, to avoid a /2 when SEL-6 starts |
| Q8 | Blinded values | `masked` entries plus the CF-14 subtraction warning (no change to `core/blinding`); no masking support | `masked` plus CF-14; the policy stays the collaboration's |
| Q9 | Binned cutflows with bin migration between steps | only `assignment: "fixed"` in /1; also support migration (per-bin rules then hold only for totals) | fixed only in /1 |
| Q10 | `make_yield_table.py` on an incomplete cutflow | exit 3 (new exit code for this script); print without the missing uncertainties, exit 0 | exit 3, so a table never silently lacks an uncertainty |
| Q11 | Numerical tolerance of the sum rules | relative 1e-9 `[Proposal]` with a recorded `--rel-tol` override; no override | 1e-9 with recorded override |
| Q12 | Location of the shipped example | `skills/hep-measurement/assets/`; `examples/` | `skills/hep-measurement/assets/cutflow.synthetic.json` (hep-measurement owns the convention) |
| Q13 | Forward compatibility for SEL-4/SEL-5 needs (variant groups, sample splits) | sidecar `required_extensions` + `extensions`; put the fields into /1 now | extensions; SEL-4 and SEL-5 define their blocks |
| Q14 | Spec amendment for SEL-2: with a declared weight change and neither C_ab nor events, "route to the bootstrap" is impossible (a bootstrap needs event weights) | SEL-2 returns `incomplete`; keep the spec text | `incomplete` (record in SEL-2's scope) |
| Q15 | N8 integration: `extract_names.py --surface N8` reading `cutflow/1` step names, and a cross-check of `measurement_selection` against measurement-spec selections | in R10b (hep-measurement change); defer | defer: R10b ships the format; naming integration is a separate hep-measurement change |
| Q16 | Coordination for R10b: the new schema and contracts minor bump (A4 #3); `make_yield_table.py`, the example asset and one sentence in `weights-normalization.md` (A4 #2, hep-measurement) | approve the outline of §9; change it | approve §9 as outlined |

"""Versioned research contracts of the hep-research plugin (single canonical location)."""
CONTRACTS_VERSION = "3.41.0"
# Capabilities this reader implements; an artifact whose required_capabilities lists any other is rejected (F08).
# stats:result-semantics (2.2.0): the artifact relies on the statistical-result semantic rules (contracts.validate,
# _stat_semantics); a 2.1 reader does not implement them and must refuse it rather than read it under weaker rules.
# stats:model-spec (3.33.0): the model card uses model-spec/1 fields (contracts.validate.check_model_spec); an older reader
# ignores them and must refuse the artifact rather than read the card without them.
# communication:traceability-v1 (2.3.0): the communication extension carries claims with evidence edges, document occurrences
# and support assessments (contracts/schemas/ext_communication_traceability.json, contracts.communication); a reader
# without it would read the record under the legacy rules and miss the claim-scoped provenance.
# 2.4.0 adds response semantics (contracts.validate, _response_semantics) and optional response fields; no capability:
# the new rules only refuse inconsistent declarations, and a 2.3 reader of a 2.4 response misreads no field.
# 2.5.0 adds ml-artifact semantics (contracts.validate, _ml_semantics) and optional ml-artifact fields (split-overlap
# result, structured weights, domain_shift, environment, output_semantics); no capability: the new rules only refuse
# incomplete or inconsistent declarations, and a 2.4 reader rejects a structured 'weights' object (its schema expects
# a string) instead of misreading it.
# 2.6.0 adds theory-spec and prediction semantics (contracts.validate, _theory_semantics, THEORY_SEMANTICS_FROM) and
# optional fields (theory-spec limit, neglected, computational_run_ref, degenerate_directions, model.family,
# checks_run[].tolerance, references_read[].date_read; prediction derivation_status; uncertainty prescription, method,
# bounds); no capability: the new rules only refuse incomplete or inconsistent declarations, and a 2.5 reader of a
# 2.6 theory-spec rejects the new top-level fields (additionalProperties) instead of misreading them.
# 2.6.0 also adds measurement-spec semantics (contracts.validate, _measurement_semantics, MEASUREMENT_SEMANTICS_FROM) and
# optional measurement-spec fields (estimand, background control_region/constraint/closure, blinding mask,
# no_backgrounds_reason, correction exact_zero); no capability: the new rules only refuse incomplete or inconsistent
# declarations, and a 2.5 reader of a 2.6 measurement-spec misreads no field.
# 2.6.0 also adds statistical-result hardening rules (contracts.validate, _stat_hardening and _bayesian_hardening, constant
# STAT_HARDENING_FROM; hep-statistics hardening STH-T1) and optional statistical-result fields (extension.seeds,
# coverage.seed, goodness_of_fit.p_value_bound, significance.convention; ext_statistical_result_v2_6.json); no
# capability: the rules only refuse inconsistent or incomplete results, and a 2.5 reader accepts the new optional
# keys without misreading any field (it simply does not apply the new rules). Other rule families joining 2.6.0 add
# their own *_SEMANTICS_FROM constant and helper.
# 2.7.0 adds three capabilities for the protected-data sidecars (task P3.4) and the validator warning
# exposure.capability_not_declared; no other rule changes, so a 2.6 artifact keeps its outcome under a 2.7 reader, and
# a 2.6 reader refuses a 2.7 artifact that requires one of the new capabilities (and warns on, or in protected use
# refuses, the newer minor). core:revocation-log: the artifact's status
# depends on the hash-chained revocation log and head (contracts.revocation); core:exposure-record: its data_exposure is
# derived from an exposure record (contracts.lineage.derive_exposure, record_ref); core:decision-lineage: it is bound to
# decision records (contracts.lineage.check_decision).
# Not added (decision of 2026-10-14, task P3.4): core:formal-use-permit and core:analysis-bundle. Permits and bundles
# are sidecars read as protected inputs and verified by contracts.permit and contracts.analysis_bundle; no artifact
# declares a dependency on them. Add an ID when an artifact type starts to require one.
# 2.8.0 adds rule families that only refuse false or incomplete declarations, each with its own *_FROM constant and
# helper in contracts.validate: ml-artifact semantics v2 (ML_SEMANTICS_V2_FROM; hep-ml audit) and, joining the same
# minor, response hardening (hep-detector audit) and communication result types (audit of the communication skill, now hep-authoring).
# New fields are optional and no capability is added: a 2.7 reader misreads no new field, it only does not apply the
# new rules. Older artifacts get the new rules under --strict and at the gate.
# Response hardening (contracts.validate, _response_hardening, RESPONSE_HARDENING_FROM; hep-detector audit DR-WP2)
# adds the overlay ext_response_v2_8.json (underflow_overflow enum, underflow/overflow vectors, correction_space, mc_stat,
# systematic_variations, periods) and rules R1-R10; contracts.response_adapter treats a missing underflow_overflow of a
# 2.8.0 artifact as an error. A 2.7 response that passed keeps its default outcome.
# 2.9.0 (hep-research 0.11.0) renames four skills: provenance.producer_skill and profile related_skills take the names
# of contracts/schemas/skill_names.json, which also keeps the four old names as deprecated aliases (contracts.skill_names).
# An old name is a warning (skill.deprecated_name, profile.deprecated_skill_name), an error under the version and name
# policy (--strict-versions, protected use); contracts/migrate_skill_names.py rewrites producer_skill and
# handoff.to_skill. No capability and no other rule change: a 2.8 artifact keeps its outcome apart from that warning,
# and a 2.8 reader rejects a new skill name in producer_skill (schema enum) instead of misreading it.
# 2.10.0 (v6.3 analysis-check programme) adds the capability measurement:correction-keys-v1 (D05a): a measurement-spec
# correction may carry the R4 correction keys (target_scope, calibration_digest, variation_id, stage) and
# application_id; contracts.validate knows and checks them only under this capability, so a spec without it keeps its
# findings and a reader without it refuses the spec instead of reading the keys as unknown. It also adds sidecar
# formats read only by contracts.analysis_check and its readers (analysis bundle /2, check context, semantic lock,
# check report, validation record, effect catalog, operator coverage, rule registry); no artifact type changes, and a
# 2.9 artifact keeps its outcome under a 2.10 reader. The checks are advisory and in shadow mode.
# 2.11.0 (v6.3 M2b model part, D12b, M2c) adds sidecar formats only: the analysis bundle mode "model" with model-card
# items and the model context fields (models, evaluations, model_roots, the observes binding), the pairing contract
# contracts/semantics/model_pairings.json, the result binding (contracts/schemas/result_binding.json) and the
# post-execution report fields. No artifact type changes and no capability is added; a 2.10 artifact keeps its outcome,
# and a 2.10 reader refuses the new bundle mode and context fields (schema enum, additionalProperties).
# 2.12.0 (upgrade plan v1.3, batches 0a-D) adds vocabulary and optional fields only: the levels top-of-instrument and
# top-of-atmosphere; the artifact statuses projection and outside-validated-range (the publication gate refuses both,
# the second unless a validation record is attached); the effects cutoff_transmission, survival and
# fragmentation_feeddown and the composition exposure_acceptance_livetime_transmission, with coverage entries; the
# optional measurement-spec fields systematics[].scaling, systematics[].era_correlation, eras[] and
# coupled_backgrounds; the profile kind reference. No capability is added; a 2.11 artifact keeps its outcome, and a
# 2.11 reader refuses the new labels, fields and profile kind (schema enums, additionalProperties).
# 2.13.0 (split of the communication skill into hep-citations and hep-authoring) adds the artifact type
# literature-record (contracts/schemas/ext_literature_record.json; rules in contracts.validate, _literature_semantics):
# the record manage_literature.py wrote before, unchanged in content, now inside the envelope so a literature handoff to
# hep-authoring validates instead of failing as artifacts_dir.not_artifact. It also adds the skill names hep-citations
# and hep-authoring; the communication skill's name becomes a deprecated alias of hep-authoring, and so does its 0.11.0
# predecessor (contracts.skill_names). No capability is added; a 2.12 artifact keeps its outcome apart from the alias
# warning, and a 2.12 reader refuses the new type and the new skill names (schema enums) instead of misreading them.
# 3.0.0 (hep-research 0.17.0) retires the deprecated skill names (the four of 2.9.0 and the one of 2.13.0):
# the schema enum lists only the eight current names, and contracts.skill_names reports a retired name in an artifact
# or a profile, and any unknown handoff.to_skill, as skill.unknown_name (an error, with or without --strict-versions).
# contracts/migrate_skill_names.py is removed; old files are migrated with hep-research 0.16.x. Major, because removing
# enum values turns artifacts that validated under 2.x into errors (docs/architecture.md section 5). No other rule
# changes: a 2.x artifact with current names keeps its outcome, and older contract versions are still read.
# 3.0.1 (hep-research 0.18.0, patch) fixes how ml.calibration_on_fit_sample compares sample names: '.' segments
# anywhere and repeated or trailing separators are dropped (was a leading './' only), so a calibration evaluated on its
# fit sample written as 'work/./x.csv' is the error it always should have been (sci-fix SAMPLE-NAME-DOT-SEGMENTS). No
# field, enum or capability changes.
# 3.1.0 (hep-research 0.20.0, Geant4 phase 2) adds the optional computational-run field extension.evidence_records
# (run records referenced by path and hash without inheriting their labels; resolved and checked by
# contracts/dependencies.py: hash, exit_status 0, no 'failed', output hashes) and the capability core:evidence-records
# that an artifact using it must require; and the rule family _study_upgrade (GEANT4_UPGRADE_FROM): a computational-run
# with Geant4 study material (extension.study, extension.simulation or evidence_records) that carries
# validated-in-scope needs a study block with a passed reference benchmark whose negative control was caught, a passed
# convergence gate, a declared scope inside that benchmark's scope, and evidence records. Other computational-runs are
# unaffected (none in the plugin carries validated-in-scope). A 3.0 reader refuses an upgraded record through the
# capability instead of reading it as validated without checking its evidence.
# 3.2.0 (Geant4 follow-up) adds the dataset status 'simulated' (vocab dataset_statuses) and the rule family
# dataset.simulated_* (contracts.validate._simulated_dataset): a simulated dataset-record needs its run or study records
# as inputs, is never 'observed', keeps 'unvalidated' unless an input carries 'validated-in-scope', and is at level
# detector or particle-fiducial; contracts/dependencies.py requires those inputs to be computational-runs with
# extension.simulation or extension.study (dataset.simulated_source) and warns when a communication uses a simulated
# table (communication.simulated_source). Additive: no capability, and a 3.1 reader refuses the new status as an
# unknown vocabulary term instead of misreading it.
# 3.3.0 (independent review, P1; docs/dev/independent-review-spec.md) adds the seven review schemas
# (contracts/schemas/review_config, review_units, review_manifest, review_record, review_event, review_head,
# review_observation) and contracts/review.py (their Python rules, the shared state table, decide and check). They
# are sidecar formats under <project>/reviews/, read only by contracts/review.py and the hep-authoring driver; no
# artifact type, vocabulary term or envelope field changes. No capability: no envelope artifact declares or embeds a
# review record and review files never live in an artifacts_dir, so no reader can misread one as an artifact; a 3.2
# reader keeps every artifact outcome and has no review reader at all. (The spec's "3.2.0" predates 0.21.0, which used
# 3.2.0 for simulated dataset-records.)
# 3.4.0 (independent review tuning; docs/dev/independent-review-spec.md sections 5.1, 5.5, 6.9, 7.5 and A2) adds the
# sidecar format review_filter_record 1.0.0 (contracts/schemas/review_filter_record.json, the filter_record.json of
# the optional filtering pass, with contracts.review.filter_record_rules and filter_receipt_codes), the event
# filter_needed, and two optional review_config fields: lens_models (the model of a lens's lens slot) and filter (the
# filtering pass's model). A configuration, log or record without them reads exactly as in 3.3.0. No capability: like
# every review file they live under <project>/reviews/, never in an artifacts_dir, and no artifact type, vocabulary
# term or envelope field changes; a 3.3 driver refuses a configuration with either field as config_out_of_range
# instead of ignoring it.
# 3.5.0 (sci-fix improvement plan A1, maintainer decision 2026-10-22) adds two optional envelope fields,
# provenance.code_paths (the plugin .py files loaded when the envelope was written) and provenance.code_tags (tags set
# by advisory-named shared functions), written by contracts/trace.py, so a sci-fix advisory can tell whether the
# affected code was loaded for an artifact. No capability: provenance has no additionalProperties limit, so a 3.4
# reader accepts and ignores both, and an artifact without them reads exactly as in 3.4.0.
# 3.6.0 (independent review; docs/dev/independent-review-spec.md sections 5.1, 5.3, 6.10, 7.6 and A8) adds the
# optional expert slot of round 1: the review_config field expert ({"model": M}), the review_record role expert (a
# record with claims, verdicts and findings but no skim, carry_forward or resolves, checked by contracts.review
# record_rules and receipt_codes with the reason code finding_without_verdict), and the optional round_started data
# key expert {slot_id, model}. A configuration, log or record without them reads exactly as in 3.5.0. No capability:
# like every review file they live under <project>/reviews/, never in an artifacts_dir, and no artifact type,
# vocabulary term or envelope field changes; a 3.5 driver refuses a configuration with expert as config_out_of_range
# and a record with role expert as schema_invalid instead of misreading either.
# 3.7.0 (cross-artifact check architecture Phase 0, release R1; docs/dev/cross-artifact-check/decision-phase0.md)
# moves the rule registry to registry_version 1.1.0: each new or changed rule records source_sha256, the
# function-level source digest of its implementation, and contracts/rule_registry.py fails when the code changes
# without a new rule version; V-case parts gain the slices P0-P2 and work packages P<phase>.<nn> and WP-R. The
# analysis check dispatches rules by (rule_id, version) and names its plugin_release in the report's assessment. No
# artifact type, vocabulary term, envelope field or capability changes: the registry, the check report and the
# bundle live outside an artifacts_dir, and a 3.6 reader refuses a 1.1.0 registry (schema enum) instead of misreading it.
# 3.8.0 (cross-artifact check Phase 2, releases R2 and R3 shipped together; docs/dev/cross-artifact-check/m2a-design.md)
# adds check-context 1.1.0 (no 'required'; paired with 1.1.0 suites), result binding 1.1.0 (campaigns[].inputs), the
# rule registry 1.2.0 (keyed by rule_id and version, retired versions kept), SemVer pre-release suite versions, the
# effect catalog 1.1.0 (description_required) and the stable 1.1.0 suites, now the default. The measurement
# vocabulary response_corrections gains cutoff_transmission, survival and fragmentation_feeddown (catalog effects it
# lacked). No artifact type, envelope field or capability changes. A 3.7 reader refuses a 1.1.0 check context, a 1.1.0
# result binding and a 1.2.0 registry as invalid input instead of misreading them (refusal-matrix.md).
# 3.9.0 (cross-artifact check value gate Shrink, architecture section 13.4; docs/dev/cross-artifact-check/
# decision-value-gate.md and refusal-matrix.md) removes sidecar formats: the result binding
# (contracts/schemas/result_binding.json), the model-card pairing contract (contracts/semantics/model_pairings.json and
# its schema), model-only analysis bundles (mode "model") and the model-card and run-lineage suites. Readers refuse
# them with the reason (bundle.removed, definition.suite_removed, permit.report_post_execution_removed). No artifact
# type, vocabulary term, envelope field or capability changes; check reports are pre-execution only.
# 3.10.0 (hadron structure, hep-theory Th14) adds 13 core convention keys (target_normalization, exchanged_bosons,
# electroweak_scheme, em_coupling, structure_function_signs, heavy_quark_scheme, factorization_scheme,
# target_mass_treatment, polarization_convention, xF_definition, rapidity_frame, azimuth_convention, log_accuracy) and
# the core vocabulary conditional_convention_keys listing them: the theory-spec completeness warning
# (theory.conventions_incomplete) skips them; the module that names a key requires it. Additive: a 3.9 reader warns on
# the new keys and its comparison gate treats them as not comparable. No artifact type, envelope field or capability
# changes.
# 3.11.0 (detector system design spec, M0; docs/architecture.md section 4) adds the artifact types design-spec,
# design-candidate and design-evaluation (contracts/schemas/ext_design_*.json; verdicts derived only by
# contracts/design.py with the adequacy table contracts/rules/design_adequacy.json), the core vocabulary subsystem_roles,
# the optional computational-run fields argv and script_sha256, tool contract 1.1.0 (positional arguments, config-file
# fields and the per-operation design block; contract_version 1.0.0 or 1.1.0) and decision record 1.1.0 (the six design
# categories, the seen marker 'not-applicable' and dispositions[], design categories only; record_version 1.0.0 or
# 1.1.0; contracts/lineage.py). No capability is added (the 2.13.0 literature-record precedent): a 3.10 reader refuses
# the new types, roles, run fields, sidecar versions and categories through the schema enums and additionalProperties
# instead of misreading them, and every 3.10 artifact, 1.0.0 tool contract and 1.0.0 decision record keeps its outcome.
# Detector design M1 extends the unreleased 3.11.0 (OQ-03): the tool contract 1.1.0 design block also has an
# uncertainty location and the expressions budget, object, zip, config (a generated config file) and span; no
# artifact field changes.
# Detector design M2 extends it again (OQ-03): the envelope inputs[].binding ("parameters", TRC-06), the
# computational-run parameter_digest (INC-02), the evaluation model_envelope (FID-05), the design-block keys
# upstream_directions and the expression input_artifact, and the geometry mapping table
# (contracts/rules/design_geometry.json, contracts/schemas/design_geometry.json). A 3.10 reader refuses the binding
# value (schema enum) instead of reading a parameter-bound input as a stale hash.
# Detector design M3 extends it again (OQ-03): the dataset-record optional design_measurement (F5), decision record
# 1.1.0 artifacts[] binding "parameters" with parameter_digest (measurement-acceptance only, DEC-06), and the
# expression parameters_all (CHN-14).
# Detector design M4 extends it once more (OQ-03): the computational-run optional scan_summary (OQ-18, AGG-08) and the
# design-spec comparison_basis.pareto_axes (CHN-06, RPT-07).
# 3.12.0 (minor; detector design follow-ups of the M3 reviews): design-spec requirements[].covered_by (a derived
# requirement names the driving one whose H4 disposition covers it, MAT-04 d) and constraints[].subsystems (the scope a
# hard constraint covers; a candidate lacking one cannot pass it); adequacy table 1.1.0 upstream_value_checks (the
# measured curvature offset must cover the offset a charge-confusion requirement assumes, ADQ-02).
# 3.13.0 (minor; CV-C1 of the Geant4 program, automated candidate generation): the computational-run optional
# search_summary of evaluate_design.py search (declared in ext_computational_run.json with hep-computing's agreement;
# field rules contracts/schemas/design_search_summary.json, applied from validate.SEARCH_SUMMARY_FROM or strict); the
# search spec schema design_search_spec.json (not an artifact); contracts/design.py exempts a search run from the
# orphan-run rule and refuses an evaluation that names one as its run (design.search_point_not_expanded). No
# capability: a 3.12 reader sees an unknown optional object and misreads no field. The number is the stage's
# placeholder (CV-C1); it is fixed at release in merge order with the other CV-* changes.
# CV-C2 of the Geant4 program (Geant4 search values, F4 confirmation) shares the unreleased 3.13.0: the run-record
# evidence role search and the optional extension.simulation.seed_group; contracts/design.py refuses an evaluation whose
# run, study or study input reuses a search_summary's Geant4 search seed (design.contract_mismatch,
# validate.SEARCH_SEED_RULE_FROM) and a logical-run seed repeated outside one declared seed_group or with equal spec
# hashes within one (design.seed_reuse); check_geant4_study.py label refuses a search run as study evidence.
# 3.14.0 (minor, unreleased; CV-CRPROP of the cr-propagation r4 campaign, one gating constant validate.CRPROP_FROM
# shared by its work packages A2 and C1): A2 adds the optional theory-spec block transport (the propagation set-up in
# canonical parameter names) and object-form degenerate_directions entries (oneOf string or object: combination,
# form, exponents, valid_range, broken_by, evidence), the core vocabulary degeneracy_evidence, and the rules
# theory.degeneracy_evidence_missing, theory.degeneracy_range_missing and theory.degeneracy_evidence_unknown for object
# entries (native from CRPROP_FROM, else --strict); an object entry with a combination is not blank for
# theory.degeneracy_missing. A string entry keeps its meaning. No capability: a 3.13 reader refuses the new block and
# an object entry (additionalProperties, schema type) instead of misreading them, and every 3.13 artifact keeps its
# outcome. The number is the campaign's placeholder, fixed at release.
# 3.15.0 (minor, unreleased; cr-propagation decision B1.1, work package K2, one gating constant
# validate.MODULATION_FROM): provider-side modulation becomes a declared, checked exception to "providers never
# modulate". The cr-provider/1 declaration (cr_provider.json, not an artifact) gains the optional block modulation
# (model force-field only, implementation, parameters phi_<period>_gv, conformance with a passing result within a
# tolerance no looser than 1e-3), checked by core/provider (CORE_VERSION 1.3.0): a phi_<period>_gv in the domain needs
# the block, a top-of-atmosphere prediction without it is an invalid response, a point with two modulation parameters
# is refused. Prediction rule prediction.modulated_twice (more than one nonzero phi_<period>_gv in the parameter point;
# native from MODULATION_FROM, else --strict). No capability: a 3.14 reader refuses the new declaration block
# (additionalProperties) instead of misreading it, and every 3.14 artifact keeps its outcome.
# 3.16.0 (minor, unreleased; cr-propagation decision B1.3, work package L2, one gating constant
# validate.CONFORMANCE_VERSION_FROM): a modulation conformance result holds only for the provider version it was
# obtained at. The cr-provider/1 declaration's modulation.conformance.result gains the required field provider_version
# (cr_provider.json), and core/provider (CORE_VERSION 1.4.0) refuses a declaration whose result names another version
# than the provider's (the declaration's version, else the declaring adapter's or profile's), so a provider version bump
# declares modulation only after tools/provider_registry.py --conformance is rerun at it. The declaration is not an
# artifact and carries no contract_version: a 3.15 declaration with a modulation block is refused by core 1.4.0 until
# the gate is rerun (USINE's was, at usine 0.3.0). No artifact rule and no capability: every 3.15 artifact keeps its
# outcome, and a 3.15 reader refuses the new result field (additionalProperties) instead of misreading it.
# 3.17.0 (minor, unreleased; cross-artifact check retired, docs/dev/cross-artifact-check/decision-retire.md) removes
# the sidecar formats read only by the retired check: analysis bundle 2.0.0 (analysis_bundle_v2.json), check context
# (check_context.json), check report (check_report.json), semantic lock (semantic_lock.json) and operator coverage
# (operator_coverage.json, with contracts/semantics/coverage/), and the rule suites (contracts/rules/suites/). Every
# new or changed rule in the rule registry is retired. contracts/analysis_check.py, permit.py check-report and
# review_measurement_spec.py --check-bundle refuse with the reason (exit 2). Existing attestations of a 2.0.0 bundle
# still verify (attestation.py keeps its digest rule). No artifact type, vocabulary term, envelope field or capability
# changes (measurement:correction-keys-v1 stays): every 3.16 artifact keeps its outcome.
# 3.41.0 (minor; known gaps of the trigger-design rules): TD0 and TD1 deduce what a veto rejects and what a coincidence
# implies. New error trigger_design.td0_path_never_fires: the cuts, vetoes and seeds of a path exclude each other. A
# reference that is efficient by construction, because the seeds imply what the path adds, is td1_reference_not_looser; one that
# is looser only where a veto stops it is that error or td1_chain_not_decided. A chain that a coincidence of more channels
# implies is no longer td1_chain_not_decided. Cuts on one variable name in several terms of a majority or coincidence are cuts on
# several objects; some of these references change from td1_reference_not_looser to td1_chain_not_decided. Gated by the version: a design of contracts 3.40 keeps its outcome and gets
# td0_path_never_fires as a warning. No field, vocabulary term or capability changes; a 3.40 reader reads a 3.41 design with the
# warning of a newer minor and without these findings.
# 3.40.0 (minor; trigger-selection task, phase T0; released with hep-research 0.94.0):
# new artifact type trigger-design (contracts/schemas/ext_trigger_design.json, schema trigger-design/1; its release
# candidate 1-rc was never released and is refused) with the rules TD0 to TD13 of contracts/trigger_design.py, run whatever
# the validation mode; the standalone schema trigger-rate-table/1 (trigger_rate_table.json); the project check
# contracts/trigger_design.py check. New artifact statuses: illustrative (sticky, fails the publication gate:
# gate.illustrative; never with observed or validated-in-scope) and provisional (simulated rates; not sticky, no gate,
# the warning dependency.provisional_source one hop downstream). New capability measurement:trigger-design-v1: a
# measurement-spec may bind a design with trigger_design_ref and corrections[].trigger_plan_ref; without the capability
# the keys are an error. These rules hold whatever contract version the spec names, since no earlier reader knows the
# capability. An older
# reader refuses the type, the statuses and the capability; every 3.39 artifact keeps its outcome, but a measurement-spec
# that already used one of the two new keys (a warning before, unknown_key) and lacks the capability, which is now an error.
# 3.39.0 (minor; the blinding mode of a measurement-spec, follow-up T7-2 of the hep-measurement strengthening): optional
# blinding.mode (region, hidden-offset, salting; a missing marker is allowed). hidden-offset needs
# blinding.hidden_parameter (the parameter or the offset by name) and no mask; salting needs blinding.procedure_ref and
# keeps the mask. While a spec with such a mode is blinded, the hidden value anywhere in it is the error
# measurement.blinding_value_given. No capability and no rule gated by the version: the new rules run only where a mode
# is stated, so every artifact without `mode` keeps its outcome, also an offset named as a region. The mode describes the
# analysis; it relaxes no protection of data and authorizes nothing. The project config's blinding block is unchanged
# (closed, no mode). A 3.38 reader ignores the new keys without a message, so it reports a hidden offset without a mask
# as measurement.blinding_mask_missing and does not check a salting spec for its procedure. catalog_version is unchanged.
# 3.38.0 (minor; follow-ups of the hep-measurement strengthening): the level `parameter`; optional measurement-spec keys
# evidence_ids and notes in cross_checks[] and method_validation_plan[], result_ref and outcome in the latter; the
# comparison gate reads observable.radiative_level (two stated levels that differ: mismatch; one stated: note), and a
# step that applies the effect radiative_correction may name its levels in from and to. No capability and no rule
# gated by the version. The result of a comparison changes only where a radiative level is stated, or where the data
# have a correction of category radiative_correction under another effect_id and the prediction applies it too (now a
# double correction). An older artifact keeps its outcome unless it already used one of the new key names with another
# type or value: that was the warning measurement.unknown_key and is now a schema error. A 3.37 reader refuses the new
# level (vocabulary), warns about the new keys and compares two radiative levels without a message. catalog_version is
# unchanged.
# 3.37.0 (minor; hep-measurement strengthening, called CV-MEAS during the work): optional measurement-spec fields
# cross_checks[], method_validation_plan[], corrections[].extrapolation, corrections[].proxy_species and
# observable.radiative_level (also valid in a prediction or dataset-record, where nothing judges it before 3.38.0);
# systematics[].proposed_scheme may be a list with one entry per covariance block; correction effects
# radiative_correction and relative_luminosity. No capability and no rule gated by the version: the new review rules
# run only on a declared field. A 3.36 reader warns about the new keys of the extension and of
# corrections[] (measurement.unknown_key) and ignores observable.radiative_level without a message. catalog_version
# is unchanged.
# 3.36.0 (minor; merge of origin/main 0.80.0 into hepstats/integration, 2026-12-16; no rule of it is gated by the
# version): the union of the two lines of 3.31.0. Contracts 3.31.0 was issued twice: on main (paper-quality task,
# hep-review RV2, the optional `rendering` of hep_review_manifest.json material items, released in plugin 0.80.0) and
# on this branch (hep-statistics R7a, the identified result field, unreleased; followed by 3.32.0 to 3.35.0 below).
# A 3.36 reader implements both. The branch's numbers are kept, so its version gates (IDENTIFIED_FROM 3.31.0,
# LEDGER_FROM 3.32.0, MODEL_SPEC_FROM 3.33.0) are unchanged; IDENTIFIED_FROM also covers main's 3.31.0 artifacts, and
# its rules fire only on identified: false, a field no 0.80.0 writer emits, so every 0.80.0 artifact keeps its outcome.
# 3.34.0 (minor; hep-statistics R10b, the shared cutflow format cutflow/1; unreleased): new standalone schema
# contracts/schemas/cutflow.json ("schema": "cutflow/1"; a rooted tree of selection steps, per sample n, sumw, sumw2,
# sign components, weight_change declarations, cross-step weight products, bins, an event-table reference, missing and
# masked entries; required_extensions with the reconstruction sidecars' extension mechanism) and its reader and
# validator contracts/cutflow.py (rules CF-01 to CF-15; rejected exit 2, incomplete exit 3; tool contract
# contracts/tool_contracts/cutflow.json with the warn-only applicability method cutflow-consistency). Not an artifact
# type: no change to envelope.json, artifact types, vocabulary terms, capabilities or contracts/validate.py, so every
# 3.33 artifact keeps its outcome.
# 3.35.0 (minor; hep-statistics TST-5, the 2D look-elsewhere effect; unreleased; 3.34.0 is taken by hep-statistics
# R10b, renumbered at integration if needed): ext_statistical_result.json significance.trials_method gains the value
# euler-characteristic, the 2D Vitells-Gross Euler-characteristic expansion of the global p-value (look_elsewhere_2d.py
# euler). gross-vitells keeps its meaning, the 1D upcrossing expansion (look_elsewhere.py): a new value rather than a
# dimension field, so a reader that knows gross-vitells as the 1D form never takes a 2D result for it, and the scan
# dimension stays where it is already stated (significance.scan.parameters). No rule, vocabulary term or capability
# changes: the value was a schema.enum error before, so every 3.34 artifact keeps its outcome, and a 3.34 reader
# rejects a 3.35 artifact that uses the new value (schema.enum) rather than misreading it.
# 3.33.0 (minor; hep-statistics R1b, the shared model specification model-spec/1; unreleased; 3.32.0 is reserved for
# hep-statistics R6b): statistical_model.json (the model card nested as likelihood.model_card) gains the spec form
# ("schema": "model-spec/1": parameters and nll required, ensemble when generator.provides is true, poi and channels
# when samples is present) and the optional fields mode, parameters, nll (family, implementation {kind, ref}, constants,
# dropped_terms, data_blocks, data_sha256 of the model-data/1 byte stream, provides, normalization, precision),
# generator, properties and metadata, and the constraint form user-supplied. The schema's top-level required moves to
# contracts.validate.check_model_form, which reports a missing field with the same code (schema.required), path and
# message as before, so every card keeps its findings; check_model_spec adds the rules of the new fields
# (stats.model_parameter_*, stats.model_unknown_parameter, stats.model_constraint_*, stats.model_fixed_constrained,
# stats.model_poi_role, stats.model_boundary_unbounded, stats.model_user_constraint_not_executable,
# stats.model_opaque_kind; unresolved stats.model_dropped_terms_missing and stats.model_normalization_error_missing).
# New capability stats:model-spec: a result whose card uses a model-spec field should require it (warning
# stats.model_spec_capability_not_declared); in an artifact older than 3.33.0 (MODEL_SPEC_FROM) such a field is an
# error, stats.model_spec_version, also with --strict. The publication gate holds a spec-form model without
# nll.data_sha256 (unresolved, stats.model_data_hash_missing). No artifact type, vocabulary term or envelope field
# changes. Every 3.31 artifact keeps its outcome except a card that already carried a key the spec form now declares:
# an object-valued metadata or properties, or schema "model-spec/1", becomes stats.model_spec_version (error) in an
# artifact older than 3.33.0; a non-object metadata, parameters or nll becomes schema.type, and that shape error
# suppresses the statistical semantic findings (e.g. stats.coverage_untyped); mode "fast" becomes schema.enum plus
# stats.model_spec_version. A missing card field is still schema.required, reported after the schema findings
# (check_model_form runs after the schema pass). Executable binding: core/stats/model_spec.py.
# 3.32.0 (minor; hep-statistics R6b, applicability declarations and the assumption ledger; unreleased; design
# docs/dev/hep-statistics-plan/R6a-design.md, development record): tool contract 1.2.0 adds the optional per-operation
# block applicability (conditions with on_fail reject/refuse/fail/route/calibrate/warn, the three shared conditions
# davies, ensemble-consistency and flip-flopping, validated_range, validated_by as provenance strings), checked by
# contracts/tool_contract.py (tool.needs_1_2_0 and the tool.applicability_* family) and carried into core as the
# generated table core/stats/applicability_table.json (tools/build_applicability_table.py). The statistical-result gains
# the optional extension.assumption_ledger, typed by the overlay ext_statistical_result_v3_32.json and checked by
# contracts.validate._ledger_rules (stats.ledger_*), natively from 3.32.0 (LEDGER_FROM) and for older artifacts only in
# strict mode. New core vocabulary ledger_actions (none, warned, method-switched, calibrated, declared); artifact labels
# optimization-biased and component-unclosed (sticky, appended to STICKY_STATUSES; dropped only beside a ledger item
# with a resolvable evidence_ref); capability statuses robust and benchmarked (registry.DEMONSTRATED). The publication
# gate requires the ledger on every statistical-result (gate.ledger_missing, whatever its contract_version: an older
# artifact passes again once regenerated by a migrated tool or given an assumption_ledger, even an empty one), holds
# open, unchecked, inconclusive, unjustified or unreviewed items (gate.ledger_*) and the two new labels, and reports
# ledger_summary. CORE_VERSION 2.3.0 (core/status.py ARTIFACT_LABELS +2, core/stats/applicability.py).
# 3.31.0 (minor; hep-statistics R7a, the numerical-guard layer; unreleased): the statistical-result gains the optional
# result field identified (boolean: whether the parameters of interest are identified; false means no point estimate,
# the profile scan over the declared range is the result) and identifiability (method profile-scan or prior-width,
# flat_dnll, parameters, flat_parameters, note), typed by the overlay ext_statistical_result_v3_31.json and checked
# by contracts.validate._identifiability_rules (identified: false without identifiability.method is unresolved,
# stats.identifiability_untyped; a numeric point estimate or error in results beside it, for a parameter of interest
# or of identifiability.parameters (mu, mu_hat, best_fit_mu, mu_err, ...), is unresolved,
# stats.unidentified_point_estimate), natively from 3.31.0 (IDENTIFIED_FROM)
# and for older artifacts only in strict mode.
# No new artifact label, vocabulary term or capability: every 3.30 artifact keeps its outcome, and a 3.30 reader ignores
# the optional fields. result_artifact.py copies both fields from a CLI output.
# 3.31.0 (main line, released in 0.80.0; minor; paper-quality task, hep-review RV2, decision D-01, CV-RV2; no rule of
# it is gated by the version):
# hep_review_manifest.json material items
# gain the optional object `rendering` (method, method_version, view_ref to the derived view's bytes, line_map from
# view lines to source file and line, included, missing_includes, unsupported, unexpanded, limitations), written by
# the hep-review LaTeX reader. Additive: raw_ref stays the material of record, every manifest without `rendering`
# keeps its outcome, and a reader of the earlier schema refuses a manifest carrying it (additionalProperties) instead
# of misreading it. The hep-review protocol hep-review/1 and its record schema 1.0.0 are unchanged (no layer-1 byte,
# validator rule or kernel rule changes).
# 3.30.0 (minor; cr-flux-fits campaign, work package G3, CV-G3; no rule of it is gated by the version): observables
# and axes. The cr-provider/1 declaration (cr_provider.json, not an artifact)
# gains the optional fields observable_semantics (per observable: quantity flux/ratio/fraction, species with an optional
# charge_sign, the axes and levels it is served on, bin_semantics; a fraction is the bin-integrated num/(sum)) and wants
# (served items), the axis energy (GeV), the want item isotopic-lis with the result field isotopic_lis, and the period
# grammar of phi_<period>_gv (time only); core/provider (core 2.2.0, set at the release) checks them. The new
# requirements apply
# only to a declaration that uses quantity, axis, level or isotopic-lis (declarations carry no contract_version, so no
# gating constant can separate old from new ones; the precedent of 3.16.0): it gives bin_semantics for every observable
# and its predictions must match. observable_spec (common.json) gains the optional axis and species[].charge_sign; the
# validator errs on an axis whose first variable has another unit (observable.axis_unit) and the comparison gate refuses
# two sides on different axes (axis, read from the field or from a known variable name and unit). No capability: every
# 3.29 artifact keeps its outcome (it carries neither field), and a 3.29 reader ignores the optional fields.
# The same minor 3.30.0 (cr-flux-fits work package M1, which shares CV-G3) adds the tool
# contract tool_contracts/solar_modulation_models.json (tool solar-modulation-models: operations modulate, inputs,
# models), the modulation model library that propagation_fit.py's fit-side modulation calls; no schema, rule,
# vocabulary term or capability changes, so every artifact keeps its outcome.
# 3.29.0 (minor; detector content T-RING) adds rules/design_geometry/ring-imaging-cherenkov.json, the mapping of the
# ring-imaging-cherenkov kit (as 3.25.0 added kits); no schema, rule, vocabulary term or capability changes: every 3.28 artifact keeps its outcome.
# 3.28.0 (minor; detector reconstruction T06) adds eight schemas read by contracts/reconstruction.py and contracts/conditions.py, through contracts/sidecar_reader.py:
# reconstruction_common.json, reconstruction_port.json (reconstruction-port/1), reconstruction_product.json (reconstruction-product/1),
# reconstruction_recipe.json (reconstruction-recipe/1), conditions_payload.json (conditions-payload/1), binding_evidence.json (binding-evidence/1),
# selection_record.json (selection-record/1) and input_signature.json (input-signature/1). None is an artifact type; no rule, vocabulary term, envelope
# field or capability changes: every 3.27 artifact keeps its outcome. Each sidecar lists required_extensions, and a reader stops at an unknown one.
# The same minor (T14) adds input_inspection.json (input-inspection/1), written by contracts/input_inspector.py and read through contracts/sidecar_reader.py, again no artifact
# type, and input-signature/1 now tells a number from a boolean when it looks for a hidden conflict.
# The same minor (T15a) adds candidate_index.json (candidate-index/1) and selection_policy.json (selection-policy/1), read through contracts/sidecar_reader.py, again no artifact type,
# and an optional formal block in selection-record/1, written by contracts/candidate_selection.py. A record without that block keeps its meaning.
# judge_candidates now ranks a conflict above an unsatisfied item at every level, by the user's T14 ruling, and reads a fact only inside its own product.
# 3.27.0 (minor; g4sim S9) adds alignment_overlay.json (alignment-overlay/1: shifts and small rotations of IR placements, applied by
# core/geometry/alignment.py after expansion) and condition_snapshot.json (condition-snapshot/1: IOV-indexed conditions of a readout's cells, for
# the response layer, core/simulation/conditions.py), and the optional `alignment` field of geometry_ir.json's physical part (the IR's minor change:
# geometry-ir/1 unchanged; an IR without an overlay keeps its geometry_id). Additive: every 3.26 artifact keeps its outcome.
# 3.26.0 (minor; g4sim S8) makes the fast_sim_envelope requirement of detector_spec.json operational: core/geometry/fast_sim.py checks it (no
# daughter inside an envelope, a region of its own, no model in the specification) and the IR carries it in physics_requirements (the IR's minor
# change: geometry-ir/1 and its field set unchanged). The run card's placement_impl and physics.fast_sim belong to adapters/geant4. Additive:
# every 3.25 artifact keeps its outcome, and committed outputs keep the contracts version that wrote them.
# 3.25.0 (minor; g4sim S7) opens detector_spec.json to the cone, sphere_section, polycone and polyhedra shapes, field maps (g4sim-field-map/1 files read by hash), optical properties and surfaces, and the
# optical_scope and transition_radiation requirements; geometry_ir.json carries them (the IR's minor change: new optional fields, geometry-ir/1 unchanged); efficiency_map.json gains the photon_detected readout;
# rules/design_geometry/ adds the barrel-tracker, endcap-disks, trd, cherenkov and shell-veto kits. Additive: every 3.24 artifact keeps its outcome, and committed outputs keep the contracts version that wrote them.
# 3.24.0 (minor; g4sim S6): the reference profile template lets a profile hold reference cases instead of an evidence ledger
# (cases/, coverage.json; evidence optional), as Section 13.1 lays out reference:geometry-cases. Additive: every 3.23 profile and
# artifact keeps its outcome, and committed outputs keep the contracts version that wrote them.
# 3.23.0 (minor; g4sim S5) adds geometry_derivation.json (geometry-derivation/1), rules/design_geometry/ (calorimeter, planes-tracker, tof), the oneOf of design_geometry.json by mapping_version, geometry_kind, geometry_id and geometry_derivation_ref of
# design candidates, the kit form of design_search_spec.json, and scorers and readouts of simulation_hits.json; design.py adds design.qualification_mismatch. The upgrade rules of validate.py are unchanged: a study record of the g4sim path passes them as written. Additive for every honest record: a 3.22 record whose conditions contradict its validated-in-scope label moves from row 8 to an error, and no recorded study does. The hit file gains columns, so simroot refuses a file of the earlier layout. Committed outputs keep the contracts version that wrote them.
# 3.22.0 (minor; g4sim S4) adds simulation_hits.json (simulation-hits/1), response_pipeline.json (response-pipeline/1, with the stage hand-off response-handoff/1 in $defs) and efficiency_map.json (efficiency-map/1), and the optional
# scintillation block of detector_spec.json materials. The block reaches the run through the request, so the IR's field set does not change. Additive: every 3.21 artifact keeps its outcome, and committed outputs keep the contracts version that wrote them.
# 3.21.0 (minor; g4sim S3) adds source_density.json (source-density/1), read by core/simulation/source_density.py, and opens the shapes, placements, modifiers and
# segmentation of S3 in the IR; the IR's field set does not change. Additive: every 3.20 artifact keeps its outcome, and committed outputs keep the contracts version that wrote them.
# 3.20.0 (minor; g4sim S2) adds extension.geometry to ext_computational_run.json and rules/geant4_datasets.json. Additive: every 3.19 artifact keeps its
# outcome, and committed outputs keep the contracts version that wrote them.
# 3.19.0 (minor; g4sim S1) adds four schemas read by contracts/geometry.py and the g4sim translator: detector_spec.json
# (detector-spec/1), simulation_request.json (simulation-request/1), geometry_ir.json (geometry-ir/1) and readout_encoding.json
# (readout-encoding/1). None is an artifact type; no rule, vocabulary term or capability changes, so every 3.18 artifact keeps its
# outcome, and committed outputs keep the contracts version that wrote them.
# 3.18.0 (minor, unreleased; detector-simulation adapter, work item W3a of docs/dev/detector-simulation/TASK.md)
# adds four sidecar schemas read by adapters/detector-simulation/assets/detsim.py, none of them an artifact type:
# detector_task.json (detector-task/1, a capability run's intent: capability_id, objective, environment_ref, inputs,
# parameters with {value, unit} quantities as decimal strings, budget; no replicate), detector_plan.json
# (detector-plan/1, the pinned plan whose canonical_sha256 is the plan_digest), detsim_completeness.json
# (detsim-completeness/1, a backend's collect result) and detsim_observables.json (detsim-observables/1, the long
# table of values handed to hep-statistics; decision D-W1-2: not simulation-summary/1). Their patterns are re-applied
# with re.fullmatch and their other rules checked in code (detsim_schemas.py). No artifact type, vocabulary term,
# envelope field, rule or capability changes: every 3.17 artifact keeps its outcome.
KNOWN_CAPABILITIES = frozenset({"core:evidence-records", "core:plugin-release-identity", "core:data-exposure", "stats:result-semantics",
                                "communication:traceability-v1", "core:revocation-log", "core:exposure-record",
                                "core:decision-lineage", "measurement:correction-keys-v1",
                                "stats:model-spec", "measurement:trigger-design-v1"})

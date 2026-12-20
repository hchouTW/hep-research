"""Robust registry of the Step 0 default tools (hep-statistics T2; Part B §8, A6.1 item 2). Part B §8: robust is
tested-in-declared-environment plus property (§7.2), metamorphic (§7.3) and fault-injection (§7.4) tests. For a
hep-statistics row, tested-in-declared-environment needs the four-part test set (§7.1) and the applicability
declaration and ledger (R6a-design §7); the tool's Capabilities row in docs/capability-matrix.md carries that grade.
REGISTRY lists every tool of R4.md "### All" (26, with the 2026-12-10 amendment: efficiency.py interval) with its
contract operation and the test ids of each kind. Fault-injection lists name the end-to-end tests that show the
warning or refusal as well (review r1 N5). This module checks:
- that the list is R4's list;
- that every id names an existing test or registered metamorphic case;
- that every operation declares applicability;
- that docs/capability-matrix.md "Robust Step 0 default tools" lists exactly these tools;
- that the tools listed as robust are exactly TESTED_ROWS, each with a Capabilities row graded
  tested-in-declared-environment or higher that names its contract;
- that every other tool is listed `pending` (below robust; review r2 B1).
PENDING holds PENDING_STUDY (empty since FUP4-BENCH graded c90-fit on its preregistered closure) and
ROW_AUDIT_OPEN, the tools whose four-part evidence the T2 audit found incomplete (open gate-3 items of the T2
record). A pending tool that gains a tested row of its own fails until it is moved to TESTED_ROWS.
"""
import importlib
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402
from tests.core import metamorphic as mm  # noqa: E402

S = "skills/hep-statistics/scripts/"
P0, P1 = "tests.core.test_properties.", "tests.core.test_properties_step0."
F0, F1 = "tests.core.test_fault_injection.", "tests.core.test_fault_injection_step0."
A1, Q1 = "tests.core.test_applicability_step0.", "tests.core.test_four_part_step0."

# (R4 line, entry, operation): property tests, metamorphic case ids, fault-injection tests
REGISTRY = [
    ("core/stats/poisson_diagnostics.py cls-limit", "core/stats/poisson_diagnostics.py", "cls-limit",
     [P0 + "IntervalLimitProperties.test_cls_limit_not_below_the_classical_limit"],
     ["t2-cls-limit-count-increment", "t2-cls-limit-background-increment"],
     [F1 + "Boundary.test_cls_limit_at_zero_events_is_the_classical_bound"]),
    ("core/stats/poisson_diagnostics.py fc-interval", "core/stats/poisson_diagnostics.py", "fc-interval",
     [P0 + "IntervalLimitProperties.test_feldman_cousins_interval_contains_the_constrained_mle",
      P0 + "LimitProperties.test_feldman_cousins_upper_end_monotone"],
     ["t2-fc-interval-count-increment"],
     [F1 + "Boundary.test_fc_interval_at_zero_events_matches_the_published_table"]),
    ("core/stats/likelihood_limits.py profile-cls", "core/stats/likelihood_limits.py", "profile-cls",
     [P1 + "ProfileLimitProperties.test_profile_cls_expected_band_is_ordered"],
     ["t2-profile-cls-count-increment"],
     [F1 + "Boundary.test_profile_cls_at_an_extreme_deficit_is_not_a_limit_near_zero",
      F1 + "Boundary.test_profile_cls_deficit_band_is_never_a_wrong_ok",
      F0 + "HighToyFailureRate.test_likelihood_limits_toy_failures_make_the_run_incomplete"]),
    ("core/stats/likelihood_limits.py shape-limit", "core/stats/likelihood_limits.py", "shape-limit",
     [P1 + "ProfileLimitProperties.test_shape_limit_asymptotic_cls_not_below_signal_plus_background"],
     ["bins-shape-limit"],
     [F0 + "Boundary.test_weak_bound_in_shape_limit",
      F0 + "AsymptoticOutsideItsDomain.test_low_count_shape_limit_without_calibration_is_incomplete"]),
    ("core/stats/likelihood_limits.py contour", "core/stats/likelihood_limits.py", "contour",
     [P1 + "ProfileLimitProperties.test_inner_contour_inside_outer_contour"],
     ["swap-two-poi-contour"],
     [F0 + "NonPositiveDefiniteHessian.test_contour_fit_on_a_flat_direction_is_failed_with_its_reason",
      F0 + "Degeneracy.test_identical_signals_in_two_poi_contour"]),
    (S + "covariance_fit.py fit", S + "covariance_fit.py", "fit",
     [P1 + "CovarianceFitProperties.test_constant_fit_with_a_diagonal_covariance_is_the_weighted_mean"],
     ["scaling-covariance-fit"],
     [F0 + "Boundary.test_covariance_fit_weak_bounds_with_a_descent_direction_are_refused",
      F0 + "NearSingularCovariance.test_covariance_fit_flags_near_singular"]),
    (S + "pdf_reweighting.py", S + "pdf_reweighting.py", "reweight",
     [P1 + "PdfReweightingProperties.test_weights_average_to_one_and_neff_is_bounded"],
     ["t2-pdf-reweighting-permutation"],
     [F1 + "SmallEffectiveSample.test_one_dominant_replica", A1 + "PdfReweighting.test_effective_replicas_warn"]),
    (S + "modulation_series_fit.py c90-fit", S + "modulation_series_fit.py", "c90-fit",
     [P1 + "C90FitProperties.test_noise_free_series_returns_its_truth"],
     ["t2-c90-fit-unit-rescaling"],
     [F1 + "DegenerateDirection.test_c90_series_without_modulation_is_not_converged",
      A1 + "C90Fit.test_degenerate_series_is_not_converged"]),
    ("core/stats/statistical_toys.py ratio-cov", "core/stats/statistical_toys.py", "ratio-cov",
     [P1 + "RatioCovProperties.test_systematic_correlation_is_symmetric_with_unit_diagonal"],
     ["t2-ratio-cov-bin-reordering"],
     [F1 + "HighToyFailureRate.test_ratio_with_near_zero_denominators_loses_toys_with_a_warning"]),
    (S + "bayes_diagnostics.py diagnose", S + "bayes_diagnostics.py", "diagnose",
     [P1 + "BayesDiagnoseProperties.test_independent_identical_chains_converge"],
     ["t2-bayes-diagnose-chain-permutation"],
     [F1 + "DegenerateDirection.test_chains_in_different_modes_are_not_converged"]),
    (S + "simcal_chain.py check", S + "simcal_chain.py", "check",
     [P1 + "SimcalChainProperties.test_dag_has_no_finding_and_a_back_edge_is_a_cycle"],
     ["t2-simcal-chain-permutation"],
     [F1 + "DegenerateDirection.test_simcal_cycle_and_unconstrainable_parameter_fail",
      A1 + "SimcalChain.test_cycle_and_coverage_fail"]),
    (S + "simcal_chain.py p4", S + "simcal_chain.py", "p4",
     [P1 + "SimcalChainProperties.test_dag_has_no_finding_and_a_back_edge_is_a_cycle"],
     ["t2-simcal-chain-permutation"],
     [F1 + "DegenerateDirection.test_simcal_cycle_and_unconstrainable_parameter_fail",
      A1 + "SimcalChain.test_cycle_and_coverage_fail",
      Q1 + "SimcalChainLedger.test_failed_check_and_p4_ledgers_hold_the_artifact_gate"]),
    ("core/stats/likelihood_limits.py profile-significance", "core/stats/likelihood_limits.py", "profile-significance",
     [P1 + "ProfileLimitProperties.test_half_chi2_p_value_is_half_the_naive_one"],
     ["t2-profile-significance-count-increment"],
     [F1 + "ExtremePValues.test_profile_significance_without_toy_exceedances_is_not_ok"]),
    ("core/stats/likelihood_limits.py shape-significance", "core/stats/likelihood_limits.py", "shape-significance",
     [P1 + "ProfileLimitProperties.test_shape_significance_q0_and_its_p_value"],
     ["t2-shape-significance-count-increment"],
     [F1 + "AsymptoticOutsideItsDomain.test_shape_significance_low_counts_warned"]),
    (S + "li_ma_significance.py", S + "li_ma_significance.py", "significance",
     [P1 + "OnOffSignificanceProperties.test_sign_follows_the_excess"],
     ["t2-li-ma-region-swap", "t2-li-ma-count-increment"],
     [F1 + "ExtremePValues.test_on_off_exact_conditional_tail_far_below_1e_15",
      F1 + "AsymptoticOutsideItsDomain.test_on_off_low_counts_warned"]),
    (S + "look_elsewhere.py brute", S + "look_elsewhere.py", "brute",
     [P1 + "LookElsewhereProperties.test_global_p_not_below_local_p"],
     ["t2-look-elsewhere-count-increment"],
     [F0 + "AsymptoticOutsideItsDomain.test_low_count_local_p_is_warned",
      F0 + "AsymptoticOutsideItsDomain.test_scan_global_p_is_not_the_local_p"]),
    (S + "look_elsewhere.py gross-vitells", S + "look_elsewhere.py", "gross-vitells",
     [P1 + "LookElsewhereProperties.test_global_p_not_below_local_p"],
     ["t2-look-elsewhere-count-increment"],
     [F1 + "AsymptoticOutsideItsDomain.test_gross_vitells_beyond_the_checked_levels_is_warned"]),
    (S + "sensitivity_and_gof.py gof", S + "sensitivity_and_gof.py", "gof",
     [P1 + "GofProperties.test_deviance_non_negative_and_p_a_probability"],
     ["t2-gof-bin-reordering"],
     [F1 + "ModelInfeasible.test_gof_with_data_where_no_template_reaches_is_rejected"]),
    (S + "split_consistency.py", S + "split_consistency.py", "gaussian",
     [P1 + "SplitConsistencyProperties.test_two_splits_overall_equals_pairwise"],
     ["t2-split-consistency-permutation", "t2-split-consistency-unit-rescaling", "t2-split-consistency-renaming"],
     [F1 + "FullyCorrelatedCopy.test_duplicated_split_is_rejected_and_near_copy_warned",
      A1 + "SplitConsistency.test_shared_blocks_and_conditioning_warn"]),
    (S + "combine_measurements.py", S + "combine_measurements.py", "combine",
     [P1 + "CombineMeasurementsProperties.test_uncorrelated_measurements_combine_between_them"],
     ["t2-combine-permutation"],
     [F0 + "FullyCorrelatedCopy.test_copy_declared_with_rho_one_is_refused",
      F0 + "NearSingularCovariance.test_E1_near_singular_carries_a_warning"]),
    ("core/stats/statistical_toys.py unfold-scan", "core/stats/statistical_toys.py", "unfold-scan",
     [P1 + "UnfoldingProperties.test_unfold_scan_total_is_the_quadrature_sum"],
     ["t2-unfold-scan-bin-reordering"],
     [F1 + "ModelInfeasible.test_unfold_scan_with_an_impossible_response_is_rejected"]),
    ("core/stats/unfolding_diagnostics.py closure", "core/stats/unfolding_diagnostics.py", "closure",
     [P1 + "UnfoldingProperties.test_full_rank_closure_is_exact"],
     ["t2-closure-bin-reordering"],
     [F1 + "ModelInfeasible.test_closure_against_the_model_truth_is_warned",
      A1 + "UnfoldingClosure.test_closure_conditions_warn",
      Q1 + "ClosureNegative.test_biased_regularized_closure_is_warned"]),
    (S + "project_uncertainty.py", S + "project_uncertainty.py", "projection",
     [P1 + "ProjectionProperties.test_total_does_not_grow_with_exposure"],
     ["t2-projection-exposure-composition"],
     [F1 + "Boundary.test_projection_below_the_floor_is_not_reached"]),
    (S + "tail_extrapolation.py", S + "tail_extrapolation.py", "extrapolate",
     [P1 + "TailExtrapolationProperties.test_envelope_holds_the_nominal_prediction"],
     ["t2-tail-extrapolation-unit-rescaling"],
     [F1 + "ModelInfeasible.test_tail_extrapolation_with_the_wrong_nominal_shape_is_failed"]),
    (S + "efficiency.py interval", S + "efficiency.py", "interval",
     [P1 + "EfficiencyProperties.test_interval_holds_the_estimate_inside_the_unit_interval"],
     ["t2-efficiency-success-failure-swap"],
     [F1 + "Boundary.test_efficiency_at_zero_and_all_passing"]),
    (S + "result_artifact.py", S + "result_artifact.py", "write",
     [P1 + "ResultArtifactProperties.test_effective_status_keeps_a_non_ok_cli_status"],
     ["t2-result-artifact-ledger-order"],
     [F1 + "GateHolds.test_failing_ledger_item_keeps_the_artifact_from_passing"]),
]

SECTION = "## Robust Step 0 default tools (hep-statistics T2)"
TESTED = ("tested-in-declared-environment", "robust", "benchmarked")

# Capabilities rows that T2 raised to tested-in-declared-environment with the four-part set (review r1 B2): R4 line ->
# the start of the row's capability cell; the row must name the tool's contract file
TESTED_ROWS = {
    S + "simcal_chain.py check": "Simulator calibration stage-graph checks:",
    S + "simcal_chain.py p4": "Simulator calibration stage-graph checks:",
    "core/stats/unfolding_diagnostics.py closure": "Unfolding closure and pull diagnostic:",
    # rows added by the T2 audit of committed evidence (orchestrator decision 2026-12-10; T2 record, audit table)
    "core/stats/poisson_diagnostics.py fc-interval": "Feldman-Cousins interval for a Poisson count with a known",
    "core/stats/likelihood_limits.py contour": "Two-signal-strength profile-likelihood contours:",
    S + "bayes_diagnostics.py diagnose": "MCMC convergence diagnostics:",
    S + "efficiency.py interval": "Binomial efficiency intervals:",
    S + "result_artifact.py": "Statistical-result artifact writer:",
    # rows added by T2-F1 (user decisions D1-D4, 2026-12-10): tests/core/test_four_part_t2f1.py and _toys.py
    "core/stats/poisson_diagnostics.py cls-limit": "CLs upper limit for a Poisson count:",
    S + "combine_measurements.py": "GLS combination of binned measurements:",
    S + "pdf_reweighting.py": "Bayesian reweighting of a PDF replica set:",
    "core/stats/statistical_toys.py ratio-cov": "Per-bin ratio uncertainties with correlated systematics:",
    S + "project_uncertainty.py": "Uncertainty and Asimov-significance projection to k times the exposure:",
    "core/stats/statistical_toys.py unfold-scan": "Iterative unfolding bias and spread scan:",
    # row added by T2-F2 (user decision D1 (c)): the passed preregistered study studies/T2-F2/profile_cls_coverage
    "core/stats/likelihood_limits.py profile-cls": "Toy-CLs upper limit for one count with a profiled background:",
    "core/stats/likelihood_limits.py shape-limit": "Toy-CLs upper limit of a multi-bin shape model with nuisances:",
    # rows added by T2-F5 (user decision D1 (b), (c)): preregistered studies covfit_coverage2, tail_coverage2 and the
    # UNC-1 slow modules as a --slow campaign (T2-F5 record, Verification)
    S + "covariance_fit.py fit": "Correlated-measurement fits with a known covariance:",
    S + "tail_extrapolation.py": "Background tail extrapolation with its validation and envelope:",
    # rows added by T2-F4 (D1 (c): preregistered studies studies/T2-F4/brute_size and gv_approx, VALIDATION HEPSTATS-T2-F4)
    S + "look_elsewhere.py brute": "Look-elsewhere global p of a 1D scan by brute-force toys:",
    S + "look_elsewhere.py gross-vitells": "Look-elsewhere global p of a 1D scan by the Gross-Vitells upcrossing expansion:",
    # rows added by T2-F3 (p-value size; tests/core/test_four_part_t2f3.py, _toys.py and the studies of studies/T2-F3)
    "core/stats/likelihood_limits.py profile-significance": "Discovery significance of a single-bin count with a Gaussian-constrained background:",
    "core/stats/likelihood_limits.py shape-significance": "Multi-bin discovery significance of a shape model with nuisances:",
    S + "li_ma_significance.py": "ON/OFF significance (Li-Ma) and its p-values:",
    S + "sensitivity_and_gof.py gof": "Toy-calibrated goodness of fit of a template model:",
    S + "split_consistency.py": "Split-sample consistency in Gaussian mode:",
    # row added by FUP4-BENCH: the preregistered closure studies/FUP4-BENCH/c90_closure_fob passed on the
    # bias-corrected joint form (sci-fix C90-FIT-DT-FIRST-ORDER-BIAS; VALIDATION HEPSTATS-FUP4-BENCH-STUDY)
    S + "modulation_series_fit.py c90-fit": "C90 polarity-transition fit of a per-rotation ratio series:",
}
# pending until the preregistered c90_closure study grades the joint form; the per-bin form is warned
# c90-fit left it in FUP4-BENCH (studies/FUP4-BENCH/c90_closure_fob passed; the per-bin form stays warned)
PENDING_STUDY: dict[str, str] = {}
# pending: the T2 audit found a four-part part missing, not asserted, too few toys at the default tier
# (tail_extrapolation, review r2 B2) or only in slow-tier tests (open gate-3 items of the T2 record, audit table)
ROW_AUDIT_OPEN = [r[0] for r in REGISTRY if r[0] not in TESTED_ROWS and r[0] not in PENDING_STUDY]
PENDING = set(PENDING_STUDY) | set(ROW_AUDIT_OPEN)


def r4_all():
    text = (ROOT / "docs" / "dev" / "hep-statistics-plan" / "R4.md").read_text()
    block = text.split("### All", 1)[1]
    out = []
    for line in block.splitlines():
        m = re.match(r"^\d+\. `([^`]+)`", line)
        if m:
            out.append(m.group(1))
        elif out and line.startswith("#"):
            break
    return out


def resolve(test_id):
    module, cls, meth = test_id.rsplit(".", 2)
    return getattr(getattr(importlib.import_module(module), cls), meth)


class RobustRegistry(unittest.TestCase):
    def test_registry_is_r4s_list(self):
        if not (ROOT / "docs" / "dev" / "hep-statistics-plan" / "R4.md").is_file():
            self.skipTest("development records are absent (installed package)")
        self.assertEqual([r[0] for r in REGISTRY], r4_all())

    def test_each_tool_is_declared_and_validated_in_its_environment(self):
        table = ap.table()["entries"]
        for _, entry, op, *_ in REGISTRY:
            with self.subTest(entry=entry, op=op):
                decl = table[entry][op]
                self.assertTrue(decl["validated_by"])
                for path in decl["validated_by"]:
                    self.assertTrue((ROOT / path).is_file(), path)
                contract = json.loads((ROOT / "contracts" / "tool_contracts" / f"{Path(entry).stem}.json").read_text())
                ops = {o["operation_id"]: o for o in contract["operations"]}
                self.assertIn("applicability", ops[op])

    def test_every_test_id_exists(self):
        cases = {c.id: c for c in mm.load()[0]}
        for line, _, _, props, meta, faults in REGISTRY:
            with self.subTest(tool=line):
                self.assertTrue(props and meta and faults, "property, metamorphic and fault-injection tests")
                for tid in props + faults:
                    self.assertTrue(callable(resolve(tid)), tid)
                for cid in meta:
                    self.assertIn(cid, cases)

    def test_matrix_section_lists_the_registry_as_robust(self):
        text = (ROOT / "docs" / "capability-matrix.md").read_text()
        self.assertIn(SECTION, text)
        body = text.split(SECTION, 1)[1].split("\n## ", 1)[0]
        rows = re.findall(r"^\| (\d+) \| `([^`]+)` \| `([^`]+)` \| (\w+) \| `([^`]+)` \|", body, re.M)
        self.assertEqual([(r[1], r[2]) for r in rows], [(e, o) for _, e, o, *_ in REGISTRY])
        lines = {(e, o): line for line, e, o, *_ in REGISTRY}
        for num, entry, op, status, contract in rows:
            self.assertEqual(status, "robust" if lines[(entry, op)] in TESTED_ROWS else "pending", entry)
            self.assertEqual(contract, f"contracts/tool_contracts/{Path(entry).stem}.json")

    def test_raised_tools_have_a_tested_capabilities_row(self):
        text = (ROOT / "docs" / "capability-matrix.md").read_text()
        cap = text.split("## Capabilities", 1)[1].split("\n## ", 1)[0]
        rows = [line for line in cap.splitlines() if line.startswith("| ")]
        entries = {line: entry for line, entry, *_ in REGISTRY}
        self.assertLessEqual(set(TESTED_ROWS) | set(PENDING), set(entries))
        self.assertFalse(set(TESTED_ROWS) & set(PENDING))
        for line, key in TESTED_ROWS.items():
            with self.subTest(tool=line):
                hits = [r for r in rows if r.startswith("| " + key)]
                self.assertEqual(len(hits), 1, key)
                grade = hits[0].split("|")[3].strip()
                self.assertTrue(grade.startswith(TESTED), grade)
                self.assertIn(f"`{Path(entries[line]).stem}.json`", hits[0])
        shared = {Path(entries[line]).stem for line in TESTED_ROWS}
        for line in PENDING:
            stem = Path(entries[line]).stem
            if stem in shared:   # a tested sibling operation names the same contract
                continue
            self.assertFalse([r for r in rows if f"`{stem}.json`" in r and r.split("|")[3].strip().startswith(TESTED)],
                             f"{line} now has a tested row: move it from PENDING to TESTED_ROWS")


if __name__ == "__main__":
    unittest.main()

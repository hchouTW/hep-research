import json
from pathlib import Path
here = Path(__file__).parent
T = "tests/skills/hep_ml/test_domain_shift_verdict.py::"
S = "skills/hep-ml/scripts/domain_shift_report.py"
BASE, N1, N2 = "33407bfa97bfaf957c055f04b5857083241bbb22", "b4d2a292004812db396e107cc28a413dab25e331", "e9a96e95634c7b8958ab1b1cdc9d5e792ffa1712"
R1 = "b8823a69a7ce8137b90321c94e4f86cb687fa9b8"  # unequal groups, after review round 1
R2 = "308f140e613a4ef0b8cfffacaeb25332f8afe9b9"  # no verdict from a test that cannot reject, after round 2
R3 = "321f553d797e033d53c7f699e128d20ad171cca8"  # enough effective units in every sample, after round 3
R4 = "6f98cec3a64ba2ef966d87c6597700c51db62184"  # row-level reference that is right for ties, after round 4
core = {"core": ["numpy", "scipy"], "backend": []}
def rec(node, parent, section):
    return {"test": T + node, "parent": parent, "fix": "pass", "failure": {"fail": "assertion", "error": "error"}.get(parent), "env": "E6",
            "adapted_parent": False, "validation": section, "requires": core}
n1_id, n2_id = "DOMAIN-SHIFT-CORRELATION-BLIND", "DOMAIN-SHIFT-GROUPS-AS-ROWS"
o1, o2 = "CorrelationChangeOracle::test_auc_agrees_with_the_likelihood_ratio", "CorrelationChangeOracle::test_change_of_correlation_is_a_shift"
g1, g2 = "GroupedDataOracle::test_p_value_agrees_with_the_enumeration_of_all_resamples", "GroupedDataOracle::test_false_alarms_of_one_population_in_runs"
g3, g4 = "GroupedDataOracle::test_p_value_agrees_with_the_t_test_of_the_runs", "GroupedDataOracle::test_false_alarms_with_one_large_run"
g5 = "GroupedDataOracle::test_no_shift_is_not_reported_without_the_power_to_see_one"
g6, g7 = "GroupedDataOracle::test_false_alarms_with_few_dominating_rows", "GroupedDataOracle::test_false_alarms_with_a_rare_value"
g8 = "GroupedDataOracle::test_change_of_a_rare_value_in_runs_is_found"
g9 = "GroupedDataOracle::test_change_of_a_flag_in_single_rows_is_found"  # no groups; fails by assertion on the released script too
R5 = "1d9ca1982f14f551e74fef9e3d52aee80baafdef"  # marks values that a weighted sample lacks, after round 5; no decision changes
common = {"changelog": {"kind": "unreleased", "detail": "domain-shift report"}, "severity": "S2", "correctness": "C2", "discrimination": "D3",
          "negative_control_emulates_pre_fix": False}
entries = [
 {"id": n1_id,
  "title": "domain_shift_report.py did not see a change of correlation: the classifier test used the features and their squares only. Its p-value also took the pooled out-of-fold AUC as that of a fixed classifier. The logistic fit now has the products of feature pairs, and the AUC comes from one split into halves of whole groups, with the delete-one-group variance, Student's t and Welch-Satterthwaite degrees of freedom from the weight shares of the groups",
  **common, "evidence_tests": [T + o1, T + o2], "oracle_kinds": ["independent-implementation"],
  "gaps": ["synthetic Gaussian features only", "the default classifier still does not see dependence among three or more features; the output says so (blind_to)",
           "sizes and powers are from the toy study of the lane record, which is not run in CI"],
  "note": "Present since the script exists (1a844ba0d, 0.14.0). Also new: the feature distances and the classifier test get half of alpha each, and shift_detected is null (exit 3, domain_shift.status not-checked) when a test could not run and none rejects.",
  "independence": [{"kind": "independent-implementation", "test": T + o1, "basis": "third-party",
    "detail": "AUC of the log-likelihood ratio of correlated Gaussians from scipy.stats.multivariate_normal and scipy.stats.mannwhitneyu on 400,000 other rows; tolerance 0.01 for the mean of four draws",
    "requires": core, "expected_from": "third-party-definition"}],
  "commits": {"parent": BASE, "fix": N1, "follow_up": [R1, R2, R3, R4, R5]},
  "parent_records": [rec(o1, "fail", n1_id), rec(o2, "fail", n1_id)],
  "mutants": [{"function": S + "::_checked_pairs", "mutation": "revert", "detail": "no products of pairs", "killed_by": [T + o1, T + o2]},
              {"function": S + "::auc_test", "mutation": "other", "detail": "degrees of freedom from the total number of groups",
               "killed_by": [T + "SplitTest::test_statistic_equals_the_brunner_munzel_test"]}]},
 {"id": n2_id,
  "title": "domain_shift_report.py used --group-column for the classifier folds only; the p-values of the Kolmogorov-Smirnov distance and the binned chi2 counted every row as independent, so samples of one population in runs were called shifted. With a group column they come from a centred bootstrap of whole groups now, with the delete-one-group variance, and there is none when a sample, grouped or not, has fewer than 8 effective units (1 / sum of the squared weight shares of its groups or rows) or without the degrees of freedom to find a shift of 1 sigma. The p-value is the larger one of this bootstrap and of independent rows drawn from the pooled cell fractions; the latter also decides without groups for features with ties, where the asymptotic p-value is far too large",
  **common, "evidence_tests": [T + g1, T + g2, T + g3, T + g4, T + g5, T + g6, T + g7, T + g8, T + g9], "oracle_kinds": ["exhaustive", "independent-implementation"],
  "gaps": ["the bootstrap is asymptotic in the number of groups: measured sizes of the verdict are in the reference page",
           "unequal groups make the test conservative; with 20 groups, one of them with more than about 18% of the rows, it never reports no shift", "a rare condition shared by whole groups is not covered when the other sample has no groups; the page says so",
           "a value with large weights that a weighted sample does not contain is not covered when the other sample is unweighted, for example weighted simulation beside data in runs: false alarms in 3% to 83% of 400 comparisons for rows that weigh 5 to 200 times the others (the version before gave 2% to 4% there with runs); a remark in the output names the values", "with both samples weighted alike and the value 50 to 100 times heavier the rate of false alarms is 10% to 14%, above the 10% limit of the study, mostly from the classifier test; no remark", "the enumeration covers a feature with two values and nine groups per sample; the grid for many values is covered by an analytic check of the spread and by the toy study"],
  "note": "Present since the script exists (1a844ba0d, 0.14.0). Input without a group column keeps its distances, and their p-values from 8 effective rows on; below there is none any more. For features with ties p_ties decides there, so the verdict can change to a shift. The first version of the fix (e9a96e956, never released) held its rate for groups of equal size only, and the second (b8823a69a, never released) called samples 1 sigma apart no shift when one group held 25% to 30% of the rows. The third (308f140e6, never released) gave false alarms for a weighted sample of single rows with few dominating weights beside a grouped one, and for a value in 1% of the rows beside 8 short groups. The fourth (321f553d7, never released) stopped these with the Kolmogorov distribution, which is far too strict for ties: a flag in 1% against 4% of the rows in 20 runs of 100 was no shift in most cases; the fix commit named here is the one at which all evidence tests pass. The price is power for few or unequal groups: rates are on the reference page.",
  "independence": [{"kind": "exhaustive", "test": T + g1, "basis": "exhaustive",
    "detail": "all 24310 x 24310 pairs of resamples of nine groups per sample, with their multinomial probabilities, averaged over the chi2 factor of each sample at 40 midpoint quantiles, for a two-valued feature; tolerance four standard deviations of the drawing plus 1 / (B + 1)",
    "requires": core, "expected_from": "exhaustive"},
   {"kind": "independent-implementation", "test": T + g3, "basis": "third-party",
    "detail": "scipy.stats.ttest_ind (Welch) on the fractions of 20 + 20 runs of equal size, two-valued feature; tolerance 0.02",
    "requires": core, "expected_from": "third-party-definition"}],
  "commits": {"parent": N1, "fix": R4, "follow_up": [R5]},
  "parent_records": [rec(g, "fail", n2_id) for g in (g1, g2, g3, g4, g8, g9)] + [rec(g5, "pass", n2_id), rec(g6, "error", n2_id), rec(g7, "error", n2_id)],
  "mutants": [{"function": S + "::_set_p_values", "mutation": "revert", "detail": "row-level p-values on grouped data", "killed_by": [T + g1, T + g2, T + g3]},
              {"function": S + "::_set_p_values", "mutation": "other", "detail": "group bootstrap without the row-level condition", "killed_by": [T + g7]},
              {"function": S + "::_set_p_values", "mutation": "other", "detail": "row-level condition from the Kolmogorov distribution", "killed_by": [T + g8]},
              {"function": S + "::cell_spread", "mutation": "other", "detail": "weights taken as independent of the feature", "killed_by": [T + "GroupedData::test_row_level_test_with_weights_that_depend_on_the_feature"]},
              {"function": S + "::_set_p_values", "mutation": "other", "detail": "single rows beside groups without the minimum of effective rows", "killed_by": [T + "GroupedData::test_every_sample_needs_eight_effective_units"]},
              {"function": S + "::_Resampler", "mutation": "other", "detail": "resamples not centred", "killed_by": [T + "GroupedData::test_resamples_have_mean_zero_and_the_delete_one_group_variance"]},
              {"function": S + "::_Resampler", "mutation": "other", "detail": "change of the distribution without leaving the group out", "killed_by": [T + g1]},
              {"function": S + "::_shortage", "mutation": "other", "detail": "minimum degrees of freedom not applied", "killed_by": [T + "GroupedData::test_distances_need_three_degrees_of_freedom"]}]}]
(here / "ledger-entries.json").write_text(json.dumps(entries, indent=1) + "\n")
def advisory(number, entry, fix, summary, basis, impact, remedy, note):
    return {"format": "hep-research-scifix-advisory/2", "id": "SFA-2026-" + number, "published": "<date>T00:00:00Z", "modified": "<date>T00:00:00Z",
      "severity": "S2", "ledger": [entry], "summary": summary,
      "affected": [{"paths": [S], "ranges": [{"type": "SEMVER", "events": [{"introduced": "0.14.0"}]}],
        "database_specific": {"introduced_commit": "1a844ba0dba7c5f7b4507fcebc856ab958c9f7f4", "fixed_commit": fix, "introduced_basis": basis}}],
      "impact": impact,
      "applies_to": {"artifact_types": ["ml-artifact"], "match": [[{"path": "extension.domain_shift.method", "op": "regex",
        "value": "^domain_shift_report\\.py: .*grouped K-fold logistic two-sample test"}]], "match_basis": note, "no_trace": "possibly-affected",
        "outputs": {"producer": [S], "how_to_recognize": "JSON on stdout or the --domain-shift-out file; the method text names a grouped K-fold logistic two-sample test"}},
      "remedy": remedy, "references": ["https://github.com/hchouTW/hep-research/commit/" + fix]}
first = "the commit that added the script; first release that contains it"
(here / "advisories.json").write_text(json.dumps([
 advisory("NEXT", n1_id, N1, "The domain-shift report did not see a change of the correlation between features.", first,
  {"observables": ["shift_detected, classifier_test (auc, z, p) and the domain_shift block"],
   "bias": "no shift reported for samples that differ in the correlations only: z was between -6.3 and 0.5 for correlations of 0.1 to 0.8 against 0 with 20,000 rows per sample. Without a shift, the spread of z was 1.3 to 1.4 instead of 1",
   "trigger": "a target whose features have the same single distributions as the reference but other correlations; the wrong spread applies to every run"},
  "Run domain_shift_report.py again on the same samples with the fixed version. Exit 3 now means that a test could not run; not_run says which.",
  "the method text of the block names the old classifier test"),
 advisory("NEXT+1", n2_id, R4, "The domain-shift report gave false alarms on grouped data, because the p-values of the distances ignored --group-column, and missed changes of features with few distinct values.", first,
  {"observables": ["shift_detected, drivers, ks.p, binned_chi2.p and the per-period ks_p"],
   "bias": "p-values too small: with 20 runs of 100 rows per sample and a run-to-run offset of 0.3 sigma, 25 of 60 comparisons of equal populations were called shifted at 5% nominal. For features with ties p-values too large: a flag in 1% against 4% of 2,000 rows per sample was found in 29 of 100 comparisons",
   "trigger": "rows of one run, event or file that move together; the larger the offset between groups and the more rows per group, the stronger; without groups too, a feature with few distinct values (flags, counts, many zeros)"},
  "Run domain_shift_report.py again on the same samples with the same options and the fixed version, also when there are no groups; add --group-column (or --reference-group-column, --target-group-column) where rows belong to runs, events or files. A shift reported before may disappear, and one in a feature with few distinct values may appear. With few or unequal groups the fixed version may give no decision (exit 3) or miss a shift; read critical_d and critical_auc.",
  "the method text shows that the old version ran; whether the data were grouped is not recorded in the artifact")], indent=1) + "\n")

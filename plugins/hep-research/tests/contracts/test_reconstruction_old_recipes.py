"""Old-recipe comparison of the detector reconstruction contract map (docs/dev/detector-reconstruction/contract-map.md;
K13): the old recipes, tool contracts and response examples keep their result. Each result is digested with
canonical_sha256, floats rounded to ten significant digits, and compared with tests/contracts/old_recipe_results.json, recorded on the tree before the
reconstruction sidecars were added. Regenerate that file only for a change that means to alter an old result.

The old tool contracts are the 16 the contract map names (contract-map.md, "Old-recipe comparison"). A tool contract added later by a
reconstruction task (RECONSTRUCTION_CONTRACTS) is not an old item: it has no result from before the sidecars, so it is left out of the
comparison by name, never by re-recording, and any other new file in contracts/tool_contracts/ fails until it is classified here."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from contracts import recipe_semantics, response_adapter, tool_contract  # noqa: E402
from contracts.recipe_semantics import canonical_sha256  # noqa: E402
from core.stats.validate_response import validate_response  # noqa: E402

RECORDED = Path(__file__).with_name("old_recipe_results.json")
# tool contracts of the reconstruction development bindings, added after the record (T07 stage 1, T08 stage 1, T09 stage 1, T10's destriper)
RECONSTRUCTION_CONTRACTS = frozenset({"acts_tracking.json", "calo_cluster.json", "photon_likelihood.json", "destriper.json"})
# tool contracts added after the record by other work, not old items either (cr-flux-fits M1: the modulation model library;
# hep-statistics R6b: the six applicability contracts)
LATER_CONTRACTS = frozenset({"solar_modulation_models.json",
                             # hep-statistics R6b: the first ten Step 0 tools with applicability declarations (1.2.0)
                             "poisson_diagnostics.json", "likelihood_limits.json", "statistical_toys.json",
                             "covariance_fit.json", "combine_measurements.json", "sensitivity_and_gof.json"})
LATER_CONTRACTS = LATER_CONTRACTS | {"multiple_testing.json"}  # hep-statistics TST-2 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"efficiency.json"}  # hep-statistics SEL-1 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"resample.json"}  # hep-statistics INF-2 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"expected_bands.json"}  # hep-statistics UNC-4 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"fisher_forecast.json"}  # hep-statistics UNC-5 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"two_sample.json"}  # hep-statistics TST-1 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"bayes_diagnostics.json"}  # hep-statistics INF-3 (applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"intervals.json"}  # hep-statistics INF-1 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"model_comparison.json"}  # hep-statistics INF-4 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"partial_pooling.json"}  # hep-statistics INF-5 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"robust_fit.json"}  # hep-statistics MOD-6 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"syst_templates.json"}  # hep-statistics MOD-2 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"nonparametric_background.json"}  # hep-statistics MOD-5 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"look_elsewhere_2d.json"}  # hep-statistics TST-5 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"matrix_element_likelihood.json"}  # hep-statistics MOD-8 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"background_functions.json"}  # hep-statistics MOD-3 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"model_spec.json", "toy_ensemble.json"}  # FIX-R1B-R2-APPLICABILITY (1.2.0)
LATER_CONTRACTS = LATER_CONTRACTS | {"cutflow.json"}  # hep-statistics R10b (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"uncertainty_breakdown.json"}  # hep-statistics UNC-3 (1.2.0, applicability)
LATER_CONTRACTS = LATER_CONTRACTS | {"cutflow_compare.json"}  # hep-statistics SEL-6 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"simcal_engine.json"}  # hep-statistics R3a (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"combine_likelihoods.json"}  # hep-statistics CMB-1 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {  # hep-statistics T2 (1.2.0, applicability declared: the Step 0 default tools)
    "li_ma_significance.json", "look_elsewhere.json", "project_uncertainty.json", "tail_extrapolation.json",
    "pdf_reweighting.json", "split_consistency.json", "result_artifact.json", "simcal_chain.json",
    "unfolding_diagnostics.json", "modulation_series_fit.json"}
LATER_CONTRACTS = LATER_CONTRACTS | {"unfolding_coverage_gate.json"}  # hep-statistics CMB-2 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"shapes.json"}  # hep-statistics MOD-4 (shape library, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"cutflow_factorization.json"}  # hep-statistics SEL-3 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"poisson_bootstrap.json"}  # hep-statistics UNC-2 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"cutflow_stats.json"}  # hep-statistics SEL-2 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"cutflow_optimize.json"}  # hep-statistics SEL-4 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"data_driven_background.json"}  # hep-statistics MOD-7 (1.2.0, applicability)
LATER_CONTRACTS = LATER_CONTRACTS | {"template_fit.json", "unbinned_fit.json"}  # hep-statistics MOD-1 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"hessian_profiling.json", "eft_scan.json"}  # hep-statistics DOM-11 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"multi_era_fit.json"}  # hep-statistics DOM-2 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"oscillation_stats.json"}  # hep-statistics DOM-6 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"combine_pvalues.json"}  # hep-statistics TST-4 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"state_space.json"}  # hep-statistics DOM-3 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"sky_anisotropy.json"}  # hep-statistics DOM-1 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"anisotropy.json"}  # hep-statistics DOM-1: hep-measurement anisotropy.py (1.2.0)
LATER_CONTRACTS = LATER_CONTRACTS | {"rare_event_limits.json"}  # hep-statistics DOM-5 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"amplitude_and_angular.json"}  # hep-statistics DOM-9 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"build_covariance.json"}  # hep-statistics T3 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"resonance_search.json"}  # hep-statistics DOM-8 (1.2.0, applicability declared)
LATER_CONTRACTS = LATER_CONTRACTS | {"point_source.json"}  # hep-statistics DOM-7 (1.2.0, applicability declared)
NOT_OLD = RECONSTRUCTION_CONTRACTS | LATER_CONTRACTS
RESPONSE_GLOBS = ("contracts/fixtures/artifacts/valid/response*.json", "examples/*/output/artifacts/response*.json")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def recipe_results() -> dict:
    tables = {t["table_id"]: t for t in map(load, sorted((ROOT / "contracts/semantics/tables").glob("*.json")))}
    contracts = [load(p) for p in sorted((ROOT / "contracts/tool_contracts").glob("*.json"))]
    return {p.name: recipe_semantics.check_recipe(load(p), tables, [], contracts=contracts)
            for p in sorted((ROOT / "contracts/semantics/recipes").glob("*.json"))}


def tool_contract_results(old_only: bool = True) -> dict:
    """The old tool contracts: every file of contracts/tool_contracts/ but NOT_OLD (all of them with old_only False)."""
    return {p.name: tool_contract.check(load(p), help_check=False)
            for p in sorted((ROOT / "contracts/tool_contracts").glob("*.json"))
            if not (old_only and p.name in NOT_OLD)}


def response_results() -> dict:
    found = {}
    for pattern in RESPONSE_GLOBS:
        for path in sorted(ROOT.glob(pattern)):
            doc = load(path)
            converted = response_adapter.to_validator_input(doc["extension"], base_dir=path.parent,
                                                            contract_version=doc.get("contract_version"))
            found[path.relative_to(ROOT).as_posix()] = {
                "converted": converted,
                "validation": validate_response(converted["input"]) if converted["ok"] else None}
    return found


def rounded(node):
    """Floats to ten significant digits, so a last-bit difference between platforms is not a changed result."""
    if isinstance(node, float):
        return float(f"{node:.9e}")
    if isinstance(node, dict):
        return {key: rounded(value) for key, value in node.items()}
    return [rounded(value) for value in node] if isinstance(node, list) else node


def digests(results: dict) -> dict:
    return {name: canonical_sha256(rounded(result)) for name, result in results.items()}


def current_results() -> dict:
    return {"recipes": digests(recipe_results()), "tool_contracts": digests(tool_contract_results()),
            "responses": digests(response_results())}


class OldItemsKeepTheirResult(unittest.TestCase):
    def test_every_old_item_is_covered(self):
        results = current_results()
        self.assertEqual(len(results["tool_contracts"]), 16)
        self.assertIn("flux_from_counts.json", results["recipes"])
        self.assertGreaterEqual(len(results["responses"]), 4)

    def test_every_tool_contract_is_old_or_a_reconstruction_binding(self):
        present = {p.name for p in (ROOT / "contracts/tool_contracts").glob("*.json")}
        self.assertEqual(present, set(load(RECORDED)["tool_contracts"]) | NOT_OLD)
        self.assertFalse(NOT_OLD & set(load(RECORDED)["tool_contracts"]))

    def test_results_hold_no_host_path(self):
        for results in (recipe_results(), tool_contract_results(old_only=False), response_results()):
            self.assertNotIn(str(ROOT), json.dumps(results))

    def test_results_match_the_record(self):
        results = current_results()
        self.assertTrue(RECORDED.is_file(), "no record yet; current results:\n" + json.dumps(results, indent=1, sort_keys=True))
        recorded = load(RECORDED)
        if not any(ROOT.glob("examples/*/output")):
            # tools/check_ams_optional.py runs tests/contracts on a copy without the examples' output/ folders: there the
            # example responses are absent, and everything else must still match (CI fix round of PR #411)
            recorded["responses"] = {k: v for k, v in recorded["responses"].items() if not k.startswith("examples/")}
            self.assertGreater(len(recorded["responses"]), 0)
        self.assertEqual(results, recorded)


if __name__ == "__main__":
    unittest.main()
